import React, { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  FlatList,
  RefreshControl,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { apiRequest } from "../config/api";
import { useAuth } from "../context/AuthContext";
import SkeletonCard from "../components/SkeletonCard";
import { COLORS, RADIUS } from "../theme/tokens";

export default function ReportsScreen() {
  const { user, hasPermission } = useAuth();
  const [reports, setReports] = useState([]);
  const [refreshing, setRefreshing] = useState(false);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const isAdmin = user?.vai_tro !== "tai_xe";
  const canResolve = hasPermission("reports:resolve");
  const driverId = user?.tai_xe_id || user?.id;

  const loadReports = useCallback(async () => {
    setRefreshing(true);
    try {
      const endpoint = isAdmin
        ? "/api/admin/reports"
        : `/api/driver/reports/${driverId}`;
      const res = await apiRequest(endpoint);
      if (res.data?.success && Array.isArray(res.data.data)) {
        setReports(res.data.data);
      }
    } catch (e) {
      console.warn("Load reports error:", e);
    } finally {
      setRefreshing(false);
    }
  }, [isAdmin, driverId]);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  async function handleSubmit() {
    if (!title.trim() || !content.trim()) {
      Alert.alert("Thiếu thông tin", "Vui lòng nhập tiêu đề và nội dung sự cố.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await apiRequest("/api/driver/reports", {
        method: "POST",
        body: JSON.stringify({
          tai_xe_id: driverId,
          tieu_de: title.trim(),
          loai_su_co: "SU_CO_XE",
          noi_dung: content.trim(),
        }),
      });
      if (res.data?.success) {
        setTitle("");
        setContent("");
        Alert.alert("Thành công", "Đã gửi báo cáo sự cố tới quản lý.");
        loadReports();
      } else {
        Alert.alert("Lỗi", res.data?.message || "Gửi báo cáo thất bại.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function handleMarkDone(reportId) {
    const res = await apiRequest(`/api/admin/reports/${reportId}`, {
      method: "PUT",
      body: JSON.stringify({
        trang_thai: "DA_XU_LY",
        phan_hoi_quan_ly: "Đã xác nhận và xử lý từ ứng dụng di động.",
      }),
    });
    if (res.data?.success) {
      loadReports();
    }
  }

  return (
    <View style={styles.container}>
      <Text style={styles.header} accessibilityRole="header">Báo cáo sự cố</Text>
      <FlatList
        data={reports}
        keyExtractor={(item, idx) => String(item.id || idx)}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={loadReports} tintColor={COLORS.primary} />
        }
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={styles.list}
        ListHeaderComponent={
          <View style={styles.listHeader}>
            {!isAdmin && (
              <View style={styles.form}>
                <Text style={styles.cardTitle} accessibilityRole="header">Báo cáo mới</Text>
                <View style={styles.field}>
                  <Text style={styles.fieldLabel}>Tiêu đề sự cố</Text>
                  <TextInput
                    style={styles.input}
                    accessibilityLabel="Tiêu đề sự cố"
                    placeholder="Ví dụ: Hỏng lốp, kẹt xe…"
                    placeholderTextColor={COLORS.textMuted}
                    value={title}
                    onChangeText={setTitle}
                  />
                </View>
                <View style={styles.field}>
                  <Text style={styles.fieldLabel}>Nội dung sự cố</Text>
                  <TextInput
                    style={[styles.input, styles.messageInput]}
                    accessibilityLabel="Nội dung sự cố"
                    placeholder="Mô tả chi tiết tình huống…"
                    placeholderTextColor={COLORS.textMuted}
                    multiline
                    value={content}
                    onChangeText={setContent}
                  />
                </View>
                <TouchableOpacity
                  style={[styles.btn, submitting && styles.busyBtn]}
                  onPress={handleSubmit}
                  disabled={submitting}
                  accessibilityRole="button"
                  accessibilityState={{ busy: submitting, disabled: submitting }}
                >
                  {submitting ? (
                    <ActivityIndicator color={COLORS.textPrimary} />
                  ) : (
                    <Ionicons name="send-outline" size={18} color={COLORS.textPrimary} />
                  )}
                  <Text style={styles.btnText}>{submitting ? "Đang gửi…" : "Gửi báo cáo sự cố"}</Text>
                </TouchableOpacity>
              </View>
            )}
            <Text style={styles.cardTitle} accessibilityRole="header">Danh sách báo cáo</Text>
          </View>
        }
        ListEmptyComponent={
          refreshing ? (
            <View style={styles.listHeader}>
              <SkeletonCard height={104} />
              <SkeletonCard height={104} />
            </View>
          ) : (
            <View style={styles.empty}>
              <Ionicons name="document-text-outline" size={32} color={COLORS.textMuted} />
              <Text style={styles.emptyText}>Chưa có báo cáo sự cố nào.</Text>
            </View>
          )
        }
        renderItem={({ item }) => (
          <View style={styles.card}>
            <Text style={styles.cardTitle}>{item.tieu_de || "Không tiêu đề"}</Text>
            <Text style={styles.cardBody}>{item.noi_dung || ""}</Text>
            <View style={[styles.badge, item.trang_thai === "DA_XU_LY" && styles.doneBadge]}>
              <Ionicons
                name={item.trang_thai === "DA_XU_LY" ? "checkmark-circle-outline" : "time-outline"}
                size={16}
                color={item.trang_thai === "DA_XU_LY" ? COLORS.safe : COLORS.caution}
              />
              <Text style={[styles.status, item.trang_thai === "DA_XU_LY" && styles.doneStatus]}>
                {item.trang_thai === "DA_XU_LY"
                  ? "Đã xử lý"
                  : item.trang_thai === "DANG_XU_LY"
                  ? "Đang xử lý"
                  : !item.trang_thai || item.trang_thai === "CHO_XU_LY"
                  ? "Chờ xử lý"
                  : item.trang_thai}
              </Text>
            </View>
            {item.phan_hoi_quan_ly ? (
              <View style={styles.reply}>
                <Text style={styles.fieldLabel}>Phản hồi của quản lý</Text>
                <Text style={styles.cardBody}>{item.phan_hoi_quan_ly}</Text>
              </View>
            ) : null}
            {canResolve && item.trang_thai !== "DA_XU_LY" && (
              <TouchableOpacity
                style={[styles.btn, styles.doneBtn]}
                onPress={() => handleMarkDone(item.id)}
                accessibilityRole="button"
              >
                <Ionicons name="checkmark-outline" size={18} color={COLORS.textPrimary} />
                <Text style={styles.btnText}>Đánh dấu đã xử lý</Text>
              </TouchableOpacity>
            )}
          </View>
        )}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bgCanvas, paddingHorizontal: 16, paddingTop: 20 },
  header: { color: COLORS.textPrimary, fontSize: 28, lineHeight: 36, fontWeight: "800", marginBottom: 14 },
  listHeader: { gap: 12 },
  form: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    padding: 16,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    gap: 14,
  },
  field: { gap: 6 },
  fieldLabel: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, fontWeight: "700" },
  input: {
    minHeight: 50,
    backgroundColor: COLORS.surfaceElevated,
    color: COLORS.textPrimary,
    borderRadius: RADIUS.input,
    borderWidth: 1,
    borderColor: COLORS.borderControl,
    fontSize: 16,
    lineHeight: 24,
    padding: 12,
  },
  messageInput: { minHeight: 96, textAlignVertical: "top" },
  btn: {
    minHeight: 48,
    backgroundColor: COLORS.primaryDark,
    borderRadius: RADIUS.button,
    padding: 12,
    alignItems: "center",
    justifyContent: "center",
    flexDirection: "row",
    gap: 8,
  },
  btnText: { color: COLORS.textPrimary, fontWeight: "700", fontSize: 14, lineHeight: 20, flexShrink: 1, textAlign: "center" },
  busyBtn: { backgroundColor: COLORS.primaryPressed },
  list: { gap: 12, paddingBottom: 30 },
  empty: { alignItems: "center", gap: 10, padding: 24, borderRadius: RADIUS.card, backgroundColor: COLORS.surfaceCard, borderWidth: 1, borderColor: COLORS.borderSubtle },
  emptyText: { color: COLORS.textMuted, fontSize: 14, lineHeight: 20, textAlign: "center" },
  card: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    padding: 16,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    gap: 8,
  },
  cardTitle: { color: COLORS.textPrimary, fontWeight: "700", fontSize: 18, lineHeight: 26 },
  cardBody: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20 },
  badge: {
    alignSelf: "flex-start",
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    borderRadius: RADIUS.pill,
    paddingHorizontal: 10,
    paddingVertical: 4,
    backgroundColor: COLORS.cautionTint,
  },
  status: { color: COLORS.caution, fontSize: 12, lineHeight: 18, fontWeight: "700", flexShrink: 1 },
  doneBadge: { backgroundColor: COLORS.safeTint },
  doneStatus: { color: COLORS.safe },
  reply: { backgroundColor: COLORS.surfaceElevated, borderRadius: RADIUS.input, padding: 12, gap: 4 },
  doneBtn: { marginTop: 4, backgroundColor: COLORS.safeDark },
});
