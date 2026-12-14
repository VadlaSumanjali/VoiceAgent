# MCP Documentation

## Protocol & SDK

Built on the official Python MCP SDK (`mcp==2.3.0`, `MCPServer` from `mcp.server.mcpserver`, `ClientSession`, and `create_client_server_memory_streams`).

```text
User Request -> GeminiAgentOrchestrator -> MCPClientManager (ClientSession) -> MCPServer -> Application Service -> Repository
```

## Registered MCP Servers (7 Servers, 32 Tools)

1. **`task-mcp-server`** (`backend/app/mcp/servers/task_server.py`): `create_task`, `get_tasks`, `get_task_by_id`, `update_task`, `complete_task`, `delete_task`
2. **`calendar-mcp-server`** (`backend/app/mcp/servers/calendar_server.py`): `create_event`, `get_events`, `update_event`, `delete_event`, `check_calendar_conflicts`
3. **`habit-mcp-server`** (`backend/app/mcp/servers/habit_server.py`): `create_habit`, `get_habits`, `complete_habit`, `get_habit_streak`, `get_habit_progress`
4. **`fitness-mcp-server`** (`backend/app/mcp/servers/fitness_server.py`): `create_workout`, `get_workouts`, `log_exercise`, `get_fitness_summary`
5. **`nutrition-mcp-server`** (`backend/app/mcp/servers/nutrition_server.py`): `log_meal`, `log_water_intake`, `get_daily_nutrition`, `get_meal_history`
6. **`notification-mcp-server`** (`backend/app/mcp/servers/notification_server.py`): `create_notification`, `schedule_notification`, `get_notifications`, `mark_notification_read`, `update_notification_preferences`
7. **`email-mcp-server`** (`backend/app/mcp/servers/email_server.py`): `search_emails`, `get_email`, `summarize_email`, `draft_email`, `send_email` (backend-enforced approval gate)

## Security Rules

- `user_id` is stripped from tool JSON schemas exposed to Gemini and injected server-side by `MCPClientManager.call_tool()`.
- `send_email` always returns `status: "approval_required"` with an `ApprovalRequest` unless backed by an explicitly approved `approval_id`.
- Discovery endpoint: `GET /api/mcp/tools`.
