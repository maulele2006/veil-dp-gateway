import pytest
from veil.parser import parse, ParseError
from veil.lexer import LexError
from veil.ast_nodes import Aggregate, Condition, Query


def test_simple_count():
    assert parse("SELECT COUNT(*) FROM patients") == Query(
        None, (Aggregate("COUNT", None),), "patients", (), None)


def test_where_with_and():
    q = parse("select count(*) from patients where age >= 60 AND sex = 'F';")
    assert q.conditions == (Condition("age", ">=", 60), Condition("sex", "=", "F"))


def test_group_by():
    q = parse("SELECT diagnosis, COUNT(*) FROM patients GROUP BY diagnosis")
    assert q.select_column == "diagnosis" and q.group_by == "diagnosis"


def test_sum_and_avg():
    q = parse("SELECT SUM(cost), AVG(age) FROM patients")
    assert q.aggregates == (Aggregate("SUM", "cost"), Aggregate("AVG", "age"))


def test_error_position_at_end():
    sql = "SELECT COUNT(*) FROM patients WHERE age >"
    with pytest.raises(ParseError) as e:
        parse(sql)
    assert e.value.pos == len(sql)


@pytest.mark.parametrize("sql", [
    "", "SELECT", "SELECT *  FROM patients", "SELECT user_id FROM patients",
    "SELECT COUNT(*) FROM patients WHERE age > 30 OR age < 10",
    "SELECT COUNT(*) FROM patients JOIN other",
    "SELECT COUNT(*) FROM patients; DROP TABLE patients",
    "SELECT SUM(*) FROM patients", "SELECT COUNT(age) FROM patients",
    "SELECT COUNT(*) patients", "SELECT COUNT(*) FROM",
    "SELECT COUNT(*) FROM patients WHERE",
    "SELECT COUNT(*) FROM patients GROUP diagnosis",
    "SELECT diagnosis, COUNT(*) FROM patients",
    "SELECT a, b, COUNT(*) FROM patients GROUP BY a",
    "SELECT COUNT(*) FROM patients WHERE age = -5",
])
def test_rejected(sql):
    with pytest.raises((ParseError, LexError)):
        parse(sql)