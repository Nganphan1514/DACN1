import React, { useEffect, useRef, useState } from "react";
import {
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  Vibration,
  View,
} from "react-native";
import { Text } from "../theme/Typography";
import { Ionicons } from "@expo/vector-icons";
import { CameraView, useCameraPermissions } from "expo-camera";
import * as Speech from "expo-speech";
import { apiRequest } from "../config/api";
import { useAuth } from "../context/AuthContext";
import { openNavigationToStop, syncDriverGpsToServer } from "../services/locationService";
import { COLORS, RADIUS, TABULAR_NUMS } from "../theme/tokens";

const VOICE_COOLDOWN_MS = 6000;

const STATUS_BADGES = new Map([
  ["BUON NGU", { label: "Buồn ngủ", icon: "warning-outline", color: COLORS.danger }],
  ["MET MOI", { label: "Mệt mỏi", icon: "alert-circle-outline", color: COLORS.caution }],
  ["MAT TAP TRUNG", { label: "Mất tập trung", icon: "eye-off-outline", color: COLORS.caution }],
  ["TINH TAO", { label: "Tỉnh táo", icon: "checkmark-circle-outline", color: COLORS.safe }],
  ["NGUOI LA", { label: "Người lạ", icon: "person-outline", color: COLORS.danger }],
  ["SAI XE", { label: "Sai xe", icon: "car-outline", color: COLORS.danger }],
  ["OFFLINE", { label: "Ngoại tuyến", icon: "cloud-offline-outline", color: COLORS.offline }],
  ["SAN SANG", { label: "Sẵn sàng", icon: "videocam-outline", color: COLORS.info }],
  ["TAM DUNG", { label: "Tạm dừng", icon: "pause-circle-outline", color: COLORS.textMuted }],
]);

export default function MonitorScreen() {
  const { user } = useAuth();
  const [permission, requestPermission] = useCameraPermissions();
  const cameraRef = useRef(null);
  const runningRef = useRef(false);
  const sessionIdRef = useRef(0);
  const lastVoiceRef = useRef(0);
  const nearestStopRef = useRef(null);

  const [monitoring, setMonitoring] = useState(false);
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

  useEffect(() => {
    let active = true;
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
      Speech.stop();
    };
  }, []);

  function triggerAlertFeedback(status) {
    const now = Date.now();
    if (now - lastVoiceRef.current < VOICE_COOLDOWN_MS) return;

    if (status === "BUON NGU") {
      Vibration.vibrate([0, 400, 200, 400]);
      const stop = nearestStopRef.current;
      const restMsg = stop
        ? ` Gần đây có ${stop.name}, cách khoảng ${stop.distance_km} ki lô mét.`
        : "";
      Speech.speak(
        `Cảnh báo. Tài xế đang buồn ngủ. Hãy dừng xe nghỉ ngơi ngay.${restMsg}`,
        { language: "vi-VN", rate: 1.0 }
      );
      lastVoiceRef.current = now;
    } else if (status === "MAT TAP TRUNG") {
      Vibration.vibrate(250);
      Speech.speak(
        "Cảnh báo. Bạn đang mất tập trung. Hãy chú ý quan sát phía trước.",
        { language: "vi-VN", rate: 1.0 }
      );
      lastVoiceRef.current = now;
    } else if (status === "MET MOI") {
      Vibration.vibrate(200);
      Speech.speak("Bạn có dấu hiệu mệt mỏi. Hãy chú ý lái xe an toàn.", {
        language: "vi-VN",
        rate: 1.0,
      });
      lastVoiceRef.current = now;
    }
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
            const res = await apiRequest("/api/ai/analyze-frame", {
              method: "POST",
              body: JSON.stringify({
                tai_xe_id: driverId,
                image: `data:image/jpeg;base64,${photo.base64}`,
              }),
            });

            if (!runningRef.current || sessionIdRef.current !== mySession) break;

            if (res.data?.success && res.data.data) {
              setErrorMsg("");
              const d = res.data.data;
              setResult(d);
              triggerAlertFeedback(d.status);
            } else {
              setErrorMsg(res.data?.message || "Lỗi phân tích khung hình.");
            }
          }
        }
      } catch (e) {
        if (runningRef.current && sessionIdRef.current === mySession) {
          setErrorMsg("Mất kết nối tới máy chủ AI. Đang thử lại...");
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
      Speech.stop();
      apiRequest("/api/ai/reset-monitor", {
        method: "POST",
        body: JSON.stringify({ tai_xe_id: driverId }),
      }).catch(() => {});
      setResult((prev) => ({ ...prev, status: "TAM DUNG", reasons: [] }));
    } else {
      setErrorMsg("");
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
            Chế độ giám sát dự phòng cần camera trước điện thoại để phát hiện buồn ngủ khi camera trên xe gặp sự cố.
          </Text>
          <TouchableOpacity style={styles.startBtn} onPress={requestPermission} accessibilityRole="button">
            <Text style={styles.btnText}>Cấp quyền camera</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>
    );
  }

  const { color: statusColor, icon: statusIcon, label: statusLabel } = STATUS_BADGES.get(result.status) || {
    color: COLORS.textMuted,
    icon: "information-circle-outline",
    label: result.status,
  };
  const fatiguePct = Math.max(0, Math.min(100, Number(result.fatigue_score || 0)));

  return (
    <View style={styles.container}>
      <View style={styles.header}>
        <Text style={styles.title} accessibilityRole="header">Giám sát AI dự phòng</Text>
        <View style={[styles.statusPill, { borderColor: statusColor }]}>
          <Ionicons name={statusIcon} size={20} color={statusColor} />
          <Text style={[styles.statusPillText, { color: statusColor }]}>{statusLabel}</Text>
        </View>
      </View>

      <ScrollView style={styles.body} contentContainerStyle={styles.content} removeClippedSubviews={false}>
        <View style={[styles.cameraWrap, { borderColor: statusColor }]}>
          <CameraView ref={cameraRef} style={styles.camera} facing="front" />
        </View>

        <View style={styles.panel}>
          <View style={styles.rowBetween}>
            <Text style={styles.label}>Mức độ mệt mỏi</Text>
            <Text style={[styles.pctText, { color: statusColor }]}>{fatiguePct.toFixed(0)}%</Text>
          </View>
          <View
            style={styles.barTrack}
            accessibilityRole="progressbar"
            accessibilityLabel="Mức độ mệt mỏi"
            accessibilityValue={{ text: `${fatiguePct.toFixed(0)} phần trăm` }}
          >
            <View style={[styles.barFill, { width: `${fatiguePct}%`, backgroundColor: statusColor }]} />
          </View>
          <View style={styles.metrics}>
            {[
              ["EAR", Number(result.ear || 0).toFixed(2)],
              ["MAR", Number(result.mar || 0).toFixed(2)],
              ["Pitch", `${Number(result.pitch || 0).toFixed(1)}°`],
              ["Yaw", `${Number(result.yaw || 0).toFixed(1)}°`],
            ].map(([label, value]) => (
              <View key={label} style={styles.metric}>
                <Text style={styles.metricLabel}>{label}</Text>
                <Text style={styles.metricValue}>{value}</Text>
              </View>
            ))}
          </View>

          {result.reasons && result.reasons.length > 0 ? (
            <Text style={[styles.reasons, { color: statusColor }]}>Lý do: {result.reasons.join(", ")}</Text>
          ) : null}

          {errorMsg ? (
            <View style={styles.error} accessibilityRole="alert">
              <Ionicons name="alert-circle-outline" size={20} color={COLORS.danger} />
              <Text style={styles.errorText}>{errorMsg}</Text>
            </View>
          ) : null}
        </View>

        {nearestStop ? (
          <TouchableOpacity
            style={styles.restShortcutBtn}
            onPress={() => openNavigationToStop(nearestStop)}
            accessibilityRole="button"
          >
            <Ionicons name="navigate-outline" size={20} color={COLORS.caution} />
            <View style={styles.restDetails}>
              <Text style={styles.restTitle}>Chỉ đường đến điểm nghỉ gần nhất</Text>
              <Text style={styles.restShortcutText}>{nearestStop.name} ({nearestStop.distance_km} km)</Text>
            </View>
          </TouchableOpacity>
        ) : null}
      </ScrollView>

      <View style={styles.actions}>
        <TouchableOpacity
          style={[styles.startBtn, monitoring && styles.stopBtn]}
          onPress={toggleMonitoring}
          accessibilityRole="button"
        >
          <Ionicons name={monitoring ? "pause-outline" : "play-outline"} size={20} color={COLORS.textPrimary} />
          <Text style={styles.btnText}>{monitoring ? "Tạm dừng giám sát" : "Bắt đầu giám sát dự phòng"}</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bgCanvas },
  body: { flex: 1 },
  content: { flexGrow: 1, paddingHorizontal: 16, paddingBottom: 12, gap: 10 },
  header: { paddingHorizontal: 16, paddingTop: 12, paddingBottom: 10, gap: 6 },
  title: { color: COLORS.textPrimary, fontSize: 22, lineHeight: 30, fontWeight: "800" },
  centerBox: { flexGrow: 1, justifyContent: "center", padding: 16 },
  permissionCard: {
    alignSelf: "center",
    width: "100%",
    maxWidth: 440,
    alignItems: "center",
    gap: 12,
    padding: 20,
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
  },
  sub: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, textAlign: "center" },
  cameraWrap: {
    flexGrow: 1,
    minHeight: 192,
    borderRadius: RADIUS.card,
    backgroundColor: COLORS.surfaceCard,
    overflow: "hidden",
    borderWidth: 2,
  },
  camera: { flex: 1 },
  statusPill: {
    alignSelf: "flex-start",
    maxWidth: "100%",
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    backgroundColor: COLORS.surfaceCard,
    paddingHorizontal: 12,
    paddingVertical: 5,
    borderWidth: 1,
    borderRadius: RADIUS.pill,
  },
  statusPillText: { fontWeight: "800", fontSize: 14, lineHeight: 20, flexShrink: 1 },
  panel: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    padding: 12,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    gap: 8,
  },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 },
  label: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, fontWeight: "700", flexShrink: 1 },
  pctText: { ...TABULAR_NUMS, fontSize: 22, lineHeight: 30, fontWeight: "800" },
  barTrack: { height: 8, backgroundColor: COLORS.surfaceElevated, borderRadius: RADIUS.pill, overflow: "hidden" },
  barFill: { height: "100%", borderRadius: RADIUS.pill },
  metrics: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  metric: { flexGrow: 1, flexBasis: 62, padding: 6, borderRadius: RADIUS.small, backgroundColor: COLORS.surfaceElevated },
  metricLabel: { color: COLORS.textSecondary, fontSize: 12, lineHeight: 18 },
  metricValue: { ...TABULAR_NUMS, color: COLORS.textPrimary, fontSize: 18, lineHeight: 26, fontWeight: "800" },
  reasons: { fontSize: 14, lineHeight: 20, fontWeight: "700" },
  error: { flexDirection: "row", alignItems: "flex-start", gap: 8, backgroundColor: COLORS.dangerTint, borderRadius: RADIUS.input, padding: 8 },
  errorText: { color: COLORS.danger, fontSize: 14, lineHeight: 20, flex: 1 },
  actions: { paddingHorizontal: 16, paddingTop: 8, paddingBottom: 12, borderTopWidth: 1, borderTopColor: COLORS.borderSubtle },
  startBtn: {
    minHeight: 48,
    flexDirection: "row",
    gap: 8,
    backgroundColor: COLORS.primaryDark,
    borderRadius: RADIUS.button,
    paddingHorizontal: 14,
    paddingVertical: 10,
    alignItems: "center",
    justifyContent: "center",
  },
  stopBtn: { backgroundColor: COLORS.dangerDark },
  btnText: { color: COLORS.textPrimary, fontWeight: "700", fontSize: 14, lineHeight: 20, flexShrink: 1, textAlign: "center" },
  restShortcutBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    minHeight: 48,
    backgroundColor: COLORS.cautionTint,
    borderWidth: 1,
    borderColor: COLORS.caution,
    borderRadius: RADIUS.button,
    padding: 10,
  },
  restDetails: { flex: 1, minWidth: 0 },
  restTitle: { color: COLORS.caution, fontSize: 14, lineHeight: 20, fontWeight: "700" },
  restShortcutText: { ...TABULAR_NUMS, color: COLORS.textSecondary, fontSize: 14, lineHeight: 20 },
});
