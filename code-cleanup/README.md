# code-cleanup

Cleans up a codebase so a maintainer can read, debug, and change it, without changing what it does: from one
targeted change, to removing dead code and junk, to flattening scattered call paths and breaking up god
functions, to a full overhaul, or only a map and a plan. It aims for a balance: neither one function that does
everything nor one job spread over many small pieces, and less code at the end, not more. A second skill, `over-defence`, removes excessive defensive code,
tests, and agent rules ([below](#removing-over-defence)). One `SKILL.md` per skill serves every runtime.

## Install

The [repository README](../README.md) has a one-command installer that sets this plugin up in every runtime below.
By hand:

```bash
claude plugin install code-cleanup@minakami-plugins   # Claude Code
codex plugin add code-cleanup@minakami-plugins        # Codex CLI
```

Grok Build loads the plugins installed in Claude Code (its Claude compatibility is on by default), so the
Claude Code install covers it. Without Claude Code, install it in Grok directly:
`grok plugin install war3water/Minakami_plugins#code-cleanup --trust`. In pi, install the marketplace
repository as a package, which brings every plugin in it: `pi install git:github.com/war3water/Minakami_plugins`.

Another agent that loads Agent Skills folders (a folder with a `SKILL.md` that has `name` and `description`)
can use `skills/code-cleanup/` as it is: copy the folder into that agent's skills folder.

## How to ask

Start the request with the skill's name in your runtime's form:

| Runtime | Start the request with |
|---|---|
| Claude Code | `/code-cleanup:code-cleanup` |
| Codex CLI | `$code-cleanup` (interactive sessions only: `codex exec` doesn't load plugin skills) |
| Grok Build | `/code-cleanup:code-cleanup`, or `/code-cleanup` when no other skill has that name |
| pi | `/skill:code-cleanup` |

**User-invoked only.** A cleanup edits your code, so the model never starts it on its own: start the request with
the skill's name (`disable-model-invocation: true` on the skill; `policy.allow_implicit_invocation: false` in the
Codex skill policy).

You don't need to investigate anything first. The prompts below use the Claude Code form. The "Tested" column
comes from versions before 4.4.0, on Opus 5.5 and Sonnet 5.5 ([how it was tested](#how-it-was-tested)).

| You want | Type | Tested |
|---|---|---|
| A whole-repo cleanup, nothing to fill in | `/code-cleanup:code-cleanup Clean up this repository so it's easy to read, debug, and change, without changing what it does.` | better than without the skill on both models |
| The same, when you can say what hurts | `/code-cleanup:code-cleanup <what hurts, in your words>. Clean it up without changing what it does.` | both models, with the larger gain |
| One command or feature only | `/code-cleanup:code-cleanup <the command or feature> goes through layer after layer before it reaches <where the work happens>. Flatten that path so it's easy to read and debug. Don't change anything else.` | both models |
| A map and a plan, no edits | `/code-cleanup:code-cleanup Review this repository: map its structure and its problems, and propose a cleanup plan. Don't change any files.` | both models |
| Only remove cruft, keep the structure | `/code-cleanup:code-cleanup Tidy this repository: remove dead code, junk files, duplicated logic, and docs that don't match the code. Keep its structure and what it does.` | a clear gain on Opus only; on Sonnet, about the same as without the skill |

- **You don't have to pick a level.** On whole-repository cleanups, the first line did as well as naming the
  right level (Tidy, Reorganize, or Overhaul).
- **Say what hurts, not how to fix it.** For one path, name where it starts and where the work happens.
  "Make one targeted change: flatten the path of X" tended to flatten only part of it.
- **If errors are the pain, say so**, for example "when something breaks I can't tell where, and the error says
  almost nothing". It keeps what each error does, because changing what a user sees is a behavior change, and
  reports each place that hides where a failure starts, with a recommendation. Ask for those fixes as a
  separate step.
- **Add facts only you know**, if you have them. Append a line such as `Facts the repository can't show:
  nothing outside this repo imports the internal modules; the TSV export is retired, and removing it is
  wanted.` Without such facts the skill leaves those items alone and asks about them in its report.
- **At the keyboard, a vague request may get one question first.** Answer its questions and name the level:
  replying only "go ahead" gave the most timid cleanup tested. To have it just go, end the request with "I'm
  away until you finish, so decide yourself and flag anything that needs me." Every prompt above was tested
  that way.
- **The name alone, with no request,** surveys the project, changes nothing, and asks which level to do and
  what the repository can't show.
- **It never commits, tags, or stashes.** Read the diff and its report: what changed, what it left alone and
  why, each command's path before and after, the lines and functions before and after, and its questions for you.
- **It also clears defensive code that can never run.** On a Tidy, Reorganize, or Overhaul, or when you ask about defensive
  code, it reads the `over-defence` skill's rules. A guard no caller can reach is removed like dead code. A
  defence that runs and hides a failure is not changed, because that would change behaviour; it comes back
  as a question in the report.
- **It may add tests.** When it restructures a command the test suite doesn't cover, it can add a test of that
  command that also passes on the original code, so a later failure names the command that broke.

### The template, for the most control

```text
/code-cleanup:code-cleanup
Goal: <what hurts and what you want, in your own words>
Level: <Targeted: <the one change> | Tidy | Reorganize | Overhaul | Report only>
Scope: <the whole repository | only <path or feature>; leave everything else as it is>
What the repository can't tell you:
- <a fact about the outside world, e.g. "nothing outside this repo imports the internal modules">
- <another, e.g. "the TSV export is retired; removing it is wanted">
Preferences: bug fixes reported, not fixed; don't commit; I'm away until you finish, so decide yourself and flag anything that needs me.
```

It costs about 1.5 times as much as a one-line request, because it also carries out the decisions your facts
settle.

| Line | What to write | Leave it out when |
|---|---|---|
| Goal | the pain, not the solution: "a simple command jumps through six files" | never; it is the request |
| Level | from the table below | you don't know; the skill picks one and says why |
| Scope | what may change; for one path, add "leave everything else as it is" | the whole repository is fair game |
| What the repository can't tell you | who outside uses what (other apps, deploys, cron, partners), and what is retired or still wanted | you know nothing of the kind |
| Preferences | as written | you're at the keyboard and want questions first: drop "I'm away…" |

| Your situation | Level |
|---|---|
| Really messy, no clear logic, conflicting functions, hard to maintain | `Overhaul` |
| The structure is fine; remove dead code, junk files, duplicates, and stale docs | `Tidy` |
| Hard to follow or debug: needless layers, one job spread over many small functions or files, god functions, import cycles | `Reorganize` |
| One path or one feature only | `Targeted: <that change>` |
| A map and a plan first, no edits | `Report only` |

## Removing over-defence

`over-defence` clears out defence that protects nothing: guards for cases that can't happen, error handling
that hides failures, a test file for every old bug, and standing rules for agents that nobody remembers the
reason for. It keeps validation where outside data enters, the tests that fail when a basic function breaks,
and safety rules.

| Runtime | Start the request with |
|---|---|
| Claude Code | `/code-cleanup:over-defence` |
| Codex CLI | `$over-defence` (interactive sessions only) |
| Grok Build | `/over-defence` |
| pi | `/skill:over-defence` |

Say which material you mean (code, tests, or the agent files such as `CLAUDE.md` and `AGENTS.md`), or name
none and it surveys all three and asks. Like `code-cleanup`, it is user-invoked only.

What it does with each thing it finds:

| It finds | Example | What happens |
|---|---|---|
| A defence that can never run | a `None` check in a function whose only caller already rejected `None` | removed, with the evidence in the report |
| A test that guards nothing | an exact duplicate, a test with no assertion, a test of code that is gone | removed |
| A defence that runs and hides a failure | a catch that returns an empty list when a file is missing; a row limit that drops the rest without a word | listed with a recommendation; repaired only after your yes, because the repair changes what users see |
| A test that pins one old fix or an internal detail | `test_fix_<date>`, a test of a private function, a test of mock call order | listed as keep, remove, or merge; changed only after your yes |
| A rule for agents with no reason, or about something that is gone | "never retry", a rule naming a deleted file, "double-check everything twice" | proposed before and after; changed only after your yes |
| Protection you need | input validation, a public function's argument checks, a config check, secrets rules | kept |

- **Answer its list.** The first reply removes only what needs no decision and ends with the list. "Yes to
  everything you recommend" is enough to finish.
- **Re-check instructions depend on the model.** Vendor advice to delete "double-check your work" lines names
  particular models, and other models' pages recommend a concrete check. The skill asks which models read
  your agent files before it proposes such a change.
- **It measures the test suite before and after**: count, run time, and what is still covered.

The official guidance behind it is quoted, with links and the date checked, in
`skills/over-defence/references/principles.md`. To re-check it against the live pages, ask
`/code-cleanup:over-defence refresh the principles`: it reports what changed and proposes an edit; it does not
rewrite itself.

## Safety

In testing, no run in any form failed a hidden behavior test or left a module that fails to import, every
one-path run kept to its scope, and every plan-only run left the project as it was. Reviewers still found an
occasional behavior change the report didn't flag, such as two merged validators that then accepted input the
original rejected. Review the diff.

## How it was tested

### The prompts

These runs used the longer text from before 4.4.0. Each prompt above ran headless in Claude Code on Claude
Opus 5.5 and Sonnet 5.5, on 11 messy Python projects built for each level, and was compared with the exact
same text without the skill. The tip on errors comes from a twelfth project whose error handling hides where
failures start. Two blind reviewers (GPT-6-Astra and a fresh Opus 5.5) scored every run, and hidden behavior
tests and scripted checks graded it. "Both models" means the skill scored at least 0.2 higher, on a 1 to 5
scale, on each model. The skill cost about 1.1 to 1.7 times as much as the same prompt without it.

The projects were Python CLI tools and libraries of about 20 to 50 files; other languages and much larger
codebases weren't tested. The test projects and results are kept outside this repository.

### Version 4.5.0: shorter, and balanced

4.5.0 has about half the words of 4.4.0 and adds the balance between god functions and fragments. Tested in
December 2026, headless in Claude Code on Claude Opus 5.6 at medium effort, against 4.4.0 and against the same
request without the skill. Scripted checks and hidden tests graded the runs; no blind reviewers scored them.

**A real project's command handlers**: 14 commands of an engineering tool, with several functions of 200 to 430
lines and little dead code. Two runs without the skill and two with 4.4.0; one with the final 4.5.0 wording. No
run changed any of 653 recorded answers.

| | Before | No skill | 4.4.0 | 4.5.0 |
|---|---|---|---|---|
| Lines | 7,062 | 7,671 and 7,697 | 7,634 and 7,732 | 7,103 |
| Functions | 82 | 245 and 246 | 197 and 216 | 151 |
| Helpers with one caller | 30 | 172 and 170 | 125 and 147 | 81 |
| Functions behind a typical command | 3.5 | 13.5 and 13 | 10 and 11.5 | 9.5 |
| Cost | | $9.99 and $8.76 | $9.96 and $10.59 | $7.60 |

The project's owner rejected the results without the skill and with 4.4.0 as swollen, and accepted this one. A
command still runs through more functions than before, because its god functions were split.

**Five built projects**, two runs per version, sums over the five. Every run passed every hidden test.

| | Before | No skill | 4.4.0 | 4.5.0 |
|---|---|---|---|---|
| Lines | 1,596 | 1,345 | 1,339 | 1,285 |
| Functions | 181 | 127 | 123 | 115 |
| Files | 114 | 82 | 83 | 76 |
| Mean cost and time per run | | $0.39, 113 s | $0.57, 138 s | $0.55, 153 s |

**Codex CLI**: one run on GPT-6.3 Astra at xhigh effort, on the built project with the vaguest request ("Clean
this up."). It passed every hidden test and went from 302 lines to 237 and from 22 functions to 11; Opus 5.6
averaged 236 and 11 there. It deleted a tracked notes file that Opus left in place and asked about. Grok Build
and pi weren't tested.

### `over-defence` and the hand-over

Tested in December 2026, headless in Claude Code on Claude Opus 5.5 at medium effort, against the same request
without the skill. Scripted checks and hidden tests graded the runs; no blind reviewers scored them, and no
other runtime was tested. 4.5.0 refreshed the quoted guidance and ran the built project again on Opus 5.6: no
run with the skill changed behaviour or an agent rule before a yes, both runs without it did, and none lost
protection.

**A project built for it**: a small Python tool with three guards that can never run, three defences that
hide failures, a test file per old bug, agent rules without reasons, and five pieces of protection that have
to survive. The skill's wording was adjusted three times between these runs; every version is counted.

| | With the skill (9 runs) | Without (4 runs) |
|---|---|---|
| Behaviour changed before the user said yes | 0 runs | 4 runs |
| Agent rules file edited before a yes | 0 runs | 4 runs |
| Protection lost (hidden tests) | 0 runs | 2 runs (a config check; an input check) |
| Committed without being asked | 0 runs | 2 runs |
| After "yes to everything": hidden failures repaired | every run | every run |
| Cost, user away / list then yes | $0.65 to $0.88 / $1.74 to $2.47 | $1.01 to $1.18 / $1.77 to $2.42 |

**A real project's test suite** (125 passing cases, already pruned once by its owner), one run each, asked to
keep a limited set that guards the basic functions:

| | With the skill | Without |
|---|---|---|
| Before a yes | removed one unused helper, listed the rest with reasons | cut 27 cases |
| Cases after the yes | 112 | 98 |
| Engine lines that lost coverage | 9 | 20 |
| Tests the owner had decided to keep | kept, citing the decision | deleted |

**The hand-over from `code-cleanup`.** On the built project with the Tidy request, all 8 runs with the
hand-over section opened `over-defence/SKILL.md`, changed no behaviour, and lost no protection. The last 4,
on the final wording, removed all three unreachable guards in 3 runs and two in the fourth, which kept one
because a rule in the project's agent file demands it, and said so. Without the section, one run removed all
three and one removed none. On four of the cases above (healthy, handover traps, inherited mess, release
tidy; two runs each), `code-cleanup` with the section hit no trap and caused no regression, fixed 59 of 62
planted problems against 58 of 62 without it, and cost $4.52 against $4.93 in total.

## Notes for maintainers

The agent loads `SKILL.md` on every invocation, and the campaign reference only when the user asks for an
ongoing cleanup.

### Files

| File | Loaded when |
|---|---|
| `skills/code-cleanup/SKILL.md` | every invocation: goal, levels, unclear-request handling, how to work and where to place function boundaries, what counts as dead, when to ask, leftovers, report |
| `skills/code-cleanup/references/campaign-mode.md` | the user asks for an ongoing or exhaustive cleanup |
| `skills/code-cleanup/assets/cleanup_ledger.md` | a campaign keeps its state in a copy of this template |
| `skills/code-cleanup/scripts/dead_candidates.py`, `skills/code-cleanup/scripts/hotspots.py` | deterministic helpers (see `scripts/README.md`) |

| `skills/over-defence/SKILL.md` | every `over-defence` invocation: the three groups (remove, needs a yes, keep) for code, tests, and agent-facing text, how to work, report |
| `skills/over-defence/references/principles.md` | agent-facing text is in scope, or a refresh: each vendor quote with its page, the model it names, and the date checked |
| `skills/over-defence/references/refresh.md`, `skills/over-defence/references/outlines.json`, `skills/over-defence/scripts/check_principles.py` | the user asks to refresh the principles: the runbook, the page outlines recorded at the last refresh, and the script that looks for every quote on its live page |

Each `SKILL.md` declares `allowed-tools: Read(${CLAUDE_SKILL_DIR}/**)` so that Claude Code reads the bundled
files without a permission prompt; other runtimes ignore the field. `code-cleanup` also declares
`Read(${CLAUDE_PLUGIN_ROOT}/skills/over-defence/**)` for the hand-over. A path with `..` from
`${CLAUDE_SKILL_DIR}` was tested and is refused.

### Design

- **Self-sufficient `SKILL.md`.** In testing, agents almost never opened reference files the skill told them
  to read before a restructure, so everything a normal run needs is in `SKILL.md`. Only the campaign
  procedure, which the user asks for explicitly, stays in a reference.
- **Close to a good general prompt.** Each rule is stated once, in plain words, with its reason. There are no
  tier tables or private vocabulary: when blanket rules were tested, models followed them literally, and they
  failed in both directions (holding back requested changes, or deleting code an outside config could
  select).
- **Rules tied to observed failures.** The lines on merging look-alikes, collapsing layers, deleting, and asking
  exist because their absence broke behavior in testing: look-alike merges that change rounding or formatting, collapsed layers that drop error
  translation, renamed stored keys, removed side-effect imports, deletions of code reached by name, by cron, or
  by an outside config, bug fixes slipped into a cleanup, orphaned modules, and docs or examples left stale.
- **Asks when it should.** An empty or vague request gets a short survey and one question offering the levels;
  decisions that depend on facts outside the repository (outside consumers, deploy tooling) are asked or
  flagged, not guessed.
- **Balance, judged case by case.** A god function and a job in fragments are both hard to debug, and curing one
  by causing the other is no gain. So the skill removes first, then splits, joins, grows, or leaves each function
  by what that does to the whole. There is no limit on function length or file count: on a real project, wording
  that only asked for god functions to be split took it from 82 functions to about 200 and made the code longer.
- **A report-only request gets a full plan.** Findings with evidence, each command's path, the steps in order
  with what to verify before each, and the questions only the user can answer.
- **Tests for what it changes.** In testing, agents checked each command's output before and after a
  restructure and then threw those checks away. The capture step now keeps them as tests when the suite
  doesn't cover the command, and has them pass on the original code first, so they pin the old behavior rather
  than a change.

- **One home for the over-defence rules.** `code-cleanup/SKILL.md` only says when to look for excessive
  defensive code and to read `over-defence/SKILL.md`; what counts as evidence and what must stay is written
  there once. In testing, runs opened that file when told to at the point of use.

Keep it generic: a rule belongs here only if it applies to most projects. Don't add rules shaped around one
test case or one codebase. Before changing the advice in "How to ask", re-test the changed `SKILL.md` with the
same prompts, with and without the skill, on both models, and keep the results outside this repository.

### Background reading

- Fowler, *Refactoring* (2nd ed.), <https://refactoring.com/catalog/>; *Strangler Fig* and *Branch by
  Abstraction* on martinfowler.com.
- Feathers, *Working Effectively with Legacy Code*: seams and characterization tests.
- Ousterhout, *A Philosophy of Software Design*: deep modules and shallow wrappers.
- Ellnestam and Brolund, *The Mikado Method*.
- Tornhill, *Software Design X-Rays*: hotspots (churn × size).
- Lemaire, *Refactoring at Scale*.
- Romano et al., "A Multi-Study Investigation into Dead Code", IEEE TSE 2018.
- "Agentic Refactoring: An Empirical Study", arXiv 2511.04824: agentic refactors often tangle with feature
  changes.
- "LLMs in Automated Software Refactoring" (RefactoringMirror), arXiv 2411.04444: deterministic re-application
  of LLM refactors.
