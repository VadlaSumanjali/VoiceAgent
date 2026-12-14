const crypto = require("crypto");
const { MicrophoneService } = require("./microphoneService");
const { AudioCaptureService } = require("./audioCaptureService");
const { TextToSpeechService } = require("./ttsService");
const { VoiceApiClient } = require("./voiceApiClient");
const { WakeWordService } = require("./wakeWordService");

const VOICE_STATES = new Set([
  "idle",
  "starting",
  "listening",
  "recording",
  "transcribing",
  "understanding",
  "creating_task",
  "scheduling_event",
  "saving",
  "processing",
  "executing_tool",
  "speaking",
  "completed",
  "paused",
  "failed",
  "error",
]);

function getOsMicrophoneAccessStatus() {
  try {
    const electron = require("electron");
    if (
      electron?.systemPreferences &&
      (process.platform === "win32" || process.platform === "darwin")
    ) {
      return electron.systemPreferences.getMediaAccessStatus("microphone");
    }
  } catch {
    // Running inside plain Node unit tests outside Electron
  }
  return "unknown";
}

class VoiceEngine {
  constructor({
    backendUrl = "http://127.0.0.1:8000",
    getAccessToken = null,
    onAuthRefresh = null,
    onStateChange,
    onVoiceTranscript,
    onVoiceResult,
  }) {
    this.state = "idle";
    this.isStartingCapture = false;
    this.pendingStopAfterStart = false;
    this.startTimeoutId = null;
    this.wakeAutoStopTimer = null;
    this.lastError = null;
    this.lastTranscript = null;
    this.activeConversationId = null;
    this.onStateChange = onStateChange;
    this.onVoiceTranscript = onVoiceTranscript;
    this.onVoiceResult = onVoiceResult;

    this.microphone = new MicrophoneService();
    this.tts = new TextToSpeechService();
    this.voiceApi = new VoiceApiClient({
      baseUrl: backendUrl,
      getAccessToken,
      onAuthRefresh,
    });
    this.wakeWord = new WakeWordService({
      onWakeDetected: () => this._handleWakeDetected(),
      onError: (msg) => {
        console.error("[voice-engine] Wake-word error:", msg);
        this.lastError = msg;
        this._emitState();
      },
    });

    this.audioCapture = new AudioCaptureService({
      onMicStatus: (micStatus) => {
        this.microphone.updateHardwareStatus(micStatus);
        if (micStatus.error) {
          console.error("[voice-engine] Mic status error:", micStatus.error);
          this.lastError = micStatus.error;
        }
        this._emitState();
      },
      onRecordingStarted: () => {
        this._clearStartTimeout();
        this.isStartingCapture = false;
        if (this.pendingStopAfterStart) {
          this.pendingStopAfterStart = false;
          this.audioCapture.cancelRecording();
          this._setState(
            this.wakeWord.enabled && !this.wakeWord.paused ? "listening" : "idle"
          );
          return;
        }
        console.log("[voice-engine] Microphone recording started.");
        this._setState("recording");
      },
      onRecordingError: (msg) => {
        this._clearStartTimeout();
        this.isStartingCapture = false;
        this.pendingStopAfterStart = false;
        console.error("[voice-engine] Recording error:", msg);
        this.lastError = msg;
        this._setState("error");
      },
      onRecordedAudio: (wavBuffer) => {
        console.log(`[voice-engine] Captured ${wavBuffer.length} bytes WAV audio.`);
        this._handleRecordedAudio(wavBuffer);
      },
      onWakeFrame: (pcmBuffer) => {
        this.wakeWord.processPcmFrame(pcmBuffer);
      },
    });
  }

  getStatus() {
    return {
      voiceState: this.state,
      lastError: this.lastError,
      lastTranscript: this.lastTranscript,
      microphone: this.microphone.getStatus(),
      wakeWord: this.wakeWord.getStatus(),
      ttsEnabled: this.tts.enabled,
      memoryRssMb: Math.round(process.memoryUsage().rss / (1024 * 1024)),
    };
  }

  setActiveConversationId(conversationId) {
    this.activeConversationId = conversationId || null;
  }

  _clearStartTimeout() {
    if (this.startTimeoutId) {
      clearTimeout(this.startTimeoutId);
      this.startTimeoutId = null;
    }
  }

  _clearWakeAutoStop() {
    if (this.wakeAutoStopTimer) {
      clearTimeout(this.wakeAutoStopTimer);
      this.wakeAutoStopTimer = null;
    }
  }

  _emitState() {
    this.onStateChange?.(this.getStatus());
  }

  _setState(nextState) {
    if (!VOICE_STATES.has(nextState)) return;
    console.log(`[voice-engine] State: ${this.state} -> ${nextState}`);
    this.state = nextState;
    this._emitState();
  }

  startPushToTalk() {
    if (this.microphone.muted) {
      this.lastError = "Microphone is muted. Unmute before recording.";
      this._setState("error");
      return { ok: false, error: this.lastError };
    }
    const osAccess = getOsMicrophoneAccessStatus();
    if (osAccess === "denied" || osAccess === "restricted") {
      this.microphone.updateHardwareStatus({
        permissionStatus: "denied",
        error:
          "Microphone permission is denied by the operating system. Enable microphone access for Voxa in Windows Privacy Settings.",
      });
      this.lastError = this.microphone.lastError;
      this._setState("error");
      return { ok: false, error: this.lastError };
    }
    if (
      this.isStartingCapture ||
      this.state === "starting" ||
      this.state === "recording" ||
      this.state === "transcribing" ||
      this.state === "understanding" ||
      this.state === "creating_task" ||
      this.state === "scheduling_event" ||
      this.state === "saving" ||
      this.state === "processing" ||
      this.state === "executing_tool"
    ) {
      return { ok: false, error: `Busy in state '${this.state}'` };
    }
    if (this.state === "speaking") {
      this.tts.stop();
    }
    this.lastError = null;
    this.lastTranscript = null;
    this.pendingStopAfterStart = false;
    this.isStartingCapture = true;
    this._clearStartTimeout();
    this.startTimeoutId = setTimeout(() => {
      if (this.isStartingCapture && this.state === "starting") {
        console.error("[voice-engine] Microphone startup timed out.");
        this.isStartingCapture = false;
        this.pendingStopAfterStart = false;
        this.audioCapture.cancelRecording();
        this.lastError =
          "Microphone did not start within 8 seconds. Check audio permissions and default input device.";
        this._setState("error");
      }
    }, 8000);
    this._setState("starting");
    this.audioCapture.startRecording();
    return { ok: true };
  }

  stopPushToTalk() {
    this._clearWakeAutoStop();
    if (this.isStartingCapture) {
      this._clearStartTimeout();
      this.pendingStopAfterStart = true;
      return { ok: true, cancelledBeforeStart: true };
    }
    if (this.state !== "recording") {
      return { ok: false, error: "Not currently recording." };
    }
    this._setState("transcribing");
    this.audioCapture.stopRecording();
    return { ok: true };
  }

  toggleListening() {
    if (this.state === "recording" || this.isStartingCapture) {
      return this.stopPushToTalk();
    }
    return this.startPushToTalk();
  }

  togglePushToTalk() {
    return this.toggleListening();
  }

  _handleWakeDetected() {
    if (this.state !== "listening" || this.microphone.muted) return;
    this._clearWakeAutoStop();
    const res = this.startPushToTalk();
    if (!res?.ok) return;
    this.wakeAutoStopTimer = setTimeout(() => {
      this.wakeAutoStopTimer = null;
      if (this.state === "recording") {
        this.stopPushToTalk();
      }
    }, 6000);
  }

  async _handleRecordedAudio(wavBuffer) {
    this._setState("transcribing");
    const idempotencyKey = crypto.randomUUID();
    try {
      const sttRes = await this.voiceApi.transcribeAudio(wavBuffer);
      const transcript = (sttRes?.transcript || "").trim();
      if (!transcript) {
        throw new Error("No speech recognized from recorded audio.");
      }

      this.lastTranscript = transcript;
      console.log("[voice-engine] Recognized text:", transcript);
      this.onVoiceTranscript?.({
        transcript,
        bytesReceived: sttRes.bytes_received,
      });

      this._setState("understanding");
      const lower = transcript.toLowerCase();
      const mentionsCalendar =
        /\b(meeting|schedule|calendar|block|appointment|event)\b/.test(lower);
      const mentionsTask =
        /\b(task|remind|todo|to-do|assignment|resume)\b/.test(lower);
      if (mentionsTask) {
        this._setState("creating_task");
      } else if (mentionsCalendar) {
        this._setState("scheduling_event");
      }

      let result;
      try {
        result = await this.voiceApi.sendTextCommand(transcript, {
          conversationId: this.activeConversationId,
          idempotencyKey,
        });
      } catch (cmdErr) {
        if (cmdErr?.status === 404 && this.activeConversationId) {
          console.warn(
            "[voice-engine] Clearing stale conversation ID and retrying cleanly:",
            this.activeConversationId
          );
          this.activeConversationId = null;
          result = await this.voiceApi.sendTextCommand(transcript, {
            conversationId: null,
            idempotencyKey,
          });
        } else {
          throw cmdErr;
        }
      }

      if (result.conversation_id) {
        this.activeConversationId = result.conversation_id;
      }

      if (result.calendar_event && this.state !== "scheduling_event") {
        this._setState("scheduling_event");
      } else if (result.task && this.state !== "creating_task") {
        this._setState("creating_task");
      }
      this._setState("saving");

      this.onVoiceResult?.(result);

      const speechText =
        result?.voice_confirmation || result?.assistant_message?.content;
      if (this.tts.enabled && speechText) {
        this._setState("speaking");
        await this.tts.speak(speechText);
        console.log("[voice-engine] TTS announcement finished.");
      }

      this._setState("completed");
      if (this.wakeWord.enabled && !this.wakeWord.paused) {
        setTimeout(() => {
          if (this.state === "completed" && this.wakeWord.enabled && !this.wakeWord.paused) {
            this._setState("listening");
          }
        }, 1500);
      }
    } catch (err) {
      console.error("[voice-engine] Pipeline failed:", err?.message || err);
      this.lastError = err?.message || "Voice command failed.";
      this._setState("failed");
    }
  }

  enableWakeWord(enabled, wakePhrase) {
    if (!enabled) {
      this.wakeWord.stop();
      this.audioCapture.stopWakeStream();
      if (this.state === "listening") {
        this._setState("idle");
      }
      return this.getStatus();
    }
    const res = this.wakeWord.start({ wakePhrase });
    if (res.requiresAudioFrames) {
      this.audioCapture.startWakeStream();
    }
    this._setState("listening");
    return this.getStatus();
  }

  pauseListening() {
    this._clearStartTimeout();
    this._clearWakeAutoStop();
    this.wakeWord.pause();
    this.tts.stop();
    if (this.isStartingCapture) {
      this.pendingStopAfterStart = true;
    } else if (this.state === "recording") {
      this.audioCapture.cancelRecording();
    }
    this._setState("paused");
    return this.getStatus();
  }

  resumeListening() {
    this.wakeWord.resume();
    this._setState(this.wakeWord.enabled ? "listening" : "idle");
    return this.getStatus();
  }

  setMuted(muted) {
    this.microphone.setMuted(muted);
    if (muted && (this.state === "recording" || this.isStartingCapture)) {
      this._clearStartTimeout();
      this._clearWakeAutoStop();
      if (this.isStartingCapture) {
        this.pendingStopAfterStart = true;
      } else {
        this.audioCapture.cancelRecording();
      }
      this._setState("paused");
    } else {
      this._emitState();
    }
    return this.getStatus();
  }

  setTtsEnabled(enabled) {
    this.tts.setEnabled(enabled);
    this._emitState();
    return this.getStatus();
  }

  dispose() {
    this._clearStartTimeout();
    this._clearWakeAutoStop();
    this.tts.stop();
    this.wakeWord.stop();
    this.audioCapture.dispose();
  }
}

module.exports = { VoiceEngine, VoiceController: VoiceEngine };
