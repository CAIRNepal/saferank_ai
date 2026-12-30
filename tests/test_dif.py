"""Batched logistic-regression DIF: matches a direct optimiser, detects planted DIF, BH is correct. Simulated data only."""
import os, sys
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from saferank import dif


def _sim(P=35, J=40, shift=None, seed=0):
    rng = np.random.default_rng(seed)
    th = rng.normal(0, 1, P)
    G = (np.arange(P) < 14).astype(float)
    a = np.exp(rng.normal(0, .3, J)); d = rng.normal(0, 1, J)
    delta = np.zeros(J) if shift is None else shift
    N = rng.choice([2, 3], size=(P, J)).astype(float)
    p = expit(th[:, None] * a + d + G[:, None] * delta)
    K = rng.binomial(N.astype(int), p).astype(float)
    return np.repeat(th[:, None], J, 1), G, K, N


def test_batched_fit_matches_direct_optimiser():
    theta, G, K, N = _sim(J=5, seed=1)
    for m in dif.MODELS:
        X = dif.design(theta, G, m)
        beta, ll, pll, ok = dif.fit(X, K, N, prior_sd=5.0)
        assert ok.all()
        for j in range(5):
            def f(b):
                eta = X[j] @ b
                v = (K[:, j] * -np.logaddexp(0, -eta) + (N[:, j] - K[:, j]) * -np.logaddexp(0, eta)).sum()
                return -(v - 0.5 * np.sum(b[1:] ** 2) / 25)
            r = minimize(f, np.zeros(X.shape[2]), method="BFGS", options={"gtol": 1e-10})
            np.testing.assert_allclose(beta[j], r.x, atol=1e-4)
            assert abs(pll[j] + r.fun) < 1e-6


def test_separation_stays_finite():
    theta, G, K, N = _sim(J=3, seed=2)
    K[:, 0] = N[:, 0]                       # everyone always right
    K[G == 1, 1] = 0                        # one group always wrong
    beta, *_ = dif.fit(dif.design(theta, G, "m3"), K, N)
    assert np.all(np.isfinite(beta)) and np.abs(beta).max() < 50


def test_newton_does_not_overshoot():
    """Near-separated items made full Newton steps diverge (12 of these 200 items without step-halving)."""
    rng = np.random.default_rng(135)
    th = rng.normal(0, 2, 35)
    G = (np.arange(35) < 14).astype(float)
    theta = np.repeat(th[:, None], 200, 1)
    N = np.full((35, 200), 3.0)
    cut = rng.normal(0, 2, 200)
    K = np.where(theta + rng.normal(0, .3, theta.shape) > cut, 3.0, 0.0)
    _, _, pll, ok = dif.fit(dif.design(theta, G, "m3"), K, N)
    assert ok.all() and np.all(np.isfinite(pll))


def test_permutation_detects_planted_dif_and_not_null():
    J = 60
    shift = np.zeros(J); shift[:10] = 2.0
    theta, G, K, N = _sim(J=J, shift=shift, seed=3)
    fits = dif.fit_all(theta, G, K, N)
    rng = np.random.default_rng(4)
    perms = [rng.permutation(G) for _ in range(400)]
    c3, _ = dif.perm_counts(theta, G, K, N, perms, fits)
    p = (1 + c3) / (1 + len(perms))
    assert np.mean(p[:10] < 0.05) >= 0.8      # 2-logit DIF, 35 test-takers: p is modest because the unit is the model
    assert np.mean(p[10:] < 0.05) <= 0.15


def test_bh_matches_definition():
    p = np.array([0.01, 0.04, 0.03, 0.2])
    q = dif.bh(p)
    # sorted p 0.01, 0.03, 0.04, 0.2 -> raw 0.04, 0.06, 0.0533, 0.2 -> running min from the top
    np.testing.assert_allclose(q, [0.04, 0.16 / 3, 0.16 / 3, 0.2])


def test_nagelkerke_zero_for_null_model():
    ll0, n = dif.null_loglik(np.array([[1.0], [2.0]]), np.array([[3.0], [3.0]]))
    assert abs(dif.nagelkerke(ll0, ll0, n)[0]) < 1e-12
