interface VerdictDonutProps {
  counts: { YES: number; MAYBE: number; NO: number };
  size?: number;
}

const SEGMENTS: { key: "YES" | "MAYBE" | "NO"; color: string }[] = [
  { key: "YES", color: "var(--color-yes)" },
  { key: "MAYBE", color: "var(--color-maybe)" },
  { key: "NO", color: "var(--color-no)" },
];

export function VerdictDonut({ counts, size = 168 }: VerdictDonutProps) {
  const total = counts.YES + counts.MAYBE + counts.NO || 1;
  const r = size / 2 - 9;
  const circumference = 2 * Math.PI * r;
  const center = size / 2;

  const offsets = SEGMENTS.reduce<number[]>((acc, _seg, i) => {
    acc.push(i === 0 ? 0 : acc[i - 1] + counts[SEGMENTS[i - 1].key]);
    return acc;
  }, []);

  return (
    <div className="flex items-center gap-6 flex-wrap">
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
        <circle cx={center} cy={center} r={r} fill="none" stroke="oklch(0.26 0.02 285)" strokeWidth={18} />
        {SEGMENTS.map(({ key, color }, i) => {
          const fraction = counts[key] / total;
          const arcLength = fraction * circumference;
          const rotation = (offsets[i] / total) * 360 - 90;
          return (
            <circle
              key={key}
              cx={center}
              cy={center}
              r={r}
              fill="none"
              stroke={color}
              strokeWidth={18}
              strokeLinecap="butt"
              strokeDasharray={`${arcLength} ${circumference - arcLength}`}
              strokeDashoffset={circumference}
              className="animate-ring-draw"
              style={{
                transform: `rotate(${rotation}deg)`,
                transformOrigin: `${center}px ${center}px`,
                animationDelay: `${i * 120}ms`,
                "--ring-circumference": circumference,
                "--ring-target": 0,
              } as React.CSSProperties}
            />
          );
        })}
        <text
          x={center}
          y={center - 4}
          textAnchor="middle"
          className="font-data"
          fontSize={size * 0.16}
          fontWeight={900}
          fill="var(--color-text)"
        >
          {total.toLocaleString("en-IN")}
        </text>
        <text
          x={center}
          y={center + size * 0.13}
          textAnchor="middle"
          className="font-data"
          fontSize={size * 0.06}
          fill="var(--color-text-muted)"
          letterSpacing="0.08em"
        >
          ACCOUNTS
        </text>
      </svg>
      <div className="flex flex-col gap-2.5">
        {SEGMENTS.map(({ key, color }) => (
          <div key={key} className="flex items-center gap-2 text-[13px]">
            <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ background: color }} />
            <span className="font-bold text-text w-[52px]">{key}</span>
            <span className="font-data text-text-secondary">{counts[key]}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
