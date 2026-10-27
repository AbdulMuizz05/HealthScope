"""Claims CRUD, authentication and the safety rules around synthetic data."""

from conftest import HEADERS, NEW


def test_list_and_get_claims(client):
    body = client.get("/claims").json()
    assert body["total"] == 2 and "notice" in body  # one synthetic record in the page
    assert client.get("/claims", params={"synthetic": "exclude"}).json()["total"] == 1
    assert client.get("/claims", params={"has_price": "true"}).json()["total"] == 1
    assert client.get("/claims", params={"service_name": "cbc", "facility_name": "chughtai"}).json()["total"] == 1
    assert client.get("/claims/claim_real_1").json()["price_pkr"] == 700.0
    assert client.get("/claims/nope").status_code == 404
    assert client.get("/claims", params={"value_status": "bogus"}).status_code == 422


def test_writes_require_api_key(client):
    assert client.post("/claims", json=NEW).status_code == 401
    assert client.post("/claims", json=NEW, headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.put("/claims/claim_syn_1", json={"text_value": "x"}).status_code == 401
    assert client.delete("/claims/claim_syn_1").status_code == 401
    assert client.get("/claims/claim_syn_1").status_code == 200  # untouched


def test_writes_disabled_without_configured_key(client):
    from app.config import get_settings
    app = client.app
    s = app.dependency_overrides[get_settings]()
    app.dependency_overrides[get_settings] = lambda: s.model_copy(update={"api_key": None})
    r = client.post("/claims", json=NEW, headers=HEADERS)
    assert r.status_code == 503


def test_full_crud_cycle(client):
    # Create
    r = client.post("/claims", json=NEW, headers=HEADERS)
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["service_name"] == "CBC"  # canonicalised against the catalog
    assert created["is_synthetic"] is True and created["collected_at"].endswith("+00:00")
    assert "id" not in created

    # Read
    assert client.get("/claims/claim_example_001").json()["facility_name"] == "Example Healthcare Facility"

    # Update (PUT and PATCH are both partial updates)
    r = client.put("/claims/claim_example_001", json={"text_value": "Updated"}, headers=HEADERS)
    assert r.status_code == 200 and r.json()["text_value"] == "Updated"
    r = client.patch("/claims/claim_example_001", json={"price_pkr": 650.5, "value_status": "as_published"}, headers=HEADERS)
    assert r.json()["price_pkr"] == 650.5

    # Delete
    r = client.delete("/claims/claim_example_001", headers=HEADERS)
    assert r.json() == {"deleted": True, "claim_id": "claim_example_001"}
    assert client.get("/claims/claim_example_001").status_code == 404


def test_create_defaults_and_generated_id(client):
    r = client.post("/claims", json={"facility_name": "Some Lab", "service_name": "Rare Test"}, headers=HEADERS)
    assert r.status_code == 201
    body = r.json()
    assert body["claim_id"].startswith("claim_") and body["is_synthetic"] is True
    assert body["value_status"] == "not_published" and body["verification_status"] == "unverified"
    r = client.post("/claims", json={"facility_name": "Some Lab", "service_name": "Rare Test2", "price_pkr": 10},
                    headers=HEADERS)
    assert r.json()["value_status"] == "as_published"


def test_duplicates_rejected(client):
    assert client.post("/claims", json=NEW, headers=HEADERS).status_code == 201
    assert client.post("/claims", json=NEW, headers=HEADERS).status_code == 409  # same facility+service+type
    other = {**NEW, "service_name": "Something Else"}  # same claim_id, different pair -> unique index
    assert client.post("/claims", json=other, headers=HEADERS).status_code == 409


def test_validation_rules(client):
    bad = [
        {**NEW, "value_status": "bogus"},                                   # not in enum
        {**NEW, "price_pkr": 0},                                             # below minimum 0.01
        {**NEW, "price_pkr": 10, "value_status": "not_published"},          # price with not_published
        {**NEW, "verification_status": "verified"},                          # synthetic can't be verified
        {**NEW, "source_url": "javascript:alert(1)"},                        # only http(s) urls
        {**NEW, "unknown_field": 1},                                         # extra fields forbidden
        {**NEW, "claim_id": "bad id!"},
        {**NEW, "facility_name": "   "},
    ]
    for payload in bad:
        r = client.post("/claims", json=payload, headers=HEADERS)
        assert r.status_code == 422, payload
        assert r.json()["error"]["code"] == "validation_error"


def test_real_claims_must_reference_existing_entities(client):
    real = {**NEW, "is_synthetic": False, "facility_name": "Ghost Lab"}
    assert client.post("/claims", json=real, headers=HEADERS).status_code == 422
    real = {**NEW, "is_synthetic": False, "facility_name": "chughtai lab", "service_name": "X-Ray Chest"}
    r = client.post("/claims", json=real, headers=HEADERS)
    assert r.status_code == 201 and r.json()["facility_name"] == "Chughtai Lab"
    real = {**NEW, "claim_id": "claim_x2", "is_synthetic": False, "facility_name": "Chughtai Lab", "service_name": "Nope"}
    assert client.post("/claims", json=real, headers=HEADERS).status_code == 422


def test_update_rules(client):
    assert client.put("/claims/nope", json={"text_value": "x"}, headers=HEADERS).status_code == 404
    assert client.put("/claims/claim_syn_1", json={}, headers=HEADERS).status_code == 400
    # identity and is_synthetic are not editable
    assert client.put("/claims/claim_syn_1", json={"is_synthetic": False}, headers=HEADERS).status_code == 422
    assert client.put("/claims/claim_syn_1", json={"claim_id": "other"}, headers=HEADERS).status_code == 422
    # synthetic can't become verified; not_published can't carry a price
    assert client.put("/claims/claim_syn_1", json={"verification_status": "verified"}, headers=HEADERS).status_code == 422
    assert client.put("/claims/claim_syn_1", json={"price_pkr": 5}, headers=HEADERS).status_code == 422
    assert client.put("/claims/claim_syn_1", json={"value_status": "bogus"}, headers=HEADERS).status_code == 422
    # a real record may be verified and can have its price cleared with an explicit null
    r = client.put("/claims/claim_real_1", json={"verification_status": "verified"}, headers=HEADERS)
    assert r.json()["verification_status"] == "verified"
    r = client.put("/claims/claim_real_1", json={"price_pkr": None, "value_status": "not_published"}, headers=HEADERS)
    assert r.json()["price_pkr"] is None


def test_only_synthetic_claims_can_be_deleted(client):
    assert client.delete("/claims/claim_real_1", headers=HEADERS).status_code == 403
    assert client.get("/claims/claim_real_1").status_code == 200
    assert client.delete("/claims/nope", headers=HEADERS).status_code == 404
    assert client.delete("/claims/claim_syn_1", headers=HEADERS).status_code == 200
