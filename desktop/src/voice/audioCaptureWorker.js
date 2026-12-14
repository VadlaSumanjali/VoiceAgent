let activeStream = null;
let audioCtx = null;
let captureNode = null;
let sourceNode = null;
let workletUrl = null;
let recordedChunks = [];
let isRecording = false;
let isWakeStreaming = false;
let cancelPendingStart = false;
let wakeAccumulator = [];

const WORKLET_CODE = `
class VoxaPcmProcessor extends AudioWorkletProcessor {
  process(inputs) {
    const input = inputs[0];
    if (input && input[0] && input[0].length > 0) {
      this.port.postMessage(new Float32Array(input[0]));
    }
    return true;
  }
}
registerProcessor('voxa-pcm-processor', VoxaPcmProcessor);
`;

function encodeWav(floatSamples, sampleRate = 16000) {
  const buffer = new ArrayBuffer(44 + floatSamples.length * 2);
  const view = new DataView(buffer);

  function writeStr(offset, str) {
    for (let i = 0; i < str.length; i += 1) {
      view.setUint8(offset + i, str.charCodeAt(i));
    }
  }

  writeStr(0, "RIFF");
  view.setUint32(4, 36 + floatSamples.length * 2, true);
  writeStr(8, "WAVE");
  writeStr(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, "data");
  view.setUint32(40, floatSamples.length * 2, true);

  let offset = 44;
  for (let i = 0; i < floatSamples.length; i += 1) {
    const clamped = Math.max(-1, Math.min(1, floatSamples[i]));
    view.setInt16(
      offset,
      clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff,
      true
    );
    offset += 2;
  }
  return buffer;
}

function handlePcmChunk(floatChunk) {
  if (isRecording) {
    recordedChunks.push(floatChunk);
  }
  if (isWakeStreaming) {
    for (let i = 0; i < floatChunk.length; i += 1) {
      wakeAccumulator.push(floatChunk[i]);
    }
    while (wakeAccumulator.length >= 512) {
      const frame = wakeAccumulator.splice(0, 512);
      const pcm = new Int16Array(512);
      for (let i = 0; i < 512; i += 1) {
        const s = Math.max(-1, Math.min(1, frame[i]));
        pcm[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
      }
      window.audioWorkerBridge.sendWakeFrame(pcm.buffer);
    }
  }
}

function formatMicError(err) {
  const name = err?.name || "";
  if (name === "NotAllowedError" || name === "PermissionDeniedError") {
    return "Microphone access was denied. Allow microphone access for Voxa in Windows Privacy Settings and try again.";
  }
  if (name === "NotFoundError" || name === "DevicesNotFoundError") {
    return "No microphone device was found. Connect or enable an audio input device and try again.";
  }
  if (name === "NotReadableError" || name === "TrackStartError") {
    return "Microphone is currently busy or unavailable in another application.";
  }
  return err?.message || "Microphone initialization failed.";
}

async function acquireAudioStream() {
  try {
    return await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        sampleRate: 16000,
        echoCancellation: true,
        noiseSuppression: true,
      },
    });
  } catch (err) {
    if (
      err?.name === "OverconstrainedError" ||
      err?.name === "ConstraintNotSatisfiedError"
    ) {
      console.warn(
        "[audio-worker] Strict 16kHz mic constraints unsupported; falling back to default audio:",
        err.message
      );
      return navigator.mediaDevices.getUserMedia({ audio: true });
    }
    throw err;
  }
}

async function ensureMicStream() {
  const hasLiveTrack =
    activeStream &&
    activeStream.getAudioTracks().some((track) => track.readyState === "live");
  if (hasLiveTrack && audioCtx && audioCtx.state !== "closed" && captureNode) {
    if (audioCtx.state === "suspended") {
      await audioCtx.resume();
    }
    return activeStream;
  }

  if (activeStream || audioCtx) {
    stopPipeline();
  }

  try {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      throw new Error(
        "navigator.mediaDevices.getUserMedia is unavailable in this context."
      );
    }

    activeStream = await acquireAudioStream();
    window.audioWorkerBridge.reportMicStatus({
      permissionStatus: "granted",
      deviceAvailable: true,
      error: null,
    });

    activeStream.getAudioTracks().forEach((track) => {
      track.onended = () => {
        const wasRecording = isRecording;
        stopPipeline();
        const disconnectMsg = "Microphone disconnected during capture.";
        window.audioWorkerBridge.reportMicStatus({
          deviceAvailable: false,
          error: disconnectMsg,
        });
        if (wasRecording) {
          window.audioWorkerBridge.notifyRecordingError(disconnectMsg);
        }
      };
    });

    try {
      audioCtx = new AudioContext({ sampleRate: 16000 });
    } catch (ctxErr) {
      console.warn(
        "[audio-worker] 16kHz AudioContext fallback to system sample rate:",
        ctxErr?.message
      );
      audioCtx = new AudioContext();
    }
    if (audioCtx.state === "suspended") {
      await audioCtx.resume();
    }
    sourceNode = audioCtx.createMediaStreamSource(activeStream);

    let workletReady = false;
    if (audioCtx.audioWorklet) {
      try {
        workletUrl = URL.createObjectURL(
          new Blob([WORKLET_CODE], { type: "application/javascript" })
        );
        await audioCtx.audioWorklet.addModule(workletUrl);
        const workletNode = new AudioWorkletNode(audioCtx, "voxa-pcm-processor");
        workletNode.port.onmessage = (event) => {
          if (event.data) {
            handlePcmChunk(event.data);
          }
        };
        captureNode = workletNode;
        workletReady = true;
      } catch (workletErr) {
        console.warn("[audio-worker] AudioWorklet fallback to ScriptProcessorNode:", workletErr?.message);
      }
    }

    if (!workletReady) {
      const processor = audioCtx.createScriptProcessor(512, 1, 1);
      processor.onaudioprocess = (event) => {
        const copy = new Float32Array(event.inputBuffer.getChannelData(0));
        handlePcmChunk(copy);
      };
      captureNode = processor;
    }

    sourceNode.connect(captureNode);
    captureNode.connect(audioCtx.destination);
    return activeStream;
  } catch (err) {
    stopPipeline();
    const denied =
      err?.name === "NotAllowedError" || err?.name === "PermissionDeniedError";
    const friendlyMsg = formatMicError(err);
    window.audioWorkerBridge.reportMicStatus({
      permissionStatus: denied ? "denied" : "unknown",
      deviceAvailable:
        err?.name !== "NotFoundError" && err?.name !== "DevicesNotFoundError",
      error: friendlyMsg,
    });
    throw new Error(friendlyMsg);
  }
}

function stopPipeline() {
  isRecording = false;
  isWakeStreaming = false;
  recordedChunks = [];
  wakeAccumulator = [];
  if (captureNode) {
    try {
      captureNode.disconnect();
    } catch {
      // Ignore disconnect errors
    }
    captureNode = null;
  }
  if (sourceNode) {
    try {
      sourceNode.disconnect();
    } catch {
      // Ignore
    }
    sourceNode = null;
  }
  if (workletUrl) {
    URL.revokeObjectURL(workletUrl);
    workletUrl = null;
  }
  if (audioCtx) {
    audioCtx.close().catch(() => {});
    audioCtx = null;
  }
  if (activeStream) {
    activeStream.getTracks().forEach((t) => t.stop());
    activeStream = null;
  }
}

window.audioWorkerBridge.onCommand(async (cmd) => {
  if (cmd.action === "start-recording") {
    cancelPendingStart = false;
    try {
      recordedChunks = [];
      await ensureMicStream();
      if (cancelPendingStart) {
        cancelPendingStart = false;
        if (!isWakeStreaming) stopPipeline();
        return;
      }
      isRecording = true;
      window.audioWorkerBridge.notifyRecordingStarted();
    } catch (err) {
      window.audioWorkerBridge.notifyRecordingError(
        err?.message || "Cannot access microphone."
      );
    }
  } else if (cmd.action === "stop-recording") {
    cancelPendingStart = true;
    if (recordedChunks.length === 0) {
      await new Promise((resolve) => setTimeout(resolve, 65));
    }
    isRecording = false;
    const sampleRate = audioCtx?.sampleRate || 16000;
    const totalLength = recordedChunks.reduce((acc, c) => acc + c.length, 0);
    const merged = new Float32Array(totalLength);
    let offset = 0;
    let peak = 0;
    for (const chunk of recordedChunks) {
      merged.set(chunk, offset);
      offset += chunk.length;
      for (let i = 0; i < chunk.length; i += 1) {
        const abs = Math.abs(chunk[i]);
        if (abs > peak) peak = abs;
      }
    }
    recordedChunks = [];
    if (!isWakeStreaming) {
      stopPipeline();
    }
    if (totalLength === 0) {
      console.warn("[audio-worker] Stop requested with 0 PCM samples captured.");
      window.audioWorkerBridge.notifyRecordingError(
        "No audio data was captured. Wait a moment while speaking before stopping."
      );
      return;
    }
    const wavBuffer = encodeWav(merged, sampleRate);
    console.log(
      `[audio-worker] Encoded ${wavBuffer.byteLength} bytes WAV (${totalLength} samples @ ${sampleRate}Hz, peak=${peak.toFixed(4)}).`
    );
    window.audioWorkerBridge.sendRecordedAudio(wavBuffer);
  } else if (cmd.action === "cancel-recording") {
    cancelPendingStart = true;
    isRecording = false;
    recordedChunks = [];
    if (!isWakeStreaming) {
      stopPipeline();
    }
  } else if (cmd.action === "start-wake-stream") {
    try {
      await ensureMicStream();
      isWakeStreaming = true;
    } catch {
      isWakeStreaming = false;
    }
  } else if (cmd.action === "stop-wake-stream") {
    isWakeStreaming = false;
    if (!isRecording) {
      stopPipeline();
    }
  } else if (cmd.action === "release-all") {
    cancelPendingStart = true;
    stopPipeline();
  }
});
