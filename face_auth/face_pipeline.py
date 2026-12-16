import base64
import math
import os
import shutil
import threading
import time
import uuid

import cv2
import mediapipe as mp
import numpy as np

from database.mysql_service import (
    lay_tai_xe_theo_id,
    luu_anh_khuon_mat,
    luu_nhieu_vector_khuon_mat,
)
from face_auth.embedding_service import (
    DEFAULT_DISTANCE_THRESHOLD,
    EMBEDDING_AVAILABLE,
    MIN_BRIGHTNESS,
    _face_detector,
    _face_encoder,
    _shape_predictor,
    decode_base64_image,
    extract_face_embedding,
    match_embedding,
)
from face_auth.recognize_driver import (
    _get_known_embeddings,
    _recognize_with_lbph,
    reload_face_embeddings,
    reload_lbph_model,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATASET_FACES_DIR = os.path.join(BASE_DIR, "dataset_faces")
MODEL_DIR = os.path.join(BASE_DIR, "model")
LBPH_MODEL_PATH = os.path.join(MODEL_DIR, "face_model.yml")
LBPH_LABEL_PATH = os.path.join(MODEL_DIR, "face_labels.txt")

# Nguong chat luong lam sach tu dong
MAX_BRIGHTNESS = 242.0
MIN_BLUR_LAPLACIAN = 20.0
MIN_FACE_SIZE_PX = 50
OUTLIER_DISTANCE_THRESHOLD = 0.44

# Nguong so khop khuon mat truc tiep voi anh chan dung tren CCCD
# Anh in tren the CCCD thuong cu hon/do phan giai thap hon anh camera truc tiep
CCCD_VERIFY_DISTANCE_THRESHOLD = 0.58

_mp_lock = threading.Lock()
_mp_face_detection = mp.solutions.face_detection
_mp_detector = _mp_face_detection.FaceDetection(min_detection_confidence=0.5)
_train_lock = threading.Lock()


def _detect_face_crop_mediapipe(frame_bgr):
    """
    Cat vung khuon mat 200x200 anh xam (giong face_auth/register_face.py tren laptop).
    Tra ve: (gray_200 | None, num_faces, face_wh)
    """
    h, w, _ = frame_bgr.shape
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    with _mp_lock:
        results = _mp_detector.process(rgb)

    if not results.detections:
        return None, 0, (0, 0)

    num_faces = len(results.detections)
    detection = results.detections[0]
    bbox = detection.location_data.relative_bounding_box
    x = int(bbox.xmin * w)
    y = int(bbox.ymin * h)
    bw = int(bbox.width * w)
    bh = int(bbox.height * h)

    padding = 20
    x1 = max(0, x - padding)
    y1 = max(0, y - padding)
    x2 = min(w, x + bw + padding)
    y2 = min(h, y + bh + padding)

    crop = frame_bgr[y1:y2, x1:x2]
    if crop.size == 0:
        return None, num_faces, (bw, bh)

    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray_200 = cv2.resize(gray, (200, 200))
    return gray_200, num_faces, (bw, bh)


def extract_cccd_face_embedding(frame_bgr):
    """
    Trich xuat vector 128D tu anh chan dung in tren mat truoc the CCCD.
    Ho tro upsample + can bang sang CLAHE vi anh tren the CCCD thuong nho.
    Tra ve: (embedding | None, preview_data_url | None, error | None)
    """
    if not EMBEDDING_AVAILABLE:
        return None, None, "Thư viện nhận diện khuôn mặt (dlib 128D) chưa sẵn sàng."

    if frame_bgr is None or frame_bgr.size == 0:
        return None, None, "Ảnh CCCD không hợp lệ."

    # Resize neu anh qua lon de tang toc xu ly
    h, w = frame_bgr.shape[:2]
    max_dim = max(h, w)
    work = frame_bgr
    if max_dim > 1400:
        scale = 1400.0 / max_dim
        work = cv2.resize(frame_bgr, (int(w * scale), int(h * scale)))

    rgb = cv2.cvtColor(work, cv2.COLOR_BGR2RGB)
    faces = _face_detector(rgb, 1)

    # Thu tang cuong tuong phan + upsample=2 neu anh chan dung tren the nho
    if len(faces) == 0:
        lab = cv2.cvtColor(work, cv2.COLOR_BGR2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
        cl = clahe.apply(l_ch)
        enhanced = cv2.cvtColor(cv2.merge((cl, a_ch, b_ch)), cv2.COLOR_LAB2BGR)
        rgb = cv2.cvtColor(enhanced, cv2.COLOR_BGR2RGB)
        faces = _face_detector(rgb, 2)

    if len(faces) == 0:
        return (
            None,
            None,
            "Không tìm thấy ảnh chân dung trên thẻ CCCD. Hãy chụp rõ mặt trước thẻ CCCD ở nơi đủ sáng, không bị lóa.",
        )

    # Chon khuon mat lon nhat tren the CCCD
    face_rect = max(faces, key=lambda r: r.width() * r.height())
    shape = _shape_predictor(rgb, face_rect)
    descriptor = _face_encoder.compute_face_descriptor(rgb, shape)
    embedding = np.array(descriptor, dtype=np.float64)

    if embedding.shape != (128,):
        return None, None, "Không thể trích xuất đặc trưng khuôn mặt từ ảnh CCCD."

    # Tao anh crop chan dung preview tra ve app
    wh, ww = work.shape[:2]
    pad = int(max(face_rect.width(), face_rect.height()) * 0.25)
    x1 = max(0, face_rect.left() - pad)
    y1 = max(0, face_rect.top() - pad)
    x2 = min(ww, face_rect.right() + pad)
    y2 = min(wh, face_rect.bottom() + pad)
    preview_url = None
    crop = work[y1:y2, x1:x2]
    if crop.size > 0:
        ok, buf = cv2.imencode(".jpg", crop, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        if ok:
            preview_url = "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")

    return embedding, preview_url, None


def verify_live_against_cccd(live_embeddings, cccd_embedding, threshold=CCCD_VERIFY_DISTANCE_THRESHOLD):
    """
    So khop tap vector khuon mat truc tiep da lam sach voi vector chan dung tren CCCD.
    Tra ve: (verified: bool, similarity_pct: float, distance: float)
    """
    if not live_embeddings or cccd_embedding is None:
        return False, 0.0, 999.0

    arr = np.array(live_embeddings, dtype=np.float64)
    centroid = np.mean(arr, axis=0)
    centroid_dist = float(np.linalg.norm(centroid - cccd_embedding))
    best_dist = min(float(np.linalg.norm(v - cccd_embedding)) for v in live_embeddings)

    # Ket hop khoang cach tam cum va mau tot nhat de chong nhieu goc nghieng
    effective_dist = round(0.7 * centroid_dist + 0.3 * best_dist, 4)
    similarity_pct = max(0.0, min(100.0, round((1.0 - effective_dist) * 100.0, 1)))
    verified = effective_dist <= threshold
    return verified, similarity_pct, effective_dist


def clean_live_face_frames(raw_data_urls):
    """
    Tu dong lam sach tap anh khuon mat chup tu camera (giong quy trinh tren laptop + loc chat luong):
      1. Loc anh qua toi / chay sang
      2. Loc anh khong co mat / co nhieu hon 1 mat / mat qua nho
      3. Loc anh mo nhoe (Laplacian variance)
      4. Trich xuat vector 128D va loc mau ngoai lai (outlier) so voi tam cum
    """
    stats = {
        "total_received": len(raw_data_urls),
        "kept": 0,
        "removed_invalid": 0,
        "removed_lighting": 0,
        "removed_no_or_multi_face": 0,
        "removed_blur": 0,
        "removed_outlier": 0,
    }

    candidates = []
    first_raw_bytes = None
    last_error = "Không có mẫu khuôn mặt hợp lệ."

    for data_url in raw_data_urls:
        frame, raw_bytes = decode_base64_image(data_url)
        if frame is None or frame.size == 0:
            stats["removed_invalid"] += 1
            continue

        gray_full = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        mean_bright = float(np.mean(gray_full))
        if mean_bright < MIN_BRIGHTNESS or mean_bright > MAX_BRIGHTNESS:
            stats["removed_lighting"] += 1
            last_error = "Ảnh quá tối hoặc quá chói sáng."
            continue

        gray_200, num_faces, (bw, bh) = _detect_face_crop_mediapipe(frame)
        if num_faces != 1 or gray_200 is None or bw < MIN_FACE_SIZE_PX or bh < MIN_FACE_SIZE_PX:
            stats["removed_no_or_multi_face"] += 1
            last_error = "Không phát hiện đúng 1 khuôn mặt rõ nét trong khung hình."
            continue

        blur_score = float(cv2.Laplacian(gray_200, cv2.CV_64F).var())
        if blur_score < MIN_BLUR_LAPLACIAN:
            stats["removed_blur"] += 1
            last_error = "Ảnh bị mờ/nhòe do rung tay. Hãy giữ yên camera."
            continue

        embedding = None
        if EMBEDDING_AVAILABLE:
            emb, err = extract_face_embedding(frame, require_single_face=True)
            if err or emb is None:
                stats["removed_no_or_multi_face"] += 1
                last_error = err or last_error
                continue
            embedding = emb

        candidates.append({
            "gray_200": gray_200,
            "embedding": embedding,
            "blur_score": blur_score,
            "raw_bytes": raw_bytes,
        })

    # Loc outlier bang tam cum vector 128D (tu dong loai bo khung hinh lech/nguoi khac)
    cleaned = candidates
    if EMBEDDING_AVAILABLE and len(candidates) >= 3:
        vecs = np.array([c["embedding"] for c in candidates], dtype=np.float64)
        median_vec = np.median(vecs, axis=0)
        filtered = []
        for c in candidates:
            dist = float(np.linalg.norm(c["embedding"] - median_vec))
            if dist <= OUTLIER_DISTANCE_THRESHOLD:
                filtered.append(c)
            else:
                stats["removed_outlier"] += 1
        if filtered:
            cleaned = filtered

    # Sap xep theo do sac net giam dan de chon anh dai dien & vector tot nhat
    cleaned.sort(key=lambda c: c["blur_score"], reverse=True)
    if cleaned:
        first_raw_bytes = cleaned[0]["raw_bytes"]

    stats["kept"] = len(cleaned)
    return {
        "gray_crops": [c["gray_200"] for c in cleaned],
        "embeddings": [c["embedding"] for c in cleaned if c["embedding"] is not None],
        "first_raw_bytes": first_raw_bytes,
        "stats": stats,
        "last_error": last_error,
    }


def train_lbph_dataset():
    """
    Train lai mo hinh LBPH (model/face_model.yml & model/face_labels.txt)
    tu thu muc dataset_faces/ giong het face_auth/train_face_model.py tren laptop,
    sau do tu dong reload model vao RAM.
    """
    with _train_lock:
        os.makedirs(MODEL_DIR, exist_ok=True)
        os.makedirs(DATASET_FACES_DIR, exist_ok=True)

        if not hasattr(cv2, "face"):
            return {"trained": False, "message": "OpenCV contrib (cv2.face) không khả dụng."}

        recognizer = cv2.face.LBPHFaceRecognizer_create()
        faces = []
        labels = []
        label_map = {}
        current_label = 0

        for folder in sorted(os.listdir(DATASET_FACES_DIR)):
            folder_path = os.path.join(DATASET_FACES_DIR, folder)
            if not os.path.isdir(folder_path) or not folder.startswith("tai_xe_"):
                continue

            folder_images = []
            for image_name in sorted(os.listdir(folder_path)):
                image_path = os.path.join(folder_path, image_name)
                img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
                if img is None:
                    continue
                if img.shape != (200, 200):
                    img = cv2.resize(img, (200, 200))
                folder_images.append(img)

            if not folder_images:
                continue

            label_map[current_label] = folder
            for img in folder_images:
                faces.append(img)
                labels.append(current_label)
            current_label += 1

        if not faces:
            return {"trained": False, "people": 0, "images": 0, "message": "Chưa có dữ liệu khuôn mặt để train."}

        recognizer.train(faces, np.array(labels))
        recognizer.save(LBPH_MODEL_PATH)

        with open(LBPH_LABEL_PATH, "w", encoding="utf-8") as f:
            for key, value in label_map.items():
                f.write(f"{key}:{value}\n")

        # Reload ca LBPH va 128D embedding cache ngay lap tuc
        reload_lbph_model()
        embedding_count = reload_face_embeddings()

        return {
            "trained": True,
            "people": len(label_map),
            "images": len(faces),
            "embeddings_loaded": embedding_count,
            "model_path": "model/face_model.yml",
        }


def save_dataset_and_train(tai_xe_id, gray_crops, embeddings, first_raw_bytes, cccd_similarity=None):
    """
    Luu tap anh khuon mat da lam sach vao dataset_faces/tai_xe_<id>/,
    luu vector 128D vao Supabase, va tu dong train lai AI (LBPH + reload 128D).
    """
    driver_folder = os.path.join(DATASET_FACES_DIR, f"tai_xe_{int(tai_xe_id)}")
    os.makedirs(DATASET_FACES_DIR, exist_ok=True)

    # Lam sach thu muc cu cua tai xe truoc khi luu bo mau sach moi
    if os.path.exists(driver_folder):
        shutil.rmtree(driver_folder, ignore_errors=True)
    os.makedirs(driver_folder, exist_ok=True)

    saved_files = 0
    for idx, gray_img in enumerate(gray_crops, start=1):
        out_path = os.path.join(driver_folder, f"{idx}.jpg")
        if cv2.imwrite(out_path, gray_img):
            saved_files += 1

    # Chon toi da 8 vector 128D sac net nhat de luu vao Supabase
    saved_vectors = 0
    if embeddings:
        top_embeddings = embeddings[:8]
        mo_ta = (
            f"Admin App + Xác thực CCCD ({cccd_similarity:.1f}%)"
            if cccd_similarity is not None
            else "Admin App đăng ký & tự động train"
        )
        saved_vectors = luu_nhieu_vector_khuon_mat(
            tai_xe_id=int(tai_xe_id),
            embeddings=top_embeddings,
            mo_ta=mo_ta,
        )

    if first_raw_bytes:
        luu_anh_khuon_mat(int(tai_xe_id), first_raw_bytes)

    train_info = train_lbph_dataset()
    return {
        "saved_dataset_images": saved_files,
        "saved_embeddings": saved_vectors,
        "train": train_info,
    }


def clean_all_dataset_and_retrain():
    """
    Quet va tu dong lam sach toan bo thu muc dataset_faces/ (xoa anh hong/mo/qua toi)
    sau do train lai mo hinh LBPH + reload cache 128D.
    """
    os.makedirs(DATASET_FACES_DIR, exist_ok=True)
    scanned = 0
    removed = 0
    kept = 0

    for folder in sorted(os.listdir(DATASET_FACES_DIR)):
        folder_path = os.path.join(DATASET_FACES_DIR, folder)
        if not os.path.isdir(folder_path) or not folder.startswith("tai_xe_"):
            continue
        for image_name in list(os.listdir(folder_path)):
            image_path = os.path.join(folder_path, image_name)
            if not os.path.isfile(image_path):
                continue
            scanned += 1
            img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
            if img is None or img.size == 0:
                os.remove(image_path)
                removed += 1
                continue
            mean_val = float(np.mean(img))
            blur_val = float(cv2.Laplacian(img, cv2.CV_64F).var())
            if mean_val < 25.0 or mean_val > 245.0 or blur_val < 12.0:
                os.remove(image_path)
                removed += 1
                continue
            kept += 1

    train_info = train_lbph_dataset()
    return {
        "scanned": scanned,
        "removed": removed,
        "kept": kept,
        "train": train_info,
    }


def recognize_driver_detailed(frame_bgr):
    """
    Nhan dien khuon mat tai xe giong tren laptop (uu tien 128D Embedding, fallback LBPH)
    va tra ve day du thong tin tai xe tu CSDL.
    """
    if frame_bgr is None or frame_bgr.size == 0:
        return {
            "face_detected": False,
            "recognized": False,
            "tai_xe_id": None,
            "similarity": 0.0,
            "method": None,
            "driver": None,
            "message": "Ảnh không hợp lệ.",
        }

    tai_xe_id = None
    similarity = 0.0
    method = "LBPH"
    face_detected = False

    if EMBEDDING_AVAILABLE:
        known_entries = _get_known_embeddings()
        if known_entries:
            target_vec, err = extract_face_embedding(frame_bgr, require_single_face=False)
            if target_vec is not None:
                face_detected = True
                method = "128D_EMBEDDING"
                tai_xe_id, similarity = match_embedding(
                    target_vec,
                    known_entries,
                    threshold=DEFAULT_DISTANCE_THRESHOLD,
                )
            else:
                # Thu kiem tra xem co khuon mat bang MediaPipe hay khong
                _, num_faces, _ = _detect_face_crop_mediapipe(frame_bgr)
                if num_faces == 0:
                    return {
                        "face_detected": False,
                        "recognized": False,
                        "tai_xe_id": None,
                        "similarity": 0.0,
                        "method": "128D_EMBEDDING",
                        "driver": None,
                        "message": err or "Không phát hiện khuôn mặt trong khung hình.",
                    }

    if tai_xe_id is None and not face_detected:
        _, num_faces, _ = _detect_face_crop_mediapipe(frame_bgr)
        face_detected = num_faces > 0
        if face_detected:
            method = "LBPH"
            tai_xe_id, similarity = _recognize_with_lbph(frame_bgr)

    if not face_detected:
        return {
            "face_detected": False,
            "recognized": False,
            "tai_xe_id": None,
            "similarity": 0.0,
            "method": method,
            "driver": None,
            "message": "Không phát hiện khuôn mặt trong khung hình.",
        }

    driver_info = None
    if tai_xe_id is not None:
        raw_driver = lay_tai_xe_theo_id(int(tai_xe_id))
        if raw_driver:
            driver_info = {
                "id": raw_driver.get("id"),
                "ho_ten": raw_driver.get("ho_ten"),
                "so_dien_thoai": raw_driver.get("so_dien_thoai"),
                "so_gplx": raw_driver.get("so_gplx"),
                "trang_thai": raw_driver.get("trang_thai"),
            }
        return {
            "face_detected": True,
            "recognized": True,
            "tai_xe_id": int(tai_xe_id),
            "similarity": round(float(similarity), 1),
            "method": method,
            "driver": driver_info,
            "message": f"Nhận diện thành công: {driver_info['ho_ten'] if driver_info else f'Tài xế #{tai_xe_id}'} ({similarity:.1f}%)",
        }

    return {
        "face_detected": True,
        "recognized": False,
        "tai_xe_id": None,
        "similarity": round(float(similarity), 1),
        "method": method,
        "driver": None,
        "message": f"Không xác định (Người lạ / chưa đăng ký — Độ khớp cao nhất: {similarity:.1f}%)",
    }


# ==============================================================================
# QUY TRINH DANG KY 60 MAU CHUAN LAPTOP + RANG BUOC CHAT NGU QUAN TAM DAU TIEN
# ==============================================================================
TARGET_FACE_SAMPLES = 60
_session_lock = threading.Lock()
_active_sessions = {}
SESSION_TTL_SECONDS = 900  # 15 phut


def _cleanup_expired_sessions():
    now = time.time()
    expired = []
    for sid, s in _active_sessions.items():
        if (now - s.get("updated_at", now)) > SESSION_TTL_SECONDS:
            expired.append(sid)
    for sid in expired:
        _active_sessions.pop(sid, None)


def _eye_aspect_ratio(pts):
    """Tinh EAR tu 6 diem moc cua mat (dlib 68 landmarks)."""
    v1 = np.linalg.norm(pts[1] - pts[5])
    v2 = np.linalg.norm(pts[2] - pts[4])
    h = np.linalg.norm(pts[0] - pts[3])
    if h <= 1e-6:
        return 0.0
    return float((v1 + v2) / (2.0 * h))


def validate_first_frame_ngu_quan(frame_bgr):
    """
    Rang buoc chat che cho TAM DAU TIEN (1/60):
      - Anh du sang, sac net (khong mo).
      - Phat hien dung 1 khuon mat chinh dien ro rang (dlib frontal).
      - Thay du 5 bo phan NGU QUAN (long may, 2 mat mo ro, mui o giua, mieng, duong ham)
        nam tron ben trong khung hinh (khong bi cat mep).
      - Dau thang (do nghieng <= 14 do), khong quay ngang (ty le doi xung mui-2 mat can doi).
    Tra ve: (dict | None, error_message | None)
    """
    if not EMBEDDING_AVAILABLE:
        return None, "Thư viện nhận diện khuôn mặt 68 điểm mốc (dlib) chưa sẵn sàng."

    if frame_bgr is None or frame_bgr.size == 0:
        return None, "Ảnh đầu tiên không hợp lệ."

    h0, w0 = frame_bgr.shape[:2]
    work = frame_bgr
    if max(h0, w0) > 960:
        scale = 960.0 / max(h0, w0)
        work = cv2.resize(frame_bgr, (int(w0 * scale), int(h0 * scale)))

    h, w = work.shape[:2]
    gray_full = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
    mean_bright = float(np.mean(gray_full))
    if mean_bright < MIN_BRIGHTNESS:
        return None, "Tấm đầu tiên quá tối. Hãy đứng ở nơi đủ sáng và nhìn thẳng vào camera."
    if mean_bright > MAX_BRIGHTNESS:
        return None, "Tấm đầu tiên bị chói sáng. Hãy tránh ngược sáng và thử lại."

    rgb = cv2.cvtColor(work, cv2.COLOR_BGR2RGB)
    faces = _face_detector(rgb, 1)

    if len(faces) == 0:
        return None, "Tấm đầu tiên chưa thấy khuôn mặt chính diện. Hãy nhìn thẳng vào camera."
    if len(faces) > 1:
        return None, "Tấm đầu tiên phát hiện nhiều hơn 1 người. Vui lòng chỉ để 1 tài xế trong khung hình."

    rect = faces[0]
    if rect.width() < 70 or rect.height() < 70:
        return None, "Khuôn mặt ở tấm đầu tiên quá nhỏ. Hãy đưa camera lại gần hơn để thấy rõ ngũ quan."

    shape = _shape_predictor(rgb, rect)
    pts = np.array([(shape.part(i).x, shape.part(i).y) for i in range(68)], dtype=np.float64)

    # 1. Kiem tra toan bo 68 diem moc ngu quan nam tron trong khung hinh
    margin_x = w * 0.015
    margin_y = h * 0.015
    if (
        np.min(pts[:, 0]) < margin_x
        or np.max(pts[:, 0]) > (w - margin_x)
        or np.min(pts[:, 1]) < margin_y
        or np.max(pts[:, 1]) > (h - margin_y)
    ):
        return (
            None,
            "Tấm đầu tiên chưa thấy đủ ngũ quan (một phần mắt, mày, mũi hoặc miệng bị sát/cắt mép ảnh). Hãy căn khuôn mặt vào giữa khung.",
        )

    # 2. Kiem tra 2 mat, long may, mui, mieng
    left_eye = pts[36:42]
    right_eye = pts[42:48]
    left_eye_center = np.mean(left_eye, axis=0)
    right_eye_center = np.mean(right_eye, axis=0)
    nose_tip = pts[30]
    mouth_left = pts[48]
    mouth_right = pts[54]
    mouth_center = np.mean(pts[48:68], axis=0)

    # Do nghieng dau (roll)
    dx = right_eye_center[0] - left_eye_center[0]
    dy = right_eye_center[1] - left_eye_center[1]
    roll_deg = abs(math.degrees(math.atan2(dy, dx))) if abs(dx) > 1e-6 else 90.0
    if roll_deg > 14.0:
        return None, f"Tấm đầu tiên bị nghiêng đầu ({roll_deg:.0f}°). Hãy giữ đầu thẳng để thấy đủ ngũ quan."

    # Do quay ngang (yaw) - ty le khoang cach tu dinh mui den 2 mat
    dist_left = float(np.linalg.norm(nose_tip - left_eye_center))
    dist_right = float(np.linalg.norm(nose_tip - right_eye_center))
    yaw_ratio = dist_left / max(dist_right, 1e-6)
    if yaw_ratio < 0.65 or yaw_ratio > 1.54:
        return (
            None,
            "Tấm đầu tiên khuôn mặt đang bị xoay nghiêng, chưa thấy rõ chính diện 2 mắt & mũi. Hãy nhìn thẳng vào camera.",
        )

    # Kiem tra 2 mat mo ro (EAR)
    ear_left = _eye_aspect_ratio(left_eye)
    ear_right = _eye_aspect_ratio(right_eye)
    if ear_left < 0.14 or ear_right < 0.14:
        return None, "Tấm đầu tiên mắt đang nhắm hoặc bị che khuất. Hãy mở mắt rõ ràng và nhìn thẳng."

    # Kiem tra mieng hien thi ro duoi mui
    mouth_width = float(np.linalg.norm(mouth_right - mouth_left))
    if mouth_width < rect.width() * 0.22 or mouth_center[1] <= nose_tip[1]:
        return None, "Tấm đầu tiên chưa thấy rõ vùng miệng/cằm (có thể bị che khẩu trang). Hãy bỏ khẩu trang và nhìn thẳng."

    # Cat anh xam 200x200 va kiem tra do sac net
    pad = 20
    x1 = max(0, rect.left() - pad)
    y1 = max(0, rect.top() - pad)
    x2 = min(w, rect.right() + pad)
    y2 = min(h, rect.bottom() + pad)
    crop = work[y1:y2, x1:x2]
    if crop.size == 0:
        return None, "Không thể cắt vùng khuôn mặt ở tấm đầu tiên."

    gray_200 = cv2.resize(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), (200, 200))
    blur_score = float(cv2.Laplacian(gray_200, cv2.CV_64F).var())
    if blur_score < 22.0:
        return None, "Tấm đầu tiên bị mờ do rung tay. Hãy giữ yên điện thoại và chụp lại."

    # Trich xuat vector 128D
    descriptor = _face_encoder.compute_face_descriptor(rgb, shape)
    embedding = np.array(descriptor, dtype=np.float64)
    if embedding.shape != (128,):
        return None, "Không thể trích xuất vector đặc trưng khuôn mặt ở tấm đầu tiên."

    return {
        "gray_200": gray_200,
        "embedding": embedding,
        "blur_score": blur_score,
        "ngu_quan": {
            "roll_deg": round(roll_deg, 1),
            "yaw_ratio": round(yaw_ratio, 2),
            "ear_left": round(ear_left, 3),
            "ear_right": round(ear_right, 3),
        },
    }, None


def validate_angled_face_frame(frame_bgr, anchor_embedding=None):
    """
    Kiem tra cac tam con lai (2..60):
      - Cho phep xoay da goc do (trai, phai, ngang, cui nhe).
      - Bat buoc phai co dung 1 khuon mat nam trong khung anh, du sang, khong qua mo.
      - Neu dlib trich xuat duoc 128D, kiem tra khong phai nguoi khac chen vao giua chung.
    Tra ve: (dict | None, reject_reason_key | None)
    """
    if frame_bgr is None or frame_bgr.size == 0:
        return None, "invalid"

    h, w = frame_bgr.shape[:2]
    work = frame_bgr
    if max(h, w) > 800:
        scale = 800.0 / max(h, w)
        work = cv2.resize(frame_bgr, (int(w * scale), int(h * scale)))
        h, w = work.shape[:2]

    gray_full = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
    mean_bright = float(np.mean(gray_full))
    if mean_bright < MIN_BRIGHTNESS or mean_bright > MAX_BRIGHTNESS:
        return None, "lighting"

    rgb = cv2.cvtColor(work, cv2.COLOR_BGR2RGB)
    with _mp_lock:
        results = _mp_detector.process(rgb)

    if not results.detections or len(results.detections) != 1:
        return None, "no_or_multi_face"

    bbox = results.detections[0].location_data.relative_bounding_box
    # Dam bao khuon mat nam trong anh (khong bi cat qua nua ngoai ria)
    if (
        bbox.xmin < -0.05
        or bbox.ymin < -0.05
        or (bbox.xmin + bbox.width) > 1.05
        or (bbox.ymin + bbox.height) > 1.05
    ):
        return None, "out_of_frame"

    x = int(bbox.xmin * w)
    y = int(bbox.ymin * h)
    bw = int(bbox.width * w)
    bh = int(bbox.height * h)
    if bw < MIN_FACE_SIZE_PX or bh < MIN_FACE_SIZE_PX:
        return None, "too_small"

    pad = 20
    x1 = max(0, x - pad)
    y1 = max(0, y - pad)
    x2 = min(w, x + bw + pad)
    y2 = min(h, y + bh + pad)
    crop = work[y1:y2, x1:x2]
    if crop.size == 0:
        return None, "invalid"

    gray_200 = cv2.resize(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), (200, 200))
    blur_score = float(cv2.Laplacian(gray_200, cv2.CV_64F).var())
    if blur_score < 16.0:
        return None, "blur"

    # Thu trich xuat 128D (cho cac goc khong qua nghiem trong) de chong doi nguoi giua chung
    embedding = None
    if EMBEDDING_AVAILABLE:
        emb, err = extract_face_embedding(work, require_single_face=True)
        if not err and emb is not None:
            if anchor_embedding is not None:
                dist = float(np.linalg.norm(emb - anchor_embedding))
                if dist > 0.54:
                    return None, "outlier"
            embedding = emb

    return {
        "gray_200": gray_200,
        "embedding": embedding,
        "blur_score": blur_score,
    }, None


def start_face_registration_session(tai_xe_id, cccd_image_url, first_image_url, target_samples=TARGET_FACE_SAMPLES):
    """
    Khoi tao phien thu thap 60 mau khuon mat cho tai xe:
      1. Xac thuc anh chan dung tren CCCD.
      2. Kiem tra NGHIEM NGAT TAM DAU TIEN phai thay du NGU QUAN chinh dien.
      3. Doi chieu ngay TAM DAU TIEN voi anh tren CCCD.
    """
    cccd_frame, _ = decode_base64_image(cccd_image_url)
    if cccd_frame is None:
        return None, "Ảnh CCCD không hợp lệ. Vui lòng chụp lại mặt trước thẻ CCCD.", 400

    cccd_emb, _, cccd_err = extract_cccd_face_embedding(cccd_frame)
    if cccd_err or cccd_emb is None:
        return None, cccd_err or "Không đọc được khuôn mặt chân dung trên thẻ CCCD.", 400

    first_frame, first_raw_bytes = decode_base64_image(first_image_url)
    if first_frame is None:
        return None, "Tấm đầu tiên không hợp lệ.", 400

    first_info, first_err = validate_first_frame_ngu_quan(first_frame)
    if first_err or first_info is None:
        return None, first_err or "Tấm đầu tiên chưa đạt chuẩn đủ ngũ quan.", 400

    # Doi chieu ngay tam dau tien (chinh dien du ngu quan) voi CCCD
    verified, cccd_sim, cccd_dist = verify_live_against_cccd([first_info["embedding"]], cccd_emb)
    if not verified:
        return (
            {
                "cccd_verified": False,
                "cccd_similarity": cccd_sim,
                "cccd_distance": cccd_dist,
            },
            f"Xác thực CCCD thất bại! Khuôn mặt ở tấm đầu tiên KHÔNG khớp với ảnh trên CCCD (Độ tương đồng: {cccd_sim:.1f}%).",
            400,
        )

    session_id = uuid.uuid4().hex
    with _session_lock:
        _cleanup_expired_sessions()
        _active_sessions[session_id] = {
            "session_id": session_id,
            "tai_xe_id": int(tai_xe_id),
            "target_samples": int(target_samples),
            "cccd_embedding": cccd_emb,
            "anchor_embedding": first_info["embedding"],
            "first_raw_bytes": first_raw_bytes,
            "gray_crops": [first_info["gray_200"]],
            "embeddings": [first_info["embedding"]],
            "blur_scores": [first_info["blur_score"]],
            "stats": {
                "total_received": 1,
                "kept": 1,
                "removed_invalid": 0,
                "removed_lighting": 0,
                "removed_no_or_multi_face": 0,
                "removed_out_of_frame": 0,
                "removed_blur": 0,
                "removed_outlier": 0,
            },
            "cccd_similarity_first": cccd_sim,
            "ngu_quan": first_info["ngu_quan"],
            "updated_at": time.time(),
        }

    return {
        "session_id": session_id,
        "tai_xe_id": int(tai_xe_id),
        "target_samples": int(target_samples),
        "accepted": 1,
        "cccd_verified": True,
        "cccd_similarity": cccd_sim,
        "ngu_quan": first_info["ngu_quan"],
    }, None, 200


def append_face_session_chunk(session_id, raw_data_urls):
    """
    Nhan tung lo (chunk 5-6 tam) cac goc xoay khuon mat, kiem tra khuon mat nam trong anh
    va tu dong loc anh loi ngay lap tuc.
    """
    with _session_lock:
        session = _active_sessions.get(session_id)
        if not session:
            return None, "Phiên đăng ký khuôn mặt đã hết hạn hoặc không tồn tại.", 404
        anchor = session["anchor_embedding"]
        target = session["target_samples"]

    accepted_items = []
    rejected_counts = {
        "invalid": 0,
        "lighting": 0,
        "no_or_multi_face": 0,
        "out_of_frame": 0,
        "too_small": 0,
        "blur": 0,
        "outlier": 0,
    }

    for url in (raw_data_urls or []):
        frame, _ = decode_base64_image(url)
        info, reason = validate_angled_face_frame(frame, anchor_embedding=anchor)
        if info is None:
            rejected_counts[reason or "invalid"] = rejected_counts.get(reason or "invalid", 0) + 1
            continue
        accepted_items.append(info)

    with _session_lock:
        session = _active_sessions.get(session_id)
        if not session:
            return None, "Phiên đăng ký khuôn mặt đã hết hạn.", 404

        remaining = max(0, target - len(session["gray_crops"]))
        to_add = accepted_items[:remaining]
        for item in to_add:
            session["gray_crops"].append(item["gray_200"])
            session["blur_scores"].append(item["blur_score"])
            if item["embedding"] is not None:
                session["embeddings"].append(item["embedding"])

        st = session["stats"]
        st["total_received"] += len(raw_data_urls or [])
        st["removed_invalid"] += rejected_counts["invalid"]
        st["removed_lighting"] += rejected_counts["lighting"]
        st["removed_no_or_multi_face"] += rejected_counts["no_or_multi_face"] + rejected_counts["too_small"]
        st["removed_out_of_frame"] += rejected_counts["out_of_frame"]
        st["removed_blur"] += rejected_counts["blur"]
        st["removed_outlier"] += rejected_counts["outlier"]
        st["kept"] = len(session["gray_crops"])
        session["updated_at"] = time.time()

        total_accepted = len(session["gray_crops"])

    return {
        "session_id": session_id,
        "accepted_in_chunk": len(to_add),
        "rejected_in_chunk": len(raw_data_urls or []) - len(to_add),
        "total_accepted": total_accepted,
        "target_samples": target,
        "done_collecting": total_accepted >= target,
        "rejected_reasons": rejected_counts,
    }, None, 200


def finish_face_registration_session(session_id):
    """
    Hoan tat phien thu thap 60 mau:
      - Loc outlier 128D lan cuoi.
      - Xac thuc tong the voi anh chan dung CCCD.
      - Luu toan bo anh sach (toi da 60 tam) vao dataset_faces/tai_xe_<id>/ + Supabase 128D.
      - Tu dong Train lai LBPH & reload cache nhan dien ngay lap tuc.
    """
    with _session_lock:
        session = _active_sessions.pop(session_id, None)

    if not session:
        return None, "Phiên đăng ký khuôn mặt không tồn tại hoặc đã hoàn tất.", 404

    gray_crops = session["gray_crops"]
    embeddings = session["embeddings"]
    cccd_emb = session["cccd_embedding"]
    stats = session["stats"]

    if len(gray_crops) < 15 or not embeddings:
        return (
            {"cleaning_stats": stats},
            f"Số lượng mẫu sạch chưa đủ ({len(gray_crops)}/{session['target_samples']}). Vui lòng thử lại ở nơi đủ sáng.",
            400,
        )

    # Loc outlier 128D lan cuoi
    if len(embeddings) >= 4:
        vecs = np.array(embeddings, dtype=np.float64)
        median_vec = np.median(vecs, axis=0)
        clean_embs = []
        for e in embeddings:
            if float(np.linalg.norm(e - median_vec)) <= OUTLIER_DISTANCE_THRESHOLD:
                clean_embs.append(e)
            else:
                stats["removed_outlier"] += 1
        if clean_embs:
            embeddings = clean_embs

    # Xac thuc tong the voi CCCD
    cccd_verified, cccd_sim, cccd_dist = verify_live_against_cccd(embeddings, cccd_emb)
    if not cccd_verified:
        return (
            {
                "cccd_verified": False,
                "cccd_similarity": cccd_sim,
                "cccd_distance": cccd_dist,
                "cleaning_stats": stats,
            },
            f"Xác thực tổng thể với CCCD thất bại (Độ tương đồng: {cccd_sim:.1f}%). Dữ liệu không được lưu.",
            400,
        )

    # Luu toan bo 60 anh sach vao dataset_faces/ + vector 128D + Train LBPH
    pipeline_res = save_dataset_and_train(
        tai_xe_id=session["tai_xe_id"],
        gray_crops=gray_crops,
        embeddings=embeddings,
        first_raw_bytes=session["first_raw_bytes"],
        cccd_similarity=cccd_sim,
    )

    stats["kept"] = len(gray_crops)
    return {
        "tai_xe_id": session["tai_xe_id"],
        "cccd_verified": True,
        "cccd_similarity": cccd_sim,
        "cccd_distance": cccd_dist,
        "ngu_quan": session["ngu_quan"],
        "cleaning_stats": stats,
        "saved_dataset_images": pipeline_res["saved_dataset_images"],
        "saved_embeddings": pipeline_res["saved_embeddings"],
        "train": pipeline_res["train"],
    }, None, 200
