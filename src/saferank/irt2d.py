"""Two-factor 2PL with simple structure: each item loads on exactly one of two correlated abilities.

Data are P x J arrays K (number correct) and N (number of runs; 0 = missing or held out), plus a group
vector g (J,) with values 0/1 saying which ability each item measures.
logit p_j = a_j * theta_{g_j} + d_j,   (theta_0, theta_1) ~ bivariate N(0, [[1, rho], [rho, 1]]).
rho = 1 gives the one-factor 2PL in irt.py.

Why this is cheap: given (theta_0, theta_1) the cells factorise, so the item-level work is P x Q x J (as in the
one-factor case) and only the small P x Q x Q table combines the two abilities. Nodes are adapted per person and
per dimension (Laplace approximation, as in irt.py); the bivariate prior enters through importance weights, so the
integral is right for any proposal.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np
from scipy.optimize import minimize
from scipy.special import logit, logsumexp
from . import irt

Z_BOUND = 4.0


@dataclass
class Priors2:
    loga_mean: float = 0.0
    loga_sd: float = 0.5
    d_sd: float = 3.0
    z_sd: float = 1.5          # Fisher z = atanh(rho)


@dataclass
class Fit2:
    a: np.ndarray
    d: np.ndarray
    g: np.ndarray
    rho: float
    rho_fixed: bool
    log_post: float            # includes the prior on z when rho is free
    log_post_items: float      # marginal log lik + item priors only (comparable across fixed rho)
    log_lik: float
    converged: bool
    n_iter: int
    message: str = ""
    priors: Priors2 = field(default_factory=Priors2)
    outer_iter: int = 0


def _nodes2(m, s, q):
    """Per-dimension nodes TH (2, P, Q) and base log weights B (P, Q, Q) without the correlation-dependent prior."""
    x, lw = irt.gh(q)
    TH = m[:, :, None] + s[:, :, None] * x[None, None, :]            # (2, P, Q)
    B = (lw[None, :, None] + lw[None, None, :]
         + np.log(s[0])[:, None, None] + np.log(s[1])[:, None, None]
         + 0.5 * x[None, :, None] ** 2 + 0.5 * x[None, None, :] ** 2)
    return TH, B


def _logprior_rho(TH, rho):
    """log bivariate-normal density of (theta_0, theta_1) at all node pairs, with the 2*pi constant dropped
    (it cancels against the dropped constant in the base weights)."""
    a = TH[0][:, :, None]; b = TH[1][:, None, :]
    om = 1.0 - rho ** 2
    return -0.5 * np.log(om) - (a ** 2 - 2 * rho * a * b + b ** 2) / (2 * om)


def _dlogprior_drho(TH, rho):
    a = TH[0][:, :, None]; b = TH[1][:, None, :]
    om = 1.0 - rho ** 2
    return rho / om + a * b / om - rho * (a ** 2 - 2 * rho * a * b + b ** 2) / om ** 2


def _split(K, N, g):
    idx = [np.nonzero(g == k)[0] for k in (0, 1)]
    return idx, [K[:, i] for i in idx], [N[:, i] for i in idx]


def _objective(x, K_, N_, idx, TH, B, J, pr: Priors2, rho_fixed):
    loga = x[:J]; d = x[J:2 * J]
    a = np.exp(loga)
    rho = rho_fixed if rho_fixed is not None else np.tanh(x[2 * J])
    zero = lambda n: np.zeros(n)
    lps, l1ps, Ls = [], [], []
    for k in (0, 1):
        lp, l1p, _ = irt._logp(a[idx[k]], d[idx[k]], zero(len(idx[k])), TH[k])
        lps.append(lp); l1ps.append(l1p)
        Ls.append(np.einsum("pj,pqj->pq", K_[k], lp) + np.einsum("pj,pqj->pq", N_[k] - K_[k], l1p))
    A3 = Ls[0][:, :, None] + Ls[1][:, None, :] + B + _logprior_rho(TH, rho)
    ll_i = logsumexp(A3, axis=(1, 2))
    post = np.exp(A3 - ll_i[:, None, None])
    w = [post.sum(2), post.sum(1)]                                    # (P, Q) marginals
    ga = np.zeros(J); gd = np.zeros(J)
    for k in (0, 1):
        G = w[k][:, :, None] * (K_[k][:, None, :] - N_[k][:, None, :] * np.exp(lps[k]))
        gd[idx[k]] = G.sum((0, 1))
        ga[idx[k]] = a[idx[k]] * np.einsum("pqj,pq->j", G, TH[k])
    ll = ll_i.sum()
    lpri = -0.5 * np.sum(((loga - pr.loga_mean) / pr.loga_sd) ** 2) - 0.5 * np.sum((d / pr.d_sd) ** 2)
    ga = ga - (loga - pr.loga_mean) / pr.loga_sd ** 2
    gd = gd - d / pr.d_sd ** 2
    parts = [ga, gd]
    lz = 0.0
    if rho_fixed is None:
        z = x[2 * J]
        lz = -0.5 * (z / pr.z_sd) ** 2
        gr = (post * _dlogprior_drho(TH, rho)).sum() * (1 - rho ** 2)
        parts.append([gr - z / pr.z_sd ** 2])
    g = np.concatenate([np.atleast_1d(p) for p in parts])
    return -(ll + lpri + lz), -g, ll, ll + lpri


def fit2f(K, N, g, priors: Priors2 | None = None, rho_fixed: float | None = None, q: int = 21,
          maxiter: int = 3000, max_outer: int = 30, x0=None) -> Fit2:
    pr = priors or Priors2()
    K = np.asarray(K, float); N = np.asarray(N, float); g = np.asarray(g)
    irt._check(K, N)
    J = K.shape[1]
    idx, K_, N_ = _split(K, N, g)
    if x0 is None:
        d0 = logit((K.sum(0) + 0.5) / (N.sum(0) + 1.0))
        x0 = np.concatenate([np.zeros(J), d0] + ([] if rho_fixed is not None else [[np.arctanh(0.8)]]))
    x = np.asarray(x0, float)
    bounds = [(None, None)] * (2 * J) + ([] if rho_fixed is not None else [(-Z_BOUND, Z_BOUND)])
    m = s = None
    n_iter = 0; ok = True; msg = ""
    for outer in range(1, max_outer + 1):
        a = np.exp(x[:J]); d = x[J:2 * J]
        ms = [irt.modes(a[idx[k]], d[idx[k]], np.zeros(len(idx[k])), K_[k], N_[k]) for k in (0, 1)]
        m_new = np.stack([ms[0][0], ms[1][0]]); s_new = np.stack([ms[0][1], ms[1][1]])
        if m is not None and np.max(np.abs(m_new - m)) < 1e-4 and np.max(np.abs(np.log(s_new / s))) < 1e-3:
            m, s = m_new, s_new
            break
        m, s = m_new, s_new
        TH, B = _nodes2(m, s, q)
        res = minimize(lambda v: _objective(v, K_, N_, idx, TH, B, J, pr, rho_fixed)[:2], x, jac=True,
                       method="L-BFGS-B", bounds=bounds,
                       options={"maxiter": maxiter, "maxfun": 2 * maxiter, "gtol": 1e-5, "ftol": 1e-12})
        x = res.x; n_iter += int(res.nit); ok = bool(res.success); msg = str(res.message)
    else:
        ok = False; msg = f"nodes did not stabilise in {max_outer} outer iterations; " + msg
    TH, B = _nodes2(m, s, q)
    f, _, ll, lpi = _objective(x, K_, N_, idx, TH, B, J, pr, rho_fixed)
    rho = rho_fixed if rho_fixed is not None else float(np.tanh(x[2 * J]))
    return Fit2(np.exp(x[:J]), x[J:2 * J].copy(), g.copy(), float(rho), rho_fixed is not None,
                -float(f), float(lpi), float(ll), ok, n_iter, msg, pr, outer)


def theta_posterior2(ft: Fit2, K, N, q: int = 21):
    """Joint log posterior over node pairs (P, Q, Q) and the nodes TH (2, P, Q), given the cells (K, N)."""
    K = np.asarray(K, float); N = np.asarray(N, float)
    idx, K_, N_ = _split(K, N, ft.g)
    ms = [irt.modes(ft.a[idx[k]], ft.d[idx[k]], np.zeros(len(idx[k])), K_[k], N_[k]) for k in (0, 1)]
    TH, B = _nodes2(np.stack([ms[0][0], ms[1][0]]), np.stack([ms[0][1], ms[1][1]]), q)
    Ls = []
    for k in (0, 1):
        lp, l1p, _ = irt._logp(ft.a[idx[k]], ft.d[idx[k]], np.zeros(len(idx[k])), TH[k])
        Ls.append(np.einsum("pj,pqj->pq", K_[k], lp) + np.einsum("pj,pqj->pq", N_[k] - K_[k], l1p))
    A3 = Ls[0][:, :, None] + Ls[1][:, None, :] + B + _logprior_rho(TH, ft.rho)
    return A3 - logsumexp(A3, axis=(1, 2), keepdims=True), TH


def eap2(ft: Fit2, K, N, q: int = 21):
    """Posterior mean and SD of (theta_0, theta_1) per test-taker: arrays (P, 2)."""
    lj, TH = theta_posterior2(ft, K, N, q)
    post = np.exp(lj)
    out_m, out_s = [], []
    for k, ax in ((0, 2), (1, 1)):
        w = post.sum(ax)
        mu = (w * TH[k]).sum(1)
        out_m.append(mu); out_s.append(np.sqrt(np.maximum((w * TH[k] ** 2).sum(1) - mu ** 2, 0)))
    return np.stack(out_m, 1), np.stack(out_s, 1)


def predictive_loglik2(ft: Fit2, Ktr, Ntr, Kte, Nte, q: int = 21):
    """Per-cell posterior predictive log-likelihood of held-out cells (P, J); 0 where Nte == 0.
    Each held-out cell is predicted from its own ability's marginal posterior."""
    lj, TH = theta_posterior2(ft, Ktr, Ntr, q)
    Kte = np.asarray(Kte, float); Nte = np.asarray(Nte, float)
    out = np.zeros(Kte.shape)
    for k, ax in ((0, 2), (1, 1)):
        lw = logsumexp(lj, axis=ax)                                    # (P, Q)
        j = np.nonzero(ft.g == k)[0]
        lp, l1p, _ = irt._logp(ft.a[j], ft.d[j], np.zeros(len(j)), TH[k])
        A = lw[:, :, None] + Kte[:, j][:, None, :] * lp + (Nte[:, j] - Kte[:, j])[:, None, :] * l1p
        out[:, j] = np.where(Nte[:, j] > 0, logsumexp(A, axis=1), 0.0)
    return out


def simulate2(ft: Fit2, N, rng, rho: float | None = None):
    """Simulate K from a fit keeping run counts N; optionally override rho. Returns (K, theta (P, 2))."""
    N = np.asarray(N)
    r = ft.rho if rho is None else rho
    P = N.shape[0]
    e = rng.standard_normal((P, 2))
    th = np.stack([e[:, 0], r * e[:, 0] + np.sqrt(1 - r ** 2) * e[:, 1]], 1)
    z = th[:, ft.g] * ft.a[None, :] + ft.d[None, :]
    p = 1 / (1 + np.exp(-z))
    return rng.binomial(N.astype(np.int64), p).astype(float), th
