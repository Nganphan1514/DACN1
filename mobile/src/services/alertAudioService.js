import { Platform, Vibration } from "react-native";
import * as Speech from "expo-speech";

let _audioCtx = null;
let _recordedAlert = null;
let _speechRequest = 0;

if (Platform.OS === "web" && typeof window !== "undefined") {
  window.speechSynthesis?.getVoices();
}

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

      osc.type = "triangle";
      osc.frequency.setValueAtTime(i % 2 === 0 ? frequency : frequency * 1.25, t0);
      gain.gain.setValueAtTime(0.001, t0);
      gain.gain.exponentialRampToValueAtTime(0.16, t0 + 0.035);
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

function playRecordedAlert(clip) {
  if (!clip || typeof window.Audio !== "function") return false;
  try {
    _recordedAlert ??= new window.Audio();
    _recordedAlert.pause();
    _recordedAlert.src = `/audio/vi/${clip}.mp3?v=2`;
    return _recordedAlert.play().then(() => true, () => false);
  } catch {
    return false;
  }
}

export function speakVietnamese(
  text,
  { rate = 0.98, pitch = 1.0, interrupt = false, clip, preferRecording = true } = {},
) {
  try {
    if (Platform.OS === "web") {
      const request = ++_speechRequest;
      const synthesis = window.speechSynthesis;
      if (interrupt) {
        synthesis?.cancel();
        _recordedAlert?.pause();
      }
      const voices = synthesis?.getVoices() ?? [];
      const voice = voices.find(({ lang }) => lang.toLowerCase() === "vi-vn")
        || voices.find(({ lang }) => /^vi(?:-|$)/i.test(lang));

      function speakWithBrowser(useRecordingOnError) {
        if (!voice || !window.SpeechSynthesisUtterance || request !== _speechRequest) return false;
        try {
          const message = new window.SpeechSynthesisUtterance(text);
          message.voice = voice;
          message.lang = voice.lang;
          message.rate = rate;
          message.pitch = pitch;
          if (useRecordingOnError) {
            message.onerror = ({ error }) => {
              if (request === _speechRequest && error !== "canceled" && error !== "interrupted") {
                void playRecordedAlert(clip);
              }
            };
          }
          synthesis.speak(message);
          return true;
        } catch {
          return false;
        }
      }

      if (preferRecording && clip) {
        return Promise.resolve(playRecordedAlert(clip)).then((started) => started || speakWithBrowser(false));
      }
      return speakWithBrowser(true) || playRecordedAlert(clip);
    }

    if (interrupt) {
      Speech.stop();
    }
    Speech.speak(text, {
      language: "vi-VN",
      rate,
      pitch,
    });
    return true;
  } catch (_e) {
    return Platform.OS === "web" ? playRecordedAlert(clip) : false;
  }
}

export function stopAllAlerts() {
  _speechRequest += 1;
  _recordedAlert?.pause();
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
    { interrupt: true, clip: "buon-ngu", preferRecording: !nearestStop && !offline }
  );
}

export function triggerDistractionAlert() {
  try {
    Vibration.vibrate([0, 250, 120, 250]);
  } catch (_e) {}
  playWebAlarmTone({ frequency: 760, durationMs: 180, pulses: 2, gapMs: 100 });
  speakVietnamese("Cảnh báo. Bạn đang mất tập trung. Hãy chú ý quan sát phía trước.", {
    clip: "mat-tap-trung",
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
    clip: "met-moi",
  });
}

export function triggerNetworkLostAlert() {
  try {
    Vibration.vibrate([0, 300, 150, 300]);
  } catch (_e) {}
  playWebAlarmTone({ frequency: 580, durationMs: 200, pulses: 2, gapMs: 120 });
  speakVietnamese(
    "Mất kết nối mạng. Đã chuyển sang chế độ giám sát ngoại tuyến dự phòng trên điện thoại.",
    { rate: 1.0, pitch: 1.0, interrupt: true, clip: "mat-ket-noi" }
  );
}

export function triggerNetworkRestoredAlert(syncedCount = 0) {
  const syncMsg =
    syncedCount > 0 ? ` Đã đồng bộ ${syncedCount} cảnh báo ngoại tuyến lên máy chủ.` : "";
  speakVietnamese(`Đã kết nối lại máy chủ AI.${syncMsg}`, {
    clip: "ket-noi-lai",
    preferRecording: syncedCount === 0,
  });
}

export function triggerAlertnessCheckPrompt() {
  try {
    Vibration.vibrate([0, 300, 150, 300]);
  } catch (_e) {}
  playWebAlarmTone({ frequency: 820, durationMs: 180, pulses: 2, gapMs: 120 });
  speakVietnamese(
    "Kiểm tra tỉnh táo ngoại tuyến. Vui lòng bấm nút xác nhận bạn đang tỉnh táo.",
    { interrupt: true, clip: "kiem-tra-tinh-tao" }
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
    clip: "camera-bi-che",
  });
}

export function triggerSpeakerSelfTest() {
  try {
    Vibration.vibrate([0, 200, 100, 200]);
  } catch (_e) {}
  playWebAlarmTone({ frequency: 880, durationMs: 200, pulses: 2, gapMs: 100 });
  return speakVietnamese("Hệ thống loa cảnh báo buồn ngủ ngoại tuyến đang hoạt động bình thường.", {
    rate: 1.0,
    pitch: 1.0,
    interrupt: true,
    clip: "thu-loa",
  });
}
