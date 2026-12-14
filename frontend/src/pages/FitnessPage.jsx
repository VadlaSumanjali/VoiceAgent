import { useCallback, useEffect, useState } from "react";
import { Activity, CheckCircle2, Plus, Trash2 } from "lucide-react";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { api } from "../services/apiClient";

export function FitnessPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [composerOpen, setComposerOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [workoutType, setWorkoutType] = useState("strength");
  const [scheduledDate, setScheduledDate] = useState(() =>
    new Date().toISOString().slice(0, 10)
  );
  const [durationMinutes, setDurationMinutes] = useState(45);

  const loadFitness = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getFitness();
      setData(res);
    } catch (err) {
      setError(err.message || "Failed to load fitness data");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadFitness();
  }, [loadFitness]);

  async function handleCreateWorkout(e) {
    e.preventDefault();
    if (!title.trim()) return;
    try {
      await api.createWorkout({
        title: title.trim(),
        workout_type: workoutType,
        scheduled_date: scheduledDate,
        duration_minutes: Number(durationMinutes),
        status: "planned",
      });
      setTitle("");
      setComposerOpen(false);
      await loadFitness();
    } catch (err) {
      setError(err.message || "Failed to create workout");
    }
  }

  async function handleMarkCompleted(workout) {
    try {
      await api.updateWorkout(workout.id, { status: "completed" });
      await loadFitness();
    } catch (err) {
      setError(err.message || "Failed to update workout");
    }
  }

  async function handleDelete(id) {
    try {
      await api.deleteWorkout(id);
      await loadFitness();
    } catch (err) {
      setError(err.message || "Failed to delete workout");
    }
  }

  return (
    <div className="space-y-4">
      {/* Compact Activity Strip */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-line bg-surface px-5 py-3.5 shadow-soft">
        <div className="flex flex-wrap items-center gap-6 text-xs">
          <div>
            <span className="text-ink-muted">Today</span>
            <p className="mt-0.5 text-sm font-semibold text-ink">
              {data ? `${data.summary.active_minutes_today} min` : "—"}
            </p>
          </div>
          <div className="h-6 w-px bg-line" />
          <div>
            <span className="text-ink-muted">Completed (7d)</span>
            <p className="mt-0.5 text-sm font-semibold text-ink">
              {data ? `${data.summary.completed_last_7_days} sessions` : "—"}
            </p>
          </div>
          <div className="h-6 w-px bg-line" />
          <div>
            <span className="text-ink-muted">Active time (7d)</span>
            <p className="mt-0.5 text-sm font-semibold text-ink">
              {data ? `${data.summary.active_minutes_last_7_days} min` : "—"}
            </p>
          </div>
        </div>

        <Button
          type="button"
          variant="primary"
          size="sm"
          onClick={() => setComposerOpen((prev) => !prev)}
        >
          <Plus className="h-3.5 w-3.5" />
          Schedule or Log Workout
        </Button>
      </div>

      {composerOpen && (
        <form
          onSubmit={handleCreateWorkout}
          className="rounded-xl border border-line bg-surface p-4 shadow-panel"
        >
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-5">
            <input
              type="text"
              autoFocus
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Workout title"
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            />
            <select
              value={workoutType}
              onChange={(e) => setWorkoutType(e.target.value)}
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            >
              <option value="strength">Strength</option>
              <option value="cardio">Cardio</option>
              <option value="mobility">Mobility</option>
              <option value="sports">Sports</option>
            </select>
            <input
              type="date"
              value={scheduledDate}
              onChange={(e) => setScheduledDate(e.target.value)}
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            />
            <input
              type="number"
              min={5}
              max={600}
              value={durationMinutes}
              onChange={(e) => setDurationMinutes(e.target.value)}
              title="Duration in minutes"
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            />
            <Button type="submit" variant="primary">
              Add Workout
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
            Loading workouts...
          </p>
        ) : !data || data.workouts.length === 0 ? (
          <EmptyState
            icon={Activity}
            title="No workouts logged"
            description="Schedule or log user-measured workout sessions here."
            action={
              <Button
                type="button"
                size="sm"
                onClick={() => setComposerOpen(true)}
              >
                <Plus className="h-3.5 w-3.5" />
                Add Workout
              </Button>
            }
          />
        ) : (
          <ul className="divide-y divide-line">
            {data.workouts.map((w) => (
              <li
                key={w.id}
                className="group flex items-center justify-between gap-4 px-4 py-3.5 transition-colors hover:bg-canvas/60"
              >
                <div>
                  <p className="text-[13px] font-medium text-ink">{w.title}</p>
                  <p className="mt-0.5 text-xs capitalize text-ink-muted">
                    {w.workout_type} · {w.scheduled_date} · {w.duration_minutes} min
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge
                    tone={w.status === "completed" ? "success" : "neutral"}
                  >
                    {w.status}
                  </Badge>
                  {w.status !== "completed" && (
                    <Button
                      type="button"
                      size="sm"
                      variant="secondary"
                      onClick={() => handleMarkCompleted(w)}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Complete
                    </Button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleDelete(w.id)}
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
