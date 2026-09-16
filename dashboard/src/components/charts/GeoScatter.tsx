// Simple equirectangular projection fixed to India's rough bounding box.
// Used for the single-account trail view (Evidence page) where a real map
// isn't worth the weight - the Geography page uses the real Leaflet map
// (GeoMap.tsx) instead.

import { radiusFor, riskColor } from "../../lib/geo";

const LAT_RANGE: [number, number] = [6, 36];
const LON_RANGE: [number, number] = [67, 98];

export interface GeoPoint {
  city: string;
  lat: number;
  lon: number;
  count: number;
  riskAvg: number;
}

interface GeoScatterProps {
  points: GeoPoint[];
  width?: number;
  height?: number;
  trails?: { lat: number; lon: number }[][];
}

function project(lat: number, lon: number, width: number, height: number) {
  const x = ((lon - LON_RANGE[0]) / (LON_RANGE[1] - LON_RANGE[0])) * width;
  const y = height - ((lat - LAT_RANGE[0]) / (LAT_RANGE[1] - LAT_RANGE[0])) * height;
  return [x, y] as const;
}

export function GeoScatter({ points, width = 640, height = 460, trails = [] }: GeoScatterProps) {
  const maxCount = Math.max(1, ...points.map((p) => p.count));

  return (
    <svg width="100%" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="City transaction map">
      <defs>
        <pattern id="geo-grid" width="40" height="40" patternUnits="userSpaceOnUse">
          <path d="M40 0H0V40" fill="none" stroke="var(--color-border-faint)" strokeWidth="1" />
        </pattern>
      </defs>
      <rect width={width} height={height} rx={12} fill="var(--color-subtle)" />
      <rect width={width} height={height} rx={12} fill="url(#geo-grid)" />

      {trails.map((trail, i) => {
        if (trail.length < 2) return null;
        const d = trail
          .map((p, j) => {
            const [x, y] = project(p.lat, p.lon, width, height);
            return `${j === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
          })
          .join(" ");
        return (
          <path
            key={i}
            d={d}
            fill="none"
            stroke="var(--color-yes)"
            strokeWidth={1.3}
            strokeDasharray="3 3"
            opacity={0.55}
            markerEnd="url(#arrow)"
          />
        );
      })}

      {points.map((p) => {
        const [x, y] = project(p.lat, p.lon, width, height);
        const r = radiusFor(p.count, maxCount);
        const color = riskColor(p.riskAvg);
        return (
          <g key={p.city} transform={`translate(${x},${y})`}>
            <circle r={r} fill={color} opacity={0.14} />
            <circle r={Math.max(3, r * 0.32)} fill={color} opacity={0.9} />
            <text
              y={-r - 6}
              textAnchor="middle"
              className="font-data"
              fontSize={10.5}
              fill="var(--color-text-secondary)"
            >
              {p.city}
            </text>
            <text
              y={-r + 8}
              textAnchor="middle"
              className="font-data"
              fontSize={9}
              fill="var(--color-text-muted)"
            >
              {p.count.toLocaleString("en-IN")}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
