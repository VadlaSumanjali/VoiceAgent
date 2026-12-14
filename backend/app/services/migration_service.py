"""Non-destructive, idempotent, resumable migration from LocalJsonStore to target repositories."""

from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from typing import Any, Dict, Optional

from app.repositories.container import RepositoryContainer
from app.repositories.local_store import LocalJsonStore


class LocalToCloudMigrator:
    """Migrates one source user's local JSON records to target cloud repositories."""

    def __init__(
        self,
        *,
        local_store_path: Path,
        target_repos: RepositoryContainer,
        progress_path: Optional[Path] = None,
    ) -> None:
        self._local_path = local_store_path
        self._target = target_repos
        self._progress_path = progress_path or local_store_path.with_name(
            f"{local_store_path.stem}.migration_progress.json"
        )

    def create_backup(self) -> Path:
        if not self._local_path.exists():
            raise FileNotFoundError(f"Local store not found: {self._local_path}")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = self._local_path.with_name(
            f"{self._local_path.stem}.pre_migration.{stamp}{self._local_path.suffix}"
        )
        shutil.copy2(self._local_path, backup_path)
        return backup_path

    def _load_progress(self, target_user_id: str) -> Dict[str, Any]:
        if self._progress_path.exists():
            try:
                data = json.loads(self._progress_path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and data.get("target_user_id") == target_user_id:
                    return data
            except (json.JSONDecodeError, OSError):
                pass
        return {
            "target_user_id": target_user_id,
            "completed": {
                "events": [],
                "tasks": [],
                "conversations": [],
                "messages": [],
                "settings": False,
                "voice_preferences": False,
            },
            "updated_at": None,
        }

    def _save_progress(self, progress: Dict[str, Any]) -> None:
        progress["updated_at"] = datetime.now(timezone.utc).isoformat()
        self._progress_path.parent.mkdir(parents=True, exist_ok=True)
        self._progress_path.write_text(json.dumps(progress, indent=2), encoding="utf-8")

    def migrate_user(
        self,
        *,
        source_user_id: str = "local-user",
        target_user_id: str,
    ) -> Dict[str, Any]:
        """Migrate source_user_id local records to target_user_id safely & resumably."""
        if not target_user_id or not target_user_id.strip():
            raise ValueError("Explicit target_user_id is required; never guess record owner.")

        backup_path = self.create_backup()
        local_store = LocalJsonStore(self._local_path)
        from app.repositories.local_store import (
            LocalCalendarRepository,
            LocalConversationRepository,
            LocalSettingsRepository,
            LocalTaskRepository,
            LocalVoicePreferencesRepository,
        )

        src_tasks = LocalTaskRepository(local_store)
        src_cal = LocalCalendarRepository(local_store)
        src_conv = LocalConversationRepository(local_store)
        src_settings = LocalSettingsRepository(local_store)
        src_voice = LocalVoicePreferencesRepository(local_store)

        progress = self._load_progress(target_user_id)
        done = progress["completed"]

        counts = {
            "events_migrated": 0,
            "events_skipped": 0,
            "tasks_migrated": 0,
            "tasks_skipped": 0,
            "links_restored": 0,
            "conversations_migrated": 0,
            "messages_migrated": 0,
            "settings_migrated": False,
            "voice_preferences_migrated": False,
        }

        events = src_cal.list(source_user_id)
        tasks = src_tasks.list(source_user_id)

        # Pass 1: Save calendar events first without linked_task_id so bilateral FK never fails
        deferred_event_links = []
        for event in events:
            if not event.title or not event.start_time or not event.end_time:
                raise ValueError(f"Invalid calendar event {event.id}: missing required fields.")
            if event.id in done["events"] or self._target.calendar.get(target_user_id, event.id):
                counts["events_skipped"] += 1
                if event.id not in done["events"]:
                    done["events"].append(event.id)
                continue
            if event.linked_task_id:
                deferred_event_links.append(event)
            migrated_event = replace(event, user_id=target_user_id, linked_task_id=None)
            self._target.calendar.save(migrated_event)
            done["events"].append(event.id)
            counts["events_migrated"] += 1
            self._save_progress(progress)

        # Pass 2: Save tasks (linked_event_id already exists if valid)
        valid_event_ids = {e.id for e in events}
        for task in tasks:
            if not task.title:
                raise ValueError(f"Invalid task {task.id}: missing title.")
            if task.id in done["tasks"] or self._target.tasks.get(target_user_id, task.id):
                counts["tasks_skipped"] += 1
                if task.id not in done["tasks"]:
                    done["tasks"].append(task.id)
                continue
            safe_event_link = (
                task.linked_event_id if task.linked_event_id in valid_event_ids else None
            )
            migrated_task = replace(
                task, user_id=target_user_id, linked_event_id=safe_event_link
            )
            self._target.tasks.save(migrated_task)
            done["tasks"].append(task.id)
            counts["tasks_migrated"] += 1
            self._save_progress(progress)

        # Pass 3: Restore bilateral event -> task links now that both sides exist
        valid_task_ids = {t.id for t in tasks}
        for event in deferred_event_links:
            if event.linked_task_id in valid_task_ids:
                existing = self._target.calendar.get(target_user_id, event.id)
                if existing and existing.linked_task_id != event.linked_task_id:
                    self._target.calendar.save(
                        replace(existing, linked_task_id=event.linked_task_id)
                    )
                    counts["links_restored"] += 1

        # Pass 4: Conversations & chronological messages
        for conv in src_conv.list_conversations(source_user_id):
            if conv.id not in done["conversations"] and not self._target.conversations.get_conversation(
                target_user_id, conv.id
            ):
                self._target.conversations.save_conversation(
                    replace(conv, user_id=target_user_id)
                )
                done["conversations"].append(conv.id)
                counts["conversations_migrated"] += 1
                self._save_progress(progress)

            existing_msg_ids = {
                m.id
                for m in self._target.conversations.list_messages(target_user_id, conv.id)
            }
            for msg in src_conv.list_messages(source_user_id, conv.id):
                if msg.id in done["messages"] or msg.id in existing_msg_ids:
                    if msg.id not in done["messages"]:
                        done["messages"].append(msg.id)
                    continue
                self._target.conversations.save_message(
                    replace(msg, user_id=target_user_id)
                )
                done["messages"].append(msg.id)
                counts["messages_migrated"] += 1
                self._save_progress(progress)

        # Pass 5: Settings & Voice preferences
        if not done["settings"]:
            self._target.settings.save_settings(
                target_user_id, src_settings.get_settings(source_user_id)
            )
            done["settings"] = True
            counts["settings_migrated"] = True
            self._save_progress(progress)

        if not done["voice_preferences"] and self._target.voice_preferences is not None:
            self._target.voice_preferences.save_preferences(
                target_user_id, src_voice.get_preferences(source_user_id)
            )
            done["voice_preferences"] = True
            counts["voice_preferences_migrated"] = True
            self._save_progress(progress)

        return {
            "backup_path": str(backup_path),
            "progress_path": str(self._progress_path),
            "source_user_id": source_user_id,
            "target_user_id": target_user_id,
            **counts,
        }
