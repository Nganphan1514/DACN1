"""
Regression tests for C1-C3, H1-H2, H6, M1, M3 multi-tenant RBAC and hardening.
"""

import base64
import struct
import zlib
from unittest.mock import MagicMock, patch

from flask_jwt_extended import create_access_token

from core.ops_rules import ROLE_QUAN_LY


def _make_mgr_jwt(app, user_id=90, cong_ty_id=1, chi_nhanh_id=10, doi_xe_id=100):
    with app.app_context():
        return create_access_token(
            identity=str(user_id),
            additional_claims={
                "ten_dang_nhap": f"mgr_{user_id}",
                "vai_tro": ROLE_QUAN_LY,
                "tai_xe_id": None,
                "cong_ty_id": cong_ty_id,
                "chi_nhanh_id": chi_nhanh_id,
                "doi_xe_id": doi_xe_id,
                "tv": 1,
            },
        )


def test_c1_and_h2_drivers_scoped_and_gplx_masked():
    from backend.app import app
    from database.mysql_service import cap_nhat_tai_xe_va_thong_bao, lay_danh_sach_tai_xe

    scope_a = {"vai_tro": ROLE_QUAN_LY, "cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 100}

    # 1. C1: lay_danh_sach_tai_xe applies org scope filter in SQL
    with patch("database.mysql_service.db.fetch_all", return_value=[]) as mock_fetch:
        lay_danh_sach_tai_xe(scope=scope_a)
        sql, params = mock_fetch.call_args[0]
        assert "doi_xe_id = %s" in sql
        assert params == (100,)

    # 2. C1 + H2: cap_nhat_tai_xe_va_thong_bao scopes UPDATE, preserves masked GPLX, skips notification on 0 rows
    fake_res_none = MagicMock(lastrowid=None)
    with patch("database.mysql_service.db.execute", return_value=fake_res_none) as mock_exec, \
         patch("database.mysql_service.them_ghi_chu") as mock_note:
        ok = cap_nhat_tai_xe_va_thong_bao(
            tai_xe_id=501,
            ho_ten="Nguyen Van A",
            so_dien_thoai="0901234567",
            so_gplx="****6789",
            dia_chi="Da Nang",
            trang_thai="dang_lam",
            quan_ly_id=90,
            scope=scope_a,
        )
        assert ok is False
        sql, params = mock_exec.call_args[0]
        assert "doi_xe_id = %s" in sql
        assert "RETURNING id" in sql
        assert params[2] is None  # H2: masked GPLX -> None so COALESCE keeps existing DB value
        assert 100 in params
        mock_note.assert_not_called()

    # 3. H2: GET /api/admin/drivers never leaks raw so_gplx
    client = app.test_client()
    tok = _make_mgr_jwt(app)
    with patch("backend.middleware.auth_guard._is_account_active", return_value=True), \
         patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True), \
         patch("backend.routes.admin_routes.lay_danh_sach_tai_xe", return_value=[{"id": 1, "ho_ten": "A", "so_gplx": "790123456789"}]):
        res = client.get("/api/admin/drivers", headers={"Authorization": f"Bearer {tok}"})
        assert res.status_code == 200
        row = res.get_json()["data"][0]
        assert row["so_gplx"] != "790123456789"
        assert row["so_gplx"] == row["so_gplx_masked"]


def test_c2_alerts_list_and_update_enforce_org_scope():
    from database.mysql_service import (
        cap_nhat_trang_thai_su_kien_canh_bao,
        lay_danh_sach_su_kien_canh_bao,
    )

    scope_a = {"vai_tro": ROLE_QUAN_LY, "cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 100}

    with patch("database.mysql_service._ensure_alert_event_table"), \
         patch("database.mysql_service.db.fetch_all", return_value=[]) as mock_fetch:
        lay_danh_sach_su_kien_canh_bao(trang_thai="MOI", limit=40, scope=scope_a)
        sql, params = mock_fetch.call_args[0]
        assert "COALESCE(sk.doi_xe_id, tx.doi_xe_id) = %s" in sql
        assert params == (100, "MOI", 40)

    with patch("database.mysql_service._ensure_alert_event_table"), \
         patch("database.mysql_service.db.fetch_one", return_value=None) as mock_one:
        ok = cap_nhat_trang_thai_su_kien_canh_bao(
            canh_bao_id=55,
            trang_thai="DA_TIEP_NHAN",
            nguoi_xu_ly_id=90,
            scope=scope_a,
        )
        assert ok is False
        sql, params = mock_one.call_args[0]
        assert "COALESCE(sk.doi_xe_id, tx.doi_xe_id) = %s" in sql
        assert params == (55, 100)


def test_c3_and_m1_reports_scoped_and_validated():
    from backend.app import app
    from database.mysql_service import cap_nhat_trang_thai_bao_cao, lay_tat_ca_bao_cao_su_co

    scope_a = {"vai_tro": ROLE_QUAN_LY, "cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 100}

    with patch("database.mysql_service.db.fetch_all", return_value=[]) as mock_fetch:
        lay_tat_ca_bao_cao_su_co(scope=scope_a)
        sql, params = mock_fetch.call_args[0]
        assert "tx.doi_xe_id = %s" in sql
        assert params[0] == 100

    # M1: Invalid status rejected
    assert cap_nhat_trang_thai_bao_cao(1, "INVALID_STATUS", scope=scope_a) is False

    # C3 + M1: Returns False when 0 rows updated (out of scope or missing ID)
    with patch("database.mysql_service.db.execute", return_value=MagicMock(lastrowid=None)) as mock_exec:
        assert cap_nhat_trang_thai_bao_cao(999, "DA_XU_LY", "Done", scope=scope_a) is False
        sql, params = mock_exec.call_args[0]
        assert "EXISTS" in sql
        assert "RETURNING bc.id" in sql
        assert 100 in params

    # M1: Non-dict JSON body on PUT /api/admin/reports/1 and /api/admin/alerts/1 returns 400 (never 500)
    client = app.test_client()
    tok = _make_mgr_jwt(app)
    with patch("backend.middleware.auth_guard._is_account_active", return_value=True), \
         patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True):
        assert client.put(
            "/api/admin/reports/1",
            json=["not-an-object"],
            headers={"Authorization": f"Bearer {tok}"},
        ).status_code == 400
        assert client.put(
            "/api/admin/alerts/1",
            json={"trang_thai": 12345},
            headers={"Authorization": f"Bearer {tok}"},
        ).status_code == 400


def test_h1_dashboard_and_gallery_apply_org_scope():
    from database.mysql_service import lay_admin_dashboard, lay_anh_canh_bao, lay_nguoi_la

    scope_a = {"vai_tro": ROLE_QUAN_LY, "cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 100}

    with patch("database.mysql_service.db.fetch_one", return_value={"tong": 1}) as mock_one, \
         patch("database.mysql_service.db.fetch_all", return_value=[]) as mock_all:
        lay_admin_dashboard(scope=scope_a)
        assert mock_one.call_count == 5
        for call in mock_one.call_args_list:
            assert "doi_xe_id = %s" in call[0][0]
            assert call[0][1] == (100,)
        assert mock_all.call_count == 3
        for call in mock_all.call_args_list:
            assert "tx.doi_xe_id = %s" in call[0][0]

    with patch("database.mysql_service.db.fetch_all", return_value=[]) as mock_all:
        lay_anh_canh_bao(limit=20, scope=scope_a)
        assert "t.doi_xe_id = %s" in mock_all.call_args[0][0]
        lay_nguoi_la(limit=20, scope=scope_a)
        assert "x.doi_xe_id = %s" in mock_all.call_args[0][0]


def test_h6_sse_session_revalidation_revokes_on_scope_change_or_lock():
    from backend.routes.realtime_routes import _is_sse_session_still_valid

    orig_scope = {"vai_tro": ROLE_QUAN_LY, "cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 100}

    # Revoked token / locked account -> False
    with patch("backend.middleware.auth_guard._is_token_version_valid", return_value=False):
        assert _is_sse_session_still_valid(90, 1, orig_scope) is False

    # Manager moved to different fleet (doi_xe_id=200) -> False
    with patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True), \
         patch("database.org_service.lay_pham_vi_tai_khoan", return_value={"vai_tro": ROLE_QUAN_LY, "cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 200}):
        assert _is_sse_session_still_valid(90, 1, orig_scope) is False

    # Same scope & active token -> True
    with patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True), \
         patch("database.org_service.lay_pham_vi_tai_khoan", return_value=orig_scope):
        assert _is_sse_session_still_valid(90, 1, orig_scope) is True


def test_m3_probe_image_dimensions_blocks_decompression_bomb_before_imdecode():
    from face_auth.embedding_service import decode_base64_image, probe_image_dimensions

    # Craft tiny valid PNG header claiming 5000x5000 (25MP > 4MP limit)
    ihdr_data = struct.pack(">IIBBBBB", 5000, 5000, 8, 2, 0, 0, 0)
    ihdr_chunk = struct.pack(">I", len(ihdr_data)) + b"IHDR" + ihdr_data + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr_data) & 0xFFFFFFFF)
    fake_png = b"\x89PNG\r\n\x1a\n" + ihdr_chunk

    assert probe_image_dimensions(fake_png) == (5000, 5000)

    b64 = base64.b64encode(fake_png).decode("ascii")
    with patch("face_auth.embedding_service.cv2.imdecode") as mock_decode:
        frame, raw = decode_base64_image(b64, max_pixels=4_000_000)
        assert frame is None
        assert raw is None
        mock_decode.assert_not_called()
