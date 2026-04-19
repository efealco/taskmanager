import axios from "axios";

const BASE_URL = import.meta.env.VITE_API_URL || "/api";

export const api = axios.create({
  baseURL: BASE_URL,
  headers: { "Content-Type": "application/json" },
});

// Attach access token to every request
api.interceptors.request.use((config) => {
  const token = localStorage.getItem("access_token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Refresh token on 401
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original._retry) {
      original._retry = true;
      const refresh = localStorage.getItem("refresh_token");
      if (!refresh) {
        localStorage.clear();
        window.location.href = "/login";
        return Promise.reject(error);
      }
      try {
        const { data } = await axios.post(`${BASE_URL}/auth/token/refresh/`, {
          refresh,
        });
        localStorage.setItem("access_token", data.access);
        original.headers.Authorization = `Bearer ${data.access}`;
        return api(original);
      } catch {
        localStorage.clear();
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  }
);

// ── Auth ──────────────────────────────────────────────────────────────────────
export const authApi = {
  login: (email, password) =>
    api.post("/auth/token/", { email, password }),
  register: (data) =>
    api.post("/accounts/register/", data),
  me: () =>
    api.get("/accounts/me/"),
};

// ── Projects ──────────────────────────────────────────────────────────────────
export const projectsApi = {
  list: () => api.get("/tasks/projects/"),
  create: (data) => api.post("/tasks/projects/", data),
  get: (id) => api.get(`/tasks/projects/${id}/`),
  update: (id, data) => api.patch(`/tasks/projects/${id}/`, data),
  delete: (id) => api.delete(`/tasks/projects/${id}/`),
  stats: (id) => api.get(`/tasks/projects/${id}/stats/`),
};

// ── Tasks ─────────────────────────────────────────────────────────────────────
export const tasksApi = {
  list: (params) => api.get("/tasks/", { params }),
  create: (data) => api.post("/tasks/", data),
  get: (id) => api.get(`/tasks/${id}/`),
  update: (id, data) => api.patch(`/tasks/${id}/`, data),
  delete: (id) => api.delete(`/tasks/${id}/`),
};

// ── Comments ──────────────────────────────────────────────────────────────────
export const commentsApi = {
  list: (taskId) => api.get(`/tasks/${taskId}/comments/`),
  create: (taskId, data) => api.post(`/tasks/${taskId}/comments/`, data),
  delete: (taskId, id) => api.delete(`/tasks/${taskId}/comments/${id}/`),
};
