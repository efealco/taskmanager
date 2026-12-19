import axios, { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from "axios";
import type { ApiErrorBody, AuthTokens, Comment, Paginated, Project, ProjectStats, RegisterInput, Task, TaskCreateInput, TaskListParams, User } from "./types";

export const API_BASE_URL: string = import.meta.env.VITE_API_URL ?? "/api";

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: { "Content-Type": "application/json" },
});

type RetryableConfig = InternalAxiosRequestConfig & { _retry?: boolean };

// Attach the access token to every request.
api.interceptors.request.use((config) => {
  const token = localStorage.getItem("access_token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

function redirectToLogin(): void {
  localStorage.clear();
  window.location.href = "/login";
}

// On 401, refresh the access token once and replay the original request.
api.interceptors.response.use(
  (response: AxiosResponse) => response,
  async (error: AxiosError) => {
    const original = error.config as RetryableConfig | undefined;
    if (error.response?.status !== 401 || !original || original._retry) {
      return Promise.reject(error);
    }
    original._retry = true;
    const refresh = localStorage.getItem("refresh_token");
    if (!refresh) {
      redirectToLogin();
      return Promise.reject(error);
    }
    try {
      const { data } = await axios.post<{ access: string }>(`${API_BASE_URL}/auth/token/refresh/`, { refresh });
      localStorage.setItem("access_token", data.access);
      original.headers.Authorization = `Bearer ${data.access}`;
      return await api(original);
    } catch {
      redirectToLogin();
      return Promise.reject(error);
    }
  },
);

/** Human-readable message for any failed request. */
export function apiErrorMessage(error: unknown, fallback = "Something went wrong."): string {
  if (axios.isAxiosError<ApiErrorBody>(error)) {
    const body = error.response?.data;
    if (typeof body?.detail === "string") return body.detail;
    if (body && typeof body === "object") {
      for (const value of Object.values(body)) {
        if (Array.isArray(value) && typeof value[0] === "string") return value[0];
      }
    }
  }
  return fallback;
}

// ── Auth ──────────────────────────────────────────────────────────────────────
export const authApi = {
  login: (email: string, password: string) =>
    api.post<AuthTokens>("/auth/token/", { email, password }),
  register: (data: RegisterInput) => api.post<User>("/accounts/register/", data),
  me: () => api.get<User>("/accounts/me/"),
};

// ── Projects ──────────────────────────────────────────────────────────────────
export const projectsApi = {
  list: () => api.get<Paginated<Project>>("/tasks/projects/"),
  create: (data: { name: string; description: string }) => api.post<Project>("/tasks/projects/", data),
  get: (id: string | number) => api.get<Project>(`/tasks/projects/${id}/`),
  delete: (id: number) => api.delete(`/tasks/projects/${id}/`),
  stats: (id: string | number) => api.get<ProjectStats>(`/tasks/projects/${id}/stats/`),
};

// ── Tasks ─────────────────────────────────────────────────────────────────────
export const tasksApi = {
  list: (params: TaskListParams) => api.get<Paginated<Task>>("/tasks/", { params }),
  create: (data: TaskCreateInput) => api.post<Task>("/tasks/", data),
  get: (id: string | number) => api.get<Task>(`/tasks/${id}/`),
  update: (id: number, data: Partial<Pick<Task, "status" | "priority" | "due_date">>) =>
    api.patch<Task>(`/tasks/${id}/`, data),
  delete: (id: number) => api.delete(`/tasks/${id}/`),
};

// ── Comments ──────────────────────────────────────────────────────────────────
export const commentsApi = {
  list: (taskId: string | number) => api.get<Paginated<Comment>>(`/tasks/${taskId}/comments/`),
  create: (taskId: number, data: { body: string }) => api.post<Comment>(`/tasks/${taskId}/comments/`, data),
};
