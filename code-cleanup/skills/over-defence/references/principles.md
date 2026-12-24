# Principles and their sources

Last checked: 2026-12-24

The official guidance behind `SKILL.md`, one entry per claim. An entry gives what the skill takes from it, the
page and heading, the model the page names, and the exact sentences. Advice that names a model is evidence
about that model only; the Claude prompting page says so itself (entry A3).

`scripts/check_principles.py` reads this file: it fetches each `Source` page and looks for every quoted block
on it. Keep each quote exact, one passage per `>` block. `references/refresh.md` describes a refresh.

## Code

### C1 · Guards for cases that can't happen; validate at boundaries

- Used for: Code, the "remove" and "keep" groups
- Names: Claude Opus 4.5 and Claude Opus 4.6 (the tendency to overengineer, and the sample prompt against it)
- Source: [Prompting best practices › Agentic systems › Overeagerness](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices)

> Claude Opus 4.5 and Claude Opus 4.6 have a tendency to overengineer by creating extra files, adding unnecessary abstractions, or building in flexibility that wasn't requested.

> Defensive coding: Don't add error handling, fallbacks, or validation for scenarios that can't happen. Trust internal code and framework guarantees. Only validate at system boundaries (user input, external APIs).

### C2 · Broad catches, success-shaped fallbacks, silent early returns

- Used for: Code, the "needs a yes" group and the usual repair (surface the error)
- Names: `gpt-5.3-codex`; the lines were part of the recommended starter prompt
- No longer current advice. OpenAI rewrote the guide in December 2026: today's version says nothing about error
  handling and links this one as "historical examples". The skill keeps the rule on its own reason, that a
  hidden failure looks like a right answer; don't cite it as what OpenAI recommends now.
- Source: [Codex Prompting Guide, the earlier version OpenAI keeps › Recommended Starter Prompt › Code Implementation](https://raw.githubusercontent.com/openai/openai-cookbook/1cb765677a840c887cdc5e18ca619ab89f2fc598/examples/gpt-5/codex_prompting_guide.ipynb)

> Tight error handling: No broad catches or silent defaults: do not add broad try/catch blocks or success-shaped fallbacks; propagate or surface errors explicitly rather than swallowing them.

> No silent failures: do not early-return on invalid input without logging/notification consistent with repo patterns

### C3 · Where over-defence comes from: fixing every review finding

- Used for: Code and Tests, why the excess exists
- Names: no model (Claude Code in general)
- Source: [Best practices for Claude Code › Give Claude a check to run › Review against your spec](https://code.claude.com/docs/en/best-practices)

> A reviewer that's asked to find problems will always find *something*. If you fix every finding, you end up with extra abstraction layers and tests for cases that can't happen.

## Tests

### T1 · A reproducing test is a check of a fix

- Used for: Tests, the last paragraph. The page recommends the failing test as the check; it does not say
  whether to keep the test afterwards.
- Names: no model
- Source: [Best practices for Claude Code › Write a specific prompt](https://code.claude.com/docs/en/best-practices)

> write a failing test that reproduces it, then fix it

### T2 · Scratch checks need not become permanent tests

- Used for: Tests, "needs a yes" and the last paragraph
- Names: Claude Fable 5.1
- Source: [Prompting Claude Fable 5.1 › Keep changes and tests to what the task asks for](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-1)

> it might fix nearby code, extend behavior the task didn't mention, or commit more test files than the change warrants.

> Verify your work however you like; scratch scripts and quick checks need not be kept. Commit tests only where the task asks for them or this repository already keeps tests for this kind of change, sized like the neighboring test files — roughly one focused test per stated behavior — and don't turn scratch checks into additional permanent test files.

### T3 · Points the other way: tests that define a long build are not removed

- Used for: Tests, "keep" (tests the user wrote as the specification of work in progress), and the rule that
  judgement removals need a yes
- Names: no model; the advice is for tasks that span several context windows
- Source: [Prompting best practices › Agentic systems › Workflows across multiple context windows](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices)

> Remind Claude of the importance of tests: "It is unacceptable to remove or edit tests because this could lead to missing or buggy functionality."

### T4 · The plugin's own: a limited suite that guards basic functions

- Used for: Tests, the opening test and the three groups
- Source: none. No page read for this file covers pruning an existing test suite; this rule comes from
  practice. A suite that keeps one test per past fix grows without limit; tests tied to one fix, one private
  function, or one private fixture fail on harmless changes and mislead later upgrades. The tests worth
  keeping are the limited set that fails when a basic function or public behaviour breaks.

## Agent-facing text

What the pages say about re-check instructions, by the model that reads the text:

| Reader | Re-check with no concrete check ("double-check", "verify with a subagent") | A concrete check (a command to run) |
|---|---|---|
| Claude Opus 5 | the page says to remove it (A1, A2) | keep |
| Claude Sonnet 5.5 at `low` effort; Claude Haiku 5.5 at `low` and `medium` | the pages recommend *adding* a paragraph that names a real check (A6) | keep |
| Claude Fable 5, long runs | the page recommends an explicit self-verification method (A7) | keep |
| Claude Fable 5.2 | no statement on re-checks found; its advice is about cautions and absolute rules (A4, A5) | keep |
| Claude Opus 5.6 | its prompting page has no statement on re-checks; Anthropic's post says the model already checks more than Opus 5.5 (A9), so raise the line as a question | keep; a line saying how often to run it can save time (A9) |
| Other Claude models, Claude Opus 5.5 and Claude Sonnet 5.6 included | no model-specific statement found; the general page recommends a self-check against test criteria (A3) | keep |
| OpenAI models | no current page read here advises on it (see "Read, not used") | keep; the Codex guide's starter prompt has one (A12) |

"No statement found" means the page's outline was read and its text searched for verification, re-check, and
caution wording. It is not a finding that such instructions are harmless there; propose removal for those
readers only when the user's own tests show it, or as a question.

### A1 · Verification instructions cause over-verification

- Used for: Agent-facing text, re-check instructions
- Names: Claude Opus 5
- Source: [Prompting Claude Opus 5 › Task scope and over-verification](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5)

> Claude Opus 5 verifies its own work without being told to. If your prompt contains explicit verification instructions ("include a final verification step for any non-trivial task," "use a subagent to verify"), remove them: instructions like these cause over-verification on Claude Opus 5, and removing them reduces wasted tokens with no loss in quality. The same applies to legacy harness scaffolding that adds separate verification steps.

### A2 · Instructed re-checks add cost

- Used for: Agent-facing text, re-check instructions
- Names: Claude Opus 5
- Source: [Prompting Claude Opus 5 › Self-correction](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5)

> Avoid instructing re-checks it already performs ("double-check your answer," "re-verify before responding"); like verification instructions, these compound with the model's own behavior and add cost without improving results.

### A3 · A self-check against criteria works, except on Opus 5; model-named advice stays with its model

- Used for: Agent-facing text, "advice about one model is not evidence about another"
- Names: current Claude models, with Claude Opus 5 as the named exception
- Source: [Prompting best practices › Model-specific guidance, and Prompt for better reasoning](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices)

> Treat a technique that names a model as measured on that model.

> Append an instruction such as “Before you finish, verify your answer against \[test criteria].” This catches errors reliably, especially for coding and math. On Claude Opus 5, remove such instructions. That model verifies its work well without them, and they can cause over-verification, which adds tokens and latency.

### A4 · Cautions pile up; "never" is read as absolute

- Used for: Agent-facing text: cautions whose subject is gone, absolute wording, and "keep" (confirmation for
  risky actions)
- Names: Claude Fable 5.2 and Claude Mythos 5.2
- Source: [Prompting Claude Fable 5.2 › Keep caution from piling up](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2)

> Cautious instructions can build up from past sessions through memory, notes, and instruction files. This can be counterproductive when Claude Fable 5.2 follows the instructions closely and asks for unnecessary approval.

> Memory can contain old instructions such as "never retry" that the model keeps following, so delete these instructions once they stop being relevant.

> A condition such as "stop and review at the first error" can block autonomous work, so remove or narrow the stopping conditions that you don't need.

> The model treats an instruction that contains "never" as absolute. For example, write "ask for approval before deleting files" instead of "never delete files" if you want the model to keep responsibility over an action.

> Keep your own confirmation step for risky or irreversible actions.

### A5 · Delete cautions whose reason is gone; give rules a scope and a reason

- Used for: Agent-facing text, rules with no reason and no end
- Names: Claude Fable 5.2 and Claude Mythos 5.2
- Source: [Prompting Claude Fable 5.2 › Review prompts and harnesses designed for earlier models](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2)

> Memory files, notes, and instruction files collect cautions over time, and the model might have written some of them itself. Before you migrate, delete cautions whose reason no longer holds, and rewrite absolute rules with their scope and reason.

### A6 · Points the other way: a named, real check helps some models

- Used for: Agent-facing text, "keep" (a concrete check is not a re-check instruction)
- Names: Claude Sonnet 5.5 at `low` effort; Claude Haiku 5.5 at `low` and `medium` effort
- Source: [Prompting Claude Sonnet 5.5 › Verification on coding tasks](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-5)

> At `low` effort, though, it sometimes reports a change as done without running a check that exercises it.

> When you change code that can be run, built, or type-checked, run a real check that exercises the change before reporting it done: the project's tests, type-checker, or build, or the changed command itself.

- Source: [Prompting Claude Haiku 5.5 › Tell coding agents to verify their changes](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-haiku-5-5)

> At `low` and `medium` effort, Claude Haiku 5.5 sometimes reports a code change as done without running a check.

### A7 · Points the other way: explicit self-verification in long runs

- Used for: Agent-facing text, the table above
- Names: Claude Fable 5
- Source: [Prompting Claude Fable 5 › Recommended scaffolding changes](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5)

> Make self-verification explicit in long-run prompts. Separate, fresh-context verifier subagents tend to outperform self-critique.

### A8 · Instruction files: lines for older models, and lines about files that are gone

- Used for: Agent-facing text, cautions whose subject is gone. In Claude Code the user can also run the
  built-in audit this sentence describes.
- Names: no model
- Source: [Best practices for Claude Code › Keep CLAUDE.md short](https://code.claude.com/docs/en/best-practices)

> `/doctor prompt-audit` flags instructions that were written for older models, point at files that no longer exist, or contradict each other.

### A9 · Claude Opus 5.6 checks more by default

- Used for: Agent-facing text, the table above. The post doesn't say to remove re-check instructions; it says to
  decide how much checking the work needs, and shows CLAUDE.md lines that set it.
- Names: Claude Opus 5.6
- Source: [Getting the most out of Opus 5.6 › Decide how much it should check its work](https://claude.dev/blog/getting-the-most-out-of-opus-5-6)

> Opus 5.6 already does more self-checking than Opus 5.5 did. Before asking for something big, think through how much review you need.

> Run the tests for what you changed, once. Run the full suite once at the end.

### A10 · A rule without exceptions belongs in the tool, and few rules are that

- Used for: Agent-facing text, a rule that exists only as text; and hooks or deny rules that enforce a preference
- Names: no model (Claude Code in general)
- Source: [Best practices for Claude Code › Deterministic and non-deterministic instructions, and Enforce the rules that can't have exceptions](https://code.claude.com/docs/en/best-practices)

> For a rule you don't want left to Claude's judgment, use a hook, a deny rule, or a managed setting. `CLAUDE.md` is for guidelines, and Claude is allowed to decide a guideline doesn't apply.

> Rules match tool calls, not intent, so it's worth knowing where the edges are:

> Every hook and deny rule will occasionally fire when it shouldn't, and someone has to maintain each one.

> The reverse holds too: if you have hooks for things that are only preferences, delete them and let Claude decide.

- Source: [Rethinking Claude Code best practices › Decide what needs a rule](https://claude.dev/blog/rethinking-claude-code-best-practices)

> Now it essentially comes down to one question: if Claude gets this wrong once, can you take it back?

### A11 · Claude Opus 5.6 can take a warning in notes as a rule

- Used for: Agent-facing text, cautions in handoff and memory notes; a second model for A4, and support for A10
- Names: Claude Opus 5.6
- Source: [Prompting Claude Opus 5.6 › Reduce unnecessary check-ins](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6)

> In agentic tasks, Claude Opus 5.6 can be more cautious than you need. For example, it might pause over a minor side effect. It might also treat another agent’s warning as a rule and leave the work unfinished.

> A prompt isn’t a guarantee, so if a rule must always hold, also enforce it in your application.

### A12 · A concrete check in OpenAI's starter prompt

- Used for: Agent-facing text, the table above
- Names: no model in the advice itself; the guide's example runs `gpt-6.3-astra`
- Source: [Codex prompting guide › Recommended starter prompt](https://developers.openai.com/cookbook/examples/gpt-5/codex_prompting_guide)

> Run the relevant checks and inspect the final diff.

## The plugin's own, with no vendor source

- **A limit may stay; hiding what it cut may not.** A size cap, truncation, or timeout that returns a normal
  result with part of the data missing gives the caller a wrong answer that looks right. C2's "silent
  defaults" is the nearest vendor wording; no page read here speaks of limits.
- **Compatibility shims.** None of the pages covers them. The skill treats a shim nothing calls as dead code,
  and one that outside callers can reach as a boundary.

## Read, not used

Listed so a refresh does not raise them again.

- Prompting best practices › "Avoid focusing on passing tests and hardcoding" ("Tests are there to verify
  correctness, not to define the solution."): about writing general solutions, not about pruning a suite.
- GPT-5 prompting guide (<https://developers.openai.com/cookbook/examples/gpt-5/gpt-5_prompting_guide>): the
  page is marked "This recipe is archived and may reference outdated models or APIs." It has no advice on
  defensive code, and its SWE-Bench sample prompt asks for repeated checking ("double and triple check your
  solutions"); not used as current advice in either direction.
- Best practices for Claude Code › "What you can stop doing" (emphasis words, "keep going" lines): prompt
  habits that are not defences; a prompt audit covers them.
- Prompting Claude Fable 5 › "Refactor existing prompts and skills": about prescriptive skills in general.
