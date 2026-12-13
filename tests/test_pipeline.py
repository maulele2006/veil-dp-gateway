import sqlite3
import pytest
from data.gen_data import build_db
from veil.analyzer import AnalysisError
from veil.catalog import get_column
from veil.executor import open_readonly, execute_exact
from veil.ledger import Ledger, BudgetExceeded
from veil.lexer import LexError
from veil.parser import ParseError, parse
from veil.pipeline import answer


@pytest.fixture(scope="module")
def db_path(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("pipe") / "data.db")
    build_db(path, total_rows=20000, seed=3)
    return path


@pytest.fixture
def conn(db_path):
    c = open_readonly(db_path)
    yield c
    c.close()


@pytest.fixture
def ledger(tmp_path):
    led = Ledger(str(tmp_path / "ledger.db"))
    led.create_analyst("a", 10.0)
    return led


def exact(sql, conn):
    return execute_exact(parse(sql), conn)[None]


def test_count_is_close_with_big_epsilon(ledger, conn):
    sql = "SELECT COUNT(*) FROM patients WHERE age > 30"
    result = answer(sql, "a", 5.0, ledger, conn)
    true_count = exact(sql, conn)[0]
    assert abs(result["rows"][0]["values"]["count"] - true_count) < 5


def test_budget_is_charged(ledger, conn):
    answer("SELECT COUNT(*) FROM patients", "a", 0.5, ledger, conn)
    assert ledger.remaining("a") == 9.5


def test_over_budget_refused(ledger, conn):
    with pytest.raises(BudgetExceeded):
        answer("SELECT COUNT(*) FROM patients", "a", 11.0, ledger, conn)
    assert ledger.remaining("a") == 10.0


def test_syntax_error_costs_nothing(ledger, conn):
    with pytest.raises((LexError, ParseError)):
        answer("SELEKT COUNT(*) FROM patients", "a", 1.0, ledger, conn)
    assert ledger.remaining("a") == 10.0


def test_invalid_query_costs_nothing(ledger, conn):
    with pytest.raises(AnalysisError):
        answer("SELECT SUM(sex) FROM patients", "a", 1.0, ledger, conn)
    assert ledger.remaining("a") == 10.0


def test_failure_after_reserve_is_refunded(ledger, conn, monkeypatch):
    def boom(query, c):
        raise RuntimeError("database exploded")

    monkeypatch.setattr("veil.pipeline.execute_exact", boom)
    with pytest.raises(RuntimeError):
        answer("SELECT COUNT(*) FROM patients", "a", 1.0, ledger, conn)
    assert ledger.remaining("a") == 10.0
    assert ledger.verify_chain() is True
    c = sqlite3.connect(ledger.path)
    events = [r[0] for r in c.execute("SELECT event FROM audit ORDER BY id")]
    c.close()
    assert events == ["create", "reserve", "refund"]


def test_group_by_returns_every_public_group(ledger, conn):
    result = answer("SELECT sex, COUNT(*) FROM patients GROUP BY sex", "a", 1.0, ledger, conn)
    groups = [row["group"] for row in result["rows"]]
    assert sorted(groups) == sorted(get_column("sex").domain)


def test_avg_close_with_big_epsilon(ledger, conn):
    result = answer("SELECT AVG(age) FROM patients", "a", 5.0, ledger, conn)
    true_avg = conn.execute("SELECT AVG(age) FROM patients").fetchone()[0]
    assert abs(result["rows"][0]["values"]["avg_age"] - true_avg) < 0.5


def test_two_aggregates_in_one_query(ledger, conn):
    result = answer("SELECT COUNT(*), SUM(cost) FROM patients", "a", 2.0, ledger, conn)
    assert set(result["rows"][0]["values"]) == {"count", "sum_cost"}
