import pytest
from fastapi.testclient import TestClient
from data.gen_data import build_db
from veil.api import create_app
from veil.cache import QueryCache, normalize
from veil.executor import open_readonly
from veil.ledger import Ledger
from veil.parser import parse
from veil.pipeline import answer

SQL = "SELECT COUNT(*) FROM patients WHERE age > 30 AND sex = 'F'"
SAME = "SELECT COUNT(*) FROM patients WHERE sex = 'F' AND age > 30"


@pytest.fixture(scope="module")
def db_path(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("cache") / "data.db")
    build_db(path, total_rows=5000, seed=3)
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
    led.create_analyst("b", 10.0)
    return led


@pytest.fixture
def cache(ledger):
    return QueryCache(ledger.path)


def test_normalize_ignores_where_order():
    assert normalize(parse(SQL)) == normalize(parse(SAME))


def test_normalize_sees_different_values():
    other = "SELECT COUNT(*) FROM patients WHERE age > 31 AND sex = 'F'"
    assert normalize(parse(SQL)) != normalize(parse(other))


def test_repeat_is_free_and_identical(ledger, conn, cache):
    first = answer(SQL, "a", 1.0, ledger, conn, cache)
    for _ in range(20):
        again = answer(SQL, "a", 1.0, ledger, conn, cache)
        assert again["rows"] == first["rows"]        # same noise, nothing to average
        assert again["cached"] is True
        assert again["epsilon_charged"] == 0.0
    assert first["cached"] is False
    assert ledger.remaining("a") == 9.0              # charged exactly once


def test_different_epsilon_is_a_new_question(ledger, conn, cache):
    answer(SQL, "a", 1.0, ledger, conn, cache)
    answer(SQL, "a", 2.0, ledger, conn, cache)
    assert ledger.remaining("a") == 7.0


def test_reordered_where_hits_cache(ledger, conn, cache):
    answer(SQL, "a", 1.0, ledger, conn, cache)
    result = answer(SAME, "a", 1.0, ledger, conn, cache)
    assert result["cached"] is True
    assert ledger.remaining("a") == 9.0


def test_cache_is_per_analyst(ledger, conn, cache):
    answer(SQL, "a", 1.0, ledger, conn, cache)
    result = answer(SQL, "b", 1.0, ledger, conn, cache)
    assert result["cached"] is False
    assert ledger.remaining("b") == 9.0


def test_cache_survives_restart(ledger, conn, cache):
    first = answer(SQL, "a", 1.0, ledger, conn, cache)
    restarted = QueryCache(ledger.path)
    again = answer(SQL, "a", 1.0, ledger, conn, restarted)
    assert again["cached"] is True
    assert again["rows"] == first["rows"]


def test_failed_query_is_not_cached(ledger, conn, cache, monkeypatch):
    def boom(query, c):
        raise RuntimeError("boom")

    monkeypatch.setattr("veil.pipeline.execute_exact", boom)
    with pytest.raises(RuntimeError):
        answer(SQL, "a", 1.0, ledger, conn, cache)
    monkeypatch.undo()
    result = answer(SQL, "a", 1.0, ledger, conn, cache)
    assert result["cached"] is False
    assert ledger.remaining("a") == 9.0


def test_api_repeat_is_free(db_path, tmp_path):
    app = create_app(db_path, str(tmp_path / "ledger.db"), admin_key="secret")
    client = TestClient(app)
    client.post("/analysts", json={"analyst_id": "a", "total_epsilon": 5.0},
                headers={"X-Admin-Key": "secret"})
    body = {"sql": SQL, "epsilon": 1.0}
    who = {"X-Analyst-Id": "a"}
    first = client.post("/query", json=body, headers=who).json()
    second = client.post("/query", json=body, headers=who).json()
    assert second["rows"] == first["rows"]
    assert second["cached"] is True
    assert client.get("/budget", headers=who).json()["remaining_epsilon"] == 4.0
