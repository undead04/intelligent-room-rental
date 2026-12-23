import test from "node:test";
import assert from "node:assert/strict";
import {
  GEMINI_KEY_STORAGE_KEY,
  GOOGLE_GEMINI_VERIFY_URL,
  clearStoredGeminiKey,
  maskGeminiApiKey,
  normalizeGeminiApiKey,
  readStoredGeminiKey,
  saveStoredGeminiKey,
  validateGeminiApiKeyFormat,
  verifyGeminiApiKeyDirect,
} from "./geminiKey.ts";

function createMemoryStorage() {
  const map = new Map();
  return {
    getItem(key) {
      return map.has(key) ? map.get(key) : null;
    },
    setItem(key, value) {
      map.set(key, String(value));
    },
    removeItem(key) {
      map.delete(key);
    },
    _map: map,
  };
}

const VALID_KEY = "AIzaSyTestValidGeminiKey1234567890abcd";
const ALT_FORMAT_KEY = "AQ.Ab8RN6TestGeminiKey1234567890";
const SECOND_KEY = "gmn_test_second_key_9876543210wxyz";

test("Nhóm 1: Happy Path - chuẩn hóa, format (kể cả key không bắt đầu bằng AIza), mask và verify trực tiếp qua header", async () => {
  assert.equal(normalizeGeminiApiKey(`  "${VALID_KEY}"\n`), VALID_KEY);
  assert.deepEqual(validateGeminiApiKeyFormat(VALID_KEY), { ok: true });
  assert.deepEqual(validateGeminiApiKeyFormat(ALT_FORMAT_KEY), { ok: true });
  assert.deepEqual(validateGeminiApiKeyFormat(SECOND_KEY), { ok: true });
  assert.equal(maskGeminiApiKey(VALID_KEY), "AIza...abcd");
  assert.equal(maskGeminiApiKey(ALT_FORMAT_KEY), "AQ.A...7890");

  let capturedUrl = "";
  let capturedHeaders = null;
  const result = await verifyGeminiApiKeyDirect(`  ${ALT_FORMAT_KEY}  `, async (url, init) => {
    capturedUrl = url;
    capturedHeaders = init?.headers ?? null;
    return { ok: true, status: 200 };
  });

  assert.deepEqual(result, { ok: true });
  assert.equal(capturedUrl, GOOGLE_GEMINI_VERIFY_URL);
  assert.equal(capturedUrl.includes(ALT_FORMAT_KEY), false);
  assert.equal(capturedHeaders["x-goog-api-key"], ALT_FORMAT_KEY);
});

test("Nhóm 2: Boundary & Edge Cases - key rỗng, chứa khoảng trắng, quá ngắn, 401/403/429, lỗi mạng và storage hỏng", async () => {
  assert.equal(validateGeminiApiKeyFormat("   ").code, "EMPTY");
  assert.equal(validateGeminiApiKeyFormat("bad key with space 1234567890").code, "INVALID_FORMAT");
  assert.equal(validateGeminiApiKeyFormat("short").code, "INVALID_FORMAT");
  assert.equal(maskGeminiApiKey(""), "");
  assert.equal(maskGeminiApiKey("AIza123"), "••••");

  const r401 = await verifyGeminiApiKeyDirect(VALID_KEY, async () => ({ ok: false, status: 401 }));
  assert.equal(r401.ok, false);
  assert.equal(r401.code, "INVALID_KEY");

  const r403 = await verifyGeminiApiKeyDirect(VALID_KEY, async () => ({ ok: false, status: 403 }));
  assert.equal(r403.ok, false);
  assert.equal(r403.code, "INVALID_KEY");

  const r429 = await verifyGeminiApiKeyDirect(VALID_KEY, async () => ({ ok: false, status: 429 }));
  assert.equal(r429.ok, false);
  assert.equal(r429.code, "QUOTA_EXCEEDED");

  const rNet = await verifyGeminiApiKeyDirect(VALID_KEY, async () => {
    throw new TypeError("Failed to fetch");
  });
  assert.equal(rNet.ok, false);
  assert.equal(rNet.code, "NETWORK_ERROR");

  const badSession = createMemoryStorage();
  badSession.setItem(GEMINI_KEY_STORAGE_KEY, "{not-valid-json");
  assert.equal(readStoredGeminiKey(badSession, createMemoryStorage()), null);
});

test("Nhóm 3: State Mutation - đổi mode luôn xóa bản cũ ở kho còn lại và clear xóa cả hai", () => {
  const sessionStore = createMemoryStorage();
  const localStore = createMemoryStorage();

  assert.equal(saveStoredGeminiKey(VALID_KEY, "local", sessionStore, localStore, 100), true);
  assert.ok(localStore.getItem(GEMINI_KEY_STORAGE_KEY));
  assert.equal(sessionStore.getItem(GEMINI_KEY_STORAGE_KEY), null);

  // Chuyển sang session -> local phải bị xóa sạch
  assert.equal(saveStoredGeminiKey(SECOND_KEY, "session", sessionStore, localStore, 200), true);
  assert.ok(sessionStore.getItem(GEMINI_KEY_STORAGE_KEY));
  assert.equal(localStore.getItem(GEMINI_KEY_STORAGE_KEY), null);

  clearStoredGeminiKey(sessionStore, localStore);
  assert.equal(sessionStore.getItem(GEMINI_KEY_STORAGE_KEY), null);
  assert.equal(localStore.getItem(GEMINI_KEY_STORAGE_KEY), null);
});

test("Nhóm 4: Persistence - khôi phục đúng mode và ưu tiên sessionStorage trước localStorage", () => {
  const sessionStore = createMemoryStorage();
  const localStore = createMemoryStorage();

  saveStoredGeminiKey(VALID_KEY, "local", sessionStore, localStore, 100);
  assert.deepEqual(readStoredGeminiKey(sessionStore, localStore), {
    apiKey: VALID_KEY,
    mode: "local",
    savedAt: 100,
  });

  // Nếu cả hai cùng tồn tại (ví dụ user mở tab riêng), session được ưu tiên
  sessionStore.setItem(
    GEMINI_KEY_STORAGE_KEY,
    JSON.stringify({ apiKey: SECOND_KEY, mode: "session", savedAt: 200 }),
  );
  assert.deepEqual(readStoredGeminiKey(sessionStore, localStore), {
    apiKey: SECOND_KEY,
    mode: "session",
    savedAt: 200,
  });
});
