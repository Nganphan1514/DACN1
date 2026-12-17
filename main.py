import cv2
import time
import csv
import os
import queue
import signal
import socket
import threading
import uuid

from datetime import datetime, timezone
from collections import deque

from config.ai_config import (
    AUTH_CHECK_INTERVAL,
    AUTH_MIN_HITS,
    AUTH_SCAN_SECONDS,
    CAMERA_SOURCE,
    DANGEROUS_TIME_WARNING_INTERVAL,
    DROWSY_CONFIRM_TIME,
    DROWSY_THRESHOLD,
    DROWSY_WARNING_INTERVAL,
    EAR_THRESHOLD,
    FACE_MISSING_REAUTH_TIME,
    FATIGUE_WARNING_INTERVAL,
    FRAME_HEIGHT,
    FRAME_WIDTH,
    HEAD_DOWN_CONFIRM_TIME,
    HEAD_DOWN_THRESHOLD,
    LONG_DRIVE_WARNING_INTERVAL,
    LOST_TIMEOUT,
    MAR_THRESHOLD,
    MIN_PERCLOS_FRAMES,
    PERCLOS_THRESHOLD,
    PITCH_LIMIT,
    REST_WARNING_INTERVAL,
    SAVE_INTERVAL,
    SNAPSHOT_INTERVAL,
    UNKNOWN_LOG_INTERVAL,
    UNKNOWN_TIMEOUT,
    WARNING_BEFORE_CLOSE,
    WINDOW_TITLE,
)
from core.drowsiness_analyzer import DrowsinessAnalyzer
from core.hud_renderer import render_hud
from core.recognition_policy import evaluate_recognition_window
from detection.mediapipe_detector import detect_face_features
from detection.predictor import predict_proba_dict
from detection.head_pose import get_head_pose
from detection.eye_calibration import eye_calibrator
from config.vehicle_config import VEHICLE_ID, VEHICLE_NAME
from services.location_service import (
    get_cached_rest_stop,
    prefetch_nearest_rest_stop_async,
    set_cached_rest_stop,
)
from services.realtime_client import (
    fetch_driver_rest_stop_from_server,
    push_device_heartbeat,
    push_realtime_alert,
    push_realtime_alert_status,
)
from services.offline_outbox import offline_outbox
from services.storage_service import upload_snapshot_to_supabase

from database.mysql_service import (
    db,
    save_detection_log,
    luu_anh_canh_bao,
    tao_phien_lai_xe,
    lay_phien_dang_lai,
    cap_nhat_mat_dau,
    reset_mat_dau,
    dong_phien_lai_xe,
    luu_nguoi_la,
    lay_tai_xe_theo_id,
    kiem_tra_tai_xe_duoc_phan_cong_xe,
)

from alerts.snapshot import save_snapshot
from face_auth.recognize_driver import recognize_driver

from alerts.smart_voice import (
    driver_found_voice,
    fatigue_warning,
    drowsy_with_rest_warning,
    long_drive_warning,
    dangerous_time_warning,
    nearby_rest_warning,
    safe_speak,
    session_close_warning,
    unknown_driver_warning,
    wrong_vehicle_driver_warning,
    distraction_warning,
)


# THƯ MỤC / LOG

os.makedirs("logs", exist_ok=True)
os.makedirs("snapshots", exist_ok=True)

log_file = "logs/detection_log.csv"

if not os.path.exists(log_file):
    with open(log_file, mode="w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "ThoiGian",
                "EAR",
                "MAR",
                "SoLanNhayMat",
                "PERCLOS",
                "Pitch",
                "RiskScore",
                "TrangThai",
            ]
        )


def save_log_csv(ear, mar, blink, perclos, pitch, risk_score, status):
    with open(log_file, mode="a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                round(ear, 3),
                round(mar, 3),
                blink,
                round(perclos, 3),
                round(pitch, 2),
                risk_score,
                status,
            ]
        )



# HANG DOI GHI DB NEN (CHONG LAG CAMERA)

_db_queue = queue.Queue(maxsize=100)


def _db_worker():
    while True:
        task = _db_queue.get()
        try:
            fn, args, kwargs = task
            fn(*args, **kwargs)
        except Exception as e:
            print("Async DB task error:", e)
        finally:
            _db_queue.task_done()


_db_worker_thread = threading.Thread(target=_db_worker, daemon=True)
_db_worker_thread.start()


_db_queue_dropped_count = 0


def enqueue_db_task(fn, *args, **kwargs):
    global _db_queue_dropped_count
    try:
        _db_queue.put_nowait((fn, args, kwargs))
    except queue.Full:
        _db_queue_dropped_count += 1
        # H3: Khong bao gio bo qua canh bao quan trong khi queue day -> ghi thang xuong offline_outbox ben vung
        if fn is _send_or_queue_alert:
            try:
                offline_outbox.enqueue(
                    "alert_event",
                    {
                        "event_type": kwargs.get("event_type") or (args[0] if len(args) > 0 else "BUON_NGU"),
                        "driver_name": kwargs.get("driver_name") or (args[1] if len(args) > 1 else ""),
                        "vehicle_name": kwargs.get("vehicle_name") or (args[2] if len(args) > 2 else ""),
                        "message": kwargs.get("message") or (args[3] if len(args) > 3 else ""),
                        "snapshot_path": kwargs.get("snapshot_path"),
                        "risk_score": kwargs.get("risk_score", 0),
                        "tai_xe_id": kwargs.get("tai_xe_id"),
                        "xe_id": kwargs.get("xe_id"),
                        "phien_id": kwargs.get("phien_id"),
                        "event_id": kwargs.get("event_id") or str(uuid.uuid4()),
                        "source": "edge_main",
                        "device_id": DEVICE_ID,
                        "occurred_at": datetime.now(timezone.utc).isoformat(),
                        "payload_version": "1.0",
                    },
                )
                print("DB queue full -> da luu canh bao quan trong vao offline_outbox")
                return
            except Exception as outbox_err:
                print("Luu canh bao vao offline_outbox khi queue day that bai:", outbox_err)
        print(f"DB queue full (dropped={_db_queue_dropped_count}), bo qua task khong khan cap de giu FPS")


DEVICE_ID = os.getenv("DEVICE_ID", f"cam-xe-{VEHICLE_ID}-{socket.gethostname()}")
EDGE_KIOSK_MODE = os.getenv("EDGE_KIOSK_MODE", "false").lower() == "true"
HEARTBEAT_INTERVAL = 20
OUTBOX_FLUSH_INTERVAL = 15
CAMERA_OCCLUSION_ALERT_SECONDS = 180  # AI-02: Canh bao che/mat camera sau 3 phut


_terminate_requested = False


def _handle_process_termination(signum, _frame):
    """FIX-02: Dat co tat an toan de main loop tu dong giai phong camera va gui PROCESS_TERMINATED (tranh deadlock lock)."""
    global _terminate_requested
    _terminate_requested = True


signal.signal(signal.SIGINT, _handle_process_termination)
signal.signal(signal.SIGTERM, _handle_process_termination)


def _send_or_queue_alert(
    event_type,
    driver_name,
    vehicle_name,
    message,
    snapshot_path=None,
    risk_score=0,
    tai_xe_id=None,
    xe_id=None,
    phien_id=None,
    event_id=None,
):
    eid = event_id or str(uuid.uuid4())
    occurred = datetime.now(timezone.utc).isoformat()
    status_res = push_realtime_alert_status(
        event_type=event_type,
        driver_name=driver_name,
        vehicle_name=vehicle_name,
        message=message,
        snapshot_path=snapshot_path,
        risk_score=risk_score,
        tai_xe_id=tai_xe_id,
        xe_id=xe_id,
        phien_id=phien_id,
        event_id=eid,
        source="edge_main",
        device_id=DEVICE_ID,
        occurred_at=occurred,
        payload_version="1.0",
    )
    if status_res == "RETRY":
        offline_outbox.enqueue(
            "alert_event",
            {
                "event_type": event_type,
                "driver_name": driver_name,
                "vehicle_name": vehicle_name,
                "message": message,
                "snapshot_path": snapshot_path,
                "risk_score": risk_score,
                "tai_xe_id": tai_xe_id,
                "xe_id": xe_id,
                "phien_id": phien_id,
                "event_id": eid,
                "device_id": DEVICE_ID,
                "occurred_at": occurred,
                "payload_version": "1.0",
            },
            event_id=eid,
        )


def _save_or_queue_detection_log(tai_xe_id, xe_id, status, ear, mar, risk_score):
    ok = False
    try:
        res = save_detection_log(
            tai_xe_id=tai_xe_id,
            xe_id=xe_id,
            status=status,
            ear=ear,
            mar=mar,
            risk_score=risk_score,
        )
        ok = res is not False
    except Exception as e:
        print("save_detection_log failed, luu vao offline outbox:", e)
        ok = False

    if not ok:
        offline_outbox.enqueue(
            "detection_log",
            {
                "tai_xe_id": tai_xe_id,
                "xe_id": xe_id,
                "status": status,
                "ear": round(float(ear), 4),
                "mar": round(float(mar), 4),
                "risk_score": int(risk_score),
            },
        )


def _flush_offline_outbox():
    def _handle_alert(payload):
        return push_realtime_alert_status(
            event_type=payload.get("event_type", "CANH_BAO"),
            driver_name=payload.get("driver_name"),
            vehicle_name=payload.get("vehicle_name"),
            message=payload.get("message", ""),
            snapshot_path=payload.get("snapshot_path"),
            risk_score=payload.get("risk_score", 0),
            tai_xe_id=payload.get("tai_xe_id"),
            xe_id=payload.get("xe_id"),
            phien_id=payload.get("phien_id"),
            event_id=payload.get("event_id"),
            source="edge_outbox_replay",
            device_id=payload.get("device_id") or DEVICE_ID,
            occurred_at=payload.get("occurred_at"),
            payload_version=payload.get("payload_version") or "1.0",
        )

    def _handle_detection_log(payload):
        res = save_detection_log(
            tai_xe_id=payload.get("tai_xe_id"),
            xe_id=payload.get("xe_id"),
            status=payload.get("status"),
            ear=payload.get("ear", 0.0),
            mar=payload.get("mar", 0.0),
            risk_score=payload.get("risk_score", 0),
        )
        return res is not False

    sent = offline_outbox.flush(
        {
            "alert_event": _handle_alert,
            "detection_log": _handle_detection_log,
        },
        max_batch=25,
    )
    if sent > 0:
        print(f"OfflineOutbox: da dong bo lai {sent} su kien len server.")


def _upload_and_record_unknown(local_path, xe_id, ghi_chu, event_type, driver_name):
    final_path = upload_snapshot_to_supabase(local_path)
    try:
        luu_nguoi_la(
            xe_id=xe_id,
            duong_dan_anh=final_path,
            ghi_chu=ghi_chu,
        )
    except Exception as e:
        print("Loi luu nguoi la:", e)
    _send_or_queue_alert(
        event_type=event_type,
        driver_name=driver_name,
        vehicle_name=VEHICLE_NAME,
        message=ghi_chu,
        snapshot_path=final_path,
        risk_score=10,
        tai_xe_id=None,
        xe_id=xe_id,
        phien_id=None,
    )


def _upload_and_record_drowsy_snapshot(
    local_path,
    tai_xe_id,
    xe_id,
    nguoi_lai_hop_le,
    ten_hien_thi,
    risk_score,
    phien_id=None,
):
    final_path = upload_snapshot_to_supabase(local_path)
    try:
        if nguoi_lai_hop_le and tai_xe_id:
            luu_anh_canh_bao(
                tai_xe_id=tai_xe_id,
                xe_id=xe_id,
                duong_dan_anh=final_path,
            )
        else:
            luu_nguoi_la(
                xe_id=xe_id,
                duong_dan_anh=final_path,
                ghi_chu=(
                    f"Nguoi lai khong hop le co dau hieu buon ngu. "
                    f"Ten hien thi: {ten_hien_thi}"
                ),
            )
    except Exception as e:
        print("Loi luu anh canh bao:", e)

    _send_or_queue_alert(
        event_type="BUON_NGU",
        driver_name=ten_hien_thi,
        vehicle_name=VEHICLE_NAME,
        message=f"Ảnh chụp cảnh báo buồn ngủ của {ten_hien_thi}",
        snapshot_path=final_path,
        risk_score=risk_score,
        tai_xe_id=tai_xe_id if nguoi_lai_hop_le else None,
        xe_id=xe_id,
        phien_id=phien_id if nguoi_lai_hop_le else None,
    )


# GỢI Ý ĐIỂM DỪNG (KHONG BLOCK CAMERA)

prefetch_nearest_rest_stop_async()


def lay_text_diem_dung():
    try:
        rest_stop = get_cached_rest_stop()

        if rest_stop:
            place_name = rest_stop["name"].split(",")[0]
            distance_km = rest_stop["distance_km"]
            return f"{place_name}, cách khoảng {distance_km} ki lô mét"

        return None

    except Exception as e:
        print("Loi lay diem dung:", e)
        return None


def _sync_rest_stop_from_server(tai_xe_id):
    """
    Luong nen dong bo tram xang / tram nghi gan nhat tu GPS that cua dien thoai tai xe qua Server.
    Khong bao gio chan canh bao buon ngu offline tren xe.
    """
    try:
        info = fetch_driver_rest_stop_from_server(tai_xe_id, consume=True)
        if not info:
            return
        nearest = info.get("nearest_stop")
        if info.get("has_real_gps"):
            stop_timestamp = "rest_stops_updated_at" if nearest else "location_updated_at"
            set_cached_rest_stop(nearest, fetched_at=info.get(stop_timestamp))
        if info.get("should_announce") and info.get("voice_text"):
            safe_speak(
                f"Đã định vị vị trí GPS. Gần đây có {info['voice_text']}. Hãy dừng xe nghỉ ngơi."
            )
    except Exception:
        pass



# RESET BỘ ĐẾM BUỒN NGỦ

analyzer = DrowsinessAnalyzer(ear_only_fatigue=True)


def reset_bo_dem_buon_ngu():
    analyzer.reset_counters()


def reset_calibration_va_nhan_dien():
    """
    Reset khi xe chuyển từ TẠM DỪNG sang CHẠY lại.

    Sau khi reset:
    - Chưa có khuôn mặt thì chưa đếm 3 giây.
    - Khi bắt được khuôn mặt mới calibration mắt 3 giây.
    - Trong 3 giây calibration chưa nhận diện tài xế và chưa chạy AI buồn ngủ.
    """
    global tai_xe_hien_tai
    global ten_tai_xe
    global driver_locked
    global nguoi_lai_hop_le
    global unknown_start_time
    global face_missing_start_time
    global occlusion_alert_sent
    global last_auth_check_time
    global auth_scan_start_time
    global auth_hits
    global auth_driver_names
    global auth_done
    global auth_failed_logged

    eye_calibrator.reset()

    tai_xe_hien_tai = None
    ten_tai_xe = "CHUA XAC DINH"
    driver_locked = False
    nguoi_lai_hop_le = False
    unknown_start_time = None
    face_missing_start_time = None
    occlusion_alert_sent = False
    last_auth_check_time = 0
    auth_scan_start_time = None
    auth_hits = {}
    auth_driver_names = {}
    auth_done = False
    auth_failed_logged = False



def khoa_tai_xe_hop_le(tai_xe_id, ten_nhan_dien):
    """
    Khóa tài xế sau khi đã nhận diện ổn định trong AUTH_SCAN_SECONDS.
    Sau khi khóa, hệ thống không nhận diện lại liên tục nữa.
    """
    global tai_xe_hien_tai
    global ten_tai_xe
    global driver_locked
    global nguoi_lai_hop_le
    global phien_hien_tai
    global close_warning_spoken
    global auth_done

    tai_xe_hien_tai = tai_xe_id
    ten_tai_xe = ten_nhan_dien
    nguoi_lai_hop_le = True
    driver_locked = True
    auth_done = True

    phien = lay_phien_dang_lai(tai_xe_hien_tai)

    if phien:
        phien_hien_tai = phien["id"]
        reset_mat_dau(phien_hien_tai)
        close_warning_spoken = False
    else:
        phien_hien_tai = tao_phien_lai_xe(
            tai_xe_hien_tai,
            VEHICLE_ID,
        )
        print("Da tao phien moi")

    print(f"Da khoa tai xe: {ten_tai_xe}")
    driver_found_voice(ten_tai_xe)


def khoa_nguoi_lai_khong_hop_le(frame=None, ghi_chu="Nguoi lai chua xac thuc hoac khong co trong he thong"):
    """
    Chốt phiên hiện tại là người lái không hợp lệ.

    Quan trọng:
    - Không reset auth_scan_start_time.
    - Không đặt auth_done = False.
    - Nhờ vậy hệ thống KHÔNG chạy lại vòng nhận diện 3 giây liên tục.
    - Chỉ khi bấm phím 1 tạm dừng rồi phím 2 chạy lại mới reset và nhận diện lại.
    """
    global tai_xe_hien_tai
    global ten_tai_xe
    global driver_locked
    global nguoi_lai_hop_le
    global auth_done
    global auth_failed_logged
    global last_unknown_log

    tai_xe_hien_tai = None
    ten_tai_xe = "NGUOI LA / CHUA XAC THUC"
    nguoi_lai_hop_le = False
    driver_locked = True
    auth_done = True

    current_time = time.time()

    # P0-01: Chi chup anh nguoi la da xac dinh, khong phat lenh cam lai hay tu dong lap vi pham.
    if not auth_failed_logged:
        if frame is not None and current_time - last_unknown_log > UNKNOWN_LOG_INTERVAL:
            duong_dan_anh = save_snapshot(frame)

            enqueue_db_task(
                _upload_and_record_unknown,
                local_path=duong_dan_anh,
                xe_id=VEHICLE_ID,
                ghi_chu=ghi_chu,
                event_type="NGUOI_LA",
                driver_name=ten_tai_xe,
            )

            last_unknown_log = current_time

        auth_failed_logged = True


def khoa_tai_xe_sai_xe(tai_xe_id, ten_nhan_dien, frame=None):
    """
    Nhận diện được người trong hệ thống nhưng người đó không thuộc xe mặc định hiện tại.

    Hành vi:
    - Chốt kết quả cho phiên chạy này là SAI XE.
    - Không nhận diện lại liên tục.
    - Cảnh báo sai xe và lưu vào mục người lái không hợp lệ.
    - Chỉ khi bấm phím 1 rồi phím 2 mới reset và nhận diện lại.
    """
    global tai_xe_hien_tai
    global ten_tai_xe
    global driver_locked
    global nguoi_lai_hop_le
    global auth_done
    global auth_failed_logged
    global last_unknown_log

    tai_xe_hien_tai = None
    ten_tai_xe = f"SAI XE: {ten_nhan_dien}"
    nguoi_lai_hop_le = False
    driver_locked = True
    auth_done = True

    current_time = time.time()

    if not auth_failed_logged:
        print(f"Tai xe sai xe: {ten_nhan_dien} - ID: {tai_xe_id}")
        wrong_vehicle_driver_warning(ten_nhan_dien)

        if frame is not None and current_time - last_unknown_log > UNKNOWN_LOG_INTERVAL:
            duong_dan_anh = save_snapshot(frame)

            enqueue_db_task(
                _upload_and_record_unknown,
                local_path=duong_dan_anh,
                xe_id=VEHICLE_ID,
                ghi_chu=(
                    f"Nhan dien duoc {ten_nhan_dien} "
                    f"nhung tai xe nay khong duoc phan cong xe {VEHICLE_NAME}"
                ),
                event_type="SAI_XE",
                driver_name=ten_nhan_dien,
            )

            last_unknown_log = current_time

        auth_failed_logged = True



# CAMERA (HO TRO CA WEBCAM 0/1 LAN CAMERA IP/RTSP TREN XE)

print(f"Dang mo camera ({CAMERA_SOURCE})...", flush=True)

if isinstance(CAMERA_SOURCE, int):
    if os.name == "nt":
        cap = cv2.VideoCapture(CAMERA_SOURCE, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap = cv2.VideoCapture(CAMERA_SOURCE)
    else:
        cap = cv2.VideoCapture(CAMERA_SOURCE)
else:
    cap = cv2.VideoCapture(CAMERA_SOURCE, cv2.CAP_FFMPEG)
    if not cap.isOpened():
        cap = cv2.VideoCapture(CAMERA_SOURCE)

if not cap.isOpened():
    print(
        f"Khong mo duoc camera ({CAMERA_SOURCE})! "
        "Hay kiem tra quyen webcam, link RTSP/HTTP hoac dong ung dung khac dang dung camera.",
        flush=True,
    )
    exit()

cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)
cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

cv2.namedWindow(WINDOW_TITLE, cv2.WINDOW_NORMAL)
print("Da mo camera thanh cong! Nhan 1 (Dung), 2 (Chay), Q (Thoat).", flush=True)


# NGƯỠNG CÁ NHÂN SAU CALIBRATION

# EAR được chuẩn hoá bởi eye_calibrator trong 3 giây đầu sau khi bắt được mặt.
# Sau khi chuẩn hoá, vẫn dùng ngưỡng 0.20 để xét mắt nhắm.
personal_ear_threshold = EAR_THRESHOLD
personal_mar_threshold = MAR_THRESHOLD
personal_pitch_limit = PITCH_LIMIT


# TIME

start_time = time.time()
drive_start_time = time.time()
prev_time = time.time()


# TRẠNG THÁI XE

xe_dang_chay = True


# DRIVER AUTH

tai_xe_hien_tai = None
ten_tai_xe = "CHUA XAC DINH"

driver_locked = False
nguoi_lai_hop_le = False

phien_hien_tai = None
close_warning_spoken = False

unknown_start_time = None
last_unknown_log = 0

last_auth_check_time = 0

auth_scan_start_time = None
auth_hits = {}
auth_driver_names = {}

# True nghĩa là đã chốt kết quả nhận diện cho phiên xe đang chạy.
# Nếu nhận diện thất bại thì vẫn chốt là người lạ/không hợp lệ,
# không chạy lại vòng 3 giây liên tục. Chỉ bấm 1 rồi bấm 2 mới nhận diện lại.
auth_done = False
auth_failed_logged = False

face_missing_start_time = None
occlusion_alert_sent = False


# COUNTER

blink_count = 0
drowsy_count = 0

last_drowsy_count_time = 0
drowsy_frames = 0
head_down_frames = 0
yawn_frames = 0

last_snapshot_time = 0

eye_closed = False
drowsy_start_time = None
head_down_start_time = None

last_saved_status = None
last_save_time = 0


# COOLDOWN CẢNH BÁO

last_fatigue_warning_time = 0
last_drowsy_warning_time = 0
last_rest_warning_time = 0
last_dangerous_time_warning_time = 0
last_long_drive_warning_time = 0
last_heartbeat_time = 0
last_outbox_flush_time = 0
last_rest_stop_sync_time = 0


# PERCLOS

eye_window = deque(maxlen=300)



# MAIN LOOP

session_face_lost_marked = False

try:
 while not _terminate_requested:

    success, frame = cap.read()

    if not success:
        break

    frame = cv2.flip(frame, 1)

    # Frame sạch dùng riêng cho nhận diện tài xế.
    # Không dùng frame đã vẽ landmark để tránh làm giảm độ chính xác.
    frame_auth = frame.copy()

    h, w, _ = frame.shape

    status = "KHONG TIM THAY MAT"
    color = (255, 255, 255)

    risk_score = 0
    fatigue_score = analyzer.fatigue_score
    reasons = []
    ai_probs = {"awake": 100.0, "fatigue": 0.0, "drowsy": 0.0}
    blink_rate_per_min = 0
    yawn_count_3m = 0
    ear = 0
    mar = 0
    pitch = 0
    yaw = 0
    perclos = 0
    confidence = 0
    prediction = None
    is_real_drowsy = False
    left_ear = 0
    right_ear = 0
    face_landmarks = None

    
    # XE TẠM DỪNG
    
    # Khi xe tạm dừng thì KHÔNG detect face, KHÔNG nhận diện tài xế,
    # KHÔNG calibration và KHÔNG chạy AI buồn ngủ.
    if not xe_dang_chay:
        status = "XE DUNG"
        color = (0, 255, 255)

        reset_bo_dem_buon_ngu()

        cv2.putText(
            frame,
            "XE DANG TAM DUNG - KHONG NHAN DIEN KHUON MAT",
            (30, 80),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 255),
            2,
        )

    else:

        
        # DETECT FACE
        
        face_landmarks, ear, mar, frame, left_ear, right_ear = detect_face_features(
            frame,
            return_eye_detail=True
        )
        if face_landmarks is None:
            analyzer.reset_frame_continuity()
    
    # CALIBRATION 3 GIÂY ĐẦU
    
    if face_landmarks is not None and not eye_calibrator.ready:
        eye_calibrator.update(left_ear, right_ear)

        info = eye_calibrator.get_info()

        cv2.putText(
            frame,
            f"CALIBRATING EYES: {info['progress']}%",
            (30, 140),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 255),
            2,
        )

        cv2.putText(
            frame,
            "Nhin thang va mo mat binh thuong",
            (30, 175),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (0, 255, 255),
            2,
        )

        cv2.imshow(WINDOW_TITLE, frame)

        key_calibration = cv2.waitKey(1) & 0xFF

        if key_calibration == ord("q"):
            if EDGE_KIOSK_MODE:
                print("EDGE_KIOSK_MODE=true: Vo hieu hoa phim Q trong luc calibration.")
            else:
                break

        elif key_calibration == ord("1"):
            if EDGE_KIOSK_MODE:
                print("EDGE_KIOSK_MODE=true: Vo hieu hoa phim 1 trong luc calibration.")
            else:
                xe_dang_chay = False
                reset_bo_dem_buon_ngu()
                reset_calibration_va_nhan_dien()
                ten_tai_xe = "XE TAM DUNG"
                print("Da chuyen sang che do XE DUNG - tam dung calibration va nhan dien")

        continue
    
    # KHÔNG TÌM THẤY MẶT
    
    if xe_dang_chay and not face_landmarks:

        status = "KHONG TIM THAY MAT"
        color = (255, 255, 255)

        if face_missing_start_time is None:
            face_missing_start_time = time.time()
            occlusion_alert_sent = False

        # AI-02: Canh bao som neu mat khuon mat / che camera lien tuc >= 3 phut khi xe dang chay
        missing_elapsed = time.time() - face_missing_start_time
        if missing_elapsed >= CAMERA_OCCLUSION_ALERT_SECONDS and not occlusion_alert_sent:
            occlusion_alert_sent = True
            enqueue_db_task(
                _send_or_queue_alert,
                event_type="CHE_CAMERA",
                driver_name=ten_tai_xe,
                vehicle_name=VEHICLE_NAME,
                message=(
                    f"Mất khuôn mặt / nghi che camera liên tục {int(missing_elapsed // 60)} phút "
                    f"trên xe {VEHICLE_NAME}"
                ),
                snapshot_path=None,
                risk_score=6,
                tai_xe_id=tai_xe_hien_tai if nguoi_lai_hop_le else None,
                xe_id=VEHICLE_ID,
                phien_id=phien_hien_tai if nguoi_lai_hop_le else None,
            )

        # Khi đã khóa tài xế thì KHÔNG nhận diện lại chỉ vì mất mặt vài giây.
        # Tài xế chỉ được nhận diện lại khi bấm phím 1 tạm dừng rồi phím 2 chạy lại.

        # Nếu xe đang dừng thì không xử lý mất dấu phiên
        # Chi ghi DB 1 lan khi chuyen sang trang thai mat dau & dung bo dem local tranh lech mui gio UTC/UTC+7
        if xe_dang_chay and phien_hien_tai:
            if not session_face_lost_marked:
                session_face_lost_marked = True
                enqueue_db_task(cap_nhat_mat_dau, phien_hien_tai)

            lost_seconds = time.time() - face_missing_start_time
            remaining = LOST_TIMEOUT - lost_seconds

            if remaining <= WARNING_BEFORE_CLOSE and not close_warning_spoken:
                session_close_warning()
                close_warning_spoken = True

            if lost_seconds > LOST_TIMEOUT:
                dong_phien_lai_xe(phien_hien_tai, ly_do_ket_thuc="AUTO_MAT_DAU_30P")
                print("Da dong phien (AUTO_MAT_DAU_30P)")

                phien_hien_tai = None
                driver_locked = False
                nguoi_lai_hop_le = False
                tai_xe_hien_tai = None
                ten_tai_xe = "CHUA XAC DINH"
                auth_done = False
                close_warning_spoken = False
                session_face_lost_marked = False

    
    # CÓ KHUÔN MẶT
    
    if face_landmarks:

        # SVM uses calibrated EAR. The displayed EAR and fatigue thresholds use the same raw value.
        model_ear = eye_calibrator.normalize_ear(left_ear, right_ear) if eye_calibrator.ready else ear

        face_missing_start_time = None
        occlusion_alert_sent = False

        # Tài xế quay lại thì chỉ reset DB đúng 1 lần khi trước đó đang ở trạng thái mất dấu
        if xe_dang_chay and phien_hien_tai and session_face_lost_marked:
            session_face_lost_marked = False
            enqueue_db_task(reset_mat_dau, phien_hien_tai)
            close_warning_spoken = False

        
        # NHẬN DIỆN TÀI XẾ TRONG VÀI GIÂY RỒI KHÓA
        
        current_auth_time = time.time()

        if not auth_done:

            # Bắt đầu scan đúng 1 lần sau khi calibration xong.
            # Không reset biến này khi nhận diện thất bại, nếu reset sẽ bị lặp 3 giây hoài.
            if auth_scan_start_time is None:
                auth_scan_start_time = current_auth_time
                auth_hits = {}
                auth_driver_names = {}
                auth_clear_unmatched_hits = 0
                auth_directory_error = False
                last_auth_check_time = 0
                ten_tai_xe = "DANG NHAN DIEN TAI XE..."
                print(f"Bat dau nhan dien tai xe trong {AUTH_SCAN_SECONDS} giay")

            elapsed_auth = current_auth_time - auth_scan_start_time
            remaining_auth = max(0, AUTH_SCAN_SECONDS - elapsed_auth)

            # Trong thời gian scan, cứ mỗi AUTH_CHECK_INTERVAL giây nhận diện 1 lần.
            if elapsed_auth < AUTH_SCAN_SECONDS:

                if current_auth_time - last_auth_check_time >= AUTH_CHECK_INTERVAL:
                    last_auth_check_time = current_auth_time

                    # Nhận diện bằng frame sạch, không dùng frame đã vẽ landmark.
                    try:
                        tai_xe_id_nhan_dien, similarity = recognize_driver(frame_auth)
                    except Exception as e:
                        print("MAIN FACE RECOGNIZE ERROR:", e)
                        tai_xe_id_nhan_dien, similarity = None, 0.0
                        auth_directory_error = True

                    print("MAIN FACE RESULT:", tai_xe_id_nhan_dien, similarity)

                    if tai_xe_id_nhan_dien:
                        try:
                            thong_tin_tai_xe = lay_tai_xe_theo_id(tai_xe_id_nhan_dien)
                        except Exception as e:
                            print("DB DRIVER LOOKUP ERROR:", e)
                            thong_tin_tai_xe = None
                            auth_directory_error = True

                        if thong_tin_tai_xe:
                            ten_nhan_dien = thong_tin_tai_xe["ho_ten"]
                            auth_hits[tai_xe_id_nhan_dien] = auth_hits.get(tai_xe_id_nhan_dien, 0) + 1
                            auth_driver_names[tai_xe_id_nhan_dien] = ten_nhan_dien
                            ten_tai_xe = f"DANG NHAN DIEN: {ten_nhan_dien}"
                        else:
                            auth_directory_error = True
                            ten_tai_xe = "DANG NHAN DIEN / CHUA TAI DUOC DANH SACH"
                    else:
                        # Chi dem la khuon mat ngoai danh sach neu khung hinh co mat ro net va khong mo/toi
                        if face_landmarks is not None and not auth_directory_error:
                            gray_chk = cv2.cvtColor(frame_auth, cv2.COLOR_BGR2GRAY)
                            bright_ok = float(gray_chk.mean()) >= 35.0
                            sharp_ok = float(cv2.Laplacian(gray_chk, cv2.CV_64F).var()) >= 20.0
                            if bright_ok and sharp_ok:
                                auth_clear_unmatched_hits += 1
                        ten_tai_xe = "DANG NHAN DIEN / QUAN SAT..."

            # Hết thời gian scan -> danh gia theo chinh sach P0-01
            if elapsed_auth >= AUTH_SCAN_SECONDS:
                rec_eval = evaluate_recognition_window(
                    auth_hits=auth_hits,
                    auth_driver_names=auth_driver_names,
                    min_hits=AUTH_MIN_HITS,
                    clear_unmatched_hits=auth_clear_unmatched_hits,
                    directory_error=auth_directory_error,
                )

                if rec_eval["decision"] == "REGISTERED_DRIVER":
                    # P0-01: Tai xe da dang ky luon la nguoi trong danh sach, khong chup anh nguoi la/sai xe
                    khoa_tai_xe_hop_le(rec_eval["driver_id"], rec_eval["driver_name"])
                elif rec_eval["decision"] == "CONFIRMED_STRANGER":
                    khoa_nguoi_lai_khong_hop_le(
                        frame=frame_auth,
                        ghi_chu=rec_eval["reason"],
                    )
                else:
                    # Chua du du lieu (mo, thieu mat, chua on dinh, loi DB): tiep tuc quan sat, khong luu anh nguoi la
                    auth_scan_start_time = None
                    ten_tai_xe = "DANG QUAN SAT..."

            # Trong lúc chưa chốt kết quả nhận diện thì chưa chạy AI buồn ngủ.
            if not auth_done:
                status = "DANG NHAN DIEN TAI XE"
                color = (0, 255, 255)

                cv2.putText(
                    frame,
                    f"DANG NHAN DIEN TAI XE: {max(0, int(remaining_auth + 1))}s",
                    (30, 140),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 255, 255),
                    2,
                )

                cv2.putText(
                    frame,
                    "Nhan dien xong se khoa cho den khi xe tam dung/chay lai",
                    (30, 175),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 255),
                    2,
                )

                cv2.imshow(WINDOW_TITLE, frame)

                key_auth = cv2.waitKey(1) & 0xFF

                if key_auth == ord("q"):
                    if EDGE_KIOSK_MODE:
                        print("EDGE_KIOSK_MODE=true: Vo hieu hoa phim Q trong luc nhan dien tai xe.")
                    else:
                        break

                elif key_auth == ord("1"):
                    if EDGE_KIOSK_MODE:
                        print("EDGE_KIOSK_MODE=true: Vo hieu hoa phim 1 trong luc nhan dien tai xe.")
                    else:
                        xe_dang_chay = False
                        status = "XE DUNG"
                        color = (0, 255, 255)

                        reset_bo_dem_buon_ngu()
                        reset_calibration_va_nhan_dien()
                        ten_tai_xe = "XE TAM DUNG"

                        print("Da chuyen sang che do XE DUNG - tam dung nhan dien khuon mat")

                continue

        # Nếu đã chốt là người lạ/không hợp lệ thì KHÔNG nhận diện lại nữa.
        # Hệ thống chỉ nhận diện lại khi bấm 1 tạm dừng rồi bấm 2 chạy lại.
        
        # HEAD POSE

        pitch, yaw = get_head_pose(face_landmarks, w, h)

        # TIME FACTOR

        now = time.time()
        current_hour = datetime.now().hour
        is_dangerous_hour = (0 <= current_hour <= 5) or (13 <= current_hour <= 15)
        drive_hours = (now - drive_start_time) / 3600.0
        is_long_drive = drive_hours > 2.0

        if is_dangerous_hour and (
            now - last_dangerous_time_warning_time >= DANGEROUS_TIME_WARNING_INTERVAL
        ):
            dangerous_time_warning()
            last_dangerous_time_warning_time = now

        if is_long_drive and (
            now - last_long_drive_warning_time >= LONG_DRIVE_WARNING_INTERVAL
        ):
            long_drive_warning()
            last_long_drive_warning_time = now

        # AI PREDICT (3-CLASS PROBABILITIES, TU DONG HO TRO 2 HOAC 5 DAC TRUNG)

        current_perclos = (
            sum(analyzer.eye_window) / len(analyzer.eye_window)
            if len(analyzer.eye_window) >= MIN_PERCLOS_FRAMES
            else 0.0
        )
        ai_out = predict_proba_dict(
            ear=model_ear,
            mar=mar,
            pitch=pitch,
            yaw=yaw,
            perclos=current_perclos,
        )
        prediction = ai_out["prediction"]
        confidence = ai_out["confidence"]

        # MULTI-FACTOR DRIVER STATE ENGINE

        analysis = analyzer.update(
            ear=ear,
            mar=mar,
            pitch=pitch,
            yaw=yaw,
            prediction=prediction,
            confidence=confidence,
            probs=ai_out["probs"],
            now=now,
        )

        status = analysis["status"]
        color = analysis["status_color"]
        fatigue_score = analysis["fatigue_score"]
        risk_score = analysis["risk_score"]
        is_real_drowsy = analysis["is_real_drowsy"]
        reasons = analysis["reasons"]
        perclos = analysis["perclos"]
        ai_probs = analysis["ai_probs"]
        blink_count = analysis["blink_count"]
        blink_rate_per_min = analysis["blink_rate_per_min"]
        yawn_count_3m = analysis["yawn_count_3m"]
        drowsy_count = analysis["drowsy_count"]

        # FINAL DECISION & ALERTS

        if status == "BUON NGU":

            if now - last_drowsy_warning_time >= DROWSY_WARNING_INTERVAL:

                rest_text = lay_text_diem_dung()
                drowsy_with_rest_warning(rest_text)

                reason_str = ", ".join(reasons) if reasons else "BUON NGU"
                enqueue_db_task(
                    _send_or_queue_alert,
                    event_type="BUON_NGU",
                    driver_name=ten_tai_xe,
                    vehicle_name=VEHICLE_NAME,
                    message=f"Tài xế {ten_tai_xe} buồn ngủ ({reason_str} | Fatigue {fatigue_score:.0f}%)",
                    snapshot_path=None,
                    risk_score=risk_score,
                    tai_xe_id=tai_xe_hien_tai if nguoi_lai_hop_le else None,
                    xe_id=VEHICLE_ID,
                    phien_id=phien_hien_tai if nguoi_lai_hop_le else None,
                )

                last_drowsy_warning_time = now
                last_rest_warning_time = now

            current_snapshot_time = time.time()
            duong_dan_anh = None

            if current_snapshot_time - last_snapshot_time > SNAPSHOT_INTERVAL:
                duong_dan_anh = save_snapshot(frame)
                last_snapshot_time = current_snapshot_time

            if duong_dan_anh:
                enqueue_db_task(
                    _upload_and_record_drowsy_snapshot,
                    local_path=duong_dan_anh,
                    tai_xe_id=tai_xe_hien_tai,
                    xe_id=VEHICLE_ID,
                    nguoi_lai_hop_le=nguoi_lai_hop_le,
                    ten_hien_thi=ten_tai_xe,
                    risk_score=risk_score,
                    phien_id=phien_hien_tai if nguoi_lai_hop_le else None,
                )

        elif status == "MAT TAP TRUNG":
            distraction_warning()

        elif status == "MET MOI":

            if now - last_fatigue_warning_time >= FATIGUE_WARNING_INTERVAL:
                fatigue_warning()
                last_fatigue_warning_time = now

            if now - last_rest_warning_time >= REST_WARNING_INTERVAL:
                rest_text = lay_text_diem_dung()
                if rest_text:
                    nearby_rest_warning(rest_text)
                else:
                    nearby_rest_warning(
                        "Không tìm thấy địa điểm cụ thể. Hãy tấp vào vị trí an toàn gần nhất."
                    )
                last_rest_warning_time = now

        # SAVE DATABASE THÔNG MINH

        current_time = time.time()
        should_save = False

        if status in ["MET MOI", "BUON NGU", "MAT TAP TRUNG"]:
            if status != last_saved_status:
                should_save = True
            elif current_time - last_save_time > SAVE_INTERVAL:
                should_save = True

        if should_save and tai_xe_hien_tai and nguoi_lai_hop_le:
            enqueue_db_task(
                _save_or_queue_detection_log,
                tai_xe_id=tai_xe_hien_tai,
                xe_id=VEHICLE_ID,
                status=status,
                ear=ear,
                mar=mar,
                risk_score=risk_score,
            )

            last_saved_status = status
            last_save_time = current_time

    # FPS

    current = time.time()
    fps = int(1 / max(current - prev_time, 0.0001))
    prev_time = current
    runtime = int(time.time() - start_time)

    # P0-3: DEVICE HEARTBEAT (20s) & P0-4: OFFLINE OUTBOX FLUSH (15s)
    if current - last_heartbeat_time >= HEARTBEAT_INTERVAL:
        last_heartbeat_time = current
        enqueue_db_task(
            push_device_heartbeat,
            device_id=DEVICE_ID,
            xe_id=VEHICLE_ID,
            camera_source=str(CAMERA_SOURCE),
            fps=float(fps),
            status="ONLINE" if xe_dang_chay else "PAUSED",
            active_driver_id=tai_xe_hien_tai if nguoi_lai_hop_le else None,
            active_phien_id=phien_hien_tai if nguoi_lai_hop_le else None,
            outbox_pending=offline_outbox.count_pending(),
            dead_letter_count=offline_outbox.count_dead_letter(),
            firmware_version="edge-2.0",
        )

    if current - last_outbox_flush_time >= OUTBOX_FLUSH_INTERVAL:
        last_outbox_flush_time = current
        if offline_outbox.count_pending() > 0:
            enqueue_db_task(_flush_offline_outbox)

        if tai_xe_hien_tai is not None and (now - last_rest_stop_sync_time >= 5.0):
            last_rest_stop_sync_time = now
            enqueue_db_task(_sync_rest_stop_from_server, tai_xe_hien_tai)

    # DISPLAY HUD

    render_hud(
        frame=frame,
        ten_tai_xe=ten_tai_xe,
        auth_done=auth_done,
        nguoi_lai_hop_le=nguoi_lai_hop_le,
        vehicle_name=VEHICLE_NAME,
        xe_dang_chay=xe_dang_chay,
        ear=ear,
        mar=mar,
        blink_count=blink_count,
        perclos=perclos,
        pitch=pitch,
        yaw=yaw,
        confidence=confidence,
        risk_score=risk_score,
        fatigue_score=fatigue_score,
        status=status,
        status_color=color,
        reasons=reasons,
        ai_probs=ai_probs,
        blink_rate_per_min=blink_rate_per_min,
        yawn_count_3m=yawn_count_3m,
        drowsy_count=drowsy_count,
        fps=fps,
        runtime=runtime,
    )

    cv2.imshow(WINDOW_TITLE, frame)

    
    # PHÍM ĐIỀU KHIỂN
    
    key = cv2.waitKey(1) & 0xFF

    if key == ord("q"):
        if EDGE_KIOSK_MODE:
            print("EDGE_KIOSK_MODE=true: Vo hieu hoa phim Q (khong cho phep tat camera khi dang giam sat).")
        else:
            break

    elif key == ord("1"):
        if EDGE_KIOSK_MODE:
            print("EDGE_KIOSK_MODE=true: Vo hieu hoa phim 1 (khong cho phep tam dung camera thu cong).")
            continue

        xe_dang_chay = False
        status = "XE DUNG"
        color = (0, 255, 255)

        reset_bo_dem_buon_ngu()

        # Khi tạm dừng: không nhận diện khuôn mặt/tài xế ở các vòng lặp tiếp theo.
        reset_calibration_va_nhan_dien()
        ten_tai_xe = "XE TAM DUNG"

        print("Da chuyen sang che do XE DUNG - tam dung nhan dien khuon mat")

    elif key == ord("2"):

        xe_dang_chay = True
        drive_start_time = time.time()

        reset_bo_dem_buon_ngu()
        reset_calibration_va_nhan_dien()

        print("Da chuyen sang che do XE DANG CHAY - bat dau calibration lai khi thay khuon mat")


finally:
    if _terminate_requested:
        try:
            push_device_heartbeat(
                device_id=DEVICE_ID,
                xe_id=VEHICLE_ID,
                camera_source=str(CAMERA_SOURCE),
                fps=0.0,
                status="PROCESS_TERMINATED",
                outbox_pending=offline_outbox.count_pending(),
                dead_letter_count=offline_outbox.count_dead_letter(),
                firmware_version="edge-3.1",
            )
        except Exception:
            pass
    cap.release()
    cv2.destroyAllWindows()
