"""Comprehensive Stage 1 security, JWT, multi-user isolation, MCP, rate limit, and migration tests."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
import httpx
import jwt
import pytest

from app.agents.intent_classifier import ExtractedEntities, IntentClassificationResult, IntentClassifier
from app.core.auth import SupabaseAuthClient, bind_request_auth_context, reset_request_auth_context
from app.core.config import Settings
from app.main import create_app
from app.models import CalendarEvent, ChatMessage, Conversation, Task
from app.repositories.container import create_local_repositories, create_repositories
from app.repositories.local_store import LocalJsonStore, LocalTaskRepository
from app.repositories.supabase_store import SupabaseRestClient
from app.services.audit_service import AuditService
from app.services.migration_service import LocalToCloudMigrator


SECRET = "stage1-test-jwt-secret-32-chars-minimum"
ISSUER = "https://example-project.supabase.co/auth/v1"
USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"


def _make_hs256_token(
    sub: str,
    *,
    exp_delta_minutes: int = 15,
    aud: str = "authenticated",
    iss: str = ISSUER,
    secret: str = SECRET,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "aud": aud,
        "iss": iss,
        "role": "authenticated",
        "email": f"{sub[:8]}@example.com",
        "iat": int(now.timestamp()),
        "nbf": int((now - timedelta(seconds=5)).timestamp()),
        "exp": int((now + timedelta(minutes=exp_delta_minutes)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def _auth_settings() -> Settings:
    return Settings(
        app_env="test",
        gemini_api_key="test-key",
        supabase_auth_required=True,
        supabase_jwt_secret=SECRET,
        supabase_jwt_issuer=ISSUER,
        supabase_jwt_audience="authenticated",
    )


def test_runtime_config_validation_fails_closed_in_production_and_cloud() -> None:
    with pytest.raises(ValueError, match="SUPABASE_AUTH_REQUIRED=true"):
        Settings(app_env="production", supabase_auth_required=False).validate_runtime_configuration()

    with pytest.raises(ValueError, match="SUPABASE_URL"):
        Settings(app_env="test", storage_backend="supabase").validate_runtime_configuration()

    with pytest.raises(ValueError, match="SUPABASE_JWT_SECRET"):
        Settings(app_env="test", supabase_auth_required=True).validate_runtime_configuration()


def test_jwt_rejects_expired_invalid_missing_exp_alg_none_wrong_iss_and_aud() -> None:
    app = create_app(_auth_settings())

    expired = _make_hs256_token(USER_A, exp_delta_minutes=-5)
    wrong_sig = _make_hs256_token(USER_A, secret="wrong-secret-0000000000000000000")
    wrong_iss = _make_hs256_token(USER_A, iss="https://evil.example.com/auth/v1")
    wrong_aud = _make_hs256_token(USER_A, aud="anon")
    missing_exp = jwt.encode(
        {"sub": USER_A, "aud": "authenticated", "iss": ISSUER}, SECRET, algorithm="HS256"
    )
    alg_none = jwt.encode(
        {"sub": USER_A, "aud": "authenticated", "iss": ISSUER, "exp": 9999999999},
        "",
        algorithm="none",
    )

    with TestClient(app) as client:
        for bad_token in (expired, wrong_sig, wrong_iss, wrong_aud, missing_exp, alg_none):
            res = client.get(
                "/api/tasks",
                headers={"Authorization": f"Bearer {bad_token}"},
            )
            assert res.status_code == 401

        # Anonymous access blocked across all private routes (including voice & mcp)
        for path in (
            "/api/tasks",
            "/api/calendar/events",
            "/api/assistant/conversations",
            "/api/voice/status",
            "/api/mcp/tools",
            "/api/auth/me",
            "/api/settings",
        ):
            assert client.get(path).status_code == 401

        assert client.post(
            "/api/voice/transcribe",
            files={"audio": ("cmd.wav", b"RIFF0000WAVEfmt ", "audio/wav")},
        ).status_code == 401

        # Health and public auth status remain accessible
        assert client.get("/api/health").status_code == 200
        status_res = client.get("/api/auth/status")
        assert status_res.status_code == 200
        assert status_res.json()["auth_required"] is True


def test_asymmetric_rs256_jwks_verification() -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    now = datetime.now(timezone.utc)
    rs_token = jwt.encode(
        {
            "sub": USER_A,
            "aud": "authenticated",
            "iss": ISSUER,
            "exp": int((now + timedelta(minutes=10)).timestamp()),
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-rsa-key-1"},
    )

    settings = Settings(
        app_env="test",
        supabase_auth_required=True,
        supabase_url="https://example-project.supabase.co",
        supabase_jwt_audience="authenticated",
    )
    app = create_app(settings)

    fake_jwk_client = SimpleNamespace(
        get_signing_key_from_jwt=lambda _tok: SimpleNamespace(key=public_key)
    )
    with patch("app.core.auth._get_jwk_client", return_value=fake_jwk_client):
        with TestClient(app) as client:
            res = client.get(
                "/api/auth/me", headers={"Authorization": f"Bearer {rs_token}"}
            )
            assert res.status_code == 200
            assert res.json()["user_id"] == USER_A


def test_two_user_isolation_across_tasks_calendar_conversations_and_mcp(monkeypatch) -> None:
    app = create_app(_auth_settings())
    tok_a = _make_hs256_token(USER_A)
    tok_b = _make_hs256_token(USER_B)
    hdr_a = {"Authorization": f"Bearer {tok_a}"}
    hdr_b = {"Authorization": f"Bearer {tok_b}"}

    # Enable deterministic intent-based MCP execution for voice/assistant without network calls
    def _fake_classify(self, message: str):
        return IntentClassificationResult(
            intent="TASK_AND_CALENDAR_EVENT",
            confidence=0.95,
            entities=ExtractedEntities(
                title="Finish Stage 1",
                date="2026-12-15",
                start_time="19:00",
                end_time="21:00",
                priority="high",
            ),
        )

    monkeypatch.setattr(IntentClassifier, "classify", _fake_classify)

    with TestClient(app) as client:
        # 1. User A creates a task directly and tries to spoof user_id in body (ignored!)
        t_res = client.post(
            "/api/tasks",
            headers=hdr_a,
            json={"title": "User A Secret Task", "user_id": USER_B},
        )
        assert t_res.status_code == 201
        task_a_id = t_res.json()["id"]
        assert app.state.repos.tasks.get(USER_A, task_a_id) is not None
        assert app.state.repos.tasks.get(USER_B, task_a_id) is None

        # User B cannot list, get, update, complete, or delete User A's task
        assert client.get("/api/tasks", headers=hdr_b).json()["total"] == 0
        assert client.get(f"/api/tasks/{task_a_id}", headers=hdr_b).status_code == 404
        assert client.put(f"/api/tasks/{task_a_id}", headers=hdr_b, json={"title": "Hack"}).status_code == 404
        assert client.post(f"/api/tasks/{task_a_id}/complete", headers=hdr_b).status_code == 404
        assert client.delete(f"/api/tasks/{task_a_id}", headers=hdr_b).status_code == 404

        # 2. User A creates a calendar event
        ev_res = client.post(
            "/api/calendar/events",
            headers=hdr_a,
            json={
                "title": "User A Meeting",
                "start_time": "2026-12-14T10:00:00+05:30",
                "end_time": "2026-12-14T11:00:00+05:30",
            },
        )
        assert ev_res.status_code == 201
        ev_a_id = ev_res.json()["event"]["id"]

        assert client.get("/api/calendar/events", headers=hdr_b).json()["total"] == 0
        assert client.put(f"/api/calendar/events/{ev_a_id}", headers=hdr_b, json={"title": "Hack"}).status_code == 404
        assert client.delete(f"/api/calendar/events/{ev_a_id}", headers=hdr_b).status_code == 404

        # 3. User A triggers linked Task + Calendar via Assistant + MCP
        mcp_chat = client.post(
            "/api/assistant/chat",
            headers=hdr_a,
            json={
                "message": "Create a Finish Stage 1 task and schedule two hours",
                "source": "voice",
                "idempotency_key": "stage1-link-key",
            },
        )
        assert mcp_chat.status_code == 200
        body = mcp_chat.json()
        assert body["task"]["linked_event_id"] == body["calendar_event"]["id"]
        assert body["calendar_event"]["linked_task_id"] == body["task"]["id"]
        assert app.state.repos.tasks.get(USER_A, body["task"]["id"]).user_id == USER_A
        assert app.state.repos.calendar.get(USER_A, body["calendar_event"]["id"]).user_id == USER_A
        conv_a_id = body["conversation_id"]

        # User B cannot see User A's MCP-created records or conversation
        assert client.get("/api/tasks", headers=hdr_b).json()["total"] == 0
        assert client.get("/api/calendar/events", headers=hdr_b).json()["total"] == 0
        assert client.get("/api/assistant/conversations", headers=hdr_b).json()["total"] == 0
        assert client.get(f"/api/assistant/conversations/{conv_a_id}", headers=hdr_b).status_code == 404


def test_supabase_rest_client_forwards_user_jwt_and_never_uses_service_role() -> None:
    captured_headers = []

    def _mock_handler(request: httpx.Request) -> httpx.Response:
        captured_headers.append(dict(request.headers))
        return httpx.Response(200, json=[])

    settings = Settings(
        app_env="test",
        storage_backend="supabase",
        supabase_auth_required=True,
        supabase_url="https://example-project.supabase.co",
        supabase_anon_key="anon-public-key-only",
        supabase_service_role_key="top-secret-service-role-must-not-leak",
        supabase_jwt_secret=SECRET,
    )
    repos = create_repositories(settings)
    assert isinstance(repos.tasks._client, SupabaseRestClient)

    # Without bound user JWT, fail closed with 401
    with pytest.raises(Exception):
        repos.tasks.list(USER_A)

    # With bound user JWT, verify Authorization uses user's JWT and apikey uses anon key
    original_client = httpx.Client
    transport = httpx.MockTransport(_mock_handler)

    def _patched_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    tokens = bind_request_auth_context(USER_A, "user-a-jwt-token")
    try:
        with patch("app.repositories.supabase_store.httpx.Client", side_effect=_patched_client):
            repos.tasks.list(USER_A)
    finally:
        reset_request_auth_context(tokens)

    assert len(captured_headers) == 1
    assert captured_headers[0]["apikey"] == "anon-public-key-only"
    assert captured_headers[0]["authorization"] == "Bearer user-a-jwt-token"
    assert "top-secret-service-role-must-not-leak" not in str(captured_headers[0])


def test_per_user_rate_limiting_isolates_user_a_from_user_b() -> None:
    settings = Settings(
        app_env="test",
        supabase_auth_required=True,
        supabase_jwt_secret=SECRET,
        supabase_jwt_issuer=ISSUER,
        rate_limit_enabled=True,
        rate_limit_ai_rpm=2,
    )
    app = create_app(settings)
    app.state.force_rate_limit_in_tests = True

    hdr_a = {"Authorization": f"Bearer {_make_hs256_token(USER_A)}"}
    hdr_b = {"Authorization": f"Bearer {_make_hs256_token(USER_B)}"}

    with TestClient(app) as client:
        assert client.get("/api/voice/status", headers=hdr_a).status_code == 200
        assert client.get("/api/voice/status", headers=hdr_a).status_code == 200
        blocked = client.get("/api/voice/status", headers=hdr_a)
        assert blocked.status_code == 429
        assert int(blocked.headers["retry-after"]) >= 1

        # User B on same localhost IP still succeeds independently
        assert client.get("/api/voice/status", headers=hdr_b).status_code == 200


def test_audit_log_redacts_secrets_and_auth_routes_proxy_gotrue() -> None:
    repos = create_local_repositories()
    audit = AuditService(repos.audit_logs)
    entry = audit.record(
        USER_A,
        action="auth.login",
        resource_type="session",
        metadata={
            "email": "user@example.com",
            "access_token": "secret-jwt",
            "refresh_token": "secret-refresh",
            "nested": {"password": "pw", "safe": "ok"},
        },
    )
    assert entry is not None
    assert entry["metadata"]["access_token"] == "[REDACTED]"
    assert entry["metadata"]["refresh_token"] == "[REDACTED]"
    assert entry["metadata"]["nested"]["password"] == "[REDACTED]"
    assert entry["metadata"]["nested"]["safe"] == "ok"

    def _gotrue_mock(request: httpx.Request) -> httpx.Response:
        if "/token" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "access_token": _make_hs256_token(USER_A),
                    "refresh_token": "rt-1234567890",
                    "expires_in": 900,
                    "expires_at": 1999999999,
                    "user": {
                        "id": USER_A,
                        "email": "usera@example.com",
                        "user_metadata": {"display_name": "Alice"},
                    },
                },
            )
        return httpx.Response(404, json={})

    settings = Settings(
        app_env="test",
        supabase_url="https://example-project.supabase.co",
        supabase_anon_key="anon-key",
        supabase_jwt_secret=SECRET,
    )
    client = SupabaseAuthClient(settings, http_client=httpx.Client(transport=httpx.MockTransport(_gotrue_mock)))
    login_res = client.login(email="usera@example.com", password="Password123!")
    assert login_res["user"]["display_name"] == "Alice"
    assert login_res["refresh_token"] == "rt-1234567890"


def test_local_to_cloud_migration_preserves_links_creates_backup_and_resumes(tmp_path: Path) -> None:
    local_file = tmp_path / "dev_store.json"
    store = LocalJsonStore(local_file)

    ev_id = "ev-1"
    task_id = "task-1"
    conv_id = "conv-1"
    store.save_item(
        "calendar_events",
        CalendarEvent(
            id=ev_id,
            user_id="local-user",
            title="Study Session",
            start_time="2026-12-15T19:00:00+05:30",
            end_time="2026-12-15T21:00:00+05:30",
            linked_task_id=task_id,
        ),
    )
    LocalTaskRepository(store).save(
        Task(
            id=task_id,
            user_id="local-user",
            title="Study Java",
            linked_event_id=ev_id,
        )
    )
    store.save_item(
        "conversations", Conversation(id=conv_id, user_id="local-user", title="History")
    )
    store.save_item(
        "messages",
        ChatMessage(
            id="msg-1",
            conversation_id=conv_id,
            user_id="local-user",
            role="user",
            content="Hello Voxa",
        ),
    )

    target_repos = create_local_repositories()
    migrator = LocalToCloudMigrator(local_store_path=local_file, target_repos=target_repos)

    first = migrator.migrate_user(source_user_id="local-user", target_user_id=USER_A)
    assert Path(first["backup_path"]).exists()
    assert first["tasks_migrated"] == 1
    assert first["events_migrated"] == 1
    assert first["links_restored"] == 1
    assert first["messages_migrated"] == 1

    # Verify target ownership & bilateral link integrity + local file untouched
    assert target_repos.tasks.get(USER_A, task_id).linked_event_id == ev_id
    assert target_repos.calendar.get(USER_A, ev_id).linked_task_id == task_id
    assert local_file.exists()

    # Re-running is idempotent and creates zero duplicates
    second = migrator.migrate_user(source_user_id="local-user", target_user_id=USER_A)
    assert second["tasks_migrated"] == 0
    assert second["tasks_skipped"] == 1
    assert second["events_migrated"] == 0
    assert second["events_skipped"] == 1


def test_repository_cross_user_guards_and_extra_column_deserialization() -> None:
    from fastapi import HTTPException
    from app.repositories.supabase_store import SupabaseConversationRepository

    # 1. LocalJsonStore rejects cross-user overwrite by shared ID
    store = LocalJsonStore()
    store.save_item("tasks", Task(id="shared-id", user_id=USER_A, title="Owner A"))
    with pytest.raises(PermissionError, match="Cross-user"):
        store.save_item("tasks", Task(id="shared-id", user_id=USER_B, title="Overwrite B"))

    # 2. SupabaseRestClient rejects cross-user filter/payload mismatch with 403
    client = SupabaseRestClient(
        "https://example-project.supabase.co",
        "anon-key",
        require_user_jwt=True,
        allow_static_bearer=False,
    )
    tokens = bind_request_auth_context(USER_A, "jwt-user-a")
    try:
        with pytest.raises(HTTPException) as exc_sel:
            client.select("tasks", {"user_id": USER_B})
        assert exc_sel.value.status_code == 403

        with pytest.raises(HTTPException) as exc_ups:
            client.upsert("tasks", {"id": "t-1", "user_id": USER_B, "title": "Tamper"})
        assert exc_ups.value.status_code == 403

        with pytest.raises(HTTPException) as exc_del:
            client.delete("tasks", {"user_id": USER_B})
        assert exc_del.value.status_code == 403

        # 3. _from_row safely ignores extra PostgreSQL columns across conversations/messages
        transport = httpx.MockTransport(
            lambda req: httpx.Response(
                200,
                json=[
                    {
                        "id": "conv-extra",
                        "user_id": USER_A,
                        "title": "Cloud Conv",
                        "extra_pg_col": "ignored",
                    }
                ],
            )
        )
        orig_client = httpx.Client
        with patch(
            "app.repositories.supabase_store.httpx.Client",
            side_effect=lambda *a, **kw: orig_client(*a, **{**kw, "transport": transport}),
        ):
            convs = SupabaseConversationRepository(client).list_conversations(USER_A)
        assert len(convs) == 1
        assert convs[0].id == "conv-extra"
    finally:
        reset_request_auth_context(tokens)


def test_auth_http_routes_signup_login_refresh_logout_and_me() -> None:
    tok_a = _make_hs256_token(USER_A)
    tok_a_refreshed = _make_hs256_token(USER_A, exp_delta_minutes=30)

    def _gotrue_transport(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/auth/v1/signup"):
            return httpx.Response(
                200,
                json={
                    "access_token": tok_a,
                    "refresh_token": "rt-signup-secret",
                    "expires_in": 900,
                    "expires_at": 1999999999,
                    "user": {"id": USER_A, "email": "alice@example.com", "user_metadata": {"display_name": "Alice"}},
                },
            )
        if "grant_type=password" in url:
            return httpx.Response(
                200,
                json={
                    "access_token": tok_a,
                    "refresh_token": "rt-login-secret",
                    "expires_in": 900,
                    "expires_at": 1999999999,
                    "user": {"id": USER_A, "email": "alice@example.com", "user_metadata": {"display_name": "Alice"}},
                },
            )
        if "grant_type=refresh_token" in url:
            return httpx.Response(
                200,
                json={
                    "access_token": tok_a_refreshed,
                    "refresh_token": "rt-rotated-secret",
                    "expires_in": 1800,
                    "expires_at": 2000000999,
                    "user": {"id": USER_A, "email": "alice@example.com", "user_metadata": {"display_name": "Alice"}},
                },
            )
        if url.endswith("/auth/v1/logout"):
            return httpx.Response(204)
        return httpx.Response(404, json={})

    settings = Settings(
        app_env="test",
        supabase_auth_required=True,
        supabase_url="https://example-project.supabase.co",
        supabase_anon_key="anon-key",
        supabase_jwt_secret=SECRET,
        supabase_jwt_issuer=ISSUER,
    )
    app = create_app(settings)
    orig_client = httpx.Client
    mock_transport = httpx.MockTransport(_gotrue_transport)

    with patch(
        "app.core.auth.httpx.Client",
        side_effect=lambda *a, **kw: orig_client(*a, **{**kw, "transport": mock_transport}),
    ):
        with TestClient(app) as client:
            s_res = client.post(
                "/api/auth/signup",
                json={"email": "alice@example.com", "password": "Password123!", "display_name": "Alice"},
            )
            assert s_res.status_code == 201
            assert s_res.json()["user"]["id"] == USER_A

            l_res = client.post(
                "/api/auth/login",
                json={"email": "alice@example.com", "password": "Password123!"},
            )
            assert l_res.status_code == 200
            assert l_res.json()["access_token"] == tok_a

            me_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok_a}"})
            assert me_res.status_code == 200
            assert me_res.json()["user_id"] == USER_A

            r_res = client.post("/api/auth/refresh", json={"refresh_token": "rt-login-secret"})
            assert r_res.status_code == 200
            assert r_res.json()["access_token"] == tok_a_refreshed

            lo_res = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {tok_a_refreshed}"})
            assert lo_res.status_code == 200
            assert lo_res.json()["logged_out"] is True

            # Verify audit logs captured lifecycle actions without leaking credentials
            logs = app.state.repos.audit_logs.list_logs(USER_A)
            actions = {entry["action"] for entry in logs}
            assert {"auth.signup", "auth.login", "auth.logout"}.issubset(actions)
            assert "Password123!" not in str(logs)
            assert "rt-login-secret" not in str(logs)


def test_async_route_deps_propagate_user_jwt_to_supabase_rest_client() -> None:
    tok_a = _make_hs256_token(USER_A)
    seen_auth_headers = []
    seen_audit_prefers = []

    def _http_mock(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/auth/v1/logout" in url:
            return httpx.Response(204)
        seen_auth_headers.append(request.headers.get("authorization"))
        if "/audit_logs" in url:
            seen_audit_prefers.append(request.headers.get("prefer"))
            return httpx.Response(201, json=[{"id": "aud-1"}])
        return httpx.Response(200, json=[])

    settings = Settings(
        app_env="test",
        storage_backend="supabase",
        supabase_auth_required=True,
        supabase_url="https://example-project.supabase.co",
        supabase_anon_key="anon-key",
        supabase_jwt_secret=SECRET,
        supabase_jwt_issuer=ISSUER,
    )
    app = create_app(settings)
    orig_client = httpx.Client
    mock_transport = httpx.MockTransport(_http_mock)

    with patch(
        "httpx.Client",
        side_effect=lambda *a, **kw: orig_client(*a, **{**kw, "transport": mock_transport}),
    ):
        with TestClient(app) as client:
            dash = client.get("/api/dashboard/summary", headers={"Authorization": f"Bearer {tok_a}"})
            assert dash.status_code == 200
            conv = client.get("/api/assistant/conversations", headers={"Authorization": f"Bearer {tok_a}"})
            assert conv.status_code == 200
            lo = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {tok_a}"})
            assert lo.status_code == 200

    assert len(seen_auth_headers) >= 2
    assert all(h == f"Bearer {tok_a}" for h in seen_auth_headers)
    assert seen_audit_prefers == ["return=representation"]


