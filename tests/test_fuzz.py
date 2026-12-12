from hypothesis import given, strategies as st
from veil.parser import parse, ParseError
from veil.lexer import LexError


@given(st.text())
def test_random_text_never_crashes(s):
    try:
        parse(s)
    except (ParseError, LexError):
        pass


TOKENS = ["SELECT", "FROM", "WHERE", "GROUP", "BY", "AND", "COUNT", "SUM", "AVG",
          "patients", "age", "(", ")", "*", ",", "=", "<=", ">=", "!=", "'x'", "60", ";"]


@given(st.lists(st.sampled_from(TOKENS), max_size=15))
def test_shuffled_tokens_never_crash(parts):
    try:
        parse(" ".join(parts))
    except (ParseError, LexError):
        pass