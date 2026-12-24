"""Black-box tests cho module Geocoding (Backend /geocode & GeocodeCache với Geoapify).

Bao phủ 4 nhóm theo chuẩn rigorous-testing:
1. Happy Path: 6 vùng hỗ trợ, Geoapify Geocoding API (rect filter / countrycode:vn), FastAPI endpoint.
2. Boundary & Edge Cases: thiếu API key, Region Bounding-Box rejection, gom cụm 500m / 3.5km, lọc kết quả rác.
3. State Mutation & Cache Isolation: Tách key (query_norm, hint_norm), không nhiễm bẩn copy, không cache lỗi.
4. Persistence & TTL: SQLite bền vững qua restart (`GeocodeCache` instance mới) và hết hạn TTL.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.schemas.geocode import GeocodeCandidate, GeocodeResponse
from app.services import geocoder
from app.services.geocoder import (
    GeocodeCache,
    REGION_BBOXES,
    infer_target_region,
    is_in_region_bbox,
    resolve_location,
)


@pytest.fixture
def isolated_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> GeocodeCache:
    """Tạo SQLite cache cô lập trong tmp_path để test không đụng DB thật."""
    db_file = tmp_path / "test_geocode_cache.sqlite"
    cache = GeocodeCache(db_path=db_file, ttl_seconds=3600)
    monkeypatch.setattr(geocoder, "GEOCODE_CACHE_DB_PATH", db_file)
    monkeypatch.setattr(geocoder, "_default_cache", cache)
    monkeypatch.setattr(settings, "GOOGLE_PLACES_API_KEY", None)
    monkeypatch.setattr(settings, "GEOAPIFY_API_KEY", "test-geoapify-key")
    return cache


def _mock_http_response(status_code: int, payload: object) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload
    return resp


def _geoapify_payload(*items: dict[str, object]) -> dict[str, object]:
    return {"results": list(items)}


@pytest.mark.parametrize(
    ("hint", "expected_region"),
    [
        ("TP.HCM", "TP.HCM"),
        ("Quận 10, Sài Gòn", "TP.HCM"),
        ("Hà Nội", "Hà Nội"),
        ("Cầu Giấy", "Hà Nội"),
        ("Đà Nẵng", "Đà Nẵng"),
        ("Hải Châu", "Đà Nẵng"),
        ("Bình Dương", "Bình Dương"),
        ("Dĩ An", "Bình Dương"),
        ("Đồng Nai", "Đồng Nai"),
        ("Biên Hòa", "Đồng Nai"),
        ("Cần Thơ", "Cần Thơ"),
        ("Ninh Kiều", "Cần Thơ"),
        ("Quảng Ngãi", None),
    ],
)
def test_infer_target_region_six_supported_regions(hint: str, expected_region: str | None) -> None:
    assert infer_target_region(hint) == expected_region


def test_six_regions_bbox_sanity_and_lang_dh_overlap() -> None:
    assert set(REGION_BBOXES.keys()) == {"TP.HCM", "Hà Nội", "Đà Nẵng", "Bình Dương", "Đồng Nai", "Cần Thơ"}
    assert is_in_region_bbox(10.7726, 106.6578, "TP.HCM")
    assert is_in_region_bbox(21.0050, 105.8430, "Hà Nội")
    assert is_in_region_bbox(16.0748, 108.1510, "Đà Nẵng")
    assert is_in_region_bbox(10.9804, 106.6742, "Bình Dương")
    assert is_in_region_bbox(10.9574, 106.8427, "Đồng Nai")
    assert is_in_region_bbox(10.0299, 105.7706, "Cần Thơ")
    assert is_in_region_bbox(10.87, 106.80, "TP.HCM")
    assert is_in_region_bbox(10.87, 106.80, "Bình Dương")


def test_resolve_location_geoapify_with_region_rect_and_country_filter(
    isolated_cache: GeocodeCache,
) -> None:
    def _geoapify_get(url: str, **kwargs):
        assert "api.geoapify.com/v1/geocode/search" in url
        params = kwargs["params"]
        assert params["apiKey"] == "test-geoapify-key"
        assert params["format"] == "json"
        assert params["lang"] == "vi"

        if "Đà Nẵng" in params["text"]:
            min_lon, min_lat, max_lon, max_lat = REGION_BBOXES["Đà Nẵng"]
            assert params["filter"] == f"rect:{min_lon},{min_lat},{max_lon},{max_lat}"
            return _mock_http_response(
                200,
                _geoapify_payload(
                    {
                        "lat": 16.0748,
                        "lon": 108.1510,
                        "name": "ĐH Bách Khoa Đà Nẵng",
                        "formatted": "ĐH Bách Khoa, Liên Chiểu, Đà Nẵng, Việt Nam",
                    }
                ),
            )

        assert params["filter"] == "countrycode:vn"
        return _mock_http_response(
            200,
            _geoapify_payload(
                {
                    "lat": 10.9542,
                    "lon": 106.9019,
                    "name": "KCN Amata",
                    "formatted": "KCN Amata, Phường Long Bình, Tỉnh Đồng Nai",
                }
            ),
        )

    with patch("app.services.geocoder._session.get", side_effect=_geoapify_get):
        res_dn = resolve_location("ĐH Bách Khoa", "Đà Nẵng", cache=isolated_cache)
        res_amata = resolve_location("KCN Amata", None, cache=isolated_cache)

    assert res_dn is not None
    assert not res_dn.ambiguous
    assert res_dn.lat == pytest.approx(16.0748)
    assert res_dn.lon == pytest.approx(108.1510)
    assert res_dn.provider == "Geoapify"

    assert res_amata is not None
    assert res_amata.provider == "Geoapify"
    assert res_amata.lat == pytest.approx(10.9542)


def test_controller_endpoint_returns_ambiguous_and_single(isolated_cache: GeocodeCache) -> None:
    client = TestClient(app)
    multi = _geoapify_payload(
        {
            "lat": 10.7726,
            "lon": 106.6578,
            "name": "ĐH Bách Khoa CS1",
            "formatted": "ĐH Bách Khoa CS1, Quận 10, TP.HCM, Việt Nam",
        },
        {
            "lat": 10.8805,
            "lon": 106.8063,
            "name": "ĐH Bách Khoa CS2",
            "formatted": "ĐH Bách Khoa CS2, Dĩ An / Thủ Đức, TP.HCM, Việt Nam",
        },
    )
    with patch("app.services.geocoder._session.get", return_value=_mock_http_response(200, multi)):
        r = client.get("/api/v1/geocode/", params={"q": "ĐH Bách Khoa", "hint": "TP.HCM"})
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["ambiguous"] is True
    assert len(data["candidates"]) == 2
    assert data["lat"] is None
    assert data["provider"] == "Geoapify"


def test_returns_none_when_geoapify_api_key_missing(
    isolated_cache: GeocodeCache, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "GEOAPIFY_API_KEY", None)
    with patch("app.services.geocoder._session.get") as should_not_call:
        assert resolve_location("ĐH Bách Khoa", "TP.HCM", cache=isolated_cache) is None
    should_not_call.assert_not_called()


def test_region_bbox_rejects_wrong_province_instead_of_mismatching(isolated_cache: GeocodeCache) -> None:
    wrong_province = _geoapify_payload(
        {
            "lat": 21.0050,
            "lon": 105.8430,
            "name": "ĐH Bách Khoa Hà Nội",
            "formatted": "Hai Bà Trưng, Hà Nội, Việt Nam",
        }
    )
    with patch("app.services.geocoder._session.get", return_value=_mock_http_response(200, wrong_province)):
        res = resolve_location("Bách Khoa", "TP.HCM", cache=isolated_cache)
    assert res is None

    client = TestClient(app)
    with patch("app.services.geocoder._session.get", return_value=_mock_http_response(200, wrong_province)), patch(
        "app.api.v1.controllers.geocoding_controller._db_centroid_fallback", return_value=None
    ):
        http_res = client.get("/api/v1/geocode/", params={"q": "Bách Khoa", "hint": "TP.HCM"})
    assert http_res.status_code == 404


def test_region_bbox_filters_mixed_top5_and_keeps_matching_region(isolated_cache: GeocodeCache) -> None:
    mixed = _geoapify_payload(
        {"lat": 21.0050, "lon": 105.8430, "name": "Văn phòng ABC Hà Nội", "formatted": "Văn phòng ABC, Hà Nội, Việt Nam"},
        {"lat": 16.0748, "lon": 108.1510, "name": "Văn phòng ABC Đà Nẵng", "formatted": "Văn phòng ABC, Đà Nẵng, Việt Nam"},
        {"lat": 10.0299, "lon": 105.7706, "name": "Văn phòng ABC Cần Thơ", "formatted": "Văn phòng ABC, Ninh Kiều, Cần Thơ, Việt Nam"},
    )
    with patch("app.services.geocoder._session.get", return_value=_mock_http_response(200, mixed)):
        res = resolve_location("Văn phòng ABC", "Cần Thơ", cache=isolated_cache)
    assert res is not None
    assert not res.ambiguous
    assert res.lat == pytest.approx(10.0299)
    assert res.lon == pytest.approx(105.7706)


def test_clustering_500m_boundary_merges_close_nodes_and_splits_far_campuses(isolated_cache: GeocodeCache) -> None:
    close_nodes = _geoapify_payload(
        {"lat": 10.8700, "lon": 106.8030, "name": "UIT Cổng chính", "formatted": "UIT, Linh Trung, Thủ Đức, TP.HCM"},
        {"lat": 10.8715, "lon": 106.8042, "name": "UIT Khu E", "formatted": "Khu E UIT, Thủ Đức, TP.HCM"},
    )
    with patch("app.services.geocoder._session.get", return_value=_mock_http_response(200, close_nodes)):
        res_single = resolve_location("UIT cổng", "TP.HCM", cache=isolated_cache)
    assert res_single is not None
    assert res_single.ambiguous is False
    assert res_single.lat == pytest.approx(10.8700)

    far_nodes = _geoapify_payload(
        {"lat": 10.8700, "lon": 106.8030, "name": "Cơ sở test 700m A", "formatted": "Cơ sở test 700m A, Linh Trung, Thủ Đức, TP.HCM"},
        {"lat": 10.8765, "lon": 106.8030, "name": "Cơ sở test 700m B", "formatted": "Cơ sở test 700m B, Linh Xuân, Thủ Đức, TP.HCM"},
    )
    with patch("app.services.geocoder._session.get", return_value=_mock_http_response(200, far_nodes)):
        res_ambig = resolve_location("Cơ sở test 700m", "TP.HCM", cache=isolated_cache)
    assert res_ambig is not None
    assert res_ambig.ambiguous is True
    assert len(res_ambig.candidates) == 2


def test_rejects_irrelevant_provider_match_for_nonexistent_place(isolated_cache: GeocodeCache) -> None:
    """Địa điểm không tồn tại nhưng API bản đồ trả kết quả rác vì chỉ khớp 'trường'/'đại học' -> BẮT BUỘC trả None/404."""
    junk = _geoapify_payload(
        {"lat": 10.7935, "lon": 106.8591, "name": "Trường Đại học Luật TP.HCM", "formatted": "Trường Đại học Luật TP.HCM, TP Thủ Đức, TP.HCM, Việt Nam"},
        {"lat": 10.7320, "lon": 106.6985, "name": "Trường Đại học Tôn Đức Thắng", "formatted": "Trường Đại học Tôn Đức Thắng, Quận 7, TP.HCM, Việt Nam"},
    )

    client = TestClient(app)
    with patch("app.services.geocoder._session.get", return_value=_mock_http_response(200, junk)):
        res = resolve_location("trường đại học xyz không có thật", "TP.HCM", cache=isolated_cache)
        http_res = client.get("/api/v1/geocode/", params={"q": "trường đại học xyz không có thật", "hint": "TP.HCM"})

    assert res is None
    assert http_res.status_code == 404


def test_broad_area_merges_internal_nodes_without_ambiguous_list(isolated_cache: GeocodeCache) -> None:
    """Khuôn viên/khu vực rộng lớn (vd Khu đô thị Ecopark) có các điểm cách ~1.5km -> gom 1 tâm duy nhất."""
    broad_nodes = _geoapify_payload(
        {"lat": 20.9610, "lon": 105.9300, "name": "Khu đô thị Ecopark - West Bay", "formatted": "Khu đô thị Ecopark, Văn Giang, Hà Nội, Việt Nam"},
        {"lat": 20.9735, "lon": 105.9320, "name": "Khu đô thị Ecopark - Aqua Bay", "formatted": "Khu đô thị Ecopark, Văn Giang, Hà Nội, Việt Nam"},
    )
    with patch("app.services.geocoder._session.get", return_value=_mock_http_response(200, broad_nodes)):
        res = resolve_location("Khu đô thị Ecopark", "Hà Nội", cache=isolated_cache)

    assert res is not None
    assert res.ambiguous is False
    assert res.lat == pytest.approx(20.9610)


def test_cache_isolates_hint_keys_and_never_caches_failures(isolated_cache: GeocodeCache) -> None:
    with patch("app.services.geocoder._session.get", return_value=_mock_http_response(503, {})):
        assert resolve_location("ĐH Kinh tế", "Hà Nội", cache=isolated_cache) is None

    hn_payload = _geoapify_payload({"lat": 21.0365, "lon": 105.7824, "name": "ĐH Kinh tế ĐHQGHN", "formatted": "Cầu Giấy, Hà Nội"})
    hcm_payload = _geoapify_payload({"lat": 10.7854, "lon": 106.6949, "name": "UEH Cơ sở A (ĐH Kinh tế TP.HCM)", "formatted": "Quận 3, TP.HCM"})

    with patch("app.services.geocoder._session.get", return_value=_mock_http_response(200, hn_payload)):
        r_hn = resolve_location("ĐH Kinh tế", "Hà Nội", cache=isolated_cache)
    with patch("app.services.geocoder._session.get", return_value=_mock_http_response(200, hcm_payload)):
        r_hcm = resolve_location("ĐH Kinh tế", "TP.HCM", cache=isolated_cache)

    assert r_hn is not None and r_hcm is not None
    assert r_hn.lat == pytest.approx(21.0365)
    assert r_hcm.lat == pytest.approx(10.7854)

    r_hn.lat = -99.0
    with patch("app.services.geocoder._session.get") as should_not_call:
        r_hn_again = resolve_location("  dh kinh te ", "Ha Noi", cache=isolated_cache)
    should_not_call.assert_not_called()
    assert r_hn_again is not None
    assert r_hn_again.lat == pytest.approx(21.0365)


def test_persistent_sqlite_cache_survives_reinstantiation_and_respects_ttl(tmp_path: Path) -> None:
    db_file = tmp_path / "persisted.sqlite"
    writer_cache = GeocodeCache(db_path=db_file, ttl_seconds=100)

    ambig_resp = GeocodeResponse(
        query="Bách Khoa",
        lat=None,
        lon=None,
        formatted_address="",
        provider="Geoapify",
        ambiguous=True,
        candidates=[
            GeocodeCandidate(name="Bách Khoa Q10", lat=10.7726, lon=106.6578, formatted_address="Quận 10, TP.HCM", provider="Geoapify"),
            GeocodeCandidate(name="Bách Khoa Thủ Đức", lat=10.8805, lon=106.8063, formatted_address="Thủ Đức, TP.HCM", provider="Geoapify"),
        ],
    )
    writer_cache.set("Bách Khoa", "TP.HCM", ambig_resp, now=1000.0)

    reader_cache = GeocodeCache(db_path=db_file, ttl_seconds=100)
    before_expiry = reader_cache.get("bach khoa", "tp hcm", now=1050.0)
    assert before_expiry is not None
    assert before_expiry.ambiguous is True
    assert len(before_expiry.candidates) == 2

    after_expiry = reader_cache.get("bach khoa", "tp hcm", now=1100.0)
    assert after_expiry is None


def test_resolve_location_normalizes_dh_prefix_and_strips_trailing_acronym(
    isolated_cache: GeocodeCache,
) -> None:
    """Backend /geocode tự chuẩn hóa 'ĐH ...' -> 'Đại học ...' và bỏ acronym thừa ở cuối."""
    seen_queries: list[str] = []

    def fake_geoapify(q: str, target_region=None, limit: int = 5):
        seen_queries.append(q)
        if q.lower() == "đại học kinh tế luật":
            return [
                GeocodeCandidate(
                    name="Trường Đại học Kinh tế - Luật",
                    lat=10.8690,
                    lon=106.7788,
                    formatted_address="669 Quốc lộ 1K, Linh Xuân, Thủ Đức, TP.HCM",
                    provider="Geoapify",
                )
            ]
        return []

    with patch("app.services.geocoder.geocode_geoapify_candidates", side_effect=fake_geoapify):
        r_uel = resolve_location("ĐH Kinh tế Luật UEL", None, cache=isolated_cache)
        assert r_uel is not None and r_uel.lat == 10.8690
        assert "Đại học Kinh tế Luật" in seen_queries


def test_google_places_pro_sku_primary_and_fallback_to_geoapify(
    isolated_cache: GeocodeCache, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "GOOGLE_PLACES_API_KEY", "test-google-key")

    captured_google: dict[str, object] = {}

    def _google_post(url: str, **kwargs):
        captured_google["url"] = url
        captured_google["headers"] = kwargs.get("headers") or {}
        captured_google["json"] = kwargs.get("json") or {}
        return _mock_http_response(
            200,
            {
                "places": [
                    {
                        "displayName": {"text": "Ngã tư Ga"},
                        "formattedAddress": "Hà Huy Giáp, An Phú Đông, Quận 12, TP.HCM, Việt Nam",
                        "location": {"latitude": 10.8615, "longitude": 106.6802},
                        "types": ["intersection"],
                    }
                ]
            },
        )

    with patch("app.services.geocoder._session.post", side_effect=_google_post) as mock_post, patch(
        "app.services.geocoder._session.get"
    ) as mock_get:
        res = resolve_location("ngã tư ga", "TP.HCM", cache=isolated_cache)

    assert res is not None and res.provider == "GooglePlaces"
    assert res.lat == pytest.approx(10.8615)
    assert res.lon == pytest.approx(106.6802)
    assert mock_post.called
    mock_get.assert_not_called()
    assert captured_google["url"] == "https://places.googleapis.com/v1/places:searchText"
    headers = captured_google["headers"]
    assert headers["X-Goog-Api-Key"] == "test-google-key"
    assert headers["X-Goog-FieldMask"] == "places.displayName,places.formattedAddress,places.location,places.types"
    assert "locationRestriction" in captured_google["json"]

    geo_payload = _geoapify_payload(
        {
            "lat": 10.8733,
            "lon": 106.7651,
            "name": "Cầu vượt Linh Xuân",
            "formatted": "Cầu vượt Linh Xuân, Phường Linh Xuân, TP.HCM, Việt Nam",
        }
    )
    with patch("app.services.geocoder._session.post", return_value=_mock_http_response(500, {})), patch(
        "app.services.geocoder._session.get", return_value=_mock_http_response(200, geo_payload)
    ):
        res_fb = resolve_location("cầu vượt linh xuân", "TP.HCM", cache=isolated_cache)
    assert res_fb is not None and res_fb.provider == "Geoapify"
    assert res_fb.lat == pytest.approx(10.8733)


def test_relevance_regression_cases_from_verifier_traces() -> None:
    """Chặn toàn bộ các ca lỗi thực tế từng gặp trong verifier_traces.jsonl."""
    from app.services.geocoder import _is_candidate_relevant

    assert _is_candidate_relevant(
        "ngã tư ga",
        GeocodeCandidate(name="Ngã Tư Ga", lat=10.86148, lon=106.68015, formatted_address="Ngã Tư Ga, Hà Huy Giáp, An Phú Đông, TP.HCM", provider="Geoapify"),
        "Hồ Chí Minh",
    )
    assert not _is_candidate_relevant(
        "ngã tư ga",
        GeocodeCandidate(name="Ngã tư Xóm Gà", lat=10.81119, lon=106.69102, formatted_address="Ngã tư Xóm Gà, Nguyễn Văn Đậu, Bình Thạnh, TP.HCM", provider="Geoapify"),
        "Hồ Chí Minh",
    )

    assert _is_candidate_relevant(
        "ga metro bến thành",
        GeocodeCandidate(name="Ga Metro Bến Thành", lat=10.7712, lon=106.6980, formatted_address="Quận 1, TP.HCM", provider="Geoapify"),
        "Hồ Chí Minh",
    )
    assert not _is_candidate_relevant(
        "ga metro bến thành",
        GeocodeCandidate(name="Bến Nghé", lat=10.75916, lon=106.73539, formatted_address="Bến Nghé, Thành phố Hồ Chí Minh, HC, Việt Nam", provider="Geoapify"),
        "Hồ Chí Minh",
    )
    assert _is_candidate_relevant(
        "Ga Metro Bến Thành, TP.HCM",
        GeocodeCandidate(name="Ga Metro Bến Thành", lat=10.7712, lon=106.6980, formatted_address="Quận 1, Thành phố Hồ Chí Minh, Việt Nam", provider="Geoapify"),
        "Hồ Chí Minh",
    )

    assert _is_candidate_relevant(
        "Làng đại học",
        GeocodeCandidate(name="Làng Đại Học", lat=10.87476, lon=106.79941, formatted_address="Quảng Trường Sáng Tạo, Đông Hòa, TP.HCM", provider="Geoapify"),
        "Hồ Chí Minh",
    )
    for bad_name, bad_addr in [
        ("Cá Lăng", "Cá Lăng, TP.HCM"),
        ("Lăng Võ Tánh", "Lăng Võ Tánh, Phú Nhuận, TP.HCM"),
        ("Trường Tiểu học Láng Dài", "Quốc lộ 55, Láng Dài"),
        ("Trường Đại học Ngoại thương", "Phường Láng, Hà Nội"),
    ]:
        assert not _is_candidate_relevant(
            "Làng đại học",
            GeocodeCandidate(name=bad_name, lat=10.8, lon=106.7, formatted_address=bad_addr, provider="Geoapify"),
            None,
        ), f"Không được khớp {bad_name} cho 'Làng đại học'"

    assert not _is_candidate_relevant(
        "UIT Thủ Đức",
        GeocodeCandidate(name="Chợ Thủ Đức", lat=10.8502, lon=106.7542, formatted_address="Dương Văn Cam, Thủ Đức, TP.HCM", provider="Geoapify"),
        "Hồ Chí Minh",
    )
    assert not _is_candidate_relevant(
        "UIT Thủ Đức",
        GeocodeCandidate(name="Ga Thủ Đức", lat=10.8460, lon=106.7715, formatted_address="Võ Nguyên Giáp, Thủ Đức, TP.HCM", provider="Geoapify"),
        "Hồ Chí Minh",
    )
    assert _is_candidate_relevant(
        "UIT Thủ Đức",
        GeocodeCandidate(name="Nhà xe UIT", lat=10.8714, lon=106.8030, formatted_address="Hàn Thuyên, Linh Xuân, Thủ Đức, TP.HCM", provider="Geoapify"),
        "Hồ Chí Minh",
    )

    assert not _is_candidate_relevant(
        "Trường Đại học Sư phạm Kỹ thuật Thành phố Hồ Chí Minh",
        GeocodeCandidate(name="Trường Đại học Sư phạm Thành phố Hồ Chí Minh", lat=10.7612, lon=106.6822, formatted_address="An Dương Vương, Quận 5, TP.HCM", provider="Geoapify"),
        "Hồ Chí Minh",
    )


def test_db_centroid_fallback_and_cache_v5_isolation(
    isolated_cache: GeocodeCache,
) -> None:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.models.listing import Listing
    from app.repositories.location_repository import LocationRepository

    key_v5, _, _ = GeocodeCache.make_key("uit thu duc", "ho chi minh")
    assert key_v5.startswith("v5||")

    engine = create_engine("sqlite:///:memory:")
    Listing.__table__.create(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        rows = [
            Listing(id="l1", title="Phòng trọ gần Ngã tư Ga", address_raw="Hà Huy Giáp, Ngã tư Ga, Q12", lat=10.8615, lng=106.6801, is_active=True, status="active"),
            Listing(id="l2", title="Phòng mới sát Ngã tư Ga", address_raw="Thạnh Lộc, Ngã tư Ga, Q12", lat=10.8620, lng=106.6808, is_active=True, status="active"),
            Listing(id="l3", title="Trọ giá rẻ Ngã tư Ga", address_raw="An Phú Đông, Ngã tư Ga, Q12", lat=10.8610, lng=106.6798, is_active=True, status="active"),
            Listing(id="l4", title="Phòng cách Ngã tư Ga 15km", address_raw="Quận 7, TP.HCM", lat=10.7300, lng=106.7000, is_active=True, status="active"),
            Listing(id="l5", title="Trọ cạnh Điểm Hiếm XYZ", address_raw="Thủ Đức", lat=10.85, lng=106.75, is_active=True, status="active"),
        ]
        db.add_all(rows)
        db.commit()

        repo = LocationRepository(db)
        centroid = repo.infer_place_centroid_from_listings("ngã tư ga", target_region="TP.HCM")
        assert centroid is not None
        assert centroid["sample_count"] == 3
        assert abs(centroid["lat"] - 10.8615) < 0.005
        assert abs(centroid["lon"] - 106.6801) < 0.005

        assert repo.infer_place_centroid_from_listings("Điểm Hiếm XYZ", target_region="TP.HCM") is None

        def _fallback(q: str, reg: str | None) -> GeocodeCandidate | None:
            c = repo.infer_place_centroid_from_listings(q, target_region=reg)
            if not c:
                return None
            return GeocodeCandidate(name=q, lat=c["lat"], lon=c["lon"], formatted_address=c["formatted_address"], provider="ListingsDB")

        with patch("app.services.geocoder.geocode_geoapify_candidates", return_value=[]):
            res = resolve_location("ngã tư ga", "TP.HCM", cache=isolated_cache, db_fallback=_fallback)
        assert res is not None and res.provider == "ListingsDB"
        assert res.ambiguous is False
        assert abs(res.lat - 10.8615) < 0.005
    finally:
        db.close()
        engine.dispose()
