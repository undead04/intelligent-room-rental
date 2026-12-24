"use client";

import { useEffect, useMemo, useState } from "react";
import type { AnchorPoint, RoomItem } from "@/app/tim-kiem-ai/types";

interface RoomMapPanelProps {
  rooms: RoomItem[];
  selectedRoom?: RoomItem | null;
  onSelectRoom: (roomId: string) => void;
  locationText?: string;
  landmarkLat?: number;
  landmarkLng?: number;
  anchors?: AnchorPoint[];
}

import {
  parseDistanceMeters,
  formatPinDistance,
  extractDistrictOrArea,
  extractStreetOrWard,
  resolveOriginForRoom,
  buildGoogleMapsUrls,
} from "./roomMapUtils";

export { parseDistanceMeters };

export default function RoomMapPanel({
  rooms,
  selectedRoom,
  onSelectRoom,
  locationText,
  landmarkLat,
  landmarkLng,
  anchors,
}: RoomMapPanelProps) {
  const [zoomLevel, setZoomLevel] = useState(1);
  const [viewMode, setViewMode] = useState<"visual" | "google">("visual");
  const [isExpanded, setIsExpanded] = useState(false);

  useEffect(() => {
    if (!isExpanded) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setIsExpanded(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isExpanded]);

  // Determine dynamic landmark name and category icon
  const landmarkInfo = useMemo(() => {
    const raw = locationText?.trim() || (rooms[0] ? extractDistrictOrArea(rooms[0].address) : "Trung tâm");
    const lower = raw.toLowerCase();

    let icon = "school";
    let shortName = raw;

    if (/(đại học|dh|đhqg|uit|bách khoa|khtn|kinh tế|ueh|fpt|hutech|spkt|sư phạm|y dược|nhân văn)/i.test(lower)) {
      icon = "school";
      if (/uit|công nghệ thông tin/i.test(lower)) shortName = "ĐH CNTT (UIT)";
      else if (/bách khoa/i.test(lower)) shortName = "ĐH Bách Khoa";
      else if (/khoa học tự nhiên|khtn/i.test(lower)) shortName = "ĐH KHTN";
      else if (/kinh tế|ueh/i.test(lower)) shortName = "UEH";
      else if (/fpt/i.test(lower)) shortName = "ĐH FPT";
      else if (/hutech/i.test(lower)) shortName = "HUTECH";
      else if (/sư phạm kĩ thuật|sư phạm kỹ thuật|spkt/i.test(lower)) shortName = "ĐH SPKT";
    } else if (/(quận|huyện|phường|thủ đức|bình thạnh|gò vấp|tân bình|phú nhuận|tân phú|bình tân|quận 1|quận 3|quận 10)/i.test(lower)) {
      icon = "apartment";
    } else {
      icon = "pin_drop";
    }

    return { name: raw, shortName, icon };
  }, [locationText, rooms]);

  // Trích xuất danh sách tên đường / khu vực thực tế từ danh sách phòng để hiển thị lên bản đồ trực quan
  const mapRoadLabels = useMemo(() => {
    const extractedStreets: string[] = [];
    const extractedWards: string[] = [];

    for (const r of rooms) {
      if (!r.address) continue;
      const parts = r.address.split(",").map((p) => p.trim()).filter(Boolean);
      for (const p of parts) {
        if (/(đường| quốc lộ|ql\s*1|xa lộ|đại lộ|hẻm|phố|võ văn ngân|hoàng diệu|phạm văn đồng|điện biên phủ|nguyễn văn cừ|tạ quang bửu|lê văn việt)/i.test(p)) {
          const cleanStreet = p.replace(/^(hẻm\s+\S+\s+)/i, "").trim();
          if (cleanStreet && !extractedStreets.includes(cleanStreet)) {
            extractedStreets.push(cleanStreet);
          }
        } else if (/(phường|p\.|linh trung|linh xuân|linh chiểu|bình thọ|đông hòa|hiệp bình|tân phú|bến nghé|phường \d+)/i.test(p)) {
          const cleanWard = p
            .replace(/\s*\([^)]*\)/g, "")
            .replace(/^Phường\s+/i, "P. ")
            .trim();
          if (cleanWard && !extractedWards.includes(cleanWard)) {
            extractedWards.push(cleanWard);
          }
        }
      }
    }

    const lowerLoc = landmarkInfo.name.toLowerCase();
    const defaultStreets =
      /uit|khtn|bách khoa|làng đại học|linh trung|linh xuân|thủ đức/i.test(lowerLoc)
        ? ["Quốc lộ 1A / Xa lộ Hà Nội", "Đường Hàn Thuyên", "Đường Hoàng Diệu 2", "Đường Võ Văn Ngân"]
        : /bình thạnh|hutech/i.test(lowerLoc)
          ? ["Đường Điện Biên Phủ", "Đường Nguyễn Gia Trí (D2)", "Đường Xô Viết Nghệ Tĩnh", "Đường Ung Văn Khiêm"]
          : ["Trục đường chính Khu vực", "Đường Liên Phường", "Đại lộ Trung tâm", "Đường Nội khu"];

    const defaultWards =
      /uit|khtn|bách khoa|làng đại học|linh trung|linh xuân|thủ đức/i.test(lowerLoc)
        ? ["P. Linh Trung", "P. Linh Xuân", "KĐT ĐHQG TP.HCM"]
        : ["Khu dân cư trung tâm", "Khu vực lân cận"];

    const streets = [...extractedStreets, ...defaultStreets].slice(0, 4);
    const wards = [...extractedWards, ...defaultWards].slice(0, 3);
    return { streets, wards };
  }, [rooms, landmarkInfo.name]);

  // Dynamic concentric radar scale based on actual rooms' distances
  const radarScale = useMemo(() => {
    if (!rooms || rooms.length === 0) {
      return {
        scaleMaxMeters: 3000,
        scaleMaxKmText: "3.0 km",
        ring1: { r: 52, label: "1.0 km", meters: 1000 },
        ring2: { r: 88, label: "2.0 km", meters: 2000 },
        ring3: { r: 124, label: "3.0 km", meters: 3000 },
      };
    }

    const roomDistances = rooms.map((r, i) =>
      parseDistanceMeters(r.distance, 600 + i * 400)
    );
    const maxDist = Math.max(...roomDistances, 1000);

    let scaleMaxMeters = 3000;
    if (maxDist <= 1200) scaleMaxMeters = 1500;
    else if (maxDist <= 2200) scaleMaxMeters = 2500;
    else if (maxDist <= 3200) scaleMaxMeters = 3500;
    else scaleMaxMeters = Math.ceil(maxDist / 1000) * 1000;

    const rMin = 58;
    const rMax = 125;

    const m1 = Math.round(scaleMaxMeters * 0.33);
    const m2 = Math.round(scaleMaxMeters * 0.67);
    const m3 = scaleMaxMeters;

    const calcR = (m: number) => rMin + (m / scaleMaxMeters) * (rMax - rMin);
    const fmt = (m: number) => (m < 1000 ? `${m}m` : `${(m / 1000).toFixed(1).replace(".0", "")} km`);

    return {
      scaleMaxMeters,
      scaleMaxKmText: fmt(scaleMaxMeters),
      ring1: { r: calcR(m1), label: fmt(m1), meters: m1 },
      ring2: { r: calcR(m2), label: fmt(m2), meters: m2 },
      ring3: { r: calcR(m3), label: fmt(m3), meters: m3 },
    };
  }, [rooms]);

  // Compute pin positions strictly proportional to physical distance from landmark
  const calculatedPins = useMemo(() => {
    if (!rooms || rooms.length === 0) return [];

    const count = rooms.length;
    const { scaleMaxMeters } = radarScale;
    const rMin = 58;
    const rMax = 124;

    // 1. Calculate radial distance rSvg for each room
    const parsedItems = rooms.map((room, idx) => {
      const fallbackMeters = 500 + idx * 450;
      const meters = parseDistanceMeters(room.distance, fallbackMeters);
      const clampedMeters = Math.min(scaleMaxMeters, Math.max(150, meters));
      const ratio = clampedMeters / scaleMaxMeters;
      // Monotonic radius: strictly proportional to physical distance
      const rSvg = rMin + ratio * (rMax - rMin);

      // Bearing angle from landmark if GPS coordinates exist
      let rawAngle: number | null = null;
      if (
        landmarkLat &&
        landmarkLng &&
        typeof room.lat === "number" &&
        typeof room.lng === "number" &&
        !isNaN(room.lat) &&
        !isNaN(room.lng)
      ) {
        const dLat = room.lat - landmarkLat;
        const dLng = (room.lng - landmarkLng) * Math.cos((landmarkLat * Math.PI) / 180);
        if (Math.hypot(dLat, dLng) > 0.0001) {
          // In SVG coordinates, Y points down, so -dLat maps North to top
          rawAngle = Math.atan2(-dLat, dLng);
        }
      }

      return {
        room,
        idx,
        meters,
        rSvg,
        rawAngle,
        shortStreet: extractStreetOrWard(room.address),
        pinDistText: formatPinDistance(room.distance, meters),
      };
    });

    // 2. Base harmonic angular distribution across the 360-degree compass
    // Ensuring each room has its own clean visual sector
    const baseSlots = [
      -Math.PI / 2 + 0.35,  // ~ -70 deg (North-East)
      0.15,                 // ~ 10 deg (East)
      Math.PI / 2 - 0.25,   // ~ 75 deg (South-East)
      Math.PI - 0.45,       // ~ 155 deg (South-West)
      -Math.PI + 0.5,       // ~ -150 deg (North-West)
      -0.8,
      1.8,
    ];

    const angles: number[] = parsedItems.map((item, i) => {
      if (item.rawAngle !== null) {
        return item.rawAngle;
      }
      return baseSlots[i % baseSlots.length];
    });

    // Angular relaxation: if two rooms are in the same direction, nudge angles without touching radius
    for (let iter = 0; iter < 4; iter++) {
      for (let i = 0; i < count; i++) {
        for (let j = i + 1; j < count; j++) {
          let diff = angles[j] - angles[i];
          while (diff > Math.PI) diff -= 2 * Math.PI;
          while (diff < -Math.PI) diff += 2 * Math.PI;

          const radDiff = Math.abs(parsedItems[i].rSvg - parsedItems[j].rSvg);
          const minAngle = radDiff < 25 ? 0.52 : 0.35;

          if (Math.abs(diff) < minAngle) {
            const push = (minAngle - Math.abs(diff)) / 2 + 0.05;
            const sign = diff >= 0 ? 1 : -1;
            angles[i] -= sign * push;
            angles[j] += sign * push;
          }
        }
      }
    }

    // 3. Convert (rSvg, angle) into SVG coordinates and percentages
    return parsedItems.map((item, i) => {
      const angle = angles[i];
      const xSvg = 300 + item.rSvg * Math.cos(angle);
      const ySvg = 160 + item.rSvg * Math.sin(angle);

      // Clamp inside SVG viewport (top needs >=76 SVG units so 40px teardrop pin never clips top border)
      const clampedX = Math.min(540, Math.max(58, xSvg));
      const clampedY = Math.min(272, Math.max(76, ySvg));

      const leftPercent = (clampedX / 600) * 100;
      const topPercent = (clampedY / 320) * 100;

      return {
        ...item.room,
        topPercent,
        leftPercent,
        shortStreet: item.shortStreet,
        pinDistText: item.pinDistText,
        meters: item.meters,
        rSvg: item.rSvg,
      };
    });
  }, [rooms, landmarkLat, landmarkLng, radarScale]);

  const activePin = useMemo(
    () => calculatedPins.find((p) => p.id === selectedRoom?.id) || calculatedPins[0] || null,
    [calculatedPins, selectedRoom]
  );

  // Tính điểm xuất phát thực tế cho phòng đang chọn (ưu tiên ga/anchor gần nhất -> landmark)
  const activeOrigin = useMemo(
    () =>
      resolveOriginForRoom({
        nearestAnchorName: selectedRoom?.nearest_anchor,
        anchors,
        roomLat: selectedRoom?.lat,
        roomLng: selectedRoom?.lng,
        landmarkLat,
        landmarkLng,
        locationText,
        landmarkLabel: landmarkInfo.shortName,
      }),
    [
      selectedRoom?.nearest_anchor,
      selectedRoom?.lat,
      selectedRoom?.lng,
      anchors,
      landmarkLat,
      landmarkLng,
      locationText,
      landmarkInfo.shortName,
    ]
  );

  // Chiếu toàn bộ các điểm mốc (anchors) khi tìm đa điểm/tuyến Metro lên bản đồ trực quan
  const calculatedAnchors = useMemo(() => {
    if (!anchors || anchors.length <= 1) return [];

    const centerLat =
      typeof activeOrigin?.lat === "number"
        ? activeOrigin.lat
        : typeof landmarkLat === "number"
          ? landmarkLat
          : anchors[0].lat;
    const centerLng =
      typeof activeOrigin?.lng === "number"
        ? activeOrigin.lng
        : typeof landmarkLng === "number"
          ? landmarkLng
          : anchors[0].lng;
    const centerLabel = (activeOrigin?.isNearestAnchor ? activeOrigin.label : "").toLowerCase().trim();

    const cosLat = Math.cos((centerLat * Math.PI) / 180);
    const items = anchors.map((a, idx) => {
      const dLat = a.lat - centerLat;
      const dLng = (a.lng - centerLng) * cosLat;
      const rawDist = Math.hypot(dLat, dLng);
      const isCenter =
        (centerLabel && a.name.toLowerCase().trim() === centerLabel) || rawDist < 0.0008;
      const angle = rawDist > 0.0001 ? Math.atan2(-dLat, dLng) : (idx * 2 * Math.PI) / anchors.length;
      return { anchor: a, idx, rawDist, isCenter, angle };
    });

    const maxDist = Math.max(...items.map((it) => it.rawDist), 0.005);
    const nonCenter = items.filter((it) => !it.isCenter);

    // Đẩy nhẹ góc nếu 2 ga phụ quá gần nhau về hướng
    for (let iter = 0; iter < 4; iter++) {
      for (let i = 0; i < nonCenter.length; i++) {
        for (let j = i + 1; j < nonCenter.length; j++) {
          let diff = nonCenter[j].angle - nonCenter[i].angle;
          while (diff > Math.PI) diff -= 2 * Math.PI;
          while (diff < -Math.PI) diff += 2 * Math.PI;
          if (Math.abs(diff) < 0.34) {
            const push = (0.34 - Math.abs(diff)) / 2 + 0.04;
            const sign = diff >= 0 ? 1 : -1;
            nonCenter[i].angle -= sign * push;
            nonCenter[j].angle += sign * push;
          }
        }
      }
    }

    return items.map((it) => {
      if (it.isCenter) {
        return {
          ...it.anchor,
          isCenter: true,
          xSvg: 300,
          ySvg: 160,
          leftPercent: 50,
          topPercent: 50,
          shortLabel: it.anchor.name,
        };
      }
      const rSvg = 78 + (it.rawDist / maxDist) * 44; // [78..122] để mọi điểm mốc nằm gọn trong khung
      const xSvg = Math.min(542, Math.max(58, 300 + rSvg * Math.cos(it.angle)));
      const ySvg = Math.min(268, Math.max(46, 160 + rSvg * Math.sin(it.angle)));
      const shortLabel =
        it.anchor.name.length > 18 ? `${it.anchor.name.slice(0, 17)}…` : it.anchor.name;
      return {
        ...it.anchor,
        isCenter: false,
        xSvg,
        ySvg,
        leftPercent: (xSvg / 600) * 100,
        topPercent: (ySvg / 320) * 100,
        shortLabel,
      };
    });
  }, [anchors, activeOrigin?.lat, activeOrigin?.lng, activeOrigin?.label, activeOrigin?.isNearestAnchor, landmarkLat, landmarkLng]);

  // Google Maps external URL and embed URL (mặc định xe máy / driving A -> B)
  const googleUrls = useMemo(() => {
    let destination = "";
    if (selectedRoom) {
      if (typeof selectedRoom.lat === "number" && typeof selectedRoom.lng === "number") {
        destination = `${selectedRoom.lat},${selectedRoom.lng}`;
      } else {
        destination = `${selectedRoom.address}, TP. Hồ Chí Minh`;
      }
    } else if (locationText) {
      destination = `${locationText}, TP. Hồ Chí Minh`;
    } else {
      destination = "Đại học Công nghệ Thông tin ĐHQG TP.HCM";
    }

    return buildGoogleMapsUrls({
      originQuery: selectedRoom ? activeOrigin?.query : null,
      destinationQuery: destination,
      travelMode: "driving",
    });
  }, [selectedRoom, locationText, activeOrigin]);

  const renderHeaderControls = (inModal: boolean) => (
    <div className="flex items-center gap-1.5 shrink-0">
      <div className="flex items-center bg-[#F5F2EB] rounded-lg p-0.5 text-[11px] border border-[#E8E4DC]/80">
        <button
          type="button"
          onClick={() => setViewMode("visual")}
          className={`px-2 py-0.5 rounded-md font-medium transition cursor-pointer flex items-center gap-1 whitespace-nowrap ${
            viewMode === "visual"
              ? "bg-white text-[#0F5F4A] shadow-2xs font-bold"
              : "text-[#4A5550] hover:text-[#121E1A]"
          }`}
        >
          <span className="material-symbols-outlined text-[13px]">radar</span>
          <span>Trực quan</span>
        </button>
        <button
          type="button"
          onClick={() => setViewMode("google")}
          className={`px-2 py-0.5 rounded-md font-medium transition cursor-pointer flex items-center gap-1 whitespace-nowrap ${
            viewMode === "google"
              ? "bg-white text-[#0F5F4A] shadow-2xs font-bold"
              : "text-[#4A5550] hover:text-[#121E1A]"
          }`}
        >
          <span className="material-symbols-outlined text-[13px]">map</span>
          <span>Google Map</span>
        </button>
      </div>
      <a
        href={googleUrls.external}
        target="_blank"
        rel="noopener noreferrer"
        className="w-7 h-7 rounded-lg text-[#0F5F4A] hover:text-white bg-[#FAF8F4] hover:bg-[#0F5F4A] border border-[#D8E4DF] hover:border-[#0F5F4A] transition flex items-center justify-center shrink-0"
        title={
          googleUrls.hasDirections && activeOrigin
            ? `Mở chỉ đường từ ${activeOrigin.label} trên Google Maps`
            : "Mở vị trí trên Google Maps"
        }
        aria-label={
          googleUrls.hasDirections
            ? "Mở chỉ đường trên Google Maps"
            : "Mở vị trí trên Google Maps"
        }
      >
        <span className="material-symbols-outlined text-[14px]">
          {googleUrls.hasDirections ? "directions" : "open_in_new"}
        </span>
      </a>
      {inModal && (
        <button
          type="button"
          onClick={() => setIsExpanded(false)}
          className="w-7 h-7 rounded-lg text-[#0F5F4A] hover:text-white bg-[#FAF8F4] hover:bg-[#0F5F4A] border border-[#D8E4DF] hover:border-[#0F5F4A] transition flex items-center justify-center shrink-0 cursor-pointer"
          title="Đóng bản đồ (Esc)"
          aria-label="Đóng bản đồ"
        >
          <span className="material-symbols-outlined text-[15px]">close</span>
        </button>
      )}
    </div>
  );

  const renderMapBody = (inModal: boolean) =>
    viewMode === "visual" ? (
      <div
        onClick={() => {
          if (!inModal) setIsExpanded(true);
        }}
        className={`flex-1 relative bg-[#EBF1EE] overflow-hidden flex items-center justify-center select-none ${
          inModal ? "" : "cursor-zoom-in group"
        }`}
        title={inModal ? undefined : "Nhấn vào bản đồ để phóng to"}
      >
        {/* Cartographic Base Layer: Blocks, Parks, Water, Arterial & Local Roads, Street Labels */}
        <svg
          viewBox="0 0 600 320"
          preserveAspectRatio="xMidYMid slice"
          className="absolute inset-0 w-full h-full pointer-events-none transition-transform duration-300"
          style={{ transform: `scale(${zoomLevel})` }}
          xmlns="http://www.w3.org/2000/svg"
        >
          <defs>
            <pattern id={inModal ? "cityGridLg" : "cityGridSm"} width="24" height="24" patternUnits="userSpaceOnUse">
              <path d="M 24 0 L 0 0 0 24" fill="none" stroke="#DCE3E0" strokeWidth="0.6" opacity="0.6" />
            </pattern>
            <linearGradient id={inModal ? "waterGradLg" : "waterGradSm"} x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#93C5FD" stopOpacity="0.65" />
              <stop offset="50%" stopColor="#BAE6FD" stopOpacity="0.75" />
              <stop offset="100%" stopColor="#7DD3FC" stopOpacity="0.65" />
            </linearGradient>
          </defs>

          {/* Subtle urban background grid */}
          <rect x="0" y="0" width="600" height="320" fill={`url(#${inModal ? "cityGridLg" : "cityGridSm"})`} />

          {/* Urban Green Parks, Campus Zones & Residential Blocks */}
          <rect x="210" y="92" width="180" height="132" rx="22" fill="#D1FAE5" stroke="#86EFAC" strokeWidth="1" opacity="0.58" />
          <rect x="24" y="18" width="136" height="82" rx="14" fill="#E2E8F0" stroke="#CBD5E1" strokeWidth="0.8" opacity="0.58" />
          <rect x="428" y="22" width="148" height="92" rx="14" fill="#DCFCE7" stroke="#86EFAC" strokeWidth="0.8" opacity="0.45" />
          <rect x="418" y="196" width="158" height="96" rx="14" fill="#E2E8F0" stroke="#CBD5E1" strokeWidth="0.8" opacity="0.5" />
          <rect x="30" y="192" width="145" height="96" rx="14" fill="#DCFCE7" stroke="#86EFAC" strokeWidth="0.8" opacity="0.4" />

          {/* Stylized Building Footprints for Map Texture */}
          <g fill="#CBD5E1" opacity="0.45">
            <rect x="36" y="54" width="26" height="18" rx="3" />
            <rect x="68" y="54" width="20" height="14" rx="3" />
            <rect x="108" y="48" width="32" height="22" rx="3" />
            <rect x="436" y="214" width="28" height="16" rx="3" />
            <rect x="472" y="220" width="36" height="20" rx="3" />
            <rect x="520" y="210" width="24" height="28" rx="3" />
            <rect x="234" y="114" width="22" height="14" rx="3" fill="#86EFAC" opacity="0.7" />
            <rect x="342" y="176" width="26" height="16" rx="3" fill="#86EFAC" opacity="0.7" />
          </g>

          {/* Canal / River Stream */}
          <path
            d="M 0 278 Q 160 242, 310 286 T 600 248"
            fill="none"
            stroke={`url(#${inModal ? "waterGradLg" : "waterGradSm"})`}
            strokeWidth="13"
            strokeLinecap="round"
          />
          <path
            d="M 0 278 Q 160 242, 310 286 T 600 248"
            fill="none"
            stroke="#FFFFFF"
            strokeWidth="1.2"
            strokeDasharray="6,10"
            strokeLinecap="round"
            opacity="0.55"
          />

          {/* Fine Urban Street Grid */}
          <g stroke="#DCE4E0" strokeWidth="1.8" opacity="0.9">
            <line x1="90" y1="0" x2="90" y2="320" />
            <line x1="185" y1="0" x2="185" y2="320" />
            <line x1="415" y1="0" x2="415" y2="320" />
            <line x1="510" y1="0" x2="510" y2="320" />
            <line x1="0" y1="65" x2="600" y2="65" />
            <line x1="0" y1="245" x2="600" y2="245" />
          </g>

          {/* Secondary Roads (White with slate casing) */}
          <g stroke="#CBD5E1" strokeWidth="10" strokeLinecap="round" fill="none">
            <path d="M 135 0 L 245 320" />
            <path d="M 455 0 L 395 320" />
            <path d="M 0 115 Q 300 135, 600 95" />
          </g>
          <g stroke="#FFFFFF" strokeWidth="6.5" strokeLinecap="round" fill="none">
            <path d="M 135 0 L 245 320" />
            <path d="M 455 0 L 395 320" />
            <path d="M 0 115 Q 300 135, 600 95" />
          </g>

          {/* Primary Arterial Highway (Xa lộ Hà Nội / QL1A / Trục chính) */}
          <path
            d="M 0 225 Q 260 175, 600 135"
            fill="none"
            stroke="#D97706"
            strokeWidth="12"
            strokeLinecap="round"
            opacity="0.22"
          />
          <path
            d="M 0 225 Q 260 175, 600 135"
            fill="none"
            stroke="#FEF3C7"
            strokeWidth="8"
            strokeLinecap="round"
          />
          <path
            d="M 0 225 Q 260 175, 600 135"
            fill="none"
            stroke="#D97706"
            strokeWidth="1.4"
            strokeDasharray="6,6"
            strokeLinecap="round"
            opacity="0.78"
          />

          {/* Dynamic Real Street Name Labels */}
          {mapRoadLabels.streets[0] && (
            <text
              x="108"
              y="207"
              fill="#92400E"
              fontSize={inModal ? "8.5" : "7.2"}
              fontWeight="700"
              transform="rotate(-10 108 207)"
              paintOrder="stroke"
              stroke="#FFFFFF"
              strokeWidth="2.6"
              strokeLinejoin="round"
            >
              {mapRoadLabels.streets[0]}
            </text>
          )}
          {mapRoadLabels.streets[1] && (
            <text
              x="472"
              y="108"
              textAnchor="middle"
              fill="#475569"
              fontSize={inModal ? "8" : "6.8"}
              fontWeight="600"
              transform="rotate(-5 472 108)"
              paintOrder="stroke"
              stroke="#FFFFFF"
              strokeWidth="2.4"
              strokeLinejoin="round"
            >
              {mapRoadLabels.streets[1]}
            </text>
          )}
          {mapRoadLabels.streets[2] && (
            <text
              x="166"
              y="88"
              fill="#475569"
              fontSize={inModal ? "7.8" : "6.6"}
              fontWeight="600"
              transform="rotate(71 166 88)"
              paintOrder="stroke"
              stroke="#FFFFFF"
              strokeWidth="2.4"
              strokeLinejoin="round"
            >
              {mapRoadLabels.streets[2]}
            </text>
          )}

          {/* Cardinal Compass Crosshair Lines */}
          <g stroke="#0F5F4A" strokeWidth="0.7" strokeDasharray="2,4" opacity="0.22">
            <line x1="300" y1={160 - radarScale.ring3.r} x2="300" y2={160 + radarScale.ring3.r} />
            <line x1={300 - radarScale.ring3.r} y1="160" x2={300 + radarScale.ring3.r} y2="160" />
          </g>

          {/* Ward / Area Background Labels */}
          {mapRoadLabels.wards[0] && (
            <text
              x="42"
              y="38"
              fill="#64748B"
              fontSize="8.5"
              fontWeight="700"
              letterSpacing="0.8"
              opacity="0.75"
            >
              {mapRoadLabels.wards[0].toUpperCase()}
            </text>
          )}
          {mapRoadLabels.wards[1] && (
            <text
              x="546"
              y="56"
              textAnchor="end"
              fill="#0F5F4A"
              fontSize="8.5"
              fontWeight="700"
              letterSpacing="0.8"
              opacity="0.75"
            >
              {mapRoadLabels.wards[1].toUpperCase()}
            </text>
          )}
          {mapRoadLabels.wards[2] && (
            <text
              x="546"
              y="282"
              textAnchor="end"
              fill="#64748B"
              fontSize="8.5"
              fontWeight="700"
              letterSpacing="0.6"
              opacity="0.75"
            >
              {mapRoadLabels.wards[2].toUpperCase()}
            </text>
          )}

          {/* Concentric Radar Distance Rings */}
          <circle
            cx="300"
            cy="160"
            r={radarScale.ring1.r}
            fill="rgba(15, 95, 74, 0.045)"
            stroke="#0F5F4A"
            strokeWidth="1.2"
            strokeDasharray="4,4"
            opacity="0.58"
          />
          <text
            x={300 + radarScale.ring1.r * 0.72}
            y={160 - radarScale.ring1.r * 0.68}
            textAnchor="start"
            fill="#0F5F4A"
            fontSize="8"
            fontWeight="700"
            paintOrder="stroke"
            stroke="#FFFFFF"
            strokeWidth="2.2"
            opacity="0.85"
          >
            {`< ${radarScale.ring1.label}`}
          </text>

          <circle
            cx="300"
            cy="160"
            r={radarScale.ring2.r}
            fill="rgba(15, 95, 74, 0.025)"
            stroke="#0F5F4A"
            strokeWidth="1.2"
            strokeDasharray="6,4"
            opacity="0.42"
          />
          <text
            x={300 + radarScale.ring2.r * 0.72}
            y={160 - radarScale.ring2.r * 0.68}
            textAnchor="start"
            fill="#0F5F4A"
            fontSize="8"
            fontWeight="700"
            paintOrder="stroke"
            stroke="#FFFFFF"
            strokeWidth="2.2"
            opacity="0.8"
          >
            {`~ ${radarScale.ring2.label}`}
          </text>

          <circle
            cx="300"
            cy="160"
            r={radarScale.ring3.r}
            fill="rgba(15, 95, 74, 0.01)"
            stroke="#0F5F4A"
            strokeWidth="1.2"
            opacity="0.28"
          />
          <text
            x={300 + radarScale.ring3.r * 0.72}
            y={Math.max(20, 160 - radarScale.ring3.r * 0.68)}
            textAnchor="start"
            fill="#0F5F4A"
            fontSize="8"
            fontWeight="700"
            paintOrder="stroke"
            stroke="#FFFFFF"
            strokeWidth="2.2"
            opacity="0.72"
          >
            {`~ ${radarScale.ring3.label}`}
          </text>

          {/* Corridor / Multi-anchor polyline connecting all stops */}
          {calculatedAnchors.length > 1 && (
            <polyline
              points={calculatedAnchors.map((a) => `${a.xSvg},${a.ySvg}`).join(" ")}
              fill="none"
              stroke="#0F5F4A"
              strokeWidth="1.8"
              strokeDasharray="3,4"
              strokeLinecap="round"
              strokeLinejoin="round"
              opacity="0.42"
            />
          )}

          {/* Active Route Line from Center Landmark (300, 160) to Selected Room Pin */}
          {activePin && (
            <g>
              <line
                x1="300"
                y1="160"
                x2={(activePin.leftPercent / 100) * 600}
                y2={(activePin.topPercent / 100) * 320}
                stroke="#FF6B4A"
                strokeWidth="2.6"
                strokeDasharray="5,4"
                strokeLinecap="round"
              />
              <circle
                cx={(activePin.leftPercent / 100) * 600}
                cy={(activePin.topPercent / 100) * 320}
                r="14"
                fill="rgba(255, 107, 74, 0.2)"
              />
              {(activePin.pinDistText || activePin.distance) && activePin.rSvg >= 60 && (
                <g
                  transform={`translate(${
                    300 + ((activePin.leftPercent / 100) * 600 - 300) * 0.62
                  }, ${
                    160 + ((activePin.topPercent / 100) * 320 - 160) * 0.62
                  })`}
                >
                  <rect
                    x="-26"
                    y="-9"
                    width="52"
                    height="16"
                    rx="8"
                    fill="#FF6B4A"
                    stroke="#FFFFFF"
                    strokeWidth="1.2"
                  />
                  <text
                    x="0"
                    y="2.5"
                    textAnchor="middle"
                    fill="#FFFFFF"
                    fontSize="8"
                    fontWeight="bold"
                  >
                    {activePin.pinDistText || activePin.distance}
                  </text>
                </g>
              )}
            </g>
          )}
        </svg>

        {/* Center Landmark Pin */}
        <div
          className="relative z-10 flex flex-col items-center transition-transform duration-300 pointer-events-none"
          style={{ transform: `scale(${zoomLevel})` }}
        >
          <div className="w-9 h-9 rounded-full bg-[#0F5F4A] text-white flex items-center justify-center shadow-lg border-2 border-white ring-4 ring-[#0F5F4A]/15">
            <span className="material-symbols-outlined text-[18px]">
              {activeOrigin?.isNearestAnchor ? "train" : landmarkInfo.icon}
            </span>
          </div>
          <span className="mt-1 px-2 py-0.5 bg-[#004635] text-white text-[9.5px] font-extrabold rounded-full shadow-xs tracking-wide max-w-[140px] truncate text-center">
            {activeOrigin?.isNearestAnchor && selectedRoom?.nearest_anchor
              ? selectedRoom.nearest_anchor
              : landmarkInfo.shortName}
          </span>
        </div>

        {/* Secondary Multi-anchor Markers */}
        {calculatedAnchors
          .filter((a) => !a.isCenter)
          .map((a, idx) => (
            <div
              key={`anchor-${a.name}-${idx}`}
              style={{
                top: `${a.topPercent}%`,
                left: `${a.leftPercent}%`,
                transform: `translate(-50%, -50%) scale(${zoomLevel})`,
              }}
              className="pointer-events-none absolute z-15 flex flex-col items-center"
              title={a.name}
            >
              <div className="w-4.5 h-4.5 rounded-full bg-white text-[#0F5F4A] border-[1.5px] border-[#0F5F4A] shadow-xs flex items-center justify-center">
                <span className="material-symbols-outlined text-[10px]">train</span>
              </div>
              <span className="mt-0.5 px-1.5 py-[1px] rounded-full bg-white/92 text-[#0F5F4A] border border-[#0F5F4A]/20 text-[8.5px] font-bold leading-tight whitespace-nowrap shadow-2xs max-w-[96px] truncate">
                {a.shortLabel}
              </span>
            </div>
          ))}

        {/* Room Pin Teardrop Markers */}
        {calculatedPins.map((room) => {
          const isSelected = selectedRoom?.id === room.id;
          return (
            <div
              key={room.id}
              onClick={(e) => {
                e.stopPropagation();
                onSelectRoom(room.id);
              }}
              style={{
                top: `${room.topPercent}%`,
                left: `${room.leftPercent}%`,
                transform: `translate(-50%, -100%) scale(${zoomLevel * (isSelected ? 1.25 : 1)})`,
              }}
              className={`absolute z-20 flex flex-col items-center cursor-pointer transition-all duration-300 origin-bottom ${
                isSelected
                  ? "z-30 drop-shadow-[0_4px_10px_rgba(234,179,8,0.55)]"
                  : "hover:scale-115 drop-shadow-md"
              }`}
              title={`${room.rankText}: ${room.title} | ${room.price} | Cách ${room.nearest_anchor || landmarkInfo.shortName}: ${room.distance}`}
            >
              {inModal && isSelected && (
                <div className="mb-0.5 px-2 py-0.5 rounded-md bg-white/95 border border-[#EAB308]/60 shadow-sm text-[9px] font-bold text-[#121E1A] whitespace-nowrap max-w-[160px] truncate">
                  {room.price.replace(/\s*\/\s*(tháng|thang|month)\s*$/i, "")}
                  {room.shortStreet ? ` · ${room.shortStreet}` : ""}
                </div>
              )}
              <svg
                width={isSelected ? "30" : "26"}
                height={isSelected ? "40" : "34"}
                viewBox="0 0 24 32"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
                className="transition-all duration-200"
              >
                <path
                  d="M12 0C5.37258 0 0 5.37258 0 12C0 21 12 32 12 32C12 32 24 21 24 12C24 5.37258 18.6274 0 12 0Z"
                  fill={isSelected ? "#EAB308" : "#0F5F4A"}
                  stroke="#FFFFFF"
                  strokeWidth={isSelected ? "2" : "1.6"}
                />
                <circle cx="12" cy="11.5" r="7.5" fill="#FFFFFF" />
                <text
                  x="12"
                  y="15.2"
                  textAnchor="middle"
                  fill={isSelected ? "#A16207" : "#0F5F4A"}
                  fontSize="10.5"
                  fontWeight="900"
                  fontFamily="system-ui, -apple-system, sans-serif"
                >
                  {room.rank}
                </text>
              </svg>
            </div>
          );
        })}

        {/* Zoom Controls */}
        <div
          onClick={(e) => e.stopPropagation()}
          className="absolute right-2.5 top-2.5 z-20 flex flex-col bg-white rounded-lg shadow-sm border border-[#E8E4DC] overflow-hidden text-xs"
        >
          <button
            type="button"
            onClick={() => setZoomLevel((z) => Math.min(1.5, Number((z + 0.15).toFixed(2))))}
            className="w-7 h-7 flex items-center justify-center hover:bg-[#E9F7F0] text-[#121E1A] font-bold border-b border-[#E8E4DC] transition cursor-pointer"
            title="Phóng to"
          >
            +
          </button>
          <button
            type="button"
            onClick={() => setZoomLevel((z) => Math.max(0.85, Number((z - 0.15).toFixed(2))))}
            className="w-7 h-7 flex items-center justify-center hover:bg-[#E9F7F0] text-[#121E1A] font-bold transition cursor-pointer"
            title="Thu nhỏ"
          >
            -
          </button>
        </div>

        {/* Re-center Button */}
        <div
          onClick={(e) => e.stopPropagation()}
          className="absolute right-2.5 bottom-2.5 z-20 bg-white rounded-lg shadow-sm border border-[#E8E4DC]"
        >
          <button
            type="button"
            onClick={() => setZoomLevel(1)}
            className="w-7 h-7 flex items-center justify-center hover:bg-[#E9F7F0] text-[#0F5F4A] transition cursor-pointer"
            title={`Đặt lại góc nhìn ${landmarkInfo.shortName}`}
          >
            <span className="material-symbols-outlined text-[16px]">my_location</span>
          </button>
        </div>
      </div>
    ) : (
      /* Google Maps Live Directions Iframe Mode (mặc định xe máy / driving, full khung) */
      <div className="flex-1 relative bg-[#E2E8F0] min-h-0 overflow-hidden">
        <iframe
          key={`${inModal ? "modal" : "card"}-${googleUrls.embed}`}
          title={
            googleUrls.hasDirections && activeOrigin
              ? `Chỉ đường xe máy từ ${activeOrigin.label} đến phòng`
              : "Google Maps Location"
          }
          src={googleUrls.embed}
          className="w-full h-full border-0"
          loading="lazy"
          allowFullScreen
          referrerPolicy="no-referrer-when-downgrade"
        />
      </div>
    );

  return (
    <>
      <div className="bg-white rounded-2xl border border-[#D8E4DF] shadow-[0_2px_12px_rgba(15,95,74,0.04)] flex flex-col h-full overflow-hidden">
        {/* Header đồng nhất 44px */}
        <div className="h-11 px-3.5 border-b border-[#E8E4DC] flex items-center justify-between gap-2 bg-white shrink-0">
          <h2 className="text-[13.5px] font-bold text-[#0F5F4A] flex items-center gap-2 whitespace-nowrap shrink-0">
            <span className="w-2 h-2 rounded-full bg-[#0F5F4A] shrink-0"></span>
            <span>3. Bản đồ vị trí</span>
          </h2>
          {renderHeaderControls(false)}
        </div>

        {renderMapBody(false)}
      </div>

      {/* Fullscreen / Expanded Map Modal */}
      {isExpanded && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-[2px] p-3 sm:p-6"
          onClick={() => setIsExpanded(false)}
          role="dialog"
          aria-modal="true"
          aria-label="Bản đồ vị trí phóng to"
        >
          <div
            className="bg-white rounded-2xl border border-[#D8E4DF] shadow-2xl w-full max-w-5xl h-[85vh] flex flex-col overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="h-12 px-4 border-b border-[#E8E4DC] flex items-center justify-between gap-3 bg-[#FAF8F4] shrink-0">
              <div className="flex items-center gap-2 min-w-0">
                <span className="w-2.5 h-2.5 rounded-full bg-[#0F5F4A] shrink-0"></span>
                <span className="text-sm font-bold text-[#0F5F4A] truncate">
                  Bản đồ vị trí —{" "}
                  {activeOrigin?.isNearestAnchor && selectedRoom?.nearest_anchor
                    ? selectedRoom.nearest_anchor
                    : landmarkInfo.shortName}
                </span>
              </div>
              {renderHeaderControls(true)}
            </div>

            {renderMapBody(true)}

            {rooms.length > 0 && (
              <div className="shrink-0 px-3 py-2 border-t border-[#E8E4DC] bg-white flex items-center gap-2 overflow-x-auto">
                {rooms.map((room) => {
                  const isSelected = selectedRoom?.id === room.id;
                  return (
                    <button
                      key={`modal-room-${room.id}`}
                      type="button"
                      onClick={() => onSelectRoom(room.id)}
                      className={`shrink-0 flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] border transition cursor-pointer ${
                        isSelected
                          ? "bg-[#FEF9C3] border-[#EAB308] text-[#854D0E] font-bold"
                          : "bg-[#FAF8F4] border-[#E8E4DC] text-[#3F4944] hover:border-[#0F5F4A]/50"
                      }`}
                    >
                      <span
                        className={`w-4 h-4 rounded-full text-[9.5px] font-bold flex items-center justify-center ${
                          isSelected ? "bg-[#EAB308] text-white" : "bg-[#0F5F4A] text-white"
                        }`}
                      >
                        {room.rank}
                      </span>
                      <span>{room.price.replace(/\s*\/\s*(tháng|thang|month)\s*$/i, "")}</span>
                      {room.distance && (
                        <span className="text-[#6F7974]">· {formatPinDistance(room.distance)}</span>
                      )}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}
    </>
  );
}