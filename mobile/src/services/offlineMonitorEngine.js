/**
 * On-device Offline Drowsiness Fallback & Alertness Check Engine.
 * Chay 100% cuc bo bang JS thuan (khong can mang, khong phu thuoc native ML)
 * de phong ngua khi camera tren xe hu VA dien thoai bi mat mang cung luc.
 */

export const OFFLINE_DEFAULTS = {
  failureThreshold: 2,
  alertnessIntervalMs: 45000,
  alertnessTimeoutMs: 10000,
  stillnessTriggerFrames: 12,
  stillnessDeltaThreshold: 0.06,
  darkByteSizeThreshold: 2600,
  darkStreakThreshold: 3,
};

/**
 * H3: Phan biet loi tam thoi (mat mang 0, timeout 408, qua tai 429, loi may chu 5xx)
 * voi loi xac thuc/du lieu (401, 403, 400, 413) de chuyen che do du phong dung luc.
 */
export function isTemporaryServerFailure(status) {
  const code = Number(status);
  return code === 0 || code === 408 || code === 429 || (code >= 500 && code < 600);
}

export function extractFrameFingerprint(base64Str) {
  const cleaned = String(base64Str || "").trim();
  const len = cleaned.length;
  if (len === 0) {
    return { byteSize: 0, samples: [] };
  }
  const byteSize = Math.floor((len * 3) / 4);
  const sampleCount = 24;
  const samples = [];
  // Bo qua phan header JPEG (~10% dau) de lay mau vung du lieu anh thuc
  const startOffset = Math.min(Math.floor(len * 0.15), Math.max(0, len - sampleCount));
  const span = Math.max(1, len - startOffset);
  for (let i = 0; i < sampleCount; i += 1) {
    const idx = Math.min(len - 1, startOffset + Math.floor((i * span) / sampleCount));
    samples.push(cleaned.charCodeAt(idx));
  }
  return { byteSize, samples };
}

export function computeFrameDelta(prevFp, currFp) {
  if (!prevFp || !currFp || !prevFp.samples.length || !currFp.samples.length) {
    return 1.0;
  }
  const sizeDiff =
    Math.abs(currFp.byteSize - prevFp.byteSize) /
    Math.max(1, prevFp.byteSize, currFp.byteSize);

  const count = Math.min(prevFp.samples.length, currFp.samples.length);
  let diffChars = 0;
  for (let i = 0; i < count; i += 1) {
    if (prevFp.samples[i] !== currFp.samples[i]) {
      diffChars += 1;
    }
  }
  const sampleDiff = diffChars / count;
  return Math.min(1, Number((sizeDiff * 0.45 + sampleDiff * 0.55).toFixed(4)));
}

export function createOfflineMonitorEngine(userConfig = {}) {
  const cfg = { ...OFFLINE_DEFAULTS, ...userConfig };

  let state = {
    offline: false,
    consecutiveFailures: 0,
    lastConfirmedAt: 0,
    checkActive: false,
    checkStartedAt: 0,
    checkPrompted: false,
    drowsyEscalatedForCurrentCheck: false,
    fatigueScore: 0,
    prevFingerprint: null,
    stillnessStreak: 0,
    darkStreak: 0,
  };

  function reset(now = Date.now()) {
    state = {
      offline: false,
      consecutiveFailures: 0,
      lastConfirmedAt: now,
      checkActive: false,
      checkStartedAt: 0,
      checkPrompted: false,
      drowsyEscalatedForCurrentCheck: false,
      fatigueScore: 0,
      prevFingerprint: null,
      stillnessStreak: 0,
      darkStreak: 0,
    };
  }

  function recordOnlineSuccess(now = Date.now()) {
    const wasOffline = state.offline;
    state.consecutiveFailures = 0;
    state.offline = false;
    state.checkActive = false;
    state.checkPrompted = false;
    state.drowsyEscalatedForCurrentCheck = false;
    state.stillnessStreak = 0;
    state.darkStreak = 0;
    state.lastConfirmedAt = now;
    return { transitionedToOnline: wasOffline, offline: false };
  }

  function recordNetworkFailure(now = Date.now()) {
    state.consecutiveFailures += 1;
    let enteredOffline = false;
    if (!state.offline && state.consecutiveFailures >= cfg.failureThreshold) {
      state.offline = true;
      state.lastConfirmedAt = now;
      state.checkActive = false;
      state.checkPrompted = false;
      state.drowsyEscalatedForCurrentCheck = false;
      state.stillnessStreak = 0;
      state.darkStreak = 0;
      enteredOffline = true;
    }
    return {
      enteredOffline,
      offline: state.offline,
      consecutiveFailures: state.consecutiveFailures,
    };
  }

  function confirmDriverAwake(now = Date.now()) {
    state.lastConfirmedAt = now;
    state.checkActive = false;
    state.checkStartedAt = 0;
    state.checkPrompted = false;
    state.drowsyEscalatedForCurrentCheck = false;
    state.stillnessStreak = 0;
    state.fatigueScore = Math.max(0, state.fatigueScore - 50);
    return {
      status: "TINH TAO",
      fatigue_score: state.fatigueScore,
      reasons: ["XAC NHAN TINH TAO OFFLINE"],
      offline: state.offline,
      checkActive: false,
      countdownSec: 0,
    };
  }

  function analyzeOfflineFrame(base64Str, now = Date.now()) {
    if (!state.lastConfirmedAt) {
      state.lastConfirmedAt = now;
    }

    const fp = extractFrameFingerprint(base64Str);
    const delta = computeFrameDelta(state.prevFingerprint, fp);
    state.prevFingerprint = fp;

    const reasons = [];
    let cameraObstructed = false;

    if (fp.byteSize > 0 && fp.byteSize < cfg.darkByteSizeThreshold) {
      state.darkStreak += 1;
    } else {
      state.darkStreak = 0;
    }

    if (state.darkStreak >= cfg.darkStreakThreshold) {
      cameraObstructed = true;
      reasons.push("CAMERA BI CHE / QUA TOI (OFFLINE)");
      state.fatigueScore = Math.min(80, state.fatigueScore + 8);
    }

    if (delta <= cfg.stillnessDeltaThreshold) {
      state.stillnessStreak += 1;
      if (state.stillnessStreak >= Math.floor(cfg.stillnessTriggerFrames / 2)) {
        state.fatigueScore = Math.min(85, state.fatigueScore + 6);
      }
    } else {
      state.stillnessStreak = 0;
      if (!state.checkActive && !cameraObstructed) {
        state.fatigueScore = Math.max(0, state.fatigueScore - 4);
      }
    }

    const duePeriodicCheck = now - state.lastConfirmedAt >= cfg.alertnessIntervalMs;
    const dueStillnessCheck = state.stillnessStreak >= cfg.stillnessTriggerFrames;

    let shouldPromptCheck = false;
    let shouldAlarmDrowsy = false;
    let shouldEnqueueEvent = false;

    if (!state.checkActive && (duePeriodicCheck || dueStillnessCheck)) {
      state.checkActive = true;
      state.checkStartedAt = now;
      state.checkPrompted = true;
      state.drowsyEscalatedForCurrentCheck = false;
      shouldPromptCheck = true;
      if (dueStillnessCheck) {
        reasons.push("KHUNG HINH BAT DONG LAU (OFFLINE)");
      } else {
        reasons.push("DEN GIO KIEM TRA TINH TAO OFFLINE");
      }
    }

    let countdownSec = 0;
    let status = cameraObstructed ? "CAMERA BI CHE" : "TINH TAO";

    if (state.checkActive) {
      const elapsedCheck = now - state.checkStartedAt;
      const remainingMs = Math.max(0, cfg.alertnessTimeoutMs - elapsedCheck);
      countdownSec = Math.ceil(remainingMs / 1000);

      if (elapsedCheck >= cfg.alertnessTimeoutMs) {
        // H5: Phan biet ro 'KHONG PHAN HOI' / 'OFFLINE_UNRESPONSIVE' voi 'BUON NGU' da xac minh qua camera AI
        status = "KHONG PHAN HOI";
        state.fatigueScore = 95;
        reasons.push("KHONG PHAN HOI KIEM TRA TINH TAO OFFLINE");
        shouldAlarmDrowsy = true;
        if (!state.drowsyEscalatedForCurrentCheck) {
          state.drowsyEscalatedForCurrentCheck = true;
          shouldEnqueueEvent = true;
        }
      } else {
        status = "MET MOI";
        state.fatigueScore = Math.max(state.fatigueScore, 60);
      }
    } else if (state.fatigueScore >= 45 && !cameraObstructed) {
      status = "MET MOI";
    }

    return {
      status,
      eventType: status === "KHONG PHAN HOI" ? "OFFLINE_UNRESPONSIVE" : cameraObstructed ? "CAMERA_OBSTRUCTED" : "MET_MOI",
      fatigue_score: Math.round(state.fatigueScore),
      risk_score: Math.min(10, Math.round(state.fatigueScore / 10)),
      ear: 0,
      mar: 0,
      pitch: 0,
      yaw: 0,
      reasons,
      offline: true,
      delta,
      cameraObstructed,
      checkActive: state.checkActive,
      countdownSec,
      shouldPromptCheck,
      shouldAlarmDrowsy,
      shouldEnqueueEvent,
    };
  }

  return {
    reset,
    recordOnlineSuccess,
    recordNetworkFailure,
    confirmDriverAwake,
    analyzeOfflineFrame,
    getState: () => ({ ...state }),
  };
}
