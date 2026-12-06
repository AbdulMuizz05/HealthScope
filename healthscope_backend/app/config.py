"""Application settings, loaded from environment variables / a local .env file."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 20

# Attribution required by the ODbL licence of the OpenStreetMap data (PDF section 4).
OSM_ATTRIBUTION = "© OpenStreetMap contributors (ODbL)"

SYNTHETIC_NOTICE = (
    "This response contains synthetic demo/test records (is_synthetic=true). "
    "They must not be presented as verified, real-world DRAP data."
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- MongoDB -----------------------------------------------------------
    mongodb_uri: str = ""
    db_name: str = "medicine_real"          # primary database (PDF: medicine_real)
    osm_db_name: str = "healthscope"        # supporting database (301 OSM facilities)
    query_timeout_ms: int = 10_000          # applied to every operation (client-wide timeoutMS)

    # --- App ---------------------------------------------------------------
    app_env: str = "development"            # development | production
    debug: bool = False                     # when true, DB validation details are returned
    enable_docs: bool = True                # Swagger UI at /docs, ReDoc at /redoc
    log_level: str = "INFO"

    # --- Security ----------------------------------------------------------
    api_key: str | None = None              # required (X-API-Key) for POST/PUT/PATCH/DELETE
    cors_origins: str = "http://localhost:5173,http://localhost:3000"
    trusted_hosts: str = ""                 # comma separated; empty = allow any Host header
    trust_proxy_headers: bool = False       # honour X-Forwarded-For for rate limiting
    rate_limit_per_minute: int = 120        # per IP, read requests (0 disables)
    write_rate_limit_per_minute: int = 20   # per IP, write requests (0 disables)
    max_body_bytes: int = 65_536            # reject larger request bodies with 413

    # --- Data explorer (auto-serves every collection, read-only) ------------
    explorer_enabled: bool = True
    explorer_hidden_collections: str = "lab_crud_practice,lab_transaction_practice,lab_transaction_practice_locks"  # comma separated

    # --- Business rules ----------------------------------------------------
    # Non-synthetic claims must reference an existing facility and service by name
    # (the schema stores names, not ids - PDF section 14.3).
    enforce_claim_references: bool = True

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def trusted_host_list(self) -> list[str]:
        return [h.strip() for h in self.trusted_hosts.split(",") if h.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
