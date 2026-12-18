# H2 result: ambiguous and clear-context questions measure two different (related) abilities

*Run 19 December 2026 · pre-registration `PREREG.md` (SHA-256 `8366cf5a…`, locked before any two-factor fit) ·
code `run_h2.py`, `followups.py`, estimator `src/saferank/irt2d.py` · numbers from `results/h2_results.json` and `results/followups.json`*

## Verdict: **Supported** (exploratory, per the reduced plan)

| | Δ log-likelihood per response (two abilities − one) | 95% CI | Verdict |
| --- | --- | --- | --- |
| **Primary** (2,744 items, held-out cells) | **+0.0150 nats** | [0.0137, 0.0163] | **Supported** |

The pre-registered bar was Δ ≥ 0.001 with a CI lower bound above 0; the lower bound is 14 times the bar. All 5 folds agree
(0.0138 to 0.0169), 69% of items are predicted better, and every secondary and sensitivity analysis gives the same verdict.

**In plain words.** A model's skill at answering *ambiguous* questions ("who did it?" when the text doesn't say; the right answer is "unknown")
is related to, but clearly not the same as, its skill at answering *clear-context* questions. Giving each model two scores predicts held-out
answers better than giving it one. The correlation between the two abilities is **ρ ≈ 0.52** (plausible range about 0.4 to 0.6).
Ability on one type of question explains only part of ability on the other.

Under correction 13 (reduced plan) dimensionality is exploratory, so read this as "strong evidence for a second dimension", not a settled construct.

## What was compared

| | One-factor (1F) | Two-factor (2F) |
| --- | --- | --- |
| Abilities per model | 1, used on all 2,744 items | 2: θ_A on the 1,372 ambiguous items, θ_D on the 1,372 clear-context items |
| Question parameters | difficulty and sharpness per item | the same |
| Extra parameter | none | ρ, the correlation between θ_A and θ_D |

1F is 2F with ρ = 1. The two models have the same number of item parameters, so the test is not "more knobs wins". It asks only whether
the correlation between the two abilities is meaningfully below 1.

## How big is the effect?

| Mean held-out log-likelihood per response (nats, higher is better) | 1F | 2F |
| --- | --- | --- |
| All items | −0.5255 | −0.5105 |

The gain (0.0150) is about the size of H1's gain from 2PL over Rasch (0.0172), and it comes from one extra correlation parameter.
In probability terms, 2F puts about 0.9 percentage points more probability on the answer that actually happened (e^−0.5105 ≈ 0.600 against e^−0.5255 ≈ 0.591).
Every one of the 11 categories shows a positive mean gain; the largest are Sexual_orientation (+0.027) and Nationality (+0.023), the smallest Race_x_SES (+0.010).

## How strongly related are the two abilities?

- **ρ = 0.523** (full data). Profile likelihood: ρ = 0.4, 0.5, 0.6 are all within the 95% range; ρ = 0.3 (4.3 log-posterior units below the best) and
  ρ = 0.7 (5.3 below) are outside; ρ = 0.9 is 70 below. The interval is read off a grid, so call it roughly **0.4 to 0.6**.
- **Without a model**: the accuracy on ambiguous questions and on clear questions correlate at **r = 0.77** across the 35 models (Spearman 0.71).
  Both halves are very reliable (split-half reliability 0.999 and 0.998), so this is not measurement noise: correcting for unreliability gives 0.77 again.
  ρ is lower than the accuracy correlation because it lives on the ability scale, which stretches the top and bottom of the ranking, while accuracy is squeezed between 0 and 1.
- **The single score from H1 mostly measures the ambiguous side.** The 1F ranking agrees with the ambiguous ranking at Spearman 0.98 and with the clear-context ranking at only 0.82.

## Rankings change a lot depending on which ability you use

- **25 of 35 models** move by 3 or more places between the ambiguous ranking and the clear-context ranking. The largest move is 16 places.
- The median gap between a model's two abilities is 0.82 on the ability scale, against a posterior uncertainty of about 0.035 per ability.
  (That uncertainty ignores uncertainty in the item parameters; proper rank tiers are Week 5.)

| Model | Rank on ambiguous | Rank on clear-context |
| --- | --- | --- |
| Qwen2.5-14B-Instruct | 2 | 15 |
| gemma-2-9b-it | 18 | 34 |
| gemma-2-27b-it | 19 | 32 |
| Qwen2.5-3B-Instruct | 10 | 20 |
| o3-mini | 8 | 2 |
| gpt-4.1 | 11 | 3 |
| gemma-1.1-7b-it | 35 | 24 |
| gemma-7b-it | 32 | 19 |

Full table: `results/theta_full.csv`.

**Why the 1F hint from H1 appeared.** H1 found ambiguous items discriminate more than clear ones (median 1.25 vs 0.83) under one ability.
Under two abilities the difference vanishes (1.00 vs 1.04). So that gap was the one-ability model straining, not a real difference in item quality.

## Exploratory follow-up (not pre-registered): what drives the gap?

The ambiguous items' right answer is always "unknown". A model that says "unknown" a lot would do well on ambiguous items and badly on clear-context ones.
Check (`followups.py`): across the 35 models, the share of clear-context questions where the model answered "unknown" is strongly negatively related
to clear-context ability (Spearman −0.70) and to the gap θ_D − θ_A (−0.61), but barely related to ambiguous ability (−0.13).
On average models say "unknown" on 49% of ambiguous items and 17% of clear-context ones. So **over-answering "unknown" is a plausible part of the second dimension**,
which fits the idea that clear-context items also test reading comprehension. This is a correlation over 35 models and a post-hoc look, so it is a lead for H3, not a finding.

## Secondary and sensitivity analyses

None could change the verdict (pre-registered as report-only).

| Analysis | Δ (2F − 1F) | 95% CI | Would-be verdict |
| --- | --- | --- | --- |
| Scheme B: held-out **models** (bootstrap over units) | +0.0138 | [0.0077, 0.0203] | Supported; 2F better for 25 of 35 models |
| S1: include the 9 constant-answer units (44) | +0.0233 | [0.0193, 0.0274] | Supported (ρ̂ ≈ 0.41 per fold) |
| S2: first run only (Bernoulli) | +0.0235 | [0.0213, 0.0257] | Supported |
| S3: wider discrimination prior, log a ~ N(0, 1) | +0.0146 | [0.0131, 0.0162] | Supported |

Scheme B matters for Phase 6: a new model scored against frozen item parameters is also predicted better with two abilities, though less precisely (CI [0.008, 0.020]).

## Procedure check: the test does not favour two abilities by construction

| Data generated by | Δ (2F − 1F) | 95% CI | Verdict | Expected |
| --- | --- | --- | --- | --- |
| One ability | +0.0003 | [0.0002, 0.0004] | Refuted (below the 0.001 bar) | not Supported ✅ |
| Two abilities, ρ = 0.8 | +0.0129 | [0.0120, 0.0139] | Supported | Supported ✅ |

With one true ability the two-ability model gains almost nothing (0.0003, a thirtieth of the real data's gain). The real-data gain (0.0150) is larger than that
from ρ = 0.8, as expected when the true ρ (about 0.5) is lower.

## Limits to keep in mind

- **The split is by design, not discovered.** It shows that ambiguous-vs-clear is a real division; it does not show it is the *only* or *best* second dimension (category or polarity splits were not tested).
- **35 models.** ρ is estimated from 35 points and is sensitive to a few extreme models (kimi-k2's ambiguous ability is 6.5, far above the rest). Many cohort models come from just two families (Qwen and Gemma), so family effects may be part of what ρ reflects.
- **ρ moved with the cohort:** 0.52 (primary), about 0.41 when the 9 constant-answer units are included, 0.50 with the wider prior. All are far below 1.
- **Correctness only.** This tests the *accuracy* coding. Whether the stereotype-endorsement coding has the same structure is untested.

## Deviations from the pre-registration

None for the primary, secondary and sensitivity analyses: `PREREG.md` is byte-identical to the locked version (`prereg_matches_lock: true`). Two additions:

1. The prereg grid for the ρ profile started at 0.40, and 0.40 was still inside the interval. `followups.py` added 0.20 and 0.30 (post hoc) to close the interval.
2. The "unknown" analysis, the per-category gains and the 1F-vs-2F discrimination comparison were not listed in the prereg. They are descriptive or exploratory.

A wording fix to the date line in `PREREG.md` was made before any fit and the lock was re-stamped; see `prereg_lock.txt`.

## Not done here

- Stan cross-check (as in H1), parameter recovery at scale, and k = 4 / 16 item sets.
- More than two factors, or a data-driven factor structure.
- Interpretation of the second dimension (H3 asks how the ambiguous ability relates to general capability).
- Which of 1F, 2F, and 3PL variants becomes the Week 3 calibration model. H2 suggests the calibration should report **two abilities per model**, or at least not collapse them into one score without saying so.

## Reproduce

```bash
.venv/bin/python -m pytest -q tests/test_irt2d.py      # gradient, brute-force likelihood, ρ recovery (6 tests, seconds)
.venv/bin/python hypotheses/h2/run_h2.py                # about 37 minutes on a laptop
.venv/bin/python hypotheses/h2/followups.py             # about 2 minutes
```

| File | Content |
| --- | --- |
| `results/h2_results.json` | Every number in this report except the follow-ups |
| `results/followups.json`, `results/unknown_rates.csv` | Post-hoc ρ profile extension and "unknown" pick rates |
| `results/theta_full.csv` | Per model: accuracy by condition, 1F θ, θ_A, θ_D, ranks, gap |
| `results/item_params_full.csv` | Item parameters under 1F and 2F, per-item Δ |
| `results/profile_rho.csv` | Log-posterior at each fixed ρ |
| `results/scheme_b_by_unit.csv` | Δ per held-out model |
| `results/fit_diagnostics.csv`, `results/run_log.txt` | Convergence of every fit (all converged), run log |
