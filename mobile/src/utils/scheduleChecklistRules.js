/**
 * Pure business helpers cho Checklist & Khoi hanh chuyen tren Mobile App (P0-01b, P1-01, P1-07).
 */

export function initChecklistItemsFromTemplate(templateList = []) {
  return (templateList || []).map((x) => ({
    ma_hang_muc: x.ma_hang_muc,
    ten_hang_muc: x.ten_hang_muc,
    ket_qua: null, // P1-01: De trong ban dau, tai xe phai chu dong danh gia tung muc
  }));
}

export function validateChecklistBeforeSubmit(items = [], note = "") {
  if (!Array.isArray(items) || items.length === 0) {
    return { ok: false, message: "Danh sách hạng mục kiểm tra trống." };
  }
  const missing = items.filter((it) => it.ket_qua !== "DAT" && it.ket_qua !== "KHONG_DAT");
  if (missing.length > 0) {
    return {
      ok: false,
      message: `Vui lòng đánh giá đầy đủ tất cả ${items.length} hạng mục (còn ${missing.length} mục chưa chọn).`,
    };
  }
  const hasFailed = items.some((it) => it.ket_qua === "KHONG_DAT");
  if (hasFailed && !String(note || "").trim()) {
    return {
      ok: false,
      message: "Có mục KHÔNG ĐẠT — vui lòng nhập mô tả lỗi để báo Quản lý.",
    };
  }
  return { ok: true, hasFailed, message: null };
}

export function canStartTripForSchedule(schedule, _checklistStatus) {
  // P0-01b: Checklist chi luu thong tin, khong bao gio chan nut bat dau chuyen
  if (!schedule) return false;
  return schedule.trang_thai === "DA_XAC_NHAN" || schedule.trang_thai === "SAP_CHAY";
}

export function mergeChecklistStatusMap(prevMap = {}, scheduleId, newStatus) {
  return {
    ...prevMap,
    [scheduleId]: newStatus || "CHUA_LAM",
  };
}
