export const GEMINI_KEY_STORAGE_KEY = "homigo_gemini_api_key_v1";
export const DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite";
export const GOOGLE_AI_STUDIO_KEY_URL = "https://aistudio.google.com/apikey";
export const GOOGLE_GEMINI_VERIFY_URL = "https://generativelanguage.googleapis.com/v1beta/models";

export type GeminiKeyStorageMode = "session" | "local";

export interface StoredGeminiKey {
  apiKey: string;
  mode: GeminiKeyStorageMode;
  savedAt: number;
}

export type KeyValidationErrorCode =
  | "EMPTY"
  | "INVALID_FORMAT"
  | "INVALID_KEY"
  | "QUOTA_EXCEEDED"
  | "NETWORK_ERROR";

export interface KeyValidationResult {
  ok: boolean;
  code?: KeyValidationErrorCode;
  message?: string;
}

export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

export type FetchLike = (input: string, init?: RequestInit) => Promise<{
  ok: boolean;
  status: number;
  json?: () => Promise<unknown>;
}>;

/**
 * Làm sạch chuỗi API Key do người dùng dán vào (xóa khoảng trắng, xuống dòng và dấu nháy bọc ngoài).
 */
export function normalizeGeminiApiKey(raw: string): string {
  if (typeof raw !== "string") return "";
  let cleaned = raw.trim();
  while (
    cleaned.length >= 2 &&
    ((cleaned.startsWith('"') && cleaned.endsWith('"')) ||
      (cleaned.startsWith("'") && cleaned.endsWith("'")))
  ) {
    cleaned = cleaned.slice(1, -1).trim();
  }
  return cleaned;
}

/**
 * Kiểm tra định dạng cơ bản của Google Gemini API Key (bắt đầu bằng AIza, không chứa khoảng trắng).
 */
export function validateGeminiApiKeyFormat(raw: string): KeyValidationResult {
  const key = normalizeGeminiApiKey(raw);
  if (!key) {
    return {
      ok: false,
      code: "EMPTY",
      message: "Vui lòng nhập Gemini API Key.",
    };
  }
  if (/\s/.test(key)) {
    return {
      ok: false,
      code: "INVALID_FORMAT",
      message: "API Key không được chứa khoảng trắng ở giữa.",
    };
  }
  if (!key.startsWith("AIza")) {
    return {
      ok: false,
      code: "INVALID_FORMAT",
      message: "Gemini API Key hợp lệ thường bắt đầu bằng \"AIza\". Vui lòng kiểm tra lại.",
    };
  }
  if (key.length < 30) {
    return {
      ok: false,
      code: "INVALID_FORMAT",
      message: "Gemini API Key quá ngắn. Vui lòng dán đầy đủ key từ Google AI Studio.",
    };
  }
  return { ok: true };
}

/**
 * Che bớt ký tự ở giữa để hiển thị an toàn trên giao diện (vd: AIza...x9Qp).
 */
export function maskGeminiApiKey(raw: string): string {
  const key = normalizeGeminiApiKey(raw);
  if (!key) return "";
  if (key.length <= 8) return "••••";
  return `${key.slice(0, 4)}...${key.slice(-4)}`;
}

function parseStoredPayload(raw: string | null, expectedMode: GeminiKeyStorageMode): StoredGeminiKey | null {
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as Partial<StoredGeminiKey>;
    if (!parsed || typeof parsed.apiKey !== "string") return null;
    const key = normalizeGeminiApiKey(parsed.apiKey);
    if (!key) return null;
    return {
      apiKey: key,
      mode: expectedMode,
      savedAt: typeof parsed.savedAt === "number" && Number.isFinite(parsed.savedAt) ? parsed.savedAt : 0,
    };
  } catch {
    return null;
  }
}

/**
 * Đọc Gemini API Key đã lưu trên trình duyệt (ưu tiên sessionStorage trước localStorage).
 */
export function readStoredGeminiKey(
  sessionStore?: StorageLike | null,
  localStore?: StorageLike | null,
): StoredGeminiKey | null {
  try {
    const fromSession = parseStoredPayload(sessionStore?.getItem(GEMINI_KEY_STORAGE_KEY) ?? null, "session");
    if (fromSession) return fromSession;
  } catch {
    // Bỏ qua lỗi trình duyệt chặn storage
  }
  try {
    const fromLocal = parseStoredPayload(localStore?.getItem(GEMINI_KEY_STORAGE_KEY) ?? null, "local");
    if (fromLocal) return fromLocal;
  } catch {
    // Bỏ qua lỗi trình duyệt chặn storage
  }
  return null;
}

/**
 * Lưu Gemini API Key vào kho được chọn và luôn xóa bản cũ ở kho còn lại để tránh tồn tại song song.
 */
export function saveStoredGeminiKey(
  rawApiKey: string,
  mode: GeminiKeyStorageMode,
  sessionStore?: StorageLike | null,
  localStore?: StorageLike | null,
  now: number = Date.now(),
): boolean {
  const apiKey = normalizeGeminiApiKey(rawApiKey);
  if (!apiKey) return false;

  const targetStore = mode === "session" ? sessionStore : localStore;
  const otherStore = mode === "session" ? localStore : sessionStore;

  try {
    otherStore?.removeItem(GEMINI_KEY_STORAGE_KEY);
  } catch {
    // Bỏ qua lỗi xóa ở kho phụ
  }

  if (!targetStore) return false;
  try {
    const payload: StoredGeminiKey = {
      apiKey,
      mode,
      savedAt: now,
    };
    targetStore.setItem(GEMINI_KEY_STORAGE_KEY, JSON.stringify(payload));
    return true;
  } catch {
    return false;
  }
}

/**
 * Xóa sạch Gemini API Key khỏi cả sessionStorage và localStorage.
 */
export function clearStoredGeminiKey(
  sessionStore?: StorageLike | null,
  localStore?: StorageLike | null,
): void {
  try {
    sessionStore?.removeItem(GEMINI_KEY_STORAGE_KEY);
  } catch {
    // Bỏ qua lỗi trình duyệt chặn storage
  }
  try {
    localStore?.removeItem(GEMINI_KEY_STORAGE_KEY);
  } catch {
    // Bỏ qua lỗi trình duyệt chặn storage
  }
}

/**
 * Kiểm tra Gemini API Key trực tiếp từ trình duyệt tới Google API (KHÔNG đi qua server Homigo).
 * Key được truyền qua header `x-goog-api-key` thay vì query string.
 */
export async function verifyGeminiApiKeyDirect(
  rawApiKey: string,
  fetchFn: FetchLike | undefined = typeof fetch === "function" ? fetch : undefined,
): Promise<KeyValidationResult> {
  const formatCheck = validateGeminiApiKeyFormat(rawApiKey);
  if (!formatCheck.ok) {
    return formatCheck;
  }

  if (!fetchFn) {
    return {
      ok: false,
      code: "NETWORK_ERROR",
      message: "Trình duyệt không hỗ trợ kiểm tra kết nối trực tiếp tới Google API.",
    };
  }

  const apiKey = normalizeGeminiApiKey(rawApiKey);
  try {
    const response = await fetchFn(GOOGLE_GEMINI_VERIFY_URL, {
      method: "GET",
      headers: {
        "x-goog-api-key": apiKey,
        Accept: "application/json",
      },
    });

    if (response.ok) {
      return { ok: true };
    }
    if (response.status === 400 || response.status === 401 || response.status === 403) {
      return {
        ok: false,
        code: "INVALID_KEY",
        message: "API Key không hợp lệ, chưa bật Gemini API hoặc đã bị thu hồi.",
      };
    }
    if (response.status === 429) {
      return {
        ok: false,
        code: "QUOTA_EXCEEDED",
        message: "API Key hợp lệ nhưng hiện đang chạm giới hạn lượt gọi (429). Vui lòng đợi một lát rồi thử lại.",
      };
    }
    return {
      ok: false,
      code: "NETWORK_ERROR",
      message: `Không thể xác thực key với Google API (HTTP ${response.status}).`,
    };
  } catch {
    return {
      ok: false,
      code: "NETWORK_ERROR",
      message: "Không thể kết nối trực tiếp tới Google API để kiểm tra (có thể do mạng hoặc trình chặn quảng cáo).",
    };
  }
}
