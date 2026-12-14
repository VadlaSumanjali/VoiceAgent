"""Task MCP Server exposing task operations via official Python MCP SDK."""

import re
from typing import Optional
from mcp.server.mcpserver import MCPServer

from app.schemas.tasks import TaskCreate, TaskUpdate
from app.services.task_service import TaskService

_VALID_PRIORITIES = {"low", "medium", "high", "urgent"}


def _normalize_due_date(value: Optional[str]) -> Optional[str]:
    if not value or not value.strip():
        return None
    match = re.match(r"^(\d{4}-\d{2}-\d{2})", value.strip())
    return match.group(1) if match else value.strip()


def _normalize_due_time(value: Optional[str]) -> Optional[str]:
    if not value or not value.strip():
        return None
    raw = value.strip().lower()
    m24 = re.match(r"^([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?$", raw)
    if m24:
        return f"{int(m24.group(1)):02d}:{m24.group(2)}"
    m12 = re.match(r"^(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*(am|pm)$", raw)
    if m12:
        hour = int(m12.group(1))
        minute = m12.group(2) or "00"
        meridiem = m12.group(3)
        if meridiem == "pm" and hour != 12:
            hour += 12
        elif meridiem == "am" and hour == 12:
            hour = 0
        return f"{hour:02d}:{minute}"
    return value.strip()


def _normalize_priority(value: Optional[str], default: Optional[str] = "medium") -> Optional[str]:
    if value is None:
        return default
    cleaned = value.strip().lower()
    return cleaned if cleaned in _VALID_PRIORITIES else default


def build_task_mcp_server(
    task_service: TaskService, default_user_id: str = "local-user"
) -> MCPServer:
    server = MCPServer("task-mcp-server")

    @server.tool(
        description=(
            "Create a new personal task. Extract title, description, priority "
            "(low|medium|high|urgent), category, due_date (YYYY-MM-DD, optional), "
            "due_time (HH:MM 24-hour, optional), and reminder_at (optional). "
            "Do not invent due_date or due_time if the user did not specify them."
        )
    )
    def create_task(
        title: str,
        description: str = "",
        priority: str = "medium",
        category: str = "general",
        due_date: Optional[str] = None,
        due_time: Optional[str] = None,
        reminder_at: Optional[str] = None,
        linked_event_id: Optional[str] = None,
        user_id: str = default_user_id,
    ) -> dict:
        data = TaskCreate(
            title=title,
            description=description or "",
            priority=_normalize_priority(priority, "medium"),  # type: ignore[arg-type]
            category=(category or "general").strip() or "general",
            due_date=_normalize_due_date(due_date),
            due_time=_normalize_due_time(due_time),
            reminder_at=reminder_at.strip() if reminder_at and reminder_at.strip() else None,
            linked_event_id=linked_event_id.strip() if linked_event_id and linked_event_id.strip() else None,
        )
        return task_service.create_task(user_id, data)

    @server.tool(description="Get tasks filtered by view (today, upcoming, completed, overdue), status, priority, or search text.")
    def get_tasks(
        view: Optional[str] = None,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        search: Optional[str] = None,
        user_id: str = default_user_id,
    ) -> dict:
        items = task_service.list_tasks(
            user_id, view=view, status=status, priority=priority, search=search
        )
        return {"items": items, "total": len(items)}

    @server.tool(description="Get a single task by its ID.")
    def get_task_by_id(task_id: str, user_id: str = default_user_id) -> dict:
        return task_service.get_task(user_id, task_id)

    @server.tool(description="Update an existing task's title, description, status, priority, due_date, due_time, linked_event_id, or reminder.")
    def update_task(
        task_id: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        due_date: Optional[str] = None,
        due_time: Optional[str] = None,
        reminder_at: Optional[str] = None,
        linked_event_id: Optional[str] = None,
        user_id: str = default_user_id,
    ) -> dict:
        patch: dict = {}
        if title is not None:
            patch["title"] = title
        if description is not None:
            patch["description"] = description
        if status is not None:
            patch["status"] = status
        if priority is not None:
            patch["priority"] = _normalize_priority(priority, None)
        if due_date is not None:
            patch["due_date"] = _normalize_due_date(due_date)
        if due_time is not None:
            patch["due_time"] = _normalize_due_time(due_time)
        if reminder_at is not None:
            patch["reminder_at"] = reminder_at.strip() or None
        if linked_event_id is not None:
            patch["linked_event_id"] = linked_event_id.strip() or None
        data = TaskUpdate(**patch)
        return task_service.update_task(user_id, task_id, data)

    @server.tool(description="Mark a task as completed by its ID.")
    def complete_task(task_id: str, user_id: str = default_user_id) -> dict:
        return task_service.complete_task(user_id, task_id)

    @server.tool(description="Delete a task by its ID.")
    def delete_task(task_id: str, user_id: str = default_user_id) -> dict:
        task_service.delete_task(user_id, task_id)
        return {"deleted": True, "task_id": task_id}

    return server
