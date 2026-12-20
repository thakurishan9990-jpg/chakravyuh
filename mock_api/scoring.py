"""Scoring layer for the API.

Wraps detection/features.py + detection/detector.py (previously only ever
called in-process by the Streamlit dashboard) behind a small in-memory cache,
so HTTP endpoints in app.py can expose scored accounts to the React frontend
without re-running the Isolation Forest on every request.
"""

import os
import sys

import numpy as np
import pandas as pd

sys.path.append(os.path.join(os.path.dirname(__file__), ".."))

from detection.detector import evaluate as _evaluate           # noqa: E402
from detection.detector import score_accounts as _score_accounts  # noqa: E402
from detection.features import build_feature_matrix, build_txn_graph  # noqa: E402

from db import fetch_all_transactions, transactions_fingerprint  # noqa: E402

_cache = {"nonce": None, "df": None, "scored": None}

# Detection profile used by the API. "mule" (FIN06) by default; set
# CHAKRAVYUH_PROFILE=ponzi to serve the original V1 scoring.
PROFILE = os.environ.get("CHAKRAVYUH_PROFILE", "mule")


def _load_df():
    rows = fetch_all_transactions()
    df = pd.DataFrame(rows)
    if len(df) == 0:
        return df
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    for col, default in [("category", "p2p"), ("city", None),
                          ("lat", np.nan), ("lon", np.nan),
                          ("sender_bank", None), ("receiver_bank", None),
                          ("sender_role", None), ("receiver_role", None),
                          ("sender_group", None), ("receiver_group", None),
                          ("chain_id", None)]:
        if col not in df.columns:
            df[col] = default
    return df


def invalidate():
    _cache["nonce"] = None
    _cache["df"] = None
    _cache["scored"] = None


def get_scored():
    """Returns (df, scored), cached until the table changes. `scored` is None
    when there is no data loaded yet.

    The cache key is a (row count, highest id) query rather than a full read,
    so a warm request costs one tiny query instead of pulling every row from
    Postgres."""
    nonce = transactions_fingerprint()
    if nonce[0] == 0:
        return pd.DataFrame(), None
    if _cache["nonce"] == nonce and _cache["scored"] is not None:
        return _cache["df"], _cache["scored"]

    df = _load_df()
    if len(df) == 0:
        return df, None

    G = build_txn_graph(df)
    fdf = build_feature_matrix(df, G)
    scored = _score_accounts(fdf, profile=PROFILE)

    _cache["nonce"] = nonce
    _cache["df"] = df
    _cache["scored"] = scored
    return df, scored


def evaluate(scored, threshold=0.4):
    return _evaluate(scored, threshold=threshold)
