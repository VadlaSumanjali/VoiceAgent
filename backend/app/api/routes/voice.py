"""Dedicated Voxa voice transcription, command, and status API routes."""

import logging
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.api.deps import get_current_user_id, get_services
from app.api.routes.assistant import process_user_prompt
from app.services.container import ServiceContainer

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/voice", tags=["Voice"])


def _normalize_audio_mime(content_type: Optional[str]) -> str:
    raw = (content_type or "audio/wav").split(";")[0].strip().lower()
    if not raw or raw == "application/octet-stream":
        return "audio/wav"
    return raw


@router.get("/status")
async def get_voice_status(
    services: ServiceContainer = Depends(get_services),
    _user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.voice.get_status()


@router.post("/transcribe")
async def transcribe_voice_audio(
    audio: UploadFile = File(...),
    services: ServiceContainer = Depends(get_services),
    _user_id: str = Depends(get_current_user_id),
) -> dict:
    audio_bytes = await audio.read()
    mime_type = _normalize_audio_mime(audio.content_type)
    logger.info("Received voice audio for STT (%d bytes, %s)", len(audio_bytes), mime_type)
    stt_result = services.voice.transcribe_command_detailed(
        audio_bytes, mime_type=mime_type
    )
    logger.info(
        "Transcribed voice command (%s, %sHz, %ss): %s",
        stt_result.get("audio_format"),
        stt_result.get("sample_rate"),
        stt_result.get("duration_seconds"),
        stt_result["transcript"],
    )
    return {
        "ok": True,
        **stt_result,
    }


@router.post("/command")
async def execute_voice_command(
    audio: UploadFile = File(...),
    conversation_id: Optional[str] = Form(default=None),
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    audio_bytes = await audio.read()
    mime_type = _normalize_audio_mime(audio.content_type)
    logger.info("Executing combined voice command (%d bytes, %s)", len(audio_bytes), mime_type)
    transcript = services.voice.transcribe_command(audio_bytes, mime_type=mime_type)
    logger.info("Transcribed voice command: %s", transcript)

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
