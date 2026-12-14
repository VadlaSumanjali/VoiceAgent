const { CredentialVault } = require("./credential-vault");

const SESSION_VAULT_KEY = "voxa_auth_session";
const EXPIRY_SKEW_SECONDS = 60;

class DesktopAuthService {
  constructor({
    backendUrl = "http://127.0.0.1:8000",
    vault = null,
    fetchImpl = null,
    onSessionChange = null,
    onSessionExpired = null,
  } = {}) {
    this.backendUrl = backendUrl;
    this.vault = vault || new CredentialVault();
    this.fetchImpl = fetchImpl || globalThis.fetch.bind(globalThis);
    this.onSessionChange = onSessionChange;
    this.onSessionExpired = onSessionExpired;
    this._session = null;
    this._refreshPromise = null;
  }

  _loadStoredSession() {
    if (this._session) {
      return this._session;
    }
    try {
      const raw = this.vault.getSecret(SESSION_VAULT_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed === "object" && parsed.access_token) {
        this._session = parsed;
        return this._session;
      }
    } catch (err) {
      console.warn("[auth] Failed to read stored session from vault:", err?.message || err);
    }
    return null;
  }

  _persistSession(session) {
    this._session = {
      access_token: session.access_token,
      refresh_token: session.refresh_token || null,
      expires_at: session.expires_at || null,
      user: session.user || null,
    };
    this.vault.setSecret(SESSION_VAULT_KEY, JSON.stringify(this._session));
    if (typeof this.onSessionChange === "function") {
      this.onSessionChange(this.getPublicSession());
    }
  }

  _clearSession({ expired = false } = {}) {
    this._session = null;
    try {
      this.vault.deleteSecret(SESSION_VAULT_KEY);
    } catch (err) {
      console.warn("[auth] Failed clearing vault session:", err?.message || err);
    }
    const pub = this.getPublicSession();
    if (typeof this.onSessionChange === "function") {
      this.onSessionChange(pub);
    }
    if (expired && typeof this.onSessionExpired === "function") {
      this.onSessionExpired({ reason: "Session expired. Please sign in again." });
    }
  }

  // Never expose refresh_token outside Electron Main Process.
  getPublicSession() {
    const sess = this._loadStoredSession();
    if (!sess || !sess.access_token) {
      return {
        authenticated: false,
        access_token: null,
        expires_at: null,
        user: null,
      };
    }
    return {
      authenticated: true,
      access_token: sess.access_token,
      expires_at: sess.expires_at || null,
      user: sess.user || null,
    };
  }

  _isExpiringSoon(sess) {
    if (!sess?.expires_at) return false;
    const nowSeconds = Math.floor(Date.now() / 1000);
    return Number(sess.expires_at) <= nowSeconds + EXPIRY_SKEW_SECONDS;
  }

  async _callBackend(path, { method = "POST", body = null, accessToken = null } = {}) {
    const headers = { Connection: "close" };
    if (body !== null) {
      headers["Content-Type"] = "application/json";
    }
    if (accessToken) {
      headers.Authorization = `Bearer ${accessToken}`;
    }

    let res;
    try {
      res = await this.fetchImpl(`${this.backendUrl}${path}`, {
        method,
        headers,
        body: body !== null ? JSON.stringify(body) : undefined,
      });
    } catch (err) {
      const e = new Error(
        `Unable to reach Voxa authentication service at ${this.backendUrl}.`
      );
      e.code = "AUTH_NETWORK_ERROR";
      e.cause = err;
      throw e;
    }

    const payload = await res.json().catch(() => null);
    if (!res.ok) {
      const msg =
        payload?.error?.message ||
        payload?.detail ||
        `Authentication request failed (${res.status})`;
      const e = new Error(msg);
      e.status = res.status;
      e.code = payload?.error?.code || `HTTP_${res.status}`;
      throw e;
    }
    return payload;
  }

  async getAuthStatus() {
    try {
      const status = await this._callBackend("/api/auth/status", { method: "GET" });
      return { reachable: true, ...status };
    } catch {
      return {
        reachable: false,
        auth_required: false,
        storage_backend: "local",
        supabase_configured: false,
      };
    }
  }

  async restoreSession() {
    const sess = this._loadStoredSession();
    if (!sess) {
      return this.getPublicSession();
    }
    if (this._isExpiringSoon(sess)) {
      if (sess.refresh_token) {
        try {
          return await this.refreshSession();
        } catch {
          return this.getPublicSession();
        }
      }
      this._clearSession({ expired: true });
    }
    return this.getPublicSession();
  }

  async getValidAccessToken() {
    const sess = this._loadStoredSession();
    if (!sess?.access_token) return null;
    if (this._isExpiringSoon(sess) && sess.refresh_token) {
      try {
        const refreshed = await this.refreshSession();
        return refreshed.access_token;
      } catch {
        return null;
      }
    }
    return sess.access_token;
  }

  async signup({ email, password, displayName = "" }) {
    const data = await this._callBackend("/api/auth/signup", {
      method: "POST",
      body: {
        email: String(email || "").trim(),
        password: String(password || ""),
        display_name: String(displayName || "").trim(),
      },
    });
    if (data?.access_token) {
      this._persistSession(data);
    }
    return {
      ...this.getPublicSession(),
      email_confirmation_required: Boolean(data?.email_confirmation_required),
    };
  }

  async login({ email, password }) {
    const data = await this._callBackend("/api/auth/login", {
      method: "POST",
      body: {
        email: String(email || "").trim(),
        password: String(password || ""),
      },
    });
    if (!data?.access_token) {
      throw new Error("Login succeeded without an access token.");
    }
    this._persistSession(data);
    return this.getPublicSession();
  }

  async refreshSession() {
    if (this._refreshPromise) {
      return this._refreshPromise;
    }

    const sess = this._loadStoredSession();
    if (!sess?.refresh_token) {
      this._clearSession({ expired: Boolean(sess) });
      throw new Error("No refresh token available. Please sign in again.");
    }

    this._refreshPromise = (async () => {
      try {
        const data = await this._callBackend("/api/auth/refresh", {
          method: "POST",
          body: { refresh_token: sess.refresh_token },
        });
        if (!data?.access_token) {
          throw new Error("Refresh did not return a valid access token.");
        }
        this._persistSession({
          ...data,
          refresh_token: data.refresh_token || sess.refresh_token,
          user: data.user || sess.user,
        });
        return this.getPublicSession();
      } catch (err) {
        if (err?.status === 401 || err?.status === 400 || err?.status === 403) {
          this._clearSession({ expired: true });
        }
        throw err;
      } finally {
        this._refreshPromise = null;
      }
    })();

    return this._refreshPromise;
  }

  async logout() {
    const sess = this._loadStoredSession();
    if (sess?.access_token) {
      try {
        await this._callBackend("/api/auth/logout", {
          method: "POST",
          accessToken: sess.access_token,
        });
      } catch (err) {
        console.warn("[auth] Backend logout notification skipped:", err?.message || err);
      }
    }
    this._clearSession({ expired: false });
    return this.getPublicSession();
  }

  async switchAccount() {
    return this.logout();
  }
}

module.exports = { DesktopAuthService, SESSION_VAULT_KEY };
