import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";

export const qk = {
  transactions: ["transactions"] as const,
  accounts: ["accounts"] as const,
  metrics: (threshold: number) => ["metrics", threshold] as const,
  sweep: ["sweep"] as const,
  diagnostics: ["diagnostics"] as const,
  cities: ["cities"] as const,
  categories: ["categories"] as const,
};

export function useTransactions() {
  return useQuery({ queryKey: qk.transactions, queryFn: api.transactions });
}

export function useAccounts() {
  return useQuery({
    queryKey: qk.accounts,
    queryFn: async () => (await api.accounts()).accounts,
  });
}

export function useMetrics(threshold: number) {
  return useQuery({
    queryKey: qk.metrics(threshold),
    queryFn: () => api.metrics(threshold),
  });
}

export function useSweep() {
  return useQuery({
    queryKey: qk.sweep,
    queryFn: async () => (await api.sweep()).sweep,
  });
}

export function useDiagnostics() {
  return useQuery({ queryKey: qk.diagnostics, queryFn: api.diagnostics });
}

export function useCities() {
  return useQuery({
    queryKey: qk.cities,
    queryFn: async () => (await api.cities()).cities,
  });
}

export function useCategories() {
  return useQuery({
    queryKey: qk.categories,
    queryFn: async () => (await api.categories()).categories,
  });
}

function useInvalidateAll() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: ["transactions"] });
    qc.invalidateQueries({ queryKey: ["accounts"] });
    qc.invalidateQueries({ queryKey: ["metrics"] });
    qc.invalidateQueries({ queryKey: ["sweep"] });
    qc.invalidateQueries({ queryKey: ["diagnostics"] });
  };
}

export function useSimulate() {
  const invalidateAll = useInvalidateAll();
  return useMutation({
    mutationFn: ({ days, perDay, schemes }: { days: number; perDay: number; schemes: number }) =>
      api.simulate(days, perDay, schemes),
    onSuccess: invalidateAll,
  });
}

export function useResetTransactions() {
  const invalidateAll = useInvalidateAll();
  return useMutation({
    mutationFn: api.resetTransactions,
    onSuccess: invalidateAll,
  });
}

export function useInjectTransaction() {
  const invalidateAll = useInvalidateAll();
  return useMutation({
    mutationFn: api.injectTransaction,
    onSuccess: invalidateAll,
  });
}

export function useInvestigate() {
  return useMutation({
    mutationFn: (vpa: string) => api.investigate(vpa),
  });
}

export function useTriage() {
  return useMutation({
    mutationFn: (opts?: { verdict?: string; limit?: number }) => api.triage(opts),
  });
}
