"""
Cac ham kiem tra du lieu dau vao dung chung cho tang Handler / Route.
"""


def validate_login_payload(data):
    """Kiem tra payload dang nhap (ten_dang_nhap, mat_khau)."""
    if not isinstance(data, dict):
        return None, None, "Dữ liệu JSON không hợp lệ (phải là JSON object)."

    ten_dang_nhap = data.get("ten_dang_nhap")
    mat_khau = data.get("mat_khau")
    if (
        not isinstance(ten_dang_nhap, str)
        or not ten_dang_nhap.strip()
        or not isinstance(mat_khau, str)
        or not mat_khau
    ):
        return None, None, "Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu."
    return ten_dang_nhap.strip(), mat_khau, None


def parse_positive_int_param(raw_value, param_name, *, default=None, max_value=None):
    """
    Chuyen tham so query/body thanh so nguyen duong.
    Tra ve (value, error_message).
    """
    if raw_value in (None, ""):
        return default, None
    try:
        parsed = int(raw_value)
    except (TypeError, ValueError):
        return None, f"Tham số {param_name} phải là số nguyên dương."
    if parsed <= 0:
        return None, f"Tham số {param_name} phải là số nguyên dương."
    if max_value is not None:
        parsed = min(parsed, max_value)
    return parsed, None


def require_driver_link(user):
    """Kiem tra tai khoan tai xe da lien ket ho so tai_xe_id chua."""
    tai_xe_id = user.get("tai_xe_id") if isinstance(user, dict) else None
    if not tai_xe_id:
        return None, "Tài khoản chưa liên kết hồ sơ tài xế."
    return tai_xe_id, None
