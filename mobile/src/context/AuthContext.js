import React, { createContext, useContext, useEffect, useState } from "react";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { apiRequest, DEFAULT_API_URL, normalizeApiUrl, setUnauthorizedHandler, STORAGE_KEYS } from "../config/api";
import {
  registerForPushNotificationsAsync,
  unregisterPushTokenAsync,
} from "../services/pushNotifications";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(null);
  const [pushToken, setPushToken] = useState(null);
  const [apiUrl, setApiUrl] = useState(DEFAULT_API_URL);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setUnauthorizedHandler(async () => {
      await AsyncStorage.multiRemove([STORAGE_KEYS.TOKEN, STORAGE_KEYS.USER]);
      setPushToken(null);
      setToken(null);
      setUser(null);
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  useEffect(() => {
    async function restoreSession() {
      try {
        const [savedToken, savedUser, savedUrl] = await Promise.all([
          AsyncStorage.getItem(STORAGE_KEYS.TOKEN),
          AsyncStorage.getItem(STORAGE_KEYS.USER),
          AsyncStorage.getItem(STORAGE_KEYS.API_URL),
        ]);
        if (savedUrl) setApiUrl(savedUrl);
        if (savedToken && savedUser) {
          const parsedUser = JSON.parse(savedUser);
          setToken(savedToken);
          setUser(parsedUser);

          // Xac thuc lai token voi server de phat hien phien het han / bi khoa
          const meRes = await apiRequest("/api/auth/me");
          if (meRes.status === 401) {
            await AsyncStorage.multiRemove([STORAGE_KEYS.TOKEN, STORAGE_KEYS.USER]);
            setToken(null);
            setUser(null);
          } else {
            if (meRes.ok && meRes.data?.user) {
              setUser(meRes.data.user);
              await AsyncStorage.setItem(STORAGE_KEYS.USER, JSON.stringify(meRes.data.user));
            }
            registerForPushNotificationsAsync().then((pt) => {
              if (pt) setPushToken(pt);
            });
          }
        }
      } catch (e) {
        console.warn("Restore session error:", e);
      } finally {
        setLoading(false);
      }
    }
    restoreSession();
  }, []);

  async function updateApiUrl(newUrl) {
    const cleaned = normalizeApiUrl(newUrl || DEFAULT_API_URL);
    if (cleaned !== apiUrl) {
      // M4: Xoa token/user cu khi chuyen sang server khac de tranh gui nham token giua cac he thong
      await AsyncStorage.multiRemove([STORAGE_KEYS.TOKEN, STORAGE_KEYS.USER]);
      setToken(null);
      setUser(null);
    }
    await AsyncStorage.setItem(STORAGE_KEYS.API_URL, cleaned);
    setApiUrl(cleaned);
  }

  async function login(ten_dang_nhap, mat_khau, customUrl) {
    if (customUrl) {
      await updateApiUrl(customUrl);
    }

    const res = await apiRequest("/api/login", {
      method: "POST",
      body: JSON.stringify({ ten_dang_nhap, mat_khau }),
    });

    if (!res.data?.success) {
      return {
        success: false,
        message: res.data?.message || "Đăng nhập thất bại.",
      };
    }

    await AsyncStorage.setItem(STORAGE_KEYS.TOKEN, res.data.token || "");
    await AsyncStorage.setItem(STORAGE_KEYS.USER, JSON.stringify(res.data.user || {}));
    setToken(res.data.token);
    setUser(res.data.user);

    // Tu dong dang ky nhan Expo Push Notifications khi dang nhap thanh cong
    registerForPushNotificationsAsync().then((pt) => {
      if (pt) setPushToken(pt);
    });

    return { success: true };
  }

  async function logout() {
    await unregisterPushTokenAsync(pushToken);
    await AsyncStorage.multiRemove([STORAGE_KEYS.TOKEN, STORAGE_KEYS.USER]);
    setPushToken(null);
    setToken(null);
    setUser(null);
  }

  function hasPermission(perm) {
    if (!user) return false;
    if (Array.isArray(user.permissions)) {
      return user.permissions.includes(perm);
    }
    // Fallback tuong thich nguoc cho phien cu chua co mang permissions
    if (user.vai_tro === "quan_ly") return true;
    return false;
  }

  return (
    <AuthContext.Provider
      value={{ user, token, pushToken, apiUrl, loading, login, logout, updateApiUrl, hasPermission }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
