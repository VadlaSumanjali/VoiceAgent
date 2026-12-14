export function Button({
  variant = "secondary",
  size = "md",
  className = "",
  children,
  ...props
}) {
  const variants = {
    primary:
      "bg-accent text-white hover:bg-accent-hover shadow-soft disabled:opacity-50",
    secondary:
      "bg-surface text-ink border border-line hover:bg-subtle shadow-soft disabled:opacity-50",
    ghost:
      "bg-transparent text-ink-muted hover:bg-subtle hover:text-ink disabled:opacity-50",
    danger:
      "bg-status-danger text-white hover:opacity-90 shadow-soft disabled:opacity-50",
  };

  const sizes = {
    sm: "h-8 px-3 text-xs",
    md: "h-9 px-3.5 text-[13px]",
    icon: "h-8 w-8 p-0",
  };

  return (
    <button
      className={`inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition-colors duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent/40 disabled:cursor-not-allowed ${
        variants[variant] || variants.secondary
      } ${sizes[size] || sizes.md} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}
