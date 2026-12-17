"""
Regression tests closing all remaining V3 multi-tenant scope gaps
(scheduler options/update/delete, checklist scope, violation/appeal/trip scope, PDF export scope).
"""

from contextlib import contextmanager
from unittest.mock import patch

from flask_jwt_extended import create_access_token

from core.ops_rules import ROLE_DIEU_PHOI_VIEN, ROLE_QUAN_LY


def _make_jwt(app, user_id=96, vai_tro=ROLE_QUAN_LY, cong_ty_id=1, chi_nhanh_id=10, doi_xe_id=100):
    with app.app_context():
        return create_access_token(
            identity=str(user_id),
            additional_claims={
                "ten_dang_nhap": f"u_{user_id}",
                "vai_tro": vai_tro,
                "tai_xe_id": None,
                "cong_ty_id": cong_ty_id,
                "chi_nhanh_id": chi_nhanh_id,
                "doi_xe_id": doi_xe_id,
                "tv": 1,
            },
        )


def test_schedule_options_enforces_scope_and_masks_gplx():
    from backend.app import app

    client = app.test_client()
    tok_dpv = _make_jwt(app, user_id=96, vai_tro=ROLE_DIEU_PHOI_VIEN, doi_xe_id=100)

    with patch("backend.middleware.auth_guard._is_account_active", return_value=True), \
         patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True), \
         patch("backend.routes.scheduler_routes.lay_danh_sach_tai_xe", return_value=[{"id": 1, "ho_ten": "A", "trang_thai": "dang_lam", "so_gplx": "790123456789"}]) as mock_drv, \
         patch("backend.routes.scheduler_routes.lay_danh_sach_xe_admin", return_value=[{"id": 2, "bien_so": "43A-111.11", "trang_thai": "hoat_dong"}]) as mock_veh:
        res = client.get("/api/dispatch/schedules/options", headers={"Authorization": f"Bearer {tok_dpv}"})
        assert res.status_code == 200
        body = res.get_json()
        assert mock_drv.call_args.kwargs["scope"]["doi_xe_id"] == 100
        assert mock_veh.call_args.kwargs["scope"]["doi_xe_id"] == 100
        assert body["drivers"][0]["so_gplx"] != "790123456789"


def test_schedule_update_and_delete_block_out_of_scope():
    from database.schedule_service import cap_nhat_lich_chay_v3, huy_lich_chay_v3

    scope_a = {"vai_tro": ROLE_QUAN_LY, "cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 100}

    class FakeCur:
        def execute(self, sql, params=None):
            pass

        def fetchone(self):
            return {"id": 10, "doi_xe_id": 999, "trang_thai": "CHO_XAC_NHAN"}

    @contextmanager
    def _fake_tx():
        yield FakeCur()

    with patch("database.schedule_service.db.transaction", _fake_tx), \
         patch("database.mysql_service.lay_pham_vi_tu_doi_xe", return_value={"doi_xe_id": 999, "chi_nhanh_id": 99, "cong_ty_id": 2}):
        ok_u, code_u, _ = cap_nhat_lich_chay_v3(10, tuyen_duong="A-B", scope=scope_a)
        assert ok_u is False and code_u == 403

        ok_d, code_d, _ = huy_lich_chay_v3(10, "Ly do huy hop le", actor_id=96, actor_role=ROLE_QUAN_LY, scope=scope_a)
        assert ok_d is False and code_d == 403


def test_checklist_blocks_cross_company_manager():
    from backend.app import app

    client = app.test_client()
    tok_mgr_b = _make_jwt(app, user_id=97, vai_tro=ROLE_QUAN_LY, cong_ty_id=2, chi_nhanh_id=20, doi_xe_id=200)

    with patch("backend.middleware.auth_guard._is_account_active", return_value=True), \
         patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True), \
         patch("database.mysql_service.db.fetch_one", return_value={"tai_xe_id": 501, "doi_xe_id": 100}), \
         patch("database.mysql_service.lay_pham_vi_tu_doi_xe", return_value={"doi_xe_id": 100, "chi_nhanh_id": 10, "cong_ty_id": 1}):
        res = client.get("/api/driver/schedules/10/checklist", headers={"Authorization": f"Bearer {tok_mgr_b}"})
        assert res.status_code == 403


def test_violation_appeal_and_trip_force_complete_block_out_of_scope():
    from database.trip_camera_service import quan_ly_ket_thuc_chuyen_ngoai_le
    from database.violation_appeal_service import (
        quan_ly_bac_bo_su_kien_ai,
        quan_ly_xac_minh_vi_pham,
        quan_ly_xu_ly_khieu_nai,
    )

    scope_a = {"vai_tro": ROLE_QUAN_LY, "cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 100}

    class FakeCur:
        def __init__(self, row):
            self._row = row

        def execute(self, sql, params=None):
            pass

        def fetchone(self):
            return self._row

    @contextmanager
    def _tx_row(row):
        yield FakeCur(row)

    with patch("database.mysql_service.lay_pham_vi_tu_doi_xe", return_value={"doi_xe_id": 999, "chi_nhanh_id": 99, "cong_ty_id": 2}):
        with patch("database.violation_appeal_service.db.transaction", lambda: _tx_row({"id": 1, "doi_xe_id": 999, "trang_thai": "MOI"})):
            vp_id, code1, _ = quan_ly_xac_minh_vi_pham(1, "Ly do xac minh hop le", 96, ROLE_QUAN_LY, scope=scope_a)
            assert vp_id is None and code1 == 403

            ok2, code2, _ = quan_ly_bac_bo_su_kien_ai(1, "Ly do bac bo", 96, ROLE_QUAN_LY, scope=scope_a)
            assert ok2 is False and code2 == 403

        with patch("database.violation_appeal_service.db.transaction", lambda: _tx_row({"id": 1, "tai_xe_id": 501, "doi_xe_id": 999, "trang_thai": "SUBMITTED"})):
            ok3, code3, _ = quan_ly_xu_ly_khieu_nai(1, "REJECTED", "Ly do ket luan hop le", 96, ROLE_QUAN_LY, scope=scope_a)
            assert ok3 is False and code3 == 403

        with patch("database.trip_camera_service.db.transaction", lambda: _tx_row({"id": 10, "doi_xe_id": 999, "trang_thai": "DANG_CHAY"})):
            ok4, code4, _ = quan_ly_ket_thuc_chuyen_ngoai_le(10, "Ly do ket thuc ngoai le", 96, ROLE_QUAN_LY, scope=scope_a)
            assert ok4 is False and code4 == 403


def test_h2_export_pdf_passes_org_scope():
    from backend.app import app

    client = app.test_client()
    tok = _make_jwt(app, user_id=98, vai_tro=ROLE_QUAN_LY, doi_xe_id=100)
    fake_analytics = {
        "tong_canh_bao": 5,
        "tong_buon_ngu": 2,
        "tong_met_moi": 3,
        "tong_bao_cao_su_co": 1,
        "buon_ngu_theo_ngay": [],
        "met_moi_theo_ngay": [],
        "top_tai_xe": [],
        "bao_cao_su_co_theo_loai": [],
    }

    with patch("backend.middleware.auth_guard._is_account_active", return_value=True), \
         patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True), \
         patch("backend.routes.admin_routes.lay_admin_analytics", return_value=fake_analytics) as mock_analytics:
        res = client.get("/api/admin/export-pdf", headers={"Authorization": f"Bearer {tok}"})
        assert res.status_code == 200
        assert "application/pdf" in res.content_type
        assert mock_analytics.call_args.kwargs["scope"]["doi_xe_id"] == 100


def test_final_edge_cases_change_request_org_fail_closed_and_read_note():
    from unittest.mock import MagicMock
    from backend.app import app
    from core.ops_rules import ROLE_QUAN_TRI_CONG_TY
    from database.mysql_service import danh_dau_da_doc
    from database.schedule_service import quan_ly_xu_ly_yeu_cau_doi_lich

    scope_a = {"vai_tro": ROLE_QUAN_LY, "cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 100}

    # 1. Change request decide blocks out-of-scope manager with 403
    class FakeCur:
        def __init__(self):
            self._q = [
                {"id": 5, "lich_chay_id": 10, "trang_thai": "CHO_DUYET"},
                {"doi_xe_id": 999},
            ]

        def execute(self, sql, params=None):
            pass

        def fetchone(self):
            return self._q.pop(0) if self._q else None

    @contextmanager
    def _fake_tx():
        yield FakeCur()

    with patch("database.schedule_service.db.transaction", _fake_tx), \
         patch("database.mysql_service.lay_pham_vi_tu_doi_xe", return_value={"doi_xe_id": 999, "chi_nhanh_id": 99, "cong_ty_id": 2}):
        ok, code, _ = quan_ly_xu_ly_yeu_cau_doi_lich(5, "DA_DUYET", actor_id=96, actor_role=ROLE_QUAN_LY, scope=scope_a)
        assert ok is False and code == 403

    # 2. org_routes fails closed if quan_tri_cong_ty has cong_ty_id=None
    client = app.test_client()
    tok_missing_cty = _make_jwt(app, user_id=99, vai_tro=ROLE_QUAN_TRI_CONG_TY, cong_ty_id=None, chi_nhanh_id=None, doi_xe_id=None)
    with patch("backend.middleware.auth_guard._is_account_active", return_value=True), \
         patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True):
        res = client.put(
            "/api/admin/companies/1/config",
            json={"max_appeals": 1},
            headers={"Authorization": f"Bearer {tok_missing_cty}"},
        )
        assert res.status_code == 403

    # 3. danh_dau_da_doc applies org scope for manager
    with patch("database.mysql_service.db.execute", return_value=MagicMock(lastrowid=None)) as mock_exec:
        assert danh_dau_da_doc(12, tai_xe_id=None, scope=scope_a) is False
        sql, params = mock_exec.call_args[0]
        assert "EXISTS" in sql and "tx.doi_xe_id = %s" in sql
        assert params == (12, 100)
