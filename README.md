<div align="center">

<img src="assets/header.svg" alt="HealthScope - Know the price before you pay" width="100%"/>

<img src="assets/typing.svg" alt="Search 21,466 medicine prices. Compare lab test rates. Find healthcare facilities." width="640"/>

<br/>

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB_Atlas-47A248?style=for-the-badge&logo=mongodb&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-v2-E92063?style=for-the-badge&logo=pydantic&logoColor=white)
![Tests](https://img.shields.io/badge/tests-53_passing-34d399?style=for-the-badge)
![Endpoints](https://img.shields.io/badge/endpoints-45-2dd4bf?style=for-the-badge)

**Search medicine prices, compare laboratory test rates and find healthcare facilities across Pakistan.
Every record shows its source and verification status.**

[Features](#-features) &nbsp;|&nbsp; [Screenshots](#-screenshots) &nbsp;|&nbsp; [Architecture](#-architecture) &nbsp;|&nbsp; [Database](#-database-design) &nbsp;|&nbsp; [API](#-api-reference) &nbsp;|&nbsp; [Quick start](#-quick-start) &nbsp;|&nbsp; [Team](#-team)

</div>

---

## 📊 At a glance

<div align="center">

| 💊 **21,466** | 🏭 **10** | 📍 **301** | 🔌 **45** | ✅ **53** |
|:---:|:---:|:---:|:---:|:---:|
| prices crawled from **1,085** DRAP pages | MongoDB collections in `medicine_real` | OpenStreetMap facilities in `healthscope` | REST API endpoints | automated tests |

</div>

> Figures come from the project data dump. Call `GET /stats` for the live counts from your own database.

---

## ✨ Features

<table>
<tr>
<td width="33%" valign="top">

### 💊 Medicine prices
Search by name or composition with four modes (`auto`, `text`, `prefix`, `contains`), filter by category, company and price range, and see every pack size with its MRP.

</td>
<td width="33%" valign="top">

### 🔁 Cheaper alternatives
Find medicines with the same composition, sorted cheapest first. Compare packs side by side.

</td>
<td width="33%" valign="top">

### 🧪 Lab test comparison
Compare one test (for example CBC) across providers, and see which lab charges the least.

</td>
</tr>
<tr>
<td valign="top">

### 🏭 Companies
Browse pharmaceutical companies, their licence details and the products they make.

</td>
<td valign="top">

### 📍 Facilities & map
12 curated facilities with the services they claim, plus 301 mapped facilities with a radius search around any coordinates.

</td>
<td valign="top">

### 📈 Price changes
See detected price differences with absolute and percentage change, with real and synthetic changes kept apart.

</td>
</tr>
</table>

### 🛡️ Built to be trustworthy

- **Provenance on every record:** `source_url`, `source_type`, `collected_at`, `verification_status`.
- **Synthetic data is never disguised.** Test data carries `is_synthetic: true`, responses include a notice, and synthetic records can never be marked verified.
- **Honest history.** With a single crawl snapshot, the API says so instead of inventing a trend.
- **Safe writes.** Only claims can be changed, only with an API key, and only synthetic claims can be deleted.

---

## 🖼️ Screenshots

<div align="center">

<img src="assets/home.png" alt="HealthScope home page" width="90%"/>

<sub>Home: one search box, suggested questions, and the data source shown up front.</sub>

<br/><br/>

<img src="assets/topics.png" alt="Browse by topic" width="90%"/>

<sub>Browse by topic: medicine prices, companies, lab tests, facilities and map, price changes, data and sources.</sub>

</div>

<details>
<summary><b>📷 More screens (click to expand)</b></summary>
<br/>

<!-- Add your other screenshots to assets/ and uncomment the lines you need.

<img src="assets/search-results.png" alt="Search results with filters" width="90%"/>
<img src="assets/medicine-detail.png" alt="Medicine detail with packs and history" width="90%"/>
<img src="assets/lab-compare.png" alt="Lab test comparison" width="90%"/>
<img src="assets/facilities-map.png" alt="Facilities map" width="90%"/>
-->

_Add search results, medicine detail, lab comparison and facilities map screenshots here._

</details>

---

## 🏗️ Architecture

<div align="center">
<img src="assets/architecture.svg" alt="Frontend to FastAPI to MongoDB Atlas" width="90%"/>
</div>

```mermaid
flowchart LR
    U([User]) --> F[Frontend]
    F -->|HTTPS JSON| M{{Middleware<br/>request id · CORS · rate limit · body limit}}
    M --> R[Routers<br/>medicines · labs · facilities · claims · analytics]
    R -->|PyMongo| A[(MongoDB Atlas)]
    A --- D1[medicine_real<br/>10 collections]
    A --- D2[healthscope<br/>301 OSM facilities]
    style A fill:#0d2a20,stroke:#34d399,color:#e6f6ef
    style M fill:#0d2a20,stroke:#34d399,color:#e6f6ef
```

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | Web app (see `frontend/`) | Search, compare and map screens |
| API | FastAPI, Pydantic v2, Uvicorn | Routing, validation, security, error handling |
| Driver | PyMongo | Pooled connections, queries, aggregation |
| Database | MongoDB Atlas | Storage, `$jsonSchema` validation, indexes |

---

## 🗄️ Database design

Two databases hold two domains.

```mermaid
erDiagram
    COMPANIES ||--o{ PRODUCTS : manufactures
    PRODUCTS ||--|{ PACKS : "comes in"
    PACKS ||--o{ PRICE_OBSERVATIONS : "priced by"
    PACKS ||--o{ PRICE_CHANGES : "changes as"
    CRAWL_RUNS ||--o{ PRICE_OBSERVATIONS : produces
    FACILITIES ||--o{ FACILITY_SERVICE_CLAIMS : offers
    SERVICES ||--o{ FACILITY_SERVICE_CLAIMS : "claimed in"
    FACILITIES ||--o{ LAB_TEST_PRICES : lists
```

> Simplified overview. The full ERD and EERD are in [`docs/`](docs/).

<details>
<summary><b>📚 Collections</b></summary>
<br/>

| Database | Collection | Holds |
|---|---|---|
| `medicine_real` | `companies` | Manufacturers and licence data |
| | `products` | Medicines: name, composition, category |
| | `packs` | Pack sizes and current MRP |
| | `price_observations` | A price seen in a crawl snapshot |
| | `price_changes` | Detected differences between snapshots |
| | `crawl_runs` | Provenance of each collection run |
| | `facilities` | 12 curated facilities |
| | `services` | Service and test catalogue |
| | `facility_service_claims` | Junction: which facility claims which service (many-to-many) |
| | `lab_test_prices` | Lab test prices per provider |
| `healthscope` | `facilities` | 301 OpenStreetMap facilities (geo data) |
| | `services` | 20 services |

</details>

<details>
<summary><b>🧩 Diagrams (ERD, EERD, NoSQL)</b></summary>
<br/>

**Entity Relationship Diagram**

<img src="docs/erd.png" alt="ERD" width="100%"/>

**Enhanced ERD (specialisation and categories)**

<img src="docs/eerd.png" alt="EERD" width="100%"/>

**NoSQL mapping (embedding vs referencing)**

<img src="docs/nosql.png" alt="NoSQL schema" width="100%"/>

</details>

<details>
<summary><b>🔒 Integrity and indexes</b></summary>
<br/>

- `$jsonSchema` validators on every collection except `services`.
- Unique indexes on identifiers, a compound index on packs, a text index on product name and composition.
- Extra indexes added by `scripts/ensure_indexes.py`: product composition, snapshot ids, claim facility and service, lab provider and test, and a `2dsphere` index on OSM locations.
- Aggregation pipelines for products per company, lab price summaries and price-change percentages.

</details>

---

## 🔌 API reference

Interactive docs are served at **`/docs`** (Swagger UI) and `/redoc`. All list endpoints return `{ items, total, page, page_size, pages, has_next }` and accept `page` and `page_size` (max 100).

<details open>
<summary><b>💊 Medicines, packs, companies</b></summary>
<br/>

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/medicines?q=&mode=&category=&company_id=&min_price=&max_price=&sort=` | Search and filter |
| GET | `/medicines/{registration_no}` | One medicine with company and packs |
| GET | `/medicines/{reg}/packs` · `/history` · `/alternatives` | Packs, price history, same-composition alternatives |
| GET | `/packs` · `/packs/{reg}` · `/packs/{reg}/history` | Pack-level prices |
| GET | `/companies` · `/companies/{id}` · `/companies/{id}/products` | Companies and their products |

</details>

<details>
<summary><b>🧪 Lab tests, facilities, services</b></summary>
<br/>

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/lab-tests` · `/lab-tests/compare?test=` · `/lab-tests/providers` | Lab prices and comparison |
| GET | `/facilities` · `/facilities/{id}` · `/facilities/{id}/services` | Curated facilities |
| GET | `/osm-facilities` · `/osm-facilities/nearby?lat=&lng=&radius_km=` | OpenStreetMap facilities, radius search |
| GET | `/services` · `/services/categories` · `/services/{name}` | Service catalogue |

</details>

<details>
<summary><b>✍️ Claims (the only write endpoints)</b></summary>
<br/>

| Method | Endpoint | Notes |
|---|---|---|
| GET | `/claims` · `/claims/{id}` | Public |
| POST | `/claims` | Needs `X-API-Key`; defaults to `is_synthetic: true` |
| PUT / PATCH | `/claims/{id}` | Needs `X-API-Key` |
| DELETE | `/claims/{id}` | Needs `X-API-Key`; synthetic claims only |

```bash
curl -X POST http://127.0.0.1:8000/claims \
  -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d '{"facility_name": "Example Hospital", "service_name": "CBC", "claim_type": "offers"}'
```

</details>

<details>
<summary><b>📈 Analytics, price changes, health</b></summary>
<br/>

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/stats` | Live document counts and latest crawl |
| GET | `/analytics/company-products` · `/categories` · `/price-bands` · `/price-extremes` · `/data-quality` | Aggregations and data-quality report |
| GET | `/price-changes` · `/price-changes/summary` | Changes, real vs synthetic |
| GET | `/crawl-runs` · `/crawl-runs/{snapshot_id}` | Collection provenance |
| GET | `/health` · `/health/db` | Liveness and database readiness |

</details>

<details>
<summary><b>⚠️ Error format</b></summary>
<br/>

```json
{ "error": { "code": "validation_error", "message": "…", "request_id": "…" } }
```

`409` duplicate · `422` validation (including MongoDB `$jsonSchema`) · `429` rate limit · `503` database unreachable · `504` query too slow.

</details>

---

## 🚀 Quick start

> Repository layout assumed: `backend/` (this API) and `frontend/`. Adjust paths if yours differ.

### 1. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

cp .env.example .env                 # Windows: copy .env.example .env
# edit .env: set MONGODB_URI and API_KEY

uvicorn app.main:app --reload --port 8000
```

Open <http://127.0.0.1:8000/docs>.

Generate an API key:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

### 2. Check your database

```bash
python scripts/verify_db.py          # live counts, validators, indexes
python scripts/ensure_indexes.py     # dry run; add --apply to create
python scripts/smoke_test.py         # hits every read endpoint
```

### 3. Frontend

```bash
cd frontend
# install and start commands for your frontend, for example:
npm install
npm run dev
```

<details>
<summary><b>⚙️ Environment variables</b></summary>
<br/>

| Variable | Default | Purpose |
|---|---|---|
| `MONGODB_URI` | required | Atlas connection string |
| `DB_NAME` / `OSM_DB_NAME` | `medicine_real` / `healthscope` | Database names |
| `API_KEY` | empty | Required for writes; empty disables them |
| `CORS_ORIGINS` | localhost 5173, 3000 | Allowed browser origins |
| `RATE_LIMIT_PER_MINUTE` | 120 | Reads per IP per minute |
| `WRITE_RATE_LIMIT_PER_MINUTE` | 20 | Writes per IP per minute |
| `QUERY_TIMEOUT_MS` | 10000 | Cap on every database operation |
| `ENABLE_DOCS` | true | Show `/docs` |
| `APP_ENV` | development | `production` enables HSTS |

See `.env.example` for the full list.

</details>

<details>
<summary><b>🐳 Docker</b></summary>
<br/>

```bash
docker build -t healthscope-api backend
docker run -p 8000:8000 --env-file backend/.env healthscope-api
```

</details>

> 🔐 **Never commit `.env`.** If a connection string or key was ever pasted into chat, an issue or a commit, rotate it in Atlas.

---

## 🧪 Testing

```bash
pytest
```

53 tests cover search and price filters, history, price-change maths, claim rules, authentication, validation, error handling, rate limiting, CORS, headers, body limits and database-outage behaviour.

The tests use an in-memory MongoDB (mongomock), which cannot run `$text` search or `$geoWithin`. Use `scripts/smoke_test.py` to check those two against Atlas.

---

## 🛡️ Security

| Protection | How |
|---|---|
| Write protection | `X-API-Key`, constant-time comparison; no key configured means writes are off |
| Injection safety | User text is escaped and never passed as an operator; inputs are typed and length-limited |
| Rate limiting | Per IP, separate read and write budgets, `429` with `Retry-After` |
| Request hygiene | Body size limit, CORS allow-list, optional trusted hosts, security headers |
| Timeouts | Every database call capped; page size capped at 100 |
| Traceability | `X-Request-ID` on every response and log line |

The rate limiter keeps state in memory. If you run several workers or servers, put a gateway or Redis-based limiter in front.

---

## 📚 Data sources

| Data | Source |
|---|---|
| Medicine prices and companies | Drug Regulatory Authority of Pakistan (DRAP), crawled |
| Lab test prices | Provider websites |
| Facility locations | © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright) |
| Test and facility claims | Collected claims plus clearly labelled synthetic records |

---

## ⚠️ Limitations and roadmap

- [x] Search, compare, map and claims CRUD
- [x] Provenance and synthetic-data safeguards
- [ ] More than one crawl snapshot, so real price trends can be shown
- [ ] Replace name-based references in claims and lab prices with ids
- [ ] Normalise lab provider names
- [ ] Confirm DRAP terms of use before any public deployment
- [ ] Redis-backed rate limiting for multi-worker deployments

---

## 👥 Team

| Name | Role |
|---|---|
| _Add name_ | _Database design_ |
| _Add name_ | _Backend_ |
| _Add name_ | _Frontend_ |

**Course:** Database Systems &nbsp;·&nbsp; **Instructor:** _add name_ &nbsp;·&nbsp; **Institution:** _add name_

---

<div align="center">

<sub>Built with FastAPI and MongoDB. Prices are informational; always confirm with the pharmacy or lab.</sub>

<br/>

⭐ If this project helped you, star the repo.

</div>
