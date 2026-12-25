#!/usr/bin/env python3
"""Check a finished code map: the data contract in references/data-schema.md, and the map against the source.

  python map_check.py <map.html> [--repo <repository root>]

Run it from the repository root. It reads the map and the source and writes nothing. Two kinds of finding:

  FAIL  the map breaks its contract: fix it
  look  the line the map cites does not plainly show what the map says: open it, and fix the map when the map is wrong

It ends with the counts the report needs. Exit code: 0 with no FAIL, 1 with one, 2 when the map cannot be read.
Standard library only.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

FLAGS = ("no-doc", "untyped", "high-fan-in", "long", "todo", "no-callers", "other-process")
KINDS = ("import", "include", "use", "dynamic")
CODE = set(".py .pyi .js .mjs .cjs .jsx .ts .mts .cts .tsx .vue .svelte .go .rs .java .kt .kts .scala .cs .fs .vb .c .h .cc .cpp .cxx "
           ".hpp .hh .hxx .cu .cuh .m .mm .swift .rb .php .pl .pm .lua .r .jl .dart .ex .exs .erl .hs .ml .clj .groovy .sh .bash .ps1 "
           ".sql .f .f90 .f95 .asm .zig .nim .ipynb".split())
SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", ".tox", ".mypy_cache", ".idea", ".vscode"}
CONSTRUCTORS = {"__init__", "__new__", "__call__", "constructor", "new", "init"}
EVIDENCE = re.compile(r"(.+):(\d+)$")


class Report:
    def __init__(self) -> None:
        self.fails: list[str] = []
        self.looks: list[str] = []

    def fail(self, text: str) -> None:
        self.fails.append(text)

    def look(self, text: str) -> None:
        self.looks.append(text)


def load(page: Path, rep: Report):
    """The one data block of the page, parsed; None when there is nothing to check."""
    html = page.read_text(encoding="utf-8")
    left = sorted(set(re.findall(r"__CODE_MAP_[A-Z]+__", html)))
    if left:
        rep.fail(f"template placeholder left in the page: {', '.join(left)}")
    blocks = re.findall(r"""<script\b[^>]*\bid=["']code-map-data["'][^>]*>(.*?)</script>""", html, re.S)
    if len(blocks) != 1:
        rep.fail(f"the page has {len(blocks)} code-map-data blocks; it needs exactly one")
        if not blocks:
            return None
    try:
        data = json.loads(blocks[0])
    except ValueError as e:
        rep.fail(f"the data block is not valid JSON: {e} (is every `</` inside a string written `<\\/`?)")
        return None
    if not isinstance(data, dict):
        rep.fail("the data block is not a JSON object")
        return None
    return data


# The fields of data-schema.md. str: a text that is not blank; int: a whole number; [x]: a list of x; "name": another entry here.
# A field that may be left out ends with "?".
SHAPE = {
    "map": {"meta": "meta", "overview": str, "subsystems": ["subsystem"], "modules": ["module"], "moduleEdges": ["import"], "pipeline": "pipeline",
            "functions": ["function"]},
    "meta": {"repo": str, "repoRoot": str, "editorScheme": str, "generated": str, "lang": str, "scope": "scope"},
    "scope": {"entry": str, "kept": str, "cut": [str]},
    "subsystem": {"id": str, "name": str, "summary": str, "modules": [str]},
    "module": {"id": str, "name": str, "path": str, "line": int, "purpose": str, "subsystem": str, "functions": [str], "flags": [str]},
    "import": {"from": str, "to": str, "kind": str, "confidence": str, "evidence": str},
    "pipeline": {"entry": str, "stages": ["stage"], "requires?": [str]},
    "stage": {"id": str, "name": str, "purpose": str, "path": str, "line": int, "from": ["handover"], "input": "type", "output": "type", "functions": [str],
              "flags": [str]},
    "handover": {"stage": str, "confidence": str, "evidence": str},
    "function": {"id": str, "name": str, "path": str, "line": int, "endLine": int, "module": str, "signature": str, "purpose": str, "inputs": ["input"],
                 "outputs": ["type"], "calls": ["call"], "fanIn": int, "length": int, "flags": [str], "runsIn?": str, "stage?": str},
    "call": {"to": str, "confidence": str, "evidence": str},
    "type": {"type": str, "desc": str, "inferred": bool},
    "input": {"name": str, "type": str, "desc": str, "inferred": bool},
}
WORDS = {str: "a text", int: "a whole number", bool: "true or false"}


def shaped(value, kind, where: str, rep: Report):
    """The value with every field of its kind there and of the right type: what is not is reported, and stands in as empty."""
    if isinstance(kind, list):
        if not isinstance(value, list):
            rep.fail(f"{where} is {told(value)}; it is a list")
            return []
        items = [shaped(v, kind[0], f"{where}[{i}]", rep) for i, v in enumerate(value)]
        return [x for x in items if x not in ("", {})]
    if isinstance(kind, str):
        if not isinstance(value, dict):
            rep.fail(f"{where} is {told(value)}; it is an object")
            value = {} if kind in ("map", "meta", "scope", "pipeline") else None
            if value is None:
                return {}
            return {k.rstrip("?"): shaped(None, t, "", Report()) for k, t in SHAPE[kind].items()}
        name = value.get("id") if isinstance(value.get("id"), str) and value["id"] else where
        out = {}
        for key, t in SHAPE[kind].items():
            k = key.rstrip("?")
            if key.endswith("?") and value.get(k) in (None, "", []):
                out[k] = [] if isinstance(t, list) else None
            else:
                out[k] = shaped(value.get(k), t, f"{name}: `{k}`" if name else f"`{k}`", rep)
        return out
    if not isinstance(value, kind) or (kind is int and isinstance(value, bool)) or (kind is str and not value.strip()):
        rep.fail(f"{where} is {told(value)}; it is {WORDS[kind]}")
        return {str: "", int: None, bool: None}[kind]
    return value


def told(value) -> str:
    return "missing" if value is None else "blank" if isinstance(value, str) and not value.strip() else f"{json.dumps(value, ensure_ascii=False)[:60]}"


def contract(raw, rep: Report) -> dict:
    """What the data must hold whatever the code says. Returns the map with every field in place, for the checks that follow."""
    d = shaped(raw, "map", "", rep)
    kinds = {"subsystem": ("sub:", d["subsystems"]), "module": ("mod:", d["modules"]), "stage": ("stage:", d["pipeline"]["stages"]), "function": ("fn:", d["functions"])}
    ids: dict[str, str] = {}
    for kind, (prefix, nodes) in kinds.items():
        for n in nodes:
            i = n["id"]
            if not i:
                continue
            if not i.startswith(prefix):
                rep.fail(f"{i}: the id of a {kind} starts with `{prefix}` (extraction.md §7)")
            if i in ids:
                rep.fail(f"{i}: the id is used twice")
            ids[i] = kind
            if n.get("path") and ("\\" in n["path"] or re.match(r"[A-Za-z]:|/", n["path"])):
                rep.fail(f"{i}: `path` is {n['path']}; write it from the repository root, with forward slashes")
            if n.get("line") is not None and n["line"] < 1:
                rep.fail(f"{i}: `line` is {n['line']}; lines count from 1")
            odd = [f for f in n.get("flags", []) if f not in FLAGS]
            if odd:
                rep.fail(f"{i}: unknown flag {', '.join(odd)}")

    def ref(where: str, field: str, target, kind: str) -> None:
        if target and ids.get(target) != kind:
            rep.fail(f"{where}: `{field}` names {target}, which is no {kind} of the map" + (f" (it is a {ids[target]})" if target in ids else ""))

    def edge(where: str, e: dict) -> None:
        if e["confidence"] and e["confidence"] not in ("seen", "inferred"):
            rep.fail(f"{where}: `confidence` is {e['confidence']}; it is `seen` or `inferred`")
        if e["evidence"] and not EVIDENCE.match(e["evidence"]):
            rep.fail(f"{where}: `evidence` is {e['evidence']}; it is one `path:line`")

    home = {m["id"]: m["subsystem"] for m in d["modules"]}
    for s in d["subsystems"]:
        for m in s["modules"]:
            ref(s["id"], "modules", m, "module")
            if home.get(m) and home[m] != s["id"]:
                rep.fail(f"{s['id']} lists {m}, whose own `subsystem` is {home[m]}")
    for m in d["modules"]:
        ref(m["id"], "subsystem", m["subsystem"], "subsystem")
        for f in m["functions"]:
            if f.startswith("fn:") or not re.search(r"@\d+$", f):
                ref(m["id"], "functions", f, "function")
    for e in d["moduleEdges"]:
        where = f"module edge {e['from']} -> {e['to']}"
        ref(where, "from", e["from"], "module")
        ref(where, "to", e["to"], "module")
        if e["kind"] and e["kind"] not in KINDS:
            rep.fail(f"{where}: `kind` is {e['kind']}; it is one of {', '.join(KINDS)}")
        edge(where, e)
    pipe, scope = d["pipeline"], d["meta"]["scope"]
    for s in pipe["stages"]:
        for f in s["functions"]:
            ref(s["id"], "functions", f, "function")
        for e in s["from"]:
            ref(s["id"], "from", e["stage"], "stage")
            edge(f"arrow {e['stage']} -> {s['id']}", e)
    if not pipe["stages"]:
        rep.fail("the pipeline has no stages")
    ref("pipeline", "entry", pipe["entry"], "function")
    if scope["entry"] and pipe["entry"] and scope["entry"] != pipe["entry"]:
        rep.fail(f"`meta.scope.entry` is {scope['entry']} and `pipeline.entry` is {pipe['entry']}; they are the same function")

    callers: dict[str, set[str]] = {}
    for f in d["functions"]:
        i, start, end = f["id"], f["line"], f["endLine"]
        if i and f["path"] and not i.startswith(f"fn:{f['path']}#"):
            rep.fail(f"{i}: the id does not carry its own path, {f['path']}, so the user's notes would lose it")
        ref(i, "module", f["module"], "module")
        ref(i, "stage", f["stage"], "stage")
        if "\n" in f["signature"]:
            rep.fail(f"{i}: `signature` is on several lines; it is one line")
        if start and end is not None:
            if end < start:
                rep.fail(f"{i}: `endLine` is {end}, before its line, {start}")
            elif f["length"] is not None and f["length"] != end - start + 1:
                rep.fail(f"{i}: `length` is {f['length']}; lines {start} to {end} are {end - start + 1}")
        if ("other-process" in f["flags"]) != bool(f["runsIn"]):
            rep.fail(f"{i}: the flag `other-process` and the text `runsIn` go together; only one of them is there")
        for c in f["calls"]:
            where = f"call {i} -> {c['to']}"
            ref(where, "to", c["to"], "function")
            edge(where, c)
            if c["confidence"] == "seen" and c["to"] != i:
                callers.setdefault(c["to"], set()).add(i)
    for f in d["functions"]:
        n, seen = f["fanIn"], len(callers.get(f["id"], ()))
        if n is not None and n < seen:
            rep.fail(f"{f['id']}: `fanIn` is {n}, and {seen} function{'s' * (seen > 1)} of the map call{'s' * (seen == 1)} it")
        elif n and "no-callers" in f["flags"]:
            rep.fail(f"{f['id']}: flagged `no-callers` with a `fanIn` of {n}")

    if "{project}" in d["meta"]["editorScheme"] and not raw["meta"].get("project"):
        rep.fail("meta: `project` is missing, and the editor scheme uses it")
    root = d["meta"]["repoRoot"].replace("\\", "/").rstrip("/").lower()
    if len(root) > 3:
        for where, text in texts(raw, ""):
            if where not in ("meta.repoRoot", "meta.editorScheme") and root in text.replace("\\", "/").lower():
                rep.fail(f"{where}: a text holds the absolute path of the repository; only `meta.repoRoot` does")
    return d


def texts(value, where: str):
    """Every text of the map with the node or field it stands in."""
    if isinstance(value, dict):
        name = value["id"] if isinstance(value.get("id"), str) else where
        for k, v in value.items():
            yield from texts(v, f"{name}.{k}" if name else str(k))
    elif isinstance(value, list):
        for v in value:
            yield from texts(v, where)
    elif isinstance(value, str):
        yield where, value


class Source:
    """The repository's files, read once."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.cache: dict[str, list[str] | None] = {}
        self.names: list[str] | None = None

    def lines(self, rel: str):
        if rel not in self.cache:
            p = self.root / rel
            try:
                self.cache[rel] = p.read_text(encoding="utf-8", errors="replace").splitlines() if p.is_file() else None
            except OSError:
                self.cache[rel] = None
        return self.cache[rel]

    def statement(self, rel: str, n: int, most: int = 60) -> str:
        """Line n and the lines after it, for as long as a bracket it opened stays open. A `{` counts in an import only: elsewhere
        it opens a body."""
        lines, depth, out = self.lines(rel) or [], 0, []
        imports = re.match(r"\s*(pub\s+)?(import|export|use|using|from|const|let|var)\b", lines[n - 1])
        opening, closing = ("([{", ")]}") if imports else ("([", ")]")
        for text in lines[n - 1:n - 1 + most]:
            out.append(text)
            depth += sum(text.count(c) for c in opening) - sum(text.count(c) for c in closing)
            if depth <= 0:
                break
        return "\n".join(out)

    def code_files(self) -> list[str]:
        if self.names is not None:
            return self.names
        try:
            r = subprocess.run(["git", "-C", str(self.root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                               capture_output=True, check=True)
            names = [n for n in r.stdout.decode("utf-8", "replace").split("\0") if n]
        except (OSError, subprocess.CalledProcessError):
            names = [p.relative_to(self.root).as_posix() for p in self.root.rglob("*")
                     if p.is_file() and not SKIP_DIRS & set(p.relative_to(self.root).parts)]
        self.names = sorted(n for n in set(names) if Path(n).suffix.lower() in CODE and (self.root / n).is_file())
        return self.names


def has_word(word: str, text: str) -> bool:
    return bool(re.search(rf"(?<![\w$]){re.escape(word)}(?![\w$])", text))


def first(text: str) -> str:
    return text.split("\n", 1)[0].strip()[:90] or "(an empty line)"


def bare(text: str) -> str:
    """Code without its spacing, a comma before a closing bracket, or the mark that opens the body."""
    return re.sub(r",(?=[)\]}>])", "", re.sub(r"\s+", "", text)).rstrip(":{;")


def above(path: str) -> list[str]:
    """The folders a file is in, the outermost first."""
    return ["/".join(path.split("/")[:k]) for k in range(1, path.count("/") + 1)]


def named_in(cut: list[str], path: str) -> bool:
    """Whether the list of what was left out names this file: by its path, its name, a pattern, or a folder above it."""
    name, stem = Path(path).name, Path(path).stem
    for entry in cut:
        text = entry.replace("\\", "/")
        if has_word(path, text) or has_word(name, text) or (len(stem) > 3 and has_word(stem, text)):
            return True
        for word in re.findall(r"[^\s,;()`'\"]*\*[^\s,;()`'\"]*", text):
            if fnmatch.fnmatch(path, word) or fnmatch.fnmatch(name, word) or fnmatch.fnmatch(path, word.rstrip("*/") + "/*"):
                return True
        for folder in above(path):
            if re.search(rf"(?<![\w./-]){re.escape(folder)}/(?![\w.*-])", text) or re.match(rf"\W*{re.escape(folder)}(?![\w./-])", text):
                return True
    return False


def against_source(d: dict, src: Source, rep: Report) -> None:
    """What the map says of the code, held against the code. `d` is the map as contract() returns it."""
    by_id = {n["id"]: n for n in d["modules"] + d["functions"] if n["id"]}

    def cited(where: str, rel: str, n):
        """The text of a cited line, or None after saying what is wrong with the citation."""
        if not rel or not n or n < 1:
            return None  # the contract has said so
        lines = src.lines(rel)
        if lines is None:
            if not (src.root / rel).is_dir():  # a folder is a package drawn as one module
                rep.fail(f"{where}: {rel} is not in the repository")
        elif n <= len(lines):
            return lines[n - 1]
        elif n > 1:  # an empty file is cited at line 1
            rep.fail(f"{where}: {rel} has {len(lines)} lines, and the map cites line {n}")
        return None

    for m in d["modules"]:
        cited(m["id"], m["path"], m["line"])
    for s in d["pipeline"]["stages"]:
        text = cited(s["id"], s["path"], s["line"])
        if text is not None and not text.strip():
            rep.look(f"{s['id']}: {s['path']}:{s['line']} is an empty line")
        for e in s["from"]:
            m = EVIDENCE.match(e["evidence"])
            text = cited(f"arrow {e['stage']} -> {s['id']}", m.group(1), int(m.group(2))) if m else None
            if text is not None and not text.strip():
                rep.look(f"arrow {e['stage']} -> {s['id']}: {e['evidence']} is an empty line")
    for f in d["functions"]:
        text = cited(f["id"], f["path"], f["line"])
        if text is None:
            continue
        line, at, lines = f["line"], f"{f['path']}:{f['line']}", src.lines(f["path"])
        if f["endLine"] and f["endLine"] > len(lines):
            rep.fail(f"{f['id']}: {f['path']} has {len(lines)} lines, and `endLine` is {f['endLine']}")
        word = re.split(r"[.#:]+", f["id"].split("#", 1)[-1])[-1]
        on = [i for i, t in enumerate(lines, 1) if has_word(word, t)] if re.fullmatch(r"[\w$]+", word) else []
        if re.match(r"\s*(@|#\[|\[|template\b)", text) and any(line < i <= line + 20 for i in on):
            continue  # cited at its decorator or attribute, which belongs to the definition
        if on and line not in on:
            near = sorted(sorted(on, key=lambda i: abs(i - line))[:3])
            rep.look(f"{f['id']}: `{word}` is not on its line, {at} ({first(text)}); it is on {', '.join(map(str, near))}")
        elif on and bare(f["signature"]) not in bare(" ".join(lines[max(0, line - 4):line + 60])):
            rep.look(f"{f['id']}: the signature is not the code's at {at}: the map has `{f['signature'][:90]}`, the code `{first(text)}`")

    def evidence(where: str, e: dict):
        m = EVIDENCE.match(e["evidence"])
        if not m or cited(where, m.group(1), int(m.group(2))) is None:
            return None
        return src.statement(m.group(1), int(m.group(2)))

    for e in d["moduleEdges"]:
        where = f"module edge {e['from']} -> {e['to']}"
        text = evidence(where, e)
        if text is None or e["confidence"] != "seen" or not by_id.get(e["to"], {}).get("path"):
            continue
        p = Path(by_id[e["to"]]["path"])
        folder = p.parent.name
        named = (p.stem in text or (folder and p.stem in ("__init__", "index", "mod", "lib", "main") and folder in text)
                 or re.search(r"""from\s+\.+\s+import|["']\.{1,2}/?["']""", text)  # the folder the importer is in
                 or (folder and re.search(rf"""(?<!\w){re.escape(folder)}["'>;)\s]*$""", text, re.M)))  # an import that ends at the folder: a package, a namespace
        if not named:
            rep.look(f"{where}: {e['evidence']} does not name {p.stem}: {first(text)}")
    for f in d["functions"]:
        for c in f["calls"]:
            where = f"call {f['id']} -> {c['to']}"
            text = evidence(where, c)
            if text is None or c["confidence"] != "seen" or c["to"] not in by_id:
                continue
            parts = re.split(r"[.#:]+", c["to"].split("#", 1)[-1])
            names = [parts[-2], parts[-1], "super", "this", "self", "cls"] if parts[-1] in CONSTRUCTORS and len(parts) > 1 else parts[-1:]
            if re.fullmatch(r"[\w$]+", names[0]) and not any(has_word(w, text) for w in names):
                rep.look(f"{where}: {c['evidence']} does not name {names[0]}: {first(text)}")

    on_map = {m["path"].rstrip("/") for m in d["modules"] if m["path"]}
    files = src.code_files()
    lost = {p for p in files if p not in on_map and not any(p.startswith(m + "/") for m in on_map) and not named_in(d["meta"]["scope"]["cut"], p)}
    if lost:
        kept = {folder for p in files if p not in lost for folder in above(p)}
        groups = Counter(next((folder + "/" for folder in above(p) if folder not in kept), p) for p in sorted(lost))
        rep.fail("no module of the map, and not named in `meta.scope.cut`: "
                 + ", ".join(f"{name} ({n} code file{'s' * (n > 1)})" if name.endswith("/") else name for name, n in groups.items()))


def counts(d: dict) -> str:
    """The numbers the report gives."""
    calls = [c for f in d["functions"] for c in f["calls"]]
    flags = Counter(x for n in d["modules"] + d["pipeline"]["stages"] + d["functions"] for x in n["flags"])
    arrows = [e for s in d["pipeline"]["stages"] for e in s["from"]]
    guessed = sum(e["confidence"] == "inferred" for e in calls + d["moduleEdges"] + arrows)
    amounts = ((len(d["subsystems"]), "subsystem"), (len(d["modules"]), "module"), (len(d["moduleEdges"]), "module edge"),
               (len(d["pipeline"]["stages"]), "stage"), (len(arrows), "stage arrow"), (len(d["functions"]), "function"), (len(calls), "call edge"), (guessed, "inferred edge"))
    return (", ".join(f"{n} {name}{'' if n == 1 else 's'}" for n, name in amounts) + "\n"
            f"flags: {', '.join(f'{k} {flags[k]}' for k in FLAGS if flags[k]) or 'none'}")


def check(page: Path, repo: Path | None = None) -> int:
    """Check the page, print what was found and the counts, and return the exit code."""
    rep = Report()
    raw = load(page, rep)
    d = contract(raw, rep) if raw is not None else None
    if d is not None:
        root = repo or Path(d["meta"]["repoRoot"] or ".")
        if root.is_dir():
            against_source(d, Source(root.resolve()), rep)
        else:
            rep.fail(f"the source was not checked: {root} is not a folder; name it with --repo, and correct `meta.repoRoot` if it is wrong")
    for text in rep.fails:
        print(f"FAIL  {text}")
    for text in rep.looks:
        print(f"look  {text}")
    if d is not None:
        print(counts(d))
    print(f"{len(rep.fails)} to fix, {len(rep.looks)} to look at")
    return 2 if d is None else 1 if rep.fails else 0


def speak_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main() -> int:
    speak_utf8()
    ap = argparse.ArgumentParser(description="Check a finished code map against its data contract and the source.")
    ap.add_argument("map", type=Path, help="the map's HTML file")
    ap.add_argument("--repo", type=Path, help="the repository root (default: the map's own meta.repoRoot)")
    a = ap.parse_args()
    if not a.map.is_file():
        print(f"no such file: {a.map}", file=sys.stderr)
        return 2
    return check(a.map, a.repo)


if __name__ == "__main__":
    sys.exit(main())
