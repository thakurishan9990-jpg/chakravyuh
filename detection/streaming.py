"""Streaming detection: how early would we have caught each mule chain?

Ported from the V2 build (which tracked Ponzi operators). Batch scoring
answers "is this account a mule". It cannot answer "when did we know", which
is the question that matters operationally: money caught while it is still
inside the chain can be frozen; money already withdrawn as cash is gone.

This module replays the transaction stream in chronological order and
re-scores at checkpoints, recording when each planted chain - and each mule
in it - first reaches a YES verdict, and how much of the chain's money had
already left as cash by then.

METHOD, STATED PLAINLY (unchanged from V2):
    This is a windowed replay, not an incremental state machine. At each
    checkpoint the feature matrix is rebuilt from all transactions seen so
    far, using the same functions as batch detection. That is slower per
    checkpoint than maintaining running state, but it reuses the tested
    detection path exactly - so the latency numbers describe the detector
    that actually ships, not a reimplementation of it.

    The scorer runs the mule profile: pass-through velocity, balance
    retention, fan-in/fan-out, chain depth and cross-bank movement. The V1
    payout-ratio signals are context only.

Run:  PYTHONPATH=. python3 detection/streaming.py
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pandas as pd  # noqa: E402

from detection.features import build_txn_graph, build_feature_matrix  # noqa: E402
from detection.detector import score_accounts, DEFAULT_PROFILE  # noqa: E402


def mule_targets(df):
    """Ground-truth mule accounts grouped by planted chain: {chain: [accts]}."""
    out = {}
    for side in ("sender", "receiver"):
        role_col, group_col = f"{side}_role", f"{side}_group"
        if role_col not in df.columns or group_col not in df.columns:
            continue
        m = df[df[role_col] == "mule"]
        for acct, grp in zip(m[side], m[group_col]):
            out.setdefault(grp, set()).add(acct)
    return {k: sorted(v) for k, v in sorted(out.items())}


def infer_ponzi_operators(df):
    """V2 fallback for Ponzi data: the account party to most rows of each
    scheme is its operator."""
    if "scheme_id" not in df.columns:
        return {}
    rows = df[df.scheme_id.notna() & (df.scheme_id.astype(str).str.lower() != "none")]
    out = {}
    for sid, grp in rows.groupby("scheme_id"):
        counts = pd.concat([grp.sender, grp.receiver]).value_counts()
        if len(counts):
            out[sid] = [counts.index[0]]
    return out


def _cash_out(df, accts):
    if "type" not in df.columns or not len(accts):
        return 0.0
    w = df[(df["type"] == "withdrawal") & df["sender"].isin(accts)]
    return float(w["amount"].sum())


def _victim_inflow(df, accts):
    """Money paid INTO the chain by non-chain accounts (fraud proceeds)."""
    inflow = df[df["receiver"].isin(accts) & ~df["sender"].isin(accts)]
    if "chain_id" in df.columns:
        inflow = inflow[inflow["chain_id"].notna()]
    return float(inflow["amount"].sum()), int(inflow["sender"].nunique())


def replay(df, checkpoints=20, min_transactions=100, profile=DEFAULT_PROFILE,
           progress=None):
    """Replay the stream and record when each chain / mule reaches YES.

    Returns a JSON-safe dict:
      timeline  one entry per checkpoint: stream position, YES / MAYBE counts,
                mules caught, legit hubs flagged, false positives, and the
                accounts flagged so far (for animating a graph)
      chains    per planted chain: first checkpoint any member hit YES, cash
                already withdrawn by then vs in total
      accounts  per mule: first MAYBE and first YES checkpoint
    """
    d = df.sort_values("timestamp").reset_index(drop=True)
    n = len(d)
    if n == 0:
        raise ValueError("empty stream")

    targets = mule_targets(d)
    target_kind = "mule_chain"
    if not targets:
        targets = infer_ponzi_operators(d)
        target_kind = "ponzi_operator"
    if not targets:
        raise ValueError("No ground-truth targets (mule chains or Ponzi "
                         "schemes) in this data to track.")
    tracked = {a for accts in targets.values() for a in accts}

    start = min(min_transactions, n // 4)
    cuts = sorted({min(int(start + (n - start) * (i + 1) / checkpoints), n)
                   for i in range(checkpoints)})

    ts_all = pd.to_datetime(d["timestamp"])
    t0 = ts_all.min()

    timeline = []
    first_yes = {a: None for a in tracked}
    first_maybe = {a: None for a in tracked}

    for i, cut in enumerate(cuts, 1):
        window = d.iloc[:cut]
        try:
            scored = score_accounts(
                build_feature_matrix(window, build_txn_graph(window)),
                profile=profile)
        except Exception:
            continue

        now = ts_all.iloc[cut - 1]
        elapsed_days = round((now - t0).total_seconds() / 86400, 2)
        point = {"checkpoint": i, "transactions_seen": int(cut),
                 "share_of_stream": round(cut / n, 3),
                 "elapsed_days": elapsed_days, "as_of": str(now)}

        yes = scored["verdict"] == "YES"
        maybe = scored["verdict"] == "MAYBE"
        is_mule = scored.index.isin(list(tracked))
        point["yes"] = int(yes.sum())
        point["maybe"] = int(maybe.sum())
        point["tracked_caught_yes"] = int((yes & is_mule).sum())
        point["tracked_seen"] = int(is_mule.sum())
        point["false_positive_yes"] = int((yes & ~is_mule).sum())
        if "role" in scored.columns:
            point["legit_hubs_flagged"] = int(((yes | maybe)
                                               & (scored["role"] == "legit_hub")).sum())
        flagged = scored[yes | maybe]
        point["flagged"] = [
            {"account": a, "verdict": flagged.at[a, "verdict"],
             "risk_score_100": round(float(flagged.at[a, "risk_score"]) * 100, 1),
             "reason_codes": list(flagged.at[a, "reason_codes"])
             if "reason_codes" in flagged.columns else []}
            for a in flagged.sort_values("risk_score", ascending=False).index
        ]
        timeline.append(point)

        for a in tracked:
            if a not in scored.index:
                continue
            v = scored.at[a, "verdict"]
            snap = {"checkpoint": i, "transactions_seen": int(cut),
                    "elapsed_days": elapsed_days, "as_of": str(now),
                    "risk_score_100": round(float(scored.at[a, "risk_score"]) * 100, 1),
                    "reason_codes": list(scored.at[a, "reason_codes"])
                    if "reason_codes" in scored.columns else []}
            if v in ("YES", "MAYBE") and first_maybe[a] is None:
                first_maybe[a] = snap
            if v == "YES" and first_yes[a] is None:
                first_yes[a] = snap

        if progress:
            progress(i, len(cuts))

    chains = []
    for cid, accts in targets.items():
        hits = [first_yes[a] for a in accts if first_yes[a]]
        total_cash = _cash_out(d, accts)
        total_in, total_victims = _victim_inflow(d, accts)
        entry = {"chain_id": cid, "kind": target_kind, "accounts": len(accts),
                 "cash_out_total": round(total_cash, 2),
                 "fraud_inflow_total": round(total_in, 2),
                 "victims_total": total_victims}
        if not hits:
            entry.update({"caught": False,
                          "note": "no member reached YES during replay"})
        else:
            first = min(hits, key=lambda h: h["transactions_seen"])
            upto = d.iloc[:first["transactions_seen"]]
            cash_then = _cash_out(upto, accts)
            in_then, victims_then = _victim_inflow(upto, accts)
            entry.update({
                "caught": True,
                "first_caught_checkpoint": first["checkpoint"],
                "transactions_seen": first["transactions_seen"],
                "elapsed_days": first["elapsed_days"],
                "as_of": first["as_of"],
                "first_reason_codes": first["reason_codes"],
                "members_caught_by_end": len(hits),
                "cash_out_at_detection": round(cash_then, 2),
                "victims_at_detection": victims_then,
                # Cash that had NOT yet been withdrawn when the chain was
                # first flagged - the money a freeze could still stop.
                "cash_out_prevented_pct": (round(100 * (1 - cash_then / total_cash), 1)
                                           if total_cash else None),
                "victims_after_detection_pct": (
                    round(100 * (1 - victims_then / total_victims), 1)
                    if total_victims else None),
            })
        chains.append(entry)

    accounts = [{"account": a,
                 "chain_id": next(c for c, xs in targets.items() if a in xs),
                 "first_maybe": first_maybe[a], "first_yes": first_yes[a]}
                for a in sorted(tracked)]

    caught = [c for c in chains if c["caught"]]
    summary = {
        "target_kind": target_kind,
        "stream_transactions": n,
        "stream_days": round((ts_all.max() - t0).total_seconds() / 86400, 1),
        "checkpoints": len(timeline),
        "chains_total": len(chains),
        "chains_caught": len(caught),
        "mules_total": len(tracked),
        "mules_caught": sum(1 for a in tracked if first_yes[a]),
        "mean_cash_out_prevented_pct": (
            round(sum(c["cash_out_prevented_pct"] for c in caught
                      if c["cash_out_prevented_pct"] is not None)
                  / max(1, sum(1 for c in caught
                               if c["cash_out_prevented_pct"] is not None)), 1)
            if caught else None),
        "max_false_positive_yes": max((p["false_positive_yes"] for p in timeline), default=0),
        "max_legit_hubs_flagged": max((p.get("legit_hubs_flagged", 0) for p in timeline), default=0),
        "method": ("Windowed replay: at each checkpoint the full feature matrix is "
                   "rebuilt from all transactions seen so far and scored with the "
                   "same path as batch detection."),
    }
    return {"summary": summary, "timeline": timeline, "chains": chains,
            "accounts": accounts}


def main():
    from fastapi.testclient import TestClient
    from mock_api.app import app
    from mock_api import scoring

    TestClient(app)
    df, _ = scoring.get_scored()
    if df is None or len(df) == 0:
        print("No transactions. Run POST /simulate first.")
        return

    print(f"{len(df):,} transactions. Replaying at 20 checkpoints "
          f"(rebuilds features each time)...\n")

    def tick(i, total):
        print(f"  checkpoint {i}/{total}", end="\r", flush=True)

    res = replay(df, checkpoints=20, progress=tick)
    print(" " * 40, end="\r")
    s = res["summary"]
    chains = pd.DataFrame(res["chains"])
    cols = [c for c in ["chain_id", "accounts", "caught", "elapsed_days",
                        "transactions_seen", "cash_out_prevented_pct",
                        "victims_after_detection_pct", "members_caught_by_end",
                        "first_reason_codes"] if c in chains.columns]

    print("=" * 78)
    print("DETECTION LATENCY - MULE CHAINS")
    print("=" * 78)
    print(f"Stream: {s['stream_transactions']:,} transactions over {s['stream_days']} days")
    print(f"Chains caught: {s['chains_caught']}/{s['chains_total']}   "
          f"Mules caught: {s['mules_caught']}/{s['mules_total']}   "
          f"Max false-positive YES at any checkpoint: {s['max_false_positive_yes']}\n")
    print(chains[cols].to_string(index=False))
    tl = pd.DataFrame(res["timeline"])[["checkpoint", "elapsed_days", "yes", "maybe",
                                        "tracked_caught_yes", "false_positive_yes",
                                        "legit_hubs_flagged"]]
    print("\nTIMELINE")
    print(tl.to_string(index=False))

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests")
    with open(os.path.join(out_dir, "streaming_results.md"), "w") as f:
        f.write("# Detection latency - mule chains\n\n")
        f.write(f"Stream of {s['stream_transactions']:,} transactions over "
                f"{s['stream_days']} days, replayed at {s['checkpoints']} checkpoints. "
                f"{s['method']}\n\n")
        f.write(chains[cols].to_markdown(index=False))
        f.write("\n\n## Timeline\n\n")
        f.write(tl.to_markdown(index=False))
        f.write("\n\n- **cash_out_prevented_pct** - share of the chain's eventual "
                "cash withdrawals that had not happened yet when it was first "
                "flagged YES: the money a freeze could still stop.\n")
    print("\nWritten to tests/streaming_results.md")


if __name__ == "__main__":
    main()
