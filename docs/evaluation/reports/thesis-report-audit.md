# 📋 Báo Cáo Rà Soát Đối Chiếu Khóa Luận Tốt Nghiệp với Mã Nguồn (Homigo)

> **Tài liệu đối chiếu:** [`Bao_Cao_Do_An_Tot_Nghiep_UIT.md`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md) (1.646 dòng)
> **Kho mã nguồn:** `c:/UIT/Lab/Đồ Án tốt nghiệp`
> **Ngày rà soát:** 2026-12-26
> **Mục đích:** Tổng hợp toàn bộ các điểm sai lệch, thiếu sót, số liệu lạc hậu trong bản thảo báo cáo so với mã nguồn và dữ liệu thực tế hiện hành, kèm dẫn chứng dòng code cụ thể để dễ đối chiếu và chỉnh sửa trước khi nộp / bảo vệ.

---

## Phần 1 — Tổng Quan & Bảng Chỉ Mục Nhanh (Checklist Đối Chiếu)

### Tóm tắt kết quả rà soát

- **Phần lớn nội dung cốt lõi viết đúng và sát code:** Kiến trúc 8 nút LangGraph, Dynamic MCDM v2, Hybrid Search 70/30 + RRF (`k=60`) + `f_unaccent` + Haversine 2 lớp, 32 cột `listings` / 7 bảng PostgreSQL, 17 thuộc tính tam phân + `is_evidence_valid()` 3 lớp, các số liệu thực nghiệm chính (`ML v2`, `40 Benchmark Queries`, `Ablation E2E`, `AI Agent 3 tầng`, `15.553` dòng `staging.db`), 22/22 tài liệu tham khảo và các lệnh CLI Phụ lục A.
- **Số vấn đề cần xử lý:**
  - **13 sai lệch NGHIÊM TRỌNG** so với mã nguồn & dữ liệu thực tế (Phần 2).
  - **4 nhóm sai lệch TRUNG BÌNH / số liệu lạc hậu / chi tiết kỹ thuật** (Phần 3).
  - **2 lỗi nhỏ trong mã nguồn Frontend** đã được sửa trực tiếp và kiểm chứng pass test (Phần 4).

### Bảng chỉ mục nhanh (Checklist)

| STT | Mức độ | Vị trí trong báo cáo | Vấn đề chính | Đã sửa |
| :-: | :--- | :--- | :--- | :-: |
| 1 | 🔴 Nghiêm trọng | L923, FR-F01 (L985), Bảng 3.4 (L1047), Bảng 4.1 (L1231), L1259, Mục 4.4 (L1488) | Không cài `leaflet`/`react-leaflet`; `/tim-kiem` không có bản đồ & không gọi Hybrid Search 70/30 (tự mâu thuẫn với L1472). | [ ] |
| 2 | 🔴 Nghiêm trọng | Mục 1.3.2 (L567), Bảng 3.1 (L945), Bảng 3.5 (L1055), Bảng 3.7 (L1141) | `phongtro123.py` chỉ là stub 21 dòng; 100% (`15.553/15.553`) bản ghi `staging.db` đều từ `nhatot`. | [ ] |
| 3 | 🔴 Nghiêm trọng | Bảng 3.6 (L1107) | Sai tên tool (`search_listings_hybrid`, `get_nearby_locations`) & cơ chế `retrieval_node`; thiếu 2 chế độ bán kính thích ứng. | [ ] |
| 4 | 🔴 Nghiêm trọng | Mục 5.3 #4 (L1556), Mục 5.4 #2 (L1566) | Phủ nhận tính năng OSRM Road Distance đã hiện thực, bật mặc định và đạt 24/24 test eval. | [ ] |
| 5 | 🔴 Nghiêm trọng | Mục 3.1.3 (L999), Bảng 4.1 (L1226) | Sai tên & chức năng 2/3 Middleware Backend (`SecurityHeadersMiddleware`, `LoggingMiddleware`). | [ ] |
| 6 | 🔴 Nghiêm trọng | Bảng 3.3 UC-02 (L1035–L1037), Mục 4.4 (L1500) | Mô tả sai luồng runtime `PriceEvaluator`/`InputGuard` trên `/tra-cuu-gia-tro`; API giá không có `P25/P50/P75`. | [ ] |
| 7 | 🔴 Nghiêm trọng | Bảng 3.9 (L1203–L1204) | Sai tên & số lượng cột của 2 bảng SQLite WAL (`sessions`: 4 cột; `geocode_cache`: 6 cột). | [ ] |
| 8 | 🔴 Nghiêm trọng | Mục 2.5 (L919), Bảng 3.1 (L944), FR-B04 (L971), Bảng 4.1 (L1228) | Chỉ nêu Geoapify, bỏ sót Google Places API (New) làm provider chính & DB Centroid Fallback (chuỗi 4 tầng). | [ ] |
| 9 | 🔴 Nghiêm trọng | L1173, Bảng 3.8 (L1188–L1189) | Hai chỉ mục `idx_listings_is_active` và `idx_listings_active_composite` không tồn tại trong SQL migrations. | [ ] |
| 10 | 🔴 Nghiêm trọng | Mục 4.3.1 (L1336) | Sai tỷ lệ chia tập ML v2 (`70/15/15` vs thực tế `85/15` Holdout và `cal_frac=0.20` nội bộ). | [ ] |
| 11 | 🔴 Nghiêm trọng | L1254, L1268, L757, Bảng 3.8 (L1183), Bảng 3.7 (L1143) | Đường dẫn `intelligence/decision.py` không tồn tại; sai vị trí `_CONCEPT_TAGS`; sai cơ chế `content_hash` & `listings.title`. | [ ] |
| 12 | 🔴 Nghiêm trọng | L53, Bảng 4.10 (L1478–L1482), Bảng 5.1 (L1536), Mục 5.3 (L1558) | Bảng 4.10 trống hoàn toàn nhưng Lời cam đoan, Bảng 5.1 và Mục 5.3 khẳng định đã khảo sát người dùng thật. | [ ] |
| 13 | 🔴 Nghiêm trọng | Mục 2.5 (L921), Bảng 5.1 MT-01 (L1532) | Dẫn chiếu "treo" benchmark tốc độ `async_verify` (`12–15s/100 tin`, 10×) không tồn tại ở Chương 4. | [ ] |
| 14 | 🟡 Trung bình | Mục 2.4.3 (L895) | `LLM Critic` (`enable_critic`) thực tế tắt mặc định (`False`) ở Production. | [ ] |
| 15 | 🟡 Trung bình | Mục 3.3 (L1071), Mục 3.1.3 (L995), FR-F04 (L991) | Dùng `httpx.Client` đồng bộ (không phải `AsyncClient`); Linear Backoff (không phải Exponential); không khóa nút xem tin gốc. | [ ] |
| 16 | 🟡 Trung bình | Bảng 4.3 (L1323–L1330), Phụ lục A (L1624–L1630), tổng thể | Số test lạc hậu (`879` vs `921` Python + `23` Node = `944`); bỏ sót Multi-Anchor/Corridor & BYOK; kiểm tra tên `gemini-3.5-flash-lite`. | [ ] |
| 17 | 🟡 Trung bình | Mục 2.3.1 (L824), Mục 2.3.2 (L829, L831–L847) | Chi tiết công thức SpatialTE IDW, 2 BallTree, `shift_k` trong Mondrian CQR và thứ tự nhân Duan's Smearing lệch nhẹ so với code. | [ ] |

---

## Phần 2 — Chi Tiết 13 Sai Lệch NGHIÊM TRỌNG

### 1. Frontend không cài `leaflet` / `react-leaflet`; trang `/tim-kiem` không có bản đồ và không gọi Hybrid Search 70/30

- **Báo cáo viết tại:**
  - [`L923`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L923), [`FR-F01 L985`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L985), [`Bảng 3.4 L1047`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1047), [`Bảng 4.1 L1231`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1231), [`Cây thư mục L1259`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1259), [`Mục 4.4 L1488`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1488).
  - **Tự mâu thuẫn nội bộ:** Các mục trên khẳng định `/tim-kiem` dùng Hybrid Search 70/30 và bản đồ Leaflet, nhưng [`Mục 4.3.5 L1472`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1472) lại mô tả Phương án A (`/tim-kiem`) là *"Tìm kiếm từ khóa + bộ lọc SQL cơ bản"*.
- **Sự thật trong mã nguồn:**
  - Không hề cài đặt `leaflet` hay `react-leaflet`: [`frontend/package.json#L1-L26`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/frontend/package.json#L1-L26) chỉ có `next`, `react`, `react-dom`.
  - Trang `/tim-kiem` không có bản đồ: [`tim-kiem/page.tsx#L1-L151`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/frontend/src/app/tim-kiem/page.tsx#L1-L151) chỉ render `SearchToolbar`, `FilterModal`, lưới 4 cột `ListingCard` và `Pagination`.
  - Bản đồ thực tế trên Frontend:
    - Tại `/tim-kiem-ai`, [`RoomMapPanel.tsx#L32-L33`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/frontend/src/app/tim-kiem-ai/_components/RoomMapPanel.tsx#L32-L33) sử dụng **Custom SVG Radar (`viewBox="0 0 600 320"`)** kết hợp tab **Google Maps embed**.
    - Tại `/phong-tro/[id]`, [`LocationMap.tsx#L14-L42`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/frontend/src/components/LocationMap.tsx#L14-L42) nhúng `<iframe>` **Google Maps** (`https://www.google.com/maps?q=...&output=embed`).
  - Trang `/tim-kiem` **không gọi** Hybrid Search 70/30: [`useSearchResults.ts#L53-L81`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/frontend/src/app/tim-kiem/_hooks/useSearchResults.ts#L53-L81) gọi `listingsApi.list()` → `GET /api/v1/listings/` ([`client.ts#L105-L115`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/frontend/src/lib/api/client.ts#L105-L115)), backend thực thi lọc SQL `ILIKE` thông thường trong `ListingRepository.filtered_query()` ([`listing_repository.py#L101-L137`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/repositories/listing_repository.py#L101-L137)), không gọi `POST /api/v1/listings/vector-search`.
- **Gợi ý sửa trong báo cáo:**
  - Xóa `Leaflet / React-Leaflet` khỏi Mục 2.5, FR-F01, Bảng 3.4, Bảng 4.1, cây thư mục và Mục 4.4; thay bằng mô tả đúng: **Custom SVG Radar + Google Maps Embed** (ở `/tim-kiem-ai`) và **Google Maps `<iframe>`** (ở `/phong-tro/[id]`).
  - Sửa mô tả `/tim-kiem` thành *"Tìm kiếm từ khóa (SQL ILIKE) kết hợp bộ lọc đa chiều và phân trang"*, thống nhất hoàn toàn với Phương án A tại Mục 4.3.5.

---

### 2. Nguồn `phongtro123.com` chỉ là stub 21 dòng — 100% dữ liệu trong `staging.db` đều từ `nhatot`

- **Báo cáo viết tại:** [`Mục 1.3.2 L567`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L567) (*"thu thập từ hai nền tảng rao vặt phòng trọ lớn tại Việt Nam (nhatot.com và phongtro123.com) với tổng quy mô 15.553 bản ghi thô"*), [`Bảng 3.1 ACT-05 L945`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L945), [`Bảng 3.5 L1055`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1055), [`Bảng 3.7 L1141`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1141).
- **Sự thật trong mã nguồn & dữ liệu:**
  - [`crawler/spiders/phongtro123.py#L1-L21`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/spiders/phongtro123.py#L1-L21) chỉ là file khung (stub) 21 dòng: `crawl()` luôn `return 0`, `verify()` luôn `return {"checked": 0, "active": 0, "expired": 0}` với ghi chú *"Sẵn sàng cấu hình selectors"*.
  - Truy vấn trực tiếp `crawler/data/raw/staging.db` (`SELECT source, COUNT(*) FROM raw_listings GROUP BY source`) trả về **`[('nhatot', 15553)]`** — 100% tin thực nghiệm đến từ Nhà Tốt, 0 tin từ PhòngTrọ123.
- **Gợi ý sửa trong báo cáo:** Ghi rõ dữ liệu thực nghiệm 15.553 tin thô được thu thập từ **Nhà Tốt (`nhatot.com`)**; còn `PhongTro123Spider` được thiết kế sẵn dưới dạng lớp khung (stub) kế thừa `BaseSpider` để minh họa khả năng mở rộng đa nguồn.

---

### 3. Sai tên công cụ và cơ chế `RETRIEVAL_TOOLS` ở Bảng 3.6

- **Báo cáo viết tại:** [`Bảng 3.6 L1107`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1107) ghi `retrieval_node` được cấp `RETRIEVAL_TOOLS` gồm `search_listings_hybrid`, `get_nearby_locations` và bán kính thích ứng 2 pha (`3 → 5 → 7 km`).
- **Sự thật trong mã nguồn:**
  - [`ai-agent/tools/registry.py#L18-L32`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/tools/registry.py#L18-L32) khai báo `RETRIEVAL_TOOLS` chỉ chứa **đúng 1 tool tên là `search_rooms`**. Tên `search_listings_hybrid` không tồn tại trong mã nguồn (chỉ còn sót trong tài liệu cũ [`ai-agent-graph.md#L46`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/docs/architecture/modules/ai-agent-graph.md#L46)).
  - Trong thực thi, `retrieval_node` **không bind tool cho LLM** mà gọi trực tiếp hàm Python `deps.search_rooms()` tất định ([`retrieval.py#L281-L287`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/graph/nodes/retrieval.py#L281-L287)).
  - Bán kính thích ứng có **3 chế độ** tại [`ai-agent/core/config.py#L29-L34`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/core/config.py#L29-L34): điểm thường `3 → 5 → 7 km`, khu vực rộng `4 → 5 → 6.5 km`, hành lang/corridor `2 → 3 → 4 km`.
- **Gợi ý sửa trong báo cáo:** Cập nhật Bảng 3.6 thành `RETRIEVAL_TOOLS = [search_rooms]`, ghi rõ `retrieval_node` gọi hàm Python tất định (kèm bước làm giàu đường bộ `enrich_road_distance` qua OSRM), và bổ sung đủ 3 chế độ bán kính thích ứng.

---

### 4. Chương 5 phủ nhận tính năng OSRM Road Distance đã hiện thực sẵn

- **Báo cáo viết tại:** [`Mục 5.3 #4 L1556`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1556) và [`Mục 5.4 #2 L1566`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1566) nêu hệ thống mới chỉ tính khoảng cách đường chim bay Haversine và đề xuất tích hợp **OSRM** làm hướng phát triển tương lai.
- **Sự thật trong mã nguồn:**
  - Hệ thống **đã hiện thực và bật mặc định** tính năng khoảng cách & thời gian đường bộ tầng 2 qua **OSRM Table API**:
    - [`ai-agent/tools/routing_service.py#L1-L358`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/tools/routing_service.py#L1-L358) (`fetch_osrm_table`, `enrich_rooms_road_distance`, `_RouteCache`).
    - [`ai-agent/core/config.py#L72-L83`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/core/config.py#L72-L83) (`enable_road_distance: bool = Field(default=True)`).
    - Đã có bộ test [`test_road_distance.py`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/tests/test_road_distance.py) và báo cáo đánh giá `24/24` tại [`ai-agent/eval_results/location_v1/report.md#L1-L37`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/eval_results/location_v1/report.md#L1-L37) (`road_distance_two_stage: 5/5`, `grounding_with_road_distance: 3/3`).
- **Gợi ý sửa trong báo cáo:** Đưa **Two-stage Distance (Haversine tầng 1 + OSRM Table API tầng 2 cho Top K)** vào phần đóng góp/hiện thực (Chương 2–4); chuyển Hạn chế #4 và Hướng phát triển #2 sang giới hạn thực tế (OSRM public server có thể timeout/fallback về Haversine; chưa tính kẹt xe giờ cao điểm, vùng ngập nước hoặc Valhalla Isochrone).

---

### 5. Sai tên & chức năng 2/3 Middleware của Backend

- **Báo cáo viết tại:** [`Mục 3.1.3 L999`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L999) (`SecurityHeadersMiddleware`, `RateLimitMiddleware`) và [`Bảng 4.1 L1226`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1226) (`SecurityHeadersMiddleware`, `RateLimitMiddleware`, `LoggingMiddleware`).
- **Sự thật trong mã nguồn:**
  - `SecurityHeadersMiddleware` **không tồn tại**. File [`security_middleware.py#L31-L93`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/middleware/security_middleware.py#L31-L93) hiện thực **`SQLInjectionMiddleware`** (quét regex chống SQL Injection trên query/path, không gắn HTTP security headers).
  - `LoggingMiddleware` thực chất có tên là **`RequestLoggingMiddleware`** ([`logging_middleware.py#L11`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/middleware/logging_middleware.py#L11)).
  - Cả 3 middleware được đăng ký tại [`backend/app/main.py#L157-L176`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/main.py#L157-L176): `SQLInjectionMiddleware`, `RateLimitMiddleware`, `RequestLoggingMiddleware`.
- **Gợi ý sửa trong báo cáo:** Thay đúng tên lớp và chức năng thực tế tại Mục 3.1.3 và Bảng 4.1.

---

### 6. Bảng 3.3 (UC-02) mô tả sai luồng runtime của `PriceEvaluator`/`InputGuard` trên `/tra-cuu-gia-tro` VÀ API giá không có `P25/P50/P75`

- **Báo cáo viết tại:** [`Bảng 3.3 UC-02 L1035-L1037`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1035-L1037) (ghi kết quả gồm Min, P25, Trung vị P50, Trung bình, P75, Max và mô tả `PriceEvaluator` chạy `InputGuard`, `SpatialTE`, LightGBM+XGBoost+Mondrian CQR $[L, U]$ ngay khi người dùng mở trang `/tra-cuu-gia-tro`) và [`Mục 4.4 L1500`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1500) (*"bảng phân vị chi tiết"*).
- **Sự thật trong mã nguồn:**
  - `PriceEvaluator`, `rent_pipeline.joblib`, `guard.joblib` **không tồn tại trong luồng runtime của `backend/` hay `ai-agent/`** — chúng chỉ chạy **offline trong ETL của `crawler/`** ([`transform.py#L529-L530`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/etl/transform.py#L529-L530)) để tính sẵn cột `price_score` ghi vào PostgreSQL.
  - Trang [`/tra-cuu-gia-tro`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/frontend/src/app/tra-cuu-gia-tro/page.tsx#L1-L93) chỉ gọi `GET /api/v1/listings/price-stats`, không có form nhập thông số định giá và không hiển thị khoảng tin cậy $[L, U]$.
  - Cả `ListingRepository.price_aggregates()` ([`listing_repository.py#L221-L229`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/repositories/listing_repository.py#L221-L229)) lẫn `ListingService.get_price_stats()` ([`listing_service.py#L76-L246`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/services/listing_service.py#L76-L246)) chỉ trả về **`count`, `avg`, `min`, `max` và biến động `%` theo tháng** — hoàn toàn **không tính `P25`, `P50`, `P75`**.
- **Gợi ý sửa trong báo cáo:** Tách rõ 2 luồng: (a) `/tra-cuu-gia-tro` hiển thị thống kê tổng hợp `count / avg / min / max / biến động tháng` trên tin `is_active = True`; (b) `PriceEvaluator` + `InputGuard` + `SpatialTE` + Mondrian CQR chạy offline ở bước ETL (`crawler/etl/transform.py --eval-price`) để sinh `price_score` lưu sẵn trong PostgreSQL.

---

### 7. Sai cấu trúc cột của 2 bảng SQLite WAL (`sessions` và `geocode_cache`) ở Bảng 3.9

- **Báo cáo viết tại:** [`Bảng 3.9 L1203-L1204`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1203-L1204).
- **Sự thật trong mã nguồn:**
  - Bảng **`sessions`** trong báo cáo ghi 3 cột `(session_id, payload_json, updated_at)`. Thực tế tại [`session_store.py#L397`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/core/session_store.py#L397) bảng có **4 cột**:
    ```sql
    (session_id TEXT PRIMARY KEY, version INTEGER NOT NULL, last_active REAL NOT NULL, payload TEXT NOT NULL)
    ```
  - Bảng **`geocode_cache`** trong báo cáo ghi 3 cột `(query_key, payload_json, cached_at)`. Thực tế tại [`geocoder.py#L206-L215`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/services/geocoder.py#L206-L215) bảng có **6 cột**:
    ```sql
    (cache_key TEXT PRIMARY KEY, query_norm TEXT NOT NULL, hint_norm TEXT NOT NULL, payload_json TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL NOT NULL)
    ```
- **Gợi ý sửa trong báo cáo:** Cập nhật lại đúng tên cột và kiểu dữ liệu trong Bảng 3.9 (và đối chiếu Hình 3.6 ERD nếu có vẽ chi tiết cột).

---

### 8. Mô tả thiếu kiến trúc Geocoding 4 tầng — bỏ sót Google Places API (New) & DB Centroid Fallback

- **Báo cáo viết tại:** [`Mục 2.5 L919`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L919), [`Bảng 3.1 ACT-04 L944`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L944), [`FR-B04 L971`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L971), [`Bảng 4.1 L1228`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1228) chỉ mô tả Backend dùng **Geoapify Geocoding API** + SQLite cache.
- **Sự thật trong mã nguồn:** Hàm `resolve_location()` tại [`geocoder.py#L703-L790`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/services/geocoder.py#L703-L790) thực thi chuỗi dự phòng **4 tầng**:
  1. SQLite Cache `v5` (TTL 30 ngày = `2.592.000s`).
  2. **Google Places API (New) — Text Search** làm provider chính ([`geocoder.py#L469-L530`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/services/geocoder.py#L469-L530)).
  3. **Geoapify Geocoding API** làm fallback khi thiếu key hoặc không ra kết quả.
  4. **DB Listing Centroid Fallback** (`db_fallback`) khi cả 2 provider ngoài đều trượt.
- **Gợi ý sửa trong báo cáo:** Cập nhật đủ 4 tầng trên tại Mục 2.5, Bảng 3.1 (ACT-04), FR-B04 và Bảng 4.1.

---

### 9. Hai chỉ mục PostgreSQL trong Bảng 3.8 không tồn tại trong SQL migrations

- **Báo cáo viết tại:** [`L1173`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1173) và [`Bảng 3.8 L1188-L1189`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1188-L1189) khẳng định có **5 chỉ mục chuyên dụng khai báo qua SQL migrations**, gồm `idx_listings_is_active` và Partial B-tree `idx_listings_active_composite`.
- **Sự thật trong mã nguồn:**
  - Thư mục `backend/migrations/` chỉ có đúng **2 file SQL** (tổng **3 chỉ mục**):
    - [`001_add_hnsw_and_gin_indexes.sql`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/migrations/001_add_hnsw_and_gin_indexes.sql): `idx_listing_embeddings_vector_hnsw`, `idx_listings_fts_full`.
    - [`002_add_unaccent_fts.sql`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/migrations/002_add_unaccent_fts.sql): `idx_listings_fts_unaccent`.
  - [`run_migration.py#L12-L143`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/migrations/run_migration.py#L12-L143) cũng chỉ chạy 2 migration trên.
  - Hai tên `idx_listings_is_active` và `idx_listings_active_composite` chỉ xuất hiện trong tài liệu thiết kế ([`data-models.md`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/docs/architecture/data-models.md), [`listing-lifecycle-sync.md`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/docs/features/released/listing-lifecycle-sync.md)). Trong ORM [`backend/app/models/listing.py#L33`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/models/listing.py#L33) chỉ khai báo `index=True` đơn cột cho `is_active` (không có partial composite index).
- **Gợi ý sửa trong báo cáo:** Hoặc sửa Bảng 3.8 thành **3 chỉ mục SQL migration** (+ lưu ý B-tree đơn cột từ ORM `index=True`), hoặc bổ sung migration `003` tạo 2 chỉ mục đó vào code thật trước khi bảo vệ.

---

### 10. Sai tỷ lệ & kích thước chia tập ML v2 (`70% / 15% / 15%` vs thực tế `85% / 15%`)

- **Báo cáo viết tại:** [`Mục 4.3.1 L1336`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1336) ghi chia dữ liệu theo tỷ lệ **70% Train (9.137 mẫu) / 15% Calibration (1.958 mẫu) / 15% Holdout Test (1.959 mẫu)**.
- **Sự thật trong mã nguồn:**
  - [`evaluate_model.py#L698-L702`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/model/ml/evaluate_model.py#L698-L702) và [`evaluation_report.json`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/model/ml/artifacts/evaluation_report.json) (`split_info`) chia **85% Train (`11.095` mẫu) / 15% Holdout Test (`1.959` mẫu)**.
  - Ensemble LightGBM + XGBoost huấn luyện trên **toàn bộ `11.095` mẫu (85%)** tại `_fit_holdout_reference_ensemble()` ([`evaluate_model.py#L636-L654`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/model/ml/evaluate_model.py#L636-L654)), không phải `9.137` mẫu.
  - Riêng `MondrianPriceInterval.fit()` ([`models.py#L241-L245`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/model/ml/models.py#L241-L245)) tự tách nội bộ từ `X_train` (11.095 mẫu): `cal_frac = 0.20` cho **Calibration (~2.219 mẫu, ≈ 17% tổng)** và `es_frac = 0.15` từ phần còn lại (`~1.332` early stopping + `~7.544` fit quantile models).
- **Gợi ý sửa trong báo cáo:** Cập nhật lại đúng sơ đồ chia tập 85/15 (11.095 / 1.959) và mô tả tách nội bộ của `MondrianPriceInterval` (`cal_frac = 0.20`, `es_frac = 0.15`).

---

### 11. Đường dẫn file không tồn tại & mô tả sai một số chi tiết ETL

| Vị trí báo cáo | Báo cáo viết | Sự thật trong mã nguồn |
| :--- | :--- | :--- |
| [`L1254`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1254) (Cây thư mục) | Liệt kê `ai-agent/intelligence/decision.py` | **File không tồn tại.** Thư mục `ai-agent/intelligence/` gồm `advice.py`, `insights.py`, `intent_weights.py`, `nlu.py`, `pagination.py`, `payload_builder.py`, `understand.py`. File `decision.py` nằm ở [`ai-agent/graph/nodes/decision.py`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/graph/nodes/decision.py). |
| [`L1268`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1268) (Mục 4.2.1) | Ghi nhãn `_CONCEPT_TAGS` nằm trên Frontend | `_CONCEPT_TAGS` nằm ở [`ai-agent/domain/schemas.py#L48`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/domain/schemas.py#L48). Frontend dùng `CANONICAL_AMENITIES` tại [`amenities.ts#L20-L43`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/frontend/src/lib/utils/amenities.ts#L20-L43) với nhãn hiển thị hơi khác. |
| [`L757`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L757), [`Bảng 3.8 L1183`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1183) | `crawler/etl/embed.py` sinh `content_hash` SHA-256 chống re-embed dư thừa | [`embed.py#L1-L184`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/etl/embed.py#L1-L184) **không tính `content_hash`**. Cột này được tính tại [`load.py#L254`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/etl/load.py#L254) bằng `hashlib.sha256(str(vec_list[:10])...)` **sau khi đã embed xong**, nên hiện tại chưa có chức năng bỏ qua re-embed dựa trên hash. |
| [`Bảng 3.7 L1143`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1143) | Cột `listings.title` là *"Tiêu đề tin đăng đã làm sạch ký tự rác"* | [`transform.py#L246-L249`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/etl/transform.py#L246-L249) và [`load.py#L214`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/etl/load.py#L214) lưu `raw_title` vào `title`; còn `clean_title` chỉ dùng để dựng `embedding_text`. |

- **Gợi ý sửa:** Chỉnh lại cả 4 mô tả trên cho khớp 1-1 với code (hoặc sửa code `embed.py` nếu thực sự muốn tối ưu chống re-embed).

---

### 12. Mâu thuẫn về Khảo sát Người dùng Thực tế (Human Evaluation)

- **Báo cáo viết tại:**
  - [`Lời cam đoan L53`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L53): khẳng định số liệu khảo sát so sánh bắt cặp A/B trên người dùng thực tế đều trung thực.
  - [`Bảng 4.10 L1478-L1482`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1478-L1482): **để trống hoàn toàn** (toàn dấu `—`).
  - [`Bảng 5.1 MT-05 L1536`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1536): đánh giá **Hoàn thành** (*"triển khai khảo sát người dùng thực tế so sánh bắt cặp A/B"*).
  - [`Mục 5.3 #5 L1558`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1558): viết *"được triển khai trên nhóm người dùng thực tế quy mô vừa"*.
- **Sự thật trong kho dự án:**
  - [`2026-11-evaluation-summary.md#L4`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/docs/evaluation/reports/2026-11-evaluation-summary.md#L4) ghi rõ `⏳ Chờ số liệu thực tế`.
  - File [`ai-agent/eval_results/human_eval_report.md#L1-L92`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/eval_results/human_eval_report.md#L1-L92) có số liệu trùng khớp 100% với **dữ liệu mô phỏng (`seed=42`)** được cảnh báo công khai tại [`demo-human-eval-simulation.md#L3-L6`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/docs/evaluation/reports/demo-human-eval-simulation.md#L3-L6).
- **Gợi ý sửa:** Trước khi nộp bản chính thức, **bắt buộc** thu thập khảo sát thật (tối thiểu CSV → chạy `stats_analyzer.py`) để điền vào Bảng 4.10. Nếu chưa kịp thu thập, phải sửa trung thực Lời cam đoan, Bảng 5.1 (chuyển MT-05 sang *"Hoàn thành một phần — đã sẵn sàng giao thức & công cụ kiểm định"*) và Mục 5.3. Tuyệt đối **không** dùng số liệu mô phỏng `seed=42` báo cáo thành số liệu thật.

---

### 13. Dẫn chiếu "treo" về tốc độ `async_verify` (`12–15s / 100 tin`, tăng tốc 10×)

- **Báo cáo viết tại:**
  - [`Mục 2.5 L921`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L921): *"kết quả đo lường tốc độ được báo cáo tại Chương 4"*.
  - [`Bảng 5.1 MT-01 L1532`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1532): đưa `async_verify (12–15s/100 tin)` vào cột *"Kết quả thực nghiệm thật đạt được (Chương 4)"*.
- **Sự thật:** Trong toàn bộ Chương 4 (L1208–L1511) **không có mục hay bảng đo tốc độ `async_verify` nào**. Con số `12–15 giây` / `10 lần` chỉ được chép lại từ ước tính trong [`etl-pipeline.md#L78`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/docs/architecture/modules/etl-pipeline.md#L78), chưa có benchmark log thật kèm theo.
- **Gợi ý sửa:** Hoặc chạy benchmark thật `--mode verify --limit 100` (so sánh tuần tự vs `Semaphore=5`) rồi thêm bảng kết quả vào Chương 4, hoặc ghi rõ ở Mục 2.5 và Bảng 5.1 đây là ước tính lý thuyết từ thiết kế bất đồng bộ.

---

## Phần 3 — Chi Tiết 4 Nhóm Sai Lệch TRUNG BÌNH / Lạc Hậu / Kỹ Thuật

### 14. `LLM Critic` (`enable_critic`) tắt mặc định ở Production

- **Báo cáo viết tại:** [`Mục 2.4.3 L895`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L895) (*"chỉ kích hoạt LLM Critic khi cả 3 tầng mã nguồn đã qua"*).
- **Sự thật trong mã nguồn:** `enable_critic` mặc định là **`False`** tại [`deps.py#L39`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/graph/deps.py#L39), [`deps.py#L66`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/graph/deps.py#L66), [`routes.py#L29`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/api/routes.py#L29) (`DEPS = default_deps(sessions=SESSION_STORE)`), và [`stability_and_regression.py#L268`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/eval/stability_and_regression.py#L268).
- **Gợi ý sửa:** Diễn đạt đúng là *"hỗ trợ LLM Critic tùy chọn (`enable_critic`, mặc định tắt ở Production để tối ưu độ trễ và chi phí API)"*.

---

### 15. Giao tiếp HTTP đồng bộ, Linear Backoff & chi tiết khóa liên hệ `/phong-tro/[id]`

- **HTTP client ([`Mục 3.3 L1071`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1071)):** Báo cáo ghi `HTTPX AsyncClient`. Thực tế [`ai-agent/tools/http.py#L22-L35`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/tools/http.py#L22-L35) dùng **`httpx.Client` (đồng bộ)** tái sử dụng kết nối.
- **Cơ chế Backoff ([`Mục 3.1.3 L995`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L995)):** Báo cáo ghi *Exponential Backoff*. Thực tế [`ai-agent/core/llm.py#L112-L115`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/core/llm.py#L112-L115) dùng **Linear Backoff** (`2.0 * (attempt + 1)`, tức `2s, 4s, 6s...`).
- **Khóa liên hệ tin hết hạn ([`FR-F04 L991`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L991)):** [`LandlordCard.tsx#L39-L90`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/frontend/src/app/phong-tro/[id]/_components/LandlordCard.tsx#L39-L90) có hộp cảnh báo đỏ *"Phòng đã ngừng giao dịch"*, nhưng **không khóa** nút *"Xem tin gốc trên Chợ Tốt"* (và không có nút liên hệ SĐT nào bị khóa).

---

### 16. Số lượng test tự động lạc hậu, số liệu Eval AI Agent mới nhất (`2026-12-28`), tính năng mới bị bỏ sót & lưu ý tên model

- **Tổng số test tự động ([`Bảng 4.3 L1323-L1330`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1323-L1330), [`Phụ lục A L1624-L1630`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1624-L1630), Tóm tắt, Chương 1, Chương 5):**
  - Báo cáo ghi **`879` test cases** (`616` ai-agent + `89` backend + `174` crawler — từ snapshot cũ [`2026-11-evaluation-summary.md`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/docs/evaluation/reports/2026-11-evaluation-summary.md)).
  - **Đã chạy kiểm chứng trực tiếp `100% PASS` (2026-12-28):** **`921/921` Python tests** (`652` ai-agent + `95` backend + `174` crawler) + **`27/27` Frontend Node tests** (`roomMapUtils`, `snapshotUtils`, `traceUtils`, `favorites`, `geminiKey`, `amenities`) = **`948/948` tests pass**.
- **Đối chiếu số liệu AI Agent Eval cũ trong báo cáo (`2026-11-28`) vs chạy lại thực tế (`2026-12-28`, `eval.run all --llm --k 2 --threshold 0.85 --pacing 4.5`):**

| Bộ đánh giá | Số liệu cũ trong báo cáo (`2026-11-28`) | Số liệu mới nhất (`2026-12-28`, `eval_results/report.md`) | Ghi chú khi sửa Bảng 4.9 / Chương 4–5 |
| :--- | :---: | :---: | :--- |
| **Guardrail** (`137 ca`) | `100.0% (83/83)` ngoài HARD; `95.4% (83/87)` cả HARD; FP `0.0%` | `100.0% (83/83)` ngoài HARD; `95.4% (83/87)` cả HARD; FP `0.0%` | Không đổi. |
| **Grounding** (`600 ca`) | `100.0% (480/480)`; FP `0.0%` | `100.0% (480/480)`; FP `0.0%` | Không đổi. |
| **Location Eval `v1`** (`39 ca`, `pipeline+llm`) | *(chưa có trong báo cáo)* | Tổng **`89.7% (35/39; CI 76–96%)`** — Pipeline **`100.0% (24/24)`**, NLU **`73.3% (11/15)`** | Bổ sung mới vào Chương 4 (3/4 ca NLU lệch do LLM mở rộng viết tắt `"làng đại học"`, `"TDTU"`, `"SPKT"` thành tên trường đầy đủ trong khi assertion kiểm substring gốc; 1 ca trượt thật: `nlu_loc_13_pick_candidate`). |
| **NLU** (`44 ca`, `--llm`) | `95.5% (42/44; CI 85–99%)` | **`93.2% (41/44; CI 82–98%)`** (`intent`: `92.0% (23/25)`) | Thêm 1 ca lệch (`"rẻ hơn nữa đi"` → `new_search` thay vì `refine_search`). |
| **Agent Eval `v5`** (`20 ca`, `k=2`, `--llm`) | `pass^2 = 85.0% (17/20)`; từng lượt `87.5% (35/40)`; Trajectory `87.5% (35/40)`; DoD `100.0% (30/30)` | **`pass^2 = 85.0% (17/20; CI 64–95%)` (ĐẠT)**; từng lượt **`85.0% (34/40)`**; Trajectory **`85.0% (34/40)`** (Q1 `95.0%`, Q2 `90.0%`); DoD **`90.0% (27/30)`** | `pass^2` giữ nguyên ngưỡng đạt `85.0%`, các chỉ số phụ cập nhật theo log mới. |
| **Skill Eval `v2`** (`15 ca`, `--llm`) | `93.3% (14/15; CI 70–99%)`; Routing & Tools `100.0%` | **`73.3% (11/15; CI 48–89%)`**; Routing/Coverage/Forbidden **`100.0%`**, Tools & Trajectory **`80.0% (12/15)`** | 3 ca tư vấn giá có tên quận (`skill_bound_market_small_sample`, `skill_bound_market_zero_listings`, `skill_err_price_stats_backend_503`) bị chuyển tiếp từ `verify_node` (`current_task='search'`) sang `retrieval_node` gọi thêm `resolve_location` + `search_rooms` (cần rà soát hoặc nêu trung thực ở mục hạn chế). |

- **Hai tính năng đã có trong code nhưng báo cáo bỏ sót:**
  - **Multi-Anchor / Corridor Search** (`anchors`, `corridor_stops`) tại [`listing_repository.py#L345-L396`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/repositories/listing_repository.py#L345-L396) và [`nlu.py#L84-L90`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/intelligence/nlu.py#L84-L90).
  - **BYOK (`X-Gemini-Api-Key`)** tại [`ai-agent/core/config.py#L54-L66`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/core/config.py#L54-L66) và [`GeminiKeyModal.tsx`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/frontend/src/app/tim-kiem-ai/_components/GeminiKeyModal.tsx).
- **Xác nhận tên model `gemini-3.5-flash-lite`:** Chuỗi này **có thật trong code** ([`crawler/config/settings.py#L66`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/config/settings.py#L66), [`ai-agent/core/config.py#L12`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/core/config.py#L12)), [`ai-agent/eval_results/report.md`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/eval_results/report.md) và **đã gọi API Gemini thật thành công (`exit code 0`)** khi chạy lại toàn bộ bộ eval ngày `2026-12-28`.

---

### 17. Sai lệch nhỏ công thức toán học ML (Chương 2)

| Công thức | Báo cáo viết | Thực tế trong [`crawler/model/ml/models.py`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/model/ml/models.py) |
| :--- | :--- | :--- |
| **Duan's Smearing** ([`L824`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L824)) | $\hat{y}_i = \hat{\sigma}_{\text{smear}} \cdot \exp(\hat{z}_i) - 1$ | Line [`#L213`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/model/ml/models.py#L213): `np.expm1(logs) * s`, tức $(\exp(\hat{z}_i) - 1) \cdot \hat{\sigma}_{\text{smear}}$. |
| **SpatialTE IDW & BallTree** ([`L829`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L829)) | $w_{ij} = (d_{\text{Hav}} + \epsilon)^{-1}$, 1 cây BallTree | Lines [`#L71-L82`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/model/ml/models.py#L71-L82): $w_{ij} = (1 + d_{\text{km}})^{-1}$ (chuẩn hóa tổng bằng 1), và tách **2 cây BallTree riêng** cho `SLEEPBOX` (`room_type_id == 4`) so với các loại phòng thường (kèm tùy chọn `exclude_self_match`). |
| **Mondrian CQR** ([`L831-L847`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L831-L847)) | Phân nhóm theo giá dự báo; biên $\hat{q}_{0,10} - \hat{Q}$, $\hat{q}_{0,90} + \hat{Q}$ | Lines [`#L291-L329`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/model/ml/models.py#L291-L329): phân nhóm theo trung điểm `center = (lo + hi) / 2.0` và cộng hiệu chỉnh dịch chệch trung vị `shift_k = 0.5 * median(yc - center)` để tính `expm1(lo + shift_k - qhat_k)` và `expm1(hi + shift_k + qhat_k)`. |

---

## Phần 4 — 2 Lỗi Nhỏ Trong Mã Nguồn Frontend (Đã Sửa)

*(Không phải lỗi của báo cáo; cả 2 lỗi đều đã được khắc phục trực tiếp trong mã nguồn và kiểm chứng qua `node --test`, `npx tsc --noEmit` và `npm run lint`)*

1. ✅ **Đã sửa — `toFurnishingLabel()` ánh xạ ngược mã `1` và `3`:** Tại [`frontend/src/lib/utils/amenities.ts#L78-L89`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/frontend/src/lib/utils/amenities.ts#L78-L89), đã sửa lại đúng chuẩn Chợ Tốt / Crawler / Backend và Bảng 3.7 trong báo cáo (`1: "Nội thất cao cấp"`, `2: "Nội thất đầy đủ"`, `3: "Nhà trống"`), đồng thời bổ sung unit test tại [`frontend/src/lib/utils/amenities.test.mjs`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/frontend/src/lib/utils/amenities.test.mjs).
2. ✅ **Đã sửa — Badge `"Đang cho thuê"` hiển thị cố định dù tin đã hết hạn:** Tại [`frontend/src/app/phong-tro/[id]/_components/ListingPriceHeader.tsx#L93-L106`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/frontend/src/app/phong-tro/[id]/_components/ListingPriceHeader.tsx#L93-L106), đã chuyển sang hiển thị có điều kiện theo `isExpired`: khi `isExpired = true` sẽ hiển thị badge đỏ **"Đã ngừng cho thuê"** với chấm đỏ tĩnh thay vì **"Đang cho thuê"** nhấp nháy xanh.

---

## Phần 5 — Các Hạng Mục Đã Đối Chiếu Và Xác Nhận ĐÚNG 100% (Giữ Nguyên)

- **Lược đồ PostgreSQL:** 7 bảng và đủ **32 cột bảng `listings`** ([`Bảng 3.7`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L1136-L1172)) khớp 100% với [`backend/app/models/listing.py#L6-L49`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/models/listing.py#L6-L49).
- **Dynamic MCDM v2 ([`Mục 2.1.2`](file:///c:/Users/Admin/Downloads/Bao_Cao_Do_An_Tot_Nghiep_UIT.md#L678-L731)):** Trọng số `0.25/0.25/0.20/0.20/0.10`, suy giảm mũ (`0.8 km`, `half_life = 3.0 km`), `budget_band_fit >= 0.65`, `0.45/0.55`, `0.85/0.15`, `quality_factor [0.846..1.00]`, công thức `safety_score` lõm và `amenity_overall` sàn 80% khớp chính xác [`reranker.py`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/services/reranker.py#L22-L385), [`intent_weights.py`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/intelligence/intent_weights.py#L14-L87) và [`crawler/schema/listing.py`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/schema/listing.py#L364-L450).
- **Hybrid Search 70/30 + Unaccent FTS + RRF (`k=60`) + Multi-Source Pool (≥ 250, 60/20/20) + Lọc Haversine 2 lớp:** Khớp [`listing_repository.py`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/repositories/listing_repository.py#L244-L539), [`listing_service.py`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/services/listing_service.py#L254-L395) và [`002_add_unaccent_fts.sql`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/migrations/002_add_unaccent_fts.sql).
- **Kiến trúc LangGraph 8 nút & 0-Regex NLU:** Đủ 8 node, `plan_page_navigation()`, phân trang 10 trang `paged_rooms` (tối đa 50 phòng), `PersistentSessionStore` (`sessions.db`), chỉ duy nhất 1 regex chống tag injection `</?user_message>` tại [`nlu.py#L373`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/intelligence/nlu.py#L373).
- **An toàn & Kiểm định:** Validation 3 tầng, TraceStore JSONL cô lập, Independent DoD Verifier (`deep_freeze`), tên các điều kiện DoD và nhánh quyết định trong [`verify.py#L24-L39`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/graph/nodes/verify.py#L24-L39), 17 thuộc tính tam phân + `is_evidence_valid()` 3 lớp.
- **Crawler & Vòng đời tin đăng:** Scheduler Daily/Weekly, `async_verify` (`Semaphore=2/5`, Jitter `0.1–0.3s`), `NhaTotSpider.verify()` gọi `async_verify()`, `crawler/main.py` tự gọi `sync_status_to_postgres()` khi `--mode verify`, cờ `is_expired` / `status_notice` và Banner cảnh báo trên `/phong-tro/[id]`.
- **Số liệu thực nghiệm chính:** Đúng `15.553` dòng trong `staging.db`; khớp từng con số với [`evaluation_report.md`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/crawler/model/ml/artifacts/evaluation_report.md), [`ai-agent/eval_results/report.md`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/eval_results/report.md), [`2026-11-evaluation-summary.md`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/docs/evaluation/reports/2026-11-evaluation-summary.md) và [`ISSUE-0001-core-eval-architecture-fixes.md`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/docs/maintenance/resolved/ISSUE-0001-core-eval-architecture-fixes.md).
- **Tài liệu tham khảo & Phụ lục:** Đủ `[1]`–`[22]` khớp hai chiều (không thừa, không sót); toàn bộ lệnh & cờ CLI ở Phụ lục A khớp [`eval/run.py#L34-L53`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/eval/run.py#L34-L53) và [`stats_analyzer.py#L10`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/ai-agent/eval/stats_analyzer.py#L10).
- **Cấu hình hạ tầng:** `QueuePool` ([`database.py#L19`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/core/database.py#L19)) và TTL geocode cache 30 ngày = `2592000s` ([`backend/app/core/config.py#L46`](file:///c:/UIT/Lab/Đồ%20Án%20tốt%20nghiệp/backend/app/core/config.py#L46)).
