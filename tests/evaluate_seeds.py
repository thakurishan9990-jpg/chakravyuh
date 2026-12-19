"""Detector accuracy on freshly generated datasets: the README's numbers.

    PYTHONPATH=. venv/bin/python tests/evaluate_seeds.py

Rule thresholds were set on seed 42. The other seeds are new data from the same
generator, so they show stability, not real-world accuracy.
"""

from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from detection.detector import score_accounts
from detection.evaluation import evaluate_detection
from detection.features import build_feature_matrix, build_txn_graph
from generator.generator import generate_dataset

SEEDS = [42] + list(range(1, 21))


def run(seed):
    df = pd.DataFrame(generate_dataset(mode="mule", seed=seed))
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    e = evaluate_detection(score_accounts(build_feature_matrix(df, build_txn_graph(df))))
    return {"seed": seed, "points": e["operating_points"], "chains": e["chains"],
            "hubs": e["legit_hubs"]}


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        results = list(pool.map(run, SEEDS))
    for name, rows in (("seed 42", results[:1]), (f"{len(SEEDS) - 1} other seeds", results[1:])):
        print(name)
        for point, label in (("verdict_yes", "CONFIRMED"),
                             ("verdict_yes_or_maybe", "CONFIRMED or REVIEW")):
            m = [r["points"][point] for r in rows]
            tp, fp, fn, tn = (sum(x[k] for x in m) for k in (
                "true_positives", "false_positives", "false_negatives", "true_negatives"))
            recalls = [x["recall"] for x in m]
            print(f"  {label:20} precision {tp / (tp + fp):.1%}  recall {tp / (tp + fn):.1%} "
                  f"(lowest {min(recalls):.1%})  FPR {fp / (fp + tn):.2%}  "
                  f"[tp {tp} fp {fp} fn {fn} tn {tn}]")
        print(f"  chains detected {sum(r['chains']['detected'] for r in rows)}"
              f"/{sum(r['chains']['total'] for r in rows)}, legitimate hubs confirmed as mules "
              f"{sum(r['hubs']['flagged'] for r in rows)}/{sum(r['hubs']['total'] for r in rows)}")
