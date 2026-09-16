import type { Verdict } from "../../lib/types";
import { colorForVerdict } from "../../lib/colors";

export function VerdictBadge({ verdict }: { verdict: Verdict }) {
  const c = colorForVerdict(verdict);
  return (
    <span className="verdict-badge" style={{ background: c.text }}>
      {verdict}
    </span>
  );
}

export function TierPill({ tier }: { tier: "High risk" | "Review" | "Safe" }) {
  const c = colorForVerdict(tier === "High risk" ? "YES" : tier === "Review" ? "MAYBE" : "NO");
  return (
    <span className="verdict-badge uppercase text-[10.5px] tracking-[0.07em]" style={{ background: c.text }}>
      {tier}
    </span>
  );
}

export function ReputationPill({
  verdict,
}: {
  verdict: "high_risk" | "caution" | "clean";
}) {
  const tier = verdict === "high_risk" ? "High risk" : verdict === "caution" ? "Review" : "Safe";
  const label = verdict === "high_risk" ? "High risk" : verdict === "caution" ? "Caution" : "Clean";
  const c = colorForVerdict(tier === "High risk" ? "YES" : tier === "Review" ? "MAYBE" : "NO");
  return (
    <span className="verdict-badge uppercase text-[10.5px] tracking-[0.07em]" style={{ background: c.text }}>
      {label}
    </span>
  );
}
