from veil.ast_nodes import Query
from veil.catalog import TABLE, get_column, CatalogError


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
    # Rule 1: only our one table
    if query.table != TABLE:
        raise AnalysisError("unknown table: " + query.table)

    # Rule 4: SUM and AVG need a numeric column
    for agg in query.aggregates:
        if agg.column is not None:
            column = _col(agg.column)
            if column.role != "numeric":
                raise AnalysisError("needs a numeric column: " + agg.column)

    # Rule 5: GROUP BY needs a categorical column (public list of values)
    if query.group_by is not None:
        column = _col(query.group_by)
        if column.role != "categorical":
            raise AnalysisError("cannot group by: " + query.group_by)

    # Rules 6 and 7: check each WHERE condition
    for cond in query.conditions:
        column = _col(cond.column)
        if column.role == "numeric":
            if not isinstance(cond.value, int):
                raise AnalysisError("expected a number for " + cond.column)
        else:
            if not isinstance(cond.value, str):
                raise AnalysisError("expected text for " + cond.column)
            if cond.op not in ("=", "!="):
                raise AnalysisError("only = and != allowed for " + cond.column)
