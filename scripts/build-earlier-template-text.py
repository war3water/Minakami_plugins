#!/usr/bin/env python3
"""Build agent-coord-bootstrap's record of text its templates used to seed.

init-agent-coord's upgrade mode needs to tell text an earlier version of the
plugin wrote into a project from text the project's own people wrote. This
script reads every committed version of the seeded templates from git history,
splits each into blocks (a list item, a table row, a paragraph), and writes the
blocks that the current templates no longer contain to

    agent-coord-bootstrap/skills/init-agent-coord/references/earlier-template-text.md

Run it from the repository root after changing a template, before committing:

    python scripts/build-earlier-template-text.py          # rewrite the file
    python scripts/build-earlier-template-text.py --check  # exit 1 if it is stale

The current templates are read from the working tree, so an uncommitted
template change is already reflected: the committed wording it replaces lands
in the output.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = "agent-coord-bootstrap"
SKILL = f"{PLUGIN}/skills/init-agent-coord"
OUT = ROOT / SKILL / "references" / "earlier-template-text.md"
MANIFEST = f"{PLUGIN}/.claude-plugin/plugin.json"

# Seeded file -> every path its template has had, oldest first.
SEEDED = {
    "AGENTS.md": [f"{PLUGIN}/templates/AGENTS.md.tmpl", f"{SKILL}/templates/AGENTS.md.tmpl"],
    ".agent_works/conventions.md": [
        f"{PLUGIN}/templates/.agent_works/conventions.md.tmpl",
        f"{SKILL}/templates/conventions.md.tmpl",
    ],
}
# Templates that still exist: their working-tree text is "current".
CURRENT = {
    "AGENTS.md": ROOT / SKILL / "templates" / "AGENTS.md.tmpl",
    ".agent_works/conventions.md": ROOT / SKILL / "templates" / "conventions.md.tmpl",
}

LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+")
TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}")


def git(*args: str) -> str:
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if done.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {done.stderr.strip()}")
    return done.stdout


def blocks(text: str) -> list[str]:
    """Split markdown into comparable blocks, whitespace collapsed."""
    out: list[str] = []
    cur: list[str] = []
    fenced = False

    def flush() -> None:
        if cur:
            out.append(" ".join(" ".join(cur).split()))
            cur.clear()

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            flush()
            fenced = not fenced
            continue
        if fenced:
            continue  # examples inside code fences are not rules
        if not stripped or stripped.startswith("#") or stripped == "---":
            flush()
            continue
        if stripped.startswith("|"):
            flush()
            if not TABLE_RULE.match(stripped):
                out.append(" ".join(stripped.split()))
            continue
        if LIST_ITEM.match(line):
            flush()
            stripped = LIST_ITEM.sub("", line, count=1).strip()
        elif stripped.startswith(">"):
            stripped = stripped.lstrip("> ").strip()
        cur.append(stripped)
    flush()
    return [b for b in out if len(b) >= 20]


def version_at(commit: str) -> str:
    done = subprocess.run(
        ["git", "show", f"{commit}:{MANIFEST}"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8"
    )
    found = re.search(r'"version"\s*:\s*"([^"]+)"', done.stdout)
    return found.group(1) if found else commit


def history(paths: list[str]) -> list[tuple[str, str]]:
    """(version, text) for every committed state of a template, oldest first."""
    states: list[tuple[str, str]] = []
    for path in paths:
        commits = git("log", "--reverse", "--format=%H", "--", path).split()
        for commit in commits:
            shown = subprocess.run(
                ["git", "show", f"{commit}:{path}"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8"
            )
            if shown.returncode == 0:  # the commit that deleted the path shows nothing
                states.append((version_at(commit), shown.stdout))
    return states


def build() -> str:
    lines = [
        "# Text earlier versions of this plugin seeded",
        "",
        "<!-- Built by scripts/build-earlier-template-text.py from the git history of",
        "     the templates. Do not edit by hand: change a template and rebuild. -->",
        "",
        "Each line below is a block that a released `AGENTS.md` or",
        "`.agent_works/conventions.md` template once contained and the current",
        "template no longer does: the wording was replaced, or the block was",
        "dropped. `{{project_name}}` stands for the project's name. The version",
        "is the last one that seeded the block.",
        "",
        "A block in a project's file that matches one of these word for word",
        "(line breaks and list markers aside) was written by this plugin, not",
        "by the project. A block that differs in any other way is the project's",
        "own.",
    ]
    for seeded, paths in SEEDED.items():
        current = set(blocks(CURRENT[seeded].read_text(encoding="utf-8")))
        last_seen: dict[str, str] = {}
        for version, text in history(paths):
            for block in blocks(text):
                if block not in current:
                    last_seen[block] = version  # later versions overwrite: keeps the last
        lines += ["", f"## {seeded}", ""]
        lines += [f"- ({version}) {block}" for block, version in last_seen.items()]
    return "\n".join(lines) + "\n"


def main() -> int:
    text = build()
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print(f"{OUT.relative_to(ROOT)} is stale: run scripts/build-earlier-template-text.py")
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {text.count(chr(10) + '- (')} blocks, {len(text.split())} words")
    return 0


if __name__ == "__main__":
    sys.exit(main())
