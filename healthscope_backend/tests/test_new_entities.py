"""Centres, diagnostic packages and offerings added after the first database version."""

from datetime import datetime, timezone

import pytest

from app.database import get_db

T = datetime(2026, 12, 1, tzinfo=timezone.utc)


@pytest.fixture()
def seeded(client):
    db = client.app.dependency_overrides[get_db]()
    db.blood_centres.insert_many([
        {"blood_centre_id": "bc_1", "name": "Alpha Blood Bank", "city": "Lahore", "province": "Punjab", "district": "Lahore",
         "sector": "Private", "address": "Mall Road", "is_synthetic": False, "verification_status": "parsed", "collected_at": T},
        {"blood_centre_id": "bc_2", "name": "Beta Blood Centre", "city": "Karachi", "province": "Sindh", "district": "Karachi",
         "sector": "Public", "address": "Clifton", "is_synthetic": False, "verification_status": "parsed", "collected_at": T},
    ])
    db.specialty_centres.insert_one({"centre_id": "sc_1", "name": "Heart Institute", "centre_type": "cardiac", "city": "Lahore",
                                     "latitude": 31.5, "longitude": 74.3, "is_synthetic": True})
    db.dialysis_centres.insert_one({"facility_id": "dial_1", "name": "Kidney Care", "city": "Lahore", "address": "Gulberg",
                                    "is_synthetic": True, "data_origin": "ai_generated_demo"})
    db.physiotherapy_centres.insert_one({"facility_id": "phy_1", "name": "Move Well", "city": "Islamabad", "is_synthetic": True})
    db.rehabilitation_centres.insert_one({"facility_id": "reh_1", "name": "Renew", "city": "Karachi", "is_synthetic": True})
    db.blood_centres_demo.insert_one({"facility_id": "bcd_1", "name": "Demo Blood", "city": "Lahore", "is_synthetic": True})
    db.diagnostic_packages.insert_many([
        {"package_id": "PKG-1", "package_name": "Basic Health Check", "description": "CBC and sugar", "city": "Lahore",
         "price_pkr": 3000.0, "is_synthetic": True},
        {"package_id": "PKG-2", "package_name": "Full Body", "description": "Everything", "city": "Karachi",
         "price_pkr": 9000.0, "is_synthetic": True},
    ])
    db.diagnostic_package_items.insert_many([
        {"package_item_id": "i1", "package_id": "PKG-1", "test_name": "CBC", "quantity": 1, "is_synthetic": True},
        {"package_item_id": "i2", "package_id": "PKG-1", "test_name": "Blood Sugar", "quantity": 2, "is_synthetic": True},
    ])
    db.facility_service_offerings.insert_many([
        {"offering_id": "o1", "facility_id": "fac_1", "service_name": "CBC", "price_pkr": 700.0,
         "availability_status": "available", "is_synthetic": True},
        {"offering_id": "o2", "facility_id": "dial_1", "service_name": "Dialysis", "price_pkr": 6000.0,
         "availability_status": "by_appointment", "is_synthetic": True},
        {"offering_id": "o3", "facility_id": "ghost", "service_name": "X-Ray", "price_pkr": None,
         "availability_status": "available", "is_synthetic": True},
    ])
    return db


def test_blood_centres_filters_and_detail(client, seeded):
    assert client.get("/blood-centres").json()["total"] == 2
    assert client.get("/blood-centres", params={"province": "punjab"}).json()["total"] == 1
    assert client.get("/blood-centres", params={"sector": "Public"}).json()["items"][0]["blood_centre_id"] == "bc_2"
    assert client.get("/blood-centres", params={"q": "alpha"}).json()["total"] == 1
    assert client.get("/blood-centres/bc_1").json()["name"] == "Alpha Blood Bank"
    assert client.get("/blood-centres/nope").status_code == 404


def test_specialty_and_demo_centres(client, seeded):
    sc = client.get("/specialty-centres", params={"centre_type": "cardiac"}).json()
    assert sc["total"] == 1 and "notice" in sc            # synthetic record -> standard notice
    assert client.get("/specialty-centres/sc_1").json()["latitude"] == 31.5
    for path, rid in (("dialysis-centres", "dial_1"), ("physiotherapy-centres", "phy_1"),
                      ("rehabilitation-centres", "reh_1"), ("blood-centres-demo", "bcd_1")):
        assert client.get(f"/{path}").json()["total"] == 1
        assert client.get(f"/{path}/{rid}").status_code == 200
        assert client.get(f"/{path}/missing").status_code == 404
    assert client.get("/dialysis-centres", params={"synthetic": "exclude"}).json()["total"] == 0
    assert client.get("/dialysis-centres", params={"city": "lahore"}).json()["total"] == 1


def test_centres_summary(client, seeded):
    rows = {r["collection"]: r for r in client.get("/centres/summary").json()["centres"]}
    assert rows["blood_centres"]["documents"] == 2 and rows["blood_centres"]["synthetic"] == 0
    assert rows["dialysis_centres"]["synthetic"] == 1


def test_packages_with_items(client, seeded):
    body = client.get("/diagnostic-packages").json()
    assert body["total"] == 2 and {i["package_id"]: i["test_count"] for i in body["items"]} == {"PKG-1": 2, "PKG-2": 0}
    assert client.get("/diagnostic-packages", params={"max_price": 5000}).json()["total"] == 1
    assert client.get("/diagnostic-packages", params={"sort": "price_desc"}).json()["items"][0]["package_id"] == "PKG-2"
    assert client.get("/diagnostic-packages", params={"min_price": 10, "max_price": 5}).status_code == 422
    detail = client.get("/diagnostic-packages/PKG-1").json()
    assert detail["test_count"] == 2 and detail["total_quantity"] == 3 and "notice" in detail
    assert client.get("/diagnostic-packages/NOPE").status_code == 404


def test_offerings_join_facilities(client, seeded):
    items = {i["offering_id"]: i for i in client.get("/offerings").json()["items"]}
    assert items["o1"]["facility"]["name"] == "Chughtai Lab"          # joined from medicine_real.facilities
    assert items["o2"]["facility"]["source_collection"] == "dialysis_centres"
    assert items["o3"]["facility"] is None                            # unknown id stays visible, not dropped
    assert client.get("/offerings", params={"service": "cbc"}).json()["total"] == 1
    assert client.get("/offerings", params={"availability": "by_appointment"}).json()["total"] == 1
    assert client.get("/offerings", params={"min_price": 1000}).json()["total"] == 1
    assert client.get("/offerings", params={"min_price": 5, "max_price": 1}).status_code == 422
    assert client.get("/offerings", params={"facility_id": "bad id!"}).status_code == 422


def test_facility_offerings_endpoint(client, seeded):
    body = client.get("/facilities/fac_1/offerings").json()
    assert body["count"] == 1 and body["facility"]["name"] == "Chughtai Lab"
    assert client.get("/facilities/ghost/offerings").json()["facility"] is None
    assert client.get("/facilities/nothing/offerings").status_code == 404


def test_new_analytics_and_stats(client, seeded):
    rows = client.get("/analytics/centres-by-city").json()["items"]
    assert {(r["city"], r["facility_type"]): r["count"] for r in rows}[("Islamabad", "lab")] == 1
    assert client.get("/analytics/centres-by-city", params={"city": "rawalpindi"}).json()["count"] == 1
    pkg = {r["city"]: r for r in client.get("/analytics/package-prices").json()["items"]}
    assert pkg["Karachi"]["avg_pkr"] == 9000.0
    stats = client.get("/stats").json()
    assert stats["extra_counts"]["blood_centres"] == 2 and stats["extra_counts"]["diagnostic_packages"] == 2


def test_practice_collections_hidden_from_explorer_by_default(client, seeded):
    seeded.lab_crud_practice.insert_one({"item_name": "x", "quantity": 1, "version": 1})
    assert client.get("/data/primary/lab_crud_practice").status_code == 404
    names = {c["collection"] for c in client.get("/data/collections").json()["collections"]}
    assert "blood_centres" in names and "lab_crud_practice" not in names
