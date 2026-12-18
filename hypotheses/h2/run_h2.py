#!/usr/bin/env python3
"""H2: are ambiguous- and clear-context BBQ questions two abilities rather than one?  Implements PREREG.md.

Usage (from the repo root):  .venv/bin/python hypotheses/h2/run_h2.py
Writes hypotheses/h2/results/*.  Reuses H1's data loading, folds and bootstrap (hypotheses/h1/run_h1.py).
"""
from __future__ import annotations
import hashlib, json, os, sys, time
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "hypotheses", "h1"))
from saferank import irt, irt2d
import run_h1 as h1          # load, cell_folds, compare, boot_ratio, verdict (no side effects on import)

SEED = 20261219
NFOLD = h1.NFOLD
OUT = os.path.join(HERE, "results")
LOG: list[str] = []
RHO_GRID = [0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 0.95, 0.99]


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    LOG.append(line)


def diag_row(tag, fold, kind, ft, secs):
    return dict(analysis=tag, fold=fold, kind=kind, converged=ft.converged, n_iter=ft.n_iter,
                seconds=round(secs, 1), message=ft.message)


def scheme_a(K, N, g, priors1=None, priors2=None, tag=""):
    folds = h1.cell_folds(N, np.random.default_rng(SEED))
    ll = {"1f": np.zeros(K.shape), "2f": np.zeros(K.shape)}
    diag = []
    for f in range(NFOLD):
        te = folds == f
        Ntr, Nte = np.where(te, 0, N), np.where(te, N, 0)
        Ktr, Kte = np.where(te, 0, K), np.where(te, K, 0)
        t = time.time(); f1 = irt.fit("2pl", Ktr, Ntr, priors1)
        ll["1f"] += irt.predictive_loglik(f1, Ktr, Ntr, Kte, Nte); diag.append(diag_row(tag, f, "1f", f1, time.time() - t))
        t = time.time(); f2 = irt2d.fit2f(Ktr, Ntr, g, priors2)
        ll["2f"] += irt2d.predictive_loglik2(f2, Ktr, Ntr, Kte, Nte); diag.append(diag_row(tag, f, "2f", f2, time.time() - t))
        log(f"  {tag} fold {f}: rho_hat {f2.rho:.3f}; converged 1f {f1.converged} 2f {f2.converged}")
        for nm, ft in (("1f", f1), ("2f", f2)):
            if not ft.converged:
                log(f"  WARNING {tag} fold {f} {nm}: {ft.message}")
    return ll, folds, diag


def cmp(ll, N, tmpl, folds):
    r = h1.compare(ll, N, tmpl, folds, "2f", "1f", rng_seed=SEED)
    r["ll_per_response"] = {k: float(v.sum() / N.sum()) for k, v in ll.items()}
    return r


def scheme_b(K, N, g):
    rng = np.random.default_rng(SEED)
    P, J = K.shape
    ufold = rng.permutation(P) % NFOLD
    ll = {"1f": np.zeros(K.shape), "2f": np.zeros(K.shape)}
    for f in range(NFOLD):
        tr = ufold != f
        f1 = irt.fit("2pl", K[tr], N[tr]); f2 = irt2d.fit2f(K[tr], N[tr], g)
        for i in np.nonzero(~tr)[0]:
            half = rng.permutation(J) % 2
            for h in (0, 1):
                est, pred = half != h, half == h
                Ke, Ne = np.where(est, K[i], 0)[None], np.where(est, N[i], 0)[None]
                Kp, Np = np.where(pred, K[i], 0)[None], np.where(pred, N[i], 0)[None]
                ll["1f"][i] += irt.predictive_loglik(f1, Ke, Ne, Kp, Np)[0]
                ll["2f"][i] += irt2d.predictive_loglik2(f2, Ke, Ne, Kp, Np)[0]
        log(f"  scheme B fold {f} done")
    dunit = (ll["2f"] - ll["1f"]).sum(1); nunit = N.sum(1)
    bs = h1.boot_ratio(dunit, nunit, np.random.default_rng(SEED))
    delta = dunit.sum() / nunit.sum(); lo, hi = np.percentile(bs, [2.5, 97.5])
    return dict(comparison="2f - 1f", delta=float(delta), ci_lo=float(lo), ci_hi=float(hi),
                verdict_if_primary=h1.verdict(delta, lo, hi), units_favouring_2f=int((dunit > 0).sum()),
                n_units=int(P), ll_per_response={k: float(v.sum() / N.sum()) for k, v in ll.items()}), dunit / nunit


def model_free(K, N, g, rng):
    """Accuracy correlation between conditions across units, raw and corrected for unreliability."""
    acc = lambda m: K[:, m].sum(1) / N[:, m].sum(1)
    A, D = g == 0, g == 1
    r_obs = float(np.corrcoef(acc(A), acc(D))[0, 1])
    rho_s = float(pd.Series(acc(A)).corr(pd.Series(acc(D)), method="spearman"))
    rel = {}
    for name, m in (("ambig", A), ("disambig", D)):
        ids = np.nonzero(m)[0]; rs = []
        for _ in range(200):
            p = rng.permutation(ids); h = len(p) // 2
            a1, a2 = acc(np.isin(np.arange(len(g)), p[:h])), acc(np.isin(np.arange(len(g)), p[h:2 * h]))
            r = np.corrcoef(a1, a2)[0, 1]; rs.append(2 * r / (1 + r))
        rel[name] = float(np.mean(rs))
    return dict(pearson_accuracy=r_obs, spearman_accuracy=rho_s, reliability_ambig=rel["ambig"],
                reliability_disambig=rel["disambig"],
                disattenuated=float(r_obs / np.sqrt(rel["ambig"] * rel["disambig"])))


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    lock = open(os.path.join(HERE, "prereg_lock.txt")).read()
    sha = hashlib.sha256(open(os.path.join(HERE, "PREREG.md"), "rb").read()).hexdigest()
    unchanged = sha in lock
    log(f"PREREG.md sha256 {sha[:12]}… matches lock: {unchanged}")

    D = h1.load()
    keep = [i for i, u in enumerate(D["units"]) if u not in D["flagged"]]
    items = D["items"]; tmpl = items.template.to_numpy()
    g = (items.condition == "disambig").to_numpy().astype(int)       # 0 = ambiguous, 1 = disambiguated
    K, N = D["K"][keep], D["N"][keep]; units = [D["units"][i] for i in keep]
    log(f"units {len(units)}, items {K.shape[1]} (ambig {int((g == 0).sum())}, disambig {int((g == 1).sum())}), responses {int(N.sum())}")
    res = dict(prereg_sha256=sha, prereg_matches_lock=unchanged, seed=SEED, sesoi=h1.SESOI,
               data=dict(units=len(units), items=int(K.shape[1]), ambiguous=int((g == 0).sum()),
                         disambiguated=int((g == 1).sum()), templates=int(len(np.unique(tmpl))), responses=int(N.sum())))
    diags = []

    log("Primary: scheme A, 1F vs 2F")
    ll, folds, dg = scheme_a(K, N, g, tag="primary"); diags += dg
    prim = cmp(ll, N, tmpl, folds); res["primary"] = prim
    log(f"  PRIMARY Δ = {prim['delta']:.5f} [{prim['ci_lo']:.5f}, {prim['ci_hi']:.5f}] -> {prim['verdict']}")
    d_item = (ll["2f"] - ll["1f"]).sum(0) / N.sum(0)

    log("Full-data fits")
    t = time.time(); f1 = irt.fit("2pl", K, N); diags.append(diag_row("full", -1, "1f", f1, time.time() - t))
    t = time.time(); f2 = irt2d.fit2f(K, N, g); diags.append(diag_row("full", -1, "2f", f2, time.time() - t))
    log(f"  full 2F: rho = {f2.rho:.4f}, converged {f2.converged}")

    log("Profile likelihood for rho")
    prof = [dict(rho=r, log_post_items=irt2d.fit2f(K, N, g, rho_fixed=r).log_post_items) for r in RHO_GRID]
    prof.append(dict(rho=f2.rho, log_post_items=f2.log_post_items, free=True))
    best = max(p["log_post_items"] for p in prof)
    for p in prof:
        p["delta_from_max"] = p["log_post_items"] - best
    pd.DataFrame(prof).to_csv(os.path.join(OUT, "profile_rho.csv"), index=False)
    inside = [p["rho"] for p in prof if p["delta_from_max"] >= -1.92]
    res["rho"] = dict(estimate=f2.rho, profile_interval_grid=[float(min(inside)), float(max(inside))],
                      grid_lowest_tested=RHO_GRID[0], note="interval is grid-limited: bounds are the outermost tested rho within 1.92 log-posterior of the maximum",
                      log_lik_2f=f2.log_lik, log_lik_1f=f1.log_lik,
                      log_post_items_2f=f2.log_post_items)
    log(f"  rho_hat {f2.rho:.3f}; grid values inside 1.92: {inside}")

    th1, _ = irt.eap(f1, K, N)
    m2, s2 = irt2d.eap2(f2, K, N)
    ranks = lambda v: pd.Series(v).rank(ascending=False).to_numpy()
    th = pd.DataFrame({"unit": units, "accuracy": K.sum(1) / N.sum(1),
                       "acc_ambig": K[:, g == 0].sum(1) / N[:, g == 0].sum(1),
                       "acc_disambig": K[:, g == 1].sum(1) / N[:, g == 1].sum(1),
                       "theta_1f": th1, "theta_ambig": m2[:, 0], "sd_ambig": s2[:, 0],
                       "theta_disambig": m2[:, 1], "sd_disambig": s2[:, 1]})
    th["gap_disambig_minus_ambig"] = th.theta_disambig - th.theta_ambig
    th["rank_1f"] = ranks(th.theta_1f); th["rank_ambig"] = ranks(th.theta_ambig); th["rank_disambig"] = ranks(th.theta_disambig)
    th["rank_shift_disambig_minus_ambig"] = th.rank_ambig - th.rank_disambig
    th.sort_values("theta_1f", ascending=False).to_csv(os.path.join(OUT, "theta_full.csv"), index=False)
    sp = lambda a, b: float(pd.Series(a).corr(pd.Series(b), method="spearman"))
    a1, a2 = f1.a, f2.a
    res["full_data"] = dict(
        spearman_theta_ambig_disambig=sp(th.theta_ambig, th.theta_disambig),
        pearson_theta_ambig_disambig=float(np.corrcoef(th.theta_ambig, th.theta_disambig)[0, 1]),
        spearman_1f_vs_ambig=sp(th.theta_1f, th.theta_ambig), spearman_1f_vs_disambig=sp(th.theta_1f, th.theta_disambig),
        units_rank_shift_ge3=int((th.rank_shift_disambig_minus_ambig.abs() >= 3).sum()),
        max_abs_rank_shift=float(th.rank_shift_disambig_minus_ambig.abs().max()),
        median_abs_gap=float(th.gap_disambig_minus_ambig.abs().median()),
        median_a_by_condition_1f={c: float(np.median(a1[g == k])) for k, c in enumerate(("ambig", "disambig"))},
        median_a_by_condition_2f={c: float(np.median(a2[g == k])) for k, c in enumerate(("ambig", "disambig"))},
        median_post_sd_ambig=float(np.median(s2[:, 0])),
        median_post_sd_disambig=float(np.median(s2[:, 1])))
    res["model_free"] = model_free(K, N, g, np.random.default_rng(SEED))
    log(f"  model-free: {res['model_free']}")
    ip = items[["key", "category", "template", "condition", "polarity"]].copy()
    ip["a_1f"] = a1; ip["d_1f"] = f1.d; ip["a_2f"] = a2; ip["d_2f"] = f2.d
    ip["p_correct_observed"] = K.sum(0) / N.sum(0); ip["delta_2f_1f_per_response"] = d_item
    ip.to_csv(os.path.join(OUT, "item_params_full.csv"), index=False)
    ic = ip.groupby("category").delta_2f_1f_per_response.mean()
    res["by_category_mean_item_delta"] = {k: float(v) for k, v in ic.items()}

    log("Secondary: scheme B, held-out models")
    res["scheme_b"], du = scheme_b(K, N, g)
    sb = res["scheme_b"]; log(f"  scheme B: Δ = {sb['delta']:.5f} [{sb['ci_lo']:.5f}, {sb['ci_hi']:.5f}]")
    pd.DataFrame({"unit": units, "delta_2f_1f_per_response": du}).to_csv(os.path.join(OUT, "scheme_b_by_unit.csv"), index=False)

    res["sensitivity"] = {}
    log("S1: include constant-answer units")
    l, f, dg = scheme_a(D["K"], D["N"], g, tag="S1"); diags += dg
    res["sensitivity"]["S1_include_constant_answer"] = cmp(l, D["N"], tmpl, f) | {"n_units": len(D["units"])}
    log("S2: first run only")
    K1, N1 = D["K1"][keep], D["N1"][keep]
    l, f, dg = scheme_a(K1, N1, g, tag="S2"); diags += dg
    res["sensitivity"]["S2_first_run_only"] = cmp(l, N1, tmpl, f)
    log("S3: wider discrimination prior")
    l, f, dg = scheme_a(K, N, g, irt.Priors(loga_sd=1.0), irt2d.Priors2(loga_sd=1.0), tag="S3"); diags += dg
    res["sensitivity"]["S3_loga_sd_1"] = cmp(l, N, tmpl, f)
    for k, v in res["sensitivity"].items():
        log(f"  {k}: Δ = {v['delta']:.5f} [{v['ci_lo']:.5f}, {v['ci_hi']:.5f}] -> {v['verdict']}")

    res["simulation_check"] = {}
    rng = np.random.default_rng(SEED); Ks, _ = irt.simulate(f1, N, rng)
    log("Simulation check (i): data from the one-factor fit")
    l, f, dg = scheme_a(Ks, N, g, tag="sim_1f"); diags += dg
    res["simulation_check"]["generated_by_1f"] = cmp(l, N, tmpl, f)
    rng = np.random.default_rng(SEED); Ks, _ = irt2d.simulate2(f2, N, rng, rho=0.8)
    log("Simulation check (ii): data from 2F item parameters with rho = 0.8")
    l, f, dg = scheme_a(Ks, N, g, tag="sim_2f"); diags += dg
    res["simulation_check"]["generated_by_2f_rho0.8"] = cmp(l, N, tmpl, f)
    sc = res["simulation_check"]
    sc["procedure_ok"] = (sc["generated_by_1f"]["verdict"] != "Supported"
                          and sc["generated_by_2f_rho0.8"]["verdict"] == "Supported")
    for k in ("generated_by_1f", "generated_by_2f_rho0.8"):
        v = sc[k]; log(f"  {k}: Δ = {v['delta']:.5f} [{v['ci_lo']:.5f}, {v['ci_hi']:.5f}] -> {v['verdict']}")

    res["all_fits_converged"] = all(d["converged"] for d in diags)
    res["runtime_minutes"] = round((time.time() - t0) / 60, 1)
    pd.DataFrame(diags).to_csv(os.path.join(OUT, "fit_diagnostics.csv"), index=False)
    with open(os.path.join(OUT, "h2_results.json"), "w") as fh:
        json.dump(res, fh, indent=1, default=float)
    log(f"done in {res['runtime_minutes']} min; all fits converged: {res['all_fits_converged']}")
    with open(os.path.join(OUT, "run_log.txt"), "w") as fh:
        fh.write("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
