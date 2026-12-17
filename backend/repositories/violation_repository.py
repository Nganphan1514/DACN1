"""
Repository su kien AI, vi pham da xac minh va khieu nai vi pham.
"""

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


class ViolationRepository:
    def __init__(
        self,
        *,
        list_ai_events_fn=None,
        verify_violation_fn=None,
        reject_ai_event_fn=None,
        list_violations_fn=None,
        list_appeals_fn=None,
        list_appeal_history_fn=None,
        decide_appeal_fn=None,
        create_appeal_fn=None,
        supplement_appeal_fn=None,
    ):
        self._list_ai_events_fn = list_ai_events_fn or lay_danh_sach_su_kien_ai_v3
        self._verify_violation_fn = verify_violation_fn or quan_ly_xac_minh_vi_pham
        self._reject_ai_event_fn = reject_ai_event_fn or quan_ly_bac_bo_su_kien_ai
        self._list_violations_fn = list_violations_fn or lay_danh_sach_vi_pham
        self._list_appeals_fn = list_appeals_fn or lay_danh_sach_khieu_nai
        self._list_appeal_history_fn = list_appeal_history_fn or lay_lich_su_khieu_nai
        self._decide_appeal_fn = decide_appeal_fn or quan_ly_xu_ly_khieu_nai
        self._create_appeal_fn = create_appeal_fn or tai_xe_gui_khieu_nai
        self._supplement_appeal_fn = supplement_appeal_fn or tai_xe_bo_sung_khieu_nai

    def list_ai_events(self, **kwargs):
        return self._list_ai_events_fn(**kwargs)

    def verify_violation(self, **kwargs):
        return self._verify_violation_fn(**kwargs)

    def reject_ai_event(self, **kwargs):
        return self._reject_ai_event_fn(**kwargs)

    def list_violations(self, **kwargs):
        return self._list_violations_fn(**kwargs)

    def list_appeals(self, **kwargs):
        return self._list_appeals_fn(**kwargs)

    def list_appeal_history(self, khieu_nai_id, scope=None):
        return self._list_appeal_history_fn(khieu_nai_id, scope=scope)

    def decide_appeal(self, **kwargs):
        return self._decide_appeal_fn(**kwargs)

    def create_appeal(self, **kwargs):
        return self._create_appeal_fn(**kwargs)

    def supplement_appeal(self, **kwargs):
        return self._supplement_appeal_fn(**kwargs)
