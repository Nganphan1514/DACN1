from flask import Blueprint, redirect, render_template, session

from backend.handlers.auth_handler import (
    handle_auth_me,
    handle_change_password,
    handle_login,
)
from backend.middleware.auth_guard import require_auth
from backend.repositories.auth_repository import AuthRepository
from backend.services.auth_service import AuthService
from database.mysql_service import (
    kiem_tra_dang_nhap,
    lay_tai_xe_theo_tai_khoan_id,
)
from database.org_service import doi_mat_khau_tai_khoan, lay_pham_vi_tai_khoan

auth_bp = Blueprint("auth_bp", __name__)


def _build_auth_service():
    return AuthService(
        repository=AuthRepository(
            login_fn=kiem_tra_dang_nhap,
            get_driver_by_account_fn=lay_tai_xe_theo_tai_khoan_id,
            get_account_scope_fn=lay_pham_vi_tai_khoan,
            change_password_fn=doi_mat_khau_tai_khoan,
        )
    )


@auth_bp.route("/login", methods=["GET"])
def login_page():
    return render_template("auth/login.html")


@auth_bp.route("/api/login", methods=["POST"])
@auth_bp.route("/api/auth/login", methods=["POST"])
def api_login():
    return handle_login(service=_build_auth_service())


@auth_bp.route("/api/auth/me", methods=["GET"])
@require_auth
def api_auth_me():
    return handle_auth_me(service=_build_auth_service())


@auth_bp.route("/api/auth/change-password", methods=["POST"])
@require_auth
def api_change_password():
    return handle_change_password(service=_build_auth_service())


@auth_bp.route("/logout")
def logout():
    session.clear()
    return redirect("/login")
