"""Evaluation against synthetic ground truth: is the detector any good?

Ground truth comes from the generator (role == "mule" for every planted chain
account; legit hubs are labelled too). The detector never sees these labels -
they are compared against its verdicts after scoring.

Three views, because one number hides the failure modes that matter:

  account level  precision / recall / false-positive rate / F1 at several
                 operating points (YES only, YES+MAYBE, score thresholds)
  legit hubs     how many merchants / payroll accounts get flagged - the
                 false positives that would actually anger a bank's customers
  chain level    how many planted chains are caught at all, and how
                 completely - freezing one account in a chain already
                 interrupts the money flow

All outputs are plain JSON-safe dicts for the API / a frontend metrics panel.
"""

import pandas as pd

PRIMARY_OPERATING_POINT = "verdict_yes"

OPERATING_POINTS = {
    "verdict_yes": ("Verdict YES (auto-escalate)",
                    lambda s: s["verdict"] == "YES"),
    "verdict_yes_or_maybe": ("Verdict YES or MAYBE (review queue)",
                             lambda s: s["verdict"].isin(["YES", "MAYBE"])),
    "score_ge_70": ("Risk score >= 70", lambda s: s["risk_score"] >= 0.7),
    "score_ge_40": ("Risk score >= 40", lambda s: s["risk_score"] >= 0.4),
}

HUB_KINDS = {"MER": "merchant", "PAY": "payroll"}


def _r(x, n=4):
    return round(float(x), n)


def confusion(y_true, y_pred):
    y_true = y_true.astype(bool)
    y_pred = y_pred.astype(bool)
    tp = int((y_pred & y_true).sum())
    fp = int((y_pred & ~y_true).sum())
    fn = int((~y_pred & y_true).sum())
    tn = int((~y_pred & ~y_true).sum())
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return {
        "precision": _r(precision), "recall": _r(recall),
        "false_positive_rate": _r(fpr), "f1": _r(f1),
        "true_positives": tp, "false_positives": fp,
        "false_negatives": fn, "true_negatives": tn,
        "flagged": tp + fp,
    }


def _label(scored):
    """Which ground truth to score against: mules if any are planted,
    otherwise the V1 Ponzi operator label."""
    if "is_mule" in scored.columns and scored["is_mule"].sum() > 0:
        return scored["is_mule"].astype(int), "is_mule"
    if "is_scam" in scored.columns:
        return scored["is_scam"].astype(int), "is_scam"
    return None, None


def _hub_kind(group):
    if not isinstance(group, str):
        return "other"
    parts = group.split("-")
    return HUB_KINDS.get(parts[1], "other") if len(parts) > 1 else "other"


def hub_view(scored, flagged):
    if "role" not in scored.columns:
        return {}
    hubs = scored[scored["role"] == "legit_hub"]
    if hubs.empty:
        return {"total": 0}
    f = flagged.reindex(hubs.index).fillna(False)
    kinds = hubs["account_group"].map(_hub_kind)
    by_kind = {}
    for k in sorted(kinds.unique()):
        idx = kinds[kinds == k].index
        by_kind[k] = {"total": int(len(idx)), "flagged": int(f[idx].sum()),
                      "max_risk_score_100": _r(hubs.loc[idx, "risk_score"].max() * 100, 1)}
    return {
        "total": int(len(hubs)),
        "flagged": int(f.sum()),
        "false_positive_rate": _r(f.mean()),
        "max_risk_score_100": _r(hubs["risk_score"].max() * 100, 1),
        "median_risk_score_100": _r(hubs["risk_score"].median() * 100, 1),
        "by_kind": by_kind,
    }


def chain_view(scored, flagged):
    if "role" not in scored.columns:
        return {}
    mules = scored[scored["role"] == "mule"]
    if mules.empty:
        return {"total": 0}
    rows = []
    for cid, g in mules.groupby("account_group"):
        f = flagged.reindex(g.index).fillna(False)
        banks = sorted(b for b in g["bank_id"].dropna().unique())
        rows.append({
            "chain_id": cid,
            "accounts": int(len(g)),
            "flagged": int(f.sum()),
            "detected": bool(f.any()),
            "fully_detected": bool(f.all()),
            "banks": banks,
            "cross_bank": len(banks) > 1,
            "cross_bank_detected": bool(g["cross_bank_flag"].max() > 0)
                                   if "cross_bank_flag" in g.columns else None,
            "max_traced_depth": int(g["chain_depth"].max())
                                if "chain_depth" in g.columns else None,
            "mean_risk_score_100": _r(g["risk_score"].mean() * 100, 1),
        })
    n = len(rows)
    return {
        "total": n,
        "detected": sum(r["detected"] for r in rows),
        "fully_detected": sum(r["fully_detected"] for r in rows),
        "chain_recall": _r(sum(r["detected"] for r in rows) / n),
        "account_coverage": _r(sum(r["flagged"] for r in rows)
                               / sum(r["accounts"] for r in rows)),
        "cross_bank_chains": sum(r["cross_bank"] for r in rows),
        "cross_bank_flag_accuracy": _r(sum(r["cross_bank"] == r["cross_bank_detected"]
                                           for r in rows) / n),
        "chains": rows,
    }


def _account_brief(scored, idx):
    out = []
    for a in idx:
        row = scored.loc[a]
        out.append({
            "account": a,
            "role": row.get("role"),
            "group": row.get("account_group") if isinstance(row.get("account_group"), str) else None,
            "verdict": row["verdict"],
            "risk_score_100": _r(row["risk_score"] * 100, 1),
            "reason_codes": list(row["reason_codes"]) if "reason_codes" in row.index else [],
        })
    return out


def evaluate_detection(scored, operating_point=PRIMARY_OPERATING_POINT, top_n=10):
    """Full metrics summary for the metrics panel."""
    y, label = _label(scored)
    if y is None:
        return {"available": False, "reason": "no ground-truth labels in data"}
    if operating_point not in OPERATING_POINTS:
        raise ValueError(f"unknown operating point {operating_point}")

    points = {}
    for key, (desc, fn) in OPERATING_POINTS.items():
        m = confusion(y, fn(scored))
        m["description"] = desc
        points[key] = m

    flagged = OPERATING_POINTS[operating_point][1](scored)
    primary = points[operating_point]

    verdicts_by_role = {}
    if "role" in scored.columns:
        ct = pd.crosstab(scored["role"], scored["verdict"])
        for role, row in ct.iterrows():
            verdicts_by_role[role] = {v: int(row.get(v, 0)) for v in ("YES", "MAYBE", "NO")}

    fp_idx = scored.index[flagged & (y == 0)]
    fn_idx = scored.index[~flagged & (y == 1)]
    fp_sorted = scored.loc[fp_idx].sort_values("risk_score", ascending=False).index[:top_n]
    fn_sorted = scored.loc[fn_idx].sort_values("risk_score", ascending=False).index[:top_n]

    return {
        "available": True,
        "label": label,
        "profile": scored["profile"].iloc[0] if "profile" in scored.columns else None,
        "operating_point": operating_point,
        "summary": {
            "precision": primary["precision"],
            "recall": primary["recall"],
            "false_positive_rate": primary["false_positive_rate"],
            "f1": primary["f1"],
            "accounts": int(len(scored)),
            "planted_positives": int(y.sum()),
            "flagged": primary["flagged"],
        },
        "operating_points": points,
        "legit_hubs": hub_view(scored, flagged),
        "chains": chain_view(scored, flagged),
        "verdicts_by_role": verdicts_by_role,
        "false_positives": _account_brief(scored, fp_sorted),
        "missed": _account_brief(scored, fn_sorted),
        "caveat": ("Synthetic data with planted ground truth. These numbers show "
                   "the detector separates the archetypes it was designed for; "
                   "they are not an estimate of real-world performance."),
    }
