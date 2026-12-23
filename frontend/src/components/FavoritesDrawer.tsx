"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useFavorites } from "@/context/FavoritesContext";
import { DEFAULT_PROPERTY_IMAGE } from "@/lib/constants/property";

export default function FavoritesDrawer() {
  const {
    favorites,
    isDrawerOpen,
    closeDrawer,
    removeFavorite,
    clearFavorites,
  } = useFavorites();
  const [confirmClearAll, setConfirmClearAll] = useState(false);

  const handleClose = () => {
    setConfirmClearAll(false);
    closeDrawer();
  };

  // Đóng drawer bằng phím Escape và khóa cuộn nền khi drawer đang mở
  useEffect(() => {
    if (!isDrawerOpen) return;

    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setConfirmClearAll(false);
        closeDrawer();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [isDrawerOpen, closeDrawer]);

  if (!isDrawerOpen) return null;

  return (
    <div
      className="fixed inset-0 z-[70] flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-label="Danh sách phòng trọ yêu thích"
    >
      {/* Backdrop */}
      <button
        type="button"
        aria-label="Đóng danh sách yêu thích"
        onClick={handleClose}
        className="fixed inset-0 bg-[#121E1A]/40 backdrop-blur-[2px] transition-opacity cursor-default"
      />

      {/* Drawer panel */}
      <aside className="relative z-10 flex h-full w-full max-w-[420px] flex-col bg-[#FAF8F4] border-l border-[#D8E4DF] shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between gap-3 px-5 py-4 bg-white border-b border-[#E8E4DC] shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-[#E6F4EE] text-[#0F5F4A] flex items-center justify-center shrink-0">
              <span className="material-symbols-outlined material-symbols-filled text-[20px]">
                bookmark
              </span>
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h2 className="font-['Plus_Jakarta_Sans'] font-extrabold text-base text-[#121E1A] truncate">
                  Phòng trọ yêu thích
                </h2>
                <span className="px-2 py-0.5 rounded-full bg-[#E6F4EE] text-[#0F5F4A] text-[11px] font-bold shrink-0">
                  {favorites.length}
                </span>
              </div>
              <p className="text-[11px] text-[#6F7974]">
                Lưu tự động trên trình duyệt của bạn
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={handleClose}
            aria-label="Đóng ngăn phòng yêu thích"
            className="w-9 h-9 rounded-full border border-[#E8E4DC] bg-white text-[#4A5550] hover:text-[#0F5F4A] hover:border-[#0F5F4A] hover:bg-[#E6F4EE]/40 flex items-center justify-center transition-colors shrink-0"
          >
            <span className="material-symbols-outlined text-[20px]">close</span>
          </button>
        </div>

        {/* Sub-toolbar xóa tất cả */}
        {favorites.length > 0 && (
          <div className="flex items-center justify-between gap-2 px-5 py-2.5 bg-[#F5F2EB] border-b border-[#E8E4DC] shrink-0">
            <span className="text-xs font-medium text-[#4A5550]">
              Đã lưu <strong className="text-[#121E1A]">{favorites.length}</strong> phòng
            </span>

            {confirmClearAll ? (
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => {
                    clearFavorites();
                    setConfirmClearAll(false);
                  }}
                  className="px-2.5 py-1 rounded-full bg-[#DC2626] hover:bg-[#B91C1C] text-white text-[11px] font-bold transition-colors"
                >
                  Xác nhận xóa?
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmClearAll(false)}
                  className="px-2.5 py-1 rounded-full bg-white border border-[#D8E4DF] text-[#4A5550] hover:text-[#121E1A] text-[11px] font-semibold transition-colors"
                >
                  Hủy
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setConfirmClearAll(true)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold text-[#DC2626] hover:bg-red-50 transition-colors"
              >
                <span className="material-symbols-outlined text-[15px]">delete_sweep</span>
                <span>Xóa tất cả</span>
              </button>
            )}
          </div>
        )}

        {/* Body */}
        {favorites.length > 0 ? (
          <div className="flex-1 overflow-y-auto p-4 space-y-3">
            {favorites.map((item) => (
              <article
                key={item.id}
                className="bg-white rounded-2xl border border-[#D8E4DF] p-3 shadow-xs hover:shadow-md transition-shadow"
              >
                <div className="flex gap-3">
                  <Link
                    href={`/phong-tro/${item.id}`}
                    onClick={handleClose}
                    className="w-24 h-20 rounded-xl overflow-hidden bg-[#F5F2EB] border border-[#E8E4DC] shrink-0 block"
                  >
                    <img
                      src={item.image || DEFAULT_PROPERTY_IMAGE}
                      alt={item.title}
                      onError={(event) => {
                        event.currentTarget.src = DEFAULT_PROPERTY_IMAGE;
                      }}
                      className="w-full h-full object-cover"
                    />
                  </Link>

                  <div className="flex-1 min-w-0 flex flex-col justify-between">
                    <div>
                      <Link
                        href={`/phong-tro/${item.id}`}
                        onClick={handleClose}
                        className="font-['Plus_Jakarta_Sans'] font-bold text-[13px] text-[#121E1A] line-clamp-2 leading-snug hover:text-[#0F5F4A] transition-colors"
                        title={item.title}
                      >
                        {item.title}
                      </Link>

                      <div className="flex items-baseline gap-1.5 mt-1 min-w-0">
                        <span className="text-[14px] font-extrabold text-[#FF6B4A] shrink-0">
                          {item.price || "Liên hệ"}
                          {item.price && !/liên hệ|thỏa thuận/i.test(item.price) && (
                            <span className="text-[10.5px] font-medium text-[#6F7974]">/tháng</span>
                          )}
                        </span>
                        {item.area && (
                          <>
                            <span className="text-[#D8E4DF]">·</span>
                            <span className="text-[11px] font-semibold text-[#4A5550] shrink-0">
                              {item.area}
                            </span>
                          </>
                        )}
                      </div>

                      {item.location && (
                        <p className="text-[11px] text-[#4A5550] truncate mt-0.5 flex items-center gap-1">
                          <span className="material-symbols-outlined text-[13px] text-[#0F5F4A] shrink-0">
                            location_on
                          </span>
                          <span className="truncate">{item.location}</span>
                        </p>
                      )}
                    </div>
                  </div>
                </div>

                <div className="mt-2.5 pt-2 border-t border-[#F5F2EB] flex items-center justify-between gap-2">
                  <Link
                    href={`/phong-tro/${item.id}`}
                    onClick={handleClose}
                    className="inline-flex items-center gap-1 px-3 py-1 rounded-full bg-[#0F5F4A] hover:bg-[#0B4A39] text-white text-[11px] font-bold transition-colors"
                  >
                    <span>Xem chi tiết</span>
                    <span className="material-symbols-outlined text-[14px]">arrow_forward</span>
                  </Link>

                  <button
                    type="button"
                    onClick={() => removeFavorite(item.id)}
                    aria-label={`Xóa ${item.title} khỏi yêu thích`}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full border border-[#E8E4DC] text-[#4A5550] hover:text-[#DC2626] hover:border-red-200 hover:bg-red-50 text-[11px] font-semibold transition-colors"
                  >
                    <span className="material-symbols-outlined text-[15px]">delete_outline</span>
                    <span>Xóa</span>
                  </button>
                </div>
              </article>
            ))}
          </div>
        ) : (
          <div className="flex-1 flex flex-col items-center justify-center text-center p-8">
            <div className="w-16 h-16 rounded-2xl bg-[#E6F4EE] border border-[#0F5F4A]/15 text-[#0F5F4A] flex items-center justify-center mb-4 shadow-2xs">
              <span className="material-symbols-outlined text-[32px]">bookmark_add</span>
            </div>
            <h3 className="font-['Plus_Jakarta_Sans'] font-bold text-base text-[#121E1A] mb-1.5">
              Chưa có phòng nào được lưu
            </h3>
            <p className="text-xs text-[#4A5550] leading-relaxed max-w-[260px] mb-5">
              Nhấn biểu tượng lưu trên thẻ phòng trọ hoặc trang chi tiết để gom các phòng ưng ý vào đây xem lại bất cứ lúc nào.
            </p>
            <div className="flex flex-col sm:flex-row items-center gap-2.5 w-full max-w-[280px]">
              <Link
                href="/tim-kiem"
                onClick={handleClose}
                className="w-full sm:flex-1 inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-xl bg-[#0F5F4A] hover:bg-[#0B4A39] text-white text-xs font-bold transition-colors shadow-xs"
              >
                <span className="material-symbols-outlined text-[16px]">search</span>
                <span>Tìm phòng</span>
              </Link>
              <Link
                href="/tim-kiem-ai"
                onClick={handleClose}
                className="w-full sm:flex-1 inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-xl bg-white hover:bg-[#E6F4EE]/50 border border-[#D8E4DF] text-[#0F5F4A] text-xs font-bold transition-colors"
              >
                <span className="material-symbols-outlined text-[16px]">auto_awesome</span>
                <span>Tìm với AI</span>
              </Link>
            </div>
          </div>
        )}
      </aside>
    </div>
  );
}
