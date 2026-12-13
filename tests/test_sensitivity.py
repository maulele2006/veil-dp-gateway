from veil.parser import parse
from veil.analyzer import sensitivities


def agg(sql):
    return parse(sql).aggregates[0]


def test_count():
    assert sensitivities(agg("SELECT COUNT(*) FROM patients")) == [("count", 2)]


def test_sum_cost():
    assert sensitivities(agg("SELECT SUM(cost) FROM patients")) == [("sum", 20000)]


def test_sum_age():
    assert sensitivities(agg("SELECT SUM(age) FROM patients")) == [("sum", 200)]


def test_avg_age():
    assert sensitivities(agg("SELECT AVG(age) FROM patients")) == [("sum", 200), ("count", 2)]
