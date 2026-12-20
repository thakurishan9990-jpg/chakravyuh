"""Checks for the /api adapter the React frontend uses.

    PYTHONPATH=. venv/bin/python tests/check_api.py

Uses a temporary database, so the stored dataset is untouched.
"""

import json
import os
import re
import sys
import tempfile
from datetime import datetime

_tmp = tempfile.TemporaryDirectory()
os.environ["CHAKRAVYUH_DB"] = os.path.join(_tmp.name, "check.db")
os.environ.pop("GEMINI_API_KEY", None)      # never call the real model
os.environ.pop("GOOGLE_API_KEY", None)
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient  # noqa: E402
from mock_api.app import app  # noqa: E402

N = 0
VERDICTS = {"CONFIRMED", "REVIEW", "CLEAR"}


def check(name, cond, detail=""):
    global N
    N += 1
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    if not cond:
        sys.exit(1)


def get(c, path, status=200):
    r = c.get("/api/" + path)
    check(f"GET /api/{path} -> {status}", r.status_code == status, str(r.status_code))
    return r.json()


def run(c, seed):
    print(f"Dataset seed {seed}")
    c.post("/simulate", params={"mode": "mule", "seed": seed})
    raw = {a["account"]: a for a in c.get("/accounts").json()["accounts"]}
    s = get(c, "summary")
    check("summary counts match /accounts", s["accounts_monitored"] == len(raw)
          == sum(b["count"] for b in s["risk_distribution"]))
    check("five banks, six chains", (s["banks_connected"], s["active_mule_chains"]) == (5, 6))
    check("bank flows cross banks", all(f["from_bank"] != f["to_bank"] for f in s["bank_flows"]))

    g = get(c, "graph")
    nodes = {n["id"]: n for n in g["nodes"]}
    cf = get(c, "crypto/flows")
    check("crypto off-ramps: one wallet per detected chain, linked from graph accounts",
          0 < len(cf["wallets"]) <= 3 and len({w["address"] for w in cf["wallets"]}) == len(cf["wallets"])
          and all(len(w["activity"]) == 6 for w in cf["wallets"])
          and all(l["source"] in nodes and l["amount"] > 0 for l in cf["links"]),
          f"{len(cf['wallets'])} wallets, {len(cf['links'])} links")
    check("graph ids unique, no dangling edges", len(nodes) == len(g["nodes"]) and all(
        e["source"] in nodes and e["target"] in nodes for e in g["edges"]),
        f"{len(nodes)} nodes, {len(g['edges'])} edges")
    check("verdicts translated", {n["verdict"] for n in g["nodes"]} <= VERDICTS)
    check("landing page accounts exist in their banks", all(
        nodes[f"ACC-{code}-{20417 + i * 127}"]["bank"].startswith(name) for i, (code, name) in
        enumerate([("NF", "North"), ("SC", "Sahyog"), ("MB", "Merid"), ("KB", "Kaveri"), ("LS", "Lake")])))

    # Detected chains, checked against the planted ones
    planted, detected = {}, {}
    for vpa, a in raw.items():
        if a["is_mule"]:
            view = c.get("/api/accounts/" + vpa).json()
            planted.setdefault(a["account_group"], set()).add(view["id"])
            detected.setdefault(nodes[view["id"]]["chain_id"], set()).add(view["id"])
    check("detected chains equal planted chains", None not in detected and
          sorted(map(sorted, planted.values())) == sorted(map(sorted, detected.values())))

    case = get(c, "case-study")
    trail = c.get("/api/accounts/" + case["accounts"][0]["id"]).json()["trail"]
    hops = {(t["from"], t["to"]): t["amount"] for t in trail}
    ids = [a["id"] for a in case["accounts"]]
    pairs = list(zip(ids, ids[1:]))
    check("case study matches the linked account's money trail",
          len(pairs) == case["transfers"] and all(p in hops for p in pairs)
          and hops[pairs[0]] == case["first_amount"] and hops[pairs[-1]] == case["last_amount"]
          and case["banks"] == len({a["bank"] for a in case["accounts"]}), json.dumps(case))

    al = get(c, "alerts?limit=20")
    check("alerts newest first, flagged only", 0 < len(al) <= 20 and all(
        a["verdict"] != "CLEAR" for a in al)
        and [a["timestamp"] for a in al] == sorted((a["timestamp"] for a in al), reverse=True))
    check("no timestamp is in the future",
          all(datetime.fromisoformat(a["timestamp"]).timestamp() <= datetime.now().timestamp() for a in al))

    for n in g["nodes"]:
        a = c.get("/api/accounts/" + n["id"]).json()
        total = sum(r["contribution"] for r in a["reasons"])
        ok = (a["id"] == n["id"] and a["risk_score"] == n["risk_score"] and len(a["profile"]) == 5
              and a["profile"].keys() == a["merchant_baseline"].keys()
              and all(t["gap_minutes"] >= 0 for t in a["trail"])
              and (not a["reasons"] or abs(total - a["risk_score"]) <= 5))
        if not ok:
            check("account view " + n["id"], False, json.dumps(a)[:600])
    check("every graph account opens; reasons add up to the score", True, f"{len(nodes)} accounts")
    get(c, "accounts/ACC-XX-00000", 404)

    for body in ({"target_type": "account", "target_id": "ACC-NF-20417"},
                 {"target_type": "chain", "target_id": "CH-1"},
                 {"target_type": "triage", "target_id": "all"}):
        r = c.post("/api/investigate", json=body)
        rep = r.json().get("report", {})
        check(f"investigate {body['target_type']}", r.status_code == 200 and rep["verdict"] in VERDICTS
              and rep["evidence"] and r.json()["steps"] and not re.search(r"@upi|\bBANK_[A-E]\b|[A-Z]_[A-Z][a-z]", r.text))
    check("investigate unknown chain -> 404", c.post(
        "/api/investigate", json={"target_type": "chain", "target_id": "CH-99"}).status_code == 404)

    m, e = get(c, "metrics"), c.get("/v1/evaluation").json()["summary"]
    check("metrics match /v1/evaluation", all(m[k] == e[k] for k in
                                              ("precision", "recall", "false_positive_rate")))
    check("101 thresholds, 5 banks", (len(m["thresholds"]), len(m["per_bank"])) == (101, 5))
    fp = get(c, "false-positives")
    check("cleared accounts are CLEAR hubs", len(fp["cleared"]) == 12 and all(
        nodes[x["account_id"]]["verdict"] == "CLEAR" for x in fp["cleared"]))

    cursor, seen, flagged = -1, [], 0
    while True:
        page = c.get("/api/feed", params={"after": cursor, "limit": 500}).json()
        seen += [t["id"] for t in page["transactions"]]
        flagged += sum(t["suspicious"] for t in page["transactions"])
        cursor = page["next"]
        if len(seen) != len(set(seen)):
            break
    check("feed pages through every transfer, then repeats", flagged > 0 and len(set(seen)) == sum(
        t["type"] != "withdrawal" for t in c.get("/transactions").json()), f"{len(set(seen))} transfers")


with TestClient(app) as client:
    get(client, "summary", 503)
    get(client, "crypto/flows", 503)
    for sd in (42, 7):
        run(client, sd)
    print("Feedback")
    bad = client.post("/api/feedback", json={"account_id": "ACC-NF-20417", "action": "MAYBE", "note": "x"})
    check("bad action rejected", bad.status_code == 422)
    ok = client.post("/api/feedback", json={"account_id": "ACC-NF-20417", "action": "CLEAR", "note": "Checked"})
    check("feedback stored and listed", ok.status_code == 200
          and client.get("/api/false-positives").json()["feedback_log"][0] == ok.json())
    r = client.get("/api/summary", headers={"Origin": "http://localhost:5173"})
    check("CORS allows the Vite dev server",
          r.headers.get("access-control-allow-origin") == "http://localhost:5173")
print(f"\nALL {N} CHECKS PASSED")
