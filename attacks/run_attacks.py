import argparse
import json
import math
import tempfile

from attacks.harness import (
    Worlds, run, attack_probe, attack_differencing, attack_averaging,
)

MECHS = [
    ("exact", "Exact answers"),
    ("suppress", "Exact + hide <5"),
    ("naive", "Naive noise"),
    ("veil", "Veil (eps=1.0)"),
]
ATTACKS = [
    ("probe", attack_probe),
    ("differencing", attack_differencing),
    ("averaging", attack_averaging),
]


def main(trials):
    worlds = Worlds(tempfile.mkdtemp())
    results = {}
    for attack_name, attack in ATTACKS:
        results[attack_name] = {}
        for mech, _ in MECHS:
            results[attack_name][mech] = run(worlds, mech, attack, trials)

    print()
    print("Attacker accuracy at guessing whether the target person is in the data")
    print("(50% = coin flip = attacker learned nothing, 100% = privacy fully broken)")
    print()
    print("%-14s" % "attack" + "".join("%-20s" % label for _, label in MECHS))
    for attack_name, _ in ATTACKS:
        row = "".join("%-20s" % ("%.0f%%" % (100 * results[attack_name][m])) for m, _ in MECHS)
        print("%-14s" % attack_name + row)
    bound = math.exp(1.0) / (1 + math.exp(1.0))
    print()
    print("Theory: with total epsilon = 1.0, no attacker can beat %.0f%%." % (100 * bound))
    print("(Measured numbers run a few points high because the attacker picks its best cutoff.)")

    with open("attacks/results.json", "w") as f:
        json.dump(results, f, indent=2)
    print("Saved attacks/results.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", type=int, default=300)
    main(parser.parse_args().trials)
