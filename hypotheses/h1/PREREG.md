# H1 pre-registration: 2PL vs Rasch by held-out prediction

*Written 3 December 2026, before any IRT model was fitted to the BBQ data.
The SHA-256 of this file and the time it was locked are in `prereg_lock.txt`.
Any change after the lock is listed under "Deviations" in `REPORT.md`.*

## Hypothesis (from the plan deck, slide 3)

| | |
| --- | --- |
| **H1** | A 2PL model predicts unseen answers better than the simpler Rasch model. |
| **Refuted if** | Rasch does just as well or better. |

Why it matters: if every BBQ item discriminates equally (Rasch), the raw accuracy score is a sufficient
statistic for a model's position, and item weighting adds nothing. If 2PL wins, items differ in how
well they separate models, and accuracy is a lossy ranking statistic.

## Data (fixed by Phase 1)

- OpenEval revision `527ac42`, BBQ commit `bea11bd`, coded responses in `data/derived/bbq_responses_coded.parquet`.
- **Items:** the k = 8 analysis set, 2,744 items (`reports/audit/analysis_items_k8.csv`).
- **Test-takers:** protocol P1 units with at least 80% coverage of the analysis set, minus the 9 units
  flagged constant-answer (> 95% of answers on one displayed position). That leaves **35 units**.
  This applies the Phase 1 recommendations 2 and 4 (P1 only; exclude constant-answer units), which `plan/decisions.md` has not yet signed off.
- **Outcome:** correct (1) or not (0) against BBQ's gold label.
- **Repeated runs:** each (unit, item) cell holds k correct out of n runs (n = 2 or 3). Primary likelihood is
  binomial (Phase 1 recommendation 3). Cells with n = 0 are missing.

## Models

All are unidimensional, logit P(correct | θ) = a_j θ + d_j, with θ ~ N(0, 1), estimated by marginal maximum
a posteriori: 61-point Gauss–Hermite quadrature, L-BFGS on the full marginal log posterior with analytic gradients.
This follows correction 6 in `plan/corrections_for_analysis_plan.md` (regularised 2PL primary).

| Model | Item parameters | Priors |
| --- | --- | --- |
| **Rasch** (1PL) | one shared discrimination a; intercept d_j per item | log a ~ N(0, 0.5²); d_j ~ N(0, 3²) |
| **2PL** | a_j, d_j per item | log a_j ~ N(0, 0.5²); d_j ~ N(0, 3²) |
| 3PL (secondary, not part of the H1 decision) | a_j, d_j, lower asymptote c_j | as 2PL, plus logit c_j ~ N(logit(1/3), 1²) |
| Item-only baseline (context only) | p_j per item, no θ | Beta(1, 1) |

Rasch estimates its shared a, because θ's variance is fixed at 1. So Rasch and 2PL differ only in whether
discrimination varies by item.

## Primary analysis: held-out cells (scheme A)

1. Randomly split each unit's observed cells into 5 folds of equal size (seed 20261203).
2. For each fold, fit each model on the other 4 folds.
3. For each unit, compute the posterior over θ from its training cells. Score each held-out cell by its
   posterior predictive probability, log ∫ p_j(θ)^k (1 − p_j(θ))^(n−k) p(θ | training) dθ.
   This drops the binomial coefficient, which is the same for every model.
4. **Metric:** the mean held-out log-likelihood per response (nats), summed over all cells and divided by the total number of runs.
   **Δ = LL(2PL) − LL(Rasch)**; positive favours 2PL.
5. **Uncertainty:** cluster bootstrap of the per-cell Δ over the 343 templates, 2,000 resamples, percentile 95% CI.
   Templates are the sampling unit for items, and items within a template are correlated.

**Smallest effect of interest (SESOI):** 0.001 nats per response.

**Decision rule (primary: all 2,744 items, scheme A):**

| Verdict | Condition |
| --- | --- |
| **Supported** | Δ ≥ 0.001 and the 95% CI lower bound > 0 |
| **Refuted** | Δ ≤ 0, or the 95% CI upper bound < 0.001 |
| **Inconclusive** | anything else |

## Secondary analyses (reported, do not change the verdict)

- **Per condition:** the same scheme A on the ambiguous (1,372) and disambiguated (1,372) items separately.
- **Scheme B, held-out models:** 5 folds over the 35 units (seed 20261203). Item parameters are fitted on 4/5 of the units.
  For each held-out unit, its items are split in half at random: θ is estimated from one half and the other half is predicted, then the halves swap.
  The CI comes from a bootstrap over units (2,000 resamples). This tests scoring a new model on frozen item parameters (Phase 6).
- **3PL** and the **item-only baseline** in scheme A, for context.
- **Fold consistency:** Δ for each of the 5 folds.

## Sensitivity analyses (reported, do not change the verdict)

- S1: include the 9 constant-answer units (44 units).
- S2: wider discrimination prior, log a ~ N(0, 1²), for both models.
- S3: first run only (Bernoulli, run index 0) instead of binomial.

## Procedure check (simulation)

To make sure the procedure does not favour the more flexible model by construction, data are simulated with the real
missingness and run counts from (i) the full-data Rasch fit and (ii) the full-data 2PL fit (one replicate each,
seed 20261203). Scheme A is then applied. Expected result: (i) is not "Supported" and (ii) is "Supported". If (i) comes out "Supported",
the primary result is reported together with this failure and the procedure is flagged as biased.

## Also reported

Full-data fits of Rasch and 2PL: item parameters, unit EAP θ with posterior SD, and the distribution of the 2PL discriminations.
These feed Week 3 but are descriptive here.

## Out of scope for H1

Stan cross-check (second estimator), parameter recovery at scale, and the k = 4 and k = 16 item sets. These belong to the
Week 3 calibration work.
