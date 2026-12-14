"""Phase 7 & 8 tests for Supabase JWT auth, repository factory, and external integrations."""

from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
import jwt
import pytest

from app.core.config import Settings
from app.main import create_app
from app.repositories.container import create_repositories


def test_supabase_repository_requires_credentials() -> None:
    settings = Settings(app_env="test", storage_backend="supabase")
    with pytest.raises(ValueError, match="SUPABASE_URL"):
        create_repositories(settings)


def test_supabase_jwt_auth_enforces_user_isolation() -> None:
    secret = "test-jwt-secret-32-chars-minimum-length"
    settings = Settings(
        app_env="test",
        supabase_auth_required=True,
        supabase_jwt_secret=secret,
    )
    app = create_app(settings)

    exp = int((datetime.now(timezone.utc) + timedelta(minutes=15)).timestamp())
    token_u1 = jwt.encode(
        {"sub": "user-1", "aud": "authenticated", "exp": exp}, secret, algorithm="HS256"
    )
    token_u2 = jwt.encode(
        {"sub": "user-2", "aud": "authenticated", "exp": exp}, secret, algorithm="HS256"
    )

    with TestClient(app) as client:
        unauth = client.get("/api/tasks")
        assert unauth.status_code == 401

        create_u1 = client.post(
            "/api/tasks",
            headers={"Authorization": f"Bearer {token_u1}"},
            json={"title": "User 1 Private Task"},
        )
        assert create_u1.status_code == 201

        list_u1 = client.get(
            "/api/tasks", headers={"Authorization": f"Bearer {token_u1}"}
        )
        list_u2 = client.get(
            "/api/tasks", headers={"Authorization": f"Bearer {token_u2}"}
        )
        assert list_u1.json()["total"] == 1
        assert list_u2.json()["total"] == 0


def test_integrations_status_and_unconfigured_oauth_honest_errors() -> None:
    app = create_app(Settings(app_env="test"))
    with TestClient(app) as client:
        res = client.get("/api/integrations")
        assert res.status_code == 200
        providers = {i["provider"]: i for i in res.json()["integrations"]}
        assert providers["google"]["connected"] is False
        assert providers["google"]["credentials_configured"] is False
        assert providers["whatsapp"]["connected"] is False
        assert providers["desktop_notifications"]["connected"] is True

        auth_res = client.get("/api/integrations/google/auth-url")
        assert auth_res.status_code == 503
