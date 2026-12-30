from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

_DB = "postgresql+asyncpg://{}@localhost:5434/soonsign"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SS_", env_file=".env", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    database_url: str = _DB.format("soonsign_app:soonsign_app")
    console_database_url: str = _DB.format("soonsign_console:soonsign_console")
    migrations_database_url: str = _DB.format("owner:owner")
    platform_domain: str = "soonsign.ci"
    link_origin: str = ""  # emailed/shared links; empty: https://{slug}.{platform_domain}. Local tests: http://{slug}.localhost:3000
    jwt_secret: str = "dev-secret-change-me"
    storage_backend: Literal["local", "s3"] = "local"
    storage_dir: Path = Path("var/storage")
    s3_endpoint: str = ""
    s3_bucket: str = ""
    s3_key: str = ""
    s3_secret: str = ""
    mail_backend: Literal["console", "resend"] = "console"
    resend_api_key: str = ""
    seal_p12_path: Path = Path("var/dev-seal.p12")  # dev: python scripts/make_dev_seal.py
    seal_p12_password: str = "dev-seal-password"
    max_upload_mb: int = 25
    default_retention_years: int = 10
    trash_days: int = 30
    otp_ttl_minutes: int = 10
    otp_max_attempts: int = 5
    session_hours: int = 12
    ops_email: str = ""  # integrity alerts of the daily job; empty: logged only
