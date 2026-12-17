from collections import deque
from datetime import datetime
import json
import logging
import os
import queue
import threading
import time
import uuid

from flask import Blueprint, Response, g, jsonify, request, send_from_directory, stream_with_context

from backend.middleware.auth_guard import require_auth, require_role
from config.app_config import INTERNAL_API_KEY
from core.ops_rules import ADMIN_PANEL_ROLES, MONITOR_ROLES
from database.mysql_service import (
    cap_nhat_heartbeat_thiet_bi,
    kiem_tra_quyen_xem_anh_snapshot,
    luu_expo_push_token,
    luu_su_kien_canh_bao_chi_tiet,
    tao_su_kien_canh_bao,
    them_ghi_chu,
    xoa_expo_push_token,
)
from database.trip_camera_service import (
    ghi_nhan_camera_heartbeat_va_lich_su,
    quet_camera_mat_ket_noi,
    quet_chuyen_tre_gio,
)
from services.expo_push_service import (
    is_valid_expo_token,
    send_alert_push_to_managers_async,
    send_push_to_account_async,
)
from services.location_service import (
    get_driver_location_alert_status,
    get_vehicle_rest_stop_for_driver,
    mark_driver_drowsy_alert,
    update_driver_location,
)

realtime_bp = Blueprint("realtime_bp", __name__)

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SNAPSHOTS_DIR = os.path.join(BASE_DIR, "snapshots")

_sub_lock = threading.Lock()
_subscribers = []
_recent_events = deque(maxlen=20)


def broadcast_event(event_data):
    from core.ops_rules import co_quyen_trong_pham_vi

    _recent_events.append(event_data)
    target_scope = {
        "cong_ty_id": event_data.get("cong_ty_id"),
        "chi_nhanh_id": event_data.get("chi_nhanh_id"),
        "doi_xe_id": event_data.get("doi_xe_id"),
    }
    has_target_scope = any(v is not None for v in target_scope.values())

    with _sub_lock:
        dead = []
        for entry in _subscribers:
            if isinstance(entry, tuple):
                q, sub_scope = entry[0], entry[1]
            else:
                q, sub_scope = entry, None
            if isinstance(sub_scope, dict):
                if has_target_scope:
                    if not co_quyen_trong_pham_vi(sub_scope, target_scope):
                        continue
                elif sub_scope.get("vai_tro") != "admin_he_thong":
                    # C2: Canh bao thieu pham vi to chuc chi gui cho admin_he_thong, khong phat cheo cong ty
                    continue
            try:
                q.put_nowait(event_data)
            except queue.Full:
                dead.append(entry)
        for entry in dead:
            if entry in _subscribers:
                _subscribers.remove(entry)


@realtime_bp.route("/api/internal/alert-event", methods=["POST"])
def api_internal_alert_event():
    import hmac

    api_key = request.headers.get("X-Internal-Key", "")
    if not hmac.compare_digest(str(api_key), str(INTERNAL_API_KEY)):
        return jsonify({
            "success": False,
            "message": "Unauthorized internal event key."
        }), 401

    from backend.middleware.auth_guard import parse_json_object

    data, err = parse_json_object(allow_empty=False)
    if err:
        return jsonify({"success": False, "message": err}), 400
    snapshot_url = data.get("snapshot_url")
    if snapshot_url and not str(snapshot_url).startswith(("http://", "https://")):
        snapshot_url = None

    if not snapshot_url:
        snapshot_name = data.get("snapshot_filename")
        if snapshot_name:
            snapshot_url = f"/api/snapshots/{os.path.basename(str(snapshot_name))}"

    event_id = (data.get("event_id") or "").strip() or str(uuid.uuid4())
    event_type = data.get("type", "ALERT")
    risk_score = int(data.get("risk_score", 0) or 0)
    message = data.get("message") or "Phát hiện cảnh báo mới"

    # C1 & H1: Dung hop dong luu co trang thai (created / duplicate_same_owner / duplicate_other_owner / error)
    # va gan du pham vi to chuc 3 cap (doi_xe_id, chi_nhanh_id, cong_ty_id) cho SSE & Push
    save_res = luu_su_kien_canh_bao_chi_tiet(
        event_id=event_id,
        loai_canh_bao=event_type,
        noi_dung=message,
        tai_xe_id=data.get("tai_xe_id"),
        xe_id=data.get("xe_id"),
        phien_id=data.get("phien_id"),
        nguon=data.get("source") or "vehicle_camera",
        muc_do="CAO" if event_type in ("BUON_NGU", "NGUOI_LA", "SAI_XE") else "TRUNG_BINH",
        duong_dan_anh=snapshot_url,
        risk_score=risk_score,
        device_id=data.get("device_id"),
        occurred_at=data.get("occurred_at"),
        payload_version=data.get("payload_version") or "1.0",
    )
    status = save_res.get("status") if isinstance(save_res, dict) else "error"
    if status == "duplicate_other_owner":
        return jsonify({
            "success": False,
            "event_id": event_id,
            "message": "Xung đột event_id với chủ sở hữu khác.",
        }), 422
    if status not in ("created", "duplicate_same_owner"):
        return jsonify({
            "success": False,
            "event_id": event_id,
            "message": "Không thể lưu sự kiện cảnh báo vào cơ sở dữ liệu.",
        }), 503

    inserted_id = save_res.get("id")
    event = {
        "id": inserted_id,
        "event_id": event_id,
        "payload_version": data.get("payload_version") or "1.0",
        "device_id": data.get("device_id"),
        "occurred_at": data.get("occurred_at"),
        "type": event_type,
        "driver_name": data.get("driver_name") or "Chưa xác định",
        "vehicle_name": data.get("vehicle_name") or "N/A",
        "message": message,
        "risk_score": risk_score,
        "snapshot_url": snapshot_url,
        "doi_xe_id": save_res.get("doi_xe_id"),
        "chi_nhanh_id": save_res.get("chi_nhanh_id"),
        "cong_ty_id": save_res.get("cong_ty_id"),
        "trang_thai": "MOI",
        "timestamp": data.get("timestamp") or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    # Chi phat SSE & Push neu la su kien moi (tranh ban trung khi retry offline)
    if status == "created":
        broadcast_event(event)
        send_alert_push_to_managers_async(event)

        # Khi xe bao BUON_NGU len Server -> danh dau de App dien thoai tai xe gui GPS that len ngay
        if event_type == "BUON_NGU" and data.get("tai_xe_id"):
            mark_driver_drowsy_alert(
                tai_xe_id=data.get("tai_xe_id"),
                event_id=event_id,
                message=message,
            )

    return jsonify({
        "success": True,
        "event_id": event_id,
        "duplicate": status == "duplicate_same_owner",
    })


@realtime_bp.route("/api/internal/device-heartbeat", methods=["POST"])
def api_internal_device_heartbeat():
    import hmac

    api_key = request.headers.get("X-Internal-Key", "")
    if not hmac.compare_digest(str(api_key), str(INTERNAL_API_KEY)):
        return jsonify({"success": False, "message": "Unauthorized internal key."}), 401

    from backend.middleware.auth_guard import parse_json_object

    data, err = parse_json_object(allow_empty=False)
    if err:
        return jsonify({"success": False, "message": err}), 400
    device_id = (data.get("device_id") or "").strip()
    if not device_id:
        return jsonify({"success": False, "message": "Thiếu device_id."}), 400

    ok = cap_nhat_heartbeat_thiet_bi(
        device_id=device_id,
        xe_id=data.get("xe_id"),
        ten_thiet_bi=data.get("ten_thiet_bi"),
        nguon_camera=data.get("nguon_camera") or data.get("camera_source") or "0",
        fps=data.get("fps", 0.0),
        camera_ok=data.get("camera_ok", True),
        trang_thai_hoat_dong=data.get("trang_thai_hoat_dong") or data.get("status") or "DANG_CHAY",
        active_driver_id=data.get("active_driver_id"),
        active_phien_id=data.get("active_phien_id"),
        outbox_pending=data.get("outbox_pending", 0),
        dead_letter_count=data.get("dead_letter_count", 0),
    )
    if ok:
        trang_thai_hd = data.get("trang_thai_hoat_dong") or data.get("status") or "DANG_CHAY"
        tamper_alert = ghi_nhan_camera_heartbeat_va_lich_su(
            device_id=device_id,
            xe_id=data.get("xe_id"),
            camera_ok=data.get("camera_ok", True),
            fps=data.get("fps", 0.0),
            outbox_pending=data.get("outbox_pending", 0),
            trang_thai_hoat_dong=trang_thai_hd,
        )
        if tamper_alert:
            evt_id = str(uuid.uuid4())
            tao_su_kien_canh_bao(
                event_id=evt_id,
                loai_canh_bao=tamper_alert["type"],
                noi_dung=tamper_alert["message"],
                tai_xe_id=tamper_alert.get("tai_xe_id"),
                xe_id=tamper_alert.get("xe_id"),
                nguon="device_heartbeat",
                muc_do="CAO",
                risk_score=10,
                device_id=device_id,
            )
            evt_payload = {
                "event_id": evt_id,
                "type": tamper_alert["type"],
                "device_id": device_id,
                "message": tamper_alert["message"],
                "chuyen_thuc_te_id": tamper_alert.get("chuyen_thuc_te_id"),
                "risk_score": 10,
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
            broadcast_event(evt_payload)
            send_alert_push_to_managers_async(evt_payload)
    return jsonify({"success": ok})


def dispatch_camera_offline_alerts(offline_events):
    """
    CAM-02: Canh bao 2 phia (Tai xe + Quan ly/Giam sat) khi camera mat ket noi giua chuyen.
    Chuyen di van tiep tuc (IN_PROGRESS), khong tu dong ket thuc.
    """
    for dev in offline_events or []:
        bien_so = dev.get("bien_so") or f"Xe #{dev.get('xe_id') or '?'}"
        driver_name = dev.get("ten_tai_xe") or "Chưa có tài xế"
        chuyen_id = dev.get("chuyen_thuc_te_id")
        msg_mgr = (
            f"Camera {dev.get('device_id')} trên xe {bien_so} mất kết nối "
            f"(chuyến #{chuyen_id or 'N/A'} vẫn đang tiếp tục, cần xử lý kỹ thuật)."
        )
        event = {
            "type": "CAMERA_OFFLINE",
            "device_id": dev.get("device_id"),
            "driver_name": driver_name,
            "vehicle_name": bien_so,
            "chuyen_thuc_te_id": chuyen_id,
            "message": msg_mgr,
            "risk_score": 0,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        broadcast_event(event)
        send_alert_push_to_managers_async(event)

        # Canh bao phia Tai xe (neu dang co chuyen chay)
        if dev.get("tai_xe_id"):
            msg_driver = (
                f"Cảnh báo: Camera trên xe {bien_so} đang mất kết nối. "
                "Chuyến đi vẫn tiếp tục ghi nhận; vui lòng kiểm tra thiết bị khi dừng xe an toàn."
            )
            them_ghi_chu(tai_xe_id=dev["tai_xe_id"], quan_ly_id=None, noi_dung=msg_driver)
            if dev.get("tai_khoan_tai_xe_id"):
                send_push_to_account_async(
                    tai_khoan_id=dev["tai_khoan_tai_xe_id"],
                    title=f"Camera mất kết nối • {bien_so}",
                    body=msg_driver,
                    data={"type": "CAMERA_OFFLINE", "device_id": dev.get("device_id"), "chuyen_thuc_te_id": chuyen_id},
                )


_watcher_started = False
_watcher_logger = logging.getLogger("dacn1.watcher")
_watcher_health_lock = threading.Lock()
_watcher_health = {
    "last_success_at": None,
    "last_error": None,
    "last_error_at": None,
    "runs_ok": 0,
    "runs_failed": 0,
}


def get_watcher_health():
    with _watcher_health_lock:
        return dict(_watcher_health)


def _run_watcher_tick(tick):
    """P1-05: Chay 1 chu ky giam sat nen, ghi log loi va theo doi lan quet thanh cong gan nhat."""
    try:
        offline_events = quet_camera_mat_ket_noi(timeout_seconds=60)
        if offline_events:
            dispatch_camera_offline_alerts(offline_events)
        # FIX-08: Quet chuyen tre gio moi ~5 phut (15 x 20s)
        if tick % 15 == 0:
            for ov in quet_chuyen_tre_gio():
                broadcast_event({
                    "type": "TRIP_OVERRUN",
                    "chuyen_thuc_te_id": ov.get("chuyen_thuc_te_id"),
                    "driver_name": ov.get("ho_ten") or "N/A",
                    "vehicle_name": ov.get("bien_so") or "N/A",
                    "message": f"Chuyến #{ov.get('chuyen_thuc_te_id')} ({ov.get('tuyen_duong')}) đã vượt quá giờ kết thúc dự kiến!",
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                })
        with _watcher_health_lock:
            _watcher_health["last_success_at"] = datetime.now().isoformat()
            _watcher_health["runs_ok"] += 1
        return True
    except Exception as e:
        _watcher_logger.exception("Camera offline watcher tick #%s failed: %s", tick, e)
        with _watcher_health_lock:
            _watcher_health["last_error"] = str(e)
            _watcher_health["last_error_at"] = datetime.now().isoformat()
            _watcher_health["runs_failed"] += 1
        return False


def _camera_offline_watcher_loop():
    import time

    tick = 0
    while True:
        time.sleep(20)
        tick += 1
        _run_watcher_tick(tick)


def start_camera_offline_watcher():
    global _watcher_started
    if _watcher_started or os.getenv("PYTEST_CURRENT_TEST"):
        return
    _watcher_started = True
    threading.Thread(target=_camera_offline_watcher_loop, daemon=True).start()


start_camera_offline_watcher()


@realtime_bp.route("/api/push/register-token", methods=["POST"])
@require_auth
def api_register_push_token():
    from backend.middleware.auth_guard import parse_json_object

    data, err = parse_json_object(allow_empty=False)
    if err:
        return jsonify({"success": False, "message": err}), 400
    token = (data.get("expo_push_token") or "").strip()
    platform = (data.get("platform") or "unknown").strip()

    if not is_valid_expo_token(token):
        return jsonify({
            "success": False,
            "message": "Expo Push Token không hợp lệ."
        }), 400

    ok = luu_expo_push_token(
        tai_khoan_id=g.current_user["id"],
        vai_tro=g.current_user["vai_tro"],
        expo_push_token=token,
        nen_tang=platform,
    )
    return jsonify({
        "success": ok,
        "message": "Đã đăng ký nhận thông báo đẩy." if ok else "Đăng ký token thất bại.",
    }), 200 if ok else 500


@realtime_bp.route("/api/push/unregister-token", methods=["POST"])
@require_auth
def api_unregister_push_token():
    from backend.middleware.auth_guard import parse_json_object

    data, err = parse_json_object(allow_empty=False)
    if err:
        return jsonify({"success": False, "message": err}), 400
    token = (data.get("expo_push_token") or "").strip()
    ok = xoa_expo_push_token(token, tai_khoan_id=g.current_user["id"])
    return jsonify({"success": ok})


SSE_MAX_CONNECTION_SECONDS = 1800
SSE_REVALIDATE_INTERVAL_SECONDS = 30


def _is_sse_session_still_valid(user_id, tv, original_scope):
    """H6: Kiem tra dinh ky tai khoan/token_version va pham vi to chuc cho ket noi SSE dang mo."""
    from backend.middleware.auth_guard import _is_token_version_valid
    from database.org_service import lay_pham_vi_tai_khoan

    if not _is_token_version_valid(user_id, tv):
        return False

    fresh = lay_pham_vi_tai_khoan(user_id)
    if not fresh:
        return True

    for key in ("vai_tro", "cong_ty_id", "chi_nhanh_id", "doi_xe_id"):
        if fresh.get(key) != (original_scope or {}).get(key):
            return False
    return True


@realtime_bp.route("/api/admin/events", methods=["GET"])
@require_role(*MONITOR_ROLES)
def api_admin_events():
    from backend.middleware.auth_guard import get_current_scope

    client_queue = queue.Queue(maxsize=50)
    current_scope = get_current_scope()
    user_id = g.current_user["id"]
    token_tv = g.current_user.get("tv")
    opened_at = time.time()

    sub_entry = (client_queue, current_scope, {"user_id": user_id, "tv": token_tv, "opened_at": opened_at})
    with _sub_lock:
        _subscribers.append(sub_entry)

    def event_stream():
        last_check = opened_at
        try:
            yield f"event: connected\ndata: {json.dumps({'status': 'ok'})}\n\n"
            while True:
                now = time.time()
                if (now - opened_at) >= SSE_MAX_CONNECTION_SECONDS:
                    yield f"event: reconnect\ndata: {json.dumps({'reason': 'max_age'})}\n\n"
                    break
                if (now - last_check) >= SSE_REVALIDATE_INTERVAL_SECONDS:
                    last_check = now
                    if not _is_sse_session_still_valid(user_id, token_tv, current_scope):
                        yield f"event: revoked\ndata: {json.dumps({'reason': 'session_or_scope_changed'})}\n\n"
                        break
                try:
                    event = client_queue.get(timeout=15)
                    payload = json.dumps(event, ensure_ascii=False)
                    yield f"event: alert\ndata: {payload}\n\n"
                except queue.Empty:
                    yield ": heartbeat\n\n"
        finally:
            with _sub_lock:
                if sub_entry in _subscribers:
                    _subscribers.remove(sub_entry)

    return Response(
        stream_with_context(event_stream()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@realtime_bp.route("/api/snapshots/<path:filename>", methods=["GET"])
@require_auth
def api_get_snapshot(filename):
    from backend.middleware.auth_guard import get_current_scope
    from core.ops_rules import co_quyen_trong_pham_vi
    from database.mysql_service import lay_pham_vi_anh_snapshot

    safe_name = os.path.basename(filename)
    role = g.current_user.get("vai_tro")

    # P0+ REV-07, V3.0 & C3:
    # - admin_he_thong: xem toan he thong
    # - nhom quan tri khac: bat buoc phai co lien ket anh trong DB va nam trong pham vi cong ty/chi nhanh/doi xe
    # - tai_xe: chi xem anh cua chinh minh
    if role == "admin_he_thong":
        pass
    elif role in ADMIN_PANEL_ROLES:
        target_scope = lay_pham_vi_anh_snapshot(safe_name)
        if not target_scope or not any(
            target_scope.get(k) is not None for k in ("cong_ty_id", "chi_nhanh_id", "doi_xe_id")
        ):
            return jsonify({
                "success": False,
                "message": "Bạn không có quyền xem ảnh này.",
            }), 403
        if not co_quyen_trong_pham_vi(get_current_scope(), target_scope):
            return jsonify({
                "success": False,
                "message": "Bạn không có quyền xem ảnh ngoài phạm vi quản lý.",
            }), 403
    else:
        tai_xe_id = g.current_user.get("tai_xe_id")
        if not kiem_tra_quyen_xem_anh_snapshot(safe_name, tai_xe_id):
            return jsonify({
                "success": False,
                "message": "Bạn không có quyền xem ảnh này.",
            }), 403

    full_path = os.path.join(SNAPSHOTS_DIR, safe_name)

    if not os.path.isfile(full_path):
        return jsonify({
            "success": False,
            "message": "Không tìm thấy ảnh cảnh báo."
        }), 404

    return send_from_directory(SNAPSHOTS_DIR, safe_name)


# ==============================================================================
# GPS THAT TU DIEN THOAI TAI XE <-> SERVER <-> XE (TRAM XANG & TRAM DUNG NGHI)
# ==============================================================================

@realtime_bp.route("/api/driver/location", methods=["POST"])
@require_auth
def api_driver_update_location():
    """
    App dien thoai tai xe gui toa do GPS that (lat, lng) len Server.
    Server tim danh sach tram xang & tram nghi gan nhat, luu san cho xe doc len va tra ve App.
    """
    from backend.middleware.auth_guard import parse_json_object

    data, err = parse_json_object(allow_empty=False)
    if err:
        return jsonify({"success": False, "message": err}), 400
    tai_xe_id = g.current_user.get("tai_xe_id") or data.get("tai_xe_id") or g.current_user.get("id")
    lat = data.get("lat")
    lng = data.get("lng")

    if tai_xe_id is None or lat is None or lng is None:
        return jsonify({
            "success": False,
            "message": "Thiếu tọa độ GPS (lat, lng) hoặc mã tài xế.",
        }), 400

    try:
        res = update_driver_location(
            tai_xe_id=int(tai_xe_id),
            lat=float(lat),
            lng=float(lng),
            accuracy=data.get("accuracy"),
            alert_event_id=data.get("alert_event_id"),
        )
        return jsonify({"success": True, "data": res}), 200
    except Exception as e:
        return jsonify({"success": False, "message": f"Lỗi xử lý GPS: {e}"}), 500


@realtime_bp.route("/api/driver/location-alert-status", methods=["GET"])
@require_auth
def api_driver_location_alert_status():
    """
    App dien thoai tai xe poll de kiem tra xem xe co vua bao BUON_NGU can gui GPS gap khong,
    dong thoi nhan danh sach tram xang / tram nghi gan nhat.
    """
    tai_xe_id = g.current_user.get("tai_xe_id") or request.args.get("tai_xe_id") or g.current_user.get("id")
    if tai_xe_id is None:
        return jsonify({"success": False, "message": "Thiếu mã tài xế."}), 400

    status = get_driver_location_alert_status(int(tai_xe_id))
    return jsonify({"success": True, "data": status}), 200


@realtime_bp.route("/api/internal/driver-rest-stop/<int:tai_xe_id>", methods=["GET"])
def api_internal_driver_rest_stop(tai_xe_id):
    """
    Camera tren xe (main.py) goi luong nen (khong chan canh bao offline) de lay tram xang / tram nghi
    gan nhat tinh tu GPS that cua dien thoai tai xe gui len Server.
    """
    import hmac

    api_key = request.headers.get("X-Internal-Key", "")
    if not hmac.compare_digest(str(api_key), str(INTERNAL_API_KEY)):
        return jsonify({"success": False, "message": "Unauthorized internal key."}), 401

    consume = request.args.get("consume", "1") != "0"
    info = get_vehicle_rest_stop_for_driver(tai_xe_id, consume_announce=consume)
    return jsonify({"success": True, "data": info}), 200
