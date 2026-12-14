import { useCallback, useEffect, useState } from "react";
import { Bell, CheckCheck, RefreshCw } from "lucide-react";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { api } from "../services/apiClient";
import { showDesktopNotification } from "../services/desktopBridge";

export function NotificationsPage() {
  const [items, setItems] = useState([]);
  const [channels, setChannels] = useState([]);
  const [prefs, setPrefs] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [notifRes, prefRes] = await Promise.all([
        api.listNotifications(),
        api.getNotificationPrefs(),
      ]);
      setItems(notifRes.items || []);
      setChannels(notifRes.channels || []);
      setPrefs(prefRes);
    } catch (err) {
      setError(err.message || "Failed to load notifications");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  async function handleMarkAllRead() {
    setError(null);
    try {
      await api.markAllNotificationsRead();
      await loadData();
    } catch (err) {
      setError(err.message || "Failed to mark notifications read");
    }
  }

  async function handleRetry(id) {
    setError(null);
    try {
      await api.retryNotification(id);
      await loadData();
    } catch (err) {
      setError(err.message || "Failed to retry notification");
    }
  }

  async function handleSavePrefs(patch) {
    setError(null);
    const prev = prefs;
    const next = { ...prefs, ...patch };
    setPrefs(next);
    try {
      await api.updateNotificationPrefs(next);
    } catch (err) {
      setPrefs(prev);
      setError(err.message || "Failed to update notification preferences");
    }
  }

  async function handleSendTestAlert() {
    setError(null);
    try {
      await api.createNotification({
        title: "Voxa",
        message: "Desktop notification pipeline verified.",
        channel: "desktop",
        category: "system",
      });
      await showDesktopNotification(
        "Voxa",
        "Desktop notification pipeline verified."
      );
      await loadData();
    } catch (err) {
      setError(err.message || "Failed to send test alert");
    }
  }

  const unreadItems = items.filter((n) => !n.is_read);
  const readItems = items.filter((n) => n.is_read);

  return (
    <div className="space-y-5">
      {/* Channels & Quiet Hours Strip */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <section className="rounded-xl border border-line bg-surface p-4 shadow-soft">
          <h2 className="text-[13px] font-semibold text-ink">
            Notification Channels
          </h2>
          <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
            {channels.map((c) => (
              <div
                key={c.channel}
                className="flex items-center justify-between rounded-lg bg-canvas px-3 py-2"
              >
                <span className="font-medium capitalize text-ink">
                  {c.channel.replace("_", " ")}
                </span>
                <Badge tone={c.configured ? "success" : "warning"}>
                  {c.configured ? "Ready" : "Not configured"}
                </Badge>
              </div>
            ))}
          </div>
        </section>

        {prefs && (
          <section className="rounded-xl border border-line bg-surface p-4 shadow-soft">
            <h2 className="text-[13px] font-semibold text-ink">
              Delivery & Quiet Hours
            </h2>
            <div className="mt-3 space-y-2.5 text-xs">
              <label className="flex items-center justify-between text-ink">
                <span>Desktop alerts enabled</span>
                <input
                  type="checkbox"
                  checked={prefs.desktop_enabled}
                  onChange={(e) =>
                    handleSavePrefs({ desktop_enabled: e.target.checked })
                  }
                />
              </label>
              <label className="flex items-center justify-between text-ink">
                <span>Quiet hours enabled</span>
                <input
                  type="checkbox"
                  checked={prefs.quiet_hours_enabled}
                  onChange={(e) =>
                    handleSavePrefs({ quiet_hours_enabled: e.target.checked })
                  }
                />
              </label>
              {prefs.quiet_hours_enabled && (
                <div className="flex items-center gap-2 pt-1">
                  <input
                    type="time"
                    value={prefs.quiet_hours_start}
                    onChange={(e) =>
                      handleSavePrefs({ quiet_hours_start: e.target.value })
                    }
                    className="h-7 rounded-md border border-line bg-canvas px-2 text-xs"
                  />
                  <span className="text-ink-muted">to</span>
                  <input
                    type="time"
                    value={prefs.quiet_hours_end}
                    onChange={(e) =>
                      handleSavePrefs({ quiet_hours_end: e.target.value })
                    }
                    className="h-7 rounded-md border border-line bg-canvas px-2 text-xs"
                  />
                </div>
              )}
            </div>
          </section>
        )}
      </div>

      {error && (
        <div className="rounded-lg border border-status-danger/30 bg-status-danger/5 px-3.5 py-2 text-xs text-status-danger">
          {error}
        </div>
      )}

      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-ink-muted">
          {unreadItems.length} unread · {items.length} total
        </span>
        <div className="flex items-center gap-2">
          <Button type="button" size="sm" onClick={handleSendTestAlert}>
            <Bell className="h-3.5 w-3.5" />
            Send Test Alert
          </Button>
          <Button type="button" size="sm" onClick={handleMarkAllRead}>
            <CheckCheck className="h-3.5 w-3.5" />
            Mark All Read
          </Button>
        </div>
      </div>

      <div className="overflow-hidden rounded-xl border border-line bg-surface shadow-soft">
        {loading ? (
          <p className="py-10 text-center text-xs text-ink-muted">
            Loading notifications...
          </p>
        ) : items.length === 0 ? (
          <EmptyState
            icon={Bell}
            title="All caught up"
            description="Scheduled reminders and system alerts will appear here."
          />
        ) : (
          <div className="divide-y divide-line">
            {[
              { label: "Unread", list: unreadItems },
              { label: "Earlier", list: readItems },
            ]
              .filter((group) => group.list.length > 0)
              .map((group) => (
                <div key={group.label}>
                  <div className="bg-canvas/70 px-4 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                    {group.label}
                  </div>
                  <ul className="divide-y divide-line">
                    {group.list.map((n) => (
                      <li
                        key={n.id}
                        className="flex items-start justify-between gap-4 px-4 py-3"
                      >
                        <div>
                          <div className="flex items-center gap-2">
                            <p className="text-[13px] font-medium text-ink">
                              {n.title}
                            </p>
                            <Badge
                              tone={
                                n.status === "failed"
                                  ? "danger"
                                  : n.status === "delivered"
                                    ? "success"
                                    : "neutral"
                              }
                            >
                              {n.channel} · {n.status}
                            </Badge>
                          </div>
                          <p className="mt-0.5 text-xs text-ink-muted">
                            {n.message}
                          </p>
                          {n.error_message && (
                            <p className="mt-1 text-[11px] text-status-danger">
                              {n.error_message}
                            </p>
                          )}
                        </div>
                        {n.status === "failed" && (
                          <Button
                            type="button"
                            size="sm"
                            onClick={() => handleRetry(n.id)}
                          >
                            <RefreshCw className="h-3 w-3" />
                            Retry
                          </Button>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
          </div>
        )}
      </div>
    </div>
  );
}
