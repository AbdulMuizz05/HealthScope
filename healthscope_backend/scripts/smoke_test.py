"""Hit every read endpoint of a RUNNING server and report status + timing.

Run it against your real Atlas data after starting the API:

    uvicorn app.main:app --port 8000
    python scripts/smoke_test.py                       # http://127.0.0.1:8000
    python scripts/smoke_test.py http://127.0.0.1:8000
    SMOKE_API_KEY=<your API_KEY> python scripts/smoke_test.py --lab    # also real explain / transaction / lock checks

It discovers a real registration number / company / facility from the data itself, so no edits are needed.
Exit code is non-zero when any check fails.
"""

import os
import sys
import time

import httpx

ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
LAB = "--lab" in sys.argv          # also run the Atlas-only lab checks (needs SMOKE_API_KEY for the write steps)
BASE = ARGS[0].rstrip("/") if ARGS else "http://127.0.0.1:8000"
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


def lab_checks(c: httpx.Client) -> None:
    """Things mongomock cannot prove: real explain plans, a real commit and a real rollback."""
    global failures
    print("\n--- lab checks (real Atlas) ---")
    for preset in ("product_by_registration", "packs_price_range", "alternatives_by_composition"):
        a = check(c, "/lab-manual/explain", {"preset": preset})
        b = check(c, "/lab-manual/explain", {"preset": preset, "force_scan": "true"})
        if a and b:
            print(f"     {preset}: index plan examines {a['summary']['docs_examined']} docs, "
                  f"forced scan examines {b['summary']['docs_examined']}")
    check(c, "/lab-manual/explain", {"preset": "products_text_search", "value": "paracetamol"})

    key = os.environ.get("SMOKE_API_KEY")
    if not key:
        print("SKIP write checks: set SMOKE_API_KEY to your API_KEY to test transactions, locks and optimistic locking")
        return
    h = {"X-API-Key": key}
    tag = str(int(time.time()))
    a_name, b_name = f"smoke_a_{tag}", f"smoke_b_{tag}"
    for name, bal in ((a_name, 1000), (b_name, 50)):
        r = c.post("/lab-manual/transactions/accounts", json={"account_name": name, "balance": bal}, headers=h)
        print(("OK  " if r.status_code == 201 else "FAIL"), r.status_code, "create account", name)
        failures += r.status_code != 201
    ok = c.post("/lab-manual/transactions/transfer", json={"source": a_name, "target": b_name, "amount": 100}, headers=h).json()
    good = ok.get("committed") is True and ok["after"][a_name]["balance"] == 900 and ok["after"][b_name]["balance"] == 150
    print(("OK  " if good else "FAIL"), "transaction commit", ok.get("after"))
    failures += not good
    rb = c.post("/lab-manual/transactions/transfer",
                json={"source": a_name, "target": b_name, "amount": 100, "simulate_failure": True}, headers=h).json()
    good = rb.get("rolled_back") is True and rb.get("balances_unchanged") is True
    print(("OK  " if good else "FAIL"), "transaction rollback", rb.get("after"))
    failures += not good

    item = f"smoke_item_{tag}"
    c.post("/lab-manual/practice/items", json={"item_name": item, "quantity": 10}, headers=h)
    first = c.patch(f"/lab-manual/practice/items/{item}", json={"quantity": 9, "expected_version": 1}, headers=h)
    second = c.patch(f"/lab-manual/practice/items/{item}", json={"quantity": 8, "expected_version": 1}, headers=h)
    good = first.status_code == 200 and second.status_code == 409
    print(("OK  " if good else "FAIL"), f"optimistic locking: first={first.status_code} second={second.status_code} (expect 200 then 409)")
    failures += not good
    c.delete(f"/lab-manual/practice/items/{item}", headers=h)

    res = f"smoke_lock_{tag}"
    l1 = c.post(f"/lab-manual/locks/{res}/acquire", json={"owner": "a"}, headers=h)
    l2 = c.post(f"/lab-manual/locks/{res}/acquire", json={"owner": "b"}, headers=h)
    good = l1.status_code == 201 and l2.status_code == 409
    print(("OK  " if good else "FAIL"), f"lock: first={l1.status_code} second={l2.status_code} (expect 201 then 409)")
    failures += not good
    c.delete(f"/lab-manual/locks/{res}", params={"owner": "a"}, headers=h)
    r = c.get("/lab-manual/security", headers=h)
    print(("OK  " if r.status_code == 200 else "FAIL"), r.status_code, "security report", r.json().get("database_user_roles") if r.status_code == 200 else "")
    failures += r.status_code != 200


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
        check(c, "/analytics/centres-by-city")
        check(c, "/analytics/package-prices")

        # entities added after the first database version
        check(c, "/centres/summary")
        for path in ("/blood-centres", "/specialty-centres", "/dialysis-centres", "/physiotherapy-centres",
                     "/rehabilitation-centres", "/blood-centres-demo"):
            check(c, path, {"page_size": 3})
        pk = check(c, "/diagnostic-packages")
        if pk and pk["items"]:
            check(c, f"/diagnostic-packages/{pk['items'][0]['package_id']}")
        off = check(c, "/offerings", {"page_size": 3})
        if off and off["items"]:
            check(c, f"/facilities/{off['items'][0]['facility_id']}/offerings")

        # data explorer and lab-manual read endpoints
        check(c, "/data/collections")
        check(c, "/data/primary/products", {"q": "paracetamol", "page_size": 3})
        check(c, "/lab-manual/coverage")
        check(c, "/lab-manual/indexes/primary/packs")
        check(c, "/lab-manual/views")
        check(c, "/lab-manual/views/facilities", {"page_size": 3})
        check(c, "/lab-manual/cluster")
        check(c, "/lab-manual/practice/items")
        check(c, "/lab-manual/transactions/accounts")
        check(c, "/lab-manual/locks")

        if LAB:
            lab_checks(c)

    print(f"\n{'ALL CHECKS PASSED' if not failures else str(failures) + ' CHECK(S) FAILED'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
