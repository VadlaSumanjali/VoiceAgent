const DEFAULT_API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

// In-memory only access token (refresh tokens remain in Electron Main DPAPI Vault).
let _accessToken = null;
let _refreshTokenHandler = null;
let _authFailureHandler = null;
let _inflightRefresh = null;

export function setApiAuthContext({
  accessToken = null,
  onUnauthorizedRefresh = null,
  onAuthFailure = null,
} = {}) {
  _accessToken = accessToken || null;
  _refreshTokenHandler =
    typeof onUnauthorizedRefresh === "function" ? onUnauthorizedRefresh : null;
  _authFailureHandler =
    typeof onAuthFailure === "function" ? onAuthFailure : null;
}

async function _attemptSingleFlightRefresh() {
  if (!_refreshTokenHandler) return null;
  if (_inflightRefresh) return _inflightRefresh;

  _inflightRefresh = (async () => {
    try {
      const nextToken = await _refreshTokenHandler();
      if (nextToken) {
        _accessToken = nextToken;
        return nextToken;
      }
      _accessToken = null;
      _authFailureHandler?.();
      return null;
    } catch {
      _accessToken = null;
      _authFailureHandler?.();
      return null;
    } finally {
      _inflightRefresh = null;
    }
  })();

  return _inflightRefresh;
}

export class ApiError extends Error {
  constructor(message, status = 0, code = "NETWORK_ERROR", details = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function getApiBaseUrl() {
  return DEFAULT_API_BASE_URL;
}

export async function apiRequest(path, options = {}) {
  const { timeoutMs = 8000, _retried401 = false, ...fetchOptions } = options;
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const isFormData =
      typeof FormData !== "undefined" && fetchOptions.body instanceof FormData;
    const isPublicAuthPath =
      path === "/api/auth/login" ||
      path === "/api/auth/signup" ||
      path === "/api/auth/refresh" ||
      path === "/api/auth/status" ||
      path === "/api/health";

    const headers = isFormData
      ? { ...(fetchOptions.headers || {}) }
      : {
          "Content-Type": "application/json",
          ...(fetchOptions.headers || {}),
        };

    if (!isPublicAuthPath && _accessToken && !headers.Authorization) {
      headers.Authorization = `Bearer ${_accessToken}`;
    }

    const response = await fetch(`${DEFAULT_API_BASE_URL}${path}`, {
      ...fetchOptions,
      headers,
      signal: controller.signal,
    });

    if (response.status === 401 && !isPublicAuthPath && !_retried401 && _refreshTokenHandler) {
      clearTimeout(timeoutId);
      const nextToken = await _attemptSingleFlightRefresh();
      if (nextToken) {
        return apiRequest(path, {
          ...options,
          _retried401: true,
          headers: {
            ...(fetchOptions.headers || {}),
            Authorization: `Bearer ${nextToken}`,
          },
        });
      }
    }

    if (response.status === 204) {
      return null;
    }

    const contentType = response.headers.get("content-type") || "";
    const data = contentType.includes("application/json")
      ? await response.json()
      : null;

    if (!response.ok) {
      const firstDetail = Array.isArray(data?.error?.details) && data.error.details[0]?.msg
        ? ` (${data.error.details[0].msg})`
        : "";
      const errorMessage =
        (data?.error?.message || `Request failed with status ${response.status}`) +
        firstDetail;
      const errorCode = data?.error?.code || `HTTP_${response.status}`;
      throw new ApiError(
        errorMessage,
        response.status,
        errorCode,
        data?.error?.details || null
      );
    }

    return data;
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    if (err.name === "AbortError") {
      throw new ApiError(
        "Backend request timed out.",
        0,
        "REQUEST_TIMEOUT",
        null
      );
    }
    throw new ApiError(
      err.message || "Unable to reach the FastAPI backend.",
      0,
      "BACKEND_UNREACHABLE",
      null
    );
  } finally {
    clearTimeout(timeoutId);
  }
}

export const api = {
  health: () => apiRequest("/api/health", { timeoutMs: 4000 }),
  authStatus: () => apiRequest("/api/auth/status", { timeoutMs: 4000 }),
  authMe: () => apiRequest("/api/auth/me", { timeoutMs: 4000 }),
  dashboardSummary: () => apiRequest("/api/dashboard/summary"),

  // Tasks
  listTasks: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    ).toString();
    return apiRequest(`/api/tasks${qs ? `?${qs}` : ""}`);
  },
  createTask: (data) =>
    apiRequest("/api/tasks", { method: "POST", body: JSON.stringify(data) }),
  updateTask: (id, data) =>
    apiRequest(`/api/tasks/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  completeTask: (id) =>
    apiRequest(`/api/tasks/${id}/complete`, { method: "POST" }),
  deleteTask: (id) => apiRequest(`/api/tasks/${id}`, { method: "DELETE" }),

  // Calendar
  listEvents: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v)
    ).toString();
    return apiRequest(`/api/calendar/events${qs ? `?${qs}` : ""}`);
  },
  createEvent: (data) =>
    apiRequest("/api/calendar/events", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  updateEvent: (id, data) =>
    apiRequest(`/api/calendar/events/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  deleteEvent: (id) =>
    apiRequest(`/api/calendar/events/${id}`, { method: "DELETE" }),

  // Habits
  listHabits: () => apiRequest("/api/habits"),
  createHabit: (data) =>
    apiRequest("/api/habits", { method: "POST", body: JSON.stringify(data) }),
  completeHabit: (id, completedDate) =>
    apiRequest(`/api/habits/${id}/complete`, {
      method: "POST",
      body: JSON.stringify(completedDate ? { completed_date: completedDate } : {}),
    }),
  uncompleteHabit: (id, completedDate) =>
    apiRequest(
      `/api/habits/${id}/complete${completedDate ? `?completed_date=${completedDate}` : ""}`,
      { method: "DELETE" }
    ),
  deleteHabit: (id) => apiRequest(`/api/habits/${id}`, { method: "DELETE" }),

  // Fitness
  getFitness: () => apiRequest("/api/fitness"),
  createWorkout: (data) =>
    apiRequest("/api/fitness/workouts", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  updateWorkout: (id, data) =>
    apiRequest(`/api/fitness/workouts/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  logExercise: (workoutId, data) =>
    apiRequest(`/api/fitness/workouts/${workoutId}/exercises`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  deleteWorkout: (id) =>
    apiRequest(`/api/fitness/workouts/${id}`, { method: "DELETE" }),
  updateFitnessGoals: (data) =>
    apiRequest("/api/fitness/goals", {
      method: "PUT",
      body: JSON.stringify(data),
    }),

  // Nutrition
  getNutrition: (dateStr) =>
    apiRequest(`/api/nutrition${dateStr ? `?date=${dateStr}` : ""}`),
  logMeal: (data) =>
    apiRequest("/api/nutrition/meals", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  deleteMeal: (id) =>
    apiRequest(`/api/nutrition/meals/${id}`, { method: "DELETE" }),
  logWater: (data) =>
    apiRequest("/api/nutrition/water", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  updateNutritionGoals: (data) =>
    apiRequest("/api/nutrition/goals", {
      method: "PUT",
      body: JSON.stringify(data),
    }),

  // Email
  listEmails: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "" && v !== false)
    ).toString();
    return apiRequest(`/api/email${qs ? `?${qs}` : ""}`);
  },
  importLocalEmail: (data) =>
    apiRequest("/api/email/import", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  createDraft: (data) =>
    apiRequest("/api/email/drafts", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  toggleEmailImportant: (id) =>
    apiRequest(`/api/email/${id}/important`, { method: "POST" }),
  summarizeEmail: (id) =>
    apiRequest(`/api/email/${id}/summarize`, { method: "POST" }),
  sendEmail: (data) =>
    apiRequest("/api/email/send", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  // Approvals
  listApprovals: () => apiRequest("/api/approvals"),
  decideApproval: (id, decision) =>
    apiRequest(`/api/approvals/${id}/decide`, {
      method: "POST",
      body: JSON.stringify({ decision }),
    }),

  // Notifications
  listNotifications: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "" && v !== false)
    ).toString();
    return apiRequest(`/api/notifications${qs ? `?${qs}` : ""}`);
  },
  createNotification: (data) =>
    apiRequest("/api/notifications", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  markNotificationRead: (id) =>
    apiRequest(`/api/notifications/${id}/read`, { method: "POST" }),
  markAllNotificationsRead: () =>
    apiRequest("/api/notifications/read-all", { method: "POST" }),
  retryNotification: (id) =>
    apiRequest(`/api/notifications/${id}/retry`, { method: "POST" }),
  getNotificationPrefs: () => apiRequest("/api/notifications/preferences"),
  updateNotificationPrefs: (data) =>
    apiRequest("/api/notifications/preferences", {
      method: "PUT",
      body: JSON.stringify(data),
    }),

  // Settings & Integrations
  getSettings: () => apiRequest("/api/settings"),
  updateSettings: (data) =>
    apiRequest("/api/settings", { method: "PUT", body: JSON.stringify(data) }),
  listIntegrations: () => apiRequest("/api/integrations"),
  getGoogleAuthUrl: () => apiRequest("/api/integrations/google/auth-url"),
  disconnectGoogle: () =>
    apiRequest("/api/integrations/google/disconnect", { method: "POST" }),
  listMcpTools: () => apiRequest("/api/mcp/tools"),

  // Voice
  getVoiceBackendStatus: () => apiRequest("/api/voice/status"),
  transcribeVoiceAudio: (blob, filename = "command.webm") => {
    const form = new FormData();
    form.append("audio", blob, filename);
    return apiRequest("/api/voice/transcribe", {
      method: "POST",
      body: form,
      timeoutMs: 25000,
    });
  },

  // Assistant
  listConversations: () => apiRequest("/api/assistant/conversations"),
  createConversation: (title) =>
    apiRequest("/api/assistant/conversations", {
      method: "POST",
      body: JSON.stringify({ title: title || "New Conversation" }),
    }),
  getConversation: (id) => apiRequest(`/api/assistant/conversations/${id}`),
  deleteConversation: (id) =>
    apiRequest(`/api/assistant/conversations/${id}`, { method: "DELETE" }),
  sendChat: (data) =>
    apiRequest("/api/assistant/chat", {
      method: "POST",
      body: JSON.stringify(data),
      timeoutMs: 30000,
    }),
};

export async function fetchBackendHealth() {
  return api.health();
}
