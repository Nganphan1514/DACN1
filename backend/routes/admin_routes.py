from collections import Counter, defaultdict
from datetime import datetime
import os

from flask import Blueprint, g, jsonify, render_template, request, send_file
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from backend.middleware.auth_guard import get_current_scope, require_role
from core.ops_rules import (
    ADMIN_PANEL_ROLES,
    AUDIT_VIEW_ROLES,
    DISPATCH_ROLES,
    FLEET_MANAGE_ROLES,
    FLEET_VIEW_ROLES,
    MANAGER_CONTROL_ROLES,
    MONITOR_ROLES,
    ROLE_DIEU_PHOI_VIEN,
    ROLE_GIAM_SAT,
    ROLE_LABELS,
    co_quyen,
    co_quyen_trong_pham_vi,
    mask_sensitive_id,
)
from database.mysql_service import (
    lay_admin_dashboard,
    lay_danh_sach_tai_xe,
    lay_trang_thai_khuon_mat_danh_sach,
    tao_tai_xe_va_tai_khoan,
    cap_nhat_tai_xe_va_thong_bao,
    lay_danh_sach_xe_admin,
    lay_xe_theo_id,
    tao_xe,
    cap_nhat_xe,
    lay_admin_analytics,
    lay_anh_canh_bao,
    lay_nguoi_la,
    lay_danh_sach_su_kien_canh_bao,
    cap_nhat_trang_thai_su_kien_canh_bao,
    lay_danh_sach_thiet_bi_camera,
)
from database.schedule_service import lay_lich_bi_anh_huong_khi_bao_tri_xe
from services.storage_service import resolve_snapshot_url

admin_bp = Blueprint("admin_bp", __name__)


@admin_bp.app_context_processor
def admin_workspace_context():
    role = (getattr(g, "current_user", None) or {}).get("vai_tro")
    if role not in ADMIN_PANEL_ROLES:
        return {}
    return {
        "can_dispatch": role in DISPATCH_ROLES,
        "can_manage_fleet": role in FLEET_MANAGE_ROLES,
        "can_resolve_reports": co_quyen(role, "reports:resolve"),
        "workspace_role": ROLE_LABELS[role],
    }


@admin_bp.route("/admin/dashboard")
@require_role(*ADMIN_PANEL_ROLES)
def admin_dashboard_page():
    role = g.current_user["vai_tro"]
    return render_template(
        "admin/dashboard.html",
        can_monitor=role in MONITOR_ROLES,
        can_update_alerts=role in MANAGER_CONTROL_ROLES,
        staff_workspace=role in (ROLE_DIEU_PHOI_VIEN, ROLE_GIAM_SAT),
    )


@admin_bp.route("/admin/reports")
@require_role(*ADMIN_PANEL_ROLES)
def admin_reports_page():
    return render_template("admin/reports.html")


@admin_bp.route("/admin/operations")
@require_role(*ADMIN_PANEL_ROLES)
def admin_operations_page():
    role = g.current_user["vai_tro"]
    tabs = []
    if role in MONITOR_ROLES:
        tabs.append(("ai", "Sự kiện AI"))
    if role == ROLE_DIEU_PHOI_VIEN:
        tabs.append(("requests", "Yêu cầu đổi lịch"))
    tabs.append(("trips", "Chuyến đi"))
    if role in MANAGER_CONTROL_ROLES:
        tabs.append(("appeals", "Khiếu nại"))
    if role in DISPATCH_ROLES and role != ROLE_DIEU_PHOI_VIEN:
        tabs.append(("requests", "Yêu cầu đổi lịch"))
    if role in AUDIT_VIEW_ROLES:
        tabs.append(("org", "Tổ chức và nhật ký"))
    return render_template("admin/operations.html", operation_tabs=tabs)


@admin_bp.route("/api/admin/dashboard")
@require_role(*ADMIN_PANEL_ROLES)
def api_admin_dashboard():
    from backend.middleware.auth_guard import get_current_scope

    data = lay_admin_dashboard(scope=get_current_scope())

    return jsonify({
        "success": True,
        "data": data
    })


@admin_bp.route("/api/admin/snapshots")
@require_role(*MONITOR_ROLES)
def api_admin_snapshots():
    from backend.middleware.auth_guard import get_current_scope

    scope = get_current_scope()
    drowsy_rows = lay_anh_canh_bao(limit=20, scope=scope)
    unknown_rows = lay_nguoi_la(limit=20, scope=scope)

    gallery = []
    for row in drowsy_rows:
        url = resolve_snapshot_url(row.get("duong_dan_anh"))
        if url:
            gallery.append({
                "type": "BUON_NGU",
                "image_url": url,
                "driver_name": row.get("ho_ten") or f"Tài xế #{row.get('tai_xe_id') or '?'}",
                "vehicle": row.get("bien_so") or "N/A",
                "note": "Cảnh báo buồn ngủ",
                "thoi_gian": str(row.get("thoi_gian") or ""),
            })

    for row in unknown_rows:
        url = resolve_snapshot_url(row.get("duong_dan_anh"))
        if url:
            gallery.append({
                "type": "NGUOI_LA",
                "image_url": url,
                "driver_name": "Người lạ / Sai xe",
                "vehicle": row.get("bien_so") or "N/A",
                "note": row.get("ghi_chu") or "Người lái chưa xác thực",
                "thoi_gian": str(row.get("thoi_gian") or ""),
            })

    gallery.sort(key=lambda x: x["thoi_gian"], reverse=True)
    return jsonify({"success": True, "data": gallery[:24]})


@admin_bp.route("/api/admin/alerts", methods=["GET"])
@require_role(*MONITOR_ROLES)
def api_admin_alerts():
    from backend.middleware.auth_guard import get_current_scope

    trang_thai = request.args.get("trang_thai")
    rows = lay_danh_sach_su_kien_canh_bao(
        trang_thai=trang_thai,
        limit=40,
        scope=get_current_scope(),
    )
    for row in rows:
        row["image_url"] = resolve_snapshot_url(row.get("duong_dan_anh"))
    return jsonify({"success": True, "data": rows})


@admin_bp.route("/api/admin/alerts/<int:canh_bao_id>", methods=["PUT"])
@require_role(*MANAGER_CONTROL_ROLES)
def api_update_admin_alert(canh_bao_id):
    from backend.middleware.auth_guard import get_current_scope, parse_json_object

    data, err = parse_json_object(allow_empty=False)
    if err:
        return jsonify({"success": False, "message": err}), 400

    raw_status = data.get("trang_thai")
    raw_expected = data.get("expected_status")
    if not isinstance(raw_status, str) or not raw_status.strip():
        return jsonify({"success": False, "message": "Trạng thái không hợp lệ."}), 400
    if raw_expected is not None and not isinstance(raw_expected, str):
        return jsonify({"success": False, "message": "expected_status phải là chuỗi."}), 400

    trang_thai = raw_status.strip()
    ghi_chu = data.get("ghi_chu_xu_ly")
    expected_status = raw_expected.strip() if isinstance(raw_expected, str) and raw_expected.strip() else None

    ok = cap_nhat_trang_thai_su_kien_canh_bao(
        canh_bao_id=canh_bao_id,
        trang_thai=trang_thai,
        nguoi_xu_ly_id=g.current_user["id"],
        ghi_chu_xu_ly=ghi_chu,
        expected_status=expected_status,
        scope=get_current_scope(),
    )
    return jsonify({
        "success": ok,
        "message": (
            "Đã cập nhật trạng thái cảnh báo."
            if ok
            else "Chuyển trạng thái không hợp lệ, ngoài phạm vi quản lý hoặc cảnh báo đã được người khác xử lý."
        ),
    }), 200 if ok else 409


@admin_bp.route("/api/admin/devices", methods=["GET"])
@require_role(*MONITOR_ROLES)
def api_admin_devices():
    from backend.middleware.auth_guard import get_current_scope

    rows = lay_danh_sach_thiet_bi_camera(online_timeout_seconds=60, scope=get_current_scope())
    return jsonify({"success": True, "data": rows})


@admin_bp.route("/admin/drivers")
@require_role(*FLEET_VIEW_ROLES)
def admin_drivers_page():
    return render_template("admin/drivers.html")


@admin_bp.route("/api/admin/drivers", methods=["GET"])
@require_role(*FLEET_VIEW_ROLES)
def api_admin_drivers():
    from backend.middleware.auth_guard import get_current_scope

    data = lay_danh_sach_tai_xe(scope=get_current_scope())
    for item in data:
        masked = mask_sensitive_id(item.get("so_gplx"))
        item["so_gplx_masked"] = masked
        # H2: Khong tra so GPLX nguyen ban trong danh sach tong hop
        item["so_gplx"] = masked

    role = g.current_user["vai_tro"]
    if data and request.args.get("include") == "face_status" and co_quyen(role, "drivers:register_face"):
        scope = get_current_scope()
        statuses = lay_trang_thai_khuon_mat_danh_sach([item["id"] for item in data])
        registration_by_driver = {
            row["tai_xe_id"]: row["da_dang_ky"]
            for row in statuses
            if co_quyen_trong_pham_vi(scope, row)
        }
        for item in data:
            if item["id"] in registration_by_driver:
                item["face_registered"] = registration_by_driver[item["id"]]

    return jsonify({
        "success": True,
        "data": data
    })


@admin_bp.route("/api/admin/drivers", methods=["POST"])
@require_role(*FLEET_MANAGE_ROLES)
def api_create_driver():
    from backend.middleware.auth_guard import parse_json_object

    data, err = parse_json_object(allow_empty=False)
    if err:
        return jsonify({"success": False, "message": err}), 400

    required_fields = [
        "ten_dang_nhap",
        "mat_khau",
        "ho_ten",
    ]

    missing_fields = [
        field
        for field in required_fields
        if not str(data.get(field, "")).strip()
    ]

    if missing_fields:
        return jsonify({
            "success": False,
            "message": "Vui lòng nhập đầy đủ tên đăng nhập, mật khẩu và họ tên."
        }), 400

    from backend.middleware.auth_guard import get_current_scope

    tai_xe_id = tao_tai_xe_va_tai_khoan(
        ten_dang_nhap=data.get("ten_dang_nhap"),
        mat_khau=data.get("mat_khau"),
        ho_ten=data.get("ho_ten"),
        so_dien_thoai=data.get("so_dien_thoai"),
        so_gplx=data.get("so_gplx"),
        dia_chi=data.get("dia_chi"),
        trang_thai=data.get("trang_thai", "dang_lam"),
        quan_ly_id=g.current_user["id"],
        doi_xe_id=data.get("doi_xe_id"),
        scope=get_current_scope(),
    )

    if tai_xe_id is None:
        return jsonify({
            "success": False,
            "message": (
                "Không thể thêm tài xế. "
                "Hãy kiểm tra tên đăng nhập hoặc số GPLX đã tồn tại hay chưa."
            )
        }), 400

    return jsonify({
        "success": True,
        "message": "Đã thêm tài xế mới.",
        "id": tai_xe_id,
    }), 201

@admin_bp.route("/api/admin/drivers/<int:tai_xe_id>", methods=["PUT"])
@require_role(*FLEET_MANAGE_ROLES)
def api_update_driver(tai_xe_id):
    from backend.middleware.auth_guard import get_current_scope, parse_json_object

    data, err = parse_json_object(allow_empty=False)
    if err:
        return jsonify({"success": False, "message": err}), 400

    ok = cap_nhat_tai_xe_va_thong_bao(
        tai_xe_id=tai_xe_id,
        ho_ten=data.get("ho_ten"),
        so_dien_thoai=data.get("so_dien_thoai"),
        so_gplx=data.get("so_gplx"),
        dia_chi=data.get("dia_chi"),
        trang_thai=data.get("trang_thai"),
        quan_ly_id=g.current_user["id"],
        scope=get_current_scope(),
    )

    return jsonify({
        "success": ok,
        "message": (
            "Đã cập nhật tài xế và gửi thông báo."
            if ok
            else "Cập nhật tài xế thất bại hoặc ngoài phạm vi quản lý."
        )
    }), 200 if ok else 400


@admin_bp.route("/admin/vehicles")
@require_role(*FLEET_VIEW_ROLES)
def admin_vehicles_page():
    return render_template("admin/vehicles.html")


@admin_bp.route("/api/admin/vehicles", methods=["GET"])
@require_role(*FLEET_VIEW_ROLES)
def api_admin_vehicles():
    from backend.middleware.auth_guard import get_current_scope

    data = lay_danh_sach_xe_admin(scope=get_current_scope())

    if data and request.args.get("include") == "camera_status" and g.current_user["vai_tro"] in MONITOR_ROLES:
        counts_by_vehicle = defaultdict(Counter)
        for device in lay_danh_sach_thiet_bi_camera(online_timeout_seconds=60):
            if device.get("xe_id") is not None:
                counts_by_vehicle[device["xe_id"]][device["health_status"]] += 1
        for item in data:
            item["camera_status_counts"] = dict(counts_by_vehicle.get(item["id"], {}))

    return jsonify({
        "success": True,
        "data": data
    })


@admin_bp.route("/api/admin/vehicles", methods=["POST"])
@require_role(*FLEET_MANAGE_ROLES)
def api_create_vehicle():
    from backend.middleware.auth_guard import get_current_scope, parse_json_object

    data, err = parse_json_object(allow_empty=False)
    if err:
        return jsonify({"success": False, "message": err}), 400

    bien_so = str(data.get("bien_so", "")).strip()

    if not bien_so:
        return jsonify({
            "success": False,
            "message": "Biển số xe không được để trống."
        }), 400

    xe_id = tao_xe(
        bien_so=bien_so,
        model=data.get("model"),
        loai_xe=data.get("loai_xe"),
        trang_thai=data.get("trang_thai", "hoat_dong"),
        ghi_chu=data.get("ghi_chu"),
        tai_xe_mac_dinh_id=data.get("tai_xe_mac_dinh_id"),
        quan_ly_id=g.current_user["id"],
        doi_xe_id=data.get("doi_xe_id"),
        scope=get_current_scope(),
    )

    if xe_id is None:
        return jsonify({
            "success": False,
            "message": (
                "Không thể thêm xe. "
                "Hãy kiểm tra biển số, đội xe hoặc tài xế phụ trách."
            )
        }), 400

    return jsonify({
        "success": True,
        "message": "Đã thêm xe mới.",
        "id": xe_id,
    }), 201
@admin_bp.route("/api/admin/vehicles/<int:xe_id>", methods=["PUT"])
@require_role(*FLEET_MANAGE_ROLES)
def api_update_vehicle(xe_id):
    from backend.middleware.auth_guard import get_current_scope, parse_json_object

    data, err = parse_json_object(allow_empty=False)
    if err:
        return jsonify({"success": False, "message": err}), 400

    scope = get_current_scope()
    xe_cu = lay_xe_theo_id(xe_id)

    if not xe_cu:
        return jsonify({
            "success": False,
            "message": "Không tìm thấy xe."
        }), 404

    trang_thai_moi = data.get("trang_thai", xe_cu.get("trang_thai"))
    ok = cap_nhat_xe(
        xe_id=xe_id,
        bien_so=data.get("bien_so", xe_cu.get("bien_so")),
        model=data.get("model", xe_cu.get("model")),
        loai_xe=data.get("loai_xe", xe_cu.get("loai_xe")),
        trang_thai=trang_thai_moi,
        ghi_chu=data.get("ghi_chu", xe_cu.get("ghi_chu")),
        tai_xe_mac_dinh_id=data.get(
            "tai_xe_mac_dinh_id",
            xe_cu.get("tai_xe_mac_dinh_id")
        ),
        quan_ly_id=g.current_user["id"],
        scope=scope,
    )

    affected_schedules = []
    if ok and str(trang_thai_moi or "").lower() in ("bao_tri", "ngung", "ngung_hoat_dong"):
        affected_schedules = lay_lich_bi_anh_huong_khi_bao_tri_xe(xe_id)

    return jsonify({
        "success": ok,
        "message": (
            "Đã cập nhật xe."
            if ok
            else "Cập nhật xe thất bại hoặc ngoài phạm vi quản lý."
        ),
        "affected_schedules": affected_schedules,
    }), 200 if ok else 400


@admin_bp.route("/admin/analytics")
@require_role(*ADMIN_PANEL_ROLES)
def admin_analytics_page():
    return render_template("admin/analytics.html")


@admin_bp.route("/api/admin/analytics")
@require_role(*ADMIN_PANEL_ROLES)
def api_admin_analytics():
    from backend.middleware.auth_guard import get_current_scope

    data = lay_admin_analytics(scope=get_current_scope())

    return jsonify({
        "success": True,
        "data": data
    })


def _register_unicode_fonts(base_dir):
    """
    Tim va dang ky font Unicode (ho tro day du tieng Viet co dau).
    Uu tien assets/fonts -> Windows Fonts -> Linux DejaVu -> fallback Helvetica.
    """
    candidates = [
        (
            os.path.join(base_dir, "assets", "fonts", "DejaVuSans.ttf"),
            os.path.join(base_dir, "assets", "fonts", "DejaVuSans-Bold.ttf"),
        ),
        (
            r"C:\Windows\Fonts\arial.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
        ),
        (
            r"C:\Windows\Fonts\tahoma.ttf",
            r"C:\Windows\Fonts\tahomabd.ttf",
        ),
        (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ),
    ]

    for regular_path, bold_path in candidates:
        if os.path.isfile(regular_path):
            try:
                if "VNFont" not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont("VNFont", regular_path))
                bold_name = "VNFont"
                if os.path.isfile(bold_path):
                    if "VNFont-Bold" not in pdfmetrics.getRegisteredFontNames():
                        pdfmetrics.registerFont(TTFont("VNFont-Bold", bold_path))
                    bold_name = "VNFont-Bold"
                return "VNFont", bold_name
            except Exception:
                continue

    return "Helvetica", "Helvetica-Bold"


@admin_bp.route("/api/admin/export-pdf")
@require_role(*ADMIN_PANEL_ROLES)
def export_admin_pdf():
    import io
    from xml.sax.saxutils import escape as xml_escape
    from backend.middleware.auth_guard import get_current_scope

    data = lay_admin_analytics(scope=get_current_scope())
    tu_ngay = request.args.get("from")
    den_ngay = request.args.get("to")

    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    font_regular, font_bold = _register_unicode_fonts(base_dir)

    pdf_buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        pdf_buffer,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "VNTitle",
        parent=styles["Title"],
        fontName=font_bold,
        fontSize=15,
        leading=20,
        textColor=colors.HexColor("#0f172a"),
    )
    heading_style = ParagraphStyle(
        "VNHeading",
        parent=styles["Heading2"],
        fontName=font_bold,
        fontSize=12,
        leading=16,
        spaceBefore=12,
        spaceAfter=6,
        textColor=colors.HexColor("#1e293b"),
    )
    normal_style = ParagraphStyle(
        "VNNormal",
        parent=styles["Normal"],
        fontName=font_regular,
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#334155"),
    )

    elements = [
        Paragraph("BÁO CÁO THỐNG KÊ HỆ THỐNG GIÁM SÁT TÀI XẾ", title_style),
        Spacer(1, 0.2 * cm),
        Paragraph(
            f"Thời gian xuất báo cáo: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}",
            normal_style,
        ),
    ]

    if tu_ngay or den_ngay:
        elements.append(
            Paragraph(
                f"Phạm vi lọc: {xml_escape(tu_ngay or '...')} đến {xml_escape(den_ngay or '...')}",
                normal_style,
            )
        )

    elements.append(Spacer(1, 0.4 * cm))
    elements.append(Paragraph("1. Tổng quan hệ thống", heading_style))

    overview_table = Table(
        [
            ["Chỉ số", "Giá trị"],
            ["Tổng cảnh báo AI", str(data.get("tong_canh_bao", 0))],
            ["Số lần buồn ngủ", str(data.get("tong_buon_ngu", 0))],
            ["Số lần mệt mỏi", str(data.get("tong_met_moi", 0))],
            ["Tổng báo cáo sự cố", str(data.get("tong_bao_cao_su_co", 0))],
        ],
        colWidths=[11 * cm, 5.5 * cm],
    )
    overview_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), font_bold),
        ("FONTNAME", (0, 1), (-1, -1), font_regular),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("PADDING", (0, 0), (-1, -1), 6),
        ("ALIGN", (1, 1), (1, -1), "RIGHT"),
    ]))
    elements.append(overview_table)

    elements.append(Spacer(1, 0.4 * cm))
    elements.append(Paragraph("2. Top tài xế nguy cơ cao", heading_style))

    driver_rows = [["Tài xế", "Tổng cảnh báo", "Buồn ngủ", "Mệt mỏi"]]
    for item in data.get("top_tai_xe", []):
        driver_rows.append([
            str(item.get("ho_ten") or "Chưa xác định"),
            str(item.get("tong_canh_bao") or 0),
            str(item.get("so_lan_buon_ngu") or 0),
            str(item.get("so_lan_met_moi") or 0),
        ])
    if len(driver_rows) == 1:
        driver_rows.append(["Chưa có dữ liệu", "0", "0", "0"])

    driver_table = Table(driver_rows, colWidths=[7.5 * cm, 3 * cm, 3 * cm, 3 * cm])
    driver_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), font_bold),
        ("FONTNAME", (0, 1), (-1, -1), font_regular),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("PADDING", (0, 0), (-1, -1), 6),
        ("ALIGN", (1, 1), (-1, -1), "CENTER"),
    ]))
    elements.append(driver_table)

    elements.append(Spacer(1, 0.4 * cm))
    elements.append(Paragraph("3. Báo cáo sự cố theo loại", heading_style))

    incident_rows = [["Loại sự cố", "Số lượng"]]
    for item in data.get("bao_cao_su_co_theo_loai", []):
        incident_rows.append([
            str(item.get("loai_su_co") or "KHAC"),
            str(item.get("tong") or 0),
        ])
    if len(incident_rows) == 1:
        incident_rows.append(["Chưa có dữ liệu", "0"])

    incident_table = Table(incident_rows, colWidths=[11 * cm, 5.5 * cm])
    incident_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), font_bold),
        ("FONTNAME", (0, 1), (-1, -1), font_regular),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("PADDING", (0, 0), (-1, -1), 6),
        ("ALIGN", (1, 1), (1, -1), "RIGHT"),
    ]))
    elements.append(incident_table)

    doc.build(elements)
    pdf_buffer.seek(0)

    return send_file(
        pdf_buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name="bao_cao_thong_ke.pdf"
    )
