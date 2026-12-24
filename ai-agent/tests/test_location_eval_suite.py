"""Unit test cho bộ đánh giá location mới (pipeline deterministic + report + CLI)."""

from __future__ import annotations

import json
from pathlib import Path

from eval import report
from eval.datasets.location import (
    LOCATION_PIPELINE_CASES,
    location_dataset_digest,
)
from eval.run import main as eval_main
from eval.suites import location as location_suite


def test_location_suite_pipeline_all_pass():
    res = location_suite.run(use_real_llm=False)
    assert res["mode"] == "pipeline_only"
    assert res["n_cases"] == len(LOCATION_PIPELINE_CASES)
    assert res["summary"]["overall_pass_rate"]["rate"] == 1.0
    assert res["summary"]["pipeline_pass_rate"]["rate"] == 1.0
    expected_categories = {
        "admin_resolution",
        "place_and_retry",
        "corridor_multi_anchor",
        "road_distance_two_stage",
        "grounding_with_road_distance",
        "location_state_and_pivot",
    }
    assert expected_categories.issubset(set(res["by_category"].keys()))
    assert location_dataset_digest() == res["dataset_digest"]


def test_location_report_and_cli(tmp_path: Path):
    res = location_suite.run(use_real_llm=False)
    md = report.location_md(res)
    assert "Location Evaluation" in md
    assert "corridor_multi_anchor" in md
    assert "road_distance_two_stage" in md

    full_md = report.build_report({"location": res})
    assert "1. Location Eval" in full_md

    out_dir = tmp_path / "loc_eval"
    exit_code = eval_main(["location", "--out", str(out_dir)])
    assert exit_code == 0
    results_json = out_dir / "results.json"
    report_md = out_dir / "report.md"
    assert results_json.is_file()
    assert report_md.is_file()
    parsed = json.loads(results_json.read_text(encoding="utf-8"))
    assert parsed["location"]["summary"]["overall_pass_rate"]["rate"] == 1.0
