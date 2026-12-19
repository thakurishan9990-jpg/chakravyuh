import { rupees } from "../lib/format.js";
export const banks = [
  "Northfield Bank",
  "Sahyog Co-op Bank",
  "Meridian Bank",
  "Kaveri Bank",
  "Lakeshore Bank",
];
const codes = ["NF", "SC", "MB", "KB", "LS"];
const time = (minutes = 0) =>
  new Date(Date.now() - 60000 * minutes).toISOString();
const nodes = Array.from({ length: 50 }, (_, i) => {
  const risk_score = i < 10 ? 96 - i : i < 20 ? 82 - i : 10 + (i % 31);
  return {
    id: "ACC-" + codes[i % 5] + "-" + (20417 + i * 127),
    bank: banks[i % 5],
    type: i < 10 ? "mule" : i >= 40 ? "hub" : "normal",
    risk_score,
    verdict: i < 10 ? "CONFIRMED" : i < 20 ? "REVIEW" : "CLEAR",
    chain_id: i < 10 ? "CH-" + (1 + Math.floor(i / 5)) : null,
  };
});
const edges = nodes.flatMap((n, i) => {
  const to = i < 10 ? i + 1 : i >= 40 ? 20 + (i % 10) : i + 1;
  if (i === 4 || i === 9) return [];
  const target = nodes[to];
  return [
    {
      source: n.id,
      target: target.id,
      amount: i < 10 ? 480000 - 1000 * i : 1500 + i * 710,
      timestamp: time(30 - (i % 5) * 6),
      cross_bank: n.bank !== target.bank,
    },
  ];
});
export const graph = { nodes, edges };
const reasons = [
  [
    "RAPID_PASSTHROUGH",
    "Rapid pass-through",
    "Most incoming funds move on within minutes.",
  ],
  [
    "LOW_BALANCE_RETENTION",
    "Low retention",
    "Little of the incoming value remains.",
  ],
  [
    "FAN_IN_FAN_OUT_SPIKE",
    "Unusual activity",
    "Counterparties exceed the usual range.",
  ],
  [
    "CROSS_BANK_CHAIN_DEPTH_4",
    "Four bank hops",
    "Transfers span four successive bank links.",
  ],
];
function makeAlert(n, i) {
  const [top_reason, message] = reasons[i % 4];
  return {
    id: "AL-" + i,
    account_id: n.id,
    bank: n.bank,
    verdict: n.verdict,
    risk_score: n.risk_score,
    top_reason,
    message,
    timestamp: time(i * 2),
  };
}
export const alerts = nodes.slice(0, 20).map(makeAlert);
export function summary() {
  const counts = [0, 0, 0, 0, 0],
    flows = {};
  nodes.forEach((n) => counts[Math.floor(n.risk_score / 20)]++);
  for (const e of edges) {
    const from_bank = nodes.find((n) => n.id === e.source).bank,
      to_bank = nodes.find((n) => n.id === e.target).bank;
    if (e.cross_bank)
      (flows[from_bank] ??= { from_bank, to_bank, amount: 0 }).amount +=
        e.amount;
  }
  return {
    accounts_monitored: nodes.length,
    banks_connected: 5,
    active_mule_chains: 2,
    alerts_last_hour: alerts.filter(
      (a) => Date.parse(a.timestamp) > Date.now() - 3600000,
    ).length,
    false_positive_rate: 0.025,
    risk_distribution: counts.map((count, i) => ({
      bucket: i * 20 + "–" + (i === 4 ? 100 : i * 20 + 19),
      count,
    })),
    bank_flows: Object.values(flows),
  };
}
const baseline = {
  fan_in: 95,
  fan_out: 8,
  retention_ratio: 0.44,
  avg_passthrough_minutes: 193,
  counterparties: 101,
};
export function account(id) {
  const n = nodes.find((x) => x.id === id);
  if (!n) throw Error("Account not found in simulation");
  const { bank, verdict, risk_score, chain_id } = n;
  const trail = edges
    .filter((e) =>
      chain_id
        ? nodes.find((x) => x.id === e.source).chain_id === chain_id
        : e.source === id || e.target === id,
    )
    .map(({ source: from, target: to, amount, timestamp }, i) => ({
      from,
      to,
      amount,
      timestamp,
      from_bank: nodes.find((x) => x.id === from).bank,
      to_bank: nodes.find((x) => x.id === to).bank,
      gap_minutes: i ? 6 : 0,
    }));
  return {
    id,
    bank,
    verdict,
    risk_score,
    trail,
    profile:
      verdict === "CLEAR"
        ? { ...baseline, fan_in: 103 }
        : {
            fan_in: 54,
            fan_out: 48,
            retention_ratio: 0.02,
            avg_passthrough_minutes: 6,
            counterparties: 98,
          },
    merchant_baseline: baseline,
    reasons: reasons
      .slice(0, chain_id ? 4 : verdict === "CLEAR" ? 0 : 3)
      .map(([code, label, explanation], i) => ({
        code,
        label,
        explanation,
        contribution: [32, 23, 18, risk_score - 73][i],
      })),
  };
}
export function investigate({ target_type, target_id }) {
  const selected =
    target_type === "account"
      ? [account(target_id)]
      : nodes
          .filter((n) =>
            target_type === "chain"
              ? n.chain_id === target_id
              : n.verdict !== "CLEAR",
          )
          .map((n) => account(n.id));
  if (!selected.length) throw Error("No match");
  const { verdict, risk_score, reasons } = selected[0];
  return {
    steps: [
      {
        tool: "Account lookup",
        finding: selected.length + " accounts matched",
        impact: "Scope established",
      },
      {
        tool: "Risk review",
        finding: "Highest score " + risk_score,
        impact: verdict,
      },
    ],
    report: {
      summary: "Reviewed " + selected.length + " synthetic accounts.",
      evidence: reasons.map((r) => r.explanation),
      verdict,
      risk_score,
      next_action:
        verdict === "CLEAR"
          ? "Continue monitoring"
          : "Refer for analyst review",
    },
  };
}
const story = edges.filter((e) =>
  nodes.some((n) => n.id === e.source && n.chain_id === "CH-1"),
);
export const caseStudy = {
  chain_id: "CH-1",
  banks: 5,
  transfers: story.length,
  accounts: nodes.slice(0, 5).map(({ id, bank }) => ({ id, bank })),
  first_amount: story[0].amount,
  last_amount: story.at(-1).amount,
  minutes: Math.round(
    (Date.parse(story.at(-1).timestamp) - Date.parse(story[0].timestamp)) /
      60000,
  ),
  cash_out: 0,
};
const wallets = [0, 1, 2].map((i) => ({
  address: "0x" + String(10239 + i).repeat(8),
  risk_score: 88 - i * 25,
  tags: [i ? "Transfer" : "Exchange"],
  activity: [3, 9, 5, 11 + i, 7, 22],
}));
export const cryptoFlows = {
  wallets,
  links: wallets.map((w, i) => ({
    source: i ? wallets[i - 1].address : nodes[4].id,
    target: w.address,
    amount: 420000 - i * 20000,
    known: i !== 1,
  })),
};
const log = [];
export function feedback(body) {
  const row = { ...body, by: "Analyst", timestamp: time() };
  log.unshift(row);
  return row;
}
export function falsePositives() {
  return {
    cleared: nodes.slice(40).map((n, i) => ({
      account_id: n.id,
      bank: n.bank,
      type: i % 2 ? "Distributor" : "Retailer",
      volume: 945000 + 34000 * i,
      reason_cleared: "Consistent settlement pattern",
    })),
    feedback_log: [...log],
  };
}
const confusion = { tp: 96, fp: 10, fn: 4, tn: 390 };
export const metrics = {
  precision: 96 / 106,
  recall: 0.96,
  false_positive_rate: 0.025,
  confusion,
  thresholds: Array.from({ length: 101 }, (_, threshold) => {
    const tp =
        threshold === 100
          ? 0
          : Math.max(0, Math.min(100, 96 + Math.round((80 - threshold) * 0.8))),
      fp =
        threshold === 100
          ? 0
          : Math.round(400 * Math.pow(1 - threshold / 100, 2.292));
    return {
      threshold,
      precision: tp / (tp + fp || 1),
      recall: tp / 100,
      fpr: fp / 400,
    };
  }),
  per_bank: banks.map((bank, i) => ({
    bank,
    precision: 0.88 + i * 0.013,
    recall: 0.94 + i * 0.01,
    fpr: 0.035 - i * 0.005,
  })),
};
let seq = 0;
export function transaction() {
  const i = ++seq,
    suspicious = i % 5 === 0,
    from =
      nodes[
        suspicious
          ? (Math.floor(i / 5) % 8) + Math.floor(((i / 5) % 8) / 4)
          : 20 + (i % 28)
      ],
    to = nodes[(nodes.indexOf(from) + 1) % 50],
    amount = suspicious ? 480000 : 500 + Math.floor(Math.random() * 45000);
  return {
    id: "TX-" + i,
    from_account: from.id,
    to_account: to.id,
    from_bank: from.bank,
    to_bank: to.bank,
    amount,
    timestamp: time(),
    suspicious,
    alert: suspicious
      ? {
          ...makeAlert(from, i),
          id: "LIVE-" + i,
          message: rupees(amount) + " moved between banks in 6 minutes.",
          timestamp: time(),
        }
      : null,
  };
}
