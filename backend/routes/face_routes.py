from flask import Blueprint, jsonify, render_template, request

from backend.middleware.auth_guard import require_permission, require_role, resolve_driver_id
from database.mysql_service import lay_trang_thai_khuon_mat
from face_auth.embedding_service import decode_base64_image
from face_auth.face_pipeline import (
    TARGET_FACE_SAMPLES,
    append_face_session_chunk,
    clean_all_dataset_and_retrain,
    clean_live_face_frames,
    extract_cccd_face_embedding,
    finish_face_registration_session,
    recognize_driver_detailed,
    save_dataset_and_train,
    start_face_registration_session,
    verify_live_against_cccd,
)

face_bp = Blueprint("face_bp", __name__)


@face_bp.route("/driver/register-face", methods=["GET"])
@face_bp.route("/admin/drivers/<int:tai_xe_id>/register-face", methods=["GET"])
@require_permission("drivers:register_face")
def register_face_page(tai_xe_id=None):
    target_id = tai_xe_id or request.args.get("tai_xe_id")
    resolved_id, allowed = resolve_driver_id(target_id)
    if not allowed:
        return "Thiếu mã tài xế hợp lệ để đăng ký khuôn mặt.", 400

    face_status = lay_trang_thai_khuon_mat(resolved_id)
    return render_template(
        "driver/register_face.html",
        tai_xe_id=resolved_id,
        face_status=face_status,
    )


@face_bp.route("/api/driver/face-status/<int:tai_xe_id>", methods=["GET"])
@require_role("tai_xe", "quan_ly")
def api_face_status(tai_xe_id):
    resolved_id, allowed = resolve_driver_id(tai_xe_id)
    if not allowed:
        return jsonify({
            "success": False,
            "message": "Bạn không có quyền xem trạng thái khuôn mặt của tài xế khác."
        }), 403

    status = lay_trang_thai_khuon_mat(resolved_id)
    return jsonify({
        "success": True,
        "data": status,
    })


@face_bp.route("/api/admin/faces/verify-cccd", methods=["POST"])
@require_permission("drivers:register_face")
def api_verify_cccd_portrait():
    """
    Buoc 1: Kiem tra anh mat truoc the CCCD xem co phat hien ro khuon mat chan dung khong
    va tra ve anh cat preview cho Admin xac nhan truoc khi chup khuon mat truc tiep.
    """
    data = request.get_json(silent=True) or {}
    cccd_image = data.get("cccd_image") or data.get("image")
    if not cccd_image:
        return jsonify({
            "success": False,
            "message": "Vui lòng chụp ảnh mặt trước thẻ CCCD có ảnh chân dung tài xế.",
        }), 400

    frame, _ = decode_base64_image(cccd_image)
    if frame is None:
        return jsonify({
            "success": False,
            "message": "Định dạng ảnh CCCD không hợp lệ.",
        }), 400

    embedding, preview_url, err = extract_cccd_face_embedding(frame)
    if err or embedding is None:
        return jsonify({
            "success": False,
            "message": err or "Không phát hiện khuôn mặt trên ảnh CCCD.",
        }), 400

    return jsonify({
        "success": True,
        "message": "Đã phát hiện ảnh chân dung hợp lệ trên CCCD. Sẵn sàng đối chiếu khuôn mặt trực tiếp!",
        "data": {
            "preview": preview_url,
            "vector_dim": int(embedding.shape[0]),
        },
    }), 200


@face_bp.route("/api/driver/register-face", methods=["POST"])
@face_bp.route("/api/admin/drivers/register-face", methods=["POST"])
@face_bp.route("/api/register-face", methods=["POST"])
@require_permission("drivers:register_face")
def api_register_face():
    """
    Chi QUAN LY moi duoc dang ky / dang ky lai khuon mat cho tai xe:
      1. Neu co anh CCCD (hoac require_cccd=True): Trich xuat vector chan dung CCCD.
      2. Tu dong lam sach tap anh khuon mat truc tiep (loc mo, toi, khong mat, nhieu mat, outlier).
      3. Doi chieu khuon mat truc tiep voi khuon mat tren CCCD (chong gia mao).
      4. Luu tap anh sach vao dataset_faces/tai_xe_<id>/ + luu vector 128D vao Supabase
         + Tu dong train lai mo hinh AI LBPH & reload cache nhan dien ngay lap tuc.
    """
    data = request.get_json(silent=True) or {}

    resolved_id, allowed = resolve_driver_id(data.get("tai_xe_id"))
    if not allowed:
        return jsonify({
            "success": False,
            "message": "Vui lòng chọn tài xế hợp lệ để đăng ký khuôn mặt."
        }), 400

    raw_images = data.get("images")
    if not raw_images and data.get("image"):
        raw_images = [data.get("image")]

    if not raw_images or not isinstance(raw_images, list):
        return jsonify({
            "success": False,
            "message": "Vui lòng gửi ít nhất 1 ảnh khuôn mặt."
        }), 400

    # Cho phep gui toi da 35 mau giong quy trinh thu thap dataset tren laptop
    raw_images = raw_images[:35]

    cccd_image = data.get("cccd_image")
    require_cccd = bool(data.get("require_cccd", False)) or bool(cccd_image)

    cccd_embedding = None
    if require_cccd:
        if not cccd_image:
            return jsonify({
                "success": False,
                "message": "Bắt buộc chụp ảnh mặt trước thẻ CCCD để xác thực khuôn mặt tài xế.",
            }), 400

        cccd_frame, _ = decode_base64_image(cccd_image)
        if cccd_frame is None:
            return jsonify({
                "success": False,
                "message": "Ảnh CCCD không hợp lệ. Vui lòng chụp lại.",
            }), 400

        cccd_embedding, _, cccd_err = extract_cccd_face_embedding(cccd_frame)
        if cccd_err or cccd_embedding is None:
            return jsonify({
                "success": False,
                "message": cccd_err or "Không đọc được khuôn mặt chân dung trên ảnh CCCD.",
            }), 400

    # Buoc 2: Tu dong lam sach du lieu anh khuon mat truc tiep
    cleaned = clean_live_face_frames(raw_images)
    stats = cleaned["stats"]
    gray_crops = cleaned["gray_crops"]
    embeddings = cleaned["embeddings"]

    min_required = 3 if len(raw_images) >= 5 else 1
    if len(gray_crops) < min_required or not embeddings:
        return jsonify({
            "success": False,
            "message": (
                f"Sau khi tự động làm sạch chỉ còn {len(gray_crops)}/{stats['total_received']} mẫu đạt chuẩn. "
                f"{cleaned['last_error']} Vui lòng chụp lại ở nơi đủ sáng và giữ yên mặt."
            ),
            "cleaning_stats": stats,
        }), 400

    # Buoc 3: Doi chieu khuon mat truc tiep voi khuon mat tren the CCCD
    cccd_verified = None
    cccd_similarity = None
    cccd_distance = None
    if cccd_embedding is not None:
        cccd_verified, cccd_similarity, cccd_distance = verify_live_against_cccd(
            embeddings, cccd_embedding
        )
        if not cccd_verified:
            return jsonify({
                "success": False,
                "cccd_verified": False,
                "cccd_similarity": cccd_similarity,
                "cccd_distance": cccd_distance,
                "cleaning_stats": stats,
                "message": (
                    f"Xác thực CCCD thất bại! Khuôn mặt trực tiếp KHÔNG khớp với ảnh trên CCCD "
                    f"(Độ tương đồng: {cccd_similarity:.1f}%). Vui lòng kiểm tra lại đúng người và đúng thẻ CCCD."
                ),
            }), 400

    # Buoc 4: Luu dataset sach + luu vector 128D + Tu dong Train AI (LBPH + reload cache)
    pipeline_res = save_dataset_and_train(
        tai_xe_id=resolved_id,
        gray_crops=gray_crops,
        embeddings=embeddings,
        first_raw_bytes=cleaned["first_raw_bytes"],
        cccd_similarity=cccd_similarity,
    )

    if pipeline_res["saved_embeddings"] <= 0 and pipeline_res["saved_dataset_images"] <= 0:
        return jsonify({
            "success": False,
            "message": "Lưu dữ liệu khuôn mặt vào hệ thống thất bại."
        }), 500

    msg_parts = [
        f"Đăng ký & Train AI thành công ({stats['kept']}/{stats['total_received']} mẫu sạch)"
    ]
    if cccd_verified:
        msg_parts.append(f"Khớp CCCD {cccd_similarity:.1f}%")
    if pipeline_res["train"].get("trained"):
        msg_parts.append(
            f"Đã train LBPH ({pipeline_res['train']['people']} tài xế, {pipeline_res['train']['images']} ảnh)"
        )

    return jsonify({
        "success": True,
        "message": " • ".join(msg_parts),
        "cccd_verified": cccd_verified,
        "cccd_similarity": cccd_similarity,
        "cccd_distance": cccd_distance,
        "cleaning_stats": stats,
        "train": pipeline_res["train"],
        "data": lay_trang_thai_khuon_mat(resolved_id),
    }), 200


@face_bp.route("/api/admin/faces/recognize", methods=["POST"])
@require_permission("drivers:register_face")
def api_admin_recognize_face():
    """
    Nhan dien khuon mat tai xe truc tiep tu Camera App Admin (giong face_auth/recognize_driver.py tren laptop).
    """
    data = request.get_json(silent=True) or {}
    image_data = data.get("image")
    if not image_data:
        return jsonify({
            "success": False,
            "message": "Thiếu khung hình camera để nhận diện.",
        }), 400

    frame, _ = decode_base64_image(image_data)
    if frame is None:
        return jsonify({
            "success": False,
            "message": "Không giải mã được khung hình camera.",
        }), 400

    result = recognize_driver_detailed(frame)
    return jsonify({
        "success": True,
        "data": result,
    }), 200


@face_bp.route("/api/admin/faces/retrain", methods=["POST"])
@require_permission("drivers:register_face")
def api_admin_retrain_faces():
    """
    Tu dong lam sach toan bo dataset_faces/ va train lai mo hinh AI khuon mat (LBPH + reload 128D).
    """
    res = clean_all_dataset_and_retrain()
    train_info = res.get("train") or {}
    return jsonify({
        "success": True,
        "message": (
            f"Đã làm sạch ({res['kept']}/{res['scanned']} ảnh đạt chuẩn, xóa {res['removed']} ảnh lỗi) "
            f"và train lại AI ({train_info.get('people', 0)} tài xế, {train_info.get('images', 0)} ảnh)."
        ),
        "data": res,
    }), 200


@face_bp.route("/api/admin/faces/session/start", methods=["POST"])
@require_permission("drivers:register_face")
def api_face_session_start():
    """
    Buoc 2A (Tấm 1/60): Kiem tra nghiem ngat TAM DAU TIEN phai thay du NGU QUAN chinh dien
    va doi chieu khop voi anh chan dung tren CCCD truoc khi thu thap 59 goc xoay con lai.
    """
    data = request.get_json(silent=True) or {}
    resolved_id, allowed = resolve_driver_id(data.get("tai_xe_id"))
    if not allowed:
        return jsonify({"success": False, "message": "Vui lòng chọn tài xế hợp lệ."}), 400

    cccd_image = data.get("cccd_image")
    first_image = data.get("first_image") or data.get("image")
    target_samples = int(data.get("target_samples") or TARGET_FACE_SAMPLES)
    target_samples = max(15, min(60, target_samples))

    if not cccd_image or not first_image:
        return jsonify({
            "success": False,
            "message": "Thiếu ảnh CCCD hoặc ảnh tấm đầu tiên.",
        }), 400

    result, err, code = start_face_registration_session(
        tai_xe_id=resolved_id,
        cccd_image_url=cccd_image,
        first_image_url=first_image,
        target_samples=target_samples,
    )
    if err:
        payload = {"success": False, "message": err}
        if isinstance(result, dict):
            payload.update(result)
        return jsonify(payload), code

    return jsonify({
        "success": True,
        "message": f"Tấm 1/{target_samples} đạt chuẩn đủ ngũ quan & khớp CCCD ({result['cccd_similarity']:.1f}%)!",
        "data": result,
    }), 200


@face_bp.route("/api/admin/faces/session/chunk", methods=["POST"])
@require_permission("drivers:register_face")
def api_face_session_chunk():
    """
    Buoc 2B (Các tấm 2..60): Nhan tung nhom anh (5-6 tam) cac goc xoay khuon mat,
    kiem tra mat nam trong anh, tu dong loc anh mo/toi/mat mat va cong don ve du 60 tam.
    """
    data = request.get_json(silent=True) or {}
    session_id = data.get("session_id")
    images = data.get("images") or []
    if not session_id or not isinstance(images, list) or not images:
        return jsonify({"success": False, "message": "Thiếu session_id hoặc danh sách ảnh."}), 400

    result, err, code = append_face_session_chunk(session_id, images[:10])
    if err:
        return jsonify({"success": False, "message": err}), code

    return jsonify({
        "success": True,
        "data": result,
    }), 200


@face_bp.route("/api/admin/faces/session/finish", methods=["POST"])
@require_permission("drivers:register_face")
def api_face_session_finish():
    """
    Buoc 2C: Lam sach lan cuoi, doi chieu tong the CCCD, luu du 60 anh vao dataset_faces/
    + 128D vao Supabase + Tu dong Train LBPH & reload AI ngay lap tuc.
    """
    data = request.get_json(silent=True) or {}
    session_id = data.get("session_id")
    if not session_id:
        return jsonify({"success": False, "message": "Thiếu session_id."}), 400

    result, err, code = finish_face_registration_session(session_id)
    if err:
        payload = {"success": False, "message": err}
        if isinstance(result, dict):
            payload.update(result)
        return jsonify(payload), code

    train_info = result.get("train") or {}
    stats = result.get("cleaning_stats") or {}
    return jsonify({
        "success": True,
        "message": (
            f"Đăng ký & Train AI thành công ({stats.get('kept', 0)} mẫu sạch • "
            f"Khớp CCCD {result.get('cccd_similarity', 0):.1f}% • "
            f"LBPH: {train_info.get('people', 0)} tài xế, {train_info.get('images', 0)} ảnh)"
        ),
        "cccd_verified": result.get("cccd_verified"),
        "cccd_similarity": result.get("cccd_similarity"),
        "ngu_quan": result.get("ngu_quan"),
        "cleaning_stats": stats,
        "train": train_info,
        "data": lay_trang_thai_khuon_mat(result["tai_xe_id"]),
    }), 200
