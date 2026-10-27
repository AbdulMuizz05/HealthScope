"""Reusable query helpers shared by several routers."""

from collections import defaultdict

from fastapi import HTTPException
from pymongo.database import Database

from .config import SYNTHETIC_NOTICE
from .utils import NO_ID, PACK_PROJECTION, SyntheticMode, round2, synthetic_filter

COMPANY_BRIEF = {"_id": 0, "company_id": 1, "name": 1, "licence_type": 1, "licence_no": 1}


def fetch_companies(db: Database, company_ids) -> dict:
    ids = [i for i in set(company_ids) if i]
    if not ids:
        return {}
    return {c["company_id"]: c for c in db.companies.find({"company_id": {"$in": ids}}, COMPANY_BRIEF)}


def fetch_packs(db: Database, registration_nos: list[str]) -> dict[str, list]:
    packs: dict[str, list] = defaultdict(list)
    if not registration_nos:
        return packs
    cursor = db.packs.find({"registration_no": {"$in": registration_nos}}, PACK_PROJECTION).sort("current_mrp_pkr", 1)
    for d in cursor:
        packs[d["registration_no"]].append(d)
    return packs


def enrich_products(db: Database, products: list[dict], price_filter: dict | None = None) -> list[dict]:
    """Attach `company`, `packs` and `price_range` to each product (references -> joined view)."""
    regs = [p["registration_no"] for p in products]
    companies = fetch_companies(db, (p.get("company_id") for p in products))
    packs = fetch_packs(db, regs)
    lo = (price_filter or {}).get("min")
    hi = (price_filter or {}).get("max")

    for p in products:
        plist = packs.get(p["registration_no"], [])
        if price_filter:
            for pk in plist:
                price = pk.get("current_mrp_pkr")
                ok = isinstance(price, (int, float)) and (lo is None or price >= lo) and (hi is None or price <= hi)
                pk["in_price_range"] = bool(ok)
        prices = [x["current_mrp_pkr"] for x in plist if isinstance(x.get("current_mrp_pkr"), (int, float))]
        p["company"] = companies.get(p.get("company_id"))
        p["packs"] = plist
        p["price_range"] = {"min": min(prices), "max": max(prices)} if prices else None
    return products


def product_names(db: Database, registration_nos) -> dict[str, str]:
    regs = list({r for r in registration_nos if r})
    if not regs:
        return {}
    cur = db.products.find({"registration_no": {"$in": regs}}, {"_id": 0, "registration_no": 1, "product_name": 1})
    return {d["registration_no"]: d.get("product_name") for d in cur}


def pack_history(db: Database, registration_no: str, pack_size: str | None, synthetic: SyntheticMode = "include") -> dict:
    """Price observations grouped by pack (Pipeline E) plus detected price changes."""
    product = db.products.find_one({"registration_no": registration_no}, {"_id": 0, "product_name": 1})
    if product is None:
        raise HTTPException(404, f"No medicine with registration number '{registration_no}'.")

    flt: dict = {"registration_no": registration_no}
    if pack_size:
        flt["pack_size"] = pack_size

    observations = list(
        db.price_observations.find(flt, NO_ID).sort([("pack_size", 1), ("observed_at", 1)]).limit(5000)
    )
    changes = list(db.price_changes.find({**flt, **synthetic_filter(synthetic)}, NO_ID).limit(1000))

    series: dict[str, list] = defaultdict(list)
    for o in observations:
        series[o["pack_size"]].append(o)

    out_series = []
    for size, points in series.items():
        first, last = points[0].get("mrp_pkr"), points[-1].get("mrp_pkr")
        pct = None
        if len(points) > 1 and isinstance(first, (int, float)) and first > 0 and isinstance(last, (int, float)):
            pct = round2((last - first) / first * 100)
        out_series.append({
            "pack_size": size,
            "observation_count": len(points),
            "first_price_pkr": first,
            "latest_price_pkr": last,
            "change_pct": pct,
            "observations": points,
        })

    snapshots = {o.get("snapshot_id") for o in observations}
    notices = []
    if len(snapshots) <= 1:
        notices.append(
            "Only one crawl snapshot exists, so no real price trend can be shown yet. "
            "History appears after additional snapshots are collected."
        )
    if any(c.get("is_synthetic") for c in changes):
        notices.append(SYNTHETIC_NOTICE)

    return {
        "registration_no": registration_no,
        "product_name": product.get("product_name"),
        "snapshot_count": len(snapshots),
        "series": out_series,
        "price_changes": changes,
        "notice": " ".join(notices) or None,
    }
