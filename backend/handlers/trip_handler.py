"""
HTTP Handler cho nhom endpoint chuyen thuc te & lich su ket noi camera.
"""

from flask import g, jsonify, request

from backend.middleware.auth_guard import get_current_scope, parse_json_object
from backend.services.trip_service import TripService
from backend.validators.common import parse_positive_int_param, require_driver_link


def handle_driver_trips(service=None):
    svc = service or TripService()
    tai_xe_id, err = require_driver_link(g.current_user)
    if err:
        return jsonify({"success": False, "message": err}), 400
    rows = svc.list_driver_trips(tai_xe_id=tai_xe_id)
    return jsonify({"success": True, "data": rows})


def handle_driver_start_trip(service=None):
    svc = service or TripService()
    tai_xe_id, err = require_driver_link(g.current_user)
    if err:
        return jsonify({"success": False, "message": err}), 400

    data, parse_err = parse_json_object(allow_empty=False)
    if parse_err:
        return jsonify({"success": False, "message": parse_err}), 400

    chuyen_id, status_code, message, camera_status = svc.start_driver_trip(
        lich_chay_id=data.get("lich_chay_id"),
        tai_xe_id=tai_xe_id,
        actor_id=g.current_user["id"],
        ghi_chu=data.get("ghi_chu"),
    )
    if chuyen_id is None:
        return jsonify({"success": False, "message": message}), status_code

    return jsonify({
        "success": True,
        "message": message,
        "id": chuyen_id,
        "camera_status": camera_status,
    }), 201


def handle_driver_complete_trip(chuyen_id, service=None):
    svc = service or TripService()
    tai_xe_id, err = require_driver_link(g.current_user)
    if err:
        return jsonify({"success": False, "message": err}), 400

    data, parse_err = parse_json_object(allow_empty=True)
    if parse_err:
        return jsonify({"success": False, "message": parse_err}), 400

    ok, status_code, message = svc.complete_driver_trip(
        chuyen_id=chuyen_id,
        tai_xe_id=tai_xe_id,
        actor_id=g.current_user["id"],
        ghi_chu=data.get("ghi_chu"),
    )
    return jsonify({"success": ok, "message": message}), status_code


def handle_driver_camera_status(service=None):
    svc = service or TripService()
    tai_xe_id, err = require_driver_link(g.current_user)
    if err:
        return jsonify({"success": False, "message": err}), 400
    status = svc.get_driver_camera_status(tai_xe_id)
    return jsonify({"success": True, "data": status})


def handle_admin_trips(service=None):
    svc = service or TripService()
    trang_thai = request.args.get("trang_thai")
    rows = svc.list_admin_trips(scope=get_current_scope(), trang_thai=trang_thai)
    return jsonify({"success": True, "data": rows})


def handle_admin_force_complete_trip(chuyen_id, service=None):
    svc = service or TripService()
    data, parse_err = parse_json_object(allow_empty=False)
    if parse_err:
        return jsonify({"success": False, "message": parse_err}), 400

    ly_do = data.get("ly_do_ngoai_le") or data.get("ly_do")
    ok, status_code, message = svc.force_complete_trip(
        chuyen_id=chuyen_id,
        ly_do_ngoai_le=ly_do,
        actor_id=g.current_user["id"],
        actor_role=g.current_user["vai_tro"],
        scope=get_current_scope(),
    )
    return jsonify({"success": ok, "message": message}), status_code


def handle_admin_device_connection_logs(device_id, service=None):
    svc = service or TripService()
    chuyen_id, err_chuyen = parse_positive_int_param(
        request.args.get("chuyen_thuc_te_id"),
        "chuyen_thuc_te_id",
        default=None,
    )
    if err_chuyen:
        return jsonify({"success": False, "message": err_chuyen}), 400

    limit, err_limit = parse_positive_int_param(
        request.args.get("limit"),
        "limit",
        default=50,
        max_value=200,
    )
    if err_limit:
        return jsonify({"success": False, "message": err_limit}), 400

    rows = svc.list_device_connection_logs(
        device_id=device_id,
        chuyen_thuc_te_id=chuyen_id,
        limit=limit,
        scope=get_current_scope(),
    )
    return jsonify({"success": True, "data": rows})
