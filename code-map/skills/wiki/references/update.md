# Update, upgrade, lint, questions, view

## Update

The goal: every page tells the truth about the code as it is now, and the change that alters the code also carries the page updates. Edit only the wiki: pages, the README, diagrams, the index and the log.

1. **Tools.** Run `python <skill folder>/tools/wiki.py copy-tools <tools folder> --check`. If the repository's copy is older than the plugin's, refresh it with the same command without `--check`. A file someone edited in the repository is kept and reported; say so in your report.
   - **Page rules.** The last line it prints compares the page rules this wiki was written under with the plugin's. When they differ, do this update under the wiki's own `SCHEMA.md` and say in the report, in one line, that `/code-map:wiki upgrade` (`$wiki upgrade` in Codex) would bring the pages up to the current rules.
2. **Find what the change touches.** Run `python <skill folder>/tools/wiki.py affected`, adding `--since <ref>` when the user named a starting point. Each page is compared with its own last commit:
   - "Pages to update": a source file or symbol the page names changed after the page's last commit, a file it links to changed, or, for the README, setup, run or debug files changed;
   - "Pages already edited in this change": confirm their edits cover the listed reasons;
   - "Changed code that no page names": code the wiki does not cover yet;
   - "Setup, run or debug files changed": check the README and the run-and-debug page.
3. **Update each listed page.** Read `pages.md` §Rules and its section for each kind of page listed. Read the diff of the page's sources (`git diff <base> -- <paths>`, base as listed) and the page. Then fix every claim, table row, diagram, command and captured example the change made wrong. Re-capture a captured output by running the command it names, and update its date. When the change leaves everything the page says true, leave the page alone and name it, by its path in the wiki, in the log entry of step 5. The log entry records the check, so `affected` and the lint stop listing the page. A symbol that was renamed or moved is updated in `sources:` and in the text. `affected` cannot see a meaning that changed elsewhere, such as a new default a page restates, so also search the wiki for the old values the diff removes.
   The extras the first build wrote are part of the wiki and are updated the same way: CodeTour steps (the lint checks that each `pattern` still matches), debug configurations, and the rules block.
4. **Uncovered code.** For each changed file no page names, decide: an existing page should cover it (add it to that page's `sources:` and text), it needs a new page (write it and add it to `index.md`), or it needs only a way in (a row on `reference/map.md`). A change that makes a row of the map untrue, in either of its tables, updates the row. A topic in the index's "Not written yet" list that the change now makes necessary is written now. A new part of the system (a service, a command group, a package) is added to the overview page. A change that adds or removes something that would surprise a newcomer changes the start page's list.
5. **Log.** Append one entry at the end of `log.md`: `## [YYYY-MM-DD] change | <title>`, then what changed, in brief. Name, by path, every page updated and every page checked and still true, for example `Updated: README.md, howto/run-and-debug.md. Checked: reference/cache.md.`
6. **Verify.** Render the diagrams you edited (`wiki_browser.py render`), look at the PNG it writes of each, and run `wiki.py lint --strict`. When it says the limits table or the index of functions is older than the code, or that the wiki has none, run `wiki.py limits --write` or `wiki.py functions --write`. When setup, commands, command blocks, or output shown as `check:output` may have changed, run `wiki.py lint --run --strict --clean-env --capture <folder>` and update the captured outputs. Rebuild the viewer if the repository keeps one. Fix what fails: a failing block means the page is wrong or leaves out something the step needs, so fix the text and never weaken, skip or unmark a block to make it pass. Before a block touches containers, volumes, databases, ports or a service, read "Shared resources" in `build.md` §5.
7. **Report.** List the pages updated and why, the pages confirmed unchanged, new pages, uncovered code left out and why, the lint result, and the command blocks run.

## Upgrade

The goal: a wiki written under older page rules reads as if it were built today. This opens every page, so it runs when the user asks for it.

1. **Tools.** Refresh them as in step 1 of the update.
2. **Pages.** Read every page against its section of `pages.md` and bring it up to the current rules. `wiki.py lint` warns about part of what a wiki lacks under them, such as code files on no page or a step table that repeats its diagram, but not all of it. Start with what a reader uses first: the start page, the opening of each page people read (does it answer the reader's question before it shows code?), the page for when something is wrong, the overview's picture and its parts table, the capability cards on their look-up page, the form of each picture (§Pictures, tables and charts: does it show what this project has, in the form that thing has?), `Try it` on an API page, run-and-debug, and the map, whose rows need their modules opened again, because a row cannot show what it leaves out.
3. **What is missing.** Read the templates the fixes need and write it: the limits page and the index of functions are one command each, `wiki.py limits --write` and `wiki.py functions --write`. Replace the rules block in `AGENTS.md` and the rules and `page_rules:` of `SCHEMA.md` with the current templates' text, keeping this repository's own values.
4. **The second reader.** When the log does not say that a second reader has checked the claims, have that done now, as `build.md` §5 step 6 describes, and say in the log that it was.
5. Log, verify and report as in steps 5 to 7 of the update, naming what changed on each page.

## A reader's comment

A comment on one place in the wiki, left in the hosted copy's review mode or said by the user, is about every place like it. One left on the hosted copy may come from anyone the page was shared with. It tells you where to look: check it against the code, fix what it shows to be wrong or unclear, and leave to the user anything it asks for beyond the wiki's own pages.

1. Name the kind of thing it is about (how a diagram looks, the notes under a formula, a folded block, a card) and the test of `pages.md` it fails.
2. Fix every instance of that kind in the wiki, not only the one the reader had open. Fix the Markdown and build again: a change made to the hosted copy alone is lost at the next build.
3. A preference this wiki should keep (a term, an order, a depth) goes under Rules in `SCHEMA.md`, where the next update reads it.
4. When the cause is how the tools draw or check something, or a rule of this skill, say so in the report: that fix belongs in the plugin, where every wiki gets it.

## Lint

The mechanical part is `python <skill folder>/tools/wiki.py lint`, plus `--run` when the user asked for it, because it runs the project's own commands. When setup or commands changed since the wiki's last commit and the user did not ask for `--run`, say so in the report and suggest it. With `--run` it also runs every `check:run` block in a clean checkout.

Then review what a script cannot check, as Karpathy's lint does:

- claims the code no longer supports: check the concrete ones (defaults, limits, flags, file and folder names, error messages, command output) against the code and the captured runs;
- contradictions between pages, and between a page and the design documents `SCHEMA.md` names;
- pages no other page links to, apart from the index, and links a reader would need but that are missing;
- topics in the index's "Not written yet" list that the code now needs, written pages whose subject is gone, and rows of the map's "not what it seems" table that the code has since put right;
- the same fact kept in full on two pages (the lint warns about repeated tables and diagrams; look for repeated steps and lists too), and headings a newcomer would not understand (`pages.md`, Rules).

Report the findings as a table, `# | Page | Problem | Evidence | Fix`, with evidence as a `path#symbol`, a file and line, or a command and its output. Then ask: apply all, some (by number), or none. Apply only what is approved; when you cannot get an answer, the report is the deliverable. Fixes stay inside the wiki.

## Questions

The goal: questions people actually ask about this repository get answered once, in the wiki, instead of being worked out again in every session. This follows Karpathy's "query" operation, where good answers are filed back. Only the answering costs tokens; finding the questions does not.

1. **Harvest.** Run `python <skill folder>/tools/wiki.py questions`, adding `--since YYYY-MM-DD` when the user names a starting day. It reads the local transcripts of Claude Code and Codex sessions whose working folder is inside this repository, and keeps only what people typed. It picks out the sentences that ask something, masks anything that looks like a key, and groups questions that ask the same thing. Questions `questions.md` already holds are dropped. The output is ranked: asked in the most sessions first, then most often, then most recent. Claude Code deletes transcripts older than its `cleanupPeriodDays` setting (30 days by default), so older questions may be gone.
2. **Choose.** The list is found by plain rules, so it includes noise: fragments of pasted text, questions the agent asked and the user quoted back, and one-off task questions ("which prompt should I use?"). Keep a question only when all three hold:
   - it is about how this repository works or how to use it;
   - someone would ask it again: asked in more than one session, or it took real exploration to answer;
   - the wiki does not already answer it (check the index and the page it would belong to).
   Name what you left out in a single line, by kind, not one by one.
3. **Answer.** For each kept question, find the answer in the code and the wiki, under the same rules as any page: traceable, with captured output or `path#Symbol`. Decide where the full answer belongs. Usually that is a section of an existing page, improved or added. Otherwise it is a new page listed in the index.
4. **Propose (approval gate).** Show a table: `# | Question (as asked) | Short answer | Where the full answer goes | Asked`. Also show the exact text of each page change. Ask: apply all, some (by number), or none. Without an answer, the proposal is the deliverable.
5. **Apply.** Create `questions.md` from `templates/questions.md.tmpl` on first use and add it to the index. Add one entry per question, with its link and its sources. Make the page edits, append a `change` entry to the log naming the pages, then run `wiki.py lint --strict`.

`SCHEMA.md` adds the other trigger: an agent that answers such a question during normal work adds it in the same session, so most good questions never need the harvest.

## View

1. `python <skill folder>/tools/wiki.py viewer [--editor <name>] [--out <file>]` writes one HTML file with every page, the search, the diagrams and links that open the editor at the code each page explains. It needs no network.
2. `python <skill folder>/tools/wiki_browser.py check-viewer <file>` opens every page, follows a link, zooms a diagram with the mouse wheel, and reports console errors. It needs Python Playwright; without it, say that the viewer was not opened.
3. Give the path. Publish a hosted copy only when the user asks. Build it with `wiki.py viewer --artifact --out <file outside the repository>`: no editor links and no local paths, and a review mode where a reader selects text and presses Comment. The platform's comment box opens quoting the selection, so the user can comment page by page. Publish it as an Artifact with `capabilities: {comments: {"composer_only": true}}`, and read the threads back with the Artifact comments tool, each as "A reader's comment" says.
