import { useMemo } from "react";
import { useAccounts, useMetrics, useTransactions } from "../hooks/useApi";
import { useAppStore } from "../lib/store";
import { highCutoffFor, tierFor } from "../lib/tier";
import { formatInt, formatPct, formatTime, truncate, VERDICT_LABEL } from "../lib/format";
import { SectionHeading } from "../components/layout/Shell";
import { Card } from "../components/ui/Card";
import { Logo } from "../components/ui/Logo";
import { StatTile } from "../components/ui/StatTile";
import { TierPill } from "../components/ui/VerdictBadge";
import { EmptyState } from "../components/ui/EmptyState";

export function Dashboard() {
  const threshold = useAppStore((s) => s.threshold);
  const { data: transactions = [] } = useTransactions();
  const { data: accounts = [] } = useAccounts();
  const { data: liveMetrics } = useMetrics(threshold);
  const { data: highMetrics } = useMetrics(highCutoffFor(threshold));

  const tiered = useMemo(
    () => accounts.map((a) => ({ ...a, tier: tierFor(a.risk_score, threshold) })),
    [accounts, threshold],
  );
  const high = tiered.filter((a) => a.tier === "High risk");
  const review = tiered.filter((a) => a.tier === "Review");

  const verdictCounts = useMemo(() => {
    const counts: Record<string, number> = { YES: 0, MAYBE: 0, NO: 0 };
    accounts.forEach((a) => {
      counts[a.verdict] = (counts[a.verdict] ?? 0) + 1;
    });
    return counts;
  }, [accounts]);

  const tierByAccount = useMemo(() => {
    const m = new Map<string, string>();
    tiered.forEach((a) => m.set(a.account, a.tier));
    return m;
  }, [tiered]);

  const feed = useMemo(() => transactions.slice(-14).reverse(), [transactions]);

  return (
    <div>
      <Hero transactions={transactions.length} scamRings={new Set(transactions.map((t) => t.scheme_id).filter(Boolean)).size} />

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-[14px] mt-[40px]">
        <StatTile label="Transactions" value={transactions.length} format={formatInt} />
        <StatTile label="Accounts" value={accounts.length} format={formatInt} />
        <StatTile label="High risk" value={high.length} accent="var(--color-yes)" />
        <StatTile label="Review queue" value={review.length} accent="var(--color-maybe)" />
        <StatTile
          label="Recall"
          value={(liveMetrics?.recall ?? 0) * 100}
          format={(v) => `${v.toFixed(0)}%`}
        />
        <StatTile
          label="False pos. rate"
          value={(liveMetrics?.fpr ?? 0) * 100}
          format={(v) => `${v.toFixed(1)}%`}
        />
      </div>

      {highMetrics && (
        <p className="mt-3 text-[12.5px] text-text-secondary">
          High-risk tier precision:{" "}
          <span className="font-data font-medium text-text">
            {formatPct(highMetrics.precision)}
          </span>{" "}
          ({highMetrics.true_positives} of {highMetrics.flagged} correct). The review tier is
          deliberately over-inclusive — it is a queue for human analysts, not an accusation.
        </p>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-[14px] mt-[24px]">
        {(["YES", "MAYBE", "NO"] as const).map((v) => (
          <Card key={v} padding="panel" hoverable>
            <div className="flex items-baseline justify-between">
              <span
                className="text-[13px] font-bold tracking-[0.08em] shrink-0"
                style={{ color: v === "YES" ? "var(--color-yes)" : v === "MAYBE" ? "var(--color-maybe)" : "var(--color-no)" }}
              >
                {v}
              </span>
              <span className="font-data text-[26px] font-black text-text">
                {verdictCounts[v] ?? 0}
              </span>
            </div>
            <div className="text-[12px] text-text-muted mt-0.5">{VERDICT_LABEL[v]}</div>
          </Card>
        ))}
      </div>

      <div className="mt-[48px]">
        <SectionHeading>Live transaction feed</SectionHeading>
        <Card padding="none" className="overflow-hidden">
          {feed.length === 0 ? (
            <EmptyState>No transactions yet.</EmptyState>
          ) : (
            <div className="divide-y divide-border-faint overflow-x-auto">
              {feed.map((t, i) => {
                const tier = tierByAccount.get(t.sender) ?? "Safe";
                return (
                  <div
                    key={t.id}
                    className="grid grid-cols-[110px_1fr_1fr_100px_90px_auto] gap-3 items-center px-[18px] py-[9px] text-[12.5px] animate-feed-row-in min-w-[640px]"
                    style={{ animationDelay: `${i * 30}ms` }}
                  >
                    <span className="font-data text-text-muted">{formatTime(t.timestamp)}</span>
                    <span className="font-data text-text truncate">{truncate(t.sender, 22)}</span>
                    <span className="font-data text-text-secondary truncate">
                      {truncate(t.receiver, 22)}
                    </span>
                    <span className="font-data text-right text-text">
                      {t.amount.toLocaleString("en-IN")}
                    </span>
                    <span className="text-text-muted">{t.city ?? "—"}</span>
                    <TierPill tier={tier as "High risk" | "Review" | "Safe"} />
                  </div>
                );
              })}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

function Hero({ transactions, scamRings }: { transactions: number; scamRings: number }) {
  return (
    <div className="relative overflow-hidden rounded-[22px] border border-border bg-card px-6 sm:px-8 md:px-[44px] pt-[56px] pb-[48px] sm:pt-[72px] sm:pb-[56px] md:pt-[88px] md:pb-[72px]">
      <div
        aria-hidden="true"
        className="absolute -top-1/3 right-[-10%] w-[70vw] max-w-[820px] aspect-square rounded-full opacity-45 pointer-events-none animate-drift-hue"
        style={{
          backgroundImage:
            "conic-gradient(from 0deg, oklch(0.68 0.22 300 / 0.5), oklch(0.78 0.16 200 / 0.38), oklch(0.62 0.22 25 / 0.32), oklch(0.68 0.22 300 / 0.5))",
        }}
      />
      <svg
        aria-hidden="true"
        className="absolute -top-16 right-[-6%] w-[380px] h-[380px] opacity-30 pointer-events-none animate-spin-360"
        viewBox="0 0 200 200"
      >
        <circle cx="100" cy="100" r="90" fill="none" stroke="var(--color-cyan)" strokeWidth="1" strokeDasharray="2 10" />
      </svg>
      <svg
        aria-hidden="true"
        className="absolute -top-16 right-[-6%] w-[380px] h-[380px] opacity-20 pointer-events-none animate-spin-back"
        viewBox="0 0 200 200"
      >
        <circle cx="100" cy="100" r="70" fill="none" stroke="var(--color-pink)" strokeWidth="1" strokeDasharray="1 8" />
      </svg>

      <div className="relative">
        <Logo className="w-11 h-11 sm:w-12 sm:h-12 md:w-14 md:h-14 mb-6 logo-ring animate-entry-rise" />
        <h1
          className="text-gradient text-[clamp(40px,7.2vw,124px)] font-black leading-[0.86] tracking-[-0.045em] uppercase animate-wipe-in whitespace-nowrap"
          style={{ "--text-gradient": "var(--gradient-hero-dashboard)" } as React.CSSProperties}
        >
          Chakravyuh
        </h1>
        <p
          className="mt-5 text-[17px] sm:text-[19px] leading-[1.5] text-text-secondary max-w-[560px] animate-entry-rise"
          style={{ animationDelay: "120ms" }}
        >
          UPI Ponzi &amp; high-yield scam detection — easy to enter, hard to escape. Rule layer
          plus an anomaly model, scoring every account in real time.
        </p>
        <div
          className="mt-6 flex items-center gap-2 font-data text-[12px] text-text-muted uppercase tracking-[0.12em] animate-entry-rise"
          style={{ animationDelay: "220ms" }}
        >
          <span className="w-2 h-2 rounded-full bg-yes animate-pulse-dot" />
          {formatInt(transactions)} transactions replayed · {scamRings} scheme(s) in this dataset
        </div>
      </div>
    </div>
  );
}
