"""Pydantic schemas for Habit Management."""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field

HabitFrequency = Literal["daily", "weekly"]


class HabitCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    description: str = Field(default="", max_length=1000)
    frequency: HabitFrequency = "daily"
    target_per_week: int = Field(default=7, ge=1, le=7)
    reminder_time: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}$")


class HabitUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=1000)
    frequency: Optional[HabitFrequency] = None
    target_per_week: Optional[int] = Field(default=None, ge=1, le=7)
    reminder_time: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    active: Optional[bool] = None


class HabitCompletionRequest(BaseModel):
    completed_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class HabitOut(BaseModel):
    id: str
    title: str
    description: str
    frequency: HabitFrequency
    target_per_week: int
    reminder_time: Optional[str] = None
    active: bool
    current_streak: int
    longest_streak: int
    completed_today: bool
    weekly_completions: int
    completion_dates: List[str]
    created_at: str
    updated_at: str


class HabitListResponse(BaseModel):
    items: List[HabitOut]
    total: int
