"""
HTTP Handler cho nhom endpoint xac thuc (/api/login, /api/auth/me, /api/auth/change-password).
"""

from flask import g, jsonify, request, session

from backend.middleware.auth_guard import parse_json_object
from backend.services.auth_service import AuthService, DatabaseUnavailableError
from backend.validators.common import validate_login_payload


def handle_login(service=None):
    svc = service or AuthService()
    data, err = parse_json_object(allow_empty=False)
    if err:
        return jsonify({"success": False, "message": err}), 400

    ten_dang_nhap, mat_khau, val_err = validate_login_payload(data)
    if val_err:
        return jsonify({"success": False, "message": val_err}), 400

    try:
        token, user_payload = svc.login(ten_dang_nhap, mat_khau)
    except DatabaseUnavailableError:
        return jsonify({
            "success": False,
            "message": "Dịch vụ đăng nhập tạm thời không khả dụng. Vui lòng thử lại sau.",
        }), 503

    if not user_payload:
        return jsonify({
            "success": False,
            "message": "Sai tài khoản, mật khẩu hoặc tài khoản đã bị khóa",
        }), 401

    session["user"] = user_payload
    return jsonify({
        "success": True,
        "message": "Đăng nhập thành công",
        "token": token,
        "user": user_payload,
    })


def handle_auth_me(service=None):
    svc = service or AuthService()
    payload = svc.get_current_profile(g.current_user)
    return jsonify({"success": True, "user": payload})


def handle_change_password(service=None):
    svc = service or AuthService()
    data = request.get_json(silent=True) or {}
    ok, msg = svc.change_password(
        tai_khoan_id=g.current_user["id"],
        mat_khau_cu=data.get("mat_khau_cu"),
        mat_khau_moi=data.get("mat_khau_moi"),
    )
    return jsonify({"success": ok, "message": msg}), 200 if ok else 400
