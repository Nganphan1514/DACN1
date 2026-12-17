"""
Service nghiep vu chuyen thuc te & ket noi camera.
"""

from backend.repositories.trip_repository import TripRepository


class TripService:
    def __init__(self, repository=None):
        self.repository = repository or TripRepository()

    def list_driver_trips(self, tai_xe_id):
        return self.repository.list_trips(tai_xe_id=tai_xe_id)

    def start_driver_trip(self, *, lich_chay_id, tai_xe_id, actor_id, ghi_chu=None):
        chuyen_id, status_code, message = self.repository.start_trip(
            lich_chay_id=lich_chay_id,
            tai_xe_id=tai_xe_id,
            actor_id=actor_id,
            ghi_chu=ghi_chu,
        )
        if chuyen_id is None:
            return None, status_code, message, None
        camera_status = self.repository.get_camera_status_for_driver(tai_xe_id)
        return chuyen_id, 201, message, camera_status

    def complete_driver_trip(self, *, chuyen_id, tai_xe_id, actor_id, ghi_chu=None):
        return self.repository.complete_trip(
            chuyen_id=chuyen_id,
            tai_xe_id=tai_xe_id,
            actor_id=actor_id,
            ghi_chu=ghi_chu,
        )

    def get_driver_camera_status(self, tai_xe_id):
        return self.repository.get_camera_status_for_driver(tai_xe_id)

    def list_admin_trips(self, *, scope, trang_thai=None):
        return self.repository.list_trips(scope=scope, trang_thai=trang_thai)

    def force_complete_trip(self, *, chuyen_id, ly_do_ngoai_le, actor_id, actor_role, scope=None):
        return self.repository.force_complete_trip(
            chuyen_id=chuyen_id,
            ly_do_ngoai_le=ly_do_ngoai_le,
            actor_id=actor_id,
            actor_role=actor_role,
            scope=scope,
        )

    def list_device_connection_logs(self, *, device_id, chuyen_thuc_te_id=None, limit=50, scope=None):
        return self.repository.list_camera_connection_logs(
            device_id=device_id,
            chuyen_thuc_te_id=chuyen_thuc_te_id,
            limit=limit,
            scope=scope,
        )
