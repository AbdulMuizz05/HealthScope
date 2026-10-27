from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pymongo.database import Database

from ..database import get_db
from ..schemas import PageOut
from ..utils import NO_ID, Pagination, clean_text, make_page, round2, rx_contains, rx_exact, serialize, synthetic_filter, SyntheticMode

router = APIRouter(tags=["Lab test prices"])

COMPARE_NOTE = (
    "Stored listings are not guaranteed to describe identical tests: test names, codes and price scopes "
    "(lab_published_rate vs aggregator_listing) are not normalised. Compare with care."
)
PriceScope = Literal["lab_published_rate", "aggregator_listing"]


def _lab_filter(name, provider, min_price, max_price, scope, synthetic) -> dict:
    flt: dict = {**synthetic_filter(synthetic)}
    if name := clean_text(name):
        flt["$or"] = [{"test_name": rx_contains(name)}, {"test_code": rx_contains(name)}]
    if provider := clean_text(provider):
        flt["provider"] = rx_contains(provider)
    price: dict = {}
    if min_price is not None:
        price["$gte"] = min_price
    if max_price is not None:
        price["$lte"] = max_price
    if price:
        flt["price_pkr"] = price
    if scope:
        flt["price_scope"] = scope
    return flt


@router.get("/lab-tests", response_model=PageOut, summary="Laboratory test prices")
@router.get("/prices/labs", response_model=PageOut, summary="Laboratory test prices (alias)")
def list_lab_tests(
    name: str | None = Query(None, max_length=100, description="Test name or code contains"),
    provider: str | None = Query(None, max_length=100),
    min_price: float | None = Query(None, ge=0),
    max_price: float | None = Query(None, ge=0),
    scope: PriceScope | None = None,
    synthetic: SyntheticMode = "include",
    sort: Literal["price_asc", "price_desc", "test_name"] = "price_asc",
    p: Pagination = Depends(),
    db: Database = Depends(get_db),
):
    flt = _lab_filter(name, provider, min_price, max_price, scope, synthetic)
    order = {"price_asc": [("price_pkr", 1)], "price_desc": [("price_pkr", -1)], "test_name": [("test_name", 1), ("provider", 1)]}[sort]
    total = db.lab_test_prices.count_documents(flt)
    items = [serialize(d) for d in db.lab_test_prices.find(flt, NO_ID).sort(order).skip(p.skip).limit(p.page_size)]
    return make_page(items, total, p)


@router.get("/lab-tests/providers", summary="Per-provider price summary (Pipeline C)")
@router.get("/analytics/lab-prices", summary="Per-provider price summary (alias)")
def lab_provider_summary(synthetic: SyntheticMode = "include", db: Database = Depends(get_db)):
    rows = db.lab_test_prices.aggregate([
        {"$match": synthetic_filter(synthetic)},
        {"$group": {
            "_id": "$provider",
            "price_record_count": {"$sum": 1},
            "average_price": {"$avg": "$price_pkr"},
            "minimum_price": {"$min": "$price_pkr"},
            "maximum_price": {"$max": "$price_pkr"},
        }},
        {"$sort": {"average_price": 1}},
    ])
    out = [{
        "provider": r["_id"],
        "price_record_count": r["price_record_count"],
        "average_price": round2(r["average_price"]),
        "minimum_price": r["minimum_price"],
        "maximum_price": r["maximum_price"],
    } for r in rows]
    return {"count": len(out), "providers": out, "note": COMPARE_NOTE}


@router.get("/lab-tests/compare", summary="Compare one test across providers")
def compare_test(
    test: str = Query(..., min_length=1, max_length=100, description="Test name or code, e.g. CBC"),
    synthetic: SyntheticMode = "include",
    db: Database = Depends(get_db),
):
    test = test.strip()
    flt = {**synthetic_filter(synthetic), "$or": [{"test_name": rx_contains(test)}, {"test_code": rx_exact(test)}]}
    rows = [serialize(d) for d in db.lab_test_prices.find(flt, NO_ID).sort("price_pkr", 1).limit(200)]
    priced = [r["price_pkr"] for r in rows if isinstance(r.get("price_pkr"), (int, float))]
    return {
        "test": test,
        "count": len(rows),
        "cheapest": next((r for r in rows if isinstance(r.get("price_pkr"), (int, float))), None),
        "price_range": {"min": min(priced), "max": max(priced), "average": round2(sum(priced) / len(priced))} if priced else None,
        "results": rows,
        "note": COMPARE_NOTE,
    }


@router.get("/lab-tests/{price_id}", summary="One lab test price record")
def get_lab_test(price_id: str = Path(pattern=r"^[A-Za-z0-9_\-]{1,64}$"), db: Database = Depends(get_db)):
    doc = db.lab_test_prices.find_one({"price_id": price_id}, NO_ID)
    if doc is None:
        raise HTTPException(404, f"No lab test price '{price_id}'.")
    return serialize(doc)
