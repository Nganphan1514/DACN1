import React, { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { CameraView, useCameraPermissions } from "expo-camera";
import { apiRequest } from "../config/api";
import { COLORS, RADIUS } from "../theme/tokens";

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
      <View style={styles.centerBox}>
        <Ionicons name="scan-outline" size={44} color={COLORS.primary} style={{ marginBottom: 12 }} />
        <Text style={styles.title}>Cần quyền truy cập Camera</Text>
        <Text style={styles.sub}>
          Quản lý cần mở camera để nhận diện khuôn mặt tài xế trực tiếp bằng AI (128D + LBPH).
        </Text>
        <TouchableOpacity style={styles.btn} onPress={requestPermission}>
          <Text style={styles.btnText}>CẤP QUYỀN CAMERA</Text>
        </TouchableOpacity>
      </View>
    );
  }

  const recognized = Boolean(result?.recognized);
  const faceDetected = Boolean(result?.face_detected);
  const borderColor = recognized
    ? COLORS.safe
    : faceDetected
    ? COLORS.danger
    : COLORS.primary;

  const badgeBg = recognized
    ? COLORS.safeDark
    : faceDetected
    ? COLORS.dangerDark
    : "rgba(15,23,42,0.85)";

  const driver = result?.driver;

  return (
    <View style={styles.container}>
      <View style={styles.topRow}>
        <View style={{ flex: 1 }}>
          <Text style={styles.header}>Nhận diện khuôn mặt AI</Text>
          <Text style={styles.subHeader}>
            {result?.method ? `Engine: ${result.method}` : "Engine: 128D Embedding + LBPH"}
          </Text>
        </View>
        <TouchableOpacity
          style={styles.flipBtn}
          onPress={() => setFacing((f) => (f === "back" ? "front" : "back"))}
        >
          <Ionicons name="camera-reverse-outline" size={16} color="#f8fafc" />
          <Text style={styles.flipText}>Đổi cam</Text>
        </TouchableOpacity>
      </View>

      <View style={[styles.cameraWrap, { borderColor }]}>
        <CameraView ref={cameraRef} style={styles.camera} facing={facing} />
        <View style={[styles.badge, { backgroundColor: badgeBg }]}>
          <Text style={styles.badgeText}>
            {recognized
              ? `✓ ${driver?.ho_ten || `Tài xế #${result.tai_xe_id}`} (${result.similarity}%)`
              : faceDetected
              ? `⚠ NGƯỜI LẠ / CHƯA ĐĂNG KÝ (${result.similarity || 0}%)`
              : scanning
              ? "ĐANG QUÉT KHUÔN MẶT..."
              : "CHỜ NHẬN DIỆN"}
          </Text>
        </View>
      </View>

      {/* THONG TIN TAI XE NHAN DIEN DUOC */}
      <View style={styles.resultCard}>
        {recognized ? (
          <>
            <View style={styles.rowBetween}>
              <Text style={styles.driverName}>{driver?.ho_ten || `Tài xế #${result.tai_xe_id}`}</Text>
              <Text style={[styles.simText, { color: COLORS.safe }]}>
                Khớp {result.similarity}%
              </Text>
            </View>
            <Text style={styles.meta}>
              ID #{result.tai_xe_id} • SĐT: {driver?.so_dien_thoai || "Chưa có"} • GPLX:{" "}
              {driver?.so_gplx || "Chưa có"}
            </Text>
            <Text style={styles.meta}>
              Trạng thái: {driver?.trang_thai || "Đang hoạt động"} • Thuật toán: {result.method}
            </Text>
          </>
        ) : (
          <Text style={styles.statusText}>{statusText}</Text>
        )}
      </View>

      <View style={styles.actionsRow}>
        <TouchableOpacity
          style={[styles.scanBtn, scanning && { opacity: 0.7 }]}
          onPress={scanOnce}
          disabled={scanning || liveMode}
        >
          {scanning && !liveMode ? (
            <ActivityIndicator color="#fff" size="small" />
          ) : (
            <Text style={styles.btnText}>QUÉT 1 LẦN</Text>
          )}
        </TouchableOpacity>

        <TouchableOpacity
          style={[styles.liveBtn, liveMode && styles.liveBtnStop]}
          onPress={() => setLiveMode((prev) => !prev)}
        >
          <Ionicons
            name={liveMode ? "stop-circle-outline" : "radio-outline"}
            size={18}
            color="#fff"
          />
          <Text style={styles.btnText}>
            {liveMode ? "DỪNG LIÊN TỤC" : "NHẬN DIỆN LIÊN TỤC"}
          </Text>
        </TouchableOpacity>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bgCanvas, padding: 16 },
  centerBox: {
    flex: 1,
    backgroundColor: COLORS.bgCanvas,
    justifyContent: "center",
    alignItems: "center",
    padding: 24,
  },
  topRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 12,
  },
  header: { color: "#fff", fontSize: 20, fontWeight: "800" },
  subHeader: { color: COLORS.primary, fontSize: 12, fontWeight: "600", marginTop: 2 },
  flipBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 5,
    backgroundColor: "#1e293b",
    paddingHorizontal: 11,
    paddingVertical: 8,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#334155",
  },
  flipText: { color: "#f8fafc", fontSize: 12, fontWeight: "700" },
  title: { color: "#fff", fontSize: 20, fontWeight: "800", marginBottom: 10 },
  sub: { color: "#94a3b8", textAlign: "center", marginBottom: 20, lineHeight: 20 },
  cameraWrap: {
    flex: 1,
    borderRadius: 22,
    overflow: "hidden",
    borderWidth: 2.5,
    marginBottom: 12,
    position: "relative",
  },
  camera: { flex: 1 },
  badge: {
    position: "absolute",
    top: 12,
    alignSelf: "center",
    paddingHorizontal: 14,
    paddingVertical: 7,
    borderRadius: 999,
  },
  badgeText: { color: "#fff", fontSize: 12, fontWeight: "800" },
  resultCard: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    padding: 14,
    marginBottom: 12,
    gap: 4,
  },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  driverName: { color: "#fff", fontSize: 16, fontWeight: "800" },
  simText: { fontSize: 14, fontWeight: "800" },
  meta: { color: COLORS.textSecondary, fontSize: 12.5 },
  statusText: { color: "#cbd5e1", fontSize: 13, lineHeight: 19, textAlign: "center" },
  actionsRow: { flexDirection: "row", gap: 10 },
  scanBtn: {
    flex: 1,
    backgroundColor: COLORS.surfaceElevated,
    borderWidth: 1,
    borderColor: COLORS.primary,
    borderRadius: 14,
    paddingVertical: 15,
    alignItems: "center",
    justifyContent: "center",
  },
  liveBtn: {
    flex: 1.4,
    flexDirection: "row",
    gap: 6,
    backgroundColor: "#0891b2",
    borderRadius: 14,
    paddingVertical: 15,
    alignItems: "center",
    justifyContent: "center",
  },
  liveBtnStop: {
    backgroundColor: COLORS.dangerDark,
  },
  btn: {
    backgroundColor: "#0891b2",
    borderRadius: 14,
    paddingVertical: 15,
    paddingHorizontal: 22,
    alignItems: "center",
  },
  btnText: { color: "#fff", fontWeight: "800", fontSize: 12.5 },
});
