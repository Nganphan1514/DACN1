import test from "node:test";
import assert from "node:assert/strict";
import {
  canStartTripForSchedule,
  initChecklistItemsFromTemplate,
  mergeChecklistStatusMap,
  validateChecklistBeforeSubmit,
} from "../utils/scheduleChecklistRules.js";

const SAMPLE_TEMPLATE = [
  { ma_hang_muc: "LOP_XE", ten_hang_muc: "Lốp xe" },
  { ma_hang_muc: "PHANH", ten_hang_muc: "Hệ thống phanh" },
  { ma_hang_muc: "DEN_COI", ten_hang_muc: "Đèn và còi" },
];

test("P1-01: checklist items initialize with ket_qua = null (no pre-selected DAT)", () => {
  const items = initChecklistItemsFromTemplate(SAMPLE_TEMPLATE);
  assert.equal(items.length, 3);
  for (const it of items) {
    assert.equal(it.ket_qua, null);
  }
});

test("P1-01: submit validation rejects unrated items and requires note on KHONG_DAT", () => {
  const items = initChecklistItemsFromTemplate(SAMPLE_TEMPLATE);
  const r1 = validateChecklistBeforeSubmit(items, "");
  assert.equal(r1.ok, false);
  assert.match(r1.message, /còn 3 mục/);

  items[0].ket_qua = "DAT";
  items[1].ket_qua = "KHONG_DAT";
  items[2].ket_qua = "DAT";

  const r2 = validateChecklistBeforeSubmit(items, "   ");
  assert.equal(r2.ok, false);
  assert.match(r2.message, /mô tả lỗi/);

  const r3 = validateChecklistBeforeSubmit(items, "Phanh hơi kêu");
  assert.equal(r3.ok, true);
  assert.equal(r3.hasFailed, true);
});

test("P0-01b: starting a trip is allowed regardless of checklist status", () => {
  const sched = { id: 10, trang_thai: "DA_XAC_NHAN" };
  assert.equal(canStartTripForSchedule(sched, "CHUA_LAM"), true);
  assert.equal(canStartTripForSchedule(sched, "DAT"), true);
  assert.equal(canStartTripForSchedule(sched, "KHONG_DAT"), true);
  assert.equal(canStartTripForSchedule(sched, null), true);

  assert.equal(canStartTripForSchedule({ id: 11, trang_thai: "CHO_XAC_NHAN" }, "DAT"), false);
});

test("P1-07: checklist status map syncs cleanly per schedule id", () => {
  const m1 = mergeChecklistStatusMap({}, 10, "DAT");
  const m2 = mergeChecklistStatusMap(m1, 11, "KHONG_DAT");
  assert.deepEqual(m2, { 10: "DAT", 11: "KHONG_DAT" });
});
