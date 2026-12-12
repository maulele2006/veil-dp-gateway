from dataclasses import dataclass

KEYWORDS = {"SELECT", "FROM", "WHERE", "GROUP", "BY", "AND", "COUNT", "SUM", "AVG"}
SYMBOLS = set("(),*;")
TWO_CHAR_OPS = {"!=", "<=", ">="}
ONE_CHAR_OPS = {"=", "<", ">"}


@dataclass(frozen=True)
class Token:
    kind: str
    text: str
    pos: int


class LexError(Exception):
    def __init__(self, message, pos):
        super().__init__(f"{message} at position {pos}")
        self.pos = pos


def _is_digit(c):
    return "0" <= c <= "9"


def _is_letter(c):
    return "a" <= c <= "z" or "A" <= c <= "Z" or c == "_"


def tokenize(sql: str) -> list[Token]:
    tokens = []
    i = 0
    n = len(sql)

    while i < n:
        ch = sql[i]

        if ch.isspace():
            i += 1
            continue

        if _is_letter(ch):
            start = i
            while i < n and (_is_letter(sql[i]) or _is_digit(sql[i])):
                i += 1
            word = sql[start:i]
            if word.upper() in KEYWORDS:
                tokens.append(Token("KW", word.upper(), start))
            else:
                tokens.append(Token("IDENT", word, start))
            continue

        if _is_digit(ch):
            start = i
            while i < n and _is_digit(sql[i]):
                i += 1
            tokens.append(Token("INT", sql[start:i], start))
            continue

        if ch == "'":
            start = i
            i += 1
            while i < n and sql[i] != "'":
                i += 1
            if i >= n:
                raise LexError("unterminated string", start)
            tokens.append(Token("STRING", sql[start + 1:i], start))
            i += 1
            continue

        two = sql[i:i + 2]
        if two in TWO_CHAR_OPS:
            tokens.append(Token("OP", two, i))
            i += 2
            continue
        if ch in ONE_CHAR_OPS:
            tokens.append(Token("OP", ch, i))
            i += 1
            continue

        if ch in SYMBOLS:
            tokens.append(Token("SYM", ch, i))
            i += 1
            continue

        raise LexError(f"unexpected character {ch!r}", i)

    tokens.append(Token("EOF", "", n))
    return tokens