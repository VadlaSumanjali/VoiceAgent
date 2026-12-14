"""Domain models independent of storage and API transport layers."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid.uuid4())


@dataclass
class Task:
    id: str = field(default_factory=new_id)
    user_id: str = "local-user"
    title: str = ""
    description: str = ""
    status: str = "pending"  # pending | in_progress | completed | cancelled
    priority: str = "medium"  # low | medium | high | urgent
    category: str = "general"
    due_date: Optional[str] = None  # YYYY-MM-DD
    due_time: Optional[str] = None  # HH:MM (24-hour local)
    reminder_at: Optional[str] = None  # ISO datetime
    linked_event_id: Optional[str] = None
    completed_at: Optional[str] = None
    created_at: str = field(default_factory=lambda: utc_now().isoformat())
    updated_at: str = field(default_factory=lambda: utc_now().isoformat())


@dataclass
class CalendarEvent:
    id: str = field(default_factory=new_id)
    user_id: str = "local-user"
    title: str = ""
    description: str = ""
    location: str = ""
    start_time: str = ""  # ISO datetime
    end_time: str = ""  # ISO datetime
    reminder_minutes: int = 15
    source: str = "internal"
    linked_task_id: Optional[str] = None
    created_at: str = field(default_factory=lambda: utc_now().isoformat())
    updated_at: str = field(default_factory=lambda: utc_now().isoformat())


@dataclass
class Habit:
    id: str = field(default_factory=new_id)
    user_id: str = "local-user"
    title: str = ""
    description: str = ""
    frequency: str = "daily"  # daily | weekly
    target_per_week: int = 7
    reminder_time: Optional[str] = None  # HH:MM
    active: bool = True
    created_at: str = field(default_factory=lambda: utc_now().isoformat())
    updated_at: str = field(default_factory=lambda: utc_now().isoformat())


@dataclass
class HabitCompletion:
    id: str = field(default_factory=new_id)
    habit_id: str = ""
    user_id: str = "local-user"
    completed_date: str = ""  # YYYY-MM-DD
    created_at: str = field(default_factory=lambda: utc_now().isoformat())


@dataclass
class Workout:
    id: str = field(default_factory=new_id)
    user_id: str = "local-user"
    title: str = ""
    workout_type: str = "strength"
    scheduled_date: str = ""  # YYYY-MM-DD
    duration_minutes: int = 0
    status: str = "planned"  # planned | completed | skipped
    notes: str = ""
    exercises: List[Dict[str, Any]] = field(default_factory=list)
    reminder_at: Optional[str] = None
    created_at: str = field(default_factory=lambda: utc_now().isoformat())
    updated_at: str = field(default_factory=lambda: utc_now().isoformat())


@dataclass
class MealEntry:
    id: str = field(default_factory=new_id)
    user_id: str = "local-user"
    name: str = ""
    meal_type: str = "lunch"  # breakfast | lunch | dinner | snack
    meal_date: str = ""  # YYYY-MM-DD
    calories: int = 0
    protein_g: float = 0.0
    carbs_g: float = 0.0
    fat_g: float = 0.0
    is_estimated: bool = False
    notes: str = ""
    created_at: str = field(default_factory=lambda: utc_now().isoformat())


@dataclass
class WaterIntakeEntry:
    id: str = field(default_factory=new_id)
    user_id: str = "local-user"
    entry_date: str = ""  # YYYY-MM-DD
    amount_ml: int = 250
    created_at: str = field(default_factory=lambda: utc_now().isoformat())


@dataclass
class EmailMessage:
    id: str = field(default_factory=new_id)
    user_id: str = "local-user"
    folder: str = "inbox"  # inbox | drafts | sent
    sender: str = ""
    recipient: str = ""
    subject: str = ""
    body: str = ""
    summary: Optional[str] = None
    is_important: bool = False
    is_read: bool = False
    status: str = "received"  # received | draft | pending_approval | sent
    provider: str = "local"
    created_at: str = field(default_factory=lambda: utc_now().isoformat())
    updated_at: str = field(default_factory=lambda: utc_now().isoformat())


@dataclass
class NotificationItem:
    id: str = field(default_factory=new_id)
    user_id: str = "local-user"
    title: str = ""
    message: str = ""
    category: str = "system"  # task | calendar | habit | fitness | email | system
    channel: str = "in_app"  # in_app | desktop | email | whatsapp
    status: str = "delivered"  # scheduled | delivered | failed
    is_read: bool = False
    scheduled_for: Optional[str] = None
    error_message: Optional[str] = None
    retry_count: int = 0
    created_at: str = field(default_factory=lambda: utc_now().isoformat())


@dataclass
class Conversation:
    id: str = field(default_factory=new_id)
    user_id: str = "local-user"
    title: str = "New Conversation"
    created_at: str = field(default_factory=lambda: utc_now().isoformat())
    updated_at: str = field(default_factory=lambda: utc_now().isoformat())


@dataclass
class ChatMessage:
    id: str = field(default_factory=new_id)
    conversation_id: str = ""
    user_id: str = "local-user"
    role: str = "user"  # user | assistant | system
    content: str = ""
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    approval_request_id: Optional[str] = None
    created_at: str = field(default_factory=lambda: utc_now().isoformat())


@dataclass
class ApprovalRequest:
    id: str = field(default_factory=new_id)
    user_id: str = "local-user"
    action_type: str = ""  # send_email | delete_important | send_whatsapp | etc.
    target_service: str = ""
    summary: str = ""
    payload: Dict[str, Any] = field(default_factory=dict)
    status: str = "pending"  # pending | approved | cancelled | executed
    created_at: str = field(default_factory=lambda: utc_now().isoformat())
    resolved_at: Optional[str] = None
