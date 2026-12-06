from datetime import datetime, timezone

import pymongo
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pymongo.database import Database
from pymongo.errors import PyMongoError

from .. import __version__
from ..database import get_db, get_osm_db

router = APIRouter(tags=["Health"])


@router.get("/", include_in_schema=False)
def root():
    return {
        "name": "HealthScope API",
        "version": __version__,
        "docs": "/docs",
        "health": "/health",
        "endpoints": [
            "/medicines", "/packs", "/companies", "/price-changes", "/crawl-runs", "/lab-tests",
            "/facilities", "/osm-facilities", "/services", "/claims", "/stats", "/analytics/*",
        ],
    }


@router.get("/health", summary="Liveness probe")
def liveness():
    return {"status": "ok", "version": __version__, "time": datetime.now(timezone.utc).isoformat()}


@router.get("/health/db", summary="Readiness probe (pings MongoDB, reports each database)")
def readiness(db: Database = Depends(get_db), osm: Database = Depends(get_osm_db)):
    status: dict[str, str] = {}
    try:
        with pymongo.timeout(3):
            db.client.admin.command("ping")
        status["server"] = "connected"
    except PyMongoError:
        return JSONResponse({"status": "unavailable", "database": "unreachable", "databases": {}}, status_code=503)
    for key, target in (("primary", db), ("osm", osm)):
        try:
            with pymongo.timeout(3):
                target.list_collection_names()
            status[key] = "ok"
        except PyMongoError:
            status[key] = "unreachable"
    ok = all(v in ("ok", "connected") for v in status.values())
    body = {"status": "ok" if ok else "degraded", "database": "connected", "database_name": db.name,
            "databases": {"primary": {"name": db.name, "status": status["primary"]},
                          "osm": {"name": osm.name, "status": status["osm"]}}}
    return JSONResponse(body, status_code=200 if ok else 503)
