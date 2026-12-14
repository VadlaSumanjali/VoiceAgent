const { app, net, protocol, session, systemPreferences } = require("electron");
const path = require("path");
const { pathToFileURL } = require("url");
const { BackendManager } = require("./src/lifecycle/backend-manager");
const { createMainWindow } = require("./src/windows/main-window");
const { TrayManager } = require("./src/tray/tray-manager");
const { ShortcutManager } = require("./src/shortcuts/shortcut-manager");
const { registerIpcHandlers } = require("./src/ipc/ipc-handlers");
const { VoiceEngine } = require("./src/voice/voiceEngine");
const { DesktopAuthService } = require("./src/security/auth-service");

const isDev =
  process.env.NODE_ENV !== "production" && !app.isPackaged;
const ICON_PATH = path.resolve(__dirname, "build", "icon.png");

protocol.registerSchemesAsPrivileged([
  {
    scheme: "app",
    privileges: {
      standard: true,
      secure: true,
      supportFetchAPI: true,
      corsEnabled: true,
    },
  },
]);

// Ensure only one desktop instance runs at a time.
const gotSingleInstanceLock = app.requestSingleInstanceLock();
if (!gotSingleInstanceLock) {
  app.exit(0);
}

let mainWindow = null;
let trayManager = null;
let shortcutManager = null;
let backendManager = null;
let voiceEngine = null;
let authService = null;
let assistantState = "idle";
const isQuittingRef = { current: false };

function sendToRenderer(channel, payload) {
  if (mainWindow && !mainWindow.isDestroyed() && mainWindow.webContents) {
    mainWindow.webContents.send(channel, payload);
  }
}

function showMainWindow(route = null) {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  if (mainWindow.isMinimized()) {
    mainWindow.restore();
  }
  mainWindow.show();
  mainWindow.focus();
  if (route) {
    sendToRenderer("desktop:navigate", route);
  }
}

function hideMainWindow() {
  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.hide();
  }
}

function setAssistantState(nextState, source = "desktop") {
  assistantState = nextState;
  trayManager?.refreshMenu();
  const payload = { assistantState, source };
  sendToRenderer("desktop:assistant-state-changed", payload);
  return payload;
}

function getDesktopStatus() {
  return {
    assistantState,
    shortcut: shortcutManager
      ? shortcutManager.getStatus()
      : {
        accelerator: "CommandOrControl+Space",
        registered: false,
        lastTriggeredAt: null,
        error: null,
      },
    backend: backendManager
      ? backendManager.getStatus()
      : { status: "stopped", managedByDesktop: false, pid: null, lastError: null },
    trayAvailable: Boolean(trayManager?.tray),
  };
}

let hasCleanedUp = false;

async function performCleanShutdown() {
  if (hasCleanedUp) return;
  isQuittingRef.current = true;
  hasCleanedUp = true;

  shortcutManager?.unregisterAll();
  voiceEngine?.dispose();
  trayManager?.destroy();
  await backendManager?.stop();

  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.destroy();
  }
  app.quit();
}

app.on("second-instance", () => {
  showMainWindow();
});

// Keep background tray process alive when all windows are closed/hidden.
app.on("window-all-closed", (event) => {
  if (!isQuittingRef.current) {
    event.preventDefault();
  }
});

app.on("before-quit", (event) => {
  if (!hasCleanedUp) {
    event.preventDefault();
    performCleanShutdown();
  }
});

if (gotSingleInstanceLock) {
  app.whenReady().then(async () => {
    if (process.platform === "win32") {
      app.setAppUserModelId("com.voxa.assistant");
    }

    function isTrustedMediaOrigin(originOrUrl = "") {
      return (
        originOrUrl === "" ||
        originOrUrl === "null" ||
        originOrUrl.startsWith("http://127.0.0.1:5173") ||
        originOrUrl.startsWith("http://localhost:5173") ||
        originOrUrl.startsWith("app://voxa") ||
        originOrUrl.startsWith("file://")
      );
    }

    // Explicitly grant local media/microphone permissions for Voxa's renderer & audio capture worker.
    session.defaultSession.setPermissionCheckHandler(
      (webContents, permission, requestingOrigin) => {
        if (permission === "media" || permission === "audioCapture") {
          const wcUrl = webContents ? webContents.getURL() : "";
          return isTrustedMediaOrigin(requestingOrigin) && isTrustedMediaOrigin(wcUrl);
        }
        return false;
      }
    );

    session.defaultSession.setPermissionRequestHandler(
      (webContents, permission, callback) => {
        if (permission === "media" || permission === "audioCapture") {
          const url = webContents ? webContents.getURL() : "";
          const allowed = isTrustedMediaOrigin(url);
          if (!allowed) {
            console.warn("[desktop] Denied media permission for untrusted URL:", url);
          }
          callback(allowed);
          return;
        }
        callback(false);
      }
    );

    if (process.platform === "win32" || process.platform === "darwin") {
      const micAccess = systemPreferences.getMediaAccessStatus("microphone");
      console.log("[desktop] OS microphone access status:", micAccess);
    }

    if (!isDev) {
      const distDir = app.isPackaged
        ? path.join(process.resourcesPath, "frontend", "dist")
        : path.resolve(__dirname, "../frontend/dist");
      protocol.handle("app", async (request) => {
        const reqUrl = new URL(request.url);
        let relPath = decodeURIComponent(reqUrl.pathname);
        if (relPath === "/" || relPath === "") {
          relPath = "/index.html";
        }
        const resolved = path.resolve(distDir, `.${relPath}`);
        if (!resolved.startsWith(distDir)) {
          return new Response("Forbidden", { status: 403 });
        }
        const upstream = await net.fetch(pathToFileURL(resolved).toString());
        const headers = new Headers(upstream.headers);
        headers.set(
          "Content-Security-Policy",
          "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self' http://127.0.0.1:8000 http://localhost:8000; object-src 'none'; base-uri 'self'; frame-ancestors 'none';"
        );
        return new Response(upstream.body, {
          status: upstream.status,
          statusText: upstream.statusText,
          headers,
        });
      });
    }

    backendManager = new BackendManager({
      host: "127.0.0.1",
      port: 8000,
      onStatusChange: (status) => {
        sendToRenderer("desktop:backend-status-changed", status);
      },
    });

    authService = new DesktopAuthService({
      backendUrl: "http://127.0.0.1:8000",
      onSessionChange: (sessionPayload) => {
        sendToRenderer("auth:session-changed", sessionPayload);
      },
      onSessionExpired: (detail) => {
        sendToRenderer("auth:session-expired", detail);
      },
    });

    voiceEngine = new VoiceEngine({
      backendUrl: "http://127.0.0.1:8000",
      getAccessToken: () => authService.getValidAccessToken(),
      onAuthRefresh: () => authService.refreshSession(),
      onStateChange: (voiceStatus) => {
        const mapped =
          voiceStatus.voiceState === "paused"
            ? "paused"
            : voiceStatus.voiceState === "idle" ||
              voiceStatus.voiceState === "completed" ||
              voiceStatus.voiceState === "failed" ||
              voiceStatus.voiceState === "error"
              ? "idle"
              : "listening";
        assistantState = mapped;
        trayManager?.refreshMenu();
        sendToRenderer("voice:status-changed", voiceStatus);
        sendToRenderer("desktop:assistant-state-changed", {
          assistantState: mapped,
          source: "voice-engine",
        });
      },
      onVoiceTranscript: (payload) => {
        sendToRenderer("voice:transcript", payload);
      },
      onVoiceResult: (result) => {
        sendToRenderer("voice:result", result);
      },
    });

    shortcutManager = new ShortcutManager({
      defaultAccelerator: "CommandOrControl+Space",
      onTrigger: (info) => {
        voiceEngine.toggleListening();
        showMainWindow("/assistant");
        sendToRenderer("desktop:shortcut-triggered", info);
      },
    });

    trayManager = new TrayManager({
      iconPath: ICON_PATH,
      getAssistantState: () => assistantState,
      onOpenAssistant: () => showMainWindow("/"),
      onStartListening: () => {
        if (!voiceEngine.wakeWord.enabled) {
          voiceEngine.enableWakeWord(true);
        } else {
          voiceEngine.resumeListening();
        }
        return setAssistantState("listening", "tray");
      },
      onPauseListening: () => {
        voiceEngine.pauseListening();
        return setAssistantState("paused", "tray");
      },
      onOpenSettings: () => showMainWindow("/settings"),
      onExitApp: () => performCleanShutdown(),
    });

    async function hydrateUserSettings(accessToken = null) {
      try {
        const headers = { Connection: "close" };
        if (accessToken) {
          headers.Authorization = `Bearer ${accessToken}`;
        }
        const res = await fetch("http://127.0.0.1:8000/api/settings", {
          headers,
        });
        if (!res.ok) return;
        const prefs = await res.json();
        if (prefs.global_shortcut && prefs.global_shortcut !== shortcutManager.accelerator) {
          shortcutManager.register(prefs.global_shortcut);
        }
        if (typeof prefs.tts_enabled === "boolean") {
          voiceEngine.setTtsEnabled(prefs.tts_enabled);
        }
        if (typeof prefs.microphone_muted === "boolean") {
          voiceEngine.setMuted(Boolean(prefs.microphone_muted));
        }
        if (prefs.background_listening_opt_in || prefs.wake_word_enabled) {
          voiceEngine.enableWakeWord(true, prefs.wake_phrase);
        } else {
          voiceEngine.enableWakeWord(false, prefs.wake_phrase);
        }
      } catch (err) {
        console.warn("[desktop] Could not hydrate user settings:", err?.message || err);
      }
    }

    registerIpcHandlers({
      app,
      getDesktopStatus,
      setAssistantState,
      hideMainWindow,
      exitApplication: performCleanShutdown,
      restartBackend: () => backendManager.restart(),
      updateShortcut: (accelerator) => shortcutManager.register(accelerator),
      voiceEngine,
      authService,
      onAuthenticated: (sessionPayload) => {
        if (sessionPayload?.access_token) {
          hydrateUserSettings(sessionPayload.access_token);
        }
      },
    });

    mainWindow = createMainWindow({
      isDev,
      iconPath: ICON_PATH,
      isQuittingRef,
    });

    trayManager.init();
    shortcutManager.register();

    // Start or attach to the Python FastAPI backend sidecar.
    const backendReady = await backendManager.start();
    if (backendReady) {
      try {
        const authStatus = await authService.getAuthStatus();
        const sessionInfo = await authService.restoreSession();
        if (!authStatus.auth_required || sessionInfo.access_token) {
          await hydrateUserSettings(sessionInfo.access_token || null);
        }
      } catch (err) {
        console.warn("[desktop] Could not hydrate startup settings:", err?.message || err);
      }
    }

    if (process.env.PHASE1_SMOKE_TEST === "1") {
      const { runPhase1SmokeTest } = require("./tests/smoke-hooks");
      runPhase1SmokeTest({
        app,
        mainWindow,
        trayManager,
        shortcutManager,
        backendManager,
        performCleanShutdown,
      });
    } else if (process.env.FULL_E2E_TEST === "1") {
      const { runFullE2ETest } = require("./tests/full-e2e-hooks");
      runFullE2ETest({
        app,
        mainWindow,
        trayManager,
        shortcutManager,
        backendManager,
        voiceEngine,
        performCleanShutdown,
      });
    } else if (process.env.AUTH_E2E_TEST === "1") {
      const { runAuthE2ETest } = require("./tests/auth-e2e-hooks");
      runAuthE2ETest({
        mainWindow,
        backendManager,
        authService,
        performCleanShutdown,
      });
    } else if (process.env.VOICE_E2E_TEST === "1") {
      const { runVoiceE2ETest } = require("./tests/voice-e2e-hooks");
      runVoiceE2ETest({
        mainWindow,
        backendManager,
        voiceEngine,
        performCleanShutdown,
      });
    }
  });
}
