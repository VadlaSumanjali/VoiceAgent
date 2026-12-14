const { contextBridge, ipcRenderer } = require("electron");

function subscribe(channel, callback) {
  if (typeof callback !== "function") {
    return () => {};
  }
  const listener = (_event, payload) => callback(payload);
  ipcRenderer.on(channel, listener);
  return () => {
    ipcRenderer.removeListener(channel, listener);
  };
}

const desktopApi = {
  getAppInfo: () => ipcRenderer.invoke("desktop:get-app-info"),
  getDesktopStatus: () => ipcRenderer.invoke("desktop:get-status"),
  setAssistantState: (nextState) =>
    ipcRenderer.invoke("desktop:set-assistant-state", nextState),
  hideToTray: () => ipcRenderer.invoke("desktop:hide-to-tray"),
  exitApplication: () => ipcRenderer.invoke("desktop:exit-app"),
  restartBackend: () => ipcRenderer.invoke("desktop:restart-backend"),
  updateShortcut: (accelerator) =>
    ipcRenderer.invoke("desktop:update-shortcut", accelerator),

  // Window controls
  minimizeWindow: () => ipcRenderer.invoke("window:minimize"),
  toggleMaximizeWindow: () => ipcRenderer.invoke("window:toggle-maximize"),
  isWindowMaximized: () => ipcRenderer.invoke("window:is-maximized"),

  // Voice & Wake-Word IPC
  getVoiceStatus: () => ipcRenderer.invoke("voice:get-status"),
  toggleListening: () => ipcRenderer.invoke("voice:toggle-listening"),
  togglePushToTalk: () => ipcRenderer.invoke("voice:toggle-listening"),
  stopSpeaking: () => ipcRenderer.invoke("voice:stop-speaking"),
  setMicMuted: (muted) => ipcRenderer.invoke("voice:set-muted", muted),
  setTtsEnabled: (enabled) => ipcRenderer.invoke("voice:set-tts-enabled", enabled),
  setWakeWordEnabled: (enabled, wakePhrase) =>
    ipcRenderer.invoke("voice:set-wake-word", { enabled, wakePhrase }),
  setActiveConversationId: (conversationId) =>
    ipcRenderer.invoke("voice:set-active-conversation", conversationId),

  // Desktop Notifications & Startup
  showDesktopNotification: (title, body) =>
    ipcRenderer.invoke("desktop:notify", { title, body }),
  getStartupSetting: () => ipcRenderer.invoke("desktop:get-startup"),
  setStartupSetting: (enabled) =>
    ipcRenderer.invoke("desktop:set-startup", enabled),

  onAssistantStateChanged: (callback) =>
    subscribe("desktop:assistant-state-changed", callback),
  onShortcutTriggered: (callback) =>
    subscribe("desktop:shortcut-triggered", callback),
  onBackendStatusChanged: (callback) =>
    subscribe("desktop:backend-status-changed", callback),
  onVoiceStatusChanged: (callback) =>
    subscribe("voice:status-changed", callback),
  onVoiceTranscript: (callback) => subscribe("voice:transcript", callback),
  onVoiceResult: (callback) => subscribe("voice:result", callback),
  onWindowMaximizedChanged: (callback) =>
    subscribe("window:maximized-changed", callback),
  onNavigate: (callback) => subscribe("desktop:navigate", callback),

  // Authentication IPC (refresh_token never exposed to renderer)
  authGetStatus: () => ipcRenderer.invoke("auth:get-status"),
  authGetSession: () => ipcRenderer.invoke("auth:get-session"),
  authSignup: (payload) => ipcRenderer.invoke("auth:signup", payload),
  authLogin: (payload) => ipcRenderer.invoke("auth:login", payload),
  authRefresh: () => ipcRenderer.invoke("auth:refresh"),
  authLogout: () => ipcRenderer.invoke("auth:logout"),
  authSwitchAccount: () => ipcRenderer.invoke("auth:switch-account"),
  onAuthSessionChanged: (callback) => subscribe("auth:session-changed", callback),
  onAuthSessionExpired: (callback) => subscribe("auth:session-expired", callback),
};

contextBridge.exposeInMainWorld("voxaDesktop", desktopApi);
contextBridge.exposeInMainWorld("assistantDesktop", desktopApi);
