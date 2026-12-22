<!-- Built by scripts/build-model-files.py from prompt-audit/sources/anthropic-entries.md. Do not edit by hand: edit the source and rebuild. -->

# Opus 5.6: model guidance

Applies only to Opus 5.6. Read it with `providers/anthropic.md`; where an entry here disagrees with that file or with `general.md`, the entry here wins. Cite as `[ref: providers/anthropic/opus-5-6.md §<section>]`.

## When a missing line is a finding

- Anthropic's page says to change a prompt "only where you see" the behavior it describes. An entry below that starts with "If" is the fix for a behavior the user reports, or one their success criteria rule out; a prompt without that line has no defect.

## Thinking-depth lines

- Asked for only a number at `low` or `medium` effort, the model "occasionally skips steps and miscalculates". In Anthropic's testing, the line "Before you give a number, work the calculation out step by step, in your thinking or with a tool, even when the user asks for the number only." reduced such errors significantly. Don't flag that line as reasoning boilerplate or as a reasoning-echo instruction: the work goes in thinking or a tool, not in the response.

## Carrying work through and staying in scope

- If it checks in too often or leaves work unfinished out of caution (it "might also treat another agent's warning as a rule"): say that warnings from other agents, notes, and its own earlier plans are things to check, not rules; that minor side effects are reported rather than a reason to stop; and that it asks first when a step could cause serious harm the user doesn't know about. Anthropic found that this text also made the model "less likely to follow some system prompt and tool instructions", so an approval that must hold even when the user says to go ahead needs its own rule in the prompt, and enforcement in the application.
- Runs more checks by default than Opus 5.5. A coding prompt may limit that: run the tests for what changed, once, and the full suite once at the end; no benchmarks or re-runs of passing tests unless asked; as much checking as needed for a bug that is hard to reproduce or a risky change such as a migration. This is Anthropic's own advice, so such a limit is not a missing check; flag it only when it drops a check the success criteria need.

## Writing and output

- Style rules that tell the model to drop grammar for brevity ("sacrifice grammar", telegraphic notes) make its writing hard to follow. Flag them; the fix is to remove them.
- If written work leaves out detail the reader needs ("in rare cases", such as legal review): tell it not to set itself a word, page, or item target, and never to shorten the work by leaving points out. This makes responses 25–35 percent longer, and Anthropic says "don't add it by default".
- Can go slightly over a word or character limit. Where the limit is strict, because longer output is cut off or rejected, the prompt should tell it to aim for about 70% of the maximum, "because your replies come out longer than you estimate". A soft limit doesn't need this.
- Keeps visual work (webpages, artifacts, illustrations, 3D scenes) simple unless asked for more. When the user wants polish, even "Make visuals look better." in the message that asks for the work "improved most visuals", for about 15–40 percent more output tokens: on this model it is not an empty aspiration.
- Time estimates usually assume that the model does the work. A planning prompt whose work people will do should say so.

## Search and tool use

- If it reads more than a search or document task needs: "Keep each tool output small. Use narrow search terms and print only the few lines or the one section you need. Widen only if the first look misses …" at the start of the system prompt. It "slightly lowered scores on web research", and Anthropic says it "isn't recommended for coding": flag it in a coding prompt.
