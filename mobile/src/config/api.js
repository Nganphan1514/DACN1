import { NativeModules, Platform } from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";

function readConfiguredEnvApiUrl() {
  const fromEnv =
    typeof process !== "undefined" && process?.env?.EXPO_PUBLIC_API_URL
      ? String(process.env.EXPO_PUBLIC_API_URL).trim()
      : "";
  return fromEnv.replace(/\/+$/, "");
}

// Tu dong phat hien API URL theo bien moi truong (khong hardcode domain Render):
// 1. Uu tien EXPO_PUBLIC_API_URL neu duoc cau hinh
// 2. Tren Web local (localhost/127.0.0.1): http://localhost:5000
// 3. Tren Web production (neu chua set EXPO_PUBLIC_API_URL): dung same-origin
// 4. Tren Expo Go (cung Wi-Fi): dung IP LAN cua Metro
export function resolveDefaultApiUrl({
  platformOS = Platform.OS,
  hostname = typeof window !== "undefined" ? window.location?.hostname || "" : "",
  origin = typeof window !== "undefined" ? window.location?.origin || "" : "",
  scriptURL = NativeModules?.SourceCode?.scriptURL || "",
  envApiUrl = readConfiguredEnvApiUrl(),
} = {}) {
  const configured = String(envApiUrl || "").trim().replace(/\/+$/, "");
  if (configured) {
    return configured;
  }

  if (platformOS === "web") {
    if (!hostname || hostname === "localhost" || hostname === "127.0.0.1") {
      return "http://localhost:5000";
    }
    return String(origin || "").trim().replace(/\/+$/, "");
  }

  try {
    const match = String(scriptURL).match(/^https?:\/\/(\d{1,3}(?:\.\d{1,3}){3})(?::\d+)?/i);
    if (match && match[1]) {
      return `http://${match[1]}:5000`;
    }
  } catch (_e) {}

  return "";
}

export const DEFAULT_API_URL = resolveDefaultApiUrl();

export function normalizeApiUrl(rawUrl) {
  let cleaned = String(rawUrl || "").trim().replace(/\/+$/, "");
  if (!cleaned) return DEFAULT_API_URL;
  if (!/^https?:\/\//i.test(cleaned)) {
    cleaned = `http://${cleaned}`;
  }
  return cleaned;
}

export const STORAGE_KEYS = {
  TOKEN: "dacn1_token",
  USER: "dacn1_user",
  API_URL: "dacn1_api_url",
};

export async function getApiBaseUrl() {
  const saved = await AsyncStorage.getItem(STORAGE_KEYS.API_URL);
  return normalizeApiUrl(saved || DEFAULT_API_URL);
}

let _onUnauthorized = null;

export function setUnauthorizedHandler(fn) {
  _onUnauthorized = typeof fn === "function" ? fn : null;
}

export async function apiRequest(path, options = {}) {
  const baseUrl = await getApiBaseUrl();
  if (!baseUrl) {
    return {
      ok: false,
      status: 0,
      data: {
        success: false,
        message:
          "Chưa cấu hình địa chỉ máy chủ API. Vui lòng thiết lập EXPO_PUBLIC_API_URL hoặc nhập Server URL trong ứng dụng.",
      },
    };
  }
  const token = await AsyncStorage.getItem(STORAGE_KEYS.TOKEN);

  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };

  const isLoginPath = path === "/api/login" || path === "/api/auth/login";
  if (token && !isLoginPath) {
    headers.Authorization = `Bearer ${token}`;
  }

  const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
  const timeoutMs = options.timeoutMs || 12000;
  const timer = controller ? setTimeout(() => controller.abort(), timeoutMs) : null;

  let response;
  let data;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      ...options,
      headers,
      ...(controller ? { signal: controller.signal } : {}),
    });

    // H6: Giu timer AbortController cho den khi doc xong body (tranh treo khi header ve nhanh nhung body cham)
    try {
      data = await response.json();
    } catch (parseErr) {
      if (parseErr?.name === "AbortError") {
        throw parseErr;
      }
      data = {
        success: false,
        message: `Lỗi máy chủ (HTTP ${response.status})`,
      };
    }
  } catch (err) {
    const isTimeout = err?.name === "AbortError";
    return {
      ok: false,
      status: 0,
      data: {
        success: false,
        message: isTimeout
          ? `Kết nối máy chủ quá thời gian (${baseUrl}). Kiểm tra Wi-Fi & Firewall cổng 5000.`
          : `Không kết nối được máy chủ (${baseUrl}). Kiểm tra Wi-Fi / Server URL / Firewall cổng 5000.`,
      },
    };
  } finally {
    if (timer) clearTimeout(timer);
  }

  if (!response.ok && data.success === undefined) {
    data.success = false;
  }

  if (response.status === 401 && token && path !== "/api/login" && _onUnauthorized) {
    _onUnauthorized();
  }

  return { ok: response.ok, status: response.status, data };
}
