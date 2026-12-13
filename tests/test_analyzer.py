import pytest
from veil.parser import parse
from veil.analyzer import validate, AnalysisError

GOOD = [
    "SELECT COUNT(*) FROM patients",
    "SELECT COUNT(*) FROM patients WHERE age > 30 AND sex = 'F'",
    "SELECT SUM(cost) FROM patients WHERE diagnosis = 'flu'",
    "SELECT AVG(age) FROM patients",
    "SELECT sex, COUNT(*) FROM patients GROUP BY sex",
    "SELECT diagnosis, AVG(cost) FROM patients WHERE age >= 18 GROUP BY diagnosis",
    "SELECT zip3, COUNT(*) FROM patients WHERE sex != 'M' GROUP BY zip3",
]

BAD = [
    "SELECT COUNT(*) FROM people",
    "SELECT COUNT(*) FROM patients WHERE height > 5",
    "SELECT SUM(height) FROM patients",
    "SELECT SUM(sex) FROM patients",
    "SELECT AVG(zip3) FROM patients",
    "SELECT SUM(user_id) FROM patients",
    "SELECT COUNT(*) FROM patients WHERE user_id = 0",
    "SELECT age, COUNT(*) FROM patients GROUP BY age",
    "SELECT user_id, COUNT(*) FROM patients GROUP BY user_id",
    "SELECT COUNT(*) FROM patients WHERE age = 'old'",
    "SELECT COUNT(*) FROM patients WHERE sex = 5",
    "SELECT COUNT(*) FROM patients WHERE sex < 'M'",
]


@pytest.mark.parametrize("sql", GOOD)
def test_good_queries_pass(sql):
    validate(parse(sql))


@pytest.mark.parametrize("sql", BAD)
def test_bad_queries_rejected(sql):
    with pytest.raises(AnalysisError):
        validate(parse(sql))
