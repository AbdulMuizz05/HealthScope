from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.database import Database

from ..database import get_db
from ..deps import RegNo
from ..queries import pack_history, product_names
from ..schemas import PageOut
from ..utils import PACK_PROJECTION, Pagination, SyntheticMode, clean_text, make_page, price_range_filter, serialize

router = APIRouter(prefix="/packs", tags=["Packs & Prices"])

PackSort = Literal["price_asc", "price_desc", "newest"]


@router.get("", response_model=PageOut, summary="List packs, filter by price range")
def list_packs(
    min_price: float | None = Query(None, ge=0),
    max_price: float | None = Query(None, ge=0),
    registration_no: str | None = Query(None, pattern=r"^[A-Za-z0-9._\- ]{1,40}$"),
    sort: PackSort = "price_asc",
    p: Pagination = Depends(),
    db: Database = Depends(get_db),
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(422, "min_price cannot be greater than max_price.")
    flt = price_range_filter(min_price, max_price)
    if registration_no:
        flt["registration_no"] = registration_no

    order = {
        "price_asc": [("current_mrp_pkr", 1), ("effective_from", -1)],
        "price_desc": [("current_mrp_pkr", -1), ("effective_from", -1)],
        "newest": [("effective_from", -1), ("current_mrp_pkr", 1)],
    }[sort]
    total = db.packs.count_documents(flt)
    packs = list(db.packs.find(flt, PACK_PROJECTION).sort(order).skip(p.skip).limit(p.page_size))
    names = product_names(db, (x["registration_no"] for x in packs))
    for x in packs:
        x["product_name"] = names.get(x["registration_no"])
    return make_page([serialize(x) for x in packs], total, p)


@router.get("/{registration_no}", summary="All packs of a registration number")
def get_packs(registration_no: RegNo, db: Database = Depends(get_db)):
    packs = [serialize(d) for d in db.packs.find({"registration_no": registration_no}, PACK_PROJECTION).sort("current_mrp_pkr", 1)]
    if not packs:
        raise HTTPException(404, f"No packs for registration number '{registration_no}'.")
    return {"registration_no": registration_no, "count": len(packs), "packs": packs}


@router.get("/{registration_no}/history", summary="Price history of a pack (alias of /medicines/{reg}/history)")
def get_pack_history(
    registration_no: RegNo,
    pack_size: str | None = Query(None, max_length=100),
    synthetic: SyntheticMode = "include",
    db: Database = Depends(get_db),
):
    return serialize(pack_history(db, registration_no, clean_text(pack_size), synthetic))
