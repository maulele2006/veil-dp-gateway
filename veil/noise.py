import math
import secrets


def _uniform():
    """A random number strictly between 0 and 1, from the operating system's secure source."""
    return (secrets.randbits(53) + 0.5) / 2**53


def _geometric(rate):
    """Random whole number k >= 0 with P(X >= k) = exp(-rate * k)."""
    return int(math.floor(-math.log(_uniform()) / rate))


def discrete_laplace(epsilon, delta):
    """Random whole-number noise. Bigger delta/epsilon -> wider noise.
    P(noise = k) is proportional to exp(-epsilon * |k| / delta)."""
    if epsilon <= 0 or delta <= 0:
        raise ValueError("epsilon and delta must be positive")
    rate = epsilon / delta
    return _geometric(rate) - _geometric(rate)


def noisy_value(true_value, epsilon, delta):
    """The only way a true number may leave the server: with noise added."""
    return true_value + discrete_laplace(epsilon, delta)
