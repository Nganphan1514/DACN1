import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Modal,
  Platform,
  RefreshControl,
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  Vibration,
  View,
} from "react-native";
import { Text, TextInput } from "../theme/Typography";
import { Ionicons } from "@expo/vector-icons";
import { SafeAreaView } from "react-native-safe-area-context";
import { speakVietnamese } from "../services/alertAudioService";
import { apiRequest } from "../config/api";
import { useAuth } from "../context/AuthContext";
import { COLORS, RADIUS, TABULAR_NUMS, TYPOGRAPHY } from "../theme/tokens";
import BottomSheet from "../components/BottomSheet";
import NearbyRestStopsCard from "../components/NearbyRestStopsCard";
import SlideToConfirm from "../components/SlideToConfirm";
import SkeletonCard from "../components/SkeletonCard";
import ToastBanner from "../components/ToastBanner";
import {
  fetchDriverLocationAlertStatus,
  syncDriverGpsToServer,
} from "../services/locationService";
import MonitorScreen from "./MonitorScreen";

export default function DashboardScreen() {
  const { user } = useAuth();
  const [data, setData] = useState(null);
  const [faceStatus, setFaceStatus] = useState(null);
  const [cameraStatus, setCameraStatus] = useState(null);
  const [activeTrip, setActiveTrip] = useState(null);
  const [notifications, setNotifications] = useState([]);
  const [priorityAlerts, setPriorityAlerts] = useState(null);

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [toast, setToast] = useState(null);

  // Overlays / Sheets cho Tai xe
  const [aiCamModal, setAiCamModal] = useState(false);
  const [notiSheet, setNotiSheet] = useState(false);
  const [sosSheet, setSosSheet] = useState(false);
  const [sosTitle, setSosTitle] = useState("");
  const [sosContent, setSosContent] = useState("");

  // GPS that & tram xang / tram dung nghi gan nhat (cho Tai xe)
  const [nearbyStops, setNearbyStops] = useState([]);
  const [gpsReady, setGpsReady] = useState(false);
  const [gpsSyncing, setGpsSyncing] = useState(false);
  const [gpsError, setGpsError] = useState("");
  const [restStopsStale, setRestStopsStale] = useState(false);
  const [drowsyAlertBanner, setDrowsyAlertBanner] = useState(null);
  const gpsSessionRef = useRef(null);

  const isDriver = user?.vai_tro === "tai_xe";
  const isAdmin = !isDriver;
  const driverId = user?.tai_xe_id || user?.id;

  const loadData = useCallback(async () => {
    setRefreshing(true);
    try {
      if (isAdmin) {
        const [dashRes, prioRes] = await Promise.all([
          apiRequest("/api/admin/dashboard"),
          apiRequest("/api/admin/priority-alerts"),
        ]);
        if (dashRes.data?.success) setData(dashRes.data.data);
        if (prioRes.data?.success) setPriorityAlerts(prioRes.data.data);
      } else if (driverId) {
        const [dashRes, faceRes, camRes, tripRes, notiRes] = await Promise.all([
          apiRequest(`/api/driver/dashboard/${driverId}`),
          apiRequest(`/api/driver/face-status/${driverId}`),
          apiRequest("/api/driver/camera-status"),
          apiRequest("/api/driver/trips"),
          apiRequest(`/api/driver/notifications/${driverId}`),
        ]);
        if (dashRes.data?.success) setData(dashRes.data.data);
        if (faceRes.data?.success) setFaceStatus(faceRes.data.data);
        if (camRes.data?.success) setCameraStatus(camRes.data.data);
        if (tripRes.data?.success && Array.isArray(tripRes.data.data)) {
          setActiveTrip(tripRes.data.data.find((t) => t.trang_thai === "DANG_CHAY") || null);
        }
        if (notiRes.data?.success && Array.isArray(notiRes.data.data)) {
          setNotifications(notiRes.data.data);
        }
      }
    } catch (e) {
      console.warn("Load dashboard error:", e);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [isAdmin, driverId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const applyGpsResult = useCallback((session, data, hasGps) => {
    const updatedAt = data.updated_at ?? data.location_updated_at ?? 0;
    if (gpsSessionRef.current !== session || updatedAt < session.updatedAt) return;

    session.updatedAt = updatedAt;
    setGpsReady(hasGps);
    setNearbyStops(data.nearby_stops || []);
    setRestStopsStale(Boolean(data.rest_stops_lookup_failed));
  }, []);

  const handleSyncGps = useCallback(({ alertEventId = null, preferFresh = false } = {}) => {
    const session = gpsSessionRef.current;
    if (!session) return Promise.resolve(false);
    if (session.request && !alertEventId) return session.request;

    // Keep one GPS lookup active, with a fresh fix queued for a vehicle alert.
    setGpsSyncing(true);
    const request = Promise.resolve(session.request).then(async () => {
      if (gpsSessionRef.current !== session) return false;
      const res = await syncDriverGpsToServer({ alertEventId, preferFresh });
      if (gpsSessionRef.current !== session) return false;
      if (!res.ok || !res.data) {
        setGpsError(res.error || "Không thể cập nhật GPS.");
        return false;
      }

      setGpsError("");
      applyGpsResult(session, res.data, true);
      if (alertEventId) {
        const voiceText = res.data.voice_text;
        Vibration.vibrate([0, 350, 150, 350]);
        if (voiceText) {
          setDrowsyAlertBanner(
            `Xe vừa báo buồn ngủ! Đã gửi GPS thật về xe. Điểm nghỉ gần nhất: ${voiceText}.`
          );
          speakVietnamese(`Cảnh báo buồn ngủ từ xe. Gần đây có ${voiceText}. Hãy dừng xe nghỉ ngơi.`, {
            clip: "buon-ngu",
            preferRecording: false,
          });
        } else {
          setDrowsyAlertBanner("Xe vừa báo buồn ngủ! Hãy tấp vào lề đường an toàn để nghỉ ngơi.");
        }
      }
      return true;
    }).catch(() => {
      if (gpsSessionRef.current === session) setGpsError("Không thể cập nhật GPS.");
      return false;
    }).finally(() => {
      if (gpsSessionRef.current === session && session.request === request) {
        session.request = null;
        setGpsSyncing(false);
      }
    });
    session.request = request;
    return request;
  }, [applyGpsResult]);

  // Luong GPS that + Lang nghe canh bao BUON_NGU tu Server (Xe -> Server -> Dien thoai -> Server -> Xe)
  useEffect(() => {
    if (!isDriver || !driverId) return undefined;

    const session = { updatedAt: 0, request: null, polling: false, alertEventId: null };
    gpsSessionRef.current = session;
    setNearbyStops([]);
    setGpsReady(false);
    setGpsError("");
    setRestStopsStale(false);
    handleSyncGps();
    const gpsTimer = setInterval(() => {
      handleSyncGps();
    }, 45000);

    async function pollLocation() {
      if (session.polling) return;
      session.polling = true;
      try {
        const st = await fetchDriverLocationAlertStatus();
        if (gpsSessionRef.current !== session || !st.ok || !st.data) return;
        applyGpsResult(session, st.data, Boolean(st.data.has_real_gps));
        const { need_fresh_gps, alert_event_id } = st.data;
        if (need_fresh_gps && alert_event_id && session.alertEventId !== alert_event_id) {
          session.alertEventId = alert_event_id;
          const synced = await handleSyncGps({ alertEventId: alert_event_id });
          if (!synced) session.alertEventId = null;
        }
      } catch {
        // Keep the previous results and retry on the next poll.
      } finally {
        session.polling = false;
      }
    }
    pollLocation();
    const alertPollTimer = setInterval(pollLocation, 5000);

    return () => {
      gpsSessionRef.current = null;
      clearInterval(gpsTimer);
      clearInterval(alertPollTimer);
    };
  }, [isDriver, driverId, handleSyncGps, applyGpsResult]);

  async function handleCompleteTrip() {
    if (!activeTrip) return;
    const res = await apiRequest(`/api/driver/trips/${activeTrip.id}/complete`, {
      method: "POST",
      body: JSON.stringify({}),
    });
    setToast({
      type: res.data?.success ? "success" : "error",
      message: res.data?.message || (res.data?.success ? "Đã kết thúc chuyến an toàn." : "Thất bại."),
    });
    if (res.data?.success) loadData();
  }

  async function handleSubmitSos() {
    if (!sosTitle.trim() || !sosContent.trim()) {
      setToast({ type: "warning", message: "Vui lòng nhập tiêu đề và mô tả sự cố." });
      return;
    }
    const res = await apiRequest("/api/driver/reports", {
      method: "POST",
      body: JSON.stringify({
        tai_xe_id: driverId,
        tieu_de: sosTitle.trim(),
        loai_su_co: "SU_CO_XE",
        noi_dung: sosContent.trim(),
      }),
    });
    setSosSheet(false);
    setSosTitle("");
    setSosContent("");
    setToast({
      type: res.data?.success ? "success" : "error",
      message: res.data?.message || "Đã gửi báo cáo sự cố.",
    });
  }

  const unreadCount = notifications.filter((n) => !n.da_doc).length;
  const camHealth = cameraStatus?.health_status || cameraStatus?.status || "UNKNOWN";
  const isCamOffline = camHealth === "OFFLINE";
  const isCamDegraded = camHealth === "ONLINE_DEGRADED";

  return (
    <View style={styles.root}>
      <ToastBanner toast={toast} onHide={() => setToast(null)} />

      <ScrollView
        style={styles.container}
        contentContainerStyle={[styles.content, isDriver && styles.cabinContent]}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={loadData} tintColor={COLORS.primary} />
        }
      >
        <View style={[styles.headerRow, isDriver && styles.cabinHeader]}>
          <View style={styles.headerIdentity}>
            {isDriver && <Text style={styles.cabinTitle} accessibilityRole="header">Cabin</Text>}
            <Text style={isDriver ? styles.cabinGreeting : styles.greeting}>
              Xin chào, {data?.ho_ten || user?.ten_dang_nhap}
            </Text>
            <View style={styles.rolePill}>
              <View style={styles.roleDot} />
              <Text style={styles.rolePillText}>
                {user?.vai_tro_label || (isAdmin ? "Quản trị" : "Tài xế")}
              </Text>
            </View>
          </View>

          {isDriver && (
            <View style={styles.headerActions}>
              <TouchableOpacity
                style={styles.headerButton}
                onPress={() => setNotiSheet(true)}
                accessibilityRole="button"
                accessibilityLabel={`Thông báo, ${unreadCount} chưa đọc`}
              >
                <Ionicons name="notifications-outline" size={20} color={COLORS.info} />
                <Text style={styles.headerButtonText}>Thông báo</Text>
                {unreadCount > 0 && (
                  <View style={styles.badgeDot}>
                    <Text style={styles.badgeDotText}>{unreadCount > 9 ? "9+" : unreadCount}</Text>
                  </View>
                )}
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.headerButton, styles.sosButton]}
                onPress={() => setSosSheet(true)}
                accessibilityRole="button"
                accessibilityLabel="Báo cáo sự cố nhanh (SOS)"
              >
                <Ionicons name="warning-outline" size={20} color={COLORS.caution} />
                <Text style={[styles.headerButtonText, styles.sosButtonText]}>Báo sự cố</Text>
              </TouchableOpacity>
            </View>
          )}
        </View>

        {loading ? (
          <View style={{ gap: 14 }}>
            <SkeletonCard height={130} />
            <SkeletonCard height={110} />
            <SkeletonCard height={100} />
          </View>
        ) : isAdmin ? (
          /* ================= QUAN TRI V4 ================= */
          <View style={{ gap: 16 }}>
            <View style={styles.bentoGrid}>
              <KpiCard label="Xe đang chạy" value={data?.xe_dang_hoat_dong ?? 0} color={COLORS.safe} icon="car-sport" />
              <KpiCard label="Camera Offline" value={priorityAlerts?.camera_offline ?? 0} color={COLORS.danger} icon="videocam-off" />
              <KpiCard label="AI chờ xác minh" value={priorityAlerts?.su_kien_ai_cho_xac_minh ?? 0} color={COLORS.caution} icon="eye" />
              <KpiCard label="Khiếu nại chờ" value={priorityAlerts?.khieu_nai_cho_xu_ly ?? 0} color="#a78bfa" icon="document-text" />
            </View>

            <View style={styles.card}>
              <Text style={styles.sectionLabel}>TỔNG QUAN ĐỘI XE & ƯU TIÊN</Text>
              <View style={styles.priorityRow}>
                <Text style={styles.priorityName}>Tổng tài xế / Tổng xe</Text>
                <Text style={[styles.priorityVal, TABULAR_NUMS]}>
                  {data?.tong_tai_xe ?? 0} TX • {data?.tong_xe ?? 0} Xe
                </Text>
              </View>
              <View style={styles.priorityRow}>
                <Text style={styles.priorityName}>Lịch chưa xác nhận (24h tới)</Text>
                <Text style={[styles.priorityVal, { color: COLORS.caution }]}>
                  {priorityAlerts?.lich_chua_xac_nhan_sap_chay ?? 0}
                </Text>
              </View>
              <View style={styles.priorityRow}>
                <Text style={styles.priorityName}>Yêu cầu đổi lịch chờ duyệt</Text>
                <Text style={[styles.priorityVal, { color: COLORS.primary }]}>
                  {priorityAlerts?.yeu_cau_doi_lich_cho_duyet ?? 0}
                </Text>
              </View>
              <View style={[styles.priorityRow, { borderBottomWidth: 0 }]}>
                <Text style={styles.priorityName}>Sự cố chờ xử lý</Text>
                <Text style={[styles.priorityVal, { color: COLORS.danger }]}>
                  {data?.bao_cao_chua_xu_ly ?? 0}
                </Text>
              </View>
            </View>
          </View>
        ) : (
          /* ================= CABIN TAI XE V4 ================= */
          <View style={{ gap: 14 }}>
            {/* HERO CARD: CHUYEN DANG CHAY + SLIDE TO COMPLETE */}
            {activeTrip && (
              <View style={styles.heroTripCard}>
                <View style={styles.cabinCardHeader}>
                  <View style={styles.liveTag}>
                    <Ionicons name="navigate-outline" size={16} color={COLORS.safe} />
                    <Text style={styles.liveTagText}>Chuyến đang chạy · #{activeTrip.id}</Text>
                  </View>
                  <Text style={[styles.plateMini, TABULAR_NUMS]}>{activeTrip.bien_so || ""}</Text>
                </View>
                <Text style={styles.heroRoute}>{activeTrip.tuyen_duong || "Đang thực hiện"}</Text>
                <Text style={styles.heroMeta}>Bắt đầu: {activeTrip.started_at || ""}</Text>
                <View style={{ marginTop: 14 }}>
                  <SlideToConfirm
                    label="Trượt để Kết thúc chuyến an toàn"
                    color={COLORS.danger}
                    icon="flag"
                    onConfirm={handleCompleteTrip}
                  />
                </View>
              </View>
            )}

            {/* TRAM XANG & TRAM DUNG NGHI GAN NHAT (GPS THAT) */}
            <NearbyRestStopsCard
              stops={nearbyStops}
              gpsReady={gpsReady}
              syncing={gpsSyncing}
              gpsError={gpsError}
              restStopsStale={restStopsStale}
              drowsyAlertBanner={drowsyAlertBanner}
              onRefreshGps={() => handleSyncGps({ preferFresh: true })}
            />

            {/* CAMERA CABIN CARD + NUT AI CAM DU PHONG */}
            <View
              style={[
                styles.cameraCard,
                isCamOffline
                  ? styles.cameraOffline
                  : isCamDegraded
                  ? styles.cameraDegraded
                  : camHealth === "ONLINE_HEALTHY" && styles.cameraHealthy,
              ]}
            >
              <View style={styles.cabinCardHeader}>
                <View style={styles.cameraHeading}>
                  <Ionicons name="videocam-outline" size={22} color={COLORS.textSecondary} />
                  <Text style={styles.cameraTitle} accessibilityRole="header">Camera cabin AI</Text>
                </View>
                <View
                  style={[
                    styles.statusPill,
                    {
                      backgroundColor: isCamOffline
                        ? COLORS.dangerDark
                        : isCamDegraded
                        ? COLORS.cautionDark
                        : camHealth === "ONLINE_HEALTHY" ? COLORS.safeDark : COLORS.surfaceElevated,
                    },
                  ]}
                >
                  <Ionicons
                    name={isCamOffline ? "cloud-offline-outline" : isCamDegraded ? "alert-circle-outline" : camHealth === "ONLINE_HEALTHY" ? "checkmark-circle-outline" : "help-circle-outline"}
                    size={16}
                    color={COLORS.textPrimary}
                  />
                  <Text style={styles.statusPillText}>
                    {isCamOffline ? "OFFLINE" : isCamDegraded ? "CHẬP CHỜN" : camHealth === "ONLINE_HEALTHY" ? "ONLINE" : "CHƯA KẾT NỐI"}
                  </Text>
                </View>
              </View>

              <Text style={styles.camBody}>
                {isCamOffline
                  ? "Chuyến đi vẫn tiếp tục ghi nhận (không tự kết thúc). Quản lý đã được thông báo; hãy kiểm tra thiết bị khi dừng xe an toàn."
                  : cameraStatus?.device_id
                  ? `Thiết bị ${cameraStatus.device_id} • ${Number(cameraStatus.fps || 0).toFixed(1)} FPS`
                  : "Chưa ghi nhận thiết bị camera trên xe phụ trách."}
              </Text>

              <TouchableOpacity
                style={[styles.aiCamBtn, isCamOffline && { backgroundColor: COLORS.dangerDark }]}
                onPress={() => setAiCamModal(true)}
                accessibilityRole="button"
              >
                <Ionicons name={Platform.OS === "web" ? "videocam-outline" : "phone-portrait-outline"} size={20} color={COLORS.textPrimary} />
                <Text style={styles.aiCamBtnText}>
                  {Platform.OS === "web" ? "Mở AI Cam dự phòng" : "Mở AI Cam dự phòng trên điện thoại"}
                </Text>
              </TouchableOpacity>
            </View>

            {/* BENTO 2 COT: XE PHU TRACH & FACE 128D */}
            <View style={styles.bentoGrid}>
              <View style={styles.cabinTile}>
                <View style={styles.tileIcon}>
                  <Ionicons name="bus-outline" size={22} color={COLORS.info} />
                </View>
                <Text style={styles.bentoLabel}>Xe phụ trách</Text>
                <Text style={[styles.bentoBig, TABULAR_NUMS]}>{data?.bien_so || "Chưa gán"}</Text>
                <Text style={styles.bentoSub} numberOfLines={2}>
                  {data?.tuyen_duong || "Chưa có tuyến"}
                </Text>
              </View>

              <View style={styles.cabinTile}>
                <View style={styles.tileIcon}>
                  <Ionicons
                    name={faceStatus?.da_dang_ky ? "checkmark-circle-outline" : "alert-circle-outline"}
                    size={22}
                    color={faceStatus?.da_dang_ky ? COLORS.safe : COLORS.caution}
                  />
                </View>
                <Text style={styles.bentoLabel}>Khuôn mặt</Text>
                <Text style={styles.bentoBig}>
                  {faceStatus?.da_dang_ky ? "Đã xác thực" : "Chưa có"}
                </Text>
                <Text style={[styles.bentoSub, TABULAR_NUMS]}>
                  {faceStatus?.da_dang_ky
                    ? `${faceStatus.so_mau} mẫu trên Supabase`
                    : "Liên hệ Quản lý đăng ký"}
                </Text>
              </View>
            </View>
          </View>
        )}
      </ScrollView>

      {/* FULL-SCREEN AI CAM DU PHONG */}
      <Modal visible={aiCamModal} animationType="slide" onRequestClose={() => setAiCamModal(false)}>
        <SafeAreaView style={{ flex: 1, backgroundColor: COLORS.bgCanvas }} edges={["top", "left", "right", "bottom"]}>
          <TouchableOpacity style={styles.closeCamBtn} onPress={() => setAiCamModal(false)}>
            <Ionicons name="arrow-back" size={20} color="#fff" />
            <Text style={{ color: "#fff", fontWeight: "700", fontSize: 13 }}>Quay lại Cabin</Text>
          </TouchableOpacity>
          <MonitorScreen nearestStop={nearbyStops[0] ?? null} />
        </SafeAreaView>
      </Modal>

      {/* BOTTOM SHEET THONG BAO */}
      <BottomSheet
        visible={notiSheet}
        title={`Thông báo (${notifications.length})`}
        subtitle="Thông báo phân công lịch, camera, vi phạm & kết quả khiếu nại."
        onClose={() => setNotiSheet(false)}
      >
        {notifications.length === 0 ? (
          <View style={styles.emptySheet}>
            <Ionicons name="notifications-outline" size={30} color={COLORS.textMuted} />
            <Text style={styles.notiTime}>Chưa có thông báo nào.</Text>
          </View>
        ) : (
          <View style={{ gap: 10 }}>
            {notifications.map((n, idx) => (
              <View key={String(n.id || idx)} style={[styles.notiItem, !n.da_doc && styles.notiUnread]}>
                <Ionicons
                  name={n.da_doc ? "checkmark-circle-outline" : "notifications-outline"}
                  size={20}
                  color={n.da_doc ? COLORS.safe : COLORS.info}
                />
                <View style={styles.notiMessage}>
                  <Text style={[styles.notiStatus, n.da_doc && styles.notiRead]}>
                    {n.da_doc ? "Đã đọc" : "Chưa đọc"}
                  </Text>
                  <Text style={styles.notiText}>{n.noi_dung}</Text>
                  <Text style={styles.notiTime}>{n.thoi_gian || n.created_at || ""}</Text>
                </View>
              </View>
            ))}
          </View>
        )}
      </BottomSheet>

      {/* BOTTOM SHEET BAO SU CO NHANH */}
      <BottomSheet
        visible={sosSheet}
        title="Báo cáo sự cố nhanh"
        subtitle="Chỉ thao tác khi xe đã dừng hẳn ở vị trí an toàn."
        onClose={() => setSosSheet(false)}
      >
        <Text style={styles.fieldLabel}>Tiêu đề sự cố</Text>
        <TextInput
          style={styles.input}
          accessibilityLabel="Tiêu đề sự cố"
          placeholder="Tiêu đề sự cố (vd: Hỏng lốp, lỗi camera...)"
          placeholderTextColor={COLORS.textMuted}
          value={sosTitle}
          onChangeText={setSosTitle}
        />
        <Text style={[styles.fieldLabel, styles.sosMessageLabel]}>Nội dung sự cố</Text>
        <TextInput
          style={[styles.input, styles.sosMessage]}
          accessibilityLabel="Nội dung sự cố"
          placeholder="Mô tả chi tiết tình huống..."
          placeholderTextColor={COLORS.textMuted}
          multiline
          value={sosContent}
          onChangeText={setSosContent}
        />
        <TouchableOpacity style={styles.sosSubmitBtn} onPress={handleSubmitSos} accessibilityRole="button">
          <Ionicons name="send-outline" size={18} color={COLORS.textPrimary} />
          <Text style={styles.aiCamBtnText}>Gửi báo cáo sự cố</Text>
        </TouchableOpacity>
      </BottomSheet>
    </View>
  );
}

function KpiCard({ label, value, color, icon }) {
  return (
    <View style={styles.bentoCard}>
      <Ionicons name={icon} size={22} color={color} />
      <Text style={[styles.kpiValue, TABULAR_NUMS, { color }]}>{value}</Text>
      <Text style={styles.bentoSub}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: COLORS.bgCanvas },
  container: { flex: 1 },
  content: { paddingHorizontal: 18, paddingTop: 14, paddingBottom: 36 },
  cabinContent: { alignSelf: "center", width: "100%", maxWidth: 680, paddingHorizontal: 16, paddingTop: 20 },
  headerRow: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: 18 },
  cabinHeader: { flexDirection: "column", alignItems: "stretch", gap: 14 },
  headerIdentity: { flexGrow: 1, flexShrink: 1, minWidth: 0 },
  greeting: { color: COLORS.textPrimary, fontSize: 21, fontWeight: "800", letterSpacing: -0.3 },
  cabinTitle: { color: COLORS.textPrimary, ...TYPOGRAPHY.pageTitle },
  cabinGreeting: { color: COLORS.textSecondary, fontSize: 16, lineHeight: 24, marginTop: 2 },
  rolePill: {
    flexDirection: "row",
    alignItems: "center",
    alignSelf: "flex-start",
    gap: 6,
    marginTop: 6,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: RADIUS.pill,
    backgroundColor: COLORS.primaryTint,
  },
  roleDot: { width: 7, height: 7, borderRadius: 4, backgroundColor: COLORS.primary },
  rolePillText: { color: COLORS.primary, fontSize: 11.5, fontWeight: "700" },
  headerActions: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  headerButton: {
    flexGrow: 1,
    flexBasis: 128,
    minHeight: 52,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.surfaceCard,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    flexDirection: "row",
    gap: 8,
    justifyContent: "center",
    alignItems: "center",
  },
  headerButtonText: { color: COLORS.textPrimary, fontSize: 14, lineHeight: 20, fontWeight: "700", flexShrink: 1 },
  sosButton: { backgroundColor: COLORS.cautionTint, borderColor: COLORS.caution },
  sosButtonText: { color: COLORS.caution },
  badgeDot: {
    minWidth: 20,
    minHeight: 20,
    borderRadius: RADIUS.pill,
    backgroundColor: COLORS.dangerDark,
    justifyContent: "center",
    alignItems: "center",
    paddingHorizontal: 4,
  },
  badgeDotText: { ...TABULAR_NUMS, color: COLORS.textPrimary, fontSize: 12, lineHeight: 18, fontWeight: "800" },
  heroTripCard: {
    backgroundColor: COLORS.surfaceElevated,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    borderStartWidth: 3,
    borderStartColor: COLORS.safe,
    padding: 16,
  },
  liveTag: { flexDirection: "row", alignItems: "center", gap: 6, flexShrink: 1 },
  liveTagText: { ...TABULAR_NUMS, color: COLORS.safe, fontSize: 14, lineHeight: 20, fontWeight: "700", flexShrink: 1 },
  plateMini: { color: COLORS.textPrimary, fontSize: 14, lineHeight: 20, fontWeight: "700" },
  heroRoute: { color: COLORS.textPrimary, fontSize: 22, lineHeight: 30, fontWeight: "800", marginTop: 8 },
  heroMeta: { ...TABULAR_NUMS, color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, marginTop: 4 },
  card: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    padding: 18,
  },
  cabinCardHeader: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8 },
  sectionLabel: { color: COLORS.textSecondary, fontSize: 11, fontWeight: "800", letterSpacing: 0.8 },
  cameraCard: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    padding: 16,
  },
  cameraOffline: { borderColor: COLORS.danger },
  cameraDegraded: { borderColor: COLORS.caution },
  cameraHealthy: { borderColor: COLORS.safe },
  cameraHeading: { flexDirection: "row", alignItems: "center", gap: 8, flexShrink: 1 },
  cameraTitle: { color: COLORS.textPrimary, fontSize: 18, lineHeight: 26, fontWeight: "700", flexShrink: 1 },
  statusPill: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: RADIUS.pill,
  },
  statusPillText: { color: COLORS.textPrimary, fontSize: 12, lineHeight: 18, fontWeight: "800", flexShrink: 1 },
  camBody: { ...TABULAR_NUMS, color: COLORS.textSecondary, fontSize: 14, marginTop: 10, lineHeight: 20 },
  aiCamBtn: {
    marginTop: 14,
    minHeight: 48,
    padding: 12,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.primaryDark,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
  },
  aiCamBtnText: { color: COLORS.textPrimary, fontSize: 14, lineHeight: 20, fontWeight: "700", textAlign: "center", flexShrink: 1 },
  bentoGrid: { flexDirection: "row", flexWrap: "wrap", gap: 12 },
  bentoCard: {
    width: "48%",
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    padding: 16,
  },
  cabinTile: {
    flexGrow: 1,
    flexBasis: 136,
    minWidth: 0,
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    padding: 14,
  },
  tileIcon: {
    width: 40,
    height: 40,
    borderRadius: RADIUS.input,
    backgroundColor: COLORS.surfaceElevated,
    alignItems: "center",
    justifyContent: "center",
  },
  bentoLabel: { color: COLORS.textMuted, fontSize: 14, lineHeight: 20, fontWeight: "700", marginTop: 8 },
  bentoBig: { color: COLORS.textPrimary, fontSize: 18, lineHeight: 26, fontWeight: "800", marginTop: 2 },
  bentoSub: { color: COLORS.textSecondary, fontSize: 12, marginTop: 4, lineHeight: 17 },
  kpiValue: { fontSize: 30, fontWeight: "900", marginTop: 8 },
  priorityRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingVertical: 11,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.borderSubtle,
  },
  priorityName: { color: COLORS.textSecondary, fontSize: 13.5 },
  priorityVal: { color: COLORS.textPrimary, fontSize: 14, fontWeight: "800" },
  closeCamBtn: {
    minHeight: 48,
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    paddingTop: 14,
    paddingBottom: 12,
    paddingHorizontal: 18,
    backgroundColor: COLORS.surfaceElevated,
  },
  emptySheet: { alignItems: "center", gap: 6, padding: 18, backgroundColor: COLORS.bgCanvas, borderRadius: RADIUS.card },
  notiItem: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 10,
    backgroundColor: COLORS.bgCanvas,
    borderRadius: RADIUS.input,
    padding: 12,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
  },
  notiUnread: { borderStartWidth: 3, borderStartColor: COLORS.primary },
  notiMessage: { flex: 1, minWidth: 0, gap: 4 },
  notiStatus: { color: COLORS.info, fontSize: 12, lineHeight: 18, fontWeight: "700" },
  notiRead: { color: COLORS.safe },
  notiText: { color: COLORS.textPrimary, fontSize: 16, lineHeight: 24 },
  notiTime: { ...TABULAR_NUMS, color: COLORS.textMuted, fontSize: 14, lineHeight: 20, marginTop: 5 },
  fieldLabel: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, fontWeight: "700", marginBottom: 6 },
  sosMessageLabel: { marginTop: 12 },
  sosMessage: { minHeight: 96, textAlignVertical: "top" },
  input: {
    backgroundColor: COLORS.surfaceElevated,
    color: COLORS.textPrimary,
    borderRadius: RADIUS.input,
    borderWidth: 1,
    borderColor: COLORS.borderControl,
    minHeight: 48,
    padding: 14,
    fontSize: 16,
    lineHeight: 24,
  },
  sosSubmitBtn: {
    marginTop: 14,
    minHeight: 52,
    padding: 12,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.cautionDark,
    flexDirection: "row",
    gap: 8,
    justifyContent: "center",
    alignItems: "center",
  },
});
