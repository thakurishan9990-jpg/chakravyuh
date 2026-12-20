import * as mock from "../mock/index.js";
import { mark } from "./source.js";
export const banks = mock.banks;
const base = (import.meta.env?.VITE_API_URL || "http://localhost:8000").replace(
  /\/$/,
  "",
);
export const offline = import.meta.env?.VITE_USE_MOCK === "true";
// A serverless API scores the dataset on its first request after idling
// (about 4s), so the wait before falling back to demo data allows for that.
// Case notes may be written by a remote model, so they get longer.
const TIMEOUT = Number(import.meta.env?.VITE_API_TIMEOUT_MS) || 15000,
  INVESTIGATE_TIMEOUT = 60000;
// `name` is the endpoint's key in source.js, which the page uses to label
// demo data
async function request(name, path, fallback, body, timeout = TIMEOUT) {
  if (!offline) {
    const controller = new AbortController(),
      timer = setTimeout(() => controller.abort(), timeout);
    let refused, reason;
    try {
      const res = await fetch(base + "/api/" + path, {
        signal: controller.signal,
        ...(body
          ? {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(body),
            }
          : {}),
      });
      if (res.ok) {
        const data = res.status === 204 ? null : await res.json();
        mark(name, false);
        return data;
      }
      reason = "HTTP " + res.status;
      // A 4xx is the backend's answer (such as an unknown account). Synthetic
      // data must not replace it.
      refused = res.status >= 400 && res.status < 500;
    } catch (error) {
      reason = error.name === "AbortError" ? "timed out" : error.message;
    } finally {
      clearTimeout(timer);
    }
    if (refused) throw Error("/api/" + path + " failed: " + reason);
    console.warn("Using mock data for /api/" + path + " (" + reason + ")");
  }
  const data = fallback();
  mark(name, true);
  return data;
}
const demoRow = (row) => ({ ...row, demo: true });
const SEED = 36,
  GAP = 1200;
function mockTransfer() {
  const row = mock.transaction();
  return { ...demoRow(row), alert: row.alert && demoRow(row.alert) };
}
function mockHistory() {
  mark("feed", true);
  return Array.from({ length: SEED }, mockTransfer);
}
// Stamp a transfer with the moment it appears: the live feed is a replay
function arriving(row, at = Date.now()) {
  const timestamp = new Date(at).toISOString();
  return {
    ...row,
    timestamp,
    alert: row.alert && { ...row.alert, timestamp },
  };
}
// Stored transfers from the backend, fetched a page at a time
const feed = { rows: [], next: null, loading: null, seeded: false };
function loadFeed() {
  return (feed.loading ??= request(
    "feed",
    "feed?limit=200" + (feed.next === null ? "" : "&after=" + feed.next),
    () => ({
      transactions: Array.from({ length: 200 }, mockTransfer),
      next: feed.next,
    }),
  )
    .then((page) => {
      feed.rows.push(...page.transactions);
      feed.next = page.next;
    })
    .finally(() => (feed.loading = null)));
}
export const api = {
  // With a backend the first transfers arrive through stream() instead
  initialFeed: () =>
    offline
      ? mockHistory()
          .map((row, i) => arriving(row, Date.now() - (SEED - i) * GAP))
          .reverse()
      : [],
  caseStudy: () => request("caseStudy", "case-study", () => mock.caseStudy),
  summary: () => request("summary", "summary", mock.summary),
  alerts: (limit = 20) =>
    request("alerts", "alerts?limit=" + limit, () =>
      mock.alerts.slice(0, limit).map(demoRow),
    ),
  graph: () => request("graph", "graph", () => mock.graph),
  account: (id) =>
    request("account", "accounts/" + encodeURIComponent(id), () =>
      mock.account(id),
    ),
  investigate: (body) =>
    request(
      "investigate",
      "investigate",
      () => mock.investigate(body),
      body,
      INVESTIGATE_TIMEOUT,
    ),
  cryptoFlows: () =>
    request("cryptoFlows", "crypto/flows", () => mock.cryptoFlows),
  falsePositives: () =>
    request("falsePositives", "false-positives", mock.falsePositives),
  feedback: (body) =>
    request("feedback", "feedback", () => demoRow(mock.feedback(body)), body),
  metrics: () => request("metrics", "metrics", () => mock.metrics),
  stream: (fn, speed = 1) => {
    if (offline) {
      const timer = setInterval(() => fn(mockTransfer()), GAP / speed);
      return () => clearInterval(timer);
    }
    let stopped = false;
    function tick() {
      // The page ignores transfers while hidden, so keep them for later
      if (stopped || globalThis.document?.hidden) return;
      if (feed.rows.length < 100) loadFeed().catch(() => {});
      if (!feed.rows.length) return;
      if (!feed.seeded) {
        feed.seeded = true;
        const first = feed.rows.splice(0, SEED);
        first.forEach((row, i) => {
          if (!stopped)
            fn(arriving(row, Date.now() - (first.length - i) * GAP));
        });
      } else fn(arriving(feed.rows.shift()));
    }
    const timer = setInterval(tick, GAP / speed);
    loadFeed()
      .then(() => feed.seeded || tick())
      .catch(() => {});
    return () => {
      stopped = true;
      clearInterval(timer);
    };
  },
};
