"use client";

import Breadcrumbs from "@/components/Breadcrumbs";

interface AiWorkspaceHeaderProps {
  onResetConversation?: () => void;
  hasActiveSession?: boolean;
  isTyping?: boolean;
  hasError?: boolean;
  hasApiKey?: boolean;
  maskedApiKey?: string;
  apiKeyRequired?: boolean;
  onOpenApiKeyModal?: () => void;
}

export default function AiWorkspaceHeader({
  onResetConversation,
  hasActiveSession,
  isTyping = false,
  hasError = false,
  hasApiKey = false,
  maskedApiKey = "",
  apiKeyRequired = false,
  onOpenApiKeyModal,
}: AiWorkspaceHeaderProps) {
  void maskedApiKey;
  return (
    <div className="w-full max-w-[1600px] mx-auto px-4 lg:px-6 pt-2 pb-1 shrink-0">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E8E4DC] pb-2">
        <div className="flex items-center gap-2 sm:gap-3 flex-wrap">
          <Breadcrumbs
            items={[{ label: "Trang chủ", href: "/" }, { label: "Tìm kiếm với AI" }]}
          />
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          {onOpenApiKeyModal && (
            <button
              type="button"
              onClick={onOpenApiKeyModal}
              className={`group relative inline-flex h-8 w-8 sm:h-7 sm:w-7 items-center justify-center rounded-full border transition-all duration-200 cursor-pointer hover:-translate-y-[0.5px] active:translate-y-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-1 ${
                hasApiKey
                  ? "bg-gradient-to-b from-[#EBF7F2] to-[#DCF0E8] border-[#0F5F4A]/25 text-[#0F5F4A] shadow-[0_1px_2px_rgba(15,95,74,0.08)] hover:border-[#0F5F4A]/45 hover:shadow-[0_2px_8px_rgba(15,95,74,0.16)] focus-visible:ring-[#0F5F4A]/40"
                  : apiKeyRequired
                    ? "bg-gradient-to-b from-amber-50 to-amber-100/90 border-amber-300/90 text-amber-600 shadow-[0_1px_2px_rgba(217,119,6,0.10)] hover:border-amber-400 hover:shadow-[0_2px_8px_rgba(217,119,6,0.20)] focus-visible:ring-amber-400/50"
                    : "bg-white border-[#D8E4DF] text-[#4A5550] shadow-2xs hover:border-[#0F5F4A]/45 hover:text-[#0F5F4A] hover:bg-[#E6F4EE]/40 focus-visible:ring-[#0F5F4A]/40"
              }`}
              title={
                hasApiKey
                  ? "Đang dùng Gemini API Key cá nhân (bấm để đổi hoặc xóa)"
                  : apiKeyRequired
                    ? "Chưa gắn Gemini API Key — bắt buộc gắn để trò chuyện với AI"
                    : "Đang dùng API Key mặc định của hệ thống (bấm để gắn key riêng nếu muốn)"
              }
              aria-label={
                hasApiKey
                  ? "Đang dùng Gemini API Key cá nhân"
                  : apiKeyRequired
                    ? "Chưa gắn Gemini API Key cá nhân"
                    : "Cài đặt Gemini API Key riêng (tùy chọn)"
              }
            >
              <span className="material-symbols-outlined text-[16px] transition-transform duration-200 group-hover:-rotate-12">
                key
              </span>
              {(hasApiKey || apiKeyRequired) && (
                <span
                  className={`absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full ring-2 ring-[#FAF8F4] ${
                    hasApiKey
                      ? "bg-emerald-500"
                      : "bg-amber-500 animate-pulse"
                  }`}
                />
              )}
            </button>
          )}

          {hasActiveSession && onResetConversation && (
            <button
              onClick={onResetConversation}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-white border border-[#E8E4DC] hover:border-[#0F5F4A] text-[#4A5550] hover:text-[#0F5F4A] text-[11px] font-semibold transition cursor-pointer shadow-2xs"
              title="Xoá lịch sử chat và bắt đầu phiên tìm kiếm mới"
            >
              <span className="material-symbols-outlined text-[14px]">refresh</span>
              <span>Hội thoại mới</span>
            </button>
          )}

          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-semibold transition-colors ${
              hasError
                ? "bg-amber-50 border-amber-200 text-amber-800"
                : isTyping
                  ? "bg-[#E6F4EE] border-[#0F5F4A]/25 text-[#0F5F4A]"
                  : "bg-[#E6F4EE]/80 border-[#D8E4DF] text-[#0F5F4A]"
            }`}
          >
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                hasError
                  ? "bg-amber-500"
                  : isTyping
                    ? "bg-[#0F5F4A] animate-ping"
                    : "bg-[#0F5F4A]"
              }`}
            ></span>
            <span>
              {hasError
                ? "Mất kết nối Agent"
                : isTyping
                  ? "AI đang phân tích..."
                  : "AI Agent sẵn sàng"}
            </span>
          </span>
        </div>
      </div>
    </div>
  );
}