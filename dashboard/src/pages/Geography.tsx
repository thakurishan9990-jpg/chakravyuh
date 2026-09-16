import { useMemo, useState } from "react";
import { GeoMap } from "../components/charts/GeoMap";
import { PageHeader, SectionHeading } from "../components/layout/Shell";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/EmptyState";
import { useAccounts, useTransactions } from "../hooks/useApi";
import { formatInt } from "../lib/format";
import { riskColor } from "../lib/geo";

export function Geography() {
  const { data: transactions = [] } = useTransactions();
  const { data: accounts = [] } = useAccounts();
  const [onlyScheme, setOnlyScheme] = useState(true);

  const schemeAccounts = useMemo(
    () => new Set(accounts.filter((a) => a.is_scam === 1).map((a) => a.account)),
    [accounts],
  );

  const riskByAccount = useMemo(() => {
    const m = new Map<string, number>();
    accounts.forEach((a) => m.set(a.account, a.risk_score));
    return m;
  }, [accounts]);

  const filtered = useMemo(() => {
    let rows = transactions.filter((t) => t.lat != null && t.lon != null && t.city);
    if (onlyScheme) {
      rows = rows.filter((t) => schemeAccounts.has(t.sender) || schemeAccounts.has(t.receiver));
    }
    return rows;
  }, [transactions, onlyScheme, schemeAccounts]);

  const cityAgg = useMemo(() => {
    const m = new Map<string, { lat: number; lon: number; count: number; riskSum: number; riskN: number }>();
    filtered.forEach((t) => {
      const city = t.city as string;
      const cur = m.get(city) ?? { lat: t.lat as number, lon: t.lon as number, count: 0, riskSum: 0, riskN: 0 };
      cur.count += 1;
      const r = riskByAccount.get(t.sender);
      if (r != null) {
        cur.riskSum += r;
        cur.riskN += 1;
      }
      m.set(city, cur);
    });
    return Array.from(m.entries())
      .map(([city, v]) => ({
        city,
        lat: v.lat,
        lon: v.lon,
        count: v.count,
        riskAvg: v.riskN ? v.riskSum / v.riskN : 0,
      }))
      .sort((a, b) => b.count - a.count);
  }, [filtered, riskByAccount]);

  return (
    <div>
      <PageHeader
        title="Geography"
        subtitle="Where transaction activity is concentrated, and how it clusters around flagged operators."
        gradient="geography"
      />

      <label className="flex items-center gap-2 text-[12.5px] text-text-secondary mb-4 font-medium">
        <input
          type="checkbox"
          checked={onlyScheme}
          onChange={(e) => setOnlyScheme(e.target.checked)}
          className="accent-primary"
        />
        Show only scheme-operator activity
      </label>

      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,2.8fr)_minmax(280px,1fr)] gap-[20px]">
        <Card padding="panel" className="bg-grid-fine animate-grid-drift">
          {cityAgg.length === 0 ? (
            <EmptyState>No transactions with location data match this filter.</EmptyState>
          ) : (
            <>
              <GeoMap points={cityAgg} height={480} />
              <p className="text-[12px] text-text-muted mt-3 font-medium">
                {formatInt(filtered.length)} transactions plotted across {cityAgg.length} cities. Bubble
                size = volume, colour = average risk of senders active there.
              </p>
            </>
          )}
        </Card>

        <Card padding="panel">
          <SectionHeading>City spread</SectionHeading>
          <div className="flex flex-col gap-1.5 max-h-[520px] overflow-y-auto">
            {cityAgg.map((c, i) => {
              const pct = cityAgg[0] ? (c.count / cityAgg[0].count) * 100 : 0;
              return (
                <div
                  key={c.city}
                  className="rounded-[14px] px-3.5 py-2.5 animate-entry-rise"
                  style={{ animationDelay: `${Math.min(i, 12) * 40}ms` }}
                >
                  <div className="flex items-center justify-between gap-2 text-[13.5px]">
                    <span className="flex items-center gap-2.5 min-w-0">
                      <span className="font-data text-[11px] text-text-muted w-[20px] shrink-0">
                        {String(i + 1).padStart(2, "0")}
                      </span>
                      <span className="text-text font-bold truncate">{c.city}</span>
                    </span>
                    <span className="font-data text-text-secondary font-semibold shrink-0">
                      {formatInt(c.count)}
                    </span>
                  </div>
                  <div className="score-track h-[4px] mt-1.5 ml-[28px]">
                    <div
                      className="h-full rounded-full animate-score-bar"
                      style={{ width: `${pct}%`, background: riskColor(c.riskAvg) }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      </div>
    </div>
  );
}
