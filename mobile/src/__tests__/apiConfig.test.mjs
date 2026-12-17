import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as delay } from "node:timers/promises";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const apiConfigPath = path.resolve(__dirname, "../config/api.js");
const apiConfigSource = fs.readFileSync(apiConfigPath, "utf8");

test("P1: mobile api.js does not hardcode Render fallback URL", () => {
  assert.equal(apiConfigSource.includes("onrender.com"), false);
  assert.equal(apiConfigSource.includes("EXPO_PUBLIC_API_URL"), true);
  assert.equal(apiConfigSource.includes("resolveDefaultApiUrl"), true);
});

test("H6: mobile api.js keeps AbortController timer active through response.json()", () => {
  const jsonIdx = apiConfigSource.indexOf("await response.json()");
  const clearIdx = apiConfigSource.indexOf("clearTimeout(timer)");
  assert.ok(jsonIdx > 0 && clearIdx > jsonIdx, "clearTimeout must happen after response.json()");
  assert.equal(apiConfigSource.includes('parseErr?.name === "AbortError"'), true);
});

test("H6: apiRequest aborts a slow JSON body after receiving headers", async (t) => {
  const source = apiConfigSource
    .replace(/^import .* from "react-native";/m, 'const NativeModules = {}, Platform = { OS: "web" };')
    .replace(/^import AsyncStorage .*;/m, 'const AsyncStorage = { getItem: async () => null };');
  const { apiRequest } = await import(`data:text/javascript;base64,${Buffer.from(source).toString("base64")}`);
  let bodyStarted = false;
  t.mock.method(globalThis, "fetch", async (_, { signal }) => ({
    ok: true,
    status: 200,
    async json() {
      bodyStarted = true;
      return delay(250, { success: true }, { signal });
    },
  }));

  const result = await apiRequest("/api/ai/analyze-frame", { timeoutMs: 20 });
  assert.equal(bodyStarted, true);
  assert.equal(result.ok, false);
  assert.equal(result.status, 0);
  assert.match(result.data.message, /quá thời gian/);
});
