"""Uniform JSON error responses. Internal details (and the connection string) are never leaked."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pymongo.errors import (
    ConnectionFailure,
    DuplicateKeyError,
    ExecutionTimeout,
    NetworkTimeout,
    OperationFailure,
    PyMongoError,
    ServerSelectionTimeoutError,
    WriteError,
)
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import get_settings

log = logging.getLogger("healthscope.errors")

_CODES = {
    400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found", 405: "method_not_allowed",
    409: "conflict", 413: "payload_too_large", 422: "validation_error", 429: "rate_limited",
    500: "internal_error", 503: "service_unavailable", 504: "timeout",
}


def error_response(request: Request, status: int, message: str, code: str | None = None,
                   details=None, headers: dict | None = None) -> JSONResponse:
    body: dict = {
        "error": {
            "code": code or _CODES.get(status, "error"),
            "message": message,
            "request_id": getattr(request.state, "request_id", None),
        }
    }
    if details is not None:
        body["error"]["details"] = details
    return JSONResponse(body, status_code=status, headers=headers)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def http_exc(request: Request, exc: StarletteHTTPException):
        return error_response(request, exc.status_code, str(exc.detail), headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def validation_exc(request: Request, exc: RequestValidationError):
        details = [
            {"field": ".".join(str(x) for x in e.get("loc", []) if x != "body"), "message": e.get("msg")}
            for e in exc.errors()
        ]
        return error_response(request, 422, "Request validation failed.", details=details)

    @app.exception_handler(DuplicateKeyError)
    async def duplicate_exc(request: Request, exc: DuplicateKeyError):
        return error_response(request, 409, "A record with the same unique key already exists.")

    @app.exception_handler(WriteError)
    async def write_exc(request: Request, exc: WriteError):
        if exc.code == 121:  # MongoDB "Document failed validation" ($jsonSchema validator)
            details = exc.details if get_settings().debug else None
            return error_response(request, 422, "The database validation rules rejected this document.",
                                  code="schema_validation_failed", details=details)
        log.error("Mongo write error code=%s request_id=%s", exc.code, getattr(request.state, "request_id", None))
        return error_response(request, 500, "Database write failed.")

    @app.exception_handler(PyMongoError)
    async def mongo_exc(request: Request, exc: PyMongoError):
        rid = getattr(request.state, "request_id", None)
        # Cannot reach / select a server -> 503 (checked first: ServerSelectionTimeoutError also reports timeout=True)
        if isinstance(exc, ServerSelectionTimeoutError):
            log.error("Database unavailable (%s) request_id=%s", type(exc).__name__, rid)
            return error_response(request, 503, "The database is currently unavailable. Please retry shortly.")
        # A running operation exceeded the time budget -> 504
        if isinstance(exc, (NetworkTimeout, ExecutionTimeout)) or getattr(exc, "timeout", False) \
                or (isinstance(exc, OperationFailure) and exc.code == 50):
            log.warning("Database operation timed out request_id=%s", rid)
            return error_response(request, 504, "The database query took too long. Try narrowing your search.")
        if isinstance(exc, ConnectionFailure):
            log.error("Database connection lost (%s) request_id=%s", type(exc).__name__, rid)
            return error_response(request, 503, "The database is currently unavailable. Please retry shortly.")
        log.error("Unhandled database error (%s) request_id=%s", type(exc).__name__, rid)
        return error_response(request, 500, "A database error occurred.")
