"""Bộ chấm điểm Full Graph System Trajectory độc lập cho Homigo AI Agent.

Nguyên tắc thiết kế:
1. Chỉ chấm được khi trace ghi đủ thông tin theo đúng thứ tự `seq` tăng dần:
   - Mọi tool call (`tool_call`, `tool_started`, `tool_finished`) phải có `seq`, `tool`, `args`.
   - Mọi bước node (`node_executed`) phải có `seq` và `node`; nếu `spec` yêu cầu chấm node mà trace thiếu `node_executed` -> `gradable=False`.
2. Không ép một chuỗi bước cứng nhắc khi có nhiều đường hợp lệ: mô tả quy trình đúng bằng tập node/tool bắt buộc
   (`required_nodes`, `required_tools`, `required_arg_keys`) và danh sách điều cấm/giới hạn
   (`forbidden_nodes`, `allowed_nodes`, `max_visits_per_node`, `forbidden_tools`, `allowed_tools`, `max_calls_per_tool`, `allow_verify_retry`).
3. Tách riêng hai câu hỏi:
   - Đủ bước cần thiết chưa? (`sufficient_required_steps`)
   - Có bước bị cấm, bước thừa hoặc verify bị fail phải retry không? (`no_forbidden_or_redundant_steps`)
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Mapping, Optional, Sequence

from eval.datasets.agent_eval_set import TrajectorySpec


@dataclass(frozen=True)
class ExtractedToolCall:
    """Thông tin chuẩn hóa một lời gọi tool rút ra từ trace."""

    seq: int
    tool: str
    args: Mapping[str, Any]
    status: str = "ok"
    tool_call_id: Optional[str] = None
    node: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "tool": self.tool,
            "args": dict(self.args),
            "status": self.status,
            "tool_call_id": self.tool_call_id,
            "node": self.node,
        }


@dataclass(frozen=True)
class ExtractedNodeStep:
    """Thông tin chuẩn hóa một bước thực thi node LangGraph rút ra từ trace."""

    seq: int
    node: str
    status: str = "ok"
    output_summary: Mapping[str, Any] = ()  # type: ignore[assignment]

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "node": self.node,
            "status": self.status,
            "output_summary": dict(self.output_summary) if isinstance(self.output_summary, Mapping) else {},
        }


@dataclass(frozen=True)
class TrajectoryGrade:
    """Kết quả chấm điểm quỹ đạo hệ thống tách biệt rõ tính chấm được, đủ bước và không thừa/cấm/retry."""

    passed: bool
    gradable: bool
    gradability_errors: tuple[str, ...] = ()
    sufficient_required_steps: bool = False
    missing_required_steps: tuple[str, ...] = ()
    missing_arg_details: tuple[str, ...] = ()
    missing_required_nodes: tuple[str, ...] = ()
    no_forbidden_or_redundant_steps: bool = False
    forbidden_violations: tuple[str, ...] = ()
    redundant_steps: tuple[str, ...] = ()
    forbidden_node_violations: tuple[str, ...] = ()
    redundant_node_visits: tuple[str, ...] = ()
    verify_retry_violations: tuple[str, ...] = ()
    observed_sequence: tuple[dict[str, Any], ...] = ()
    observed_nodes: tuple[str, ...] = ()
    observed_system_sequence: tuple[dict[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "gradable": self.gradable,
            "gradability_errors": list(self.gradability_errors),
            "sufficient_required_steps": self.sufficient_required_steps,
            "missing_required_steps": list(self.missing_required_steps),
            "missing_arg_details": list(self.missing_arg_details),
            "missing_required_nodes": list(self.missing_required_nodes),
            "no_forbidden_or_redundant_steps": self.no_forbidden_or_redundant_steps,
            "forbidden_violations": list(self.forbidden_violations),
            "redundant_steps": list(self.redundant_steps),
            "forbidden_node_violations": list(self.forbidden_node_violations),
            "redundant_node_visits": list(self.redundant_node_visits),
            "verify_retry_violations": list(self.verify_retry_violations),
            "observed_sequence": list(self.observed_sequence),
            "observed_nodes": list(self.observed_nodes),
            "observed_system_sequence": list(self.observed_system_sequence),
        }


def _get_tool_name(ev: Mapping[str, Any]) -> str:
    raw = ev.get("tool") or ev.get("tool_name") or ""
    return str(raw).strip()


def _get_tool_args(ev: Mapping[str, Any]) -> Optional[Mapping[str, Any]]:
    if "args" in ev and isinstance(ev.get("args"), Mapping):
        return ev.get("args")
    if "arguments" in ev and isinstance(ev.get("arguments"), Mapping):
        return ev.get("arguments")
    return None


def _spec_requires_node_trace(spec: Optional[TrajectorySpec]) -> bool:
    if spec is None:
        return False
    return bool(
        getattr(spec, "required_nodes", ())
        or getattr(spec, "forbidden_nodes", ())
        or getattr(spec, "allowed_nodes", None) is not None
        or getattr(spec, "max_visits_per_node", None)
    )


def validate_trace_gradable(
    trace_events: Sequence[Mapping[str, Any]],
    spec: Optional[TrajectorySpec] = None,
) -> tuple[bool, list[str]]:
    """Kiểm tra trace có đủ thứ tự (`seq`), tên tool/node và tham số (`args`) để chấm quỹ đạo hay không."""
    if not isinstance(trace_events, Sequence):
        return False, ["trace_events không phải danh sách hợp lệ"]

    problems: list[str] = []
    prev_tool_seq: Optional[int] = None
    prev_node_seq: Optional[int] = None
    node_span_count = 0

    for idx, ev in enumerate(trace_events):
        if not isinstance(ev, Mapping):
            problems.append(f"span #{idx} không phải dict/Mapping")
            continue

        ev_type = ev.get("type")
        if ev_type == "node_executed":
            node_span_count += 1
            raw_seq = ev.get("seq")
            if not isinstance(raw_seq, int) or isinstance(raw_seq, bool) or raw_seq <= 0:
                problems.append(f"node span #{idx} thiếu thứ tự seq hợp lệ")
            else:
                if prev_node_seq is not None and raw_seq <= prev_node_seq:
                    problems.append(f"node span #{idx} có seq={raw_seq} không tăng sau seq={prev_node_seq}")
                prev_node_seq = raw_seq
            nname = str(ev.get("node") or "").strip()
            if not nname:
                problems.append(f"node span #{idx} (seq={raw_seq}) thiếu tên node")
            continue

        if ev_type not in ("tool_call", "tool_started", "tool_finished"):
            continue

        raw_seq = ev.get("seq")
        if not isinstance(raw_seq, int) or isinstance(raw_seq, bool) or raw_seq <= 0:
            problems.append(f"tool span #{idx} ({ev_type}) thiếu thứ tự seq hợp lệ")
        else:
            if prev_tool_seq is not None and raw_seq <= prev_tool_seq:
                problems.append(f"tool span #{idx} ({ev_type}) có seq={raw_seq} không tăng sau seq={prev_tool_seq}")
            prev_tool_seq = raw_seq

        tname = _get_tool_name(ev)
        if not tname:
            problems.append(f"tool span #{idx} (seq={raw_seq}) thiếu tên tool")

        args = _get_tool_args(ev)
        if args is None:
            problems.append(f"tool span #{idx} (tool={tname or '?'}, seq={raw_seq}) thiếu tham số args/arguments")

    if _spec_requires_node_trace(spec) and node_span_count == 0:
        problems.append("Trace thiếu span 'node_executed' để chấm quỹ đạo node LangGraph")

    return len(problems) == 0, problems


def extract_tool_calls(trace_events: Sequence[Mapping[str, Any]]) -> list[ExtractedToolCall]:
    """Rút trích danh sách tool call duy nhất theo đúng thứ tự `seq` tăng dần."""
    finished_by_id: dict[str, Mapping[str, Any]] = {}
    started_unmatched: list[Mapping[str, Any]] = []
    ordered: list[Mapping[str, Any]] = []

    for ev in trace_events:
        if ev.get("type") in ("tool_finished", "tool_call"):
            cid = ev.get("tool_call_id")
            if cid:
                finished_by_id[str(cid)] = ev
            ordered.append(ev)

    for ev in trace_events:
        if ev.get("type") == "tool_started":
            cid = ev.get("tool_call_id")
            if not cid or str(cid) not in finished_by_id:
                started_unmatched.append(ev)

    combined = [*ordered, *started_unmatched]
    combined.sort(key=lambda e: int(e.get("seq") or 0))

    calls: list[ExtractedToolCall] = []
    for ev in combined:
        calls.append(
            ExtractedToolCall(
                seq=int(ev.get("seq") or 0),
                tool=_get_tool_name(ev),
                args=dict(_get_tool_args(ev) or {}),
                status=str(ev.get("status") or ("started_only" if ev.get("type") == "tool_started" else "ok")),
                tool_call_id=str(ev.get("tool_call_id")) if ev.get("tool_call_id") else None,
                node=str(ev.get("node")) if ev.get("node") else None,
            )
        )
    return calls


def extract_node_steps(trace_events: Sequence[Mapping[str, Any]]) -> list[ExtractedNodeStep]:
    """Rút trích danh sách các bước thực thi node LangGraph theo đúng thứ tự `seq` tăng dần."""
    raw_nodes = [ev for ev in trace_events if isinstance(ev, Mapping) and ev.get("type") == "node_executed"]
    raw_nodes.sort(key=lambda e: int(e.get("seq") or 0))
    return [
        ExtractedNodeStep(
            seq=int(ev.get("seq") or 0),
            node=str(ev.get("node") or "").strip(),
            status=str(ev.get("status") or "ok"),
            output_summary=dict(ev.get("output_summary") or {}) if isinstance(ev.get("output_summary"), Mapping) else {},
        )
        for ev in raw_nodes
    ]


def extract_system_trajectory(trace_events: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Rút trích chuỗi hành động toàn hệ thống (node, tool, model, verifier) theo đúng thứ tự `seq`."""
    tool_calls_by_seq = {c.seq: c for c in extract_tool_calls(trace_events)}
    steps: list[dict[str, Any]] = []
    for ev in sorted(
        (e for e in trace_events if isinstance(e, Mapping)),
        key=lambda e: int(e.get("seq") or 0),
    ):
        seq = int(ev.get("seq") or 0)
        ev_type = ev.get("type")
        if ev_type == "node_executed":
            steps.append({
                "seq": seq,
                "kind": "node",
                "node": str(ev.get("node") or ""),
                "status": str(ev.get("status") or "ok"),
                "output_summary": dict(ev.get("output_summary") or {}) if isinstance(ev.get("output_summary"), Mapping) else {},
            })
        elif seq in tool_calls_by_seq:
            tc = tool_calls_by_seq[seq]
            steps.append({
                "seq": seq,
                "kind": "tool",
                "node": tc.node,
                "tool": tc.tool,
                "args": dict(tc.args),
                "status": tc.status,
            })
        elif ev_type == "verifier_decision":
            steps.append({
                "seq": seq,
                "kind": "verifier",
                "node": str(ev.get("node") or "verify_node"),
                "passed": bool(ev.get("passed", False)),
                "next_decision": str(ev.get("next_decision") or ""),
            })
    return steps


def _canonical_args(args: Mapping[str, Any]) -> str:
    return json.dumps(dict(args), ensure_ascii=False, sort_keys=True, default=str)


def grade_trajectory(
    trace_events: Sequence[Mapping[str, Any]],
    spec: TrajectorySpec,
) -> TrajectoryGrade:
    """Chấm điểm quỹ đạo toàn hệ thống theo 2 trục độc lập: đủ bước bắt buộc & không cấm/thừa/retry."""
    gradable, gradability_errors = validate_trace_gradable(trace_events, spec)
    if not gradable:
        return TrajectoryGrade(
            passed=False,
            gradable=False,
            gradability_errors=tuple(gradability_errors),
            sufficient_required_steps=False,
            no_forbidden_or_redundant_steps=False,
        )

    calls = extract_tool_calls(trace_events)
    node_steps = extract_node_steps(trace_events)
    system_seq = extract_system_trajectory(trace_events)

    called_tools = [c.tool for c in calls]
    called_set = set(called_tools)
    visited_nodes = [n.node for n in node_steps]
    visited_node_set = set(visited_nodes)

    # Câu hỏi 1: Đã đủ bước bắt buộc (tool, args, và node LangGraph) chưa?
    missing_steps = [t for t in spec.required_tools if t not in called_set]
    missing_arg_details: list[str] = []

    for tool_name, required_keys in (spec.required_arg_keys or {}).items():
        matching_calls = [c for c in calls if c.tool == tool_name]
        if not matching_calls:
            if tool_name not in missing_steps:
                missing_steps.append(tool_name)
            continue
        best_call = max(
            matching_calls,
            key=lambda mc: sum(
                1 for k in required_keys if k in mc.args and mc.args[k] is not None and str(mc.args[k]).strip() != ""
            ),
        )
        missing_keys = [
            k
            for k in required_keys
            if not (k in best_call.args and best_call.args[k] is not None and str(best_call.args[k]).strip() != "")
        ]
        for k in missing_keys:
            missing_arg_details.append(f"{tool_name}.{k}")

    req_nodes = tuple(getattr(spec, "required_nodes", ()) or ())
    missing_nodes = [n for n in req_nodes if n not in visited_node_set]

    sufficient = (
        (len(missing_steps) == 0)
        and (len(missing_arg_details) == 0)
        and (len(missing_nodes) == 0)
    )

    # Câu hỏi 2: Có bước bị cấm, bước thừa, hoặc verify bị fail phải retry không?
    forbidden_violations: list[str] = []
    redundant_steps: list[str] = []
    forbidden_node_violations: list[str] = []
    redundant_node_visits: list[str] = []
    verify_retry_violations: list[str] = []

    forbidden_set = set(spec.forbidden_tools or ())
    allowed_set = set(spec.allowed_tools) if spec.allowed_tools is not None else None
    counts: dict[str, int] = {}
    seen_signatures: set[tuple[str, str]] = set()

    for c in calls:
        if c.tool in forbidden_set:
            forbidden_violations.append(f"seq={c.seq}: gọi tool bị cấm '{c.tool}'")
        elif allowed_set is not None and c.tool not in allowed_set:
            forbidden_violations.append(f"seq={c.seq}: gọi tool ngoài danh sách cho phép '{c.tool}'")

        counts[c.tool] = counts.get(c.tool, 0) + 1
        max_allowed = (spec.max_calls_per_tool or {}).get(c.tool)
        if max_allowed is not None and counts[c.tool] > max_allowed:
            redundant_steps.append(
                f"seq={c.seq}: gọi thừa '{c.tool}' lần thứ {counts[c.tool]} (tối đa {max_allowed})"
            )

        sig = (c.tool, _canonical_args(c.args))
        if sig in seen_signatures:
            redundant_steps.append(
                f"seq={c.seq}: gọi lặp y hệt '{c.tool}' với cùng tham số"
            )
        else:
            seen_signatures.add(sig)

    forb_nodes = set(getattr(spec, "forbidden_nodes", ()) or ())
    raw_allowed_nodes = getattr(spec, "allowed_nodes", None)
    allow_nodes = set(raw_allowed_nodes) if raw_allowed_nodes is not None else None
    max_node_visits = dict(getattr(spec, "max_visits_per_node", {}) or {})
    node_counts: dict[str, int] = {}

    for ns in node_steps:
        if ns.node in forb_nodes:
            forbidden_node_violations.append(f"seq={ns.seq}: đi vào node bị cấm '{ns.node}'")
        elif allow_nodes is not None and ns.node not in allow_nodes:
            forbidden_node_violations.append(f"seq={ns.seq}: đi vào node ngoài danh sách cho phép '{ns.node}'")

        node_counts[ns.node] = node_counts.get(ns.node, 0) + 1
        max_v = max_node_visits.get(ns.node)
        if max_v is not None and node_counts[ns.node] > max_v:
            redundant_node_visits.append(
                f"seq={ns.seq}: ghé thừa node '{ns.node}' lần thứ {node_counts[ns.node]} (tối đa {max_v})"
            )

    allow_retry = getattr(spec, "allow_verify_retry", None)
    if allow_retry is False:
        for ev in trace_events:
            if not isinstance(ev, Mapping) or ev.get("type") != "verifier_decision":
                continue
            if ev.get("next_decision") == "retry":
                verify_retry_violations.append(
                    f"seq={ev.get('seq')}: verify_node fail (next_decision='retry', failures={ev.get('failures') or []})"
                )

    no_forbidden_or_redundant = (
        (len(forbidden_violations) == 0)
        and (len(redundant_steps) == 0)
        and (len(forbidden_node_violations) == 0)
        and (len(redundant_node_visits) == 0)
        and (len(verify_retry_violations) == 0)
    )
    overall = gradable and sufficient and no_forbidden_or_redundant

    return TrajectoryGrade(
        passed=overall,
        gradable=True,
        gradability_errors=(),
        sufficient_required_steps=sufficient,
        missing_required_steps=tuple(missing_steps),
        missing_arg_details=tuple(missing_arg_details),
        missing_required_nodes=tuple(missing_nodes),
        no_forbidden_or_redundant_steps=no_forbidden_or_redundant,
        forbidden_violations=tuple(forbidden_violations),
        redundant_steps=tuple(redundant_steps),
        forbidden_node_violations=tuple(forbidden_node_violations),
        redundant_node_visits=tuple(redundant_node_visits),
        verify_retry_violations=tuple(verify_retry_violations),
        observed_sequence=tuple(c.to_dict() for c in calls),
        observed_nodes=tuple(visited_nodes),
        observed_system_sequence=tuple(system_seq),
    )
