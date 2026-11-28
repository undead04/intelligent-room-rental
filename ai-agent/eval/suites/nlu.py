from __future__ import annotations

import contextlib
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Iterator, Optional

from domain.schemas import UserPreferenceState
from eval.datasets.nlu import CASES
from eval.metrics import rate, wrap_pacing_llm
from intelligence.nlu import PreferencePatch, Priorities, TurnAnalysis, analyze_turn
from utils.text import norm_key

Analyzer = Callable[[dict], Optional[TurnAnalysis]]

SKILL_MD = """---
name: Rental Contract Advisor
description: Tư vấn hợp đồng thuê trọ, tiền cọc, hoàn cọc, quyền lợi người thuê
triggers: [hợp đồng, đặt cọc, hoàn cọc, giữ cọc, cọc]
---
x
"""

MARKET_PRICE_SKILL_MD = """---
name: market-price-advisor
description: Kỹ năng tra cứu thống kê giá phòng trọ thực tế (giá trung bình, thấp nhất, cao nhất) theo quận/huyện hoặc tỉnh/thành phố.
triggers: [giá trung bình, mặt bằng giá, giá thuê trung bình, thống kê giá]
---
x
"""


def _pref(ctx: dict) -> UserPreferenceState:
    return UserPreferenceState(location_text=ctx.get("location_text"), max_price=ctx.get("max_price"), amenities=ctx.get("amenities") or [])


@contextlib.contextmanager
def eval_skills() -> Iterator[dict]:
    """Bộ skill cố định (hợp đồng + mặt bằng giá) để kiểm thử NLU."""
    from skills import skills_discovery as sd

    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "rental-contract-advisor").mkdir()
        (Path(d) / "rental-contract-advisor" / "SKILL.md").write_text(SKILL_MD, encoding="utf-8")
        (Path(d) / "market-price-advisor").mkdir()
        (Path(d) / "market-price-advisor" / "SKILL.md").write_text(MARKET_PRICE_SKILL_MD, encoding="utf-8")
        old = sd.SKILL_DIRS
        sd.SKILL_DIRS = [Path(d)]
        sd.clear_cache()
        try:
            yield sd.discover_housing_skills()
        finally:
            sd.SKILL_DIRS = old
            sd.clear_cache()


def llm_analyzer(model: Any, skills: dict) -> Analyzer:
    def run(c: dict) -> Optional[TurnAnalysis]:
        ctx = c["ctx"]
        n = ctx.get("n_rooms", 0)
        brief = "; ".join(f"Top {i}: Phòng {i}" for i in range(1, n + 1))
        return analyze_turn(
            model,
            c["text"],
            _pref(ctx),
            rooms_brief=brief,
            n_rooms=n,
            skills=skills,
            page_info=ctx.get("page_info", ""),
            pending_location=ctx.get("pending_location", ""),
        )
    return run


def oracle_analyzer() -> Analyzer:
    """Trả đúng kỳ vọng: chỉ dùng để kiểm chứng bộ đo evaluate()."""
    def run(c: dict) -> TurnAnalysis:
        e = c["expect"]
        intent = e.get("intent", "new_search")
        intent = sorted(intent)[0] if isinstance(intent, (set, frozenset)) else intent
        patch = PreferencePatch(
            location_text=e.get("location"),
            location_kind=e.get("location_kind"),
            location_is_vague=bool(e.get("vague")),
            vague_category=e.get("vague_category"),
            location_region=e.get("vague_region"),
            min_price=e.get("min_price"),
            max_price=e.get("max_price"),
            min_area=e.get("min_area"),
            max_area=e.get("max_area"),
            allowed_room_types=list(e.get("allowed_room_types", [])),
            excluded_room_types=list(e.get("excluded_room_types", [])),
            amenities_add=list(e.get("amenities_add", [])),
            amenities_remove=list(e.get("amenities_remove", [])),
            clear=list(e.get("clear", [])),
        )
        return TurnAnalysis(
            intent=intent,
            skill_slug=e.get("skill"),
            referenced_room_rank=e.get("rank"),
            is_multi_intent=bool(e.get("is_multi_intent", False)),
            task_order=list(e.get("task_order", [])),
            page_action=e.get("page_action"),
            target_page=e.get("target_page"),
            revert_mode=e.get("revert_mode"),
            revert_turn=e.get("revert_turn"),
            is_location_pivot=bool(e.get("is_location_pivot", False)),
            followup_current_page_first=bool(e.get("followup_current_page_first", False)),
            needs_budget_clarification=bool(e.get("needs_budget_clarification", False)),
            patch=patch,
            priorities=Priorities(**e.get("priorities", {})),
        )
    return run


def _flat(a: TurnAnalysis) -> dict[str, Any]:
    p = a.patch
    return {
        "intent": a.intent,
        "max_price": p.max_price,
        "min_price": p.min_price,
        "min_area": p.min_area,
        "max_area": p.max_area,
        "location": norm_key(p.location_text),
        "location_kind": p.location_kind,
        "vague": p.location_is_vague,
        "vague_category": norm_key(p.vague_category),
        "vague_region": norm_key(p.location_region),
        "allowed_room_types": {r.value for r in p.allowed_room_types},
        "excluded_room_types": {r.value for r in p.excluded_room_types},
        "amenities_add": {x.value for x in p.amenities_add},
        "amenities_remove": {x.value for x in p.amenities_remove},
        "clear": set(p.clear),
        "skill": a.skill_slug,
        "rank": a.referenced_room_rank,
        "is_multi_intent": a.is_multi_intent,
        "task_order": list(a.task_order),
        "page_action": a.page_action,
        "target_page": a.target_page,
        "revert_mode": a.revert_mode,
        "revert_turn": a.revert_turn,
        "is_location_pivot": a.is_location_pivot,
        "followup_current_page_first": a.followup_current_page_first,
        "needs_budget_clarification": a.needs_budget_clarification,
        "priorities": {k: v for k, v in a.priorities.model_dump().items() if v is not None},
    }


def _match(field: str, expected: Any, got: Any) -> bool:
    if field == "intent":
        return got in expected if isinstance(expected, (set, frozenset, list)) else got == expected
    if field in ("location", "vague_category", "vague_region"):
        return norm_key(expected) in (got or "")
    if field == "vague":
        return bool(got) == bool(expected)
    if field == "priorities":
        return all((got.get(k) in ("high", "very_high")) if v == "high" else got.get(k) == v for k, v in expected.items())
    return got == expected


def evaluate(analyzer: Analyzer, cases: Optional[list[dict]] = None) -> dict:
    cases = cases or CASES
    per_field: dict[str, list[bool]] = defaultdict(list)
    failures, exact, none_count = [], 0, 0
    for c in cases:
        a = analyzer(c)
        if a is None:
            none_count += 1
            for f in c["expect"]:
                per_field[f].append(False)
            failures.append({"text": c["text"], "error": "analyzer trả None (LLM lỗi?)"})
            continue
        got = _flat(a)
        ok_all = True
        for f, exp in c["expect"].items():
            ok = _match(f, exp, got.get(f))
            per_field[f].append(ok)
            if not ok:
                ok_all = False
                failures.append({
                    "text": c["text"],
                    "field": f,
                    "expected": exp if not isinstance(exp, set) else sorted(exp),
                    "got": got.get(f) if not isinstance(got.get(f), set) else sorted(got[f]),
                })
        exact += ok_all
    return {
        "n_cases": len(cases),
        "exact_match": rate(exact, len(cases)),
        "none_results": none_count,
        "per_field": {f: rate(sum(v), len(v)) for f, v in sorted(per_field.items())},
        "failures": failures,
    }


def run_llm(model: Any, pacing: float = 0.0) -> dict:
    paced = wrap_pacing_llm(model, pacing)
    with eval_skills() as skills:
        return evaluate(llm_analyzer(paced, skills))
