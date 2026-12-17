import React, { useCallback, useEffect, useId, useImperativeHandle, useRef, useState } from "react";
import { StyleSheet, View } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { Text } from "../theme/Typography";
import { COLORS, RADIUS, TYPOGRAPHY } from "../theme/tokens";

function stopStream(stream) {
  stream?.getTracks().forEach((track) => track.stop());
}

export default function MonitorCamera({ cameraRef, children, monitoring, onReadyChange, style }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const requestRef = useRef(0);
  const deviceSelectId = useId();
  const [cameras, setCameras] = useState([]);
  const [activeCamera, setActiveCamera] = useState("");
  const [selectedCamera, setSelectedCamera] = useState("");
  const [loading, setLoading] = useState(true);
  const [cameraError, setCameraError] = useState("");

  const refreshCameras = useCallback(async () => {
    try {
      const request = requestRef.current;
      const devices = await navigator.mediaDevices.enumerateDevices();
      if (request !== requestRef.current) return;
      const inputs = devices.filter(({ kind, deviceId }) => kind === "videoinput" && deviceId);
      setCameras(inputs);
      setSelectedCamera((selected) => inputs.some(({ deviceId }) => deviceId === selected) ? selected : "");
    } catch {
      // Camera preview can still work when the browser cannot list cameras.
    }
  }, []);

  const openCamera = useCallback(async (deviceId) => {
    const request = ++requestRef.current;
    setLoading(true);
    setCameraError("");
    onReadyChange(false);
    try {
      const mediaDevices = navigator.mediaDevices;
      const nextStream = await mediaDevices.getUserMedia({
        audio: false,
        video: {
          width: { ideal: 1280 },
          height: { ideal: 720 },
          ...(deviceId ? { deviceId: { exact: deviceId } } : { facingMode: { ideal: "user" } }),
        },
      });
      const video = videoRef.current;
      if (request !== requestRef.current || !video) {
        stopStream(nextStream);
        return;
      }

      const previousStream = streamRef.current;
      streamRef.current = nextStream;
      video.srcObject = nextStream;
      stopStream(previousStream);

      const track = nextStream.getVideoTracks()[0];
      const currentId = track.getSettings().deviceId || deviceId || "";
      setActiveCamera(currentId);
      setSelectedCamera(currentId);
      track.addEventListener("ended", () => {
        if (streamRef.current !== nextStream) return;
        streamRef.current = null;
        if (videoRef.current) videoRef.current.srcObject = null;
        setActiveCamera("");
        setSelectedCamera("");
        setCameraError("Camera đã ngắt kết nối. Hãy kết nối lại hoặc chọn camera khác.");
        onReadyChange(false);
      }, { once: true });
      void refreshCameras();
    } catch {
      if (request !== requestRef.current) return;
      const hasPreviousCamera = Boolean(streamRef.current?.active);
      setCameraError(hasPreviousCamera
        ? "Không mở được camera đã chọn. Camera hiện tại vẫn hoạt động."
        : "Không mở được camera. Kiểm tra kết nối và quyền camera của trình duyệt.");
      onReadyChange(hasPreviousCamera && videoRef.current?.readyState >= 2);
      void refreshCameras();
    } finally {
      if (request === requestRef.current) setLoading(false);
    }
  }, [onReadyChange, refreshCameras]);

  useEffect(() => {
    const mediaDevices = navigator.mediaDevices;
    void openCamera();
    mediaDevices?.addEventListener?.("devicechange", refreshCameras);
    return () => {
      requestRef.current += 1;
      mediaDevices?.removeEventListener?.("devicechange", refreshCameras);
      const stream = streamRef.current;
      streamRef.current = null;
      stopStream(stream);
    };
  }, [openCamera, refreshCameras]);

  useImperativeHandle(cameraRef, () => ({
    async takePictureAsync({ quality }) {
      const video = videoRef.current;
      if (!streamRef.current?.active || !video || video.readyState < 2 || !video.videoWidth) return null;

      const canvas = document.createElement("canvas");
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      const context = canvas.getContext("2d", { alpha: false });
      if (!context) return null;
      context.drawImage(video, 0, 0);
      return {
        base64: canvas.toDataURL("image/jpeg", quality),
        width: canvas.width,
        height: canvas.height,
      };
    },
  }), []);

  const canChooseCamera = cameras.length > 1 || (!activeCamera && cameras.length > 0);
  const activeCameraName = cameras.find(({ deviceId }) => deviceId === activeCamera)?.label;
  const changeDisabled = monitoring || loading || !selectedCamera || selectedCamera === activeCamera;

  return (
    <>
      {canChooseCamera ? (
        <View style={styles.card}>
          <View style={styles.cameraInfo}>
            <View style={styles.cameraIcon}>
              <Ionicons name="videocam-outline" size={20} color={COLORS.info} />
            </View>
            <View style={styles.cameraName}>
              <label htmlFor={deviceSelectId} style={domStyles.label}>Camera</label>
              {activeCameraName ? (
                <Text numberOfLines={1} accessibilityLiveRegion="polite" style={styles.hint}>
                  Đang dùng {activeCameraName}
                </Text>
              ) : null}
            </View>
          </View>
          <View style={styles.controls}>
            <select
              id={deviceSelectId}
              style={domStyles.select}
              value={selectedCamera}
              onChange={(event) => setSelectedCamera(event.currentTarget.value)}
              disabled={monitoring || loading}
            >
              <option value="" disabled>Chọn camera</option>
              {cameras.map(({ deviceId, label }, index) => (
                <option key={deviceId} value={deviceId}>{label || `Camera ${index + 1}`}</option>
              ))}
            </select>
            <button
              type="button"
              style={changeDisabled ? domStyles.disabledButton : domStyles.button}
              disabled={changeDisabled}
              onClick={() => openCamera(selectedCamera)}
            >
              Đổi camera
            </button>
          </View>
          {monitoring ? <Text style={styles.hint}>Tạm dừng giám sát để đổi camera.</Text> : null}
        </View>
      ) : null}
      {loading ? <Text accessibilityLiveRegion="polite" style={styles.hint}>Đang mở camera…</Text> : null}
      {cameraError ? (
        <View style={styles.card}>
          <Text accessibilityRole="alert" style={styles.hint}>{cameraError}</Text>
          {!activeCamera && !canChooseCamera ? (
            <button type="button" style={domStyles.button} disabled={monitoring || loading} onClick={() => openCamera()}>
              Mở lại camera
            </button>
          ) : null}
        </View>
      ) : null}
      <View style={style}>
        <video
          ref={videoRef}
          autoPlay
          muted
          playsInline
          style={domStyles.video}
          onPlaying={() => onReadyChange(Boolean(streamRef.current?.active))}
        />
        {children}
      </View>
    </>
  );
}

const control = {
  minHeight: 44,
  padding: "0 14px",
  color: COLORS.textPrimary,
  backgroundColor: COLORS.surfaceElevated,
  border: `1px solid ${COLORS.borderControl}`,
  borderRadius: RADIUS.button,
  fontFamily: `${TYPOGRAPHY.family}, sans-serif`,
  fontSize: TYPOGRAPHY.control.fontSize,
  fontWeight: TYPOGRAPHY.control.fontWeight,
};

const styles = StyleSheet.create({
  card: {
    padding: 12, gap: 10, backgroundColor: COLORS.surfaceCard,
    borderWidth: 1, borderColor: COLORS.borderElevated, borderRadius: RADIUS.card,
  },
  cameraInfo: { flexDirection: "row", alignItems: "center", gap: 10 },
  cameraIcon: {
    width: 40, height: 40, borderRadius: RADIUS.input, backgroundColor: COLORS.primaryTint,
    alignItems: "center", justifyContent: "center",
  },
  cameraName: { flex: 1, minWidth: 0 },
  controls: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: 8 },
  hint: { color: COLORS.textSecondary, ...TYPOGRAPHY.body },
});

const domStyles = {
  label: {
    color: COLORS.textPrimary, fontFamily: `${TYPOGRAPHY.family}, sans-serif`,
    fontSize: TYPOGRAPHY.control.fontSize, fontWeight: TYPOGRAPHY.control.fontWeight,
  },
  select: { ...control, minWidth: 0, maxWidth: "100%", flex: "1 1 180px", colorScheme: "dark" },
  button: {
    ...control, backgroundColor: COLORS.primaryDark, borderColor: COLORS.primaryDark, cursor: "pointer",
  },
  disabledButton: { ...control, color: COLORS.textMuted, cursor: "not-allowed" },
  video: { position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover" },
};
