"""Healthcare centre collections added after the first version of the database.

    blood_centres              98   licensed blood centres (province / district / sector)
    blood_centres_demo, dialysis_centres, physiotherapy_centres, rehabilitation_centres
                                    small demonstration collections (facility_id based)
    specialty_centres               centre_id based, with latitude / longitude

They share one response style with the rest of the API. The demo collections are AI-generated or
synthetic: responses carry the usual `notice` when a record has is_synthetic=true, and every record
keeps verification_status / source_type / data_origin exactly as stored.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pymongo.database import Database

from ..database import get_db
from ..schemas import PageOut
from ..utils import NO_ID, Pagination, SyntheticMode, clean_text, make_page, rx_contains, rx_exact, serialize, synthetic_filter

router = APIRouter(tags=["Healthcare centres"])

IdPath = Annotated[str, Path(pattern=r"^[A-Za-z0-9_\-.]{1,64}$", description="Business id of the centre")]

# url segment -> (collection, id field, summary)
DEMO_CENTRES = {
    "blood-centres-demo": ("blood_centres_demo", "facility_id", "Demonstration blood centres"),
    "dialysis-centres": ("dialysis_centres", "facility_id", "Dialysis centres (demonstration records)"),
    "physiotherapy-centres": ("physiotherapy_centres", "facility_id", "Physiotherapy centres (demonstration records)"),
    "rehabilitation-centres": ("rehabilitation_centres", "facility_id", "Rehabilitation centres (demonstration records)"),
}
ALL_CENTRE_COLLECTIONS = ["blood_centres", "specialty_centres", *[v[0] for v in DEMO_CENTRES.values()]]


def _base_filter(q: str | None, city: str | None, synthetic: SyntheticMode) -> dict:
    flt: dict = {**synthetic_filter(synthetic)}
    if q := clean_text(q):
        flt["$or"] = [{"name": rx_contains(q)}, {"address": rx_contains(q)}]
    if city := clean_text(city):
        flt["city"] = rx_exact(city)
    return flt


def _list(db: Database, coll: str, flt: dict, p: Pagination) -> dict:
    total = db[coll].count_documents(flt)
    items = [serialize(d) for d in db[coll].find(flt, NO_ID).sort("name", 1).skip(p.skip).limit(p.page_size)]
    return make_page(items, total, p)


def _one(db: Database, coll: str, id_field: str, value: str) -> dict:
    doc = db[coll].find_one({id_field: value}, NO_ID)
    if doc is None:
        raise HTTPException(404, f"No record with {id_field} '{value}' in {coll}.")
    return serialize(doc)


# ------------------------------------------------------------------ blood centres (licensed list)
@router.get("/blood-centres", response_model=PageOut, summary="Licensed blood centres (blood_centres)")
def list_blood_centres(
    q: str | None = Query(None, max_length=100, description="Name or address contains"),
    city: str | None = Query(None, max_length=100),
    province: str | None = Query(None, max_length=60),
    district: str | None = Query(None, max_length=60),
    sector: str | None = Query(None, max_length=60, description="e.g. Public / Private"),
    synthetic: SyntheticMode = "include",
    p: Pagination = Depends(),
    db: Database = Depends(get_db),
):
    flt = _base_filter(q, city, synthetic)
    for field, value in (("province", province), ("district", district), ("sector", sector)):
        if value := clean_text(value):
            flt[field] = rx_exact(value)
    return _list(db, "blood_centres", flt, p)


@router.get("/blood-centres/{blood_centre_id}", summary="One blood centre by blood_centre_id")
def get_blood_centre(blood_centre_id: IdPath, db: Database = Depends(get_db)):
    return _one(db, "blood_centres", "blood_centre_id", blood_centre_id)


# ------------------------------------------------------------------ specialty centres
@router.get("/specialty-centres", response_model=PageOut, summary="Specialty centres (specialty_centres)")
def list_specialty_centres(
    q: str | None = Query(None, max_length=100),
    city: str | None = Query(None, max_length=100),
    centre_type: str | None = Query(None, max_length=60),
    synthetic: SyntheticMode = "include",
    p: Pagination = Depends(),
    db: Database = Depends(get_db),
):
    flt = _base_filter(q, city, synthetic)
    if centre_type := clean_text(centre_type):
        flt["centre_type"] = rx_exact(centre_type)
    return _list(db, "specialty_centres", flt, p)


@router.get("/specialty-centres/{centre_id}", summary="One specialty centre by centre_id")
def get_specialty_centre(centre_id: IdPath, db: Database = Depends(get_db)):
    return _one(db, "specialty_centres", "centre_id", centre_id)


# ------------------------------------------------------------------ demo centre collections (same shape)
def _register_demo(segment: str, coll: str, id_field: str, summary: str) -> None:
    def list_fn(
        q: str | None = Query(None, max_length=100),
        city: str | None = Query(None, max_length=100),
        synthetic: SyntheticMode = "include",
        p: Pagination = Depends(),
        db: Database = Depends(get_db),
    ):
        return _list(db, coll, _base_filter(q, city, synthetic), p)

    def get_fn(record_id: IdPath, db: Database = Depends(get_db)):
        return _one(db, coll, id_field, record_id)

    list_fn.__name__ = f"list_{coll}"
    get_fn.__name__ = f"get_{coll}"
    router.add_api_route(f"/{segment}", list_fn, methods=["GET"], response_model=PageOut, summary=summary)
    router.add_api_route(f"/{segment}/{{record_id}}", get_fn, methods=["GET"], summary=f"One record by {id_field}")


for _segment, (_coll, _id_field, _summary) in DEMO_CENTRES.items():
    _register_demo(_segment, _coll, _id_field, _summary)


# ------------------------------------------------------------------ overview
@router.get("/centres/summary", summary="Document counts for every centre collection")
def centres_summary(db: Database = Depends(get_db)):
    rows = []
    for coll in ALL_CENTRE_COLLECTIONS:
        rows.append({
            "collection": coll,
            "documents": db[coll].count_documents({}),
            "synthetic": db[coll].count_documents({"is_synthetic": True}),
        })
    return {
        "centres": rows,
        "note": "Demo collections are illustrative; check is_synthetic and verification_status before presenting a record as real.",
    }
