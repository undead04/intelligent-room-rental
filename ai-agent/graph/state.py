"""Trạng thái luân chuyển qua các node."""

from __future__ import annotations

from typing import Any, Optional, TypedDict

from domain.schemas import AgentResponse, DecisionInsight, MarketContext, RoomItem, UserPreferenceState
from safety.guardrails import GuardrailResult


class HousingAgentState(TypedDict, total=False):
    session_id: str
    user_message: str

    intent: str
    guardrail_result: Optional[GuardrailResult]
    preferences: UserPreferenceState
    multipliers: dict[str, float]
    computed_weights: dict[str, float]
    weight_explanations: list[str]
    semantic_query: Optional[str]
    needs_clarification: bool
    needs_budget_clarification: bool
    direct_reply: bool
    matched_skill: Optional[str]
    matched_skills: list[str]
    reused_cached_skills: list[str]
    skill_context: Optional[dict[str, Any]]
    current_task: Optional[str]
    pending_tasks: list[str]
    partial_replies: list[str]
    is_followup: bool
    focus_rank: Optional[int]
    followup_current_page_first: bool
    vague_location_info: Optional[dict[str, Any]]
    location_canonical_query: Optional[str]
    corridor_stops: list[str]
    follow_up_questions: Optional[list[str]]

    retrieved_rooms: list[RoomItem]
    paged_rooms: list[RoomItem]
    current_page: int
    page_switched: bool
    searched: bool
    search_error: Optional[str]
    admin_not_found: bool
    location_not_found: bool
    ambiguous_candidates: list[dict[str, Any]]
    context_grounded: bool
    market_context: Optional[MarketContext]
    dropped_summary: list[str]
    last_search_args: Optional[dict[str, Any]]

    insights: Optional[DecisionInsight]
    final_text: str
    tool_evidence: list[str]
    answer_issues: list[str]
    answer_retry_count: int
    answer_grounded: bool
    retry_notes: list[str]
    grounding_report: Optional[dict[str, Any]]
    dod_report: Optional[dict[str, Any]]
    verifier_result: Optional[dict[str, Any]]
    verifier_decision: Optional[str]

    final_response: Optional[AgentResponse]
