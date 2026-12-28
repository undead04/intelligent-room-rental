# 🛠️ Kiến Trúc Công Nghệ (Tech Stack)

Tài liệu này tổng hợp toàn bộ công nghệ, thư viện, cổng giao tiếp và môi trường runtime của 4 dịch vụ độc lập trong hệ thống **Homigo — Hỗ trợ Ra quyết định Tìm kiếm Phòng trọ Thông minh**.

---

## 1. 🌐 Tổng Quan 4 Dịch Vụ Độc Lập

```mermaid
flowchart TD
    UserClient["Người dùng (Web Browser)"] -->|HTTP / JSON| Frontend["frontend (Port 3000)<br/>Next.js 16 + React 19 + TypeScript"]
    UserClient -->|SSE Stream / Chat| AiAgent["ai-agent (Port 8001)<br/>FastAPI + LangGraph"]
    
    Frontend -->|REST API| Backend["backend (Port 8000)<br/>FastAPI + Hybrid Search + Reranker"]
    Frontend -->|REST / SSE| AiAgent
    
    AiAgent -->|Tra cứu dữ liệu qua REST| Backend
    
    Backend -->|SQLAlchemy / pgvector| Postgres[("PostgreSQL 16 + pgvector<br/>Port 5432")]
    
    Crawler["crawler<br/>ETL + LLM + ML Pipeline"] -->|Staging data| Sqlite[("SQLite staging.db<br/>(WAL Mode)")]
    Crawler -->|Nạp dữ liệu & Embeddings| Postgres
    
    Crawler -.->|Chia sẻ cache mô hình| ModelsCache[("models_cache/<br/>intfloat/multilingual-e5-base")]
    Backend -.->|Chia sẻ cache mô hình| ModelsCache
```

---

## 2. 📦 Chi Tiết Từng Dịch Vụ

### 2.1. `backend/` — Core API & Hybrid Search Service
* **Cổng (Port):** `8000`
* **Môi trường ảo:** `backend/.venv` (Python 3.11+)
* **Framework:** FastAPI, Uvicorn, Pydantic v2 (`pydantic-settings`).
* **Cơ sở dữ liệu & Tìm kiếm:**
  * PostgreSQL 16 kết hợp extension `pgvector`
  * SQLAlchemy 2.0 (kèm connection pooling `QueuePool`)
  * `psycopg2-binary`
* **AI & Machine Learning:**
  * `sentence-transformers` (`intfloat/multilingual-e5-base`)
  * PyTorch
* **Geocoding & Middleware:**
  * Multi-Provider Geocoding (`Google Places API (New)` → `Geoapify` → `DB Listing Centroid` + SQLite WAL `backend/data/geocode_cache.sqlite` khóa `v5`, TTL 30 ngày).
  * 3 Middlewares (`app/main.py`): `SQLInjectionMiddleware`, `RateLimitMiddleware`, `RequestLoggingMiddleware`.
* **Kiến trúc mã nguồn:**  
  `controllers` $\rightarrow$ `services` (bao gồm `reranker.py` MCDM 5 tiêu chí) $\rightarrow$ `repositories` (Hybrid Search 70% Dense + 30% Sparse FTS) $\rightarrow$ `models` / `schemas`.

---

### 2.2. `ai-agent/` — LangGraph Decision Support Agent
* **Cổng (Port):** `8001`
* **Môi trường ảo:** `ai-agent/.venv` (Python 3.11+)
* **Framework & Agent:**
  * FastAPI (hỗ trợ REST API & Server-Sent Events - SSE Streaming)
  * `langgraph` (State Machine 8 nodes)
  * `langchain`, `langchain-openai`
* **Lưu trữ & Mạng:**
  * SQLite (`sessions.db` - lưu vết hội thoại đa phiên)
  * HTTPX (`httpx.Client` đồng bộ dùng chung có connection pool)
  * **OSRM Table API** (`tools/routing_service.py` — khoảng cách & thời gian đường bộ tầng 2 kèm TTL cache và fallback Haversine, bật mặc định qua `ENABLE_ROAD_DISTANCE=true`)
  * Pydantic v2, PyYAML
* **Khởi tạo LLM & Cấu hình (Hỗ trợ BYOK Stateless):**
  * Cấu hình tập trung duy nhất tại `core/config.py` (search limits, bán kính, session limits, temperatures, retry limits, env settings, `REQUIRE_USER_API_KEY`, `GEMINI_MODEL_NAME`, `GEMINI_BASE_URL`).
  * Khởi tạo 1 Cloud LLM duy nhất qua `core/llm.py`: `get_llm()` (mặc định `temperature = 0.3` cho sinh văn bản; riêng NLU/Critic dùng `temperature = 0.0` và nâng `0.3` khi NLU retry).
  * **Chế độ BYOK (Bring Your Own Key):** Client truyền Gemini API Key cá nhân qua header HTTP `X-Gemini-Api-Key` cho `/api/v1/chat` và `/api/v1/chat/stream`. Backend dùng `ContextVar` cô lập theo từng request (không lưu `sessions.db`, không ghi log/trace qua `redact_sensitive_data`, không cache LLM hoặc `_agent()` khi có user key) và gọi model mặc định `gemini-3.5-flash-lite` qua OpenAI-compatible endpoint của Google Gemini (`https://generativelanguage.googleapis.com/v1beta/openai/`). Khi bật `REQUIRE_USER_API_KEY=true` trên production, thiếu header sẽ trả HTTP `401` (`MISSING_API_KEY`); ở local mặc định `false` vẫn fallback `.env`.

---

### 2.3. `frontend/` — Giao Diện Người Dùng (User Interface)
* **Cổng (Port):** `3000`
* **Môi trường:** Node.js 20+, npm
* **Framework & Thư viện UI:**
  * Next.js 16 (App Router, Turbopack)
  * React 19, TypeScript 5
  * Tailwind CSS v4
  * Custom SVG Radar Map (`RoomMapPanel`) & Google Maps Embed (`<iframe>` tại `LocationMap` và tab Google Map của `RoomMapPanel`)
* **Nguyên tắc Type-safety:**
  * Định nghĩa DTO trong `src/types/dto/` khớp 1-1 với Schema của `backend` và `ai-agent`. Tuyệt đối không dùng kiểu `any` bừa bãi.

---

### 2.4. `crawler/` — Thu Thập Dữ Liệu, ML Định Giá & ETL Pipeline
* **Môi trường ảo:** `crawler/.venv` (Python 3.13+)
* **Cơ sở dữ liệu Staging:** SQLite (`crawler/data/raw/staging.db`, chế độ WAL mode + Normal Synchronous).
* **AI & Machine Learning:**
  * Google GenAI SDK (Gemini, mặc định `gemini-3.5-flash-lite`, tùy chỉnh qua `GEMINI_MODEL`) trích xuất đặc trưng bài đăng chống ảo giác (`verify_evidence`).
  * LightGBM + XGBoost Ensemble kèm Mondrian Conformal Prediction (Thẩm định giá thuê & khoảng tin cậy).
  * `sentence-transformers` sinh vector ngữ nghĩa 768 chiều.
  * Pandas, NumPy, PyArrow.
* **Cơ chế dùng chung:**
  * Tận dụng chung thư mục cache mô hình tại `models_cache/` với `backend` để tránh tải lại model.

---

## 3. ⚡ Bảng Lệnh Chuẩn (Standard Commands)

### 3.1. Khởi Chạy Từng Dịch Vụ
```powershell
# 1. Khởi chạy CSDL PostgreSQL (Docker)
docker start homigo-postgres

# 2. Khởi chạy Backend API (Port 8000)
.\backend\.venv\Scripts\python.exe backend/run.py

# 3. Khởi chạy AI Agent Service (Port 8001)
.\ai-agent\.venv\Scripts\python.exe ai-agent/main.py

# 4. Khởi chạy Frontend UI (Port 3000)
cd frontend; npm run dev

# 5. Khởi chạy Crawler Cron Job Scheduler Daemon (Lập lịch cào hàng ngày & kiểm tra tin hàng tuần)
.\crawler\.venv\Scripts\python.exe crawler/scheduler.py

# (Tùy chọn) Kích hoạt chạy ngay Demo cào dữ liệu tức thì (không cần đợi đến giờ hẹn)
.\crawler\.venv\Scripts\python.exe crawler/scheduler.py --run-now update --pages 1 --no-clean
```

### 3.2. Kiểm Thử & Kiểm Tra Lỗi (Verification)
```powershell
# Kiểm thử AI Agent
.\ai-agent\.venv\Scripts\pytest.exe ai-agent/tests -q

# Kiểm thử Backend
.\backend\.venv\Scripts\pytest.exe backend/tests -q

# Kiểm thử Crawler & ETL
.\crawler\.venv\Scripts\pytest.exe crawler/tests -q

# Kiểm tra Frontend Node unit tests (27 tests), Type-check & Lint
cd frontend
node --test src/app/tim-kiem-ai/_components/roomMapUtils.test.mjs src/app/tim-kiem-ai/_components/snapshotUtils.test.mjs src/app/tim-kiem-ai/_components/traceUtils.test.mjs src/lib/storage/favorites.test.mjs src/lib/storage/geminiKey.test.mjs src/lib/utils/amenities.test.mjs
npm run lint; npx tsc --noEmit
cd ..
```

