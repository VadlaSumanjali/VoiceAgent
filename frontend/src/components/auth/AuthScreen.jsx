import { useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  EyeOff,
  Lock,
  Mail,
  Minus,
  RefreshCw,
  Sparkles,
  User,
  X,
} from "lucide-react";
import { useApp } from "../../context/AppContext";
import {
  hideWindowToTray,
  minimizeDesktopWindow,
} from "../../services/desktopBridge";

export function AuthScreen() {
  const {
    appInfo,
    authSession,
    authStatus,
    authLogin,
    authSignup,
    refreshAuthState,
    refreshHealth,
  } = useApp();

  const [mode, setMode] = useState("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [retryingBackend, setRetryingBackend] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  function switchMode(nextMode) {
    setMode(nextMode);
    setError(null);
    setNotice(null);
  }

  function validateForm() {
    const trimmedEmail = email.trim();
    if (mode === "signup" && fullName.trim().length < 2) {
      return "Please enter your full name (at least 2 characters).";
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      return "Please enter a valid email address.";
    }
    if (mode === "signup" && password.length < 6) {
      return "Password must be at least 6 characters long.";
    }
    if (mode === "login" && password.length < 1) {
      return "Please enter your password.";
    }
    return null;
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    setNotice(null);

    const validationError = validateForm();
    if (validationError) {
      setError(validationError);
      return;
    }

    setSubmitting(true);
    try {
      if (mode === "signup") {
        const res = await authSignup({
          email: email.trim(),
          password,
          displayName: fullName.trim(),
        });
        if (res?.email_confirmation_required && !res?.authenticated) {
          setNotice(
            `Verification email sent to ${email.trim()}. Confirm your email link, then sign in.`
          );
          setPassword("");
          setMode("login");
          return;
        }
        await refreshHealth();
      } else {
        await authLogin({ email: email.trim(), password });
        await refreshHealth();
      }
    } catch (err) {
      setError(err?.message || "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRetryConnection() {
    setRetryingBackend(true);
    try {
      await refreshAuthState();
      await refreshHealth();
    } finally {
      setRetryingBackend(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-canvas text-ink">
      {/* Frameless Electron drag strip & window actions */}
      {appInfo.isElectron && (
        <div className="app-drag-region flex h-10 shrink-0 items-center justify-between px-4">
          <span className="text-xs font-medium text-ink-muted">Voxa</span>
          <div className="app-no-drag flex items-center gap-1">
            <button
              type="button"
              onClick={() => minimizeDesktopWindow()}
              aria-label="Minimize window"
              className="flex h-7 w-7 items-center justify-center rounded-md text-ink-muted hover:bg-subtle hover:text-ink"
            >
              <Minus className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => hideWindowToTray()}
              aria-label="Close window"
              className="flex h-7 w-7 items-center justify-center rounded-md text-ink-muted hover:bg-rose-500/10 hover:text-status-danger"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}

      <div className="flex flex-1 items-center justify-center px-4 py-8">
        <div className="w-full max-w-[380px] rounded-2xl border border-line bg-surface p-6 shadow-soft">
          {/* Header & Identity */}
          <div className="mb-5 flex items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent-subtle text-accent">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-[16px] font-semibold tracking-tight text-ink">
                {mode === "login" ? "Sign in to Voxa" : "Create your Voxa account"}
              </h1>
              <p className="text-xs text-ink-muted">
                Personal AI desktop & cloud productivity workspace
              </p>
            </div>
          </div>

          {/* Segmented Mode Switch */}
          <div className="mb-4 grid grid-cols-2 gap-1 rounded-lg border border-line bg-canvas p-1">
            <button
              type="button"
              onClick={() => switchMode("login")}
              className={`h-8 rounded-md text-xs font-medium transition-colors ${
                mode === "login"
                  ? "bg-surface text-ink shadow-soft"
                  : "text-ink-muted hover:text-ink"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => switchMode("signup")}
              className={`h-8 rounded-md text-xs font-medium transition-colors ${
                mode === "signup"
                  ? "bg-surface text-ink shadow-soft"
                  : "text-ink-muted hover:text-ink"
              }`}
            >
              Create Account
            </button>
          </div>

          {authSession.expiredMessage && !error && (
            <div className="mb-4 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-800/60 dark:bg-amber-950/40 dark:text-amber-200">
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{authSession.expiredMessage}</span>
            </div>
          )}

          {!authStatus.reachable && (
            <div className="mb-4 flex items-center justify-between gap-2 rounded-lg border border-line bg-subtle px-3 py-2 text-xs text-ink-muted">
              <span>Backend unreachable. Ensure FastAPI is running.</span>
              <button
                type="button"
                onClick={handleRetryConnection}
                disabled={retryingBackend}
                className="inline-flex shrink-0 items-center gap-1 font-medium text-accent hover:underline"
              >
                <RefreshCw
                  className={`h-3 w-3 ${retryingBackend ? "animate-spin" : ""}`}
                />
                Retry
              </button>
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="mb-4 flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-status-danger dark:border-rose-900/50 dark:bg-rose-950/30"
            >
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {notice && (
            <div
              role="status"
              className="mb-4 flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-status-success dark:border-emerald-900/50 dark:bg-emerald-950/30"
            >
              <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{notice}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} noValidate className="space-y-3.5">
            {mode === "signup" && (
              <div>
                <label
                  htmlFor="auth-full-name"
                  className="mb-1 block text-xs font-medium text-ink-muted"
                >
                  Full Name
                </label>
                <div className="relative">
                  <User className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-ink-muted" />
                  <input
                    id="auth-full-name"
                    type="text"
                    autoComplete="name"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Alex Morgan"
                    className="h-9 w-full rounded-lg border border-line bg-canvas pl-8 pr-3 text-sm text-ink outline-none focus:border-accent"
                  />
                </div>
              </div>
            )}

            <div>
              <label
                htmlFor="auth-email"
                className="mb-1 block text-xs font-medium text-ink-muted"
              >
                Email
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-ink-muted" />
                <input
                  id="auth-email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="h-9 w-full rounded-lg border border-line bg-canvas pl-8 pr-3 text-sm text-ink outline-none focus:border-accent"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="auth-password"
                className="mb-1 block text-xs font-medium text-ink-muted"
              >
                Password
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-ink-muted" />
                <input
                  id="auth-password"
                  type={showPassword ? "text" : "password"}
                  autoComplete={mode === "signup" ? "new-password" : "current-password"}
                  required
                  minLength={mode === "signup" ? 6 : 1}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={mode === "signup" ? "At least 6 characters" : "Enter your password"}
                  className="h-9 w-full rounded-lg border border-line bg-canvas pl-8 pr-9 text-sm text-ink outline-none focus:border-accent"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-2.5 top-2 flex h-5 w-5 items-center justify-center rounded text-ink-muted hover:text-ink"
                >
                  {showPassword ? (
                    <EyeOff className="h-3.5 w-3.5" />
                  ) : (
                    <Eye className="h-3.5 w-3.5" />
                  )}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting || !authStatus.reachable}
              className="mt-1 h-9 w-full rounded-lg bg-accent px-4 text-sm font-medium text-white transition-opacity hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {submitting
                ? mode === "signup"
                  ? "Creating account..."
                  : "Signing in..."
                : mode === "signup"
                  ? "Create Account"
                  : "Sign In"}
            </button>
          </form>

          <p className="mt-4 text-center text-[11px] leading-relaxed text-ink-muted">
            Session tokens are encrypted at rest via Windows DPAPI and never stored in browser storage.
          </p>
        </div>
      </div>
    </div>
  );
}
