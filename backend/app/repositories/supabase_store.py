"""Supabase PostgREST repository implementations matching repository interfaces."""

from dataclasses import asdict, fields
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Type, TypeVar
from fastapi import HTTPException, status
import httpx

from app.core.auth import get_request_user_id, get_request_user_token

from app.models import (
    ApprovalRequest,
    CalendarEvent,
    ChatMessage,
    Conversation,
    EmailMessage,
    Habit,
    HabitCompletion,
    MealEntry,
    NotificationItem,
    Task,
    WaterIntakeEntry,
    Workout,
)
from app.repositories.local_store import (
    LocalFitnessRepository,
    LocalNotificationRepository,
    LocalNutritionRepository,
    LocalSettingsRepository,
)

T = TypeVar("T")


def _from_row(cls: Type[T], row: Dict[str, Any]) -> T:
    """Construct a domain dataclass safely even when PostgreSQL adds extra columns."""
    valid_keys = {f.name for f in fields(cls)}
    filtered = {k: v for k, v in row.items() if k in valid_keys}
    return cls(**filtered)


class SupabaseRestClient:
    """Request-aware REST wrapper over Supabase PostgREST forwarding the caller's JWT."""

    def __init__(
        self,
        url: str,
        api_key: str,
        *,
        require_user_jwt: bool = False,
        allow_static_bearer: bool = True,
    ) -> None:
        self.base_url = url.rstrip("/") + "/rest/v1"
        self.api_key = api_key
        self.require_user_jwt = require_user_jwt
        self.allow_static_bearer = allow_static_bearer

    def _headers(self, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        user_token = get_request_user_token()
        if user_token:
            bearer = user_token
        elif self.require_user_jwt:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authenticated Supabase user token is required.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        elif self.allow_static_bearer:
            bearer = self.api_key
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="No bearer token available for Supabase request.",
            )

        headers = {
            "apikey": self.api_key,
            "Authorization": f"Bearer {bearer}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
        if extra:
            headers.update(extra)
        return headers

    @staticmethod
    def _assert_user_scope(record_or_filters: Dict[str, Any]) -> None:
        """Defense-in-depth check ensuring repository calls match the verified request user."""
        verified_uid = get_request_user_id()
        if not verified_uid or verified_uid == "local-user":
            return
        if "user_id" in record_or_filters and str(record_or_filters["user_id"]) != verified_uid:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cross-user repository operation denied.",
            )

    def select(
        self,
        table: str,
        filters: Dict[str, str],
        *,
        order: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[dict]:
        self._assert_user_scope(filters)
        params = {k: f"eq.{v}" for k, v in filters.items()}
        if order:
            params["order"] = order
        if limit is not None:
            params["limit"] = str(limit)
        with httpx.Client(timeout=10.0) as client:
            res = client.get(
                f"{self.base_url}/{table}", headers=self._headers(), params=params
            )
            res.raise_for_status()
            return res.json()

    def insert(self, table: str, payload: dict) -> dict:
        """Append-only POST insert (never triggers ON CONFLICT UPDATE privilege check)."""
        self._assert_user_scope(payload)
        with httpx.Client(timeout=10.0) as client:
            res = client.post(
                f"{self.base_url}/{table}",
                headers=self._headers({"Prefer": "return=representation"}),
                json=payload,
            )
            res.raise_for_status()
            rows = res.json()
            return rows[0] if rows else payload

    def upsert(self, table: str, payload: dict, on_conflict: str = "id") -> dict:
        self._assert_user_scope(payload)
        with httpx.Client(timeout=10.0) as client:
            res = client.post(
                f"{self.base_url}/{table}",
                headers=self._headers(
                    {"Prefer": "resolution=merge-duplicates,return=representation"}
                ),
                params={"on_conflict": on_conflict},
                json=payload,
            )
            res.raise_for_status()
            rows = res.json()
            return rows[0] if rows else payload

    def delete(self, table: str, filters: Dict[str, str]) -> bool:
        self._assert_user_scope(filters)
        params = {k: f"eq.{v}" for k, v in filters.items()}
        with httpx.Client(timeout=10.0) as client:
            res = client.delete(
                f"{self.base_url}/{table}", headers=self._headers(), params=params
            )
            res.raise_for_status()
            rows = res.json()
            return len(rows) > 0


class _SupabaseTableRepo:
    def __init__(self, client: SupabaseRestClient, table: str, cls: Type[T]) -> None:
        self._client = client
        self._table = table
        self._cls = cls

    def _list(self, user_id: str) -> List[T]:
        rows = self._client.select(self._table, {"user_id": user_id})
        return [_from_row(self._cls, r) for r in rows]

    def _get(self, user_id: str, item_id: str) -> Optional[T]:
        rows = self._client.select(self._table, {"id": item_id, "user_id": user_id})
        return _from_row(self._cls, rows[0]) if rows else None

    def _save(self, item: Any) -> Any:
        saved = self._client.upsert(self._table, asdict(item))
        return _from_row(self._cls, saved)

    def _delete(self, user_id: str, item_id: str) -> bool:
        return self._client.delete(self._table, {"id": item_id, "user_id": user_id})


class SupabaseTaskRepository(_SupabaseTableRepo):
    def __init__(self, client: SupabaseRestClient) -> None:
        super().__init__(client, "tasks", Task)

    def list(self, user_id: str) -> List[Task]:
        return self._list(user_id)

    def get(self, user_id: str, task_id: str) -> Optional[Task]:
        return self._get(user_id, task_id)

    def save(self, task: Task) -> Task:
        return self._save(task)

    def delete(self, user_id: str, task_id: str) -> bool:
        return self._delete(user_id, task_id)


class SupabaseCalendarRepository(_SupabaseTableRepo):
    def __init__(self, client: SupabaseRestClient) -> None:
        super().__init__(client, "calendar_events", CalendarEvent)

    def list(self, user_id: str) -> List[CalendarEvent]:
        return self._list(user_id)

    def get(self, user_id: str, event_id: str) -> Optional[CalendarEvent]:
        return self._get(user_id, event_id)

    def save(self, event: CalendarEvent) -> CalendarEvent:
        return self._save(event)

    def delete(self, user_id: str, event_id: str) -> bool:
        return self._delete(user_id, event_id)


class SupabaseHabitRepository:
    def __init__(self, client: SupabaseRestClient) -> None:
        self._client = client

    def list_habits(self, user_id: str) -> List[Habit]:
        return [_from_row(Habit, r) for r in self._client.select("habits", {"user_id": user_id})]

    def get_habit(self, user_id: str, habit_id: str) -> Optional[Habit]:
        rows = self._client.select("habits", {"id": habit_id, "user_id": user_id})
        return _from_row(Habit, rows[0]) if rows else None

    def save_habit(self, habit: Habit) -> Habit:
        return _from_row(Habit, self._client.upsert("habits", asdict(habit)))

    def delete_habit(self, user_id: str, habit_id: str) -> bool:
        return self._client.delete("habits", {"id": habit_id, "user_id": user_id})

    def list_completions(
        self, user_id: str, habit_id: Optional[str] = None
    ) -> List[HabitCompletion]:
        filters = {"user_id": user_id}
        if habit_id:
            filters["habit_id"] = habit_id
        return [
            _from_row(HabitCompletion, r)
            for r in self._client.select("habit_completions", filters)
        ]

    def add_completion(self, completion: HabitCompletion) -> HabitCompletion:
        saved = self._client.upsert(
            "habit_completions",
            asdict(completion),
            on_conflict="habit_id,completed_date",
        )
        return _from_row(HabitCompletion, saved)

    def remove_completion(
        self, user_id: str, habit_id: str, completed_date: str
    ) -> bool:
        return self._client.delete(
            "habit_completions",
            {
                "user_id": user_id,
                "habit_id": habit_id,
                "completed_date": completed_date,
            },
        )


class SupabaseSettingsStore:
    def __init__(self, client: SupabaseRestClient) -> None:
        self._client = client

    def get_doc(self, user_id: str, column: str, default: Dict[str, Any]) -> Dict[str, Any]:
        rows = self._client.select("user_settings", {"user_id": user_id})
        if not rows:
            return dict(default)
        return {**default, **(rows[0].get(column) or {})}

    def save_doc(self, user_id: str, column: str, doc: Dict[str, Any]) -> Dict[str, Any]:
        self._client.upsert(
            "user_settings",
            {"user_id": user_id, column: doc},
            on_conflict="user_id",
        )
        return dict(doc)


class SupabaseFitnessRepository:
    def __init__(self, client: SupabaseRestClient) -> None:
        self._client = client
        self._doc_store = SupabaseSettingsStore(client)

    def list_workouts(self, user_id: str) -> List[Workout]:
        return [_from_row(Workout, r) for r in self._client.select("workouts", {"user_id": user_id})]

    def get_workout(self, user_id: str, workout_id: str) -> Optional[Workout]:
        rows = self._client.select("workouts", {"id": workout_id, "user_id": user_id})
        return _from_row(Workout, rows[0]) if rows else None

    def save_workout(self, workout: Workout) -> Workout:
        return _from_row(Workout, self._client.upsert("workouts", asdict(workout)))

    def delete_workout(self, user_id: str, workout_id: str) -> bool:
        return self._client.delete("workouts", {"id": workout_id, "user_id": user_id})

    def get_goals(self, user_id: str) -> Dict[str, Any]:
        return self._doc_store.get_doc(
            user_id, "fitness_goals", LocalFitnessRepository.DEFAULT_GOALS
        )

    def save_goals(self, user_id: str, goals: Dict[str, Any]) -> Dict[str, Any]:
        return self._doc_store.save_doc(user_id, "fitness_goals", goals)


class SupabaseNutritionRepository:
    def __init__(self, client: SupabaseRestClient) -> None:
        self._client = client
        self._doc_store = SupabaseSettingsStore(client)

    def list_meals(self, user_id: str) -> List[MealEntry]:
        return [_from_row(MealEntry, r) for r in self._client.select("meals", {"user_id": user_id})]

    def save_meal(self, meal: MealEntry) -> MealEntry:
        return _from_row(MealEntry, self._client.upsert("meals", asdict(meal)))

    def delete_meal(self, user_id: str, meal_id: str) -> bool:
        return self._client.delete("meals", {"id": meal_id, "user_id": user_id})

    def list_water(self, user_id: str) -> List[WaterIntakeEntry]:
        return [
            _from_row(WaterIntakeEntry, r)
            for r in self._client.select("water_intake", {"user_id": user_id})
        ]

    def add_water(self, entry: WaterIntakeEntry) -> WaterIntakeEntry:
        return _from_row(WaterIntakeEntry, self._client.upsert("water_intake", asdict(entry)))

    def get_goals(self, user_id: str) -> Dict[str, Any]:
        return self._doc_store.get_doc(
            user_id, "nutrition_goals", LocalNutritionRepository.DEFAULT_GOALS
        )

    def save_goals(self, user_id: str, goals: Dict[str, Any]) -> Dict[str, Any]:
        return self._doc_store.save_doc(user_id, "nutrition_goals", goals)


class SupabaseNotificationRepository:
    def __init__(self, client: SupabaseRestClient) -> None:
        self._client = client
        self._doc_store = SupabaseSettingsStore(client)

    def list_notifications(self, user_id: str) -> List[NotificationItem]:
        return [
            _from_row(NotificationItem, r)
            for r in self._client.select("notifications", {"user_id": user_id})
        ]

    def get_notification(
        self, user_id: str, notification_id: str
    ) -> Optional[NotificationItem]:
        rows = self._client.select(
            "notifications", {"id": notification_id, "user_id": user_id}
        )
        return _from_row(NotificationItem, rows[0]) if rows else None

    def save_notification(self, item: NotificationItem) -> NotificationItem:
        return _from_row(NotificationItem, self._client.upsert("notifications", asdict(item)))

    def get_preferences(self, user_id: str) -> Dict[str, Any]:
        return self._doc_store.get_doc(
            user_id,
            "notification_preferences",
            LocalNotificationRepository.DEFAULT_PREFS,
        )

    def save_preferences(self, user_id: str, prefs: Dict[str, Any]) -> Dict[str, Any]:
        return self._doc_store.save_doc(user_id, "notification_preferences", prefs)


class SupabaseConversationRepository:
    def __init__(self, client: SupabaseRestClient) -> None:
        self._client = client

    def list_conversations(self, user_id: str) -> List[Conversation]:
        return [
            _from_row(Conversation, r)
            for r in self._client.select("conversations", {"user_id": user_id})
        ]

    def get_conversation(
        self, user_id: str, conversation_id: str
    ) -> Optional[Conversation]:
        rows = self._client.select(
            "conversations", {"id": conversation_id, "user_id": user_id}
        )
        return _from_row(Conversation, rows[0]) if rows else None

    def save_conversation(self, conversation: Conversation) -> Conversation:
        return _from_row(
            Conversation, self._client.upsert("conversations", asdict(conversation))
        )

    def delete_conversation(self, user_id: str, conversation_id: str) -> bool:
        return self._client.delete(
            "conversations", {"id": conversation_id, "user_id": user_id}
        )

    def list_messages(self, user_id: str, conversation_id: str) -> List[ChatMessage]:
        rows = self._client.select(
            "messages",
            {"user_id": user_id, "conversation_id": conversation_id},
            order="created_at.asc",
        )
        return [_from_row(ChatMessage, r) for r in rows]

    def save_message(self, message: ChatMessage) -> ChatMessage:
        return _from_row(ChatMessage, self._client.upsert("messages", asdict(message)))


class SupabaseSettingsRepository:
    def __init__(self, client: SupabaseRestClient) -> None:
        self._doc_store = SupabaseSettingsStore(client)

    def get_settings(self, user_id: str) -> Dict[str, Any]:
        return self._doc_store.get_doc(
            user_id, "settings", LocalSettingsRepository.DEFAULT_SETTINGS
        )

    def save_settings(self, user_id: str, settings: Dict[str, Any]) -> Dict[str, Any]:
        return self._doc_store.save_doc(user_id, "settings", settings)


class SupabaseApprovalRepository(_SupabaseTableRepo):
    def __init__(self, client: SupabaseRestClient) -> None:
        super().__init__(client, "approval_requests", ApprovalRequest)

    def list_approvals(self, user_id: str) -> List[ApprovalRequest]:
        return self._list(user_id)

    def get_approval(
        self, user_id: str, approval_id: str
    ) -> Optional[ApprovalRequest]:
        return self._get(user_id, approval_id)

    def save_approval(self, approval: ApprovalRequest) -> ApprovalRequest:
        return self._save(approval)


class SupabaseEmailRepository(_SupabaseTableRepo):
    def __init__(self, client: SupabaseRestClient) -> None:
        super().__init__(client, "email_messages", EmailMessage)

    def list_emails(self, user_id: str) -> List[EmailMessage]:
        return self._list(user_id)

    def get_email(self, user_id: str, email_id: str) -> Optional[EmailMessage]:
        return self._get(user_id, email_id)

    def save_email(self, email: EmailMessage) -> EmailMessage:
        return self._save(email)

    def delete_email(self, user_id: str, email_id: str) -> bool:
        return self._delete(user_id, email_id)


class SupabaseProfileRepository:
    def __init__(self, client: SupabaseRestClient) -> None:
        self._client = client

    def get_profile(self, user_id: str) -> Dict[str, Any]:
        rows = self._client.select("profiles", {"id": user_id})
        if rows:
            return rows[0]
        return {"id": user_id, "display_name": "", "avatar_url": None}

    def save_profile(self, user_id: str, profile: Dict[str, Any]) -> Dict[str, Any]:
        payload = {
            "id": user_id,
            "display_name": str(profile.get("display_name") or ""),
            "avatar_url": profile.get("avatar_url"),
        }
        return self._client.upsert("profiles", payload, on_conflict="id")


class SupabaseVoicePreferencesRepository:
    DEFAULT_PREFS = {
        "wake_word_enabled": False,
        "wake_word_sensitivity": 0.5,
        "wake_phrase": "Hey Voxa",
        "voice_response_enabled": True,
        "tts_voice": "default",
        "speech_preferences": {},
        "audio_settings": {},
    }

    def __init__(self, client: SupabaseRestClient) -> None:
        self._client = client

    def get_preferences(self, user_id: str) -> Dict[str, Any]:
        rows = self._client.select("voice_preferences", {"user_id": user_id})
        if rows:
            return {**self.DEFAULT_PREFS, **rows[0]}
        return {"user_id": user_id, **self.DEFAULT_PREFS}

    def save_preferences(self, user_id: str, prefs: Dict[str, Any]) -> Dict[str, Any]:
        current = self.get_preferences(user_id)
        payload = {
            "user_id": user_id,
            "wake_word_enabled": bool(prefs.get("wake_word_enabled", current["wake_word_enabled"])),
            "wake_word_sensitivity": float(prefs.get("wake_word_sensitivity", current["wake_word_sensitivity"])),
            "wake_phrase": str(prefs.get("wake_phrase", current["wake_phrase"])),
            "voice_response_enabled": bool(prefs.get("voice_response_enabled", current["voice_response_enabled"])),
            "tts_voice": str(prefs.get("tts_voice", current["tts_voice"])),
            "speech_preferences": dict(prefs.get("speech_preferences", current["speech_preferences"])),
            "audio_settings": dict(prefs.get("audio_settings", current["audio_settings"])),
        }
        return self._client.upsert("voice_preferences", payload, on_conflict="user_id")


class SupabaseIntegrationRepository:
    def __init__(self, client: SupabaseRestClient) -> None:
        self._client = client

    def list_integrations(self, user_id: str) -> List[Dict[str, Any]]:
        return self._client.select("integrations", {"user_id": user_id})

    def get_integration(self, user_id: str, provider: str) -> Optional[Dict[str, Any]]:
        rows = self._client.select("integrations", {"user_id": user_id, "provider": provider})
        return rows[0] if rows else None

    def save_integration(
        self, user_id: str, provider: str, record: Dict[str, Any]
    ) -> Dict[str, Any]:
        payload = {
            "user_id": user_id,
            "provider": provider,
            "account_identifier": str(record.get("account_identifier") or ""),
            "connection_status": str(record.get("connection_status") or "disconnected"),
            "encrypted_credential_ref": record.get("encrypted_credential_ref"),
            "scopes": list(record.get("scopes") or []),
            "metadata": dict(record.get("metadata") or {}),
        }
        return self._client.upsert("integrations", payload, on_conflict="user_id,provider")

    def delete_integration(self, user_id: str, provider: str) -> bool:
        return self._client.delete("integrations", {"user_id": user_id, "provider": provider})


class SupabaseIdempotencyRepository:
    def __init__(self, client: SupabaseRestClient) -> None:
        self._client = client

    def get_record(
        self, user_id: str, operation: str, idempotency_key: str
    ) -> Optional[Dict[str, Any]]:
        rows = self._client.select(
            "idempotency_records",
            {
                "user_id": user_id,
                "operation": operation,
                "idempotency_key": idempotency_key,
            },
        )
        if not rows:
            return None
        rec = rows[0]
        try:
            expires_raw = str(rec.get("expires_at") or "").replace("Z", "+00:00")
            if datetime.fromisoformat(expires_raw) <= datetime.now(timezone.utc):
                return None
        except Exception:
            return None
        return rec

    def save_record(
        self,
        user_id: str,
        operation: str,
        idempotency_key: str,
        request_hash: str,
        result_reference: Dict[str, Any],
        ttl_seconds: int = 900,
    ) -> Dict[str, Any]:
        expires_at = (datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)).isoformat()
        payload = {
            "user_id": user_id,
            "operation": operation,
            "idempotency_key": idempotency_key,
            "request_hash": request_hash,
            "result_reference": dict(result_reference),
            "expires_at": expires_at,
        }
        return self._client.upsert(
            "idempotency_records", payload, on_conflict="user_id,operation,idempotency_key"
        )


class SupabaseAuditLogRepository:
    def __init__(self, client: SupabaseRestClient) -> None:
        self._client = client

    def append_log(
        self,
        user_id: str,
        action: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        payload = {
            "user_id": user_id,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "metadata": dict(metadata or {}),
        }
        return self._client.insert("audit_logs", payload)

    def list_logs(self, user_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        return self._client.select(
            "audit_logs", {"user_id": user_id}, order="created_at.desc", limit=limit
        )

