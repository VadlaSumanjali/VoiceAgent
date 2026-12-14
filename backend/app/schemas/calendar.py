"""Pydantic schemas for Calendar and Meetings."""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, model_validator


class CalendarEventCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    location: str = Field(default="", max_length=200)
    start_time: datetime
    end_time: datetime
    reminder_minutes: int = Field(default=15, ge=0, le=10080)
    linked_task_id: Optional[str] = None

    @model_validator(mode="after")
    def validate_times(self) -> "CalendarEventCreate":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class CalendarEventUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    location: Optional[str] = Field(default=None, max_length=200)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    reminder_minutes: Optional[int] = Field(default=None, ge=0, le=10080)
    linked_task_id: Optional[str] = None


class CalendarEventOut(BaseModel):
    id: str
    title: str
    description: str
    location: str
    start_time: str
    end_time: str
    reminder_minutes: int
    source: str
    linked_task_id: Optional[str] = None
    created_at: str
    updated_at: str


class CalendarEventCreateResponse(BaseModel):
    event: CalendarEventOut
    conflicts: List[CalendarEventOut] = Field(default_factory=list)


class CalendarEventListResponse(BaseModel):
    items: List[CalendarEventOut]
    total: int
