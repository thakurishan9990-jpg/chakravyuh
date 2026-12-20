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

SYSTEM = """You are a fraud analyst assistant at a bank's financial \
intelligence unit, triaging accounts a rule-based money-mule detector flagged \
or could not resolve. Your reader is a busy human analyst who will act on your \
note - typically by requesting a debit freeze or an inter-bank information \
request.

The detector looks for MULE ACCOUNTS: accounts that receive fraud proceeds and \
pass them on within minutes to hours, so that money hops through a chain of \
accounts - often across different banks - before being withdrawn as cash. Its \
signal families are:
- pass-through velocity: hours from money landing until 80% of it has left
- balance retention: how much of each inflow is still there 24h later
- fan-in / fan-out: many senders in and several receivers out on the same day
- chain tracing: how many consecutive hops the money can be followed through \
(chain_depth), how many separate times the account relayed money \
(chain_flows), and whether the chain crosses bank boundaries (cross_bank_flag)
- supporting V1 signals: same-day turnover, out/in ratio, geography, category.
Ponzi payout-ratio signals are context only for this detector.

Legitimate look-alikes you must rule out explicitly:
- merchants and billers: very high fan-in, but money stays (high retention, \
pass-through measured in days) and outflows go to one owner/supplier
- payroll: one funding credit then a same-day salary run - fast, but a single \
event, not repeated
- a fraud VICTIM: an ordinary account that paid into a mule chain once, often \
right after payday. It is traced into ONE chain (chain_flows = 1). A victim \
needs outreach, not a freeze.

Rules for your note:
- Cite specific numbers from the evidence. "Moves money fast" is useless; \
"median pass-through 1.4h across 9 inflows, 3% retained after 24h" is actionable.
- Use the upstream/downstream counterparties and the other accounts in the \
same traced chain. A flagged account on either side is strong corroboration; \
name the banks involved when money crosses banks.
- Near misses matter. Several signals just under threshold is a different case \
from several signals far below it. Say which you are looking at.
- If the rules and the anomaly model disagree, address that directly.
- Say what would settle the question - e.g. device/IP overlap with other chain \
accounts, KYC on the downstream account at the other bank, or whether the \
account holder can explain the inflows.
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
    reasoning. Built only from the evidence packet.
    """
    fired = packet["signals_fired"]
    near = packet["signals_near_miss"]
    gap = packet.get("layer_disagreement", 0)
    score = packet["risk_score"]
    ch = packet.get("chain", {}) or {}
    codes = packet.get("reason_codes") or [s.get("code") or s["signal"] for s in fired]

    depth = int(ch.get("chain_depth", 0) or 0)
    flows = int(ch.get("chain_flows", 0) or 0)
    cross = bool(ch.get("cross_bank_flag"))
    pth = ch.get("pass_through_hours")
    ret = ch.get("balance_retention_ratio")
    flagged_neighbours = [c["account"] for key in ("upstream", "downstream")
                          for c in ch.get(key, []) if c.get("verdict") in ("YES", "MAYBE")]
    flagged_neighbours += [c["account"] for c in ch.get("same_traced_chain", [])
                           if c.get("verdict") in ("YES", "MAYBE")]
    flagged_neighbours = list(dict.fromkeys(flagged_neighbours))

    likely_victim = depth >= 3 and flows <= 1 and len(fired) <= 2

    if likely_victim:
        rec, prio, conf = "needs_more_data", 3, 0.45
    elif len(fired) >= 3 and score >= 0.55:
        rec, prio, conf = "escalate", 1 if (cross or flagged_neighbours) else 2, 0.6
    elif len(fired) == 0 and not near:
        rec, prio, conf = "dismiss", 5, 0.6
    elif gap > 0.45:
        rec, prio, conf = "needs_more_data", 2, 0.4
    elif len(fired) >= 2 or len(near) >= 2:
        rec, prio, conf = "needs_more_data", 3, 0.4
    else:
        rec, prio, conf = "dismiss", 4, 0.45

    parts = [f"Score {round(score * 100)}/100 from {len(fired)} fired signal(s)"
             + (f": {', '.join(codes)}." if codes else ".")]
    if pth is not None and ret is not None:
        parts.append(f"Median pass-through {pth}h, {ret:.0%} of inflows retained after 24h.")
    if depth:
        parts.append(f"Traced chain depth {depth} hop(s) over {flows} separate flow(s)"
                     + (f", across {int(ch.get('chain_banks', 0))} banks." if cross else ", single bank."))
    if flagged_neighbours:
        parts.append(f"{len(flagged_neighbours)} linked account(s) also flagged: "
                     + ", ".join(flagged_neighbours[:3]) + ".")
    parts.append(f"{len(near)} near miss(es); rule/model gap {gap}.")

    if likely_victim:
        headline = "Traced into one chain once - possible fraud victim, not a mule"
        settle = ("Contact the account holder: did they knowingly send this payment, "
                  "or were they deceived? A victim needs outreach, not a freeze.")
    elif cross:
        banks = sorted({c.get("bank") for c in ch.get("downstream", []) if c.get("bank")})
        headline = f"Repeated fast pass-through in a cross-bank chain, depth {depth}"
        settle = ("Inter-bank request for KYC and device/IP data on the downstream "
                  f"account(s){' at ' + ', '.join(banks) if banks else ''}; shared "
                  "devices across chain accounts would confirm a coordinated mule ring.")
    elif depth >= 3:
        headline = f"Relays money inside a single-bank chain, depth {depth}"
        settle = ("Device/IP and login overlap with the other accounts in the same "
                  "traced chain would confirm common control.")
    else:
        headline = f"{len(fired)} signals fired, {len(near)} near misses"
        settle = ("Whether the account holder can document the source of the "
                  "inflows and the purpose of the onward transfers.")

    return {
        "recommendation": rec,
        "confidence": conf,
        "headline": headline,
        "rationale": " ".join(parts),
        "what_would_settle_it": settle,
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
