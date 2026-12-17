"""
Regression tests for C1, C2, H1, H2, H3, H4, H5, M2 (camera durability, fleet RBAC, SQLite outbox, pagination).
"""

from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from flask_jwt_extended import create_access_token

from config.app_config import INTERNAL_API_KEY
from core.ops_rules import ROLE_QUAN_LY


def _make_mgr_jwt(app, user_id=95, doi_xe_id=100):
    with app.app_context():
        return create_access_token(
            identity=str(user_id),
            additional_claims={
                "ten_dang_nhap": f"mgr_{user_id}",
                "vai_tro": ROLE_QUAN_LY,
                "tai_xe_id": None,
                "cong_ty_id": 1,
                "chi_nhanh_id": 10,
                "doi_xe_id": doi_xe_id,
                "tv": 1,
            },
        )


def test_c1_and_h1_internal_alert_event_status_codes_and_org_scope():
    from backend.app import app

    client = app.test_client()
    headers = {"X-Internal-Key": INTERNAL_API_KEY}
    payload = {
        "event_id": "cam-evt-1",
        "type": "BUON_NGU",
        "tai_xe_id": 501,
        "xe_id": 3,
        "device_id": "cam-xe-3",
        "message": "Tai xe buon ngu",
    }

    # 1. C1: DB error -> 503 (never 200!), no SSE/push
    with patch("backend.routes.realtime_routes.luu_su_kien_canh_bao_chi_tiet", return_value={"status": "error", "id": None}), \
         patch("backend.routes.realtime_routes.broadcast_event") as mock_sse:
        res = client.post("/api/internal/alert-event", json=payload, headers=headers)
        assert res.status_code == 503
        assert res.get_json()["success"] is False
        mock_sse.assert_not_called()

    # 2. C1: duplicate_other_owner -> 422 (DEAD_LETTER)
    with patch("backend.routes.realtime_routes.luu_su_kien_canh_bao_chi_tiet", return_value={"status": "duplicate_other_owner", "id": None}):
        res = client.post("/api/internal/alert-event", json=payload, headers=headers)
        assert res.status_code == 422

    # 3. C1: duplicate_same_owner -> 200 duplicate=True, NO duplicate SSE/push
    with patch("backend.routes.realtime_routes.luu_su_kien_canh_bao_chi_tiet", return_value={"status": "duplicate_same_owner", "id": 10, "doi_xe_id": 100, "chi_nhanh_id": 10, "cong_ty_id": 1}), \
         patch("backend.routes.realtime_routes.broadcast_event") as mock_sse:
        res = client.post("/api/internal/alert-event", json=payload, headers=headers)
        assert res.status_code == 200
        assert res.get_json()["duplicate"] is True
        mock_sse.assert_not_called()

    # 4. H1: created -> 200 duplicate=False, SSE & push receive full 3-level org scope
    with patch("backend.routes.realtime_routes.luu_su_kien_canh_bao_chi_tiet", return_value={"status": "created", "id": 11, "doi_xe_id": 100, "chi_nhanh_id": 10, "cong_ty_id": 1}), \
         patch("backend.routes.realtime_routes.broadcast_event") as mock_sse, \
         patch("backend.routes.realtime_routes.send_alert_push_to_managers_async") as mock_push, \
         patch("backend.routes.realtime_routes.mark_driver_drowsy_alert"):
        res = client.post("/api/internal/alert-event", json=payload, headers=headers)
        assert res.status_code == 200
        assert res.get_json()["duplicate"] is False
        mock_sse.assert_called_once()
        mock_push.assert_called_once()
        evt = mock_sse.call_args[0][0]
        assert evt["doi_xe_id"] == 100
        assert evt["chi_nhanh_id"] == 10
        assert evt["cong_ty_id"] == 1


def test_c2_vehicles_list_and_update_enforce_org_scope():
    from database.mysql_service import cap_nhat_xe, lay_danh_sach_xe_admin

    scope_a = {"vai_tro": ROLE_QUAN_LY, "cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 100}

    with patch("database.mysql_service.db.fetch_all", return_value=[]) as mock_all:
        lay_danh_sach_xe_admin(scope=scope_a)
        sql, params = mock_all.call_args[0]
        assert "x.doi_xe_id = %s" in sql
        assert params == (100,)

    # Out-of-scope vehicle lookup returns None -> update rejected and no notification sent
    with patch("database.mysql_service.db.fetch_one", return_value=None) as mock_one, \
         patch("database.mysql_service.them_ghi_chu") as mock_note:
        ok = cap_nhat_xe(xe_id=9, bien_so="51A-123.45", scope=scope_a)
        assert ok is False
        assert "doi_xe_id = %s" in mock_one.call_args[0][0]
        mock_note.assert_not_called()


def test_h2_and_h3_analytics_and_devices_enforce_org_scope():
    from database.mysql_service import lay_admin_analytics, lay_danh_sach_thiet_bi_camera

    scope_a = {"vai_tro": ROLE_QUAN_LY, "cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 100}

    with patch("database.mysql_service.db.fetch_one", return_value={"tong": 0}) as mock_one, \
         patch("database.mysql_service.db.fetch_all", return_value=[]) as mock_all:
        lay_admin_analytics(scope=scope_a)
        assert mock_one.call_count == 4
        assert mock_all.call_count == 4
        for call in mock_one.call_args_list + mock_all.call_args_list:
            assert "tx.doi_xe_id = %s" in call[0][0]
            assert call[0][1] == (100,)

    with patch("database.mysql_service._ensure_device_table"), \
         patch("database.mysql_service.db.fetch_all", return_value=[]) as mock_dev:
        lay_danh_sach_thiet_bi_camera(online_timeout_seconds=60, scope=scope_a)
        sql, params = mock_dev.call_args[0]
        assert "COALESCE(tb.doi_xe_id, x.doi_xe_id) = %s" in sql
        assert params == (100,)


def test_h2_export_pdf_uses_authenticated_manager_scope():
    from backend.app import app

    token = _make_mgr_jwt(app, doi_xe_id=237)
    with patch("backend.middleware.auth_guard._is_account_active", return_value=True), \
         patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True), \
         patch("backend.routes.admin_routes.lay_admin_analytics", return_value={}) as analytics:
        response = app.test_client().get(
            "/api/admin/export-pdf?doi_xe_id=999",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    assert response.data.startswith(b"%PDF-")
    analytics.assert_called_once_with(scope={
        "id": 95,
        "vai_tro": ROLE_QUAN_LY,
        "tai_xe_id": None,
        "cong_ty_id": 1,
        "chi_nhanh_id": 10,
        "doi_xe_id": 237,
    })


def test_h4_create_driver_is_transactional_and_sets_doi_xe_id():
    from database.mysql_service import tao_tai_xe_va_tai_khoan

    scope_a = {"vai_tro": ROLE_QUAN_LY, "cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 100}
    executed = []

    class FakeCur:
        def __init__(self):
            self._rows = [{"id": 50}, {"id": 501}]

        def execute(self, sql, params=None):
            executed.append((sql, params))

        def fetchone(self):
            return self._rows.pop(0) if self._rows else None

    @contextmanager
    def _fake_tx():
        yield FakeCur()

    with patch("database.mysql_service.db.fetch_one", return_value=None), \
         patch("database.mysql_service.lay_pham_vi_tu_doi_xe", return_value={"doi_xe_id": 100, "chi_nhanh_id": 10, "cong_ty_id": 1}), \
         patch("database.mysql_service.db.transaction", _fake_tx), \
         patch("database.mysql_service.ghi_lich_su_thao_tac"):
        tx_id = tao_tai_xe_va_tai_khoan(
            ten_dang_nhap="new_drv",
            mat_khau="secret123",
            ho_ten="Tai Xe Moi",
            scope=scope_a,
        )
        assert tx_id == 501
        assert len(executed) == 2
        assert "INSERT INTO tai_khoan" in executed[0][0] and 100 in executed[0][1]
        assert "INSERT INTO tai_xe" in executed[1][0] and 100 in executed[1][1]


def test_h5_sqlite_outbox_never_evicts_pending_alert_for_logs(tmp_path):
    from services.offline_outbox import OfflineOutbox

    outbox = OfflineOutbox(db_path=str(tmp_path / "outbox.db"), max_rows=3)
    alert_eid = outbox.enqueue("alert_event", {"type": "BUON_NGU"}, event_id="critical-alert-1")
    for i in range(6):
        outbox.enqueue("detection_log", {"ear": 0.25}, event_id=f"log-{i}")

    flushed_alerts = []
    outbox.flush(
        handlers={
            "alert_event": lambda p: flushed_alerts.append(p["event_id"]) or "OK",
            "detection_log": lambda _p: "OK",
        },
        max_batch=20,
    )
    assert alert_eid in flushed_alerts


def test_m2_reports_cursor_pagination():
    from backend.app import app

    client = app.test_client()
    tok = _make_mgr_jwt(app)
    fake_rows = [{"id": 99, "tieu_de": "A"}, {"id": 98, "tieu_de": "B"}]

    with patch("backend.middleware.auth_guard._is_account_active", return_value=True), \
         patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True), \
         patch("backend.routes.report_routes.lay_tat_ca_bao_cao_su_co", return_value=fake_rows) as mock_get:
        res = client.get(
            "/api/admin/reports?limit=2&before_id=100",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert res.status_code == 200
        body = res.get_json()
        assert body["next_cursor"] == 98
        assert mock_get.call_args.kwargs["before_id"] == 100
        assert mock_get.call_args.kwargs["limit"] == 2
