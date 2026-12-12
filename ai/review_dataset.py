"""
Cong cu Review & Lam sach Dataset AI truoc khi Train (DACN1).

Chuc nang:
1. Kiem tra toan bo mau trong dataset/drowsiness_dataset_v2.csv theo quy tac rang buoc thao tac & khoang cach mat.
2. Thong ke phan bo dac trung (min / mean / median / max) theo tung lop 0/1/2 va canh bao mat can bang / 1 SessionId.
3. Xuat bao cao HTML truc quan tai exports/dataset_review_report.html de xem tren trinh duyet.
4. Che do --interactive: duyet tung mau bat thuong de Xoa / Doi nhan / Giu lai.
5. Che do --clean: sao luu file goc va tu dong xuat file sach loai bo toan bo mau loi & trung lap.

Cach dung:
  python ai/review_dataset.py                  # Xem bao cao tong quan + xuat HTML
  python ai/review_dataset.py --interactive    # Review tung mau loi va sua/xoa thu cong
  python ai/review_dataset.py --clean          # Tu dong backup va lam sach dataset
"""

import argparse
from collections import Counter
import csv
from datetime import datetime
import html
import os
import shutil
import statistics
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ai.dataset_rules import V2_COLUMNS, validate_sample_for_label

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_INPUT = os.path.join(BASE_DIR, "dataset", "drowsiness_dataset_v2.csv")
DEFAULT_HTML = os.path.join(BASE_DIR, "exports", "dataset_review_report.html")

LABEL_NAMES = {
    0: "Tỉnh táo (0)",
    1: "Mệt/Ngáp (1)",
    2: "Buồn ngủ (2)",
}


def load_dataset(csv_path):
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"Không tìm thấy file dataset: {csv_path}")
    with open(csv_path, mode="r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)
    return fieldnames, rows


def save_dataset(csv_path, fieldnames, rows):
    cols = fieldnames if fieldnames else list(V2_COLUMNS)
    with open(csv_path, mode="w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow({c: r.get(c, "") for c in cols})


def analyze_dataset(rows):
    """
    Phan tich toan bo dataset:
    - Tach danh sach mau hop le (valid_indices) va mau vi pham (anomalies)
    - Tinh thong ke phan bo EAR, MAR, Pitch, Yaw, PERCLOS theo tung nhan
    - Phat hien trung lap gan tuyet doi (exact duplicate feature+label)
    """
    anomalies = []
    valid_indices = []
    label_counts = Counter()
    valid_label_counts = Counter()
    reason_counts = Counter()
    sessions = Counter()
    per_label_vals = {0: [], 1: [], 2: []}
    seen_fingerprints = set()

    for idx, row in enumerate(rows):
        line_no = idx + 2  # +1 header, +1 1-based
        sess = str(row.get("SessionId") or "").strip()
        if sess:
            sessions[sess] += 1

        try:
            lbl = int(float(row.get("Label", -1)))
        except (TypeError, ValueError):
            lbl = -1

        if lbl in (0, 1, 2):
            label_counts[lbl] += 1

        ok, reason = validate_sample_for_label(
            label=row.get("Label"),
            ear=row.get("EAR"),
            mar=row.get("MAR"),
            pitch=row.get("Pitch", 0.0) or 0.0,
            yaw=row.get("Yaw", 0.0) or 0.0,
            perclos=row.get("PERCLOS", 0.0) or 0.0,
            eye_dist_ratio=row.get("EyeDistRatio"),
            brightness=row.get("Brightness"),
            left_ear=row.get("LeftEAR"),
            right_ear=row.get("RightEAR"),
        )

        if ok:
            fp = (
                round(float(row.get("EAR", 0)), 4),
                round(float(row.get("MAR", 0)), 4),
                round(float(row.get("Pitch", 0) or 0), 2),
                round(float(row.get("Yaw", 0) or 0), 2),
                round(float(row.get("PERCLOS", 0) or 0), 4),
                lbl,
            )
            if fp in seen_fingerprints:
                ok = False
                reason = "Trùng lặp hoàn toàn với mẫu đã có"
            else:
                seen_fingerprints.add(fp)

        if ok:
            valid_indices.append(idx)
            valid_label_counts[lbl] += 1
            per_label_vals[lbl].append(
                {
                    "EAR": float(row["EAR"]),
                    "MAR": float(row["MAR"]),
                    "Pitch": float(row.get("Pitch") or 0.0),
                    "Yaw": float(row.get("Yaw") or 0.0),
                    "PERCLOS": float(row.get("PERCLOS") or 0.0),
                }
            )
        else:
            reason_counts[reason] += 1
            anomalies.append(
                {
                    "index": idx,
                    "line_no": line_no,
                    "label": lbl,
                    "reason": reason,
                    "row": row,
                }
            )

    stats = {}
    for lbl in (0, 1, 2):
        items = per_label_vals[lbl]
        if not items:
            stats[lbl] = None
            continue
        stats[lbl] = {}
        for feat in ("EAR", "MAR", "Pitch", "Yaw", "PERCLOS"):
            arr = [it[feat] for it in items]
            stats[lbl][feat] = {
                "min": round(min(arr), 3),
                "mean": round(statistics.mean(arr), 3),
                "median": round(statistics.median(arr), 3),
                "max": round(max(arr), 3),
            }

    warnings = []
    if len(sessions) < 2:
        warnings.append(
            f"Dataset chỉ có {len(sessions)} SessionId -> nên thu thêm ở nhiều phiên/người khác nhau (nhấn phím R) để dùng GroupKFold chống data leakage."
        )
    if valid_label_counts:
        min_cls = min(valid_label_counts.get(k, 0) for k in (0, 1, 2))
        max_cls = max(valid_label_counts.get(k, 0) for k in (0, 1, 2))
        if min_cls < 50:
            warnings.append(
                f"Lớp ít mẫu sạch nhất chỉ có {min_cls} mẫu (< 50). Nên thu bổ sung để mô hình học ổn định."
            )
        if min_cls > 0 and max_cls / min_cls > 2.5:
            warnings.append(
                f"Dữ liệu mất cân bằng giữa các lớp (nhiều nhất {max_cls} vs ít nhất {min_cls})."
            )

    return {
        "total": len(rows),
        "valid_count": len(valid_indices),
        "anomaly_count": len(anomalies),
        "valid_indices": valid_indices,
        "anomalies": anomalies,
        "label_counts": dict(label_counts),
        "valid_label_counts": dict(valid_label_counts),
        "reason_counts": dict(reason_counts),
        "sessions": dict(sessions),
        "stats": stats,
        "warnings": warnings,
    }


def clean_dataset_file(csv_path, backup=True):
    """
    Sao luu file goc va ghi de bang tap mau sach da qua kiem dinh rang buoc.
    Tra ve (backup_path, summary_dict).
    """
    fieldnames, rows = load_dataset(csv_path)
    report = analyze_dataset(rows)
    backup_path = None
    if backup:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = f"{os.path.splitext(csv_path)[0]}.backup_{ts}.csv"
        shutil.copy2(csv_path, backup_path)

    clean_rows = [rows[i] for i in report["valid_indices"]]
    save_dataset(csv_path, fieldnames, clean_rows)
    return backup_path, report


def write_html_report(report, output_path, source_path):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    esc = html.escape

    warnings_html = "".join(
        f'<div class="warn">⚠ {esc(w)}</div>' for w in report["warnings"]
    ) or '<div class="ok">✓ Không có cảnh báo nghiêm trọng về cấu trúc tập dữ liệu.</div>'

    reason_rows = "".join(
        f"<tr><td>{esc(r)}</td><td><b>{c}</b></td></tr>"
        for r, c in sorted(report["reason_counts"].items(), key=lambda x: -x[1])
    ) or "<tr><td colspan='2'>Không có mẫu lỗi nào!</td></tr>"

    stats_rows = ""
    for lbl in (0, 1, 2):
        st = report["stats"].get(lbl)
        if not st:
            stats_rows += f"<tr><td>{esc(LABEL_NAMES[lbl])}</td><td colspan='5'>Chưa có mẫu sạch</td></tr>"
            continue
        stats_rows += (
            f"<tr><td><b>{esc(LABEL_NAMES[lbl])}</b> ({report['valid_label_counts'].get(lbl, 0)} mẫu)</td>"
            + "".join(
                f"<td>{st[f]['min']} / <b>{st[f]['median']}</b> / {st[f]['max']}</td>"
                for f in ("EAR", "MAR", "Pitch", "Yaw", "PERCLOS")
            )
            + "</tr>"
        )

    sample_anomalies = report["anomalies"][:200]
    anomaly_rows = "".join(
        f"<tr>"
        f"<td>{a['line_no']}</td>"
        f"<td>{esc(LABEL_NAMES.get(a['label'], str(a['label'])))}</td>"
        f"<td>{esc(str(a['row'].get('EAR', '')))}</td>"
        f"<td>{esc(str(a['row'].get('MAR', '')))}</td>"
        f"<td>{esc(str(a['row'].get('Pitch', '')))}</td>"
        f"<td>{esc(str(a['row'].get('Yaw', '')))}</td>"
        f"<td>{esc(str(a['row'].get('EyeDistRatio', '-')))}</td>"
        f"<td class='bad'>{esc(a['reason'])}</td>"
        f"</tr>"
        for a in sample_anomalies
    ) or "<tr><td colspan='8'>Tất cả các mẫu đều hợp lệ!</td></tr>"

    doc = f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<title>Báo Cáo Review Dataset AI — DACN1</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; margin: 24px; }}
  h1, h2 {{ color: #f8fafc; }}
  .grid {{ display: grid; grid-template-columns: repeat(4, minmax(150px, 1fr)); gap: 12px; margin: 16px 0; }}
  .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 14px; }}
  .card .val {{ font-size: 28px; font-weight: 800; margin-top: 6px; }}
  .ok {{ background: #064e3b; border: 1px solid #10b981; padding: 10px 14px; border-radius: 10px; margin: 8px 0; }}
  .warn {{ background: #451a03; border: 1px solid #f59e0b; padding: 10px 14px; border-radius: 10px; margin: 8px 0; }}
  .bad {{ color: #fda4af; }}
  table {{ width: 100%; border-collapse: collapse; background: #1e293b; border-radius: 10px; overflow: hidden; margin-top: 10px; }}
  th, td {{ border-bottom: 1px solid #334155; padding: 8px 10px; text-align: left; font-size: 13px; }}
  th {{ background: #0b1220; color: #94a3b8; text-transform: uppercase; font-size: 11px; }}
</style>
</head>
<body>
  <h1>Báo Cáo Review &amp; Kiểm Định Dataset AI (DACN1)</h1>
  <p>Nguồn: <code>{esc(source_path)}</code> • Thời gian: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}</p>

  <div class="grid">
    <div class="card"><div>Tổng số mẫu</div><div class="val">{report['total']}</div></div>
    <div class="card"><div>Mẫu hợp lệ (sạch)</div><div class="val" style="color:#34d399">{report['valid_count']}</div></div>
    <div class="card"><div>Mẫu lỗi / lệch nhãn</div><div class="val" style="color:#fb7185">{report['anomaly_count']}</div></div>
    <div class="card"><div>Số SessionId</div><div class="val" style="color:#38bdf8">{len(report['sessions'])}</div></div>
  </div>

  <h2>1. Cảnh báo chất lượng</h2>
  {warnings_html}

  <h2>2. Phân bố đặc trưng mẫu sạch (Min / Median / Max)</h2>
  <table>
    <thead><tr><th>Lớp</th><th>EAR</th><th>MAR</th><th>Pitch</th><th>Yaw</th><th>PERCLOS</th></tr></thead>
    <tbody>{stats_rows}</tbody>
  </table>

  <h2>3. Tổng hợp lý do bị gắn cờ lỗi</h2>
  <table>
    <thead><tr><th>Lý do</th><th>Số mẫu</th></tr></thead>
    <tbody>{reason_rows}</tbody>
  </table>

  <h2>4. Danh sách mẫu cần review (hiển thị tối đa 200 dòng đầu)</h2>
  <table>
    <thead><tr><th>Dòng</th><th>Nhãn</th><th>EAR</th><th>MAR</th><th>Pitch</th><th>Yaw</th><th>EyeDist</th><th>Lý do lỗi</th></tr></thead>
    <tbody>{anomaly_rows}</tbody>
  </table>
</body>
</html>"""

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(doc)


def print_summary(report, csv_path):
    print("\n================ BAO CAO REVIEW DATASET AI ================")
    print(f"File: {csv_path}")
    print(
        f"Tong mau: {report['total']} | Hop le: {report['valid_count']} | "
        f"Loi/Lech nhan: {report['anomaly_count']} | So SessionId: {len(report['sessions'])}"
    )
    print("\nPhan bo theo lop (Truoc -> Sau lam sach):")
    for lbl in (0, 1, 2):
        print(
            f"  - {LABEL_NAMES[lbl]}: {report['label_counts'].get(lbl, 0)} -> "
            f"{report['valid_label_counts'].get(lbl, 0)} mau sach"
        )

    if report["reason_counts"]:
        print("\nCac ly do loi phat hien:")
        for reason, cnt in sorted(report["reason_counts"].items(), key=lambda x: -x[1]):
            print(f"  * [{cnt} mau] {reason}")

    if report["warnings"]:
        print("\nCanh bao:")
        for w in report["warnings"]:
            print(f"  ! {w}")
    print("===========================================================\n")


def run_interactive_review(csv_path):
    fieldnames, rows = load_dataset(csv_path)
    report = analyze_dataset(rows)
    if not report["anomalies"]:
        print("Khong co mau nao vi pham rang buoc. Dataset da sach!")
        return

    print(f"Co {len(report['anomalies'])} mau nghi van can review.")
    print("Phim: [d] Xoa | [k] Giu lai | [0/1/2] Doi nhan | [a] Xoa tat ca loi con lai | [q] Luu & Thoat\n")

    to_delete = set()
    relabeled = {}

    for pos, item in enumerate(report["anomalies"], start=1):
        r = item["row"]
        print(
            f"[{pos}/{len(report['anomalies'])}] Dong {item['line_no']} | Nhan={item['label']} | "
            f"EAR={r.get('EAR')} MAR={r.get('MAR')} Pitch={r.get('Pitch')} Yaw={r.get('Yaw')} "
            f"EyeDist={r.get('EyeDistRatio', '-')}"
        )
        print(f"   Ly do: {item['reason']}")
        choice = input("   Chon [d/k/0/1/2/a/q] (mac dinh d): ").strip().lower() or "d"

        if choice == "q":
            break
        elif choice == "a":
            for rest in report["anomalies"][pos - 1 :]:
                to_delete.add(rest["index"])
            break
        elif choice == "d":
            to_delete.add(item["index"])
        elif choice in ("0", "1", "2"):
            relabeled[item["index"]] = choice
        elif choice == "k":
            continue

    if not to_delete and not relabeled:
        print("Khong co thay doi nao.")
        return

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = f"{os.path.splitext(csv_path)[0]}.backup_{ts}.csv"
    shutil.copy2(csv_path, backup_path)

    new_rows = []
    for idx, r in enumerate(rows):
        if idx in to_delete:
            continue
        if idx in relabeled:
            r = dict(r)
            r["Label"] = relabeled[idx]
        new_rows.append(r)

    save_dataset(csv_path, fieldnames, new_rows)
    print(f"Da sao luu file goc -> {backup_path}")
    print(f"Da xoa {len(to_delete)} mau, doi nhan {len(relabeled)} mau. Con lai {len(new_rows)} mau.")


def main():
    parser = argparse.ArgumentParser(description="Cong cu Review & Lam sach Dataset AI (DACN1)")
    parser.add_argument("--input", default=DEFAULT_INPUT, help="Duong dan file CSV dataset v2")
    parser.add_argument("--html", default=DEFAULT_HTML, help="Duong dan xuat bao cao HTML")
    parser.add_argument("--clean", action="store_true", help="Tu dong backup va xoa tat ca mau vi pham")
    parser.add_argument("--interactive", action="store_true", help="Duyet tung mau loi de xoa hoac doi nhan")
    args = parser.parse_args()

    if args.interactive:
        run_interactive_review(args.input)
        return

    if args.clean:
        backup_path, report = clean_dataset_file(args.input, backup=True)
        print_summary(report, args.input)
        print(f"Da sao luu file goc -> {backup_path}")
        print(f"Da luu dataset sach ({report['valid_count']} mau) -> {args.input}")
        write_html_report(report, args.html, args.input)
        print(f"Da xuat bao cao HTML -> {args.html}")
        return

    _cols, rows = load_dataset(args.input)
    report = analyze_dataset(rows)
    print_summary(report, args.input)
    write_html_report(report, args.html, args.input)
    print(f"Da xuat bao cao HTML truc quan -> {args.html}")
    print("Goi y: chay 'python ai/review_dataset.py --interactive' de duyet tung mau, hoac '--clean' de lam sach tu dong.")


if __name__ == "__main__":
    main()
