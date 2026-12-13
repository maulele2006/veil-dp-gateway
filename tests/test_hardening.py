import pytest
from fastapi.testclient import TestClient
from data.gen_data import build_db
from veil.analyzer import validate, AnalysisError
from veil.api import create_app
from veil.parser import parse

HUGE = "SELECT COUNT(*) FROM patients WHERE age > 99999999999999999999999"


def test_huge_number_rejected_by_analyzer():
    with pytest.raises(AnalysisError):
        validate(parse(HUGE))


def test_normal_number_still_accepted():
    validate(parse("SELECT COUNT(*) FROM patients WHERE age > 30"))


def test_api_huge_number_is_a_clean_400_and_free(tmp_path):
    db = str(tmp_path / "d.db")
    build_db(db, total_rows=2000, seed=3)
    app = create_app(db, str(tmp_path / "l.db"), admin_key="k")
    client = TestClient(app)
    client.post("/analysts", json={"analyst_id": "a", "total_epsilon": 5.0},
                headers={"X-Admin-Key": "k"})
    who = {"X-Analyst-Id": "a"}
    r = client.post("/query", json={"sql": HUGE, "epsilon": 1.0}, headers=who)
    assert r.status_code == 400
    assert client.get("/budget", headers=who).json()["remaining_epsilon"] == 5.0
