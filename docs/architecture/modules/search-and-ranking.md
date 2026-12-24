# 🔍 Tìm Kiếm & Tái Xếp Hạng Đa Tiêu Chí (Search & Ranking Module)

Tài liệu này đặc tả chi tiết kiến trúc của phân hệ **Hybrid Search & MCDM Reranker** (`backend/app/repositories/` & `backend/app/services/`).

---

## 1. Cơ Chế Tìm Kiếm Lai (Hybrid Search: Dense + Sparse FTS Không Dấu + RRF Multi-Source)

Hệ thống kết hợp 2 nhánh tìm kiếm với tỉ trọng **70% Dense / 30% Sparse** ($\alpha = 0.7$) qua **Reciprocal Rank Fusion (`RRF`, `k = 60`)** và hợp nhất đa nguồn trước khi đưa vào MCDM Reranker:

$$\text{RRF Score} = \frac{\alpha}{60 + \text{rank}_{\text{dense}}} + \frac{1 - \alpha}{60 + \text{rank}_{\text{sparse}}}$$
$$\text{Hybrid Similarity (Semantic Fit)} = \alpha \times \text{Dense Sim} + (1 - \alpha) \times \text{Sparse Norm}$$

```mermaid
flowchart TD
    Query["Câu truy vấn người dùng<br/>'phong tro co may giat gan DHQG'"] --> Dense["Dense Branch (pgvector)<br/>Cosine trên E5 vector 768d (alpha = 0.7)"]
    Query --> Sparse["Sparse Branch (PostgreSQL FTS)<br/>ts_rank_cd + public.f_unaccent + GIN idx_listings_fts_unaccent (0.3)"]
    
    Dense --> RRF["RRF Fusion (k=60, 60% slot budget)"]
    Sparse --> RRF
    GeoPrice["Nhánh phụ Vị trí gần (20%) & Giá hời price_score (20%)"] --> Pool["Multi-source Candidate Pool (limit >= 250)"]
    RRF --> Pool
    Pool --> Rerank["MCDM Multi-Criteria Reranker"]
```

* **Dense Branch:** Đo lường Cosine Distance trên bảng `listing_embeddings` (`pgvector` HNSW index `idx_listing_embeddings_vector_hnsw`).
* **Sparse Branch (hỗ trợ tiếng Việt không dấu):** Đánh giá `ts_rank_cd` trên `to_tsvector('simple', public.f_unaccent(title || ' ' || address_raw || ' ' || description))` kết hợp GIN index `idx_listings_fts_unaccent` (Migration `002_add_unaccent_fts.sql`) và `OR-tsquery` không dấu.
* **Multi-source Candidate Pool (`candidate_limit >= 250`) & Top-K không `offset`:** `ListingService.vector_search` lấy pool rộng (`max(limit * 5, 250)`) với slot dự phòng riêng cho Top RRF (60%), Top khoảng cách gần nhất (20% khi có tọa độ) và Top `price_score` (phần còn lại). Pipeline Vector Search & `rerank()` trả trực tiếp `scored[:limit]` và đã loại bỏ hoàn toàn `offset` (việc phân trang tối đa 10 trang × 5 phòng = 50 phòng được thực hiện trên `SessionData.paged_rooms` ở `ai-agent`).

---

## 2. Cơ Chế Lọc Không Gian & Ràng Buộc Cứng (Spatial & Hard Filtering)

- **Spatial Pre-filter & Exact Haversine Filter (Lọc không gian 2 lớp, hỗ trợ Single-Point & Multi-Anchor Corridor Search):**
  1. *Lớp 1 (Bounding Box SQL Pre-filter):* Khung giới hạn toạ độ hộp chữ nhật (`lat BETWEEN lat_min AND lat_max`, `lng BETWEEN lng_min AND lng_max`) tại CSDL; khi truyền `anchors: [{name, lat, lng}]` (tối đa 20 điểm mốc, vd các ga Metro), hệ thống ghép **Union Bounding Box** (`OR`) quanh toàn bộ các điểm mốc.
  2. *Lớp 2 (Exact Haversine Great-Circle Filter):* Tính khoảng cách đường cong mặt cầu chính xác (`haversine_km <= max_distance_km`); với Multi-Anchor dùng $d_{\min} = \min_{a \in \text{anchors}} \text{haversine}(\text{room}, a)$ qua SQL `func.least(...)`, và MCDM Reranker trả kèm `nearest_anchor` + `distance_km` trong `VectorSearchResult` / `explain_match`.
- **Lọc Tập Đa Loại Phòng (`room_type` / `allowed_room_types`):** Hỗ trợ tìm kiếm đồng thời nhiều loại hình phòng qua điều kiện SQL `Listing.room_type_id.in_(type_ids)` linh hoạt.
- **Ánh Xạ Ngữ Nghĩa Cho Tiện Ích Tổng Hợp:**
  - `safe_area`: Ánh xạ từ tổ hợp an ninh (`camera`, `guard`, `fingerprint_lock`) và khu dân trí cao.
  - `furniture`: Thỏa mãn khi có các tiện nghi thiết yếu (`bed`, `wardrobe`, `air_conditioner`).

---

## 3. Bộ Tái Xếp Hạng Đa Tiêu Chí (MCDM Reranker 5 Tiêu Chí)

Sắp xếp lại tập ứng viên ban đầu theo 5 trụ cột:

| Tiêu Chí | Trọng Số Cơ Sở Mặc Định | Cách Thức Đánh Giá |
| :--- | :--- | :--- |
| **Location Fit** | `0.25` | Khoảng cách đường chim bay (Haversine formula). Áp dụng **suy giảm mũ bán rã (Exponential Half-life)** bất biến theo bán kính lọc (`near_km = 0.8`, `half_life_km = 3.0`; vượt quá `max_distance_km` nhận `0.0`), kết hợp trọng số động `weights["location"]` khi người dùng nhấn mạnh sát trường. |
| **Price Fit** | `0.25` | Đánh giá mức độ hợp lý thị trường qua ML `price_score` kết hợp mức phù hợp ngân sách (`max_price`). Mặc định (`prefer_cheapest=False`) giữ điểm tối đa `budget_band_fit = 1.0` trong dải kỳ vọng `[0.65 * max_price .. max_price]` (`45%` `ml_score` + `55%` `budget_band_fit`) để không thiên vị phòng giá quá thấp khi tìm phân khúc cao; chỉ đẩy lên `85%` `savings_ratio` khi bật tường minh `prefer_cheapest=True`. |
| **Safety Fit** | `0.20` | Điểm an ninh tổng hợp v2 (`safety_score`) theo đường cong lợi ích cận biên giảm dần: điểm nền nhẹ theo loại phòng (`0.26..0.40`) + bằng chứng xác thực (camera, bảo vệ/lễ tân, khóa vân tay/thẻ từ/mã số, khu an ninh, PCCC, cổng riêng). |
| **Amenity Fit** | `0.20` | Chấm độ khớp tiện ích mềm (`preferred_amenities`) 70% + điểm tổng thể v2 (`amenity_overall`, chuẩn hóa 100 điểm theo `room_type` & sàn nội thất `80%` cho `raw_furnishing_code in (1, 2)`) 30%. Khi nói chung chung (không có tiện ích mềm), vẫn bật nền nhẹ (`0.10` ở Backend / `BASELINE_AMENITY_SCALE = 0.5` trên nền `0.20` ở Agent) theo `amenity_overall` (tin thiếu dữ liệu luôn nhận `0.0` trong `rerank()`). |
| **Semantic Fit** | `0.10` | Điểm tương đồng ngữ nghĩa từ Hybrid Search (`similarity_score`). |

### Cơ Chế Trọng Số Động (Dynamic Weights & L1 Normalization):
- **Đồng bộ Trọng Số Cơ Sở:** Cả `backend` (`reranker.DEFAULT_WEIGHTS`) và `ai-agent` (`intent_weights.DEFAULT_BASE_WEIGHTS`) dùng chung bộ cơ sở `location=0.25, price=0.25, safety=0.20, amenity=0.20, semantic=0.10`.
- **Luôn kích hoạt:** `price`, `semantic`, và `amenity` (`amenity` dùng mức nền nhẹ theo `amenity_overall` khi người dùng nói chung chung hoặc chỉ có tiện ích bắt buộc; nâng lên mức đầy đủ khi có `preferred_amenities`, `include_amenity_overall=True`, hoặc nhấn mạnh tiện nghi `multipliers['amenity'] > 1.0`). Caller truyền vector `weights` tùy chỉnh vẫn được `_dynamic_weights` tôn trọng mà không làm kích hoạt nhầm điểm mặc định cho tin thiếu dữ liệu tiện nghi.
- **Kích hoạt có điều kiện:**
  - `location`: Chỉ bật khi có tọa độ điểm mốc (`lat`, `lng`).
  - `safety`: Chỉ bật khi người dùng nhắc tới an ninh/an toàn (`multipliers['safety'] > 1.0` ở AI Agent, có tiện ích an ninh `safe_area` / `camera` / `guard` / `fingerprint_lock` trong `amenities`/`preferred_amenities`, `include_safety=True`, hoặc caller chủ động truyền custom `weights['safety'] > 0`). Khi không nhắc, `safety` tắt (`w = 0`) và trọng số chia đều lại qua chuẩn hóa L1.
- **Chuẩn hoá L1:** Tổng trọng số các tiêu chí đang bật luôn được chuẩn hóa để $\sum w_i = 1.0$. Không dùng trọng số `price` sau chuẩn hóa L1 để suy diễn `prefer_cheapest`.
- **Hệ số Độ Mới & Độ Đầy Đủ Tin Đăng (`quality_factor` $\in [0.846 .. 1.00]$):** Nhân nhẹ sau khi tính tổng điểm MCDM:
  - *Độ mới (`posted_date`):* $\le 7$ ngày giữ `1.00`, giảm dần `1.00 -> 0.96` (7–30 ngày), `0.96 -> 0.92` (30–90 ngày), $> 90$ ngày giữ sàn `0.92` (thiếu ngày đăng: `0.97`).
  - *Độ đầy đủ (`completeness`):* phạt nhẹ nếu thiếu ảnh thật (`-0.03`), thiếu `area_m2` (`-0.03`), hoặc thiếu `price_vnd` (`-0.02`). Không làm đảo lộn thứ hạng giữa phòng chất lượng cao và phòng kém, nhưng giúp ưu tiên tin mới đầy đủ thông tin khi điểm MCDM tương đương.

---

## 4. Dịch Vụ Định Vị Tọa Độ Backend (`GET /api/v1/geocode/`)

Phân hệ Geocoding (`backend/app/services/geocoder.py`, `schemas/geocode.py`, `controllers/geocoding_controller.py`, `repositories/location_repository.py`) phân giải tên địa điểm đầu vào kèm `hint` khu vực thành tọa độ chính xác hoặc danh sách ứng viên đa nghĩa:

- **Region Bounding-Box Guard (`REGION_BBOXES`):** Khai báo khung tọa độ cho 6 vùng hỗ trợ (`TP.HCM`, `Hà Nội`, `Đà Nẵng`, `Bình Dương`, `Đồng Nai`, `Cần Thơ`, giữ vùng giao thoa quanh Làng ĐH Thủ Đức – Dĩ An). Khi `hint` xác định được vùng, mọi ứng viên nằm ngoài vùng bị loại bỏ thay vì trả nhầm tỉnh khác.
- **Chuỗi Multi-Provider (không dùng Nominatim/OSM):**
  1. **Google Places API (New) — Text Search (`Primary`):** Gọi `POST https://places.googleapis.com/v1/places:searchText` khi cấu hình `GOOGLE_PLACES_API_KEY`, khóa cứng `X-Goog-FieldMask: places.displayName,places.formattedAddress,places.location,places.types` (Pro SKU — 5,000 req/tháng miễn phí), gắn `locationRestriction` theo `REGION_BBOXES`, tối đa 2 biến thể truy vấn đầu.
  2. **Geoapify Geocoding API (`Fallback`):** Gọi `/v1/geocode/search` (`format=json`, `lang=vi`, `filter=rect:...` hoặc `countrycode:vn`, cấu hình qua `GEOAPIFY_API_KEY`) khi Google thiếu key hoặc không trả kết quả hợp lệ.
  3. **DB Listing Centroid Fallback (`Last-resort`):** Lazy session gọi `LocationRepository.infer_place_centroid_from_listings()` suy ra tâm tọa độ (median `lat, lng`) từ các tin đăng active khớp mạnh địa danh trong PostgreSQL `listings` (chỉ chấp nhận khi có `>= 3` tin inlier và tỉ lệ tập trung `>= 50%`, `provider="ListingsDB"`).
- **Lọc Relevance Theo Cụm Tiền Tố & Lõi POI (`_extract_distinctive_tokens`, `_is_candidate_relevant`):** Thay lọc stopword từ đơn mù bằng gỡ cụm tiền tố loại hình ở đầu chuỗi (`_LEADING_TYPE_PREFIX_RE`) và gỡ cụm hành chính (`_ADMIN_PHRASES_SORTED`) khi vẫn còn token lõi. Giữ nguyên cụm ngắn đặc thù như `ngã tư ga`, `bến thành`, `làng đại học` để không mất tên riêng và chặn kết quả lạc đề (`Chợ Thủ Đức` cho `UIT Thủ Đức`, `Cá Lăng` cho `Làng đại học`, `ĐH Sư phạm Q5` cho `ĐH Sư phạm Kỹ thuật`).
- **Gom Cụm Đa Cơ Sở (`AMBIGUOUS_CLUSTER_KM = 0.5`, `BROAD_AREA_CLUSTER_KM = 3.5`):** Các điểm cách nhau $\le 500\text{ m}$ (hoặc $\le 3.5\text{ km}$ đối với khu đô thị/KCN/làng đại học rộng) được gộp thành 1 điểm; nếu còn $\ge 2$ cụm phân tán, hệ thống trả `ambiguous = True` kèm `candidates`.
- **Persistent SQLite Cache (`GeocodeCache`, khóa `v5`):** Lưu bền vững kết quả thành công trên đĩa (`backend/data/geocode_cache.sqlite`, chế độ SQLite WAL) theo khóa chuẩn hóa `v5||{query_norm}||{hint_norm}` với TTL cấu hình được (`GEOCODE_CACHE_TTL_SECONDS`, mặc định 30 ngày).


