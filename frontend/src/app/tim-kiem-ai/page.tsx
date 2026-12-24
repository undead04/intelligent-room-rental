"use client";

import { useRef } from "react";
import SiteLayout from "@/components/SiteLayout";
import AgentInsightPanel from "@/app/tim-kiem-ai/_components/AgentInsightPanel";
import AiChatPanel from "@/app/tim-kiem-ai/_components/AiChatPanel";
import AiWorkspaceHeader from "@/app/tim-kiem-ai/_components/AiWorkspaceHeader";
import GeminiKeyModal from "@/app/tim-kiem-ai/_components/GeminiKeyModal";
import RoomMapPanel from "@/app/tim-kiem-ai/_components/RoomMapPanel";
import RoomResultsPanel from "@/app/tim-kiem-ai/_components/RoomResultsPanel";
import { useAiChat } from "@/app/tim-kiem-ai/_hooks/useAiChat";
import { useGeminiApiKey } from "@/app/tim-kiem-ai/_hooks/useGeminiApiKey";
import BackendConnectionError from "@/components/BackendConnectionError";

export default function AIChatWorkspacePage() {
  const pendingPromptRef = useRef<string | null>(null);
  const geminiKey = useGeminiApiKey();

  const {
    messages,
    inputValue,
    setInputValue,
    isTyping,
    isPaging,
    sendMessage,
    rooms,
    currentPage,
    totalPages,
    totalRooms,
    goToPage,
    preferences,
    selectedRoomId,
    setSelectedRoomId,
    activeSnapshotMessageId,
    activeSnapshot,
    isViewingOlderSnapshot,
    snapshotCount,
    selectSnapshot,
    jumpToLatestSnapshot,
    connectionError,
    apiKeyError,
    clearApiKeyError,
    resetConversation,
    hasActiveSession,
  } = useAiChat({
    apiKey: geminiKey.apiKey,
    serverRequiresKey: geminiKey.serverRequiresKey,
    onRequireApiKey: (pendingPrompt) => {
      pendingPromptRef.current = pendingPrompt;
      geminiKey.openModal(
        "Gắn Gemini API Key để tự động gửi câu hỏi vừa nhập. Key chỉ lưu trên trình duyệt của bạn.",
      );
    },
  });

  const selectedRoom = rooms.find((room) => room.id === selectedRoomId) || rooms[0] || null;

  const handleCloseKeyModal = () => {
    geminiKey.closeModal();
  };

  const handleKeyActivated = (savedKey: string) => {
    clearApiKeyError();
    const pending = pendingPromptRef.current;
    pendingPromptRef.current = null;
    if (pending) {
      setInputValue("");
      void sendMessage(undefined, pending, savedKey);
    }
  };

  return (
    <SiteLayout
      hideFooter
      className="bg-[#FAF8F4] text-[#121E1A] antialiased h-screen flex flex-col overflow-hidden"
    >
      {/* BREADCRUMB & CONTEXT HEADER */}
      <AiWorkspaceHeader
        onResetConversation={resetConversation}
        hasActiveSession={hasActiveSession}
        isTyping={isTyping}
        hasError={Boolean(connectionError)}
        hasApiKey={geminiKey.hasApiKey}
        maskedApiKey={geminiKey.maskedApiKey}
        apiKeyRequired={geminiKey.serverRequiresKey}
        onOpenApiKeyModal={() => geminiKey.openModal()}
      />

      {/* MAIN WORKSPACE LAYOUT (Viewport Fit: No whole-page scroll on desktop) */}
      <main className="flex-1 min-h-0 px-3 sm:px-4 lg:px-6 pb-3 pt-1 max-w-[1600px] w-full mx-auto flex flex-col overflow-y-auto lg:overflow-hidden">
        {apiKeyError && (
          <div className="mb-2 shrink-0 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-amber-900">
            <div className="flex items-center gap-2 min-w-0">
              <span className="material-symbols-outlined text-[18px] text-[#D97706] shrink-0">
                key
              </span>
              <span className="font-medium truncate">{apiKeyError}</span>
            </div>
            <button
              type="button"
              onClick={() => geminiKey.openModal()}
              className="shrink-0 inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-[#0F5F4A] hover:bg-[#0B4A39] text-white text-xs font-bold transition cursor-pointer"
            >
              <span>Gắn / Đổi API Key</span>
            </button>
          </div>
        )}
        {connectionError && !apiKeyError && (
          <BackendConnectionError
            message={connectionError}
            variant="banner"
            serviceName="AI Agent Microservice"
            port="8001"
            className="mb-2 shrink-0"
            onRetry={() => sendMessage(undefined, inputValue || "Tìm phòng gần UIT dưới 5 triệu có máy lạnh")}
          />
        )}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5 flex-1 min-h-0 h-auto lg:h-full">
          {/* COLUMN 1: CHAT / NHẬP YÊU CẦU (Col span 4) */}
          <AiChatPanel
            messages={messages}
            isTyping={isTyping}
            inputValue={inputValue}
            onInputChange={setInputValue}
            onSubmit={sendMessage}
            activeSnapshotMessageId={activeSnapshotMessageId}
            onSelectSnapshot={selectSnapshot}
            hasApiKey={geminiKey.hasApiKey}
            apiKeyRequired={geminiKey.serverRequiresKey}
            onOpenApiKeyModal={() => geminiKey.openModal()}
            onSelectQuestion={(question) => {
              if (question.includes("Tùy chỉnh tiêu chí") || question.startsWith("✏️")) {
                setInputValue("Tôi muốn điều chỉnh: ");
                setTimeout(() => {
                  const inputEl = document.querySelector(
                    'textarea[data-ai-chat-input="true"], input[type="text"]'
                  ) as HTMLTextAreaElement | HTMLInputElement | null;
                  if (inputEl) {
                    inputEl.focus();
                    inputEl.setSelectionRange(inputEl.value.length, inputEl.value.length);
                  }
                }, 50);
              } else {
                sendMessage(undefined, question);
              }
            }}
          />

          {/* COLUMN 2: KẾT QUẢ DANH SÁCH PHÒNG (Col span 4) */}
          <RoomResultsPanel
            rooms={rooms}
            selectedRoomId={selectedRoomId}
            onSelectRoom={setSelectedRoomId}
            currentPage={currentPage}
            totalPages={totalPages}
            totalRooms={totalRooms}
            isPaging={isPaging}
            onPageChange={goToPage}
            activeSnapshot={activeSnapshot}
            isViewingOlderSnapshot={isViewingOlderSnapshot}
            snapshotCount={snapshotCount}
            onJumpToLatest={jumpToLatestSnapshot}
          />

          {/* COLUMN 3: BẢN ĐỒ VỊ TRÍ & PHÂN TÍCH AGENT (Col span 4) */}
          <section className="lg:col-span-4 flex flex-col gap-3.5 h-[620px] lg:h-full min-h-0 overflow-hidden">
            {/* TOP CARD: 3. Bản đồ vị trí (38% height on desktop để nhường không gian cho Insight) */}
            <div className="h-[220px] lg:h-[38%] shrink-0">
              <RoomMapPanel
                rooms={rooms}
                selectedRoom={selectedRoom}
                locationText={preferences?.location_text}
                landmarkLat={preferences?.lat}
                landmarkLng={preferences?.lng}
                anchors={preferences?.anchors}
                onSelectRoom={setSelectedRoomId}
              />
            </div>

            {/* BOTTOM CARD: 4. Phân tích & giải thích của Agent (fill remaining space) */}
            <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
              <AgentInsightPanel room={selectedRoom} />
            </div>
          </section>
        </div>
      </main>

      <GeminiKeyModal
        isOpen={geminiKey.isModalOpen}
        currentApiKey={geminiKey.apiKey}
        currentStorageMode={geminiKey.storageMode}
        activeModelName={geminiKey.activeModelName}
        apiKeyRequired={geminiKey.serverRequiresKey}
        notice={geminiKey.modalNotice}
        onClose={handleCloseKeyModal}
        onVerifyAndSave={geminiKey.verifyAndSaveKey}
        onSaveWithoutVerify={geminiKey.saveKeyWithoutVerify}
        onClearKey={geminiKey.clearKey}
        onActivated={handleKeyActivated}
      />
    </SiteLayout>
  );
}