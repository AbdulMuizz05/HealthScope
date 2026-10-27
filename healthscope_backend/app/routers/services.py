from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pymongo.database import Database

from ..database import get_db
from ..schemas import PageOut
from ..utils import Pagination, clean_text, make_page, rx_contains, rx_exact, serialize, NO_ID

router = APIRouter(prefix="/services", tags=["Services"])

# services has no custom id field, so _id is exposed as `id`.


@router.get("", response_model=PageOut, summary="Service / lab test catalog (name, aliases, category)")
def list_services(
    q: str | None = Query(None, max_length=100, description="Matches name or alias"),
    category: str | None = Query(None, max_length=50),
    p: Pagination = Depends(),
    db: Database = Depends(get_db),
):
    flt: dict = {}
    if q := clean_text(q):
        flt["$or"] = [{"name": rx_contains(q)}, {"aliases": rx_contains(q)}]
    if category := clean_text(category):
        flt["category"] = rx_exact(category)
    total = db.services.count_documents(flt)
    items = [serialize(d) for d in db.services.find(flt).sort("name", 1).skip(p.skip).limit(p.page_size)]
    return make_page(items, total, p)


@router.get("/categories", summary="Services per category")
def service_categories(db: Database = Depends(get_db)):
    rows = db.services.aggregate([{"$group": {"_id": "$category", "count": {"$sum": 1}}}, {"$sort": {"count": -1}}])
    return {"categories": [{"category": r["_id"], "count": r["count"]} for r in rows]}


def find_service(db: Database, ref: str) -> dict | None:
    """Look a service up by ObjectId, name or alias (case-insensitive)."""
    if ObjectId.is_valid(ref):
        doc = db.services.find_one({"_id": ObjectId(ref)})
        if doc:
            return doc
    return db.services.find_one({"$or": [{"name": rx_exact(ref)}, {"aliases": rx_exact(ref)}]})


@router.get("/{ref}", summary="A service with the facilities claiming it and lab price summary")
def get_service(ref: str = Path(min_length=1, max_length=100), db: Database = Depends(get_db)):
    service = find_service(db, ref.strip())
    if service is None:
        raise HTTPException(404, f"No service matching '{ref}'.")
    names = [service["name"], *service.get("aliases", [])]
    claims = [serialize(c) for c in db.facility_service_claims.find(
        {"service_name": {"$in": names}}, NO_ID).limit(500)]
    lab_rows = list(db.lab_test_prices.find(
        {"$or": [{"test_name": rx_exact(n)} for n in names]}, NO_ID).sort("price_pkr", 1).limit(200))
    prices = [r["price_pkr"] for r in lab_rows if isinstance(r.get("price_pkr"), (int, float))]
    out = serialize(service)
    out["facility_claims"] = claims
    out["lab_prices"] = {
        "count": len(lab_rows),
        "min": min(prices) if prices else None,
        "max": max(prices) if prices else None,
        "records": [serialize(r) for r in lab_rows],
    }
    return out
