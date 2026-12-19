import React, { useState, useEffect, useMemo } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  HashRouter,
  Link,
  useNavigate,
  useLocation,
} from "react-router-dom";
import { motion, MotionConfig } from "framer-motion";
import {
  ArrowUpRight,
  ArrowRight,
  ArrowDown,
  Activity,
  Waypoints,
  ScanSearch,
  ShieldCheck,
  Search,
  ChevronRight,
  AudioLines,
  Copy,
  Check,
  Pause,
  Play,
} from "lucide-react";
import "@fontsource-variable/geist/index.css";
import "@fontsource-variable/geist-mono/index.css";
import { api, banks } from "./api/client";
import { rupees, word, duration } from "./lib/format";
import Scene from "./Scene";
import Select from "./Select";
import "./style.css";
import { Overview, Live, Title, icons } from "./Console";
import { DemoStatus, DemoTag, useDemo } from "./Demo";

const routes = {
  "/command": "Overview",
  "/live": "Live feed",
  "/network": "Network",
  "/account": "Accounts",
  "/investigator": "Investigator",
  "/crypto": "Crypto bridge",
  "/lab": "Review lab",
  "/performance": "Performance",
};
const pct = (x) => (100 * x).toFixed(1) + "%";
const clock = (t) => new Date(t).toLocaleTimeString("en-GB");
const path = (id) => "/account?id=" + encodeURIComponent(id);
const first = "ACC-NF-20417";
function Brand() {
  return (
    <Link to="/" className="brand">
      <svg width="38" height="38" viewBox="-22 -22 44 44">
        {[0, 60, 120].map((a) => (
          <ellipse
            key={a}
            rx="19"
            ry="8"
            stroke="currentColor"
            fill="none"
            strokeWidth="3.3"
            transform={"rotate(" + a + ")"}
          />
        ))}
      </svg>
      Chakravyuh
    </Link>
  );
}
function Tile({ children, className = "", source }) {
  const demo = useDemo(source);
  return (
    <motion.section
      className={"tile " + className + (demo ? " demoPanel" : "")}
      initial={{ opacity: 0, y: 22, rotateX: 8 }}
      whileInView={{ opacity: 1, y: 0, rotateX: 0 }}
      viewport={{ once: true, margin: "240px 0px" }}
      transition={{ duration: 0.45 }}
    >
      <DemoTag show={demo} />
      {children}
    </motion.section>
  );
}
function Badge({ value }) {
  return <span className={"badge " + value}>{value}</span>;
}
function CaseStudy() {
  const [c, set] = useState(null);
  useEffect(() => {
    api
      .caseStudy()
      .then(set)
      .catch(() => set(false));
  }, []);
  return (
    <Tile className="story" source="caseStudy">
      <div id="story">
        <small>Case 01 &nbsp; / &nbsp; Rapid pass-through</small>
        <h2>
          {c
            ? word(c.banks) + (c.banks === 1 ? " bank." : " banks.")
            : "Many banks."}
          <br />
          One chain.
        </h2>
        {c ? (
          <p>
            {rupees(c.first_amount)} leaves an account at {c.accounts[0].bank}.
            By transfer {c.transfers}, {rupees(c.last_amount)} reaches{" "}
            {c.accounts.at(-1).bank === c.accounts[0].bank ? "another" : "an"}{" "}
            account at {c.accounts.at(-1).bank}. Just {duration(c.minutes)}{" "}
            separate the first and last transfers.
            {c.cash_out > 0 &&
              " Then " + rupees(c.cash_out) + " is withdrawn as cash."}
          </p>
        ) : (
          <p>
            {c === false
              ? "No mule chain was found in the current dataset."
              : "Loading a detected chain…"}
          </p>
        )}
        {c && (
          <Link className="textLink" to={path(c.accounts[0].id)}>
            Inspect the evidence <ArrowRight />
          </Link>
        )}
      </div>
      <div className="stack">
        {/* Empty rows hold the space while loading */}
        {(c?.accounts ?? Array.from({ length: 5 }, () => null)).map((a, i) => (
          <Link key={i} to={a ? path(a.id) : "/network"}>
            <span>0{i + 1}</span>
            {a?.bank ?? "…"}
            <ChevronRight />
          </Link>
        ))}
      </div>
    </Tile>
  );
}
function Home() {
  const sections = [
    [
      "Trace",
      Waypoints,
      "Rotate the network and select a transfer to see where the money went.",
      "/network",
    ],
    [
      "Investigate",
      ScanSearch,
      "Compare account behaviour with a merchant baseline and review the risk signals.",
      path(first),
    ],
    [
      "Review",
      ShieldCheck,
      "Record a decision with a note and check the review history.",
      "/lab",
    ],
  ];
  return (
    <div className="home">
      <header>
        <Brand />
        <nav>
          <button
            onClick={() => document.querySelector("#story").scrollIntoView()}
          >
            Case study
          </button>
          <button
            onClick={() => document.querySelector("#workflow").scrollIntoView()}
          >
            How it works
          </button>
          <Link to="/performance">Model metrics</Link>
        </nav>
        <Link className="outline" to="/command">
          Open console <ArrowUpRight />
        </Link>
      </header>
      <div className="hero">
        <div className="copy">
          <small>
            <i /> Cross-bank fraud intelligence
          </small>
          <h1>
            Follow the
            <br />
            <em>money.</em>
          </h1>
          <p>
            Uncover mule accounts by tracing the transfers that connect them
            across banks.
          </p>
          <div className="row">
            <Link className="primary" to="/network">
              Explore 3D network <ArrowUpRight />
            </Link>
            <Link className="textLink" to="/live">
              <AudioLines /> Live feed
            </Link>
          </div>
        </div>
        <Scene />
      </div>
      <div className="strip">
        <button
          onClick={() => document.querySelector("#story").scrollIntoView()}
        >
          <ArrowDown /> Scroll to investigate
        </button>
        <small>FIN06 &nbsp; / &nbsp; Synthetic data</small>
      </div>
      <CaseStudy />
      <div id="workflow">
        <small>Investigation workflow</small>
        <h2>From alert to decision.</h2>
        <div className="grid three">
          {sections.map(([title, Icon, desc, to]) => (
            <Tile key={title}>
              <Link to={to} className="feature">
                <Icon />
                <h3>{title}</h3>
                <p>{desc}</p>
                <ArrowUpRight />
              </Link>
            </Tile>
          ))}
        </div>
      </div>
      <div className="strip">
        <Link className="textLink" to="/command">
          Continue to console <ArrowDown />
        </Link>
        <small>08 sections</small>
      </div>
    </div>
  );
}
function Stats({ values, source }) {
  return (
    <div className="stats">
      {values.map(([name, val]) => (
        <Tile key={name} source={source}>
          <small>{name}</small>
          <strong>{val}</strong>
        </Tile>
      ))}
    </div>
  );
}
function Network({ data, bank, id }) {
  const [selection, pick] = useState(id),
    [risk, setRisk] = useState(0),
    [edge, inspect] = useState(),
    [verdict, setVerdict] = useState("");
  const graph = useMemo(() => {
    const nodes = data.graph.nodes.filter(
      (n) =>
        (!bank || n.bank === bank) &&
        n.risk_score >= risk &&
        (!verdict || n.verdict === verdict),
    );
    const ids = new Set(nodes.map((n) => n.id));
    return {
      nodes,
      edges: data.graph.edges.filter(
        (e) => ids.has(e.source) && ids.has(e.target),
      ),
    };
  }, [data.graph, bank, risk, verdict]);
  const n = graph.nodes.find((n) => n.id === selection) || graph.nodes[0];
  const link = graph.edges.includes(edge) ? edge : null;
  return (
    <div className="grid wide">
      <Tile className="mapBox" source="graph">
        <div className="row spread">
          <small>
            {graph.nodes.length} accounts · {graph.edges.length} transfers
          </small>
          <Select value={verdict} onChange={(e) => setVerdict(e.target.value)}>
            <option value="">All verdicts</option>
            {["CONFIRMED", "REVIEW", "CLEAR"].map((t) => (
              <option key={t}>{t}</option>
            ))}
          </Select>
          <label>
            Risk ≥ {risk}{" "}
            <input
              type="range"
              value={risk}
              onChange={(e) => setRisk(+e.target.value)}
            />
          </label>
        </div>
        <Scene
          graph={graph}
          active={n?.id}
          choose={(id) => {
            pick(id);
            inspect(null);
          }}
          onEdge={inspect}
        />
        <div className="row">
          <Badge value="CONFIRMED" />
          <Badge value="REVIEW" />
          <Badge value="CLEAR" />
        </div>
      </Tile>
      <Tile source="graph">
        <small>Inspector</small>
        {link ? (
          <>
            <h3>Selected transfer</h3>
            <p>
              {link.source} → {link.target}
            </p>
            <strong>{rupees(link.amount)}</strong>
            <p>{clock(link.timestamp)}</p>
            <Link className="primary" to={path(link.target)}>
              Inspect receiver <ArrowRight />
            </Link>
          </>
        ) : n ? (
          <>
            <h3>{n.bank}</h3>
            <Select
              aria-label="Select account"
              value={n.id}
              onChange={(e) => pick(e.target.value)}
            >
              {graph.nodes.map((a) => (
                <option key={a.id}>{a.id}</option>
              ))}
            </Select>
            <div className="line">
              Risk score <b>{n.risk_score}/100</b>
            </div>
            <div className="line">
              Verdict <Badge value={n.verdict} />
            </div>
            <div className="line">
              Chain <code>{n.chain_id || "None"}</code>
            </div>
            <p>
              Choose a sphere to inspect an account or a line to see a transfer.
            </p>
            <Link className="primary" to={path(n.id)}>
              Investigate <ArrowUpRight />
            </Link>
          </>
        ) : (
          <p>
            No matching accounts. Lower the risk threshold or clear a filter.
          </p>
        )}
      </Tile>
    </div>
  );
}
function Account({ id }) {
  const [a, set] = useState(null);
  useEffect(() => {
    let on = true;
    api
      .account(id)
      .then((r) => on && set(r))
      .catch(() => on && set(false));
    return () => (on = false);
  }, [id]);
  if (!a)
    return (
      <p>
        {a === false
          ? "Account unavailable. Try ACC-NF-20417."
          : "Loading account…"}
      </p>
    );
  return (
    <>
      <div className="grid split">
        <Tile source="account">
          <small>{a.bank}</small>
          <h3>{a.id}</h3>
          <div className="row">
            <div className="dial" style={{ "--score": a.risk_score + "%" }}>
              <b>{a.risk_score}</b>
            </div>
            <Badge value={a.verdict} />
          </div>
          {a.reasons.map((r) => (
            <div key={r.code}>
              <div className="line">
                {r.label}
                <code>+{r.contribution}</code>
              </div>
              <p>{r.explanation}</p>
            </div>
          ))}
          <Link className="primary" to={"/investigator?id=" + id}>
            Run investigation <ArrowUpRight />
          </Link>
        </Tile>
        <Tile source="account">
          <h3>Money trail</h3>
          {a.trail.map((r, i) => (
            <Link className="hop" key={i} to={path(r.to)}>
              <small>
                {clock(r.timestamp)} · {r.gap_minutes} min gap
              </small>
              <div>
                {r.from_bank} → {r.to_bank}
              </div>
              <code>
                {r.to} · {rupees(r.amount)}
              </code>
            </Link>
          ))}
          {!a.trail.length && <p>No transfers recorded.</p>}
        </Tile>
      </div>
      <Tile source="account">
        <h3>Merchant comparison</h3>
        <Table
          columns={["Measure", "Account", "Typical merchant"]}
          rows={Object.keys(a.profile).map((k) => [
            k.replaceAll("_", " "),
            a.profile[k],
            a.merchant_baseline[k],
          ])}
        />
      </Tile>
    </>
  );
}
function Table({ columns, rows }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {row.map((v, j) => (
                <td key={j}>{v}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <p>No records yet.</p>}
    </div>
  );
}
function Investigator({ id, data }) {
  const [kind, change] = useState("account"),
    [target, pick] = useState(id),
    [result, set] = useState();
  const chains = [
    ...new Set(data.graph.nodes.map((n) => n.chain_id).filter(Boolean)),
  ];
  return (
    <div className="grid split">
      <Tile source="graph">
        <small>Investigation scope</small>
        <h3>Evidence assistant</h3>
        <Select
          aria-label="Target type"
          value={kind}
          onChange={(e) => {
            const k = e.target.value;
            change(k);
            pick(k === "account" ? id : k === "chain" ? chains[0] : "all");
            set(null);
          }}
          disabled={result === "running"}
        >
          <option value="account">Account</option>
          <option value="chain">Chain</option>
          <option value="triage">Triage all flagged</option>
        </Select>
        {kind !== "triage" && (
          <Select
            disabled={result === "running"}
            aria-label="Target"
            value={target}
            onChange={(e) => {
              pick(e.target.value);
              set(null);
            }}
          >
            {(kind === "chain"
              ? chains
              : data.graph.nodes.map((n) => n.id)
            ).map((n) => (
              <option key={n}>{n}</option>
            ))}
          </Select>
        )}
        <p>
          Simulation reports use synthetic evidence. Review the findings before
          making a decision.
        </p>
        <button
          className="primary"
          disabled={result === "running"}
          onClick={async () => {
            set("running");
            try {
              set(
                await api.investigate({ target_type: kind, target_id: target }),
              );
            } catch {
              set("error");
            }
          }}
        >
          Run analysis <Activity />
        </button>
      </Tile>
      <Tile source={result?.report && "investigate"}>
        <h3>Case report</h3>
        {result?.report ? (
          <>
            {result.steps.map((s, i) => (
              <motion.div
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.35 * i }}
                key={i}
                className="hop"
              >
                <b>{s.tool}</b>
                <p>
                  {s.finding} · {s.impact}
                </p>
              </motion.div>
            ))}
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: 0.35 * result.steps.length }}
            >
              <Badge value={result.report.verdict} /> {result.report.risk_score}
              /100<p>{result.report.summary}</p>
              {result.report.evidence.map((v, i) => (
                <p key={i}>{v}</p>
              ))}
              <b>{result.report.next_action}</b>
            </motion.div>
          </>
        ) : (
          <p>
            {result === "running"
              ? "Checking transaction history…"
              : result === "error"
                ? "Unable to complete analysis."
                : "Select a target and run analysis to view the evidence."}
          </p>
        )}
      </Tile>
    </div>
  );
}
function Crypto({ data, id }) {
  const [copied, set] = useState(""),
    [error, fail] = useState(false);
  const { wallets, links } = data.crypto;
  return (
    <>
      <div className="grid three">
        {wallets.map((w) => (
          <Tile
            source="cryptoFlows"
            className={
              id.toLowerCase() === w.address.toLowerCase() ? "focus" : ""
            }
            key={w.address}
          >
            <small>{w.tags.join(" · ")}</small>
            <h3>Risk {w.risk_score}</h3>
            <svg viewBox="0 0 200 65" className="spark">
              <polyline
                fill="none"
                stroke="#ff7847"
                strokeWidth="3"
                points={w.activity
                  .map((v, i) =>
                    [
                      (i * 198) / Math.max(w.activity.length - 1, 1),
                      60 - (55 * v) / Math.max(1, ...w.activity),
                    ].join(","),
                  )
                  .join(" ")}
              />
            </svg>
            <code className="address">{w.address}</code>
            <button
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(w.address);
                  set(w.address);
                  fail(false);
                } catch {
                  fail(true);
                }
              }}
            >
              {copied === w.address ? <Check /> : <Copy />} Copy address
            </button>
          </Tile>
        ))}
      </div>
      {error && <p>Select the address to copy manually.</p>}
      {id.startsWith("0x") &&
        !wallets.some((w) => w.address.toLowerCase() === id.toLowerCase()) && (
          <p>Wallet not found.</p>
        )}
      <Tile source="cryptoFlows">
        <h3>Transfer links</h3>
        {links.map((l, i) => (
          <div key={i} className="line">
            {l.known ? (
              <>
                <code className="address">
                  {l.source} → {l.target}
                </code>
                <b>{rupees(l.amount)}</b>
              </>
            ) : (
              "Link not available"
            )}
          </div>
        ))}
      </Tile>
    </>
  );
}
function Lab({ data, saveReview }) {
  const records = data.lab.feedback_log,
    [note, edit] = useState(""),
    [id, pick] = useState(data.lab.cleared[0]?.account_id || first),
    [busy, set] = useState(false);
  async function save(action) {
    set(true);
    try {
      const body = { account_id: id, note, action };
      const row = await api.feedback(body);
      saveReview({ ...body, timestamp: new Date().toISOString(), ...row });
      edit("");
    } finally {
      set(false);
    }
  }
  return (
    <>
      <Tile source="falsePositives">
        <h3>High-volume accounts cleared</h3>
        <Table
          columns={["Account", "Bank", "Business", "Volume", "Reason"]}
          rows={data.lab.cleared.map((a) => [
            <Link to={path(a.account_id)}>{a.account_id}</Link>,
            a.bank,
            a.type,
            rupees(a.volume),
            a.reason_cleared,
          ])}
        />
      </Tile>
      <div className="grid split">
        <Tile source="graph">
          <h3>Record a review</h3>
          <Select
            aria-label="Review account"
            value={id}
            onChange={(e) => pick(e.target.value)}
          >
            {data.graph.nodes.map((n) => (
              <option key={n.id}>{n.id}</option>
            ))}
          </Select>
          <textarea
            value={note}
            onChange={(e) => edit(e.target.value)}
            placeholder="Explain your decision"
          />
          <div className="row">
            {["CLEAR", "CONFIRMED"].map((a) => (
              <button
                className="outline"
                key={a}
                disabled={busy || !note.trim()}
                onClick={() => save(a)}
              >
                {a === "CLEAR" ? "Mark legitimate" : "Confirm mule"}
              </button>
            ))}
          </div>
        </Tile>
        <Tile source={records.some((r) => r.demo) || "falsePositives"}>
          <h3>Feedback log</h3>
          {!records.length && <p>No reviews this session.</p>}
          {records.map((r, i) => (
            <div className="hop" key={i}>
              <code>
                {r.account_id} · {clock(r.timestamp)}
                {r.demo && " · Demo, not saved"}
              </code>
              <p>{r.note}</p>
              <Badge value={r.action} />
            </div>
          ))}
        </Tile>
      </div>
    </>
  );
}
function Performance({ data: { metrics: m } }) {
  const [threshold, set] = useState(80);
  const r = m.thresholds.reduce((a, b) =>
    Math.abs(b.threshold - threshold) < Math.abs(a.threshold - threshold)
      ? b
      : a,
  );
  return (
    <>
      <Stats
        source="metrics"
        values={[
          ["Precision", pct(r.precision)],
          ["Recall", pct(r.recall)],
          ["False positive rate", pct(r.fpr)],
        ]}
      />
      <div className="grid split">
        <Tile source="metrics">
          <h3>Risk threshold · {r.threshold}</h3>
          <input
            aria-label="Risk threshold"
            type="range"
            value={threshold}
            onChange={(e) => set(+e.target.value)}
          />
          <p>
            Move the slider to compare detection rates on labelled synthetic
            accounts with planted mule chains and legitimate hubs.
          </p>
        </Tile>
        <Tile source="metrics">
          <h3>Baseline confusion matrix</h3>
          <div className="matrix">
            {Object.entries(m.confusion).map(([k, v]) => (
              <div key={k}>
                {k.toUpperCase()} <b>{v}</b>
              </div>
            ))}
          </div>
        </Tile>
      </div>
      <Tile source="metrics">
        <h3>Bank benchmarks · baseline</h3>
        <Table
          columns={["Bank", "Precision", "Recall", "False positives"]}
          rows={m.per_bank.map((b) => [
            b.bank,
            pct(b.precision),
            pct(b.recall),
            pct(b.fpr),
          ])}
        />
      </Tile>
    </>
  );
}
const StableHome = React.memo(Home);
const stable = (Component) =>
  React.memo(
    Component,
    (a, b) => a.data === b.data && a.id === b.id && a.bank === b.bank,
  );
const screens = {
  "/command": Overview,
  "/live": Live,
  "/network": stable(Network),
  "/account": stable(Account),
  "/investigator": stable(Investigator),
  "/crypto": stable(Crypto),
  "/lab": stable(Lab),
  "/performance": stable(Performance),
};
function App() {
  const loc = useLocation(),
    go = useNavigate(),
    route = loc.pathname,
    Screen = screens[route],
    id = new URLSearchParams(loc.search).get("id") || first;
  const [seed] = useState(() => api.initialFeed());
  const [signals] = useState(() => seed.map((r) => r.alert).filter(Boolean));
  const [data, set] = useState(),
    [bank, filter] = useState(""),
    [query, type] = useState(""),
    [rows, append] = useState(seed),
    [count, increment] = useState(seed.length),
    [live, raise] = useState(signals.length),
    [speed, setSpeed] = useState(1),
    [paused, pause] = useState(false),
    [updates, add] = useState(signals);
  useEffect(() => {
    Promise.all([
      api.summary(),
      api.alerts(),
      api.graph(),
      api.cryptoFlows(),
      api.falsePositives(),
      api.metrics(),
    ])
      .then(([summary, alerts, graph, crypto, lab, metrics]) =>
        set({ summary, alerts, graph, crypto, lab, metrics }),
      )
      .catch(() => set(false));
  }, []);
  const [current, highlight] = useState("/command");
  const [account, selectAccount] = useState(first);
  const [wallet, selectWallet] = useState("");
  const [started, start] = useState(!!Screen);
  useEffect(() => {
    if (route === "/crypto") selectWallet(loc.search ? id : "");
    if ((route === "/account" || route === "/investigator") && loc.search)
      selectAccount(id);
    if (!data && Screen) return;
    const frame = requestAnimationFrame(() => {
      if (Screen) {
        start(true);
        document
          .getElementById(route.slice(1))
          ?.scrollIntoView({ block: "start" });
      } else if (loc.key !== "default") window.scrollTo({ top: 0 });
    });
    return () => cancelAnimationFrame(frame);
  }, [loc, !!data]);
  useEffect(() => {
    const sections = Array.from(document.querySelectorAll(".chapter"));
    const desk = document.querySelector(".desk");
    let frame;
    function refresh() {
      const h = window.innerHeight;
      if (desk.getBoundingClientRect().top < h * 0.72) start(true);
      let target = "/command";
      for (const el of sections)
        if (el.getBoundingClientRect().top < Math.min(h * 0.44, 420))
          target = "/" + el.id;
      if (window.scrollY + h >= document.documentElement.scrollHeight - 2)
        target = "/performance";
      highlight(target);
      const d = desk.getBoundingClientRect();
      desk.style.setProperty(
        "--progress",
        Math.min(1, Math.max(0, -d.top / (d.height - h))),
      );
    }
    function queue() {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(refresh);
    }
    refresh();
    window.addEventListener("scroll", queue, { passive: true });
    window.addEventListener("resize", queue);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", queue);
      window.removeEventListener("resize", queue);
    };
  }, [!!data]);
  useEffect(() => {
    document.title =
      (Screen ? routes[current] : "Cross-bank intelligence") + " · Chakravyuh";
    const a = document.querySelector(".tabs .active");
    if (a)
      a.parentElement.scrollTo({
        left: a.offsetLeft - (a.parentElement.clientWidth - a.offsetWidth) / 2,
        behavior: matchMedia("(prefers-reduced-motion:reduce)").matches
          ? "instant"
          : "smooth",
      });
  }, [current, !!Screen]);
  useEffect(() => {
    if (!started || paused) return;
    return api.stream((t) => {
      if (document.hidden) return;
      append((old) => [t, ...old].slice(0, 60));
      increment((n) => n + 1);
      if (t.alert) {
        add((old) => [t.alert, ...old].slice(0, 40));
        raise((n) => n + 1);
      }
    }, speed);
  }, [started, paused, speed]);
  const alerts = data
    ? [...updates, ...data.alerts].filter((a) => !bank || a.bank === bank)
    : [];
  function press(e) {
    const button = e.target.closest("button,a");
    if (!button || matchMedia("(prefers-reduced-motion: reduce)").matches)
      return;
    button.animate([{ scale: 1 }, { scale: 0.94 }, { scale: 1 }], {
      duration: 280,
    });
  }
  return (
    <div onPointerDown={press}>
      <div className="wrap">
        <StableHome />
      </div>
      <div className="wrap desk">
        <header>
          <Brand />
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const q = query.trim();
              if (q) {
                go(
                  /^0x/i.test(q)
                    ? "/crypto?id=" + encodeURIComponent(q.toLowerCase())
                    : path(q.toUpperCase()),
                );
                type("");
              }
            }}
          >
            <Search />
            <input
              aria-label="Find account or wallet"
              placeholder="Account ID or wallet"
              value={query}
              onChange={(e) => type(e.target.value)}
            />
          </form>
          <DemoStatus />
          <small>
            <i /> Synthetic simulation
          </small>
        </header>
        <div className="pin">
          <nav className="tabs" aria-label="Console sections">
            {Object.entries(routes).map(([url, name], index) => (
              <Link
                key={url}
                to={url}
                className={current === url ? "active" : ""}
                aria-current={current === url ? "location" : undefined}
              >
                {React.createElement(icons[index])}
                {name}
                {current === url && <motion.span layoutId="line" />}
              </Link>
            ))}
          </nav>
          <div className="readProgress" />
        </div>
        {Object.entries(screens).map(([url, View], index) => (
          <section className="chapter" key={url} id={url.slice(1)}>
            <div className="heading">
              <Title index={index} />
              {["/network", "/command", "/live"].includes(url) && (
                <Select
                  aria-label={routes[url] + " bank filter"}
                  value={bank}
                  onChange={(e) => filter(e.target.value)}
                >
                  <option value="">All banks</option>
                  {banks.map((b) => (
                    <option key={b}>{b}</option>
                  ))}
                </Select>
              )}
            </div>
            <div className="chapterBody">
              {data ? (
                <View
                  key={
                    url === "/account" || url === "/investigator"
                      ? account
                      : url
                  }
                  saveReview={(row) =>
                    set((prev) => ({
                      ...prev,
                      lab: {
                        ...prev.lab,
                        feedback_log: [row, ...prev.lab.feedback_log],
                      },
                    }))
                  }
                  {...{
                    data,
                    id: url === "/crypto" ? wallet : account,
                    bank,
                    filter,
                    alerts,
                    rows,
                    count,
                    live,
                    speed,
                    setSpeed,
                    paused,
                    pause,
                  }}
                />
              ) : (
                <p>
                  {data === false
                    ? "Could not load the dataset. Reload to retry."
                    : "Loading simulation…"}
                </p>
              )}
            </div>
          </section>
        ))}
        <footer>
          <Brand />
          <Link className="outline" to="/command">
            Back to overview ↑
          </Link>
        </footer>
      </div>
    </div>
  );
}
const Router = location.protocol === "file:" ? HashRouter : BrowserRouter;
createRoot(document.getElementById("root")).render(
  <Router future={{ v7_relativeSplatPath: true, v7_startTransition: true }}>
    <MotionConfig reducedMotion="user">
      <App />
    </MotionConfig>
  </Router>,
);
