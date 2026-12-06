"""Lab 14: NoSQL injection. Clients can send values, never MongoDB operators or patterns."""

import pytest

from app.database import get_db
from tests.conftest import HEADERS, NEW

OPERATOR_PAYLOADS = ["$ne", "$gt", "$where", "$regex"]


def test_bracket_operators_in_query_strings_are_inert(client):
    """?q[$ne]=x style attacks arrive as odd parameter names; they must not change the query."""
    base = client.get("/medicines").json()["total"]
    for attack in ("q[$ne]", "category[$ne]", "company_id[$regex]", "min_price[$gt]"):
        r = client.get("/medicines", params={attack: "x"})
        assert r.status_code in (200, 422)
        if r.status_code == 200:
            assert r.json()["total"] == base            # ignored, not interpreted as an operator


def test_regex_metacharacters_are_escaped(client):
    for q in (".*", "^", "(", "[a-z]+", "a|b", "\\"):
        r = client.get("/medicines", params={"q": q, "mode": "contains"})
        assert r.status_code == 200 and r.json()["total"] == 0, q
    assert client.get("/facilities", params={"q": ".*"}).json()["total"] == 0
    assert client.get("/services", params={"q": ".*"}).json()["total"] == 0


def test_json_body_operators_rejected_on_every_write(client):
    for field in ("facility_name", "service_name", "text_value"):
        body = {**NEW, "claim_id": "claim_inj", field: {"$ne": None}}
        assert client.post("/claims", json=body, headers=HEADERS).status_code == 422, field
    assert client.post("/claims", json={**NEW, "claim_id": {"$gt": ""}}, headers=HEADERS).status_code == 422
    assert client.post("/claims", json={**NEW, "$where": "1"}, headers=HEADERS).status_code == 422
    assert client.post("/lab-manual/practice/items", json={"item_name": {"$ne": 1}, "quantity": 1}, headers=HEADERS).status_code == 422
    assert client.post("/lab-manual/transactions/transfer", json={"source": {"$ne": ""}, "target": "b", "amount": 1}, headers=HEADERS).status_code == 422


def test_delete_cannot_be_widened(client):
    """A delete takes exactly one id; wildcard or operator-looking ids are refused or match nothing."""
    before = client.get("/claims").json()["total"]
    for bad in ("%7B%22%24ne%22%3Anull%7D", "*", "..%2F"):
        assert client.delete(f"/claims/{bad}", headers=HEADERS).status_code in (404, 405, 422)
    assert client.get("/claims").json()["total"] == before


def test_path_parameters_are_pattern_checked(client):
    for path in ("/medicines/%24ne", "/medicines/{'$gt':''}", "/companies/%24where", "/facilities/a%20b"):
        assert client.get(path).status_code in (404, 422), path
    assert client.get("/medicines/053882").status_code == 200


def test_explorer_refuses_operators_and_secret_fields(client):
    for flt in ("$where:1", "$ne:1", "a.$b:1", "api_key:x", "password:x", "a" * 80 + ":1"):
        assert client.get("/data/primary/products", params={"filter": flt}).status_code == 422, flt
    for sort in ("$natural", "a;b", "password"):
        assert client.get("/data/primary/products", params={"sort": sort}).status_code == 422, sort
    assert client.get("/data/primary/products", params={"fields": "$project,name"}).status_code == 422


def test_unknown_collections_cannot_be_reached_by_name_tricks(client):
    for name in ("system.users", "..", "products%00", "$cmd", "products;drop"):
        assert client.get(f"/data/primary/{name}").status_code in (404, 422), name
    assert client.get("/data/admin/products").status_code == 404


def test_login_style_bypass_has_no_target(client):
    """The API has no login or credential lookup that an operator payload could turn into 'always true'."""
    paths = {r.path for r in client.app.routes if hasattr(r, "path")}
    assert not any("login" in p or "signin" in p or "credential" in p for p in paths)


def test_only_synthetic_claims_deletable_even_with_key(client, monkeypatch):
    db = client.app.dependency_overrides[get_db]()
    assert client.delete("/claims/claim_real_1", headers=HEADERS).status_code in (403, 409, 422)
    assert db.facility_service_claims.find_one({"claim_id": "claim_real_1"}) is not None
