"""Print live document counts, indexes and validators straight from MongoDB.

Use the output for the report (PDF section 3 says the dump counts must be re-verified, and
Figures 4 and 8 need real collection / index screenshots).

    python scripts/verify_db.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pymongo import MongoClient  # noqa: E402

from app.config import get_settings  # noqa: E402

COLLECTIONS = ["companies", "products", "packs", "price_observations", "price_changes", "crawl_runs",
               "facilities", "services", "facility_service_claims", "lab_test_prices"]


def main() -> int:
    s = get_settings()
    if not s.mongodb_uri:
        print("MONGODB_URI is not set (see .env.example).")
        return 1
    client = MongoClient(s.mongodb_uri, serverSelectionTimeoutMS=8000)
    client.admin.command("ping")
    print("Connected.\n")

    for dbname, names in ((s.db_name, COLLECTIONS), (s.osm_db_name, ["facilities", "services"])):
        db = client[dbname]
        existing = set(db.list_collection_names())
        print(f"=== database: {dbname} ===")
        print(f"{'collection':26}{'documents':>10}{'synthetic':>10}  validator  indexes")
        for name in names:
            if name not in existing:
                print(f"{name:26}{'MISSING':>10}")
                continue
            coll = db[name]
            options = db.command("listCollections", filter={"name": name})["cursor"]["firstBatch"][0].get("options", {})
            has_validator = "yes" if options.get("validator") else "no"
            synthetic = coll.count_documents({"is_synthetic": True})
            idx = ", ".join(sorted(coll.index_information()))
            print(f"{name:26}{coll.count_documents({}):>10}{synthetic:>10}  {has_validator:9}  {idx}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
