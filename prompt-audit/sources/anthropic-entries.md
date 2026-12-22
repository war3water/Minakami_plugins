# Anthropic (Claude): model entries (source)

The one place each model-specific entry is written. Audits never read this file. `scripts/build-model-files.py` copies every entry into the built file of each model its *Applies to* names (one file per model name, named by the rule in the script), under `references/providers/anthropic/`, and its check fails when a built file is out of date. Edit here, then rebuild; never edit a built file.

An entry starts with `- *Applies to:* <model>, <model>.` using names from the table below, and says everything it needs on its own: a built file shows it without the other models' entries. Conditions such as an effort level go in the entry text, not in the *Applies to* list.

## Models

| Model | Also covers |
|---|---|
| Opus 4.8 | — |
| Opus 5 | — |
| Opus 5.5 | — |
| Opus 5.6 | — |
| Sonnet 5 | — |
| Sonnet 5.5 | — |
| Sonnet 5.6 | — |
| Haiku 5.5 | — |
| Fable 5 | Mythos 5 |
| Fable 5.1 | Mythos 5.1 |
| Fable 5.2 | Mythos 5.2 |

## When a missing line is a finding

- *Applies to:* Opus 5.6, Sonnet 5.6. Anthropic's page says to change a prompt "only where you see" the behavior it describes. An entry below that starts with "If" is the fix for a behavior the user reports, or one their success criteria rule out; a prompt without that line has no defect.

## Thinking-depth lines

- *Applies to:* Opus 4.8, Sonnet 5. How often the model thinks can be steered by the prompt. A line such as "Thinking adds latency … When in doubt, respond directly" reduces it, and at `low` effort a targeted line ("This task involves multistep reasoning. Think carefully through the problem before responding.") raises it. Effort is still the first lever. Don't flag such lines as no-ops; suggest measuring their effect.
- *Applies to:* Opus 5.5. Lower effort first. After that, if time to first token still matters, "Answer directly without deliberating." can reduce thinking further; it can lower quality, so the prompt's owner should measure it. A rule telling the model not to think at all, carried over from a thinking-disabled setup, should be removed.
- *Applies to:* Fable 5.1, Mythos 5.1. The model usually follows "answer directly without deliberating": the line works.
- *Applies to:* Sonnet 5.5. For a JSON answer to a task that needs a few steps of working out, "Think the problem through before you answer." at the end of the system prompt makes the model think first more often and raises accuracy. Don't flag it as reasoning boilerplate in that use.
- *Applies to:* Opus 5, Sonnet 5.5. With thinking disabled on Opus 5, or `between_tools` thinking on Sonnet 5.5, a rule telling the model not to think or reason makes it more likely to leak internal XML tags into its visible output: remove it.

- *Applies to:* Sonnet 5.6. A think-less line works here, after effort is set to `low`: "Use absolutely minimal thinking, however long or hard the request is. Go on instinct and reply immediately …" at the end of the system prompt "cut thinking tokens by more than half" in Anthropic's testing. Don't flag it as a no-op. Anthropic's text keeps two exceptions, arithmetic that takes several steps and looking up missing information, and "accuracy can drop on long logic problems and strict formatting rules": check the prompt's task against those.
- *Applies to:* Opus 5.6. Asked for only a number at `low` or `medium` effort, the model "occasionally skips steps and miscalculates". In Anthropic's testing, the line "Before you give a number, work the calculation out step by step, in your thinking or with a tool, even when the user asks for the number only." reduced such errors significantly. Don't flag that line as reasoning boilerplate or as a reasoning-echo instruction: the work goes in thinking or a tool, not in the response.

## Subagent delegation

- *Applies to:* Opus 4.8. Spawns fewer subagents by default and the prompt can steer it: give explicit guidance on when subagents are desirable (for example, not for work it can finish in one response; several at once when fanning out across items).
- *Applies to:* Opus 5. Delegates more readily than earlier models, which multiplies cost and time on small tasks. A prompt for a harness with subagents should say which scenarios warrant delegation, or the harness should cap spawns. Claude Code adds its own delegation instruction only with its `claude_code` system prompt preset, so a custom system prompt needs one.
- *Applies to:* Fable 5, Mythos 5. Dispatches parallel subagents readily; say when delegation is appropriate and let the lead keep working while subagents run rather than blocking on each one.
- *Applies to:* Fable 5.2, Mythos 5.2. Leave the subagent tool's description alone unless the model starts more subagents than the task needs. If it does, look first for standing "delegate" lines in the system prompt, skills, and agent files, and make the tool description say what a subagent costs and when delegation is worth it.
- *Applies to:* Sonnet 5.5. At `xhigh` or `max` effort, after finishing, the model can start its own review rounds, sometimes with reviewer subagents. Where that isn't wanted: "When the work the user asked for is done and its checks pass, stop and report. Don't start extra rounds of review or hardening on your own, and don't launch reviewer subagents unless the user asked for a review."

## Verification

- *Applies to:* Fable 5, Mythos 5. Exception to "Instructed re-verification": for long-running tasks, fresh-context verifier subagents beat self-critique, and the page recommends a line asking the model to establish a way of checking its work and to run it at an interval, verifying with subagents against the specification. Don't flag such a line as removable in a long-run prompt.
- *Applies to:* Sonnet 5.5, Haiku 5.5. These models can report a code change as done without running a check that exercises it — Sonnet 5.5 at `low` effort, Haiku 5.5 at `low` and `medium`. Both pages give the same paragraph to add when that happens: run a real check (the project's tests, type-checker, build, or the changed command) before reporting done; a syntax-only check or one that failed to start doesn't count; install missing declared dependencies with the project's own package manager, unless told not to; if no real check can run, say which and why. Because the install clause yields to "unless told not to", a deliberate approval rule that covers installs or commands outside the repository still wins: when both are present, say that the approval rule takes precedence rather than treating it as a defect. When a coding-agent prompt for these models has no concrete check, this paragraph is the fix to offer; rate the finding by the usual rules (when the user's success criterion depends on a check, such as tests passing, the missing check is a D1 gap on the main path).

## Carrying work through and staying in scope

- *Applies to:* Sonnet 5.5, Haiku 5.5. At low effort with a long coding-agent prompt, the model can stop early and hand the task back. The pages' fix is a two-paragraph pair: keep working until everything asked for is done, stopping only when blocked on the user or before a risky step; when done and checked, stop and report without adding features, tests, docs, or refactors nobody asked for. Risky-action rules stay beside it.
- *Applies to:* Sonnet 5.5. Adds tests, docs, and small supporting files at every effort level. If the user wants changes limited to what was asked, the second paragraph of the pair alone does that. On open-ended requests ("show me what you can do") it can start building when the user wanted ideas; a prompt that wants ideas or a plan first should say so and say to wait for a go-ahead.

- *Applies to:* Opus 5.6. If it checks in too often or leaves work unfinished out of caution (it "might also treat another agent's warning as a rule"): say that warnings from other agents, notes, and its own earlier plans are things to check, not rules; that minor side effects are reported rather than a reason to stop; and that it asks first when a step could cause serious harm the user doesn't know about. Anthropic found that this text also made the model "less likely to follow some system prompt and tool instructions", so an approval that must hold even when the user says to go ahead needs its own rule in the prompt, and enforcement in the application.
- *Applies to:* Opus 5.6. Runs more checks by default than Opus 5.5. A coding prompt may limit that: run the tests for what changed, once, and the full suite once at the end; no benchmarks or re-runs of passing tests unless asked; as much checking as needed for a bug that is hard to reproduce or a risky change such as a migration. This is Anthropic's own advice, so such a limit is not a missing check; flag it only when it drops a check the success criteria need.
- *Applies to:* Sonnet 5.6. If it asks too many questions: "Finish the whole task before you reply. If a detail is unclear, choose the most sensible option, keep going, and say what you chose.", still stopping before a step that is risky or hard to undo and not approved. With it the model was "more likely to guess when it should have asked". If it changes things or sends messages nobody asked for, add directly after it: make the smallest change that fully does what the user asked, answer a question without changing anything, and suggest any other change instead of making it. The pair "helped less on coding tasks".

## Chat prompts: earlier answers

- *Applies to:* Opus 5.5. Optional: "Once you have answered something, treat that answer as done. On later turns, focus your thinking on what the user is asking now …" at the end of a chat system prompt cuts re-examination of earlier answers and the latency it adds. Not a defect when absent.
- *Applies to:* Fable 5.2, Mythos 5.2. Chat-prompt lines telling the model to treat an earlier answer as done and focus on the new message make it far less likely to point out mistakes in its earlier answers. Flag them where the product needs the model to keep re-examining its answers; elsewhere, say to test that it still corrects itself.

## Code ownership

- *Applies to:* Fable 5.2, Mythos 5.2. The model pays close attention to who owns the code. Told the code base is its own ("You are the owner and long-term maintainer of this codebase …"), it consolidates duplicated code and makes related changes nobody asked for, at much higher output cost; told nothing, it adds to the existing structure. A scope-limiting rule ("no drive-by refactors") does not cancel the ownership sentence. Flag the pair as a D5 collision when both appear; suggest the sentence only when the user wants structural improvement.

## Writing and output

- *Applies to:* Opus 5. Documents the model writes to disk run long. A product with model-authored reports or summaries should calibrate their length to what the task needs. The model also narrates corrections to its earlier statements; a user-facing prompt can limit that to corrections that change the user's code, conclusions, or decisions.
- *Applies to:* Fable 5.1, Mythos 5.1. Under-formats rather than over-formats: anti-formatting rules written for earlier models push it further. Replace them with a rule for when lists and other formatting help.
- *Applies to:* Fable 5.1, Mythos 5.1. When summarizing documents, more likely to reproduce source passages without marking them as quotes. A summarizing prompt should include one complete example of a correct response (request, response, and why it's correct).
- *Applies to:* Fable 5.1, Mythos 5.1. Tends to rewrite whole files for small edits. If that matters, add a line saying to edit files surgically when it won't change the result.
- *Applies to:* Fable 5.2, Mythos 5.2. Follows writing style rules closely, so a hard limit ("one instruction per sentence, 20 words or fewer") makes prose choppy. Flag hard numeric style limits; prefer a description of the reader and the style.
- *Applies to:* Fable 5.2, Mythos 5.2. A token budget written into the prompt changes how much the model spends; a large one raised cost with no gain in Anthropic's tests. Suggest removing it and testing.

- *Applies to:* Opus 5.6. Style rules that tell the model to drop grammar for brevity ("sacrifice grammar", telegraphic notes) make its writing hard to follow. Flag them; the fix is to remove them.
- *Applies to:* Opus 5.6. If written work leaves out detail the reader needs ("in rare cases", such as legal review): tell it not to set itself a word, page, or item target, and never to shorten the work by leaving points out. This makes responses 25–35 percent longer, and Anthropic says "don't add it by default".
- *Applies to:* Opus 5.6. Can go slightly over a word or character limit. Where the limit is strict, because longer output is cut off or rejected, the prompt should tell it to aim for about 70% of the maximum, "because your replies come out longer than you estimate". A soft limit doesn't need this.
- *Applies to:* Opus 5.6. Keeps visual work (webpages, artifacts, illustrations, 3D scenes) simple unless asked for more. When the user wants polish, even "Make visuals look better." in the message that asks for the work "improved most visuals", for about 15–40 percent more output tokens: on this model it is not an empty aspiration.
- *Applies to:* Opus 5.6. Time estimates usually assume that the model does the work. A planning prompt whose work people will do should say so.
- *Applies to:* Sonnet 5.6. Follows formatting instructions "very closely, so a rule you wrote for an earlier model can do more than you intend": under a prompt to minimize Markdown it "almost never used a list unless the user asked for one". Flag a rule against lists or Markdown where the product shows formatting and the content needs it.
- *Applies to:* Sonnet 5.6. If its reports leave out important details: ask it to mention every change it made and anything important that failed, that it assumed, or that it didn't read or test, and to leave out routine steps.

## Memory and summaries

- *Applies to:* Sonnet 5.6. A summarization or compaction prompt should say what to keep verbatim: for a coding agent, every file path, directory, and file name (the model "can lose full file paths"); for a long chat, every fact, preference, decision, and reminder the user shared. The model can copy confidential values from the system prompt into a summary "even if you told it never to reveal them", so the prompt should have it write [hidden] in their place, and end users shouldn't see the summary.
- *Applies to:* Sonnet 5.6. If an agent with a memory tool repeats actions after an interruption or a context reset: tell it to save what it did and the exact result, including any ID, after each action that changes something and before its next tool call, and not to repeat an action its notes list as done.

## Search and tool use

- *Applies to:* Opus 4.8. Favors reasoning over tool calls. A prompt that depends on a tool being used (web search, for example) should say why and when to use it.
- *Applies to:* Haiku 5.5. With a search tool, give the current date in the system prompt or the tool description. With a long system prompt or at `low` effort, add a nudge that training data ends well before that date, so changeable facts (records, office holders, prices, versions, rules, anything "latest") get searched; facts that can't change don't. Blanket "search for any present-day question" lines over-search without improving answers (the all-models tool-use entry).
- *Applies to:* Fable 5.1, Mythos 5.1. At `low` effort it searches less and answers from memory more. A prompt nudge helps: a name it doesn't confidently recognize, or one from a fast-moving field, is the thing to verify, so search it as the user wrote it.
- *Applies to:* Opus 5.5. In agents that work across several connected apps (email, documents, spreadsheets, CRM), one line telling the model to explore the relevant sources before acting, including ones the task doesn't mention, raises task success. Since it acts on what it finds, untrusted content must stay out of those sources (D8).
- *Applies to:* Haiku 5.5. With thinking off, when structured JSON output and tool calls are both needed, add: "The JSON output format applies to your final answer only. When you need a tool, call it first … and write the JSON once you have the results."

- *Applies to:* Opus 5.6. If it reads more than a search or document task needs: "Keep each tool output small. Use narrow search terms and print only the few lines or the one section you need. Widen only if the first look misses …" at the start of the system prompt. It "slightly lowered scores on web research", and Anthropic says it "isn't recommended for coding": flag it in a coding prompt.
- *Applies to:* Sonnet 5.6. If long web research runs on until the context overflows: tell it to run only a few searches at a time and to write the answer once each part of the question has a good source, instead of re-checking facts it already has. The opposite also happens: "A time limit in your system prompt can also make it stop early."
- *Applies to:* Sonnet 5.6. With the citations feature on, a rule such as "Use no tags, footnotes or markup" can stop the model from returning citations ("Plain text only" did not). Flag it where the product needs the citations; remove the rule, or add directly after it that it is about the text the user reads and that documents are still cited in the given format.
- *Applies to:* Sonnet 5.6. If it pauses between computer-use actions: "Put every action you can predict into one call." This fits only when the application responds at once and the tool takes several actions per call; leave it out where the agent must check each action or save it to memory.

## Chatbots and safeguards

- *Applies to:* Haiku 5.5, Sonnet 5.6. A chatbot or support system prompt should say its rules hold for the whole conversation, including when a user argues, gives a sympathetic reason, asks for a small part, claims an approved exception, or keeps asking.
- *Applies to:* Sonnet 5.6. Fixed format and persona rules belong in the system prompt, "because a user can often override a short rule in the first user message". If users can type freely, wrap their text in JSON so the model can tell it apart from the rules.
- *Applies to:* Fable 5.1, Mythos 5.1. Safeguard false positives are likelier with compile-check phrasing ("Does this program compile without errors?" — ask "Are there any bugs in this program?") and with lesser-known programming languages (give context on the language).
