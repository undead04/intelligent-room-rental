"""Bộ dữ liệu đánh giá vị trí (Location Evaluation Dataset v1.0).

Bao gồm 2 tập:
- LOCATION_PIPELINE_CASES: 24 ca tất định (không cần LLM thật), bao phủ 6 nhóm nghiệp vụ:
  1. admin_resolution (4 ca)
  2. place_and_retry (4 ca)
  3. corridor_multi_anchor (4 ca)
  4. road_distance_two_stage (5 ca)
  5. grounding_with_road_distance (3 ca)
  6. location_state_and_pivot (4 ca)
- LOCATION_NLU_CASES: 15 ca dành cho chế độ `--llm` để đo NLU `analyze_turn` thực tế.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

LOCATION_EVAL_VERSION = "location-eval-v1.0"

STUB_CITIES: list[dict[str, Any]] = [
    {"id": 79, "name": "Thành phố Hồ Chí Minh"},
    {"id": 1, "name": "Thành phố Hà Nội"},
    {"id": 74, "name": "Tỉnh Bình Dương"},
]

STUB_DISTRICTS: list[dict[str, Any]] = [
    {"id": 784, "city_id": 79, "name": "Thành phố Thủ Đức"},
    {"id": 778, "city_id": 79, "name": "Quận 7"},
    {"id": 760, "city_id": 79, "name": "Quận 1"},
    {"id": 766, "city_id": 79, "name": "Quận Tân Bình"},
    {"id": 765, "city_id": 79, "name": "Quận Bình Thạnh"},
    {"id": 724, "city_id": 74, "name": "Thành phố Dĩ An"},
    {"id": 5, "city_id": 1, "name": "Quận Cầu Giấy"},
]

STUB_WARDS: list[dict[str, Any]] = [
    {"id": 1001, "district_id": 784, "name": "Phường Linh Trung"},
    {"id": 1002, "district_id": 784, "name": "Phường Linh Xuân"},
    {"id": 1003, "district_id": 784, "name": "Phường Thảo Điền"},
    {"id": 2001, "district_id": 760, "name": "Phường 1"},
    {"id": 2002, "district_id": 778, "name": "Phường 1"},
    {"id": 3001, "district_id": 5, "name": "Phường Dịch Vọng"},
]

LOCATION_PIPELINE_CASES: list[dict[str, Any]] = [
    # 1. admin_resolution (4 ca)
    {
        "case_id": "loc_admin_01_q7_abbr",
        "category": "admin_resolution",
        "description": "Phân giải viết tắt 'q7' ra đúng district_id=778",
        "kind": "admin_lookup",
        "query": "q7",
        "location_kind": "admin",
        "region_hint": None,
        "expect_kind": "admin",
        "expect_ids": {"district_id": 778},
    },
    {
        "case_id": "loc_admin_02_ward_with_district",
        "category": "admin_resolution",
        "description": "Phân giải 'phường Linh Trung, Thủ Đức' ra đúng ward_id=1001, district_id=784",
        "kind": "admin_lookup",
        "query": "phường Linh Trung, Thủ Đức",
        "location_kind": "admin",
        "region_hint": None,
        "expect_kind": "admin",
        "expect_ids": {"ward_id": 1001, "district_id": 784},
    },
    {
        "case_id": "loc_admin_03_cross_province_di_an",
        "category": "admin_resolution",
        "description": "Phân giải 'Dĩ An, Bình Dương' ra đúng city_id=74, district_id=724",
        "kind": "admin_lookup",
        "query": "Dĩ An, Bình Dương",
        "location_kind": "admin",
        "region_hint": "Bình Dương",
        "expect_kind": "admin",
        "expect_ids": {"city_id": 74, "district_id": 724},
    },
    {
        "case_id": "loc_admin_04_not_found",
        "category": "admin_resolution",
        "description": "Đơn vị hành chính không tồn tại trả về admin_not_found",
        "kind": "admin_lookup",
        "query": "Quận 99, Sao Hỏa",
        "location_kind": "admin",
        "region_hint": None,
        "expect_kind": "admin_not_found",
        "expect_ids": {},
    },
    # 2. place_and_retry (4 ca)
    {
        "case_id": "loc_place_01_uit_canonical",
        "category": "place_and_retry",
        "description": "Ưu tiên canonical_query để geocode UIT ngay lần đầu",
        "kind": "place_retry",
        "query": "UIT",
        "canonical_query": "Trường Đại học Công nghệ Thông tin ĐHQG TP.HCM, Thủ Đức",
        "geo_map": {
            "Trường Đại học Công nghệ Thông tin ĐHQG TP.HCM, Thủ Đức": {"lat": 10.8700, "lng": 106.8030},
        },
        "expect_kind": "point",
        "expect_attempts": 1,
        "expect_coords": (10.8700, 106.8030),
    },
    {
        "case_id": "loc_place_02_retry_fallback_raw",
        "category": "place_and_retry",
        "description": "canonical_query miss thì retry sang query gốc thành công",
        "kind": "place_retry",
        "query": "ĐH SPKT Thủ Đức",
        "canonical_query": "Ten Sai Khong Co Tren Ban Do",
        "geo_map": {
            "ĐH SPKT Thủ Đức": {"lat": 10.8507, "lng": 106.7719},
        },
        "expect_kind": "point",
        "expect_min_attempts": 2,
        "expect_coords": (10.8507, 106.7719),
    },
    {
        "case_id": "loc_place_03_ambiguous",
        "category": "place_and_retry",
        "description": "Geocode trả về ambiguous kèm danh sách ứng viên",
        "kind": "place_retry",
        "query": "Cơ sở 2",
        "canonical_query": None,
        "geo_map": {
            "Cơ sở 2": {
                "ambiguous": True,
                "candidates": [
                    {"name": "Cơ sở 2 Quận 1", "lat": 10.78, "lng": 106.70},
                    {"name": "Cơ sở 2 Thủ Đức", "lat": 10.87, "lng": 106.80},
                ],
            }
        },
        "expect_kind": "ambiguous",
        "expect_candidate_count": 2,
    },
    {
        "case_id": "loc_place_04_unresolved",
        "category": "place_and_retry",
        "description": "Địa điểm không tìm thấy trên bản đồ trả về unresolved_point",
        "kind": "place_retry",
        "query": "Địa điểm ảo XYZ999",
        "canonical_query": None,
        "geo_map": {},
        "expect_kind": "unresolved_point",
    },
    # 3. corridor_multi_anchor (4 ca)
    {
        "case_id": "loc_corridor_01_metro_parallel",
        "category": "corridor_multi_anchor",
        "description": "Geocode song song danh sách các ga tuyến Metro số 1",
        "kind": "corridor",
        "stops": ["Ga Bến Thành, TP.HCM", "Ga Thảo Điền, TP.HCM", "Ga Thủ Đức, TP.HCM", "Ga Đại học Quốc Gia, TP.HCM"],
        "geo_map": {
            "Ga Bến Thành, TP.HCM": {"lat": 10.7725, "lng": 106.6980},
            "Ga Thảo Điền, TP.HCM": {"lat": 10.8025, "lng": 106.7335},
            "Ga Thủ Đức, TP.HCM": {"lat": 10.8467, "lng": 106.7717},
            "Ga Đại học Quốc Gia, TP.HCM": {"lat": 10.8663, "lng": 106.8012},
        },
        "expect_count": 4,
    },
    {
        "case_id": "loc_corridor_02_dedup_close_stops",
        "category": "corridor_multi_anchor",
        "description": "Khử trùng các ga gần nhau <= 0.3km",
        "kind": "corridor",
        "stops": ["Ga A", "Ga A trùng vị trí", "Ga B"],
        "geo_map": {
            "Ga A": {"lat": 10.8467, "lng": 106.7717},
            "Ga A trùng vị trí": {"lat": 10.8470, "lng": 106.7720},
            "Ga B": {"lat": 10.8663, "lng": 106.8012},
        },
        "expect_count": 2,
    },
    {
        "case_id": "loc_corridor_03_ambiguous_stop_fallback",
        "category": "corridor_multi_anchor",
        "description": "1 ga trả ambiguous thì tự lấy candidate đầu có tọa độ",
        "kind": "corridor",
        "stops": ["Ga Tân Cảng, TP.HCM", "Ga An Phú, TP.HCM"],
        "geo_map": {
            "Ga Tân Cảng, TP.HCM": {
                "ambiguous": True,
                "candidates": [{"name": "Ga Tân Cảng (chính)", "lat": 10.7985, "lng": 106.7235}],
            },
            "Ga An Phú, TP.HCM": {"lat": 10.8020, "lng": 106.7420},
        },
        "expect_count": 2,
    },
    {
        "case_id": "loc_corridor_04_all_fail_empty",
        "category": "corridor_multi_anchor",
        "description": "Toàn bộ ga không geocode được thì trả danh sách rỗng",
        "kind": "corridor",
        "stops": ["Ga Ảo 1", "Ga Ảo 2"],
        "geo_map": {},
        "expect_count": 0,
    },
    # 4. road_distance_two_stage (5 ca)
    {
        "case_id": "loc_road_01_osrm_lng_lat_order",
        "category": "road_distance_two_stage",
        "description": "OSRM Table API gửi đúng thứ tự {lng},{lat} và parse distance/duration",
        "kind": "road_osrm_order",
    },
    {
        "case_id": "loc_road_02_single_landmark_format",
        "category": "road_distance_two_stage",
        "description": "Định dạng khoảng cách đường bộ cho điểm đơn lẻ ('2.1 km (~6 phút)', '650m (~2 phút)')",
        "kind": "road_single",
    },
    {
        "case_id": "loc_road_03_multi_anchor_grouping",
        "category": "road_distance_two_stage",
        "description": "Gom nhóm phòng theo nearest_anchor (không dấu) để batch gọi OSRM theo từng ga",
        "kind": "road_multi_anchor",
    },
    {
        "case_id": "loc_road_04_fallback_and_sanity",
        "category": "road_distance_two_stage",
        "description": "OSRM timeout/500/None/giá trị vô lý đều fallback về Haversine (distance_source='straight')",
        "kind": "road_fallback_sanity",
    },
    {
        "case_id": "loc_road_05_ttl_cache_hit",
        "category": "road_distance_two_stage",
        "description": "Gọi lần 2 cùng cặp (origin, room) hit TTL cache, không gọi HTTP lặp",
        "kind": "road_cache",
    },
    # 5. grounding_with_road_distance (3 ca)
    {
        "case_id": "loc_ground_01_accepts_road_km",
        "category": "grounding_with_road_distance",
        "description": "verify_answer_grounding chấp nhận khoảng cách đường bộ khớp RoomItem.distance",
        "kind": "grounding_ok",
    },
    {
        "case_id": "loc_ground_02_flags_fabricated_distance",
        "category": "grounding_with_road_distance",
        "description": "verify_answer_grounding bắt lỗi khi câu trả lời bịa khoảng cách khác xa dữ liệu",
        "kind": "grounding_bad",
    },
    {
        "case_id": "loc_ground_03_accepts_nearest_anchor_text",
        "category": "grounding_with_road_distance",
        "description": "Câu trả lời nêu kèm tên ga nearest_anchor + khoảng cách đường bộ hợp lệ",
        "kind": "grounding_anchor",
    },
    # 6. location_state_and_pivot (4 ca)
    {
        "case_id": "loc_state_01_pivot_metro_to_admin",
        "category": "location_state_and_pivot",
        "description": "set_location từ tuyến Metro (anchors) sang Quận 7 (admin) xóa sạch anchors cũ",
        "kind": "state_pivot_metro_to_admin",
    },
    {
        "case_id": "loc_state_02_pivot_place_to_place",
        "category": "location_state_and_pivot",
        "description": "set_location từ UIT sang Bình Thạnh xóa tọa độ cũ và ID hành chính cũ",
        "kind": "state_pivot_place_to_place",
    },
    {
        "case_id": "loc_state_03_min_distance_multi_anchor",
        "category": "location_state_and_pivot",
        "description": "min_distance_to_pref_km trả khoảng cách tới ga gần nhất trong danh sách anchors",
        "kind": "state_min_dist_anchor",
    },
    {
        "case_id": "loc_state_04_candidate_selection",
        "category": "location_state_and_pivot",
        "description": "Kiểm tra min_distance_to_pref_km cho điểm mốc đơn lẻ và khi không có tọa độ",
        "kind": "state_min_dist_single",
    },
]

LOCATION_NLU_CASES: list[dict[str, Any]] = [
    {"case_id": "nlu_loc_01_q7", "category": "nlu_admin", "text": "Tìm phòng quận 7 dưới 4tr", "ctx": {}, "expect": {"intent": "new_search", "location_kind": "admin", "location_contains": "7"}},
    {"case_id": "nlu_loc_02_linh_trung", "category": "nlu_admin", "text": "phòng trọ linh trung thủ đức", "ctx": {}, "expect": {"intent": "new_search", "location_kind": "admin", "location_contains": "linh trung"}},
    {"case_id": "nlu_loc_03_di_an", "category": "nlu_admin", "text": "trọ dĩ an bình dương giá rẻ", "ctx": {}, "expect": {"intent": "new_search", "location_kind": "admin", "location_contains": "di an"}},
    {"case_id": "nlu_loc_04_uit", "category": "nlu_place", "text": "Tìm phòng gần UIT dưới 3tr5", "ctx": {}, "expect": {"intent": "new_search", "location_kind": "place", "location_contains": "uit"}},
    {"case_id": "nlu_loc_05_lang_dh", "category": "nlu_place", "text": "tìm trọ gần làng đại học có máy lạnh", "ctx": {}, "expect": {"intent": "new_search", "location_kind": "place", "location_contains": "lang dai hoc"}},
    {"case_id": "nlu_loc_06_tdtu", "category": "nlu_place", "text": "gần TDTU quận 7 dưới 4 triệu", "ctx": {}, "expect": {"intent": "new_search", "location_kind": "place", "location_contains": "tdtu"}},
    {"case_id": "nlu_loc_07_spkt", "category": "nlu_place", "text": "phòng gần ĐH SPKT Thủ Đức", "ctx": {}, "expect": {"intent": "new_search", "location_kind": "place", "location_contains": "spkt"}},
    {"case_id": "nlu_loc_08_metro_hcm", "category": "nlu_corridor", "text": "tìm phòng gần các ga metro HCM dưới 5tr", "ctx": {}, "expect": {"intent": "new_search", "is_corridor": True, "has_stops": True}},
    {"case_id": "nlu_loc_09_metro_line1", "category": "nlu_corridor", "text": "phòng dọc tuyến metro số 1", "ctx": {}, "expect": {"intent": "new_search", "is_corridor": True, "has_stops": True}},
    {"case_id": "nlu_loc_10_ql1a_open", "category": "nlu_corridor", "text": "tìm phòng dọc quốc lộ 1A", "ctx": {}, "expect": {"intent": "new_search", "is_corridor": True, "has_stops": False}},
    {"case_id": "nlu_loc_11_vague_uni", "category": "nlu_vague", "text": "tìm phòng gần trường đại học dưới 3tr", "ctx": {}, "expect": {"intent": "new_search", "is_vague": True}},
    {"case_id": "nlu_loc_12_vague_kcn_bd", "category": "nlu_vague", "text": "tìm trọ gần khu công nghiệp ở Bình Dương", "ctx": {}, "expect": {"intent": "new_search", "is_vague": True, "region_contains": "binh duong"}},
    {
        "case_id": "nlu_loc_13_pick_candidate",
        "category": "nlu_ambiguous_select",
        "text": "chọn cái thứ 2",
        "ctx": {"pending_location": "Các lựa chọn địa điểm đang chờ người dùng chọn:\n1. Phường 1, Quận 1\n2. Phường 1, Quận 7\n3. Phường 1, Bình Thạnh"},
        "expect": {"intent": "refine_search", "selected_candidate_index": 2},
    },
    {
        "case_id": "nlu_loc_14_pivot",
        "category": "nlu_pivot",
        "text": "thôi đổi sang tìm ở Bình Thạnh đi",
        "ctx": {"location_text": "UIT", "max_price": 4_000_000},
        "expect": {"intent": "refine_search", "location_contains": "binh thanh"},
    },
    {
        "case_id": "nlu_loc_15_bare_smalltalk",
        "category": "nlu_smalltalk",
        "text": "uit",
        "ctx": {},
        "expect": {"intent": "smalltalk"},
    },
]


def location_dataset_digest() -> str:
    """Tính mã băm SHA-256 ngắn ổn định cho dataset location để kiểm tra Regression."""
    payload = {
        "version": LOCATION_EVAL_VERSION,
        "pipeline_cases": LOCATION_PIPELINE_CASES,
        "nlu_cases": LOCATION_NLU_CASES,
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:12]
