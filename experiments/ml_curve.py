import argparse
import json
import os
import tempfile

from data.gen_data import build_db
from veil.executor import open_readonly
from veil.ledger import Ledger
from veil.private_nb import fit, exact_asker, veil_asker, accuracy, majority_accuracy

EPSILONS = [0.01, 0.05, 0.1, 0.5, 1, 5]       # sweep 1: full dataset, shrinking privacy budget
SIZES = [1000, 3000, 10000, 30000]            # sweep 2: shrinking dataset at a fixed budget
SIZE_EPSILON = 1.0


def private_accuracy(conn, ledger, counter, eps, repeats):
    accs = []
    for _ in range(repeats):
        counter[0] += 1
        name = "ml%d" % counter[0]
        ledger.create_analyst(name, eps)
        model = fit(veil_asker(ledger, name, conn), eps)
        accs.append(accuracy(model, conn))
    return {"mean": sum(accs) / len(accs), "min": min(accs), "max": max(accs)}


def main(data_path, repeats):
    ledger = Ledger(os.path.join(tempfile.mkdtemp(), "ledger.db"))
    counter = [0]
    results = {}

    # ---- sweep 1: epsilon on the full dataset ----
    conn = open_readonly(data_path)
    results["majority"] = majority_accuracy(conn)
    results["non_private"] = accuracy(fit(exact_asker(conn), 1.0), conn)
    results["epsilon_sweep"] = {
        str(eps): private_accuracy(conn, ledger, counter, eps, repeats) for eps in EPSILONS
    }
    conn.close()

    # ---- sweep 2: dataset size at epsilon = 1 ----
    results["size_epsilon"] = SIZE_EPSILON
    results["size_sweep"] = {}
    workdir = tempfile.mkdtemp()
    for size in SIZES:
        path = os.path.join(workdir, "d%d.db" % size)
        build_db(path, total_rows=size, seed=5)
        c = open_readonly(path)
        results["size_sweep"][str(size)] = {
            "majority": majority_accuracy(c),
            "non_private": accuracy(fit(exact_asker(c), 1.0), c),
            "private": private_accuracy(c, ledger, counter, SIZE_EPSILON, repeats),
        }
        c.close()

    print()
    print("Predicting cost_band. Full dataset: guessing = %.1f%%, non-private model = %.1f%%"
          % (100 * results["majority"], 100 * results["non_private"]))
    print()
    print("Sweep 1: smaller epsilon = more privacy (mean of %d runs)" % repeats)
    print("%-10s %-10s %s" % ("epsilon", "accuracy", "range"))
    for eps in EPSILONS:
        r = results["epsilon_sweep"][str(eps)]
        print("%-10s %-10s %.1f%% - %.1f%%" % (
            eps, "%.1f%%" % (100 * r["mean"]), 100 * r["min"], 100 * r["max"]))
    print()
    print("Sweep 2: smaller dataset, epsilon fixed at %s" % SIZE_EPSILON)
    print("%-10s %-12s %-14s %s" % ("rows", "guessing", "non-private", "private"))
    for size in SIZES:
        r = results["size_sweep"][str(size)]
        print("%-10s %-12s %-14s %.1f%%" % (
            size, "%.1f%%" % (100 * r["majority"]),
            "%.1f%%" % (100 * r["non_private"]), 100 * r["private"]["mean"]))

    with open("experiments/ml_results.json", "w") as f:
        json.dump(results, f, indent=2)
    print("\nSaved experiments/ml_results.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="data/data.db")
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    main(args.data, args.repeats)
