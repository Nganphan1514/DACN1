import React, { useEffect, useRef, useState } from "react";
import {
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { CameraView, useCameraPermissions } from "expo-camera";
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
import { openNavigationToStop, syncDriverGpsToServer } from "../services/locationService";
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

const VOICE_COOLDOWN_MS = 6000;
const OFFLINE_DROWSY_ALARM_COOLDOWN_MS = 4000;
const OFFLINE_RECONNECT_PROBE_MS = 8000;

function getStatusColor(status) {
  if (status === "BUON NGU" || status === "KHONG PHAN HOI") return "#ef4444";
  if (status === "CAMERA BI CHE") return "#f59e0b";
  if (status === "MET MOI") return "#f97316";
  if (status === "MAT TAP TRUNG") return "#eab308";
  if (status === "TINH TAO") return "#22c55e";
  return "#94a3b8";
}

export default function MonitorScreen() {
  const { user } = useAuth();
  const [permission, requestPermission] = useCameraPermissions();
  const cameraRef = useRef(null);
  const runningRef = useRef(false);
  const sessionIdRef = useRef(0);
  const lastVoiceRef = useRef(0);
  const lastProbeRef = useRef(0);
  const nearestStopRef = useRef(null);
  const offlineEngineRef = useRef(createOfflineMonitorEngine());

  const [monitoring, setMonitoring] = useState(false);
  const [isOfflineMode, setIsOfflineMode] = useState(false);
  const [checkActive, setCheckActive] = useState(false);
  const [countdownSec, setCountdownSec] = useState(0);
  const [pendingOutboxCount, setPendingOutboxCount] = useState(0);
  const [nearestStop, setNearestStop] = useState(null);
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
    syncDriverGpsToServer().then((res) => {
      if (active && res.ok && res.data?.nearest_stop) {
        nearestStopRef.current = res.data.nearest_stop;
        setNearestStop(res.data.nearest_stop);
      }
    });
    return () => {
      active = false;
      runningRef.current = false;
      sessionIdRef.current += 1;
      stopAllAlerts();
    };
  }, []);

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

          if (photo?.base64) {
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
                  image: `data:image/jpeg;base64,${photo.base64}`,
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
      <View style={styles.centerBox}>
        <Text style={styles.title}>Cần quyền Camera</Text>
        <Text style={styles.sub}>
          Chế độ giám sát dự phòng cần mở camera trước điện thoại để phát hiện buồn ngủ khi camera trên xe gặp sự cố (hỗ trợ cả chế độ ngoại tuyến khi mất mạng).
        </Text>
        <TouchableOpacity style={styles.startBtn} onPress={requestPermission}>
          <Text style={styles.btnText}>CẤP QUYỀN CAMERA</Text>
        </TouchableOpacity>
      </View>
    );
  }

  const statusColor = getStatusColor(result.status);
  const fatiguePct = Math.max(0, Math.min(100, Number(result.fatigue_score || 0)));

  return (
    <View style={styles.container}>
      <View style={styles.headerRow}>
        <Text style={styles.header}>Giám sát AI dự phòng</Text>
        <View style={styles.headerActions}>
          <View
            style={[
              styles.modeBadge,
              isOfflineMode ? styles.modeBadgeOffline : styles.modeBadgeOnline,
            ]}
          >
            <Text style={styles.modeBadgeText}>
              {isOfflineMode ? "OFFLINE" : "ONLINE"}
            </Text>
          </View>
          <TouchableOpacity
            style={styles.testAudioBtn}
            onPress={triggerSpeakerSelfTest}
          >
            <Text style={styles.testAudioText}>🔊 Thử loa</Text>
          </TouchableOpacity>
        </View>
      </View>

      <View style={[styles.cameraWrap, { borderColor: statusColor }]}>
        <CameraView ref={cameraRef} style={styles.camera} facing="front" />
        <View style={[styles.statusPill, { backgroundColor: statusColor }]}>
          <Text style={styles.statusPillText}>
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
            >
              <Text style={styles.confirmAwakeText}>✋ TÔI ĐANG TỈNH TÁO</Text>
            </TouchableOpacity>
          </View>
        ) : null}
      </View>

      {/* FATIGUE BAR */}
      <View style={styles.panel}>
        <View style={styles.rowBetween}>
          <Text style={styles.label}>
            {isOfflineMode
              ? "Mức độ mệt mỏi (Dự phòng cục bộ)"
              : "Mức độ mệt mỏi (Fatigue)"}
          </Text>
          <Text style={[styles.pctText, { color: statusColor }]}>
            {fatiguePct.toFixed(0)}%
          </Text>
        </View>
        <View style={styles.barTrack}>
          <View
            style={[
              styles.barFill,
              { width: `${fatiguePct}%`, backgroundColor: statusColor },
            ]}
          />
        </View>

        <Text style={styles.metrics}>
          {isOfflineMode
            ? "Chế độ ngoại tuyến: Giám sát camera cục bộ + còi/giọng nói + kiểm tra tỉnh táo định kỳ"
            : `EAR: ${Number(result.ear || 0).toFixed(2)} • MAR: ${Number(result.mar || 0).toFixed(2)} • Pitch: ${Number(result.pitch || 0).toFixed(1)}° • Yaw: ${Number(result.yaw || 0).toFixed(1)}°`}
        </Text>

        {result.reasons && result.reasons.length > 0 ? (
          <Text style={[styles.reasons, { color: statusColor }]}>
            Lý do: {result.reasons.join(", ")}
          </Text>
        ) : null}

        {errorMsg ? <Text style={styles.err}>{errorMsg}</Text> : null}
      </View>

      {pendingOutboxCount > 0 ? (
        <View style={styles.outboxBanner}>
          <Text style={styles.outboxText}>
            📦 Đang lưu tạm {pendingOutboxCount} cảnh báo ngoại tuyến
          </Text>
          <TouchableOpacity
            style={styles.syncNowBtn}
            onPress={() => trySyncOutbox({ announce: true })}
          >
            <Text style={styles.syncNowText}>Đồng bộ</Text>
          </TouchableOpacity>
        </View>
      ) : null}

      {nearestStop ? (
        <TouchableOpacity
          style={styles.restShortcutBtn}
          onPress={() => openNavigationToStop(nearestStop)}
        >
          <Text style={styles.restShortcutText} numberOfLines={1}>
            ⛽ Chỉ đường gần nhất: {nearestStop.name} ({nearestStop.distance_km} km)
          </Text>
        </TouchableOpacity>
      ) : null}

      <TouchableOpacity
        style={[styles.startBtn, monitoring && styles.stopBtn]}
        onPress={toggleMonitoring}
      >
        <Text style={styles.btnText}>
          {monitoring ? "TẠM DỪNG GIÁM SÁT" : "BẮT ĐẦU GIÁM SÁT DỰ PHÒNG"}
        </Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#020617", padding: 16 },
  centerBox: {
    flex: 1,
    backgroundColor: "#020617",
    justifyContent: "center",
    alignItems: "center",
    padding: 24,
  },
  headerRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 10,
    gap: 8,
  },
  header: { color: "#fff", fontSize: 19, fontWeight: "800", flexShrink: 1 },
  headerActions: { flexDirection: "row", alignItems: "center", gap: 6 },
  modeBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 999,
  },
  modeBadgeOnline: { backgroundColor: "#15803d" },
  modeBadgeOffline: { backgroundColor: "#c2410c" },
  modeBadgeText: { color: "#fff", fontSize: 11, fontWeight: "800" },
  testAudioBtn: {
    backgroundColor: "#1e293b",
    borderWidth: 1,
    borderColor: "#334155",
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  testAudioText: { color: "#e2e8f0", fontSize: 11, fontWeight: "700" },
  title: { color: "#fff", fontSize: 20, fontWeight: "800", marginBottom: 10 },
  sub: { color: "#94a3b8", textAlign: "center", marginBottom: 20, lineHeight: 20 },
  cameraWrap: {
    flex: 1,
    borderRadius: 22,
    overflow: "hidden",
    borderWidth: 2,
    marginBottom: 12,
    position: "relative",
  },
  camera: { flex: 1 },
  statusPill: {
    position: "absolute",
    top: 12,
    alignSelf: "center",
    paddingHorizontal: 16,
    paddingVertical: 6,
    borderRadius: 999,
  },
  statusPillText: { color: "#fff", fontWeight: "900", fontSize: 13 },
  offlineCheckOverlay: {
    position: "absolute",
    left: 12,
    right: 12,
    bottom: 12,
    backgroundColor: "rgba(15, 23, 42, 0.94)",
    borderRadius: 16,
    padding: 14,
    borderWidth: 2,
    borderColor: "#f59e0b",
    alignItems: "center",
  },
  offlineCheckTitle: { color: "#fde047", fontSize: 13, fontWeight: "900" },
  offlineCheckSub: {
    color: "#f8fafc",
    fontSize: 12,
    textAlign: "center",
    marginTop: 4,
    marginBottom: 10,
  },
  confirmAwakeBtn: {
    width: "100%",
    backgroundColor: "#16a34a",
    borderRadius: 12,
    paddingVertical: 12,
    alignItems: "center",
  },
  confirmAwakeText: { color: "#fff", fontWeight: "900", fontSize: 14 },
  panel: {
    backgroundColor: "#0f172a",
    borderRadius: 16,
    padding: 14,
    borderWidth: 1,
    borderColor: "#1e293b",
    marginBottom: 10,
  },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  label: { color: "#cbd5e1", fontSize: 12, fontWeight: "700" },
  pctText: { fontSize: 15, fontWeight: "900" },
  barTrack: {
    height: 10,
    backgroundColor: "#1e293b",
    borderRadius: 999,
    overflow: "hidden",
    marginTop: 8,
  },
  barFill: { height: "100%", borderRadius: 999 },
  metrics: { color: "#94a3b8", fontSize: 11, marginTop: 8 },
  reasons: { fontSize: 12, fontWeight: "700", marginTop: 6 },
  err: { color: "#fbbf24", fontSize: 12, marginTop: 6 },
  outboxBanner: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    backgroundColor: "#1e293b",
    borderRadius: 12,
    paddingHorizontal: 12,
    paddingVertical: 8,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: "#475569",
  },
  outboxText: { color: "#fde68a", fontSize: 12, fontWeight: "700", flex: 1 },
  syncNowBtn: {
    backgroundColor: "#0284c7",
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 8,
    marginLeft: 8,
  },
  syncNowText: { color: "#fff", fontSize: 12, fontWeight: "800" },
  startBtn: {
    backgroundColor: "#16a34a",
    borderRadius: 16,
    padding: 15,
    alignItems: "center",
  },
  stopBtn: {
    backgroundColor: "#dc2626",
  },
  btnText: { color: "#fff", fontWeight: "800", letterSpacing: 0.5 },
  restShortcutBtn: {
    backgroundColor: "#0f172a",
    borderWidth: 1,
    borderColor: "#f59e0b",
    borderRadius: 12,
    paddingVertical: 10,
    paddingHorizontal: 12,
    marginBottom: 10,
    alignItems: "center",
  },
  restShortcutText: { color: "#fde68a", fontSize: 12.5, fontWeight: "700" },
});
