import pandas as pd
import numpy as np
import networkx as nx
import math
from collections import defaultdict


def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2
         + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2))
         * math.sin(dlon / 2) ** 2)
    return 2 * R * math.asin(math.sqrt(a))


# Merchant category risk weights. Real PSPs derive this from MCC codes.
CATEGORY_RISK = {
    "grocery": 0.0, "fuel": 0.0, "utilities": 0.0, "restaurant": 0.0,
    "retail": 0.0, "p2p": 0.0,
    "gaming": 0.6, "crypto": 0.9, "investment": 0.8, "forex": 0.7,
}


def load_transactions(client):
    """Load all transactions from the mock gateway into a DataFrame."""
    txns = client.get("/transactions").json()
    df = pd.DataFrame(txns)
    if len(df) == 0:
        return df
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    for col, default in [("category", "p2p"), ("city", None),
                         ("lat", np.nan), ("lon", np.nan)]:
        if col not in df.columns:
            df[col] = default
    return df


def payout_ratio_features(df, low=0.04, high=0.12):
    """Core Ponzi signal.

    Counting "paid out 4-12% of something" alone is far too loose - with
    random amounts a busy normal account hits that band by coincidence.
    What actually identifies a Ponzi is that the SAME ratio repeats: every
    victim gets 7%, day after day.

    Returns per account:
      match_count      - payouts landing in the band at all
      ratio_consistency - share of those matches sitting on the single most
                          common ratio (rounded to 0.5%). Near 1.0 means one
                          fixed rate is being applied mechanically.
      dominant_ratio    - that most common ratio
    """
    deposits = df[df.type == "deposit"]
    payouts = df[df.type == "payout"]

    # For a scheme operator, deposits arrive TO them and payouts go FROM them.
    dep_by_receiver = deposits.groupby("receiver").amount.agg(list).to_dict()

    out = {}
    for acct, grp in payouts.groupby("sender"):
        prior_deps = dep_by_receiver.get(acct, [])
        if not prior_deps:
            continue

        matched_ratios = []
        for amt in grp.amount.values:
            for dep in prior_deps:
                if dep <= 0:
                    continue
                r = amt / dep
                if low <= r <= high:
                    matched_ratios.append(round(r * 200) / 200)  # 0.5% buckets
                    break

        if not matched_ratios:
            continue

        counts = defaultdict(int)
        for r in matched_ratios:
            counts[r] += 1
        dominant_ratio, dominant_count = max(counts.items(), key=lambda kv: kv[1])
        consistency = dominant_count / len(matched_ratios)

        out[acct] = (len(matched_ratios), consistency, dominant_ratio)

    return out


def payout_timing_std(df):
    """Std dev (seconds) of an account's payout times. Low = bot-like."""
    payouts = df[df.type == "payout"].copy()
    if len(payouts) == 0:
        return {}
    payouts["ts"] = payouts.timestamp.astype("int64") // 10**9
    return payouts.groupby("sender").ts.std().fillna(0).to_dict()


def active_day_span(df):
    first = df.groupby("sender").timestamp.min()
    last = df.groupby("sender").timestamp.max()
    return {a: (last[a] - first[a]).days for a in first.index}


def new_counterparties_per_day(df):
    """Rate of new transaction partners - pyramid recruitment signal."""
    growth = {}
    for acct, grp in df.groupby("sender"):
        span_days = max((grp.timestamp.max() - grp.timestamp.min()).days, 1)
        growth[acct] = grp.receiver.nunique() / span_days
    return growth


def geo_velocity_features(df):
    """Distance-based signals.

    max_jump_km       - largest distance between two consecutive transactions
    max_velocity_kmph - implied travel speed for that jump
    impossible_trips  - count of jumps needing > 900 km/h (faster than a
                        commercial flight, so physically implausible)
    distinct_cities   - how many different cities this account transacted from

    Note: real UPI payloads do not include GPS. PSPs derive approximate
    location from device/IP. This models that field.
    """
    out = {}
    df_geo = df.dropna(subset=["lat", "lon"]).sort_values("timestamp")

    for acct, grp in df_geo.groupby("sender"):
        if len(grp) < 2:
            out[acct] = (0.0, 0.0, 0, grp.city.nunique() if "city" in grp else 1)
            continue

        lats = grp.lat.values
        lons = grp.lon.values
        times = grp.timestamp.values

        max_jump = 0.0
        max_vel = 0.0
        impossible = 0

        for i in range(1, len(grp)):
            d = haversine_km(lats[i-1], lons[i-1], lats[i], lons[i])
            hours = (times[i] - times[i-1]) / np.timedelta64(1, "h")
            hours = max(float(hours), 1/60)  # floor at 1 minute
            vel = d / hours

            max_jump = max(max_jump, d)
            max_vel = max(max_vel, vel)
            if vel > 900:
                impossible += 1

        out[acct] = (max_jump, max_vel, impossible, grp.city.nunique())

    return out


def category_risk_features(df):
    """Exposure to high-risk merchant categories (crypto, investment, gaming)."""
    out = {}
    for acct, grp in df.groupby("sender"):
        risks = grp.category.map(lambda c: CATEGORY_RISK.get(c, 0.0))
        high_risk_txns = (risks > 0.5).sum()
        out[acct] = (
            float(risks.mean()),
            float(risks.max()),
            int(high_risk_txns),
            float(high_risk_txns / len(grp)) if len(grp) else 0.0,
        )
    return out


def money_velocity_features(df):
    """How fast money passes through an account.

    A real merchant accumulates funds and withdraws on its own schedule. A
    Ponzi operator or mule pays money straight back out, often within hours,
    and the amount out closely tracks the amount in.

    median_hold_hours - typical gap between receiving and next sending
    passthrough_ratio - total sent / total received (near 1.0 = pass-through)
    same_day_turnover - share of days where money came in AND went out
    """
    out = {}
    accts = set(df.sender.unique()) | set(df.receiver.unique())

    for acct in accts:
        inflow = df[df.receiver == acct].sort_values("timestamp")
        outflow = df[df.sender == acct].sort_values("timestamp")

        if len(inflow) == 0 or len(outflow) == 0:
            out[acct] = (999.0, 0.0, 0.0)
            continue

        # For each outgoing payment, how long since the most recent inflow?
        in_times = inflow.timestamp.values
        holds = []
        for t_out in outflow.timestamp.values:
            prior = in_times[in_times <= t_out]
            if len(prior):
                gap_h = (t_out - prior[-1]) / np.timedelta64(1, "h")
                holds.append(max(float(gap_h), 0.0))

        median_hold = float(np.median(holds)) if holds else 999.0

        total_in = float(inflow.amount.sum())
        total_out = float(outflow.amount.sum())
        passthrough = total_out / total_in if total_in > 0 else 0.0

        in_days = set(inflow.timestamp.dt.date)
        out_days = set(outflow.timestamp.dt.date)
        both = in_days & out_days
        turnover = len(both) / len(in_days | out_days) if (in_days | out_days) else 0.0

        out[acct] = (median_hold, passthrough, turnover)

    return out


def build_txn_graph(df):
    G = nx.DiGraph()
    for _, row in df.iterrows():
        if G.has_edge(row.sender, row.receiver):
            G[row.sender][row.receiver]["weight"] += row.amount
        else:
            G.add_edge(row.sender, row.receiver, weight=row.amount)
    return G


def calc_fan_in_out_ratio(G):
    return {n: G.in_degree(n) / (G.out_degree(n) + 1) for n in G.nodes}


# ===========================================================================
# FIN06 mule-network signals
# ===========================================================================
#
# A mule account is a conduit: money lands and leaves within minutes to
# hours, nothing stays, and the same money can be traced hop after hop -
# often across banks - until it is withdrawn as cash. A merchant is the
# opposite: money lands from many customers and mostly stays.
#
# Every function below is defined on balances and transaction ordering only,
# never on account names, so it cannot "see" the ground truth.

# Hours after an inflow over which retention is measured. Configurable per
# call; this is the default used by the API.
RETENTION_WINDOW_HOURS = 24
# Share of an inflow that must have left before it counts as "passed through"
DRAIN_FRACTION = 0.8
# Cap (hours) recorded for inflows that never drain inside the dataset
UNDRAINED_HOURS = 720.0
# Chain tracing: an outflow continues a chain if it is funded by inflows
# that landed within this many hours before it ...
HOP_WINDOW_HOURS = 6
# ... and is at least this large. Layering moves meaningful sums; without a
# floor, ordinary small P2P payments form coincidental short chains.
MIN_TRACE_AMOUNT = 2000.0

LABEL_COLUMNS = ["is_scam", "is_mule"]
META_COLUMNS = ["bank_id", "role", "account_group", "traced_chain_id"]


def sink_accounts(df):
    """Terminal accounts: the receiving side of cash withdrawals."""
    if "type" not in df.columns:
        return set()
    return set(df.loc[df["type"] == "withdrawal", "receiver"].unique())


def _weighted_median(values, weights):
    order = np.argsort(values)
    v, w = np.asarray(values)[order], np.asarray(weights)[order]
    cw = np.cumsum(w)
    if cw[-1] <= 0:
        return float(np.median(v))
    return float(v[np.searchsorted(cw, cw[-1] / 2.0)])


def fan_features(df):
    """fan_in / fan_out: distinct counterparties paying in / paid out to.

    fan_spike_days: days on which an account received from >= 3 distinct
    senders AND paid >= 2 distinct receivers AND sent on 70-110% of what it
    received that day. High fan-in alone is a merchant; high fan-out alone
    is a payroll run; both at once, with the money passing straight
    through, is a collection-and-dispersal node.
    """
    d = df[df.sender != df.receiver]
    fan_in = d.groupby("receiver").sender.nunique().to_dict()
    fan_out = d.groupby("sender").receiver.nunique().to_dict()

    date = d.timestamp.dt.date
    ins = (d.assign(date=date).groupby(["receiver", "date"])
           .agg(uin=("sender", "nunique"), amt_in=("amount", "sum")))
    ins.index.names = ["acct", "date"]
    outs = (d.assign(date=date).groupby(["sender", "date"])
            .agg(uout=("receiver", "nunique"), amt_out=("amount", "sum")))
    outs.index.names = ["acct", "date"]
    j = ins.join(outs, how="inner")
    ratio = j.amt_out / j.amt_in.replace(0, np.nan)
    spike = (j.uin >= 3) & (j.uout >= 2) & ratio.between(0.7, 1.1)
    spike_days = spike.groupby(level="acct").sum().to_dict()
    return fan_in, fan_out, spike_days


def balance_flow_features(df, window_hours=RETENTION_WINDOW_HOURS,
                          drain_fraction=DRAIN_FRACTION):
    """pass_through_velocity and balance_retention_ratio.

    For every inflow of amount a at time t:
      drain time  = first moment the account's outflows since t add up to
                    drain_fraction * a  (money landed -> money left)
      retained    = 1 - outflows within (t, t + window] / a, clipped to 0-1

    Per account (amount-weighted, so a salary credit outweighs a Rs 200
    refund):
      pass_through_hours       weighted median drain time; UNDRAINED_HOURS
                               for money that never left
      balance_retention_ratio  weighted mean of `retained`. Low = mule-like,
                               high = merchant-like
      drained_inflows          how many inflows drained within the window -
                               repetition separates a mule from a one-off
                               payroll run
    """
    out = {}
    w = np.timedelta64(int(window_hours * 3600), "s")
    d = df[df.sender != df.receiver]
    ins = {a: g.sort_values("timestamp") for a, g in d.groupby("receiver")}
    outs = {a: g.sort_values("timestamp") for a, g in d.groupby("sender")}

    for acct, inflow in ins.items():
        ti = inflow.timestamp.values
        ai = inflow.amount.values.astype(float)
        outflow = outs.get(acct)
        if outflow is None or len(outflow) == 0:
            out[acct] = (UNDRAINED_HOURS, 1.0, 0)
            continue
        to = outflow.timestamp.values
        co = np.cumsum(outflow.amount.values.astype(float))

        base_idx = np.searchsorted(to, ti, side="right") - 1
        base = np.where(base_idx >= 0, co[np.clip(base_idx, 0, None)], 0.0)

        target = base + drain_fraction * ai
        j = np.searchsorted(co, target, side="left")
        drained = j < len(co)
        delay_h = np.full(len(ti), UNDRAINED_HOURS)
        delay_h[drained] = ((to[j[drained]] - ti[drained])
                            / np.timedelta64(1, "h"))
        delay_h = np.clip(delay_h, 0, UNDRAINED_HOURS)

        win_idx = np.searchsorted(to, ti + w, side="right") - 1
        out_w = np.where(win_idx >= 0, co[np.clip(win_idx, 0, None)], 0.0) - base
        retained = np.clip(1 - out_w / np.where(ai > 0, ai, 1), 0, 1)

        weights = np.where(ai > 0, ai, 0)
        pth = _weighted_median(delay_h, weights) if len(ti) else UNDRAINED_HOURS
        ret = float(np.average(retained, weights=weights)) if weights.sum() > 0 else 1.0
        n_drained = int((delay_h <= window_hours).sum())
        out[acct] = (float(pth), ret, n_drained)
    return out


def chain_features(df, hop_hours=HOP_WINDOW_HOURS,
                   min_amount=MIN_TRACE_AMOUNT):
    """chain_depth and cross_bank_flag by tracing money hop to hop.

    A transfer b -> c at t2 CONTINUES a transfer x -> b at t1 when
      t2 - hop_hours <= t1 < t2            (it arrived recently)
      0.15 * S <= amount(b->c) <= 1.05 * S (S = all of b's inflows in that
                                            window: the outflow is funded by
                                            them, not by a prior balance)
    and both are >= min_amount.

    Linked transfers form a DAG (time only moves forward). Per account b:
      chain_depth      longest traced path through b, in hops (transfers).
                       victim -> m1 -> m2 -> m3 -> cash = 4 hops
      chain_banks      distinct banks among intermediaries of b's deepest
                       traced flow
      cross_bank_flag  1 if that flow crosses a bank boundary
      traced_chain_id  id of that traced flow (detected, not ground truth).
                       "C..." = core flow through repeat relays, "T..." =
                       raw single-flow trace
      chain_flows      how many separate traced flows b relayed. A fraud
                       victim who pays a mule straight after payday sits in
                       ONE flow; a mule relays run after run.
    """
    cols = ["sender", "receiver", "amount", "timestamp"]
    bank_col = "sender_bank" in df.columns
    t = df[df.amount >= min_amount].sort_values("timestamp").reset_index(drop=True)
    empty = {}
    if len(t) == 0:
        return empty

    hop = np.timedelta64(int(hop_hours * 3600), "s")
    times = t.timestamp.values
    amounts = t.amount.values.astype(float)
    senders = t.sender.values
    receivers = t.receiver.values

    in_idx = {}
    for i, r in enumerate(receivers):
        in_idx.setdefault(r, []).append(i)

    succ = {}          # inflow txn -> [outflow txns]
    middle = []        # (inflow txn, outflow txn, account)
    for k in range(len(t)):
        b = senders[k]
        cand = in_idx.get(b)
        if not cand:
            continue
        cand = [i for i in cand if times[k] - hop <= times[i] < times[k]]
        if not cand:
            continue
        S = amounts[cand].sum()
        if not (0.15 * S <= amounts[k] <= 1.05 * S):
            continue
        for i in cand:
            succ.setdefault(i, []).append(k)
            middle.append((i, k, b))

    if not middle:
        return empty

    sinks = sink_accounts(df)
    acct_bank = {}
    if bank_col:
        for a, bk in zip(t.sender.values, t.sender_bank.values):
            if bk is not None and bk == bk:
                acct_bank.setdefault(a, bk)
        for a, bk in zip(t.receiver.values, t.receiver_bank.values):
            if bk is not None and bk == bk and a not in sinks:
                acct_bank.setdefault(a, bk)

    n = len(t)
    # Pass 1: every link. Gives each account's number of separate flows.
    full = _trace_links(n, middle, acct_bank)
    flows_of = full["flows_of"]

    # Pass 2: only links relayed by REPEAT relays (2+ flows). A victim who
    # paid a mule straight after payday is linked to their salary, and the
    # salary to the payroll account - true tracing, but it pads the chain's
    # depth and bank count with accounts that are not part of the network.
    repeat = {b for b, f in flows_of.items() if len(f) >= 2}
    core = _trace_links(n, [m for m in middle if m[2] in repeat], acct_bank)

    out = {}
    for b in flows_of:
        src = core if b in core["best"] else full
        depth, nb, flow = src["best"][b]
        tag = ("C" if src is core else "T") + str(flow)
        out[b] = (depth, nb, int(nb > 1), tag, len(flows_of[b]))
    return out


def _trace_links(n, middle, acct_bank):
    """Longest paths and flow membership over a set of (in, out, acct) links."""
    succ, pred = {}, {}
    for i, k, _ in middle:
        succ.setdefault(i, []).append(k)
        pred.setdefault(k, []).append(i)

    fwd = np.ones(n, dtype=int)      # longest path starting at txn (in txns)
    for i in range(n - 1, -1, -1):
        for k in succ.get(i, ()):
            fwd[i] = max(fwd[i], 1 + fwd[k])
    back = np.ones(n, dtype=int)     # longest path ending at txn
    for k in range(n):
        for i in pred.get(k, ()):
            back[k] = max(back[k], 1 + back[i])

    # Weakly connected traced flows (union-find over linked txns)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, k, _ in middle:
        ri, rk = find(i), find(k)
        if ri != rk:
            parent[rk] = ri

    flow_middles, flows_of = {}, {}
    for i, k, b in middle:
        f = find(i)
        flow_middles.setdefault(f, set()).add(b)
        flows_of.setdefault(b, set()).add(f)
    flow_banks = {f: {acct_bank.get(a) for a in m if acct_bank.get(a)}
                  for f, m in flow_middles.items()}

    best = {}
    for i, k, b in middle:
        depth = int(back[i] + fwd[k])
        f = find(i)
        if b not in best or depth > best[b][0]:
            best[b] = (depth, len(flow_banks.get(f, ())), f)
    return {"best": best, "flows_of": flows_of}


def account_labels(df):
    """bank_id plus ground-truth role/group per account, if present."""
    bank, role, group = {}, {}, {}
    for side in ("sender", "receiver"):
        if f"{side}_bank" in df.columns:
            for a, v in zip(df[side].values, df[f"{side}_bank"].values):
                if v is not None and v == v:
                    bank.setdefault(a, v)
        if f"{side}_role" in df.columns:
            for a, v in zip(df[side].values, df[f"{side}_role"].values):
                if v is not None and v == v:
                    role.setdefault(a, v)
        if f"{side}_group" in df.columns:
            for a, v in zip(df[side].values, df[f"{side}_group"].values):
                if v is not None and v == v:
                    group.setdefault(a, v)
    return bank, role, group


def build_feature_matrix(df, G):
    """One row per account, with every fraud signal as a numeric column.

    Cash-withdrawal sinks are not accounts and are excluded.
    """
    sinks = sink_accounts(df)
    all_accts = sorted((set(df.sender.unique()) | set(df.receiver.unique())) - sinks)

    ratio_feats = payout_ratio_features(df)
    geo = geo_velocity_features(df)
    cat = category_risk_features(df)
    vel = money_velocity_features(df)
    fan = calc_fan_in_out_ratio(G)
    span = active_day_span(df)

    def col(d, idx=None, default=0.0):
        if idx is None:
            return [float(d.get(a, default)) for a in all_accts]
        return [float(d.get(a, (default,)*4)[idx]) for a in all_accts]

    fdf = pd.DataFrame({
        "acct": all_accts,
        "payout_ratio_match_count": [float(ratio_feats.get(a, (0, 0, 0))[0]) for a in all_accts],
        "ratio_consistency": [float(ratio_feats.get(a, (0, 0, 0))[1]) for a in all_accts],
        "dominant_payout_ratio": [float(ratio_feats.get(a, (0, 0, 0))[2]) for a in all_accts],
        "payout_timing_std": col(payout_timing_std(df)),
        "new_counterparties_per_day": col(new_counterparties_per_day(df)),
        "fan_in_out_ratio": col(fan),
        "active_day_span": col(span),
        "max_jump_km": col(geo, 0),
        "max_velocity_kmph": col(geo, 1),
        "impossible_trips": col(geo, 2),
        "distinct_cities": col(geo, 3),
        "avg_category_risk": col(cat, 0),
        "max_category_risk": col(cat, 1),
        "high_risk_txn_count": col(cat, 2),
        "high_risk_txn_share": col(cat, 3),
        "median_hold_hours": [float(vel.get(a, (999.0, 0.0, 0.0))[0]) for a in all_accts],
        "passthrough_ratio": [float(vel.get(a, (999.0, 0.0, 0.0))[1]) for a in all_accts],
        "same_day_turnover": [float(vel.get(a, (999.0, 0.0, 0.0))[2]) for a in all_accts],
    }).set_index("acct")

    # --- FIN06 mule signals ------------------------------------------------
    fan_in, fan_out, spike_days = fan_features(df)
    flow = balance_flow_features(df)
    chains = chain_features(df)
    fdf["fan_in"] = [float(fan_in.get(a, 0)) for a in all_accts]
    fdf["fan_out"] = [float(fan_out.get(a, 0)) for a in all_accts]
    fdf["fan_spike_days"] = [float(spike_days.get(a, 0)) for a in all_accts]
    fdf["pass_through_hours"] = [flow.get(a, (UNDRAINED_HOURS, 1.0, 0))[0] for a in all_accts]
    fdf["balance_retention_ratio"] = [flow.get(a, (UNDRAINED_HOURS, 1.0, 0))[1] for a in all_accts]
    fdf["drained_inflows"] = [float(flow.get(a, (UNDRAINED_HOURS, 1.0, 0))[2]) for a in all_accts]
    fdf["chain_depth"] = [float(chains.get(a, (0, 0, 0, None))[0]) for a in all_accts]
    fdf["chain_banks"] = [float(chains.get(a, (0, 0, 0, None))[1]) for a in all_accts]
    fdf["cross_bank_flag"] = [float(chains.get(a, (0, 0, 0, None))[2]) for a in all_accts]
    fdf["traced_chain_id"] = [chains.get(a, (0, 0, 0, None))[3] for a in all_accts]
    fdf["chain_flows"] = [float(chains.get(a, (0, 0, 0, None, 0))[4]) for a in all_accts]

    bank, role, group = account_labels(df)
    fdf["bank_id"] = [bank.get(a) for a in all_accts]
    fdf["role"] = [role.get(a, "unknown") for a in all_accts]
    fdf["account_group"] = [group.get(a) for a in all_accts]

    # Ground truth: only the SCHEME OPERATOR is fraudulent, not its victims.
    # In a scheme transaction the operator receives the deposit and sends the
    # payout; everyone else on those rows is a victim.
    #
    # scheme_id must be treated carefully. Depending on how a row was written
    # it can arrive as SQL NULL, the *string* "None", "nan", or an empty
    # string. Only NULL is caught by .notna(), so without this guard every
    # ordinary transaction looks like part of a scheme and the ground-truth
    # set explodes from a handful of operators to hundreds of accounts.
    NULL_SENTINELS = {"", "none", "nan", "null", "na", "<na>"}

    if "scheme_id" in df.columns:
        sid = df["scheme_id"]
        is_real_scheme = sid.notna() & ~sid.astype(str).str.strip().str.lower().isin(NULL_SENTINELS)
        scheme_rows = df[is_real_scheme]
    else:
        scheme_rows = df.iloc[0:0]
    operators = set()
    if len(scheme_rows):
        operators |= set(scheme_rows[scheme_rows.type == "deposit"].receiver.unique())
        operators |= set(scheme_rows[scheme_rows.type == "payout"].sender.unique())

    # Mule ground truth comes from the per-account role stamped by the
    # generator. is_scam is the union of both fraud types so the existing
    # /metrics endpoint keeps working whichever dataset is loaded.
    fdf["is_mule"] = [1 if role.get(a) == "mule" else 0 for a in all_accts]
    ponzi_ops = {a for a, r in role.items() if r == "ponzi_operator"}
    fdf["is_scam"] = [1 if (a in operators or a in ponzi_ops
                            or role.get(a) == "mule") else 0
                      for a in all_accts]

    return fdf
