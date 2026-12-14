export function EmptyState({ icon: Icon, title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center py-8 text-center">
      {Icon && (
        <div className="mb-2.5 flex h-9 w-9 items-center justify-center rounded-lg bg-subtle text-ink-muted">
          <Icon className="h-4 w-4" />
        </div>
      )}
      <p className="text-[13px] font-medium text-ink">{title}</p>
      {description && (
        <p className="mt-0.5 max-w-xs text-xs text-ink-muted">{description}</p>
      )}
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}
