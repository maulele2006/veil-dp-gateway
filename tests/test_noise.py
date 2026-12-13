import math
from collections import Counter
import pytest
from veil.noise import discrete_laplace, noisy_value

N = 100_000


def theory_variance(epsilon, delta):
    alpha = math.exp(-epsilon / delta)
    return 2 * alpha / (1 - alpha) ** 2


def test_returns_int():
    assert isinstance(discrete_laplace(1.0, 1), int)
    assert isinstance(noisy_value(10, 1.0, 1), int)


def test_mean_is_zero():
    samples = [discrete_laplace(1.0, 1) for _ in range(N)]
    assert abs(sum(samples) / N) < 0.03


@pytest.mark.parametrize("epsilon,delta", [(1.0, 1), (1.0, 20), (0.1, 1)])
def test_variance_matches_theory(epsilon, delta):
    samples = [discrete_laplace(epsilon, delta) for _ in range(N)]
    mean = sum(samples) / N
    var = sum((x - mean) ** 2 for x in samples) / N
    expected = theory_variance(epsilon, delta)
    assert abs(var - expected) / expected < 0.05


def test_probability_of_zero():
    alpha = math.exp(-1.0)
    expected = (1 - alpha) / (1 + alpha)
    samples = [discrete_laplace(1.0, 1) for _ in range(N)]
    assert abs(samples.count(0) / N - expected) < 0.01


def test_neighbor_ratio_is_within_e_to_epsilon():
    # Two neighbouring datasets give true counts differing by 1 (delta = 1).
    # For any output, the probabilities may differ by at most a factor e^epsilon.
    epsilon = 1.0
    counts = Counter(discrete_laplace(epsilon, 1) for _ in range(400_000))
    limit = math.exp(epsilon) * 1.1
    checked = 0
    for x in range(-4, 5):
        if counts[x] >= 5000 and counts[x - 1] >= 5000:
            ratio = counts[x] / counts[x - 1]
            assert 1 / limit <= ratio <= limit
            checked += 1
    assert checked >= 4


@pytest.mark.parametrize("epsilon,delta", [(0, 1), (-1, 1), (1, 0)])
def test_bad_parameters_rejected(epsilon, delta):
    with pytest.raises(ValueError):
        discrete_laplace(epsilon, delta)
