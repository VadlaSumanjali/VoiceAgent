"""Pydantic schemas for Fitness tracking."""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field

WorkoutStatus = Literal["planned", "completed", "skipped"]


class ExerciseLogInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    sets: int = Field(default=3, ge=1, le=50)
    reps: int = Field(default=10, ge=1, le=500)
    weight_kg: Optional[float] = Field(default=None, ge=0, le=1000)
    duration_minutes: Optional[int] = Field(default=None, ge=0, le=600)


class WorkoutCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    workout_type: str = Field(default="strength", max_length=64)
    scheduled_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    duration_minutes: int = Field(default=30, ge=0, le=600)
    status: WorkoutStatus = "planned"
    notes: str = Field(default="", max_length=2000)
    exercises: List[ExerciseLogInput] = Field(default_factory=list)
    reminder_at: Optional[str] = None


class WorkoutUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=160)
    workout_type: Optional[str] = Field(default=None, max_length=64)
    scheduled_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    duration_minutes: Optional[int] = Field(default=None, ge=0, le=600)
    status: Optional[WorkoutStatus] = None
    notes: Optional[str] = Field(default=None, max_length=2000)
    reminder_at: Optional[str] = None


class FitnessGoalsUpdate(BaseModel):
    weekly_workouts_target: int = Field(..., ge=1, le=21)
    daily_active_minutes_target: int = Field(..., ge=5, le=480)


class WorkoutOut(BaseModel):
    id: str
    title: str
    workout_type: str
    scheduled_date: str
    duration_minutes: int
    status: WorkoutStatus
    notes: str
    exercises: List[ExerciseLogInput]
    reminder_at: Optional[str] = None
    created_at: str
    updated_at: str


class FitnessOverviewResponse(BaseModel):
    workouts: List[WorkoutOut]
    goals: FitnessGoalsUpdate
    summary: dict
