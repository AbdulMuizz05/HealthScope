import math
from typing import Literal

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pymongo.database import Database

from ..config import OSM_ATTRIBUTION
from ..database import get_db, get_osm_db
from ..schemas import PageOut
from ..utils import NO_ID, Pagination, clean_text, make_page, rx_contains, rx_exact, serialize, synthetic_filter, SyntheticMode

router = APIRouter(tags=["Facilities"])

FacilityType = Literal["hospital", "lab", "clinic", "pharmacy", "unknown"]
EARTH_RADIUS_KM = 6378.1


# ------------------------------------------------------------------ curated facilities (medicine_real)
@router.get("/facilities", response_model=PageOut, summary="Curated healthcare facilities (12 in medicine_real)")
def list_facilities(
    q: str | None = Query(None, max_length=100, description="Name contains"),
    facility_type: FacilityType | None = None,
    city: str | None = Query(None, max_length=100),
    synthetic: SyntheticMode = "include",
    p: Pagination = Depends(),
    db: Database = Depends(get_db),
):
    flt: dict = {**synthetic_filter(synthetic)}
    if q := clean_text(q):
        flt["name"] = rx_contains(q)
    if facility_type:
        flt["facility_type"] = facility_type
    if city := clean_text(city):
        flt["city"] = rx_exact(city)
    total = db.facilities.count_documents(flt)
    items = [serialize(d) for d in db.facilities.find(flt, NO_ID).sort("name", 1).skip(p.skip).limit(p.page_size)]
    return make_page(items, total, p)


@router.get("/facilities/types", summary="Facility counts per type (disjoint, partial specialization)")
def facility_types(db: Database = Depends(get_db)):
    rows = db.facilities.aggregate([{"$group": {"_id": "$facility_type", "count": {"$sum": 1}}}, {"$sort": {"count": -1}}])
    return {"types": [{"facility_type": r["_id"], "count": r["count"]} for r in rows]}


@router.get("/facilities/{facility_id}", summary="A facility with its service claims and matching lab prices")
def get_facility(facility_id: str = Path(pattern=r"^[A-Za-z0-9_\-]{1,64}$"), db: Database = Depends(get_db)):
    facility = db.facilities.find_one({"facility_id": facility_id}, NO_ID)
    if facility is None:
        raise HTTPException(404, f"No facility '{facility_id}'.")
    name = facility["name"]
    claims = [serialize(c) for c in db.facility_service_claims.find({"facility_name": name}, NO_ID).limit(500)]
    labs = [serialize(c) for c in db.lab_test_prices.find({"provider": rx_exact(name)}, NO_ID).limit(500)]
    out = serialize(facility)
    out["service_claims"] = claims
    out["lab_test_prices"] = labs
    out["matching_note"] = (
        "Claims and lab prices are linked to facilities by name string, not by an enforced id reference."
    )
    return out


@router.get("/facilities/{facility_id}/services", summary="Services a facility is claimed to offer")
def facility_services(facility_id: str = Path(pattern=r"^[A-Za-z0-9_\-]{1,64}$"), db: Database = Depends(get_db)):
    facility = db.facilities.find_one({"facility_id": facility_id}, {"_id": 0, "name": 1})
    if facility is None:
        raise HTTPException(404, f"No facility '{facility_id}'.")
    claims = [serialize(c) for c in db.facility_service_claims.find({"facility_name": facility["name"]}, NO_ID).limit(500)]
    return {"facility_id": facility_id, "facility_name": facility["name"], "count": len(claims), "claims": claims}


# ------------------------------------------------------------------ OpenStreetMap facilities (healthscope)
_OSM_PROJECTION = {"collected_at": 1, "osm": 1, "name": 1, "type": 1, "address": 1, "phone": 1,
                   "website": 1, "opening_hours_raw": 1, "emergency": 1, "location": 1,
                   "source": 1, "source_licence": 1}


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dlmb = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


@router.get("/osm-facilities", response_model=PageOut, summary="OpenStreetMap facilities with coordinates (301)")
def list_osm_facilities(
    q: str | None = Query(None, max_length=100, description="Name contains"),
    type: str | None = Query(None, max_length=50, description="OSM facility type, e.g. hospital, pharmacy"),
    p: Pagination = Depends(),
    osm_db: Database = Depends(get_osm_db),
):
    flt: dict = {}
    if q := clean_text(q):
        flt["name"] = rx_contains(q)
    if type := clean_text(type):
        flt["type"] = rx_exact(type)
    total = osm_db.facilities.count_documents(flt)
    items = [serialize(d) for d in osm_db.facilities.find(flt, _OSM_PROJECTION).sort("name", 1).skip(p.skip).limit(p.page_size)]
    return make_page(items, total, p, attribution=OSM_ATTRIBUTION)


@router.get("/osm-facilities/nearby", summary="OSM facilities within a radius of a point, nearest first")
def nearby_osm_facilities(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    radius_km: float = Query(5, gt=0, le=50),
    type: str | None = Query(None, max_length=50),
    limit: int = Query(50, ge=1, le=100),
    osm_db: Database = Depends(get_osm_db),
):
    # $geoWithin/$centerSphere works without a geospatial index (the collection has none yet);
    # create the 2dsphere index with scripts/ensure_indexes.py to make it fast at scale.
    flt: dict = {"location": {"$geoWithin": {"$centerSphere": [[lng, lat], radius_km / EARTH_RADIUS_KM]}}}
    if type := clean_text(type):
        flt["type"] = rx_exact(type)

    results = []
    for d in osm_db.facilities.find(flt, _OSM_PROJECTION).limit(1000):
        coords = (d.get("location") or {}).get("coordinates")
        if not coords or len(coords) < 2:
            continue
        distance = _haversine_km(lat, lng, coords[1], coords[0])
        if distance > radius_km:  # exact guard on top of the database's spherical filter
            continue
        d["distance_km"] = round(distance, 3)
        results.append(d)
    results.sort(key=lambda x: x["distance_km"])
    return {
        "center": {"lat": lat, "lng": lng}, "radius_km": radius_km, "count": len(results[:limit]),
        "items": [serialize(r) for r in results[:limit]], "attribution": OSM_ATTRIBUTION,
    }


@router.get("/osm-facilities/{doc_id}", summary="One OSM facility by document id")
def get_osm_facility(doc_id: str = Path(min_length=24, max_length=24), osm_db: Database = Depends(get_osm_db)):
    if not ObjectId.is_valid(doc_id):
        raise HTTPException(422, "doc_id must be a 24-character hex ObjectId.")
    doc = osm_db.facilities.find_one({"_id": ObjectId(doc_id)}, _OSM_PROJECTION)
    if doc is None:
        raise HTTPException(404, "No OSM facility with that id.")
    out = serialize(doc)
    out["attribution"] = OSM_ATTRIBUTION
    return out
