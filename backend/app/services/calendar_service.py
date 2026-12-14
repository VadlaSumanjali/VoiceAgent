"""Calendar and meeting scheduling service with conflict detection."""

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import HTTPException

from app.models import CalendarEvent, utc_now
from app.repositories.interfaces import CalendarRepository
from app.schemas.calendar import CalendarEventCreate, CalendarEventUpdate


def _default_tz():
    try:
        return ZoneInfo("Asia/Kolkata")
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")


def _parse_dt(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_default_tz())
    return dt


class CalendarService:
    def __init__(self, repo: CalendarRepository) -> None:
        self._repo = repo

    def find_conflicts(
        self,
        user_id: str,
        start_time: datetime,
        end_time: datetime,
        exclude_event_id: Optional[str] = None,
    ) -> List[dict]:
        start_utc = start_time if start_time.tzinfo else start_time.replace(tzinfo=timezone.utc)
        end_utc = end_time if end_time.tzinfo else end_time.replace(tzinfo=timezone.utc)
        conflicts = []
        for ev in self._repo.list(user_id):
            if exclude_event_id and ev.id == exclude_event_id:
                continue
            ev_start = _parse_dt(ev.start_time)
            ev_end = _parse_dt(ev.end_time)
            if start_utc < ev_end and ev_start < end_utc:
                conflicts.append(asdict(ev))
        conflicts.sort(key=lambda e: e["start_time"])
        return conflicts

    def list_events(
        self,
        user_id: str,
        *,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
    ) -> List[dict]:
        events = self._repo.list(user_id)
        if start:
            s = start if start.tzinfo else start.replace(tzinfo=timezone.utc)
            events = [e for e in events if _parse_dt(e.end_time) >= s]
        if end:
            en = end if end.tzinfo else end.replace(tzinfo=timezone.utc)
            events = [e for e in events if _parse_dt(e.start_time) <= en]
        events.sort(key=lambda e: e.start_time)
        return [asdict(e) for e in events]

    def create_event(self, user_id: str, data: CalendarEventCreate) -> dict:
        conflicts = self.find_conflicts(user_id, data.start_time, data.end_time)
        now = utc_now().isoformat()
        event = CalendarEvent(
            user_id=user_id,
            title=data.title.strip(),
            description=data.description.strip(),
            location=data.location.strip(),
            start_time=data.start_time.isoformat(),
            end_time=data.end_time.isoformat(),
            reminder_minutes=data.reminder_minutes,
            source="internal",
            linked_task_id=data.linked_task_id,
            created_at=now,
            updated_at=now,
        )
        saved = self._repo.save(event)
        return {"event": asdict(saved), "conflicts": conflicts}

    def update_event(
        self, user_id: str, event_id: str, data: CalendarEventUpdate
    ) -> dict:
        event = self._repo.get(user_id, event_id)
        if not event:
            raise HTTPException(status_code=404, detail="Calendar event not found.")

        updates = data.model_dump(exclude_unset=True)
        next_start = updates.get("start_time") or _parse_dt(event.start_time)
        next_end = updates.get("end_time") or _parse_dt(event.end_time)
        if next_end <= next_start:
            raise HTTPException(
                status_code=422, detail="end_time must be after start_time."
            )

        for field_name, value in updates.items():
            if value is None and field_name in ("title", "description", "location", "start_time", "end_time"):
                continue
            if field_name in ("start_time", "end_time") and value is not None:
                setattr(event, field_name, value.isoformat())
            elif isinstance(value, str):
                setattr(event, field_name, value.strip())
            else:
                setattr(event, field_name, value)

        event.updated_at = utc_now().isoformat()
        saved = self._repo.save(event)
        conflicts = self.find_conflicts(
            user_id, next_start, next_end, exclude_event_id=event.id
        )
        return {"event": asdict(saved), "conflicts": conflicts}

    def delete_event(self, user_id: str, event_id: str) -> None:
        if not self._repo.delete(user_id, event_id):
            raise HTTPException(status_code=404, detail="Calendar event not found.")
