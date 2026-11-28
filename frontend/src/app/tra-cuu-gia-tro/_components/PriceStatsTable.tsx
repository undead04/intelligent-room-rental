import Link from "next/link";
import PriceStatsSkeleton from "@/components/skeleton/PriceStatsSkeleton";
import type { PriceStatRow } from "@/lib/utils/priceStats";

interface PriceStatsTableProps {
  rows: PriceStatRow[];
  cityId: number | undefined;
  districtId: number | undefined;
  isLoading: boolean;
  onSelectDistrict: (districtId: number | undefined) => void;
}

export default function PriceStatsTable({
  rows,
  districtId,
  isLoading,
  onSelectDistrict,
  cityId,
}: PriceStatsTableProps) {
  return (
    <div className="bg-white rounded-2xl border border-[#E8E4DC] shadow-xs overflow-hidden mb-10">
      <div className="p-5 border-b border-gray-100 flex items-center justify-between">
        <div>
          <h2 className="font-['Plus_Jakarta_Sans'] font-bold text-lg text-[#121E1A]">
            Bảng giá thuê bình quân theo từng {districtId ? "Phường / Xã" : "Quận / Khu vực"}
          </h2>
          {districtId && (
            <button
              type="button"
              onClick={() => onSelectDistrict(undefined)}
              className="mt-1 inline-flex items-center gap-1 text-xs font-semibold text-[#0F5F4A] hover:underline"
            >
              <span className="material-symbols-outlined text-[14px]">arrow_back</span>
              Quay lại danh sách quận
            </button>
          )}
        </div>
        <span className="text-xs text-gray-500">Đơn vị: VNĐ / tháng</span>
      </div>

      {isLoading ? (
        <PriceStatsSkeleton />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#FAF8F4] border-b border-[#E8E4DC] text-gray-600 font-bold uppercase tracking-wider">
              <tr>
                <th className="py-3.5 px-6">{districtId ? "Phường / Xã" : "Quận / Huyện"}</th>
                <th className="py-3.5 px-6">Giá trung bình</th>
                <th className="py-3.5 px-6">Khoảng giá phổ biến</th>
                <th className="py-3.5 px-6">Biến động (Tháng)</th>
                <th className="py-3.5 px-6">Số lượng phòng</th>
                <th className="py-3.5 px-6 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {rows.map((row) => (
                <tr key={row.name} className="hover:bg-[#FAF8F4]/80 transition-colors">
                  <td className="py-4 px-6 font-bold text-sm text-[#121E1A]">{row.name}</td>
                  <td className="py-4 px-6 font-extrabold text-sm text-[#0F5F4A]">{row.avgPrice}</td>
                  <td className="py-4 px-6 text-gray-600">{row.range}</td>
                  <td className="py-4 px-6">
                    <span
                      className={`inline-flex items-center gap-1 font-bold ${row.status === "up" ? "text-red-500" : "text-emerald-600"
                        }`}
                    >
                      {row.status === "up" ? "▲" : "▼"} {row.trend}
                    </span>
                  </td>
                  <td className="py-4 px-6 text-gray-600">{row.total} phòng</td>
                  <td className="py-4 px-6 text-right">
                    {districtId ? (
                      <Link
                        href={`/tim-kiem?${new URLSearchParams({
                          ...(cityId ? { city_id: String(cityId) } : {}),
                          district_id: String(districtId),
                          ward_id: String(row.id),
                        }).toString()}`}
                        title={`Tìm phòng tại ${row.name}`}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-[#DCECE4] bg-white text-[#0F5F4A] font-semibold shadow-2xs hover:bg-[#0F5F4A] hover:text-white hover:border-[#0F5F4A] transition-all group"
                      >
                        <span className="material-symbols-outlined text-[16px]">search</span>
                      </Link>
                    ) : (
                      <div className="inline-flex items-center justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => onSelectDistrict(row.id)}
                          title={`Xem chi tiết các phường/xã thuộc ${row.name}`}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-[#DCECE4] bg-white text-[#0F5F4A] font-semibold shadow-2xs hover:bg-[#0F5F4A] hover:text-white hover:border-[#0F5F4A] transition-all group cursor-pointer"
                        >
                          <span className="material-symbols-outlined text-[16px]">layers</span>

                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}