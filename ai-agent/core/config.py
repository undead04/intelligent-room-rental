"""Quản lý biến môi trường và cấu hình tập trung (SSOT) cho Homigo AI Agent."""

from __future__ import annotations

import os
from typing import Optional
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field

from core import paths

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
MODEL_CALL_LIMIT = 8
TOOL_CALL_LIMIT = 20
LLM_GENERATION_TEMPERATURE = 0.3
LLM_NLU_TEMPERATURE = 0.0
LLM_NLU_RETRY_TEMPERATURE = 0.3

DEFAULT_SEARCH_LIMIT = 5
MAX_PAGINATION_PAGES = 10
DEFAULT_PAGE_SIZE = DEFAULT_SEARCH_LIMIT
MAX_PAGED_ROOMS = DEFAULT_PAGE_SIZE * MAX_PAGINATION_PAGES
MAX_SEARCH_LIMIT = MAX_PAGED_ROOMS

NEARBY_AREAS_LIMIT = 4
NEARBY_FALLBACK_LIMIT = 3

DEFAULT_RADIUS_KM = 3.0
DEFAULT_ADAPTIVE_RADII_KM = (5.0, 7.0)
BROAD_AREA_RADIUS_KM = 4.0
BROAD_AREA_ADAPTIVE_RADII_KM = (5.0, 6.5)
CORRIDOR_RADIUS_KM = 2.0
CORRIDOR_ADAPTIVE_RADII_KM = (3.0, 4.0)

MAX_SESSION_MESSAGES = 20
HISTORY_WINDOW = 8
MAX_SESSIONS = 500
SESSION_TTL_SECONDS = 86_400

HTTP_MAX_RETRIES = 1
HTTP_RETRY_BACKOFF_SECONDS = 0.25
RESOLVE_LOCATION_MAX_RETRIES = 2

DEFAULT_OSRM_BASE_URL = "https://router.project-osrm.org"
DEFAULT_OSRM_TIMEOUT = 2.5
OSRM_CACHE_TTL_SECONDS = 3600
OSRM_CACHE_MAX_SIZE = 2048


class Settings(BaseModel):
    """Pydantic Configuration Settings cho Homigo AI Agent."""

    api_key: str = Field(default="", description="API Key của Cloud LLM (Gemini / OpenAI)")
    model_name: str = Field(default="gpt-4o-mini", description="Tên model Cloud LLM duy nhất sử dụng")
    base_url: Optional[str] = Field(default=None, description="Endpoint URL tùy chỉnh (nếu có)")
    require_user_api_key: bool = Field(
        default=False,
        description="Bắt buộc client gửi Gemini API Key qua header X-Gemini-Api-Key",
    )
    gemini_model_name: str = Field(
        default=DEFAULT_GEMINI_MODEL,
        description="Model Gemini mặc định cho chế độ BYOK",
    )
    gemini_base_url: str = Field(
        default=DEFAULT_GEMINI_BASE_URL,
        description="Base URL OpenAI-compatible của Google Gemini",
    )
    search_room_api_base: str = Field(
        default="http://localhost:8000/api/v1",
        description="URL cơ sở của Backend FastAPI",
    )
    search_room_timeout: float = Field(default=20.0, description="Timeout HTTP gọi Backend (giây)")
    enable_road_distance: bool = Field(
        default=True,
        description="Bật tính khoảng cách đường bộ tầng 2 (OSRM) cho Top K phòng",
    )
    osrm_base_url: str = Field(
        default=DEFAULT_OSRM_BASE_URL,
        description="Base URL của OSRM routing server",
    )
    osrm_timeout: float = Field(
        default=DEFAULT_OSRM_TIMEOUT,
        description="Timeout HTTP gọi OSRM Table API (giây)",
    )
    llm_timeout: float = Field(default=60.0, description="Timeout gọi LLM (giây)")
    llm_max_retries: int = Field(default=1, description="Số lần retry khi gọi LLM gặp sự cố")
    host: str = Field(default="127.0.0.1", description="Host khởi chạy Uvicorn")
    port: int = Field(default=8001, description="Port khởi chạy Uvicorn")
    env: str = Field(default="development", description="Môi trường vận hành")
    cors_allowed_origins: tuple[str, ...] = Field(
        default=("http://localhost:3000", "http://127.0.0.1:3000"),
        description="Danh sách origin được phép CORS",
    )

    model_config = ConfigDict(frozen=True, extra="ignore")


def _parse_cors_origins() -> tuple[str, ...]:
    raw = os.getenv("CORS_ALLOWED_ORIGINS", "").strip()
    if not raw:
        return ("http://localhost:3000", "http://127.0.0.1:3000")
    parsed = tuple(o.strip() for o in raw.split(",") if o.strip())
    return parsed or ("http://localhost:3000", "http://127.0.0.1:3000")


def get_runtime_settings() -> Settings:
    """Đọc toàn bộ cấu hình hạ tầng từ `.env` / môi trường (không fail khi thiếu API key)."""
    load_dotenv(paths.ENV_PATH, override=False)
    require_user_key = os.getenv("REQUIRE_USER_API_KEY", "false").strip().lower() in (
        "1",
        "true",
        "yes",
    )
    enable_road_dist = os.getenv("ENABLE_ROAD_DISTANCE", "true").strip().lower() not in (
        "0",
        "false",
        "no",
    )
    osrm_base = os.getenv("OSRM_BASE_URL", DEFAULT_OSRM_BASE_URL).strip().rstrip("/") or DEFAULT_OSRM_BASE_URL
    try:
        osrm_timeout = float(os.getenv("OSRM_TIMEOUT", str(DEFAULT_OSRM_TIMEOUT)))
    except ValueError:
        osrm_timeout = DEFAULT_OSRM_TIMEOUT
    return Settings(
        api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        model_name=os.getenv("MODEL_NAME", "").strip() or "gpt-4o-mini",
        base_url=os.getenv("OPENAI_BASE_URL", "").strip() or None,
        require_user_api_key=require_user_key,
        gemini_model_name=os.getenv("GEMINI_MODEL_NAME", "").strip() or DEFAULT_GEMINI_MODEL,
        gemini_base_url=os.getenv("GEMINI_BASE_URL", "").strip() or DEFAULT_GEMINI_BASE_URL,
        search_room_api_base=os.getenv("SEARCH_ROOM_API_BASE", "http://localhost:8000/api/v1").rstrip("/"),
        search_room_timeout=float(os.getenv("SEARCH_ROOM_TIMEOUT", "20.0")),
        enable_road_distance=enable_road_dist,
        osrm_base_url=osrm_base,
        osrm_timeout=osrm_timeout,
        llm_timeout=float(os.getenv("LLM_TIMEOUT", "60.0")),
        llm_max_retries=int(os.getenv("LLM_MAX_RETRIES", "1")),
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8001")),
        env=os.getenv("ENV", "development"),
        cors_allowed_origins=_parse_cors_origins(),
    )


def load_settings() -> tuple[Settings | None, list[str]]:
    """Đọc .env của project này. Trả (settings, []) hoặc (None, danh sách biến còn thiếu)."""
    settings = get_runtime_settings()
    missing = []
    if not settings.api_key:
        missing.append("OPENAI_API_KEY")
    if missing:
        return None, missing
    return settings, []
