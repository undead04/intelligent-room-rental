import math
import re
import statistics
from typing import Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.listing import Listing
from app.models.location import City, District, Ward
from app.models.room_type import RoomType


def _active_listing_filter():
    """Bộ lọc tin đăng công khai còn hiệu lực (active và chưa bị gỡ)."""
    return (Listing.is_active == True) & (Listing.status.is_(None) | (func.lower(Listing.status) == "active"))



class LocationRepository:
    def __init__(self, db: Session):
        self.db = db

    def cities(self, search: Optional[str]) -> list[City]:
        query = self.db.query(City)
        if search:
            query = query.filter(City.name.ilike(f"%{search}%"))
        return query.order_by(City.name).all()

    def districts(self, city_id: Optional[int], search: Optional[str]) -> list[District]:
        query = self.db.query(District)
        if city_id is not None:
            query = query.filter(District.city_id == city_id)
        if search:
            query = query.filter(District.name.ilike(f"%{search}%"))
        return query.order_by(District.name).all()

    def wards(self, district_id: Optional[int], search: Optional[str]) -> list[Ward]:
        query = self.db.query(Ward)
        if district_id is not None:
            query = query.filter(Ward.district_id == district_id)
        if search:
            query = query.filter(Ward.name.ilike(f"%{search}%"))
        return query.order_by(Ward.name).all()

    def room_types(self, search: Optional[str]) -> list[RoomType]:
        query = self.db.query(RoomType)
        if search:
            query = query.filter(RoomType.name.ilike(f"%{search}%"))
        return query.order_by(RoomType.id).all()

    def nearby_locations(
        self,
        lat: Optional[float] = None,
        lng: Optional[float] = None,
        district_id: Optional[int] = None,
        ward_id: Optional[int] = None,
        city_id: Optional[int] = None,
        radius_km: float = 12.0,
        limit: int = 4,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        room_type: Optional[str] = None,
        amenities: Optional[list[str]] = None,
    ) -> list[dict]:
        """Truy vấn các quận/phường lân cận dựa trên toạ độ hoặc ID hành chính và thống kê phòng trọ thực tế.
        Hỗ trợ lọc số phòng trống và khoảng giá min-max theo điều kiện bắt buộc của người dùng.
        """
        target_lat, target_lng = lat, lng
        if (target_lat is None or target_lng is None) and ward_id:
            c = self.db.query(func.avg(Listing.lat), func.avg(Listing.lng)).filter(Listing.ward_id == ward_id, _active_listing_filter()).first()
            if c and c[0] is not None:
                target_lat, target_lng = float(c[0]), float(c[1])
        if (target_lat is None or target_lng is None) and district_id:
            c = self.db.query(func.avg(Listing.lat), func.avg(Listing.lng)).filter(Listing.district_id == district_id, _active_listing_filter()).first()
            if c and c[0] is not None:
                target_lat, target_lng = float(c[0]), float(c[1])
        if (target_lat is None or target_lng is None) and city_id:
            c = self.db.query(func.avg(Listing.lat), func.avg(Listing.lng)).filter(Listing.region_id == city_id, _active_listing_filter()).first()
            if c and c[0] is not None:
                target_lat, target_lng = float(c[0]), float(c[1])

        if target_lat is None or target_lng is None:
            return []

        dist_km = 6371.0 * 2.0 * func.asin(
            func.sqrt(
                func.pow(func.sin(func.radians(func.avg(Listing.lat) - target_lat) / 2.0), 2)
                + func.cos(func.radians(target_lat))
                * func.cos(func.radians(func.avg(Listing.lat)))
                * func.pow(func.sin(func.radians(func.avg(Listing.lng) - target_lng) / 2.0), 2)
            )
        )

        has_mandatory = bool(max_price is not None or min_price is not None or room_type or amenities)

        def _apply_filters(q):
            if min_price is not None:
                q = q.filter(Listing.price_vnd >= min_price)
            if max_price is not None:
                q = q.filter(Listing.price_vnd <= max_price)
            if room_type:
                clean = room_type.value if hasattr(room_type, "value") else str(room_type).strip().upper()
                if clean == "BOARDING_HOUSE":
                    clean = "ROOM"
                clean_map = {"ROOM": 1, "STUDIO": 2, "APARTMENT": 3, "SLEEPBOX": 4, "WHOLE_HOUSE": 5}
                rt_id = clean_map.get(clean) if clean in clean_map else (int(clean) if clean.isdigit() else None)
                if rt_id is not None:
                    q = q.filter(Listing.room_type_id == rt_id)
            if amenities:
                from sqlalchemy import Float, cast, or_

                for am in amenities:
                    clean_code = str(getattr(am, "value", am)).strip().lower()
                    if clean_code == "safe_area":
                        c_safe = func.coalesce(cast(Listing.concept_scores.op("->>")("safe_area"), Float), 0.0) >= 0.5
                        c_cam = func.coalesce(cast(Listing.concept_scores.op("->>")("camera"), Float), 0.0) >= 0.5
                        c_lock = func.coalesce(cast(Listing.concept_scores.op("->>")("fingerprint_lock"), Float), 0.0) >= 0.5
                        c_guard = func.coalesce(cast(Listing.concept_scores.op("->>")("guard"), Float), 0.0) >= 0.5
                        c_score = func.coalesce(Listing.safety_score, 0.0) >= 0.7
                        q = q.filter(or_(c_safe, c_cam, c_lock, c_guard, c_score))
                    elif clean_code == "furniture":
                        c_furn = func.coalesce(cast(Listing.concept_scores.op("->>")("furniture"), Float), 0.0) >= 0.5
                        c_code = Listing.furnishing_code.in_([1, 2])
                        q = q.filter(or_(c_furn, c_code))
                    else:
                        q = q.filter(
                            func.coalesce(cast(Listing.concept_scores.op("->>")(clean_code), Float), 0.0) >= 0.5
                        )
            return q

        results: list[dict] = []
        is_filtered = False

        if ward_id or radius_km <= 6.0:
            def _build_wq(filtered: bool):
                wq = (
                    self.db.query(
                        Ward.id,
                        Ward.name,
                        District.name.label("parent_name"),
                        func.count(Listing.id).label("total_listings"),
                        func.min(Listing.price_vnd).label("min_price_vnd"),
                        func.max(Listing.price_vnd).label("max_price_vnd"),
                        func.avg(Listing.price_vnd).label("avg_price_vnd"),
                        dist_km.label("distance_km"),
                    )
                    .join(District, Ward.district_id == District.id)
                    .join(Listing, Listing.ward_id == Ward.id)
                    .filter(Listing.lat.isnot(None), Listing.lng.isnot(None), _active_listing_filter())
                )
                if ward_id:
                    wq = wq.filter(Ward.id != ward_id)
                if filtered:
                    wq = _apply_filters(wq)
                return (
                    wq.group_by(Ward.id, Ward.name, District.name)
                    .having(dist_km <= radius_km, func.count(Listing.id) > 0)
                    .order_by(dist_km.asc())
                    .limit(limit)
                    .all()
                )

            w_rows = _build_wq(filtered=True) if has_mandatory else []
            if w_rows:
                is_filtered = True
            else:
                w_rows = _build_wq(filtered=False)

            for r in w_rows:
                results.append({
                    "id": r.id,
                    "name": r.name,
                    "level": "ward",
                    "parent_name": r.parent_name,
                    "distance_km": round(float(r.distance_km), 1),
                    "total_listings": int(r.total_listings),
                    "min_price_vnd": float(r.min_price_vnd) if r.min_price_vnd is not None else 0.0,
                    "max_price_vnd": float(r.max_price_vnd) if r.max_price_vnd is not None else (float(r.min_price_vnd) if r.min_price_vnd is not None else 0.0),
                    "avg_price_vnd": float(r.avg_price_vnd) if r.avg_price_vnd is not None else 0.0,
                    "is_filtered": is_filtered,
                })

        if not results:
            def _build_dq(filtered: bool):
                dq = (
                    self.db.query(
                        District.id,
                        District.name,
                        City.name.label("parent_name"),
                        func.count(Listing.id).label("total_listings"),
                        func.min(Listing.price_vnd).label("min_price_vnd"),
                        func.max(Listing.price_vnd).label("max_price_vnd"),
                        func.avg(Listing.price_vnd).label("avg_price_vnd"),
                        dist_km.label("distance_km"),
                    )
                    .join(City, District.city_id == City.id)
                    .join(Listing, Listing.district_id == District.id)
                    .filter(Listing.lat.isnot(None), Listing.lng.isnot(None), _active_listing_filter())
                )
                if district_id:
                    dq = dq.filter(District.id != district_id)
                if filtered:
                    dq = _apply_filters(dq)
                return (
                    dq.group_by(District.id, District.name, City.name)
                    .having(dist_km <= radius_km, func.count(Listing.id) > 0)
                    .order_by(dist_km.asc())
                    .limit(limit)
                    .all()
                )

            d_rows = _build_dq(filtered=True) if has_mandatory else []
            if d_rows:
                is_filtered = True
            else:
                d_rows = _build_dq(filtered=False)

            for r in d_rows:
                results.append({
                    "id": r.id,
                    "name": r.name,
                    "level": "district",
                    "parent_name": r.parent_name,
                    "distance_km": round(float(r.distance_km), 1),
                    "total_listings": int(r.total_listings),
                    "min_price_vnd": float(r.min_price_vnd) if r.min_price_vnd is not None else 0.0,
                    "max_price_vnd": float(r.max_price_vnd) if r.max_price_vnd is not None else (float(r.min_price_vnd) if r.min_price_vnd is not None else 0.0),
                    "avg_price_vnd": float(r.avg_price_vnd) if r.avg_price_vnd is not None else 0.0,
                    "is_filtered": is_filtered,
                })

        return results

    def infer_place_centroid_from_listings(
        self,
        query: str,
        target_region: Optional[str] = None,
        *,
        min_matches: int = 3,
        max_spread_km: float = 2.5,
        scan_limit: int = 200,
    ) -> Optional[dict]:
        """Suy ra tâm tọa độ (median lat/lng) từ các tin đăng active trong DB khớp mạnh tên địa danh.

        Chỉ trả kết quả khi có đủ mật độ `min_matches` tin đăng tập trung cùng 1 cụm
        (inlier >= min_matches và tỉ lệ inlier >= 50%) để tránh bắt nhầm từ khóa rải rác.
        """
        from app.services.geocoder import (
            BROAD_AREA_CLUSTER_KM,
            REGION_BBOXES,
            _extract_distinctive_tokens,
            _haversine_km,
            _has_exact_word_or_token,
            _norm_text,
            _select_cluster_threshold_km,
        )

        check_tokens = _extract_distinctive_tokens(query, target_region)
        if not check_tokens:
            return None

        norm_q = _norm_text(query)
        sorted_tokens = sorted(set(check_tokens), key=len, reverse=True)
        raw_words = [
            w for w in re.split(r"[\s,.;:()/\-]+", (query or "").strip())
            if w and len(w) >= 2
        ]
        probe_keywords: list[str] = []
        for w in sorted(raw_words, key=len, reverse=True):
            nw = _norm_text(w)
            if nw in sorted_tokens and w not in probe_keywords:
                probe_keywords.append(w)
                if len(probe_keywords) >= 2:
                    break
        for tok in sorted_tokens:
            if len(tok) >= 3 and tok not in probe_keywords:
                probe_keywords.append(tok)
                if len(probe_keywords) >= 3:
                    break
        if not probe_keywords:
            probe_keywords = [sorted_tokens[0]]

        q_obj = (
            self.db.query(Listing.title, Listing.address_raw, Listing.lat, Listing.lng)
            .filter(
                _active_listing_filter(),
                Listing.lat.isnot(None),
                Listing.lng.isnot(None),
            )
        )
        if target_region and target_region in REGION_BBOXES:
            min_lon, min_lat, max_lon, max_lat = REGION_BBOXES[target_region]
            q_obj = q_obj.filter(
                Listing.lng.between(min_lon, max_lon),
                Listing.lat.between(min_lat, max_lat),
            )

        sql_clauses = []
        for kw in probe_keywords:
            sql_clauses.append(Listing.address_raw.ilike(f"%{kw}%"))
            sql_clauses.append(Listing.title.ilike(f"%{kw}%"))
        if sql_clauses:
            q_obj = q_obj.filter(or_(*sql_clauses))

        rows = q_obj.limit(scan_limit).all()
        if not rows:
            return None

        exact_phrase = (
            " ".join(check_tokens)
            if ("lang dai hoc" in norm_q or (len(check_tokens) == 3 and check_tokens[:2] == ["nga", "tu"]))
            else None
        )

        matched: list[tuple[float, float, str]] = []
        for title, address_raw, lat, lng in rows:
            if lat is None or lng is None:
                continue
            cand_text = _norm_text(f"{title or ''} {address_raw or ''}")
            if not cand_text:
                continue
            if exact_phrase:
                if not re.search(rf"(?:^|\s){re.escape(exact_phrase)}(?:\s|$)", cand_text):
                    continue
            else:
                cand_words = set(cand_text.split())
                cand_compact = cand_text.replace(" ", "")
                hits = sum(
                    1 for tok in check_tokens
                    if _has_exact_word_or_token(tok, cand_words, cand_compact)
                )
                required = len(check_tokens) if len(check_tokens) <= 2 else math.ceil(len(check_tokens) * 0.65)
                if hits < required:
                    continue
            matched.append((float(lat), float(lng), str(address_raw or title or query)))

        if len(matched) < min_matches:
            return None

        med_lat = statistics.median(p[0] for p in matched)
        med_lng = statistics.median(p[1] for p in matched)
        is_broad = _select_cluster_threshold_km(query) == BROAD_AREA_CLUSTER_KM
        effective_spread_km = max(max_spread_km, BROAD_AREA_CLUSTER_KM) if is_broad else max_spread_km

        inliers = [
            p for p in matched
            if _haversine_km(p[0], p[1], med_lat, med_lng) <= effective_spread_km
        ]
        if len(inliers) < min_matches or (len(inliers) / len(matched)) < 0.5:
            return None

        final_lat = statistics.median(p[0] for p in inliers)
        final_lng = statistics.median(p[1] for p in inliers)
        closest = min(inliers, key=lambda p: _haversine_km(p[0], p[1], final_lat, final_lng))
        return {
            "lat": round(final_lat, 6),
            "lon": round(final_lng, 6),
            "formatted_address": closest[2],
            "sample_count": len(inliers),
        }
