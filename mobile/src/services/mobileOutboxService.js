/**
 * Hang doi luu tam canh bao ngoai tuyen (AsyncStorage Outbox) cho Mobile App.
 * - H1: Tuan tu hoa moi thao tac doc-sua-ghi bang khoa theo key (khong mat su kien B khi A dang gui mang).
 * - H2: Tach key luu tru theo tai_xe_id (tranh kẹt 403 khi doi tai khoan tren cung thiet bi).
 * - H3: Bao ve su kien quan trong, cong khai thong ke hang doi (count, oldestOccurredAt).
 * - H4: Giu nguyen risk_score = 0 bang toan tu ?? (khong ep 0 -> 9), event_id <= 64 ky tu.
 */

export const OFFLINE_OUTBOX_PREFIX = "dacn1_mobile_offline_outbox";
export const MAX_OUTBOX_ITEMS = 500;

const _keyLocks = new Map();

function hashServerOrigin(apiBaseUrl) {
  const normalized = String(apiBaseUrl || "").trim().toLowerCase().replace(/\/+$/, "");
  if (!normalized) return "default";
  // FNV-1a 32-bit hash on full URL so two different servers never collide by truncated prefix
  let hash = 0x811c9dc5;
  for (let i = 0; i < normalized.length; i += 1) {
    hash ^= normalized.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return (hash >>> 0).toString(16).padStart(8, "0");
}

export function getOutboxStorageKey({ taiXeId = null, apiBaseUrl = "" } = {}) {
  const driverPart = taiXeId !== null && taiXeId !== undefined ? String(taiXeId) : "anon";
  const serverHash = hashServerOrigin(apiBaseUrl);
  return `${OFFLINE_OUTBOX_PREFIX}:${serverHash}:${driverPart}`;
}

async function runExclusive(lockKey, fn) {
  const previous = _keyLocks.get(lockKey) || Promise.resolve();
  let release;
  const current = new Promise((resolve) => {
    release = resolve;
  });
  const tail = previous.then(() => current);
  _keyLocks.set(lockKey, tail);

  await previous;
  try {
    return await fn();
  } finally {
    release();
    if (_keyLocks.get(lockKey) === tail) {
      _keyLocks.delete(lockKey);
    }
  }
}

async function readQueueRaw(storage, storageKey) {
  try {
    const raw = await storage.getItem(storageKey);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch (_e) {
    return [];
  }
}

export async function updateQueueExclusively(storage, storageKey, updater) {
  return runExclusive(storageKey, async () => {
    const latest = await readQueueRaw(storage, storageKey);
    const next = await updater(latest);
    await storage.setItem(storageKey, JSON.stringify(next));
    return next;
  });
}

export function createOfflineEvent({
  taiXeId,
  type = "OFFLINE_UNRESPONSIVE",
  message = "",
  riskScore = 0,
  reasons = [],
  occurredAt = new Date().toISOString(),
  eventId = null,
}) {
  const id = String(
    eventId || `mob-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
  ).slice(0, 64);

  const normalizedRisk =
    typeof riskScore === "number" && Number.isFinite(riskScore)
      ? Math.max(0, Math.min(10, Math.round(riskScore)))
      : 0;

  return {
    event_id: id,
    tai_xe_id: taiXeId ?? null,
    type,
    message:
      message ||
      "[App Dự Phòng - Offline] Tài xế không phản hồi kiểm tra tỉnh táo khi mất mạng.",
    risk_score: normalizedRisk,
    reasons: Array.isArray(reasons) ? reasons : [],
    occurred_at: occurredAt,
    nguon: "mobile_backup_offline",
  };
}

export async function loadOutboxEvents(storage, scope = {}) {
  const storageKey =
    typeof scope === "string" ? scope : getOutboxStorageKey(scope);
  return readQueueRaw(storage, storageKey);
}

export async function getOutboxStats(storage, scope = {}) {
  const items = await loadOutboxEvents(storage, scope);
  return {
    count: items.length,
    oldestOccurredAt: items.length > 0 ? items[0].occurred_at || null : null,
  };
}

export async function enqueueOfflineEvent(event, storage, scope = {}) {
  if (!event || !event.event_id) return [];
  const storageKey =
    typeof scope === "string"
      ? scope
      : getOutboxStorageKey({
          taiXeId: scope.taiXeId ?? event.tai_xe_id,
          apiBaseUrl: scope.apiBaseUrl,
        });

  return updateQueueExclusively(storage, storageKey, (current) => {
    if (current.some((item) => item.event_id === event.event_id)) {
      return current;
    }
    const next = [...current, event];
    if (next.length <= MAX_OUTBOX_ITEMS) {
      return next;
    }
    // H3/H5: Khong bao gio xoa bo canh bao khan cap chua dong bo; chi cat bot ban ghi muc thap cu nhat neu vuot tran
    const idxLow = next.findIndex(
      (item) => item.type !== "BUON_NGU" && item.type !== "OFFLINE_UNRESPONSIVE"
    );
    if (idxLow >= 0) {
      next.splice(idxLow, 1);
    }
    return next;
  });
}

export async function flushOfflineOutbox({
  apiRequestFn,
  storage,
  taiXeId = null,
  apiBaseUrl = "",
  storageKey: explicitKey = null,
  batchSize = 100,
  maxBatches = 20,
}) {
  const storageKey =
    explicitKey || getOutboxStorageKey({ taiXeId, apiBaseUrl });

  let totalSynced = 0;
  let totalFailed = 0;
  let allOk = true;

  // H5: Gui tiep nhieu lo (toi da 100/lo) chung nao con tien trien, dung ngay neu khong xac nhan them ID moi
  for (let round = 0; round < maxBatches; round += 1) {
    const snapshot = await readQueueRaw(storage, storageKey);
    const eligible =
      taiXeId !== null && taiXeId !== undefined
        ? snapshot.filter(
            (ev) =>
              ev.tai_xe_id === null ||
              ev.tai_xe_id === undefined ||
              String(ev.tai_xe_id) === String(taiXeId)
          )
        : snapshot;

    if (eligible.length === 0) {
      break;
    }

    const batchToSend = eligible.slice(0, Math.max(1, Math.min(100, batchSize)));

    // H1: Request mang nam NGOAI khoa de enqueue moi khong bi chan va khong bi ghi de
    const res = await apiRequestFn("/api/ai/offline-events", {
      method: "POST",
      body: JSON.stringify({ events: batchToSend }),
      timeoutMs: 10000,
    });

    if (!res?.ok || !res?.data?.success) {
      // M1: Neu server tra 400 chi dich danh 1 ban ghi loi vinh vien -> cach ly ban ghi do de lo hop le phia sau van gui duoc
      if (
        res?.status === 400 &&
        (typeof res?.data?.invalid_index === "number" || res?.data?.invalid_event_id)
      ) {
        const badEvent =
          typeof res.data.invalid_index === "number"
            ? batchToSend[res.data.invalid_index]
            : batchToSend.find((e) => e.event_id === res.data.invalid_event_id);

        if (badEvent) {
          const quarantineKey = `${storageKey}:quarantine`;
          await updateQueueExclusively(storage, quarantineKey, (q) => [
            ...q.slice(-49),
            { ...badEvent, quarantine_reason: res.data.message || "HTTP 400", quarantined_at: new Date().toISOString() },
          ]);
          await updateQueueExclusively(storage, storageKey, (latest) =>
            latest.filter((ev) => ev.event_id !== badEvent.event_id)
          );
          totalFailed += 1;
          continue;
        }
      }
      allOk = false;
      totalFailed += batchToSend.length;
      break;
    }

    const syncedIds = new Set(res.data.synced_event_ids || []);
    if (Array.isArray(res.data.failed_event_ids)) {
      totalFailed += res.data.failed_event_ids.length;
    }

    if (syncedIds.size === 0) {
      allOk = false;
      break;
    }

    await updateQueueExclusively(storage, storageKey, (latest) =>
      latest.filter((ev) => !syncedIds.has(ev.event_id))
    );
    totalSynced += syncedIds.size;

    if (eligible.length <= batchToSend.length) {
      break;
    }
  }

  const finalQueue = await readQueueRaw(storage, storageKey);
  return {
    synced: totalSynced,
    remaining: finalQueue.length,
    failed: totalFailed,
    ok: allOk,
  };
}
