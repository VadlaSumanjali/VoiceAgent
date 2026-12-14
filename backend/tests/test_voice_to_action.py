"""Comprehensive Voice-to-Action automated tests (Groups A through F)."""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
import anyio
from fastapi.testclient import TestClient

from app.agents.intent_classifier import (
    ExtractedEntities,
    IntentClassificationResult,
    get_kolkata_tz,
    resolve_relative_date,
)
from app.core.config import Settings
from app.main import create_app
from app.repositories.container import create_repositories


class _FixedClassifier:
    """Deterministic intent classifier stand-in for offline/failure-mode testing."""

    def __init__(self, result: Optional[IntentClassificationResult] = None, exc: Optional[Exception] = None) -> None:
        self._result = result
        self._exc = exc

    def classify(self, message: str) -> IntentClassificationResult:
        if self._exc:
            raise self._exc
        assert self._result is not None
        return self._result


def test_group_b_relative_date_resolution_asia_kolkata() -> None:
    tz = get_kolkata_tz()
    # Saturday, 2026-12-12 10:30 IST
    fixed_now = datetime(2026, 12, 12, 10, 30, tzinfo=tz)
    assert resolve_relative_date("today", fixed_now) == "2026-12-12"
    assert resolve_relative_date("tomorrow", fixed_now) == "2026-12-13"
    assert resolve_relative_date("day after tomorrow", fixed_now) == "2026-12-14"
    assert resolve_relative_date("in two days", fixed_now) == "2026-12-14"
    assert resolve_relative_date("next Monday", fixed_now) == "2026-12-14"
    assert resolve_relative_date("this Friday", fixed_now) == "2026-12-18"


def test_group_c_calendar_mcp_conflict_prevents_overwrite() -> None:
    app = create_app(Settings(app_env="test"))
    mcp_client = app.state.services.mcp_client

    async def _run() -> None:
        await mcp_client.discover_tools()
        first = await mcp_client.call_tool(
            "create_event",
            {
                "title": "Team Sync",
                "start_time": "2026-12-13T10:00:00+05:30",
                "end_time": "2026-12-13T11:00:00+05:30",
            },
            user_id="u1",
        )
        assert first["ok"] is True
        assert first["result"]["created"] is True

        overlap = await mcp_client.call_tool(
            "create_event",
            {
                "title": "Conflicting Call",
                "start_time": "2026-12-13T10:30:00+05:30",
                "end_time": "2026-12-13T11:30:00+05:30",
            },
            user_id="u1",
        )
        assert overlap["ok"] is True
        assert overlap["result"]["created"] is False
        assert overlap["result"]["conflict_detected"] is True
        assert len(overlap["result"]["conflicts"]) == 1

        events = app.state.services.calendar.list_events("u1")
        assert len(events) == 1
        assert events[0]["title"] == "Team Sync"

    anyio.run(_run)


def test_group_d_linked_task_and_calendar_with_idempotency() -> None:
    tz = get_kolkata_tz()
    fixed_now = lambda: datetime(2026, 12, 12, 10, 0, tzinfo=tz)
    app = create_app(Settings(app_env="test", gemini_api_key="test-key"))
    app.state.services.agent._clock = fixed_now
    app.state.services.agent._classifier = _FixedClassifier(
        IntentClassificationResult(
            intent="TASK_AND_CALENDAR_EVENT",
            entities=ExtractedEntities(
                title="Finish my project",
                date="2026-12-13",
                start_time="19:00",
                end_time="21:00",
                duration_minutes=120,
                priority="high",
                category="work",
            ),
            confidence=0.96,
            requires_clarification=False,
        )
    )

    with TestClient(app) as client:
        payload = {
            "message": "Create a task to finish my project and schedule two hours tomorrow at 7 PM to work on it.",
            "source": "voice",
            "idempotency_key": "voice-utterance-001",
        }
        r1 = client.post("/api/assistant/chat", json=payload)
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["task"] is not None
        assert d1["calendar_event"] is not None
        assert d1["partial_failure"] is False
        assert d1["task"]["linked_event_id"] == d1["calendar_event"]["id"]
        assert d1["calendar_event"]["linked_task_id"] == d1["task"]["id"]
        assert "created successfully" in d1["voice_confirmation"].lower()

        # Idempotent replay must NOT create duplicates
        r2 = client.post("/api/assistant/chat", json=payload)
        assert r2.status_code == 200
        assert r2.json().get("idempotent_replay") is True

        tasks = client.get("/api/tasks").json()["items"]
        events = client.get("/api/calendar/events").json()["items"]
        assert len(tasks) == 1
        assert len(events) == 1


def test_group_e_conversation_persistence_across_restart_and_recovery(tmp_path: Path) -> None:
    store_file = tmp_path / "restart_store.json"
    settings = Settings(app_env="development", gemini_api_key="")

    app1 = create_app(settings, repos=create_repositories(settings, local_storage_path=store_file))
    with TestClient(app1) as c1:
        conv = c1.post("/api/assistant/conversations", json={"title": "Session 1"}).json()
        cid = conv["id"]
        r1 = c1.post("/api/assistant/chat", json={"message": "First message", "conversation_id": cid})
        assert r1.status_code == 200
        r2 = c1.post("/api/assistant/chat", json={"message": "Follow-up message", "conversation_id": cid})
        assert r2.status_code == 200

    # Simulate restart with fresh FastAPI app reading persisted store
    app2 = create_app(settings, repos=create_repositories(settings, local_storage_path=store_file))
    with TestClient(app2) as c2:
        restored = c2.get(f"/api/assistant/conversations/{cid}")
        assert restored.status_code == 200
        msgs = restored.json()["messages"]
        assert any(m["content"] == "First message" for m in msgs)
        assert any(m["content"] == "Follow-up message" for m in msgs)

        # Delete conversation, then send message with stale ID -> recovers gracefully
        assert c2.delete(f"/api/assistant/conversations/{cid}").status_code == 204
        recovered = c2.post("/api/assistant/chat", json={"message": "After delete", "conversation_id": cid})
        assert recovered.status_code == 200
        rec_json = recovered.json()
        assert rec_json["conversation_recovered"] is True
        assert rec_json["conversation_id"] != cid


def test_group_f_failures_timeout_repo_mcp_and_partial_success() -> None:
    app = create_app(Settings(app_env="test", gemini_api_key="test-key"))

    # 1. Classifier timeout -> HTTP 504
    app.state.services.agent._classifier = _FixedClassifier(exc=TimeoutError("Gemini timeout"))
    with TestClient(app) as client:
        r_timeout = client.post("/api/assistant/chat", json={"message": "Remind me tomorrow"})
        assert r_timeout.status_code == 504

    # 2. Task repository failure -> no calendar event created, honest failure
    app.state.services.agent._classifier = _FixedClassifier(
        IntentClassificationResult(
            intent="TASK_AND_CALENDAR_EVENT",
            entities=ExtractedEntities(
                title="Deploy app",
                date="2026-12-13",
                start_time="19:00",
                duration_minutes=60,
            ),
            confidence=0.95,
        )
    )
    orig_task_save = app.state.repos.tasks.save

    def _broken_task_save(_task):
        raise RuntimeError("Disk write failure")

    app.state.repos.tasks.save = _broken_task_save
    with TestClient(app) as client:
        r_task_fail = client.post("/api/assistant/chat", json={"message": "Create task and schedule"})
        assert r_task_fail.status_code == 200
        d = r_task_fail.json()
        assert d["task"] is None
        assert d["calendar_event"] is None
        assert "couldn't create" in d["assistant_message"]["content"].lower()
    app.state.repos.tasks.save = orig_task_save

    # 3. Calendar conflict during TASK_AND_CALENDAR_EVENT -> partial_failure=True
    with TestClient(app) as client:
        client.post(
            "/api/calendar/events",
            json={
                "title": "Existing Block",
                "start_time": "2026-12-13T19:00:00+05:30",
                "end_time": "2026-12-13T20:00:00+05:30",
            },
        )
        r_partial = client.post(
            "/api/assistant/chat",
            json={"message": "Create Deploy app task and schedule tomorrow at 7 PM"},
        )
        assert r_partial.status_code == 200
        p = r_partial.json()
        assert p["task"] is not None
        assert p["calendar_event"] is None
        assert p["partial_failure"] is True
        assert p["conflict_detected"] is True
        assert "conflict" in p["voice_confirmation"].lower()

    # 4. Calendar repository failure during TASK_AND_CALENDAR_EVENT -> partial_failure=True
    orig_cal_save = app.state.repos.calendar.save

    def _broken_cal_save(_ev):
        raise RuntimeError("Calendar DB unavailable")

    app.state.repos.calendar.save = _broken_cal_save
    app.state.services.agent._classifier = _FixedClassifier(
        IntentClassificationResult(
            intent="TASK_AND_CALENDAR_EVENT",
            entities=ExtractedEntities(
                title="Write tests",
                date="2026-12-14",
                start_time="15:00",
                duration_minutes=60,
            ),
            confidence=0.95,
        )
    )
    with TestClient(app) as client:
        r_cal_fail = client.post("/api/assistant/chat", json={"message": "Task and event"})
        assert r_cal_fail.status_code == 200
        cf = r_cal_fail.json()
        assert cf["task"] is not None
        assert cf["calendar_event"] is None
        assert cf["partial_failure"] is True
    app.state.repos.calendar.save = orig_cal_save


def test_audit_corrupted_json_recovers_from_backup(tmp_path: Path) -> None:
    store_file = tmp_path / "dev_store.json"
    settings = Settings(app_env="development", gemini_api_key="")
    repos1 = create_repositories(settings, local_storage_path=store_file)
    app1 = create_app(settings, repos=repos1)
    with TestClient(app1) as c1:
        assert c1.post("/api/tasks", json={"title": "Keep backup safe"}).status_code == 201
        assert c1.post("/api/tasks", json={"title": "Second save updates bak"}).status_code == 201

    assert store_file.with_name("dev_store.json.bak").exists()
    # Corrupt primary JSON file intentionally
    store_file.write_text("{corrupt-json", encoding="utf-8")

    repos2 = create_repositories(settings, local_storage_path=store_file)
    app2 = create_app(settings, repos=repos2)
    with TestClient(app2) as c2:
        titles = [t["title"] for t in c2.get("/api/tasks").json()["items"]]
        assert "Keep backup safe" in titles
        corrupt_copies = list(tmp_path.glob("dev_store.corrupt.*.json"))
        assert len(corrupt_copies) == 1


def test_audit_duplicate_spoken_command_suppressed_with_different_keys() -> None:
    app = create_app(Settings(app_env="test", gemini_api_key="test-key"))
    app.state.services.agent._classifier = _FixedClassifier(
        IntentClassificationResult(
            intent="TASK",
            entities=ExtractedEntities(title="Study Java", date="2026-12-14", priority="medium"),
            confidence=0.95,
        )
    )
    with TestClient(app) as client:
        r1 = client.post(
            "/api/assistant/chat",
            json={"message": "Remind me to study Java tomorrow", "source": "voice", "idempotency_key": "k1"},
        )
        assert r1.status_code == 200
        r2 = client.post(
            "/api/assistant/chat",
            json={"message": "Remind me to study Java tomorrow.", "source": "voice", "idempotency_key": "k2"},
        )
        assert r2.status_code == 200
        assert r2.json().get("duplicate_suppressed") is True
        assert len(client.get("/api/tasks").json()["items"]) == 1


def test_audit_retry_helper_retries_only_transient_errors() -> None:
    from app.core.retry import call_with_exponential_backoff

    attempts = {"transient": 0, "quota": 0}

    def _flaky():
        attempts["transient"] += 1
        if attempts["transient"] < 3:
            raise RuntimeError("503 Service Unavailable")
        return "ok"

    assert call_with_exponential_backoff(_flaky, max_attempts=3, base_delay_s=0.01) == "ok"
    assert attempts["transient"] == 3

    def _rate_limited():
        attempts["quota"] += 1
        raise RuntimeError("429 RESOURCE_EXHAUSTED")

    try:
        call_with_exponential_backoff(_rate_limited, max_attempts=3, base_delay_s=0.01)
        assert False, "Expected 429 not to be retried"
    except RuntimeError:
        assert attempts["quota"] == 1
