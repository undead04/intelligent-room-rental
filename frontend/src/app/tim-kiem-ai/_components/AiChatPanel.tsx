"use client";

import { useEffect, useRef } from "react";
import ChatMessageItem from "@/app/tim-kiem-ai/_components/ChatMessageItem";
import { QUICK_PROMPT_SUGGESTIONS } from "@/app/tim-kiem-ai/_constants/aiWorkspace";
import type { ChatMessage } from "@/app/tim-kiem-ai/types";

interface AiChatPanelProps {
  messages: ChatMessage[];
  isTyping: boolean;
  inputValue: string;
  onInputChange: (value: string) => void;
  onSubmit: (event: React.FormEvent) => void;
  onSelectQuestion?: (question: string) => void;
  activeSnapshotMessageId?: string | null;
  onSelectSnapshot?: (messageId: string) => void;
  hasApiKey?: boolean;
  apiKeyRequired?: boolean;
  onOpenApiKeyModal?: () => void;
}

const MAX_TEXTAREA_HEIGHT = 132;

export default function AiChatPanel({
  messages,
  isTyping,
  inputValue,
  onInputChange,
  onSubmit,
  onSelectQuestion,
  activeSnapshotMessageId = null,
  onSelectSnapshot,
  hasApiKey = false,
  apiKeyRequired = false,
  onOpenApiKeyModal,
}: AiChatPanelProps) {
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const formRef = useRef<HTMLFormElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isTyping]);

  // Tự động co giãn chiều cao textarea theo nội dung nhập và reset khi xóa rỗng
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    const nextHeight = Math.min(el.scrollHeight, MAX_TEXTAREA_HEIGHT);
    el.style.height = `${nextHeight}px`;
    el.style.overflowY = el.scrollHeight > MAX_TEXTAREA_HEIGHT ? "auto" : "hidden";
  }, [inputValue]);

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (!isTyping && inputValue.trim()) {
        formRef.current?.requestSubmit();
      }
    }
  };

  const showQuickPrompts = messages.length <= 1 && !isTyping && Boolean(onSelectQuestion);

  return (
    <section className="lg:col-span-4 bg-white rounded-2xl border border-[#D8E4DF] shadow-[0_2px_12px_rgba(15,95,74,0.04)] flex flex-col h-[520px] lg:h-full min-h-0 overflow-hidden">
      {/* Section Header — chuẩn chiều cao đồng nhất 44px */}
      <div className="h-11 px-4 border-b border-[#E8E4DC] flex items-center justify-between gap-2 bg-white shrink-0">
        <h2 className="text-[13.5px] font-bold text-[#0F5F4A] flex items-center gap-2 whitespace-nowrap">
          <span className="w-2 h-2 rounded-full bg-[#0F5F4A] shrink-0"></span>
          <span>1. Chat &amp; Nhập yêu cầu</span>
        </h2>
        <span className="text-[11px] font-semibold text-[#0F5F4A] bg-[#E6F4EE] border border-[#0F5F4A]/15 px-2.5 py-0.5 rounded-full whitespace-nowrap shrink-0">
          AI Assistant
        </span>
      </div>

      {/* Chat Conversation Messages Container */}
      <div className="flex-1 min-h-0 p-3.5 sm:p-4 overflow-y-auto space-y-4 text-[13px] leading-relaxed bg-[#FAF8F4]/55">
        {messages.map((message, idx) => {
          const isLatest =
            idx === messages.length - 1 ||
            (idx === messages.length - 2 && messages[messages.length - 1]?.isStreaming);

          return (
            <ChatMessageItem
              key={message.id}
              message={message}
              isLatest={Boolean(isLatest)}
              isTyping={isTyping}
              onSelectQuestion={onSelectQuestion}
              activeSnapshotMessageId={activeSnapshotMessageId}
              onSelectSnapshot={onSelectSnapshot}
              onOpenApiKeyModal={onOpenApiKeyModal}
            />
          );
        })}

        {showQuickPrompts && (
          <div className="pl-10 space-y-2 pt-1 animate-fade-in">
            <p className="text-[11px] font-bold uppercase tracking-wider text-[#6F7974] flex items-center gap-1.5">
              <span className="material-symbols-outlined text-[14px] text-[#0F5F4A]">
                auto_awesome
              </span>
              <span>Gợi ý tìm nhanh</span>
            </p>
            <div className="grid grid-cols-1 gap-2">
              {QUICK_PROMPT_SUGGESTIONS.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onSelectQuestion?.(item.prompt)}
                  className="group w-full text-left p-2.5 rounded-xl bg-white border border-[#D8E4DF] hover:border-[#0F5F4A] hover:bg-[#E6F4EE]/45 transition-all cursor-pointer shadow-2xs flex items-start gap-2.5"
                >
                  <span className="w-7 h-7 rounded-lg bg-[#E6F4EE] text-[#0F5F4A] flex items-center justify-center shrink-0 group-hover:bg-[#0F5F4A] group-hover:text-white transition-colors">
                    <span className="material-symbols-outlined text-[15px]">{item.icon}</span>
                  </span>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[12px] font-semibold text-[#121E1A] group-hover:text-[#0F5F4A] leading-snug">
                        {item.label}
                      </span>
                      <span className="text-[10px] font-bold text-[#0F5F4A] bg-[#F5F2EB] px-1.5 py-0.5 rounded-md shrink-0">
                        {item.tag}
                      </span>
                    </div>
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}

        {isTyping && !messages.some((m) => m.isStreaming) && (
          <div className="flex items-center gap-2 text-xs text-[#4A5550] pl-10">
            <span className="w-2 h-2 rounded-full bg-[#0F5F4A] animate-bounce"></span>
            <span className="w-2 h-2 rounded-full bg-[#0F5F4A] animate-bounce delay-100"></span>
            <span className="w-2 h-2 rounded-full bg-[#0F5F4A] animate-bounce delay-200"></span>
            <span className="italic text-[11.5px]">AI đang phân tích yêu cầu mới...</span>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Inline API Key prompt banner when user hasn't configured a key */}
      {!hasApiKey && onOpenApiKeyModal && (
        <div className="px-3 py-2 border-t border-amber-200/80 bg-amber-50/90 flex items-center justify-between gap-2 shrink-0">
          <div className="flex items-center gap-2 min-w-0 text-[11.5px] text-amber-900">
            <span className="material-symbols-outlined text-[16px] text-[#D97706] shrink-0">
              key
            </span>
            <span className="truncate">
              {apiKeyRequired
                ? "Gắn Gemini API Key để bắt đầu chat (không lưu trên server)."
                : "Dùng Gemini API Key riêng (không lưu trên server)."}
            </span>
          </div>
          <button
            type="button"
            onClick={onOpenApiKeyModal}
            className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#E88C38] hover:bg-[#d67a27] text-white text-[11px] font-bold transition cursor-pointer shadow-2xs"
          >
            <span>Gắn Key (30s)</span>
          </button>
        </div>
      )}

      {/* Chat Input Footer */}
      <form
        ref={formRef}
        onSubmit={onSubmit}
        className="p-2.5 sm:p-3 border-t border-[#E8E4DC] bg-white shrink-0"
      >
        <div className="flex items-end gap-2 bg-[#FAF8F4] border border-[#D8E4DF] rounded-2xl pl-3.5 pr-2 py-2 focus-within:ring-2 focus-within:ring-[#0F5F4A]/20 focus-within:border-[#0F5F4A] focus-within:bg-white transition">
          <textarea
            ref={textareaRef}
            rows={1}
            data-ai-chat-input="true"
            value={inputValue}
            onChange={(e) => onInputChange(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Nhập yêu cầu (vd: 'gần UIT dưới 4tr có máy lạnh')..."
            className="w-full resize-none bg-transparent py-1 text-[13.5px] leading-[1.45] text-[#121E1A] focus:outline-none placeholder-[#6F7974] max-h-[132px] break-words"
          />
          <button
            type="submit"
            disabled={isTyping || !inputValue.trim()}
            className="shrink-0 w-8 h-8 bg-[#0F5F4A] hover:bg-[#0B4A39] disabled:opacity-40 text-white rounded-xl flex items-center justify-center transition shadow-xs cursor-pointer"
            aria-label="Gửi yêu cầu"
          >
            <span className="material-symbols-outlined text-[17px]">send</span>
          </button>
        </div>
        <p className="mt-1.5 px-1 text-[10.5px] text-[#6F7974] flex items-center justify-between">
          <span>Enter để gửi · Shift + Enter để xuống dòng</span>
        </p>
      </form>
    </section>
  );
}