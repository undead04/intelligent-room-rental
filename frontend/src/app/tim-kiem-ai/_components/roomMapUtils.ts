/**
 * Utility functions for RoomMapPanel calculations:
 * - Parsing distance strings from Vietnamese text / API responses into meters
 * - Formatting distances for pins and labels
 * - Extracting human-readable street, ward, and district names from raw addresses
 * - Resolving route origin (multi-anchor / custom / landmark) and Google Maps directions URLs
 */

export type MapTravelMode = "driving" | "walking";

export interface MapAnchorPoint {
  name: string;
  lat: number;
  lng: number;
}

export interface RouteOriginInfo {
  /** Chuỗi đưa vào saddr / origin của Google Maps (ưu tiên tọa độ lat,lng hoặc tên địa điểm) */
  query: string;
  /** Nhãn ngắn hiển thị trên UI (vd: "Ga Thủ Đức", "ĐH CNTT (UIT)") */
  label: string;
  lat?: number;
  lng?: number;
  isNearestAnchor: boolean;
  isCustom: boolean;
}

export function parseDistanceMeters(distanceStr?: string, fallbackMeters = 1000): number {
  if (!distanceStr) return fallbackMeters;
  // Loại bỏ ký hiệu diện tích để không parse nhầm "25 m²" / "25m2" thành khoảng cách "25m"
  const str = distanceStr
    .toLowerCase()
    .replace(/\d+(?:[.,]\d+)?\s*m(?:²|2)(?![0-9a-z])/g, "")
    .trim();
  if (!str) return fallbackMeters;

  // Pattern 1: e.g. "2.8 km", "2,8km", "~ 1.5 km", "1.5km"
  const kmMatch = str.match(/([\d]+(?:[.,]\d+)?)\s*km\b/);
  if (kmMatch) {
    const val = parseFloat(kmMatch[1].replace(",", "."));
    if (!isNaN(val)) return Math.round(val * 1000);
  }

  // Pattern 2: e.g. "350m", "350 m", "~ 800m" (không khớp m² hoặc m2 hoặc phút)
  const mMatch = str.match(/([\d]+(?:[.,]\d+)?)\s*m(?![²2a-z])/);
  if (mMatch) {
    const val = parseFloat(mMatch[1].replace(",", "."));
    if (!isNaN(val)) return Math.round(val);
  }

  // Pattern 3: Leading number without unit (e.g. "2.5" or "500")
  const numMatch = str.match(/^~?\s*([\d]+(?:[.,]\d+)?)/);
  if (numMatch) {
    const val = parseFloat(numMatch[1].replace(",", "."));
    if (!isNaN(val)) {
      return val < 25 ? Math.round(val * 1000) : Math.round(val);
    }
  }

  return fallbackMeters;
}

export function formatPinDistance(distanceStr?: string, meters?: number): string {
  if (distanceStr) {
    // Bỏ phần ghi chú trong ngoặc (vd: "(~6 phút)") để badge SVG gọn gàng
    const withoutNotes = distanceStr.replace(/\([^)]*\)/g, "").trim();
    const clean = withoutNotes.replace(/^~\s*/, "").trim();
    if (/\d/.test(clean)) {
      return clean.replace(/\s+/g, "");
    }
  }
  if (meters && meters > 0) {
    return meters < 1000 ? `${meters}m` : `${(meters / 1000).toFixed(1).replace(".0", "")}km`;
  }
  return "";
}

export function extractDistrictOrArea(address?: string): string {
  if (!address) return "TP.HCM";
  const parts = address.split(",").map((s) => s.trim());
  for (let i = parts.length - 1; i >= 0; i--) {
    const part = parts[i];
    if (/(quận|huyện|thành phố|tp\.|thủ đức|bình thạnh|gò vấp|tân bình|phú nhuận|tân phú|bình tân)/i.test(part)) {
      return part.replace(/^(TP\.|Thành phố|Quận|Huyện)\s*/i, "");
    }
  }
  return parts[parts.length - 1] || "TP.HCM";
}

export function extractStreetOrWard(address?: string): string {
  if (!address) return "";
  const parts = address
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  if (parts.length === 0) return "";
  // Trả về tên đường hoặc tên phường ngắn gọn
  const first = parts[0].replace(/^(Số\s+\S+\s+)/i, "").trim();
  if (first.length >= 3 && first.length <= 28) return first;
  if (parts[1]) return parts[1].trim();
  return first.slice(0, 26);
}

function normalizeAnchorName(name?: string): string {
  return (name || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .toLowerCase()
    .trim();
}

export function findAnchorByName(
  anchors: MapAnchorPoint[] | undefined,
  name?: string
): MapAnchorPoint | null {
  if (!anchors || anchors.length === 0 || !name?.trim()) return null;
  const target = normalizeAnchorName(name);
  if (!target) return null;

  const exact = anchors.find((a) => normalizeAnchorName(a.name) === target);
  if (exact) return exact;

  const partial = anchors.find((a) => {
    const norm = normalizeAnchorName(a.name);
    return norm && (norm.includes(target) || target.includes(norm));
  });
  return partial || null;
}

export function haversineKm(lat1: number, lng1: number, lat2: number, lng2: number): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const R = 6371;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) * Math.sin(dLng / 2);
  return 2 * R * Math.asin(Math.sqrt(a));
}

export function resolveOriginForRoom(params: {
  customOrigin?: string;
  nearestAnchorName?: string;
  anchors?: MapAnchorPoint[];
  roomLat?: number;
  roomLng?: number;
  landmarkLat?: number;
  landmarkLng?: number;
  locationText?: string;
  landmarkLabel?: string;
}): RouteOriginInfo | null {
  const custom = params.customOrigin?.trim();
  if (custom) {
    return {
      query: custom,
      label: custom,
      isNearestAnchor: false,
      isCustom: true,
    };
  }

  // Ưu tiên 1: nearest_anchor khớp với danh sách anchors (vd: ga Metro gần nhất của phòng)
  const matchedAnchor = findAnchorByName(params.anchors, params.nearestAnchorName);
  if (
    matchedAnchor &&
    typeof matchedAnchor.lat === "number" &&
    typeof matchedAnchor.lng === "number" &&
    !isNaN(matchedAnchor.lat) &&
    !isNaN(matchedAnchor.lng)
  ) {
    return {
      query: `${matchedAnchor.lat},${matchedAnchor.lng}`,
      label: matchedAnchor.name,
      lat: matchedAnchor.lat,
      lng: matchedAnchor.lng,
      isNearestAnchor: true,
      isCustom: false,
    };
  }

  // Ưu tiên 2: Nếu có danh sách anchors và tọa độ phòng -> tự tính anchor gần nhất
  if (
    params.anchors &&
    params.anchors.length > 0 &&
    typeof params.roomLat === "number" &&
    typeof params.roomLng === "number" &&
    !isNaN(params.roomLat) &&
    !isNaN(params.roomLng)
  ) {
    let best: MapAnchorPoint | null = null;
    let bestDist = Infinity;
    for (const a of params.anchors) {
      if (typeof a.lat !== "number" || typeof a.lng !== "number" || isNaN(a.lat) || isNaN(a.lng)) {
        continue;
      }
      const d = haversineKm(params.roomLat, params.roomLng, a.lat, a.lng);
      if (d < bestDist) {
        bestDist = d;
        best = a;
      }
    }
    if (best) {
      return {
        query: `${best.lat},${best.lng}`,
        label: best.name,
        lat: best.lat,
        lng: best.lng,
        isNearestAnchor: true,
        isCustom: false,
      };
    }
  }

  // Ưu tiên 3: Tọa độ landmark đơn lẻ (trường học, công ty, điểm mốc đã geocode)
  if (
    typeof params.landmarkLat === "number" &&
    typeof params.landmarkLng === "number" &&
    !isNaN(params.landmarkLat) &&
    !isNaN(params.landmarkLng)
  ) {
    return {
      query: `${params.landmarkLat},${params.landmarkLng}`,
      label: params.landmarkLabel?.trim() || params.locationText?.trim() || "Điểm mốc",
      lat: params.landmarkLat,
      lng: params.landmarkLng,
      isNearestAnchor: false,
      isCustom: false,
    };
  }

  // Ưu tiên 4: Tên nearest_anchor dạng text (khi chưa có tọa độ trong anchors)
  if (params.nearestAnchorName?.trim()) {
    const clean = params.nearestAnchorName.trim();
    return {
      query: clean,
      label: clean,
      isNearestAnchor: true,
      isCustom: false,
    };
  }

  // Ưu tiên 5: locationText dạng text
  const locText = params.locationText?.trim();
  if (locText) {
    return {
      query: locText,
      label: params.landmarkLabel?.trim() || locText,
      isNearestAnchor: false,
      isCustom: false,
    };
  }

  return null;
}

export function buildGoogleMapsUrls(params: {
  originQuery?: string | null;
  destinationQuery: string;
  travelMode?: MapTravelMode;
}): { embed: string; external: string; hasDirections: boolean } {
  const mode: MapTravelMode = params.travelMode === "walking" ? "walking" : "driving";
  const dirflg = mode === "walking" ? "w" : "d";
  const cleanOrigin = params.originQuery?.trim() || "";
  const cleanDest = params.destinationQuery.trim();
  const encodedDest = encodeURIComponent(cleanDest);

  if (cleanOrigin) {
    const encodedOrigin = encodeURIComponent(cleanOrigin);
    return {
      embed: `https://maps.google.com/maps?saddr=${encodedOrigin}&daddr=${encodedDest}&dirflg=${dirflg}&hl=vi&output=embed`,
      external: `https://www.google.com/maps/dir/?api=1&origin=${encodedOrigin}&destination=${encodedDest}&travelmode=${mode}`,
      hasDirections: true,
    };
  }

  return {
    embed: `https://maps.google.com/maps?q=${encodedDest}&z=16&hl=vi&output=embed`,
    external: `https://www.google.com/maps/search/?api=1&query=${encodedDest}`,
    hasDirections: false,
  };
}
