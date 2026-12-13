import math
import pytest
from attacks.harness import (
    Worlds, run, make_asker, attack_probe, attack_differencing, attack_averaging,
)

TRIALS = 150
BOUND = math.exp(1.0) / (1 + math.exp(1.0))


@pytest.fixture(scope="module")
def worlds(tmp_path_factory):
    return Worlds(tmp_path_factory.mktemp("attacks"))


@pytest.mark.parametrize("attack", [attack_probe, attack_differencing, attack_averaging])
def test_exact_answers_are_fully_broken(worlds, attack):
    assert run(worlds, "exact", attack, TRIALS) >= 0.99


def test_hiding_small_counts_stops_probe_but_not_differencing(worlds):
    assert run(worlds, "suppress", attack_probe, TRIALS) == 0.5
    assert run(worlds, "suppress", attack_differencing, TRIALS) >= 0.99


def test_naive_noise_falls_to_averaging(worlds):
    assert run(worlds, "naive", attack_averaging, TRIALS) >= 0.95


@pytest.mark.parametrize("attack", [attack_probe, attack_differencing, attack_averaging])
def test_veil_stays_below_theory_bound(worlds, attack):
    # small allowance: the attacker picks its best cutoff on the same samples it is scored on
    assert run(worlds, "veil", attack, TRIALS) <= BOUND + 0.07


def test_veil_cuts_off_the_averaging_attacker(worlds):
    import random
    ask = make_asker("veil", worlds, worlds.present, random.Random(0))
    attack_averaging(ask, 1.0)
    assert worlds.ledger.remaining("t%d" % worlds.n) == 0.0
