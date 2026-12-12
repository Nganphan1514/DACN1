import csv
import os

from ai.dataset_rules import (
    MAX_EYE_DIST_RATIO,
    MIN_EYE_DIST_RATIO,
    V2_COLUMNS,
    evaluate_face_distance,
    validate_sample_for_label,
)
from ai.review_dataset import analyze_dataset, clean_dataset_file, write_html_report


def test_face_distance_blocks_too_close_and_too_far():
    ok_close, code_close, _ = evaluate_face_distance(MAX_EYE_DIST_RATIO + 0.05)
    assert ok_close is False and code_close == "TOO_CLOSE"

    ok_far, code_far, _ = evaluate_face_distance(MIN_EYE_DIST_RATIO - 0.02)
    assert ok_far is False and code_far == "TOO_FAR"

    ok_mid, code_mid, _ = evaluate_face_distance(0.18)
    assert ok_mid is True and code_mid == "OK"


def test_validate_sample_enforces_action_per_label_and_distance():
    # Label 0 (Tinh tao): hop le khi mat mo, khong ngap, khong cui dau, khoang cach tot
    ok, _ = validate_sample_for_label(0, ear=0.30, mar=0.15, pitch=2.0, yaw=3.0, perclos=0.0, eye_dist_ratio=0.18, brightness=100)
    assert ok is True

    # Label 0 bi chan khi mat qua gan camera
    ok_near, reason_near = validate_sample_for_label(0, ear=0.30, mar=0.15, pitch=2.0, yaw=3.0, perclos=0.0, eye_dist_ratio=0.42, brightness=100)
    assert ok_near is False and "quá gần" in reason_near.lower()

    # Label 0 bi chan khi dang nham mat, nham 1 mat, PERCLOS cao, hoac dang ngap
    ok_blink, _ = validate_sample_for_label(0, ear=0.15, mar=0.15, pitch=0.0, yaw=0.0, eye_dist_ratio=0.18)
    assert ok_blink is False
    ok_one_eye, _ = validate_sample_for_label(0, ear=0.23, mar=0.15, pitch=0.0, yaw=0.0, eye_dist_ratio=0.18, left_ear=0.10, right_ear=0.35)
    assert ok_one_eye is False
    ok_perclos, _ = validate_sample_for_label(0, ear=0.28, mar=0.15, pitch=0.0, yaw=0.0, perclos=0.30, eye_dist_ratio=0.18)
    assert ok_perclos is False
    ok_yawn, _ = validate_sample_for_label(0, ear=0.30, mar=0.60, pitch=0.0, yaw=0.0, eye_dist_ratio=0.18)
    assert ok_yawn is False

    # Label 1 (Met/Ngap): bi chan neu dang hoan toan tinh tao, hop le khi ngap hoac lim dim
    ok_fake_fatigue, _ = validate_sample_for_label(1, ear=0.32, mar=0.10, pitch=0.0, yaw=0.0, perclos=0.0, eye_dist_ratio=0.18)
    assert ok_fake_fatigue is False
    ok_real_yawn, _ = validate_sample_for_label(1, ear=0.28, mar=0.58, pitch=2.0, yaw=0.0, perclos=0.0, eye_dist_ratio=0.18)
    assert ok_real_yawn is True

    # Label 2 (Buon ngu): bi chan khi mat mo to & khong guc dau, hop le khi nham mat hoac guc dau
    ok_fake_drowsy, _ = validate_sample_for_label(2, ear=0.31, mar=0.10, pitch=2.0, yaw=0.0, perclos=0.0, eye_dist_ratio=0.18)
    assert ok_fake_drowsy is False
    ok_real_drowsy, _ = validate_sample_for_label(2, ear=0.14, mar=0.10, pitch=4.0, yaw=0.0, perclos=0.5, eye_dist_ratio=0.18)
    assert ok_real_drowsy is True


def test_review_dataset_flags_anomalies_and_cleans_file(tmp_path):
    csv_file = tmp_path / "sample_v2.csv"
    html_file = tmp_path / "report.html"

    rows = [
        # 1. Hop le: Tinh tao
        {"EAR": "0.31", "MAR": "0.10", "Pitch": "1.0", "Yaw": "2.0", "PERCLOS": "0.0", "Label": "0", "SessionId": "s1", "EyeDistRatio": "0.19"},
        # 2. Loi: Mat qua gan camera
        {"EAR": "0.31", "MAR": "0.10", "Pitch": "1.0", "Yaw": "2.0", "PERCLOS": "0.0", "Label": "0", "SessionId": "s1", "EyeDistRatio": "0.45"},
        # 3. Loi: Nhan 2 nhung mat mo to
        {"EAR": "0.33", "MAR": "0.05", "Pitch": "0.0", "Yaw": "0.0", "PERCLOS": "0.0", "Label": "2", "SessionId": "s1", "EyeDistRatio": "0.19"},
        # 4. Hop le: Buon ngu
        {"EAR": "0.13", "MAR": "0.10", "Pitch": "18.0", "Yaw": "0.0", "PERCLOS": "0.6", "Label": "2", "SessionId": "s2", "EyeDistRatio": "0.20"},
        # 5. Loi: Trung lap hoan toan voi dong 1
        {"EAR": "0.31", "MAR": "0.10", "Pitch": "1.0", "Yaw": "2.0", "PERCLOS": "0.0", "Label": "0", "SessionId": "s2", "EyeDistRatio": "0.19"},
    ]
    with open(csv_file, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=V2_COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in V2_COLUMNS})

    backup_path, report = clean_dataset_file(str(csv_file), backup=True)
    assert os.path.exists(backup_path)
    assert report["total"] == 5
    assert report["valid_count"] == 2
    assert report["anomaly_count"] == 3

    write_html_report(report, str(html_file), str(csv_file))
    assert html_file.exists() and "Báo Cáo Review" in html_file.read_text(encoding="utf-8")

    with open(csv_file, "r", encoding="utf-8", newline="") as f:
        cleaned = list(csv.DictReader(f))
    assert len(cleaned) == 2
