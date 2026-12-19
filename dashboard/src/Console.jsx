import React, { useState, useRef, useEffect, useMemo } from "react";
import { Link } from "react-router-dom";
import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowUpRight,
  ArrowRight,
  ChevronRight,
  ChevronLeft,
  Pause,
  Play,
  Activity,
  Box,
  Radio,
  ShieldAlert,
  Landmark,
  ScanSearch,
  Workflow,
  BrainCircuit,
  Wallet,
  ChartNoAxesCombined,
  Layers,
  Orbit,
  AudioLines,
  ScanLine,
  ChartPie,
  GitBranch,
  Users,
  Filter,
} from "lucide-react";
import { banks } from "./api/client";
import { rupees, ago } from "./lib/format";
import { DemoTag, useDemo } from "./Demo";
import "./console.css";
export const icons = [
  Layers,
  AudioLines,
  Orbit,
  ScanSearch,
  BrainCircuit,
  Wallet,
  ShieldAlert,
  ChartNoAxesCombined,
];
const titles = [
  ["Network", "overview"],
  ["Live", "feed"],
  ["Transfer", "network"],
  ["Account", "evidence"],
  ["Case", "investigator"],
  ["Crypto", "bridge"],
  ["Review", "lab"],
  ["Model", "performance"],
];
const path = (id) => "/account?id=" + encodeURIComponent(id);
const clock = (t) => new Date(t).toLocaleTimeString("en-GB");
const short = (s) => s.replace(" Bank", "");
export function Title({ index }) {
  const [a, b] = titles[index];
  return (
    <div className="deskTitle" key={index}>
      <h2>
        {a} <em>{b}</em>
      </h2>
    </div>
  );
}
function Count({ value }) {
  const span = useRef(),
    previous = useRef(0),
    reduce = useReducedMotion();
  useEffect(() => {
    const start = performance.now(),
      from = previous.current;
    let raf;
    function frame(now) {
      const t = reduce ? 1 : Math.min(1, (now - start) / 470);
      previous.current = Math.round(from + (value - from) * (1 - (1 - t) ** 3));
      span.current.textContent = previous.current.toLocaleString("en-IN");
      if (t < 1) raf = requestAnimationFrame(frame);
    }
    raf = requestAnimationFrame(frame);
    return () => cancelAnimationFrame(raf);
  }, [value, reduce]);
  return <span ref={span}>{value}</span>;
}
function Panel({ children, kind = "", source }) {
  const demo = useDemo(source);
  return (
    <motion.section
      initial={{ opacity: 0.45, y: 18, rotateX: 6 }}
      whileInView={{ opacity: 1, y: 0, rotateX: 0 }}
      viewport={{ once: true, margin: "240px 0px" }}
      transition={{ duration: 0.52 }}
      className={"panel3 " + kind + (demo ? " demoPanel" : "")}
    >
      <DemoTag show={demo} />
      {children}
    </motion.section>
  );
}
function Metrics({ s, live }) {
  const demo = { summary: useDemo("summary"), feed: useDemo("feed") };
  const cards = [
    ["Accounts", s.accounts_monitored, Users, "/account", "summary"],
    ["Banks", s.banks_connected, Landmark, "/network", "summary"],
    ["Mule chains", s.active_mule_chains, GitBranch, "/network", "summary"],
    ["Stream alerts", live, Radio, "/live", "feed"],
    [
      "False positives",
      (s.false_positive_rate * 100).toFixed(1) + "%",
      ChartPie,
      "/performance",
      "summary",
    ],
  ];
  return (
    <div className="metrics">
      {cards.map(([label, value, Icon, url, source], i) => (
        <Link
          key={label}
          to={url}
          className={demo[source] ? "demoPanel" : ""}
          style={{ "--delay": i * 65 + "ms" }}
        >
          <DemoTag show={demo[source]} />
          <div>
            <small>{label}</small>
            <strong>
              {typeof value === "number" ? <Count value={value} /> : value}
            </strong>
          </div>
          <div className="chip">
            <Icon />
          </div>
        </Link>
      ))}
    </div>
  );
}
const pos = [
  [112, 182],
  [309, 88],
  [561, 112],
  [644, 259],
  [348, 292],
];
function BankScene({ flows, bank, filter, paused }) {
  const [inspect, set] = useState(0),
    [angle, rotate] = useState(0);
  const visible = flows.filter(
    (f) => !bank || f.from_bank === bank || f.to_bank === bank,
  );
  const focus = visible[inspect % visible.length];
  const total = visible.reduce((v, f) => v + f.amount, 0);
  const max = Math.max(...flows.map((f) => f.amount), 1);
  const get = (i) => {
    const [x, y] = pos[i],
      a = (angle * Math.PI) / 180;
    return [
      385 + (x - 385) * Math.cos(a) - (y - 190) * 2 * Math.sin(a),
      190 + (x - 385) * 0.5 * Math.sin(a) + (y - 190) * Math.cos(a),
    ];
  };
  return (
    <Panel kind="bankScene" source="summary">
      <div className="rail3">
        <div>
          <small>Cross-bank volume</small>
          <h3>{rupees(total)}</h3>
        </div>
        <Link className="jump" to="/network">
          Explore in 3D <ArrowUpRight />
        </Link>
      </div>
      <div className="mapScroll">
        <svg
          className="city"
          viewBox="0 0 780 369"
          role="group"
          aria-label="Transfer volume between five banks"
        >
          <defs>
            <linearGradient id="face">
              <stop stopColor="#3d2e27" />
              <stop offset=".49" stopColor="#995337" />
              <stop offset=".5" stopColor="#43261b" />
              <stop offset="1" stopColor="#19191c" />
            </linearGradient>
            <linearGradient id="copper" x2="1" y2="1">
              <stop stopColor="#ffdbac" />
              <stop offset=".39" stopColor="#ff8650" />
              <stop offset="1" stopColor="#bc350b" />
            </linearGradient>
            <pattern
              id="iso"
              width="84"
              height="40"
              patternUnits="userSpaceOnUse"
            >
              <path
                d="M0 20 42 0 84 20 42 40Z"
                fill="none"
                stroke="#ffa977"
                strokeOpacity=".12"
              />
              <circle cx="42" cy="0" r="1.5" fill="#cd876c" />
            </pattern>
            <radialGradient id="pool">
              <stop stopColor="#fe5817" stopOpacity=".42" />
              <stop offset="1" stopColor="#f94b00" stopOpacity="0" />
            </radialGradient>
          </defs>
          <rect width="780" height="369" fill="url(#iso)" />
          {flows.map((f, i) => {
            const u = banks.indexOf(f.from_bank),
              v = banks.indexOf(f.to_bank);
            if (u < 0 || v < 0) return null;
            const [x, y] = get(u),
              [a, b] = get(v);
            const d =
              "M" +
              x +
              " " +
              (y - 15) +
              " Q" +
              (x + a) / 2 +
              " " +
              (Math.min(y, b) - 94) +
              " " +
              a +
              " " +
              (b - 15);
            const hot = f === focus,
              lit = visible.includes(f);
            return (
              <g
                key={i}
                opacity={lit ? 1 : 0.14}
                className="arc"
                onClick={() => {
                  if (lit) set(visible.indexOf(f));
                }}
              >
                <path d={d} stroke="transparent" strokeWidth="22" />
                <path
                  d={d}
                  stroke={hot ? "#ff783a" : "#cc7451"}
                  strokeWidth={hot ? 3 : 1.5}
                />
                <path
                  className={paused ? "" : "dash"}
                  d={d}
                  stroke="#ffedc4"
                  strokeWidth={hot ? 5 : 2}
                  strokeLinecap="round"
                  strokeDasharray="3 44"
                />
              </g>
            );
          })}
          {banks.map((name, i) => {
            const [x, y] = get(i),
              sum = flows
                .filter((f) => f.from_bank === name)
                .reduce((a, f) => a + f.amount, 0);
            const levels = 2 + Math.round((5 * sum) / max),
              top = levels * 7;
            const selected = bank === name,
              lit =
                !bank ||
                selected ||
                visible.some((f) => [f.from_bank, f.to_bank].includes(name));
            function toggle() {
              filter(selected ? "" : name);
              set(0);
            }
            return (
              <g
                key={name}
                transform={"translate(" + x + " " + y + ")"}
                opacity={lit ? 1 : 0.45}
                tabIndex="0"
                role="button"
                aria-label={"Filter " + name}
                aria-pressed={selected}
                onClick={toggle}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    toggle();
                  }
                }}
                className="tower"
              >
                <title>
                  {name} · {rupees(sum)} sent
                </title>
                <ellipse rx="116" ry="48" fill="url(#pool)" />
                <g className="slabs">
                  {Array.from({ length: levels }, (_, j) => (
                    <g key={j} transform={"translate(0 " + -7 * j + ")"}>
                      <path
                        d="M-50 0 0 23 50 0V7L0 31 -50 7Z"
                        fill="url(#face)"
                        stroke="#e17c4977"
                      />
                      <path
                        d="M-50 0 0 -23 50 0 0 23Z"
                        fill={j === levels - 1 ? "url(#copper)" : "#4b3128"}
                        stroke={j === levels - 1 ? "#ffcf9c" : "#ff7c3e"}
                      />
                    </g>
                  ))}
                  <path
                    d="M-17 0 0 -8 17 0 0 8Z M-9 0 0 4 9 0 0 -4Z"
                    fill="#5f2413"
                    fillRule="evenodd"
                    transform={"translate(0 " + (7 - top) + ")"}
                  />
                </g>
                <rect
                  x="-74"
                  y="36"
                  width="148"
                  height="30"
                  rx="8"
                  fill={selected ? "#ff7540" : "#171515"}
                  stroke="#87543e"
                />
                <text
                  textAnchor="middle"
                  y="56"
                  fill={selected ? "#1d100a" : "#f7e5d5"}
                  fontSize="16"
                >
                  {short(name)}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
      <div className="rail3 flowFoot">
        {focus ? (
          <>
            <div>
              <small>
                Route {(inspect % visible.length) + 1} / {visible.length}
              </small>
              <div>
                {short(focus.from_bank)} → {short(focus.to_bank)}
              </div>
            </div>
            <code>{rupees(focus.amount)}</code>
            <div className="pair">
              <button
                aria-label="Previous transfer route"
                onClick={() =>
                  set((inspect + visible.length - 1) % visible.length)
                }
              >
                <ChevronLeft />
              </button>
              <button
                aria-label="Next transfer route"
                onClick={() => set((inspect + 1) % visible.length)}
              >
                <ChevronRight />
              </button>
            </div>
          </>
        ) : (
          <p>No routes in this view.</p>
        )}
      </div>
      <div className="rail3 mapHelp">
        <span>Tap a bank to filter</span>
        <label>
          Orbit{" "}
          <input
            type="range"
            value={angle}
            min="-12"
            max="12"
            onChange={(e) => rotate(+e.target.value)}
          />
        </label>
      </div>
    </Panel>
  );
}
function Alerts({ alerts, paused }) {
  const [mode, pick] = useState("All");
  const items = alerts.filter(
    (a) => mode === "All" || a.verdict === mode.toUpperCase(),
  );
  return (
    <Panel kind="inbox" source={items.slice(0, 5).some((a) => a.demo)}>
      <div className="rail3">
        <h3>Alert queue</h3>
        <small>
          <i />
          {paused ? "Paused" : "Live"}
        </small>
      </div>
      <div className="seg">
        {["All", "Confirmed", "Review"].map((s) => (
          <button key={s} aria-pressed={mode === s} onClick={() => pick(s)}>
            {s}
          </button>
        ))}
      </div>
      <div className="alertRows">
        {items.slice(0, 5).map((a) => (
          <Link key={a.id} to={path(a.account_id)}>
            <span
              className={"riskRing " + a.verdict}
              style={{ "--fill": a.risk_score + "%" }}
            >
              <b>{a.risk_score}</b>
            </span>
            <div>
              <code>{a.account_id}</code>
              <span>
                {short(a.bank)} ·{" "}
                {a.top_reason.toLowerCase().replaceAll("_", " ")}
              </span>
            </div>
            <time>{ago(a.timestamp)}</time>
            <ChevronRight />
          </Link>
        ))}
        {!items.length && <p>No matching alerts.</p>}
      </div>
      <Link to="/live" className="jump">
        Watch transfers <ArrowRight />
      </Link>
    </Panel>
  );
}
export function Overview({
  data: { summary: s },
  alerts,
  paused,
  live,
  bank,
  filter,
}) {
  return (
    <>
      <Metrics s={s} live={live} />
      <div className="board">
        <BankScene flows={s.bank_flows} {...{ bank, filter, paused }} />
        <Alerts {...{ alerts, paused }} />
      </div>
      <div className="board">
        <Panel source="summary">
          <div className="rail3">
            <h3>Risk distribution</h3>
            <small>All accounts</small>
          </div>
          <div className="bars">
            {s.risk_distribution.map((b) => (
              <div key={b.bucket}>
                <strong>{b.count}</strong>
                <motion.div
                  initial={{ height: 0 }}
                  whileInView={{
                    height:
                      (140 * b.count) /
                        Math.max(
                          1,
                          ...s.risk_distribution.map((r) => r.count),
                        ) +
                      3,
                  }}
                  transition={{ duration: 0.85 }}
                />
                <code>{b.bucket}</code>
              </div>
            ))}
          </div>
        </Panel>
        <Panel source="summary">
          <div className="rail3">
            <h3>Transfer routes</h3>
            <Workflow />
          </div>
          {s.bank_flows
            .filter((f) => !bank || [f.from_bank, f.to_bank].includes(bank))
            .map((f, i) => (
              <div className="line" key={i}>
                <span>
                  {short(f.from_bank)} → {short(f.to_bank)}
                </span>
                <code>{rupees(f.amount)}</code>
              </div>
            ))}
        </Panel>
      </div>
    </>
  );
}
function Pulse({ rows, select, selected, paused }) {
  const series = rows.slice(0, 36).reverse(),
    max = Math.max(1, ...series.map((t) => t.amount));
  const pts = series.map((t, i) => [
    44 + (36 - series.length + i) * 18,
    160 - 120 * Math.sqrt(t.amount / max),
  ]);
  const curve = pts
    .map(([x, y], i) =>
      i
        ? " C" +
          (x - 10) +
          " " +
          pts[i - 1][1] +
          " " +
          (x - 8) +
          " " +
          y +
          " " +
          x +
          " " +
          y
        : "M" + x + " " + y,
    )
    .join("");
  return (
    <div className="wave">
      <svg
        viewBox="0 0 780 260"
        role="group"
        aria-label="Last 36 matching transfers by amount, square root scale"
      >
        <defs>
          <linearGradient id="pulse" x1="0" x2="0" y1="0" y2="1">
            <stop stopColor="#ff6935" stopOpacity=".8" />
            <stop offset="1" stopColor="#36160c" stopOpacity=".12" />
          </linearGradient>
        </defs>
        {Array.from({ length: 19 }, (_, i) => (
          <path
            key={i}
            d={"M" + (44 + i * 36) + " 186l58 -47"}
            stroke="#ffffff20"
          />
        ))}
        {Array.from({ length: 8 }, (_, i) => (
          <path
            key={i}
            d={"M" + (44 + i * 8) + " " + (186 - i * 6.5) + "h648"}
            stroke="#ffffff20"
          />
        ))}
        {pts.length > 1 &&
          Array.from({ length: 19 }, (_, i) => (
            <path
              key={i}
              transform={
                "translate(" + (18 - i) * 3 + " " + (i * 2.5 - 20) + ")"
              }
              d={curve + " L" + pts.at(-1)[0] + " 161 H" + pts[0][0] + "Z"}
              fill={i === 18 ? "url(#pulse)" : "#2d130914"}
              stroke={i === 18 ? "#ffb16f" : "#ff6a27"}
              strokeOpacity={0.16 + i * 0.043}
              strokeWidth={i === 18 ? 2.5 : 1}
            />
          ))}
        {pts.map(([x, y], i) => {
          const t = series[i],
            active = t.id === selected?.id;
          return (
            <g
              className="spike"
              key={t.id}
              onClick={() => select(t)}
              tabIndex={0}
              role="button"
              aria-label={"Inspect " + t.id + " " + rupees(t.amount)}
              onKeyDown={(e) => {
                if (e.key === "Enter") select(t);
              }}
            >
              <title>
                {clock(t.timestamp)} · {rupees(t.amount)}
              </title>
              <rect
                x={x - 9}
                y={y + 9}
                width="18"
                height={184 - y}
                fill="transparent"
              />
              {active && (
                <path
                  d={"M" + x + " " + (y + 26) + "V196"}
                  stroke="#fff"
                  strokeDasharray="4 4"
                />
              )}
              <circle
                cx={x}
                cy={y + 25}
                r={active ? 7 : t.suspicious ? 5 : 3}
                fill={active ? "white" : t.suspicious ? "#ff6242" : "#ffd2a7"}
                stroke="#412012"
              />
              {t.suspicious && (
                <circle
                  cx={x}
                  cy={y + 25}
                  r="10"
                  stroke="#ff774c"
                  fill="none"
                />
              )}
            </g>
          );
        })}
        <text x="44" y="225">
          {series.length ? clock(series[0].timestamp) : "Waiting"}
        </text>
        <text x="680" textAnchor="end" y="225">
          {paused ? "Paused" : "Latest"}
        </text>
      </svg>
      {!series.length && <p>Waiting for a matching transfer…</p>}
    </div>
  );
}
export function Live({
  rows,
  count,
  live,
  speed,
  setSpeed,
  bank,
  paused,
  pause,
}) {
  const [mode, pick] = useState("All"),
    [selected, set] = useState(null);
  const filtered = rows.filter(
    (t) =>
      (!bank || [t.from_bank, t.to_bank].includes(bank)) &&
      (mode === "All" || (mode === "Flagged") === t.suspicious),
  );
  const t =
    filtered.find((r) => r.id === selected?.id) ||
    filtered.find((r) => r.suspicious) ||
    filtered[0];
  function inspect(r) {
    set(r);
    pause(true);
  }
  const demo = filtered.slice(0, 36).some((r) => r.demo);
  const volume = filtered.slice(0, 36).reduce((n, r) => n + r.amount, 0);
  return (
    <>
      <div className="board">
        <Panel kind="pulsePanel" source={demo}>
          <div className="rail3">
            <small>
              <i />
              {paused ? "Paused" : "Streaming"} · Last{" "}
              {Math.min(36, filtered.length)} matching transfers
            </small>
            <div className="row">
              <div className="seg">
                {[1, 5, 20].map((x) => (
                  <button
                    key={x}
                    aria-pressed={x === speed}
                    onClick={() => setSpeed(x)}
                  >
                    {x}×
                  </button>
                ))}
              </div>
              <button
                className="playBtn"
                onClick={() => {
                  set(null);
                  pause(!paused);
                }}
              >
                {paused ? <Play /> : <Pause />}
                {paused ? "Resume" : "Pause"}
              </button>
            </div>
          </div>
          <div className="volume">{rupees(volume)}</div>
          <Pulse
            rows={filtered}
            select={inspect}
            selected={t}
            paused={paused}
          />
          <div className="rail3 waveFooter">
            <div>
              <small>Session transfers</small>
              <b>{count.toLocaleString("en-IN")}</b>
            </div>
            <div>
              <small>Alerts raised</small>
              <b>{live.toLocaleString("en-IN")}</b>
            </div>
            <div>
              <small>Highest shown</small>
              <b>
                {rupees(
                  Math.max(0, ...filtered.slice(0, 36).map((r) => r.amount)),
                )}
              </b>
            </div>
          </div>
        </Panel>
        <Panel kind="inspect3" source={!!t?.demo}>
          <div className="rail3">
            <h3>Transfer detail</h3>
            <ScanLine />
          </div>
          {t ? (
            <div key={t.id} className="reveal3">
              <div className="rail3">
                <small>
                  {t.id} · {clock(t.timestamp)}
                </small>
                <span
                  className={"badge " + (t.suspicious ? "CONFIRMED" : "CLEAR")}
                >
                  {t.suspicious ? "Flagged" : "Normal"}
                </span>
              </div>
              <strong>{rupees(t.amount)}</strong>
              <div className="journey">
                {["from", "to"].map((k) => (
                  <Link key={k} to={path(t[k + "_account"])}>
                    <Landmark />
                    <div>
                      {t[k + "_bank"]}
                      <code>{t[k + "_account"]}</code>
                    </div>
                    <ArrowUpRight />
                  </Link>
                ))}
              </div>
              <p>
                {t.alert?.message || "No risk flag on this simulated transfer."}
              </p>
              <Link className="primary" to={path(t.from_account)}>
                Inspect sender <ArrowUpRight />
              </Link>
            </div>
          ) : (
            <p>No matching transfers yet.</p>
          )}
        </Panel>
      </div>
      <Panel source={filtered.slice(0, 6).some((r) => r.demo)}>
        <div className="rail3">
          <div>
            <h3>Transfer stream</h3>
            <small>Select a row to pause and inspect</small>
          </div>
          <div className="seg">
            {["All", "Flagged", "Normal"].map((s) => (
              <button
                key={s}
                onClick={() => {
                  pick(s);
                  set(null);
                }}
                aria-pressed={mode === s}
              >
                {s}
              </button>
            ))}
          </div>
        </div>
        <div className="scroll">
          <table className={"tx " + (speed > 5 ? "fast" : "")}>
            <thead>
              <tr>
                {["Time", "Sender", "Receiver", "Amount", "Signal", ""].map(
                  (c) => (
                    <th key={c}>{c}</th>
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {filtered.slice(0, 6).map((r) => (
                <tr
                  key={r.id}
                  className={
                    (r.suspicious ? "flagged " : "") +
                    (r.id === t?.id ? "picked" : "")
                  }
                  onClick={() => inspect(r)}
                >
                  <td>{clock(r.timestamp)}</td>
                  {["from", "to"].map((k) => (
                    <td key={k}>
                      {short(r[k + "_bank"])}
                      <code>{r[k + "_account"]}</code>
                    </td>
                  ))}
                  <td>{rupees(r.amount)}</td>
                  <td>
                    <span
                      className={
                        "badge " + (r.suspicious ? "CONFIRMED" : "CLEAR")
                      }
                    >
                      {r.suspicious ? "Flagged" : "Normal"}
                    </span>
                  </td>
                  <td>
                    <button aria-label={"Inspect " + r.id}>
                      <ChevronRight />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!filtered.length && (
          <p>No matching transfers in the last 60 events.</p>
        )}
      </Panel>
    </>
  );
}
