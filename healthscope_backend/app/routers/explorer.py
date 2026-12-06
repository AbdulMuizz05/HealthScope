"""Generic read-only "data explorer".

Any collection that exists in the two configured databases (medicine_real and healthscope) is served
automatically - including collections added to Atlas after this API was written. No code is needed per
new entity.

    GET /data/collections                          every collection, document count, field names
    GET /data/{database}/{collection}              list: search, filters, sorting, projection, pagination
    GET /data/{database}/{collection}/schema       fields and types inferred from a sample of documents
    GET /data/{database}/{collection}/{doc_id}     one document by _id

`{database}` is `primary` (DB_NAME) or `osm` (OSM_DB_NAME); the real database names also work.

It is strictly read-only, never accepts raw Mongo operators from the client, hides system collections,
can hide further collections (EXPLORER_HIDDEN_COLLECTIONS) and strips secret-looking fields.
"""

import re
from typing import Annotated, Any, Literal

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pymongo.collection import Collection
from pymongo.database import Database

from ..config import Settings, get_settings
from ..database import get_db, get_osm_db
from ..schemas import PageOut
from ..utils import Pagination, clean_text, make_page, rx_contains, serialize

router = APIRouter(prefix="/data", tags=["Data explorer"])

SAMPLE_SIZE = 50
MAX_FILTERS = 10
MAX_SEARCH_FIELDS = 15
MAX_PROJECTION_FIELDS = 30
FIELD_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z0-9_]+){0,4}$")
SECRET_KEY_RE = re.compile(r"(password|passwd|secret|token|api[_-]?key|private[_-]?key|credential)", re.I)

DbName = Annotated[str, Path(pattern=r"^[A-Za-z0-9_\-]{1,64}$", description="primary, osm, or the database name")]
CollName = Annotated[str, Path(pattern=r"^[A-Za-z0-9_\-.]{1,64}$", description="Collection name")]


# ---------------------------------------------------------------- helpers
def _check_enabled(settings: Settings) -> None:
    if not settings.explorer_enabled:
        raise HTTPException(404, "The data explorer is disabled on this server (EXPLORER_ENABLED=false).")


def _hidden(settings: Settings) -> set[str]:
    return {c.strip().lower() for c in settings.explorer_hidden_collections.split(",") if c.strip()}


def _resolve_db(database: str, settings: Settings, db: Database, osm: Database) -> Database:
    key = database.lower()
    if key in ("primary", "main", settings.db_name.lower()):
        return db
    if key in ("osm", settings.osm_db_name.lower()):
        return osm
    raise HTTPException(404, f"Unknown database '{database}'. Use 'primary' ({settings.db_name}) or 'osm' ({settings.osm_db_name}).")


def _visible_names(target: Database, settings: Settings) -> list[str]:
    hidden = _hidden(settings)
    names = target.list_collection_names()
    return sorted(n for n in names if not n.startswith("system.") and n.lower() not in hidden)


def _get_collection(target: Database, name: str, settings: Settings) -> Collection:
    if name not in _visible_names(target, settings):
        raise HTTPException(404, f"Collection '{name}' not found in database '{target.name}'.")
    return target[name]


def _redact(value: Any) -> Any:
    """Drop secret-looking keys anywhere in a document."""
    if isinstance(value, dict):
        return {k: _redact(v) for k, v in value.items() if not SECRET_KEY_RE.search(str(k))}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    return value


def _out(doc: dict) -> dict:
    return serialize(_redact(doc))


def _type_name(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "array"
    if isinstance(v, dict):
        return "object"
    if isinstance(v, ObjectId):
        return "objectId"
    return type(v).__name__.lower()


def _infer_schema(coll: Collection) -> dict[str, list[str]]:
    fields: dict[str, set[str]] = {}
    for doc in coll.find({}).limit(SAMPLE_SIZE):
        for k, v in _redact(doc).items():
            fields.setdefault(k, set()).add(_type_name(v))
    return {k: sorted(v) for k, v in fields.items()}


def _coerce(raw: str) -> list[Any]:
    """A filter value may be a string, number or boolean in the database: try the plausible ones."""
    candidates: list[Any] = [raw]
    low = raw.lower()
    if low in ("true", "false"):
        candidates.append(low == "true")
    if low == "null":
        candidates.append(None)
    try:
        candidates.append(int(raw))
    except ValueError:
        try:
            f = float(raw)
            if f == f and f not in (float("inf"), float("-inf")):
                candidates.append(f)
        except ValueError:
            pass
    return candidates


def _check_field(name: str) -> str:
    if len(name) > 64 or not FIELD_RE.match(name) or SECRET_KEY_RE.search(name):
        raise HTTPException(422, f"Invalid field name '{name}'.")
    return name


def _parse_doc_id(doc_id: str) -> list[Any]:
    ids: list[Any] = [doc_id]
    if ObjectId.is_valid(doc_id):
        ids.append(ObjectId(doc_id))
    try:
        ids.append(int(doc_id))
    except ValueError:
        pass
    return ids


# ---------------------------------------------------------------- endpoints
@router.get("/collections", summary="Every collection in both databases (auto-discovered)")
def list_collections(
    settings: Settings = Depends(get_settings),
    db: Database = Depends(get_db),
    osm: Database = Depends(get_osm_db),
):
    _check_enabled(settings)
    out = []
    for alias, target in (("primary", db), ("osm", osm)):
        for name in _visible_names(target, settings):
            coll = target[name]
            out.append({
                "database": alias,
                "database_name": target.name,
                "collection": name,
                "documents": coll.estimated_document_count(),
                "fields": sorted(_infer_schema(coll).keys()),
                "url": f"/data/{alias}/{name}",
            })
    return {"collections": out, "total": len(out)}


@router.get("/{database}/{collection}/schema", summary="Fields and types inferred from a sample")
def collection_schema(
    database: DbName,
    collection: CollName,
    settings: Settings = Depends(get_settings),
    db: Database = Depends(get_db),
    osm: Database = Depends(get_osm_db),
):
    _check_enabled(settings)
    target = _resolve_db(database, settings, db, osm)
    coll = _get_collection(target, collection, settings)
    return {
        "database": target.name,
        "collection": collection,
        "documents": coll.estimated_document_count(),
        "sampled": SAMPLE_SIZE,
        "fields": _infer_schema(coll),
    }


@router.get("/{database}/{collection}", response_model=PageOut, summary="List documents of any collection")
def list_documents(
    database: DbName,
    collection: CollName,
    q: str | None = Query(None, max_length=100, description="Case-insensitive search across the text fields"),
    filter: list[str] = Query(
        default=[], description="Repeat as filter=field:value. Example: filter=category:Essential", max_length=MAX_FILTERS
    ),
    sort: str | None = Query(None, max_length=64, description="Field to sort by (default _id)"),
    order: Literal["asc", "desc"] = Query("asc"),
    fields: str | None = Query(None, max_length=500, description="Comma separated fields to return"),
    p: Pagination = Depends(),
    settings: Settings = Depends(get_settings),
    db: Database = Depends(get_db),
    osm: Database = Depends(get_osm_db),
):
    _check_enabled(settings)
    target = _resolve_db(database, settings, db, osm)
    coll = _get_collection(target, collection, settings)

    clauses: list[dict] = []
    for item in filter:
        if ":" not in item:
            raise HTTPException(422, f"Filter '{item}' must look like field:value.")
        field, raw = item.split(":", 1)
        clauses.append({_check_field(field.strip()): {"$in": _coerce(raw.strip())}})

    if q := clean_text(q):
        text_fields = [k for k, types in _infer_schema(coll).items() if "string" in types and k != "_id"]
        text_fields = text_fields[:MAX_SEARCH_FIELDS]
        if not text_fields:
            raise HTTPException(422, "This collection has no text fields to search.")
        clauses.append({"$or": [{f: rx_contains(q)} for f in text_fields]})

    flt = {"$and": clauses} if clauses else {}

    projection = None
    if fields:
        names = [_check_field(f.strip()) for f in fields.split(",") if f.strip()][:MAX_PROJECTION_FIELDS]
        if names:
            projection = {n: 1 for n in names}

    sort_field = _check_field(sort) if sort else "_id"
    total = coll.count_documents(flt)
    cur = coll.find(flt, projection).sort(sort_field, 1 if order == "asc" else -1)
    items = [_out(d) for d in cur.skip(p.skip).limit(p.page_size)]
    return make_page(items, total, p, database=target.name, collection=collection)


@router.get("/{database}/{collection}/{doc_id}", summary="One document by _id")
def get_document(
    database: DbName,
    collection: CollName,
    doc_id: str = Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-.]+$"),
    settings: Settings = Depends(get_settings),
    db: Database = Depends(get_db),
    osm: Database = Depends(get_osm_db),
):
    _check_enabled(settings)
    target = _resolve_db(database, settings, db, osm)
    coll = _get_collection(target, collection, settings)
    doc = coll.find_one({"_id": {"$in": _parse_doc_id(doc_id)}})
    if doc is None:
        raise HTTPException(404, f"No document with _id '{doc_id}' in '{collection}'.")
    return _out(doc)
