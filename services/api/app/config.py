"""
Module: config
Purpose: Application configuration loaded from environment variables
Part of: api-gateway
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_env: str = Field(default="development")
    app_name: str = Field(default="ElectroMart")
    app_version: str = Field(default="1.0.0")
    debug: bool = Field(default=False)

    # Database
    database_url: str = Field(...)
    database_url_sync: str = Field(...)
    db_echo: bool = Field(default=False)

    # Redis
    redis_url: str = Field(default="redis://localhost:6379/0")

    # MinIO
    minio_endpoint: str = Field(default="localhost:9000")
    minio_access_key: str = Field(default="")
    minio_secret_key: str = Field(default="")
    minio_secure: bool = Field(default=False)
    minio_bucket_components: str = Field(default="components")
    minio_bucket_manuals: str = Field(default="manuals")
    minio_bucket_payment_qr: str = Field(default="payment-qr")
    minio_bucket_backups: str = Field(default="backups")

    # Anthropic
    anthropic_api_key: str = Field(default="")
    claude_model_fast: str = Field(default="claude-haiku-4-5-20251001")
    claude_model_standard: str = Field(default="claude-sonnet-4-6")
    claude_model_powerful: str = Field(default="claude-opus-4-6")

    # GitHub App
    github_app_id: str = Field(default="")
    github_private_key_path: str = Field(default="/run/secrets/github_private_key.pem")
    github_installation_id: str = Field(default="")
    github_webhook_secret: str = Field(default="")
    github_org: str = Field(default="electromart-code")

    # Wokwi
    wokwi_api_key: str = Field(default="")

    # VietQR
    vietqr_client_id: str = Field(default="")
    vietqr_api_key: str = Field(default="")
    bank_name: str = Field(default="MB Bank")
    bank_bin: int = Field(default=970422)
    bank_account_number: str = Field(default="")
    bank_account_name: str = Field(default="")

    # JWT
    jwt_private_key_path: str = Field(default="/run/secrets/jwt_private_key.pem")
    jwt_public_key_path: str = Field(default="/run/secrets/jwt_public_key.pem")
    jwt_access_token_ttl: int = Field(default=28800)    # 8 hours
    jwt_refresh_token_ttl: int = Field(default=604800)  # 7 days

    # Email
    smtp_host: str = Field(default="")
    smtp_port: int = Field(default=587)
    smtp_user: str = Field(default="")
    smtp_password: str = Field(default="")
    smtp_from: str = Field(default="noreply@electromart.vn")
    smtp_from_name: str = Field(default="ElectroMart")

    # Tavily
    tavily_api_key: str = Field(default="")

    # Rate limiting
    rate_limit_order_create: int = Field(default=5)
    rate_limit_agent_chat: int = Field(default=20)
    rate_limit_shop_browse: int = Field(default=200)

    # Admin
    admin_initial_password: str = Field(default="")
    admin_allowed_ips: str = Field(default="127.0.0.1")

    # Cost controls
    claude_monthly_budget_usd: int = Field(default=200)
    alert_email: str = Field(default="admin@electromart.vn")

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"

    @property
    def cors_origins(self) -> list[str]:
        origins = [
            "https://electromart.vn",
            "https://www.electromart.vn",
            "https://admin.electromart.vn",
        ]
        if self.is_development:
            origins += ["http://localhost:3000", "http://localhost:3001"]
        return origins

    @property
    def admin_allowed_ip_list(self) -> list[str]:
        return [ip.strip() for ip in self.admin_allowed_ips.split(",")]


# Singleton — import this everywhere
settings = Settings()
