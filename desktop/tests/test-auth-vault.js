const assert = require("assert");
const { DesktopAuthService } = require("../src/security/auth-service");
const { isTrustedIpcOrigin } = require("../src/ipc/ipc-handlers");

function createMemoryVault() {
  const store = new Map();
  return {
    isEncryptionAvailable: () => true,
    setSecret: (k, v) => store.set(k, v),
    getSecret: (k) => (store.has(k) ? store.get(k) : null),
    deleteSecret: (k) => store.delete(k),
    _rawStore: store,
  };
}

async function run() {
  // 1. Strict IPC origin check blocks prefix spoofing
  assert.strictEqual(isTrustedIpcOrigin("http://127.0.0.1:5173/#/tasks"), true);
  assert.strictEqual(isTrustedIpcOrigin("app://voxa/index.html"), true);
  assert.strictEqual(
    isTrustedIpcOrigin("http://127.0.0.1:5173.attacker.com/"),
    false,
    "Prefix-spoofed origin must be rejected"
  );
  assert.strictEqual(isTrustedIpcOrigin("https://evil.example.com"), false);

  // 2. DPAPI Auth session hides refresh_token from renderer & deduplicates concurrent refreshes
  const vault = createMemoryVault();
  let refreshCalls = 0;
  let expiredEvents = 0;

  const mockFetch = async (url, opts) => {
    if (url.endsWith("/api/auth/login")) {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          access_token: "access-token-1",
          refresh_token: "secret-refresh-token-1",
          expires_at: Math.floor(Date.now() / 1000) + 10, // inside 60s refresh window
          user: { id: "u-1", email: "user@example.com", display_name: "Alice" },
        }),
      };
    }
    if (url.endsWith("/api/auth/refresh")) {
      refreshCalls += 1;
      await new Promise((r) => setTimeout(r, 25));
      const body = JSON.parse(opts.body);
      assert.strictEqual(body.refresh_token, "secret-refresh-token-1");
      return {
        ok: true,
        status: 200,
        json: async () => ({
          access_token: "access-token-2",
          refresh_token: "secret-refresh-token-2",
          expires_at: Math.floor(Date.now() / 1000) + 900,
          user: { id: "u-1", email: "user@example.com", display_name: "Alice" },
        }),
      };
    }
    if (url.endsWith("/api/auth/logout")) {
      return { ok: true, status: 200, json: async () => ({ logged_out: true }) };
    }
    return { ok: false, status: 404, json: async () => ({}) };
  };

  const auth = new DesktopAuthService({
    vault,
    fetchImpl: mockFetch,
    onSessionExpired: () => {
      expiredEvents += 1;
    },
  });

  const pubAfterLogin = await auth.login({
    email: "user@example.com",
    password: "Password123!",
  });
  assert.strictEqual(pubAfterLogin.authenticated, true);
  assert.strictEqual(pubAfterLogin.access_token, "access-token-1");
  assert.strictEqual(
    "refresh_token" in pubAfterLogin,
    false,
    "refresh_token must NEVER be exposed outside Main Process"
  );
  assert.ok(vault.getSecret("voxa_auth_session").includes("secret-refresh-token-1"));

  // Concurrent refresh calls coalesce into a single network request
  const [r1, r2, r3] = await Promise.all([
    auth.refreshSession(),
    auth.refreshSession(),
    auth.refreshSession(),
  ]);
  assert.strictEqual(refreshCalls, 1);
  assert.strictEqual(r1.access_token, "access-token-2");
  assert.strictEqual(r2.access_token, "access-token-2");
  assert.strictEqual(r3.access_token, "access-token-2");
  assert.strictEqual("refresh_token" in r1, false);

  // Logout wipes vault cleanly
  const afterLogout = await auth.logout();
  assert.strictEqual(afterLogout.authenticated, false);
  assert.strictEqual(vault.getSecret("voxa_auth_session"), null);

  // Failed refresh with 401 wipes vault and notifies renderer cleanly
  const failingAuth = new DesktopAuthService({
    vault,
    fetchImpl: async (url) => {
      if (url.endsWith("/api/auth/refresh")) {
        return {
          ok: false,
          status: 401,
          json: async () => ({ detail: "Refresh token expired" }),
        };
      }
      return { ok: true, status: 200, json: async () => ({}) };
    },
    onSessionExpired: () => {
      expiredEvents += 1;
    },
  });
  vault.setSecret(
    "voxa_auth_session",
    JSON.stringify({
      access_token: "stale-access",
      refresh_token: "expired-refresh",
      expires_at: 1,
      user: { id: "u-1" },
    })
  );
  await assert.rejects(() => failingAuth.refreshSession(), /Refresh token expired/);
  assert.strictEqual(vault.getSecret("voxa_auth_session"), null);
  assert.strictEqual(expiredEvents, 1);

  // Switch account clears DPAPI vault & restores clean unauthenticated state
  await auth.login({ email: "user@example.com", password: "Password123!" });
  assert.ok(vault.getSecret("voxa_auth_session"));
  const switched = await auth.switchAccount();
  assert.strictEqual(switched.authenticated, false);
  assert.strictEqual(vault.getSecret("voxa_auth_session"), null);

  // VoiceApiClient attaches Bearer token and performs single-shot refresh on 401
  const { VoiceApiClient } = require("../src/voice/voiceApiClient");
  let tokenValue = "expired-voice-token";
  let refreshAttemptCount = 0;
  let callCount = 0;
  const origFetch = globalThis.fetch;
  globalThis.fetch = async (_url, opts) => {
    callCount += 1;
    if (opts.headers?.Authorization === "Bearer expired-voice-token") {
      return { ok: false, status: 401, json: async () => ({ detail: "Expired" }) };
    }
    if (opts.headers?.Authorization === "Bearer fresh-voice-token") {
      return { ok: true, status: 200, json: async () => ({ reachable: true, stt_configured: true }) };
    }
    return { ok: false, status: 401, json: async () => ({ detail: "Unauthorized" }) };
  };
  try {
    const voiceClient = new VoiceApiClient({
      baseUrl: "http://127.0.0.1:8000",
      getAccessToken: async () => tokenValue,
      onAuthRefresh: async () => {
        refreshAttemptCount += 1;
        tokenValue = "fresh-voice-token";
        return { access_token: tokenValue };
      },
    });
    const voiceStatus = await voiceClient.getVoiceBackendStatus();
    assert.strictEqual(voiceStatus.reachable, true);
    assert.strictEqual(refreshAttemptCount, 1);
    assert.strictEqual(callCount, 2);
  } finally {
    globalThis.fetch = origFetch;
  }

  console.log("PASS: DesktopAuthService & IPC security checks passed.");
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
