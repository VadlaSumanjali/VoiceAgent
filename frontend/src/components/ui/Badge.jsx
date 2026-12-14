const TONES = {
  neutral: "bg-subtle text-ink-muted",
  accent: "bg-accent-subtle text-accent",
  success: "bg-emerald-500/10 text-status-success",
  warning: "bg-amber-500/10 text-status-warning",
  danger: "bg-rose-500/10 text-status-danger",
};

export function Badge({ tone = "neutral", className = "", children }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium ${
        TONES[tone] || TONES.neutral
      } ${className}`}
    >
      {children}
    </span>
  );
}
