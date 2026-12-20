"""/api adapter: the detector's output in the shapes the React frontend expects.

Translation only. Nothing here scores an account or changes a verdict:

  verdicts   YES / MAYBE / NO        -> CONFIRMED / REVIEW / CLEAR
  banks      BANK_A..BANK_E          -> the frontend's five (fictional) names
  accounts   UPI IDs                 -> ACC-<bank>-<number> display IDs
  time       the dataset's own dates -> shifted by whole days so the newest
                                        transaction is the most recent past one

Verdicts, scores, chains and account types come from the detector, never from
the planted ground truth. Only /api/metrics (and the false positive rate in
/api/summary) compares against the labels.
"""

import hashlib
import math
import re
import threading
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Literal

import networkx as nx
import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

import scoring
from db import fetch_feedback, insert_feedback
from detection.evaluation import _label, confusion
from detection.features import MIN_TRACE_AMOUNT, UNDRAINED_HOURS, sink_accounts
from detection.investigator import investigate, triage_queue

router = APIRouter(prefix="/api", tags=["frontend"])

VERDICTS = {"YES": "CONFIRMED", "MAYBE": "REVIEW", "NO": "CLEAR"}
# backend bank -> (name shown, code in account IDs, number of the bank's
# highest-risk account). The frontend's landing page links to these five IDs.
BANKS = {
    "BANK_A": ("Northfield Bank", "NF", 20417),
    "BANK_B": ("Sahyog Co-op Bank", "SC", 20544),
    "BANK_C": ("Meridian Bank", "MB", 20671),
    "BANK_D": ("Kaveri Bank", "KB", 20798),
    "BANK_E": ("Lakeshore Bank", "LS", 20925),
}
UNKNOWN_BANK = ("Unknown bank", "XX", 20000)

# Two flagged accounts are in the same chain if one paid the other at least
# this often, at least this much each time.
CHAIN_MIN_REPEATS = 2
CHAIN_MIN_AMOUNT = 5000.0
# Transfers further apart than this belong to separate runs of a chain
RUN_GAP = timedelta(hours=12)
# Counterparties on either side that make an unflagged account a business hub
HUB_COUNTERPARTIES = 50
# The live feed opens on the busiest stretch of this many transfers
FEED_WINDOW = 200

LABELS = {
    "RAPID_PASSTHROUGH": "Rapid pass-through",
    "LOW_BALANCE_RETENTION": "Low balance retention",
    "FAN_IN_FAN_OUT_SPIKE": "Fan-in / fan-out spike",
    "PASSTHROUGH_RATIO": "Money in equals money out",
    "SAME_DAY_TURNOVER": "Same-day turnover",
    "HIGH_RISK_CATEGORY": "High-risk categories",
}


def _rupees(x):
    """Indian digit grouping, matching the frontend's en-IN formatting."""
    s = str(int(round(x)))
    if len(s) <= 3:
        return "₹" + s
    head, tail = s[:-3], s[-3:]
    head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head)
    return f"₹{head},{tail}"


def _duration(hours):
    if hours >= UNDRAINED_HOURS:
        return "not within the data"
    if hours < 1:
        return f"{round(hours * 60)} minutes"
    return f"{hours:.1f} hours" if hours < 48 else f"{hours / 24:.1f} days"


class View:
    """Lookups shared by every endpoint, built once per scored dataset."""

    def __init__(self, df, scored):
        self.scored = scored
        sinks = sink_accounts(df)

        newest = df["timestamp"].max().to_pydatetime()
        self.shift = timedelta(days=math.floor((datetime.now() - newest) / timedelta(days=1)))

        self.ids = self._display_ids(scored)
        self.vpas = {d: v for v, d in self.ids.items()}
        self.lower = {v.lower(): v for v in scored.index}

        self.df = df
        # Transfers between accounts; cash withdrawals have no receiving account
        self.moves = df[~df["receiver"].isin(sinks)].reset_index(drop=True)
        self.cash = df[df["receiver"].isin(sinks)]

        self.chain_of = self._chains()
        self.members = defaultdict(list)
        for v in scored.index:                      # highest risk first
            if v in self.chain_of:
                self.members[self.chain_of[v]].append(v)

        clear = scored["verdict"] == "NO"
        self.merchants = scored[clear & (scored["fan_in"] >= HUB_COUNTERPARTIES)]
        self.hubs = scored[clear & ((scored["fan_in"] >= HUB_COUNTERPARTIES)
                                    | (scored["fan_out"] >= HUB_COUNTERPARTIES))]
        self.alerted_out = self.moves[
            self.moves["sender"].isin(scored.index[scored["verdict"] == "YES"])
            & (self.moves["amount"] >= MIN_TRACE_AMOUNT)]

    # -- identity ----------------------------------------------------------
    @staticmethod
    def _display_ids(scored):
        ids, used = {}, set()
        for bank, group in scored.groupby(scored["bank_id"].fillna(""), sort=True):
            _, code, anchor = BANKS.get(bank, UNKNOWN_BANK)
            ids[group["risk_score"].idxmax()] = f"ACC-{code}-{anchor}"
            used.add((code, anchor))
        for vpa in sorted(set(scored.index) - set(ids)):
            code = BANKS.get(scored.at[vpa, "bank_id"], UNKNOWN_BANK)[1]
            n = int(hashlib.sha256(vpa.encode()).hexdigest(), 16) % 70000 + 30000
            while (code, n) in used:
                n = n + 1 if n < 99999 else 30000
            used.add((code, n))
            ids[vpa] = f"ACC-{code}-{n}"
        return ids

    def resolve(self, account_id):
        """Display ID or UPI ID, any case -> UPI ID."""
        key = account_id.strip()
        vpa = self.vpas.get(key.upper()) or self.lower.get(key.lower())
        if vpa is None:
            raise HTTPException(status_code=404, detail=f"Account {key} not found")
        return vpa

    def bank(self, vpa):
        return BANKS.get(self.scored.at[vpa, "bank_id"], UNKNOWN_BANK)[0]

    def score(self, vpa):
        return int(round(self.scored.at[vpa, "risk_score_100"]))

    def verdict(self, vpa):
        return VERDICTS[self.scored.at[vpa, "verdict"]]

    def time(self, ts):
        return (ts.to_pydatetime() + self.shift).astimezone().isoformat(timespec="milliseconds")

    def public_text(self, text):
        """Case notes name UPI IDs and BANK_x codes; show the display names."""
        text = re.sub(r"[\w.\-]+@\w+", lambda m: self.ids.get(m.group(0), m.group(0)), str(text))
        return re.sub(r"\bBANK_[A-E]\b", lambda m: BANKS[m.group(0)][0], text)

    # -- chains ------------------------------------------------------------
    def _chains(self):
        s = self.scored
        suspects = set(s.index[(s["verdict"] == "YES")
                               | ((s["verdict"] == "MAYBE") & (s["chain_depth"] >= 3)
                                  & (s["chain_flows"] >= 2))])
        m = self.moves
        pairs = m[m["sender"].isin(suspects) & m["receiver"].isin(suspects)
                  & (m["amount"] >= CHAIN_MIN_AMOUNT)].groupby(["sender", "receiver"]).size()
        g = nx.Graph()
        g.add_edges_from(pairs[pairs >= CHAIN_MIN_REPEATS].index)
        groups = sorted(nx.connected_components(g),
                        key=lambda c: (-s.loc[list(c), "risk_score"].max(), min(c)))
        return {v: f"CH-{i}" for i, c in enumerate(groups, 1) for v in c}

    def chain_moves(self, chain):
        members = self.members[chain]
        m = self.moves
        return m[m["sender"].isin(members) & m["receiver"].isin(members)
                 & (m["amount"] >= MIN_TRACE_AMOUNT)].sort_values("timestamp")

    # -- wording -----------------------------------------------------------
    def top_reason(self, vpa):
        details = self.scored.at[vpa, "reason_details"]
        if not details:
            return "ANOMALY_SCORE"
        return max(details, key=lambda d: (d["counts_toward_verdict"], d["weight"]))["code"]

    def explain(self, vpa, code, default):
        r = self.scored.loc[vpa]
        if code == "RAPID_PASSTHROUGH":
            return f"80% of a typical payment in has left again within {_duration(r['pass_through_hours'])}."
        if code == "LOW_BALANCE_RETENTION":
            return f"{r['balance_retention_ratio']:.0%} of incoming money is still there 24 hours later."
        if code.startswith("CROSS_BANK_CHAIN"):
            return (f"Money traced over {int(r['chain_depth'])} hops through "
                    f"{int(r['chain_banks'])} banks.")
        if code.startswith("CHAIN_DEPTH"):
            return (f"Relayed money in a chain of {int(r['chain_depth'])} hops, "
                    f"{int(r['chain_flows'])} separate times.")
        return default.rstrip(".") + "."

    def label(self, code):
        if code.startswith("CROSS_BANK_CHAIN"):
            return "Cross-bank chain"
        if code.startswith("CHAIN_DEPTH"):
            return "Repeated chain relay"
        return LABELS.get(code, code.replace("_", " ").capitalize())

    def reasons(self, vpa):
        """Reasons with the points each adds to the 0-100 score.

        score = 60% rules + 40% anomaly model, so the points add up to it
        (give or take rounding)."""
        r = self.scored.loc[vpa]
        details = r["reason_details"]
        if not details:
            return []
        total = sum(d["weight"] for d in details)
        scale = 60 * float(r["rule_score"]) / total if total else 0
        out = [{"code": d["code"], "label": self.label(d["code"]),
                "explanation": self.explain(vpa, d["code"], d["description"]),
                "contribution": int(round(d["weight"] * scale))}
               for d in sorted(details, key=lambda d: -d["weight"])]
        out.append({"code": "ANOMALY_SCORE", "label": "Anomaly model",
                    "explanation": "How unusual this account is compared with all others.",
                    "contribution": int(round(40 * float(r["ml_score"])))})
        return out

    def alert(self, vpa, alert_id, ts, message):
        return {"id": alert_id, "account_id": self.ids[vpa], "bank": self.bank(vpa),
                "verdict": self.verdict(vpa), "risk_score": self.score(vpa),
                "top_reason": self.top_reason(vpa), "message": message,
                "timestamp": self.time(ts)}

    def profile(self, rows):
        """Median behaviour of one or more accounts. Pass-through is null when
        the money never left within the dataset."""
        hours = float(rows["pass_through_hours"].median())
        return {
            "fan_in": int(rows["fan_in"].median()),
            "fan_out": int(rows["fan_out"].median()),
            "retention_ratio": round(float(rows["balance_retention_ratio"].median()), 2),
            "avg_passthrough_minutes": None if hours >= UNDRAINED_HOURS else int(round(hours * 60)),
            "counterparties": int(round(pd.Series(
                [self.counterparties(v) for v in rows.index]).median())),
        }

    def counterparties(self, vpa):
        m = self.moves
        return len(set(m.loc[m["sender"] == vpa, "receiver"])
                   | set(m.loc[m["receiver"] == vpa, "sender"]))


_lock = threading.Lock()
_view = None


def get_view():
    """The current view. Locked so the page's parallel first requests trigger
    one scoring run instead of one each."""
    global _view
    with _lock:
        df, scored = scoring.get_scored()
        if scored is None:
            raise HTTPException(status_code=503,
                                detail="No dataset loaded. Run POST /simulate first.")
        if _view is None or _view.scored is not scored:
            _view = View(df, scored)
        return _view


def warm_up():
    """Score the stored dataset before the first request arrives."""
    try:
        get_view()
    except HTTPException:
        pass            # empty database: nothing to warm


# ---------------------------------------------------------------------------
@router.get("/summary")
def summary():
    v = get_view()
    s, m = v.scored, v.moves
    buckets = (s["risk_score_100"] // 20).clip(0, 4).astype(int).value_counts()
    cross = m[m["sender_bank"] != m["receiver_bank"]]
    flows = cross.groupby(["sender_bank", "receiver_bank"])["amount"].sum()
    last_hour = v.alerted_out["timestamp"] > v.df["timestamp"].max() - timedelta(hours=1)
    return {
        "accounts_monitored": len(s),
        "banks_connected": int(s["bank_id"].nunique()),
        "active_mule_chains": len(v.members),
        # Last hour of the dataset's own clock
        "alerts_last_hour": int(last_hour.sum()),
        "false_positive_rate": metrics()["false_positive_rate"],
        "risk_distribution": [
            {"bucket": f"{i * 20}–{100 if i == 4 else i * 20 + 19}",
             "count": int(buckets.get(i, 0))} for i in range(5)],
        "bank_flows": [
            {"from_bank": BANKS.get(a, UNKNOWN_BANK)[0], "to_bank": BANKS.get(b, UNKNOWN_BANK)[0],
             "amount": int(round(amt))}
            for (a, b), amt in flows.sort_values(ascending=False).items()],
    }


@router.get("/alerts")
def alerts(limit: int = Query(20, ge=1, le=200)):
    """One alert per flagged account, most recent activity first."""
    v = get_view()
    s = v.scored
    flagged = s.index[s["verdict"] != "NO"]
    sent = v.df[v.df["sender"].isin(flagged)].groupby("sender")["timestamp"].max()
    rows = []
    for vpa in flagged:
        ts = sent.get(vpa)
        if ts is None:
            ts = v.df.loc[v.df["receiver"] == vpa, "timestamp"].max()
        code = v.top_reason(vpa)
        detail = next((d["description"] for d in s.at[vpa, "reason_details"]
                       if d["code"] == code), "Unusual activity")
        rows.append((ts, v.alert(vpa, "AL-" + v.ids[vpa], ts, v.explain(vpa, code, detail))))
    rows.sort(key=lambda r: r[0], reverse=True)
    return [a for _, a in rows[:limit]]


@router.get("/graph")
def graph():
    """Flagged accounts, the accounts that paid most into each chain, and
    business hubs with their largest customers. One edge per pair of accounts:
    their most recent transfer."""
    v = get_view()
    s, m = v.scored, v.moves[v.moves["amount"] >= MIN_TRACE_AMOUNT]
    keep = set(s.index[s["verdict"] != "NO"]) | set(v.hubs.index)

    def largest(rows, side, n):
        return list(rows.groupby(side)["amount"].sum().nlargest(n).index)

    for members in list(v.members.values()):
        keep |= set(largest(m[m["receiver"].isin(members) & ~m["sender"].isin(members)], "sender", 4))
    for hub in v.hubs.index:
        keep |= set(largest(m[m["receiver"] == hub], "sender", 3))
        keep |= set(largest(m[m["sender"] == hub], "receiver", 3))

    hubs = set(v.hubs.index)
    edges = (m[m["sender"].isin(keep) & m["receiver"].isin(keep) & (m["sender"] != m["receiver"])]
             .sort_values("timestamp").drop_duplicates(["sender", "receiver"], keep="last"))
    return {
        "nodes": [{
            "id": v.ids[a], "bank": v.bank(a),
            "type": "mule" if s.at[a, "verdict"] == "YES" else "hub" if a in hubs else "normal",
            "risk_score": v.score(a), "verdict": v.verdict(a), "chain_id": v.chain_of.get(a),
        } for a in s.index if a in keep],
        "edges": [{
            "source": v.ids[t.sender], "target": v.ids[t.receiver],
            "amount": int(round(t.amount)), "timestamp": v.time(t.timestamp),
            "cross_bank": t.sender_bank != t.receiver_bank,
        } for t in edges.itertuples()],
    }


def _trail(v, vpa, limit=12):
    """Chain accounts: the latest run of the chain that this account took part
    in. Others: their latest transfers. Oldest first."""
    chain = v.chain_of.get(vpa)
    if chain:
        rows = v.chain_moves(chain)
        run = (rows["timestamp"].diff() > RUN_GAP).cumsum()
        mine = run[(rows["sender"] == vpa) | (rows["receiver"] == vpa)]
        rows = rows[run == mine.iloc[-1]].head(limit)
    else:
        m = v.moves
        rows = m[(m["sender"] == vpa) | (m["receiver"] == vpa)].sort_values("timestamp").tail(8)
    gaps = rows["timestamp"].diff().dt.total_seconds().fillna(0) / 60
    return [{"from": v.ids[t.sender], "to": v.ids[t.receiver], "amount": int(round(t.amount)),
             "timestamp": v.time(t.timestamp), "from_bank": v.bank(t.sender),
             "to_bank": v.bank(t.receiver), "gap_minutes": int(round(gap))}
            for t, gap in zip(rows.itertuples(), gaps)]


@router.get("/accounts/{account_id}")
def account(account_id: str):
    v = get_view()
    vpa = v.resolve(account_id)
    mine = v.profile(v.scored.loc[[vpa]])
    return {
        "id": v.ids[vpa], "bank": v.bank(vpa), "verdict": v.verdict(vpa),
        "risk_score": v.score(vpa), "trail": _trail(v, vpa), "profile": mine,
        "merchant_baseline": (v.profile(v.merchants) if len(v.merchants)
                              else dict.fromkeys(mine)),
        "reasons": v.reasons(vpa),
    }


def _longest_path(rows):
    """Longest sequence of transfers where each is sent by the account that
    received the one before it."""
    best = []
    for t in rows.itertuples():
        before = [p for p in best if p[-1].receiver == t.sender and p[-1].timestamp < t.timestamp]
        best.append(max(before, key=len, default=[]) + [t])
    return max(best, key=len)


@router.get("/case-study")
def case_study():
    """The landing page's example: from the latest run of each detected chain,
    the path through the most banks. Runs that are one straight line come
    first, then larger amounts. These are the transfers the linked accounts
    show in their money trail."""
    v = get_view()
    options = []
    for chain, members in v.members.items():
        rows = v.chain_moves(chain)
        latest = rows[rows["timestamp"] > rows["timestamp"].max() - RUN_GAP]
        path = _longest_path(latest)
        accounts = [path[0].sender] + [t.receiver for t in path]
        banks = len({v.bank(a) for a in accounts})
        options.append(((banks, len(path) == len(latest), path[0].amount), chain, path, accounts))
    if not options:
        raise HTTPException(status_code=404, detail="No chains detected in this dataset")
    (banks, _, _), chain, path, accounts = max(options, key=lambda o: o[0])
    first, last = path[0], path[-1]
    cash = v.cash[(v.cash["sender"] == last.receiver) & (v.cash["timestamp"] > last.timestamp)
                  & (v.cash["timestamp"] <= last.timestamp + RUN_GAP)]
    return {
        "chain_id": chain, "banks": banks, "transfers": len(path),
        "accounts": [{"id": v.ids[a], "bank": v.bank(a)} for a in accounts],
        "first_amount": int(round(first.amount)), "last_amount": int(round(last.amount)),
        "minutes": int(round((last.timestamp - first.timestamp).total_seconds() / 60)),
        "cash_out": int(round(cash["amount"].sum())),
    }


# ---------------------------------------------------------------------------
class InvestigateRequest(BaseModel):
    target_type: Literal["account", "chain", "triage"]
    target_id: str = "all"


NEXT_ACTION = {"escalate": "Escalate for analyst review.",
               "dismiss": "Continue monitoring.",
               "needs_more_data": "Gather more evidence before deciding."}


def _note_step(v, vpa, note):
    by = "Gemini" if note.get("source") == "model" else "Rule-based template"
    return {"tool": "Case note · " + v.ids[vpa],
            "finding": v.public_text(note.get("headline", "No headline")),
            "impact": "Written by: " + by}


@router.post("/investigate")
def run_investigation(req: InvestigateRequest):
    """Case report for an account, a chain, or the flagged queue. The verdict
    and score are always the detector's; the agent only writes the note."""
    v = get_view()
    s = v.scored
    confirmed = s.index[s["verdict"] == "YES"]
    peer = confirmed[0] if len(confirmed) else None

    if req.target_type == "triage":
        targets = list(s.index[s["verdict"] != "NO"])
        n_yes = len(confirmed)
        if not targets:
            raise HTTPException(status_code=404, detail="No flagged accounts")
        notes = triage_queue(s, df=v.df, verdict="MAYBE", peer_reference=peer)
        lead = targets[0]
        return {
            "steps": [{"tool": "Flagged queue", "finding": f"{len(targets)} accounts flagged",
                       "impact": f"{n_yes} confirmed, {len(targets) - n_yes} for review"}]
                     + [_note_step(v, n["account"], n) for n in notes],
            "report": {
                "summary": f"{len(targets)} accounts are flagged across {len(v.members)} chains. "
                           f"Highest risk: {v.ids[lead]} at {v.bank(lead)}.",
                "evidence": [f"{v.ids[n['account']]}: {v.public_text(n['rationale'])}" for n in notes],
                "verdict": v.verdict(lead), "risk_score": v.score(lead),
                "next_action": "Act on confirmed accounts first, then work through the review queue.",
            },
        }

    if req.target_type == "chain":
        chain = req.target_id.strip().upper()
        members = v.members.get(chain)
        if not members:
            raise HTTPException(status_code=404, detail=f"Chain {req.target_id} not found")
        lead = members[0]
        banks = sorted({v.bank(a) for a in members})
        moved = v.chain_moves(chain)
        steps = [{"tool": "Chain lookup", "finding": f"{len(members)} linked accounts",
                  "impact": f"{len(banks)} bank{'s' if len(banks) > 1 else ''}"},
                 {"tool": "Money trace",
                  "finding": f"{len(moved)} transfers between members",
                  "impact": _rupees(moved["amount"].sum()) + " relayed"}]
        summary_text = (f"{chain} links {len(members)} flagged accounts at {', '.join(banks)}. "
                        f"Its highest-risk account is {v.ids[lead]}.")
    else:
        lead = v.resolve(req.target_id)
        members = [lead]
        r = s.loc[lead]
        steps = [{"tool": "Account lookup", "finding": f"{v.ids[lead]} at {v.bank(lead)}",
                  "impact": f"{v.verdict(lead)}, {v.score(lead)}/100"},
                 {"tool": "Money trace",
                  "finding": f"{int(r['fan_in'])} senders, {int(r['fan_out'])} receivers",
                  "impact": "Member of " + v.chain_of[lead] if lead in v.chain_of
                            else "Not part of a detected chain"}]
        summary_text = None

    cash = v.cash.loc[v.cash["sender"].isin(members), "amount"]
    if len(cash):
        steps.append({"tool": "Cash-out check", "finding": f"{len(cash)} cash withdrawals",
                      "impact": _rupees(cash.sum()) + " withdrawn"})
    note = investigate(s, lead, df=v.df, peer_reference=peer)
    steps.append(_note_step(v, lead, note))
    return {
        "steps": steps,
        "report": {
            "summary": summary_text or f"{v.ids[lead]}: {v.public_text(note.get('headline', ''))}.",
            "evidence": [v.public_text(note.get("rationale", ""))]
                        + [r["explanation"] for r in v.reasons(lead) if r["code"] != "ANOMALY_SCORE"],
            "verdict": v.verdict(lead), "risk_score": v.score(lead),
            "next_action": (NEXT_ACTION.get(note.get("recommendation"), "Refer for analyst review.")
                            + " " + v.public_text(note.get("what_would_settle_it", ""))).strip(),
        },
    }


# ---------------------------------------------------------------------------
@router.get("/crypto/flows")
def crypto_flows():
    """Where each detected mule chain's money leaves the banking system.

    The dataset records these exits as cash-out transfers and has no wallet
    data, so each chain's exit is shown as one off-ramp wallet. The wallet
    address is simulated (derived from the chain); the amounts, timing and
    risk come from the stored transfers and scores."""
    v = get_view()
    end = v.df["timestamp"].max().normalize()
    days = [end - timedelta(days=i) for i in range(5, -1, -1)]
    wallets, links = [], []
    for chain in sorted(v.members, key=lambda c: int(c.split("-")[1])):
        members = v.members[chain]
        out = v.cash[v.cash["sender"].isin(members)]
        if out.empty:
            continue
        address = "0x" + hashlib.sha256(("offramp:" + chain + ":" + ",".join(sorted(members)))
                                        .encode()).hexdigest()[:40]
        per_day = out.groupby(out["timestamp"].dt.normalize())["amount"].sum()
        wallets.append({
            "address": address,
            "chain_id": chain,
            "risk_score": max(v.score(m) for m in members),
            "tags": ["Off-ramp", chain],
            "activity": [int(round(per_day.get(d, 0.0))) for d in days],
            "total_in": int(round(out["amount"].sum())),
            "simulated_address": True,
        })
        for sender, amount in out.groupby("sender")["amount"].sum().sort_values(ascending=False).items():
            links.append({"source": v.ids[sender], "target": address,
                          "amount": int(round(amount)), "known": True})
        if len(wallets) == 3:
            break
    return {"wallets": wallets, "links": links}


@router.get("/false-positives")
def false_positives():
    """Busy business accounts the detector cleared, and the analyst log."""
    v = get_view()
    m = v.moves
    cleared = []
    for vpa, r in v.hubs.iterrows():
        inflow = m[m["receiver"] == vpa]
        if r["fan_in"] >= HUB_COUNTERPARTIES:
            kind = f"{inflow['category'].mode().iloc[0].capitalize()} merchant"
            why = (f"Keeps {r['balance_retention_ratio']:.0%} of incoming money after 24 hours")
        else:
            kind = "Bulk payer"
            why = f"Pays {int(r['fan_out'])} accounts but does not relay money repeatedly"
        cleared.append({"account_id": v.ids[vpa], "bank": v.bank(vpa), "type": kind,
                        "volume": int(round(inflow["amount"].sum())), "reason_cleared": why})
    cleared.sort(key=lambda c: -c["volume"])
    return {"cleared": cleared, "feedback_log": fetch_feedback()}


class FeedbackRequest(BaseModel):
    account_id: str
    action: Literal["CLEAR", "CONFIRMED"]
    note: str = Field(min_length=1, max_length=2000)


@router.post("/feedback")
def feedback(req: FeedbackRequest):
    """Store an analyst decision. It is a record only: scores do not change."""
    v = get_view()
    return insert_feedback({
        "account_id": v.ids[v.resolve(req.account_id)], "action": req.action,
        "note": req.note.strip(), "by": "Analyst",
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds")})


@router.get("/metrics")
def metrics():
    """Detector against the planted labels. Headline numbers and the confusion
    matrix are for CONFIRMED verdicts; `thresholds` sweeps the risk score."""
    v = get_view()
    s = v.scored
    y, _ = _label(s)

    def rates(mask, predicted):
        c = confusion(y[mask], predicted[mask])
        return c, {"precision": c["precision"], "recall": c["recall"],
                   "fpr": c["false_positive_rate"]}

    everyone = pd.Series(True, index=s.index)
    flagged = s["verdict"] == "YES"
    c, top = rates(everyone, flagged)
    return {
        "precision": top["precision"], "recall": top["recall"],
        "false_positive_rate": top["fpr"],
        "confusion": {"tp": c["true_positives"], "fp": c["false_positives"],
                      "fn": c["false_negatives"], "tn": c["true_negatives"]},
        "thresholds": [{"threshold": t, **rates(everyone, s["risk_score_100"] >= t)[1]}
                       for t in range(101)],
        "per_bank": [{"bank": name, **rates(s["bank_id"] == bank, flagged)[1]}
                     for bank, (name, _, _) in BANKS.items() if (s["bank_id"] == bank).any()],
    }


# ---------------------------------------------------------------------------
@router.get("/feed")
def feed(after: int = Query(-1, ge=-1), limit: int = Query(200, ge=1, le=500)):
    """Stored transfers in order, for the live feed to replay.

    `after` is the previous response's `next`. Omit it to start at the
    stretch with the most transfers out of confirmed accounts; after the last transfer the
    feed starts again from the first. `suspicious` means a transfer of at least
    Rs 2,000 sent by an account whose verdict (on the full dataset) is CONFIRMED."""
    v = get_view()
    m = v.moves
    if after < 0:
        flagged = pd.Series(m.index.isin(v.alerted_out.index), index=m.index)
        ahead = flagged[::-1].rolling(FEED_WINDOW, min_periods=1).sum()[::-1]
        start = int(ahead.idxmax())
    else:
        start = after % len(m)
    rows = m.iloc[start:start + limit]
    out = []
    for t in rows.itertuples():
        suspicious = t.Index in v.alerted_out.index
        out.append({
            "id": f"TX-{t.id}", "from_account": v.ids[t.sender], "to_account": v.ids[t.receiver],
            "from_bank": v.bank(t.sender), "to_bank": v.bank(t.receiver),
            "amount": int(round(t.amount)), "timestamp": v.time(t.timestamp),
            "suspicious": suspicious,
            "alert": v.alert(t.sender, f"LIVE-{t.id}", t.timestamp,
                             f"{_rupees(t.amount)} sent on by an account that usually moves money "
                             f"within {_duration(v.scored.at[t.sender, 'pass_through_hours'])}.")
                     if suspicious else None,
        })
    return {"transactions": out, "next": (start + len(rows)) % len(m)}
