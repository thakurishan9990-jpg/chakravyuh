import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CaseNoteCard } from "../components/agent/CaseNoteCard";
import { GeoScatter } from "../components/charts/GeoScatter";
import { NetworkGraph } from "../components/charts/NetworkGraph";
import { PageHeader, SectionHeading } from "../components/layout/Shell";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/EmptyState";
import { Input } from "../components/ui/Input";
import { ScoreBar } from "../components/ui/ScoreBar";
import { ReputationPill, TierPill, VerdictBadge } from "../components/ui/VerdictBadge";
import { useAccounts, useInvestigate, useTransactions } from "../hooks/useApi";
import { api } from "../lib/api";
import { colorForTier } from "../lib/colors";
import { formatPct, formatScore, truncate } from "../lib/format";
import { useAppStore } from "../lib/store";
import { tierFor } from "../lib/tier";
import type { CaseNote, VpaReputation } from "../lib/types";

export function Evidence() {
  const [params, setParams] = useSearchParams();
  const threshold = useAppStore((s) => s.threshold);
  const { data: accounts = [] } = useAccounts();
  const { data: transactions = [] } = useTransactions();

  const tiered = useMemo(
    () => accounts.map((a) => ({ ...a, tier: tierFor(a.risk_score, threshold) })).sort((x, y) => y.risk_score - x.risk_score),
    [accounts, threshold],
  );

  const [query, setQuery] = useState("");
  const filtered = useMemo(() => {
    if (!query.trim()) return tiered;
    const q = query.trim().toLowerCase();
    return tiered.filter((a) => a.account.toLowerCase().includes(q));
  }, [tiered, query]);

  const selectedAccount = params.get("account") || filtered.find((a) => a.tier !== "Safe")?.account || tiered[0]?.account;
  const selected = tiered.find((a) => a.account === selectedAccount);

  const [notes, setNotes] = useState<Record<string, CaseNote>>({});
  const investigateMut = useInvestigate();
  const currentNote = selectedAccount ? notes[selectedAccount] : undefined;

  const runInvestigate = () => {
    if (!selectedAccount) return;
    investigateMut.mutate(selectedAccount, {
      onSuccess: (note) => setNotes((prev) => ({ ...prev, [selectedAccount]: note })),
    });
  };

  const accountTxns = useMemo(
    () => transactions.filter((t) => t.sender === selectedAccount || t.receiver === selectedAccount),
    [transactions, selectedAccount],
  );

  const graphLinks = useMemo(() => {
    const sample = accountTxns.length > 150 ? accountTxns.slice(0, 150) : accountTxns;
    return sample.map((t) => ({
      source: t.sender,
      target: t.receiver,
      kind: (t.sender === selectedAccount ? "out" : "in") as "in" | "out",
    }));
  }, [accountTxns, selectedAccount]);

  const geoTrail = useMemo(() => {
    const withGeo = accountTxns
      .filter((t) => t.sender === selectedAccount && t.lat != null && t.lon != null)
      .sort((a, b) => a.timestamp.localeCompare(b.timestamp));
    return withGeo.map((t) => ({ lat: t.lat as number, lon: t.lon as number }));
  }, [accountTxns, selectedAccount]);

  const geoPoints = useMemo(() => {
    const byCity = new Map<string, { lat: number; lon: number; count: number }>();
    accountTxns.forEach((t) => {
      if (t.lat == null || t.lon == null || !t.city) return;
      const cur = byCity.get(t.city) ?? { lat: t.lat, lon: t.lon, count: 0 };
      cur.count += 1;
      byCity.set(t.city, cur);
    });
    return Array.from(byCity.entries()).map(([city, v]) => ({
      city,
      lat: v.lat,
      lon: v.lon,
      count: v.count,
      riskAvg: selected?.risk_score ?? 0,
    }));
  }, [accountTxns, selected]);

  return (
    <div>
      <PageHeader
        title="Evidence & analysis"
        subtitle="Every alert traces to a stated rule. Full breakdown of why an account was flagged."
        gradient="evidence"
      />

      <div className="grid grid-cols-1 lg:grid-cols-[minmax(280px,1fr)_minmax(0,2.8fr)] gap-[20px]">
        <Card padding="panel" className="h-fit">
          <SectionHeading>Accounts</SectionHeading>
          <Input placeholder="Filter by VPA…" value={query} onChange={(e) => setQuery(e.target.value)} className="mb-3" />
          <div className="flex flex-col gap-1.5 max-h-[560px] overflow-y-auto">
            {filtered.slice(0, 60).map((a) => (
              <button
                key={a.account}
                onClick={() => setParams({ account: a.account })}
                className={`text-left rounded-[10px] px-3 py-2.5 border transition-colors ${
                  a.account === selectedAccount
                    ? "bg-primary-tint border-primary-border"
                    : "border-transparent hover:bg-secondary"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-data text-[12.5px] text-text truncate">
                    {truncate(a.account, 22)}
                  </span>
                  <span className="font-data text-[12.5px] font-medium text-text-secondary">
                    {formatScore(a.risk_score)}
                  </span>
                </div>
                <div className="mt-1">
                  <TierPill tier={a.tier as "High risk" | "Review" | "Safe"} />
                </div>
              </button>
            ))}
          </div>
        </Card>

        <div className="flex flex-col gap-[16px]">
          {selected ? (
            <>
              <Card padding="panel" className="panel-gradient">
                <div className="flex items-start justify-between gap-3 flex-wrap">
                  <div>
                    <div className="font-data text-[18px] sm:text-[20px] font-bold text-text break-all">
                      {selected.account}
                    </div>
                    <div className="mt-2 flex items-center gap-2 flex-wrap">
                      <TierPill tier={selected.tier as "High risk" | "Review" | "Safe"} />
                      <VerdictBadge verdict={selected.verdict} />
                      <span className="text-[12px] text-text-muted font-medium">
                        {formatPct(selected.confidence)} confidence
                      </span>
                    </div>
                  </div>
                  <div className="font-data text-[clamp(32px,5vw,48px)] font-black text-text leading-none">
                    {formatScore(selected.risk_score)}
                  </div>
                </div>
                <div className="mt-4">
                  <ScoreBar score={selected.risk_score} tier={selected.tier as "High risk" | "Review" | "Safe"} />
                </div>

                <div className="mt-6">
                  <div className="text-[11.5px] font-bold uppercase tracking-[0.12em] text-text-muted mb-3">
                    Evidence
                  </div>
                  {selected.reasons.length === 0 ? (
                    <p className="text-[13px] text-text-secondary">
                      Ranked by anomaly model; no rule fired.
                    </p>
                  ) : (
                    <ul className="flex flex-col gap-2">
                      {selected.reasons.map((r, i) => (
                        <li
                          key={i}
                          className="signal-chip flex items-start gap-2.5 px-4 py-3 text-[13.5px] font-medium text-text"
                        >
                          <span
                            className="mt-[3px] w-[7px] h-[7px] rounded-full shrink-0"
                            style={{ background: colorForTier(selected.tier as "High risk" | "Review" | "Safe").text }}
                          />
                          {r}
                        </li>
                      ))}
                    </ul>
                  )}
                  <div className="font-data text-[11.5px] text-text-muted mt-4 pt-4 border-t border-border-faint">
                    rate {formatPct(selected.dominant_payout_ratio)} · consistency{" "}
                    {formatPct(selected.ratio_consistency)} · cities {selected.distinct_cities} · hold{" "}
                    {selected.median_hold_hours.toFixed(1)}h · rule {formatScore(selected.rule_score)} / ml{" "}
                    {formatScore(selected.ml_score)}
                  </div>
                </div>
              </Card>

              <Card padding="panel">
                <div className="flex items-center justify-between gap-3 flex-wrap mb-1">
                  <SectionHeading>Investigation agent</SectionHeading>
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={runInvestigate}
                    disabled={investigateMut.isPending}
                  >
                    {investigateMut.isPending ? "Reading transaction history…" : "Investigate this account"}
                  </Button>
                </div>
                <p className="text-[12px] text-text-muted mb-4">
                  Writes an analyst note from the same evidence shown above. It ranks and explains —
                  it never changes this account's risk score.
                </p>

                {investigateMut.isPending && (
                  <EmptyState dense>Reading transaction history…</EmptyState>
                )}
                {investigateMut.isError && !investigateMut.isPending && (
                  <p className="text-[12.5px] text-yes">
                    Investigation failed: {(investigateMut.error as Error).message}
                  </p>
                )}
                {!investigateMut.isPending && currentNote && (
                  <CaseNoteCard note={currentNote} showAccount={false} />
                )}
                {!investigateMut.isPending && !currentNote && !investigateMut.isError && (
                  <EmptyState dense>Run the agent to get an analyst note for this account.</EmptyState>
                )}
              </Card>

              <Card padding="panel">
                <SectionHeading>Transaction network</SectionHeading>
                <NetworkGraph center={selected.account} links={graphLinks} />
              </Card>

              <Card padding="panel">
                <SectionHeading>Geography for this account</SectionHeading>
                {geoPoints.length === 0 ? (
                  <EmptyState dense>No location data for this account.</EmptyState>
                ) : (
                  <>
                    <GeoScatter points={geoPoints} trails={geoTrail.length > 1 ? [geoTrail] : []} height={320} />
                    {selected.impossible_trips > 0 && (
                      <p className="text-[12px] text-text-muted mt-2">
                        Dashed line traces the order of visits — {selected.impossible_trips} jump(s) exceeded
                        900 km/h, physically impossible for a single person.
                      </p>
                    )}
                  </>
                )}
              </Card>
            </>
          ) : (
            <EmptyState>Select an account to see its evidence.</EmptyState>
          )}

          <VpaLookup />
        </div>
      </div>
    </div>
  );
}

function VpaLookup() {
  const [vpa, setVpa] = useState("");
  const [result, setResult] = useState<VpaReputation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const check = async () => {
    if (!vpa.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const r = await api.verifyVpa(vpa.trim());
      setResult(r);
    } catch {
      setError("Malformed VPA");
      setResult(null);
    } finally {
      setLoading(false);
    }
  };

  return (
    <Card padding="panel">
      <SectionHeading>VPA reputation check</SectionHeading>
      <p className="text-[12px] text-text-muted mb-3">
        Simulated PSP-side lookup — not a real Paytm, PhonePe or NPCI API.
      </p>
      <div className="flex gap-2">
        <Input
          placeholder="scheme-s1@upi"
          value={vpa}
          onChange={(e) => setVpa(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && check()}
        />
        <Button variant="primary" onClick={check} disabled={loading}>
          Check
        </Button>
      </div>
      {error && <p className="text-[12.5px] text-yes mt-2">{error}</p>}
      {result && (
        <div className="mt-3 border border-border rounded-[10px] p-3">
          <div className="flex items-center justify-between">
            <ReputationPill verdict={result.verdict} />
            <span className="font-data text-[13px] text-text">{result.reputation_score}/100</span>
          </div>
          <ul className="mt-2 flex flex-col gap-1">
            {result.reasons.map((r, i) => (
              <li key={i} className="text-[12px] text-text-secondary">
                › {r}
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}
