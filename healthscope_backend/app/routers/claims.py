"""facility_service_claims - the facility <-> service junction collection (M:N), with full CRUD.

Reads are public. Writes (POST/PUT/PATCH/DELETE) require the X-API-Key header.
Safety rules from the project report are enforced here:
  * records created through the API default to is_synthetic=true (test data)
  * synthetic records can never be marked 'verified'
  * only synthetic records can be deleted, and always by a specific claim_id
  * non-synthetic claims must reference an existing facility and service (names, not ids)
"""

import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pymongo.database import Database

from ..config import Settings, get_settings
from ..database import get_db
from ..deps import ClaimId, require_api_key
from ..schemas import ClaimCreate, ClaimUpdate, PageOut
from ..utils import NO_ID, Pagination, SyntheticMode, clean_text, paginate_find, rx_contains, rx_exact, serialize, synthetic_filter
from .services import find_service

log = logging.getLogger("healthscope.claims")
router = APIRouter(prefix="/claims", tags=["Facility-service claims"])


@router.get("", response_model=PageOut, summary="List facility-service claims")
def list_claims(
    facility_name: str | None = Query(None, max_length=200, description="Facility name contains"),
    service_name: str | None = Query(None, max_length=200, description="Service name contains"),
    claim_type: str | None = Query(None, max_length=40),
    value_status: str | None = Query(None, pattern="^(as_published|not_published)$"),
    verification_status: str | None = Query(None, max_length=50),
    has_price: bool | None = None,
    synthetic: SyntheticMode = "include",
    p: Pagination = Depends(),
    db: Database = Depends(get_db),
):
    flt: dict = {**synthetic_filter(synthetic)}
    if facility_name := clean_text(facility_name):
        flt["facility_name"] = rx_contains(facility_name)
    if service_name := clean_text(service_name):
        flt["service_name"] = rx_contains(service_name)
    if claim_type := clean_text(claim_type):
        flt["claim_type"] = claim_type.lower()
    if value_status:
        flt["value_status"] = value_status
    if verification_status := clean_text(verification_status):
        flt["verification_status"] = verification_status
    if has_price is True:
        flt["price_pkr"] = {"$ne": None}
    elif has_price is False:
        flt["price_pkr"] = None
    return paginate_find(db.facility_service_claims, flt, p, sort=[("facility_name", 1), ("service_name", 1)])


@router.get("/{claim_id}", summary="One claim")
def get_claim(claim_id: ClaimId, db: Database = Depends(get_db)):
    doc = db.facility_service_claims.find_one({"claim_id": claim_id}, NO_ID)
    if doc is None:
        raise HTTPException(404, f"No claim '{claim_id}'.")
    return serialize(doc)


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_api_key)],
             summary="Create a claim (API key required)")
def create_claim(body: ClaimCreate, request: Request, db: Database = Depends(get_db),
                 settings: Settings = Depends(get_settings)):
    facility_name, service_name = body.facility_name, body.service_name

    # Canonicalise the service against the catalog (name or alias) when possible.
    service = find_service(db, service_name)
    if service:
        service_name = service["name"]

    if not body.is_synthetic and settings.enforce_claim_references:
        facility = db.facilities.find_one({"name": rx_exact(facility_name)}, {"_id": 0, "name": 1})
        if facility is None:
            raise HTTPException(422, f"Facility '{facility_name}' does not exist in the curated facilities collection.")
        if service is None:
            raise HTTPException(422, f"Service '{service_name}' does not exist in the services catalog.")
        facility_name = facility["name"]

    claim_type = body.claim_type
    if db.facility_service_claims.count_documents(
        {"facility_name": facility_name, "service_name": service_name, "claim_type": claim_type}, limit=1
    ):
        raise HTTPException(409, "A claim for this facility, service and claim_type already exists.")

    doc = {
        "claim_id": body.claim_id or f"claim_{uuid.uuid4().hex[:16]}",
        "facility_name": facility_name,
        "service_name": service_name,
        "claim_type": claim_type,
        "price_pkr": body.price_pkr,
        "text_value": body.text_value,
        "value_status": body.value_status,
        "source_url": str(body.source_url) if body.source_url else None,
        "collected_at": datetime.now(timezone.utc),
        "verification_status": body.verification_status,
        "is_synthetic": body.is_synthetic,
    }
    db.facility_service_claims.insert_one(doc)  # unique index on claim_id -> DuplicateKeyError -> 409
    log.info("claim created claim_id=%s synthetic=%s rid=%s", doc["claim_id"], doc["is_synthetic"],
             getattr(request.state, "request_id", None))
    doc.pop("_id", None)
    return serialize(doc)


@router.put("/{claim_id}", dependencies=[Depends(require_api_key)],
            summary="Update a claim (partial update, API key required)")
@router.patch("/{claim_id}", dependencies=[Depends(require_api_key)],
              summary="Update a claim (same as PUT, API key required)")
def update_claim(claim_id: ClaimId, body: ClaimUpdate, request: Request, db: Database = Depends(get_db)):
    coll = db.facility_service_claims
    existing = coll.find_one({"claim_id": claim_id}, NO_ID)
    if existing is None:
        raise HTTPException(404, f"No claim '{claim_id}'.")

    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(400, "No updatable fields were supplied.")
    if "source_url" in changes and changes["source_url"] is not None:
        changes["source_url"] = str(changes["source_url"])
    for field in ("service_name", "claim_type", "text_value", "value_status", "verification_status"):
        if field in changes and changes[field] is None:
            raise HTTPException(422, f"{field} cannot be null.")

    merged = {**existing, **changes}
    if merged.get("value_status") == "not_published" and merged.get("price_pkr") is not None:
        raise HTTPException(422, "price_pkr must be null when value_status is 'not_published'.")
    if existing.get("is_synthetic") and merged.get("verification_status") == "verified":
        raise HTTPException(422, "Synthetic records can never be marked 'verified'.")
    if "service_name" in changes:
        service = find_service(db, changes["service_name"])
        if service:
            changes["service_name"] = service["name"]
        elif not existing.get("is_synthetic"):
            raise HTTPException(422, f"Service '{changes['service_name']}' does not exist in the services catalog.")
    new_service = changes.get("service_name", existing["service_name"])
    new_type = changes.get("claim_type", existing["claim_type"])
    if coll.count_documents({"facility_name": existing["facility_name"], "service_name": new_service,
                             "claim_type": new_type, "claim_id": {"$ne": claim_id}}, limit=1):
        raise HTTPException(409, "Another claim with the same facility, service and claim_type already exists.")

    coll.update_one({"claim_id": claim_id}, {"$set": changes})  # DB validator still runs (code 121 -> 422)
    log.info("claim updated claim_id=%s fields=%s rid=%s", claim_id, sorted(changes),
             getattr(request.state, "request_id", None))
    return serialize(coll.find_one({"claim_id": claim_id}, NO_ID))


@router.delete("/{claim_id}", dependencies=[Depends(require_api_key)],
               summary="Delete a synthetic test claim (API key required)")
def delete_claim(claim_id: ClaimId, request: Request, db: Database = Depends(get_db)):
    coll = db.facility_service_claims
    existing = coll.find_one({"claim_id": claim_id}, {"_id": 0, "is_synthetic": 1})
    if existing is None:
        raise HTTPException(404, f"No claim '{claim_id}'.")
    if existing.get("is_synthetic") is not True:
        raise HTTPException(403, "Only synthetic test claims can be deleted through the API.")
    result = coll.delete_one({"claim_id": claim_id, "is_synthetic": True})  # targeted, never bulk
    log.info("claim deleted claim_id=%s rid=%s", claim_id, getattr(request.state, "request_id", None))
    return {"deleted": result.deleted_count == 1, "claim_id": claim_id}
