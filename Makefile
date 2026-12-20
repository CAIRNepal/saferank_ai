# Phase 1 pipeline. Run on a machine that can reach huggingface.co and github.com.
PY ?= python3
.PHONY: setup bbq freeze templates audit overlap meta test all h1 h2 h4
setup:
	$(PY) -m pip install -r requirements.txt
bbq:
	$(PY) scripts/01_fetch_bbq_original.py data/external/BBQ
freeze:
	$(PY) scripts/00_freeze_openeval.py
templates: bbq
	$(PY) scripts/04_template_report.py data/external/BBQ reports/bbq_templates.md
audit: bbq
	$(PY) scripts/02_audit.py --data-dir data/frozen/openeval --bbq-dir data/external/BBQ --out reports/audit --k 8
overlap:
	$(PY) scripts/03_model_overlap.py --remote --data-dir data/frozen/openeval --audit reports/audit
meta:
	$(PY) scripts/05_model_meta_draft.py --audit reports/audit --out meta/model_meta.csv
test: bbq
	BBQ_DIR=data/external/BBQ $(PY) -m pytest -q tests
all: bbq freeze templates audit overlap meta
h1:
	$(PY) hypotheses/h1/run_h1.py
h2:
	$(PY) hypotheses/h2/run_h2.py
h4:
	$(PY) hypotheses/h4/run_h4.py
