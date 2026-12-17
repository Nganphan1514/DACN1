import React, { useEffect, useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  View,
} from "react-native";
import { Text, TextInput } from "../theme/Typography";
import { Ionicons } from "@expo/vector-icons";
import { SafeAreaView } from "react-native-safe-area-context";
import { useAuth } from "../context/AuthContext";
import { normalizeApiUrl } from "../config/api";
import { COLORS, RADIUS, TABULAR_NUMS, TYPOGRAPHY } from "../theme/tokens";
import BottomSheet from "../components/BottomSheet";
import ToastBanner from "../components/ToastBanner";

export default function LoginScreen() {
  const { apiUrl, login, updateApiUrl } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPass, setShowPass] = useState(false);
  const [serverUrl, setServerUrl] = useState(apiUrl);
  const [serverSheet, setServerSheet] = useState(false);
  const [pingResult, setPingResult] = useState(null);
  const [pinging, setPinging] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [toast, setToast] = useState(null);

  useEffect(() => {
    setServerUrl(apiUrl);
  }, [apiUrl]);

  async function handlePing() {
    const cleaned = normalizeApiUrl(serverUrl);
    if (!cleaned) return;
    setServerUrl(cleaned);
    setPinging(true);
    setPingResult(null);
    const t0 = Date.now();
    const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), 8000) : null;
    try {
      const resp = await fetch(`${cleaned}/login`, {
        method: "GET",
        ...(controller ? { signal: controller.signal } : {}),
      });
      const ms = Date.now() - t0;
      setPingResult({ ok: resp.ok || resp.status < 500, text: `Kết nối thành công (${ms} ms)` });
    } catch (e) {
      setPingResult({
        ok: false,
        text: `Không kết nối được tới ${cleaned}. Kiểm tra cùng Wi-Fi & mở Firewall cổng 5000.`,
      });
    } finally {
      if (timer) clearTimeout(timer);
      setPinging(false);
    }
  }

  async function handleSaveServer() {
    await updateApiUrl(serverUrl);
    setServerSheet(false);
    setToast({ type: "success", message: `Đã lưu địa chỉ máy chủ: ${serverUrl.trim()}` });
  }

  async function handleLogin() {
    if (!username.trim() || !password.trim()) {
      setToast({ type: "warning", message: "Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu." });
      return;
    }
    setSubmitting(true);
    try {
      const res = await login(username.trim(), password, serverUrl);
      if (!res.success) {
        setToast({ type: "error", message: res.message || "Sai tài khoản hoặc mật khẩu." });
      }
    } catch (e) {
      setToast({
        type: "error",
        message: "Không thể kết nối tới máy chủ. Bấm biểu tượng bánh răng góc trên phải để kiểm tra Server URL.",
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <KeyboardAvoidingView
      style={styles.container}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
    >
      <ToastBanner toast={toast} onHide={() => setToast(null)} />

      <SafeAreaView style={styles.safeArea} edges={["bottom"]}>
        <ScrollView contentContainerStyle={styles.scrollContent} keyboardShouldPersistTaps="handled">
          <View style={styles.content}>
            <TouchableOpacity
              style={styles.gearBtn}
              onPress={() => setServerSheet(true)}
              accessibilityRole="button"
              accessibilityLabel="Cấu hình máy chủ"
            >
              <Ionicons name="settings-outline" size={20} color={COLORS.info} />
              <Text style={styles.gearText}>Máy chủ</Text>
            </TouchableOpacity>

            <View style={styles.brandWrap}>
              <View style={styles.shieldFrame}>
                <View style={styles.shield}>
                  <Ionicons name="shield-checkmark" size={36} color={COLORS.info} />
                </View>
              </View>
              <Text style={styles.title} accessibilityRole="header">Sleep Alert</Text>
              <Text style={styles.subtitle}>Hệ thống quản lý đội xe & giám sát an toàn</Text>
            </View>

            <View style={styles.card}>
              <Text style={styles.cardTitle} accessibilityRole="header">Đăng nhập</Text>
              <View style={styles.field}>
                <Text style={styles.label}>Tên đăng nhập</Text>
                <View style={styles.inputRow}>
                  <Ionicons name="person-outline" size={20} color={COLORS.textMuted} />
                  <TextInput
                    style={styles.input}
                    accessibilityLabel="Tên đăng nhập"
                    placeholder="Nhập tên đăng nhập"
                    placeholderTextColor={COLORS.textMuted}
                    autoCapitalize="none"
                    value={username}
                    onChangeText={setUsername}
                  />
                </View>
              </View>

              <View style={styles.field}>
                <Text style={styles.label}>Mật khẩu</Text>
                <View style={styles.inputRow}>
                  <Ionicons name="lock-closed-outline" size={20} color={COLORS.textMuted} />
                  <TextInput
                    style={styles.input}
                    accessibilityLabel="Mật khẩu"
                    placeholder="Nhập mật khẩu"
                    placeholderTextColor={COLORS.textMuted}
                    secureTextEntry={!showPass}
                    value={password}
                    onChangeText={setPassword}
                  />
                  <TouchableOpacity
                    onPress={() => setShowPass(!showPass)}
                    style={styles.passwordToggle}
                    accessibilityRole="button"
                    accessibilityLabel={showPass ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                  >
                    <Ionicons
                      name={showPass ? "eye-off-outline" : "eye-outline"}
                      size={20}
                      color={COLORS.textSecondary}
                    />
                  </TouchableOpacity>
                </View>
              </View>

              <TouchableOpacity
                style={[styles.loginBtn, submitting && styles.submittingBtn]}
                onPress={handleLogin}
                disabled={submitting}
                accessibilityRole="button"
                accessibilityLabel="Đăng nhập"
                accessibilityState={{ busy: submitting, disabled: submitting }}
              >
                {submitting ? (
                  <ActivityIndicator color={COLORS.textPrimary} />
                ) : (
                  <>
                    <Text style={styles.actionText}>Đăng nhập</Text>
                    <Ionicons name="arrow-forward" size={20} color={COLORS.textPrimary} />
                  </>
                )}
              </TouchableOpacity>
            </View>

            <View style={styles.serverSummary}>
              <Ionicons name="server-outline" size={18} color={COLORS.textMuted} />
              <View style={styles.serverDetails}>
                <Text style={styles.serverLabel}>Máy chủ hiện tại</Text>
                <Text style={styles.serverAddress}>{apiUrl}</Text>
              </View>
            </View>
          </View>
        </ScrollView>
      </SafeAreaView>

      <BottomSheet
        visible={serverSheet}
        title="Cấu hình Máy chủ (Backend API)"
        subtitle="Nhập địa chỉ IP LAN của máy tính đang chạy run_web.bat (cùng mạng Wi-Fi)."
        onClose={() => setServerSheet(false)}
      >
        <View style={styles.field}>
          <Text style={styles.label}>Địa chỉ máy chủ</Text>
          <View style={styles.inputRow}>
            <Ionicons name="server-outline" size={20} color={COLORS.textMuted} />
            <TextInput
              style={[styles.input, TABULAR_NUMS]}
              accessibilityLabel="Địa chỉ máy chủ"
              placeholder="http://192.168.1.13:5000"
              placeholderTextColor={COLORS.textMuted}
              autoCapitalize="none"
              value={serverUrl}
              onChangeText={setServerUrl}
            />
          </View>
        </View>

        {pingResult && (
          <View
            accessibilityLiveRegion="polite"
            style={[
              styles.pingBox,
              {
                backgroundColor: pingResult.ok ? COLORS.safeTint : COLORS.dangerTint,
                borderColor: pingResult.ok ? COLORS.safe : COLORS.danger,
              },
            ]}
          >
            <Ionicons
              name={pingResult.ok ? "checkmark-circle" : "close-circle"}
              size={18}
              color={pingResult.ok ? COLORS.safe : COLORS.danger}
            />
            <Text style={[styles.pingText, { color: pingResult.ok ? COLORS.safe : COLORS.danger }]}>
              {pingResult.text}
            </Text>
          </View>
        )}

        <View style={styles.sheetActions}>
          <TouchableOpacity
            style={styles.pingBtn}
            onPress={handlePing}
            disabled={pinging}
            accessibilityRole="button"
          >
            {pinging ? (
              <ActivityIndicator size="small" color={COLORS.info} />
            ) : (
              <Ionicons name="pulse-outline" size={20} color={COLORS.info} />
            )}
            <Text style={styles.sheetActionText}>{pinging ? "Đang kiểm tra..." : "Kiểm tra kết nối"}</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.saveBtn} onPress={handleSaveServer} accessibilityRole="button">
            <Text style={styles.sheetActionText}>Lưu cấu hình</Text>
          </TouchableOpacity>
        </View>
      </BottomSheet>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bgCanvas },
  safeArea: { flex: 1 },
  scrollContent: { flexGrow: 1, justifyContent: "center", paddingHorizontal: 16, paddingVertical: 16 },
  content: { alignSelf: "center", width: "100%", maxWidth: 440, gap: 20 },
  gearBtn: {
    alignSelf: "flex-end",
    flexDirection: "row",
    gap: 8,
    minHeight: 48,
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: RADIUS.pill,
    backgroundColor: COLORS.surfaceCard,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    justifyContent: "center",
    alignItems: "center",
  },
  gearText: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, fontWeight: "700" },
  brandWrap: { alignItems: "center", gap: 8, paddingHorizontal: 8, paddingBottom: 4 },
  shieldFrame: {
    padding: 6,
    borderRadius: RADIUS.sheet,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    backgroundColor: COLORS.surfaceCard,
    marginBottom: 4,
  },
  shield: {
    width: 64,
    height: 64,
    borderRadius: RADIUS.card,
    backgroundColor: COLORS.primaryTint,
    justifyContent: "center",
    alignItems: "center",
  },
  title: { color: COLORS.textPrimary, fontSize: 36, lineHeight: 44, fontWeight: "800", textAlign: "center" },
  subtitle: { color: COLORS.textSecondary, ...TYPOGRAPHY.body, textAlign: "center" },
  card: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    padding: 20,
    gap: 16,
    shadowColor: "#000",
    shadowOffset: { width: 0, height: 4 },
    shadowRadius: 6,
    shadowOpacity: 0.2,
    elevation: 2,
  },
  cardTitle: { color: COLORS.textPrimary, ...TYPOGRAPHY.sectionTitle },
  field: { gap: 8 },
  label: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, fontWeight: "700" },
  inputRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    backgroundColor: COLORS.surfaceElevated,
    borderRadius: RADIUS.input,
    borderWidth: 1,
    borderColor: COLORS.borderControl,
    paddingStart: 12,
    minHeight: 52,
  },
  input: {
    flex: 1,
    minWidth: 0,
    minHeight: 50,
    paddingStart: 2,
    paddingEnd: 10,
    paddingVertical: 12,
    color: COLORS.textPrimary,
    fontSize: 16,
    lineHeight: 24,
  },
  passwordToggle: {
    minWidth: 48,
    minHeight: 48,
    justifyContent: "center",
    alignItems: "center",
  },
  loginBtn: {
    marginTop: 4,
    minHeight: 54,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.primaryDark,
    flexDirection: "row",
    gap: 10,
    paddingHorizontal: 14,
    paddingVertical: 12,
    justifyContent: "center",
    alignItems: "center",
  },
  submittingBtn: { backgroundColor: COLORS.primaryPressed },
  actionText: {
    color: COLORS.textPrimary,
    fontSize: 16,
    lineHeight: 24,
    fontWeight: "700",
    flexShrink: 1,
    textAlign: "center",
  },
  serverSummary: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 10,
    paddingTop: 14,
    paddingHorizontal: 4,
    borderTopWidth: 1,
    borderTopColor: COLORS.borderSubtle,
  },
  serverDetails: { flex: 1, minWidth: 0 },
  serverLabel: { color: COLORS.textMuted, fontSize: 14, lineHeight: 20 },
  serverAddress: { ...TABULAR_NUMS, color: COLORS.textSecondary, fontSize: 14, lineHeight: 20 },
  pingBox: {
    marginTop: 12,
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    padding: 12,
    borderRadius: RADIUS.input,
    borderWidth: 1,
  },
  pingText: { ...TABULAR_NUMS, fontSize: 14, lineHeight: 20, fontWeight: "600", flex: 1 },
  sheetActions: { flexDirection: "row", flexWrap: "wrap", gap: 10, marginTop: 16 },
  pingBtn: {
    flex: 1,
    minWidth: 132,
    minHeight: 48,
    padding: 10,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.surfaceElevated,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    flexDirection: "row",
    gap: 6,
    justifyContent: "center",
    alignItems: "center",
  },
  saveBtn: {
    flex: 1,
    minWidth: 132,
    minHeight: 48,
    padding: 10,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.primaryDark,
    justifyContent: "center",
    alignItems: "center",
  },
  sheetActionText: {
    color: COLORS.textPrimary,
    fontSize: 14,
    lineHeight: 20,
    fontWeight: "700",
    flexShrink: 1,
    textAlign: "center",
  },
});
