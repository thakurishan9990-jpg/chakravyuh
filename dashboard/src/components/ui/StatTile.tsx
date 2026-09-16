import { useCountUp } from "../../hooks/useCountUp";
import { Card } from "./Card";

interface StatTileProps {
  label: string;
  value: number;
  format?: (n: number) => string;
  suffix?: string;
  caption?: string;
  accent?: string;
}

export function StatTile({ label, value, format, suffix = "", caption, accent }: StatTileProps) {
  const animated = useCountUp(value);
  const display = format ? format(animated) : Math.round(animated).toLocaleString("en-IN");

  return (
    <Card padding="metric" hoverable>
      <div className="text-[11.5px] font-semibold uppercase tracking-[0.09em] text-text-muted">
        {label}
      </div>
      <div
        className="font-data mt-1.5 text-[clamp(24px,3.4vw,36px)] font-black leading-none tracking-[-0.03em]"
        style={{ color: accent ?? "var(--color-text)" }}
      >
        {display}
        {suffix}
      </div>
      {caption && <div className="mt-1.5 text-[12.5px] text-text-secondary">{caption}</div>}
    </Card>
  );
}
