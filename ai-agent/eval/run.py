"""CLI: python -m eval.run [all | guardrail | grounding | nlu | e2e | ablation | agent_eval | skills]

  all                      : chạy trọn bộ tích hợp (guardrail + grounding + agent_eval + skills; thêm --llm chạy cả nlu;
                             thêm --with-e2e / --with-ablation khi bật Backend + LLM thật)
  guardrail, grounding     : chạy ngay, tất định, không cần LLM/backend
  nlu                      : đo NLU bằng LLM thật (llm.get_llm(temperature=0.0)) khi truyền --llm
  e2e / ablation           : cần hệ thống thật (default_deps: backend + LLM); chạy kịch bản và so sánh các cấu hình
  agent_eval               : chạy Eval Set lặp k lần (pass^k), chấm Trajectory + DoD và kiểm định Regression (--baseline)
  skills                   : kiểm tra cấu trúc Skill, định tuyến, hành vi, Trajectory và Skill Regression (--baseline)
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

from core.config import LLM_NLU_TEMPERATURE
from core.llm import get_llm
from eval import report
from eval.datasets.agent_eval_set import AGENT_EVAL_CASES
from eval.datasets.scenarios import SCENARIOS
from eval.stability_and_regression import compare_regression, run_repeated_eval
from eval.suites import e2e, grounding, guardrail, location as location_suite, nlu, skills as skills_suite
from graph import default_deps

if sys.platform.startswith("win"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m eval.run")
    ap.add_argument(
        "suites",
        nargs="*",
        default=["guardrail", "grounding"],
        choices=["all", "guardrail", "grounding", "location", "nlu", "e2e", "ablation", "agent_eval", "skills"],
    )
    ap.add_argument("--llm", action="store_true", help="Chạy các bộ đo cần LLM thật (nlu, agent_eval, skills)")
    ap.add_argument("--with-e2e", action="store_true", help="Khi chạy 'all', bao gồm thêm kịch bản e2e trên hệ thống thật")
    ap.add_argument("--with-ablation", action="store_true", help="Khi chạy 'all', bao gồm thêm ablation study trên hệ thống thật")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="eval_results")
    ap.add_argument("--scenarios", default="", help="lọc kịch bản / case_id theo tên, phân tách bằng dấu phẩy")
    ap.add_argument("--k", type=int, default=3, help="số lần chạy lặp mỗi case cho agent_eval (pass^k)")
    ap.add_argument("--threshold", type=float, default=0.85, help="ngưỡng pass_all_k_rate công bố trước khi chạy agent_eval/skills")
    ap.add_argument("--baseline", default="", help="đường dẫn file results.json của baseline để chạy kiểm định Regression")
    ap.add_argument("--pacing", type=float, default=0.0, help="thời gian nghỉ (giây) giữa các LLM call để tránh 429 RPM")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.ERROR)

    selected: set[str] = set(args.suites)
    if "all" in selected:
        selected.discard("all")
        selected.update({"guardrail", "grounding", "location", "agent_eval", "skills"})
        if args.llm:
            selected.add("nlu")
        if args.with_e2e:
            selected.add("e2e")
        if args.with_ablation:
            selected.add("ablation")

    raw_base: Any = None
    if args.baseline:
        raw_base = json.loads(Path(args.baseline).read_text(encoding="utf-8"))

    results: dict[str, Any] = {}
    if "guardrail" in selected:
        results["guardrail"] = guardrail.run()
    if "grounding" in selected:
        results["grounding"] = grounding.run(args.seed)
    if "location" in selected:
        picked_ids = {s.strip() for s in args.scenarios.split(",") if s.strip()} if args.scenarios else set()
        results["location"] = location_suite.run(
            use_real_llm=args.llm,
            case_ids=picked_ids or None,
            pacing=args.pacing,
        )
    if "nlu" in selected:
        if args.llm:
            model = get_llm(temperature=LLM_NLU_TEMPERATURE)
            if model is None:
                print("Không có LLM (kiểm tra cấu hình) - bỏ qua NLU bằng LLM", file=sys.stderr)
            else:
                results["nlu"] = {"llm": nlu.run_llm(model, pacing=args.pacing)}
        else:
            print("Bộ đo NLU cần LLM thật (thêm --llm để chạy).", file=sys.stderr)
    if "e2e" in selected or "ablation" in selected:
        picked = [s for s in SCENARIOS if not args.scenarios or s.name in args.scenarios.split(",")]
        if "ablation" in selected:
            results["ablation"] = e2e.run_ablation(default_deps, picked, pacing=args.pacing)
        if "e2e" in selected:
            results["e2e"] = e2e.run_scenarios(default_deps, picked, pacing=args.pacing)
    if "agent_eval" in selected:
        picked_ids = {s.strip() for s in args.scenarios.split(",") if s.strip()} if args.scenarios else set()
        picked_cases = [c for c in AGENT_EVAL_CASES if not picked_ids or c.case_id in picked_ids]
        results["agent_eval"] = run_repeated_eval(
            picked_cases,
            k=args.k,
            pass_threshold=args.threshold,
            use_real_llm=args.llm,
            pacing=args.pacing,
        )
        if isinstance(raw_base, dict) and ("agent_eval" in raw_base or ("cases" in raw_base and "structure_check" not in raw_base)):
            base_eval = raw_base["agent_eval"] if "agent_eval" in raw_base else raw_base
            results["regression"] = compare_regression(base_eval, results["agent_eval"], pass_threshold=args.threshold)
    if "skills" in selected:
        picked_ids = {s.strip() for s in args.scenarios.split(",") if s.strip()} if args.scenarios else set()
        results["skills"] = skills_suite.run(use_real_llm=args.llm, case_ids=picked_ids or None, pacing=args.pacing)
        if isinstance(raw_base, dict) and ("skills" in raw_base or ("structure_check" in raw_base and "agent_eval" not in raw_base)):
            base_skills = raw_base["skills"] if "skills" in raw_base else raw_base
            results["skill_regression"] = skills_suite.compare_skill_regression(
                base_skills,
                results["skills"],
                pass_threshold=args.threshold,
            )
    j, m = report.save(results, args.out)
    print(f"Đã ghi {j} và {m}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
