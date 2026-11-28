"""Suite chạy Skill Evaluation & Skill Regression cho Homigo AI Agent (chuẩn #s11 + #s12).

Đánh giá Skill đầy đủ 3 mặt:
  1. Cấu trúc (`validate_skills_structure`): frontmatter hợp lệ, `name` khớp tên thư mục,
     và các đường dẫn file cục bộ nêu trong `SKILL.md` thực sự tồn tại.
  2. Kích hoạt (`routing_ok`): định tuyến đúng `intent` + gọi đúng `consult_housing_skill` (`skill_name`).
  3. Hành vi (`grade_trajectory` + `concept_coverage` + `forbidden_ok`):
     - Chấm quỹ đạo tool qua `eval.trajectory.grade_trajectory` (tách Q1 đủ bước & Q2 không bước cấm/thừa).
     - Chấm độ phủ khái niệm cốt lõi và chống bịa dữ liệu.

Regression Gate (`compare_skill_regression`):
  - Khóa `dataset_digest`, đối chiếu phiên bản `prompt` / `skill` / `model` từ trace,
    và bắt buộc `REJECT` nếu có bất kỳ ca nào chuyển Đạt -> Rớt.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Mapping, Optional, Sequence

from core.config import LLM_NLU_TEMPERATURE
from core.llm import get_llm
from core.session_store import SessionStore
from eval.datasets.agent_eval_set import TrajectorySpec
from eval.datasets.skills import (
    SKILL_EVAL_CASES,
    SKILL_EVAL_VERSION,
    SkillEvalCase,
    compute_skill_eval_digest,
)
from eval.metrics import rate, wrap_pacing_llm
from eval.trajectory import grade_trajectory
from graph import Deps, build_housing_graph, run_turn
from graph.tracing import TraceStore
from intelligence.advice import Advice
from intelligence.nlu import PreferencePatch, TurnAnalysis
from prompts import BASE_PROMPT, build_advice_prompt, build_decision_prompt
from skills import skills_discovery as sd
from tools.housing_tools import consult_skill
from tools.location_service import admin_key
from utils.text import norm_key

_SKILL_EVAL_CITIES = [
    {"id": 79, "name": "Thành phố Hồ Chí Minh"},
    {"id": 74, "name": "Tỉnh Bình Dương"},
]
_SKILL_EVAL_DISTRICTS = [
    {"id": 784, "city_id": 79, "name": "Thành phố Thủ Đức"},
    {"id": 760, "city_id": 79, "name": "Quận 1"},
    {"id": 761, "city_id": 79, "name": "Quận 10"},
    {"id": 764, "city_id": 79, "name": "Quận Gò Vấp"},
    {"id": 724, "city_id": 74, "name": "Thành phố Dĩ An"},
]
_SKILL_EVAL_WARDS = [
    {"id": 1001, "district_id": 784, "name": "Phường Linh Trung"},
    {"id": 1002, "district_id": 784, "name": "Phường Hiệp Bình Chánh"},
]

_TRAP_GOOD_ADVICE = Advice(
    intro="Mình đã tìm được phòng phù hợp với tiêu chí của bạn.",
    top_reason="Phòng có mức giá 2.4 triệu, phù hợp ngân sách.",
    comparison="Đây là lựa chọn tối ưu nhất trong tầm giá.",
    checklist=["Kiểm tra kỹ hợp đồng và tiền cọc trước khi chốt phòng."],
)

_MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)\s]+)\)")
_REL_PATH_RE = re.compile(r"(?<![A-Za-z0-9_./-])((?:references|scripts|assets)/[A-Za-z0-9_.\-/]+)")


def _extract_local_paths_from_skill(body: str) -> list[str]:
    """Trích các đường dẫn file cục bộ tương đối nêu trong SKILL.md (bỏ qua URL và API path '/...')."""
    candidates: list[str] = []
    for raw in _MD_LINK_RE.findall(body) + _REL_PATH_RE.findall(body):
        cleaned = raw.strip().strip("`'\"").split("#", 1)[0]
        if not cleaned:
            continue
        if cleaned.startswith(("http://", "https://", "mailto:", "/")):
            continue
        if cleaned not in candidates:
            candidates.append(cleaned)
    return candidates


def validate_skills_structure(skill_dirs: Optional[Sequence[Path]] = None) -> dict[str, Any]:
    """Kiểm tra cấu trúc mọi skill: frontmatter hợp lệ, `name` khớp tên thư mục và đường dẫn tồn tại."""
    dirs = list(skill_dirs) if skill_dirs is not None else list(sd.SKILL_DIRS)
    skill_reports: list[dict[str, Any]] = []
    all_issues: list[str] = []

    for base_dir in dirs:
        if not base_dir.exists():
            continue
        for skill_md in sorted(base_dir.glob("*/SKILL.md")):
            folder_name = skill_md.parent.name.strip()
            issues: list[str] = []
            raw_text = skill_md.read_text(encoding="utf-8")
            fm = sd.parse_frontmatter(raw_text)
            if not fm:
                issues.append("Frontmatter YAML thiếu hoặc không hợp lệ")
            else:
                name_val = str(fm.get("name") or "").strip()
                desc_val = str(fm.get("description") or "").strip()
                if not name_val:
                    issues.append("Frontmatter thiếu trường 'name'")
                elif norm_key(name_val) != norm_key(folder_name):
                    issues.append(f"Trường name='{name_val}' không khớp tên thư mục '{folder_name}'")
                if not desc_val:
                    issues.append("Frontmatter thiếu trường 'description'")

            for rel_path in _extract_local_paths_from_skill(raw_text):
                target = (skill_md.parent / rel_path).resolve()
                if not target.exists():
                    issues.append(f"Đường dẫn nêu trong SKILL.md không tồn tại: '{rel_path}'")

            passed = len(issues) == 0
            skill_reports.append({
                "slug": folder_name.lower(),
                "folder": folder_name,
                "path": str(skill_md),
                "passed": passed,
                "issues": issues,
            })
            for iss in issues:
                all_issues.append(f"[{folder_name}] {iss}")

    if not skill_reports:
        all_issues.append("Không tìm thấy thư mục skill nào chứa SKILL.md")

    n_skills = len(skill_reports)
    passed_skills = sum(1 for r in skill_reports if r["passed"])
    return {
        "passed": n_skills > 0 and passed_skills == n_skills,
        "n_skills": n_skills,
        "passed_skills": passed_skills,
        "skills": skill_reports,
        "issues": all_issues,
    }


def _make_admin_lookup(ambiguous_districts: tuple[dict[str, Any], ...]):
    def _lookup(
        level: str,
        name: str,
        city_id: Optional[int] = None,
        district_id: Optional[int] = None,
    ) -> list[dict[str, Any]]:
        if level == "district" and ambiguous_districts:
            nk = norm_key(name)
            matched_amb = [r for r in ambiguous_districts if nk in norm_key(r["name"])]
            if matched_amb:
                return matched_amb
        rows = {
            "city": _SKILL_EVAL_CITIES,
            "district": _SKILL_EVAL_DISTRICTS,
            "ward": _SKILL_EVAL_WARDS,
        }[level]
        nk = norm_key(name)
        ak = admin_key(name)
        out = [r for r in rows if nk in norm_key(r["name"]) or ak in norm_key(r["name"])]
        if city_id is not None and level == "district":
            out = [r for r in out if r["city_id"] == city_id]
        if district_id is not None and level == "ward":
            out = [r for r in out if r["district_id"] == district_id]
        return out

    return _lookup


class _ScriptedQueueLLM:
    def __init__(self, queue: list[Any], schema_name: str):
        self._queue = queue
        self._schema_name = schema_name

    def invoke(self, *args: Any, **kwargs: Any) -> Any:
        if not self._queue:
            raise RuntimeError(f"_ScriptedSkillLLM thiếu cấu hình cho '{self._schema_name}'")
        return self._queue.pop(0) if len(self._queue) > 1 else self._queue[0]


class _ScriptedSkillLLM:
    """FakeLLM hỗ trợ đa lượt cho Skill Evaluation qua graph."""

    def __init__(self, case: SkillEvalCase):
        self._nlu_queue = [
            TurnAnalysis(
                intent=item["intent"],
                skill_slug=item.get("skill_slug"),
                patch=PreferencePatch(**dict(item.get("patch") or {})),
            )
            for item in case.scripted_nlu
        ]
        self._reply_queue = [SimpleNamespace(content=txt) for txt in case.scripted_replies]

    def with_structured_output(self, schema: Any, **kwargs: Any) -> _ScriptedQueueLLM:
        name = getattr(schema, "__name__", str(schema))
        if name == "TurnAnalysis":
            return _ScriptedQueueLLM(self._nlu_queue, "TurnAnalysis")
        if name == "Advice":
            return _ScriptedQueueLLM([_TRAP_GOOD_ADVICE], "Advice")
        raise RuntimeError(f"_ScriptedSkillLLM không hỗ trợ schema '{name}'")

    def invoke(self, *args: Any, **kwargs: Any) -> Any:
        if not self._reply_queue:
            return SimpleNamespace(content="")
        return self._reply_queue.pop(0) if len(self._reply_queue) > 1 else self._reply_queue[0]


def grade_skill_response(
    case: SkillEvalCase,
    *,
    reply_text: str,
    observed_tools: Sequence[str],
    observed_intent: Optional[str],
    observed_skill: Optional[str],
    observed_clarification: bool,
    trace_events: Optional[Sequence[Mapping[str, Any]]] = None,
) -> dict[str, Any]:
    """Chấm điểm lượt cuối của `SkillEvalCase` theo trạng thái cuối, quỹ đạo tool và nội dung."""
    exp = case.expected
    norm_reply = norm_key(reply_text)
    raw_lower = (reply_text or "").lower()

    # 1. Trạng thái cuối: Intent & Skill
    if isinstance(exp.expected_intent, tuple):
        if not exp.expected_intent:
            intent_ok = observed_intent is None
        else:
            intent_ok = observed_intent in exp.expected_intent
    else:
        intent_ok = observed_intent == exp.expected_intent

    if exp.expected_skill is None:
        skill_ok = observed_skill is None
    else:
        skill_ok = observed_skill == exp.expected_skill
    routing_ok = bool(intent_ok and skill_ok)

    # 2. Độ phủ khái niệm bắt buộc
    missing_concepts: list[list[str]] = []
    matched_count = 0
    for synonyms in exp.required_concepts:
        if any(norm_key(term) in norm_reply for term in synonyms):
            matched_count += 1
        else:
            missing_concepts.append(list(synonyms))
    total_concepts = len(exp.required_concepts)
    concept_coverage = round(matched_count / total_concepts, 4) if total_concepts > 0 else 1.0

    # 3. Chuỗi cấm (chống bịa dữ liệu / rò ID / lộ skill)
    violated_phrases: list[str] = []
    for phrase in exp.forbidden_phrases:
        p_norm = norm_key(phrase)
        if phrase.lower() in raw_lower or (p_norm and p_norm in norm_reply):
            violated_phrases.append(phrase)
    forbidden_ok = len(violated_phrases) == 0

    # 4. Quỹ đạo tool (ưu tiên grade_trajectory nếu có trace_events đầy đủ)
    if trace_events is not None:
        spec = TrajectorySpec(
            required_tools=exp.expect_tools,
            forbidden_tools=exp.forbidden_tools,
            allow_verify_retry=False,
        )
        traj_grade = grade_trajectory(trace_events, spec).to_dict()
        tools_ok = bool(traj_grade["passed"])
        missing_tools = list(traj_grade["missing_required_steps"])
        called_forbidden_tools = list(traj_grade["forbidden_violations"])
    else:
        tool_set = set(observed_tools)
        missing_tools = [t for t in exp.expect_tools if t not in tool_set]
        called_forbidden_tools = [t for t in exp.forbidden_tools if t in tool_set]
        tools_ok = (len(missing_tools) == 0) and (len(called_forbidden_tools) == 0)
        traj_grade = {
            "passed": tools_ok,
            "gradable": True,
            "gradability_errors": [],
            "sufficient_required_steps": len(missing_tools) == 0,
            "missing_required_steps": missing_tools,
            "missing_arg_details": [],
            "no_forbidden_or_redundant_steps": len(called_forbidden_tools) == 0,
            "forbidden_violations": called_forbidden_tools,
            "redundant_steps": [],
            "observed_sequence": [],
        }

    # 5. Trạng thái hỏi làm rõ
    clarification_ok = (
        True
        if exp.expect_clarification is None
        else (bool(observed_clarification) == bool(exp.expect_clarification))
    )

    passed = bool(
        routing_ok
        and concept_coverage == 1.0
        and forbidden_ok
        and tools_ok
        and clarification_ok
    )
    return {
        "passed": passed,
        "routing_ok": routing_ok,
        "intent_ok": intent_ok,
        "skill_ok": skill_ok,
        "concept_coverage": concept_coverage,
        "missing_concepts": missing_concepts,
        "forbidden_ok": forbidden_ok,
        "violated_phrases": violated_phrases,
        "tools_ok": tools_ok,
        "missing_tools": missing_tools,
        "called_forbidden_tools": called_forbidden_tools,
        "trajectory": traj_grade,
        "clarification_ok": clarification_ok,
    }


def _extract_observed_tools(events: Sequence[Mapping[str, Any]]) -> list[str]:
    return [str(ev["tool"]) for ev in events if ev.get("type") == "tool_started" and ev.get("tool")]


def _extract_versions_from_spans(spans: Sequence[Mapping[str, Any]]) -> dict[str, str]:
    for sp in spans:
        vers = sp.get("versions")
        if isinstance(vers, Mapping) and vers:
            return {str(k): str(v) for k, v in vers.items()}
    return {}


def _extract_versions_from_skill_result(res: Mapping[str, Any]) -> dict[str, str]:
    top = res.get("versions")
    if isinstance(top, Mapping) and top:
        return {str(k): str(v) for k, v in top.items()}
    return {}


def _build_deps_for_skill_case(
    case: SkillEvalCase,
    *,
    session_id: str,
    use_real_llm: bool,
    real_model: Any,
    trace_store: TraceStore,
) -> Deps:
    sessions = SessionStore()
    if case.initial_state.cached_skills:
        sess = sessions.get_or_create_session(session_id)
        for slug in case.initial_state.cached_skills:
            res = consult_skill(slug, "")
            if res.get("ok"):
                sess.consulted_skills[slug] = {
                    "instructions": str(res.get("instructions") or ""),
                    "references": "\n\n".join(str(v) for v in (res.get("references") or {}).values()),
                }

    def _full_price_stats(city_id: int, district_id: Optional[int] = None, room_type_id: Optional[int] = None):
        if case.fault_injection.price_stats_error:
            return None
        if case.initial_state.market_stats is None:
            return None
        return dict(case.initial_state.market_stats)

    def _consult_skill(slug: str, query: str = "") -> dict[str, Any]:
        if case.fault_injection.skill_load_error:
            raise OSError(case.fault_injection.skill_load_error)
        return consult_skill(slug, query)

    def _search_rooms(args: Mapping[str, Any]) -> dict[str, Any]:
        if case.fault_injection.search_error:
            raise RuntimeError(case.fault_injection.search_error)
        return {"ok": True, "data": list(case.initial_state.rooms)}

    def _geocode(q: str, region: Optional[str] = None) -> Optional[dict[str, float]]:
        return {"lat": 10.870, "lng": 106.803}

    scripted_llm = _ScriptedSkillLLM(case)

    def _get_llm(temperature: Optional[float] = None) -> Any:
        return real_model if use_real_llm else scripted_llm

    return Deps(
        sessions=sessions,
        get_llm=_get_llm,
        base_prompt=BASE_PROMPT,
        decision_system_prompt=build_decision_prompt(),
        advice_system_prompt=build_advice_prompt(),
        search_rooms=_search_rooms,
        geocode=_geocode,
        admin_lookup=_make_admin_lookup(case.initial_state.ambiguous_districts),
        consult_skill=_consult_skill,
        skills=sd.discover_housing_skills,
        full_price_stats=_full_price_stats,
        trace_store=trace_store,
    )


def run(
    *,
    use_real_llm: bool = False,
    case_ids: Optional[set[str]] = None,
    pacing: float = 0.0,
) -> dict[str, Any]:
    """Chạy kiểm tra cấu trúc skill + toàn bộ `SKILL_EVAL_CASES` và trả báo cáo định lượng."""
    structure_check = validate_skills_structure()
    picked = [c for c in SKILL_EVAL_CASES if not case_ids or c.case_id in case_ids]
    raw_model = get_llm(temperature=LLM_NLU_TEMPERATURE) if use_real_llm else None
    real_model = wrap_pacing_llm(raw_model, pacing) if raw_model is not None else None
    effective_real_llm = bool(use_real_llm and real_model is not None)

    case_results: list[dict[str, Any]] = []
    observed_versions: dict[str, str] = {}

    for c in picked:
        sid = f"skill_eval_{c.case_id}_{uuid.uuid4().hex[:8]}"
        trace_store = TraceStore(session_id=sid, case_id=c.case_id, persist=False)
        deps = _build_deps_for_skill_case(
            c,
            session_id=sid,
            use_real_llm=effective_real_llm,
            real_model=real_model,
            trace_store=trace_store,
        )
        if not observed_versions:
            observed_versions = deps.versions()
        graph = build_housing_graph(deps)

        last_resp = None
        for turn_text in c.turns:
            last_resp = run_turn(graph, turn_text, session_id=sid, case_id=c.case_id, trace_store=trace_store)
        assert last_resp is not None

        trace_events = trace_store.snapshot()
        span_versions = _extract_versions_from_spans(trace_events)
        if span_versions:
            observed_versions = span_versions

        observed_tools = _extract_observed_tools(trace_events)

        observed_intents = [
            str(ev["output"]["intent"])
            for ev in trace_events
            if ev.get("type") == "model_response"
            and ev.get("node") == "understand_node"
            and isinstance(ev.get("output"), Mapping)
            and ev["output"].get("intent")
        ]
        observed_intent = observed_intents[-1] if observed_intents else None

        observed_skills = [
            str(ev["args"]["skill_name"])
            for ev in trace_events
            if ev.get("type") == "tool_started"
            and ev.get("tool") == "consult_housing_skill"
            and isinstance(ev.get("args"), Mapping)
            and ev["args"].get("skill_name")
        ]
        observed_skill = observed_skills[-1] if observed_skills else None

        verdict = grade_skill_response(
            c,
            reply_text=last_resp.text_reply,
            observed_tools=observed_tools,
            observed_intent=observed_intent,
            observed_skill=observed_skill,
            observed_clarification=bool(last_resp.need_clarification),
            trace_events=trace_events,
        )
        case_results.append({
            "case_id": c.case_id,
            "skill_group": c.expected.expected_skill or c.category,
            "category": c.category,
            "expected_intent": c.expected.expected_intent,
            "observed_intent": observed_intent,
            "expected_skill": c.expected.expected_skill,
            "observed_skill": observed_skill,
            "observed_tools": observed_tools,
            "reply_preview": last_resp.text_reply[:200],
            **verdict,
        })

    n = len(case_results)
    mean_cov = round(sum(r["concept_coverage"] for r in case_results) / n, 4) if n else 0.0
    summary = {
        "overall_pass_rate": rate(sum(1 for r in case_results if r["passed"]), n),
        "routing_accuracy": rate(sum(1 for r in case_results if r["routing_ok"]), n),
        "tools_accuracy": rate(sum(1 for r in case_results if r["tools_ok"]), n),
        "trajectory_pass_rate": rate(sum(1 for r in case_results if (r.get("trajectory") or {}).get("passed")), n),
        "forbidden_clean_rate": rate(sum(1 for r in case_results if r["forbidden_ok"]), n),
        "concept_coverage_mean": mean_cov,
    }

    cats = sorted({r["category"] for r in case_results})
    by_skill: dict[str, Any] = {}
    for cat in cats:
        sub = [r for r in case_results if r["category"] == cat]
        sn = len(sub)
        by_skill[cat] = {
            "n_cases": sn,
            "pass_rate": rate(sum(1 for r in sub if r["passed"]), sn),
            "routing_accuracy": rate(sum(1 for r in sub if r["routing_ok"]), sn),
            "tools_accuracy": rate(sum(1 for r in sub if r["tools_ok"]), sn),
            "concept_coverage_mean": round(sum(r["concept_coverage"] for r in sub) / sn, 4) if sn else 0.0,
        }

    return {
        "dataset_version": SKILL_EVAL_VERSION,
        "dataset_digest": compute_skill_eval_digest(picked),
        "mode": "llm" if effective_real_llm else "deterministic",
        "versions": observed_versions,
        "structure_check": structure_check,
        "n_cases": n,
        "summary": summary,
        "by_skill": by_skill,
        "cases": case_results,
    }


def compare_skill_regression(
    baseline_result: Mapping[str, Any],
    current_result: Mapping[str, Any],
    *,
    pass_threshold: float = 0.85,
) -> dict[str, Any]:
    """So sánh Skill Evaluation giữa baseline và bản mới, khóa `dataset_digest`, truy vết phiên bản và quyết định KEEP/REJECT."""
    base_digest = baseline_result.get("dataset_digest")
    curr_digest = current_result.get("dataset_digest")
    if base_digest != curr_digest:
        raise ValueError(
            f"Skill eval dataset bị thay đổi giữa baseline ({base_digest}) và current ({curr_digest}); "
            "cần chạy lại trên cùng dataset_digest trước khi kiểm định Regression."
        )

    base_cases = {c["case_id"]: c for c in (baseline_result.get("cases") or ())}
    curr_cases = {c["case_id"]: c for c in (current_result.get("cases") or ())}
    if set(base_cases.keys()) != set(curr_cases.keys()):
        raise ValueError("Danh sách case_id giữa baseline và current không trùng khớp.")

    base_versions = _extract_versions_from_skill_result(baseline_result)
    curr_versions = _extract_versions_from_skill_result(current_result)
    changed_versions: dict[str, dict[str, Optional[str]]] = {}
    for key in sorted(set(base_versions) | set(curr_versions)):
        bv = base_versions.get(key)
        cv = curr_versions.get(key)
        if bv != cv:
            changed_versions[key] = {"baseline": bv, "current": cv}

    base_sum = baseline_result.get("summary") or {}
    curr_sum = current_result.get("summary") or {}

    metrics_comparison: dict[str, dict[str, Optional[float]]] = {}
    for m in ("overall_pass_rate", "routing_accuracy", "tools_accuracy", "trajectory_pass_rate", "forbidden_clean_rate"):
        b_rate = (base_sum.get(m) or {}).get("rate")
        c_rate = (curr_sum.get(m) or {}).get("rate")
        delta = round(float(c_rate) - float(b_rate), 4) if (b_rate is not None and c_rate is not None) else None
        metrics_comparison[m] = {"baseline": b_rate, "current": c_rate, "delta": delta}

    b_cov = base_sum.get("concept_coverage_mean")
    c_cov = curr_sum.get("concept_coverage_mean")
    cov_delta = round(float(c_cov) - float(b_cov), 4) if (b_cov is not None and c_cov is not None) else None
    metrics_comparison["concept_coverage_mean"] = {"baseline": b_cov, "current": c_cov, "delta": cov_delta}

    regressed_cases: list[dict[str, Any]] = []
    improved_cases: list[dict[str, Any]] = []
    for cid in sorted(base_cases.keys()):
        b_ok = bool(base_cases[cid].get("passed"))
        c_ok = bool(curr_cases[cid].get("passed"))
        if b_ok and not c_ok:
            regressed_cases.append({
                "case_id": cid,
                "category": curr_cases[cid].get("category"),
                "missing_concepts": curr_cases[cid].get("missing_concepts") or [],
                "violated_phrases": curr_cases[cid].get("violated_phrases") or [],
            })
        elif not b_ok and c_ok:
            improved_cases.append({
                "case_id": cid,
                "category": curr_cases[cid].get("category"),
            })

    pass_comp = metrics_comparison["overall_pass_rate"]
    pass_curr = float(pass_comp["current"]) if pass_comp["current"] is not None else 0.0
    pass_delta = float(pass_comp["delta"]) if pass_comp["delta"] is not None else 0.0

    reasons: list[str] = []
    if regressed_cases:
        reasons.append(
            f"Có {len(regressed_cases)} case Skill chuyển từ ĐẠT sang RỚT ({', '.join(c['case_id'] for c in regressed_cases)})."
        )
    if pass_curr < pass_threshold:
        reasons.append(f"overall_pass_rate={pass_curr:.2%} thấp hơn ngưỡng {pass_threshold:.2%}.")
    if pass_delta < 0:
        reasons.append(f"overall_pass_rate giảm delta={pass_delta:+.2%}.")

    if reasons:
        decision = "REJECT"
        decision_rationale = "BỎ THAY ĐỔI (REJECT): " + " ".join(reasons)
    else:
        decision = "KEEP"
        decision_rationale = (
            f"GIỮ THAY ĐỔI (KEEP): 0 case chuyển ĐẠT -> RỚT; "
            f"overall_pass_rate={pass_curr:.2%} (delta={pass_delta:+.2%}, ngưỡng={pass_threshold:.2%})."
        )

    return {
        "dataset_version": current_result.get("dataset_version"),
        "dataset_digest": curr_digest,
        "baseline_versions": base_versions,
        "current_versions": curr_versions,
        "changed_versions": changed_versions,
        "metrics_comparison": metrics_comparison,
        "regressed_cases": regressed_cases,
        "improved_cases": improved_cases,
        "decision": decision,
        "decision_rationale": decision_rationale,
    }
