import sqlite3
from veil.catalog import get_column
from veil.rewriter import rewrite


def open_readonly(path):
    """Open the data file so that nothing can ever be changed in it."""
    return sqlite3.connect("file:%s?mode=ro" % path, uri=True)


def execute_exact(query, conn):
    """Run the query and return the TRUE (not noisy) numbers.
    Result: {group_value: [number per part]}. No GROUP BY -> the key is None.
    These numbers must never leave the server: noise is added to them later."""
    sql, params, parts = rewrite(query)
    rows = conn.execute(sql, params).fetchall()

    if query.group_by is None:
        return {None: list(rows[0])}

    # every public group value appears, even when it has zero rows
    result = {value: [0] * len(parts) for value in get_column(query.group_by).domain}
    for row in rows:
        result[row[0]] = list(row[1:])
    return result
