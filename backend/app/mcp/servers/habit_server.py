"""Habit MCP Server exposing habit and streak tools."""

from typing import Optional
from mcp.server.mcpserver import MCPServer

from app.schemas.habits import HabitCreate
from app.services.habit_service import HabitService


def build_habit_mcp_server(
    habit_service: HabitService, default_user_id: str = "local-user"
) -> MCPServer:
    server = MCPServer("habit-mcp-server")

    @server.tool(description="Create a new daily or weekly habit.")
    def create_habit(
        title: str,
        frequency: str = "daily",
        target_per_week: int = 7,
        description: str = "",
        reminder_time: Optional[str] = None,
        user_id: str = default_user_id,
    ) -> dict:
        data = HabitCreate(
            title=title,
            description=description,
            frequency=frequency,  # type: ignore[arg-type]
            target_per_week=target_per_week,
            reminder_time=reminder_time,
        )
        return habit_service.create_habit(user_id, data)

    @server.tool(description="List all tracked habits, including streaks and whether they were completed today.")
    def get_habits(
        incomplete_today_only: bool = False,
        user_id: str = default_user_id,
    ) -> dict:
        items = habit_service.list_habits(user_id)
        if incomplete_today_only:
            items = [h for h in items if not h["completed_today"]]
        return {"items": items, "total": len(items)}

    @server.tool(description="Mark a habit as completed for today or a specified YYYY-MM-DD date.")
    def complete_habit(
        habit_id: str,
        completed_date: Optional[str] = None,
        user_id: str = default_user_id,
    ) -> dict:
        return habit_service.complete_habit(user_id, habit_id, completed_date)

    @server.tool(description="Get current and longest streaks for a habit.")
    def get_habit_streak(habit_id: str, user_id: str = default_user_id) -> dict:
        habits = [h for h in habit_service.list_habits(user_id) if h["id"] == habit_id]
        if not habits:
            return {"error": "Habit not found"}
        h = habits[0]
        return {
            "habit_id": h["id"],
            "title": h["title"],
            "current_streak": h["current_streak"],
            "longest_streak": h["longest_streak"],
        }

    @server.tool(description="Get completion dates and weekly progress for a habit.")
    def get_habit_progress(habit_id: str, user_id: str = default_user_id) -> dict:
        habits = [h for h in habit_service.list_habits(user_id) if h["id"] == habit_id]
        if not habits:
            return {"error": "Habit not found"}
        h = habits[0]
        return {
            "habit_id": h["id"],
            "title": h["title"],
            "weekly_completions": h["weekly_completions"],
            "target_per_week": h["target_per_week"],
            "completion_dates": h["completion_dates"],
        }

    return server
