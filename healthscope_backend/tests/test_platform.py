"""Cross-cutting behaviour: error format, headers, rate limiting, body limits, DB failures."""

import mongomock
from fastapi.testclient import TestClient
from pymongo.errors import ServerSelectionTimeoutError, WriteError

from app.config import Settings, get_settings
from app.database import get_db, get_osm_db
from app.main import create_app
from conftest import API_KEY, HEADERS, NEW, seed  # noqa: F401


def make_client(**overrides):
    mongo = mongomock.MongoClient(tz_aware=True)
    db, osm = mongo["medicine_real"], mongo["healthscope"]
    seed(db, osm)
    base = dict(mongodb_uri="mongodb://unused", api_key=API_KEY, rate_limit_per_minute=0, write_rate_limit_per_minute=0)
    settings = Settings(**{**base, **overrides})
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_osm_db] = lambda: osm
    return TestClient(app, raise_server_exceptions=False), db, app


def test_security_headers_and_request_id(client):
    r = client.get("/health", headers={"X-Request-ID": "my-trace-id-12345"})
    assert r.headers["X-Request-ID"] == "my-trace-id-12345"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Cache-Control"] == "no-store"
    assert "default-src 'none'" in r.headers["Content-Security-Policy"]
    # unsafe ids are replaced, not echoed
    r = client.get("/health", headers={"X-Request-ID": "bad id\twith spaces"})
    assert r.headers["X-Request-ID"] != "bad id\twith spaces"


def test_docs_page_not_blocked_by_csp(client):
    r = client.get("/docs")
    assert r.status_code == 200 and "Content-Security-Policy" not in r.headers


def test_docs_can_be_disabled():
    c, _, _ = make_client(enable_docs=False)
    assert c.get("/docs").status_code == 404
    assert c.get("/openapi.json").status_code == 404


def test_error_format_for_404_405_422(client):
    r = client.get("/nope")
    assert r.status_code == 404
    err = r.json()["error"]
    assert err["code"] == "not_found" and err["request_id"] == r.headers["X-Request-ID"]
    assert client.delete("/medicines").status_code == 405
    r = client.get("/medicines", params={"page": 0})
    assert r.status_code == 422 and r.json()["error"]["details"][0]["field"] == "query.page"


def test_cors_allows_configured_origin_only(client):
    ok = client.options("/medicines", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    bad = client.options("/medicines", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in bad.headers


def test_rate_limit_reads_and_writes_are_separate():
    c, _, _ = make_client(rate_limit_per_minute=3, write_rate_limit_per_minute=1)
    codes = [c.get("/stats").status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    r = c.get("/stats")
    assert r.headers["Retry-After"].isdigit() and r.json()["error"]["code"] == "rate_limited"
    assert c.get("/health").status_code == 200  # health checks are exempt
    # reads being exhausted must not block writes, which have their own budget
    assert c.post("/claims", json=NEW, headers=HEADERS).status_code == 201
    assert c.post("/claims", json={**NEW, "claim_id": "claim_two"}, headers=HEADERS).status_code == 429


def test_rate_limit_headers_present():
    c, _, _ = make_client(rate_limit_per_minute=10)
    r = c.get("/stats")
    assert r.headers["X-RateLimit-Limit"] == "10" and r.headers["X-RateLimit-Remaining"] == "9"


def test_oversized_body_rejected():
    c, _, _ = make_client(max_body_bytes=100)
    r = c.post("/claims", content=b"x" * 500, headers={**HEADERS, "Content-Type": "application/json"})
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"


def test_database_down_returns_503_without_leaking_details():
    c, db, app = make_client()

    class Broken:
        def __getattr__(self, name):
            raise ServerSelectionTimeoutError("mongodb+srv://user:SECRETPASS@cluster0.example.net timed out")

    app.dependency_overrides[get_db] = lambda: Broken()
    r = c.get("/medicines/053882")
    assert r.status_code == 503
    assert "SECRETPASS" not in r.text and "mongodb" not in r.text.lower().replace("the database", "")


def test_mongo_validator_rejection_maps_to_422_and_hides_details():
    c, db, _ = make_client()

    def reject(*args, **kwargs):
        raise WriteError("Document failed validation", 121, {"errInfo": {"details": "secret schema internals"}})

    db.facility_service_claims.insert_one = reject
    r = c.post("/claims", json=NEW, headers=HEADERS)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "schema_validation_failed"
    assert "secret schema internals" not in r.text  # only exposed when DEBUG=true


def test_unexpected_exception_returns_generic_500():
    c, _, app = make_client()

    class Boom:
        def __getattr__(self, name):
            raise RuntimeError("secret internal detail")

    app.dependency_overrides[get_db] = lambda: Boom()
    r = c.get("/stats")
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "internal_error"
    assert "secret internal detail" not in r.text
    assert r.headers.get("X-Request-ID")
