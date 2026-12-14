"""Pydantic schemas for Task Management."""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field

TaskStatus = Literal["pending", "in_progress", "completed", "cancelled"]
TaskPriority = Literal["low", "medium", "high", "urgent"]


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    status: TaskStatus = "pending"
    priority: TaskPriority = "medium"
    category: str = Field(default="general", max_length=64)
    due_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    due_time: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    reminder_at: Optional[str] = None
    linked_event_id: Optional[str] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    status: Optional[TaskStatus] = None
    priority: Optional[TaskPriority] = None
    category: Optional[str] = Field(default=None, max_length=64)
    due_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    due_time: Optional[str] = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    reminder_at: Optional[str] = None
    linked_event_id: Optional[str] = None


class TaskOut(BaseModel):
    id: str
    title: str
    description: str
    status: TaskStatus
    priority: TaskPriority
    category: str
    due_date: Optional[str] = None
    due_time: Optional[str] = None
    reminder_at: Optional[str] = None
    linked_event_id: Optional[str] = None
    completed_at: Optional[str] = None
    created_at: str
    updated_at: str


class TaskListResponse(BaseModel):
    items: List[TaskOut]
    total: int
