import { Vector3, Euler } from "three";
// Where each account sits in the 3D network: one row per chain, everyone else
// on a sphere around them
export function positions(nodes) {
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
// The camera moves on its own: it spins all the way round and sways this much
export const SWAY = 0.12;
// Space kept free for the labels above accounts and the toolbar below them
const SIDE = 34,
  TOP = 34,
  BOTTOM = 74;
// Scale and vertical centre that keep every point on a w x h canvas through a
// full spin at the given tilt. `middle` is the projected height to centre on.
export function fitView(points, tilt, w, h) {
  let wide = 0.5,
    top = Infinity,
    bottom = -Infinity;
  const q = new Vector3(),
    turn = new Euler();
  for (const sway of [-SWAY, 0, SWAY])
    for (let i = 0; i < 36; i++) {
      turn.set(tilt + sway, (i * Math.PI) / 18, 0);
      for (const p of points) {
        q.copy(p).applyEuler(turn);
        const f = 10 / (10 - q.z);
        wide = Math.max(wide, Math.abs(q.x * f));
        top = Math.min(top, q.y * f);
        bottom = Math.max(bottom, q.y * f);
      }
    }
  if (!points.length) top = bottom = 0;
  const height = Math.max(1, h - TOP - BOTTOM);
  return {
    scale: Math.min(
      Math.max(1, w - 2 * SIDE) / (2 * wide),
      height / Math.max(0.5, bottom - top),
      // A lone account should not fill the map
      Math.min(w, h) * 0.3,
    ),
    middle: (top + bottom) / 2,
    centre: TOP + height / 2,
  };
}
