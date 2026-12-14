const { BrowserWindow, ipcMain } = require("electron");
const path = require("path");

class AudioCaptureService {
  constructor({
    onMicStatus,
    onRecordingStarted,
    onRecordingError,
    onRecordedAudio,
    onWakeFrame,
  }) {
    this.workerWindow = null;
    this.isWorkerReady = false;
    this.pendingCommands = [];
    this.onMicStatus = onMicStatus;
    this.onRecordingStarted = onRecordingStarted;
    this.onRecordingError = onRecordingError;
    this.onRecordedAudio = onRecordedAudio;
    this.onWakeFrame = onWakeFrame;
    this._boundListeners = false;
  }

  init() {
    if (!this._boundListeners) {
      this._boundListeners = true;
      ipcMain.on("audio-worker:mic-status", (_e, status) => {
        this.onMicStatus?.(status);
      });
      ipcMain.on("audio-worker:recording-started", () => {
        this.onRecordingStarted?.();
      });
      ipcMain.on("audio-worker:recording-error", (_e, msg) => {
        this.onRecordingError?.(msg);
      });
      ipcMain.on("audio-worker:recorded-audio", (_e, wavBuffer) => {
        this.onRecordedAudio?.(Buffer.from(wavBuffer));
      });
      ipcMain.on("audio-worker:wake-frame", (_e, pcmBuffer) => {
        this.onWakeFrame?.(Buffer.from(pcmBuffer));
      });
    }

    if (this.workerWindow && !this.workerWindow.isDestroyed()) {
      return;
    }

    this.isWorkerReady = false;
    this.workerWindow = new BrowserWindow({
      show: false,
      width: 300,
      height: 200,
      skipTaskbar: true,
      webPreferences: {
        preload: path.resolve(__dirname, "audioCaptureWorkerPreload.js"),
        contextIsolation: true,
        nodeIntegration: false,
        sandbox: true,
        backgroundThrottling: false,
      },
    });

    this.workerWindow.webContents.on(
      "console-message",
      (_event, level, message, line, sourceId) => {
        if (level >= 2) {
          console.warn(
            `[audio-capture-worker] (${level}) ${message} (${sourceId}:${line})`
          );
        }
      }
    );

    this.workerWindow.webContents.on(
      "did-fail-load",
      (_event, errorCode, errorDescription) => {
        console.error(
          `[audio-capture] Worker failed to load (${errorCode}): ${errorDescription}`
        );
        this.isWorkerReady = false;
        this.pendingCommands = [];
        this.onRecordingError?.(
          `Audio capture worker failed to load (${errorDescription}).`
        );
      }
    );

    this.workerWindow.webContents.on("render-process-gone", (_event, details) => {
      console.error("[audio-capture] Worker process exited:", details?.reason);
      this.isWorkerReady = false;
      this.pendingCommands = [];
      this.workerWindow = null;
      this.onRecordingError?.(
        `Audio capture worker crashed (${details?.reason || "unknown"}). Please try recording again.`
      );
    });

    this.workerWindow.webContents.once("did-finish-load", () => {
      console.log("[audio-capture] Hidden audio capture worker ready.");
      this.isWorkerReady = true;
      const queued = this.pendingCommands.splice(0);
      for (const action of queued) {
        if (this.workerWindow && !this.workerWindow.isDestroyed()) {
          this.workerWindow.webContents.send("audio-worker:command", { action });
        }
      }
    });

    this.workerWindow.loadFile(
      path.resolve(__dirname, "audioCaptureWorker.html")
    );
  }

  _sendCommand(action) {
    this.init();
    if (!this.isWorkerReady) {
      this.pendingCommands.push(action);
      return;
    }
    if (this.workerWindow && !this.workerWindow.isDestroyed()) {
      this.workerWindow.webContents.send("audio-worker:command", { action });
    }
  }

  startRecording() {
    this._sendCommand("start-recording");
  }

  stopRecording() {
    this._sendCommand("stop-recording");
  }

  cancelRecording() {
    this._sendCommand("cancel-recording");
  }

  startWakeStream() {
    this._sendCommand("start-wake-stream");
  }

  stopWakeStream() {
    this._sendCommand("stop-wake-stream");
  }

  dispose() {
    this.pendingCommands = [];
    this.isWorkerReady = false;
    if (this.workerWindow && !this.workerWindow.isDestroyed()) {
      this.workerWindow.webContents.send("audio-worker:command", {
        action: "release-all",
      });
      this.workerWindow.destroy();
      this.workerWindow = null;
    }
  }
}

module.exports = { AudioCaptureService };
