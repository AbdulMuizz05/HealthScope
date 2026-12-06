"""The generic explorer must serve collections it has never heard of."""

from datetime import datetime, timezone


def _add_new_collection(client):
    db = client.app.dependency_overrides  # noqa: F841 - fixtures own the db; reach it via the override
    from app.database import get_db
    mongo_db = client.app.dependency_overrides[get_db]()
    mongo_db.pharmacies.insert_many([
        {"name": "Alpha Pharmacy", "city": "Lahore", "rating": 4, "open": True, "api_key": "SHOULD-NOT-LEAK",
         "added": datetime(2026, 12, 1, tzinfo=timezone.utc)},
        {"name": "Beta Chemist", "city": "Karachi", "rating": 5, "open": False},
        {"name": "Gamma Store", "city": "Lahore", "rating": 3, "open": True},
    ])
    return mongo_db


def test_new_collection_is_discovered_automatically(client):
    _add_new_collection(client)
    names = {c["collection"] for c in client.get("/data/collections").json()["collections"]}
    assert "pharmacies" in names and "products" in names and "facilities" in names


def test_list_new_collection_with_pagination(client):
    _add_new_collection(client)
    r = client.get("/data/primary/pharmacies?page_size=2")
    body = r.json()
    assert r.status_code == 200 and body["total"] == 3 and len(body["items"]) == 2 and body["has_next"] is True
    assert all("id" in i for i in body["items"])


def test_search_filter_sort_projection(client):
    _add_new_collection(client)
    assert client.get("/data/primary/pharmacies?q=beta").json()["total"] == 1
    assert client.get("/data/primary/pharmacies?filter=city:Lahore").json()["total"] == 2
    assert client.get("/data/primary/pharmacies?filter=rating:5").json()["total"] == 1       # string -> number
    assert client.get("/data/primary/pharmacies?filter=open:true").json()["total"] == 2      # string -> boolean
    rows = client.get("/data/primary/pharmacies?sort=rating&order=desc&fields=name,rating").json()["items"]
    assert [r["rating"] for r in rows] == [5, 4, 3] and set(rows[0]) <= {"id", "name", "rating"}


def test_leading_zero_values_still_match(client):
    r = client.get("/data/primary/products?filter=registration_no:053882")
    assert r.json()["total"] == 1


def test_secret_fields_never_returned(client):
    _add_new_collection(client)
    assert "SHOULD-NOT-LEAK" not in client.get("/data/primary/pharmacies").text
    assert "api_key" not in client.get("/data/primary/pharmacies/schema").json()["fields"]
    assert client.get("/data/primary/pharmacies?filter=api_key:x").status_code == 422


def test_single_document_and_schema(client):
    mongo_db = _add_new_collection(client)
    doc = mongo_db.pharmacies.find_one({"name": "Beta Chemist"})
    r = client.get(f"/data/primary/pharmacies/{doc['_id']}")
    assert r.status_code == 200 and r.json()["name"] == "Beta Chemist"
    assert client.get("/data/primary/pharmacies/000000000000000000000000").status_code == 404
    sch = client.get("/data/primary/pharmacies/schema").json()
    assert sch["fields"]["rating"] == ["number"] and sch["documents"] == 3


def test_osm_database_and_real_names(client):
    assert client.get("/data/osm/facilities").json()["total"] == 2
    assert client.get("/data/healthscope/facilities").json()["total"] == 2
    assert client.get("/data/medicine_real/companies").json()["total"] == 2


def test_unknown_things_are_404(client):
    assert client.get("/data/primary/does_not_exist").status_code == 404
    assert client.get("/data/nope/products").status_code == 404


def test_operator_injection_and_bad_input_rejected(client):
    assert client.get("/data/primary/products?filter=$where:1").status_code == 422
    assert client.get("/data/primary/products?filter=nocolon").status_code == 422
    assert client.get("/data/primary/products?sort=$natural").status_code == 422
    assert client.get("/data/primary/products?q=.*").json()["total"] == 0  # regex is escaped, not executed


def test_system_and_hidden_collections(client):
    from app.config import get_settings
    mongo_db = _add_new_collection(client)
    mongo_db["system.profile"].insert_one({"x": 1})
    assert client.get("/data/primary/system.profile").status_code == 404
    s = client.app.dependency_overrides[get_settings]()
    s.explorer_hidden_collections = "pharmacies"
    assert client.get("/data/primary/pharmacies").status_code == 404
    s.explorer_hidden_collections = ""
    s.explorer_enabled = False
    assert client.get("/data/collections").status_code == 404


def test_read_only(client):
    assert client.post("/data/primary/products", json={}).status_code in (404, 405)
    assert client.delete("/data/primary/products/1").status_code in (404, 405)
