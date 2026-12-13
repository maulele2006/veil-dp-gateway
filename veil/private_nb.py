import math

from veil.catalog import get_column
from veil.executor import execute_exact
from veil.ledger import MICRO
from veil.parser import parse
from veil.pipeline import answer

LABEL = "cost_band"
FEATURES = ["age_band", "sex", "zip3", "diagnosis"]


def count_queries():
    """The 13 counting queries Naive Bayes needs: (kind, label, sql)."""
    queries = [("prior", None,
                "SELECT %s, COUNT(*) FROM patients GROUP BY %s" % (LABEL, LABEL))]
    for label in get_column(LABEL).domain:
        for f in FEATURES:
            sql = "SELECT %s, COUNT(*) FROM patients WHERE %s = '%s' GROUP BY %s" % (
                f, LABEL, label, f)
            queries.append((f, label, sql))
    return queries


class NaiveBayes:
    def __init__(self, labels, prior, cond):
        self.labels = labels
        self.prior = prior      # {label: count}
        self.cond = cond        # {(feature, label): {value: count}}

    def predict(self, row):
        total = sum(self.prior.values())
        best, best_score = None, -math.inf
        for label in self.labels:
            # +1 smoothing keeps noisy zero counts from breaking the maths
            score = math.log((self.prior.get(label, 0) + 1) / (total + len(self.labels)))
            for f in FEATURES:
                counts = self.cond[(f, label)]
                denom = sum(counts.values()) + len(counts)
                score += math.log((counts.get(row[f], 0) + 1) / denom)
            if score > best_score:
                best, best_score = label, score
        return best


def fit(ask, total_epsilon):
    """Train using ONLY the function ask(sql, epsilon) -> Veil-style answer.
    The trainer never sees the database. Epsilon is split equally over the queries."""
    queries = count_queries()
    # round DOWN to whole micro-units so the 13 pieces never add up to more than the total
    eps_each = math.floor(total_epsilon * MICRO / len(queries)) / MICRO
    prior, cond = {}, {}
    for kind, label, sql in queries:
        result = ask(sql, eps_each)
        counts = {row["group"]: row["values"]["count"] for row in result["rows"]}
        if kind == "prior":
            prior = counts
        else:
            cond[(kind, label)] = counts
    return NaiveBayes(list(get_column(LABEL).domain), prior, cond)


def veil_asker(ledger, analyst_id, conn):
    """Ask through the real Veil pipeline: noisy answers, budget enforced."""
    def ask(sql, epsilon):
        return answer(sql, analyst_id, epsilon, ledger, conn)
    return ask


def exact_asker(conn):
    """NON-private baseline for comparison only: true counts, no noise."""
    def ask(sql, epsilon):
        exact = execute_exact(parse(sql), conn)
        return {"rows": [{"group": g, "values": {"count": v[0]}} for g, v in exact.items()]}
    return ask


# ---- evaluation (done by the data owner, outside the privacy pipeline) ----

def accuracy(model, conn):
    cols = FEATURES + [LABEL]
    names = ", ".join(cols)
    correct = total = 0
    for *vals, n in conn.execute("SELECT %s, COUNT(*) FROM patients GROUP BY %s" % (names, names)):
        row = dict(zip(FEATURES, vals))
        total += n
        if model.predict(row) == vals[-1]:
            correct += n
    return correct / total


def majority_accuracy(conn):
    counts = [n for _, n in conn.execute(
        "SELECT %s, COUNT(*) FROM patients GROUP BY %s" % (LABEL, LABEL))]
    return max(counts) / sum(counts)
