"""Lab manual coverage (Labs 1-14) exposed through the API.

    Lab 01 environment            /health, /health/db, scripts/verify_db.py
    Lab 02 MongoDB commands       /data/...  (find, filter, sort, projection, skip/limit)
    Lab 03 aggregation pipeline   /analytics/*, /lab-tests/providers, /price-changes/summary
    Lab 04 create DB/collections  30 collections, /data/collections, project_entity_catalog
    Lab 05 CRUD                   /claims, /lab-manual/practice/items
    Lab 06 designing pipelines    /analytics/centres-by-city, /analytics/package-prices
    Lab 07 indexing               /lab-manual/indexes/{database}/{collection}
    Lab 08 query optimisation     /lab-manual/explain
    Lab 09 mid-term               core entities, ERD, validators (report sections 5-8)
    Lab 10 transactions           /lab-manual/transactions/*
    Lab 11 concurrency control    /lab-manual/practice/items (optimistic), /lab-manual/locks/*
    Lab 12 scaling and sharding   /lab-manual/cluster
    Lab 13 views and security     /lab-manual/views, /lab-manual/security
    Lab 14 NoSQL injection        input validation everywhere; tests/test_nosql_injection.py

Only the practice collections (lab_crud_practice, lab_transaction_practice, lab_transaction_practice_locks)
are ever written here, and every write needs the X-API-Key header. Real data is never modified.
"""

from datetime import datetime, timedelta, timezone
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from .. import lab_ops
from ..config import Settings, get_settings
from ..database import get_client, get_db, get_osm_db
from ..deps import require_api_key
from ..schemas import PageOut
from ..utils import NO_ID, Pagination, clean_text, make_page, rx_contains, rx_exact, serialize

router = APIRouter(prefix="/lab-manual", tags=["Lab manual (Labs 1-14)"])

PRACTICE = "lab_crud_practice"
LOCKS = "lab_transaction_practice_locks"
LOCK_SECONDS = 30
NameParam = Annotated[str, Path(pattern=r"^[A-Za-z0-9_\-. ]{1,64}$")]

COVERAGE = [
    (1, "Set up the working environment", ["Atlas cluster and database user", "Python virtual environment", ".env configuration"],
     ["GET /health", "GET /health/db", "scripts/verify_db.py"]),
    (2, "NoSQL MongoDB commands", ["find with filters, sort, projection, skip/limit on any collection"],
     ["GET /data/collections", "GET /data/{primary|osm}/{collection}"]),
    (3, "NoSQL MongoDB aggregation pipeline", ["$group, $sort, $limit, $lookup-style joins in Python"],
     ["GET /analytics/company-products", "GET /lab-tests/providers", "GET /price-changes/summary"]),
    (4, "Create database, collections and documents (Compass)", ["30 collections in 2 databases", "project_entity_catalog describes the entities"],
     ["GET /data/collections", "GET /data/primary/project_entity_catalog"]),
    (5, "CRUD with the shell and Compass", ["claims CRUD with validation", "practice item CRUD"],
     ["POST/PUT/PATCH/DELETE /claims", "POST/PATCH/DELETE /lab-manual/practice/items"]),
    (6, "Designing aggregation pipelines", ["facility counts per city and type", "package price statistics per city"],
     ["GET /analytics/centres-by-city", "GET /analytics/package-prices", "GET /analytics/price-bands"]),
    (7, "Indexing", ["unique, compound, text and TTL indexes", "extra indexes via a dry-run script"],
     ["GET /lab-manual/indexes/{database}/{collection}", "scripts/ensure_indexes.py"]),
    (8, "Query optimisation", ["explain('executionStats') compared with a forced collection scan"],
     ["GET /lab-manual/explain"]),
    (9, "Mid-term exam", ["core entities, ERD/EERD, NoSQL mapping, validators, CRUD, pipelines, indexes"],
     ["Report sections 5 to 8"]),
    (10, "Data consistency with transactions", ["multi-document transfer that commits or rolls back together"],
     ["POST /lab-manual/transactions/transfer", "GET /lab-manual/transactions/accounts"]),
    (11, "Concurrency control", ["optimistic locking with a version field", "pessimistic locks with a 30 s TTL index"],
     ["PATCH /lab-manual/practice/items/{name}", "POST /lab-manual/locks/{resource}/acquire"]),
    (12, "Scaling and sharding", ["topology report and shard-key design recommendations"],
     ["GET /lab-manual/cluster"]),
    (13, "Views, materialized views and DB security", ["facilities_lab_view and facilities_materialized_lab", "API key, roles, rate limits"],
     ["GET /lab-manual/views", "GET /lab-manual/views/facilities", "GET /lab-manual/security"]),
    (14, "NoSQL injection", ["clients can never send operators", "regex escaping", "typed and length-limited parameters"],
     ["Every endpoint", "tests/test_nosql_injection.py"]),
]

SHARD_ADVICE = [
    {"collection": "price_observations", "suggested_key": {"registration_no": "hashed"},
     "why": "Largest, write-heavy history collection; queries filter by registration_no, and hashing spreads inserts evenly."},
    {"collection": "products", "suggested_key": {"company_id": 1, "registration_no": 1},
     "why": "Supports the company to products lookup and keeps the unique registration_no per shard key prefix."},
    {"collection": "packs", "suggested_key": {"registration_no": 1, "pack_size": 1},
     "why": "Matches the existing unique index, so the shard key is already a prefix of a unique index."},
    {"collection": "facilities", "suggested_key": {"city": 1, "facility_id": 1},
     "why": "Most queries filter by city; facility_id keeps chunks splittable."},
    {"collection": "healthscope.facilities (OSM)", "suggested_key": "not recommended",
     "why": "Only 301 documents; sharding adds cost with no benefit. Use a 2dsphere index instead."},
]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ------------------------------------------------------------------ coverage
@router.get("/coverage", summary="Which lab (1-14) is implemented where")
def coverage():
    return {"labs": [{"lab": n, "topic": t, "implemented": True, "what": what, "where": where} for n, t, what, where in COVERAGE],
            "note": "Practice writes only touch lab_crud_practice, lab_transaction_practice and lab_transaction_practice_locks."}


# ------------------------------------------------------------------ Labs 5 and 11: practice CRUD + optimistic locking
class ItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_name: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-. ]+$")
    quantity: int = Field(ge=0, le=1_000_000)


class ItemUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: int = Field(ge=0, le=1_000_000)
    expected_version: int | None = Field(
        None, ge=1, description="Optimistic lock: the update only applies if the stored version still equals this.")


@router.get("/practice/items", response_model=PageOut, summary="Lab 5/11 practice items (item_name, quantity, version)")
def list_items(p: Pagination = Depends(), db: Database = Depends(get_db)):
    total = db[PRACTICE].count_documents({})
    items = [serialize(d) for d in db[PRACTICE].find({}, NO_ID).sort("item_name", 1).skip(p.skip).limit(p.page_size)]
    return make_page(items, total, p)


@router.get("/practice/items/{item_name}", summary="One practice item")
def get_item(item_name: NameParam, db: Database = Depends(get_db)):
    doc = db[PRACTICE].find_one({"item_name": item_name}, NO_ID)
    if doc is None:
        raise HTTPException(404, f"No item '{item_name}'.")
    return serialize(doc)


@router.post("/practice/items", status_code=201, dependencies=[Depends(require_api_key)], summary="Create a practice item (version starts at 1)")
def create_item(body: ItemCreate, db: Database = Depends(get_db)):
    if db[PRACTICE].find_one({"item_name": body.item_name}, {"_id": 1}):
        raise HTTPException(409, f"Item '{body.item_name}' already exists.")
    doc = {"item_name": body.item_name, "quantity": body.quantity, "version": 1}
    db[PRACTICE].insert_one(dict(doc))
    return doc


@router.patch("/practice/items/{item_name}", dependencies=[Depends(require_api_key)],
              summary="Update quantity; pass expected_version for optimistic concurrency control")
def update_item(body: ItemUpdate, item_name: NameParam, db: Database = Depends(get_db)):
    flt: dict[str, Any] = {"item_name": item_name}
    if body.expected_version is not None:
        flt["version"] = body.expected_version
    # Atomic compare-and-set: the filter (including the expected version) and the update happen in one operation.
    before = db[PRACTICE].find_one_and_update(flt, {"$set": {"quantity": body.quantity}, "$inc": {"version": 1}}, projection=NO_ID)
    if before is not None:
        return {**serialize(before), "quantity": body.quantity, "version": int(before.get("version", 0)) + 1}
    current = db[PRACTICE].find_one({"item_name": item_name}, NO_ID)
    if current is None:
        raise HTTPException(404, f"No item '{item_name}'.")
    raise HTTPException(409, f"Version conflict: expected {body.expected_version}, stored version is {current.get('version')}. "
                             "Re-read the item and retry.")


@router.delete("/practice/items/{item_name}", dependencies=[Depends(require_api_key)], summary="Delete a practice item")
def delete_item(item_name: NameParam, db: Database = Depends(get_db)):
    if db[PRACTICE].delete_one({"item_name": item_name}).deleted_count != 1:
        raise HTTPException(404, f"No item '{item_name}'.")
    return {"deleted": item_name}


# ------------------------------------------------------------------ Lab 11: pessimistic locks (TTL)
class LockBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    owner: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-. ]+$")


@router.get("/locks", summary="Currently held locks (they expire after 30 seconds)")
def list_locks(db: Database = Depends(get_db)):
    now = _now()
    rows = []
    for d in db[LOCKS].find({}).limit(200):
        ts = _aware(d["ts"]) if isinstance(d.get("ts"), datetime) else None
        left = max(0.0, LOCK_SECONDS - (now - ts).total_seconds()) if ts else None
        if left == 0.0:
            continue  # expired, waiting for the TTL monitor to remove it
        rows.append({"resource": d["_id"], "owner": d.get("owner"), "seconds_left": round(left, 1) if left is not None else None})
    return {"locks": rows, "ttl_seconds": LOCK_SECONDS}


@router.post("/locks/{resource}/acquire", status_code=201, dependencies=[Depends(require_api_key)],
             summary="Take an exclusive lock on a resource name (409 if someone holds it)")
def acquire_lock(body: LockBody, resource: NameParam, db: Database = Depends(get_db)):
    now = _now()
    db[LOCKS].delete_one({"_id": resource, "ts": {"$lt": now - timedelta(seconds=LOCK_SECONDS)}})  # TTL sweep runs only every ~60 s
    try:
        db[LOCKS].insert_one({"_id": resource, "owner": body.owner, "ts": now})
    except DuplicateKeyError:
        holder = db[LOCKS].find_one({"_id": resource}) or {}
        raise HTTPException(409, f"'{resource}' is locked by '{holder.get('owner')}'.")
    return {"resource": resource, "owner": body.owner, "expires_in_seconds": LOCK_SECONDS}


@router.delete("/locks/{resource}", dependencies=[Depends(require_api_key)], summary="Release a lock you hold")
def release_lock(resource: NameParam,
                 owner: str = Query(..., min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-. ]+$"),
                 db: Database = Depends(get_db)):
    doc = db[LOCKS].find_one({"_id": resource})
    if doc is None:
        raise HTTPException(404, f"No lock on '{resource}'.")
    if doc.get("owner") != owner:
        raise HTTPException(409, f"'{resource}' is held by '{doc.get('owner')}', not '{owner}'.")
    db[LOCKS].delete_one({"_id": resource, "owner": owner})
    return {"released": resource}


# ------------------------------------------------------------------ Lab 10: transactions
class AccountCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_name: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-. ]+$")
    balance: float = Field(ge=0, le=1_000_000_000)


class TransferBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-. ]+$")
    target: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-. ]+$")
    amount: float = Field(gt=0, le=1_000_000_000)
    simulate_failure: bool = Field(False, description="Fail after the debit to demonstrate rollback")


@router.get("/transactions/accounts", summary="Practice accounts used by the transaction lab")
def list_accounts(db: Database = Depends(get_db)):
    rows = [serialize(d) for d in db[lab_ops.ACCOUNTS].find({}, NO_ID).sort("account_name", 1).limit(200)]
    return {"accounts": rows, "count": len(rows)}


@router.post("/transactions/accounts", status_code=201, dependencies=[Depends(require_api_key)], summary="Create a practice account")
def create_account(body: AccountCreate, db: Database = Depends(get_db)):
    if db[lab_ops.ACCOUNTS].find_one({"account_name": body.account_name}, {"_id": 1}):
        raise HTTPException(409, f"Account '{body.account_name}' already exists.")
    db[lab_ops.ACCOUNTS].insert_one({"account_name": body.account_name, "balance": body.balance})
    return {"account_name": body.account_name, "balance": body.balance}


@router.post("/transactions/transfer", dependencies=[Depends(require_api_key)],
             summary="Atomic transfer between two practice accounts (commit, or rollback with simulate_failure)")
def transfer(body: TransferBody, db: Database = Depends(get_db)):
    if body.source == body.target:
        raise HTTPException(422, "source and target must be different accounts.")
    try:
        return lab_ops.transfer_funds(db, body.source, body.target, body.amount, body.simulate_failure)
    except lab_ops.LabError as exc:
        raise HTTPException(exc.status, exc.message)


# ------------------------------------------------------------------ Lab 7: indexes
@router.get("/indexes/{database}/{collection}", summary="Indexes of a collection (name, keys, unique, TTL, partial)")
def indexes(
    database: Literal["primary", "osm"],
    collection: str = Path(pattern=r"^[A-Za-z0-9_\-.]{1,64}$"),
    db: Database = Depends(get_db),
    osm: Database = Depends(get_osm_db),
):
    target = db if database == "primary" else osm
    if collection.startswith("system.") or collection not in target.list_collection_names():
        raise HTTPException(404, f"Collection '{collection}' not found in '{target.name}'.")
    out = []
    for name, spec in target[collection].index_information().items():
        out.append({
            "name": name,
            "keys": [[k, v] for k, v in spec.get("key", [])],
            "unique": bool(spec.get("unique", False)),
            "ttl_seconds": spec.get("expireAfterSeconds"),
            "sparse": bool(spec.get("sparse", False)),
            "partial": bool(spec.get("partialFilterExpression")),
        })
    return {"database": target.name, "collection": collection, "count": len(out), "indexes": out}


# ------------------------------------------------------------------ Lab 8: explain
PRESETS = {
    "product_by_registration": {"db": "primary", "collection": "products", "needs": ["value"], "default": "053882",
                                "about": "Exact lookup on the unique registration_no index"},
    "packs_price_range": {"db": "primary", "collection": "packs", "needs": ["min_price", "max_price"], "default": None,
                          "about": "Range scan on the (current_mrp_pkr, effective_from) index"},
    "products_text_search": {"db": "primary", "collection": "products", "needs": ["value"], "default": "paracetamol",
                             "about": "$text search on the composition / product_name text index"},
    "alternatives_by_composition": {"db": "primary", "collection": "products", "needs": ["value"], "default": "Paracetamol",
                                    "about": "Equality on composition (index from scripts/ensure_indexes.py)"},
    "lab_prices_by_provider": {"db": "primary", "collection": "lab_test_prices", "needs": ["value"], "default": "Chughtai Lab",
                               "about": "Equality on provider, using the (provider, test_name, is_synthetic) index"},
}


@router.get("/explain/presets", summary="Queries that can be explained")
def explain_presets():
    return {"presets": [{"name": k, "collection": v["collection"], "about": v["about"], "parameters": v["needs"]} for k, v in PRESETS.items()]}


@router.get("/explain", summary="explain('executionStats') of a fixed query; compare with force_scan=true")
def explain(
    preset: Literal["product_by_registration", "packs_price_range", "products_text_search",
                    "alternatives_by_composition", "lab_prices_by_provider"],
    value: str | None = Query(None, max_length=100),
    min_price: float = Query(100, ge=0),
    max_price: float = Query(500, ge=0),
    force_scan: bool = Query(False, description="Hint a collection scan ($natural) to compare against the index plan"),
    db: Database = Depends(get_db),
):
    spec = PRESETS[preset]
    v = clean_text(value) or spec["default"]
    if preset == "product_by_registration":
        flt: dict = {"registration_no": v}
    elif preset == "packs_price_range":
        if min_price > max_price:
            raise HTTPException(422, "min_price cannot be greater than max_price.")
        flt = {"current_mrp_pkr": {"$gte": min_price, "$lte": max_price}}
    elif preset == "products_text_search":
        if force_scan:
            raise HTTPException(422, "A $text query cannot run as a collection scan; use another preset for the comparison.")
        flt = {"$text": {"$search": v}}
    elif preset == "alternatives_by_composition":
        flt = {"composition": v}
    else:
        flt = {"provider": v}
    raw = lab_ops.explain_find(db, spec["collection"], flt, {"$natural": 1} if force_scan else None)
    return {"preset": preset, "collection": spec["collection"], "forced_collection_scan": force_scan,
            "summary": lab_ops.summarise_explain(raw)}


# ------------------------------------------------------------------ Lab 12: scaling and sharding
@router.get("/cluster", summary="Topology facts and shard-key recommendations (read-only)")
def cluster():
    try:
        info = lab_ops.cluster_info(get_client())
    except Exception:  # noqa: BLE001 - topology is informational; never fail the page for it
        info = {"error": "Topology could not be read with the current database user."}
    return {"topology": info, "shard_key_recommendations": SHARD_ADVICE,
            "note": "Recommendations are a design proposal. Nothing is sharded or changed by this API."}


# ------------------------------------------------------------------ Lab 13: views and security
VIEW_SOURCES = {"view": "facilities_lab_view", "materialized": "facilities_materialized_lab"}


@router.get("/views", summary="Status of the facilities view and its materialized copy")
def views_status(db: Database = Depends(get_db)):
    types = lab_ops.safe(lambda: lab_ops.collection_types(db), {}) or {}
    rows = []
    for kind, name in VIEW_SOURCES.items():
        info = types.get(name)
        rows.append({"role": kind, "collection": name, "exists": name in db.list_collection_names(),
                     "type": (info or {}).get("type"), "view_on": (info or {}).get("view_on"),
                     "pipeline_stages": (info or {}).get("pipeline_stages"), "documents": db[name].count_documents({})})
    counts = [r["documents"] for r in rows]
    return {"views": rows, "counts_match": len(set(counts)) == 1,
            "explanation": "A view runs its pipeline on every read; a materialized view stores the pipeline's result and must be refreshed "
                           "(scripts/refresh_materialized_view.py). Equal counts do not prove identical content."}


@router.get("/views/facilities", response_model=PageOut, summary="Read facilities through the view or the materialized copy")
def view_facilities(
    source: Literal["view", "materialized"] = "materialized",
    q: str | None = Query(None, max_length=100),
    city: str | None = Query(None, max_length=100),
    facility_type: str | None = Query(None, max_length=50),
    p: Pagination = Depends(),
    db: Database = Depends(get_db),
):
    coll = VIEW_SOURCES[source]
    flt: dict = {}
    if q := clean_text(q):
        flt["name"] = rx_contains(q)
    if city := clean_text(city):
        flt["city"] = rx_exact(city)
    if facility_type := clean_text(facility_type):
        flt["facility_type"] = rx_exact(facility_type)
    total = db[coll].count_documents(flt)
    items = [serialize(d) for d in db[coll].find(flt, NO_ID).sort("name", 1).skip(p.skip).limit(p.page_size)]
    return make_page(items, total, p, source=coll)


@router.get("/security", dependencies=[Depends(require_api_key)], summary="Access-control posture of this API (needs the API key)")
def security(settings: Settings = Depends(get_settings)):
    roles = lab_ops.safe(lambda: lab_ops.connection_roles(get_client()), None)
    return {
        "api": {
            "writes_enabled": bool(settings.api_key),
            "write_endpoints_require_api_key": True,
            "read_rate_limit_per_minute": settings.rate_limit_per_minute,
            "write_rate_limit_per_minute": settings.write_rate_limit_per_minute,
            "max_body_bytes": settings.max_body_bytes,
            "cors_origins": len(settings.cors_origin_list),
            "docs_enabled": settings.enable_docs,
            "explorer_enabled": settings.explorer_enabled,
            "explorer_hidden_collections": sorted(c.strip() for c in settings.explorer_hidden_collections.split(",") if c.strip()),
        },
        "database_user_roles": roles if roles is not None else "not available",
        "recommendation": "Connect with a least-privilege user: read on both databases plus readWrite only on facility_service_claims "
                          "and the three practice collections.",
    }
