from __future__ import annotations

import math
import statistics
import threading
import time
from typing import Any, Iterable, Sequence

_PACING_LOCK = threading.Lock()
_LAST_LLM_CALL_TS = 0.0


def _is_rpm_rate_limit(exc: Exception) -> bool:
    msg = str(exc)
    if "PerDay" in msg or "per day" in msg.lower():
        return False
    return "429" in msg and ("PerMinute" in msg or "requests per minute" in msg.lower() or "RESOURCE_EXHAUSTED" in msg)


def _paced_invoke(fn: Any, pacing_s: float, *args: Any, **kwargs: Any) -> Any:
    global _LAST_LLM_CALL_TS
    for attempt in range(2):
        with _PACING_LOCK:
            if pacing_s > 0 and _LAST_LLM_CALL_TS > 0:
                elapsed = time.monotonic() - _LAST_LLM_CALL_TS
                if elapsed < pacing_s:
                    time.sleep(pacing_s - elapsed)
            _LAST_LLM_CALL_TS = time.monotonic()
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            if attempt == 0 and _is_rpm_rate_limit(exc):
                time.sleep(45.0)
                continue
            raise


class _PacingBound:
    def __init__(self, inner: Any, pacing_s: float):
        self.inner = inner
        self.pacing_s = pacing_s

    def invoke(self, *args: Any, **kwargs: Any) -> Any:
        return _paced_invoke(self.inner.invoke, self.pacing_s, *args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)


class PacingLLM:
    """Bọc LLM client để giãn nhịp gọi theo giây (`--pacing`) và tự chờ 1 lần nếu chạm ngưỡng RPM."""

    def __init__(self, inner: Any, pacing_s: float):
        self.inner = inner
        self.pacing_s = pacing_s

    def with_structured_output(self, schema: Any, **kwargs: Any) -> _PacingBound:
        return _PacingBound(self.inner.with_structured_output(schema, **kwargs), self.pacing_s)

    def bind_tools(self, tools: Any, **kwargs: Any) -> "PacingLLM":
        return PacingLLM(self.inner.bind_tools(tools, **kwargs), self.pacing_s)

    def invoke(self, *args: Any, **kwargs: Any) -> Any:
        return _paced_invoke(self.inner.invoke, self.pacing_s, *args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)


def wrap_pacing_llm(model: Any, pacing_s: float) -> Any:
    """Bọc model bằng `PacingLLM` nếu `pacing_s > 0` và `model` khác None."""
    if model is None or pacing_s <= 0:
        return model
    if isinstance(model, PacingLLM):
        return model
    return PacingLLM(model, float(pacing_s))


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Khoảng tin cậy Wilson 95% cho tỉ lệ k/n (đúng khi mẫu nhỏ, không như xấp xỉ chuẩn)."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def rate(k: int, n: int) -> dict:
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": (k / n) if n else None, "ci_lo": lo, "ci_hi": hi}


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = (2 * p * r / (p + r)) if p and r else (0.0 if p is not None and r is not None else None)
    return {"tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": r, "f1": f}


def percentile(values: Sequence[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = (len(s) - 1) * q
    lo, hi = math.floor(idx), math.ceil(idx)
    return s[lo] + (s[hi] - s[lo]) * (idx - lo)


def summarize(values: Iterable[float]) -> dict:
    v = list(values)
    return {"n": len(v), "mean": statistics.fmean(v) if v else 0.0, "p50": percentile(v, 0.5), "p95": percentile(v, 0.95), "max": max(v) if v else 0.0}


def fmt_rate(d: dict) -> str:
    if d.get("rate") is None:
        return "n/a"
    return f"{d['rate'] * 100:.1f}% ({d['k']}/{d['n']}; CI {d['ci_lo'] * 100:.0f}–{d['ci_hi'] * 100:.0f}%)"
