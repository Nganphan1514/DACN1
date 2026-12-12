"""
Quy tac kiem dinh chat luong & rang buoc thao tac cho du lieu huan luyen AI (DACN1).
Dung chung cho:
- ai/collect_dataset.py (chan luu mau sai / mat qua gan ngay luc thu thap)
- ai/review_dataset.py (ra soat, phan loai loi va lam sach dataset truoc khi train)
"""

import math

# ============================================================
# NGUONG KHOANG CACH MAT / KHUON MAT & CHAT LUONG KHUNG HINH
# ============================================================
# EyeDistRatio = khoang cach giua 2 duoi mat ngoai (#33 <-> #263) / chieu rong khung hinh w
MIN_EYE_DIST_RATIO = 0.08   # Qua xa camera (< 8% chieu rong khung hinh)
MAX_EYE_DIST_RATIO = 0.34   # Mat qua gan camera (> 34% chieu rong khung hinh) -> KHONG CHO LUU
MIN_BRIGHTNESS = 30.0       # Khung hinh qua toi -> landmark khong tin cay
MAX_ABS_YAW_COLLECT = 38.0  # Quay mat qua ngang khi thu du lieu thang

# ============================================================
# NGUONG RANG BUOC THAO TAC THEO TUNG NHAN
# ============================================================
# Nhan 0: TINH TAO
AWAKE_MIN_EAR = 0.22
AWAKE_MIN_SINGLE_EYE_EAR = 0.18  # Chan truong hop nham 1 mat hoac nheo lech
AWAKE_MAX_PERCLOS = 0.20         # Chan truong hop vua nham chat 2 mat roi he ra
AWAKE_MAX_MAR = 0.50
AWAKE_MAX_PITCH = 14.0
AWAKE_MAX_YAW = 25.0

# Nhan 1: MET MOI / NGAP
FATIGUE_MIN_MAR = 0.48          # Ngap ro rang
FATIGUE_EAR_LOW = 0.14          # Mat lim dim (chua nham han)
FATIGUE_EAR_HIGH = 0.25
FATIGUE_MIN_PERCLOS = 0.25
FATIGUE_MIN_PITCH = 10.0

# Nhan 2: BUON NGU
DROWSY_MAX_EAR = 0.20           # Nham mat ro rang
DROWSY_MIN_PITCH = 15.0         # Guc dau ro rang
DROWSY_MIN_PERCLOS = 0.40       # PERCLOS cao

V2_COLUMNS = [
    "EAR",
    "MAR",
    "Pitch",
    "Yaw",
    "PERCLOS",
    "Label",
    "SessionId",
    "LeftEAR",
    "RightEAR",
    "EyeDistRatio",
    "Brightness",
    "Timestamp",
]


def compute_eye_distance_ratio(face_landmarks, w, h):
    """
    Tinh ty le khoang cach hai duoi mat ngoai (landmark 33 va 263) so voi chieu rong khung hinh.
    Gia tri cang lon -> mat cang gan camera.
    """
    if face_landmarks is None or not w or not h:
        return 0.0
    try:
        lm_left = face_landmarks.landmark[33]
        lm_right = face_landmarks.landmark[263]
        dx = (lm_right.x - lm_left.x) * float(w)
        dy = (lm_right.y - lm_left.y) * float(h)
        dist_px = math.hypot(dx, dy)
        return round(dist_px / float(w), 4)
    except Exception:
        return 0.0


def evaluate_face_distance(eye_dist_ratio):
    """
    Kiem tra khoang cach mat toi camera.
    Tra ve (is_ok: bool, status_code: str, message: str).
    """
    if eye_dist_ratio is None or eye_dist_ratio <= 0:
        return False, "NO_FACE", "Không đo được khoảng cách mắt"
    if eye_dist_ratio > MAX_EYE_DIST_RATIO:
        return (
            False,
            "TOO_CLOSE",
            f"Mắt quá gần camera (tỷ lệ {eye_dist_ratio:.2f} > {MAX_EYE_DIST_RATIO:.2f}) - Hãy lùi ra xa!",
        )
    if eye_dist_ratio < MIN_EYE_DIST_RATIO:
        return (
            False,
            "TOO_FAR",
            f"Mắt quá xa camera (tỷ lệ {eye_dist_ratio:.2f} < {MIN_EYE_DIST_RATIO:.2f}) - Hãy lại gần hơn!",
        )
    return True, "OK", "Khoảng cách đạt chuẩn"


def validate_sample_for_label(
    label,
    ear,
    mar,
    pitch=0.0,
    yaw=0.0,
    perclos=0.0,
    eye_dist_ratio=None,
    brightness=None,
    left_ear=None,
    right_ear=None,
):
    """
    Rang buoc ket qua do phai khop voi thao tac cua nhan (0/1/2) va dieu kien khoang cach/anh sang.
    Tra ve (is_valid: bool, reason: str).
    """
    try:
        lbl = int(label)
        ear = float(ear)
        mar = float(mar)
        pitch = float(pitch)
        yaw = float(yaw)
        perclos = float(perclos)
    except (TypeError, ValueError):
        return False, "Giá trị đặc trưng không hợp lệ (NaN/không phải số)"

    vals = [ear, mar, pitch, yaw, perclos]
    if any(math.isnan(v) or math.isinf(v) for v in vals):
        return False, "Đặc trưng chứa NaN/Inf"

    if ear <= 0 or ear > 0.7:
        return False, f"EAR bất thường ({ear:.3f})"
    if mar < 0 or mar > 2.5:
        return False, f"MAR bất thường ({mar:.3f})"

    # 1. Rang buoc khoang cach mat (neu co du lieu)
    if eye_dist_ratio is not None and eye_dist_ratio != "":
        try:
            ratio_f = float(eye_dist_ratio)
            dist_ok, _code, dist_msg = evaluate_face_distance(ratio_f)
            if not dist_ok:
                return False, dist_msg
        except (TypeError, ValueError):
            return False, "EyeDistRatio không hợp lệ"

    # 2. Rang buoc do sang (neu co du lieu)
    if brightness is not None and brightness != "":
        try:
            if float(brightness) < MIN_BRIGHTNESS:
                return False, f"Ánh sáng quá tối ({float(brightness):.1f} < {MIN_BRIGHTNESS:.0f})"
        except (TypeError, ValueError):
            pass

    if abs(yaw) > MAX_ABS_YAW_COLLECT:
        return False, f"Quay mặt quá lệch (|Yaw|={abs(yaw):.1f}° > {MAX_ABS_YAW_COLLECT:.0f}°)"

    # 3. Rang buoc thao tac theo tung nhan
    if lbl == 0:
        if ear < AWAKE_MIN_EAR:
            return False, f"Chưa khớp TỈNH TÁO: đang nhắm/hẹp mắt (EAR={ear:.3f} < {AWAKE_MIN_EAR})"
        if left_ear is not None and right_ear is not None and left_ear != "" and right_ear != "":
            try:
                l_ear, r_ear = float(left_ear), float(right_ear)
                if min(l_ear, r_ear) < AWAKE_MIN_SINGLE_EYE_EAR:
                    return (
                        False,
                        f"Chưa khớp TỈNH TÁO: có 1 hoặc 2 mắt đang nhắm (L={l_ear:.2f}, R={r_ear:.2f} < {AWAKE_MIN_SINGLE_EYE_EAR})",
                    )
            except (TypeError, ValueError):
                pass
        if perclos >= AWAKE_MAX_PERCLOS:
            return False, f"Chưa khớp TỈNH TÁO: tỷ lệ nhắm mắt gần đây cao (PERCLOS={perclos:.2f} >= {AWAKE_MAX_PERCLOS})"
        if mar >= AWAKE_MAX_MAR:
            return False, f"Chưa khớp TỈNH TÁO: miệng đang há/ngáp (MAR={mar:.3f} >= {AWAKE_MAX_MAR})"
        if pitch >= AWAKE_MAX_PITCH:
            return False, f"Chưa khớp TỈNH TÁO: đầu đang cúi (Pitch={pitch:.1f}° >= {AWAKE_MAX_PITCH}°)"
        if abs(yaw) > AWAKE_MAX_YAW:
            return False, f"Chưa khớp TỈNH TÁO: mặt không nhìn thẳng (|Yaw|={abs(yaw):.1f}° > {AWAKE_MAX_YAW}°)"
        return True, "OK"

    if lbl == 1:
        has_yawn = mar >= FATIGUE_MIN_MAR
        has_squint = FATIGUE_EAR_LOW <= ear <= FATIGUE_EAR_HIGH
        has_perclos = perclos >= FATIGUE_MIN_PERCLOS
        has_nod = pitch >= FATIGUE_MIN_PITCH
        if not (has_yawn or has_squint or has_perclos or has_nod):
            return (
                False,
                f"Chưa khớp MỆT/NGÁP: hãy ngáp (MAR>={FATIGUE_MIN_MAR}) hoặc lim dim mắt (EAR<={FATIGUE_EAR_HIGH})",
            )
        return True, "OK"

    if lbl == 2:
        has_closed_eyes = ear <= DROWSY_MAX_EAR
        has_head_down = pitch >= DROWSY_MIN_PITCH
        has_high_perclos = perclos >= DROWSY_MIN_PERCLOS
        if not (has_closed_eyes or has_head_down or has_high_perclos):
            return (
                False,
                f"Chưa khớp BUỒN NGỦ: hãy nhắm mắt (EAR<={DROWSY_MAX_EAR}) hoặc gục đầu (Pitch>={DROWSY_MIN_PITCH}°)",
            )
        return True, "OK"

    return False, f"Nhãn không hợp lệ ({lbl}), chỉ nhận 0/1/2"
