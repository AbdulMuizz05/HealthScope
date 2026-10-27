# HealthScope API

FastAPI backend for **HealthScope – Medicine Prices & Healthcare Services (Pakistan)**, built on the
MongoDB Atlas databases `medicine_real` (10 collections) and `healthscope` (301 OpenStreetMap facilities).

* Python 3.10+ · FastAPI · PyMongo · Pydantic v2
* 45 endpoints, interactive docs at `/docs`
* 53 automated tests

## 1. Run it

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

cp .env.example .env                 # Windows: copy .env.example .env
# edit .env: paste MONGODB_URI, set API_KEY (see below)

uvicorn app.main:app --reload --port 8000
```

Open <http://127.0.0.1:8000/docs>.

**Atlas checklist:** Network Access must allow your IP address, and the database user needs read access to
`medicine_real` and `healthscope` (plus write access to `facility_service_claims` for the CRUD demo).

Generate an API key: `python -c "import secrets; print(secrets.token_urlsafe(32))"`

### First things to do against your real database

```bash
python scripts/verify_db.py          # live counts, validators, indexes  -> report Figures 4 and 8
python scripts/ensure_indexes.py     # dry run; add --apply to create the extra indexes
python scripts/smoke_test.py         # hits every read endpoint of the running server
```

`smoke_test.py` matters: the automated tests use an in-memory MongoDB (mongomock), which cannot execute `$text`
search or `$geoWithin`. The smoke test is what proves those two work against Atlas.

## 2. Endpoints

All list endpoints return `{items, total, page, page_size, pages, has_next}` and accept `page` / `page_size` (max 100).

| Area | Endpoint | Purpose |
|---|---|---|
| Medicines | `GET /medicines?q=&mode=&category=&company_id=&min_price=&max_price=&sort=` | Search by name/composition; each result includes `company`, all `packs`, `price_range` |
| | `GET /medicines/{registration_no}` | One medicine with company and packs |
| | `GET /medicines/{reg}/packs` · `/history` · `/alternatives` | Packs, price history, same-composition alternatives |
| Packs | `GET /packs?min_price=&max_price=&sort=` · `/packs/{reg}` · `/packs/{reg}/history` | Pack-level MRP |
| Companies | `GET /companies` · `/companies/{id}` · `/companies/{id}/products` | Licence info + products |
| Price changes | `GET /price-changes?direction=&synthetic=` · `/price-changes/summary` | Difference and % change (Pipeline F) |
| Crawls | `GET /crawl-runs` · `/crawl-runs/{snapshot_id}` | Provenance of each collection run |
| Lab tests | `GET /lab-tests` (alias `/prices/labs`) · `/lab-tests/compare?test=` · `/lab-tests/providers` · `/lab-tests/{price_id}` | Compare a test across providers (Pipeline C) |
| Facilities | `GET /facilities` · `/facilities/types` · `/facilities/{id}` · `/facilities/{id}/services` | The 12 curated facilities |
| OSM | `GET /osm-facilities` · `/osm-facilities/nearby?lat=&lng=&radius_km=` · `/osm-facilities/{id}` | The 301 OpenStreetMap facilities |
| Services | `GET /services` · `/services/categories` · `/services/{name or alias}` | Service catalog + facilities claiming it |
| Claims | `GET /claims` · `GET /claims/{id}` | Facility–service junction (M:N) |
| | `POST /claims` · `PUT/PATCH /claims/{id}` · `DELETE /claims/{id}` | CRUD – **needs `X-API-Key`** |
| Analytics | `GET /stats` · `/analytics/company-products` · `/categories` · `/price-bands` · `/price-extremes` · `/lab-prices` · `/data-quality` | Aggregations (Pipelines A, C) and the data-quality report |
| Health | `GET /health` · `/health/db` | Liveness / readiness |

**Search modes** (`/medicines?mode=`): `text` uses the MongoDB text index (whole words, ranked); `prefix` and
`contains` are case-insensitive substring searches; `auto` (default) tries `text` first and falls back to `contains`,
so partial words like `parace` still work. The response says which mode ran in `search.mode_used`.

## 3. Security and robustness

* **Write protection** – every write needs the `X-API-Key` header (constant-time comparison). With no `API_KEY` configured, writes are disabled entirely.
* **No injection** – user text is never passed to MongoDB as an operator or an unescaped regex; all inputs are typed and length-limited by Pydantic/FastAPI; path parameters are pattern-checked.
* **Rate limiting** per IP, with separate budgets for reads and writes (`429` + `Retry-After`). It is in-process memory: if you run several workers or servers, put a gateway/Redis limiter in front.
* **Request body limit** (413), **CORS allow-list**, optional **trusted hosts**, security headers (`nosniff`, `X-Frame-Options`, CSP, HSTS in production), GZip.
* **Timeouts** – every database operation is capped by `QUERY_TIMEOUT_MS` (client-wide `timeoutMS`); page size is capped at 100.
* **Uniform errors** `{"error": {"code", "message", "request_id"}}`. Database/internal details and the connection string are never returned; `DEBUG=true` additionally exposes MongoDB validator details.
  `503` = database unreachable, `504` = query too slow, `409` = duplicate key, `422` = validation (including MongoDB `$jsonSchema` rejections).
* **Request IDs** (`X-Request-ID`) on every response and in every log line. The connection string is only read from the environment.

## 4. Data-integrity rules from the project report (enforced in code)

* Every record exposes `source_url`, `verification_status` and `is_synthetic`. Responses containing synthetic records carry a `notice`; list endpoints accept `synthetic=include|exclude|only`.
* The 5 synthetic `price_changes` are never presented as real: `/price-changes/summary` splits real vs synthetic, and `/medicines/{reg}/history` says when only one snapshot exists.
* Claims created through the API default to `is_synthetic=true`; synthetic records can never be `verified`; **only synthetic claims can be deleted**, always by an exact `claim_id`.
* Non-synthetic claims must reference an existing facility and service. Claims reference them **by name** (the schema has no ids), so the API canonicalises service names/aliases and rejects duplicates of (facility, service, claim_type).
* `healthscope.facilities` (301 OSM rows) and `medicine_real.facilities` (12 curated rows) are served by separate endpoints and never mixed; OSM responses carry the required ODbL attribution.
* `/stats` returns **live** counts – use these in the report, not the dump numbers.

## 5. Report material

| Report figure | Where to get it |
|---|---|
| Fig 4 – collections and samples | `scripts/verify_db.py`, `GET /medicines/053882` |
| Fig 5 – valid CRUD | `/docs` → `POST /claims`, `GET`, `PUT`, `DELETE` with your API key |
| Fig 6 – `$jsonSchema` error | run in `mongosh` (below): the API rejects bad input earlier, so the *database* error must come from the shell |
| Fig 7 – aggregation output | `/analytics/company-products`, `/lab-tests/providers`, `/price-changes` |
| Fig 8 – indexes | `scripts/verify_db.py` |
| Fig 9 – `explain("executionStats")` | `mongosh` (below) |
| Fig 10 – FastAPI ↔ MongoDB | `GET /health/db` returns `{"status":"ok","database":"connected"}` |

```js
// Fig 6 - the database itself rejecting an invalid value_status
db.facility_service_claims.updateOne({ is_synthetic: true }, { $set: { value_status: "bogus" } })

// Fig 9 - index vs. collection scan on packs
db.packs.find({ current_mrp_pkr: { $gte: 100, $lte: 500 } }).explain("executionStats")
db.packs.find({ current_mrp_pkr: { $gte: 100, $lte: 500 } }).hint({ $natural: 1 }).explain("executionStats")
```

## 6. Tests

```bash
pytest
```

The suite seeds an in-memory MongoDB with the examples from the PDF and covers search/price filters, history,
price-change maths, all CRUD paths and safety rules, auth, validation, error handling, rate limiting, CORS, headers,
body limits and database-outage behaviour. Not covered by it (needs real MongoDB): `$text` ranking and
`$geoWithin` – use `scripts/smoke_test.py`.

## 7. Layout

```
app/
  main.py            app factory, middleware order, router registration
  config.py          settings from environment / .env
  database.py        MongoClient lifecycle + dependencies (medicine_real, healthscope)
  deps.py            API-key auth, typed path parameters
  middleware.py      request id / logging / security headers / body limit / rate limit
  errors.py          uniform JSON errors, MongoDB error mapping
  schemas.py         response envelope, claim payload models
  queries.py         joins and history shared by routers
  utils.py           serialization, pagination, safe regex helpers
  routers/           one module per area
scripts/             verify_db.py, ensure_indexes.py, smoke_test.py
tests/               pytest suite
```

## 8. Deploying

`Dockerfile` included. Set `APP_ENV=production`, `ENABLE_DOCS=false` (optional), a strong `API_KEY`, `CORS_ORIGINS` to
your React site, `TRUSTED_HOSTS`, and `TRUST_PROXY_HEADERS=true` only behind a proxy you control. Serve over HTTPS.
Before any public deployment, confirm DRAP's terms of use (the project only recorded `robots.txt`).
