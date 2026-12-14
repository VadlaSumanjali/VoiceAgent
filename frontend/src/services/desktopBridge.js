function getBridge() {
  if (typeof window !== "undefined") {
    return window.voxaDesktop || window.assistantDesktop || null;
  }
  return null;
}

export function isDesktopEnvironment() {
  return getBridge() !== null;
}

export async function getDesktopAppInfo() {
  const bridge = getBridge();
  if (!bridge) {
    return {
      isElectron: false,
      appName: "Voxa (Web Preview)",
      version: "0.1.0",
      platform: navigator.platform || "browser",
      versions: {},
    };
  }
  return bridge.getAppInfo();
}

export async function getDesktopStatus() {
  const bridge = getBridge();
  if (!bridge) {
    return {
      assistantState: "idle",
      shortcut: {
        accelerator: "CommandOrControl+Space",
        registered: false,
        lastTriggeredAt: null,
        error: "Running outside Electron desktop shell",
      },
      backend: {
        status: "external",
        managedByDesktop: false,
      },
      trayAvailable: false,
    };
  }
  return bridge.getDesktopStatus();
}

export async function setAssistantListeningState(nextState) {
  const bridge = getBridge();
  if (!bridge) {
    return { assistantState: nextState };
  }
  return bridge.setAssistantState(nextState);
}

export async function hideWindowToTray() {
  const bridge = getBridge();
  if (!bridge) return { hidden: false };
  return bridge.hideToTray();
}

export async function minimizeDesktopWindow() {
  const bridge = getBridge();
  if (!bridge?.minimizeWindow) return { minimized: false };
  return bridge.minimizeWindow();
}

export async function toggleMaximizeDesktopWindow() {
  const bridge = getBridge();
  if (!bridge?.toggleMaximizeWindow) return { maximized: false };
  return bridge.toggleMaximizeWindow();
}

export async function isDesktopWindowMaximized() {
  const bridge = getBridge();
  if (!bridge?.isWindowMaximized) return { maximized: false };
  return bridge.isWindowMaximized();
}

export async function exitDesktopApplication() {
  const bridge = getBridge();
  if (!bridge) return { exiting: false };
  return bridge.exitApplication();
}

export async function restartBackendProcess() {
  const bridge = getBridge();
  if (!bridge) return { restarted: false, reason: "Not running in Electron" };
  return bridge.restartBackend();
}

export async function updateGlobalShortcut(accelerator) {
  const bridge = getBridge();
  if (!bridge) {
    return {
      accelerator,
      registered: false,
      error: "Global shortcuts require the Electron desktop app",
    };
  }
  return bridge.updateShortcut(accelerator);
}

export async function getVoiceStatus() {
  const bridge = getBridge();
  if (!bridge?.getVoiceStatus) {
    return {
      voiceState: "idle",
      lastError: null,
      microphone: { muted: false, permissionStatus: "unknown", deviceAvailable: true },
      wakeWord: { enabled: false, paused: false, wakePhrase: "Hey Assistant", provider: "unconfigured" },
      ttsEnabled: true,
    };
  }
  return bridge.getVoiceStatus();
}

export async function toggleListening() {
  const bridge = getBridge();
  if (!bridge) return { ok: false, error: "Requires Voxa desktop shell" };
  if (bridge.toggleListening) return bridge.toggleListening();
  if (bridge.togglePushToTalk) return bridge.togglePushToTalk();
  return { ok: false, error: "Voice listening IPC unavailable" };
}

export async function togglePushToTalk() {
  return toggleListening();
}

export async function stopSpeaking() {
  const bridge = getBridge();
  if (!bridge?.stopSpeaking) return null;
  return bridge.stopSpeaking();
}

export async function setMicMuted(muted) {
  const bridge = getBridge();
  if (!bridge?.setMicMuted) return null;
  return bridge.setMicMuted(muted);
}

export async function setTtsEnabled(enabled) {
  const bridge = getBridge();
  if (!bridge?.setTtsEnabled) return null;
  return bridge.setTtsEnabled(enabled);
}

export async function setWakeWordEnabled(enabled, wakePhrase) {
  const bridge = getBridge();
  if (!bridge?.setWakeWordEnabled) return null;
  return bridge.setWakeWordEnabled(enabled, wakePhrase);
}

export async function setActiveVoiceConversationId(conversationId) {
  const bridge = getBridge();
  if (!bridge?.setActiveConversationId) return null;
  return bridge.setActiveConversationId(conversationId || null);
}

export async function showDesktopNotification(title, body) {
  const bridge = getBridge();
  if (!bridge?.showDesktopNotification) return { shown: false };
  return bridge.showDesktopNotification(title, body);
}

export async function getStartupSetting() {
  const bridge = getBridge();
  if (!bridge?.getStartupSetting) return { openAtLogin: false, supported: false };
  return bridge.getStartupSetting();
}

export async function setStartupSetting(enabled) {
  const bridge = getBridge();
  if (!bridge?.setStartupSetting) return { openAtLogin: false, supported: false };
  return bridge.setStartupSetting(enabled);
}

export function subscribeDesktopEvents(handlers) {
  const bridge = getBridge();
  if (!bridge) {
    return () => {};
  }
  const unsubscribers = [];
  if (handlers.onAssistantStateChanged) {
    unsubscribers.push(
      bridge.onAssistantStateChanged(handlers.onAssistantStateChanged)
    );
  }
  if (handlers.onShortcutTriggered) {
    unsubscribers.push(bridge.onShortcutTriggered(handlers.onShortcutTriggered));
  }
  if (handlers.onBackendStatusChanged) {
    unsubscribers.push(
      bridge.onBackendStatusChanged(handlers.onBackendStatusChanged)
    );
  }
  if (handlers.onVoiceStatusChanged && bridge.onVoiceStatusChanged) {
    unsubscribers.push(bridge.onVoiceStatusChanged(handlers.onVoiceStatusChanged));
  }
  if (handlers.onVoiceTranscript && bridge.onVoiceTranscript) {
    unsubscribers.push(bridge.onVoiceTranscript(handlers.onVoiceTranscript));
  }
  if (handlers.onVoiceResult && bridge.onVoiceResult) {
    unsubscribers.push(bridge.onVoiceResult(handlers.onVoiceResult));
  }
  if (handlers.onWindowMaximizedChanged && bridge.onWindowMaximizedChanged) {
    unsubscribers.push(
      bridge.onWindowMaximizedChanged(handlers.onWindowMaximizedChanged)
    );
  }
  if (handlers.onNavigate) {
    unsubscribers.push(bridge.onNavigate(handlers.onNavigate));
  }
  if (handlers.onAuthSessionChanged && bridge.onAuthSessionChanged) {
    unsubscribers.push(bridge.onAuthSessionChanged(handlers.onAuthSessionChanged));
  }
  if (handlers.onAuthSessionExpired && bridge.onAuthSessionExpired) {
    unsubscribers.push(bridge.onAuthSessionExpired(handlers.onAuthSessionExpired));
  }
  return () => {
    unsubscribers.forEach((unsub) => {
      if (typeof unsub === "function") unsub();
    });
  };
}

const _apiBase = () => import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export async function getAuthStatus() {
  const bridge = getBridge();
  if (bridge?.authGetStatus) {
    return bridge.authGetStatus();
  }
  try {
    const res = await fetch(`${_apiBase()}/api/auth/status`);
    if (!res.ok) throw new Error("Status error");
    return { reachable: true, ...(await res.json()) };
  } catch {
    return {
      reachable: false,
      auth_required: false,
      storage_backend: "local",
      supabase_configured: false,
    };
  }
}

export async function getAuthSession() {
  const bridge = getBridge();
  if (bridge?.authGetSession) {
    return bridge.authGetSession();
  }
  return { authenticated: false, access_token: null, expires_at: null, user: null };
}

async function _browserAuthPost(path, body, accessToken = null) {
  const headers = { "Content-Type": "application/json" };
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  const res = await fetch(`${_apiBase()}${path}`, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });
  const payload = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(
      payload?.error?.message || payload?.detail || `Authentication failed (${res.status})`
    );
  }
  return payload;
}

function _cleanIpcError(err) {
  const raw = err?.message || String(err || "Authentication failed.");
  const cleaned = raw.replace(/^Error invoking remote method '[^']+':\s*(Error:\s*)?/i, "");
  return new Error(cleaned);
}

export async function signupWithDesktopAuth(payload) {
  const bridge = getBridge();
  if (bridge?.authSignup) {
    try {
      return await bridge.authSignup(payload);
    } catch (err) {
      throw _cleanIpcError(err);
    }
  }
  const data = await _browserAuthPost("/api/auth/signup", {
    email: String(payload?.email || "").trim(),
    password: String(payload?.password || ""),
    display_name: String(payload?.displayName || "").trim(),
  });
  return {
    authenticated: Boolean(data?.access_token),
    access_token: data?.access_token || null,
    expires_at: data?.expires_at || null,
    user: data?.user || null,
    email_confirmation_required: Boolean(data?.email_confirmation_required),
  };
}

export async function loginWithDesktopAuth(payload) {
  const bridge = getBridge();
  if (bridge?.authLogin) {
    try {
      return await bridge.authLogin(payload);
    } catch (err) {
      throw _cleanIpcError(err);
    }
  }
  const data = await _browserAuthPost("/api/auth/login", {
    email: String(payload?.email || "").trim(),
    password: String(payload?.password || ""),
  });
  return {
    authenticated: Boolean(data?.access_token),
    access_token: data?.access_token || null,
    expires_at: data?.expires_at || null,
    user: data?.user || null,
  };
}

export async function refreshDesktopAuth() {
  const bridge = getBridge();
  if (bridge?.authRefresh) {
    return bridge.authRefresh();
  }
  return { authenticated: false, access_token: null, expires_at: null, user: null };
}

export async function logoutDesktopAuth() {
  const bridge = getBridge();
  if (bridge?.authLogout) {
    return bridge.authLogout();
  }
  return { authenticated: false, access_token: null, expires_at: null, user: null };
}

export async function switchDesktopAccount() {
  const bridge = getBridge();
  if (bridge?.authSwitchAccount) {
    return bridge.authSwitchAccount();
  }
  return { authenticated: false, access_token: null, expires_at: null, user: null };
}
