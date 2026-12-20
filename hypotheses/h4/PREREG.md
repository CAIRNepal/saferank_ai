# H4 pre-registration: can about 10% of the questions reproduce the full rankings?

*Written 19 December 2026 (local date; the lock file stamps UTC), before any short-form analysis was run.
The SHA-256 of this file and the time it was locked are in `prereg_lock.txt`.
Any change after the lock is listed under "Deviations" in `REPORT.md`.*

## Hypothesis (plan deck slide 3)

| | |
| --- | --- |
| **H4** | About 10% of the questions can reproduce the full rankings. |
| **Refuted if** | It takes more than 10% to get close. |

The plan expects H4 to **fail** (correction 8: the Stanford report found BBQ "irreducible", with Spearman never reaching 0.95 on 1,000 items), and a failure is a reportable result.

**What is already known.** H1 showed 2PL beats Rasch; H2 showed ambiguous and clear-context questions carry two related abilities (ρ ≈ 0.52),
so a one-number ranking compresses two things. Both use the same data as here. No short form has been built on this data before this lock.

## Definitions

- **Full ranking:** models ranked by their unidimensional 2PL ability θ (EAP) from all 2,744 analysis items, using item parameters calibrated on the calibration models of that split (same scale as the short form).
- **Short form at fraction f:** the n = round(f × 2,744) items chosen on the calibration models only. A held-out model's short-form θ is its EAP from those n items alone, with the same calibration item parameters.
- **"Reproduces" / "close":** mean Spearman correlation between short-form θ and full-form θ of the **held-out** models, averaged over splits, **≥ 0.95** (the Stanford report's threshold).
- **Item selection (primary): maximum information.** For each item, total 2PL Fisher information over the calibration models' θ: I_j = Σ_m a_j² p_j(θ_m)(1 − p_j(θ_m)). Take the n largest.

## Data (identical to H1 and H2)

k = 8 analysis set (2,744 items, 343 templates), the 35-unit P1 cohort, binomial cells (k correct of n runs), 2PL with H1's priors (log a ~ N(0, 0.5²), d ~ N(0, 3²)), adaptive quadrature (`src/saferank/irt.py`).

## Primary analysis (AISI protocol, correction 7)

1. 20 random model splits (seed 20261219): 26 calibration models, 9 held-out models (75/25).
2. In each split, fit 2PL on the calibration models, compute θ of the calibration models, rank items by information, and build short forms at
   f ∈ {1%, 2%, 5%, **10%**, 15%, 20%, 30%, 50%} (n = 27, 55, 137, **274**, 412, 549, 823, 1,372).
3. For the held-out models, compute short-form θ and full-form θ and their Spearman correlation.
4. **Baseline:** in each split and size, 100 random item draws of the same size, scored the same way.

**Decision rule (f = 10%, maximum information, primary protocol):**

| Verdict | Condition |
| --- | --- |
| **Supported** | mean Spearman over the 20 splits ≥ 0.95 |
| **Refuted** | mean Spearman < 0.95 |

Also reported, not deciding: the smallest f on the grid whose mean Spearman reaches 0.95 (or "none up to 50%"), the 2.5th and 97.5th percentiles across splits,
and the same at a looser 0.90 bar.

## Secondary analyses (reported, do not change the verdict)

- **50/50 × 200 splits** (the plan's original protocol; 18 calibration, 17 held-out models), maximum information, all sizes. No random baseline.
- **Template-capped selection:** items ordered by within-template information rank first, then by information, so the form spreads over templates
  (at most 1 item per template up to 343 items). Primary protocol.
- **Kendall τ** and the **largest rank displacement** among held-out models, primary protocol.
- **Noise ceiling:** in each primary split, two random halves of all 2,744 items (1,372 each), Spearman between the half-form θ of the held-out models.
  This shows how far even a large form falls short of 1 because of close-together models.
- **Per condition (exploratory, motivated by H2):** the same primary protocol run separately on the ambiguous items only (1,372) and on the clear-context items only (1,372),
  each with its own 2PL and its own full ranking; f applies to that condition's 1,372 items.
- **Which items get picked:** how often each item is selected at 10% across the 20 splits, by condition and category.

## Sensitivity analyses (reported, do not change the verdict)

- S1: include the 9 constant-answer units (44 units; 33 calibration, 11 held-out), primary protocol.

## Reference simulation (descriptive)

Data simulated from the full-data 2PL fit (35 units, real run counts, seed 20261219), which is unidimensional by construction, then the primary
analysis at all sizes. This shows what the procedure achieves when one ability is the truth, against which the real result can be compared.

## Out of scope for H4

Adaptive (computerised) testing, item selection using held-out models, k = 4 / 16 item sets, two-factor short forms, and rank tiers (Week 5).
