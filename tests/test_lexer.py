import pytest
from veil.lexer import tokenize, LexError

def kt(sql):
    return [(t.kind, t.text) for t in tokenize(sql)]

def test_basic_query():
    assert kt("SELECT COUNT(*) FROM patients WHERE age >= 60") == [
        ("KW", "SELECT"), ("KW", "COUNT"), ("SYM", "("), ("SYM", "*"), ("SYM", ")"),
        ("KW", "FROM"), ("IDENT", "patients"), ("KW", "WHERE"), ("IDENT", "age"),
        ("OP", ">="), ("INT", "60"), ("EOF", ""),
    ]

def test_keywords_are_case_insensitive():
    assert kt("select Count")[:2] == [("KW", "SELECT"), ("KW", "COUNT")]

def test_string_literal_drops_quotes():
    assert ("STRING", "560") in kt("WHERE zip3 = '560'")

def test_all_operators():
    ops = [t.text for t in tokenize("a != b <= c >= d < e > f = g") if t.kind == "OP"]
    assert ops == ["!=", "<=", ">=", "<", ">", "="]

def test_positions():
    toks = tokenize("SELECT x")
    assert toks[0].pos == 0 and toks[1].pos == 7

def test_unterminated_string():
    with pytest.raises(LexError) as e:
        tokenize("WHERE a = 'oops")
    assert e.value.pos == 10

def test_bad_character():
    with pytest.raises(LexError) as e:
        tokenize("SELECT @")
    assert e.value.pos == 7