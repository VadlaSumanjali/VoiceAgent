"""High-level VoiceService coordinating STT and TTS providers."""

from app.core.config import Settings
from app.services.voice.stt_service import SpeechToTextService
from app.services.voice.tts_service import TextToSpeechService


class VoiceService:
    """Coordinates backend speech-to-text transcription and TTS response directives."""

    def __init__(
        self,
        *,
        stt: SpeechToTextService,
        tts: TextToSpeechService,
        settings: Settings,
    ) -> None:
        self.stt = stt
        self.tts = tts
        self._settings = settings

    def get_status(self) -> dict:
        stt_provider = getattr(self.stt, "_provider", None)
        tts_provider = getattr(self.tts, "_provider", None)
        stt_configured = bool(self._settings.gemini_api_key) or (
            stt_provider is not None and getattr(stt_provider, "name", "") != "gemini"
        )
        return {
            "stt_provider": getattr(stt_provider, "name", "none"),
            "stt_configured": stt_configured,
            "tts_provider": getattr(tts_provider, "name", "none"),
            "model": self._settings.gemini_model,
        }

    def transcribe_command_detailed(
        self, audio_bytes: bytes, mime_type: str = "audio/wav"
    ) -> dict:
        return self.stt.transcribe_detailed(audio_bytes, mime_type=mime_type)

    def transcribe_command(self, audio_bytes: bytes, mime_type: str = "audio/wav") -> str:
        return self.stt.transcribe(audio_bytes, mime_type=mime_type)

    def build_tts_directive(self, text: str, voice: str = "default") -> dict:
        return self.tts.build_tts_directive(text, voice=voice)
