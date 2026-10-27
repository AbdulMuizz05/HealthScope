"""Hit every read endpoint of a RUNNING server and report status + timing.

Run it against your real Atlas data after starting the API:

    uvicorn app.main:app --port 8000
    python scripts/smoke_test.py                       # http://127.0.0.1:8000
    python scripts/smoke_test.py http://127.0.0.1:8000

It discovers a real registration number / company / facility from the data itself, so no edits are needed.
Exit code is non-zero when any check fails.
"""

import sys
import time

import httpx

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8000"
failures = 0


def check(client: httpx.Client, path: str, params: dict | None = None, expect: int = 200):
    global failures
    start = time.perf_counter()
    try:
        r = client.get(path, params=params)
        ms = (time.perf_counter() - start) * 1000
        ok = r.status_code == expect
        note = ""
        if ok and r.headers.get("content-type", "").startswith("application/json"):
            body = r.json()
            if isinstance(body, dict) and "total" in body:
                note = f"total={body['total']}"
        print(f"{'OK  ' if ok else 'FAIL'} {r.status_code} {ms:7.0f}ms  {path} {params or ''} {note}")
        if not ok:
            failures += 1
            print("     ", r.text[:300])
        return r.json() if ok else None
    except httpx.HTTPError as exc:
        failures += 1
        print(f"FAIL ---  {path}: {exc}")
        return None


def main() -> int:
    with httpx.Client(base_url=BASE, timeout=30) as c:
        check(c, "/health")
        check(c, "/health/db")
        stats = check(c, "/stats")
        if stats:
            print("     live counts:", stats["counts"])

        meds = check(c, "/medicines", {"page_size": 3})
        check(c, "/medicines", {"q": "paracetamol"})                    # $text search (needs the text index)
        check(c, "/medicines", {"q": "parace", "mode": "prefix"})
        check(c, "/medicines", {"q": "para"})                           # auto: text miss -> substring fallback
        check(c, "/medicines", {"min_price": 100, "max_price": 500, "page_size": 5})
        check(c, "/medicines", {"q": "paracetamol", "min_price": 1, "sort": "price_asc"})
        check(c, "/packs", {"min_price": 100, "max_price": 500})
        if meds and meds["items"]:
            reg = meds["items"][0]["registration_no"]
            check(c, f"/medicines/{reg}")
            check(c, f"/medicines/{reg}/packs")
            check(c, f"/medicines/{reg}/history")
            check(c, f"/medicines/{reg}/alternatives")
            cid = meds["items"][0].get("company_id")
            if cid:
                check(c, f"/companies/{cid}")
                check(c, f"/companies/{cid}/products")
        check(c, "/medicines/__does_not_exist__", expect=404)
        check(c, "/companies", {"page_size": 3})

        runs = check(c, "/crawl-runs")
        if runs and runs["items"]:
            check(c, f"/crawl-runs/{runs['items'][0]['snapshot_id']}")
        check(c, "/price-changes")
        check(c, "/price-changes/summary")

        check(c, "/lab-tests", {"page_size": 3})
        check(c, "/lab-tests/providers")
        check(c, "/lab-tests/compare", {"test": "CBC"})

        fac = check(c, "/facilities")
        if fac and fac["items"]:
            fid = fac["items"][0]["facility_id"]
            check(c, f"/facilities/{fid}")
            check(c, f"/facilities/{fid}/services")
        check(c, "/facilities/types")
        osm = check(c, "/osm-facilities", {"page_size": 3})
        check(c, "/osm-facilities/nearby", {"lat": 33.6844, "lng": 73.0479, "radius_km": 10})
        if osm and osm["items"]:
            check(c, f"/osm-facilities/{osm['items'][0]['id']}")

        svc = check(c, "/services")
        if svc and svc["items"]:
            check(c, f"/services/{svc['items'][0]['name']}")
        check(c, "/services/categories")
        check(c, "/claims")

        check(c, "/analytics/company-products")
        check(c, "/analytics/categories")
        check(c, "/analytics/price-bands")
        check(c, "/analytics/price-extremes")
        check(c, "/analytics/lab-prices")
        check(c, "/analytics/data-quality")

    print(f"\n{'ALL CHECKS PASSED' if not failures else str(failures) + ' CHECK(S) FAILED'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
