import { useMemo } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

export function ScoreDistribution({ scores }: { scores: number[] }) {
  const buckets = useMemo(() => {
    const bins = Array.from({ length: 20 }, (_, i) => ({
      bucket: (i * 0.05).toFixed(2),
      lo: i * 0.05,
      count: 0,
    }));
    scores.forEach((s) => {
      const idx = Math.min(19, Math.floor(s / 0.05));
      bins[idx].count += 1;
    });
    return bins;
  }, [scores]);

  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={buckets} margin={{ top: 8, right: 12, bottom: 0, left: -20 }}>
        <CartesianGrid stroke="var(--color-border-faint)" vertical={false} />
        <XAxis
          dataKey="bucket"
          interval={3}
          tick={{ fontSize: 10, fill: "var(--color-text-muted)", fontFamily: "var(--font-mono)" }}
          axisLine={{ stroke: "var(--color-border)" }}
          tickLine={false}
        />
        <YAxis
          tick={{ fontSize: 10, fill: "var(--color-text-muted)", fontFamily: "var(--font-mono)" }}
          axisLine={false}
          tickLine={false}
        />
        <Tooltip
          contentStyle={{
            background: "var(--color-card)",
            border: "1px solid var(--color-border)",
            borderRadius: 10,
            fontSize: 12,
          }}
        />
        <Bar dataKey="count" radius={[8, 8, 0, 0]} animationDuration={900} animationEasing="ease-out">
          {buckets.map((b, i) => (
            <Cell
              key={i}
              fill={
                b.lo >= 0.7 ? "var(--color-yes)" : b.lo >= 0.4 ? "var(--color-maybe)" : "var(--color-no)"
              }
              opacity={0.85}
            />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
