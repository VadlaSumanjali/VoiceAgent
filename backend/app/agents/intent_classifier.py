"""Structured Gemini intent classification and Asia/Kolkata relative date resolution."""

from datetime import datetime, timedelta, timezone
import logging
import re
from typing import Callable, Literal, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import BaseModel, Field

from app.core.config import Settings
from app.core.retry import call_with_exponential_backoff

logger = logging.getLogger(__name__)

IntentType = Literal[
    "TASK",
    "CALENDAR_EVENT",
    "TASK_AND_CALENDAR_EVENT",
    "GENERAL_QUERY",
    "CLARIFICATION_REQUIRED",
]

_WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}

_NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "ten": 10,
    "fourteen": 14,
}


def get_kolkata_tz():
    try:
        return ZoneInfo("Asia/Kolkata")
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")


def normalize_hhmm(value: Optional[str]) -> Optional[str]:
    if not value or not value.strip():
        return None
    raw = value.strip().lower()
    m24 = re.match(r"^([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?$", raw)
    if m24:
        return f"{int(m24.group(1)):02d}:{m24.group(2)}"
    m12 = re.match(r"^(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*(a\.?m\.?|p\.?m\.?)$", raw)
    if m12:
        hour = int(m12.group(1))
        minute = m12.group(2) or "00"
        is_pm = m12.group(3).startswith("p")
        if is_pm and hour != 12:
            hour += 12
        elif not is_pm and hour == 12:
            hour = 0
        return f"{hour:02d}:{minute}"
    return None


def resolve_relative_date(
    value: Optional[str], now_kolkata: datetime
) -> Optional[str]:
    """Resolve explicit or relative date strings against an Asia/Kolkata reference datetime."""
    if not value or not value.strip():
        return None
    raw = value.strip()
    iso_match = re.match(r"^(\d{4}-\d{2}-\d{2})", raw)
    if iso_match:
        return iso_match.group(1)

    lower = raw.lower()
    base_date = now_kolkata.date()

    if lower in ("today", "tonight"):
        return base_date.isoformat()
    if lower == "tomorrow":
        return (base_date + timedelta(days=1)).isoformat()
    if lower in ("day after tomorrow", "the day after tomorrow", "overmorrow"):
        return (base_date + timedelta(days=2)).isoformat()

    in_days = re.match(r"^in\s+(\w+)\s+days?$", lower)
    if in_days:
        token = in_days.group(1)
        days = int(token) if token.isdigit() else _NUMBER_WORDS.get(token)
        if days is not None and days >= 0:
            return (base_date + timedelta(days=days)).isoformat()

    wd_match = re.match(r"^(?:(this|next)\s+)?([a-z]+)$", lower)
    if wd_match:
        modifier = wd_match.group(1)
        wd_name = wd_match.group(2)
        target_wd = _WEEKDAYS.get(wd_name)
        if target_wd is not None:
            current_wd = base_date.weekday()
            delta = (target_wd - current_wd) % 7
            if modifier == "next" and delta == 0:
                delta = 7
            elif modifier == "next" and delta <= (6 - current_wd):
                # "next Monday" when today is Saturday is +2 days; "next Friday" when today is Tuesday (+3) -> next week (+10) if strictly after this week
                if target_wd > current_wd:
                    delta += 7
            return (base_date + timedelta(days=delta)).isoformat()

    return None


class ExtractedEntities(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    date: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    duration_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
    priority: Literal["low", "medium", "high", "urgent"] = "medium"
    category: str = "general"
    location: Optional[str] = None


class IntentClassificationResult(BaseModel):
    intent: IntentType
    entities: ExtractedEntities = Field(default_factory=ExtractedEntities)
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    requires_clarification: bool = False
    clarification_question: Optional[str] = None


class IntentClassifier:
    """Classifies voice/text commands into validated intents using Google Gemini."""

    def __init__(
        self,
        settings: Settings,
        *,
        clock: Optional[Callable[[], datetime]] = None,
    ) -> None:
        self._settings = settings
        self._clock = clock or (lambda: datetime.now(get_kolkata_tz()))

    def current_local_time(self) -> datetime:
        now = self._clock()
        tz = get_kolkata_tz()
        return now.astimezone(tz) if now.tzinfo else now.replace(tzinfo=tz)

    def _build_prompt(self, message: str, now_local: datetime) -> str:
        upcoming_days = ", ".join(
            f"{(now_local + timedelta(days=i)).strftime('%A')}={(now_local + timedelta(days=i)).strftime('%Y-%m-%d')}"
            for i in range(15)
        )
        return (
            "Classify the user's request into a structured intent and extract entities.\n"
            f"Timezone: Asia/Kolkata (IST, UTC+05:30).\n"
            f"Current local date & time: {now_local.strftime('%Y-%m-%d (%A) %H:%M')}.\n"
            f"Calendar reference (next 14 days): {upcoming_days}.\n\n"
            "Intent rules:\n"
            "- TASK: creating, updating, completing, or deleting a to-do task/reminder without scheduling a calendar block.\n"
            "- CALENDAR_EVENT: scheduling/blocking a meeting, appointment, or time block on the calendar.\n"
            "- TASK_AND_CALENDAR_EVENT: explicitly creating BOTH a task/reminder AND scheduling a calendar time block/meeting for it.\n"
            "- GENERAL_QUERY: asking about schedule, pending tasks, emails, habits, fitness, nutrition, or general assistant help.\n"
            "- CLARIFICATION_REQUIRED: ambiguous action lacking essential info (e.g. 'Schedule something tomorrow' or 'Create a task' with no subject).\n\n"
            "Entity extraction rules:\n"
            "- date: YYYY-MM-DD in Asia/Kolkata ONLY if user mentioned a date/day; null otherwise. NEVER invent a date.\n"
            "- start_time / end_time: HH:MM (24-hour) ONLY if user specified them; if start_time and duration are given (e.g. 'at 7 PM for 2 hours'), compute end_time and duration_minutes. NEVER invent a time.\n"
            "- priority: low, medium, high, or urgent.\n"
            "- requires_clarification=true with a concise clarification_question if intent is CLARIFICATION_REQUIRED.\n\n"
            f"User request: {message}"
        )

    def classify(self, message: str) -> IntentClassificationResult:
        now_local = self.current_local_time()
        if not self._settings.gemini_api_key:
            return IntentClassificationResult(
                intent="GENERAL_QUERY",
                entities=ExtractedEntities(),
                confidence=0.0,
                requires_clarification=False,
            )

        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=self._settings.gemini_api_key,
            http_options=types.HttpOptions(timeout=20000),
        )
        response = call_with_exponential_backoff(
            lambda: client.models.generate_content(
                model=self._settings.gemini_model,
                contents=self._build_prompt(message, now_local),
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    response_mime_type="application/json",
                    response_schema=IntentClassificationResult,
                ),
            ),
            operation_name="gemini_intent_classify",
        )
        raw_text = (response.text or "").strip()
        if not raw_text:
            raise ValueError("Gemini returned an empty intent classification response.")

        parsed = IntentClassificationResult.model_validate_json(raw_text)
        if parsed.entities.date:
            resolved = resolve_relative_date(parsed.entities.date, now_local)
            parsed.entities.date = resolved
        if parsed.entities.start_time:
            parsed.entities.start_time = normalize_hhmm(parsed.entities.start_time)
        if parsed.entities.end_time:
            parsed.entities.end_time = normalize_hhmm(parsed.entities.end_time)
        return parsed
