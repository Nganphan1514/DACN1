"""
Service nghiep vu su kien AI, vi pham da xac minh va khieu nai.
"""

from backend.repositories.violation_repository import ViolationRepository


class ViolationService:
    def __init__(self, repository=None):
        self.repository = repository or ViolationRepository()

    def list_admin_ai_events(self, *, scope, trang_thai=None, limit=50):
        return self.repository.list_ai_events(scope=scope, trang_thai=trang_thai, limit=limit)

    def verify_violation(self, *, su_kien_id, ly_do_xac_minh, actor_id, actor_role, scope=None):
        return self.repository.verify_violation(
            su_kien_id=su_kien_id,
            ly_do_xac_minh=ly_do_xac_minh,
            actor_id=actor_id,
            actor_role=actor_role,
            scope=scope,
        )

    def reject_ai_event(self, *, su_kien_id, ly_do, actor_id, actor_role, trang_thai="REJECTED", scope=None):
        return self.repository.reject_ai_event(
            su_kien_id=su_kien_id,
            ly_do=ly_do,
            actor_id=actor_id,
            actor_role=actor_role,
            trang_thai=trang_thai,
            scope=scope,
        )

    def list_admin_violations(self, *, scope, trang_thai=None):
        return self.repository.list_violations(scope=scope, trang_thai=trang_thai)

    def list_admin_appeals(self, *, scope, trang_thai=None):
        return self.repository.list_appeals(scope=scope, trang_thai=trang_thai)

    def list_appeal_history(self, khieu_nai_id, scope=None):
        return self.repository.list_appeal_history(khieu_nai_id, scope=scope)

    def decide_appeal(self, *, khieu_nai_id, quyet_dinh, ly_do_ket_luan, actor_id, actor_role, scope=None):
        return self.repository.decide_appeal(
            khieu_nai_id=khieu_nai_id,
            quyet_dinh=quyet_dinh,
            ly_do_ket_luan=ly_do_ket_luan,
            actor_id=actor_id,
            actor_role=actor_role,
            scope=scope,
        )

    def list_driver_ai_events(self, tai_xe_id, limit=50):
        return self.repository.list_ai_events(tai_xe_id=tai_xe_id, limit=limit)

    def list_driver_violations(self, tai_xe_id):
        return self.repository.list_violations(tai_xe_id=tai_xe_id)

    def create_driver_appeal(self, *, vi_pham_id, tai_xe_id, noi_dung_giai_trinh, minh_chung_urls, actor_id):
        return self.repository.create_appeal(
            vi_pham_id=vi_pham_id,
            tai_xe_id=tai_xe_id,
            noi_dung_giai_trinh=noi_dung_giai_trinh,
            minh_chung_urls=minh_chung_urls,
            actor_id=actor_id,
        )

    def list_driver_appeals(self, tai_xe_id):
        return self.repository.list_appeals(tai_xe_id=tai_xe_id)

    def supplement_driver_appeal(self, *, khieu_nai_id, tai_xe_id, ghi_chu_bo_sung, minh_chung_urls, actor_id):
        return self.repository.supplement_appeal(
            khieu_nai_id=khieu_nai_id,
            tai_xe_id=tai_xe_id,
            ghi_chu_bo_sung=ghi_chu_bo_sung,
            minh_chung_urls=minh_chung_urls,
            actor_id=actor_id,
        )
