"use client";

import type { RoomResultSnapshot } from "@/app/tim-kiem-ai/types";

interface RoomSnapshotCardProps {
  snapshot: RoomResultSnapshot;
  isActive: boolean;
  onSelect: () => void;
}

export default function RoomSnapshotCard({
  snapshot,
  isActive,
  onSelect,
}: RoomSnapshotCardProps) {
  const coverImage = snapshot.rooms[0]?.image;
  const displaySubtitle = snapshot.subtitle || snapshot.rooms[0]?.title;

  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={isActive}
      className={`group w-full rounded-xl border p-2.5 sm:p-3 text-left transition-all flex items-center gap-3 cursor-pointer ${
        isActive
          ? "bg-[#E6F4EE]/75 border-[#0F5F4A] ring-2 ring-[#0F5F4A]/15 shadow-xs"
          : "bg-[#FAF8F4] border-[#D8E4DF] hover:border-[#0F5F4A] hover:bg-white hover:shadow-xs"
      }`}
    >
      {/* Thumbnail Top 1 + badge số lượt */}
      <div className="relative w-11 h-11 rounded-lg overflow-hidden shrink-0 bg-[#E6F4EE] border border-[#D8E4DF] flex items-center justify-center">
        {coverImage ? (
          <img
            src={coverImage}
            alt={snapshot.title}
            className="w-full h-full object-cover"
          />
        ) : (
          <span className="material-symbols-outlined text-[20px] text-[#0F5F4A]">
            apartment
          </span>
        )}
        <span
          className={`absolute bottom-0.5 right-0.5 px-1 rounded text-[9px] font-bold leading-[14px] shadow-2xs ${
            isActive
              ? "bg-[#0F5F4A] text-white"
              : "bg-[#121E1A]/75 text-white"
          }`}
        >
          #{snapshot.turnNumber}
        </span>
      </div>

      {/* Metadata & Title */}
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-1.5 text-[10px] font-semibold text-[#6F7974] leading-none mb-1 flex-wrap">
          <span className="inline-flex items-center gap-0.5 text-[#0F5F4A]">
            <span className="material-symbols-outlined text-[12px]">layers</span>
            <span>Dữ liệu đính kèm</span>
          </span>
          <span>·</span>
          <span>{snapshot.totalRooms} phòng</span>
          {snapshot.totalPages > 1 && (
            <>
              <span>·</span>
              <span>
                Trang {snapshot.currentPage}/{snapshot.totalPages}
              </span>
            </>
          )}
        </div>

        <p
          className="text-[12.5px] font-bold text-[#121E1A] line-clamp-1 leading-snug"
          title={snapshot.title}
        >
          {snapshot.title}
        </p>

        {displaySubtitle && (
          <p
            className="text-[11px] text-[#4A5550] line-clamp-1 leading-snug mt-0.5"
            title={displaySubtitle}
          >
            {displaySubtitle}
          </p>
        )}
      </div>

      {/* Action Pill */}
      <span
        className={`shrink-0 inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10.5px] font-bold transition-colors whitespace-nowrap ${
          isActive
            ? "bg-[#0F5F4A] text-white"
            : "bg-white border border-[#D8E4DF] text-[#0F5F4A] group-hover:bg-[#0F5F4A] group-hover:text-white group-hover:border-[#0F5F4A]"
        }`}
      >
        <span className="material-symbols-outlined text-[13px]">
          {isActive ? "visibility" : "chevron_right"}
        </span>
        <span>{isActive ? "Đang xem" : "Xem lại"}</span>
      </span>
    </button>
  );
}
