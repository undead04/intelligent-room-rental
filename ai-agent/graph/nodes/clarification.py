from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel, Field

from domain.schemas import format_vnd_million
from graph.deps import Deps
from graph.tracing import resolve_trace_target, traced_call
from intelligence.nlu import is_daily_quota_exhausted, sanitize_user_text

logger = logging.getLogger(__name__)

FALLBACK_TEXT = (
    "Chào bạn! Mình là **Homigo AI**. Bạn có thể chia sẻ cụ thể nhu cầu muốn mình hỗ trợ hôm nay không?\n\n"
    "- **Tìm phòng trọ / căn hộ** (nêu khu vực, ngân sách hoặc tiện ích mong muốn)\n"
    "- **Xem mặt bằng giá** theo khu vực\n"
    "- **Tư vấn hợp đồng & kinh nghiệm thuê trọ**"
)
BUDGET_FALLBACK_TEXT = (
    "Bạn muốn nâng hoặc điều chỉnh **trần ngân sách** lên tối đa khoảng bao nhiêu?\n\n"
    "- Ví dụ: **3.5 triệu/tháng** hoặc **4 triệu/tháng**"
)


class ClarifyReply(BaseModel):
    text: str = Field(description="Câu trả lời/hỏi lại cho người dùng bằng Markdown gọn rõ (**in đậm**, danh sách `-` khi liệt kê; không dùng bảng `|...|` hay `---`), tự nhiên, lịch sự, ngắn gọn")
    suggestions: list[str] = Field(default_factory=list, description="Gợi ý tên cụ thể (nếu là địa danh chung chung hoặc mốc giá) để người dùng chọn")


def _budget_hint_suggestions(pref: Any) -> list[str]:
    cur_max = getattr(pref, "max_price", None) if pref is not None else None
    if isinstance(cur_max, (int, float)) and cur_max > 0:
        step = 500_000.0
        return [
            format_vnd_million(cur_max + step),
            format_vnd_million(cur_max + step * 2),
        ]
    return ["3.5 triệu", "4 triệu"]


def make_clarification_node(deps: Deps):
    def clarification_node(state: dict[str, Any]) -> dict[str, Any]:
        trace = resolve_trace_target(deps).sink()
        text_in = sanitize_user_text(state.get("user_message", ""))
        vague = state.get("vague_location_info")
        needs_budget = bool(state.get("needs_budget_clarification"))
        pref = state.get("preferences")
        model = deps.get_llm()
        text = ""
        suggestions: list[str] = []
        session = deps.sessions.get_or_create_session(state["session_id"]) if state.get("session_id") else None
        hist = session.compact_history_tuples(window=4) if session and hasattr(session, "compact_history_tuples") else []
        hist_str = ""
        if hist:
            lines = [f"- {'Người dùng' if r == 'user' else 'Trợ lý Homigo'}: {m}" for r, m in hist]
            hist_str = "Lịch sử đối thoại gần nhất (không hỏi lại thông tin người dùng đã trả lời):\n" + "\n".join(lines) + "\n\n"

        intent = str(state.get("intent") or "")
        has_loc = bool(
            pref is not None
            and (
                getattr(pref, "location_text", None)
                or getattr(pref, "has_point", False)
                or getattr(pref, "district_id", None)
                or getattr(pref, "city_id", None)
            )
        )
        budget_suggestions = _budget_hint_suggestions(pref) if needs_budget else []
        corridor_stops = (
            [str(s).strip() for s in (vague.get("corridor_stops") or []) if s and str(s).strip()][:5]
            if isinstance(vague, dict) and vague.get("is_corridor")
            else []
        )

        if model is not None:
            if needs_budget:
                cur_max = getattr(pref, "max_price", None) if pref is not None else None
                cur_str = format_vnd_million(cur_max) if isinstance(cur_max, (int, float)) and cur_max > 0 else "chưa đặt"
                guide = (
                    f"Người dùng muốn điều chỉnh/nới/giảm ngân sách nhưng CHƯA nêu mức giá mới cụ thể (ngân sách trần hiện tại: {cur_str}). "
                    f"Hãy hỏi lại thật ngắn gọn xem họ muốn đặt trần ngân sách tối đa khoảng bao nhiêu (ví dụ: {', '.join(budget_suggestions)}) "
                    "và đưa các mức giá gợi ý vào `suggestions`."
                )
            elif vague and vague.get("is_corridor"):
                corridor_label = vague.get("category") or "tuyến giao thông"
                stops_text = "\n".join(f"{idx}. {s}" for idx, s in enumerate(corridor_stops, 1)) or "(chưa có danh sách ga cụ thể)"
                guide = (
                    f"Người dùng muốn tìm phòng dọc theo **{corridor_label}** (tuyến dài gồm nhiều điểm dừng/nhà ga). "
                    "Hãy giải thích ngắn gọn rằng bạn cần chọn **1 nhà ga / điểm dừng cụ thể** để tìm chính xác bán kính quanh điểm đó, "
                    f"liệt kê đánh số các lựa chọn gợi ý sau:\n{stops_text}\n"
                    "và đặt đúng danh sách các điểm dừng đó vào `suggestions` để người dùng bấm chọn hoặc nhắn số thứ tự."
                )
            elif vague:
                guide = (
                    "Người dùng nhắc tới một địa danh chung chung chưa có tên riêng"
                    f" (nhóm: {vague.get('category')}, khu vực: {vague.get('region') or 'chưa rõ'}). "
                    "Hãy hỏi lại tên cụ thể và đề xuất 3-4 địa điểm nổi tiếng tương ứng tại khu vực đó."
                )
            elif intent in ("new_search", "refine_search") and not has_loc:
                guide = (
                    "Người dùng ĐÃ nêu rõ ý định tìm phòng nhưng CHƯA cung cấp khu vực/địa danh cụ thể. "
                    "Hãy ghi nhận ngắn gọn các tiêu chí họ đã nêu (nếu có) và hỏi thẳng họ muốn tìm ở khu vực, quận/huyện hay gần trường/địa điểm nào "
                    "(gợi ý 3-4 khu vực phổ biến vào `suggestions`). Trình bày ngắn gọn bằng Markdown (**in đậm**, danh sách `-`; không dùng bảng hay `---`)."
                )
            elif intent == "room_followup":
                guide = (
                    "Người dùng đang hỏi chi tiết về phòng nhưng hiện phiên chat CHƯA có danh sách phòng nào được đề xuất. "
                    "Hãy thông báo ngắn gọn, lịch sự và mời họ cho biết khu vực cùng ngân sách để mình tìm phòng trước."
                )
            else:
                guide = (
                    "Nếu người dùng chào hỏi, cảm ơn hoặc nhắn từ/cụm từ quá ngắn, mơ hồ chưa rõ ý định (như chỉ gõ tên trường học hay địa danh): "
                    "đáp lại thân thiện và hỏi rõ họ muốn mình hỗ trợ việc gì (**tìm phòng trọ**, **xem mặt bằng giá**, hay **tư vấn hợp đồng thuê trọ**). "
                    "KHÔNG tự hỏi kiểu 'bạn muốn tìm ở khu vực nào?' để tránh tạo ngữ cảnh tìm kiếm giả cho lượt sau. "
                    "Chỉ hỏi bổ sung khu vực hoặc ngân sách khi người dùng đã nêu rõ ý định tìm phòng. "
                    "Trình bày ngắn gọn bằng Markdown (**in đậm**, danh sách `-`; không dùng bảng hay `---`)."
                )
            try:
                call_msgs = [
                    ("system", deps.base_prompt),
                    ("human", f"{guide}\n\n{hist_str}Tiêu chí đã biết:\n{pref.to_context_string() if pref else 'chưa có'}\n\n<user_message>\n{text_in}\n</user_message>"),
                ]
                reply = traced_call(
                    trace,
                    lambda: model.with_structured_output(ClarifyReply).invoke(call_msgs),
                    message_count=len(call_msgs),
                    node="clarification_node",
                    input_data=call_msgs,
                )
                reply = reply if isinstance(reply, ClarifyReply) else ClarifyReply.model_validate(reply)
                text = reply.text.strip()
                suggestions = [s.strip() for s in reply.suggestions if s and s.strip()]
            except Exception as exc:
                err_str = str(exc).lower()
                if is_daily_quota_exhausted(err_str) or any(t in err_str for t in ("429", "rate limit", "resource_exhausted", "quota")):
                    logger.error("clarification_node: LLM chạm rate limit / Quota Exceeded (429).")
                    text = (
                        "⚠️ **Hạn mức sử dụng AI tạm thời bị gián đoạn (Quota Exceeded / 429)**\n\n"
                        "Mô hình AI hiện tại đã đạt giới hạn lượt gọi miễn phí trong ngày của API Key "
                        "(Google Gemini Free Tier Quota Exceeded — 500 requests/ngày).\n\n"
                        "💡 **Cách khắc phục:** Vui lòng cập nhật `OPENAI_API_KEY` mới trong file `ai-agent/.env` để tiếp tục."
                    )
                else:
                    logger.warning("clarification_node: LLM lỗi", exc_info=True)
        if len(text) < 15:
            if needs_budget:
                cur_max = getattr(pref, "max_price", None) if pref is not None else None
                if isinstance(cur_max, (int, float)) and cur_max > 0:
                    sugs = "\n".join(f"- **{s}**" for s in budget_suggestions)
                    text = (
                        f"Ngân sách tối đa hiện tại là **{format_vnd_million(cur_max)}**. "
                        "Bạn muốn điều chỉnh **trần ngân sách** lên/xuống tối đa khoảng bao nhiêu?\n\n"
                        f"{sugs}"
                    )
                else:
                    text = BUDGET_FALLBACK_TEXT
                suggestions = suggestions or budget_suggestions
            elif vague and vague.get("is_corridor"):
                corridor_label = vague.get("category") or "tuyến giao thông"
                if corridor_stops:
                    stops_md = "\n".join(f"{idx}. **{s}**" for idx, s in enumerate(corridor_stops, 1))
                    text = (
                        f"📍 **{corridor_label}** trải dài qua nhiều khu vực nên mình cần **1 nhà ga / điểm dừng cụ thể** để tìm phòng chính xác.\n\n"
                        f"{stops_md}\n\n"
                        "👉 Bạn muốn tìm phòng gần điểm dừng số mấy? Bấm chọn hoặc nhắn số thứ tự cho mình nhé!"
                    )
                    suggestions = list(corridor_stops)
                else:
                    text = (
                        f"📍 **{corridor_label}** trải dài qua nhiều khu vực. Bạn cho mình xin **tên 1 nhà ga hoặc điểm đón cụ thể** "
                        "mà bạn muốn ở gần nhất để mình tìm phòng chính xác nhé!"
                    )
            else:
                text = FALLBACK_TEXT
        elif needs_budget and not suggestions:
            suggestions = budget_suggestions
        elif corridor_stops and not suggestions:
            suggestions = list(corridor_stops)
        return {"final_text": text, "needs_clarification": True, "retrieved_rooms": [], "follow_up_questions": suggestions}

    return clarification_node
