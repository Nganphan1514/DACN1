"""
DACN1 V3.0 - Sprint 3: Routes Chuyen thuc te (chuyen_thuc_te),
Ket thuc ngoai le & Lich su ket noi Camera.
Luong xu ly: Route -> Handler -> Service -> Repository -> Database.
"""

from flask import Blueprint

from backend.handlers.trip_handler import (
    handle_admin_device_connection_logs,
    handle_admin_force_complete_trip,
    handle_admin_trips,
    handle_driver_camera_status,
    handle_driver_complete_trip,
    handle_driver_start_trip,
    handle_driver_trips,
)
from backend.middleware.auth_guard import require_role
from backend.repositories.trip_repository import TripRepository
from backend.services.trip_service import TripService
from core.ops_rules import (
    ADMIN_PANEL_ROLES,
    MANAGER_CONTROL_ROLES,
    MONITOR_ROLES,
    ROLE_TAI_XE,
)
from database.trip_camera_service import (
    lay_danh_sach_chuyen_thuc_te,
    lay_lich_su_ket_noi_camera,
    lay_trang_thai_camera_cho_tai_xe,
    quan_ly_ket_thuc_chuyen_ngoai_le,
    tai_xe_bat_dau_chuyen,
    tai_xe_ket_thuc_chuyen,
)

trip_bp = Blueprint("trip_bp", __name__)


def _build_trip_service():
    return TripService(
        repository=TripRepository(
            list_trips_fn=lay_danh_sach_chuyen_thuc_te,
            start_trip_fn=tai_xe_bat_dau_chuyen,
            complete_trip_fn=tai_xe_ket_thuc_chuyen,
            get_camera_status_fn=lay_trang_thai_camera_cho_tai_xe,
            force_complete_fn=quan_ly_ket_thuc_chuyen_ngoai_le,
            list_camera_logs_fn=lay_lich_su_ket_noi_camera,
        )
    )


@trip_bp.route("/api/driver/trips", methods=["GET"])
@require_role(ROLE_TAI_XE)
def api_driver_trips():
    return handle_driver_trips(service=_build_trip_service())


@trip_bp.route("/api/driver/trips/start", methods=["POST"])
@require_role(ROLE_TAI_XE)
def api_driver_start_trip():
    return handle_driver_start_trip(service=_build_trip_service())


@trip_bp.route("/api/driver/trips/<int:chuyen_id>/complete", methods=["POST"])
@require_role(ROLE_TAI_XE)
def api_driver_complete_trip(chuyen_id):
    return handle_driver_complete_trip(chuyen_id, service=_build_trip_service())


@trip_bp.route("/api/driver/camera-status", methods=["GET"])
@require_role(ROLE_TAI_XE)
def api_driver_camera_status():
    return handle_driver_camera_status(service=_build_trip_service())


@trip_bp.route("/api/admin/trips", methods=["GET"])
@require_role(*ADMIN_PANEL_ROLES)
def api_admin_trips():
    return handle_admin_trips(service=_build_trip_service())


@trip_bp.route("/api/admin/trips/<int:chuyen_id>/force-complete", methods=["POST"])
@require_role(*MANAGER_CONTROL_ROLES)
def api_admin_force_complete_trip(chuyen_id):
    return handle_admin_force_complete_trip(chuyen_id, service=_build_trip_service())


@trip_bp.route("/api/admin/devices/<device_id>/connection-logs", methods=["GET"])
@require_role(*MONITOR_ROLES)
def api_admin_device_connection_logs(device_id):
    return handle_admin_device_connection_logs(device_id, service=_build_trip_service())
