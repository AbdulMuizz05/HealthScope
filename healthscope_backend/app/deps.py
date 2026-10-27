"""Shared dependencies and typed path parameters."""

import secrets
from typing import Annotated

from fastapi import Depends, HTTPException, Path
from fastapi.security import APIKeyHeader

from .config import Settings, get_settings

RegNo = Annotated[
    str,
    Path(
        pattern=r"^[A-Za-z0-9._\- ]{1,40}$",
        description="Product registration number (string - keep leading zeros), e.g. 053882",
    ),
]
CompanyId = Annotated[
    str,
    Path(pattern=r"^[A-Za-z0-9_\-]{1,64}$", description="Company id, e.g. company_e6832d046185a7d4"),
]
ClaimId = Annotated[
    str,
    Path(pattern=r"^[A-Za-z0-9_\-]{1,64}$", description="Claim id, e.g. claim_example_001"),
]

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False, description="Required for write operations")


def require_api_key(
    provided: str | None = Depends(_api_key_header),
    settings: Settings = Depends(get_settings),
) -> None:
    """Protects every write endpoint. Constant-time comparison; writes are disabled if no key is configured."""
    if not settings.api_key:
        raise HTTPException(503, "Write operations are disabled: API_KEY is not configured on the server.")
    if not provided or not secrets.compare_digest(provided.encode(), settings.api_key.encode()):
        raise HTTPException(
            401,
            "Missing or invalid API key. Send it in the X-API-Key header.",
            headers={"WWW-Authenticate": "ApiKey"},
        )
