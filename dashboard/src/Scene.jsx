import { useEffect, useRef, useState } from "react";
import { Vector3, Euler, Matrix4, TorusKnotGeometry } from "three";
import { Minus, Plus, RotateCcw, Pause, Play, Move3d } from "lucide-react";
import { useReducedMotion } from "framer-motion";

// A perspective camera and depth-sorted canvas renderer also work without WebGL.
const tau = Math.PI * 2;
function sculpture() {
  const geo = new TorusKnotGeometry(1.44, 0.46, 192, 28, 2, 3);
  const verts = Array.from({ length: geo.attributes.position.count }, (_, i) =>
    new Vector3().fromBufferAttribute(geo.attributes.position, i),
  );
  const normals = verts.map((_, i) =>
    new Vector3().fromBufferAttribute(geo.attributes.normal, i),
  );
  const faces = [];
  for (let i = 0; i < 192; i++)
    for (let j = 0; j < 28; j++) {
      const a = i * 29 + j;
      faces.push({ ids: [a, a + 29, a + 30, a + 1], i, j });
    }
  geo.dispose();
  return { verts, normals, faces };
}
function positions(nodes) {
  return nodes.map((n, i) => {
    const a = i * 2.39996,
      b = Math.acos(1 - (2 * (i + 0.5)) / nodes.length);
    if (n.chain_id) {
      const ix = nodes.filter((v) => v.chain_id === n.chain_id).indexOf(n);
      const group = [
        ...new Set(nodes.map((v) => v.chain_id).filter(Boolean)),
      ].indexOf(n.chain_id);
      return new Vector3(
        ((ix % 5) - 2) * 0.87,
        group * 0.98 - 0.54 + 0.34 * Math.sin(ix * 2 + group),
        0.85 * Math.cos(ix * 1.4 + group),
      );
    }
    return new Vector3(
      2.25 * Math.sin(b) * Math.cos(a),
      1.94 * Math.cos(b),
      1.85 * Math.sin(b) * Math.sin(a),
    );
  });
}
export default function Scene({ graph, active, choose, onEdge }) {
  const ref = useRef(),
    quiet = useReducedMotion(),
    [paused, pause] = useState(!!quiet);
  const view = useRef({ x: -0.3, y: 0.1, zoom: 1, spin: 0 }),
    props = useRef();
  props.current = { active, choose, onEdge, paused };
  useEffect(() => {
    const el = ref.current,
      c = el.getContext("2d"),
      v = view.current;
    const mesh = graph ? null : sculpture(),
      points = graph ? positions(graph.nodes) : mesh.verts;
    const coords = points.map(() => new Vector3()),
      norms = points.map(() => new Vector3()),
      index = new Map(graph?.nodes.map((n, i) => [n.id, i]));
    let w,
      h,
      frame,
      last = 0,
      drag,
      visible = true,
      t = 0,
      links = [],
      hover = 0,
      aim = 0;
    const resize = new ResizeObserver(() => {
      const d = Math.min(devicePixelRatio, 1.65);
      w = el.clientWidth;
      h = el.clientHeight;
      el.width = w * d;
      el.height = h * d;
      c.setTransform(d, 0, 0, d, 0, 0);
    });
    resize.observe(el);
    const observer = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
      restart();
    });
    observer.observe(el);
    function ball(x, y, r, color) {
      const g = c.createRadialGradient(x - r * 0.34, y - r * 0.42, 0, x, y, r);
      g.addColorStop(0, "#fff8e9");
      g.addColorStop(0.32, color);
      g.addColorStop(1, "#291b19");
      c.fillStyle = g;
      c.beginPath();
      c.arc(x, y, r, 0, tau);
      c.fill();
    }
    function draw(ms) {
      if (!visible || document.hidden) return;
      frame = requestAnimationFrame(draw);
      if (!w || ms - last < 30) return;
      const dt = Math.min(50, ms - last);
      last = ms;
      const { paused, active } = props.current;
      if (!paused && !drag) {
        t += dt * 0.001;
        v.spin += dt * (graph ? 0.000052 : 0.000115);
      }
      hover += (aim - hover) * 0.08;
      const rot = new Matrix4().makeRotationFromEuler(
        new Euler(
          v.x + 0.12 * Math.sin(t * 0.49),
          v.y + (graph ? v.spin : Math.sin(v.spin) * 0.47) + hover,
          graph ? 0 : v.spin * 0.52 - 0.42,
        ),
      );
      c.clearRect(0, 0, w, h);
      const scale = Math.min(w, h) * 0.177 * v.zoom;
      points.forEach((p, i) => {
        const q = coords[i].copy(p).applyMatrix4(rot),
          f = (scale * 10) / (10 - q.z);
        q.x = w / 2 + q.x * f;
        q.y = h / 2 + q.y * f;
        if (mesh) norms[i].copy(mesh.normals[i]).applyMatrix4(rot);
      });
      if (mesh) {
        for (const f of mesh.faces)
          f.z = coords[f.ids[0]].z + coords[f.ids[2]].z;
        mesh.faces.sort((a, b) => a.z - b.z);
        c.lineWidth = 0.85;
        c.lineJoin = "round";
        for (const { ids, i, j, z } of mesh.faces) {
          const n = norms[ids[0]];
          if (n.z < -0.26) continue;
          const l = Math.max(0, -0.38 * n.x - 0.72 * n.y + 0.58 * n.z),
            shine = Math.pow(l, 14),
            rim = Math.pow(1 - Math.abs(n.z), 3);
          const band = i % 4 === 0 ? 0.55 : 1,
            run = Math.pow(
              Math.max(0, Math.cos((i * tau) / 192 - t * 1.25)),
              85,
            );
          const b = (0.52 + z * 0.072) * band;
          const color =
            "rgb(" +
            [
              48 + b * (147 + l * 216) + run * 120 + rim * 94,
              12 + b * (15 + l * 104 + shine * 135) + rim * 38 + run * 104,
              6 + b * (l * 32 + shine * 149) + rim * 19 + run * 66,
            ]
              .map(Math.round)
              .join(",") +
            ")";
          c.beginPath();
          for (const k of ids) c.lineTo(coords[k].x, coords[k].y);
          c.closePath();
          c.strokeStyle = c.fillStyle = color;
          c.fill();
          c.stroke();
          if (j % 4 === 0) {
            c.strokeStyle = "rgba(255,212,154," + (0.07 + 0.32 * l) + ")";
            c.beginPath();
            c.moveTo(coords[ids[0]].x, coords[ids[0]].y);
            c.lineTo(coords[ids[1]].x, coords[ids[1]].y);
            c.stroke();
          }
        }
      } else {
        links = [];
        graph.edges.forEach((e, i) => {
          const a = coords[index.get(e.source)],
            b = coords[index.get(e.target)];
          if (!a || !b) return;
          links.push({ a, b, e });
          const hot = graph.nodes[index.get(e.source)].chain_id;
          c.strokeStyle = hot ? "#ff713f" : "#65718390";
          c.lineWidth = hot ? 2 : 1;
          c.setLineDash(e.cross_bank ? [5, 4] : []);
          c.beginPath();
          c.moveTo(a.x, a.y);
          c.lineTo(b.x, b.y);
          c.stroke();
          c.setLineDash([]);
          const u = (t * 0.43 + i * 0.43) % 1;
          ball(
            a.x + (b.x - a.x) * u,
            a.y + (b.y - a.y) * u,
            hot ? 3 : 1.8,
            "#ffc69a",
          );
        });
        coords
          .map((p, i) => ({ p, n: graph.nodes[i] }))
          .sort((a, b) => a.p.z - b.p.z)
          .forEach(({ p, n }) => {
            const selected = n.id === active,
              r =
                (n.type === "hub" ? 11 : n.chain_id ? 10 : 6) *
                (1 + p.z * 0.12);
            const color = {
              CLEAR: "#77d5b4",
              REVIEW: "#f9bf55",
              CONFIRMED: "#ff5328",
            }[n.verdict];
            if (selected) {
              c.strokeStyle = "#fff";
              c.beginPath();
              c.arc(p.x, p.y, r + 5, 0, tau);
              c.stroke();
            }
            ball(p.x, p.y, r, color);
            if (selected || n.chain_id) {
              c.fillStyle = "#fff";
              c.font = "11px monospace";
              c.textAlign = "center";
              c.fillText(n.id.slice(-5), p.x, p.y - r - 9);
            }
          });
      }
    }
    function restart() {
      cancelAnimationFrame(frame);
      last = 0;
      frame = requestAnimationFrame(draw);
    }
    el.onpointerdown = (e) => {
      drag = [e.clientX, e.clientY, v.x, v.y];
      el.setPointerCapture(e.pointerId);
    };
    el.onpointermove = (e) => {
      if (drag) {
        v.y = drag[3] + (e.clientX - drag[0]) * 0.009;
        v.x = drag[2] - (e.clientY - drag[1]) * 0.009;
      } else if (!quiet) aim = (e.offsetX / w - 0.5) * 0.34;
    };
    el.onpointerup = (e) => {
      if (
        graph &&
        drag &&
        Math.hypot(e.clientX - drag[0], e.clientY - drag[1]) < 6
      ) {
        const x = e.offsetX,
          y = e.offsetY;
        const hits = coords
          .map((p, i) => [Math.hypot(p.x - x, p.y - y), i])
          .sort((a, b) => a[0] - b[0]);
        if (hits[0]?.[0] < 17) props.current.choose(graph.nodes[hits[0][1]].id);
        else
          for (const { a, b, e: edge } of links) {
            const dx = b.x - a.x,
              dy = b.y - a.y,
              k = ((x - a.x) * dx + (y - a.y) * dy) / (dx * dx + dy * dy);
            if (
              k >= 0 &&
              k <= 1 &&
              Math.hypot(a.x + k * dx - x, a.y + k * dy - y) < 7
            ) {
              props.current.onEdge(edge);
              break;
            }
          }
      }
      drag = null;
    };
    el.onpointercancel = () => (drag = null);
    document.addEventListener("visibilitychange", restart);
    restart();
    return () => {
      cancelAnimationFrame(frame);
      resize.disconnect();
      observer.disconnect();
      document.removeEventListener("visibilitychange", restart);
      el.onpointerdown =
        el.onpointermove =
        el.onpointerup =
        el.onpointercancel =
          null;
    };
  }, [graph, quiet]);
  const v = view.current;
  return (
    <div className={"scene " + (graph ? "map" : "art")}>
      <canvas
        ref={ref}
        aria-label={
          graph ? "3D transfer network" : "Rotating copper transaction knot"
        }
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key.startsWith("Arrow")) {
            e.preventDefault();
            v.y +=
              e.key === "ArrowRight" ? 0.2 : e.key === "ArrowLeft" ? -0.2 : 0;
            v.x += e.key === "ArrowDown" ? 0.2 : e.key === "ArrowUp" ? -0.2 : 0;
          }
        }}
      />
      <div className="tools">
        <span>
          <Move3d size={16} /> Drag to rotate
        </span>
        {graph && (
          <>
            <button
              aria-label="Zoom in"
              onClick={() => (v.zoom = Math.min(4, v.zoom * 1.25))}
            >
              <Plus />
            </button>
            <button
              aria-label="Zoom out"
              onClick={() => (v.zoom = Math.max(0.5, v.zoom / 1.25))}
            >
              <Minus />
            </button>
          </>
        )}
        <button
          aria-label="Reset angle"
          onClick={() =>
            Object.assign(v, { x: -0.3, y: 0.1, zoom: 1, spin: 0 })
          }
        >
          <RotateCcw />
        </button>
        <button
          aria-label={paused ? "Play motion" : "Pause motion"}
          onClick={() => pause(!paused)}
        >
          {paused ? <Play /> : <Pause />}
        </button>
      </div>
    </div>
  );
}
