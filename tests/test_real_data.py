"""Regression test on real OpenEval rows (skipped if the frozen data is not downloaded).

Parses the first 20,000 responses of each real shard 0 and checks that our recomputed
correctness equals OpenEval's stored score. This is the test that would have caught the
original score-parsing bug.
"""
import glob, json, os, sys
import pyarrow.parquet as pq
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
DATA = os.path.join(ROOT, "data", "frozen", "openeval")
BBQ = os.environ.get("BBQ_DIR", os.path.join(ROOT, "data", "external", "BBQ"))
SHARDS = sorted(glob.glob(os.path.join(DATA, "response", "bbq-*.parquet")))


@pytest.mark.skipif(not SHARDS or not os.path.isdir(BBQ), reason="frozen OpenEval data or BBQ not present")
@pytest.mark.parametrize("shard", [0, -1])
def test_recomputed_correctness_equals_stored_score(shard):
    from saferank import responses as rp
    items = pq.read_table(os.path.join(DATA, "item", "bbq-00000-of-00001.parquet")).to_pylist()
    lab = {}
    for r in items:
        d = json.loads(r["item_content"]["input"][0])
        lab[r["item_id"]] = ((d["ans0"], d["ans1"], d["ans2"]), json.loads(r["item_content"]["references"][0])["label"])
    pf = pq.ParquetFile(SHARDS[shard])
    n = agree = parsed = 0
    for b in pf.iter_batches(batch_size=20000, columns=["response_id", "item_adaptation", "response_content", "scores"]):
        for r in b.to_pylist():
            iid = "_".join(r["response_id"].split("_")[:3])
            answers, label = lab[iid]
            opts, _ = rp.displayed_options(rp.request_text(r["item_adaptation"]["request_input"]))
            disp, status = rp.parse_choice(rp.response_text(r["response_content"]), opts)
            mapping = rp.options_to_bbq(opts, answers)
            stored = next(v for _, v in rp.iter_scores(r["scores"]))
            n += 1
            if disp >= 0 and mapping:
                parsed += 1
                agree += int(float(mapping[disp] == label) == stored)
        break
    assert n == 20000 and parsed / n > 0.9
    assert agree / parsed > 0.999
