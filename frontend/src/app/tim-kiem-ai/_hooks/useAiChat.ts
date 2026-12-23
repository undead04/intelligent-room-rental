"use client";

import { useEffect, useState } from "react";
import type { ChatMessage, RoomItem, UserPreferenceState } from "@/app/tim-kiem-ai/types";
import {
  DEFAULT_ROOM_ID,
  INITIAL_MESSAGES,
  USER_AVATAR,
  CANONICAL_AMENITIES_MAP,
  CANONICAL_ROOM_TYPES_MAP,
} from "@/app/tim-kiem-ai/_constants/aiWorkspace";
import { ApiError, agentApi } from "@/lib/api/client";
import { mergeTraceEvents } from "@/app/tim-kiem-ai/_components/traceUtils";
import {
  countSnapshots,
  createRoomSnapshot,
  findSnapshotByMessageId,
  getLatestSnapshotMessageId,
  sanitizeWorkspaceForStorage,
  shouldAttachSnapshot,
} from "@/app/tim-kiem-ai/_components/snapshotUtils";

const STORAGE_KEY = "homigo_ai_workspace_session_v3";
const LEGACY_SESSION_KEY = "homigo_ai_workspace_session_v2";
const PAGE_SIZE = 5;

export interface UseAiChatOptions {
  apiKey?: string;
  serverRequiresKey?: boolean;
  onRequireApiKey?: (pendingPrompt: string) => void;
}

const API_KEY_ERROR_CODES = new Set([
  "MISSING_API_KEY",
  "INVALID_API_KEY",
  "QUOTA_EXCEEDED",
]);

export function useAiChat(options: UseAiChatOptions = {}) {
  const { apiKey, serverRequiresKey = false, onRequireApiKey } = options;
  const [messages, setMessages] = useState<ChatMessage[]>(INITIAL_MESSAGES);
  const [inputValue, setInputValue] = useState("");
  const [isTyping, setIsTyping] = useState(false);
  const [isPaging, setIsPaging] = useState(false);
  const [rooms, setRooms] = useState<RoomItem[]>([]);
  const [currentPage, setCurrentPage] = useState(1);
  const [totalPages, setTotalPages] = useState(0);
  const [totalRooms, setTotalRooms] = useState(0);
  const [preferences, setPreferences] = useState<UserPreferenceState | null>(null);
  const [selectedRoomId, setSelectedRoomIdState] = useState<string>(DEFAULT_ROOM_ID);
  const [activeSnapshotMessageId, setActiveSnapshotMessageId] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const [apiKeyError, setApiKeyError] = useState<string | null>(null);
  const [isHydrated, setIsHydrated] = useState(false);

  // Khôi phục trạng thái từ localStorage khi mount (F5 hoặc mở lại tab vẫn giữ lịch sử chat & thẻ đính kèm)
  useEffect(() => {
    try {
      const saved =
        localStorage.getItem(STORAGE_KEY) || sessionStorage.getItem(LEGACY_SESSION_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        const restoredMessages: ChatMessage[] =
          Array.isArray(parsed.messages) && parsed.messages.length > 0
            ? parsed.messages.map((m: ChatMessage) => ({
                ...m,
                isStreaming: undefined,
                statusText: undefined,
              }))
            : INITIAL_MESSAGES;
        const restoredActiveId: string | null =
          typeof parsed.activeSnapshotMessageId === "string" &&
          findSnapshotByMessageId(restoredMessages, parsed.activeSnapshotMessageId)
            ? parsed.activeSnapshotMessageId
            : getLatestSnapshotMessageId(restoredMessages);

        queueMicrotask(() => {
          setMessages(restoredMessages);
          if (parsed.rooms && parsed.rooms.length > 0) setRooms(parsed.rooms);
          if (typeof parsed.currentPage === "number" && parsed.currentPage > 0) setCurrentPage(parsed.currentPage);
          if (typeof parsed.totalPages === "number" && parsed.totalPages >= 0) setTotalPages(parsed.totalPages);
          if (typeof parsed.totalRooms === "number" && parsed.totalRooms >= 0) setTotalRooms(parsed.totalRooms);
          if (parsed.preferences) setPreferences(parsed.preferences);
          if (parsed.selectedRoomId) setSelectedRoomIdState(parsed.selectedRoomId);
          if (parsed.sessionId) setSessionId(parsed.sessionId);
          if (restoredActiveId) setActiveSnapshotMessageId(restoredActiveId);
        });
      }
    } catch (e) {
      console.warn("Could not restore AI chat session", e);
    } finally {
      setIsHydrated(true);
    }
  }, []);

  // Tự động lưu trạng thái vào localStorage mỗi khi có tin nhắn, kết quả phòng hoặc snapshot thay đổi
  useEffect(() => {
    if (!isHydrated) return;

    if (messages.length > INITIAL_MESSAGES.length || rooms.length > 0) {
      const rawPayload = {
        messages,
        rooms,
        currentPage,
        totalPages,
        totalRooms,
        preferences,
        selectedRoomId,
        sessionId,
        activeSnapshotMessageId,
      };
      try {
        const sanitized = sanitizeWorkspaceForStorage(rawPayload);
        localStorage.setItem(STORAGE_KEY, JSON.stringify(sanitized));
      } catch (e) {
        try {
          const compact = sanitizeWorkspaceForStorage(rawPayload, { stripOldTraces: true });
          localStorage.setItem(STORAGE_KEY, JSON.stringify(compact));
        } catch (retryErr) {
          console.warn("Could not persist AI chat session", retryErr ?? e);
        }
      }
    }
  }, [
    messages,
    rooms,
    currentPage,
    totalPages,
    totalRooms,
    preferences,
    selectedRoomId,
    sessionId,
    activeSnapshotMessageId,
    isHydrated,
  ]);

  const latestSnapshotMessageId = getLatestSnapshotMessageId(messages);
  const activeSnapshot = findSnapshotByMessageId(messages, activeSnapshotMessageId);
  const snapshotCount = countSnapshots(messages);
  const isViewingOlderSnapshot = Boolean(
    activeSnapshotMessageId &&
      latestSnapshotMessageId &&
      activeSnapshotMessageId !== latestSnapshotMessageId,
  );

  // Chọn phòng đang focus và lưu lại lựa chọn vào snapshot hiện hành
  const setSelectedRoomId = (roomId: string) => {
    setSelectedRoomIdState(roomId);
    if (activeSnapshotMessageId) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === activeSnapshotMessageId && m.roomSnapshot
            ? {
                ...m,
                roomSnapshot: {
                  ...m.roomSnapshot,
                  selectedRoomId: roomId,
                },
              }
            : m,
        ),
      );
    }
  };

  // Chuyển sang xem lại dữ liệu đính kèm của một lượt trả lời AI trước đó
  const selectSnapshot = (messageId: string) => {
    const snapshot = findSnapshotByMessageId(messages, messageId);
    if (!snapshot) return;
    setActiveSnapshotMessageId(messageId);
    setRooms(snapshot.rooms);
    setCurrentPage(snapshot.currentPage);
    setTotalPages(snapshot.totalPages);
    setTotalRooms(snapshot.totalRooms);
    setPreferences(snapshot.preferences ?? null);
    setSelectedRoomIdState(
      snapshot.selectedRoomId && snapshot.rooms.some((r) => r.id === snapshot.selectedRoomId)
        ? snapshot.selectedRoomId
        : snapshot.rooms[0]?.id || DEFAULT_ROOM_ID,
    );
  };

  // Quay nhanh về kết quả đính kèm mới nhất
  const jumpToLatestSnapshot = () => {
    if (latestSnapshotMessageId) {
      selectSnapshot(latestSnapshotMessageId);
    }
  };

  // Xoá lịch sử phiên làm việc hiện tại để bắt đầu hội thoại mới
  const resetConversation = () => {
    if (sessionId) {
      agentApi.clearSession(sessionId);
    }
    try {
      localStorage.removeItem(STORAGE_KEY);
      sessionStorage.removeItem(LEGACY_SESSION_KEY);
    } catch {}
    setMessages(INITIAL_MESSAGES);
    setRooms([]);
    setCurrentPage(1);
    setTotalPages(0);
    setTotalRooms(0);
    setIsPaging(false);
    setPreferences(null);
    setSelectedRoomIdState(DEFAULT_ROOM_ID);
    setActiveSnapshotMessageId(null);
    setSessionId(null);
    setApiKeyError(null);
    setConnectionError(null);
  };

  // Chuyển trang danh sách phòng theo session đã pre-fetch (tối đa 10 trang)
  const goToPage = async (targetPage: number) => {
    if (!sessionId || isPaging || isTyping || isViewingOlderSnapshot) return;
    if (totalPages > 0 && (targetPage < 1 || targetPage > totalPages)) return;
    if (targetPage === currentPage) return;

    setIsPaging(true);
    setConnectionError(null);
    try {
      const pageData = await agentApi.getSessionRooms(sessionId, targetPage, PAGE_SIZE);
      const nextRooms = pageData.rooms || [];
      const nextSelectedId = nextRooms.length > 0 ? nextRooms[0].id : DEFAULT_ROOM_ID;
      setRooms(nextRooms);
      setCurrentPage(pageData.page);
      setTotalPages(pageData.total_pages);
      setTotalRooms(pageData.total_rooms);
      if (nextRooms.length > 0) {
        setSelectedRoomIdState(nextSelectedId);
      }

      // Đồng bộ trang hiện tại vào snapshot mới nhất để F5 vẫn giữ đúng trang đang xem
      if (latestSnapshotMessageId) {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === latestSnapshotMessageId && m.roomSnapshot
              ? {
                  ...m,
                  roomSnapshot: {
                    ...m.roomSnapshot,
                    rooms: nextRooms.map((r) => ({ ...r, tags: [...(r.tags || [])] })),
                    currentPage: pageData.page,
                    totalPages: pageData.total_pages,
                    totalRooms: pageData.total_rooms,
                    selectedRoomId: nextSelectedId || m.roomSnapshot.selectedRoomId,
                  },
                }
              : m,
          ),
        );
      }
    } catch (e) {
      console.warn("Could not switch room page", e);
      setConnectionError("Không thể tải trang phòng yêu cầu. Vui lòng thử lại.");
    } finally {
      setIsPaging(false);
    }
  };

  const sendMessage = async (
    event?: React.FormEvent,
    customText?: string,
    overrideApiKey?: string,
  ) => {
    event?.preventDefault();
    const textToSend = (customText || inputValue).trim();
    if (!textToSend || isTyping) return;

    const effectiveApiKey = (overrideApiKey ?? apiKey ?? "").trim();
    if (serverRequiresKey && !effectiveApiKey) {
      if (onRequireApiKey) {
        onRequireApiKey(textToSend);
        return;
      }
      setApiKeyError("Vui lòng gắn Gemini API Key của bạn để bắt đầu trò chuyện với AI Agent.");
      return;
    }

    if (!customText) {
      setInputValue("");
    }

    const now = Date.now();
    const userMessage: ChatMessage = {
      id: `msg-${now}`,
      sender: "user",
      text: textToSend,
      avatar: USER_AVATAR,
    };

    const aiMsgId = `msg-${now + 1}`;
    const placeholderAiMessage: ChatMessage = {
      id: aiMsgId,
      sender: "ai",
      text: "",
      traceEvents: [],
      isStreaming: true,
      statusText: "Đang suy nghĩ...",
    };

    const history = messages
      .filter((m) => m.id !== "msg-welcome")
      .map((m) => ({
        role: m.sender === "user" ? "user" : "assistant",
        content: m.text,
      }));

    setMessages((prev) => [...prev, userMessage, placeholderAiMessage]);
    setIsTyping(true);
    setConnectionError(null);
    setApiKeyError(null);

    try {
      const res = await agentApi.chatStream(
        {
          message: textToSend,
          conversation_history: history,
          session_id: sessionId || undefined,
        },
        {
          onTrace: (traceEv) => {
            let nextStatus = "Đang xử lý...";
            if (traceEv.type === "node_step") {
              nextStatus = `${traceEv.label || traceEv.node || "Đang xử lý"}...`;
            } else if (traceEv.type === "model_request") {
              nextStatus = `Đang suy nghĩ (LLM #${traceEv.model_call_index || 1})...`;
            } else if (traceEv.type === "model_response") {
              if (traceEv.requested_tools && traceEv.requested_tools.length > 0) {
                nextStatus = `Chuẩn bị gọi tool: ${traceEv.requested_tools.join(", ")}...`;
              } else if (traceEv.node === "understand_node") {
                nextStatus = "Đã phân tích xong yêu cầu...";
              } else {
                nextStatus = "Đang viết câu trả lời...";
              }
            } else if (traceEv.type === "tool_started") {
              nextStatus = `Đang chạy tool ${traceEv.tool_name || traceEv.tool}...`;
            } else if (traceEv.type === "tool_finished") {
              nextStatus = `Hoàn tất ${traceEv.tool_name || traceEv.tool} (${traceEv.elapsed_ms ?? traceEv.duration_ms ?? 0} ms)...`;
            } else if (traceEv.type === "adaptive_radius_expansion") {
              nextStatus = `Mở rộng bán kính tìm kiếm lên ${traceEv.to_radius ?? "?"} km...`;
            } else if (traceEv.type === "verifier_decision") {
              nextStatus = traceEv.passed
                ? "Đã kiểm chứng DoD đạt chuẩn..."
                : "Phát hiện sai lệch, đang xử lý kiểm chứng...";
            } else if (traceEv.type === "model_error") {
              nextStatus = "Gặp lỗi khi gọi mô hình AI...";
            }

            setMessages((prev) =>
              prev.map((m) =>
                m.id === aiMsgId
                  ? {
                      ...m,
                      traceEvents: [...(m.traceEvents || []), traceEv],
                      statusText: nextStatus,
                    }
                  : m
              )
            );
          },
          onTextDelta: (delta) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === aiMsgId
                  ? {
                      ...m,
                      text: (m.text || "") + delta,
                      statusText: "Đang viết câu trả lời...",
                    }
                  : m
              )
            );
          },
        },
        effectiveApiKey ? { apiKey: effectiveApiKey } : undefined,
      );

      if (res.session_id) {
        setSessionId(res.session_id);
      }

      let nextSnapshotToAttach: ReturnType<typeof createRoomSnapshot> | undefined;

      if (res.rooms && res.rooms.length > 0) {
        const nextPage = res.page && res.page > 0 ? res.page : 1;
        const nextTotalPages = res.total_pages ?? 1;
        const nextTotalRooms = res.total_rooms ?? res.rooms.length;
        const pageChanged = nextPage !== currentPage || res.searched === true;
        setRooms(res.rooms);
        setCurrentPage(nextPage);
        setTotalPages(nextTotalPages);
        setTotalRooms(nextTotalRooms);

        // Tự động focus đúng phòng nếu câu hỏi người dùng chỉ định rõ Top N / phòng số N
        const rankMatch = textToSend.toLowerCase().match(/(?:top|phòng(?:\s*số)?)\s*(\d+)/);
        const requestedRank = rankMatch ? Number(rankMatch[1]) : null;
        const matchedByRank = requestedRank
          ? res.rooms.find((r) => r.rank === requestedRank)
          : undefined;
        let resolvedSelectedId = res.rooms[0].id;
        if (matchedByRank) {
          resolvedSelectedId = matchedByRank.id;
        } else if (!pageChanged && res.rooms.some((r) => r.id === selectedRoomId)) {
          resolvedSelectedId = selectedRoomId;
        }
        setSelectedRoomIdState(resolvedSelectedId);

        const latestSnap = findSnapshotByMessageId(messages, latestSnapshotMessageId);
        if (
          shouldAttachSnapshot({
            incomingRooms: res.rooms,
            incomingPage: nextPage,
            searched: res.searched,
            latestSnapshot: latestSnap,
          })
        ) {
          nextSnapshotToAttach = createRoomSnapshot({
            messageId: aiMsgId,
            turnNumber: snapshotCount + 1,
            rooms: res.rooms,
            currentPage: nextPage,
            totalPages: nextTotalPages,
            totalRooms: nextTotalRooms,
            preferences: res.current_preferences ?? preferences,
            userPrompt: textToSend,
            selectedRoomId: resolvedSelectedId,
          });
          setActiveSnapshotMessageId(aiMsgId);
        } else if (latestSnapshotMessageId) {
          // Follow-up trả về cùng bộ phòng: đồng bộ con trỏ về snapshot mới nhất nếu người dùng đang xem snapshot cũ
          setActiveSnapshotMessageId(latestSnapshotMessageId);
        }
      } else if (
        res.grounding_report?.blocked_by_guardrail ||
        /^(?:tìm mới|tim moi|reset|bỏ hết|bo het|xóa hết|xoa het)/i.test(textToSend) ||
        (res.searched === true && res.rooms && res.rooms.length === 0)
      ) {
        // Chỉ làm trống danh sách phòng hiện hành khi tìm kiếm thực sự ra 0 kết quả, bị chặn, hoặc người dùng yêu cầu reset
        // (các roomSnapshot cũ trong lịch sử tin nhắn vẫn được giữ nguyên để xem lại)
        setRooms([]);
        setCurrentPage(1);
        setTotalPages(0);
        setTotalRooms(0);
        setSelectedRoomIdState(DEFAULT_ROOM_ID);
        setActiveSnapshotMessageId(null);
      }
      // Khi là lượt hỏi Kỹ năng chuyên sâu (Advisory), Hỏi làm rõ, hoặc Followup (searched !== true): giữ nguyên danh sách phòng và bản đồ hiện có

      if (res.current_preferences) {
        setPreferences(res.current_preferences);
      }

      // Trích xuất tiêu chí hiển thị trực quan chuẩn hoá tiếng Việt
      const mandatory: string[] = [];
      const priority: string[] = [];

      if (res.current_preferences) {
        const pref = res.current_preferences;
        if (pref.allowed_room_types && pref.allowed_room_types.length > 0) {
          const labels = pref.allowed_room_types
            .map((rt) => CANONICAL_ROOM_TYPES_MAP[rt] || rt)
            .join(", ");
          mandatory.push(`Loại: ${labels}`);
        }
        if (pref.min_price && pref.max_price) {
          const minTr = (pref.min_price / 1_000_000).toFixed(1).replace(".0", "");
          const maxTr = (pref.max_price / 1_000_000).toFixed(1).replace(".0", "");
          mandatory.push(`Giá: ${minTr} - ${maxTr} triệu`);
        } else if (pref.max_price) {
          const maxTr = (pref.max_price / 1_000_000).toFixed(1).replace(".0", "");
          mandatory.push(`Giá ≤ ${maxTr} triệu`);
        } else if (pref.min_price) {
          const minTr = (pref.min_price / 1_000_000).toFixed(1).replace(".0", "");
          mandatory.push(`Giá ≥ ${minTr} triệu`);
        }
        if (pref.location_text) {
          const cleanLoc = pref.location_text
            .replace(/\s*\((?:ví dụ|vd|vd:)[^)]*\)/gi, "")
            .replace(/^(?:khu vực\s+)?(?:lân cận|quanh)\s+/gi, "")
            .trim();
          if (cleanLoc) {
            mandatory.push(`Khu vực: ${cleanLoc}`);
          }
        }
        if (pref.min_area || pref.max_area) {
          const areaDesc =
            pref.min_area && pref.max_area
              ? `${pref.min_area} - ${pref.max_area} m²`
              : pref.min_area
              ? `≥ ${pref.min_area} m²`
              : `≤ ${pref.max_area} m²`;
          mandatory.push(`Diện tích: ${areaDesc}`);
        }
        if (pref.amenities && pref.amenities.length > 0) {
          pref.amenities.forEach((a) => {
            const meta = CANONICAL_AMENITIES_MAP[a.toLowerCase()];
            mandatory.push(meta ? meta.label : a);
          });
        }
        if (pref.preferred_amenities && pref.preferred_amenities.length > 0) {
          pref.preferred_amenities.forEach((a) => {
            const meta = CANONICAL_AMENITIES_MAP[a.toLowerCase()];
            priority.push(meta ? meta.label : a);
          });
        }
        if (pref.special_requirements && pref.special_requirements.length > 0) {
          pref.special_requirements.forEach((req) => {
            const cleaned = req.replace(/^(?:ưu tiên|uu tien)[:\s-]*/i, "").trim();
            if (cleaned) {
              priority.push(cleaned.charAt(0).toUpperCase() + cleaned.slice(1));
            }
          });
        }
      }

      setMessages((prev) =>
        prev.map((m) =>
          m.id === aiMsgId
            ? {
                ...m,
                text: res.text_reply || m.text,
                isStreaming: false,
                statusText: undefined,
                traceEvents: mergeTraceEvents(m.traceEvents || [], res.trace_events),
                mandatoryCriteria: mandatory.length > 0 ? mandatory : undefined,
                priorityCriteria: priority.length > 0 ? priority : undefined,
                summaryCount: res.rooms && res.rooms.length > 0 ? res.rooms.length : undefined,
                followUpQuestions:
                  res.follow_up_questions && res.follow_up_questions.length > 0
                    ? res.follow_up_questions
                    : undefined,
                groundingReport: res.grounding_report || undefined,
                roomSnapshot: nextSnapshotToAttach,
              }
            : m
        )
      );
    } catch (err: unknown) {
      const errorMsg = err instanceof Error ? err.message : "Lỗi kết nối tới AI Agent";
      const apiErr = err instanceof ApiError ? err : null;
      const errCode = apiErr?.code;
      const isMissingKey = errCode === "MISSING_API_KEY";
      const isInvalidKey =
        errCode === "INVALID_API_KEY" ||
        (apiErr && (apiErr.status === 401 || apiErr.status === 403));
      const isQuotaError =
        errCode === "QUOTA_EXCEEDED" ||
        apiErr?.status === 429 ||
        /429|quota|resource_exhausted|rate limit|hạn mức|exceeded/i.test(errorMsg);
      const isApiKeyIssue = Boolean(
        (errCode && API_KEY_ERROR_CODES.has(errCode)) || isMissingKey || isInvalidKey || isQuotaError,
      );

      let displayText: string;
      if (isMissingKey) {
        setApiKeyError(errorMsg);
        setConnectionError(null);
        displayText =
          "🔑 **Bạn chưa gắn Gemini API Key**\n\nHomigo không sử dụng API Key chung trên máy chủ. Hãy gắn Gemini API Key miễn phí của bạn (chỉ lưu trên trình duyệt, không lưu trên server) để bắt đầu trò chuyện.";
      } else if (isInvalidKey) {
        setApiKeyError(errorMsg);
        setConnectionError(null);
        displayText =
          "🔑 **Gemini API Key không hợp lệ hoặc đã bị thu hồi**\n\nVui lòng kiểm tra lại key hoặc tạo một API Key mới trên [Google AI Studio](https://aistudio.google.com/apikey).";
      } else if (isQuotaError) {
        setApiKeyError(errorMsg);
        setConnectionError(null);
        displayText =
          `⚠️ **Gemini API Key tạm thời hết hạn mức (Quota Exceeded / 429)**\n\n${errorMsg}\n\nBạn có thể đợi một lát rồi thử lại hoặc đổi sang một Gemini API Key khác.`;
      } else {
        setConnectionError(errorMsg);
        setApiKeyError(null);
        displayText =
          `⚠️ Không thể kết nối tới máy chủ AI Agent: ${errorMsg}.\n\nNếu đang phát triển cục bộ, bạn hãy kiểm tra microservice AI bằng lệnh:\n\`python ai-agent/main.py\``;
      }

      setMessages((prev) =>
        prev.map((m) =>
          m.id === aiMsgId
            ? {
                ...m,
                isStreaming: false,
                statusText: undefined,
                text: displayText,
                requiresApiKeyAction: isApiKeyIssue,
                followUpQuestions: isApiKeyIssue ? undefined : ["Thử gửi lại yêu cầu"],
              }
            : m
        )
      );
    } finally {
      setIsTyping(false);
    }
  };

  return {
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
    sessionId,
    connectionError,
    apiKeyError,
    clearApiKeyError: () => setApiKeyError(null),
    resetConversation,
    hasActiveSession: messages.length > INITIAL_MESSAGES.length || rooms.length > 0,
  };
}