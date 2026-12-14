import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Bot,
  CornerDownLeft,
  Droplets,
  EyeOff,
  Moon,
  Plus,
  Search,
  Sun,
} from "lucide-react";
import { useApp } from "../../context/AppContext";
import { api } from "../../services/apiClient";
import { hideWindowToTray } from "../../services/desktopBridge";
import { APP_MODULES } from "../../utils/modules";

export function CommandPalette({ open, onClose }) {
  const navigate = useNavigate();
  const { theme, toggleTheme, appInfo } = useApp();
  const inputRef = useRef(null);

  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [tasks, setTasks] = useState([]);

  useEffect(() => {
    if (!open) {
      setQuery("");
      setSelectedIndex(0);
      return;
    }
    setTimeout(() => inputRef.current?.focus(), 20);
    api
      .listTasks()
      .then((res) => setTasks((res.items || []).slice(0, 6)))
      .catch(() => setTasks([]));
  }, [open]);

  const commands = useMemo(() => {
    const q = query.trim().toLowerCase();

    const quickActions = [
      {
        id: "action-ask-ai",
        group: "Actions",
        label: "Ask Voxa",
        hint: "Open workspace",
        icon: Bot,
        run: () => navigate("/assistant"),
      },
      {
        id: "action-new-task",
        group: "Actions",
        label: "Create New Task",
        hint: "Tasks",
        icon: Plus,
        run: () => navigate("/tasks"),
      },
      {
        id: "action-log-water",
        group: "Actions",
        label: "Log 250 ml Water",
        hint: "Nutrition",
        icon: Droplets,
        run: async () => {
          await api.logWater({ amount_ml: 250 });
          navigate("/nutrition");
        },
      },
      {
        id: "action-theme",
        group: "Preferences",
        label: `Switch to ${theme === "dark" ? "Light" : "Dark"} Theme`,
        hint: "Appearance",
        icon: theme === "dark" ? Sun : Moon,
        run: () => toggleTheme(),
      },
    ];

    if (appInfo.isElectron) {
      quickActions.push({
        id: "action-tray",
        group: "Window",
        label: "Hide Window to System Tray",
        hint: "Desktop",
        icon: EyeOff,
        run: () => hideWindowToTray(),
      });
    }

    const navItems = APP_MODULES.map((m) => ({
      id: `nav-${m.id}`,
      group: "Navigation",
      label: m.label,
      hint: m.description,
      icon: m.icon,
      run: () => navigate(m.path),
    }));

    const taskItems = tasks.map((t) => ({
      id: `task-${t.id}`,
      group: "Tasks",
      label: t.title,
      hint: t.status,
      icon: Plus,
      run: () => navigate("/tasks"),
    }));

    const all = [...quickActions, ...navItems, ...taskItems];
    if (!q) return all.slice(0, 10);
    return all.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.hint.toLowerCase().includes(q) ||
        item.group.toLowerCase().includes(q)
    );
  }, [query, navigate, theme, toggleTheme, appInfo.isElectron, tasks]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  if (!open) return null;

  async function executeItem(item) {
    if (!item) return;
    onClose();
    await item.run();
  }

  function handleKeyDown(e) {
    if (e.key === "Escape") {
      e.preventDefault();
      onClose();
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedIndex((prev) =>
        commands.length ? (prev + 1) % commands.length : 0
      );
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedIndex((prev) =>
        commands.length ? (prev - 1 + commands.length) % commands.length : 0
      );
    } else if (e.key === "Enter") {
      e.preventDefault();
      executeItem(commands[selectedIndex]);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/20 px-4 pt-[14vh] backdrop-blur-[2px]"
      onClick={onClose}
    >
      <div
        className="w-full max-w-lg overflow-hidden rounded-xl border border-line bg-surface shadow-popover"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={handleKeyDown}
      >
        <div className="flex items-center gap-2.5 border-b border-line px-3.5 py-2.5">
          <Search className="h-4 w-4 text-ink-muted" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Type a command or search modules..."
            className="w-full bg-transparent text-[13px] text-ink placeholder-ink-muted focus:outline-none"
          />
          <kbd className="rounded border border-line bg-subtle px-1.5 py-0.5 font-mono text-[10px] text-ink-muted">
            ESC
          </kbd>
        </div>

        <div className="max-h-72 overflow-y-auto p-1.5">
          {commands.length === 0 ? (
            <p className="py-8 text-center text-xs text-ink-muted">
              No matching commands or modules.
            </p>
          ) : (
            commands.map((item, idx) => {
              const Icon = item.icon;
              const active = idx === selectedIndex;
              return (
                <button
                  key={item.id}
                  type="button"
                  onMouseEnter={() => setSelectedIndex(idx)}
                  onClick={() => executeItem(item)}
                  className={`flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left text-[13px] transition-colors ${
                    active ? "bg-accent-subtle text-accent" : "text-ink hover:bg-subtle"
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-2.5">
                    <Icon className="h-4 w-4 shrink-0" />
                    <span className="truncate font-medium">{item.label}</span>
                  </span>
                  <span className="ml-3 flex shrink-0 items-center gap-2 text-[11px] text-ink-muted">
                    <span className="hidden sm:inline">{item.group}</span>
                    {active && <CornerDownLeft className="h-3 w-3 text-accent" />}
                  </span>
                </button>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
