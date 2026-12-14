import { useCallback, useEffect, useState } from "react";
import {
  FileText,
  Mail,
  Plus,
  Search,
  Send,
  ShieldAlert,
  Sparkles,
  Star,
  Trash2,
} from "lucide-react";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { api } from "../services/apiClient";

export function EmailPage() {
  const [emails, setEmails] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [providerStatus, setProviderStatus] = useState(null);
  const [folder, setFolder] = useState("inbox");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [infoMsg, setInfoMsg] = useState(null);

  const [composeOpen, setComposeOpen] = useState(false);
  const [recipient, setRecipient] = useState("");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [pendingApproval, setPendingApproval] = useState(null);

  const [showImport, setShowImport] = useState(false);
  const [importSender, setImportSender] = useState("");
  const [importSubject, setImportSubject] = useState("");
  const [importBody, setImportBody] = useState("");

  const loadEmails = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listEmails({
        folder,
        search: search.trim() || undefined,
      });
      const list = res.items || [];
      setEmails(list);
      setProviderStatus(res.provider_status || null);
      if (list.length > 0 && !list.some((e) => e.id === selectedId)) {
        setSelectedId(list[0].id);
      } else if (list.length === 0) {
        setSelectedId(null);
      }
    } catch (err) {
      setError(err.message || "Failed to load emails");
    } finally {
      setLoading(false);
    }
  }, [folder, search, selectedId]);

  useEffect(() => {
    loadEmails();
  }, [loadEmails]);

  async function handleSaveDraft(e) {
    e.preventDefault();
    setError(null);
    setInfoMsg(null);
    try {
      await api.createDraft({ recipient, subject, body });
      setRecipient("");
      setSubject("");
      setBody("");
      setComposeOpen(false);
      setFolder("drafts");
      setInfoMsg("Draft saved locally.");
      await loadEmails();
    } catch (err) {
      setError(err.message || "Failed to save draft");
    }
  }

  async function handleRequestSend(draft) {
    setError(null);
    setInfoMsg(null);
    try {
      const res = await api.sendEmail({ draft_id: draft.id });
      if (res.status === "approval_required") {
        setPendingApproval(res.approval_request);
      }
      await loadEmails();
    } catch (err) {
      setError(err.message || "Send request failed");
    }
  }

  async function handleConfirmApproval(decision) {
    if (!pendingApproval) return;
    setError(null);
    try {
      await api.decideApproval(pendingApproval.id, decision);
      if (decision === "approve") {
        await api.sendEmail({
          draft_id: pendingApproval.payload?.draft_id || undefined,
          recipient: pendingApproval.payload?.recipient,
          subject: pendingApproval.payload?.subject,
          approval_id: pendingApproval.id,
        });
        setInfoMsg("Email sent.");
      } else {
        setInfoMsg("Email send cancelled.");
      }
    } catch (err) {
      setError(err.message || "Approval execution failed");
    } finally {
      setPendingApproval(null);
      await loadEmails();
    }
  }

  async function handleSummarize(id) {
    try {
      await api.summarizeEmail(id);
      await loadEmails();
    } catch (err) {
      setError(err.message || "Could not summarize email");
    }
  }

  async function handleToggleImportant(id) {
    try {
      await api.toggleEmailImportant(id);
      await loadEmails();
    } catch (err) {
      setError(err.message || "Could not toggle important flag");
    }
  }

  async function handleDelete(id) {
    try {
      await api.deleteEmail(id);
      await loadEmails();
    } catch (err) {
      setError(err.message || "Could not delete email");
    }
  }

  async function handleImportEmail(e) {
    e.preventDefault();
    setError(null);
    setInfoMsg(null);
    try {
      await api.importLocalEmail({
        sender: importSender,
        subject: importSubject,
        body: importBody,
      });
      setImportSender("");
      setImportSubject("");
      setImportBody("");
      setShowImport(false);
      setFolder("inbox");
      setInfoMsg("Email imported to local inbox.");
      await loadEmails();
    } catch (err) {
      setError(err.message || "Could not import email");
    }
  }

  const selectedEmail = emails.find((e) => e.id === selectedId) || null;

  return (
    <div className="space-y-4">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1 rounded-lg border border-line bg-surface p-0.5 shadow-soft">
            {["inbox", "drafts", "sent"].map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setFolder(f)}
                className={`h-7 rounded-md px-3 text-xs font-medium capitalize transition-colors ${
                  folder === f
                    ? "bg-accent-subtle text-accent"
                    : "text-ink-muted hover:text-ink"
                }`}
              >
                {f}
              </button>
            ))}
          </div>

          <Badge tone={providerStatus?.connected ? "success" : "neutral"}>
            {providerStatus?.connected
              ? `Gmail: ${providerStatus.account_email}`
              : "Gmail not connected"}
          </Badge>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-muted" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search mail..."
              className="h-8 w-40 rounded-lg border border-line bg-surface pl-8 pr-2.5 text-xs text-ink focus:border-accent focus:outline-none"
            />
          </div>
          <Button
            type="button"
            size="sm"
            onClick={() => {
              setShowImport((prev) => !prev);
              setComposeOpen(false);
            }}
          >
            Import Local Email
          </Button>
          <Button
            type="button"
            variant="primary"
            size="sm"
            onClick={() => {
              setComposeOpen((prev) => !prev);
              setShowImport(false);
            }}
          >
            <Plus className="h-3.5 w-3.5" />
            Prepare Email Draft
          </Button>
        </div>
      </div>

      {/* Compose Drawer */}
      {composeOpen && (
        <form
          onSubmit={handleSaveDraft}
          className="rounded-xl border border-line bg-surface p-4 shadow-panel"
        >
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
            <input
              type="email"
              required
              value={recipient}
              onChange={(e) => setRecipient(e.target.value)}
              placeholder="Recipient email"
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            />
            <input
              type="text"
              required
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              placeholder="Subject"
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            />
          </div>
          <textarea
            required
            rows={3}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="Write your message..."
            className="mt-2.5 w-full rounded-lg border border-line bg-canvas p-3 text-[13px] text-ink focus:border-accent focus:outline-none"
          />
          <div className="mt-2.5 flex justify-end gap-2">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setComposeOpen(false)}
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="sm">
              <FileText className="h-3.5 w-3.5" />
              Save Draft
            </Button>
          </div>
        </form>
      )}

      {/* Import Local Email Drawer */}
      {showImport && (
        <form
          onSubmit={handleImportEmail}
          className="rounded-xl border border-line bg-surface p-4 shadow-panel"
        >
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
            <input
              type="email"
              required
              value={importSender}
              onChange={(e) => setImportSender(e.target.value)}
              placeholder="Sender email"
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            />
            <input
              type="text"
              required
              value={importSubject}
              onChange={(e) => setImportSubject(e.target.value)}
              placeholder="Subject"
              className="h-9 rounded-lg border border-line bg-canvas px-3 text-[13px] text-ink focus:border-accent focus:outline-none"
            />
          </div>
          <textarea
            required
            rows={2}
            value={importBody}
            onChange={(e) => setImportBody(e.target.value)}
            placeholder="Message body..."
            className="mt-2.5 w-full rounded-lg border border-line bg-canvas p-3 text-[13px] text-ink focus:border-accent focus:outline-none"
          />
          <div className="mt-2.5 flex justify-end gap-2">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setShowImport(false)}
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="sm">
              Add to Inbox
            </Button>
          </div>
        </form>
      )}

      {/* Explicit Approval Prompt */}
      {pendingApproval && (
        <div className="rounded-xl border border-status-warning/40 bg-amber-500/5 p-4 text-xs">
          <div className="flex items-start gap-3">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-status-warning" />
            <div className="flex-1">
              <p className="font-semibold text-ink">
                Explicit Confirmation Required
              </p>
              <p className="mt-0.5 text-ink-muted">{pendingApproval.summary}</p>
              <div className="mt-3 flex gap-2">
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  onClick={() => handleConfirmApproval("approve")}
                >
                  Confirm & Send
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => handleConfirmApproval("cancel")}
                >
                  Cancel
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-status-danger/30 bg-status-danger/5 px-3.5 py-2 text-xs text-status-danger">
          {error}
        </div>
      )}
      {infoMsg && (
        <div className="rounded-lg border border-status-success/30 bg-emerald-500/5 px-3.5 py-2 text-xs text-status-success">
          {infoMsg}
        </div>
      )}

      {/* Split Mail List + Reader */}
      <div className="grid min-h-[380px] grid-cols-1 overflow-hidden rounded-xl border border-line bg-surface shadow-soft md:grid-cols-5">
        <div className="border-b border-line md:col-span-2 md:border-b-0 md:border-r">
          {loading ? (
            <p className="py-10 text-center text-xs text-ink-muted">
              Loading {folder}...
            </p>
          ) : emails.length === 0 ? (
            <EmptyState
              icon={Mail}
              title={`No messages in ${folder}`}
              description="Draft an email or import a local message to test triage."
            />
          ) : (
            <ul className="divide-y divide-line">
              {emails.map((em) => {
                const active = em.id === selectedId;
                return (
                  <li key={em.id}>
                    <button
                      type="button"
                      onClick={() => setSelectedId(em.id)}
                      className={`w-full px-4 py-3 text-left transition-colors ${
                        active ? "bg-accent-subtle/60" : "hover:bg-canvas/70"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-[13px] font-medium text-ink">
                          {em.subject}
                        </span>
                        {em.is_important && (
                          <Star className="h-3.5 w-3.5 shrink-0 text-status-warning" />
                        )}
                      </div>
                      <p className="mt-0.5 truncate text-xs text-ink-muted">
                        {em.folder === "inbox" ? em.sender : `To: ${em.recipient}`}
                      </p>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div className="p-5 md:col-span-3">
          {selectedEmail ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-3">
                <div>
                  <h3 className="text-sm font-semibold text-ink">
                    {selectedEmail.subject}
                  </h3>
                  <p className="mt-0.5 text-xs text-ink-muted">
                    From {selectedEmail.sender} → {selectedEmail.recipient}
                  </p>
                </div>

                <div className="flex items-center gap-1.5">
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => handleToggleImportant(selectedEmail.id)}
                  >
                    <Star
                      className={`h-3.5 w-3.5 ${
                        selectedEmail.is_important ? "text-status-warning" : ""
                      }`}
                    />
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    onClick={() => handleSummarize(selectedEmail.id)}
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Summarize
                  </Button>
                  {selectedEmail.folder === "drafts" && (
                    <Button
                      type="button"
                      size="sm"
                      variant="primary"
                      onClick={() => handleRequestSend(selectedEmail)}
                    >
                      <Send className="h-3.5 w-3.5" />
                      Send
                    </Button>
                  )}
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => handleDelete(selectedEmail.id)}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-ink-muted hover:text-status-danger" />
                  </Button>
                </div>
              </div>

              {selectedEmail.summary && (
                <div className="rounded-lg bg-accent-subtle/60 px-3.5 py-2.5 text-xs text-ink">
                  <span className="font-semibold text-accent">Summary: </span>
                  {selectedEmail.summary}
                </div>
              )}

              <p className="whitespace-pre-wrap text-[13px] leading-relaxed text-ink">
                {selectedEmail.body}
              </p>
            </div>
          ) : (
            <EmptyState
              icon={Mail}
              title="Select a message"
              description="Choose an email or draft on the left to read, summarize, or send."
            />
          )}
        </div>
      </div>
    </div>
  );
}
