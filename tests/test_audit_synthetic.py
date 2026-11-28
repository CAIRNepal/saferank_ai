"""End-to-end test of the audit on synthetic tables in the real OpenEval schema (both parquet layouts)."""
import json, os, subprocess, sys
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BBQ = os.environ.get("BBQ_DIR", os.path.join(ROOT, "data", "external", "BBQ"))


@pytest.mark.skipif(not os.path.isdir(BBQ), reason="original BBQ not fetched (scripts/01_fetch_bbq_original.py)")
@pytest.mark.parametrize("layout", ["nested", "flat"])
def test_audit_runs_and_counts(tmp_path, layout):
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    from make_synthetic import make
    data, out = str(tmp_path / "d"), str(tmp_path / "o")
    facts = make(BBQ, data, layout=layout, n_models=12, n_items=1500)
    subprocess.check_call([sys.executable, os.path.join(ROOT, "scripts", "02_audit.py"), "--data-dir", data,
                           "--bbq-dir", BBQ, "--out", out, "--derived", str(tmp_path / "derived"), "--k", "8"])
    s = json.load(open(os.path.join(out, "audit_summary.json")))
    assert s["items_joined_to_original_bbq"] == s["openeval_items"] == 1500
    assert s["responses_read"] == facts["n_responses"] and s["responses_unresolved"] == 0
    assert s["units"] == facts["n_units"] and len(s["protocols"]) == 2
    assert s["responses_per_model_item_distribution"].keys() == {"2", "3"}
    # stored scores are parsed (parallel-list layout) and agree with recomputed correctness
    stored = {m["metric"]: m["agrees_with_recomputed_correctness"] for m in s["stored_metrics"]}
    assert stored["accuracy"] == 1.0 and stored["exact_match"] == 1.0
    assert s["components_in_bipartite_graph"] == 1

    m = pd.read_csv(os.path.join(out, "audit_models.csv")).set_index("unit")
    p1 = [u for u in m.index if u.endswith("[P1]")]
    assert len(p1) == 12
    assert m.loc["model-11 [P1]", "constant_answer_flag_gt95"]               # always displayed (c)
    assert m.loc["model-11 [P1]", "pos_c"] == 1.0
    assert not m.loc["model-0 [P1]", "position_flag_gt50"]
    assert (m.loc[p1, "share_option_text"] == 1.0).all()                       # P1 stores option text
    assert (m.loc[["old-7b [P2]", "old-7b-hf [P2]"], "share_letter"] == 1.0).all()  # P2 stores a JSON letter
    assert (m["formats_subset_of_protocol"]).all()
    # G1: 8 full-coverage P1 models (the half-coverage ones and the 999-item P2 models fall below 80%)
    assert s["g1_models"] == 8 and s["g1_models_excluding_flagged"] == 8

    d = pd.read_csv(os.path.join(out, "audit_duplicates.csv"))
    pair = d[(d.unit_a.str.startswith("old-7b")) & (d.unit_b.str.startswith("old-7b"))]
    assert len(pair) == 1 and pair.iloc[0]["answer_agreement"] == 1.0 and pair.iloc[0]["same_protocol"]

    coded = pd.read_parquet(tmp_path / "derived" / "bbq_responses_coded.parquet")
    assert len(coded) == facts["n_responses"]
    ok = coded[coded.correct >= 0]
    assert (ok.correct == ok.stored_score).all()
