import hashlib
import sqlite3
from datetime import datetime, timezone

MICRO = 1_000_000          # we store epsilon as whole "micro-units" so there are no float errors
GENESIS = "0" * 64         # the "previous hash" of the very first audit row


class BudgetExceeded(Exception):
    pass


class UnknownAnalyst(Exception):
    pass


def to_micro(epsilon):
    micro = round(epsilon * MICRO)
    if micro <= 0:
        raise ValueError("epsilon must be positive")
    return micro


SCHEMA = """
CREATE TABLE IF NOT EXISTS analysts (
    analyst_id  TEXT PRIMARY KEY,
    total_micro INTEGER NOT NULL,
    spent_micro INTEGER NOT NULL DEFAULT 0,
    CHECK (spent_micro >= 0 AND spent_micro <= total_micro)
);
CREATE TABLE IF NOT EXISTS audit (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    ts            TEXT NOT NULL,
    analyst_id    TEXT NOT NULL,
    event         TEXT NOT NULL,
    epsilon_micro INTEGER NOT NULL,
    detail        TEXT NOT NULL,
    prev_hash     TEXT NOT NULL,
    hash          TEXT NOT NULL
);
"""


def _hash(prev, ts, analyst_id, event, micro, detail):
    text = "|".join([prev, ts, analyst_id, event, str(micro), detail])
    return hashlib.sha256(text.encode()).hexdigest()


class Ledger:
    def __init__(self, path):
        self.path = path
        conn = self._connect()
        conn.executescript(SCHEMA)
        conn.close()

    def _connect(self):
        # a new connection per call keeps threads from sharing one connection
        return sqlite3.connect(self.path, timeout=30, isolation_level=None)

    def _write_audit(self, conn, analyst_id, event, micro, detail):
        row = conn.execute("SELECT hash FROM audit ORDER BY id DESC LIMIT 1").fetchone()
        prev = row[0] if row else GENESIS
        ts = datetime.now(timezone.utc).isoformat()
        h = _hash(prev, ts, analyst_id, event, micro, detail)
        conn.execute(
            "INSERT INTO audit (ts, analyst_id, event, epsilon_micro, detail, prev_hash, hash) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (ts, analyst_id, event, micro, detail, prev, h),
        )

    def _transaction(self, action):
        """Run action(conn) as one all-or-nothing step that nobody else can interleave with."""
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")   # take the write lock NOW, before reading
            try:
                result = action(conn)
                conn.execute("COMMIT")
                return result
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        finally:
            conn.close()

    def _get(self, conn, analyst_id):
        row = conn.execute(
            "SELECT total_micro, spent_micro FROM analysts WHERE analyst_id = ?",
            (analyst_id,),
        ).fetchone()
        if row is None:
            raise UnknownAnalyst(analyst_id)
        return row

    def create_analyst(self, analyst_id, total_epsilon):
        total = to_micro(total_epsilon)

        def action(conn):
            try:
                conn.execute(
                    "INSERT INTO analysts (analyst_id, total_micro) VALUES (?, ?)",
                    (analyst_id, total),
                )
            except sqlite3.IntegrityError:
                raise ValueError("analyst already exists: " + analyst_id)
            self._write_audit(conn, analyst_id, "create", total, "")

        self._transaction(action)

    def reserve(self, analyst_id, epsilon, detail=""):
        """Spend epsilon from the analyst's budget, or raise BudgetExceeded."""
        micro = to_micro(epsilon)

        def action(conn):
            total, spent = self._get(conn, analyst_id)
            if spent + micro > total:
                raise BudgetExceeded("not enough budget left")
            conn.execute(
                "UPDATE analysts SET spent_micro = spent_micro + ? WHERE analyst_id = ?",
                (micro, analyst_id),
            )
            self._write_audit(conn, analyst_id, "reserve", micro, detail)

        self._transaction(action)

    def refund(self, analyst_id, epsilon, detail=""):
        """Give epsilon back (used when a query fails after its budget was reserved)."""
        micro = to_micro(epsilon)

        def action(conn):
            total, spent = self._get(conn, analyst_id)
            if micro > spent:
                raise ValueError("cannot refund more than was spent")
            conn.execute(
                "UPDATE analysts SET spent_micro = spent_micro - ? WHERE analyst_id = ?",
                (micro, analyst_id),
            )
            self._write_audit(conn, analyst_id, "refund", micro, detail)

        self._transaction(action)

    def remaining(self, analyst_id):
        conn = self._connect()
        try:
            total, spent = self._get(conn, analyst_id)
        finally:
            conn.close()
        return (total - spent) / MICRO

    def verify_chain(self):
        """True if no audit row was changed, deleted or reordered."""
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT ts, analyst_id, event, epsilon_micro, detail, prev_hash, hash "
                "FROM audit ORDER BY id"
            ).fetchall()
        finally:
            conn.close()
        prev = GENESIS
        for ts, analyst_id, event, micro, detail, prev_hash, h in rows:
            if prev_hash != prev:
                return False
            if _hash(prev, ts, analyst_id, event, micro, detail) != h:
                return False
            prev = h
        return True
