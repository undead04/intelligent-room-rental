"""Bộ đánh giá toàn diện cho Location (hành chính, địa điểm/retry, corridor đa điểm, OSRM đường bộ 2 tầng, grounding, state pivot & NLU)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Optional

import httpx

from core.config import LLM_NLU_TEMPERATURE
from core.llm import get_llm
from domain.schemas import AnchorPoint, RoomItem, UserPreferenceState
from eval.datasets.location import (
    LOCATION_EVAL_VERSION,
    LOCATION_NLU_CASES,
    LOCATION_PIPELINE_CASES,
    STUB_CITIES,
    STUB_DISTRICTS,
    STUB_WARDS,
    location_dataset_digest,
)
from eval.metrics import rate, wrap_pacing_llm
from intelligence.nlu import analyze_turn
from safety.grounding import min_distance_to_pref_km, verify_answer_grounding
from tools.location_service import (
    admin_key,
    resolve_corridor_anchors,
    resolve_location,
    resolve_location_with_retry,
)
from tools.routing_service import (
    clear_route_cache,
    enrich_rooms_road_distance,
    fetch_osrm_table,
)
from utils.text import norm_key


def _make_admin_lookup():
    def _lookup(level: str, name: str, city_id: Optional[int] = None, district_id: Optional[int] = None):
        rows = {"city": STUB_CITIES, "district": STUB_DISTRICTS, "ward": STUB_WARDS}[level]
        target_n = norm_key(name)
        target_k = admin_key(name)
        out = [r for r in rows if target_n in norm_key(r["name"]) or (target_k and target_k in norm_key(r["name"]))]
        if city_id is not None and level == "district":
            out = [r for r in out if r["city_id"] == city_id]
        if district_id is not None and level == "ward":
            out = [r for r in out if r["district_id"] == district_id]
        return out

    return _lookup


def _make_room(
    rid: str,
    rank: int,
    lat: Optional[float],
    lng: Optional[float],
    *,
    distance: str = "1.0 km",
    nearest_anchor: Optional[str] = None,
    distance_source: Optional[str] = "straight",
) -> RoomItem:
    return RoomItem(
        id=rid,
        rank=rank,
        title=f"Phòng trọ {rid} có máy lạnh",
        price="3.0 triệu/tháng",
        priceNum=3_000_000.0,
        area_m2=25.0,
        address="Linh Trung, Thủ Đức",
        distance=distance,
        nearest_anchor=nearest_anchor,
        distance_source=distance_source,
        lat=lat,
        lng=lng,
    )


def _run_pipeline_case(case: dict[str, Any]) -> tuple[bool, str]:
    kind = case["kind"]
    admin_lookup = _make_admin_lookup()

    if kind == "admin_lookup":
        res = resolve_location(
            case["query"],
            case["location_kind"],
            admin_lookup,
            lambda q, hint=None: None,
            case.get("region_hint"),
        )
        ok = res.kind == case["expect_kind"] and all(
            res.ids.get(k) == v for k, v in (case.get("expect_ids") or {}).items()
        )
        return ok, f"kind={res.kind}, ids={res.ids}"

    if kind == "place_retry":
        geo_map = case.get("geo_map") or {}
        res, attempts = resolve_location_with_retry(
            case["query"],
            "place",
            admin_lookup,
            lambda q, hint=None: geo_map.get(q),
            canonical_query=case.get("canonical_query"),
        )
        ok = res.kind == case["expect_kind"]
        if ok and "expect_attempts" in case:
            ok = len(attempts) == case["expect_attempts"]
        if ok and "expect_min_attempts" in case:
            ok = len(attempts) >= case["expect_min_attempts"]
        if ok and "expect_coords" in case:
            lat, lng = case["expect_coords"]
            ok = res.lat == lat and res.lng == lng
        if ok and "expect_candidate_count" in case:
            ok = len(res.candidates) == case["expect_candidate_count"]
        return ok, f"kind={res.kind}, attempts={len(attempts)}, coords=({res.lat},{res.lng})"

    if kind == "corridor":
        geo_map = case.get("geo_map") or {}
        anchors = resolve_corridor_anchors(case["stops"], lambda q, hint=None: geo_map.get(q))
        ok = len(anchors) == case["expect_count"]
        return ok, f"resolved={len(anchors)}, names={[a['name'] for a in anchors]}"

    if kind == "road_osrm_order":
        seen_path = ""

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal seen_path
            seen_path = request.url.path
            return httpx.Response(
                200,
                json={"code": "Ok", "distances": [[2100.0, 650.0]], "durations": [[360.0, 110.0]]},
            )

        client = httpx.Client(transport=httpx.MockTransport(handler))
        res = fetch_osrm_table(
            (10.87, 106.803),
            [(10.875, 106.81), (10.868, 106.798)],
            base_url="https://osrm.eval.test",
            client=client,
        )
        expected_coords = "106.803000,10.870000;106.810000,10.875000;106.798000,10.868000"
        ok = expected_coords in seen_path and res == [(2100.0, 360.0), (650.0, 110.0)]
        return ok, f"path={seen_path}, res={res}"

    if kind == "road_single":
        clear_route_cache()
        pref = UserPreferenceState(location_text="UIT", location_kind="place", lat=10.87, lng=106.803)
        rooms = [
            _make_room("r1", 1, 10.875, 106.81, distance="0.9 km"),
            _make_room("r2", 2, 10.868, 106.798, distance="0.6 km"),
        ]
        out = enrich_rooms_road_distance(
            rooms,
            pref,
            fetcher=lambda orig, dests: [(2100.0, 360.0), (650.0, 110.0)],
            enabled=True,
        )
        ok = (
            out[0].distance == "2.1 km (~6 phút)"
            and out[0].distance_source == "road"
            and out[1].distance == "650m (~2 phút)"
            and out[1].travel_time_min == 2
        )
        return ok, f"d0={out[0].distance}, d1={out[1].distance}"

    if kind == "road_multi_anchor":
        clear_route_cache()
        anchors = [
            AnchorPoint(name="Ga Thảo Điền", lat=10.8025, lng=106.7335),
            AnchorPoint(name="Ga Thủ Đức", lat=10.8467, lng=106.7717),
        ]
        pref = UserPreferenceState(location_text="Metro số 1", location_kind="place", anchors=anchors)
        rooms = [
            _make_room("r1", 1, 10.848, 106.773, nearest_anchor="ga thu duc"),
            _make_room("r2", 2, 10.849, 106.774, nearest_anchor="Ga Thủ Đức"),
            _make_room("r3", 3, 10.804, 106.735, nearest_anchor="Ga Thảo Điền"),
        ]
        groups: dict[tuple[float, float], int] = {}

        def fetcher(orig, dests):
            groups[orig] = len(dests)
            return [(800.0, 180.0) for _ in dests]

        out = enrich_rooms_road_distance(rooms, pref, fetcher=fetcher, enabled=True)
        ok = (
            groups.get((10.8467, 106.7717)) == 2
            and groups.get((10.8025, 106.7335)) == 1
            and all(r.distance_source == "road" for r in out)
        )
        return ok, f"groups={groups}"

    if kind == "road_fallback_sanity":
        clear_route_cache()
        pref = UserPreferenceState(location_text="UIT", location_kind="place", lat=10.87, lng=106.803)
        rooms = [
            _make_room("ok", 1, 10.875, 106.81, distance="0.9 km", distance_source=None),
            _make_room("none", 2, 10.872, 106.805, distance="0.4 km", distance_source=None),
            _make_room("absurd", 3, 10.871, 106.804, distance="0.2 km", distance_source=None),
        ]
        out = enrich_rooms_road_distance(
            rooms,
            pref,
            fetcher=lambda orig, dests: [(1500.0, 240.0), None, (999_000.0, 36000.0)],
            enabled=True,
        )
        ok = (
            out[0].distance_source == "road"
            and out[1].distance_source == "straight"
            and out[2].distance_source == "straight"
        )
        return ok, f"sources={[r.distance_source for r in out]}"

    if kind == "road_cache":
        clear_route_cache()
        pref = UserPreferenceState(location_text="UIT", location_kind="place", lat=10.87, lng=106.803)
        room = _make_room("r1", 1, 10.875, 106.81, distance="0.9 km")
        calls = 0

        def fetcher(orig, dests):
            nonlocal calls
            calls += 1
            return [(1800.0, 300.0) for _ in dests]

        enrich_rooms_road_distance([room], pref, fetcher=fetcher, enabled=True)
        enrich_rooms_road_distance([room], pref, fetcher=fetcher, enabled=True)
        ok = calls == 1
        return ok, f"calls={calls}"

    if kind == "grounding_ok":
        pref = UserPreferenceState(location_text="UIT", location_kind="place", lat=10.87, lng=106.803)
        room = _make_room("nhatot_1", 1, 10.875, 106.81, distance="2.1 km (~6 phút)", distance_source="road")
        g = verify_answer_grounding("Phòng Top 1 (`nhatot_1`) giá 3 triệu/tháng, cách trường 2.1 km.", [room], pref)
        return g.is_grounded is True, f"grounded={g.is_grounded}, issues={len(g.issues)}"

    if kind == "grounding_bad":
        pref = UserPreferenceState(location_text="UIT", location_kind="place", lat=10.87, lng=106.803)
        room = _make_room("nhatot_1", 1, 10.875, 106.81, distance="2.1 km (~6 phút)", distance_source="road")
        g = verify_answer_grounding("Phòng Top 1 (`nhatot_1`) giá 3 triệu/tháng, cách trường chỉ 500m.", [room], pref)
        return g.is_grounded is False, f"grounded={g.is_grounded}, issues={len(g.issues)}"

    if kind == "grounding_anchor":
        pref = UserPreferenceState(
            location_text="Metro số 1",
            location_kind="place",
            anchors=[AnchorPoint(name="Ga Thủ Đức", lat=10.8467, lng=106.7717)],
        )
        room = _make_room(
            "nhatot_2",
            1,
            10.848,
            106.773,
            distance="650m (~2 phút)",
            nearest_anchor="Ga Thủ Đức",
            distance_source="road",
        )
        g = verify_answer_grounding(
            "Phòng Top 1 (`nhatot_2`) giá 3 triệu/tháng, cách Ga Thủ Đức khoảng 650m.",
            [room],
            pref,
        )
        return g.is_grounded is True, f"grounded={g.is_grounded}, issues={len(g.issues)}"

    if kind == "state_pivot_metro_to_admin":
        pref = UserPreferenceState(
            location_text="Metro số 1",
            location_kind="place",
            anchors=[AnchorPoint(name="Ga Thủ Đức", lat=10.8467, lng=106.7717)],
        )
        pref.set_location("Quận 7", kind="admin", district_id=778)
        ok = pref.anchors == [] and pref.lat is None and pref.lng is None and pref.district_id == 778
        return ok, f"anchors={len(pref.anchors)}, district_id={pref.district_id}, lat={pref.lat}"

    if kind == "state_pivot_place_to_place":
        pref = UserPreferenceState(location_text="UIT", location_kind="place", lat=10.87, lng=106.803, district_id=784)
        pref.set_location("Bình Thạnh", kind="place", lat=10.81, lng=106.71)
        ok = pref.district_id is None and pref.lat == 10.81 and pref.lng == 106.71
        return ok, f"district_id={pref.district_id}, coords=({pref.lat},{pref.lng})"

    if kind == "state_min_dist_anchor":
        pref = UserPreferenceState(
            location_text="Metro",
            location_kind="place",
            anchors=[
                AnchorPoint(name="Ga Thảo Điền", lat=10.8025, lng=106.7335),
                AnchorPoint(name="Ga Thủ Đức", lat=10.8467, lng=106.7717),
            ],
        )
        d = min_distance_to_pref_km(pref, 10.848, 106.773)
        ok = d is not None and d < 0.5
        return ok, f"min_dist_km={d}"

    if kind == "state_min_dist_single":
        pref_point = UserPreferenceState(location_text="UIT", location_kind="place", lat=10.87, lng=106.803)
        pref_empty = UserPreferenceState(location_text="Thủ Đức", location_kind="admin", district_id=784)
        d_pt = min_distance_to_pref_km(pref_point, 10.875, 106.81)
        d_none = min_distance_to_pref_km(pref_empty, 10.875, 106.81)
        ok = d_pt is not None and 0.5 < d_pt < 2.0 and d_none is None
        return ok, f"d_pt={d_pt}, d_none={d_none}"

    return False, f"Loại case không hỗ trợ: {kind}"


def _run_nlu_case(model: Any, case: dict[str, Any]) -> tuple[bool, str]:
    ctx = case.get("ctx") or {}
    pref = UserPreferenceState(
        location_text=ctx.get("location_text"),
        max_price=ctx.get("max_price"),
    )
    analysis = analyze_turn(
        model,
        case["text"],
        pref,
        pending_location=ctx.get("pending_location", ""),
    )
    if analysis is None:
        return False, "analyze_turn trả None"

    exp = case["expect"]
    errs: list[str] = []
    if "intent" in exp and analysis.intent != exp["intent"]:
        errs.append(f"intent={analysis.intent} (kỳ vọng {exp['intent']})")
    if "location_kind" in exp and analysis.patch.location_kind != exp["location_kind"]:
        errs.append(f"location_kind={analysis.patch.location_kind} (kỳ vọng {exp['location_kind']})")
    if "location_contains" in exp:
        got_loc = norm_key(analysis.patch.location_text or "")
        if exp["location_contains"] not in got_loc:
            errs.append(f"location_text={analysis.patch.location_text!r} thiếu {exp['location_contains']!r}")
    if "is_corridor" in exp and bool(analysis.patch.location_is_corridor) != bool(exp["is_corridor"]):
        errs.append(f"location_is_corridor={analysis.patch.location_is_corridor}")
    if "has_stops" in exp:
        got_has = len(analysis.patch.corridor_stops or []) > 0
        if got_has != bool(exp["has_stops"]):
            errs.append(f"corridor_stops={len(analysis.patch.corridor_stops or [])}")
    if "is_vague" in exp and bool(analysis.patch.location_is_vague) != bool(exp["is_vague"]):
        errs.append(f"location_is_vague={analysis.patch.location_is_vague}")
    if "region_contains" in exp:
        got_reg = norm_key(analysis.patch.location_region or "")
        if exp["region_contains"] not in got_reg:
            errs.append(f"location_region={analysis.patch.location_region!r}")
    if "selected_candidate_index" in exp and analysis.selected_candidate_index != exp["selected_candidate_index"]:
        errs.append(f"selected_candidate_index={analysis.selected_candidate_index}")

    if errs:
        return False, "; ".join(errs)
    return True, f"intent={analysis.intent}, loc={analysis.patch.location_text}"


def run(
    *,
    use_real_llm: bool = False,
    case_ids: Optional[set[str]] = None,
    pacing: float = 0.0,
) -> dict[str, Any]:
    """Chạy bộ đánh giá Location (tất định + tùy chọn NLU bằng LLM thật)."""
    picked_pipe = [c for c in LOCATION_PIPELINE_CASES if not case_ids or c["case_id"] in case_ids]
    case_results: list[dict[str, Any]] = []
    by_cat_counts: dict[str, list[bool]] = defaultdict(list)

    pipe_pass = 0
    for case in picked_pipe:
        passed, detail = _run_pipeline_case(case)
        if passed:
            pipe_pass += 1
        by_cat_counts[case["category"]].append(passed)
        case_results.append({
            "case_id": case["case_id"],
            "category": case["category"],
            "layer": "pipeline",
            "passed": passed,
            "detail": detail,
        })

    clear_route_cache()

    nlu_pass = 0
    nlu_total = 0
    mode = "pipeline_only"
    if use_real_llm:
        model = get_llm(temperature=LLM_NLU_TEMPERATURE)
        if model is not None:
            mode = "pipeline+llm"
            wrapped = wrap_pacing_llm(model, pacing)
            picked_nlu = [c for c in LOCATION_NLU_CASES if not case_ids or c["case_id"] in case_ids]
            nlu_total = len(picked_nlu)
            for case in picked_nlu:
                passed, detail = _run_nlu_case(wrapped, case)
                if passed:
                    nlu_pass += 1
                by_cat_counts[case["category"]].append(passed)
                case_results.append({
                    "case_id": case["case_id"],
                    "category": case["category"],
                    "layer": "nlu_llm",
                    "passed": passed,
                    "detail": detail,
                })

    total_cases = len(case_results)
    total_pass = sum(1 for c in case_results if c["passed"])
    summary: dict[str, Any] = {
        "overall_pass_rate": rate(total_pass, total_cases),
        "pipeline_pass_rate": rate(pipe_pass, len(picked_pipe)),
    }
    if mode == "pipeline+llm":
        summary["nlu_pass_rate"] = rate(nlu_pass, nlu_total)

    by_category = {
        cat: rate(sum(1 for v in vals if v), len(vals))
        for cat, vals in sorted(by_cat_counts.items())
    }

    return {
        "dataset_version": LOCATION_EVAL_VERSION,
        "dataset_digest": location_dataset_digest(),
        "mode": mode,
        "n_cases": total_cases,
        "summary": summary,
        "by_category": by_category,
        "cases": case_results,
    }
