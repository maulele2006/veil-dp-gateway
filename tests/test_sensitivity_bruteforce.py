import sqlite3
import pytest
from data.gen_data import build_db
from veil.parser import parse
from veil.rewriter import rewrite
from veil.executor import execute_exact

QUERIES = [
    "SELECT COUNT(*) FROM patients",
    "SELECT COUNT(*) FROM patients WHERE age > 40 AND sex = 'F'",
    "SELECT SUM(cost) FROM patients",
    "SELECT SUM(age) FROM patients WHERE diagnosis = 'flu'",
    "SELECT AVG(age) FROM patients",
    "SELECT sex, COUNT(*) FROM patients GROUP BY sex",
    "SELECT diagnosis, SUM(cost) FROM patients GROUP BY diagnosis",
    "SELECT age_band, AVG(cost) FROM patients WHERE cost > 100 GROUP BY age_band",
]


@pytest.fixture(scope="module")
def conn(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("bf") / "small.db")
    build_db(path, total_rows=100, seed=7)
    disk = sqlite3.connect(path)
    mem = sqlite3.connect(":memory:")
    disk.backup(mem)
    disk.close()
    mem.isolation_level = None  # we control transactions ourselves
    return mem


@pytest.mark.parametrize("sql", QUERIES)
def test_delta_covers_every_person(conn, sql):
    query = parse(sql)
    parts = rewrite(query)[2]
    full = execute_exact(query, conn)
    users = [r[0] for r in conn.execute("SELECT DISTINCT user_id FROM patients")]
    assert len(users) > 20

    for u in users:
        conn.execute("BEGIN")
        conn.execute("DELETE FROM patients WHERE user_id = ?", (u,))
        without = execute_exact(query, conn)
        conn.execute("ROLLBACK")  # put the person back

        for i, (name, expr, delta) in enumerate(parts):
            change = sum(abs(full[g][i] - without[g][i]) for g in full)
            assert change <= delta, (
                "removing user %s changed %s by %s, but delta is only %s"
                % (u, name, change, delta)
            )
