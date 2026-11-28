import type { AmenityCategory, AmenityDisplay } from "@/lib/utils/amenities";

interface AmenitiesGridProps {
  amenities: AmenityDisplay[];
}

const CATEGORY_SECTIONS: { key: AmenityCategory; title: string }[] = [
  { key: "core", title: "Tiện ích phòng" },
  { key: "lifestyle", title: "Quy định & Lối sống" },
  { key: "safety", title: "An ninh & An toàn" },
];

export default function AmenitiesGrid({ amenities }: AmenitiesGridProps) {
  return (
    <div className="bg-white rounded-2xl p-6 border border-[#E8E4DC] shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
        <h2 className="font-['Plus_Jakarta_Sans'] font-bold text-lg text-[#121E1A]">
          Tiện ích & Trang thiết bị
        </h2>
        {amenities.length > 0 && (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#E6F4EE] px-3 py-1 text-xs font-semibold text-[#0F5F4A]">
            <span className="material-symbols-outlined text-[15px]">check_circle</span>
            {amenities.length} tiện ích
          </span>
        )}
      </div>

      {amenities.length === 0 ? (
        <div className="flex items-center gap-2.5 p-3 rounded-xl bg-[#FAF8F4] border border-[#E8E4DC] w-fit">
          <span className="material-symbols-outlined text-gray-400 text-[20px]">block</span>
          <span className="text-xs font-semibold text-gray-500">Không có tiện nghi</span>
        </div>
      ) : (
        <div className="space-y-4">
          {CATEGORY_SECTIONS.map((section) => {
            const items = amenities.filter((item) => item.category === section.key);
            if (items.length === 0) return null;

            return (
              <div key={section.key}>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-gray-500 mb-2.5">
                  {section.title}
                </h3>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                  {items.map((amenity) => (
                    <div
                      key={amenity.key}
                      className="flex items-center gap-2.5 p-3 rounded-xl bg-[#FAF8F4] border border-[#E8E4DC]"
                    >
                      <span className="material-symbols-outlined text-[#0F5F4A] text-[20px] shrink-0">
                        {amenity.icon}
                      </span>
                      <span className="text-xs font-semibold text-gray-800 truncate" title={amenity.label}>
                        {amenity.label}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}