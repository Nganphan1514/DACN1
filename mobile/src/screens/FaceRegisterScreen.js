import React, { useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Image,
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

const TOTAL_SAMPLES = 60;
const CHUNK_SIZE = 6;
const MAX_CHUNKS = 22; // Toi da 22 lo (chup bu neu co tam bi mo hoac lech mat)
const IOS_FRAME_PIXEL_LIMIT = 4_000_000;
const OVERSIZED_FRAME_MESSAGE = "Khung hình camera vượt giới hạn 4 triệu pixel.";

function isOversizedIosPhoto(photo) {
  return Platform.OS === "ios" && photo.width * photo.height >= IOS_FRAME_PIXEL_LIMIT;
}

function getPoseInstruction(validCount) {
  if (validCount < 1) return "TẤM 1 (BẮT BUỘC): Nhìn THẲNG, mở mắt rõ, thấy ĐỦ NGŨ QUAN";
  if (validCount < 14) return "Nhìn THẲNG vào camera, giữ khuôn mặt trong khung";
  if (validCount < 26) return "Xoay mặt nhẹ sang TRÁI (vẫn giữ mặt trong khung)";
  if (validCount < 38) return "Xoay mặt nhẹ sang PHẢI (vẫn giữ mặt trong khung)";
  if (validCount < 49) return "Hơi NGẨNG mặt lên một chút (giữ mặt trong khung)";
  return "Hơi CÚI nhẹ rồi nhìn thẳng tự nhiên để hoàn tất 60 tấm";
}

export default function FaceRegisterScreen({
  targetDriverId,
  targetDriverName,
  onDone,
}) {
  const [permission, requestPermission] = useCameraPermissions();
  const cameraRef = useRef(null);
  const cancelRef = useRef(false);
  const [facing, setFacing] = useState("back");

  // step: 1 = Chup & xac thuc mat truoc CCCD | 2 = Thu thap 60 mau & Train AI | 3 = Ket qua
  const [step, setStep] = useState(1);
  const [cccdImage, setCccdImage] = useState(null);
  const [cccdPreview, setCccdPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [validCount, setValidCount] = useState(0);
  const [rejectedTotal, setRejectedTotal] = useState(0);
  const [firstFramePassed, setFirstFramePassed] = useState(false);
  const [phaseLabel, setPhaseLabel] = useState("");
  const [statusText, setStatusText] = useState(
    "Bước 1: Đưa mặt trước thẻ CCCD (có ảnh chân dung) vào khung và bấm chụp."
  );
  const [resultSummary, setResultSummary] = useState(null);

  if (!permission) {
    return <View style={styles.container} />;
  }

  if (!permission.granted) {
    return (
      <ScrollView style={styles.container} contentContainerStyle={styles.centerBox}>
        <View style={styles.permissionCard}>
          <Ionicons name="camera-outline" size={32} color={COLORS.info} />
          <Text style={styles.header} accessibilityRole="header">Cần quyền truy cập camera</Text>
          <Text style={styles.sub}>
            Quản lý cần mở camera để chụp ảnh chân dung trên CCCD và thu thập 60 mẫu khuôn mặt tài xế.
          </Text>
          <TouchableOpacity style={styles.btn} onPress={requestPermission} accessibilityRole="button">
            <Text style={styles.btnText}>Cấp quyền camera</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>
    );
  }

  async function handleCaptureCCCD() {
    if (!cameraRef.current || busy) return;
    setBusy(true);
    setStatusText("Đang chụp và phân tích ảnh chân dung trên thẻ CCCD...");
    try {
      const photo = await cameraRef.current.takePictureAsync({
        base64: true,
        quality: 0.72,
      });
      if (!photo?.base64) {
        setStatusText("Không chụp được ảnh CCCD. Vui lòng thử lại.");
        return;
      }

      if (isOversizedIosPhoto(photo)) {
        setStatusText(OVERSIZED_FRAME_MESSAGE);
        return;
      }

      const dataUrl = `data:image/jpeg;base64,${photo.base64}`;
      const res = await apiRequest("/api/admin/faces/verify-cccd", {
        method: "POST",
        timeoutMs: 25000,
        body: JSON.stringify({ cccd_image: dataUrl }),
      });

      if (res.data?.success) {
        setCccdImage(dataUrl);
        setCccdPreview(res.data?.data?.preview || dataUrl);
        setStatusText("✓ Đã phát hiện ảnh chân dung hợp lệ trên CCCD! Bấm tiếp tục để thu thập 60 mẫu.");
      } else {
        setStatusText(res.data?.message || "Không nhận diện được ảnh chân dung trên CCCD.");
        Alert.alert(
          "Chưa đọc được ảnh CCCD",
          res.data?.message || "Hãy chụp rõ mặt trước thẻ CCCD ở nơi đủ sáng, tránh lóa đèn."
        );
      }
    } catch (_e) {
      setStatusText("Lỗi kết nối máy chủ khi kiểm tra ảnh CCCD.");
      Alert.alert("Lỗi", "Không thể gửi ảnh CCCD lên máy chủ.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCapture60AndTrain() {
    if (!cameraRef.current || busy || !targetDriverId || !cccdImage) return;

    cancelRef.current = false;
    setBusy(true);
    setValidCount(0);
    setRejectedTotal(0);
    setFirstFramePassed(false);

    try {
      // =====================================================================
      // GIAI DOAN 1: CHUP & KIEM TRA NGHIEM NGAT TAM 1/60 (DU NGU QUAN + CCCD)
      // =====================================================================
      setPhaseLabel("Kiểm tra tấm 1/60 (Đủ ngũ quan + Khớp CCCD)");
      setStatusText("Đang chụp tấm đầu tiên — hãy nhìn THẲNG, mở mắt rõ, không che mặt...");

      const firstPhoto = await cameraRef.current.takePictureAsync({
        base64: true,
        quality: 0.72,
      });
      if (!firstPhoto?.base64) {
        setStatusText("Không chụp được tấm đầu tiên. Vui lòng thử lại.");
        return;
      }

      if (isOversizedIosPhoto(firstPhoto)) {
        setStatusText(OVERSIZED_FRAME_MESSAGE);
        return;
      }

      const startRes = await apiRequest("/api/admin/faces/session/start", {
        method: "POST",
        timeoutMs: 25000,
        body: JSON.stringify({
          tai_xe_id: targetDriverId,
          cccd_image: cccdImage,
          first_image: `data:image/jpeg;base64,${firstPhoto.base64}`,
          target_samples: TOTAL_SAMPLES,
        }),
      });

      if (!startRes.data?.success || !startRes.data?.data?.session_id) {
        const errMsg = startRes.data?.message || "Tấm đầu tiên chưa đạt chuẩn đủ ngũ quan.";
        setStatusText(errMsg);
        Alert.alert(
          startRes.data?.cccd_verified === false
            ? "Xác thực CCCD thất bại"
            : "Tấm 1/60 chưa đạt chuẩn ngũ quan",
          errMsg
        );
        return;
      }

      const sessionId = startRes.data.data.session_id;
      let accepted = startRes.data.data.accepted || 1;
      let totalRejected = 0;
      setFirstFramePassed(true);
      setValidCount(accepted);
      setStatusText(
        `✓ Tấm 1/60 đạt đủ ngũ quan & khớp CCCD (${startRes.data.data.cccd_similarity}%). Bắt đầu thu thập 59 góc xoay...`
      );

      // =====================================================================
      // GIAI DOAN 2: THU THAP 59 TAM CON LAI (XOAY DA GOC DO, BAT BUOC CO MAT)
      // =====================================================================
      for (let chunkIdx = 0; chunkIdx < MAX_CHUNKS && accepted < TOTAL_SAMPLES; chunkIdx++) {
        if (cancelRef.current) {
          setStatusText("Đã hủy quá trình thu thập khuôn mặt.");
          return;
        }

        const need = Math.min(CHUNK_SIZE, TOTAL_SAMPLES - accepted);
        const batchImages = [];

        setPhaseLabel(`Thu thập đa góc độ: ${accepted}/${TOTAL_SAMPLES} tấm hợp lệ`);
        for (let j = 0; j < need; j++) {
          if (cancelRef.current || !cameraRef.current) break;
          setStatusText(getPoseInstruction(accepted + j));
          const photo = await cameraRef.current.takePictureAsync({
            base64: true,
            quality: 0.45,
          });
          if (photo?.base64) {
            if (isOversizedIosPhoto(photo)) {
              setStatusText(OVERSIZED_FRAME_MESSAGE);
              return;
            }
            batchImages.push(`data:image/jpeg;base64,${photo.base64}`);
          }
          await new Promise((r) => setTimeout(r, 110));
        }

        if (cancelRef.current) {
          setStatusText("Đã hủy quá trình thu thập khuôn mặt.");
          return;
        }

        if (batchImages.length === 0) continue;

        const chunkRes = await apiRequest("/api/admin/faces/session/chunk", {
          method: "POST",
          timeoutMs: 25000,
          body: JSON.stringify({
            session_id: sessionId,
            images: batchImages,
          }),
        });

        if (!chunkRes.data?.success) {
          setStatusText(chunkRes.data?.message || "Lỗi gửi lô ảnh khuôn mặt.");
          Alert.alert("Gián đoạn", chunkRes.data?.message || "Mất kết nối khi gửi mẫu khuôn mặt.");
          return;
        }

        const cData = chunkRes.data.data || {};
        accepted = cData.total_accepted ?? accepted;
        totalRejected += cData.rejected_in_chunk || 0;
        setValidCount(accepted);
        setRejectedTotal(totalRejected);

        if ((cData.rejected_in_chunk || 0) > 0 && accepted < TOTAL_SAMPLES) {
          setStatusText(
            `Đã giữ ${accepted}/${TOTAL_SAMPLES} tấm sạch (tự loại ${totalRejected} ảnh mờ/mất mặt). ${getPoseInstruction(accepted)}`
          );
        }
      }

      if (accepted < 15) {
        Alert.alert(
          "Chưa đủ mẫu đạt chuẩn",
          `Chỉ thu thập được ${accepted}/${TOTAL_SAMPLES} tấm có khuôn mặt rõ nét. Hãy giữ mặt trong khung hình và thử lại.`
        );
        return;
      }

      // =====================================================================
      // GIAI DOAN 3: TU DONG LAM SACH LAN CUOI & TRAIN AI (LBPH + 128D)
      // =====================================================================
      setPhaseLabel("Đang tự động làm sạch & Train lại AI...");
      setStatusText(
        `Đã thu thập ${accepted}/${TOTAL_SAMPLES} tấm đạt chuẩn. Đang đối chiếu CCCD, lưu dataset và Train AI...`
      );

      const finishRes = await apiRequest("/api/admin/faces/session/finish", {
        method: "POST",
        timeoutMs: 60000,
        body: JSON.stringify({ session_id: sessionId }),
      });

      if (finishRes.data?.success) {
        setResultSummary(finishRes.data);
        setStep(3);
        setStatusText(finishRes.data.message || "Đăng ký & Train AI thành công!");
      } else {
        const msg = finishRes.data?.message || "Hoàn tất đăng ký & train AI thất bại.";
        setStatusText(msg);
        Alert.alert("Chưa hoàn tất", msg);
      }
    } catch (_e) {
      setStatusText("Lỗi kết nối máy chủ trong quá trình đăng ký & train AI.");
      Alert.alert("Lỗi", "Không thể kết nối máy chủ để hoàn tất đăng ký khuôn mặt.");
    } finally {
      setBusy(false);
      setPhaseLabel("");
    }
  }

  // BUOC 3: MAN HINH TONG KET KET QUA XAC THUC CCCD + LAM SACH + TRAIN AI
  if (step === 3 && resultSummary) {
    const stats = resultSummary.cleaning_stats || {};
    const train = resultSummary.train || {};
    const removedTotal =
      (stats.removed_blur || 0) +
      (stats.removed_lighting || 0) +
      (stats.removed_no_or_multi_face || 0) +
      (stats.removed_out_of_frame || 0) +
      (stats.removed_outlier || 0);

    return (
      <ScrollView style={styles.container} contentContainerStyle={styles.summaryContent}>
        <View style={styles.successBanner}>
          <Ionicons name="checkmark-circle" size={44} color={COLORS.safe} />
          <Text style={styles.successTitle} accessibilityRole="header">Đã đăng ký khuôn mặt</Text>
          <Text style={styles.driverLabel}>
            Tài xế: {targetDriverName || `#${targetDriverId}`} (ID #{targetDriverId})
          </Text>
        </View>

        <View style={styles.summaryCard}>
          <Text style={styles.cardHeading} accessibilityRole="header">Kiểm định tấm đầu và đối chiếu CCCD</Text>
          <View style={styles.summaryRow}>
            <Text style={styles.summaryKey}>Tấm 1 (Đủ ngũ quan chính diện)</Text>
            <Text style={[styles.summaryVal, { color: COLORS.safe }]}>✓ ĐẠT CHUẨN</Text>
          </View>
          <View style={styles.summaryRow}>
            <Text style={styles.summaryKey}>Xác thực với ảnh chân dung CCCD</Text>
            <Text style={[styles.summaryVal, { color: COLORS.primary }]}>
              ✓ KHỚP {resultSummary.cccd_similarity ?? "--"}%
            </Text>
          </View>
        </View>

        <View style={styles.summaryCard}>
          <Text style={styles.cardHeading} accessibilityRole="header">Làm sạch dữ liệu</Text>
          <View style={styles.summaryRow}>
            <Text style={styles.summaryKey}>Tổng khung hình đã quét</Text>
            <Text style={styles.summaryVal}>{stats.total_received ?? 0} ảnh</Text>
          </View>
          <View style={styles.summaryRow}>
            <Text style={styles.summaryKey}>Mẫu sạch lưu dataset_faces</Text>
            <Text style={[styles.summaryVal, { color: COLORS.safe }]}>
              {stats.kept ?? 0} ảnh chuẩn
            </Text>
          </View>
          <View style={styles.summaryRow}>
            <Text style={styles.summaryKey}>Tự động loại (mờ / tối / mất mặt / lệch)</Text>
            <Text style={[styles.summaryVal, { color: COLORS.caution }]}>
              {removedTotal} ảnh
            </Text>
          </View>
        </View>

        <View style={styles.summaryCard}>
          <Text style={styles.cardHeading} accessibilityRole="header">Huấn luyện AI (128D + LBPH)</Text>
          <View style={styles.summaryRow}>
            <Text style={styles.summaryKey}>Mô hình LBPH</Text>
            <Text style={[styles.summaryVal, { color: train.trained ? COLORS.safe : COLORS.caution }]}>
              {train.trained ? "✓ Đã cập nhật face_model.yml" : "Chưa train"}
            </Text>
          </View>
          <View style={styles.summaryRow}>
            <Text style={styles.summaryKey}>Quy mô dataset AI</Text>
            <Text style={styles.summaryVal}>
              {train.people ?? 0} tài xế • {train.images ?? 0} ảnh
            </Text>
          </View>
          <View style={styles.summaryRow}>
            <Text style={styles.summaryKey}>Vector 128D sẵn sàng</Text>
            <Text style={styles.summaryVal}>{train.embeddings_loaded ?? 0} vector</Text>
          </View>
        </View>

        <TouchableOpacity style={styles.btn} onPress={() => onDone && onDone()} accessibilityRole="button">
          <Ionicons name="checkmark-outline" size={20} color={COLORS.textPrimary} />
          <Text style={styles.btnText}>Hoàn tất và quay lại</Text>
        </TouchableOpacity>
      </ScrollView>
    );
  }

  return (
    <View style={styles.container}>
      <ScrollView style={styles.body} contentContainerStyle={styles.content} removeClippedSubviews={false}>
        <View style={styles.topRow}>
          <View style={styles.heading}>
            <Text style={styles.header} accessibilityRole="header">
              {step === 1 ? "Xác thực ảnh CCCD" : `Thu thập ${TOTAL_SAMPLES} mẫu khuôn mặt`}
            </Text>
            <Text style={styles.driverLabel}>
              Tài xế: {targetDriverName || `#${targetDriverId}`} (ID #{targetDriverId})
            </Text>
          </View>
          <TouchableOpacity
            style={[styles.flipBtn, busy && styles.disabledBtn]}
            onPress={() => setFacing((f) => (f === "back" ? "front" : "back"))}
            disabled={busy}
            accessibilityRole="button"
          >
            <Ionicons name="camera-reverse-outline" size={20} color={COLORS.textPrimary} />
            <Text style={styles.btnText}>Đổi camera</Text>
          </TouchableOpacity>
        </View>

        <View style={styles.stepRow}>
          <View style={[styles.stepPill, step === 1 && styles.stepPillActive, step > 1 && styles.stepPillDone]}>
            <Ionicons name={step > 1 ? "checkmark-circle-outline" : "card-outline"} size={18} color={step > 1 ? COLORS.safe : COLORS.info} />
            <Text style={styles.stepPillText}>1. Xác thực CCCD</Text>
          </View>
          <Ionicons name="chevron-forward" size={14} color={COLORS.textMuted} />
          <View style={[styles.stepPill, step === 2 && styles.stepPillActive]}>
            <Ionicons name="scan-outline" size={18} color={step === 2 ? COLORS.info : COLORS.textMuted} />
            <Text style={styles.stepPillText}>2. Thu mẫu</Text>
          </View>
        </View>

        {/* PREVIEW ANH CCCD NEU DA CHUP O BUOC 1 */}
        {step === 1 && cccdPreview ? (
          <View style={styles.previewWrap}>
            <Image source={{ uri: cccdPreview }} style={styles.cccdImg} resizeMode="contain" />
            <View style={styles.verifiedBadge}>
              <Ionicons name="shield-checkmark" size={18} color={COLORS.safe} />
              <Text style={styles.verifiedText}>Đã trích xuất khuôn mặt chân dung từ CCCD</Text>
            </View>
            <View style={styles.dualBtnRow}>
              <TouchableOpacity
                style={styles.secondaryBtn}
                onPress={() => {
                  setCccdImage(null);
                  setCccdPreview(null);
                  setStatusText("Đưa mặt trước thẻ CCCD vào khung hình và chụp lại.");
                }}
                accessibilityRole="button"
              >
                <Text style={styles.secondaryBtnText}>Chụp lại CCCD</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.btn, styles.wideBtn]}
                onPress={() => {
                  setStep(2);
                  setValidCount(0);
                  setRejectedTotal(0);
                  setFirstFramePassed(false);
                  setStatusText(
                    "Tấm 1/60 BẮT BUỘC nhìn thẳng thấy đủ ngũ quan (mắt, mày, mũi, miệng). Sau đó xoay nhẹ các góc mặt đến đủ 60 tấm."
                  );
                }}
                accessibilityRole="button"
              >
                <Text style={styles.btnText}>Tiếp tục thu mẫu</Text>
                <Ionicons name="arrow-forward" size={18} color={COLORS.textPrimary} />
              </TouchableOpacity>
            </View>
          </View>
        ) : (
          <>
            <View style={[styles.cameraWrap, step === 2 && firstFramePassed && styles.cameraVerified]}>
              <CameraView
                ref={cameraRef}
                style={StyleSheet.absoluteFill}
                facing={facing}
                pictureSize={Platform.OS === "ios" ? "1920x1080" : undefined}
              />
              <View pointerEvents="none" style={styles.overlayGuide}>
                {step === 1 ? (
                  <View style={styles.cccdFrame} />
                ) : (
                  <View
                    style={[
                      styles.faceOval,
                      firstFramePassed && { borderColor: COLORS.safe },
                    ]}
                  />
                )}
              </View>
            </View>

            <View style={styles.progressCard}>
              {step === 2 && (
                <View style={styles.progressHeader}>
                  <View style={styles.counter}>
                    <Text style={styles.counterText}>{validCount}/{TOTAL_SAMPLES} mẫu hợp lệ</Text>
                    {rejectedTotal > 0 && (
                      <Text style={styles.rejectedMini}>Đã lọc {rejectedTotal} ảnh lỗi</Text>
                    )}
                  </View>
                  {cccdPreview && (
                    <View style={styles.miniCccdBox}>
                      <Image source={{ uri: cccdPreview }} style={styles.miniCccdImg} />
                      <Ionicons name="checkmark-circle-outline" size={16} color={COLORS.safe} />
                      <Text style={styles.miniCccdLabel}>CCCD</Text>
                    </View>
                  )}
                </View>
              )}
              {step === 2 && (busy || validCount > 0) && (
                <>
                  <View
                    style={styles.progressTrack}
                    accessibilityRole="progressbar"
                    accessibilityLabel="Số mẫu hợp lệ"
                    accessibilityValue={{ text: `${validCount} trên ${TOTAL_SAMPLES}` }}
                  >
                    <View
                      style={[
                        styles.progressFill,
                        { width: `${Math.min(100, Math.round((validCount / TOTAL_SAMPLES) * 100))}%` },
                      ]}
                    />
                  </View>
                  {phaseLabel ? <Text style={styles.phaseText}>{phaseLabel}</Text> : null}
                </>
              )}
              <View style={styles.statusRow}>
                <Ionicons name={step === 1 ? "card-outline" : "scan-outline"} size={20} color={COLORS.info} />
                <Text style={styles.status}>{statusText}</Text>
              </View>
            </View>
          </>
        )}
      </ScrollView>
      {!(step === 1 && cccdPreview) && (
        <View style={styles.actions}>
          {step === 1 ? (
            <TouchableOpacity
              style={[styles.btn, busy && styles.disabledBtn]}
              onPress={handleCaptureCCCD}
              disabled={busy}
              accessibilityRole="button"
              accessibilityLabel="Chụp và xác thực ảnh CCCD"
            >
              {busy ? (
                <ActivityIndicator color={COLORS.textPrimary} />
              ) : (
                <>
                  <Ionicons name="camera-outline" size={20} color={COLORS.textPrimary} />
                  <Text style={styles.btnText}>Chụp và xác thực ảnh CCCD</Text>
                </>
              )}
            </TouchableOpacity>
          ) : (
            <View style={styles.dualBtnRow}>
              {busy ? (
                <TouchableOpacity
                  style={styles.cancelBtn}
                  onPress={() => {
                    cancelRef.current = true;
                  }}
                  accessibilityRole="button"
                >
                  <Ionicons name="stop-circle-outline" size={18} color={COLORS.textPrimary} />
                  <Text style={styles.btnText}>Dừng</Text>
                </TouchableOpacity>
              ) : (
                <TouchableOpacity
                  style={styles.secondaryBtn}
                  onPress={() => setStep(1)}
                  accessibilityRole="button"
                >
                  <Ionicons name="arrow-back" size={18} color={COLORS.textPrimary} />
                  <Text style={styles.secondaryBtnText}>CCCD</Text>
                </TouchableOpacity>
              )}
              <TouchableOpacity
                style={[styles.btn, styles.wideBtn, busy && styles.disabledBtn]}
                onPress={handleCapture60AndTrain}
                disabled={busy}
                accessibilityRole="button"
              >
                {busy ? (
                  <>
                    <ActivityIndicator color={COLORS.textPrimary} size="small" />
                    <Text style={styles.btnText}>
                      {validCount < TOTAL_SAMPLES
                        ? `Đang thu mẫu ${validCount}/${TOTAL_SAMPLES}…`
                        : "Đang làm sạch và huấn luyện AI…"}
                    </Text>
                  </>
                ) : (
                  <Text style={styles.btnText}>Thu {TOTAL_SAMPLES} mẫu và huấn luyện AI</Text>
                )}
              </TouchableOpacity>
            </View>
          )}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bgCanvas },
  body: { flex: 1 },
  content: { flexGrow: 1, paddingHorizontal: 16, paddingTop: 12, paddingBottom: 12, gap: 10 },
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
  topRow: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8 },
  heading: { flexGrow: 1, flexBasis: 144, minWidth: 0 },
  header: { color: COLORS.textPrimary, fontSize: 22, lineHeight: 30, fontWeight: "800" },
  driverLabel: { ...TABULAR_NUMS, color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, marginTop: 2 },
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
  stepRow: { flexDirection: "row", alignItems: "center", gap: 6 },
  stepPill: {
    flex: 1,
    minWidth: 0,
    minHeight: 42,
    flexDirection: "row",
    justifyContent: "center",
    alignItems: "center",
    gap: 6,
    padding: 6,
    borderRadius: RADIUS.input,
    backgroundColor: COLORS.surfaceCard,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
  },
  stepPillActive: { borderColor: COLORS.primary, backgroundColor: COLORS.primaryTint },
  stepPillDone: { borderColor: COLORS.safe, backgroundColor: COLORS.safeTint },
  stepPillText: { ...TABULAR_NUMS, color: COLORS.textPrimary, fontSize: 12, lineHeight: 18, fontWeight: "700", flexShrink: 1 },
  cameraWrap: {
    alignSelf: "center",
    width: "100%",
    maxWidth: 396,
    aspectRatio: 1.1,
    borderRadius: RADIUS.card,
    backgroundColor: COLORS.surfaceCard,
    overflow: "hidden",
    borderWidth: 2,
    borderColor: COLORS.info,
  },
  cameraVerified: { borderColor: COLORS.safe },
  overlayGuide: { ...StyleSheet.absoluteFill, justifyContent: "center", alignItems: "center" },
  cccdFrame: {
    width: "80%",
    maxWidth: 300,
    aspectRatio: 1.58,
    borderRadius: RADIUS.input,
    borderWidth: 3,
    borderColor: COLORS.info,
  },
  faceOval: {
    height: "74%",
    aspectRatio: 0.76,
    borderRadius: RADIUS.pill,
    borderWidth: 3,
    borderColor: COLORS.info,
  },
  previewWrap: { flexGrow: 1, gap: 10 },
  cccdImg: {
    flexGrow: 1,
    minHeight: 210,
    width: "100%",
    borderRadius: RADIUS.card,
    backgroundColor: COLORS.surfaceCard,
    borderWidth: 1,
    borderColor: COLORS.safe,
  },
  verifiedBadge: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    padding: 10,
    borderRadius: RADIUS.input,
    backgroundColor: COLORS.safeTint,
    borderWidth: 1,
    borderColor: COLORS.safe,
  },
  verifiedText: { color: COLORS.safe, fontWeight: "700", fontSize: 14, lineHeight: 20, flexShrink: 1 },
  progressCard: {
    padding: 12,
    gap: 8,
    borderRadius: RADIUS.card,
    backgroundColor: COLORS.surfaceCard,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
  },
  progressHeader: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8 },
  counter: { flexGrow: 1, flexBasis: 130, minWidth: 0 },
  counterText: { ...TABULAR_NUMS, color: COLORS.textPrimary, fontSize: 18, lineHeight: 26, fontWeight: "800" },
  rejectedMini: { ...TABULAR_NUMS, color: COLORS.caution, fontSize: 14, lineHeight: 20, marginTop: 2 },
  miniCccdBox: {
    flexDirection: "row",
    backgroundColor: COLORS.safeTint,
    borderRadius: RADIUS.small,
    padding: 4,
    gap: 5,
    alignItems: "center",
  },
  miniCccdImg: { width: 26, height: 32, borderRadius: 4 },
  miniCccdLabel: { color: COLORS.safe, fontSize: 12, lineHeight: 18, fontWeight: "700" },
  phaseText: { ...TABULAR_NUMS, color: COLORS.info, fontSize: 14, lineHeight: 20, fontWeight: "700" },
  progressTrack: { height: 8, borderRadius: RADIUS.pill, backgroundColor: COLORS.surfaceElevated, overflow: "hidden" },
  progressFill: { height: "100%", backgroundColor: COLORS.safe, borderRadius: RADIUS.pill },
  statusRow: { flexDirection: "row", alignItems: "flex-start", gap: 8 },
  status: { ...TABULAR_NUMS, color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, flex: 1 },
  actions: {
    paddingHorizontal: 16,
    paddingTop: 8,
    paddingBottom: 12,
    borderTopWidth: 1,
    borderTopColor: COLORS.borderSubtle,
  },
  dualBtnRow: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  secondaryBtn: {
    minHeight: 48,
    flexDirection: "row",
    gap: 6,
    backgroundColor: COLORS.surfaceElevated,
    borderWidth: 1,
    borderColor: COLORS.borderControl,
    borderRadius: RADIUS.button,
    padding: 10,
    justifyContent: "center",
    alignItems: "center",
  },
  secondaryBtnText: { color: COLORS.textSecondary, fontWeight: "700", fontSize: 14, lineHeight: 20, flexShrink: 1 },
  cancelBtn: {
    minHeight: 48,
    flexDirection: "row",
    gap: 6,
    backgroundColor: COLORS.dangerDark,
    borderRadius: RADIUS.button,
    padding: 10,
    justifyContent: "center",
    alignItems: "center",
  },
  btn: {
    minHeight: 48,
    flexDirection: "row",
    gap: 8,
    backgroundColor: COLORS.primaryDark,
    borderRadius: RADIUS.button,
    padding: 10,
    alignItems: "center",
    justifyContent: "center",
  },
  wideBtn: { flexGrow: 1, flexBasis: 140 },
  disabledBtn: { opacity: 0.68 },
  btnText: { ...TABULAR_NUMS, color: COLORS.textPrimary, fontWeight: "700", fontSize: 14, lineHeight: 20, textAlign: "center", flexShrink: 1 },
  summaryContent: { paddingHorizontal: 16, paddingTop: 12, paddingBottom: 24, gap: 12 },
  successBanner: {
    alignItems: "center",
    backgroundColor: COLORS.safeTint,
    borderWidth: 1,
    borderColor: COLORS.safe,
    borderRadius: RADIUS.card,
    padding: 16,
    gap: 4,
  },
  successTitle: { color: COLORS.textPrimary, fontSize: 22, lineHeight: 30, fontWeight: "800", textAlign: "center" },
  summaryCard: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    padding: 14,
    gap: 8,
  },
  cardHeading: { color: COLORS.info, fontSize: 16, lineHeight: 24, fontWeight: "800" },
  summaryRow: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 6 },
  summaryKey: { color: COLORS.textSecondary, fontSize: 14, lineHeight: 20, flexShrink: 1 },
  summaryVal: { ...TABULAR_NUMS, color: COLORS.textPrimary, fontSize: 14, lineHeight: 20, fontWeight: "800", flexShrink: 1 },
});
