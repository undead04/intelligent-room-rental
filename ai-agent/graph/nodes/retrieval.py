from __future__ import annotations

import logging
import re
from typing import Any, Optional

from core.config import (
    BROAD_AREA_ADAPTIVE_RADII_KM,
    BROAD_AREA_RADIUS_KM,
    CORRIDOR_ADAPTIVE_RADII_KM,
    CORRIDOR_RADIUS_KM,
    DEFAULT_ADAPTIVE_RADII_KM,
    DEFAULT_RADIUS_KM,
    DEFAULT_SEARCH_LIMIT,
    LLM_NLU_TEMPERATURE,
    MAX_PAGED_ROOMS,
)
from domain.enums import amenity_label
from domain.schemas import AnchorPoint, RoomItem, UserPreferenceState
from graph.deps import Deps
from graph.replies import reply_when_no_rooms
from graph.tracing import emit_trace, resolve_trace_target, tool_event
from intelligence.intent_weights import compute_normalized_weights
from intelligence.nlu import sanitize_user_text
from safety.grounding import verify_context_grounding
from safety.guardrails import scan_untrusted_text
from tools.location_service import (
    infer_region_from_location_text,
    infer_region_from_preference,
    resolve_corridor_anchors,
    resolve_location_with_retry,
)
from utils.text import norm_key

logger = logging.getLogger(__name__)

_BROAD_AREA_RE = re.compile(
    r"\b(?:lang\s+dai\s+hoc|dai\s+hoc\s+quoc\s+gia|dhqg|khu\s+do\s+thi|kdt|"
    r"khu\s+cong\s+nghiep|kcn|khu\s+che\s+xuat|kcx|khu\s+cong\s+nghe\s+cao|kcnc|"
    r"khu\s+dan\s+cu|kdc|khu\s+du\s+lich|phu\s+my\s+hung|thao\s+dien|"
    r"vinhomes|ecopark|sala|hoa\s+lac|san\s+bay|thanh\s+pho\s+moi)\b"
)


def _is_broad_area_location(location_text: Optional[str]) -> bool:
    """Nhận diện khu vực/khuôn viên rộng (làng đại học, KĐT, KCN...) cần bán kính tìm kiếm rộng hơn điểm đơn lẻ."""
    norm = norm_key(location_text or "")
    return bool(norm and _BROAD_AREA_RE.search(norm))

_MAJOR_CITY_KEYS = (
    "ho chi minh", "tp hcm", "tphcm", "sai gon",
    "ha noi", "binh duong", "da nang",
    "dong nai", "bien hoa", "can tho",
    "nha trang", "vung tau", "da lat", "hai phong", "hue",
)


def _infer_session_region_hint(
    pref: UserPreferenceState,
    session: Any,
    vague: dict[str, Any],
    *,
    intent: Optional[str] = None,
) -> Optional[str]:
    """Suy ra gợi ý tỉnh/thành (region_hint) cho địa điểm cụ thể từ ngữ cảnh lượt hiện tại hoặc lịch sử phiên."""
    explicit_region = vague.get("region")
    if explicit_region:
        return str(explicit_region)
    if pref.location_kind != "place":
        return None
    self_region = infer_region_from_location_text(pref.location_text)
    if self_region:
        return self_region
    cur_loc = norm_key(pref.location_text or "")
    if any(c in cur_loc for c in _MAJOR_CITY_KEYS):
        return None
    if intent == "new_search":
        return None

    snapshots = list(getattr(session, "turn_snapshots", []) or [])
    pref_hist = list(getattr(session, "preference_history", []) or [])
    prev_prefs = list(reversed(snapshots)) + list(reversed(pref_hist[:-1] if len(pref_hist) > 1 else []))
    for p in prev_prefs:
        hint = infer_region_from_preference(p)
        if hint:
            return hint
    return None


def synthesize_structured_query(pref: UserPreferenceState) -> str:
    """Tổng hợp câu truy vấn ngữ nghĩa chuẩn hoá từ trạng thái tích lũy UserPreferenceState."""
    parts: list[str] = []
    rt_label = ", ".join(r.label_vi for r in pref.allowed_room_types) if pref.allowed_room_types else "Phòng trọ"
    parts.append(rt_label)
    if pref.location_text:
        parts.append(f"khu vực {pref.location_text}")
    if pref.min_bedrooms is not None:
        parts.append(f"từ {pref.min_bedrooms} phòng ngủ")
    for a in pref.amenities:
        lbl = amenity_label(a)
        if lbl and norm_key(lbl) not in norm_key(", ".join(parts)):
            parts.append(lbl)
    for a in pref.preferred_amenities:
        lbl = amenity_label(a)
        if lbl and norm_key(lbl) not in norm_key(", ".join(parts)):
            parts.append(f"ưu tiên {lbl}")
    for req in pref.special_requirements:
        if req and norm_key(req) not in norm_key(", ".join(parts)):
            parts.append(req)
    return ", ".join(parts) or "phòng trọ"


def build_query(
    pref: UserPreferenceState,
    user_text: str = "",
    semantic_query: Optional[str] = None,
) -> str:
    """Xây dựng câu truy vấn RAG theo kiến trúc Dual-Layer:
    - Lớp 1 (Ưu tiên): semantic_query do LLM viết lại tự nhiên, giàu ngữ nghĩa.
    - Lớp 2 (Dự phòng): synthesize_structured_query(pref) tự động tổng hợp từ UserPreferenceState.
    - Fallback: sanitize_user_text(user_text) nếu cả 2 lớp trên đều rỗng.
    """
    if semantic_query and len(semantic_query.strip()) >= 4:
        return sanitize_user_text(semantic_query).strip()
    has_structured = bool(
        pref.allowed_room_types
        or pref.location_text
        or pref.min_bedrooms is not None
        or pref.amenities
        or pref.preferred_amenities
        or pref.special_requirements
    )
    if has_structured:
        return synthesize_structured_query(pref)
    raw = sanitize_user_text(user_text)[:300]
    return raw or "Phòng trọ"


def _summarize_dropped(rooms: list[RoomItem], dropped: list[tuple[str, str]], limit: int = 5) -> list[str]:
    """Tạo tóm tắt ngắn các phòng bị loại bởi ràng buộc cứng để AI phân tích nguyên nhân khi 0 phòng."""
    if not dropped:
        return []
    by_id = {r.id: r for r in rooms}
    summary: list[str] = []
    for rid, reason in dropped[:limit]:
        r = by_id.get(rid)
        if r is None:
            summary.append(f"Phòng {rid}: bị loại do {reason}")
            continue
        meta_parts = [f"giá {r.price}" if r.price else "giá thoả thuận"]
        if r.area_m2:
            meta_parts.append(f"{r.area_m2:g}m²")
        if r.room_type:
            meta_parts.append(r.room_type.label_vi)
        if r.distance:
            meta_parts.append(f"cách {r.distance}")
        title = (r.title or rid).strip()
        if len(title) > 70:
            title = title[:69] + "…"
        summary.append(f"{title} ({', '.join(meta_parts)}): bị loại do {reason}")
    return summary


def make_retrieval_node(deps: Deps):
    def retrieval_node(state: dict[str, Any]) -> dict[str, Any]:
        pref = (state.get("preferences") or UserPreferenceState()).model_copy(deep=True)
        multipliers = state.get("multipliers") or {}
        weights = dict(state.get("computed_weights") or {})
        trace = resolve_trace_target(deps).sink()
        session = deps.sessions.get_or_create_session(state["session_id"])
        vague = state.get("vague_location_info") or {}
        status, candidates = "ok", []

        corridor_stops = [str(s).strip() for s in (state.get("corridor_stops") or []) if s and str(s).strip()]
        if corridor_stops and not pref.has_point:
            region_hint = _infer_session_region_hint(pref, session, vague, intent=state.get("intent"))
            resolved_anchors = tool_event(
                trace,
                "resolve_corridor_anchors",
                {"stops": corridor_stops, "region_hint": region_hint},
                lambda: resolve_corridor_anchors(corridor_stops, deps.geocode, region_hint),
                lambda items: {"resolved_count": len(items), "names": [x.get("name") for x in items]},
                node="retrieval_node",
            )
            if len(resolved_anchors) >= 2:
                pref.set_location(
                    pref.location_text,
                    kind="place",
                    anchors=[AnchorPoint(**a) for a in resolved_anchors],
                )
                weights = compute_normalized_weights(pref, multipliers)
            elif len(resolved_anchors) == 1:
                only = resolved_anchors[0]
                pref.set_location(
                    pref.location_text or only["name"],
                    kind="place",
                    lat=only["lat"],
                    lng=only["lng"],
                )
                weights = compute_normalized_weights(pref, multipliers)
            else:
                status = "ambiguous"
                candidates = [{"name": s, "kind": "place"} for s in corridor_stops[:5]]
        elif pref.location_text and not pref.has_point and not pref.has_admin:
            region_hint = _infer_session_region_hint(pref, session, vague, intent=state.get("intent"))
            canonical_q = (state.get("location_canonical_query") or "").strip() or None
            args = {"query": pref.location_text, "kind": pref.location_kind, "region_hint": region_hint}
            if canonical_q:
                args["canonical_query"] = canonical_q

            def _loc_state() -> dict[str, Any]:
                return {
                    "location_text": pref.location_text,
                    "location_kind": pref.location_kind,
                    "lat": pref.lat,
                    "lng": pref.lng,
                    "city_id": pref.city_id,
                    "district_id": pref.district_id,
                    "ward_id": pref.ward_id,
                }

            retry_attempts: list[dict[str, Any]] = []

            def _resolve_and_apply():
                nonlocal retry_attempts
                r, retry_attempts = resolve_location_with_retry(
                    pref.location_text,
                    pref.location_kind,
                    deps.admin_lookup,
                    deps.geocode,
                    region_hint,
                    canonical_query=canonical_q,
                    llm=deps.get_llm(temperature=LLM_NLU_TEMPERATURE) if callable(getattr(deps, "get_llm", None)) else None,
                )
                if r.kind == "admin":
                    pref.set_location(pref.location_text, kind="admin", **r.ids)
                elif r.kind == "point":
                    pref.lat, pref.lng, pref.location_kind = r.lat, r.lng, "place"
                return r

            res = tool_event(
                trace,
                "resolve_location",
                args,
                _resolve_and_apply,
                lambda r: {
                    "kind": r.kind,
                    "ids": r.ids,
                    "lat": r.lat,
                    "lng": r.lng,
                    "candidates": len(r.candidates),
                    "attempts": len(retry_attempts),
                },
                node="retrieval_node",
                state_before=_loc_state,
                state_after=_loc_state,
            )
            if len(retry_attempts) > 1:
                emit_trace(
                    trace,
                    "resolve_location_retry",
                    node="retrieval_node",
                    attempts=retry_attempts,
                    final_kind=res.kind,
                )
            if res.kind == "point":
                weights = compute_normalized_weights(pref, multipliers)
            elif res.kind == "admin_not_found":
                status = "admin_not_found"
            elif res.kind == "ambiguous":
                status, candidates = "ambiguous", res.candidates
            elif res.kind == "unresolved_point":
                status = "location_not_found"

        rooms: list[RoomItem] = []
        search_error: Optional[str] = None
        search_args: dict[str, Any] = {}
        ctx = None

        def _execute_search_and_ground(args: dict[str, Any]) -> tuple[list[RoomItem], Optional[str], Any]:
            cur_rooms: list[RoomItem] = []
            cur_err: Optional[str] = None
            call_args = dict(args)
            try:
                data = tool_event(
                    trace,
                    "search_rooms",
                    call_args,
                    lambda: deps.search_rooms(call_args),
                    lambda d: {"ok": bool(d.get("ok")), "rooms_found": len(d.get("data") or []), "error": d.get("error")},
                )
                if data.get("ok"):
                    cur_rooms = [
                        RoomItem.from_backend_result(
                            raw,
                            rank=i,
                            target_lat=pref.lat,
                            target_lng=pref.lng,
                            target_anchors=pref.anchors or None,
                        )
                        for i, raw in enumerate(data.get("data") or [], 1)
                    ]
                else:
                    cur_err = str(data.get("error") or "Lỗi search_rooms")
            except Exception as e:
                cur_err = str(e)

            safe = []
            for r in cur_rooms:
                flags = scan_untrusted_text(r.title)
                if flags:
                    logger.warning("Loại tin đăng nghi injection %s: %s", r.id, flags)
                    emit_trace(trace, "suspicious_listing", node="retrieval_node", listing_id=r.id, rules=flags)
                else:
                    safe.append(r)

            cur_ctx = verify_context_grounding(
                safe,
                pref,
                last_search_args=args,
                area_name=pref.location_text,
                market_fetcher=deps.market_fetcher,
            )
            return safe, cur_err, cur_ctx

        if status == "ok":
            is_corridor = bool(pref.anchors)
            is_broad = _is_broad_area_location(pref.location_text)
            if is_corridor:
                base_radius = pref.max_distance_km or CORRIDOR_RADIUS_KM
            else:
                base_radius = pref.max_distance_km or (BROAD_AREA_RADIUS_KM if is_broad else DEFAULT_RADIUS_KM)
            search_args = {
                "query": build_query(
                    pref,
                    user_text=state.get("user_message", ""),
                    semantic_query=state.get("semantic_query"),
                ),
                "lat": pref.lat,
                "lng": pref.lng,
                "min_price": pref.min_price,
                "max_price": pref.max_price,
                "min_area": pref.min_area,
                "max_area": pref.max_area,
                "amenities": [a.value for a in pref.amenities] or None,
                "preferred_amenities": [a.value for a in pref.preferred_amenities] or None,
                "max_distance_km": base_radius if pref.has_point else None,
                "weights": weights or None,
                "prefer_cheapest": float(multipliers.get("price", 1.0)) > 1.0,
                "include_amenity_overall": float(multipliers.get("amenity", 1.0)) > 1.0,
                "limit": MAX_PAGED_ROOMS,
            }
            if is_corridor:
                search_args["anchors"] = [a.model_dump() for a in pref.anchors]
            for key in ("city_id", "district_id", "ward_id", "min_bedrooms"):
                if getattr(pref, key) is not None:
                    search_args[key] = getattr(pref, key)
            if pref.allowed_room_types:
                search_args["room_type"] = (
                    pref.allowed_room_types[0].value
                    if len(pref.allowed_room_types) == 1
                    else [r.value for r in pref.allowed_room_types]
                )
            if pref.excluded_room_types:
                search_args["excluded_room_types"] = [r.value for r in pref.excluded_room_types]

            rooms, search_error, ctx = _execute_search_and_ground(search_args)

            if not search_error and pref.has_point and pref.max_distance_km is None:
                if pref.anchors:
                    adaptive_steps = CORRIDOR_ADAPTIVE_RADII_KM
                elif _is_broad_area_location(pref.location_text):
                    adaptive_steps = BROAD_AREA_ADAPTIVE_RADII_KM
                else:
                    adaptive_steps = DEFAULT_ADAPTIVE_RADII_KM
                for next_radius in adaptive_steps:
                    if len(ctx.valid_rooms) >= 3:
                        break
                    emit_trace(
                        trace,
                        "adaptive_radius_expansion",
                        node="retrieval_node",
                        from_radius=search_args.get("max_distance_km"),
                        to_radius=next_radius,
                        valid_rooms_before=len(ctx.valid_rooms),
                        reason=f"Số phòng hợp lệ ({len(ctx.valid_rooms)}) < 3, tự động mở rộng bán kính tìm kiếm lên {next_radius}km",
                    )
                    candidate_args = {**search_args, "max_distance_km": next_radius}
                    new_rooms, new_err, new_ctx = _execute_search_and_ground(candidate_args)
                    if not new_err:
                        search_args = candidate_args
                        rooms, search_error, ctx = new_rooms, new_err, new_ctx

        state_pref = pref.model_copy(deep=True)
        if status in ("admin_not_found", "location_not_found"):
            clean_pref = pref.model_copy(deep=True)
            clean_pref.clear_location()
            session.preferences = clean_pref
            if hasattr(session, "clear_latest_location_snapshot"):
                session.clear_latest_location_snapshot()
            if hasattr(session, "pending_ambiguous_location"):
                session.pending_ambiguous_location = None
            if hasattr(session, "pending_ambiguous_candidates"):
                session.pending_ambiguous_candidates = []
        elif status == "ambiguous":
            if hasattr(session, "pending_ambiguous_location"):
                session.pending_ambiguous_location = state_pref.location_text
            if hasattr(session, "pending_ambiguous_candidates"):
                session.pending_ambiguous_candidates = list(candidates)
            clean_pref = pref.model_copy(deep=True)
            clean_pref.clear_location()
            session.preferences = clean_pref
            if hasattr(session, "clear_latest_location_snapshot"):
                session.clear_latest_location_snapshot()
        else:
            session.preferences = pref
            if hasattr(session, "pending_ambiguous_location"):
                session.pending_ambiguous_location = None
            if hasattr(session, "pending_ambiguous_candidates"):
                session.pending_ambiguous_candidates = []

        if search_error:
            err_text = reply_when_no_rooms(
                {"search_error": search_error, "preferences": state_pref},
                session,
            )
            return {
                "retrieved_rooms": [],
                "paged_rooms": [],
                "current_page": 1,
                "preferences": state_pref,
                "computed_weights": weights,
                "search_error": search_error,
                "context_grounded": False,
                "searched": False,
                "admin_not_found": False,
                "location_not_found": False,
                "ambiguous_candidates": [],
                "dropped_summary": [],
                "last_search_args": search_args,
                "final_text": err_text,
            }

        dropped_summary: list[str] = []
        paged_rooms: list[RoomItem] = []
        if status == "ok" and ctx:
            dropped_summary = _summarize_dropped(rooms, ctx.dropped)
            paged_rooms = ctx.valid_rooms[:MAX_PAGED_ROOMS]
            rooms = paged_rooms[:DEFAULT_SEARCH_LIMIT]
            if (
                rooms
                and pref.has_point
                and callable(getattr(deps, "enrich_road_distance", None))
            ):
                enriched_rooms = tool_event(
                    trace,
                    "enrich_road_distance",
                    {"rooms_count": len(rooms)},
                    lambda: deps.enrich_road_distance(rooms, pref),
                    lambda items: {
                        "road_enriched": sum(
                            1 for r in items if getattr(r, "distance_source", None) == "road"
                        ),
                        "total": len(items),
                    },
                    node="retrieval_node",
                )
                rooms = list(enriched_rooms)
                paged_rooms = list(enriched_rooms) + paged_rooms[len(enriched_rooms):]
            session.zero_result_streak = 0 if rooms else session.zero_result_streak + 1
            extra = {
                "context_grounded": ctx.is_grounded,
                "market_context": ctx.market_context,
            }
        else:
            extra = {"context_grounded": True, "market_context": None}

        out: dict[str, Any] = {
            "retrieved_rooms": rooms,
            "paged_rooms": paged_rooms,
            "current_page": 1,
            "preferences": state_pref,
            "computed_weights": weights,
            "search_error": None,
            "searched": True,
            "admin_not_found": status == "admin_not_found",
            "location_not_found": status == "location_not_found",
            "ambiguous_candidates": candidates,
            "dropped_summary": dropped_summary,
            "last_search_args": search_args,
            **extra,
        }
        if status in ("admin_not_found", "location_not_found", "ambiguous"):
            out["final_text"] = reply_when_no_rooms(out, session)
        return out

    return retrieval_node
