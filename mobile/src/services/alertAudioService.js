import { Platform, Vibration } from "react-native";
import * as Speech from "expo-speech";

let _audioCtx = null;

function playWebAlarmTone({ frequency = 920, durationMs = 260, pulses = 3, gapMs = 120 } = {}) {
  if (Platform.OS !== "web" || typeof window === "undefined") return;
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    if (!_audioCtx) {
      _audioCtx = new AudioCtx();
    }
    if (_audioCtx.state === "suspended") {
      _audioCtx.resume().catch(() => {});
    }

    const startBase = _audioCtx.currentTime;
    for (let i = 0; i < pulses; i += 1) {
      const osc = _audioCtx.createOscillator();
      const gain = _audioCtx.createGain();
      const t0 = startBase + (i * (durationMs + gapMs)) / 1000;
      const t1 = t0 + durationMs / 1000;

      osc.type = "square";
      osc.frequency.setValueAtTime(i % 2 === 0 ? frequency : frequency * 1.25, t0);
      gain.gain.setValueAtTime(0.001, t0);
      gain.gain.exponentialRampToValueAtTime(0.28, t0 + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, t1);

      osc.connect(gain);
      gain.connect(_audioCtx.destination);
      osc.start(t0);
      osc.stop(t1 + 0.01);
    }
  } catch (_e) {
    // Web Audio API may be blocked before user gesture
  }
}

function speakVietnamese(text, { rate = 1.0, pitch = 1.0, interrupt = false } = {}) {
  try {
    if (interrupt) {
      Speech.stop();
    }
    Speech.speak(text, {
      language: "vi-VN",
      rate,
      pitch,
    });
  } catch (_e) {}
}

export function stopAllAlerts() {
  try {
    Speech.stop();
  } catch (_e) {}
  try {
    if (Platform.OS !== "web") {
      Vibration.cancel();
    }
  } catch (_e) {}
}

export function triggerDrowsyAlarm({ nearestStop = null, offline = false } = {}) {
  try {
    Vibration.vibrate([0, 500, 150, 500, 150, 600]);
  } catch (_e) {}
  playWebAlarmTone({ frequency: 980, durationMs: 260, pulses: 4, gapMs: 110 });

  const restMsg = nearestStop
    ? ` Gần đây có ${nearestStop.name}, cách khoảng ${nearestStop.distance_km} ki lô mét.`
    : "";
  const prefix = offline ? "Cảnh báo khẩn cấp chế độ ngoại tuyến." : "Cảnh báo khẩn cấp.";
  speakVietnamese(
    `${prefix} Tài xế đang buồn ngủ. Hãy dừng xe nghỉ ngơi ngay lập tức.${restMsg}`,
    { rate: 1.08, pitch: 1.12, interrupt: true }
  );
}

export function triggerDistractionAlert() {
  try {
    Vibration.vibrate([0, 250, 120, 250]);
  } catch (_e) {}
  playWebAlarmTone({ frequency: 760, durationMs: 180, pulses: 2, gapMs: 100 });
  speakVietnamese("Cảnh báo. Bạn đang mất tập trung. Hãy chú ý quan sát phía trước.", {
    rate: 1.02,
    pitch: 1.05,
  });
}

export function triggerFatigueAlert() {
  try {
    Vibration.vibrate(220);
  } catch (_e) {}
  playWebAlarmTone({ frequency: 660, durationMs: 160, pulses: 1, gapMs: 80 });
  speakVietnamese("Bạn có dấu hiệu mệt mỏi. Hãy chú ý lái xe an toàn.", {
    rate: 1.0,
    pitch: 1.0,
  });
}

export function triggerNetworkLostAlert() {
  try {
    Vibration.vibrate([0, 300, 150, 300]);
  } catch (_e) {}
  playWebAlarmTone({ frequency: 580, durationMs: 200, pulses: 2, gapMs: 120 });
  speakVietnamese(
    "Mất kết nối mạng. Đã chuyển sang chế độ giám sát ngoại tuyến dự phòng trên điện thoại.",
    { rate: 1.0, pitch: 1.0, interrupt: true }
  );
}

export function triggerNetworkRestoredAlert(syncedCount = 0) {
  const syncMsg =
    syncedCount > 0 ? ` Đã đồng bộ ${syncedCount} cảnh báo ngoại tuyến lên máy chủ.` : "";
  speakVietnamese(`Đã kết nối lại máy chủ AI.${syncMsg}`, {
    rate: 1.0,
    pitch: 1.0,
  });
}

export function triggerAlertnessCheckPrompt() {
  try {
    Vibration.vibrate([0, 300, 150, 300]);
  } catch (_e) {}
  playWebAlarmTone({ frequency: 820, durationMs: 180, pulses: 2, gapMs: 120 });
  speakVietnamese(
    "Kiểm tra tỉnh táo ngoại tuyến. Vui lòng bấm nút xác nhận bạn đang tỉnh táo.",
    { rate: 1.04, pitch: 1.06, interrupt: true }
  );
}

export function triggerCameraObstructedAlert() {
  try {
    Vibration.vibrate(250);
  } catch (_e) {}
  playWebAlarmTone({ frequency: 620, durationMs: 160, pulses: 2, gapMs: 100 });
  speakVietnamese("Camera điện thoại bị che hoặc quá tối. Hãy kiểm tra vị trí đặt máy.", {
    rate: 1.0,
    pitch: 1.0,
  });
}

export function triggerSpeakerSelfTest() {
  try {
    Vibration.vibrate([0, 200, 100, 200]);
  } catch (_e) {}
  playWebAlarmTone({ frequency: 880, durationMs: 200, pulses: 2, gapMs: 100 });
  speakVietnamese("Hệ thống loa cảnh báo buồn ngủ ngoại tuyến đang hoạt động bình thường.", {
    rate: 1.0,
    pitch: 1.0,
    interrupt: true,
  });
}
