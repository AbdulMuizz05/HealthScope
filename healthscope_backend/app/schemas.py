"""Pydantic models: response envelope and facility-service claim payloads."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]

ValueStatus = Literal["as_published", "not_published"]
VerificationStatus = Literal["unverified", "verified", "parsed_from_official_source"]


class PageOut(BaseModel):
    """Standard paginated list envelope. Extra keys (e.g. `search`, `notice`) are passed through."""

    model_config = ConfigDict(extra="allow")

    items: list[dict[str, Any]]
    total: int
    page: int
    page_size: int
    pages: int
    has_next: bool
    notice: str | None = None


class ClaimCreate(BaseModel):
    """Body for POST /claims. Mirrors the facility_service_claims $jsonSchema validator (PDF section 9.1)."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_\-]{3,64}$",
        description="Unique id. Generated automatically when omitted.",
    )
    facility_name: Name
    service_name: Name
    claim_type: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[a-z_ ]{2,40}$")] = "offers"
    price_pkr: float | None = Field(default=None, ge=0.01, le=10_000_000, description="PKR, null if not published")
    text_value: ShortText = "Service offered by facility"
    value_status: ValueStatus | None = Field(
        default=None, description="Defaults to as_published when a price is given, otherwise not_published"
    )
    source_url: HttpUrl | None = None
    verification_status: VerificationStatus = "unverified"
    is_synthetic: bool = Field(
        default=True,
        description="Records created through the API default to synthetic test data. "
        "Set false only for genuinely sourced data.",
    )

    @model_validator(mode="after")
    def _consistency(self):
        if self.value_status is None:
            self.value_status = "as_published" if self.price_pkr is not None else "not_published"
        if self.value_status == "not_published" and self.price_pkr is not None:
            raise ValueError("price_pkr must be null when value_status is 'not_published'")
        if self.is_synthetic and self.verification_status == "verified":
            raise ValueError("synthetic records can never be marked 'verified'")
        return self


class ClaimUpdate(BaseModel):
    """Body for PUT/PATCH /claims/{claim_id}. Only the supplied fields are changed.

    Identity (claim_id, facility_name) and the is_synthetic flag are intentionally not editable.
    """

    model_config = ConfigDict(extra="forbid")

    service_name: Name | None = None
    claim_type: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[a-z_ ]{2,40}$")] | None = None
    price_pkr: float | None = Field(default=None, ge=0.01, le=10_000_000)
    text_value: ShortText | None = None
    value_status: ValueStatus | None = None
    source_url: HttpUrl | None = None
    verification_status: VerificationStatus | None = None
