"""Create the few extra indexes this API benefits from. DRY-RUN by default.

The teammate's database already has the main unique / compound / text indexes. These additions are
purely additive (no unique constraints, nothing dropped) and each one backs a specific endpoint:

    products.composition                       /medicines/{reg}/alternatives
    price_observations.snapshot_id             /crawl-runs/{snapshot_id}
    price_changes.detected_in_snapshot         /crawl-runs/{snapshot_id}, /price-changes?snapshot_id=
    facility_service_claims (facility, service) /facilities/{id}, /services/{ref}, duplicate checks
    lab_test_prices (provider, test_name)      /lab-tests
    healthscope.facilities  2dsphere(location) /osm-facilities/nearby  (works without it, just slower)

    python scripts/ensure_indexes.py            # show what would be created
    python scripts/ensure_indexes.py --apply    # create them
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pymongo import ASCENDING, GEOSPHERE, MongoClient  # noqa: E402

from app.config import get_settings  # noqa: E402

PLAN = [  # (database key, collection, keys, options)
    ("main", "products", [("composition", ASCENDING)], {"name": "composition_1"}),
    ("main", "price_observations", [("snapshot_id", ASCENDING)], {"name": "snapshot_id_1"}),
    ("main", "price_changes", [("detected_in_snapshot", ASCENDING)], {"name": "detected_in_snapshot_1"}),
    ("main", "facility_service_claims", [("facility_name", ASCENDING), ("service_name", ASCENDING)],
     {"name": "facility_service_1"}),
    ("main", "lab_test_prices", [("provider", ASCENDING), ("test_name", ASCENDING)], {"name": "provider_test_1"}),
    ("osm", "facilities", [("location", GEOSPHERE)], {"name": "location_2dsphere"}),
]


def main() -> int:
    apply = "--apply" in sys.argv
    s = get_settings()
    if not s.mongodb_uri:
        print("MONGODB_URI is not set (see .env.example).")
        return 1
    client = MongoClient(s.mongodb_uri, serverSelectionTimeoutMS=8000)
    dbs = {"main": client[s.db_name], "osm": client[s.osm_db_name]}

    for key, coll_name, keys, opts in PLAN:
        coll = dbs[key][coll_name]
        label = f"{dbs[key].name}.{coll_name} {keys}"
        existing = [tuple(v["key"]) for v in coll.index_information().values()]
        if tuple(keys) in existing:
            print(f"exists    {label}")
        elif apply:
            coll.create_index(keys, **opts)
            print(f"CREATED   {label}")
        else:
            print(f"would create  {label}")
    if not apply:
        print("\nDry run only. Re-run with --apply to create the indexes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
