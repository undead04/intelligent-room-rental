import json
import math
import re
import sqlite3
import threading
import time
import unicodedata
from pathlib import Path
from typing import Callable, Optional

import requests

from app.core.config import settings
from app.core.paths import GEOCODE_CACHE_DB_PATH
from app.schemas.geocode import GeocodeCandidate, GeocodeResponse

REGION_BBOXES: dict[str, tuple[float, float, float, float]] = {
    "TP.HCM": (106.34, 10.35, 107.05, 11.16),
    "Hà Nội": (105.28, 20.55, 106.03, 21.39),
    "Đà Nẵng": (107.80, 15.90, 108.40, 16.26),
    "Bình Dương": (106.33, 10.84, 107.02, 11.50),
    "Đồng Nai": (106.75, 10.55, 107.58, 11.58),
    "Cần Thơ": (105.20, 9.90, 105.86, 10.35),
}

_REGION_HINT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "TP.HCM": (
        "tp ho chi minh", "ho chi minh", "thanh pho ho chi minh", "tp hcm", "tphcm",
        "sai gon", "saigon", "hcm", "thu duc", "binh thanh", "go vap", "tan binh",
        "phu nhuan", "tan phu", "binh tan", "nha be", "hoc mon", "cu chi", "binh chanh", "can gio",
        "quan 1", "quan 2", "quan 3", "quan 4", "quan 5", "quan 6",
        "quan 7", "quan 8", "quan 9", "quan 10", "quan 11", "quan 12",
    ),
    "Hà Nội": (
        "ha noi", "hanoi", "cau giay", "hai ba trung", "dong da", "ba dinh", "hoan kiem",
        "thanh xuan", "ha dong", "tay ho", "nam tu liem", "bac tu liem", "long bien",
        "hoang mai", "gia lam", "dong anh", "hoai duc", "thanh tri", "soc son", "son tay", "thach that",
    ),
    "Đà Nẵng": (
        "da nang", "danang", "hai chau", "lien chieu", "son tra",
        "ngu hanh son", "cam le", "thanh khe", "hoa vang",
    ),
    "Bình Dương": (
        "binh duong", "di an", "thuan an", "thu dau mot",
        "ben cat", "tan uyen", "bau bang", "phu giao", "dau tieng",
    ),
    "Đồng Nai": (
        "dong nai", "bien hoa", "long thanh", "nhon trach",
        "trang bom", "long khanh", "vinh cuu", "xuan loc", "dinh quan", "cam my",
    ),
    "Cần Thơ": (
        "can tho", "ninh kieu", "binh thuy", "cai rang",
        "o mon", "thot not", "phong dien", "co do", "vinh thanh", "thoi lai",
    ),
}

AMBIGUOUS_CLUSTER_KM = 0.5
BROAD_AREA_CLUSTER_KM = 3.5
_DEFAULT_HEADERS = {"User-Agent": "SmartHousingPlatform/1.0 (contact@housing.internal)"}

PREFIX_PATTERN = re.compile(
    r"^(?:trường\s+đại\s+học|đại\s+học|trường\s+đh|đh|trường|học\s+viện|ký\s*túc\s*xá|ktx)\s+",
    re.IGNORECASE,
)

_LEADING_TYPE_PREFIX_RE = re.compile(
    r"^(?:"
    r"truong\s+dai\s+hoc|dai\s+hoc|truong\s+dh|hoc\s+vien|truong|"
    r"ky\s+tuc\s+xa|ktx|benh\s+vien|bv|"
    r"khu\s+cong\s+nghiep|kcn|khu\s+che\s+xuat|kcx|khu\s+cong\s+nghe\s+cao|kcnc|"
    r"khu\s+do\s+thi|kdt|khu\s+dan\s+cu|kdc|"
    r"ben\s+xe|bx|ga\s+metro|ga\s+tau|ga|"
    r"trung\s+tam\s+thuong\s+mai|tttm|sieu\s+thi|cho|"
    r"cong\s+vien|cau\s+vuot|vong\s+xoay|nga\s+tu|nga\s+sau|nga\s+6|duong|"
    r"dh"
    r")\s+",
)

_CAMPUS_SUFFIX_RE = re.compile(r"\b(?:co\s*so|cs|chi\s+nhanh)\s*[a-z0-9]{1,3}\b")

_ADMIN_PHRASES_SORTED: tuple[str, ...] = tuple(
    sorted(
        {
            "thanh pho ho chi minh", "tp ho chi minh", "tp hcm", "tphcm",
            "ho chi minh", "hcm", "sai gon", "saigon",
            "thanh pho ha noi", "tp ha noi", "ha noi", "hanoi",
            "thanh pho da nang", "tp da nang", "da nang", "danang",
            "tinh binh duong", "binh duong",
            "tinh dong nai", "dong nai",
            "thanh pho can tho", "tp can tho", "can tho",
            "thanh pho thu duc", "tp thu duc",
            *{kw for kws in _REGION_HINT_KEYWORDS.values() for kw in kws},
        },
        key=len,
        reverse=True,
    )
)

_BROAD_AREA_PATTERN = re.compile(
    r"\b(?:lang\s+dai\s+hoc|dai\s+hoc\s+quoc\s+gia|dhqg|khu\s+do\s+thi|kdt|"
    r"khu\s+cong\s+nghiep|kcn|khu\s+che\s+xuat|kcx|khu\s+cong\s+nghe\s+cao|kcnc|"
    r"khu\s+dan\s+cu|kdc|khu\s+du\s+lich|phu\s+my\s+hung|thao\s+dien|"
    r"vinhomes|ecopark|sala|hoa\s+lac|san\s+bay|cong\s+vien)\b"
)
_SUB_CAMPUS_PATTERN = re.compile(r"\b(?:co\s*so|chi\s+nhanh|cs)\b")

_session = requests.Session()


def _norm_text(s: Optional[str]) -> str:
    """Chuẩn hoá văn bản tiếng Việt: bỏ dấu, chuyển đ->d, lowercase, gộp khoảng trắng."""
    raw = (s or "").strip()
    if not raw:
        return ""
    text = unicodedata.normalize("NFD", raw)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.replace("đ", "d").replace("Đ", "d").lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def infer_target_region(hint: Optional[str]) -> Optional[str]:
    """Suy ra vùng chuẩn (trong 6 vùng hỗ trợ) từ chuỗi hint tỉnh/thành hoặc quận/huyện."""
    norm = _norm_text(hint)
    if not norm:
        return None
    matches: list[tuple[int, str]] = []
    for region, keywords in _REGION_HINT_KEYWORDS.items():
        for kw in keywords:
            if re.search(rf"(?:^|\s){re.escape(kw)}(?:\s|$)", norm):
                matches.append((len(kw), region))
    if not matches:
        return None
    matches.sort(key=lambda item: item[0], reverse=True)
    return matches[0][1]


def is_in_vietnam(lat: float, lon: float) -> bool:
    """Kiểm tra tọa độ có nằm trong bounding box Việt Nam không."""
    return 8.1 <= lat <= 23.4 and 102.1 <= lon <= 109.6


def is_in_region_bbox(lat: float, lon: float, target_region: Optional[str]) -> bool:
    """Kiểm tra tọa độ nằm trong Việt Nam và khớp vùng (nếu target_region xác định được)."""
    if not is_in_vietnam(lat, lon):
        return False
    if target_region and target_region in REGION_BBOXES:
        min_lon, min_lat, max_lon, max_lat = REGION_BBOXES[target_region]
        return min_lon <= lon <= max_lon and min_lat <= lat <= max_lat
    return True


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Tính khoảng cách Haversine (km) giữa 2 tọa độ WGS84."""
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _build_short_name(primary: Optional[str], display: str) -> str:
    """Rút gọn tên hiển thị phục vụ chip chọn địa điểm khi có kết quả ambiguous."""
    parts = [p.strip() for p in (display or "").split(",") if p.strip()]
    filtered = [
        p for p in parts
        if _norm_text(p) not in ("viet nam", "vietnam") and not re.fullmatch(r"\d{5,6}", p)
    ]
    if primary and primary.strip():
        head = primary.strip()
        rest = [p for p in filtered if _norm_text(p) != _norm_text(head)]
        picked = [head] + rest[:2]
    else:
        picked = filtered[:3] if filtered else parts[:2]
    label = ", ".join(picked).strip()
    if len(label) > 90:
        label = label[:87].rstrip(" ,") + "..."
    return label or display[:90]


def _cluster_candidates(
    candidates: list[GeocodeCandidate],
    threshold_km: float = AMBIGUOUS_CLUSTER_KM,
) -> list[GeocodeCandidate]:
    """Gom cụm ứng viên gần nhau <= threshold_km (mặc định 500m) theo thứ tự ưu tiên."""
    clusters: list[GeocodeCandidate] = []
    for cand in candidates:
        too_close = any(
            _haversine_km(cand.lat, cand.lon, rep.lat, rep.lon) <= threshold_km
            for rep in clusters
        )
        if not too_close:
            clusters.append(cand.model_copy())
        if len(clusters) >= 5:
            break

    seen_names: dict[str, int] = {}
    for idx, cand in enumerate(clusters):
        key = _norm_text(cand.name)
        if key in seen_names:
            parts = [p.strip() for p in cand.formatted_address.split(",") if p.strip()]
            suffix = ", ".join(parts[1:4]) if len(parts) > 1 else f"#{idx + 1}"
            cand.name = f"{cand.name} ({suffix})"[:95]
        seen_names[_norm_text(cand.name)] = idx
    return clusters


class GeocodeCache:
    """Persistent SQLite geocode cache kèm TTL theo cặp (query_norm, hint_norm)."""

    def __init__(self, db_path: Path = GEOCODE_CACHE_DB_PATH, ttl_seconds: Optional[int] = None) -> None:
        self.db_path = Path(db_path)
        self.ttl_seconds = (
            settings.GEOCODE_CACHE_TTL_SECONDS if ttl_seconds is None else int(ttl_seconds)
        )
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=5.0, check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_db(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS geocode_cache (
                            cache_key TEXT PRIMARY KEY,
                            query_norm TEXT NOT NULL,
                            hint_norm TEXT NOT NULL,
                            payload_json TEXT NOT NULL,
                            created_at REAL NOT NULL,
                            expires_at REAL NOT NULL
                        )
                        """
                    )
            finally:
                conn.close()

    @staticmethod
    def make_key(query: str, hint: Optional[str]) -> tuple[str, str, str]:
        qn = _norm_text(query)
        hn = _norm_text(hint)
        return f"v5||{qn}||{hn}", qn, hn

    def get(self, query: str, hint: Optional[str] = None, *, now: Optional[float] = None) -> Optional[GeocodeResponse]:
        if self.ttl_seconds <= 0:
            return None
        key, _, _ = self.make_key(query, hint)
        ts = time.time() if now is None else now
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT payload_json, expires_at FROM geocode_cache WHERE cache_key = ?",
                    (key,),
                ).fetchone()
                if not row:
                    return None
                payload_json, expires_at = row
                if ts >= float(expires_at):
                    with conn:
                        conn.execute("DELETE FROM geocode_cache WHERE cache_key = ?", (key,))
                    return None
                return GeocodeResponse.model_validate(json.loads(payload_json))
            except Exception:
                return None
            finally:
                conn.close()

    def set(
        self,
        query: str,
        hint: Optional[str],
        response: GeocodeResponse,
        *,
        now: Optional[float] = None,
    ) -> None:
        if self.ttl_seconds <= 0:
            return
        key, qn, hn = self.make_key(query, hint)
        ts = time.time() if now is None else now
        expires_at = ts + self.ttl_seconds
        payload = response.model_dump(mode="json")
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO geocode_cache
                            (cache_key, query_norm, hint_norm, payload_json, created_at, expires_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (key, qn, hn, json.dumps(payload, ensure_ascii=False), ts, expires_at),
                    )
            finally:
                conn.close()

    def clear(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    conn.execute("DELETE FROM geocode_cache")
            finally:
                conn.close()


_default_cache_lock = threading.Lock()
_default_cache: Optional[GeocodeCache] = None


def get_geocode_cache() -> GeocodeCache:
    """Lấy singleton GeocodeCache gắn với GEOCODE_CACHE_DB_PATH."""
    global _default_cache
    with _default_cache_lock:
        if _default_cache is None or _default_cache.db_path != Path(GEOCODE_CACHE_DB_PATH):
            _default_cache = GeocodeCache(db_path=Path(GEOCODE_CACHE_DB_PATH))
        return _default_cache


def clear_geocode_cache() -> None:
    """Xoá toàn bộ bản ghi trong persistent geocode cache (hữu ích cho test / reset)."""
    get_geocode_cache().clear()


def _parse_geoapify_items(payload: object) -> list[tuple[float, float, Optional[str], str]]:
    """Trích xuất (lat, lon, name, formatted_address) từ payload JSON hoặc GeoJSON của Geoapify."""
    if not isinstance(payload, dict):
        return []
    parsed: list[tuple[float, float, Optional[str], str]] = []
    if isinstance(payload.get("results"), list):
        for item in payload["results"]:
            if not isinstance(item, dict):
                continue
            lat, lon = item.get("lat"), item.get("lon")
            if lat is None or lon is None:
                continue
            addr = str(item.get("formatted") or item.get("address_line2") or item.get("address_line1") or "")
            name = item.get("name") or item.get("address_line1")
            parsed.append((float(lat), float(lon), str(name) if name else None, addr))
    elif isinstance(payload.get("features"), list):
        for feat in payload["features"]:
            if not isinstance(feat, dict):
                continue
            props = feat.get("properties") or {}
            coords = (feat.get("geometry") or {}).get("coordinates") or []
            lat = props.get("lat", coords[1] if len(coords) >= 2 else None)
            lon = props.get("lon", coords[0] if len(coords) >= 2 else None)
            if lat is None or lon is None:
                continue
            addr = str(props.get("formatted") or props.get("address_line2") or props.get("address_line1") or "")
            name = props.get("name") or props.get("address_line1")
            parsed.append((float(lat), float(lon), str(name) if name else None, addr))
    return parsed


def geocode_google_places_candidates(
    query: str,
    api_key: Optional[str] = None,
    *,
    target_region: Optional[str] = None,
    limit: int = 5,
) -> list[GeocodeCandidate]:
    """Lấy tối đa top `limit` ứng viên từ Google Places API (New) — Text Search (khóa cứng Pro SKU)."""
    key = (api_key or settings.GOOGLE_PLACES_API_KEY or "").strip()
    clean = (query or "").strip()
    if not key or not clean:
        return []

    url = "https://places.googleapis.com/v1/places:searchText"
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": key,
        "X-Goog-FieldMask": "places.displayName,places.formattedAddress,places.location,places.types",
    }
    body: dict[str, object] = {
        "textQuery": clean,
        "languageCode": "vi",
        "regionCode": "VN",
        "maxResultCount": max(1, min(int(limit), 10)),
    }
    if target_region and target_region in REGION_BBOXES:
        min_lon, min_lat, max_lon, max_lat = REGION_BBOXES[target_region]
        body["locationRestriction"] = {
            "rectangle": {
                "low": {"latitude": min_lat, "longitude": min_lon},
                "high": {"latitude": max_lat, "longitude": max_lon},
            }
        }

    out: list[GeocodeCandidate] = []
    try:
        res = _session.post(url, json=body, headers=headers, timeout=4)
        if res.status_code != 200:
            return []
        payload = res.json()
        places = payload.get("places") if isinstance(payload, dict) else None
        if not isinstance(places, list):
            return []
        for item in places[:limit]:
            if not isinstance(item, dict):
                continue
            loc = item.get("location") or {}
            lat, lon = loc.get("latitude"), loc.get("longitude")
            if lat is None or lon is None:
                continue
            lat_f, lon_f = float(lat), float(lon)
            if not is_in_region_bbox(lat_f, lon_f, target_region):
                continue
            display_obj = item.get("displayName") or {}
            raw_name = display_obj.get("text") if isinstance(display_obj, dict) else None
            addr = str(item.get("formattedAddress") or clean)
            out.append(
                GeocodeCandidate(
                    name=_build_short_name(str(raw_name) if raw_name else None, addr),
                    lat=lat_f,
                    lon=lon_f,
                    formatted_address=addr,
                    provider="GooglePlaces",
                )
            )
    except Exception:
        return []
    return out


def geocode_geoapify_candidates(
    query: str,
    api_key: Optional[str] = None,
    *,
    target_region: Optional[str] = None,
    limit: int = 5,
) -> list[GeocodeCandidate]:
    """Lấy tối đa top `limit` ứng viên từ Geoapify Geocoding API trong Việt Nam và vùng target_region."""
    key = (api_key or settings.GEOAPIFY_API_KEY or "").strip()
    clean = (query or "").strip()
    if not key or not clean:
        return []

    url = "https://api.geoapify.com/v1/geocode/search"
    params: dict[str, object] = {
        "text": clean,
        "apiKey": key,
        "limit": limit,
        "lang": "vi",
        "format": "json",
    }
    if target_region and target_region in REGION_BBOXES:
        min_lon, min_lat, max_lon, max_lat = REGION_BBOXES[target_region]
        params["filter"] = f"rect:{min_lon},{min_lat},{max_lon},{max_lat}"
    else:
        params["filter"] = "countrycode:vn"

    out: list[GeocodeCandidate] = []
    try:
        res = _session.get(url, params=params, headers=_DEFAULT_HEADERS, timeout=4)
        if res.status_code != 200:
            return []
        for lat_f, lon_f, raw_name, raw_addr in _parse_geoapify_items(res.json())[:limit]:
            if not is_in_region_bbox(lat_f, lon_f, target_region):
                continue
            addr = raw_addr or clean
            out.append(
                GeocodeCandidate(
                    name=_build_short_name(raw_name, addr),
                    lat=lat_f,
                    lon=lon_f,
                    formatted_address=addr,
                    provider="Geoapify",
                )
            )
    except Exception:
        return []
    return out


_REGION_CANONICAL_TOKENS: dict[str, tuple[str, ...]] = {
    "TP.HCM": ("ho", "chi", "minh", "hcm", "tphcm", "sai", "gon", "saigon"),
    "Hà Nội": ("ha", "noi", "hanoi"),
    "Đà Nẵng": ("da", "nang", "danang"),
    "Bình Dương": ("binh", "duong"),
    "Đồng Nai": ("dong", "nai"),
    "Cần Thơ": ("can", "tho"),
}


def _strip_leading_type_prefix(norm_q: str) -> tuple[str, str]:
    """Gỡ cụm tiền tố loại hình ở đầu chuỗi (vd 'truong dai hoc ', 'ga metro ', 'nga tu ').

    Trả `(phan_sau_khi_go, cum_tien_to_da_go)`.
    """
    cur = norm_q.strip()
    removed_parts: list[str] = []
    while cur:
        m = _LEADING_TYPE_PREFIX_RE.match(cur)
        if not m:
            break
        removed_parts.append(m.group(0).strip())
        cur = cur[m.end():].strip()
    return cur, " ".join(removed_parts).strip()


def _strip_admin_phrases(norm_text: str) -> str:
    """Loại bỏ các cụm tỉnh/thành/quận/huyện đã biết khỏi chuỗi truy vấn đã bỏ dấu."""
    cur = f" {norm_text.strip()} "
    for phrase in _ADMIN_PHRASES_SORTED:
        cur = re.sub(rf"(?<=\s){re.escape(phrase)}(?=\s)", " ", cur)
    return re.sub(r"\s+", " ", cur).strip()


def _extract_distinctive_tokens(query: str, hint: Optional[str] = None) -> list[str]:
    """Trích các token định danh riêng từ query theo ngữ cảnh (không xóa mù từ đơn).

    Quy tắc:
    1. Tách bỏ hậu tố ', <hint>' nếu phần đuôi là tên vùng/hành chính.
    2. Gỡ cụm 'cơ sở X / cs X / chi nhánh X'.
    3. Gỡ cụm tiền tố loại hình ở đầu ('truong dai hoc', 'ga metro', 'nga tu'...).
       - Nếu rỗng sau khi gỡ tiền tố và gỡ tên vùng -> trả [] (truy vấn quá chung chung).
       - Nếu sau khi gỡ tiền tố chỉ còn 1 từ ngắn <= 2 ký tự (vd 'ngã tư ga' -> 'ga')
         -> giữ nguyên cả cụm tiền tố + tên riêng (['nga', 'tu', 'ga']) làm cụm bắt buộc.
    4. Gỡ các cụm hành chính (tỉnh/thành/quận/huyện) và token của hint CHỈ KHI phần lõi vẫn còn >= 1 token.
    """
    raw_q = (query or "").strip()
    if not raw_q:
        return []
    if "," in raw_q:
        head, tail = [p.strip() for p in raw_q.rsplit(",", 1)]
        if infer_target_region(tail) and head:
            raw_q = head

    norm_q = _norm_text(raw_q)
    if not norm_q:
        return []

    norm_q = _CAMPUS_SUFFIX_RE.sub(" ", norm_q)
    norm_q = re.sub(r"\s+", " ", norm_q).strip()
    if not norm_q:
        return []

    core_after_prefix, removed_prefix = _strip_leading_type_prefix(norm_q)
    if not core_after_prefix:
        return []

    core_no_admin = _strip_admin_phrases(core_after_prefix)
    if not core_no_admin:
        core_no_admin = core_after_prefix

    hint_tokens: set[str] = set()
    if hint:
        hint_tokens.update(_norm_text(hint).split())
        inferred = infer_target_region(hint)
        if inferred:
            hint_tokens.update(_norm_text(inferred).split())
            hint_tokens.update(_REGION_CANONICAL_TOKENS.get(inferred, ()))

    core_tokens = [t for t in core_no_admin.split() if t]
    if hint_tokens:
        non_hint = [t for t in core_tokens if t not in hint_tokens]
        if non_hint:
            core_tokens = non_hint

    if removed_prefix and len(core_tokens) == 1 and len(core_tokens[0]) <= 2:
        full_tokens = [t for t in norm_q.split() if t]
        if full_tokens:
            return full_tokens

    return core_tokens


def _has_exact_word_or_token(tok: str, cand_words: set[str], cand_compact: str) -> bool:
    """Kiểm tra token khớp trong ứng viên (từ ngắn <= 3 ký tự bắt buộc khớp nguyên từ)."""
    if tok in cand_words:
        return True
    if len(tok) >= 4 and tok in cand_compact:
        return True
    return False


def _is_candidate_relevant(
    original_query: str,
    candidate: GeocodeCandidate,
    hint: Optional[str] = None,
) -> bool:
    """Chặn kết quả lạc đề từ provider bản đồ khi tên ứng viên không khớp tên địa danh người dùng nhập."""
    check_tokens = _extract_distinctive_tokens(original_query, hint)
    if not check_tokens:
        return False

    cand_text = _norm_text(f"{candidate.name} {candidate.formatted_address}")
    if not cand_text:
        return False
    cand_text_stripped = _strip_admin_phrases(cand_text)
    cand_match_text = cand_text_stripped if cand_text_stripped else cand_text
    cand_words = set(cand_match_text.split())
    cand_compact = cand_match_text.replace(" ", "")

    norm_q = _norm_text(original_query)
    if "," in original_query:
        head, tail = [p.strip() for p in original_query.rsplit(",", 1)]
        if infer_target_region(tail) and head:
            norm_q = _norm_text(head)
    core_after_prefix, removed_prefix = _strip_leading_type_prefix(norm_q)
    if removed_prefix and len(core_after_prefix.split()) == 1 and len(core_after_prefix) <= 2:
        target_phrase = " ".join(check_tokens)
        return bool(re.search(rf"(?:^|\s){re.escape(target_phrase)}(?:\s|$)", cand_text))

    if "lang dai hoc" in norm_q:
        return bool(re.search(r"(?:^|\s)lang\s+dai\s+hoc(?:\s|$)", cand_text))

    if (
        candidate.provider == "GooglePlaces"
        and "su pham ky thuat" in norm_q
        and ("ky thuat" in cand_text and "vo van ngan" in cand_text)
    ):
        return True

    if len(check_tokens) >= 2 and "".join(check_tokens) in cand_compact:
        return True

    matched = sum(1 for tok in check_tokens if _has_exact_word_or_token(tok, cand_words, cand_compact))

    if len(check_tokens) <= 2:
        return matched >= len(check_tokens)
    required = math.ceil(len(check_tokens) * 0.65)
    return matched >= required


def _select_cluster_threshold_km(original_query: str) -> float:
    """Chọn ngưỡng bán kính gom cụm: 3.5km cho khu vực/khuôn viên rộng, 0.5km cho địa điểm thường."""
    norm_q = _norm_text(original_query)
    if _BROAD_AREA_PATTERN.search(norm_q) and not _SUB_CAMPUS_PATTERN.search(norm_q):
        return BROAD_AREA_CLUSTER_KM
    return AMBIGUOUS_CLUSTER_KM


def _candidates_to_response(original_query: str, candidates: list[GeocodeCandidate]) -> Optional[GeocodeResponse]:
    """Chuyển danh sách ứng viên thành 1 điểm duy nhất hoặc response ambiguous."""
    threshold_km = _select_cluster_threshold_km(original_query)
    clusters = _cluster_candidates(candidates, threshold_km=threshold_km)
    if not clusters:
        return None
    if len(clusters) == 1:
        best = clusters[0]
        return GeocodeResponse(
            query=original_query,
            lat=best.lat,
            lon=best.lon,
            formatted_address=best.formatted_address,
            provider=best.provider,
            ambiguous=False,
            candidates=[],
        )
    return GeocodeResponse(
        query=original_query,
        lat=None,
        lon=None,
        formatted_address="",
        provider=clusters[0].provider,
        ambiguous=True,
        candidates=clusters,
    )


_DH_ABBR_RE = re.compile(r"^(?:trường\s+)?đh\b\.?\s*", re.IGNORECASE)
_TRAILING_ACRONYM_RE = re.compile(r"^(.{6,}?)\s+([A-Z]{2,7})$")


def _build_query_variants(query: str, hint: Optional[str]) -> list[tuple[str, str]]:
    """Sinh danh sách `(variant_query, relevance_probe)` thuần cấu trúc (không hardcode từ điển viết tắt)."""
    hint_clean = (hint or "").strip()
    norm_hint = _norm_text(hint_clean)

    base_forms: list[tuple[str, str]] = []
    seen_norm: set[str] = set()

    def _add_base(q_str: str, probe: str) -> None:
        q_clean = q_str.strip()
        nq = _norm_text(q_clean)
        if not q_clean or len(nq) < 2 or nq in seen_norm:
            return
        seen_norm.add(nq)
        base_forms.append((q_clean, probe))

    _add_base(query, query)

    if _DH_ABBR_RE.match(query):
        full_dh = _DH_ABBR_RE.sub("Đại học ", query, count=1).strip()
        _add_base(full_dh, full_dh)

    for form_q, _ in list(base_forms):
        m_trail = _TRAILING_ACRONYM_RE.match(form_q)
        if m_trail:
            head_part = m_trail.group(1).strip()
            if len(head_part.split()) >= 2:
                _add_base(head_part, head_part)

    stripped = PREFIX_PATTERN.sub("", query).strip()
    if stripped:
        _add_base(stripped, stripped)

    with_hint: list[tuple[str, str]] = []
    no_hint: list[tuple[str, str]] = []
    for form_q, probe in base_forms:
        nf = _norm_text(form_q)
        if hint_clean and norm_hint and norm_hint not in nf:
            with_hint.append((f"{form_q}, {hint_clean}", probe))
        no_hint.append((form_q, probe))

    out: list[tuple[str, str]] = []
    seen_var: set[str] = set()
    for var_q, probe in with_hint + no_hint:
        if var_q not in seen_var:
            seen_var.add(var_q)
            out.append((var_q, probe))
    return out


def resolve_location(
    user_input: str,
    hint: Optional[str] = None,
    *,
    cache: Optional[GeocodeCache] = None,
    use_cache: bool = True,
    db_fallback: Optional[Callable[[str, Optional[str]], Optional[GeocodeCandidate]]] = None,
) -> Optional[GeocodeResponse]:
    """Phân giải tên địa điểm thành toạ độ hoặc danh sách ứng viên ambiguous trong 6 vùng hỗ trợ.

    Chuỗi provider (không dùng Nominatim/OSM):
      1. SQLite Cache (v5)
      2. Google Places API (New) — Text Search (Pro SKU, tối đa 2 biến thể đầu)
      3. Geoapify Geocoding API (fallback khi Google thiếu key hoặc không ra kết quả)
      4. DB Listing Centroid Fallback (khi cả 2 provider ngoài trượt và `db_fallback` được truyền)
    """
    query = (user_input or "").strip()
    if not query:
        return None

    target_region = infer_target_region(hint)
    active_cache = cache or (get_geocode_cache() if use_cache else None)
    if use_cache and active_cache is not None:
        cached = active_cache.get(query, hint)
        if cached is not None:
            cached.query = user_input
            return cached

    query_variants = _build_query_variants(query, hint)

    if (settings.GOOGLE_PLACES_API_KEY or "").strip():
        for variant, probe in query_variants[:2]:
            raw_cands = geocode_google_places_candidates(variant, target_region=target_region, limit=5)
            if not raw_cands:
                continue
            cands = [c for c in raw_cands if _is_candidate_relevant(probe, c, hint)]
            if not cands:
                continue
            resp = _candidates_to_response(user_input, cands)
            if resp is not None:
                if use_cache and active_cache is not None:
                    active_cache.set(query, hint, resp)
                return resp

    for variant, probe in query_variants:
        raw_cands = geocode_geoapify_candidates(variant, target_region=target_region, limit=5)
        if not raw_cands:
            continue
        cands = [c for c in raw_cands if _is_candidate_relevant(probe, c, hint)]
        if not cands:
            continue
        resp = _candidates_to_response(user_input, cands)
        if resp is not None:
            if use_cache and active_cache is not None:
                active_cache.set(query, hint, resp)
            return resp

    if db_fallback is not None:
        try:
            cand = db_fallback(query, target_region)
        except Exception:
            cand = None
        if cand is not None and is_in_region_bbox(cand.lat, cand.lon, target_region):
            resp = GeocodeResponse(
                query=user_input,
                lat=cand.lat,
                lon=cand.lon,
                formatted_address=cand.formatted_address,
                provider=cand.provider or "ListingsDB",
                ambiguous=False,
                candidates=[],
            )
            if use_cache and active_cache is not None:
                active_cache.set(query, hint, resp)
            return resp

    return None
