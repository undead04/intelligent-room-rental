"use client";

import { useEffect, useState } from "react";
import {
  DEFAULT_GEMINI_MODEL,
  GOOGLE_AI_STUDIO_KEY_URL,
  type GeminiKeyStorageMode,
  type KeyValidationResult,
  normalizeGeminiApiKey,
} from "@/lib/storage/geminiKey";

interface GeminiKeyModalProps {
  isOpen: boolean;
  currentApiKey: string;
  currentStorageMode: GeminiKeyStorageMode;
  activeModelName?: string;
  apiKeyRequired?: boolean;
  notice?: string | null;
  onClose: () => void;
  onVerifyAndSave: (rawKey: string, mode: GeminiKeyStorageMode) => Promise<KeyValidationResult>;
  onSaveWithoutVerify: (rawKey: string, mode: GeminiKeyStorageMode) => KeyValidationResult;
  onClearKey: () => void;
  onActivated?: (savedKey: string) => void;
}

interface GeminiKeyModalBodyProps {
  currentApiKey: string;
  currentStorageMode: GeminiKeyStorageMode;
  activeModelName: string;
  apiKeyRequired: boolean;
  notice?: string | null;
  onClose: () => void;
  onVerifyAndSave: (rawKey: string, mode: GeminiKeyStorageMode) => Promise<KeyValidationResult>;
  onSaveWithoutVerify: (rawKey: string, mode: GeminiKeyStorageMode) => KeyValidationResult;
  onClearKey: () => void;
  onActivated?: (savedKey: string) => void;
}

function GeminiKeyModalBody({
  currentApiKey,
  currentStorageMode,
  activeModelName,
  apiKeyRequired,
  notice,
  onClose,
  onVerifyAndSave,
  onSaveWithoutVerify,
  onClearKey,
  onActivated,
}: GeminiKeyModalBodyProps) {
  const [keyInput, setKeyInput] = useState("");
  const [storageMode, setStorageMode] = useState<GeminiKeyStorageMode>(currentStorageMode);
  const [showKey, setShowKey] = useState(false);
  const [isVerifying, setIsVerifying] = useState(false);
  const [errorResult, setErrorResult] = useState<KeyValidationResult | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const hasExistingKey = Boolean(currentApiKey.trim());
  const canBypassVerify = Boolean(
    errorResult &&
      errorResult.code !== "EMPTY" &&
      errorResult.code !== "INVALID_FORMAT",
  );

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (isVerifying) return;
    setErrorResult(null);
    setSuccessMessage(null);
    setIsVerifying(true);
    try {
      const result = await onVerifyAndSave(keyInput, storageMode);
      if (!result.ok) {
        setErrorResult(result);
        return;
      }
      const cleanedKey = normalizeGeminiApiKey(keyInput);
      setSuccessMessage("API Key hợp lệ và đã sẵn sàng sử dụng!");
      setTimeout(() => {
        onActivated?.(cleanedKey);
        onClose();
      }, 280);
    } finally {
      setIsVerifying(false);
    }
  };

  const handleBypassSave = () => {
    setErrorResult(null);
    const result = onSaveWithoutVerify(keyInput, storageMode);
    if (!result.ok) {
      setErrorResult(result);
      return;
    }
    const cleanedKey = normalizeGeminiApiKey(keyInput);
    setSuccessMessage("Đã lưu tạm API Key trên trình duyệt.");
    setTimeout(() => {
      onActivated?.(cleanedKey);
      onClose();
    }, 200);
  };

  const handleClear = () => {
    onClearKey();
    setKeyInput("");
    setStorageMode("session");
    setErrorResult(null);
    setSuccessMessage(
      !apiKeyRequired
        ? "Đã xóa API Key cá nhân. Hệ thống sẽ quay lại dùng API Key mặc định."
        : "Đã xóa hoàn toàn API Key khỏi trình duyệt.",
    );
  };

  return (
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-[#121E1A]/45 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="gemini-key-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          onClose();
        }
      }}
    >
      <div className="w-full max-w-lg rounded-2xl border border-[#D8E4DF] bg-white shadow-xl overflow-hidden max-h-[92vh] flex flex-col">
        {/* Header */}
        <div className="px-5 py-4 border-b border-[#E8E4DC] bg-[#FAF8F4] flex items-start justify-between gap-3 shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#E6F4EE] border border-[#0F5F4A]/20 flex items-center justify-center text-[#0F5F4A] shrink-0">
              <span className="material-symbols-outlined text-[22px]">key</span>
            </div>
            <div>
              <h2
                id="gemini-key-modal-title"
                className="text-base font-bold text-[#121E1A] leading-snug"
              >
                Gắn Gemini API Key cá nhân
              </h2>
              <p className="text-xs text-[#4A5550] mt-0.5 flex items-center gap-1.5 flex-wrap">
                <span>Model mặc định:</span>
                <code className="px-1.5 py-0.5 rounded-md bg-white border border-[#D8E4DF] text-[#0F5F4A] font-mono text-[11px] font-semibold">
                  {activeModelName}
                </code>
                <span className="text-[#0F5F4A] font-semibold">· Có gói miễn phí</span>
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="w-8 h-8 rounded-full flex items-center justify-center text-[#6F7974] hover:text-[#121E1A] hover:bg-[#E8E4DC]/60 transition cursor-pointer shrink-0"
            aria-label="Đóng cửa sổ"
          >
            <span className="material-symbols-outlined text-[20px]">close</span>
          </button>
        </div>

        {/* Body */}
        <form onSubmit={handleSubmit} className="p-5 space-y-4 overflow-y-auto text-sm">
          {notice && (
            <div className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-900 flex items-start gap-2">
              <span className="material-symbols-outlined text-[16px] text-[#D97706] shrink-0 mt-0.5">
                info
              </span>
              <span>{notice}</span>
            </div>
          )}

          {!notice && !apiKeyRequired && !hasExistingKey && (
            <div className="rounded-xl border border-[#0F5F4A]/20 bg-[#E6F4EE]/60 px-3.5 py-2.5 text-xs text-[#0F5F4A] flex items-start gap-2">
              <span className="material-symbols-outlined text-[16px] text-[#0F5F4A] shrink-0 mt-0.5">
                check_circle
              </span>
              <span>
                Hệ thống đang dùng sẵn API Key mặc định — bạn có thể chat ngay mà không cần nhập key. Chỉ cần gắn Gemini API Key cá nhân bên dưới nếu muốn dùng hạn mức riêng.
              </span>
            </div>
          )}

          {/* Quick 3-step guide */}
          <div className="rounded-xl border border-[#D8E4DF] bg-[#FAF8F4] p-3.5 space-y-2.5">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className="text-xs font-bold text-[#0F5F4A] flex items-center gap-1.5">
                <span className="material-symbols-outlined text-[16px]">bolt</span>
                <span>Lấy key miễn phí trong 30 giây</span>
              </span>
              <a
                href={GOOGLE_AI_STUDIO_KEY_URL}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-xs font-bold text-[#0F5F4A] bg-white border border-[#0F5F4A]/25 hover:bg-[#E6F4EE] px-2.5 py-1 rounded-lg transition"
              >
                <span>Mở Google AI Studio</span>
                <span className="material-symbols-outlined text-[14px]">open_in_new</span>
              </a>
            </div>
            <ol className="text-xs text-[#4A5550] space-y-1 list-decimal list-inside leading-relaxed">
              <li>Đăng nhập tài khoản Google tại Google AI Studio.</li>
              <li>Bấm <strong>Create API key</strong> và sao chép API Key vừa tạo.</li>
              <li>Dán vào ô bên dưới — trình duyệt sẽ kiểm tra trực tiếp với Google.</li>
            </ol>
          </div>

          {/* API Key Input */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <label htmlFor="homigo-gemini-key-input" className="text-xs font-bold text-[#121E1A]">
                Gemini API Key
              </label>
              {hasExistingKey && (
                <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#0F5F4A] bg-[#E6F4EE] px-2 py-0.5 rounded-full">
                  <span className="material-symbols-outlined text-[13px]">check_circle</span>
                  <span>Đã kích hoạt</span>
                </span>
              )}
            </div>
            <div className="relative">
              <input
                id="homigo-gemini-key-input"
                type={showKey ? "text" : "password"}
                value={keyInput}
                onChange={(e) => {
                  setKeyInput(e.target.value);
                  if (errorResult) setErrorResult(null);
                  if (successMessage) setSuccessMessage(null);
                }}
                placeholder={
                  hasExistingKey
                    ? "Đã lưu key — dán key mới vào đây nếu muốn thay đổi..."
                    : "Dán Gemini API Key của bạn vào đây..."
                }
                autoComplete="off"
                spellCheck={false}
                className="w-full rounded-xl border border-[#D8E4DF] bg-[#FAF8F4] pl-3.5 pr-10 py-2.5 text-sm font-mono text-[#121E1A] placeholder-[#6F7974] focus:bg-white focus:border-[#0F5F4A] focus:outline-none focus:ring-2 focus:ring-[#0F5F4A]/15 transition"
              />
              <button
                type="button"
                onClick={() => setShowKey((prev) => !prev)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#6F7974] hover:text-[#121E1A] cursor-pointer p-1"
                aria-label={showKey ? "Ẩn API Key" : "Hiện API Key"}
              >
                <span className="material-symbols-outlined text-[18px]">
                  {showKey ? "visibility_off" : "visibility"}
                </span>
              </button>
            </div>
          </div>

          {/* Storage mode */}
          <fieldset className="space-y-2">
            <legend className="text-xs font-bold text-[#121E1A]">
              Nơi lưu trên trình duyệt của bạn
            </legend>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <label
                className={`flex items-start gap-2.5 p-2.5 rounded-xl border cursor-pointer transition ${
                  storageMode === "session"
                    ? "border-[#0F5F4A] bg-[#E6F4EE]/55"
                    : "border-[#D8E4DF] bg-white hover:bg-[#FAF8F4]"
                }`}
              >
                <input
                  type="radio"
                  name="gemini-key-storage-mode"
                  value="session"
                  checked={storageMode === "session"}
                  onChange={() => setStorageMode("session")}
                  className="mt-0.5 accent-[#0F5F4A]"
                />
                <span className="text-xs leading-snug">
                  <strong className="block text-[#121E1A]">Chỉ dùng trong tab này</strong>
                  <span className="text-[#4A5550]">Tự xóa khi đóng tab (khuyên dùng)</span>
                </span>
              </label>
              <label
                className={`flex items-start gap-2.5 p-2.5 rounded-xl border cursor-pointer transition ${
                  storageMode === "local"
                    ? "border-[#0F5F4A] bg-[#E6F4EE]/55"
                    : "border-[#D8E4DF] bg-white hover:bg-[#FAF8F4]"
                }`}
              >
                <input
                  type="radio"
                  name="gemini-key-storage-mode"
                  value="local"
                  checked={storageMode === "local"}
                  onChange={() => setStorageMode("local")}
                  className="mt-0.5 accent-[#0F5F4A]"
                />
                <span className="text-xs leading-snug">
                  <strong className="block text-[#121E1A]">Nhớ trên trình duyệt này</strong>
                  <span className="text-[#4A5550]">Chỉ nên bật trên máy cá nhân</span>
                </span>
              </label>
            </div>
          </fieldset>

          {/* Status messages */}
          {errorResult && (
            <div className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-800 space-y-2">
              <div className="flex items-start gap-2">
                <span className="material-symbols-outlined text-[16px] text-[#DC2626] shrink-0 mt-0.5">
                  error
                </span>
                <span>{errorResult.message}</span>
              </div>
              {canBypassVerify && (
                <button
                  type="button"
                  onClick={handleBypassSave}
                  className="text-xs font-bold text-[#0F5F4A] underline underline-offset-2 hover:text-[#0B4A39] cursor-pointer"
                >
                  Lưu trực tiếp vào trình duyệt (bỏ qua bước kiểm tra)
                </button>
              )}
            </div>
          )}

          {successMessage && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-emerald-800 flex items-center gap-2">
              <span className="material-symbols-outlined text-[16px] text-emerald-600 shrink-0">
                check_circle
              </span>
              <span className="font-semibold">{successMessage}</span>
            </div>
          )}

          {/* Transparency & Trust box */}
          <div className="rounded-xl border border-[#0F5F4A]/20 bg-[#E6F4EE]/45 p-3.5 space-y-1.5 text-[11.5px] text-[#121E1A]">
            <p className="font-bold text-[#0F5F4A] flex items-center gap-1.5">
              <span className="material-symbols-outlined text-[16px]">verified_user</span>
              <span>Cam kết không lưu trữ &amp; minh bạch</span>
            </p>
            <ul className="space-y-1 text-[#4A5550] list-disc list-inside leading-relaxed">
              <li>
                Bước kiểm tra key gọi <strong>trực tiếp từ trình duyệt tới Google API</strong> (bạn có thể kiểm chứng qua DevTools → Network).
              </li>
              <li>
                Key chỉ được gửi qua header <code className="font-mono text-[#0F5F4A]">X-Gemini-Api-Key</code> trên kết nối HTTPS cho từng lượt chat AI.
              </li>
              <li>
                Server Homigo <strong>không lưu</strong> key vào database, không ghi log/trace và không cache trong RAM sau khi trả lời xong.
              </li>
            </ul>
            <p className="text-[11px] text-[#6F7974] pt-0.5">
              Mẹo an toàn: Hãy tạo 1 API Key riêng cho Homigo để có thể xóa/thu hồi bất cứ lúc nào trên Google AI Studio.
            </p>
          </div>

          {/* Actions */}
          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            {hasExistingKey ? (
              <button
                type="button"
                onClick={handleClear}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-red-200 bg-white hover:bg-red-50 text-[#DC2626] text-xs font-semibold transition cursor-pointer"
              >
                <span className="material-symbols-outlined text-[16px]">delete</span>
                <span>Xóa key</span>
              </button>
            ) : (
              <span />
            )}

            <div className="flex items-center gap-2 ml-auto">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 rounded-xl border border-[#D8E4DF] bg-white hover:bg-[#F5F2EB] text-[#121E1A] text-xs font-semibold transition cursor-pointer"
              >
                Đóng
              </button>
              <button
                type="submit"
                disabled={isVerifying || !keyInput.trim()}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#0F5F4A] hover:bg-[#0B4A39] disabled:opacity-50 text-white text-xs font-bold shadow-xs transition cursor-pointer"
              >
                <span
                  className={`material-symbols-outlined text-[16px] ${
                    isVerifying ? "animate-spin" : ""
                  }`}
                >
                  {isVerifying ? "progress_activity" : "verified"}
                </span>
                <span>{isVerifying ? "Đang kiểm tra..." : "Kiểm tra & Kích hoạt"}</span>
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}

export default function GeminiKeyModal({
  isOpen,
  currentApiKey,
  currentStorageMode,
  activeModelName = DEFAULT_GEMINI_MODEL,
  apiKeyRequired = false,
  notice,
  onClose,
  onVerifyAndSave,
  onSaveWithoutVerify,
  onClearKey,
  onActivated,
}: GeminiKeyModalProps) {
  if (!isOpen) return null;

  return (
    <GeminiKeyModalBody
      key={`${currentStorageMode}:${currentApiKey ? "has" : "empty"}:${notice ?? ""}`}
      currentApiKey={currentApiKey}
      currentStorageMode={currentStorageMode}
      activeModelName={activeModelName}
      apiKeyRequired={apiKeyRequired}
      notice={notice}
      onClose={onClose}
      onVerifyAndSave={onVerifyAndSave}
      onSaveWithoutVerify={onSaveWithoutVerify}
      onClearKey={onClearKey}
      onActivated={onActivated}
    />
  );
}
