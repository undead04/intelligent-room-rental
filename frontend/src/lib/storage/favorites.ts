import type { ListingCardData } from "../../types";
import type { RoomItem } from "../../types/dto/agent";

export const FAVORITES_STORAGE_KEY = "homigo_favorite_rooms_v1";
export const MAX_FAVORITE_ROOMS = 100;

export interface FavoriteRoom {
  id: string;
  title: string;
  price: string;
  location: string;
  image: string;
  area?: string;
  badge?: string;
  source?: string;
  savedAt: number;
}

export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem?(key: string): void;
}

function normalizePrice(price: string): string {
  return price.replace(/\s*\/\s*(tháng|thang|month)\s*$/i, "").trim();
}

function isValidFavoriteItem(value: unknown): value is FavoriteRoom {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Record<string, unknown>;
  return (
    typeof candidate.id === "string" &&
    candidate.id.trim().length > 0 &&
    typeof candidate.title === "string" &&
    candidate.title.trim().length > 0
  );
}

function normalizeFavoriteItem(raw: FavoriteRoom): FavoriteRoom {
  return {
    id: String(raw.id).trim(),
    title: String(raw.title).trim(),
    price: typeof raw.price === "string" ? normalizePrice(raw.price) : "",
    location: typeof raw.location === "string" ? raw.location.trim() : "",
    image: typeof raw.image === "string" ? raw.image : "",
    area: typeof raw.area === "string" && raw.area.trim() ? raw.area.trim() : undefined,
    badge: typeof raw.badge === "string" && raw.badge.trim() ? raw.badge.trim() : undefined,
    source: typeof raw.source === "string" && raw.source.trim() ? raw.source.trim() : undefined,
    savedAt: typeof raw.savedAt === "number" && Number.isFinite(raw.savedAt) ? raw.savedAt : 0,
  };
}

/**
 * Đọc danh sách phòng yêu thích an toàn từ storage.
 * Lọc bỏ phần tử không hợp lệ, khử trùng theo id (giữ bản savedAt mới nhất) và sắp xếp giảm dần theo thời gian lưu.
 */
export function readFavorites(storage?: StorageLike | null): FavoriteRoom[] {
  if (!storage) return [];
  try {
    const raw = storage.getItem(FAVORITES_STORAGE_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];

    const byId = new Map<string, FavoriteRoom>();
    for (const entry of parsed) {
      if (!isValidFavoriteItem(entry)) continue;
      const normalized = normalizeFavoriteItem(entry);
      const existing = byId.get(normalized.id);
      if (!existing || normalized.savedAt >= existing.savedAt) {
        byId.set(normalized.id, normalized);
      }
    }

    return Array.from(byId.values())
      .sort((a, b) => b.savedAt - a.savedAt)
      .slice(0, MAX_FAVORITE_ROOMS);
  } catch {
    return [];
  }
}

/**
 * Ghi danh sách phòng yêu thích an toàn xuống storage (chống QuotaExceededError / chế độ ẩn danh).
 */
export function writeFavorites(items: FavoriteRoom[], storage?: StorageLike | null): boolean {
  if (!storage) return false;
  try {
    const limited = items.slice(0, MAX_FAVORITE_ROOMS);
    storage.setItem(FAVORITES_STORAGE_KEY, JSON.stringify(limited));
    return true;
  } catch {
    return false;
  }
}

/**
 * Bật/tắt lưu một phòng vào danh sách yêu thích (thuần, không mutate mảng input).
 */
export function toggleFavoriteItem(
  items: FavoriteRoom[],
  room: Omit<FavoriteRoom, "savedAt">,
  now: number = Date.now(),
): { items: FavoriteRoom[]; saved: boolean } {
  const id = String(room.id).trim();
  if (!id) {
    return { items: [...items], saved: false };
  }

  const exists = items.some((entry) => entry.id === id);
  if (exists) {
    return {
      items: items.filter((entry) => entry.id !== id),
      saved: false,
    };
  }

  const nextItem = normalizeFavoriteItem({
    ...room,
    id,
    savedAt: now,
  });

  return {
    items: [nextItem, ...items].slice(0, MAX_FAVORITE_ROOMS),
    saved: true,
  };
}

/**
 * Xóa một phòng theo id (thuần, không mutate mảng input).
 */
export function removeFavoriteItem(items: FavoriteRoom[], roomId: string): FavoriteRoom[] {
  const id = String(roomId).trim();
  return items.filter((entry) => entry.id !== id);
}

/**
 * Xóa toàn bộ danh sách yêu thích.
 */
export function clearFavoriteItems(): FavoriteRoom[] {
  return [];
}

/**
 * Chuyển đổi dữ liệu từ ListingCardData sang payload FavoriteRoom.
 */
export function toFavoriteFromListingCard(item: ListingCardData): Omit<FavoriteRoom, "savedAt"> {
  return {
    id: String(item.id),
    title: item.title,
    price: normalizePrice(item.price),
    location: item.location,
    image: item.image,
    area: item.area,
    badge: item.badge,
    source: item.source,
  };
}

/**
 * Chuyển đổi dữ liệu từ RoomItem (trang Tìm với AI) sang payload FavoriteRoom.
 */
export function toFavoriteFromRoomItem(room: RoomItem): Omit<FavoriteRoom, "savedAt"> {
  const tags = Array.isArray(room.tags) ? room.tags : [];
  const areaTag = tags.find(
    (tag) => /^\d+(\.\d+)?\s*(m²|m2)$/i.test(tag.trim()) || tag.includes("m²") || tag.includes("m2"),
  );
  return {
    id: String(room.id),
    title: room.title,
    price: normalizePrice(room.price),
    location: room.address,
    image: room.image,
    area: areaTag?.trim(),
    badge: room.rankText,
  };
}

/**
 * Chuyển đổi dữ liệu từ trang chi tiết phòng sang payload FavoriteRoom.
 */
export function toFavoriteFromListingDetail(
  id: string,
  data: {
    title: string;
    location: string;
    price: string;
    area?: string;
    image: string;
    badge?: string;
    source?: string;
  },
): Omit<FavoriteRoom, "savedAt"> {
  return {
    id: String(id),
    title: data.title,
    price: normalizePrice(data.price),
    location: data.location,
    image: data.image,
    area: data.area,
    badge: data.badge,
    source: data.source,
  };
}
