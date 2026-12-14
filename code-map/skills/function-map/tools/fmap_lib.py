"""The general machinery of a function map: one HTML page that draws how a program's functions hand values to
each other, filled with real values recorded while the code ran.

Everything about one program lives in its spec module (see fmap.py for the contract); this module reads the
program's code by AST, holds the recorded values, anchors the written steps to lines, fills every block that is
bound to a recorded call, and writes the page. It is used by one build per process: its tables are module state."""
import ast
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import tarfile
from pathlib import Path
from urllib.parse import quote

# ------------------------------------------------------------------ settings: configure() sets them, a spec may override
CODE_DIR = None         # the folder the program's modules are read from, by AST only
CODE_PREFIX = ""        # how the page names that folder in a path: "<folder name>/" unless the spec says otherwise
PATHS = {}              # module -> its path in the repository, where the modules are read from a flat folder


def path_of(mod):
    """The path the page shows for a module: its own path in the repository where the spec gives one."""
    return PATHS.get(mod) or f"{CODE_PREFIX}{mod}.py"


def mod_of(path):
    """The module a path the page shows belongs to, or None when it is not one of the program's modules."""
    for mod, known in PATHS.items():
        if known == path:
            return mod
    if path.startswith(CODE_PREFIX) and path.endswith(".py"):
        return path[len(CODE_PREFIX):-3]
    return None
REPO_ROOT = ""          # the folder above it, as the page's links name it
ID_PATTERN = None       # a value that fully matches this is one of the program's own ids: never marked as from a source
HIDDEN_NAMES = ()       # arguments and locals never shown as values (a handle passed to every function, say)
READ_LONG = 300         # a text this long, or of several lines, is shown as it reads
CLEAN = None            # the spec's hook for its own recorded shapes: dict -> value, or None to leave it to clean()
DEFAULT_VIA = None      # how a wire with no entry of its own carries its value; set below, after via()

# ------------------------------------------------------------------ the build's tables
SRC, TREES, CODE = {}, {}, {}
MISSING, TIES = [], []
VALS, VKEY = {}, {}
SHOWN_AS = {}     # kinds of recorded objects the spec's clean_value shows in another form, each with one example
ORDER = True      # the recording keeps the order of fields inside every value (set by build from the recorder's settings)
TEXTS = {}              # a long text -> its parts: [start, end, kind, where]
FRAMES, FKEY, MISMATCH = {}, {}, []
CODE_WORDS = None
PIPES, BASE, VIA, WHERE, USE = {}, {}, {}, {}, {}
SCENES, SCENARIOS = {}, []
DICT = {"fields": {}, "params": {}, "ids": {}, "terms": {}}


TRACED = set()        # functions the recording follows in some run, as calls or lines
TRACED_LINES = set()  # functions whose lines it records


def configure(code_dir, prefix=None, repo_root=None, shown_as=None):
    """Point the machinery at a program's source folder. shown_as: the folder the page names and links to, when the
    code is read from a copy of it (a commit taken out of git): the copy's own path never reaches the page."""
    global CODE_DIR, CODE_PREFIX, REPO_ROOT
    CODE_DIR = Path(code_dir)
    shown = Path(shown_as) if shown_as else CODE_DIR
    CODE_PREFIX = prefix if prefix is not None else shown.name + "/"
    REPO_ROOT = repo_root if repo_root is not None else quote(shown.resolve().parent.as_posix(), safe=":/")


# ------------------------------------------------------------------ the code a recording ran
def _git(folder, *args):
    # optional locks off: reading a project's state never writes into its .git
    return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, timeout=120,
                          env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))


def fingerprint(code_dir):
    """What the code folder holds: each .py file's sha256 by its path in the folder, and its git commit when it is in
    a repository, with whether its files differ from that commit. fmap.py collect --code stores it in the recording."""
    code_dir = Path(code_dir)
    # line endings do not count: a Windows checkout and a git archive of one commit differ only in them
    # only the folder's own modules: the build reads nothing else (a venv, tests or build output below it do not count)
    files = {p.name: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in sorted(code_dir.glob("*.py"))}
    out = {"files": files}
    try:
        head = _git(code_dir, "rev-parse", "HEAD")
        if head.returncode == 0:
            out["commit"] = head.stdout.decode().strip()
            prefix = _git(code_dir, "rev-parse", "--show-prefix").stdout.decode().strip()
            changed = _git(code_dir, "status", "--porcelain", "--", ".").stdout.decode(errors="replace").splitlines()
            out["dirty"] = any(line[3:].strip().strip('"') in {prefix + f for f in files} for line in changed)
    except (OSError, subprocess.SubprocessError):
        pass
    return out


def drift(recorded, code_dir):
    """The files the recording ran that now read differently in code_dir, or are gone. Line numbers on the page come
    from code_dir, so any of these puts a recorded line next to the wrong code."""
    now = fingerprint(code_dir)["files"]
    return sorted(k for k, h in (recorded.get("files") or {}).items() if now.get(k) != h)


def code_at(code_dir, commit, into):
    """The code folder as it was at a commit, taken out of git into the folder `into`; returns the copy's folder."""
    code_dir = Path(code_dir).resolve()
    try:
        pre = _git(code_dir, "rev-parse", "--show-prefix")
    except OSError:
        raise SystemExit("--code-at needs git on the PATH")
    if pre.returncode:
        raise SystemExit(f"--code-at needs --code to be inside a git repository: {code_dir}")
    prefix = pre.stdout.decode().strip()
    top = _git(code_dir, "rev-parse", "--show-toplevel").stdout.decode().strip()   # archive paths count from the top
    tar = _git(top, "archive", "--format=tar", commit, *([prefix.rstrip("/")] if prefix else []))
    if tar.returncode:
        raise SystemExit(f"git archive {commit} failed: " + tar.stderr.decode(errors="replace").strip())
    root = Path(into).resolve()
    with tarfile.open(fileobj=io.BytesIO(tar.stdout)) as t:
        for m in t.getmembers():
            # regular files and folders inside the copy only; a link, or a name that leads outside, is left out
            if not (m.isfile() or m.isdir()) or not (root / m.name).resolve().is_relative_to(root):
                continue
            try:
                t.extract(m, into, filter="data")
            except TypeError:                              # Python without extraction filters
                t.extract(m, into)
    return Path(into) / prefix


def arrives_next(frames, moments, wid, into=""):
    """A value made at one step and read at the next (a tool's result going back to a model, a file read on the next
    round): its arrow carries it at the step that reads it. At the step that made it, the arrow is off and says when
    it goes. into: the block that reads it, for that sentence."""
    made = [fr["wires"].get(wid) for fr in frames]
    for i, fr in enumerate(frames):
        before = made[i - 1] if i else None
        if before and before.get("state") == "on":
            fr["wires"][wid] = dict(before, made_at=i - 1)
        elif made[i] and made[i].get("state") == "on":
            fr["wires"][wid] = Run.OFF("Made at this step and read at the next: it goes" + (f" into {into}" if into else "")
                                       + " at " + (moments[i + 1]["label"] if i + 1 < len(moments) else "the next step") + ".")


# ------------------------------------------------------------------ masks: long machine paths become labelled words
MACHINE_NAME = "‹masked: the name of a variable of the machine's environment›"
MACHINE_VALUE = "‹masked: its value›"


def mask_recording(raw, masks=(), patterns=(), env_functions=(), env_keep=(), env_pairs=(("k", "v"), ("key", "value"))):
    """The recording with machine paths replaced by labelled words, and a machine environment's variables masked.
    masks: (path, word) pairs the spec names; the user's home and its temporary folder are added here.
    patterns: (regex, replacement) pairs run over the text after the paths.
    env_functions: functions whose line records hold a machine environment, one (name, value) pair of locals at a
    time (env_pairs names those locals); a name that starts with one of env_keep is the program's own and stays."""
    masks = list(masks)
    home = re.search(r"C:\\\\Users\\\\[^\\\\\"]+", raw)
    if home:
        user = home.group(0).replace("\\\\", "\\")
        masks += [(user + "\\AppData\\Local\\Temp", "‹temp›"), (user, "‹home›")]
    masks.sort(key=lambda m: -len(m[0]))
    for path, word in masks:
        for form in (path.replace("\\", "\\\\\\\\\\\\\\\\"), path.replace("\\", "\\\\\\\\"), path.replace("\\", "\\\\"), path.replace("\\", "/"), path):
            raw = raw.replace(form, word)
    for pattern, replacement in patterns:
        raw = re.sub(pattern, replacement, raw)
    raw = re.sub(r"C:\\+Users\\+[A-Za-z0-9_.~-]+", "‹home›", raw)          # a path cut short inside a printed object
    rec = json.loads(raw)
    env_keep = tuple(env_keep)
    for sc in rec["scenarios"]:
        for t in sc["trace"]:
            if "frame" in t and t["fn"] in env_functions:
                mine = True
                for ev in t["lines"]:
                    if len(ev) > 1:
                        for name_var, value_var in env_pairs:
                            if isinstance(ev[1].get(name_var), str):
                                mine = ev[1][name_var].startswith(env_keep)
                            if not mine:
                                if name_var in ev[1]:
                                    ev[1][name_var] = MACHINE_NAME
                                if value_var in ev[1]:
                                    ev[1][value_var] = MACHINE_VALUE
    return rec


# ------------------------------------------------------------------ meanings of fields, parameters, ids and words
def load_meanings(path):
    """The meanings file, if there is one. A term written "word (other/another)" also stands under each short word."""
    d = {"fields": {}, "params": {}, "ids": {}, "terms": {}}
    if path and Path(path).is_file():
        d.update(json.loads(Path(path).read_text(encoding="utf-8")))
    d.pop("unsure", None)
    for word, means in list(d["terms"].items()):
        inside = re.search(r"^(.*?)\s*\((.+)\)$", word)
        if inside:                           # the short words mean the same
            for alias in [inside.group(1)] + inside.group(2).split("/"):
                d["terms"].setdefault(alias.strip(), means)
    return d


# ------------------------------------------------------------------ line numbers, read from the code
def lines(mod):
    if mod not in SRC:
        SRC[mod] = (CODE_DIR / f"{mod}.py").read_text(encoding="utf-8").splitlines()
        TREES[mod] = ast.parse("\n".join(SRC[mod]))
    return SRC[mod]


def fn_line(name):
    mod, func = name.split(".", 1)
    lines(mod)
    for node in ast.walk(TREES[mod]):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == func.split(".")[-1]:
            return node.lineno
    raise SystemExit(f"no function {name}")


def src(name):
    """Where a block's code starts: the function (module.function, or module.Class.method)."""
    return {"path": path_of(name.split('.')[0]), "line": fn_line(name), "fn": name}


def fn_node(name):
    mod, rest = name.split(".", 1)
    lines(mod)
    node = TREES[mod]
    for part in rest.split("."):
        node = next(n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name == part)
    return node


def fn_at(mod, line):
    """The function (or method) of a module that holds a line."""
    lines(mod)
    best = None

    def walk(node, prefix):
        nonlocal best
        for n in getattr(node, "body", []):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.lineno <= line <= n.end_lineno:
                name = prefix + n.name
                if isinstance(n, ast.ClassDef):
                    walk(n, name + ".")
                else:
                    best = name
    walk(TREES[mod], "")
    return f"{mod}.{best}" if best else None


def code_of(name):
    """What the page shows of one function: its signature, its own note, its lines, which of them are statements."""
    if name in CODE:
        return CODE[name]
    mod = name.split(".")[0]
    node, text = fn_node(name), lines(mod)
    is_fn = not isinstance(node, ast.ClassDef)
    doc = ast.get_docstring(node) or ""
    body = node.body[0].lineno
    params = []
    if is_fn:
        a = node.args
        plain_args = a.posonlyargs + a.args
        defaults = [None] * (len(plain_args) - len(a.defaults)) + list(a.defaults)
        for arg, default in list(zip(plain_args, defaults)) + list(zip(a.kwonlyargs, a.kw_defaults)):
            params.append({"name": arg.arg, "type": ast.unparse(arg.annotation) if arg.annotation else "",
                           "default": ast.unparse(default) if default is not None else None})
        for star, arg in (("*", a.vararg), ("**", a.kwarg)):
            if arg:
                params.append({"name": arg.arg, "type": star + (ast.unparse(arg.annotation) if arg.annotation else ""), "default": None})
    stmts = sorted({n.lineno for n in ast.walk(node) if isinstance(n, ast.stmt) and n is not node
                    and not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str))})
    names = {p["name"] for p in params} | {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    CODE[name] = {"path": path_of(mod), "name": name, "first": node.lineno, "last": node.end_lineno, "kind": "function" if is_fn else "class",
                  "sig": "\n".join(text[node.lineno - 1:body - 1]) or text[node.lineno - 1], "doc": doc, "params": params,
                  "ret": ast.unparse(node.returns) if is_fn and node.returns else "", "src": text[node.lineno - 1:node.end_lineno], "stmts": stmts,
                  "_names": names, "_node": node}
    return CODE[name]


def statement_at(node, line):
    """The innermost statement of a function that covers a line."""
    best = None
    for n in ast.walk(node):
        if isinstance(n, ast.stmt) and n is not node and n.lineno <= line <= n.end_lineno:
            if best is None or (n.end_lineno - n.lineno) <= (best.end_lineno - best.lineno):
                best = n
    return best


def at(name, find=None, nth=0):
    """One line of the program's code: by function and a text on the line, or the function as a whole (its first line,
    marked whole: the page then says it names the function, not a line that sends or takes a value).
    name is module.function, or a module alone (then the text is searched in the whole module)."""
    mod = name.split(".")[0]
    text = lines(mod)
    try:
        c = code_of(name) if "." in name else None
    except StopIteration:
        c = None
    if find is None:
        line = c["first"]
    else:
        hits = [n for n, t in enumerate(text, 1) if find in t]
        inside = [n for n in hits if c and c["first"] <= n <= c["last"]]
        chosen = inside or hits
        if not chosen:
            MISSING.append((name, find))
            return None
        line = chosen[min(nth, len(chosen) - 1)]
        if c and text[line - 1].strip().startswith("#"):
            # text found in a comment: the line meant is the statement under it, which is the one that runs
            after = [n for n in c["stmts"] if n > line]
            line = after[0] if after else line
    fn = fn_at(mod, line)
    if fn:
        try:
            code_of(fn)
        except StopIteration:
            fn = None
    d = {"fn": fn, "path": path_of(mod), "line": line, "text": text[line - 1].strip()}
    if find is None:
        d["whole"] = True        # the function as a whole: its first line, not a line that handles a value
    return d


def step(text, mod=None, find=None, nth=None):
    """One step of a block: its words, and the line it stands for (the function's first line, or the line of that
    function holding find; nth picks among several). A step without mod is a step of something not in the code."""
    if mod is None:
        return {"text": text, "line": None}
    if find is None:
        return {"text": text, "line": fn_line(mod), "path": path_of(mod.split('.')[0])}
    hits = [n for n, line in enumerate(lines(mod.split(".")[0]), 1) if find in line]
    try:
        node = fn_node(mod)
        inside = [n for n in hits if node.lineno <= n <= node.end_lineno]
    except StopIteration:
        inside = []
    if len(inside) > 1 and nth is None:                # chosen by the spec when it gives nth, 0 included
        TIES.append((mod, find, inside))
    chosen = inside or hits
    if chosen:
        return {"text": text, "line": chosen[min(nth or 0, len(chosen) - 1)], "path": path_of(mod.split('.')[0])}
    MISSING.append((mod, find))
    return {"text": text, "line": None}


# ------------------------------------------------------------------ values
def code_words():
    """Every piece of fixed text written in the program's code, with the constant or function that holds it."""
    found = []
    for path in sorted(CODE_DIR.glob("*.py")):
        mod = path.stem
        try:
            tree_ = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        owner = {}
        for node in ast.walk(tree_):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                tg = node.targets[0] if isinstance(node, ast.Assign) else node.target
                name = tg.id if isinstance(tg, ast.Name) else None
                if name and node.value is not None:
                    for sub in ast.walk(node.value):
                        owner.setdefault(id(sub), name)
        lookups = set()
        for node in ast.walk(tree_):
            if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load):
                lookups.add(id(node.slice))
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("get", "pop") and node.args:
                lookups.add(id(node.args[0]))
            elif isinstance(node, ast.Compare) and any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
                lookups.add(id(node.left))
        for node in ast.walk(tree_):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in lookups:
                for piece in re.split(r"\{[^{}]*\}", node.value):
                    piece = piece.strip()
                    if len(piece) >= 16:
                        found.append((piece, mod, node.lineno, owner.get(id(node))))
    found.sort(key=lambda f: -len(f[0]))
    return found


def text_spans(text, srcs):
    """The parts of one long text: the program's fixed words first, then words from each source of srcs, in its order.
    A source marked {"first": True} is matched before the program's words: text that another party wrote, even where
    the code under study holds a copy of it (a server's own instructions, read in a client's prompt)."""
    global CODE_WORDS
    if CODE_WORDS is None:
        CODE_WORDS = code_words()
    taken = [False] * len(text)
    spans = []

    def place(a, b, kind, where):
        if any(taken[a:b]):
            return
        for i in range(a, b):
            taken[i] = True
        spans.append([a, b, kind, where])

    def from_sources(kinds):
        for kind in kinds:
            for piece in sorted((t for t in srcs[kind]["text"] if len(t) >= 8), key=len, reverse=True):
                at_ = text.find(piece)
                while at_ >= 0:
                    place(at_, at_ + len(piece), kind, None)
                    at_ = text.find(piece, at_ + len(piece))

    from_sources([k for k in srcs if srcs[k].get("first")])
    # a sentence written in two templates goes to the template that holds most of this text
    hits = [(piece, mod, line, name) for piece, mod, line, name in CODE_WORDS if piece in text]
    # and words found in two files go to the file that holds most of this text: the one that wrote it
    score, by_mod = {}, {}
    for piece, mod, line, name in hits:
        score[(mod, line)] = score.get((mod, line), 0) + len(piece) * text.count(piece)
        by_mod[mod] = by_mod.get(mod, 0) + len(piece) * text.count(piece)
    hits.sort(key=lambda h: (-by_mod[h[1]], -score[(h[1], h[2])], -len(h[0])))
    for piece, mod, line, name in hits:
        at_ = text.find(piece)
        while at_ >= 0:
            place(at_, at_ + len(piece), "code", f"{path_of(mod)}:{line}" + (f" ({name})" if name else ""))
            at_ = text.find(piece, at_ + len(piece))
    from_sources([k for k in srcs if not srcs[k].get("first")])
    # neighbouring code parts from the same place read as one
    spans.sort()
    merged = []
    for sp in spans:
        if merged and merged[-1][2] == sp[2] == "code" and merged[-1][3] == sp[3] and not text[merged[-1][1]:sp[0]].strip():
            merged[-1][1] = sp[1]
        else:
            merged.append(sp)
    return merged


def note_texts(v, srcs):
    for _k, x in leaves(v):
        if isinstance(x, str) and (len(x) >= READ_LONG or x.count("\n") >= 3) and x not in TEXTS:
            TEXTS[x] = text_spans(x, srcs)


def leaves(v, key=None):
    if isinstance(v, dict):
        for k, x in v.items():
            yield from leaves(x, k)
    elif isinstance(v, list):
        for x in v:
            yield from leaves(x, key)
    else:
        yield key, v


def marks_of(v, srcs, skip=()):
    """Which parts of a value came from a source outside the code: path in the value -> the source's name."""
    m = {}

    def walk(x, path, key):
        if isinstance(x, dict):
            for k, y in x.items():
                walk(y, path + "/" + k, k)
        elif isinstance(x, list):
            for i, y in enumerate(x):
                walk(y, path + "/" + str(i), key)
        elif isinstance(x, str) and ID_PATTERN and re.fullmatch(ID_PATTERN, x):
            return                                   # an id is the program's own, whoever repeats it
        else:
            for origin in srcs:
                if origin in skip:
                    continue
                s = srcs[origin]
                if (isinstance(x, str) and len(x) >= 3 and x in s["text"]) or (
                        isinstance(x, (int, float)) and not isinstance(x, bool) and key in s["num"] and s["num"][key] == x):
                    m[path] = origin
                    break
    walk(v, "", None)
    return m


def size(v, noun=None):
    if isinstance(v, str):
        return f"{len(v)} characters"
    if isinstance(v, list):
        n = noun or "item"
        return f"{len(v)} {n}{'' if len(v) == 1 else 's'}"
    if isinstance(v, dict):
        return f"{len(v)} field{'' if len(v) == 1 else 's'}"
    return ""


def clean(v):
    """A recorded value as the page shows it: bytes as text, callables by name; the spec's CLEAN hook first."""
    if isinstance(v, dict):
        if CLEAN is not None:
            shown = CLEAN(v)
            if shown is not None:
                # the spec shows this kind of recorded object in another form: the page lists each kind once, with this example
                kind = str(v.get("__class__") or next((k.strip("_") for k in v if k.startswith("__")), "a record"))
                brief = lambda x: (lambda t: t if len(t) <= 160 else t[:157] + "...")(json.dumps(x, ensure_ascii=False, default=str))  # noqa: E731
                SHOWN_AS.setdefault(kind, {"kind": kind, "was": brief(v), "shown": brief(shown)})
                return shown
        if "__bytes__" in v:
            return v["__bytes__"] if v["__bytes__"] is not None else f"‹{v['length']} bytes, not text›"
        if "__callable__" in v:
            return "a function: " + v["__callable__"]
        return {k: clean(x) for k, x in v.items()}
    if isinstance(v, list):
        return [clean(x) for x in v]
    return v


NUM = "\ue000"       # in the page's data: the text after it is a number or a field name the browser must not change
_INTKEY = re.compile(r"(0|[1-9]\d{0,9})\Z")


def exact(v):
    """A value as the page's data can hold it without the browser showing something else: a browser reads the data as
    JSON, where NaN and the infinities do not exist, a whole number beyond 2**53 is rounded, and fields named like
    whole numbers move to the front in number order. Each of these is kept as text behind NUM, which the page shows
    as the number or the name it is."""
    if isinstance(v, float):
        return v if v == v and abs(v) != float("inf") else NUM + ("NaN" if v != v else "Infinity" if v > 0 else "-Infinity")
    if isinstance(v, int) and not isinstance(v, bool):
        return v if abs(v) <= 9007199254740991 else NUM + str(v)
    if isinstance(v, list):
        new = [exact(x) for x in v]
        return v if all(a is b for a, b in zip(new, v)) else new
    if isinstance(v, dict):
        ints = {k for k in v if isinstance(k, str) and _INTKEY.match(k) and int(k) < 4294967295}
        moved = bool(ints) and list(v) != sorted(ints, key=int) + [k for k in v if k not in ints]
        new = {(NUM + k if moved and k in ints else k): exact(x) for k, x in v.items()}
        return v if not moved and all(new[k] is v[k] for k in v) else new
    return v


def _fp(v):
    """A value's fingerprint, field order included."""
    return hashlib.blake2b(json.dumps(v, ensure_ascii=False, separators=(",", ":"), default=str, sort_keys=not ORDER).encode("utf-8"), digest_size=8).digest()


class Picked(dict):
    """Some fields of a larger record; left: the fields left out, which the page names so the value is not taken for the whole."""
    left: list = []


def pick(d, *keys):
    p = Picked({k: d[k] for k in keys if k in d})
    p.left = [k for k in d if k not in keys] if isinstance(d, dict) else []
    return p


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


# ------------------------------------------------------------------ steps anchored to lines
def anchor(pipes):
    """Give every block its id, and every step that names a line the function, the statement and the lines it covers."""
    anchors = {}
    for pl in pipes.values():
        for bid, b in pl["blocks"].items():
            b["id"] = bid
            if b.get("src", {}).get("fn"):
                code_of(b["src"]["fn"])
            for st in b.get("does", []):
                if st.get("line") and mod_of(st.get("path", "")):
                    mod = mod_of(st["path"])
                    fn = fn_at(mod, st["line"])
                    if not fn:
                        continue
                    c = code_of(fn)
                    st["fn"] = fn
                    if st["line"] == c["first"]:
                        st["whole"], st["a"], st["b"], st["probe"] = True, c["first"], c["last"], [c["first"], c["last"]]
                        continue
                    node = statement_at(c["_node"], st["line"])
                    if node is None:                                                    # a comment: the step is the statement under it
                        after = [n for n in c["stmts"] if n >= st["line"]]
                        node = statement_at(c["_node"], after[0]) if after else None
                        if node is not None:                                            # and the page names that line
                            st["line"] = node.lineno
                    st["a"] = node.lineno if node else st["line"]
                    if node is not None and isinstance(node, (ast.If, ast.For, ast.While)) and st["line"] < node.body[0].lineno:
                        st["probe"] = [node.lineno, node.body[0].lineno - 1]             # the condition or the loop's head ran
                        st["branch"] = {"kind": "loop" if isinstance(node, (ast.For, ast.While)) else "if", "at": node.body[0].lineno, "to": node.body[-1].end_lineno}
                    else:
                        st["probe"] = [st["a"], node.end_lineno if node else st["line"]]
                    anchors.setdefault(fn, set()).add(st["a"])
    for pl in pipes.values():
        for b in pl["blocks"].values():
            for st in b.get("does", []):
                if st.get("fn") and not st.get("whole"):
                    c = CODE[st["fn"]]
                    later = [a for a in anchors[st["fn"]] if a > st["a"]]
                    st["b"] = max(st["probe"][1], (min(later) - 1) if later else c["last"])
                if st.get("fn"):
                    c = CODE[st["fn"]]
                    st["reads"] = sorted({n.id for n in ast.walk(c["_node"]) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
                                          and st["a"] <= n.lineno <= st["b"] and n.id in c["_names"]})


# ------------------------------------------------------------------ how a wire carries its value
def via(how, word, carrier=None, out=None, into=None, note=None):
    """how: memory, file or process (the line style); word: how, in words; carrier: what holds the value on its way;
    out / into: the lines that send and take it (at(...)); note: a sentence more."""
    d = {"how": how, "word": word, "carrier": carrier, "out": out, "in": into, "note": note}
    return {k: v for k, v in d.items() if v}


DEFAULT_VIA = via("memory", "handed on inside one call: a variable, an argument or a return value")


def attach_via(pipes, table):
    for pl in pipes.values():
        for w in pl["wires"]:
            w["via"] = table.get((pl["id"], w["id"])) or table.get(w["id"]) or DEFAULT_VIA


# ------------------------------------------------------------------ where a returned value goes, read from the code
def targets_of(node):
    """The names a statement gives a value to."""
    found = []
    tg = []
    if isinstance(node, ast.Assign):
        tg = node.targets
    elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        tg = [node.target]
    elif isinstance(node, (ast.For, ast.AsyncFor)):
        tg = [node.target]
    elif isinstance(node, (ast.With, ast.AsyncWith)):
        tg = [i.optional_vars for i in node.items if i.optional_vars is not None]
    def base(t):
        if isinstance(t, (ast.Tuple, ast.List)):
            return [x for e in t.elts for x in base(e)]
        while isinstance(t, (ast.Subscript, ast.Attribute, ast.Starred)):      # done[name] = ...: the value is kept in done
            t = t.value
        return [t.id] if isinstance(t, ast.Name) else []
    for t in tg:
        found += base(t)
    head_end = node.body[0].lineno - 1 if hasattr(node, "body") and isinstance(getattr(node, "body"), list) and node.body else node.end_lineno
    found += [n.target.id for n in ast.walk(node) if isinstance(n, ast.NamedExpr) and isinstance(n.target, ast.Name) and n.lineno <= head_end]
    return list(dict.fromkeys(found))


def uses_after(fn, line, names=None):
    """The later lines of a function that read the names set on one of its lines."""
    try:
        c = code_of(fn)
    except StopIteration:
        return []
    node = statement_at(c["_node"], line)
    if node is None:
        return []
    names = names or targets_of(node)
    if not names:
        return []
    start = node.lineno if isinstance(node, (ast.For, ast.AsyncFor, ast.With, ast.AsyncWith, ast.If, ast.While)) else node.end_lineno
    text = lines(fn.split(".")[0])
    found = sorted({n.lineno for n in ast.walk(c["_node"]) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in names and n.lineno > start})
    return [{"fn": fn, "path": c["path"], "line": n, "text": text[n - 1].strip()} for n in found]


def _is_call_of(expr, callee):
    """Whether an expression is the call of that function itself (awaited or not), not a call that holds it."""
    expr = expr.value if isinstance(expr, ast.Await) else expr
    name = (callee or "").split(".")[-1]
    return isinstance(expr, ast.Call) and (not name or ast.unparse(expr.func).split(".")[-1] == name)


def to_of(frm, callee=None):
    """The line that called a function, and what that line does with what comes back. callee: the function called."""
    if not frm or not (CODE_DIR / f"{frm['mod']}.py").is_file():
        return None
    mod, line = frm["mod"], frm["line"]
    text = lines(mod)
    fn = fn_at(mod, line)
    d = {"fn": fn, "path": path_of(mod), "line": line, "text": text[line - 1].strip()}
    if not fn:
        # module level (a script's main block): what the statement does, without later uses inside a function
        node = statement_at(ast.parse("\n".join(text)), line)
        names = targets_of(node) if node is not None else []
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and names:
            d["how"], d["names"] = "kept", [ast.unparse(t) for t in (node.targets if isinstance(node, ast.Assign) else [node.target])]
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            d["how"] = "dropped" if _is_call_of(node.value, callee) else "inplace"
        elif isinstance(node, (ast.If, ast.While, ast.Assert)):
            d["how"] = "tested"
        else:
            d["how"] = "inplace"
        return d
    try:
        c = code_of(fn)
    except StopIteration:
        d["fn"] = None
        return d
    node = statement_at(c["_node"], line)
    names = targets_of(node) if node is not None else []
    if "<lambda>" in frm.get("fn", ""):
        d["how"], d["fn"] = "lambda", None
    elif isinstance(node, ast.Return):
        inner = node.value.value if isinstance(node.value, ast.Await) else node.value
        name = (callee or "").split(".")[-1]
        # what the return expression does with the call's value, said by where the call sits in it:
        # returned  `return f()` (also as one branch of `a if c else b`): handed straight on
        # part      `return f()["x"]`, `return f().x`: one part of it is handed on
        # passed    `return g(f())`: given to g, and what g gives back is handed on
        # wrapped   `return {"x": f()}`, `return [f(), y]`: put inside a larger value
        # used      anything else (`return f() + 1`, `return f() or d`): used to work out the return value
        is_it = lambda e: isinstance(e, ast.Call) and (not name or ast.unparse(e.func).split(".")[-1] == name)  # noqa: E731
        top = inner.body if isinstance(inner, ast.IfExp) and is_it(inner.body) else inner.orelse if isinstance(inner, ast.IfExp) and is_it(inner.orelse) else inner
        parent = {id(ch): nd for nd in ast.walk(top) if nd is not None for ch in ast.iter_child_nodes(nd)} if top is not None else {}
        call = next((nd for nd in ast.walk(top) if is_it(nd)), None) if top is not None else None
        if call is None or call is top:
            d["how"] = "returned" if call is top else "used"
        else:
            up, node_ = parent.get(id(call)), call
            while isinstance(up, (ast.Subscript, ast.Attribute)) and up.value is node_:
                node_, up = up, parent.get(id(up))
            if node_ is top:
                d["how"], d["part"] = "part", ast.unparse(top)[len(ast.unparse(call)):]
            elif node_ is call and isinstance(up, ast.Call) and call is not up.func:
                d["how"], d["into"] = "passed", ast.unparse(up.func)
            elif isinstance(up, (ast.Dict, ast.List, ast.Tuple, ast.Set)) or (isinstance(up, ast.keyword) and isinstance(parent.get(id(up)), ast.Call) and ast.unparse(parent[id(up)].func) == "dict"):
                d["how"] = "wrapped"
            else:
                d["how"] = "used"
    elif names and not isinstance(node, (ast.For, ast.AsyncFor)):
        shown = [ast.unparse(t) for t in (node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, (ast.AnnAssign, ast.AugAssign)) else [])]
        d["how"], d["names"] = "kept", shown or names
        d["uses"] = uses_after(fn, line, names)
    elif isinstance(node, ast.Expr) and isinstance(node.value, (ast.Call, ast.Await)):
        # dropped only when the statement is the call itself; `rows.append({**f()})` uses the value on the spot
        d["how"] = "dropped" if _is_call_of(node.value, callee) else "inplace"
    elif isinstance(node, (ast.If, ast.While, ast.Assert)):
        d["how"] = "tested"
    else:
        d["how"] = "inplace"
    return d


# ------------------------------------------------------------------ one recorded scenario
def pid_of(t):
    return (t.get("seq") or t["frame"]).split("-")[0]


class Run:
    """One scenario of the recording, and the ways to reach its records and to store its values.
    sc: the scenario as recorded ({"key", "trace", ...}); calls are records with "seq", line records have "frame".
    srcs: set by the spec before it stores values: {source name: {"text": set of str, "num": {field: number}}},
    in the order a value's parts are matched against them."""

    def __init__(self, sc):
        self.sc = sc
        self.key = sc["key"]
        self.tr = sorted((t for t in sc["trace"] if "seq" in t), key=lambda t: t["began"])
        self.frs = sorted((t for t in sc["trace"] if "frame" in t), key=lambda t: t["began"])
        self.seq_fn = {t["seq"]: t["fn"] for t in self.tr}
        self.srcs = {}
        self._seen = None

    # ---- is a value the page shows one the recorder took?
    def _index(self):
        """Fingerprints of every value in this run's recording and of every part of one (field order included), the
        recorded texts, and the same for what was kept of the run beside the recording (the scenario's other fields)."""
        seen, kept, texts = set(), set(), []

        def walk(v, into):
            into.add(_fp(v))
            if isinstance(v, dict):
                for x in v.values():
                    walk(x, into)
            elif isinstance(v, list):
                for x in v:
                    walk(x, into)
            elif isinstance(v, str) and len(v) >= 16 and into is seen:
                texts.append(v)
        for t in self.sc["trace"]:
            walk(clean(t), seen)
        for k, x in self.sc.items():
            if k != "trace":
                walk(clean(x), kept)
        self._seen, self._kept, self._texts = seen, kept, "\x00".join(texts)

    def prov(self, v):
        """Where a value the page shows comes from, found by comparing it with the recording:
        "rec"    the recorder took it in this run: a recorded value or a part of one, as it was
        "cut"    a passage of a recorded text
        "parts"  put together by the spec from recorded values: every part was recorded, the whole was not
        "kept"   not recorded, but found in what was kept of the run beside the recording (or made of such parts)
        "made"   holds something found in neither: written or computed by the spec"""
        if self._seen is None:
            self._index()
        f = _fp(v)
        if f in self._seen:
            return "rec"
        if isinstance(v, (dict, list)):
            sub = {self.prov(x) for x in (v.values() if isinstance(v, dict) else v)}
            if "made" in sub:
                return "made"
            if "kept" in sub:
                return "kept"
            return "rec" if isinstance(v, Picked) and sub <= {"rec"} else "parts"
        if isinstance(v, str) and len(v) >= 8 and v in self._texts:
            return "cut"
        return "kept" if f in self._kept else "made"

    # ---- the recording
    def calls(self, fn, run=None, phase=None):
        return [t for t in self.tr if t["fn"] == fn and (run is None or t["run"] == run) and (phase is None or t["phase"] == phase)]

    def one(self, fn, run=None, phase=None, nth=0):
        found = self.calls(fn, run, phase)
        if len(found) <= nth:
            raise SystemExit(f"{self.key}: no call {fn} run={run} phase={phase} nth={nth}")
        return found[nth]

    def A(self, rec, *names):
        """A call's arguments as the page shows them (all, or those named)."""
        return clean({k: v for k, v in rec["args"].items() if k not in HIDDEN_NAMES and (not names or k in names)})

    def R(self, rec):
        """What a call returned, as the page shows it."""
        return clean(rec.get("returned"))

    def FR(self, fn, within=None, nth=0):
        """A line record of a function that was not recorded as a call: the nth one that ran inside another call."""
        found = [f for f in self.frs if f["fn"] == fn and (within is None or (pid_of(f) == pid_of(within) and f["began"] >= within["began"] - 1e-6 and f["ended"] <= within["ended"] + 1e-6))]
        return found[nth] if len(found) > nth else None

    def pick_frame(self, g, X):
        if "frame" in X and X["fn"] == g:
            return X
        cand = [f for f in self.frs if f["fn"] == g and pid_of(f) == pid_of(X)]
        if "seq" in X and X["fn"] == g:
            own = [f for f in cand if f.get("top") == X["seq"]]
            if own:
                return own[0]
        xb, xe = X["began"], X.get("ended", X["began"])
        inner = [f for f in cand if f["began"] >= xb - 1e-6 and f["ended"] <= xe + 1e-6]
        if inner:
            return inner[0]
        outer = [f for f in cand if f["began"] <= xb + 1e-6 and f["ended"] >= xe - 1e-6]
        return outer[-1] if outer else None

    def reg(self, f):
        key = self.key + "/" + f["frame"]
        if key not in FKEY:
            FKEY[key] = "f" + str(len(FKEY))
            FRAMES[FKEY[key]] = {"fn": f["fn"], "cut": bool(f.get("cut")),
                                 "ev": [[ev[0], {k: self.val(clean(v)) for k, v in ev[1].items() if k not in HIDDEN_NAMES}] if len(ev) > 1 else [ev[0]] for ev in f["lines"]]}
        return FKEY[key]

    def ran_lines(self, fn):
        """The lines of fn that ran anywhere in this run; None where the recording has none of its lines."""
        mine = [f for f in self.frs if f["fn"] == fn]
        return {ev[0] for f in mine for ev in f["lines"]} if mine else None

    def ran_uses(self, uses, fn):
        """Of a value's later uses in fn, those whose line ran in this run (all of them where that is not known)."""
        ran = self.ran_lines(fn)
        return [u for u in uses if ran is None or u["line"] in ran]

    def placed(self, a, within=None):
        """A place in the code with the line record that shows it, and whether the line ran. within: the recorded call
        the block stands for at this step; then the line must have run in that call or in the caller around it, not merely somewhere in the run,
        or the page would show a line that handled another value as the one that handled this one."""
        if not a:
            return None
        d = dict(a)
        if a["fn"] and within is not None and (a["fn"] in TRACED or a["fn"] == within.get("fn")):
            # the line's function at this step: a frame inside the call's caller (the call itself, a helper, or a
            # sibling call the caller made with the value), or around the call, in the same process. The caller is
            # the smallest recorded frame or call around this one; where none is recorded, the call alone
            span = lambda t: (t["began"], t.get("ended", t["began"]))  # noqa: E731
            cb, ce = span(within)
            around = [t for t in self.frs + self.tr if t is not within and pid_of(t) == pid_of(within)
                      and span(t)[0] <= cb + 1e-6 and span(t)[1] >= ce - 1e-6 and span(t) != (cb, ce)]
            wb, we = min((span(t) for t in around), key=lambda x: x[1] - x[0], default=(cb, ce))
            near = lambda t: t["fn"] == a["fn"] and pid_of(t) == pid_of(within) and (  # noqa: E731
                t is within or (span(t)[0] >= wb - 1e-6 and span(t)[1] <= we + 1e-6)
                or (span(t)[0] <= cb + 1e-6 and span(t)[1] >= ce - 1e-6))
            fs = [t for t in self.frs if near(t)]
            if fs:
                f = next((t for t in fs if any(ev[0] == a["line"] for ev in t["lines"])), fs[0])
                d["fid"], d["ran"], d["scope"] = self.reg(f), any(ev[0] == a["line"] for ev in f["lines"]), "step"
            elif any(near(t) for t in self.tr):
                pass                                       # called there, but its lines are not recorded: not known
            elif a["fn"] in TRACED_LINES or a["fn"] in self.seq_fn.values() or a["fn"] in TRACED:
                d["ran"], d["scope"] = False, "step"       # followed by the recording, and not entered in this call
            return d
        if a["fn"]:
            mine = [f for f in self.frs if f["fn"] == a["fn"]]
            ran = [f for f in mine if any(ev[0] == a["line"] for ev in f["lines"])]
            if mine:
                d["fid"], d["ran"] = self.reg((ran or mine)[0]), bool(ran)
            elif a["fn"] in TRACED and a["fn"] not in self.seq_fn.values():
                # the recording follows this function, and in this run it was never entered: the line named in the
                # drawing is not the one that handled the value here
                d["ran"] = False
        return d

    def find_var(self, sbk, vid):
        v = VALS[vid]["v"]
        if not ((isinstance(v, (dict, list)) and len(json.dumps(v)) > 24) or (isinstance(v, str) and len(v) > 12)):
            return None
        for fn_, fid in (sbk.get("frames") or {}).items():
            for ev in FRAMES[fid]["ev"]:
                if len(ev) > 1:
                    for name, v in ev[1].items():
                        if v == vid:
                            return {"fn": fn_, "path": CODE[fn_]["path"], "line": ev[0], "name": name, "fid": fid}
        return None

    # ---- values and the scene's pieces
    def val(self, v, skip=()):
        """Store a value once; its id. skip: sources its parts are not to be marked as from."""
        p = self.prov(v)
        v = exact(v)
        marks = marks_of(v, self.srcs, skip)
        # field order is part of a value: two records that differ only in it are two values
        k = json.dumps(v, sort_keys=not ORDER) + json.dumps([marks, p], sort_keys=True)
        if k not in VKEY:
            VKEY[k] = "v" + str(len(VALS))
            VALS[VKEY[k]] = {"v": v, "marks": marks, **({} if p == "rec" else {"p": p})}
            note_texts(v, self.srcs)
        return VKEY[k]

    def P(self, name, type_, v=..., frm=None, note=None, skip=(), none=None, bad=False):
        """A port of a block: a value it received (in) or handed on (out)."""
        d = {"name": name, "type": type_}
        if v is not ...:
            d["val"] = self.val(v, skip)
            if getattr(v, "left", None):
                d["left"] = list(v.left)
        for key, x in (("from", frm), ("note", note), ("none", none)):
            if x:
                d[key] = x
        if bad:
            d["bad"] = True
        return d

    def W(self, v, sz=None, type_="", skip=()):
        """A wire that carried a value in this run."""
        d = {"state": "on", "val": self.val(v, skip), "size": sz if sz is not None else size(v), "type": type_}
        if getattr(v, "left", None):
            d["left"] = list(v.left)     # some fields of a larger record: the page names the rest
        return d

    @staticmethod
    def OFF(why):
        """A block or wire this run did not reach, with the reason."""
        return {"state": "off", "why": why}

    @staticmethod
    def bind(blocks, **recs):
        """Bind blocks that are on to the recorded call (or line record) they stand for."""
        for bid, rec in recs.items():
            if rec is not None and blocks.get(bid, {}).get("state") == "on":
                blocks[bid]["rec"] = rec


# ------------------------------------------------------------------ the pass after each scenario
def fill(run, scenes):
    """Every block bound to a recorded call: its real parameters, what it returned and where that went, its steps that
    ran, its lines; every port: where its value lives and which lines use it; every wire: the lines that send and take it."""
    tr, frs = run.tr, run.frs
    for pid, scene_ in scenes.items():
        bounds = {}                                        # step -> {block id: the recorded call it stands for}
        for mom, frame_ in enumerate(scene_["frames"]):
            bound = bounds[mom] = {}
            for bid, sb in frame_["blocks"].items():
                X = sb.pop("rec", None)
                if X is None:
                    continue
                bound[bid] = X
                bdef = PIPES[pid]["blocks"][bid]
                fn = X["fn"]
                c = code_of(fn)
                args = X.get("args", {})
                params = []
                for prm in c["params"]:
                    d = {"name": prm["name"], "type": prm["type"]}
                    if prm["name"] in args:
                        d["val"] = run.val(clean(args[prm["name"]]))
                    else:
                        d["none"] = "not passed: the default" + (f" {prm['default']}" if prm["default"] is not None else "") + " applies"
                    means = DICT["params"].get(fn, {}).get(prm["name"])
                    if means:
                        d["means"] = means
                    params.append(d)
                same = [t for t in (frs if "frame" in X else tr) if t["fn"] == fn]
                call = {"fn": fn, "params": params, "n": same.index(X) + 1, "of": len(same)}
                hop, last = X, None
                for _ in range(4):                                     # follow the value while each caller hands it straight on
                    t = to_of(hop.get("from"), hop.get("fn"))
                    if t is None:
                        break
                    t = run.placed(t) if t.get("fn") else t
                    if t.get("uses") and t.get("fn"):
                        t["uses"] = run.ran_uses(t["uses"], t["fn"])
                    for u in t.get("uses", []):
                        u["fid"] = t.get("fid")
                    if last is None:
                        call["to"] = t
                    else:
                        last["next"] = t
                    last = t
                    if t.get("how") != "returned" or not t.get("fn"):
                        break
                    up = run.pick_frame(t["fn"], hop)
                    if up is None or up is hop or not up.get("from"):
                        break
                    hop = up
                use = USE.get((pid, bid, "returns")) or USE.get((BASE.get(pid, pid), bid, "returns"))
                if use:
                    call["use"] = use
                caller = run.seq_fn.get(X.get("parent") if "seq" in X else X.get("top"))
                if caller and caller != fn:
                    call["caller"] = caller
                    try:
                        code_of(caller)
                    except StopIteration:
                        pass
                if "returned" in X or "ret" in X:
                    call["ret"] = {"type": c["ret"], "val": run.val(clean(X.get("returned", X.get("ret"))))}
                if X.get("raised"):
                    call["raised"] = X["raised"]
                sb["call"] = call
                took = []
                for i, st in enumerate(bdef.get("does", [])):
                    if not st.get("fn"):
                        if i in sb.get("took", []):
                            took.append(i)
                        continue
                    f = run.pick_frame(st["fn"], X)
                    if f is None:
                        if i in sb.get("took", []):
                            took.append(i)
                        continue
                    sb.setdefault("frames", {})[st["fn"]] = run.reg(f)
                    ran = {ev[0] for ev in f["lines"]}
                    if any(st["probe"][0] <= n <= st["probe"][1] for n in ran):
                        took.append(i)
                if fn not in sb.get("frames", {}):
                    f = run.pick_frame(fn, X)
                    if f is not None:
                        sb.setdefault("frames", {})[fn] = run.reg(f)
                if "took" in sb and sorted(sb["took"]) != took:   # only where the spec wrote which steps it expects
                    MISMATCH.append((run.key, pid, mom, bid, sorted(sb.get("took", [])), took))
                sb["took"] = took
            for bid, sb in frame_["blocks"].items():
                for side in ("in", "out"):
                    for port in sb.get(side, []):
                        known = WHERE.get((pid, bid, port["name"])) or WHERE.get((BASE.get(pid, pid), bid, port["name"]))
                        use = USE.get((pid, bid, port["name"]))
                        if use:
                            port["use"] = use
                        if known:
                            port["where"] = known[0]
                            if known[1]:
                                port["at"] = run.placed(known[1])
                        elif "val" in port:
                            found = run.find_var(sb, port["val"])
                            if found:
                                port["auto"] = found
                        spot = port.get("at") or port.get("auto")
                        if side == "in" and spot and spot.get("fn"):
                            later = run.ran_uses(uses_after(spot["fn"], spot["line"], [spot["name"]] if spot.get("name") else None), spot["fn"])
                            if later:
                                port["uses"] = [{**u, "fid": spot.get("fid")} for u in later]
            for w in PIPES[pid]["wires"]:
                ws = frame_["wires"].get(w["id"])
                if not ws or ws.get("state") != "on":
                    continue
                for end in ("out", "in"):
                    if w["via"].get(end):
                        # a value read a step after it was made (arrives_next) was sent at that earlier step
                        at_step = bounds.get(ws.get("made_at"), bound) if end == "out" else bound
                        ws.setdefault("at", {})[end] = run.placed(w["via"][end], at_step.get(w["from"] if end == "out" else w["to"]))
                made = scene_["frames"][ws["made_at"]] if ws.get("made_at") is not None else frame_
                src_b, dst_b = made["blocks"].get(w["from"], {}), frame_["blocks"].get(w["to"], {})
                auto = {}
                ret = (src_b.get("call") or {}).get("ret")
                if ret and ret["val"] == ws["val"]:
                    auto["out"] = {"ret": True, "fn": src_b["call"]["fn"]}
                else:
                    found = run.find_var(src_b, ws["val"])
                    if found:
                        auto["out"] = found
                prm = next((p for p in (dst_b.get("call") or {}).get("params", []) if p.get("val") == ws["val"]), None)
                if prm:
                    auto["in"] = {"param": prm["name"], "fn": dst_b["call"]["fn"]}
                else:
                    found = run.find_var(dst_b, ws["val"])
                    if found:
                        auto["in"] = found
                if auto:
                    ws["auto"] = auto


# ------------------------------------------------------------------ the whole build
def build(spec, recording, viewer, font, out, meanings=None, masked_out=None, why=False):
    """Build the page from a spec module (see fmap.py for what it defines). Returns the page's data."""
    global PIPES, BASE, VIA, WHERE, USE, DICT, ID_PATTERN, HIDDEN_NAMES, READ_LONG, CLEAN, DEFAULT_VIA, CODE_PREFIX, REPO_ROOT, PATHS, ORDER
    opt = lambda name, default=None: getattr(spec, name, default)  # noqa: E731
    CODE_PREFIX = opt("CODE_PREFIX", CODE_PREFIX)
    PATHS = dict(opt("PATHS", {}))
    REPO_ROOT = opt("REPO_ROOT", REPO_ROOT)
    ID_PATTERN, HIDDEN_NAMES = opt("ID_PATTERN"), tuple(opt("HIDDEN_NAMES", ()))
    READ_LONG, CLEAN, DEFAULT_VIA = opt("READ_LONG", READ_LONG), opt("clean_value"), opt("DEFAULT_VIA", DEFAULT_VIA)

    raw = Path(recording).read_text(encoding="utf-8")
    ran = json.loads(raw).get("code")
    if ran and CODE_DIR is not None:
        moved = drift(ran, CODE_DIR)
        if moved:
            hint = (f" Build from the commit it ran with --code-at {ran['commit'][:12]}, or" if ran.get("commit") and not ran.get("dirty")
                    else " Its files were not all committed when it ran, so")
            raise SystemExit(f"The code in --code is not the code the recording ran: {len(moved)} file(s) read differently or are gone ("
                             + ", ".join(moved[:6]) + (", ..." if len(moved) > 6 else "") + ")." + hint + " record the runs again.")
    elif not ran:
        print("note: the recording does not say which code it ran (fmap.py collect --code stores that); "
              "its line numbers are matched to --code as it is now.")
    rec = mask_recording(raw, spec.masks(json.loads(raw)) if hasattr(spec, "masks") else (), opt("MASK_PATTERNS", ()),
                         opt("ENV_FUNCTIONS", ()), opt("ENV_KEEP", ()), opt("ENV_PAIRS", (("k", "v"), ("key", "value"))))
    # does the recording keep the order of fields inside its values? Each process says so in its settings record
    told = [t["settings"] for sc in rec["scenarios"] for t in sc["trace"] if "settings" in t]
    ORDER = not any(sc["trace"] for sc in rec["scenarios"]) or (bool(told) and all(x.get("order") == "kept" for x in told))
    if not ORDER:
        print("note: this recording was made by a recorder that sorted the fields of line-by-line values, so the order of fields "
              "inside a value is not known to be the program's. The page says so at each value; record the runs again to show the real order.")
    DICT = load_meanings(meanings)
    if hasattr(spec, "meanings"):
        DICT = spec.meanings(DICT) or DICT

    PIPES = {p["id"]: p for p in spec.drawings()}
    BASE = dict(opt("BASE", {}))
    for pid, base in BASE.items():            # the page matches a drawing across ways of working by this
        if pid in PIPES:
            PIPES[pid]["base"] = base
    anchor(PIPES)
    VIA = spec.via_table() if hasattr(spec, "via_table") else {}
    attach_via(PIPES, VIA)
    WHERE = spec.where() if hasattr(spec, "where") else {}
    USE = spec.use() if hasattr(spec, "use") else {}

    global TRACED
    TRACED = {t["fn"] for sc in rec["scenarios"] for t in sc["trace"] if t.get("fn")}
    TRACED_LINES.clear()
    TRACED_LINES.update(t["fn"] for sc in rec["scenarios"] for t in sc["trace"] if "frame" in t)
    for sc in rec["scenarios"]:
        run = Run(sc)
        scenes, card = spec.scene(run)
        if not sc["trace"]:
            card["norec"] = True       # no recording: the page shows the card's "source" over this run's values
        for sn in scenes.values():     # a travelled form the spec gives as text: is that text in the recording?
            for fr in sn.get("frames", []):
                held = list(fr.get("wires", {}).values()) + [p for b in fr.get("blocks", {}).values() for side in ("in", "out") for p in b.get(side) or []]
                for x in held:
                    for form in (x.get("sent") or []) if isinstance(x, dict) else []:
                        p = run.prov(form.get("text"))
                        if p != "rec":
                            form["p"] = p
        fill(run, scenes)
        if hasattr(spec, "after_fill"):
            scenes = spec.after_fill(run, scenes)
        SCENES[run.key] = scenes
        SCENARIOS.append(card)

    root = opt("ROOT") or next(p["id"] for p in PIPES.values() if p.get("parent") is None)
    data = {
        "meta": {**spec.meta(rec), **({} if ORDER else {"order": "lost"}), **({"shownAs": list(SHOWN_AS.values())} if SHOWN_AS else {})}, "origins": opt("ORIGINS", {}), "ways": opt("WAYS", []),
        "texts": {f"{len(t)}|{t[:80]}|{t[-40:]}": sp for t, sp in TEXTS.items()},
        "scenarios": SCENARIOS, "root": root, "pipelines": PIPES, "scenes": SCENES, "vals": VALS,
        "code": {k: {kk: vv for kk, vv in v.items() if not kk.startswith("_")} for k, v in CODE.items()}, "frames": FRAMES, "dict": DICT,
    }
    print_problems()
    html = write_page(data, viewer, font, out)
    if masked_out:
        Path(masked_out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    other = {p: sum(1 for v in VALS.values() if v.get("p") == p) for p in ("cut", "parts", "kept", "made")}
    if any(other.values()):
        print(f"values not found in the recording as shown, each marked so on the page: {other['parts']} put together by the spec, "
              f"{other['cut']} passages of a text, {other['kept']} kept beside the recording, {other['made']} written by the spec")
    print("ok", out, f"{len(html) // 1024} KB, {len(VALS)} values, {len(FRAMES)} line records, {len(CODE)} functions", "UNMASKED PATHS LEFT" if re.search(r"Users\\\\+[A-Za-z]", html) else "")
    if why:
        print_why()
    return data


def write_page(data, viewer, font, out):
    """The viewer filled with the data: __TITLE__, __FONT__ (the font, base64) and __DATA__ are replaced."""
    out = Path(out)
    html = Path(viewer).read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = html.replace("__TITLE__", data["meta"]["title"]).replace("__FONT__", base64.b64encode(Path(font).read_bytes()).decode()).replace("__DATA__", payload)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8", newline="\n")
    return html


def print_problems():
    if MISMATCH:
        print("STEPS: what the recording says differs from what was written (written, recorded):")
        for m in MISMATCH:
            print("  ", m)
    if TIES:
        print("STEP TEXT FOUND ON MORE THAN ONE LINE OF ITS FUNCTION (first taken; pass nth):")
        for m in TIES:
            print("  ", m)
    if MISSING:
        print("STEP LINES NOT FOUND:")
        for m in MISSING:
            print("  ", m)


def print_why():
    """For each mismatch: which step differs, the lines it covers, and which of them ran."""
    seen_ = set()
    for scn, pid, mom, bid, wrote, rec in MISMATCH:
        if (pid, bid, tuple(wrote), tuple(rec)) in seen_:
            continue
        seen_.add((pid, bid, tuple(wrote), tuple(rec)))
        sb = SCENES[scn][pid]["frames"][mom]["blocks"][bid]
        print(f"\n{scn}/{pid}/{bid}  written {wrote}  recorded {rec}  bound {sb['call']['fn']}")
        for i, st in enumerate(PIPES[pid]["blocks"][bid]["does"]):
            if (i in wrote) == (i in rec):
                continue
            fid = sb.get("frames", {}).get(st.get("fn"))
            ran = sorted({e[0] for e in FRAMES[fid]["ev"]} & set(range(st["a"], st["b"] + 1))) if fid else None
            print(f"   step {i} {'whole ' if st.get('whole') else ''}{st.get('fn')}:{st.get('line')} a-b {st.get('a')}-{st.get('b')} probe {st.get('probe')} frame {fid} ran {ran}\n      {st['text'][:90]}\n      | {SRC[st['fn'].split('.')[0]][st['line'] - 1].strip()[:110] if st.get('fn') else ''}")
