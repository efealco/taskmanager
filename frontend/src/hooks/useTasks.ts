import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { commentsApi, projectsApi, tasksApi } from "../api/client";
import type { Task, TaskCreateInput, TaskListParams } from "../api/types";

// ── Projects ──────────────────────────────────────────────────────────────────
export function useProjects() {
  return useQuery({
    queryKey: ["projects"],
    queryFn: () => projectsApi.list().then((r) => r.data.results),
  });
}

export function useProject(id: string | undefined) {
  return useQuery({
    queryKey: ["projects", id],
    queryFn: () => projectsApi.get(id ?? "").then((r) => r.data),
    enabled: Boolean(id),
  });
}

export function useProjectStats(id: string | undefined) {
  return useQuery({
    queryKey: ["projects", id, "stats"],
    queryFn: () => projectsApi.stats(id ?? "").then((r) => r.data),
    enabled: Boolean(id),
  });
}

export function useCreateProject() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: { name: string; description: string }) => projectsApi.create(data).then((r) => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["projects"] }),
  });
}

export function useDeleteProject() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => projectsApi.delete(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["projects"] }),
  });
}

// ── Tasks ─────────────────────────────────────────────────────────────────────
export function useTasks(params: TaskListParams) {
  return useQuery({
    queryKey: ["tasks", params],
    queryFn: () => tasksApi.list(params).then((r) => r.data.results),
  });
}

export function useTask(id: string | undefined) {
  return useQuery({
    queryKey: ["tasks", id],
    queryFn: () => tasksApi.get(id ?? "").then((r) => r.data),
    enabled: Boolean(id),
  });
}

export function useCreateTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: TaskCreateInput) => tasksApi.create(data).then((r) => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tasks"] }),
  });
}

export function useUpdateTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...data }: { id: number } & Partial<Pick<Task, "status" | "priority" | "due_date">>) =>
      tasksApi.update(id, data).then((r) => r.data),
    onSuccess: (data) => {
      void qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.setQueryData(["tasks", String(data.id)], data);
    },
  });
}

export function useDeleteTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => tasksApi.delete(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tasks"] }),
  });
}

// ── Comments ──────────────────────────────────────────────────────────────────
export function useComments(taskId: string | undefined) {
  return useQuery({
    queryKey: ["comments", taskId],
    queryFn: () => commentsApi.list(taskId ?? "").then((r) => r.data.results),
    enabled: Boolean(taskId),
  });
}

export function useCreateComment(taskId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: { body: string }) => commentsApi.create(taskId, data).then((r) => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["comments", String(taskId)] }),
  });
}
