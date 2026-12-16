import { Linking, Platform } from "react-native";
import * as Location from "expo-location";
import { apiRequest } from "../config/api";

/**
 * Xin quyen va lay toa do GPS that tu dien thoai (hoac trinh duyet Web).
 * Tra ve: { ok: boolean, lat?: number, lng?: number, accuracy?: number, error?: string }
 */
export async function getRealPhoneCoordinates() {
  try {
    const { status } = await Location.requestForegroundPermissionsAsync();
    if (status !== "granted") {
      return {
        ok: false,
        error: "Chưa cấp quyền vị trí GPS. Hãy bật quyền Vị trí để định vị trạm xăng & trạm nghỉ.",
      };
    }

    const pos = await Location.getCurrentPositionAsync({
      accuracy: Location.Accuracy.Balanced,
    });

    return {
      ok: true,
      lat: pos.coords.latitude,
      lng: pos.coords.longitude,
      accuracy: pos.coords.accuracy ?? null,
    };
  } catch (e) {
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
export async function syncDriverGpsToServer({ alertEventId = null } = {}) {
  const gps = await getRealPhoneCoordinates();
  if (!gps.ok) {
    return { ok: false, error: gps.error };
  }

  const res = await apiRequest("/api/driver/location", {
    method: "POST",
    timeoutMs: 18000,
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
