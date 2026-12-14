import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import { useNavigate } from "react-router-dom";
import { api, fetchBackendHealth, setApiAuthContext } from "../services/apiClient";
import {
  getAuthSession,
  getAuthStatus,
  getDesktopAppInfo,
  getDesktopStatus,
  getVoiceStatus,
  isDesktopEnvironment,
  loginWithDesktopAuth,
  logoutDesktopAuth,
  refreshDesktopAuth,
  restartBackendProcess,
  setAssistantListeningState,
  signupWithDesktopAuth,
  subscribeDesktopEvents,
  switchDesktopAccount,
  updateGlobalShortcut,
} from "../services/desktopBridge";

const AppContext = createContext(null);

const THEME_STORAGE_KEY = "personal-ai-assistant-theme-v2";

function getInitialTheme() {
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // Ignore storage read failures
  }
  return "light";
}

export function AppProvider({ children }) {
  const navigate = useNavigate();

  const [theme, setTheme] = useState(getInitialTheme);
  const [healthState, setHealthState] = useState({
    loading: true,
    connected: false,
    data: null,
    error: null,
    lastChecked: null,
  });

  const [appInfo, setAppInfo] = useState({
    isElectron: isDesktopEnvironment(),
    appName: "Personal AI Assistant",
    version: "0.1.0",
    platform: "win32",
    versions: {},
  });

  const [assistantState, setAssistantState] = useState("idle");
  const [shortcutState, setShortcutState] = useState({
    accelerator: "CommandOrControl+Space",
    registered: false,
    lastTriggeredAt: null,
    error: null,
  });
  const [backendLifecycle, setBackendLifecycle] = useState({
    status: "starting",
    managedByDesktop: false,
    pid: null,
    lastError: null,
  });
  const [trayAvailable, setTrayAvailable] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState({
    voiceState: "idle",
    lastError: null,
    lastTranscript: null,
    microphone: { muted: false, permissionStatus: "unknown", deviceAvailable: true },
    wakeWord: { enabled: false, paused: false, wakePhrase: "Hey Voxa", provider: "unconfigured" },
    ttsEnabled: true,
  });
  const [liveTranscript, setLiveTranscript] = useState(null);
  const [lastVoiceResult, setLastVoiceResult] = useState(null);
  const [activityLog, setActivityLog] = useState([]);
  const [authStatus, setAuthStatus] = useState({
    loading: true,
    reachable: false,
    auth_required: false,
    storage_backend: "local",
    supabase_configured: false,
  });
  const [authSession, setAuthSession] = useState({
    authenticated: false,
    user: null,
    expires_at: null,
    expiredMessage: null,
  });

  const syncSessionState = useCallback((sessionPayload, expiredMessage = null) => {
    const authenticated = Boolean(sessionPayload?.authenticated && sessionPayload?.access_token);
    setApiAuthContext({
      accessToken: authenticated ? sessionPayload.access_token : null,
      onUnauthorizedRefresh: async () => {
        const refreshed = await refreshDesktopAuth();
        return refreshed?.authenticated && refreshed?.access_token
          ? refreshed.access_token
          : null;
      },
      onAuthFailure: () => {
        setLiveTranscript(null);
        setLastVoiceResult(null);
        setActivityLog([]);
        setAuthSession({
          authenticated: false,
          user: null,
          expires_at: null,
          expiredMessage: "Your session expired. Please sign in again.",
        });
      },
    });
    if (!authenticated) {
      setLiveTranscript(null);
      setLastVoiceResult(null);
      setActivityLog([]);
    }
    setAuthSession({
      authenticated,
      user: sessionPayload?.user || null,
      expires_at: sessionPayload?.expires_at || null,
      expiredMessage,
    });
  }, []);

  const hydrateCurrentUserMe = useCallback(async () => {
    try {
      const me = await api.authMe();
      if (me?.user_id) {
        setAuthSession((prev) =>
          prev.authenticated
            ? {
                ...prev,
                user: {
                  ...(prev.user || {}),
                  id: me.user_id,
                  email: me.email || prev.user?.email || "",
                  display_name:
                    me.profile?.display_name || prev.user?.display_name || "",
                },
              }
            : prev
        );
      }
    } catch {
      // /api/auth/me enrichment is best-effort after session sync
    }
  }, []);

  const refreshAuthState = useCallback(async () => {
    const [aStatus, aSession] = await Promise.all([
      getAuthStatus(),
      getAuthSession(),
    ]);
    setAuthStatus({ loading: false, ...aStatus });
    syncSessionState(aSession);
    if (aSession?.authenticated && aSession?.access_token) {
      await hydrateCurrentUserMe();
    }
    return { aStatus, aSession };
  }, [hydrateCurrentUserMe, syncSessionState]);

  const pushActivity = useCallback((title, detail, level = "info") => {
    setActivityLog((prev) => [
      {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        title,
        detail,
        level,
        timestamp: new Date().toISOString(),
      },
      ...prev.slice(0, 14),
    ]);
  }, []);

  // Apply theme class on document root
  useEffect(() => {
    const root = document.documentElement;
    if (theme === "dark") {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
    try {
      localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // Ignore storage write failures
    }
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  }, []);

  const refreshHealth = useCallback(async () => {
    setHealthState((prev) => ({ ...prev, loading: true }));
    try {
      const data = await fetchBackendHealth();
      setHealthState({
        loading: false,
        connected: true,
        data,
        error: null,
        lastChecked: new Date().toISOString(),
      });
      return true;
    } catch (err) {
      setHealthState({
        loading: false,
        connected: false,
        data: null,
        error: err.message || "Backend unreachable",
        lastChecked: new Date().toISOString(),
      });
      return false;
    }
  }, []);

  // Load initial desktop info, status, and subscribe to IPC events
  useEffect(() => {
    let mounted = true;

    async function bootstrap() {
      const [info, status, vStatus, aStatus, aSession] = await Promise.all([
        getDesktopAppInfo(),
        getDesktopStatus(),
        getVoiceStatus(),
        getAuthStatus(),
        getAuthSession(),
      ]);
      if (!mounted) return;
      setAppInfo(info);
      setAssistantState(status.assistantState || "idle");
      if (status.shortcut) setShortcutState(status.shortcut);
      if (status.backend) setBackendLifecycle(status.backend);
      setTrayAvailable(Boolean(status.trayAvailable));
      if (vStatus) setVoiceStatus(vStatus);
      syncSessionState(aSession);

      // Avoid bypassing AuthScreen while Electron backend sidecar is still starting.
      const sidecarStarting =
        info.isElectron && !aStatus.reachable && status?.backend?.status === "starting";
      if (sidecarStarting) {
        setAuthStatus({ loading: true, ...aStatus });
      } else {
        setAuthStatus({ loading: false, ...aStatus });
      }

      if (aSession?.authenticated && aSession?.access_token) {
        await hydrateCurrentUserMe();
      }

      await refreshHealth();
    }

    bootstrap();

    const safetyTimeoutId = setTimeout(() => {
      if (!mounted) return;
      setAuthStatus((prev) => (prev.loading ? { ...prev, loading: false } : prev));
    }, 15000);

    const unsubscribe = subscribeDesktopEvents({
      onAssistantStateChanged: (payload) => {
        if (!mounted || !payload) return;
        setAssistantState(payload.assistantState);
        pushActivity(
          "Assistant state updated",
          `State changed to ${payload.assistantState} (${payload.source || "desktop"})`
        );
      },
      onShortcutTriggered: (payload) => {
        if (!mounted || !payload) return;
        setShortcutState((prev) => ({
          ...prev,
          lastTriggeredAt: payload.triggeredAt,
        }));
        pushActivity(
          "Global shortcut triggered",
          `Shortcut ${payload.accelerator} pressed`
        );
      },
      onBackendStatusChanged: (payload) => {
        if (!mounted || !payload) return;
        setBackendLifecycle(payload);
        if (payload.status === "ready") {
          refreshAuthState();
          refreshHealth();
          pushActivity("Backend connected", "FastAPI sidecar passed health check");
        } else if (payload.status === "error") {
          setAuthStatus((prev) => ({ ...prev, loading: false }));
          pushActivity(
            "Backend error",
            payload.lastError || "Backend process reported an error",
            "error"
          );
        }
      },
      onVoiceStatusChanged: (payload) => {
        if (!mounted || !payload) return;
        setVoiceStatus(payload);
        if (payload.voiceState === "starting" || payload.voiceState === "recording") {
          setLiveTranscript(null);
          if (payload.voiceState === "starting") {
            setLastVoiceResult(null);
          }
        }
      },
      onVoiceTranscript: (payload) => {
        if (!mounted || !payload?.transcript) return;
        setLiveTranscript(payload.transcript);
        pushActivity("Voice recognized", payload.transcript);
      },
      onVoiceResult: (payload) => {
        if (!mounted || !payload) return;
        setLastVoiceResult(payload);
        pushActivity("Voice command completed", payload.assistant_message?.content || payload.transcript || "Done");
      },
      onNavigate: (route) => {
        if (!mounted || !route) return;
        navigate(route);
      },
      onAuthSessionChanged: (payload) => {
        if (!mounted) return;
        syncSessionState(payload, null);
      },
      onAuthSessionExpired: (detail) => {
        if (!mounted) return;
        syncSessionState(
          { authenticated: false, access_token: null, user: null },
          detail?.reason || "Session expired. Please sign in again."
        );
      },
    });

    const intervalId = setInterval(() => {
      refreshHealth();
    }, 15000);

    return () => {
      mounted = false;
      unsubscribe();
      clearInterval(intervalId);
      clearTimeout(safetyTimeoutId);
    };
  }, [hydrateCurrentUserMe, navigate, pushActivity, refreshAuthState, refreshHealth, syncSessionState]);

  const changeAssistantState = useCallback(
    async (nextState) => {
      const result = await setAssistantListeningState(nextState);
      if (result?.assistantState) {
        setAssistantState(result.assistantState);
      } else {
        setAssistantState(nextState);
      }
    },
    []
  );

  const changeShortcut = useCallback(
    async (accelerator) => {
      const result = await updateGlobalShortcut(accelerator);
      setShortcutState((prev) => ({ ...prev, ...result }));
      if (result.registered) {
        pushActivity(
          "Shortcut updated",
          `Registered global shortcut ${result.accelerator}`
        );
      }
      return result;
    },
    [pushActivity]
  );

  const restartBackend = useCallback(async () => {
    pushActivity("Restarting backend", "Sending restart request to desktop lifecycle manager");
    const result = await restartBackendProcess();
    await refreshHealth();
    return result;
  }, [pushActivity, refreshHealth]);

  const authLogin = useCallback(
    async (credentials) => {
      const sess = await loginWithDesktopAuth(credentials);
      syncSessionState(sess, null);
      if (sess?.authenticated && sess?.access_token) {
        await hydrateCurrentUserMe();
      }
      return sess;
    },
    [hydrateCurrentUserMe, syncSessionState]
  );

  const authSignup = useCallback(
    async (payload) => {
      const sess = await signupWithDesktopAuth(payload);
      if (sess?.authenticated) {
        syncSessionState(sess, null);
        if (sess?.access_token) {
          await hydrateCurrentUserMe();
        }
      }
      return sess;
    },
    [hydrateCurrentUserMe, syncSessionState]
  );

  const authLogout = useCallback(async () => {
    const sess = await logoutDesktopAuth();
    syncSessionState(sess, null);
    return sess;
  }, [syncSessionState]);

  const authSwitchAccount = useCallback(async () => {
    const sess = await switchDesktopAccount();
    syncSessionState(sess, null);
    return sess;
  }, [syncSessionState]);

  const value = {
    theme,
    setTheme,
    toggleTheme,
    healthState,
    refreshHealth,
    appInfo,
    assistantState,
    changeAssistantState,
    shortcutState,
    changeShortcut,
    backendLifecycle,
    restartBackend,
    trayAvailable,
    voiceStatus,
    setVoiceStatus,
    liveTranscript,
    setLiveTranscript,
    lastVoiceResult,
    setLastVoiceResult,
    activityLog,
    authStatus,
    authSession,
    refreshAuthState,
    authLogin,
    authSignup,
    authLogout,
    authSwitchAccount,
  };

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error("useApp must be used inside AppProvider");
  }
  return ctx;
}
