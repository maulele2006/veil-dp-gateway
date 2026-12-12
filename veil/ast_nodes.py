from dataclasses import dataclass


@dataclass(frozen=True)
class Aggregate:
    func: str                 # "COUNT", "SUM" or "AVG"
    column: str | None        # None for COUNT(*)


@dataclass(frozen=True)
class Condition:
    column: str
    op: str                   # "=", "!=", "<", "<=", ">", ">="
    value: int | str


@dataclass(frozen=True)
class Query:
    select_column: str | None            # the bare column in SELECT, if any
    aggregates: tuple[Aggregate, ...]
    table: str
    conditions: tuple[Condition, ...]
    group_by: str | None