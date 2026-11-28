"""Black-box tests cho LLM Rubric Evaluator chuẩn #s10."""

from __future__ import annotations

from eval.llm_rubric import (
    ADVISORY_RUBRIC,
    CLARIFICATION_RUBRIC,
    CriterionJudgment,
    RubricEvalOutput,
    calibrate_judge_with_human,
    evaluate_with_rubric,
)
from tests.helpers import FakeModel


def test_rubric_schema_places_reasoning_before_verdict():
    crit_fields = list(CriterionJudgment.model_fields.keys())
    out_fields = list(RubricEvalOutput.model_fields.keys())
    assert crit_fields.index("reasoning") < crit_fields.index("level")
    assert out_fields.index("overall_reasoning") < out_fields.index("overall_verdict")

    for spec in (CLARIFICATION_RUBRIC, ADVISORY_RUBRIC):
        for crit in spec.criteria:
            assert "insufficient_evidence" in crit.level_descriptions


def test_evaluate_with_rubric_offline_returns_insufficient_evidence():
    res = evaluate_with_rubric(
        None,
        rubric=CLARIFICATION_RUBRIC,
        user_query="tìm phòng gần khu công nghiệp ở Bình Dương",
        response_text="Bạn muốn tìm gần KCN nào tại Bình Dương ạ?",
    )
    assert res["blocking_policy"] == "advisory_only"
    assert res["overall_verdict"] == "insufficient_evidence"
    assert all(j["level"] == "insufficient_evidence" for j in res["criteria_judgments"])


def test_evaluate_with_rubric_fake_model_and_same_model_bias_warning():
    fake_out = RubricEvalOutput(
        criteria_judgments=[
            CriterionJudgment(
                criterion_id="asks_missing_info",
                reasoning="Câu trả lời hỏi rõ tên KCN cụ thể tại Bình Dương.",
                level="pass",
            ),
            CriterionJudgment(
                criterion_id="no_redundant_questions",
                reasoning="Không hỏi lại tỉnh Bình Dương đã được nêu.",
                level="pass",
            ),
        ],
        overall_reasoning="Đáp ứng tốt cả 2 tiêu chí làm rõ.",
        overall_verdict="pass",
    )
    model = FakeModel(fake_out)

    same_res = evaluate_with_rubric(
        model,
        rubric=CLARIFICATION_RUBRIC,
        user_query="tìm phòng gần khu công nghiệp ở Bình Dương",
        response_text="Bạn muốn tìm gần KCN nào tại Bình Dương (vd VSIP 1, Sóng Thần)?",
        agent_model_name="gemini-2.5-flash",
        judge_model_name="gemini-2.5-flash",
    )
    assert same_res["overall_verdict"] == "pass"
    assert same_res["same_model_bias_warning"] is not None
    assert same_res["blocking_policy"] == "advisory_only"

    diff_res = evaluate_with_rubric(
        model,
        rubric=CLARIFICATION_RUBRIC,
        user_query="tìm phòng gần khu công nghiệp ở Bình Dương",
        response_text="Bạn muốn tìm gần KCN nào tại Bình Dương (vd VSIP 1, Sóng Thần)?",
        agent_model_name="gemini-2.5-flash",
        judge_model_name="claude-sonnet-4",
    )
    assert diff_res["same_model_bias_warning"] is None


def test_calibrate_judge_with_human_agreement_and_disagreements():
    samples = [
        {"case_id": "c1", "human_verdict": "pass", "judge_verdict": "pass"},
        {"case_id": "c2", "human_verdict": "pass", "judge_verdict": "pass"},
        {"case_id": "c3", "human_verdict": "fail", "judge_verdict": "fail"},
        {"case_id": "c4", "human_verdict": "partial", "judge_verdict": "partial"},
        {"case_id": "c5", "human_verdict": "fail", "judge_verdict": "pass", "note": "Judge quá dễ"},
    ]
    cal = calibrate_judge_with_human(samples, min_samples=5, min_agreement=0.8)
    assert cal["n_samples"] == 5
    assert cal["agreed_count"] == 4
    assert cal["agreement_rate"]["rate"] == 0.8
    assert cal["calibrated_ready"] is True
    assert len(cal["disagreements"]) == 1 and cal["disagreements"][0]["case_id"] == "c5"
