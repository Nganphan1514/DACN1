import React, { useEffect, useRef, useState } from "react";
import {
  Platform,
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  View,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { useCameraPermissions } from "expo-camera";
import MonitorCamera from "../components/MonitorCamera";
import { apiRequest, getApiBaseUrl } from "../config/api";
import { useAuth } from "../context/AuthContext";
import {
  stopAllAlerts,
  triggerAlertnessCheckPrompt,
  triggerCameraObstructedAlert,
  triggerDistractionAlert,
  triggerDrowsyAlarm,
  triggerFatigueAlert,
  triggerNetworkLostAlert,
  triggerNetworkRestoredAlert,
  triggerSpeakerSelfTest,
} from "../services/alertAudioService";
import { openNavigationToStop } from "../services/locationService";
import {
  createOfflineEvent,
  enqueueOfflineEvent,
  flushOfflineOutbox,
  loadOutboxEvents,
} from "../services/mobileOutboxService";
import {
  createOfflineMonitorEngine,
  isTemporaryServerFailure,
} from "../services/offlineMonitorEngine";
import { Text } from "../theme/Typography";
import { COLORS, RADIUS, TABULAR_NUMS, TYPOGRAPHY } from "../theme/tokens";

const VOICE_COOLDOWN_MS = 6000;
const OFFLINE_DROWSY_ALARM_COOLDOWN_MS = 4000;
const OFFLINE_RECONNECT_PROBE_MS = 8000;
const IOS_FRAME_PIXEL_LIMIT = 4_000_000;

function getStatusColor(status) {
  if (status === "BUON NGU" || status === "KHONG PHAN HOI") return "#ef4444";
  if (status === "CAMERA BI CHE") return "#f59e0b";
  if (status === "MET MOI") return "#f97316";
  if (status === "KIEM TRA TINH TAO") return COLORS.caution;
  if (status === "MAT TAP TRUNG") return "#eab308";
  if (status === "TINH TAO") return "#22c55e";
  return "#94a3b8";
}

export default function MonitorScreen({ nearestStop = null }) {
  const { user } = useAuth();
  const [permission, requestPermission] = useCameraPermissions();
  const cameraRef = useRef(null);
  const runningRef = useRef(false);
  const sessionIdRef = useRef(0);
  const lastVoiceRef = useRef(0);
  const lastProbeRef = useRef(0);
  const nearestStopRef = useRef(nearestStop);
  const offlineEngineRef = useRef(createOfflineMonitorEngine());

  const [monitoring, setMonitoring] = useState(false);
  const [webCameraReady, setWebCameraReady] = useState(false);
  const [speakerHint, setSpeakerHint] = useState("");
  const [isOfflineMode, setIsOfflineMode] = useState(false);
  const [checkActive, setCheckActive] = useState(false);
  const [countdownSec, setCountdownSec] = useState(0);
  const [pendingOutboxCount, setPendingOutboxCount] = useState(0);
  const [result, setResult] = useState({
    status: "SAN SANG",
    fatigue_score: 0,
    ear: 0,
    mar: 0,
    pitch: 0,
    yaw: 0,
    reasons: [],
  });
  const [errorMsg, setErrorMsg] = useState("");

  const driverId = user?.tai_xe_id || user?.id;

  async function refreshOutboxCount() {
    const apiBaseUrl = await getApiBaseUrl();
    const items = await loadOutboxEvents(AsyncStorage, { taiXeId: driverId, apiBaseUrl });
    setPendingOutboxCount(items.length);
    return items.length;
  }

  async function trySyncOutbox({ announce = false } = {}) {
    try {
      const apiBaseUrl = await getApiBaseUrl();
      const outcome = await flushOfflineOutbox({
        apiRequestFn: apiRequest,
        storage: AsyncStorage,
        taiXeId: driverId,
        apiBaseUrl,
      });
      setPendingOutboxCount(outcome.remaining);
      if (announce && outcome.ok) {
        triggerNetworkRestoredAlert(outcome.synced);
      }
      return outcome;
    } catch (_e) {
      return { synced: 0, remaining: pendingOutboxCount, ok: false };
    }
  }

  useEffect(() => {
    let active = true;
    refreshOutboxCount().then((count) => {
      if (active && count > 0) {
        trySyncOutbox({ announce: false });
      }
    });
    return () => {
      active = false;
      runningRef.current = false;
      sessionIdRef.current += 1;
      stopAllAlerts();
    };
  }, []);

  useEffect(() => {
    nearestStopRef.current = nearestStop;
  }, [nearestStop]);

  function triggerOnlineFeedback(status) {
    const now = Date.now();
    if (now - lastVoiceRef.current < VOICE_COOLDOWN_MS) return;

    if (status === "BUON NGU") {
      triggerDrowsyAlarm({ nearestStop: nearestStopRef.current, offline: false });
      lastVoiceRef.current = now;
    } else if (status === "MAT TAP TRUNG") {
      triggerDistractionAlert();
      lastVoiceRef.current = now;
    } else if (status === "MET MOI") {
      triggerFatigueAlert();
      lastVoiceRef.current = now;
    }
  }

  async function handleOfflineFrame(base64Photo) {
    const now = Date.now();
    const offlineRes = offlineEngineRef.current.analyzeOfflineFrame(base64Photo, now);
    setResult(offlineRes);
    setCheckActive(offlineRes.checkActive);
    setCountdownSec(offlineRes.countdownSec);

    if (offlineRes.shouldPromptCheck) {
      triggerAlertnessCheckPrompt();
      lastVoiceRef.current = now;
    } else if (offlineRes.shouldAlarmDrowsy) {
      if (now - lastVoiceRef.current >= OFFLINE_DROWSY_ALARM_COOLDOWN_MS) {
        triggerDrowsyAlarm({ nearestStop: nearestStopRef.current, offline: true });
        lastVoiceRef.current = now;
      }
    } else if (offlineRes.cameraObstructed) {
      if (now - lastVoiceRef.current >= VOICE_COOLDOWN_MS) {
        triggerCameraObstructedAlert();
        lastVoiceRef.current = now;
      }
    }

    if (offlineRes.shouldEnqueueEvent) {
      const apiBaseUrl = await getApiBaseUrl();
      const ev = createOfflineEvent({
        taiXeId: driverId,
        type: offlineRes.eventType || "OFFLINE_UNRESPONSIVE",
        riskScore: offlineRes.risk_score ?? 9,
        reasons: offlineRes.reasons,
      });
      const updated = await enqueueOfflineEvent(ev, AsyncStorage, {
        taiXeId: driverId,
        apiBaseUrl,
      });
      setPendingOutboxCount(updated.length);
    }
  }

  function handleConfirmAwake() {
    stopAllAlerts();
    const res = offlineEngineRef.current.confirmDriverAwake(Date.now());
    setCheckActive(false);
    setCountdownSec(0);
    setResult((prev) => ({
      ...prev,
      status: res.status,
      fatigue_score: res.fatigue_score,
      reasons: res.reasons,
    }));
  }

  async function loopAnalyze(mySession) {
    while (runningRef.current && sessionIdRef.current === mySession) {
      const start = Date.now();
      try {
        if (cameraRef.current) {
          const photo = await cameraRef.current.takePictureAsync({
            base64: true,
            quality: 0.35,
            skipProcessing: true,
          });

          if (!runningRef.current || sessionIdRef.current !== mySession) break;

          if (Platform.OS === "ios" && photo?.width * photo?.height >= IOS_FRAME_PIXEL_LIMIT) {
            setErrorMsg("Khung hình camera vượt giới hạn 4 triệu pixel.");
          } else if (photo?.base64) {
            const engineState = offlineEngineRef.current.getState();
            const shouldTryServer =
              !engineState.offline ||
              start - lastProbeRef.current >= OFFLINE_RECONNECT_PROBE_MS;

            let serverSucceeded = false;

            if (shouldTryServer) {
              lastProbeRef.current = start;
              const res = await apiRequest("/api/ai/analyze-frame", {
                method: "POST",
                body: JSON.stringify({
                  tai_xe_id: driverId,
                  image: photo.base64.startsWith("data:")
                    ? photo.base64
                    : `data:image/jpeg;base64,${photo.base64}`,
                }),
                timeoutMs: engineState.offline ? 4500 : 8000,
              });

              if (!runningRef.current || sessionIdRef.current !== mySession) break;

              if (res.data?.success && res.data.data) {
                serverSucceeded = true;
                const { transitionedToOnline } =
                  offlineEngineRef.current.recordOnlineSuccess(Date.now());
                setIsOfflineMode(false);
                setCheckActive(false);
                setCountdownSec(0);
                setErrorMsg("");

                const d = res.data.data;
                setResult(d);
                triggerOnlineFeedback(d.status);

                if (transitionedToOnline) {
                  trySyncOutbox({ announce: true });
                }
              } else if (isTemporaryServerFailure(res.status)) {
                const { enteredOffline, offline } =
                  offlineEngineRef.current.recordNetworkFailure(Date.now());
                setIsOfflineMode(offline);
                if (enteredOffline) {
                  triggerNetworkLostAlert();
                }
                setErrorMsg(
                  offline
                    ? `Dịch vụ AI tạm gián đoạn (HTTP ${res.status}) — đang chạy NGOẠI TUYẾN dự phòng.`
                    : res.data?.message || `Máy chủ AI tạm gián đoạn (HTTP ${res.status}). Đang thử lại...`
                );
              } else {
                setErrorMsg(res.data?.message || "Lỗi phân tích khung hình.");
              }
            }

            if (!serverSucceeded && offlineEngineRef.current.getState().offline) {
              await handleOfflineFrame(photo.base64);
            }
          }
        }
      } catch (_e) {
        if (runningRef.current && sessionIdRef.current === mySession) {
          const { enteredOffline, offline } =
            offlineEngineRef.current.recordNetworkFailure(Date.now());
          setIsOfflineMode(offline);
          if (enteredOffline) {
            triggerNetworkLostAlert();
          }
          setErrorMsg(
            offline
              ? "Mất mạng — đang chạy chế độ NGOẠI TUYẾN dự phòng."
              : "Mất kết nối tới máy chủ AI. Đang thử lại..."
          );
        }
      }

      const elapsed = Date.now() - start;
      const waitMs = Math.max(200, 750 - elapsed);
      await new Promise((r) => setTimeout(r, waitMs));
    }
  }

  async function toggleMonitoring() {
    if (monitoring) {
      runningRef.current = false;
      sessionIdRef.current += 1;
      setMonitoring(false);
      setCheckActive(false);
      setCountdownSec(0);
      stopAllAlerts();
      offlineEngineRef.current.reset(Date.now());
      setIsOfflineMode(false);
      apiRequest("/api/ai/reset-monitor", {
        method: "POST",
        body: JSON.stringify({ tai_xe_id: driverId }),
      }).catch(() => {});
      setResult((prev) => ({ ...prev, status: "TAM DUNG", reasons: [] }));
    } else {
      setErrorMsg("");
      offlineEngineRef.current.reset(Date.now());
      lastProbeRef.current = 0;
      sessionIdRef.current += 1;
      const mySession = sessionIdRef.current;
      runningRef.current = true;
      setMonitoring(true);
      loopAnalyze(mySession);
    }
  }

  if (!permission) {
    return <View style={styles.container} />;
  }

  if (!permission.granted) {
    return (
      <ScrollView style={styles.container} contentContainerStyle={styles.centerBox}>
        <View style={styles.permissionCard}>
          <Ionicons name="videocam-outline" size={32} color={COLORS.info} />
          <Text style={styles.title} accessibilityRole="header">Cần quyền camera</Text>
          <Text style={styles.sub}>
            Chế độ giám sát dự phòng cần mở camera trước điện thoại để phát hiện buồn ngủ khi camera trên xe gặp sự cố (hỗ trợ cả chế độ ngoại tuyến khi mất mạng).
          </Text>
          <TouchableOpacity style={styles.startBtn} onPress={requestPermission} accessibilityRole="button">
            <Text style={styles.btnText}>Cấp quyền camera</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>
    );
  }

  const statusColor = getStatusColor(result.status);
  const fatiguePct = Math.max(0, Math.min(100, Number(result.fatigue_score || 0)));
  const startDisabled = Platform.OS === "web" && !monitoring && !webCameraReady;

  return (
    <View style={styles.container}>
      <View style={styles.headerRow}>
        <Text style={styles.title} accessibilityRole="header">Giám sát AI dự phòng</Text>
        <View style={styles.headerActions}>
          <View
            style={[
              styles.modeBadge,
              isOfflineMode ? styles.modeBadgeOffline : styles.modeBadgeOnline,
            ]}
          >
            <Ionicons
              name={isOfflineMode ? "cloud-offline-outline" : "cloud-done-outline"}
              size={16}
              color={COLORS.textPrimary}
            />
            <Text style={styles.modeBadgeText}>
              {isOfflineMode ? "OFFLINE" : "ONLINE"}
            </Text>
          </View>
          <TouchableOpacity
            style={styles.testAudioBtn}
            onPress={async () => {
              const spoken = await triggerSpeakerSelfTest();
              if (Platform.OS === "web") {
                setSpeakerHint(spoken ? "" : "Chưa phát được giọng tiếng Việt. Hãy kiểm tra quyền phát âm thanh của trình duyệt.");
              }
            }}
            accessibilityRole="button"
          >
            <Ionicons name="volume-high-outline" size={18} color={COLORS.info} />
            <Text style={styles.testAudioText}>Thử loa</Text>
          </TouchableOpacity>
        </View>
        {speakerHint ? <Text accessibilityLiveRegion="polite" style={styles.sub}>{speakerHint}</Text> : null}
      </View>

      <ScrollView style={styles.body} contentContainerStyle={styles.content} removeClippedSubviews={false}>
        <MonitorCamera
          cameraRef={cameraRef}
          cameraStyle={styles.camera}
          monitoring={monitoring}
          onReadyChange={setWebCameraReady}
          style={[styles.cameraWrap, { borderColor: statusColor }]}
        >
          <View style={[styles.statusPill, { borderColor: statusColor }]}>
            <Ionicons name="pulse-outline" size={18} color={statusColor} />
            <Text style={[styles.statusPillText, { color: statusColor }]}>
              {isOfflineMode ? `${result.status} (OFFLINE)` : result.status}
            </Text>
          </View>

          {checkActive ? (
            <View style={styles.offlineCheckOverlay}>
              <Text style={styles.offlineCheckTitle}>
                ⚠️ KIỂM TRA TỈNH TÁO NGOẠI TUYẾN
              </Text>
              <Text style={styles.offlineCheckSub}>
                {countdownSec > 0
                  ? `Bấm xác nhận trong ${countdownSec} giây để tắt cảnh báo buồn ngủ`
                  : "KHÔNG CÓ PHẢN HỒI! HÃY DỪNG XE NGHỈ NGƠI NGAY!"}
              </Text>
              <TouchableOpacity
                style={styles.confirmAwakeBtn}
                onPress={handleConfirmAwake}
                accessibilityRole="button"
              >
                <Text style={styles.confirmAwakeText}>✋ TÔI ĐANG TỈNH TÁO</Text>
              </TouchableOpacity>
            </View>
          ) : null}
        </MonitorCamera>

        {/* FATIGUE BAR */}
        <View style={styles.panel}>
          {!isOfflineMode ? (
            <>
              <View style={styles.rowBetween}>
                <Text style={styles.label}>Mức độ mệt mỏi</Text>
                <Text style={[styles.pctText, { color: statusColor }]}>
                  {fatiguePct.toFixed(0)}%
                </Text>
              </View>
              <View
                style={styles.barTrack}
                accessibilityRole="progressbar"
                accessibilityLabel="Mức độ mệt mỏi"
                accessibilityValue={{ text: `${fatiguePct.toFixed(0)} phần trăm` }}
                  aria-valuetext={`${fatiguePct.toFixed(0)} phần trăm`}
              >
                <View style={[styles.barFill, { width: `${fatiguePct}%`, backgroundColor: statusColor }]} />
              </View>
            </>
          ) : null}

          <Text style={styles.metrics}>
            {isOfflineMode
              ? "Chế độ ngoại tuyến: Giám sát camera cục bộ + còi/giọng nói + kiểm tra tỉnh táo định kỳ"
              : `EAR: ${Number(result.ear || 0).toFixed(4)} • MAR: ${Number(result.mar || 0).toFixed(2)} • Pitch: ${Number(result.pitch || 0).toFixed(1)}° • Yaw: ${Number(result.yaw || 0).toFixed(1)}°`}
          </Text>

          {result.reasons && result.reasons.length > 0 ? (
            <Text style={[styles.reasons, { color: statusColor }]}>
              Lý do: {result.reasons.join(", ")}
            </Text>
          ) : null}

          {errorMsg ? <Text style={styles.err} accessibilityRole="alert">{errorMsg}</Text> : null}
        </View>

        {pendingOutboxCount > 0 ? (
          <View style={styles.outboxBanner}>
            <Text style={styles.outboxText}>
              📦 Đang lưu tạm {pendingOutboxCount} cảnh báo ngoại tuyến
            </Text>
            <TouchableOpacity
              style={styles.syncNowBtn}
              onPress={() => trySyncOutbox({ announce: true })}
              accessibilityRole="button"
            >
              <Text style={styles.syncNowText}>Đồng bộ</Text>
            </TouchableOpacity>
          </View>
        ) : null}

        {nearestStop ? (
          <TouchableOpacity
            style={styles.restShortcutBtn}
            onPress={() => openNavigationToStop(nearestStop)}
            accessibilityRole="button"
          >
            <Ionicons name="navigate-outline" size={20} color={COLORS.caution} />
            <Text style={styles.restShortcutText}>
              Chỉ đường đến điểm nghỉ gần nhất: {nearestStop.name} ({nearestStop.distance_km} km)
            </Text>
          </TouchableOpacity>
        ) : null}
      </ScrollView>

      <View style={styles.actions}>
        <TouchableOpacity
          style={[styles.startBtn, monitoring && styles.stopBtn, startDisabled && styles.startBtnDisabled]}
          onPress={toggleMonitoring}
          disabled={startDisabled}
          accessibilityRole="button"
        >
          <Ionicons name={monitoring ? "pause-outline" : "play-outline"} size={20} color={COLORS.textPrimary} />
          <Text style={styles.btnText}>
            {monitoring ? "Tạm dừng giám sát" : "Bắt đầu giám sát dự phòng"}
          </Text>
        </TouchableOpacity>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bgCanvas },
  body: { flex: 1 },
  content: { paddingHorizontal: 16, paddingBottom: 12, gap: 10 },
  centerBox: { flexGrow: 1, justifyContent: "center", padding: 16 },
  permissionCard: {
    alignSelf: "center", width: "100%", maxWidth: 440, alignItems: "center", gap: 12,
    padding: 20, backgroundColor: COLORS.surfaceCard, borderRadius: RADIUS.card,
    borderWidth: 1, borderColor: COLORS.borderElevated,
  },
  headerRow: { paddingHorizontal: 16, paddingTop: 12, paddingBottom: 10, gap: 6 },
  title: { color: COLORS.textPrimary, ...TYPOGRAPHY.sectionTitle },
  sub: { color: COLORS.textSecondary, ...TYPOGRAPHY.body, textAlign: "center" },
  headerActions: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: 8 },
  modeBadge: {
    flexDirection: "row", alignItems: "center", gap: 6, paddingHorizontal: 10,
    paddingVertical: 5, borderRadius: RADIUS.pill,
  },
  modeBadgeOnline: { backgroundColor: COLORS.safeDark },
  modeBadgeOffline: { backgroundColor: COLORS.cautionDark },
  modeBadgeText: { color: COLORS.textPrimary, ...TYPOGRAPHY.badge, fontWeight: "800" },
  testAudioBtn: {
    minHeight: 48, flexDirection: "row", alignItems: "center", gap: 6,
    backgroundColor: COLORS.surfaceElevated, borderWidth: 1, borderColor: COLORS.borderControl,
    borderRadius: RADIUS.button, paddingHorizontal: 12, paddingVertical: 6,
  },
  testAudioText: { color: COLORS.textPrimary, ...TYPOGRAPHY.control },
  cameraWrap: {
    minHeight: 240, backgroundColor: COLORS.surfaceCard, borderRadius: RADIUS.card,
    borderWidth: 2, overflow: "hidden",
  },
  camera: { flex: 1 },
  statusPill: {
    position: "absolute", top: 8, left: 8, right: 8, alignSelf: "flex-start",
    flexDirection: "row", alignItems: "center", gap: 8, backgroundColor: COLORS.surfaceCard,
    paddingHorizontal: 10, paddingVertical: 5, borderWidth: 1, borderRadius: RADIUS.pill,
  },
  statusPillText: { ...TYPOGRAPHY.control, flexShrink: 1 },
  offlineCheckOverlay: {
    position: "absolute", left: 8, right: 8, bottom: 8, padding: 12, gap: 6,
    backgroundColor: COLORS.surfaceCard, borderRadius: RADIUS.input,
    borderWidth: 2, borderColor: COLORS.caution, alignItems: "center",
  },
  offlineCheckTitle: { color: COLORS.caution, ...TYPOGRAPHY.control, textAlign: "center" },
  offlineCheckSub: { color: COLORS.textPrimary, ...TYPOGRAPHY.body, textAlign: "center" },
  confirmAwakeBtn: {
    width: "100%", minHeight: 48, backgroundColor: COLORS.safeDark,
    borderRadius: RADIUS.button, padding: 8, alignItems: "center", justifyContent: "center",
  },
  confirmAwakeText: { color: COLORS.textPrimary, ...TYPOGRAPHY.control, textAlign: "center" },
  panel: {
    backgroundColor: COLORS.surfaceCard, borderRadius: RADIUS.card, padding: 12, gap: 8,
    borderWidth: 1, borderColor: COLORS.borderElevated,
  },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 },
  label: { color: COLORS.textSecondary, ...TYPOGRAPHY.control, flexShrink: 1 },
  pctText: { ...TABULAR_NUMS, ...TYPOGRAPHY.sectionTitle },
  barTrack: { height: 8, backgroundColor: COLORS.surfaceElevated, borderRadius: RADIUS.pill, overflow: "hidden" },
  barFill: { height: "100%", borderRadius: RADIUS.pill },
  metrics: { ...TABULAR_NUMS, ...TYPOGRAPHY.body, color: COLORS.textSecondary },
  reasons: { ...TYPOGRAPHY.control },
  err: { color: COLORS.danger, ...TYPOGRAPHY.body },
  outboxBanner: {
    flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8,
    backgroundColor: COLORS.surfaceElevated, borderRadius: RADIUS.input,
    padding: 10, borderWidth: 1, borderColor: COLORS.borderControl,
  },
  outboxText: { ...TABULAR_NUMS, ...TYPOGRAPHY.control, color: COLORS.caution, flex: 1 },
  syncNowBtn: {
    minHeight: 48, justifyContent: "center", backgroundColor: COLORS.primaryDark,
    paddingHorizontal: 12, paddingVertical: 6, borderRadius: RADIUS.button,
  },
  syncNowText: { color: COLORS.textPrimary, ...TYPOGRAPHY.control },
  actions: { paddingHorizontal: 16, paddingVertical: 8, borderTopWidth: 1, borderTopColor: COLORS.borderSubtle },
  startBtn: {
    minHeight: 48, flexDirection: "row", gap: 8, alignItems: "center", justifyContent: "center",
    backgroundColor: COLORS.primaryDark, borderRadius: RADIUS.button, paddingHorizontal: 14, paddingVertical: 10,
  },
  stopBtn: { backgroundColor: COLORS.dangerDark },
  startBtnDisabled: { opacity: 0.55 },
  btnText: { ...TYPOGRAPHY.control, color: COLORS.textPrimary, fontWeight: "700", flexShrink: 1, textAlign: "center" },
  restShortcutBtn: {
    minHeight: 48, flexDirection: "row", alignItems: "center", gap: 8, padding: 10,
    backgroundColor: COLORS.cautionTint, borderColor: COLORS.caution, borderWidth: 1, borderRadius: RADIUS.button,
  },
  restShortcutText: { ...TABULAR_NUMS, ...TYPOGRAPHY.body, color: COLORS.caution, flex: 1 },
});
