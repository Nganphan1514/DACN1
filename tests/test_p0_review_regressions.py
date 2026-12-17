from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from flask_jwt_extended import create_access_token

from core.ops_rules import ROLE_TAI_XE
from core.recognition_policy import evaluate_recognition_window
from database.p1_service import (
    DEFAULT_CHECKLIST_ITEMS,
    danh_gia_checklist,
    kiem_tra_checklist_bi_chan,
    lay_checklist_theo_lich,
)
from database.schedule_service import cap_nhat_lich_chay_v3, quan_ly_xu_ly_yeu_cau_doi_lich


def _fake_tx(cur):
    @contextmanager
    def _ctx():
        yield cur

    return _ctx


# ============================================================
# P0-01: Nhan dien tai xe & quy tac chup anh nguoi la
# ============================================================

def test_p0_01_registered_driver_never_captured_as_stranger():
    res = evaluate_recognition_window(
        auth_hits={5: 3},
        auth_driver_names={5: "Nguyen Van A"},
        min_hits=2,
        clear_unmatched_hits=0,
        directory_error=False,
    )
    assert res["decision"] == "REGISTERED_DRIVER"
    assert res["driver_id"] == 5
    assert res["should_capture_stranger"] is False


def test_p0_01_confirmed_stranger_only_when_clear_unmatched_hits_reached():
    res = evaluate_recognition_window(
        auth_hits={},
        auth_driver_names={},
        min_hits=2,
        clear_unmatched_hits=2,
        directory_error=False,
    )
    assert res["decision"] == "CONFIRMED_STRANGER"
    assert res["should_capture_stranger"] is True


def test_p0_01_inconclusive_on_unstable_blurry_or_directory_error():
    # Unstable hits (< min_hits)
    res_unstable = evaluate_recognition_window(
        auth_hits={5: 1},
        auth_driver_names={5: "Nguyen Van A"},
        min_hits=2,
        clear_unmatched_hits=0,
        directory_error=False,
    )
    assert res_unstable["decision"] == "INCONCLUSIVE"
    assert res_unstable["should_capture_stranger"] is False

    # No face / blurry (clear_unmatched_hits == 0)
    res_blur = evaluate_recognition_window(
        auth_hits={},
        auth_driver_names={},
        min_hits=2,
        clear_unmatched_hits=0,
        directory_error=False,
    )
    assert res_blur["decision"] == "INCONCLUSIVE"
    assert res_blur["should_capture_stranger"] is False

    # Directory error
    res_err = evaluate_recognition_window(
        auth_hits={},
        auth_driver_names={},
        min_hits=2,
        clear_unmatched_hits=5,
        directory_error=True,
    )
    assert res_err["decision"] == "INCONCLUSIVE"
    assert res_err["should_capture_stranger"] is False


# ============================================================
# P0-01b & P0-05: Checklist khong chan khoi hanh & gan dung xe/tai xe
# ============================================================

def test_p0_01b_and_p0_05_checklist_status_non_blocking_and_scoped():
    from backend.app import app

    assert kiem_tra_checklist_bi_chan(123) is False

    client = app.test_client()
    with app.app_context():
        tok_tx = create_access_token(
            identity="52",
            additional_claims={
                "ten_dang_nhap": "tx_52",
                "vai_tro": ROLE_TAI_XE,
                "tai_xe_id": 501,
                "tv": 1,
            },
        )

    with (
        patch("backend.middleware.auth_guard._is_account_active", return_value=True),
        patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True),
        patch("backend.routes.p1_routes._driver_owns_schedule", return_value=True),
        patch("backend.routes.p1_routes.lay_checklist_theo_lich", return_value=[]) as mock_get,
    ):
        res = client.get(
            "/api/driver/schedules/99/checklist-status",
            headers={"Authorization": f"Bearer {tok_tx}"},
        )
        assert res.status_code == 200
        body = res.get_json()["data"]
        assert body["require_checklist"] is False
        assert body["checklist_status"] == "CHUA_LAM"
        assert body["latest"] is None
        mock_get.assert_called_once_with(99, current_assignment_only=True)


def test_p0_05_lay_checklist_current_assignment_filters_by_driver_and_vehicle():
    with patch("database.p1_service.db.fetch_all", return_value=[]) as mock_fetch:
        lay_checklist_theo_lich(42, current_assignment_only=True)
        sql = mock_fetch.call_args[0][0]
        assert "c.tai_xe_id = lc.tai_xe_id" in sql
        assert "c.xe_id = lc.xe_id" in sql


# ============================================================
# P0-02: Rang buoc danh_gia_checklist theo cau hinh may chu
# ============================================================

def test_p0_02_checklist_rejects_duplicate_and_invalid_type():
    all_ok = [{"ma_hang_muc": x["ma_hang_muc"], "ket_qua": "DAT"} for x in DEFAULT_CHECKLIST_ITEMS]

    # Duplicate code
    dup = list(all_ok) + [{"ma_hang_muc": "LOP_XE", "ket_qua": "DAT"}]
    parsed_dup, _ = danh_gia_checklist(dup)
    assert parsed_dup is None

    # Non-dict item
    bad_type = list(all_ok) + ["LOP_XE"]
    parsed_bad, _ = danh_gia_checklist(bad_type)
    assert parsed_bad is None


# ============================================================
# P0-03: Chan sua phan cong khi lich dang thuc hien / chuyen dang chay
# ============================================================

def test_p0_03_block_update_when_schedule_in_progress():
    cur = MagicMock()
    cur.fetchone.return_value = {
        "id": 10,
        "tai_xe_id": 1,
        "xe_id": 2,
        "tuyen_duong": "A - B",
        "gio_bat_dau": "2026-12-16 08:00:00",
        "gio_ket_thuc": "2026-12-16 12:00:00",
        "trang_thai": "DANG_THUC_HIEN",
    }
    with patch("database.schedule_service.db.transaction", side_effect=_fake_tx(cur)):
        ok, code, msg = cap_nhat_lich_chay_v3(lich_id=10, tai_xe_id=9, xe_id=8)
    assert ok is False
    assert code == 409
    assert "đang thực hiện" in msg.lower()


def test_p0_03_block_update_when_active_trip_exists():
    cur = MagicMock()
    cur.fetchone.side_effect = [
        {
            "id": 10,
            "tai_xe_id": 1,
            "xe_id": 2,
            "tuyen_duong": "A - B",
            "gio_bat_dau": "2026-12-16 08:00:00",
            "gio_ket_thuc": "2026-12-16 12:00:00",
            "trang_thai": "DA_XAC_NHAN",
        },
        {"id": 777},  # chuyen_thuc_te DANG_CHAY
    ]
    with patch("database.schedule_service.db.transaction", side_effect=_fake_tx(cur)):
        ok, code, _ = cap_nhat_lich_chay_v3(lich_id=10, tai_xe_id=9, xe_id=8)
    assert ok is False
    assert code == 409


# ============================================================
# P0-04: Chan duyet yeu cau cu khi lich da chay hoac da doi phan cong
# ============================================================

def test_p0_04_block_approve_stale_request_after_trip_started():
    cur = MagicMock()
    cur.fetchone.side_effect = [
        {
            "id": 50,
            "lich_chay_id": 10,
            "tai_xe_id": 1,
            "loai_yeu_cau": "HUY_LICH",
            "ly_do": "Ban viec dot xuat",
            "trang_thai": "CHO_DUYET",
            "du_lieu_de_xuat": {},
        },
        {
            "id": 10,
            "tai_xe_id": 1,
            "xe_id": 2,
            "trang_thai": "DANG_THUC_HIEN",
        },
    ]
    with patch("database.schedule_service.db.transaction", side_effect=_fake_tx(cur)):
        ok, code, msg = quan_ly_xu_ly_yeu_cau_doi_lich(50, "DA_DUYET", actor_id=1)
    assert ok is False
    assert code == 409
    assert "đã bắt đầu thực hiện" in msg.lower()


def test_p0_04_block_approve_stale_request_when_driver_reassigned():
    cur = MagicMock()
    cur.fetchone.side_effect = [
        {
            "id": 51,
            "lich_chay_id": 10,
            "tai_xe_id": 1,
            "loai_yeu_cau": "HUY_LICH",
            "ly_do": "Xin huy",
            "trang_thai": "CHO_DUYET",
            "du_lieu_de_xuat": {},
        },
        {
            "id": 10,
            "tai_xe_id": 2,  # Da doi sang tai xe 2
            "xe_id": 2,
            "trang_thai": "DA_XAC_NHAN",
        },
        None,  # Chua co chuyen DANG_CHAY
    ]
    with patch("database.schedule_service.db.transaction", side_effect=_fake_tx(cur)):
        ok, code, msg = quan_ly_xu_ly_yeu_cau_doi_lich(51, "DA_DUYET", actor_id=1)
    assert ok is False
    assert code == 409
    assert "lỗi thời" in msg.lower()
