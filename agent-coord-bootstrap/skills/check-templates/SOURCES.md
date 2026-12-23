# Template source registry

Read by `check-templates`. Each **claim** is a statement in this plugin's skills or templates about an outside tool or standard. Each claim names the **sources** that back it. A release that changes a template updates the matching rows, and `Last verified` changes only when a check actually fetched the source.

Paths in the File column are relative to the plugin's `skills/` folder.

## Sources

| ID | Source | URL | Last verified |
|---|---|---|---|
| S-CC-MEMORY | Claude Code: memory (CLAUDE.md, imports, AGENTS.md) | <https://code.claude.com/docs/en/memory> | 2026-12-15 |
| S-CC-BP | Claude Code: best practices | <https://code.claude.com/docs/en/best-practices> | 2026-12-14 |
| S-CC-SKILLS | Claude Code: skills | <https://code.claude.com/docs/en/skills> | 2026-12-14 |
| S-CC-PLUGINS | Claude Code: plugins reference | <https://code.claude.com/docs/en/plugins/manifest-reference> (moved from /docs/en/plugins-reference) | 2026-12-14 |
| S-CC-PERMS | Claude Code: permissions (`/permissions`, permission modes) | <https://code.claude.com/docs/en/permissions> | 2026-12-14 |
| S-CC-SETTINGS | Claude Code: settings files | <https://code.claude.com/docs/en/settings> | 2026-12-14 |
| S-CODEX-AGENTS | Codex: AGENTS.md discovery | <https://learn.chatgpt.com/docs/agent-configuration/agents-md> (moved from developers.openai.com/codex/guides/agents-md) | 2026-12-14 |
| S-CODEX-SKILLS | Codex: skills | <https://learn.chatgpt.com/docs/build-skills> (moved from developers.openai.com/codex/skills) | 2026-12-14 |
| S-GEMINI | Gemini CLI: GEMINI.md context files | <https://geminicli.com/docs/cli/gemini-md/> | 2026-12-14 |
| S-AGENTSMD | agents.md | <https://agents.md/> | 2026-12-14 |
| S-SKILLSPEC | Agent Skills specification | <https://agentskills.io/specification> | 2026-12-14 |
| S-SR | Standard Readme spec | <https://github.com/RichardLitt/standard-readme/blob/main/spec.md> | 2026-12-14 |
| S-MAR | Make a README | <https://www.makeareadme.com/> | 2026-12-14 |
| S-GH-R | GitHub Docs: About READMEs | <https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes> | 2026-12-14 |
| S-GH-C | GitHub Docs: contributor guidelines | <https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/setting-guidelines-for-repository-contributors> | 2026-12-14 |
| S-AR | awesome-readme | <https://github.com/matiassingers/awesome-readme> | 2026-12-14 |
| S-ART | awesome-README-templates | <https://github.com/elangosundar/awesome-README-templates> | 2026-12-14 |
| S-VITE | Vite: server options; env and mode | <https://vite.dev/config/server-options>, <https://vite.dev/guide/env-and-mode> | 2026-12-14 |
| S-CRA | React blog: sunsetting Create React App | <https://react.dev/blog/2025/02/14/sunsetting-create-react-app> | 2026-12-14 |
| S-NODE | Node.js: debugging | <https://nodejs.org/learn/getting-started/debugging> | 2026-12-14 |
| S-VSC | VS Code: debug configuration (compounds) | <https://code.visualstudio.com/docs/debugtest/debugging-configuration> | 2026-12-14 |
| S-HF-M | Hugging Face: model cards | <https://huggingface.co/docs/hub/model-cards>, <https://huggingface.co/docs/hub/model-card-annotated> (the get-started snippet) | 2026-12-14 |
| S-PWC | Papers with Code: ML code completeness checklist | <https://github.com/paperswithcode/releasing-research-code> | 2026-12-14 |
| S-PYVENV | Python docs: venv (activation per platform and shell) | <https://docs.python.org/3/library/venv.html> | 2026-12-14 |
| S-NODE-CLI | Node.js CLI: `--env-file` | <https://nodejs.org/api/cli.html#--env-filefile> | 2026-12-14 |
| S-FAPI | FastAPI: First Steps (interactive docs) | <https://fastapi.tiangolo.com/tutorial/first-steps/> | 2026-12-14 |
| S-DKR | Docker: `docker container run` | <https://docs.docker.com/reference/cli/docker/container/run/> | 2026-12-14 |
| S-PROMPT-AUDIT | prompt-audit plugin (this marketplace): the audit-prompt skill and its runbook | <https://github.com/war3water/Minakami_plugins/tree/main/prompt-audit> | 2026-12-14 |
| S-GIT-CONFIG | Git: git-config (`core.symlinks`) | <https://git-scm.com/docs/git-config> | 2026-12-14 |
| S-MSYS | MSYS2: symlinks | <https://www.msys2.org/docs/symlinks/> | 2026-12-14 |
| S-GROK-RULES | Grok Build: rules (Cursor's rules docs redirect here) | <https://docs.grok.com/build/agents-window/rules> | 2026-12-14 |
| S-DEVIN-RULES | Devin Local: customizations (Windsurf's rules docs redirect here) | <https://docs.devin.ai/desktop/devin-local/customizations> | 2026-12-14 |
| S-GEMINI-CFG | Gemini CLI: configuration | <https://geminicli.com/docs/reference/configuration/> | 2026-12-14 |
| S-PYTEST | pytest: handling failures (`--pdb`) | <https://docs.pytest.org/en/stable/how-to/failures.html> | 2026-12-14 |
| S-PDB | Python docs: pdb | <https://docs.python.org/3/library/pdb.html> | 2026-12-14 |
| S-COMPOSE-NET | Docker Compose: networking | <https://docs.docker.com/compose/how-tos/networking/> | 2026-12-14 |
| S-GH-GITIGNORE | GitHub: .gitignore templates (Node, Python) | <https://github.com/github/gitignore> | 2026-12-22 |

## Claims

| ID | File | Claim (topic, as the file states it) | Sources |
|---|---|---|---|
| C1 | `init-agent-coord/SKILL.md` "What to write" and "Write"; `conventions.md.tmpl` Alias mechanics | Codex CLI and Cursor read `AGENTS.md` directly; no alias file needed | S-CODEX-AGENTS, S-AGENTSMD |
| C2 | `init-agent-coord/SKILL.md` "Settings" and "Write"; `conventions.md.tmpl` Alias mechanics | A one-line `@AGENTS.md` file is an import that Claude Code and Gemini CLI resolve (the default alias) | S-CC-MEMORY, S-GEMINI |
| C3 | `init-agent-coord/SKILL.md` "What to write" and "Write" | Claude Code reads `CLAUDE.md`, so it gets an alias of `AGENTS.md`. (It reads `AGENTS.md` itself from v2.1.277, but only when no `CLAUDE.md` or `CLAUDE.local.md` is in the folder or above; the alias keeps it loading either way.) | S-CC-MEMORY |
| C4 | `init-agent-coord/SKILL.md` "What to write" and "Write"; `conventions.md.tmpl` Alias mechanics | Gemini CLI reads `GEMINI.md` (symlink or `@AGENTS.md`) | S-GEMINI |
| C5 | `init-agent-coord/references/upgrade.md` step 2 | Codex scans `.agents/skills/`, not `.agent/skills/` | S-CODEX-SKILLS |
| C6 | `init-agent-coord/SKILL.md` "Settings" | Claude Code permissions are set in the tool (`/permissions`, a permission mode); it writes `.claude/settings.local.json` itself and keeps that file out of git, so the skill writes no settings | S-CC-PERMS, S-CC-SETTINGS |
| C8 | `init-agent-coord/templates/AGENTS.md.tmpl` §7 | The keep-or-cut test "would removing it cause a mistake?" is this plugin's wording. The page no longer has that sentence; it now says a rule file "works best when it only holds what Claude couldn't work out from the code itself" | S-CC-BP |
| C9 | every `SKILL.md` frontmatter | `disable-model-invocation: true` keeps Claude Code from invoking a skill on its own; Codex needs `agents/openai.yaml` with `allow_implicit_invocation: false` | S-CC-SKILLS, S-CODEX-SKILLS |
| C10 | every `SKILL.md` | Skill format: `name` and `description` required; files referenced by relative path from the skill folder | S-SKILLSPEC, S-CC-SKILLS |
| C11 | `conventions.md.tmpl` Debugging; `README.md.tmpl` Debug; `readme-checklist.md` Full stack | VS Code `compounds` start several launch configurations together (client + server); `stopAll` stops them together | S-VSC |
| C12 | `README.md.tmpl` Debug; `readme-checklist.md` Front end | Vite dev-server default port, and that it shifts when busy | S-VITE |
| C13 | `readme-checklist.md` Front end | `VITE_*` env values are exposed to the client and must not hold secrets | S-VITE |
| C14 | `readme-checklist.md` Back end | Node's `--inspect` default host and port | S-NODE |
| C15 | `readme-checklist.md` Sources | Standard Readme section order (License last) and that it targets libraries | S-SR |
| C16 | `readme-checklist.md` intro | Make a README: "Every project is different, so consider which of these sections apply to yours." | S-MAR |
| C17 | `readme-checklist.md` How to use | README holds the get-started minimum; CONTRIBUTING may live in root, `docs/`, or `.github/` | S-GH-R, S-GH-C |
| C18 | `readme-checklist.md` Sources | awesome-readme is a curated example list without per-type rules | S-AR |
| C19 | `readme-checklist.md` Sources | awesome-README-templates collects GitHub profile READMEs; its last commit is from 2020 | S-ART |
| C20 | `readme-checklist.md` Sources | Create React App is deprecated for new apps | S-CRA |
| C21 | `readme-checklist.md` ML or data | Model-card content: intended use, limitations, training data, evaluation, get-started snippet | S-HF-M |
| C22 | `readme-checklist.md` ML or data | ML code completeness: dependencies, training and evaluation code, pre-trained models, results table with commands | S-PWC |
| C23 | `init-agent-coord/SKILL.md` "Write"; `init-agent-coord/references/upgrade.md` step 2; `conventions.md.tmpl` Alias mechanics | Git checks a committed symlink out as a plain text file on Windows without `core.symlinks`, so the alias is a pointer file by default | S-GIT-CONFIG |
| C25 | `readme-checklist.md` Baseline; `README.md.tmpl` Install | Activating a Python virtualenv takes a different command per platform and shell | S-PYVENV |
| C26 | `readme-checklist.md` Back end | `node --env-file=.env` loads a `.env` file into `process.env` (Node v20.6.0+) | S-NODE-CLI |
| C27 | `readme-checklist.md` Back end | FastAPI serves its API docs at `/docs` and `/redoc`, and the schema at `/openapi.json` | S-FAPI |
| C28 | `readme-checklist.md` Back end | `docker run` publishes ports, passes an env file, mounts a volume, and reaches the host through `host.docker.internal`, which Linux needs `--add-host=host.docker.internal:host-gateway` for | S-DKR |
| C29 | `init-agent-coord/references/upgrade.md` step 6 | Claude Code's docs give 200 lines as the target size of a rule file: "Longer files consume more context and reduce adherence." | S-CC-MEMORY |
| C30 | `init-agent-coord/references/upgrade.md` step 6 | Codex stops adding instruction files once their combined size reaches `project_doc_max_bytes`, 32 KiB by default | S-CODEX-AGENTS |
| C31 | `init-agent-coord/references/upgrade.md` step 6 | `/doctor prompt-audit` in Claude Code (v2.1.283+) checks instruction files, `AGENTS.md` included, for instructions written for older models, references to files or commands that don't exist, and files that contradict each other; it proposes edits and changes nothing until asked | S-CC-MEMORY, S-CC-BP |
| C32 | `init-agent-coord/templates/AGENTS.md.tmpl` (what it leaves out) | A rule file works best when it holds only what the agent can't work out from the code; general coding practice and tool facts another doc holds are not seeded | S-CC-BP |
| C33 | `init-agent-coord/references/upgrade.md` step 6 | The prompt-audit plugin's audit-prompt skill audits one prompt, given as a file path, for the model the user names; it runs in Claude Code and Codex, and writes a rewrite only to a path the user has confirmed | S-PROMPT-AUDIT |
| C34 | `init-agent-coord/SKILL.md` and `review-readme/SKILL.md`, frontmatter and intro | `allowed-tools` lets the skill read its own folder without a prompt, and the grant ends with the turn that invokes the skill. The page documents `${CLAUDE_SKILL_DIR}` substitution for Bash rules only; the skills use it in a `Read(...)` rule, which a live run confirms works (2026-12-14, Claude Code 2.1.347: all four template reads allowed with the line, all four refused without it) | S-CC-SKILLS |
| C35 | `init-agent-coord/SKILL.md` "What to write" and "Write" | In a Git Bash/MSYS shell on Windows, `ln -s` makes a copy of the target, not a link | S-MSYS |
| C36 | `init-agent-coord/SKILL.md` "What to write" and "Write" | Creating a symlink on Windows needs Developer Mode or an administrator account | S-MSYS |
| C37 | `init-agent-coord/references/upgrade.md` step 2 | Rule files other tools read: `.cursor/rules/`; `.windsurfrules` and `.windsurf/` (legacy, still imported). The page no longer mentions `.cursorrules`; the runbook only looks for it in older projects | S-GROK-RULES, S-DEVIN-RULES |
| C38 | `init-agent-coord/SKILL.md` "Understand the project first"; `init-agent-coord/references/upgrade.md` step 2 | Gemini CLI keeps project settings in `.gemini/settings.json`, Codex in `.codex/config.toml` | S-GEMINI-CFG, S-CODEX-SKILLS |
| C40 | `README.md.tmpl` Debug; `readme-checklist.md` Library, CLI | `pytest --pdb` opens the debugger on a failure; `python -m pdb` runs a script under pdb; `node --inspect-brk` breaks before user code starts | S-PYTEST, S-PDB, S-NODE |
| C41 | `readme-checklist.md` Back end | A container reaches another Compose service by its service name | S-COMPOSE-NET |
| C42 | `init-agent-coord/SKILL.md` "What to write"; `conventions.md.tmpl` Alias mechanics | A project's instructions for Claude Code can sit in `./CLAUDE.md` or `./.claude/CLAUDE.md`, and an `@path` import resolves from the file that contains it, so `.claude/CLAUDE.md` holding `@../AGENTS.md` loads the root `AGENTS.md`. A live run confirms it (2026-12-15, Claude Code 2.1.348: a marker in `AGENTS.md` was known with only `.claude/CLAUDE.md` present, and `claude plugin validate` gave no warning for that layout) | S-CC-MEMORY |
| C43 | `init-agent-coord/templates/gitignore.tmpl` | `.env`, `.env.*` and `!.env.example` are the lines GitHub's Node template uses; its Python template also ignores `.env` | S-GH-GITIGNORE |
| C44 | `init-agent-coord/templates/gitignore.tmpl` | `CLAUDE.local.md` holds one person's instructions for a project and stays out of git: "Add `CLAUDE.local.md` to your `.gitignore` so it isn't committed." (seen 2026-12-22) | S-CC-MEMORY |
