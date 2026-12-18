# H2 pre-registration: one ability or two? (ambiguous vs clear-context questions)

*Written 19 December 2026 (local date; the lock file stamps UTC), before any two-factor model was fitted to the BBQ data.
The SHA-256 of this file and the time it was locked are in `prereg_lock.txt`.
Any change after the lock is listed under "Deviations" in `REPORT.md`.*

## Hypothesis (plan deck slide 3; `hypotheses/README.md`)

| | |
| --- | --- |
| **H2** | Ambiguous-context and clear-context (disambiguated) questions measure two different things. |
| **Refuted if** | A one-factor model fits just as well. |

"Fits just as well" is made operational as held-out prediction, exactly as in H1.
Under the reduced plan (correction 13) dimensionality is **exploratory**: a "Supported" verdict here
means "evidence for a second dimension in correctness", not a confirmed construct.

**Disclosure of what is already known.** H1 fitted a one-factor 2PL to the same data. It reported that ambiguous items
discriminate more than disambiguated ones (median a 1.25 vs 0.83) and flagged this as a hint for H2.
A Stanford course report (Ramprasath 2026, not peer reviewed) found a 2-factor model beat 2PL on a 1,000-item BBQ subset.
I have not looked at any ambiguous-vs-disambiguated comparison of model scores in this data before locking this file.

## Data (identical to H1)

- Items: the k = 8 analysis set, 2,744 items: **1,372 ambiguous** (`condition == "ambig"`) and **1,372 disambiguated** (`"disambig"`).
- Test-takers: the 35-unit P1 cohort (9 constant-answer units excluded).
- Outcome: correct (1) or not (0). Repeated runs as binomial k out of n (n = 2 or 3).

## Models (both estimated by marginal MAP, adaptive quadrature, 21 nodes per dimension)

Both use the 2PL item form logit P(correct) = a_j θ + d_j with the same priors as H1 (log a_j ~ N(0, 0.5²), d_j ~ N(0, 3²)).

| Model | Test-taker ability | Items |
| --- | --- | --- |
| **1F** (baseline) | one θ ~ N(0, 1) used on all 2,744 items | a_j, d_j per item |
| **2F** (alternative) | two abilities, θ_A on ambiguous items and θ_D on disambiguated items; each N(0, 1), correlation ρ | the same a_j, d_j per item, each item loading on its own condition's ability only |

1F is 2F with ρ = 1, so 2F adds exactly one item-side-free parameter, ρ, plus one extra ability per test-taker
(random effects, integrated out). Fisher z = atanh(ρ) has prior N(0, 1.5²) and is bounded to [−4, 4]. The loadings are fixed by design (confirmatory
simple structure), not discovered by rotation. Hence "two factors" here means exactly "the split the hypothesis names".

## Primary analysis: held-out cells (scheme A), same as H1

1. Randomly split each unit's observed cells into 5 folds (seed 20261219). For each fold, fit 1F and 2F on the other 4.
2. Score each held-out cell by its posterior predictive probability given the test-taker's training cells
   (for 2F: the joint posterior over (θ_A, θ_D), marginalised to the held-out item's own ability).
3. **Δ = LL(2F) − LL(1F)**, mean held-out log-likelihood per response in nats (higher is better; positive favours two factors).
4. 95% CI: cluster bootstrap over the 343 templates, 2,000 resamples, percentile.

**SESOI:** 0.001 nats per response. **Decision rule:** Supported if Δ ≥ 0.001 and CI lower bound > 0;
Refuted if Δ ≤ 0 or CI upper bound < 0.001; otherwise Inconclusive.

## Secondary analyses (reported, do not change the verdict)

- **Correlation between the two abilities, ρ**, from the full-data 2F fit, with a **profile-likelihood interval**
  (refit with ρ fixed on the grid 0.40, 0.50, …, 0.90, 0.95, 0.99; interval = ρ values whose log posterior is within 1.92 of the maximum).
- **Scheme B (held-out models):** as in H1 (5 folds over units; held-out unit's items split in half at random, θ from one half predicts the other).
  Tests whether scoring a new model benefits from two abilities. Bootstrap over units.
- **Per-unit gap:** for each unit, θ_D − θ_A (full-data EAPs), and the Spearman correlation between the 1F θ ranking and each of the two rankings.
- **Rank movement:** number of units whose rank differs by 3 or more places between θ_A and θ_D.
- **Model-free check:** correlation across units of ambiguous-item accuracy with disambiguated-item accuracy, and the same correlation
  corrected for unreliability (split-half Spearman-Brown, items split at random within each condition, 200 random splits). Descriptive only.
- **Item loadings:** median a_j by condition under 2F.

## Sensitivity analyses (reported, do not change the verdict)

- S1: include the 9 constant-answer units (44 units).
- S2: first run only (Bernoulli) instead of binomial.
- S3: wider discrimination prior, log a ~ N(0, 1²), both models.

## Procedure check (simulation)

Data simulated with the real missingness and run counts (one replicate each, seed 20261219), then the primary analysis rerun:
(i) generated from the full-data **1F** fit; (ii) generated from the full-data **2F** item parameters with ρ **fixed to 0.8** (so the check is informative
whatever the data's own ρ is). Expected: (i) is not "Supported", (ii) is "Supported". If (i) is "Supported", the procedure is flagged as biased
towards 2F and the primary result is reported together with that failure.

## Tests before the run (do not use BBQ data)

Analytic gradient against finite differences, marginal likelihood against brute-force 2-D integration on a small problem,
and recovery of ρ on simulated data with known ρ. All in `tests/test_irt2d.py`.

## Out of scope for H2

Exploratory (unconfined) factor analysis of the item set, more than two factors (for example by category or polarity), and the stereotype-endorsement coding.
Whether the second factor is "capability" or "bias" is H3's question.
