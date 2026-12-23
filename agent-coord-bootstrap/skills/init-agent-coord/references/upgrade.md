# Upgrading a project that already has coordination docs

`SKILL.md` sent you here because the project already has `AGENTS.md`, an alias file, or an `.agent_works/` folder. It and `templates/` sit one folder up from this file. A project this plugin set up earlier takes the same path: the upgrade brings its seeded text up to the current templates and leaves the project's own rules in place.

The goal is the layout `SKILL.md` describes, reached without losing anything the project wrote: every project rule, decision, and note is still there afterwards, in the place it belongs. The steps below are numbered because here the order protects the user's files: nothing is written until the whole inventory has been read and the user has approved a plan that shows where each piece goes.

Four limits hold throughout, each for the reason given:

- **Unique content is never deleted.** Anything inventoried with no obvious home goes to `.agent_works/upgrade_parking.md` and is flagged in the report. The only rules that leave are the ones the user's reply to the plan retires (the review list in step 4). The report names what was not searched, so the user can point the upgrade at anything it missed.
- **`README.md` is not modified.** It is the user's document for people, and carrying rules over doesn't need it changed. The report points the user at the `review-readme` skill.
- **Nothing is written before the user approves the plan in step 4.**
- **Nothing is written through a link.** If a target path is a symlink or pointer file, delete the link first and write a fresh regular file. Writing through a symlink changes the file it points at, which may be a merge source you still need.

Open your reply with a short inventory, one line per coordination doc found with its type, and go on to the plan without asking first: everything up to step 4 only reads, and the plan is the one place the user approves anything.

If the inventory shows nothing to change (the plugin's own text already matches today's templates, every alias is correct, `.gitignore` has the template lines that apply, nothing to move or park), there is no plan to approve: say so in one message that opens with the line `agent-coord-bootstrap: <project_name> is up to date`, name what you checked, and stop.

## 1. Note the git state

Run `git status`. Nothing here stops the planning; what you find becomes the first line of the plan, so the one approval covers it:

- **Dirty tree** → "Your working tree has uncommitted changes, so the upgrade's diff will mix with them — commit or stash first if you want it separate."
- **Not a git repo** → "This folder is not a git repository, so git can't undo the rewrite of your existing files."

## 2. Inventory and classify

Read each coordination doc found. If the project shows this plugin's layout (an `AGENTS.md` with the template's section headings, or an `.agent_works/` or `agent_works/` folder), also read `earlier-template-text.md` next to this file: the blocks earlier versions of the templates seeded and the current ones no longer contain. Also check these locations for coordination-like docs (don't crawl the whole repo): `docs/`, `.github/`, root `*.md` files, tool rule files (`.cursorrules`, `.windsurfrules`, `.cursor/rules/`, `.windsurf/`), and nested `AGENTS.md` / `CLAUDE.md` files from `git ls-files` (tracked files only; without git, the top two directory levels).

Understand the project as `SKILL.md` describes for a new setup (what the work is, how its result reaches its users, and the two questions there), because the answers decide what a `## This project` section says and whether these files travel with the product.

Classify every content block (a section, a rule list, a table) into one bucket:

1. **template text** — what this plugin wrote, not the project: a near-exact duplicate of what `templates/AGENTS.md.tmpl` or `templates/conventions.md.tmpl` says today (same rule, same scope, no project-specific detail); a block `earlier-template-text.md` lists (line breaks aside, word for word); or placeholder/example text an earlier version seeded (e.g. a `D-001 — example` entry, `_TBD_` fields). **When in doubt, use bucket 2.** The current template replaces it — the only case where existing text is not carried over. In the plan, blocks that only repeat today's template share one row giving their count. Blocks `earlier-template-text.md` matches share two rows that name each block by its opening words: the ones today's template words differently, and the ones it no longer has, which the user can ask to keep as their own rules. **Any other bucket-1 block is your judgment, so it gets its own row with its text quoted verbatim.**
2. **unique-preserve** — project-specific rules, decisions, status, domain knowledge, custom workflows, and a `## This project` section. These must appear in the migrated layout.
3. **conflict** — contradicts a template rule (e.g. "always work in the base environment"). Listed under the plan; the user's existing rule wins unless they say otherwise.

Today's template is applied whole, as in a new setup. A block of today's template that an earlier version also seeded and the project's file no longer has was removed by someone: the plan names those blocks by their opening words in one row, proposed as `add (template block)`, and the user can say which stay out.

Among the bucket-2 and bucket-3 rules, mark the ones worth the user's second look. A migration is where an old caution gets carried forward for good, so show these instead of carrying them silently:

- **subject gone** — the rule names a file, script, tool, branch, or doc the project no longer has. Search for it (tracked files, manifests, configs) and keep the search as the evidence.
- **no reason** — an absolute rule ("never X", "always Y") with no reason in the text around it.
- **disagrees with another rule** — two of the project's rules decide the same point differently, in one file or across files. Quote both; an agent that loads both can follow either.

A marked rule is still migrated as written; the mark only puts it on the review list. Rules about secrets, data loss, or destructive and outward-facing actions are not marked.

Special cases:

- **`AGENTS.md` is a symlink or pointer** (e.g. to a content-bearing `CLAUDE.md`) → inventory the target; in step 5 the link is deleted before the new `AGENTS.md` is written.
- **`CLAUDE.md` / `GEMINI.md` / `AGENT.md` is a real file with content** → its unique content merges into `AGENTS.md`; the file then becomes an alias.
- **An alias already points correctly at `AGENTS.md`** (a symlink, an `@AGENTS.md` line, or `.claude/CLAUDE.md` importing `@../AGENTS.md`) → leave it; note "already correct". A file holding only the bare word `AGENTS.md` is a symlink that git checked out as text and loads nothing → convert to alias.
- **Legacy `agent_works/` (no dot)** → contents move to `.agent_works/`; the old directory is removed once every file is moved or parked.
- **Docs from earlier versions of this plugin:** `handoff/current_handoff.md` moves to `.agent_works/handoff.md`. `plans.md` and `coordination/work_queue.md` are no longer part of the layout: their open items (active plan steps, open tickets) merge into the handoff's next steps, settled choices into `decisions.md`, and anything else is parked. Text `earlier-template-text.md` lists is bucket 1, not a conflict, even where it disagrees with today's template. A version the project edited is the project's own rule. Rules and protocol steps that only work with a doc this upgrade retires (claiming tickets in the work queue, trimming `plans.md`, budgets for those files, replacing `current_handoff.md` every session) retire with that doc, wherever they sit: bucket 1.
- **Legacy `.agent/skills/`** (Codex never scans it) → each skill moves to `.agents/skills/`; the old directory is removed once it holds nothing but a `.gitkeep`.
- **Working files in `.agent_works/`**: any file or folder there that the template's §2 doesn't route there (a task's audit notes, a skill's reports, screenshots, transcripts, run outputs). Search the tracked files outside `.agent_works/` for its path, one row per top-level entry:
  - referenced from code, tests, configs, or `README.md` → `keep (untouched)`, and list each reference in the report. Moving it changes project files, which is the user's call;
  - holding something a later session needs (an unfixed finding, a settled choice, a pending user decision) → `merge into` the handoff or `decisions.md` (the sentence it needs, not the file), then `move`;
  - otherwise → `move` to `.local/agent_works-archive/<same path>`. Nothing is deleted; the user clears the archive.
- **Style-guide, debug-notes, communication-guideline content** (elaboration, not binding rules) → `.agent_works/conventions.md`.
- **Tool settings** (`.claude/settings*.json`, `.codex/`, `.gemini/settings.json`) → not touched and not inventoried; they belong to the user.

## 3. Settings

The settings of a new setup (`SKILL.md`, "Settings"), inferred from the inventory and the user's words: `project_name` from existing docs, else the manifest or directory name; `runtime_targets` from the aliases and tool folders present (plus `codex`, which needs nothing written); `alias_style` `pointer`. Every target gets its alias created or verified in step 5. Show them, with their sources, at the top of the plan — one approval covers both.

## 4. The plan, and the user's approval

Present the plan as a table, one action per row; the table below shows the shape, and its rows are made up. Actions: `merge into`, `move`, `create`, `convert to alias`, `verify (already correct)`, `park`, `drop (duplicate of template §X)`, `drop (earlier template text)`, `add (template block)`, `leave out (the user's choice)`, `append`, `write`, `keep (untouched)`.

```text
| # | Source | Action | Destination |
|---|--------|--------|-------------|
| 1 | CLAUDE.md §"Project rules" (7 unique rules) | merge into | AGENTS.md §1 Hard Rules |
| 2 | CLAUDE.md (file itself, after merge) | convert to alias | pointer → AGENTS.md |
| 3 | CLAUDE.md §"never commit secrets" — quoted: "Never commit secrets or .env files" | drop (duplicate of template §1.1) | — |
| 4 | agent_works/notes.md §"2026-06-01 SQLite" (legacy dir) | merge into | .agent_works/decisions.md |
| 5 | (template) | create | .agent_works/conventions.md |
| 6 | GEMINI.md (new runtime target) | create | pointer → AGENTS.md |
| 7 | gitignore.tmpl lines (.local/, ...) | append | .gitignore |
| 8 | docs/architecture.md (project doc, not coordination) | keep (untouched) | — |
| 9 | CLAUDE.md §"deployment checklist" (no obvious home) | park | .agent_works/upgrade_parking.md |
```

The plan includes: the rows for the plugin's own text as step 2 describes them; one row per alias (created, converted, or verified); a create row for `.agent_works/conventions.md` if missing and for each `.agent_works/` doc that receives migrated content (never an empty one); one row per working-file entry in `.agent_works/`; and the exact `.gitignore` lines to append. If the project has no `## This project` section and the two questions in `SKILL.md` turn up something for one, propose it, with its text shown. If a file this upgrade creates would travel with the product, the plan handles it as `SKILL.md` describes under "What to write".

Above the table, put the step-1 line if there is one. Below it, list every conflict from step 2 with a recommendation, then the review list if any rule was marked: one numbered line per rule, quoted, with why it is listed (the search that found nothing, "states no reason", or the rule it disagrees with) and a suggestion — retire it, or give its reason or scope so it can be written with one. These rules are the project's own, and the table's rows carry them over, so approving the plan keeps each one as written. A suggestion here is not part of what an approval adopts: a rule is retired or reworded only when the reply says so for that rule or for the list. Say this under the list, so the user knows what a plain "approved" does.

Then ask the user to approve, amend, or pause. Only a reply to this plan approves it. Nothing is written until then.

## 5. Carry it out

In this order:

1. If `AGENTS.md` is a symlink or pointer, delete the link — its target is already inventoried.
2. Build the new `AGENTS.md` as a fresh regular file from `templates/AGENTS.md.tmpl`, word for word, less any block the user's reply to the plan leaves out. A `## This project` section stays where it is, at the top, as the project wrote it or as the plan proposed it; without one, the heading and its placeholder are removed. Fold every unique-preserve block into the section it matches, in its own words: a rule the source states as absolute, or that guards secrets, data, or an irreversible action, into §1 Hard Rules; a rule about how code is written into §5 Code Conventions; other project rules into §4 Working Principles; elaboration into `.agent_works/conventions.md`; domain terms into a Glossary section at the end of the file. A rule the user retired from the review list is left out; one they gave a reason or scope for is written with it. Earlier template text the user asked to keep is folded in as a project rule.
3. Create, move, and merge the `.agent_works/` files per the approved plan. Existing content fills the role a new doc would have (an existing handoff becomes `handoff.md`, not the other way round).
4. Write `.agent_works/upgrade_parking.md` if anything was parked: one section per block, with a one-line note on where it came from.
5. For every alias row: already correct → leave it; real file with content (merged in 2), or a bare-word `AGENTS.md` file → delete it, then create the alias as `SKILL.md` describes under "Write"; missing → create it the same way.
6. Append the approved `.gitignore` lines — only to a regular file; if it is a symlink or pointer, flag and ask.
7. Remove legacy directories (`agent_works/`, `.agent/skills/`) only if now empty.

## 6. Check and report

Read back the text that came from the templates, as in a new setup: no `{{…}}` placeholder left, and no path that points at this machine. The same kind of path in migrated or parked content is the project's own: leave it, and list it in the report as a warning that suggests a repo-relative path or a `(local-env)` tag.

The report is how the user catches what the upgrade missed, so it is complete even where your tool's habits favour a short final message. Open it with the line `agent-coord-bootstrap: upgraded <project_name>`. Its form after that is yours to fit to this project. It covers:

- what moved where: one line per executed plan row;
- the plugin's own text that was replaced, dropped, added, or left out, as the plan listed it;
- what was left untouched;
- what was parked in `.agent_works/upgrade_parking.md`, and how many blocks;
- working files left in `.agent_works/` because project files reference them, each with its references;
- path warnings from the project's own content;
- what you did not search (locations outside the step-2 list, such as untracked or deeply nested directories, build configs, Makefiles, CI beyond `.github/`), so the user can point you at anything there worth migrating;
- each conflict and how it was settled, and each rule on the review list and what became of it;
- the size of `AGENTS.md` in lines and KiB. Over 200 lines, add that Claude Code's docs give 200 lines as the size past which a rule file is followed less reliably, and that the review list is where to start trimming. If the `AGENTS.md` files from the repo root down to this folder total over 32 KiB, add that Codex stops loading instruction files at 32 KiB unless its `project_doc_max_bytes` setting was raised, so the end of this file may not reach it;
- what is left for the user to do, as it applies here: review the parking file and re-home or delete each block; read the merged `AGENTS.md` once end to end; `README.md` was not touched, and this plugin's `review-readme` skill checks it; clear `.local/agent_works-archive/` if working files were moved there, and move any kept working file next to the code that uses it;
- that the project's own rules were carried over, not judged. To check them against the model the user works with now: `/doctor prompt-audit` in Claude Code, or, if the prompt-audit plugin is installed (it comes from the same marketplace as this one and also runs in Codex), its audit-prompt skill on `AGENTS.md`. With neither, they can ask their agent to review `AGENTS.md` for rules written for earlier models, rules about things the project no longer has, and rules that disagree with each other. Each of these proposes; the user decides.

A point with nothing to say for this project is left out, except three: what was parked, what was not searched, and the conflicts. Say "none" for those, since a missing line would read as not checked.

The upgrade ends with the report.
