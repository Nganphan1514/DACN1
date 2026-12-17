import React, { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  FlatList,
  RefreshControl,
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  View,
} from "react-native";
import { Text, TextInput } from "../theme/Typography";
import { Ionicons } from "@expo/vector-icons";
import { CameraView, useCameraPermissions } from "expo-camera";
import { apiRequest } from "../config/api";
import { useAuth } from "../context/AuthContext";
import SkeletonCard from "../components/SkeletonCard";
import { COLORS, RADIUS, TABULAR_NUMS, TYPOGRAPHY } from "../theme/tokens";
import FaceRegisterScreen from "./FaceRegisterScreen";
import FaceRecognizeScreen from "./FaceRecognizeScreen";

/**
 * Phan tich ma QR tren Can cuoc cong dan (CCCD) gan chip Viet Nam:
 * Dinh dang chuan Bo Cong An:
 *   SoCCCD|SoCMND_Cu|HoTen|NgaySinh(DDMMYYYY)|GioiTinh|DiaChiThuongTru|NgayCap
 */
function parseVietnamCCCDQr(rawData) {
  if (!rawData || typeof rawData !== "string") return null;
  const parts = rawData.split("|").map((s) => s.trim());
  if (parts.length < 6) return null;

  const soCccd = parts[0] || "";
  const hoTen = parts[2] || "";
  const ngaySinhRaw = parts[3] || "";
  const gioiTinh = parts[4] || "";
  const diaChi = parts[5] || "";

  let ngaySinh = ngaySinhRaw;
  if (ngaySinhRaw.length === 8) {
    ngaySinh = `${ngaySinhRaw.slice(0, 2)}/${ngaySinhRaw.slice(2, 4)}/${ngaySinhRaw.slice(4)}`;
  }

  const last4 = soCccd.length >= 4 ? soCccd.slice(-4) : String(Date.now()).slice(-4);
  return {
    soCccd,
    hoTen,
    ngaySinh,
    gioiTinh,
    diaChi,
    suggestedUsername: `taixe_${last4}`,
  };
}

export default function AdminDriversScreen() {
  const { hasPermission } = useAuth();
  const canWriteDriver = hasPermission("drivers:write");
  const canRegisterFace = hasPermission("drivers:register_face");
  const [drivers, setDrivers] = useState([]);
  const [refreshing, setRefreshing] = useState(false);

  // Che do hien thi: "list" | "create" | "scan_cccd" | "register_face" | "recognize_face"
  const [mode, setMode] = useState("list");
  const [selectedDriver, setSelectedDriver] = useState(null);
  const [retraining, setRetraining] = useState(false);

  // Form tao tai khoan tai xe
  const [hoTen, setHoTen] = useState("");
  const [soCccd, setSoCccd] = useState("");
  const [diaChi, setDiaChi] = useState("");
  const [soDienThoai, setSoDienThoai] = useState("");
  const [soGplx, setSoGplx] = useState("");
  const [tenDangNhap, setTenDangNhap] = useState("");
  const [matKhau, setMatKhau] = useState("123456");
  const [submitting, setSubmitting] = useState(false);

  const [permission, requestPermission] = useCameraPermissions();
  const [scanned, setScanned] = useState(false);

  const loadDrivers = useCallback(async () => {
    setRefreshing(true);
    try {
      const res = await apiRequest("/api/admin/drivers");
      if (res.data?.success && Array.isArray(res.data.data)) {
        setDrivers(res.data.data);
      }
    } catch (e) {
      console.warn("Load drivers error:", e);
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadDrivers();
  }, [loadDrivers]);

  function resetForm() {
    setHoTen("");
    setSoCccd("");
    setDiaChi("");
    setSoDienThoai("");
    setSoGplx("");
    setTenDangNhap("");
    setMatKhau("123456");
  }

  async function openCccdScanner() {
    if (!permission?.granted) {
      const res = await requestPermission();
      if (!res.granted) {
        Alert.alert("Thiếu quyền", "Vui lòng cấp quyền Camera để quét QR Căn cước công dân.");
        return;
      }
    }
    setScanned(false);
    setMode("scan_cccd");
  }

  function handleBarcodeScanned({ data }) {
    if (scanned) return;
    setScanned(true);

    const parsed = parseVietnamCCCDQr(data);
    if (!parsed) {
      Alert.alert(
        "Không phải mã QR CCCD",
        "Vui lòng quét mã QR ở góc trên bên phải mặt trước Căn cước công dân gắn chip.",
        [{ text: "Quét lại", onPress: () => setScanned(false) }]
      );
      return;
    }

    setSoCccd(parsed.soCccd);
    setHoTen(parsed.hoTen);
    setDiaChi(parsed.diaChi);
    if (!tenDangNhap) setTenDangNhap(parsed.suggestedUsername);

    Alert.alert(
      "Đã quét thành công CCCD",
      `Họ tên: ${parsed.hoTen}\nCCCD: ${parsed.soCccd}\nNgày sinh: ${parsed.ngaySinh}\nĐịa chỉ: ${parsed.diaChi}`
    );
    setMode("create");
  }

  async function handleCreateDriver() {
    if (!hoTen.trim() || !tenDangNhap.trim() || !matKhau.trim()) {
      Alert.alert("Thiếu thông tin", "Vui lòng nhập Họ tên, Tên đăng nhập và Mật khẩu.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await apiRequest("/api/admin/drivers", {
        method: "POST",
        body: JSON.stringify({
          ten_dang_nhap: tenDangNhap.trim(),
          mat_khau: matKhau.trim(),
          ho_ten: hoTen.trim(),
          so_dien_thoai: soDienThoai.trim() || null,
          so_gplx: soGplx.trim() || null,
          dia_chi: diaChi.trim() || null,
          trang_thai: "dang_lam",
        }),
      });

      if (res.data?.success) {
        const newId = res.data.id;
        const createdName = hoTen.trim();
        resetForm();
        loadDrivers();

        Alert.alert(
          "Tạo tài khoản thành công",
          `Đã tạo tài xế ${createdName} (ID #${newId}). Bạn có muốn đăng ký khuôn mặt 128D ngay cho tài xế này không?`,
          [
            { text: "Để sau", onPress: () => setMode("list") },
            {
              text: "Đăng ký khuôn mặt ngay",
              onPress: () => {
                setSelectedDriver({ id: newId, ho_ten: createdName });
                setMode("register_face");
              },
            },
          ]
        );
      } else {
        Alert.alert("Tạo thất bại", res.data?.message || "Kiểm tra trùng tên đăng nhập hoặc GPLX.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCleanAndRetrainAI() {
    if (retraining) return;
    setRetraining(true);
    try {
      const res = await apiRequest("/api/admin/faces/retrain", {
        method: "POST",
        timeoutMs: 60000,
      });
      if (res.data?.success) {
        Alert.alert("Làm sạch & Train AI thành công", res.data.message || "Đã cập nhật mô hình AI.");
      } else {
        Alert.alert("Thất bại", res.data?.message || "Không thể làm sạch và train lại mô hình AI.");
      }
    } catch (_e) {
      Alert.alert("Lỗi", "Không thể kết nối máy chủ để train lại AI.");
    } finally {
      setRetraining(false);
    }
  }

  // 1. MAN HINH DANG KY KHUON MAT CHO TAI XE DUOC CHON
  if (mode === "register_face" && selectedDriver) {
    return (
      <View style={styles.root}>
        <TouchableOpacity style={styles.backBar} onPress={() => setMode("list")} accessibilityRole="button">
          <Ionicons name="arrow-back" size={20} color={COLORS.info} />
          <Text style={styles.backText}>Danh sách tài xế</Text>
        </TouchableOpacity>
        <FaceRegisterScreen
          targetDriverId={selectedDriver.id}
          targetDriverName={selectedDriver.ho_ten}
          onDone={() => {
            setMode("list");
            loadDrivers();
          }}
        />
      </View>
    );
  }

  // 1B. MAN HINH NHAN DIEN KHUON MAT TAI XE AI (GIONG TREN LAPTOP)
  if (mode === "recognize_face") {
    return (
      <View style={styles.root}>
        <TouchableOpacity style={styles.backBar} onPress={() => setMode("list")} accessibilityRole="button">
          <Ionicons name="arrow-back" size={20} color={COLORS.info} />
          <Text style={styles.backText}>Danh sách tài xế</Text>
        </TouchableOpacity>
        <FaceRecognizeScreen />
      </View>
    );
  }

  // 2. MAN HINH QUET QR CAN CUOC CONG DAN (CCCD)
  if (mode === "scan_cccd") {
    return (
      <ScrollView style={styles.root} contentContainerStyle={styles.pageContent} removeClippedSubviews={false}>
        <TouchableOpacity style={styles.backBar} onPress={() => setMode("create")} accessibilityRole="button">
          <Ionicons name="arrow-back" size={20} color={COLORS.info} />
          <Text style={styles.backText}>Quay lại biểu mẫu</Text>
        </TouchableOpacity>
        <Text style={styles.header} accessibilityRole="header">Quét QR căn cước công dân</Text>
        <View style={styles.scannerBox}>
          <CameraView
            style={StyleSheet.absoluteFill}
            facing="back"
            barcodeScannerSettings={{ barcodeTypes: ["qr"] }}
            onBarcodeScanned={scanned ? undefined : handleBarcodeScanned}
          />
          <View style={styles.scannerOverlay} pointerEvents="none">
            <View style={styles.qrGuide} />
          </View>
        </View>
        <View style={styles.scannerHint}>
          <Ionicons name="qr-code-outline" size={20} color={COLORS.info} />
          <Text style={styles.sub}>
            Đưa mã QR ở góc trên bên phải mặt trước thẻ CCCD vào khung.
          </Text>
        </View>
      </ScrollView>
    );
  }

  // 3. MAN HINH FORM TAO TAI KHOAN TAI XE (CO QUET QR CCCD)
  if (mode === "create") {
    return (
      <ScrollView style={styles.root} contentContainerStyle={styles.pageContent}>
        <TouchableOpacity style={styles.backBar} onPress={() => setMode("list")} accessibilityRole="button">
          <Ionicons name="arrow-back" size={20} color={COLORS.info} />
          <Text style={styles.backText}>Danh sách tài xế</Text>
        </TouchableOpacity>

        <Text style={styles.header} accessibilityRole="header">Tạo tài khoản tài xế</Text>

        <View style={styles.card}>
          <Text style={styles.name} accessibilityRole="header">Thông tin tài xế</Text>
          <TouchableOpacity style={[styles.button, styles.secondaryButton]} onPress={openCccdScanner} accessibilityRole="button">
            <Ionicons name="qr-code-outline" size={20} color={COLORS.info} />
            <Text style={styles.secondaryText}>Quét mã QR trên CCCD</Text>
          </TouchableOpacity>
          {soCccd ? (
            <View style={styles.cccdBadge}>
              <Ionicons name="checkmark-circle-outline" size={18} color={COLORS.safe} />
              <Text style={styles.cccdTag}>Số CCCD đã quét: {soCccd}</Text>
            </View>
          ) : null}

          <View style={styles.field}>
            <Text style={styles.label}>Họ và tên *</Text>
            <TextInput
              style={styles.input}
              accessibilityLabel="Họ và tên, bắt buộc"
              placeholder="Tự điền khi quét CCCD hoặc nhập tay"
              placeholderTextColor={COLORS.textMuted}
              value={hoTen}
              onChangeText={setHoTen}
            />
          </View>
          <View style={styles.field}>
            <Text style={styles.label}>Địa chỉ thường trú</Text>
            <TextInput
              style={styles.input}
              accessibilityLabel="Địa chỉ thường trú"
              placeholder="Tự điền khi quét CCCD"
              placeholderTextColor={COLORS.textMuted}
              value={diaChi}
              onChangeText={setDiaChi}
            />
          </View>
          <View style={styles.field}>
            <Text style={styles.label}>Số điện thoại</Text>
            <TextInput
              style={[styles.input, TABULAR_NUMS]}
              accessibilityLabel="Số điện thoại"
              placeholder="0905xxxxxx"
              placeholderTextColor={COLORS.textMuted}
              keyboardType="phone-pad"
              value={soDienThoai}
              onChangeText={setSoDienThoai}
            />
          </View>
          <View style={styles.field}>
            <Text style={styles.label}>Số giấy phép lái xe (GPLX)</Text>
            <TextInput
              style={[styles.input, TABULAR_NUMS]}
              accessibilityLabel="Số giấy phép lái xe"
              placeholder="Ví dụ GPLX006"
              placeholderTextColor={COLORS.textMuted}
              value={soGplx}
              onChangeText={setSoGplx}
            />
          </View>
        </View>

        <View style={styles.card}>
          <Text style={styles.name} accessibilityRole="header">Thông tin đăng nhập</Text>
          <View style={styles.field}>
            <Text style={styles.label}>Tên đăng nhập *</Text>
            <TextInput
              style={styles.input}
              accessibilityLabel="Tên đăng nhập, bắt buộc"
              placeholder="Ví dụ taixe06"
              placeholderTextColor={COLORS.textMuted}
              autoCapitalize="none"
              value={tenDangNhap}
              onChangeText={setTenDangNhap}
            />
          </View>
          <View style={styles.field}>
            <Text style={styles.label}>Mật khẩu đăng nhập *</Text>
            <TextInput
              style={styles.input}
              accessibilityLabel="Mật khẩu đăng nhập, bắt buộc"
              placeholder="Mật khẩu ban đầu"
              placeholderTextColor={COLORS.textMuted}
              value={matKhau}
              onChangeText={setMatKhau}
            />
          </View>
        </View>

        <TouchableOpacity
          style={[styles.button, styles.primaryButton, submitting && styles.busyButton]}
          onPress={handleCreateDriver}
          disabled={submitting}
          accessibilityRole="button"
          accessibilityLabel="Tạo tài khoản tài xế"
          accessibilityState={{ busy: submitting, disabled: submitting }}
        >
          {submitting ? (
            <ActivityIndicator color={COLORS.textPrimary} />
          ) : (
            <>
              <Ionicons name="person-add-outline" size={20} color={COLORS.textPrimary} />
              <Text style={styles.buttonText}>Tạo tài khoản tài xế</Text>
            </>
          )}
        </TouchableOpacity>
      </ScrollView>
    );
  }

  // 4. DANH SACH TAI XE (QUAN LY)
  return (
    <View style={styles.root}>
      <FlatList
        data={drivers}
        keyExtractor={(item, idx) => String(item.id || idx)}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={loadDrivers} tintColor={COLORS.primary} />
        }
        contentContainerStyle={styles.pageContent}
        ListHeaderComponent={
          <View style={styles.listHeader}>
            <View style={styles.topRow}>
              <Text style={styles.header} accessibilityRole="header">Quản lý tài xế</Text>
              {canWriteDriver && (
                <TouchableOpacity
                  style={[styles.button, styles.primaryButton]}
                  onPress={() => {
                    resetForm();
                    setMode("create");
                  }}
                  accessibilityRole="button"
                >
                  <Ionicons name="person-add-outline" size={18} color={COLORS.textPrimary} />
                  <Text style={styles.buttonText}>Thêm tài xế</Text>
                </TouchableOpacity>
              )}
            </View>

            {canRegisterFace && (
              <View style={styles.card}>
                <Text style={styles.name} accessibilityRole="header">Công cụ khuôn mặt</Text>
                <View style={styles.aiToolsRow}>
                  <TouchableOpacity
                    style={[styles.button, styles.secondaryButton, styles.aiTool]}
                    onPress={() => setMode("recognize_face")}
                    accessibilityRole="button"
                  >
                    <Ionicons name="scan-outline" size={18} color={COLORS.info} />
                    <Text style={styles.secondaryText}>Nhận diện khuôn mặt AI</Text>
                  </TouchableOpacity>
                  <TouchableOpacity
                    style={[styles.button, styles.secondaryButton, styles.aiTool, retraining && styles.busyButton]}
                    onPress={handleCleanAndRetrainAI}
                    disabled={retraining}
                    accessibilityRole="button"
                    accessibilityState={{ busy: retraining, disabled: retraining }}
                  >
                    {retraining ? (
                      <ActivityIndicator size="small" color={COLORS.info} />
                    ) : (
                      <Ionicons name="refresh-outline" size={18} color={COLORS.info} />
                    )}
                    <Text style={styles.secondaryText}>{retraining ? "Đang huấn luyện AI…" : "Làm sạch và huấn luyện AI"}</Text>
                  </TouchableOpacity>
                </View>
              </View>
            )}
          </View>
        }
        ListEmptyComponent={refreshing ? (
          <View style={styles.listHeader}>
            <SkeletonCard height={140} />
            <SkeletonCard height={140} />
          </View>
        ) : (
          <View style={styles.empty}>
            <Ionicons name="people-outline" size={32} color={COLORS.textMuted} />
            <Text style={styles.emptyText}>Chưa có tài xế nào.</Text>
          </View>
        )}
        renderItem={({ item }) => (
          <View style={styles.card}>
            <View style={styles.cardTop}>
              <View style={styles.avatar}>
                <Ionicons name="person-outline" size={22} color={COLORS.info} />
              </View>
              <View style={styles.identity}>
                <Text style={styles.name}>{item.ho_ten || `Tài xế #${item.id}`}</Text>
                <Text style={styles.driverId}>ID #{item.id}</Text>
              </View>
            </View>
            <View style={styles.driverDetails}>
              <View style={styles.detailRow}>
                <Ionicons name="call-outline" size={18} color={COLORS.textMuted} />
                <Text style={styles.meta}>SĐT: {item.so_dien_thoai || "Chưa có"}</Text>
              </View>
              <View style={styles.detailRow}>
                <Ionicons name="card-outline" size={18} color={COLORS.textMuted} />
                <Text style={styles.meta}>GPLX: {item.so_gplx_masked || item.so_gplx || "Chưa có"}</Text>
              </View>
              <View style={styles.detailRow}>
                <Ionicons name="location-outline" size={18} color={COLORS.textMuted} />
                <Text style={styles.meta}>Địa chỉ: {item.dia_chi || "Chưa cập nhật"}</Text>
              </View>
            </View>

            {canRegisterFace && (
              <TouchableOpacity
                style={[styles.button, styles.secondaryButton]}
                onPress={() => {
                  setSelectedDriver({ id: item.id, ho_ten: item.ho_ten });
                  setMode("register_face");
                }}
                accessibilityRole="button"
              >
                <Ionicons name="scan-outline" size={20} color={COLORS.info} />
                <Text style={styles.secondaryText}>Đăng ký khuôn mặt và xác thực CCCD</Text>
              </TouchableOpacity>
            )}
          </View>
        )}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: COLORS.bgCanvas },
  pageContent: {
    flexGrow: 1,
    alignSelf: "center",
    width: "100%",
    maxWidth: 680,
    paddingHorizontal: 16,
    paddingTop: 20,
    paddingBottom: 28,
    gap: 12,
  },
  topRow: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 10 },
  listHeader: { gap: 12 },
  backBar: {
    minHeight: 48,
    alignSelf: "flex-start",
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    paddingHorizontal: 14,
    paddingVertical: 8,
  },
  backText: { color: COLORS.info, fontWeight: "700", fontSize: 14, lineHeight: 20, flexShrink: 1 },
  header: { color: COLORS.textPrimary, ...TYPOGRAPHY.pageTitle, flexShrink: 1 },
  sub: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, flex: 1 },
  button: {
    minHeight: 48,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    paddingHorizontal: 12,
    paddingVertical: 10,
    borderRadius: RADIUS.button,
  },
  primaryButton: { backgroundColor: COLORS.primaryDark },
  secondaryButton: {
    backgroundColor: COLORS.surfaceElevated,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
  },
  buttonText: { color: COLORS.textPrimary, fontWeight: "700", fontSize: 14, lineHeight: 20, textAlign: "center", flexShrink: 1 },
  secondaryText: { color: COLORS.info, fontWeight: "700", fontSize: 14, lineHeight: 20, textAlign: "center", flexShrink: 1 },
  busyButton: { opacity: 0.68 },
  aiToolsRow: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  aiTool: { flexGrow: 1, flexBasis: 140 },
  cccdBadge: {
    flexDirection: "row",
    alignItems: "center",
    alignSelf: "flex-start",
    gap: 8,
    padding: 8,
    borderRadius: RADIUS.small,
    backgroundColor: COLORS.safeTint,
  },
  cccdTag: { ...TABULAR_NUMS, color: COLORS.safe, fontWeight: "700", fontSize: 14, lineHeight: 20, flexShrink: 1 },
  scannerBox: {
    alignSelf: "center",
    width: "100%",
    maxWidth: 396,
    aspectRatio: 1.1,
    borderRadius: RADIUS.card,
    overflow: "hidden",
    backgroundColor: COLORS.surfaceCard,
    borderWidth: 2,
    borderColor: COLORS.info,
  },
  scannerOverlay: { ...StyleSheet.absoluteFill, alignItems: "center", justifyContent: "center" },
  qrGuide: {
    width: "56%",
    maxWidth: 216,
    aspectRatio: 1,
    borderRadius: RADIUS.input,
    borderWidth: 3,
    borderColor: COLORS.info,
  },
  scannerHint: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 8,
    padding: 12,
    borderRadius: RADIUS.input,
    backgroundColor: COLORS.surfaceCard,
  },
  field: { gap: 6 },
  label: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, fontWeight: "700" },
  input: {
    minHeight: 50,
    backgroundColor: COLORS.surfaceElevated,
    color: COLORS.textPrimary,
    fontSize: 16,
    lineHeight: 24,
    borderRadius: RADIUS.input,
    padding: 12,
    borderWidth: 1,
    borderColor: COLORS.borderControl,
  },
  empty: {
    alignItems: "center",
    gap: 10,
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    padding: 24,
  },
  emptyText: { color: COLORS.textMuted, ...TYPOGRAPHY.body, textAlign: "center" },
  card: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    padding: 16,
    gap: 10,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
  },
  cardTop: { flexDirection: "row", alignItems: "center", gap: 12 },
  avatar: {
    width: 44,
    height: 44,
    backgroundColor: COLORS.primaryTint,
    borderRadius: RADIUS.input,
    justifyContent: "center",
    alignItems: "center",
  },
  identity: { flex: 1, minWidth: 0 },
  name: { color: COLORS.textPrimary, fontSize: 18, lineHeight: 26, fontWeight: "800" },
  driverId: { ...TABULAR_NUMS, color: COLORS.textMuted, fontSize: 14, lineHeight: 20 },
  driverDetails: { backgroundColor: COLORS.surfaceElevated, borderRadius: RADIUS.input, padding: 10, gap: 6 },
  detailRow: { flexDirection: "row", alignItems: "flex-start", gap: 8 },
  meta: { ...TABULAR_NUMS, color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, flexShrink: 1 },
});
