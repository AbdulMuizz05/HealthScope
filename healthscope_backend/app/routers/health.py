from datetime import datetime, timezone

import pymongo
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pymongo.database import Database
from pymongo.errors import PyMongoError

from .. import __version__
from ..database import get_db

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


@router.get("/health/db", summary="Readiness probe (pings MongoDB)")
def readiness(db: Database = Depends(get_db)):
    try:
        with pymongo.timeout(3):
            db.client.admin.command("ping")
    except PyMongoError:
        return JSONResponse({"status": "unavailable", "database": "unreachable"}, status_code=503)
    return {"status": "ok", "database": "connected", "database_name": db.name}
