"""Text-to-Speech provider abstraction for backend metadata & future cloud TTS."""

from typing import Protocol


class TextToSpeechProvider(Protocol):
    name: str

    def prepare_speech_payload(self, text: str, voice: str = "default") -> dict: ...


class DesktopLocalTTSProvider:
    """Delegates synthesis to the Windows desktop local speech synthesizer."""

    name = "windows_local_tts"

    def prepare_speech_payload(self, text: str, voice: str = "default") -> dict:
        return {
            "provider": self.name,
            "voice": voice,
            "text": text,
        }


class TextToSpeechService:
    def __init__(self, provider: TextToSpeechProvider | None = None) -> None:
        self._provider = provider or DesktopLocalTTSProvider()

    def build_tts_directive(self, text: str, voice: str = "default") -> dict:
        return self._provider.prepare_speech_payload(text, voice)
