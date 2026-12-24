"use client";

import Link from "next/link";
import { useMemo } from "react";
import type { RoomItem } from "@/app/tim-kiem-ai/types";

interface AgentInsightPanelProps {
  room?: RoomItem | null;
}

const FACTOR_LABELS: Record<string, { label: string; icon: string }> = {
  price: { label: "Mức giá hợp lý", icon: "payments" },
  location: { label: "Vị trí khu vực", icon: "near_me" },
  safety: { label: "An ninh khu vực", icon: "shield" },
  amenity: { label: "Tiện nghi phòng", icon: "home_iot_device" },
  semantic: { label: "Khớp mô tả nhu cầu", icon: "psychology" },
};

const FACTOR_ORDER = ["price", "location", "safety", "amenity", "semantic"];

export default function AgentInsightPanel({
  room,
}: AgentInsightPanelProps) {
  const explainBreakdown = useMemo(() => {
    if (!room?.explain_match) return null;
    const rawFactors = Array.isArray(room.explain_match.top_factors)
      ? (room.explain_match.top_factors as Record<string, unknown>[])
      : [];
    const weakFactors: string[] = Array.isArray(room.explain_match.weak_factors)
      ? (room.explain_match.weak_factors as string[])
      : [];

    const factors = rawFactors.map((f: Record<string, unknown>) => {
      const key = String(f.name || "");
      const meta = FACTOR_LABELS[key] || { label: key, icon: "analytics" };
      const fitPct = Math.round(Number(f.fit || 0) * 100);
      const weightPct = Math.round(Number(f.weight || 0) * 100);
      return {
        key,
        label: meta.label,
        icon: meta.icon,
        fitPct,
        weightPct,
        contribution: Number(f.contribution || 0),
      };
    });

    // Cố định thứ tự các tiêu chí theo chuẩn hệ thống để vị trí không bị xáo trộn khi chuyển phòng
    factors.sort((a, b) => {
      const idxA = FACTOR_ORDER.indexOf(a.key);
      const idxB = FACTOR_ORDER.indexOf(b.key);
      return (idxA !== -1 ? idxA : 99) - (idxB !== -1 ? idxB : 99);
    });

    return {
      factors,
      weakLabels: weakFactors.map((w) => FACTOR_LABELS[w]?.label || w),
    };
  }, [room]);

  return (
    <div className="bg-white rounded-2xl border border-[#D8E4DF] shadow-[0_2px_12px_rgba(15,95,74,0.04)] flex flex-col flex-1 min-h-0 overflow-hidden">
      {/* Header đồng nhất 44px */}
      <div className="h-11 px-4 border-b border-[#E8E4DC] flex items-center justify-between gap-2 bg-white shrink-0">
        <h2 className="text-[13.5px] font-bold text-[#0F5F4A] flex items-center gap-2 whitespace-nowrap min-w-0">
          <span className="w-2 h-2 rounded-full bg-[#0F5F4A] shrink-0"></span>
          <span className="truncate">4. Phân tích của AI Agent</span>
        </h2>
        {room && (
          <span className="text-[11px] text-[#0F5F4A] bg-[#E6F4EE] border border-[#0F5F4A]/15 font-bold px-2.5 py-0.5 rounded-full whitespace-nowrap shrink-0">
            Phòng #{room.rank}
          </span>
        )}
      </div>

      {!room ? (
        <div className="flex-1 p-5 overflow-y-auto bg-[#FAF8F4]/55 flex flex-col items-center justify-center text-center">
          <div className="w-12 h-12 rounded-2xl bg-[#E6F4EE] border border-[#0F5F4A]/20 flex items-center justify-center text-[#0F5F4A] mb-3 shadow-2xs">
            <span className="material-symbols-outlined text-[24px]">psychology</span>
          </div>
          <h3 className="text-sm font-bold text-[#121E1A] mb-1">
            Chưa chọn phòng trọ
          </h3>
          <p className="text-xs text-[#4A5550] max-w-[280px] leading-relaxed">
            Bấm vào bất kỳ phòng nào trong danh sách hoặc trên bản đồ để xem chi tiết điểm Rerank đa tiêu chí, địa chỉ và thông số phòng.
          </p>
        </div>
      ) : (
        <div className="flex-1 p-3.5 overflow-y-auto space-y-3 text-xs bg-[#FAF8F4]/55">
          {/* Detailed Room Header Card */}
          <div className="bg-white rounded-xl p-3.5 border border-[#E8E4DC] shadow-2xs space-y-2.5">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-start gap-2 min-w-0">
                <span
                  className={`inline-flex items-center justify-center gap-0.5 px-2 py-0.5 rounded-full text-[10.5px] font-bold shrink-0 mt-0.5 ${room.rank === 1
                      ? "bg-[#0F5F4A] text-white"
                      : "bg-[#E6F4EE] text-[#0F5F4A] border border-[#0F5F4A]/20"
                    }`}
                >
                  {room.rank === 1 && (
                    <span className="material-symbols-outlined text-[12px]">workspace_premium</span>
                  )}
                  <span>#{room.rank}</span>
                </span>
                <span className="leading-snug text-[#121E1A] font-bold text-[13px]">
                  {room.title}
                </span>
              </div>
              <span className="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-[#E6F4EE] text-[#0F5F4A] border border-[#0F5F4A]/20 shrink-0 whitespace-nowrap">
                Độ hợp: {(room.matchScore * 100).toFixed(1)}%
              </span>
            </div>

            {/* Full Street Address */}
            <div className="flex items-start gap-1.5 text-[11.5px] text-[#4A5550] bg-[#FAF8F4] px-2.5 py-1.5 rounded-lg border border-[#E8E4DC]">
              <span className="material-symbols-outlined text-[15px] text-[#0F5F4A] shrink-0 mt-0.5">
                location_on
              </span>
              <div>
                <span className="font-semibold text-[#121E1A]">Địa chỉ: </span>
                <span>{room.address}</span>
              </div>
            </div>

            {/* Price, Distance, Tags & Link */}
            <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5 text-[11px] text-[#3F4944]">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span>
                  <strong>Giá thuê:</strong>{" "}
                  <span className="text-[#0F5F4A] font-extrabold text-[12px]">{room.price}</span>
                </span>
                <span>•</span>
                <span>
                  <strong>Vị trí / Khoảng cách:</strong>{" "}
                  <span
                    className="font-semibold text-[#0F172A]"
                    title={
                      room.distance_source === "road"
                        ? "Khoảng cách đường bộ ước tính"
                        : undefined
                    }
                  >
                    {/^\d/.test(room.distance) ? `~ ${room.distance}` : room.distance}
                  </span>
                </span>
              </div>
            </div>

            {/* Tags */}
            {room.tags && room.tags.length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-0.5">
                {room.tags.map((tag, idx) => (
                  <span
                    key={idx}
                    className="px-2 py-0.5 rounded-md bg-[#E6F4EE]/70 text-[#0F5F4A] text-[10px] font-semibold border border-[#0F5F4A]/15"
                  >
                    {tag}
                  </span>
                ))}
              </div>
            )}

            {/* Rerank Explain Match Breakdown Bars */}
            {explainBreakdown && explainBreakdown.factors.length > 0 && (
              <div className="pt-2 border-t border-[#F1F5F9] space-y-1.5">
                <div className="flex items-center justify-between text-[10.5px] font-bold text-[#334155]">
                  <span className="flex items-center gap-1">
                    <span className="material-symbols-outlined text-[14px] text-[#0F5F4A]">
                      equalizer
                    </span>
                    <span>Đánh giá độ phù hợp theo tiêu chí:</span>
                  </span>
                  <span className="text-[9.5px] font-normal text-[#64748B]">
                    Độ phù hợp (Mức ưu tiên)
                  </span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                  {explainBreakdown.factors.map((f, idx) => {
                    const isOddLast =
                      explainBreakdown.factors.length % 2 === 1 &&
                      idx === explainBreakdown.factors.length - 1;
                    return (
                      <div
                        key={f.key}
                        className={`bg-[#FAF8F4] border border-[#E8E4DC] rounded-lg px-2.5 py-2 space-y-1 ${isOddLast ? "sm:col-span-2" : ""
                          }`}
                      >
                        <div className="flex items-center justify-between text-[11px] gap-2">
                          <span className="font-semibold text-[#121E1A] truncate">{f.label}</span>
                          <span className="font-bold text-[#0F5F4A] shrink-0">
                            {f.fitPct}%{" "}
                            <span className="text-[10px] font-normal text-[#6F7974]">
                              (ưu tiên {f.weightPct}%)
                            </span>
                          </span>
                        </div>
                        <div className="w-full h-1.5 bg-[#E8E4DC] rounded-full overflow-hidden">
                          <div
                            className={`h-full rounded-full ${f.fitPct >= 70
                                ? "bg-[#0F5F4A]"
                                : f.fitPct >= 45
                                  ? "bg-[#E88C38]"
                                  : "bg-[#DC2626]"
                              }`}
                            style={{ width: `${Math.max(6, Math.min(100, f.fitPct))}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}