import React, { useCallback, useEffect, useState } from "react";
import {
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
import { COLORS, RADIUS, TABULAR_NUMS } from "../theme/tokens";
import BottomSheet from "../components/BottomSheet";
import ToastBanner from "../components/ToastBanner";
import SkeletonCard from "../components/SkeletonCard";

const STATUS_BADGES = new Map([
  ["CHO_XAC_NHAN", ["Chờ xác nhận", "time-outline", COLORS.caution, COLORS.cautionTint]],
  ["SAP_CHAY", ["Sắp chạy", "time-outline", COLORS.caution, COLORS.cautionTint]],
  ["DA_XAC_NHAN", ["Đã xác nhận", "checkmark-circle-outline", COLORS.info, COLORS.primaryTint]],
  ["DANG_THUC_HIEN", ["Đang thực hiện", "navigate-outline", COLORS.safe, COLORS.safeTint]],
  ["DANG_CHAY", ["Đang chạy", "navigate-outline", COLORS.safe, COLORS.safeTint]],
  ["HOAN_THANH", ["Hoàn thành", "checkmark-circle-outline", COLORS.safe, COLORS.safeTint]],
  ["TAM_NGUNG", ["Tạm ngừng", "pause-circle-outline", COLORS.textSecondary, COLORS.surfaceElevated]],
  ["BI_TU_CHOI", ["Bị từ chối", "close-circle-outline", COLORS.caution, COLORS.cautionTint]],
  ["KET_THUC_NGOAI_LE", ["Kết thúc ngoại lệ", "alert-circle-outline", COLORS.caution, COLORS.cautionTint]],
  ["DA_HUY", ["Đã hủy", "close-circle-outline", COLORS.danger, COLORS.dangerTint]],
  ["CHO_XU_LY", ["Chờ xử lý", "time-outline", COLORS.caution, COLORS.cautionTint]],
  ["DANG_XU_LY", ["Đang xử lý", "hourglass-outline", COLORS.info, COLORS.primaryTint]],
  ["DA_XU_LY", ["Đã xử lý", "checkmark-circle-outline", COLORS.safe, COLORS.safeTint]],
]);

export default function AdminOpsScreen() {
  const { hasPermission } = useAuth();
  const canResolve = hasPermission("reports:resolve");

  const [tab, setTab] = useState("schedules"); // 'schedules' | 'reports'
  const [schedules, setSchedules] = useState([]);
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [toast, setToast] = useState(null);

  const [resolveSheet, setResolveSheet] = useState(false);
  const [selectedReport, setSelectedReport] = useState(null);
  const [replyText, setReplyText] = useState("");

  const loadAll = useCallback(async () => {
    setRefreshing(true);
    try {
      const [sRes, rRes] = await Promise.all([
        apiRequest("/api/admin/schedules"),
        apiRequest("/api/admin/reports"),
      ]);
      if (sRes.data?.success && Array.isArray(sRes.data.data)) setSchedules(sRes.data.data);
      if (rRes.data?.success && Array.isArray(rRes.data.data)) setReports(rRes.data.data);
    } catch (e) {
      console.warn("Load admin ops error:", e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  function openResolve(rep) {
    setSelectedReport(rep);
    setReplyText("Đã xác nhận và xử lý sự cố.");
    setResolveSheet(true);
  }

  async function submitResolve() {
    if (!selectedReport) return;
    const res = await apiRequest(`/api/admin/reports/${selectedReport.id}`, {
      method: "PUT",
      body: JSON.stringify({
        trang_thai: "DA_XU_LY",
        phan_hoi_quan_ly: replyText.trim() || "Đã xử lý.",
      }),
    });
    setResolveSheet(false);
    setToast({
      type: res.data?.success ? "success" : "error",
      message: res.data?.message || (res.data?.success ? "Đã xử lý sự cố." : "Thất bại."),
    });
    if (res.data?.success) loadAll();
  }

  const activeList = tab === "schedules" ? schedules : reports;

  return (
    <View style={styles.container}>
      <ToastBanner toast={toast} onHide={() => setToast(null)} />

      <Text style={styles.header} accessibilityRole="header">Lịch chạy & Sự cố</Text>
      <View style={styles.segmented}>
        <TouchableOpacity
          style={[styles.segBtn, tab === "schedules" && styles.segBtnActive]}
          onPress={() => setTab("schedules")}
          accessibilityRole="tab"
          accessibilityState={{ selected: tab === "schedules" }}
        >
          <Ionicons name="calendar-outline" size={18} color={tab === "schedules" ? COLORS.textPrimary : COLORS.textMuted} />
          <Text style={[styles.segText, tab === "schedules" && styles.segTextActive]}>
            Lịch đội xe{" "}<Text style={styles.segCount}>({schedules.length})</Text>
          </Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.segBtn, tab === "reports" && styles.segBtnActive]}
          onPress={() => setTab("reports")}
          accessibilityRole="tab"
          accessibilityState={{ selected: tab === "reports" }}
        >
          <Ionicons name="alert-circle-outline" size={18} color={tab === "reports" ? COLORS.textPrimary : COLORS.textMuted} />
          <Text style={[styles.segText, tab === "reports" && styles.segTextActive]}>
            Sự cố{" "}<Text style={styles.segCount}>({reports.length})</Text>
          </Text>
        </TouchableOpacity>
      </View>

      {loading ? (
        <View style={styles.list}>
          <SkeletonCard height={132} />
          <SkeletonCard height={132} />
        </View>
      ) : (
        <FlatList
          data={activeList}
          keyExtractor={(item, idx) => `${tab}-${item.id || idx}`}
          refreshControl={
            <RefreshControl refreshing={refreshing} onRefresh={loadAll} tintColor={COLORS.primary} />
          }
          contentContainerStyle={styles.list}
          ListEmptyComponent={
            <View style={styles.emptyWrap}>
              <Ionicons name={tab === "schedules" ? "calendar-outline" : "document-text-outline"} size={32} color={COLORS.textMuted} />
              <Text style={styles.emptyText}>
                {tab === "schedules" ? "Chưa có lịch chạy nào." : "Không có báo cáo sự cố nào."}
              </Text>
            </View>
          }
          renderItem={({ item }) =>
            tab === "schedules" ? (
              <View style={styles.card}>
                <View style={styles.rowBetween}>
                  <Text style={styles.cardTitle}>{item.tuyen_duong || "Chưa rõ tuyến"}</Text>
                  <StatusBadge status={item.trang_thai} />
                </View>
                <View style={styles.details}>
                  <View style={styles.metaRow}>
                    <Ionicons name="bus-outline" size={18} color={COLORS.textMuted} />
                    <Text style={styles.meta}>Xe: {item.bien_so || "N/A"}</Text>
                  </View>
                  <View style={styles.metaRow}>
                    <Ionicons name="person-outline" size={18} color={COLORS.textMuted} />
                    <Text style={styles.meta}>Tài xế: {item.ho_ten || "N/A"}</Text>
                  </View>
                  <View style={styles.metaRow}>
                    <Ionicons name="time-outline" size={18} color={COLORS.textMuted} />
                    <Text style={styles.meta}>Bắt đầu: {item.gio_bat_dau || "N/A"}</Text>
                  </View>
                </View>
              </View>
            ) : (
              <View style={styles.card}>
                <View style={styles.rowBetween}>
                  <Text style={styles.cardTitle}>{item.tieu_de || "Sự cố"}</Text>
                  <StatusBadge status={item.trang_thai || "CHO_XU_LY"} />
                </View>
                <Text style={styles.meta}>{item.noi_dung || ""}</Text>
                {item.phan_hoi_quan_ly ? (
                  <View style={styles.details}>
                    <View style={styles.metaRow}>
                      <Ionicons name="chatbox-ellipses-outline" size={18} color={COLORS.info} />
                      <Text style={styles.fieldLabel}>Phản hồi của quản lý</Text>
                    </View>
                    <Text style={styles.meta}>{item.phan_hoi_quan_ly}</Text>
                  </View>
                ) : null}
                {canResolve && item.trang_thai !== "DA_XU_LY" && (
                  <TouchableOpacity style={styles.resolveBtn} onPress={() => openResolve(item)} accessibilityRole="button">
                    <Ionicons name="chatbox-ellipses-outline" size={18} color={COLORS.textPrimary} />
                    <Text style={styles.resolveBtnText}>Xử lý và phản hồi</Text>
                  </TouchableOpacity>
                )}
              </View>
            )
          }
        />
      )}

      <BottomSheet
        visible={resolveSheet}
        title={`Xử lý sự cố #${selectedReport?.id || ""}`}
        subtitle="Nhập phản hồi gửi tới tài xế trước khi đóng phiếu sự cố."
        onClose={() => setResolveSheet(false)}
      >
        <Text style={styles.replyLabel}>Phản hồi gửi tài xế</Text>
        <TextInput
          style={styles.input}
          accessibilityLabel="Phản hồi gửi tài xế"
          multiline
          placeholder="Nhập phản hồi xử lý..."
          placeholderTextColor={COLORS.textMuted}
          value={replyText}
          onChangeText={setReplyText}
        />
        <TouchableOpacity style={[styles.resolveBtn, styles.submitBtn]} onPress={submitResolve} accessibilityRole="button">
          <Ionicons name="checkmark-circle-outline" size={20} color={COLORS.textPrimary} />
          <Text style={styles.resolveBtnText}>Xác nhận đã xử lý</Text>
        </TouchableOpacity>
      </BottomSheet>
    </View>
  );
}

function StatusBadge({ status }) {
  const [label, icon, color, backgroundColor] = STATUS_BADGES.get(String(status || "").trim().toUpperCase()) ||
    [status || "Chưa xác định", "information-circle-outline", COLORS.textSecondary, COLORS.surfaceElevated];
  return (
    <View style={[styles.badge, { backgroundColor }]}>
      <Ionicons name={icon} size={16} color={color} />
      <Text style={[styles.badgeText, { color }]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bgCanvas, paddingHorizontal: 16, paddingTop: 20 },
  header: { color: COLORS.textPrimary, fontSize: 28, lineHeight: 36, fontWeight: "800", marginBottom: 14 },
  segmented: {
    flexDirection: "row",
    gap: 4,
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.button,
    padding: 4,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    marginBottom: 14,
  },
  segBtn: {
    flex: 1,
    minWidth: 0,
    minHeight: 48,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    padding: 6,
    borderRadius: RADIUS.small,
  },
  segBtnActive: { backgroundColor: COLORS.primaryDark },
  segText: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, fontWeight: "700", flexShrink: 1, textAlign: "center" },
  segTextActive: { color: COLORS.textPrimary },
  segCount: { ...TABULAR_NUMS, fontWeight: "800" },
  list: { gap: 12, paddingBottom: 30 },
  card: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    padding: 16,
    gap: 10,
  },
  rowBetween: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8 },
  cardTitle: { color: COLORS.textPrimary, fontSize: 18, lineHeight: 26, fontWeight: "700", flexShrink: 1 },
  badge: {
    maxWidth: "100%",
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    borderRadius: RADIUS.pill,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  badgeText: { fontSize: 12, lineHeight: 18, fontWeight: "800", flexShrink: 1 },
  details: { backgroundColor: COLORS.surfaceElevated, borderRadius: RADIUS.input, padding: 10, gap: 6 },
  metaRow: { flexDirection: "row", alignItems: "flex-start", gap: 8 },
  meta: { ...TABULAR_NUMS, color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, flexShrink: 1 },
  fieldLabel: { color: COLORS.textPrimary, fontSize: 14, lineHeight: 20, fontWeight: "700", flexShrink: 1 },
  replyLabel: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, fontWeight: "700", marginBottom: 8 },
  resolveBtn: {
    minHeight: 48,
    padding: 10,
    flexDirection: "row",
    gap: 8,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.primaryDark,
    justifyContent: "center",
    alignItems: "center",
  },
  resolveBtnText: { color: COLORS.textPrimary, fontSize: 14, lineHeight: 20, fontWeight: "700", flexShrink: 1, textAlign: "center" },
  emptyWrap: {
    alignItems: "center",
    gap: 10,
    padding: 24,
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
  },
  emptyText: { color: COLORS.textMuted, fontSize: 14, lineHeight: 20, textAlign: "center" },
  input: {
    backgroundColor: COLORS.surfaceElevated,
    color: COLORS.textPrimary,
    fontSize: 16,
    lineHeight: 24,
    borderRadius: RADIUS.input,
    borderWidth: 1,
    borderColor: COLORS.borderControl,
    padding: 12,
    minHeight: 104,
    textAlignVertical: "top",
  },
  submitBtn: { marginTop: 14, backgroundColor: COLORS.safeDark },
});
