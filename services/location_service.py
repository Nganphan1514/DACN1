from functools import lru_cache
import json
import math
import os
from pathlib import Path
import sys
import threading
import time

import requests

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.location_config import DEMO_LOCATION


CACHE_TTL_SECONDS = 600  # 10 phut
REAL_GPS_STALE_SECONDS = 900  # 15 phut
EMPTY_CACHE_TTL_SECONDS = 60
NEARBY_CACHE_RADIUS_KM = 0.25
MAX_PLACES_CACHE_ENTRIES = 256
OVERPASS_GLOBAL_URL = "https://overpass-api.de/api/interpreter"
OVERPASS_ASIA_URL = "https://ovp.dresel.systems/api-as/interpreter"
REST_STOP_SNAPSHOT = Path(__file__).with_name("data") / "central_vietnam_rest_stops.json"

_cache_lock = threading.Lock()
_cached_key = None
_cached_rest_stop = None
_cached_at = 0.0
_cached_real_rest_stop = None
_cached_real_at = 0.0
_fetch_in_progress = False

# Cache theo khu vuc tim kiem; tai su dung ket qua cua toa do lan can.
_places_cache = {}
_places_cache_lock = threading.Lock()

# Trang thai GPS that & canh bao buon ngu theo tung tai_xe_id
_driver_lock = threading.Lock()
_driver_states = {}


def get_current_location():
    return (DEMO_LOCATION["lat"], DEMO_LOCATION["lng"])


def calculate_distance(lat1, lng1, lat2, lng2):
    R = 6371.0

    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)

    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lng / 2) ** 2
    )

    a = max(0.0, min(1.0, a))
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return R * c


def _location_key(lat, lng):
    return (round(float(lat), 3), round(float(lng), 3))


def _overpass_bounds(lat, lng, radius_m):
    latitude_delta = radius_m / 111_000
    longitude_delta = latitude_delta / math.cos(math.radians(lat))
    return lat - latitude_delta, lng - longitude_delta, lat + latitude_delta, lng + longitude_delta


def _fetch_overpass_elements(url, query, timeout):
    response = requests.post(
        url,
        data={"data": query},
        headers={"User-Agent": "DACN1 Driver Safety System/3.0", "Accept": "application/json"},
        timeout=timeout,
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("elements"), list) or payload.get("remark"):
        raise ValueError("Incomplete response from the nearby places provider")
    return payload["elements"]


def _query_overpass_nearby(lat, lng, radius_m=5000, limit=8):
    """Use the regional Overpass instance for Vietnam, with a global fallback."""
    in_vietnam_region = 8 <= lat <= 24 and 102 <= lng <= 110
    if in_vietnam_region:
        bounds = ",".join(f"{coord:.6f}" for coord in _overpass_bounds(lat, lng, radius_m))
        cafe_bounds = ",".join(f"{coord:.6f}" for coord in _overpass_bounds(lat, lng, min(radius_m, 3000)))
    else:
        bounds = f"around:{radius_m},{lat},{lng}"
        cafe_bounds = f"around:{min(radius_m, 3000)},{lat},{lng}"

    query = f"""
    [out:json][timeout:4];
    (
      node["amenity"="fuel"]({bounds});
      way["amenity"="fuel"]({bounds});
      nwr["highway"~"^(rest_area|services)$"]({bounds});
      node["amenity"="cafe"]({cafe_bounds});
    );
    out center;
    """
    if in_vietnam_region:
        try:
            elements = _fetch_overpass_elements(OVERPASS_ASIA_URL, query, (1.5, 5.0))
        except (requests.RequestException, ValueError):
            elements = _fetch_overpass_elements(OVERPASS_GLOBAL_URL, query, (1.0, 4.0))
    else:
        elements = _fetch_overpass_elements(OVERPASS_GLOBAL_URL, query, (1.5, 5.0))

    return _select_nearby_rest_stops(elements, lat, lng, radius_m, limit)


def _select_nearby_rest_stops(elements, lat, lng, radius_m, limit):
    results = []
    for el in elements:
        tags = el.get("tags") or {}
        p_lat = el.get("lat") or (el.get("center") or {}).get("lat")
        p_lng = el.get("lon") or (el.get("center") or {}).get("lon")
        if p_lat is None or p_lng is None:
            continue

        amenity = tags.get("amenity", "")
        highway = tags.get("highway", "")

        if amenity == "fuel":
            category = "fuel"
            category_label = "Trạm xăng"
            default_name = tags.get("brand") or tags.get("operator") or "Trạm xăng gần đây"
        elif highway in ("rest_area", "services"):
            category = "rest_area"
            category_label = "Trạm dừng nghỉ"
            default_name = "Trạm dừng nghỉ"
        else:
            category = "cafe"
            category_label = "Điểm nghỉ / Cà phê"
            default_name = "Quán nghỉ chân"

        name = (tags.get("name") or default_name).strip()
        if category == "fuel" and "xăng" not in name.lower() and "petrol" not in name.lower():
            display_name = f"Trạm xăng {name}"
        else:
            display_name = name

        addr_parts = [
            tags.get("addr:housenumber"),
            tags.get("addr:street"),
            tags.get("addr:district") or tags.get("addr:suburb"),
            tags.get("addr:city"),
        ]
        address = ", ".join([p for p in addr_parts if p]) or ""

        distance = calculate_distance(lat, lng, float(p_lat), float(p_lng))
        max_radius = min(radius_m, 3000) if category == "cafe" else radius_m
        if distance > max_radius / 1000:
            continue
        results.append({
            "name": display_name,
            "category": category,
            "category_label": category_label,
            "distance_km": round(distance, 2),
            "lat": round(float(p_lat), 6),
            "lng": round(float(p_lng), 6),
            "address": address,
        })

    # Keep the closest representation of a POI and keep same-brand sites in other blocks.
    results.sort(key=lambda item: item["distance_km"])
    unique = []
    seen = set()
    for place in results:
        key = (place["category"], place["name"].casefold(), *_location_key(place["lat"], place["lng"]))
        if key in seen:
            continue
        seen.add(key)
        unique.append(place)
        if len(unique) >= limit:
            break
    return unique


@lru_cache(maxsize=1)
def _load_rest_stop_snapshot():
    try:
        with REST_STOP_SNAPSHOT.open(encoding="utf-8") as source:
            return json.load(source)
    except (OSError, ValueError):
        return None


def _snapshot_nearby(lat, lng, radius_m, limit, require_full_coverage=True):
    snapshot = _load_rest_stop_snapshot()
    if not snapshot:
        return []
    south, west, north, east = snapshot["bounds"]
    # Avoid longitudes near the poles and lookups outside the extract.
    if not (south - 0.1 <= lat <= north + 0.1 and west - 0.1 <= lng <= east + 0.1):
        return []
    if require_full_coverage:
        low_lat, low_lng, high_lat, high_lng = _overpass_bounds(lat, lng, radius_m)
        if not (south <= low_lat and west <= low_lng and high_lat <= north and high_lng <= east):
            return []
    places = _select_nearby_rest_stops(snapshot["elements"], lat, lng, radius_m, limit)
    return [{**place, "source": "osm_snapshot"} for place in places]


def _nearby_from_saved_places(places, lat, lng, radius_m):
    nearby = []
    for place in places:
        distance = calculate_distance(lat, lng, place["lat"], place["lng"])
        if distance <= radius_m / 1000:
            nearby.append({**place, "distance_km": round(distance, 2)})
    return sorted(nearby, key=lambda place: place["distance_km"])


def _lookup_nearby_rest_stops(lat, lng, radius_m, limit):
    """Return (places, fetched_at), or None if the provider could not answer."""
    key = (*_location_key(lat, lng), radius_m, limit)
    now = time.time()

    with _places_cache_lock:
        closest = None
        closest_distance = NEARBY_CACHE_RADIUS_KM
        for cached_key, cached in _places_cache.items():
            if cached_key[2:] != key[2:]:
                continue
            if not cached["places"] and cached_key != key:
                continue
            ttl = CACHE_TTL_SECONDS if cached["places"] else EMPTY_CACHE_TTL_SECONDS
            if now - cached["at"] >= ttl:
                continue
            distance = calculate_distance(lat, lng, cached["lat"], cached["lng"])
            if distance <= closest_distance:
                closest = cached
                closest_distance = distance
        if closest is not None:
            places = _nearby_from_saved_places(closest["places"], lat, lng, radius_m)
            if places or not closest["places"]:
                return places, closest["at"]

    places = _snapshot_nearby(lat, lng, radius_m, limit)
    if not places:
        try:
            places = _query_overpass_nearby(lat, lng, radius_m=radius_m, limit=limit)
        except (requests.RequestException, ValueError):
            places = _snapshot_nearby(lat, lng, radius_m, limit, require_full_coverage=False)
            if not places:
                return None

    fetched_at = time.time()
    with _places_cache_lock:
        if key not in _places_cache and len(_places_cache) >= MAX_PLACES_CACHE_ENTRIES:
            _places_cache.pop(next(iter(_places_cache)))
        _places_cache[key] = {"places": places, "at": fetched_at, "lat": lat, "lng": lng}
    return places, fetched_at


def find_nearby_rest_stops(lat, lng, radius_m=5000, limit=6):
    result = _lookup_nearby_rest_stops(float(lat), float(lng), radius_m, limit)
    return result[0] if result else []


def format_rest_stop_voice_text(stop):
    if not stop:
        return None
    name = str(stop.get("name") or "điểm dừng nghỉ").split(",")[0].strip()
    dist = stop.get("distance_km")
    if dist is not None:
        return f"{name}, cách khoảng {dist} ki lô mét"
    return name


# ==============================================================================
# QUAN LY GPS THAT CUA TAI XE & DONG BO CANH BAO BUON NGU XE <-> SERVER <-> APP
# ==============================================================================

def _get_or_create_driver_state(tai_xe_id):
    tid = int(tai_xe_id)
    state = _driver_states.get(tid)
    if state is None:
        state = {
            "tai_xe_id": tid,
            "lat": None,
            "lng": None,
            "accuracy": None,
            "location_updated_at": 0.0,
            "location_request_id": 0,
            "location_saved_id": 0,
            "nearby_stops": [],
            "rest_stops_updated_at": 0.0,
            "rest_stops_lookup_failed": False,
            "pending_alert_event_id": None,
            "pending_alert_message": None,
            "pending_alert_at": 0.0,
            "gps_responded_event_id": None,
            "vehicle_announce_event_id": None,
            "vehicle_should_announce": False,
        }
        _driver_states[tid] = state
    return state


def _driver_stop_info(state, now):
    updated_at = state["rest_stops_updated_at"]
    places = list(state["nearby_stops"]) if now - updated_at <= REAL_GPS_STALE_SECONDS else []
    if places and state["rest_stops_lookup_failed"]:
        places = _nearby_from_saved_places(places, state["lat"], state["lng"], 5000)
    nearest = places[0] if places else None
    return {
        "nearby_stops": places,
        "nearest_stop": nearest,
        "rest_stops_updated_at": updated_at,
        "rest_stops_lookup_failed": state["rest_stops_lookup_failed"],
        "voice_text": format_rest_stop_voice_text(nearest),
    }


def mark_driver_drowsy_alert(tai_xe_id, event_id=None, message=None):
    """
    Duoc goi khi Server nhan canh bao BUON_NGU tu camera tren xe:
    Danh dau de App dien thoai cua tai xe lap tuc gui GPS moi nhat len Server.
    """
    if tai_xe_id is None:
        return
    with _driver_lock:
        state = _get_or_create_driver_state(tai_xe_id)
        state["pending_alert_event_id"] = str(event_id or int(time.time()))
        state["pending_alert_message"] = message or "Phát hiện tài xế buồn ngủ"
        state["pending_alert_at"] = time.time()


def update_driver_location(tai_xe_id, lat, lng, accuracy=None, alert_event_id=None):
    """
    App dien thoai tai xe gui toa do GPS that len Server.
    Server tim ngay tram xang / tram nghi gan nhat va danh dau san sang cho xe doc len.
    """
    lat_f = float(lat)
    lng_f = float(lng)
    with _driver_lock:
        state = _get_or_create_driver_state(tai_xe_id)
        state["location_request_id"] += 1
        request_id = state["location_request_id"]
        received_at = time.time()
    result = _lookup_nearby_rest_stops(lat_f, lng_f, radius_m=5000, limit=6)
    now = time.time()

    with _driver_lock:
        if request_id > state["location_saved_id"]:
            state["lat"] = round(lat_f, 6)
            state["lng"] = round(lng_f, 6)
            state["accuracy"] = accuracy
            state["location_saved_id"] = request_id
            state["location_updated_at"] = max(received_at, math.nextafter(state["location_updated_at"], math.inf))
            state["rest_stops_lookup_failed"] = result is None
            if result is not None:
                state["nearby_stops"], state["rest_stops_updated_at"] = result

        # Neu GPS nay duoc gui de phan hoi canh bao buon ngu -> bao xe doc tram nghi moi nhat
        active_alert_id = state.get("pending_alert_event_id")
        is_recent_alert = (now - state.get("pending_alert_at", 0.0)) <= 120.0
        if alert_event_id or (active_alert_id and is_recent_alert and state.get("gps_responded_event_id") != active_alert_id):
            resp_id = str(alert_event_id or active_alert_id)
            state["gps_responded_event_id"] = resp_id
            state["vehicle_announce_event_id"] = resp_id
            state["vehicle_should_announce"] = True

        return {
            "tai_xe_id": int(tai_xe_id),
            "lat": state["lat"],
            "lng": state["lng"],
            "updated_at": state["location_updated_at"],
            **_driver_stop_info(state, now),
        }


def get_driver_location_alert_status(tai_xe_id):
    """
    App dien thoai tai xe poll dinh ky de biet:
      - Co canh bao buon ngu moi tu xe can gui GPS gap khong?
      - Danh sach tram xang / tram nghi gan nhat hien tai.
    """
    now = time.time()
    with _driver_lock:
        state = _get_or_create_driver_state(tai_xe_id)
        active_id = state.get("pending_alert_event_id")
        alert_age = now - state.get("pending_alert_at", 0.0)
        need_fresh_gps = bool(
            active_id
            and alert_age <= 120.0
            and state.get("gps_responded_event_id") != active_id
        )
        return {
            "tai_xe_id": int(tai_xe_id),
            "need_fresh_gps": need_fresh_gps,
            "alert_event_id": active_id if alert_age <= 120.0 else None,
            "alert_message": state.get("pending_alert_message") if alert_age <= 120.0 else None,
            "alert_at": state.get("pending_alert_at") if alert_age <= 120.0 else None,
            "has_real_gps": state["lat"] is not None and (now - state["location_updated_at"]) <= REAL_GPS_STALE_SECONDS,
            "lat": state["lat"],
            "lng": state["lng"],
            "location_updated_at": state["location_updated_at"],
            **_driver_stop_info(state, now),
        }


def get_vehicle_rest_stop_for_driver(tai_xe_id, consume_announce=True):
    """
    Xe (main.py) goi luong nen de lay tram xang / tram nghi gan nhat tu GPS that cua dien thoai tai xe.
    """
    now = time.time()
    with _driver_lock:
        state = _driver_states.get(int(tai_xe_id)) if tai_xe_id is not None else None
        if not state or state["lat"] is None:
            return {
                "has_real_gps": False,
                "nearest_stop": None,
                "nearby_stops": [],
                "should_announce": False,
                "voice_text": None,
            }

        is_fresh = (now - state["location_updated_at"]) <= REAL_GPS_STALE_SECONDS
        should_announce = bool(state.get("vehicle_should_announce"))
        if consume_announce and should_announce:
            state["vehicle_should_announce"] = False

        return {
            "has_real_gps": is_fresh,
            "lat": state["lat"],
            "lng": state["lng"],
            "location_updated_at": state["location_updated_at"],
            **_driver_stop_info(state, now),
            "should_announce": should_announce,
            "alert_event_id": state.get("vehicle_announce_event_id"),
        }


# ==============================================================================
# CAC HAM CU TUONG THICH NGUOC CHO MAIN.PY (OFFLINE-FIRST CACHE)
# ==============================================================================

def set_cached_rest_stop(stop_dict, fetched_at=None):
    """Cap nhat cache cuc bo tren xe khi nhan duoc tram nghi tu GPS dien thoai qua Server."""
    global _cached_real_rest_stop, _cached_real_at
    with _cache_lock:
        _cached_real_rest_stop = stop_dict
        _cached_real_at = fetched_at if fetched_at is not None else time.time()


def find_nearest_rest_stop():
    """
    Tim diem dung nghi gan nhat theo toa do mac dinh (fallback khi chua co GPS dien thoai).
    """
    global _cached_key, _cached_rest_stop, _cached_at

    lat, lng = get_current_location()
    key = _location_key(lat, lng)
    now = time.time()

    with _cache_lock:
        if (
            _cached_key == key
            and _cached_rest_stop is not None
            and (now - _cached_at) < CACHE_TTL_SECONDS
        ):
            return _cached_rest_stop

    places = find_nearby_rest_stops(lat, lng, radius_m=5000, limit=6)
    nearest = places[0] if places else None
    if nearest:
        with _cache_lock:
            _cached_key = key
            _cached_rest_stop = nearest
            _cached_at = time.time()
    return nearest


def _background_fetch_worker():
    global _fetch_in_progress
    try:
        find_nearest_rest_stop()
    finally:
        with _cache_lock:
            _fetch_in_progress = False


def prefetch_nearest_rest_stop_async():
    """
    Kich hoat tim diem dung nghi o luong nen (khong chan camera).
    """
    global _fetch_in_progress

    lat, lng = get_current_location()
    key = _location_key(lat, lng)
    now = time.time()

    with _cache_lock:
        cache_valid = (
            _cached_key == key
            and _cached_rest_stop is not None
            and (now - _cached_at) < CACHE_TTL_SECONDS
        )
        if cache_valid or _fetch_in_progress:
            return
        _fetch_in_progress = True

    thread = threading.Thread(target=_background_fetch_worker, daemon=True)
    thread.start()


def get_cached_rest_stop():
    """
    Tra ve ngay ket qua diem dung trong cache (khong block).
    """
    with _cache_lock:
        if _cached_real_at and time.time() - _cached_real_at <= REAL_GPS_STALE_SECONDS:
            return _cached_real_rest_stop
    prefetch_nearest_rest_stop_async()
    with _cache_lock:
        return _cached_rest_stop


if __name__ == "__main__":
    vi_tri = get_current_location()
    print("Vi tri:", vi_tri)
    stops = find_nearby_rest_stops(vi_tri[0], vi_tri[1])
    print("Cac tram gan nhat:", stops[:3])
