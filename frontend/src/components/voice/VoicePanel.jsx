import { MicOff, VolumeX, X } from "lucide-react";
import { Button } from "../ui/Button";
import { VoiceStatus } from "./VoiceStatus";

export function VoicePanel({
  voiceState,
  isDesktop,
  isMuted,
  isSpeaking,
  lastError,
  lastTranscript,
  lastVoiceResult,
  onToggleMute,
  onStopSpeaking,
  onClearError,
  modelName,
  rightSlot,
}) {
  const createdTask =
    lastVoiceResult?.task ||
    (lastVoiceResult?.tool_calls || []).find(
      (t) => t.tool === "create_task" && t.ok && t.result
    )?.result;
  const createdEvent =
    lastVoiceResult?.calendar_event ||
    (lastVoiceResult?.tool_calls || []).find(
      (t) => t.tool === "create_event" && t.ok && t.result?.event
    )?.result?.event;
  const detectedIntent = lastVoiceResult?.intent_analysis?.intent;

  return (
    <div className="border-b border-line px-5 py-2.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <VoiceStatus state={voiceState} />
          {modelName && (
            <>
              <span className="text-ink-muted">·</span>
              <span className="font-mono text-[11px] text-ink-muted">
                {modelName}
              </span>
            </>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          {rightSlot}
          {isSpeaking && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={onStopSpeaking}
            >
              <VolumeX className="h-3.5 w-3.5" />
              Stop
            </Button>
          )}
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={!isDesktop}
            onClick={onToggleMute}
          >
            <MicOff className="h-3.5 w-3.5" />
            {isMuted ? "Muted" : "Mute"}
          </Button>
        </div>
      </div>

      {voiceState === "recording" && (
        <p className="mt-2 rounded-lg border border-status-danger/30 bg-status-danger/5 px-2.5 py-1.5 text-[11px] text-status-danger">
          Recording from microphone... speak your command, then click Stop (or press Ctrl+Space).
        </p>
      )}

      {voiceState === "transcribing" && !lastTranscript && (
        <p className="mt-2 rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-[11px] text-ink-muted">
          Transcribing recorded audio with Voxa STT...
        </p>
      )}

      {lastTranscript &&
        (voiceState === "transcribing" ||
          voiceState === "understanding" ||
          voiceState === "creating_task" ||
          voiceState === "scheduling_event" ||
          voiceState === "saving" ||
          voiceState === "executing_tool" ||
          voiceState === "processing" ||
          voiceState === "speaking" ||
          voiceState === "completed") && (
          <div className="mt-2 space-y-1 rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-[11px] text-ink">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p>
                <span className="font-semibold text-accent">Recognized: </span>
                &ldquo;{lastTranscript}&rdquo;
              </p>
              {detectedIntent && (
                <span className="rounded bg-surface px-1.5 py-0.5 font-mono text-[10px] text-ink-muted">
                  {detectedIntent}
                </span>
              )}
            </div>
            {createdTask && (
              <p className="text-ink-muted">
                <span className="font-semibold text-status-success">Task: </span>
                {createdTask.title}
                {createdTask.priority ? ` · ${createdTask.priority}` : ""}
                {createdTask.category ? ` · ${createdTask.category}` : ""}
                {createdTask.due_date ? ` · ${createdTask.due_date}` : ""}
                {createdTask.due_time ? ` ${createdTask.due_time}` : ""}
              </p>
            )}
            {createdEvent && (
              <p className="text-ink-muted">
                <span className="font-semibold text-accent">Event: </span>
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
          </div>
        )}

      {lastError && (
        <div className="mt-2 flex items-center justify-between gap-2 rounded-lg border border-status-danger/30 bg-status-danger/5 px-2.5 py-1.5 text-[11px] text-status-danger">
          <span>{lastError}</span>
          {onClearError && (
            <button
              type="button"
              onClick={onClearError}
              aria-label="Dismiss voice error"
              className="shrink-0 opacity-70 hover:opacity-100"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      )}
    </div>
  );
}
