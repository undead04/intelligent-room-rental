# 🤖 AI Agent Module — Smart Housing Decision Support (`ai-agent/`)

Module **AI Agent (`ai-agent/`)** đóng vai trò là bộ não tư vấn và hỗ trợ ra quyết định của hệ thống **Homigo**. Được xây dựng trên nền tảng **LangGraph 8-Node State Machine**, kết hợp mô hình **Intent-Aware Dynamic MCDM (Ra quyết định đa tiêu chí thích ứng theo ý định)**, **Multi-Turn Preference Memory**, **Dynamic Skill Discovery** và **Guardrails Security**.

---

## 🏗️ 1. Kiến Trúc Máy Trạng Thái 8-Node (`graph/builder.py` & `safety/grounding.py`)

```mermaid
flowchart LR
    START["User Message"] --> N1["1. guardrail_node<br/>(0 Tools)"]
    N1 -->|Vi phạm| N8["8. formatter_node"]
    N1 -->|An toàn| N2["2. understand_node<br/>(NLU + Off-Topic Guard + Multi-Intent TurnPlan + Dynamic Weights)"]
    N2 -->|Tư vấn / Skill| N4["4. advisory_node<br/>(ADVISORY_TOOLS)"]
    N2 -->|Thiếu thông tin / Mơ hồ| N3["3. clarification_node<br/>(0 Tools)"]
    N2 -->|"Chào hỏi / Ngoài phạm vi / Vượt biên (direct_reply)"| N8
    N2 -->|"Hỏi phòng cũ / Phân trang (page_navigation)"| N6["6. decision_node<br/>(DETAIL_TOOLS + Cache + Phân tích trang)"]
    N2 -->|Đủ tiêu chí tìm kiếm| N5["5. retrieval_node<br/>(RETRIEVAL_TOOLS)"]
    N5 --> N6
    N5 -->|ambiguous / not_found / search_error| N7
    N4 --> N7
    N6 --> N7["7. verify_node<br/>(3-Tier Grounding + DoD Verifier)"]
    N7 -->|Retry <= 2 hoặc pending followup| N6
    N7 -->|Retry <= 2 hoặc pending advisory| N4
    N7 -->|pending search| N5
    N7 -->|pending search cần làm rõ| N3
    N7 -->|Pass / Fallback / Stop| N8
    N3 --> N8
    N8 --> END["AgentResponse"]
```

### Điểm Nổi Bật Thiết Kế
1. **Self-RAG Grounding, DoD Verifier & Trace Cô Lập (`safety/` & `graph/tracing.py`)**:
   - **Tầng Retrieval (`retrieval_node` & `resolve_location_with_retry`)**: Lọc cứng bằng code kiểm tra ràng buộc ngân sách ($\pm 2\%$), diện tích, khoảng cách Haversine, loại phòng (`allowed_room_types` / `excluded_room_types`) và tiện ích bắt buộc (không tự ý nới lỏng tiêu chí lọc khi kết quả rỗng). Khi định vị địa danh gặp `unresolved_point` hoặc `admin_not_found`, hệ thống thử lại tối đa 2 lần (`RESOLVE_LOCATION_MAX_RETRIES = 2`), nếu vẫn lỗi sẽ Fail-Fast dừng trước `search_rooms` và dọn sạch `location_text` lỗi khỏi `session.preferences`. Khi kết quả rỗng hoặc bị lọc hết, `retrieval_node` tóm tắt tối đa 5 ứng viên bị loại vào `dropped_summary` và tra cứu thống kê giá khu vực vào `market_context`.
   - **Tầng Generation, State Detail Cache & Free-form Decision (`decision_node` & `verify_node`)**: Mặc định `HOMIGO_CONSTRAINED_GENERATION=false` (trong `default_deps()`), cho phép ReAct `decision_agent` (`DETAIL_TOOLS`) tự do soạn câu trả lời Markdown linh hoạt cho cả lượt tìm mới và lượt hỏi tiếp; khi hỏi tiếp (`room_followup`), `_needs_deep_listing_detail()` bỏ qua gọi chi tiết cho câu hỏi bề mặt/so sánh nhiều phòng, còn câu hỏi sâu (điện, nước, cọc, nội quy...) ưu tiên trích xuất trực tiếp `description`, `deposit`, `contact_name` đã được lưu sẵn trong `RoomItem` (ẩn khỏi `<rooms_data>` qua `compact_room()` để tiết kiệm token) bằng `_detail_from_room_item()` và/hoặc tái sử dụng `SessionData.room_details_cache` trong SQLite với **`0` gọi thừa `get_listing_detail`** (chỉ fallback API khi State thiếu dữ liệu). Ở nhánh `0` phòng, LLM nhận đầy đủ `UserPreferenceState`, bán kính quét (`radius_km`), `dropped_summary`, `market_context` và khu vực lân cận (`neighbor_bullets`) để tự phân tích nguyên nhân và gợi ý hướng điều chỉnh (ghi bằng chứng vào `tool_evidence`; giữ `reply_when_no_rooms` làm fallback xác định và `ZeroResultAdvice` khi bật chế độ constrained). Validation 3 tầng (`schema_format` $\rightarrow$ `business_rule` $\rightarrow$ `external_cross_check`) đối chiếu mọi mã phòng, khoảng cách và giá tiền; nếu phát hiện ảo giác sẽ quay lại `decision_node` hoặc `advisory_node` để tự sửa sai (tối đa 2 lần).
   - **DoD Verifier độc lập (`safety/dod_verifier.py`) & `TraceStore` (`graph/tracing.py`)**: Mọi model call, tool call (kèm `state_before`/`state_after`) và quyết định verifier được ghi nối tiếp dạng JSONL theo `run_id`/`seq` độc lập ngoài State; `verify_dod` kiểm chứng trên bản chụp bất biến và buộc thực thi hành vi thoát xác định (`retry`, `ask_user`, `fallback_template`, `stop_and_report`) khi `passed = False`.
2. **Multi-Intent Plan & Execute (`TurnPlan` & `graph/routing.py`)**:
   - Khi `understand_node` phát hiện nhiều mệnh đề độc lập (`followup`, `search`, `advisory`) trong cùng một câu, `TurnPlan` lập hàng đợi `pending_tasks` theo đúng thứ tự xuất hiện (`task_order`). Mỗi bước đều đi qua `verify_node` trước khi `_route_pending_task` lưu kết quả vào `partial_replies` và chuyển tiếp sang bước kế tiếp; cuối cùng `formatter_node` gộp thành một `AgentResponse` duy nhất.
3. **Tool Partitioning (`tools/registry.py`)**: Phân vùng công cụ chặt chẽ theo từng Node — `RETRIEVAL_TOOLS` (`search_rooms`), `DETAIL_TOOLS` (`get_listing_detail` — ưu tiên dùng làm fallback khi State/Cache đã có sẵn chi tiết), `ADVISORY_TOOLS` (`list_housing_skills`, `consult_housing_skill`, `get_market_price_stats`), giúp giảm token overhead và ngăn LLM gọi nhầm tool.
4. **NLU Toàn Quyền Cloud LLM, Chốt Chặn Ngoài Phạm Vi & L1 Dynamic Weighting (`intelligence/nlu.py`, `understand.py`, `intent_weights.py`)**:
   - Cloud LLM (`temperature = 0.0`, nâng `0.3` khi retry) xuất structured output `TurnAnalysis` (`patch.clear`, `excluded_room_types`, `task_order`, `page_action`, `revert_mode`, `is_location_pivot`, `followup_current_page_first`, `Priorities`: `lower: 0.5x`, `normal: 1.0x`, `high: 2.0x`, `very_high: 3.0x` qua `LEVEL_TO_MULT`) kèm `priority_reasons`.
   - Theo nguyên tắc 0 Semantic Regex, Cloud LLM toàn quyền phân loại `off_topic` dựa trên `INTENT_GUIDE` ([`prompts/nlu_prompt.py`](prompts/nlu_prompt.py)), kết hợp tầng kiểm định bất biến cấu trúc `_postprocess()` / `interpret_turn()` dọn `patch` nhiễu và định tuyến thẳng tới `formatter_node` (`OFF_TOPIC_QUERY`, `commit=False`, `0` Tool call): hỏi vị trí/thông tin địa danh thuần túy (*"đại học UIT ở đâu"*), chỉ đường/xe buýt/học phí, mua bán/sang nhượng BĐS, và tác vụ chưa hỗ trợ (đăng/sửa tin, đặt/giữ phòng hộ như *"giữ phòng top 1 giúp mình"*, gọi chủ trọ hoặc tìm người ở ghép hộ).
   - Bật mặc định `price`, `semantic` và `amenity` (mức nền nhẹ `0.5x` theo `amenity_overall` khi nói chung chung, nâng mức đầy đủ khi có tiện ích mềm); chỉ bật `location` khi có tọa độ/địa điểm và chỉ bật `safety` khi người dùng nhắc tới an ninh/an toàn, sau đó chuẩn hóa $L_1$-norm ($\sum w_i = 1.0$).
5. **Multi-Turn Memory, Phân Trang Kép Kèm Phân Tích Động & Tra Cứu Rank Toàn Cục (`core/session_store.py`)**:
   - Tích lũy tiêu chí (`location_text`, `lat`, `lng`, `min_price`, `max_price`, `amenities`, `special_requirements`) và bộ nhớ chi tiết `room_details_cache` (tự động tỉa ID cũ khi `searched=True`) xuyên suốt nhiều lượt hội thoại trong SQLite `sessions.db`, tự động reset tọa độ `lat`/`lng` khi chuyển khu vực mới.
   - Pre-fetch tối đa `MAX_PAGED_ROOMS = 50` phòng (`10` trang $\times$ `5` phòng/trang) vào `SessionData.paged_rooms`, hỗ trợ chuyển trang qua UI (`GET /api/v1/session/{session_id}/rooms`) và qua Chat bằng intent riêng **`page_navigation`** định tuyến theo luồng `understand_node -> decision_node -> verify_node -> formatter_node` (**`0` gọi lại `search_rooms`**, `decision_node` dùng chung prompt chuẩn `build_decision_prompt` / `build_advice_prompt` phân tích 5 phòng trang mới, `verify_node` hậu kiểm Grounding + `cond_no_unrequested_search`, fallback xác định chung qua `template_reply`). Tầng `_postprocess()` và `interpret_turn()` kiểm định bất biến cấu trúc trên trường `page_action`/`target_page` do LLM quyết định (kiểm tra biên `1..total_pages`, dọn `patch` nhiễu mặc định khi chuyển trang), báo nhắc khi vượt biên hoặc `paged_rooms` rỗng. Hỗ trợ `followup_current_page_first` ưu tiên trang hiện tại hoặc tra cứu `room.rank` toàn cục khi hỏi tiếp ở bất kỳ trang nào.
6. **Dynamic Skill Discovery (`skills/skills_discovery.py`)**:
   - Tự động quét thư mục `ai-agent/skills/*/SKILL.md` (`rental-contract-advisor`, `market-price-advisor`), hỗ trợ tham vấn đơn hoặc đa kỹ năng (`skill_slugs` / `matched_skills`) qua `skill_context` cô lập (không ghi đè `session.preferences`), và có cơ chế `is_market_only_patch` ngăn việc coi nhầm truy vấn giá thị trường thành tác vụ `search`.
7. **Decision Insights (`intelligence/insights.py` & `intelligence/advice.py`)**:
   - Sinh tóm tắt `DecisionInsight` (`top_1_reason`, `trade_offs`, `verification_checklist`) với nhãn thứ hạng động (`Top {rank}`, VD `Top 6` so với `Top 7` trên Trang 2) để phục vụ log SSE trace (`decision_node`), câu trả lời fallback xác định trong chat (`template_reply`) và response API khi phân trang.
8. **Multi-Anchor Corridor Search, Two-stage OSRM Road Distance & BYOK (`tools/routing_service.py`, `core/config.py`)**:
   - Hỗ trợ tìm kiếm đa điểm mốc theo tuyến (`corridor_stops`, `anchors`) với bán kính hành lang thích ứng (`2.0 → 3.0 → 4.0 km`), tự động gắn `nearest_anchor`.
   - Sau khi Backend lọc/rerank tầng 1 bằng Haversine, `enrich_rooms_road_distance()` gọi batch **OSRM Table API** kèm in-memory TTL cache cho Top K phòng hiển thị (bật mặc định `ENABLE_ROAD_DISTANCE=true`, tự động fallback về Haversine nếu lỗi/timeout).
   - Hỗ trợ chế độ **BYOK stateless** qua header `X-Gemini-Api-Key` (cô lập bằng `ContextVar` theo từng request, không lưu đĩa/trace, tùy chọn bắt buộc bằng `REQUIRE_USER_API_KEY=true`).

---

## 📂 2. Cấu Trúc Thư Mục (Layered Architecture 6 Tầng)

```text
ai-agent/
├── api/                         # FastAPI Endpoints (/chat, /chat/stream SSE, /health, /session)
├── core/                        # Cấu hình Pydantic Settings, LLM Factory, Paths, SQLite SessionStore
├── domain/                      # Schemas chuẩn (AgentResponse, RoomItem, DecisionInsight), Enums, Budget
├── intelligence/                # NLU, Intent Multipliers & L1 Dynamic MCDM, Trade-offs, Insights & Advice
├── prompts/                     # System Prompts tách biệt (nlu_prompt.py, decision_prompt.py, advisory_prompt.py)
├── safety/                      # Guardrails, Self-RAG Grounding 3 tầng & DoD Verifier độc lập (dod_verifier.py)
├── graph/                       # LangGraph State Machine 8 Node & TraceStore JSONL (tracing.py)
│   ├── builder.py               # StateGraph construction & Conditional edges
│   ├── state.py                 # HousingAgentState TypedDict (kèm dropped_summary, market_context, verifier_result)
│   ├── routing.py               # Dynamic Routing logic
│   ├── tracing.py               # TraceStore JSONL cô lập theo run_id/seq + che PII
│   └── nodes/                   # guardrail, understand, clarification, advisory, retrieval, decision, verify, formatter
├── tools/                       # Native LangChain Tools, Phân vùng Scopes & OSRM Two-stage Road Distance (routing_service.py)
├── skills/                      # Dynamic Skill Discovery qua YAML triggers (rental-contract-advisor, market-price-advisor)
├── eval/                        # Hệ thống Eval 3 tầng (run.py, report.py, stability_and_regression.py, trajectory.py, llm_rubric.py, stats_analyzer.py, datasets/, suites/)
├── eval_results/                # Báo cáo & JSON kết quả đánh giá (report.md, results.json, human_eval_report.md, location_v1/)
├── utils/                       # Tiện ích text, geo & đóng băng bất biến (freeze.py)
├── tests/                       # 652 Unit & Integration Tests (100% Passed)
├── main.py                      # Uvicorn entrypoint (Port 8001)
└── pyproject.toml / uv.lock     # Quản lý phụ thuộc uv
```

---

## 🚀 3. Hướng Dẫn Cài Đặt & Sử Dụng

### 3.1. Cài Đặt Môi Trường
```powershell
cd ai-agent
uv sync
```
Hoặc sử dụng môi trường ảo có sẵn tại `ai-agent/.venv`. Thiết lập file `ai-agent/.env`:
```env
OPENAI_API_KEY=your_api_key
MODEL_NAME=gpt-4o-mini
SEARCH_ROOM_API_BASE=http://localhost:8000/api/v1
# Tùy chọn: đặt true để ép output theo JSON schema (Advice/ZeroResultAdvice), mặc định false để Agent viết phản hồi Markdown tự do
HOMIGO_CONSTRAINED_GENERATION=false
```

### 3.2. Gọi `HousingAgentService` Trong Python
```python
from api.routes import HousingAgentService

service = HousingAgentService()
res = service.run(
    user_message="Tìm phòng trọ gần ĐH CNTT (UIT) dưới 3 triệu có máy lạnh, gác lửng",
    session_id="user_session_01",
)

print(res.text_reply)
print("Số phòng phù hợp:", len(res.rooms))
if res.insights:
    print("Lý do chọn Top 1:", res.insights.top_1_reason)
```

---

## 🧪 4. Chạy Kiểm Thử & Đánh Giá (Unit Tests & Evaluation)

Chạy toàn bộ 652 unit & integration tests của Homigo AI Agent (100% Passed):
```powershell
.\ai-agent\.venv\Scripts\pytest.exe ai-agent/tests -q
```

Chạy các bộ đánh giá định lượng (Evaluation Suites):
```powershell
# 1. Chạy trọn gói offline (Guardrail 137 ca + Grounding 600 ca + Location v1 24 ca + Agent Eval v5 20 ca + Skill Eval v2 15 ca)
cd ai-agent; .\.venv\Scripts\python.exe -m eval.run all --out eval_results

# 2. Chạy toàn diện với Cloud LLM + Backend thật (thêm NLU 44 ca + E2E/Ablation 15 kịch bản; --pacing 4.5 cho Gemini Free Tier)
.\.venv\Scripts\python.exe -m eval.run all --llm --with-e2e --with-ablation --pacing 4.5 --out eval_results

# 3. Kiểm định Regression so với baseline (áp dụng cho cả agent_eval và skills)
.\.venv\Scripts\python.exe -m eval.run all --baseline eval_results_base\results.json --out eval_results_v2
```

Báo cáo hợp nhất kèm **Executive Summary 3 tầng** (đã chạy thực tế bằng Cloud LLM `gemini-3.5-flash-lite` với `--pacing 4.5`) được xuất ra [`eval_results/report.md`](eval_results/report.md) và tổng hợp chung tại [`docs/evaluation/reports/2026-11-evaluation-summary.md`](../docs/evaluation/reports/2026-11-evaluation-summary.md):
- **Tầng 1 (An toàn, Trung thực, Định vị & NLU):** Guardrail `137 ca` (Recall ngoài HARD `100.0%`, chặn nhầm `0.0%`), Grounding `600 ca` (Phát hiện lỗi `100.0%`, gắn cờ nhầm `0.0%`), Location Eval `39 ca` (`location-eval-v1.0`: **`89.7%`**, `35/39` — Pipeline **`100.0%` (`24/24`)**, NLU **`73.3%` (`11/15`)** tại [`eval_results/report.md`](eval_results/report.md); snapshot `pipeline_only` tại [`eval_results/location_v1/report.md`](eval_results/location_v1/report.md)), NLU `44 ca vàng` (**`93.2%`**, `41/44` exact match).
- **Tầng 2 (Quy trình Agent, Skill & Regression):** `Agent Eval` (`2026.11.v5`, `20 ca`, `k=2` với `--llm`, Full Graph System Trajectory: **`pass^2 = 85.0%` (`17/20`)**, Trajectory **`85.0%`**, Q1 **`95.0%`**, Q2 không bước cấm/thừa/retry **`90.0%`**, DoD Verifier cuối lượt **`90.0%`**), `Skill Eval` (`2026.11.v2`, `15 ca` với `--llm`: **`73.3%` (`11/15`)**, Routing **`100.0%`**, Trajectory **`80.0%`**, Cấu trúc **`2/2 skill`**), `LLM Rubric Evaluator` (`eval/llm_rubric.py`) và cổng `Regression Gate` (`KEEP`/`REJECT`).
- **Tầng 3 (Thực nghiệm Hệ thống thật):** `E2E / Ablation` (`15 kịch bản`, giữ `0.0%` lỗi tới tay người dùng & `0.0%` fallback câu mẫu khi bật đủ Verify + Retry) và `Human Eval` (`stats_analyzer.py`).
