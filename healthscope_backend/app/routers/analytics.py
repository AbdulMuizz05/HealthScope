from typing import Literal

from fastapi import APIRouter, Depends, Query
from pymongo.database import Database

from ..database import get_db
from ..queries import fetch_companies, product_names
from ..utils import NO_ID, PACK_PROJECTION, round2, rx_exact, serialize

router = APIRouter(tags=["Stats & analytics"])

COLLECTIONS = [
    "companies", "products", "packs", "price_observations", "price_changes", "crawl_runs",
    "facilities", "services", "facility_service_claims", "lab_test_prices",
]
# Added after the first version of the database (Dec 2026 inventory)
EXTRA_COLLECTIONS = [
    "blood_centres", "blood_centres_demo", "dialysis_centres", "physiotherapy_centres", "rehabilitation_centres",
    "specialty_centres", "diagnostic_packages", "diagnostic_package_items", "facility_service_offerings",
]
PRICE_BANDS = [(0, 50), (50, 100), (100, 250), (250, 500), (500, 1000), (1000, 5000), (5000, None)]


@router.get("/stats", summary="Live document counts (verify against the report) and headline figures")
def stats(db: Database = Depends(get_db)):
    counts = {name: db[name].count_documents({}) for name in COLLECTIONS}
    extra_counts = {name: db[name].count_documents({}) for name in EXTRA_COLLECTIONS}
    synthetic = {
        name: db[name].count_documents({"is_synthetic": True})
        for name in ("price_changes", "facility_service_claims", "lab_test_prices", "facilities", "packs")
    }
    latest = db.crawl_runs.find_one({}, {"_id": 0, "snapshot_id": 1, "started_at": 1, "finished_at": 1,
                                        "pages_fetched": 1, "records_parsed": 1, "unique_packs": 1,
                                        "complete": 1}, sort=[("started_at", -1)])
    return {
        "database": db.name,
        "counts": counts,
        "extra_counts": extra_counts,
        "synthetic_counts": synthetic,
        "latest_crawl": serialize(latest) if latest else None,
        "note": "Counts are live (count_documents) and replace the numbers of the original dump: facilities and the "
                "centre, package and offering collections grew later. Quote these in the report.",
    }


@router.get("/analytics/company-products", summary="Companies with the most registered products (Pipeline A)")
def company_products(limit: int = Query(10, ge=1, le=100), db: Database = Depends(get_db)):
    rows = list(db.products.aggregate([
        {"$group": {"_id": "$company_id", "product_count": {"$sum": 1}}},
        {"$sort": {"product_count": -1}},
        {"$limit": limit},
    ]))
    companies = fetch_companies(db, (r["_id"] for r in rows))
    items = [{
        "company_id": r["_id"],
        "company_name": (companies.get(r["_id"]) or {}).get("name") if r["_id"] else None,
        "licence_type": (companies.get(r["_id"]) or {}).get("licence_type") if r["_id"] else None,
        "product_count": r["product_count"],
    } for r in rows]
    return {"count": len(items), "items": items,
            "note": "A null company_id group (company_name null) holds products without a company reference."}


@router.get("/analytics/categories", summary="Products per category (Essential / Low Price / none)")
def category_breakdown(db: Database = Depends(get_db)):
    rows = db.products.aggregate([{"$group": {"_id": "$category", "count": {"$sum": 1}}}, {"$sort": {"count": -1}}])
    return {"categories": [{"category": r["_id"], "count": r["count"]} for r in rows]}


@router.get("/analytics/price-bands", summary="Number of packs per MRP band (PKR)")
def price_bands(db: Database = Depends(get_db)):
    bands = []
    for lo, hi in PRICE_BANDS:
        cond: dict = {"$gte": lo}
        if hi is not None:
            cond["$lt"] = hi
        bands.append({
            "from_pkr": lo, "to_pkr": hi,
            "label": f"{lo}-{hi}" if hi is not None else f"{lo}+",
            "pack_count": db.packs.count_documents({"current_mrp_pkr": cond}),
        })
    return {"bands": bands}


@router.get("/analytics/price-extremes", summary="Most expensive or cheapest packs")
def price_extremes(
    order: Literal["highest", "lowest"] = "highest",
    limit: int = Query(10, ge=1, le=100),
    db: Database = Depends(get_db),
):
    direction = -1 if order == "highest" else 1
    packs = list(db.packs.find({"current_mrp_pkr": {"$gt": 0}}, PACK_PROJECTION)
                 .sort([("current_mrp_pkr", direction)]).limit(limit))
    names = product_names(db, (x["registration_no"] for x in packs))
    for x in packs:
        x["product_name"] = names.get(x["registration_no"])
    return {"order": order, "items": [serialize(x) for x in packs]}


@router.get("/analytics/data-quality", summary="Provenance, verification and known-gap report")
def data_quality(db: Database = Depends(get_db)):
    verification = {}
    for name in ("companies", "products", "packs", "facilities", "facility_service_claims", "lab_test_prices"):
        verification[name] = {
            (r["_id"] or "none"): r["count"]
            for r in db[name].aggregate([{"$group": {"_id": "$verification_status", "count": {"$sum": 1}}}])
        }

    packs_total = db.packs.count_documents({})
    latest = db.crawl_runs.find_one({}, {"_id": 0, "snapshot_id": 1, "unique_packs": 1}, sort=[("started_at", -1)])
    gaps = []
    if latest and isinstance(latest.get("unique_packs"), int) and latest["unique_packs"] != packs_total:
        gaps.append(f"Latest crawl reports {latest['unique_packs']} unique packs but {packs_total} are stored.")
    missing_dosage = db.products.count_documents({"$or": [{"dosage_form": None}, {"dosage_form": {"$exists": False}}]})
    if missing_dosage:
        gaps.append(f"{missing_dosage} products have no dosage_form (the DRAP source table does not provide it).")
    snapshots = db.crawl_runs.count_documents({})
    if snapshots <= 1:
        gaps.append("Only one crawl snapshot exists, so real price history/trends are not available yet.")
    if db.price_changes.count_documents({"is_synthetic": {"$ne": True}}) == 0:
        gaps.append("No real price changes recorded; any price_changes present are synthetic test data.")
    if db.facility_service_claims.count_documents({"is_synthetic": {"$ne": True}}) == 0:
        gaps.append("No real facility-service claims recorded; any claims present are synthetic test data.")
    gaps.append("Claims and lab prices reference facilities/services by name, not by id.")
    gaps.append("DRAP terms of use were not verified (only robots.txt). Confirm before public deployment.")

    return {
        "verification_status": verification,
        "synthetic_records": {
            name: {"synthetic": db[name].count_documents({"is_synthetic": True}),
                   "total": db[name].count_documents({})}
            for name in ("price_changes", "facility_service_claims", "lab_test_prices", "facilities")
        },
        "crawl_snapshots": snapshots,
        "known_gaps": gaps,
    }


@router.get("/analytics/centres-by-city", summary="Facilities per city and type (Lab 6 pipeline: $group, $sort, $limit)")
def centres_by_city(
    city: str | None = Query(None, max_length=100, description="Only this city"),
    limit: int = Query(25, ge=1, le=100),
    db: Database = Depends(get_db),
):
    pipeline: list[dict] = []
    if city:
        pipeline.append({"$match": {"city": rx_exact(city.strip())}})
    pipeline += [
        {"$group": {"_id": {"city": "$city", "type": "$facility_type"}, "count": {"$sum": 1}}},
        {"$sort": {"count": -1, "_id.city": 1}},
        {"$limit": limit},
    ]
    rows = [{"city": r["_id"].get("city"), "facility_type": r["_id"].get("type"), "count": r["count"]} for r in db.facilities.aggregate(pipeline)]
    return {"count": len(rows), "items": rows}


@router.get("/analytics/package-prices", summary="Diagnostic package price statistics per city (Lab 6 pipeline)")
def package_prices(db: Database = Depends(get_db)):
    rows = db.diagnostic_packages.aggregate([
        {"$match": {"price_pkr": {"$type": "number"}}},
        {"$group": {"_id": "$city", "packages": {"$sum": 1}, "min_pkr": {"$min": "$price_pkr"},
                    "avg_pkr": {"$avg": "$price_pkr"}, "max_pkr": {"$max": "$price_pkr"}}},
        {"$sort": {"avg_pkr": -1}},
    ])
    items = [{"city": r["_id"], "packages": r["packages"], "min_pkr": r["min_pkr"],
              "avg_pkr": round2(r["avg_pkr"]), "max_pkr": r["max_pkr"]} for r in rows]
    return {"count": len(items), "items": items,
            "note": "Diagnostic packages are demonstration records; treat these statistics as illustrative."}
