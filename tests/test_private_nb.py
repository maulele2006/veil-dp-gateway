import pytest
from data.gen_data import build_db
from veil.executor import open_readonly
from veil.ledger import Ledger, BudgetExceeded
from veil.private_nb import (
    count_queries, fit, exact_asker, veil_asker, accuracy, majority_accuracy,
)


@pytest.fixture(scope="module")
def db_path(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("nb") / "data.db")
    build_db(path, total_rows=20000, seed=3)
    return path


@pytest.fixture
def conn(db_path):
    c = open_readonly(db_path)
    yield c
    c.close()


@pytest.fixture
def ledger(tmp_path):
    return Ledger(str(tmp_path / "ledger.db"))


def test_needs_thirteen_queries():
    assert len(count_queries()) == 13


def test_non_private_model_beats_guessing(conn):
    model = fit(exact_asker(conn), 1.0)
    assert accuracy(model, conn) > majority_accuracy(conn)


def test_training_spends_exactly_the_budget(ledger, conn):
    ledger.create_analyst("a", 13.0)
    fit(veil_asker(ledger, "a", conn), 13.0)
    assert ledger.remaining("a") == 0.0
    assert ledger.verify_chain() is True


def test_huge_epsilon_matches_non_private(ledger, conn):
    ledger.create_analyst("a", 1300.0)
    private = accuracy(fit(veil_asker(ledger, "a", conn), 1300.0), conn)
    exact = accuracy(fit(exact_asker(conn), 1.0), conn)
    assert abs(private - exact) < 0.005


def test_trainer_cannot_exceed_budget(ledger, conn):
    ledger.create_analyst("poor", 1.0)
    with pytest.raises(BudgetExceeded):
        fit(veil_asker(ledger, "poor", conn), 13.0)
