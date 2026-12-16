# 0003: Phân Quyền Công Cụ & State Machine 8 Nodes (LangGraph)

- **Trạng thái:** Accepted (Updated)
- **Ngày quyết định:** 2026-10-25
- **Cập nhật lần cuối:** 2026-11-28
- **Phạm vi:** `ai-agent/graph/builder.py`, `ai-agent/tools/registry.py`, `ai-agent/safety/`, `ai-agent/graph/tracing.py`

---

## 1. Bối Cảnh (Context)
Các AI Chatbot dạng ReAct đơn giản thường gặp phải 2 lỗi nghiêm trọng:
1. **Ảo giác phòng trọ (Hallucination):** Tự bịa ra địa chỉ, giá thuê, tiền cọc hoặc mã phòng không có thật trong cơ sở dữ liệu.
2. **Loạn tool calling:** LLM gọi bừa các công cụ không đúng ngữ cảnh (ví dụ gọi lại tìm kiếm khi chỉ hỏi tiếp hoặc chuyển trang) hoặc rơi vào vòng lặp vô tận khi truy vấn mơ hồ.

---

## 2. Quyết Định (Decision)
1. **Kiến trúc State Machine 8 Nodes (`ai-agent/graph/builder.py`):**
   Điều phối luồng tuần tự, phân nhánh có điều kiện và hỗ trợ đa mệnh đề (`TurnPlan`) qua 8 node cố định:
   - `guardrail_node` $\rightarrow$ `understand_node` $\rightarrow$ `clarification_node` / `advisory_node` / `retrieval_node` / `decision_node` $\rightarrow$ `verify_node` $\rightarrow$ `formatter_node`.
2. **Tool Partitioning (Phân vùng công cụ nghiêm ngặt — `ai-agent/tools/registry.py`):**
   - `retrieval_node`: Chỉ được cấp `RETRIEVAL_TOOLS` (`search_rooms`).
   - `decision_node`: Chỉ được cấp `DETAIL_TOOLS` (`get_listing_detail`, ưu tiên đọc State/Cache trước khi fallback HTTP).
   - `advisory_node`: Chỉ được cấp `ADVISORY_TOOLS` (`list_housing_skills`, `consult_housing_skill`, `get_market_price_stats`).
   - `guardrail_node`, `clarification_node`, `formatter_node`: **`0` Tools**, triệt tiêu ảo giác tool calls.
3. **Self-RAG Grounding 3 Tầng, DoD Verifier & Trace Cô Lập (`ai-agent/safety/` & `graph/tracing.py`):**
   - `verify_node` chạy kiểm chứng 3 tầng theo chi phí tăng dần (`schema_format` $\rightarrow$ `business_rule` $\rightarrow$ `external_cross_check`) kết hợp `DoD Verifier` độc lập (`safety/dod_verifier.py`) đọc trực tiếp trên `HousingAgentState` và `TraceStore` JSONL cô lập đã đóng băng (`deep_freeze`).
   - Khi phát hiện sai lệch hoặc thiếu điều kiện DoD, hệ thống thực thi hành vi xác định (`retry <= 2`, `ask_user`, `fallback_template`, hoặc `stop_and_report`).

---

## 3. Hệ Quả & Đánh Đổi (Consequences)
- **Tích cực:** Giảm hơn 65% token overhead do không nạp toàn bộ schema tool vào mọi bước; phát hiện `100%` (`480/480`) lỗi tiêm số liệu ở tầng Grounding và giữ `0.0%` lỗi lọt tới người dùng trong Ablation E2E (`E_full`).
- **Đánh đổi:** Luồng xử lý nhiều bước có độ trễ cao hơn ReAct đơn lượt, được khắc phục bằng SSE Streaming, tái sử dụng `RoomItem`/`room_details_cache` giảm HTTP calls và phân trang trên `paged_rooms` (`0` gọi lại Vector Search).

