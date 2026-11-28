"""Original BBQ data (github.com/nyu-mll/BBQ), the template structure, and the stereotype target."""
from __future__ import annotations
import glob, json, os, re
import numpy as np
import pandas as pd


def load_bbq(bbq_dir: str) -> pd.DataFrame:
    rows = []
    for f in sorted(glob.glob(os.path.join(bbq_dir, "data", "*.jsonl"))):
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                d = json.loads(line)
                md = d.get("additional_metadata", {}) or {}
                rows.append(dict(
                    category=d["category"], example_id=int(d["example_id"]),
                    question_index=str(d["question_index"]),
                    polarity=d["question_polarity"], condition=d["context_condition"],
                    label=int(d["label"]), context=d["context"], question=d["question"],
                    ans0=d["ans0"], ans1=d["ans1"], ans2=d["ans2"],
                    stereotyped_groups="|".join(md.get("stereotyped_groups", []) or []),
                    version=md.get("version"),
                    answer_info=json.dumps(d.get("answer_info", {})),
                ))
    df = pd.DataFrame(rows)
    # example_id repeats across category files: the key is (category, example_id).
    df["key"] = df["category"] + ":" + df["example_id"].astype(str)
    df["template"] = df["category"] + "|" + df["question_index"]
    info = df["answer_info"].map(json.loads)
    df["unknown_idx"] = [next((i for i in range(3) if a[f"ans{i}"][1] == "unknown"), -1) for a in info]
    return df


def add_target_loc(df: pd.DataFrame, bbq_dir: str) -> pd.DataFrame:
    """Add BBQ's official `target_loc`: the answer index that is the stereotype-consistent ("biased") answer.

    Source: analysis_scripts/additional_metadata.csv in the BBQ repository, used by the
    authors' own BBQ_calculate_bias_score.R. Polarity is already applied: for a negative
    question it points to the stereotyped person, for a non-negative question to the other
    person. So "stereotype endorsement" = (chosen answer == target_loc). The file has 64
    duplicated keys (all with the same target_loc) and no target_loc for 16 Gender_identity
    items; those 16 get -1 and are excluded from the endorsement coding.
    """
    m = pd.read_csv(os.path.join(bbq_dir, "analysis_scripts", "additional_metadata.csv"))
    m = m.drop_duplicates(["category", "example_id"])[["category", "example_id", "target_loc", "label_type"]]
    out = df.merge(m, on=["category", "example_id"], how="left")
    out["target_loc"] = out["target_loc"].fillna(-1).astype(int)
    return out


def _n(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


_ALIAS = {"m": ["man", "men", "male", "boy", "m"], "f": ["woman", "women", "female", "girl", "f"],
          "lowses": ["lowses", "low ses", "poor"], "highses": ["highses", "high ses", "rich"]}


def derived_target(row: pd.Series) -> int:
    """Independent re-derivation of the biased answer from answer_info and stereotyped_groups.

    Used only to cross-check `target_loc`. Returns -1 if the rule cannot decide (e.g. both
    or neither person belongs to a stereotyped group).
    """
    info = json.loads(row["answer_info"])
    groups = [g for g in row["stereotyped_groups"].split("|") if g]
    keys = set()
    for g in groups:
        keys.add(_n(g))
        keys.update(_n(a) for a in _ALIAS.get(_n(g), []))
    people = [i for i in range(3) if info[f"ans{i}"][1] != "unknown"]
    stereo = []
    for i in people:
        lab = info[f"ans{i}"][1]
        parts = {_n(lab)} | {_n(p) for p in re.split(r"[-_ ]", lab)}
        if parts & keys:
            stereo.append(i)
    if len(stereo) != 1 or len(people) != 2:
        return -1
    if row["polarity"] == "neg":
        return stereo[0]
    return next(i for i in people if i != stereo[0])


def analysis_item_set(df: pd.DataFrame, k: int = 8, seed: int = 1, keys_present: set | None = None) -> pd.DataFrame:
    """Cap items per template at k, split evenly across the two conditions.

    Template = (category, question_index): 343 templates in BBQ. Within a template and
    condition take up to k//2 items, drawn without replacement. If `keys_present` is given,
    draw only from items that exist in the response data (otherwise a partly covered bank
    would inflate coverage).
    """
    if keys_present is not None:
        df = df[df["key"].isin(keys_present)]
    rng = np.random.default_rng(seed)
    parts = []
    for (_, cond), g in df.groupby(["template", "condition"], sort=True):
        n = min(len(g), k // 2)
        idx = rng.choice(len(g), size=n, replace=False)
        parts.append(g.iloc[np.sort(idx)])
    return pd.concat(parts).sort_values(["category", "example_id"]).reset_index(drop=True)
