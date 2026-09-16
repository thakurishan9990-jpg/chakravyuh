import { useState, type ReactNode } from "react";
import { useDiagnostics, useSimulate } from "../hooks/useApi";
import { Button } from "./ui/Button";
import { Card } from "./ui/Card";
import { Input } from "./ui/Input";

export function DatasetGate({ children }: { children: ReactNode }) {
  const { data, isLoading, isError, error } = useDiagnostics();
  const simulate = useSimulate();
  const [days, setDays] = useState(14);
  const [perDay, setPerDay] = useState(400);
  const [schemes, setSchemes] = useState(3);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-32 text-text-muted text-[13px]">
        Loading…
      </div>
    );
  }

  if (isError) {
    return (
      <Card padding="panel" className="max-w-[560px]">
        <div className="text-[14px] font-medium text-yes">Couldn&rsquo;t reach the backend</div>
        <p className="mt-1.5 text-[13px] text-text-secondary">
          {(error as Error)?.message ?? "Unknown error"}. Is the FastAPI server running on
          localhost:8000?
        </p>
      </Card>
    );
  }

  if (!data?.has_data) {
    return (
      <div className="flex items-center justify-center py-24 animate-entry-rise">
        <Card padding="hero" className="max-w-[520px] w-full">
          <h2 className="text-[20px] font-semibold text-text">No data loaded</h2>
          <p className="mt-1.5 text-[13px] text-text-secondary">
            Generate a synthetic transaction stream to start detection.
          </p>

          <div className="mt-6 grid grid-cols-1 sm:grid-cols-3 gap-3">
            <Field label="Days">
              <Input
                type="number"
                min={3}
                max={30}
                value={days}
                onChange={(e) => setDays(Number(e.target.value))}
              />
            </Field>
            <Field label="Txns/day">
              <Input
                type="number"
                min={100}
                max={2000}
                step={100}
                value={perDay}
                onChange={(e) => setPerDay(Number(e.target.value))}
              />
            </Field>
            <Field label="Scam rings">
              <Input
                type="number"
                min={1}
                max={6}
                value={schemes}
                onChange={(e) => setSchemes(Number(e.target.value))}
              />
            </Field>
          </div>

          <Button
            variant="primary"
            className="w-full mt-5"
            disabled={simulate.isPending}
            onClick={() => simulate.mutate({ days, perDay, schemes })}
          >
            {simulate.isPending ? "Generating…" : "Generate dataset"}
          </Button>
        </Card>
      </div>
    );
  }

  return <>{children}</>;
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="block text-[11.5px] font-medium text-text-muted mb-1">{label}</span>
      {children}
    </label>
  );
}
