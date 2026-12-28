# Module Thu Thập, Trích Xuất & Xử Lý Dữ Liệu Phòng Trọ (Data Crawler, LLM Extractor & ETL Pipeline)

> **Đề tài**: Xây dựng hệ thống hỗ trợ ra quyết định lựa chọn phòng trọ thông minh dựa trên Học máy (Machine Learning) và Mô hình ngôn ngữ lớn (LLM).  
> **Trường**: Đại học Công nghệ Thông tin - ĐHQG-HCM (UIT).

---

## 📌 1. Giới Thiệu Tổng Quan

Module này đảm nhiệm toàn bộ chu trình kỹ thuật dữ liệu (Data Engineering Pipeline) cho đồ án, bao gồm:
1. **Thu thập dữ liệu web (mở rộng đa nguồn)** (Web Scraping) với cơ chế resume và early-stopping — dữ liệu thực nghiệm `15.553` tin thô hiện thu thập từ **Nhà Tốt (`nhatot`)**, kèm khung mở rộng `PhongTro123Spider` (stub) kế thừa `BaseSpider`.
2. **Khu vực đệm dữ liệu thô hiệu năng cao** (SQLite Staging DB) với hỗ trợ kiểm tra trùng lặp `O(1)` và xử lý lũy tiến (Incremental Processing).
3. **Trích xuất thuộc tính chuyên sâu bằng LLM** (`gemini-3.5-flash-lite`, tùy chỉnh qua `GEMINI_MODEL`) kết hợp **xác thực bằng chứng (Evidence Verification)** chống ảo giác.
4. **Chuẩn hóa, làm sạch & làm giàu ngữ cảnh (Text Cleaner & Context Enricher)**.
5. **Sinh vector ngữ nghĩa ngoại tuyến (Batch Offline Embedding)** với mô hình mã nguồn mở hàng đầu `intfloat/multilingual-e5-base` (768 chiều).
6. **Nạp đa đích (Multi-Destination Loader)**: Xuất báo cáo CSV, nạp backend JSON, lưu trữ Parquet cho Machine Learning, và nạp trực tiếp vào **PostgreSQL + pgvector**.

---

## 🏗️ 2. Kiến Trúc Pipeline 4 Tầng (4-Stage Architecture)

```mermaid
flowchart TD
    subgraph S1["Tầng 1: Thu Thập Dữ Liệu (Web Scraping)"]
        A1["NhaTot API (gateway.chotot.com)"] --> B1["Crawler Engine (spiders/)"]
        A2["PhongTro123 và Đa nguồn"] --> B1
        B1 -->|Lưu vết Checkpoint| C1["checkpoint.json"]
    end

    subgraph S2["Tầng 2: Vùng Đệm Thô (SQLite WAL Storage)"]
        D1["staging.db (raw_listings)"]
        E1["Trạng thái xử lý (is_processed: 0 hoặc 1)"]
        D1 --> E1
    end

    subgraph S3["Tầng 3: Trích Xuất và Kiểm Thẩm Bằng LLM"]
        F1["Dynamic Chunker (Token Window 2500 tokens)"]
        G1["Gemini Round-Robin (Quản lý xoay vòng API Keys)"]
        H1["Pydantic Extraction (Tiện ích, An ninh, Quy định)"]
        I1{"Evidence Verifier (So khớp nguyên văn text gốc)"}
        J1["Tính Concept Scores (amenity_score, safety_score)"]
        K1["Hạ cờ về unknown (Chống ảo giác)"]
        L1["LLM Checkpoint JSONL"]

        F1 --> G1
        G1 --> H1
        H1 --> I1
        I1 -->|Hợp lệ| J1
        I1 -->|Bịa bằng chứng| K1
        K1 --> J1
        J1 --> L1
    end

    subgraph S4["Tầng 4: ETL, Embedding và Nạp Đa Đích"]
        M1["Text Cleaner (Lọc SĐT, URL, Emoji, CTA)"]
        N1["Context Enricher (5 khối ngữ cảnh và tiền tố passage)"]
        O1["Listing Transformer (Chuẩn hóa schema, tích hợp ML Price Score)"]
        P1["Listing Embedder (intfloat/multilingual-e5-base 768-dim)"]
        Q1["DataLoader"]
        R1["PostgreSQL và pgvector (Listings, Embeddings, Locations)"]
        R2["Parquet File (Huấn luyện ML)"]
        R3["CSV hoặc JSON (Báo cáo và Phân tích)"]

        M1 --> N1
        N1 --> O1
        O1 --> P1
        P1 --> Q1
        Q1 --> R1
        Q1 --> R2
        Q1 --> R3
    end

    %% Các luồng liên kết giữa các tầng
    B1 -->|Ghi dữ liệu thô| D1
    D1 -->|Đọc tin thô| F1
    D1 --> M1
    L1 --> M1
    Q1 -->|Cập nhật trạng thái| D1
```

---

## 📁 3. Cấu Trúc Thư Mục

```text
crawler/
├── config/
│   ├── paths.py                 # Quản lý đường dẫn chuẩn hóa
│   ├── poi_locations.json       # Danh mục 48 trung tâm đô thị & 50 cụm đại học toàn quốc
│   └── settings.py              # Cấu hình User-Agent, API parameters, timeouts
├── data/
│   ├── raw/
│   │   └── staging.db           # SQLite Staging DB duy nhất (chế độ WAL, index O(1))
│   └── processed/               # Nơi chứa các file xuất (CSV, JSON, Parquet)
├── etl/
│   ├── extract.py               # Trích xuất dữ liệu từ staging.db (hỗ trợ incremental)
│   ├── text_cleaner.py          # Chuẩn hóa Unicode NFC, lọc SĐT, URL, Emoji, rác CTA
│   ├── enricher.py              # Xây dựng 5 khối ngữ cảnh giàu thông tin cho Embedding
│   ├── transform.py             # Chuẩn hóa schema, xử lý số liệu, tính đơn giá, tích hợp LLM report
│   ├── embed.py                 # Batch offline embedder dùng intfloat/multilingual-e5-base
│   ├── load.py                  # Bộ nạp đa đích: PostgreSQL (pgvector), Parquet, CSV, JSON
│   ├── db_models.py             # Định nghĩa ORM SQLAlchemy & kết nối PostgreSQL (pgvector) độc lập
│   └── pipeline.py              # CLI điều phối toàn bộ chu trình ETL (Extract -> Load)
├── model/
│   ├── llm/
│   │   ├── checkpoint.py        # Quản lý checkpoint bóc tách LLM theo từng chunk
│   │   ├── chunker.py           # Phân chunk động dựa trên số token (tiktoken)
│   │   ├── client.py            # Gemini Round-Robin quản lý xoay vòng nhiều API keys
│   │   ├── processor.py         # Xử lý kết quả trả về từ Gemini và cập nhật state
│   │   ├── prompt.py            # System prompt tối ưu hóa trích xuất thuộc tính phòng
│   │   └── pipeline.py          # Runner bóc tách LLM độc lập
│   └── ml/                      # Module Machine Learning v2 định giá phòng trọ Toàn Quốc (19 features, Weighted SpatialTE, Mondrian CQR)
├── schema/
│   ├── enums.py                 # Danh mục chuẩn canonical (RoomType, AmenityCode, Amenities)
│   └── listing.py               # Pydantic schemas (Signal, Amenities, Safety, ConceptScores)
├── spiders/
│   ├── base.py                  # Lớp Base Spider trừu tượng (tự động điều phối async_crawl, atomic checkpoint)
│   ├── nhatot.py                # Crawler Chợ Tốt / Nhà Tốt API (async_crawl_regions & async_verify với asyncio.Semaphore)
│   └── phongtro123.py           # Khung mở rộng (stub) PhongTro123 kế thừa BaseSpider (sẵn sàng cấu hình selectors)
├── utils/
│   ├── count_token.py           # Đếm token đầu vào cho LLM
│   ├── http.py                  # Client HTTP với Retry & Exponential Backoff
│   └── parser.py                # Bóc tách và chuẩn hóa dữ liệu thô từ payload API (kèm bedrooms, bathrooms)
├── tests/                       # 174 Unit & Integration tests (Async Spider/Semaphore, Scheduler, Schema, Staging DB, Transform, ML v2)
├── staging_db.py                # SQLite Staging DB interface & schema (WAL mode + threading.RLock an toàn đa luồng)
├── main.py                      # CLI điều khiển chính của Crawler
├── scheduler.py                 # Cron Job Scheduler Daemon (daily_crawl 02:00 & weekly_verify Chủ Nhật 04:00)
├── pyproject.toml / uv.lock     # Quản lý phụ thuộc uv
├── README.md                    # Tài liệu hướng dẫn chi tiết
└── requirements.txt             # Danh sách thư viện phụ thuộc
```

---

## ⚙️ 4. Cài Đặt Môi Trường

### 4.1. Yêu cầu hệ thống
- Python `>= 3.11`
- RAM tối thiểu 8GB (khuyến nghị 16GB nếu chạy embedding trên GPU hoặc CPU)
- Khuyến nghị GPU hỗ trợ CUDA (nếu sinh embedding ngoại tuyến tốc độ cao)

### 4.2. Cài đặt thư viện
```bash
# Sử dụng pip
pip install -r crawler/requirements.txt

# Hoặc sử dụng uv (khuyến nghị - tốc độ cao)
cd crawler && uv sync && cd ..
```

### 4.3. Cấu hình biến môi trường
Tạo file `.env` tại thư mục gốc dự án hoặc trong thư mục `crawler/`:
```env
# API Keys Google Gemini (lấy từ Google AI Studio, tiền tố AIzaSy..., ngăn cách bằng dấu phẩy để chạy xoay vòng round-robin)
GEMINI_API_KEYS="AIzaSyA...,AIzaSyB...,AIzaSyC..."

# Kết nối cơ sở dữ liệu PostgreSQL (chứa extension pgvector)
DATABASE_URL="postgresql://postgres:postgres@localhost:5432/smart_housing_db"

# (Tùy chọn) Cấu hình Asynchronous Concurrency (asyncio.Semaphore) & Scheduler
CRAWL_MAX_CONCURRENT_REGIONS=2
VERIFY_MAX_CONCURRENCY=5
SCHEDULER_DAILY_CRAWL_TIME="02:00"
SCHEDULER_WEEKLY_VERIFY_DAY="sun"
SCHEDULER_WEEKLY_VERIFY_TIME="04:00"
```

> [!NOTE]
> - `GEMINI_API_KEYS`: Bắt buộc là API key hợp lệ lấy từ [Google AI Studio](https://aistudio.google.com/). Nếu chỉ có 1 key, bạn có thể gán `GEMINI_API_KEY="AIzaSy..."`.
> - Hệ thống có cơ chế Round-Robin tự động phát hiện chạm hạn ngạch (Rate Limit/429) để chuyển sang key tiếp theo.

---

## 🚀 5. Hướng Dẫn Sử Dụng Chi Tiết

Hệ thống hỗ trợ 3 cách vận hành: **Chạy trọn gói (End-to-End)**, **Chạy tách biệt từng bước (Step-by-Step)** và **Chạy tự động theo lịch (Cron Job Scheduler)**.

---

### 🌟 Lựa chọn 1: Chạy nhanh bằng Preset CLI (Khuyến nghị)

Không cần phải nhớ cấu hình phức tạp, bạn có thể chạy nhanh các tác vụ phổ biến:

```powershell
# 1. Cào cơ bản (Mặc định: 5 trang/vùng toàn quốc --region all, lưu staging & chạy ETL nạp DB):
python crawler/main.py

# 2. Trọn gói từ A-Z (Cào + LLM + ML Price Score + Embedding E5 + Nạp PostgreSQL):
python crawler/main.py --full

# 3. Tùy chỉnh số trang hoặc khu vực mong muốn:
python crawler/main.py --pages 10 --region hcm
```

| Tham số | Ý nghĩa | Mặc định |
|---|---|---|
| `--full` | **Trọn gói A-Z**: Tự động bật **LLM Gemini** + **ML Price Score** + **Embedding E5** + **Nạp PostgreSQL** (`db`) | `False` |
| `--pages` | Số trang cần cào (mỗi trang ~50 tin) | `5` |
| `--region` | Khu vực (`hcm`, `hanoi`, `danang`, `binhduong`, `dongnai`, `cantho`, `all` — khi `all` tự động cào song song đa vùng qua `asyncio.Semaphore`) | `all` |
| `--mode` | Chế độ: `resume` (cào tiếp), `update` (tin mới), `verify` (kiểm tra tin cũ) | `resume` |
| `--no-clean` | Tắt ETL (chỉ cào thô và lưu vào staging.db) | `False` |
| `--limit` | Số lượng tin cũ kiểm tra khi chạy `--mode verify` | `50` |
| `--source` | Nguồn dữ liệu (`nhatot`, `phongtro123`, `all`) | `nhatot` |

---

### 🧩 Lựa chọn 2: Chạy tách rời từng bước (Step-by-Step Modular)

Thích hợp khi muốn debug riêng lẻ từng module hoặc tiết kiệm token LLM:

#### 🔹 Bước 1: Thu thập dữ liệu thô (Data Crawling)
```powershell
# Cào tin lưu vào crawler/data/raw/staging.db (tắt clean tự động để xử lý sau):
python crawler/main.py --source nhatot --mode resume --region hcm --pages 10 --no-clean

# Quét cập nhật tin mới hằng ngày (Update mode - tự dừng khi gặp tin cũ):
python crawler/main.py --source nhatot --mode update --region hcm --pages 5 --no-clean

# Kiểm tra tính khả dụng của tin cũ trong database (Verify mode):
python crawler/main.py --source nhatot --mode verify --limit 100
```

#### 🔹 Bước 2: Bóc tách thuộc tính ngữ nghĩa bằng LLM (LLM Extraction)
Sử dụng LLM (`gemini-3.5-flash-lite` mặc định) với Dynamic Token Chunking và Checkpoint chịu lỗi:
```powershell
python -m crawler.model.llm.pipeline --max-tokens 2500 --rpm-delay 4.0
```
- **Dynamic Token Chunking**: Gom tự động các tin đăng thành từng chunk tối đa 2500 tokens để tối ưu chi phí và bám sát ngữ cảnh.
- **Round-Robin Multi-Key**: Xoay vòng các API key tự động khi chạm rate limit/quota.
- **Fault-Tolerant Checkpoint**: Lưu trạng thái vào `checkpoint_reports.jsonl`. Nếu bị ngắt kết nối mạng hoặc tắt giữa chừng, lần chạy sau sẽ tự động bỏ qua các bài đã xong mà không tốn thêm token hay thời gian gọi lại.

#### 🔹 Bước 3: Chạy Pipeline ETL, Sinh Embedding & Nạp Dữ Liệu
Điều phối qua CLI `crawler/etl/pipeline.py`:
```powershell
# Chạy trọn gói (LLM + ML Price Score + E5 Embedding + nạp PostgreSQL) cho các tin chưa xử lý:
python crawler/etl/pipeline.py --full

# Bật chọn lọc (tính điểm giá ML + sinh vector embedding + nạp PostgreSQL):
python crawler/etl/pipeline.py --dest db --price --embed

# Xử lý lại toàn bộ dữ liệu trong Staging DB kèm lưu file trung gian JSONL:
python crawler/etl/pipeline.py --all --price --embed --save-intermediate
```

| Tham số | Ý nghĩa | Mặc định |
|---|---|---|
| `--dest` | Đích nạp dữ liệu (`db` hoặc `postgres`) | `db` |
| `--full` | Bật trọn gói: `--llm` + `--price` + `--embed` + nạp PostgreSQL | `False` |
| `--llm` | Bật bóc tách tiện ích/an ninh bằng Gemini LLM | `False` |
| `--price` | Kích hoạt mô hình ML `PriceEvaluator` tự động tính điểm `price_score` | `False` |
| `--embed` | Kích hoạt mô hình `intfloat/multilingual-e5-base` sinh vector 768 chiều | `False` |
| `--all` | Xử lý toàn bộ dữ liệu trong Staging DB (mặc định chỉ xử lý tin chưa qua ETL `is_processed = 0`) | `False` |
| `--limit` | Giới hạn số bản ghi xử lý (tiện debug nhanh) | `None` |
| `--save-intermediate` | Lưu thêm file trung gian JSONL sau bước Transform/Embed | `False` |

---

### ⏰ Lựa chọn 3: Chạy Tự Động Bằng Cron Job Scheduler (`crawler/scheduler.py`)

Dùng cho vận hành nền tự động hằng ngày (`daily_crawl` 02:00 AM) và kiểm tra tin cũ hằng tuần (`weekly_verify` Chủ Nhật 04:00 AM):

```powershell
# Khởi chạy Scheduler Daemon (chạy nền liên tục, có Non-overlapping Lock & Graceful Shutdown)
.\crawler\.venv\Scripts\python.exe crawler/scheduler.py

# Kích hoạt chạy ngay tức thì để demo/kiểm thử (không cần đợi đến giờ hẹn)
.\crawler\.venv\Scripts\python.exe crawler/scheduler.py --run-now update --pages 1 --no-clean
```

| Tham số `scheduler.py` | Ý nghĩa | Mặc định |
|---|---|---|
| `--run-now` | Chạy ngay 1 job (`daily`, `update`, `verify`, `weekly`) | `None` (chạy Daemon) |
| `--pages` | Ghi đè số trang cào cho job hằng ngày | `SCHEDULER_DAILY_PAGES` (`3`) |
| `--limit` | Ghi đè số tin tối đa khi chạy kiểm tra trạng thái | `SCHEDULER_VERIFY_LIMIT` (`100`) |
| `--region` | Khu vực cào (`hcm`, `hanoi`, ..., `all`) | `SCHEDULER_DEFAULT_REGION` (`all`) |
| `--source` | Nguồn dữ liệu (`nhatot`, `phongtro123`, `all`) | `SCHEDULER_DEFAULT_SOURCE` (`all`) |
| `--no-clean` | Tắt ETL sau khi cào (chỉ lưu dữ liệu thô vào `staging.db`) | `False` |
| `--poll-interval` | Chu kỳ (giây) kiểm tra lịch hẹn | `1.0` |

> [!NOTE]
> **Kiến trúc Concurrency (`asyncio.Semaphore`) & An toàn Rate Limit:**
> - **Crawl đa vùng (`async_crawl_regions`):** `BaseSpider.run()` tự động kích hoạt `async_crawl()` khi spider con override; riêng `NhaTotSpider` với `--region all` chạy song song đa tỉnh qua `asyncio.Semaphore(CRAWL_MAX_CONCURRENT_REGIONS)` (mặc định `2`), ghi `staging.db` qua `threading.RLock` và lưu checkpoint nguyên tử (`os.replace`).
> - **Verify bất đồng bộ (`async_verify`):** Quét trạng thái tin cũ song song qua `asyncio.Semaphore(VERIFY_MAX_CONCURRENCY)` (mặc định `5`) kèm anti-ban jitter.
> - **LLM Extraction (`crawler/model/llm/pipeline.py`):** Cố tình giữ **chạy tuần tự (sequential)** để tránh vượt ngưỡng rate limit của Gemini API.

---

## 🧠 6. Mô Hình Embedding & Cơ Chế Biểu Diễn Ngữ Nghĩa

### 6.1. Mô hình được lựa chọn: `intfloat/multilingual-e5-base`
- **Kiến trúc**: Transformer-based encoder (12 layers, hidden size 768).
- **Kích thước vector**: **768 chiều** (tương thích chuẩn `vector(768)` trong PostgreSQL pgvector).
- **Lý do lựa chọn**:
  - Đứng top đầu bảng xếp hạng MTEB đa ngữ cho tác vụ Retrieval & Reranking.
  - Hiểu sâu sắc tiếng Việt thực tế (xử lý tốt từ ngữ viết tắt bất động sản như `p.trọ`, `kcc`, `ml`, `wc riêng`, `gác lửng`...).
  - Mã nguồn mở, chạy offline mượt mà trên CPU/GPU, không phụ thuộc API trả phí bên ngoài.

### 6.2. Quy tắc tiền tố E5 (Prefix Contract)
Mô hình E5 áp dụng kiến trúc bi-encoder bất đối xứng, bắt buộc sử dụng tiền tố chuẩn:
- **Khi lưu trữ dữ liệu phòng (Offline)**: Thêm tiền tố `passage: ` vào văn bản tài liệu.
- **Khi người dùng tìm kiếm (Online Query)**: Thêm tiền tố `query: ` vào câu truy vấn.

### 6.3. Cấu trúc văn bản làm giàu ngữ cảnh (5-Block Rich Text with Embedding Metadata)
Trước khi đưa vào mô hình embedding, dữ liệu được hàm `build_enriched_embedding_text` chuẩn hóa và đóng gói thành 5 khối ngữ cảnh. Đặc biệt, các **Embedding Metadata** (`landmarks_nearby`, `extra_amenities`, `rules_and_lifestyle`) được tự động khử trùng lặp bảo toàn thứ tự:
```text
passage: Vị trí: Đường Quang Trung, Phường 10, Quận Gò Vấp, Hồ Chí Minh (Gần: ĐH Văn Lang, Chợ Hạnh Thông Tây)
Loại phòng: Căn hộ chung cư | 2 phòng ngủ | 2 phòng tắm | Diện tích: 65.0m2 | Giá thuê: 8,500,000 VND/tháng
Tiện ích: máy lạnh, gác lửng, toilet riêng, kệ bếp, chỗ để xe, view Landmark 81
Quy định & Môi trường: giờ giấc tự do, không chung chủ, cho nuôi thú cưng
Mô tả chi tiết:
Căn hộ mới bàn giao sạch đẹp, giờ giấc tự do, có máy lạnh inverter tiết kiệm điện...
```

---

## 🛡️ 7. Cơ Chế Chống Ảo Giác & Đánh Giá Tiện Nghi (Concept Scores)

### 7.1. Evidence Verification (Kiểm Định Bằng Chứng)
Mỗi tín hiệu trích xuất bởi LLM (`Signal`) gồm 2 trường:
- `value`: `yes` | `no` | `unknown`
- `evidence`: Trích dẫn **nguyên văn** từ bài viết gốc.

Bộ xác thực `verify_evidence` so khớp trực tiếp đoạn `evidence` vào văn bản gốc:

$$\text{Evidence} \notin \text{RawText} \implies \text{Value} = \text{Unknown}$$

*(Nếu bằng chứng không khớp chính xác từng ký tự trong văn bản gốc $\implies$ tự động hạ cờ về `unknown`)*. Cơ chế này loại bỏ hoàn toàn hiện tượng mô hình "suy đoán mò" hoặc bịa tiện ích không có thực.

### 7.2. Thang Điểm Tiện Nghi Tổng Thể v2 (`amenity_overall_score`)
Để giải quyết bài toán **Score Flattening** và phản ánh đúng kỳ vọng từng phân khúc phòng, hệ thống dùng bộ trọng số 100 điểm riêng cho 5 loại phòng (`ROOM`, `STUDIO`, `APARTMENT`, `SLEEPBOX`, `WHOLE_HOUSE`) tại `crawler/schema/listing.py`:
- **Phân bổ trọng số theo loại phòng (`AMENITY_WEIGHTS_BY_ROOM_TYPE`, tổng = 100đ):** Ví dụ với `ROOM`: `private_wc` (18), `aircon` (18), `kitchen` (12), `furniture` (12), `window_balcony` (10), `washing_machine` (8), `fridge` (8), `mezzanine` (8), `parking` (6); còn `STUDIO`/`APARTMENT` thay `mezzanine` bằng `elevator` (4) và tăng trọng số `furniture`/`fridge`/`washing_machine`.
- **Suy luận cấu trúc hiển nhiên (chỉ khi `unknown`, không ghi đè `"no"`):** `STUDIO`/`APARTMENT`/`WHOLE_HOUSE` (hoặc `bathrooms >= 1` ngoài `SLEEPBOX`) tự động suy `private_wc = yes`; `APARTMENT`/`WHOLE_HOUSE` suy `kitchen = yes`; `APARTMENT` suy `elevator`/`parking = yes`; `raw_furnishing_code in (1, 2)` suy `furniture = yes`.
- **Sàn nội thất 80% & điểm thưởng (`<= 10đ`):** Khi `raw_furnishing_code in (1, 2)` hoặc mô tả nêu *"full nội thất"* (trừ `SLEEPBOX`), cụm 4 thiết bị (`furniture`, `aircon`, `fridge`, `washing_machine` không bị đánh dấu `"no"`) được bù tối thiểu đạt `80%` điểm cụm; cộng thưởng tối đa `10đ` cho `free_hours` (+3), `no_shared_landlord` (+3), `pet_allowed` (+2), `elevator` ở `ROOM`/`WHOLE_HOUSE` (+5/+4), `mezzanine` ở `STUDIO`/`WHOLE_HOUSE` (+4), tiện ích cao cấp `P_PREMIUM_EXTRA` (+5).

$$\text{AmenityScore} = \text{clip}\left(\frac{\text{earned} + \min(10,\ \text{bonus})}{100},\ 0.0,\ 1.0\right)$$

### 7.3. Thang Điểm An Ninh v2 (`safety_score` — Concave Bell-Curve)
Điểm an ninh v2 kết hợp điểm nền nhẹ theo loại phòng (`SAFETY_BASELINE_BY_ROOM_TYPE`: `SLEEPBOX=0.26`, `ROOM=0.30`, `STUDIO=0.34`, `WHOLE_HOUSE=0.36`, `APARTMENT=0.40`) với đường cong lợi ích cận biên giảm dần từ bằng chứng an ninh xác thực (thu hồi deterministic khi `"unknown"`, tuyệt đối không ghi đè `"no"`):
- **Trọng số bằng chứng (`ev_raw`):** `fingerprint_lock` (`0.28`), `camera` (`0.25`), `guard` (`0.22`), `safe_area` (`0.18`), cộng thưởng PCCC `P_PCCC` (`+0.14`) và cổng/khóa riêng `P_GATE_LOCK` (`+0.12` khi chưa có `fingerprint_lock`).
- **Công thức tổng hợp:**
  $$\text{ev\_gain} = 0.62 \cdot \min\left(1.0,\ \frac{\text{ev\_raw}}{0.85}\right)^{0.68}, \quad \text{SafetyScore} = \text{clip}(\text{base} + \text{ev\_gain},\ 0.0,\ 1.0)$$

### 7.4. Thang Điểm Thẩm Định Giá Thị Trường (`price_score` từ Machine Learning)
Thay vì sử dụng phép chia đơn giá thô (`price / m²`) vốn không phản ánh đúng giá trị tiện nghi và vị trí vi mô, hệ thống tích hợp mô hình Machine Learning Conformal Prediction (`PriceEvaluator`):

1. **Dự đoán khoảng tin cậy giá thị trường**: $[P_{\text{low}}, P_{\text{high}}]$ và giá trị kỳ vọng $P_{\text{mid}}$.
2. **Tính tâm khoảng và biên dao động trong không gian logarit**:
   $$\mu = 0.5 \cdot \ln(1 + P_{\text{mid}}) + 0.5 \cdot \frac{\ln(1 + P_{\text{low}}) + \ln(1 + P_{\text{high}})}{2}, \quad \sigma = \max\left(\frac{\ln(1 + P_{\text{high}}) - \ln(1 + P_{\text{low}})}{2}, 10^{-6}\right)$$
3. **Tính độ lệch chuẩn logarit ($z$-score)**:
   $$z = \frac{\ln(1 + P_{\text{actual}}) - \mu}{\sigma}$$
4. **Chuẩn hóa thang điểm `price_score` $\in [0.0, 1.0]$**:
   $$\text{PriceScore} = \frac{\text{clip}(50 - 25 \cdot z,\ 0,\ 100)}{100}$$

Kèm phân loại nhận định thị trường (`verdict`: *"Rất rẻ so với thị trường"*, *"Hợp lý"*, *"Đắt hơn thị trường"*...) phục vụ thuật toán Multi-Criteria Re-ranking.

---

## 🗄️ 8. Schema Cơ Sở Dữ Liệu PostgreSQL (pgvector)

Khi chạy `--dest db`, loader tự động nạp và liên kết các bảng:
- `cities`, `districts`, `wards`: Hệ thống địa danh phân cấp hành chính.
- `room_types`: Danh mục loại hình phòng (`ROOM`, `STUDIO`, `APARTMENT`, `SLEEPBOX`, `WHOLE_HOUSE`).
- `users`: Thông tin người đăng tin (chủ trọ/môi giới).
- `listings`: Thông tin cốt lõi bài đăng (giá, diện tích, `bedrooms`, `bathrooms` trích xuất kết hợp từ raw parser Chợ Tốt & `LLM numeric`, tiền cọc, toạ độ, trạng thái `is_active` / `status` / `last_checked_at`, `price_score`, `concept_scores`).
- `listing_embeddings`: Bảng chứa vector `vector(768)` liên kết `1-1` với `listings`, hỗ trợ lập chỉ mục **HNSW** (`vector_cosine_ops`) để tìm kiếm ngữ nghĩa theo Cosine Similarity dưới 10ms.

---

## 🧪 9. Kiểm Thử (Unit Tests)

Thư mục `crawler/tests/` cung cấp bộ kiểm thử toàn diện:
```powershell
# Chạy toàn bộ test của module crawler (từ thư mục gốc dự án)
.\crawler\.venv\Scripts\pytest.exe crawler/tests -q
```

Danh sách các test suite chính:
- `test_async_spider.py`: Kiểm tra `asyncio.Semaphore` cho `async_verify` & `async_crawl_regions`, routing qua `BaseSpider.run()`, SQLite lock và checkpoint atomic.
- `test_scheduler.py`: Kiểm tra `HomigoScheduler`, Non-overlapping Lock và chế độ `--run-now`.
- `test_listing_schema.py`: Kiểm tra Pydantic validation, evidence verification và thang điểm concept scores.
- `test_staging_db.py`: Kiểm tra tính toàn vẹn SQLite WAL + `RLock`, khử trùng lặp và chuyển đổi trạng thái `is_processed`.
- `test_transform.py`: Kiểm tra làm sạch văn bản, bóc tách `bedrooms`/`bathrooms`, chuyển đổi kiểu dữ liệu, khử trùng lặp, tích hợp embedding metadata và ML price score.
- `test_run_pipeline_chunking.py`: Kiểm tra bộ bóc tách token chunking tuần tự và cơ chế checkpoint phục hồi.
- `test_ml_v2_qa_independent.py`: Kiểm thử độc lập mô hình ML v2 định giá & tính nhất quán PostgreSQL.

---

## 🎓 10. Đóng Góp Kỹ Thuật Cho Báo Cáo Khóa Luận

1. **Kiến trúc Staging 2 tầng tách biệt**: Tách bạch hoàn toàn giữa tốc độ cào thô (I/O bounded) và tốc độ xử lý LLM/Embedding (Compute bounded).
2. **Kỹ thuật Dynamic Token Chunking**: Đóng gói danh sách phòng trọ vừa khít ngưỡng token cho phép xử lý lô lớn qua LLM mà không vượt quota.
3. **Evidence-based Factuality Verification**: Kỹ thuật xác thực nguồn gốc giúp đưa tỷ lệ ảo giác của LLM về 0% đối với các tiện ích cốt lõi.
4. **Giải pháp Score Flattening Mitigation**: Đổi mới công thức tính điểm tích lũy giúp phân hóa độ hấp dẫn của phòng trọ rõ nét, phục vụ hiệu quả cho mô hình Machine Learning Ranking.
5. **Mô hình Thẩm Định Giá Conformal ML (`price_score`)**: Thay thế tư duy tính đơn giá thô bằng mô hình dự đoán khoảng tin cậy giá thị trường, nâng cấp hệ thống thành nền tảng hỗ trợ ra quyết định thông minh.
