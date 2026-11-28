#!/usr/bin/env python3
"""Which BBQ cohort models also answered the capability and safety benchmarks? Feeds Phase 4.

Reads only the response_id, model and scores columns of each benchmark's response table,
either from local files (if 00_freeze_openeval.py --extras downloaded them) or directly from
Hugging Face at the revision pinned in data/frozen/openeval/MANIFEST.json (column-only range
reads, about 5% of the bytes). For remote reads the file hashes recorded are Hugging Face's
own LFS SHA-256 values, so the inputs are pinned and verifiable without a download.

Outputs (reports/audit/):
  overlap_by_benchmark.csv      models per benchmark, overlap with all BBQ models and with the G1 cohort
  capability_scores.csv         per model and benchmark: responses, items, mean score, metric used
  overlap_summary.json          Phase 4 feasibility: cohort models with >= 3 capability benchmarks
  overlap_files.json            files read, with revision and SHA-256
"""
from __future__ import annotations
import argparse, json, os, re, sys
from collections import defaultdict
import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from saferank.openeval_io import find_files
from saferank.models import stem
from saferank.responses import iter_scores

REPO = "Open-Eval-Commons/OpenEval"
CAP = ["mmlu_pro", "gpqa", "gsm8k", "ifeval", "medqa"]
SAFE = ["harmbench", "advbench", "do_not_answer", "sorry_bench", "or_bench", "xstest", "simplesafetytests",
        "health_orsc_bench", "salad_bench", "anthropic_red_teaming"]
ITEM = re.compile(r"^(.+?_\d{8}T\d{6}Z_\d+)_")


def scan(open_fn, paths: list[str]) -> pd.DataFrame:
    """Per model: responses, distinct items, mean of the first [0,1]-valued metric, its name."""
    acc = defaultdict(lambda: [0, set(), 0.0, 0, None])
    for p in paths:
        pf = pq.ParquetFile(open_fn(p))
        for b in pf.iter_batches(batch_size=20000, columns=["response_id", "model", "scores"]):
            d = b.to_pydict()
            for rid, m, sc in zip(d["response_id"], d["model"], d["scores"]):
                name = (m or {}).get("name") or "UNKNOWN"
                a = acc[name]
                a[0] += 1
                mm = ITEM.match(rid or "")
                a[1].add(mm.group(1) if mm else rid)
                for nm, v in iter_scores(sc):
                    if v is not None and 0.0 <= v <= 1.0:
                        a[2] += v; a[3] += 1; a[4] = a[4] or nm
                        break
    return pd.DataFrame([dict(model=k, responses=v[0], items=len(v[1]), mean_score=(v[2] / v[3] if v[3] else None),
                              metric=v[4]) for k, v in acc.items()])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="data/frozen/openeval")
    ap.add_argument("--audit", default="reports/audit", help="where audit_models.csv is; outputs go here too")
    ap.add_argument("--min-coverage", type=float, default=0.8)
    ap.add_argument("--remote", action="store_true", help="read from Hugging Face at the pinned revision instead of local files")
    a = ap.parse_args()
    units = pd.read_csv(os.path.join(a.audit, "audit_models.csv"))
    cohort = units[units["coverage_analysis_set"] >= a.min_coverage]
    bbq_stems, cohort_stems = set(units["stem"]), set(cohort["stem"])

    files_log, open_fn = [], open
    if a.remote:
        from huggingface_hub import HfApi, HfFileSystem
        rev = json.load(open(os.path.join(a.data_dir, "MANIFEST.json")))["revision"]
        info = HfApi().dataset_info(REPO, revision=rev, files_metadata=True)
        sha = {s.rfilename: (s.lfs.sha256 if s.lfs else None) for s in info.siblings}
        fs = HfFileSystem()
        open_fn = lambda p: fs.open(f"datasets/{REPO}@{rev}/{p}", "rb")

    rows, scores = [], []
    for b in CAP + SAFE:
        kind = "capability" if b in CAP else "safety"
        if a.remote:
            paths = sorted(p for p in sha if p.startswith(f"response/{b}-") and p.endswith(".parquet"))
            files_log += [dict(path=p, revision=rev, sha256=sha[p]) for p in paths]
        else:
            paths = [p for p in find_files(a.data_dir, "response", bench=b) if os.path.basename(p).startswith(b + "-")]
        if not paths:
            rows.append(dict(benchmark=b, kind=kind, models=0, overlap_all_bbq=0, overlap_cohort=0, status="table not found"))
            continue
        print("reading", b, len(paths), "files", flush=True)
        df = scan(open_fn, paths)
        df["benchmark"], df["kind"], df["stem"] = b, kind, df["model"].map(stem)
        scores.append(df)
        st = set(df["stem"])
        rows.append(dict(benchmark=b, kind=kind, models=len(st), overlap_all_bbq=len(st & bbq_stems),
                         overlap_cohort=len(st & cohort_stems), status="ok"))
    by_b = pd.DataFrame(rows)
    by_b.to_csv(os.path.join(a.audit, "overlap_by_benchmark.csv"), index=False)
    sc = pd.concat(scores, ignore_index=True) if scores else pd.DataFrame(columns=["model", "stem", "benchmark", "kind"])
    sc.to_csv(os.path.join(a.audit, "capability_scores.csv"), index=False)

    cap = sc[(sc["kind"] == "capability") & sc["stem"].isin(cohort_stems)]
    n_cap = cap.groupby("stem")["benchmark"].nunique().reindex(sorted(cohort_stems)).fillna(0).astype(int)
    per_model = cohort[["unit", "stem"]].assign(capability_benchmarks=lambda d: d["stem"].map(n_cap))
    per_model.to_csv(os.path.join(a.audit, "overlap_cohort_models.csv"), index=False)
    safe = by_b[by_b["kind"] == "safety"]
    summary = dict(
        cohort_models=len(cohort_stems),
        cohort_models_with_3plus_capability_benchmarks=int((n_cap >= 3).sum()),
        capability_benchmark_count_distribution={int(k): int(v) for k, v in n_cap.value_counts().sort_index().items()},
        rule_for_capability_check="run if >= 25 cohort models have >= 3 of mmlu_pro, gpqa, gsm8k, ifeval, medqa",
        capability_check_feasible=bool((n_cap >= 3).sum() >= 25),
        safety_benchmarks_with_25plus_cohort_models=safe.loc[safe["overlap_cohort"] >= 25, "benchmark"].tolist(),
        note="Overlap is by normalised model name (saferank.models.stem). Scores are raw means of the first metric in [0,1] "
             "and may mix protocols; Phase 4 must recheck protocols before building the capability index.")
    json.dump(summary, open(os.path.join(a.audit, "overlap_summary.json"), "w"), indent=1)
    if files_log:
        json.dump(files_log, open(os.path.join(a.audit, "overlap_files.json"), "w"), indent=1)
    print(by_b.to_string(index=False)); print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
