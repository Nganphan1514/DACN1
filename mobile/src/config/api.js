import { NativeModules, Platform } from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";

const PRODUCTION_API_URL = "https://dacn1-backend.onrender.com";

// Tu dong phat hien API URL:
// - Tren Web Cloudflare (HTTPS): tu dong tro ve Render Backend HTTPS
// - Tren Web local (localhost): tro ve http://localhost:5000
// - Tren Expo Go (cung Wi-Fi): uu tien IP LAN cua Metro, fallback ve Render HTTPS
function detectDefaultApiUrl() {
  if (Platform.OS === "web") {
    const host = typeof window !== "undefined" ? window.location?.hostname : "";
    if (host && host !== "localhost" && host !== "127.0.0.1") {
      return PRODUCTION_API_URL;
    }
    return "http://localhost:5000";
  }
  try {
    const scriptURL = NativeModules?.SourceCode?.scriptURL || "";
    const match = String(scriptURL).match(/^https?:\/\/(\d{1,3}(?:\.\d{1,3}){3})(?::\d+)?/i);
    if (match && match[1]) {
      return `http://${match[1]}:5000`;
    }
  } catch (_e) {}
  return PRODUCTION_API_URL;
}

export const DEFAULT_API_URL = detectDefaultApiUrl();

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
  const token = await AsyncStorage.getItem(STORAGE_KEYS.TOKEN);

  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };

  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
  const timeoutMs = options.timeoutMs || 12000;
  const timer = controller ? setTimeout(() => controller.abort(), timeoutMs) : null;

  let response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      ...options,
      headers,
      ...(controller ? { signal: controller.signal } : {}),
    });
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

  const data = await response.json().catch(() => ({
    success: false,
    message: `Lỗi máy chủ (HTTP ${response.status})`,
  }));

  if (!response.ok && data.success === undefined) {
    data.success = false;
  }

  if (response.status === 401 && token && path !== "/api/login" && _onUnauthorized) {
    _onUnauthorized();
  }

  return { ok: response.ok, status: response.status, data };
}
