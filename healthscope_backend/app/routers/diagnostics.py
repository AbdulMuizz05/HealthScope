"""Diagnostic packages and facility service offerings.

    diagnostic_packages (package_id) 1 ── N diagnostic_package_items (package_id)
    facility_service_offerings (offering_id)  ──  facility_id  ──  facilities / centre collections

Both groups are demonstration data in the current database; records keep their own is_synthetic,
data_origin and verification_status and responses carry the standard synthetic notice.
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pymongo.database import Database

from ..database import get_db
from ..schemas import PageOut
from ..utils import NO_ID, Pagination, SyntheticMode, clean_text, make_page, price_range_filter, rx_contains, rx_exact, serialize, synthetic_filter

router = APIRouter(tags=["Packages & offerings"])

ID_RE = r"^[A-Za-z0-9_\-.]{1,64}$"
# Collections that can hold the facility a facility_id points to, in lookup order.
FACILITY_SOURCES = ["facilities", "dialysis_centres", "physiotherapy_centres", "rehabilitation_centres", "blood_centres_demo"]


def resolve_facilities(db: Database, facility_ids: list[str]) -> dict[str, dict]:
    """facility_id -> {name, city, facility_type, source_collection}. Unknown ids are simply absent."""
    found: dict[str, dict] = {}
    remaining = [f for f in set(facility_ids) if f]
    for coll in FACILITY_SOURCES:
        if not remaining:
            break
        for d in db[coll].find({"facility_id": {"$in": remaining}}, {"_id": 0, "facility_id": 1, "name": 1, "city": 1, "facility_type": 1}):
            found.setdefault(d["facility_id"], {**d, "source_collection": coll})
        remaining = [f for f in remaining if f not in found]
    return found


# ------------------------------------------------------------------ diagnostic packages
@router.get("/diagnostic-packages", response_model=PageOut, summary="Diagnostic test packages with their test counts")
def list_packages(
    q: str | None = Query(None, max_length=100, description="Package name or description contains"),
    city: str | None = Query(None, max_length=100),
    min_price: float | None = Query(None, ge=0),
    max_price: float | None = Query(None, ge=0),
    sort: Literal["name", "price_asc", "price_desc"] = "name",
    synthetic: SyntheticMode = "include",
    p: Pagination = Depends(),
    db: Database = Depends(get_db),
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(422, "min_price cannot be greater than max_price.")
    flt: dict = {**synthetic_filter(synthetic), **price_range_filter(min_price, max_price, "price_pkr")}
    if q := clean_text(q):
        flt["$or"] = [{"package_name": rx_contains(q)}, {"description": rx_contains(q)}]
    if city := clean_text(city):
        flt["city"] = rx_exact(city)
    order = {"name": [("package_name", 1)], "price_asc": [("price_pkr", 1)], "price_desc": [("price_pkr", -1)]}[sort]
    total = db.diagnostic_packages.count_documents(flt)
    items = [serialize(d) for d in db.diagnostic_packages.find(flt, NO_ID).sort(order).skip(p.skip).limit(p.page_size)]
    ids = [i["package_id"] for i in items if i.get("package_id")]
    counts = {r["_id"]: r["n"] for r in db.diagnostic_package_items.aggregate(
        [{"$match": {"package_id": {"$in": ids}}}, {"$group": {"_id": "$package_id", "n": {"$sum": 1}}}])}
    for i in items:
        i["test_count"] = counts.get(i.get("package_id"), 0)
    return make_page(items, total, p)


@router.get("/diagnostic-packages/{package_id}", summary="A package with every test it contains")
def get_package(package_id: str = Path(pattern=ID_RE), db: Database = Depends(get_db)):
    pkg = db.diagnostic_packages.find_one({"package_id": package_id}, NO_ID)
    if pkg is None:
        raise HTTPException(404, f"No package '{package_id}'.")
    items = [serialize(i) for i in db.diagnostic_package_items.find({"package_id": package_id}, NO_ID).sort("test_name", 1)]
    out = serialize(pkg)
    out["items"] = items
    out["test_count"] = len(items)
    out["total_quantity"] = sum(i.get("quantity") or 0 for i in items if isinstance(i.get("quantity"), (int, float)))
    if any(i.get("is_synthetic") for i in (pkg, *items)):
        from ..config import SYNTHETIC_NOTICE
        out["notice"] = SYNTHETIC_NOTICE
    return out


# ------------------------------------------------------------------ facility service offerings
@router.get("/offerings", response_model=PageOut, summary="Services offered by facilities, with facility details joined in")
def list_offerings(
    service: str | None = Query(None, max_length=100, description="service_name contains"),
    facility_id: str | None = Query(None, pattern=ID_RE),
    availability: str | None = Query(None, max_length=40, description="availability_status, e.g. available"),
    min_price: float | None = Query(None, ge=0),
    max_price: float | None = Query(None, ge=0),
    synthetic: SyntheticMode = "include",
    p: Pagination = Depends(),
    db: Database = Depends(get_db),
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(422, "min_price cannot be greater than max_price.")
    flt: dict = {**synthetic_filter(synthetic), **price_range_filter(min_price, max_price, "price_pkr")}
    if service := clean_text(service):
        flt["service_name"] = rx_contains(service)
    if facility_id:
        flt["facility_id"] = facility_id
    if availability := clean_text(availability):
        flt["availability_status"] = rx_exact(availability)
    total = db.facility_service_offerings.count_documents(flt)
    items = [serialize(d) for d in db.facility_service_offerings.find(flt, NO_ID).sort([("service_name", 1), ("offering_id", 1)]).skip(p.skip).limit(p.page_size)]
    facilities = resolve_facilities(db, [i.get("facility_id") for i in items])
    for i in items:
        i["facility"] = facilities.get(i.get("facility_id"))
    return make_page(items, total, p)


@router.get("/facilities/{facility_id}/offerings", summary="Everything one facility offers (offerings collection)")
def facility_offerings(facility_id: str = Path(pattern=ID_RE), db: Database = Depends(get_db)):
    rows = [serialize(d) for d in db.facility_service_offerings.find({"facility_id": facility_id}, NO_ID).sort("service_name", 1).limit(500)]
    facility = resolve_facilities(db, [facility_id]).get(facility_id)
    if not rows and facility is None:
        raise HTTPException(404, f"No facility or offerings for '{facility_id}'.")
    out = {"facility_id": facility_id, "facility": facility, "count": len(rows), "offerings": rows}
    if any(r.get("is_synthetic") for r in rows):
        from ..config import SYNTHETIC_NOTICE
        out["notice"] = SYNTHETIC_NOTICE
    return out
