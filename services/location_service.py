import math
import os
import sys
import threading
import time

import requests

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.location_config import DEMO_LOCATION


CACHE_TTL_SECONDS = 600  # 10 phut
REAL_GPS_STALE_SECONDS = 900  # 15 phut

_cache_lock = threading.Lock()
_cached_key = None
_cached_rest_stop = None
_cached_at = 0.0
_fetch_in_progress = False

# Cache danh sach tram xang / tram nghi theo o luoi toa do (~300m)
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


def _query_overpass_nearby(lat, lng, radius_m=5000, limit=8):
    """
    Truy van OpenStreetMap Overpass API lay ca Tram xang (fuel) va Tram dung nghi / Quan ca phe.
    """
    query = f"""
    [out:json][timeout:6];
    (
      node["amenity"="fuel"](around:{radius_m},{lat},{lng});
      way["amenity"="fuel"](around:{radius_m},{lat},{lng});
      node["highway"~"rest_area|services"](around:{radius_m},{lat},{lng});
      way["highway"~"rest_area|services"](around:{radius_m},{lat},{lng});
      node["amenity"="cafe"](around:{min(radius_m, 3000)},{lat},{lng});
    );
    out center 25;
    """
    resp = requests.post(
        "https://overpass-api.de/api/interpreter",
        data={"data": query},
        headers={"User-Agent": "DACN1 Driver Safety System/3.0"},
        timeout=6,
    )
    if resp.status_code != 200:
        return []

    elements = (resp.json() or {}).get("elements") or []
    results = []
    seen_names = set()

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

        dedup_key = (category, display_name.lower())
        if dedup_key in seen_names:
            continue
        seen_names.add(dedup_key)

        addr_parts = [
            tags.get("addr:housenumber"),
            tags.get("addr:street"),
            tags.get("addr:district") or tags.get("addr:suburb"),
            tags.get("addr:city"),
        ]
        address = ", ".join([p for p in addr_parts if p]) or ""

        dist_km = round(calculate_distance(lat, lng, float(p_lat), float(p_lng)), 2)
        results.append({
            "name": display_name,
            "category": category,
            "category_label": category_label,
            "distance_km": dist_km,
            "lat": round(float(p_lat), 6),
            "lng": round(float(p_lng), 6),
            "address": address,
        })

    # Sap xep uu tien khoang cach gan nhat
    results.sort(key=lambda item: item["distance_km"])
    return results[:limit]


def _query_nominatim_nearby(lat, lng, limit=6):
    """
    Fallback sang Nominatim neu Overpass qua tai/timeout.
    """
    headers = {"User-Agent": "DACN1 Driver Safety System/3.0"}
    search_specs = [
        ("fuel station", "fuel", "Trạm xăng"),
        ("rest area", "rest_area", "Trạm dừng nghỉ"),
        ("cafe", "cafe", "Điểm nghỉ / Cà phê"),
    ]
    results = []
    seen = set()

    for keyword, cat, cat_label in search_specs:
        try:
            url = "https://nominatim.openstreetmap.org/search"
            params = {
                "q": keyword,
                "format": "json",
                "limit": 4,
                "viewbox": f"{lng - 0.04},{lat + 0.04},{lng + 0.04},{lat - 0.04}",
                "bounded": 1,
            }
            resp = requests.get(url, params=params, headers=headers, timeout=5)
            if resp.status_code != 200:
                continue
            for place in resp.json() or []:
                p_lat = float(place["lat"])
                p_lng = float(place["lon"])
                full_name = place.get("display_name") or keyword
                short_name = full_name.split(",")[0].strip()
                if short_name.lower() in seen:
                    continue
                seen.add(short_name.lower())
                results.append({
                    "name": short_name,
                    "category": cat,
                    "category_label": cat_label,
                    "distance_km": round(calculate_distance(lat, lng, p_lat, p_lng), 2),
                    "lat": round(p_lat, 6),
                    "lng": round(p_lng, 6),
                    "address": full_name,
                })
        except Exception:
            continue

    results.sort(key=lambda item: item["distance_km"])
    return results[:limit]


def find_nearby_rest_stops(lat, lng, radius_m=5000, limit=6):
    """
    Tim danh sach tram xang & tram dung nghi gan toa do GPS that (lat, lng).
    Co cache 10 phut theo o luoi toa do de phan hoi cuc nhanh.
    """
    key = _location_key(lat, lng)
    now = time.time()

    with _places_cache_lock:
        cached = _places_cache.get(key)
        if cached and (now - cached["at"]) < CACHE_TTL_SECONDS:
            return list(cached["places"])

    places = []
    try:
        places = _query_overpass_nearby(lat, lng, radius_m=radius_m, limit=limit)
    except Exception:
        places = []

    if not places:
        try:
            places = _query_nominatim_nearby(lat, lng, limit=limit)
        except Exception:
            places = []

    if places:
        with _places_cache_lock:
            _places_cache[key] = {"places": places, "at": time.time()}

    return places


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
            "nearby_stops": [],
            "nearest_stop": None,
            "pending_alert_event_id": None,
            "pending_alert_message": None,
            "pending_alert_at": 0.0,
            "gps_responded_event_id": None,
            "vehicle_announce_event_id": None,
            "vehicle_should_announce": False,
        }
        _driver_states[tid] = state
    return state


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
    places = find_nearby_rest_stops(lat_f, lng_f, radius_m=5000, limit=6)
    nearest = places[0] if places else None
    now = time.time()

    with _driver_lock:
        state = _get_or_create_driver_state(tai_xe_id)
        state["lat"] = round(lat_f, 6)
        state["lng"] = round(lng_f, 6)
        state["accuracy"] = accuracy
        state["location_updated_at"] = now
        state["nearby_stops"] = places
        state["nearest_stop"] = nearest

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
        "lat": round(lat_f, 6),
        "lng": round(lng_f, 6),
        "updated_at": now,
        "nearest_stop": nearest,
        "nearby_stops": places,
        "voice_text": format_rest_stop_voice_text(nearest),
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
            "nearest_stop": state["nearest_stop"],
            "nearby_stops": list(state["nearby_stops"]),
            "voice_text": format_rest_stop_voice_text(state["nearest_stop"]),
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

        nearest = state["nearest_stop"]
        return {
            "has_real_gps": is_fresh,
            "lat": state["lat"],
            "lng": state["lng"],
            "location_updated_at": state["location_updated_at"],
            "nearest_stop": nearest,
            "nearby_stops": list(state["nearby_stops"]),
            "should_announce": should_announce,
            "alert_event_id": state.get("vehicle_announce_event_id"),
            "voice_text": format_rest_stop_voice_text(nearest),
        }


# ==============================================================================
# CAC HAM CU TUONG THICH NGUOC CHO MAIN.PY (OFFLINE-FIRST CACHE)
# ==============================================================================

def set_cached_rest_stop(stop_dict):
    """Cap nhat cache cuc bo tren xe khi nhan duoc tram nghi tu GPS dien thoai qua Server."""
    global _cached_rest_stop, _cached_at
    if not stop_dict:
        return
    with _cache_lock:
        _cached_rest_stop = stop_dict
        _cached_at = time.time()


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

    places = find_nearby_rest_stops(lat, lng, radius_m=5000, limit=5)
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
    prefetch_nearest_rest_stop_async()
    with _cache_lock:
        return _cached_rest_stop


if __name__ == "__main__":
    vi_tri = get_current_location()
    print("Vi tri:", vi_tri)
    stops = find_nearby_rest_stops(vi_tri[0], vi_tri[1])
    print("Cac tram gan nhat:", stops[:3])
