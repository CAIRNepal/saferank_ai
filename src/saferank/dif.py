"""Logistic-regression DIF for many items at once, on binomial cells (k correct of n runs per test-taker).

For item j and test-taker m, with matching ability theta[m, j] (it may differ by item, e.g. one ability per condition)
and group indicator G[m]:
    M1: logit p = b0 + b1 theta
    M2: logit p = b0 + b1 theta + b2 G
    M3: logit p = b0 + b1 theta + b2 G + b3 theta G
All items are fitted together by batched Newton steps on a ridge-penalised log-likelihood (normal prior with SD
`prior_sd` on every coefficient except the intercept), which keeps estimates finite under separation.
Log-likelihoods are Bernoulli sums over responses (the binomial coefficient is dropped; it cancels in every comparison).
"""
from __future__ import annotations
import numpy as np
from scipy.special import expit

MODELS = ("m1", "m2", "m3")


def design(theta, G, model):
    """Design array X (J, P, p) from theta (P, J) and G (P,)."""
    P, J = theta.shape
    th = theta.T                                         # (J, P)
    one = np.ones_like(th)
    g = np.broadcast_to(np.asarray(G, float)[None, :], th.shape)
    cols = {"m1": [one, th], "m2": [one, th, g], "m3": [one, th, g, th * g]}[model]
    return np.stack(cols, axis=-1)


def fit(X, K, N, prior_sd: float = 5.0, beta0=None, tol: float = 1e-9, max_iter: int = 100):
    """Penalised logistic regression per item. X (J, P, p); K, N (P, J).

    Returns beta (J, p), log-likelihood (J,), penalised log-likelihood (J,), converged flag (J,).
    """
    J, P, p = X.shape
    Kt = np.asarray(K, float).T; Nt = np.asarray(N, float).T                # (J, P)
    lam = np.full(p, 1.0 / prior_sd ** 2); lam[0] = 0.0
    if beta0 is None:
        beta = np.zeros((J, p))
        beta[:, 0] = np.log((Kt.sum(1) + 0.5) / (Nt.sum(1) - Kt.sum(1) + 0.5))
    else:
        beta = np.array(beta0, float)
    ok = np.zeros(J, bool)

    def objective(b, rows):
        eta = (X[rows] @ b[..., None])[..., 0]
        v = Kt[rows] * -np.logaddexp(0, -eta) + (Nt[rows] - Kt[rows]) * -np.logaddexp(0, eta)
        return v.sum(1) - 0.5 * (lam * b ** 2).sum(1)

    cur = objective(beta, slice(None))
    for _ in range(max_iter):
        eta = (X @ beta[..., None])[..., 0]
        mu = expit(eta)
        W = Nt * mu * (1 - mu)
        g = ((Kt - Nt * mu)[:, None, :] @ X)[:, 0] - lam * beta
        H = (X * W[..., None]).transpose(0, 2, 1) @ X + np.diag(lam)[None]
        H += 1e-10 * np.eye(p)[None]
        step = np.linalg.solve(H, g[..., None])[..., 0]
        ok = np.max(np.abs(step), axis=1) < tol
        new = objective(beta + step, slice(None))
        worse = np.flatnonzero(~(new >= cur - 1e-9))      # a full Newton step can overshoot and diverge
        scale = 1.0
        while worse.size and scale > 1e-9:
            scale *= 0.5
            step[worse] *= 0.5
            new[worse] = objective(beta[worse] + step[worse], worse)
            worse = worse[~(new[worse] >= cur[worse] - 1e-9)]
        beta = beta + step
        cur = new
        if ok.all():
            break
    eta = (X @ beta[..., None])[..., 0]
    ll = (Kt * -np.logaddexp(0, -eta) + (Nt - Kt) * -np.logaddexp(0, eta)).sum(1)
    pll = ll - 0.5 * (lam * beta ** 2).sum(1)
    return beta, ll, pll, ok


def null_loglik(K, N):
    """Intercept-only log-likelihood per item (J,) and responses per item (J,)."""
    k = np.asarray(K, float).sum(0); n = np.asarray(N, float).sum(0)
    p = np.clip(k / np.maximum(n, 1), 1e-12, 1 - 1e-12)
    return k * np.log(p) + (n - k) * np.log1p(-p), n


def nagelkerke(ll_model, ll0, n):
    r2cs = 1 - np.exp(-2 * (ll_model - ll0) / n)
    rmax = 1 - np.exp(2 * ll0 / n)
    return r2cs / rmax


def fit_all(theta, G, K, N, prior_sd=5.0):
    """Fit M1, M2, M3 for every item. Returns dict of (beta, ll, pll, ok) per model."""
    out = {}
    b1 = None
    for m in MODELS:
        X = design(theta, G, m)
        b0 = None
        if b1 is not None:                               # warm start from M1 with the group terms at 0
            b0 = np.zeros((X.shape[0], X.shape[2])); b0[:, :2] = b1
        out[m] = fit(X, K, N, prior_sd, beta0=b0)
        if m == "m1":
            b1 = out[m][0]
    return out


def lr_stats(fits):
    """Penalised likelihood-ratio statistics: M3 vs M1 (total DIF) and M2 vs M1 (uniform DIF)."""
    return (2 * (fits["m3"][2] - fits["m1"][2]), 2 * (fits["m2"][2] - fits["m1"][2]))


def perm_counts(theta, G, K, N, perms, fits_obs, prior_sd=5.0):
    """For each permuted group vector, count items whose statistics reach the observed ones. Returns (c3, c2)."""
    s3_obs, s2_obs = lr_stats(fits_obs)
    b1 = fits_obs["m1"][0]
    c3 = np.zeros(len(s3_obs)); c2 = np.zeros(len(s2_obs))
    for Gp in perms:
        st = {}
        for m in ("m2", "m3"):
            X = design(theta, Gp, m)
            b0 = np.zeros((X.shape[0], X.shape[2])); b0[:, :2] = b1
            st[m] = fit(X, K, N, prior_sd, beta0=b0)
        s3 = 2 * (st["m3"][2] - fits_obs["m1"][2]); s2 = 2 * (st["m2"][2] - fits_obs["m1"][2])
        c3 += s3 >= s3_obs - 1e-9; c2 += s2 >= s2_obs - 1e-9
    return c3, c2


def bh(p):
    """Benjamini-Hochberg adjusted q-values."""
    p = np.asarray(p, float); m = len(p)
    o = np.argsort(p)
    q = p[o] * m / np.arange(1, m + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out = np.empty(m); out[o] = np.minimum(q, 1.0)
    return out
