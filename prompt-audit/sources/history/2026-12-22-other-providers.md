# Source check — 2026-12-22 (every provider except Anthropic)

The freshness report of the 2026-12-22 check for OpenAI, Google, DeepSeek, Moonshot, Qwen, Meta and the research rows. Anthropic was checked the same day and has its own report, `2026-12-22.md`.

## How the check ran

Every index, hub page and registered page was fetched, with no fallback needed. Pages were compared by outline and sentence by sentence against 2026-12-13 copies or Web Archive captures. Three could only be read against their notes: the Gemini strategies page, Kimi's tool-calling guide, and Qwen's structured-output page (its only capture is from July).

## Models

| Provider | Model | Vendor status | Change | Prompting page | Model file |
|---|---|---|---|---|---|
| openai | GPT-6.3 Astra | active, newest | — | Using GPT-6.3 | `gpt-6-3-astra.md` |
| openai | GPT-6.2 Astra | active | — | Using GPT-6.2 | `gpt-6-2-astra.md` |
| openai | GPT-6.2 Sol | active, newest | — | Using GPT-6.2 | `gpt-6-2-sol.md` |
| openai | GPT-6.2 Cyber | active, approved organizations | **new** | none | none: provider file only |
| openai | GPT-6.1 Sol | active | — | Using GPT-6 | `gpt-6-1-sol.md` |
| openai | GPT-6.1 Terra | active, newest | — | Using GPT-6 | `gpt-6-1-terra.md` |
| openai | GPT-6 Astra | active | — | Using GPT-6 | `gpt-6-astra.md` |
| openai | GPT-6 Sol | active | — | Using GPT-6 | `gpt-6-sol.md` |
| openai | GPT-6 Luna | active, newest | — | Using GPT-6 | `gpt-6-luna.md` |
| openai | GPT-6 Cyber | active | — | none | none: provider file only |
| openai | GPT-5.6 Sol | active | — | Prompting guidance for GPT-5.6 Sol | none: provider file only |
| openai | GPT-5.6 Terra | active | — | none | none: provider file only |
| openai | GPT-5.6 Luna | active | — | none | none: provider file only |
| openai | GPT-5.6 Cyber | active | — | none | none: provider file only |
| openai | GPT-5.5 | active | — | none | none: provider file only |
| openai | GPT-5.5 Pro | active | — | none | none: provider file only |
| openai | GPT-5.4 | active | — | none | none: provider file only |
| openai | GPT-5.4 mini | active | — | none | none: provider file only |
| openai | GPT-5.4 Pro | active | — | none | none: provider file only |
| openai | GPT-5.2 | active | — | GPT-5.2 guide (archived) | none: provider file only |
| openai | GPT-5.2 Pro | active | — | none | none: provider file only |
| openai | Chat Latest | active | — | none | none: provider file only |
| openai | gpt-oss-120b | active | — | none | none: provider file only |
| openai | gpt-oss-20b | active | — | none | none: provider file only |
| openai | GPT-Rosalind | active, approved organizations | — | none | none: provider file only |
| openai | GPT-5.4 nano | deprecated, 2027-04-01 | — | none | none: provider file only |
| openai | GPT-5.3 Codex | deprecated, 2027-04-01 | — | Codex guide | none: provider file only |
| openai | GPT-5.1 | deprecated, 2027-04-01 | — | GPT-5.1 guide (archived) | none: provider file only |
| openai | GPT-5.5 Cyber Preview | deprecated, 2027-02-01 | — | none | none: provider file only |
| openai | GPT-4o | deprecated, 2027-01-14 | — | none | none: provider file only |
| openai | GPT-4o mini | deprecated, 2027-01-14 | — | none | none: provider file only |
| openai | GPT-4.1 | deprecated, 2027-01-14 | — | none registered | none: provider file only |
| openai | GPT-4.1 mini | deprecated, 2027-01-14 | — | none | none: provider file only |
| openai | GPT-5 | shut down 2026-12-11 | **retired** | GPT-5 guide (archived) | none |
| openai | GPT-5 mini | shut down 2026-12-11 | **retired** | none | none |
| openai | GPT-5 nano | shut down 2026-12-11 | **retired** | none | none |
| openai | GPT-5 pro | shut down 2026-12-11 | **retired** | none | none |
| openai | o3 | shut down 2026-12-11 | **retired** | none | none |
| openai | o3-pro | shut down 2026-12-11 | **retired** | none | none |
| google | Gemini Helium | active | **new** | none | none: provider file only |
| google | Gemini 4 Carbon | active | — (now written "Gemini Carbon") | own guide | `gemini-4-carbon.md` |
| google | Gemini 4 Argon | "deprecated"; requests route to Carbon since 2026-12-15 | **retired** (see below) | own guide, still up | none (`gemini-4-argon.md` removed) |
| google | Gemini 4 Neon | active | — | none | none: provider file only |
| google | Gemini 4 Hydrogen | active | — | none | none: provider file only |
| google | Gemini 3.8 Flash | active | — | none | none: provider file only |
| google | Gemini 3.6 Flash | active | — | none | none: provider file only |
| google | Gemini 3.5 Flash-Lite | active | — | none | none: provider file only |
| google | Gemini 3.1 Flash-Lite | active | — | none | none: provider file only |
| google | Gemini 3.1 Pro | preview | — | none | none: provider file only |
| google | Gemini 3 Flash | preview | — | section of the strategies page | `gemini-3-flash.md` |
| google | Gemini 2.5 Flash-Lite | active, earlier users only | — | none | none: provider file only |
| deepseek | V4.1 Flash | active, newest | status changed (served by the 1214 version since 2026-12-14, same id) | none | none: provider file only |
| deepseek | V4 Pro | active | — | none | none: provider file only |
| moonshot | Kimi K3.2 Flash | announced, not on the API platform yet | **new** | quickstart (new) | none: provider file only |
| moonshot | Kimi K3.1 Pro | active, newest | — | shared guides | none: provider file only |
| moonshot | Kimi K3.1 Pro high-speed | active | — | shared guides | none: provider file only |
| moonshot | Kimi K3 | active | — | agent guide | none: provider file only |
| moonshot | Kimi K2.7 Code | deprecated, late December 2026 | — | none | none: provider file only |
| moonshot | Kimi K2.7 Code high-speed | deprecated, late December 2026 | — | none | none: provider file only |
| moonshot | Kimi K2.6 | deprecated, late December 2026 | — | none | none: provider file only |
| qwen | Qwen4-Max | active, newest | — | shared guides | none: provider file only |
| qwen | Qwen4-35B-A3B | open weights | — | card, settings only | none: provider file only |
| qwen | Qwen3.8 Max, Flash and open weights | active | — | cards, settings only | none: provider file only |
| qwen | Qwen3.7 Max, Plus and Flash | active | — | shared guides | none: provider file only |
| qwen | Qwen3.6 (open weights) | active | — | model card | `qwen3-6.md` |
| qwen | Qwen3.6-Flash, US deployment | retires 2027-03-01 | status changed | shared guides | none: provider file only |
| qwen | Qwen3.5 (open weights) | active; hosted copies retire 2027-01-19 and 2027-03-01 | status changed | model card | `qwen3-5.md` |
| qwen | Qwen3.5-Plus | retires 2027-01-19 | status changed | shared guides | none: provider file only |
| qwen | Qwen3.5-Flash, `qwen-max`, `qwen-plus`, `qwen-flash` | retire 2027-03-01 | status changed | shared guides | none: provider file only |
| meta | Muse Spark 1.3 | active, newest | — | media and computer-use guides | `muse-spark-1-3.md` |
| meta | Muse Spark 1.2 | active | — | same | `muse-spark-1-2.md` |
| meta | Muse Spark 1.1 | active | — | same | `muse-spark-1-1.md` |
| meta | Muse Wonder | preview | — | computer-use guide | `muse-wonder.md` |
| meta | Muse Ember 1.1 | active, newest | — | computer-use guide | `muse-ember-1-1.md` |
| meta | Muse Ember 1.0 | active | — | computer-use guide | `muse-ember-1-0.md` |
| meta | Muse Spark Open | open weights | — | own guide | `muse-spark-open.md` |
| meta | Muse Glimmer 1.5 | open weights, newest | **new** | Muse Glimmer guide, new section | none: provider file only |
| meta | Muse Glimmer 1.0 | open weights | status changed (was "Muse Glimmer") | Muse Glimmer guide | `muse-glimmer-1-0.md` (was `muse-glimmer.md`) |
| meta | Llama 4 Maverick | not in Meta's list; weights published | — | model card | `llama-4-maverick.md` |
| meta | Llama 4 Scout | not in Meta's list; weights published | — | model card | `llama-4-scout.md` |

**Registered pages that cover no served model:**
- **Gemini 4 Argon guide:** nothing distilled rests on it alone.
- **GPT-5 guide:** still used as a provider-wide source.

**Argon.** Google's label is "deprecated", but new projects can't call it and existing requests go to Carbon. The registry treats it as retired, as it already did for other rerouted Gemini models.

## Discovery

| Provider | Index | Fetched via | New pages | Retired or moved |
|---|---|---|---|---|
| openai (Cookbook) | registry.yaml | index | — | — |
| openai (API docs) | API llms.txt | index, hub | — | — |
| google | aistudio.google.com llms.txt | index, hub | first seen in the index: Gemini 3.7 Flash guide (no prompt guidance) and 3.5 Flash guide (an action-budget line); both models are rerouted, so neither is registered | — |
| deepseek | sitemap | index, hub | `guides/computer_use` (app setup) and `news/news261214` (release note); not registered | — |
| moonshot | platform.kimi.ai llms.txt | index | `kimi-k3-2-flash-quickstart`: setup, plus prompt advice on length and scope | — |
| qwen | Model Studio llms.txt, Hugging Face | index, hub | — | — |
| meta | dev.meta.ai llms.txt | index, hub | — | — |

## Registered pages

| Provider | Source | Status | Last reviewed | Result | What changed |
|---|---|---|---|---|---|
| openai | GPT-5 guide | distilled | 2026-12-12 | unchanged | covers no served model now |
| openai | GPT-5.1 guide | distilled | 2026-12-12 | unchanged | — |
| openai | GPT-5.2 guide | distilled | 2026-12-12 | unchanged | — |
| openai | Codex guide | distilled | 2026-12-12 | unchanged | — |
| openai | GPT-5.6 Sol guidance | distilled | 2026-12-12 | unchanged | — |
| openai | Using GPT-6 | distilled | 2026-12-12 | unchanged | — |
| openai | Using GPT-6.2 | distilled | 2026-12-12 | unchanged | — |
| openai | Prompt engineering | distilled | 2026-12-13 | unchanged | — |
| openai | Rethinking skills and prompts | distilled | 2026-12-12 | unchanged | — |
| openai | Using GPT-6.3 | distilled | 2026-12-13 | unchanged | — |
| google | Prompt design strategies | distilled | 2026-12-12 | unchanged (read against the note only) | — |
| google | Gemini 4 Carbon guide | distilled | 2026-12-13 | CHANGED (names only) | title and headings say "Gemini Carbon"; the Carbon-or-Argon section is now "Choosing a Gemini 4 model" |
| google | Gemini 4 Argon guide | distilled | 2026-12-13 | unchanged | covers no served model now |
| deepseek | JSON Output | distilled | 2026-12-12 | unchanged | — |
| deepseek | Tool Calls | distilled | 2026-12-13 | unchanged | — |
| moonshot | Best Practices for Prompts | distilled | 2026-12-12 | unchanged | — |
| moonshot | JSON Mode | distilled | 2026-12-12 | unchanged | — |
| moonshot | response_format | distilled | 2026-12-12 | unchanged | — |
| moonshot | Build an Agent with Kimi K3 | distilled | 2026-12-12 | unchanged | — |
| moonshot | Tool Calling Best Practices | distilled | 2026-12-13 | unchanged (read against the note only) | — |
| moonshot | Partial Mode | distilled | 2026-12-12 | unchanged | — |
| moonshot | File-Based Q&A | distilled | 2026-12-12 | unchanged | — |
| moonshot | Kimi K3.2 Flash quickstart | found (new) | — | pending distillation | headings in `sources/moonshot.md` |
| qwen | Text-to-text prompt guide | distilled | 2026-12-12 | unchanged | — |
| qwen | Structured output | distilled | 2026-12-12 | unchanged (read against the note only) | — |
| qwen | Qwen3.5 and 3.6 cards | distilled | 2026-12-12 | unchanged | — |
| meta | Muse Spark Open guide | distilled | 2026-12-12 | unchanged | — |
| meta | Muse Glimmer guide | distilled | 2026-12-12 | CHANGED | new Muse Glimmer 1.5 section; the old sections now sit under Muse Glimmer 1.0, same advice |
| meta | Media understanding | distilled | 2026-12-12 | unchanged | — |
| meta | Computer-use agent | distilled | 2026-12-13 | unchanged | — |
| meta | Llama 4 model card | distilled | 2026-12-12 | unchanged | — |
| research | IFScale | distilled | 2026-12-14 | unchanged | still v1 |
| research | ManyIFEval | distilled | 2026-12-14 | unchanged | still v1 |

## Recommendation

The model lists, page rows and review dates were updated with this check. Refresh warranted for the advice itself, which is not distilled yet:

1. **Muse Glimmer 1.5** (`sources/meta-entries.md`). It joins the Muse Spark Open entries on system prompt structure, tools, the `Reasoning strength` line and media order.
2. **GPT-5 guide.** Its all-models claims in `references/providers/openai.md` need a current page behind them. The contradiction claim has one (GPT-5.6 and GPT-6); the other four were not checked.
3. **Kimi K3.2 Flash** (new entries in `sources/moonshot-entries.md`). State the length, and set workspace boundaries. This can wait until the model is on the API platform.

Excluded: Kimi's reasoning effort (API setting), DeepSeek computer-use setup, and Muse chat templates and special tokens.

## Moved out of the registry

- **Gemini 4 Argon: Developer Guide** (`https://aistudio.google.com/learn/gemini-4-argon-developer-guide`), last reviewed 2026-12-13. Argon requests route to Gemini 4 Carbon since 2026-12-15. The page is still up. Its structure and five tips match the Carbon guide's; its outline differs in the model name and in tips 3 and 4 ("Use multimodal references"; "Use Argon as an orchestrator"). Nothing distilled rested on it alone, so the advice it shared with Carbon stays, scoped to Carbon.
