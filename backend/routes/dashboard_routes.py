from flask import Blueprint, jsonify, render_template, request

from backend.middleware.auth_guard import check_target_scope, require_role, resolve_driver_id
from core.ops_rules import normalize_schedule_status
from database.trip_camera_service import lay_trang_thai_camera_cho_tai_xe
from database.mysql_service import (
    lay_dashboard_tai_xe,
    lay_lich_chay_tai_xe,
    lay_thong_bao_tai_xe,
    danh_dau_da_doc,
    lay_profile_tai_xe,
    lay_trang_thai_xac_thuc_ho_so_tai_xe,
    cap_nhat_profile_tai_xe,
)

dashboard_bp = Blueprint("dashboard", __name__)


# DRIVER DASHBOARD

@dashboard_bp.route("/driver/dashboard")
@require_role("tai_xe", "quan_ly")
def driver_dashboard():
    tai_xe_id, allowed = resolve_driver_id(request.args.get("tai_xe_id"))
    if not allowed:
        return "Không có quyền truy cập hồ sơ tài xế này.", 403

    data = lay_dashboard_tai_xe(tai_xe_id)
    return render_template(
        "driver/dashboard.html",
        data=data,
        tai_xe_id=tai_xe_id,
        schedule_status=normalize_schedule_status(data.get("trang_thai")) if data else None,
        camera=lay_trang_thai_camera_cho_tai_xe(tai_xe_id) or {},
    )


# DRIVER SCHEDULES

@dashboard_bp.route("/driver/schedules")
@require_role("tai_xe", "quan_ly")
def driver_schedules():
    tai_xe_id, allowed = resolve_driver_id(request.args.get("tai_xe_id"))
    if not allowed:
        return "Không có quyền truy cập lịch chạy của tài xế này.", 403

    schedules = lay_lich_chay_tai_xe(tai_xe_id)
    return render_template(
        "driver/schedules.html", schedules=schedules, tai_xe_id=tai_xe_id
    )


# DRIVER NOTIFICATIONS

@dashboard_bp.route("/driver/notifications")
@require_role("tai_xe", "quan_ly")
def driver_notifications():
    tai_xe_id, allowed = resolve_driver_id(request.args.get("tai_xe_id"))
    if not allowed:
        return "Không có quyền truy cập thông báo của tài xế này.", 403

    notifications = lay_thong_bao_tai_xe(tai_xe_id)
    return render_template(
        "driver/notifications.html", notifications=notifications, tai_xe_id=tai_xe_id
    )


# DOC THONG BAO

@dashboard_bp.route("/driver/read-note/<int:note_id>", methods=["POST"])
@require_role("tai_xe", "quan_ly")
def read_note(note_id):
    from flask import g
    from backend.middleware.auth_guard import get_current_scope

    is_driver = g.current_user.get("vai_tro") == "tai_xe"
    owner_driver_id = g.current_user.get("tai_xe_id") if is_driver else None
    scope = None if is_driver else get_current_scope()
    success = danh_dau_da_doc(note_id, tai_xe_id=owner_driver_id, scope=scope)
    return jsonify({"success": success})


# DRIVER PROFILE

def _render_driver_profile(tai_xe_id, **context):
    profile = lay_profile_tai_xe(tai_xe_id)
    login_account_status = None
    face_registered = None

    if profile:
        statuses = lay_trang_thai_xac_thuc_ho_so_tai_xe(tai_xe_id)
        if statuses and check_target_scope(statuses):
            face_registered = statuses["face_registered"]
            account_scope = {
                "tai_xe_id": tai_xe_id,
                "doi_xe_id": statuses["account_team_id"],
                "chi_nhanh_id": statuses["account_branch_id"],
                "cong_ty_id": statuses["account_company_id"],
            }
            if statuses["login_account_status"] == "unlinked" or check_target_scope(account_scope):
                login_account_status = statuses["login_account_status"]

    return render_template(
        "driver/profile.html",
        profile=profile,
        tai_xe_id=tai_xe_id,
        login_account_status=login_account_status,
        face_registered=face_registered,
        **context,
    )


@dashboard_bp.route("/driver/profile")
@require_role("tai_xe", "quan_ly")
def driver_profile():
    tai_xe_id, allowed = resolve_driver_id(request.args.get("tai_xe_id"))
    if not allowed:
        return "Không có quyền truy cập hồ sơ tài xế này.", 403

    return _render_driver_profile(tai_xe_id)


# UPDATE PROFILE

@dashboard_bp.route("/driver/update-profile", methods=["POST"])
@require_role("tai_xe", "quan_ly")
def update_profile():
    tai_xe_id, allowed = resolve_driver_id(request.form.get("tai_xe_id"))
    if not allowed:
        return "Không có quyền cập nhật hồ sơ tài xế này.", 403

    so_dien_thoai = request.form.get("so_dien_thoai")
    dia_chi = request.form.get("dia_chi")

    success = cap_nhat_profile_tai_xe(tai_xe_id, so_dien_thoai, dia_chi)
    return _render_driver_profile(tai_xe_id, success=success)
