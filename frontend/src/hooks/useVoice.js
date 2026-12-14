import { useCallback, useEffect, useRef, useState } from "react";
import { useApp } from "../context/AppContext";
import { api } from "../services/apiClient";
import { voiceService } from "../services/voiceService";

const SUPPORTED_BROWSER_MIMES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/mp4",
  "audio/ogg;codecs=opus",
];

function formatBrowserMicError(err) {
  const name = err?.name || "";
  if (name === "NotAllowedError" || name === "PermissionDeniedError") {
    return "Microphone permission denied. Allow microphone access in your browser/OS settings.";
  }
  if (name === "NotFoundError" || name === "DevicesNotFoundError") {
    return "No microphone input device detected.";
  }
  if (name === "NotReadableError" || name === "TrackStartError") {
    return "Microphone is busy in another application.";
  }
  return err?.message || "Failed to access microphone.";
}

export function useVoice() {
  const {
    appInfo,
    healthState,
    voiceStatus,
    setVoiceStatus,
    liveTranscript,
    setLiveTranscript,
    lastVoiceResult,
    setLastVoiceResult,
    assistantState,
  } = useApp();

  const [actionError, setActionError] = useState(null);
  const [backendVoice, setBackendVoice] = useState(null);
  const [browserVoiceState, setBrowserVoiceState] = useState(null);
  const recorderRef = useRef(null);
  const streamRef = useRef(null);
  const chunksRef = useRef([]);
  const lockRef = useRef(false);

  const isDesktop = Boolean(appInfo?.isElectron);

  useEffect(() => {
    voiceService
      .getBackendStatus()
      .then((res) => setBackendVoice(res))
      .catch((err) =>
        setBackendVoice({
          stt_configured: false,
          error: err?.message || "Voice backend unavailable",
        })
      );
  }, [healthState.connected]);

  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
      }
    };
  }, []);

  const voiceState =
    browserVoiceState || voiceStatus?.voiceState || assistantState || "idle";
  const isRecording = voiceState === "recording";
  const isSpeaking = voiceState === "speaking";
  const isMuted = Boolean(voiceStatus?.microphone?.muted);
  const lastError = actionError || voiceStatus?.lastError || null;
  const lastTranscript = liveTranscript || voiceStatus?.lastTranscript || null;

  const stopBrowserStream = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
  }, []);

  const toggleBrowserRecording = useCallback(async () => {
    if (recorderRef.current && recorderRef.current.state === "recording") {
      console.log("[voice-web] Stopping browser MediaRecorder...");
      setBrowserVoiceState("transcribing");
      recorderRef.current.stop();
      return { ok: true };
    }

    if (
      lockRef.current ||
      browserVoiceState === "transcribing" ||
      browserVoiceState === "understanding" ||
      browserVoiceState === "creating_task" ||
      browserVoiceState === "scheduling_event" ||
      browserVoiceState === "saving" ||
      browserVoiceState === "executing_tool"
    ) {
      return { ok: false, error: `Busy in state '${browserVoiceState || "starting"}'` };
    }

    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      const msg = "Microphone capture (MediaRecorder) is unavailable in this browser context.";
      setActionError(msg);
      setBrowserVoiceState("error");
      return { ok: false, error: msg };
    }

    lockRef.current = true;
    setActionError(null);
    setLiveTranscript(null);
    setLastVoiceResult(null);
    setBrowserVoiceState("starting");

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];

      const mimeType =
        SUPPORTED_BROWSER_MIMES.find((m) => MediaRecorder.isTypeSupported(m)) || "";
      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);
      recorderRef.current = recorder;

      recorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      };

      recorder.onerror = (event) => {
        const msg = event?.error?.message || "Audio recording failed.";
        console.error("[voice-web] MediaRecorder error:", msg);
        stopBrowserStream();
        recorderRef.current = null;
        lockRef.current = false;
        setActionError(msg);
        setBrowserVoiceState("failed");
      };

      recorder.onstop = async () => {
        stopBrowserStream();
        const usedMime = recorder.mimeType || mimeType || "audio/webm";
        const ext = usedMime.includes("mp4") ? "mp4" : usedMime.includes("ogg") ? "ogg" : "webm";
        const blob = new Blob(chunksRef.current, { type: usedMime });
        chunksRef.current = [];
        recorderRef.current = null;
        lockRef.current = false;

        console.log(`[voice-web] Captured ${blob.size} bytes (${usedMime}).`);
        if (blob.size === 0) {
          setActionError("No audio data recorded. Speak briefly before stopping.");
          setBrowserVoiceState("failed");
          return;
        }

        try {
          setBrowserVoiceState("transcribing");
          const sttRes = await api.transcribeVoiceAudio(blob, `command.${ext}`);
          const transcript = (sttRes?.transcript || "").trim();
          if (!transcript) {
            throw new Error("No intelligible speech recognized.");
          }
          setLiveTranscript(transcript);
          setBrowserVoiceState("understanding");
          if (/\b(task|remind|todo|to-do|assignment|resume)\b/i.test(transcript)) {
            setBrowserVoiceState("creating_task");
          } else if (/\b(meeting|schedule|calendar|block|appointment|event)\b/i.test(transcript)) {
            setBrowserVoiceState("scheduling_event");
          }
          const idempotencyKey =
            typeof crypto !== "undefined" && crypto.randomUUID
              ? crypto.randomUUID()
              : `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
          const cmdRes = await api.sendChat({
            message: transcript,
            source: "voice",
            idempotency_key: idempotencyKey,
          });
          setBrowserVoiceState("saving");
          setLastVoiceResult({ ...cmdRes, transcript });
          setBrowserVoiceState("completed");
        } catch (err) {
          console.error("[voice-web] Pipeline failed:", err?.message || err);
          setActionError(err?.message || "Voice command failed.");
          setBrowserVoiceState("failed");
        }
      };

      recorder.start(250);
      lockRef.current = false;
      console.log("[voice-web] Recording started with MIME:", recorder.mimeType || "default");
      setBrowserVoiceState("recording");
      return { ok: true };
    } catch (err) {
      lockRef.current = false;
      stopBrowserStream();
      const msg = formatBrowserMicError(err);
      console.error("[voice-web] Mic error:", msg);
      setActionError(msg);
      setBrowserVoiceState("failed");
      return { ok: false, error: msg };
    }
  }, [browserVoiceState, setLastVoiceResult, setLiveTranscript, stopBrowserStream]);

  const toggleListening = useCallback(async () => {
    setActionError(null);
    if (!isDesktop) {
      return toggleBrowserRecording();
    }
    const res = await voiceService.toggleListening();
    if (res && res.ok === false && res.error) {
      setActionError(res.error);
    }
    return res;
  }, [isDesktop, toggleBrowserRecording]);

  const toggleMute = useCallback(async () => {
    setActionError(null);
    const next = await voiceService.setMuted(!isMuted);
    if (next) setVoiceStatus(next);
    return next;
  }, [isMuted, setVoiceStatus]);

  const stopSpeaking = useCallback(async () => {
    const next = await voiceService.stopSpeaking();
    if (next) setVoiceStatus(next);
    return next;
  }, [setVoiceStatus]);

  const clearError = useCallback(() => {
    setActionError(null);
    if (browserVoiceState === "error" || browserVoiceState === "failed") {
      setBrowserVoiceState(null);
    }
  }, [browserVoiceState]);

  return {
    isDesktop,
    voiceState,
    isRecording,
    isSpeaking,
    isMuted,
    lastError,
    lastTranscript,
    lastVoiceResult,
    microphone: voiceStatus?.microphone || {},
    wakeWord: voiceStatus?.wakeWord || {},
    ttsEnabled: Boolean(voiceStatus?.ttsEnabled ?? true),
    backendVoice,
    toggleListening,
    toggleMute,
    stopSpeaking,
    clearError,
  };
}
