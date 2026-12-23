"use client";

import Link from "next/link";
import { useFavorites } from "@/context/FavoritesContext";
import { toFavoriteFromListingCard } from "@/lib/storage/favorites";
import type { ListingCardData } from "@/types";

interface ListingCardProps {
  item: ListingCardData;
}

export default function ListingCard({ item }: ListingCardProps) {
  const { isFavorite, isHydrated, toggleFavorite } = useFavorites();
  const saved = isHydrated && isFavorite(item.id);

  const handleToggleFavorite = (event: React.MouseEvent<HTMLButtonElement>) => {
    event.preventDefault();
    event.stopPropagation();
    toggleFavorite(toFavoriteFromListingCard(item));
  };

  return (
    <Link
      href={`/phong-tro/${item.id}`}
      className="bg-white rounded-2xl p-3 border border-[#E8E4DC] shadow-xs hover:shadow-md hover:-translate-y-1 transition-all group flex flex-col min-w-0"
    >
      <div className="relative aspect-[4/3] rounded-xl overflow-hidden bg-gray-100 mb-3">
        <img
          src={item.image}
          alt={item.title}
          className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
        />
        <span className="absolute top-2.5 left-2.5 bg-white/95 px-3 py-1 rounded-full text-[11px] font-semibold shadow-xs">
          {item.badge}
        </span>
        <button
          type="button"
          onClick={handleToggleFavorite}
          aria-label={saved ? `Bỏ lưu ${item.title}` : `Lưu ${item.title}`}
          aria-pressed={saved}
          title={saved ? "Bỏ khỏi yêu thích" : "Lưu vào yêu thích"}
          className={`absolute top-2.5 right-2.5 w-8 h-8 rounded-full flex items-center justify-center shadow-xs cursor-pointer transition-colors ${
            saved
              ? "bg-[#0F5F4A] text-white hover:bg-[#0B4A39]"
              : "bg-white/90 text-gray-600 hover:text-[#0F5F4A] hover:bg-white"
          }`}
        >
          <span
            className={`material-symbols-outlined text-[18px] ${
              saved ? "material-symbols-filled" : ""
            }`}
          >
            bookmark
          </span>
        </button>
        <div className="absolute bottom-2.5 left-2.5 bg-[#0F5F4A] text-white px-2 py-1.5 rounded-full text-[10px] font-bold shadow-xs">
          {item.source}
        </div>
      </div>

      <div className="flex-1 flex flex-col justify-between min-w-0">
        <div>
          <div className="flex items-center justify-between text-xs text-gray-500 mb-1">
            <span className="inline-flex items-center gap-1 text-[11px] text-gray-400">
              <span className="material-symbols-outlined text-[14px]">schedule</span>
              {item.time}
            </span>
          </div>
          <h3 className="font-['Plus_Jakarta_Sans'] font-bold text-base text-[#121E1A] line-clamp-2 group-hover:text-[#0F5F4A] transition-colors">
            {item.title}
          </h3>
          <p className="text-xs text-gray-600 flex items-center gap-1 mt-1.5 line-clamp-1">
            <span className="material-symbols-outlined text-[14px] text-[#0F5F4A] shrink-0">location_on</span>
            <span className="truncate">{item.location}</span>
          </p>
        </div>

        <div className="mt-4 pt-3 border-t border-gray-100 flex items-center justify-between gap-2">
          <div className="flex items-baseline gap-1.5 min-w-0">
            <span className="font-['Plus_Jakarta_Sans'] text-base sm:text-lg font-extrabold text-[#FF6B4A] shrink-0">
              {item.price}<span className="text-xs font-normal text-gray-500">/tháng</span>
            </span>
            {item.area && (
              <>
                <span className="text-gray-300 font-light">·</span>
                <span className="text-xs sm:text-sm font-bold text-[#121E1A]/80 shrink-0">
                  {item.area}
                </span>
              </>
            )}
          </div>
          <span className="text-xs text-[#0F5F4A] font-bold group-hover:translate-x-0.5 transition-transform shrink-0 whitespace-nowrap">
            Xem chi tiết →
          </span>
        </div>
      </div>
    </Link>
  );
}