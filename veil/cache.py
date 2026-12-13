import hashlib
import json
import sqlite3

from veil.ledger import to_micro

SCHEMA = """
CREATE TABLE IF NOT EXISTS cache (
    analyst_id TEXT NOT NULL,
    key        TEXT NOT NULL,
    response   TEXT NOT NULL,
    PRIMARY KEY (analyst_id, key)
);
"""


def normalize(query):
    """One canonical text per question, so reordered WHERE parts match."""
    aggs = ", ".join("%s(%s)" % (a.func.upper(), a.column or "*") for a in query.aggregates)
    conds = sorted("%s %s %r" % (c.column, c.op, c.value) for c in query.conditions)
    return "SELECT %s | %s | FROM %s | WHERE %s | GROUP BY %s" % (
        query.select_column or "", aggs, query.table, " AND ".join(conds), query.group_by or "",
    )


def make_key(analyst_id, query, epsilon):
    text = "%s|%s|%s" % (analyst_id, to_micro(epsilon), normalize(query))
    return hashlib.sha256(text.encode()).hexdigest()


class QueryCache:
    def __init__(self, path):
        self.path = path
        conn = self._connect()
        conn.executescript(SCHEMA)
        conn.close()

    def _connect(self):
        return sqlite3.connect(self.path, timeout=30, isolation_level=None)

    def get(self, analyst_id, key):
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT response FROM cache WHERE analyst_id = ? AND key = ?",
                (analyst_id, key),
            ).fetchone()
        finally:
            conn.close()
        return json.loads(row[0]) if row else None

    def put(self, analyst_id, key, response):
        conn = self._connect()
        try:
            # first answer wins: later answers never replace it
            conn.execute(
                "INSERT OR IGNORE INTO cache (analyst_id, key, response) VALUES (?, ?, ?)",
                (analyst_id, key, json.dumps(response)),
            )
        finally:
            conn.close()
