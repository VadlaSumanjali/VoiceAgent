# Voice Architecture (Voxa)

## Independent Desktop Voice Engine (`desktop/src/voice/`)

Managed by Electron Main (`VoiceEngine`), isolated from React UI lifecycles via a dedicated hidden `audioCaptureWorker` window:

- **`MicrophoneService` (`microphoneService.js`):** Tracks mute state, OS microphone permission status, and disconnection events.
- **`AudioCaptureService` (`audioCaptureService.js`, `audioCaptureWorker.html`, `audioCaptureWorker.js`, `audioCaptureWorkerPreload.js`):** Awaits `AudioContext.resume()`, captures 16 kHz mono audio via `AudioWorkletNode` (with `ScriptProcessorNode` fallback), encodes RIFF WAV buffers, and handles rapid start/stop cancellations cleanly.
- **`WakeWordService` (`wakeWordService.js`):** Opt-in local wake-word detection (`"Hey Voxa"`), supporting Picovoice Porcupine (`PORCUPINE_ACCESS_KEY`) or local Windows `System.Speech.Recognition.SpeechRecognitionEngine` fallback.
- **`VoiceApiClient` (`voiceApiClient.js`):** Uploads recorded command WAV audio (`POST /api/voice/command`) only after Push-to-Talk or wake-word activation.
- **`TextToSpeechService` (`ttsService.js`):** Local Windows `System.Speech.Synthesis.SpeechSynthesizer` with interrupt/stop support.
- **`VoiceEngine` (`voiceEngine.js`):** Enforces the 8-state machine (`idle`, `listening`, `recording`, `processing`, `executing_tool`, `speaking`, `paused`, `error`) and rejects overlapping recordings.

## Frontend Voice Layer (`frontend/src/`)

- `services/voiceService.js` & `hooks/useVoice.js`
- `components/voice/VoiceStatus.jsx` & `components/voice/VoicePanel.jsx`
- IPC channel `voice:toggle-listening` exposed via `window.voxaDesktop`

## Backend Voice Services & Routes (`backend/app/`)

- `VoiceService` (`services/voice/voice_service.py`) coordinating `SpeechToTextService` and `TextToSpeechService`
- `GET /api/voice/status`, `POST /api/voice/command` (and compatibility alias `POST /api/assistant/voice`)
