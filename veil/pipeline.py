from veil.parser import parse
from veil.analyzer import validate
from veil.rewriter import build_parts
from veil.executor import execute_exact
from veil.noise import noisy_value
from veil.catalog import get_column
from veil.cache import make_key


def _combine(query, noisy):
    """Turn the list of noisy numbers into named answers.
    Clamping and dividing are 'post-processing', which costs no privacy."""
    out = {}
    i = 0
    for agg in query.aggregates:
        func = agg.func.upper()
        label = func.lower() + ("_" + agg.column if agg.column else "")
        if func == "COUNT":
            out[label] = max(0, noisy[i])
            i += 1
        elif func == "SUM":
            out[label] = noisy[i]
            i += 1
        else:  # AVG = noisy sum / noisy count
            total, count = noisy[i], noisy[i + 1]
            i += 2
            col = get_column(agg.column)
            if count < 1:
                out[label] = None
            else:
                out[label] = min(col.hi, max(col.lo, total / count))
    return out


def answer(sql, analyst_id, epsilon, ledger, conn, cache=None):
    """Answer one SQL query with differential privacy. Returns a dict."""
    query = parse(sql)                 # bad syntax -> error, nothing is spent
    validate(query)                    # bad meaning -> error, nothing is spent
    parts = build_parts(query)
    eps_part = epsilon / len(parts)    # split epsilon across the numbers we must release

    key = None
    if cache is not None:
        key = make_key(analyst_id, query, epsilon)
        hit = cache.get(analyst_id, key)
        if hit is not None:            # same question again: same answer, no cost
            return {"epsilon_charged": 0.0, "rows": hit["rows"], "cached": True}

    ledger.reserve(analyst_id, epsilon, detail=sql)   # raises BudgetExceeded if too costly
    try:
        exact = execute_exact(query, conn)            # TRUE numbers: never returned directly
        rows = []
        for group, values in exact.items():
            noisy = [noisy_value(v, eps_part, parts[i][2]) for i, v in enumerate(values)]
            rows.append({"group": group, "values": _combine(query, noisy)})
    except BaseException:
        ledger.refund(analyst_id, epsilon, detail="query failed: " + sql)
        raise

    if cache is not None:
        cache.put(analyst_id, key, {"rows": rows})
    return {"epsilon_charged": epsilon, "rows": rows, "cached": False}
