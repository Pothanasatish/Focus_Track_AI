/**
 * Centralized FastAPI client with JWT token management and error handling.
 */

const API_BASE =
  import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? "http://127.0.0.1:8000" : "");
const TOKEN_KEY = "focustrack_jwt_token";

export function getStoredToken() {
  return localStorage.getItem(TOKEN_KEY) || "";
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function request(path, { method = "GET", body, auth = true } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (auth) {
    const token = getStoredToken();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  }

  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (_err) {
    throw new Error(`Cannot reach FocusTrack backend server (${API_BASE || "same-origin"}).`);
  }

  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }

  if (!res.ok) {
    const msg =
      (data && (data.detail || data.message)) ||
      `Request failed with status ${res.status}`;
    const err = new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
    err.status = res.status;
    throw err;
  }

  return data;
}

export const api = {
  health: () => request("/health", { auth: false }),

  register: (payload) =>
    request("/auth/register", { method: "POST", body: payload, auth: false }),
  login: (payload) =>
    request("/auth/login", { method: "POST", body: payload, auth: false }),
  logout: () => request("/auth/logout", { method: "POST" }),

  getMe: () => request("/users/me"),
  putMe: (payload) => request("/users/me", { method: "PUT", body: payload }),
  patchMe: (payload) => request("/users/me", { method: "PATCH", body: payload }),
  deleteMe: () => request("/users/me", { method: "DELETE" }),

  listTasks: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => Boolean(v))
    ).toString();
    return request(`/study/tasks${qs ? `?${qs}` : ""}`);
  },
  createTask: (payload) => request("/study/tasks", { method: "POST", body: payload }),
  updateTask: (id, payload) =>
    request(`/study/tasks/${id}`, { method: "PATCH", body: payload }),
  deleteTask: (id) => request(`/study/tasks/${id}`, { method: "DELETE" }),
  dailyReport: (targetDate) =>
    request(`/study/daily-report${targetDate ? `?target_date=${targetDate}` : ""}`),

  saveFocusSession: (payload) =>
    request("/analytics/sessions", { method: "POST", body: payload }),
  listFocusSessions: (targetDate) =>
    request(`/analytics/sessions${targetDate ? `?target_date=${targetDate}` : ""}`),
  overview: (targetDate, rangeType = "day") =>
    request(
      `/analytics/overview?target_date=${encodeURIComponent(targetDate)}&range_type=${encodeURIComponent(rangeType)}`
    ),
  focusDna: (targetDate, includeAi = false, language = null) =>
    request(
      `/analytics/focus-dna?target_date=${encodeURIComponent(targetDate)}&include_ai=${includeAi}${
        language ? `&language=${encodeURIComponent(language)}` : ""
      }`
    ),
  monitorStatus: () => request("/analytics/monitor/status"),
  controlMonitor: (action) =>
    request(`/analytics/monitor/${action}`, { method: "POST" }),
  breaks: (targetDate) =>
    request(`/analytics/breaks${targetDate ? `?target_date=${encodeURIComponent(targetDate)}` : ""}`),
  achievements: (targetDate, month) => {
    const params = new URLSearchParams();
    if (targetDate) params.set("target_date", targetDate);
    if (month) params.set("month", month);
    const qs = params.toString();
    return request(`/analytics/achievements${qs ? `?${qs}` : ""}`);
  },
  translateReport: (structuredReport, targetLanguage, sourceLanguage = "en") =>
    request("/translation/translate", {
      method: "POST",
      body: {
        source_language: sourceLanguage,
        target_language: targetLanguage,
        structured_report: structuredReport,
      },
    }),
};
