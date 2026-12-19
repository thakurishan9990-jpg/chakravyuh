"""Graph data layer: accounts and transactions shaped for a network view.

node = account   {id, bank_id, verdict, risk_score_100, reason_codes, ...}
edge = transfer  {source, target, amount, timestamp, cross_bank, ...}

Two independent markings on every node, so a frontend can style by either:

  style_group   what to colour it as:
                  mule_chain   planted mule (ground truth)
                  legit_hub    merchant / payroll hub (ground truth)
                  hub_cluster  a hub's owner, supplier or customer shown with it
                  flagged      detector says YES/MAYBE but it is not a planted mule
                  victim       ordinary account that paid into a mule chain
                  cash_out     terminal: cash withdrawn (one per withdrawing account)
                  other
  detected      the detector's view only: verdict, score, reason codes,
                traced_chain_id

Ground truth is reported under `ground_truth` and never feeds the verdict.
"""

from collections import Counter, defaultdict

import pandas as pd

from detection.features import sink_accounts

SCOPES = ("suspicious", "chain", "account", "all")

LEGEND = {
    "mule_chain": "Planted mule account (ground truth)",
    "legit_hub": "Legitimate merchant / payroll hub (ground truth)",
    "hub_cluster": "Owner, supplier or customer shown with a legit hub",
    "flagged": "Flagged by the detector (YES/MAYBE) but not a planted mule",
    "victim": "Ordinary account that paid money into a mule chain",
    "cash_out": "Cash withdrawal - money leaves the traceable system",
    "other": "Ordinary account",
}


def _num(v, nd=2):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f:
        return None
    return round(f, nd)


def _str(v):
    return v if isinstance(v, str) else None


def _ts(v):
    return v.isoformat() if hasattr(v, "isoformat") else str(v)


def _cash_id(acct):
    return f"cash:{acct}"


def _select(df, scored, scope, account, chain_id, hops, min_amount, hub_neighbours):
    """Return (node ids, transaction frame) for the requested scope."""
    sinks = sink_accounts(df)
    role = scored["role"] if "role" in scored.columns else pd.Series(dtype=object)
    group = scored["account_group"] if "account_group" in scored.columns else pd.Series(dtype=object)

    if scope == "all":
        return set(scored.index), df

    if scope == "account":
        if account not in scored.index:
            raise KeyError(f"{account} not found")
        nodes, frontier = {account}, {account}
        for _ in range(max(1, hops)):
            touch = df[(df.sender.isin(frontier) | df.receiver.isin(frontier))
                       & (df.amount >= min_amount)]
            nxt = (set(touch.sender) | set(touch.receiver)) - nodes - sinks
            nodes |= nxt
            frontier = nxt
        tx = df[(df.sender.isin(nodes) & (df.receiver.isin(nodes) | df.receiver.isin(sinks)))
                & (df.amount >= min_amount)]
        return nodes, tx

    if scope == "chain":
        if not chain_id:
            raise KeyError("chain_id is required for scope=chain")
        members = set(scored.index[(group == chain_id) & (role == "mule")]) if len(group) else set()
        if not members and "traced_chain_id" in scored.columns:
            members = set(scored.index[scored["traced_chain_id"] == chain_id])
        if not members:
            raise KeyError(f"chain {chain_id} not found")
        tx = df[(df.sender.isin(members) | df.receiver.isin(members))
                & (df.amount >= min_amount)]
        if "chain_id" in df.columns and (group == chain_id).any():
            # Planted chain: show its laundering flow, not members' cover traffic
            tx = tx[tx["chain_id"] == chain_id]
        nodes = (set(tx.sender) | set(tx.receiver)) - sinks
        return nodes, tx

    # suspicious: flagged accounts + planted mules (+ money trail) + hub clusters
    focus = set(scored.index[scored["verdict"].isin(["YES", "MAYBE"])])
    if len(role):
        focus |= set(scored.index[role == "mule"])
    trail = df[(df.sender.isin(focus) | df.receiver.isin(focus)) & (df.amount >= min_amount)]
    nodes = focus | ((set(trail.sender) | set(trail.receiver)) - sinks)
    frames = [trail]

    hubs = set(scored.index[role == "legit_hub"]) if len(role) else set()
    for h in hubs:
        ht = df[(df.sender == h) | (df.receiver == h)]
        outs = ht[ht.sender == h]                     # owner / suppliers / salaries
        ins = ht[ht.receiver == h]
        top_in = (ins.groupby("sender").amount.sum()
                  .sort_values(ascending=False).head(hub_neighbours).index)
        if len(outs.receiver.unique()) > hub_neighbours:   # payroll fan-out
            top_out = (outs.groupby("receiver").amount.sum()
                       .sort_values(ascending=False).head(hub_neighbours).index)
            outs = outs[outs.receiver.isin(top_out)]
        sel = pd.concat([ins[ins.sender.isin(top_in)], outs])
        frames.append(sel)
        nodes |= {h} | ((set(sel.sender) | set(sel.receiver)) - sinks)
    tx = pd.concat(frames).drop_duplicates(subset=["id"] if "id" in df.columns else None)
    return nodes, tx


def build_graph(df, scored, scope="suspicious", account=None, chain_id=None,
                hops=1, min_amount=None, hub_neighbours=8, aggregate=False,
                max_edges=5000):
    if scope not in SCOPES:
        raise ValueError(f"scope must be one of {SCOPES}")
    if min_amount is None:
        min_amount = 2000.0 if scope in ("suspicious", "account") else 0.0

    nodes, tx = _select(df, scored, scope, account, chain_id, hops,
                        min_amount, hub_neighbours)
    sinks = sink_accounts(df)
    tx = tx[tx.sender.isin(nodes) & (tx.receiver.isin(nodes) | tx.receiver.isin(sinks))]
    tx = tx.sort_values("timestamp")
    truncated = len(tx) > max_edges and not aggregate
    if truncated:
        tx = tx.tail(max_edges)

    role = scored["role"] if "role" in scored.columns else None
    victims = set()
    if "chain_id" in df.columns and "sender_role" in df.columns:
        chain_tx = df[df["chain_id"].notna()]
        victims = set(chain_tx.loc[chain_tx["sender_role"] == "normal", "sender"])

    hub_of = {}
    if role is not None:
        for h in scored.index[role == "legit_hub"]:
            for a in set(tx.loc[tx.receiver == h, "sender"]) | set(tx.loc[tx.sender == h, "receiver"]):
                hub_of.setdefault(a, h)

    def style(acct, row):
        r = _str(row.get("role"))
        if r == "mule":
            return "mule_chain"
        if r == "legit_hub":
            return "legit_hub"
        if row.get("verdict") in ("YES", "MAYBE"):
            return "flagged"
        if acct in victims:
            return "victim"
        if acct in hub_of or r == "corporate":
            return "hub_cluster"
        return "other"

    out_nodes = []
    for acct in sorted(nodes):
        if acct not in scored.index:
            continue
        row = scored.loc[acct]
        grp = _str(row.get("account_group"))
        r = _str(row.get("role"))
        out_nodes.append({
            "id": acct,
            "label": acct,
            "kind": "account",
            "bank_id": _str(row.get("bank_id")),
            "style_group": style(acct, row),
            "verdict": row.get("verdict"),
            "risk_score_100": _num(row.get("risk_score", 0) * 100, 1),
            "reason_codes": list(row["reason_codes"]) if "reason_codes" in row.index else [],
            "detected": {
                "verdict": row.get("verdict"),
                "risk_score_100": _num(row.get("risk_score", 0) * 100, 1),
                "traced_chain_id": _str(row.get("traced_chain_id")),
                "chain_depth": _num(row.get("chain_depth"), 0),
                "cross_bank_flag": bool(row.get("cross_bank_flag", 0)),
            },
            "ground_truth": {
                "role": r,
                "chain_id": grp if r == "mule" else None,
                "hub_id": grp if r in ("legit_hub", "corporate") else hub_of.get(acct),
                "is_mule": bool(row.get("is_mule", 0)),
            },
            "metrics": {k: _num(row.get(k)) for k in (
                "fan_in", "fan_out", "pass_through_hours",
                "balance_retention_ratio", "chain_flows")},
        })

    # One cash-out terminal per withdrawing account
    cash_senders = set(tx.loc[tx.receiver.isin(sinks), "sender"])
    for acct in sorted(cash_senders):
        bank = scored.at[acct, "bank_id"] if acct in scored.index and "bank_id" in scored.columns else None
        out_nodes.append({
            "id": _cash_id(acct), "label": "Cash withdrawal", "kind": "cash_out",
            "bank_id": _str(bank), "style_group": "cash_out", "verdict": None,
            "risk_score_100": None, "reason_codes": [],
            "detected": None, "ground_truth": {"role": "cash_sink"},
            "metrics": {},
        })

    def target(r):
        return _cash_id(r.sender) if r.receiver in sinks else r.receiver

    has = set(df.columns)
    edges = []
    if aggregate:
        agg = defaultdict(lambda: {"count": 0, "total_amount": 0.0, "first": None,
                                   "last": None, "cross_bank": False, "chain_ids": set()})
        for r in tx.itertuples(index=False):
            e = agg[(r.sender, target(r))]
            e["count"] += 1
            e["total_amount"] += float(r.amount)
            ts = _ts(r.timestamp)
            e["first"] = ts if e["first"] is None else min(e["first"], ts)
            e["last"] = ts if e["last"] is None else max(e["last"], ts)
            if "sender_bank" in has and r.sender_bank != r.receiver_bank:
                e["cross_bank"] = True
            if "chain_id" in has and isinstance(r.chain_id, str):
                e["chain_ids"].add(r.chain_id)
        for (s, t), e in agg.items():
            edges.append({"id": f"{s}->{t}", "source": s, "target": t,
                          "count": e["count"], "amount": round(e["total_amount"], 2),
                          "first_timestamp": e["first"], "timestamp": e["last"],
                          "cross_bank": e["cross_bank"],
                          "chain_id": sorted(e["chain_ids"])[0] if e["chain_ids"] else None})
    else:
        for r in tx.itertuples(index=False):
            edges.append({
                "id": str(getattr(r, "id", f"{r.sender}->{r.receiver}@{_ts(r.timestamp)}")),
                "source": r.sender, "target": target(r),
                "amount": round(float(r.amount), 2),
                "timestamp": _ts(r.timestamp),
                "type": r.type,
                "cross_bank": bool("sender_bank" in has and r.sender_bank != r.receiver_bank),
                "sender_bank": _str(getattr(r, "sender_bank", None)),
                "receiver_bank": _str(getattr(r, "receiver_bank", None)),
                "chain_id": _str(getattr(r, "chain_id", None)),
            })

    groups = Counter(n["style_group"] for n in out_nodes)
    clusters = {"mule_chains": defaultdict(list), "hub_clusters": defaultdict(list)}
    for n in out_nodes:
        gt = n.get("ground_truth") or {}
        if gt.get("chain_id"):
            clusters["mule_chains"][gt["chain_id"]].append(n["id"])
        elif gt.get("hub_id"):
            clusters["hub_clusters"][gt["hub_id"]].append(n["id"])

    return {
        "scope": scope,
        "aggregate": aggregate,
        "min_amount": min_amount,
        "truncated": truncated,
        "nodes": out_nodes,
        "edges": edges,
        "clusters": {k: dict(v) for k, v in clusters.items()},
        "stats": {"nodes": len(out_nodes), "edges": len(edges),
                  "by_style_group": dict(groups),
                  "cross_bank_edges": sum(1 for e in edges if e["cross_bank"])},
        "legend": LEGEND,
        "banks": sorted({n["bank_id"] for n in out_nodes if n.get("bank_id")}),
    }
