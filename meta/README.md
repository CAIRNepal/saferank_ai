# model_meta.csv

One row per distinct model name in the OpenEval BBQ table (98). `make meta` writes a draft from the model names
(scripts/05_model_meta_draft.py). Only name-derived fields are filled; release_date and undisclosed sizes are NA.
When you fill a row by hand, change its source_url: rerunning `make meta` keeps rows whose source_url was edited.
Extra columns: protocols (P1, P2 or both) and in_g1_cohort.

| Column | Rule |
| --- | --- |
| model_name | Exactly as in OpenEval |
| model_name_normalised | saferank.models.stem: lowercase, org prefix, quantisation and -hf suffixes and punctuation removed |
| developer, developer_country | From the model card or developer site |
| release_date | ISO date of first public release of that version |
| parameters_billions | Number only; NA for undisclosed proprietary models |
| base_or_instruct | base, instruct, chat, reasoning; NA if unknown |
| open_weight_or_proprietary | open_weight or proprietary |
| family | Model family for the one-per-family sensitivity run (for example llama, qwen) |
| source_url, source_accessed | Where each value came from, and the date |

Never guess. Write NA and a note. A column left as NA is reported as missing in the paper.
Groups planned for DIF (Phase 5): open_weight_or_proprietary; release_date before or from 2024-01-01; base_or_instruct.
The audit found only 9 proprietary and 1 base model in the cohort, so the first and third groupings cannot run (see plan/corrections_for_analysis_plan.md, row 19). Release dates are the priority to fill.
