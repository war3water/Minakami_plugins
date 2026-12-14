# Google — source detail

Read by `check-sources` when it compares Google's pages. Each page section states what is distilled now, at which scope, and what is excluded; it is rewritten, never appended to, when the page changes (see "Keeping the registry bounded" in `SOURCES.md`).

## Known matches at last discovery (2026-12-12)

Under `https://aistudio.google.com/docs/`: `prompting-strategies`, `agent-setup-prompt`. Under `https://aistudio.google.com/learn/`, linked from the "What's new" pages and not in llms.txt: `gemini-4-carbon-developer-guide`, `gemini-4-argon-developer-guide`. Skipped by the rule: `lyria-prompt-guide`, `genie-prompting` (world generation), `latest-model`, the image and video prompt sections, `learn/gemini-3-8-flash-tts-developer-guide` (speech), and the "What's new" release notes (Gemini 3.5, 3.6, 3.7, 3.8 and Gemini 4 Argon, Carbon, Hydrogen, Neon).

## Seen, not registered

- `agent-setup-prompt`: a prompt to paste into a coding agent so it sets up the Gemini SDK; setup, not prompt guidance.
- Gemini 4 Hydrogen and Neon have model pages and "What's new" release notes but no developer guide (their `/learn/` URLs return "Page not found"). Hydrogen's migration checklist says to declare tools natively rather than prompt for raw-text JSON tool calls, which is API guidance, not prompt guidance.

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

## Gemini 4 Carbon: Developer Guide; Gemini 4 Argon: Developer Guide

Two model pages with the same structure and the same five tips. They render in the browser only (see the fetch notes). From 2026-12-15 Argon requests route to Carbon.

- **Candidates (two current model pages agree, so all Gemini models while both are current; Gemini 4 Carbon alone once Argon routes to it):** before a long autonomous run, ask the model to raise clarifying questions about edge cases and success criteria and to confirm it has the tools and docs it needs, then let it run, pausing before irreversible steps (tip 1); give it a concrete pass/fail check, such as tests, logs, screenshots, or a verification script with a recorded baseline, and have it iterate until the check passes (tip 2, corroborating `agentic.md` "Completion criteria and evidence-backed status"); for a visual style, give one or two concrete references or a short DESIGN.md (tip 3).
- **Excluded (expected):** `thinking_level`, the 1M token limit and long decodes, migration, managed agents, the frontend-design skill, model pairing for orchestration (tip 4, harness), the end-of-run reflection habit (tip 5, workflow), pricing.
- **Outline (H2 › H3), Carbon; Argon's differs only in the model name and in tips 3 and 4 ("Use multimodal references"; "Use Argon as an orchestrator"):**
  - Gemini 4 Carbon model overview (H3 under the title)
  - Choosing between Gemini 4 Carbon and Gemini 4 Argon
  - What Gemini 4 Carbon unlocks across developer workflows
  - What's new in the API › Controlling reasoning depth with thinking_level; Unified 1M input-output token limit and long decodes; Migrating from previous models
  - Use Gemini 4 Carbon in managed agents
  - 5 practical tips for building with Gemini 4 Carbon › 1. Align on intent before long runs; 2. Give the model a way to verify its work; 3. Use multimodal references and our frontend-design skill; 4. Use Carbon as an orchestrator and in multi-agent teams; 5. Have Carbon reflect on past work
  - Getting started
