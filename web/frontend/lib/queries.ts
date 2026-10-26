"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import type { Analysis, AnalysisSummary, ModelInfo, Page, Site } from "./types";

export const keys = {
  analyses: (siteId?: string) => ["analyses", siteId ?? "all"] as const,
  analysis: (id: string) => ["analysis", id] as const,
  sites: ["sites"] as const,
  models: ["models"] as const,
};

export function useAnalyses(siteId?: string) {
  return useQuery({
    queryKey: keys.analyses(siteId),
    queryFn: () =>
      api<Page<AnalysisSummary>>(`/analyses?page_size=50${siteId ? `&site_id=${siteId}` : ""}`),
    // Keep the table fresh while anything is still running.
    refetchInterval: (q) =>
      q.state.data?.items.some((a) => a.status === "queued" || a.status === "processing")
        ? 3000
        : false,
  });
}

export function useAnalysis(id: string) {
  return useQuery({
    queryKey: keys.analysis(id),
    queryFn: () => api<Analysis>(`/analyses/${id}`),
    refetchInterval: (q) => {
      const s = q.state.data?.status;
      return s === "done" || s === "failed" ? false : 1500;
    },
  });
}

export function useSites() {
  return useQuery({ queryKey: keys.sites, queryFn: () => api<Site[]>("/sites") });
}

export function useModels() {
  return useQuery({
    queryKey: keys.models,
    queryFn: () => api<ModelInfo[]>("/models"),
    staleTime: 60_000,
  });
}
