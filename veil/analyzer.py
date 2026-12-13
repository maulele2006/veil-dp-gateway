from veil.ast_nodes import Query
from veil.catalog import TABLE, K, get_column, CatalogError


MAX_LITERAL = 10**12


class AnalysisError(Exception):
    pass


def _col(name):
    """Look up a column. Unknown or user_id columns are not allowed."""
    try:
        column = get_column(name)
    except CatalogError:
        raise AnalysisError("unknown column: " + name)
    if column.role == "identifier":
        raise AnalysisError("column not allowed: " + name)
    return column


def validate(query: Query) -> None:
    """Raise AnalysisError if the query breaks a rule. Return None if it is fine."""
    if query.table != TABLE:
        raise AnalysisError("unknown table: " + query.table)

    for agg in query.aggregates:
        if agg.column is not None:
            column = _col(agg.column)
            if column.role != "numeric":
                raise AnalysisError("needs a numeric column: " + agg.column)

    if query.group_by is not None:
        column = _col(query.group_by)
        if column.role != "categorical":
            raise AnalysisError("cannot group by: " + query.group_by)

    for cond in query.conditions:
        column = _col(cond.column)
        if column.role == "numeric":
            if not isinstance(cond.value, int):
                raise AnalysisError("expected a number for " + cond.column)
            if abs(cond.value) > MAX_LITERAL:
                raise AnalysisError("number too large for " + cond.column)
        else:
            if not isinstance(cond.value, str):
                raise AnalysisError("expected text for " + cond.column)
            if cond.op not in ("=", "!="):
                raise AnalysisError("only = and != allowed for " + cond.column)


def sensitivities(agg):
    """Return a list of (name, delta) for one aggregate.
    COUNT -> [("count", d)], SUM -> [("sum", d)], AVG -> [("sum", d1), ("count", d2)]"""
    func = agg.func.upper()
    if func == "COUNT":
        return [("count", K)]

    column = get_column(agg.column)
    sum_delta = K * max(abs(column.lo), abs(column.hi))

    if func == "SUM":
        return [("sum", sum_delta)]
    if func == "AVG":
        return [("sum", sum_delta), ("count", K)]
    raise AnalysisError("unknown aggregate: " + agg.func)
