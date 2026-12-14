# API Documentation

Base URL (local development): `http://127.0.0.1:8000`
OpenAPI Docs: `http://127.0.0.1:8000/docs`

## Implemented Endpoints

- **Health & Diagnostics:** `GET /api/health`, `GET /api/mcp/tools`, `GET /api/dashboard/summary`
- **Assistant & Voice:** `GET/POST /api/assistant/conversations`, `GET/DELETE /api/assistant/conversations/{id}`, `POST /api/assistant/chat`, `GET /api/voice/status`, `POST /api/voice/command` (alias `POST /api/assistant/voice`)
- **Tasks:** `GET/POST /api/tasks`, `GET/PUT/DELETE /api/tasks/{task_id}`, `POST /api/tasks/{task_id}/complete`
- **Calendar:** `GET/POST /api/calendar/events`, `PUT/DELETE /api/calendar/events/{event_id}`, `GET /api/calendar/conflicts`
- **Habits:** `GET/POST /api/habits`, `PUT/DELETE /api/habits/{habit_id}`, `POST/DELETE /api/habits/{habit_id}/complete`
- **Fitness:** `GET /api/fitness`, `POST /api/fitness/workouts`, `PUT/DELETE /api/fitness/workouts/{id}`, `POST /api/fitness/workouts/{id}/exercises`, `PUT /api/fitness/goals`
- **Nutrition:** `GET /api/nutrition`, `GET/POST /api/nutrition/meals`, `DELETE /api/nutrition/meals/{id}`, `POST /api/nutrition/water`, `PUT /api/nutrition/goals`
- **Email & Approvals:** `GET /api/email`, `POST /api/email/import`, `POST /api/email/drafts`, `POST /api/email/{id}/important`, `POST /api/email/{id}/summarize`, `POST /api/email/send`, `GET /api/approvals`, `POST /api/approvals/{id}/decide`
- **Notifications:** `GET/POST /api/notifications`, `POST /api/notifications/{id}/read`, `POST /api/notifications/read-all`, `POST /api/notifications/{id}/retry`, `GET/PUT /api/notifications/preferences`
- **Settings & Integrations:** `GET/PUT /api/settings`, `GET /api/integrations`, `GET /api/integrations/google/auth-url`, `GET /api/integrations/google/callback`, `POST /api/integrations/google/disconnect`
