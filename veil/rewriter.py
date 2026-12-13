from veil.analyzer import sensitivities
from veil.catalog import TABLE, get_column

OPS = {"=", "!=", "<", "<=", ">", ">="}


def build_parts(query):
    """List of (name, sql_expression, delta): one per number the database must compute."""
    parts = []
    for agg in query.aggregates:
        for name, delta in sensitivities(agg):
            if name == "count":
                expr = "COUNT(*)"
            else:
                c = get_column(agg.column)
                # clamp each value into [lo, hi] so one row can't move the sum too much
                expr = "COALESCE(SUM(MAX(%s, MIN(%s, %s))), 0)" % (c.lo, c.hi, c.name)
            parts.append((name, expr, delta))
    return parts


def rewrite(query):
    """Turn a validated Query into (sql, params, parts)."""
    parts = build_parts(query)
    select = [expr for _, expr, _ in parts]
    group_name = None
    if query.group_by is not None:
        group_name = get_column(query.group_by).name
        select.insert(0, group_name)

    sql = "SELECT " + ", ".join(select) + " FROM " + TABLE

    clauses = []
    params = []
    for cond in query.conditions:
        if cond.op not in OPS:
            raise ValueError("bad operator: " + cond.op)
        clauses.append("%s %s ?" % (get_column(cond.column).name, cond.op))
        params.append(cond.value)
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    if group_name is not None:
        sql += " GROUP BY " + group_name
    return sql, params, parts
