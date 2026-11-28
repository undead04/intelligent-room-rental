"""Domain models, schemas, enums, và value objects cho Homigo AI Agent."""

from domain.budget import (
    DORM_THRESHOLD,
    MIN_SAMPLE,
    ROUND_STEP,
    BudgetProposal,
    MarketStats,
    fetch_market_stats,
    propose_budget,
    round_up_step,
)
from domain.enums import (
    Amenity,
    RoomType,
)
from domain.schemas import (
    AgentResponse,
    DecisionInsight,
    GroundingReport,
    MarketContext,
    RoomItem,
    TradeOffAnalysis,
    UserPreferenceState,
    format_vnd_million,
    rank_text,
    renumber,
)

__all__ = [
    # schemas
    "RoomItem",
    "TradeOffAnalysis",
    "DecisionInsight",
    "UserPreferenceState",
    "MarketContext",
    "GroundingReport",
    "AgentResponse",
    "format_vnd_million",
    "rank_text",
    "renumber",
    # enums
    "Amenity",
    "RoomType",
    # budget
    "MIN_SAMPLE",
    "DORM_THRESHOLD",
    "ROUND_STEP",
    "round_up_step",
    "MarketStats",
    "BudgetProposal",
    "propose_budget",
    "fetch_market_stats",
]
