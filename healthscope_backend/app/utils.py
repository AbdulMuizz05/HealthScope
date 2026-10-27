"""Shared helpers: serialization, pagination, filters."""

import math
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Literal

from bson import ObjectId
from bson.decimal128 import Decimal128
from fastapi import Query

from .config import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, SYNTHETIC_NOTICE

SyntheticMode = Literal["include", "exclude", "only"]

NO_ID = {"_id": 0}
PACK_PROJECTION = {"_id": 0, "content_hash": 0}


def serialize(value: Any) -> Any:
    """Convert BSON types into JSON-safe values. A top-level `_id` becomes `id`."""
    if isinstance(value, dict):
        return {("id" if k == "_id" else k): serialize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [serialize(v) for v in value]
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal128):
        return float(value.to_decimal())
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


class Pagination:
    """`page` / `page_size` query parameters (page_size is capped at MAX_PAGE_SIZE)."""

    def __init__(
        self,
        page: int = Query(1, ge=1, le=100_000, description="1-based page number"),
        page_size: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE, description="Items per page"),
    ):
        self.page = page
        self.page_size = page_size

    @property
    def skip(self) -> int:
        return (self.page - 1) * self.page_size


def make_page(items: list, total: int, p: Pagination, **extra: Any) -> dict:
    pages = math.ceil(total / p.page_size) if total else 0
    out = {
        "items": items,
        "total": total,
        "page": p.page,
        "page_size": p.page_size,
        "pages": pages,
        "has_next": p.page < pages,
    }
    notice = extra.pop("notice", None)
    if notice is None and any(isinstance(i, dict) and i.get("is_synthetic") is True for i in items):
        notice = SYNTHETIC_NOTICE
    if notice:
        out["notice"] = notice
    out.update(extra)
    return out


def paginate_find(coll, flt: dict, p: Pagination, sort=None, projection=NO_ID, **extra: Any) -> dict:
    """count + find with skip/limit and serialization."""
    total = coll.count_documents(flt)
    cur = coll.find(flt, projection)
    if sort:
        cur = cur.sort(sort)
    items = [serialize(d) for d in cur.skip(p.skip).limit(p.page_size)]
    return make_page(items, total, p, **extra)


def synthetic_filter(mode: SyntheticMode) -> dict:
    if mode == "exclude":
        return {"is_synthetic": {"$ne": True}}
    if mode == "only":
        return {"is_synthetic": True}
    return {}


def clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def rx_contains(text: str) -> dict:
    """Case-insensitive 'contains' regex. User text is always escaped (no regex injection)."""
    return {"$regex": re.escape(text), "$options": "i"}


def rx_exact(text: str) -> dict:
    return {"$regex": f"^{re.escape(text)}$", "$options": "i"}


def rx_prefix(text: str) -> dict:
    return {"$regex": f"^{re.escape(text)}", "$options": "i"}


def price_range_filter(min_price: float | None, max_price: float | None, field: str = "current_mrp_pkr") -> dict:
    cond: dict[str, float] = {}
    if min_price is not None:
        cond["$gte"] = min_price
    if max_price is not None:
        cond["$lte"] = max_price
    return {field: cond} if cond else {}


def round2(value: Any) -> Any:
    return round(value, 2) if isinstance(value, (int, float)) and not isinstance(value, bool) else value
