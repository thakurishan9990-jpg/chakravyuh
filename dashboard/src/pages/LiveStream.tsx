import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { CaseNoteCard } from "../components/agent/CaseNoteCard";
import { PageHeader, SectionHeading } from "../components/layout/Shell";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/EmptyState";
import { Input } from "../components/ui/Input";
import { ScoreBar } from "../components/ui/ScoreBar";
import { Slider } from "../components/ui/Slider";
import { StatTile } from "../components/ui/StatTile";
import { TierPill, VerdictBadge } from "../components/ui/VerdictBadge";
import { useAccounts, useTransactions, useTriage } from "../hooks/useApi";
import { formatInt, formatScore, formatTime, truncate } from "../lib/format";
import { useAppStore } from "../lib/store";
import { tierFor } from "../lib/tier";

export function LiveStream() {
  const { data: transactions = [] } = useTransactions();
  const { data: accounts = [] } = useAccounts();

  const { threshold, speed, live, cursor, setThreshold, setSpeed, toggleLive, setCursor, advanceCursor, restart } =
    useAppStore();

  const [onlyFlagged, setOnlyFlagged] = useState(false);
  const [query, setQuery] = useState("");

  const tierByAccount = useMemo(() => {
    const m = new Map<string, string>();
    accounts.forEach((a) => m.set(a.account, tierFor(a.risk_score, threshold)));
    return m;
  }, [accounts, threshold]);

  useEffect(() => {
    if (!live || cursor >= transactions.length) return;
    const id = setTimeout(() => advanceCursor(transactions.length), 350);
    return () => clearTimeout(id);
  }, [live, cursor, transactions.length, advanceCursor]);

  const feedWindow = useMemo(() => {
    let w = transactions.slice(Math.max(0, cursor - 200), cursor);
    if (onlyFlagged) {
      w = w.filter((t) => (tierByAccount.get(t.sender) ?? "Safe") !== "Safe");
    }
    return w.slice(-22).reverse();
  }, [transactions, cursor, onlyFlagged, tierByAccount]);

  const alerts = useMemo(() => {
    let a = accounts
      .map((acc) => ({ ...acc, tier: tierFor(acc.risk_score, threshold) }))
      .filter((acc) => acc.tier !== "Safe")
      .sort((x, y) => y.risk_score - x.risk_score);
    if (query.trim()) {
      const q = query.trim().toLowerCase();
      a = a.filter((acc) => acc.account.toLowerCase().includes(q));
    }
    return a.slice(0, 10);
  }, [accounts, threshold, query]);

  const pct = transactions.length ? Math.min(cursor, transactions.length) / transactions.length * 100 : 0;

  return (
    <div>
      <PageHeader
        title="Live stream"
        subtitle="Replay the transaction stream and watch accounts cross the alert threshold in real time."
      />

      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,2.1fr)_minmax(320px,1fr)] gap-[20px]">
        <div>
          <Card padding="panel">
            <div className="flex items-center justify-between mb-4">
              <SectionHeading>Transaction stream</SectionHeading>
              <div className="flex items-center gap-2">
                <Button
                  variant={live ? "secondary" : "primary"}
                  size="sm"
                  onClick={() => toggleLive()}
                >
                  {live ? "Pause" : "Start"}
                </Button>
                <Button variant="secondary" size="sm" onClick={() => restart()}>
                  Restart
                </Button>
                {live && (
                  <span
                    className="w-2 h-2 rounded-full animate-pulse-dot"
                    style={{ background: "var(--color-yes)" }}
                  />
                )}
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-4">
              <Slider label="Speed (txns/tick)" value={speed} min={1} max={60} step={1} onChange={setSpeed} />
              <Slider
                label="Alert threshold"
                value={threshold}
                min={0.2}
                max={0.9}
                step={0.05}
                onChange={setThreshold}
                formatValue={(v) => v.toFixed(2)}
              />
            </div>

            <label className="flex items-center gap-2 text-[12.5px] text-text-secondary mb-3">
              <input
                type="checkbox"
                checked={onlyFlagged}
                onChange={(e) => setOnlyFlagged(e.target.checked)}
                className="accent-primary"
              />
              Show flagged transactions only
            </label>

            {feedWindow.length === 0 ? (
              <EmptyState>
                {cursor === 0 ? "Press Start to replay the stream" : "No flagged transactions in this window"}
              </EmptyState>
            ) : (
              <div className="border border-border-faint rounded-[10px] divide-y divide-border-faint max-h-[460px] overflow-auto">
                {feedWindow.map((t, i) => {
                  const tier = tierByAccount.get(t.sender) ?? "Safe";
                  return (
                    <div
                      key={t.id}
                      className="grid grid-cols-[100px_1fr_1fr_90px_auto] gap-3 items-center px-3 py-2 text-[12px] animate-feed-row-in min-w-[520px]"
                      style={{ animationDelay: `${i * 20}ms` }}
                    >
                      <span className="font-data text-text-muted">{formatTime(t.timestamp)}</span>
                      <span className="font-data text-text truncate">{truncate(t.sender, 20)}</span>
                      <span className="font-data text-text-secondary truncate">
                        {truncate(t.receiver, 20)}
                      </span>
                      <span className="font-data text-right">{t.amount.toLocaleString("en-IN")}</span>
                      <TierPill tier={tier as "High risk" | "Review" | "Safe"} />
                    </div>
                  );
                })}
              </div>
            )}

            <div className="mt-3">
              <div className="h-[3px] rounded-full bg-border-faint overflow-hidden">
                <div
                  className="h-full bg-primary transition-[width] duration-300 ease-out"
                  style={{ width: `${pct}%` }}
                />
              </div>
              <div
                className="font-data text-[11.5px] text-text-muted mt-1.5 cursor-pointer"
                onClick={() => setCursor(0)}
              >
                {formatInt(Math.min(cursor, transactions.length))} / {formatInt(transactions.length)} transactions
                replayed
              </div>
            </div>
          </Card>
        </div>

        <div>
          <Card padding="panel">
            <SectionHeading>Verdict triage queue</SectionHeading>
            <Input
              placeholder="Filter by VPA…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="mb-3"
            />
            {alerts.length === 0 ? (
              <EmptyState dense>No matching alerts</EmptyState>
            ) : (
              <div className="flex flex-col gap-2 max-h-[520px] overflow-y-auto">
                {alerts.map((a) => (
                  <Link
                    to={`/evidence?account=${encodeURIComponent(a.account)}`}
                    key={a.account}
                    className="block"
                  >
                    <Card padding="metric" hoverable>
                      <div className="flex items-center justify-between gap-2">
                        <div className="min-w-0">
                          <div className="font-data text-[13px] text-text truncate">
                            {truncate(a.account, 26)}
                          </div>
                          <TierPill tier={a.tier as "High risk" | "Review" | "Safe"} />
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <span className="font-data text-[16px] font-semibold text-text">
                            {formatScore(a.risk_score)}
                          </span>
                          <VerdictBadge verdict={a.verdict} />
                        </div>
                      </div>
                      <div className="mt-2">
                        <ScoreBar score={a.risk_score} tier={a.tier as "High risk" | "Review" | "Safe"} />
                      </div>
                    </Card>
                  </Link>
                ))}
              </div>
            )}
          </Card>
        </div>
      </div>

      <div className="mt-[20px]">
        <TriagePanel />
      </div>
    </div>
  );
}

function TriagePanel() {
  const triageMut = useTriage();
  const notes = triageMut.data?.notes ?? [];

  const summary = useMemo(() => {
    const s = { escalate: 0, needs_more_data: 0, dismiss: 0, fallback: 0 };
    notes.forEach((n) => {
      if (n.recommendation in s) s[n.recommendation as "escalate" | "needs_more_data" | "dismiss"] += 1;
      if (n.source !== "model") s.fallback += 1;
    });
    return s;
  }, [notes]);

  return (
    <Card padding="panel">
      <div className="flex items-center justify-between gap-3 flex-wrap mb-1">
        <SectionHeading>Triage queue</SectionHeading>
        <Button
          variant="primary"
          size="sm"
          onClick={() => triageMut.mutate({ verdict: "MAYBE" })}
          disabled={triageMut.isPending}
        >
          {triageMut.isPending ? "Investigating…" : "Run triage"}
        </Button>
      </div>
      <p className="text-[12px] text-text-muted mb-4 max-w-[640px]">
        The agent reads accounts sitting in MAYBE — the detector isn't confident either way — and
        writes a case note for each so an analyst has somewhere to start. It ranks; it does not
        decide, and it never changes a risk score.
      </p>

      {triageMut.isPending && (
        <EmptyState dense>Reading transaction history for the queue — this can take a moment…</EmptyState>
      )}
      {triageMut.isError && !triageMut.isPending && (
        <p className="text-[12.5px] text-yes mb-3">
          Triage failed: {(triageMut.error as Error).message}
        </p>
      )}

      {!triageMut.isPending && notes.length > 0 && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-4">
            <StatTile label="Escalate" value={summary.escalate} accent="var(--color-yes)" />
            <StatTile label="Needs more data" value={summary.needs_more_data} accent="var(--color-maybe)" />
            <StatTile label="Dismiss" value={summary.dismiss} accent="var(--color-no)" />
          </div>
          {summary.fallback > 0 && (
            <p className="text-[12px] text-maybe mb-3">
              {summary.fallback} of {notes.length} note(s) came from the deterministic fallback, not
              the model. Set GEMINI_API_KEY on the backend to enable model reasoning.
            </p>
          )}
          <div className="flex flex-col gap-2">
            {notes.map((n) => (
              <CaseNoteCard key={n.account} note={n} />
            ))}
          </div>
        </>
      )}

      {!triageMut.isPending && notes.length === 0 && !triageMut.isError && (
        <EmptyState dense>Run triage to generate case notes for the MAYBE queue.</EmptyState>
      )}
    </Card>
  );
}
