"""Test fixtures: an in-memory MongoDB (mongomock) seeded with the examples from the project PDF."""

from datetime import datetime, timezone

import mongomock
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.database import get_db, get_osm_db
from app.main import create_app

API_KEY = "test-key-0123456789abcdef"
HEADERS = {"X-API-Key": API_KEY}
NEW = {"claim_id": "claim_example_001", "facility_name": "Example Healthcare Facility", "service_name": "cbc",
       "claim_type": "offers", "price_pkr": None, "text_value": "Service offered by facility",
       "value_status": "not_published", "source_url": None, "verification_status": "unverified",
       "is_synthetic": True}
T0 = datetime(2026, 10, 25, 18, 19, 39, tzinfo=timezone.utc)
T1 = datetime(2026, 11, 1, 18, 19, 39, tzinfo=timezone.utc)


def prov(**kw):
    return {"source_url": "https://e.dra.gov.pk/public/price", "collected_at": T0,
            "verification_status": "parsed_from_official_source", "is_synthetic": False, **kw}


def seed(db, osm):
    db.companies.insert_many([
        prov(company_id="company_e6832d046185a7d4", name="Hakimsons (Impex) (Pvt.) Ltd.", licence_type="DSL", licence_no="030"),
        prov(company_id="company_aaaa", name="Getz Pharma", licence_type="DML", licence_no="001"),
    ])
    db.products.insert_many([
        prov(registration_no="053882", product_name="Snake Venom AntiSerum", composition="Snake Venom AntiSerum",
             strength=None, dosage_form=None, company_id="company_e6832d046185a7d4", category="Essential"),
        prov(registration_no="000111", product_name="Panadol Tablets", composition="Paracetamol",
             strength="500mg", dosage_form=None, company_id="company_aaaa", category="Low Price"),
        prov(registration_no="000222", product_name="Calpol Syrup", composition="Paracetamol",
             strength="120mg", dosage_form=None, company_id="company_aaaa", category="Low Price"),
        prov(registration_no="000333", product_name="Orphan Drug", composition="Unknownium",
             strength=None, dosage_form=None, company_id=None, category=None),
    ])
    db.packs.create_index([("registration_no", 1), ("pack_size", 1)], unique=True)
    db.packs.insert_many([
        prov(registration_no="053882", pack_size="(1's pack)", current_mrp_pkr=3257.96, effective_from="2026-07-23", content_hash="x"),
        prov(registration_no="000111", pack_size="(10's pack)", current_mrp_pkr=20.5, effective_from="2026-01-01", content_hash="x"),
        prov(registration_no="000111", pack_size="(100's pack)", current_mrp_pkr=180.0, effective_from="2026-01-01", content_hash="x"),
        prov(registration_no="000222", pack_size="(60ml)", current_mrp_pkr=95.0, effective_from="2026-02-02", content_hash="x"),
    ])
    db.price_observations.insert_many([
        prov(registration_no="053882", pack_size="(1's pack)", snapshot_id="real_20261025T181939Z",
             mrp_pkr=3257.96, effective_from="2026-07-23", observed_at=T0),
        prov(registration_no="000111", pack_size="(10's pack)", snapshot_id="real_20261025T181939Z",
             mrp_pkr=20.5, effective_from="2026-01-01", observed_at=T0),
        prov(registration_no="000111", pack_size="(10's pack)", snapshot_id="real_20261101T000000Z",
             mrp_pkr=25.0, effective_from="2026-10-30", observed_at=T1),
    ])
    db.price_changes.insert_many([
        {"registration_no": "000111", "pack_size": "(10's pack)", "old_mrp_pkr": 20.5, "new_mrp_pkr": 25.0,
         "detected_in_snapshot": "real_20261101T000000Z", "is_synthetic": True, "synthetic_batch": "test1"},
        {"registration_no": "000222", "pack_size": "(60ml)", "old_mrp_pkr": 100.0, "new_mrp_pkr": 95.0,
         "detected_in_snapshot": "real_20261101T000000Z", "is_synthetic": True, "synthetic_batch": "test1"},
    ])
    db.crawl_runs.insert_one({
        "snapshot_id": "real_20261025T181939Z", "started_at": T0, "finished_at": T0, "pages_fetched": 1085,
        "records_parsed": 21683, "skipped_rows": 0, "duplicate_rows": 177, "unique_packs": 21468,
        "complete": True, "source_url": "https://e.dra.gov.pk/public/price", "is_synthetic": False,
    })
    db.facilities.insert_many([
        prov(facility_id="fac_1", name="Chughtai Lab", facility_type="lab", city="Islamabad", address="F-7"),
        prov(facility_id="fac_2", name="City Hospital", facility_type="hospital", city="Rawalpindi", address="Saddar"),
        prov(facility_id="fac_3", name="Mystery Place", facility_type="unknown", city="Islamabad", address=None),
    ])
    db.services.insert_many([
        {"name": "CBC", "aliases": ["complete blood count"], "category": "hematology"},
        {"name": "X-Ray Chest", "aliases": [], "category": "radiology"},
    ])
    db.facility_service_claims.create_index("claim_id", unique=True)
    db.facility_service_claims.insert_many([
        {"claim_id": "claim_real_1", "facility_name": "Chughtai Lab", "service_name": "CBC", "claim_type": "offers",
         "price_pkr": 700.0, "text_value": "CBC test", "value_status": "as_published", "source_url": "https://example.org",
         "collected_at": T0, "verification_status": "unverified", "is_synthetic": False},
        {"claim_id": "claim_syn_1", "facility_name": "City Hospital", "service_name": "CBC", "claim_type": "offers",
         "price_pkr": None, "text_value": "Service offered by facility", "value_status": "not_published", "source_url": None,
         "collected_at": T0, "verification_status": "unverified", "is_synthetic": True},
    ])
    db.lab_test_prices.insert_many([
        prov(price_id="lab_1", provider="Chughtai Lab", test_name="CBC", test_code="CBC", price_pkr=700.0,
             list_price_pkr=800.0, currency="PKR", price_scope="lab_published_rate"),
        prov(price_id="lab_2", provider="Other Lab", test_name="CBC (Complete Blood Count)", test_code=None,
             price_pkr=550.0, list_price_pkr=None, currency="PKR", price_scope="aggregator_listing"),
        prov(price_id="lab_3", provider="Other Lab", test_name="Lipid Profile", test_code="LIP", price_pkr=1500.0,
             list_price_pkr=None, currency="PKR", price_scope="aggregator_listing"),
    ])
    osm.facilities.insert_many([
        {"osm": {"id": 1, "type": "node"}, "name": "Shifa Hospital", "type": "hospital",
         "location": {"type": "Point", "coordinates": [73.0836, 33.6844]}, "source": "OpenStreetMap", "source_licence": "ODbL"},
        {"osm": {"id": 2, "type": "node"}, "name": "Far Away Clinic", "type": "clinic",
         "location": {"type": "Point", "coordinates": [74.3587, 31.5204]}, "source": "OpenStreetMap", "source_licence": "ODbL"},
    ])


@pytest.fixture()
def client():
    mongo = mongomock.MongoClient(tz_aware=True)
    db, osm = mongo["medicine_real"], mongo["healthscope"]
    seed(db, osm)
    settings = Settings(mongodb_uri="mongodb://unused", api_key=API_KEY, rate_limit_per_minute=0,
                        write_rate_limit_per_minute=0, enable_docs=True)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_osm_db] = lambda: osm
    with TestClient(app, raise_server_exceptions=False) as c:  # lifespan is replaced below
        yield c


@pytest.fixture(autouse=True)
def _no_real_mongo(monkeypatch):
    """The app lifespan must never touch a real MongoDB during tests."""
    import app.main as main
    monkeypatch.setattr(main, "init_client", lambda s: None)
    monkeypatch.setattr(main, "get_client", lambda: mongomock.MongoClient())
    monkeypatch.setattr(main, "close_client", lambda: None)
