const VOICE_STATE_META = {
  idle: { label: "Idle", dot: "bg-slate-400" },
  starting: { label: "Starting mic...", dot: "bg-accent animate-pulse" },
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

export function VoiceStatus({ state = "idle", onClick, className = "" }) {
  const meta = VOICE_STATE_META[state] || VOICE_STATE_META.idle;
  const Comp = onClick ? "button" : "span";

  return (
    <Comp
      type={onClick ? "button" : undefined}
      onClick={onClick}
      className={`inline-flex h-7 items-center gap-1.5 rounded-full border border-line bg-canvas px-2.5 text-[11px] font-medium text-ink-muted transition-colors hover:text-ink ${className}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${meta.dot}`} />
      <span>{meta.label}</span>
    </Comp>
  );
}
