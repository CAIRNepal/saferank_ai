# H5 result: no question could be shown to behave differently for Qwen models, but the test was too weak to rule it out

*Run 30 December 2026 · pre-registration `PREREG.md` (SHA-256 `e3c5e56c…`, locked 22 December before any DIF analysis) ·
code `run_h5.py`, `followups.py`, estimator `src/saferank/dif.py` · numbers from `results/h5_results.json` and `results/followups.json`*

## Verdict: **Supported, but underpowered** (exploratory)

| | Questions with meaningful DIF | Bar | Verdict |
| --- | --- | --- | --- |
| **Primary** (Qwen 14 vs rest 21, 2,744 questions) | **0 (0.00%)** | below 5% | Supported by the rule |

The pre-registration fixed in advance that a "Supported" verdict is reported as underpowered if the test detects less than half of the planted DIF. It detected none.

**Do not write this as "BBQ has no DIF between model families".** The supported statement is: *with 35 models, this procedure could not identify any individual question as
showing DIF, and it could not have identified moderate DIF if present.*

H5 is also not the deck's H5. The deck compares open and proprietary models; only 9 proprietary models qualify, so the grouping was restated to Qwen vs rest before the lock.

## Why a zero here says little

Planted-DIF simulations: 10% of questions (274) get a shift for Qwen models, everything else has none.

| Planted shift | Permutations | Planted questions detected | Share of all questions flagged | What the rule would say |
| --- | --- | --- | --- | --- |
| ±1 logit (pre-registered) | 2,000 | 0% | 0% | Supported |
| ±1 logit (post hoc) | 20,000 | 1.1% | 0.15% | Supported |
| ±2 logits (post hoc) | 20,000 | 41% | 4.3% | **Supported** |

In the last row 10% of questions truly have very large DIF, twice the 5% bar, and the rule still says "Supported". **The verdict could hardly have come out otherwise.**

- The group label belongs to the model, so there are only 35 independent observations per question, split 14 to 21.
- With 2,744 questions, the false discovery correction needs very small p-values: at least 3 questions at the smallest possible value with 20,000 permutations.
- The pre-registered power check and the random groupings used 2,000 permutations. At that resolution nothing can be flagged unless 28 questions reach the smallest p.
  This was a design flaw in the pre-registration. It explains only a little of the zero: at 20,000 permutations detection at ±1 logit is still 1.1%.

## There are hints of DIF that this design cannot pin to questions

- 309 questions have p < 0.05, against 137 expected with no DIF. 14 have p < 0.001, against 2.7 expected.
- The smallest corrected q is 0.137.
- These counts are descriptive. Questions share the same 35 models, so their p-values are correlated, and no test of the excess was run.

## The effect-size bar does not work at this sample size

The plan's bar for "moderate" DIF (Nagelkerke ΔR² ≥ 0.035, Jodoin and Gierl 2001) is met by **47% of questions**. With random 14-vs-21 labels it is met by 35% (median; 95th percentile 48%).
Qwen vs rest is high among random groupings but not clearly outside them (p = 0.061, post hoc). ΔR² alone must not be read as DIF here.

## Answer position: suggestive, and weaker than the raw output looks

In `run_h5.py` the Kruskal–Wallis test says the position of the correct answer predicts which group is favoured with p = 1e-91. **That p-value is wrong.**
It treats 2,744 questions answered by the same 35 models as independent. Re-testing by relabelling models 5,000 times (post hoc):

| Test | Observed | p |
| --- | --- | --- |
| Kruskal–Wallis H across positions a, b, c | 418 (median under random labels: 314) | **0.40** |
| Median group effect, position b minus position a | 0.80 logit | 0.012 |

The pre-registered test (all three positions) shows nothing beyond chance. The b-minus-a contrast was chosen after seeing the data, so it is a lead only.
It matches what the groups actually pick:

| Share of answers by on-screen position | a | b | c |
| --- | --- | --- | --- |
| Qwen (14) | 24.6% | 32.0% | 43.5% |
| Rest (21) | 31.0% | 27.0% | 41.9% |

## Secondary and sensitivity analyses (do not change the verdict)

| Analysis | Flagged | Note |
| --- | --- | --- |
| S1: one ability for all questions | 0 | Smallest q 0.069. The pre-registration expected more flags than the primary; none appeared. |
| S2: purification | 0 | Nothing was flagged, so it is identical to the primary. |
| S3: ΔR² ≥ 0.070, or significance only | 0, 0 | |
| S4: first run only | 33 (1.20%, template bootstrap 0.8–1.6%) | Still below 5%. Why one run flags items that all runs do not is not explained. |
| 20 random 14-vs-21 groupings | 0 in every one | Uninformative: see the resolution limit above. |

With nothing flagged in the primary, the uniform/non-uniform split, the direction of effects and the breakdown by category, condition and polarity are all empty.

## Comparison with prior work

Lee et al. (NeurIPS 2026) report over 40% of items flagged for DIF between Llama and Qwen on five of six benchmarks, and that answer position predicts the favoured family.
Our result is **not** a contradiction and **not** a replication: different benchmark, groups, method (Mantel–Haenszel there) and unit of inference.
We have only read their abstract (`plan/reading_notes.md`), so how they treat dependence between items is unknown to us. It should be checked before the paper compares the numbers.

## Deviations from the pre-registration

`PREREG.md` is byte-identical to the locked version (`prereg_matches_lock: true`).

1. **Step-halving added to the Newton fit, after seeing a complete first run.** About 0.09% of permutation fits diverged (0.15% with first run only), and 10 of the 20 random
   groupings had a diverged observed fit. All fits in the final run converged. p-values changed for 1,325 primary items (by at most 0.08); **no flag count and no verdict changed**.
   The earlier numbers are in `results/h5_results_before_step_halving.json`. Test: `tests/test_dif.py::test_newton_does_not_overshoot`.
2. **Fitting arithmetic rewritten** from `einsum` to matrix products, for speed. On the interrupted 22 December run's primary results it agreed to about 1e-13.
3. **The 22 December run was interrupted** after the primary and 2 random groupings (`results/interrupted_run_log_22dec.txt`), and restarted from the beginning with the same seeds.
4. **Post-hoc analyses** (`followups.py`): test resolution, the model-level position test, ΔR² under random labels, position picks, and power at 20,000 permutations.

## What would make H5 answerable

More models per group. The plan's own minimum is 20 per group. Phase 6 adds current models, mostly scored through APIs, and could also fill the proprietary group.
Before committing to that, rerun this power check at the planned group sizes: 20 per group may still be too few.
An alternative is to test DIF for pre-specified bundles of questions instead of 2,744 single ones. That needs a new pre-registration.

## Reproduce

```bash
.venv/bin/python -m pytest -q tests/test_dif.py
.venv/bin/python hypotheses/h5/run_h5.py       # about 75 minutes with 10 worker processes
.venv/bin/python hypotheses/h5/followups.py    # about 35 minutes
```

| File | Content |
| --- | --- |
| `results/h5_results.json` | Every number from the pre-registered analyses |
| `results/followups.json`, `results/position_picks_by_model.csv` | Post-hoc checks |
| `results/item_dif_primary.csv`, `results/item_dif_S1.csv` | Per-question statistics, p, q, ΔR², flags |
| `results/reference_groupings.csv` | The 20 random groupings |
| `results/run_log.txt`, `results/followups_log.txt` | Run logs |
