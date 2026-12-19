import test from "node:test";
import assert from "node:assert/strict";
import { api } from "../src/api/client.js";
import { demoSources } from "../src/api/source.js";
import * as mock from "../src/mock/index.js";
test("API first and offline fallback", async (t) => {
  t.mock.method(console, "warn", () => {});
  t.mock.method(globalThis, "fetch", async (url) => Response.json({ url }));
  assert.equal((await api.summary()).url, "http://localhost:8000/api/summary");
  assert.deepEqual(demoSources(), []);
  fetch.mock.mockImplementation(async () => {
    throw Error("offline");
  });
  const data = await api.summary(),
    g = await api.graph();
  assert.equal(data.accounts_monitored, g.nodes.length);
  assert.equal(
    data.risk_distribution.reduce((s, b) => s + b.count, 0),
    g.nodes.length,
  );
  const [a] = await api.alerts(1);
  const account = await api.account(a.account_id);
  assert.equal(account.trail.length, 4);
  for (const [target_type, target_id] of [
    ["chain", "CH-1"],
    ["account", account.id],
    ["triage", "all"],
  ]) {
    assert.equal(
      (await api.investigate({ target_type, target_id })).report.verdict,
      "CONFIRMED",
    );
  }
  assert.ok((await api.cryptoFlows()).links.some((l) => !l.known));
  await api.feedback({
    account_id: a.account_id,
    action: "CLEAR",
    note: "Test",
  });
  assert.equal((await api.falsePositives()).feedback_log.length, 1);
  assert.equal((await api.metrics()).thresholds.length, 101);
  const story = await api.caseStudy();
  assert.equal(story.accounts.length, story.transfers + 1);
  assert.deepEqual(
    [story.first_amount, story.last_amount, story.minutes],
    [480000, 477000, 18],
  );
  assert.ok(console.warn.mock.callCount() > 0, "fallback is announced");
  assert.deepEqual(demoSources().sort(), [
    "account",
    "alerts",
    "caseStudy",
    "cryptoFlows",
    "falsePositives",
    "feedback",
    "graph",
    "investigate",
    "metrics",
    "summary",
  ]);
  fetch.mock.mockImplementation(async () => Response.json({}));
  await api.metrics();
  assert.ok(!demoSources().includes("metrics"), "cleared by a real answer");
});
test("a 4xx answer is never replaced by mock data", async (t) => {
  const warn = t.mock.method(console, "warn", () => {});
  t.mock.method(globalThis, "fetch", async () =>
    Response.json({ detail: "not found" }, { status: 404 }),
  );
  // This ID exists in the mock data
  await assert.rejects(api.account("ACC-NF-20417"), /404/);
  assert.equal(warn.mock.callCount(), 0);
  fetch.mock.mockImplementation(async () => new Response("", { status: 501 }));
  assert.ok((await api.cryptoFlows()).wallets.length);
  assert.equal(warn.mock.callCount(), 1);
});
test("stream replays backend transfers in order, pages, and stops", async (t) => {
  const total = 250,
    asked = [];
  t.mock.method(globalThis, "fetch", async (url) => {
    const after = new URL(url).searchParams.get("after");
    asked.push(after);
    const start = Number(after ?? 0);
    return Response.json({
      transactions: Array.from(
        { length: Math.min(200, total - start) },
        (_, i) => ({
          ...mock.transaction(),
          id: "REAL-" + (start + i),
        }),
      ),
      next: (start + 200) % total,
    });
  });
  assert.deepEqual(api.initialFeed(), []);
  const rows = [];
  await new Promise((resolve) => {
    const stop = api.stream((tx) => {
      rows.push(tx);
      if (rows.length === 230) {
        stop();
        resolve();
      }
    }, 1200);
  });
  await new Promise((r) => setTimeout(r, 50));
  assert.equal(rows.length, 230);
  assert.deepEqual(
    rows.map((r) => r.id),
    rows.map((_, i) => "REAL-" + i),
  );
  assert.deepEqual(asked.slice(0, 2), [null, "200"]);
  assert.ok(rows.every((r) => !r.demo));
  assert.ok(!demoSources().includes("feed"));
  assert.ok(rows.every((r, i) => !i || r.timestamp >= rows[i - 1].timestamp));
  for (const r of rows.filter((x) => x.alert)) {
    assert.equal(r.alert.timestamp, r.timestamp);
    assert.equal(r.alert.account_id, r.from_account);
  }
});
