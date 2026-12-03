"""IRT estimator: analytic gradients and parameter recovery on simulated data."""
import os, sys
import numpy as np
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from saferank import irt


def _data(P=40, J=60, seed=0, kind="2pl"):
    rng = np.random.default_rng(seed)
    a = np.exp(rng.normal(0, 0.5, J)) if kind != "rasch" else np.full(J, 1.3)
    d = rng.normal(0, 1.5, J)
    c = np.zeros(J)
    ft = irt.Fit(kind, a, d, c, 0, 0, True, 0)
    N = rng.choice([2, 3], size=(P, J)).astype(float)
    N[rng.random((P, J)) < 0.05] = 0
    K, th = irt.simulate(ft, N, rng)
    return K, N, a, d, th


@pytest.mark.parametrize("kind", irt.KINDS)
def test_gradient_matches_finite_differences(kind):
    K, N, *_ = _data(P=8, J=6, seed=1)
    m, sd = irt.modes(np.ones(K.shape[1]), np.zeros(K.shape[1]), np.zeros(K.shape[1]), K, N)
    TH, LW = irt.nodes(m, sd, 11)
    J = K.shape[1]
    nx = {"rasch": 1 + J, "2pl": 2 * J, "3pl": 3 * J}[kind]
    x = np.random.default_rng(2).normal(0, 0.3, nx)
    pr = irt.Priors()
    f, g, _ = irt._objective(x, kind, K, N, TH, LW, pr)
    eps = 1e-6
    num = np.array([(irt._objective(x + eps * e, kind, K, N, TH, LW, pr)[0]
                     - irt._objective(x - eps * e, kind, K, N, TH, LW, pr)[0]) / (2 * eps)
                    for e in np.eye(nx)])
    np.testing.assert_allclose(g, num, rtol=1e-4, atol=1e-5)


def test_2pl_recovery():
    K, N, a, d, th = _data(P=300, J=40, seed=3)
    ft = irt.fit("2pl", K, N)
    assert ft.converged
    assert np.corrcoef(np.log(ft.a), np.log(a))[0, 1] > 0.85
    assert np.corrcoef(ft.d, d)[0, 1] > 0.97
    m, _ = irt.eap(ft, K, N)
    assert np.corrcoef(m, th)[0, 1] > 0.95


def test_rasch_recovers_shared_discrimination():
    K, N, a, d, _ = _data(P=300, J=40, seed=4, kind="rasch")
    ft = irt.fit("rasch", K, N)
    assert abs(ft.a[0] - 1.3) < 0.2
    assert np.corrcoef(ft.d, d)[0, 1] > 0.97


def test_predictive_beats_item_only_when_persons_differ():
    K, N, *_ = _data(P=60, J=80, seed=5)
    rng = np.random.default_rng(0)
    mask = rng.random(K.shape) < 0.2
    Ntr, Nte = np.where(mask, 0, N), np.where(mask, N, 0)
    Ktr, Kte = np.where(mask, 0, K), np.where(mask, K, 0)
    ft = irt.fit("2pl", Ktr, Ntr)
    ll = irt.predictive_loglik(ft, Ktr, Ntr, Kte, Nte).sum()
    base = irt.item_only_predictive(Ktr, Ntr, Kte, Nte).sum()
    assert ll > base


def test_few_takers_many_items_matches_brute_force():
    """Regression: with thousands of items the theta posterior is very narrow (SD ~0.02).
    A fixed quadrature grid collapsed it onto a node (SD 0); adaptive nodes must match a fine grid."""
    rng = np.random.default_rng(7)
    P, J = 25, 2500
    a = np.exp(rng.normal(0, 0.5, J)); d = rng.normal(0, 1.5, J)
    ft = irt.Fit("2pl", a, d, np.zeros(J), 0, 0, True, 0)
    N = rng.choice([2, 3], size=(P, J)).astype(float)
    K, th = irt.simulate(ft, N, rng)
    m, sd = irt.eap(ft, K, N)
    grid = np.linspace(-6, 6, 120001)
    lp = (K @ (-np.logaddexp(0, -(grid[:, None] * a + d))).T
          + (N - K) @ (-np.logaddexp(0, grid[:, None] * a + d)).T - 0.5 * grid ** 2)
    w = np.exp(lp - lp.max(1, keepdims=True)); w /= w.sum(1, keepdims=True)
    m_bf = w @ grid; sd_bf = np.sqrt(w @ grid ** 2 - m_bf ** 2)
    np.testing.assert_allclose(m, m_bf, atol=1e-4)
    np.testing.assert_allclose(sd, sd_bf, rtol=0.02)
    assert sd.min() > 0.005
    assert np.corrcoef(m, th)[0, 1] > 0.99
