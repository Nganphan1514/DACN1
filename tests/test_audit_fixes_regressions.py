"""
Regression tests for all P0, P1, and P2 security & architecture audit fixes.
"""

from pathlib import Path
from unittest.mock import patch

import pytest
from flask_jwt_extended import create_access_token

from backend.middleware.auth_guard import (
    _is_token_version_valid,
    get_current_scope,
    resolve_driver_id,
)
from config.app_config import parse_cors_origins, resolve_required_secret
from core.ops_rules import ROLE_QUAN_LY


# ============================================================
# P0-1: Secret keys must not fall back to hardcoded defaults
# ============================================================

def test_p0_secret_key_fails_fast_in_production_when_missing(monkeypatch):
    monkeypatch.delenv("TEST_PROD_SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="Thieu bien moi truong bat buoc"):
        resolve_required_secret("TEST_PROD_SECRET_KEY", min_length=32, is_production=True)


def test_p0_secret_key_rejects_weak_or_placeholder_in_production(monkeypatch):
    monkeypatch.setenv("TEST_PROD_SECRET_KEY", "dacn1-dev-secret-key-change-in-production-32bytes")
    with pytest.raises(RuntimeError, match="khong an toan cho production"):
        resolve_required_secret("TEST_PROD_SECRET_KEY", min_length=32, is_production=True)

    monkeypatch.setenv("TEST_PROD_SECRET_KEY", "too-short")
    with pytest.raises(RuntimeError, match="khong an toan cho production"):
        resolve_required_secret("TEST_PROD_SECRET_KEY", min_length=32, is_production=True)

    strong = "S" * 40
    monkeypatch.setenv("TEST_PROD_SECRET_KEY", strong)
    assert resolve_required_secret("TEST_PROD_SECRET_KEY", min_length=32, is_production=True) == strong


def test_p0_secret_key_dev_ephemeral_is_not_hardcoded(monkeypatch):
    monkeypatch.delenv("TEST_DEV_EPHEMERAL_SECRET", raising=False)
    val = resolve_required_secret("TEST_DEV_EPHEMERAL_SECRET", min_length=32, is_production=False)
    assert len(val) >= 32
    assert "dacn1-dev" not in val


# ============================================================
# P0-2: resolve_driver_id fail-closed on DB error & enforces scope
# ============================================================

def test_p0_resolve_driver_id_fails_closed_on_db_error():
    from backend.app import app

    manager_user = {
        "id": 10,
        "vai_tro": ROLE_QUAN_LY,
        "cong_ty_id": 1,
        "chi_nhanh_id": 10,
        "doi_xe_id": 100,
    }
    with app.test_request_context("/api/driver/profile"):
        from flask import g

        g.current_user = manager_user
        with patch("database.mysql_service.db.fetch_one", side_effect=RuntimeError("db down")):
            driver_id, allowed = resolve_driver_id(501)
            assert driver_id is None
            assert allowed is False


def test_p0_resolve_driver_id_enforces_org_scope():
    from backend.app import app

    manager_user = {
        "id": 10,
        "vai_tro": ROLE_QUAN_LY,
        "cong_ty_id": 1,
        "chi_nhanh_id": 10,
        "doi_xe_id": 100,
    }
    with app.test_request_context("/api/driver/profile"):
        from flask import g

        g.current_user = manager_user
        # Driver in DIFFERENT fleet (doi_xe_id=999) -> denied
        with patch(
            "database.mysql_service.db.fetch_one",
            return_value={"cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 999},
        ):
            driver_id, allowed = resolve_driver_id(501)
            assert driver_id is None
            assert allowed is False

        # Driver in SAME fleet (doi_xe_id=100) -> allowed
        with patch(
            "database.mysql_service.db.fetch_one",
            return_value={"cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 100},
        ):
            driver_id, allowed = resolve_driver_id(501)
            assert driver_id == 501
            assert allowed is True

        # Driver not found -> denied
        with patch("database.mysql_service.db.fetch_one", return_value=None):
            driver_id, allowed = resolve_driver_id(9999)
            assert driver_id is None
            assert allowed is False


def test_get_current_scope_accepts_explicit_user():
    scope = get_current_scope({"id": 5, "vai_tro": ROLE_QUAN_LY, "cong_ty_id": 1, "chi_nhanh_id": 2, "doi_xe_id": 3})
    assert scope["doi_xe_id"] == 3


# ============================================================
# P0-3 & P1-1: token_version fail-closed on exception & reject missing tv
# ============================================================

def test_p0_token_version_check_fails_closed_on_db_exception():
    with patch("database.mysql_service.db.fetch_one", side_effect=RuntimeError("connection lost")):
        assert _is_token_version_valid(1, 1) is False


def test_p1_legacy_token_without_tv_is_rejected():
    assert _is_token_version_valid(1, None) is False

    from backend.app import app

    client = app.test_client()
    with app.app_context():
        legacy_token = create_access_token(
            identity="77",
            additional_claims={"ten_dang_nhap": "legacy", "vai_tro": ROLE_QUAN_LY},
        )
    with patch("backend.middleware.auth_guard._is_account_active", return_value=True):
        res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {legacy_token}"})
        assert res.status_code == 401


# ============================================================
# P1-2: CORS restrictions
# ============================================================

def test_p1_cors_origins_parsing_and_enforcement():
    assert parse_cors_origins("", is_production=True) == []
    assert parse_cors_origins("https://app.example.com, https://admin.example.com/", is_production=True) == [
        "https://app.example.com",
        "https://admin.example.com",
    ]
    with pytest.raises(RuntimeError, match="CORS_ALLOWED_ORIGINS"):
        parse_cors_origins("*", is_production=True)

    from backend.app import app

    client = app.test_client()
    res = client.get("/api/auth/me", headers={"Origin": "https://evil.example.com"})
    assert res.headers.get("Access-Control-Allow-Origin") != "*"
    assert res.headers.get("Access-Control-Allow-Origin") != "https://evil.example.com"


# ============================================================
# P2-1 & P2-2: No SELECT * in mysql_service.py & layered backend
# ============================================================

def test_p2_no_select_star_in_mysql_service():
    content = Path("database/mysql_service.py").read_text(encoding="utf-8")
    assert "SELECT *" not in content.upper()


def test_p2_layered_architecture_modules_exist_and_work():
    from backend.handlers.auth_handler import handle_login
    from backend.repositories.auth_repository import AuthRepository
    from backend.services.auth_service import AuthService
    from backend.validators.common import parse_positive_int_param, validate_login_payload

    assert callable(handle_login)
    assert validate_login_payload({"ten_dang_nhap": " admin ", "mat_khau": "123"}) == ("admin", "123", None)
    assert parse_positive_int_param("250", "limit", default=50, max_value=200) == (200, None)
    assert parse_positive_int_param("-1", "limit")[1] is not None

    repo = AuthRepository(
        login_fn=lambda u, p, raise_on_db_error=True: None,
    )
    svc = AuthService(repository=repo)
    assert svc.login("nobody", "wrong") == (None, None)
