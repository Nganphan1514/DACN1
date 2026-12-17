import React, { useCallback, useEffect, useState } from "react";
import {
  FlatList,
  RefreshControl,
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  View,
} from "react-native";
import { Text, TextInput } from "../theme/Typography";
import { Ionicons } from "@expo/vector-icons";
import { apiRequest } from "../config/api";
import { useAuth } from "../context/AuthContext";
import { COLORS, RADIUS, TABULAR_NUMS, TYPOGRAPHY } from "../theme/tokens";
import BottomSheet from "../components/BottomSheet";
import SlideToConfirm from "../components/SlideToConfirm";
import SkeletonCard from "../components/SkeletonCard";
import ToastBanner from "../components/ToastBanner";
import {
  initChecklistItemsFromTemplate,
  validateChecklistBeforeSubmit,
} from "../utils/scheduleChecklistRules";

const QUICK_REASONS = [
  "Kẹt lịch cá nhân đột xuất",
  "Sức khỏe chưa đảm bảo an toàn",
  "Phương tiện có dấu hiệu bất thường",
];
const FILTER_TOUCH_HEIGHT = 48;

export default function SchedulesScreen() {
  const { user } = useAuth();
  const [items, setItems] = useState([]);
  const [activeTrip, setActiveTrip] = useState(null);
  const [filter, setFilter] = useState("ALL"); // ALL | ACTION | RUNNING | DONE
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [toast, setToast] = useState(null);

  // Sheet Tu choi / Doi lich
  const [reasonSheet, setReasonSheet] = useState(false);
  const [sheetMode, setSheetMode] = useState("reject");
  const [selectedSchedule, setSelectedSchedule] = useState(null);
  const [reasonText, setReasonText] = useState("");
  const [changeType, setChangeType] = useState("DOI_THOI_GIAN");

  // Sheet Checklist 6 hang muc (FIX-03)
  const [checklistSheet, setChecklistSheet] = useState(false);
  const [checklistItems, setChecklistItems] = useState([]);
  const [checklistNote, setChecklistNote] = useState("");
  const [checklistMap, setChecklistMap] = useState({}); // lich_id -> 'DAT' | 'KHONG_DAT'

  const isDriver = user?.vai_tro === "tai_xe";
  const driverId = user?.tai_xe_id || user?.id;

  const loadSchedules = useCallback(async () => {
    setRefreshing(true);
    try {
      const endpoint = isDriver ? `/api/driver/schedules/${driverId}` : "/api/admin/schedules";
      const res = await apiRequest(endpoint);
      const list = res.data?.success && Array.isArray(res.data.data) ? res.data.data : [];
      if (res.data?.success && Array.isArray(res.data.data)) {
        setItems(list);
      }
      if (isDriver) {
        const tripRes = await apiRequest("/api/driver/trips");
        if (tripRes.data?.success && Array.isArray(tripRes.data.data)) {
          setActiveTrip(tripRes.data.data.find((t) => t.trang_thai === "DANG_CHAY") || null);
        }
        // Tai trang thai checklist da luu tu server cho cac lich sap chay / da xac nhan
        const readyIds = list
          .filter((it) => ["DA_XAC_NHAN", "SAP_CHAY", "CHO_XAC_NHAN"].includes(String(it.trang_thai || "").toUpperCase()))
          .slice(0, 10)
          .map((it) => it.id);
        if (readyIds.length > 0) {
          const chkResults = await Promise.all(
            readyIds.map((id) => apiRequest(`/api/driver/schedules/${id}/checklist-status`))
          );
          const nextMap = {};
          readyIds.forEach((id, idx) => {
            const st = chkResults[idx]?.data?.data?.checklist_status;
            if (st && st !== "CHUA_LAM") nextMap[id] = st;
          });
          setChecklistMap((prev) => ({ ...prev, ...nextMap }));
        }
      }
    } catch (e) {
      console.warn("Load schedules error:", e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [isDriver, driverId]);

  useEffect(() => {
    loadSchedules();
  }, [loadSchedules]);

  async function handleConfirm(lichId) {
    const res = await apiRequest(`/api/driver/schedules/${lichId}/confirm`, { method: "POST" });
    setToast({
      type: res.data?.success ? "success" : "error",
      message: res.data?.message || "Đã xử lý xác nhận lịch.",
    });
    if (res.data?.success) loadSchedules();
  }

  async function handleStartTrip(lichId) {
    const res = await apiRequest("/api/driver/trips/start", {
      method: "POST",
      body: JSON.stringify({ lich_chay_id: lichId }),
    });
    setToast({
      type: res.data?.success ? "success" : "error",
      message: res.data?.message || (res.data?.success ? "Đã bắt đầu chuyến đi." : "Không thể bắt đầu."),
    });
    if (res.data?.success) loadSchedules();
  }

  async function handleCompleteTrip(chuyenId) {
    const res = await apiRequest(`/api/driver/trips/${chuyenId}/complete`, {
      method: "POST",
      body: JSON.stringify({}),
    });
    setToast({
      type: res.data?.success ? "success" : "error",
      message: res.data?.message || "Đã kết thúc chuyến đi.",
    });
    if (res.data?.success) loadSchedules();
  }

  async function openChecklist(schedule) {
    setSelectedSchedule(schedule);
    setChecklistNote("");
    const tplRes = await apiRequest("/api/driver/checklist/template");
    // P1-01: De trong ban dau (ket_qua: null) de tai xe chu dong danh gia tung muc
    const list = initChecklistItemsFromTemplate(tplRes.data?.data || []);
    setChecklistItems(list);
    setChecklistSheet(true);
  }

  function setItemResult(ma, ketQua) {
    setChecklistItems((prev) =>
      prev.map((it) => (it.ma_hang_muc === ma ? { ...it, ket_qua: ketQua } : it))
    );
  }

  async function submitChecklist() {
    if (!selectedSchedule) return;
    const check = validateChecklistBeforeSubmit(checklistItems, checklistNote);
    if (!check.ok) {
      setToast({ type: "warning", message: check.message });
      return;
    }
    const hasFailed = check.hasFailed;
    const res = await apiRequest(`/api/driver/schedules/${selectedSchedule.id}/checklist`, {
      method: "POST",
      body: JSON.stringify({
        items: checklistItems.map((it) => ({ ma_hang_muc: it.ma_hang_muc, ket_qua: it.ket_qua })),
        ghi_chu: checklistNote.trim(),
      }),
    });
    setChecklistSheet(false);
    if (res.data?.success) {
      const kq = res.data?.data?.ket_qua_tong || (hasFailed ? "KHONG_DAT" : "DAT");
      setChecklistMap((prev) => ({ ...prev, [selectedSchedule.id]: kq }));
      setToast({
        type: kq === "DAT" ? "success" : "warning",
        message: res.data?.message || "Đã lưu Checklist.",
      });
      loadSchedules();
    } else {
      setToast({ type: "error", message: res.data?.message || "Lưu Checklist thất bại." });
    }
  }

  function openReasonSheet(mode, schedule) {
    setSheetMode(mode);
    setSelectedSchedule(schedule);
    setReasonText("");
    setChangeType("DOI_THOI_GIAN");
    setReasonSheet(true);
  }

  async function submitReasonSheet() {
    if (!reasonText.trim()) {
      setToast({ type: "warning", message: "Vui lòng chọn hoặc nhập lý do chi tiết." });
      return;
    }
    if (!selectedSchedule) return;
    const res =
      sheetMode === "reject"
        ? await apiRequest(`/api/driver/schedules/${selectedSchedule.id}/reject`, {
            method: "POST",
            body: JSON.stringify({ ly_do: reasonText.trim() }),
          })
        : await apiRequest(`/api/driver/schedules/${selectedSchedule.id}/change-requests`, {
            method: "POST",
            body: JSON.stringify({
              loai_yeu_cau: changeType,
              du_lieu_de_xuat: {},
              ly_do: reasonText.trim(),
            }),
          });
    setReasonSheet(false);
    setToast({
      type: res.data?.success ? "success" : "error",
      message: res.data?.message || "Đã gửi yêu cầu.",
    });
    if (res.data?.success) loadSchedules();
  }

  const filtered = items.filter((it) => {
    const st = String(it.trang_thai || "").toUpperCase();
    if (filter === "ACTION") return ["CHO_XAC_NHAN", "DA_XAC_NHAN", "SAP_CHAY"].includes(st);
    if (filter === "RUNNING") return ["DANG_THUC_HIEN", "DANG_CHAY"].includes(st);
    if (filter === "DONE") return ["HOAN_THANH", "DA_HUY", "BI_TU_CHOI", "KET_THUC_NGOAI_LE"].includes(st);
    return true;
  });

  const activeTripCard = isDriver && activeTrip && (
    <View style={styles.activeBanner}>
      <View style={styles.activeHeading}>
        <Ionicons name="navigate-outline" size={18} color={COLORS.safe} />
        <Text style={styles.activeTag}>Chuyến đang chạy · #{activeTrip.id}</Text>
      </View>
      <Text style={styles.activeRoute}>{activeTrip.tuyen_duong || ""}</Text>
      <Text style={styles.activePlate}>{activeTrip.bien_so || ""}</Text>
      <SlideToConfirm
        label="Trượt để Kết thúc chuyến an toàn"
        color={COLORS.danger}
        icon="flag"
        onConfirm={() => handleCompleteTrip(activeTrip.id)}
      />
    </View>
  );

  return (
    <View style={styles.container}>
      <ToastBanner toast={toast} onHide={() => setToast(null)} />

      <Text style={styles.header} accessibilityRole="header">Lịch trình & Chuyến đi</Text>

      {/* FILTER PILLS */}
      <ScrollView
        horizontal
        showsHorizontalScrollIndicator={false}
        style={styles.filterRow}
        contentContainerStyle={styles.filterContent}
      >
        {[
          { k: "ALL", l: `Tất cả (${items.length})` },
          { k: "ACTION", l: "Cần xử lý" },
          { k: "RUNNING", l: "Đang chạy" },
          { k: "DONE", l: "Lịch sử" },
        ].map((f) => (
          <TouchableOpacity
            key={f.k}
            style={[styles.pill, filter === f.k && styles.pillActive]}
            onPress={() => setFilter(f.k)}
            accessibilityRole="button"
            accessibilityState={{ selected: filter === f.k }}
          >
            <Text style={[styles.pillText, filter === f.k && styles.pillTextActive]}>{f.l}</Text>
          </TouchableOpacity>
        ))}
      </ScrollView>

      {loading ? (
        <ScrollView contentContainerStyle={styles.list}>
          {activeTripCard}
          <SkeletonCard height={140} />
          <SkeletonCard height={140} />
        </ScrollView>
      ) : (
        <FlatList
          data={filtered}
          keyExtractor={(item, idx) => String(item.id || idx)}
          refreshControl={
            <RefreshControl refreshing={refreshing} onRefresh={loadSchedules} tintColor={COLORS.primary} />
          }
          contentContainerStyle={styles.list}
          ListHeaderComponent={activeTripCard || null}
          ListEmptyComponent={
            <View style={styles.emptyWrap}>
              <Ionicons name="calendar-outline" size={44} color={COLORS.textMuted} />
              <Text style={styles.emptyText}>Không có lịch chạy nào trong mục này.</Text>
            </View>
          }
          renderItem={({ item }) => {
            const st = String(item.trang_thai || "CHO_XAC_NHAN").toUpperCase();
            const canConfirm = isDriver && (st === "CHO_XAC_NHAN" || st === "SAP_CHAY");
            const isConfirmed = st === "DA_XAC_NHAN";
            const canStart = isDriver && !activeTrip && isConfirmed;
            const canChange = isDriver && ["CHO_XAC_NHAN", "DA_XAC_NHAN"].includes(st);
            const chkState = checklistMap[item.id]; // undefined | 'DAT' | 'KHONG_DAT'

            const stepDone1 = isConfirmed || st === "DANG_THUC_HIEN" || st === "HOAN_THANH";
            const stepDone2 = chkState === "DAT" || st === "DANG_THUC_HIEN" || st === "HOAN_THANH";
            const stepDone3 = st === "DANG_THUC_HIEN" || st === "HOAN_THANH";

            return (
              <View style={styles.card}>
                <View style={styles.rowBetween}>
                  <Text style={styles.route}>{item.tuyen_duong || "Chưa rõ tuyến"}</Text>
                  <View style={styles.statusChip}>
                    <Ionicons name="calendar-outline" size={14} color={COLORS.info} />
                    <Text style={styles.statusChipText}>{st}</Text>
                  </View>
                </View>

                <Text style={[styles.meta, TABULAR_NUMS]}>
                  Xe: {item.bien_so || "N/A"} • Bắt đầu: {item.gio_bat_dau || "N/A"}
                </Text>

                {/* MINI 3-STEP STEPPER */}
                {isDriver && !["DA_HUY", "BI_TU_CHOI"].includes(st) && (
                  <View style={styles.stepper}>
                    <StepItem num="1" label="Xác nhận" done={stepDone1} />
                    <View style={styles.stepLine} />
                    <StepItem num="2" label="Checklist" done={stepDone2} failed={chkState === "KHONG_DAT"} />
                    <View style={styles.stepLine} />
                    <StepItem num="3" label="Khởi hành" done={stepDone3} />
                  </View>
                )}

                {canConfirm && (
                  <View style={styles.btnRow}>
                    <TouchableOpacity
                      style={[styles.actionBtn, { backgroundColor: COLORS.safeDark, flex: 1 }]}
                      onPress={() => handleConfirm(item.id)}
                    >
                      <Text style={styles.btnText}>Xác nhận lịch</Text>
                    </TouchableOpacity>
                    <TouchableOpacity
                      style={[styles.actionBtn, { backgroundColor: COLORS.dangerDark }]}
                      onPress={() => openReasonSheet("reject", item)}
                    >
                      <Text style={styles.btnText}>Từ chối</Text>
                    </TouchableOpacity>
                  </View>
                )}

                {canStart && (
                  <View style={{ gap: 10, marginTop: 12 }}>
                    <TouchableOpacity
                      style={[
                        styles.actionBtn,
                        { backgroundColor: chkState === "DAT" ? COLORS.safeDark : COLORS.cautionDark },
                      ]}
                      onPress={() => openChecklist(item)}
                    >
                      <Ionicons name="clipboard-outline" size={16} color="#fff" />
                      <Text style={styles.btnText}>
                        {chkState === "DAT"
                          ? "Checklist xe: ĐẠT ✓ (Kiểm tra lại)"
                          : chkState === "KHONG_DAT"
                          ? "Checklist KHÔNG ĐẠT — Thực hiện lại"
                          : "Thực hiện Checklist xe (6 mục)"}
                      </Text>
                    </TouchableOpacity>

                    <SlideToConfirm
                      label="Trượt sang phải để Bắt đầu chuyến"
                      color={COLORS.primary}
                      onConfirm={() => handleStartTrip(item.id)}
                    />
                  </View>
                )}

                {canChange && (
                  <TouchableOpacity
                    style={styles.changeLink}
                    onPress={() => openReasonSheet("change", item)}
                  >
                    <Ionicons name="swap-horizontal" size={15} color={COLORS.textSecondary} />
                    <Text style={styles.changeLinkText}>Gửi yêu cầu đổi lịch / đổi xe</Text>
                  </TouchableOpacity>
                )}
              </View>
            );
          }}
        />
      )}

      {/* BOTTOM SHEET TU CHOI / DOI LICH */}
      <BottomSheet
        visible={reasonSheet}
        title={sheetMode === "reject" ? "Từ chối lịch chạy" : "Yêu cầu đổi lịch / đổi xe"}
        subtitle="Chọn nhanh lý do bên dưới hoặc nhập chi tiết để Điều phối viên xử lý."
        onClose={() => setReasonSheet(false)}
      >
        {sheetMode === "change" && (
          <View style={styles.chipWrap}>
            {["DOI_THOI_GIAN", "DOI_XE", "HUY_LICH"].map((t) => (
              <TouchableOpacity
                key={t}
                style={[styles.quickChip, changeType === t && { backgroundColor: COLORS.primaryDark }]}
                onPress={() => setChangeType(t)}
                accessibilityRole="button"
                accessibilityState={{ selected: changeType === t }}
              >
                {changeType === t && <Ionicons name="checkmark" size={16} color={COLORS.textPrimary} />}
                <Text style={styles.quickChipText}>
                  {{ DOI_THOI_GIAN: "Đổi thời gian", DOI_XE: "Đổi xe", HUY_LICH: "Hủy lịch" }[t]}
                </Text>
              </TouchableOpacity>
            ))}
          </View>
        )}

        <View style={styles.chipWrap}>
          {QUICK_REASONS.map((qr) => (
            <TouchableOpacity key={qr} style={styles.quickChip} onPress={() => setReasonText(qr)}>
              <Text style={styles.quickChipText}>{qr}</Text>
            </TouchableOpacity>
          ))}
        </View>

        <Text style={styles.fieldLabel}>Lý do chi tiết</Text>
        <TextInput
          style={styles.input}
          accessibilityLabel="Lý do chi tiết"
          placeholder="Nhập lý do chi tiết (bắt buộc)..."
          placeholderTextColor={COLORS.textMuted}
          multiline
          value={reasonText}
          onChangeText={setReasonText}
        />

        <TouchableOpacity style={styles.sheetPrimaryBtn} onPress={submitReasonSheet}>
          <Text style={styles.btnText}>Gửi xác nhận</Text>
        </TouchableOpacity>
      </BottomSheet>

      {/* BOTTOM SHEET CHECKLIST 6 HANG MUC (FIX-03) */}
      <BottomSheet
        visible={checklistSheet}
        title="Checklist kiểm tra xe trước chuyến"
        subtitle="Kiểm tra 6 hạng mục an toàn. Nếu có mục Lỗi, hệ thống sẽ tự tạo phiếu sự cố gửi Quản lý."
        onClose={() => setChecklistSheet(false)}
      >
        <View style={{ gap: 8, marginBottom: 12 }}>
          {checklistItems.map((it) => {
            const ok = it.ket_qua === "DAT";
            return (
              <View key={it.ma_hang_muc} style={styles.chkRow}>
                <Text style={styles.chkName}>{it.ten_hang_muc}</Text>
                <View style={styles.checkOptions}>
                  <TouchableOpacity
                    style={[styles.chkBtn, ok && { backgroundColor: COLORS.safeDark }]}
                    onPress={() => setItemResult(it.ma_hang_muc, "DAT")}
                    accessibilityRole="button"
                    accessibilityState={{ selected: ok }}
                  >
                    <Text style={styles.chkBtnText}>✓ Đạt</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    style={[styles.chkBtn, it.ket_qua === "KHONG_DAT" && { backgroundColor: COLORS.dangerDark }]}
                    onPress={() => setItemResult(it.ma_hang_muc, "KHONG_DAT")}
                    accessibilityRole="button"
                    accessibilityState={{ selected: it.ket_qua === "KHONG_DAT" }}
                  >
                    <Text style={styles.chkBtnText}>✕ Lỗi</Text>
                  </TouchableOpacity>
                </View>
              </View>
            );
          })}
        </View>

        <Text style={styles.fieldLabel}>Ghi chú kiểm tra xe</Text>
        <TextInput
          style={styles.input}
          accessibilityLabel="Ghi chú kiểm tra xe"
          placeholder="Ghi chú (bắt buộc nếu có mục Lỗi)..."
          placeholderTextColor={COLORS.textMuted}
          multiline
          value={checklistNote}
          onChangeText={setChecklistNote}
        />

        <TouchableOpacity
          style={[styles.sheetPrimaryBtn, { backgroundColor: COLORS.safeDark }]}
          onPress={submitChecklist}
        >
          <Text style={styles.btnText}>Xác nhận checklist</Text>
        </TouchableOpacity>
      </BottomSheet>
    </View>
  );
}

function StepItem({ num, label, done, failed }) {
  const bg = failed ? COLORS.dangerDark : done ? COLORS.safeDark : COLORS.surfaceElevated;
  return (
    <View style={styles.stepItem}>
      <View style={[styles.stepCircle, { backgroundColor: bg }]}>
        <Text style={styles.stepNumber}>
          {failed ? "!" : done ? "✓" : num}
        </Text>
      </View>
      <Text style={[styles.stepLabel, { color: failed ? COLORS.danger : done ? COLORS.textPrimary : COLORS.textMuted }]}>
        {label}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bgCanvas, paddingHorizontal: 16, paddingTop: 20 },
  header: { color: COLORS.textPrimary, ...TYPOGRAPHY.pageTitle, marginBottom: 14 },
  filterRow: { flexGrow: 0, flexShrink: 0, minHeight: FILTER_TOUCH_HEIGHT, marginBottom: 14 },
  filterContent: { gap: 8 },
  list: { gap: 14, paddingBottom: 32 },
  pill: {
    minHeight: FILTER_TOUCH_HEIGHT,
    justifyContent: "center",
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: RADIUS.pill,
    backgroundColor: COLORS.surfaceCard,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
  },
  pillActive: { backgroundColor: COLORS.primaryDark, borderColor: COLORS.primary },
  pillText: { ...TABULAR_NUMS, ...TYPOGRAPHY.control, color: COLORS.textSecondary },
  pillTextActive: { color: COLORS.textPrimary, fontWeight: "700" },
  activeBanner: {
    backgroundColor: COLORS.surfaceElevated,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    borderStartWidth: 3,
    borderStartColor: COLORS.safe,
    padding: 16,
    gap: 8,
  },
  activeHeading: { flexDirection: "row", alignItems: "center", gap: 8 },
  activeTag: { ...TABULAR_NUMS, color: COLORS.safe, fontSize: 14, lineHeight: 20, fontWeight: "700", flexShrink: 1 },
  activeRoute: { color: COLORS.textPrimary, fontSize: 22, lineHeight: 30, fontWeight: "800" },
  activePlate: { ...TABULAR_NUMS, color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, marginBottom: 4 },
  card: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    padding: 16,
  },
  rowBetween: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8 },
  route: { color: COLORS.textPrimary, ...TYPOGRAPHY.cardTitle, flexGrow: 1, flexBasis: 120 },
  statusChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    maxWidth: "100%",
    backgroundColor: COLORS.primaryTint,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: RADIUS.pill,
  },
  statusChipText: { color: COLORS.info, fontSize: 12, lineHeight: 18, fontWeight: "800", flexShrink: 1 },
  meta: { color: COLORS.textSecondary, ...TYPOGRAPHY.body, marginTop: 8 },
  stepper: {
    flexDirection: "row",
    alignItems: "flex-start",
    marginTop: 14,
    padding: 12,
    backgroundColor: COLORS.bgCanvas,
    borderRadius: RADIUS.input,
  },
  stepItem: { flex: 1, minWidth: 0, alignItems: "center", gap: 6 },
  stepCircle: { minWidth: 30, minHeight: 30, paddingHorizontal: 4, borderRadius: RADIUS.pill, justifyContent: "center", alignItems: "center" },
  stepNumber: { ...TABULAR_NUMS, color: COLORS.textPrimary, fontSize: 14, lineHeight: 20, fontWeight: "800" },
  stepLabel: { fontSize: 12, lineHeight: 18, fontWeight: "700", textAlign: "center" },
  stepLine: { width: "8%", height: 1, backgroundColor: COLORS.borderControl, marginTop: 15 },
  btnRow: { flexDirection: "row", flexWrap: "wrap", gap: 10, marginTop: 14 },
  actionBtn: {
    minHeight: 48,
    paddingVertical: 10,
    paddingHorizontal: 16,
    borderRadius: RADIUS.button,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
  },
  btnText: { color: COLORS.textPrimary, fontSize: 14, lineHeight: 20, fontWeight: "700", textAlign: "center", flexShrink: 1 },
  changeLink: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    minHeight: 48,
    marginTop: 10,
    padding: 8,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.surfaceElevated,
  },
  changeLinkText: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, fontWeight: "700", flexShrink: 1 },
  emptyWrap: {
    alignItems: "center",
    marginTop: 8,
    gap: 10,
    padding: 24,
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
  },
  emptyText: { color: COLORS.textMuted, ...TYPOGRAPHY.body, textAlign: "center" },
  chipWrap: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: 10 },
  quickChip: {
    minHeight: 48,
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: COLORS.surfaceElevated,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: RADIUS.pill,
  },
  quickChipText: { color: COLORS.textPrimary, fontSize: 14, lineHeight: 20, fontWeight: "600", flexShrink: 1 },
  fieldLabel: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, fontWeight: "700", marginBottom: 8 },
  input: {
    backgroundColor: COLORS.surfaceElevated,
    color: COLORS.textPrimary,
    borderRadius: RADIUS.input,
    borderWidth: 1,
    borderColor: COLORS.borderControl,
    padding: 14,
    minHeight: 82,
    fontSize: 16,
    lineHeight: 24,
    textAlignVertical: "top",
  },
  sheetPrimaryBtn: {
    marginTop: 14,
    minHeight: 52,
    padding: 12,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.primaryDark,
    justifyContent: "center",
    alignItems: "center",
  },
  chkRow: {
    backgroundColor: COLORS.bgCanvas,
    borderRadius: RADIUS.input,
    padding: 12,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    gap: 8,
  },
  chkName: { color: COLORS.textPrimary, fontSize: 14, lineHeight: 20, fontWeight: "700" },
  checkOptions: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chkBtn: {
    flexGrow: 1,
    flexBasis: 70,
    minHeight: 48,
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderRadius: RADIUS.button,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    backgroundColor: COLORS.surfaceElevated,
    justifyContent: "center",
    alignItems: "center",
  },
  chkBtnText: { color: COLORS.textPrimary, fontSize: 14, lineHeight: 20, fontWeight: "700", textAlign: "center" },
});
