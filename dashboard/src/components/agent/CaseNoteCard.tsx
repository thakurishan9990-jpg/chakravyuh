import { colorForVerdict } from "../../lib/colors";
import { formatPct } from "../../lib/format";
import type { CaseNote, Recommendation } from "../../lib/types";

const REC_LABEL: Record<Recommendation, string> = {
  escalate: "ESCALATE",
  needs_more_data: "NEEDS MORE DATA",
  dismiss: "DISMISS",
};

function colorForRecommendation(rec: Recommendation) {
  if (rec === "escalate") return colorForVerdict("YES");
  if (rec === "dismiss") return colorForVerdict("NO");
  return colorForVerdict("MAYBE");
}

export function CaseNoteCard({ note, showAccount = true }: { note: CaseNote; showAccount?: boolean }) {
  const c = colorForRecommendation(note.recommendation);

  return (
    <div
      className="rounded-[14px] px-4 py-3.5"
      style={{
        background: "var(--color-secondary)",
        border: "1px solid var(--color-border-faint)",
        borderLeft: `3px solid ${c.text}`,
      }}
    >
      <div className="flex items-center justify-between gap-2 flex-wrap mb-2">
        {showAccount ? (
          <span className="font-data text-[13px] text-text truncate">{note.account}</span>
        ) : (
          <span />
        )}
        <span className="verdict-badge text-[10.5px]" style={{ background: c.text }}>
          {REC_LABEL[note.recommendation] ?? "UNKNOWN"} · {formatPct(note.confidence)}
        </span>
      </div>

      <div className="text-[13.5px] text-text font-medium mb-1.5">{note.headline}</div>
      <div className="text-[12.5px] text-text-secondary leading-relaxed">{note.rationale}</div>
      <div className="text-[12px] text-cyan mt-2.5">Would settle it: {note.what_would_settle_it}</div>

      {note.source !== "model" && (
        <div className="text-[11px] text-text-muted mt-2.5 pt-2.5 border-t border-border-faint">
          Template fallback — {note.fallback_reason ?? "GEMINI_API_KEY not configured"}. Not model
          reasoning.
        </div>
      )}
    </div>
  );
}
