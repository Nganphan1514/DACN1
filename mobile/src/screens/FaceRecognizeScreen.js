import React, { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Platform,
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  View,
} from "react-native";
import { Text } from "../theme/Typography";
import { Ionicons } from "@expo/vector-icons";
import { CameraView, useCameraPermissions } from "expo-camera";
import { apiRequest } from "../config/api";
import { COLORS, RADIUS, TABULAR_NUMS } from "../theme/tokens";

const IOS_FRAME_PIXEL_LIMIT = 4_000_000;

export default function FaceRecognizeScreen() {
  const [permission, requestPermission] = useCameraPermissions();
  const cameraRef = useRef(null);
  const busyRef = useRef(false);
  const timerRef = useRef(null);

  const [facing, setFacing] = useState("back");
  const [liveMode, setLiveMode] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [result, setResult] = useState(null);
  const [statusText, setStatusText] = useState(
    "Hướng camera về phía tài xế, bấm Quét ngay hoặc bật Nhận diện liên tục."
  );

  async function scanOnce() {
    if (!cameraRef.current || busyRef.current) return;
    busyRef.current = true;
    setScanning(true);
    try {
      const photo = await cameraRef.current.takePictureAsync({
        base64: true,
        quality: 0.5,
      });
      if (!photo?.base64) return;
      if (Platform.OS === "ios" && photo.width * photo.height >= IOS_FRAME_PIXEL_LIMIT) {
        setStatusText("Khung hình camera vượt giới hạn 4 triệu pixel.");
        return;
      }

      const res = await apiRequest("/api/admin/faces/recognize", {
        method: "POST",
        timeoutMs: 15000,
        body: JSON.stringify({
          image: `data:image/jpeg;base64,${photo.base64}`,
        }),
      });

      if (res.data?.success && res.data?.data) {
        const info = res.data.data;
        setResult(info);
        setStatusText(info.message || "Đã phân tích khung hình.");
      } else {
        setStatusText(res.data?.message || "Không thể nhận diện khuôn mặt.");
      }
    } catch (_e) {
      setStatusText("Lỗi kết nối máy chủ AI.");
    } finally {
      busyRef.current = false;
      setScanning(false);
    }
  }

  useEffect(() => {
    if (liveMode) {
      scanOnce();
      timerRef.current = setInterval(() => {
        scanOnce();
      }, 1500);
    }
    return () => {
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
    };
  }, [liveMode]);

  if (!permission) {
    return <View style={styles.container} />;
  }

  if (!permission.granted) {
    return (
      <ScrollView style={styles.container} contentContainerStyle={styles.centerBox}>
        <View style={styles.permissionCard}>
          <Ionicons name="scan-outline" size={32} color={COLORS.info} />
          <Text style={styles.header} accessibilityRole="header">Cần quyền truy cập camera</Text>
          <Text style={styles.sub}>
            Quản lý cần mở camera để nhận diện khuôn mặt tài xế trực tiếp bằng AI (128D + LBPH).
          </Text>
          <TouchableOpacity style={styles.permissionBtn} onPress={requestPermission} accessibilityRole="button">
            <Text style={styles.btnText}>Cấp quyền camera</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>
    );
  }

  const recognized = Boolean(result?.recognized);
  const faceDetected = Boolean(result?.face_detected);
  const borderColor = recognized
    ? COLORS.safe
    : faceDetected
    ? COLORS.danger
    : COLORS.info;

  const badgeBg = recognized
    ? COLORS.safeTint
    : faceDetected
    ? COLORS.dangerTint
    : COLORS.primaryTint;

  const driver = result?.driver;

  return (
    <View style={styles.container}>
      <View style={styles.topRow}>
        <View style={styles.heading}>
          <Text style={styles.header} accessibilityRole="header">Nhận diện khuôn mặt AI</Text>
          <Text style={styles.subHeader}>
            {result?.method ? `Engine: ${result.method}` : "Engine: 128D Embedding + LBPH"}
          </Text>
        </View>
        <TouchableOpacity
          style={styles.flipBtn}
          onPress={() => setFacing((f) => (f === "back" ? "front" : "back"))}
          accessibilityRole="button"
        >
          <Ionicons name="camera-reverse-outline" size={20} color={COLORS.textPrimary} />
          <Text style={styles.btnText}>Đổi camera</Text>
        </TouchableOpacity>
      </View>

      <ScrollView style={styles.body} contentContainerStyle={styles.content} removeClippedSubviews={false}>
        <View style={[styles.badge, { backgroundColor: badgeBg }]}>
          <Ionicons
            name={recognized ? "checkmark-circle-outline" : faceDetected ? "warning-outline" : "scan-outline"}
            size={20}
            color={borderColor}
          />
          <Text style={[styles.badgeText, { color: borderColor }]}>
            {recognized
              ? "Đã nhận diện tài xế"
              : faceDetected
              ? `Người lạ / chưa đăng ký (${result.similarity || 0}%)`
              : scanning
              ? "Đang quét khuôn mặt…"
              : "Chờ nhận diện"}
          </Text>
        </View>
        <View style={[styles.cameraWrap, { borderColor }]}>
          <CameraView
            ref={cameraRef}
            style={StyleSheet.absoluteFill}
            facing={facing}
            pictureSize={Platform.OS === "ios" ? "1920x1080" : undefined}
          />
          <View style={styles.overlay} pointerEvents="none">
            <View style={[styles.faceGuide, { borderColor }]} />
            <View style={styles.guideHint}>
              <Text style={styles.guideText}>Đưa khuôn mặt vào khung</Text>
            </View>
          </View>
        </View>

        <View style={styles.resultCard}>
          {recognized ? (
            <>
              <View style={styles.rowBetween}>
                <Text style={styles.driverName}>{driver?.ho_ten || `Tài xế #${result.tai_xe_id}`}</Text>
                <Text style={styles.simText}>Khớp {result.similarity}%</Text>
              </View>
              <Text style={styles.meta}>ID #{result.tai_xe_id} · SĐT: {driver?.so_dien_thoai || "Chưa có"}</Text>
              <Text style={styles.meta}>GPLX: {driver?.so_gplx || "Chưa có"}</Text>
              <Text style={styles.meta}>Trạng thái: {driver?.trang_thai || "Đang hoạt động"} · Thuật toán: {result.method}</Text>
            </>
          ) : (
            <Text style={styles.statusText}>{statusText}</Text>
          )}
        </View>
      </ScrollView>

      <View style={styles.actionsRow}>
        <TouchableOpacity
          style={[styles.scanBtn, (scanning || liveMode) && styles.scanDisabled]}
          onPress={scanOnce}
          disabled={scanning || liveMode}
          accessibilityRole="button"
          accessibilityLabel="Quét một lần"
        >
          {scanning && !liveMode ? (
            <ActivityIndicator color={COLORS.textPrimary} size="small" />
          ) : (
            <>
              <Ionicons name="scan-outline" size={18} color={COLORS.textPrimary} />
              <Text style={styles.btnText}>Quét một lần</Text>
            </>
          )}
        </TouchableOpacity>

        <TouchableOpacity
          style={[styles.liveBtn, liveMode && styles.liveBtnStop]}
          onPress={() => setLiveMode((prev) => !prev)}
          accessibilityRole="button"
        >
          <Ionicons
            name={liveMode ? "stop-circle-outline" : "radio-outline"}
            size={18}
            color={COLORS.textPrimary}
          />
          <Text style={styles.btnText}>
            {liveMode ? "Dừng nhận diện liên tục" : "Nhận diện liên tục"}
          </Text>
        </TouchableOpacity>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bgCanvas },
  body: { flex: 1 },
  content: { flexGrow: 1, paddingHorizontal: 16, paddingBottom: 12, gap: 10 },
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
  topRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    alignItems: "center",
    paddingHorizontal: 16,
    paddingVertical: 12,
    gap: 8,
  },
  heading: { flexGrow: 1, flexBasis: 144, minWidth: 0 },
  header: { color: COLORS.textPrimary, fontSize: 22, lineHeight: 30, fontWeight: "800" },
  subHeader: { color: COLORS.textMuted, fontSize: 14, lineHeight: 20, marginTop: 2 },
  flipBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    minHeight: 48,
    backgroundColor: COLORS.surfaceElevated,
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderRadius: RADIUS.button,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
  },
  cameraWrap: {
    alignSelf: "center",
    width: "100%",
    maxWidth: 396,
    aspectRatio: 1.1,
    borderRadius: RADIUS.card,
    backgroundColor: COLORS.surfaceCard,
    overflow: "hidden",
    borderWidth: 2,
  },
  overlay: { ...StyleSheet.absoluteFill, alignItems: "center", justifyContent: "center", paddingBottom: 36 },
  faceGuide: {
    height: "76%",
    aspectRatio: 0.76,
    borderWidth: 3,
    borderRadius: RADIUS.pill,
  },
  guideHint: {
    position: "absolute",
    bottom: 8,
    marginHorizontal: 8,
    backgroundColor: COLORS.bgCanvas,
    borderRadius: RADIUS.small,
    paddingHorizontal: 8,
    paddingVertical: 4,
  },
  guideText: { color: COLORS.textPrimary, fontSize: 12, lineHeight: 18, fontWeight: "700", textAlign: "center" },
  badge: {
    alignSelf: "flex-start",
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: RADIUS.input,
  },
  badgeText: { ...TABULAR_NUMS, fontSize: 14, lineHeight: 20, fontWeight: "800", flexShrink: 1 },
  resultCard: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    padding: 12,
    gap: 6,
  },
  rowBetween: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 6 },
  driverName: { ...TABULAR_NUMS, color: COLORS.textPrimary, fontSize: 18, lineHeight: 26, fontWeight: "800", flexShrink: 1 },
  simText: { ...TABULAR_NUMS, color: COLORS.safe, fontSize: 14, lineHeight: 20, fontWeight: "800" },
  meta: { ...TABULAR_NUMS, color: COLORS.textSecondary, fontSize: 14, lineHeight: 20 },
  statusText: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20 },
  actionsRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
    paddingHorizontal: 16,
    paddingTop: 8,
    paddingBottom: 12,
    borderTopWidth: 1,
    borderTopColor: COLORS.borderSubtle,
  },
  scanBtn: {
    flexGrow: 1,
    flexBasis: 110,
    minHeight: 48,
    flexDirection: "row",
    gap: 6,
    backgroundColor: COLORS.surfaceElevated,
    borderWidth: 1,
    borderColor: COLORS.borderControl,
    borderRadius: RADIUS.button,
    padding: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  scanDisabled: { opacity: 0.65 },
  liveBtn: {
    flexGrow: 1,
    flexBasis: 132,
    minHeight: 48,
    flexDirection: "row",
    gap: 6,
    backgroundColor: COLORS.primaryDark,
    borderRadius: RADIUS.button,
    padding: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  liveBtnStop: { backgroundColor: COLORS.dangerDark },
  permissionBtn: {
    minHeight: 48,
    backgroundColor: COLORS.primaryDark,
    borderRadius: RADIUS.button,
    padding: 12,
    justifyContent: "center",
    alignItems: "center",
  },
  btnText: { color: COLORS.textPrimary, fontWeight: "700", fontSize: 14, lineHeight: 20, textAlign: "center", flexShrink: 1 },
});
