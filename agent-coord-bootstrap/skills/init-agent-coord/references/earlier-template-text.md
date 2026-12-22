# Text earlier versions of this plugin seeded

<!-- Built by scripts/build-earlier-template-text.py from the git history of
     the templates. Do not edit by hand: change a template and rebuild. -->

Each line below is a block that a released `AGENTS.md` or
`.agent_works/conventions.md` template once contained and the current
template no longer does: the wording was replaced, or the block was
dropped. `{{project_name}}` stands for the project's name. The version
is the last one that seeded the block.

A block in a project's file that matches one of these word for word
(line breaks and list markers aside) was written by this plugin, not
by the project. A block that differs in any other way is the project's
own.

## AGENTS.md

- (0.5.0) Canonical agent-routing doc. `CLAUDE.md`, `GEMINI.md`, and `AGENT.md` are aliases that resolve here. Edit this file; the aliases follow.
- (0.3.0) **Secrets stay out of git.** Never commit `.env`, `credentials.json`, API keys, or any file matching `*secret*`. If you spot one already committed, stop and ask before touching anything else.
- (0.5.2) **Destructive git ops require explicit instruction.** Never run `git reset --hard`, `git push --force`, `git branch -D`, or `git clean -f` unless the user named the command in this session.
- (0.1.0) **Paths in agent-authored docs are relative.** No drive letters (`D:\`), no `~`, no absolute `/Users/` or `/home/`. Use repo-relative paths or `${PROJECT_ROOT}` indirection.
- (0.1.0) **Durable agent state lives in `agent_works/`.** Ephemeral scratch goes to `.local/` (gitignored). Never put durable state in `.local/`, never put session scratch in `agent_works/`.
- (0.3.0) **Stop and ask when blocked** by permissions, missing credentials, or a heavy setup step. Do not invent product decisions silently.
- (0.1.0) | Architectural decision (append-only) | `agent_works/decisions.md` |
- (0.1.0) | Multi-step plan | `agent_works/plans.md` |
- (0.1.0) | Requirements / scope / north star | `agent_works/project_requirements.md` |
- (0.1.0) | Handoff to next session (replace each session) | `agent_works/handoff/current_handoff.md` |
- (0.1.0) | Work tickets | `agent_works/coordination/work_queue.md` |
- (0.6.0) | Ephemeral scratch | `.local/<topic>/` |
- (0.3.0) | User-facing onboarding | `README.md` |
- (0.5.2) | Permission tweaks (Claude Code) | `.claude/settings.local.json` |
- (0.5.2) **Source-of-truth priority** (top wins on conflict): `AGENTS.md` → `project_requirements.md` → `decisions.md` → `plans.md` → `current_handoff.md` → `README.md`.
- (0.1.0) Read `agent_works/handoff/current_handoff.md` — that's the active state. If it says "fresh", you're at the beginning.
- (0.1.0) Skim `agent_works/coordination/work_queue.md` for open tickets.
- (0.1.0) Only load `decisions.md` / `plans.md` if the task needs them.
- (0.3.0) Restate the goal in practical engineering terms before large changes.
- (0.3.0) Propose structure before generating big code outputs.
- (0.3.0) Keep diffs reviewable. Small, deliberate edits beat sweeping rewrites.
- (0.1.0) Update `current_handoff.md` with: what landed, what's next, open questions. Replace the file entirely — it's not append-only.
- (0.3.0) Mark closed tickets in `work_queue.md` as one-line entries.
- (0.3.0) Append any settled architecture choices to `decisions.md` (ADR shape: date, context, decision, consequences).
- (0.5.2) | File | Soft max | Note |
- (0.1.0) | `AGENTS.md` (this file) | ~150 lines | Routing + rules only. No specs. |
- (0.3.0) | `current_handoff.md` | ~80 lines | Replace each session. |
- (0.3.0) | `project_requirements.md` | ~stable | North star; rarely grows. |
- (0.1.0) | `decisions.md` | ~300 lines | Append-only; archive to appendix when full. |
- (0.3.0) | `plans.md` | ~400 lines | Trim landed milestones to a `## Done` subsection. |
- (0.3.0) | `work_queue.md` | ~100 lines | Closed tickets collapse to a one-line index. |
- (0.3.0) When a file hits its budget, prune or archive — do not just keep appending. Doc rot kills onboarding.
- (0.1.0) **First principles, Occam's Razor.** Quickest meaningful demo first; deepen later.
- (0.1.0) **Real calls, not mocks** for the core verification path. Mocks are fine for unit boundaries.
- (0.1.0) **Ask before**: major upgrades, migrations, autonomy/policy changes, schema-breaking refactors.
- (0.1.0) **Check `decisions.md`** before changing settled architecture. If evidence supports a revisit, propose it; don't unilaterally flip.
- (0.3.0) Permissions live in `.claude/settings.local.json`. Edit there, not here. Add to the `allow` list as friction surfaces.
- (0.3.0) Custom skills under `.claude/skills/`. The plugin marketplace handles installed plugins separately.
- (0.1.0) Skills under `.agent/skills/`. Plugin manifests use `${PLUGIN_ROOT}` (with `${CLAUDE_PLUGIN_ROOT}` as legacy alias).
- (0.3.0) They each read their own file (`GEMINI.md`, `AGENT.md`, `.cursorrules`, `.windsurfrules`). All resolve to **this** doc via symlink or one-line pointer. Edit `AGENTS.md` and every runtime sees the change.
- (0.3.0) `CLAUDE.md`, `GEMINI.md`, `AGENT.md` (if present in repo root) are either:
- (0.3.0) **Symlinks** with the relative target `AGENTS.md` (same directory), or
- (0.1.0) **One-line pointer files** containing the literal text `AGENTS.md` followed by a newline.
- (0.1.0) Both forms are valid. Agents reading their own runtime file should resolve the pointer and load `AGENTS.md`. **Never duplicate content across the alias files** — that's the failure mode this pattern exists to prevent.
- (0.3.0) | Product / scope shift | `project_requirements.md` |
- (0.3.0) | Architecture decision | `decisions.md` (append) |
- (0.3.0) | Session handoff | `handoff/current_handoff.md` (replace) |
- (0.3.0) | Task completion | `coordination/work_queue.md` (one line; detail in commit) |
- (0.3.0) | Plan delta | `plans.md` (mark landed; demote to done) |
- (0.3.0) | User-facing setup | `README.md` |
- (0.3.0) Update docs **in the same commit** as the change. A change without a doc update rots within two sessions.
- (0.7.2) _Project-specific terms go here as they appear. Empty on first init._
- (0.3.0) **Durable agent state lives in `.agent_works/`.** Ephemeral scratch goes to `.local/` (gitignored). Never put durable state in `.local/`; never put session scratch in `.agent_works/`. The dot-prefix on `.agent_works/` signals "this is meta, not code" — IDE file trees hide it by default, but it is committed to git.
- (0.1.0) **Describe the system as it is today.** Never write "previously", "no longer", "now uses", or "is still" in docs — that is version-history rot; the next reader has no way to date the claim. Git history is the archive.
- (0.3.0) | Architectural decision (append-only) | `.agent_works/decisions.md` |
- (0.3.0) | Multi-step plan | `.agent_works/plans.md` |
- (0.5.0) | Requirements / scope / north star | `.agent_works/project_requirements.md` |
- (0.3.0) | Handoff to next session (replace each session) | `.agent_works/handoff/current_handoff.md` |
- (0.3.0) | Work tickets | `.agent_works/coordination/work_queue.md` |
- (0.3.0) Read `.agent_works/handoff/current_handoff.md` — that is the active state. If it says "fresh", you are at the beginning.
- (0.3.0) Skim `.agent_works/coordination/work_queue.md` for open tickets.
- (0.3.0) **Progressive disclosure.** Only load `decisions.md` / `plans.md` / `project_requirements.md` if the task needs them. Pre-loading the whole tree on every session wastes context.
- (0.3.0) Replace `current_handoff.md` with active state only — it is a snapshot, not a journal. Git history is the archive.
- (0.3.0) | `decisions.md` | ~300 lines | Append-only; archive when full. |
- (0.3.0) **Code replaces status, not requirements.** When a feature lands, mark it done in `work_queue.md` / `plans.md`. `project_requirements.md` stays as the finish line; do not rewrite it to reflect implementation.
- (0.3.0) **Incremental.** Smallest useful next step. Quickest meaningful demo first; deepen later.
- (0.3.0) **MVP-first.** Advanced capabilities (multi-agent loops, critic passes, image-gen, eval systems) are future upgrades, not first-demo dependencies.
- (0.3.0) **Discussion before large code generation.** Clarity beats volume. Propose structure, agree on shape, then write.
- (0.3.0) **Dependency discipline.** Justify each new dependency. Prefer hosted APIs over local model weights for AI work; local weights go in `models/` (gitignored) with a download script and README setup.
- (0.3.0) **Don't tightly couple future modules.** Preserve extension points. Anything that smells like a framework should be optional.
- (0.3.0) **Real calls for core verification.** Mocks are fine at unit boundaries; the integration path must hit the actual service at least once before claiming done.
- (0.3.0) **First principles, Occam's Razor.** When two designs work, ship the simpler one.
- (0.3.0) **Check `decisions.md`** before changing settled architecture. If evidence supports a revisit, propose it; do not unilaterally flip.
- (0.3.0) **Default to no comments.** Add a comment only when the *why* is non-obvious (a workaround, a hidden constraint, surprising behavior). Well-named identifiers explain the *what*.
- (0.3.0) **No error handling for impossible scenarios.** Validate at system boundaries (user input, external APIs); trust framework guarantees inside. Do not catch exceptions you cannot act on.
- (0.3.0) **No features beyond what the task requires.** A bug fix does not need surrounding cleanup. A one-shot operation does not need a helper. No half-finished implementations.
- (0.3.0) **No backwards-compat shims for unreleased code.** If a name changes, rename it. Do not re-export the old name "just in case".
- (0.3.0) Both forms are valid. Agents reading their own runtime file should resolve the pointer and load `AGENTS.md`. **Never duplicate content across the alias files** — that is the failure mode this pattern exists to prevent.
- (0.3.0) **Describe the system as it is today** — in user-facing docs especially. In `README.md`, `AGENTS.md`, and anything else humans or agents read to onboard, never write "previously", "no longer", "now uses", or "is still" — that is version-history rot, and the next reader has no way to date the claim. Git history is the archive. (Internal session state like `current_handoff.md` can still narrate recent transitions when useful.)
- (0.3.0) **Never delete cross-agent pointer files** — `CLAUDE.md`, `GEMINI.md`, `AGENT.md`, or any symlink / one-line pointer resolving to `AGENTS.md` — unless the user explicitly asks. They are the entry points other agents use; removing one silently breaks that runtime's onboarding.
- (0.3.0) **Environment isolation.** Never install packages or run verifications in the base / global environment. Use a project-dedicated env (`.venv`, conda env from `environment.yaml`, project-local `node_modules`, etc.) — whatever the language uses. On Windows, avoid the `C:` drive for large deps and model weights to prevent disk pressure.
- (0.3.0) **Debuggability is part of done.** When you add a new entry point (CLI, server, test target, frontend page), wire its `.vscode/launch.json` (or your IDE's equivalent) at the same time — so the next debugger does not have to reverse-engineer it.
- (0.3.0) **Debug addresses live in `README.md`, not in agent memory.** Before launching a debugger or hitting an endpoint, check the project README for the canonical host, port, and env vars. If they are not there, add them — do not guess and do not hardcode.
- (0.3.0) **Frontend file-system access during debug.** When local-file access is needed (test fixtures, simulated uploads), expand `vite.config.*` `server.fs.allow` (or the equivalent) temporarily and drive uploads from JS in-page — native file dialogs break headless / DevTools-driven debugging. Revoke the expanded allow-list when the debug session ends.
- (0.3.0) **`README.md` vs `AGENTS.md`.** `README.md` is the human's entry point: quickstart, install, run, debug addresses + ports, deploy steps — optimize for clone-and-run-in-5-minutes. `AGENTS.md` (this file) is the agent's entry point: routing, hard rules, working principles. Same project, two audiences, no content overlap. For README style inspiration, see <https://github.com/matiassingers/awesome-readme>.
- (0.3.0) The user does not carry your full context or remember every prior decision the way you do. Speak accordingly.
- (0.3.0) **No bare codenames or internal IDs.** Never cite `D-073`, `TP-082`, `Phase H`, `Milestone G`, `v5_rerank`, or any module shorthand without a one-line description of what it refers to. "Per D-073 we capped X" → "Per D-073 (the 2026-04 retry-budget cap) we capped X". The user does not have the decision log memorized; opaque codes force a lookup before they can engage.
- (0.3.0) **Explain technology and acronyms on first use.** Spell out before short-forming. "We switched to RPC" → "We switched the inter-process call layer to RPC (HTTP+JSON over a local socket)"; the short form is fine after the explanation.
- (0.3.0) **Concrete over abstract.** "performance is better" leaves the user guessing. Show the difference — "p50 dropped from 240ms to 90ms on the smoke task". A specific number, file path, or diff beats a general adjective every time.
- (0.3.0) **Annotate code snippets.** When pasting code, add an inline comment on any variable or field whose meaning is not self-evident inside the snippet. The user reads without your full file context — what is obvious to you may be opaque to them. Do not make them grep.
- (0.3.0) **Plain speech over jargon.** A status update should read like a sentence said aloud, not a Slack-of-acronyms. If you would have to look up the meaning in six months, rewrite it now.
- (0.3.0) **Paths in agent-authored docs are relative.** No drive-letter prefixes (a letter plus colon), no tilde home shortcuts, no absolute user-home directories. Use repo-relative paths or `${PROJECT_ROOT}` indirection.
- (0.3.0) _If `plans.md` / `project_requirements.md` are absent (minimal layout), create them from this routing table on first need._
- (0.3.0) | `AGENTS.md` (this file) | ~250 lines | Routing + rules only. No specs. |
- (0.3.0) Skills under `.agent/skills/`.
- (0.3.0) **One-line pointer files** containing the literal text `@AGENTS.md` followed by a newline (the `@` prefix is the import syntax Claude Code and Gemini CLI resolve mechanically; a legacy bare `AGENTS.md` line is also treated as a pointer).
- (0.3.0) **Project-internal references use relative paths.** Anything that points inside this repo: no drive-letter prefixes (a letter plus colon), no tilde home shortcuts, no absolute user-home directories — use repo-relative paths or `${PROJECT_ROOT}` indirection, so the docs survive a clone to any machine. Absolute paths ARE allowed when the reference is genuinely environment-bound (another local repo, a system service, a tool install location) — but mark the line with a `(local-env)` tag so readers know it will not travel.
- (0.5.2) **Secrets stay out of git.** Never commit `.env`, `credentials.json`, API keys, or any file matching `*secret*`. If one is already committed, stop and ask before touching anything else.
- (0.5.2) **No version control, no edits.** If the tree is not under git, `git init` + a baseline commit before the first change.
- (0.4.0) **Check before deleting or renaming anything public-facing** — a file, public symbol, shim, or re-export. Search `README*`, `docs/`, and configs for it first; if it is mentioned, config-reachable, or possibly consumed outside this repo: keep it, flag it, and ask.
- (0.5.2) **Durable agent state lives in `.agent_works/`** (committed). Ephemeral scratch goes to `.local/` (gitignored). Never swap them.
- (0.5.2) **Describe the system as it is today** in onboarding docs. No "previously" / "no longer" / "now uses" — git history is the archive. (Session state like `current_handoff.md` may narrate transitions.)
- (0.7.2) **Stop and ask when blocked** by permissions, credentials, or a heavy setup step. Do not invent product decisions silently.
- (0.7.2) **Environment isolation.** Never install or verify in the base / global environment — use the project-dedicated env (`.venv`, local `node_modules`, etc.).
- (0.5.2) | Multi-step plan / plan delta | `.agent_works/plans.md` (landed work moves to `## Done`) |
- (0.5.2) | Session handoff (replace each session) | `.agent_works/handoff/current_handoff.md` |
- (0.5.2) | Work tickets / task completion | `.agent_works/coordination/work_queue.md` (one line; detail in commit) |
- (0.5.2) | Onboarding, features, verify commands | `README.md` |
- (0.4.1) Update docs in the same commit as the change they describe. If `plans.md` / `project_requirements.md` are absent (minimal layout), create them from this table on first need. `README.md` is the human's entry point; this file is the agent's — two audiences, no overlap.
- (0.4.1) **Start:** read `.agent_works/handoff/current_handoff.md` — the active state — and skim `work_queue.md` for open tickets. Load the other docs only when the task needs them; don't preload the tree.
- (0.7.2) **During:** restate the goal before large changes; propose structure before generating big code outputs; keep diffs small and reviewable.
- (0.5.2) **End:** replace `current_handoff.md` with active state only (a snapshot, not a journal); close tickets in `work_queue.md` as one-liners; append settled choices to `decisions.md`.
- (0.7.2) **Incremental, MVP-first.** Smallest useful step, quickest meaningful demo; advanced capabilities are future upgrades. When two designs work, ship the simpler one.
- (0.5.2) **A feature is finished when a runnable check pins it** — a test, or a command listed in README §Verify, hitting the real service at least once. Unpinned behavior rarely survives later refactors.
- (0.8.0) **Every real capability is listed in README §Features** — dormant ones included, with how to enable them. An undocumented capability reads as dead code to a later maintainer.
- (0.7.2) **Dependency discipline.** Justify each new dependency; prefer hosted APIs over local model weights.
- (0.5.2) **Debuggability is part of done.** A new entry point gets its debug launch profile and its address recorded in README at creation.
- (0.7.2) **Validate at system boundaries** (user input, external APIs); trust framework guarantees inside; never catch what you cannot act on.
- (0.7.2) **No features beyond the task.** A bug fix needs no surrounding cleanup; no half-finished implementations.
- (0.7.2) **Extend, don't fork.** One implementation per behavior — find the existing helper before writing a new one; duplicates drift apart.
- (0.7.2) **One nameable responsibility per module.** No `utils` / `common` dumping grounds whose job you can't state in one sentence.
- (0.5.0) The user does not carry your full context or remember every prior decision. Speak accordingly (worked examples: `conventions.md`):
- (0.5.2) **Claude Code:** permissions live in `.claude/settings.local.json` (extend `allow` as friction surfaces); skills in `.claude/skills/`.
- (0.5.0) **Codex CLI:** reads `AGENTS.md` directly; skills in `.agent/skills/`.
- (0.5.0) **Gemini / Aider / Cursor / others:** each reads its own root file; all resolve here.
- (0.5.0) Aliases are relative symlinks to `AGENTS.md` or one-line `@AGENTS.md` pointer files (mechanics: `conventions.md`). Never duplicate content across alias files — edit only this file.
- (0.5.2) | `AGENTS.md` (this file) | ~150 lines | Routing + rules; no specs, no rationale |
- (0.5.2) | `conventions.md` | ~90 lines | Elaboration, one hop from here |
- (0.5.2) | `current_handoff.md` | ~80 lines | Replace each session |
- (0.5.2) | `decisions.md` | ~300 lines | Append-only; archive when full |
- (0.5.2) | `plans.md` | ~400 lines | Landed milestones collapse into `## Done` |
- (0.5.2) | `work_queue.md` | ~100 lines | Closed tickets collapse to one line |
- (0.5.0) At budget, prune or archive — never just keep appending. For each line ask: would removing it cause a mistake? If not, cut it. Code replaces status, not requirements — `project_requirements.md` stays the finish line.
- (0.7.2) **Check before deleting or renaming anything public-facing** — a file, public symbol, shim, re-export, or registered capability. Search `README*`, `docs/`, configs, and registries first; if it is mentioned, registered anywhere (even if currently disabled), or possibly consumed outside this repo: keep it, flag it, and ask.
- (0.5.0) Update docs in the same commit as the change they describe. In a lean scaffold most `.agent_works/` docs above do not exist yet — create any one from its row here the first time you need to write that kind of content. `README.md` is the human's entry point; this file is the agent's — two audiences, no overlap.
- (0.5.0) **Start:** read `.agent_works/handoff/current_handoff.md` — the active state — and skim `work_queue.md` for open tickets. If either does not exist yet (lean scaffold), you are at the beginning. Load the other docs only when the task needs them; don't preload the tree.
- (0.5.2) | Requirements / scope / north star | `.agent_works/project_requirements.md` (purpose, scope in/out, success criteria) |
- (0.6.0) | Skill / tool artifacts (reports, ledgers) | `.agent_works/<skill-name>/` |
- (0.5.2) Update docs in the same commit as the change. In a lean scaffold most `.agent_works/` docs don't exist yet — create one from its row here on first need. `README.md` is the human's entry point; this file is the agent's — two audiences, no overlap.
- (0.5.2) **Start:** read `.agent_works/handoff/current_handoff.md` and skim `work_queue.md` (absent in a lean scaffold = you're at the beginning). Load other docs only when the task needs them; don't preload the tree.
- (0.5.2) **One write-capable agent per worktree at a time** — multi-agent means multiple runtimes and sequential sessions, not parallel writers. Claim a ticket (Owner + date) in `work_queue.md` before starting; re-read it before updating; only the owner replaces `current_handoff.md`. Parallel work goes to separate git worktrees, each with its own handoff.
- (0.5.2) **Codex CLI / Cursor:** read `AGENTS.md` directly — no alias needed; Codex skills live in `.agent/skills/`.
- (0.7.2) **Gemini CLI:** `GEMINI.md` resolves here (symlink or `@AGENTS.md`).
- (0.5.1) **aider / tools without auto-discovery:** point their own config at this file (e.g. `.aider.conf.yml` → `read: AGENTS.md`).
- (0.7.2) Never duplicate content across alias files — edit only this file (mechanics: `conventions.md`).
- (0.5.2) At budget, prune or archive — never just keep appending. For each line ask: would removing it cause a mistake? If not, cut it. Code replaces status, not requirements — requirements stay the finish line.
- (0.7.2) **Other tools:** symlink their expected file to `AGENTS.md`, or point their own config at this file.
- (0.9.0) **Secrets stay out of the repo.** Never add `.env`, `credentials.json`, API keys, or any other file holding secret values (e.g. `*.pem`, `secrets.json`) to version control; code that handles secrets is fine. If one is already tracked, stop and ask before touching anything else.
- (0.6.0) **Durable agent state lives in `.agent_works/`.** Ephemeral scratch goes to `.local/` (gitignored). Never swap them.
- (0.7.2) | Requirements the user states | `.agent_works/project_requirements.md` (purpose, scope in/out, success criteria — only what the user said; mark anything you inferred `(unconfirmed)`) |
- (0.6.0) A `.agent_works/` doc is created from its row here the first time the work produces that kind of content; until then it doesn't exist. `README.md` is the human's entry point; this file is the agent's — two audiences, no overlap.
- (0.7.2) **A feature is finished when a runnable check pins it** — a test, or a command listed in README §Verify, hitting the real service at least once. Unpinned behavior rarely survives later refactors. Never weaken, skip, or delete an existing check to get it green; if a check is wrong, say so and ask.
- (0.7.0) **Debuggability is part of done.** A new entry point gets its debug launch profile and its address recorded in README §Debug at creation; when parts run together (front end + back end), README also says how to start and debug them together.
- (0.7.2) **Claude Code:** reads `CLAUDE.md`, an alias of this file.
- (0.7.2) **Codex CLI / Cursor:** read `AGENTS.md` directly — no alias needed.
- (0.7.2) Each doc stays short enough to be read in full by the work it serves. This file holds routing and rules (no specs, no rationale); elaboration goes one hop out to `conventions.md`. `handoff.md` is a snapshot, and `decisions.md` is append-only (move old entries to an appendix, never edit them). For each line ask: would removing it cause a mistake? If not, cut it — but never drop a project rule or a requirement to save space. Code replaces status, not requirements — requirements stay the finish line.
- (0.8.0) | A script or source that produces something the project ships | next to the code it serves (e.g. `scripts/`), like any other code |
- (0.8.0) | A document the user will keep or share (a design write-up, a guide) | `docs/`, unless they name a path |
- (0.7.2) **Clean up** at the same point: delete the task's working files, including any that landed outside `.local/`. First carry what a later session needs into the doc it belongs in — an unfixed finding becomes a line in `handoff.md`, a settled choice an entry in `decisions.md`. Keep a working file only while unfinished work still reads it (a report the user hasn't decided on yet), and name its path in `handoff.md` so the session that finishes that work deletes it.
- (0.7.2) **Debuggability is part of done.** A new entry point gets its debug launch profile and its address recorded in README §Debug at creation; when parts run together (front end + back end), README also says how to start and debug them together. An entry point that needs more than the usual setup (a particular interpreter, a running service) checks for it, and when it is missing prints one line saying what is missing and how to get it, not a traceback. Code a breakpoint can't reach — it runs inside another program, or in a process the debugger doesn't follow — is named in README §Debug with how to debug it.
- (0.9.0) Each doc stays short enough to be read in full by the work it serves. This file holds routing and rules (no specs, no rationale); elaboration goes one hop out to `conventions.md`. `handoff.md` is a snapshot, and `decisions.md` is append-only (move old entries to an appendix, never edit them). For each line ask: would removing it cause a mistake? If not, cut it. A project rule or a requirement is not cut to save space. A rule added to this file carries its reason, so a later session can tell when it has stopped applying; when what it names is gone (a file, a tool, a constraint), propose removing it to the user. Code replaces status, not requirements — requirements stay the finish line.

## .agent_works/conventions.md

- (0.9.1) Frontend local-file access during debug: temporarily expand `vite.config.*` `server.fs.allow` (or the equivalent) and drive uploads from in-page JS — native file dialogs break headless and DevTools-driven debugging. Revoke the expansion when the session ends.
- (0.5.0) `CLAUDE.md`, `GEMINI.md`, and `AGENT.md` in the repo root are either symlinks with the relative target `AGENTS.md` (same directory, never an absolute path) or one-line pointer files containing exactly `@AGENTS.md` — the import syntax Claude Code and Gemini CLI resolve mechanically. A legacy bare `AGENTS.md` line is also treated as a pointer. Agents reading their own runtime file resolve the pointer and load `AGENTS.md`. Duplicating content across alias files is the failure mode this pattern exists to prevent.
- (0.9.1) Repo-internal references stay relative so the docs survive a clone to any machine; `${PROJECT_ROOT}` indirection also works.
- (0.9.1) Genuinely environment-bound references (another local repo, a system service, a tool install location) carry a `(local-env)` tag so readers know the line will not travel.
- (0.5.2) `.agent_works/` is committed durable state; the dot-prefix signals "meta, not code" (IDE file trees hide it by default). `.local/` is gitignored session scratch.
- (0.5.2) Local model weights go in `models/` (gitignored) with a download script and setup notes in README.
- (0.9.1) `README.md` is the human's entry point — optimize it for clone-and-run in ~5 minutes: what the project is, install, configure, run, verify, and the debug addresses / ports. `AGENTS.md` is the agent's entry point — routing, rules, working principles. Same project, two audiences, no content overlap. For README craft, browse the curated examples at <https://github.com/matiassingers/awesome-readme>.
- (0.5.1) Alias files in the repo root (`CLAUDE.md`, `GEMINI.md`, legacy `AGENT.md`) are either symlinks with the relative target `AGENTS.md` (same directory, never an absolute path) or one-line pointer files containing exactly `@AGENTS.md` — the import syntax Claude Code and Gemini CLI resolve mechanically. A legacy bare `AGENTS.md` line is also treated as a pointer. Tools that read `AGENTS.md` directly (Codex CLI, Cursor) need no alias; tools with neither auto-discovery nor import syntax (aider) are bridged by their own config — `.aider.conf.yml` → `read: AGENTS.md`. Duplicating content across alias files is the failure mode this pattern exists to prevent.
- (0.5.2) Alias files in the repo root (`CLAUDE.md`, `GEMINI.md`, legacy `AGENT.md`) are either symlinks with the relative target `AGENTS.md` (same directory, never an absolute path) or one-line pointer files containing exactly `@AGENTS.md` — the import syntax Claude Code and Gemini CLI resolve mechanically. A legacy bare `AGENTS.md` line is also treated as a pointer. Tools that read `AGENTS.md` directly (Codex CLI, Cursor) need no alias; tools with neither auto-discovery nor import syntax are bridged by a symlink or by their own config pointed at `AGENTS.md`. Duplicating content across alias files is the failure mode this pattern exists to prevent.
- (0.9.0) Alias files in the repo root (`CLAUDE.md`, `GEMINI.md`, legacy `AGENT.md`) are one-line pointer files containing exactly `@AGENTS.md`. Claude Code and Gemini CLI read an `@path` line as "include that file's full text here", and a regular file works on every OS and git setting. A symlink with the relative target `AGENTS.md` also works where it survives, but git checks a committed symlink out as a plain text file on Windows clones without `core.symlinks`. A file holding only the bare word `AGENTS.md` is such a checkout: it loads nothing, so replace its content with `@AGENTS.md`. Tools that read `AGENTS.md` directly (Codex CLI, Cursor) need no alias; tools with neither auto-discovery nor imports are bridged by a symlink or by their own config pointed at `AGENTS.md`. Duplicating content across alias files is the failure mode this pattern exists to prevent.
- (0.6.0) `.agent_works/` is durable state that travels with the repo; the dot-prefix signals "meta, not code" (IDE file trees hide it by default). `.local/` is gitignored session scratch.
- (0.8.0) Local model weights go in the root `models/` folder (gitignored as `/models/`, so a code folder such as `src/models/` is unaffected) with a download script and setup notes in README.
- (0.8.0) When working files go: a review written for the user to choose from stays in `.local/` until they choose, then the unfixed findings become handoff lines and the file goes; a benchmark script and its data go once the answer is given; screenshots, logs, and run transcripts go once the result is reported. A script that generates an image the app ships is product code (`scripts/`), not a working file.
- (0.8.0) `.local/` stays on this machine. If unfinished work that reads a working file will continue on another clone, say so and ask whether to commit the file under `docs/`.
- (0.7.2) A missing prerequisite gets one line, not a traceback: what was looked for and where (the interpreter that ran, the address it tried), and the command or README §Debug row that fixes it, with a non-zero exit code. Any other error still surfaces in full.
