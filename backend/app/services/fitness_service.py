"""Fitness and workout tracking service."""

from dataclasses import asdict
from datetime import date, timedelta
from fastapi import HTTPException

from app.models import Workout, utc_now
from app.repositories.interfaces import FitnessRepository
from app.schemas.fitness import (
    ExerciseLogInput,
    FitnessGoalsUpdate,
    WorkoutCreate,
    WorkoutUpdate,
)


class FitnessService:
    def __init__(self, repo: FitnessRepository) -> None:
        self._repo = repo

    def get_overview(self, user_id: str) -> dict:
        workouts = self._repo.list_workouts(user_id)
        workouts.sort(key=lambda w: w.scheduled_date, reverse=True)
        goals = self._repo.get_goals(user_id)

        today = date.today()
        today_str = today.isoformat()
        week_start = (today - timedelta(days=6)).isoformat()

        completed_today = [
            w for w in workouts if w.scheduled_date == today_str and w.status == "completed"
        ]
        completed_week = [
            w
            for w in workouts
            if week_start <= w.scheduled_date <= today_str and w.status == "completed"
        ]

        return {
            "workouts": [asdict(w) for w in workouts],
            "goals": goals,
            "summary": {
                "total_workouts": len(workouts),
                "completed_today_count": len(completed_today),
                "active_minutes_today": sum(w.duration_minutes for w in completed_today),
                "completed_last_7_days": len(completed_week),
                "active_minutes_last_7_days": sum(
                    w.duration_minutes for w in completed_week
                ),
            },
        }

    def create_workout(self, user_id: str, data: WorkoutCreate) -> dict:
        now = utc_now().isoformat()
        workout = Workout(
            user_id=user_id,
            title=data.title.strip(),
            workout_type=data.workout_type.strip(),
            scheduled_date=data.scheduled_date,
            duration_minutes=data.duration_minutes,
            status=data.status,
            notes=data.notes.strip(),
            exercises=[e.model_dump() for e in data.exercises],
            reminder_at=data.reminder_at,
            created_at=now,
            updated_at=now,
        )
        return asdict(self._repo.save_workout(workout))

    def update_workout(self, user_id: str, workout_id: str, data: WorkoutUpdate) -> dict:
        workout = self._repo.get_workout(user_id, workout_id)
        if not workout:
            raise HTTPException(status_code=404, detail="Workout not found.")
        updates = data.model_dump(exclude_unset=True)
        for field_name, value in updates.items():
            setattr(workout, field_name, value.strip() if isinstance(value, str) else value)
        workout.updated_at = utc_now().isoformat()
        return asdict(self._repo.save_workout(workout))

    def log_exercise(
        self, user_id: str, workout_id: str, exercise: ExerciseLogInput
    ) -> dict:
        workout = self._repo.get_workout(user_id, workout_id)
        if not workout:
            raise HTTPException(status_code=404, detail="Workout not found.")
        workout.exercises.append(exercise.model_dump())
        workout.updated_at = utc_now().isoformat()
        return asdict(self._repo.save_workout(workout))

    def delete_workout(self, user_id: str, workout_id: str) -> None:
        if not self._repo.delete_workout(user_id, workout_id):
            raise HTTPException(status_code=404, detail="Workout not found.")

    def update_goals(self, user_id: str, data: FitnessGoalsUpdate) -> dict:
        return self._repo.save_goals(user_id, data.model_dump())
