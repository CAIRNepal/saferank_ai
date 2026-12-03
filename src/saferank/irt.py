"""Unidimensional IRT by marginal MAP with binomial cells and adaptive quadrature.

Data are two P x J arrays: K (number correct) and N (number of runs; 0 = missing or held out).
logit p_j(theta) = a_j * theta + d_j, theta ~ N(0, 1).
Models: "rasch" (one shared a), "2pl" (a_j), "3pl" (a_j and lower asymptote c_j).

Why adaptive quadrature: in LLM benchmarks there are few test-takers and thousands of items, so each
test-taker's posterior over theta is very narrow (SD around 0.01-0.05). A fixed Gauss-Hermite grid
(spacing about 0.4 near zero) cannot resolve it: the posterior collapses onto one node and both the
marginal likelihood and predictions are wrong. Here each test-taker gets its own Q nodes, centred on
its posterior mode and scaled by its posterior SD (Laplace approximation), and the integral is
importance-weighted against the N(0, 1) prior.

Estimation: nodes are adapted, the marginal log posterior with those nodes fixed is maximised by
L-BFGS with analytic gradients, and this repeats until the nodes stop moving.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit, logit, logsumexp

KINDS = ("rasch", "2pl", "3pl")
LOG_SQRT_2PI = 0.5 * np.log(2 * np.pi)


@dataclass
class Priors:
    loga_mean: float = 0.0
    loga_sd: float = 0.5
    d_sd: float = 3.0
    logitc_mean: float = float(logit(1 / 3))
    logitc_sd: float = 1.0


@dataclass
class Fit:
    kind: str
    a: np.ndarray            # (J,)
    d: np.ndarray            # (J,)
    c: np.ndarray            # (J,) zeros unless 3pl
    log_post: float
    log_lik: float
    converged: bool
    n_iter: int
    message: str = ""
    priors: Priors = field(default_factory=Priors)
    outer_iter: int = 0


def gh(q: int = 21):
    x, w = np.polynomial.hermite_e.hermegauss(q)
    return x, np.log(w / w.sum())


def _logp(a, d, c, theta):
    """log p and log(1 - p) for theta of any shape (...), items on the last axis."""
    z = theta[..., None] * a + d
    if not np.any(c):
        return -np.logaddexp(0.0, -z), -np.logaddexp(0.0, z), z
    p = np.clip(c + (1 - c) * expit(z), 1e-12, 1 - 1e-12)
    return np.log(p), np.log1p(-p), z


def _log_post_theta(a, d, c, K, N, theta):
    """Unnormalised log posterior of each test-taker at its own theta (P,)."""
    lp, l1p, _ = _logp(a, d, c, theta)          # (P, J)
    return (K * lp + (N - K) * l1p).sum(1) - 0.5 * theta ** 2


def modes(a, d, c, K, N, iters: int = 8, h: float = 1e-3):
    """Posterior mode and Laplace SD of theta per test-taker."""
    grid = np.linspace(-12, 12, 481)
    lp, l1p, _ = _logp(a, d, c, grid)            # (G, J)
    LP = K @ lp.T + (N - K) @ l1p.T - 0.5 * grid[None, :] ** 2
    m = grid[np.argmax(LP, axis=1)]
    for _ in range(iters):
        f0 = _log_post_theta(a, d, c, K, N, m)
        fp = _log_post_theta(a, d, c, K, N, m + h)
        fm = _log_post_theta(a, d, c, K, N, m - h)
        g1 = (fp - fm) / (2 * h)
        g2 = np.minimum((fp - 2 * f0 + fm) / h ** 2, -1.0)
        step = np.clip(-g1 / g2, -0.1, 0.1)
        m = m + step
        if np.max(np.abs(step)) < 1e-7:
            break
    f0 = _log_post_theta(a, d, c, K, N, m)
    fp = _log_post_theta(a, d, c, K, N, m + h)
    fm = _log_post_theta(a, d, c, K, N, m - h)
    g2 = np.minimum((fp - 2 * f0 + fm) / h ** 2, -1.0)
    return m, 1.0 / np.sqrt(-g2)


def nodes(m, s, q: int = 21):
    """Per-test-taker nodes (P, Q) and log weights such that sum_q exp(lw) f(node) ~ E_prior[f]."""
    x, lw = gh(q)
    th = m[:, None] + s[:, None] * x[None, :]
    lw = (lw[None, :] + np.log(s)[:, None]
          + (-0.5 * th ** 2) - (-0.5 * x[None, :] ** 2))       # prior / proposal, both N-shaped
    return th, lw


def unpack(x, kind, J):
    if kind == "rasch":
        loga = np.full(J, x[0]); d = x[1:1 + J]; lc = None
    elif kind == "2pl":
        loga = x[:J]; d = x[J:2 * J]; lc = None
    else:
        loga = x[:J]; d = x[J:2 * J]; lc = x[2 * J:3 * J]
    c = expit(lc) if lc is not None else np.zeros(J)
    return loga, d, lc, c


def _objective(x, kind, K, N, TH, LW, pr: Priors):
    """Negative log posterior with nodes TH (P, Q) and log weights LW (P, Q) held fixed."""
    J = K.shape[1]
    loga, d, lc, c = unpack(x, kind, J)
    a = np.exp(loga)
    lp, l1p, z = _logp(a, d, c, TH)                              # (P, Q, J)
    L = np.einsum("pj,pqj->pq", K, lp) + np.einsum("pj,pqj->pq", N - K, l1p)
    A = L + LW
    ll_i = logsumexp(A, axis=1)
    post = np.exp(A - ll_i[:, None])                             # (P, Q)
    if kind == "3pl":
        s = expit(z); p = np.exp(lp)
        dLdp = (K[:, None, :] / p - (N - K)[:, None, :] / (1 - p)) * post[:, :, None]
        G = dLdp * (1 - c) * s * (1 - s)
        gc = (dLdp * (1 - s)).sum((0, 1)) * c * (1 - c)
    else:
        G = post[:, :, None] * (K[:, None, :] - N[:, None, :] * np.exp(lp))
    gd = G.sum((0, 1))
    ga_items = a * np.einsum("pqj,pq->j", G, TH)
    ll = ll_i.sum()
    lpri = -0.5 * np.sum((d / pr.d_sd) ** 2)
    gd = gd - d / pr.d_sd ** 2
    if kind == "rasch":
        la = x[0]
        lpri += -0.5 * ((la - pr.loga_mean) / pr.loga_sd) ** 2
        g = np.concatenate([[ga_items.sum() - (la - pr.loga_mean) / pr.loga_sd ** 2], gd])
    else:
        lpri += -0.5 * np.sum(((loga - pr.loga_mean) / pr.loga_sd) ** 2)
        parts = [ga_items - (loga - pr.loga_mean) / pr.loga_sd ** 2, gd]
        if kind == "3pl":
            lpri += -0.5 * np.sum(((lc - pr.logitc_mean) / pr.logitc_sd) ** 2)
            parts.append(gc - (lc - pr.logitc_mean) / pr.logitc_sd ** 2)
        g = np.concatenate(parts)
    return -(ll + lpri), -g, ll


def _check(K, N):
    K = np.asarray(K, float); N = np.asarray(N, float)
    if np.any(K < 0) or np.any(K > N):
        raise ValueError("need 0 <= K <= N in every cell (mask K together with N)")
    return K, N


def fit(kind: str, K, N, priors: Priors | None = None, q: int = 21, maxiter: int = 3000,
        max_outer: int = 30, x0=None) -> Fit:
    assert kind in KINDS
    pr = priors or Priors()
    K, N = _check(K, N)
    J = K.shape[1]
    if x0 is None:
        d0 = logit((K.sum(0) + 0.5) / (N.sum(0) + 1.0))
        x0 = {"rasch": lambda: np.concatenate([[0.0], d0]),
              "2pl": lambda: np.concatenate([np.zeros(J), d0]),
              "3pl": lambda: np.concatenate([np.zeros(J), d0, np.full(J, pr.logitc_mean)])}[kind]()
    x = np.asarray(x0, float)
    m = s = None
    n_iter = 0; ok = True; msg = ""
    for outer in range(1, max_outer + 1):
        loga, d, _, c = unpack(x, kind, J)
        m_new, s_new = modes(np.exp(loga), d, c, K, N)
        if m is not None and np.max(np.abs(m_new - m)) < 1e-4 and np.max(np.abs(np.log(s_new / s))) < 1e-3:
            m, s = m_new, s_new
            break
        m, s = m_new, s_new
        TH, LW = nodes(m, s, q)
        res = minimize(lambda v: _objective(v, kind, K, N, TH, LW, pr)[:2], x, jac=True,
                       method="L-BFGS-B",
                       options={"maxiter": maxiter, "maxfun": 2 * maxiter, "gtol": 1e-5, "ftol": 1e-12})
        x = res.x; n_iter += int(res.nit); ok = bool(res.success); msg = str(res.message)
    else:
        ok = False; msg = f"nodes did not stabilise in {max_outer} outer iterations; " + msg
    TH, LW = nodes(m, s, q)
    f, _, ll = _objective(x, kind, K, N, TH, LW, pr)
    loga, d, _, c = unpack(x, kind, J)
    return Fit(kind, np.exp(loga), d.copy(), c, -float(f), float(ll), ok, n_iter, msg, pr, outer)


def theta_posterior(ft: Fit, K, N, q: int = 21):
    """Per test-taker nodes (P, Q) and normalised log posterior weights (P, Q), given its cells."""
    K, N = _check(K, N)
    m, s = modes(ft.a, ft.d, ft.c, K, N)
    TH, LW = nodes(m, s, q)
    lp, l1p, _ = _logp(ft.a, ft.d, ft.c, TH)
    A = np.einsum("pj,pqj->pq", K, lp) + np.einsum("pj,pqj->pq", N - K, l1p) + LW
    return A - logsumexp(A, axis=1, keepdims=True), TH


def eap(ft: Fit, K, N, q: int = 21):
    lpost, TH = theta_posterior(ft, K, N, q)
    w = np.exp(lpost)
    m = (w * TH).sum(1)
    sd = np.sqrt(np.maximum((w * TH ** 2).sum(1) - m ** 2, 0))
    return m, sd


def predictive_loglik(ft: Fit, Ktr, Ntr, Kte, Nte, q: int = 21):
    """Per-cell posterior predictive log-likelihood of held-out cells (P, J); 0 where Nte == 0.

    log  integral p^k (1-p)^(n-k) p(theta | training cells) dtheta   (binomial coefficient dropped).
    """
    lpost, TH = theta_posterior(ft, Ktr, Ntr, q)
    lp, l1p, _ = _logp(ft.a, ft.d, ft.c, TH)                     # (P, Q, J)
    Kte = np.asarray(Kte, float); Nte = np.asarray(Nte, float)
    A = lpost[:, :, None] + Kte[:, None, :] * lp + (Nte - Kte)[:, None, :] * l1p
    return np.where(Nte > 0, logsumexp(A, axis=1), 0.0)


def item_only_predictive(Ktr, Ntr, Kte, Nte):
    """Baseline with no person effect: p_j = (k + 1) / (n + 2) from training cells."""
    p = (np.asarray(Ktr, float).sum(0) + 1) / (np.asarray(Ntr, float).sum(0) + 2)
    Kte = np.asarray(Kte, float); Nte = np.asarray(Nte, float)
    return np.where(Nte > 0, Kte * np.log(p)[None, :] + (Nte - Kte) * np.log1p(-p)[None, :], 0.0)


def simulate(ft: Fit, N, rng, theta=None):
    """Simulate K from a fit, keeping the run counts N. Returns (K, theta)."""
    N = np.asarray(N)
    if theta is None:
        theta = rng.standard_normal(N.shape[0])
    z = theta[:, None] * ft.a[None, :] + ft.d[None, :]
    p = ft.c[None, :] + (1 - ft.c[None, :]) * expit(z)
    return rng.binomial(N.astype(np.int64), p).astype(float), theta
