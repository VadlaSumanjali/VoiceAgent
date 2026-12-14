import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, Calendar as CalendarIcon, Clock, MapPin, Plus, Trash2 } from "lucide-react";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { useApp } from "../context/AppContext";
import { api } from "../services/apiClient";

export function CalendarPage() {
  const { lastVoiceResult } = useApp();
  const [events, setEvents] = useState([]);
  const [viewMode, setViewMode] = useState("week");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [conflictsWarning, setConflictsWarning] = useState([]);

  const [composerOpen, setComposerOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [dateStr, setDateStr] = useState(() => new Date().toISOString().slice(0, 10));
  const [startTime, setStartTime] = useState("10:00");
  const [endTime, setEndTime] = useState("11:00");
  const [location, setLocation] = useState("");
  const [description, setDescription] = useState("");

  const loadEvents = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listEvents();
      setEvents(res.items || []);
    } catch (err) {
      setError(err.message || "Failed to load calendar events");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadEvents();
  }, [loadEvents]);

  useEffect(() => {
    if (lastVoiceResult) {
      loadEvents();
    }
  }, [lastVoiceResult, loadEvents]);

  const filteredEvents = useMemo(() => {
    const now = new Date();
    const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const cutoff = new Date(startOfToday);
    if (viewMode === "day") cutoff.setDate(cutoff.getDate() + 1);
    else if (viewMode === "week") cutoff.setDate(cutoff.getDate() + 7);
    else cutoff.setDate(cutoff.getDate() + 31);

    return events.filter((ev) => {
      const s = new Date(ev.start_time);
      return s >= startOfToday && s <= cutoff;
    });
  }, [events, viewMode]);

  async function handleCreate(e) {
    e.preventDefault();
    if (!title.trim()) return;
    setError(null);
    setConflictsWarning([]);
    try {
      const startIso = new Date(`${dateStr}T${startTime}:00`).toISOString();
      const endIso = new Date(`${dateStr}T${endTime}:00`).toISOString();
      const res = await api.createEvent({
        title: title.trim(),
        description: description.trim(),
        location: location.trim(),
        start_time: startIso,
        end_time: endIso,
      });
      if (res.conflicts && res.conflicts.length > 0) {
        setConflictsWarning(res.conflicts);
      }
      setTitle("");
      setLocation("");
      setDescription("");
      setComposerOpen(false);
      await loadEvents();
    } catch (err) {
      setError(err.message || "Failed to create event");
    }
  }

  async function handleDelete(id) {
    try {
      await api.deleteEvent(id);
      await loadEvents();
    } catch (err) {
      setError(err.message || "Failed to delete event");
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1 rounded-lg border border-line bg-surface p-0.5 shadow-soft">
          {["day", "week", "month"].map((mode) => (
            <button
              key={mode}
              type="button"
              onClick={() => setViewMode(mode)}
              className={`h-7 rounded-md px-3 text-xs font-medium capitalize transition-colors ${
                viewMode === mode
                  ? "bg-accent-subtle text-accent"
                  : "text-ink-muted hover:text-ink"
              }`}
            >
              {mode}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-3">
          <span className="hidden text-xs text-ink-muted sm:inline">
            Internal Calendar
          </span>
          <Button
            type="button"
            variant="primary"
            size="sm"
            onClick={() => setComposerOpen((prev) => !prev)}
          >
            <Plus className="h-3.5 w-3.5" />
            Schedule Meeting or Event
          </Button>
        </div>
      </div>

      {composerOpen && (
        <form
          onSubmit={handleCreate}
          className="rounded-xl border border-line bg-surface p-4 shadow-panel"
        >
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-6">
            <input
              type="text"
              autoFocus
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Event title"
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none md:col-span-2"
            />
            <input
              type="date"
              required
              value={dateStr}
              onChange={(e) => setDateStr(e.target.value)}
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            />
            <input
              type="time"
              required
              value={startTime}
              onChange={(e) => setStartTime(e.target.value)}
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            />
            <input
              type="time"
              required
              value={endTime}
              onChange={(e) => setEndTime(e.target.value)}
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            />
            <Button type="submit" variant="primary">
              Schedule
            </Button>
          </div>
          <div className="mt-2.5 grid grid-cols-1 gap-2.5 md:grid-cols-2">
            <input
              type="text"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              placeholder="Location or video link"
              className="h-8 rounded-lg border border-line bg-canvas px-3 text-xs text-ink focus:border-accent focus:outline-none"
            />
            <input
              type="text"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Agenda or notes"
              className="h-8 rounded-lg border border-line bg-canvas px-3 text-xs text-ink focus:border-accent focus:outline-none"
            />
          </div>
        </form>
      )}

      {conflictsWarning.length > 0 && (
        <div className="flex items-start gap-2 rounded-lg border border-status-warning/40 bg-amber-500/5 px-3.5 py-2.5 text-xs text-ink">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-status-warning" />
          <div>
            <span className="font-semibold">Schedule conflict detected: </span>
            <span className="text-ink-muted">
              overlaps with {conflictsWarning.map((c) => c.title).join(", ")}.
            </span>
          </div>
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-status-danger/30 bg-status-danger/5 px-3.5 py-2 text-xs text-status-danger">
          {error}
        </div>
      )}

      <div className="overflow-hidden rounded-xl border border-line bg-surface shadow-soft">
        {loading ? (
          <p className="py-10 text-center text-xs text-ink-muted">
            Loading schedule...
          </p>
        ) : filteredEvents.length === 0 ? (
          <EmptyState
            icon={CalendarIcon}
            title={`No events this ${viewMode}`}
            description="Schedule a meeting or reminder to see it on your timeline."
            action={
              <Button
                type="button"
                size="sm"
                onClick={() => setComposerOpen(true)}
              >
                <Plus className="h-3.5 w-3.5" />
                Schedule event
              </Button>
            }
          />
        ) : (
          <ul className="divide-y divide-line">
            {filteredEvents.map((ev) => (
              <li
                key={ev.id}
                className="group flex items-center justify-between gap-4 px-4 py-3.5 transition-colors hover:bg-canvas/60"
              >
                <div className="flex items-start gap-3">
                  <div className="mt-1 h-2 w-2 shrink-0 rounded-full bg-accent" />
                  <div>
                    <p className="text-[13px] font-medium text-ink">
                      {ev.title}
                    </p>
                    <div className="mt-0.5 flex flex-wrap items-center gap-3 text-xs text-ink-muted">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        {new Date(ev.start_time).toLocaleString()} –{" "}
                        {new Date(ev.end_time).toLocaleTimeString([], {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </span>
                      {ev.location && (
                        <span className="inline-flex items-center gap-1">
                          <MapPin className="h-3 w-3" />
                          {ev.location}
                        </span>
                      )}
                    </div>
                    {ev.description && (
                      <p className="mt-1 text-xs text-ink-muted">
                        {ev.description}
                      </p>
                    )}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => handleDelete(ev.id)}
                  className="rounded-md p-1 text-ink-muted opacity-0 transition-opacity hover:text-status-danger group-hover:opacity-100"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
