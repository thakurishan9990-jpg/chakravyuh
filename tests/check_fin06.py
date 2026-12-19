"""FIN06 checks: plain-assert script (the repo has no pytest suite).

Each section corresponds to one implementation step and asserts the
behaviour that step promises. Run from the repo root:

    PYTHONPATH=. venv/bin/python tests/check_fin06.py

Exits non-zero on the first failure.
"""

import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from generator.generator import (  # noqa: E402
    generate_dataset, CASH_SINK, ROLE_MULE, ROLE_LEGIT_HUB)

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    mark = "PASS" if cond else "FAIL"
    print(f"  [{mark}] {name}" + (f"  ({detail})" if detail else ""))
    if not cond:
        print("\nFAILED")
        sys.exit(1)


def step1_dataset():
    print("Step 1 - multi-bank dataset")
    txns = generate_dataset(mode="mule")

    for f in ("sender_bank", "receiver_bank", "sender_role", "receiver_role"):
        check(f"every transaction has {f}", all(t.get(f) for t in txns))

    roles, groups = {}, {}
    for t in txns:
        for side in ("sender", "receiver"):
            roles[t[side]] = t[f"{side}_role"]
            groups[t[side]] = t[f"{side}_group"]
    banks = defaultdict(set)
    for t in txns:
        banks[t["sender"]].add(t["sender_bank"])
    check("each account sits in exactly one bank",
          all(len(b) == 1 for a, b in banks.items()))

    mules = [a for a, r in roles.items() if r == ROLE_MULE]
    hubs = [a for a, r in roles.items() if r == ROLE_LEGIT_HUB]
    check("planted mules present", len(mules) >= 18, f"{len(mules)} mules")
    check("legit hubs present", len(hubs) >= 10, f"{len(hubs)} hubs")

    chains = defaultdict(list)
    for a in mules:
        chains[groups[a]].append(a)
    chain_banks = {c: {next(iter(banks[a])) for a in accts if banks[a]}
                   for c, accts in chains.items()}
    cross = sum(1 for b in chain_banks.values() if len(b) > 1)
    check("some chains cross banks, some do not",
          0 < cross < len(chains), f"{cross}/{len(chains)} cross-bank")

    # Archetype behaviour. Merchant hubs: high fan-in, low fan-out.
    fan_in, fan_out = defaultdict(set), defaultdict(set)
    for t in txns:
        fan_in[t["receiver"]].add(t["sender"])
        fan_out[t["sender"]].add(t["receiver"])
    merchants = [h for h in hubs if (groups[h] or "").startswith("HUB-MER")]
    check("merchant hubs: fan-in >= 50 and fan-out <= 4",
          all(len(fan_in[h]) >= 50 and len(fan_out[h]) <= 4 for h in merchants),
          f"min fan-in {min(len(fan_in[h]) for h in merchants)}, "
          f"max fan-out {max(len(fan_out[h]) for h in merchants)}")

    # Mule chains end in cash withdrawals, and hops happen within hours.
    chain_txns = [t for t in txns if t.get("chain_id")]
    check("every chain exits to cash",
          all(any(t["receiver"] == CASH_SINK and t["chain_id"] == c
                  for t in chain_txns) for c in chains))
    check("victims (senders into chains) are not labelled mule",
          all(t["sender_role"] == "normal" for t in chain_txns
              if t["receiver_role"] == ROLE_MULE and t["sender_role"] != ROLE_MULE))

    again = generate_dataset(mode="mule")
    check("dataset is deterministic for a fixed seed", again == txns)

    ponzi = generate_dataset(mode="ponzi", num_days=5, normal_txns_per_day=100)
    check("ponzi mode still produces scheme rows",
          any(t["scheme_id"] for t in ponzi))
    return txns


def _scored(seed=42, mode="mule", profile="mule"):
    import pandas as pd
    from detection.features import build_txn_graph, build_feature_matrix
    from detection.detector import score_accounts
    df = pd.DataFrame(generate_dataset(mode=mode, seed=seed))
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df, score_accounts(build_feature_matrix(df, build_txn_graph(df)),
                              profile=profile)


def step2_signals():
    print("Step 2 - mule signals")
    from detection.detector import PROFILES, MULE_RULE_COLS, effective_rules
    df, s = _scored()
    for c in ("fan_in", "fan_out", "fan_spike_days", "pass_through_hours",
              "balance_retention_ratio", "chain_depth", "cross_bank_flag",
              "chain_flows", "bank_id"):
        check(f"feature column {c} present", c in s.columns)
    check("cash sink is not scored as an account",
          CASH_SINK not in s.index)

    mules = s[s.role == "mule"]
    merch = s[(s.role == "legit_hub")
              & s.account_group.fillna("").str.startswith("HUB-MER")]
    check("mules pass money through faster than merchants",
          mules.pass_through_hours.median() < 6 < merch.pass_through_hours.min(),
          f"mule median {mules.pass_through_hours.median():.1f}h, "
          f"merchant min {merch.pass_through_hours.min():.1f}h")
    check("mules retain less than merchants",
          mules.balance_retention_ratio.max() < merch.balance_retention_ratio.min(),
          f"mule max {mules.balance_retention_ratio.max():.2f}, "
          f"merchant min {merch.balance_retention_ratio.min():.2f}")
    check("merchants have high fan-in and low fan-out",
          (merch.fan_in >= 50).all() and (merch.fan_out <= 4).all())
    cross_truth = {}
    for c, g in mules.groupby("account_group"):
        cross_truth[c] = g.bank_id.nunique() > 1
    flagged_cross = mules.groupby("account_group").cross_bank_flag.max()
    check("cross_bank_flag matches ground truth per chain",
          all(bool(flagged_cross[c]) == v for c, v in cross_truth.items()),
          f"{sum(cross_truth.values())}/{len(cross_truth)} chains cross banks")
    check("traced chain depth >= 3 for every mule",
          (mules.chain_depth >= 3).all(), f"min {mules.chain_depth.min():.0f}")

    for seed in (42, 7):  # 7 is a holdout seed, never used for tuning
        _, s = _scored(seed=seed)
        hubs = s[s.role == "legit_hub"]
        m = s[s.role == "mule"]
        check(f"seed {seed}: every legit hub scores NO",
              (hubs.verdict == "NO").all(),
              f"{(hubs.verdict != 'NO').sum()} hubs flagged")
        check(f"seed {seed}: >= 90% of mules are YES, none NO",
              (m.verdict == "YES").mean() >= 0.9 and (m.verdict != "NO").all(),
              f"YES {(m.verdict == 'YES').sum()}/{len(m)}")
        check(f"seed {seed}: no non-mule gets YES",
              ((s.verdict == "YES") & (s.is_mule == 0)).sum() == 0)

    ponzi_w = {c: w for c, _, _, w, _ in effective_rules("ponzi")}
    check("ponzi profile switches every mule rule off",
          all(ponzi_w[c] == 0 for c in MULE_RULE_COLS))
    mule_w = {c: w for c, _, _, w, _ in effective_rules("mule")}
    check("mule profile de-prioritises payout-ratio rule",
          mule_w["ratio_consistency"] <= 0.05
          and "ratio_consistency" in PROFILES["mule"]["non_voting"])


def _client():
    os.environ.pop("GEMINI_API_KEY", None)   # checks never call the real API
    os.environ.pop("GOOGLE_API_KEY", None)
    from fastapi.testclient import TestClient
    from mock_api.app import app
    c = TestClient(app)
    c.post("/simulate", params={"mode": "mule"})
    return c


def step3_reason_codes():
    print("Step 3 - reason codes + numeric score")
    import re
    c = _client()
    body = c.get("/accounts").json()
    accts = body["accounts"]
    check("/accounts returns a scoring description", "verdict" in body.get("scoring", {}))
    check("every account has risk_score_100 in 0-100",
          all(0 <= a["risk_score_100"] <= 100 for a in accts))
    check("risk_score_100 == risk_score * 100",
          all(abs(a["risk_score_100"] - a["risk_score"] * 100) < 0.051 for a in accts))
    check("V1 fields still present",
          all(k in accts[0] for k in ("verdict", "confidence", "risk_score",
                                      "reasons", "is_scam")))
    yes = [a for a in accts if a["verdict"] == "YES"]
    check("every YES account carries reason codes",
          all(a["reason_codes"] for a in yes))
    codes = {code for a in accts for code in a["reason_codes"]}
    for expected in ("RAPID_PASSTHROUGH", "LOW_BALANCE_RETENTION",
                     "FAN_IN_FAN_OUT_SPIKE"):
        check(f"code {expected} emitted", expected in codes)
    check("dynamic CROSS_BANK_CHAIN_DEPTH_<n> codes emitted",
          any(re.fullmatch(r"CROSS_BANK_CHAIN_DEPTH_\d+", x) for x in codes),
          ", ".join(sorted(x for x in codes if "DEPTH" in x)))
    check("reason codes and details line up",
          all(len(a["reason_codes"]) == len(a["reason_details"]) == len(a["reasons"])
              for a in accts))
    d = yes[0]["reason_details"][0]
    check("reason detail has value/threshold/weight",
          all(k in d for k in ("code", "value", "threshold", "weight",
                               "counts_toward_verdict")))
    one = c.get(f"/v1/accounts/{yes[0]['account']}")
    check("/v1/accounts/{vpa} works", one.status_code == 200
          and one.json()["reason_codes"] == yes[0]["reason_codes"])
    check("/v1/accounts/{vpa} 404s on unknown", c.get("/v1/accounts/nobody@x").status_code == 404)
    return c


def step4_metrics(c=None):
    print("Step 4 - evaluation / metrics")
    import json
    c = c or _client()
    r = c.get("/v1/evaluation")
    check("/v1/evaluation responds", r.status_code == 200)
    e = r.json()
    json.dumps(e)  # must be JSON-clean
    check("evaluation is against mule labels", e["label"] == "is_mule")
    sm = e["summary"]
    for k in ("precision", "recall", "false_positive_rate", "f1"):
        check(f"summary has {k} in [0,1]", 0 <= sm[k] <= 1, f"{sm[k]}")
    check("all four operating points reported", len(e["operating_points"]) == 4)
    yes, rev = e["operating_points"]["verdict_yes"], e["operating_points"]["verdict_yes_or_maybe"]
    check("review queue recall >= auto-escalate recall", rev["recall"] >= yes["recall"])
    tp, fp, fn, tn = yes["true_positives"], yes["false_positives"], yes["false_negatives"], yes["true_negatives"]
    check("confusion matrix sums to account count", tp + fp + fn + tn == sm["accounts"])
    check("legit hub view present", e["legit_hubs"]["total"] >= 10)
    check("chain view covers every planted chain", e["chains"]["total"] == 6)
    # Cross-check against an independent recomputation from /accounts
    accts = c.get("/accounts").json()["accounts"]
    tp2 = sum(1 for a in accts if a["verdict"] == "YES" and a["is_mule"] == 1)
    fp2 = sum(1 for a in accts if a["verdict"] == "YES" and a["is_mule"] == 0)
    check("TP/FP match independent recount from /accounts", (tp, fp) == (tp2, fp2))
    check("bad operating point is rejected",
          c.get("/v1/evaluation", params={"operating_point": "x"}).status_code == 400)
    print("    summary:", json.dumps(sm))
    print("    hubs:", json.dumps({k: v for k, v in e["legit_hubs"].items() if k != "by_kind"}))
    print("    chains:", e["chains"]["detected"], "/", e["chains"]["total"], "detected,",
          e["chains"]["fully_detected"], "fully")
    return c


def step5_agent(c=None):
    print("Step 5 - investigation agent")
    from mock_api import scoring
    from detection.investigator import investigate, SYSTEM
    from detection.evidence import build_packet, packet_to_text
    c = c or _client()
    check("agent prompt is about mules, not Ponzi payouts",
          "MULE" in SYSTEM and "cross" in SYSTEM.lower() and "victim" in SYSTEM.lower())
    accts = c.get("/accounts").json()["accounts"]
    yes = next(a for a in accts if a["verdict"] == "YES" and a["cross_bank_flag"])
    r = c.post(f"/v1/investigate/{yes['account']}")
    check("/v1/investigate works without an API key", r.status_code == 200)
    n = r.json()
    check("fallback is labelled template_fallback", n["source"] == "template_fallback")
    check("cross-bank YES account is escalated", n["recommendation"] == "escalate")
    check("fallback note names banks / KYC request", "bank" in n["what_would_settle_it"].lower())
    ev = n["evidence"]
    check("evidence packet carries reason codes and chain context",
          ev["reason_codes"] and ev["chain"]["chain_depth"] >= 3
          and ev["chain"]["upstream"] and ev["chain"]["downstream"])
    df, s = scoring.get_scored()
    fired_scored = {d["signal"] for d in s.loc[yes["account"], "reason_details"]}
    fired_packet = {x["signal"] for x in ev["signals_fired"]}
    check("packet's fired signals match what the scorer fired",
          fired_packet == fired_scored)
    txt = packet_to_text(build_packet(s, yes["account"], df=df))
    check("prompt text includes money-movement section", "MONEY MOVEMENT" in txt)

    class Boom:
        def generate_content(self, p):
            raise RuntimeError("simulated outage")
    n2 = investigate(s, yes["account"], df=df, client=Boom())
    check("model failure degrades to template", n2["source"] == "template_fallback"
          and "simulated outage" in n2["fallback_reason"])
    t = c.post("/v1/triage", json={})
    check("/v1/triage works", t.status_code == 200 and len(t.json()["notes"]) >= 1)
    risk = {a["account"]: a["risk_score"] for a in c.get("/accounts").json()["accounts"]}
    check("agent did not modify any risk score",
          risk == {a["account"]: a["risk_score"] for a in accts})
    return c


def step6_streaming(c=None):
    print("Step 6 - streaming replay")
    import json
    import time
    c = c or _client()
    t = time.time()
    r = c.get("/v1/stream/replay", params={"checkpoints": 20})
    took = time.time() - t
    check("/v1/stream/replay responds", r.status_code == 200, f"{took:.1f}s")
    res = r.json()
    json.dumps(res)
    sm = res["summary"]
    check("replay tracks mule chains", sm["target_kind"] == "mule_chain")
    check("20 checkpoints replayed", sm["checkpoints"] == 20)
    check("every planted chain caught during replay",
          sm["chains_caught"] == sm["chains_total"] == 6)
    check("no non-mule reaches YES at any checkpoint", sm["max_false_positive_yes"] == 0)
    check("no legit hub flagged at any checkpoint", sm["max_legit_hubs_flagged"] == 0)
    tl = res["timeline"]
    check("stream position increases monotonically",
          all(a["transactions_seen"] < b["transactions_seen"] for a, b in zip(tl, tl[1:])))
    check("detection unfolds over time (not all caught at checkpoint 1)",
          tl[0]["tracked_caught_yes"] < tl[-1]["tracked_caught_yes"])
    caught = [ch for ch in res["chains"] if ch["caught"]]
    check("chains caught before all their cash left",
          all(ch["cash_out_prevented_pct"] > 0 for ch in caught),
          f"mean {sm['mean_cash_out_prevented_pct']}% of cash-out still preventable")
    t = time.time()
    c.get("/v1/stream/replay", params={"checkpoints": 20})
    check("second call served from cache", time.time() - t < 2)
    slim = c.get("/v1/stream/replay", params={"include_flagged": False}).json()
    check("include_flagged=false drops per-checkpoint account lists",
          "flagged" not in slim["timeline"][0])
    check("checkpoints out of range rejected",
          c.get("/v1/stream/replay", params={"checkpoints": 1}).status_code == 400)
    return c


def _graph_ok(g):
    ids = {n["id"] for n in g["nodes"]}
    return (len(ids) == len(g["nodes"])
            and all(e["source"] in ids and e["target"] in ids for e in g["edges"]))


def step7_graph(c=None):
    print("Step 7 - graph API")
    from datetime import datetime
    c = c or _client()
    r = c.get("/v1/graph")
    check("/v1/graph responds", r.status_code == 200)
    g = r.json()
    check("no dangling edges, unique node ids (suspicious)", _graph_ok(g),
          f"{g['stats']['nodes']} nodes, {g['stats']['edges']} edges")
    n = next(x for x in g["nodes"] if x["kind"] == "account")
    for k in ("id", "bank_id", "verdict", "risk_score_100", "style_group",
              "reason_codes", "ground_truth", "detected"):
        check(f"node has {k}", k in n)
    e = g["edges"][0]
    for k in ("source", "target", "amount", "timestamp", "cross_bank"):
        check(f"edge has {k}", k in e)
    check("edge timestamps are ISO 8601",
          all(datetime.fromisoformat(x["timestamp"]) for x in g["edges"][:50]))
    groups = g["stats"]["by_style_group"]
    check("mule chains and legit hubs are marked distinctly",
          groups.get("mule_chain") == 36 and groups.get("legit_hub") == 12)
    check("clusters list every planted chain and hub",
          len(g["clusters"]["mule_chains"]) == 6 and len(g["clusters"]["hub_clusters"]) >= 12)
    check("no node is both mule_chain and legit_hub",
          not any(x["style_group"] == "mule_chain" and (x["ground_truth"] or {}).get("role") == "legit_hub"
                  for x in g["nodes"]))
    check("cash-out terminals are per account, not one shared hub",
          all(x["id"].startswith("cash:") for x in g["nodes"] if x["kind"] == "cash_out")
          and groups.get("cash_out", 0) > 1)
    ch = c.get("/v1/graph", params={"scope": "chain", "chain_id": "M1"}).json()
    check("chain scope: valid graph, only M1 flow edges",
          _graph_ok(ch) and all(x["chain_id"] == "M1" for x in ch["edges"]))
    check("chain scope: mule nodes are exactly M1's members",
          {x["ground_truth"]["chain_id"] for x in ch["nodes"] if x["style_group"] == "mule_chain"} == {"M1"})
    acc = next(x["id"] for x in g["nodes"] if x["style_group"] == "mule_chain")
    eg = c.get("/v1/graph", params={"scope": "account", "account": acc, "hops": 1}).json()
    check("account scope: valid ego graph containing the account",
          _graph_ok(eg) and acc in {x["id"] for x in eg["nodes"]})
    ag = c.get("/v1/graph", params={"scope": "all", "aggregate": True}).json()
    check("aggregate: one edge per pair with counts", _graph_ok(ag)
          and len({(x["source"], x["target"]) for x in ag["edges"]}) == len(ag["edges"])
          and all(x["count"] >= 1 for x in ag["edges"]))
    check("unknown chain -> 404",
          c.get("/v1/graph", params={"scope": "chain", "chain_id": "NOPE"}).status_code == 404)
    check("bad scope -> 400", c.get("/v1/graph", params={"scope": "x"}).status_code == 400)
    tr = c.get("/v1/graph", params={"scope": "all", "max_edges": 100}).json()
    check("max_edges truncates and says so", tr["truncated"] and len(tr["edges"]) == 100 and _graph_ok(tr))
    return c


if __name__ == "__main__":
    steps = sys.argv[1:] or ["1", "2", "3", "4", "5", "6", "7"]
    if "1" in steps:
        step1_dataset()
    if "2" in steps:
        step2_signals()
    c = None
    if "3" in steps:
        c = step3_reason_codes()
    if "4" in steps:
        c = step4_metrics(c)
    if "5" in steps:
        c = step5_agent(c)
    if "6" in steps:
        c = step6_streaming(c)
    if "7" in steps:
        step7_graph(c)
    print(f"\nALL {len(RESULTS)} CHECKS PASSED")
