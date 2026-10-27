"""MongoDB connection management (PyMongo, synchronous driver run in FastAPI's threadpool)."""

import logging

from fastapi import Depends
from pymongo import MongoClient
from pymongo.database import Database

from .config import Settings, get_settings

log = logging.getLogger("healthscope.db")

_client: MongoClient | None = None


def init_client(settings: Settings) -> MongoClient:
    """Create the shared MongoClient. The URI is read from the environment only and is never logged."""
    global _client
    if not settings.mongodb_uri:
        raise RuntimeError(
            "MONGODB_URI is not set. Copy .env.example to .env and paste your MongoDB Atlas connection string."
        )
    _client = MongoClient(
        settings.mongodb_uri,
        appname="healthscope-api",
        tz_aware=True,
        serverSelectionTimeoutMS=5_000,
        connectTimeoutMS=5_000,
        timeoutMS=settings.query_timeout_ms,  # client-wide cap on every operation
        maxPoolSize=50,
        retryWrites=True,
    )
    return _client


def close_client() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None


def get_client() -> MongoClient:
    if _client is None:
        raise RuntimeError("MongoDB client is not initialised.")
    return _client


def get_db(settings: Settings = Depends(get_settings)) -> Database:
    """Primary database: medicine_real."""
    return get_client()[settings.db_name]


def get_osm_db(settings: Settings = Depends(get_settings)) -> Database:
    """Supporting database: healthscope (301 OpenStreetMap facilities)."""
    return get_client()[settings.osm_db_name]
