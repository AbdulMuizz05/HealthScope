"""Request context (id, logging, security headers, body limit) and in-memory rate limiting."""

import logging
import re
import time
import uuid
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from .config import Settings
from .errors import error_response

log = logging.getLogger("healthscope.access")

_SAFE_ID = re.compile(r"^[A-Za-z0-9_\-]{8,64}$")
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_DOC_PATHS = {"/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"}


def client_ip(request: Request, trust_proxy: bool) -> str:
    if trust_proxy:
        fwd = request.headers.get("x-forwarded-for")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Outermost layer: request id, body size limit, access log, security headers, last-resort 500 handler."""

    def __init__(self, app, settings: Settings):
        super().__init__(app)
        self.settings = settings

    async def dispatch(self, request: Request, call_next):
        incoming = request.headers.get("x-request-id", "")
        request.state.request_id = incoming if _SAFE_ID.match(incoming) else uuid.uuid4().hex
        start = time.perf_counter()

        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > self.settings.max_body_bytes:
            response = error_response(request, 413, "Request body is too large.")
        else:
            try:
                response = await call_next(request)
            except Exception:  # noqa: BLE001 - last-resort handler, never leak internals
                log.exception("Unhandled error request_id=%s path=%s", request.state.request_id, request.url.path)
                response = error_response(request, 500, "An unexpected error occurred.")

        elapsed_ms = (time.perf_counter() - start) * 1000
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path not in _DOC_PATHS:
            response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        if request.method not in _SAFE_METHODS or request.url.path.startswith("/health"):
            response.headers["Cache-Control"] = "no-store"
        if self.settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        log.info(
            "%s %s -> %s %.1fms ip=%s rid=%s",
            request.method, request.url.path, response.status_code, elapsed_ms,
            client_ip(request, self.settings.trust_proxy_headers), request.state.request_id,
        )
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Sliding-window limiter per client IP (separate budgets for reads and writes).

    State lives in process memory - for multiple workers/instances use a gateway or Redis instead.
    """

    def __init__(self, app, settings: Settings):
        super().__init__(app)
        self.settings = settings
        self.hits: dict[str, deque] = defaultdict(deque)
        self._counter = 0

    def _prune(self, now: float) -> None:
        stale = [k for k, q in self.hits.items() if not q or now - q[-1] > 60]
        for k in stale:
            del self.hits[k]

    async def dispatch(self, request: Request, call_next):
        s = self.settings
        if request.method == "OPTIONS" or request.url.path.startswith("/health"):
            return await call_next(request)

        is_write = request.method not in _SAFE_METHODS
        limit = s.write_rate_limit_per_minute if is_write else s.rate_limit_per_minute
        if limit <= 0:
            return await call_next(request)

        now = time.monotonic()
        self._counter += 1
        if self._counter % 500 == 0:
            self._prune(now)

        key = f"{client_ip(request, s.trust_proxy_headers)}:{'w' if is_write else 'r'}"
        q = self.hits[key]
        while q and now - q[0] > 60:
            q.popleft()

        if len(q) >= limit:
            retry = max(1, int(60 - (now - q[0])) + 1)
            return error_response(
                request, 429, "Too many requests. Please slow down.",
                headers={"Retry-After": str(retry), "X-RateLimit-Limit": str(limit), "X-RateLimit-Remaining": "0"},
            )

        q.append(now)
        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(max(0, limit - len(q)))
        return response
