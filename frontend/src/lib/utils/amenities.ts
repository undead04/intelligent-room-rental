import type { AmenityKey } from "@/types/dto";

export type AmenityCategory = "core" | "lifestyle" | "safety";

export interface AmenityDisplay {
  key: string;
  icon: string;
  label: string;
  category: AmenityCategory;
  available: boolean;
}

interface AmenityDefinition {
  key: AmenityKey;
  icon: string;
  label: string;
  category: AmenityCategory;
}

const CANONICAL_AMENITIES: AmenityDefinition[] = [
  // 1. Tiện ích phòng cốt lõi
  { key: "private_wc", icon: "wc", label: "WC riêng / khép kín", category: "core" },
  { key: "aircon", icon: "ac_unit", label: "Máy lạnh / điều hòa", category: "core" },
  { key: "mezzanine", icon: "stairs", label: "Gác lửng / gác xép", category: "core" },
  { key: "kitchen", icon: "countertops", label: "Kệ bếp & chỗ nấu ăn", category: "core" },
  { key: "fridge", icon: "kitchen", label: "Tủ lạnh", category: "core" },
  { key: "washing_machine", icon: "local_laundry_service", label: "Máy giặt", category: "core" },
  { key: "window_balcony", icon: "balcony", label: "Cửa sổ / ban công thoáng", category: "core" },
  { key: "furniture", icon: "chair", label: "Có nội thất", category: "core" },
  { key: "parking", icon: "two_wheeler", label: "Chỗ để xe", category: "core" },
  { key: "elevator", icon: "elevator", label: "Thang máy", category: "core" },

  // 2. Quy định & Lối sống
  { key: "free_hours", icon: "schedule", label: "Giờ giấc tự do", category: "lifestyle" },
  { key: "no_shared_landlord", icon: "vpn_key", label: "Không chung chủ", category: "lifestyle" },
  { key: "pet_allowed", icon: "pets", label: "Cho nuôi thú cưng", category: "lifestyle" },

  // 3. An toàn & An ninh
  { key: "fingerprint_lock", icon: "fingerprint", label: "Khóa vân tay / thẻ từ", category: "safety" },
  { key: "camera", icon: "videocam", label: "Camera an ninh 24/7", category: "safety" },
  { key: "guard", icon: "security", label: "Bảo vệ 24/7", category: "safety" },
  { key: "safe_area", icon: "shield", label: "Khu vực an ninh", category: "safety" },
];

const LEGACY_AMENITIES: Record<string, Omit<AmenityDefinition, "key">> = {
  water_heater: { icon: "water_heater", label: "Máy nước nóng", category: "core" },
  wifi: { icon: "wifi", label: "Wifi / Internet", category: "core" },
};

const AMENITY_SCORE_THRESHOLD = 0.5;

export function toAmenities(
  conceptScores: Record<string, number> | null | undefined,
): AmenityDisplay[] {
  if (!conceptScores) return [];

  const activeList: AmenityDisplay[] = CANONICAL_AMENITIES.filter(
    (item) => Number(conceptScores[item.key] ?? 0) >= AMENITY_SCORE_THRESHOLD,
  ).map((item) => ({
    ...item,
    available: true,
  }));

  // Giữ tương thích nếu dữ liệu cũ có thêm các tiện ích legacy đạt ngưỡng
  for (const [legacyKey, meta] of Object.entries(LEGACY_AMENITIES)) {
    if (Number(conceptScores[legacyKey] ?? 0) >= AMENITY_SCORE_THRESHOLD) {
      activeList.push({
        key: legacyKey,
        ...meta,
        available: true,
      });
    }
  }

  return activeList;
}

export function toFurnishingLabel(furnishingCode: number | null | undefined): string {
  switch (furnishingCode) {
    case 1:
      return "Không có nội thất";
    case 2:
      return "Nội thất đầy đủ";
    case 3:
      return "Nội thất cao cấp";
    default:
      return "Không xác định";
  }
}