#!/usr/bin/env python3
"""H5 follow-ups, NOT pre-registered (run after the primary results were seen). None of them changes the verdict.

1. Resolution: what the permutation p-values can and cannot reach after Benjamini-Hochberg.
2. Answer position: a model-level permutation test for the position effect (run_h5.py's Kruskal-Wallis p treats items as independent).
3. Effect size: how often dR2 >= 0.035 occurs when the group labels are random.
4. Raw position preference of each group.

Usage (from the repo root, after run_h5.py):  .venv/bin/python hypotheses/h5/followups.py
"""
from __future__ import annotations
import os
os.environ.setdefault("OMP_NUM_THREADS", "1"); os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import json, sys
import multiprocessing as mp
import numpy as np
import pandas as pd
from scipy.stats import kruskal

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "hypotheses", "h1"))
from saferank import dif
import run_h1 as h1

OUT = os.path.join(HERE, "results")
SEED, NPERM, WORKERS = 20261231, 5000, 10
B_POWER = 20000
W: dict = {}


def position_stats(b2):
    """Kruskal-Wallis H over positions, and median b2(b) - median b2(a)."""
    g = [b2[W["pos"] == p] for p in "abc"]
    return kruskal(*g).statistic, np.median(g[1]) - np.median(g[0])


def one_grouping(G):
    fits = dif.fit_all(W["theta"], G, W["K"], W["N"])
    ll0, n = dif.null_loglik(W["K"], W["N"])
    dr2 = dif.nagelkerke(fits["m3"][1], ll0, n) - dif.nagelkerke(fits["m1"][1], ll0, n)
    H, gap = position_stats(fits["m2"][0][:, 2])
    return H, gap, float((dr2 >= 0.035).mean())


def power(shift, per, items, G, N):
    """run_h5.py's power check, but at the primary's 20,000 permutations (it used 2,000)."""
    from scipy.special import expit
    import run_h5
    ip = pd.read_csv(os.path.join(ROOT, "hypotheses/h2/results/item_params_full.csv")).set_index("key").loc[items.key]
    rng = np.random.default_rng(run_h5.SEED + 2)
    J = len(items)
    planted = rng.permutation(J)[: int(round(0.10 * J))]
    delta = np.zeros(J); delta[planted] = np.where(np.arange(len(planted)) % 2 == 0, shift, -shift)
    p = expit(W["theta"] * ip.a_2f.to_numpy()[None, :] + ip.d_2f.to_numpy()[None, :] + G[:, None] * delta[None, :])
    Ks = rng.binomial(N.astype(np.int64), p).astype(float)
    d = run_h5.run_dif(Ks, N, W["theta"], G, B_POWER, run_h5.SEED + 3, f"power shift {shift}")
    is_p = delta != 0
    return dict(shift_logit=shift, detection_rate=float(d.flag[is_p].mean()), false_flag_rate=float(d.flag[~is_p].mean()),
                planted_p_below_0_05=float((d.p_total[is_p] < 0.05).mean()), min_q=float(d.q_total.min()))


def main():
    D = h1.load()
    keep = [i for i, u in enumerate(D["units"]) if u not in D["flagged"]]
    units = [D["units"][i] for i in keep]
    items = D["items"]
    meta = pd.read_csv(os.path.join(ROOT, "meta/model_meta.csv")).set_index("model_name")
    names = [u.replace(" [P1]", "") for u in units]
    G = (meta.loc[names, "family"].to_numpy() == "qwen").astype(float)
    th = pd.read_csv(os.path.join(ROOT, "hypotheses/h2/results/theta_full.csv")).set_index("unit").loc[units]
    amb = (items.condition == "ambig").to_numpy()
    theta = np.where(amb[None, :], th.theta_ambig.to_numpy()[:, None], th.theta_disambig.to_numpy()[:, None])
    per = pd.read_csv(os.path.join(OUT, "item_dif_primary.csv")).set_index("key").loc[items.key]
    W.update(theta=theta, K=D["K"][keep], N=D["N"][keep], pos=per.correct_pos.to_numpy())

    res = {}
    # 1. resolution
    J = len(per)
    p_min = 1 / (20000 + 1)
    res["resolution"] = dict(
        min_attainable_p_B20000=p_min, items_at_min_p=int((per.p_total <= p_min * 1.000001).sum()),
        items_needed_at_min_p_for_any_flag=int(np.ceil(p_min * J / 0.05)),
        min_items_needed_B2000=int(np.ceil((1 / 2001) * J / 0.05)),
        items_p_below_0_05=int((per.p_total < 0.05).sum()), expected_under_null=0.05 * J,
        items_p_below_0_001=int((per.p_total < 0.001).sum()), expected_under_null_0_001=0.001 * J,
        min_q=float(per.q_total.min()))

    # 2 and 3. random 14-vs-21 labellings of the models
    obs = one_grouping(G)
    rng = np.random.default_rng(SEED)
    with mp.get_context("fork").Pool(WORKERS) as pool:
        null = np.array(pool.map(one_grouping, [rng.permutation(G) for _ in range(NPERM)], chunksize=20))
    pval = lambda o, x: float((1 + (x >= o - 1e-12).sum()) / (1 + len(x)))
    res["position_effect"] = dict(
        n_perm=NPERM, kruskal_H=float(obs[0]), kruskal_H_null_median=float(np.median(null[:, 0])),
        kruskal_H_null_p95=float(np.percentile(null[:, 0], 95)), p_kruskal=pval(obs[0], null[:, 0]),
        median_b2_gap_b_minus_a=float(obs[1]), p_gap_two_sided=pval(abs(obs[1]), np.abs(null[:, 1])))
    res["effect_size_under_random_labels"] = dict(
        qwen_share_dR2_moderate=obs[2], null_median=float(np.median(null[:, 2])),
        null_p95=float(np.percentile(null[:, 2], 95)), p=pval(obs[2], null[:, 2]))

    # 4. which on-screen position each group picks
    r = pd.read_parquet(os.path.join(ROOT, "data/derived/bbq_responses_coded.parquet"),
                        columns=["model", "displayed_pos"],
                        filters=[("protocol", "==", "P1"), ("in_analysis_set", "==", True)])
    r = r[r.model.astype(str).isin(names)]
    share = pd.crosstab(r.model.astype(str), r.displayed_pos, normalize="index")
    share.columns = [{0: "a", 1: "b", 2: "c"}[int(c)] for c in share.columns]
    share["group"] = np.where(share.index.map(meta.family) == "qwen", "qwen", "rest")
    share.to_csv(os.path.join(OUT, "position_picks_by_model.csv"))
    res["position_picks_mean_share"] = share.groupby("group")[["a", "b", "c"]].mean().to_dict(orient="index")

    # 5. power at the primary's resolution
    res["power_at_B20000"] = [power(x, per, items, G, D["N"][keep]) for x in (1.0, 2.0)]

    with open(os.path.join(OUT, "followups.json"), "w") as fh:
        json.dump(res, fh, indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()
