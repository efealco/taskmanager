import { api } from "./client";
import type { AiStatus, ApplyResult, BreakdownPreview, DraftTask, Paginated, SummaryTicket, TriageRun, TriageSuggestion } from "./types";

const aiBase = (projectId: number | string) => `/tasks/projects/${projectId}/ai`;

export const aiApi = {
  status: () => api.get<AiStatus>("/ai/status/"),
  breakdown: (projectId: number, goal: string) =>
    api.post<BreakdownPreview>(`${aiBase(projectId)}/breakdown/`, { goal }),
  applyBreakdown: (projectId: number, tasks: DraftTask[]) =>
    api.post<ApplyResult>(`${aiBase(projectId)}/breakdown/apply/`, { tasks }),
  summaryTicket: (projectId: number) => api.post<SummaryTicket>(`${aiBase(projectId)}/summary/ticket/`),
  startTriage: (projectId: number) => api.post<TriageRun>(`${aiBase(projectId)}/triage/`),
  triageRuns: (projectId: number) => api.get<Paginated<TriageRun>>(`${aiBase(projectId)}/triage/`),
  triageRun: (projectId: number, runId: number) =>
    api.get<TriageRun>(`${aiBase(projectId)}/triage/${runId}/`),
  pendingSuggestions: (projectId: number) =>
    api.get<Paginated<TriageSuggestion>>(`${aiBase(projectId)}/suggestions/`),
  approve: (projectId: number, suggestionId: number) =>
    api.post<TriageSuggestion>(`${aiBase(projectId)}/suggestions/${suggestionId}/approve/`),
  reject: (projectId: number, suggestionId: number) =>
    api.post<TriageSuggestion>(`${aiBase(projectId)}/suggestions/${suggestionId}/reject/`),
};

/** URL for EventSource. Browsers cannot send headers with EventSource, so it uses a short-lived ticket. */
export function summaryStreamUrl(projectId: number | string, ticket: string): string {
  const base = import.meta.env.VITE_API_URL ?? "/api";
  return `${base}${aiBase(projectId)}/summary/stream/?ticket=${encodeURIComponent(ticket)}`;
}
