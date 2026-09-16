import type {
  Account,
  CaseNote,
  Diagnostics,
  Metrics,
  SimulateResult,
  SweepRow,
  Transaction,
  VpaReputation,
} from "./types";

const BASE = import.meta.env.VITE_API_BASE_URL ?? "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText}: ${body}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string }>("/health"),

  transactions: () => request<Transaction[]>("/transactions"),
  resetTransactions: () => request<{ cleared: boolean }>("/transactions", { method: "DELETE" }),
  injectTransaction: (tx: {
    sender: string;
    receiver: string;
    amount: number;
    type: "deposit" | "payout";
    category: string;
    city: string;
  }) =>
    request<{ stored: boolean; transaction: Transaction }>("/transaction", {
      method: "POST",
      body: JSON.stringify(tx),
    }),

  simulate: (numDays: number, txnsPerDay: number, numSchemes: number) =>
    request<SimulateResult>(
      `/simulate?num_days=${numDays}&normal_txns_per_day=${txnsPerDay}&num_schemes=${numSchemes}`,
      { method: "POST" },
    ),

  cities: () => request<{ cities: string[] }>("/cities"),
  categories: () => request<{ categories: Record<string, number> }>("/categories"),

  verifyVpa: (vpa: string) => request<VpaReputation>(`/verify/${encodeURIComponent(vpa)}`),

  accounts: () => request<{ accounts: Account[] }>("/accounts"),
  metrics: (threshold: number) => request<Metrics>(`/metrics?threshold=${threshold}`),
  sweep: () => request<{ sweep: SweepRow[] }>("/sweep"),
  diagnostics: () => request<Diagnostics>("/diagnostics"),

  investigate: (vpa: string) =>
    request<CaseNote>(`/v1/investigate/${encodeURIComponent(vpa)}`, { method: "POST" }),
  triage: (opts?: { verdict?: string; limit?: number }) =>
    request<{ notes: CaseNote[] }>("/v1/triage", {
      method: "POST",
      body: JSON.stringify({ verdict: opts?.verdict ?? "MAYBE", limit: opts?.limit }),
    }),
};
