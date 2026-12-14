import { useEffect, useState } from "react";
import { EyeOff, Moon, Power, RefreshCw, Sun } from "lucide-react";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { useApp } from "../context/AppContext";
import { api, getApiBaseUrl } from "../services/apiClient";
import {
  exitDesktopApplication,
  getStartupSetting,
  hideWindowToTray,
  setMicMuted,
  setStartupSetting,
  setTtsEnabled,
  setWakeWordEnabled,
} from "../services/desktopBridge";

const SHORTCUT_PRESETS = [
  "CommandOrControl+Space",
  "CommandOrControl+Shift+Space",
  "Alt+Space",
  "CommandOrControl+Alt+A",
];

export function SettingsPage() {
  const {
    theme,
    setTheme,
    shortcutState,
    changeShortcut,
    appInfo,
    healthState,
    refreshHealth,
    restartBackend,
    trayAvailable,
    authSession,
    authLogout,
    authSwitchAccount,
  } = useApp();

  const [selectedShortcut, setSelectedShortcut] = useState(
    shortcutState.accelerator || "CommandOrControl+Space"
  );
  const [shortcutFeedback, setShortcutFeedback] = useState(null);
  const [backendSettings, setBackendSettings] = useState(null);
  const [settingsStatus, setSettingsStatus] = useState(null);
  const [startupSupported, setStartupSupported] = useState(false);
  const [openAtLogin, setOpenAtLogin] = useState(false);
  const [integrations, setIntegrations] = useState([]);

  useEffect(() => {
    if (shortcutState.accelerator) {
      setSelectedShortcut(shortcutState.accelerator);
    }
  }, [shortcutState.accelerator]);

  useEffect(() => {
    api
      .getSettings()
      .then((res) => setBackendSettings(res))
      .catch(() => {});
    api
      .listIntegrations()
      .then((res) => setIntegrations(res.integrations || []))
      .catch(() => {});
    getStartupSetting()
      .then((res) => {
        setStartupSupported(Boolean(res?.supported));
        setOpenAtLogin(Boolean(res?.openAtLogin));
      })
      .catch(() => {});
  }, []);

  async function handleSaveShortcut(e) {
    e.preventDefault();
    const res = await changeShortcut(selectedShortcut);
    if (res.registered) {
      setShortcutFeedback({
        ok: true,
        text: `Shortcut set to ${res.accelerator}`,
      });
      if (backendSettings) {
        await api.updateSettings({ global_shortcut: res.accelerator });
      }
    } else {
      setShortcutFeedback({
        ok: false,
        text: res.error || "Could not register global shortcut",
      });
    }
  }

  async function handleThemeChange(nextTheme) {
    setTheme(nextTheme);
    try {
      const updated = await api.updateSettings({ theme: nextTheme });
      setBackendSettings(updated);
    } catch {
      // Theme still persisted locally
    }
  }

  async function handleBackendSettingPatch(patch) {
    try {
      const updated = await api.updateSettings(patch);
      setBackendSettings(updated);
      if ("tts_enabled" in patch) await setTtsEnabled(patch.tts_enabled);
      if ("microphone_muted" in patch) await setMicMuted(patch.microphone_muted);
      if ("background_listening_opt_in" in patch) {
        await setWakeWordEnabled(
          patch.background_listening_opt_in,
          updated.wake_phrase
        );
      }
      setSettingsStatus("Preferences saved.");
      setTimeout(() => setSettingsStatus(null), 2000);
    } catch (err) {
      setSettingsStatus(err.message || "Failed to save preferences.");
    }
  }

  async function handleToggleStartup(nextVal) {
    const res = await setStartupSetting(nextVal);
    setOpenAtLogin(Boolean(res?.openAtLogin));
    await handleBackendSettingPatch({
      start_with_windows: Boolean(res?.openAtLogin),
    });
  }

  return (
    <div className="space-y-5">
      {/* Account & Session */}
      {authSession.authenticated && (
        <section className="rounded-xl border border-line bg-surface p-5 shadow-soft">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-[13px] font-semibold text-ink">Account</h2>
                <Badge tone="success">Authenticated</Badge>
              </div>
              <p className="mt-1 text-xs font-medium text-ink">
                {authSession.user?.display_name || "Voxa User"}
              </p>
              <p className="text-xs text-ink-muted">
                {authSession.user?.email || "Signed-in Supabase account"}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Button
                type="button"
                size="sm"
                onClick={() => authSwitchAccount()}
              >
                Switch Account
              </Button>
              <Button
                type="button"
                variant="danger"
                size="sm"
                onClick={() => authLogout()}
              >
                <Power className="h-3.5 w-3.5" />
                Sign Out
              </Button>
            </div>
          </div>
        </section>
      )}

      {/* Appearance */}
      <section className="rounded-xl border border-line bg-surface p-5 shadow-soft">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-[13px] font-semibold text-ink">Appearance</h2>
            <p className="mt-0.5 text-xs text-ink-muted">
              Light theme is enabled by default for clean daytime focus.
            </p>
          </div>
          <div className="flex items-center gap-1 rounded-lg border border-line bg-canvas p-0.5">
            <button
              type="button"
              onClick={() => handleThemeChange("light")}
              className={`inline-flex h-7 items-center gap-1.5 rounded-md px-3 text-xs font-medium ${
                theme === "light"
                  ? "bg-surface text-ink shadow-soft"
                  : "text-ink-muted hover:text-ink"
              }`}
            >
              <Sun className="h-3.5 w-3.5" />
              Light
            </button>
            <button
              type="button"
              onClick={() => handleThemeChange("dark")}
              className={`inline-flex h-7 items-center gap-1.5 rounded-md px-3 text-xs font-medium ${
                theme === "dark"
                  ? "bg-surface text-ink shadow-soft"
                  : "text-ink-muted hover:text-ink"
              }`}
            >
              <Moon className="h-3.5 w-3.5" />
              Dark
            </button>
          </div>
        </div>
      </section>

      {/* Voice & Privacy */}
      {backendSettings && (
        <section className="rounded-xl border border-line bg-surface p-5 shadow-soft">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h2 className="text-[13px] font-semibold text-ink">
                Voice, Privacy & AI
              </h2>
              <p className="mt-0.5 text-xs text-ink-muted">
                Wake-word detection runs locally; command audio uploads only after activation.
              </p>
            </div>
            {settingsStatus && (
              <Badge tone="success">{settingsStatus}</Badge>
            )}
          </div>

          <div className="divide-y divide-line text-[13px]">
            <label className="flex items-center justify-between py-2.5">
              <span className="text-ink">Text-to-Speech (TTS) spoken replies</span>
              <input
                type="checkbox"
                checked={backendSettings.tts_enabled}
                onChange={(e) =>
                  handleBackendSettingPatch({ tts_enabled: e.target.checked })
                }
              />
            </label>
            <label className="flex items-center justify-between py-2.5">
              <span className="text-ink">Mute microphone input</span>
              <input
                type="checkbox"
                checked={backendSettings.microphone_muted}
                onChange={(e) =>
                  handleBackendSettingPatch({ microphone_muted: e.target.checked })
                }
              />
            </label>
            <label className="flex items-center justify-between py-2.5">
              <span className="text-ink">
                Opt-in local wake-word listening (&quot;{backendSettings.wake_phrase}&quot;)
              </span>
              <input
                type="checkbox"
                checked={backendSettings.background_listening_opt_in}
                onChange={(e) =>
                  handleBackendSettingPatch({
                    background_listening_opt_in: e.target.checked,
                    wake_word_enabled: e.target.checked,
                  })
                }
              />
            </label>
            {startupSupported && (
              <label className="flex items-center justify-between py-2.5">
                <span className="text-ink">Launch when Windows starts</span>
                <input
                  type="checkbox"
                  checked={openAtLogin}
                  onChange={(e) => handleToggleStartup(e.target.checked)}
                />
              </label>
            )}
            <div className="flex items-center justify-between py-2.5">
              <span className="text-ink-muted">Configured AI model</span>
              <span className="font-mono text-xs font-medium text-ink">
                {backendSettings.ai_model}
              </span>
            </div>
          </div>
        </section>
      )}

      {/* Keyboard Shortcut */}
      <section className="rounded-xl border border-line bg-surface p-5 shadow-soft">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-[13px] font-semibold text-ink">
              Global Keyboard Shortcut
            </h2>
            <p className="mt-0.5 text-xs text-ink-muted">
              Activates Push-to-Talk even when another application has focus.
            </p>
          </div>

          <form onSubmit={handleSaveShortcut} className="flex items-center gap-2">
            <select
              value={selectedShortcut}
              onChange={(e) => setSelectedShortcut(e.target.value)}
              aria-label="Global shortcut preset"
              className="h-8 rounded-lg border border-line bg-canvas px-2.5 text-xs text-ink focus:border-accent focus:outline-none"
            >
              {SHORTCUT_PRESETS.map((preset) => (
                <option key={preset} value={preset}>
                  {preset}
                </option>
              ))}
            </select>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              disabled={!appInfo.isElectron}
            >
              Apply
            </Button>
          </form>
        </div>

        {shortcutFeedback && (
          <p
            className={`mt-2 text-xs font-medium ${
              shortcutFeedback.ok ? "text-status-success" : "text-status-danger"
            }`}
          >
            {shortcutFeedback.text}
          </p>
        )}
      </section>

      {/* Connected Applications */}
      {integrations.length > 0 && (
        <section className="rounded-xl border border-line bg-surface p-5 shadow-soft">
          <h2 className="text-[13px] font-semibold text-ink">
            Connected Applications
          </h2>
          <p className="mt-0.5 text-xs text-ink-muted">
            External integrations require OAuth or API credentials in backend/.env.
          </p>
          <div className="mt-3 divide-y divide-line text-xs">
            {integrations.map((intg) => (
              <div
                key={intg.provider}
                className="flex items-center justify-between py-2.5 last:pb-0"
              >
                <div>
                  <p className="font-medium text-ink">{intg.display_name}</p>
                  <p className="text-ink-muted">
                    {intg.connected
                      ? "Connected"
                      : intg.credentials_configured
                        ? "Credentials configured"
                        : "Credentials not configured"}
                  </p>
                </div>
                <Badge tone={intg.connected ? "success" : "neutral"}>
                  {intg.connected ? "Connected" : "Disconnected"}
                </Badge>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* System & Diagnostics */}
      <section className="rounded-xl border border-line bg-surface p-5 shadow-soft">
        <h2 className="text-[13px] font-semibold text-ink">
          System & Diagnostics
        </h2>
        <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
          <div>
            <span className="text-ink-muted">Endpoint</span>
            <p className="mt-0.5 font-mono text-ink">{getApiBaseUrl()}</p>
          </div>
          <div>
            <span className="text-ink-muted">Backend</span>
            <p className="mt-0.5 text-ink">
              {healthState.connected
                ? `Connected (${healthState.data?.version || "ok"})`
                : "Offline"}
            </p>
          </div>
          <div>
            <span className="text-ink-muted">App Version</span>
            <p className="mt-0.5 font-mono text-ink">{appInfo.version}</p>
          </div>
          <div>
            <span className="text-ink-muted">Tray</span>
            <p className="mt-0.5 text-ink">
              {trayAvailable ? "Active" : "Inactive"}
            </p>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap gap-2">
          <Button type="button" size="sm" onClick={() => refreshHealth()}>
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh Health
          </Button>
          {appInfo.isElectron && (
            <>
              <Button type="button" size="sm" onClick={() => restartBackend()}>
                Restart Backend
              </Button>
              <Button type="button" size="sm" onClick={() => hideWindowToTray()}>
                <EyeOff className="h-3.5 w-3.5" />
                Hide to Tray
              </Button>
              <Button
                type="button"
                variant="danger"
                size="sm"
                onClick={() => exitDesktopApplication()}
              >
                <Power className="h-3.5 w-3.5" />
                Exit Application
              </Button>
            </>
          )}
        </div>
      </section>
    </div>
  );
}
