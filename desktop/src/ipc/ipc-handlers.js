const { BrowserWindow, Notification, ipcMain } = require("electron");

const VALID_ASSISTANT_STATES = new Set(["idle", "listening", "paused"]);

function isTrustedIpcOrigin(url = "") {
  try {
    const parsed = new URL(url);
    const schemeHost = `${parsed.protocol}//${parsed.host}`.toLowerCase();
    return (
      schemeHost === "http://127.0.0.1:5173" ||
      schemeHost === "http://localhost:5173" ||
      schemeHost === "app://voxa"
    );
  } catch {
    return false;
  }
}

function assertTrustedSender(event) {
  const url = event?.senderFrame?.url || event?.sender?.getURL?.() || "";
  if (!isTrustedIpcOrigin(url)) {
    throw new Error(`Unauthorized IPC sender origin: ${url || "(unknown)"}`);
  }
}

function registerIpcHandlers({
  app,
  getDesktopStatus,
  setAssistantState,
  hideMainWindow,
  exitApplication,
  restartBackend,
  updateShortcut,
  voiceEngine,
  authService,
  onAuthenticated,
}) {
  const handleTrusted = (channel, handler) => {
    ipcMain.handle(channel, (event, ...args) => {
      assertTrustedSender(event);
      return handler(event, ...args);
    });
  };

  handleTrusted("desktop:get-app-info", () => ({
    isElectron: true,
    appName: "Voxa",
    version: app.getVersion(),
    platform: process.platform,
    versions: {
      electron: process.versions.electron,
      chrome: process.versions.chrome,
      node: process.versions.node,
    },
  }));

  handleTrusted("desktop:get-status", () => getDesktopStatus());

  handleTrusted("desktop:set-assistant-state", (_event, nextState) => {
    if (!VALID_ASSISTANT_STATES.has(nextState)) {
      throw new Error(`Unsupported assistant state: ${String(nextState)}`);
    }
    if (nextState === "paused") {
      voiceEngine?.pauseListening();
    } else if (nextState === "listening") {
      voiceEngine?.resumeListening();
    }
    return setAssistantState(nextState, "renderer");
  });

  handleTrusted("desktop:hide-to-tray", () => {
    hideMainWindow();
    return { hidden: true };
  });

  handleTrusted("window:minimize", (event) => {
    const win = BrowserWindow.fromWebContents(event.sender);
    win?.minimize();
    return { minimized: true };
  });

  handleTrusted("window:toggle-maximize", (event) => {
    const win = BrowserWindow.fromWebContents(event.sender);
    if (!win) return { maximized: false };
    if (win.isMaximized()) {
      win.unmaximize();
      return { maximized: false };
    }
    win.maximize();
    return { maximized: true };
  });

  handleTrusted("window:is-maximized", (event) => {
    const win = BrowserWindow.fromWebContents(event.sender);
    return { maximized: Boolean(win?.isMaximized()) };
  });

  handleTrusted("desktop:exit-app", async () => {
    await exitApplication();
    return { exiting: true };
  });

  handleTrusted("desktop:restart-backend", async () => {
    const ok = await restartBackend();
    return { restarted: ok };
  });

  handleTrusted("desktop:update-shortcut", (_event, accelerator) => {
    if (typeof accelerator !== "string" || accelerator.length > 64) {
      throw new Error("Invalid shortcut accelerator.");
    }
    return updateShortcut(accelerator.trim());
  });

  // Voice IPC handlers
  handleTrusted("voice:get-status", () => voiceEngine.getStatus());
  handleTrusted("voice:toggle-listening", () => voiceEngine.toggleListening());
  handleTrusted("voice:stop-speaking", () => {
    voiceEngine.tts.stop();
    return voiceEngine.getStatus();
  });
  handleTrusted("voice:set-muted", (_e, muted) =>
    voiceEngine.setMuted(Boolean(muted))
  );
  handleTrusted("voice:set-tts-enabled", (_e, enabled) =>
    voiceEngine.setTtsEnabled(Boolean(enabled))
  );
  handleTrusted("voice:set-wake-word", (_e, payload = {}) =>
    voiceEngine.enableWakeWord(Boolean(payload.enabled), payload.wakePhrase)
  );
  handleTrusted("voice:set-active-conversation", (_e, conversationId) => {
    voiceEngine.setActiveConversationId(conversationId || null);
    return { activeConversationId: voiceEngine.activeConversationId };
  });

  // Desktop notifications & Windows startup settings
  handleTrusted("desktop:notify", (_e, payload = {}) => {
    if (!Notification.isSupported()) {
      return { shown: false, reason: "Notifications not supported on this OS." };
    }
    const n = new Notification({
      title: String(payload.title || "Voxa").slice(0, 120),
      body: String(payload.body || "").slice(0, 500),
    });
    n.show();
    return { shown: true };
  });

  handleTrusted("desktop:get-startup", () => {
    if (process.platform !== "win32" && process.platform !== "darwin") {
      return { openAtLogin: false, supported: false };
    }
    const settings = app.getLoginItemSettings();
    return { openAtLogin: Boolean(settings.openAtLogin), supported: true };
  });

  handleTrusted("desktop:set-startup", (_e, enabled) => {
    if (process.platform !== "win32" && process.platform !== "darwin") {
      return { openAtLogin: false, supported: false };
    }
    app.setLoginItemSettings({ openAtLogin: Boolean(enabled) });
    const settings = app.getLoginItemSettings();
    return { openAtLogin: Boolean(settings.openAtLogin), supported: true };
  });

  // DPAPI-backed Authentication IPC handlers (refresh_token stays in Main only)
  handleTrusted("auth:get-status", async () => {
    if (!authService) {
      return { reachable: false, auth_required: false, storage_backend: "local", supabase_configured: false };
    }
    return authService.getAuthStatus();
  });

  handleTrusted("auth:get-session", async () => {
    if (!authService) {
      return { authenticated: false, access_token: null, expires_at: null, user: null };
    }
    return authService.restoreSession();
  });

  handleTrusted("auth:signup", async (_e, payload = {}) => {
    if (!authService) {
      throw new Error("Desktop auth service is unavailable.");
    }
    const res = await authService.signup(payload);
    if (res?.authenticated && typeof onAuthenticated === "function") {
      onAuthenticated(res);
    }
    return res;
  });

  handleTrusted("auth:login", async (_e, payload = {}) => {
    if (!authService) {
      throw new Error("Desktop auth service is unavailable.");
    }
    voiceEngine?.setActiveConversationId(null);
    const res = await authService.login(payload);
    if (res?.authenticated && typeof onAuthenticated === "function") {
      onAuthenticated(res);
    }
    return res;
  });

  handleTrusted("auth:refresh", async () => {
    if (!authService) {
      throw new Error("Desktop auth service is unavailable.");
    }
    return authService.refreshSession();
  });

  handleTrusted("auth:logout", async () => {
    voiceEngine?.setActiveConversationId(null);
    if (!authService) {
      return { authenticated: false, access_token: null, expires_at: null, user: null };
    }
    return authService.logout();
  });

  handleTrusted("auth:switch-account", async () => {
    voiceEngine?.setActiveConversationId(null);
    if (!authService) {
      return { authenticated: false, access_token: null, expires_at: null, user: null };
    }
    return authService.switchAccount();
  });
}

module.exports = { registerIpcHandlers, assertTrustedSender, isTrustedIpcOrigin };
