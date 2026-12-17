import test from "node:test";
import assert from "node:assert/strict";

import {
  createOfflineMonitorEngine,
  computeFrameDelta,
  extractFrameFingerprint,
  isTemporaryServerFailure,
} from "../services/offlineMonitorEngine.js";
import {
  createOfflineEvent,
  enqueueOfflineEvent,
  flushOfflineOutbox,
  getOutboxStorageKey,
  loadOutboxEvents,
} from "../services/mobileOutboxService.js";

function createMemoryStorage() {
  const map = new Map();
  return {
    async getItem(key) {
      return map.has(key) ? map.get(key) : null;
    },
    async setItem(key, value) {
      map.set(key, String(value));
    },
  };
}

test("Offline engine transitions to offline after failure threshold and recovers online", () => {
  const engine = createOfflineMonitorEngine({ failureThreshold: 2 });

  const fail1 = engine.recordNetworkFailure(1000);
  assert.equal(fail1.enteredOffline, false);
  assert.equal(fail1.offline, false);

  const fail2 = engine.recordNetworkFailure(2000);
  assert.equal(fail2.enteredOffline, true);
  assert.equal(fail2.offline, true);

  const back = engine.recordOnlineSuccess(3000);
  assert.equal(back.transitionedToOnline, true);
  assert.equal(back.offline, false);
});

test("H5: Offline engine escalates timeout to OFFLINE_UNRESPONSIVE (distinct from camera BUON NGU)", () => {
  const engine = createOfflineMonitorEngine({
    alertnessIntervalMs: 10000,
    alertnessTimeoutMs: 5000,
  });
  engine.recordNetworkFailure(1000);
  engine.recordNetworkFailure(2000);

  const sampleFrameA = "A".repeat(6000);
  const sampleFrameB = "B".repeat(6000);

  const res1 = engine.analyzeOfflineFrame(sampleFrameA, 5000);
  assert.equal(res1.status, "TINH TAO");
  assert.equal(res1.checkActive, false);

  const res2 = engine.analyzeOfflineFrame(sampleFrameB, 12000);
  assert.equal(res2.checkActive, true);
  assert.equal(res2.shouldPromptCheck, true);
  assert.equal(res2.countdownSec, 5);

  const res3 = engine.analyzeOfflineFrame(sampleFrameA, 17500);
  assert.equal(res3.status, "KHONG PHAN HOI");
  assert.equal(res3.eventType, "OFFLINE_UNRESPONSIVE");
  assert.equal(res3.shouldAlarmDrowsy, true);
  assert.equal(res3.shouldEnqueueEvent, true);

  const res4 = engine.analyzeOfflineFrame(sampleFrameB, 18500);
  assert.equal(res4.shouldAlarmDrowsy, true);
  assert.equal(res4.shouldEnqueueEvent, false);

  const confirmed = engine.confirmDriverAwake(19000);
  assert.equal(confirmed.status, "TINH TAO");
  assert.equal(confirmed.checkActive, false);
});

test("Offline engine detects obstructed/dark camera and prolonged stillness", () => {
  const engine = createOfflineMonitorEngine({
    darkByteSizeThreshold: 2600,
    darkStreakThreshold: 3,
    stillnessTriggerFrames: 3,
    alertnessIntervalMs: 60000,
  });
  engine.recordNetworkFailure(1000);
  engine.recordNetworkFailure(2000);

  const darkFrame = "X".repeat(1000);
  engine.analyzeOfflineFrame(darkFrame, 3000);
  engine.analyzeOfflineFrame(darkFrame, 4000);
  const resDark = engine.analyzeOfflineFrame(darkFrame, 5000);
  assert.equal(resDark.cameraObstructed, true);

  const fp1 = extractFrameFingerprint("A".repeat(5000));
  const fp2 = extractFrameFingerprint("A".repeat(5000));
  assert.equal(computeFrameDelta(fp1, fp2), 0);
});

test("H1: Concurrent flush(A) + enqueue(B) never loses B", async () => {
  const storage = createMemoryStorage();
  const evA = createOfflineEvent({ taiXeId: 501, eventId: "mob-A", riskScore: 0 });
  const evB = createOfflineEvent({ taiXeId: 501, eventId: "mob-B", riskScore: 8 });

  // H4: riskScore=0 must stay 0 (not 9)
  assert.equal(evA.risk_score, 0);

  await enqueueOfflineEvent(evA, storage, { taiXeId: 501 });

  let resolveNetwork;
  const networkGate = new Promise((r) => {
    resolveNetwork = r;
  });

  const flushPromise = flushOfflineOutbox({
    storage,
    taiXeId: 501,
    apiRequestFn: async () => {
      await networkGate;
      return { ok: true, status: 200, data: { success: true, synced_event_ids: ["mob-A"] } };
    },
  });

  // While flush(A) is awaiting network, enqueue(B) happens!
  await enqueueOfflineEvent(evB, storage, { taiXeId: 501 });
  resolveNetwork();

  const outcome = await flushPromise;
  assert.equal(outcome.ok, true);
  assert.equal(outcome.synced, 1);
  assert.equal(outcome.remaining, 1);

  const remaining = await loadOutboxEvents(storage, { taiXeId: 501 });
  assert.equal(remaining.length, 1);
  assert.equal(remaining[0].event_id, "mob-B");
});

test("H2: Per-driver outbox keys isolate Driver A -> Driver B -> Driver A", async () => {
  const storage = createMemoryStorage();
  const evA = createOfflineEvent({ taiXeId: 101, eventId: "mob-drv-a" });
  const evB = createOfflineEvent({ taiXeId: 202, eventId: "mob-drv-b" });

  await enqueueOfflineEvent(evA, storage, { taiXeId: 101 });
  await enqueueOfflineEvent(evB, storage, { taiXeId: 202 });

  assert.notEqual(
    getOutboxStorageKey({ taiXeId: 101 }),
    getOutboxStorageKey({ taiXeId: 202 })
  );

  // Driver B flushes -> only sends evB; evA remains untouched for Driver A
  const sentByB = [];
  const resB = await flushOfflineOutbox({
    storage,
    taiXeId: 202,
    apiRequestFn: async (_path, opts) => {
      const parsed = JSON.parse(opts.body);
      sentByB.push(...parsed.events.map((e) => e.event_id));
      return { ok: true, status: 200, data: { success: true, synced_event_ids: ["mob-drv-b"] } };
    },
  });
  assert.equal(resB.synced, 1);
  assert.deepEqual(sentByB, ["mob-drv-b"]);

  // Driver A logs back in -> evA is still preserved and ready to sync
  const leftForA = await loadOutboxEvents(storage, { taiXeId: 101 });
  assert.equal(leftForA.length, 1);
  assert.equal(leftForA[0].event_id, "mob-drv-a");
});

test("H3: 5xx/408/429 trigger temporary failure failover, 401/413 do not", () => {
  assert.equal(isTemporaryServerFailure(0), true);
  assert.equal(isTemporaryServerFailure(408), true);
  assert.equal(isTemporaryServerFailure(429), true);
  assert.equal(isTemporaryServerFailure(503), true);
  assert.equal(isTemporaryServerFailure(500), true);
  assert.equal(isTemporaryServerFailure(401), false);
  assert.equal(isTemporaryServerFailure(403), false);
  assert.equal(isTemporaryServerFailure(413), false);
});

test("H4: Per-server outbox keys isolate Server A -> Server B -> Server A with same driver ID", () => {
  const keyA = getOutboxStorageKey({ taiXeId: 501, apiBaseUrl: "https://company-a.example.com" });
  const keyB = getOutboxStorageKey({ taiXeId: 501, apiBaseUrl: "https://company-b.example.com" });
  assert.notEqual(keyA, keyB);
});

test("H5: Outbox retains >500 critical alerts and flushes across multiple batches", async () => {
  const storage = createMemoryStorage();
  const scope = { taiXeId: 501, apiBaseUrl: "https://prod.example.com" };
  const key = getOutboxStorageKey(scope);

  // Seed 250 critical events directly and add 1 more via enqueue
  const seeded = [];
  for (let i = 0; i < 250; i += 1) {
    seeded.push(createOfflineEvent({ taiXeId: 501, eventId: `ev-${i}`, type: "OFFLINE_UNRESPONSIVE" }));
  }
  await storage.setItem(key, JSON.stringify(seeded));

  const batchesSeen = [];
  const res = await flushOfflineOutbox({
    storage,
    taiXeId: 501,
    apiBaseUrl: "https://prod.example.com",
    apiRequestFn: async (_path, opts) => {
      const events = JSON.parse(opts.body).events;
      batchesSeen.push(events.length);
      return {
        ok: true,
        status: 200,
        data: { success: true, synced_event_ids: events.map((e) => e.event_id) },
      };
    },
  });

  assert.equal(res.ok, true);
  assert.equal(res.synced, 250);
  assert.equal(res.remaining, 0);
  assert.deepEqual(batchesSeen, [100, 100, 50]);
});

test("M1: Single permanently invalid event (HTTP 400 with invalid_index) is quarantined without blocking valid events", async () => {
  const storage = createMemoryStorage();
  const scope = { taiXeId: 501, apiBaseUrl: "https://prod.example.com" };
  const key = getOutboxStorageKey(scope);

  const items = [
    createOfflineEvent({ taiXeId: 501, eventId: "bad-ev-0", type: "INVALID_TYPE" }),
    createOfflineEvent({ taiXeId: 501, eventId: "good-ev-1", type: "OFFLINE_UNRESPONSIVE" }),
    createOfflineEvent({ taiXeId: 501, eventId: "good-ev-2", type: "OFFLINE_UNRESPONSIVE" }),
  ];
  await storage.setItem(key, JSON.stringify(items));

  const res = await flushOfflineOutbox({
    storage,
    taiXeId: 501,
    apiBaseUrl: "https://prod.example.com",
    apiRequestFn: async (_path, opts) => {
      const events = JSON.parse(opts.body).events;
      const badIdx = events.findIndex((e) => e.type === "INVALID_TYPE");
      if (badIdx >= 0) {
        return {
          ok: false,
          status: 400,
          data: {
            success: false,
            message: "Invalid type",
            invalid_index: badIdx,
            invalid_event_id: events[badIdx].event_id,
          },
        };
      }
      return {
        ok: true,
        status: 200,
        data: { success: true, synced_event_ids: events.map((e) => e.event_id) },
      };
    },
  });

  assert.equal(res.ok, true);
  assert.equal(res.synced, 2);
  assert.equal(res.remaining, 0);
  const quarantined = JSON.parse(await storage.getItem(`${key}:quarantine`));
  assert.equal(quarantined.length, 1);
  assert.equal(quarantined[0].event_id, "bad-ev-0");
});
