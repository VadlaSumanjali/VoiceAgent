"""Dashboard aggregation service returning real data across all modules."""

from datetime import date, datetime, timezone

from app.services.calendar_service import CalendarService
from app.services.fitness_service import FitnessService
from app.services.habit_service import HabitService
from app.services.notification_service import NotificationService
from app.services.nutrition_service import NutritionService
from app.services.task_service import TaskService


class DashboardService:
    def __init__(
        self,
        *,
        tasks: TaskService,
        calendar: CalendarService,
        habits: HabitService,
        fitness: FitnessService,
        nutrition: NutritionService,
        notifications: NotificationService,
    ) -> None:
        self._tasks = tasks
        self._calendar = calendar
        self._habits = habits
        self._fitness = fitness
        self._nutrition = nutrition
        self._notifications = notifications

    def get_summary(self, user_id: str) -> dict:
        today_str = date.today().isoformat()
        now = datetime.now(timezone.utc)

        all_tasks = self._tasks.list_tasks(user_id)
        tasks_due_today = [
            t
            for t in all_tasks
            if t["due_date"] == today_str and t["status"] not in ("completed", "cancelled")
        ]
        pending_tasks = [
            t for t in all_tasks if t["status"] in ("pending", "in_progress")
        ]
        overdue_tasks = [
            t
            for t in all_tasks
            if t["due_date"]
            and t["due_date"] < today_str
            and t["status"] not in ("completed", "cancelled")
        ]
        focus_tasks = [
            t
            for t in all_tasks
            if t["status"] not in ("completed", "cancelled")
        ]

        events = self._calendar.list_events(user_id, start=now)
        habits = self._habits.list_habits(user_id)
        completed_habits_today = sum(1 for h in habits if h["completed_today"])

        fitness_overview = self._fitness.get_overview(user_id)
        nutrition_overview = self._nutrition.get_overview(user_id, today_str)
        recent_notifications = self._notifications.list_notifications(user_id)[:5]
        unread_notifications = sum(
            1
            for n in self._notifications.list_notifications(user_id, unread_only=True)
        )

        return {
            "date": today_str,
            "tasks": {
                "due_today_count": len(tasks_due_today),
                "pending_count": len(pending_tasks),
                "overdue_count": len(overdue_tasks),
                "due_today": tasks_due_today[:5],
                "focus_tasks": focus_tasks[:8],
            },
            "calendar": {
                "upcoming_count": len(events),
                "upcoming": events[:5],
            },
            "habits": {
                "total_count": len(habits),
                "completed_today_count": completed_habits_today,
                "items": habits[:5],
            },
            "fitness": fitness_overview["summary"],
            "nutrition": nutrition_overview["totals"],
            "nutrition_goals": nutrition_overview["goals"],
            "notifications": {
                "unread_count": unread_notifications,
                "recent": recent_notifications,
            },
        }
