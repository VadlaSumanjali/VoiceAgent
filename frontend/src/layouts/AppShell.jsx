import { useEffect, useMemo, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  Bell,
  Copy,
  EyeOff,
  Minus,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Power,
  Search,
  Settings,
  Square,
  Sun,
  User,
  X,
} from "lucide-react";
import { CommandPalette } from "../components/ui/CommandPalette";
import { VoiceStatus } from "../components/voice/VoiceStatus";
import { useApp } from "../context/AppContext";
import {
  exitDesktopApplication,
  hideWindowToTray,
  isDesktopWindowMaximized,
  minimizeDesktopWindow,
  subscribeDesktopEvents,
  toggleMaximizeDesktopWindow,
} from "../services/desktopBridge";
import { APP_MODULES } from "../utils/modules";

const ASSISTANT_STATE_META = {
  idle: { label: "Idle", dot: "bg-slate-400" },
  starting: { label: "Starting mic", dot: "bg-accent animate-pulse" },
  listening: { label: "Listening", dot: "bg-status-success animate-pulse" },
  recording: { label: "Recording", dot: "bg-status-danger animate-ping" },
  transcribing: { label: "Transcribing", dot: "bg-accent animate-pulse" },
  understanding: { label: "Understanding", dot: "bg-accent animate-pulse" },
  creating_task: { label: "Creating task", dot: "bg-accent animate-pulse" },
  scheduling_event: { label: "Scheduling event", dot: "bg-accent animate-pulse" },
  saving: { label: "Saving", dot: "bg-accent animate-pulse" },
  processing: { label: "Understanding", dot: "bg-accent animate-pulse" },
  executing_tool: { label: "Creating task", dot: "bg-accent animate-pulse" },
  speaking: { label: "Speaking", dot: "bg-status-success animate-pulse" },
  completed: { label: "Completed", dot: "bg-status-success" },
  paused: { label: "Paused", dot: "bg-status-warning" },
  failed: { label: "Failed", dot: "bg-status-danger" },
  error: { label: "Failed", dot: "bg-status-danger" },
};

export function AppShell() {
  const location = useLocation();
  const navigate = useNavigate();
  const {
    theme,
    toggleTheme,
    healthState,
    assistantState,
    voiceStatus,
    appInfo,
    activityLog,
    authSession,
    authLogout,
    authSwitchAccount,
  } = useApp();

  const [collapsed, setCollapsed] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);
  const [showNotifications, setShowNotifications] = useState(false);
  const [showProfileMenu, setShowProfileMenu] = useState(false);
  const [isMaximized, setIsMaximized] = useState(false);

  const currentModule = useMemo(() => {
    return (
      APP_MODULES.find((m) => m.path === location.pathname) || APP_MODULES[0]
    );
  }, [location.pathname]);

  // Global Ctrl+K / Cmd+K for Command Palette
  useEffect(() => {
    function onKeyDown(e) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCommandOpen((prev) => !prev);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    if (!appInfo.isElectron) return undefined;
    isDesktopWindowMaximized()
      .then((res) => setIsMaximized(Boolean(res?.maximized)))
      .catch(() => {});
    return subscribeDesktopEvents({
      onWindowMaximizedChanged: (val) => setIsMaximized(Boolean(val)),
    });
  }, [appInfo.isElectron]);

  const liveVoiceState = voiceStatus?.voiceState || assistantState || "idle";
  const statusMeta =
    ASSISTANT_STATE_META[liveVoiceState] || ASSISTANT_STATE_META.idle;

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-canvas text-ink">
      {/* Slim Collapsible Sidebar */}
      <aside
        className={`flex shrink-0 flex-col border-r border-line bg-surface transition-[width] duration-200 ${
          collapsed ? "w-[60px]" : "w-56"
        }`}
      >
        {/* Brand Row (draggable to align with titlebar) */}
        <div className="app-drag flex h-12 items-center justify-between border-b border-line px-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-accent text-white shadow-soft">
              <svg
                viewBox="0 0 24 24"
                className="h-4 w-4"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M12 3v3m0 12v3M3 12h3m12 0h3" />
                <circle cx="12" cy="12" r="4" />
              </svg>
            </div>
            {!collapsed && (
              <span className="truncate text-[13px] font-semibold tracking-tight">
                Voxa
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={() => setCollapsed((prev) => !prev)}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="app-no-drag flex h-6 w-6 items-center justify-center rounded-md text-ink-muted hover:bg-subtle hover:text-ink"
          >
            {collapsed ? (
              <PanelLeftOpen className="h-3.5 w-3.5" />
            ) : (
              <PanelLeftClose className="h-3.5 w-3.5" />
            )}
          </button>
        </div>

        {/* Navigation Links */}
        <nav
          className="flex-1 space-y-0.5 overflow-y-auto px-2 py-2.5"
          aria-label="Primary navigation"
        >
          {APP_MODULES.map((mod) => {
            const Icon = mod.icon;
            return (
              <NavLink
                key={mod.id}
                to={mod.path}
                end={mod.path === "/"}
                title={collapsed ? mod.label : undefined}
                className={({ isActive }) =>
                  `group flex h-8 items-center gap-2.5 rounded-lg px-2.5 text-[13px] font-medium transition-colors duration-150 ${
                    collapsed ? "justify-center px-0" : ""
                  } ${
                    isActive
                      ? "bg-accent-subtle text-accent"
                      : "text-ink-muted hover:bg-subtle hover:text-ink"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed && <span className="truncate">{mod.label}</span>}
              </NavLink>
            );
          })}
        </nav>

        {/* Bottom Assistant Connection Status */}
        <div className="border-t border-line p-2.5">
          <div
            className={`flex items-center rounded-lg px-2 py-1.5 text-xs ${
              collapsed ? "justify-center" : "justify-between"
            }`}
            title={
              healthState.connected
                ? `Backend connected • Assistant ${statusMeta.label}`
                : "Backend offline"
            }
          >
            <div className="flex items-center gap-2">
              <span
                className={`h-2 w-2 rounded-full ${
                  healthState.connected ? "bg-status-success" : "bg-status-danger"
                }`}
              />
              {!collapsed && (
                <span className="font-medium text-ink-muted">
                  {healthState.connected ? "Connected" : "Offline"}
                </span>
              )}
            </div>
            {!collapsed && (
              <span className="text-[11px] text-ink-muted">{statusMeta.label}</span>
            )}
          </div>
        </div>
      </aside>

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Compact Draggable Top Bar */}
        <header className="app-drag relative z-20 flex h-12 shrink-0 items-center justify-between border-b border-line bg-surface/90 px-5 backdrop-blur-sm">
          <div className="flex items-center gap-3">
            <h1 className="text-[13px] font-semibold tracking-tight text-ink">
              {currentModule.label}
            </h1>
          </div>

          <div className="app-no-drag flex items-center gap-2">
            {/* Global Search / Command Palette Trigger */}
            <button
              type="button"
              onClick={() => setCommandOpen(true)}
              className="hidden h-8 w-56 items-center justify-between rounded-lg border border-line bg-canvas px-2.5 text-xs text-ink-muted transition-colors hover:border-ink-muted/40 hover:text-ink sm:flex"
            >
              <span className="flex items-center gap-2">
                <Search className="h-3.5 w-3.5" />
                <span>Search or command...</span>
              </span>
              <kbd className="rounded border border-line bg-surface px-1.5 py-0.5 font-mono text-[10px]">
                Ctrl K
              </kbd>
            </button>

            {/* Assistant Availability Pill */}
            <VoiceStatus
              state={liveVoiceState}
              onClick={() => navigate("/assistant")}
            />

            {/* Notification Bell */}
            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  setShowNotifications((prev) => !prev);
                  setShowProfileMenu(false);
                }}
                aria-label="Toggle system events"
                className="relative flex h-8 w-8 items-center justify-center rounded-lg text-ink-muted hover:bg-subtle hover:text-ink"
              >
                <Bell className="h-4 w-4" />
                {activityLog.length > 0 && (
                  <span className="absolute right-2 top-2 h-1.5 w-1.5 rounded-full bg-accent" />
                )}
              </button>

              {showNotifications && (
                <div className="absolute right-0 top-full mt-1.5 w-80 rounded-xl border border-line bg-surface p-3 shadow-popover">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                      Activity
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        setShowNotifications(false);
                        navigate("/notifications");
                      }}
                      className="text-[11px] font-medium text-accent hover:underline"
                    >
                      Open center
                    </button>
                  </div>
                  {activityLog.length === 0 ? (
                    <p className="py-5 text-center text-xs text-ink-muted">
                      No recent events in this session.
                    </p>
                  ) : (
                    <ul className="max-h-60 space-y-1.5 overflow-y-auto">
                      {activityLog.map((item) => (
                        <li
                          key={item.id}
                          className="rounded-lg bg-canvas px-2.5 py-2 text-xs"
                        >
                          <p className="font-medium text-ink">{item.title}</p>
                          <p className="mt-0.5 text-ink-muted">{item.detail}</p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>

            {/* Profile / Settings Menu */}
            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  setShowProfileMenu((prev) => !prev);
                  setShowNotifications(false);
                }}
                aria-label="Account and preferences"
                className="flex h-8 w-8 items-center justify-center rounded-lg text-ink-muted hover:bg-subtle hover:text-ink"
              >
                <User className="h-4 w-4" />
              </button>

              {showProfileMenu && (
                <div className="absolute right-0 top-full mt-1.5 w-52 rounded-xl border border-line bg-surface p-1.5 shadow-popover">
                  <button
                    type="button"
                    onClick={() => {
                      toggleTheme();
                      setShowProfileMenu(false);
                    }}
                    className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium text-ink hover:bg-subtle"
                  >
                    {theme === "dark" ? (
                      <Sun className="h-3.5 w-3.5 text-ink-muted" />
                    ) : (
                      <Moon className="h-3.5 w-3.5 text-ink-muted" />
                    )}
                    Switch to {theme === "dark" ? "Light" : "Dark"} Theme
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setShowProfileMenu(false);
                      navigate("/settings");
                    }}
                    className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium text-ink hover:bg-subtle"
                  >
                    <Settings className="h-3.5 w-3.5 text-ink-muted" />
                    Settings
                  </button>
                  {authSession.authenticated && (
                    <>
                      <div className="my-1 border-t border-line" />
                      <div className="truncate px-2.5 py-1 text-[11px] text-ink-muted">
                        {authSession.user?.email || "Signed in"}
                      </div>
                      <button
                        type="button"
                        onClick={async () => {
                          setShowProfileMenu(false);
                          await authSwitchAccount();
                        }}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium text-ink hover:bg-subtle"
                      >
                        <User className="h-3.5 w-3.5 text-ink-muted" />
                        Switch Account
                      </button>
                      <button
                        type="button"
                        onClick={async () => {
                          setShowProfileMenu(false);
                          await authLogout();
                        }}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium text-status-danger hover:bg-subtle"
                      >
                        <Power className="h-3.5 w-3.5" />
                        Sign Out
                      </button>
                    </>
                  )}
                  {appInfo.isElectron && (
                    <>
                      <div className="my-1 border-t border-line" />
                      <button
                        type="button"
                        onClick={() => {
                          setShowProfileMenu(false);
                          hideWindowToTray();
                        }}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium text-ink hover:bg-subtle"
                      >
                        <EyeOff className="h-3.5 w-3.5 text-ink-muted" />
                        Hide to Tray
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setShowProfileMenu(false);
                          exitDesktopApplication();
                        }}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium text-status-danger hover:bg-subtle"
                      >
                        <Power className="h-3.5 w-3.5" />
                        Exit Application
                      </button>
                    </>
                  )}
                </div>
              )}
            </div>

            {/* Native-feeling Windows Window Controls */}
            {appInfo.isElectron && (
              <div className="ml-1 flex items-center border-l border-line pl-1.5">
                <button
                  type="button"
                  onClick={() => minimizeDesktopWindow()}
                  aria-label="Minimize window"
                  className="flex h-7 w-7 items-center justify-center rounded-md text-ink-muted hover:bg-subtle hover:text-ink"
                >
                  <Minus className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={async () => {
                    const res = await toggleMaximizeDesktopWindow();
                    setIsMaximized(Boolean(res?.maximized));
                  }}
                  aria-label="Maximize or restore window"
                  className="flex h-7 w-7 items-center justify-center rounded-md text-ink-muted hover:bg-subtle hover:text-ink"
                >
                  {isMaximized ? (
                    <Copy className="h-3 w-3" />
                  ) : (
                    <Square className="h-3 w-3" />
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => hideWindowToTray()}
                  aria-label="Hide window to tray"
                  title="Close to system tray"
                  className="flex h-7 w-7 items-center justify-center rounded-md text-ink-muted hover:bg-rose-500/10 hover:text-status-danger"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            )}
          </div>
        </header>

        {/* Main Scrollable Content */}
        <main className="flex-1 overflow-y-auto px-6 py-6">
          <div key={location.pathname} className="page-enter mx-auto max-w-5xl">
            <Outlet />
          </div>
        </main>
      </div>

      <CommandPalette open={commandOpen} onClose={() => setCommandOpen(false)} />
    </div>
  );
}
