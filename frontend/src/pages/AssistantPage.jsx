import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  Mic,
  Paperclip,
  Plus,
  Send,
  ShieldAlert,
  Square,
  Trash2,
  X,
} from "lucide-react";
import { Button } from "../components/ui/Button";
import { VoicePanel } from "../components/voice/VoicePanel";
import { useVoice } from "../hooks/useVoice";
import { api } from "../services/apiClient";
import { voiceService } from "../services/voiceService";

const SUGGESTED_PROMPTS = [
  "What is my schedule today?",
  "Show my pending tasks",
  "Create a task to review notes at 6 PM",
  "Log 500 ml of water",
];

export function AssistantPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const voice = useVoice();

  const fileInputRef = useRef(null);
  const messagesEndRef = useRef(null);

  const [conversations, setConversations] = useState([]);
  const [activeId, setActiveId] = useState(() => searchParams.get("c") || null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [attachment, setAttachment] = useState(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const [pendingApproval, setPendingApproval] = useState(null);
  const [aiModelName, setAiModelName] = useState("gemini-3.5-flash-lite");
  const activeIdRef = useRef(activeId);
  activeIdRef.current = activeId;

  const loadConversations = useCallback(async () => {
    try {
      const res = await api.listConversations();
      const list = res.items || [];
      setConversations(list);
      const current = activeIdRef.current;
      const stillExists = current && list.some((c) => c.id === current);
      if (current && !stillExists) {
        const fallbackId = list.length > 0 ? list[0].id : null;
        setActiveId(fallbackId);
        setSearchParams(fallbackId ? { c: fallbackId } : {});
        if (!fallbackId) setMessages([]);
      } else if (list.length > 0 && !current) {
        setActiveId(list[0].id);
      }
    } catch (err) {
      setError(err.message || "Could not load conversations");
    }
  }, [setSearchParams]);

  const loadMessages = useCallback(async (convId) => {
    if (!convId) {
      setMessages([]);
      return;
    }
    try {
      const res = await api.getConversation(convId);
      setMessages(res.messages || []);
      setError(null);
    } catch (err) {
      if (err?.status === 404) {
        console.warn("[assistant] Stale conversation cleared:", convId);
        setActiveId(null);
        setSearchParams({});
        setMessages([]);
        voiceService.setActiveConversationId(null);
        loadConversations();
        return;
      }
      setError(err.message || "Could not load conversation history");
    }
  }, [loadConversations, setSearchParams]);

  useEffect(() => {
    loadConversations();
    api
      .getSettings()
      .then((s) => {
        if (s?.ai_model) setAiModelName(s.ai_model);
      })
      .catch(() => {});
  }, [loadConversations]);

  useEffect(() => {
    const paramConv = searchParams.get("c");
    if (paramConv && paramConv !== activeId) {
      setActiveId(paramConv);
    }
  }, [searchParams, activeId]);

  useEffect(() => {
    loadMessages(activeId);
    voiceService.setActiveConversationId(activeId || null);
  }, [activeId, loadMessages]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  useEffect(() => {
    if (!voice.lastVoiceResult) return;
    if (voice.lastVoiceResult.conversation_id) {
      setActiveId(voice.lastVoiceResult.conversation_id);
      loadConversations();
      loadMessages(voice.lastVoiceResult.conversation_id);
    }
    if (voice.lastVoiceResult.approval_request) {
      setPendingApproval(voice.lastVoiceResult.approval_request);
    }
  }, [voice.lastVoiceResult, loadConversations, loadMessages]);

  async function handleNewConversation() {
    setError(null);
    try {
      const conv = await api.createConversation("New Conversation");
      setActiveId(conv.id);
      setSearchParams({ c: conv.id });
      setMessages([]);
      await loadConversations();
    } catch (err) {
      setError(err.message || "Could not create conversation");
    }
  }

  async function handleDeleteConversation(id) {
    setError(null);
    try {
      await api.deleteConversation(id);
      if (activeId === id) {
        setActiveId(null);
        setSearchParams({});
        setMessages([]);
      }
      await loadConversations();
    } catch (err) {
      setError(err.message || "Could not delete conversation");
    }
  }

  function handleAttachmentSelected(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 256 * 1024) {
      setError("Attached file must be under 256 KB.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      setAttachment({
        name: file.name,
        content: String(reader.result || "").slice(0, 6000),
      });
    };
    reader.readAsText(file);
    e.target.value = "";
  }

  async function handleSend(e, overrideText = null) {
    if (e) e.preventDefault();
    const rawText = (overrideText ?? input).trim();
    if (!rawText || sending) return;

    const fullMessage = attachment
      ? `${rawText}\n\n[Attached file: ${attachment.name}]\n${attachment.content}`
      : rawText;

    setInput("");
    setAttachment(null);
    setSending(true);
    setError(null);

    let targetConvId = activeId;
    try {
      if (!targetConvId) {
        const created = await api.createConversation(rawText.slice(0, 48));
        targetConvId = created.id;
        setActiveId(targetConvId);
        setSearchParams({ c: targetConvId });
      }
      const res = await api.sendChat({
        message: fullMessage,
        conversation_id: targetConvId,
        source: "text",
      });
      if (res.conversation_id && res.conversation_id !== targetConvId) {
        setActiveId(res.conversation_id);
        setSearchParams({ c: res.conversation_id });
      }
      if (res.approval_request) {
        setPendingApproval(res.approval_request);
      }
      await loadConversations();
      await loadMessages(res.conversation_id || targetConvId);
    } catch (err) {
      setError(err.message || "Failed to send message");
      if (targetConvId) {
        await loadConversations();
        await loadMessages(targetConvId);
      }
    } finally {
      setSending(false);
    }
  }

  async function handleApprovalDecision(decision) {
    if (!pendingApproval) return;
    setError(null);
    try {
      await api.decideApproval(pendingApproval.id, decision);
      setPendingApproval(null);
      if (activeId) await loadMessages(activeId);
    } catch (err) {
      setError(err.message || "Failed to submit approval decision");
    }
  }

  return (
    <div className="flex h-[calc(100vh-6rem)] overflow-hidden rounded-xl border border-line bg-surface shadow-panel">
      {/* Compact Conversation History Sidebar */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-line bg-canvas/60 md:flex">
        <div className="flex items-center justify-between border-b border-line px-3 py-2.5">
          <span className="text-xs font-semibold text-ink">Conversations</span>
          <button
            type="button"
            onClick={handleNewConversation}
            title="New Conversation"
            aria-label="New Conversation"
            className="flex h-7 w-7 items-center justify-center rounded-md text-ink-muted hover:bg-subtle hover:text-ink"
          >
            <Plus className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-0.5 overflow-y-auto p-2">
          {conversations.length === 0 ? (
            <p className="px-2 py-6 text-center text-xs text-ink-muted">
              No conversations yet.
            </p>
          ) : (
            conversations.map((c) => {
              const selected = activeId === c.id;
              return (
                <div
                  key={c.id}
                  className={`group flex items-center justify-between rounded-lg px-2.5 py-1.5 text-xs transition-colors ${
                    selected
                      ? "bg-accent-subtle text-accent"
                      : "text-ink-muted hover:bg-subtle hover:text-ink"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => {
                      setActiveId(c.id);
                      setSearchParams({ c: c.id });
                    }}
                    className="min-w-0 flex-1 truncate text-left font-medium"
                  >
                    {c.title}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDeleteConversation(c.id)}
                    aria-label={`Delete ${c.title}`}
                    className="ml-1.5 opacity-0 transition-opacity hover:text-status-danger group-hover:opacity-100"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              );
            })
          )}
        </div>
      </aside>

      {/* Main Conversation Workspace */}
      <section className="flex min-w-0 flex-1 flex-col bg-surface">
        <VoicePanel
          voiceState={voice.voiceState}
          isDesktop={voice.isDesktop}
          isMuted={voice.isMuted}
          isSpeaking={voice.isSpeaking}
          lastError={voice.lastError}
          lastTranscript={voice.lastTranscript}
          lastVoiceResult={voice.lastVoiceResult}
          onToggleMute={voice.toggleMute}
          onStopSpeaking={voice.stopSpeaking}
          onClearError={voice.clearError}
          modelName={aiModelName}
          rightSlot={
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="md:hidden"
              onClick={handleNewConversation}
            >
              <Plus className="h-3.5 w-3.5" />
              New
            </Button>
          }
        />

        {/* Messages Scroll Area */}
        <div className="flex-1 space-y-5 overflow-y-auto px-6 py-5">
          {messages.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center text-center">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent-subtle text-accent">
                <svg
                  viewBox="0 0 24 24"
                  className="h-5 w-5"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                >
                  <circle cx="12" cy="12" r="4" />
                  <path d="M12 2v3m0 14v3M2 12h3m14 0h3" />
                </svg>
              </div>
              <h3 className="mt-3 text-sm font-semibold text-ink">
                How can Voxa help today?
              </h3>
              <p className="mt-1 max-w-sm text-xs text-ink-muted">
                Type below or press{" "}
                <kbd className="rounded border border-line bg-subtle px-1.5 py-0.5 font-mono text-[10px]">
                  Ctrl+Space
                </kbd>{" "}
                for voice input.
              </p>
              <div className="mt-4 flex max-w-md flex-wrap justify-center gap-1.5">
                {SUGGESTED_PROMPTS.map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => handleSend(null, p)}
                    className="rounded-lg border border-line bg-canvas px-3 py-1.5 text-xs font-medium text-ink-muted transition-colors hover:border-accent/40 hover:bg-accent-subtle hover:text-accent"
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m) => {
              const isUser = m.role === "user";
              return (
                <div
                  key={m.id}
                  className={`flex ${isUser ? "justify-end" : "justify-start"}`}
                >
                  <div
                    className={`max-w-[78%] rounded-xl px-4 py-2.5 text-[13px] leading-relaxed ${
                      isUser
                        ? "bg-accent text-white"
                        : "border border-line bg-canvas text-ink"
                    }`}
                  >
                    <p className="whitespace-pre-wrap">{m.content}</p>
                    {m.tool_calls && m.tool_calls.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {m.tool_calls.map((tc, idx) => (
                          <span
                            key={idx}
                            className="rounded bg-surface px-2 py-0.5 font-mono text-[11px] text-ink-muted"
                          >
                            {tc.tool}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              );
            })
          )}

          {sending && (
            <div className="flex justify-start">
              <div className="inline-flex items-center gap-2 rounded-xl border border-line bg-canvas px-3.5 py-2 text-xs text-ink-muted">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent" />
                Voxa is thinking...
              </div>
            </div>
          )}

          {pendingApproval && (
            <div className="rounded-xl border border-status-warning/40 bg-amber-500/5 p-4 text-xs">
              <div className="flex items-start gap-2.5">
                <ShieldAlert className="mt-0.5 h-4 w-4 text-status-warning" />
                <div className="flex-1">
                  <p className="font-semibold text-ink">Confirmation required</p>
                  <p className="mt-0.5 text-ink-muted">
                    {pendingApproval.summary}
                  </p>
                  <div className="mt-3 flex gap-2">
                    <Button
                      type="button"
                      variant="primary"
                      size="sm"
                      onClick={() => handleApprovalDecision("approve")}
                    >
                      Confirm
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      onClick={() => handleApprovalDecision("cancel")}
                    >
                      Cancel
                    </Button>
                  </div>
                </div>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {error && (
          <div className="mx-5 mb-2 rounded-lg border border-status-danger/30 bg-status-danger/5 px-3 py-2 text-xs text-status-danger">
            {error}
          </div>
        )}

        {/* Fixed Bottom Composer */}
        <form
          onSubmit={(e) => handleSend(e)}
          className="border-t border-line bg-surface p-3.5"
        >
          {attachment && (
            <div className="mb-2 inline-flex items-center gap-2 rounded-lg border border-line bg-canvas px-2.5 py-1 text-xs text-ink">
              <Paperclip className="h-3 w-3 text-accent" />
              <span>{attachment.name}</span>
              <button
                type="button"
                onClick={() => setAttachment(null)}
                className="text-ink-muted hover:text-ink"
              >
                <X className="h-3 w-3" />
              </button>
            </div>
          )}

          <div className="flex items-center gap-2 rounded-xl border border-line bg-canvas px-2.5 py-1.5 focus-within:border-accent">
            <input
              ref={fileInputRef}
              type="file"
              accept=".txt,.md,.csv,.json,.log"
              onChange={handleAttachmentSelected}
              className="hidden"
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              title="Attach text file context"
              aria-label="Attach file"
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-ink-muted hover:bg-subtle hover:text-ink"
            >
              <Paperclip className="h-4 w-4" />
            </button>

            <button
              type="button"
              onClick={() => voice.toggleListening()}
              title={
                voice.isRecording
                  ? "Stop recording"
                  : voice.isDesktop
                    ? "Start voice input (Ctrl+Space)"
                    : "Start browser voice input"
              }
              aria-label="Voice input"
              className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg transition-colors ${
                voice.isRecording
                  ? "bg-status-danger text-white"
                  : "text-ink-muted hover:bg-subtle hover:text-ink"
              }`}
            >
              {voice.isRecording ? (
                <Square className="h-3.5 w-3.5" />
              ) : (
                <Mic className="h-4 w-4" />
              )}
            </button>

            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask Voxa..."
              className="h-8 flex-1 bg-transparent text-[13px] text-ink placeholder-ink-muted focus:outline-none"
            />

            <Button
              type="submit"
              variant="primary"
              size="sm"
              disabled={sending || !input.trim()}
            >
              <Send className="h-3.5 w-3.5" />
              Send
            </Button>
          </div>
        </form>
      </section>
    </div>
  );
}
