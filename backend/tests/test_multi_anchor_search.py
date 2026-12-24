"""Black-box tests cho Multi-Anchor Corridor Search (Schema, Service, Reranker).

Bao phủ 4 nhóm:
1. Happy Path: rerank và vector_search với `anchors` chọn đúng `nearest_anchor` và chấm điểm theo d_min.
2. Boundary & Edge Cases: loại phòng ngoài bán kính của TẤT CẢ anchors; giới hạn max_length=20 trên VectorSearchBody.
3. State Mutation: không mutate input anchors; tự kích hoạt trọng số location khi lat/lng đều None nhưng có anchors.
4. Compatibility: Single-point (lat, lng, anchors=None) giữ nguyên hành vi cũ.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest
from pydantic import ValidationError

from app.schemas.listing import AnchorPoint, VectorSearchBody
from app.services.listing_service import ListingService
from app.services.reranker import explain_match, rerank


def _make_listing(lid: str, lat: float, lng: float, price: float = 3_500_000.0) -> SimpleNamespace:
    return SimpleNamespace(
        id=lid,
        title=f"Phòng {lid}",
        source="nhatot",
        url=f"https://example.com/{lid}",
        price_vnd=price,
        area_m2=25.0,
        bedrooms=1,
        bathrooms=1,
        address_raw="TP.HCM",
        lat=lat,
        lng=lng,
        main_image="https://example.com/img.jpg",
        images=["https://example.com/img.jpg"],
        price_string="3.5 triệu/tháng",
        price_score=0.8,
        safety_score=0.8,
        amenity_overall=0.8,
        concept_scores={"aircon": 0.9},
        is_active=True,
        status="active",
        last_checked_at=None,
        city=None,
        district=None,
        ward=None,
        room_type=None,
        posted_date=None,
        description="Mô tả",
        deposit=None,
        poster=None,
    )


def _mock_embedding_model() -> MagicMock:
    model = MagicMock()
    model.model_name = "test-model"
    model.encode_query.return_value = np.zeros(768, dtype=np.float32)
    return model


def test_multi_anchor_rerank_selects_nearest_anchor_and_ranks_by_d_min() -> None:
    anchors = [
        {"name": "Ga Bến Thành", "lat": 10.7712, "lng": 106.6980},
        {"name": "Ga Thủ Đức", "lat": 10.8460, "lng": 106.7716},
    ]
    near_thu_duc = {"listing": _make_listing("r_td", 10.8475, 106.7720), "similarity_score": 0.8}
    near_ben_thanh = {"listing": _make_listing("r_bt", 10.7725, 106.6990), "similarity_score": 0.8}
    far_from_both = {"listing": _make_listing("r_far", 10.8100, 106.7350), "similarity_score": 0.8}

    ranked = rerank(
        [far_from_both, near_thu_duc, near_ben_thanh],
        {"anchors": anchors, "max_distance_km": 2.0},
        limit=3,
    )
    assert len(ranked) == 3
    by_id = {item[1]["listing"].id: item[0] for item in ranked}

    assert by_id["r_td"]["nearest_anchor"] == "Ga Thủ Đức"
    assert by_id["r_td"]["distance_km"] < 0.3
    assert by_id["r_bt"]["nearest_anchor"] == "Ga Bến Thành"
    assert by_id["r_bt"]["distance_km"] < 0.3
    assert by_id["r_far"]["parts"]["location"] == 0.0
    assert by_id["r_td"]["score"] > by_id["r_far"]["score"]
    assert by_id["r_bt"]["score"] > by_id["r_far"]["score"]
    assert explain_match(by_id["r_td"])["nearest_anchor"] == "Ga Thủ Đức"


def test_vector_search_service_filters_by_min_distance_to_any_anchor_and_validates_limit() -> None:
    anchors = [
        {"name": "Ga Bến Thành", "lat": 10.7712, "lng": 106.6980},
        {"name": "Ga Thủ Đức", "lat": 10.8460, "lng": 106.7716},
    ]
    repo = MagicMock()
    repo.vector_search.return_value = [
        {"listing": _make_listing("near_a2", 10.8480, 106.7725), "similarity_score": 0.85},
        {"listing": _make_listing("far_all", 10.9000, 106.6500), "similarity_score": 0.99},
    ]
    svc = ListingService(db=MagicMock(), repository=repo)
    results = svc.vector_search(
        query="phòng trọ gần metro",
        model_embedding=_mock_embedding_model(),
        anchors=anchors,
        max_distance_km=2.0,
        limit=5,
    )
    assert len(results) == 1
    assert results[0].listing.id == "near_a2"
    assert results[0].nearest_anchor == "Ga Thủ Đức"
    assert results[0].distance_km is not None and results[0].distance_km < 0.5
    assert repo.vector_search.call_args.kwargs["anchors"] == anchors

    too_many = [AnchorPoint(name=f"Ga {i}", lat=10.7 + i * 0.001, lng=106.7) for i in range(21)]
    with pytest.raises(ValidationError):
        VectorSearchBody(query="metro", anchors=too_many)


def test_anchors_enable_location_weight_without_mutating_input_and_single_point_stays_compatible() -> None:
    anchors = [
        {"name": "Ga Thảo Điền", "lat": 10.8007, "lng": 106.7332},
        {"name": "Ga An Phú", "lat": 10.8021, "lng": 106.7420},
    ]
    snapshot = [dict(a) for a in anchors]
    ranked_multi = rerank(
        [{"listing": _make_listing("m1", 10.8012, 106.7338), "similarity_score": 0.7}],
        {"lat": None, "lng": None, "anchors": anchors, "max_distance_km": 2.0},
        limit=1,
    )
    assert "location" in ranked_multi[0][0]["weights"]
    assert ranked_multi[0][0]["nearest_anchor"] == "Ga Thảo Điền"
    assert anchors == snapshot
    exp = explain_match(ranked_multi[0][0])
    assert exp["nearest_anchor"] == "Ga Thảo Điền"

    ranked_single = rerank(
        [{"listing": _make_listing("s1", 10.8012, 106.7338), "similarity_score": 0.7}],
        {"lat": 10.8007, "lng": 106.7332, "max_distance_km": 3.0},
        limit=1,
    )
    assert "location" in ranked_single[0][0]["weights"]
    assert "nearest_anchor" not in ranked_single[0][0]
    assert "nearest_anchor" not in explain_match(ranked_single[0][0])
