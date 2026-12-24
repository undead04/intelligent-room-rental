"""Kiểm thử độc lập (4 nhóm: Happy path, Boundary/Edge, State/Cache, Integration) cho routing_service."""

from __future__ import annotations

import json
import pytest
import httpx

from core.config import DEFAULT_SEARCH_LIMIT
from core.session_store import SessionStore
from domain.schemas import AnchorPoint, RoomItem, UserPreferenceState
from graph.deps import Deps
from graph.nodes.retrieval import make_retrieval_node
from safety.grounding import verify_answer_grounding
from tools.routing_service import (
    clear_route_cache,
    enrich_rooms_road_distance,
    fetch_osrm_table,
    format_road_distance,
)


@pytest.fixture(autouse=True)
def _reset_cache():
    clear_route_cache()
    yield
    clear_route_cache()


def _room(
    rid: str,
    rank: int,
    lat: float | None,
    lng: float | None,
    *,
    distance: str = "1.0 km",
    nearest_anchor: str | None = None,
    distance_source: str | None = "straight",
) -> RoomItem:
    return RoomItem(
        id=rid,
        rank=rank,
        title=f"Phòng {rid} có máy lạnh",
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


def test_fetch_osrm_table_uses_lng_lat_order_and_parses_results():
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        assert "/table/v1/driving/" in request.url.path
        assert request.url.params["sources"] == "0"
        assert request.url.params["destinations"] == "1;2"
        assert request.url.params["annotations"] == "distance,duration"
        coords_part = request.url.path.split("/table/v1/driving/", 1)[1]
        assert coords_part == "106.803000,10.870000;106.810000,10.875000;106.798000,10.868000"
        return httpx.Response(
            200,
            json={
                "code": "Ok",
                "distances": [[2100.0, 650.0]],
                "durations": [[360.0, 110.0]],
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    res = fetch_osrm_table(
        (10.8700, 106.8030),
        [(10.8750, 106.8100), (10.8680, 106.7980)],
        base_url="https://osrm.example.test",
        timeout=2.0,
        client=client,
    )
    assert len(captured) == 1
    assert res == [(2100.0, 360.0), (650.0, 110.0)]


def test_enrich_single_landmark_batches_and_grounding_ok():
    pref = UserPreferenceState(location_text="UIT", location_kind="place", lat=10.8700, lng=106.8030)
    rooms = [
        _room("nhatot_1", 1, 10.8750, 106.8100, distance="0.9 km"),
        _room("nhatot_2", 2, 10.8680, 106.7980, distance="0.6 km"),
        _room("nhatot_3", 3, 10.8720, 106.8060, distance="0.4 km"),
    ]
    calls = 0

    def fake_fetcher(origin, dests):
        nonlocal calls
        calls += 1
        assert origin == (10.8700, 106.8030)
        assert len(dests) == 3
        return [(2100.0, 360.0), (650.0, 110.0), (1000.0, 180.0)]

    out = enrich_rooms_road_distance(rooms, pref, fetcher=fake_fetcher, enabled=True)
    assert calls == 1
    assert out[0].distance == "2.1 km (~6 phút)"
    assert out[0].road_distance_km == 2.1
    assert out[0].travel_time_min == 6
    assert out[0].distance_source == "road"
    assert out[1].distance == "650m (~2 phút)"
    assert out[1].road_distance_km == 0.65
    assert out[1].travel_time_min == 2
    assert out[2].distance == "1.0 km (~3 phút)"

    grounding = verify_answer_grounding(
        "Phòng Top 1 (`nhatot_1`) giá 3 triệu/tháng, cách trường khoảng 2.1 km.",
        out,
        pref,
    )
    assert grounding.is_grounded is True


def test_enrich_multi_anchor_groups_by_nearest_anchor():
    anchors = [
        AnchorPoint(name="Ga Thảo Điền", lat=10.8025, lng=106.7335),
        AnchorPoint(name="Ga Thủ Đức", lat=10.8467, lng=106.7717),
        AnchorPoint(name="Ga Đại học Quốc Gia", lat=10.8663, lng=106.8012),
    ]
    pref = UserPreferenceState(location_text="Các ga Metro số 1", location_kind="place", anchors=anchors)
    rooms = [
        _room("r1", 1, 10.8480, 106.7730, nearest_anchor="ga thu duc"),
        _room("r2", 2, 10.8490, 106.7740, nearest_anchor="Ga Thủ Đức"),
        _room("r3", 3, 10.8040, 106.7350, nearest_anchor="Ga Thảo Điền"),
    ]
    seen_groups: dict[tuple[float, float], int] = {}

    def fake_fetcher(origin, dests):
        seen_groups[origin] = len(dests)
        return [(800.0, 180.0) for _ in dests]

    out = enrich_rooms_road_distance(rooms, pref, fetcher=fake_fetcher, enabled=True)
    assert seen_groups[(10.8467, 106.7717)] == 2
    assert seen_groups[(10.8025, 106.7335)] == 1
    assert all(r.distance_source == "road" for r in out)


def test_osrm_failure_partial_none_and_sanity_guard():
    # 1. Timeout / HTTP 500 -> không raise, trả list toàn None
    def fail_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    fail_client = httpx.Client(transport=httpx.MockTransport(fail_handler))
    assert fetch_osrm_table((10.87, 106.80), [(10.88, 106.81)], client=fail_client) == [None]

    def err_500_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"code": "Error"})

    err_client = httpx.Client(transport=httpx.MockTransport(err_500_handler))
    assert fetch_osrm_table((10.87, 106.80), [(10.88, 106.81)], client=err_client) == [None]

    def bad_code_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"code": "NoRoute"})

    bad_client = httpx.Client(transport=httpx.MockTransport(bad_code_handler))
    assert fetch_osrm_table((10.87, 106.80), [(10.88, 106.81)], client=bad_client) == [None]

    # 2. Partial None + sanity guard (0m và 999km vô lý) + thiếu lat/lng
    pref = UserPreferenceState(location_text="UIT", location_kind="place", lat=10.8700, lng=106.8030)
    rooms = [
        _room("ok", 1, 10.8750, 106.8100, distance="0.9 km", distance_source=None),
        _room("none_route", 2, 10.8720, 106.8050, distance="0.4 km", distance_source=None),
        _room("absurd", 3, 10.8710, 106.8040, distance="0.2 km", distance_source=None),
        _room("no_coords", 4, None, None, distance="1.2 km", distance_source=None),
    ]

    def mixed_fetcher(origin, dests):
        return [(1500.0, 240.0), None, (999_000.0, 36000.0)]

    out = enrich_rooms_road_distance(rooms, pref, fetcher=mixed_fetcher, enabled=True)
    assert out[0].distance_source == "road"
    assert out[0].distance == "1.5 km (~4 phút)"
    assert out[1].distance_source == "straight"
    assert out[1].distance == "0.4 km"
    assert out[2].distance_source == "straight"
    assert out[2].distance == "0.2 km"
    assert out[3].distance_source == "straight"
    assert out[3].distance == "1.2 km"


def test_disabled_or_no_point_makes_zero_calls():
    called = False

    def boom_fetcher(origin, dests):
        nonlocal called
        called = True
        return []

    room = _room("r1", 1, 10.87, 106.80)
    pref_point = UserPreferenceState(location_text="UIT", location_kind="place", lat=10.87, lng=106.80)
    pref_admin = UserPreferenceState(location_text="Thủ Đức", location_kind="admin", district_id=1)

    assert enrich_rooms_road_distance([room], pref_point, fetcher=boom_fetcher, enabled=False) == [room]
    assert enrich_rooms_road_distance([room], pref_admin, fetcher=boom_fetcher, enabled=True) == [room]
    assert enrich_rooms_road_distance([], pref_point, fetcher=boom_fetcher, enabled=True) == []
    assert called is False


def test_ttl_cache_and_skip_already_enriched_rooms():
    pref = UserPreferenceState(location_text="UIT", location_kind="place", lat=10.8700, lng=106.8030)
    r1 = _room("r1", 1, 10.8750, 106.8100, distance="0.9 km")
    calls = 0

    def fake_fetcher(origin, dests):
        nonlocal calls
        calls += 1
        return [(1800.0, 300.0) for _ in dests]

    first = enrich_rooms_road_distance([r1], pref, fetcher=fake_fetcher, enabled=True)
    assert calls == 1
    assert first[0].distance_source == "road"

    # Gọi lại với bản gốc straight -> trúng cache, không gọi HTTP lần 2
    second = enrich_rooms_road_distance([r1], pref, fetcher=fake_fetcher, enabled=True)
    assert calls == 1
    assert second[0].distance == "1.8 km (~5 phút)"

    # Gọi với bản đã road -> bỏ qua hoàn toàn
    clear_route_cache()
    third = enrich_rooms_road_distance(first, pref, fetcher=fake_fetcher, enabled=True)
    assert calls == 1
    assert third[0].distance == "1.8 km (~5 phút)"


def test_retrieval_node_enriches_only_top_page_limit():
    raw_items = [
        {
            "listing": {
                "id": f"nhatot_{i}",
                "title": f"Phòng trọ sạch sẽ số {i}",
                "price_vnd": 3_000_000,
                "area_m2": 22.0,
                "address_raw": "Linh Trung, Thủ Đức",
                "lat": 10.870 + i * 0.001,
                "lng": 106.803 + i * 0.001,
                "concept_scores": {"aircon": 1.0},
            },
            "match_score": 0.9 - i * 0.01,
            "distance_km": 0.5 + i * 0.1,
        }
        for i in range(1, 9)
    ]
    enriched_counts: list[int] = []

    def fake_enrich(rooms, pref):
        enriched_counts.append(len(rooms))
        return [
            r.model_copy(
                update={
                    "distance": "1.6 km (~4 phút)",
                    "road_distance_km": 1.6,
                    "travel_time_min": 4,
                    "distance_source": "road",
                }
            )
            for r in rooms
        ]

    deps = Deps(
        sessions=SessionStore(),
        get_llm=lambda **kw: None,
        base_prompt="",
        decision_system_prompt="",
        search_rooms=lambda args: {"ok": True, "data": raw_items},
        geocode=lambda q, hint=None: None,
        admin_lookup=lambda q, kind=None: None,
        consult_skill=lambda slug, q: {},
        skills=lambda: {},
        market_fetcher=None,
        enrich_road_distance=fake_enrich,
    )
    node = make_retrieval_node(deps)
    pref = UserPreferenceState(location_text="UIT", location_kind="place", lat=10.870, lng=106.803)
    out = node({"session_id": "s-road", "user_message": "Tìm phòng gần UIT", "preferences": pref})

    assert enriched_counts == [DEFAULT_SEARCH_LIMIT]
    assert len(out["retrieved_rooms"]) == DEFAULT_SEARCH_LIMIT
    assert all(r.distance_source == "road" for r in out["retrieved_rooms"])
    assert len(out["paged_rooms"]) == 8
    assert all(r.distance_source == "road" for r in out["paged_rooms"][:DEFAULT_SEARCH_LIMIT])
    assert all(r.distance_source == "straight" for r in out["paged_rooms"][DEFAULT_SEARCH_LIMIT:])


def test_format_road_distance_edge_values():
    assert format_road_distance(12.0, 5.0) == ("50m (~1 phút)", 0.01, 1)
    assert format_road_distance(999.0, 90.0) == ("1000m (~2 phút)", 1.0, 2)
    assert format_road_distance(1000.0, 120.0) == ("1.0 km (~2 phút)", 1.0, 2)
