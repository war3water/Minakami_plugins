# Google — source detail

Read by `check-sources` when it compares Google's pages. Each page section states what is distilled now, at which scope, and what is excluded; it is rewritten, never appended to, when the page changes (see "Keeping the registry bounded" in `SOURCES.md`).

## Known matches at last discovery (2026-12-22)

Under `https://aistudio.google.com/docs/`: `prompting-strategies`, `agent-setup-prompt`. Under `https://aistudio.google.com/learn/`: `gemini-4-carbon-developer-guide`, `gemini-4-argon-developer-guide`, `gemini-3-7-flash-developer-guide`, `developer-guide-gemini-3-5-flash`. Skipped by the rule: `lyria-prompt-guide`, `genie-prompting` (world generation), `latest-model`, the image and video prompt sections, the speech, transcription, image and video guides under `learn/`, and the "What's new" release notes (Gemini 3.5, 3.6, 3.7, 3.8, Gemini 4 Argon, Carbon, Hydrogen, Neon, and Helium).

## Seen, not registered

- `agent-setup-prompt`: a prompt to paste into a coding agent so it sets up the Gemini SDK; setup, not prompt guidance.
- `learn/gemini-4-argon-developer-guide`, `learn/gemini-3-7-flash-developer-guide`, `learn/developer-guide-gemini-3-5-flash`: guides for models whose requests route to a newer model. Argon's tips are the same as Carbon's; the 3.7 Flash guide has no prompt guidance; the 3.5 Flash guide's action-budget line has no served model to apply to.
- Gemini 4 Hydrogen and Neon and Gemini Helium have model pages and "What's new" release notes but no developer guide (Neon's and Helium's `/learn/` URLs return "Page not found"). Hydrogen's migration checklist says to declare tools natively rather than prompt for raw-text JSON tool calls, which is API guidance, not prompt guidance.

## Gemini prompt design strategies

The provider-wide page; its general sections apply to all Gemini models. Archived copies of `aistudio.google.com` pages carry no text, so content is compared by reading the live page against this note, and the outline against the snapshot.

- **Distilled (all models):** concise directives; end-of-context constraint repetition; explicit output schema; few-shot examples as a lever; one consistent delimiter style; define ambiguous parameters; verbosity is opt-in; chain-of-thought scaffolds are unnecessary while a short depth request remains a lever; the agentic system-instruction dimensions (reasoning strategy; execution, persistence, and risk; interaction and verbosity). Its "Gemini 3 › Core prompting principles" also carries precise instructions, verbosity opt-in, and question-after-context anchoring.
- **Distilled (scoped, Gemini 3 Flash):** §Current date and grounding (current date and year for search queries, knowledge cutoff, the strict grounding clause).
- **Excluded:** model parameters (Gemini 4 and 3.6+ ignore temperature, top_p, and top_k), the grounding and code-execution tool sections, fallback responses.
- **Outline (H2 › H3):**
  - Topic-specific prompt guides
  - Clear and specific instructions › Input; Partial input completion; Constraints; Response format; Format responses with the completion strategy
  - Zero-shot vs few-shot prompts › Optimal number of examples; Consistent formatting
  - Add context; Break down prompts into components; Experiment with model parameters; Prompt iteration strategies; Fallback responses; Grounding and code execution
  - Gemini 3 › Core prompting principles; Gemini 3 Flash strategies; Enhancing reasoning and planning; Structured prompting examples; Example template combining best practices
  - Agentic workflows › Reasoning and strategy; Execution and reliability; Interaction and output; System instruction template
  - Next steps

## Gemini Carbon: Developer Guide

- **Distilled (scoped, Gemini 4 Carbon):** §Long autonomous runs (clarifying questions and a tools check before the run, then run to completion, pausing before irreversible steps; tip 1); §Frontend and visual style (one or two concrete references or a short DESIGN.md; tip 3). Scoped rather than all-Gemini: this is the only current model page that states them. Tip 2 (a concrete pass/fail check to iterate against) corroborates `agentic.md` "Completion criteria and evidence-backed status"; no entry.
- **Excluded:** `thinking_level`, the 1M token limit and long decodes, migration, managed agents, the frontend-design skill, model pairing for orchestration (tip 4, harness), the end-of-run reflection habit (tip 5, workflow), pricing.
- **Outline (H2 › H3):**
  - Gemini Carbon model overview (H3 under the title)
  - Choosing a Gemini 4 model
  - What Gemini Carbon unlocks across developer workflows
  - What's new in the API › Controlling reasoning depth with thinking_level; Unified 1M input-output token limit and long decodes; Migrating from previous models
  - Use Gemini Carbon in managed agents
  - 5 practical tips for building with Gemini Carbon › 1. Align on intent before long runs; 2. Give the model a way to verify its work; 3. Use multimodal references and our frontend-design skill; 4. Use Carbon as an orchestrator and in multi-agent teams; 5. Have Carbon reflect on past work
  - Getting started
