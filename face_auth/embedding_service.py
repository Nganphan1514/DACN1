import base64
import json
import os
import numpy as np
import cv2

if os.getenv("DISABLE_DLIB", "false").strip().lower() in ("1", "true", "yes"):
    _face_detector = None
    _shape_predictor = None
    _face_encoder = None
    EMBEDDING_AVAILABLE = False
else:
    try:
        import dlib
        import face_recognition_models

        _face_detector = dlib.get_frontal_face_detector()
        _shape_predictor = dlib.shape_predictor(
            face_recognition_models.pose_predictor_model_location()
        )
        _face_encoder = dlib.face_recognition_model_v1(
            face_recognition_models.face_recognition_model_location()
        )
        EMBEDDING_AVAILABLE = True
    except Exception as _e:
        _face_detector = None
        _shape_predictor = None
        _face_encoder = None
        EMBEDDING_AVAILABLE = False
        print("Face embedding engine chua san sang (se fallback LBPH):", _e)


DEFAULT_DISTANCE_THRESHOLD = 0.48
MIN_BRIGHTNESS = 35.0


MAX_IMAGE_BYTES = 3 * 1024 * 1024  # H6: Toi da 3MB anh nen moi frame
MAX_IMAGE_PIXELS = 4_000_000  # H6/M3: Toi da ~4MP moi frame de tranh tang RAM dot bien


def probe_image_dimensions(raw_bytes):
    """
    M3: Doc nhanh (width, height) tu header nhi phan PNG/JPEG/GIF/BMP TRUOC khi giai nen imdecode
    de chan decompression bomb / anh kich thuoc qua lon truoc khi cap phat RAM.
    """
    if not raw_bytes or len(raw_bytes) < 10:
        return None

    # PNG: signature + IHDR chunk (width, height at bytes 16..24)
    if raw_bytes[:8] == b"\x89PNG\r\n\x1a\n" and len(raw_bytes) >= 24:
        w = int.from_bytes(raw_bytes[16:20], "big")
        h = int.from_bytes(raw_bytes[20:24], "big")
        return (w, h)

    # GIF: GIF87a / GIF89a (width, height at bytes 6..10 little-endian)
    if raw_bytes[:6] in (b"GIF87a", b"GIF89a"):
        w = int.from_bytes(raw_bytes[6:8], "little")
        h = int.from_bytes(raw_bytes[8:10], "little")
        return (w, h)

    # BMP: BM (width, height at bytes 18..26 little-endian)
    if raw_bytes[:2] == b"BM" and len(raw_bytes) >= 26:
        w = abs(int.from_bytes(raw_bytes[18:22], "little", signed=True))
        h = abs(int.from_bytes(raw_bytes[22:26], "little", signed=True))
        return (w, h)

    # JPEG: scan SOF0..SOF3 markers
    if raw_bytes[:2] == b"\xff\xd8":
        i = 2
        n = len(raw_bytes)
        while i + 9 < n:
            if raw_bytes[i] != 0xFF:
                i += 1
                continue
            while i < n and raw_bytes[i] == 0xFF:
                i += 1
            if i >= n:
                break
            marker = raw_bytes[i]
            i += 1
            if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                continue
            if i + 2 > n:
                break
            seg_len = int.from_bytes(raw_bytes[i : i + 2], "big")
            if marker in (0xC0, 0xC1, 0xC2, 0xC3) and i + 7 <= n:
                h = int.from_bytes(raw_bytes[i + 3 : i + 5], "big")
                w = int.from_bytes(raw_bytes[i + 5 : i + 7], "big")
                return (w, h)
            if seg_len < 2:
                break
            i += seg_len

    return None


def decode_base64_image(data_url, *, max_bytes=MAX_IMAGE_BYTES, max_pixels=MAX_IMAGE_PIXELS):
    """
    Giai ma chuoi data:image/jpeg;base64,... thanh (frame_bgr, raw_bytes).
    H6/M3: Gioi han dung luong chuoi base64, bytes nen va kich thuoc pixel TRUOC khi imdecode.
    """
    if not data_url or not isinstance(data_url, str):
        return None, None

    payload = data_url.split(",", 1)[1] if "," in data_url else data_url
    max_b64_len = int(max_bytes * 4 / 3) + 128
    if len(payload) > max_b64_len:
        return None, None

    try:
        raw_bytes = base64.b64decode(payload, validate=False)
        if not raw_bytes or len(raw_bytes) > max_bytes:
            return None, None

        dims = probe_image_dimensions(raw_bytes)
        if dims is not None:
            w_hdr, h_hdr = dims
            if w_hdr <= 0 or h_hdr <= 0 or (w_hdr * h_hdr) > max_pixels:
                return None, None

        arr = np.frombuffer(raw_bytes, dtype=np.uint8)
        frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if frame is None or frame.size == 0:
            return None, None
        h, w = frame.shape[:2]
        if (h * w) > max_pixels:
            return None, None
        return frame, raw_bytes
    except Exception:
        return None, None


def extract_face_embedding(frame_bgr, require_single_face=True):
    """
    Kiem tra chat luong anh va trich xuat vector khuon mat 128 chieu.
    Tra ve: (embedding_np | None, error_message | None)
    """
    if not EMBEDDING_AVAILABLE:
        return None, "Hệ thống chưa sẵn sàng thư viện nhận diện khuôn mặt (dlib)."

    if frame_bgr is None or frame_bgr.size == 0:
        return None, "Ảnh không hợp lệ."

    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    if float(np.mean(gray)) < MIN_BRIGHTNESS:
        return None, "Ảnh quá tối. Vui lòng tăng ánh sáng và thử lại."

    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    faces = _face_detector(rgb, 1)

    if len(faces) == 0:
        return None, "Không tìm thấy khuôn mặt trong khung hình."

    if require_single_face and len(faces) > 1:
        return None, "Phát hiện nhiều hơn 1 khuôn mặt. Vui lòng chỉ để 1 người trước camera."

    face_rect = faces[0]
    shape = _shape_predictor(rgb, face_rect)
    descriptor = _face_encoder.compute_face_descriptor(rgb, shape)
    embedding = np.array(descriptor, dtype=np.float64)

    if embedding.shape != (128,):
        return None, "Không thể trích xuất vector đặc trưng khuôn mặt."

    return embedding, None


def parse_embedding_json(raw_text):
    try:
        values = json.loads(raw_text)
        arr = np.array(values, dtype=np.float64)
        if arr.shape == (128,):
            return arr
    except Exception:
        pass
    return None


def match_embedding(target_vec, known_entries, threshold=DEFAULT_DISTANCE_THRESHOLD):
    """
    So khop vector 128 chieu voi danh sach [(tai_xe_id, embedding_np), ...].
    Tra ve: (tai_xe_id | None, similarity_percent)
    """
    if target_vec is None or not known_entries:
        return None, 0.0

    best_driver_id = None
    best_distance = float("inf")

    for tai_xe_id, known_vec in known_entries:
        distance = float(np.linalg.norm(target_vec - known_vec))
        if distance < best_distance:
            best_distance = distance
            best_driver_id = tai_xe_id

    similarity = max(0.0, min(100.0, round((1.0 - best_distance) * 100.0, 2)))

    if best_driver_id is not None and best_distance <= threshold:
        return int(best_driver_id), similarity

    return None, similarity
