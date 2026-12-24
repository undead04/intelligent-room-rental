import pytest

from tools.location_service import (
    admin_key,
    infer_region_from_location_text,
    infer_region_from_preference,
    level_hint,
    resolve_admin,
    resolve_location,
    search_term,
)
from utils.text import norm_key

CITIES = [{"id": 79, "name": "Thành phố Hồ Chí Minh"}, {"id": 1, "name": "Thành phố Hà Nội"}, {"id": 74, "name": "Tỉnh Bình Dương"}]
DISTRICTS = [
    {"id": 784, "city_id": 79, "name": "Thành phố Thủ Đức"}, {"id": 778, "city_id": 79, "name": "Quận 7"}, {"id": 760, "city_id": 79, "name": "Quận 1"},
    {"id": 761, "city_id": 79, "name": "Quận 10"}, {"id": 724, "city_id": 74, "name": "Thành phố Dĩ An"}, {"id": 5, "city_id": 1, "name": "Quận Cầu Giấy"},
]
WARDS = [
    {"id": 1001, "district_id": 784, "name": "Phường Linh Trung"}, {"id": 1002, "district_id": 784, "name": "Phường Linh Xuân"},
    {"id": 2001, "district_id": 760, "name": "Phường 1"}, {"id": 2002, "district_id": 778, "name": "Phường 1"},
    {"id": 3001, "district_id": 5, "name": "Phường Dịch Vọng"},
]


class FakeDB:
    """Mô phỏng server-side `search`: chứa chuỗi con, KHÔNG phân biệt dấu (gần với backend thật; exact-match do code lọc)."""
    def __init__(self):
        self.calls = []

    def __call__(self, level, name, city_id=None, district_id=None):
        self.calls.append((level, name, city_id, district_id))
        rows = {"city": CITIES, "district": DISTRICTS, "ward": WARDS}[level]
        out = [r for r in rows if norm_key(name) in norm_key(r["name"]) or admin_key(name) in norm_key(r["name"])]
        if city_id is not None and level == "district":
            out = [r for r in out if r["city_id"] == city_id]
        if district_id is not None and level == "ward":
            out = [r for r in out if r["district_id"] == district_id]
        return out


def geo_ok(q, hint):
    return {"lat": 10.87, "lng": 106.8}


@pytest.mark.parametrize("raw,key", [
    ("TP. Hồ Chí Minh", "ho chi minh"), ("tphcm", "ho chi minh"), ("Thành phố Hồ Chí Minh", "ho chi minh"), ("hcm", "ho chi minh"),
    ("Quận 7", "7"), ("q7", "7"), ("Q. 10", "10"), ("Phường Linh Trung", "linh trung"), ("p1", "1"), ("Tỉnh Bình Dương", "binh duong"),
    ("Thủ Đức", "thu duc"), ("  Đà   Nẵng ", "da nang"), ("hn", "ha noi"), ("", ""), (None, ""),
])
def test_admin_key(raw, key):
    assert admin_key(raw) == key


@pytest.mark.parametrize("raw,lvl", [("Quận 7", "district"), ("q7", "district"), ("Phường 1", "ward"), ("p1", "ward"), ("Tỉnh X", "city"), ("Thủ Đức", None)])
def test_level_hint(raw, lvl):
    assert level_hint(raw) == lvl


def test_resolves_city_district_ward_single_names():
    db = FakeDB()
    r = resolve_admin("Hồ Chí Minh", db)
    assert r.kind == "admin" and r.level == "city" and r.city_id == 79
    r = resolve_admin("Thủ Đức", db)
    assert (r.level, r.city_id, r.district_id) == ("district", 79, 784)
    r = resolve_admin("linh trung", db)
    assert (r.level, r.ward_id, r.district_id) == ("ward", 1001, 784)
    r = resolve_admin("Quận 1", db)
    assert (r.level, r.district_id) == ("district", 760)


def test_exact_match_rejects_server_side_substring_hits():
    assert resolve_admin("Chợ Thủ Đức", FakeDB()).kind == "admin_not_found"
    assert resolve_admin("Linh", FakeDB()).kind == "admin_not_found"
    assert resolve_admin("", FakeDB()).kind == "admin_not_found"


def test_multi_part_ward_district_and_district_city():
    r = resolve_admin("Linh Xuân, Thủ Đức", FakeDB())
    assert (r.level, r.ward_id, r.district_id, r.city_id) == ("ward", 1002, 784, 79)
    r = resolve_admin("Dĩ An, Bình Dương", FakeDB())
    assert (r.level, r.district_id, r.city_id) == ("district", 724, 74)
    assert resolve_admin("Linh Xuân, Quận 1", FakeDB()).kind == "admin_not_found"


def test_ambiguous_names_return_candidates_and_region_disambiguates():
    r = resolve_admin("Phường 1", FakeDB())
    assert r.kind == "ambiguous" and {c["id"] for c in r.candidates} == {2001, 2002}
    r = resolve_admin("Phường 1, Quận 7", FakeDB())
    assert r.kind == "admin" and r.ward_id == 2002


def test_region_hint_scopes_district_lookup():
    db = FakeDB()
    r = resolve_admin("Quận 7", db, region_hint="TP.HCM")
    assert r.district_id == 778
    assert ("district", "Quận 7", 79, None) in db.calls


def test_lookup_errors_are_swallowed():
    def boom(*a, **k): raise RuntimeError("db down")
    assert resolve_admin("Thủ Đức", boom).kind == "admin_not_found"


def test_kind_place_goes_straight_to_geocode():
    db = FakeDB()
    r = resolve_location("Đại học Bách Khoa", "place", db, geo_ok)
    assert r.kind == "point" and (r.lat, r.lng) == (10.87, 106.8) and db.calls == []


def test_kind_admin_missing_in_db_is_admin_not_found_not_geocoded():
    called = []
    r = resolve_location("Quảng Ngãi", "admin", FakeDB(), lambda q, h: called.append(q) or {"lat": 1, "lng": 2})
    assert r.kind == "admin_not_found" and called == []


def test_kind_unknown_tries_admin_then_falls_back_to_place():
    r = resolve_location("Thủ Đức", None, FakeDB(), geo_ok)
    assert r.kind == "admin" and r.district_id == 784
    r = resolve_location("UIT", None, FakeDB(), geo_ok)
    assert r.kind == "point"


def test_geocode_failure_modes():
    assert resolve_location("Dia diem khong ton tai XYZ", "place", FakeDB(), lambda q, h: None).kind == "unresolved_point"
    def boom(q, h): raise RuntimeError("x")
    assert resolve_location("Dia diem khong ton tai XYZ", "place", FakeDB(), boom).kind == "unresolved_point"
    assert resolve_location("Dia diem khong ton tai XYZ", "place", FakeDB(), lambda q, h: {"lat": None, "lng": 1}).kind == "unresolved_point"
    assert resolve_location("  ", "place", FakeDB(), geo_ok).kind == "unresolved_point"


def test_geocode_hint_from_tail_city_or_region():
    seen = []
    geo = lambda q, h: seen.append((q, h)) or {"lat": 21.0, "lng": 105.8}
    resolve_location("ĐH Bách Khoa, Hà Nội", "place", FakeDB(), geo)
    assert seen[-1] == ("ĐH Bách Khoa, Hà Nội", "Hà Nội")
    resolve_location("ĐH Bách Khoa", "place", FakeDB(), geo, region_hint="Hà Nội")
    assert seen[-1] == ("ĐH Bách Khoa", "Hà Nội")
    resolve_location("Phố cổ, Gì Đó", "place", FakeDB(), geo)
    assert seen[-1][1] is None


@pytest.mark.parametrize("raw,term", [
    ("TP.HCM", "Hồ Chí Minh"), ("tphcm", "Hồ Chí Minh"), ("Thành phố Hồ Chí Minh", "Hồ Chí Minh"), ("Phường Linh Trung", "Linh Trung"),
    ("q7", "Quận 7"), ("Quận 7", "Quận 7"), ("p.1", "Phường 1"), ("Tỉnh Bình Dương", "Bình Dương"), ("Thủ Đức", "Thủ Đức"),
    ("Chợ Thủ Đức", "Chợ Thủ Đức"), ("Thị xã Dĩ An", "Dĩ An"),
])
def test_search_term(raw, term):
    assert search_term(raw) == term


def test_historical_district_aliases():
    lookup = lambda level, query, **kw: [{"id": 119, "city_id": 13, "name": "Thành phố Thủ Đức"}] if level == "district" and "thủ đức" in query.lower() else []
    r1 = resolve_admin("Quận 2 (nay là TP. Thủ Đức)", lookup)
    assert r1.kind == "admin" and r1.district_id == 119
    r2 = resolve_admin("Quận 2", lookup)
    assert r2.kind == "admin" and r2.district_id == 119
    r3 = resolve_admin("Q2", lookup)
    assert r3.kind == "admin" and r3.district_id == 119


def test_infer_region_from_text_and_preference():
    assert infer_region_from_location_text("Đại học UIT Thủ Đức") == "Hồ Chí Minh"
    assert infer_region_from_location_text("Quận Cầu Giấy") == "Hà Nội"
    assert infer_region_from_location_text("Thành phố Dĩ An") == "Bình Dương"
    assert infer_region_from_location_text("quận Hải Châu") == "Đà Nẵng"
    assert infer_region_from_location_text("Nơi nào đó lạ hoắc") is None
    assert infer_region_from_location_text(None) is None

    class MockPref:
        def __init__(self, city_id=None, location_text=None):
            self.city_id = city_id
            self.location_text = location_text

    assert infer_region_from_preference(MockPref(city_id=79)) == "Hồ Chí Minh"
    assert infer_region_from_preference(MockPref(city_id=13)) == "Hồ Chí Minh"
    assert infer_region_from_preference(MockPref(city_id=1)) == "Hà Nội"
    assert infer_region_from_preference(MockPref(city_id=48)) == "Đà Nẵng"
    assert infer_region_from_preference(MockPref(location_text="Bình Thạnh")) == "Hồ Chí Minh"
    assert infer_region_from_preference(None) is None



def test_six_regions_inference_and_direct_geocode():
    from tools.location_service import infer_region_from_preference

    class MockPref:
        def __init__(self, city_id=None, location_text=None):
            self.city_id = city_id
            self.location_text = location_text

    assert infer_region_from_preference(MockPref(city_id=75)) == "Đồng Nai"
    assert infer_region_from_preference(MockPref(city_id=92)) == "Cần Thơ"
    assert infer_region_from_location_text("Biên Hòa") == "Đồng Nai"
    assert infer_region_from_location_text("Ninh Kiều") == "Cần Thơ"

    called = []
    res_uit = resolve_location("UIT", "place", FakeDB(), lambda q, h: called.append((q, h)) or {"lat": 10.87, "lng": 106.8})
    assert res_uit.kind == "point" and res_uit.lat == 10.87 and res_uit.lng == 106.8
    assert called == [("UIT", None)]

    called.clear()
    res_missing = resolve_location("Quảng Ngãi", "admin", FakeDB(), lambda q, h: called.append(q))
    assert res_missing.kind == "admin_not_found" and called == []


def test_resolve_location_with_retry_happy_path_variant_and_llm_rewrite():
    from tools.location_service import LocationRewrite, resolve_location_with_retry

    class _ForbiddenLLM:
        def with_structured_output(self, *_a, **_kw):
            raise AssertionError("Không được gọi LLM khi lần 0 đã phân giải thành công")

    r_ok, att_ok = resolve_location_with_retry(
        "Thủ Đức", "admin", FakeDB(), geo_ok, llm=_ForbiddenLLM()
    )
    assert r_ok.kind == "admin" and len(att_ok) == 1

    geo_calls: list[tuple[str, str | None]] = []

    def _geo_variant(q: str, hint: str | None):
        geo_calls.append((q, hint))
        if q == "Chợ Thủ Đức":
            return {"lat": 10.85, "lng": 106.76}
        return None

    r_var, att_var = resolve_location_with_retry(
        "cổng sau Chợ Thủ Đức", "place", FakeDB(), _geo_variant, llm=_ForbiddenLLM()
    )
    assert r_var.kind == "point" and r_var.lat == 10.85
    assert len(att_var) == 2
    assert att_var[1]["stage"].startswith("retry_1")

    class _RewriteLLM:
        def with_structured_output(self, schema):
            assert schema is LocationRewrite
            return self

        def invoke(self, _msgs):
            return LocationRewrite(rewritten_query="Chợ Đầm, Nha Trang", location_kind="place")

    def _geo_llm(q: str, hint: str | None):
        if q == "Chợ Đầm, Nha Trang":
            return {"lat": 12.25, "lng": 109.19}
        return None

    r_llm, att_llm = resolve_location_with_retry(
        "chỗ gần chợ đầm ngoài nha trang", "place", FakeDB(), _geo_llm, llm=_RewriteLLM()
    )
    assert r_llm.kind == "point" and (r_llm.lat, r_llm.lng) == (12.25, 109.19)
    assert att_llm[-1]["stage"].endswith("llm_rewrite")


def test_resolve_location_with_retry_boundaries_and_fault_resilience():
    from tools.location_service import LocationRewrite, resolve_location_with_retry

    r0, att0 = resolve_location_with_retry(
        "cổng sau Chợ Lớn Xyz", "place", FakeDB(), lambda q, h: None, max_retries=0
    )
    assert r0.kind == "unresolved_point" and len(att0) == 1

    class _BrokenOrDupLLM:
        def __init__(self, mode: str):
            self.mode = mode

        def with_structured_output(self, _schema):
            return self

        def invoke(self, _msgs):
            if self.mode == "boom":
                raise RuntimeError("LLM timeout")
            return LocationRewrite(rewritten_query="Địa Điểm Ảo", location_kind="place")

    r_dup, att_dup = resolve_location_with_retry(
        "Địa Điểm Ảo", "place", FakeDB(), lambda q, h: None, max_retries=2, llm=_BrokenOrDupLLM("dup")
    )
    assert r_dup.kind == "unresolved_point" and len(att_dup) == 1

    r_err, att_err = resolve_location_with_retry(
        "Địa Điểm Ảo", "place", FakeDB(), lambda q, h: None, max_retries=2, llm=_BrokenOrDupLLM("boom")
    )
    assert r_err.kind == "unresolved_point" and len(att_err) == 1

    geo_seen: list[str] = []
    r_empty, att_empty = resolve_location_with_retry("   ", "place", FakeDB(), lambda q, h: geo_seen.append(q))
    assert r_empty.kind == "unresolved_point" and geo_seen == [] and len(att_empty) == 1

    r_adm, att_adm = resolve_location_with_retry(
        "Quảng Ngãi", "admin", FakeDB(), lambda q, h: geo_seen.append(q) or {"lat": 1.0, "lng": 2.0}
    )
    assert r_adm.kind == "admin_not_found" and geo_seen == [] and len(att_adm) == 1


def test_resolve_admin_without_comma_and_canonical_query_priority():
    from tools.location_service import resolve_location_with_retry

    db = FakeDB()
    r1 = resolve_admin("Quận 1 TP.HCM", db)
    assert r1.kind == "admin" and r1.city_id == 79 and r1.district_id == 760
    r2 = resolve_admin("Quận 1 Thành phố Hồ Chí Minh", db)
    assert r2.kind == "admin" and r2.city_id == 79 and r2.district_id == 760
    r3 = resolve_admin("Cầu Giấy Hà Nội", db)
    assert r3.kind == "admin" and r3.city_id == 1 and r3.district_id == 5
    r4 = resolve_admin("Linh Trung Thủ Đức", db)
    assert r4.kind == "admin" and r4.ward_id == 1001 and r4.district_id == 784
    assert resolve_admin("Chợ Thủ Đức", db).kind == "admin_not_found"
    assert resolve_admin("Quảng Ngãi", db).kind == "admin_not_found"

    class _ForbiddenLLM:
        def with_structured_output(self, *_a, **_kw):
            raise AssertionError("Không được gọi LLM rewrite khi canonical_query đã thành công")

    seen: list[tuple[str, str | None]] = []

    def _geo_canon(q: str, h: str | None):
        seen.append((q, h))
        if q == "Trường Đại học Công nghệ Thông tin ĐHQG TP.HCM":
            return {"lat": 10.8702, "lng": 106.8018}
        return None

    r_ok, att_ok = resolve_location_with_retry(
        "UIT",
        "place",
        db,
        _geo_canon,
        canonical_query="Trường Đại học Công nghệ Thông tin ĐHQG TP.HCM",
        llm=_ForbiddenLLM(),
    )
    assert r_ok.kind == "point" and r_ok.lat == 10.8702
    assert len(att_ok) == 1 and att_ok[0]["stage"] == "primary_canonical"
    assert seen[0][0] == "Trường Đại học Công nghệ Thông tin ĐHQG TP.HCM"

    def _geo_raw_only(q: str, h: str | None):
        if q == "UIT":
            return {"lat": 10.8700, "lng": 106.8030}
        return None

    r_fb, att_fb = resolve_location_with_retry(
        "UIT",
        "place",
        db,
        _geo_raw_only,
        canonical_query="Tên Canonical Sai",
        max_retries=2,
        llm=_ForbiddenLLM(),
    )
    assert r_fb.kind == "point" and r_fb.lat == 10.8700
    assert att_fb[0]["stage"] == "primary_canonical"
    assert att_fb[1]["stage"] == "retry_1_raw"


def test_resolve_corridor_anchors_parallel_dedup_and_error_skip():
    from tools.location_service import resolve_corridor_anchors

    mapping = {
        "Ga Bến Thành, TP.HCM": {"lat": 10.7712, "lng": 106.6980},
        "Ga Bến Thành Cổng Phụ, TP.HCM": {"lat": 10.7718, "lng": 106.6985},
        "Ga Thảo Điền, TP.HCM": {"ambiguous": True, "candidates": [{"name": "Ga Thảo Điền", "lat": 10.8007, "lng": 106.7332}]},
        "Ga Thủ Đức, TP.HCM": {"lat": 10.8460, "lng": 106.7716},
    }

    def _geo(q: str, hint: str | None):
        if "Lỗi" in q:
            raise RuntimeError("timeout")
        return mapping.get(q)

    anchors = resolve_corridor_anchors(
        [
            "Ga Bến Thành, TP.HCM",
            "Ga Bến Thành Cổng Phụ, TP.HCM",
            "Ga Lỗi, TP.HCM",
            "Ga Thảo Điền, TP.HCM",
            "Ga Không Tồn Tại, TP.HCM",
            "Ga Thủ Đức, TP.HCM",
        ],
        _geo,
        region_hint="TP.HCM",
    )
    assert [a["name"] for a in anchors] == ["Ga Bến Thành", "Ga Thảo Điền", "Ga Thủ Đức"]
    assert anchors[1]["lat"] == pytest.approx(10.8007)
    assert anchors[2]["lng"] == pytest.approx(106.7716)
