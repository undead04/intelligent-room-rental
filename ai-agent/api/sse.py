"""Logic Streaming SSE & Typewriter chunking cho Homigo AI Agent."""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Iterator, Optional

from core.llm import (
    bind_request_api_key,
    is_daily_quota_exhausted,
    is_invalid_api_key_error,
    reset_request_api_key,
)
from domain.schemas import AgentResponse
from graph.tracing import TraceStore, bind_trace_store, redact_sensitive_data, reset_trace_store

logger = logging.getLogger(__name__)


def _describe_node_update(node_name: str, update: dict[str, Any]) -> tuple[str, str, str]:
    """Tạo nhãn tóm tắt và trạng thái trực quan cho từng Node của LangGraph."""
    if node_name == "guardrail_node":
        gr = update.get("guardrail_result")
        if gr and not getattr(gr, "allowed", True):
            return "Kiểm tra an toàn (Guardrails)", f"Chặn vi phạm: {getattr(gr, 'reason', '')}", "error"
        return "Kiểm tra an toàn (Guardrails)", "Truy vấn hợp lệ và an toàn.", "ok"

    if node_name == "understand_node":
        if update.get("page_switched") or update.get("intent") == "page_navigation":
            rooms = update.get("retrieved_rooms") or []
            cur_p = update.get("current_page") or 1
            if rooms:
                start_r = getattr(rooms[0], "rank", None) or 1
                end_r = getattr(rooms[-1], "rank", None) or (start_r + len(rooms) - 1)
                return (
                    "Điều hướng phân trang (Page Navigation)",
                    f"Chuyển sang Trang {cur_p} (Top {start_r}–{end_r}), bỏ qua retrieval_node.",
                    "ok",
                )
            return "Điều hướng phân trang (Page Navigation)", f"Xử lý điều hướng Trang {cur_p}.", "ok"
        pref = update.get("preferences")
        loc = pref.location_text if pref else ""
        budget = f"Ngân sách: {pref.max_price/1e6:.1f}tr" if pref and pref.max_price else ""
        raw_ams = pref.amenities if pref else []
        ams_str = ", ".join(a.value if hasattr(a, "value") else str(a) for a in raw_ams) if raw_ams else ""
        details = " | ".join(filter(None, [f"Vị trí: {loc}" if loc else None, budget or None, f"Tiện ích: {ams_str}" if ams_str else None]))
        return "Trích xuất tiêu chí & Phân tích Intent", details or "Đã ghi nhận yêu cầu người dùng.", "ok"

    if node_name == "clarification_node":
        return "Yêu cầu làm rõ tiêu chí", "Cần người dùng bổ sung thêm vị trí hoặc ngân sách cụ thể.", "warning"

    if node_name == "advisory_node":
        skill = update.get("matched_skill") or "rental-contract-advisor"
        return "Tư vấn kinh nghiệm & Kỹ năng", f"Áp dụng cẩm nang kỹ năng: {skill}", "ok"

    if node_name == "retrieval_node":
        cands = update.get("ambiguous_candidates") or []
        if cands:
            return "Định vị địa điểm (Cần làm rõ)", f"Tìm thấy {len(cands)} địa danh trùng tên, cần bạn chọn cụ thể.", "warning"
        if update.get("admin_not_found") or update.get("location_not_found"):
            return "Định vị địa điểm (Không tìm thấy)", "Không phân giải được địa điểm, cần bạn bổ sung tên khu vực.", "warning"
        if update.get("search_error"):
            return "Truy vấn phòng (Vector Search)", "Gặp lỗi kết nối khi truy vấn tìm kiếm phòng.", "error"
        rooms = update.get("retrieved_rooms", [])
        return "Tổng hợp kết quả tìm phòng (Lọc & Xếp hạng)", f"Tìm thấy {len(rooms)} phòng phù hợp từ cơ sở dữ liệu.", "ok"

    if node_name == "decision_node":
        insights = update.get("insights")
        if not insights:
            return "Phân tích & Phản hồi", "Đang tổng hợp câu trả lời theo ngữ cảnh thực tế.", "ok"
        reason = insights.top_1_reason
        return "Đánh giá & Xếp hạng đa tiêu chí (MCDM)", reason[:120] + ("..." if len(reason) > 120 else ""), "ok"

    if node_name == "verify_node":
        gr = update.get("grounding_report", {})
        is_grounded = update.get("answer_grounded", gr.get("is_grounded", True) if isinstance(gr, dict) else getattr(gr, "is_grounded", True))
        if is_grounded:
            return "Kiểm chứng thực tế (Self-RAG Grounding)", "Dữ liệu đạt chuẩn, không có ảo giác thông tin.", "ok"
        return "Kiểm chứng thực tế (Self-RAG Grounding)", "Phát hiện sai lệch, kích hoạt Self-RAG sửa đổi.", "warning"

    if node_name == "formatter_node":
        return "Đóng gói kết quả phản hồi", "Hoàn tất phản hồi kèm thẻ phòng và bảng phân tích.", "ok"

    return node_name, "Thực thi hoàn tất.", "ok"


def stream_text_chunks(text: str, words_per_chunk: int = 2, delay: float = 0.015) -> Iterator[str]:
    """Chia văn bản thành các cụm từ tự nhiên và phát đều đặn theo nhịp gõ (streaming typewriter)."""
    if not text:
        return
    lines = text.split("\n")
    for l_idx, line in enumerate(lines):
        if not line:
            yield "\n"
            if delay > 0:
                time.sleep(delay)
            continue
        words = line.split(" ")
        for i in range(0, len(words), words_per_chunk):
            chunk = " ".join(words[i : i + words_per_chunk])
            if i + words_per_chunk < len(words):
                chunk += " "
            yield chunk
            if delay > 0:
                time.sleep(delay)
        if l_idx < len(lines) - 1:
            yield "\n"
            if delay > 0:
                time.sleep(delay)


def stream_graph_events(
    user_message: str,
    effective_session_id: str,
    graph: Any = None,
    trace_store: Optional[TraceStore] = None,
    api_key: Optional[str] = None,
) -> Iterator[str]:
    """Generator phát SSE thời gian thực qua LangGraph State Machine (đọc trace và API key cô lập qua ContextVar)."""
    state: dict[str, Any] = {
        "user_message": user_message,
        "session_id": effective_session_id,
    }
    effective_trace_store = trace_store if trace_store is not None else TraceStore(
        session_id=effective_session_id,
        persist=True,
    )
    emitted_event_count = 0
    final_resp: Optional[AgentResponse] = None

    if graph is None:
        from graph import build_housing_graph, default_deps
        graph = build_housing_graph(default_deps())

    try:
        stream_iter = iter(graph.stream(state, stream_mode="updates"))
        while True:
            # Gắn & giải phóng ContextVar bọc quanh từng bước next() (trước yield)
            # để tránh Starlette iterate_in_threadpool đổi Context giữa các lần resume generator.
            store_tok = bind_trace_store(effective_trace_store)
            key_tok = bind_request_api_key(api_key)
            try:
                chunk = next(stream_iter)
            except StopIteration:
                break
            finally:
                reset_request_api_key(key_tok)
                reset_trace_store(store_tok)

            if not isinstance(chunk, dict):
                continue
            for _node_name, node_update in chunk.items():
                if not isinstance(node_update, dict):
                    continue

                label, details, status_val = _describe_node_update(_node_name, node_update)
                node_step_event = {
                    "type": "node_step",
                    "node": _node_name,
                    "label": label,
                    "details": details,
                    "status": status_val,
                }
                yield f"event: trace\ndata: {json.dumps(node_step_event, ensure_ascii=False)}\n\n"

                current_events = effective_trace_store.snapshot()
                if len(current_events) > emitted_event_count:
                    new_events = current_events[emitted_event_count:]
                    for evt in new_events:
                        yield f"event: trace\ndata: {json.dumps(evt, ensure_ascii=False)}\n\n"
                    emitted_event_count = len(current_events)

                if "final_response" in node_update and isinstance(node_update["final_response"], AgentResponse):
                    final_resp = node_update["final_response"]

        if final_resp is not None:
            reply_text = final_resp.text_reply or ""
            for text_chunk in stream_text_chunks(reply_text):
                chunk_event = {"type": "text_delta", "delta": text_chunk}
                yield f"event: message\ndata: {json.dumps(chunk_event, ensure_ascii=False)}\n\n"

            complete_payload = {
                "type": "complete",
                **final_resp.model_dump(mode="json", by_alias=True),
            }
            yield f"event: complete\ndata: {json.dumps(complete_payload, ensure_ascii=False)}\n\n"
    except Exception as exc:
        err_raw = str(exc)
        safe_err = str(redact_sensitive_data(err_raw))
        logger.error("Lỗi khi stream SSE events qua LangGraph: %s", safe_err)
        err_low = err_raw.lower()
        if is_invalid_api_key_error(err_raw):
            error_code = "INVALID_API_KEY"
            error_message = (
                "Gemini API Key không hợp lệ hoặc đã bị thu hồi. "
                "Vui lòng kiểm tra lại hoặc đổi API Key khác."
            )
        elif is_daily_quota_exhausted(err_raw) or any(
            t in err_low for t in ("429", "quota", "rate limit")
        ):
            error_code = "QUOTA_EXCEEDED"
            error_message = (
                "Gemini API Key hiện tại đã hết hạn mức (Quota Exceeded / 429). "
                "Vui lòng đợi một lát hoặc đổi sang API Key khác."
            )
        else:
            error_code = "INTERNAL_ERROR"
            error_message = f"Lỗi xử lý luồng AI: {safe_err}"
        err_event = {"type": "error", "code": error_code, "error": error_message}
        yield f"event: error\ndata: {json.dumps(err_event, ensure_ascii=False)}\n\n"
