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


if __name__ == "__main__":
    steps = sys.argv[1:] or ["1"]
    if "1" in steps:
        step1_dataset()
    print(f"\nALL {len(RESULTS)} CHECKS PASSED")
