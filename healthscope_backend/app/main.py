"""HealthScope API entry point.  Run with:  uvicorn app.main:app --reload"""

import logging
from contextlib import asynccontextmanager

import pymongo
from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pymongo.errors import PyMongoError

from . import __version__
from .config import Settings, get_settings
from .database import close_client, get_client, init_client
from .errors import register_error_handlers
from .middleware import RateLimitMiddleware, RequestContextMiddleware
from .routers import analytics, claims, companies, centres, crawl_runs, diagnostics, explorer, facilities, health, lab_manual, labs, medicines, packs, price_changes, services

log = logging.getLogger("healthscope")

DESCRIPTION = """
Backend for **HealthScope - Medicine Prices & Healthcare Services (Pakistan)**.

* **Domain A - medicine pricing:** companies, products, packs, price observations, price changes, crawl runs
* **Domain B - healthcare services:** facilities, services, facility-service claims, lab test prices
* Every record exposes `source_url`, `verification_status` and `is_synthetic` so provenance is never hidden.
* Responses containing synthetic test data carry a `notice`; they are **not** real DRAP price changes.
* Write endpoints (`/claims` POST/PUT/PATCH/DELETE) need the `X-API-Key` header.
"""

TAGS = [
    {"name": "Medicines", "description": "Search medicines, packs, price ranges, alternatives"},
    {"name": "Packs & Prices", "description": "Pack-level MRP and price history"},
    {"name": "Companies", "description": "Pharmaceutical companies and licences"},
    {"name": "Price changes", "description": "Detected differences between snapshots"},
    {"name": "Crawl runs", "description": "Provenance of each data collection"},
    {"name": "Lab test prices", "description": "Lab test prices and provider comparison"},
    {"name": "Facilities", "description": "Curated facilities and OpenStreetMap facilities"},
    {"name": "Services", "description": "Service / test catalog"},
    {"name": "Facility-service claims", "description": "M:N junction collection with CRUD"},
    {"name": "Stats & analytics", "description": "Aggregation pipelines and data-quality report"},
    {"name": "Data explorer", "description": "Auto-serves ANY collection in the databases (read-only) - new entities need no code"},
    {"name": "Healthcare centres", "description": "Blood, dialysis, physiotherapy, rehabilitation and specialty centres"},
    {"name": "Packages & offerings", "description": "Diagnostic packages with their tests; services offered by facilities"},
    {"name": "Lab manual (Labs 1-14)", "description": "Transactions, concurrency, indexes, explain, views, sharding report, security posture"},
    {"name": "Health", "description": "Liveness / readiness"},
]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=settings.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_client(settings)  # raises a clear error when MONGODB_URI is missing

        def _ping() -> None:
            with pymongo.timeout(3):  # never hold startup for the full query timeout
                get_client().admin.command("ping")

        try:
            await run_in_threadpool(_ping)
            log.info("Connected to MongoDB (database=%s)", settings.db_name)
        except PyMongoError as exc:
            log.error("MongoDB ping failed at startup (%s). Check MONGODB_URI and Atlas Network Access.", type(exc).__name__)
        if not settings.api_key:
            log.warning("API_KEY is not set - write endpoints are disabled.")
        elif len(settings.api_key) < 16:
            log.warning("API_KEY is shorter than 16 characters - use a longer random value.")
        yield
        close_client()

    app = FastAPI(
        title="HealthScope API",
        version=__version__,
        description=DESCRIPTION,
        openapi_tags=TAGS,
        lifespan=lifespan,
        docs_url="/docs" if settings.enable_docs else None,
        redoc_url="/redoc" if settings.enable_docs else None,
        openapi_url="/openapi.json" if settings.enable_docs else None,
    )

    # Middleware: the LAST one added is the outermost.
    app.add_middleware(RateLimitMiddleware, settings=settings)
    if settings.trusted_host_list:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.trusted_host_list)
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-API-Key", "X-Request-ID"],
        expose_headers=["X-Request-ID", "X-RateLimit-Limit", "X-RateLimit-Remaining", "Retry-After"],
        max_age=600,
    )
    app.add_middleware(RequestContextMiddleware, settings=settings)

    register_error_handlers(app)

    for module in (health, medicines, packs, companies, price_changes, crawl_runs, labs,
                   facilities, services, claims, analytics, explorer, centres, diagnostics, lab_manual):
        app.include_router(module.router)
    return app


app = create_app()
