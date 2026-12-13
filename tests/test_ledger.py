import sqlite3
from concurrent.futures import ThreadPoolExecutor
import pytest
from veil.ledger import Ledger, BudgetExceeded, UnknownAnalyst


@pytest.fixture
def ledger(tmp_path):
    return Ledger(str(tmp_path / "ledger.db"))


def test_create_and_remaining(ledger):
    ledger.create_analyst("a", 1.0)
    assert ledger.remaining("a") == 1.0


def test_duplicate_analyst_rejected(ledger):
    ledger.create_analyst("a", 1.0)
    with pytest.raises(ValueError):
        ledger.create_analyst("a", 1.0)


def test_reserve_reduces_remaining(ledger):
    ledger.create_analyst("a", 1.0)
    ledger.reserve("a", 0.25)
    assert ledger.remaining("a") == 0.75


def test_over_budget_refused_and_nothing_spent(ledger):
    ledger.create_analyst("a", 1.0)
    with pytest.raises(BudgetExceeded):
        ledger.reserve("a", 1.5)
    assert ledger.remaining("a") == 1.0


def test_exact_exhaustion(ledger):
    ledger.create_analyst("a", 1.0)
    for _ in range(10):
        ledger.reserve("a", 0.1)
    assert ledger.remaining("a") == 0.0
    with pytest.raises(BudgetExceeded):
        ledger.reserve("a", 0.1)


def test_refund_restores_budget(ledger):
    ledger.create_analyst("a", 1.0)
    ledger.reserve("a", 0.4)
    ledger.refund("a", 0.4)
    assert ledger.remaining("a") == 1.0


def test_cannot_refund_more_than_spent(ledger):
    ledger.create_analyst("a", 1.0)
    ledger.reserve("a", 0.1)
    with pytest.raises(ValueError):
        ledger.refund("a", 0.5)


def test_unknown_analyst(ledger):
    with pytest.raises(UnknownAnalyst):
        ledger.reserve("nobody", 0.1)


@pytest.mark.parametrize("epsilon", [0, -1, 1e-9])
def test_bad_epsilon_rejected(ledger, epsilon):
    ledger.create_analyst("a", 1.0)
    with pytest.raises(ValueError):
        ledger.reserve("a", epsilon)


def test_budget_survives_restart(tmp_path):
    path = str(tmp_path / "ledger.db")
    first = Ledger(path)
    first.create_analyst("a", 1.0)
    first.reserve("a", 0.3)
    second = Ledger(path)  # like restarting the server
    assert second.remaining("a") == 0.7


def test_audit_chain_valid(ledger):
    ledger.create_analyst("a", 1.0)
    ledger.reserve("a", 0.1, "q1")
    ledger.reserve("a", 0.1, "q2")
    ledger.refund("a", 0.1, "q2 failed")
    assert ledger.verify_chain() is True


def test_tampering_is_detected(tmp_path):
    path = str(tmp_path / "ledger.db")
    ledger = Ledger(path)
    ledger.create_analyst("a", 1.0)
    ledger.reserve("a", 0.5, "q1")
    ledger.reserve("a", 0.3, "q2")
    conn = sqlite3.connect(path)
    conn.execute("UPDATE audit SET epsilon_micro = 1 WHERE id = 2")  # cover up a spend
    conn.commit()
    conn.close()
    assert ledger.verify_chain() is False


def test_database_refuses_overspend(tmp_path):
    path = str(tmp_path / "ledger.db")
    ledger = Ledger(path)
    ledger.create_analyst("a", 1.0)
    conn = sqlite3.connect(path)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE analysts SET spent_micro = total_micro + 1")
    conn.close()


def test_50_threads_cannot_overspend(tmp_path):
    # budget 2.0, each request costs 0.1 -> exactly 20 may succeed
    path = str(tmp_path / "ledger.db")
    ledger = Ledger(path)
    ledger.create_analyst("a", 2.0)

    def try_reserve(i):
        try:
            ledger.reserve("a", 0.1, "query %d" % i)
            return True
        except BudgetExceeded:
            return False

    with ThreadPoolExecutor(max_workers=50) as pool:
        results = list(pool.map(try_reserve, range(50)))

    assert sum(results) == 20
    assert ledger.remaining("a") == 0.0
    assert ledger.verify_chain() is True
    conn = sqlite3.connect(path)
    reserves = conn.execute("SELECT COUNT(*) FROM audit WHERE event = 'reserve'").fetchone()[0]
    conn.close()
    assert reserves == 20
