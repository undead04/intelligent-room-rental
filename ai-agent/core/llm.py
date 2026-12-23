"""Điểm tạo LLM DUY NHẤT của dự án (1 Cloud model duy nhất).

  get_llm()                                 -> mặc định LLM_GENERATION_TEMPERATURE (0.3) cho sinh văn bản tư vấn
  get_llm(temperature=LLM_NLU_TEMPERATURE)  -> 0.0 cho NLU & Critic có cấu trúc (0.3 khi NLU retry).

Import langchain_openai TRONG hàm để file này không kéo theo vòng import và test được mà không cần cài gói.
"""

from __future__ import annotations

import contextvars
import logging
import time
from functools import lru_cache
from typing import Any, Callable, Optional, TypeVar

from langchain_openai import ChatOpenAI

from core.config import (
    LLM_GENERATION_TEMPERATURE,
    Settings,
    get_runtime_settings,
    load_settings,
)

logger = logging.getLogger(__name__)
T = TypeVar("T")

_REQUEST_API_KEY: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "_REQUEST_API_KEY",
    default=None,
)


def bind_request_api_key(api_key: Optional[str]) -> contextvars.Token:
    """Gắn Gemini API Key của người dùng vào ngữ cảnh riêng của request hiện tại (không lưu đĩa/cache)."""
    cleaned = api_key.strip() if isinstance(api_key, str) else ""
    return _REQUEST_API_KEY.set(cleaned or None)


def reset_request_api_key(token: contextvars.Token) -> None:
    """Giải phóng Gemini API Key khỏi ngữ cảnh ngay khi request/bước stream kết thúc."""
    _REQUEST_API_KEY.reset(token)


def get_request_api_key() -> Optional[str]:
    """Lấy Gemini API Key tạm thời của request hiện tại; None nếu không có."""
    val = _REQUEST_API_KEY.get()
    if not val:
        return None
    cleaned = val.strip()
    return cleaned or None

_DAILY_QUOTA_MARKERS = (
    "resource_exhausted",
    "generaterequestsperday",
    "requests per day limit exceeded",
    "free_tier_requests",
    "quota exceeded for metric",
    "exceeded your current quota",
)
_OVERLOAD_RATE_MARKERS = (
    "429",
    "rate limit",
    "too many requests",
    "503",
    "unavailable",
    "high demand",
    "overloaded",
    "502",
    "504",
    "bad gateway",
    "service unavailable",
)
_CONNECTION_TRANSIENT_MARKERS = (
    "connection",
    "timeout",
    "timed out",
    "reset by peer",
    "remote end closed",
)


_INVALID_KEY_MARKERS = (
    "api_key_invalid",
    "api key not valid",
    "invalid api key",
    "incorrect api key",
    "unauthenticated",
    "permission_denied",
    "error code: 401",
    "error code: 403",
    "401 unauthorized",
    "403 forbidden",
)


def is_daily_quota_exhausted(err_msg: str) -> bool:
    """Nhận diện lỗi cạn hạn mức ngày (Daily Quota) của Google Gemini / OpenAI."""
    low = (err_msg or "").lower()
    return any(kw in low for kw in _DAILY_QUOTA_MARKERS)


def is_invalid_api_key_error(err_msg: str) -> bool:
    """Nhận diện lỗi API Key không hợp lệ, thiếu quyền hoặc đã bị thu hồi."""
    low = (err_msg or "").lower()
    return any(kw in low for kw in _INVALID_KEY_MARKERS)


def classify_llm_retry_delay(exc: BaseException, attempt: int) -> Optional[float]:
    """Trả về số giây chờ retry nếu lỗi là quá tải/429 RPM/503/mạng tạm thời; None nếu không nên retry."""
    err_msg = str(exc).lower()
    if is_invalid_api_key_error(err_msg) or is_daily_quota_exhausted(err_msg):
        return None
    if any(marker in err_msg for marker in _OVERLOAD_RATE_MARKERS):
        return 2.0 * (attempt + 1)
    if any(marker in err_msg for marker in _CONNECTION_TRANSIENT_MARKERS):
        return 0.5
    return None


def invoke_with_retry(
    call: Callable[[], T],
    *,
    max_attempts: int = 3,
    context: str = "llm",
) -> T:
    """Gọi hàm LLM kèm retry backoff cho lỗi tạm thời (503 high demand, 429 RPM, lỗi mạng)."""
    attempts = max(1, int(max_attempts))
    for attempt in range(attempts):
        try:
            return call()
        except Exception as exc:
            delay = classify_llm_retry_delay(exc, attempt)
            if delay is not None and attempt < attempts - 1:
                logger.warning(
                    "%s gặp lỗi tạm thời (%s), chờ %.1fs rồi thử lại lần %d/%d...",
                    context,
                    type(exc).__name__,
                    delay,
                    attempt + 1,
                    attempts - 1,
                )
                time.sleep(delay)
                continue
            raise
    raise RuntimeError("invoke_with_retry unreachable")


def build_model(settings: "Settings", *, temperature: Optional[float] = None) -> "ChatOpenAI":
    eff_temp = LLM_GENERATION_TEMPERATURE if temperature is None else float(temperature)
    kwargs: dict[str, Any] = {
        "model": getattr(settings, "model_name"),
        "api_key": settings.api_key,
        "timeout": getattr(settings, "llm_timeout"),
        "max_retries": getattr(settings, "llm_max_retries"),
        "temperature": eff_temp,
    }
    if settings.base_url:
        kwargs["base_url"] = settings.base_url
    return ChatOpenAI(**kwargs)


@lru_cache(maxsize=4)
def _cached(temperature: float) -> Optional["ChatOpenAI"]:
    try:
        settings, _ = load_settings()
        return build_model(settings, temperature=temperature) if settings else None
    except Exception:
        logger.exception("Không khởi tạo được LLM (temperature=%s)", temperature)
        return None


def get_llm(temperature: Optional[float] = None) -> Optional["ChatOpenAI"]:
    """Trả về LLM theo request (BYOK không cache) hoặc LLM mặc định đã cache theo temperature."""
    eff_temp = LLM_GENERATION_TEMPERATURE if temperature is None else float(temperature)
    user_key = get_request_api_key()
    runtime = get_runtime_settings()
    if user_key:
        try:
            user_settings = Settings(
                api_key=user_key,
                model_name=runtime.gemini_model_name,
                base_url=runtime.gemini_base_url,
                llm_timeout=runtime.llm_timeout,
                llm_max_retries=runtime.llm_max_retries,
            )
            return build_model(user_settings, temperature=eff_temp)
        except Exception:
            logger.exception("Không khởi tạo được LLM với API Key của người dùng (temperature=%s)", eff_temp)
            return None
    if runtime.require_user_api_key:
        return None
    return _cached(eff_temp)


def reset_llm_cache() -> None:
    """Dùng khi đổi cấu hình lúc chạy, hoặc trong test."""
    _cached.cache_clear()


__all__ = [
    "bind_request_api_key",
    "build_model",
    "classify_llm_retry_delay",
    "get_llm",
    "get_request_api_key",
    "invoke_with_retry",
    "is_daily_quota_exhausted",
    "is_invalid_api_key_error",
    "reset_llm_cache",
    "reset_request_api_key",
]
