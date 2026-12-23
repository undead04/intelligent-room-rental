"""Kiểm thử độc lập (4 nhóm) cho đồng bộ <task_context>, DoD cond_rooms_addressed,
đa mệnh lệnh, clarification_node và mở rộng _evidence_distances trên r.title/r.address."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

AI_AGENT_DIR = Path(__file__).resolve().parents[1]
if str(AI_AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AI_AGENT_DIR))

from domain.enums import RoomType
from domain.schemas import RoomItem, UserPreferenceState
from graph.nodes.advisory import make_advisory_node
from graph.nodes.clarification import ClarifyReply, make_clarification_node
from graph.tracing import TraceStore
from intelligence.payload_builder import build_decision_task_context
from prompts.decision_prompt import DECISION_RULES, build_zero_result_user_prompt
from safety.dod_verifier import _has_false_denial_claim, derive_dod_spec, verify_dod
from safety.grounding import verify_answer_grounding
from tests.e2e_helpers import SKILL, FakeAgent, FakeLLM, Harness, agent_reply, nlu


def _make_rooms(count: int, *, start_rank: int = 1) -> list[dict]:
    items = []
    for offset in range(count):
        rank = start_rank + offset
        items.append(
            {
                "listing": {
                    "id": f"nhatot_{1000 + rank}",
                    "title": f"Phòng trọ tiện nghi khu vực số {rank}",
                    "price_vnd": 2_000_000 + (rank % 5) * 200_000,
                    "area_m2": 20.0 + (rank % 4) * 2.0,
                    "address_raw": f"{rank} Đường Tô Ký, Quận 12, TP.HCM",
                    "lat": 10.871,
                    "lng": 106.801,
                    "main_image": f"https://example.com/{rank}.jpg",
                    "images": [f"https://example.com/{rank}.jpg"],
                    "url": f"https://example.com/r/{rank}",
                    "room_type": "ROOM",
                    "concept_scores": {"aircon": 0.9, "free_hours": 0.9},
                },
                "match_score": 0.85 - offset * 0.01,
                "explain_match": {"top_factors": [{"name": "location"}]},
            }
        )
    return items


# ===========================================================================
# 1) HAPPY PATH & TÁI HIỆN 3 TRACE LỖI THỰC TẾ (Context-Gap + DoD Retry)
# ===========================================================================

def test_quang_trung_new_search_injects_task_context_and_verifier_retries_false_denial():
    """Tái hiện run_270752af5ed9: LLM hiểu nhầm 'thôi bỏ qua tìm gần CVPM Quang Trung đi'
    -> verify_node bắt FAIL cond_rooms_addressed, kích hoạt retry và trả đúng danh sách phòng."""
    bad_reply = (
        "Chào bạn, mình đã ghi nhận việc bạn muốn thay đổi tiêu chí và tạm dừng tìm kiếm "
        "quanh khu vực Công viên phần mềm Quang Trung. Bạn có muốn chuyển sang khu vực khác không?"
    )
    good_reply = (
        "Chào bạn, mình đã tìm được 5 phòng quanh Công viên phần mềm Quang Trung:\n\n"
        "- **Top 1**: Phòng trọ tiện nghi khu vực số 1 — **2.2 triệu/tháng** (22 m²)\n"
        "- **Top 2**: Phòng trọ tiện nghi khu vực số 2 — **2.4 triệu/tháng** (24 m²)"
    )
    agent = FakeAgent(agent_reply(bad_reply), agent_reply(good_reply))
    llm = FakeLLM().on(
        "TurnAnalysis",
        nlu("new_search", location_text="Công viên phần mềm Quang Trung", location_kind="place", max_price=4_000_000),
    )
    h = Harness(llm, _make_rooms(5), agent=agent, constrained_generation=False)
    res = h.turn("thôi bỏ qua tìm ở gần công viên phần mềm quang trung đi")

    assert len(agent.inputs) == 2
    first_query_msg = agent.inputs[0]["messages"][-1].content
    assert "<task_context>" in first_query_msg
    assert "KHÔNG hiểu nhầm các cụm chuyển hướng" in first_query_msg
    assert "<criteria>" in agent.inputs[0]["messages"][0].content

    retry_query_msg = agent.inputs[1]["messages"][-1].content
    assert "<previous_attempt_issues>" in retry_query_msg
    assert "tạm dừng tìm kiếm" in retry_query_msg.lower() or "tam dung tim kiem" in retry_query_msg.lower()

    assert res.text_reply == good_reply
    assert res.grounding_report.is_grounded is True
    assert res.grounding_report.answer_retries == 1
    assert len(res.rooms) == 5
    assert "task_context" in DECISION_RULES


def test_quang_trung_falls_back_to_template_after_max_retries():
    """Nếu LLM vẫn tự phủ nhận quá max_answer_retries, verify_node fallback sang template_reply đủ 5 phòng."""
    bad_reply = (
        "Chào bạn, mình tạm dừng tìm kiếm quanh khu vực Công viên phần mềm Quang Trung "
        "theo yêu cầu của bạn nhé."
    )
    agent = FakeAgent(agent_reply(bad_reply), agent_reply(bad_reply), agent_reply(bad_reply))
    llm = FakeLLM().on(
        "TurnAnalysis",
        nlu("new_search", location_text="Công viên phần mềm Quang Trung", location_kind="place", max_price=4_000_000),
    )
    h = Harness(llm, _make_rooms(5), agent=agent, constrained_generation=False)
    res = h.turn("thôi bỏ qua tìm ở gần công viên phần mềm quang trung đi")

    assert res.grounding_report.fallback_template_used is True
    assert "Top 1" in res.text_reply
    assert "2.2 triệu/tháng" in res.text_reply
    assert res.grounding_report.is_grounded is True


@pytest.mark.parametrize(
    "target_page,expected_range,bad_text,good_text",
    [
        (
            3,
            "Top 11–15",
            "Chào bạn, hiện tại hệ thống chỉ có sẵn trang này. Mình chưa thể chuyển sang trang 3 trực tiếp được, nhưng bạn xem Top 11 nhé.",
            "Đây là **Trang 3/4** gồm các phòng **Top 11–15**:\n- **Top 11**: giá **2.2 triệu/tháng**\n- **Top 12**: giá **2.4 triệu/tháng**",
        ),
        (
            4,
            "Top 16–20",
            "Chào bạn, hiện tại hệ thống chưa có dữ liệu danh sách cho trang 4 bạn yêu cầu.",
            "Đây là **Trang 4/4** gồm các phòng **Top 16–20**:\n- **Top 16**: giá **2.2 triệu/tháng**\n- **Top 17**: giá **2.4 triệu/tháng**",
        ),
    ],
)
def test_page_navigation_task_context_and_false_denial_retry(target_page, expected_range, bad_text, good_text):
    """Tái hiện run_b9c7456e3e00 (page 3) & run_edc640142516 (page 4)."""
    first_search_reply = (
        "Mình tìm thấy 5 lựa chọn đầu tiên:\n"
        "- **Top 1**: Phòng trọ tiện nghi khu vực số 1 — **2.2 triệu/tháng**\n"
        "- **Top 2**: Phòng trọ tiện nghi khu vực số 2 — **2.4 triệu/tháng**"
    )
    agent = FakeAgent(agent_reply(first_search_reply), agent_reply(bad_text), agent_reply(good_text))
    llm = FakeLLM().on(
        "TurnAnalysis",
        nlu("new_search", location_text="UIT", location_kind="place", max_price=4_000_000),
        nlu("page_navigation").model_copy(update={"page_action": "goto", "target_page": target_page}),
    )
    h = Harness(llm, _make_rooms(20), agent=agent, constrained_generation=False)
    h.turn("tìm phòng gần UIT dưới 4tr")

    res = h.turn(f"di chuyển tới page {target_page} đi")
    nav_prompt = agent.inputs[1]["messages"][-1].content
    assert "<task_context>" in nav_prompt
    assert f"Trang {target_page}/4" in nav_prompt
    assert expected_range in nav_prompt
    assert "KHÔNG nói chưa có dữ liệu trang" in nav_prompt

    assert res.text_reply == good_text
    assert res.grounding_report.is_grounded is True
    assert res.grounding_report.answer_retries == 1
    assert len(h.search_calls) == 1  # không gọi lại search_rooms


# ===========================================================================
# 2) BOUNDARY & EDGE CASES (Không gây False Positive & bắt đúng omission)
# ===========================================================================

def test_dod_rooms_addressed_boundary_and_no_false_positives():
    room = RoomItem(
        id="nhatot_99",
        rank=1,
        title="Studio cao cấp Ban Công Lớn",
        price="3.5 triệu/tháng",
        priceNum=3_500_000,
        area_m2=28.0,
        room_type=RoomType.STUDIO,
        address="Bình Thạnh",
        distance="1.0 km",
    )

    # Nhắc phòng nhưng không nêu "Top 1" (chỉ nêu giá/từ khóa tiêu đề) -> vẫn PASS
    spec_search = derive_dod_spec("new_search", user_message="Tìm studio Bình Thạnh")
    ok_rep = verify_dod(
        spec_search,
        candidate_answer="Mình gợi ý căn Studio cao cấp có ban công lớn, giá 3.5 triệu/tháng tại Bình Thạnh.",
        direct_system_state={"rooms": [room]},
        trace_spans=[{"type": "tool_finished", "tool": "search_rooms", "status": "ok", "args": {"query": "studio"}}],
    )
    assert ok_rep.passed is True

    # Câu trả lời chỉ nói chung chung không nhắc phòng nào -> FAIL cond_rooms_addressed
    omit_rep = verify_dod(
        spec_search,
        candidate_answer="Mình đã nhận được yêu cầu tìm phòng của bạn rồi nhé, bạn cần thêm tiêu chí gì cứ nhắn mình!",
        direct_system_state={"rooms": [room]},
        trace_spans=[{"type": "tool_finished", "tool": "search_rooms", "status": "ok", "args": {"query": "studio"}}],
    )
    assert omit_rep.passed is False
    assert any(f["condition_id"] == "cond_rooms_addressed" for f in omit_rep.failures)

    # Không áp dụng cond_rooms_addressed cho room_followup, skill_advice, hoặc nhánh 0 phòng
    assert not any(c.condition_id == "cond_rooms_addressed" for c in derive_dod_spec("room_followup").conditions)
    assert not any(c.condition_id == "cond_rooms_addressed" for c in derive_dod_spec("skill_advice", matched_skill="rental-contract-advisor").conditions)

    zero_rep = verify_dod(
        spec_search,
        candidate_answer="Hiện chưa tìm thấy phòng nào khớp 100% tiêu chí của bạn.",
        direct_system_state={"rooms": []},
        trace_spans=[{"type": "tool_finished", "tool": "search_rooms", "status": "ok", "args": {"query": "studio"}}],
    )
    zero_cond = next(c for c in zero_rep.conditions if c.condition_id == "cond_rooms_addressed")
    assert zero_cond.passed is None

    # Helper _has_false_denial_claim
    assert _has_false_denial_claim("Mình chưa thể chuyển sang trang 3", is_page_nav=True) is not None
    assert _has_false_denial_claim("Mình chưa thể chuyển sang trang 3", is_page_nav=False) is None
    assert _has_false_denial_claim("Mình tạm dừng tìm kiếm ở khu vực này", is_page_nav=False) is not None


def test_zero_result_prompt_confirms_search_executed_on_pivot():
    prompt = build_zero_result_user_prompt(
        user_message="thôi bỏ qua tìm quận 1 dưới 1 triệu đi",
        loc="Quận 1",
        max_price=1_000_000,
        amenities_desc="Không yêu cầu",
        market_str="Giá sàn: 3.5 triệu",
        neighbor_bullets="",
        intent="new_search",
        weight_explanations=["đã quay lại tiêu chí lượt chat thứ 1"],
    )
    assert "ĐÃ thực thi tìm kiếm theo đúng tiêu chí hiện tại" in prompt
    assert "đã quay lại tiêu chí lượt chat thứ 1" in prompt


# ===========================================================================
# 3) ĐA MỆNH LỆNH & CLARIFICATION_NODE (Phạm vi bước tách biệt rõ ràng)
# ===========================================================================

def test_multi_intent_task_context_for_decision_and_advisory():
    room = RoomItem(id="r1", rank=1, title="Phòng UIT", price="3 triệu/tháng", priceNum=3_000_000, address="Thủ Đức")

    ctx_search_adv = build_decision_task_context(
        intent="new_search",
        rooms=[room],
        current_task="search",
        pending_tasks=["advisory"],
    )
    assert ctx_search_adv and "tư vấn cẩm nang/giá thị trường do bước riêng xử lý" in ctx_search_adv

    ctx_followup = build_decision_task_context(
        intent="room_followup",
        rooms=[room],
        is_followup=True,
        current_task="followup",
        pending_tasks=["search"],
    )
    assert ctx_followup and "chỉ giải đáp câu hỏi về phòng đang tham chiếu" in ctx_followup

    # advisory_node khi còn pending_tasks phải chèn <task_context> trước <user_message>
    captured_inputs = []

    class _CapturingLLM:
        def invoke(self, msgs):
            captured_inputs.append(msgs)
            return "💡 **Homigo AI - Tư vấn:** Khi ký hợp đồng thuê trọ bạn nên kiểm tra kỹ tiền cọc, điện nước và thời hạn báo trước."

    from graph.deps import Deps
    from core.session_store import SessionStore

    deps = Deps(
        sessions=SessionStore(),
        get_llm=lambda temperature=0.3: _CapturingLLM(),
        base_prompt="Base",
        decision_system_prompt="Decision",
        search_rooms=lambda _args: {"ok": True, "data": []},
        geocode=lambda _q, _hint=None: None,
        admin_lookup=lambda _q, _hint=None: None,
        skills=lambda: {"rental-contract-advisor": SKILL},
        consult_skill=lambda slug, q: {"ok": True, "instructions": "Checklist hợp đồng", "references": {}},
    )
    node = make_advisory_node(deps)
    node(
        {
            "session_id": "s_adv_multi",
            "user_message": "Tư vấn hợp đồng cọc và tìm phòng gần UIT dưới 4tr",
            "matched_skill": "rental-contract-advisor",
            "matched_skills": ["rental-contract-advisor"],
            "current_task": "advisory",
            "pending_tasks": ["search"],
        }
    )
    human_msg = captured_inputs[0][-1][1]
    assert "<task_context>" in human_msg
    assert "KHÔNG nói chưa tìm được phòng" in human_msg
    assert human_msg.index("<task_context>") < human_msg.index("<user_message>")


@pytest.mark.parametrize(
    "intent,pref,expected_snippet",
    [
        (
            "new_search",
            UserPreferenceState(max_price=3_000_000),
            "CHƯA cung cấp khu vực/địa danh cụ thể",
        ),
        (
            "room_followup",
            UserPreferenceState(),
            "CHƯA có danh sách phòng nào được đề xuất",
        ),
        (
            "smalltalk",
            UserPreferenceState(),
            "KHÔNG tự hỏi kiểu 'bạn muốn tìm ở khu vực nào?'",
        ),
    ],
)
def test_clarification_node_branches_by_intent(intent, pref, expected_snippet):
    captured = []

    class _SpyClarifyLLM:
        def with_structured_output(self, _schema):
            return self

        def invoke(self, msgs):
            captured.append(msgs)
            return ClarifyReply(text="Mình hỗ trợ bạn ngay nhé! Bạn vui lòng chia sẻ thêm thông tin.", suggestions=[])

    from graph.deps import Deps
    from core.session_store import SessionStore

    deps = Deps(
        sessions=SessionStore(),
        get_llm=lambda temperature=0.3: _SpyClarifyLLM(),
        base_prompt="Base",
        decision_system_prompt="Decision",
        search_rooms=lambda _args: {"ok": True, "data": []},
        geocode=lambda _q, _hint=None: None,
        admin_lookup=lambda _q, _hint=None: None,
        consult_skill=lambda _slug, _q: {"ok": False},
        skills=lambda: {},
    )
    node = make_clarification_node(deps)
    node(
        {
            "session_id": f"s_clar_{intent}",
            "intent": intent,
            "user_message": "Tin nhắn thử",
            "preferences": pref,
        }
    )
    assert expected_snippet in captured[0][1][1]


# ===========================================================================
# 4) GROUNDING: _evidence_distances ĐỐI CHIẾU r.title / r.address / max_distance_km
# ===========================================================================

def test_evidence_distances_accepts_title_address_and_pref_radius_but_rejects_hallucination():
    """Sửa lỗi ở run_9a1306ec21d4 ('3KM' trong title) và run_e65a670b9115 ('50m' trong title)."""
    rooms = [
        RoomItem(
            id="nhatot_tdt",
            rank=1,
            title="Phòng trọ gác lửng sạch đẹp, sẵn máy lạnh cách trường ĐH TĐT 3KM",
            price="3 triệu/tháng",
            priceNum=3_000_000,
            area_m2=16.0,
            address="Quận 7, TP.HCM",
            distance="1.1 km",
        ),
        RoomItem(
            id="nhatot_50m",
            rank=2,
            title="Phòng mới hẻm ô tô cách mặt tiền 50m đầy đủ nội thất",
            price="2.8 triệu/tháng",
            priceNum=2_800_000,
            area_m2=20.0,
            address="Đường số 10 cách ngã tư 400m, Thủ Đức",
            distance="920m",
        ),
    ]
    pref = UserPreferenceState(max_distance_km=5.0)

    # Khớp khoảng cách từ title ('3KM', '50m'), address ('400m'), distance ('1.1 km'), max_distance_km ('5 km')
    ok_res = verify_answer_grounding(
        "Top 1 có tiêu đề cách trường ĐH TĐT 3KM (thực tế cách điểm mốc 1.1 km). "
        "Top 2 ghi cách mặt tiền 50m, trên tuyến đường cách ngã tư 400m (lọc trong bán kính 5 km).",
        rooms,
        pref,
    )
    assert ok_res.is_grounded is True, f"Kỳ vọng pass nhưng lỗi: {ok_res.issues}"

    # Bịa đặt khoảng cách không xuất hiện ở bất kỳ trường nào -> vẫn FAIL
    bad_res = verify_answer_grounding(
        "Top 1 chỉ cách bến xe 750m thôi.",
        rooms,
        pref,
    )
    assert bad_res.is_grounded is False
    assert any("Khoảng cách không khớp" in iss and "750m" in iss for iss in bad_res.issues)
