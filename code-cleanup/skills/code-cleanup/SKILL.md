---
name: code-cleanup
description: Cleans up a codebase so a maintainer can read, debug, and change it, without changing what it does. Scales from one targeted change, to removing dead code and junk, to flattening scattered call paths and breaking up god functions, to a full overhaul or an ongoing campaign; when the request is empty or vague it surveys the project and asks which level to do. Use when someone asks to clean up, tidy, refactor, reorganize, untangle, simplify, remove dead code, or pay down technical debt.
disable-model-invocation: true
allowed-tools: Read(${CLAUDE_SKILL_DIR}/**) Read(${CLAUDE_PLUGIN_ROOT}/skills/over-defence/**)
---

# Code Cleanup

Make the project easier to read, debug, and change while its behavior stays exactly as it is: CLI output and
exit codes, error messages, stored formats and keys, order of side effects, and everything reached through
config, cron, or a lookup by name. The user has to be able to trust the diff as a pure refactor, so report bugs
instead of fixing them.

Two things make code hard to debug. In a god function every job shares one scope, so a wrong value can come from
anywhere in it. In fragmented code one job is spread over many small functions and files, so the reader has to
fetch the pieces and put them back together. Curing one by causing the other is no gain. Aim for the balance: a few
parts, each a whole job that can be understood, or ruled out, without opening the others. The code should also end
up smaller; one that grew was usually rearranged, not cleaned.

Change what has a nameable problem (dead, duplicated, hard to trace, misleading, untested and risky), and fix
every such problem within the level, not a sample. Report what you notice outside it.

## Pick the level

| Level | When | What it changes |
|---|---|---|
| **Targeted** | the request names one change | that change and what it requires, nothing else |
| **Tidy** | a broad ask on a project whose structure works | dead code, junk files, duplicated logic, unclear internal names, docs and examples that don't match the code; no moves |
| **Reorganize** | the request is about tracing or structure, or the survey finds forwarding layers, one job spread over many functions or files, a god function, an import cycle, or modules with several unrelated jobs or vague names | Tidy for the code in scope, then each command reads from its entry point to the work in as few steps as the work needs |
| **Overhaul** | helpers that conflict, or both kinds of problem across the project | Tidy and Reorganize over the whole scope, with conflicting helpers resolved into one and the difference explicit |
| **Report only** | the user asks for a review, a map, or a plan | findings and a plan, no edits |

Take the level the worst problem needs. A healthy project may need only a few fixes, and that is a complete
result. For an exhaustive or ongoing cleanup the user asked for, read `references/campaign-mode.md`.

When the request names the change, the pain, or the level, start. When it is empty or too vague to choose, survey
first, then ask one question and stop until it is answered: what you found, the levels that fit with what each
would touch here (your recommendation first), whether other code imports this project or something outside runs
it or reads its files, and whether bug fixes are wanted as a separate step. When nobody can answer, take the
level the survey supports, carry it out in full, and say so in the first line of the report.

## Work

Read the docs against the code, try the commands they show, and run the tests before changing anything. Keep the
outputs of the documented commands and compare them as you go. When the suite doesn't test a command or public
function you change, turn what you kept into a test that passes on the original code, and leave it in the
project's tests.

A step on a call path earns its place by doing something besides passing the call on: validation, normalization,
defaults, environment reads, error translation, ordering, a seam the tests patch, an extension point. Before
collapsing a layer or merging look-alikes, find what differs or happens there and carry it over, or keep the
difference explicit. In an interactive session, show the plan before moving many files.

Remove before you restructure. Dead, stale, duplicated, and over-defensive code goes first: that shortens functions
without adding a single jump, and what remains shows where the real boundaries are.

Then place the boundaries, case by case. No one move is right for every function, so judge each by what it does
to the code as a whole and to someone following the command:

- **Split** between two jobs, where few values cross, so that someone debugging can check a part by its inputs and
  result and move on. Steps that share most of their variables are usually one job.
- **Let a function grow** when it can take over logic that others repeat or do in a compatible way, and the whole
  gets simpler or shorter for it.
- **Join** a helper that makes sense only next to its one caller with that caller, and files that are always read
  together.
- **Leave it** when none of these makes the whole easier to follow.

The length of one function or the number of files decides nothing by itself.

If the survey finds defensive code that looks excessive and the level is Tidy, Reorganize, or Overhaul, or the
request is about it, read `../over-defence/SKILL.md` before planning and follow its section "When a code-cleanup
run brings you here". Otherwise name it in the report.

## What counts as dead

Delete what you can show nothing reaches, in every file type and through every lookup that never spells the full
name (built strings, prefix scans, registries, config values, aliased imports). On Python,
`scripts/dead_candidates.py` lists candidates. The user's "this is dead" is a lead to check too.

A search proves only what happens inside the repository. A published library's public API, documented features and
extension points, CLI commands, whatever docs, cron, or CI run, names a config from outside could select, and names
stored in files or databases are used from outside: keep them and ask. A file with uncommitted changes has no
backup in git, so deleting it needs a yes.

## Ask first

Anything you verify keeps behavior needs no question. Ask first, or leave it and flag it when nobody can answer:
changes someone outside the repository can observe, anything that depends on facts outside it, any behavior change
(bug fixes included), deletions you couldn't prove, and new tools, CI, or dependencies. The request approves what
it names.

## What the run leaves behind

Only the requested changes: no commits, branches, tags, stashes, or notes unless asked. Working files go in
`.agent_works/code-cleanup/`, listed in `.git/info/exclude`; remove both when you finish. Undo a failed step by
reverting your own edits, keeping any changes the user had not committed. A test may change only when it pins
structure you removed, and the report says so.

## Report

Plain words, as short as the change allows: the level and why; any behavior change and how to undo it; what
changed, with a line of evidence per deletion and, for Reorganize and Overhaul, each main command's path before
and after; the total lines of the code you changed and the functions behind each main command, before and after,
with what the reader gets for any that went up; what you left alone and why; questions with your recommendation;
and how you verified it, with the starting commit. For **Report only**, give the findings with evidence, each
main command's path, and the plan in order, each step with what it touches and what to verify first.
