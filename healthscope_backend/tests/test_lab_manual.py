"""Labs 5, 7, 8, 10, 11, 12, 13 through the API.

mongomock cannot run sessions, explain, `hello`, listCollections or connectionStatus, so those few calls are
replaced by small fakes here. What the fakes cannot prove (a real commit/rollback, real explain numbers,
real topology) is checked against Atlas with `python scripts/smoke_test.py --lab`.
"""

from datetime import datetime, timedelta, timezone

import pytest

from app import lab_ops
from app.database import get_db
from app.routers import lab_manual
from tests.conftest import HEADERS


# ---------------------------------------------------------------- test doubles
class _Coll:
    def __init__(self, coll):
        self._c = coll

    def find_one(self, *a, **k):
        k.pop("session", None)
        return self._c.find_one(*a, **k)

    def update_one(self, *a, **k):
        k.pop("session", None)
        return self._c.update_one(*a, **k)


class _Session:
    def __init__(self, db):
        self._db = db

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def with_transaction(self, body):
        """Snapshot, run, and restore on any exception: the contract of a real transaction."""
        coll = self._db._raw[lab_ops.ACCOUNTS]
        snapshot = [dict(d) for d in coll.find({})]
        try:
            return body(None)
        except Exception:
            coll.delete_many({})
            if snapshot:
                coll.insert_many(snapshot)
            raise


class _Client:
    def __init__(self, db):
        self._db = db

    def start_session(self):
        return _Session(self._db)


class SessionDB:
    """Wraps a mongomock database so lab_ops.transfer_funds can run with a fake transaction."""

    def __init__(self, raw):
        self._raw = raw
        self.client = _Client(self)

    def __getitem__(self, name):
        return _Coll(self._raw[name])


@pytest.fixture()
def db(client):
    return client.app.dependency_overrides[get_db]()


@pytest.fixture()
def fake_txn(monkeypatch):
    real = lab_ops.transfer_funds
    monkeypatch.setattr(lab_ops, "transfer_funds", lambda raw, *a, **k: real(SessionDB(raw), *a, **k))


# ---------------------------------------------------------------- coverage
def test_coverage_lists_all_fourteen_labs(client):
    labs = client.get("/lab-manual/coverage").json()["labs"]
    assert [l["lab"] for l in labs] == list(range(1, 15)) and all(l["implemented"] for l in labs)


# ---------------------------------------------------------------- Labs 5 and 11: CRUD + optimistic locking
def test_practice_crud_and_auth(client, db):
    assert client.post("/lab-manual/practice/items", json={"item_name": "gauze", "quantity": 5}).status_code == 401
    r = client.post("/lab-manual/practice/items", json={"item_name": "gauze", "quantity": 5}, headers=HEADERS)
    assert r.status_code == 201 and r.json()["version"] == 1
    assert client.post("/lab-manual/practice/items", json={"item_name": "gauze", "quantity": 1}, headers=HEADERS).status_code == 409
    assert client.get("/lab-manual/practice/items/gauze").json()["quantity"] == 5
    assert client.get("/lab-manual/practice/items").json()["total"] == 1
    assert client.delete("/lab-manual/practice/items/gauze", headers=HEADERS).status_code == 200
    assert client.get("/lab-manual/practice/items/gauze").status_code == 404


def test_practice_validation(client):
    bad = [{"item_name": "x", "quantity": -1}, {"item_name": "x", "quantity": "many"}, {"item_name": "$where", "quantity": 1},
           {"item_name": "x", "quantity": 1, "version": 99}, {"quantity": 1}]
    for body in bad:
        assert client.post("/lab-manual/practice/items", json=body, headers=HEADERS).status_code == 422, body


def test_optimistic_concurrency_conflict(client, db):
    db.lab_crud_practice.insert_one({"item_name": "syringe", "quantity": 10, "version": 1})
    # two clients both read version 1; the first write wins, the second is refused instead of overwriting
    first = client.patch("/lab-manual/practice/items/syringe", json={"quantity": 9, "expected_version": 1}, headers=HEADERS)
    assert first.status_code == 200 and first.json()["version"] == 2 and first.json()["quantity"] == 9
    second = client.patch("/lab-manual/practice/items/syringe", json={"quantity": 8, "expected_version": 1}, headers=HEADERS)
    assert second.status_code == 409 and "stored version is 2" in second.json()["error"]["message"]
    assert db.lab_crud_practice.find_one({"item_name": "syringe"})["quantity"] == 9
    assert client.patch("/lab-manual/practice/items/nope", json={"quantity": 1}, headers=HEADERS).status_code == 404
    assert client.patch("/lab-manual/practice/items/syringe", json={"quantity": 7}, headers=HEADERS).json()["version"] == 3


# ---------------------------------------------------------------- Lab 11: TTL locks
def test_lock_acquire_conflict_release(client):
    url = "/lab-manual/locks/stock-sheet"
    assert client.post(f"{url}/acquire", json={"owner": "alice"}).status_code == 401
    assert client.post(f"{url}/acquire", json={"owner": "alice"}, headers=HEADERS).status_code == 201
    busy = client.post(f"{url}/acquire", json={"owner": "bob"}, headers=HEADERS)
    assert busy.status_code == 409 and "alice" in busy.json()["error"]["message"]
    assert [l["resource"] for l in client.get("/lab-manual/locks").json()["locks"]] == ["stock-sheet"]
    assert client.delete(url, params={"owner": "bob"}, headers=HEADERS).status_code == 409
    assert client.delete(url, params={"owner": "alice"}, headers=HEADERS).status_code == 200
    assert client.post(f"{url}/acquire", json={"owner": "bob"}, headers=HEADERS).status_code == 201


def test_expired_lock_can_be_taken(client, db):
    db.lab_transaction_practice_locks.insert_one(
        {"_id": "old", "owner": "alice", "ts": datetime.now(timezone.utc) - timedelta(seconds=45)})
    assert client.get("/lab-manual/locks").json()["locks"] == []        # expired locks are not reported
    r = client.post("/lab-manual/locks/old/acquire", json={"owner": "bob"}, headers=HEADERS)
    assert r.status_code == 201 and r.json()["owner"] == "bob"


# ---------------------------------------------------------------- Lab 10: transactions
def _accounts(db, a=1000.0, b=50.0):
    db.lab_transaction_practice.insert_many([{"account_name": "alice", "balance": a}, {"account_name": "bob", "balance": b}])


def test_transfer_commits(client, db, fake_txn):
    _accounts(db)
    r = client.post("/lab-manual/transactions/transfer", json={"source": "alice", "target": "bob", "amount": 250}, headers=HEADERS)
    assert r.status_code == 200 and r.json()["committed"] is True
    bal = {a["account_name"]: a["balance"] for a in client.get("/lab-manual/transactions/accounts").json()["accounts"]}
    assert bal == {"alice": 750.0, "bob": 300.0}


def test_transfer_rolls_back_on_failure(client, db, fake_txn):
    _accounts(db)
    r = client.post("/lab-manual/transactions/transfer",
                    json={"source": "alice", "target": "bob", "amount": 250, "simulate_failure": True}, headers=HEADERS)
    body = r.json()
    assert r.status_code == 200 and body["committed"] is False and body["rolled_back"] is True and body["balances_unchanged"] is True
    assert db.lab_transaction_practice.find_one({"account_name": "alice"})["balance"] == 1000.0   # the debit was undone


def test_transfer_rules(client, db, fake_txn):
    _accounts(db, a=100.0)
    post = lambda **b: client.post("/lab-manual/transactions/transfer", json=b, headers=HEADERS)  # noqa: E731
    assert post(source="alice", target="bob", amount=500).status_code == 409           # insufficient funds
    assert post(source="alice", target="alice", amount=5).status_code == 422
    assert post(source="alice", target="ghost", amount=5).status_code == 404
    assert post(source="alice", target="bob", amount=-5).status_code == 422
    assert post(source="alice", target="bob", amount=0).status_code == 422
    assert client.post("/lab-manual/transactions/transfer", json={"source": "alice", "target": "bob", "amount": 5}).status_code == 401
    assert db.lab_transaction_practice.find_one({"account_name": "alice"})["balance"] == 100.0


def test_create_account(client):
    assert client.post("/lab-manual/transactions/accounts", json={"account_name": "carol", "balance": 10}, headers=HEADERS).status_code == 201
    assert client.post("/lab-manual/transactions/accounts", json={"account_name": "carol", "balance": 10}, headers=HEADERS).status_code == 409
    assert client.post("/lab-manual/transactions/accounts", json={"account_name": "dave", "balance": -1}, headers=HEADERS).status_code == 422


# ---------------------------------------------------------------- Lab 7: indexes
def test_indexes_endpoint(client, db):
    db.packs.create_index([("current_mrp_pkr", 1)])
    body = client.get("/lab-manual/indexes/primary/packs").json()
    names = {i["name"] for i in body["indexes"]}
    assert "_id_" in names and any(i["unique"] for i in body["indexes"])      # conftest created the unique pack index
    assert client.get("/lab-manual/indexes/osm/facilities").json()["database"] == "healthscope"
    assert client.get("/lab-manual/indexes/primary/nope").status_code == 404
    assert client.get("/lab-manual/indexes/other/packs").status_code == 422
    assert client.get("/lab-manual/indexes/primary/system.users").status_code == 404


# ---------------------------------------------------------------- Lab 8: explain
IXSCAN = {"queryPlanner": {"winningPlan": {"stage": "FETCH", "inputStage": {"stage": "IXSCAN", "indexName": "registration_no_1"}}},
          "executionStats": {"nReturned": 1, "totalKeysExamined": 1, "totalDocsExamined": 1, "executionTimeMillis": 0}}
COLLSCAN = {"queryPlanner": {"winningPlan": {"stage": "COLLSCAN"}},
            "executionStats": {"nReturned": 1, "totalKeysExamined": 0, "totalDocsExamined": 17192, "executionTimeMillis": 12}}


def test_summarise_explain():
    a = lab_ops.summarise_explain(IXSCAN)
    assert a["uses_index"] and not a["collection_scan"] and a["index_names"] == ["registration_no_1"] and a["selectivity"] == 1.0
    b = lab_ops.summarise_explain(COLLSCAN)
    assert b["collection_scan"] and not b["uses_index"] and b["docs_examined"] == 17192 and b["selectivity"] < 0.001
    assert lab_ops.summarise_explain({})["stages"] == []


def test_explain_endpoint_builds_the_right_query(client, monkeypatch):
    seen = {}

    def fake(db, collection, flt, hint=None):
        seen.update(collection=collection, flt=flt, hint=hint)
        return COLLSCAN if hint else IXSCAN

    monkeypatch.setattr(lab_ops, "explain_find", fake)
    r = client.get("/lab-manual/explain", params={"preset": "product_by_registration", "value": "053882"}).json()
    assert seen == {"collection": "products", "flt": {"registration_no": "053882"}, "hint": None} and r["summary"]["uses_index"]
    r = client.get("/lab-manual/explain", params={"preset": "packs_price_range", "min_price": 100, "max_price": 500, "force_scan": True}).json()
    assert seen["flt"] == {"current_mrp_pkr": {"$gte": 100.0, "$lte": 500.0}} and seen["hint"] == {"$natural": 1}
    assert r["forced_collection_scan"] and r["summary"]["collection_scan"]
    assert client.get("/lab-manual/explain", params={"preset": "products_text_search", "force_scan": True}).status_code == 422
    assert client.get("/lab-manual/explain", params={"preset": "packs_price_range", "min_price": 9, "max_price": 1}).status_code == 422
    assert client.get("/lab-manual/explain", params={"preset": "anything_else"}).status_code == 422     # no free-form queries
    assert len(client.get("/lab-manual/explain/presets").json()["presets"]) == 5


# ---------------------------------------------------------------- Lab 12: cluster
def test_cluster_report(client, monkeypatch):
    monkeypatch.setattr(lab_manual, "get_client", lambda: object())
    monkeypatch.setattr(lab_ops, "cluster_info", lambda c: {"replica_set": True, "sharded_cluster": False, "shards": None})
    body = client.get("/lab-manual/cluster").json()
    assert body["topology"]["replica_set"] is True and len(body["shard_key_recommendations"]) >= 4
    assert "hosts" not in str(body["topology"])
    monkeypatch.setattr(lab_ops, "cluster_info", lambda c: (_ for _ in ()).throw(RuntimeError("boom")))
    assert "error" in client.get("/lab-manual/cluster").json()["topology"]       # informational: never a 500


# ---------------------------------------------------------------- Lab 13: views and security
def test_views_status_and_reading(client, db, monkeypatch):
    rows = [{"facility_id": f"f{i}", "name": f"Place {i}", "city": "Lahore" if i % 2 else "Karachi", "facility_type": "clinic",
             "address": "x", "verification_status": "unverified"} for i in range(4)]
    db.facilities_lab_view.insert_many([dict(r) for r in rows])
    db.facilities_materialized_lab.insert_many([dict(r) for r in rows[:3]])
    monkeypatch.setattr(lab_ops, "collection_types", lambda d: {
        "facilities_lab_view": {"type": "view", "view_on": "facilities", "pipeline_stages": ["$project"]},
        "facilities_materialized_lab": {"type": "collection", "view_on": None, "pipeline_stages": []}})
    body = client.get("/lab-manual/views").json()
    by = {v["role"]: v for v in body["views"]}
    assert by["view"]["type"] == "view" and by["view"]["documents"] == 4 and by["materialized"]["documents"] == 3
    assert body["counts_match"] is False
    assert client.get("/lab-manual/views/facilities", params={"source": "view"}).json()["total"] == 4
    assert client.get("/lab-manual/views/facilities", params={"city": "lahore"}).json()["total"] == 1   # materialized: f1 only (f3 is not in it)
    assert client.get("/lab-manual/views/facilities", params={"source": "other"}).status_code == 422


def test_security_report_needs_key_and_hides_secrets(client, monkeypatch):
    assert client.get("/lab-manual/security").status_code == 401
    monkeypatch.setattr(lab_ops, "connection_roles", lambda c: [{"role": "readWrite", "db": "medicine_real"}])
    monkeypatch.setattr(lab_manual, "get_client", lambda: object())
    r = client.get("/lab-manual/security", headers=HEADERS)
    assert r.status_code == 200
    body = r.json()
    assert body["api"]["write_endpoints_require_api_key"] is True and body["database_user_roles"][0]["role"] == "readWrite"
    assert "test-key" not in r.text and "mongodb://" not in r.text
