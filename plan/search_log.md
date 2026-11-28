# Scoop-search log (Phase 1)

Run on 18 November 2026. Repeat in Weeks 4 and 7 and append here.

| # | Query | Result relevant to BBQ + IRT |
| --- | --- | --- |
| 1 | item response theory bias benchmark BBQ language models latent trait calibration 2026 | AISI paper, Spagliardi, Adaptive Testing for LLM Evaluation, Growing pains, LLM Psychometrics review. No IRT-on-BBQ paper in the first page. |
| 2 | psychometric analysis of BBQ bias benchmark item response theory dimensionality LLM | **Found:** Stanford course report (Ramprasath 2026) fitting IRT to BBQ (42 models, 1,000 items). Also fl-IRT-ing (conceptual IRT for bias benchmarks) and LLM-NRM (option-level psychometrics, arXiv:2608.02966). |
| 3 | OpenEval Open-Eval-Commons huggingface dataset benchmarks BBQ models | OpenEval page: 31 benchmarks, 10,975,314 responses (21 Oct 2026). |
| 4 | ACL Rolling Review February 2027 submission deadline | ACL 2027: ARR deadline 4 Jan 2027. |
| 5 | heegyu bbq huggingface dataset ... | OpenEval's BBQ source (heegyu/bbq) has the original BBQ columns. |
| 6 | BBQ: A Hand-Built Bias Benchmark ... s_DIS s_AMB formula | Formulas confirmed. |
| 7 | Growing pains: Extensible and efficient LLM benchmarking via fixed parameter calibration | Confirmed: arXiv:2604.12843, Habba et al., MIRT with anchor items, 400+ models. |
| 8 | 10.1177/25152459251314798 ... | Schroeders and Gnambs (2025), sample-size planning framework for IRT. |
| 9 | Jodoin Gierl 2001 ... DIF effect size | Cutoffs 0.035 and 0.070 confirmed. |

## Not yet searched (do in Week 1)

- Semantic Scholar and Google Scholar for: "BBQ" with "item response theory", "BBQ" with "psychometric", "differential item functioning" with "language models".
- OpenEval homepage analysis demos (open-eval.com).
- Fantastic-Bugs (stair-lab/fantastic-bugs): which BBQ items it holds and how many models.
- Every Eval Ever (arXiv:2606.14516): whether it holds BBQ item-level data.

## Session 2: 28 November 2026 (Week 2 catch-up of the Week 1 list)

| # | Query | Result relevant to BBQ + IRT |
| --- | --- | --- |
| 10 | "BBQ" bias benchmark "item response theory" language models | **Found: Ai2 BenchMIRT** (blog 1 Sep 2026, tech report allenai.org/papers/benchmirt; 100 LLMs, 16 benchmarks, 34k items, multidimensional IRT). BBQ correlates 0.85 with its general-reasoning dimension and -0.06 with safety: "Tracks general reasoning despite being a safety benchmark." Also fl-IRT-ing (Bachmann et al. 2024, Minds and Machines, conceptual). No paper fitting IRT to the full BBQ bank found. |
| 11 | differential item functioning large language models benchmark bias psychometric 2026 | **Found:** Lee, Cho, Haber, Domingue, Koyejo, "Differential Item Functioning as an Item-Level Diagnostic for LLM Benchmarks" (NeurIPS 2026 poster): Mantel-Haenszel DIF, Llama vs Qwen families, six benchmarks (BBH and MuSR named; BBQ not mentioned on the page). Also a NeurIPS 2026 paper on near-tied rankings using low-DIF items, an EDM 2026 human-vs-chatbot DIF paper, and PrismEval (UW dissertation, DIF by prompt configuration). |
| 12 | OpenEval Open-Eval-Commons item-level evaluation responses paper Jiang 2026 | OpenEval paper confirmed: Jiang et al., arXiv:2604.03244 ("AI Evaluation Should Require Standardized Item-Level Data Releases", NeurIPS 2026 position track). Developer note 5 Sep 2026: 10.75M responses over 158k items. |
| 13 | stair-lab fantastic-bugs benchmark BBQ items models | Fantastic Bugs (NeurIPS 2025 D&B): BBQ 42 models x 1,000 items. AIMS measurement-db "helm_bbq": 999 items, responses from the HELM Safety leaderboard. This matches OpenEval's second protocol (P2: 999 items, 5-shot, temperature 0), so P2 is very likely HELM Safety data. |

Effect on the plan:
- BenchMIRT is the closest prior result and a direct threat to H3. Our distinction must be explicit: BenchMIRT scores BBQ as one accuracy number; H3 is about the ambiguous-context score separately from the disambiguated one, on the full item bank, with uncertainty. Expect the disambiguated score to track capability; whether the ambiguous score does is the open question.
- The NeurIPS DIF poster is prior art for DIF across model families. Cite it; our novelty is DIF on a bias benchmark, with bias-relevant model groupings.

Still not searched: Semantic Scholar API queries; OpenEval homepage demos (open-eval.github.io); Every Eval Ever (arXiv:2606.14516) BBQ holdings. Repeat in Week 4.
