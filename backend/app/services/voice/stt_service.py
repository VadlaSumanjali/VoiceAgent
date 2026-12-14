"""Speech-to-Text provider abstraction and Gemini multimodal adapter."""

import io
import logging
from typing import Any, Dict, Optional, Protocol
import wave
from fastapi import HTTPException

from app.core.retry import call_with_exponential_backoff

logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 15 * 1024 * 1024  # 15 MB
WAV_MIME_TYPES = {"audio/wav", "audio/x-wav", "audio/wave"}


def validate_audio_payload(audio_bytes: bytes, mime_type: str) -> Dict[str, Any]:
    """Validate audio payload size and WAV header/sample-rate metadata."""
    if not audio_bytes:
        raise HTTPException(status_code=422, detail="Recorded audio payload is empty.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Audio payload exceeds the 15 MB limit.",
        )

    normalized_mime = (mime_type or "audio/wav").split(";")[0].strip().lower()
    if normalized_mime in WAV_MIME_TYPES:
        try:
            with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
                channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                framerate = wf.getframerate()
                nframes = wf.getnframes()
        except wave.Error as exc:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid WAV audio format: {exc}",
            ) from exc

        if channels not in (1, 2):
            raise HTTPException(
                status_code=422,
                detail=f"Unsupported WAV channel count: {channels}. Expected mono or stereo.",
            )
        if sampwidth not in (1, 2, 3, 4):
            raise HTTPException(
                status_code=422,
                detail=f"Unsupported WAV sample width: {sampwidth} bytes.",
            )
        if framerate < 8000 or framerate > 96000:
            raise HTTPException(
                status_code=422,
                detail=f"Unsupported WAV sample rate: {framerate} Hz.",
            )
        if nframes <= 0:
            raise HTTPException(
                status_code=422,
                detail="Recorded WAV audio contains zero audio frames.",
            )

        return {
            "mime_type": "audio/wav",
            "audio_format": "wav",
            "sample_rate": framerate,
            "channels": channels,
            "duration_seconds": round(nframes / float(framerate), 3),
            "bytes_received": len(audio_bytes),
        }

    if len(audio_bytes) < 64:
        raise HTTPException(
            status_code=422,
            detail="Recorded audio payload is too short to contain speech.",
        )
    return {
        "mime_type": normalized_mime,
        "audio_format": normalized_mime.split("/")[-1] or "unknown",
        "sample_rate": None,
        "channels": None,
        "duration_seconds": None,
        "bytes_received": len(audio_bytes),
    }


class SpeechToTextProvider(Protocol):
    name: str

    def transcribe(self, audio_bytes: bytes, mime_type: str) -> str: ...


class GeminiSpeechToTextProvider:
    """Transcribes recorded command audio using Google Gemini multimodal API."""

    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout_ms: int = 25000) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout_ms = timeout_ms

    def transcribe(self, audio_bytes: bytes, mime_type: str) -> str:
        if not self._api_key:
            raise HTTPException(
                status_code=503,
                detail="GEMINI_API_KEY is not configured for speech-to-text transcription.",
            )

        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=self._api_key,
            http_options=types.HttpOptions(timeout=self._timeout_ms),
        )
        response = call_with_exponential_backoff(
            lambda: client.models.generate_content(
                model=self._model,
                contents=[
                    types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
                    "Transcribe the user's spoken request into plain text. "
                    "Output only the exact spoken words without quotes or commentary. "
                    "If the audio contains only silence or noise, output an empty string.",
                ],
                config=types.GenerateContentConfig(temperature=0.0),
            ),
            operation_name="gemini_stt",
        )
        return (response.text or "").strip()


class SpeechToTextService:
    """Coordinates audio validation and STT provider invocation."""

    def __init__(self, provider: Optional[SpeechToTextProvider] = None) -> None:
        self._provider = provider

    def set_provider(self, provider: SpeechToTextProvider) -> None:
        self._provider = provider

    def transcribe_detailed(
        self, audio_bytes: bytes, mime_type: str = "audio/wav"
    ) -> Dict[str, Any]:
        meta = validate_audio_payload(audio_bytes, mime_type)
        if not self._provider:
            raise HTTPException(
                status_code=503,
                detail="No Speech-to-Text provider is configured.",
            )
        try:
            transcript = self._provider.transcribe(audio_bytes, meta["mime_type"])
        except HTTPException:
            raise
        except TimeoutError as exc:
            logger.exception("Speech-to-text timed out")
            raise HTTPException(
                status_code=504,
                detail="Speech-to-text transcription timed out. Please try again.",
            ) from exc
        except Exception as exc:
            logger.exception("Speech-to-text transcription failed")
            msg = str(exc)
            if "timed out" in msg.lower() or "timeout" in msg.lower():
                raise HTTPException(
                    status_code=504,
                    detail="Speech-to-text transcription timed out. Please try again.",
                ) from exc
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                raise HTTPException(
                    status_code=429,
                    detail="Gemini API rate limit reached. Please wait a few seconds and try again.",
                ) from exc
            raise HTTPException(
                status_code=502,
                detail=f"Speech-to-text failed: {msg}",
            ) from exc

        if not transcript or not transcript.strip():
            raise HTTPException(
                status_code=422,
                detail="No intelligible speech detected in audio recording.",
            )
        return {
            "transcript": transcript.strip(),
            "stt_provider": getattr(self._provider, "name", "unknown"),
            **meta,
        }

    def transcribe(self, audio_bytes: bytes, mime_type: str = "audio/wav") -> str:
        return self.transcribe_detailed(audio_bytes, mime_type=mime_type)["transcript"]
