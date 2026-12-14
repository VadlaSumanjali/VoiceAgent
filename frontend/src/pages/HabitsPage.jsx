import { useCallback, useEffect, useState } from "react";
import { Check, Flame, Plus, Trash2 } from "lucide-react";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { api } from "../services/apiClient";

export function HabitsPage() {
  const [habits, setHabits] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [composerOpen, setComposerOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [frequency, setFrequency] = useState("daily");
  const [targetPerWeek, setTargetPerWeek] = useState(7);

  const loadHabits = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listHabits();
      setHabits(res.items || []);
    } catch (err) {
      setError(err.message || "Failed to load habits");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadHabits();
  }, [loadHabits]);

  async function handleCreate(e) {
    e.preventDefault();
    if (!title.trim()) return;
    try {
      await api.createHabit({
        title: title.trim(),
        frequency,
        target_per_week: Number(targetPerWeek),
      });
      setTitle("");
      setComposerOpen(false);
      await loadHabits();
    } catch (err) {
      setError(err.message || "Failed to create habit");
    }
  }

  async function handleToggleToday(habit) {
    try {
      if (habit.completed_today) {
        await api.uncompleteHabit(habit.id);
      } else {
        await api.completeHabit(habit.id);
      }
      await loadHabits();
    } catch (err) {
      setError(err.message || "Failed to update habit completion");
    }
  }

  async function handleDelete(id) {
    try {
      await api.deleteHabit(id);
      await loadHabits();
    } catch (err) {
      setError(err.message || "Failed to delete habit");
    }
  }

  const last7Days = Array.from({ length: 7 }, (_, i) => {
    const d = new Date();
    d.setDate(d.getDate() - (6 - i));
    return d.toISOString().slice(0, 10);
  });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-xs text-ink-muted">
          Track daily consistency and consecutive streaks.
        </p>
        <Button
          type="button"
          variant="primary"
          size="sm"
          onClick={() => setComposerOpen((prev) => !prev)}
        >
          <Plus className="h-3.5 w-3.5" />
          Create Habit
        </Button>
      </div>

      {composerOpen && (
        <form
          onSubmit={handleCreate}
          className="rounded-xl border border-line bg-surface p-4 shadow-panel"
        >
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-5">
            <input
              type="text"
              autoFocus
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Habit name (e.g., Read for 30 minutes)"
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none md:col-span-2"
            />
            <select
              value={frequency}
              onChange={(e) => setFrequency(e.target.value)}
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            >
              <option value="daily">Daily</option>
              <option value="weekly">Weekly</option>
            </select>
            <input
              type="number"
              min={1}
              max={7}
              value={targetPerWeek}
              onChange={(e) => setTargetPerWeek(e.target.value)}
              title="Target completions per week"
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            />
            <Button type="submit" variant="primary">
              Add Habit
            </Button>
          </div>
        </form>
      )}

      {error && (
        <div className="rounded-lg border border-status-danger/30 bg-status-danger/5 px-3.5 py-2 text-xs text-status-danger">
          {error}
        </div>
      )}

      <div className="overflow-hidden rounded-xl border border-line bg-surface shadow-soft">
        {loading ? (
          <p className="py-10 text-center text-xs text-ink-muted">
            Loading habits...
          </p>
        ) : habits.length === 0 ? (
          <EmptyState
            icon={Flame}
            title="No habits tracked yet"
            description="Add a daily or weekly habit to start building momentum."
            action={
              <Button
                type="button"
                size="sm"
                onClick={() => setComposerOpen(true)}
              >
                <Plus className="h-3.5 w-3.5" />
                Create Habit
              </Button>
            }
          />
        ) : (
          <ul className="divide-y divide-line">
            {habits.map((h) => (
              <li
                key={h.id}
                className="group flex flex-wrap items-center justify-between gap-4 px-4 py-3.5 transition-colors hover:bg-canvas/60"
              >
                <div>
                  <p className="text-[13px] font-medium text-ink">{h.title}</p>
                  <p className="mt-0.5 text-xs capitalize text-ink-muted">
                    {h.frequency} · {h.weekly_completions}/{h.target_per_week} this week
                  </p>
                </div>

                <div className="flex items-center gap-3">
                  <div className="hidden items-center gap-1 sm:flex">
                    {last7Days.map((d) => {
                      const hit = h.completion_dates.includes(d);
                      return (
                        <span
                          key={d}
                          title={d}
                          className={`h-2.5 w-2.5 rounded-full ${
                            hit ? "bg-status-success" : "bg-subtle"
                          }`}
                        />
                      );
                    })}
                  </div>

                  <Badge tone={h.current_streak > 0 ? "warning" : "neutral"}>
                    {h.current_streak}d streak
                  </Badge>

                  <Button
                    type="button"
                    size="sm"
                    variant={h.completed_today ? "primary" : "secondary"}
                    onClick={() => handleToggleToday(h)}
                  >
                    <Check className="h-3.5 w-3.5" />
                    {h.completed_today ? "Done" : "Complete"}
                  </Button>

                  <button
                    type="button"
                    onClick={() => handleDelete(h.id)}
                    className="rounded-md p-1 text-ink-muted opacity-0 transition-opacity hover:text-status-danger group-hover:opacity-100"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
