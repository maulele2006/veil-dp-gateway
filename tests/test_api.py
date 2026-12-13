from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from data.gen_data import build_db
from veil.api import create_app

ADMIN = {"X-Admin-Key": "secret"}
WHO = {"X-Analyst-Id": "a"}


@pytest.fixture(scope="module")
def db_path(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("api") / "data.db")
    build_db(path, total_rows=5000, seed=3)
    return path


@pytest.fixture
def app(db_path, tmp_path):
    return create_app(db_path, str(tmp_path / "ledger.db"), admin_key="secret")


@pytest.fixture
def client(app):
    return TestClient(app)


def make_analyst(client, name="a", eps=10.0):
    r = client.post("/analysts", json={"analyst_id": name, "total_epsilon": eps}, headers=ADMIN)
    assert r.status_code == 201


def ask(client, sql, eps=0.5, headers=WHO):
    return client.post("/query", json={"sql": sql, "epsilon": eps}, headers=headers)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_creating_analyst_needs_admin_key(client):
    body = {"analyst_id": "a", "total_epsilon": 1.0}
    assert client.post("/analysts", json=body).status_code == 403
    assert client.post("/analysts", json=body, headers={"X-Admin-Key": "wrong"}).status_code == 403


def test_create_analyst_and_duplicate(client):
    make_analyst(client)
    r = client.post("/analysts", json={"analyst_id": "a", "total_epsilon": 1.0}, headers=ADMIN)
    assert r.status_code == 409


def test_query_ok(client):
    make_analyst(client)
    r = ask(client, "SELECT COUNT(*) FROM patients WHERE age > 30")
    assert r.status_code == 200
    body = r.json()
    assert body["epsilon_charged"] == 0.5
    assert body["rows"][0]["group"] is None
    assert "count" in body["rows"][0]["values"]


def test_budget_endpoint(client):
    make_analyst(client)
    ask(client, "SELECT COUNT(*) FROM patients", eps=1.5)
    r = client.get("/budget", headers=WHO)
    assert r.json()["remaining_epsilon"] == 8.5


def test_syntax_error_is_400_and_free(client):
    make_analyst(client)
    r = ask(client, "SELEKT COUNT(*) FROM patients")
    assert r.status_code == 400
    assert client.get("/budget", headers=WHO).json()["remaining_epsilon"] == 10.0


def test_disallowed_query_is_400(client):
    make_analyst(client)
    assert ask(client, "SELECT SUM(sex) FROM patients").status_code == 400
    assert ask(client, "SELECT COUNT(*) FROM patients WHERE user_id = 0").status_code == 400


def test_over_budget_is_429(client):
    make_analyst(client, eps=1.0)
    assert ask(client, "SELECT COUNT(*) FROM patients", eps=0.8).status_code == 200
    assert ask(client, "SELECT COUNT(*) FROM patients WHERE age > 30", eps=0.8).status_code == 429


def test_unknown_analyst_is_404(client):
    r = ask(client, "SELECT COUNT(*) FROM patients", headers={"X-Analyst-Id": "ghost"})
    assert r.status_code == 404


def test_missing_analyst_header_is_401(client):
    r = client.post("/query", json={"sql": "SELECT COUNT(*) FROM patients", "epsilon": 0.5})
    assert r.status_code == 401


@pytest.mark.parametrize("eps", [0, 50])
def test_bad_epsilon_is_422(client, eps):
    make_analyst(client)
    assert ask(client, "SELECT COUNT(*) FROM patients", eps=eps).status_code == 422


@pytest.mark.parametrize("sql", [
    "SELECT COUNT(*) FROM patients; DROP TABLE patients",
    "SELECT COUNT(*) FROM patients WHERE sex = 'x' OR 1=1",
])
def test_injection_attempts_rejected(client, sql):
    make_analyst(client)
    assert ask(client, sql).status_code == 400
    # nothing was spent, and the data is still intact
    assert client.get("/budget", headers=WHO).json()["remaining_epsilon"] == 10.0
    assert ask(client, "SELECT COUNT(*) FROM patients").status_code == 200


def test_audit_chain_verifies(client):
    make_analyst(client)
    ask(client, "SELECT COUNT(*) FROM patients")
    assert client.get("/audit/verify").json()["chain_valid"] is True


def test_50_parallel_requests_cannot_overspend(app):
    client = TestClient(app)
    make_analyst(client, "a", 2.0)

    def call(i):
        local = TestClient(app)
        r = local.post(
            "/query",
            json={"sql": "SELECT COUNT(*) FROM patients WHERE age > %d" % i, "epsilon": 0.1},
            headers=WHO,
        )
        return r.status_code

    with ThreadPoolExecutor(max_workers=50) as pool:
        codes = list(pool.map(call, range(50)))

    assert codes.count(200) == 20
    assert codes.count(429) == 30
    assert client.get("/budget", headers=WHO).json()["remaining_epsilon"] == 0.0
    assert client.get("/audit/verify").json()["chain_valid"] is True
