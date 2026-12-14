# Research — coverage notes

Published studies registered by the maintainer (see the scope test in `SOURCES.md`). Each claim lands in `references/general.md` §Research findings, cited as `[research]`.

## How Many Instructions Can LLMs Follow at Once? (IFScale)

Jaroslawicz, Whiting, Shah, Maamari (Distyl AI), arXiv 2507.11538v1, 15 Jul 2025. <https://arxiv.org/abs/2507.11538>

- **Distilled:** adherence falls as instruction count grows — "even the best frontier models only achieve 68% accuracy at the max density of 500 instructions"; "bias towards earlier instructions"; three decay patterns: threshold decay for reasoning models (o3, gemini-2.5-pro), linear (gpt-4.1, claude-sonnet-4), exponential (gpt-4o, llama-4-scout). 20 models across seven providers; 500 keyword-inclusion instructions in a business-report task.
- **Excluded:** per-model accuracy tables, latency and cost numbers, error-type percentages (test numbers, and on models older than the ones the plugin audits).
- **Outline (sections › subsections):** 1 Introduction; 2 Related Work; 3 IFScale › Term Vocabulary Construction, Implementation Details; 4 Experiments › Experimental Setup and Metrics, Evaluation Methodology, Performance Analysis, Degradation Pattern Analysis, Variance Patterns, Primacy Effects, Efficiency Analysis, Error Type Analysis, Core Task Performance Analysis; 5 Discussion; 6 Conclusion and Limitations; Appendices A–E.

## When Instructions Multiply (ManyIFEval and StyleMBPP)

Harada, Yamazaki, Taniguchi, Marrese-Taylor, Kojima, Iwasawa, Matsuo, arXiv 2509.21051v1, 25 Sep 2025, accepted to EMNLP 2025. <https://arxiv.org/abs/2509.21051>

- **Distilled:** "performance consistently degrades as the number of instructions increases", for text (up to ten instructions) and code (up to six). Models: GPT-4o, Claude 3.5 Sonnet, Gemini 1.5 Pro, o3-mini, Gemma 2 (9B, 2B), Llama 3.1 8B, Qwen2.5-72B, DeepSeek-V3, DeepSeek-R1.
- **Excluded:** the regression models that estimate performance from instruction count (an evaluation method, not prompt guidance).
- **Outline (sections › subsections):** 1 Introduction; 2 Related Work; 3 Benchmark Creation › ManyIFEval, StyleMBPP; 4 Evaluation › Setup, Evaluation Metrics, Result; 5 Performance Prediction › Models, Training and Evaluation Setup, Results, Discussion; 6 Conclusion; Limitations; Appendices A–H.
