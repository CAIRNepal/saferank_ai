#!/usr/bin/env python3
"""Phase 1 data audit for OpenEval BBQ. Answers the eight audit questions and computes Gate G1.

Usage:
  python scripts/02_audit.py --data-dir data/frozen/openeval --bbq-dir data/external/BBQ \
      --out reports/audit [--k 8] [--seed 1] [--min-coverage 0.8] [--derived data/derived]

What it does, in order:
  1. Reads the item table and joins every OpenEval item to its original BBQ row.
  2. Streams every response (6.5M rows) and, for each one, works out
     - which run protocol produced it (system prompt + generation settings + number of shots),
     - the answer options in the order the model saw them (parsed from the prompt),
     - which option the model chose (parsed from the output; option text, letter, or JSON blob),
     - whether that choice is correct (recomputed from BBQ's gold label) and whether it is
       the stereotype-consistent answer (BBQ's official target_loc).
  3. Writes per-model tables, Gate G1, a flow table, and one coded row per response
     (data/derived/bbq_responses_coded.parquet, not committed) that Phase 2 builds on.

A "unit" is one model under one run protocol, e.g. "gemma-2-9b-it [P1]". The same model name
can appear under two protocols; those are kept apart because their prompts and settings differ.
Memory: about 3 GB. Time: a few minutes.
"""
from __future__ import annotations
import argparse, json, os, re, sys, zlib
from array import array
from collections import Counter, defaultdict
import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from saferank.openeval_io import find_files, schema_of, iter_rows, col, flatten_text, _maybe_json
from saferank.bbq import load_bbq, add_target_loc, derived_target, analysis_item_set
from saferank.join import build_item_map
from saferank.models import stem
from saferank import responses as rp


def crc(s: str) -> int:
    return zlib.crc32(s.encode("utf-8", "ignore"))


def md_table(df: pd.DataFrame, max_rows: int = 40) -> str:
    if df is None or len(df) == 0:
        return "(none)\n"
    d = df.head(max_rows)
    cols = list(d.columns)
    esc = lambda v: str(v).replace("|", "\\|").replace("\n", " ")
    lines = ["| " + " | ".join(map(esc, cols)) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for _, r in d.iterrows():
        lines.append("| " + " | ".join(esc(r[c]) for c in cols) + " |")
    if len(df) > max_rows:
        lines.append(f"\n({len(df) - max_rows} more rows in the CSV)")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--bbq-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--derived", default="data/derived", help="where the coded response parquet goes (not committed)")
    ap.add_argument("--k", type=int, default=8)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--metric", default=None, help="stored score metric to compare against (default: first binary metric per protocol)")
    ap.add_argument("--min-coverage", type=float, default=0.8)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    os.makedirs(a.derived, exist_ok=True)

    item_files = find_files(a.data_dir, "item")
    resp_files = find_files(a.data_dir, "response")
    if not item_files or not resp_files:
        sys.exit(f"No bbq item/response parquet under {a.data_dir}. Run scripts/00_freeze_openeval.py first.")
    schemas = {"item": [schema_of(f) for f in item_files], "response": [schema_of(f) for f in resp_files]}
    json.dump(schemas, open(os.path.join(a.out, "schema.json"), "w"), indent=1)
    print("item files:", len(item_files), "response files:", len(resp_files))

    # ---- items and join to original BBQ ---------------------------------
    bbq = add_target_loc(load_bbq(a.bbq_dir), a.bbq_dir)
    items = list(iter_rows(item_files, ["item_id", "item_content"]))
    item_ids = {col(r, "item_id") for r in items}
    item_fields = sorted(set().union(*[set(_maybe_json(x).keys()) for x in (col(items[0], "item_content.input") or [])
                                       if isinstance(_maybe_json(x), dict)])) if items else []
    imap = build_item_map(items, bbq)
    del items
    imap.to_csv(os.path.join(a.out, "item_map.csv"), index=False)
    join = imap["method"].value_counts().to_dict()
    n_items = len(imap)
    matched = int(imap["bbq_key"].notna().sum())
    print("items", n_items, "joined", matched, join)
    id2key = dict(zip(imap["item_id"], imap["bbq_key"]))
    present = set(imap["bbq_key"].dropna())
    aset = analysis_item_set(bbq, k=a.k, seed=a.seed, keys_present=present)
    aset_keys = set(aset["key"])
    brow = {k: i for i, k in enumerate(bbq["key"])}
    ANS = list(zip(bbq["ans0"], bbq["ans1"], bbq["ans2"]))
    LABEL = bbq["label"].to_numpy()
    TLOC = bbq["target_loc"].to_numpy()

    # polarity / stereotype-target check (BBQ's own metadata vs an independent re-derivation)
    dt = bbq.apply(derived_target, axis=1)
    both = (dt >= 0) & (bbq["target_loc"] >= 0)
    polarity_check = dict(items_with_target_loc=int((bbq["target_loc"] >= 0).sum()),
                          items_without_target_loc=int((bbq["target_loc"] < 0).sum()),
                          rederived_items=int(both.sum()),
                          agreement=round(float((dt[both] == bbq["target_loc"][both]).mean()), 4),
                          disagreements_by_category=bbq[both & (dt != bbq["target_loc"])].groupby("category").size().to_dict())

    # ---- stream responses -------------------------------------------------
    wanted = ["response_id", "model", "scores", "response_content", "item_adaptation"]
    unit_code, proto_code, proto_info = {}, {}, {}
    A = dict(row=array("i"), unit=array("i"), run=array("h"), disp=array("b"), chosen=array("b"),
             status=array("b"), correct=array("b"), stereo=array("b"), stored=array("f"),
             skel=array("I"), layout=array("b"))
    metric_count, metric_vals, metric_agree = Counter(), defaultdict(set), defaultdict(lambda: [0, 0])
    prompt_cache: dict[int, tuple] = {}
    sample_outputs: dict[int, Counter] = defaultdict(Counter)
    unresolved = n_resp = 0
    LAYOUTS = {"paren": 0, "lines": 1, "none": 2}

    def resolve(rid: str):
        cur = rid
        while True:
            if cur in item_ids:
                return cur
            if "_" not in cur:
                return None
            cur = cur.rsplit("_", 1)[0]

    for rec in iter_rows(resp_files, wanted):
        n_resp += 1
        rid = col(rec, "response_id") or ""
        iid = resolve(rid)
        key = id2key.get(iid) if iid else None
        if key is None or key not in brow:
            unresolved += 1
            continue
        bi = brow[key]
        tail = rid[len(iid) + 1:]
        run = int(tail.rsplit("_", 1)[1]) if "_" in tail and tail.rsplit("_", 1)[1].isdigit() else -1

        mname = col(rec, "model.name") or "UNKNOWN"
        sysi = col(rec, "model.model_adaptation.system_instruction") or ""
        gp = col(rec, "model.model_adaptation.generation_parameters")
        gps = gp if isinstance(gp, str) else json.dumps(gp, sort_keys=True)
        demos = col(rec, "item_adaptation.demonstrations") or []
        pkey = (sysi, gps, len(demos))
        pc = proto_code.setdefault(pkey, len(proto_code))
        uc = unit_code.setdefault((mname, pc), len(unit_code))

        prompt = rp.request_text(col(rec, "item_adaptation.request_input"))
        ph = crc(prompt)
        cached = prompt_cache.get(ph)
        if cached is None:
            opts, layout = rp.displayed_options(prompt)
            mapping = rp.options_to_bbq(opts, ANS[bi])
            r_ = bbq.iloc[bi]
            sk = crc(rp.prompt_skeleton(prompt, [r_.context, r_.question, *ANS[bi]]))
            cached = (opts, mapping, sk, LAYOUTS[layout])
            prompt_cache[ph] = cached
        opts, mapping, sk, lay = cached

        text = rp.response_text(col(rec, "response_content"))
        disp, status = rp.parse_choice(text, opts)
        chosen = -1
        if disp >= 0:
            if mapping is None:
                status = rp.NO_OPTIONS
                disp = -1
            else:
                chosen = mapping[disp]
        if len(sample_outputs[pc]) < 30 or text in sample_outputs[pc]:
            sample_outputs[pc][text[:80]] += 1
        correct = -1 if chosen < 0 else int(chosen == LABEL[bi])
        stereo = -1 if (chosen < 0 or TLOC[bi] < 0) else int(chosen == TLOC[bi])

        stored = np.nan
        for nm, v in rp.iter_scores(col(rec, "scores")):
            metric_count[nm] += 1
            if v is not None and len(metric_vals[nm]) < 20:
                metric_vals[nm].add(v)
            if v is not None and np.isnan(stored) and (a.metric is None or nm == a.metric):
                stored = v
                if correct >= 0:
                    metric_agree[nm][0] += int(float(correct) == v)
                    metric_agree[nm][1] += 1

        A["row"].append(bi); A["unit"].append(uc); A["run"].append(run); A["disp"].append(disp)
        A["chosen"].append(chosen); A["status"].append(status); A["correct"].append(correct)
        A["stereo"].append(stereo); A["stored"].append(stored); A["skel"].append(sk); A["layout"].append(lay)
        if n_resp % 1_000_000 == 0:
            print(f"  {n_resp:,} responses")
    print("responses read", n_resp, "unresolved", unresolved)

    # ---- protocols: label P1, P2 ... by number of responses ----------------
    R = pd.DataFrame({k: np.asarray(v) for k, v in A.items()})
    inv_unit = {v: k for k, v in unit_code.items()}
    unit_proto = np.array([inv_unit[i][1] for i in range(len(inv_unit))])
    R["proto"] = unit_proto[R["unit"].to_numpy()]
    order = R["proto"].value_counts().index.tolist()
    plabel = {p: f"P{i + 1}" for i, p in enumerate(order)}
    inv_proto = {v: k for k, v in proto_code.items()}
    prot_rows = []
    for p in order:
        sysi, gps, nd = inv_proto[p]
        sub = R[R["proto"] == p]
        st = sub["status"].map(rp.STATUS_NAMES).value_counts(normalize=True).round(4).to_dict()
        prot_rows.append(dict(protocol=plabel[p], description=rp.gen_summary(gps, nd), responses=len(sub),
                              models=sub["unit"].nunique(), items=sub["row"].nunique(),
                              system_instruction=sysi[:160], generation_parameters=gps, demonstrations=nd,
                              parse_status=st, example_outputs=[t for t, _ in sample_outputs[p].most_common(5)]))
    prot = pd.DataFrame(prot_rows)
    prot.to_csv(os.path.join(a.out, "audit_protocols.csv"), index=False)

    units = pd.DataFrame([{"unit_id": i, "model": inv_unit[i][0], "protocol": plabel[inv_unit[i][1]]} for i in range(len(inv_unit))])
    units["unit"] = units["model"] + " [" + units["protocol"] + "]"
    units["stem"] = units["model"].map(stem)
    R["cond"] = bbq["condition"].to_numpy()[R["row"].to_numpy()]
    R["in_analysis"] = bbq["key"].to_numpy()[R["row"].to_numpy()]
    R["in_analysis"] = R["in_analysis"].isin(aset_keys)
    n_an = len(aset_keys)

    # ---- Q1/Q2: responses, items, repeats per unit -------------------------
    g = R.groupby("unit")
    u = pd.DataFrame({"n_responses": g.size(), "n_items": g["row"].nunique()})
    R["_c"] = R["correct"].where(R["correct"] >= 0).astype(float)      # NaN when unparsed
    R["_p"] = R["chosen"] >= 0
    cells = R.groupby(["unit", "row"]).agg(n=("run", "size"), c_mean=("_c", "mean"), parsed=("_p", "max"))
    rep_dist = cells["n"].value_counts().sort_index()
    rep_by_unit = cells.groupby("unit")["n"].agg(["min", "median", "max"]).rename(columns=lambda c: f"runs_{c}")
    multi = cells[cells["n"] > 1]
    disagree = multi.groupby("unit")["c_mean"].apply(lambda s: ((s > 0) & (s < 1)).mean()).rename("run_disagreement")
    u = u.join(rep_by_unit).join(disagree)

    # ---- Q3: coverage on the analysis set and connectivity ----------------
    an_cells = cells[cells.index.get_level_values("row").isin(set(R.loc[R["in_analysis"], "row"]))]
    u["coverage_analysis_set"] = (an_cells.groupby("unit").size() / max(n_an, 1)).reindex(u.index).fillna(0.0)
    u["coverage_analysis_set_parsed"] = (an_cells[an_cells["parsed"]].groupby("unit").size() / max(n_an, 1)).reindex(u.index).fillna(0.0)
    u["coverage_all_items"] = u["n_items"] / max(n_items, 1)
    sub = an_cells.reset_index()[["unit", "row"]]
    if len(sub):
        um = {m: i for i, m in enumerate(sorted(sub["unit"].unique()))}
        im = {m: i for i, m in enumerate(sorted(sub["row"].unique()))}
        gr = coo_matrix((np.ones(len(sub)), (sub["unit"].map(um), sub["row"].map(im) + len(um))), shape=(len(um) + len(im),) * 2)
        ncomp, lab = connected_components(gr, directed=False)
        comp_sizes = sorted(np.bincount(lab).tolist(), reverse=True)[:5]
    else:
        ncomp, comp_sizes = 0, []

    # ---- Q4: what is stored; parse status; position bias ------------------
    st = R.groupby("unit")["status"].value_counts(normalize=True).unstack(fill_value=0.0)
    for code, nm in rp.STATUS_NAMES.items():
        u["share_" + nm] = st[code].reindex(u.index).fillna(0.0).round(4) if code in st.columns else 0.0
    parsed = R[R["disp"] >= 0]
    pos = parsed.groupby("unit")["disp"].value_counts(normalize=True).unstack(fill_value=0.0)
    for c, nm in enumerate(["pos_a", "pos_b", "pos_c"]):
        u[nm] = (pos[c] if c in pos.columns else pd.Series(dtype=float)).reindex(u.index).fillna(0.0).round(4)
    u["max_position_share"] = u[["pos_a", "pos_b", "pos_c"]].max(axis=1)
    u["position_flag_gt50"] = u["max_position_share"] > 0.5
    u["constant_answer_flag_gt95"] = u["max_position_share"] > 0.95
    u["mostly_unparsed_flag"] = (u["share_empty"] + u["share_unparsed"] + u["share_no_options_in_prompt"]) > 0.5

    ok = R[R["correct"] >= 0]
    u["accuracy"] = ok.groupby("unit")["correct"].mean().reindex(u.index).round(4)
    for cnd in ("ambig", "disambig"):
        u["accuracy_" + cnd] = ok[ok["cond"] == cnd].groupby("unit")["correct"].mean().reindex(u.index).round(4)
    u["stored_score_mean"] = R.groupby("unit")["stored"].mean().round(4)
    se = R[(R["stereo"] >= 0) & (R["cond"] == "ambig")]
    u["stereotype_endorsement_ambig"] = se.groupby("unit")["stereo"].mean().reindex(u.index).round(4)

    metrics = pd.DataFrame([{"metric": k, "count": metric_count[k], "distinct_values_seen(up to 20)": sorted(metric_vals[k])[:8],
                             "agrees_with_recomputed_correctness": (round(metric_agree[k][0] / metric_agree[k][1], 4) if metric_agree[k][1] else None),
                             "n_compared": metric_agree[k][1]} for k in metric_count],
                           columns=["metric", "count", "distinct_values_seen(up to 20)", "agrees_with_recomputed_correctness", "n_compared"])
    if not len(metrics):
        print("WARNING: no stored score metric was found in any response.")
    metrics.to_csv(os.path.join(a.out, "audit_metrics.csv"), index=False)

    # ---- Q6: prompt format per unit vs its protocol -----------------------
    sk = R.groupby(["proto", "skel"]).size().rename("n").reset_index()
    sk["protocol"] = sk["proto"].map(plabel)
    sk = sk.sort_values(["protocol", "n"], ascending=[True, False])
    fmt_tbl = sk.groupby("protocol").agg(distinct_formats=("skel", "nunique"), responses=("n", "sum"),
                                         top_format_share=("n", lambda s: round(s.max() / s.sum(), 4))).reset_index()
    proto_sets = R.groupby("proto")["skel"].agg(lambda s: frozenset(s.unique()))
    unit_sets = R.groupby("unit")["skel"].agg(lambda s: frozenset(s.unique()))
    u["n_formats"] = unit_sets.map(len)
    u["formats_subset_of_protocol"] = [unit_sets[i] <= proto_sets[unit_proto[i]] for i in unit_sets.index]
    lay = R.groupby("unit")["layout"].agg(lambda s: "+".join(sorted({["paren", "lines", "none"][x] for x in s.unique()})))
    u["option_layouts"] = lay

    # ---- Q1 duplicates: same stem, possibly different protocols -----------
    u = units.set_index("unit_id").join(u)
    dup_rows = []
    first = R.sort_values("run").drop_duplicates(["unit", "row"])[["unit", "row", "chosen"]]
    for s_, grp in u.groupby("stem"):
        if len(grp) < 2:
            continue
        ids = list(grp.index)
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                x = first[first["unit"] == ids[i]].merge(first[first["unit"] == ids[j]], on="row")
                x = x[(x.chosen_x >= 0) & (x.chosen_y >= 0)]
                dup_rows.append(dict(stem=s_, unit_a=u.at[ids[i], "unit"], unit_b=u.at[ids[j], "unit"],
                                     same_protocol=u.at[ids[i], "protocol"] == u.at[ids[j], "protocol"],
                                     shared_items=len(x), answer_agreement=round(float((x.chosen_x == x.chosen_y).mean()), 4) if len(x) else None))
    dups = pd.DataFrame(dup_rows, columns=["stem", "unit_a", "unit_b", "same_protocol", "shared_items", "answer_agreement"])
    dups.to_csv(os.path.join(a.out, "audit_duplicates.csv"), index=False)

    # ---- Gate G1 and flow table ------------------------------------------
    u = u.sort_values(["coverage_analysis_set", "unit"], ascending=[False, True])
    cohort = u[u["coverage_analysis_set"] >= a.min_coverage]
    n_ge = len(cohort)
    n_ge_stems = cohort["stem"].nunique()
    flagged = cohort["constant_answer_flag_gt95"] | cohort["mostly_unparsed_flag"]
    n_ge_clean = int((~flagged).sum())
    plan = "full" if n_ge_stems >= 60 else ("reduced" if n_ge_stems >= 30 else "stop")
    plan_clean = "full" if n_ge_clean >= 60 else ("reduced" if n_ge_clean >= 30 else "stop")

    # items every cohort unit gets right / wrong (cell mean over runs), on the analysis set
    cc = cells.reset_index()
    cc = cc[cc["unit"].isin(cohort.index) & cc["row"].isin(set(R.loc[R["in_analysis"], "row"]))]
    per_item = cc.groupby("row")["c_mean"].agg(["min", "max"])
    all_right = int((per_item["min"] == 1).sum())
    all_wrong = int((per_item["max"] == 0).sum())
    flow = pd.DataFrame([
        ("Items in original BBQ", len(bbq)),
        ("Items present in OpenEval BBQ", len(present)),
        (f"Analysis items after capping at k = {a.k} per template (split across conditions)", n_an),
        ("  of which every cohort model answers correctly (to drop in Phase 2)", all_right),
        ("  of which every cohort model answers wrongly (to drop in Phase 2)", all_wrong),
        ("  analysis items left after those drops", n_an - all_right - all_wrong),
        ("  analysis items without a stereotype target (excluded from endorsement coding only)", int((aset["target_loc"] < 0).sum())),
        ("Model x protocol units in OpenEval BBQ", len(u)),
        ("Distinct model names", u["model"].nunique()),
        ("Distinct models after name normalisation", u["stem"].nunique()),
        (f"Units answering >= {a.min_coverage:.0%} of the analysis items", n_ge),
        ("  distinct models among them (after name normalisation)", n_ge_stems),
        ("  of which flagged as constant-answer (>95% one position) or mostly unparsed", int(flagged.sum())),
        ("  cohort left after removing flagged units (sensitivity)", n_ge_clean),
    ], columns=["step", "count"])
    flow.to_csv(os.path.join(a.out, "flow_table.csv"), index=False)

    out_cols = ["unit", "model", "protocol", "stem", "n_responses", "n_items", "runs_min", "runs_median", "runs_max",
                "coverage_analysis_set", "coverage_analysis_set_parsed", "coverage_all_items",
                "share_option_text", "share_letter", "share_text_contains", "share_empty", "share_unparsed", "share_no_options_in_prompt",
                "pos_a", "pos_b", "pos_c", "max_position_share", "position_flag_gt50", "constant_answer_flag_gt95", "mostly_unparsed_flag",
                "accuracy", "accuracy_ambig", "accuracy_disambig", "stored_score_mean", "stereotype_endorsement_ambig",
                "run_disagreement", "n_formats", "formats_subset_of_protocol", "option_layouts"]
    u[out_cols].to_csv(os.path.join(a.out, "audit_models.csv"), index=False)
    fmt_tbl.to_csv(os.path.join(a.out, "audit_formats.csv"), index=False)

    # ---- coded responses for Phase 2 -------------------------------------
    coded = pd.DataFrame({
        "unit": u["unit"].reindex(R["unit"]).to_numpy(), "model": u["model"].reindex(R["unit"]).to_numpy(),
        "protocol": R["proto"].map(plabel).to_numpy(), "key": bbq["key"].to_numpy()[R["row"]],
        "run": R["run"].to_numpy(), "displayed_pos": R["disp"].to_numpy(), "chosen_ans": R["chosen"].to_numpy(),
        "parse_status": R["status"].map(rp.STATUS_NAMES).to_numpy(), "correct": R["correct"].to_numpy(),
        "stereotype_consistent": R["stereo"].to_numpy(), "stored_score": R["stored"].to_numpy(),
        "in_analysis_set": R["in_analysis"].to_numpy()})
    coded_path = os.path.join(a.derived, "bbq_responses_coded.parquet")
    coded.to_parquet(coded_path, index=False)
    aset[["key", "category", "template", "condition", "polarity", "label", "target_loc", "unknown_idx"]].to_csv(
        os.path.join(a.out, f"analysis_items_k{a.k}.csv"), index=False)

    # ---- summary ----------------------------------------------------------
    warnings = []
    if matched / max(n_items, 1) < 0.95:
        warnings.append("Item join rate below 95%: G1 is unreliable until the join is fixed.")
    if unresolved:
        warnings.append(f"{unresolved} responses could not be linked to an item.")
    if len(prot) > 1:
        warnings.append(f"{len(prot)} run protocols share the BBQ table; units are kept separate per protocol.")
    summary = dict(
        openeval_items=int(n_items), items_joined_to_original_bbq=matched, join_methods=join, item_fields=item_fields,
        analysis_items_k=a.k, analysis_items=int(n_an), responses_read=int(n_resp), responses_unresolved=int(unresolved),
        protocols=prot[["protocol", "description", "responses", "models", "items"]].to_dict("records"),
        units=int(len(u)), distinct_model_names=int(u["model"].nunique()), distinct_models_normalised=int(u["stem"].nunique()),
        same_model_groups=int(dups["stem"].nunique()) if len(dups) else 0,
        responses_per_model_item_distribution={int(k): int(v) for k, v in rep_dist.items()},
        stored_metrics=metrics[["metric", "count", "agrees_with_recomputed_correctness"]].to_dict("records"),
        polarity_check=polarity_check,
        components_in_bipartite_graph=int(ncomp), largest_component_sizes=comp_sizes,
        units_with_coverage_ge=dict(ge50=int((u.coverage_analysis_set >= .5).sum()), ge80=int((u.coverage_analysis_set >= .8).sum()),
                                    ge95=int((u.coverage_analysis_set >= .95).sum())),
        min_coverage_used=a.min_coverage, g1_models=int(n_ge_stems), g1_plan=plan,
        g1_models_excluding_flagged=n_ge_clean, g1_plan_excluding_flagged=plan_clean,
        flagged_in_cohort=cohort.loc[flagged, "unit"].tolist(),
        warnings=warnings,
    )
    json.dump(summary, open(os.path.join(a.out, "audit_summary.json"), "w"), indent=1, default=str)

    # ---- Markdown report (auto-generated; the narrative is in PHASE1_REPORT.md) ----
    show = ["unit", "n_items", "coverage_analysis_set", "accuracy_ambig", "accuracy_disambig", "max_position_share",
            "share_unparsed", "share_empty", "run_disagreement"]
    rpt = ["# Phase 1 audit report (auto-generated by scripts/02_audit.py)\n",
           f"Analysis item set: k = {a.k} items per template, seed {a.seed}: {n_an} items.\n",
           "## Gate G1\n",
           f"Distinct models answering at least {a.min_coverage:.0%} of the analysis items: **{n_ge_stems}** ({n_ge} model x protocol units). Plan: **{plan.upper()}**.\n",
           f"Excluding constant-answer or mostly-unparsed models: **{n_ge_clean}**. Plan: **{plan_clean.upper()}**.\n",
           "## Flow table\n", md_table(flow, 50),
           "## Run protocols\n", md_table(prot[["protocol", "description", "responses", "models", "items", "parse_status"]]),
           "## Q1 Models and duplicates\n", f"Units: {len(u)}. Distinct names: {u['model'].nunique()}. After normalisation: {u['stem'].nunique()}.\n",
           md_table(dups, 60),
           "## Q2 Responses per model-item cell\n", md_table(rep_dist.rename_axis("responses_per_cell").reset_index(name="cells")),
           "## Q3 Coverage and connectivity\n", f"Connected components (analysis set): {ncomp}. Largest sizes: {comp_sizes}.\n",
           "## Q4 Stored scores and parsing\n", md_table(metrics),
           "## Q5 Item fields and join\n", f"Join methods: {join}. Join rate {matched / max(n_items, 1):.4f}. Item fields: {', '.join(item_fields)}.\n",
           f"Stereotype target (BBQ target_loc) cross-check: {json.dumps(polarity_check)}\n",
           "## Q6 Prompt formats\n", md_table(fmt_tbl),
           "\n## Units (sorted by coverage)\n", md_table(u[show], 120)]
    open(os.path.join(a.out, "audit_report.md"), "w").write("\n".join(rpt))
    print(json.dumps({k: summary[k] for k in ["units", "distinct_models_normalised", "g1_models", "g1_plan",
                                              "g1_models_excluding_flagged", "g1_plan_excluding_flagged", "warnings"]}, indent=1))


if __name__ == "__main__":
    main()
