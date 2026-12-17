"""
Repository chuyen thuc te & lich su ket noi camera.
"""

from database.trip_camera_service import (
    lay_danh_sach_chuyen_thuc_te,
    lay_lich_su_ket_noi_camera,
    lay_trang_thai_camera_cho_tai_xe,
    quan_ly_ket_thuc_chuyen_ngoai_le,
    tai_xe_bat_dau_chuyen,
    tai_xe_ket_thuc_chuyen,
)


class TripRepository:
    def __init__(
        self,
        *,
        list_trips_fn=None,
        start_trip_fn=None,
        complete_trip_fn=None,
        get_camera_status_fn=None,
        force_complete_fn=None,
        list_camera_logs_fn=None,
    ):
        self._list_trips_fn = list_trips_fn or lay_danh_sach_chuyen_thuc_te
        self._start_trip_fn = start_trip_fn or tai_xe_bat_dau_chuyen
        self._complete_trip_fn = complete_trip_fn or tai_xe_ket_thuc_chuyen
        self._get_camera_status_fn = get_camera_status_fn or lay_trang_thai_camera_cho_tai_xe
        self._force_complete_fn = force_complete_fn or quan_ly_ket_thuc_chuyen_ngoai_le
        self._list_camera_logs_fn = list_camera_logs_fn or lay_lich_su_ket_noi_camera

    def list_trips(self, **kwargs):
        return self._list_trips_fn(**kwargs)

    def start_trip(self, **kwargs):
        return self._start_trip_fn(**kwargs)

    def complete_trip(self, **kwargs):
        return self._complete_trip_fn(**kwargs)

    def get_camera_status_for_driver(self, tai_xe_id):
        return self._get_camera_status_fn(tai_xe_id)

    def force_complete_trip(self, **kwargs):
        return self._force_complete_fn(**kwargs)

    def list_camera_connection_logs(self, **kwargs):
        return self._list_camera_logs_fn(**kwargs)
