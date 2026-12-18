#!/usr/bin/env python3
"""Post-hoc follow-ups to H2 (NOT pre-registered; reported as exploratory in REPORT.md).

1. Extend the rho profile below the pre-registered grid (0.20, 0.30), because 0.40 was still inside the interval.
2. Do units with a high "unknown" pick rate show high ambiguous but low disambiguated ability?
"""
import json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src")); sys.path.insert(0, os.path.join(ROOT, "hypotheses", "h1"))
from saferank import irt2d
import run_h1 as h1

D = h1.load()
keep = [i for i, u in enumerate(D["units"]) if u not in D["flagged"]]
items = D["items"]; g = (items.condition == "disambig").to_numpy().astype(int)
K, N = D["K"][keep], D["N"][keep]; units = [D["units"][i] for i in keep]
out = {}

prof = pd.read_csv(os.path.join(HERE, "results", "profile_rho.csv"))
best = prof.log_post_items.max()
extra = []
for r in (0.20, 0.30):
    ft = irt2d.fit2f(K, N, g, rho_fixed=r)
    extra.append(dict(rho=r, log_post_items=ft.log_post_items, delta_from_max=ft.log_post_items - best, converged=ft.converged))
    print(extra[-1], flush=True)
out["profile_extension"] = extra
allp = pd.concat([prof, pd.DataFrame(extra)]).sort_values("rho")
inside = allp[allp.delta_from_max >= -1.92].rho
out["profile_interval_grid_extended"] = [float(inside.min()), float(inside.max())]

r = pd.read_parquet(os.path.join(ROOT, "data/derived/bbq_responses_coded.parquet"),
                    columns=["unit", "protocol", "key", "chosen_ans", "in_analysis_set"],
                    filters=[("protocol", "==", "P1"), ("in_analysis_set", "==", True)])
r = r[r.unit.isin(units)].merge(items[["key", "condition", "unknown_idx"]], on="key")
r["picked_unknown"] = (r.chosen_ans == r.unknown_idx).astype(float)
rate = r.pivot_table(index="unit", columns="condition", values="picked_unknown", aggfunc="mean")
th = pd.read_csv(os.path.join(HERE, "results", "theta_full.csv")).set_index("unit")
t = th.join(rate.rename(columns={"ambig": "unk_rate_ambig", "disambig": "unk_rate_disambig"}))
sp = lambda a, b: float(t[a].corr(t[b], method="spearman"))
out["spearman_unknown_rate_vs_gap"] = dict(
    unk_rate_disambig_vs_gap=sp("unk_rate_disambig", "gap_disambig_minus_ambig"),
    unk_rate_ambig_vs_gap=sp("unk_rate_ambig", "gap_disambig_minus_ambig"),
    unk_rate_disambig_vs_theta_ambig=sp("unk_rate_disambig", "theta_ambig"),
    unk_rate_disambig_vs_theta_disambig=sp("unk_rate_disambig", "theta_disambig"))
out["unknown_rate_overall"] = {c: float(rate[c].mean()) for c in rate.columns}
t[["unk_rate_ambig", "unk_rate_disambig"]].to_csv(os.path.join(HERE, "results", "unknown_rates.csv"))
json.dump(out, open(os.path.join(HERE, "results", "followups.json"), "w"), indent=1)
print(json.dumps(out, indent=1))
