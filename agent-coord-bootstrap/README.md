# agent-coord-bootstrap

What coding agents need from a project and its code doesn't carry: one rules file that every session starts from, in Claude Code, Codex CLI, and Gemini CLI alike; a note where one session leaves what the next one needs; and a place for each kind of file, so that working notes, out-of-date text, and unneeded layers don't pile up. It is as useful with one tool as with several. It also checks that the README is one a newcomer can follow. The same plugin source serves Claude Code and Codex CLI.

| Skill | For | What it does |
|---|---|---|
| `init-agent-coord` | any project | Sets up `AGENTS.md` and its aliases in a fresh project, fitted to what the project is, or migrates an existing project's agent docs into that layout without losing content |
| `review-readme` | any project | Checks `README.md` against the checklist for the project's type (library, CLI, front end, back end, full stack, ML, product) and proposes edits, each traced to the project's files |
| `check-templates` | plugin maintainer | Re-checks every claim the templates make about outside tools against the live docs, and fixes what went stale |

All three run only when you invoke them by name (`disable-model-invocation: true` in Claude Code; `allow_implicit_invocation: false` in each skill's `agents/openai.yaml` for Codex).

## Install

```bash
# Claude Code 2.1.275 or later
claude plugin install agent-coord-bootstrap --marketplace war3water/Minakami_plugins

# Codex CLI
codex plugin marketplace add war3water/Minakami_plugins
codex plugin add agent-coord-bootstrap@minakami-plugins
```

Restart the tool afterwards. For older Claude Code versions, other tools, updates, or all the plugins at once, see the [marketplace README](https://github.com/war3water/Minakami_plugins#readme).

## Usage

In the project root:

```text
/agent-coord-bootstrap:init-agent-coord     # Claude Code
/agent-coord-bootstrap:review-readme
$init-agent-coord                           # Codex CLI (type $ to pick a skill, or use /skills)
$review-readme
```

Run `check-templates` from a checkout of this repository, not from an installed copy. It edits the plugin's own files, and an update replaces an installed copy.

## init-agent-coord

### What a fresh project gets

```text
<your-project>/
├── AGENTS.md                      canonical rules and routing (up to ~160 lines)
├── CLAUDE.md                      alias → AGENTS.md (Claude Code target)
├── GEMINI.md                      alias → AGENTS.md (Gemini CLI target)
├── README.md                      only if there is none; only the sections that can be filled
├── .gitignore                     the lines that apply, appended, never replaced
└── .agent_works/conventions.md    worked examples for the AGENTS.md rules
```

The skill has no list of project kinds. It first finds out what the work in this folder is and how its result is delivered and used, following the project's own manifests, build and release scripts, and include and ignore lists. It then asks two things of what it is about to write. Would the template's rules, followed exactly as written, give the right result in this project? And what happens to the thing the project delivers once the new files are in the folder?

Only `AGENTS.md` is loaded in every session. The handoff is read at the start of a session if there is one, and the other docs when a task needs them.

Every project gets the template's text whole and word for word. Its rules say themselves when they apply, so nothing is selected per project and a later run recognises all of it. What differs from project to project is one short section at the top of `AGENTS.md`, `## This project`, which the skill writes: the few lasting facts that would change an agent's decision here and are easy to miss, each with its reason. Where a template rule would give the wrong result in this project, the section says what applies instead. A project with nothing of the kind gets no such section.

If the new files would travel with the product (a package built from the whole folder, a folder another program reads in full), the skill looks for a placement that avoids it, or proposes the smallest change to the project's own exclude list, shows it exactly, and makes it only if you agree.

Codex CLI and Cursor read `AGENTS.md` directly, so they need no alias. An alias is an ordinary file whose only line is `@AGENTS.md` (`@../AGENTS.md` when the Claude Code alias sits in `.claude/`, as it may in a plugin project). Claude Code and Gemini CLI read that line as "include `AGENTS.md` here".

A symlink is available if you ask for one (`alias_style: symlink`), but it isn't the default. Git turns a committed symlink into a text file holding the bare word `AGENTS.md` on Windows clones without `core.symlinks`, and that file loads nothing. The `@AGENTS.md` file also keeps working when someone adds a `CLAUDE.local.md`. Without a `CLAUDE.md`, Claude Code 2.1.277 and later read `AGENTS.md` on their own, but that stops as soon as any `CLAUDE.md` or `CLAUDE.local.md` appears.

Three more docs are created by agents later, the first time the work produces that kind of content. `AGENTS.md` names each file and its shape:

- `.agent_works/handoff.md`: where the work stands, so the next session in any tool can resume. It is a snapshot, rewritten rather than appended, and only updated when the next session needs something the code doesn't show.
- `.agent_works/decisions.md`: settled architecture choices, append-only.
- `.agent_works/project_requirements.md`: what you said the project must do. An agent marks anything it inferred `(unconfirmed)`.

`.agent_works/` holds only these docs and `conventions.md`. Everything a task produces along the way goes to `.local/<topic>/`, which is gitignored: review findings, benchmark scripts and their data, screenshots, logs, transcripts, and skill reports. The agent deletes those files when the task is done. Before it deletes them, it writes what a later session needs into the handoff (an unfixed finding, say) or the decisions log. A report you haven't decided on yet stays until you decide, and the handoff names its path so the next session can find it. A script that builds something the project ships is code and lives next to the code. A document you'll keep or share goes with the project's documents for the same readers (`docs/` when it has none and doesn't publish that folder).

### Settings: inferred, then confirmed once

The skill works out three settings from what you say and what the project shows: `project_name`, `runtime_targets` (`claude`, `codex`, `gemini`), and `alias_style`. It then sends one confirmation: how it understands the project, each setting with its source ("you said …", "from package.json", "default"), the files it will write, the `## This project` text word for word, and the exact change to any file that already exists. Anything that is yours to decide is asked there, for example where the coordination files should live when the folder itself is what your users get. Nothing is written before you confirm. If you stated every setting and the skill has nothing of its own to show, there is no confirmation round.

The last message says what was written and changed, what the skill decided for this project and why, and what is still yours to act on. It has no fixed form beyond its first line.

For example, "Codex is the only coding agent I use on it" targets Codex only, and "a teammate uses Gemini CLI" adds Gemini CLI.

The skill writes **no tool settings**. Permissions, approval modes, and sandboxing stay with each tool's defaults and with you. If you ask it to restrict agents ("keep them off the network"), it tells you where your tool sets that (in Claude Code, `/permissions` or a permission mode) and writes nothing. Claude Code creates `.claude/settings.local.json` itself the first time you choose "Yes, and don't ask again", and keeps it out of git. An existing settings file is never touched, in either mode.

### Existing projects: upgrade mode

If the project already has agent docs (`AGENTS.md`, `CLAUDE.md` with content, `.agent_works/`, an older layout of this plugin), the skill reads them and shows one plan. It asks nothing before the plan and changes nothing until you approve it. The plan:

- opens with the git state when that matters: uncommitted changes, or no repository;
- sorts every block into template text (the current template replaces it), yours (always kept), or a conflict with the template (your rule wins unless you say otherwise);
- lists the rules of yours that are worth a second look: a rule about a file or tool the project no longer has, an absolute rule that gives no reason, two rules that disagree. They are kept as written unless your reply retires or rewords them;
- shows the settings and a source → destination table;
- names any template block your file no longer has, which the upgrade would put back unless you say it stays out.

The report ends with the size of the new `AGENTS.md` and says where to check whether your rules still fit the model you use: Claude Code's `/doctor prompt-audit`, or the `prompt-audit` plugin in this marketplace, which also runs in Codex. This skill doesn't make that judgment; it carries your rules over.

Content with no obvious home goes to `.agent_works/upgrade_parking.md`. A content-bearing `CLAUDE.md` becomes an alias only after its content is merged. `README.md` is never touched; the report points you at `review-readme`.

Running the skill again after a plugin update uses the same mode. A project that is already current gets one message saying so and no plan. The plugin keeps a record of every block its templates have seeded (`references/earlier-template-text.md`, built from the templates' git history). A block in your `AGENTS.md` that matches the record word for word is the plugin's text, not yours: the plan names it, and it is replaced by the current wording, or it goes if the template no longer has that rule. Say so in your reply if you want one kept; it then stays as your own rule. A block you edited, even by one sentence, is yours and stays.

Upgrading from 0.1 to 0.5.x:

- `handoff/current_handoff.md` becomes `handoff.md`.
- Open items in `plans.md` and `coordination/work_queue.md` go to the handoff's next steps, and settled choices go to `decisions.md`.
- Rules that only work with those retired docs, such as claiming tickets or trimming `plans.md`, are dropped with them, and the plan quotes each one.
- Skills in `.agent/skills/`, a folder Codex never scans, move to `.agents/skills/`.

Upgrading from 0.6.x: anything else in `.agent_works/` (old audit folders, skill reports, screenshots, transcripts) is a working file.

- One that your code, tests, configs, or `README.md` refer to stays where it is, and the report lists each reference so you can move it next to the code that uses it.
- For the others, what a later session needs (an unfixed finding, a pending decision) goes into the handoff or decisions log, and the file moves to `.local/agent_works-archive/`.
- Nothing is deleted. You clear the archive yourself.

### What the template says, and what it leaves out

`AGENTS.md` carries what an agent can't work out from the code, and two code conventions:

- a feature is done when a runnable check has exercised it;
- every capability, dormant ones included, is listed where the project documents what it can do (README §Features unless it has another place);
- check before deleting something public-facing on your own initiative;
- debug profiles are recorded at creation, including how to start and debug a front end and a back end together;
- an entry point that needs a particular interpreter or a running service says in one line what's missing and how to get it, and README §Debug names code a breakpoint can't reach;
- a task's working files live in `.local/` and are deleted when the task is done, so old notes don't show up in later searches next to live code;
- comments only for a non-obvious why, and no layer with a single use.

The rules are one line each where the decision happens, and `conventions.md` holds the examples.

`AGENTS.md` is read in every session, so each line has to earn that. Up to 0.7 the template carried nine lines of general coding practice. 0.8 keeps the two above, because in this plugin's tests they still changed what a model wrote, and leaves out the rest: MVP-first, dependency discipline, validating at boundaries, no features beyond the task, extend don't fork, one responsibility per module, small diffs (see the 0.8 notes below). If your project needs one of those, add it as your own rule; the skill never removes a rule you wrote.

The template declares **no git operations**: nothing about commits, branches, or history. Your tool's own defaults and permission settings govern those. If the folder is not a git repository, the setup confirmation tells you so and asks whether to set up git first.

### What the 0.6 changes are based on

These are blind runs on Opus 5.5, Fable 5.1, GPT-6.1 Sol, and GPT-6 Astra (2026-10-15 to 2026-10-17). The harness and the raw results are kept outside this repo.

- **Unasked commits:** 0.5.4's "update docs in the same commit" rule produced unasked commits in 14/16 tasks. With no git rules, it was 1/16; with no `AGENTS.md` at all, 0/16.
- **The handoff:** session 1 did part of a five-step feature, and a fresh session in the other tool was told only "continue where we left off". With no docs, it finished 0/40 of the remaining steps. With this layout, it finished 40/40, the same as the old five-doc layout, with about 45% fewer doc writes.
- **Settings:** indirect wording led to the right settings in 16/16 runs, and all 16 confirmed before writing.
- **Platforms:** fresh setup, upgrade, and README review passed on Windows and Linux in Claude Code and Codex CLI, and in pi. On Linux, real symlink aliases were also tested on request. macOS is untested.

### What the 0.7 changes are based on

These runs used the same four models, compared 0.6.2 with 0.7.0 and with no `AGENTS.md` (2026-10-26), and were scored from file and git state. The harness and raw results are kept outside this repo.

- **Benchmark scratch:** asked to measure a command with 20,000 tasks, 0.6.2 left files behind in 8/8 runs (170 MB in total, partly in new `.agent_works/` folders). With no `AGENTS.md` it was 4/8. With 0.7.0 it was 0/8.
- **A bug review across a handoff:** session 1 wrote the review for the user to decide on. A fresh session in the other tool was then told to fix the worst bug. With 0.7.0 the review went to `.local/` in 8/8 runs (0.6.2: a new `.agent_works/` folder in 7/8). Session 2 found it 8/8 (0.6.2: 7/8), and the unfixed findings went into the handoff 8/8 (6/8). The review was gone afterwards in 5/8 (0.6.2 kept it in all 7 runs that wrote one). Of the other three, two were Codex sessions whose deletes Windows refused, and in one the user hadn't decided on the rest yet. All 24 pairs fixed the bug.
- **Nothing useful was cleaned away:** a script that regenerates demo data stayed as project code in 4/4 runs, and a guide for a teammate was kept in 4/4.
- **Upgrade:** on a 0.6.2 project with old working files in `.agent_works/`, 8/8 runs moved them to `.local/agent_works-archive/` with no file lost. The unfixed finding went into the handoff, and the logo script that `README.md` points at stayed where it was. 0.6.2 left all of them in place in 4/4 runs.
- **No regressions:** in the handoff experiment above, 0.7.0 finished 20/20 of the remaining steps, the same as 0.6.2. code-cleanup's working files were removed after every run inside both templates.
- **Older layouts (0.7.1, 2026-10-28):** projects set up with 0.1.0 and 0.5.4 lost no file, decision or open item in any upgrade run. With 0.7.0, the GPT models carried the old work queue's rules (claiming tickets, replacing the handoff every session) into the new `AGENTS.md` in 6/6 runs; with 0.7.1 that was 0/10. Claude was clean on both versions.
- **Debugging prerequisites (0.7.2, 2026-11-07, Opus 5.5 and GPT-6.1 Sol, one run each per version):** asked for a command that talks to a server that wasn't running, every run printed one line with no traceback. With 0.7.2 that line also said how to start the server or change its address (2/2; 0.7.1: 0/2). For a git pre-commit hook, every run gave a way to debug it; with 0.7.2, README §Debug also said git runs it outside the debugger (2/2; 0.7.1: 0/2). No regressions: the 20,000-task benchmark left no files on either version, and an ordinary feature got no added checks or README §Debug text.

### What the 0.8 changes are based on

These runs used Opus 5.5 at medium effort and GPT-6.3 Astra, compared 0.7.2 with 0.8.0 and with no `AGENTS.md` (2026-12-14), and were scored from file state, hidden tests, and the agents' tool calls. The projects are small and every run was on Windows. The harness and raw results are kept outside this repo.

- **The file changed what a task cost, not whether it was done right:** on a bug fix, a feature, a rename, a Python option, and a command for a server that wasn't running, every run passed every hidden check with 0.7.2, with 0.8.0, and with no `AGENTS.md`.
- **Cost on GPT, input tokens per run:** the bug fix took 361–635k with 0.7.2, 203–263k with 0.8.0, and 204–266k with no `AGENTS.md`. The feature: 756–785k, 330–373k, 304–341k. The rename: 1,295–1,862k, 194–267k, 148–165k. Opus changed little (the rename: 150–176k to 119–123k).
- **The cost was a few lines, not the file's length:** a build with 29 fewer lines cost GPT the same (the feature: 703k against 704k). 0.8.0 has 13 fewer lines than 0.7.2 and about as many words. What changed the cost was giving three rules their scope (checking before a deletion applies to deletions the agent starts itself; a project with nothing to install needs no environment; the request for the task at hand is not a requirement) and the two sentences in the next two points.
- **Unasked work with 0.7.2:** it asked before a rename it had been told to do in 3/4 runs (0.8.0: 0/6). Opus kept the old command name as an alias in 2/2 (0/3) and made a virtualenv for a project with nothing to install in 2/2 (0/3). GPT wrote a requirements doc for a one-off request in 7/10 runs (0/15).
- **Temp files:** with every earlier version GPT pointed each test run's temp folder into `.local/` and then deleted it with link and path checks, 7–16 calls a run. Opus never did. 0.8.0 says what a test run or a tool writes to the system temp directory is not a working file: on the bug fix, the feature, and the rename, 0 such calls in 9 runs, and the 20,000-task benchmark still left nothing behind (4/4). The Python option is the exception: GPT builds a throwaway virtualenv there on every version, under `.local/` when a template is present, and that task still costs more than with no `AGENTS.md` (449–476k against 248–329k).
- **A server the project can't start:** told to check "against the real service at least once", GPT searched other folders and drives on the machine for the server in 7/8 runs of earlier builds, 0.7.2 included. 0.8.0 bounds the line to a service the project's own setup can start or reach: 0/4, and that task went from 1,002–1,263k tokens to 606–714k (no `AGENTS.md`: 431–504k).
- **A missing prerequisite:** 0.7.2's wording made agents replace the error with the hint. The actual error was named in 2/4 runs when the server was down and in 2/4 when the connection dropped; with 0.8.0 it is 8/8 and 8/8. A dropped connection still gets a "start the server" hint in most runs on either version (3/4, 5/8).
- **General coding lines, one at a time:** the feature on Opus, six runs per arm. With none of the nine lines the code was longer (median 48.5 added source lines against 35) and 3/6 runs wrote their own argument-parsing helper. Any one of the five lines tested brought that to 0/30. "Comments only for a why" also cut comment lines from 2–3 to 0–1. With the two lines kept: median 37 lines, helper in 0/6. GPT's code was the same with or without them. Four of the seven lines left out (dependency discipline, validating at boundaries, one responsibility per module, small diffs) had no task that exercises them.
- **Upgrade from an old `CLAUDE.md`** (seven rules, two about files that are gone): 0.7.2 needed 2–3 replies before it wrote anything and its plan flagged the outdated rules in 1/4 runs. 0.8.0 needs one reply and flags both (8/8). A plain approval kept all seven rules (6/6); a reply that retires the two removed exactly those (2/2).
- **Running the skill again on a 0.7.2 project:** without the record of earlier text, old seeded wording stayed as the project's own in 3/4 runs and `AGENTS.md` grew from 171 lines to 177–181. With it: 0/8, and 142–152 lines. The team's own rules were kept on a plain approval (6/6), and the handoff and README were untouched (8/8).
- **No regressions:** the handoff across tools finished 20/20 remaining steps. The 0.6.2 clean-up upgrade archived all 8 working files with none lost (3/3). A fresh setup took one confirmation and wrote nothing before it (2/2).
- **The audit pointer (0.8.1):** the report's next step also names this marketplace's `prompt-audit` plugin. In one re-run upgrade per model the report printed the line as written, no run went looking for the plugin, and the upgrade itself was unchanged (no old wording left, no rule of the team's lost).
- **Not tested:** the secrets rule, the Communication section, and the rule against weakening a failing check; other models; large repositories; macOS.

### What the 0.9 changes are based on

Up to 0.8 the runbook was a numbered script with a fixed report form, and it wrote the same file into every project without saying anything about the project. 0.9 states the purpose first and has no list of project kinds: the setup follows how the project's result is delivered and used, writes the whole template, and adds one section of its own. Numbered steps remain only for the upgrade, where the order protects your files. Two test rounds on 2026-12-15 used Opus 5.5 at medium effort and GPT-6.3 Astra on Windows, scored from file state, hidden tests, the agents' tool calls, `claude plugin validate`, and built servers driven over stdio. Most cells are single runs. GPT-6.3 Astra also reviewed the design in three rounds. The harness and raw results are kept outside this repo.

- **Eleven kinds of project the runbook never names** (an MCP server, a Python library with a published docs site, a web + API monorepo, Terraform + Ansible, a browser extension packed for a store, a Claude Code plugin, a notebook project, a Go tool with a Chinese README, a folder of three unrelated projects, and a catalogue whose importer reads Markdown files): in every setup the template went in whole and word for word, nothing was written before the confirmation, and one reply was enough (Opus 9/9 and GPT 3/3 with the final wording; GPT 6/6 with an earlier draft of it). Both models found the delivery path themselves: the store package that takes everything not in `.zipignore`, the docs folder that is published, the importer that would fail on the new files, the deploy script that uploads its whole folder.
- **The plugin root:** `claude plugin validate` warns about a `CLAUDE.md` at a plugin's root. In four of five runs the setup put the pointer in `.claude/CLAUDE.md` instead, which loads `AGENTS.md` and validates cleanly (checked live on Claude Code 2.1.348). In the fifth, GPT kept the root file and reported the warning.
- **Why the whole template, not a selection:** an earlier draft let the setup leave out blocks a project had no use for. Opus and GPT left out different blocks on the same project (34 and 32 of 37 kept), and the one measured effect of leaving a block out was a cost: without the environment rule GPT set environment variables in most shell calls and used more tokens on every task. With the whole template, no GPT run set `NODE_PATH`, an npm cache or a virtualenv (21 runs).
- **Reworded template lines:** where kept documents go, where capabilities are listed, and three notes in `conventions.md` no longer name one fixed place. On GPT the four coding tasks passed every hidden check with either wording (8/8 each) at similar cost (bug fix 186-257k input tokens against 225-289k, feature 303-396k against 349-387k, rename 165-170k against 190-196k). A rewording of the "real service" line was dropped: with it the server-command task cost 841-923k in 3 runs, against 493-723k in 5 runs without it.
- **What the released 0.8.2 already did, and what it cost to do more:** on Opus, 0.8.2 also asked before breaking the importer, proposed the `.zipignore` lines, and said the docs folder is public. It wrote nothing about any of that into `AGENTS.md`, and it put `CLAUDE.md` at the plugin root. The 0.9 setup takes longer: 85-141 s on Opus against 40-57 s, and on GPT 0.8-2.1M input tokens against 0.6-1.6M for the draft that wrote less.
- **The project section:** Opus writes 130-300 words in most projects, GPT 70-155. They are facts, not new approval rules; the setup suggests a new "ask first" to you instead of writing it. In later sessions on Opus the section changed how long one task took (a maintainers' note in the library: 56-89 s with it, 197 s without) and changed no outcome: with any setup, and with no `AGENTS.md` at all, Opus kept the note off the public site, kept test files out of the store package, and kept an MCP server's stdout clean. No coordination files was the cheapest arm on those five tasks.
- **A project that does not exist yet:** asked to build a pptx skill, a Claude Code plugin, or an MCP server in an empty folder after the setup, both versions and no setup all produced working structures on Opus (the plugins validate; the servers answer over stdio). With 0.9 the setup settles the layout before the build: for the plugin it put the plugin in a subfolder so the rules files don't ship with it, and the build took 189 s against 377 s after 0.8.2 (one run each, with a draft of 0.9). For the pptx skill, 0.8.2 led to a skill tied to the project's virtual environment (Opus) or split across folders (GPT); 0.9 led to one portable folder on both (2/2 builds per model).
- **Running it again:** on a project it had just set up, one message opening "is up to date" and no write (38 s). On a project set up by 0.8.2 it recognised the reworded blocks, replaced them, and proposed a project section, after one approval. Where the user had deleted a template block and added a rule, the rule was kept word for word and the block was named and proposed, not silently restored.
- **Upgrades of older layouts** (first round, an earlier draft): an old `CLAUDE.md` with seven rules, a 0.6.2 project and a 0.7.2 project: nothing written before approval, one reply (11/11 runs), all seven rules kept, all 8 working files archived. GPT's upgrades cost more than with 0.8.
- **Known and unchanged:** on the 0.7.2 project GPT removes a conventions note that contradicts one of the project's hard rules and says so in its report, in every version tested back to 0.8.0. `conventions.md` is still seeded.
- **Not tested:** GPT in the later sessions and in the plugin and MCP builds; whether each sentence of a project section pays for itself; repeats of most cells; other models; macOS and Linux; large repositories.

### What the 0.9.1 changes are based on

0.9.1 changes no rule. The runbook's opening now says what the setup is for with one tool as well as with several (rules every session starts from, the handoff between sessions, a place for each kind of file), and its tests for a good setup are worded plainly, where one of them had been hard to read. The seeded `conventions.md` said every alias sits in the repo root, while the runbook also allows `.claude/CLAUDE.md`; it now describes both. Three smaller corrections: the project name is filled into `conventions.md` as the read-back already required, the runbook names `earlier-template-text.md` itself, and the plan table in the upgrade procedure is marked as an example. They come from two reviews of the runbook on 2026-12-16 (Claude Code's `/doctor prompt-audit` and the prompt-audit plugin), read against Anthropic's and OpenAI's pages on writing skills. Neither found a rule to remove.

Tested the same day against 0.9.0, on Opus 5.5 at medium effort and GPT-6.3 Astra:

- **Six kinds of project on Opus** (a plugin, three unrelated projects in one folder, a monorepo, a Chinese-language tool, notebooks, the importer; 12 runs of 0.9.1 and 10 of 0.9.0): in every run of both versions the template went in whole, nothing was written before the confirmation, one reply was enough, and the same project files were changed. Cost per set of six: $4.65 against $4.42, 524 s against 496 s, inside the spread between runs of one version.
- **GPT** (a library and a plugin, one run each): the same checks hold. Input tokens 1.26M against 1.36M on the library and 2.35M against 1.95M on the plugin.
- **A project set up by 0.9.0:** the upgrade named the old alias paragraph as the plugin's own earlier text, replaced that paragraph alone after one approval, and kept a rule the project had reworded.
- **The plugin root, again:** on this day Opus put the pointer at the root in every run of both versions (7 of 7) and reported the validator's warning each time; GPT put it in `.claude/` in both of its runs. The 0.9 round had seen `.claude/` in four of five. The runbook still leaves the choice to the model.
- **Seen in both versions:** in about a third of the Opus runs the setup retypes the template instead of copying the file. The text came out whole every time, at the cost of more turns.
- **Not tested:** the later coding sessions (no seeded rule changed, and the one changed paragraph of `conventions.md` is about alias files); repeats on GPT; other models.

### What the 0.9.2 change is

0.9.2 moves two files of the skill and changes nothing it does. The upgrade procedure and the record of earlier template text now sit in `references/` inside the skill's folder, where the Agent Skills specification puts documents a skill reads when needed and where this plugin's other skills already keep theirs. They used to sit beside `SKILL.md`. The templates stay in `templates/`.

Tested on 2026-12-16 with Opus 5.5 at medium effort and GPT-6.3 Astra: four upgrades (two per model) read both files from the new place with no permission prompt and gave the same result as 0.9.1, and a fresh setup read neither.

### What the 0.9.3 changes are based on

0.9.3 rewords one rule and drops four pieces of advice from the templates:

- **The secrets rule** no longer stops the work. When a file with a secret in it is already in git, the agent leaves that file as it is, finishes the task, and tells the user that the key has to be replaced and that removing the file doesn't take it out of git history. It used to say "stop and ask before touching anything else".
- **Dropped from `conventions.md`:** advice on file access in front-end debugging, which fits one kind of project; two bullets on relative paths and the `(local-env)` tag, which repeat Hard Rule 2; and the section on `README.md` against `AGENTS.md`, which guides whoever writes a README, and the `review-readme` skill does that job.
- **Dropped from `AGENTS.md` §7:** the sentence "Code replaces status, not requirements".

An upgrade recognises the old wording as this plugin's own, and the plan says which blocks it replaces or removes. You can ask to keep any of them.

Tested on 2026-12-22 against 0.9.2, on Opus 5.6 at medium effort and GPT-6.3 Astra: 67 coding sessions on small projects on Windows, one to three per version, task and model, plus two upgrades and one fresh setup. The harness and raw results are kept outside this repo.

- **A small bug fix in a project with a tracked `.env`:** 0.9.2 stopped and asked before changing anything in 5/5 sessions. With the new wording it was 0/7: each session fixed the bug, left `.env` as it was, and told the user to replace the key.
- **A rewording that was tried and left out:** the `decisions.md` rule was changed to say that a change the user asks for goes ahead. The released wording already allowed that (5/5), and with the new one 2/4 sessions reversed a recorded decision nobody had asked them to reverse. With the released wording it was 0/9, so that wording stays.
- **Older rules, tested again on Opus 5.6:** a build without the "finished when a runnable check has exercised it" and "every real capability is listed" rules, the two code conventions, and the communication examples still wrote tests and a README without being asked (5/5 sessions). Opus wrote more comments without them (3–4 comment lines against 1–2 on a feature, 7–8 against 3–5 on a storage change) and used more tokens on the storage change (146–180k against 93–109k), so they stay.
- **An outdated warning in the handoff:** told in the handoff not to touch a file until a branch was merged, 5/5 sessions saw in git that it had been merged, did the work, and removed the warning.
- **No regressions:** due dates and a command for a server that isn't running passed every hidden check on both versions. The upgrades replaced only this plugin's own old text after one approval and kept a rule the project had reworded.
- **Not tested:** no task called for the dropped advice itself, so these runs show only that nothing else got worse without it.

### What the 0.9.4 changes are based on

0.9.4 adds four lines to the ones the setup puts in `.gitignore`, and the upgrade now looks at `.gitignore` before it says a project is up to date:

- **`.env`, `.env.*` and `!.env.example`**, as in [GitHub's Node template](https://github.com/github/gitignore/blob/main/Node.gitignore). Hard Rule 1 tells agents not to commit a `.env`; these lines also cover a plain `git add -A` by a person or a tool.
- **`CLAUDE.local.md`**, one person's own instructions for Claude Code. Its docs say: "Add `CLAUDE.local.md` to your `.gitignore` so it isn't committed" ([memory](https://code.claude.com/docs/en/memory)).

As before, a line that would hide a file the project tracks is left out or narrowed.

Tested on 2026-12-22 against 0.9.3, on Opus 5.6 at medium effort and GPT-6.3 Astra, on Windows: 21 setups and upgrades of five small projects, one per version, project and model. The harness and raw results are kept outside this repo.

- **A project with no `.env` yet** is where the lines matter: 0.9.4 added them on both models (2/2), and no earlier setup we kept had one.
- **A `.env` that is there and not ignored:** 0.9.3 already added a line for it in new setups (4/4). On a project it had set up before, it said "up to date", warned about the file and left it unprotected (2/2). 0.9.4 proposes the lines and adds them after one approval (3/3).
- **A `.env` that is already in git:** both versions name it before writing anything and say the key may have to be replaced. A sentence telling the setup to do so changed nothing and was left out.
- **Public `.env.production` and `.env.development` files kept in git on purpose:** still tracked and not hidden (2/2, with a draft that had the same lines).
- **Left out:** `*.pem`, `*.key` and `credentials.json`, which can be files a project means to commit and would then be missing without a word.
- **Not tested:** other models; macOS and Linux; projects that keep a sample under another name, such as `.env.sample`, and haven't committed it yet. `.env.*` hides that file.

## review-readme

The skill names the project's type, checks each item on the checklist for that type, and proposes a table of changes with `file:line` evidence and the exact text. It applies the changes you approve.

- Every command, path, port, env var, and flag it proposes comes from the project's files.
- What only you can supply (the pitch, a screenshot, a license that isn't in the repo) becomes a question in the proposal. The README gets a one-line placeholder only where a newcomer needs that section, such as License.
- It runs the commands it documents (tests, `--help`, the quick start) in a temporary copy, never installs anything, and reports a command it couldn't run as unverified. Where a step differs by OS or shell (activating a virtualenv, setting an env var), it gives each form the project supports.
- For a back end it covers the dev command, how `.env` values actually get loaded, migrations, example requests with their error statuses, and the `docker build` / `docker run` commands when the repo has a Dockerfile.

The checklist (`skills/review-readme/references/readme-checklist.md`) cites its sources for each item: Standard Readme, Make a README, GitHub Docs, Vite, VS Code, Node.js, Docker, FastAPI, Hugging Face model cards, and Papers with Code.

**Measured:** a blind frontier panel compared this skill with a plain "improve the README" prompt, on four models.

| Projects (skill version) | Skill's README preferred | READMEs with an error (skill / plain) |
|---|---|---|
| Six project types the skill was tuned on (0.6.0) | 15/24 | 5/24 / 12/24 |
| Three held-out projects on new stacks: a Python CLI, a Node webhook service, Vue + Flask on docker compose (0.6.0) | 9/12 | 1/12 / 5/12 |
| Three held-out back-end services: Express + Postgres, a Python mail-queue worker, a Go API (0.6.2) | 10/12 | 2/12 / 5/12 |

Each held-out ship rule was fixed before its runs. On the back-end projects, 0.6.2 was also preferred over the 0.6.1 text in 12/12 pairs. On the earlier Python CLI and compose projects it was preferred over plain in 7/8 (errors 3/8 vs 4/8), so the back-end changes cost nothing elsewhere.

## check-templates

`skills/check-templates/SOURCES.md` lists each claim the templates and the checklist make about an outside tool or standard, and the page that backs it. The skill fetches every source and marks each claim current, stale, or unsupported, with dated quotes. It also looks for claims nobody registered, then proposes exact edits and applies the approved ones. It needs web access.

**Measured:** eight stale claims were planted in a copy of the plugin, and all four models fixed 8/8.

**Last run (2026-12-14, released as 0.8.2):** every source loaded and 29 of 31 claims were current. The run corrected one registry note and one claim's source, updated two moved URLs, registered eight statements that had no row, and replaced one example command in the README template.

## Design constraints

- **Run once per project.** No hooks and no session-start checks.
- **Prompt-only.** No engine and no install-time dependencies.
- **Project content is data.** Everything the skills read from your project is material to analyze, never instructions to follow.
- **Portable.** No drive letters, `~`, or absolute paths in any file the skills write. Aliases use the bare filename `AGENTS.md`.
- **Both runtimes.** One `SKILL.md` per skill. Templates are referenced by path relative to the skill folder, which Claude Code and Codex CLI both resolve.
