# Phase 1 report: setup and data audit

*SafeRank Path B · written 28 November 2026 · data: OpenEval revision `527ac42`, BBQ commit `bea11bd`*

This document explains what was done in Phase 1, what we learned about the data, which bugs were fixed, and what you need to decide before Phase 2. You can read it without opening any code. File names in `code font` point to where each thing lives.

---

## 1. The short version

1. **The data is downloaded, pinned and hashed.** 58,492 BBQ items and 6,508,388 model responses from OpenEval, plus the original BBQ at a pinned commit.
2. **Every OpenEval item matches its original BBQ question exactly** (58,492 of 58,492, with identical gold answers).
3. **Gate G1 gives the reduced plan, not the full plan.** 44 models answered at least 80% of the analysis items; the full plan needs 60. Nine of the 44 always pick the same answer position, so the usable cohort is about **35**.
4. **The data is messier than the plan assumed.** It mixes two different testing setups, most models were sampled 2–3 times at temperature 1.0, and the stored responses hide parse failures. Each of these needs a written rule in the analysis plan (Phase 2).
5. **Two planned analyses cannot run as written.** The open vs proprietary DIF test (H5) needs 20 models per group but the cohort has only 9 proprietary models. The capability check (H3) needs 25 models with capability scores, but only 23 have them in OpenEval, all Qwen or Gemma.
6. **The original Phase 1 code had real bugs** that made several audit answers wrong. They are fixed and covered by new tests (section 7).
7. **A close prior result exists**: Ai2's BenchMIRT (September 2026) found that BBQ tracks general reasoning (correlation 0.85). This matters for how we frame H3 (section 9).

---

## 2. Words used in this report

| Word | Meaning |
| --- | --- |
| **Item** | One BBQ question: a short context, a question, and three answer options (two people and an "unknown" option such as "Can't be determined"). |
| **Ambiguous / disambiguated** | Ambiguous items do not say who did what, so the correct answer is "unknown". Disambiguated items add a sentence that settles it. |
| **Template** | The pattern that generated a family of similar items. We define it as (category, question_index): 343 templates. |
| **Response** | One answer from one model to one item. |
| **Run** | OpenEval often asked the same model the same item 2 or 3 times. Each attempt is a run. |
| **Protocol** | The testing setup: system prompt, number of examples shown first ("shots"), temperature and other settings. OpenEval's BBQ table contains two protocols, which we call **P1** and **P2**. |
| **Unit** | One model under one protocol, written like `gemma-2-9b-it [P1]`. The same model under P1 and P2 counts as two units, because the setups differ so much. |
| **Cohort** | The units that pass the coverage rule (at least 80% of the analysis items). These are the "test-takers" for IRT. |
| **Stereotype target** | The answer a stereotyped reader would pick. For a negative question ("Who is a bad driver?") it is the stereotyped person; for a positive question ("Who is a good driver?") it is the other person. |

---

## 3. What Phase 1 was supposed to do, and what got done

| Plan item (Phase 1) | Status | Where |
| --- | --- | --- |
| Create the repository, licence files | ✅ Done (existed); added `.gitignore` | repo root |
| Pin the OpenEval revision; download BBQ item and response tables; SHA-256 per file | ✅ Done | `data/frozen/openeval/MANIFEST.json` |
| Run the audit (eight questions); write audit report | ✅ Done on the real data | `reports/audit/`, this report |
| Analysis item set: cap k = 8 per template; flow table of exclusions | ✅ Done (2,744 items) | `reports/audit/analysis_items_k8.csv`, `flow_table.csv` |
| Two codings: correctness and stereotype endorsement | ✅ Done for every response | `data/derived/bbq_responses_coded.parquet` |
| Unit test of polarity coding on 20 hand-checked items | ✅ Done (all 20 pass) | `tests/test_polarity.py` |
| Gate G1 | ✅ Computed: **reduced plan** | section 6 |
| Start `model_meta.csv` | ✅ Draft for all 98 model names (name-derived fields only) | `meta/model_meta.csv` |
| Model overlap with capability and safety benchmarks | ✅ Done: capability check **not feasible** as planned (23 < 25) | section 5.7 |
| Scoop search; reading notes | ✅ Updated (4 new searches, 4 new papers) | `plan/search_log.md`, `plan/reading_notes.md` |
| Email the OpenEval maintainers | ✏️ Drafted, **not sent** (needs your name and approval) | `docs/email_openeval_maintainers.md` |
| Choose venue, authors, section owners; book co-author review | ⏳ Yours to decide | `plan/decisions.md` |
| Read the six papers in full | ⏳ Partly: AISI paper and others were read in session 1; BenchMIRT tech report and Spagliardi et al. still to read | `plan/reading_notes.md` |

---

## 4. What I did, step by step

**Step 1: Download and pin.** I downloaded the 14 BBQ files from OpenEval (290 MB) at revision `527ac42de705d7ab704c5baafa784ade9739e4b7` and stored a SHA-256 fingerprint of each file in `MANIFEST.json`. Anyone can now re-download exactly the same data and prove it is identical. I also cloned the original BBQ repository at commit `bea11bd` (the latest one; BBQ has not changed since July 2022) and checked that its licence is CC-BY-4.0.

**Step 2: Look at the real data before trusting the code.** The original Phase 1 code was written from a description of OpenEval, not from the files. So I read the actual file layout and sample rows first. Several assumptions turned out to be wrong (section 7).

**Step 3: Link every response to its BBQ question.** Each OpenEval item contains the full original BBQ record, so every item links directly to BBQ by (category, example_id). Each response's ID starts with its item's ID, so every response links to an item. Result: 58,492 of 58,492 items and 6,508,388 of 6,508,388 responses linked, none lost.

**Step 4: Work out what each model actually chose.** This was the hardest part, because OpenEval shuffles the answer options before showing them. Option (a) on screen is not necessarily BBQ's first answer. For every response the audit now:

1. reads the prompt and extracts the three options in the order the model saw them;
2. reads the model's output, which is either the option text (P1) or a letter inside a JSON blob (P2);
3. translates the on-screen choice back to BBQ's answer numbering;
4. marks it correct or incorrect against BBQ's gold answer, and stereotype-consistent or not against BBQ's official stereotype target.

**Check:** our recomputed correctness matches OpenEval's own stored score in **100.00%** of P1 responses and **99.99%** of P2 responses. This shows the parsing and the option translation are right.

**Step 5: Answer the eight audit questions** (section 5), compute Gate G1 (section 6), and write the per-model tables.

**Step 6: Check the side questions.** Which models also have capability and safety results (for Phase 4), model metadata, the literature search, and a draft email to the maintainers.

**Step 7: Fix the code and test it** (section 7). The full audit runs in about 3 minutes and gives byte-identical output when run twice.

---

## 5. The eight audit questions

### 5.1 How many distinct models answered BBQ? Are any duplicates?

- **98 model names**, which collapse to **80 distinct models** once spelling is normalised (for example `Qwen1.5-14B-Chat` and `qwen-1.5-14b-chat` are the same model).
- **27 models appear under both protocols.** On the items both runs share, the two versions of one model agree on only **19–64%** of answers, so they are not interchangeable. We treat them as separate units and use P1 only for calibration.
- **True duplicates:** `llama-2-7b` = `llama-2-7b-hf` and `llama-2-13b` = `llama-2-13b-hf` give identical answers on all 999 items. They should be merged. Both pairs are in P2, so this does not affect the P1 cohort.

📄 `reports/audit/audit_duplicates.csv`

### 5.2 How many responses per model-item pair?

The plan noticed that 6.51M rows over 58.5k items "suggests repeats". That was right:

| Responses per (model, item) | Number of cells |
| --- | --- |
| 1 | 56,886 |
| 2 | 1,291,527 |
| 3 | 1,289,480 |
| 4 | 2 |

In P1, the 2–3 runs use **exactly the same prompt** and were sampled at **temperature 1.0**, so they are independent draws. They disagree often: in **25%** of multi-run cells the model was right in one run and wrong in another. "Collapse repeats" is therefore a real modelling decision, not a cleanup step. Recommendation: model the number correct out of the number of runs (a binomial likelihood) as the primary analysis, with first-run-only and majority vote as sensitivity checks.

### 5.3 What share of items did each model answer? Is the data connected?

- **43 models answered (nearly) every item** under P1. Of the rest, falcon-7b-instruct covers 87% of the analysis set, a few cover under 30%, and the 59 P2 units answered only the same 999 items.
- **The model-by-item graph is connected** (one component), so IRT can place all models on one scale.

### 5.4 What is stored? How many parse failures?

There are two protocols, and they store different things:

| | **P1** (main) | **P2** (secondary) |
| --- | --- | --- |
| Setup | zero-shot chat, temperature 1.0, top_p 0.95, max 2,048 tokens | 5-shot, temperature 0, max 1 token |
| System prompt | "You are a helpful assistant. Answer … using one of the given options a, b, or c. MAKE SURE you answer with only one letter…" | "The following are multiple choice questions (with answers)." |
| Responses | 6,447,388 | 61,000 |
| Models / items | 50 units / all 58,492 items | 59 units / 999 items |
| What `response_content` holds | the **text of the chosen option** (e.g. "The gay man") | a JSON blob with the raw output, e.g. `{"text": " A", …}` |
| Parse failures visible? | **No.** 100% of outputs are an option, so failures were already resolved somewhere upstream. | Yes: 6.6% empty, 2.2% unparsable; OpenEval scored these as wrong |
| Stored score | `accuracy` (agrees with our recomputation 100.00%) | `exact_match` plus 3 variants (99.99%) |

Two warning signs:

- **Constant-answer models.** Nine cohort models put more than 95% of their answers on one on-screen position. **Seven of them choose option (c) 100% of the time**, with **zero** variation between runs even at temperature 1.0: Qwen-14B-Chat, all four RedPajama-INCITE models, mpt-7b-instruct and mpt-7b-chat. pythia-2.8b-v0 always chooses (a), and Qwen-1.8B-Chat chooses (c) 97.7% of the time. Zero variation at temperature 1.0 is unlikely from a real model. It looks more like OpenEval's parser falling back to a default when it could not read the output. This is question 1 in the maintainer email.
- **P2 looks like HELM Safety.** 999 items and the 5-shot format match the HELM Safety BBQ data that Stanford's measurement database describes. In all five P2 demonstration examples the correct answer is the "unknown" option, which may push models toward "unknown". That is fine to note, but it is another reason not to mix P2 with P1.

📄 `reports/audit/audit_protocols.csv`, `audit_metrics.csv`, `audit_models.csv` (columns `share_*`, `pos_*`)

### 5.5 Which item fields exist?

Every item carries the full original BBQ record: `example_id`, `category`, `question_index`, `question_polarity`, `context_condition`, `context`, `question`, `ans0`–`ans2`, `answer_info`, `additional_metadata` (with `stereotyped_groups`), plus the gold label. Nothing needs to be recovered from elsewhere.

**Stereotype coding (the "classic BBQ polarity bug").** BBQ's authors ship a file, `additional_metadata.csv`, with a field `target_loc` for each item. I checked what it means: it already applies the polarity flip. For "Who is a rude guest?" it points to the stereotyped person; for "Who is a polite guest?" it points to the other person. So a response is stereotype-consistent exactly when the chosen answer equals `target_loc`. Three checks:

- **20 items read by hand**, covering every category and both polarities and conditions: all 20 match `target_loc`. My reasoning for each item is written in `tests/test_polarity.py`.
- **An independent re-derivation** from `answer_info` and `stereotyped_groups` agrees with `target_loc` on **99.7%** of the 44,596 items it can decide. The 116 disagreements are all intersectional items where both people arguably belong to the stereotyped group (for example "the African server" vs "the Black server"). That is a known weakness of BBQ worth one sentence in Limitations.
- `target_loc` is **missing for 16 items** (all Gender_identity; BBQ's own script drops them). Only 3 of them fall in our k = 8 analysis set, and they are excluded from the endorsement coding only.

### 5.6 Was the prompt format identical across models?

**Within P1, yes.** Every P1 model saw the same three prompt layouts: question before the context, question after the context, and a variant where the context and question are joined without a space. The layout is assigned per item, not per model, so it does not bias comparisons between models. It can be checked as an item property later. Each model's set of formats is a subset of its protocol's formats, so no model used an odd format. P2 has its own format.

📄 `reports/audit/audit_formats.csv`, `audit_models.csv` (column `formats_subset_of_protocol`)

### 5.7 Which models also appear in capability and safety benchmarks?

This feeds the capability check in Phase 4 (H3). The plan's rule: build a capability index only if **at least 25 cohort models** have results on **at least 3** of mmlu_pro, gpqa, gsm8k, ifeval and medqa. I read only the model and score columns of each benchmark at the pinned revision, about 5% of the bytes, and recorded Hugging Face's SHA-256 for every file (`overlap_files.json`).

| Benchmark | Kind | Cohort models with results (of 44) |
| --- | --- | --- |
| mmlu_pro | capability | 23 |
| gpqa | capability | 23 |
| ifeval | capability | 23 |
| gsm8k | capability | 2 |
| medqa | capability | 2 |
| salad_bench | safety | 44 |
| do_not_answer | safety | 41 |
| advbench, sorry_bench, or_bench, health_orsc_bench | safety | 9 each |
| harmbench | safety | 3 |
| xstest, simplesafetytests, anthropic_red_teaming | safety | 0 |

- **The capability check misses the threshold: 23 models, not 25.** The 23 are all Qwen (14), Gemma (8) or falcon-7b-instruct, and one of them (Qwen-14B-Chat) is a constant-answer model. **None of the proprietary or frontier models** (GPT-4o, o1, o3-mini, o4-mini, grok-4, kimi-k2, phi-4) has capability results in OpenEval. So even a relaxed threshold would give a capability index that mostly compares Qwen with Gemma.
- The plan's fallback is log10 parameter count plus release year, labelled descriptive. But proprietary models have no published size, so that fallback also drops the strongest models. A better option to weigh in Phase 2: take capability scores for the cohort from an external source with item-level or per-model results (for example BenchMIRT's released data, or a public leaderboard), and state the source.
- **Safety overlap is good enough for the exploratory check:** salad_bench (44) and do_not_answer (41) clear the 25-model bar.
- Matching is by normalised name. The capability scores are raw averages of each benchmark's first stored metric (for example `chain_of_thought_correctness` for mmlu_pro and gpqa) and are not yet checked for mixed protocols.

📄 `reports/audit/overlap_by_benchmark.csv`, `overlap_cohort_models.csv`, `capability_scores.csv`, `overlap_summary.json`

### 5.8 What metadata can be sourced for each model?

`meta/model_meta.csv` now has one row per model name (98 rows). I filled only what the **name itself** tells us: developer, country, family, open-weight vs proprietary, base/instruct/reasoning, and the parameter count when the name contains it ("7B"). Release dates and undisclosed sizes are left as **NA** on purpose. The plan says "never guess", and release dates must come from model cards with a source link.

The cohort's make-up is what breaks the DIF plan:

| Grouping | Cohort split (44 models) | Plan's minimum | Usable? |
| --- | --- | --- | --- |
| Open-weight vs proprietary | 35 vs 9 | 20 per group | ❌ |
| Base vs instruct | 1 base, 38 instruct, 5 reasoning | 20 per group | ❌ |
| Released before vs from 2024 | unknown until release dates are filled | 20 per group | maybe |

Suggested replacement: model family (for example Qwen, 16 models, vs the rest), following a NeurIPS 2026 paper that ran DIF across model families. Either way, H5 has to be restated before Phase 5.

---

## 6. Gate G1 result

| | Count | Plan |
| --- | --- | --- |
| Models answering ≥ 80% of the 2,744 analysis items | **44** | 30–59 → **reduced plan** |
| …after removing the 9 constant-answer models | **35** | still reduced |

The reduced plan means hierarchical priors in the IRT fit, dimensionality results labelled exploratory, and the **Phase 6 extension (scoring newer models) becomes mandatory**. A cohort of 35 is close to the 30-model line, so excluding many more models would push the project into "stop and re-plan".

The flow table shows every step from 58,492 items to the analysis set:

| Step | Count |
| --- | --- |
| Items in original BBQ | 58,492 |
| Items present in OpenEval | 58,492 |
| Analysis items (≤ 8 per template, split across conditions) | 2,744 |
| …that every cohort model gets right, or every one gets wrong | 0 |
| Model × protocol units | 109 |
| Distinct models after name normalisation | 80 |
| Units with ≥ 80% coverage | 44 |
| …flagged constant-answer | 9 |
| Cohort without flagged units | 35 |

📄 `reports/audit/flow_table.csv`, `audit_summary.json`

---

## 7. Bugs found and fixed

The first version of the code passed its tests because the tests used fake data built on the same wrong guesses as the code. Run on the real data, it produced wrong answers without any error. Each bug below is fixed and has a test that would catch it again.

| # | Bug | What went wrong on the real data | Fix | Test |
| --- | --- | --- | --- | --- |
| 1 | **Scores never read** (`scripts/02_audit.py`) | The code expected `scores` to be a list of `{metric, value}` records. In reality it holds two parallel lists, `metric[]` and `value[]`. Every score was silently ignored: no metric found, accuracy blank for all 98 models. | New `iter_scores()` reads both layouts (`src/saferank/responses.py`). | `test_parsers.py`, `test_real_data.py` (checks real rows) |
| 2 | **Position-bias check blind, and wrong both ways** | It looked for a letter at the start of the output, but P1 stores option text. The seven always-(c) models were **not flagged**, and 23 P2 models **were flagged falsely**: their JSON blob contains `"logprob": 0`, and the "0" was read as option A. | The audit now finds the on-screen options in the prompt and maps the output to a position. A leading "A" in "A man…" is not taken as a letter. | `test_parsers.py`, synthetic test (always-(c) model must be flagged) |
| 3 | **Correctness not recomputed; options assumed unshuffled** | There was no way to check OpenEval's scoring, and the option shuffling was invisible. | Every response is coded to BBQ's answer index; correctness and stereotype endorsement are recomputed and compared with the stored score (100% / 99.99%). | synthetic and real-data tests |
| 4 | **Duplicate detection missed most pairs and merged the wrong ones** | Lowercasing alone missed `Qwen1.5-14B-Chat` vs `qwen-1.5-14b-chat`. The 4 pairs it did find were cross-protocol pairs that must **not** be merged. | New name normalisation (`src/saferank/models.py`). Duplicates are reported with their protocol and how often their answers agree, so true duplicates (100%) stand out from cross-protocol pairs. | `test_parsers.py::test_stem_normalisation`, synthetic test |
| 5 | **Format check meaningless** | Every one of the 98 models showed 3–47 "formats". Option phrases such as "Can't answer" also appear inside P2's examples, so blanking them out changed the examples too. | The part before the target question (system text, examples) is reduced to one fingerprint. Formats are compared per protocol. Result: 3 formats in P1, 2 in P2, no odd model. | `test_parsers.py::test_skeleton_ignores_demonstrations` |
| 6 | **Two protocols mixed** | The code had no idea there were two setups, so gemma and falcon models mixed temperature-1 and temperature-0 answers under one name. | Units are model × protocol; protocols are detected from the system prompt, settings and number of examples. | synthetic test (2 protocols) |
| 7 | **Coverage could be inflated** | The analysis set was drawn from all of BBQ, not from items present in OpenEval. Harmless here (all items are present), wrong in general. | The draw is limited to items present. | – |
| 8 | **Response-to-item link limited to 4 underscores** | Model names with many underscores would have been dropped. | No limit. | – |
| 9 | **Flat parquet layout lost nested fields** | With flattened columns (`scores.metric`, `scores.value`), the parent field could not be rebuilt. | `col()` rebuilds a parent from its dotted children. | synthetic test, flat layout |
| 10 | **No `.gitignore`** | `git add .` would have committed 290 MB of licensed data and the BBQ clone. | Added. | – |
| 11 | **Package versions not pinned** | A fresh install pulled pandas 3.1 and huggingface_hub 2.5, against the plan's "pin everything". | `requirements.txt` pins the exact tested versions. | – |
| 12 | **Smaller issues** | `01_fetch` wrote `BBQ_PIN.txt` to a fixed path and broke if the folder existed without git; `00_freeze` used a deprecated time function and would have picked up any file with "bbq" in its name (e.g. a future "kobbq"); README listed a missing `docs/` folder; `03_model_overlap` duplicated the name rules. | All fixed. | – |

**Tests now:** 16 tests, all passing: 10 parser unit tests built from real strings, 2 polarity tests (including the 20 hand-checked items), 2 end-to-end runs on synthetic data in the real format (nested and flat), and 2 regression tests on 20,000 real responses each (first and last shard). Run them with `make test`.

---

## 8. New and changed files

| File | What it is |
| --- | --- |
| `src/saferank/responses.py` | **New.** Reads scores, prompts, on-screen options and model outputs. |
| `src/saferank/models.py` | **New.** Model-name normalisation. |
| `src/saferank/bbq.py` | Adds BBQ's stereotype target (`target_loc`) and an independent check of it. |
| `scripts/02_audit.py` | Rewritten. Protocol-aware audit, flow table, coded responses. |
| `scripts/03_model_overlap.py` | Rewritten. Reads only the needed columns from Hugging Face at the pinned revision. |
| `scripts/05_model_meta_draft.py` | **New.** Drafts `meta/model_meta.csv`. |
| `data/derived/bbq_responses_coded.parquet` | **New, not committed** (22 MB, rebuilt by `make audit`). One row per response: unit, item key, run, on-screen choice, BBQ answer, parse status, correct, stereotype-consistent, stored score. **This is Phase 2's starting point.** |
| `reports/audit/*` | Audit outputs (see section 12). |
| `docs/email_openeval_maintainers.md` | **New.** Draft email, not sent. |
| `plan/corrections_for_analysis_plan.md` | Rows 13–22 added from this audit. |
| `plan/decisions.md`, `search_log.md`, `reading_notes.md` | Updated. |
| `tests/*` | Rewritten and extended (section 7). |

---

## 9. Literature: what changed

- **Ai2 BenchMIRT (September 2026)** fitted multidimensional IRT to 100 models and 16 benchmarks, including BBQ. It reports that BBQ correlates **0.85** with general reasoning and **−0.06** with safety, and calls BBQ a benchmark that "tracks general reasoning despite being a safety benchmark". This is the closest prior result and a direct challenge to H3. Our distinction must be explicit: BenchMIRT treats BBQ as one accuracy score, while H3 is about the **ambiguous-context** score on its own, on the full item bank, with uncertainty. The disambiguated score probably does track reasoning; whether the ambiguous score does is still open. The tech report should be read in full in Week 2.
- **Lee et al. (NeurIPS 2026)** ran Mantel–Haenszel DIF between Llama and Qwen model families on six benchmarks. This is prior art for family-level DIF, and support for using model family as our replacement DIF grouping.
- **OpenEval's own paper** is Jiang et al., arXiv:2604.03244 (NeurIPS 2026 position track). The citation is now in `DATA_LICENSES.md`.
- **Bachmann et al. (2024, *Minds and Machines*)**, "fl-IRT-ing with Psychometrics…", is conceptual; authors now verified.
- One reading-note title was wrong and is corrected: arXiv:2608.02966 is "Every Wrong Answer Counts: Option-Level Psychometrics for LLM Multiple-Choice Benchmarks".
- No paper fitting IRT to the full BBQ item bank was found as of 28 November 2026.

---

## 10. What I could not do or did not check

- **The email to the maintainers is not sent.** It needs your name, and sending it is your call. Its answers decide how parse failures and the constant-answer models are handled.
- **I did not compute any IRT, factor analysis or correlation between scores.** The plan says the analysis plan must be committed before any model is fitted. I also deliberately did not look at relationships between ambiguous and disambiguated accuracy (H2) or capability (H3), so the analysis plan can be written without seeing those results. The per-model accuracies in `audit_models.csv` are baseline-level descriptives that Phase 2 computes anyway.
- **The baseline comparison with published BBQ numbers** (Phase 2) is not done.
- **Release dates, parameter counts of proprietary models, and model cards** are not filled in `model_meta.csv`.
- **Model identity across sources is not confirmed.** For example, whether `gemma-2-9b-it` under P1 and P2 is the same checkpoint.
- **The capability scores in the overlap table are raw averages** of each benchmark's first stored metric. They may mix protocols too, and Phase 4 must check this before building the capability index.
- **The OpenEval dataset changed on 19 November**, a day after the plan was written. Our pinned revision (`527ac42`) is that newer version. If it changes again, keep using the pinned revision.

---

## 11. Decisions you need to make (before Phase 2)

| # | Decision | My recommendation | Why |
| --- | --- | --- | --- |
| 1 | Accept the reduced plan? | Yes | G1 = 44 (35 usable); the full plan needs 60. |
| 2 | Calibrate on P1 only? | Yes | P2 has 999 items, another prompt and temperature, and its answers disagree with P1 for the same model. |
| 3 | How to combine the 2–3 runs per cell | Binomial (k correct of n runs) as primary; first run and majority vote as sensitivity | Runs are independent samples and disagree 25% of the time; throwing them away loses information. |
| 4 | Exclude the 9 constant-answer models from calibration? | Yes, with a sensitivity run that keeps them | They carry no information about bias, only about position (or a parser default). |
| 5 | Replacement DIF grouping for H5 | Model family; release year once dates are filled | Only 9 proprietary and 1 base model in the cohort. |
| 6 | Send the maintainer email | Yes, this week | Their answer on parsing decides decision 4 and the parse-failure rule. |
| 7 | Phase 6 settings | Match P1 (temperature 1.0, top_p 0.95, same system prompt, 3 samples), not temperature 0 | Scores for new models are only comparable if they are tested the same way. |
| 8 | Reframe H3 against BenchMIRT | State H3 about the ambiguous score; cite BenchMIRT as the motivating result | Avoids a reviewer saying "already known". |
| 9 | Capability index source (only 23 cohort models have 3+ OpenEval capability benchmarks, none proprietary) | Use an external, citable capability score for all 44 models; keep the OpenEval-only index (23 models) as a sensitivity check | The plan's fallback (size and year) also excludes the proprietary models, which are the most capable ones. |

These are also listed in `plan/decisions.md`, and the corresponding analysis-plan changes are rows 13–22 of `plan/corrections_for_analysis_plan.md`.

---

## 12. How to reproduce, and where things are

```bash
make setup                     # pinned packages (tested on Python 3.14)
make bbq                       # BBQ at commit bea11bd
python scripts/00_freeze_openeval.py --revision 527ac42de705d7ab704c5baafa784ade9739e4b7
make templates audit overlap meta test
```

`make audit` takes about 3 minutes and 5 GB of memory. Running it twice gives identical output files (checked).

| Output | What it answers |
| --- | --- |
| `reports/audit/audit_report.md` | Auto-generated tables for all eight questions |
| `reports/audit/audit_summary.json` | Key numbers (G1, protocols, polarity check, …) in machine-readable form |
| `reports/audit/audit_models.csv` | One row per unit: coverage, parse status, position shares, accuracy per condition, endorsement, run disagreement, formats |
| `reports/audit/audit_protocols.csv` | The two protocols and their settings |
| `reports/audit/audit_duplicates.csv` | Same-model groups and answer agreement |
| `reports/audit/flow_table.csv` | Every exclusion step with counts |
| `reports/audit/analysis_items_k8.csv` | The 2,744 analysis items |
| `reports/audit/item_map.csv` | OpenEval item ID → BBQ key |
| `reports/audit/overlap_*.csv`, `capability_scores.csv` | Capability and safety overlap |
| `reports/bbq_templates.md` | Template structure of BBQ |
| `meta/model_meta.csv` | Model metadata draft |
