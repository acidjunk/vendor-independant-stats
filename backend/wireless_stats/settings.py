"""Configuration from the environment or backend/.env. Secrets never go in the repo."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    thingsdb_host: str = "localhost"
    thingsdb_port: int = 9200
    thingsdb_user: str = "admin"
    thingsdb_password: str = "pass"
    thingsdb_collection: str = "wireless"

    config_path: Path = BACKEND_DIR.parent / "config"  # every *.yaml with `locations:`
    interval_s: int = 900
    raw_retention_days: int = 2
    sample_retention_days: int = 7

    # Live pull. A source is active when its credentials are set.
    pull_interval_s: int = 0  # 0 = scheduler off, use POST /pull/{source}
    aruba_tenants: str = ""  # comma separated MSP tenant names; empty = all tenants
    aruba_msp_client_id: str = ""  # read by aruba-client itself (ARUBA_MSP_*)
    aruba_uxi_client_id: str = ""  # read by aruba-client itself (ARUBA_UXI_*)
    mist_api_url: str = "https://api.eu.mist.com"
    mist_api_token: str = ""
    mist_org_ids: str = ""
    owgw_url: str = ""
    owgw_token: str = ""
    owgw_serials: str = ""
    orb_local_urls: str = ""  # comma separated, e.g. http://10.0.0.5:7080

    cors_origins: str = "http://localhost:3000"


settings = Settings()


def csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def export_aruba_env() -> None:
    """aruba-client reads ARUBA_* from the process environment only, not from .env."""
    import os

    env_file = BACKEND_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key.startswith("ARUBA_") and key not in os.environ:
            os.environ[key] = value.strip().strip('"').strip("'")
