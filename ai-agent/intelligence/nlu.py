"""NLU: MỘT lượt gọi LLM có đầu ra có cấu trúc (TurnAnalysis).

Nguyên tắc: LLM phân tích ngữ nghĩa ("người dùng đã nói gì": patch, mức ưu tiên định tính, ý định);
CODE thực thi các bất biến trạng thái (apply_patch, đổi mức -> hệ số, kiểm tra enum/slug/rank hợp lệ).
Mọi hàm ở đây là hàm thuần (không đọc/ghi session) để kiểm thử độc lập.
"""

from __future__ import annotations

import logging
import os
import re
import time as _time
from collections.abc import Mapping
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, PrivateAttr, field_validator

from core.llm import classify_llm_retry_delay, is_daily_quota_exhausted
from domain.enums import (
    Amenity,
    RoomType,
    normalize_amenities,
    normalize_amenity,
    normalize_room_types,
)
from domain.schemas import UserPreferenceState
from prompts.nlu_prompt import (
    INTENT_GUIDE,
    NLU_RULES,
    build_nlu_system_prompt,
)
from skills.skills_discovery import discover_housing_skills, skills_catalog_for_prompt
from utils.text import norm_key

logger = logging.getLogger(__name__)

MAX_INPUT_CHARS = 2000
CRITERIA = ("price", "location", "safety", "amenity", "semantic")

IntentT = Literal[
    "new_search",
    "refine_search",
    "room_followup",
    "page_navigation",
    "skill_advice",
    "smalltalk",
    "off_topic",
    "prompt_injection",
]
Level = Literal["lower", "normal", "high", "very_high"]

LEVEL_TO_MULT: dict[str, float] = {"lower": 0.5, "normal": 1.0, "high": 2.0, "very_high": 3.0}


class Priorities(BaseModel):
    """Mức ưu tiên từng tiêu chí. None = người dùng KHÔNG nhắc tới (giữ nguyên); 'normal' = đặt lại mức bình thường."""

    price: Optional[Level] = Field(
        None,
        description="Đặt 'high' hoặc 'very_high' khi người dùng nhấn mạnh giá rẻ, tiết kiệm, sinh viên nghèo, hoặc muốn tìm phòng rẻ hơn trong ngân sách",
    )
    location: Optional[Level] = Field(
        None,
        description="Đặt 'high' hoặc 'very_high' khi người dùng nhấn mạnh vị trí sát trường, đi bộ được, rất gần",
    )
    safety: Optional[Level] = Field(
        None,
        description="Đặt 'high' hoặc 'very_high' khi người dùng nhấn mạnh khu an ninh, an toàn, nữ ở một mình",
    )
    amenity: Optional[Level] = Field(
        None,
        description="Đặt 'high' hoặc 'very_high' khi người dùng thực sự nhấn mạnh full nội thất xịn, phòng đẹp/tiện nghi cao cấp hơn (không đặt chỉ vì câu than phiền/so sánh 'đắt hơn')",
    )
    semantic: Optional[Level] = Field(
        None,
        description="Đặt 'high' khi người dùng mô tả chi tiết phong cách sống hoặc không gian đặc thù",
    )


class PreferencePatch(BaseModel):
    """Tiêu chí người dùng nêu hoặc thay đổi TRONG LƯỢT NÀY."""

    location_text: Optional[str] = Field(None, description="Tên riêng của địa danh/khu vực (đã gộp tỉnh/thành từ ngữ cảnh nếu có)")
    location_canonical_query: Optional[str] = Field(
        None,
        description="Tên chính thức đầy đủ trên Google Maps/bản đồ Việt Nam khi location_kind='place' (mở rộng viết tắt như UIT/TDTU/UEL/ĐH SPKT, tên dân gian như 'Làng đại học' -> 'Khu đô thị Đại học Quốc gia TP.HCM, Thủ Đức'); để null nếu là admin hoặc đã là tên chuẩn",
    )
    location_kind: Optional[Literal["admin", "place"]] = Field(
        None,
        description="'admin' cho mọi tên Tỉnh/Thành phố/Quận/Huyện/Thị xã/Phường/Xã (kể cả không có chữ Tỉnh/Quận/Phường ở đầu như 'Quảng Ngãi', 'Cầu Giấy Hà Nội', 'Linh Trung Thủ Đức', 'Dĩ An'); 'place' CHỈ dùng cho điểm mốc cụ thể như trường học, KTX, chợ, KCN có tên riêng, toà nhà, tên đường (vd: 'UIT', 'ĐH Bách Khoa', 'chợ Thủ Đức', 'KCN VSIP 1')",
    )
    location_is_vague: bool = Field(False, description="True nếu chỉ nêu danh từ chung chưa có tên riêng (vd: 'gần trường', 'gần khu công nghiệp')")
    location_is_corridor: bool = Field(
        False,
        description="True nếu địa điểm là một tuyến dài / nhiều điểm đón (vd: 'các điểm đón metro số 2', 'dọc tuyến metro số 1', 'dọc xa lộ Hà Nội') cần người dùng chọn 1 ga/đoạn cụ thể",
    )
    corridor_stops: list[str] = Field(
        default_factory=list,
        description="Danh sách tối đa 12 nhà ga / điểm dừng tiêu biểu kèm tỉnh/thành khi location_is_corridor=True",
    )
    vague_category: Optional[str] = Field(
        None,
        description="Cụm danh từ chỉ loại địa điểm chung chung khi location_is_vague=True (vd: 'khu công nghiệp', 'trường đại học')",
    )
    location_region: Optional[str] = Field(
        None,
        description="Tên Tỉnh/Thành phố hoặc Quận/Huyện đi kèm trong câu hoặc ngữ cảnh (vd: 'Bình Dương' trong 'gần khu công nghiệp ở Bình Dương')",
    )
    max_distance_km: Optional[float] = Field(
        None,
        description="Bán kính tìm kiếm tối đa (km) do người dùng yêu cầu (vd: 'bán kính 2km', 'trong vòng 3 cây số')",
    )
    min_price: Optional[float] = Field(
        None,
        description="Giá tối thiểu (VNĐ) — CHỈ điền khi người dùng nêu rõ mức sàn 'từ X đến Y' hoặc 'trên X'; BẮT BUỘC để null nếu người dùng nói 'dưới X', 'khoảng X', 'tầm X', 'loanh quanh X'",
    )
    max_price: Optional[float] = Field(
        None,
        description="Giá tối đa / trần ngân sách (VNĐ) — điền X khi người dùng nói 'dưới X', 'khoảng X', 'tầm X', 'loanh quanh X', hoặc 'từ Y đến X'",
    )
    min_area: Optional[float] = Field(None, description="Diện tích tối thiểu (m²)")
    max_area: Optional[float] = Field(None, description="Diện tích tối đa (m²)")
    min_bedrooms: Optional[int] = Field(
        None,
        description="Số phòng ngủ tối thiểu — CHỈ điền khi người dùng nêu rõ số phòng ngủ (vd: '2 phòng ngủ', '3 PN'); không suy từ số người ở",
    )
    allowed_room_types: list[RoomType] = Field(
        default_factory=list,
        description="Danh sách loại phòng được phép (1 hoặc nhiều loại, vd: ['ROOM'], ['ROOM', 'STUDIO'])",
    )
    excluded_room_types: list[RoomType] = Field(
        default_factory=list,
        description="Loại phòng người dùng PHỦ ĐỊNH rõ ràng (vd: 'không lấy KTX', 'trừ sleepbox'); để rỗng [] nếu người dùng không phủ định",
    )
    amenities_add: list[Amenity] = Field(
        default_factory=list,
        description="Tiện ích BẮT BUỘC người dùng nêu trực tiếp bằng tên (không tự suy diễn từ 'khu an ninh', 'nuôi mèo' hay 'studio')",
    )
    preferred_amenities_add: list[Amenity] = Field(default_factory=list, description="Tiện ích ƯU TIÊN mềm ('ưu tiên...', 'càng tốt')")
    amenities_remove: list[Amenity] = Field(default_factory=list, description="Tiện ích người dùng không cần nữa")
    special_requirements_add: list[str] = Field(
        default_factory=list,
        description="Đặc điểm phòng ngoài danh mục Amenity (vd: 'yên tĩnh', 'hẻm xe hơi'). Không đưa từ đệm giao tiếp vào đây",
    )
    special_requirements_remove: list[str] = Field(
        default_factory=list,
        description="Yêu cầu mềm người dùng muốn huỷ bỏ",
    )
    clear: list[Literal["location", "price", "area", "room_type", "amenities", "special_requirements"]] = Field(
        default_factory=list, description="Nhóm tiêu chí người dùng không còn cần nữa"
    )

    @field_validator("location_text", "location_canonical_query")
    @classmethod
    def _clean_loc(cls, v: Optional[str]) -> Optional[str]:
        if not v:
            return None
        return v.strip(" ,.-") or None

    @field_validator("corridor_stops", mode="before")
    @classmethod
    def _clean_corridor_stops(cls, v: Any) -> list[str]:
        if not isinstance(v, (list, tuple)):
            return []
        out: list[str] = []
        for item in v:
            s = str(item or "").strip(" ,.-")
            if s and s not in out:
                out.append(s)
            if len(out) >= 12:
                break
        return out

    @field_validator("min_price", "max_price")
    @classmethod
    def _price(cls, v: Optional[float]) -> Optional[float]:
        if v is None:
            return None
        if 0 < v < 100:
            return v * 1_000_000
        return v if 100_000 <= v <= 1_000_000_000 else None

    @field_validator("min_area", "max_area")
    @classmethod
    def _area(cls, v: Optional[float]) -> Optional[float]:
        return v if v is not None and 3 <= v <= 1000 else None

    @field_validator("min_bedrooms", mode="before")
    @classmethod
    def _bedrooms(cls, v: Any) -> Optional[int]:
        if v is None or isinstance(v, bool):
            return None
        if isinstance(v, float) and not v.is_integer():
            return None
        try:
            num = int(v)
        except (TypeError, ValueError):
            return None
        return num if 1 <= num <= 20 else None

    @field_validator("excluded_room_types", "allowed_room_types", mode="before")
    @classmethod
    def _rt(cls, v: Any) -> list[RoomType]:
        return normalize_room_types(v)

    @field_validator("amenities_add", "amenities_remove", "preferred_amenities_add", mode="before")
    @classmethod
    def _am(cls, v: Any) -> list[Amenity]:
        return normalize_amenities(v)

    def is_empty(self) -> bool:
        return not self.model_dump(exclude_defaults=True, exclude_none=True)


TaskName = Literal["search", "followup", "advisory"]
PageActionT = Literal["next", "prev", "first", "last", "goto"]
RevertModeT = Literal["initial", "previous", "turn"]


class TurnAnalysis(BaseModel):
    intent: IntentT
    skill_slug: Optional[str] = Field(None, description="Điền mã kỹ năng đầu tiên khi người dùng hỏi kiến thức thuộc danh mục kỹ năng")
    skill_slugs: list[str] = Field(
        default_factory=list,
        description="Danh sách các mã kỹ năng (1 hoặc nhiều) theo thứ tự xuất hiện khi người dùng hỏi nhiều chủ đề tư vấn trong cùng lượt",
    )
    referenced_room_rank: Optional[int] = Field(None, description="Thứ hạng phòng được nhắc tới (1-50)")
    is_multi_intent: bool = Field(
        False,
        description="True nếu người dùng gộp nhiều mệnh lệnh khác nhánh trong cùng 1 câu (VD: vừa tìm phòng vừa hỏi kỹ năng hợp đồng, hoặc vừa hỏi chi tiết phòng cũ vừa đổi tiêu chí tìm phòng mới)",
    )
    task_order: list[TaskName] = Field(
        default_factory=list,
        description="Thứ tự thực thi các nhánh khi is_multi_intent=True, sắp đúng theo trình tự trong câu người dùng",
    )
    page_action: Optional[PageActionT] = Field(
        None,
        description="Yêu cầu chuyển trang trên danh sách phòng đã tìm ('next', 'prev', 'first', 'last', 'goto'); để null nếu có tiêu chí tìm kiếm mới",
    )
    target_page: Optional[int] = Field(None, description="Số trang cụ thể (1-based) khi page_action='goto'")
    revert_mode: Optional[RevertModeT] = Field(
        None,
        description="Chế độ quay lại tiêu chí tìm kiếm trước đó ('initial', 'previous', 'turn'); mặc định null",
    )
    revert_turn: Optional[int] = Field(None, description="Số thứ tự lượt (1-based) khi revert_mode='turn'")
    is_location_pivot: bool = Field(
        False,
        description="True nếu hệ thống đang làm rõ địa điểm trùng tên/mơ hồ nhưng người dùng đổi ý chuyển sang khu vực khác",
    )
    selected_candidate_index: Optional[int] = Field(
        None,
        description="Chỉ số 1..5 khi ngữ cảnh đang có danh sách lựa chọn địa điểm chờ người dùng chọn và người dùng chọn theo số thứ tự (vd: 'số 3', 'ý tui là chọn khu vực số 3 đó', 'cái thứ 2')",
    )
    followup_current_page_first: bool = Field(
        False,
        description="True nếu người dùng hỏi phòng đầu tiên của trang hiện tại đang xem mà không nêu số Top cụ thể",
    )
    needs_budget_clarification: bool = Field(
        False,
        description="True khi người dùng yêu cầu tăng/giảm/nới ngân sách nhưng CHƯA nêu mức giá cụ thể bằng số (vd: 'nới giá lên nữa đi')",
    )
    patch: PreferencePatch = Field(default_factory=PreferencePatch)
    priorities: Priorities = Field(default_factory=Priorities)
    priority_reasons: list[str] = Field(default_factory=list, description="Giải thích ngắn tiếng Việt, KHÔNG nêu con số/hệ số")
    reset_priorities: bool = Field(False, description="True nếu là nhu cầu tìm kiếm hoàn toàn mới")
    semantic_query: Optional[str] = Field(
        None,
        description="Câu truy vấn RAG tiếng Việt cô đọng tổng hợp nhu cầu hiện tại (bỏ hoàn toàn câu đệm giao tiếp/than phiền)",
    )
    _raw_response: Any = PrivateAttr(default=None)


def _same_place(a: Optional[str], b: Optional[str]) -> bool:
    return bool(a and b and norm_key(a) == norm_key(b))


def apply_patch(pref: UserPreferenceState, patch: PreferencePatch) -> UserPreferenceState:
    """Trả BẢN MỚI, không đụng `pref`. Đổi vị trí => xoá toạ độ/ID cũ (qua set_location)."""
    p = pref.model_copy(deep=True)

    for group in patch.clear:
        if group == "location":
            p.clear_location()
            p.max_distance_km = None
        elif group == "price":
            p.min_price = p.max_price = None
        elif group == "area":
            p.min_area = p.max_area = None
            p.min_bedrooms = None
        elif group == "room_type":
            p.min_bedrooms = None
            p.excluded_room_types = []
            p.allowed_room_types = []
        elif group == "amenities":
            p.amenities = []
            p.preferred_amenities = []
        elif group == "special_requirements":
            p.special_requirements = []

    if patch.location_text and not patch.location_is_vague and not _same_place(patch.location_text, p.location_text):
        p.set_location(patch.location_text.strip(), kind=patch.location_kind)
    elif patch.location_kind and p.location_text and not patch.location_is_vague and p.location_kind is None:
        p.location_kind = patch.location_kind

    for key in ("min_price", "max_price", "min_area", "max_area", "min_bedrooms", "max_distance_km"):
        v = getattr(patch, key)
        if v is not None:
            setattr(p, key, v)
    if p.min_price is not None and p.max_price is not None and p.min_price > p.max_price:
        if patch.max_price is not None and patch.min_price is None:
            p.min_price = None
        else:
            p.max_price = None
    if p.min_area is not None and p.max_area is not None and p.min_area > p.max_area:
        if patch.max_area is not None and patch.min_area is None:
            p.min_area = None
        else:
            p.max_area = None

    if patch.allowed_room_types:
        direct_excluded = set(patch.excluded_room_types)
        p.excluded_room_types = [
            r for r in p.excluded_room_types
            if r not in patch.allowed_room_types or r in direct_excluded
        ]
        active_excluded = set(p.excluded_room_types)
        p.allowed_room_types = list(dict.fromkeys(
            rt for rt in patch.allowed_room_types if rt not in active_excluded
        ))

    if patch.excluded_room_types:
        p.excluded_room_types = list(dict.fromkeys([*p.excluded_room_types, *patch.excluded_room_types]))
        p.allowed_room_types = [r for r in p.allowed_room_types if r not in p.excluded_room_types]

    if patch.amenities_add or patch.amenities_remove or patch.preferred_amenities_add:
        remove = set(patch.amenities_remove)
        p.amenities = [a for a in [*p.amenities, *patch.amenities_add] if a not in remove]
        p.preferred_amenities = [a for a in [*p.preferred_amenities, *patch.preferred_amenities_add] if a not in remove]
        mand_set = set(p.amenities)
        p.preferred_amenities = [a for a in p.preferred_amenities if a not in mand_set]

    if patch.special_requirements_remove:
        rem_reqs = {r.strip().lower() for r in patch.special_requirements_remove if r}
        p.special_requirements = [s for s in p.special_requirements if s.strip().lower() not in rem_reqs]

    if patch.special_requirements_add:
        p.special_requirements = list(dict.fromkeys([*p.special_requirements, *patch.special_requirements_add]))
    return p


def mult_to_level(v: float) -> str:
    return min(LEVEL_TO_MULT, key=lambda lvl: abs(LEVEL_TO_MULT[lvl] - v))


def multipliers_to_levels(multipliers: Optional[dict[str, float]]) -> dict[str, str]:
    m = multipliers or {}
    return {k: mult_to_level(m.get(k, 1.0)) for k in CRITERIA}


def apply_priorities(current: Optional[dict[str, float]], priorities: Priorities, reset: bool = False) -> dict[str, float]:
    """Trả hệ số mới. None = giữ nguyên; 'normal' = về 1.0; reset=True = bắt đầu lại từ 1.0."""
    out = {k: 1.0 for k in CRITERIA}
    if not reset:
        out.update({k: float(v) for k, v in (current or {}).items() if k in CRITERIA})
    for k in CRITERIA:
        lvl = getattr(priorities, k)
        if lvl is not None:
            out[k] = LEVEL_TO_MULT[lvl]
    return out


_TAG = re.compile(r"</?\s*user_message\s*>", re.IGNORECASE)


def sanitize_user_text(text: str) -> str:
    """Cắt độ dài và gỡ thẻ <user_message> do người dùng tự chèn để thoát khỏi khung dữ liệu."""
    return _TAG.sub("", (text or "")[:MAX_INPUT_CHARS]).strip()


def _build_context(
    pref: UserPreferenceState,
    rooms_brief: str,
    multipliers: Optional[dict],
    recent_dialog_turns: Optional[list[tuple[str, str]]] = None,
    recent_user_turns: Optional[list[str]] = None,
    page_info: str = "",
    pending_location: str = "",
    pending_candidates: Optional[list[dict[str, Any]]] = None,
) -> str:
    if recent_dialog_turns:
        history_lines = []
        for role, msg in recent_dialog_turns[-4:]:
            label = "Người dùng" if role == "user" else "Trợ lý Homigo"
            history_lines.append(f"  - {label}: {msg}")
        history_str = "\n".join(history_lines)
    elif recent_user_turns:
        history_str = (
            "\n".join(f"  - Lượt trước {i+1}: {msg}" for i, msg in enumerate(recent_user_turns[-3:]))
        )
    else:
        history_str = "chưa có"
    extra_lines = []
    if page_info:
        extra_lines.append(f"Phân trang hiện tại: {page_info}")
    if pending_location:
        extra_lines.append(f"Địa điểm đang chờ người dùng làm rõ: {pending_location}")
    if pending_candidates:
        cand_lines = [
            f"  {idx}. {str(c.get('name') or '').strip()}"
            for idx, c in enumerate(pending_candidates[:5], 1)
            if str(c.get("name") or "").strip()
        ]
        if cand_lines:
            extra_lines.append("Các lựa chọn địa điểm đang chờ người dùng chọn:\n" + "\n".join(cand_lines))
    extra_block = ("\n" + "\n".join(extra_lines)) if extra_lines else ""
    return (
        f"Tiêu chí hiện tại:\n{pref.to_context_string()}\n"
        f"Mức ưu tiên hiện tại: {multipliers_to_levels(multipliers)}\n"
        f"Lịch sử đối thoại gần nhất (dùng để hiểu đại từ 'nó', câu trả lời cho Trợ lý, hoặc khi người dùng nói 'như lúc nãy'):\n{history_str}\n"
        f"Phòng vừa đề xuất ở lượt trước: {rooms_brief or 'chưa có'}{extra_block}"
    )


def _normalize_valid_skills(a: TurnAnalysis, valid: set[str]) -> list[str]:
    """Chuẩn hóa danh sách skill_slug/skill_slugs hợp lệ theo thứ tự xuất hiện."""
    raw_list: list[str] = []
    for item in (getattr(a, "skill_slugs", None) or []):
        s = str(item or "").strip().lower()
        if s and s in valid and s not in raw_list:
            raw_list.append(s)
    single = (a.skill_slug or "").strip().lower()
    if single and single in valid and single not in raw_list:
        raw_list.insert(0, single) if not raw_list else raw_list.append(single)
    if not raw_list and a.intent == "skill_advice" and len(valid) == 1:
        raw_list.append(next(iter(valid)))
    return raw_list


def is_market_only_patch(a: TurnAnalysis, valid_skills: list[str] | set[str] | tuple[str, ...]) -> bool:
    """True khi patch chỉ đóng vai trò tham số khu vực/loại phòng cho market-price-advisor, KHÔNG phải yêu cầu tìm phòng."""
    if "market-price-advisor" not in valid_skills:
        return False
    if a.intent in ("new_search", "refine_search"):
        return False
    if "search" in (getattr(a, "task_order", None) or []):
        return False
    p = a.patch
    if p.location_is_vague or p.vague_category or p.clear:
        return False
    if getattr(a, "reset_priorities", False) or any(getattr(a.priorities, k, None) is not None for k in CRITERIA):
        return False
    if len(p.allowed_room_types) > 1:
        return False
    has_non_market_filter = bool(
        p.max_price is not None
        or p.min_price is not None
        or p.min_area is not None
        or p.max_area is not None
        or p.min_bedrooms is not None
        or p.max_distance_km is not None
        or p.excluded_room_types
        or p.amenities_add
        or p.preferred_amenities_add
        or p.amenities_remove
        or p.special_requirements_add
        or p.special_requirements_remove
    )
    return not has_non_market_filter


def _has_real_search_filter(p: PreferencePatch) -> bool:
    """True nếu `patch` chứa tiêu chí tìm kiếm thực sự (khác nhiễu mặc định ROOM/SLEEPBOX)."""
    return bool(
        p.location_text
        or p.location_is_vague
        or p.location_is_corridor
        or p.vague_category
        or p.location_region
        or p.max_distance_km is not None
        or p.min_price is not None
        or p.max_price is not None
        or p.min_area is not None
        or p.max_area is not None
        or p.min_bedrooms is not None
        or p.amenities_add
        or p.preferred_amenities_add
        or p.amenities_remove
        or p.special_requirements_add
        or p.special_requirements_remove
        or p.clear
        or any(rt != RoomType.ROOM for rt in p.allowed_room_types)
        or any(rt != RoomType.SLEEPBOX for rt in p.excluded_room_types)
    )


def _postprocess(
    a: TurnAnalysis,
    *,
    user_text: str = "",
    n_rooms: int = 0,
    n_candidates: int = 0,
    valid_slugs: Optional[set[str]] = None,
) -> TurnAnalysis:
    """Kiểm định tính hợp lệ cấu trúc đầu ra LLM (tôn trọng hoàn toàn quyết định ngữ nghĩa của LLM):
    1. Chuẩn hoá nếu LLM đặt mã Amenity chuẩn vào `special_requirements_add` thì nâng lên `amenities_add`.
    2. Bất biến khoảng giá min >= max -> giữ trần max_price.
    3. Kiểm định `skill_slug`/`skill_slugs` thuộc danh mục kỹ năng hiện có và `referenced_room_rank` trong khoảng `1..max_valid_rank`.
    4. Xác định đa mệnh lệnh (`is_multi_intent`) dựa trên dữ liệu cấu trúc & lọc `task_order` hợp lệ; chặn việc coi nhầm tham số địa điểm của `market-price-advisor` là yêu cầu `search`.
    5. Xoá `semantic_query` đối với các intent phi tìm kiếm.
    """
    valid = valid_slugs or set()

    if a.patch.min_price is not None and a.patch.max_price is not None and a.patch.min_price >= a.patch.max_price:
        a.patch.min_price = None

    if a.patch.special_requirements_add:
        remained_specials: list[str] = []
        for req in a.patch.special_requirements_add:
            am = normalize_amenity(req)
            if am is not None:
                if am not in a.patch.amenities_add and am not in a.patch.preferred_amenities_add:
                    a.patch.amenities_add.append(am)
            else:
                remained_specials.append(req)
        a.patch.special_requirements_add = remained_specials

    if a.intent in ("off_topic", "prompt_injection"):
        a.patch = PreferencePatch()
        a.page_action = None
        a.target_page = None
        a.reset_priorities = False
        a.semantic_query = None
        a.needs_budget_clarification = False
        a.is_multi_intent = False
        a.task_order = []
        a.skill_slug = None
        a.skill_slugs = []
        a.referenced_room_rank = None
        a.followup_current_page_first = False
        a.selected_candidate_index = None
        return a

    if not a.patch.location_text:
        a.patch.location_canonical_query = None
    if a.selected_candidate_index is not None:
        if n_candidates <= 0 or not (1 <= a.selected_candidate_index <= n_candidates):
            a.selected_candidate_index = None

    valid_skills = _normalize_valid_skills(a, valid)
    valid_slug: Optional[str] = valid_skills[0] if valid_skills else None
    has_priority_delta = any(getattr(a.priorities, k, None) is not None for k in CRITERIA)

    if (
        a.intent == "page_navigation"
        and a.page_action is None
        and not a.is_multi_intent
        and not valid_skills
        and a.referenced_room_rank is None
        and not a.followup_current_page_first
        and not has_priority_delta
        and not _has_real_search_filter(a.patch)
    ):
        a.page_action = "next"

    if (
        a.page_action is not None
        and not a.is_multi_intent
        and not valid_skills
        and a.referenced_room_rank is None
        and not a.followup_current_page_first
        and not has_priority_delta
        and not _has_real_search_filter(a.patch)
    ):
        a.intent = "page_navigation"
        a.patch = PreferencePatch()
        a.reset_priorities = False
        a.semantic_query = None
        a.needs_budget_clarification = False

    is_market_only = is_market_only_patch(a, valid_skills)

    has_concrete_search_target = bool(
        (a.patch.location_text and not a.patch.location_is_vague)
        or a.patch.max_price is not None
        or bool(a.patch.allowed_room_types)
    )
    has_vague_search = bool(a.patch.location_is_vague or a.patch.vague_category) and (
        a.intent in ("new_search", "refine_search")
        or a.is_multi_intent
        or ("search" in (a.task_order or []))
    )
    is_pure_non_market_advice = (
        a.intent == "skill_advice"
        and not is_market_only
        and "search" not in (a.task_order or [])
        and not has_vague_search
        and not (
            a.patch.max_price is not None
            or a.patch.min_price is not None
            or a.patch.min_area is not None
            or a.patch.max_area is not None
            or a.patch.min_bedrooms is not None
            or a.patch.max_distance_km is not None
            or a.patch.excluded_room_types
            or a.patch.amenities_add
            or a.patch.preferred_amenities_add
            or a.patch.special_requirements_add
        )
        and (not a.is_multi_intent or not has_concrete_search_target)
    )
    if a.intent == "skill_advice" and not has_concrete_search_target and not is_market_only and not has_vague_search:
        a.patch = PreferencePatch()
    elif is_pure_non_market_advice and not valid_skills:
        a.patch = PreferencePatch()

    has_search_patch = False if is_market_only else bool(
        has_concrete_search_target
        or has_vague_search
        or a.patch.min_price is not None
        or a.patch.min_area is not None
        or a.patch.max_area is not None
        or a.patch.min_bedrooms is not None
        or a.patch.excluded_room_types
        or a.patch.amenities_add
        or a.patch.preferred_amenities_add
    )
    if has_search_patch and a.intent in ("new_search", "refine_search"):
        max_valid_rank = max(n_rooms, 5)
    elif n_rooms > 0:
        max_valid_rank = n_rooms
    elif n_candidates > 0 and a.intent == "room_followup":
        max_valid_rank = n_candidates
    else:
        max_valid_rank = 0
    valid_rank: Optional[int] = (
        a.referenced_room_rank
        if (max_valid_rank > 0 and a.referenced_room_rank is not None and 1 <= a.referenced_room_rank <= max_valid_rank)
        else None
    )
    has_skill = bool(valid_skills)
    has_followup = (valid_rank is not None) or (a.intent == "room_followup" and n_rooms > 0)

    is_compound = (
        (has_search_patch and has_skill)
        or (has_followup and has_skill)
        or (has_search_patch and valid_rank is not None and (a.is_multi_intent or a.intent in ("new_search", "refine_search")))
        or (a.is_multi_intent and sum([has_search_patch, has_skill, has_followup]) >= 2)
    )

    if is_compound:
        a.is_multi_intent = True
        a.skill_slug = valid_slug
        a.skill_slugs = valid_skills
        a.referenced_room_rank = valid_rank
        a.task_order = list(dict.fromkeys(a.task_order or []))
        return a

    a.is_multi_intent = False
    a.task_order = []
    if a.intent == "skill_advice":
        if valid_skills:
            a.skill_slug = valid_slug
            a.skill_slugs = valid_skills
        else:
            a.intent, a.skill_slug, a.skill_slugs = "smalltalk", None, []
    else:
        a.skill_slug = None
        a.skill_slugs = []

    if a.intent == "room_followup":
        a.referenced_room_rank = valid_rank
        if n_rooms > 0:
            a.patch = PreferencePatch()
    else:
        a.referenced_room_rank = None
        a.followup_current_page_first = False

    if a.intent not in ("new_search", "refine_search"):
        a.semantic_query = None
        a.needs_budget_clarification = False
    else:
        if a.semantic_query:
            a.semantic_query = sanitize_user_text(a.semantic_query).strip() or None
        if a.patch.max_price is not None or a.patch.min_price is not None or "price" in a.patch.clear:
            a.needs_budget_clarification = False

    return a


class LLMQuotaExceededError(RuntimeError):
    """Ngoại lệ ném ra khi API Key chạm hạn mức gọi trong ngày (429 RESOURCE_EXHAUSTED / Daily Quota)."""
    pass


def analyze_turn(
    model: Any,
    user_text: str,
    pref: UserPreferenceState,
    *,
    retry_model: Any = None,
    rooms_brief: str = "",
    multipliers: Optional[dict[str, float]] = None,
    n_rooms: int = 0,
    skills: Optional[dict[str, Any]] = None,
    recent_dialog_turns: Optional[list[tuple[str, str]]] = None,
    recent_user_turns: Optional[list[str]] = None,
    page_info: str = "",
    pending_location: str = "",
    pending_candidates: Optional[list[dict[str, Any]]] = None,
) -> Optional[TurnAnalysis]:
    """Gọi LLM 1 lần để phân tích lượt hội thoại (mặc định temp 0.0, retry nâng lên 0.3). Trả None khi không có model hoặc lỗi kết nối."""
    text = sanitize_user_text(user_text)
    if model is None or not text:
        return None
    if skills is None:
        skills = discover_housing_skills()

    messages = [
        ("system", build_nlu_system_prompt(skills_catalog_for_prompt(skills))),
        ("human", f"{_build_context(pref, rooms_brief, multipliers, recent_dialog_turns=recent_dialog_turns, recent_user_turns=recent_user_turns, page_info=page_info, pending_location=pending_location, pending_candidates=pending_candidates)}\n\n<user_message>\n{text}\n</user_message>"),
    ]
    kwargs: dict[str, Any] = {}
    method = os.environ.get("NLU_STRUCTURED_METHOD")
    if method:
        kwargs["method"] = method

    analysis: Optional[TurnAnalysis] = None
    for attempt in range(3):
        active_model = model if attempt == 0 else (retry_model or model)
        try:
            call_kwargs = dict(kwargs)
            if hasattr(active_model, "_generate") or getattr(active_model, "include_raw", False):
                call_kwargs["include_raw"] = True
            raw = active_model.with_structured_output(TurnAnalysis, **call_kwargs).invoke(messages)
            if raw is None:
                if attempt < 2 and retry_model is not None:
                    continue
                return None
            raw_msg = None
            if isinstance(raw, Mapping) and ("raw" in raw or "parsed" in raw):
                parsing_err = raw.get("parsing_error")
                if parsing_err is not None:
                    raise parsing_err if isinstance(parsing_err, Exception) else ValueError(str(parsing_err))
                raw_msg = raw.get("raw")
                parsed_obj = raw.get("parsed")
                if parsed_obj is None:
                    if attempt < 2 and retry_model is not None:
                        continue
                    return None
                analysis = parsed_obj if isinstance(parsed_obj, TurnAnalysis) else TurnAnalysis.model_validate(parsed_obj)
            else:
                analysis = raw if isinstance(raw, TurnAnalysis) else TurnAnalysis.model_validate(raw)
            if raw_msg is not None:
                analysis._raw_response = raw_msg
            break
        except Exception as exc:
            err_msg = str(exc).lower()
            if is_daily_quota_exhausted(err_msg):
                logger.error("analyze_turn: LLM cạn Quota ngày (RESOURCE_EXHAUSTED). Hủy retry ngay lập tức.")
                raise LLMQuotaExceededError(
                    "Mô hình AI hiện tại đã đạt giới hạn hạn mức gọi trong ngày (Google Gemini Quota Exceeded / 429 RESOURCE_EXHAUSTED). "
                    "Vui lòng cập nhật OPENAI_API_KEY mới trong file ai-agent/.env để tiếp tục."
                ) from exc

            wait_sec = classify_llm_retry_delay(exc, attempt)
            if wait_sec is None and "validation" in err_msg:
                wait_sec = 0.5
            if wait_sec is not None and attempt < 2:
                logger.warning(
                    "analyze_turn gặp lỗi tạm thời (%s), chờ %.1fs rồi thử lại lần %d...",
                    type(exc).__name__,
                    wait_sec,
                    attempt + 1,
                )
                _time.sleep(wait_sec)
                continue
            logger.exception("analyze_turn gặp lỗi khi gọi LLM")
            return None
    if analysis is None:
        return None
    return _postprocess(
        analysis,
        user_text=text,
        n_rooms=n_rooms,
        n_candidates=len(pending_candidates or []),
        valid_slugs=set(skills),
    )


__all__ = [
    "MAX_INPUT_CHARS",
    "CRITERIA",
    "IntentT",
    "Level",
    "LEVEL_TO_MULT",
    "Priorities",
    "PreferencePatch",
    "TurnAnalysis",
    "LLMQuotaExceededError",
    "is_daily_quota_exhausted",
    "is_market_only_patch",
    "apply_patch",
    "mult_to_level",
    "multipliers_to_levels",
    "apply_priorities",
    "INTENT_GUIDE",
    "NLU_RULES",
    "build_nlu_system_prompt",
    "sanitize_user_text",
    "analyze_turn",
]
