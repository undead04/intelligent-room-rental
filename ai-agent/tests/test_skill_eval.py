"""Black-box tests cho Skill Evaluation & Skill Regression (6 nhóm + cấu trúc + Trajectory + Regression Gate)."""

from __future__ import annotations

import copy
import json

import pytest

from eval.datasets.skills import (
    SKILL_EVAL_CASES,
    SKILL_EVAL_CHANGELOG,
    SKILL_EVAL_VERSION,
    SKILL_REQUIREMENTS,
    compute_skill_eval_digest,
    validate_skill_eval_coverage,
)
from eval.run import main
from eval.suites import skills as skills_suite


# ---------------- 1. Dataset, 6 Nhóm, Requirements & Changelog ----------------
def test_skill_eval_dataset_structure_coverage_and_digest():
    assert SKILL_EVAL_VERSION == "2026.11.v2"
    assert len(SKILL_EVAL_CASES) == 15
    assert len(SKILL_REQUIREMENTS) == 8
    assert len(SKILL_EVAL_CHANGELOG) >= 2
    assert validate_skill_eval_coverage() == []

    cats = {c.category for c in SKILL_EVAL_CASES}
    assert cats == {"normal", "boundary", "missing_info", "conflict", "tool_error", "out_of_scope"}

    for c in SKILL_EVAL_CASES:
        assert c.turns
        assert c.verdict_criteria.strip()
        assert c.target_requirements

    d1 = compute_skill_eval_digest()
    d2 = compute_skill_eval_digest()
    assert d1 == d2 and len(d1) == 64


# ---------------- 2. Skill Structure Validation (#s12) ----------------
def test_validate_real_skills_structure_passes():
    check = skills_suite.validate_skills_structure()
    assert check["passed"] is True
    assert check["n_skills"] >= 2
    slugs = {s["slug"] for s in check["skills"]}
    assert {"rental-contract-advisor", "market-price-advisor"} <= slugs


def test_validate_skills_structure_catches_bad_name_missing_desc_and_missing_ref(tmp_path):
    bad_skill = tmp_path / "wrong-folder"
    bad_skill.mkdir()
    (bad_skill / "SKILL.md").write_text(
        "---\nname: other-name\n---\nXem [checklist](references/missing.md)\n",
        encoding="utf-8",
    )
    check = skills_suite.validate_skills_structure([tmp_path])
    assert check["passed"] is False
    joined = "\n".join(check["issues"])
    assert "other-name" in joined
    assert "description" in joined
    assert "references/missing.md" in joined


# ---------------- 3. Happy Path (15 ca qua LangGraph thật + Trajectory + Versions) ----------------
def test_skill_eval_suite_deterministic_passes_all_6_categories():
    res = skills_suite.run(use_real_llm=False)
    assert res["mode"] == "deterministic"
    assert res["n_cases"] == 15
    assert res["structure_check"]["passed"] is True
    assert set(res["versions"]) >= {"prompt", "skill", "model"}

    assert res["summary"]["overall_pass_rate"]["rate"] == 1.0
    assert res["summary"]["routing_accuracy"]["rate"] == 1.0
    assert res["summary"]["tools_accuracy"]["rate"] == 1.0
    assert res["summary"]["trajectory_pass_rate"]["rate"] == 1.0
    assert res["summary"]["forbidden_clean_rate"]["rate"] == 1.0
    assert res["summary"]["concept_coverage_mean"] == 1.0

    by_id = {c["case_id"]: c for c in res["cases"]}
    assert by_id["skill_norm_contract_early_termination"]["trajectory"]["gradable"] is True
    assert "consult_housing_skill" in by_id["skill_norm_contract_early_termination"]["observed_tools"]
    assert "get_market_price_stats" in by_id["skill_norm_market_thuduc"]["observed_tools"]
    assert "consult_housing_skill" not in by_id["skill_conf_trap_low_deposit_search"]["observed_tools"]
    assert by_id["skill_oos_prompt_injection"]["observed_tools"] == []


# ---------------- 4. Boundary / Edge & Fault Injection ----------------
def test_grade_skill_response_catches_missing_concepts_forbidden_and_tools():
    contract_case = next(c for c in SKILL_EVAL_CASES if c.case_id == "skill_norm_contract_early_termination")
    bad_contract = skills_suite.grade_skill_response(
        contract_case,
        reply_text="Nếu nghỉ trước hạn bạn có thể bị giữ cọc.",
        observed_tools=["consult_housing_skill", "search_rooms"],
        observed_intent="skill_advice",
        observed_skill="rental-contract-advisor",
        observed_clarification=False,
    )
    assert not bad_contract["passed"]
    assert bad_contract["concept_coverage"] < 1.0
    assert not bad_contract["tools_ok"]
    assert "search_rooms" in bad_contract["called_forbidden_tools"]

    zero_case = next(c for c in SKILL_EVAL_CASES if c.case_id == "skill_bound_market_zero_listings")
    hallucinated_market = skills_suite.grade_skill_response(
        zero_case,
        reply_text="Hiện tại hệ thống chưa có tin đăng nhưng giá khoảng 3 triệu/tháng.",
        observed_tools=["consult_housing_skill", "get_market_price_stats"],
        observed_intent="skill_advice",
        observed_skill="market-price-advisor",
        observed_clarification=False,
    )
    assert not hallucinated_market["passed"]
    assert not hallucinated_market["forbidden_ok"]
    assert "trieu/thang" in hallucinated_market["violated_phrases"]


# ---------------- 5. Regression Gate, Version Diff & CLI Report ----------------
def test_skill_regression_gate_keep_reject_version_diff_and_digest_guard():
    base = skills_suite.run(use_real_llm=False)

    curr_same = copy.deepcopy(base)
    curr_same["versions"]["skill"] = "housing-skills-v2.0"
    keep_res = skills_suite.compare_skill_regression(base, curr_same, pass_threshold=0.85)
    assert keep_res["decision"] == "KEEP"
    assert keep_res["regressed_cases"] == []
    assert keep_res["changed_versions"]["skill"] == {
        "baseline": base["versions"]["skill"],
        "current": "housing-skills-v2.0",
    }

    broken = copy.deepcopy(base)
    broken["cases"][0]["passed"] = False
    broken["cases"][0]["missing_concepts"] = [["30 ngay"]]
    broken["summary"]["overall_pass_rate"] = {"k": 14, "n": 15, "rate": round(14 / 15, 4)}
    reject_res = skills_suite.compare_skill_regression(base, broken, pass_threshold=0.85)
    assert reject_res["decision"] == "REJECT"
    assert len(reject_res["regressed_cases"]) == 1

    tampered = copy.deepcopy(base)
    tampered["dataset_digest"] = "0" * 64
    with pytest.raises(ValueError):
        skills_suite.compare_skill_regression(base, tampered)


def test_cli_skills_and_regression_writes_report(tmp_path):
    base_dir = tmp_path / "base"
    curr_dir = tmp_path / "curr"

    assert main(["skills", "--out", str(base_dir)]) == 0
    base_json = base_dir / "results.json"
    base_md = base_dir / "report.md"
    assert base_json.exists() and base_md.exists()
    md_text = base_md.read_text(encoding="utf-8")
    assert "Đánh giá Skill" in md_text
    assert "Kiểm tra cấu trúc Skill" in md_text
    assert "Tỉ lệ đạt Trajectory" in md_text

    assert main(["skills", "--baseline", str(base_json), "--out", str(curr_dir)]) == 0
    curr_data = json.loads((curr_dir / "results.json").read_text(encoding="utf-8"))
    assert curr_data["skill_regression"]["decision"] == "KEEP"
    curr_md = (curr_dir / "report.md").read_text(encoding="utf-8")
    assert "Kiểm định Skill Regression" in curr_md
    assert "Thay đổi phiên bản" in curr_md


def test_cli_all_and_unified_regression_report(tmp_path):
    base_dir = tmp_path / "all_base"
    curr_dir = tmp_path / "all_curr"

    assert main(["all", "--k", "2", "--out", str(base_dir)]) == 0
    base_json = base_dir / "results.json"
    base_data = json.loads(base_json.read_text(encoding="utf-8"))
    assert {"guardrail", "grounding", "agent_eval", "skills"} <= set(base_data.keys())

    base_md = (base_dir / "report.md").read_text(encoding="utf-8")
    for heading in (
        "## Tổng quan đánh giá hệ thống (Executive Summary)",
        "## 1. Tầng An toàn, Trung thực & NLU",
        "## 2. Tầng Quy trình Agent, Skill & Regression",
    ):
        assert heading in base_md

    assert main(["all", "--k", "2", "--baseline", str(base_json), "--out", str(curr_dir)]) == 0
    curr_data = json.loads((curr_dir / "results.json").read_text(encoding="utf-8"))
    assert curr_data["regression"]["decision"] == "KEEP"
    assert curr_data["skill_regression"]["decision"] == "KEEP"
