import type {
  ChatMessage,
  RoomItem,
  RoomResultSnapshot,
  UserPreferenceState,
} from "../types";

export const DEFAULT_MAX_STORAGE_BYTES = 2_500_000;

export interface WorkspaceStoragePayload {
  messages: ChatMessage[];
  rooms: RoomItem[];
  currentPage: number;
  totalPages: number;
  totalRooms: number;
  preferences: UserPreferenceState | null;
  selectedRoomId: string;
  sessionId: string | null;
  activeSnapshotMessageId?: string | null;
}

const ROOM_TYPE_LABELS: Record<string, string> = {
  ROOM: "Phòng trọ",
  STUDIO: "Studio",
  APARTMENT: "Căn hộ",
  SLEEPBOX: "KTX / Sleepbox",
  WHOLE_HOUSE: "Nhà nguyên căn",
};

const AMENITY_LABELS: Record<string, string> = {
  private_wc: "WC riêng",
  aircon: "Máy lạnh",
  mezzanine: "Gác lửng",
  kitchen: "Kệ bếp",
  fridge: "Tủ lạnh",
  washing_machine: "Máy giặt",
  window_balcony: "Ban công",
  furniture: "Nội thất",
  parking: "Để xe",
  elevator: "Thang máy",
  free_hours: "Giờ tự do",
  no_shared_landlord: "Không chung chủ",
  pet_allowed: "Nuôi pet",
  fingerprint_lock: "Vân tay",
  camera: "Camera",
  guard: "Bảo vệ",
  safe_area: "An ninh",
};

function formatPriceMillion(vnd: number): string {
  return (vnd / 1_000_000).toFixed(1).replace(/\.0$/, "");
}

function cleanLocationLabel(raw?: string): string {
  if (!raw) return "";
  return raw
    .replace(/\s*\((?:ví dụ|vd|vd:)[^)]*\)/gi, "")
    .replace(/^(?:khu vực\s+)?(?:lân cận|quanh)\s+/gi, "")
    .trim();
}

function truncateText(text: string, maxLen = 46): string {
  const cleaned = text.replace(/\s+/g, " ").trim();
  if (cleaned.length <= maxLen) return cleaned;
  return `${cleaned.slice(0, maxLen - 1).trimEnd()}…`;
}

/**
 * Tạo tiêu đề và phụ đề ngắn gọn, dễ phân biệt cho thẻ kết quả đính kèm (Artifact).
 */
export function buildSnapshotMeta(
  preferences: UserPreferenceState | null | undefined,
  userPrompt: string | undefined,
  turnNumber: number,
  rooms: RoomItem[],
): { title: string; subtitle?: string } {
  const titleParts: string[] = [];

  if (preferences) {
    const loc = cleanLocationLabel(preferences.location_text);
    if (loc) titleParts.push(loc);

    if (preferences.min_price && preferences.max_price) {
      titleParts.push(
        `${formatPriceMillion(preferences.min_price)}-${formatPriceMillion(preferences.max_price)}tr`,
      );
    } else if (preferences.max_price) {
      titleParts.push(`≤ ${formatPriceMillion(preferences.max_price)}tr`);
    } else if (preferences.min_price) {
      titleParts.push(`≥ ${formatPriceMillion(preferences.min_price)}tr`);
    }
  }

  let title = titleParts.join(" · ");
  if (!title) {
    title =
      userPrompt && userPrompt.trim().length > 0
        ? truncateText(userPrompt)
        : `Kết quả tìm kiếm #${turnNumber}`;
  }

  const subtitleParts: string[] = [];
  if (preferences?.allowed_room_types && preferences.allowed_room_types.length > 0) {
    const typeLabel = preferences.allowed_room_types
      .slice(0, 2)
      .map((rt) => ROOM_TYPE_LABELS[rt] || rt)
      .join(", ");
    if (typeLabel) subtitleParts.push(typeLabel);
  }
  if (preferences?.amenities && preferences.amenities.length > 0) {
    const amenityText = preferences.amenities
      .slice(0, 2)
      .map((a) => AMENITY_LABELS[a.toLowerCase()] || a)
      .join(", ");
    if (amenityText) subtitleParts.push(amenityText);
  }

  let subtitle = subtitleParts.join(" · ");
  if (!subtitle && rooms[0]?.title) {
    subtitle = `Top 1: ${truncateText(rooms[0].title, 42)}`;
  }

  return {
    title,
    subtitle: subtitle || undefined,
  };
}

/**
 * Xác định có nên gắn thẻ snapshot mới cho lượt trả lời AI hay không.
 * Tránh spam thẻ trùng lặp ở các câu hỏi follow-up trả về y nguyên danh sách phòng cũ.
 */
export function shouldAttachSnapshot(params: {
  incomingRooms: RoomItem[];
  incomingPage: number;
  searched?: boolean;
  latestSnapshot: RoomResultSnapshot | null;
}): boolean {
  const { incomingRooms, incomingPage, searched, latestSnapshot } = params;
  if (!incomingRooms || incomingRooms.length === 0) return false;
  if (!latestSnapshot) return true;
  if (searched === true) return true;
  if (incomingPage !== latestSnapshot.currentPage) return true;

  if (incomingRooms.length !== latestSnapshot.rooms.length) return true;
  return incomingRooms.some((room, idx) => room.id !== latestSnapshot.rooms[idx]?.id);
}

/**
 * Đếm tổng số snapshot đã đính kèm trong cuộc hội thoại.
 */
export function countSnapshots(messages: ChatMessage[]): number {
  return messages.reduce((acc, msg) => (msg.roomSnapshot ? acc + 1 : acc), 0);
}

/**
 * Tạo đối tượng RoomResultSnapshot đầy đủ dữ liệu (clone mảng/object để tránh tham chiếu chung).
 */
export function createRoomSnapshot(params: {
  messageId: string;
  turnNumber: number;
  rooms: RoomItem[];
  currentPage: number;
  totalPages: number;
  totalRooms: number;
  preferences?: UserPreferenceState | null;
  userPrompt?: string;
  selectedRoomId?: string;
  createdAt?: number;
}): RoomResultSnapshot {
  const clonedRooms = params.rooms.map((room) => ({ ...room, tags: [...(room.tags || [])] }));
  const { title, subtitle } = buildSnapshotMeta(
    params.preferences,
    params.userPrompt,
    params.turnNumber,
    clonedRooms,
  );
  const effectiveSelectedId =
    params.selectedRoomId && clonedRooms.some((r) => r.id === params.selectedRoomId)
      ? params.selectedRoomId
      : clonedRooms[0]?.id;

  return {
    id: `snap-${params.messageId}`,
    turnNumber: params.turnNumber,
    title,
    subtitle,
    createdAt: params.createdAt ?? Date.now(),
    rooms: clonedRooms,
    currentPage: params.currentPage > 0 ? params.currentPage : 1,
    totalPages: params.totalPages >= 0 ? params.totalPages : clonedRooms.length > 0 ? 1 : 0,
    totalRooms: params.totalRooms >= 0 ? params.totalRooms : clonedRooms.length,
    preferences: params.preferences ? { ...params.preferences } : null,
    selectedRoomId: effectiveSelectedId,
  };
}

/**
 * Lấy ID tin nhắn chứa snapshot mới nhất.
 */
export function getLatestSnapshotMessageId(messages: ChatMessage[]): string | null {
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    if (messages[i]?.roomSnapshot) {
      return messages[i].id;
    }
  }
  return null;
}

/**
 * Tìm snapshot theo messageId.
 */
export function findSnapshotByMessageId(
  messages: ChatMessage[],
  messageId: string | null | undefined,
): RoomResultSnapshot | null {
  if (!messageId) return null;
  const found = messages.find((msg) => msg.id === messageId);
  return found?.roomSnapshot ?? null;
}

/**
 * Làm sạch payload trước khi lưu localStorage:
 * - Gỡ bỏ trạng thái isStreaming/statusText dang dở
 * - Nếu vượt maxBytes hoặc stripOldTraces=true thì lược bớt traceEvents của các tin nhắn cũ,
 *   nhưng luôn bảo toàn đầy đủ nội dung chat và roomSnapshot.
 */
export function sanitizeWorkspaceForStorage(
  payload: WorkspaceStoragePayload,
  options?: { stripOldTraces?: boolean; maxBytes?: number },
): WorkspaceStoragePayload {
  const maxBytes = options?.maxBytes ?? DEFAULT_MAX_STORAGE_BYTES;

  const cleanMessages = (stripOldTraces: boolean): ChatMessage[] => {
    const lastIndex = payload.messages.length - 1;
    return payload.messages.map((msg, idx) => {
      const next: ChatMessage = {
        ...msg,
        isStreaming: undefined,
        statusText: undefined,
      };
      if (stripOldTraces && idx < lastIndex && next.traceEvents && next.traceEvents.length > 0) {
        next.traceEvents = [];
      }
      return next;
    });
  };

  let sanitized: WorkspaceStoragePayload = {
    ...payload,
    messages: cleanMessages(Boolean(options?.stripOldTraces)),
  };

  if (!options?.stripOldTraces) {
    try {
      if (JSON.stringify(sanitized).length > maxBytes) {
        sanitized = {
          ...sanitized,
          messages: cleanMessages(true),
        };
      }
    } catch {
      sanitized = {
        ...sanitized,
        messages: cleanMessages(true),
      };
    }
  }

  return sanitized;
}
