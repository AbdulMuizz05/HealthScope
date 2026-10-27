from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.database import Database

from ..database import get_db
from ..deps import CompanyId
from ..queries import enrich_products
from ..schemas import PageOut
from ..utils import NO_ID, Pagination, clean_text, make_page, rx_contains, serialize

router = APIRouter(prefix="/companies", tags=["Companies"])


def _product_counts(db: Database, company_ids: list[str]) -> dict[str, int]:
    rows = db.products.aggregate([
        {"$match": {"company_id": {"$in": company_ids}}},
        {"$group": {"_id": "$company_id", "n": {"$sum": 1}}},
    ])
    return {r["_id"]: r["n"] for r in rows}


@router.get("", response_model=PageOut, summary="List / search pharmaceutical companies")
def list_companies(
    q: str | None = Query(None, max_length=100, description="Company name contains"),
    licence_type: Literal["DML", "DSL"] | None = None,
    p: Pagination = Depends(),
    db: Database = Depends(get_db),
):
    flt: dict = {}
    if q := clean_text(q):
        flt["name"] = rx_contains(q)
    if licence_type:
        flt["licence_type"] = licence_type
    total = db.companies.count_documents(flt)
    companies = list(db.companies.find(flt, NO_ID).sort("name", 1).skip(p.skip).limit(p.page_size))
    counts = _product_counts(db, [c["company_id"] for c in companies])
    for c in companies:
        c["product_count"] = counts.get(c["company_id"], 0)
    return make_page([serialize(c) for c in companies], total, p)


@router.get("/{company_id}", summary="Company with licence details and product breakdown")
def get_company(company_id: CompanyId, db: Database = Depends(get_db)):
    company = db.companies.find_one({"company_id": company_id}, NO_ID)
    if company is None:
        raise HTTPException(404, f"No company '{company_id}'.")
    breakdown = {r["_id"] or "uncategorised": r["n"] for r in db.products.aggregate([
        {"$match": {"company_id": company_id}},
        {"$group": {"_id": "$category", "n": {"$sum": 1}}},
    ])}
    company["product_count"] = sum(breakdown.values())
    company["products_by_category"] = breakdown
    return serialize(company)


@router.get("/{company_id}/products", response_model=PageOut, summary="Products registered to a company")
def company_products(
    company_id: CompanyId,
    q: str | None = Query(None, max_length=100, description="Filter by product name / composition"),
    category: Literal["Essential", "Low Price"] | None = None,
    include_packs: bool = True,
    p: Pagination = Depends(),
    db: Database = Depends(get_db),
):
    if db.companies.count_documents({"company_id": company_id}, limit=1) == 0:
        raise HTTPException(404, f"No company '{company_id}'.")
    flt: dict = {"company_id": company_id}  # served by the (company_id, category) compound index
    if category:
        flt["category"] = category
    if q := clean_text(q):
        flt["$or"] = [{"product_name": rx_contains(q)}, {"composition": rx_contains(q)}]
    total = db.products.count_documents(flt)
    products = list(db.products.find(flt, NO_ID).sort("product_name", 1).skip(p.skip).limit(p.page_size))
    if include_packs:
        enrich_products(db, products)
    return make_page([serialize(x) for x in products], total, p)
