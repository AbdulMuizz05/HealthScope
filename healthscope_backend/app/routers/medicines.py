from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.database import Database
from pymongo.errors import OperationFailure

from ..database import get_db
from ..deps import CompanyId, RegNo
from ..queries import enrich_products, pack_history
from ..schemas import PageOut
from ..utils import (
    NO_ID, Pagination, SyntheticMode, clean_text, make_page, rx_contains, rx_prefix, serialize,
)

router = APIRouter(prefix="/medicines", tags=["Medicines"])

SearchMode = Literal["auto", "text", "prefix", "contains"]
SortBy = Literal["relevance", "name", "price_asc", "price_desc"]
Category = Literal["Essential", "Low Price"]
MAX_PREFILTER = 10_000  # max registration numbers resolved before a price-range lookup


def resolve_match(db: Database, q: str | None, mode: SearchMode, category: str | None,
                  company_id: str | None) -> tuple[dict, str | None]:
    """Build the products filter. Returns (filter, search mode actually used)."""
    base: dict = {}
    if category:
        base["category"] = category
    if company_id:
        base["company_id"] = company_id
    if not q:
        return base, None

    contains = {"$or": [{"product_name": rx_contains(q)}, {"composition": rx_contains(q)}]}
    if mode == "prefix":
        return {**base, "product_name": rx_prefix(q)}, "prefix"
    if mode == "contains":
        return {**base, **contains}, "contains"

    text = {**base, "$text": {"$search": q}}
    if mode == "text":
        return text, "text"

    # auto: token-based $text search first (uses the text index), then fall back to substring matching,
    # because $text cannot match partial words such as "parace".
    try:
        if db.products.count_documents(text, limit=1) > 0:
            return text, "text"
    except OperationFailure as exc:
        if exc.code != 27:  # 27 = no text index; fall through to the regex search
            raise
    return {**base, **contains}, "contains"


@router.get("", response_model=PageOut, summary="Search medicines by name or composition")
def search_medicines(
    q: str | None = Query(None, max_length=100, description="Medicine name or active ingredient"),
    mode: SearchMode = Query("auto", description="auto = text index, then substring fallback"),
    category: Category | None = None,
    company_id: str | None = Query(None, pattern=r"^[A-Za-z0-9_\-]{1,64}$"),
    min_price: float | None = Query(None, ge=0, description="Min pack price (PKR)"),
    max_price: float | None = Query(None, ge=0, description="Max pack price (PKR)"),
    sort: SortBy | None = None,
    p: Pagination = Depends(),
    db: Database = Depends(get_db),
):
    q = clean_text(q)
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(422, "min_price cannot be greater than max_price.")

    match, used = resolve_match(db, q, mode, category, company_id)
    search_info = {"q": q, "mode_used": used}

    # ---------- price-range path: start from packs (uses the (current_mrp_pkr, effective_from) index)
    if min_price is not None or max_price is not None:
        pack_match: dict = {"current_mrp_pkr": {}}
        if min_price is not None:
            pack_match["current_mrp_pkr"]["$gte"] = min_price
        if max_price is not None:
            pack_match["current_mrp_pkr"]["$lte"] = max_price
        if match:
            regs = [d["registration_no"] for d in db.products.find(match, {"_id": 0, "registration_no": 1}).limit(MAX_PREFILTER)]
            if not regs:
                return make_page([], 0, p, search=search_info)
            pack_match["registration_no"] = {"$in": regs}

        group = {"$group": {"_id": "$registration_no", "min_price": {"$min": "$current_mrp_pkr"},
                            "max_price": {"$max": "$current_mrp_pkr"}}}
        order = {"price_asc": {"min_price": 1, "_id": 1}, "price_desc": {"max_price": -1, "_id": 1}}.get(
            sort or "", {"_id": 1})
        rows = list(db.packs.aggregate([
            {"$match": pack_match}, group, {"$sort": order}, {"$skip": p.skip}, {"$limit": p.page_size},
        ]))
        counted = list(db.packs.aggregate([{"$match": pack_match}, group, {"$count": "n"}]))
        total = counted[0]["n"] if counted else 0

        regs_page = [r["_id"] for r in rows]
        by_reg = {d["registration_no"]: d for d in db.products.find({"registration_no": {"$in": regs_page}}, NO_ID)}
        products = [by_reg[r] for r in regs_page if r in by_reg]
        enrich_products(db, products, price_filter={"min": min_price, "max": max_price})
        return make_page([serialize(x) for x in products], total, p, search=search_info)

    # ---------- plain path
    use_score = used == "text" and (sort in (None, "relevance"))
    projection: dict = {"_id": 0}
    cursor_sort = [("product_name", 1)]
    if use_score:
        projection["relevance_score"] = {"$meta": "textScore"}
        cursor_sort = [("relevance_score", {"$meta": "textScore"})]
    elif sort == "price_asc" or sort == "price_desc":
        raise HTTPException(422, "Sorting by price requires min_price and/or max_price to be set.")

    total = db.products.count_documents(match)
    cur = db.products.find(match, projection).sort(cursor_sort).skip(p.skip).limit(p.page_size)
    products = list(cur)
    enrich_products(db, products)
    return make_page([serialize(x) for x in products], total, p, search=search_info)


@router.get("/{registration_no}", summary="Medicine with company and all pack sizes")
def get_medicine(registration_no: RegNo, db: Database = Depends(get_db)):
    product = db.products.find_one({"registration_no": registration_no}, NO_ID)
    if product is None:
        raise HTTPException(404, f"No medicine with registration number '{registration_no}'.")
    enrich_products(db, [product])
    product["observation_count"] = db.price_observations.count_documents({"registration_no": registration_no})
    return serialize(product)


@router.get("/{registration_no}/packs", summary="Pack sizes and current MRP of a medicine")
def medicine_packs(registration_no: RegNo, db: Database = Depends(get_db)):
    if db.products.count_documents({"registration_no": registration_no}, limit=1) == 0:
        raise HTTPException(404, f"No medicine with registration number '{registration_no}'.")
    packs = [serialize(d) for d in db.packs.find({"registration_no": registration_no}, {"_id": 0, "content_hash": 0})
             .sort("current_mrp_pkr", 1)]
    return {"registration_no": registration_no, "count": len(packs), "packs": packs}


@router.get("/{registration_no}/history", summary="Price history (observations + detected changes)")
def medicine_history(
    registration_no: RegNo,
    pack_size: str | None = Query(None, max_length=100, description="e.g. (1's pack). Omit for all packs"),
    synthetic: SyntheticMode = Query("include", description="How to treat synthetic test price changes"),
    db: Database = Depends(get_db),
):
    return serialize(pack_history(db, registration_no, clean_text(pack_size), synthetic))


@router.get("/{registration_no}/alternatives", summary="Medicines with the identical composition, cheapest first")
def medicine_alternatives(
    registration_no: RegNo,
    limit: int = Query(20, ge=1, le=50),
    db: Database = Depends(get_db),
):
    product = db.products.find_one({"registration_no": registration_no}, NO_ID)
    if product is None:
        raise HTTPException(404, f"No medicine with registration number '{registration_no}'.")
    composition = product.get("composition")
    if not composition:
        return {"registration_no": registration_no, "composition": None, "count": 0, "alternatives": []}

    others = list(db.products.find(
        {"composition": composition, "registration_no": {"$ne": registration_no}}, NO_ID).limit(500))
    enrich_products(db, others)
    others.sort(key=lambda x: (x["price_range"] is None, (x["price_range"] or {}).get("min", 0)))
    return serialize({
        "registration_no": registration_no,
        "composition": composition,
        "note": "Matched on identical composition text only; always confirm strength and dosage form with a pharmacist.",
        "count": len(others),
        "alternatives": others[:limit],
    })
