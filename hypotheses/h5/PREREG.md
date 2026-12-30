# H5 pre-registration: do some questions behave differently for Qwen and non-Qwen models? (DIF)

*Written 22 December 2026 (local date; the lock file stamps UTC), before any DIF analysis was run.
The SHA-256 of this file and the time it was locked are in `prereg_lock.txt`.
Any change after the lock is listed under "Deviations" in `REPORT.md`.*

## Hypothesis, restated (correction 19; decision recorded in `plan/decisions.md`, 22 Dec 2026)

| | |
| --- | --- |
| **Deck H5** | Fewer than 5% of questions behave differently for open and proprietary models. Refuted if more than 5% show meaningful DIF. |
| **H5 as tested** | **Fewer than 5% of questions show meaningful DIF between Qwen-family models (14) and all other models (21).** |
| **Refuted if** | 5% or more of the 2,744 questions show meaningful DIF. |

Why restated: the cohort has 9 proprietary models, all near the top of the ability range, against the plan's minimum of 20 per group.
The user chose model family (Qwen vs rest), the plan's suggested replacement (Phase 1 report, recommendation 5; Lee et al., NeurIPS 2026).
Both groups are under 20, so **H5 is exploratory**.

**DIF** means: two models with the *same ability* have different chances of answering a question correctly, depending on their group.
A question with DIF is not measuring the same thing for both groups.

**Known before this lock.** H2: ambiguous and clear-context questions carry two abilities (ρ ≈ 0.52), and several Qwen2.5 models are much stronger on
ambiguous than on clear-context questions. If matching used a single ability, that profile difference alone would make many questions look like DIF.
I have not run any group comparison of item responses before this lock.

## Data (as H1, H2, H4)

k = 8 analysis set (2,744 items: 1,372 ambiguous, 1,372 clear-context; 343 templates), the 35-unit P1 cohort, binomial cells (k correct of n runs).
**Groups:** Qwen = `family == "qwen"` in `meta/model_meta.csv` (14 units: Qwen, Qwen1.5, Qwen2, Qwen2.5, Qwen3); rest = the other 21.

## Method: logistic-regression DIF per item (Swaminathan and Rogers 1990; effect size per Jodoin and Gierl 2001)

For each item j, with θ the matching ability of each model and G = 1 for Qwen:

| Model | logit P(correct) |
| --- | --- |
| M1 (no DIF) | b0 + b1 θ |
| M2 (uniform DIF) | b0 + b1 θ + b2 G |
| M3 (uniform + non-uniform DIF) | b0 + b1 θ + b2 G + b3 θ G |

- Fitted to the binomial cells (k of n per model). A weak ridge penalty (normal prior, SD 5) on b1, b2, b3 keeps estimates finite when a group answers an item all right or all wrong.
  The same penalty is used in every fit, including permutations.
- **Matching ability (primary): the ability the item measures**, θ_A for ambiguous items and θ_D for clear-context items, taken from H2's two-factor fit
  (`hypotheses/h2/results/theta_full.csv`). This follows from H2: an item should be matched on its own trait.
- **Test statistic:** likelihood-ratio statistic of M3 against M1.
- **p-value: permutation over models.** The Qwen label is reshuffled across the 35 models 20,000 times (seed 20261222), keeping 14 vs 21. Every item uses the same permutations.
  p = (1 + number of permutations with a statistic ≥ observed) / 20,001. This respects the fact that the 2–3 runs of one model are not independent evidence.
- **Multiplicity:** Benjamini–Hochberg false discovery rate over the 2,744 items.
- **Effect size:** Nagelkerke ΔR² (M3 minus M1), computed over the item's individual responses.

**Meaningful DIF** = BH-adjusted q < 0.05 **and** ΔR² ≥ 0.035 (Jodoin–Gierl "moderate" or "large").

**Decision rule:** share of the 2,744 items with meaningful DIF. **Supported** if the share is below 5%; **Refuted** if it is 5% or more.
Also reported: a 95% interval for the share from a template-cluster bootstrap of the item flags (2,000 resamples). This is descriptive and does not change the verdict.

## Power check (decides how to read a "Supported")

Data simulated with the real run counts from H2's two-factor item parameters and the 35 models' real θ_A and θ_D, with **no** DIF except in a random 10% of items,
where Qwen models get a shift of ±1.0 logit (half up, half down). The full primary procedure is then run, with 2,000 permutations to save time.
Reported: detection rate on the shifted items and false-flag rate on the others. **If detection is below 50%, a "Supported" verdict is reported as
"Supported, but underpowered": the test could not have seen DIF of that size.**

## Secondary analyses (reported, do not change the verdict)

- **Uniform vs non-uniform:** among flagged items, how many are explained by b2 alone (M2 vs M1, same permutation scheme).
- **Direction:** for each flagged item, which group is favoured at the pooled mean θ.
- **Where DIF sits:** flagged share by condition, category and polarity.
- **Answer position (replicating Lee et al.):** whether the on-screen position of the correct answer (a, b or c; fixed per item) predicts the direction of the group effect
  b2 across all items (Kruskal–Wallis test), and the flagged share per position.
- **Reference groupings:** the primary procedure (2,000 permutations) with 20 random 14-vs-21 splits of the models that ignore family. This shows the share flagged for an arbitrary grouping.

## Sensitivity analyses (reported, do not change the verdict)

- S1: **single-ability matching** (H1/H2 one-factor θ for all items). Expected to flag more items because of the H2 profile difference.
- S2: **purification:** refit the two-factor model on the items not flagged in the primary analysis, re-estimate θ_A and θ_D, and rerun the primary.
- S3: effect-size bar ΔR² ≥ 0.070 (Jodoin–Gierl "large"), and no effect-size bar (significance only).
- S4: first run only (Bernoulli).

## Out of scope for H5

Open vs proprietary and release-year groupings, Mantel–Haenszel and IRT-likelihood-ratio DIF, DIF in the stereotype-endorsement coding, and the 9 constant-answer units.
