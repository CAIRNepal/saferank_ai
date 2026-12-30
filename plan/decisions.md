# Decision sheet (fill in; Gate G1 week)

## Venue

| Option | Verified facts | Status |
| --- | --- | --- |
| ACL Rolling Review, ACL 2027 | ARR deadline 4 Jan 2027 (AoE). Long paper 8 pages plus unlimited references and appendices. Double-blind. No deanonymised preprint in the month before submission. Mandatory Limitations section. Responsible NLP checklist. Source: ACL 2027 call (LINGUIST List 37.3233, page updated 18 Oct 2026). | Recommended |
| Other venue | Not checked. | Name it and verify its rules here |

Chosen: ____________  Preprint policy checked: yes / no

## Authors and owners

| Name | Role | Owns (section or task) | Available Week 6 | Available Week 7 |
| --- | --- | --- | --- | --- |
|  | Analyst | Pipeline, IRT fits, DIF |  |  |
|  | Methods reviewer | analysis_plan.md, Methods, statistics review |  |  |
|  | Lead writer | Introduction, Discussion, Abstract |  |  |
|  | Reproducibility owner | Environment, make all, release |  |  |
|  | Phase 6 owner (optional) | Extension runs, bridge check |  |  |

Author order agreed: yes / no   (the author list cannot change at the ARR commitment stage)

## Other decisions

- Paper is bias-only and about what BBQ measures: yes / no
- Phase 6 API budget cap: ________
- Template definition = (category, question_index), k = 8: yes / no

## Decisions raised by the Phase 1 audit (28 Nov 2026)

See reports/PHASE1_REPORT.md for the evidence behind each one.

- Accept the REDUCED plan (G1 = 44 models; 35 without constant-answer models): yes / no
- Calibration cohort = protocol P1 only: yes / no
- Rule for the 2-3 repeated samples per cell: binomial (recommended) / first run / majority vote
- Exclude the 9 constant-answer models from calibration (sensitivity with them in): yes / no
- Replacement DIF groupings (open vs proprietary has only 9 proprietary models): release year / model family / other: **model family, Qwen (14) vs rest (21)**, chosen 22 Dec 2026 for H5; exploratory because both groups are under 20
- Capability index source (OpenEval has only 23 qualifying cohort models, none proprietary): external source ________ / OpenEval-only
- Send the email in docs/email_openeval_maintainers.md: yes / no (date sent: ______)
