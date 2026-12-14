# Voxa — Stage 1 System Architecture

## 1. Overview

**Voxa** is a multi-tenant Windows desktop AI productivity assistant combining local desktop voice capture/execution with a FastAPI orchestration backend, Gemini AI, official MCP servers, and Supabase PostgreSQL cloud persistence protected by Row Level Security (RLS).

```text
Electron Desktop (React Renderer + Sandboxed BrowserWindow)
    |
    | Secure ContextBridge IPC (Origin & Sender Validated)
    |
Electron Main Process (DPAPI CredentialVault, VoiceEngine, Tray, Shortcuts)
    |
    | HTTPS / Localhost HTTP + Supabase User Access Token (Bearer JWT)
    |
FastAPI Backend (127.0.0.1:8000 or Cloud API)
    |
    | JWT Verification (JWKS RS256/ES256 or HS256) + AuthenticatedUser Context
    | Per-User Rate Limiting + Validation + Service Layer
    |
    +---- Supabase PostgreSQL (PostgREST + User JWT Authorization)
    |       |
    |       +---- PostgreSQL Row Level Security (auth.uid() = user_id)
    |       +---- User-Owned Tables & Linked Task/Calendar Constraints
    |
    +---- Google Gemini API (Server-side GEMINI_API_KEY only)
    |
    +---- MCP Services (Task, Calendar, Habit, Fitness, Nutrition, Email, Notification)
```

---

## 2. Authentication Lifecycle & Token Ownership

1. **Authority:** Supabase Auth owns registration, login, password verification, JWT issuance, token refresh, and session revocation. Voxa does **not** maintain a separate password store.
2. **Sign Up / Sign In:**
   - Desktop UI sends credentials via purpose-built Electron IPC (`auth:signup`, `auth:login`) to Electron Main -> FastAPI `/api/auth/signup` or `/api/auth/login` -> Supabase Auth (`/auth/v1/signup`, `/auth/v1/token?grant_type=password`).
   - FastAPI returns `access_token`, `refresh_token`, `expires_at`, and sanitized `user` metadata (`id`, `email`, `display_name`).
3. **Token Ownership (DPAPI Vault):**
   - Electron Main stores `{ access_token, refresh_token, expires_at, user }` encrypted at rest using Electron `safeStorage` (Windows DPAPI) via `CredentialVault` (`userData/secure-vault.json`).
   - **Refresh tokens never leave Electron Main.** They are never stored in `localStorage`, `sessionStorage`, or React state, and are stripped before any session payload is returned to the renderer.
4. **Access-Token Refresh & Expiry Handling:**
   - Renderer obtains short-lived `access_token` via `desktop:auth-get-session` (in-memory only in `apiClient`).
   - Before expiry (proactive 60s skew window) or upon a backend `401 Unauthorized`, Electron Main executes `/api/auth/refresh` using the DPAPI-stored `refresh_token` via a single-flight mutex (preventing concurrent refresh storms).
   - If refresh fails (expired/revoked session), Main clears the vault session, emits `auth:session-expired` / `auth:session-changed`, and React transitions cleanly to the sign-in screen without retry loops.
5. **Logout & Account Switching:**
   - `auth:logout` revokes the token server-side (`/api/auth/logout`), wipes DPAPI vault session entries, resets active conversation IDs in Main and Renderer, and triggers a clean state reload.

---

## 3. Backend Authorization & RLS Isolation

1. **JWT Verification (`backend/app/core/auth.py`):**
   - Validates signature via **Supabase JWKS** (`RS256` / `ES256`, cached with automatic key-rotation refresh) and/or configured `SUPABASE_JWT_SECRET` (`HS256`).
   - Enforces `exp`, `nbf`, `sub` (non-empty UUID/user ID), `aud` (`authenticated` by default), and `iss` (when configured or derivable from `SUPABASE_URL/auth/v1`).
   - Arbitrary algorithms such as `none` are rejected.
2. **Authenticated Context (`AuthenticatedUser`):**
   - FastAPI dependencies (`get_current_user`, `get_current_user_id`, `optional_current_user`) extract identity strictly from the verified JWT. Any client-supplied `user_id` parameter or payload field is ignored/rejected.
3. **Private Route Coverage:**
   - All user-owned routes (`/api/tasks`, `/api/calendar`, `/api/habits`, `/api/fitness`, `/api/nutrition`, `/api/email`, `/api/notifications`, `/api/settings`, `/api/approvals`, `/api/assistant`, `/api/dashboard`, `/api/voice/*`, `/api/mcp/*`, `/api/integrations` management routes) require authentication when `SUPABASE_AUTH_REQUIRED=true`.
   - Deliberately public routes are restricted to `/api/health`, `/api/auth/{signup,login,refresh}`, and OAuth callback exchange (which verifies HMAC-signed state tokens).
4. **PostgreSQL Row Level Security:**
   - RLS is enabled (`ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY` where applicable) on `profiles`, `user_settings`, `tasks`, `calendar_events`, `conversations`, `messages`, `voice_preferences`, `integrations`, `idempotency_records`, `audit_logs`, and all legacy domain tables.
   - Ordinary user policies enforce `USING (auth.uid() = user_id)` and `WITH CHECK (auth.uid() = user_id)` (or `auth.uid() = id` on `profiles`) across `SELECT`, `INSERT`, `UPDATE`, and `DELETE`.
   - `anon` and `PUBLIC` privileges are revoked from private tables; `authenticated` receives least-privilege table grants.

---

## 4. Repository Design & Cloud Storage

- All business logic operates strictly through abstract `Protocol` interfaces (`backend/app/repositories/interfaces.py`).
- **Supabase Cloud Mode (`STORAGE_BACKEND=supabase`):**
  - `SupabaseRestClient` accepts the verified user's JWT per request and forwards `Authorization: Bearer <user_access_token>` alongside `apikey: <SUPABASE_ANON_KEY>` so PostgreSQL evaluates `auth.uid()` under RLS on every query.
  - Application queries **also** apply explicit `user_id=eq.<verified_user_id>` filtering (defense in depth).
  - `SUPABASE_SERVICE_ROLE_KEY` is never used for ordinary user-scoped CRUD and is never shipped to Electron or React.
- **Local Development / Offline Mode (`STORAGE_BACKEND=local`):**
  - Preserved via `LocalJsonStore` (atomic file writes + timestamped backups) for isolated local development, offline unit tests, and Playwright/Electron smoke runs without external cloud dependencies.
  - **Offline behavior:** In cloud-authenticated mode (`STORAGE_BACKEND=supabase`), Voxa does not silently claim remote writes succeeded when offline; network/PostgREST failures surface explicitly as structured errors (`503`/actionable UI notice).

---

## 5. Voice Privacy & Desktop Security

1. **Local-First Voice Capture:** Wake-word listening (when explicitly opted in) remains local; raw continuous audio is never uploaded to Gemini or stored in PostgreSQL (`voice_preferences` stores settings metadata only).
2. **Authenticated Voice Pipeline:** `VoiceApiClient` in Electron Main attaches the DPAPI-managed `access_token` when calling `/api/voice/transcribe` and `/api/assistant/chat`, with single-flight 401 refresh support.
3. **Electron Hardening:**
   - `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`.
   - Renderer loads exclusively from `http://127.0.0.1:5173` (dev) or custom protocol `app://voxa` (packaged production).
   - Every IPC handler verifies `event.senderFrame.url` / `event.sender.getURL()` against trusted origins.
   - `GEMINI_API_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, and `refresh_token` are strictly absent from preload APIs, React source, and Vite bundles.

---

## 6. MCP Authorization

- `MCPClientManager.discover_tools()` strips `user_id` from schemas exposed to Gemini so the model cannot select or spoof another user's identity.
- Every MCP tool execution (`execute_tool(..., user_id=verified_user_id, access_token=verified_token)`) injects the FastAPI-verified user context into service calls and repository queries.
- Sensitive external actions (`send_email`, etc.) still pass through `ApprovalService` confirmation gates persisted per `user_id`.

---

## 7. Rate Limiting, Migrations, Error Handling & Environments

- **Per-User Rate Limiting:** FastAPI rate-limit middleware keys authenticated traffic by `user:{user_id}` and unauthenticated traffic (`/api/auth/login`, `/api/auth/signup`) by client IP, returning `429 Too Many Requests` with a `Retry-After` header.
- **Database Migrations:** Versioned SQL files in `backend/supabase/migrations/`:
  - `001_initial_schema.sql`: Initial single/multi-table schema.
  - `002_stage1_multitenant_foundation.sql`: Additive `ALTER TABLE` + `profiles`, `voice_preferences`, `integrations`, `idempotency_records`, `audit_logs`, linked task/event same-user integrity constraints, triggers, and indexes.
  - `003_stage1_rls_and_grants.sql`: Comprehensive RLS policies and least-privilege grants across all user-owned tables.
- **Local-to-Cloud Migration:** `backend/scripts/migrate_local_to_cloud.py` + `migration_service.py` creates a pre-migration backup, preserves task <-> calendar links and conversation/message order, detects duplicates idempotently, never deletes local files, and writes a resumable progress ledger.

### Environment Matrix

| Mode | `APP_ENV` | `STORAGE_BACKEND` | `SUPABASE_AUTH_REQUIRED` | Intended Use |
| :--- | :--- | :--- | :--- | :--- |
| **Development (Local)** | `development` | `local` | `false` | Fast local UI/voice iteration, unit & Electron smoke tests |
| **Testing (Cloud Integration / RLS)** | `test` | `supabase` / `local` | `true` (per test) | Two-user isolation tests, JWT rejection tests, Postgres RLS verification |
| **Production (Cloud Multi-User)** | `production` | `supabase` | `true` | Multi-user Windows desktop release; startup fails closed if Supabase URL, Anon Key, or JWT config are missing |
