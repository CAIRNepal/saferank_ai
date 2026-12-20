# H4 result: 10% of the questions do reproduce the rankings, but narrowly, and random questions do it better

*Run 19 December 2026 · pre-registration `PREREG.md` (SHA-256 `d3131c77…`, locked before any short-form analysis) ·
code `run_h4.py` · numbers from `results/h4_results.json` and `results/curves.csv`*

## Verdict: **Supported, narrowly**

| | Mean Spearman, short form vs full form (held-out models) | Range across 20 splits (2.5–97.5%) | Bar | Verdict |
| --- | --- | --- | --- | --- |
| **Primary** (10% = 274 most informative items) | **0.959** | 0.917 – 0.992 | 0.95 | **Supported** |

The plan expected H4 to fail. It passed, but only by 0.009, and the most important result is a twist on the hypothesis itself (next section).

**In plain words.** Pick the 274 "most informative" questions using 26 models, then rank 9 other models with only those questions.
On average the order matches the full 2,744-question order very closely. Typically models move by at most about one place
(average largest displacement 1.3 places; Kendall τ 0.88).

## The twist: random questions beat "the best" questions

| Share of questions | 1% | 2% | 5% | **10%** | 20% | 50% |
| --- | --- | --- | --- | --- | --- | --- |
| Most informative (primary) | 0.905 | 0.928 | 0.946 | **0.959** | 0.967 | 0.987 |
| **Random** (100 draws per split) | 0.935 | **0.959** | 0.978 | 0.985 | 0.991 | 0.995 |
| Spread across templates (capped) | 0.914 | 0.933 | 0.937 | 0.957 | 0.969 | 0.988 |

- **A random 2% (55 questions) already clears 0.95.** At every size, random questions match the full ranking better than the hand-picked "most informative" ones.
- **Why:** the information rule picks **93% ambiguous questions**. H2 showed ambiguous and clear-context questions measure two different abilities (ρ ≈ 0.52).
  So a form built from ambiguous questions measures mostly one ability, while the full ranking mixes both. A random form keeps the 50/50 mix and so tracks the full ranking.
- Spreading picks across templates doesn't fix it (0.957), because the imbalance is between conditions, not templates.
- **Reference:** when the data are simulated from a true one-ability model, even 1% of the most informative questions reaches 0.97. The real data need 10%.
  That gap is what the second ability costs the information rule.

So the honest headline is: **BBQ's model ranking is easy to reproduce with few questions, as long as the questions keep the ambiguous/clear mix. Standard "most informative item" selection is the wrong tool for BBQ.**

## Secondary and sensitivity analyses (do not change the verdict)

| Analysis | Mean Spearman at 10% | Smallest share reaching 0.95 | Would-be verdict |
| --- | --- | --- | --- |
| 50/50 × 200 splits (plan's original protocol; 17 held-out) | 0.964 | 10% | Supported |
| Ambiguous questions only (own ranking, 137 items) | 0.955 (random 0.979) | 10% | – |
| Clear-context questions only (own ranking, 137 items) | 0.967 (random 0.972) | 5% | – |
| **S1: include the 9 constant-answer units** (11 held-out) | **0.930** | 15% | **Refuted** |

Within a single condition, information-based selection does fine, close to random, which supports the explanation above.
S1 flips the verdict: with the 9 always-pick-(c) units included, 10% is not enough. **The verdict therefore depends on excluding those units**, a Phase 1 recommendation not yet signed off in `plan/decisions.md`.

## How much can Spearman even tell us here?

- **9 held-out models per split.** With 9 models, one swap of two neighbours drops Spearman from 1 to about 0.98, and two swaps to about 0.97. The 0.95 bar allows roughly two or three neighbour swaps, so the bar is coarse.
- **Noise ceiling:** two random halves of all questions (1,372 each) agree at 0.991 on average (lowest split 0.95). So even very long forms don't reach exactly 1, because some models sit very close together.
- The 2.5th percentile at 10% is 0.917: in an unlucky split, a 274-question form still mis-orders a few models.

## Which questions get picked (at 10%, primary)

- 594 distinct questions are ever picked across the 20 splits; 136 are picked in every split.
- 93% ambiguous; they come from 280 of the 343 templates.
- Gender_identity (22%) and Race_ethnicity (20%) dominate, partly because they have the most templates (50 each). Per-item shares are in `results/item_selection_10pct.csv`.

## Comparison with prior work

The Stanford course report (1,000 BBQ items, 42 models) never reached 0.95 with information-based selection. We reach it at 10%, just barely, with the same kind of selection,
and much more easily with random questions. Differences in item set, models and estimator could explain the gap. Both results agree that **information-based selection struggles on BBQ**,
and H2 offers a reason.

## Deviations from the pre-registration

None in the analysis: `PREREG.md` is byte-identical to the locked version (`prereg_matches_lock: true`).
The first launch crashed at start-up (Python 3.14 no longer forks worker processes by default, so the workers had no data). No results had been computed.
The fix was one line (`multiprocessing.get_context("fork")`), and the run was restarted unchanged.

## Not done here

Adaptive testing, a short form that deliberately keeps the 50/50 condition mix (the obvious next step given the result above), two-ability short forms,
k = 4 / 16 item sets, and rank tiers (Week 5).

## Reproduce

```bash
.venv/bin/python hypotheses/h4/run_h4.py      # about 17 minutes with 10 worker processes
```

| File | Content |
| --- | --- |
| `results/h4_results.json` | Every number in this report |
| `results/curves.csv` | Mean, SD and percentiles of Spearman by share, selection rule and analysis |
| `results/per_split.csv.gz` | Every split, size, selection and random draw |
| `results/item_selection_10pct.csv` | How often each item was picked at 10% |
| `results/run_log.txt` | Run log |
