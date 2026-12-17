import React, { useCallback, useEffect, useState } from "react";
import {
  FlatList,
  Image,
  Modal,
  RefreshControl,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { SafeAreaView } from "react-native-safe-area-context";
import { apiRequest } from "../config/api";
import { useAuth } from "../context/AuthContext";
import { COLORS, RADIUS, TABULAR_NUMS } from "../theme/tokens";
import BottomSheet from "../components/BottomSheet";
import SkeletonCard from "../components/SkeletonCard";
import ToastBanner from "../components/ToastBanner";

export default function ViolationsScreen() {
  const { user } = useAuth();
  const [tab, setTab] = useState("violations"); // 'violations' | 'appeals' | 'ai'
  const [violations, setViolations] = useState([]);
  const [aiEvents, setAiEvents] = useState([]);
  const [appeals, setAppeals] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [toast, setToast] = useState(null);

  const [appealSheet, setAppealSheet] = useState(false);
  const [selectedViolation, setSelectedViolation] = useState(null);
  const [explanation, setExplanation] = useState("");
  const [zoomImageUrl, setZoomImageUrl] = useState(null);

  const driverId = user?.tai_xe_id || user?.id;

  const loadAll = useCallback(async () => {
    if (!driverId) return;
    setRefreshing(true);
    try {
      const [vpRes, aiRes, apRes] = await Promise.all([
        apiRequest("/api/driver/violations"),
        apiRequest("/api/driver/ai-events"),
        apiRequest("/api/driver/appeals"),
      ]);
      if (vpRes.data?.success && Array.isArray(vpRes.data.data)) setViolations(vpRes.data.data);
      if (aiRes.data?.success && Array.isArray(aiRes.data.data)) setAiEvents(aiRes.data.data);
      if (apRes.data?.success && Array.isArray(apRes.data.data)) setAppeals(apRes.data.data);
    } catch (e) {
      console.warn("Load violations/appeals error:", e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [driverId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  function openAppealSheet(vp) {
    setSelectedViolation(vp);
    setExplanation("");
    setAppealSheet(true);
  }

  async function submitAppeal() {
    if (explanation.trim().length < 5) {
      setToast({ type: "warning", message: "Vui lòng nhập nội dung giải trình (tối thiểu 5 ký tự)." });
      return;
    }
    const res = await apiRequest(`/api/driver/violations/${selectedViolation.id}/appeals`, {
      method: "POST",
      body: JSON.stringify({
        noi_dung_giai_trinh: explanation.trim(),
        minh_chung_urls: [],
      }),
    });
    setAppealSheet(false);
    setToast({
      type: res.data?.success ? "success" : "error",
      message: res.data?.message || (res.data?.success ? "Đã gửi khiếu nại." : "Thất bại."),
    });
    if (res.data?.success) {
      setTab("appeals");
      loadAll();
    }
  }

  const activeData = tab === "violations" ? violations : tab === "appeals" ? appeals : aiEvents;

  return (
    <View style={styles.container}>
      <ToastBanner toast={toast} onHide={() => setToast(null)} />

      <Text style={styles.header} accessibilityRole="header">An toàn & Khiếu nại</Text>

      {/* SEGMENTED CONTROL */}
      <View style={styles.segmented}>
        {[
          { k: "violations", l: `Vi phạm (${violations.length})` },
          { k: "appeals", l: `Khiếu nại (${appeals.length})` },
          { k: "ai", l: `AI (${aiEvents.length})` },
        ].map((t) => (
          <TouchableOpacity
            key={t.k}
            style={[styles.segBtn, tab === t.k && styles.segBtnActive]}
            onPress={() => setTab(t.k)}
            accessibilityRole="tab"
            accessibilityState={{ selected: tab === t.k }}
          >
            <Text style={[styles.segText, tab === t.k && { color: "#fff" }]}>{t.l}</Text>
          </TouchableOpacity>
        ))}
      </View>

      {tab === "ai" && (
        <View style={styles.infoBanner}>
          <Ionicons name="information-circle" size={18} color={COLORS.primary} />
          <Text style={styles.infoBannerText}>
            Các ghi nhận tự động từ AI chỉ hỗ trợ an toàn — chưa được tính là vi phạm chính thức.
          </Text>
        </View>
      )}

      {loading ? (
        <View style={{ gap: 12 }}>
          <SkeletonCard height={120} />
          <SkeletonCard height={120} />
        </View>
      ) : (
        <FlatList
          data={activeData}
          keyExtractor={(item, idx) => `${tab}-${item.id || idx}`}
          refreshControl={
            <RefreshControl refreshing={refreshing} onRefresh={loadAll} tintColor={COLORS.primary} />
          }
          contentContainerStyle={{ gap: 12, paddingBottom: 32 }}
          ListEmptyComponent={
            <View style={styles.emptyWrap}>
              <Ionicons name="shield-checkmark-outline" size={46} color={COLORS.safe} />
              <Text style={styles.emptyTitle}>
                {tab === "violations"
                  ? "Tuyệt vời! Chưa có vi phạm nào."
                  : tab === "appeals"
                  ? "Chưa có phiếu khiếu nại nào."
                  : "Chưa có cảnh báo AI nào."}
              </Text>
            </View>
          }
          renderItem={({ item }) => {
            if (tab === "violations") {
              const canAppeal =
                item.can_appeal !== undefined
                  ? Boolean(item.can_appeal)
                  : ["HIEU_LUC", "GIU_NGUYEN"].includes(item.trang_thai);
              return (
                <View style={styles.card}>
                  <View style={styles.rowBetween}>
                    <Text style={styles.cardTitle}>{item.loai_vi_pham} · #{item.id}</Text>
                    <View style={styles.badge}>
                      <Ionicons name="alert-circle-outline" size={16} color={COLORS.caution} />
                      <Text style={styles.badgeText}>{item.trang_thai}</Text>
                    </View>
                  </View>

                  <View style={styles.quoteBox}>
                    <Text style={styles.quoteLabel}>Nhận xét của Quản lý:</Text>
                    <Text style={styles.quoteText}>{item.ly_do_xac_minh}</Text>
                  </View>

                  {item.image_url ? (
                    <TouchableOpacity
                      style={styles.evidence}
                      onPress={() => setZoomImageUrl(item.image_url)}
                      accessibilityRole="button"
                      accessibilityLabel="Phóng to ảnh bằng chứng"
                    >
                      <Image source={{ uri: item.image_url }} style={styles.thumb} />
                      <View style={styles.evidenceCaption}>
                        <Ionicons name="expand-outline" size={18} color={COLORS.info} />
                        <Text style={styles.zoomHint}>Phóng to ảnh bằng chứng</Text>
                      </View>
                    </TouchableOpacity>
                  ) : null}

                  <Text style={styles.time}>Xác minh lúc: {item.xac_minh_at || ""}</Text>

                  {canAppeal ? (
                    <TouchableOpacity style={styles.appealBtn} onPress={() => openAppealSheet(item)}>
                      <Ionicons name="chatbox-ellipses-outline" size={16} color="#fff" />
                      <Text style={styles.btnText}>Gửi giải trình / Khiếu nại</Text>
                    </TouchableOpacity>
                  ) : item.appeal_block_reason ? (
                    <Text style={styles.blockHint}>{item.appeal_block_reason}</Text>
                  ) : null}
                </View>
              );
            }

            if (tab === "appeals") {
              const st = item.trang_thai || "SUBMITTED";
              const step2 = ["UNDER_REVIEW", "NEED_MORE_INFO", "ACCEPTED", "REJECTED", "CLOSED"].includes(st);
              const step3 = ["ACCEPTED", "REJECTED", "CLOSED"].includes(st);
              return (
                <View style={styles.card}>
                  <View style={styles.rowBetween}>
                    <Text style={styles.cardTitle}>Khiếu nại #{item.id} (VP #{item.vi_pham_id})</Text>
                    <View style={styles.badge}>
                      <Ionicons name="document-text-outline" size={16} color={COLORS.caution} />
                      <Text style={styles.badgeText}>{st}</Text>
                    </View>
                  </View>

                  {/* TIMELINE 3 MOC */}
                  <View style={styles.timeline}>
                    <TimelineDot label="Đã gửi" active />
                    <View style={styles.tLine} />
                    <TimelineDot label="Xem xét" active={step2} />
                    <View style={styles.tLine} />
                    <TimelineDot label="Kết luận" active={step3} color={st === "ACCEPTED" ? COLORS.safe : COLORS.primary} />
                  </View>

                  <View style={styles.quoteBox}>
                    <View style={styles.quoteHeading}>
                      <Ionicons name="lock-closed-outline" size={16} color={COLORS.textMuted} />
                      <Text style={styles.quoteLabel}>Nội dung giải trình gốc (bất biến)</Text>
                    </View>
                    <Text style={styles.quoteText}>{item.noi_dung_giai_trinh}</Text>
                  </View>

                  {item.ly_do_ket_luan ? (
                    <Text style={[styles.decision, { color: st === "ACCEPTED" ? COLORS.safe : COLORS.caution }]}>
                      Kết luận QL: {item.ly_do_ket_luan}
                    </Text>
                  ) : null}
                </View>
              );
            }

            const risk = Math.min(10, Math.max(0, Number(item.risk_score || 0)));
            return (
              <View style={styles.card}>
                <View style={styles.rowBetween}>
                  <View style={styles.alertHeading}>
                    <Ionicons name="warning-outline" size={20} color={COLORS.caution} />
                    <Text style={styles.cardTitle}>{item.loai_canh_bao || "CANH_BAO"}</Text>
                  </View>
                  <Text style={[styles.riskTag, TABULAR_NUMS]}>Rủi ro {risk}/10</Text>
                </View>
                <View style={styles.progressTrack}>
                  <View
                    style={[
                      styles.progressFill,
                      {
                        width: `${risk * 10}%`,
                        backgroundColor: risk >= 7 ? COLORS.danger : risk >= 4 ? COLORS.caution : COLORS.primary,
                      },
                    ]}
                  />
                </View>
                <Text style={styles.meta}>{item.noi_dung || ""}</Text>
                <Text style={styles.time}>
                  Trạng thái: {item.trang_thai || "PENDING_REVIEW"} • {item.thoi_gian_xay_ra || ""}
                </Text>
              </View>
            );
          }}
        />
      )}

      {/* BOTTOM SHEET GUI KHIEU NAI */}
      <BottomSheet
        visible={appealSheet}
        title={`Gửi khiếu nại Vi phạm #${selectedViolation?.id || ""}`}
        subtitle="Nội dung giải trình gốc được lưu bất biến trong hệ thống làm căn cứ để Quản lý xem xét."
        onClose={() => setAppealSheet(false)}
      >
        <Text style={styles.fieldLabel}>Nội dung giải trình</Text>
        <TextInput
          style={styles.input}
          accessibilityLabel="Nội dung giải trình"
          placeholder="Trình bày rõ bối cảnh và lý do giải trình..."
          placeholderTextColor={COLORS.textMuted}
          multiline
          value={explanation}
          onChangeText={setExplanation}
        />
        <TouchableOpacity style={styles.submitBtn} onPress={submitAppeal} accessibilityRole="button">
          <Ionicons name="send-outline" size={18} color={COLORS.textPrimary} />
          <Text style={styles.btnText}>Gửi khiếu nại chính thức</Text>
        </TouchableOpacity>
      </BottomSheet>

      {/* LIGHTBOX ZOOM ANH BANG CHUNG */}
      <Modal visible={Boolean(zoomImageUrl)} transparent animationType="fade" onRequestClose={() => setZoomImageUrl(null)}>
        <SafeAreaView style={styles.lightbox}>
          <TouchableOpacity
            style={styles.lightboxContent}
            activeOpacity={1}
            onPress={() => setZoomImageUrl(null)}
            accessibilityRole="button"
            accessibilityLabel="Đóng ảnh bằng chứng"
          >
            <View style={styles.lightboxHeader}>
              <Text style={styles.lightboxTitle}>Ảnh bằng chứng</Text>
              <View style={styles.zoomClose}>
                <Ionicons name="close" size={22} color={COLORS.textPrimary} />
              </View>
            </View>
            {zoomImageUrl && <Image source={{ uri: zoomImageUrl }} style={styles.zoomImg} resizeMode="contain" />}
            <Text style={styles.lightboxHint}>Chạm bất kỳ đâu để đóng</Text>
          </TouchableOpacity>
        </SafeAreaView>
      </Modal>
    </View>
  );
}

function TimelineDot({ label, active, color = COLORS.primary }) {
  return (
    <View style={styles.timelineStep} accessibilityLabel={`${label}, ${active ? "đã đạt mốc" : "chưa đạt mốc"}`}>
      <View style={[styles.tDot, { borderColor: active ? color : COLORS.borderControl }]}>
        <Ionicons name={active ? "checkmark" : "remove"} size={16} color={active ? color : COLORS.textMuted} />
      </View>
      <Text style={[styles.timelineLabel, active && styles.timelineLabelActive]}>
        {label}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bgCanvas, paddingHorizontal: 16, paddingTop: 20 },
  header: { color: COLORS.textPrimary, fontSize: 28, lineHeight: 36, fontWeight: "800", marginBottom: 14 },
  segmented: {
    flexDirection: "row",
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.button,
    padding: 4,
    gap: 4,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    marginBottom: 14,
  },
  segBtn: { flex: 1, minWidth: 0, minHeight: 48, padding: 6, borderRadius: RADIUS.small, alignItems: "center", justifyContent: "center" },
  segBtnActive: { backgroundColor: COLORS.primaryDark },
  segText: { ...TABULAR_NUMS, color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, fontWeight: "700", textAlign: "center" },
  infoBanner: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    backgroundColor: COLORS.primaryTint,
    borderRadius: RADIUS.input,
    padding: 12,
    marginBottom: 12,
  },
  infoBannerText: { color: COLORS.textPrimary, fontSize: 14, flex: 1, lineHeight: 20 },
  card: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    padding: 16,
  },
  rowBetween: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8 },
  cardTitle: { ...TABULAR_NUMS, color: COLORS.textPrimary, fontSize: 18, lineHeight: 26, fontWeight: "700", flexShrink: 1 },
  alertHeading: { flexDirection: "row", alignItems: "center", gap: 8, maxWidth: "100%" },
  badge: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    maxWidth: "100%",
    backgroundColor: COLORS.cautionTint,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: RADIUS.pill,
  },
  badgeText: { color: COLORS.caution, fontSize: 12, lineHeight: 18, fontWeight: "800", flexShrink: 1 },
  quoteBox: {
    marginTop: 10,
    backgroundColor: COLORS.bgCanvas,
    borderStartWidth: 3,
    borderStartColor: COLORS.primary,
    borderRadius: RADIUS.input,
    padding: 12,
  },
  quoteHeading: { flexDirection: "row", alignItems: "center", gap: 6 },
  quoteLabel: { color: COLORS.textMuted, fontSize: 14, lineHeight: 20, fontWeight: "700", flexShrink: 1 },
  quoteText: { color: COLORS.textPrimary, fontSize: 14, lineHeight: 20, marginTop: 4 },
  evidence: {
    marginTop: 12,
    borderRadius: RADIUS.input,
    overflow: "hidden",
    backgroundColor: COLORS.surfaceElevated,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
  },
  thumb: { width: "100%", height: 160 },
  evidenceCaption: { minHeight: 48, padding: 10, flexDirection: "row", gap: 8, justifyContent: "center", alignItems: "center" },
  zoomHint: { color: COLORS.info, fontSize: 14, lineHeight: 20, fontWeight: "700", flexShrink: 1 },
  time: { ...TABULAR_NUMS, color: COLORS.textMuted, fontSize: 14, lineHeight: 20, marginTop: 8 },
  meta: { color: COLORS.textSecondary, fontSize: 14, marginTop: 8, lineHeight: 20 },
  appealBtn: {
    marginTop: 12,
    minHeight: 48,
    padding: 10,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.cautionDark,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
  },
  blockHint: { color: COLORS.textMuted, fontSize: 14, lineHeight: 20, marginTop: 8 },
  btnText: { color: COLORS.textPrimary, fontSize: 14, lineHeight: 20, fontWeight: "700", flexShrink: 1, textAlign: "center" },
  timeline: { flexDirection: "row", alignItems: "flex-start", marginTop: 12, padding: 12, backgroundColor: COLORS.surfaceElevated, borderRadius: RADIUS.input },
  timelineStep: { flex: 1, minWidth: 0, alignItems: "center", gap: 6 },
  timelineLabel: { color: COLORS.textMuted, fontSize: 12, lineHeight: 18, fontWeight: "700", textAlign: "center" },
  timelineLabelActive: { color: COLORS.textPrimary },
  tDot: { width: 30, height: 30, borderRadius: RADIUS.pill, borderWidth: 1, alignItems: "center", justifyContent: "center" },
  tLine: { width: "8%", height: 1, backgroundColor: COLORS.borderControl, marginTop: 15 },
  decision: { fontSize: 14, lineHeight: 20, fontWeight: "700", marginTop: 10 },
  riskTag: { color: COLORS.caution, fontSize: 14, lineHeight: 20, fontWeight: "800" },
  progressTrack: {
    height: 6,
    borderRadius: 3,
    backgroundColor: COLORS.bgCanvas,
    marginTop: 10,
    overflow: "hidden",
  },
  progressFill: { height: 6, borderRadius: 3 },
  emptyWrap: { alignItems: "center", gap: 10, padding: 24, backgroundColor: COLORS.surfaceCard, borderRadius: RADIUS.card, borderWidth: 1, borderColor: COLORS.borderSubtle },
  emptyTitle: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, fontWeight: "600", textAlign: "center" },
  fieldLabel: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, fontWeight: "700", marginBottom: 8 },
  input: {
    backgroundColor: COLORS.surfaceElevated,
    color: COLORS.textPrimary,
    borderRadius: RADIUS.input,
    borderWidth: 1,
    borderColor: COLORS.borderControl,
    padding: 14,
    minHeight: 96,
    fontSize: 16,
    lineHeight: 24,
    textAlignVertical: "top",
  },
  submitBtn: {
    marginTop: 14,
    minHeight: 52,
    padding: 12,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.primaryDark,
    flexDirection: "row",
    gap: 8,
    justifyContent: "center",
    alignItems: "center",
  },
  lightbox: {
    flex: 1,
    backgroundColor: "rgba(0,0,0,0.92)",
  },
  lightboxContent: { flex: 1, gap: 12, padding: 16 },
  lightboxHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    gap: 12,
  },
  lightboxTitle: { color: COLORS.textPrimary, fontSize: 18, lineHeight: 26, fontWeight: "700", flexShrink: 1 },
  zoomImg: { width: "100%", flex: 1, minHeight: 0 },
  zoomClose: {
    width: 48,
    height: 48,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.surfaceElevated,
    alignItems: "center",
    justifyContent: "center",
  },
  lightboxHint: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, textAlign: "center" },
});
