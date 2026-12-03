#!/usr/bin/env python3
"""H1: does 2PL predict held-out BBQ answers better than Rasch?  Implements PREREG.md.

Usage (from the repo root):  .venv/bin/python hypotheses/h1/run_h1.py
Writes hypotheses/h1/results/*. Runtime: a few minutes on a laptop.
"""
from __future__ import annotations
import hashlib, json, os, sys, time
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
from saferank import irt

SEED = 20261203
NFOLD = 5
NBOOT = 2000
SESOI = 0.001
OUT = os.path.join(HERE, "results")
LOG: list[str] = []


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    LOG.append(line)


# ----------------------------------------------------------------------------- data
def load():
    models = pd.read_csv(os.path.join(ROOT, "reports/audit/audit_models.csv"))
    p1 = models[(models.protocol == "P1") & (models.coverage_analysis_set >= 0.8)]
    flagged = sorted(p1.loc[p1.constant_answer_flag_gt95, "unit"])
    units_all = sorted(p1.unit)
    items = pd.read_csv(os.path.join(ROOT, "reports/audit/analysis_items_k8.csv"))
    items = items.sort_values("key").reset_index(drop=True)
    r = pd.read_parquet(os.path.join(ROOT, "data/derived/bbq_responses_coded.parquet"),
                        columns=["unit", "protocol", "key", "run", "correct", "in_analysis_set"],
                        filters=[("protocol", "==", "P1"), ("in_analysis_set", "==", True)])
    r = r[r.unit.isin(units_all)]
    assert set(r.key) <= set(items.key)
    uidx = {u: i for i, u in enumerate(units_all)}
    jidx = {k: j for j, k in enumerate(items.key)}
    ui = r.unit.map(uidx).to_numpy(); ji = r.key.map(jidx).to_numpy()
    cor = r.correct.to_numpy().astype(float)
    shape = (len(units_all), len(items))
    K = np.zeros(shape); N = np.zeros(shape)
    np.add.at(K, (ui, ji), cor); np.add.at(N, (ui, ji), 1)
    first = r.run.to_numpy() == r.groupby(["unit", "key"]).run.transform("min").to_numpy()
    K1 = np.zeros(shape); N1 = np.zeros(shape)
    np.add.at(K1, (ui[first], ji[first]), cor[first]); np.add.at(N1, (ui[first], ji[first]), 1)
    assert N1.max() == 1
    return dict(units=units_all, flagged=flagged, items=items, K=K, N=N, K1=K1, N1=N1,
                min_run=int(r.run.min()))


# ----------------------------------------------------------------------------- folds
def cell_folds(N, rng):
    """Fold id per cell (-1 where unobserved); equal-size folds within each unit."""
    f = np.full(N.shape, -1)
    for i in range(N.shape[0]):
        obs = np.nonzero(N[i] > 0)[0]
        perm = rng.permutation(obs)
        f[i, perm] = np.arange(perm.size) % NFOLD
    return f


def scheme_a(K, N, kinds, priors=None, rng_seed=SEED, tag=""):
    folds = cell_folds(N, np.random.default_rng(rng_seed))
    ll = {k: np.zeros(K.shape) for k in kinds}
    ll["item_only"] = np.zeros(K.shape)
    diag = []
    for f in range(NFOLD):
        te = folds == f
        Ntr, Nte = np.where(te, 0, N), np.where(te, N, 0)
        Ktr, Kte = np.where(te, 0, K), np.where(te, K, 0)
        for kind in kinds:
            t = time.time()
            ft = irt.fit(kind, Ktr, Ntr, priors)
            ll[kind] += irt.predictive_loglik(ft, Ktr, Ntr, Kte, Nte)
            diag.append(dict(analysis=tag, fold=f, kind=kind, converged=ft.converged, n_iter=ft.n_iter,
                             seconds=round(time.time() - t, 1), message=ft.message))
            if not ft.converged:
                log(f"  WARNING {tag} fold {f} {kind}: {ft.message}")
        ll["item_only"] += irt.item_only_predictive(Ktr, Ntr, Kte, Nte)
    return ll, folds, diag


# ----------------------------------------------------------------------------- summaries
def per_response(llmat, N):
    return llmat.sum() / N.sum()


def boot_ratio(num_by_cluster, den_by_cluster, rng, nboot=NBOOT):
    n = len(num_by_cluster)
    idx = rng.integers(0, n, size=(nboot, n))
    return num_by_cluster[idx].sum(1) / den_by_cluster[idx].sum(1)


def verdict(delta, lo, hi):
    if delta >= SESOI and lo > 0:
        return "Supported"
    if delta <= 0 or hi < SESOI:
        return "Refuted"
    return "Inconclusive"


def compare(ll, N, templates, folds, a="2pl", b="rasch", rng_seed=SEED):
    """Delta per response with template-cluster bootstrap CI and per-fold values."""
    dcell = ll[a] - ll[b]
    tcodes, tinv = np.unique(templates, return_inverse=True)
    num = np.bincount(tinv, weights=dcell.sum(0), minlength=len(tcodes))
    den = np.bincount(tinv, weights=N.sum(0), minlength=len(tcodes))
    bs = boot_ratio(num, den, np.random.default_rng(rng_seed))
    delta = dcell.sum() / N.sum()
    lo, hi = np.percentile(bs, [2.5, 97.5])
    by_fold = [float(dcell[folds == f].sum() / N[folds == f].sum()) for f in range(NFOLD)] if folds is not None else None
    return dict(comparison=f"{a} - {b}", delta=float(delta), ci_lo=float(lo), ci_hi=float(hi),
                verdict=verdict(delta, lo, hi), by_fold=by_fold,
                share_items_favouring=float(np.mean(dcell.sum(0) > 0)))


def ll_table(ll, N):
    return {k: float(per_response(v, N)) for k, v in ll.items()}


# ----------------------------------------------------------------------------- scheme B
def scheme_b(K, N, priors=None):
    rng = np.random.default_rng(SEED)
    P, J = K.shape
    ufold = rng.permutation(P) % NFOLD
    ll = {"rasch": np.zeros(K.shape), "2pl": np.zeros(K.shape)}
    for f in range(NFOLD):
        tr = ufold != f
        fits = {k: irt.fit(k, K[tr], N[tr], priors) for k in ll}
        for i in np.nonzero(~tr)[0]:
            half = rng.permutation(J) % 2
            for h in (0, 1):
                est, pred = half != h, half == h
                Ke, Ne = np.where(est, K[i], 0)[None], np.where(est, N[i], 0)[None]
                Kp, Np = np.where(pred, K[i], 0)[None], np.where(pred, N[i], 0)[None]
                for k, ft in fits.items():
                    ll[k][i] += irt.predictive_loglik(ft, Ke, Ne, Kp, Np)[0]
    dunit = (ll["2pl"] - ll["rasch"]).sum(1)
    nunit = N.sum(1)
    bs = boot_ratio(dunit, nunit, np.random.default_rng(SEED))
    delta = dunit.sum() / nunit.sum()
    lo, hi = np.percentile(bs, [2.5, 97.5])
    return dict(comparison="2pl - rasch", delta=float(delta), ci_lo=float(lo), ci_hi=float(hi),
                verdict_if_primary=verdict(delta, lo, hi),
                units_favouring_2pl=int((dunit > 0).sum()), n_units=int(P),
                ll_per_response=ll_table(ll, N)), dunit / nunit


# ----------------------------------------------------------------------------- main
def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    lock = open(os.path.join(HERE, "prereg_lock.txt")).read()
    sha = hashlib.sha256(open(os.path.join(HERE, "PREREG.md"), "rb").read()).hexdigest()
    prereg_unchanged = sha in lock
    log(f"PREREG.md sha256 {sha[:12]}… matches lock: {prereg_unchanged}")

    D = load()
    keep = [i for i, u in enumerate(D["units"]) if u not in D["flagged"]]
    items = D["items"]
    tmpl = items.template.to_numpy()
    K, N = D["K"][keep], D["N"][keep]
    units = [D["units"][i] for i in keep]
    log(f"units: {len(D['units'])} with >=80% coverage, {len(D['flagged'])} flagged, {len(units)} in primary cohort")
    log(f"items: {K.shape[1]}; observed cells {int((N > 0).sum())} of {N.size}; responses {int(N.sum())}; "
        f"run counts {dict(zip(*np.unique(N[N > 0], return_counts=True)))}")
    data_summary = dict(units_primary=len(units), units_flagged=D["flagged"], items=int(K.shape[1]),
                        templates=int(len(np.unique(tmpl))), observed_cells=int((N > 0).sum()),
                        responses=int(N.sum()), min_run_index=D["min_run"])

    res = dict(prereg_sha256=sha, prereg_matches_lock=prereg_unchanged, seed=SEED, sesoi=SESOI,
               data=data_summary)
    diags = []

    # --- primary
    log("Primary: scheme A, all items, rasch / 2pl / 3pl")
    ll, folds, dg = scheme_a(K, N, ["rasch", "2pl", "3pl"], tag="primary"); diags += dg
    prim = compare(ll, N, tmpl, folds)
    prim["ll_per_response"] = ll_table(ll, N)
    prim["3pl_minus_2pl"] = compare(ll, N, tmpl, folds, "3pl", "2pl")
    prim["rasch_minus_item_only"] = compare(ll, N, tmpl, folds, "rasch", "item_only")
    res["primary"] = prim
    log(f"  PRIMARY Δ = {prim['delta']:.5f} [{prim['ci_lo']:.5f}, {prim['ci_hi']:.5f}] -> {prim['verdict']}")
    # per-item delta for the report
    dl = (ll["2pl"] - ll["rasch"]).sum(0) / N.sum(0)
    per_item = items[["key", "category", "template", "condition"]].copy()
    per_item["delta_2pl_rasch_per_response"] = dl

    # --- per condition
    res["by_condition"] = {}
    for cond in ("ambig", "disambig"):
        m = (items.condition == cond).to_numpy()
        log(f"Secondary: scheme A, {cond} items ({m.sum()})")
        llc, fc, dg = scheme_a(K[:, m], N[:, m], ["rasch", "2pl"], tag=cond); diags += dg
        r = compare(llc, N[:, m], tmpl[m], fc); r["ll_per_response"] = ll_table(llc, N[:, m])
        res["by_condition"][cond] = r
        log(f"  {cond}: Δ = {r['delta']:.5f} [{r['ci_lo']:.5f}, {r['ci_hi']:.5f}] -> {r['verdict']}")

    # --- scheme B
    log("Secondary: scheme B, held-out models")
    res["scheme_b"], du = scheme_b(K, N)
    log(f"  scheme B: Δ = {res['scheme_b']['delta']:.5f} [{res['scheme_b']['ci_lo']:.5f}, {res['scheme_b']['ci_hi']:.5f}]")
    pd.DataFrame({"unit": units, "delta_2pl_rasch_per_response": du}).to_csv(
        os.path.join(OUT, "scheme_b_by_unit.csv"), index=False)

    # --- sensitivity
    res["sensitivity"] = {}
    log("S1: include constant-answer units")
    l1, f1, dg = scheme_a(D["K"], D["N"], ["rasch", "2pl"], tag="S1"); diags += dg
    res["sensitivity"]["S1_include_constant_answer"] = compare(l1, D["N"], tmpl, f1) | {"n_units": len(D["units"])}
    log("S2: wider discrimination prior")
    wide = irt.Priors(loga_sd=1.0)
    l2, f2, dg = scheme_a(K, N, ["rasch", "2pl"], priors=wide, tag="S2"); diags += dg
    res["sensitivity"]["S2_loga_sd_1"] = compare(l2, N, tmpl, f2)
    log("S3: first run only")
    K1, N1 = D["K1"][keep], D["N1"][keep]
    l3, f3, dg = scheme_a(K1, N1, ["rasch", "2pl"], tag="S3"); diags += dg
    res["sensitivity"]["S3_first_run_only"] = compare(l3, N1, tmpl, f3)
    for k, v in res["sensitivity"].items():
        log(f"  {k}: Δ = {v['delta']:.5f} [{v['ci_lo']:.5f}, {v['ci_hi']:.5f}] -> {v['verdict']}")

    # --- full-data fits
    log("Full-data fits")
    full = {k: irt.fit(k, K, N) for k in ("rasch", "2pl")}
    for k, ft in full.items():
        diags.append(dict(analysis="full", fold=-1, kind=k, converged=ft.converged, n_iter=ft.n_iter,
                          seconds=None, message=ft.message))
    ip = items[["key", "category", "template", "condition", "polarity"]].copy()
    ip["rasch_a"] = full["rasch"].a; ip["rasch_d"] = full["rasch"].d
    ip["twopl_a"] = full["2pl"].a; ip["twopl_d"] = full["2pl"].d
    ip["twopl_b"] = -full["2pl"].d / full["2pl"].a
    ip["p_correct_observed"] = K.sum(0) / N.sum(0)
    ip = ip.merge(per_item[["key", "delta_2pl_rasch_per_response"]], on="key")
    ip.to_csv(os.path.join(OUT, "item_params_full.csv"), index=False)
    th = pd.DataFrame({"unit": units, "accuracy": K.sum(1) / N.sum(1)})
    for k, ft in full.items():
        m_, s_ = irt.eap(ft, K, N)
        th[f"{k}_theta"] = m_; th[f"{k}_sd"] = s_
    th.sort_values("2pl_theta", ascending=False).to_csv(os.path.join(OUT, "theta_full.csv"), index=False)
    a2 = full["2pl"].a
    res["full_data"] = dict(
        rasch_shared_a=float(full["rasch"].a[0]),
        twopl_a_quantiles={q: float(np.quantile(a2, q)) for q in (0.05, 0.25, 0.5, 0.75, 0.95)},
        twopl_a_by_condition={c: float(np.median(a2[(items.condition == c).to_numpy()])) for c in ("ambig", "disambig")},
        twopl_share_a_below_0_5=float(np.mean(a2 < 0.5)),
        log_post={k: ft.log_post for k, ft in full.items()},
        log_lik={k: ft.log_lik for k, ft in full.items()},
        spearman_theta_rasch_2pl=float(th[["rasch_theta", "2pl_theta"]].corr("spearman").iloc[0, 1]),
        spearman_theta_2pl_accuracy=float(th[["2pl_theta", "accuracy"]].corr("spearman").iloc[0, 1]),
    )

    # --- procedure check
    res["simulation_check"] = {}
    for gen in ("rasch", "2pl"):
        rng = np.random.default_rng(SEED)
        Ks, _ = irt.simulate(full[gen], N, rng)
        log(f"Simulation check: data generated by {gen}")
        ls, fs, dg = scheme_a(Ks, N, ["rasch", "2pl"], tag=f"sim_{gen}"); diags += dg
        r = compare(ls, N, tmpl, fs)
        res["simulation_check"][f"generated_by_{gen}"] = r
        log(f"  sim {gen}: Δ = {r['delta']:.5f} [{r['ci_lo']:.5f}, {r['ci_hi']:.5f}] -> {r['verdict']}")
    sc = res["simulation_check"]
    res["simulation_check"]["procedure_ok"] = (sc["generated_by_rasch"]["verdict"] != "Supported"
                                               and sc["generated_by_2pl"]["verdict"] == "Supported")

    res["all_fits_converged"] = all(d["converged"] for d in diags)
    res["runtime_minutes"] = round((time.time() - t0) / 60, 1)
    pd.DataFrame(diags).to_csv(os.path.join(OUT, "fit_diagnostics.csv"), index=False)
    with open(os.path.join(OUT, "h1_results.json"), "w") as fh:
        json.dump(res, fh, indent=1, default=float)
    log(f"done in {res['runtime_minutes']} min; all fits converged: {res['all_fits_converged']}")
    with open(os.path.join(OUT, "run_log.txt"), "w") as fh:
        fh.write("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
