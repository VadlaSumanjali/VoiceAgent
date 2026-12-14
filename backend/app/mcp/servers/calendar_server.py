"""Calendar MCP Server exposing schedule and conflict detection tools."""

from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from mcp.server.mcpserver import MCPServer

from app.schemas.calendar import CalendarEventCreate, CalendarEventUpdate
from app.services.calendar_service import CalendarService


def _kolkata_tz():
    try:
        return ZoneInfo("Asia/Kolkata")
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")


def _parse_iso_kolkata(value: str) -> datetime:
    dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_kolkata_tz())
    return dt


def build_calendar_mcp_server(
    calendar_service: CalendarService, default_user_id: str = "local-user"
) -> MCPServer:
    server = MCPServer("calendar-mcp-server")

    @server.tool(
        description=(
            "Create a calendar event or meeting using ISO-8601 start_time and end_time "
            "(Asia/Kolkata default timezone). Checks for overlapping conflicts first and "
            "refuses creation when conflicts exist unless allow_conflicts=true."
        )
    )
    def create_event(
        title: str,
        start_time: str,
        end_time: str,
        description: str = "",
        location: str = "",
        reminder_minutes: int = 15,
        linked_task_id: Optional[str] = None,
        allow_conflicts: bool = False,
        user_id: str = default_user_id,
    ) -> dict:
        data = CalendarEventCreate(
            title=title,
            description=description or "",
            location=location or "",
            start_time=_parse_iso_kolkata(start_time),
            end_time=_parse_iso_kolkata(end_time),
            reminder_minutes=reminder_minutes,
            linked_task_id=linked_task_id.strip() if linked_task_id and linked_task_id.strip() else None,
        )
        conflicts = calendar_service.find_conflicts(user_id, data.start_time, data.end_time)
        if conflicts and not allow_conflicts:
            first = conflicts[0]
            return {
                "created": False,
                "conflict_detected": True,
                "event": None,
                "conflicts": conflicts,
                "message": (
                    f"Scheduling conflict with '{first['title']}' "
                    f"({first['start_time']} to {first['end_time']})."
                ),
            }
        created = calendar_service.create_event(user_id, data)
        return {
            "created": True,
            "conflict_detected": False,
            **created,
        }

    @server.tool(description="List calendar events, optionally bounded by ISO-8601 start and end timestamps.")
    def get_events(
        start: Optional[str] = None,
        end: Optional[str] = None,
        user_id: str = default_user_id,
    ) -> dict:
        s = _parse_iso_kolkata(start) if start else None
        e = _parse_iso_kolkata(end) if end else None
        items = calendar_service.list_events(user_id, start=s, end=e)
        return {"items": items, "total": len(items)}

    @server.tool(description="Update an existing calendar event.")
    def update_event(
        event_id: str,
        title: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        description: Optional[str] = None,
        location: Optional[str] = None,
        linked_task_id: Optional[str] = None,
        user_id: str = default_user_id,
    ) -> dict:
        patch: dict = {}
        if title is not None:
            patch["title"] = title
        if description is not None:
            patch["description"] = description
        if location is not None:
            patch["location"] = location
        if start_time is not None:
            patch["start_time"] = _parse_iso_kolkata(start_time)
        if end_time is not None:
            patch["end_time"] = _parse_iso_kolkata(end_time)
        if linked_task_id is not None:
            patch["linked_task_id"] = linked_task_id.strip() or None
        data = CalendarEventUpdate(**patch)
        return calendar_service.update_event(user_id, event_id, data)

    @server.tool(description="Delete a calendar event by ID.")
    def delete_event(event_id: str, user_id: str = default_user_id) -> dict:
        calendar_service.delete_event(user_id, event_id)
        return {"deleted": True, "event_id": event_id}

    @server.tool(description="Check if a proposed ISO-8601 start_time and end_time conflicts with existing calendar events.")
    def check_calendar_conflicts(
        start_time: str,
        end_time: str,
        user_id: str = default_user_id,
    ) -> dict:
        s = _parse_iso_kolkata(start_time)
        e = _parse_iso_kolkata(end_time)
        conflicts = calendar_service.find_conflicts(user_id, s, e)
        return {"has_conflicts": len(conflicts) > 0, "conflicts": conflicts}

    return server
