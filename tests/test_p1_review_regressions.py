from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from flask_jwt_extended import create_access_token

from backend.routes.realtime_routes import _run_watcher_tick, get_watcher_health
from core.ops_rules import (
    ROLE_DIEU_PHOI_VIEN,
    ROLE_QUAN_LY,
    kiem_tra_chuyen_trang_thai_lich,
)
from database.p1_service import DEFAULT_CHECKLIST_ITEMS, tai_xe_gui_checklist_truoc_chuyen


def _fake_tx(cur):
    @contextmanager
    def _ctx():
        yield cur

    return _ctx


def test_p1_02_checklist_submit_blocked_when_schedule_not_in_allowed_phase():
    all_ok = [{"ma_hang_muc": x["ma_hang_muc"], "ket_qua": "DAT"} for x in DEFAULT_CHECKLIST_ITEMS]
    cur = MagicMock()
    cur.fetchone.return_value = {
        "id": 10,
        "tai_xe_id": 501,
        "xe_id": 3,
        "trang_thai": "DANG_THUC_HIEN",
    }
    with patch("database.p1_service.db.transaction", side_effect=_fake_tx(cur)):
        res, code, msg = tai_xe_gui_checklist_truoc_chuyen(10, 501, all_ok)
    assert res is None
    assert code == 409
    assert "DANG_THUC_HIEN" in msg


def test_p1_03_schedule_status_transitions_enforced_by_state_and_role():
    # Khong duoc nhay thang tu CHO_XAC_NHAN -> DANG_THUC_HIEN hoac HOAN_THANH
    ok, _ = kiem_tra_chuyen_trang_thai_lich("CHO_XAC_NHAN", "DANG_THUC_HIEN", ROLE_QUAN_LY)
    assert ok is False

    ok_done, _ = kiem_tra_chuyen_trang_thai_lich("DA_XAC_NHAN", "HOAN_THANH", ROLE_QUAN_LY)
    assert ok_done is False

    # Dieu phoi khong duoc chuyen sang DA_HUY, chi quan ly moi duoc
    ok_dp_cancel, _ = kiem_tra_chuyen_trang_thai_lich("CHO_XAC_NHAN", "DA_HUY", ROLE_DIEU_PHOI_VIEN)
    assert ok_dp_cancel is False

    ok_ql_cancel, _ = kiem_tra_chuyen_trang_thai_lich("CHO_XAC_NHAN", "DA_HUY", ROLE_QUAN_LY)
    assert ok_ql_cancel is True

    # Chuyen hop le: DA_XAC_NHAN -> SAP_CHAY
    ok_valid, _ = kiem_tra_chuyen_trang_thai_lich("DA_XAC_NHAN", "SAP_CHAY", ROLE_DIEU_PHOI_VIEN)
    assert ok_valid is True


def test_p1_04_create_schedule_rejects_non_default_initial_status():
    from backend.app import app

    client = app.test_client()
    with app.app_context():
        tok_ql = create_access_token(
            identity="1",
            additional_claims={"ten_dang_nhap": "admin", "vai_tro": ROLE_QUAN_LY, "tv": 1},
        )
    with patch("backend.middleware.auth_guard._is_account_active", return_value=True), \
         patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True):
        res = client.post(
            "/api/admin/schedules",
            json={
                "tai_xe_id": 1,
                "xe_id": 1,
                "tuyen_duong": "A - B",
                "gio_bat_dau": "2026-12-20 08:00:00",
                "trang_thai": "HOAN_THANH",
            },
            headers={"Authorization": f"Bearer {tok_ql}"},
        )
        assert res.status_code == 400
        assert "CHO_XAC_NHAN" in res.get_json()["message"]


def test_p1_05_watcher_logs_errors_and_tracks_health():
    before = get_watcher_health()

    with patch("backend.routes.realtime_routes.quet_camera_mat_ket_noi", side_effect=RuntimeError("db timeout")):
        ok = _run_watcher_tick(1)
    assert ok is False
    after_err = get_watcher_health()
    assert after_err["runs_failed"] == before["runs_failed"] + 1
    assert "db timeout" in (after_err["last_error"] or "")
    assert after_err["last_error_at"] is not None

    with patch("backend.routes.realtime_routes.quet_camera_mat_ket_noi", return_value=[]):
        ok2 = _run_watcher_tick(2)
    assert ok2 is True
    after_ok = get_watcher_health()
    assert after_ok["runs_ok"] == before["runs_ok"] + 1
    assert after_ok["last_success_at"] is not None
