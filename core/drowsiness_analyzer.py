from collections import deque
import time

from config.ai_config import (
    DROWSY_CONFIRM_TIME,
    DROWSY_THRESHOLD,
    EAR_THRESHOLD,
    HEAD_DOWN_CONFIRM_TIME,
    HEAD_DOWN_THRESHOLD,
    MAR_THRESHOLD,
    MIN_PERCLOS_FRAMES,
    PERCLOS_THRESHOLD,
    PITCH_LIMIT,
)

MAX_FRAME_SAMPLE_GAP = 2.0
FATIGUE_RESET_SECONDS = 3.0
EAR_ONLY_CLOSED_THRESHOLD = 0.15
EAR_ONLY_RESET_THRESHOLD = 0.25


class DrowsinessAnalyzer:
    """
    Bo phan tich trang thai tai xe da yeu to (4 cap do + Fatigue Score 0..100):
    - Ket hop xac suat 3 lop tu AI SVM (lam muot theo cua so truot 15 frame)
    - Theo doi nham mat keo dai, PERCLOS, tan suat chop mat/phut
    - Theo doi tan suat ngap that (>= 0.8s) trong 3 phut gan nhat
    - Theo doi guc dau (pitch) va mat tap trung / nhin lech duong (yaw)
    - Tich luy diem khi nham mat hoac guc dau, ve 0 sau 3 giay binh thuong
    """

    def __init__(
        self,
        ear_threshold=EAR_THRESHOLD,
        mar_threshold=MAR_THRESHOLD,
        pitch_limit=PITCH_LIMIT,
        yaw_limit=25.0,
        drowsy_threshold=DROWSY_THRESHOLD,
        head_down_threshold=HEAD_DOWN_THRESHOLD,
        perclos_threshold=PERCLOS_THRESHOLD,
        min_perclos_frames=MIN_PERCLOS_FRAMES,
        drowsy_confirm_time=DROWSY_CONFIRM_TIME,
        head_down_confirm_time=HEAD_DOWN_CONFIRM_TIME,
        distraction_confirm_time=2.5,
        yawn_confirm_time=0.8,
        ear_only_fatigue=False,
        yaw_clear_limit=None,
    ):
        self.ear_only_fatigue = ear_only_fatigue
        self.ear_threshold = EAR_ONLY_CLOSED_THRESHOLD if ear_only_fatigue else ear_threshold
        self.mar_threshold = mar_threshold
        self.pitch_limit = pitch_limit
        self.yaw_limit = yaw_limit
        self.yaw_clear_limit = yaw_limit if yaw_clear_limit is None else min(yaw_clear_limit, yaw_limit)
        self.drowsy_threshold = drowsy_threshold
        self.head_down_threshold = head_down_threshold
        self.perclos_threshold = perclos_threshold
        self.min_perclos_frames = min_perclos_frames
        self.drowsy_confirm_time = drowsy_confirm_time
        self.head_down_confirm_time = head_down_confirm_time
        self.distraction_confirm_time = distraction_confirm_time
        self.yawn_confirm_time = yawn_confirm_time

        self.eye_window = deque(maxlen=300)
        self.prob_window = deque(maxlen=15)
        self.blink_timestamps = deque()
        self.yawn_timestamps = deque()

        self.blink_count = 0
        self.drowsy_count = 0
        self.last_drowsy_count_time = 0.0
        self.fatigue_score = 0.0
        self.reset_counters()

    def reset_counters(self):
        self.reset_frame_continuity()
        self.eye_window.clear()
        self.prob_window.clear()
        self.blink_timestamps.clear()
        self.yawn_timestamps.clear()
        self.blink_count = 0
        self.drowsy_count = 0
        self.last_drowsy_count_time = 0.0
        self.fatigue_score = 0.0

    def reset_frame_continuity(self):
        self.last_frame_time = None
        self.drowsy_frames = 0
        self.head_down_frames = 0
        self.yawn_frames = 0
        self.drowsy_start_time = None
        self.head_down_start_time = None
        self.yawn_start_time = None
        self.yawn_counted_current = False
        self.fatigue_recovery_start = None
        self.eye_closed = False
        self.reset_distraction()

    def _prune_old_timestamps(self, now):
        while self.blink_timestamps and (now - self.blink_timestamps[0]) > 60.0:
            self.blink_timestamps.popleft()
        while self.yawn_timestamps and (now - self.yawn_timestamps[0]) > 180.0:
            self.yawn_timestamps.popleft()

    def reset_distraction(self):
        self.distraction_start_time = None
        self.distraction_direction = 0
        self.distraction_confirmed = False

    def update(
        self,
        ear,
        mar,
        pitch,
        yaw=0.0,
        prediction=None,
        confidence=0.0,
        probs=None,
        is_dangerous_hour=False,
        is_long_drive=False,
        now=None,
    ):
        now = time.time() if now is None else now
        if self.last_frame_time is not None and now - self.last_frame_time > MAX_FRAME_SAMPLE_GAP:
            self.reset_frame_continuity()
        self.last_frame_time = now
        self._prune_old_timestamps(now)

        # 1. Head down (Pitch)
        if pitch > self.pitch_limit:
            self.head_down_frames += 1
            if self.head_down_start_time is None:
                self.head_down_start_time = now
        else:
            self.head_down_frames = 0
            self.head_down_start_time = None

        # 2. Distraction / Looking away (Yaw)
        distraction_direction = int(yaw > self.yaw_limit) - int(yaw < -self.yaw_limit)
        if self.distraction_confirmed and yaw * self.distraction_direction > self.yaw_clear_limit:
            distraction_direction = self.distraction_direction
        if distraction_direction:
            if distraction_direction != self.distraction_direction:
                self.distraction_start_time = now
            self.distraction_direction = distraction_direction
        else:
            self.reset_distraction()

        distraction_duration = (
            (now - self.distraction_start_time)
            if self.distraction_start_time is not None
            else 0.0
        )
        is_distracted = distraction_duration >= self.distraction_confirm_time
        self.distraction_confirmed = is_distracted

        # 3. Blink & Eye closed duration
        if ear < self.ear_threshold:
            self.eye_window.append(1)
            if not self.eye_closed:
                self.eye_closed = True
                self.blink_count += 1
                self.blink_timestamps.append(now)
            self.drowsy_frames += 1
            if self.drowsy_start_time is None:
                self.drowsy_start_time = now
        else:
            self.eye_window.append(0)
            self.eye_closed = False
            self.drowsy_frames = 0
            self.drowsy_start_time = None

        eye_closed_duration = (
            (now - self.drowsy_start_time) if self.drowsy_start_time is not None else 0.0
        )

        # 4. PERCLOS
        if len(self.eye_window) >= self.min_perclos_frames:
            perclos = sum(self.eye_window) / len(self.eye_window)
        else:
            perclos = 0.0

        # 5. Yawn duration & frequency (trong 3 phut gan nhat)
        if mar > self.mar_threshold:
            self.yawn_frames += 1
            if self.yawn_start_time is None:
                self.yawn_start_time = now
                self.yawn_counted_current = False
            elif (
                not self.yawn_counted_current
                and (now - self.yawn_start_time) >= self.yawn_confirm_time
            ):
                self.yawn_timestamps.append(now)
                self.yawn_counted_current = True
        else:
            self.yawn_frames = 0
            self.yawn_start_time = None
            self.yawn_counted_current = False

        blink_rate_per_min = len(self.blink_timestamps)
        yawn_count_3m = len(self.yawn_timestamps)

        # 6. Lam muot xac suat 3 lop tu AI SVM
        if isinstance(probs, dict):
            p0 = float(probs.get(0, 0.0))
            p1 = float(probs.get(1, 0.0))
            p2 = float(probs.get(2, 0.0))
        elif prediction == 2:
            p2 = confidence / 100.0
            p0, p1 = max(0.0, 1.0 - p2), 0.0
        elif prediction == 1:
            p1 = confidence / 100.0
            p0, p2 = max(0.0, 1.0 - p1), 0.0
        else:
            p0, p1, p2 = 1.0, 0.0, 0.0

        self.prob_window.append((p0, p1, p2))
        n_probs = len(self.prob_window)
        avg_p_awake = sum(x[0] for x in self.prob_window) / n_probs
        avg_p_fatigue = sum(x[1] for x in self.prob_window) / n_probs
        avg_p_drowsy = sum(x[2] for x in self.prob_window) / n_probs

        # 7. Xac dinh cac dieu kien nguy hiem & phan biet RO:
        #    OPEN / BLINK (<0.45s) / EYES_CLOSED (nham mat tam thoi) / SLEEPING (ngu gat that)
        reasons = []

        min_sleep_eye_time = max(0.9, self.drowsy_confirm_time * 0.75)

        eye_closed_long_enough = (
            self.drowsy_start_time is not None
            and eye_closed_duration >= self.drowsy_confirm_time
            and self.drowsy_frames >= self.drowsy_threshold
        )
        head_down_long_enough = (
            not self.ear_only_fatigue
            and self.head_down_start_time is not None
            and (now - self.head_down_start_time) >= self.head_down_confirm_time
            and self.head_down_frames >= self.head_down_threshold
        )
        perclos_danger = (
            not self.ear_only_fatigue
            and len(self.eye_window) >= self.min_perclos_frames
            and perclos >= self.perclos_threshold
            and self.drowsy_frames >= 10
            and eye_closed_duration >= min_sleep_eye_time
        )
        ai_drowsy_confirmed = (
            not self.ear_only_fatigue
            and avg_p_drowsy >= 0.65
            and self.drowsy_frames >= 10
            and eye_closed_duration >= min_sleep_eye_time
        )
        eye_plus_head_nod = (
            not self.ear_only_fatigue
            and eye_closed_duration >= min_sleep_eye_time
            and pitch >= 10.0
        )

        is_real_drowsy = (
            eye_closed_long_enough
            or head_down_long_enough
            or perclos_danger
            or ai_drowsy_confirmed
            or eye_plus_head_nod
        )

        has_sustained_eye_closure = eye_closed_duration >= 0.45

        # Phan loai 4 trang thai mat: OPEN | BLINK | EYES_CLOSED | SLEEPING
        if is_real_drowsy:
            eye_state = "SLEEPING"
        elif has_sustained_eye_closure:
            eye_state = "EYES_CLOSED"
        elif self.eye_closed:
            eye_state = "BLINK"
        else:
            eye_state = "OPEN"

        is_eyes_closed_only = eye_state == "EYES_CLOSED"
        is_yawning = self.yawn_counted_current
        has_repeated_yawning = self.yawn_frames > 10 or (
            is_yawning and yawn_count_3m >= 2
        )
        has_fatigue_evidence = has_sustained_eye_closure or is_real_drowsy
        ai_fatigue_confirmed = (
            not self.ear_only_fatigue and has_fatigue_evidence and avg_p_fatigue >= 0.55
        )

        if eye_closed_long_enough:
            reasons.append("NHAM MAT LAU")
        elif is_eyes_closed_only:
            reasons.append("NHAM MAT TAM THOI")
        if head_down_long_enough or eye_plus_head_nod:
            reasons.append("GUC DAU")
        if perclos_danger:
            reasons.append("PERCLOS CAO")
        if ai_drowsy_confirmed:
            reasons.append("AI BUON NGU")
        if has_repeated_yawning:
            reasons.append("NGAP LIEN TUC")
        if has_sustained_eye_closure and blink_rate_per_min >= 26:
            reasons.append("CHOP MAT DAY")
        if ai_fatigue_confirmed and not has_repeated_yawning:
            reasons.append("AI MET MOI")
        if is_distracted:
            reasons.append("MAT TAP TRUNG")

        # 8. Giam sat du phong giu diem trong vung EAR chua ro trang thai mat.
        if self.ear_only_fatigue:
            if ear > EAR_ONLY_RESET_THRESHOLD:
                self.fatigue_score = 0.0
            elif has_fatigue_evidence:
                delta = 12.0 if is_real_drowsy else 1.5
                self.fatigue_score = min(100.0, self.fatigue_score + delta)
                if is_real_drowsy:
                    self.fatigue_score = max(70.0, self.fatigue_score)
        elif has_fatigue_evidence:
            self.fatigue_recovery_start = None
            delta = 12.0 if is_real_drowsy else 1.5
            if avg_p_fatigue >= 0.45:
                delta += avg_p_fatigue * 2.5
            if has_sustained_eye_closure:
                if avg_p_drowsy >= 0.50:
                    delta += avg_p_drowsy * 3.0
                if perclos > 0.30:
                    delta += perclos * 4.0
                if blink_rate_per_min >= 26:
                    delta += 1.0
            if is_dangerous_hour:
                delta += 0.3
            if is_long_drive:
                delta += 0.4
            self.fatigue_score = min(100.0, self.fatigue_score + delta)
            if is_real_drowsy:
                self.fatigue_score = max(70.0, self.fatigue_score)
        else:
            if self.fatigue_recovery_start is None:
                self.fatigue_recovery_start = now
            if now - self.fatigue_recovery_start >= FATIGUE_RESET_SECONDS:
                self.fatigue_score = 0.0
            else:
                decay = 0.8 if (is_dangerous_hour or is_long_drive) else 1.2
                self.fatigue_score = max(0.0, self.fatigue_score - decay)

        # 9. Phan loai 4 trang thai + risk_score tuong thich DB (0..10)
        risk_score = int(round(self.fatigue_score / 10.0))
        is_fatigued = (
            has_sustained_eye_closure and self.fatigue_score >= 30.0
            if self.ear_only_fatigue
            else self.fatigue_score >= 30.0 or has_repeated_yawning or ai_fatigue_confirmed
        )

        if is_real_drowsy:
            status = "BUON NGU"
            status_color = (0, 0, 255)
        elif is_distracted:
            status = "MAT TAP TRUNG"
            status_color = (0, 215, 255)
        elif is_fatigued:
            status = "MET MOI"
            status_color = (0, 165, 255)
        else:
            status = "TINH TAO"
            status_color = (0, 255, 0)

        if is_real_drowsy and (now - self.last_drowsy_count_time) > 5.0:
            self.drowsy_count += 1
            self.last_drowsy_count_time = now

        return {
            "status": status,
            "status_color": status_color,
            "eye_state": eye_state,
            "eye_closed_duration": round(eye_closed_duration, 2),
            "is_eyes_closed_only": is_eyes_closed_only,
            "fatigue_score": round(self.fatigue_score, 1),
            "risk_score": risk_score,
            "is_real_drowsy": is_real_drowsy,
            "is_distracted": is_distracted,
            "reasons": reasons,
            "perclos": perclos,
            "drowsy_frames": self.drowsy_frames,
            "head_down_frames": self.head_down_frames,
            "yawn_frames": self.yawn_frames,
            "blink_count": self.blink_count,
            "blink_rate_per_min": blink_rate_per_min,
            "yawn_count_3m": yawn_count_3m,
            "drowsy_count": self.drowsy_count,
            "ai_probs": {
                "awake": round(avg_p_awake * 100.0, 1),
                "fatigue": round(avg_p_fatigue * 100.0, 1),
                "drowsy": round(avg_p_drowsy * 100.0, 1),
            },
        }
