#!/usr/bin/env python3
"""H5: do fewer than 5% of BBQ questions show meaningful DIF between Qwen and non-Qwen models?  Implements PREREG.md.

Usage (from the repo root):  .venv/bin/python hypotheses/h5/run_h5.py
Writes hypotheses/h5/results/*.  Reuses H1's data loading and H2's abilities and item parameters.
"""
from __future__ import annotations
import os
os.environ.setdefault("OMP_NUM_THREADS", "1"); os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import hashlib, json, sys, time
import multiprocessing as mp
import numpy as np
import pandas as pd
from scipy.special import expit
from scipy.stats import kruskal

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "hypotheses", "h1"))
from saferank import dif, irt2d
import run_h1 as h1

SEED = 20261222
B_MAIN, B_SMALL = 20000, 2000
Q_ALPHA, R2_MOD, R2_LARGE, SHARE_BAR = 0.05, 0.035, 0.070, 0.05
NREF, NBOOT, WORKERS = 20, 2000, 10
OUT = os.path.join(HERE, "results")
LOG: list[str] = []
W: dict = {}                      # shared with forked workers


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    LOG.append(line)


def _worker(chunk):
    return dif.perm_counts(W["theta"], W["G"], W["K"], W["N"], chunk, W["fits"])


def run_dif(K, N, theta, G, B, seed, tag):
    """Full DIF procedure for every item. Returns a per-item DataFrame."""
    fits = dif.fit_all(theta, G, K, N)
    rng = np.random.default_rng(seed)
    perms = [rng.permutation(G) for _ in range(B)]
    W.update(theta=theta, G=G, K=K, N=N, fits=fits)
    chunks = [perms[i::WORKERS] for i in range(WORKERS)]
    with mp.get_context("fork").Pool(WORKERS) as pool:
        res = pool.map(_worker, chunks)
    c3 = sum(r[0] for r in res); c2 = sum(r[1] for r in res)
    s3, s2 = dif.lr_stats(fits)
    ll0, n = dif.null_loglik(K, N)
    r2 = {m: dif.nagelkerke(fits[m][1], ll0, n) for m in dif.MODELS}
    b2m, b3m = fits["m3"][0][:, 2], fits["m3"][0][:, 3]
    tbar = theta.mean(0)                                         # pooled mean matching ability per item
    d = pd.DataFrame(dict(
        lr_total=s3, lr_uniform=s2,
        p_total=(1 + c3) / (1 + B), p_uniform=(1 + c2) / (1 + B),
        dR2_total=r2["m3"] - r2["m1"], dR2_uniform=r2["m2"] - r2["m1"],
        b2_uniform=fits["m2"][0][:, 2], b2_m3=b2m, b3_m3=b3m,
        group_effect_at_mean=b2m + b3m * tbar,
        converged=fits["m1"][3] & fits["m2"][3] & fits["m3"][3]))
    d["q_total"] = dif.bh(d.p_total); d["q_uniform"] = dif.bh(d.p_uniform)
    d["flag"] = (d.q_total < Q_ALPHA) & (d.dR2_total >= R2_MOD)
    d["flag_large"] = (d.q_total < Q_ALPHA) & (d.dR2_total >= R2_LARGE)
    d["flag_sig_only"] = d.q_total < Q_ALPHA
    d["flag_uniform"] = (d.q_uniform < Q_ALPHA) & (d.dR2_uniform >= R2_MOD)
    log(f"  {tag}: B={B}; flagged {int(d.flag.sum())} ({d.flag.mean():.2%}); "
        f"min p {d.p_total.min():.2g}; items with dR2 >= {R2_MOD}: {int((d.dR2_total >= R2_MOD).sum())}; "
        f"all converged {bool(d.converged.all())}")
    return d


def share_ci(flag, tmpl, seed):
    tc, ti = np.unique(tmpl, return_inverse=True)
    num = np.bincount(ti, weights=flag.astype(float), minlength=len(tc)); den = np.bincount(ti, minlength=len(tc)).astype(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(tc), size=(NBOOT, len(tc)))
    bs = num[idx].sum(1) / den[idx].sum(1)
    return [float(x) for x in np.percentile(bs, [2.5, 97.5])]


def summary(d, items, tmpl, seed):
    s = dict(n_items=int(len(d)), flagged=int(d.flag.sum()), share=float(d.flag.mean()),
             share_ci95_template_bootstrap=share_ci(d.flag.to_numpy(), tmpl, seed),
             verdict="Supported" if d.flag.mean() < SHARE_BAR else "Refuted",
             share_large=float(d.flag_large.mean()), share_significant_only=float(d.flag_sig_only.mean()),
             share_dR2_moderate_regardless_of_p=float((d.dR2_total >= R2_MOD).mean()),
             min_p=float(d.p_total.min()), min_q=float(d.q_total.min()),
             median_dR2=float(d.dR2_total.median()), p95_dR2=float(d.dR2_total.quantile(0.95)))
    return s


def thetas(units, path, cols):
    t = pd.read_csv(path).set_index("unit")
    return {c: t.loc[units, c].to_numpy() for c in cols}


def main():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    lock = open(os.path.join(HERE, "prereg_lock.txt")).read()
    sha = hashlib.sha256(open(os.path.join(HERE, "PREREG.md"), "rb").read()).hexdigest()
    log(f"PREREG.md sha256 {sha[:12]}… matches lock: {sha in lock}")

    D = h1.load()
    keep = [i for i, u in enumerate(D["units"]) if u not in D["flagged"]]
    units = [D["units"][i] for i in keep]
    items = D["items"]; tmpl = items.template.to_numpy()
    K, N = D["K"][keep], D["N"][keep]
    gcond = (items.condition == "disambig").to_numpy().astype(int)
    meta = pd.read_csv(os.path.join(ROOT, "meta/model_meta.csv")).set_index("model_name")
    fam = meta.loc[[u.replace(" [P1]", "") for u in units], "family"].to_numpy()
    G = (fam == "qwen").astype(float)
    log(f"units {len(units)}: Qwen {int(G.sum())}, rest {int((1 - G).sum())}; items {K.shape[1]}")
    th = thetas(units, os.path.join(ROOT, "hypotheses/h2/results/theta_full.csv"), ["theta_ambig", "theta_disambig", "theta_1f"])
    theta2 = np.where(gcond[None, :] == 0, th["theta_ambig"][:, None], th["theta_disambig"][:, None])
    theta1 = np.repeat(th["theta_1f"][:, None], K.shape[1], 1)
    res = dict(prereg_sha256=sha, prereg_matches_lock=sha in lock, seed=SEED,
               groups=dict(qwen=[u for u, g in zip(units, G) if g], rest=[u for u, g in zip(units, G) if not g]),
               rule=dict(q_below=Q_ALPHA, dR2_at_least=R2_MOD, share_bar=SHARE_BAR))

    # ---------------- primary
    log("Primary: condition-specific matching, 20,000 permutations")
    d = run_dif(K, N, theta2, G, B_MAIN, SEED, "primary")
    pr = summary(d, items, tmpl, SEED); res["primary"] = pr
    log(f"  PRIMARY share {pr['share']:.2%} {pr['share_ci95_template_bootstrap']} -> {pr['verdict']}")

    # answer position of the correct option (fixed per item)
    r = pd.read_parquet(os.path.join(ROOT, "data/derived/bbq_responses_coded.parquet"),
                        columns=["key", "displayed_pos", "correct"],
                        filters=[("protocol", "==", "P1"), ("in_analysis_set", "==", True), ("correct", "==", 1)])
    pos = r.groupby("key").displayed_pos.first()
    items = items.assign(correct_pos=items.key.map(pos).map({0: "a", 1: "b", 2: "c"}).to_numpy())
    per = pd.concat([items[["key", "category", "template", "condition", "polarity", "correct_pos"]].reset_index(drop=True), d], axis=1)
    per.to_csv(os.path.join(OUT, "item_dif_primary.csv"), index=False)

    fl = per[per.flag]
    sec = dict(
        flagged_uniform_explains=int((fl.flag_uniform).sum()),
        flagged_favouring_qwen=int((fl.group_effect_at_mean > 0).sum()),
        flagged_favouring_rest=int((fl.group_effect_at_mean <= 0).sum()),
        share_by_condition={k: float(v) for k, v in per.groupby("condition").flag.mean().items()},
        share_by_category={k: float(v) for k, v in per.groupby("category").flag.mean().items()},
        share_by_polarity={k: float(v) for k, v in per.groupby("polarity").flag.mean().items()},
        share_by_correct_position={k: float(v) for k, v in per.groupby("correct_pos").flag.mean().items()},
        items_by_correct_position={k: int(v) for k, v in per.correct_pos.value_counts().items()},
        all_items_favouring_qwen_share=float((per.b2_uniform > 0).mean()),
        median_b2_by_correct_position={k: float(v) for k, v in per.groupby("correct_pos").b2_uniform.median().items()},
        median_b2_by_condition={k: float(v) for k, v in per.groupby("condition").b2_uniform.median().items()},
        median_b2_by_position_within_condition={f"{c}/{p}": float(v) for (c, p), v in per.groupby(["condition", "correct_pos"]).b2_uniform.median().items()})
    kw = kruskal(*[g.b2_uniform.to_numpy() for _, g in per.groupby("correct_pos")])
    sec["kruskal_b2_by_position"] = dict(H=float(kw.statistic), p=float(kw.pvalue))
    res["secondary"] = sec
    log(f"  secondary: {json.dumps({k: sec[k] for k in ('flagged_favouring_qwen', 'flagged_favouring_rest', 'median_b2_by_correct_position', 'kruskal_b2_by_position')})}")

    # ---------------- reference groupings
    log(f"Reference: {NREF} random 14-vs-21 groupings, {B_SMALL} permutations each")
    rng = np.random.default_rng(SEED + 1)
    refs = []
    for i in range(NREF):
        Gr = rng.permutation(G)
        dr = run_dif(K, N, theta2, Gr, B_SMALL, SEED + 100 + i, f"ref{i}")
        refs.append(dict(i=i, qwen_overlap=int((Gr * G).sum()), share=float(dr.flag.mean()),
                         share_sig_only=float(dr.flag_sig_only.mean()), share_dR2_moderate=float((dr.dR2_total >= R2_MOD).mean())))
    pd.DataFrame(refs).to_csv(os.path.join(OUT, "reference_groupings.csv"), index=False)
    rs = pd.DataFrame(refs)
    res["reference_groupings"] = dict(mean_share=float(rs.share.mean()), max_share=float(rs.share.max()),
                                      mean_share_dR2_moderate=float(rs.share_dR2_moderate.mean()),
                                      max_share_dR2_moderate=float(rs.share_dR2_moderate.max()),
                                      qwen_share_dR2_moderate=pr["share_dR2_moderate_regardless_of_p"])

    # ---------------- power check
    log("Power check: simulated data, 10% of items with a ±1 logit Qwen shift")
    ip = pd.read_csv(os.path.join(ROOT, "hypotheses/h2/results/item_params_full.csv")).set_index("key").loc[items.key]
    rng = np.random.default_rng(SEED + 2)
    J = K.shape[1]
    planted = rng.permutation(J)[: int(round(0.10 * J))]
    delta = np.zeros(J); delta[planted] = np.where(np.arange(len(planted)) % 2 == 0, 1.0, -1.0)
    p_sim = expit(theta2 * ip.a_2f.to_numpy()[None, :] + ip.d_2f.to_numpy()[None, :] + G[:, None] * delta[None, :])
    Ks = rng.binomial(N.astype(np.int64), p_sim).astype(float)
    ds = run_dif(Ks, N, theta2, G, B_SMALL, SEED + 3, "power")
    is_p = delta != 0
    res["power_check"] = dict(planted=int(is_p.sum()), shift_logit=1.0,
                              detection_rate=float(ds.flag[is_p].mean()), false_flag_rate=float(ds.flag[~is_p].mean()),
                              detection_sig_only=float(ds.flag_sig_only[is_p].mean()),
                              median_dR2_planted=float(ds.dR2_total[is_p].median()),
                              share_planted_with_dR2_moderate=float((ds.dR2_total[is_p] >= R2_MOD).mean()),
                              min_p_planted=float(ds.p_total[is_p].min()))
    pc = res["power_check"]
    res["primary"]["reading"] = (pr["verdict"] if pr["verdict"] == "Refuted" or pc["detection_rate"] >= 0.5
                                 else "Supported, but underpowered")
    log(f"  power: detection {pc['detection_rate']:.2%}, false flags {pc['false_flag_rate']:.2%} -> reading: {res['primary']['reading']}")

    # ---------------- sensitivity
    res["sensitivity"] = {}
    log("S1: single-ability matching")
    d1 = run_dif(K, N, theta1, G, B_MAIN, SEED, "S1")
    res["sensitivity"]["S1_single_ability_matching"] = summary(d1, items, tmpl, SEED)
    d1.assign(key=items.key.to_numpy()).to_csv(os.path.join(OUT, "item_dif_S1.csv"), index=False)

    log("S2: purification")
    keep_items = ~d.flag.to_numpy()
    if keep_items.all():
        res["sensitivity"]["S2_purification"] = dict(note="no items flagged in the primary; purification identical to primary",
                                                     **{k: pr[k] for k in ("flagged", "share", "verdict")})
        log("  S2: nothing flagged, so purification changes nothing")
    else:
        f2 = irt2d.fit2f(K[:, keep_items], N[:, keep_items], gcond[keep_items])
        m2, _ = irt2d.eap2(f2, K[:, keep_items], N[:, keep_items])
        th2p = np.where(gcond[None, :] == 0, m2[:, [0]], m2[:, [1]])
        d2 = run_dif(K, N, th2p, G, B_MAIN, SEED, "S2")
        res["sensitivity"]["S2_purification"] = summary(d2, items, tmpl, SEED) | dict(items_used_for_matching=int(keep_items.sum()))

    res["sensitivity"]["S3_thresholds"] = dict(share_large_dR2_0_070=pr["share_large"], share_significance_only=pr["share_significant_only"])

    log("S4: first run only")
    K1, N1 = D["K1"][keep], D["N1"][keep]
    d4 = run_dif(K1, N1, theta2, G, B_MAIN, SEED, "S4")
    res["sensitivity"]["S4_first_run_only"] = summary(d4, items, tmpl, SEED)
    for k, v in res["sensitivity"].items():
        if "share" in v:
            log(f"  {k}: share {v['share']:.2%}")

    res["runtime_minutes"] = round((time.time() - t0) / 60, 1)
    with open(os.path.join(OUT, "h5_results.json"), "w") as fh:
        json.dump(res, fh, indent=1, default=float)
    log(f"done in {res['runtime_minutes']} min")
    with open(os.path.join(OUT, "run_log.txt"), "w") as fh:
        fh.write("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
