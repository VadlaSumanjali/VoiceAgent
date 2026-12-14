"""Phase 3 voice processing endpoint and STT tests."""

import io
import struct
import wave
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _make_dummy_wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(struct.pack("<160h", *([0] * 160)))
    return buf.getvalue()


class _FakeSTTProvider:
    name = "test_stt"

    def __init__(self, transcript: str = "Show my pending tasks") -> None:
        self._transcript = transcript

    def transcribe(self, audio_bytes: bytes, mime_type: str) -> str:
        assert len(audio_bytes) > 44
        return self._transcript


def test_voice_endpoint_transcribes_and_persists_conversation() -> None:
    app = create_app(Settings(app_env="test"))
    app.state.services.stt.set_provider(_FakeSTTProvider("Remind me to study Java"))

    with TestClient(app) as client:
        status_res = client.get("/api/voice/status")
        assert status_res.status_code == 200
        assert status_res.json()["stt_configured"] is True

        stt_res = client.post(
            "/api/voice/transcribe",
            files={"audio": ("cmd.wav", _make_dummy_wav_bytes(), "audio/wav")},
        )
        assert stt_res.status_code == 200
        assert stt_res.json()["transcript"] == "Remind me to study Java"

        res = client.post(
            "/api/voice/command",
            files={"audio": ("cmd.wav", _make_dummy_wav_bytes(), "audio/wav")},
        )

    assert res.status_code == 200
    payload = res.json()
    assert payload["transcript"] == "Remind me to study Java"
    assert payload["user_message"]["content"] == "Remind me to study Java"
    assert payload["tts"]["text"] == payload["assistant_message"]["content"]


def test_voice_endpoint_rejects_empty_audio_and_reports_stt_errors() -> None:
    app = create_app(Settings(app_env="test"))
    app.state.services.stt.set_provider(_FakeSTTProvider(""))

    with TestClient(app) as client:
        empty_res = client.post(
            "/api/voice/command",
            files={"audio": ("empty.wav", b"", "audio/wav")},
        )
        assert empty_res.status_code == 422

        silent_res = client.post(
            "/api/voice/command",
            files={"audio": ("silent.wav", _make_dummy_wav_bytes(), "audio/wav")},
        )
        assert silent_res.status_code == 422


def test_voice_normalizes_codec_mime_and_task_dashboard_focus() -> None:
    app = create_app(Settings(app_env="test"))

    class _MimeCaptureSTT:
        name = "mime_check"
        seen_mime = None

        def transcribe(self, audio_bytes: bytes, mime_type: str) -> str:
            self.seen_mime = mime_type
            return "Create a task to review notes"

    stt_probe = _MimeCaptureSTT()
    app.state.services.stt.set_provider(stt_probe)

    with TestClient(app) as client:
        stt_res = client.post(
            "/api/voice/transcribe",
            files={"audio": ("cmd.webm", _make_dummy_wav_bytes(), "audio/webm;codecs=opus")},
        )
        assert stt_res.status_code == 200
        assert stt_probe.seen_mime == "audio/webm"

        created = client.post(
            "/api/tasks",
            json={"title": "Review voice notes", "priority": "medium"},
        )
        assert created.status_code == 201
        dash = client.get("/api/dashboard/summary").json()
        assert any(t["title"] == "Review voice notes" for t in dash["tasks"]["focus_tasks"])


def test_voice_validates_wav_format_zero_frames_and_api_errors() -> None:
    app = create_app(Settings(app_env="test"))

    class _FailingSTT:
        name = "failing_stt"

        def transcribe(self, audio_bytes: bytes, mime_type: str) -> str:
            raise RuntimeError("Upstream Gemini API quota exceeded")

    class _TimeoutSTT:
        name = "timeout_stt"

        def transcribe(self, audio_bytes: bytes, mime_type: str) -> str:
            raise TimeoutError("STT timed out")

    with TestClient(app) as client:
        corrupt_res = client.post(
            "/api/voice/transcribe",
            files={"audio": ("bad.wav", b"not-a-wav-file" * 5, "audio/wav")},
        )
        assert corrupt_res.status_code == 422
        assert "Invalid WAV" in corrupt_res.json()["error"]["message"]

        empty_wav = io.BytesIO()
        with wave.open(empty_wav, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(b"")
        zero_frames_res = client.post(
            "/api/voice/transcribe",
            files={"audio": ("zero.wav", empty_wav.getvalue(), "audio/wav")},
        )
        assert zero_frames_res.status_code == 422

        app.state.services.stt.set_provider(_FailingSTT())
        fail_res = client.post(
            "/api/voice/transcribe",
            files={"audio": ("cmd.wav", _make_dummy_wav_bytes(), "audio/wav")},
        )
        assert fail_res.status_code == 502

        app.state.services.stt.set_provider(_TimeoutSTT())
        timeout_res = client.post(
            "/api/voice/transcribe",
            files={"audio": ("cmd.wav", _make_dummy_wav_bytes(), "audio/wav")},
        )
        assert timeout_res.status_code == 504

        from app.services.voice.stt_service import GeminiSpeechToTextProvider

        app.state.services.stt.set_provider(GeminiSpeechToTextProvider(api_key="", model="gemini-3.5-flash-lite"))
        missing_key_res = client.post(
            "/api/voice/transcribe",
            files={"audio": ("cmd.wav", _make_dummy_wav_bytes(), "audio/wav")},
        )
        assert missing_key_res.status_code == 503
