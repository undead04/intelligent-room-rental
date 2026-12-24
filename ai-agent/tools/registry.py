"""Quản lý và phân vùng công cụ (Tool Partitioning / Scoping) cho Homigo AI Agent.
Ngăn chặn Context Bloat và Tool Hallucination bằng cách giới hạn phạm vi công cụ cho từng Node trong LangGraph.
"""

from __future__ import annotations

from typing import List
from langchain_core.tools import BaseTool

from tools.housing_tools import (
    consult_housing_skill,
    get_listing_detail,
    get_market_price_stats,
    list_housing_skills,
    search_rooms,
)

RETRIEVAL_TOOLS: List[BaseTool] = [
    search_rooms,
]

DETAIL_TOOLS: List[BaseTool] = [
    get_listing_detail,
]

ADVISORY_TOOLS: List[BaseTool] = [
    list_housing_skills,
    consult_housing_skill,
    get_market_price_stats,
]

ALL_TOOLS: List[BaseTool] = RETRIEVAL_TOOLS + DETAIL_TOOLS + ADVISORY_TOOLS
