"""Investigation agent: writes case notes for accounts a human must decide on.

Two entry points:
    triage_queue(scored, df)      - batch over the MAYBE tier, returns a work list
    investigate(scored, vpa, df)  - one account, on demand from the API

DESIGN CONSTRAINT, deliberately enforced in code:
    This module never returns a risk score and nothing here is written back
    into score_accounts(). The detection argument for this system is that the
    model cannot raise an alert on its own - every alert traces to a stated
    rule. An LLM that nudged scores would destroy that argument. The agent
    explains and ranks; the rules decide.

If the API is unavailable the agent falls back to a deterministic template
built from the same evidence packet. Notes are lower quality but the demo
never breaks, and the fallback is labelled so nobody mistakes it for
model reasoning.

Backend: Google Gemini. The provider is swappable - only _client() and the
call inside investigate() are provider-specific. Everything that makes the
notes useful (the evidence packet, the near-miss detection, the counterparty
overlap) is provider-independent.
"""

import json
import os

from detection.evidence import build_packet, packet_to_text

MODEL = "gemini-3.6-flash"
MAX_TOKENS = 3000

SYSTEM = """You are a fraud analyst assistant at a payment processor, triaging \
accounts a rule-based Ponzi detector could not resolve. Your reader is a busy \
human analyst who will act on your note.

The detector looks for Ponzi scheme operators: accounts paying fixed-percentage \
returns funded by new deposits rather than real revenue. Its six signal families \
are payout ratio consistency, payout timing regularity, transaction-graph \
fan-in/fan-out, geographic velocity, merchant category concentration, and money \
velocity / pass-through.

Rules for your note:
- Cite specific numbers from the evidence. "High turnover" is useless; \
"same-day turnover 0.94 across 12 active days" is actionable.
- Near misses matter. Several signals just under threshold is a different case \
from several signals far below it. Say which you are looking at.
- If the rules and the anomaly model disagree, address that directly - it is \
usually the most informative thing in the packet.
- Say what would settle the question. Name the one piece of evidence that would \
move this to escalate or dismiss.
- Never invent data. If the packet does not contain something, say it is unknown.
- You are not deciding. You are preparing a decision for a human.

Return ONLY a JSON object, no markdown fences, with these keys:
  "recommendation": one of "escalate", "dismiss", "needs_more_data"
  "confidence": float 0-1, your confidence in that recommendation
  "headline": one sentence under 15 words summarising the account
  "rationale": 2-3 sentences citing specific figures
  "what_would_settle_it": one sentence naming the decisive missing evidence
  "priority": integer 1-5, 1 = look at this first"""


def _api_key():
    """Find the Gemini key in the environment. Never hardcoded."""
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")


class _GeminiREST:
    """Minimal Gemini client over the public REST API.

    Replaces the google-generativeai SDK, which pulled in ~150 MB of Google
    API/gRPC packages and pushed the Vercel function bundle to the edge of its
    size limit. Exposes the same generate_content(text).text shape.
    """

    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self, key, model=MODEL):
        self.key = key
        self.model = model

    def generate_content(self, prompt):
        import httpx

        body = {
            "systemInstruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "maxOutputTokens": MAX_TOKENS,
                "temperature": 0.3,
                "responseMimeType": "application/json",
            },
        }
        r = httpx.post(self.URL.format(model=self.model), json=body,
                       headers={"x-goog-api-key": self.key}, timeout=45)
        r.raise_for_status()
        data = r.json()
        parts = data["candidates"][0]["content"]["parts"]

        class _Resp:
            text = "".join(p.get("text", "") for p in parts)

        return _Resp()


def _client():
    """Return a configured Gemini client, or None if unavailable."""
    key = _api_key()
    if not key:
        return None
    return _GeminiREST(key)


def _fallback_note(packet):
    """Deterministic case note when the API is unavailable.

    Clearly labelled so a reader never mistakes template output for model
    reasoning.
    """
    fired = packet["signals_fired"]
    near = packet["signals_near_miss"]
    gap = packet.get("layer_disagreement", 0)
    score = packet["risk_score"]

    if len(fired) >= 3 and score >= 0.55:
        rec, prio, conf = "escalate", 1, 0.6
    elif len(fired) == 0 and not near:
        rec, prio, conf = "dismiss", 5, 0.6
    elif gap > 0.45:
        rec, prio, conf = "needs_more_data", 2, 0.4
    elif len(fired) >= 2 or len(near) >= 2:
        rec, prio, conf = "needs_more_data", 3, 0.4
    else:
        rec, prio, conf = "dismiss", 4, 0.45

    names = [s["signal"] for s in fired] or ["none"]
    rationale = (
        f"Score {score} from {len(fired)} fired signal(s): {', '.join(names)}. "
        f"{len(near)} further signal(s) sat just below threshold. "
        f"Rule/model gap is {gap}."
    )

    return {
        "recommendation": rec,
        "confidence": conf,
        "headline": f"{len(fired)} signals fired, {len(near)} near misses",
        "rationale": rationale,
        "what_would_settle_it": (
            "Counterparty history for the accounts paying in - whether they are "
            "themselves recruiting would resolve this."),
        "priority": prio,
        "source": "template_fallback",
    }


def _parse(text):
    """Parse model JSON, tolerating fences and truncated output.

    Models sometimes stop mid-object when they hit the token ceiling. Rather
    than discarding an otherwise good note, close the open string and braces
    and salvage whatever fields completed.
    """
    t = (text or "").strip()
    if t.startswith("```"):
        parts = t.split("```")
        t = parts[1] if len(parts) > 1 else t
        if t.startswith("json"):
            t = t[4:]
    t = t.strip()

    try:
        return json.loads(t)
    except json.JSONDecodeError:
        pass

    # Trim anything before the first brace
    if "{" in t:
        t = t[t.index("{"):]

    # Close an unterminated string, then balance braces
    repaired = t
    if repaired.count('"') % 2 == 1:
        repaired += '"'
    repaired += "}" * max(0, repaired.count("{") - repaired.count("}"))

    try:
        return json.loads(repaired)
    except json.JSONDecodeError:
        pass

    # Last resort: pull out whatever complete key/value pairs exist
    import re
    out = {}
    for k in ("recommendation", "headline", "rationale",
              "what_would_settle_it"):
        m = re.search(r'"%s"\s*:\s*"([^"]*)"' % k, t)
        if m:
            out[k] = m.group(1)
    for k in ("confidence", "priority"):
        m = re.search(r'"%s"\s*:\s*([0-9.]+)' % k, t)
        if m:
            out[k] = float(m.group(1)) if k == "confidence" else int(float(m.group(1)))
    if "recommendation" in out:
        out.setdefault("confidence", 0.4)
        out.setdefault("priority", 3)
        out.setdefault("headline", "Partial note (response truncated)")
        out.setdefault("rationale", "Model output was cut short; fields shown are complete.")
        out.setdefault("what_would_settle_it", "Re-run the investigation.")
        out["truncated"] = True
        return out

    raise json.JSONDecodeError("could not salvage JSON", t, 0)


def investigate(scored, vpa, df=None, peer_reference=None, client=None):
    """Mode C: investigate one account on demand.

    Returns a case note dict. Never returns or modifies a risk score.
    """
    packet = build_packet(scored, vpa, df=df, peer_reference=peer_reference)

    client = client or _client()
    if client is None:
        note = _fallback_note(packet)
        note["account"] = vpa
        note["evidence"] = packet
        return note

    try:
        resp = client.generate_content(packet_to_text(packet))
        note = _parse(resp.text)
        note["source"] = "model"
    except Exception as e:
        note = _fallback_note(packet)
        note["source"] = "template_fallback"
        note["fallback_reason"] = f"{type(e).__name__}: {e}"

    note["account"] = vpa
    note["evidence"] = packet
    return note


# Gemini free tier caps at 20 requests/minute. triage_queue processes the
# queue sequentially (one request in flight at a time, never parallel) and
# BATCH_SIZE further caps how many accounts a single /v1/triage call will
# investigate, so one HTTP request can't itself burn through the whole
# per-minute budget.
BATCH_SIZE = 5


def triage_queue(scored, df=None, verdict="MAYBE", limit=None,
                 peer_reference=None, progress=None):
    """Mode A: batch-triage the ambiguous queue into a ranked work list.

    progress - optional callable(done, total) for a UI progress bar.
    """
    if "verdict" not in scored.columns:
        raise ValueError("scored frame has no verdict column")

    queue = scored[scored["verdict"] == verdict]
    queue = queue.sort_values("risk_score", ascending=False)
    limit = min(limit, BATCH_SIZE) if limit else BATCH_SIZE
    queue = queue.head(limit)

    if peer_reference is None:
        confirmed = scored[scored["verdict"] == "YES"]
        peer_reference = confirmed.index[0] if len(confirmed) else None

    client = _client()
    notes, total = [], len(queue)

    for i, vpa in enumerate(queue.index, 1):
        try:
            notes.append(investigate(scored, vpa, df=df,
                                     peer_reference=peer_reference,
                                     client=client))
        except Exception as e:
            notes.append({
                "account": vpa,
                "recommendation": "needs_more_data",
                "confidence": 0.0,
                "headline": "Investigation failed",
                "rationale": f"{type(e).__name__}: {e}",
                "what_would_settle_it": "Re-run investigation.",
                "priority": 3,
                "source": "error",
            })
        if progress:
            progress(i, total)

    order = {"escalate": 0, "needs_more_data": 1, "dismiss": 2}
    notes.sort(key=lambda n: (n.get("priority", 3),
                              order.get(n.get("recommendation"), 1)))
    return notes


def triage_summary(notes):
    """Counts for a dashboard header."""
    out = {"escalate": 0, "needs_more_data": 0, "dismiss": 0,
           "total": len(notes), "model_notes": 0, "fallback_notes": 0}
    for n in notes:
        r = n.get("recommendation")
        if r in out:
            out[r] += 1
        if n.get("source") == "model":
            out["model_notes"] += 1
        else:
            out["fallback_notes"] += 1
    return out
