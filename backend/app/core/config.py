"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import List, Literal
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="Voxa")
    app_env: str = Field(default="development")
    app_version: str = Field(default="0.1.0")
    api_host: str = Field(default="127.0.0.1")
    api_port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = Field(default="INFO")

    cors_origins_raw: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,app://voxa,app://personal-ai-assistant",
        validation_alias="CORS_ORIGINS",
    )

    # AI configuration
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-3.5-flash-lite")

    # Storage & Supabase (Stage 1 Cloud Foundation)
    storage_backend: Literal["local", "supabase"] = Field(default="local")
    local_storage_path: str = Field(default="")
    supabase_url: str = Field(default="")
    supabase_anon_key: str = Field(default="")
    supabase_service_role_key: str = Field(default="")
    supabase_jwt_secret: str = Field(default="")
    supabase_jwt_issuer: str = Field(default="")
    supabase_jwt_audience: str = Field(default="authenticated")
    supabase_jwks_url: str = Field(default="")
    supabase_allowed_algorithms_raw: str = Field(
        default="RS256,ES256,HS256",
        validation_alias="SUPABASE_ALLOWED_ALGORITHMS",
    )
    supabase_auth_required: bool = Field(default=False)

    # Rate Limiting (per authenticated user / IP for anonymous auth endpoints)
    rate_limit_enabled: bool = Field(default=True)
    rate_limit_ai_rpm: int = Field(default=30, ge=1, le=1000)
    rate_limit_auth_rpm: int = Field(default=20, ge=1, le=1000)

    # External OAuth & Integrations
    google_client_id: str = Field(default="")
    google_client_secret: str = Field(default="")
    google_redirect_uri: str = Field(
        default="http://127.0.0.1:8000/api/integrations/google/callback"
    )
    whatsapp_access_token: str = Field(default="")
    whatsapp_phone_number_id: str = Field(default="")

    @property
    def cors_origins(self) -> List[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [
            origin.strip()
            for origin in self.cors_origins_raw.split(",")
            if origin.strip()
        ]

    @property
    def supabase_allowed_algorithms(self) -> List[str]:
        """Parse allowed JWT signing algorithms without permitting 'none'."""
        allowed = {"HS256", "RS256", "ES256"}
        parsed = [
            alg.strip().upper()
            for alg in self.supabase_allowed_algorithms_raw.split(",")
            if alg.strip().upper() in allowed
        ]
        return parsed or ["RS256", "ES256", "HS256"]

    @property
    def effective_supabase_issuer(self) -> str:
        """Return configured issuer or derive standard Supabase Auth v1 issuer."""
        if self.supabase_jwt_issuer.strip():
            return self.supabase_jwt_issuer.strip().rstrip("/")
        if self.supabase_url.strip():
            return f"{self.supabase_url.strip().rstrip('/')}/auth/v1"
        return ""

    @property
    def effective_supabase_jwks_url(self) -> str:
        """Return configured JWKS URL or derive standard Supabase Auth JWKS URL."""
        if self.supabase_jwks_url.strip():
            return self.supabase_jwks_url.strip()
        if self.supabase_url.strip():
            return f"{self.supabase_url.strip().rstrip('/')}/auth/v1/.well-known/jwks.json"
        return ""

    def validate_runtime_configuration(self) -> None:
        """Fail fast on invalid cloud/auth settings while preserving offline local mode."""
        if self.app_env.lower() == "production" and not self.supabase_auth_required:
            raise ValueError(
                "Production environment requires SUPABASE_AUTH_REQUIRED=true."
            )
        if self.storage_backend == "supabase":
            if not self.supabase_url.strip():
                raise ValueError("SUPABASE_URL is required when STORAGE_BACKEND=supabase.")
            if not (self.supabase_anon_key.strip() or self.supabase_service_role_key.strip()):
                raise ValueError(
                    "SUPABASE_ANON_KEY is required when STORAGE_BACKEND=supabase."
                )
        if self.supabase_auth_required:
            if not (self.supabase_jwt_secret.strip() or self.effective_supabase_jwks_url):
                raise ValueError(
                    "SUPABASE_AUTH_REQUIRED=true requires SUPABASE_JWT_SECRET or SUPABASE_URL/SUPABASE_JWKS_URL."
                )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
