from datetime import datetime, timezone
import os
import threading
import time
import uuid

from flask import Blueprint, jsonify, request

from alerts.snapshot import save_snapshot
from backend.middleware.auth_guard import require_role, resolve_driver_id
from backend.routes.realtime_routes import broadcast_event
from core.drowsiness_analyzer import DrowsinessAnalyzer
from database.mysql_service import (
    lay_pham_vi_tai_xe,
    lay_tai_xe_theo_id,
    lay_xe_theo_tai_xe,
    luu_anh_canh_bao,
    luu_su_kien_canh_bao_chi_tiet,
    save_detection_log,
    tao_su_kien_canh_bao,
)
from detection.head_pose import get_head_pose
from detection.mediapipe_detector import detect_face_features
from detection.predictor import predict_proba_dict
from face_auth.embedding_service import decode_base64_image
from services.expo_push_service import send_alert_push_to_managers_async
from services.storage_service import upload_snapshot_to_supabase

ai_monitor_bp = Blueprint("ai_monitor_bp", __name__)

_state_lock = threading.Lock()
_driver_sessions = {}

MOBILE_SAVE_INTERVAL = 10.0
MOBILE_SNAPSHOT_INTERVAL = 20.0
SESSION_TTL_SECONDS = 1800.0
SESSION_PRUNE_INTERVAL_SECONDS = 60.0
_last_prune_time = 0.0
ALLOWED_OFFLINE_EVENT_TYPES = {
    "BUON_NGU",
    "OFFLINE_UNRESPONSIVE",
    "CAMERA_OBSTRUCTED",
    "MET_MOI",
    "MAT_TAP_TRUNG",
}


def _prune_expired_sessions(now=None, ttl_seconds=SESSION_TTL_SECONDS):
    """M2/M7: Don phien giam sat da het han theo chu ky (tranh O(N) moi frame)."""
    global _last_prune_time
    ts = time.time() if now is None else now
    expired_ids = [
        drv_id
        for drv_id, sess in _driver_sessions.items()
        if (ts - sess.get("last_access", 0.0)) > ttl_seconds
    ]
    for drv_id in expired_ids:
        _driver_sessions.pop(drv_id, None)
    _last_prune_time = ts
    return len(expired_ids)


def _get_driver_session(tai_xe_id):
    now = time.time()
    with _state_lock:
        if (now - _last_prune_time) >= SESSION_PRUNE_INTERVAL_SECONDS:
            _prune_expired_sessions(now)
        session = _driver_sessions.get(tai_xe_id)
        if session is not None and (now - session.get("last_access", 0.0)) > SESSION_TTL_SECONDS:
            _driver_sessions.pop(tai_xe_id, None)
            session = None
        if session is None:
            # Tinh chinh nguong frame phu hop voi toc do ~1 FPS cua App Expo du phong
            analyzer = DrowsinessAnalyzer(
                drowsy_threshold=2,
                head_down_threshold=2,
                min_perclos_frames=8,
                drowsy_confirm_time=1.2,
                head_down_confirm_time=1.0,
                distraction_confirm_time=2.5,
                yawn_confirm_time=0.8,
            )
            session = {
                "analyzer": analyzer,
                "last_save_time": 0.0,
                "last_saved_status": None,
                "last_snapshot_time": 0.0,
                "last_access": now,
            }
            _driver_sessions[tai_xe_id] = session
        else:
            session["last_access"] = now
        return session


def _handle_mobile_drowsy_side_effects(frame, tai_xe_id, xe_id, driver_name, vehicle_name, risk_score, reasons):
    local_path = save_snapshot(frame)
    final_path = upload_snapshot_to_supabase(local_path) if local_path else None

    if final_path:
        luu_anh_canh_bao(
            tai_xe_id=tai_xe_id,
            xe_id=xe_id,
            duong_dan_anh=final_path,
        )

    snapshot_url = None
    if final_path:
        if str(final_path).startswith(("http://", "https://")):
            snapshot_url = str(final_path)
        else:
            snapshot_url = f"/api/snapshots/{os.path.basename(str(final_path))}"

    reason_text = ", ".join(reasons) if reasons else "BUON NGU"
    event_id = str(uuid.uuid4())
    message = f"[App Dự Phòng] Tài xế {driver_name} buồn ngủ ({reason_text})"
    occurred_at = datetime.now(timezone.utc).isoformat()

    # V3.0: Luu su_kien_canh_bao (PENDING_REVIEW) cho Quan ly xac minh, khong tu ket luan vi pham
    inserted_id = tao_su_kien_canh_bao(
        event_id=event_id,
        loai_canh_bao="BUON_NGU",
        noi_dung=message,
        tai_xe_id=tai_xe_id,
        xe_id=xe_id,
        nguon="mobile_backup",
        muc_do="CAO",
        duong_dan_anh=snapshot_url,
        risk_score=risk_score,
        device_id=f"mobile-driver-{tai_xe_id}",
        occurred_at=occurred_at,
        payload_version="1.0",
    )

    scope_info = lay_pham_vi_tai_xe(tai_xe_id)
    event = {
        "id": inserted_id,
        "event_id": event_id,
        "type": "BUON_NGU",
        "driver_name": driver_name,
        "vehicle_name": vehicle_name,
        "message": message,
        "risk_score": risk_score,
        "snapshot_url": snapshot_url,
        "doi_xe_id": scope_info.get("doi_xe_id"),
        "chi_nhanh_id": scope_info.get("chi_nhanh_id"),
        "cong_ty_id": scope_info.get("cong_ty_id"),
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    broadcast_event(event)
    send_alert_push_to_managers_async(event)


@ai_monitor_bp.route("/api/ai/reset-monitor", methods=["POST"])
@require_role("tai_xe", "quan_ly")
def api_reset_monitor():
    data = request.get_json(silent=True) or {}
    resolved_id, allowed = resolve_driver_id(data.get("tai_xe_id"))
    if not allowed:
        return jsonify({
            "success": False,
            "message": "Không có quyền reset phiên giám sát này."
        }), 403

    with _state_lock:
        if resolved_id in _driver_sessions:
            _driver_sessions[resolved_id]["analyzer"].reset_counters()

    return jsonify({"success": True, "message": "Đã reset bộ phân tích dự phòng."})


@ai_monitor_bp.route("/api/ai/analyze-frame", methods=["POST"])
@require_role("tai_xe", "quan_ly")
def api_analyze_frame():
    data = request.get_json(silent=True) or {}
    resolved_id, allowed = resolve_driver_id(data.get("tai_xe_id"))
    if not allowed:
        return jsonify({
            "success": False,
            "message": "Không có quyền giám sát tài xế khác."
        }), 403

    frame, _ = decode_base64_image(data.get("image"))
    if frame is None:
        return jsonify({
            "success": False,
            "message": "Ảnh gửi lên không hợp lệ."
        }), 400

    session = _get_driver_session(resolved_id)
    analyzer = session["analyzer"]

    h, w = frame.shape[:2]
    face_landmarks, ear, mar, _annotated = detect_face_features(frame)

    if face_landmarks is None:
        return jsonify({
            "success": True,
            "data": {
                "face_detected": False,
                "status": "KHONG TIM THAY MAT",
                "fatigue_score": round(analyzer.fatigue_score, 1),
                "risk_score": int(round(analyzer.fatigue_score / 10.0)),
                "ear": 0.0,
                "mar": 0.0,
                "pitch": 0.0,
                "yaw": 0.0,
                "reasons": [],
                "ai_probs": {"awake": 0.0, "fatigue": 0.0, "drowsy": 0.0},
            },
        })

    pitch, yaw = get_head_pose(face_landmarks, w, h)
    now = time.time()
    current_hour = datetime.now().hour
    is_dangerous_hour = (0 <= current_hour <= 5) or (13 <= current_hour <= 15)

    with _state_lock:
        current_perclos = (
            sum(analyzer.eye_window) / len(analyzer.eye_window)
            if len(analyzer.eye_window) >= analyzer.min_perclos_frames
            else 0.0
        )

    ai_out = predict_proba_dict(
        ear=ear,
        mar=mar,
        pitch=pitch,
        yaw=yaw,
        perclos=current_perclos,
    )

    with _state_lock:
        result = analyzer.update(
            ear=ear,
            mar=mar,
            pitch=pitch,
            yaw=yaw,
            prediction=ai_out["prediction"],
            confidence=ai_out["confidence"],
            probs=ai_out["probs"],
            is_dangerous_hour=is_dangerous_hour,
            now=now,
        )
        status = result["status"]
        risk_score = result["risk_score"]

        # Luu log DB + ban canh bao neu phat hien bat thuong (co cooldown chong spam)
        should_save = status in ("MET MOI", "BUON NGU", "MAT TAP TRUNG") and (
            status != session["last_saved_status"]
            or (now - session["last_save_time"]) >= MOBILE_SAVE_INTERVAL
        )
        if should_save:
            session["last_saved_status"] = status
            session["last_save_time"] = now

        should_snapshot = status == "BUON NGU" and (now - session["last_snapshot_time"]) >= MOBILE_SNAPSHOT_INTERVAL
        if should_snapshot:
            session["last_snapshot_time"] = now

    if should_save:
        xe_info = lay_xe_theo_tai_xe(resolved_id)
        xe_id = xe_info["id"] if xe_info else None
        save_detection_log(
            tai_xe_id=resolved_id,
            xe_id=xe_id,
            status=status,
            ear=ear,
            mar=mar,
            risk_score=risk_score,
        )

    if should_snapshot:
        tx_info = lay_tai_xe_theo_id(resolved_id)
        xe_info = lay_xe_theo_tai_xe(resolved_id)
        driver_name = tx_info["ho_ten"] if tx_info else f"Tài xế #{resolved_id}"
        vehicle_name = xe_info["bien_so"] if xe_info else "Mobile Backup"
        xe_id = xe_info["id"] if xe_info else None

        threading.Thread(
            target=_handle_mobile_drowsy_side_effects,
            args=(frame.copy(), resolved_id, xe_id, driver_name, vehicle_name, risk_score, result["reasons"]),
            daemon=True,
        ).start()

    return jsonify({
        "success": True,
        "data": {
            "face_detected": True,
            "status": status,
            "eye_state": result.get("eye_state", "OPEN"),
            "eye_closed_duration": result.get("eye_closed_duration", 0.0),
            "is_eyes_closed_only": result.get("is_eyes_closed_only", False),
            "fatigue_score": result["fatigue_score"],
            "risk_score": risk_score,
            "ear": round(float(ear), 3),
            "mar": round(float(mar), 3),
            "pitch": round(float(pitch), 1),
            "yaw": round(float(yaw), 1),
            "reasons": result["reasons"],
            "ai_probs": result["ai_probs"],
        },
    })


def _parse_offline_event_item(item, index):
    """H4: Kiem tra chat che tung phan tu trong lo su kien offline truoc khi ghi DB."""
    if not isinstance(item, dict):
        return None, f"Phần tử events[{index}] phải là JSON object."

    raw_event_id = item.get("event_id")
    if not isinstance(raw_event_id, str) or not raw_event_id.strip():
        return None, f"events[{index}].event_id bắt buộc phải là chuỗi không rỗng."
    event_id = raw_event_id.strip()
    if len(event_id) > 64:
        return None, f"events[{index}].event_id vượt quá 64 ký tự."

    raw_type = item.get("type")
    if not isinstance(raw_type, str) or not raw_type.strip():
        return None, f"events[{index}].type không hợp lệ."
    loai = raw_type.strip().upper()
    if loai not in ALLOWED_OFFLINE_EVENT_TYPES:
        return None, f"events[{index}].type='{loai}' không thuộc danh sách cho phép."

    raw_risk = item.get("risk_score")
    if raw_risk is None:
        risk_score = 0
    elif isinstance(raw_risk, bool) or not isinstance(raw_risk, int):
        return None, f"events[{index}].risk_score phải là số nguyên từ 0 đến 10."
    elif raw_risk < 0 or raw_risk > 10:
        return None, f"events[{index}].risk_score phải nằm trong khoảng 0 đến 10."
    else:
        risk_score = raw_risk

    raw_occurred = item.get("occurred_at")
    if raw_occurred is None:
        occurred_at = datetime.now(timezone.utc).isoformat()
    elif not isinstance(raw_occurred, str) or not raw_occurred.strip():
        return None, f"events[{index}].occurred_at phải là chuỗi ISO-8601 có múi giờ."
    else:
        iso_candidate = raw_occurred.strip()
        try:
            parsed_dt = datetime.fromisoformat(iso_candidate.replace("Z", "+00:00"))
        except ValueError:
            return None, f"events[{index}].occurred_at sai định dạng ISO-8601."
        if parsed_dt.tzinfo is None:
            return None, f"events[{index}].occurred_at bắt buộc phải có múi giờ (timezone)."
        occurred_at = parsed_dt.isoformat()

    reasons = item.get("reasons")
    if reasons is None:
        reasons_list = []
    elif isinstance(reasons, list):
        reasons_list = [str(r) for r in reasons if r]
    else:
        return None, f"events[{index}].reasons phải là mảng chuỗi."

    return {
        "event_id": event_id,
        "tai_xe_id": item.get("tai_xe_id"),
        "type": loai,
        "risk_score": risk_score,
        "occurred_at": occurred_at,
        "reasons": reasons_list,
        "message": str(item.get("message") or "").strip(),
    }, None


@ai_monitor_bp.route("/api/ai/offline-events", methods=["POST"])
@require_role("tai_xe", "quan_ly")
def api_sync_mobile_offline_events():
    """
    Dong bo hang loat su kien canh bao ngoai tuyen tu Mobile Backup Outbox.
    - C1: Chi xac nhan event_id khi DB thuc su commit hoac trung hop le cung tai_xe_id.
    - C2: Gan du pham vi to chuc (doi_xe_id, chi_nhanh_id, cong_ty_id) tu DB truoc khi phat SSE/push.
    - H4: Kiem tra toan bo lo truoc khi ghi (khong doi 0 -> 9, khong 500 khi sai kieu).
    - M1: Cache thong tin tai xe / xe / pham vi theo resolved_id trong pham vi request.
    """
    from backend.middleware.auth_guard import parse_json_object

    data, err = parse_json_object(allow_empty=False)
    if err:
        return jsonify({"success": False, "message": err}), 400

    events = data.get("events")
    if not isinstance(events, list) or len(events) == 0:
        return jsonify({
            "success": False,
            "message": "Danh sách events không được để trống.",
        }), 400

    if len(events) > 100:
        return jsonify({
            "success": False,
            "message": "Tối đa 100 sự kiện mỗi lần đồng bộ.",
        }), 400

    # H4 & M1: Validate toan lo & quyen so huu truoc khi ghi bat ky ban ghi nao (tra kem invalid_index/invalid_event_id)
    validated_items = []
    for idx, raw_item in enumerate(events):
        parsed, val_err = _parse_offline_event_item(raw_item, idx)
        if val_err:
            bad_id = raw_item.get("event_id") if isinstance(raw_item, dict) else None
            return jsonify({
                "success": False,
                "message": val_err,
                "invalid_index": idx,
                "invalid_event_id": bad_id,
            }), 400

        resolved_id, allowed = resolve_driver_id(parsed["tai_xe_id"])
        if not allowed:
            return jsonify({
                "success": False,
                "message": "Không có quyền đồng bộ sự kiện cho tài xế khác.",
            }), 403

        parsed["resolved_tai_xe_id"] = resolved_id
        validated_items.append(parsed)

    # M1: Cache theo resolved_id trong pham vi request (tranh N+1)
    driver_cache = {}
    synced_ids = []
    failed_ids = []

    for item in validated_items:
        resolved_id = item["resolved_tai_xe_id"]
        if resolved_id not in driver_cache:
            tx_info = lay_tai_xe_theo_id(resolved_id)
            xe_info = lay_xe_theo_tai_xe(resolved_id)
            scope_info = lay_pham_vi_tai_xe(resolved_id)
            driver_cache[resolved_id] = (tx_info, xe_info, scope_info)
        else:
            tx_info, xe_info, scope_info = driver_cache[resolved_id]

        driver_name = tx_info["ho_ten"] if tx_info else f"Tài xế #{resolved_id}"
        vehicle_name = xe_info["bien_so"] if xe_info else "Mobile Backup Offline"
        xe_id = xe_info["id"] if xe_info else None

        loai = item["type"]
        reason_text = ", ".join(item["reasons"])
        message = item["message"]
        if not message:
            suffix = f" ({reason_text})" if reason_text else ""
            if loai == "OFFLINE_UNRESPONSIVE":
                message = f"[App Dự Phòng - Offline] Tài xế {driver_name} không phản hồi kiểm tra tỉnh táo{suffix}"
            else:
                message = f"[App Dự Phòng - Offline] Tài xế {driver_name} cảnh báo {loai}{suffix}"

        save_result = luu_su_kien_canh_bao_chi_tiet(
            event_id=item["event_id"],
            loai_canh_bao=loai,
            noi_dung=message,
            tai_xe_id=resolved_id,
            xe_id=xe_id,
            doi_xe_id=scope_info.get("doi_xe_id"),
            nguon="mobile_backup_offline",
            muc_do="CAO" if loai in ("BUON_NGU", "OFFLINE_UNRESPONSIVE") else "TRUNG_BINH",
            duong_dan_anh=None,
            risk_score=item["risk_score"],
            device_id=f"mobile-driver-{resolved_id}",
            occurred_at=item["occurred_at"],
            payload_version="1.0",
        )

        status = save_result.get("status") if isinstance(save_result, dict) else "error"
        if status in ("created", "duplicate_same_owner"):
            synced_ids.append(item["event_id"])
        else:
            failed_ids.append(item["event_id"])
            continue

        # C1 & C2: Chi phat thong bao khi tao moi (khong phat lai khi retry trung) & kem du pham vi to chuc
        if status == "created" and loai in ("BUON_NGU", "OFFLINE_UNRESPONSIVE"):
            sse_event = {
                "id": save_result.get("id"),
                "event_id": item["event_id"],
                "type": loai,
                "driver_name": driver_name,
                "vehicle_name": vehicle_name,
                "message": message,
                "risk_score": item["risk_score"],
                "snapshot_url": None,
                "doi_xe_id": scope_info.get("doi_xe_id"),
                "chi_nhanh_id": scope_info.get("chi_nhanh_id"),
                "cong_ty_id": scope_info.get("cong_ty_id"),
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
            broadcast_event(sse_event)
            send_alert_push_to_managers_async(sse_event)

    if len(synced_ids) == 0 and len(failed_ids) > 0:
        return jsonify({
            "success": False,
            "message": "Không thể lưu sự kiện ngoại tuyến vào cơ sở dữ liệu. Vui lòng thử lại.",
            "synced_event_ids": [],
            "failed_event_ids": failed_ids,
            "synced_count": 0,
        }), 503

    return jsonify({
        "success": True,
        "synced_event_ids": synced_ids,
        "failed_event_ids": failed_ids,
        "synced_count": len(synced_ids),
    })
