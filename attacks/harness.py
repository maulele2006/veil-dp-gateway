import random
import sqlite3
from bisect import bisect_right
from pathlib import Path

from data.gen_data import build_db
from veil.executor import open_readonly, execute_exact
from veil.ledger import Ledger, BudgetExceeded
from veil.parser import parse
from veil.pipeline import answer

PROBE = "SELECT COUNT(*) FROM patients WHERE zip3 = '560' AND age = 41 AND diagnosis = 'rare_x'"
ALL_560 = "SELECT COUNT(*) FROM patients WHERE zip3 = '560'"
NOT_RARE_560 = "SELECT COUNT(*) FROM patients WHERE zip3 = '560' AND diagnosis != 'rare_x'"


class FastLedger(Ledger):
    """Same ledger, but skips disk syncing so thousands of simulated attackers run quickly."""

    def _connect(self):
        conn = super()._connect()
        conn.execute("PRAGMA synchronous = OFF")
        return conn


class Worlds:
    """Two copies of the data: one WITH the target person, one WITHOUT."""

    def __init__(self, workdir, rows=5000, seed=3):
        path = str(Path(workdir) / "attack.db")
        build_db(path, total_rows=rows, seed=seed)
        self.present = open_readonly(path)
        disk = sqlite3.connect(path)
        self.absent = sqlite3.connect(":memory:")
        disk.backup(self.absent)
        disk.close()
        self.absent.execute("DELETE FROM patients WHERE user_id IN (SELECT user_id FROM patients WHERE zip3 = '560' AND age = 41)")   # remove the target
        self.absent.commit()
        self.ledger = FastLedger(str(Path(workdir) / "ledger.db"))
        self.n = 0
        self._truth = {}

    def true_count(self, sql, conn):
        key = (id(conn), sql)
        if key not in self._truth:
            self._truth[key] = execute_exact(parse(sql), conn)[None][0]
        return self._truth[key]

    def new_analyst(self, total_eps):
        self.n += 1
        name = "t%d" % self.n
        self.ledger.create_analyst(name, total_eps)
        return name


def make_asker(mech, worlds, conn, rng, total_eps=1.0):
    """Returns ask(sql, eps) -> the number the attacker sees (or None if refused)."""
    if mech == "exact":
        return lambda sql, eps: worlds.true_count(sql, conn)

    if mech == "suppress":
        def ask(sql, eps):
            v = worlds.true_count(sql, conn)
            return v if v >= 5 else 0
        return ask

    if mech == "naive":
        def ask(sql, eps):
            return worlds.true_count(sql, conn) + rng.choice((-1, 1)) * rng.expovariate(1.0)
        return ask

    if mech == "veil":
        analyst = worlds.new_analyst(total_eps)

        def ask(sql, eps):
            try:
                result = answer(sql, analyst, eps, worlds.ledger, conn)
            except BudgetExceeded:
                return None
            return result["rows"][0]["values"]["count"]
        return ask

    raise ValueError(mech)


def attack_probe(ask, total_eps):
    x = ask(PROBE, total_eps)
    return x if x is not None else 0.0


def attack_differencing(ask, total_eps):
    a = ask(ALL_560, total_eps / 2)
    b = ask(NOT_RARE_560, total_eps / 2)
    if a is None or b is None:
        return 0.0
    return a - b


def attack_averaging(ask, total_eps, repeats=200):
    got = []
    for _ in range(repeats):
        x = ask(PROBE, total_eps / 10)
        if x is None:          # budget ran out
            break
        got.append(x)
    return sum(got) / len(got) if got else 0.0


def best_accuracy(present, absent):
    """The attacker picks the best cutoff: guess 'target is in the data' when the
    number is above it. Returns the best accuracy (0.5 = coin flip)."""
    p, a = sorted(present), sorted(absent)
    n = len(p) + len(a)
    best = max(len(p), len(a)) / n
    for t in sorted(set(p + a)):
        correct = (len(p) - bisect_right(p, t)) + bisect_right(a, t)
        best = max(best, correct / n)
    return best


def run(worlds, mech, attack, trials, total_eps=1.0, seed=1):
    rng = random.Random(seed)
    present, absent = [], []
    for _ in range(trials):
        present.append(attack(make_asker(mech, worlds, worlds.present, rng, total_eps), total_eps))
        absent.append(attack(make_asker(mech, worlds, worlds.absent, rng, total_eps), total_eps))
    return best_accuracy(present, absent)
