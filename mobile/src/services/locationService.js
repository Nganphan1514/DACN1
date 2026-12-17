import { Linking, Platform } from "react-native";
import * as Location from "expo-location";
import { apiRequest } from "../config/api";

const RECENT_FIX_MS = 15_000;
const GPS_FIX_TIMEOUT_MS = 6_000;
const LOCATION_PERMISSION_ERROR = "Chưa cấp quyền vị trí GPS. Hãy bật quyền Vị trí để định vị trạm xăng & trạm nghỉ.";

async function getPositionWithTimeout(maximumAge) {
  const options = {
    accuracy: Location.Accuracy.Balanced,
    ...(Platform.OS === "web" ? { maximumAge, timeout: GPS_FIX_TIMEOUT_MS } : {}),
  };
  let timer;
  try {
    return await Promise.race([
      Location.getCurrentPositionAsync(options),
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error("GPS fix timed out")), GPS_FIX_TIMEOUT_MS);
      }),
    ]);
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Xin quyen va lay toa do GPS that tu dien thoai (hoac trinh duyet Web).
 * Tra ve: { ok: boolean, lat?: number, lng?: number, accuracy?: number, error?: string }
 */
export async function getRealPhoneCoordinates({ preferFresh = false } = {}) {
  try {
    let recent = null;
    if (Platform.OS !== "web") {
      let permission = await Location.getForegroundPermissionsAsync();
      if (!permission.granted && permission.canAskAgain) {
        permission = await Location.requestForegroundPermissionsAsync();
      }
      if (!permission.granted) return { ok: false, error: LOCATION_PERMISSION_ERROR };
      if (!preferFresh) {
        recent = await Location.getLastKnownPositionAsync({
          maxAge: RECENT_FIX_MS,
          requiredAccuracy: 150,
        }).catch(() => null);
      }
    }

    const pos = recent || await getPositionWithTimeout(preferFresh ? 0 : RECENT_FIX_MS);

    return {
      ok: true,
      lat: pos.coords.latitude,
      lng: pos.coords.longitude,
      accuracy: pos.coords.accuracy ?? null,
    };
  } catch (error) {
    if (Platform.OS === "web" && error?.code === 1) {
      return { ok: false, error: LOCATION_PERMISSION_ERROR };
    }
    return {
      ok: false,
      error: "Không lấy được tọa độ GPS hiện tại. Kiểm tra dịch vụ định vị (Location Services).",
    };
  }
}

/**
 * Gui toa do GPS that cua dien thoai tai xe len Server de Server tim tram xang / tram nghi
 * va dong bo nguoc ve camera tren xe.
 */
export async function syncDriverGpsToServer({ alertEventId = null, preferFresh = false } = {}) {
  const gps = await getRealPhoneCoordinates({ preferFresh: preferFresh || alertEventId !== null });
  if (!gps.ok) {
    return { ok: false, error: gps.error };
  }

  const res = await apiRequest("/api/driver/location", {
    method: "POST",
    timeoutMs: 13000,
    body: JSON.stringify({
      lat: gps.lat,
      lng: gps.lng,
      accuracy: gps.accuracy,
      alert_event_id: alertEventId,
    }),
  });

  if (res.data?.success && res.data?.data) {
    return { ok: true, data: res.data.data };
  }
  return {
    ok: false,
    error: res.data?.message || "Không thể đồng bộ GPS lên máy chủ.",
  };
}

/**
 * Kiem tra xem xe co vua bao canh bao BUON_NGU len Server can dien thoai gui GPS gap khong.
 */
export async function fetchDriverLocationAlertStatus() {
  const res = await apiRequest("/api/driver/location-alert-status", {
    method: "GET",
    timeoutMs: 10000,
  });
  if (res.data?.success && res.data?.data) {
    return { ok: true, data: res.data.data };
  }
  return { ok: false, data: null };
}

/**
 * Mo ung dung ban do chi duong (Google Maps / Apple Maps) toi tram xang / tram nghi.
 */
export async function openNavigationToStop(stop) {
  if (!stop || stop.lat == null || stop.lng == null) return;
  const label = encodeURIComponent(stop.name || "Trạm dừng nghỉ");
  const { lat, lng } = stop;

  const url =
    Platform.OS === "ios"
      ? `http://maps.apple.com/?daddr=${lat},${lng}&q=${label}`
      : Platform.OS === "android"
      ? `google.navigation:q=${lat},${lng}`
      : `https://www.google.com/maps/dir/?api=1&destination=${lat},${lng}`;

  const fallbackUrl = `https://www.google.com/maps/dir/?api=1&destination=${lat},${lng}`;
  try {
    const canOpen = await Linking.canOpenURL(url);
    await Linking.openURL(canOpen ? url : fallbackUrl);
  } catch (_e) {
    Linking.openURL(fallbackUrl).catch(() => {});
  }
}

export function openNearbyRestStopsMap() {
  const query = encodeURIComponent("trạm xăng hoặc trạm dừng nghỉ gần tôi");
  return Linking.openURL(`https://www.google.com/maps/search/?api=1&query=${query}`).catch(() => {});
}
