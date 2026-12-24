from __future__ import annotations

import logging
import re
import uuid
from urllib.parse import unquote_plus
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.schemas.response import ErrorDTO

logger = logging.getLogger(__name__)

SQLI_PATTERNS = [
    r"(\%27|\')\s*(\b(or|and)\b|--|\;)",
    r"(\b(or|and)\b\s+[\'\"]?\w+[\'\"]?\s*=\s*[\'\"]?\w+[\'\"]?)",
    r"\b(union\s+(all\s+)?select)\b",
    r"\b(select\s+.+\s+from)\b",
    r"\b(insert\s+into.+values)\b",
    r"\b(drop\s+(table|database|view|index))\b",
    r"\b(truncate\s+table)\b",
    r"\b(alter\s+table)\b",
    r"\b(exec(\s|\+)+(s|x)p\w+)\b",
    r";\s*--",
    r"--\s*$",
]

COMPILED_SQLI_REGEXES = [re.compile(p, re.IGNORECASE) for p in SQLI_PATTERNS]


class SQLInjectionMiddleware(BaseHTTPMiddleware):
    """Middleware kiểm tra chuỗi truy vấn (query string) và đường dẫn URL để chặn SQL Injection."""

    def __init__(self, app, enabled: bool = True):
        super().__init__(app)
        self.enabled = enabled

    def _matches_sqli(self, text: str) -> bool:
        if not text:
            return False
        decoded = unquote_plus(text)
        for pattern in COMPILED_SQLI_REGEXES:
            if pattern.search(text) or pattern.search(decoded):
                return True
        return False

    async def dispatch(self, request: Request, call_next):
        if not self.enabled:
            return await call_next(request)

        raw_query = request.url.query
        if self._matches_sqli(raw_query):
            request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
            logger.warning(
                "SQL Injection attempt blocked in query! client=%s path=%s query=%s",
                request.client.host if request.client else "unknown",
                request.url.path,
                raw_query,
            )
            payload = ErrorDTO(
                status=403,
                code="SQL_INJECTION_DETECTED",
                message="Yêu cầu bị từ chối do phát hiện cú pháp không an toàn (SQL Injection protection).",
                request_id=request_id,
            )
            return JSONResponse(
                status_code=403,
                content=payload.model_dump(),
                headers={"X-Request-ID": request_id},
            )

        path = request.url.path
        if self._matches_sqli(path):
            request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
            logger.warning(
                "SQL Injection attempt blocked in path! client=%s path=%s",
                request.client.host if request.client else "unknown",
                path,
            )
            payload = ErrorDTO(
                status=403,
                code="SQL_INJECTION_DETECTED",
                message="Yêu cầu bị từ chối do phát hiện cú pháp không an toàn trong đường dẫn.",
                request_id=request_id,
            )
            return JSONResponse(
                status_code=403,
                content=payload.model_dump(),
                headers={"X-Request-ID": request_id},
            )

        return await call_next(request)
