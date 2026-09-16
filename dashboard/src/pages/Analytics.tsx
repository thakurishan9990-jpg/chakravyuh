import { useMemo, useState } from "react";
import { ScoreDistribution } from "../components/charts/ScoreDistribution";
import { ThresholdSweepChart } from "../components/charts/ThresholdSweepChart";
import { VerdictDonut } from "../components/charts/VerdictDonut";
import { PageHeader, SectionHeading } from "../components/layout/Shell";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Expander } from "../components/ui/Expander";
import { Input, Select } from "../components/ui/Input";
import { TierPill, VerdictBadge } from "../components/ui/VerdictBadge";
import {
  useAccounts,
  useCategories,
  useCities,
  useDiagnostics,
  useInjectTransaction,
  useMetrics,
  useResetTransactions,
  useSimulate,
  useSweep,
} from "../hooks/useApi";
import { formatPct } from "../lib/format";
import { useAppStore } from "../lib/store";
import { tierFor } from "../lib/tier";

const TABLE_COLS = [
  "verdict",
  "confidence",
  "risk_score",
  "rule_score",
  "ml_score",
  "ratio_consistency",
  "payout_ratio_match_count",
  "impossible_trips",
  "distinct_cities",
  "high_risk_txn_share",
  "median_hold_hours",
  "passthrough_ratio",
  "is_scam",
] as const;

export function Analytics() {
  const threshold = useAppStore((s) => s.threshold);
  const { data: accounts = [] } = useAccounts();
  const { data: metrics } = useMetrics(threshold);
  const { data: sweep = [] } = useSweep();
  const { data: diagnostics } = useDiagnostics();

  const tiered = useMemo(
    () => accounts.map((a) => ({ ...a, tier: tierFor(a.risk_score, threshold) })).sort((x, y) => y.risk_score - x.risk_score),
    [accounts, threshold],
  );

  const verdictCounts = useMemo(() => {
    const counts = { YES: 0, MAYBE: 0, NO: 0 };
    accounts.forEach((a) => {
      counts[a.verdict] = (counts[a.verdict] ?? 0) + 1;
    });
    return counts;
  }, [accounts]);

  const downloadCsv = () => {
    const header = ["account", ...TABLE_COLS].join(",");
    const rows = tiered.map((a) => [a.account, ...TABLE_COLS.map((c) => a[c])].join(","));
    const blob = new Blob([[header, ...rows].join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const el = document.createElement("a");
    el.href = url;
    el.download = "fraud_detection_results.csv";
    el.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div>
      <PageHeader
        title="Analytics"
        subtitle="Model performance, threshold tuning, and the raw account-level output."
        gradient="analytics"
      />

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-[14px] mb-[40px]">
        <Card padding="metric">
          <Metric label="Precision" value={metrics ? formatPct(metrics.precision) : "—"} />
        </Card>
        <Card padding="metric">
          <Metric label="Recall" value={metrics ? formatPct(metrics.recall) : "—"} />
        </Card>
        <Card padding="metric">
          <Metric label="F1" value={metrics ? formatPct(metrics.f1) : "—"} />
        </Card>
        <Card padding="metric">
          <Metric label="False pos." value={metrics ? formatPct(metrics.fpr, 1) : "—"} />
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-[16px] mb-[48px]">
        <Card padding="panel">
          <SectionHeading>Verdict distribution</SectionHeading>
          <p className="text-[12px] text-text-muted mb-4">
            Share of accounts landing in each verdict tier.
          </p>
          <VerdictDonut counts={verdictCounts} />
        </Card>
        <Card padding="panel">
          <SectionHeading>Threshold sweep</SectionHeading>
          <p className="text-[12px] text-text-muted mb-2">
            Precision / recall / false-positive rate as the alert threshold moves. Use this to
            justify your chosen operating point.
          </p>
          {sweep.length > 0 && <ThresholdSweepChart data={sweep} current={threshold} />}
        </Card>
        <Card padding="panel">
          <SectionHeading>Risk score distribution</SectionHeading>
          <p className="text-[12px] text-text-muted mb-2">
            Where every account's blended risk score lands, across {accounts.length} accounts.
          </p>
          <ScoreDistribution scores={accounts.map((a) => a.risk_score)} />
        </Card>
      </div>

      <div className="mb-[48px]">
        <SectionHeading>All accounts</SectionHeading>
        <Card padding="none" className="overflow-hidden">
          <div className="overflow-x-auto max-h-[420px] overflow-y-auto">
            <table className="w-full text-[12px] font-data">
              <thead className="sticky top-0 bg-card">
                <tr className="text-left text-text-muted uppercase tracking-[0.05em] text-[10.5px]">
                  <th className="px-3 py-2.5 font-medium">Account</th>
                  <th className="px-3 py-2.5 font-medium">Tier</th>
                  {TABLE_COLS.map((c) => (
                    <th key={c} className="px-3 py-2.5 font-medium whitespace-nowrap">
                      {c.replace(/_/g, " ")}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-border-faint">
                {tiered.map((a) => (
                  <tr key={a.account}>
                    <td className="px-3 py-2 text-text whitespace-nowrap">{a.account}</td>
                    <td className="px-3 py-2">
                      <TierPill tier={a.tier as "High risk" | "Review" | "Safe"} />
                    </td>
                    {TABLE_COLS.map((c) => (
                      <td key={c} className="px-3 py-2 text-text-secondary whitespace-nowrap">
                        {c === "verdict" ? (
                          <VerdictBadge verdict={a.verdict} />
                        ) : typeof a[c] === "number" ? (
                          (a[c] as number).toFixed(3)
                        ) : (
                          String(a[c])
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
        <Button variant="secondary" className="mt-3" onClick={downloadCsv}>
          Download results as CSV
        </Button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-[16px]">
        <Card padding="panel">
          <SectionHeading>Diagnostics</SectionHeading>
          <div className="font-data text-[12.5px] text-text-secondary leading-[1.9]">
            <div>
              ground-truth operators:{" "}
              <b className="text-text">{diagnostics?.ground_truth_operators ?? 0}</b> (expect 1 per ring)
            </div>
            <div>geo enrichment: {diagnostics?.geo_enrichment ? "present" : "MISSING"}</div>
            <div>categories: {diagnostics?.distinct_categories ?? 0} distinct</div>
            <div>feature columns: {diagnostics?.feature_columns ?? 0}</div>
          </div>
          {(diagnostics?.ground_truth_operators ?? 0) > 20 && (
            <p className="text-[12.5px] mt-2" style={{ color: "var(--color-yes)" }}>
              Ground truth looks wrong — regenerate the dataset.
            </p>
          )}
          <WipeButton />
        </Card>

        <Card padding="panel">
          <SectionHeading>Inject transaction</SectionHeading>
          <InjectForm />
        </Card>
      </div>

      <div className="mt-[16px]">
        <Card padding="panel">
          <Expander title="Regenerate dataset">
            <RegenerateForm />
          </Expander>
        </Card>
      </div>

      <p className="mt-[40px] text-[12px] leading-relaxed text-text-muted">
        Rule layer (explainable) + Isolation Forest (anomaly ranking). The model refines ranking
        but cannot raise an alert alone — every alert traces to a stated rule. Synthetic data;
        this flags for review, it does not block payments.
      </p>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <>
      <div className="text-[11.5px] font-bold uppercase tracking-[0.1em] text-text-muted whitespace-nowrap">
        {label}
      </div>
      <div className="font-data mt-1.5 text-[clamp(26px,3.6vw,38px)] font-black tracking-[-0.03em] text-text">
        {value}
      </div>
    </>
  );
}

function WipeButton() {
  const reset = useResetTransactions();
  const simulate = useSimulate();
  const pending = reset.isPending || simulate.isPending;

  return (
    <Button
      variant="secondary"
      className="w-full mt-4"
      disabled={pending}
      onClick={async () => {
        await reset.mutateAsync();
        await simulate.mutateAsync({ days: 14, perDay: 400, schemes: 3 });
      }}
    >
      {pending ? "Regenerating…" : "Wipe database & regenerate"}
    </Button>
  );
}

function RegenerateForm() {
  const [days, setDays] = useState(14);
  const [perDay, setPerDay] = useState(400);
  const [schemes, setSchemes] = useState(3);
  const reset = useResetTransactions();
  const simulate = useSimulate();
  const pending = reset.isPending || simulate.isPending;

  return (
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 items-end">
      <Field label="Days">
        <Input type="number" min={3} max={30} value={days} onChange={(e) => setDays(Number(e.target.value))} />
      </Field>
      <Field label="Txns/day">
        <Input type="number" min={100} max={2000} step={100} value={perDay} onChange={(e) => setPerDay(Number(e.target.value))} />
      </Field>
      <Field label="Scam rings">
        <Input type="number" min={1} max={6} value={schemes} onChange={(e) => setSchemes(Number(e.target.value))} />
      </Field>
      <Button
        variant="primary"
        disabled={pending}
        onClick={async () => {
          await reset.mutateAsync();
          await simulate.mutateAsync({ days, perDay, schemes });
        }}
      >
        {pending ? "Generating…" : "Regenerate"}
      </Button>
    </div>
  );
}

function InjectForm() {
  const { data: cities = [] } = useCities();
  const { data: categories } = useCategories();
  const inject = useInjectTransaction();

  const [sender, setSender] = useState("tester@upi");
  const [receiver, setReceiver] = useState("scheme-s1@upi");
  const [amount, setAmount] = useState(5000);
  const [type, setType] = useState<"deposit" | "payout">("deposit");
  const [category, setCategory] = useState("p2p");
  const [city, setCity] = useState("");

  const categoryOptions = categories ? Object.keys(categories) : ["p2p"];
  const effectiveCity = city || cities[0] || "";

  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <Field label="From">
          <Input value={sender} onChange={(e) => setSender(e.target.value)} />
        </Field>
        <Field label="To">
          <Input value={receiver} onChange={(e) => setReceiver(e.target.value)} />
        </Field>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <Field label="Amount">
          <Input type="number" min={1} value={amount} onChange={(e) => setAmount(Number(e.target.value))} />
        </Field>
        <Field label="Type">
          <Select value={type} onChange={(e) => setType(e.target.value as "deposit" | "payout")}>
            <option value="deposit">deposit</option>
            <option value="payout">payout</option>
          </Select>
        </Field>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <Field label="Category">
          <Select value={category} onChange={(e) => setCategory(e.target.value)}>
            {categoryOptions.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="City">
          <Select value={effectiveCity} onChange={(e) => setCity(e.target.value)}>
            {cities.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <Button
        variant="primary"
        disabled={inject.isPending}
        onClick={() =>
          inject.mutate({ sender, receiver, amount, type, category, city: effectiveCity })
        }
      >
        {inject.isPending ? "Submitting…" : "Submit & re-score"}
      </Button>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="block text-[11.5px] font-medium text-text-muted mb-1">{label}</span>
      {children}
    </label>
  );
}
