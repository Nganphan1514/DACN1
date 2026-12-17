import React, { useState } from "react";
import {
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  View,
} from "react-native";
import { Text, TextInput } from "../theme/Typography";
import { Ionicons } from "@expo/vector-icons";
import { useAuth } from "../context/AuthContext";
import { COLORS, RADIUS, TABULAR_NUMS, TYPOGRAPHY } from "../theme/tokens";
import BottomSheet from "../components/BottomSheet";
import ToastBanner from "../components/ToastBanner";

export default function ProfileScreen() {
  const { user, apiUrl, logout, updateApiUrl } = useAuth();
  const [serverSheet, setServerSheet] = useState(false);
  const [logoutSheet, setLogoutSheet] = useState(false);
  const [newUrl, setNewUrl] = useState(apiUrl);
  const [toast, setToast] = useState(null);

  const initials = (user?.ten_dang_nhap || "U").slice(0, 2).toUpperCase();

  async function handleSaveServer() {
    await updateApiUrl(newUrl);
    setServerSheet(false);
    setToast({ type: "success", message: "Đã cập nhật địa chỉ máy chủ." });
  }

  return (
    <View style={styles.root}>
      <ToastBanner toast={toast} onHide={() => setToast(null)} />
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.header} accessibilityRole="header">Cá nhân & Cài đặt</Text>

        <View style={styles.heroCard}>
          <View style={styles.identity}>
            <View
              style={styles.avatar}
              accessibilityElementsHidden
              importantForAccessibility="no-hide-descendants"
            >
              <Text style={styles.avatarText}>{initials}</Text>
            </View>
            <View style={styles.itemText}>
              <Text style={styles.username}>{user?.ten_dang_nhap || "Người dùng"}</Text>
              <Text style={styles.roleText}>{user?.vai_tro_label || user?.vai_tro}</Text>
            </View>
          </View>
          <View style={styles.scope}>
            <Ionicons name="business-outline" size={18} color={COLORS.textMuted} />
            <Text style={styles.scopeText}>
              Công ty #{user?.cong_ty_id || 1}
              {user?.chi_nhanh_id ? ` • Chi nhánh #${user.chi_nhanh_id}` : ""}
              {user?.doi_xe_id ? ` • Đội xe #${user.doi_xe_id}` : ""}
            </Text>
          </View>
        </View>

        <View style={styles.settings}>
          <Text style={styles.sectionTitle} accessibilityRole="header">Tài khoản & ứng dụng</Text>
          <View style={styles.menuCard}>
            <TouchableOpacity
              style={styles.menuItem}
              accessibilityRole="button"
              onPress={() => {
                setNewUrl(apiUrl);
                setServerSheet(true);
              }}
            >
              <View style={[styles.menuIcon, styles.serverIcon]}>
                <Ionicons name="server-outline" size={20} color={COLORS.info} />
              </View>
              <View style={styles.itemText}>
                <Text style={styles.menuTitle}>Máy chủ kết nối</Text>
                <Text style={[styles.menuSub, TABULAR_NUMS]}>{apiUrl}</Text>
              </View>
              <Ionicons name="chevron-forward" size={18} color={COLORS.textMuted} />
            </TouchableOpacity>

            <View style={styles.divider} />

            <View style={styles.menuItem}>
              <View style={styles.menuIcon}>
                <Ionicons name="shield-checkmark-outline" size={20} color={COLORS.textSecondary} />
              </View>
              <View style={styles.itemText}>
                <Text style={styles.menuTitle}>Quyền hạn phiên hiện tại</Text>
                <Text style={[styles.menuSub, TABULAR_NUMS]}>
                  {Array.isArray(user?.permissions)
                    ? `${user.permissions.length} quyền được cấp từ máy chủ`
                    : "Đồng bộ theo vai trò"}
                </Text>
              </View>
            </View>

            <View style={styles.divider} />

            <View style={styles.menuItem}>
              <View style={styles.menuIcon}>
                <Ionicons name="information-circle-outline" size={20} color={COLORS.textSecondary} />
              </View>
              <View style={styles.itemText}>
                <Text style={styles.menuTitle}>Phiên bản ứng dụng</Text>
                <Text style={[styles.menuSub, TABULAR_NUMS]}>DACN1 Safety AI — V4.0 Automotive HMI</Text>
              </View>
            </View>
          </View>
        </View>

        <TouchableOpacity style={styles.logoutBtn} onPress={() => setLogoutSheet(true)} accessibilityRole="button">
          <Ionicons name="log-out-outline" size={20} color={COLORS.danger} />
          <Text style={styles.logoutText}>Đăng xuất tài khoản</Text>
        </TouchableOpacity>
      </ScrollView>

      <BottomSheet
        visible={serverSheet}
        title="Đổi địa chỉ Máy chủ"
        subtitle="Nhập IP LAN của máy tính đang chạy Backend API."
        onClose={() => setServerSheet(false)}
      >
        <Text style={styles.label}>Địa chỉ máy chủ</Text>
        <View style={styles.inputRow}>
          <Ionicons name="server-outline" size={20} color={COLORS.textMuted} />
          <TextInput
            style={styles.input}
            accessibilityLabel="Địa chỉ máy chủ"
            value={newUrl}
            onChangeText={setNewUrl}
            autoCapitalize="none"
            placeholder="http://192.168.1.13:5000"
            placeholderTextColor={COLORS.textMuted}
          />
        </View>
        <TouchableOpacity
          style={[styles.actionBtn, styles.saveBtn]}
          onPress={handleSaveServer}
          accessibilityRole="button"
        >
          <Text style={styles.actionText}>Lưu địa chỉ mới</Text>
        </TouchableOpacity>
      </BottomSheet>

      <BottomSheet
        visible={logoutSheet}
        title="Xác nhận đăng xuất?"
        subtitle="Bạn sẽ cần đăng nhập lại để tiếp tục nhận thông báo và thao tác chuyến đi."
        onClose={() => setLogoutSheet(false)}
      >
        <View style={styles.sheetActions}>
          <TouchableOpacity
            style={[styles.actionBtn, styles.cancelBtn]}
            onPress={() => setLogoutSheet(false)}
            accessibilityRole="button"
          >
            <Text style={styles.actionText}>Ở lại</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={[styles.actionBtn, styles.confirmBtn]}
            onPress={() => {
              setLogoutSheet(false);
              logout();
            }}
            accessibilityRole="button"
          >
            <Ionicons name="log-out-outline" size={20} color={COLORS.textPrimary} />
            <Text style={styles.actionText}>Đăng xuất</Text>
          </TouchableOpacity>
        </View>
      </BottomSheet>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: COLORS.bgCanvas },
  content: {
    alignSelf: "center",
    width: "100%",
    maxWidth: 640,
    paddingHorizontal: 16,
    paddingTop: 20,
    paddingBottom: 28,
    gap: 20,
  },
  header: { color: COLORS.textPrimary, ...TYPOGRAPHY.pageTitle },
  heroCard: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    padding: 16,
    gap: 16,
  },
  identity: { flexDirection: "row", alignItems: "center", gap: 14 },
  avatar: {
    minWidth: 60,
    minHeight: 60,
    padding: 8,
    borderRadius: RADIUS.card,
    backgroundColor: COLORS.primaryTint,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    justifyContent: "center",
    alignItems: "center",
  },
  avatarText: { color: COLORS.info, fontSize: 22, lineHeight: 30, fontWeight: "800" },
  username: { color: COLORS.textPrimary, fontSize: 22, lineHeight: 30, fontWeight: "800" },
  roleText: { color: COLORS.info, fontSize: 14, lineHeight: 20, fontWeight: "700", marginTop: 2 },
  scope: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 10,
    backgroundColor: COLORS.surfaceElevated,
    borderRadius: RADIUS.input,
    padding: 12,
  },
  scopeText: { ...TABULAR_NUMS, flex: 1, color: COLORS.textSecondary, fontSize: 14, lineHeight: 20 },
  settings: { gap: 10 },
  sectionTitle: { color: COLORS.textPrimary, fontSize: 18, lineHeight: 26, fontWeight: "700" },
  menuCard: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    overflow: "hidden",
  },
  menuItem: { flexDirection: "row", alignItems: "center", gap: 12, padding: 14, minHeight: 48 },
  menuIcon: {
    width: 40,
    height: 40,
    backgroundColor: COLORS.surfaceElevated,
    borderRadius: RADIUS.input,
    justifyContent: "center",
    alignItems: "center",
  },
  serverIcon: { backgroundColor: COLORS.primaryTint },
  itemText: { flex: 1, minWidth: 0 },
  menuTitle: { color: COLORS.textPrimary, fontSize: 16, lineHeight: 24, fontWeight: "700" },
  menuSub: { color: COLORS.textMuted, fontSize: 14, lineHeight: 20, marginTop: 2 },
  divider: { height: 1, marginStart: 66, marginEnd: 14, backgroundColor: COLORS.borderSubtle },
  logoutBtn: {
    minHeight: 52,
    padding: 12,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.dangerTint,
    borderWidth: 1,
    borderColor: COLORS.danger,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
  },
  logoutText: {
    color: COLORS.danger,
    fontSize: 16,
    lineHeight: 24,
    fontWeight: "700",
    flexShrink: 1,
    textAlign: "center",
  },
  label: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, fontWeight: "700", marginBottom: 8 },
  inputRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    backgroundColor: COLORS.surfaceElevated,
    borderRadius: RADIUS.input,
    borderWidth: 1,
    borderColor: COLORS.borderControl,
    paddingStart: 12,
  },
  input: {
    ...TABULAR_NUMS,
    flex: 1,
    minWidth: 0,
    minHeight: 50,
    color: COLORS.textPrimary,
    fontSize: 16,
    lineHeight: 24,
    paddingVertical: 12,
    paddingEnd: 12,
  },
  sheetActions: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  actionBtn: {
    minHeight: 48,
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: RADIUS.button,
    flexDirection: "row",
    gap: 8,
    justifyContent: "center",
    alignItems: "center",
  },
  saveBtn: { marginTop: 16, backgroundColor: COLORS.primaryDark },
  cancelBtn: {
    flex: 1,
    minWidth: 116,
    backgroundColor: COLORS.surfaceElevated,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
  },
  confirmBtn: { flex: 1, minWidth: 116, backgroundColor: COLORS.dangerDark },
  actionText: {
    color: COLORS.textPrimary,
    fontSize: 14,
    lineHeight: 20,
    fontWeight: "700",
    flexShrink: 1,
    textAlign: "center",
  },
});
