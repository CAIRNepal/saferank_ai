# Hypotheses

One folder per hypothesis from the plan deck (`SafeRank_Path_B_Plan.pptx`, slide 3). Each folder holds:

- `PREREG.md`: the test, data, decision rule and analyses, written before any fit
- `prereg_lock.txt`: SHA-256 and time of the lock
- `run_*.py`: the analysis
- `results/`: machine outputs
- `REPORT.md`: the verdict, effect sizes and any deviations

| | Hypothesis | Refuted if | Status |
| --- | --- | --- | --- |
| [H1](h1/REPORT.md) | 2PL predicts unseen answers better than Rasch | Rasch does just as well or better | **Supported** (Δ = +0.017 nats/response, 95% CI [0.015, 0.020]) |
| [H2](h2/REPORT.md) | Ambiguous and clear-context questions measure two different things | A one-factor model fits just as well | **Supported** (Δ = +0.015 nats/response, 95% CI [0.014, 0.016]; ability correlation ρ ≈ 0.52); exploratory |
| H3 | The ambiguous-context bias score is more than general capability | It correlates above 0.8 with capability | Not started; capability source undecided (decisions.md #9) |
| [H4](h4/REPORT.md) | About 10% of the questions reproduce the full rankings | It takes more than 10% | **Supported, narrowly** (mean Spearman 0.959 at 10% vs bar 0.95; random 2% already reaches 0.95; refuted if constant-answer units are included) |
| [H5](h5/REPORT.md) | Fewer than 5% of questions show DIF between Qwen and other models (restated from open vs proprietary) | 5% or more show meaningful DIF | **Supported, but underpowered** (0 of 2,744 flagged; the test also misses planted DIF); exploratory |

Shared IRT code lives in `src/saferank/irt.py` (tests: `tests/test_irt.py`); the two-factor model is `src/saferank/irt2d.py` (tests: `tests/test_irt2d.py`); DIF is `src/saferank/dif.py` (tests: `tests/test_dif.py`).
