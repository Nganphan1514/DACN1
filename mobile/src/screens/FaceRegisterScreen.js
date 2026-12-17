import React, { useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Image,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { CameraView, useCameraPermissions } from "expo-camera";
import { apiRequest } from "../config/api";
import { COLORS, RADIUS } from "../theme/tokens";

const TOTAL_SAMPLES = 60;
const CHUNK_SIZE = 6;
const MAX_CHUNKS = 22; // Toi da 22 lo (chup bu neu co tam bi mo hoac lech mat)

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
      <View style={styles.centerBox}>
        <Ionicons name="camera-outline" size={44} color={COLORS.primary} style={{ marginBottom: 12 }} />
        <Text style={styles.title}>Cần quyền truy cập Camera</Text>
        <Text style={styles.sub}>
          Quản lý cần mở camera để chụp ảnh chân dung CCCD và thu thập 60 mẫu khuôn mặt tài xế.
        </Text>
        <TouchableOpacity style={styles.btn} onPress={requestPermission}>
          <Text style={styles.btnText}>CẤP QUYỀN CAMERA</Text>
        </TouchableOpacity>
      </View>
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
      <ScrollView style={styles.container} contentContainerStyle={{ paddingBottom: 32 }}>
        <View style={styles.successBanner}>
          <Ionicons name="checkmark-circle" size={44} color={COLORS.safe} />
          <Text style={styles.successTitle}>Đăng ký 60 mẫu & Train AI xong!</Text>
          <Text style={styles.driverLabel}>
            Tài xế: {targetDriverName || `#${targetDriverId}`} (ID #{targetDriverId})
          </Text>
        </View>

        <View style={styles.summaryCard}>
          <Text style={styles.cardHeading}>1. Kiểm định Tấm 1 & Đối chiếu CCCD</Text>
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
          <Text style={styles.cardHeading}>2. Tự động làm sạch dữ liệu (60 tấm)</Text>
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
          <Text style={styles.cardHeading}>3. Huấn luyện AI (128D + LBPH)</Text>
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

        <TouchableOpacity style={styles.btn} onPress={() => onDone && onDone()}>
          <Text style={styles.btnText}>HOÀN TẤT & QUAY LẠI</Text>
        </TouchableOpacity>
      </ScrollView>
    );
  }

  return (
    <View style={styles.container}>
      {/* HEADER */}
      <View style={styles.topRow}>
        <View style={{ flex: 1 }}>
          <Text style={styles.header}>
            {step === 1 ? "Bước 1/2: Xác thực ảnh CCCD" : `Bước 2/2: Thu thập ${TOTAL_SAMPLES} mẫu AI`}
          </Text>
          <Text style={styles.driverLabel}>
            Tài xế: {targetDriverName || `#${targetDriverId}`} (ID #{targetDriverId})
          </Text>
        </View>
        <TouchableOpacity
          style={styles.flipBtn}
          onPress={() => setFacing((f) => (f === "back" ? "front" : "back"))}
          disabled={busy}
        >
          <Ionicons name="camera-reverse-outline" size={16} color="#f8fafc" />
          <Text style={styles.flipText}>Đổi cam</Text>
        </TouchableOpacity>
      </View>

      {/* STEP PILLS */}
      <View style={styles.stepRow}>
        <View style={[styles.stepPill, step === 1 && styles.stepPillActive, step > 1 && styles.stepPillDone]}>
          <Text style={styles.stepPillText}>1. Chụp CCCD</Text>
        </View>
        <Ionicons name="chevron-forward" size={14} color={COLORS.textMuted} />
        <View style={[styles.stepPill, step === 2 && styles.stepPillActive]}>
          <Text style={styles.stepPillText}>2. 60 mẫu (Tấm 1 ngũ quan)</Text>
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
            >
              <Text style={styles.secondaryBtnText}>Chụp lại CCCD</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={[styles.btn, { flex: 1 }]}
              onPress={() => {
                setStep(2);
                setValidCount(0);
                setRejectedTotal(0);
                setFirstFramePassed(false);
                setStatusText(
                  "Tấm 1/60 BẮT BUỘC nhìn thẳng thấy đủ ngũ quan (mắt, mày, mũi, miệng). Sau đó xoay nhẹ các góc mặt đến đủ 60 tấm."
                );
              }}
            >
              <Text style={styles.btnText}>TIẾP TỤC CHỤP 60 MẪU →</Text>
            </TouchableOpacity>
          </View>
        </View>
      ) : (
        <>
          {/* CAMERA */}
          <View style={styles.cameraWrap}>
            <CameraView ref={cameraRef} style={styles.camera} facing={facing} />
            <View pointerEvents="none" style={styles.overlayGuide}>
              {step === 1 ? (
                <View style={styles.cccdFrame}>
                  <Text style={styles.guideLabel}>ĐẶT MẶT TRƯỚC THẺ CCCD VÀO KHUNG</Text>
                </View>
              ) : (
                <View
                  style={[
                    styles.faceOval,
                    firstFramePassed && { borderColor: COLORS.safe },
                  ]}
                />
              )}
            </View>

            {step === 2 && (
              <View style={styles.counterBadge}>
                <Text style={styles.counterText}>
                  {validCount}/{TOTAL_SAMPLES} tấm sạch
                </Text>
                {rejectedTotal > 0 && (
                  <Text style={styles.rejectedMini}>Đã lọc {rejectedTotal} lỗi</Text>
                )}
              </View>
            )}

            {step === 2 && cccdPreview && (
              <View style={styles.miniCccdBox}>
                <Image source={{ uri: cccdPreview }} style={styles.miniCccdImg} />
                <Text style={styles.miniCccdLabel}>CCCD ✓</Text>
              </View>
            )}
          </View>

          {/* PROGRESS BAR KHI DANG THU THAP 60 MAU */}
          {step === 2 && (busy || validCount > 0) && (
            <View style={{ marginBottom: 8 }}>
              {phaseLabel ? <Text style={styles.phaseText}>{phaseLabel}</Text> : null}
              <View style={styles.progressTrack}>
                <View
                  style={[
                    styles.progressFill,
                    { width: `${Math.min(100, Math.round((validCount / TOTAL_SAMPLES) * 100))}%` },
                  ]}
                />
              </View>
            </View>
          )}

          <Text style={styles.status}>{statusText}</Text>

          {step === 1 ? (
            <TouchableOpacity
              style={[styles.btn, busy && { opacity: 0.65 }]}
              onPress={handleCaptureCCCD}
              disabled={busy}
            >
              {busy ? (
                <ActivityIndicator color="#fff" />
              ) : (
                <Text style={styles.btnText}>CHỤP & XÁC THỰC ẢNH CCCD</Text>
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
                >
                  <Text style={styles.cancelBtnText}>Dừng</Text>
                </TouchableOpacity>
              ) : (
                <TouchableOpacity
                  style={styles.secondaryBtn}
                  onPress={() => setStep(1)}
                >
                  <Text style={styles.secondaryBtnText}>← CCCD</Text>
                </TouchableOpacity>
              )}
              <TouchableOpacity
                style={[styles.btn, { flex: 1 }, busy && { opacity: 0.75 }]}
                onPress={handleCapture60AndTrain}
                disabled={busy}
              >
                {busy ? (
                  <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
                    <ActivityIndicator color="#fff" size="small" />
                    <Text style={styles.btnText}>
                      {validCount < TOTAL_SAMPLES
                        ? `ĐANG THU THẬP ${validCount}/${TOTAL_SAMPLES}...`
                        : "ĐANG LÀM SẠCH & TRAIN AI..."}
                    </Text>
                  </View>
                ) : (
                  <Text style={styles.btnText}>BẮT ĐẦU THU THẬP {TOTAL_SAMPLES} MẪU & TRAIN</Text>
                )}
              </TouchableOpacity>
            </View>
          )}
        </>
      )}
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
    marginBottom: 10,
  },
  header: { color: "#fff", fontSize: 18, fontWeight: "800" },
  driverLabel: { color: "#22d3ee", fontSize: 13, fontWeight: "600", marginTop: 2 },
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
  stepRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    marginBottom: 12,
  },
  stepPill: {
    flex: 1,
    paddingVertical: 6,
    paddingHorizontal: 8,
    borderRadius: 10,
    backgroundColor: COLORS.surfaceCard,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    alignItems: "center",
  },
  stepPillActive: {
    borderColor: COLORS.primary,
    backgroundColor: COLORS.primaryTint,
  },
  stepPillDone: {
    borderColor: COLORS.safe,
    backgroundColor: COLORS.safeTint,
  },
  stepPillText: { color: COLORS.textPrimary, fontSize: 11, fontWeight: "700" },
  title: { color: "#fff", fontSize: 20, fontWeight: "800", marginBottom: 10 },
  sub: { color: "#94a3b8", textAlign: "center", marginBottom: 20, lineHeight: 20 },
  cameraWrap: {
    flex: 1,
    borderRadius: 22,
    overflow: "hidden",
    borderWidth: 2,
    borderColor: "#06b6d4",
    marginBottom: 10,
    position: "relative",
  },
  camera: { flex: 1 },
  overlayGuide: {
    ...StyleSheet.absoluteFillObject,
    justifyContent: "center",
    alignItems: "center",
  },
  cccdFrame: {
    width: "88%",
    aspectRatio: 1.58,
    borderRadius: 14,
    borderWidth: 2,
    borderStyle: "dashed",
    borderColor: "#38bdf8",
    justifyContent: "flex-end",
    alignItems: "center",
    paddingBottom: 10,
    backgroundColor: "rgba(2,6,23,0.12)",
  },
  guideLabel: {
    color: "#e0f2fe",
    fontSize: 11,
    fontWeight: "800",
    backgroundColor: "rgba(2,6,23,0.65)",
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 8,
  },
  faceOval: {
    width: 210,
    height: 270,
    borderRadius: 120,
    borderWidth: 2.5,
    borderColor: "#22d3ee",
    borderStyle: "dashed",
  },
  counterBadge: {
    position: "absolute",
    top: 12,
    left: 12,
    backgroundColor: "rgba(2,6,23,0.82)",
    borderRadius: 10,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderWidth: 1,
    borderColor: COLORS.primary,
  },
  counterText: { color: "#fff", fontSize: 12, fontWeight: "800" },
  rejectedMini: { color: COLORS.caution, fontSize: 10, fontWeight: "700", marginTop: 1 },
  miniCccdBox: {
    position: "absolute",
    top: 12,
    right: 12,
    backgroundColor: "rgba(2,6,23,0.82)",
    borderRadius: 10,
    padding: 4,
    borderWidth: 1,
    borderColor: COLORS.safe,
    alignItems: "center",
  },
  miniCccdImg: { width: 52, height: 64, borderRadius: 6 },
  miniCccdLabel: { color: COLORS.safe, fontSize: 10, fontWeight: "800", marginTop: 2 },
  previewWrap: {
    flex: 1,
    justifyContent: "space-between",
    gap: 14,
  },
  cccdImg: {
    flex: 1,
    width: "100%",
    borderRadius: 18,
    backgroundColor: COLORS.surfaceCard,
    borderWidth: 1,
    borderColor: COLORS.safe,
  },
  verifiedBadge: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    padding: 12,
    borderRadius: 12,
    backgroundColor: COLORS.safeTint,
    borderWidth: 1,
    borderColor: COLORS.safe,
  },
  verifiedText: { color: COLORS.safe, fontWeight: "700", fontSize: 13 },
  phaseText: { color: COLORS.primary, fontSize: 12, fontWeight: "700", marginBottom: 4, textAlign: "center" },
  progressTrack: {
    height: 7,
    borderRadius: 4,
    backgroundColor: COLORS.surfaceCard,
    overflow: "hidden",
  },
  progressFill: {
    height: "100%",
    backgroundColor: COLORS.safe,
  },
  status: {
    color: "#cbd5e1",
    textAlign: "center",
    marginBottom: 10,
    fontSize: 13,
    lineHeight: 18,
  },
  dualBtnRow: { flexDirection: "row", gap: 10 },
  secondaryBtn: {
    backgroundColor: COLORS.surfaceCard,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    borderRadius: 14,
    paddingHorizontal: 14,
    paddingVertical: 15,
    justifyContent: "center",
    alignItems: "center",
  },
  secondaryBtnText: { color: COLORS.textSecondary, fontWeight: "700", fontSize: 13 },
  cancelBtn: {
    backgroundColor: COLORS.dangerDark,
    borderRadius: 14,
    paddingHorizontal: 16,
    paddingVertical: 15,
    justifyContent: "center",
    alignItems: "center",
  },
  cancelBtnText: { color: "#fff", fontWeight: "800", fontSize: 13 },
  btn: {
    backgroundColor: "#0891b2",
    borderRadius: 14,
    paddingVertical: 15,
    paddingHorizontal: 16,
    alignItems: "center",
    justifyContent: "center",
  },
  btnText: { color: "#fff", fontWeight: "800", fontSize: 12.5, letterSpacing: 0.3 },
  successBanner: {
    alignItems: "center",
    backgroundColor: COLORS.safeTint,
    borderWidth: 1,
    borderColor: COLORS.safe,
    borderRadius: RADIUS.card,
    padding: 18,
    marginBottom: 14,
  },
  successTitle: { color: "#fff", fontSize: 18, fontWeight: "800", marginTop: 8 },
  summaryCard: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    padding: 15,
    marginBottom: 12,
    gap: 8,
  },
  cardHeading: { color: COLORS.primary, fontSize: 13, fontWeight: "800", marginBottom: 4 },
  summaryRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  summaryKey: { color: COLORS.textSecondary, fontSize: 13 },
  summaryVal: { color: COLORS.textPrimary, fontSize: 13, fontWeight: "800" },
});
