# ⚡ Backend Module — FastAPI Hybrid Search & MCDM Reranker (`backend/`)

Module **Backend (`backend/`)** cung cấp hệ thống RESTful API hiệu năng cao được xây dựng trên nền tảng **FastAPI**, **SQLAlchemy 2.0**, và **PostgreSQL (`pgvector` + Full-Text Search)** cho Hệ Thống Hỗ Trợ Ra Quyết Định Tìm Kiếm Phòng Trọ Thông Minh (**Homigo**).

---

## 📂 1. Cấu Trúc Thư Mục (Layered Architecture)

Backend tuân thủ nghiêm ngặt kiến trúc phân tầng **`Controllers -> Services -> Repositories -> ORM Models`**:

```text
backend/
├── app/
│   ├── api/v1/
│   │   ├── controllers/               # Định nghĩa HTTP Endpoints & Query/Body Validation
│   │   │   ├── listings_controller.py # /api/v1/listings (Filter, Vector Search, Price Stats)
│   │   │   ├── location_controller.py # /api/v1/locations (Cities, Districts, Wards)
│   │   │   ├── room_type_controller.py# /api/v1/room-types
│   │   │   ├── geocoding_controller.py# /api/v1/geocode (Google Places New -> Geoapify -> DB Centroid + SQLite Cache v5)
│   │   │   └── health_controller.py   # /api/v1/health
│   │   └── router.py                  # Router tổng hợp API v1
│   ├── core/
│   │   ├── config.py                  # Cấu hình biến môi trường & Connection Pool (Pydantic Settings)
│   │   ├── database.py                # Quản lý kết nối & Connection Pool SQLAlchemy Session
│   │   ├── exceptions.py              # Custom HTTP Exceptions & Global Error Handlers
│   │   ├── logging.py                 # Cấu hình logging hệ thống
│   │   └── paths.py                   # Quản lý đường dẫn chuẩn hóa
│   ├── middleware/                    # Middlewares bảo vệ & quan sát hệ thống
│   │   ├── logging_middleware.py      # Gắn Request ID duy nhất & ghi log
│   │   ├── rate_limit_middleware.py   # Sliding-Window Rate Limiting theo IP
│   │   └── security_middleware.py     # Chống SQL Injection trong query và đường dẫn
│   ├── models/                        # SQLAlchemy ORM Models (Listing, ListingEmbedding, Location, RoomType, User)
│   ├── repositories/                  # Truy vấn CSDL & Hybrid Search (70% Dense pgvector + 30% Sparse FTS)
│   ├── schemas/                       # Pydantic v2 DTOs & Request Params (ListingQueryParams, VectorSearchBody, Analytics...)
│   ├── services/                      # Logic nghiệp vụ (ListingService, LocationService, EmbeddingModel, GeocodeService)
│   │   └── reranker.py                # MCDM Dynamic Reranking Engine (rerank, explain_match, component_influence)
│   └── main.py                        # FastAPI App Entrypoint & Lifespan (nạp sẵn multilingual-e5-base)
├── migrations/                        # SQL Migrations (001_add_hnsw_and_gin_indexes.sql, 002_add_unaccent_fts.sql & run_migration.py)
├── tests/                             # 95 Unit & Integration Tests (Embedding, MCDM Rerank, Multi-Anchor, Lifecycle, Security Middleware)
├── pyproject.toml / uv.lock           # Quản lý phụ thuộc uv
├── requirements.txt
└── run.py                             # Script khởi chạy nhanh Uvicorn server
```

---

## 🧠 2. Cơ Chế Tìm Kiếm Lai (Hybrid Search) & MCDM Reranking

### 2.1. Giai đoạn 1 — Candidate Generation (`listing_repository.py` & `listing_service.py`)
1. **Lọc ràng buộc cứng (Hard Constraints)**: Lọc theo `city_id`, `district_id`, `ward_id`, `room_type` (`IN`), `excluded_room_types` (`NOT IN`), `min_price`, `max_price`, `min_area`, `max_area`, `min_bedrooms`, `min_bathrooms`, `amenities` (AND), và lọc không gian 2 lớp (Bounding Box SQL + Exact Haversine `<= max_distance_km`, hỗ trợ cả điểm mốc đơn lẻ và Multi-Anchor Corridor Search qua `anchors: [{name, lat, lng}]`).
2. **Chấm điểm Hybrid Search & RRF Multi-Source Pool**: Kết hợp độ tương đồng Cosine trên vector 768 chiều (`intfloat/multilingual-e5-base`, `alpha = 0.7`) và PostgreSQL Full-Text Search tiếng Việt không dấu (`ts_rank_cd` + `public.f_unaccent` + GIN `idx_listings_fts_unaccent`) thông qua **Reciprocal Rank Fusion (`RRF`, `k = 60`)**, hợp nhất thêm nhánh gần nhất (20%) và nhánh `price_score` (20%) thành **Multi-source Candidate Pool (`>= 250` ứng viên)**:
   $$\text{RRF Score} = \frac{0.70}{60 + \text{rank}_{\text{dense}}} + \frac{0.30}{60 + \text{rank}_{\text{sparse}}}, \quad \text{HybridSim} = 0.70 \times \text{DenseSim} + 0.30 \times \text{SparseNorm}$$

### 2.2. Giai đoạn 2 — 5-Factor Dynamic MCDM Reranking (`app/services/reranker.py`)
Toàn bộ Candidate Pool được xếp hạng lại theo 5 tiêu chí với trọng số cơ sở mặc định (`location=0.25`, `price=0.25`, `safety=0.20`, `amenity=0.20`, `semantic=0.10`), chuẩn hóa $L_1$ ($\sum w_k = 1.0$) và nhân nhẹ hệ số độ mới/đầy đủ tin đăng (`quality_factor` $\in [0.846 .. 1.00]$):
- **`price`**: Kết hợp điểm hợp lý giá ML `price_score` $\in [0.0, 1.0]$ và độ khớp ngân sách (`budget_band_fit = 1.0` trong `[0.65 * max_price .. max_price]`; chỉ ưu tiên rẻ tối đa `85%` `savings_ratio` khi bật `prefer_cheapest=True`).
- **`semantic`**: Độ tương đồng ngữ nghĩa lai `similarity_score` $\in [0.0, 1.0]$.
- **`location`** *(Động — bật khi có `lat`, `lng`)*: Khoảng cách Haversine áp dụng **suy giảm mũ bán rã (Exponential Half-life)**: `<= 0.8 km` đạt `1.0`, `> max_distance_km` nhận `0.0`, trong bán kính hợp lệ giảm theo `exp(-ln(2) * (dist - 0.8) / 3.0)`.
- **`amenity`** *(Mặc định bật mức nền nhẹ `0.10` theo `amenity_overall`; bật đầy đủ khi có `preferred_amenities` hoặc `include_amenity_overall=True`)*: Chấm `70%` độ khớp tiện ích ưu tiên mềm (`preferred_amenities` trên `concept_scores`) + `30%` điểm tiện nghi tổng thể v2 (`amenity_overall`).
- **`safety`** *(Động — chỉ bật khi người dùng nhắc tới an ninh/an toàn, có tiện ích an ninh, `include_safety=True`, hoặc custom `weights['safety'] > 0`)*: Điểm an ninh v2 `safety_score` $\in [0.0, 1.0]$.

Hàm `explain_match(breakdown)` xuất ra đóng góp của từng tiêu chí (`top_factors`, `weak_factors`) để **AI Agent** và **Frontend** giải thích minh bạch lý do đề xuất.

---

## 📡 3. Danh Sách Endpoints Chính

| Phương thức | Endpoint | Mô tả |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Kiểm tra trạng thái hoạt động của Backend & Database |
| `GET` | `/api/v1/listings/` | Lấy danh sách tin đăng (hỗ trợ lọc địa lý, loại phòng, giá, diện tích, sắp xếp, phân trang) |
| `GET` | `/api/v1/listings/total` | Đếm tổng số lượng tin đăng khớp bộ lọc |
| `GET` | `/api/v1/listings/price-stats` | Thống kê giá trung bình, min/max, biến động theo tháng & khu vực sôi động (Hotspot) |
| `GET` | `/api/v1/listings/{list_id}` | Xem chi tiết tin đăng (`ListingDetailResponse` kèm `price_score`, `safety_score`, `concept_scores`) |
| `POST` | `/api/v1/listings/by-ids` | Lấy danh sách tin đăng theo mảng ID và bảo toàn thứ tự |
| `POST` | `/api/v1/listings/vector-search` | Tìm kiếm Hybrid Vector Search kết hợp MCDM Rerank & `explain_match` |
| `GET` | `/api/v1/locations/cities` | Danh sách Tỉnh/Thành phố |
| `GET` | `/api/v1/locations/districts` | Danh sách Quận/Huyện theo `city_id` |
| `GET` | `/api/v1/locations/wards` | Danh sách Phường/Xã theo `district_id` |
| `GET` | `/api/v1/locations/nearby` | Gợi ý các khu vực lân cận có phòng phù hợp trong bán kính `radius_km` |
| `GET` | `/api/v1/room-types/` | Danh sách loại hình phòng trọ (`id`, `name`) |
| `GET` | `/api/v1/geocode` | Chuyển đổi tên địa điểm/trường học sang tọa độ (`lat`, `lon`) qua chuỗi Multi-Provider (Google Places New → Geoapify → DB Centroid + SQLite Cache `v5`) |

---

## 🚀 4. Hướng Dẫn Cài Đặt & Khởi Chạy

### 4.1. Cấu Hình Môi Trường & Nạp Dữ Liệu (từ Crawler ETL)
1. Cài đặt thư viện:
   ```powershell
   cd backend; uv sync; cd ..
   # Hoặc dùng pip: .\backend\.venv\Scripts\pip.exe install -r backend/requirements.txt
   ```
2. Tạo file `backend/.env` từ `backend/.env.example`:
   ```env
   DATABASE_URL=postgresql://postgres:your_password@localhost:5432/smart_housing_db
   RATE_LIMIT_PER_MINUTE=120
   ```
3. Nạp dữ liệu vào PostgreSQL thông qua **Crawler ETL** (`crawler/etl/load.py` tự động tạo extension `pgvector`, khởi tạo bảng và nạp cả dữ liệu phòng lẫn vector 768 chiều):
   ```powershell
   # Cách 1: Nạp trực tiếp từ file JSON + Embeddings đã xử lý sẵn trong crawler/data/
   .\crawler\.venv\Scripts\python.exe -m crawler.etl.load

   # Cách 2: Chạy full luồng ETL (Extract -> Transform -> Embed -> Load vào DB)
   .\crawler\.venv\Scripts\python.exe -m crawler.etl.pipeline --dest db --embed --price
   ```

### 4.2. Chạy Server Phát Triển
```powershell
.\backend\.venv\Scripts\python.exe backend/run.py
```
- **Swagger UI**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc**: [http://localhost:8000/redoc](http://localhost:8000/redoc)

### 4.3. Chạy Kiểm Thử (Unit Tests)
```powershell
.\backend\.venv\Scripts\pytest.exe backend/tests -v
```
