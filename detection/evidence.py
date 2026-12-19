"""Evidence packets: everything the investigation agent needs about one account.

The agent is only as good as what it is shown. A bare feature vector produces
generic notes. What makes a note useful to an analyst is knowing which rules
fired, which *nearly* fired, and which signals contradict each other - so this
module reports every rule with its threshold and the account's distance from it.

Nothing here writes to a risk score. Evidence packets are read-only views.
"""

import pandas as pd

from detection.detector import (RANGE_RULES, DEFAULT_PROFILE, PROFILES,
                                effective_rules, reason_code)


# How close to a threshold counts as a "near miss" worth showing the agent.
NEAR_MISS_BAND = 0.35   # within 35% of the threshold


def _rule_status(value, op, thresh):
    """Return (fired, distance_note) for one rule against one value."""
    if pd.isna(value):
        return False, "no data"

    if op == ">=":
        fired = value >= thresh
        gap = (thresh - value) / thresh if thresh else 0
    elif op == ">":
        fired = value > thresh
        gap = (thresh - value) / thresh if thresh else 0
    else:  # "<"
        fired = value < thresh
        gap = (value - thresh) / thresh if thresh else 0

    if fired:
        return True, "fired"
    if 0 < gap <= NEAR_MISS_BAND:
        return False, f"near miss ({gap:.0%} short)"
    return False, "no"


def rule_breakdown(row, profile=None):
    """Every rule, whether it fired, and how close it came.

    The near-miss information is the point. An account that misses four rules
    by a hair is a very different case from one that misses them by a mile,
    and that difference is invisible in the risk score alone.

    "Fired" is taken from the scorer's own record (reason_details) when
    present, so guarded rules - e.g. pass-through that only counts when
    repeated - are reported exactly as they were scored.
    """
    profile = profile or row.get("profile", DEFAULT_PROFILE) or DEFAULT_PROFILE
    if profile not in PROFILES:
        profile = DEFAULT_PROFILE
    scored_fired = None
    if "reason_details" in row.index and isinstance(row["reason_details"], list):
        scored_fired = {d["signal"] for d in row["reason_details"]}

    out = []
    for col, op, thresh, weight, reason in effective_rules(profile):
        if col not in row.index or weight <= 0:
            continue
        val = row[col]
        fired, note = _rule_status(val, op, thresh)
        if scored_fired is not None:
            if col in scored_fired:
                fired, note = True, "fired"
            elif fired:
                # Threshold met but a guard blocked it (e.g. not repeated)
                fired, note = False, "threshold met, guard not satisfied"
        out.append({
            "signal": col,
            "code": reason_code(col, row) if fired else None,
            "value": round(float(val), 4) if pd.notna(val) else None,
            "threshold": f"{op} {thresh}",
            "weight": weight,
            "fired": fired,
            "status": note,
            "meaning": reason,
        })

    for col, lo, hi, weight, reason in RANGE_RULES:
        if col not in row.index:
            continue
        val = row[col]
        fired = bool(pd.notna(val) and lo <= val <= hi)
        if scored_fired is not None:
            fired = col in scored_fired
        out.append({
            "signal": col,
            "code": reason_code(col, row) if fired else None,
            "value": round(float(val), 4) if pd.notna(val) else None,
            "threshold": f"between {lo} and {hi}",
            "weight": weight,
            "fired": fired,
            "status": "fired" if fired else "no",
            "meaning": reason,
        })
    return out


def transaction_summary(df, vpa, max_rows=25):
    """Compact activity picture for one account."""
    if df is None or df.empty:
        return {}

    sent = df[df["sender"] == vpa]
    recv = df[df["receiver"] == vpa]

    def money(s):
        return round(float(s.sum()), 2) if len(s) else 0.0

    summary = {
        "transactions_in": int(len(recv)),
        "transactions_out": int(len(sent)),
        "total_received": money(recv["amount"]) if len(recv) else 0.0,
        "total_sent": money(sent["amount"]) if len(sent) else 0.0,
        "unique_senders_to_account": int(recv["sender"].nunique()) if len(recv) else 0,
        "unique_receivers_from_account": int(sent["receiver"].nunique()) if len(sent) else 0,
    }

    # Overlap: do the people paying in also get paid out? A Ponzi recycles
    # the same pool; a mule chain and a normal merchant do not.
    if len(recv) and len(sent):
        senders = set(recv["sender"])
        receivers = set(sent["receiver"])
        overlap = senders & receivers
        summary["counterparties_both_directions"] = len(overlap)
        summary["overlap_share_of_senders"] = (
            round(len(overlap) / len(senders), 3) if senders else 0.0)

    if "timestamp" in df.columns:
        acct = df[(df["sender"] == vpa) | (df["receiver"] == vpa)]
        if len(acct):
            ts = pd.to_datetime(acct["timestamp"])
            summary["first_seen"] = str(ts.min())
            summary["last_seen"] = str(ts.max())
            summary["active_days"] = int(ts.dt.date.nunique())

    if "category" in df.columns:
        acct = df[(df["sender"] == vpa) | (df["receiver"] == vpa)]
        if len(acct):
            counts = acct["category"].value_counts().head(5)
            summary["top_categories"] = {k: int(v) for k, v in counts.items()}

    if "city" in df.columns:
        acct = df[(df["sender"] == vpa) | (df["receiver"] == vpa)]
        if len(acct):
            counts = acct["city"].value_counts().head(5)
            summary["top_cities"] = {k: int(v) for k, v in counts.items()}

    # Mule-relevant flow facts: cash leaving the system, cross-bank movement
    if "type" in df.columns:
        cash = sent[sent["type"] == "withdrawal"]
        summary["cash_withdrawn"] = money(cash["amount"]) if len(cash) else 0.0
        summary["cash_withdrawals"] = int(len(cash))
    if "sender_bank" in df.columns and "receiver_bank" in df.columns:
        moved = pd.concat([recv, sent])
        if len(moved):
            xb = moved[moved["sender_bank"] != moved["receiver_bank"]]
            summary["cross_bank_share_of_value"] = round(
                float(xb["amount"].sum()) / float(moved["amount"].sum()), 3)

    return summary


def _counterparties(df, scored, vpa, direction, top=5):
    """Largest counterparties by value, with their bank and current verdict.

    For a mule, who it receives from and who it pays are the investigation:
    an upstream or downstream account that is itself flagged is the strongest
    corroboration there is.
    """
    if df is None or df.empty:
        return []
    if direction == "in":
        part = df[df["receiver"] == vpa]
        key, bank_col = "sender", "sender_bank"
    else:
        part = df[df["sender"] == vpa]
        key, bank_col = "receiver", "receiver_bank"
    if part.empty:
        return []
    agg = part.groupby(key).agg(total=("amount", "sum"), count=("amount", "size"),
                                last=("timestamp", "max"))
    if bank_col in part.columns:
        agg["bank"] = part.groupby(key)[bank_col].first()
    agg = agg.sort_values("total", ascending=False).head(top)
    out = []
    for acct, r in agg.iterrows():
        entry = {"account": acct, "total": round(float(r["total"]), 2),
                 "transactions": int(r["count"]), "last": str(r["last"])}
        if "bank" in agg.columns:
            entry["bank"] = r["bank"] if isinstance(r["bank"], str) else None
        if acct in scored.index:
            entry["verdict"] = scored.at[acct, "verdict"]
            entry["risk_score_100"] = round(float(scored.at[acct, "risk_score"]) * 100, 1)
        else:
            entry["verdict"] = "not scored (cash / terminal)"
        out.append(entry)
    return out


def chain_context(scored, vpa, df=None):
    """Where this account sits in traced money movement."""
    row = scored.loc[vpa]
    ctx = {}
    for k in ("bank_id", "chain_depth", "chain_banks", "cross_bank_flag",
              "chain_flows", "traced_chain_id", "fan_in", "fan_out",
              "fan_spike_days", "pass_through_hours", "balance_retention_ratio",
              "drained_inflows"):
        if k in row.index:
            v = row[k]
            if isinstance(v, str) or v is None:
                ctx[k] = v
            elif pd.notna(v):
                ctx[k] = round(float(v), 3)
    tid = row.get("traced_chain_id") if "traced_chain_id" in row.index else None
    if isinstance(tid, str) and "traced_chain_id" in scored.columns:
        peers = scored[(scored["traced_chain_id"] == tid) & (scored.index != vpa)]
        ctx["same_traced_chain"] = [
            {"account": a, "bank": peers.at[a, "bank_id"] if "bank_id" in peers.columns else None,
             "verdict": peers.at[a, "verdict"],
             "risk_score_100": round(float(peers.at[a, "risk_score"]) * 100, 1)}
            for a in peers.sort_values("risk_score", ascending=False).index[:8]
        ]
    if df is not None:
        ctx["upstream"] = _counterparties(df, scored, vpa, "in")
        ctx["downstream"] = _counterparties(df, scored, vpa, "out")
    return ctx


def build_packet(scored, vpa, df=None, peer_reference=None):
    """Assemble the full evidence packet for one account.

    scored          - output of score_accounts()
    vpa             - account to investigate
    df              - raw transaction frame, optional but strongly recommended
    peer_reference  - optional VPA of a confirmed (YES) account, for comparison
    """
    if vpa not in scored.index:
        raise KeyError(f"{vpa} not present in scored accounts")

    row = scored.loc[vpa]
    rules = rule_breakdown(row)
    profile = row.get("profile", DEFAULT_PROFILE) if "profile" in row.index else DEFAULT_PROFILE

    fired = [r for r in rules if r["fired"]]
    near = [r for r in rules if not r["fired"] and "near miss" in r["status"]]

    packet = {
        "account": vpa,
        "risk_score": round(float(row.get("risk_score", 0)), 3),
        "rule_score": round(float(row.get("rule_score", 0)), 3),
        "ml_score": round(float(row.get("ml_score", 0)), 3),
        "verdict": row.get("verdict", "UNKNOWN"),
        "confidence": round(float(row.get("confidence", 0)), 3),
        "tier": row.get("risk_tier", "unknown"),
        "risk_score_100": round(float(row.get("risk_score", 0)) * 100, 1),
        "profile": profile,
        "reason_codes": list(row["reason_codes"]) if "reason_codes" in row.index else [],
        "signals_fired": [
            {"signal": r["signal"], "code": r.get("code"), "value": r["value"],
             "threshold": r["threshold"], "meaning": r["meaning"]}
            for r in fired
        ],
        "signals_near_miss": [
            {"signal": r["signal"], "value": r["value"],
             "threshold": r["threshold"], "status": r["status"],
             "meaning": r["meaning"]}
            for r in near
        ],
        "signals_silent": [r["signal"] for r in rules
                           if not r["fired"] and "near miss" not in r["status"]],
    }

    # The layers disagreeing is itself evidence worth surfacing.
    gap = abs(packet["rule_score"] - packet["ml_score"])
    packet["layer_disagreement"] = round(gap, 3)
    if gap > 0.45:
        packet["disagreement_note"] = (
            "Rules and the anomaly model disagree sharply. One of them is "
            "picking up something the other cannot see.")

    if df is not None:
        packet["activity"] = transaction_summary(df, vpa)

    packet["chain"] = chain_context(scored, vpa, df=df)

    if peer_reference is not None and peer_reference in scored.index:
        peer = scored.loc[peer_reference]
        peer_fired = {r["signal"] for r in rule_breakdown(peer) if r["fired"]}
        this_fired = {r["signal"] for r in fired}
        shared = peer_fired & this_fired
        packet["comparison"] = {
            "compared_to": peer_reference,
            "peer_risk_score": round(float(peer.get("risk_score", 0)), 3),
            "signals_in_common": sorted(shared),
            "signals_peer_has_that_this_lacks": sorted(peer_fired - this_fired),
            "overlap_ratio": (round(len(shared) / len(peer_fired), 2)
                              if peer_fired else 0.0),
        }

    return packet


def packet_to_text(packet):
    """Render a packet as plain text for the model prompt."""
    L = []
    L.append(f"ACCOUNT: {packet['account']}")
    L.append(f"Risk score {packet['risk_score']} "
             f"(rules {packet['rule_score']}, model {packet['ml_score']})")
    L.append(f"Current verdict: {packet['verdict']} "
             f"at {packet['confidence']:.0%} confidence, tier {packet['tier']}")
    if packet.get("reason_codes"):
        L.append("Reason codes: " + ", ".join(packet["reason_codes"]))
    L.append("")

    if packet["signals_fired"]:
        L.append("SIGNALS THAT FIRED:")
        for s in packet["signals_fired"]:
            L.append(f"  - {s['signal']} = {s['value']} (rule: {s['threshold']})")
            L.append(f"      {s['meaning']}")
    else:
        L.append("SIGNALS THAT FIRED: none")
    L.append("")

    if packet["signals_near_miss"]:
        L.append("NEAR MISSES (did not fire, but close):")
        for s in packet["signals_near_miss"]:
            L.append(f"  - {s['signal']} = {s['value']} "
                     f"(rule: {s['threshold']}, {s['status']})")
        L.append("")

    if packet.get("signals_silent"):
        L.append("SILENT: " + ", ".join(packet["signals_silent"]))
        L.append("")

    if packet.get("disagreement_note"):
        L.append(f"NOTE: {packet['disagreement_note']} "
                 f"(gap {packet['layer_disagreement']})")
        L.append("")

    act = packet.get("activity")
    if act:
        L.append("ACTIVITY:")
        for k, v in act.items():
            L.append(f"  {k}: {v}")
        L.append("")

    ch = packet.get("chain")
    if ch:
        L.append("MONEY MOVEMENT:")
        for k in ("bank_id", "pass_through_hours", "balance_retention_ratio",
                  "drained_inflows", "fan_in", "fan_out", "fan_spike_days",
                  "chain_depth", "chain_flows", "chain_banks", "cross_bank_flag"):
            if k in ch:
                L.append(f"  {k}: {ch[k]}")
        for label, key in (("UPSTREAM (largest senders in)", "upstream"),
                           ("DOWNSTREAM (largest receivers out)", "downstream")):
            if ch.get(key):
                L.append(f"  {label}:")
                for c in ch[key]:
                    L.append(f"    {c['account']} bank={c.get('bank')} "
                             f"total={c['total']} n={c['transactions']} "
                             f"verdict={c.get('verdict')}")
        if ch.get("same_traced_chain"):
            L.append("  OTHER ACCOUNTS IN THE SAME TRACED CHAIN:")
            for c in ch["same_traced_chain"]:
                L.append(f"    {c['account']} bank={c.get('bank')} "
                         f"verdict={c['verdict']} score={c['risk_score_100']}")
        L.append("")

    cmp_ = packet.get("comparison")
    if cmp_:
        L.append(f"COMPARISON WITH CONFIRMED (YES) ACCOUNT {cmp_['compared_to']} "
                 f"(score {cmp_['peer_risk_score']}):")
        L.append(f"  shares {len(cmp_['signals_in_common'])} signals "
                 f"({cmp_['overlap_ratio']:.0%} of that account's profile)")
        if cmp_["signals_in_common"]:
            L.append("  in common: " + ", ".join(cmp_["signals_in_common"]))
        if cmp_["signals_peer_has_that_this_lacks"]:
            L.append("  confirmed account has, this lacks: "
                     + ", ".join(cmp_["signals_peer_has_that_this_lacks"]))

    return "\n".join(L)
