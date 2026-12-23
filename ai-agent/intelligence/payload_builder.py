"""Đóng gói dữ liệu cho LLM tư vấn: khung <rooms_data> chống injection gián tiếp, số liệu tính sẵn, phản hồi khi retry.

Thiết kế tối ưu KV-Cache / Prompt Caching:
- Toàn bộ ngữ cảnh bán tĩnh (<criteria>, <rooms_data>, <prefetched_listing_detail>) luôn đặt ở ĐẦU message (Prefix).
- Phần biến đổi động theo từng lượt/retry (<user_message>, <focus>, <previous_attempt_issues>) luôn đặt ở CUỐI message (Suffix).
"""

from __future__ import annotations

import json
from typing import Any, Optional, Sequence

from domain.schemas import RoomItem, UserPreferenceState

_SKIP_HINTS = ("image", "img", "photo", "thumb", "avatar", "url", "link", "phone", "contact")
_SKIP_KEYS = {"lat", "lng", "rankText", "description", "deposit", "contact_name"}


def _shrink(v: Any) -> Any:
    if isinstance(v, str):
        return v if len(v) <= 240 else v[:240] + "…"
    if isinstance(v, list):
        return [_shrink(x) for x in v[:12]]
    if isinstance(v, dict):
        return {k: _shrink(x) for k, x in list(v.items())[:20]}
    return v


def compact_room(r: RoomItem) -> dict[str, Any]:
    """Bản gọn của phòng cho LLM: bỏ ảnh/toạ độ/liên hệ; giữ area_m2, match_percent, room_type, inferred_tags."""
    d = r.model_dump(mode="json", exclude_none=True)
    return {k: _shrink(v) for k, v in d.items() if k not in _SKIP_KEYS and not any(h in k.lower() for h in _SKIP_HINTS)}


def format_retry_feedback(issues: Sequence[str]) -> str:
    return (
        "<previous_attempt_issues>\nLần trả lời trước có các lỗi sau, hãy viết lại và sửa đúng các lỗi này:\n- "
        + "\n- ".join(issues)
        + "\n</previous_attempt_issues>"
    )


def build_decision_context_message(
    pref: UserPreferenceState,
    rooms: Sequence[RoomItem],
    *,
    target_room_detail: Optional[str] = None,
) -> str:
    """Tạo khối ngữ cảnh dữ liệu phòng & tiêu chí cố định (Prefix) nhằm tối ưu KV-Cache / Prompt Caching."""
    parts = [
        f"<criteria>\n{pref.to_context_string()}\n</criteria>",
        f"<rooms_data>\n{json.dumps([compact_room(r) for r in rooms], ensure_ascii=False)}\n</rooms_data>",
    ]
    if target_room_detail:
        parts.append(f"<prefetched_listing_detail>\n{target_room_detail}\n</prefetched_listing_detail>")
    return "\n".join(parts)


def build_decision_task_context(
    *,
    intent: str = "",
    rooms: Sequence[RoomItem] = (),
    is_followup: bool = False,
    page_switched: bool = False,
    current_page: int = 1,
    total_pages: int = 0,
    total_rooms: int = 0,
    current_task: Optional[str] = None,
    pending_tasks: Sequence[str] = (),
    has_partial_replies: bool = False,
    weight_explanations: Sequence[str] = (),
) -> Optional[str]:
    """Tạo chỉ dẫn trạng thái & phạm vi tác vụ tường minh (Suffix) giúp Decision/Critic không hiểu nhầm ngữ cảnh."""
    pending = list(pending_tasks or ())
    if (page_switched or intent == "page_navigation") and rooms:
        r_start = getattr(rooms[0], "rank", 1) or 1
        r_end = getattr(rooms[-1], "rank", len(rooms)) or len(rooms)
        eff_page = max(1, int(current_page or 1))
        eff_total_rooms = max(int(total_rooms or 0), len(rooms))
        eff_total_pages = max(int(total_pages or 0), eff_page, 1)
        return (
            f"Hệ thống ĐÃ chuyển sang Trang {eff_page}/{eff_total_pages} "
            f"(hiển thị Top {r_start}–{r_end} trong tổng {eff_total_rooms} phòng phù hợp). "
            f"Dữ liệu trong <rooms_data> CHÍNH LÀ danh sách phòng của Trang {eff_page}. "
            "BẮT BUỘC phân tích trực tiếp các phòng này theo đúng thứ hạng Top {rank}; "
            "KHÔNG nói chưa có dữ liệu trang hay không thể chuyển trang."
        )

    if (
        not is_followup
        and (intent in ("new_search", "refine_search") or current_task == "search")
        and rooms
    ):
        parts = [
            f"Hệ thống ĐÃ chốt tiêu chí tìm kiếm theo <criteria> và truy xuất được {len(rooms)} phòng trong <rooms_data>."
        ]
        notes = [str(x).strip() for x in (weight_explanations or ()) if str(x).strip()][:3]
        if notes:
            parts.append(f"Ghi chú cập nhật tiêu chí/ưu tiên: {'; '.join(notes)}.")
        parts.append(
            "BẮT BUỘC trình bày và phân tích các phòng trong <rooms_data> theo đúng <criteria>; "
            "KHÔNG hiểu nhầm các cụm chuyển hướng viết tắt/thiếu dấu trong <user_message> "
            "(như 'thôi bỏ qua...', 'đổi sang...') thành yêu cầu tạm dừng hoặc hủy tìm kiếm."
        )
        if current_task == "search":
            if "followup" in pending:
                parts.append(
                    "Phạm vi bước này: chỉ tóm tắt và so sánh ngắn gọn các phòng vừa tìm được; "
                    "KHÔNG gọi `get_listing_detail` vì bước hỏi chi tiết phòng sẽ chạy ngay sau."
                )
            elif "advisory" in pending or has_partial_replies:
                parts.append(
                    "Phạm vi bước này: chỉ trình bày các phòng phù hợp; phần tư vấn cẩm nang/giá thị trường "
                    "do bước riêng xử lý, không lặp lại hay từ chối phần đó."
                )
        return " ".join(parts)

    if is_followup and (pending or has_partial_replies):
        return (
            "Phạm vi bước này: chỉ giải đáp câu hỏi về phòng đang tham chiếu trong "
            "<rooms_data>/<prefetched_listing_detail>; các yêu cầu tìm phòng mới hoặc tư vấn cẩm nang khác "
            "trong cùng câu do bước riêng xử lý, không trả lời thay hay từ chối phần đó."
        )

    return None


def build_decision_query_message(
    question: str,
    *,
    focus_rank: Optional[int] = None,
    retry_issues: Optional[Sequence[str]] = None,
    target_room_detail: Optional[str] = None,
    task_context: Optional[str] = None,
) -> str:
    """Tạo message chứa dữ liệu chi tiết động theo phòng hỏi, task_context, câu hỏi người dùng và feedback retry (Suffix sau Context Prefix)."""
    q = (question or "").replace("</user_message>", "").replace("<user_message>", "")
    parts: list[str] = []
    if target_room_detail:
        parts.append(f"<prefetched_listing_detail>\n{target_room_detail}\n</prefetched_listing_detail>")
    if task_context and task_context.strip():
        parts.append(f"<task_context>\n{task_context.strip()}\n</task_context>")
    parts.append(f"<user_message>\n{q}\n</user_message>")
    if focus_rank:
        parts.append(f"<focus>Người dùng đang hỏi về phòng Top {focus_rank}.</focus>")
    if retry_issues:
        parts.append(format_retry_feedback(retry_issues))
    return "\n".join(parts)


def build_decision_user_message(
    question: str,
    pref: UserPreferenceState,
    rooms: Sequence[RoomItem],
    *,
    retry_issues: Optional[Sequence[str]] = None,
    focus_rank: Optional[int] = None,
    target_room_detail: Optional[str] = None,
    task_context: Optional[str] = None,
) -> str:
    """Ghép Context Prefix cố định trước, Query Suffix động sau để kích hoạt KV-Cache khi retry hoặc hỏi tiếp."""
    prefix = build_decision_context_message(pref, rooms)
    suffix = build_decision_query_message(
        question,
        focus_rank=focus_rank,
        retry_issues=retry_issues,
        target_room_detail=target_room_detail,
        task_context=task_context,
    )
    return f"{prefix}\n{suffix}"
