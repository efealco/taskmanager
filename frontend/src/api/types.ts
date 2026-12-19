export type TaskStatus = "todo" | "in_progress" | "in_review" | "done";
export type TaskPriority = "low" | "medium" | "high" | "critical";
export type SuggestionField = "status" | "priority" | "due_date";
export type SuggestionDecision = "pending" | "approved" | "rejected";
export type TriageStatus = "pending" | "running" | "succeeded" | "failed";

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface UserSummary {
  id: number;
  email: string;
  username: string;
}

export interface User extends UserSummary {
  bio?: string;
}

export interface Project {
  id: number;
  name: string;
  description: string;
  owner: UserSummary;
  members: UserSummary[];
  task_count: number;
  created_at: string;
  updated_at: string;
}

export interface ProjectStats {
  total: number;
  by_status: Record<TaskStatus, number>;
  by_priority: Record<TaskPriority, number>;
}

export interface Task {
  id: number;
  title: string;
  description?: string;
  project: number;
  project_name: string;
  assignee: UserSummary | null;
  created_by: UserSummary;
  priority: TaskPriority;
  status: TaskStatus;
  due_date: string | null;
  created_at: string;
  updated_at: string;
}

export interface Comment {
  id: number;
  author: UserSummary;
  body: string;
  created_at: string;
  updated_at: string;
}

export interface TaskCreateInput {
  title: string;
  description: string;
  project: number;
  priority: TaskPriority;
  status: TaskStatus;
  due_date: string | null;
}

export interface TaskListParams {
  project?: string;
  status?: TaskStatus;
}

export interface AuthTokens {
  access: string;
  refresh: string;
}

export interface RegisterInput {
  email: string;
  username: string;
  password: string;
  password_confirm: string;
}

// ── AI ────────────────────────────────────────────────────────────────────────
export interface AiStatus {
  enabled: boolean;
  model: string;
}

export interface DraftTask {
  title: string;
  description: string;
  priority: TaskPriority;
  estimate_hours: number;
  depends_on: number[];
}

export interface BreakdownPreview {
  goal: string;
  tasks: DraftTask[];
}

export interface ApplyResult {
  created: { id: number; title: string; priority: TaskPriority }[];
}

export interface SummaryTicket {
  ticket: string;
  expires_in: number;
}

export interface TriageSuggestion {
  id: number;
  run: number;
  task: { id: number; title: string; status: TaskStatus; priority: TaskPriority };
  field: SuggestionField;
  proposed_value: string;
  reason: string;
  decision: SuggestionDecision;
  created_at: string;
  decided_at: string | null;
}

export interface TriageRun {
  id: number;
  status: TriageStatus;
  summary: string;
  error: string;
  iterations: number;
  created_at: string;
  finished_at: string | null;
  suggestions: TriageSuggestion[];
}

export interface ApiErrorBody {
  detail?: string;
  code?: string;
  [field: string]: unknown;
}
