import csv
from datetime import datetime
import os
import sys
import time
from collections import deque

import cv2
import numpy as np

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ai.dataset_rules import (
    MAX_EYE_DIST_RATIO,
    MIN_EYE_DIST_RATIO,
    V2_COLUMNS,
    compute_eye_distance_ratio,
    evaluate_face_distance,
    validate_sample_for_label,
)
from config.ai_config import CAMERA_SOURCE, EAR_THRESHOLD, FRAME_HEIGHT, FRAME_WIDTH
from detection.eye_calibration import EyeCalibration
from detection.head_pose import get_head_pose
from detection.mediapipe_detector import detect_face_features


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATASET_DIR = os.path.join(BASE_DIR, "dataset")
os.makedirs(DATASET_DIR, exist_ok=True)

V2_CSV_PATH = os.path.join(DATASET_DIR, "drowsiness_dataset_v2.csv")
LEGACY_CSV_PATH = os.path.join(DATASET_DIR, "drowsiness_dataset.csv")

LABEL_INFO = {
    0: ("TINH TAO", (0, 255, 0)),
    1: ("MET MOI / NGAP", (0, 165, 255)),
    2: ("BUON NGU", (0, 0, 255)),
}

TARGET_SAMPLES_PER_CLASS = 200
AUTO_SAVE_INTERVAL = 0.15  # ~6-7 mau sach moi giay khi dat rang buoc thao tac


def ensure_csv_files():
    if not os.path.exists(V2_CSV_PATH):
        with open(V2_CSV_PATH, mode="w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(V2_COLUMNS)
    else:
        # Tu dong nang cap header 7 cot cu len 12 cot moi ma khong mat du lieu cu
        try:
            with open(V2_CSV_PATH, mode="r", encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                existing_cols = list(reader.fieldnames or [])
                if existing_cols and existing_cols != V2_COLUMNS:
                    old_rows = list(reader)
                    with open(V2_CSV_PATH, mode="w", encoding="utf-8", newline="") as wf:
                        writer = csv.DictWriter(wf, fieldnames=V2_COLUMNS)
                        writer.writeheader()
                        for r in old_rows:
                            writer.writerow({c: r.get(c, "") for c in V2_COLUMNS})
        except Exception as e:
            print("Khong the kiem tra/nang cap header v2 CSV:", e)

    if not os.path.exists(LEGACY_CSV_PATH):
        with open(LEGACY_CSV_PATH, mode="w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(["EAR", "MAR", "Label"])


def count_existing_labels(csv_path):
    counts = {0: 0, 1: 0, 2: 0}
    if not os.path.exists(csv_path):
        return counts
    try:
        with open(csv_path, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                lbl = int(float(row["Label"]))
                if lbl in counts:
                    counts[lbl] += 1
    except Exception:
        pass
    return counts


def save_sample(
    ear,
    mar,
    pitch,
    yaw,
    perclos,
    label,
    session_id="sess-default",
    left_ear=None,
    right_ear=None,
    eye_dist_ratio=None,
    brightness=None,
):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(V2_CSV_PATH, mode="a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow([
            round(ear, 4),
            round(mar, 4),
            round(pitch, 2),
            round(yaw, 2),
            round(perclos, 4),
            int(label),
            session_id,
            round(left_ear, 4) if left_ear is not None else "",
            round(right_ear, 4) if right_ear is not None else "",
            round(eye_dist_ratio, 4) if eye_dist_ratio is not None else "",
            round(brightness, 1) if brightness is not None else "",
            ts,
        ])

    with open(LEGACY_CSV_PATH, mode="a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow([round(ear, 4), round(mar, 4), int(label)])


def open_camera():
    if isinstance(CAMERA_SOURCE, int):
        if os.name == "nt":
            cap = cv2.VideoCapture(CAMERA_SOURCE, cv2.CAP_DSHOW)
            if not cap.isOpened():
                cap = cv2.VideoCapture(CAMERA_SOURCE)
        else:
            cap = cv2.VideoCapture(CAMERA_SOURCE)
    else:
        cap = cv2.VideoCapture(CAMERA_SOURCE, cv2.CAP_FFMPEG)
        if not cap.isOpened():
            cap = cv2.VideoCapture(CAMERA_SOURCE)

    if not cap.isOpened():
        print(f"Khong mo duoc camera ({CAMERA_SOURCE})!", flush=True)
        sys.exit(1)

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return cap


def main():
    ensure_csv_files()
    counts = count_existing_labels(V2_CSV_PATH)
    calibrator = EyeCalibration(duration=3.0, reference_ear=0.30, min_samples=20)
    eye_window = deque(maxlen=150)

    cap = open_camera()
    window_name = "DACN1 - Thu thap Du lieu AI (v3 - Rang buoc thao tac)"
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)

    active_label = None  # None = dang tam dung ghi
    last_save_time = 0.0
    awake_eye_closed_until = 0.0  # Cooldown 0.5s sau khi nham mat trong luc thu nhan 0
    session_saved = 0
    rejected_count = 0
    last_gate_msg = "Chon nhan 0/1/2 de bat dau thu thap"
    last_gate_ok = True
    current_session_id = f"sess-{int(time.time())}"

    print("Da mo cong cu thu thap du lieu v3 (co rang buoc thao tac & khoang cach mat)!", flush=True)
    print(
        "Phim 0/A: TINH TAO | 1/Y: MET/NGAP | 2/D: BUON NGU | S: Luu 1 mau | "
        "SPACE: Dung | R: Calib lai (phien moi) | Q: Thoat",
        flush=True,
    )

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            frame = cv2.flip(frame, 1)
            h, w = frame.shape[:2]
            brightness = float(np.mean(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)))

            face_landmarks, raw_ear, mar, frame, left_ear, right_ear = detect_face_features(
                frame, return_eye_detail=True
            )

            ear = raw_ear
            pitch = 0.0
            yaw = 0.0
            perclos = 0.0
            eye_dist_ratio = 0.0
            dist_ok = False
            dist_code = "NO_FACE"
            dist_msg = "Khong tim thay mat"

            if face_landmarks is not None:
                eye_dist_ratio = compute_eye_distance_ratio(face_landmarks, w, h)
                dist_ok, dist_code, dist_msg = evaluate_face_distance(eye_dist_ratio)

                if not calibrator.ready:
                    # Chi calibrate khi khoang cach mat dat chuan
                    if dist_ok:
                        calibrator.update(left_ear, right_ear)
                else:
                    ear = calibrator.normalize_ear(left_ear, right_ear)

                pitch, yaw = get_head_pose(face_landmarks, w, h)
                eye_window.append(1 if ear < EAR_THRESHOLD else 0)
                perclos = sum(eye_window) / len(eye_window) if eye_window else 0.0

                now = time.time()
                # Neu dang thu nhan 0 (Tinh tao) ma nham mat -> khoa luu them 0.5s sau khi mo mat lai
                if calibrator.ready and active_label == 0 and (ear < EAR_THRESHOLD or min(left_ear, right_ear) < 0.18):
                    awake_eye_closed_until = now + 0.5

                if calibrator.ready and active_label is not None and (now - last_save_time) >= AUTO_SAVE_INTERVAL:
                    if active_label == 0 and now < awake_eye_closed_until:
                        valid, reason = False, "Dang cho mat mo on dinh sau khi nham/chop mat (0.5s)"
                    else:
                        valid, reason = validate_sample_for_label(
                            label=active_label,
                            ear=ear,
                            mar=mar,
                            pitch=pitch,
                            yaw=yaw,
                            perclos=perclos,
                            eye_dist_ratio=eye_dist_ratio,
                            brightness=brightness,
                            left_ear=left_ear,
                            right_ear=right_ear,
                        )
                    if valid:
                        save_sample(
                            ear=ear,
                            mar=mar,
                            pitch=pitch,
                            yaw=yaw,
                            perclos=perclos,
                            label=active_label,
                            session_id=current_session_id,
                            left_ear=left_ear,
                            right_ear=right_ear,
                            eye_dist_ratio=eye_dist_ratio,
                            brightness=brightness,
                        )
                        counts[active_label] += 1
                        session_saved += 1
                        last_save_time = now
                        last_gate_ok = True
                        last_gate_msg = f"DAT CHUAN -> DA LUU MAU #{session_saved}"
                    else:
                        rejected_count += 1
                        last_save_time = now
                        last_gate_ok = False
                        last_gate_msg = f"CHAN LUU: {reason}"

            # VE GIAO DIEN HUONG DAN
            if not calibrator.ready:
                prog = calibrator.progress_percent()
                cal_msg = (
                    f"CALIBRATING EYES: {prog}% (Nhin thang, mo mat binh thuong)"
                    if dist_ok or face_landmarks is None
                    else f"TAM DUNG CALIB: {dist_msg}"
                )
                cv2.putText(
                    frame,
                    cal_msg,
                    (20, 35),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.68,
                    (0, 255, 255) if dist_ok else (0, 0, 255),
                    2,
                )
            else:
                if active_label is not None:
                    lbl_name, lbl_color = LABEL_INFO[active_label]
                    cv2.putText(
                        frame,
                        f"DANG GHI CO RANG BUOC: [{active_label}] {lbl_name}",
                        (20, 35),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.78,
                        lbl_color,
                        2,
                    )
                else:
                    cv2.putText(
                        frame,
                        "TRANG THAI: TAM DUNG (Bam 0/1/2 de bat ghi tu dong)",
                        (20, 35),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.68,
                        (200, 200, 200),
                        2,
                    )

            dist_color = (0, 255, 0) if dist_ok else ((0, 0, 255) if dist_code == "TOO_CLOSE" else (0, 215, 255))
            hud_lines = [
                (f"EAR(norm): {ear:.3f} (L:{left_ear:.2f}/R:{right_ear:.2f}) | MAR: {mar:.3f} | PERCLOS: {perclos:.2f}", (255, 255, 255)),
                (f"Pitch: {pitch:.1f} | Yaw: {yaw:.1f} | Brightness: {brightness:.0f}", (255, 255, 255)),
                (
                    f"Khoang cach mat (EyeDistRatio): {eye_dist_ratio:.3f} [{MIN_EYE_DIST_RATIO:.2f}..{MAX_EYE_DIST_RATIO:.2f}] -> {dist_code}",
                    dist_color,
                ),
                (
                    f"Muc tieu ({TARGET_SAMPLES_PER_CLASS}/lop) -> [0]: {counts[0]} | [1]: {counts[1]} | [2]: {counts[2]}",
                    (255, 255, 255),
                ),
                (f"Phien {current_session_id}: Da luu +{session_saved} | Bi chan: {rejected_count}", (200, 230, 255)),
                (last_gate_msg, (0, 255, 0) if last_gate_ok else (0, 0, 255)),
                ("0/A: Tinh tao | 1/Y: Met/Ngap | 2/D: Buon ngu | S: Luu 1 mau | SPACE: Dung | R: Phien moi | Q: Thoat", (180, 200, 220)),
            ]

            y = 70
            for text, color in hud_lines:
                cv2.putText(frame, text, (20, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
                y += 26

            if face_landmarks is None:
                cv2.putText(
                    frame,
                    "KHONG TIM THAY KHUON MAT - KHONG LUU MAU RAC",
                    (20, y + 10),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 0, 255),
                    2,
                )

            cv2.imshow(window_name, frame)
            key = cv2.waitKey(1) & 0xFF

            if key == ord("q"):
                break
            elif key in (ord("0"), ord("a")):
                active_label = None if active_label == 0 else 0
            elif key in (ord("1"), ord("y")):
                active_label = None if active_label == 1 else 1
            elif key in (ord("2"), ord("d")):
                active_label = None if active_label == 2 else 2
            elif key == ord("s") and calibrator.ready and active_label is not None and face_landmarks is not None:
                valid, reason = validate_sample_for_label(
                    label=active_label,
                    ear=ear,
                    mar=mar,
                    pitch=pitch,
                    yaw=yaw,
                    perclos=perclos,
                    eye_dist_ratio=eye_dist_ratio,
                    brightness=brightness,
                    left_ear=left_ear,
                    right_ear=right_ear,
                )
                if valid:
                    save_sample(
                        ear=ear,
                        mar=mar,
                        pitch=pitch,
                        yaw=yaw,
                        perclos=perclos,
                        label=active_label,
                        session_id=current_session_id,
                        left_ear=left_ear,
                        right_ear=right_ear,
                        eye_dist_ratio=eye_dist_ratio,
                        brightness=brightness,
                    )
                    counts[active_label] += 1
                    session_saved += 1
                    last_gate_ok = True
                    last_gate_msg = f"LUU THU CONG THANH CONG (+{session_saved})"
                else:
                    rejected_count += 1
                    last_gate_ok = False
                    last_gate_msg = f"CHAN LUU: {reason}"
            elif key == ord(" "):
                active_label = None
            elif key == ord("r"):
                active_label = None
                calibrator.reset()
                eye_window.clear()
                current_session_id = f"sess-{int(time.time())}"
                last_gate_ok = True
                last_gate_msg = f"Da reset Eye Calibration cho phien moi ({current_session_id})"
                print(last_gate_msg, flush=True)
    finally:
        cap.release()
        cv2.destroyAllWindows()

    print(
        f"Hoan tat! Phien nay thu them {session_saved} mau (bi chan {rejected_count} mau sai/qua gan). Tong v2: {counts}",
        flush=True,
    )
    print("Goi y: chay 'python ai/review_dataset.py' de review & lam sach truoc khi train!", flush=True)


if __name__ == "__main__":
    main()
