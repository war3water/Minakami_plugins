# Anthropic (Claude) — prompt guidance

Cite as `[ref: providers/anthropic.md §<section>]`. Universal patterns are in `general.md`; universal guidance for tool-using agents is in `agentic.md`.

**How to read this file.** "All Claude models" applies to every Claude model unless an entry names an exception; a listed model's file adds that model's own advice. For "Claude" alone, or a model the table doesn't list, this file is the whole provider-specific basis.

Weight D4 and D5 up for these models: precise obedience makes over-constraint and unresolved collisions costly.

## Models

Match the user's words or model id against this table. Status is the vendor's, checked on 2026-12-22; "newest" marks the newest model of its series. A model the vendor has retired is not listed.

| Model | Id | Series | Model file | Status |
|---|---|---|---|---|
| Opus 5.6 | `claude-opus-5-6` | Opus | `providers/anthropic/opus-5-6.md` | Active, newest |
| Opus 5.5 | `claude-opus-5-5` | Opus | `providers/anthropic/opus-5-5.md` | Active |
| Opus 5 | `claude-opus-5` | Opus | `providers/anthropic/opus-5.md` | Active |
| Opus 4.8 | `claude-opus-4-8` | Opus | `providers/anthropic/opus-4-8.md` | Active |
| Sonnet 5.6 | `claude-sonnet-5-6` | Sonnet | `providers/anthropic/sonnet-5-6.md` | Active, newest |
| Sonnet 5.5 | `claude-sonnet-5-5` | Sonnet | `providers/anthropic/sonnet-5-5.md` | Active |
| Sonnet 5 | `claude-sonnet-5` | Sonnet | `providers/anthropic/sonnet-5.md` | Active |
| Haiku 5.5 | `claude-haiku-5-5` | Haiku | `providers/anthropic/haiku-5-5.md` | Active, newest |
| Fable 5.2 | `claude-fable-5-2` | Fable | `providers/anthropic/fable-5-2.md` | Active, newest |
| Fable 5.1 | `claude-fable-5-1` | Fable | `providers/anthropic/fable-5-1.md` | Active |
| Fable 5 | `claude-fable-5` | Fable | `providers/anthropic/fable-5.md` | Active |
| Mythos 5.2 | `claude-mythos-5-2` | Mythos | `providers/anthropic/mythos-5-2.md` | Active, newest |
| Mythos 5.1 | `claude-mythos-5-1` | Mythos | `providers/anthropic/mythos-5-1.md` | Active |
| Mythos 5 | `claude-mythos-5` | Mythos | `providers/anthropic/mythos-5.md` | Active |

Served, but with no prompting page of their own, so this file is their whole basis: Opus 4.7, Opus 4.6, Opus 4.5 (deprecated, retires 2027-01-22), Sonnet 4.6, Haiku 4.5, Mythos Preview (`claude-mythos-preview`, deprecated, retirement date not announced).

## All Claude models

### Structure preferences

- Clear sectioning pays off — markdown headings and XML-style tags both work; what matters is that instructions, context, and data are visibly distinct regions.
- Role and standing constraints belong in the system prompt; the task and its data in the user turn.
- In long prompts, put critical constraints early and restate the output contract near the end — the two positions the model attends to most reliably.
- When the task depends on which model is running or on exact model identifiers (self-identification, a model string in generated code), state them in the prompt: the model doesn't reliably know its own version.

### Instruction-following profile

- Instruction-following is strong and precise, which cuts both ways: the model obeys a bad rule rather than quietly ignoring it, so over-constraint backfires fast.
- Colliding rules get over-complied with — the model may satisfy the letter of the wrong one. This applies only to a collision that passes the runbook's D5 test.
- Instructions are read literally and don't generalize from one item to the next; state the scope an instruction covers ("every section, not just the first"). Flag it when a realistic input makes the literal reading produce output the user would reject.
- A vague conservatism bar in a review or analysis prompt — "only report high-severity issues", "be conservative", "don't nitpick" — is obeyed by withholding: the model still finds issues and drops them, so recall falls while capability is unchanged. Ask for coverage in the finding pass and filter separately, or state the bar concretely. A bar that already names what qualifies is that fix, not the defect; flag it only when the user's goal or success criteria name a category the bar excludes.
- Stating why a rule exists improves adherence: a one-clause reason lets the model apply the rule sensibly at edges the author didn't foresee.
- Describing tools and when to use them works better than scripting exact call sequences.
- Blanket tool-use wording miscalibrates in both directions. "Only use tools when strictly necessary" or "minimize tool calls" suppresses checks the task needs, so the model answers from training knowledge where the facts have changed; "search for any present-day factual question" fires on questions that need no search. State the condition instead: what to check with the tool (specifics that may have changed — what is allowed, required, or charged; current versions) and what needs no call.
- Generic prohibitions ("avoid a generic look", "don't use that color") move the model to a different fixed default; name the pattern to avoid and the concrete alternative.
- In conversational prompts, give the reason and the whole task up front; the same information spread over several turns costs tokens and quality.

### Known no-op and harmful patterns

Additions to the list in `general.md`:

- **Instructed re-verification** (all models; Fable 5 has an exception in its model file, `anthropic/fable-5.md` §Verification) — generic re-check lines: "double-check your answer", "re-verify before responding", "add a final verification step", "verify with a subagent". Current Claude models verify and self-correct natively, so this compounds into over-verification: token cost with no quality gain. Removable; in high-frequency agentic prompts, actively harmful. Not this pattern: a concrete check definition — which check exercises the change (the project's tests, build, type-checker, or the changed command), that a syntax-only check or one that failed to start doesn't count, and what to report when no check can run. That is a completion criterion (`agentic.md`): keep it.
- **Forced narration scaffolding** — "after every N tool calls, summarize progress", "hold all findings for the final response", counted checkpoints. Current models calibrate updates on their own, so counted scaffolding forces noise or suppresses updates users want. Describe the cadence and content wanted by events, not counts; Anthropic's line for Opus 5.6 and Sonnet 5.6, which can otherwise start calling tools before saying anything, asks for the plan in a sentence or two first, then a short update "whenever you start a major new part of the work, change your plan, or launch something slow". Such a line is not this pattern.
- **Reasoning-echo instructions** (harmful on Fable 5.2, 5.1 and 5, Mythos 5.2, 5.1 and 5, Opus 5.6, 5.5 and 5, Sonnet 5.6 and 5.5, and Haiku 5.5, the models Anthropic says "might" refuse them) — prompts that tell the model to write out, transcribe, or explain its internal reasoning in the response, usually standing in for a thinking mode. On these models such a request "might" draw a refusal as reasoning extraction; when it does, the request fails rather than degrades, and Anthropic says to "change the prompt rather than retry the request". This includes chain-of-thought scaffolds that ask for the reasoning inside tags such as `<thinking>` in the response, a reasoning or trace field in JSON output or a tool input, and examples or earlier turns that show reasoning in tags. Flag in any prompt role; the fix is to delete the instruction and read the runtime's summarized thinking instead. On the other served models (Opus 4.8, Sonnet 5, the 4.x models) it is not this pattern: Anthropic says "When thinking is off, you can fall back on chain-of-thought (CoT) prompting", with the final answer in `<answer>` tags. Not this pattern on any model: a request for a short explanation of the answer or a summary of the actions taken — the vendor names these as the allowed replacement, so don't flag them.

### Token-efficiency notes

- Structure (headings, tags) is cheap and buys reliability; don't flag light structural markup as waste.
- Length contracts should say what to leave out rather than demand terseness. Told to "be concise", current models compress prose into fragments, abbreviations, and arrow chains — shorter and harder to read. Naming what to drop (details that don't change what the reader does next) and asking for complete sentences gets brevity and readability together.
- Mixed-language prompts (English instructions, native-language domain terms) are handled well and are often the practical optimum — a discussion option, not a prescription.

### Agentic prompts

- For long-running work, give the model a place to keep state — a checklist or notes file it updates — and say what must survive when context is summarized. An unattended run that ends a turn with open items resumes more reliably from a checklist than from prose.
- **Text guides; tools enforce.** A rule in the prompt steers the model but enforces nothing. For actions that move money or cannot be undone, the gate belongs at the tool layer — a tool that queues the action for a person to release, or a person approving each call — not only a prohibition in text beside a tool that can do it. When such a rule narrows a permission granted earlier in the prompt, say that it overrides the earlier one.
