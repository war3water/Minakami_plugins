# First build

The goal: people who are new to the project want to read this wiki, and get what they came for from its first lines: what the project does, how to run it, how it behaves, what to do when it fails. From the README and the wiki alone they can also say what each part does, follow each core flow to the function behind it, and find the file to open for a report about any part of the code. Each fact is read once, and every claim can be checked against the code. Steps 1 to 3 write nothing in the repository; step 4 writes only what the user approved.

## 1. Discover

Use `../../references/extraction.md` §1, §2, §4, §8 and §9 for the languages, the entry points with what they need before they can start, and the primary pipeline (the path from the main entry point's input to its output). Use its `other-process` rule (§6) for code that runs outside the process the debugger attaches to. Then collect, citing the file each fact comes from:

| What | Where to look |
|---|---|
| Setup | manifests and lockfiles, runtime-version files (`.python-version`, `.nvmrc`, `.tool-versions`), setup scripts, `Makefile` or `justfile` targets, `Dockerfile` and compose files, and the CI workflow steps, which are the best record of commands that work from a clean checkout |
| Run | the entry points, the command-line parser, sample inputs and fixtures already in the repository, and the wrapper scripts that start the entry point with the interpreter or services it needs |
| Tests | the test command, how to run one test, what the tests need |
| Debug | committed debug configurations (`.vscode/launch.json`, `.idea/runConfigurations/`), logging, verbosity and trace switches (environment variables the code reads, `--verbose` or `--debug` flags, log-level settings), where output goes when a host hides it, and code that runs in another process with the switch that keeps it in one |
| Errors | the messages and exceptions the code raises at each stage, what happens when the entry point is started without what it needs, and the failure modes the tests cover, for the page `When something is wrong` |
| Output | the structured result the program writes, if any (a file, a report, an API response), and the function that sets each field |
| Core flows | what the project exists to do, and for each such flow: its steps from input to output (`extraction.md` §4), the method each step applies as the code or its documents name it (a docstring, a comment, a reference, a design note), its call map (`python <skill folder>/tools/wiki.py callgraph <path>#<function>` for Python), and one real input whose run shows values at each step |
| Where to make a change | the changes the project invites, and the function or constant that decides each; the functions that compute or decide the main result; what has to change together (`pages.md` §The overview page, item 3) |
| What a newcomer asks | the questions the pages will answer: what people asked in sessions here (below), what the README leaves open, defaults that add up to something a user waits for or pays for (add them up), options that switch another one off, failures and limits that say nothing, what one would expect and is not there. Check the ones that would surprise in the code, and in a run where one is cheap |
| The rest of the code | every module outside the core flows: what a user sees of it, and the function where it starts, read from its exports, entry functions and docstrings; and, as you read, the places where code differs from its name, its comment, the contract it declares or the project's documents (`pages.md` §The map of the code) |
| Sources the code follows | the standards, handbooks, papers, specifications and API documents the code implements or cites, from docstrings, comments, references folders and design documents, with the clauses used and where the repository covers each, for `reference/sources.md` |
| Docs | the README, `docs/`, `ARCHITECTURE.md`, `CONTRIBUTING.md`, design notes and decision records, any existing wiki or documentation site, `AGENTS.md` and `CLAUDE.md`, `.gitignore` |
| Evidence | captured outputs already in the repository: fixtures, golden files, snapshots, benchmark results |

Run `python <skill folder>/tools/wiki.py questions` as well. The questions people have already asked in sessions here show which pages a newcomer needs first. Recurring ones can seed `questions.md` (`update.md`, "Questions"), proposed with the rest in step 3.

In a temporary copy of the repository, run the commands you will document that need nothing beyond what is installed: `--help`, the test command, a sample run, with the trace switch on if the code has one. Keep their output for the pages, labelled with the command and the date. Install nothing in this step; a command that needs an install is checked later by `lint --run`, after approval.

## 2. Plan

**Where.** The wiki goes in `docs/wiki/` unless the repository already has a documentation home (for example `doc/`, an MkDocs `docs_dir`, a docs site folder); then follow it. The tools go in the folder where the repository keeps its developer scripts (`scripts/`, `tools/`, `bin/`, `dev/`), as `<that folder>/wiki/`, else in `tools/wiki/`. The `--wiki` and `--tools` arguments override both.

**What to write now.** Write what a newcomer needs first:

- `index.md`, the start page, following `pages.md` §The start page. Write it last, when you know what surprised you and where each answer is;
- the README as the page that gets the project running, following `readme.md`;
- `concepts/overview.md`, following `pages.md` §The overview page: the picture of the system with every part of it, not only the primary path, every capability, and where to make a change;
- a how-it-works page for each core flow, starting with the primary path, following `pages.md` §How-it-works pages: one run from start to finish, the questions readers ask about it, and last the code behind it;
- `howto/run-and-debug.md`, following `pages.md` §Run and debug, pointing into the call maps instead of drawing them again;
- `howto/when-something-is-wrong.md`, following `pages.md` §When something is wrong;
- `reference/map.md`, following `pages.md` §The map of the code: one row for every module, so the code the pages above do not explain still has a way in. Every wiki has one; on a small project it is a short page;
- `reference/limits.md` and `reference/functions.md`, which the tool writes from the code (`pages.md` §Limits and defaults, §Index of functions);
- `reference/sources.md` when the code follows any external source, following `pages.md` §Sources page, with every mention on the other pages and in the README linked to it or to the repository's own chapter;
- reference pages for what readers will look up while working: the public API or the command line, with a card for every capability (§Capability cards), the configuration, the data formats, each subsystem the primary path passes through, as far as the code has them;
- how-to pages for the changes the code invites: an extension point, a registry or a plugin interface suggests "Add a …";
- a tutorial only when one guided walk through the code would help a newcomer more than the pages above.

**The questions.** For each page people read, write down the questions it will answer before its outline (`pages.md`, first section): they become its sections, so two projects do not get the same page with other names in it. The list goes into the proposal.

**The pictures.** For the overview and for each core flow, decide what a newcomer cannot picture from words, and the form that shows it (`pages.md` §Pictures, tables and charts). The outline says where a picture goes; the project decides what it is. Look first for what the project can show of itself: a real input beside its output, a screen, a figure in its documents, a plot the program writes.

Before writing, decide where each fact lives (`pages.md`, "One home per fact, said once"). The README already holds the project's own tables and steps. Where a page would repeat one in full, either link to the README or propose moving the full table to the page and leaving the README the part a newcomer needs to start. Do the same for README sections a page will cover in full, such as a long debugging, configuration or architecture section: propose the short replacement (what a newcomer needs, and a link), so the reader is not given the same fact twice in different words.

Everything else the code would support is listed at the end of `index.md`, under "Not written yet", as one line per topic, so the plan is visible and nothing is dropped silently. The test for "enough": could a newcomer set up, run and debug the project, say what each part does, explain each core flow down to its methods and functions, and name the file and the function to open for a report about any other part, using only what is written? If not, write what is missing now. When the repository is larger than one wiki can explain well in one pass, explain the overview and the primary path, give every other module its row on the map, list the pages still worth writing as not written yet, and say in the report how to extend it.

## 3. Propose (approval gate)

Present, in this order:

1. One line: the stack and the files that show it.
2. A table of what will be written: `# | File | New or changed | Purpose`. It covers the wiki pages, `SCHEMA.md`, `index.md`, `log.md`, the copied tools, and the README. Under it, for each page people read, the questions it will answer, and the pictures the pages will carry, `Page | What it shows | Form`, so the user can add what is missing.
3. The exact README text to add or replace (see `readme.md`), the README content you will keep unchanged, and each proposed trim with the section's words before and after, so the user sees what a reader is spared.
4. The rules block from `templates/rules-block.md.tmpl`, with the file it goes in. Put it in `AGENTS.md`. Codex reads that file. Claude Code reads it only when neither the repository nor a folder above it holds a `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md` (the user's own `~/.claude/CLAUDE.md` does not count). When one of those exists and the repository's `CLAUDE.md` does not import `AGENTS.md`, also propose a one-line import: `@AGENTS.md` in the root `CLAUDE.md`, created if there is none, or `@../AGENTS.md` in `.claude/CLAUDE.md` where the repository uses that one. When the repository has no `AGENTS.md`, propose creating it with only this block.
5. The command blocks that will carry `<!-- check:run -->`, with exactly what each runs and what it installs and where. They run in a temporary clean checkout, so the user's working tree is not touched.
6. Optional extras, each numbered so it can be approved alone:
   - debug configurations for the editor the repository uses (`.vscode/launch.json` entries);
   - a CodeTour (`.tours/*.tour`, anchored with `pattern` rather than `line`);
   - a CI step that runs `wiki.py lint`, plus `lint --run` where the CI has the toolchain, so drift fails the build. Show the exact change to the CI file;
   - a `.gitignore` line for the built viewer, which holds absolute paths when editor links are on, so it is not meant to be committed.
7. Recommendations that would change code or configuration. Examples: a trace switch; a small sample input; a switch that keeps out-of-process code in one process for debugging; a one-line message when the entry point is started the wrong way (the wrong interpreter, a required service not running) that names the fix and the wiki page. These are listed for the user to request separately; this skill does not apply them.
8. The questions only the user can answer, each with what the page will say if it stays unanswered.

Then ask: apply all, apply some (by number), or stop, and write nothing until the user answers. When the message that invoked the skill already said yes ("build it, apply all"), show the proposal and go on: that yes covers items 2 to 5, and an optional extra only when it names it. With no yes and no way to get an answer (a non-interactive run), stop here; the proposal is the deliverable.

## 4. Write

Write only what was approved:

1. Copy the tools: `python <skill folder>/tools/wiki.py copy-tools <tools folder>`. It writes `tools.json`, which records the version and a hash of each file, so later copies can tell an older version from a local edit.
2. `SCHEMA.md` from `templates/SCHEMA.md.tmpl`. Fill in this repository's source layers, where captured evidence lives, the design documents pages must agree with, and the chosen folders in the commands.
3. The pages, following `pages.md`. Set `updated:` to today's date.
4. `python <skill folder>/tools/wiki.py limits --write` and `python <skill folder>/tools/wiki.py functions --write`.
5. `index.md` and `log.md` from their templates, every page listed in the index. The log's first entry is `build`.
6. The README edits, the rules block, and the approved extras.

Replace every `{{…}}` placeholder; lint warns about any that are left.

A build is long, and the runtime may summarise the conversation on the way. Keep the approved files in a task list or a scratch file, with what is written and which checks have passed; after a summary, read a page's section of `pages.md` again before writing it.

## 5. Verify, fix, repeat until clean

Run each check from the repository root and fix what it finds before the next one:

1. `python <skill folder>/tools/wiki_browser.py render`. A diagram that does not parse, or that it names as too wide, is fixed in the page (`pages.md` §Diagrams), never dropped. It writes a PNG of each picture and says where: open every one, as the reader will see it, and fix what you see there (`pages.md` §Pictures, tables and charts, the two checks). Exit code 3 means there is no browser or no Mermaid file: keep the Mermaid source in the page, and say so in the report.
2. `python <skill folder>/tools/wiki.py lint`. Fix every problem, and read every warning: fix it, or keep it with its reason on the page (`pages.md`, "A warning that stays"). Its last line counts the code files on pages, under map rows and on none. A map row that stands for many files hides them: give the files in it that hold logic their own rows.
3. `python <skill folder>/tools/wiki.py lint --run --strict --clean-env --capture <a temporary folder outside the repository>`. This is the proof that a reader can follow the pages without changing anything:
   - The approved command blocks run, README first, in one temporary clean checkout, with only system environment variables. A step that relies on something the page does not state, such as a variable set on your machine, an installed tool, or a file outside git, fails here.
   - Each block's output is saved. Run `python <skill folder>/tools/wiki.py fill --capture <that folder>`: it writes the captured output into every block marked `<!-- check:output fill -->` and turns the marker into `check:output`. Then review each filled block: shorten it to what the reader compares, check the values it replaced with `…`, and label it with the command and the date. Where a page shows output not marked for filling, put the real output under the command the same way, and mark it `check:output` wherever the reader will compare their own output with it, so the next lint fails if the program's output changes.
   - A server, `docker compose up` or watcher is started with `check:run background ready=<url or /log regex/>`, probed by the next blocks (a health URL, a request, a CLI call against it), and stopped with its page. A deployment step is verified the same way, as far as the machine allows: build the image, start it, request its health URL.
   - **Shared resources.** A clean checkout isolates files, not names. Before a block starts containers, creates volumes or databases, binds ports or writes to a service, check whether those names are fixed (a Compose `container_name`, a volume with `name:`, a fixed port, a database URL from the user's config). Check whether they could reach the user's own containers or data. If they could, do not run the block as written. Run it isolated (another project name, port and volume, given as a verification-only variant on the page), or ask the user, or skip it with that reason. A check must never touch the user's real data.
   - `--strict` fails on any command block that is neither run nor marked `check:skip reason="…"`. A skip says exactly what the step needs that a check cannot have, such as an API key, a phone or production credentials, and a safe stand-in is shown as a run block next to it (`pages.md` §Command blocks).
   - A failing block means the documentation is wrong or the step needs something it does not state. Fix the text, for example a missing prerequisite, an environment variable to set, or a per-OS form; never weaken, skip or unmark a block to make it pass.
   - A block whose tool is not installed on this machine (for example no Go toolchain) is reported as not verified here. Make sure the page names that prerequisite, and report the block as unverified.
4. `python <skill folder>/tools/wiki.py viewer`, then `python <skill folder>/tools/wiki_browser.py check-viewer <viewer file>`. The check needs Python Playwright; without it, say that the viewer was not opened. A formula it reports as not typesetting is fixed in the page (`formulas.md`).
5. **Read it as a newcomer.** Open the start page in the viewer, then each page from the sidebar. For each page people read, look at its first screen alone: does it answer the question that brings someone here, in their terms, and would you read on? Rewrite the opening of a page that starts with how the code is built. Then hold each page to the tests in `pages.md`, its own among them, and to "One home per fact, said once" and §Pictures, tables and charts. Then check what only a read-through finds:
   - Can you go from every standard, handbook or paper a page names, and from every step's method, to its source in one click, landing on its row or clause?
   - Pick three things a user could report from code no page explains: a screen, a command's message, a file the program writes. Does the map lead from each to the right file, in the user's words?
   - Someone who starts the entry point the obvious way (the default interpreter, nothing else running) gets some message. Is that message on `when-something-is-wrong.md`, with its fix?
   - Take each fact on the start page's list of surprises: does its link land on the sentence that explains it?
   - Does any function the break table names run in another process? If so, does its row say how to reach it?

   Fix what fails, and compare the word count the lint reports before and after this pass.
6. **Audit the claims.** A concrete claim is one a reader will act on: a command, a version, a default, a limit, a flag, a port, an environment variable, an exit code, an error message, a file location, a method or formula named on a how-it-works page, the behaviour of a request or a response. Each is taken from the line of code it comes from, or from a `check:run` block (with `check:output` where the page shows output), as you write it. One you can support neither way is removed, or labelled as unverified with what would verify it.

   An author reads what they meant to write, so the audit is another reader's. Give every page that makes claims about the code (the start page's surprises, the how-it-works pages, the symptoms, the capability cards, the tables of run-and-debug, the map's "not what it seems" table) to a fresh agent that has the code and did not see you write them. Ask it for what is wrong or imprecise, starting with the sentences that close a door (`pages.md`, Rules), and with what each diagram's source says. Fix what it finds on every page that says the same. Where the runtime has no subagents, go through those pages yourself, claim by claim, with the code open. Say in the log and in the report how many claims were checked and how many changed.

## 6. Report

Write it for a reader who saw none of the work, and briefly: the pages carry the detail, with the reason for each warning kept and each block skipped.

1. **What there is now**: where to start reading, the viewer path, and the topics left as not written yet.
2. **What needs the user**: open questions, recommendations not applied, and the map's "not what it seems" rows that look like faults in the code.
3. **What is not verified**: claims, command blocks and diagrams, each with what would verify it.
4. **The counts, in a line or two**: lint problems (should be none) and warnings kept or open; blocks run, checked against their output and skipped; claims the second reader checked and changed; code files on pages, under map rows and on none; words to read.
5. **How it stays current**: the rules block, `/code-map:wiki update` (or `$wiki update` in Codex), and `wiki.py lint` in CI if the user wants it.
