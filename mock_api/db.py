import os

# --- Backend selection ------------------------------------------------------
# Local dev (no DATABASE_URL): same SQLite file as before, nothing changes.
# Production on Vercel: Vercel's serverless filesystem is read-only except for
# an ephemeral /tmp that isn't shared across instances, so a SQLite file can't
# be used as real storage there. Set DATABASE_URL to a Supabase/Postgres
# connection string (use the pooled "Transaction" connection on port 6543,
# not the direct one, so many short-lived serverless invocations don't
# exhaust Postgres' connection limit) and this module switches automatically.
#
# POSTGRES_URL is what the Supabase <-> Vercel integration sets automatically,
# so either name works.
DATABASE_URL = (os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or "").strip()
IS_PG = DATABASE_URL.startswith("postgres://") or DATABASE_URL.startswith("postgresql://")

# Query parameters libpq understands. Integration/ORM URLs often carry extras
# (pgbouncer=true for Prisma, supa=base-pooler.x) that libpq rejects with
# "invalid URI query parameter", so anything else is dropped.
_LIBPQ_PARAMS = {"sslmode", "sslrootcert", "sslcert", "sslkey", "connect_timeout",
                 "application_name", "options", "target_session_attrs", "keepalives",
                 "keepalives_idle", "keepalives_interval", "keepalives_count"}


def _normalise_pg_url(url: str) -> str:
    from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k in _LIBPQ_PARAMS]
    if not any(k == "sslmode" for k, _ in query):
        query.append(("sslmode", "require"))
    return urlunsplit(parts._replace(query=urlencode(query)))


if IS_PG:
    import psycopg2
    import psycopg2.extras

    _CONN_URL = _normalise_pg_url(DATABASE_URL)
else:
    import sqlite3

    _THIS_DIR = os.path.dirname(os.path.abspath(__file__))
    DATA_DIR = os.path.abspath(os.path.join(_THIS_DIR, "..", "data"))
    if os.environ.get("VERCEL"):
        # Deployed without a database configured: only /tmp is writable, and
        # it is wiped between instances. Keeps the API up instead of crashing,
        # but /health reports it so the missing DATABASE_URL is visible.
        DATA_DIR = "/tmp/chakravyuh-data"
        print("WARNING: no DATABASE_URL/POSTGRES_URL set on Vercel; "
              "using temporary SQLite in /tmp (data will not persist)")
    os.makedirs(DATA_DIR, exist_ok=True)
    DB_PATH = os.path.join(DATA_DIR, "transactions.db")


def get_conn():
    if IS_PG:
        return psycopg2.connect(_CONN_URL, cursor_factory=psycopg2.extras.RealDictCursor)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    cur = conn.cursor()
    if IS_PG:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id BIGSERIAL PRIMARY KEY,
                sender TEXT NOT NULL,
                receiver TEXT NOT NULL,
                amount DOUBLE PRECISION NOT NULL,
                type TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                is_scam INTEGER NOT NULL DEFAULT 0,
                scheme_id TEXT,
                category TEXT DEFAULT 'p2p',
                city TEXT,
                lat DOUBLE PRECISION,
                lon DOUBLE PRECISION
            )
            """
        )
        conn.commit()
    else:
        cur.execute(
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
                lon REAL
            )
            """
        )
        # Add columns if upgrading an older database
        existing = {r[1] for r in conn.execute("PRAGMA table_info(transactions)")}
        for col, decl in [("category", "TEXT DEFAULT 'p2p'"), ("city", "TEXT"),
                          ("lat", "REAL"), ("lon", "REAL")]:
            if col not in existing:
                conn.execute(f"ALTER TABLE transactions ADD COLUMN {col} {decl}")
        conn.commit()
    conn.close()


_NULL_SENTINELS = {"", "none", "nan", "null", "na"}


def _clean(tx: dict) -> dict:
    """Normalise sentinel strings to real NULLs before they reach the DB.

    A scheme_id written as the string "None" is not NULL, so downstream
    .notna() checks treat every ordinary row as part of a scam ring. Catch it
    at the boundary rather than defending against it everywhere later.
    """
    tx = dict(tx)
    for field in ("scheme_id", "city", "category"):
        v = tx.get(field)
        if isinstance(v, str) and v.strip().lower() in _NULL_SENTINELS:
            tx[field] = None
    if tx.get("category") is None:
        tx["category"] = "p2p"
    return tx


_COLS = ("sender", "receiver", "amount", "type", "timestamp", "is_scam",
          "scheme_id", "category", "city", "lat", "lon")

_INSERT_SQLITE = f"""
    INSERT INTO transactions ({", ".join(_COLS)})
    VALUES ({", ".join(":" + c for c in _COLS)})
"""
_INSERT_PG = f"""
    INSERT INTO transactions ({", ".join(_COLS)})
    VALUES ({", ".join("%(" + c + ")s" for c in _COLS)})
"""


def insert_transaction(tx: dict):
    tx = _clean(tx)
    conn = get_conn()
    if IS_PG:
        cur = conn.cursor()
        cur.execute(_INSERT_PG, tx)
    else:
        conn.execute(_INSERT_SQLITE, tx)
    conn.commit()
    conn.close()


def insert_many(txs: list):
    """Bulk insert - far faster than one-at-a-time for 13k rows."""
    txs = [_clean(t) for t in txs]
    conn = get_conn()
    if IS_PG:
        cur = conn.cursor()
        psycopg2.extras.execute_batch(cur, _INSERT_PG, txs, page_size=500)
    else:
        conn.executemany(_INSERT_SQLITE, txs)
    conn.commit()
    conn.close()


def fetch_all_transactions():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM transactions ORDER BY timestamp ASC")
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def clear_transactions():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM transactions")
    conn.commit()
    conn.close()
