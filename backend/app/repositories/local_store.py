"""Thread-safe local development store and repository implementations."""

from dataclasses import asdict
import json
import logging
from pathlib import Path
import shutil
from threading import RLock
import time
from typing import Any, Dict, List, Optional, Type, TypeVar

logger = logging.getLogger(__name__)

from datetime import datetime, timedelta, timezone
import uuid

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

T = TypeVar("T")


class LocalJsonStore:
    """Thread-safe local storage (in-memory, optionally persisted to JSON)."""

    def __init__(self, file_path: Optional[Path] = None) -> None:
        self._lock = RLock()
        self._file_path = file_path
        self._data: Dict[str, Any] = {
            "tasks": {},
            "calendar_events": {},
            "habits": {},
            "habit_completions": {},
            "workouts": {},
            "fitness_goals": {},
            "meals": {},
            "water_intake": {},
            "nutrition_goals": {},
            "emails": {},
            "notifications": {},
            "notification_preferences": {},
            "conversations": {},
            "messages": {},
            "user_settings": {},
            "approvals": {},
            "profiles": {},
            "voice_preferences": {},
            "integrations": {},
            "idempotency_records": {},
            "audit_logs": {},
        }
        if self._file_path:
            self._load_with_recovery()

    def _apply_loaded_dict(self, loaded: Any) -> None:
        if isinstance(loaded, dict):
            for key in self._data:
                if key in loaded and isinstance(loaded[key], dict):
                    self._data[key] = loaded[key]

    def _backup_path(self) -> Optional[Path]:
        if not self._file_path:
            return None
        return self._file_path.with_name(f"{self._file_path.name}.bak")

    def _load_with_recovery(self) -> None:
        assert self._file_path is not None
        bak_path = self._backup_path()
        if self._file_path.exists():
            try:
                loaded = json.loads(self._file_path.read_text(encoding="utf-8"))
                self._apply_loaded_dict(loaded)
                return
            except (json.JSONDecodeError, OSError) as exc:
                quarantine = self._file_path.with_name(
                    f"{self._file_path.stem}.corrupt.{int(time.time())}{self._file_path.suffix}"
                )
                logger.error(
                    "Corrupted local store %s (%s); quarantining to %s.",
                    self._file_path,
                    exc,
                    quarantine,
                )
                try:
                    shutil.copy2(self._file_path, quarantine)
                except OSError:
                    pass

        if bak_path and bak_path.exists():
            try:
                loaded = json.loads(bak_path.read_text(encoding="utf-8"))
                self._apply_loaded_dict(loaded)
                logger.warning("Recovered local store from backup %s.", bak_path)
            except (json.JSONDecodeError, OSError) as exc:
                logger.error("Backup store %s unreadable: %s", bak_path, exc)

    def _persist(self) -> None:
        if not self._file_path:
            return
        self._file_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self._data, indent=2)
        bak_path = self._backup_path()
        if self._file_path.exists() and bak_path:
            try:
                shutil.copy2(self._file_path, bak_path)
            except OSError:
                pass
        tmp = self._file_path.with_suffix(".tmp")
        tmp.write_text(payload, encoding="utf-8")
        # Retry replace briefly in case Windows OneDrive/AV holds a transient read lock.
        for attempt in range(6):
            try:
                tmp.replace(self._file_path)
                return
            except PermissionError:
                if attempt < 5:
                    time.sleep(0.03 * (attempt + 1))
                else:
                    self._file_path.write_text(payload, encoding="utf-8")
                    tmp.unlink(missing_ok=True)

    def list_items(self, collection: str, user_id: str, cls: Type[T]) -> List[T]:
        with self._lock:
            items = []
            for raw in self._data[collection].values():
                if raw.get("user_id") == user_id:
                    items.append(cls(**raw))
            return items

    def get_item(self, collection: str, user_id: str, item_id: str, cls: Type[T]) -> Optional[T]:
        with self._lock:
            raw = self._data[collection].get(item_id)
            if not raw or raw.get("user_id") != user_id:
                return None
            return cls(**raw)

    def save_item(self, collection: str, item: Any) -> Any:
        with self._lock:
            existing = self._data[collection].get(item.id)
            if existing and existing.get("user_id") != getattr(item, "user_id", None):
                raise PermissionError("Cross-user record modification denied.")
            self._data[collection][item.id] = asdict(item)
            self._persist()
            return item

    def delete_item(self, collection: str, user_id: str, item_id: str) -> bool:
        with self._lock:
            raw = self._data[collection].get(item_id)
            if not raw or raw.get("user_id") != user_id:
                return False
            del self._data[collection][item_id]
            self._persist()
            return True

    def get_user_doc(self, collection: str, user_id: str, default: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            existing = self._data[collection].get(user_id)
            if existing is None:
                return dict(default)
            return {**default, **existing}

    def save_user_doc(self, collection: str, user_id: str, doc: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            self._data[collection][user_id] = dict(doc)
            self._persist()
            return dict(doc)


class LocalTaskRepository:
    def __init__(self, store: LocalJsonStore) -> None:
        self._store = store

    def list(self, user_id: str) -> List[Task]:
        return self._store.list_items("tasks", user_id, Task)

    def get(self, user_id: str, task_id: str) -> Optional[Task]:
        return self._store.get_item("tasks", user_id, task_id, Task)

    def save(self, task: Task) -> Task:
        return self._store.save_item("tasks", task)

    def delete(self, user_id: str, task_id: str) -> bool:
        return self._store.delete_item("tasks", user_id, task_id)


class LocalCalendarRepository:
    def __init__(self, store: LocalJsonStore) -> None:
        self._store = store

    def list(self, user_id: str) -> List[CalendarEvent]:
        return self._store.list_items("calendar_events", user_id, CalendarEvent)

    def get(self, user_id: str, event_id: str) -> Optional[CalendarEvent]:
        return self._store.get_item("calendar_events", user_id, event_id, CalendarEvent)

    def save(self, event: CalendarEvent) -> CalendarEvent:
        return self._store.save_item("calendar_events", event)

    def delete(self, user_id: str, event_id: str) -> bool:
        return self._store.delete_item("calendar_events", user_id, event_id)


class LocalHabitRepository:
    def __init__(self, store: LocalJsonStore) -> None:
        self._store = store

    def list_habits(self, user_id: str) -> List[Habit]:
        return self._store.list_items("habits", user_id, Habit)

    def get_habit(self, user_id: str, habit_id: str) -> Optional[Habit]:
        return self._store.get_item("habits", user_id, habit_id, Habit)

    def save_habit(self, habit: Habit) -> Habit:
        return self._store.save_item("habits", habit)

    def delete_habit(self, user_id: str, habit_id: str) -> bool:
        with self._store._lock:
            deleted = self._store.delete_item("habits", user_id, habit_id)
            if deleted:
                comp_ids = [
                    cid
                    for cid, c in self._store._data["habit_completions"].items()
                    if c.get("habit_id") == habit_id and c.get("user_id") == user_id
                ]
                for cid in comp_ids:
                    del self._store._data["habit_completions"][cid]
                self._store._persist()
            return deleted

    def list_completions(
        self, user_id: str, habit_id: Optional[str] = None
    ) -> List[HabitCompletion]:
        items = self._store.list_items("habit_completions", user_id, HabitCompletion)
        if habit_id:
            return [c for c in items if c.habit_id == habit_id]
        return items

    def add_completion(self, completion: HabitCompletion) -> HabitCompletion:
        with self._store._lock:
            for existing in self.list_completions(completion.user_id, completion.habit_id):
                if existing.completed_date == completion.completed_date:
                    return existing
            return self._store.save_item("habit_completions", completion)

    def remove_completion(
        self, user_id: str, habit_id: str, completed_date: str
    ) -> bool:
        with self._store._lock:
            targets = [
                cid
                for cid, raw in self._store._data["habit_completions"].items()
                if raw.get("user_id") == user_id
                and raw.get("habit_id") == habit_id
                and raw.get("completed_date") == completed_date
            ]
            if not targets:
                return False
            for cid in targets:
                del self._store._data["habit_completions"][cid]
            self._store._persist()
            return True


class LocalFitnessRepository:
    DEFAULT_GOALS = {
        "weekly_workouts_target": 4,
        "daily_active_minutes_target": 30,
    }

    def __init__(self, store: LocalJsonStore) -> None:
        self._store = store

    def list_workouts(self, user_id: str) -> List[Workout]:
        return self._store.list_items("workouts", user_id, Workout)

    def get_workout(self, user_id: str, workout_id: str) -> Optional[Workout]:
        return self._store.get_item("workouts", user_id, workout_id, Workout)

    def save_workout(self, workout: Workout) -> Workout:
        return self._store.save_item("workouts", workout)

    def delete_workout(self, user_id: str, workout_id: str) -> bool:
        return self._store.delete_item("workouts", user_id, workout_id)

    def get_goals(self, user_id: str) -> Dict[str, Any]:
        return self._store.get_user_doc("fitness_goals", user_id, self.DEFAULT_GOALS)

    def save_goals(self, user_id: str, goals: Dict[str, Any]) -> Dict[str, Any]:
        return self._store.save_user_doc("fitness_goals", user_id, goals)


class LocalNutritionRepository:
    DEFAULT_GOALS = {
        "daily_calories_target": 2000,
        "daily_water_ml_target": 2500,
        "daily_protein_g_target": 120,
    }

    def __init__(self, store: LocalJsonStore) -> None:
        self._store = store

    def list_meals(self, user_id: str) -> List[MealEntry]:
        return self._store.list_items("meals", user_id, MealEntry)

    def save_meal(self, meal: MealEntry) -> MealEntry:
        return self._store.save_item("meals", meal)

    def delete_meal(self, user_id: str, meal_id: str) -> bool:
        return self._store.delete_item("meals", user_id, meal_id)

    def list_water(self, user_id: str) -> List[WaterIntakeEntry]:
        return self._store.list_items("water_intake", user_id, WaterIntakeEntry)

    def add_water(self, entry: WaterIntakeEntry) -> WaterIntakeEntry:
        return self._store.save_item("water_intake", entry)

    def get_goals(self, user_id: str) -> Dict[str, Any]:
        return self._store.get_user_doc("nutrition_goals", user_id, self.DEFAULT_GOALS)

    def save_goals(self, user_id: str, goals: Dict[str, Any]) -> Dict[str, Any]:
        return self._store.save_user_doc("nutrition_goals", user_id, goals)


class LocalEmailRepository:
    def __init__(self, store: LocalJsonStore) -> None:
        self._store = store

    def list_emails(self, user_id: str) -> List[EmailMessage]:
        return self._store.list_items("emails", user_id, EmailMessage)

    def get_email(self, user_id: str, email_id: str) -> Optional[EmailMessage]:
        return self._store.get_item("emails", user_id, email_id, EmailMessage)

    def save_email(self, email: EmailMessage) -> EmailMessage:
        return self._store.save_item("emails", email)

    def delete_email(self, user_id: str, email_id: str) -> bool:
        return self._store.delete_item("emails", user_id, email_id)


class LocalNotificationRepository:
    DEFAULT_PREFS = {
        "in_app_enabled": True,
        "desktop_enabled": True,
        "email_enabled": False,
        "whatsapp_enabled": False,
        "quiet_hours_enabled": False,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "07:00",
    }

    def __init__(self, store: LocalJsonStore) -> None:
        self._store = store

    def list_notifications(self, user_id: str) -> List[NotificationItem]:
        return self._store.list_items("notifications", user_id, NotificationItem)

    def get_notification(
        self, user_id: str, notification_id: str
    ) -> Optional[NotificationItem]:
        return self._store.get_item(
            "notifications", user_id, notification_id, NotificationItem
        )

    def save_notification(self, item: NotificationItem) -> NotificationItem:
        return self._store.save_item("notifications", item)

    def get_preferences(self, user_id: str) -> Dict[str, Any]:
        return self._store.get_user_doc(
            "notification_preferences", user_id, self.DEFAULT_PREFS
        )

    def save_preferences(self, user_id: str, prefs: Dict[str, Any]) -> Dict[str, Any]:
        return self._store.save_user_doc("notification_preferences", user_id, prefs)


class LocalConversationRepository:
    def __init__(self, store: LocalJsonStore) -> None:
        self._store = store

    def list_conversations(self, user_id: str) -> List[Conversation]:
        return self._store.list_items("conversations", user_id, Conversation)

    def get_conversation(
        self, user_id: str, conversation_id: str
    ) -> Optional[Conversation]:
        return self._store.get_item(
            "conversations", user_id, conversation_id, Conversation
        )

    def save_conversation(self, conversation: Conversation) -> Conversation:
        return self._store.save_item("conversations", conversation)

    def delete_conversation(self, user_id: str, conversation_id: str) -> bool:
        with self._store._lock:
            deleted = self._store.delete_item(
                "conversations", user_id, conversation_id
            )
            if deleted:
                msg_ids = [
                    mid
                    for mid, m in self._store._data["messages"].items()
                    if m.get("conversation_id") == conversation_id
                    and m.get("user_id") == user_id
                ]
                for mid in msg_ids:
                    del self._store._data["messages"][mid]
                self._store._persist()
            return deleted

    def list_messages(self, user_id: str, conversation_id: str) -> List[ChatMessage]:
        msgs = self._store.list_items("messages", user_id, ChatMessage)
        return sorted(
            [m for m in msgs if m.conversation_id == conversation_id],
            key=lambda m: m.created_at,
        )

    def save_message(self, message: ChatMessage) -> ChatMessage:
        return self._store.save_item("messages", message)


class LocalSettingsRepository:
    DEFAULT_SETTINGS = {
        "theme": "light",
        "assistant_name": "Voxa",
        "global_shortcut": "CommandOrControl+Space",
        "voice_enabled": True,
        "tts_enabled": True,
        "tts_voice": "default",
        "wake_word_enabled": False,
        "wake_phrase": "Hey Voxa",
        "microphone_muted": False,
        "background_listening_opt_in": False,
        "start_with_windows": False,
        "privacy_store_transcripts": True,
    }

    def __init__(self, store: LocalJsonStore) -> None:
        self._store = store

    def get_settings(self, user_id: str) -> Dict[str, Any]:
        return self._store.get_user_doc(
            "user_settings", user_id, self.DEFAULT_SETTINGS
        )

    def save_settings(self, user_id: str, settings: Dict[str, Any]) -> Dict[str, Any]:
        return self._store.save_user_doc("user_settings", user_id, settings)


class LocalApprovalRepository:
    def __init__(self, store: LocalJsonStore) -> None:
        self._store = store

    def list_approvals(self, user_id: str) -> List[ApprovalRequest]:
        return self._store.list_items("approvals", user_id, ApprovalRequest)

    def get_approval(
        self, user_id: str, approval_id: str
    ) -> Optional[ApprovalRequest]:
        return self._store.get_item("approvals", user_id, approval_id, ApprovalRequest)

    def save_approval(self, approval: ApprovalRequest) -> ApprovalRequest:
        return self._store.save_item("approvals", approval)


class LocalProfileRepository:
    DEFAULT_PROFILE = {
        "display_name": "",
        "avatar_url": None,
    }

    def __init__(self, store: LocalJsonStore) -> None:
        self._store = store

    def get_profile(self, user_id: str) -> Dict[str, Any]:
        doc = self._store.get_user_doc("profiles", user_id, self.DEFAULT_PROFILE)
        return {"id": user_id, **doc}

    def save_profile(self, user_id: str, profile: Dict[str, Any]) -> Dict[str, Any]:
        clean = {
            "display_name": str(profile.get("display_name") or ""),
            "avatar_url": profile.get("avatar_url"),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        saved = self._store.save_user_doc("profiles", user_id, clean)
        return {"id": user_id, **saved}


class LocalVoicePreferencesRepository:
    DEFAULT_PREFS = {
        "wake_word_enabled": False,
        "wake_word_sensitivity": 0.5,
        "wake_phrase": "Hey Voxa",
        "voice_response_enabled": True,
        "tts_voice": "default",
        "speech_preferences": {},
        "audio_settings": {},
    }

    def __init__(self, store: LocalJsonStore) -> None:
        self._store = store

    def get_preferences(self, user_id: str) -> Dict[str, Any]:
        return self._store.get_user_doc("voice_preferences", user_id, self.DEFAULT_PREFS)

    def save_preferences(self, user_id: str, prefs: Dict[str, Any]) -> Dict[str, Any]:
        merged = {
            **self.get_preferences(user_id),
            **prefs,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        return self._store.save_user_doc("voice_preferences", user_id, merged)


class LocalIntegrationRepository:
    def __init__(self, store: LocalJsonStore) -> None:
        self._store = store

    def list_integrations(self, user_id: str) -> List[Dict[str, Any]]:
        with self._store._lock:
            return [
                dict(rec)
                for rec in self._store._data["integrations"].values()
                if rec.get("user_id") == user_id
            ]

    def get_integration(self, user_id: str, provider: str) -> Optional[Dict[str, Any]]:
        with self._store._lock:
            rec = self._store._data["integrations"].get(f"{user_id}:{provider}")
            return dict(rec) if rec else None

    def save_integration(
        self, user_id: str, provider: str, record: Dict[str, Any]
    ) -> Dict[str, Any]:
        with self._store._lock:
            key = f"{user_id}:{provider}"
            existing = self._store._data["integrations"].get(key) or {}
            now = datetime.now(timezone.utc).isoformat()
            item = {
                "id": existing.get("id") or str(uuid.uuid4()),
                "user_id": user_id,
                "provider": provider,
                "account_identifier": record.get("account_identifier", existing.get("account_identifier", "")),
                "connection_status": record.get("connection_status", existing.get("connection_status", "disconnected")),
                "encrypted_credential_ref": record.get("encrypted_credential_ref", existing.get("encrypted_credential_ref")),
                "scopes": list(record.get("scopes", existing.get("scopes", []))),
                "metadata": dict(record.get("metadata", existing.get("metadata", {}))),
                "created_at": existing.get("created_at") or now,
                "updated_at": now,
            }
            self._store._data["integrations"][key] = item
            self._store._persist()
            return dict(item)

    def delete_integration(self, user_id: str, provider: str) -> bool:
        with self._store._lock:
            key = f"{user_id}:{provider}"
            if key in self._store._data["integrations"]:
                del self._store._data["integrations"][key]
                self._store._persist()
                return True
            return False


class LocalIdempotencyRepository:
    def __init__(self, store: LocalJsonStore) -> None:
        self._store = store

    def get_record(
        self, user_id: str, operation: str, idempotency_key: str
    ) -> Optional[Dict[str, Any]]:
        with self._store._lock:
            key = f"{user_id}:{operation}:{idempotency_key}"
            rec = self._store._data["idempotency_records"].get(key)
            if not rec or rec.get("user_id") != user_id:
                return None
            try:
                if datetime.fromisoformat(rec["expires_at"]) <= datetime.now(timezone.utc):
                    del self._store._data["idempotency_records"][key]
                    self._store._persist()
                    return None
            except Exception:
                return None
            return dict(rec)

    def save_record(
        self,
        user_id: str,
        operation: str,
        idempotency_key: str,
        request_hash: str,
        result_reference: Dict[str, Any],
        ttl_seconds: int = 900,
    ) -> Dict[str, Any]:
        with self._store._lock:
            now = datetime.now(timezone.utc)
            item = {
                "id": str(uuid.uuid4()),
                "user_id": user_id,
                "operation": operation,
                "idempotency_key": idempotency_key,
                "request_hash": request_hash,
                "result_reference": dict(result_reference),
                "created_at": now.isoformat(),
                "expires_at": (now + timedelta(seconds=ttl_seconds)).isoformat(),
            }
            self._store._data["idempotency_records"][
                f"{user_id}:{operation}:{idempotency_key}"
            ] = item
            self._store._persist()
            return dict(item)


class LocalAuditLogRepository:
    def __init__(self, store: LocalJsonStore) -> None:
        self._store = store

    def append_log(
        self,
        user_id: str,
        action: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        with self._store._lock:
            item_id = str(uuid.uuid4())
            item = {
                "id": item_id,
                "user_id": user_id,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "metadata": dict(metadata or {}),
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            self._store._data["audit_logs"][item_id] = item
            self._store._persist()
            return dict(item)

    def list_logs(self, user_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        with self._store._lock:
            items = [
                dict(rec)
                for rec in self._store._data["audit_logs"].values()
                if rec.get("user_id") == user_id
            ]
            items.sort(key=lambda r: r.get("created_at", ""), reverse=True)
            return items[:limit]

