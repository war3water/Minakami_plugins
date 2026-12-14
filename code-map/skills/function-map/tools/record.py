"""Records the calls of chosen functions of a program: the arguments, what came back, which call made it, the line
that made it, and, line by line, which lines ran and which local variables each line set.
It changes nothing the functions do. One JSON line per finished call or line record, appended to the file FMAP_TRACE
names; nothing is written while FMAP_TRACE is not set.

Which functions: FMAP_FUNCTIONS holds the path of a file, or the names themselves. One name per line:
    module.function          recorded as a call and line by line
    module.Class.method      a name with more than one dot is recorded line by line only
    module.function lines    line by line only, not wrapped as a call
Blank lines and lines starting with # are skipped. module is a file's name without .py. For a module inside a
package, write the name as the program imports it (package.module.function): the very module the program uses is
recorded, and the records name it module.function.

Environment variables read at each record:
    FMAP_TRACE     the file the records are appended to
    FMAP_PHASE     the record's "phase" label
    FMAP_RUN       the record's "run" label
    FMAP_RUN_VAR   optional: the name of a variable the program itself sets that holds the run label
                   (read when FMAP_RUN is not set: a child process the program starts keeps its own label)
read once, at install():
    FMAP_FUNCTIONS as above
    FMAP_KEEP_ENV  prefixes, separated by commas: a dictionary that is a machine's environment is never written
                   whole, only the variables whose names start with one of these (the recorder's own excepted)
    FMAP_HANDLES   Class.attribute entries, separated by commas: an object of that class is written as
                   {"__<class, lower case>__": str(object.attribute)}, a handle instead of its insides

Each process's first record is {"settings": ...}: the functions, handles, kept environment prefixes and line cap it
recorded with, so a recording can be made again the same way from the recording alone. "order": "kept" says that
every record's fields stand in the program's order (a recorder before code-map 0.5.1 sorted those of line records).

usage, from the program's entry point (or a small wrapper script that then calls the program's main):
    import record; record.install()
"""

from __future__ import annotations

import dataclasses
import functools
import importlib
import inspect
import json
import os
import sys
import threading
import time
from datetime import datetime
from collections.abc import Mapping
from pathlib import Path, PurePath

LINE_CAP = 4000
OWN_VARS = ("FMAP_TRACE", "FMAP_PHASE")
_ME = os.path.basename(__file__)

NAMES, LINES_ONLY = [], []
KEEP_ENV = ()
HANDLES = {}

_state = threading.local()
_lock = threading.Lock()
_seq = [0]


def read_names(text):
    """Split a list of names into those recorded as calls and those recorded line by line only."""
    calls, lines_only = [], []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, *flags = line.split()
        if "lines" in flags:
            lines_only.append(name)
        else:
            calls.append(name)
    return calls, lines_only


def _home(name, homes):
    """A name with a package in front (package.module.function): the name the records use (module.function), with
    the module kept in homes. Any other name comes back as it is."""
    parts = name.split(".")
    for i in range(len(parts) - 1, 1, -1):
        try:
            module = importlib.import_module(".".join(parts[:i]))
        except ImportError:
            continue
        short = ".".join(parts[i - 1:])
        homes[short] = module
        return short
    return name


def plain(value, depth=0):
    if depth > 12:
        return "<deeper>"
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, bytes):
        try:
            return {"__bytes__": value.decode("utf-8")}
        except UnicodeDecodeError:
            return {"__bytes__": None, "length": len(value)}
    if isinstance(value, PurePath):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    handle = HANDLES.get(type(value).__name__)
    if handle:
        return {f"__{type(value).__name__.lower()}__": str(getattr(value, handle))}
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {"__class__": type(value).__name__,
                **{f.name: plain(getattr(value, f.name), depth + 1) for f in dataclasses.fields(value)}}
    if isinstance(value, Mapping):
        if ("PATH" in value or "Path" in value) and ("SystemRoot" in value or "HOME" in value or "USERPROFILE" in value):
            kept = {str(k): str(v) for k, v in value.items() if KEEP_ENV and str(k).startswith(KEEP_ENV) and k not in OWN_VARS}
            return {**kept, "__others__": len(value) - len(kept)}
        return {str(k): plain(v, depth + 1) for k, v in value.items()}
    if isinstance(value, tuple) and hasattr(value, "_fields"):   # a named tuple keeps its field names, as a dataclass does
        return {"__class__": type(value).__name__, **{f: plain(getattr(value, f), depth + 1) for f in value._fields}}
    if isinstance(value, (list, tuple)):
        return [plain(v, depth + 1) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted((plain(v, depth + 1) for v in value), key=str)
    if isinstance(value, functools.partial):
        return {"__callable__": "partial of " + getattr(value.func, "__name__", "?")}
    if callable(value):
        return {"__callable__": getattr(value, "__qualname__", repr(value))}
    return {"__repr__": repr(value)}


def _phase():
    return os.environ.get("FMAP_PHASE")


def _run():
    run = os.environ.get("FMAP_RUN")
    if run is None and os.environ.get("FMAP_RUN_VAR"):
        run = os.environ.get(os.environ["FMAP_RUN_VAR"])
    return run


def _write(record):
    path = os.environ.get("FMAP_TRACE")
    if not path:
        return
    with _lock:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")


def _caller(frame):
    """The line that made the call: its file, function and line number. The recorder's own wrapper is stepped over."""
    while frame is not None and os.path.basename(frame.f_code.co_filename) == _ME:
        frame = frame.f_back
    if frame is None:
        return None
    return {"mod": os.path.basename(frame.f_code.co_filename)[:-3], "fn": frame.f_code.co_qualname, "line": frame.f_lineno}


def wrap(name, function):
    signature = inspect.signature(function)

    @functools.wraps(function)
    def recorded(*args, **kwargs):
        with _lock:
            _seq[0] += 1
            seq = f"{os.getpid()}-{_seq[0]}"
        parent = getattr(_state, "top", None)
        _state.top = seq
        began = time.time()
        try:
            bound = signature.bind(*args, **kwargs)
            given = {k: plain(v) for k, v in bound.arguments.items()}
        except TypeError:
            given = {"args": plain(args), "kwargs": plain(kwargs)}
        record = {"seq": seq, "parent": parent, "fn": name, "began": began, "args": given,
                  "phase": _phase(), "run": _run(), "from": _caller(sys._getframe(1))}
        try:
            result = function(*args, **kwargs)
        except BaseException as error:
            record.update(ended=time.time(), raised={"type": type(error).__name__, "text": str(error)})
            _write(record)
            raise
        finally:
            _state.top = parent
        record.update(ended=time.time(), returned=plain(result))
        _write(record)
        return result

    return recorded


def _snapshot(frame):
    found = {}
    for key, value in dict(frame.f_locals).items():
        if key.startswith((".", "__")):
            continue
        try:
            found[key] = json.dumps(plain(value), default=repr)     # as the program holds it: its fields are not sorted
        except Exception:  # a value that cannot be written down stays a name without a value
            found[key] = '"<not shown>"'
    return found


_targets, _codes = {}, {}


def _global(frame, event, arg):
    if event != "call":
        return None
    code = frame.f_code
    name = _codes.get(code)
    if name is None:
        stem = os.path.basename(code.co_filename)[:-3]
        name = _codes[code] = _targets.get((stem, code.co_qualname), False)
    if not name:
        return None
    record = {"frame": f"{os.getpid()}-{id(frame)}-{time.time_ns()}", "fn": name, "top": getattr(_state, "top", None),
              "began": time.time(), "first": code.co_firstlineno, "lines": [],
              "phase": _phase(), "run": _run(), "from": _caller(frame.f_back)}
    before = _snapshot(frame)
    record["args"] = {k: json.loads(v) for k, v in before.items()}
    last = [code.co_firstlineno]

    def local(frame, event, arg):
        if event not in ("line", "return", "exception"):
            return local
        if len(record["lines"]) < LINE_CAP:
            now = _snapshot(frame)
            changed = {k: json.loads(v) for k, v in now.items() if before.get(k) != v}
            record["lines"].append([last[0], changed] if changed else [last[0]])
            before.clear()
            before.update(now)
        else:
            record["cut"] = True
        if event == "line":
            last[0] = frame.f_lineno
        elif event == "return":
            try:
                record["ret"] = plain(arg)
            except Exception:
                record["ret"] = "<not shown>"
            record["ended"] = time.time()
            _write(record)
        return local

    return local


def _setting(name):
    value = os.environ.get(name, "")
    if value and "\n" not in value and Path(value).is_file():
        return Path(value).read_text(encoding="utf-8")
    return value


def install(names=None, lines_only=None):
    """Start recording. names / lines_only: lists of module.function; by default read from FMAP_FUNCTIONS."""
    global NAMES, LINES_ONLY, KEEP_ENV, HANDLES
    if names is None and lines_only is None:
        names, lines_only = read_names(_setting("FMAP_FUNCTIONS"))
    homes = {}
    names, lines_only = [_home(n, homes) for n in names or []], [_home(n, homes) for n in lines_only or []]
    # a method (module.Class.method) is recorded line by line only
    NAMES, LINES_ONLY = [n for n in names if n.count(".") == 1], lines_only + [n for n in names if n.count(".") > 1]
    KEEP_ENV = tuple(p.strip() for p in os.environ.get("FMAP_KEEP_ENV", "").split(",") if p.strip())
    HANDLES = dict(h.strip().split(".", 1) for h in os.environ.get("FMAP_HANDLES", "").split(",") if "." in h)
    # the first record of each process: the settings it records with, so the recording can be made again the same way
    _write({"settings": {"functions": NAMES, "lines_only": LINES_ONLY, "handles": [f"{c}.{a}" for c, a in HANDLES.items()],
                         "keep_env": list(KEEP_ENV), "line_cap": LINE_CAP if isinstance(LINE_CAP, int) else "set by the caller",
                         "python": sys.version.split()[0], "phase": _phase(), "run": _run(), "order": "kept"}})
    for name in NAMES + LINES_ONLY:
        module_name, rest = name.split(".", 1)
        _targets[(module_name, rest)] = name
    sys.settrace(_global)
    threading.settrace(_global)
    for name in NAMES:
        module_name, function_name = name.split(".")
        module = homes.get(name) or importlib.import_module(module_name)
        function = getattr(module, function_name)
        if inspect.isgeneratorfunction(function) or hasattr(function, "__wrapped__") and \
                inspect.isgeneratorfunction(function.__wrapped__):
            continue
        recorded = wrap(name, function)
        setattr(module, function_name, recorded)
        # a module already loaded that took the function by `from module import function` holds it under its own name
        for other in list(sys.modules.values()):
            held = getattr(other, "__dict__", None)
            if isinstance(held, dict) and other is not module:
                for key, value in list(held.items()):
                    if value is function:
                        held[key] = recorded
