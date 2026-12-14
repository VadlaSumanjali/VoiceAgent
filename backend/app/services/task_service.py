"""Task management service."""

from dataclasses import asdict
from datetime import date
from typing import List, Optional
from fastapi import HTTPException

from app.models import Task, utc_now
from app.repositories.interfaces import TaskRepository
from app.schemas.tasks import TaskCreate, TaskUpdate

PRIORITY_WEIGHT = {"urgent": 0, "high": 1, "medium": 2, "low": 3}


class TaskService:
    def __init__(self, repo: TaskRepository) -> None:
        self._repo = repo

    def list_tasks(
        self,
        user_id: str,
        *,
        view: Optional[str] = None,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        category: Optional[str] = None,
        search: Optional[str] = None,
        sort_by: str = "created_at",
    ) -> List[dict]:
        tasks = self._repo.list(user_id)
        today_str = date.today().isoformat()

        if view == "today":
            tasks = [
                t
                for t in tasks
                if t.due_date == today_str and t.status not in ("completed", "cancelled")
            ]
        elif view == "upcoming":
            tasks = [
                t
                for t in tasks
                if t.due_date and t.due_date > today_str and t.status not in ("completed", "cancelled")
            ]
        elif view == "completed":
            tasks = [t for t in tasks if t.status == "completed"]
        elif view == "overdue":
            tasks = [
                t
                for t in tasks
                if t.due_date and t.due_date < today_str and t.status not in ("completed", "cancelled")
            ]

        if status:
            tasks = [t for t in tasks if t.status == status]
        if priority:
            tasks = [t for t in tasks if t.priority == priority]
        if category:
            tasks = [t for t in tasks if t.category.lower() == category.lower()]
        if search:
            q = search.strip().lower()
            tasks = [
                t
                for t in tasks
                if q in t.title.lower()
                or q in t.description.lower()
                or q in t.category.lower()
            ]

        if sort_by == "priority":
            tasks.sort(key=lambda t: (PRIORITY_WEIGHT.get(t.priority, 9), t.created_at))
        elif sort_by == "due_date":
            tasks.sort(key=lambda t: (t.due_date or "9999-12-31", t.created_at))
        else:
            tasks.sort(key=lambda t: t.created_at, reverse=True)

        return [asdict(t) for t in tasks]

    def get_task(self, user_id: str, task_id: str) -> dict:
        task = self._repo.get(user_id, task_id)
        if not task:
            raise HTTPException(status_code=404, detail="Task not found.")
        return asdict(task)

    def create_task(self, user_id: str, data: TaskCreate) -> dict:
        now = utc_now().isoformat()
        task = Task(
            user_id=user_id,
            title=data.title.strip(),
            description=data.description.strip(),
            status=data.status,
            priority=data.priority,
            category=data.category.strip() or "general",
            due_date=data.due_date,
            due_time=data.due_time,
            reminder_at=data.reminder_at,
            linked_event_id=data.linked_event_id,
            completed_at=now if data.status == "completed" else None,
            created_at=now,
            updated_at=now,
        )
        saved = self._repo.save(task)
        return asdict(saved)

    def update_task(self, user_id: str, task_id: str, data: TaskUpdate) -> dict:
        task = self._repo.get(user_id, task_id)
        if not task:
            raise HTTPException(status_code=404, detail="Task not found.")

        updates = data.model_dump(exclude_unset=True)
        for field_name, value in updates.items():
            if value is None and field_name in ("title", "description", "status", "priority", "category"):
                continue
            if isinstance(value, str):
                value = value.strip()
            setattr(task, field_name, value)

        now = utc_now().isoformat()
        if updates.get("status") == "completed" and not task.completed_at:
            task.completed_at = now
        elif "status" in updates and updates["status"] != "completed":
            task.completed_at = None

        task.updated_at = now
        saved = self._repo.save(task)
        return asdict(saved)

    def complete_task(self, user_id: str, task_id: str) -> dict:
        return self.update_task(user_id, task_id, TaskUpdate(status="completed"))

    def delete_task(self, user_id: str, task_id: str) -> None:
        deleted = self._repo.delete(user_id, task_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Task not found.")
