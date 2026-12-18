"""Two-factor IRT estimator: gradients, brute-force likelihood, recovery of rho. Simulated data only."""
import os, sys
import numpy as np
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from saferank import irt, irt2d


def _sim(P=40, J=60, rho=0.6, seed=0):
    rng = np.random.default_rng(seed)
    g = np.arange(J) % 2
    ft = irt2d.Fit2(np.exp(rng.normal(0, 0.4, J)), rng.normal(0, 1.5, J), g, rho, True, 0, 0, 0, True, 0)
    N = rng.choice([2, 3], size=(P, J)).astype(float)
    N[rng.random((P, J)) < 0.05] = 0
    K, th = irt2d.simulate2(ft, N, rng)
    return K, N, ft, th


def _setup(K, N, g, q, rho_fixed):
    J = K.shape[1]
    idx, K_, N_ = irt2d._split(K, N, g)
    ms = [irt.modes(np.ones(len(i)), np.zeros(len(i)), np.zeros(len(i)), K_[k], N_[k]) for k, i in enumerate(idx)]
    TH, B = irt2d._nodes2(np.stack([ms[0][0], ms[1][0]]), np.stack([ms[0][1], ms[1][1]]), q)
    return idx, K_, N_, TH, B, J


@pytest.mark.parametrize("fixed", [None, 0.7])
def test_gradient_matches_finite_differences(fixed):
    K, N, ft, _ = _sim(P=6, J=8, seed=1)
    idx, K_, N_, TH, B, J = _setup(K, N, ft.g, 11, fixed)
    pr = irt2d.Priors2()
    rng = np.random.default_rng(2)
    x = np.concatenate([rng.normal(0, 0.3, 2 * J)] + ([] if fixed is not None else [[0.4]]))
    f = lambda v: irt2d._objective(v, K_, N_, idx, TH, B, J, pr, fixed)
    g = f(x)[1]
    eps = 1e-6
    num = np.array([(f(x + eps * e)[0] - f(x - eps * e)[0]) / (2 * eps) for e in np.eye(len(x))])
    np.testing.assert_allclose(g, num, rtol=1e-4, atol=1e-5)


def test_marginal_likelihood_matches_brute_force_2d_integration():
    rho = 0.6
    K, N, ft, _ = _sim(P=3, J=6, rho=rho, seed=5)
    idx, K_, N_, TH, B, J = _setup(K, N, ft.g, 41, rho)
    x = np.concatenate([np.log(ft.a), ft.d])
    ll = irt2d._objective(x, K_, N_, idx, TH, B, J, irt2d.Priors2(), rho)[2]
    grid = np.linspace(-9, 9, 901); h = grid[1] - grid[0]
    A, Bg = np.meshgrid(grid, grid, indexing="ij")
    dens = np.exp(-(A ** 2 - 2 * rho * A * Bg + Bg ** 2) / (2 * (1 - rho ** 2))) / (2 * np.pi * np.sqrt(1 - rho ** 2))
    tot = 0.0
    for p in range(K.shape[0]):
        lg = np.zeros_like(A)
        for j in range(J):
            th = A if ft.g[j] == 0 else Bg
            z = ft.a[j] * th + ft.d[j]
            lg += K[p, j] * (-np.logaddexp(0, -z)) + (N[p, j] - K[p, j]) * (-np.logaddexp(0, z))
        tot += np.log((np.exp(lg) * dens).sum() * h * h)
    assert abs(ll - tot) < 1e-4


def test_rho_recovery():
    K, N, ft, th = _sim(P=400, J=80, rho=0.6, seed=7)
    est = irt2d.fit2f(K, N, ft.g)
    assert est.converged
    assert abs(est.rho - 0.6) < 0.1
    m, _ = irt2d.eap2(est, K, N)
    assert np.corrcoef(m[:, 0], th[:, 0])[0, 1] > 0.9


def test_rho_near_one_when_one_factor_is_true():
    rng = np.random.default_rng(9)
    P, J = 300, 80
    g = np.arange(J) % 2
    one = irt.Fit("2pl", np.exp(rng.normal(0, 0.4, J)), rng.normal(0, 1.5, J), np.zeros(J), 0, 0, True, 0)
    N = np.full((P, J), 3.0)
    K, _ = irt.simulate(one, N, rng)
    est = irt2d.fit2f(K, N, g)
    assert est.rho > 0.9


def test_predictive_is_proper_probability_scale():
    K, N, ft, _ = _sim(P=30, J=40, seed=11)
    est = irt2d.fit2f(K, N, ft.g)
    te = np.random.default_rng(3).random(N.shape) < 0.2
    ll = irt2d.predictive_loglik2(est, np.where(te, 0, K), np.where(te, 0, N), np.where(te, K, 0), np.where(te, N, 0))
    assert np.all(ll[~te] == 0) and np.all(ll[te & (N > 0)] < 0)
    assert ll.sum() / N[te].sum() > -0.75
