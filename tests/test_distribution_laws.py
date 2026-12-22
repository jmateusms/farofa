"""Each built-in sampler against the exact law of its parameters.

Sample means and variances must lie within Z standard errors of the closed
forms, and the Kolmogorov-Smirnov distance within its asymptotic bound where
the CDF has a closed form in ``math``. Seeds are fixed, so the tests are
deterministic; Z = 4 (two-sided normal tail 6e-5) and the KS bound
c / sqrt(n) with c = 1.95 (tail 2 exp(-2 c^2) = 1e-3) are derived, not tuned.
They catch a swapped gamma shape/scale, which keeps the mean shape*scale, and
a folded instead of truncated normal.
"""
import math

import numpy as np
import pytest

from farofa.distributions import exponential, gamma, lognormal, normal, weibull, weibull_grp, weibull_grp2

N = 40_000
Z = 4.0
KS_C = 1.95


def _phi(x):
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def _Phi(x):
    return 0.5 * math.erfc(-x / math.sqrt(2.0))


def _truncnorm(mu, sigma):
    """Mean, variance, fourth central moment (numerically) and CDF of N(mu, sigma) given X > 0."""
    alpha = -mu / sigma
    keep = 1.0 - _Phi(alpha)
    lam = _phi(alpha) / keep
    mean = mu + sigma * lam
    var = sigma ** 2 * (1.0 + alpha * lam - lam ** 2)
    x, dx = np.linspace(0.0, mu + 12.0 * sigma, 200_001, retstep=True)
    dens = np.exp(-0.5 * ((x - mu) / sigma) ** 2) / (sigma * math.sqrt(2.0 * math.pi) * keep)
    m4 = float(np.sum((x - mean) ** 4 * dens) * dx)
    return mean, var, m4, lambda t: (_Phi((t - mu) / sigma) - _Phi(alpha)) / keep


def _weibull(a, b):
    g = [math.gamma(1.0 + k / b) for k in range(5)]
    raw = [a ** k * g[k] for k in range(5)]
    mean = raw[1]
    var = raw[2] - mean ** 2
    m4 = raw[4] - 4 * raw[3] * mean + 6 * raw[2] * mean ** 2 - 3 * mean ** 4
    return mean, var, m4, lambda t: -math.expm1(-((t / a) ** b))


def _lognormal(mu, s):
    raw = [math.exp(k * mu + 0.5 * k * k * s * s) for k in range(5)]
    mean = raw[1]
    var = raw[2] - mean ** 2
    m4 = raw[4] - 4 * raw[3] * mean + 6 * raw[2] * mean ** 2 - 3 * mean ** 4
    return mean, var, m4, lambda t: _Phi((math.log(t) - mu) / s)


def _gamma(k, theta):
    var = k * theta ** 2
    return k * theta, var, 3.0 * k * (k + 2.0) * theta ** 4, None


def _exponential(rate):
    m = 1.0 / rate
    return m, m * m, 9.0 * m ** 4, lambda t: -math.expm1(-rate * t)


CASES = [
    (exponential, (0.05,), _exponential(0.05)),
    (weibull, (100.0, 2.0), _weibull(100.0, 2.0)),
    (weibull, (3.0, 0.7), _weibull(3.0, 0.7)),
    (weibull_grp, (100.0, 2.0, 0.0), _weibull(100.0, 2.0)),
    (weibull_grp2, (30.0, 3.5, 0.0), _weibull(30.0, 3.5)),
    (lognormal, (2.0, 0.5), _lognormal(2.0, 0.5)),
    (gamma, (3.0, 5.0), _gamma(3.0, 5.0)),
    (gamma, (0.5, 10.0), _gamma(0.5, 10.0)),
    (normal, (100.0, 10.0), _truncnorm(100.0, 10.0)),
    (normal, (1.0, 1.0), _truncnorm(1.0, 1.0)),
]


@pytest.mark.parametrize('factory, args, law', CASES, ids=[f'{f.__name__}{a}' for f, a, _ in CASES])
def test_sampler_matches_its_exact_law(factory, args, law):
    mean, var, m4, cdf = law
    sampler = factory(*args)
    sampler.set_rng(np.random.default_rng(20261222))
    x = np.array([sampler() for _ in range(N)])

    assert abs(x.mean() - mean) <= Z * math.sqrt(var / N)
    # Var(s^2) ~ (mu4 - sigma^4) / n for large n.
    assert abs(x.var(ddof=1) - var) <= Z * math.sqrt((m4 - var ** 2) / N)
    if cdf is not None:
        xs = np.sort(x)
        f = np.array([cdf(t) for t in xs.tolist()])
        i = np.arange(1, N + 1)
        d = max(float(np.max(i / N - f)), float(np.max(f - (i - 1) / N)))
        assert d <= KS_C / math.sqrt(N)
