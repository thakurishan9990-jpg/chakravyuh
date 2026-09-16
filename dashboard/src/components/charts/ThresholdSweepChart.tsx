import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { SweepRow } from "../../lib/types";

export function ThresholdSweepChart({ data, current }: { data: SweepRow[]; current: number }) {
  return (
    <ResponsiveContainer width="100%" height={260}>
      <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: -12 }}>
        <CartesianGrid stroke="var(--color-border-faint)" vertical={false} />
        <XAxis
          dataKey="threshold"
          tick={{ fontSize: 11, fill: "var(--color-text-muted)", fontFamily: "var(--font-mono)" }}
          axisLine={{ stroke: "var(--color-border)" }}
          tickLine={false}
        />
        <YAxis
          tickFormatter={(v) => `${Math.round(v * 100)}%`}
          tick={{ fontSize: 11, fill: "var(--color-text-muted)", fontFamily: "var(--font-mono)" }}
          axisLine={false}
          tickLine={false}
        />
        <Tooltip
          formatter={(v) => `${(Number(v) * 100).toFixed(1)}%`}
          labelFormatter={(l) => `threshold ${l}`}
          contentStyle={{
            background: "var(--color-card)",
            border: "1px solid var(--color-border)",
            borderRadius: 10,
            fontSize: 12,
          }}
        />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <ReferenceLine x={current} stroke="var(--color-primary)" strokeDasharray="3 3" />
        <Line
          type="monotone"
          dataKey="precision"
          stroke="var(--color-no)"
          strokeWidth={2.5}
          dot={false}
          animationDuration={1600}
          animationEasing="ease-out"
        />
        <Line
          type="monotone"
          dataKey="recall"
          stroke="var(--color-cyan)"
          strokeWidth={2.5}
          dot={false}
          animationDuration={1600}
          animationEasing="ease-out"
        />
        <Line
          type="monotone"
          dataKey="fpr"
          stroke="var(--color-yes)"
          strokeWidth={2.5}
          dot={false}
          animationDuration={1600}
          animationEasing="ease-out"
        />
      </LineChart>
    </ResponsiveContainer>
  );
}
