export function formatInt(n: number): string {
  return n.toLocaleString("en-IN");
}

export function formatPct(n: number, digits = 0): string {
  return `${(n * 100).toFixed(digits)}%`;
}

export function formatAmount(n: number): string {
  return n.toLocaleString("en-IN", { maximumFractionDigits: 0 });
}

export function formatScore(n: number): string {
  return n.toFixed(2);
}

export function formatTime(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

export function truncate(s: string, n: number): string {
  return s.length > n ? `${s.slice(0, n)}…` : s;
}

export const VERDICT_LABEL: Record<string, string> = {
  YES: "Confirmed scam pattern",
  MAYBE: "Ambiguous — needs a human",
  NO: "No meaningful signal",
};

export const REPUTATION_LABEL: Record<string, string> = {
  high_risk: "High risk",
  caution: "Caution",
  clean: "Clean",
};
