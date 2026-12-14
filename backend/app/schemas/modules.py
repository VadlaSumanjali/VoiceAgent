"""Pydantic schemas for Email, Notifications, Settings, Approvals, and Assistant."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class EmailDraftCreate(BaseModel):
    recipient: str = Field(..., min_length=3, max_length=254)
    subject: str = Field(..., min_length=1, max_length=250)
    body: str = Field(..., min_length=1, max_length=20000)


class EmailImportInput(BaseModel):
    sender: str = Field(..., min_length=3, max_length=254)
    recipient: str = Field(default="me@local", max_length=254)
    subject: str = Field(..., min_length=1, max_length=250)
    body: str = Field(..., min_length=1, max_length=20000)
    is_important: bool = False


class EmailSendRequest(BaseModel):
    draft_id: Optional[str] = None
    recipient: Optional[str] = None
    subject: Optional[str] = None
    body: Optional[str] = None
    approval_id: Optional[str] = None


class NotificationCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    message: str = Field(..., min_length=1, max_length=1000)
    category: Literal["task", "calendar", "habit", "fitness", "email", "system"] = "system"
    channel: Literal["in_app", "desktop", "email", "whatsapp"] = "in_app"
    scheduled_for: Optional[str] = None


class NotificationPreferencesUpdate(BaseModel):
    in_app_enabled: bool = True
    desktop_enabled: bool = True
    email_enabled: bool = False
    whatsapp_enabled: bool = False
    quiet_hours_enabled: bool = False
    quiet_hours_start: str = Field(default="22:00", pattern=r"^\d{2}:\d{2}$")
    quiet_hours_end: str = Field(default="07:00", pattern=r"^\d{2}:\d{2}$")


class SettingsUpdate(BaseModel):
    theme: Optional[Literal["dark", "light"]] = None
    assistant_name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    global_shortcut: Optional[str] = Field(default=None, min_length=1, max_length=64)
    voice_enabled: Optional[bool] = None
    tts_enabled: Optional[bool] = None
    tts_voice: Optional[str] = None
    wake_word_enabled: Optional[bool] = None
    wake_phrase: Optional[str] = Field(default=None, min_length=2, max_length=60)
    microphone_muted: Optional[bool] = None
    background_listening_opt_in: Optional[bool] = None
    start_with_windows: Optional[bool] = None
    privacy_store_transcripts: Optional[bool] = None


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approve", "cancel"]


class ConversationCreate(BaseModel):
    title: str = Field(default="New Conversation", min_length=1, max_length=120)


class AssistantChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)
    conversation_id: Optional[str] = None
    source: Literal["text", "voice"] = "text"
    idempotency_key: Optional[str] = Field(default=None, max_length=128)


class ApprovalRequestOut(BaseModel):
    id: str
    action_type: str
    target_service: str
    summary: str
    payload: Dict[str, Any]
    status: str
    created_at: str
    resolved_at: Optional[str] = None
