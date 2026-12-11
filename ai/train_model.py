import csv
import json
import os
from collections import Counter

import joblib
import numpy as np
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import (
    GroupKFold,
    GroupShuffleSplit,
    StratifiedKFold,
    cross_val_score,
    train_test_split,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V2_DATASET_PATH = os.path.join(BASE_DIR, "dataset", "drowsiness_dataset_v2.csv")
LEGACY_DATASET_PATH = os.path.join(BASE_DIR, "dataset", "drowsiness_dataset.csv")

MODEL_DIR = os.path.join(BASE_DIR, "model")
os.makedirs(MODEL_DIR, exist_ok=True)

MODEL_PATH = os.path.join(MODEL_DIR, "drowsy_model.pkl")
SCALER_PATH = os.path.join(MODEL_DIR, "scaler.pkl")
META_PATH = os.path.join(MODEL_DIR, "model_meta.json")

V2_FEATURES = ["EAR", "MAR", "Pitch", "Yaw", "PERCLOS"]
LEGACY_FEATURES = ["EAR", "MAR"]


def load_csv_rows(csv_path):
    with open(csv_path, mode="r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)
    return fieldnames, rows


def clean_outliers(rows, feature_cols):
    """
    Loc bo cac mau nhieu ro ret do chop mat luc bam phim hoac loi landmark:
    - Loai gia tri EAR <= 0 hoac NaN
    - Nhan 0 (Tinh tao): loai mau EAR < 0.16 (dinh chop mat)
    - Nhan 2 (Buon ngu): loai mau EAR > 0.28 (mat dang mo to)
    """
    before = len(rows)
    cleaned = []
    for row in rows:
        try:
            feats = [float(row[c]) for c in feature_cols]
            lbl = int(float(row["Label"]))
        except (KeyError, TypeError, ValueError):
            continue
        if any(np.isnan(v) or np.isinf(v) for v in feats):
            continue
        ear = feats[0]
        if ear <= 0:
            continue
        if lbl == 0 and ear < 0.16:
            continue
        if lbl == 2 and ear > 0.28:
            continue
        cleaned.append((feats, lbl, str(row.get("SessionId") or "")))

    removed = before - len(cleaned)
    print(f"Da loc {removed} mau nhieu (con lai {len(cleaned)} mau sach).")
    return cleaned


def choose_dataset():
    """
    Uu tien dataset v2 (5 dac trung) neu da thu du >= 150 mau va moi lop >= 30 mau.
    Nguoc lai dung dataset legacy (EAR, MAR).
    """
    if os.path.exists(V2_DATASET_PATH):
        cols, rows_v2 = load_csv_rows(V2_DATASET_PATH)
        if all(col in cols for col in V2_FEATURES + ["Label"]):
            counts = Counter()
            for r in rows_v2:
                try:
                    counts[int(float(r["Label"]))] += 1
                except (KeyError, TypeError, ValueError):
                    pass
            if len(rows_v2) >= 150 and len(counts) == 3 and min(counts.values()) >= 30:
                print(f"Su dung dataset v2 (5 dac trung): {V2_DATASET_PATH}")
                return cols, rows_v2, V2_FEATURES, "v2_5features"

    if not os.path.exists(LEGACY_DATASET_PATH):
        raise FileNotFoundError(f"Khong tim thay dataset: {LEGACY_DATASET_PATH}")

    print(f"Su dung dataset legacy (2 dac trung EAR, MAR): {LEGACY_DATASET_PATH}")
    cols, rows_legacy = load_csv_rows(LEGACY_DATASET_PATH)
    return cols, rows_legacy, LEGACY_FEATURES, "legacy_2features"


def train():
    cols, raw_rows, feature_cols, dataset_mode = choose_dataset()
    cleaned = clean_outliers(raw_rows, feature_cols)

    X = np.array([item[0] for item in cleaned], dtype=np.float64)
    y = np.array([item[1] for item in cleaned], dtype=int)
    session_ids = np.array([item[2] for item in cleaned], dtype=str)

    label_counts = Counter(int(v) for v in y)
    print("\n===== PHAN BO NHAN SAU KHI LAM SACH =====")
    for k in sorted(label_counts):
        print(f"  Label {k}: {label_counts[k]}")

    # P0+ REV-10: Chong Data Leakage giua cac frame cung phien/nguoi bang GroupKFold
    unique_sessions = {s for s in session_ids if s}
    has_groups = "SessionId" in cols and len(unique_sessions) >= 2
    groups = session_ids if has_groups else None

    if has_groups:
        gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
        train_idx, test_idx = next(gss.split(X, y, groups))
        X_train, X_test = X[train_idx], X[test_idx]
        y_train, y_test = y[train_idx], y[test_idx]
        cv_splits = min(5, len(unique_sessions))
        cv = GroupKFold(n_splits=cv_splits)
        cv_strategy = f"GroupKFold({cv_splits})_by_SessionId"
    else:
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42, stratify=y
        )
        cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        cv_strategy = "StratifiedKFold(5)_frame_level"

    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    # class_weight="balanced" khac phuc mat can bang giua lop Buon ngu (2) va lop 0/1
    model = SVC(
        kernel="rbf",
        probability=True,
        C=10,
        gamma="scale",
        class_weight="balanced",
        random_state=42,
    )

    print(f"\nDang train model SVM (balanced) | CV Strategy: {cv_strategy}...")
    model.fit(X_train_scaled, y_train)

    y_pred = model.predict(X_test_scaled)
    accuracy = accuracy_score(y_test, y_pred)

    # Fit StandardScaler rieng trong moi fold qua Pipeline de khong ro ri thong ke
    cv_pipe = make_pipeline(
        StandardScaler(),
        SVC(
            kernel="rbf",
            probability=True,
            C=10,
            gamma="scale",
            class_weight="balanced",
            random_state=42,
        ),
    )
    cv_scores = (
        cross_val_score(cv_pipe, X, y, cv=cv, groups=groups, scoring="f1_macro")
        if has_groups
        else cross_val_score(cv_pipe, X, y, cv=cv, scoring="f1_macro")
    )

    print("\n===== KET QUA =====")
    print(f"CV Strategy: {cv_strategy}")
    print(f"Test Accuracy: {accuracy * 100:.2f}%")
    print(f"CV Macro-F1: {cv_scores.mean() * 100:.2f}% (+/- {cv_scores.std() * 100:.2f}%)")
    print("\n===== CLASSIFICATION REPORT =====")
    print(classification_report(y_test, y_pred, target_names=["Tinh tao (0)", "Met/Ngap (1)", "Buon ngu (2)"]))
    print("===== CONFUSION MATRIX =====")
    print(confusion_matrix(y_test, y_pred))

    joblib.dump(model, MODEL_PATH)
    joblib.dump(scaler, SCALER_PATH)

    meta = {
        "dataset_mode": dataset_mode,
        "features": feature_cols,
        "cv_strategy": cv_strategy,
        "num_samples": int(len(cleaned)),
        "label_counts": {str(k): int(label_counts[k]) for k in sorted(label_counts)},
        "test_accuracy": round(float(accuracy) * 100, 2),
        "cv_macro_f1": round(float(cv_scores.mean()) * 100, 2),
    }
    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print(f"\nDa luu model -> {MODEL_PATH}")
    print(f"Da luu scaler -> {SCALER_PATH}")
    print(f"Da luu metadata -> {META_PATH}")


if __name__ == "__main__":
    train()
