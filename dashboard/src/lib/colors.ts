import type { RiskTier, Verdict } from "./types";

export interface SemanticColor {
  text: string;
  tint: string;
  border: string;
}

const YES: SemanticColor = { text: "var(--color-yes)", tint: "var(--color-yes-tint)", border: "var(--color-yes-border)" };
const MAYBE: SemanticColor = { text: "var(--color-maybe)", tint: "var(--color-maybe-tint)", border: "var(--color-maybe-border)" };
const NO: SemanticColor = { text: "var(--color-no)", tint: "var(--color-no-tint)", border: "var(--color-no-border)" };

export function colorForVerdict(v: Verdict): SemanticColor {
  if (v === "YES") return YES;
  if (v === "MAYBE") return MAYBE;
  return NO;
}

export function colorForTier(t: RiskTier): SemanticColor {
  if (t === "High risk") return YES;
  if (t === "Review") return MAYBE;
  return NO;
}
