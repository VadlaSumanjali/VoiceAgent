import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Calendar,
  Check,
  CheckSquare,
  Flame,
  Mic,
  Plus,
  Send,
  Square,
} from "lucide-react";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { VoiceStatus } from "../components/voice/VoiceStatus";
import { useApp } from "../context/AppContext";
import { useVoice } from "../hooks/useVoice";
import { api } from "../services/apiClient";

const SUGGESTED_COMMANDS = [
  "What is my schedule today?",
  "What tasks are pending?",
  "Remind me to review notes at 6 PM",
  "Track my daily water intake",
];

const PRIORITY_DOTS = {
  urgent: "bg-status-danger",
  high: "bg-status-warning",
  medium: "bg-accent",
  low: "bg-slate-300 dark:bg-slate-600",
};

function getGreeting(hour) {
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

export function DashboardPage() {
  const navigate = useNavigate();
  const { healthState } = useApp();
  const voice = useVoice();

  const [now, setNow] = useState(() => new Date());
  const [summary, setSummary] = useState(null);
  const [recentConversations, setRecentConversations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [promptInput, setPromptInput] = useState("");
  const [sendingPrompt, setSendingPrompt] = useState(false);
  const [quickTaskOpen, setQuickTaskOpen] = useState(false);
  const [quickTaskTitle, setQuickTaskTitle] = useState("");

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 30000);
    return () => clearInterval(t);
  }, []);

  const loadWorkspace = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sumRes, convRes] = await Promise.all([
        api.dashboardSummary(),
        api.listConversations().catch(() => ({ items: [] })),
      ]);
      setSummary(sumRes);
      setRecentConversations((convRes.items || []).slice(0, 3));
    } catch (err) {
      setError(err.message || "Unable to load workspace data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadWorkspace();
  }, [loadWorkspace]);

  useEffect(() => {
    if (voice.lastVoiceResult) {
      loadWorkspace();
    }
  }, [voice.lastVoiceResult, loadWorkspace]);

  async function handleAskSubmit(e, overrideText = null) {
    if (e) e.preventDefault();
    const text = (overrideText ?? promptInput).trim();
    if (!text || sendingPrompt) return;
    setSendingPrompt(true);
    try {
      const res = await api.sendChat({ message: text, source: "text" });
      setPromptInput("");
      navigate(`/assistant?c=${encodeURIComponent(res.conversation_id)}`);
    } catch (err) {
      setError(err.message || "Could not send request to assistant.");
    } finally {
      setSendingPrompt(false);
    }
  }

  async function handleQuickTask(e) {
    e.preventDefault();
    if (!quickTaskTitle.trim()) return;
    try {
      await api.createTask({
        title: quickTaskTitle.trim(),
        due_date: new Date().toISOString().slice(0, 10),
        priority: "medium",
      });
      setQuickTaskTitle("");
      setQuickTaskOpen(false);
      await loadWorkspace();
    } catch (err) {
      setError(err.message || "Could not create task.");
    }
  }

  async function handleCompleteTask(taskId) {
    try {
      await api.completeTask(taskId);
      await loadWorkspace();
    } catch (err) {
      setError(err.message || "Could not complete task.");
    }
  }

  const isRecording = voice.isRecording;
  const nextMeeting = summary?.calendar?.upcoming?.[0] || null;
  const dueTasks = summary?.tasks?.focus_tasks || summary?.tasks?.due_today || [];
  const totalHabits = summary?.habits?.total_count || 0;
  const doneHabits = summary?.habits?.completed_today_count || 0;
  const habitPct = totalHabits > 0 ? Math.round((doneHabits / totalHabits) * 100) : 0;

  return (
    <div className="space-y-6">
      {/* 1. Welcome Row */}
      <section className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-ink">
            {getGreeting(now.getHours())}
          </h2>
          <p className="mt-0.5 text-[13px] text-ink-muted">
            {now.toLocaleDateString(undefined, {
              weekday: "long",
              month: "long",
              day: "numeric",
            })}{" "}
            ·{" "}
            {now.toLocaleTimeString(undefined, {
              hour: "2-digit",
              minute: "2-digit",
            })}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => setQuickTaskOpen((prev) => !prev)}
          >
            <Plus className="h-3.5 w-3.5" />
            Create task
          </Button>
          <Button
            type="button"
            variant="primary"
            size="sm"
            onClick={() => navigate("/assistant")}
          >
            Ask AI
            <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        </div>
      </section>

      {/* Inline Quick Task Drawer */}
      {quickTaskOpen && (
        <form
          onSubmit={handleQuickTask}
          className="flex items-center gap-2 rounded-xl border border-line bg-surface p-2.5 shadow-soft"
        >
          <input
            type="text"
            autoFocus
            value={quickTaskTitle}
            onChange={(e) => setQuickTaskTitle(e.target.value)}
            placeholder="New task for today..."
            className="h-8 flex-1 bg-transparent px-2 text-[13px] text-ink placeholder-ink-muted focus:outline-none"
          />
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setQuickTaskOpen(false)}
          >
            Cancel
          </Button>
          <Button type="submit" variant="primary" size="sm">
            Add
          </Button>
        </form>
      )}

      {error && (
        <div className="rounded-lg border border-status-danger/30 bg-status-danger/5 px-3.5 py-2.5 text-xs text-status-danger">
          {error}
        </div>
      )}

      {/* 2. AI Assistant Centerpiece */}
      <section className="rounded-xl border border-line bg-surface p-5 shadow-panel">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-accent-subtle text-accent">
              <svg
                viewBox="0 0 24 24"
                className="h-4 w-4"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
              >
                <circle cx="12" cy="12" r="4" />
                <path d="M12 2v3m0 14v3M2 12h3m14 0h3" />
              </svg>
            </div>
            <div>
              <h3 className="text-[13px] font-semibold text-ink">
                Voxa Voice & AI
              </h3>
              <p className="text-[11px] text-ink-muted">
                Natural-language scheduling, tasks, wellness, and triage
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <VoiceStatus state={voice.voiceState} />
            <Badge tone={healthState.connected ? "success" : "danger"}>
              {healthState.connected ? "API Ready" : "Offline"}
            </Badge>
          </div>
        </div>

        <form onSubmit={(e) => handleAskSubmit(e)} className="mt-4">
          <div className="flex items-center gap-2 rounded-xl border border-line bg-canvas px-3 py-2 focus-within:border-accent">
            <input
              type="text"
              value={promptInput}
              onChange={(e) => setPromptInput(e.target.value)}
              placeholder="Ask Voxa or give a command (e.g., 'Remind me to study Java at 7 PM')..."
              className="h-8 flex-1 bg-transparent text-[13px] text-ink placeholder-ink-muted focus:outline-none"
            />
            <button
              type="button"
              onClick={() => voice.toggleListening()}
              title={
                isRecording
                  ? "Stop recording"
                  : voice.isDesktop
                    ? "Start voice input (Ctrl+Space)"
                    : "Start browser voice input"
              }
              aria-label="Voice input"
              className={`flex h-8 w-8 items-center justify-center rounded-lg transition-colors ${
                isRecording
                  ? "bg-status-danger text-white"
                  : "text-ink-muted hover:bg-subtle hover:text-ink"
              }`}
            >
              {isRecording ? (
                <Square className="h-3.5 w-3.5" />
              ) : (
                <Mic className="h-4 w-4" />
              )}
            </button>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              disabled={sendingPrompt || !promptInput.trim()}
            >
              <Send className="h-3.5 w-3.5" />
              {sendingPrompt ? "Sending" : "Ask"}
            </Button>
          </div>
        </form>

        {voice.voiceState === "recording" && (
          <div className="mt-2.5 rounded-lg border border-status-danger/30 bg-status-danger/5 px-3 py-2 text-xs text-status-danger">
            Recording from microphone... speak your command, then click Stop.
          </div>
        )}

        {voice.voiceState === "transcribing" && !voice.lastTranscript && (
          <div className="mt-2.5 rounded-lg border border-line bg-canvas px-3 py-2 text-xs text-ink-muted">
            Transcribing recorded audio...
          </div>
        )}

        {voice.lastTranscript && (
          <div className="mt-2.5 space-y-1 rounded-lg border border-line bg-canvas px-3 py-2 text-xs text-ink">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="font-semibold text-accent">Recognized: </span>
                &ldquo;{voice.lastTranscript}&rdquo;
              </div>
              {voice.lastVoiceResult?.intent_analysis?.intent && (
                <span className="rounded bg-surface px-1.5 py-0.5 font-mono text-[10px] text-ink-muted">
                  {voice.lastVoiceResult.intent_analysis.intent}
                </span>
              )}
            </div>
            {(() => {
              const createdTask =
                voice.lastVoiceResult?.task ||
                (voice.lastVoiceResult?.tool_calls || []).find(
                  (t) => t.tool === "create_task" && t.ok && t.result
                )?.result;
              const createdEvent =
                voice.lastVoiceResult?.calendar_event ||
                (voice.lastVoiceResult?.tool_calls || []).find(
                  (t) => t.tool === "create_event" && t.ok && t.result?.event
                )?.result?.event;
              return (
                <>
                  {createdTask && (
                    <p className="text-[11px] text-ink-muted">
                      <span className="font-semibold text-status-success">Task created: </span>
                      {createdTask.title} · {createdTask.priority} · {createdTask.category}
                      {createdTask.due_date ? ` · ${createdTask.due_date}` : ""}
                      {createdTask.due_time ? ` ${createdTask.due_time}` : ""}
                    </p>
                  )}
                  {createdEvent && (
                    <p className="text-[11px] text-ink-muted">
                      <span className="font-semibold text-accent">Event scheduled: </span>
                      {createdEvent.title} ·{" "}
                      {new Date(createdEvent.start_time).toLocaleString([], {
                        month: "short",
                        day: "numeric",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                      {createdEvent.linked_task_id ? " · linked to task" : ""}
                    </p>
                  )}
                </>
              );
            })()}
            {voice.lastVoiceResult?.transcript === voice.lastTranscript &&
              voice.lastVoiceResult?.assistant_message?.content && (
                <p className="text-ink-muted">
                  {voice.lastVoiceResult.assistant_message.content}
                </p>
              )}
          </div>
        )}

        {voice.lastError && (
          <div className="mt-2.5 flex items-center justify-between gap-2 rounded-lg border border-status-danger/30 bg-status-danger/5 px-3 py-2 text-xs text-status-danger">
            <span>{voice.lastError}</span>
            <button
              type="button"
              onClick={voice.clearError}
              className="shrink-0 font-medium underline hover:no-underline"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Suggested Commands */}
        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          {SUGGESTED_COMMANDS.map((cmd) => (
            <button
              key={cmd}
              type="button"
              onClick={() => handleAskSubmit(null, cmd)}
              className="rounded-lg border border-line bg-canvas px-2.5 py-1 text-[11px] font-medium text-ink-muted transition-colors hover:border-accent/40 hover:bg-accent-subtle hover:text-accent"
            >
              {cmd}
            </button>
          ))}
        </div>

        {/* Recent Assistant Activity */}
        {recentConversations.length > 0 && (
          <div className="mt-4 border-t border-line pt-3">
            <div className="mb-1.5 flex items-center justify-between">
              <span className="text-[11px] font-medium uppercase tracking-wider text-ink-muted">
                Recent conversations
              </span>
              <button
                type="button"
                onClick={() => navigate("/assistant")}
                className="text-[11px] font-medium text-accent hover:underline"
              >
                View all
              </button>
            </div>
            <div className="space-y-1">
              {recentConversations.map((conv) => (
                <button
                  key={conv.id}
                  type="button"
                  onClick={() =>
                    navigate(`/assistant?c=${encodeURIComponent(conv.id)}`)
                  }
                  className="flex w-full items-center justify-between rounded-lg px-2 py-1.5 text-left text-xs text-ink transition-colors hover:bg-subtle"
                >
                  <span className="truncate font-medium">{conv.title}</span>
                  <span className="ml-3 shrink-0 text-[11px] text-ink-muted">
                    {new Date(conv.updated_at).toLocaleDateString()}
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* 3. Today's Focus + 4. Activity & Overview */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        {/* Today's Focus (3 cols) */}
        <section className="rounded-xl border border-line bg-surface p-5 shadow-soft lg:col-span-3">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-[13px] font-semibold text-ink">
              Today&apos;s focus
            </h3>
            <button
              type="button"
              onClick={() => navigate("/tasks")}
              className="text-xs font-medium text-accent hover:underline"
            >
              All tasks
            </button>
          </div>

          {loading ? (
            <p className="py-6 text-center text-xs text-ink-muted">
              Loading focus items...
            </p>
          ) : dueTasks.length === 0 && !nextMeeting ? (
            <EmptyState
              icon={CheckSquare}
              title="Your day is clear"
              description="Create a task for today or schedule an appointment to focus on."
              action={
                <div className="flex gap-2">
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => setQuickTaskOpen(true)}
                  >
                    Create task
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => navigate("/calendar")}
                  >
                    Schedule meeting
                  </Button>
                </div>
              }
            />
          ) : (
            <div className="divide-y divide-line">
              {dueTasks.map((task) => (
                <div
                  key={task.id}
                  className="flex items-center justify-between gap-3 py-2.5 first:pt-0"
                >
                  <div className="flex min-w-0 items-center gap-2.5">
                    <button
                      type="button"
                      onClick={() => handleCompleteTask(task.id)}
                      aria-label={`Complete ${task.title}`}
                      className="flex h-4 w-4 shrink-0 items-center justify-center rounded border border-ink-muted/40 text-transparent transition-colors hover:border-accent hover:text-accent"
                    >
                      <Check className="h-3 w-3" />
                    </button>
                    <span
                      className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                        PRIORITY_DOTS[task.priority] || PRIORITY_DOTS.medium
                      }`}
                      title={`Priority: ${task.priority}`}
                    />
                    <span className="truncate text-[13px] font-medium text-ink">
                      {task.title}
                    </span>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    {(task.due_date || task.due_time) && (
                      <span className="text-[11px] text-ink-muted">
                        {[task.due_date, task.due_time].filter(Boolean).join(" ")}
                      </span>
                    )}
                    <Badge tone="neutral">{task.category}</Badge>
                  </div>
                </div>
              ))}

              {summary?.calendar?.upcoming?.slice(0, 3).map((ev) => (
                <div
                  key={ev.id}
                  className="flex items-center justify-between gap-3 py-2.5 last:pb-0"
                >
                  <div className="flex min-w-0 items-center gap-2.5">
                    <Calendar className="h-3.5 w-3.5 shrink-0 text-accent" />
                    <span className="truncate text-[13px] font-medium text-ink">
                      {ev.title}
                    </span>
                  </div>
                  <span className="shrink-0 text-xs text-ink-muted">
                    {new Date(ev.start_time).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Activity & Overview (2 cols) */}
        <section className="rounded-xl border border-line bg-surface p-5 shadow-soft lg:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-[13px] font-semibold text-ink">Overview</h3>
            <span className="text-[11px] text-ink-muted">Live status</span>
          </div>

          <div className="divide-y divide-line text-[13px]">
            <div className="flex items-center justify-between py-2.5 first:pt-0">
              <span className="text-ink-muted">Next meeting</span>
              <span className="max-w-[160px] truncate font-medium text-ink">
                {nextMeeting
                  ? `${nextMeeting.title} · ${new Date(
                      nextMeeting.start_time
                    ).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}`
                  : "None scheduled"}
              </span>
            </div>

            <div className="flex items-center justify-between py-2.5">
              <span className="text-ink-muted">Pending tasks</span>
              <span className="font-medium text-ink">
                {summary
                  ? `${summary.tasks.pending_count} open${
                      summary.tasks.overdue_count
                        ? ` (${summary.tasks.overdue_count} overdue)`
                        : ""
                    }`
                  : "—"}
              </span>
            </div>

            <div className="py-2.5">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 text-ink-muted">
                  <Flame className="h-3.5 w-3.5 text-status-warning" />
                  Habit progress
                </span>
                <span className="font-medium text-ink">
                  {totalHabits > 0 ? `${doneHabits}/${totalHabits}` : "No habits"}
                </span>
              </div>
              {totalHabits > 0 && (
                <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-subtle">
                  <div
                    className="h-full rounded-full bg-accent transition-all duration-300"
                    style={{ width: `${habitPct}%` }}
                  />
                </div>
              )}
            </div>

            <div className="flex items-center justify-between py-2.5 last:pb-0">
              <span className="text-ink-muted">System status</span>
              <span className="font-medium text-ink">
                {healthState.connected ? "Healthy" : "Offline"} ·{" "}
                <span className="capitalize">
                  {voice.voiceState}
                </span>
              </span>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
