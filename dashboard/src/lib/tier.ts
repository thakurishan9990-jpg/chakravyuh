import type { RiskTier } from "./types";

/**
 * Mirrors the original Streamlit dashboard's live-threshold tiering:
 * the "High risk" cutoff always sits 0.3 above the review threshold (or
 * 0.7, whichever is higher), so raising the alert threshold never lets
 * High risk creep below Review.
 */
export function tierFor(score: number, threshold: number): RiskTier {
  const highCutoff = Math.max(threshold + 0.3, 0.7);
  if (score >= highCutoff) return "High risk";
  if (score >= threshold) return "Review";
  return "Safe";
}

export function highCutoffFor(threshold: number): number {
  return Math.max(threshold + 0.3, 0.7);
}
