"""Rebuild facilities_materialized_lab from facilities (Lab 13: materialized view). DRY RUN by default.

A view (facilities_lab_view) recomputes its pipeline on every read. A materialized view stores the result in a
real collection, which is faster to read but goes stale until it is refreshed. This script is that refresh.

    python scripts/refresh_materialized_view.py            # show the pipeline and the current / expected counts
    python scripts/refresh_materialized_view.py --apply    # rebuild the collection with $merge

It only writes facilities_materialized_lab. It never touches facilities, never drops anything and
does not change validators or indexes. $merge upserts by facility_id; documents whose facility no longer exists
are reported (use --prune to delete them). Take a backup or confirm the view definition first: the pipeline below
reproduces the seven fields seen in the inventory (facility_id, name, address, city, facility_type,
verification_status plus _id) and should be compared with the real view definition.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pymongo import MongoClient  # noqa: E402

from app.config import get_settings  # noqa: E402

SOURCE, TARGET = "facilities", "facilities_materialized_lab"
FIELDS = ["facility_id", "name", "address", "city", "facility_type", "verification_status"]


def pipeline() -> list[dict]:
    return [
        {"$project": {"_id": 0, **{f: 1 for f in FIELDS}}},
        {"$merge": {"into": TARGET, "on": "facility_id", "whenMatched": "replace", "whenNotMatched": "insert"}},
    ]


def main() -> int:
    apply, prune = "--apply" in sys.argv, "--prune" in sys.argv
    s = get_settings()
    if not s.mongodb_uri:
        print("MONGODB_URI is not set (see .env.example).")
        return 1
    db = MongoClient(s.mongodb_uri, serverSelectionTimeoutMS=8000)[s.db_name]
    print("pipeline:", pipeline())
    print(f"{SOURCE}: {db[SOURCE].count_documents({})} documents; {TARGET}: {db[TARGET].count_documents({})} documents")
    unique = any(v.get("unique") and [k for k, _ in v["key"]] == ["facility_id"] for v in db[TARGET].index_information().values())
    if not unique:
        print("NOTE: $merge on facility_id needs a unique index on facility_id in the target. "
              "Create it first (db.facilities_materialized_lab.createIndex({facility_id: 1}, {unique: true})) after checking for duplicates.")
    if not apply:
        print("\nDry run only. Re-run with --apply to refresh.")
        return 0
    if not unique:
        print("Refusing to run $merge without that unique index.")
        return 2
    list(db[SOURCE].aggregate(pipeline()))
    live = {d["facility_id"] for d in db[SOURCE].find({}, {"facility_id": 1})}
    stale = [d["facility_id"] for d in db[TARGET].find({}, {"facility_id": 1}) if d.get("facility_id") not in live]
    print(f"Refreshed. {TARGET} now has {db[TARGET].count_documents({})} documents; {len(stale)} stale (no longer in {SOURCE}).")
    if stale and prune:
        print("pruned:", db[TARGET].delete_many({"facility_id": {"$in": stale}}).deleted_count)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
