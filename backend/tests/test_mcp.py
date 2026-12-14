"""Phase 5 & 6 MCP discovery, tool execution, and Gemini tool declaration tests."""

from datetime import datetime, timedelta, timezone
import anyio
from fastapi.testclient import TestClient

from app.agents.gemini_agent import _to_gemini_tool_declarations
from app.core.config import Settings
from app.main import create_app


def test_mcp_discovers_all_7_servers_and_tools() -> None:
    app = create_app(Settings(app_env="test"))
    with TestClient(app) as client:
        res = client.get("/api/mcp/tools")

    assert res.status_code == 200
    payload = res.json()
    assert set(payload["servers"]) == {
        "task-mcp-server",
        "calendar-mcp-server",
        "habit-mcp-server",
        "fitness-mcp-server",
        "nutrition-mcp-server",
        "notification-mcp-server",
        "email-mcp-server",
    }
    tool_names = {t["name"] for t in payload["tools"]}
    for expected in (
        "create_task",
        "get_tasks",
        "complete_task",
        "create_event",
        "check_calendar_conflicts",
        "create_habit",
        "complete_habit",
        "get_habit_streak",
        "create_workout",
        "log_exercise",
        "log_meal",
        "log_water_intake",
        "create_notification",
        "draft_email",
        "send_email",
    ):
        assert expected in tool_names

    # Verify user_id is stripped from AI-facing schemas
    for t in payload["tools"]:
        assert "user_id" not in (t["input_schema"].get("properties") or {})


def test_mcp_tool_execution_across_all_servers_and_gemini_declarations() -> None:
    app = create_app(Settings(app_env="test"))
    mcp_client = app.state.services.mcp_client

    async def _run() -> None:
        discovered = await mcp_client.discover_tools()
        gemini_tools = _to_gemini_tool_declarations(discovered)
        assert len(gemini_tools) == 1
        assert len(gemini_tools[0].function_declarations) == len(discovered)

        # Task MCP
        t_res = await mcp_client.call_tool(
            "create_task", {"title": "Study Java", "priority": "high"}, user_id="u1"
        )
        assert t_res["ok"] is True
        task_id = t_res["result"]["id"]
        c_res = await mcp_client.call_tool(
            "complete_task", {"task_id": task_id}, user_id="u1"
        )
        assert c_res["ok"] is True
        assert c_res["result"]["status"] == "completed"

        # Calendar MCP
        start = datetime.now(timezone.utc) + timedelta(days=1)
        end = start + timedelta(hours=1)
        ev_res = await mcp_client.call_tool(
            "create_event",
            {
                "title": "Design Sync",
                "start_time": start.isoformat(),
                "end_time": end.isoformat(),
            },
            user_id="u1",
        )
        assert ev_res["ok"] is True
        conf = await mcp_client.call_tool(
            "check_calendar_conflicts",
            {"start_time": start.isoformat(), "end_time": end.isoformat()},
            user_id="u1",
        )
        assert conf["result"]["has_conflicts"] is True

        # Habit MCP
        h_res = await mcp_client.call_tool(
            "create_habit", {"title": "Read 30 mins"}, user_id="u1"
        )
        hid = h_res["result"]["id"]
        hc = await mcp_client.call_tool(
            "complete_habit", {"habit_id": hid}, user_id="u1"
        )
        assert hc["result"]["current_streak"] == 1

        # Fitness & Nutrition MCP
        w_res = await mcp_client.call_tool(
            "create_workout", {"title": "Run", "duration_minutes": 30}, user_id="u1"
        )
        assert w_res["ok"] is True
        water = await mcp_client.call_tool(
            "log_water_intake", {"amount_ml": 500}, user_id="u1"
        )
        assert water["result"]["amount_ml"] == 500

        # Notification & Email approval MCP
        notif = await mcp_client.call_tool(
            "create_notification",
            {"title": "Reminder", "message": "Drink water"},
            user_id="u1",
        )
        assert notif["result"]["status"] == "delivered"

        email_send = await mcp_client.call_tool(
            "send_email",
            {
                "recipient": "manager@example.com",
                "subject": "Status",
                "body": "Phase 6 tested.",
            },
            user_id="u1",
        )
        assert email_send["ok"] is True
        assert email_send["result"]["status"] == "approval_required"

    anyio.run(_run)


def test_gemini_agent_orchestrator_handles_missing_api_key_cleanly() -> None:
    app = create_app(Settings(app_env="test", gemini_api_key=""))
    with TestClient(app) as client:
        res = client.post(
            "/api/assistant/chat",
            json={"message": "Create a task to study Java at 7 PM"},
        )
    assert res.status_code == 200
    payload = res.json()
    assert "GEMINI_API_KEY" in payload["assistant_message"]["content"]
    assert payload["tool_calls"] == []


def test_mcp_create_task_due_time_and_failure_handling() -> None:
    app = create_app(Settings(app_env="test"))
    mcp_client = app.state.services.mcp_client

    async def _run() -> None:
        await mcp_client.discover_tools()
        ok_res = await mcp_client.call_tool(
            "create_task",
            {
                "title": "Call friend",
                "due_date": "2026-12-12",
                "due_time": "6 PM",
                "priority": "HIGH",
            },
            user_id="u1",
        )
        assert ok_res["ok"] is True
        assert ok_res["result"]["due_time"] == "18:00"
        assert ok_res["result"]["priority"] == "high"

        bad_tool = await mcp_client.call_tool("nonexistent_tool", {}, user_id="u1")
        assert bad_tool["ok"] is False

        bad_args = await mcp_client.call_tool(
            "create_task",
            {"title": "", "due_date": "invalid-date"},
            user_id="u1",
        )
        assert bad_args["ok"] is False

    anyio.run(_run)
