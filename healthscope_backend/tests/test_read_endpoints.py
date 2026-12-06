"""Read-only endpoints: medicines, packs, companies, price changes, labs, facilities, services, analytics."""


def test_root_and_health(client):
    assert client.get("/").json()["name"] == "HealthScope API"
    assert client.get("/health").json()["status"] == "ok"
    db_health = client.get("/health/db")
    assert db_health.status_code == 200 and db_health.json()["databases"]["osm"]["name"] == "healthscope"


# ---------------------------------------------------------------- medicines
def test_search_contains_by_name_and_composition(client):
    r = client.get("/medicines", params={"q": "paracetamol", "mode": "contains"})
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 2
    assert body["search"]["mode_used"] == "contains"
    names = {i["product_name"] for i in body["items"]}
    assert names == {"Panadol Tablets", "Calpol Syrup"}
    panadol = next(i for i in body["items"] if i["product_name"] == "Panadol Tablets")
    assert len(panadol["packs"]) == 2
    assert panadol["price_range"] == {"min": 20.5, "max": 180.0}
    assert panadol["company"]["name"] == "Getz Pharma"
    assert "content_hash" not in panadol["packs"][0]
    assert "_id" not in panadol and "id" not in panadol


def test_search_prefix_mode(client):
    r = client.get("/medicines", params={"q": "pana", "mode": "prefix"})
    assert [i["registration_no"] for i in r.json()["items"]] == ["000111"]


def test_search_is_regex_injection_safe(client):
    r = client.get("/medicines", params={"q": ".*", "mode": "contains"})
    assert r.status_code == 200
    assert r.json()["total"] == 0  # '.*' is matched literally, not as a wildcard


def test_search_filters_and_pagination(client):
    r = client.get("/medicines", params={"category": "Low Price", "page_size": 1})
    body = r.json()
    assert body["total"] == 2 and body["pages"] == 2 and body["has_next"] is True and len(body["items"]) == 1
    r2 = client.get("/medicines", params={"company_id": "company_e6832d046185a7d4"})
    assert r2.json()["items"][0]["registration_no"] == "053882"


def test_price_range_filter_marks_matching_packs(client):
    r = client.get("/medicines", params={"min_price": 100, "max_price": 200})
    body = r.json()
    regs = {i["registration_no"] for i in body["items"]}
    assert regs == {"000111"}  # only the 180 PKR pack is in range
    packs = {p["pack_size"]: p["in_price_range"] for p in body["items"][0]["packs"]}
    assert packs == {"(10's pack)": False, "(100's pack)": True}


def test_price_filter_combined_with_search_and_sorting(client):
    r = client.get("/medicines", params={"q": "paracetamol", "mode": "contains", "min_price": 1, "sort": "price_desc"})
    assert [i["registration_no"] for i in r.json()["items"]] == ["000111", "000222"]  # max prices 180 > 95
    r = client.get("/medicines", params={"q": "nomatch", "mode": "contains", "min_price": 1})
    assert r.json()["total"] == 0


def test_invalid_price_range_and_sort(client):
    assert client.get("/medicines", params={"min_price": 10, "max_price": 5}).status_code == 422
    assert client.get("/medicines", params={"sort": "price_asc"}).status_code == 422


def test_page_size_is_capped(client):
    assert client.get("/medicines", params={"page_size": 1000}).status_code == 422


def test_medicine_detail(client):
    r = client.get("/medicines/053882")
    assert r.status_code == 200
    body = r.json()
    assert body["registration_no"] == "053882"  # leading zero preserved
    assert body["packs"][0]["current_mrp_pkr"] == 3257.96
    assert body["observation_count"] == 1


def test_medicine_not_found_and_bad_path(client):
    r = client.get("/medicines/999999")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"
    assert client.get("/medicines/bad$id").status_code == 422


def test_medicine_packs(client):
    r = client.get("/medicines/000111/packs")
    assert r.json()["count"] == 2


def test_history_with_multiple_snapshots(client):
    body = client.get("/medicines/000111/history").json()
    assert body["snapshot_count"] == 2
    series = body["series"][0]
    assert series["pack_size"] == "(10's pack)"
    assert series["first_price_pkr"] == 20.5 and series["latest_price_pkr"] == 25.0
    assert series["change_pct"] == 21.95
    assert "synthetic" in body["notice"].lower()  # the stored price change is synthetic


def test_history_single_snapshot_notice(client):
    body = client.get("/packs/053882/history").json()
    assert body["snapshot_count"] == 1
    assert "Only one crawl snapshot" in body["notice"]
    assert client.get("/medicines/000111/history", params={"synthetic": "exclude"}).json()["price_changes"] == []


def test_alternatives_same_composition_cheapest_first(client):
    body = client.get("/medicines/000111/alternatives").json()
    assert body["count"] == 1 and body["alternatives"][0]["registration_no"] == "000222"


# ---------------------------------------------------------------- packs
def test_list_packs_price_filter_and_sort(client):
    body = client.get("/packs", params={"min_price": 50, "sort": "price_desc"}).json()
    assert [p["current_mrp_pkr"] for p in body["items"]] == [3257.96, 180.0, 95.0]
    assert body["items"][0]["product_name"] == "Snake Venom AntiSerum"


def test_packs_404(client):
    assert client.get("/packs/777777").status_code == 404


# ---------------------------------------------------------------- companies
def test_companies(client):
    body = client.get("/companies", params={"q": "getz"}).json()
    assert body["total"] == 1 and body["items"][0]["product_count"] == 2
    detail = client.get("/companies/company_aaaa").json()
    assert detail["product_count"] == 2 and detail["products_by_category"] == {"Low Price": 2}
    prods = client.get("/companies/company_aaaa/products").json()
    assert prods["total"] == 2 and prods["items"][0]["packs"] is not None
    assert client.get("/companies/company_zzz").status_code == 404
    assert client.get("/companies", params={"licence_type": "XXX"}).status_code == 422


# ---------------------------------------------------------------- price changes
def test_price_changes_computed_fields_and_notice(client):
    body = client.get("/price-changes").json()
    assert body["total"] == 2
    first = body["items"][0]
    assert first["difference_pkr"] == 4.5 and first["percentage_change"] == 21.95
    assert first["product_name"] == "Panadol Tablets"
    assert "synthetic" in body["notice"].lower()


def test_price_changes_filters(client):
    assert client.get("/price-changes", params={"synthetic": "exclude"}).json()["total"] == 0
    assert client.get("/price-changes", params={"synthetic": "only"}).json()["total"] == 2
    dec = client.get("/price-changes", params={"direction": "decrease"}).json()
    assert dec["total"] == 1 and dec["items"][0]["percentage_change"] == -5.0
    assert client.get("/price-changes", params={"registration_no": "000111"}).json()["total"] == 1


def test_price_change_summary(client):
    body = client.get("/price-changes/summary").json()
    assert body["synthetic"]["count"] == 2 and body["real"]["count"] == 0
    assert body["notice"]


# ---------------------------------------------------------------- crawl runs
def test_crawl_runs(client):
    assert client.get("/crawl-runs").json()["total"] == 1
    run = client.get("/crawl-runs/real_20261025T181939Z").json()
    assert run["observation_count"] == 2 and run["pages_fetched"] == 1085
    assert "discrepancy_note" in run  # reported 21468 vs stored 2
    assert client.get("/crawl-runs/nope").status_code == 404


# ---------------------------------------------------------------- lab tests
def test_lab_tests_listing_and_aliases(client):
    assert client.get("/lab-tests", params={"name": "cbc"}).json()["total"] == 2
    assert client.get("/prices/labs", params={"provider": "other"}).json()["total"] == 2
    cheap = client.get("/lab-tests", params={"max_price": 600}).json()
    assert [i["price_id"] for i in cheap["items"]] == ["lab_2"]
    assert client.get("/lab-tests/lab_1").json()["provider"] == "Chughtai Lab"
    assert client.get("/lab-tests/nope").status_code == 404


def test_lab_compare_and_provider_summary(client):
    cmp_ = client.get("/lab-tests/compare", params={"test": "CBC"}).json()
    assert cmp_["count"] == 2 and cmp_["cheapest"]["provider"] == "Other Lab"
    assert cmp_["price_range"] == {"min": 550.0, "max": 700.0, "average": 625.0}
    assert "not guaranteed" in cmp_["note"]
    providers = client.get("/lab-tests/providers").json()["providers"]
    assert [(p["provider"], p["average_price"]) for p in providers] == [("Chughtai Lab", 700.0), ("Other Lab", 1025.0)]
    assert client.get("/analytics/lab-prices").json()["count"] == 2


# ---------------------------------------------------------------- facilities
def test_curated_facilities(client):
    assert client.get("/facilities", params={"facility_type": "lab"}).json()["total"] == 1
    assert client.get("/facilities", params={"city": "islamabad"}).json()["total"] == 2
    types = {t["facility_type"]: t["count"] for t in client.get("/facilities/types").json()["types"]}
    assert types == {"lab": 1, "hospital": 1, "unknown": 1}
    detail = client.get("/facilities/fac_1").json()
    assert detail["service_claims"][0]["service_name"] == "CBC"
    assert detail["lab_test_prices"][0]["price_id"] == "lab_1"
    assert client.get("/facilities/fac_1/services").json()["count"] == 1
    assert client.get("/facilities/nope").status_code == 404
    # facility_type is free text now (6,174 facilities, more types than the original five): no match is an empty page
    unknown = client.get("/facilities", params={"facility_type": "spa"})
    assert unknown.status_code == 200 and unknown.json()["total"] == 0


def test_osm_facilities(client):
    body = client.get("/osm-facilities", params={"q": "shifa"}).json()
    assert body["total"] == 1 and "OpenStreetMap" in body["attribution"]
    doc_id = body["items"][0]["id"]
    one = client.get(f"/osm-facilities/{doc_id}").json()
    assert one["name"] == "Shifa Hospital" and "attribution" in one
    assert client.get("/osm-facilities/zzzzzzzzzzzzzzzzzzzzzzzz").status_code == 422
    assert client.get("/osm-facilities/" + "a" * 24).status_code == 404


def test_osm_nearby(client, monkeypatch):
    # mongomock does not implement $geoWithin; shim it so the endpoint's own distance logic is exercised.
    import mongomock.collection as mc
    original = mc.Collection.find

    def find_without_geo(self, filter=None, *a, **kw):
        filter = {k: v for k, v in (filter or {}).items() if k != "location"}
        return original(self, filter, *a, **kw)

    monkeypatch.setattr(mc.Collection, "find", find_without_geo)
    body = client.get("/osm-facilities/nearby", params={"lat": 33.6844, "lng": 73.0479, "radius_km": 10}).json()
    assert [i["name"] for i in body["items"]] == ["Shifa Hospital"]
    assert 0 < body["items"][0]["distance_km"] < 10
    assert client.get("/osm-facilities/nearby", params={"lat": 95, "lng": 0}).status_code == 422
    assert client.get("/osm-facilities/nearby", params={"lat": 1, "lng": 1, "radius_km": 500}).status_code == 422


# ---------------------------------------------------------------- services
def test_services(client):
    assert client.get("/services", params={"q": "blood"}).json()["total"] == 1  # matches alias
    assert {c["category"] for c in client.get("/services/categories").json()["categories"]} == {"hematology", "radiology"}
    detail = client.get("/services/complete blood count").json()  # lookup by alias
    assert detail["name"] == "CBC" and len(detail["facility_claims"]) == 2
    assert detail["lab_prices"]["count"] == 1 and detail["lab_prices"]["min"] == 700.0
    assert client.get("/services/unknown-service").status_code == 404


# ---------------------------------------------------------------- analytics
def test_stats(client):
    body = client.get("/stats").json()
    assert body["counts"]["products"] == 4 and body["counts"]["packs"] == 4
    assert body["synthetic_counts"]["price_changes"] == 2
    assert body["latest_crawl"]["snapshot_id"] == "real_20261025T181939Z"


def test_company_products_pipeline(client):
    items = client.get("/analytics/company-products").json()["items"]
    assert items[0]["company_name"] == "Getz Pharma" and items[0]["product_count"] == 2
    assert any(i["company_id"] is None and i["company_name"] is None for i in items)


def test_price_bands_extremes_categories(client):
    bands = {b["label"]: b["pack_count"] for b in client.get("/analytics/price-bands").json()["bands"]}
    assert bands["0-50"] == 1 and bands["50-100"] == 1 and bands["100-250"] == 1 and bands["1000-5000"] == 1
    top = client.get("/analytics/price-extremes").json()["items"][0]
    assert top["current_mrp_pkr"] == 3257.96 and top["product_name"] == "Snake Venom AntiSerum"
    low = client.get("/analytics/price-extremes", params={"order": "lowest"}).json()["items"][0]
    assert low["current_mrp_pkr"] == 20.5
    cats = {c["category"]: c["count"] for c in client.get("/analytics/categories").json()["categories"]}
    assert cats["Low Price"] == 2


def test_data_quality(client):
    body = client.get("/analytics/data-quality").json()
    assert body["synthetic_records"]["price_changes"]["synthetic"] == 2
    assert any("dosage_form" in g for g in body["known_gaps"])
    assert any("Only one crawl snapshot" in g for g in body["known_gaps"])
