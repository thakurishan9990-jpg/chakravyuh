import * as mock from "../mock/index.js";
export const banks = mock.banks;
const base = (import.meta.env?.VITE_API_URL || "http://localhost:8000").replace(
  /\/$/,
  "",
);
export const offline = import.meta.env?.VITE_USE_MOCK === "true";
// Case notes may be written by a remote model, so they get longer
const TIMEOUT = 3500,
  INVESTIGATE_TIMEOUT = 60000;
async function request(path, fallback, body, timeout = TIMEOUT) {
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
      if (res.ok) return res.status === 204 ? null : await res.json();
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
  return fallback();
}
const SEED = 36,
  GAP = 1200;
function mockHistory() {
  return Array.from({ length: SEED }, () => mock.transaction());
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
    "feed?limit=200" + (feed.next === null ? "" : "&after=" + feed.next),
    () => ({
      transactions: Array.from({ length: 200 }, () => mock.transaction()),
      next: null,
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
  summary: () => request("summary", mock.summary),
  alerts: (limit = 20) =>
    request("alerts?limit=" + limit, () => mock.alerts.slice(0, limit)),
  graph: () => request("graph", () => mock.graph),
  account: (id) =>
    request("accounts/" + encodeURIComponent(id), () => mock.account(id)),
  investigate: (body) =>
    request(
      "investigate",
      () => mock.investigate(body),
      body,
      INVESTIGATE_TIMEOUT,
    ),
  cryptoFlows: () => request("crypto/flows", () => mock.cryptoFlows),
  falsePositives: () => request("false-positives", mock.falsePositives),
  feedback: (body) => request("feedback", () => mock.feedback(body), body),
  metrics: () => request("metrics", () => mock.metrics),
  stream: (fn, speed = 1) => {
    if (offline) {
      const timer = setInterval(() => fn(mock.transaction()), GAP / speed);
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
