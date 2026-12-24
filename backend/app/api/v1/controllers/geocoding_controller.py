import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from app.schemas.geocode import GeocodeCandidate, GeocodeResponse
from app.schemas.response import ErrorDTO, ResponseDTO
from app.services.geocoder import is_in_vietnam, resolve_location

logger = logging.getLogger(__name__)
router = APIRouter()


def _db_centroid_fallback(query: str, target_region: Optional[str]) -> Optional[GeocodeCandidate]:
    """Fallback cuối cùng: suy ra tâm cụm tọa độ từ tin đăng active trong DB (lazy session, an toàn khi DB tắt)."""
    db = None
    try:
        from app.core.database import SessionLocal
        from app.repositories.location_repository import LocationRepository

        db = SessionLocal()
        repo = LocationRepository(db)
        centroid = repo.infer_place_centroid_from_listings(query, target_region=target_region)
        if not centroid:
            return None
        return GeocodeCandidate(
            name=query.strip(),
            lat=float(centroid["lat"]),
            lon=float(centroid["lon"]),
            formatted_address=str(centroid.get("formatted_address") or query.strip()),
            provider="ListingsDB",
        )
    except Exception:
        logger.debug("DB centroid fallback unavailable for '%s'", query, exc_info=True)
        return None
    finally:
        if db is not None:
            try:
                db.close()
            except Exception:
                pass


def _geocode_one(query: str, hint: Optional[str]) -> Optional[GeocodeResponse]:
    result = resolve_location(query, hint, db_fallback=_db_centroid_fallback)
    if not result:
        return None
    if result.ambiguous:
        logger.info(
            "Geocoded '%s' as ambiguous (%d candidates) via %s",
            query,
            len(result.candidates),
            result.provider,
        )
    else:
        logger.info("Geocoded '%s' to (%f, %f) via %s", query, result.lat, result.lon, result.provider)
    return result

@router.get(
    "/",
    response_model=ResponseDTO[GeocodeResponse],
    responses={404: {"model": ErrorDTO}, 422: {"model": ErrorDTO}, 500: {"model": ErrorDTO}},
    summary="Tìm toạ độ một địa điểm / trường học",
)
def geocode(
    q: str = Query(..., min_length=2, max_length=200, description="Địa điểm cần tìm"),
    hint: Optional[str] = Query(None, max_length=100, description="Tỉnh/thành, vd: Đà Nẵng"),
):
    result = _geocode_one(q, hint)
    if not result:
        raise HTTPException(
            status_code=404,
            detail=f"Không tìm thấy toạ độ cho '{q}'. Thử thêm hint (tỉnh/thành) hoặc nhập cụ thể hơn.",
        )

    if result.ambiguous:
        valid_cands = [c for c in result.candidates if is_in_vietnam(c.lat, c.lon)]
        if not valid_cands:
            raise HTTPException(
                status_code=422,
                detail=f"Tọa độ tìm được ngoài Việt Nam cho '{q}'. Nhập lại query.",
            )
        result.candidates = valid_cands
        return ResponseDTO[GeocodeResponse](data=result)

    if result.lat is None or result.lon is None or not is_in_vietnam(result.lat, result.lon):
        raise HTTPException(
            status_code=422,
            detail=f"Tọa độ tìm được ngoài Việt Nam: ({result.lat}, {result.lon}). Nhập lại query.",
        )
    return ResponseDTO[GeocodeResponse](data=result)
