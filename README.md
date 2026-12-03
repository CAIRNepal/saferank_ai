# SafeRank Path B

IRT calibration of BBQ item-level responses from OpenEval. Question: what does BBQ measure?
This repository holds Phase 1 (setup and data audit). **Start with [reports/PHASE1_REPORT.md](reports/PHASE1_REPORT.md)**: what was done, what was found, and what must be decided.

## Quick start (needs huggingface.co and github.com, about 6 GB free RAM, Python 3.12+)

```bash
make setup        # install the pinned Python packages
make bbq          # clone original BBQ at the pinned commit (CC-BY-4.0); writes data/external/BBQ_PIN.txt
make freeze       # download OpenEval BBQ tables (290 MB) at a pinned revision; writes MANIFEST.json with SHA-256
make templates    # reports/bbq_templates.md: 343 templates, item-set size J for k = 4, 8, 16, 32
make audit        # reports/audit/*: the eight audit questions, Gate G1, flow table (about 3 minutes)
make overlap      # reports/audit/overlap_*: which cohort models also have capability/safety results (reads columns remotely)
make meta         # meta/model_meta.csv draft, filled from model names only
make test         # unit tests, synthetic end-to-end test, real-data regression test
make h1           # H1: 2PL vs Rasch by held-out prediction (about 30 minutes)
```

`make freeze` records the OpenEval revision it downloaded. To reproduce this audit exactly, use
`python scripts/00_freeze_openeval.py --revision 527ac42de705d7ab704c5baafa784ade9739e4b7`.

## Layout

| Path | Content |
| --- | --- |
| scripts/00_freeze_openeval.py | Download at a pinned revision, hash files |
| scripts/01_fetch_bbq_original.py | Clone original BBQ at pinned commit |
| scripts/02_audit.py | Audit, Gate G1, flow table, coded responses |
| scripts/03_model_overlap.py | Model overlap with capability and safety benchmarks |
| scripts/04_template_report.py | BBQ template structure and item-set size |
| scripts/05_model_meta_draft.py | Draft model_meta.csv from model names |
| src/saferank/ | Readers, BBQ loader and stereotype target, item join, response parsing, model-name normalisation |
| tests/ | Parser unit tests, 20 hand-checked polarity items, synthetic end-to-end test, real-data regression test |
| plan/ | Search log, reading notes, decisions, corrections for the analysis plan |
| meta/ | model_meta.csv (draft) and its rules |
| docs/ | Draft email to the OpenEval maintainers |
| reports/ | PHASE1_REPORT.md (narrative), audit outputs (auto-generated) |
| hypotheses/ | One folder per hypothesis: pre-registration, analysis, results, report. H1 done (hypotheses/h1/REPORT.md) |
| src/saferank/irt.py | Rasch / 2PL / 3PL by marginal MAP with adaptive quadrature and binomial cells |
| data/ | Not committed except MANIFEST.json and BBQ_PIN.txt. data/derived holds the coded responses (rebuilt by make audit) |

## Rules

- Never commit raw data. Commit MANIFEST.json, scripts and derived tables. `.gitignore` enforces this.
- Pin everything: OpenEval commit hash, BBQ commit hash, package versions (requirements.txt).
- Cite OpenEval (Jiang et al., 2026, arXiv:2604.03244) and BBQ (Parrish et al., 2022). See DATA_LICENSES.md.

## Status

Phase 1 has been run on the real OpenEval data (revision 527ac42, downloaded 2026-11-28).
Gate G1: 44 models, so the **reduced plan** applies. Details and open decisions: reports/PHASE1_REPORT.md.
