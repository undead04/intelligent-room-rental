"""Dịch vụ tính khoảng cách đường bộ tầng 2 (Two-stage Distance) qua OSRM Table API.

Kiến trúc 2 tầng:
- Tầng 1 (Backend Retrieval & Rerank): Giữ nguyên Haversine (đường chim bay) trên toàn bộ pool.
- Tầng 2 (Module này): Chỉ tính khoảng cách & thời gian đường bộ thực tế cho Top K phòng hiển thị
  bằng batch OSRM Table API, có in-memory TTL cache, sanity guard và fallback mượt về Haversine.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import logging
import threading
import time
from typing import Any, Callable, Optional, Sequence

import httpx

from core.config import (
    DEFAULT_OSRM_BASE_URL,
    DEFAULT_OSRM_TIMEOUT,
    OSRM_CACHE_MAX_SIZE,
    OSRM_CACHE_TTL_SECONDS,
    get_runtime_settings,
)
from domain.schemas import RoomItem, UserPreferenceState
from utils.geo import haversine_km
from utils.text import norm_key

logger = logging.getLogger(__name__)

RouteResult = Optional[tuple[float, float]]
RouteFetcher = Callable[[tuple[float, float], Sequence[tuple[float, float]]], list[RouteResult]]

_CACHE_KEY = tuple[float, float, float, float]
_USER_AGENT = "Homigo-SmartHousing/1.0"


class _RouteCache:
    """In-memory TTL cache thread-safe cho cặp (origin, destination) đã làm tròn ~11m."""

    def __init__(self, ttl_seconds: int = OSRM_CACHE_TTL_SECONDS, max_size: int = OSRM_CACHE_MAX_SIZE) -> None:
        self._ttl = ttl_seconds
        self._max_size = max_size
        self._lock = threading.Lock()
        self._data: dict[_CACHE_KEY, tuple[float, float, float]] = {}

    @staticmethod
    def make_key(orig: tuple[float, float], dst: tuple[float, float]) -> _CACHE_KEY:
        return (round(float(orig[0]), 4), round(float(orig[1]), 4), round(float(dst[0]), 4), round(float(dst[1]), 4))

    def get(self, key: _CACHE_KEY) -> RouteResult:
        now = time.monotonic()
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            dist_m, dur_s, expires_at = entry
            if expires_at <= now:
                self._data.pop(key, None)
                return None
            return (dist_m, dur_s)

    def set(self, key: _CACHE_KEY, distance_m: float, duration_s: float) -> None:
        now = time.monotonic()
        expires_at = now + self._ttl
        with self._lock:
            if len(self._data) >= self._max_size:
                expired = [k for k, v in self._data.items() if v[2] <= now]
                for k in expired:
                    self._data.pop(k, None)
                if len(self._data) >= self._max_size:
                    overflow = len(self._data) - self._max_size + 1
                    for k in list(self._data.keys())[:overflow]:
                        self._data.pop(k, None)
            self._data[key] = (float(distance_m), float(duration_s), expires_at)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


_ROUTE_CACHE = _RouteCache()


def clear_route_cache() -> None:
    """Xóa cache đường bộ OSRM (hữu ích cho test hoặc làm mới dữ liệu)."""
    _ROUTE_CACHE.clear()


def format_road_distance(distance_m: float, duration_s: float) -> tuple[str, float, int]:
    """Định dạng khoảng cách & thời gian đường bộ từ OSRM sang chuỗi tiếng Việt gọn.

    Trả về tuple `(distance_text, road_distance_km, travel_time_min)`.
    """
    road_km = round(float(distance_m) / 1000.0, 2)
    mins = max(1, int(round(float(duration_s) / 60.0)))
    if distance_m < 1000.0:
        dist_str = f"{max(50, int(round(float(distance_m), -1)))}m (~{mins} phút)"
    else:
        dist_str = f"{float(distance_m) / 1000.0:.1f} km (~{mins} phút)"
    return dist_str, road_km, mins


def _resolve_origin_for_room(room: RoomItem, pref: UserPreferenceState) -> Optional[tuple[float, float]]:
    """Tìm tọa độ điểm xuất phát (lat, lng) ứng với phòng (ưu tiên anchor gần nhất nếu tìm đa điểm)."""
    anchors = getattr(pref, "anchors", None) or []
    if anchors:
        anchor_name = str(getattr(room, "nearest_anchor", None) or "").strip()
        if anchor_name:
            target_norm = norm_key(anchor_name)
            if target_norm:
                for a in anchors:
                    a_lat = getattr(a, "lat", None)
                    a_lng = getattr(a, "lng", None)
                    if a_lat is None or a_lng is None:
                        continue
                    a_norm = norm_key(getattr(a, "name", "") or "")
                    if a_norm and a_norm == target_norm:
                        return (float(a_lat), float(a_lng))
                for a in anchors:
                    a_lat = getattr(a, "lat", None)
                    a_lng = getattr(a, "lng", None)
                    if a_lat is None or a_lng is None:
                        continue
                    a_norm = norm_key(getattr(a, "name", "") or "")
                    if a_norm and (a_norm in target_norm or target_norm in a_norm):
                        return (float(a_lat), float(a_lng))

        if room.lat is not None and room.lng is not None:
            best_orig: Optional[tuple[float, float]] = None
            best_dist = float("inf")
            for a in anchors:
                a_lat = getattr(a, "lat", None)
                a_lng = getattr(a, "lng", None)
                if a_lat is None or a_lng is None:
                    continue
                d = haversine_km(float(room.lat), float(room.lng), float(a_lat), float(a_lng))
                if d < best_dist:
                    best_dist = d
                    best_orig = (float(a_lat), float(a_lng))
            if best_orig is not None:
                return best_orig

    if pref.lat is not None and pref.lng is not None:
        return (float(pref.lat), float(pref.lng))
    return None


def fetch_osrm_table(
    origin: tuple[float, float],
    destinations: Sequence[tuple[float, float]],
    *,
    base_url: str = DEFAULT_OSRM_BASE_URL,
    timeout: float = DEFAULT_OSRM_TIMEOUT,
    client: Optional[httpx.Client] = None,
) -> list[RouteResult]:
    """Gọi batch OSRM Table API cho 1 origin -> nhiều destinations.

    Lưu ý quan trọng: OSRM yêu cầu thứ tự tọa độ `{lng},{lat}` (ngược với Google Maps).
    Không bao giờ ném exception; lỗi mạng/timeout/JSON trả list toàn `None`.
    """
    n = len(destinations)
    if n == 0:
        return []

    orig_lat, orig_lng = float(origin[0]), float(origin[1])
    coords = [f"{orig_lng:.6f},{orig_lat:.6f}"]
    for d_lat, d_lng in destinations:
        coords.append(f"{float(d_lng):.6f},{float(d_lat):.6f}")

    clean_base = (base_url or DEFAULT_OSRM_BASE_URL).rstrip("/")
    url = f"{clean_base}/table/v1/driving/{';'.join(coords)}"
    params = {
        "sources": "0",
        "destinations": ";".join(str(i) for i in range(1, n + 1)),
        "annotations": "distance,duration",
    }
    headers = {"User-Agent": _USER_AGENT}

    try:
        if client is not None:
            resp = client.get(url, params=params, headers=headers, timeout=timeout)
        else:
            with httpx.Client(timeout=timeout) as temp_client:
                resp = temp_client.get(url, params=params, headers=headers)
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("OSRM Table API lỗi kết nối/timeout: %s", exc)
        return [None] * n

    if resp.status_code != 200:
        logger.warning("OSRM Table API trả HTTP %s", resp.status_code)
        return [None] * n

    try:
        payload = resp.json()
    except ValueError as exc:
        logger.warning("OSRM Table API JSON không hợp lệ: %s", exc)
        return [None] * n

    if not isinstance(payload, dict) or payload.get("code") != "Ok":
        logger.warning("OSRM Table API trả code=%s", payload.get("code") if isinstance(payload, dict) else "invalid")
        return [None] * n

    distances_mat = payload.get("distances")
    durations_mat = payload.get("durations")
    if (
        not isinstance(distances_mat, list)
        or not isinstance(durations_mat, list)
        or not distances_mat
        or not durations_mat
        or not isinstance(distances_mat[0], list)
        or not isinstance(durations_mat[0], list)
    ):
        return [None] * n

    dist_row = distances_mat[0]
    dur_row = durations_mat[0]
    results: list[RouteResult] = []
    for i in range(n):
        d = dist_row[i] if i < len(dist_row) else None
        t = dur_row[i] if i < len(dur_row) else None
        if (
            isinstance(d, (int, float))
            and not isinstance(d, bool)
            and isinstance(t, (int, float))
            and not isinstance(t, bool)
            and d > 0
            and t > 0
        ):
            results.append((float(d), float(t)))
        else:
            results.append(None)
    return results


def _is_sane_route(origin: tuple[float, float], dst: tuple[float, float], distance_m: float, duration_s: float) -> bool:
    if distance_m <= 0 or duration_s <= 0:
        return False
    straight_km = haversine_km(origin[0], origin[1], dst[0], dst[1])
    max_reasonable_km = max(50.0, straight_km * 5.0)
    return (distance_m / 1000.0) <= max_reasonable_km


def _apply_straight_fallback(room: RoomItem) -> RoomItem:
    if room.distance and room.distance_source is None:
        return room.model_copy(update={"distance_source": "straight"})
    return room


def _apply_road_result(room: RoomItem, distance_m: float, duration_s: float) -> RoomItem:
    dist_str, road_km, mins = format_road_distance(distance_m, duration_s)
    return room.model_copy(
        update={
            "distance": dist_str,
            "road_distance_km": road_km,
            "travel_time_min": mins,
            "distance_source": "road",
        }
    )


def enrich_rooms_road_distance(
    rooms: Sequence[RoomItem],
    pref: Optional[UserPreferenceState],
    *,
    fetcher: Optional[RouteFetcher] = None,
    enabled: Optional[bool] = None,
    base_url: Optional[str] = None,
    timeout: Optional[float] = None,
) -> list[RoomItem]:
    """Làm giàu danh sách phòng Top K với khoảng cách & thời gian đường bộ từ OSRM.

    - Giữ nguyên thứ hạng và dữ liệu khác.
    - Bỏ qua phòng đã có `distance_source == "road"` hoặc thiếu tọa độ.
    - Gom nhóm các phòng cùng origin để chỉ gọi 1 request OSRM Table API cho mỗi điểm mốc/ga.
    - Fallback an toàn về Haversine (`distance_source="straight"`) khi lỗi/timeout/kết quả bất thường.
    """
    if not rooms:
        return []
    settings = get_runtime_settings()
    is_enabled = settings.enable_road_distance if enabled is None else bool(enabled)
    if not is_enabled or pref is None or not pref.has_point:
        return list(rooms)

    eff_base_url = (base_url or settings.osrm_base_url or DEFAULT_OSRM_BASE_URL).rstrip("/")
    eff_timeout = float(settings.osrm_timeout if timeout is None else timeout)
    eff_fetcher: RouteFetcher = fetcher or (
        lambda orig, dests: fetch_osrm_table(orig, dests, base_url=eff_base_url, timeout=eff_timeout)
    )

    out: list[RoomItem] = list(rooms)
    groups: dict[tuple[float, float], list[tuple[int, tuple[float, float], tuple[float, float], _CACHE_KEY]]] = {}

    for idx, room in enumerate(out):
        if getattr(room, "distance_source", None) == "road":
            continue
        if room.lat is None or room.lng is None:
            out[idx] = _apply_straight_fallback(room)
            continue

        origin = _resolve_origin_for_room(room, pref)
        if origin is None:
            out[idx] = _apply_straight_fallback(room)
            continue

        dst = (float(room.lat), float(room.lng))
        cache_key = _RouteCache.make_key(origin, dst)
        cached = _ROUTE_CACHE.get(cache_key)
        if cached is not None and _is_sane_route(origin, dst, cached[0], cached[1]):
            out[idx] = _apply_road_result(room, cached[0], cached[1])
            continue

        origin_key = (round(origin[0], 4), round(origin[1], 4))
        groups.setdefault(origin_key, []).append((idx, origin, dst, cache_key))

    if not groups:
        return out

    def _fetch_group(
        items: list[tuple[int, tuple[float, float], tuple[float, float], _CACHE_KEY]],
    ) -> list[tuple[int, tuple[float, float], tuple[float, float], _CACHE_KEY, RouteResult]]:
        req_origin = items[0][1]
        req_dests = [it[2] for it in items]
        try:
            res_list = eff_fetcher(req_origin, req_dests)
        except Exception as exc:
            logger.warning("OSRM fetcher ném ngoại lệ ngoài dự kiến: %s", exc)
            res_list = [None] * len(items)
        return [
            (idx, orig, dst, ckey, res_list[pos] if pos < len(res_list) else None)
            for pos, (idx, orig, dst, ckey) in enumerate(items)
        ]

    group_lists = list(groups.values())
    if len(group_lists) == 1:
        batch_results = [_fetch_group(group_lists[0])]
    else:
        with ThreadPoolExecutor(max_workers=min(4, len(group_lists))) as pool:
            batch_results = list(pool.map(_fetch_group, group_lists))

    for group_res in batch_results:
        for idx, origin, dst, cache_key, route in group_res:
            if route is not None and _is_sane_route(origin, dst, route[0], route[1]):
                _ROUTE_CACHE.set(cache_key, route[0], route[1])
                out[idx] = _apply_road_result(out[idx], route[0], route[1])
            else:
                out[idx] = _apply_straight_fallback(out[idx])

    return out


__all__ = [
    "clear_route_cache",
    "enrich_rooms_road_distance",
    "fetch_osrm_table",
    "format_road_distance",
]
