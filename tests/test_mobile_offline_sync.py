"""
Comprehensive regression tests for C1-C3, H4, H5, H6, M1, M2.
"""

import queue
from unittest.mock import patch

from flask_jwt_extended import create_access_token

from core.ops_rules import ROLE_QUAN_LY, ROLE_TAI_XE


def _make_jwt(app, user_id=70, vai_tro=ROLE_TAI_XE, tai_xe_id=501, cong_ty_id=1, chi_nhanh_id=10, doi_xe_id=100):
    with app.app_context():
        return create_access_token(
            identity=str(user_id),
            additional_claims={
                "ten_dang_nhap": f"u_{user_id}",
                "vai_tro": vai_tro,
                "tai_xe_id": tai_xe_id,
                "cong_ty_id": cong_ty_id,
                "chi_nhanh_id": chi_nhanh_id,
                "doi_xe_id": doi_xe_id,
                "tv": 1,
            },
        )


def test_offline_events_requires_auth():
    from backend.app import app

    client = app.test_client()
    res = client.post("/api/ai/offline-events", json={"events": []})
    assert res.status_code == 401


def test_offline_events_blocks_idor_and_validates_payload_h4():
    from backend.app import app

    client = app.test_client()
    tok_tx = _make_jwt(app, user_id=71, vai_tro=ROLE_TAI_XE, tai_xe_id=501)

    with patch("backend.middleware.auth_guard._is_account_active", return_value=True), \
         patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True):
        # Empty events list -> 400
        assert client.post(
            "/api/ai/offline-events",
            json={"events": []},
            headers={"Authorization": f"Bearer {tok_tx}"},
        ).status_code == 400

        # H4: Missing event_id -> 400
        assert client.post(
            "/api/ai/offline-events",
            json={"events": [{"tai_xe_id": 501, "type": "OFFLINE_UNRESPONSIVE"}]},
            headers={"Authorization": f"Bearer {tok_tx}"},
        ).status_code == 400

        # H4: event_id > 64 chars -> 400
        assert client.post(
            "/api/ai/offline-events",
            json={"events": [{"event_id": "x" * 65, "tai_xe_id": 501, "type": "OFFLINE_UNRESPONSIVE"}]},
            headers={"Authorization": f"Bearer {tok_tx}"},
        ).status_code == 400

        # H4: Invalid risk_score type (string/list/bool) -> 400 (never 500!)
        for bad_risk in ("high", [1], True, 11, -1):
            assert client.post(
                "/api/ai/offline-events",
                json={"events": [{"event_id": "mob-1", "tai_xe_id": 501, "type": "OFFLINE_UNRESPONSIVE", "risk_score": bad_risk}]},
                headers={"Authorization": f"Bearer {tok_tx}"},
            ).status_code == 400

        # H4: occurred_at without timezone -> 400
        assert client.post(
            "/api/ai/offline-events",
            json={"events": [{"event_id": "mob-1", "tai_xe_id": 501, "type": "OFFLINE_UNRESPONSIVE", "occurred_at": "2026-12-17T10:00:00"}]},
            headers={"Authorization": f"Bearer {tok_tx}"},
        ).status_code == 400

        # IDOR: Driver 501 attempting to sync event for driver 999 -> 403
        assert client.post(
            "/api/ai/offline-events",
            json={"events": [{"event_id": "mob-idor-1", "tai_xe_id": 999, "type": "OFFLINE_UNRESPONSIVE"}]},
            headers={"Authorization": f"Bearer {tok_tx}"},
        ).status_code == 403


def test_c1_c2_m1_offline_events_sync_db_error_duplicate_and_scope():
    from backend.app import app

    client = app.test_client()
    tok_tx = _make_jwt(app, user_id=72, vai_tro=ROLE_TAI_XE, tai_xe_id=501)

    # 1. C1: DB failure must NOT acknowledge event_id -> returns 503 with failed_event_ids
    with patch("backend.middleware.auth_guard._is_account_active", return_value=True), \
         patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True), \
         patch("backend.routes.ai_monitor_routes.lay_tai_xe_theo_id", return_value={"id": 501, "ho_ten": "Nguyen Van B"}), \
         patch("backend.routes.ai_monitor_routes.lay_xe_theo_tai_xe", return_value={"id": 3, "bien_so": "43A-999.99"}), \
         patch("backend.routes.ai_monitor_routes.lay_pham_vi_tai_xe", return_value={"doi_xe_id": 100, "chi_nhanh_id": 10, "cong_ty_id": 1}), \
         patch("backend.routes.ai_monitor_routes.luu_su_kien_canh_bao_chi_tiet", return_value={"status": "error", "id": None}), \
         patch("backend.routes.ai_monitor_routes.broadcast_event") as mock_sse:
        res = client.post(
            "/api/ai/offline-events",
            json={
                "events": [
                    {
                        "event_id": "mob-err-1",
                        "tai_xe_id": 501,
                        "type": "OFFLINE_UNRESPONSIVE",
                        "risk_score": 0,
                        "occurred_at": "2026-12-17T04:00:00Z",
                    }
                ]
            },
            headers={"Authorization": f"Bearer {tok_tx}"},
        )
        assert res.status_code == 503
        body = res.get_json()
        assert body["synced_event_ids"] == []
        assert body["failed_event_ids"] == ["mob-err-1"]
        mock_sse.assert_not_called()

    # 2. C1 + C2 + H4(risk_score=0) + M1(caching): mixed batch created + duplicate_same_owner + duplicate_other_owner
    save_outcomes = [
        {"status": "created", "id": 321, "doi_xe_id": 100},
        {"status": "duplicate_same_owner", "id": 320, "doi_xe_id": 100},
        {"status": "duplicate_other_owner", "id": None, "doi_xe_id": None},
    ]
    with patch("backend.middleware.auth_guard._is_account_active", return_value=True), \
         patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True), \
         patch("backend.routes.ai_monitor_routes.lay_tai_xe_theo_id", return_value={"id": 501, "ho_ten": "Nguyen Van B"}) as mock_tx, \
         patch("backend.routes.ai_monitor_routes.lay_xe_theo_tai_xe", return_value={"id": 3, "bien_so": "43A-999.99"}) as mock_xe, \
         patch("backend.routes.ai_monitor_routes.lay_pham_vi_tai_xe", return_value={"doi_xe_id": 100, "chi_nhanh_id": 10, "cong_ty_id": 1}) as mock_scope, \
         patch("backend.routes.ai_monitor_routes.luu_su_kien_canh_bao_chi_tiet", side_effect=save_outcomes) as mock_save, \
         patch("backend.routes.ai_monitor_routes.broadcast_event") as mock_sse, \
         patch("backend.routes.ai_monitor_routes.send_alert_push_to_managers_async") as mock_push:
        res = client.post(
            "/api/ai/offline-events",
            json={
                "events": [
                    {"event_id": "mob-ok-1", "tai_xe_id": 501, "type": "OFFLINE_UNRESPONSIVE", "risk_score": 0, "occurred_at": "2026-12-17T04:00:00Z"},
                    {"event_id": "mob-dup-same", "tai_xe_id": 501, "type": "OFFLINE_UNRESPONSIVE", "risk_score": 8, "occurred_at": "2026-12-17T04:01:00Z"},
                    {"event_id": "mob-dup-other", "tai_xe_id": 501, "type": "OFFLINE_UNRESPONSIVE", "risk_score": 8, "occurred_at": "2026-12-17T04:02:00Z"},
                ]
            },
            headers={"Authorization": f"Bearer {tok_tx}"},
        )
        assert res.status_code == 200
        body = res.get_json()
        assert body["synced_event_ids"] == ["mob-ok-1", "mob-dup-same"]
        assert body["failed_event_ids"] == ["mob-dup-other"]

        # H4: risk_score=0 was preserved (not turned into 9)
        assert mock_save.call_args_list[0].kwargs["risk_score"] == 0
        # M1: DB lookups cached per driver in request (1 call each for 3 events!)
        assert mock_tx.call_count == 1
        assert mock_xe.call_count == 1
        assert mock_scope.call_count == 1
        # C1: SSE & push sent ONLY for newly created event (not duplicate_same_owner)
        assert mock_sse.call_count == 1
        assert mock_push.call_count == 1
        # C2: Org scope attached to SSE event
        sent_evt = mock_sse.call_args[0][0]
        assert sent_evt["cong_ty_id"] == 1
        assert sent_evt["chi_nhanh_id"] == 10
        assert sent_evt["doi_xe_id"] == 100


def test_c2_broadcast_event_isolates_companies_and_unscoped_alerts():
    from backend.routes import realtime_routes

    q_company_a = queue.Queue(maxsize=10)
    q_company_b = queue.Queue(maxsize=10)
    q_sys_admin = queue.Queue(maxsize=10)

    sub_a = (q_company_a, {"vai_tro": ROLE_QUAN_LY, "cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 100})
    sub_b = (q_company_b, {"vai_tro": ROLE_QUAN_LY, "cong_ty_id": 2, "chi_nhanh_id": 20, "doi_xe_id": 200})
    sub_sys = (q_sys_admin, {"vai_tro": "admin_he_thong", "cong_ty_id": None, "chi_nhanh_id": None, "doi_xe_id": None})

    with realtime_routes._sub_lock:
        realtime_routes._subscribers.extend([sub_a, sub_b, sub_sys])
    try:
        # Unscoped alert -> ONLY sys admin receives it, neither Company A nor Company B
        realtime_routes.broadcast_event({"type": "BUON_NGU", "message": "Unscoped"})
        assert q_company_a.empty()
        assert q_company_b.empty()
        assert not q_sys_admin.empty()
        q_sys_admin.get_nowait()

        # Company A alert -> Company A + sys admin receive it; Company B does NOT
        realtime_routes.broadcast_event({"type": "BUON_NGU", "cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 100})
        assert not q_company_a.empty()
        assert q_company_b.empty()
        assert not q_sys_admin.empty()
    finally:
        with realtime_routes._sub_lock:
            for s in (sub_a, sub_b, sub_sys):
                if s in realtime_routes._subscribers:
                    realtime_routes._subscribers.remove(s)


def test_c3_snapshot_enforces_manager_org_scope():
    from backend.app import app

    client = app.test_client()
    tok_mgr_b = _make_jwt(app, user_id=80, vai_tro=ROLE_QUAN_LY, tai_xe_id=None, cong_ty_id=2, chi_nhanh_id=20, doi_xe_id=200)

    with patch("backend.middleware.auth_guard._is_account_active", return_value=True), \
         patch("backend.middleware.auth_guard._is_token_version_valid", return_value=True):
        # Manager B trying to access snapshot belonging to Company A -> 403
        with patch(
            "database.mysql_service.lay_pham_vi_anh_snapshot",
            return_value={"tai_xe_id": 501, "cong_ty_id": 1, "chi_nhanh_id": 10, "doi_xe_id": 100},
        ):
            res = client.get("/api/snapshots/test_a.jpg", headers={"Authorization": f"Bearer {tok_mgr_b}"})
            assert res.status_code == 403

        # Orphan snapshot with no DB org record -> 403
        with patch("database.mysql_service.lay_pham_vi_anh_snapshot", return_value=None):
            res_orphan = client.get("/api/snapshots/orphan.jpg", headers={"Authorization": f"Bearer {tok_mgr_b}"})
            assert res_orphan.status_code == 403


def test_h6_decode_base64_image_rejects_oversized_payload():
    from face_auth.embedding_service import decode_base64_image

    huge_b64 = "A" * (5 * 1024 * 1024)
    frame, raw = decode_base64_image(huge_b64, max_bytes=1024 * 1024)
    assert frame is None
    assert raw is None


def test_m2_prune_expired_sessions():
    from backend.routes import ai_monitor_routes

    with ai_monitor_routes._state_lock:
        ai_monitor_routes._driver_sessions[9991] = {"last_access": 100.0}
        ai_monitor_routes._driver_sessions[9992] = {"last_access": 2000.0}
        removed = ai_monitor_routes._prune_expired_sessions(now=2100.0, ttl_seconds=600.0)
        assert removed >= 1
        assert 9991 not in ai_monitor_routes._driver_sessions
        assert 9992 in ai_monitor_routes._driver_sessions
        ai_monitor_routes._driver_sessions.pop(9992, None)
