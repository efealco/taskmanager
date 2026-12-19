import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { aiApi } from "../api/ai";
import type { DraftTask } from "../api/types";

export function useAiStatus() {
  return useQuery({
    queryKey: ["ai", "status"],
    queryFn: () => aiApi.status().then((r) => r.data),
    staleTime: Infinity,
  });
}

export function useAiEnabled(): boolean {
  return useAiStatus().data?.enabled === true;
}

export function useBreakdown(projectId: number) {
  return useMutation({
    mutationFn: (goal: string) => aiApi.breakdown(projectId, goal).then((r) => r.data),
  });
}

export function useApplyBreakdown(projectId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (tasks: DraftTask[]) => aiApi.applyBreakdown(projectId, tasks).then((r) => r.data),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["tasks"] });
      void qc.invalidateQueries({ queryKey: ["projects"] });
    },
  });
}

export function useTriageRuns(projectId: number) {
  return useQuery({
    queryKey: ["ai", "triage", projectId],
    queryFn: () => aiApi.triageRuns(projectId).then((r) => r.data.results),
    // Poll while a run is still in flight; stop once every run has finished.
    refetchInterval: (query) => {
      const runs = query.state.data;
      return runs?.some((run) => run.status === "pending" || run.status === "running") ? 2000 : false;
    },
  });
}

export function useStartTriage(projectId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => aiApi.startTriage(projectId).then((r) => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ai", "triage", projectId] }),
  });
}

export function useDecideSuggestion(projectId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, approve }: { id: number; approve: boolean }) =>
      approve ? aiApi.approve(projectId, id) : aiApi.reject(projectId, id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["ai", "triage", projectId] });
      void qc.invalidateQueries({ queryKey: ["tasks"] });
    },
  });
}
