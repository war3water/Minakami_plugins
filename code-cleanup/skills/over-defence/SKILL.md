---
name: over-defence
description: Finds and removes excessive defensive behaviour in a project — code that guards against cases that can't happen or hides failures, tests that pin one fix or a private detail instead of guarding what the project does, and standing rules for agents that have outlived their reason — while keeping validation where outside data enters, the tests that protect basic functions, and safety rules. Use when someone asks to remove over-defensive code, trim an overgrown test suite, or prune cautions and verification steps from CLAUDE.md, AGENTS.md, skills, or handoff notes.
disable-model-invocation: true
allowed-tools: Read(${CLAUDE_SKILL_DIR}/**)
---

# Over-defence

A defence earns its place when the thing it guards against can happen, and when what it does is visible to
whoever needs to know. Everything else costs without protecting. An unreachable guard is more to read and gets
copied into new code. A catch that turns a failure into an empty result hides where the failure started. A
test that pins one old fix fails on harmless changes and misleads whoever upgrades the code next. A caution
nobody remembers the reason for makes agents stop and ask about routine work.

The aim is to remove the excess and leave the protection: validation where outside data enters, tests that
fail when a basic function breaks, and safety rules all stay.

## Scope

Over-defence shows up in three materials, each with a section below: **code**, **tests**, and **agent-facing
text** (CLAUDE.md, AGENTS.md, rules files, skills, memory and handoff notes, prompts kept in the repository,
and the hooks and permission rules that enforce any of it).
Work on the ones the request names. When it names none, survey all three, say in a few lines what you found in
each, and ask which to act on. When nobody can answer, do the removals that need no yes and list the rest.

Sort every candidate into one of three groups:

| Group | Test | What happens |
|---|---|---|
| **Remove** | you can show that nothing anyone can observe changes | removed, with one line of evidence in the report |
| **Needs a yes** | removing or changing it alters what a user, caller, or agent experiences, or the call rests on judgement | listed once with the evidence and your recommendation; changed only after the user agrees |
| **Keep** | it guards something that can happen, and says so when it acts | left alone; named in the report only when a reader would expect it gone |

When you can't tell whether a guarded case can occur, the item needs a yes; say what you checked.

A rule in the project's agent files may demand the very defence the request asks you to remove ("every fix
keeps its test", "every function catches its errors"). The request is the newer instruction, so it decides
for the code and tests it covers: do the removals that need no yes, say in the report which rule they go
against, and propose the rule change that keeps the excess from coming back.

## Code

**Remove** a guard when the case it handles cannot reach it. Evidence that counts:

- every caller is in the repository and none can pass the value (name the callers);
- an earlier step on the same path already rejects or normalizes it;
- the language, a type, or the framework guarantees it (name the guarantee);
- it is a fallback, compatibility shim, or flag branch that nothing selects, checked the way dead code is
  checked: search configs, docs, scripts, CI and deploy files as well as source, and lookups by a built name.

Callers you can't see make a boundary: a published library's public functions, a CLI, anything an outside
config or another system can reach. A guard there handles outside data even when no caller in the repository
triggers it.

After each removal every reachable path behaves as before, so the project's tests and commands give the same
results; run them.

**Needs a yes:** a defence that does run, and makes things worse when it does:

- a broad catch that swallows the error or turns it into a default or empty result, so a failure looks like
  success;
- an early return on bad input with no error and no log;
- a limit (size cap, truncation, timeout, retry count) that drops or skips data without saying so;
- a retry or fallback that hides a dependency that keeps failing.

For each, say where it is, what a user or caller gets today when it fires, what they would get after your
proposed change, and what you recommend. The change is usually a repair, not a deletion: let the error surface
with its cause, or keep the limit and have the result say what was cut. Make each approved change on its own,
with a check that fails before it and passes after.

**Keep:** validation of user input, files, network responses, environment and config values, and public API
arguments; error handling that adds information or translates at a boundary (an exit code, a message for the
user); cleanup that must run (`finally`, closing handles, releasing locks); security checks; and any guard
with a stated reason that still holds.

## Tests

A suite exists to fail when a basic function or public behaviour breaks as the code evolves. A test earns its
place when breaking something a user or caller relies on would make it fail, and no other kept test already
would. A suite doesn't have to remember every past bug: a test of one narrow edge costs run time and reading
on every later change, and can mislead whoever upgrades the code, so it stays only when that edge matters to
the people who use the project.

**Remove** on evidence:

- exact duplicates: the same call and the same assertion as another test (name the pair);
- tests that can't fail: no assertion, an assertion on a mock's own configured return value, a skip or
  expected-failure marker with no live reason;
- tests of code that no longer exists, or that this run removed.

**Needs a yes**, presented as one list of keep, remove, and merge, grouped by reason with counts instead of
test by test:

- reproduction tests for one past fix (one input, often named for a bug or a date). Where a broader test
  already covers the behaviour, recommend removal. Where none does, go by what would be lost: for a basic
  function, recommend folding the input into a broader test as one more case; for a narrow edge that few
  runs ever meet, recommend removal and say what will no longer be checked;
- tests of private functions whose behaviour is also reached through a public entry point;
- tests that assert internals: mock call order or counts, private import paths, private fixture files, exact
  log text nobody reads.

**Keep:** tests that go through public entry points (commands, public API, stored file formats); a small set
of end-to-end runs of the main flows; a test that is the only one guarding a behaviour users rely on, whatever
it is named; and tests the user wrote as the specification of work still in progress.

Measure before and after: the test count, the run time, and what the suite covers (the project's coverage tool
when it has one, otherwise which public entry points the kept tests exercise). When a removal would leave a
reachable behaviour uncovered, keep one test of it, through the public path when possible. Report the numbers,
and name any covered lines that were lost and why that is acceptable.

Writing a failing test that reproduces a bug remains a good check of a fix. Keeping it afterwards is a
separate decision: keep it when it guards a basic function the suite was missing, otherwise delete it once it
has passed. A project rule that says every fix keeps its test is a candidate under "Agent-facing text".

## Agent-facing text

These files are the user's standing instructions, so nothing here is removed on evidence alone: every change
is proposed, with the line before and after, and applied only after a yes. Files outside the repository
(user-level memory and settings) are listed for the user, not edited.

Candidates:

- a caution whose subject is gone: it names a file, tool, branch, or prototype that no longer exists (show the
  search);
- a rule with no reason and no end ("never X", "always Y"). Look for where it came from: the text around it,
  `git log`, `git blame`. If the reason is found and still holds, propose rewriting the rule with its reason,
  its scope, and when it stops applying. If the reason is gone, propose removing it. If you find none, ask;
- absolute wording where the user wants to stay in control, not to forbid: "never delete files" where "ask
  before deleting files" is meant;
- a rule whose reason still holds and where one slip couldn't be taken back, but which exists only as text:
  propose a deny rule, a hook, or a CI check, and keep the sentence with its reason. Say which of the tools that
  read the file it covers, which ways around it stay open, and what wanted work it would also block. A rule that
  has exceptions stays text;
- re-check instructions that name no concrete check ("double-check your answer", "add a final verification
  step", "verify with a subagent"). Whether these help or hurt depends on the model that reads them. Before
  proposing a change, read "Agent-facing text" in `references/principles.md` for which model each piece of
  vendor advice names, and find out which models read the file (ask when the repository doesn't say). Advice
  about one model is not evidence about another;
- process rules that make defence pile up: "every fix adds a permanent test", "wrap every call in
  try/except", "validate all arguments in every function";
- the same rule repeated in several files.

**Keep:** safety and privacy rules (secrets, confirmation before destructive or outward-facing actions); the
commands that check work in this repository (a test, build, or lint command is a concrete check, not a
re-check instruction); and rules whose stated reason still holds.

This covers defensive text only. Reviewing a whole prompt against vendor guidance is a different job.

## How to work

1. Read the material in scope, run the tests and the documented commands, and note the starting state: the
   commit, whether the tree is clean, the test count and run time.
2. Collect candidates and sort them, with the evidence for each.
3. Do the "remove" group in small steps, running the tests and commands after each. If a result changes, the
   guard was reachable: undo that step and move the item to "needs a yes".
4. Present the "needs a yes" list once, with the AskUserQuestion tool when it is available, otherwise in your
   reply. Apply what the user approves and leave the rest as it is.
5. Report.

Leave only the requested changes: no commits, tags, branches, or stashes unless asked, and no working files.

## When a code-cleanup run brings you here

Do the "Code" section only, inside that run's level and its rule that behaviour stays the same. Remove what
the "remove" group covers, together with any test whose only job was to check a guard you removed. Put the
"needs a yes" items into the cleanup's report as questions, each with your recommendation, without changing
them. Leave the other tests and the agent-facing text as they are unless the user's request named them; say
in the report what the survey saw there, and that `over-defence` run on its own covers them.

## Report

Plain words, as short as the changes allow:

1. What was removed, grouped, with one line of evidence per group or item.
2. Behaviour changes the user approved: what someone gets now compared with before, and how to undo each.
3. What still needs a yes, each with your recommendation.
4. What you kept that a reader might expect gone, and why.
5. For tests: count, run time, and coverage before and after.
6. How you verified it: the commands and their results, and the starting commit.
7. When agent-facing text was in scope: the date the vendor guidance was last checked (the top of
   `references/principles.md`).

## Keeping the principles current

`references/principles.md` holds the official guidance this skill rests on, each entry with its page, heading,
exact quote, the model it names, and the date checked. When the user asks to refresh or re-check it, follow
`references/refresh.md`.
