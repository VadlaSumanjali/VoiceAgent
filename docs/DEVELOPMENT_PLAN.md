# Development Plan

| Phase | Scope | Status |
| :--- | :--- | :--- |
| **Phase 1** | Project Foundation (Monorepo, Electron shell, Tray, Hide-on-close, Global Shortcut, React Dashboard, FastAPI `/api/health`, Sidecar lifecycle) | **Completed** |
| **Phase 2** | Dashboard & Application Modules (Tasks, Calendar, Habits, Fitness, Nutrition, Email UI, Notifications, Settings + Repository interfaces & local storage) | **Completed** |
| **Phase 3** | Push-to-Talk Voice (Background audio worker, WAV capture, `SpeechToTextService`, `POST /api/assistant/voice`, Windows TTS, 8-state `VoiceController`) | **Completed** |
| **Phase 4** | Wake-Word Activation (Local `WakeWordService` with Porcupine & Windows local speech fallback, opt-in background lifecycle, mute/pause/resume) | **Completed** |
| **Phase 5** | Gemini AI Agent & Core MCP (`google-genai` orchestrator, official `mcp` v2 `MCPClientManager`, Task & Calendar MCP servers, Approval system) | **Completed** |
| **Phase 6** | Remaining MCP Servers (Habit, Fitness, Nutrition, Notification, Email MCP servers sharing application services) | **Completed** |
| **Phase 7** | Supabase Integration (15-table PostgreSQL/RLS schema migration, JWT auth verification, `SupabaseRestClient` repositories) | **Implemented** *(requires live Supabase project env vars to test against cloud)* |
| **Phase 8** | External Integrations (Google OAuth2, Gmail API, Google Calendar API, WhatsApp Business Cloud API, Windows desktop notifications) | **Implemented** *(desktop alerts verified; cloud APIs require configured OAuth/Meta credentials)* |
| **Phase 9** | Packaging & Production Readiness (PyInstaller sidecar script, `electron-builder` NSIS installer config, DPAPI `CredentialVault`, startup toggle, regression suite) | **Completed** *(packaging config & regression suite verified; NSIS `.exe` installer build ready to run via `dist:win`)* |
