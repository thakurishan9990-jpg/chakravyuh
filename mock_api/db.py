import os

# --- Backend selection ------------------------------------------------------
# Local dev (no DATABASE_URL): a SQLite file, as before.
# Production on Vercel: the function filesystem is read-only except for an
# ephemeral /tmp that is not shared across instances, so a SQLite file cannot
# hold real data there. DATABASE_URL (or POSTGRES_URL, which the Supabase <->
# Vercel integration sets) switches this module to Postgres. Use the pooled
# "Transaction" connection (port 6543) so short-lived serverless invocations
# don't exhaust Postgres' connection limit.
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
    # CHAKRAVYUH_DB points tests at a throwaway database: /simulate clears the table
    DB_PATH = os.environ.get("CHAKRAVYUH_DB") or os.path.join(DATA_DIR, "transactions.db")


def get_conn():
    if IS_PG:
        return psycopg2.connect(_CONN_URL, cursor_factory=psycopg2.extras.RealDictCursor)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# Columns added after the first schema, so older databases are upgraded in place.
# (name, sqlite type, postgres type)
_ADDED_COLUMNS = [
    ("category", "TEXT DEFAULT 'p2p'", "TEXT DEFAULT 'p2p'"),
    ("city", "TEXT", "TEXT"),
    ("lat", "REAL", "DOUBLE PRECISION"),
    ("lon", "REAL", "DOUBLE PRECISION"),
    # FIN06 multi-bank fields (bank per account, ground truth)
    ("sender_bank", "TEXT", "TEXT"),
    ("receiver_bank", "TEXT", "TEXT"),
    ("sender_role", "TEXT", "TEXT"),
    ("receiver_role", "TEXT", "TEXT"),
    ("sender_group", "TEXT", "TEXT"),
    ("receiver_group", "TEXT", "TEXT"),
    ("chain_id", "TEXT", "TEXT"),
]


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
                scheme_id TEXT
            )
            """
        )
        for col, _, pg_decl in _ADDED_COLUMNS:
            cur.execute(f"ALTER TABLE transactions ADD COLUMN IF NOT EXISTS {col} {pg_decl}")
        # Analyst decisions. Kept apart so reloading a dataset does not erase them.
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS feedback (
                id BIGSERIAL PRIMARY KEY,
                account_id TEXT NOT NULL,
                action TEXT NOT NULL,
                note TEXT NOT NULL,
                "by" TEXT NOT NULL,
                timestamp TEXT NOT NULL
            )
            """
        )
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
                scheme_id TEXT
            )
            """
        )
        existing = {r[1] for r in conn.execute("PRAGMA table_info(transactions)")}
        for col, sqlite_decl, _ in _ADDED_COLUMNS:
            if col not in existing:
                conn.execute(f"ALTER TABLE transactions ADD COLUMN {col} {sqlite_decl}")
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

_INSERT_SQLITE = (
    f"INSERT INTO transactions ({', '.join(COLUMNS)}) "
    f"VALUES ({', '.join(':' + c for c in COLUMNS)})"
)
_INSERT_PG = (
    f"INSERT INTO transactions ({', '.join(COLUMNS)}) "
    f"VALUES ({', '.join('%(' + c + ')s' for c in COLUMNS)})"
)


def _clean(tx: dict) -> dict:
    """Normalise sentinel strings to real NULLs before they reach the DB.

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
    if IS_PG:
        conn.cursor().execute(_INSERT_PG, tx)
    else:
        conn.execute(_INSERT_SQLITE, tx)
    conn.commit()
    conn.close()


def insert_many(txs: list):
    """Bulk insert - far faster than one-at-a-time for 13k rows."""
    txs = [_clean(t) for t in txs]
    conn = get_conn()
    if IS_PG:
        psycopg2.extras.execute_batch(conn.cursor(), _INSERT_PG, txs, page_size=1000)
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


def transactions_fingerprint():
    """(row count, highest id): changes whenever rows are added or the table
    is reloaded. Lets callers skip re-reading every row when nothing changed,
    which matters once the table lives in a remote Postgres."""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) AS n, MAX(id) AS last_id FROM transactions")
    row = cur.fetchone()
    conn.close()
    n, last_id = (row["n"], row["last_id"]) if IS_PG else (row[0], row[1])
    return int(n or 0), last_id


def clear_transactions():
    conn = get_conn()
    conn.cursor().execute("DELETE FROM transactions")
    conn.commit()
    conn.close()


def insert_feedback(row: dict):
    conn = get_conn()
    if IS_PG:
        conn.cursor().execute(
            'INSERT INTO feedback (account_id, action, note, "by", timestamp) '
            "VALUES (%(account_id)s, %(action)s, %(note)s, %(by)s, %(timestamp)s)", row)
    else:
        conn.execute('INSERT INTO feedback (account_id, action, note, "by", timestamp) '
                     "VALUES (:account_id, :action, :note, :by, :timestamp)", row)
    conn.commit()
    conn.close()
    return row


def fetch_feedback(limit=100):
    conn = get_conn()
    cur = conn.cursor()
    sql = ('SELECT account_id, action, note, "by", timestamp FROM feedback '
           "ORDER BY id DESC LIMIT " + ("%s" if IS_PG else "?"))
    cur.execute(sql, (limit,))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]
