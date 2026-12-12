from veil.lexer import tokenize
from veil.ast_nodes import Aggregate, Condition, Query


class ParseError(Exception):
    def __init__(self, message, pos):
        super().__init__(f"{message} at position {pos}")
        self.pos = pos


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.i = 0

    # ---- small helpers ----
    def peek(self):
        return self.tokens[self.i]

    def advance(self):
        tok = self.tokens[self.i]
        self.i += 1
        return tok

    def check(self, kind, text=None):
        t = self.peek()
        return t.kind == kind and (text is None or t.text == text)

    def expect(self, kind, text=None):
        if not self.check(kind, text):
            t = self.peek()
            want = text or kind
            found = t.text or t.kind
            raise ParseError(f"expected {want} but found {found!r}", t.pos)
        return self.advance()

    # ---- grammar rules, one function each ----
    def parse_query(self):
        self.expect("KW", "SELECT")
        start = self.peek().pos
        bare, aggs = self.parse_select_list()
        self.expect("KW", "FROM")
        table = self.expect("IDENT").text

        conds = ()
        if self.check("KW", "WHERE"):
            self.advance()
            conds = self.parse_conditions()

        group_by = None
        if self.check("KW", "GROUP"):
            self.advance()
            self.expect("KW", "BY")
            group_by = self.expect("IDENT").text

        if self.check("SYM", ";"):
            self.advance()
        self.expect("EOF")           # nothing may follow the query

        if not aggs:
            raise ParseError("at least one aggregate is required", start)
        if bare is not None and bare.text != group_by:
            raise ParseError("a plain column must be the GROUP BY column", bare.pos)

        return Query(bare.text if bare else None, tuple(aggs), table, conds, group_by)

    def parse_select_list(self):
        bare = None
        aggs = []
        while True:
            if self.check("KW") and self.peek().text in ("COUNT", "SUM", "AVG"):
                aggs.append(self.parse_aggregate())
            elif self.check("IDENT"):
                tok = self.advance()
                if bare is not None:
                    raise ParseError("only one plain column is allowed", tok.pos)
                bare = tok
            else:
                t = self.peek()
                raise ParseError(
                    f"expected an aggregate or column but found {t.text or t.kind!r}", t.pos)
            if self.check("SYM", ","):
                self.advance()
            else:
                break
        return bare, aggs

    def parse_aggregate(self):
        func = self.advance().text
        self.expect("SYM", "(")
        if func == "COUNT":
            self.expect("SYM", "*")
            column = None
        else:
            column = self.expect("IDENT").text
        self.expect("SYM", ")")
        return Aggregate(func, column)

    def parse_conditions(self):
        conds = [self.parse_condition()]
        while self.check("KW", "AND"):
            self.advance()
            conds.append(self.parse_condition())
        return tuple(conds)

    def parse_condition(self):
        column = self.expect("IDENT").text
        op = self.expect("OP").text
        if self.check("INT"):
            value = int(self.advance().text)
        elif self.check("STRING"):
            value = self.advance().text
        else:
            t = self.peek()
            raise ParseError(
                f"expected a number or string but found {t.text or t.kind!r}", t.pos)
        return Condition(column, op, value)


def parse(sql: str) -> Query:
    return Parser(tokenize(sql)).parse_query()