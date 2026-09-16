import * as d3 from "d3";
import { useMemo } from "react";

interface GraphLink {
  source: string;
  target: string;
  kind: "in" | "out";
}

interface NetworkGraphProps {
  center: string;
  links: GraphLink[];
  width?: number;
  height?: number;
}

interface SimNode extends d3.SimulationNodeDatum {
  id: string;
  isCenter: boolean;
}

export function NetworkGraph({ center, links, width = 560, height = 380 }: NetworkGraphProps) {
  const layout = useMemo(() => {
    const nodeIds = new Set<string>([center]);
    links.forEach((l) => {
      nodeIds.add(l.source);
      nodeIds.add(l.target);
    });

    const nodes: SimNode[] = Array.from(nodeIds).map((id) => ({
      id,
      isCenter: id === center,
    }));

    const simLinks = links.map((l) => ({ ...l }));

    const sim = d3
      .forceSimulation(nodes)
      .force(
        "link",
        d3
          .forceLink(simLinks as d3.SimulationLinkDatum<SimNode>[])
          .id((d) => (d as SimNode).id)
          .distance(70)
          .strength(0.35),
      )
      .force("charge", d3.forceManyBody().strength(-90))
      .force("center", d3.forceCenter(width / 2, height / 2))
      .force("collide", d3.forceCollide(16))
      .stop();

    for (let i = 0; i < 260; i++) sim.tick();

    return { nodes, links: simLinks as unknown as { source: SimNode; target: SimNode; kind: "in" | "out" }[] };
  }, [center, links, width, height]);

  if (layout.nodes.length <= 1) {
    return (
      <div className="flex items-center justify-center h-[200px] text-[13px] text-text-muted">
        No counterparties to graph.
      </div>
    );
  }

  const inCount = links.filter((l) => l.kind === "in").length;
  const outCount = links.filter((l) => l.kind === "out").length;

  return (
    <div>
      <svg width="100%" viewBox={`0 0 ${width} ${height}`} className="animate-entry-rise">
        {layout.links.map((l, i) => (
          <line
            key={i}
            x1={l.source.x}
            y1={l.source.y}
            x2={l.target.x}
            y2={l.target.y}
            stroke={l.kind === "in" ? "var(--color-cyan)" : "var(--color-primary)"}
            strokeWidth={1.2}
            opacity={0.45}
            className="animate-dash-flow"
          />
        ))}
        {layout.nodes.map((n) => (
          <g key={n.id} transform={`translate(${n.x},${n.y})`}>
            {n.isCenter && (
              <circle r={10} fill="none" stroke="var(--color-yes)" strokeWidth={2} className="animate-node-pulse" />
            )}
            <circle
              r={n.isCenter ? 10 : 4}
              fill={n.isCenter ? "var(--color-yes)" : "var(--color-border-strong)"}
              stroke={n.isCenter ? "var(--color-yes)" : "none"}
              strokeWidth={1.5}
            />
            {n.isCenter && (
              <text
                y={-18}
                textAnchor="middle"
                className="font-data"
                fontSize={10}
                fontWeight={700}
                fill="var(--color-text)"
              >
                {n.id.split("@")[0].slice(0, 14)}
              </text>
            )}
          </g>
        ))}
      </svg>
      <p className="text-[12px] text-text-muted mt-2 flex items-center gap-4 flex-wrap">
        <span className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full inline-block" style={{ background: "var(--color-yes)" }} />
          flagged account
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full inline-block" style={{ background: "var(--color-cyan)" }} />
          money in ({inCount})
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full inline-block" style={{ background: "var(--color-primary)" }} />
          money out ({outCount})
        </span>
      </p>
    </div>
  );
}
