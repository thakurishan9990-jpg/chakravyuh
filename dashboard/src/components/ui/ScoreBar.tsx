import type { RiskTier } from "../../lib/types";
import { colorForTier } from "../../lib/colors";

export function ScoreBar({ score, tier }: { score: number; tier: RiskTier }) {
  const c = colorForTier(tier);
  const pct = Math.max(0, Math.min(100, score * 100));
  return (
    <div className="score-track h-[6px]">
      <div
        className="h-full rounded-full animate-score-bar"
        style={{ width: `${pct}%`, background: c.text }}
      />
    </div>
  );
}
