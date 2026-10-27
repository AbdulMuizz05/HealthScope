from typing import Literal

from fastapi import APIRouter, Depends, Query
from pymongo.database import Database

from ..database import get_db
from ..schemas import PageOut
from ..utils import NO_ID, Pagination, SyntheticMode, make_page, round2, serialize, synthetic_filter
from ..queries import product_names

router = APIRouter(prefix="/price-changes", tags=["Price changes"])

# Pipeline F (PDF section 11.6) with an explicit guard against division by zero.
_DIFF_STAGE = {"$addFields": {
    "difference_pkr": {"$subtract": ["$new_mrp_pkr", "$old_mrp_pkr"]},
    "percentage_change": {"$cond": [
        {"$gt": ["$old_mrp_pkr", 0]},
        {"$multiply": [{"$divide": [{"$subtract": ["$new_mrp_pkr", "$old_mrp_pkr"]}, "$old_mrp_pkr"]}, 100]},
        None,
    ]},
}}
_SORTS = {
    "pct_desc": {"percentage_change": -1, "registration_no": 1},
    "pct_asc": {"percentage_change": 1, "registration_no": 1},
    "registration_no": {"registration_no": 1, "pack_size": 1},
}


@router.get("", response_model=PageOut, summary="Detected price changes with difference and % change")
def list_price_changes(
    registration_no: str | None = Query(None, pattern=r"^[A-Za-z0-9._\- ]{1,40}$"),
    pack_size: str | None = Query(None, max_length=100),
    snapshot_id: str | None = Query(None, max_length=100, description="detected_in_snapshot"),
    direction: Literal["increase", "decrease"] | None = None,
    synthetic: SyntheticMode = Query("include", description="include | exclude | only"),
    sort: Literal["pct_desc", "pct_asc", "registration_no"] = "pct_desc",
    p: Pagination = Depends(),
    db: Database = Depends(get_db),
):
    match: dict = {**synthetic_filter(synthetic)}
    if registration_no:
        match["registration_no"] = registration_no
    if pack_size:
        match["pack_size"] = pack_size
    if snapshot_id:
        match["detected_in_snapshot"] = snapshot_id

    post: dict = {}
    if direction == "increase":
        post = {"difference_pkr": {"$gt": 0}}
    elif direction == "decrease":
        post = {"difference_pkr": {"$lt": 0}}

    base = [{"$match": match}, _DIFF_STAGE] + ([{"$match": post}] if post else [])
    rows = list(db.price_changes.aggregate(
        base + [{"$project": {"_id": 0}}, {"$sort": _SORTS[sort]}, {"$skip": p.skip}, {"$limit": p.page_size}]
    ))
    counted = list(db.price_changes.aggregate(base + [{"$count": "n"}]))
    total = counted[0]["n"] if counted else 0

    names = product_names(db, (r["registration_no"] for r in rows))
    for r in rows:
        r["product_name"] = names.get(r["registration_no"])
        r["percentage_change"] = round2(r.get("percentage_change"))
    return make_page([serialize(r) for r in rows], total, p)


@router.get("/summary", summary="Counts and average change, split into real vs synthetic")
def price_change_summary(db: Database = Depends(get_db)):
    rows = db.price_changes.aggregate([
        _DIFF_STAGE,
        {"$group": {
            "_id": "$is_synthetic",
            "count": {"$sum": 1},
            "increases": {"$sum": {"$cond": [{"$gt": ["$difference_pkr", 0]}, 1, 0]}},
            "decreases": {"$sum": {"$cond": [{"$lt": ["$difference_pkr", 0]}, 1, 0]}},
            "avg_percentage_change": {"$avg": "$percentage_change"},
        }},
    ])
    real = {"count": 0, "increases": 0, "decreases": 0, "avg_percentage_change": None}
    synthetic = dict(real)
    for r in rows:
        target = synthetic if r["_id"] else real
        target.update(count=r["count"], increases=r["increases"], decreases=r["decreases"],
                      avg_percentage_change=round2(r["avg_percentage_change"]))
    notice = None
    if real["count"] == 0:
        notice = ("No real price changes have been detected yet: they only appear once a later crawl snapshot "
                  "differs from the first. Any records present are synthetic test data.")
    return {"real": real, "synthetic": synthetic, "notice": notice}
