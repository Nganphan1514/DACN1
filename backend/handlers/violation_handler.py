"""
HTTP Handler cho nhom endpoint su kien AI, vi pham va khieu nai.
"""

from flask import g, jsonify, request

from backend.middleware.auth_guard import get_current_scope, parse_json_object
from backend.services.violation_service import ViolationService
from backend.validators.common import parse_positive_int_param, require_driver_link


def handle_admin_ai_events(service=None):
    svc = service or ViolationService()
    trang_thai = request.args.get("trang_thai")
    limit, err = parse_positive_int_param(request.args.get("limit"), "limit", default=50, max_value=200)
    if err:
        return jsonify({"success": False, "message": err}), 400
    rows = svc.list_admin_ai_events(scope=get_current_scope(), trang_thai=trang_thai, limit=limit)
    return jsonify({"success": True, "data": rows})


def handle_admin_verify_violation(su_kien_id, service=None):
    svc = service or ViolationService()
    data, err = parse_json_object(allow_empty=False)
    if err:
        return jsonify({"success": False, "message": err}), 400
    ly_do = data.get("ly_do_xac_minh") or data.get("ly_do")
    vp_id, status_code, message = svc.verify_violation(
        su_kien_id=su_kien_id,
        ly_do_xac_minh=ly_do,
        actor_id=g.current_user["id"],
        actor_role=g.current_user["vai_tro"],
        scope=get_current_scope(),
    )
    if vp_id is None:
        return jsonify({"success": False, "message": message}), status_code
    return jsonify({"success": True, "message": message, "vi_pham_id": vp_id}), 201


def handle_admin_reject_ai_event(su_kien_id, service=None):
    svc = service or ViolationService()
    data, err = parse_json_object(allow_empty=False)
    if err:
        return jsonify({"success": False, "message": err}), 400
    trang_thai = data.get("trang_thai", "REJECTED")
    ly_do = data.get("ly_do") or data.get("ghi_chu_xu_ly")
    ok, status_code, message = svc.reject_ai_event(
        su_kien_id=su_kien_id,
        ly_do=ly_do,
        actor_id=g.current_user["id"],
        actor_role=g.current_user["vai_tro"],
        trang_thai=trang_thai,
        scope=get_current_scope(),
    )
    return jsonify({"success": ok, "message": message}), status_code


def handle_admin_violations(service=None):
    svc = service or ViolationService()
    trang_thai = request.args.get("trang_thai")
    rows = svc.list_admin_violations(scope=get_current_scope(), trang_thai=trang_thai)
    return jsonify({"success": True, "data": rows})


def handle_admin_appeals(service=None):
    svc = service or ViolationService()
    trang_thai = request.args.get("trang_thai")
    rows = svc.list_admin_appeals(scope=get_current_scope(), trang_thai=trang_thai)
    return jsonify({"success": True, "data": rows})


def handle_admin_appeal_history(khieu_nai_id, service=None):
    svc = service or ViolationService()
    rows = svc.list_appeal_history(khieu_nai_id, scope=get_current_scope())
    return jsonify({"success": True, "data": rows})


def handle_admin_decide_appeal(khieu_nai_id, service=None):
    svc = service or ViolationService()
    data, err = parse_json_object(allow_empty=False)
    if err:
        return jsonify({"success": False, "message": err}), 400
    ok, status_code, message = svc.decide_appeal(
        khieu_nai_id=khieu_nai_id,
        quyet_dinh=data.get("quyet_dinh"),
        ly_do_ket_luan=data.get("ly_do_ket_luan") or data.get("ly_do"),
        actor_id=g.current_user["id"],
        actor_role=g.current_user["vai_tro"],
        scope=get_current_scope(),
    )
    return jsonify({"success": ok, "message": message}), status_code


def handle_driver_ai_events(service=None):
    svc = service or ViolationService()
    tai_xe_id, err = require_driver_link(g.current_user)
    if err:
        return jsonify({"success": False, "message": err}), 400
    rows = svc.list_driver_ai_events(tai_xe_id=tai_xe_id, limit=50)
    return jsonify({"success": True, "data": rows})


def handle_driver_verified_violations(service=None):
    svc = service or ViolationService()
    tai_xe_id, err = require_driver_link(g.current_user)
    if err:
        return jsonify({"success": False, "message": err}), 400
    rows = svc.list_driver_violations(tai_xe_id=tai_xe_id)
    return jsonify({"success": True, "data": rows})


def handle_driver_create_appeal(vi_pham_id, service=None):
    svc = service or ViolationService()
    tai_xe_id, err = require_driver_link(g.current_user)
    if err:
        return jsonify({"success": False, "message": err}), 400

    data = request.get_json(silent=True) or {}
    kn_id, status_code, message = svc.create_driver_appeal(
        vi_pham_id=vi_pham_id,
        tai_xe_id=tai_xe_id,
        noi_dung_giai_trinh=data.get("noi_dung_giai_trinh"),
        minh_chung_urls=data.get("minh_chung_urls") or [],
        actor_id=g.current_user["id"],
    )
    if kn_id is None:
        return jsonify({"success": False, "message": message}), status_code
    return jsonify({"success": True, "message": message, "id": kn_id}), 201


def handle_driver_appeals(service=None):
    svc = service or ViolationService()
    tai_xe_id, err = require_driver_link(g.current_user)
    if err:
        return jsonify({"success": False, "message": err}), 400
    rows = svc.list_driver_appeals(tai_xe_id=tai_xe_id)
    return jsonify({"success": True, "data": rows})


def handle_driver_supplement_appeal(khieu_nai_id, service=None):
    svc = service or ViolationService()
    tai_xe_id, err = require_driver_link(g.current_user)
    if err:
        return jsonify({"success": False, "message": err}), 400

    data = request.get_json(silent=True) or {}
    ok, status_code, message = svc.supplement_driver_appeal(
        khieu_nai_id=khieu_nai_id,
        tai_xe_id=tai_xe_id,
        ghi_chu_bo_sung=data.get("ghi_chu_bo_sung"),
        minh_chung_urls=data.get("minh_chung_urls") or [],
        actor_id=g.current_user["id"],
    )
    return jsonify({"success": ok, "message": message}), status_code
