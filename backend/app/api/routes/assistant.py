"""Assistant conversations, chat, and voice API routes."""

from typing import Optional
from fastapi import APIRouter, Depends, File, Form, Response, UploadFile

from app.api.deps import get_current_user_id, get_services
from app.schemas.modules import AssistantChatRequest, ConversationCreate
from app.services.container import ServiceContainer

router = APIRouter(prefix="/assistant", tags=["Assistant"])


async def process_user_prompt(
    *,
    services: ServiceContainer,
    user_id: str,
    conversation_id: Optional[str],
    message_text: str,
    source: str,
    idempotency_key: Optional[str] = None,
) -> dict:
    orchestrator = getattr(services, "agent", None)
    if orchestrator is not None:
        cached = orchestrator.get_cached_result(
            user_id, idempotency_key, source=source, message=message_text
        )
        if cached is not None:
            return {**cached, "idempotent_replay": True, "conversation_recovered": False}

    conv, recovered = services.conversations.ensure_conversation(
        user_id,
        conversation_id,
        title=message_text[:48] or "New Conversation",
    )
    conversation_id = conv["id"]

    user_msg = services.conversations.append_message(
        user_id,
        conversation_id,
        role="user",
        content=message_text,
    )

    if orchestrator is not None:
        result = await orchestrator.handle_message(
            user_id=user_id,
            conversation_id=conversation_id,
            message=message_text,
            source=source,
            user_message=user_msg,
            idempotency_key=idempotency_key,
        )
        result["conversation_recovered"] = recovered
        return result

    assistant_msg = services.conversations.append_message(
        user_id,
        conversation_id,
        role="assistant",
        content=(
            "Voice/text request received and logged. Gemini AI + MCP tool "
            "orchestration connects in Phase 5."
        ),
    )
    return {
        "conversation_id": conversation_id,
        "conversation_recovered": recovered,
        "user_message": user_msg,
        "assistant_message": assistant_msg,
        "tool_calls": [],
        "approval_request": None,
    }


@router.get("/conversations")
async def list_conversations(
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    items = services.conversations.list_conversations(user_id)
    return {"items": items, "total": len(items)}


@router.post("/conversations", status_code=201)
async def create_conversation(
    payload: ConversationCreate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.conversations.create_conversation(user_id, payload.title)


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.conversations.get_conversation_with_messages(
        user_id, conversation_id
    )


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: str,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> Response:
    services.conversations.delete_conversation(user_id, conversation_id)
    return Response(status_code=204)


@router.post("/chat")
async def chat_with_assistant(
    payload: AssistantChatRequest,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return await process_user_prompt(
        services=services,
        user_id=user_id,
        conversation_id=payload.conversation_id,
        message_text=payload.message.strip(),
        source=payload.source,
        idempotency_key=payload.idempotency_key,
    )


@router.post("/voice")
async def voice_command(
    audio: UploadFile = File(...),
    conversation_id: Optional[str] = Form(default=None),
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    audio_bytes = await audio.read()
    raw_mime = (audio.content_type or "audio/wav").split(";")[0].strip().lower()
    mime_type = "audio/wav" if (not raw_mime or raw_mime == "application/octet-stream") else raw_mime
    transcript = services.voice.transcribe_command(audio_bytes, mime_type=mime_type)

    result = await process_user_prompt(
        services=services,
        user_id=user_id,
        conversation_id=conversation_id,
        message_text=transcript,
        source="voice",
    )
    user_prefs = services.settings.get_settings(user_id)
    tts_directive = services.voice.build_tts_directive(
        result["assistant_message"]["content"],
        voice=user_prefs.get("tts_voice", "default"),
    )
    return {
        **result,
        "transcript": transcript,
        "tts": tts_directive,
    }
