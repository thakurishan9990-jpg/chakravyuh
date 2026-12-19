import sqlite3
import os

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.abspath(os.path.join(_THIS_DIR, "..", "data"))
os.makedirs(DATA_DIR, exist_ok=True)
# CHAKRAVYUH_DB points tests at a throwaway database: /simulate clears the table
DB_PATH = os.environ.get("CHAKRAVYUH_DB") or os.path.join(DATA_DIR, "transactions.db")


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender TEXT NOT NULL,
            receiver TEXT NOT NULL,
            amount REAL NOT NULL,
            type TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            is_scam INTEGER NOT NULL DEFAULT 0,
            scheme_id TEXT,
            category TEXT DEFAULT 'p2p',
            city TEXT,
            lat REAL,
            lon REAL,
            sender_bank TEXT,
            receiver_bank TEXT,
            sender_role TEXT,
            receiver_role TEXT,
            sender_group TEXT,
            receiver_group TEXT,
            chain_id TEXT
        )
        """
    )
    # Add columns if upgrading an older database
    existing = {r[1] for r in conn.execute("PRAGMA table_info(transactions)")}
    for col, decl in [("category", "TEXT DEFAULT 'p2p'"), ("city", "TEXT"),
                      ("lat", "REAL"), ("lon", "REAL"),
                      # FIN06 multi-bank fields (bank per account, ground truth)
                      ("sender_bank", "TEXT"), ("receiver_bank", "TEXT"),
                      ("sender_role", "TEXT"), ("receiver_role", "TEXT"),
                      ("sender_group", "TEXT"), ("receiver_group", "TEXT"),
                      ("chain_id", "TEXT")]:
        if col not in existing:
            conn.execute(f"ALTER TABLE transactions ADD COLUMN {col} {decl}")
    # Analyst decisions. Kept apart so reloading a dataset does not erase them.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT NOT NULL,
            action TEXT NOT NULL,
            note TEXT NOT NULL,
            "by" TEXT NOT NULL,
            timestamp TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


_NULL_SENTINELS = {"", "none", "nan", "null", "na"}

COLUMNS = ["sender", "receiver", "amount", "type", "timestamp", "is_scam",
           "scheme_id", "category", "city", "lat", "lon",
           "sender_bank", "receiver_bank", "sender_role", "receiver_role",
           "sender_group", "receiver_group", "chain_id"]

_INSERT_SQL = (
    f"INSERT INTO transactions ({', '.join(COLUMNS)}) "
    f"VALUES ({', '.join(':' + c for c in COLUMNS)})"
)


def _clean(tx: dict) -> dict:
    """Normalise sentinel strings to real NULLs before they reach SQLite.

    A scheme_id written as the string "None" is not NULL, so downstream
    .notna() checks treat every ordinary row as part of a scam ring. Catch it
    at the boundary rather than defending against it everywhere later.
    """
    tx = dict(tx)
    for c in COLUMNS:
        tx.setdefault(c, None)
    for field in ("scheme_id", "city", "category", "chain_id",
                  "sender_group", "receiver_group"):
        v = tx.get(field)
        if isinstance(v, str) and v.strip().lower() in _NULL_SENTINELS:
            tx[field] = None
    if tx.get("category") is None:
        tx["category"] = "p2p"
    return tx


def insert_transaction(tx: dict):
    tx = _clean(tx)
    conn = get_conn()
    conn.execute(_INSERT_SQL, tx)
    conn.commit()
    conn.close()


def insert_many(txs: list):
    """Bulk insert - far faster than one-at-a-time for 13k rows."""
    txs = [_clean(t) for t in txs]
    conn = get_conn()
    conn.executemany(_INSERT_SQL, txs)
    conn.commit()
    conn.close()


def fetch_all_transactions():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM transactions ORDER BY timestamp ASC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def clear_transactions():
    conn = get_conn()
    conn.execute("DELETE FROM transactions")
    conn.commit()
    conn.close()


def insert_feedback(row: dict):
    conn = get_conn()
    conn.execute('INSERT INTO feedback (account_id, action, note, "by", timestamp) '
                 "VALUES (:account_id, :action, :note, :by, :timestamp)", row)
    conn.commit()
    conn.close()
    return row


def fetch_feedback(limit=100):
    conn = get_conn()
    rows = conn.execute('SELECT account_id, action, note, "by", timestamp FROM feedback '
                        "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]
