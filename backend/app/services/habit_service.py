"""Habit management and streak calculation service."""

from dataclasses import asdict
from datetime import date, timedelta
from typing import List, Optional, Set
from fastapi import HTTPException

from app.models import Habit, HabitCompletion, utc_now
from app.repositories.interfaces import HabitRepository
from app.schemas.habits import HabitCreate, HabitUpdate


def _compute_streaks(date_strings: List[str], today: date) -> tuple[int, int]:
    if not date_strings:
        return 0, 0
    unique_dates: Set[date] = {date.fromisoformat(d) for d in date_strings}
    sorted_dates = sorted(unique_dates)

    # Longest streak across all recorded dates
    longest = 0
    run = 0
    prev: Optional[date] = None
    for d in sorted_dates:
        if prev is not None and d == prev + timedelta(days=1):
            run += 1
        else:
            run = 1
        longest = max(longest, run)
        prev = d

    # Current streak ending today or yesterday
    current = 0
    cursor = today if today in unique_dates else (today - timedelta(days=1))
    while cursor in unique_dates:
        current += 1
        cursor -= timedelta(days=1)

    return current, longest


class HabitService:
    def __init__(self, repo: HabitRepository) -> None:
        self._repo = repo

    def _serialize_habit(self, user_id: str, habit: Habit) -> dict:
        today = date.today()
        today_str = today.isoformat()
        week_start = (today - timedelta(days=6)).isoformat()

        completions = self._repo.list_completions(user_id, habit.id)
        dates = sorted({c.completed_date for c in completions})
        current_streak, longest_streak = _compute_streaks(dates, today)
        weekly_count = sum(1 for d in dates if week_start <= d <= today_str)

        payload = asdict(habit)
        payload.update(
            {
                "current_streak": current_streak,
                "longest_streak": longest_streak,
                "completed_today": today_str in dates,
                "weekly_completions": weekly_count,
                "completion_dates": dates,
            }
        )
        return payload

    def list_habits(self, user_id: str) -> List[dict]:
        habits = self._repo.list_habits(user_id)
        habits.sort(key=lambda h: h.created_at, reverse=True)
        return [self._serialize_habit(user_id, h) for h in habits]

    def create_habit(self, user_id: str, data: HabitCreate) -> dict:
        now = utc_now().isoformat()
        habit = Habit(
            user_id=user_id,
            title=data.title.strip(),
            description=data.description.strip(),
            frequency=data.frequency,
            target_per_week=data.target_per_week,
            reminder_time=data.reminder_time,
            active=True,
            created_at=now,
            updated_at=now,
        )
        saved = self._repo.save_habit(habit)
        return self._serialize_habit(user_id, saved)

    def update_habit(self, user_id: str, habit_id: str, data: HabitUpdate) -> dict:
        habit = self._repo.get_habit(user_id, habit_id)
        if not habit:
            raise HTTPException(status_code=404, detail="Habit not found.")
        updates = data.model_dump(exclude_unset=True)
        for field_name, value in updates.items():
            setattr(habit, field_name, value.strip() if isinstance(value, str) else value)
        habit.updated_at = utc_now().isoformat()
        saved = self._repo.save_habit(habit)
        return self._serialize_habit(user_id, saved)

    def complete_habit(
        self, user_id: str, habit_id: str, completed_date: Optional[str] = None
    ) -> dict:
        habit = self._repo.get_habit(user_id, habit_id)
        if not habit:
            raise HTTPException(status_code=404, detail="Habit not found.")
        target_date = completed_date or date.today().isoformat()
        self._repo.add_completion(
            HabitCompletion(
                habit_id=habit_id,
                user_id=user_id,
                completed_date=target_date,
            )
        )
        return self._serialize_habit(user_id, habit)

    def uncomplete_habit(
        self, user_id: str, habit_id: str, completed_date: Optional[str] = None
    ) -> dict:
        habit = self._repo.get_habit(user_id, habit_id)
        if not habit:
            raise HTTPException(status_code=404, detail="Habit not found.")
        target_date = completed_date or date.today().isoformat()
        self._repo.remove_completion(user_id, habit_id, target_date)
        return self._serialize_habit(user_id, habit)

    def delete_habit(self, user_id: str, habit_id: str) -> None:
        if not self._repo.delete_habit(user_id, habit_id):
            raise HTTPException(status_code=404, detail="Habit not found.")
