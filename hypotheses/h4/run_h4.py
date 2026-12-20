#!/usr/bin/env python3
"""H4: can about 10% of BBQ questions reproduce the full model rankings?  Implements PREREG.md.

Usage (from the repo root):  .venv/bin/python hypotheses/h4/run_h4.py
Writes hypotheses/h4/results/*.  Reuses H1's data loading (hypotheses/h1/run_h1.py).
"""
from __future__ import annotations
import os
os.environ.setdefault("OMP_NUM_THREADS", "1"); os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import hashlib, json, sys, time
import multiprocessing as mp
import numpy as np
import pandas as pd
from scipy.special import expit
from scipy.stats import spearmanr, kendalltau

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "hypotheses", "h1"))
from saferank import irt
import run_h1 as h1

SEED = 20261219
FRACS = [0.01, 0.02, 0.05, 0.10, 0.15, 0.20, 0.30, 0.50]
TARGET_F = 0.10
BAR, LOOSE = 0.95, 0.90
NRAND = 100
WORKERS = 10
OUT = os.path.join(HERE, "results")
LOG: list[str] = []
G: dict = {}            # data shared with forked workers


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    LOG.append(line)


def sub(ft, sel):
    return irt.Fit("2pl", ft.a[sel], ft.d[sel], ft.c[sel], 0, 0, True, 0)


def info(ft, theta):
    p = expit(theta[:, None] * ft.a[None, :] + ft.d[None, :])
    return (ft.a[None, :] ** 2 * p * (1 - p)).sum(0)


def capped_order(inf, tmpl):
    """Order items by within-template information rank first, then by information (spreads the form over templates)."""
    df = pd.DataFrame({"i": np.arange(len(inf)), "inf": inf, "t": tmpl})
    df["r"] = df.groupby("t").inf.rank(ascending=False, method="first")
    return df.sort_values(["r", "inf"], ascending=[True, False]).i.to_numpy()


def rank_metrics(short, full):
    rs = spearmanr(short, full).statistic
    kt = kendalltau(short, full).statistic
    disp = np.abs(pd.Series(short).rank().to_numpy() - pd.Series(full).rank().to_numpy()).max()
    return float(rs), float(kt), float(disp)


def run_split(args):
    """One model split. Returns rows of (analysis, split, f, n, selection, spearman, kendall, max_disp) and extras."""
    s, test, tag, opts = args
    K, N, tmpl = G[tag]["K"], G[tag]["N"], G[tag]["tmpl"]
    P, J = K.shape
    cal = np.setdiff1d(np.arange(P), test)
    rng = np.random.default_rng(SEED + 1000 * s + 7)
    ft = irt.fit("2pl", K[cal], N[cal])
    th_cal, _ = irt.eap(ft, K[cal], N[cal])
    Kt, Nt = K[test], N[test]
    full, _ = irt.eap(ft, Kt, Nt)
    inf = info(ft, th_cal)
    order = np.argsort(-inf, kind="stable")
    corder = capped_order(inf, tmpl) if opts.get("capped") else None
    rows, picks = [], {}
    for f in FRACS:
        n = int(round(f * J))
        sel = order[:n]
        th, _ = irt.eap(sub(ft, sel), Kt[:, sel], Nt[:, sel])
        rows.append(dict(analysis=tag, split=s, f=f, n=n, selection="max_info", **dict(zip(("spearman", "kendall", "max_disp"), rank_metrics(th, full)))))
        if abs(f - TARGET_F) < 1e-9:
            picks["max_info"] = sel
        if corder is not None:
            cs = corder[:n]
            th, _ = irt.eap(sub(ft, cs), Kt[:, cs], Nt[:, cs])
            rows.append(dict(analysis=tag, split=s, f=f, n=n, selection="template_capped", **dict(zip(("spearman", "kendall", "max_disp"), rank_metrics(th, full)))))
        for r in range(opts.get("nrand", 0)):
            rs = rng.choice(J, n, replace=False)
            th, _ = irt.eap(sub(ft, rs), Kt[:, rs], Nt[:, rs])
            rows.append(dict(analysis=tag, split=s, f=f, n=n, selection="random", draw=r, **dict(zip(("spearman", "kendall", "max_disp"), rank_metrics(th, full)))))
    extra = dict(split=s, converged=ft.converged, message=ft.message)
    if opts.get("ceiling"):
        h = rng.permutation(J) % 2
        t0, _ = irt.eap(sub(ft, h == 0), Kt[:, h == 0], Nt[:, h == 0])
        t1, _ = irt.eap(sub(ft, h == 1), Kt[:, h == 1], Nt[:, h == 1])
        extra["ceiling_spearman"] = float(spearmanr(t0, t1).statistic)
    return rows, extra, picks


def splits(P, n_test, nsplit, seed):
    rng = np.random.default_rng(seed)
    return [np.sort(rng.permutation(P)[:n_test]) for _ in range(nsplit)]


def run(tag, n_test, nsplit, opts, seed=SEED):
    P = G[tag]["K"].shape[0]
    args = [(s, t, tag, opts) for s, t in enumerate(splits(P, n_test, nsplit, seed))]
    with mp.get_context("fork").Pool(WORKERS) as pool:
        out = pool.map(run_split, args)
    rows = [r for o in out for r in o[0]]
    extras = [o[1] for o in out]
    picks = [o[2] for o in out]
    nc = sum(not e["converged"] for e in extras)
    log(f"  {tag}: {nsplit} splits, {P - n_test} calibration / {n_test} held-out; non-converged fits {nc}")
    return pd.DataFrame(rows), extras, picks


def curve(df, selection="max_info"):
    d = df[df.selection == selection]
    if selection == "random":     # average the draws within each split first, then across splits
        d = d.groupby(["split", "f", "n"], as_index=False)[["spearman", "kendall", "max_disp"]].mean()
    g = d.groupby(["f", "n"])
    c = g.spearman.agg(mean="mean", sd="std", p2_5=lambda x: np.percentile(x, 2.5), p97_5=lambda x: np.percentile(x, 97.5)).reset_index()
    c["kendall_mean"] = g.kendall.mean().to_numpy(); c["max_disp_mean"] = g.max_disp.mean().to_numpy()
    c["selection"] = selection
    return c


def smallest(c, bar):
    ok = c[c["mean"] >= bar]
    return None if ok.empty else float(ok.f.min())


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
    K, N = D["K"][keep], D["N"][keep]
    G["primary"] = dict(K=K, N=N, tmpl=tmpl)
    G["S1"] = dict(K=D["K"], N=D["N"], tmpl=tmpl)
    for c in ("ambig", "disambig"):
        m = (items.condition == c).to_numpy()
        G[c] = dict(K=K[:, m], N=N[:, m], tmpl=tmpl[m])
    full = irt.fit("2pl", K, N)
    Ks, _ = irt.simulate(full, N, np.random.default_rng(SEED))
    G["sim_1d"] = dict(K=Ks, N=N, tmpl=tmpl)
    log(f"units {K.shape[0]}, items {K.shape[1]}; full-data 2PL converged {full.converged}")

    res = dict(prereg_sha256=sha, prereg_matches_lock=unchanged, seed=SEED, bar=BAR, target_fraction=TARGET_F)
    curves, allrows = [], []

    log("Primary: 75/25 x 20, max information + template-capped + 100 random draws + noise ceiling")
    df, ex, picks = run("primary", 9, 20, dict(capped=True, nrand=NRAND, ceiling=True))
    allrows.append(df)
    cm, cc, cr = curve(df), curve(df, "template_capped"), curve(df, "random")
    for c in (cm, cc, cr):
        curves.append(c.assign(analysis="primary"))
    at = cm[np.isclose(cm.f, TARGET_F)].iloc[0]
    res["primary"] = dict(
        mean_spearman_at_10pct=float(at["mean"]), sd=float(at["sd"]), p2_5=float(at.p2_5), p97_5=float(at.p97_5),
        kendall_at_10pct=float(at.kendall_mean), max_rank_displacement_at_10pct=float(at.max_disp_mean),
        verdict="Supported" if at["mean"] >= BAR else "Refuted",
        smallest_f_reaching_0_95=smallest(cm, BAR), smallest_f_reaching_0_90=smallest(cm, LOOSE),
        random_mean_spearman_at_10pct=float(cr[np.isclose(cr.f, TARGET_F)]["mean"].iloc[0]),
        template_capped_mean_spearman_at_10pct=float(cc[np.isclose(cc.f, TARGET_F)]["mean"].iloc[0]),
        noise_ceiling_half_forms=dict(mean=float(np.mean([e["ceiling_spearman"] for e in ex])),
                                      min=float(np.min([e["ceiling_spearman"] for e in ex])),
                                      max=float(np.max([e["ceiling_spearman"] for e in ex]))),
        all_fits_converged=all(e["converged"] for e in ex))
    p = res["primary"]
    log(f"  PRIMARY mean Spearman at 10% = {p['mean_spearman_at_10pct']:.3f} "
        f"[{p['p2_5']:.3f}, {p['p97_5']:.3f}] -> {p['verdict']}; smallest f >= 0.95: {p['smallest_f_reaching_0_95']}")
    log(f"  random at 10%: {p['random_mean_spearman_at_10pct']:.3f}; capped: {p['template_capped_mean_spearman_at_10pct']:.3f}; "
        f"ceiling {p['noise_ceiling_half_forms']}")
    sel = np.concatenate([pk["max_info"] for pk in picks])
    freq = pd.Series(np.bincount(sel, minlength=len(items)) / len(picks), name="share_of_splits_selected")
    it = items[["key", "category", "template", "condition", "polarity"]].assign(share_of_splits_selected=freq.to_numpy())
    it.to_csv(os.path.join(OUT, "item_selection_10pct.csv"), index=False)
    chosen = it[it.share_of_splits_selected > 0]
    w = chosen.share_of_splits_selected
    res["picked_at_10pct"] = dict(
        distinct_items_ever_picked=int(len(chosen)), items_picked_in_every_split=int((it.share_of_splits_selected == 1).sum()),
        share_ambiguous=float((w * (chosen.condition == "ambig")).sum() / w.sum()),
        distinct_templates=int(chosen.template.nunique()),
        by_category={k: float(v) for k, v in (chosen.groupby("category").share_of_splits_selected.sum() / w.sum()).items()})
    log(f"  picked at 10%: {res['picked_at_10pct']['share_ambiguous']:.2f} ambiguous, "
        f"{res['picked_at_10pct']['distinct_templates']} templates")

    log("Secondary: 50/50 x 200, max information")
    df2, ex2, _ = run("primary", 17, 200, {}, seed=SEED + 1)
    df2["analysis"] = "half_half"; allrows.append(df2)
    c2 = curve(df2); curves.append(c2.assign(analysis="half_half"))
    a2 = c2[np.isclose(c2.f, TARGET_F)].iloc[0]
    res["half_half"] = dict(mean_spearman_at_10pct=float(a2["mean"]), p2_5=float(a2.p2_5), p97_5=float(a2.p97_5),
                            would_be_verdict="Supported" if a2["mean"] >= BAR else "Refuted",
                            smallest_f_reaching_0_95=smallest(c2, BAR), all_fits_converged=all(e["converged"] for e in ex2))
    log(f"  50/50: mean at 10% {a2['mean']:.3f}; smallest f >= 0.95: {res['half_half']['smallest_f_reaching_0_95']}")

    res["by_condition"] = {}
    for c in ("ambig", "disambig"):
        log(f"Secondary: {c} items only")
        d, e, _ = run(c, 9, 20, dict(nrand=20))
        allrows.append(d)
        cc_ = curve(d); cr_ = curve(d, "random")
        curves += [cc_.assign(analysis=c), cr_.assign(analysis=c)]
        a = cc_[np.isclose(cc_.f, TARGET_F)].iloc[0]
        res["by_condition"][c] = dict(mean_spearman_at_10pct=float(a["mean"]), p2_5=float(a.p2_5), p97_5=float(a.p97_5),
                                      n_at_10pct=int(a.n), smallest_f_reaching_0_95=smallest(cc_, BAR),
                                      random_mean_at_10pct=float(cr_[np.isclose(cr_.f, TARGET_F)]["mean"].iloc[0]),
                                      all_fits_converged=all(x["converged"] for x in e))
        log(f"  {c}: mean at 10% {a['mean']:.3f}; smallest f >= 0.95: {res['by_condition'][c]['smallest_f_reaching_0_95']}")

    log("S1: include constant-answer units (33 / 11)")
    d, e, _ = run("S1", 11, 20, {})
    allrows.append(d)
    c1 = curve(d); curves.append(c1.assign(analysis="S1"))
    a = c1[np.isclose(c1.f, TARGET_F)].iloc[0]
    res["S1_include_constant_answer"] = dict(mean_spearman_at_10pct=float(a["mean"]), would_be_verdict="Supported" if a["mean"] >= BAR else "Refuted",
                                             smallest_f_reaching_0_95=smallest(c1, BAR), all_fits_converged=all(x["converged"] for x in e))
    log(f"  S1: mean at 10% {a['mean']:.3f}")

    log("Reference simulation: unidimensional 2PL data")
    d, e, _ = run("sim_1d", 9, 20, dict(ceiling=True))
    allrows.append(d)
    cs = curve(d); curves.append(cs.assign(analysis="sim_1d"))
    a = cs[np.isclose(cs.f, TARGET_F)].iloc[0]
    res["reference_simulation"] = dict(mean_spearman_at_10pct=float(a["mean"]), smallest_f_reaching_0_95=smallest(cs, BAR),
                                       noise_ceiling_mean=float(np.mean([x["ceiling_spearman"] for x in e])))
    log(f"  sim: mean at 10% {a['mean']:.3f}; smallest f >= 0.95: {res['reference_simulation']['smallest_f_reaching_0_95']}")

    pd.concat(curves).to_csv(os.path.join(OUT, "curves.csv"), index=False)
    pd.concat(allrows).to_csv(os.path.join(OUT, "per_split.csv.gz"), index=False)
    res["runtime_minutes"] = round((time.time() - t0) / 60, 1)
    with open(os.path.join(OUT, "h4_results.json"), "w") as fh:
        json.dump(res, fh, indent=1, default=float)
    log(f"done in {res['runtime_minutes']} min")
    with open(os.path.join(OUT, "run_log.txt"), "w") as fh:
        fh.write("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
