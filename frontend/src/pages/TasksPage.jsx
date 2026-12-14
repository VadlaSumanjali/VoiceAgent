import { useCallback, useEffect, useState } from "react";
import { Check, CheckSquare, Plus, Search, Trash2 } from "lucide-react";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { useApp } from "../context/AppContext";
import { api } from "../services/apiClient";

const VIEWS = [
  { id: "all", label: "All" },
  { id: "today", label: "Today" },
  { id: "upcoming", label: "Upcoming" },
  { id: "completed", label: "Completed" },
  { id: "overdue", label: "Overdue" },
];

const PRIORITY_DOTS = {
  urgent: "bg-status-danger",
  high: "bg-status-warning",
  medium: "bg-accent",
  low: "bg-slate-300 dark:bg-slate-600",
};

export function TasksPage() {
  const { lastVoiceResult } = useApp();
  const [tasks, setTasks] = useState([]);
  const [view, setView] = useState("all");
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState("created_at");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [composerOpen, setComposerOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState("medium");
  const [category, setCategory] = useState("general");
  const [dueDate, setDueDate] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadTasks = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listTasks({
        view: view === "all" ? undefined : view,
        search: search.trim() || undefined,
        sort_by: sortBy,
      });
      setTasks(res.items || []);
    } catch (err) {
      setError(err.message || "Failed to load tasks");
    } finally {
      setLoading(false);
    }
  }, [view, search, sortBy]);

  useEffect(() => {
    loadTasks();
  }, [loadTasks]);

  useEffect(() => {
    if (lastVoiceResult) {
      loadTasks();
    }
  }, [lastVoiceResult, loadTasks]);

  async function handleCreate(e) {
    e.preventDefault();
    if (!title.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      await api.createTask({
        title: title.trim(),
        description: description.trim(),
        priority,
        category: category.trim() || "general",
        due_date: dueDate || null,
      });
      setTitle("");
      setDescription("");
      setDueDate("");
      setComposerOpen(false);
      await loadTasks();
    } catch (err) {
      setError(err.message || "Failed to create task");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleToggleComplete(task) {
    try {
      if (task.status === "completed") {
        await api.updateTask(task.id, { status: "pending" });
      } else {
        await api.completeTask(task.id);
      }
      await loadTasks();
    } catch (err) {
      setError(err.message || "Failed to update task");
    }
  }

  async function handleDelete(taskId) {
    try {
      await api.deleteTask(taskId);
      await loadTasks();
    } catch (err) {
      setError(err.message || "Failed to delete task");
    }
  }

  return (
    <div className="space-y-4">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1 rounded-lg border border-line bg-surface p-0.5 shadow-soft">
          {VIEWS.map((v) => (
            <button
              key={v.id}
              type="button"
              onClick={() => setView(v.id)}
              className={`h-7 rounded-md px-2.5 text-xs font-medium transition-colors ${
                view === v.id
                  ? "bg-accent-subtle text-accent"
                  : "text-ink-muted hover:text-ink"
              }`}
            >
              {v.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-muted" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter tasks..."
              className="h-8 w-44 rounded-lg border border-line bg-surface pl-8 pr-2.5 text-xs text-ink placeholder-ink-muted focus:border-accent focus:outline-none"
            />
          </div>

          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            aria-label="Sort tasks"
            className="h-8 rounded-lg border border-line bg-surface px-2.5 text-xs text-ink focus:border-accent focus:outline-none"
          >
            <option value="created_at">Newest</option>
            <option value="priority">Priority</option>
            <option value="due_date">Due Date</option>
          </select>

          <Button
            type="button"
            variant="primary"
            size="sm"
            onClick={() => setComposerOpen((prev) => !prev)}
          >
            <Plus className="h-3.5 w-3.5" />
            Add Task
          </Button>
        </div>
      </div>

      {/* Collapsible Task Composer */}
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
              placeholder="Task title..."
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink placeholder-ink-muted focus:border-accent focus:outline-none md:col-span-2"
            />
            <input
              type="text"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              placeholder="Category"
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink placeholder-ink-muted focus:border-accent focus:outline-none"
            />
            <select
              value={priority}
              onChange={(e) => setPriority(e.target.value)}
              aria-label="Task priority"
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="urgent">Urgent</option>
            </select>
            <input
              type="date"
              value={dueDate}
              onChange={(e) => setDueDate(e.target.value)}
              aria-label="Due date"
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            />
            <div className="flex gap-1.5">
              <Button type="submit" variant="primary" disabled={submitting} className="flex-1">
                Save
              </Button>
              <Button
                type="button"
                variant="ghost"
                onClick={() => setComposerOpen(false)}
              >
                Cancel
              </Button>
            </div>
          </div>
          <input
            type="text"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Notes or details (optional)"
            className="mt-2.5 h-8 w-full rounded-lg border border-line bg-canvas px-3 text-xs text-ink placeholder-ink-muted focus:border-accent focus:outline-none"
          />
        </form>
      )}

      {error && (
        <div className="rounded-lg border border-status-danger/30 bg-status-danger/5 px-3.5 py-2 text-xs text-status-danger">
          {error}
        </div>
      )}

      {/* Clean Linear-style Task List */}
      <div className="overflow-hidden rounded-xl border border-line bg-surface shadow-soft">
        {loading ? (
          <p className="py-10 text-center text-xs text-ink-muted">
            Loading tasks...
          </p>
        ) : tasks.length === 0 ? (
          <EmptyState
            icon={CheckSquare}
            title="No tasks in this view"
            description="Create a task to organize your priorities and reminders."
            action={
              <Button
                type="button"
                size="sm"
                onClick={() => setComposerOpen(true)}
              >
                <Plus className="h-3.5 w-3.5" />
                Add Task
              </Button>
            }
          />
        ) : (
          <ul className="divide-y divide-line">
            {tasks.map((task) => {
              const done = task.status === "completed";
              return (
                <li
                  key={task.id}
                  className="group flex items-center justify-between gap-4 px-4 py-3 transition-colors hover:bg-canvas/60"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <button
                      type="button"
                      onClick={() => handleToggleComplete(task)}
                      aria-label={`Mark ${task.title} complete`}
                      className={`flex h-4 w-4 shrink-0 items-center justify-center rounded border transition-colors ${
                        done
                          ? "border-status-success bg-status-success text-white"
                          : "border-ink-muted/40 text-transparent hover:border-accent"
                      }`}
                    >
                      <Check className="h-3 w-3" />
                    </button>

                    <span
                      className={`h-2 w-2 shrink-0 rounded-full ${
                        PRIORITY_DOTS[task.priority] || PRIORITY_DOTS.medium
                      }`}
                      title={`Priority: ${task.priority}`}
                    />

                    <div className="min-w-0">
                      <p
                        className={`truncate text-[13px] font-medium ${
                          done ? "text-ink-muted line-through" : "text-ink"
                        }`}
                      >
                        {task.title}
                      </p>
                      {task.description && (
                        <p className="truncate text-xs text-ink-muted">
                          {task.description}
                        </p>
                      )}
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-2">
                    {done && <Badge tone="success">Completed</Badge>}
                    <Badge tone="neutral">{task.category}</Badge>
                    {(task.due_date || task.due_time) && (
                      <span className="text-xs text-ink-muted">
                        {[task.due_date, task.due_time].filter(Boolean).join(" ")}
                      </span>
                    )}
                    <button
                      type="button"
                      onClick={() => handleDelete(task.id)}
                      aria-label={`Delete ${task.title}`}
                      className="rounded-md p-1 text-ink-muted opacity-0 transition-opacity hover:text-status-danger group-hover:opacity-100"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
