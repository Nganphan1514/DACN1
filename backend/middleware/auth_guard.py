from functools import wraps
import logging
import time

from flask import g, jsonify, redirect, request, session
from flask_jwt_extended import get_jwt, get_jwt_identity, verify_jwt_in_request

from core.ops_rules import ADMIN_PANEL_ROLES, ROLE_TAI_XE, co_quyen, co_quyen_trong_pham_vi
from database.mysql_service import kiem_tra_tai_khoan_hoat_dong

logger = logging.getLogger(__name__)

_ACCOUNT_STATUS_CACHE = {}
_ACCOUNT_CACHE_TTL = 20.0


def _is_account_active(user_id):
    now = time.time()
    cached = _ACCOUNT_STATUS_CACHE.get(user_id)
    if cached and (now - cached[1]) < _ACCOUNT_CACHE_TTL:
        return cached[0]

    active = kiem_tra_tai_khoan_hoat_dong(user_id)
    _ACCOUNT_STATUS_CACHE[user_id] = (active, now)
    return active


def _is_token_version_valid(user_id, jwt_tv):
    """
    FIX-10 (P0/P1 hardened): Kiem tra token_version truc tiep theo Primary Key.
    - Tu choi token cu khong co claim `tv` (jwt_tv is None).
    - Fail-closed: tu choi token neu truy van DB gap loi.
    """
    if jwt_tv is None:
        return False
    try:
        expected_tv = int(jwt_tv)
    except (TypeError, ValueError):
        return False

    try:
        from database.mysql_service import db

        row = db.fetch_one(
            "SELECT trang_thai, token_version FROM tai_khoan WHERE id = %s LIMIT 1",
            (int(user_id),),
        )
        if not row:
            return False
        if row.get("trang_thai") == "khoa":
            return False
        db_tv = row.get("token_version")
        if db_tv is None:
            return False
        if int(db_tv) != expected_tv:
            return False
        return True
    except Exception as exc:
        logger.error("Kiem tra token_version that bai cho user_id=%s: %s", user_id, exc)
        return False


def invalidate_account_cache(user_id):
    _ACCOUNT_STATUS_CACHE.pop(user_id, None)


def _is_api_request():
    return request.path.startswith("/api/")


def get_current_user():
    """
    Lay thong tin nguoi dung da xac thuc tu JWT (uu tien) hoac Flask session.
    Kiem tra tai khoan chua bi khoa (P0-5: thu hoi hieu luc JWT/Session ngay khi khoa).
    V3.0: kem pham vi du lieu cong_ty_id, chi_nhanh_id, doi_xe_id.
    """
    user = None
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        try:
            verify_jwt_in_request(optional=False)
            identity = get_jwt_identity()
            claims = get_jwt()
            user = {
                "id": int(identity),
                "ten_dang_nhap": claims.get("ten_dang_nhap"),
                "vai_tro": claims.get("vai_tro"),
                "tai_xe_id": claims.get("tai_xe_id"),
                "cong_ty_id": claims.get("cong_ty_id"),
                "chi_nhanh_id": claims.get("chi_nhanh_id"),
                "doi_xe_id": claims.get("doi_xe_id"),
                "tv": claims.get("tv"),
            }
        except Exception:
            return None
    else:
        sess_user = session.get("user")
        if isinstance(sess_user, dict) and sess_user.get("id") and sess_user.get("vai_tro"):
            user = sess_user

    if not user:
        return None

    if not _is_account_active(user["id"]):
        session.clear()
        return None

    if not _is_token_version_valid(user["id"], user.get("tv")):
        session.clear()
        return None

    return user


def get_current_scope(user=None):
    """Tra ve dict Data Scope cua nguoi dung hien tai (luon lay tu server, khong tin client)."""
    user = user or getattr(g, "current_user", None) or get_current_user()
    if not user:
        return None
    return {
        "id": user.get("id"),
        "vai_tro": user.get("vai_tro"),
        "tai_xe_id": user.get("tai_xe_id"),
        "cong_ty_id": user.get("cong_ty_id"),
        "chi_nhanh_id": user.get("chi_nhanh_id"),
        "doi_xe_id": user.get("doi_xe_id"),
    }


def check_target_scope(target_scope):
    """Kiem tra nguoi dung hien tai co quyen truy cap ban ghi target_scope hay khong."""
    scope = get_current_scope()
    if not scope:
        return False
    return co_quyen_trong_pham_vi(scope, target_scope)


def require_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            if _is_api_request():
                return jsonify({
                    "success": False,
                    "message": "Vui lòng đăng nhập để tiếp tục."
                }), 401
            return redirect("/login")

        g.current_user = user
        return fn(*args, **kwargs)

    return wrapper


def require_role(*allowed_roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = get_current_user()
            if not user:
                if _is_api_request():
                    return jsonify({
                        "success": False,
                        "message": "Vui lòng đăng nhập để tiếp tục."
                    }), 401
                return redirect("/login")

            if user.get("vai_tro") not in allowed_roles:
                if _is_api_request():
                    return jsonify({
                        "success": False,
                        "message": "Bạn không có quyền truy cập chức năng này."
                    }), 403
                if user.get("vai_tro") in ADMIN_PANEL_ROLES:
                    return redirect("/admin/dashboard")
                tai_xe_id = user.get("tai_xe_id")
                if tai_xe_id:
                    return redirect(f"/driver/dashboard?tai_xe_id={tai_xe_id}")
                return redirect("/login")

            g.current_user = user
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def require_permission(permission):
    """FIX-01: Decorator kiem tra quyen chi tiet (Permission-Based RBAC)."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = get_current_user()
            if not user:
                if _is_api_request():
                    return jsonify({
                        "success": False,
                        "message": "Vui lòng đăng nhập để tiếp tục."
                    }), 401
                return redirect("/login")

            if not co_quyen(user.get("vai_tro"), permission):
                if _is_api_request():
                    return jsonify({
                        "success": False,
                        "message": f"Bạn không có quyền thực hiện thao tác này ({permission})."
                    }), 403
                if user.get("vai_tro") in ADMIN_PANEL_ROLES:
                    return redirect("/admin/dashboard")
                return redirect("/login")

            g.current_user = user
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def parse_json_object(allow_empty=False):
    """
    Giai ma payload JSON va bat buoc phai la JSON object (dict).
    Tra ve (dict_data, None) khi hop le hoac (None, error_message) khi sai kieu/cu phap.
    """
    raw = request.get_data(cache=True, as_text=True) or ""
    if not raw.strip():
        if allow_empty:
            return {}, None
        return None, "Dữ liệu JSON không được để trống và phải là JSON object."

    parsed = request.get_json(silent=True)
    if not isinstance(parsed, dict):
        return None, "Dữ liệu JSON không hợp lệ (phải là JSON object)."
    return parsed, None


def resolve_driver_id(requested_tai_xe_id=None):
    """
    Chong IDOR:
    - Neu la tai_xe: bat buoc dung tai_xe_id cua chinh tai khoan dang nhap.
      Neu truyen tai_xe_id khac cua nguoi khac -> tra ve (None, False).
    - Neu thuoc nhom quan tri (ADMIN_PANEL_ROLES): cho phep xem theo requested_tai_xe_id.
    """
    user = getattr(g, "current_user", None) or get_current_user()
    if not user:
        return None, False

    if user.get("vai_tro") in ADMIN_PANEL_ROLES:
        if requested_tai_xe_id in (None, ""):
            return None, False
        try:
            target_id = int(requested_tai_xe_id)
        except (TypeError, ValueError):
            return None, False

        # Kiem tra pham vi to chuc doi voi vai tro quan tri co scope (khong phai admin_he_thong)
        # Fail-closed: neu truy van DB loi hoac khong tim thay tai xe -> tu choi truy cap.
        if user.get("vai_tro") != "admin_he_thong":
            try:
                from database.mysql_service import db

                row = db.fetch_one(
                    """
                    SELECT tx.doi_xe_id, dx.chi_nhanh_id, cn.cong_ty_id
                    FROM tai_xe tx
                    LEFT JOIN doi_xe dx ON tx.doi_xe_id = dx.id
                    LEFT JOIN chi_nhanh cn ON dx.chi_nhanh_id = cn.id
                    WHERE tx.id = %s LIMIT 1
                    """,
                    (target_id,),
                )
            except Exception as exc:
                logger.error(
                    "Kiem tra pham vi tai xe that bai (user_id=%s, target_driver_id=%s): %s",
                    user.get("id"),
                    target_id,
                    exc,
                )
                return None, False

            if not row:
                return None, False

            if not co_quyen_trong_pham_vi(get_current_scope(user), row):
                return None, False
        return target_id, True

    if user.get("vai_tro") != ROLE_TAI_XE:
        return None, False

    own_driver_id = user.get("tai_xe_id")
    if own_driver_id is None:
        return None, False

    if requested_tai_xe_id not in (None, ""):
        try:
            if int(requested_tai_xe_id) != int(own_driver_id):
                return None, False
        except (TypeError, ValueError):
            return None, False

    return int(own_driver_id), True
