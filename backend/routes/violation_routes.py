"""
DACN1 V3.0 - Sprint 4: Routes Xac minh Su kien AI -> Vi pham
va Phan he Khieu nai vi pham bat buoc.
Luong xu ly: Route -> Handler -> Service -> Repository -> Database.
"""

from flask import Blueprint

from backend.handlers.violation_handler import (
    handle_admin_ai_events,
    handle_admin_appeal_history,
    handle_admin_appeals,
    handle_admin_decide_appeal,
    handle_admin_reject_ai_event,
    handle_admin_verify_violation,
    handle_admin_violations,
    handle_driver_ai_events,
    handle_driver_appeals,
    handle_driver_create_appeal,
    handle_driver_supplement_appeal,
    handle_driver_verified_violations,
)
from backend.middleware.auth_guard import require_role
from backend.repositories.violation_repository import ViolationRepository
from backend.services.violation_service import ViolationService
from core.ops_rules import (
    ADMIN_PANEL_ROLES,
    MANAGER_CONTROL_ROLES,
    MONITOR_ROLES,
    ROLE_TAI_XE,
)
from database.violation_appeal_service import (
    lay_danh_sach_khieu_nai,
    lay_danh_sach_su_kien_ai_v3,
    lay_danh_sach_vi_pham,
    lay_lich_su_khieu_nai,
    quan_ly_bac_bo_su_kien_ai,
    quan_ly_xac_minh_vi_pham,
    quan_ly_xu_ly_khieu_nai,
    tai_xe_bo_sung_khieu_nai,
    tai_xe_gui_khieu_nai,
)

violation_bp = Blueprint("violation_bp", __name__)


def _build_violation_service():
    return ViolationService(
        repository=ViolationRepository(
            list_ai_events_fn=lay_danh_sach_su_kien_ai_v3,
            verify_violation_fn=quan_ly_xac_minh_vi_pham,
            reject_ai_event_fn=quan_ly_bac_bo_su_kien_ai,
            list_violations_fn=lay_danh_sach_vi_pham,
            list_appeals_fn=lay_danh_sach_khieu_nai,
            list_appeal_history_fn=lay_lich_su_khieu_nai,
            decide_appeal_fn=quan_ly_xu_ly_khieu_nai,
            create_appeal_fn=tai_xe_gui_khieu_nai,
            supplement_appeal_fn=tai_xe_bo_sung_khieu_nai,
        )
    )


@violation_bp.route("/api/admin/ai-events", methods=["GET"])
@require_role(*MONITOR_ROLES)
def api_admin_ai_events():
    return handle_admin_ai_events(service=_build_violation_service())


@violation_bp.route("/api/admin/ai-events/<int:su_kien_id>/verify-violation", methods=["POST"])
@require_role(*MANAGER_CONTROL_ROLES)
def api_admin_verify_violation(su_kien_id):
    return handle_admin_verify_violation(su_kien_id, service=_build_violation_service())


@violation_bp.route("/api/admin/ai-events/<int:su_kien_id>/reject", methods=["POST"])
@require_role(*MANAGER_CONTROL_ROLES)
def api_admin_reject_ai_event(su_kien_id):
    return handle_admin_reject_ai_event(su_kien_id, service=_build_violation_service())


@violation_bp.route("/api/admin/violations", methods=["GET"])
@require_role(*ADMIN_PANEL_ROLES)
def api_admin_violations():
    return handle_admin_violations(service=_build_violation_service())


@violation_bp.route("/api/admin/appeals", methods=["GET"])
@require_role(*MANAGER_CONTROL_ROLES)
def api_admin_appeals():
    return handle_admin_appeals(service=_build_violation_service())


@violation_bp.route("/api/admin/appeals/<int:khieu_nai_id>/history", methods=["GET"])
@require_role(*MANAGER_CONTROL_ROLES)
def api_admin_appeal_history(khieu_nai_id):
    return handle_admin_appeal_history(khieu_nai_id, service=_build_violation_service())


@violation_bp.route("/api/admin/appeals/<int:khieu_nai_id>/decide", methods=["POST"])
@require_role(*MANAGER_CONTROL_ROLES)
def api_admin_decide_appeal(khieu_nai_id):
    return handle_admin_decide_appeal(khieu_nai_id, service=_build_violation_service())


@violation_bp.route("/api/driver/ai-events", methods=["GET"])
@require_role(ROLE_TAI_XE)
def api_driver_ai_events():
    return handle_driver_ai_events(service=_build_violation_service())


@violation_bp.route("/api/driver/violations", methods=["GET"])
@require_role(ROLE_TAI_XE)
def api_driver_verified_violations():
    return handle_driver_verified_violations(service=_build_violation_service())


@violation_bp.route("/api/driver/violations/<int:vi_pham_id>/appeals", methods=["POST"])
@require_role(ROLE_TAI_XE)
def api_driver_create_appeal(vi_pham_id):
    return handle_driver_create_appeal(vi_pham_id, service=_build_violation_service())


@violation_bp.route("/api/driver/appeals", methods=["GET"])
@require_role(ROLE_TAI_XE)
def api_driver_list_appeals():
    return handle_driver_appeals(service=_build_violation_service())


@violation_bp.route("/api/driver/appeals/<int:khieu_nai_id>/supplement", methods=["POST"])
@require_role(ROLE_TAI_XE)
def api_driver_supplement_appeal(khieu_nai_id):
    return handle_driver_supplement_appeal(khieu_nai_id, service=_build_violation_service())
