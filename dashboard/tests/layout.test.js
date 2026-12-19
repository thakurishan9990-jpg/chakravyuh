import test from "node:test";
import assert from "node:assert/strict";
import { Euler } from "three";
import { positions, fitView, SWAY } from "../src/lib/layout.js";
const network = (chains, size, others) => [
  ...Array.from({ length: chains * size }, (_, i) => ({
    id: "C" + i,
    chain_id: "CH-" + (1 + (i % chains)),
  })),
  ...Array.from({ length: others }, (_, i) => ({ id: "N" + i })),
];
test("every account stays on the map through a full spin", () => {
  for (const nodes of [
    network(6, 8, 80),
    network(6, 6, 0),
    network(2, 5, 40),
    network(1, 1, 0),
    network(0, 0, 12),
  ])
    for (const [w, h] of [
      [1000, 480],
      [680, 420],
      [300, 370],
    ]) {
      const points = positions(nodes),
        { scale, middle, centre } = fitView(points, -0.3, w, h);
      assert.ok(scale > 0 && Number.isFinite(scale));
      for (let spin = 0; spin < 6.3; spin += 0.05)
        for (const sway of [-SWAY, -0.05, SWAY])
          for (const p of points) {
            const q = p.clone().applyEuler(new Euler(-0.3 + sway, spin, 0)),
              f = (10 * scale) / (10 - q.z),
              x = w / 2 + q.x * f,
              y = centre - middle * scale + q.y * f;
            assert.ok(
              x > 20 && x < w - 20 && y > 20 && y < h - 60,
              [nodes.length, w, h, x, y].join(" "),
            );
          }
    }
});
test("an empty map is handled", () => {
  assert.ok(Number.isFinite(fitView([], -0.3, 600, 400).scale));
});
