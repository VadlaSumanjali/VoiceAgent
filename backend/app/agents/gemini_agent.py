"""Gemini AI Agent orchestrating intent classification and MCP tool execution."""

from datetime import datetime, timedelta
import hashlib
import logging
import re
import time
from typing import Any, Callable, Dict, List, Optional, Tuple
import anyio
from fastapi import HTTPException

from app.agents.intent_classifier import (
    IntentClassificationResult,
    IntentClassifier,
    get_kolkata_tz,
)
from app.core.config import Settings
from app.mcp.client.mcp_client import DiscoveredTool, MCPClientManager
from app.services.conversation_service import ConversationService

logger = logging.getLogger(__name__)


def _to_gemini_tool_declarations(discovered: List[DiscoveredTool]):
    from google.genai import types

    declarations = []
    for item in discovered:
        declarations.append(
            types.FunctionDeclaration(
                name=item.name,
                description=f"[{item.server_name}] {item.description}",
                parameters_json_schema=item.input_schema,
            )
        )
    return [types.Tool(function_declarations=declarations)] if declarations else []


def _format_friendly_time(hhmm: Optional[str]) -> str:
    if not hhmm:
        return ""
    try:
        dt = datetime.strptime(hhmm, "%H:%M")
        return dt.strftime("%I:%M %p").lstrip("0").replace(":00 ", " ")
    except ValueError:
        return hhmm


def _format_friendly_date(date_str: Optional[str], now_local: datetime) -> str:
    if not date_str:
        return ""
    today_str = now_local.date().isoformat()
    tomorrow_str = (now_local.date() + timedelta(days=1)).isoformat()
    if date_str == today_str:
        return "today"
    if date_str == tomorrow_str:
        return "tomorrow"
    return date_str


def _build_voice_confirmation(
    *,
    created_task: Optional[dict],
    created_event: Optional[dict],
    conflict_info: Optional[dict],
    partial_failure: bool,
    fallback_text: str,
    now_local: datetime,
) -> str:
    if partial_failure and created_task and conflict_info:
        return (
            f"Your {created_task['title']} task was created, but I couldn't create "
            "your calendar event because there is a scheduling conflict."
        )
    if partial_failure and created_task and not created_event:
        return (
            f"Your {created_task['title']} task was created, but scheduling the calendar event failed."
        )
    if conflict_info and not created_event:
        return "I couldn't create your calendar event because there is a scheduling conflict."
    if created_task and created_event:
        return f"Your {created_task['title']} task and calendar event have been created successfully."
    if created_task:
        when_date = _format_friendly_date(created_task.get("due_date"), now_local)
        when_time = _format_friendly_time(created_task.get("due_time"))
        suffix = ""
        if when_date:
            suffix += f" for {when_date}"
        if when_time:
            suffix += f" at {when_time}"
        return f"Your {created_task['title']} task has been created{suffix}."
    if created_event:
        start_raw = created_event.get("start_time", "")
        when_str = ""
        try:
            dt = datetime.fromisoformat(start_raw.replace("Z", "+00:00")).astimezone(get_kolkata_tz())
            day_part = _format_friendly_date(dt.date().isoformat(), now_local)
            time_part = _format_friendly_time(dt.strftime("%H:%M"))
            when_str = f" for {day_part} at {time_part}"
        except ValueError:
            pass
        return f"Your {created_event['title']} has been scheduled{when_str}."
    return fallback_text


class GeminiAgentOrchestrator:
    """Routes user requests through IntentClassifier + Gemini + MCPClientManager."""

    def __init__(
        self,
        *,
        settings: Settings,
        mcp_client: MCPClientManager,
        conversations: ConversationService,
        clock: Optional[Callable[[], datetime]] = None,
        classifier: Optional[IntentClassifier] = None,
        idempotency_repo: Optional[Any] = None,
    ) -> None:
        self._settings = settings
        self._mcp_client = mcp_client
        self._conversations = conversations
        self._clock = clock or (lambda: datetime.now(get_kolkata_tz()))
        self._classifier = classifier or IntentClassifier(settings, clock=self._clock)
        self._idempotency_repo = idempotency_repo
        self._idempotency_cache: Dict[str, dict] = {}
        self._recent_voice_writes: Dict[str, Tuple[float, dict]] = {}
        self._voice_dedup_window_s = 15.0

    @staticmethod
    def _hash_request(source: str, message: str) -> str:
        raw = f"{source}:{message.strip()}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def get_cached_result(
        self,
        user_id: str,
        idempotency_key: Optional[str],
        *,
        source: str = "text",
        message: str = "",
    ) -> Optional[dict]:
        if idempotency_key:
            hit = self._idempotency_cache.get(f"{user_id}:{idempotency_key}")
            if hit is not None:
                return hit
            if self._idempotency_repo is not None:
                try:
                    rec = self._idempotency_repo.get_record(
                        user_id, "assistant_command", idempotency_key
                    )
                    if rec and rec.get("request_hash") == self._hash_request(
                        source, message
                    ):
                        ref = rec.get("result_reference")
                        if isinstance(ref, dict) and ref:
                            return ref
                except Exception as exc:
                    logger.warning("Idempotency repo lookup failed: %s", exc)
        if source == "voice" and message.strip():
            norm = re.sub(r"\s+", " ", message.strip().lower()).rstrip(".!?")
            entry = self._recent_voice_writes.get(f"{user_id}:{norm}")
            if entry is not None:
                ts, payload = entry
                if (time.monotonic() - ts) <= self._voice_dedup_window_s:
                    return {**payload, "duplicate_suppressed": True}
                self._recent_voice_writes.pop(f"{user_id}:{norm}", None)
        return None

    def _store_cached_result(
        self,
        user_id: str,
        idempotency_key: Optional[str],
        result: dict,
        *,
        source: str = "text",
        message: str = "",
    ) -> None:
        if idempotency_key:
            if len(self._idempotency_cache) > 500:
                self._idempotency_cache.clear()
            self._idempotency_cache[f"{user_id}:{idempotency_key}"] = result
            if self._idempotency_repo is not None:
                try:
                    safe_ref = {
                        "conversation_id": result.get("conversation_id"),
                        "task": result.get("task"),
                        "calendar_event": result.get("calendar_event"),
                        "voice_confirmation": result.get("voice_confirmation"),
                        "assistant_message": result.get("assistant_message"),
                        "user_message": result.get("user_message"),
                        "intent_analysis": result.get("intent_analysis"),
                        "conflict_detected": result.get("conflict_detected", False),
                        "partial_failure": result.get("partial_failure", False),
                        "tool_calls": result.get("tool_calls", []),
                        "approval_request": result.get("approval_request"),
                    }
                    self._idempotency_repo.save_record(
                        user_id,
                        "assistant_command",
                        idempotency_key,
                        self._hash_request(source, message),
                        safe_ref,
                    )
                except Exception as exc:
                    logger.warning("Idempotency repo save failed: %s", exc)
        if (
            source == "voice"
            and message.strip()
            and (result.get("task") or result.get("calendar_event"))
            and not result.get("partial_failure")
        ):
            norm = re.sub(r"\s+", " ", message.strip().lower()).rstrip(".!?")
            if len(self._recent_voice_writes) > 200:
                self._recent_voice_writes.clear()
            self._recent_voice_writes[f"{user_id}:{norm}"] = (time.monotonic(), result)

    def _current_local_time(self) -> datetime:
        now = self._clock()
        tz = get_kolkata_tz()
        return now.astimezone(tz) if now.tzinfo else now.replace(tzinfo=tz)

    def _build_system_instruction(
        self, intent_result: Optional[IntentClassificationResult] = None
    ) -> str:
        now_local = self._current_local_time()
        upcoming_days = ", ".join(
            f"{(now_local + timedelta(days=i)).strftime('%A')}={(now_local + timedelta(days=i)).strftime('%Y-%m-%d')}"
            for i in range(15)
        )
        intent_hint = ""
        if intent_result is not None:
            intent_hint = (
                f"\nPre-classified intent: {intent_result.intent}\n"
                f"Extracted entities: {intent_result.entities.model_dump_json()}\n"
            )
        return (
            "You are Voxa, an intelligent voice-first executive desktop assistant.\n"
            f"User timezone: Asia/Kolkata (IST, UTC+05:30).\n"
            f"Current local date and time: {now_local.strftime('%Y-%m-%d (%A) %H:%M %Z')}.\n"
            f"Upcoming dates reference: {upcoming_days}.\n"
            f"{intent_hint}"
            "Rules:\n"
            "1. Use the provided MCP tools to inspect real user data and perform requested actions.\n"
            "2. For task requests, call `create_task`, `update_task`, `delete_task`, or `get_tasks` directly.\n"
            "   - Never invent `due_date` or `due_time` if the user did not mention them; pass null.\n"
            "3. For calendar requests, always convert local times to ISO-8601 with `+05:30` (Asia/Kolkata), verify `start_time < end_time`, and call `create_event` / `check_calendar_conflicts` / `get_events` / `update_event` / `delete_event`.\n"
            "   - If `create_event` returns `conflict_detected: true`, DO NOT claim the event was scheduled; inform the user of the conflicting event and ask how to proceed.\n"
            "4. Never fabricate tasks, meetings, emails, habits, workouts, or nutrition metrics.\n"
            "5. If an essential detail is missing or ambiguous, ask a concise clarification question.\n"
            "6. Sending emails is sensitive: call draft_email or send_email, and if approval_required is returned, ask the user to Confirm or Cancel.\n"
            "7. Only confirm completion using exact persisted values returned by MCP tools."
        )

    async def _execute_linked_task_and_calendar(
        self,
        *,
        user_id: str,
        intent_result: IntentClassificationResult,
    ) -> dict:
        entities = intent_result.entities
        now_local = self._current_local_time()
        executed_tools: List[dict] = []

        if not entities.title or not entities.date or not entities.start_time:
            question = (
                intent_result.clarification_question
                or "Please share the title, date, and start time so I can create both the task and calendar event."
            )
            return {
                "reply": question,
                "voice_confirmation": question,
                "tool_calls": [],
                "task": None,
                "calendar_event": None,
                "conflict_detected": False,
                "partial_failure": False,
                "approval_request": None,
            }

        # 1. Create Task via Task MCP Server
        task_args = {
            "title": entities.title,
            "description": entities.description or "",
            "priority": entities.priority,
            "category": entities.category or "general",
            "due_date": entities.date,
            "due_time": entities.start_time,
        }
        task_outcome = await self._mcp_client.call_tool(
            "create_task", task_args, user_id=user_id
        )
        executed_tools.append(
            {
                "server": task_outcome.get("server", "task-mcp-server"),
                "tool": "create_task",
                "arguments": task_args,
                "ok": task_outcome.get("ok", False),
                "result": task_outcome.get("result") or task_outcome.get("error"),
            }
        )
        if not task_outcome.get("ok") or not isinstance(task_outcome.get("result"), dict):
            err_msg = task_outcome.get("error") or "Task repository could not persist task."
            reply = f"I couldn't create the task '{entities.title}': {err_msg}"
            return {
                "reply": reply,
                "voice_confirmation": f"I couldn't create your {entities.title} task.",
                "tool_calls": executed_tools,
                "task": None,
                "calendar_event": None,
                "conflict_detected": False,
                "partial_failure": False,
                "approval_request": None,
            }

        created_task = task_outcome["result"]

        # 2. Compute Asia/Kolkata start/end ISO timestamps and call Calendar MCP Server
        start_dt = datetime.strptime(
            f"{entities.date} {entities.start_time}", "%Y-%m-%d %H:%M"
        ).replace(tzinfo=get_kolkata_tz())
        if entities.end_time:
            end_dt = datetime.strptime(
                f"{entities.date} {entities.end_time}", "%Y-%m-%d %H:%M"
            ).replace(tzinfo=get_kolkata_tz())
        else:
            duration_mins = entities.duration_minutes or 60
            end_dt = start_dt + timedelta(minutes=duration_mins)

        event_args = {
            "title": entities.title,
            "description": entities.description or "",
            "location": entities.location or "",
            "start_time": start_dt.isoformat(),
            "end_time": end_dt.isoformat(),
            "linked_task_id": created_task["id"],
        }
        ev_outcome = await self._mcp_client.call_tool(
            "create_event", event_args, user_id=user_id
        )
        ev_result = ev_outcome.get("result") if isinstance(ev_outcome.get("result"), dict) else {}
        executed_tools.append(
            {
                "server": ev_outcome.get("server", "calendar-mcp-server"),
                "tool": "create_event",
                "arguments": event_args,
                "ok": ev_outcome.get("ok", False) and bool(ev_result.get("created", False)),
                "result": ev_outcome.get("result") or ev_outcome.get("error"),
            }
        )

        # Handle partial failure / calendar conflict honestly
        if not ev_outcome.get("ok") or not ev_result.get("created"):
            conflict_detected = bool(ev_result.get("conflict_detected"))
            if conflict_detected:
                conflicts = ev_result.get("conflicts") or []
                first_title = conflicts[0].get("title", "another event") if conflicts else "another event"
                reply = (
                    f"Created task '{created_task['title']}' (ID: {created_task['id']}), "
                    f"but could not schedule the calendar event because it conflicts with '{first_title}'. "
                    "Would you like to choose a different time or schedule it anyway?"
                )
            else:
                err_msg = ev_outcome.get("error") or ev_result.get("message") or "Calendar error."
                reply = (
                    f"Created task '{created_task['title']}' (ID: {created_task['id']}), "
                    f"but failed to create the calendar event: {err_msg}"
                )
            voice_conf = _build_voice_confirmation(
                created_task=created_task,
                created_event=None,
                conflict_info=ev_result if conflict_detected else None,
                partial_failure=True,
                fallback_text=reply,
                now_local=now_local,
            )
            return {
                "reply": reply,
                "voice_confirmation": voice_conf,
                "tool_calls": executed_tools,
                "task": created_task,
                "calendar_event": None,
                "conflict_detected": conflict_detected,
                "partial_failure": True,
                "approval_request": None,
            }

        created_event = ev_result["event"]

        # 3. Link task -> event bilaterally via Task MCP Server
        link_args = {"task_id": created_task["id"], "linked_event_id": created_event["id"]}
        link_outcome = await self._mcp_client.call_tool(
            "update_task", link_args, user_id=user_id
        )
        executed_tools.append(
            {
                "server": link_outcome.get("server", "task-mcp-server"),
                "tool": "update_task",
                "arguments": link_args,
                "ok": link_outcome.get("ok", False),
                "result": link_outcome.get("result") or link_outcome.get("error"),
            }
        )
        if link_outcome.get("ok") and isinstance(link_outcome.get("result"), dict):
            created_task = link_outcome["result"]

        reply = (
            f"Created task '{created_task['title']}' and scheduled linked calendar event "
            f"from {entities.start_time} to {end_dt.strftime('%H:%M')} on {entities.date}."
        )
        voice_conf = _build_voice_confirmation(
            created_task=created_task,
            created_event=created_event,
            conflict_info=None,
            partial_failure=False,
            fallback_text=reply,
            now_local=now_local,
        )
        return {
            "reply": reply,
            "voice_confirmation": voice_conf,
            "tool_calls": executed_tools,
            "task": created_task,
            "calendar_event": created_event,
            "conflict_detected": False,
            "partial_failure": False,
            "approval_request": None,
        }

    async def _execute_direct_task_creation(
        self,
        *,
        user_id: str,
        intent_result: IntentClassificationResult,
    ) -> dict:
        entities = intent_result.entities
        now_local = self._current_local_time()
        task_args = {
            "title": entities.title,
            "description": entities.description or "",
            "priority": entities.priority,
            "category": entities.category or "general",
            "due_date": entities.date,
            "due_time": entities.start_time,
        }
        outcome = await self._mcp_client.call_tool(
            "create_task", task_args, user_id=user_id
        )
        tool_call = {
            "server": outcome.get("server", "task-mcp-server"),
            "tool": "create_task",
            "arguments": task_args,
            "ok": outcome.get("ok", False),
            "result": outcome.get("result") or outcome.get("error"),
        }
        if not outcome.get("ok") or not isinstance(outcome.get("result"), dict):
            err_msg = outcome.get("error") or "Task creation failed."
            reply = f"I couldn't create the task '{entities.title}': {err_msg}"
            return {
                "reply": reply,
                "voice_confirmation": f"I couldn't create your {entities.title} task.",
                "tool_calls": [tool_call],
                "task": None,
                "calendar_event": None,
                "conflict_detected": False,
                "partial_failure": False,
                "approval_request": None,
            }

        created_task = outcome["result"]
        voice_conf = _build_voice_confirmation(
            created_task=created_task,
            created_event=None,
            conflict_info=None,
            partial_failure=False,
            fallback_text="",
            now_local=now_local,
        )
        return {
            "reply": voice_conf,
            "voice_confirmation": voice_conf,
            "tool_calls": [tool_call],
            "task": created_task,
            "calendar_event": None,
            "conflict_detected": False,
            "partial_failure": False,
            "approval_request": None,
        }

    async def _execute_direct_calendar_creation(
        self,
        *,
        user_id: str,
        intent_result: IntentClassificationResult,
    ) -> dict:
        entities = intent_result.entities
        now_local = self._current_local_time()
        start_dt = datetime.strptime(
            f"{entities.date} {entities.start_time}", "%Y-%m-%d %H:%M"
        ).replace(tzinfo=get_kolkata_tz())
        if entities.end_time:
            end_dt = datetime.strptime(
                f"{entities.date} {entities.end_time}", "%Y-%m-%d %H:%M"
            ).replace(tzinfo=get_kolkata_tz())
        else:
            end_dt = start_dt + timedelta(minutes=entities.duration_minutes or 60)

        event_args = {
            "title": entities.title,
            "description": entities.description or "",
            "location": entities.location or "",
            "start_time": start_dt.isoformat(),
            "end_time": end_dt.isoformat(),
        }
        outcome = await self._mcp_client.call_tool(
            "create_event", event_args, user_id=user_id
        )
        res_obj = outcome.get("result") if isinstance(outcome.get("result"), dict) else {}
        created_ok = outcome.get("ok", False) and bool(res_obj.get("created", False))
        tool_call = {
            "server": outcome.get("server", "calendar-mcp-server"),
            "tool": "create_event",
            "arguments": event_args,
            "ok": created_ok,
            "result": outcome.get("result") or outcome.get("error"),
        }
        if not created_ok:
            conflict_detected = bool(res_obj.get("conflict_detected"))
            if conflict_detected:
                conflicts = res_obj.get("conflicts") or []
                first_title = conflicts[0].get("title", "another event") if conflicts else "another event"
                reply = (
                    f"I couldn't schedule '{entities.title}' because it conflicts with "
                    f"'{first_title}'. Would you like a different time or should I schedule it anyway?"
                )
            else:
                err_msg = outcome.get("error") or res_obj.get("message") or "Calendar error."
                reply = f"I couldn't schedule '{entities.title}': {err_msg}"
            voice_conf = _build_voice_confirmation(
                created_task=None,
                created_event=None,
                conflict_info=res_obj if conflict_detected else None,
                partial_failure=False,
                fallback_text=reply,
                now_local=now_local,
            )
            return {
                "reply": reply,
                "voice_confirmation": voice_conf,
                "tool_calls": [tool_call],
                "task": None,
                "calendar_event": None,
                "conflict_detected": conflict_detected,
                "partial_failure": False,
                "approval_request": None,
            }

        created_event = res_obj["event"]
        voice_conf = _build_voice_confirmation(
            created_task=None,
            created_event=created_event,
            conflict_info=None,
            partial_failure=False,
            fallback_text="",
            now_local=now_local,
        )
        return {
            "reply": voice_conf,
            "voice_confirmation": voice_conf,
            "tool_calls": [tool_call],
            "task": None,
            "calendar_event": created_event,
            "conflict_detected": False,
            "partial_failure": False,
            "approval_request": None,
        }

    async def handle_message(
        self,
        *,
        user_id: str,
        conversation_id: str,
        message: str,
        source: str = "text",
        user_message: Optional[dict] = None,
        idempotency_key: Optional[str] = None,
    ) -> dict:
        cached = self.get_cached_result(
            user_id, idempotency_key, source=source, message=message
        )
        if cached is not None:
            return {**cached, "idempotent_replay": True}

        if not self._settings.gemini_api_key:
            reply = (
                "GEMINI_API_KEY is not configured in backend/.env. "
                "Add a valid Gemini API key to enable natural-language AI tool execution."
            )
            assistant_msg = self._conversations.append_message(
                user_id, conversation_id, role="assistant", content=reply
            )
            return {
                "conversation_id": conversation_id,
                "user_message": user_message,
                "assistant_message": assistant_msg,
                "intent_analysis": None,
                "task": None,
                "calendar_event": None,
                "conflict_detected": False,
                "partial_failure": False,
                "voice_confirmation": reply,
                "tool_calls": [],
                "approval_request": None,
            }

        from google import genai
        from google.genai import types

        now_local = self._current_local_time()

        try:
            intent_result = await anyio.to_thread.run_sync(
                self._classifier.classify, message
            )
            logger.info(
                "Classified intent=%s confidence=%.2f title=%s date=%s",
                intent_result.intent,
                intent_result.confidence,
                intent_result.entities.title,
                intent_result.entities.date,
            )
        except TimeoutError as exc:
            logger.exception("Gemini intent classification timed out")
            raise HTTPException(
                status_code=504,
                detail="Intent classification timed out.",
            ) from exc
        except Exception as exc:
            msg = str(exc)
            logger.exception("Gemini intent classification failed")
            if "timed out" in msg.lower() or "timeout" in msg.lower():
                raise HTTPException(
                    status_code=504,
                    detail="AI request timed out.",
                ) from exc
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                raise HTTPException(
                    status_code=429,
                    detail="Gemini API rate limit reached. Please wait a few seconds and try again.",
                ) from exc
            raise HTTPException(
                status_code=502,
                detail=f"AI orchestration failed: {msg}",
            ) from exc

        if (
            intent_result.intent == "CLARIFICATION_REQUIRED"
            or intent_result.requires_clarification
        ):
            question = (
                intent_result.clarification_question
                or "Could you clarify the details (title, date, or time) for that request?"
            )
            assistant_msg = self._conversations.append_message(
                user_id, conversation_id, role="assistant", content=question
            )
            response_bundle = {
                "conversation_id": conversation_id,
                "user_message": user_message,
                "assistant_message": assistant_msg,
                "intent_analysis": intent_result.model_dump(),
                "task": None,
                "calendar_event": None,
                "conflict_detected": False,
                "partial_failure": False,
                "voice_confirmation": question,
                "tool_calls": [],
                "approval_request": None,
            }
            self._store_cached_result(
                user_id, idempotency_key, response_bundle, source=source, message=message
            )
            return response_bundle

        discovered = await self._mcp_client.discover_tools()

        if intent_result.intent == "TASK_AND_CALENDAR_EVENT":
            linked_res = await self._execute_linked_task_and_calendar(
                user_id=user_id,
                intent_result=intent_result,
            )
            assistant_msg = self._conversations.append_message(
                user_id,
                conversation_id,
                role="assistant",
                content=linked_res["reply"],
                tool_calls=linked_res["tool_calls"],
            )
            response_bundle = {
                "conversation_id": conversation_id,
                "user_message": user_message,
                "assistant_message": assistant_msg,
                "intent_analysis": intent_result.model_dump(),
                "task": linked_res["task"],
                "calendar_event": linked_res["calendar_event"],
                "conflict_detected": linked_res["conflict_detected"],
                "partial_failure": linked_res["partial_failure"],
                "voice_confirmation": linked_res["voice_confirmation"],
                "tool_calls": linked_res["tool_calls"],
                "approval_request": linked_res["approval_request"],
            }
            self._store_cached_result(
                user_id, idempotency_key, response_bundle, source=source, message=message
            )
            return response_bundle

        is_task_mutation = bool(
            re.search(
                r"\b(update|edit|change|delete|remove|cancel|complete|mark as|show|list|what)\b",
                message,
                re.IGNORECASE,
            )
        )
        if (
            intent_result.intent == "TASK"
            and intent_result.confidence >= 0.8
            and intent_result.entities.title
            and not is_task_mutation
        ):
            task_res = await self._execute_direct_task_creation(
                user_id=user_id,
                intent_result=intent_result,
            )
            assistant_msg = self._conversations.append_message(
                user_id,
                conversation_id,
                role="assistant",
                content=task_res["reply"],
                tool_calls=task_res["tool_calls"],
            )
            response_bundle = {
                "conversation_id": conversation_id,
                "user_message": user_message,
                "assistant_message": assistant_msg,
                "intent_analysis": intent_result.model_dump(),
                "task": task_res["task"],
                "calendar_event": None,
                "conflict_detected": False,
                "partial_failure": False,
                "voice_confirmation": task_res["voice_confirmation"],
                "tool_calls": task_res["tool_calls"],
                "approval_request": None,
            }
            self._store_cached_result(
                user_id, idempotency_key, response_bundle, source=source, message=message
            )
            return response_bundle

        is_cal_mutation = bool(
            re.search(
                r"\b(update|reschedule|move|edit|delete|remove|cancel|show|list|what|check)\b",
                message,
                re.IGNORECASE,
            )
        )
        if (
            intent_result.intent == "CALENDAR_EVENT"
            and intent_result.confidence >= 0.8
            and intent_result.entities.title
            and intent_result.entities.date
            and intent_result.entities.start_time
            and not is_cal_mutation
        ):
            cal_res = await self._execute_direct_calendar_creation(
                user_id=user_id,
                intent_result=intent_result,
            )
            assistant_msg = self._conversations.append_message(
                user_id,
                conversation_id,
                role="assistant",
                content=cal_res["reply"],
                tool_calls=cal_res["tool_calls"],
            )
            response_bundle = {
                "conversation_id": conversation_id,
                "user_message": user_message,
                "assistant_message": assistant_msg,
                "intent_analysis": intent_result.model_dump(),
                "task": None,
                "calendar_event": cal_res["calendar_event"],
                "conflict_detected": cal_res["conflict_detected"],
                "partial_failure": False,
                "voice_confirmation": cal_res["voice_confirmation"],
                "tool_calls": cal_res["tool_calls"],
                "approval_request": None,
            }
            self._store_cached_result(
                user_id, idempotency_key, response_bundle, source=source, message=message
            )
            return response_bundle

        tools = _to_gemini_tool_declarations(discovered)

        # Build recent conversation context (last 10 messages before current)
        history_bundle = self._conversations.get_conversation_with_messages(
            user_id, conversation_id
        )
        prior_msgs = history_bundle["messages"][:-1][-10:]
        contents: List[Any] = []
        for m in prior_msgs:
            role = "user" if m["role"] == "user" else "model"
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=m["content"])],
                )
            )
        contents.append(
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=message)],
            )
        )

        client = genai.Client(
            api_key=self._settings.gemini_api_key,
            http_options=types.HttpOptions(timeout=25000),
        )
        config = types.GenerateContentConfig(
            system_instruction=self._build_system_instruction(intent_result),
            tools=tools,
            temperature=0.1,
        )

        executed_tools: List[dict] = []
        approval_request: Optional[dict] = None
        created_task: Optional[dict] = None
        created_event: Optional[dict] = None
        conflict_info: Optional[dict] = None
        final_text = ""

        try:
            for _step in range(6):
                response = client.models.generate_content(
                    model=self._settings.gemini_model,
                    contents=contents,
                    config=config,
                )

                fn_calls = getattr(response, "function_calls", None) or []
                if not fn_calls:
                    final_text = (response.text or "").strip()
                    break

                if response.candidates and response.candidates[0].content:
                    contents.append(response.candidates[0].content)

                fn_response_parts = []
                for fc in fn_calls:
                    args = dict(fc.args or {})
                    outcome = await self._mcp_client.call_tool(
                        fc.name, args, user_id=user_id
                    )
                    result_obj = outcome.get("result")
                    tool_ok = bool(outcome.get("ok", False))
                    if (
                        fc.name == "create_event"
                        and isinstance(result_obj, dict)
                        and result_obj.get("conflict_detected")
                    ):
                        tool_ok = False
                        conflict_info = result_obj

                    executed_tools.append(
                        {
                            "server": outcome.get("server"),
                            "tool": fc.name,
                            "arguments": args,
                            "ok": tool_ok,
                            "result": result_obj or outcome.get("error"),
                        }
                    )

                    if fc.name == "create_task" and tool_ok and isinstance(result_obj, dict):
                        created_task = result_obj
                    elif (
                        fc.name == "create_event"
                        and tool_ok
                        and isinstance(result_obj, dict)
                        and result_obj.get("created")
                        and isinstance(result_obj.get("event"), dict)
                    ):
                        created_event = result_obj["event"]

                    if (
                        isinstance(result_obj, dict)
                        and result_obj.get("status") == "approval_required"
                    ):
                        approval_request = result_obj.get("approval_request")

                    fn_response_parts.append(
                        types.Part.from_function_response(
                            name=fc.name,
                            response={"output": outcome},
                        )
                    )

                contents.append(types.Content(role="user", parts=fn_response_parts))

            if not final_text:
                final_text = "Completed your request."
        except TimeoutError as exc:
            logger.exception("Gemini agent orchestration timed out")
            raise HTTPException(
                status_code=504,
                detail="AI orchestration timed out.",
            ) from exc
        except Exception as exc:
            msg = str(exc)
            logger.exception("Gemini agent orchestration failed")
            if "timed out" in msg.lower() or "timeout" in msg.lower():
                raise HTTPException(
                    status_code=504,
                    detail="AI orchestration timed out.",
                ) from exc
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                raise HTTPException(
                    status_code=429,
                    detail="Gemini API rate limit reached. Please wait a few seconds and try again.",
                ) from exc
            raise HTTPException(
                status_code=502,
                detail=f"AI orchestration failed: {msg}",
            ) from exc

        voice_conf = _build_voice_confirmation(
            created_task=created_task,
            created_event=created_event,
            conflict_info=conflict_info,
            partial_failure=False,
            fallback_text=final_text,
            now_local=now_local,
        )

        assistant_msg = self._conversations.append_message(
            user_id,
            conversation_id,
            role="assistant",
            content=final_text,
            tool_calls=executed_tools,
            approval_request_id=approval_request["id"] if approval_request else None,
        )
        response_bundle = {
            "conversation_id": conversation_id,
            "user_message": user_message,
            "assistant_message": assistant_msg,
            "intent_analysis": intent_result.model_dump(),
            "task": created_task,
            "calendar_event": created_event,
            "conflict_detected": conflict_info is not None,
            "partial_failure": False,
            "voice_confirmation": voice_conf,
            "tool_calls": executed_tools,
            "approval_request": approval_request,
        }
        self._store_cached_result(
            user_id, idempotency_key, response_bundle, source=source, message=message
        )
        return response_bundle
