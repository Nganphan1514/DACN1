from unittest.mock import ANY, patch

from flask_jwt_extended import create_access_token

from core.ops_rules import ROLE_QUAN_LY, ROLE_TAI_XE
from database.mysql_service import DatabaseUnavailableError


def _make_jwt(app, user_id, vai_tro, tai_xe_id=None):
    with app.app_context():
        return create_access_token(
            identity=str(user_id),
            additional_claims={
                "ten_dang_nhap": f"qa_{user_id}",
                "vai_tro": vai_tro,
                "tai_xe_id": tai_xe_id,
                "cong_ty_id": 1,
                "chi_nhanh_id": 10,
                "doi_xe_id": 100,
            },
        )


def test_dacn1_01_non_object_json_returns_400():
    from backend.app import app

    client = app.test_client()
    tok_tx = _make_jwt(app, 901, ROLE_TAI_XE, tai_xe_id=501)
    bad_payloads = ['["sample"]', "[]", '"hello"', "123", "{malformed"]

    with patch("backend.middleware.auth_guard._is_account_active", return_value=True), \
         patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True):
        for raw in bad_payloads:
            r_login = client.post("/api/auth/login", data=raw, content_type="application/json")
            assert r_login.status_code == 400, f"login failed for {raw}: {r_login.status_code}"

            r_start = client.post(
                "/api/driver/trips/start",
                data=raw,
                content_type="application/json",
                headers={"Authorization": f"Bearer {tok_tx}"},
            )
            assert r_start.status_code == 400, f"start failed for {raw}: {r_start.status_code}"

            r_complete = client.post(
                "/api/driver/trips/1/complete",
                data=raw,
                content_type="application/json",
                headers={"Authorization": f"Bearer {tok_tx}"},
            )
            assert r_complete.status_code == 400, f"complete failed for {raw}: {r_complete.status_code}"

        # Empty body on complete (optional ghi_chu) must still be allowed
        with patch("backend.routes.trip_routes.tai_xe_ket_thuc_chuyen", return_value=(True, 200, "OK")) as mock_done:
            r_empty_complete = client.post(
                "/api/driver/trips/1/complete",
                data="",
                content_type="application/json",
                headers={"Authorization": f"Bearer {tok_tx}"},
            )
            assert r_empty_complete.status_code == 200
            mock_done.assert_called_once()


def test_dacn1_02_connection_logs_query_validation():
    from backend.app import app

    client = app.test_client()
    tok_ql = _make_jwt(app, 902, ROLE_QUAN_LY)
    headers = {"Authorization": f"Bearer {tok_ql}"}

    with patch("backend.middleware.auth_guard._is_account_active", return_value=True), \
         patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True), \
         patch("backend.routes.trip_routes.lay_lich_su_ket_noi_camera", return_value=[]) as mock_logs:
        # Invalid limit / chuyen_thuc_te_id -> 400
        for qs in ("?limit=abc", "?limit=-1", "?limit=0", "?chuyen_thuc_te_id=abc", "?chuyen_thuc_te_id=-5", "?chuyen_thuc_te_id=0"):
            res = client.get(f"/api/admin/devices/test/connection-logs{qs}", headers=headers)
            assert res.status_code == 400, f"Expected 400 for {qs}, got {res.status_code}"
        mock_logs.assert_not_called()

        # Default (empty) -> 200 with limit=50
        res_def = client.get("/api/admin/devices/test/connection-logs", headers=headers)
        assert res_def.status_code == 200
        mock_logs.assert_called_with(device_id="test", chuyen_thuc_te_id=None, limit=50, scope=ANY)

        # Valid boundary values: 1, 200, 999 (clamped to 200)
        assert client.get("/api/admin/devices/test/connection-logs?limit=1&chuyen_thuc_te_id=7", headers=headers).status_code == 200
        mock_logs.assert_called_with(device_id="test", chuyen_thuc_te_id=7, limit=1, scope=ANY)

        assert client.get("/api/admin/devices/test/connection-logs?limit=999", headers=headers).status_code == 200
        mock_logs.assert_called_with(device_id="test", chuyen_thuc_te_id=None, limit=200, scope=ANY)


def test_dacn1_03_login_validates_required_fields_and_returns_503_on_db_down():
    from backend.app import app

    client = app.test_client()

    # Empty object -> 400 BEFORE touching DB
    with patch("backend.routes.auth_routes.kiem_tra_dang_nhap") as mock_login:
        r_empty = client.post("/api/auth/login", json={})
        assert r_empty.status_code == 400
        mock_login.assert_not_called()

    # Valid credentials format when DB is unavailable -> 503 (not 401)
    with patch("backend.routes.auth_routes.kiem_tra_dang_nhap", side_effect=DatabaseUnavailableError("db down")):
        r_503 = client.post("/api/auth/login", json={"ten_dang_nhap": "admin", "mat_khau": "123456"})
        assert r_503.status_code == 503
        assert r_503.get_json()["success"] is False

    # Wrong credentials when DB is up -> 401
    with patch("backend.routes.auth_routes.kiem_tra_dang_nhap", return_value=None):
        r_401 = client.post("/api/auth/login", json={"ten_dang_nhap": "admin", "mat_khau": "wrong"})
        assert r_401.status_code == 401
