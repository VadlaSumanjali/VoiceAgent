const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("audioWorkerBridge", {
  onCommand: (callback) => {
    ipcRenderer.on("audio-worker:command", (_event, payload) =>
      callback(payload)
    );
  },
  reportMicStatus: (status) =>
    ipcRenderer.send("audio-worker:mic-status", status),
  notifyRecordingStarted: () =>
    ipcRenderer.send("audio-worker:recording-started"),
  notifyRecordingError: (message) =>
    ipcRenderer.send("audio-worker:recording-error", message),
  sendRecordedAudio: (wavArrayBuffer) =>
    ipcRenderer.send("audio-worker:recorded-audio", wavArrayBuffer),
  sendWakeFrame: (pcmArrayBuffer) =>
    ipcRenderer.send("audio-worker:wake-frame", pcmArrayBuffer),
});
