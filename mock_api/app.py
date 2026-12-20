from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from datetime import datetime
from typing import Optional
import hashlib
import sys
import os

sys.path.append(os.path.dirname(__file__))
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ROOT not in sys.path:
    sys.path.append(_ROOT)
from db import (init_db, insert_transaction, insert_many,
                fetch_all_transactions, clear_transactions)
# Import the module explicitly: a bare "from generator import" resolves to
# either generator/generator.py or the generator/ folder depending on which
# was imported first in the process.
from generator.generator import (generate_dataset, ground_truth_summary,  # noqa: E402
                                 CITIES, CATEGORY_RISK)
import scoring  # noqa: E402

from detection.investigator import investigate, triage_queue  # noqa: E402
from detection.detector import SCORING_BANDS  # noqa: E402
from detection.streaming import replay as _stream_replay  # noqa: E402
from detection.graph import build_graph, SCOPES as GRAPH_SCOPES  # noqa: E402
from detection.evaluation import (evaluate_detection,  # noqa: E402
                                  OPERATING_POINTS, PRIMARY_OPERATING_POINT)

from frontend_api import router as frontend_router, warm_up  # noqa: E402


@asynccontextmanager
async def lifespan(_app):
    # Score before the first request; the frontend falls back to demo data
    # if a request takes longer than its timeout (15s by default).
    warm_up()
    yield


app = FastAPI(title="Mock UPI Gateway", lifespan=lifespan)
app.include_router(frontend_router)

# Allows the React dev server (localhost:5173 / :3000) and the deployed
# Vercel dashboard (production alias + hashed preview URLs) to call this API.
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000",
                   "http://127.0.0.1:5173", "http://127.0.0.1:3000"],
    allow_origin_regex=r"https://chakravyuh(-[a-zA-Z0-9]+)*\.vercel\.app",
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()


class Transaction(BaseModel):
    sender: str
    receiver: str
    amount: float
    type: str = "deposit"
    timestamp: Optional[str] = None
    is_scam: Optional[bool] = False
    scheme_id: Optional[str] = None
    category: Optional[str] = "p2p"
    city: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    sender_bank: Optional[str] = None
    receiver_bank: Optional[str] = None
    sender_role: Optional[str] = None
    receiver_role: Optional[str] = None
    sender_group: Optional[str] = None
    receiver_group: Optional[str] = None
    chain_id: Optional[str] = None


@app.get("/health")
def health():
    import db as _db
    if _db.IS_PG:
        storage = "postgres"
    elif os.environ.get("VERCEL"):
        storage = "temporary-sqlite (set DATABASE_URL)"
    else:
        storage = "sqlite"
    return {"status": "ok", "database": storage}


@app.post("/transaction")
def create_transaction(tx: Transaction):
    record = tx.dict()
    record["timestamp"] = record["timestamp"] or datetime.utcnow().isoformat()
    record["is_scam"] = int(record["is_scam"])

    # If a city was given but no coordinates, fill them in
    if record["city"] and record["lat"] is None:
        if record["city"] in CITIES:
            record["lat"], record["lon"] = CITIES[record["city"]]

    insert_transaction(record)
    scoring.invalidate()
    return {"stored": True, "transaction": record}


@app.get("/transactions")
def list_transactions():
    return fetch_all_transactions()


@app.delete("/transactions")
def reset_transactions():
    clear_transactions()
    scoring.invalidate()
    return {"cleared": True}


@app.get("/cities")
def list_cities():
    return {"cities": list(CITIES.keys())}


@app.get("/categories")
def list_categories():
    return {"categories": CATEGORY_RISK}


@app.post("/simulate")
def simulate(num_days: int = 14, normal_txns_per_day: int = 400,
             num_schemes: int = 3, mode: str = "mule", num_chains: int = 6,
             num_merchants: int = 10, num_payroll: int = 2,
             cross_bank_share: float = 0.67, seed: int = 42):
    """Generates a synthetic dataset and loads it into the gateway, as if it
    had streamed in from real payment traffic.

    mode="mule"  (default) FIN06 multi-bank dataset: planted mule chains,
                 legitimate merchant/payroll hubs, ordinary users. num_schemes
                 is ignored.
    mode="ponzi" the original V1 dataset (normal traffic + Ponzi rings).
    mode="both"  mule dataset plus num_schemes Ponzi rings.
    """
    if mode not in ("mule", "ponzi", "both"):
        raise HTTPException(status_code=400, detail="mode must be mule, ponzi or both")
    clear_transactions()
    kwargs = {}
    if mode in ("mule", "both"):
        kwargs = dict(num_chains=num_chains, num_merchants=num_merchants,
                      num_payroll=num_payroll, cross_bank_share=cross_bank_share,
                      seed=seed)
    data = generate_dataset(
        num_days=num_days,
        normal_txns_per_day=normal_txns_per_day,
        num_schemes=num_schemes,
        mode=mode,
        **kwargs,
    )
    for tx in data:
        tx["is_scam"] = int(tx["is_scam"])
    insert_many(data)
    scoring.invalidate()
    scam_count = sum(1 for t in data if t["is_scam"])
    return {
        "mode": mode,
        "loaded": len(data),
        "scam_labeled": scam_count,
        "scam_pct": round(scam_count / len(data) * 100, 1),
        "ground_truth": ground_truth_summary(data),
    }


# ---------------------------------------------------------------------------
# Mock VPA reputation service.
#
# IMPORTANT: this is NOT a real Paytm/PhonePe/NPCI API. No such public
# "is this VPA a scam" endpoint exists - their APIs are for merchants to
# accept payments and require full KYC onboarding. This endpoint simulates
# the SHAPE of a PSP-side reputation lookup so the integration pattern can be
# demonstrated honestly. Swap it for a real provider contract in production.
# ---------------------------------------------------------------------------

SUSPICIOUS_HANDLES = ["scheme-", "invest", "profit", "double", "earn", "daily"]
KNOWN_PSP_SUFFIXES = ["@upi", "@paytm", "@ybl", "@okaxis", "@ibl", "@apl"]


@app.get("/verify/{vpa}")
def verify_vpa(vpa: str):
    """Mock reputation check for a VPA. Deterministic (same VPA always gets
    the same answer) so demos are reproducible."""
    vpa_l = vpa.lower()

    valid_format = "@" in vpa_l and len(vpa_l.split("@")[0]) >= 2
    if not valid_format:
        raise HTTPException(status_code=400, detail="Malformed VPA")

    handle, _, suffix = vpa_l.partition("@")
    known_psp = any(vpa_l.endswith(s) for s in KNOWN_PSP_SUFFIXES)

    reasons = []
    score = 0

    for token in SUSPICIOUS_HANDLES:
        if token in handle:
            score += 40
            reasons.append(f"Handle contains high-risk keyword: '{token}'")
            break

    if not known_psp:
        score += 20
        reasons.append(f"Unrecognised PSP suffix: '@{suffix}'")

    # Deterministic pseudo-random component standing in for a real
    # reputation database lookup
    h = int(hashlib.sha256(vpa_l.encode()).hexdigest(), 16) % 100
    if h < 8:
        score += 35
        reasons.append("Appears on simulated community report list")

    score = min(score, 100)

    if score >= 60:
        verdict = "high_risk"
    elif score >= 30:
        verdict = "caution"
    else:
        verdict = "clean"
        if not reasons:
            reasons.append("No adverse signals in simulated registry")

    return {
        "vpa": vpa,
        "verdict": verdict,
        "reputation_score": score,
        "reasons": reasons,
        "source": "mock_reputation_service",
        "disclaimer": (
            "Simulated data. Not a real Paytm, PhonePe or NPCI lookup - no "
            "public API of that kind exists."
        ),
    }


# ---------------------------------------------------------------------------
# Scoring endpoints.
#
# Previously the detection pipeline (detection/features.py + detector.py)
# was only ever called in-process, directly from the Streamlit dashboard.
# These endpoints expose the same pipeline over HTTP for the React frontend.
# Purely additive - every endpoint above this point is unchanged.
# ---------------------------------------------------------------------------

def _clean_num(v):
    """NaN/inf are not valid JSON; collapse them to None."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    if f != f or f in (float("inf"), float("-inf")):
        return None
    return f


ACCOUNT_FIELDS = [
    "verdict", "confidence", "risk_score", "risk_tier", "rule_score",
    "ml_score", "ratio_consistency", "dominant_payout_ratio",
    "payout_ratio_match_count", "impossible_trips", "distinct_cities",
    "high_risk_txn_share", "median_hold_hours", "passthrough_ratio",
    "same_day_turnover", "new_counterparties_per_day", "fan_in_out_ratio",
    "is_scam",
    # FIN06 additions (purely additive - every field above is unchanged)
    "risk_score_100", "rule_score_100", "ml_score_100", "n_voting_reasons",
    "bank_id", "fan_in", "fan_out", "fan_spike_days", "pass_through_hours",
    "balance_retention_ratio", "drained_inflows", "chain_depth",
    "chain_banks", "cross_bank_flag", "chain_flows", "traced_chain_id",
    "role", "account_group", "is_mule",
]
STRING_FIELDS = {"verdict", "risk_tier", "bank_id", "traced_chain_id",
                 "role", "account_group"}
# Ground-truth fields: included so the demo can show labels next to
# verdicts, never used by the detector itself.
GROUND_TRUTH_FIELDS = {"is_scam", "is_mule", "role", "account_group"}


def _account_entry(acct, row, columns):
    entry = {"account": acct}
    for f in ACCOUNT_FIELDS:
        if f in columns:
            v = row[f]
            if f in STRING_FIELDS:
                entry[f] = None if (v is None or v != v) else v
            else:
                entry[f] = _clean_num(v)
    entry["reasons"] = list(row["reasons"]) if "reasons" in columns else []
    entry["reason_codes"] = list(row["reason_codes"]) if "reason_codes" in columns else []
    entry["reason_details"] = list(row["reason_details"]) if "reason_details" in columns else []
    return entry


@app.get("/accounts")
def list_accounts():
    """Every account, fully scored: rule + ML blended risk, verdict,
    confidence, numeric 0-100 score, machine-readable reason codes and the
    human-readable reasons behind the score. The frontend computes its own
    risk tier from risk_score against a user-adjustable threshold, matching
    the original dashboard's live threshold slider."""
    df, scored = scoring.get_scored()
    if scored is None:
        return {"accounts": [], "scoring": SCORING_BANDS}

    cols = set(scored.columns)
    out = [_account_entry(acct, row, cols) for acct, row in scored.iterrows()]
    return {"accounts": out, "scoring": SCORING_BANDS,
            "profile": scoring.PROFILE,
            "ground_truth_fields": sorted(GROUND_TRUTH_FIELDS)}


@app.get("/v1/accounts/{vpa}")
def get_account(vpa: str):
    """One account: score, verdict, reason codes with the value and threshold
    behind each, and every signal."""
    df, scored = scoring.get_scored()
    if scored is None or vpa not in scored.index:
        raise HTTPException(status_code=404, detail=f"{vpa} not found among scored accounts.")
    entry = _account_entry(vpa, scored.loc[vpa], set(scored.columns))
    entry["scoring"] = SCORING_BANDS
    return entry


@app.get("/metrics")
def get_metrics(threshold: float = 0.4):
    """Precision/recall/FPR against synthetic ground truth at a given
    threshold - same evaluate() the dashboard used for its headline stats."""
    _, scored = scoring.get_scored()
    if scored is None:
        return {}
    return scoring.evaluate(scored, threshold=threshold)


@app.get("/v1/evaluation")
def evaluation(operating_point: str = PRIMARY_OPERATING_POINT, top_n: int = 10):
    """Metrics panel: precision / recall / false-positive rate against the
    synthetic ground truth, at several operating points, plus legit-hub false
    positives and per-chain detection. operating_point picks which one the
    summary, hub and chain views use: verdict_yes (default),
    verdict_yes_or_maybe, score_ge_70, score_ge_40."""
    if operating_point not in OPERATING_POINTS:
        raise HTTPException(status_code=400,
                            detail=f"operating_point must be one of {sorted(OPERATING_POINTS)}")
    _, scored = scoring.get_scored()
    if scored is None:
        return {"available": False, "reason": "no data loaded"}
    return evaluate_detection(scored, operating_point=operating_point, top_n=top_n)


_replay_cache = {}


@app.get("/v1/stream/replay")
def stream_replay(checkpoints: int = 20, include_flagged: bool = True):
    """Windowed replay of the stream (ported from V2's streaming module):
    rescored at `checkpoints` points with the mule profile. Returns a
    timeline for animating detection, per-chain first-detection latency and
    the share of each chain's cash-out that was still preventable.

    Rebuilds features at every checkpoint, so the first call takes ~15s on
    the default dataset; results are cached until the data changes."""
    if not 2 <= checkpoints <= 50:
        raise HTTPException(status_code=400, detail="checkpoints must be 2-50")
    df, scored = scoring.get_scored()
    if scored is None:
        return {"available": False, "reason": "no data loaded"}
    key = (len(df), str(df["timestamp"].max()), checkpoints, scoring.PROFILE)
    if key not in _replay_cache:
        try:
            res = _stream_replay(df, checkpoints=checkpoints, profile=scoring.PROFILE)
        except ValueError as e:
            return {"available": False, "reason": str(e)}
        _replay_cache.clear()
        _replay_cache[key] = res
    res = _replay_cache[key]
    if not include_flagged:
        res = {**res, "timeline": [{k: v for k, v in p.items() if k != "flagged"}
                                   for p in res["timeline"]]}
    return {"available": True, **res}


@app.get("/v1/graph")
def graph(scope: str = "suspicious", account: Optional[str] = None,
          chain_id: Optional[str] = None, hops: int = 1,
          min_amount: Optional[float] = None, hub_neighbours: int = 8,
          aggregate: bool = False, max_edges: int = 5000):
    """Account/transaction network for a clickable graph view.

    scope=suspicious (default)  flagged accounts, every planted mule chain with
                                its money trail, and each legit hub with its
                                top counterparties
    scope=chain&chain_id=M1     one planted chain's laundering flow (or a
                                detected traced_chain_id)
    scope=account&account=X     ego network, `hops` deep
    scope=all                   everything (use aggregate=true)

    Nodes carry bank_id, verdict, 0-100 score, reason codes, a style_group
    (mule_chain / legit_hub / hub_cluster / flagged / victim / cash_out /
    other) and ground truth kept separate from the detector's view. Edges are
    transactions (amount, timestamp, cross_bank) or, with aggregate=true, one
    edge per sender->receiver pair with count and total."""
    if scope not in GRAPH_SCOPES:
        raise HTTPException(status_code=400, detail=f"scope must be one of {list(GRAPH_SCOPES)}")
    df, scored = scoring.get_scored()
    if scored is None:
        return {"nodes": [], "edges": [], "available": False}
    try:
        g = build_graph(df, scored, scope=scope, account=account, chain_id=chain_id,
                        hops=max(1, min(hops, 3)), min_amount=min_amount,
                        hub_neighbours=max(0, min(hub_neighbours, 50)),
                        aggregate=aggregate, max_edges=max(1, max_edges))
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e).strip("'\""))
    return {"available": True, **g}


@app.get("/sweep")
def threshold_sweep():
    """Precision/recall/FPR across a range of thresholds, to justify a
    chosen operating point."""
    _, scored = scoring.get_scored()
    if scored is None:
        return {"sweep": []}
    rows = []
    for t in [round(x * 0.05, 2) for x in range(4, 19)]:
        m = scoring.evaluate(scored, threshold=t)
        rows.append({
            "threshold": t,
            "precision": round(m.get("precision", 0), 3),
            "recall": round(m.get("recall", 0), 3),
            "fpr": round(m.get("fpr", 0), 3),
            "flagged": m.get("flagged", 0),
        })
    return {"sweep": rows}


@app.get("/diagnostics")
def diagnostics():
    df, scored = scoring.get_scored()
    if scored is None:
        return {"has_data": False}
    return {
        "has_data": True,
        "ground_truth_operators": int(scored["is_scam"].sum()) if "is_scam" in scored.columns else 0,
        "ground_truth_mules": int(scored["is_mule"].sum()) if "is_mule" in scored.columns else 0,
        "legit_hubs": int((scored["role"] == "legit_hub").sum()) if "role" in scored.columns else 0,
        "banks": sorted(scored["bank_id"].dropna().unique().tolist()) if "bank_id" in scored.columns else [],
        "profile": scoring.PROFILE,
        "geo_enrichment": bool(df["lat"].notna().any()) if "lat" in df.columns else False,
        "distinct_categories": int(df["category"].nunique()) if "category" in df.columns else 0,
        "feature_columns": len(scored.columns),
        "total_transactions": len(df),
        "total_accounts": len(scored),
    }


# ---------------------------------------------------------------------------
# Investigation agent endpoints.
#
# Wraps detection/investigator.py (ported from the v2 Streamlit build) over
# HTTP. The agent only ever produces an analyst-facing case note - it never
# returns or modifies a risk score, and it degrades to a deterministic
# template if GEMINI_API_KEY is unset or the Gemini call fails, so these
# endpoints always respond. Purely additive.
# ---------------------------------------------------------------------------

class TriageRequest(BaseModel):
    verdict: str = "MAYBE"
    limit: Optional[int] = None


def _peer_reference(scored):
    confirmed = scored[scored["verdict"] == "YES"] if "verdict" in scored.columns else None
    return confirmed.index[0] if confirmed is not None and len(confirmed) else None


@app.post("/v1/investigate/{vpa}")
def investigate_account(vpa: str):
    """Mode C: on-demand deep-dive on one account. Returns a case note; the
    account's risk score is unchanged."""
    df, scored = scoring.get_scored()
    if scored is None:
        raise HTTPException(status_code=404, detail="No scored data. Load transactions first.")
    if vpa not in scored.index:
        raise HTTPException(status_code=404, detail=f"{vpa} not found among scored accounts.")

    note = investigate(scored, vpa, df=df, peer_reference=_peer_reference(scored))
    return note


@app.post("/v1/triage")
def triage(req: TriageRequest = TriageRequest()):
    """Mode A: batch-triage the ambiguous (MAYBE, by default) queue into a
    ranked work list. Capped server-side to stay under the Gemini free-tier
    rate limit - see BATCH_SIZE in detection/investigator.py."""
    df, scored = scoring.get_scored()
    if scored is None:
        return {"notes": []}
    if "verdict" not in scored.columns:
        raise HTTPException(status_code=400, detail="Scored accounts have no verdict column.")

    notes = triage_queue(scored, df=df, verdict=req.verdict, limit=req.limit,
                          peer_reference=_peer_reference(scored))
    return {"notes": notes}
