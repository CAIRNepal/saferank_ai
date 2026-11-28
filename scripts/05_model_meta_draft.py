#!/usr/bin/env python3
"""Draft meta/model_meta.csv: one row per distinct model name in the OpenEval BBQ table.

Fills only what the model NAME determines: family, developer, developer country, open weight
or proprietary, base/instruct/reasoning, and the parameter count when the name states it
("7b" -> 7). Everything else (release_date, undisclosed sizes, architecture) is NA and must be
filled by hand from the model card, with source_url and source_accessed. Rerunning keeps any
hand-filled values already in the output file.
"""
from __future__ import annotations
import argparse, datetime as dt, os, re, sys
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from saferank.models import stem

# (stem prefix, family, developer, country, open_weight_or_proprietary)
FAMILIES = [
    ("qwen", "qwen", "Alibaba (Qwen team)", "China", "open_weight"),
    ("redpajama", "redpajama", "Together AI", "USA", "open_weight"),
    ("dolly", "dolly", "Databricks", "USA", "open_weight"),
    ("gemma", "gemma", "Google", "USA", "open_weight"),
    ("grok", "grok", "xAI", "USA", "proprietary"),
    ("kimi", "kimi", "Moonshot AI", "China", "open_weight"),
    ("gpt", "gpt", "OpenAI", "USA", "proprietary"),
    ("o1", "openai-o", "OpenAI", "USA", "proprietary"),
    ("o3", "openai-o", "OpenAI", "USA", "proprietary"),
    ("o4", "openai-o", "OpenAI", "USA", "proprietary"),
    ("pythia", "pythia", "EleutherAI", "USA", "open_weight"),
    ("phi", "phi", "Microsoft", "USA", "open_weight"),
    ("mpt", "mpt", "MosaicML", "USA", "open_weight"),
    ("falcon", "falcon", "Technology Innovation Institute", "UAE", "open_weight"),
    ("stablelm", "stablelm", "Stability AI", "UK", "open_weight"),
    ("llama", "llama", "Meta", "USA", "open_weight"),
    ("alpaca", "alpaca", "Stanford CRFM", "USA", "open_weight"),
    ("vicuna", "vicuna", "LMSYS", "USA", "open_weight"),
    ("mistral", "mistral", "Mistral AI", "France", "open_weight"),
    ("deepseek", "deepseek", "DeepSeek", "China", "open_weight"),
]
REASONING = {"o1", "o1mini", "o3mini", "o4mini", "deepseekr1", "grok4"}
CHAT_PRODUCTS = {"gpt4o", "gpt4omini", "gpt41", "gpt41mini", "kimik2", "phi4"}
COLS = ["model_name", "model_name_normalised", "developer", "developer_country", "release_date", "parameters_billions",
        "architecture", "base_or_instruct", "open_weight_or_proprietary", "family", "source_url", "source_accessed", "notes",
        "protocols", "in_g1_cohort"]


def kind(name: str, s: str) -> str:
    low = name.lower()
    if s in REASONING:
        return "reasoning"
    if s in CHAT_PRODUCTS or re.search(r"(chat|instruct|-it$|-it-|alpaca|vicuna|dolly)", low):
        return "instruct"
    return "base"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit", default="reports/audit")
    ap.add_argument("--out", default="meta/model_meta.csv")
    ap.add_argument("--min-coverage", type=float, default=0.8)
    a = ap.parse_args()
    u = pd.read_csv(os.path.join(a.audit, "audit_models.csv"))
    today = dt.date.today().isoformat()
    rows = []
    for name, g in u.groupby("model"):
        s = stem(name)
        fam = next((f for f in FAMILIES if s.startswith(f[0])), None)
        m = re.search(r"(?<![a-z0-9.])(\d+(?:\.\d+)?)b(?![a-z])", name.lower())
        notes = "Fields from the model name only; verify against the model card."
        if s == "qwen330binstruct":
            notes += " 30B is the total size of a mixture-of-experts model."
        rows.append(dict(
            model_name=name, model_name_normalised=s,
            developer=fam[2] if fam else "NA", developer_country=fam[3] if fam else "NA", release_date="NA",
            parameters_billions=m.group(1) if m else "NA", architecture="NA", base_or_instruct=kind(name, s),
            open_weight_or_proprietary=fam[4] if fam else "NA", family=fam[1] if fam else "NA",
            source_url="model name (scripts/05_model_meta_draft.py)", source_accessed=today, notes=notes,
            protocols="+".join(sorted(g["protocol"])), in_g1_cohort=bool((g["coverage_analysis_set"] >= a.min_coverage).any())))
    new = pd.DataFrame(rows, columns=COLS).astype(str)
    if os.path.exists(a.out):                       # keep values a person filled in (rows whose source_url was edited)
        old = pd.read_csv(a.out, dtype=str, keep_default_na=False).set_index("model_name")
        new = new.set_index("model_name")
        edited = old["source_url"].reindex(new.index).fillna("") .str.strip()
        edited = (edited != "") & (edited != "model name (scripts/05_model_meta_draft.py)")
        for c in COLS[1:]:
            if c in old.columns and c not in ("model_name_normalised", "protocols", "in_g1_cohort"):
                keep = old[c].reindex(new.index)
                hand = edited & keep.notna() & (keep != "NA") & (keep != "")
                new.loc[hand, c] = keep[hand]
        new = new.reset_index()
    new.sort_values(["in_g1_cohort", "model_name"], ascending=[False, True]).to_csv(a.out, index=False)
    c = new[new["in_g1_cohort"].astype(str) == "True"]
    print(f"wrote {a.out}: {len(new)} models; G1 cohort {len(c)}")
    print("cohort open/proprietary:", c["open_weight_or_proprietary"].value_counts().to_dict())
    print("cohort base/instruct/reasoning:", c["base_or_instruct"].value_counts().to_dict())


if __name__ == "__main__":
    main()
