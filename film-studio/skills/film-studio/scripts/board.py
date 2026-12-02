#!/usr/bin/env python
"""film-studio board: serve a film's pre-production board (brief, timing, storyboard, style demos, decisions,
review cuts) on this computer, take the user's picks and frame-pinned notes, and read them back.

Standard library only, Python 3.8 or later. Network use: the local server, bound to 127.0.0.1, nothing else.

Usage:
    python scripts/board.py new     SLUG [--assets FILE ...] [--root DIR]
    python scripts/board.py check   BOARD [--name NAME]
    python scripts/board.py serve   BOARD [--port N] [--open] [--foreground] [--name NAME]
    python scripts/board.py wait    BOARD [--timeout S] [--name NAME] [--each]
    python scripts/board.py reply   BOARD NOTE_ID [TEXT | - | --file FILE] [--status S] [--attach FILE ...]
    python scripts/board.py fix     BOARD NOTE_IDS [TEXT | - | --file FILE] [--shots IDS] [--evidence FILE ...]
                                    [--rule TEXT] [--attach FILE ...]
    python scripts/board.py note    BOARD [TEXT | - | --file FILE] [--target KIND[:ID]] [--quote Q] [--rule TEXT]
                                    [--attach FILE ...]
    python scripts/board.py rule    BOARD [TEXT [--targets KIND[:ID] ...] [--confirmed] | --drop ID | --confirm ID]
    python scripts/board.py handoff BOARD [--out FILE] [--owner NAME]
    python scripts/board.py ledger  BOARD [--json]
    python scripts/board.py read    BOARD [--round R] [--all] [--json]
    python scripts/board.py round   BOARD NAME
    python scripts/board.py build   BOARD --mode static [--out FILE] [--no-inline-audio]
    python scripts/board.py import  BOARD DOWNLOADED_FEEDBACK_JSON
    python scripts/board.py stop    BOARD
    python scripts/board.py example DIR [--ffmpeg PATH]

BOARD is the board.json the agent writes (format: references/board-format.md). Next to it live:
    feedback.json   picks, notes, replies and the "I'm done" signal (written by the page through the server,
                    and by wait/reply/fix/round/import; never by hand)
    ledger.json     what the agent changed for which note, and the standing rules (fix and the page's
                    Confirm/Reopen write it, always under feedback.json's lock)
    uploads/        files attached to notes and picks; uploads/_pending/ holds uploads not yet in a note
    server.json     the running server's address, process id and page key (serve writes it, stop removes it)
    server.key      the page key and the port, kept across restarts so the address stays the same (private)
    owner.json      which agent session owns the board folder (handoff --owner writes it)
    handoff.md      the hand-off another agent resumes from (handoff writes it)
    server.log      the server's log
    archive/        earlier rounds: feedback plus a copy of board.json, one <round>.json each (round writes them)
"""
from __future__ import annotations

import argparse
import base64
import copy
import hashlib
import hmac
import html
import http.client
import json
import math
import os
import re
import secrets
import shutil
import signal
import socketserver
import struct
import subprocess
import sys
import tempfile
import time
import wave
from contextlib import contextmanager
from datetime import datetime, timezone
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, unquote_to_bytes, urlsplit

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent / "assets" / "board.html"
FONTS = HERE.parent / "assets" / "fonts"
EXAMPLE = HERE.parent / "assets" / "example"
STYLES = HERE.parent / "assets" / "styles" / "styles.js"   # the style catalogue (FILM_STUDIO_STYLES overrides it)
APP = "film-board"
TASK_DIR = ".film-studio"
DEFAULT_PORT = 8391           # tried first; a busy port falls back to one the system picks
MAX_BODY = 1_000_000          # a request larger than this is not feedback
MAX_UPLOAD = 200 * 1024 * 1024  # one attached file
MAX_ATTACH = 20               # files on one note or pick
MAX_SHAPES = 500              # shapes in one drawing
MAX_POINTS = 20_000           # points in one drawing, all shapes together
PENDING_AGE = 24 * 3600       # uploads never put in a note are removed when the server starts after this long
UPLOAD_CHUNK = 1024 * 1024
MAX_TEXT = 20_000             # characters kept from one note
POLL_HOLD = 20                # seconds the page's update request waits for news before it asks again
READING_FRESH = 20            # a waiting agent renews its heartbeat every few seconds; older means it stopped
WORKING_FRESH = 900           # seconds after the agent last read or replied that the page says it is working
MEDIA_CHUNK = 4 * 1024 * 1024  # an open-ended media range is answered in pieces this big, so a few videos
                               # cannot hold every one of the browser's six connections to the server
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
NOTE_KINDS = ("shot", "scene", "demo", "cut", "decision", "brief", "fact", "report", "change", "timing", "general")
NOTE_STATUS = ("open", "doing", "fixed", "answered", "wontdo", "verified", "reopened")
NEEDS_AGENT = ("open", "reopened", "doing")      # what `read` shows by default
WAITS_USER = ("fixed", "answered", "wontdo")     # the agent is done; the user confirms or reopens
AGENT_STATUS = ("doing", "answered", "wontdo")   # what `reply --status` may set (fix sets fixed)
RULE_STATES = ("pending", "confirmed", "proposal", "replaced")
# pending and confirmed rules hold from the moment they are written (confirmed: the user agreed); a proposal is a
# structure or convention the agent derived, which holds only once the user confirms it; a replaced rule no longer
# holds and points at the rule that took its place
LIVE_RULE = ("pending", "confirmed")
SHAPE_TYPES = ("pen", "arrow", "line", "rect", "ellipse", "text", "highlight")
PARAM_TYPES = ("range", "color", "toggle", "select")   # a live demo's knobs
DEMO_STAGES = ("look", "element", "final")   # look: one slice in different styles; element: one part tried on the
                                             # approved film; final: everything decided, at final quality
MAX_PARAMS = 50               # knobs on one demo, values in one note or saved tweak
MAX_PARAM_TEXT = 200          # characters of one string value
STYLE_CHOICES = ("love", "maybe", "no")
PICK_KINDS = ("demos", "decisions", "shots", "styles", "tweaks")
SHOT_FIELDS = ("picture", "text", "motion", "hit", "from", "to", "frame", "transition")  # check: changed means v+1
HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
TOKEN_RE = re.compile(r"\[(image|file) #(\d+)\]")
SOURCES = ("music", "voiceover", "free")
SHOT_STATUS = ("draft", "revised", "locked")
MIME = {
    ".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime",
    ".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".aac": "audio/aac", ".ogg": "audio/ogg",
    ".oga": "audio/ogg", ".opus": "audio/ogg", ".flac": "audio/flac",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp",
    ".avif": "image/avif", ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8", ".md": "text/plain; charset=utf-8", ".txt": "text/plain; charset=utf-8",
}
VIDEO_EXT = {".mp4", ".m4v", ".webm", ".mov"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".flac"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".svg"}
RISKY_EXT = {".html", ".htm", ".xhtml", ".js", ".mjs", ".xml", ".xht", ".shtml"}  # uploads: always downloaded
LIVE_MIME = {  # what a live demo under demos/ may load besides media: its page, scripts, styles, fonts, data
    ".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".woff2": "font/woff2",
    ".woff": "font/woff", ".ttf": "font/ttf", ".otf": "font/otf", ".wasm": "application/wasm",
    ".glb": "model/gltf-binary", ".gltf": "model/gltf+json", ".bin": "application/octet-stream"}
PRIVATE = {"feedback.json", "feedback.json.bak", "ledger.json", "server.json", "server.log", "server.key",
           "owner.json", "handoff.md"}  # never served as files
PLEX = [("IBM Plex Sans", "400 700", "plex-sans.woff2"), ("IBM Plex Sans Condensed", "600", "plex-sans-condensed-600.woff2"),
        ("IBM Plex Mono", "400", "plex-mono-400.woff2"), ("IBM Plex Mono", "500", "plex-mono-500.woff2")]


# ---------------------------------------------------------------- files

def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_time(s) -> float:
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return 0.0


def read_json(path: Path):
    for attempt in range(20):  # Windows may refuse a read while another process swaps the file in
        try:
            return json.loads(path.read_text(encoding="utf-8-sig"))
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05)


def write_json(path: Path, obj) -> None:
    """Write through a temporary file, so a reader never sees half a file."""
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for _ in range(40):  # Windows refuses the swap while another process has the file open
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.05)
    os.replace(tmp, path)


@contextmanager
def file_lock(path: Path):
    """One writer at a time across processes (the server, wait, reply, round): a lock file created exclusively."""
    lock = path.with_name(path.name + ".lock")
    deadline = time.time() + 15
    while True:
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > 30:  # left behind by a process that died mid-write
                    lock.unlink()
                    continue
            except OSError:
                pass
            if time.time() > deadline:
                raise TimeoutError(f"{lock} is held by another process")
            time.sleep(0.05)
    try:
        yield
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


def board_files(board: Path) -> dict:
    base = board.parent
    return {"base": base, "board": board, "feedback": base / "feedback.json", "server": base / "server.json",
            "log": base / "server.log", "archive": base / "archive", "ledger": base / "ledger.json",
            "uploads": base / "uploads", "pending": base / "uploads" / "_pending", "key": base / "server.key",
            "owner": base / "owner.json", "handoff": base / "handoff.md"}


def load_board(board: Path) -> dict:
    try:
        data = read_json(board)
    except FileNotFoundError:
        sys.exit(f"error: {board} not found")
    except json.JSONDecodeError as e:
        sys.exit(f"error: {board} is not valid JSON: {e}")
    if not isinstance(data, dict):
        sys.exit(f"error: {board} must hold one JSON object")
    return data


def load_checked(board: Path, quiet_warnings: bool = True) -> dict:
    data = load_board(board)
    errors, warnings = check(data, board.parent)
    if errors:
        print(f"{board}: {len(errors)} error(s); fix them first (board.py check {board}):", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        sys.exit(1)
    if not quiet_warnings:
        for w in warnings:
            print(f"warning: {w}")
    return data


# ---------------------------------------------------------------- time: seconds, frames, bars

class Clock:
    """Film seconds to frames, timecode and bar.beat, from brief.format.fps and the timing's tempo."""

    def __init__(self, data: dict):
        fmt = (data.get("brief") or {}).get("format") or {}
        timing = data.get("timing") or {}
        self.fps = _num(fmt.get("fps"), 30) or 30
        self.bpm = _num(timing.get("bpm"), 0)
        self.offset = _num(timing.get("offset"), 0)
        self.bpb = int(_num(timing.get("beatsPerBar"), 4) or 4)

    def frame(self, t: float) -> int:
        return int(math.floor(t * self.fps + 1e-6))

    def tc(self, t: float) -> str:
        f = self.frame(max(0.0, t))
        s = int(f // self.fps)
        ff = f - int(round(s * self.fps))
        return f"{s // 60:02d}:{s % 60:02d}:{ff:02d}"

    def barbeat(self, t: float) -> str | None:
        if not self.bpm:
            return None
        beats = (t - self.offset) * self.bpm / 60.0 + 1e-6
        bar = math.floor(beats / self.bpb)
        beat = math.floor(beats - bar * self.bpb)
        return f"{bar + 1}.{beat + 1}"

    def bar_time(self, bar: int, beat: int = 1) -> float:
        """Seconds of bar `bar` beat `beat`, both counted from 1 as on the page: bar 1 beat 1 is the offset."""
        return self.offset + ((bar - 1) * self.bpb + (beat - 1)) * 60.0 / self.bpm

    def bars(self, t0: float, t1: float) -> tuple | None:
        """(first, last) bar of the span [t0, t1), counted from 1, both included: the page's "bar 11–18"."""
        if not self.bpm:
            return None
        def bar_of(t):
            return math.floor((t - self.offset) * self.bpm / 60.0 / self.bpb + 1e-6) + 1
        return bar_of(t0 + 1e-3), bar_of(max(t0, t1 - 1e-3))

    def where(self, t) -> str:
        if t is None:
            return ""
        t = float(t)
        bb = self.barbeat(t)
        return f"{self.tc(t)} ({t:.2f} s" + (f", bar {bb}" if bb else "") + f", frame {self.frame(t)})"


def _num(v, default=0.0) -> float:
    try:
        f = float(v) if v is not None and not isinstance(v, bool) else default
    except (TypeError, ValueError):
        return default
    return f if f is None or math.isfinite(f) else default  # JSON from a page may hold NaN or Infinity


# ---------------------------------------------------------------- the style catalogue, live demo knobs, cost gates

def styles_path() -> Path | None:
    """assets/styles/styles.js (or the file FILM_STUDIO_STYLES names), when it exists."""
    p = Path(os.environ["FILM_STUDIO_STYLES"]) if os.environ.get("FILM_STUDIO_STYLES") else STYLES
    return p if p.is_file() else None


_STYLE_CACHE: dict = {}


def style_catalog() -> dict | None:
    """{id: name} read from styles.js without running it (each style object's `id` and the `name` after it), or
    None when the catalogue is not there."""
    p = styles_path()
    if p is None:
        return None
    key = (str(p), p.stat().st_mtime)
    if key not in _STYLE_CACHE:
        text = p.read_text(encoding="utf-8", errors="replace")
        out = {}
        for m in re.finditer(r"""["']?\bid["']?\s*:\s*["']([A-Za-z0-9_-]+)["']""", text):
            near = re.search(r"""["']?\bname["']?\s*:\s*["']([^"'\n]{1,80})["']""", text[m.end():m.end() + 400])
            out.setdefault(m.group(1), near.group(1) if near else m.group(1))
        _STYLE_CACHE.clear()
        _STYLE_CACHE[key] = out
    return _STYLE_CACHE[key]


def param_problems(params, where: str) -> list:
    """What is wrong with a demo's `params` (the knobs shown under a live demo)."""
    out = []
    if not isinstance(params, list):
        return [f"{where}.params: must be a list of knobs"]
    if len(params) > MAX_PARAMS:
        out.append(f"{where}.params: at most {MAX_PARAMS} knobs")
    seen = set()
    for i, p in enumerate(params):
        pw = f"{where}.params[{i}]"
        if not isinstance(p, dict):
            out.append(f"{pw}: must be an object {{id, label, type, value}}")
            continue
        pid, typ, v = p.get("id"), p.get("type"), p.get("value")
        if not isinstance(pid, str) or not re.match(r"^[A-Za-z_][A-Za-z0-9_.-]{0,59}$", pid):
            out.append(f"{pw}: id must be a short name of letters, digits, _ . -")
        elif pid in seen:
            out.append(f"{pw}: id {pid!r} is used twice")
        seen.add(pid)
        if typ not in PARAM_TYPES:
            out.append(f"{pw} ({pid}): type must be one of {', '.join(PARAM_TYPES)}")
        elif typ == "range":
            lo, hi = p.get("min"), p.get("max")
            if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (lo, hi, v)) or not lo < hi:
                out.append(f"{pw} ({pid}): a range needs numbers min < max and a number value")
            elif not lo <= v <= hi:
                out.append(f"{pw} ({pid}): value {v} is outside {lo}–{hi}")
            if p.get("step") is not None and _num(p.get("step"), 0) <= 0:
                out.append(f"{pw} ({pid}): step must be a positive number")
        elif typ == "color":
            if not (isinstance(v, str) and HEX_RE.match(v)):
                out.append(f"{pw} ({pid}): a color value is a hex colour such as #ff3b30")
        elif typ == "toggle":
            if not isinstance(v, bool):
                out.append(f"{pw} ({pid}): a toggle value is true or false")
        elif typ == "select":
            opts = option_values(p.get("options"))
            if opts is None:
                out.append(f"{pw} ({pid}): a select needs options, a list of strings or numbers (or {{value, label}})")
            elif v not in opts:
                out.append(f"{pw} ({pid}): value {v!r} is not one of its options")
    return out


def option_values(opts) -> list | None:
    """A select's option values: each option is a string or number, or {"value": …, "label": …}; None when the
    list is not that."""
    if not isinstance(opts, list) or not opts:
        return None
    out = []
    for o in opts:
        v = o.get("value") if isinstance(o, dict) else o
        if isinstance(v, bool) or not isinstance(v, (str, int, float)):
            return None
        out.append(v)
    return out


def clean_values(values, limit: int = MAX_PARAMS):
    """Knob values from the page ({id: number | string | bool}): (dict, None) or (None, error)."""
    if values is None:
        return None, None
    if not isinstance(values, dict):
        return None, "params must be an object {knob id: value}"
    if len(values) > limit:
        return None, f"at most {limit} params"
    out = {}
    for k, v in values.items():
        if not isinstance(k, str) or not k or len(k) > 60:
            return None, "a param name is a string of at most 60 characters"
        if isinstance(v, bool):
            out[k] = v
        elif isinstance(v, (int, float)):
            if not math.isfinite(v):
                return None, f"param {k}: not a finite number"
            out[k] = v
        elif isinstance(v, str):
            if len(v) > MAX_PARAM_TEXT:
                return None, f"param {k}: a text value has at most {MAX_PARAM_TEXT} characters"
            out[k] = v
        else:
            return None, f"param {k}: a value is a number, a string or true/false"
    return out, None


def fit_values(values: dict, params: list):
    """Saved tweak values checked against the demo's knobs: a range is clamped (and snapped to its step), a select
    must be one of its options, a colour must be hex, a toggle a bool; unknown names are dropped.
    (dict, None) or (None, error)."""
    by_id = {p.get("id"): p for p in params if isinstance(p, dict)}
    out = {}
    for k, v in values.items():
        p = by_id.get(k)
        if p is None:
            continue
        typ = p.get("type")
        if typ == "range":
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                return None, f"{k}: a number"
            lo, hi = _num(p.get("min"), 0), _num(p.get("max"), 1)
            v = min(hi, max(lo, v))
            step = _num(p.get("step"), 0)
            if step > 0:
                v = min(hi, max(lo, round(round((v - lo) / step) * step + lo, 6)))
            out[k] = int(v) if float(v).is_integer() and isinstance(p.get("value"), int) else v
        elif typ == "color":
            if not (isinstance(v, str) and HEX_RE.match(v)):
                return None, f"{k}: a hex colour such as #ff3b30"
            out[k] = v.lower()
        elif typ == "toggle":
            if not isinstance(v, bool):
                return None, f"{k}: true or false"
            out[k] = v
        elif typ == "select":
            if v not in (option_values(p.get("options")) or []):
                return None, f"{k}: {v!r} is not one of {option_values(p.get('options'))}"
            out[k] = v
    return out, None


def param_defaults(params) -> dict:
    return {p.get("id"): p.get("value") for p in params or [] if isinstance(p, dict) and p.get("id")}


def value_words(v) -> str:
    if isinstance(v, bool):
        return "on" if v else "off"
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def values_diff(values: dict, defaults: dict | None) -> list:
    """[(name, value, default or None)]: the values that differ from the defaults (all of them without defaults)."""
    out = []
    for k, v in (values or {}).items():
        has = bool(defaults) and k in defaults
        if has and defaults[k] == v:
            continue
        out.append((k, v, defaults[k] if has else None))
    return out


def diff_words(diff: list) -> str:
    return ", ".join(f"{k} {value_words(v)}" + (f" (default {value_words(d)})" if d is not None else "")
                     for k, v, d in diff)


COST_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)")


def cost_value(cost):
    """(number, currency) of a cost gate's amount: `value` and `currency` when given, else read from `amount`
    ("≈ $4.20" gives (4.2, "$")); (None, "") when there is no number."""
    if not isinstance(cost, dict):
        return None, ""
    for key in ("value", "amount"):
        v = cost.get(key)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v), str(cost.get("currency") or "")
    amount = str(cost.get("amount") or "")
    m = COST_RE.search(amount)
    if not m:
        return None, ""
    rest = (amount[:m.start()] + " " + amount[m.end():]).replace("≈", " ").replace("~", " ").split()
    return float(m.group(1).replace(",", "")), str(cost.get("currency") or (rest[0] if rest else ""))


def approving(opt) -> bool:
    """A cost gate's option that means yes, spend it: `"approve": true`, or the id approve / approved / yes."""
    return isinstance(opt, dict) and (opt.get("approve") is True or opt.get("id") in ("approve", "approved", "yes"))


# ---------------------------------------------------------------- check

def is_url(s: str) -> bool:
    return bool(re.match(r"^[a-z][a-z0-9+.-]*:", s, re.I)) and not re.match(r"^[a-z]:[\\/]", s, re.I)


def safe_path(base: Path, rel: str) -> Path | None:
    """The file `rel` names inside `base`, or None when it would leave the folder (absolute, .., a link out)."""
    if not rel or not isinstance(rel, str) or "\x00" in rel:
        return None
    if rel.startswith(("/", "\\")) or re.match(r"^[a-z]:", rel, re.I) or ".." in re.split(r"[\\/]", rel):
        return None
    base = base.resolve()
    target = (base / rel).resolve()
    if target != base and base not in target.parents:
        return None
    return target


def all_shots(data: dict) -> list:
    return [(sc, sh) for sc in data.get("scenes") or [] if isinstance(sc, dict)
            for sh in sc.get("shots") or [] if isinstance(sh, dict)]


def shot_v(sh: dict, default=1):
    """A shot's version: its positive integer `v`, `default` when it has none, None when `v` is not valid."""
    v = (sh or {}).get("v")
    if v is None:
        return default
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v) or v < 1:
        return None
    return int(v)


def find_shot(data: dict, sid) -> dict | None:
    return next((sh for _, sh in all_shots(data) if sh.get("id") == sid), None)


def sha1_file(path: Path) -> str | None:
    try:
        h = hashlib.sha1()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def frame_hashes(data: dict, base: Path) -> dict:
    """sha1 of every shot's frame file, by shot id (archive `frames`; check compares them)."""
    out = {}
    for _, sh in all_shots(data):
        rel = sh.get("frame")
        p = safe_path(base, rel) if isinstance(rel, str) and not is_url(rel) else None
        if sh.get("id") and p and p.is_file():
            out[sh["id"]] = sha1_file(p)
    return out


def check(data, base: Path) -> tuple[list, list]:
    errors, warnings = [], []
    if not isinstance(data, dict):
        return ["board.json must hold one JSON object"], []

    def path_ok(rel, where: str, kinds=None, optional=True):
        if rel in (None, ""):
            if not optional:
                errors.append(f"{where}: missing")
            return
        if not isinstance(rel, str):
            errors.append(f"{where}: must be a path relative to board.json's folder")
            return
        if is_url(rel):
            if kinds is not None:
                warnings.append(f"{where}: {rel} is a URL; the page plays and shows files from the board folder only")
            return
        p = safe_path(base, rel)
        if p is None:
            errors.append(f"{where}: {rel} leaves the board folder; copy the file inside it and use a relative path")
            return
        if not p.is_file():
            errors.append(f"{where}: {rel} not found")
            return
        ext = p.suffix.lower()
        if kinds and ext not in kinds:
            errors.append(f"{where}: {rel} is not a type the page can show here ({', '.join(sorted(kinds))})")
        if ext == ".mov":
            warnings.append(f"{where}: {rel} is a .mov; most browsers cannot play ProRes or other QuickTime codecs. "
                            "Prefer H.264 .mp4")

    for key in ("title",):
        if not str(data.get(key) or "").strip():
            errors.append(f"{key}: missing")
    if data.get("lang") not in (None, "en", "zh"):
        warnings.append(f"lang: {data.get('lang')!r} is not \"en\" or \"zh\"; the page uses English labels")
    if not str(data.get("round") or "").strip():
        warnings.append("round: missing; notes are saved under \"r1\" until it is set")

    brief = data.get("brief")
    fps = 30.0
    if not isinstance(brief, dict):
        errors.append("brief: missing (needs at least purpose and format)")
        brief = {}
    if not str(brief.get("purpose") or "").strip():
        errors.append("brief.purpose: missing")
    fmt = brief.get("format")
    if not isinstance(fmt, dict):
        errors.append("brief.format: missing ({\"w\": 1920, \"h\": 1080, \"fps\": 30})")
    else:
        for k in ("w", "h", "fps"):
            if _num(fmt.get(k), 0) <= 0:
                errors.append(f"brief.format.{k}: must be a positive number")
        fps = _num(fmt.get("fps"), 30) or 30
    for i, ref in enumerate(brief.get("references") or []):
        if isinstance(ref, dict) and ref.get("path"):
            path_ok(ref["path"], f"brief.references[{i}].path")
        an = ref.get("analysis") if isinstance(ref, dict) else None
        if an is None:
            continue
        rw = f"brief.references[{i}] ({ref.get('label') or i}).analysis"
        if not isinstance(an, dict):
            errors.append(f"{rw}: must be the object analyze_reference.py writes")
            continue
        path_ok(an.get("sheet"), f"{rw}.sheet", IMAGE_EXT)
        if not isinstance(an.get("shots", []), list):
            errors.append(f"{rw}.shots: must be a list")
        for j, s in enumerate(an.get("shots") or []):
            if not isinstance(s, dict) or not (0 <= _num(s.get("from"), -1) < _num(s.get("to"), -1)):
                errors.append(f"{rw}.shots[{j}]: from/to must be 0 <= from < to")
                continue
            path_ok(s.get("thumb"), f"{rw}.shots[{j}].thumb", IMAGE_EXT)
        for c in list(an.get("palette") or []) + [c for s in an.get("shots") or [] if isinstance(s, dict)
                                                   for c in s.get("palette") or []]:
            if not (isinstance(c, str) and HEX_RE.match(c)):
                warnings.append(f"{rw}: palette entry {c!r} is not a hex colour")
                break
        if an.get("shots") and not (isinstance(ref.get("path"), str) and Path(ref["path"]).suffix.lower() in VIDEO_EXT):
            warnings.append(f"{rw}: the reference's path is not a video, so its shot strip cannot seek")
        look = an.get("look")
        if look is not None and not isinstance(look, dict):
            errors.append(f"{rw}.look: must be the object analyze_reference.py writes")
        elif look:
            for k in ("stills", "strips"):
                for j, q in enumerate(look.get(k) or []):
                    path_ok(q, f"{rw}.look.{k}[{j}]", IMAGE_EXT)
    ref_labels = {r.get("label") for r in brief.get("references") or [] if isinstance(r, dict) and r.get("label")}
    for i, ref in enumerate(brief.get("references") or []):
        pr = ref.get("profile") if isinstance(ref, dict) else None
        if pr is None:
            continue
        rw = f"brief.references[{i}] ({ref.get('label') or i}).profile"
        if not isinstance(pr, dict) or not all(isinstance(v, str) for v in pr.values()):
            errors.append(f"{rw}: must be an object of text, one entry per quality (palette, light, type, motion...)")

    tr = data.get("treatment")
    if tr is not None:
        if not isinstance(tr, dict):
            errors.append("treatment: must be an object {logline, idea, arc, tone, world, why}")
        else:
            for k in ("logline", "idea", "tone", "world", "why"):
                if tr.get(k) is not None and not isinstance(tr.get(k), str):
                    errors.append(f"treatment.{k}: must be text")
            for k in ("logline", "idea"):
                if not str(tr.get(k) or "").strip():
                    warnings.append(f"treatment.{k}: missing; the treatment is the film in a breath and its one idea")
            arc = tr.get("arc")
            if arc is not None and not isinstance(arc, list):
                errors.append("treatment.arc: must be a list of {part, what, from?, to?}")
            for j, p in enumerate(arc if isinstance(arc, list) else []):
                if not isinstance(p, dict) or not str(p.get("what") or p.get("part") or "").strip():
                    errors.append(f"treatment.arc[{j}]: needs a part and what happens in it")
                    continue
                if p.get("from") is not None or p.get("to") is not None:
                    a, b = _num(p.get("from"), -1), _num(p.get("to"), -1)
                    dur = _num((data.get("timing") or {}).get("duration"), 0) if isinstance(data.get("timing"), dict) else 0
                    if not (0 <= a < b):
                        warnings.append(f"treatment.arc[{j}] ({p.get('part')}): from/to must be 0 <= from < to (seconds)")
                    elif dur and b > dur + 1e-3:
                        warnings.append(f"treatment.arc[{j}] ({p.get('part')}): ends after the film ({b} > {dur})")

    insp = data.get("inspiration")
    if insp is not None:
        if not isinstance(insp, dict) or not isinstance(insp.get("styles", []), list):
            errors.append("inspiration: must be {\"styles\": [style ids], \"note\": \"…\"}")
        else:
            cat = style_catalog()
            for sid in insp.get("styles") or []:
                if not isinstance(sid, str) or not sid:
                    errors.append("inspiration.styles: each entry is a style id from assets/styles/styles.js")
                elif cat is not None and sid not in cat:
                    warnings.append(f"inspiration.styles: {sid!r} is not in the style catalogue; the page skips it")

    timing = data.get("timing")
    duration = 0.0
    if not isinstance(timing, dict):
        errors.append("timing: missing (needs at least source and duration)")
        timing = {}
    if timing.get("source") not in SOURCES:
        errors.append(f"timing.source: must be one of {', '.join(SOURCES)}")
    duration = _num(timing.get("duration"), 0)
    if duration <= 0:
        errors.append("timing.duration: must be a positive number of seconds")
    path_ok(timing.get("audio"), "timing.audio", AUDIO_EXT | VIDEO_EXT)
    if timing.get("source") == "music" and not timing.get("bpm"):
        warnings.append("timing.bpm: missing for a music-timed film; the timeline shows seconds instead of bars")
    if timing.get("bpm") is not None and _num(timing.get("bpm"), 0) <= 0:
        errors.append("timing.bpm: must be a positive number")
    if brief.get("length") and duration and abs(_num(brief.get("length")) - duration) > 1.0:
        warnings.append(f"brief.length ({brief.get('length')} s) and timing.duration ({duration} s) differ by more "
                        "than a second")
    eps = 1e-3
    prev = -1e9
    for i, s in enumerate(timing.get("sections") or []):
        a, b = _num(s.get("from"), -1), _num(s.get("to"), -1)
        if not (0 <= a < b):
            errors.append(f"timing.sections[{i}] ({s.get('name')}): from/to must be 0 <= from < to")
        elif duration and b > duration + eps:
            warnings.append(f"timing.sections[{i}] ({s.get('name')}): ends after the film ({b} > {duration})")
        if a < prev - eps:
            warnings.append(f"timing.sections[{i}] ({s.get('name')}): starts before the previous section ends")
        prev = max(prev, b)
    for i, h in enumerate(timing.get("hits") or []):
        t = _num(h.get("t"), -1)
        if t < 0 or (duration and t > duration + eps):
            warnings.append(f"timing.hits[{i}] ({h.get('label')}): t={h.get('t')} is outside the film")
    for i, v in enumerate(timing.get("vo") or []):
        if not (0 <= _num(v.get("from"), -1) < _num(v.get("to"), -1)):
            warnings.append(f"timing.vo[{i}]: from/to must be 0 <= from < to")

    fact_ids = set()
    for i, f in enumerate(data.get("facts") or []):
        fid = f.get("id") if isinstance(f, dict) else None
        if not fid:
            errors.append(f"facts[{i}]: missing id")
        elif fid in fact_ids:
            errors.append(f"facts[{i}]: id {fid!r} is used twice")
        else:
            fact_ids.add(fid)
        if isinstance(f, dict) and not f.get("source"):
            warnings.append(f"facts[{i}] ({fid}): no source; every figure the film shows needs one")

    scene_ids, shot_ids = set(), set()
    prev_scene_end = -1e9
    prev_shot_end = -1e9
    for i, sc in enumerate(data.get("scenes") or []):
        if not isinstance(sc, dict):
            errors.append(f"scenes[{i}]: must be an object")
            continue
        sid = sc.get("id")
        where = f"scene {sid or i}"
        if not sid:
            errors.append(f"scenes[{i}]: missing id")
        elif sid in scene_ids:
            errors.append(f"scenes[{i}]: id {sid!r} is used twice")
        scene_ids.add(sid)
        a, b = _num(sc.get("from"), -1), _num(sc.get("to"), -1)
        if not (0 <= a < b):
            errors.append(f"{where}: from/to must be 0 <= from < to")
        else:
            if a < prev_scene_end - eps:
                errors.append(f"{where}: starts at {a} before the previous scene ends at {prev_scene_end} "
                              "(scenes must be in time order and not overlap)")
            if duration and b > duration + eps:
                errors.append(f"{where}: ends at {b}, after the film ({duration})")
            else:  # a scene that ends past the film is reported once, not again for every scene after it
                prev_scene_end = b
        for j, sh in enumerate(sc.get("shots") or []):
            if not isinstance(sh, dict):
                errors.append(f"{where}.shots[{j}]: must be an object")
                continue
            hid = sh.get("id")
            hw = f"shot {hid or f'{sid}[{j}]'}"
            if not hid:
                errors.append(f"{where}.shots[{j}]: missing id")
            elif hid in shot_ids or hid in scene_ids:
                errors.append(f"{hw}: id is used twice (shot ids are unique across the film)")
            shot_ids.add(hid)
            sa, sb = _num(sh.get("from"), -1), _num(sh.get("to"), -1)
            if not (0 <= sa < sb):
                errors.append(f"{hw}: from/to must be 0 <= from < to")
            else:
                if duration and sb > duration + eps:
                    errors.append(f"{hw}: ends at {sb}, after the film ({duration})")
                if sa < prev_shot_end - eps:
                    errors.append(f"{hw}: starts at {sa} before the previous shot ends at {prev_shot_end} "
                                  "(shots must be in time order and not overlap)")
                if 0 <= a < b and (sa < a - eps or sb > b + eps):
                    warnings.append(f"{hw}: {sa}–{sb} lies outside its scene ({a}–{b})")
                if not (duration and sb > duration + eps):
                    prev_shot_end = sb
            for fid in sh.get("facts") or []:
                if fid not in fact_ids:
                    errors.append(f"{hw}: fact {fid!r} is not in facts[]")
            if sh.get("status") not in (None,) + SHOT_STATUS:
                warnings.append(f"{hw}: status {sh.get('status')!r} is not one of {', '.join(SHOT_STATUS)}")
            if sh.get("text") is not None and not isinstance(sh.get("text"), list):
                errors.append(f"{hw}: text must be a list of the on-screen words")
            if "v" in sh and shot_v(sh, None) is None:
                errors.append(f"{hw}: v must be a positive integer (the shot's version: 1, 2, 3, …)")
            path_ok(sh.get("frame"), f"{hw}.frame", IMAGE_EXT | VIDEO_EXT)

    dec_ids = set()
    for i, d in enumerate(data.get("decisions") or []):
        did = d.get("id") if isinstance(d, dict) else None
        where = f"decision {did or i}"
        if not did:
            errors.append(f"decisions[{i}]: missing id")
            continue
        if did in dec_ids:
            errors.append(f"{where}: id is used twice")
        dec_ids.add(did)
        opts = [o.get("id") for o in d.get("options") or [] if isinstance(o, dict)]
        if len(opts) < 2:
            warnings.append(f"{where}: fewer than two options")
        if len(set(opts)) != len(opts) or None in opts:
            errors.append(f"{where}: every option needs an id, unique within the decision")
        if "other" in opts:
            errors.append(f"{where}: \"other\" is reserved for the user's own answer; rename that option")
        if d.get("recommend") is None:
            warnings.append(f"{where}: no recommendation; say which option you recommend and why")
        elif d.get("recommend") not in opts:
            errors.append(f"{where}: recommend {d.get('recommend')!r} is not one of its option ids")
        elif not d.get("why"):
            warnings.append(f"{where}: the recommendation has no why")
        path_ok(d.get("figure"), f"{where}.figure", IMAGE_EXT | VIDEO_EXT)
        shown = 0
        for j, o in enumerate(d.get("options") or []):
            if isinstance(o, dict) and o.get("figure"):
                shown += 1
                path_ok(o.get("figure"), f"{where}.options[{j}].figure", IMAGE_EXT | VIDEO_EXT | AUDIO_EXT)
        if 0 < shown < len(opts):
            warnings.append(f"{where}: {shown} of {len(opts)} options have a figure; show every option the same way, "
                            "or none, so no option looks favoured")
        for k in ("plain", "more"):
            if d.get(k) is not None and not isinstance(d.get(k), str):
                errors.append(f"{where}.{k}: must be text")
        cost = d.get("cost")
        if cost is not None:
            if not isinstance(cost, dict):
                errors.append(f"{where}.cost: must be {{amount, service, basis, paid}}")
            else:
                if not opts:
                    warnings.append(f"{where}: a cost gate needs options (such as approve and decline) so the user "
                                    "can answer it")
                elif not any(approving(o) for o in d.get("options") or []):
                    warnings.append(f"{where}: no option approves the spend; give that option the id \"approve\" or "
                                    "\"approve\": true, so the Decisions tab can add up what was approved")
                if cost.get("amount") in (None, ""):
                    warnings.append(f"{where}.cost: no amount; say what it will cost, even as an estimate (≈ $4)")
                elif cost.get("paid", True) is not False and cost_value(cost)[0] is None:
                    warnings.append(f"{where}.cost: amount {cost.get('amount')!r} has no number to add up; add "
                                    "\"value\" (a number) and \"currency\"")
                if cost.get("paid") is not None and not isinstance(cost.get("paid"), bool):
                    warnings.append(f"{where}.cost.paid: true or false")
                if not cost.get("service"):
                    warnings.append(f"{where}.cost: no service; name what is paid for")

    rounds = set()
    for i, r in enumerate(data.get("demos") or []):
        if not isinstance(r, dict):
            errors.append(f"demos[{i}]: must be an object")
            continue
        rn = r.get("round")
        where = f"demos round {rn or i}"
        if not rn:
            errors.append(f"demos[{i}]: missing round")
        elif rn in rounds:
            errors.append(f"{where}: round {rn!r} appears twice in demos[]")
        rounds.add(rn)
        sl = r.get("slice")
        if isinstance(sl, dict):
            a, b = _num(sl.get("from"), -1), _num(sl.get("to"), -1)
            if not (0 <= a < b) or (duration and b > duration + eps):
                errors.append(f"{where}.slice: from/to must lie inside the film with from < to")
        path_ok(r.get("brief"), f"{where}.brief")
        ids = set()
        items = r.get("items") or []
        if not items:
            warnings.append(f"{where}: no items")
        for j, it in enumerate(items):
            iid = it.get("id") if isinstance(it, dict) else None
            iw = f"{where} demo {iid or j}"
            if not iid:
                errors.append(f"{where}.items[{j}]: missing id")
                continue
            if iid in ids:
                errors.append(f"{iw}: id is used twice in this round")
            if iid == "mix":
                errors.append(f"{iw}: \"mix\" is reserved for a mixed pick; rename the demo")
            ids.add(iid)
            path_ok(it.get("video"), f"{iw}.video", VIDEO_EXT)
            path_ok(it.get("poster"), f"{iw}.poster", IMAGE_EXT)
            path_ok(it.get("sheet"), f"{iw}.sheet", IMAGE_EXT)
            live = it.get("live")
            if live not in (None, ""):
                lp = safe_path(base, live) if isinstance(live, str) and not is_url(live) else None
                demos_dir = (base / "demos").resolve()
                if lp is None or demos_dir not in lp.parents:
                    errors.append(f"{iw}.live: {live!r} must be a page inside the board folder's demos/ (such as "
                                  "demos/r1/A/index.html); only files there are served to live demos")
                elif lp.suffix.lower() not in (".html", ".htm"):
                    errors.append(f"{iw}.live: {live} is not an .html page")
                elif not lp.is_file():
                    errors.append(f"{iw}.live: {live} not found")
                else:
                    try:
                        page = lp.read_text(encoding="utf-8", errors="replace")
                    except OSError:
                        page = ""
                    if "film-live" not in page:
                        warnings.append(f"{iw}.live: {live} does not load film-live.js, so it cannot follow the "
                                        "board's clock; copy assets/live/film-live.js next to it and include it")
            if it.get("params") is not None:
                errors.extend(param_problems(it.get("params"), iw))
                if not live:
                    warnings.append(f"{iw}: params are shown only under a live demo; add \"live\"")
            if not it.get("video") and not it.get("poster") and not live:
                warnings.append(f"{iw}: neither video nor poster; the card has nothing to show")
            m = it.get("match")
            if m is not None:
                rows = m.get("rows") if isinstance(m, dict) else None
                if not isinstance(rows, list) or not all(isinstance(r, dict) and isinstance(r.get("what"), str)
                                                         and isinstance(r.get("close"), bool) for r in rows):
                    errors.append(f"{iw}.match: must be the match object analyze_reference.py --compare writes "
                                  "({ref, close, of, rows: [{what, ref, ours, close, hint}]})")
                elif m.get("ref") and m["ref"] not in ref_labels:
                    warnings.append(f"{iw}.match.ref: {m['ref']!r} is not the label of a brief reference")
            for k in ("idea", "method", "cost", "risk"):
                if not it.get(k):
                    warnings.append(f"{iw}: no {k}")
            stage, lo = it.get("stage"), it.get("leaves_out")
            if stage is not None and stage not in DEMO_STAGES:
                errors.append(f"{iw}.stage: {stage!r} must be one of {', '.join(DEMO_STAGES)}")
            if lo is not None and not (isinstance(lo, list) and all(isinstance(x, str) for x in lo)):
                errors.append(f"{iw}.leaves_out: a list of short texts, one per decided thing it does not show yet")
            newest = i == len(data.get("demos") or []) - 1
            if newest and i > 0 and stage is None:
                warnings.append(f"{iw}: no stage. Say what the user is looking at: \"look\" (the same slice in "
                                "different styles), \"element\" (one part tried on the approved film) or \"final\" "
                                "(everything decided, at final quality)")
            if newest and stage in ("element", "final") and lo is None:
                warnings.append(f"{iw}: no leaves_out. List what the film has decided that this demo does not show "
                                "yet (an empty list when it shows everything), so the user judges it for what it is")
            if stage == "final" and lo:
                warnings.append(f"{iw}: stage final but it leaves out {len(lo)} decided thing(s); call it "
                                "\"element\", or build them in")

    cut_ids = set()
    for i, c in enumerate(data.get("cuts") or []):
        cid = c.get("id") if isinstance(c, dict) else None
        if not cid:
            errors.append(f"cuts[{i}]: missing id")
            continue
        if cid in cut_ids:
            errors.append(f"cut {cid}: id is used twice")
        cut_ids.add(cid)
        path_ok(c.get("video"), f"cut {cid}.video", VIDEO_EXT, optional=False)

    rep_ids = set()
    for i, r in enumerate(data.get("reports") or []):
        rid = r.get("id") if isinstance(r, dict) else None
        if rid in rep_ids:
            errors.append(f"reports[{i}]: id {rid!r} is used twice")
        rep_ids.add(rid)
        for k in ("before", "after"):
            path_ok((r or {}).get(k), f"report {rid or i}.{k}", IMAGE_EXT | VIDEO_EXT)
    return errors, warnings


def last_archived_board(base: Path):
    """(round name, archive doc) of the newest archived round that holds a copy of board.json, or (None, None)."""
    for r in reversed(read_archive(base)):
        try:
            doc = read_json(r["path"])
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict) and isinstance(doc.get("board"), dict):
            return r["round"], doc
    return None, None


def changed_shots(data: dict, base: Path, doc: dict) -> dict:
    """{shot id: [what changed]} between an archived board copy and board.json now."""
    old_shots = {sh.get("id"): sh for _, sh in all_shots(doc.get("board") or {})}
    old_frames = doc.get("frames") if isinstance(doc.get("frames"), dict) else {}
    frames_now = frame_hashes(data, base)
    out = {}
    for _, sh in all_shots(data):
        sid = sh.get("id")
        old = old_shots.get(sid)
        if not sid or old is None:
            continue
        diff = [k for k in SHOT_FIELDS if old.get(k) != sh.get(k)]
        if "frame" not in diff and sid in old_frames and frames_now.get(sid) != old_frames.get(sid):
            diff.append("frame file")
        if diff:
            out[sid] = diff
    return out


def check_history(data: dict, base: Path) -> list:
    """Warnings from comparing the board with the last round's copy, the ledger and the open notes."""
    warnings = []
    rnd, doc = last_archived_board(base)
    changed = {}
    if doc:
        changed = changed_shots(data, base, doc)
        old_shots = {sh.get("id"): sh for _, sh in all_shots(doc["board"])}
        for _, sh in all_shots(data):
            sid = sh.get("id")
            if sid not in old_shots:
                continue
            ov, nv = shot_v(old_shots[sid]), shot_v(sh)
            if ov is None or nv is None:
                continue
            if sid in changed and nv <= ov:
                warnings.append(f"shot {sid}: changed since round {rnd} ({', '.join(changed[sid])}) but v is still "
                                f"{nv}; set \"v\": {ov + 1} and \"status\": \"revised\"")
            elif nv < ov:
                warnings.append(f"shot {sid}: v went down from {ov} (round {rnd}) to {nv}; versions only go up")
    ledger = ledger_now(board_files(base / "board.json"), data.get("round") or "r1")
    scene_of = {sh.get("id"): sc.get("id") for sc, sh in all_shots(data)}
    whole = []
    for rule in live_rules(ledger["rules"]):
        tgs = [t for t in rule.get("targets") or [] if isinstance(t, dict)]
        if changed and not any(t.get("kind") in ("shot", "scene") for t in tgs):
            whole.append(rule)  # a rule on the whole film (a spec, or a note on the brief) holds in every shot
            continue
        hit = sorted({t.get("id") for t in tgs if (
            (t.get("kind") == "shot" and t.get("id") in changed)
            or (t.get("kind") == "scene" and t.get("id") in {scene_of.get(s) for s in changed}))})
        if hit:
            shots = sorted(s for s in changed if s in hit or scene_of.get(s) in hit)
            warnings.append(f"standing rule {rule.get('id')} ({rule.get('state')}"
                            + (f", from {rule['note']}" if rule.get("note") else "") + f") on {', '.join(shots)} "
                            f"(changed since round {rnd}): \"{one_line(rule.get('text'), 160)}\"; check it still holds "
                            "before the round goes out")
    if whole:
        warnings.append(f"{len(whole)} standing rule(s) on the whole film, and {', '.join(sorted(changed))} changed "
                        f"since round {rnd}: check each still holds there before the round goes out: "
                        + "; ".join(f"{r.get('id')} ({r.get('state')}) \"{one_line(r.get('text'), 100)}\"" for r in whole))
    try:
        fb = load_feedback(base / "feedback.json")
    except (OSError, ValueError):
        fb = empty_feedback()
    changes = {c.get("id"): c for c in ledger["changes"]}
    for root, _ in threads(fb["notes"]):
        st = root.get("status")
        if st == "fixed":
            cid = next((h.get("change") for h in reversed(root.get("history") or []) if h.get("status") == "fixed"),
                       None)
            for t in (changes.get(cid) or {}).get("targets") or []:
                sh = find_shot(data, t.get("id")) if t.get("kind") == "shot" else None
                nv = shot_v(sh) if sh else None
                if sh and nv and isinstance(t.get("v"), int) and nv > t["v"]:
                    warnings.append(f"{root.get('id')} was fixed on {t['id']} v{t['v']} ({cid}); the shot is now v{nv}: "
                                    "check the fix still holds")
        if st != "verified" and not target_exists(data, root.get("target") or {}, ledger):
            t = root.get("target") or {}
            warnings.append(f"{root.get('id')} ({st}) is on {t.get('kind')} {t.get('id') or ''}".rstrip()
                            + ", which is no longer on the board; answer it or say where it went")
    return warnings


def timing_of(doc) -> dict | None:
    """The timing object in a timing.json, or in a board.json (its "timing")."""
    if isinstance(doc, dict) and isinstance(doc.get("timing"), dict):
        doc = doc["timing"]
    return doc if isinstance(doc, dict) and ("bpm" in doc or "offset" in doc or "source" in doc) else None


def timing_diff(a: dict, b: dict) -> list:
    """How two timing objects' beat grids differ: bpm, offset (the first downbeat) and beats per bar."""
    out = []
    if abs(_num(a.get("bpm")) - _num(b.get("bpm"))) > 0.005:
        out.append(f"bpm {_num(a.get('bpm')):g} vs {_num(b.get('bpm')):g}")
    if abs(_num(a.get("offset")) - _num(b.get("offset"))) > 0.0015:
        out.append(f"first downbeat {_num(a.get('offset')):.3f} s vs {_num(b.get('offset')):.3f} s")
    if int(_num(a.get("beatsPerBar"), 4) or 4) != int(_num(b.get("beatsPerBar"), 4) or 4):
        out.append(f"{int(_num(a.get('beatsPerBar'), 4) or 4)} vs {int(_num(b.get('beatsPerBar'), 4) or 4)} beats per bar")
    return out


def timing_warnings(data: dict, base: Path) -> list:
    """board.json's timing is the one beat grid. A timing*.json next to it on another grid (an untrimmed track, an
    old analysis) is a trap: a script given that file checks the wrong beats."""
    mine = data.get("timing") if isinstance(data.get("timing"), dict) else {}
    if not mine.get("bpm"):
        return []
    out = []
    for f in sorted(base.glob("timing*.json")):
        try:
            other = timing_of(read_json(f))
        except (OSError, ValueError):
            continue
        if not other or not other.get("bpm"):
            continue
        diff = timing_diff(other, mine)
        if diff:
            out.append(f"{f.name} is on another beat grid than board.json's timing ({f.name} vs board.json: "
                       f"{'; '.join(diff)}). board.json is the one source: pass --timing board.json to beatcheck.py "
                       f"and sheet.py, and delete {f.name} or rename it to say what it is (such as "
                       f"{f.stem}.untrimmed.txt)")
    return out


def read_owner(files: dict) -> dict:
    try:
        own = read_json(files["owner"])
    except (OSError, ValueError):
        return {}
    return own if isinstance(own, dict) and isinstance(own.get("name"), str) and own["name"].strip() else {}


def owner_warnings(files: dict, name: str | None) -> list:
    """Two agent sessions working in one board folder overwrite each other's edits. owner.json says which session
    owns it (handoff --owner); a different --name, or another name on the board's last action, is warned about."""
    own = read_owner(files)
    if not own:
        return []
    out = []
    since = f" since {own.get('at')}" if own.get("at") else ""
    if name and name != own["name"]:
        out.append(f"this board folder is owned by the session {own['name']}{since} (handoff --owner); you are "
                   f"{name}. Two sessions editing one folder overwrite each other: ask the user before you edit, or "
                   f"take it over with: board.py handoff {files['board']} --owner {name}")
    try:
        agent = (load_feedback(files["feedback"]).get("agent") or {}) if files["feedback"].is_file() else {}
    except (OSError, ValueError):
        agent = {}
    if (agent.get("name") and agent["name"] != own["name"] and agent["name"] != name
            and parse_time(agent.get("at")) >= parse_time(own.get("at"))):
        out.append(f"{agent['name']} acted on the board at {agent.get('at')} (wait, reply or fix), but the folder is "
                   f"owned by {own['name']}{since}: two sessions may be working on it")
    return out


def cmd_check(a) -> int:
    board = Path(a.board).resolve()
    data = load_board(board)
    errors, warnings = check(data, board.parent)
    if not errors:
        warnings += check_history(data, board.parent)
    warnings += timing_warnings(data, board.parent) + owner_warnings(board_files(board), a.name)
    warnings += rule_warnings(ledger_now(board_files(board), data.get("round") or "r1")["rules"])
    for e in errors:
        print(f"error: {e}")
    for w in warnings:
        print(f"warning: {w}")
    shots = len(all_shots(data))
    demos = sum(len(r.get("items") or []) for r in data.get("demos") or [] if isinstance(r, dict))
    rules = ledger_now(board_files(board), data.get("round") or "r1")["rules"]
    print(f"{board}: {len(errors)} error(s), {len(warnings)} warning(s); {len(data.get('scenes') or [])} scenes, "
          f"{shots} shots, {demos} demos in {len(data.get('demos') or [])} round(s), "
          f"{len(data.get('decisions') or [])} decisions, {len(data.get('cuts') or [])} cuts, "
          f"standing rules: {rule_counts(rules)}")
    return 1 if errors else 0


# ---------------------------------------------------------------- feedback.json

def empty_feedback() -> dict:
    return {"notes": [], "picks": {k: {} for k in PICK_KINDS}, "done": None, "agent": None, "rev": 0, "seq": 0}


def note_number(nid) -> int:
    m = re.match(r"^n(\d+)$", str(nid or ""))
    return int(m.group(1)) if m else 0


def migrate_notes(notes: list) -> None:
    """v0.1 notes carried `resolved`; a root now has `status` and `history`. Replies carry neither."""
    ids = {n.get("id") for n in notes}
    for n in notes:
        resolved = n.pop("resolved", None)
        if n.get("parent") in ids:
            n.pop("status", None)
            continue
        if n.get("status") not in NOTE_STATUS:
            n["status"] = "verified" if resolved is True else "open"
        if not isinstance(n.get("history"), list):
            n["history"] = []


def load_feedback(path: Path) -> dict:
    fb = empty_feedback()
    if path.is_file():
        raw = read_json(path)
        if isinstance(raw, dict):
            fb.update({k: raw[k] for k in ("notes", "picks", "done", "agent", "rev", "seq") if k in raw})
    fb["notes"] = [n for n in fb.get("notes") or [] if isinstance(n, dict)]
    migrate_notes(fb["notes"])
    picks = fb.get("picks") if isinstance(fb.get("picks"), dict) else {}
    for k in PICK_KINDS:
        if not isinstance(picks.get(k), dict):
            picks[k] = {}
    fb["picks"] = picks
    fb["rev"] = int(_num(fb.get("rev"), 0))
    fb["seq"] = max([int(_num(fb.get("seq"), 0))] + [note_number(n.get("id")) for n in fb["notes"]])
    return fb


def empty_ledger() -> dict:
    return {"changes": [], "rules": [], "rule_seq": 0}


def rule_number(rid) -> int:
    m = re.match(r"^R(\d+)$", str(rid or ""), re.I)
    return int(m.group(1)) if m else 0


def load_ledger(path: Path) -> dict:
    led = empty_ledger()
    if path.is_file():
        try:
            raw = read_json(path)
        except ValueError:
            raw = None
        if isinstance(raw, dict):
            for k in ("changes", "rules"):
                if isinstance(raw.get(k), list):
                    led[k] = [x for x in raw[k] if isinstance(x, dict)]
            led["rule_seq"] = int(_num(raw.get("rule_seq"), 0))
    migrate_rules(led)
    return led


def migrate_rules(led: dict) -> None:
    """Rules before 0.2 had no id and no state: each gets the next id (R1, R2, ...) in its order, and the state
    "confirmed", since only a confirmed note made a rule then. Ids are never reused: `rule_seq` remembers the
    highest ever given. The same file always gets the same ids, so a read before the next write agrees with it."""
    seq = max([led.get("rule_seq") or 0] + [rule_number(r.get("id")) for r in led["rules"]])
    for r in led["rules"]:
        if not rule_number(r.get("id")):
            seq += 1
            r["id"] = f"R{seq}"
        if r.get("state") not in RULE_STATES:
            r["state"] = "confirmed"
            if r.get("at"):
                r.setdefault("confirmed", r["at"])
    led["rule_seq"] = seq


def new_rule(ledger: dict, **fields) -> dict:
    ledger["rule_seq"] = max([ledger.get("rule_seq") or 0] + [rule_number(r.get("id")) for r in ledger["rules"]]) + 1
    rule = {"id": f"R{ledger['rule_seq']}", **fields}
    ledger["rules"].append(rule)
    return rule


def find_rule(ledger: dict, rid: str) -> dict | None:
    n = rule_number(rid)
    return next((r for r in ledger["rules"] if n and rule_number(r.get("id")) == n), None)


def live_rules(rules: list) -> list:
    """The rules later work must keep: pending and confirmed ones (not proposals, not replaced ones)."""
    return [r for r in rules or [] if r.get("state") in LIVE_RULE]


def replace_rule(ledger: dict, fb: dict, old: dict, new: dict, keep_notes=()) -> None:
    """Mark `old` replaced by `new`. A note the old rule came from stops making rules, unless it is one of
    keep_notes (the note the new rule came from)."""
    old.update(state="replaced", replaced_by=new["id"], replaced=now())
    old.pop("confirmed", None)
    new["replaces"] = sorted(set((new.get("replaces") or []) + [old["id"]]), key=rule_number)
    if old.get("note") and old["note"] not in keep_notes:
        root = thread_root(fb["notes"], old["note"])
        if root is not None:
            root["rule_dropped"] = True


def revisit_text(rule: dict) -> str:
    """Where the replaced rule's old wording may still stand, for the agent to revise now."""
    tg = ", ".join(f"{t.get('kind')} {t.get('id')}" if t.get("id") else str(t.get("kind"))
                   for t in rule.get("targets") or [] if isinstance(t, dict))
    return ((f"its targets ({tg}), " if tg else "every shot (it was a whole-film rule), ")
            + "the treatment, the brief and the style brief if one is written, and any open card or demo card "
            "built on it: rewrite what still says the old thing in place (the ledger keeps the history)")


def stay_go_text(ledger: dict, gone: list) -> str:
    """After rules stop holding: ask the agent to tell the user, rule by rule, what goes and what stays."""
    goes = "\n".join(f"    {r['id']}" + (f" (replaced by {r['replaced_by']})" if r.get("replaced_by") else " (dropped)")
                     + f": {one_line(r.get('text'), 110)}" for r in gone)
    live = live_rules(ledger.get("rules") or [])
    stays = "\n".join(f"    {r['id']} [{r.get('state')}]: {one_line(r.get('text'), 110)}" for r in live) or "    (none)"
    return ("Tell the user, rule by rule, which standing rules this change drops and which still hold, in your "
            "message or on a card, before you build on it, and ask about any their words leave open. They see "
            "the new round, not the ledger: a rule that disappears without a word reads as their decision lost.\n"
            f"  Goes:\n{goes}\n  Still holds:\n{stays}")


def update_feedback(path: Path, change, bump: bool = True):
    """Apply change(fb) under the cross-process lock and save; bump the revision the pages wait on."""
    with file_lock(path):
        fb = load_feedback(path)
        result = change(fb)
        if bump:
            fb["rev"] += 1
        write_json(path, fb)
    return result


def update_both(files: dict, change):
    """Apply change(fb, ledger) to feedback.json and ledger.json in one step. The lock order is always
    feedback.json then ledger.json, so the server and the commands never wait on each other in a circle. The
    ledger is written first: a page that sees the new rev then also sees the new ledger."""
    with file_lock(files["feedback"]):
        with file_lock(files["ledger"]):
            fb = load_feedback(files["feedback"])
            ledger = load_ledger(files["ledger"])
            before = json.dumps(ledger, sort_keys=True)
            result = change(fb, ledger)
            if json.dumps(ledger, sort_keys=True) != before:
                write_json(files["ledger"], ledger)
            fb["rev"] += 1
            write_json(files["feedback"], fb)
    return result


def ledger_now(files: dict, rnd: str, save: bool = False) -> dict:
    """The ledger with its note rules in step with feedback.json (a board from before 0.2 has fixed notes whose
    --rule never became a rule). save=True writes it when that changed it; check reads only."""
    if not files["feedback"].is_file():
        return load_ledger(files["ledger"])
    if not save:
        ledger = load_ledger(files["ledger"])
        try:
            sync_rules(load_feedback(files["feedback"]), ledger, rnd)
        except (OSError, ValueError):
            pass
        return ledger
    with file_lock(files["feedback"]):
        with file_lock(files["ledger"]):
            fb = load_feedback(files["feedback"])
            ledger = load_ledger(files["ledger"])
            before = json.dumps(ledger, sort_keys=True)
            sync_rules(fb, ledger, rnd)
            if json.dumps(ledger, sort_keys=True) != before:
                write_json(files["ledger"], ledger)
                fb["rev"] += 1  # open pages show the rules
                write_json(files["feedback"], fb)
    return ledger


def new_note(fb: dict, **fields) -> dict:
    """A new note with the next id. Ids are never reused: `seq` remembers the highest ever given, even after a
    round archived the note or the user deleted it; an uploads folder left by an older board is skipped too."""
    seq = max([int(_num(fb.get("seq"), 0))] + [note_number(n.get("id")) for n in fb["notes"]]) + 1
    base = fields.pop("_base", None)
    while base is not None and (Path(base) / "uploads" / f"n{seq}").exists():
        seq += 1
    fb["seq"] = seq
    note = {"id": f"n{seq}", "round": fields.pop("round"), "at": now(), **fields}
    note.setdefault("parent", None)
    if not note["parent"]:
        note.setdefault("status", "open")
        note.setdefault("history", [])
    fb["notes"].append(note)
    return note


def note_rule_text(root: dict) -> str | None:
    """The rule a root note carries: its `rule` (written with fix --rule, or with the note), else, once the user
    confirmed it, the note's own text. None when it has none, or the agent dropped it."""
    if root.get("rule_dropped"):
        return None
    if isinstance(root.get("rule"), str) and root["rule"].strip():
        return one_line(root["rule"], 500)
    if root.get("status") == "verified":
        return one_line(root.get("text"), 500)
    return None


def sync_rules(fb: dict, ledger: dict, rnd: str, by: str | None = None) -> list:
    """Keep the note rules in step with the notes still in feedback.json. A note with a `rule` has its standing
    rule from the moment the rule is written: "pending" until the user confirms the note, then "confirmed"; a
    reopen sends it back to pending (the fix was not right; the rule still holds). A confirmed note without a
    `rule` makes a rule of its own text, which goes again if the note is reopened. Rules from a spec (no note)
    and rules of notes a round already archived stay as they are. Returns the rules added."""
    roots = {r.get("id"): r for r, _ in threads(fb["notes"])}
    kept, have = [], set()
    for r in ledger["rules"]:
        nid = r.get("note")
        if not nid or nid not in roots or r.get("state") == "replaced":
            kept.append(r)
            continue
        text = note_rule_text(roots[nid])
        if text is None or nid in have:
            continue
        have.add(nid)
        verified = roots[nid].get("status") == "verified"
        r.update(text=text, state="confirmed" if verified else "pending", targets=rule_targets(roots[nid], ledger))
        if verified:
            r.setdefault("confirmed", now())
        else:
            r.pop("confirmed", None)
        kept.append(r)
    ledger["rules"] = kept
    added = []
    for nid, root in roots.items():
        text = note_rule_text(root)
        if nid in have or text is None:
            continue
        verified = root.get("status") == "verified"
        rule = new_rule(ledger, text=text, state="confirmed" if verified else "pending", note=nid, round=rnd,
                        targets=rule_targets(root, ledger), at=now())
        if by:
            rule["by"] = by
        if verified:
            rule["confirmed"] = rule["at"]
        added.append(rule)
    return added


def rule_targets(root: dict, ledger: dict) -> list:
    """A rule watches the note's target and shot, and the targets of the changes that fixed it (without `v`)."""
    out, seen = [], set()
    cands = [root.get("target") or {}, dict(root.get("shot") or {}, kind="shot") if root.get("shot") else {}]
    for c in ledger["changes"]:
        if root.get("id") in (c.get("notes") or []):
            cands.extend(c.get("targets") or [])
    for t in cands:
        if not isinstance(t, dict) or not t.get("kind"):
            continue
        t = {k: t[k] for k in ("kind", "id", "round") if t.get(k) is not None}
        key = (t.get("kind"), t.get("id"), t.get("round"))
        if key not in seen:
            seen.add(key)
            out.append(t)
    return out


def set_status(root: dict, status: str, by: str, rnd: str, **extra) -> dict:
    entry = {"status": status, "by": by, "at": now(), "round": rnd}
    entry.update({k: v for k, v in extra.items() if v})
    root["status"] = status
    root.setdefault("history", []).append(entry)
    return entry


def user_may(current: str, status: str, root: dict) -> bool:
    """The page's Confirm and Reopen: what the user may do from where a note stands."""
    if status == "verified":
        return current in WAITS_USER or (current in NEEDS_AGENT and root.get("by") == "user")
    if status == "reopened":
        return current in WAITS_USER + ("verified",)
    return False


def one_line(s, limit: int = 200) -> str:
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= limit else s[:limit - 1] + "…"


# ---------------------------------------------------------------- attached files

TYPES = {".pdf": "application/pdf", ".zip": "application/zip", ".csv": "text/csv", ".html": "text/html",
         ".htm": "text/html", ".js": "text/javascript", ".docx": "application/vnd.openxmlformats-officedocument."
         "wordprocessingml.document", ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
         ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}


def safe_name(name, limit: int = 80) -> str:
    """A file name that is safe on every system: the basename, characters other than letters, digits and ._-
    turned into _, no leading or trailing dots, at most `limit` characters with the extension kept."""
    base = re.split(r"[\\/]", str(name or ""))[-1]
    base = re.sub(r"[^\w.\-]", "_", base).strip(".")
    base = base or "file"
    if len(base) > limit:
        stem, ext = os.path.splitext(base)
        ext = ext[:16]
        base = stem[:limit - len(ext)] + ext
    return base


def file_kind(name: str) -> str:
    return "image" if Path(name).suffix.lower() in IMAGE_EXT else "file"


def file_type(name: str) -> str:
    ext = Path(name).suffix.lower()
    return (MIME.get(ext) or TYPES.get(ext) or "application/octet-stream").split(";")[0]


def unique_path(p: Path) -> Path:
    n = 2
    out = p
    while out.exists():
        out = p.with_name(f"{p.stem}-{n}{p.suffix}")
        n += 1
    return out


def pending_tail(p: Path) -> str:
    return re.sub(r"^[0-9a-f]{12}-", "", p.name)


def token(att: dict) -> str:
    return f"[{'image' if att.get('kind') == 'image' else 'file'} #{att.get('n')}]"


def with_tokens(text: str, atts: list) -> str:
    """Append an [image #n] / [file #n] token for every attachment the text does not mention yet."""
    missing = [token(a) for a in atts if a.get("role") != "markup" and token(a) not in text]
    return (text.rstrip() + (" " if text.strip() else "") + " ".join(missing)) if missing else text


def check_attachments(base: Path, items, keep_dir: str | None = None):
    """The page's attachments ([{n, path, name, role?}]) checked before anything moves: (list, None) or
    (None, error). A path must be a finished upload directly inside uploads/_pending/ (or, for a pick that is
    saved again, a file already in its own folder `keep_dir`)."""
    if items in (None, []):
        return [], None
    if not isinstance(items, list):
        return None, "attachments must be a list"
    if len(items) > MAX_ATTACH:
        return None, f"at most {MAX_ATTACH} attachments on one note"
    base = base.resolve()
    pending = (base / "uploads" / "_pending").resolve()
    keep = (base / keep_dir).resolve() if keep_dir else None
    out, numbers, sources = [], set(), set()
    for a in items:
        if not isinstance(a, dict):
            return None, "each attachment is an object {n, path, name}"
        rel = a.get("path")
        p = safe_path(base, rel) if isinstance(rel, str) else None
        ok = p is not None and (p.parent == pending or (keep is not None and p.parent == keep))
        if not ok or not p.is_file() or p.name.endswith(".part") or p in sources:
            return None, f"attachment {str(rel)[:120]!r} is not an upload of this board; send the path POST /api/uploads returned"
        sources.add(p)
        n = a.get("n")
        if n is None:
            n = max(numbers | {0}) + 1
        if isinstance(n, bool) or not isinstance(n, int) or n < 1 or n in numbers:
            return None, f"attachment numbers must be distinct whole numbers from 1 (got {n!r})"
        numbers.add(n)
        name = str(a.get("name") or "").strip()[:200] or pending_tail(p)
        out.append({"n": n, "src": p, "name": name, "role": "markup" if a.get("role") == "markup" else None,
                    "pending": p.parent == pending})
    return out, None


def attachment_entry(base: Path, target: Path, n: int, name: str, role=None) -> dict:
    entry = {"n": n, "kind": file_kind(target.name), "name": name,
             "path": target.resolve().relative_to(base.resolve()).as_posix(), "size": target.stat().st_size,
             "type": file_type(target.name)}
    if role:
        entry["role"] = role
    return entry


def place_attachments(base: Path, items: list, dest_rel: str) -> list:
    """Move checked uploads from uploads/_pending/ to dest_rel/<n>-<name>; put them back if one move fails."""
    if not items:
        return []
    dest = base / dest_rel
    dest.mkdir(parents=True, exist_ok=True)
    moved, out = [], []
    try:
        for a in items:
            target = a["src"]
            if a["pending"]:
                target = unique_path(dest / f"{a['n']}-{pending_tail(a['src'])}")
                os.replace(a["src"], target)
                moved.append((target, a["src"]))
            out.append(attachment_entry(base, target, a["n"], a["name"], a.get("role")))
    except OSError:
        for target, src in moved:
            try:
                os.replace(target, src)
            except OSError:
                pass
        raise
    return sorted(out, key=lambda e: e["n"])


def copy_attachments(base: Path, paths: list, dest_rel: str, first: int = 1) -> list:
    """The agent's --attach files, copied into dest_rel/<n>-<name>."""
    dest = base / dest_rel
    dest.mkdir(parents=True, exist_ok=True)
    out = []
    for i, src in enumerate(paths):
        n = first + i
        target = unique_path(dest / f"{n}-{safe_name(src.name)}")
        shutil.copyfile(src, target)
        out.append(attachment_entry(base, target, n, src.name))
    return out


def attach_sources(paths) -> list:
    """--attach FILE ...: each must exist and be small enough; stops the command otherwise."""
    out = []
    for f in paths or []:
        p = Path(f).resolve()
        if not p.is_file():
            sys.exit(f"error: --attach {f}: not found")
        if p.stat().st_size > MAX_UPLOAD:
            sys.exit(f"error: --attach {f}: larger than {MAX_UPLOAD // 1048576} MB")
        out.append(p)
    if len(out) > MAX_ATTACH:
        sys.exit(f"error: at most {MAX_ATTACH} files with --attach")
    return out


def clean_pending(base: Path, older_than: float) -> int:
    """Remove uploads that never made it into a note (and half-written ones) older than `older_than` seconds."""
    folder = base / "uploads" / "_pending"
    gone = 0
    if folder.is_dir():
        for f in folder.iterdir():
            try:
                if f.is_file() and time.time() - f.stat().st_mtime > older_than:
                    f.unlink()
                    gone += 1
            except OSError:
                pass
    return gone


def clean_markup(m):
    """A drawing from the page, kept to the contract: ({"shapes": [...]} or None, error or None)."""
    if m is None:
        return None, None
    if not isinstance(m, dict) or not isinstance(m.get("shapes"), list):
        return None, "markup must be {\"shapes\": [...]}"
    shapes = m["shapes"]
    if len(shapes) > MAX_SHAPES:
        return None, f"a drawing holds at most {MAX_SHAPES} shapes"
    total, out, used = 0, [], set()
    for i, s in enumerate(shapes):
        if not isinstance(s, dict) or s.get("type") not in SHAPE_TYPES:
            return None, f"shape {i + 1}: type must be one of {', '.join(SHAPE_TYPES)}"
        pts = s.get("points")
        if not isinstance(pts, list) or not pts:
            return None, f"shape {i + 1}: needs points [[x, y], ...]"
        total += len(pts)
        if total > MAX_POINTS:
            return None, f"a drawing holds at most {MAX_POINTS} points"
        clean = []
        for p in pts:
            if not isinstance(p, (list, tuple)) or len(p) < 2:
                return None, f"shape {i + 1}: each point is [x, y]"
            clean.append([round(min(1.0, max(0.0, _num(p[0], 0))), 4), round(min(1.0, max(0.0, _num(p[1], 0))), 4)])
        n = s.get("n")
        if isinstance(n, bool) or not isinstance(n, int) or n < 1 or n in used:
            n = max(used | {0}) + 1
        used.add(n)
        color = s.get("color") if isinstance(s.get("color"), str) and HEX_RE.match(s["color"]) else "#ff453a"
        shape = {"n": n, "type": s["type"], "color": color, "points": clean}
        if s.get("text") not in (None, ""):
            shape["text"] = str(s["text"])[:500]
        if s.get("width") is not None:
            shape["width"] = round(min(1.0, max(0.0, _num(s["width"], 0))), 4)
        out.append(shape)
    return ({"shapes": out} if out else None), None


def clean_anchor(a) -> dict | None:
    if not isinstance(a, dict):
        return None
    typ = a.get("type") if a.get("type") in ("text", "element") else ("text" if a.get("quote") else "element")
    out = {"type": typ}
    for k, limit in (("field", 60), ("view", 40), ("quote", 1000), ("shown", 1000), ("suffix", 64), ("label", 200)):
        if isinstance(a.get(k), str) and a[k]:
            out[k] = a[k][:limit]
    if isinstance(a.get("prefix"), str) and a["prefix"]:
        out["prefix"] = a["prefix"][-64:]  # the words just before the quote
    return out if len(out) > 1 else None


def thread_root(notes: list, nid: str) -> dict | None:
    by_id = {n.get("id"): n for n in notes}
    n = by_id.get(nid)
    seen = set()
    while n is not None and n.get("parent") in by_id and n.get("id") not in seen:
        seen.add(n.get("id"))
        n = by_id[n["parent"]]
    return n


def threads(notes: list) -> list:
    """[(root, [root, replies...])] in the order the threads were started."""
    roots, out = {}, []
    for n in notes:
        root = thread_root(notes, n.get("id"))
        if root is None:
            continue
        if root["id"] not in roots:
            roots[root["id"]] = [root]
            out.append((root, roots[root["id"]]))
        if n is not root:
            roots[root["id"]].append(n)
    return out


def agent_status(fb: dict) -> dict:
    """What the page shows: waiting (a wait for I'm done is running), reading (a wait --each is running),
    working (it read or replied a moment ago), or away."""
    agent = fb.get("agent") or {}
    age = time.time() - parse_time(agent.get("at"))
    state = "away"
    if agent.get("state") in ("reading", "waiting") and age < READING_FRESH:
        state = agent["state"]
    elif agent.get("state") in ("reading", "waiting", "working") and age < WORKING_FRESH:
        state = "working"
    return {"state": state, "name": agent.get("name") or "Claude", "at": agent.get("at")}


def beat(fb: dict, state: str, name: str | None = None) -> None:
    agent = fb.get("agent") if isinstance(fb.get("agent"), dict) else {}
    agent.update({"state": state, "at": now()})
    if name:
        agent["name"] = name
    agent.setdefault("name", "Claude")
    fb["agent"] = agent


def pick_keys(fb: dict) -> dict:
    return {f"{kind}/{key}": (v or {}).get("at") for kind in PICK_KINDS
            for key, v in (fb["picks"].get(kind) or {}).items()}


def mark_seen(fb: dict, state: str = "working", name: str | None = None) -> None:
    beat(fb, state, name)
    fb["agent"]["seen"] = {"notes": sorted(n.get("id") for n in fb["notes"]), "picks": pick_keys(fb),
                           "done": (fb.get("done") or {}).get("at"),
                           "history": {r.get("id"): len(r.get("history") or []) for r, _ in threads(fb["notes"])}}


def news(fb: dict) -> dict:
    seen = (fb.get("agent") or {}).get("seen") or {}
    seen_notes = set(seen.get("notes") or [])
    fresh = [n for n in fb["notes"] if n.get("by") == "user" and n.get("id") not in seen_notes]
    was = seen.get("picks") or {}
    picks = [k for k, at in pick_keys(fb).items() if at != was.get(k)]
    picks += [k for k in was if k not in pick_keys(fb)]  # a pick the user cleared
    done = fb.get("done") or {}
    counts = seen.get("history") if isinstance(seen.get("history"), dict) else {}
    status = []  # the user's Confirm / Reopen since the agent last looked
    for root, _ in threads(fb["notes"]):
        hist = root.get("history") or []
        for h in hist[int(_num(counts.get(root.get("id")), 0)):]:
            if isinstance(h, dict) and h.get("by") == "user":
                status.append((root, h))
    return {"notes": fresh, "picks": picks, "status": status,
            "done": done if done.get("at") and done.get("at") != seen.get("done") else None}


# ---------------------------------------------------------------- reading back

def target_label(data: dict, target: dict, note: dict | None = None) -> str:
    kind, tid = target.get("kind"), target.get("id")
    if kind == "brief":
        return "Brief"
    if kind == "general":  # a note on any part of the page says which part, from its anchor's label
        where = ((note or {}).get("anchor") or {}).get("label")
        return "General" + (f": {one_line(where, 80)}" if where else "")
    if kind == "timing":
        anchor = (note or {}).get("anchor") or {}
        what = anchor.get("label") or anchor.get("quote")
        return "Timing" + (f": {one_line(what, 80)}" if what else "")
    if kind == "shot":
        for sc, sh in all_shots(data):
            if sh.get("id") == tid:
                return f"Shot {tid} (scene {sc.get('id')}: {sc.get('title') or ''})".replace(": )", ")")
        return f"Shot {tid} (no longer in board.json)"
    if kind == "scene":
        sc = next((s for s in data.get("scenes") or [] if s.get("id") == tid), None)
        return f"Scene {tid}: {sc.get('title') or ''}" if sc else f"Scene {tid} (no longer in board.json)"
    if kind == "demo":
        r = demo_round(data, target.get("round"))
        it = next((i for i in (r or {}).get("items") or [] if i.get("id") == tid), None)
        rn = target.get("round") or (r or {}).get("round")
        return f"Demo {tid}" + (f" {it.get('name')}" if it and it.get("name") else "") + (f" (round {rn})" if rn else "")
    if kind == "cut":
        c = next((c for c in data.get("cuts") or [] if c.get("id") == tid), None)
        return f"Cut {tid}" + (f": {c.get('label')}" if c and c.get("label") else "")
    if kind == "decision":
        d = next((d for d in data.get("decisions") or [] if d.get("id") == tid), None)
        return f"Decision {tid}" + (f": {d.get('title')}" if d and d.get("title") else "")
    if kind == "fact":
        f = next((f for f in data.get("facts") or [] if isinstance(f, dict) and f.get("id") == tid), None)
        return f"Fact {tid}" + (f": {one_line(f.get('text'), 80)}" if f else " (no longer in board.json)")
    if kind == "report":
        r = next((r for r in data.get("reports") or [] if isinstance(r, dict) and r.get("id") == tid), None)
        return f"Report {tid}" + (f": {r.get('title')}" if r and r.get("title") else "" if r else " (no longer in board.json)")
    if kind == "change":
        return f"Change {tid}"
    return f"{kind} {tid}"


def demo_round(data: dict, name=None) -> dict | None:
    rounds = [r for r in data.get("demos") or [] if isinstance(r, dict)]
    if not rounds:
        return None
    if name:
        return next((r for r in rounds if r.get("round") == name), None)
    return rounds[-1]


def demo_item(data: dict, rnd, iid) -> dict | None:
    r = demo_round(data, rnd)
    return next((i for i in (r or {}).get("items") or [] if isinstance(i, dict) and i.get("id") == iid), None)


def note_defaults(data: dict, n: dict) -> dict | None:
    """The knob defaults a note's `params` are compared with: the demo's params in board.json, else the defaults
    the page sent with the note (the live demo's own)."""
    t = n.get("target") or {}
    it = demo_item(data, t.get("round"), t.get("id")) if t.get("kind") == "demo" else None
    if it and isinstance(it.get("params"), list) and it["params"]:
        return param_defaults(it["params"])
    return n.get("param_defaults") if isinstance(n.get("param_defaults"), dict) else None


def tweak_view(data: dict, key: str, p: dict) -> dict:
    rnd, _, iid = str(key).partition(":")
    it = demo_item(data, rnd, iid)
    defaults = param_defaults(it["params"]) if it and isinstance(it.get("params"), list) and it["params"] else (
        p.get("defaults") if isinstance(p.get("defaults"), dict) else None)
    diff = values_diff(p.get("values") if isinstance(p.get("values"), dict) else {}, defaults)
    return {"key": key, "round": rnd, "demo": iid, "name": (it or {}).get("name") or "",
            "values": p.get("values") or {}, "changed": [{"id": k, "value": v, "default": d} for k, v, d in diff],
            "words": diff_words(diff) if diff else "the defaults", "at": p.get("at"), "who": p.get("who")}


def target_order(data: dict, target: dict) -> tuple:
    """Film order: brief, timing, facts, scenes with their shots by time, demo rounds, cuts, decisions, reports,
    changes, general."""
    kind, tid = target.get("kind"), target.get("id")

    def index(items, key="id"):
        ids = [x.get(key) for x in items or [] if isinstance(x, dict)]
        return ids.index(tid) if tid in ids else 9999
    if kind == "brief":
        return (0, 0, 0, "")
    if kind == "timing":
        return (0, 1, 0, "")
    if kind == "fact":
        return (0, 2, index(data.get("facts")), str(tid))
    if kind in ("scene", "shot"):
        for i, sc in enumerate(data.get("scenes") or []):
            if kind == "scene" and sc.get("id") == tid:
                return (1, i, -1, tid)
            for j, sh in enumerate(sc.get("shots") or []):
                if kind == "shot" and sh.get("id") == tid:
                    return (1, i, j, tid)
        return (1, 9999, 0, str(tid))
    if kind == "demo":
        names = [r.get("round") for r in data.get("demos") or []]
        r = target.get("round")
        return (2, names.index(r) if r in names else 9999, 0, str(tid))
    if kind == "cut":
        return (3, index(data.get("cuts")), 0, str(tid))
    if kind == "decision":
        return (4, index(data.get("decisions")), 0, str(tid))
    if kind == "report":
        return (5, index(data.get("reports")), 0, str(tid))
    if kind == "change":
        m = re.match(r"^c(\d+)$", str(tid))
        return (6, int(m.group(1)) if m else 0, 0, str(tid))
    return (7, 0, 0, str(tid))


def note_where(clock: Clock, data: dict, n: dict) -> str:
    parts = []
    if n.get("t") is not None:
        parts.append(clock.where(n.get("t")))
        if n.get("t2") is not None:
            t, t2 = _num(n.get("t")), _num(n.get("t2"))
            parts.append(f"to {clock.where(t2)}, a span of {t2 - t:.2f} s")
        target = n.get("target") or {}
        if target.get("kind") == "demo":
            r = demo_round(data, target.get("round"))
            start = _num(((r or {}).get("slice") or {}).get("from"), 0)
            local = _num(n.get("t")) - start
            parts.append(f"{local:.2f} s into the demo, demo frame {clock.frame(local)}")
        elif target.get("kind") == "cut":
            c = next((c for c in data.get("cuts") or [] if c.get("id") == target.get("id")), None)
            off = _num((c or {}).get("offset"), 0)
            if off:
                parts.append(f"{_num(n.get('t')) - off:.2f} s into the cut")
        shot = shot_at(data, _num(n.get("t")))
        if shot and target.get("kind") in ("cut", "demo", "scene", "timing", "general"):
            parts.append(f"shot {shot}")
    elif n.get("frame") is not None:
        parts.append(f"frame {n.get('frame')}")
    r = n.get("region")
    if isinstance(r, dict):
        parts.append(f"box x {_num(r.get('x')):.2f} y {_num(r.get('y')):.2f} w {_num(r.get('w')):.2f} "
                     f"h {_num(r.get('h')):.2f}")
    return "; ".join(parts)


def shot_at(data: dict, t: float) -> str | None:
    for _, sh in all_shots(data):
        if _num(sh.get("from")) <= t < _num(sh.get("to")):
            return sh.get("id")
    return None


COLOURS = [("red", (255, 69, 58)), ("orange", (255, 159, 10)), ("yellow", (255, 214, 10)), ("green", (48, 209, 88)),
           ("cyan", (100, 210, 255)), ("blue", (10, 132, 255)), ("purple", (191, 90, 242)), ("pink", (255, 55, 150)),
           ("white", (255, 255, 255)), ("grey", (142, 142, 147)), ("black", (0, 0, 0))]


def colour_name(hexcode: str) -> str:
    h = str(hexcode or "").lstrip("#")
    h = "".join(c * 2 for c in h[:3]) if len(h) in (3, 4) else h[:6]
    try:
        rgb = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return str(hexcode)
    return min(COLOURS, key=lambda c: sum((a - b) ** 2 for a, b in zip(rgb, c[1])))[0]


def shape_words(s: dict) -> str:
    """One drawn shape in words, coordinates 0..1 of the picture from its top left."""
    pts = [p for p in s.get("points") or [] if isinstance(p, (list, tuple)) and len(p) >= 2]
    if not pts:
        return f"({s.get('n')}) {s.get('type')}"

    def pt(p):
        return f"({_num(p[0]):.2f}, {_num(p[1]):.2f})"
    xs, ys = [_num(p[0]) for p in pts], [_num(p[1]) for p in pts]
    box = f"x {min(xs):.2f}–{max(xs):.2f}, y {min(ys):.2f}–{max(ys):.2f}"
    kind, col = s.get("type"), colour_name(s.get("color"))
    head = f"({s.get('n')}) {col}"
    if kind in ("arrow", "line"):
        out = f"{head} {kind} from {pt(pts[0])} to {pt(pts[-1])}"
    elif kind == "rect":
        out = f"{head} box over {box}"
    elif kind == "ellipse":
        out = f"{head} ellipse around {box}"
    elif kind == "highlight":
        out = f"{head} highlight over {box}"
    elif kind == "text":
        return f"{head} text \"{one_line(s.get('text'), 200)}\" at {pt(pts[0])}"
    else:
        out = f"{head} pen stroke of {len(pts)} points across {box}, from {pt(pts[0])} to {pt(pts[-1])}"
    return out + (f", labelled \"{one_line(s.get('text'), 200)}\"" if s.get("text") else "")


def local_path(base: Path, rel) -> str:
    """An attached file's path as the agent opens it: relative to the current folder where possible."""
    p = (base / str(rel or "")) if not str(rel or "").startswith("data:") else None
    if p is None:
        return "(inline data; run board.py import)"
    try:
        return os.path.relpath(str(p))
    except ValueError:  # another drive on Windows
        return str(p)


def describe_atts(base: Path, atts) -> list:
    out = []
    for a in atts or []:
        if not isinstance(a, dict):
            continue
        e = {k: a.get(k) for k in ("n", "kind", "name", "path", "size", "type", "role") if a.get(k) is not None}
        e["file"] = local_path(base, a.get("path")) if a.get("path") else "(inline data; run board.py import)"
        out.append(e)
    return out


def version_info(data: dict, n: dict) -> dict | None:
    """Which shot version a note was made on, and the version now."""
    target = n.get("target") or {}
    if target.get("kind") == "shot" and target.get("v") is not None:
        sid, made = target.get("id"), target.get("v")
    elif isinstance(n.get("shot"), dict) and n["shot"].get("id"):
        sid, made = n["shot"]["id"], n["shot"].get("v")
    else:
        return None
    sh = find_shot(data, sid)
    cur = shot_v(sh) if sh else None
    if sh is None:
        text = f"made on {sid} v{made} (shot no longer on the board)"
    elif cur == made:
        text = f"made on {sid} v{made} (current)"
    else:
        text = f"made on {sid} v{made} (now v{cur})"
    return {"shot": sid, "made": made, "now": cur, "text": text}


def message_view(clock: Clock, data: dict, base: Path, m: dict, root: bool) -> dict:
    out = {"id": m.get("id"), "by": m.get("by"), "who": m.get("who"), "at": m.get("at"), "text": m.get("text"),
           "where": note_where(clock, data, m) if (root or m.get("t") is not None) else ""}
    if m.get("change"):
        out["change"] = m["change"]
    if m.get("source"):
        out["source"] = m["source"]
    atts = describe_atts(base, m.get("attachments"))
    if atts:
        out["attachments"] = atts
        comp = next((a for a in atts if a.get("role") == "markup"), None)
        if comp:
            out["composite"] = comp["file"]
    mk = m.get("markup")
    if isinstance(mk, dict) and mk.get("shapes"):
        out["markup"] = {"shapes": mk["shapes"], "words": [shape_words(s) for s in mk["shapes"] if isinstance(s, dict)]}
    if isinstance(m.get("anchor"), dict):
        out["anchor"] = m["anchor"]
    if isinstance(m.get("params"), dict):
        diff = values_diff(m["params"], note_defaults(data, m))
        out["params"] = m["params"]
        out["params_changed"] = [{"id": k, "value": v, "default": d} for k, v, d in diff]
        out["params_words"] = diff_words(diff) if diff else "the demo's default settings"
    return out


def thread_shown(t: dict) -> bool:
    """What `read` shows without --all: what needs the agent, and any thread the user wrote in last."""
    return t["status"] in NEEDS_AGENT or (t["status"] != "verified" and t["needs_reply"])


def summarize(data: dict, fb: dict, rnd: str | None = None, base: Path | None = None, show_all: bool = True,
              ledger: dict | None = None) -> dict:
    clock = Clock(data)
    base = base or Path.cwd()
    current = data.get("round") or "r1"
    rnd = rnd or current
    picks = fb.get("picks") or {}
    out = {"title": data.get("title"), "round": rnd, "current": rnd == current, "done": fb.get("done"),
           "demos": [], "decisions": [], "shots": {"ok": [], "change": [], "unreviewed": []}, "threads": [],
           "styles": [], "tweaks": []}
    cat = style_catalog() or {}
    for sid, p in (picks.get("styles") or {}).items():
        if isinstance(p, dict) and p.get("choice"):
            out["styles"].append({"id": sid, "name": cat.get(sid) or sid, "choice": p.get("choice"),
                                  "note": p.get("note") or "", "at": p.get("at"), "who": p.get("who")})
    out["tweaks"] = [tweak_view(data, k, p) for k, p in (picks.get("tweaks") or {}).items() if isinstance(p, dict)]
    for r in data.get("demos") or []:
        p = (picks.get("demos") or {}).get(r.get("round"))
        if not p and r is not demo_round(data):
            continue
        entry = {"round": r.get("round"), "choice": (p or {}).get("choice"), "mix": (p or {}).get("mix") or "",
                 "note": (p or {}).get("note") or "", "at": (p or {}).get("at"),
                 "recommended": [i.get("id") for i in r.get("items") or [] if i.get("recommend")],
                 "recommendation": r.get("recommendation") or "", "handled": (p or {}).get("handled"),
                 "attachments": describe_atts(base, (p or {}).get("attachments"))}
        it = next((i for i in r.get("items") or [] if i.get("id") == entry["choice"]), None)
        entry["name"] = (it or {}).get("name") or ""
        out["demos"].append(entry)
    for d in data.get("decisions") or []:
        p = (picks.get("decisions") or {}).get(d.get("id")) or {}
        opt = next((o for o in d.get("options") or [] if o.get("id") == p.get("choice")), None)
        out["decisions"].append({
            "id": d.get("id"), "title": d.get("title"), "choice": p.get("choice"),
            "label": (opt or {}).get("label") or "", "other": p.get("other") or "", "note": p.get("note") or "",
            "handled": p.get("handled"),
            "recommend": d.get("recommend"), "took_recommendation": (p.get("choice") == d.get("recommend"))
            if p.get("choice") else None, "at": p.get("at"), "attachments": describe_atts(base, p.get("attachments")),
            "cost": d.get("cost") if isinstance(d.get("cost"), dict) else None,
            "approved": approving(opt) if isinstance(d.get("cost"), dict) else None})
    shot_picks = picks.get("shots") or {}
    for _, sh in all_shots(data):
        st = (shot_picks.get(sh.get("id")) or {}).get("status")
        out["shots"]["ok" if st == "ok" else "change" if st == "change" else "unreviewed"].append(sh.get("id"))
    known = {sh.get("id") for _, sh in all_shots(data)}
    for sid, p in shot_picks.items():
        if sid not in known:
            out["shots"].setdefault("removed", []).append(f"{sid}={(p or {}).get('status')}")
    ts = []
    rule_of = {r.get("note"): r for r in sorted((ledger or {}).get("rules") or [],
                                                 key=lambda r: r.get("state") != "replaced") if r.get("note")}
    for root, msgs in threads(fb.get("notes") or []):
        target = root.get("target") or {"kind": "general"}
        last = msgs[-1]
        status = root.get("status") if root.get("status") in NOTE_STATUS else "open"
        t = {"id": root.get("id"), "round": root.get("round"), "target": target, "status": status,
             "label": target_label(data, target, root), "where": note_where(clock, data, root),
             "t": root.get("t"), "t2": root.get("t2"), "frame": root.get("frame"), "frame2": root.get("frame2"),
             "region": root.get("region"), "shot": root.get("shot"), "version": version_info(data, root),
             "rule": root.get("rule"), "history": root.get("history") or [],
             "standing_rule": rule_of.get(root.get("id")), "source": root.get("source"),
             "carried": root.get("round") != rnd,
             "needs_reply": last.get("by") == "user" and status != "verified",
             "messages": [message_view(clock, data, base, m, m is root) for m in msgs]}
        ts.append(t)
    ts.sort(key=lambda t: (target_order(data, t["target"]), _num(t["t"], -1), t["messages"][0].get("at") or ""))
    out["threads"] = ts if show_all else [t for t in ts if thread_shown(t)]
    out["hidden"] = len(ts) - len(out["threads"])
    if ledger is not None:
        out["rules"] = ledger["rules"]
        out["changes"] = [c for c in ledger["changes"] if c.get("round") == rnd]
    return out


def describe_change(c: dict) -> str:
    tg = ", ".join(f"{t.get('id')}" + (f" v{t['v']}" if t.get("v") is not None else "")
                   for t in c.get("targets") or [] if isinstance(t, dict))
    out = f"{c.get('id')} for {', '.join(c.get('notes') or []) or '-'}" + (f" on {tg}" if tg else "")
    out += f" ({c.get('by') or 'agent'}, {c.get('round')}): {one_line(c.get('text'), 300).rstrip('.')}"
    if c.get("evidence"):
        out += f"; evidence: {', '.join(c['evidence'])}"
    return out


def describe_rule(r: dict) -> str:
    tg = ", ".join(f"{t.get('kind')} {t.get('id')}" if t.get("id") else str(t.get("kind"))
                   for t in r.get("targets") or [] if isinstance(t, dict))
    state = r.get("state") or "confirmed"
    origin = (f"from {r['note']}" if r.get("note") else f"from {', '.join(r['pick'])}" if r.get("pick")
              else "from a spec")
    if state == "pending":
        state += " until the user confirms " + (r["note"] if r.get("note") else "it")
    elif state == "proposal":
        state = "proposal: yours, not confirmed; it holds only once the user confirms it"
        origin = "from you"
    elif state == "replaced":
        state = f"replaced by {r.get('replaced_by')}; no longer holds"
    if r.get("replaces"):
        origin += f", replacing {', '.join(r['replaces'])}"
    return (f"{r.get('id')} [{state}] {origin}" + (f" on {tg}" if tg else " on the whole film")
            + f" (since {r.get('round')}): {one_line(r.get('text'), 300)}")


def rule_counts(rules: list) -> str:
    live = live_rules(rules)
    pending = sum(1 for r in live if r.get("state") == "pending")
    proposals = sum(1 for r in rules if r.get("state") == "proposal")
    replaced = sum(1 for r in rules if r.get("state") == "replaced")
    return (f"{len(live)}" + (f", {pending} pending" if pending else "")
            + (f"; {proposals} proposal(s) not confirmed" if proposals else "")
            + (f"; {replaced} replaced" if replaced else ""))


def rule_lines(rules: list) -> list:
    """The rules for read and handoff: the live ones in full, then the proposals waiting on the user, then one line
    on what was replaced (the ledger has them in full)."""
    out = [describe_rule(r) for r in live_rules(rules)]
    props = [r for r in rules if r.get("state") == "proposal"]
    if props:
        out.append("Your proposals, not confirmed (they hold only once the user confirms them on their own card):")
        out += ["  " + describe_rule(r) for r in props]
    gone = [r for r in rules if r.get("state") == "replaced"]
    if gone:
        out.append("Replaced, no longer holding: " + "; ".join(f"{r.get('id')} -> {r.get('replaced_by')}" for r in gone))
    return out


def rule_warnings(rules: list) -> list:
    """check: a proposal the user has not confirmed is still the agent's idea, however long it has shaped the work."""
    return [f"rule {r.get('id')} is your proposal, not confirmed by the user (since {r.get('round')}): "
            f"\"{one_line(r.get('text'), 120)}\". Ask on its own card; then rule --confirm {r.get('id')} or --drop "
            f"{r.get('id')}. Until then, work built on it is built on a guess"
            for r in rules if r.get("state") == "proposal"]


def print_atts(atts: list, indent: str) -> None:
    for a in atts or []:
        what = "drawing composite (the frame with the drawing on it)" if a.get("role") == "markup" else a.get("name")
        size = f", {max(1, int(a['size']) // 1024)} KB" if isinstance(a.get("size"), (int, float)) else ""
        print(f"{indent}{token(a)} {what}{size}: {a.get('file')}")


def pick_ref(kind: str, key, d: dict) -> str:
    """After a pick's note: the id `fix` takes when the note asks for a change, or the change that handled it."""
    h = d.get("handled")
    if isinstance(h, dict) and h.get("change"):
        return f"  (handled in {h['change']})"
    return f"  (if it asks for a change, record it with fix ... pick:{kind}:{key})"


def print_summary(s: dict, board: Path) -> None:
    print(f"{s['title']}: round {s['round']}" + ("" if s["current"] else " (archived)"))
    done = s.get("done") or {}
    print(f"I'm done: pressed {done.get('at')} (round {done.get('round')})" if done.get("at")
          else "I'm done: not pressed yet")
    for d in s["demos"]:
        if d["choice"] == "mix":
            pick = f"MIX: {d['mix'] or '(no description)'}"
        elif d["choice"]:
            pick = f"{d['choice']} {d['name']}".strip()
        else:
            pick = "no pick yet"
        rec = d["recommendation"] or ", ".join(d["recommended"])
        took = ""
        if d["choice"] and d["recommended"]:
            took = " (took the recommendation)" if d["choice"] in d["recommended"] else f" (recommended: {rec})"
        print(f"\nDemo pick, round {d['round']}: {pick}{took}"
              + (f"\n  note: {d['note']}" + pick_ref("demos", d["round"], d) if d["note"] else ""))
        print_atts(d.get("attachments"), "  ")
    if s["decisions"]:
        print("\nDecisions:")
        for d in s["decisions"]:
            if not d["choice"]:
                ans = "no option chosen" + (f" (recommended: {d['recommend']})" if d["recommend"] else "")
                if d["other"]:
                    ans += f"; typed as their own answer: {d['other']}"
            elif d["choice"] == "other":
                ans = f"OTHER: {d['other'] or '(empty)'}" + (f" (recommendation {d['recommend']} not taken)"
                                                            if d["recommend"] else "")
            else:
                ans = f"{d['choice']} \"{d['label']}\"" + (" (the recommendation)" if d["took_recommendation"] else
                                                         f" (recommendation was {d['recommend']})" if d["recommend"] else "")
            print(f"  {d['id']} {d['title'] or ''}: {ans}"
                  + (f"\n    note: {d['note']}" + pick_ref("decisions", d["id"], d) if d["note"] else ""))
            if d.get("cost"):
                c = d["cost"]
                state = "APPROVED" if d.get("approved") else "not approved" if d.get("choice") else "not answered yet"
                print(f"    cost gate: {c.get('amount') or '?'} for {c.get('service') or '?'}"
                      + (f" ({c.get('basis')})" if c.get("basis") else "") + f": {state}"
                      + ("" if d.get("approved") else "; do not spend until it is approved"))
            print_atts(d.get("attachments"), "    ")
    if s.get("styles"):
        print("\nStyle picks (inspiration):")
        for ch in STYLE_CHOICES:
            got = [x for x in s["styles"] if x["choice"] == ch]
            if got:
                print(f"  {ch}: " + ", ".join(f"{x['id']}" + (f" ({x['name']})" if x["name"] != x["id"] else "")
                                             + (f" [{x['note']}]" if x["note"] else "") for x in got))
    if s.get("tweaks"):
        print("\nSaved live settings (differences from the defaults):")
        for tw in s["tweaks"]:
            print(f"  demo {tw['demo']}" + (f" {tw['name']}" if tw["name"] else "") + f", round {tw['round']}: {tw['words']}")
    sh = s["shots"]
    if sh["ok"] or sh["change"] or sh["unreviewed"]:
        print(f"\nShots: {len(sh['ok'])} OK, {len(sh['change'])} to change, {len(sh['unreviewed'])} not reviewed")
        if sh["change"]:
            print(f"  change: {', '.join(sh['change'])}")
        if sh["ok"]:
            print(f"  ok: {', '.join(sh['ok'])}")
        if sh.get("removed"):
            print(f"  picks on shots no longer in board.json: {', '.join(sh['removed'])}")
    ts = s["threads"]
    unanswered = [t for t in ts if t["status"] in NEEDS_AGENT or t["needs_reply"]]
    counts = {}
    for t in ts:
        counts[t["status"]] = counts.get(t["status"], 0) + 1
    tally = ", ".join(f"{v} {k}" for k, v in sorted(counts.items(), key=lambda kv: NOTE_STATUS.index(kv[0])))
    print(f"\nNotes: {len(ts)} thread(s)" + (f" ({tally})" if tally else "") + ", film order"
          + (f"; {s['hidden']} more wait on the user or are closed (--all shows them)" if s.get("hidden") else ""))
    if any(t["messages"][0].get("markup") for t in ts):
        print("Drawings: coordinates are 0..1 of the picture from its top left; (n) is the number the text refers to.")
    label = None
    for t in ts:
        if t["label"] != label:
            label = t["label"]
            print(f"\n[{label}]")
        print_thread(t)
    if unanswered:
        ids = ", ".join(t["id"] + ("" if t["status"] == "open" else f" ({t['status']})") for t in unanswered)
        print(f"\nNeeds you: {ids}. Record a change with: board.py fix {board} <ids> \"what changed\"; answer or "
              f"decline with: board.py reply {board} <id> \"...\" --status answered|wontdo")
    if s.get("rules"):
        print(f"\nStanding rules ({rule_counts(s['rules'])}; keep every one true, pending ones too; check re-lists "
              "them when their shots change):")
        for line in rule_lines(s["rules"]):
            print(f"  {line}")
    if s.get("changes"):
        print(f"\nChanges this round ({s['round']}):")
        for c in s["changes"]:
            print(f"  {describe_change(c)}")


def print_thread(t: dict, new_ids: set | None = None) -> None:
    flags = [t["status"].upper() if t["status"] in NEEDS_AGENT else t["status"]]
    if t["carried"]:
        flags.append(f"from round {t['round']}")
    if t["needs_reply"] and t["status"] not in NEEDS_AGENT:
        flags.append("the user wrote after it")
    head = t["messages"][0]
    print(f"  {head['id']}" + (f" @ {t['where']}" if t["where"] else "") + f"  [{', '.join(flags)}]")
    if t.get("version"):
        print(f"    {t['version']['text']}")
    rule = t.get("standing_rule")
    if rule:
        print(f"    standing rule {rule.get('id')} ({rule.get('state')}): {one_line(rule.get('text'), 300)}")
    elif t.get("rule"):
        print(f"    rule: {t['rule']}")
    hist = [h for h in t.get("history") or [] if isinstance(h, dict)]
    if hist:
        print("    history: " + " -> ".join(
            f"{h.get('status')} ({h.get('by')}" + (f" {h['who']}" if h.get("who") else "") + f", {h.get('round')}"
            + (f", {h['change']}" if h.get("change") else "") + ")" for h in hist[-6:]))
    for i, m in enumerate(t["messages"]):
        mark = " (new)" if new_ids and m["id"] in new_ids else ""
        who = ("user" + (f" {m['who']}" if m.get("who") else "")) if m.get("by") == "user" else (m.get("by") or "agent")
        if m.get("source") == "chat":
            who += " (in the chat)"
        text = (m.get("text") or "").replace("\n", "\n      ")
        lead = "    " if i == 0 else "    > "
        ind = "      " if i == 0 else "        "
        print(f"{lead}{who}{mark}" + (f" [{m['id']}" + (f" @ {m['where']}" if m.get("where") else "")
                                      + (f", {m['change']}" if m.get("change") else "") + "]" if i else "")
              + f": {text}")
        anchor = m.get("anchor")
        if anchor:
            if anchor.get("shown"):  # words picked across lines or cells, as they read on the page
                print(f"{ind}about the words in {anchor.get('field') or anchor.get('label') or 'the text'}: "
                      f"\"{anchor['shown']}\"")
            elif anchor.get("quote") and not anchor.get("field"):  # words outside one field: the context is page clutter
                print(f"{ind}about the words in {anchor.get('label') or 'the text'}: \"{anchor['quote']}\"")
            elif anchor.get("quote"):
                print(f"{ind}about the words in {anchor.get('field') or anchor.get('label') or 'the text'}: "
                      f"\"…{anchor.get('prefix') or ''}[{anchor['quote']}]{anchor.get('suffix') or ''}…\"")
            elif anchor.get("label"):
                print(f"{ind}about: {anchor['label']}")
        if m.get("params") is not None:
            print(f"{ind}sent from the live demo with these settings: {m['params_words']}")
        if m.get("markup"):
            print(f"{ind}drawing: " + "; ".join(m["markup"]["words"]))
        print_atts(m.get("attachments"), ind)


def read_archive(base: Path) -> list:
    out = []
    folder = base / "archive"
    if folder.is_dir():
        for f in folder.glob("*.json"):
            try:
                doc = read_json(f)
            except (OSError, ValueError):
                continue
            if isinstance(doc, dict):
                out.append({"round": doc.get("round") or f.stem, "file": f"archive/{f.name}",
                            "archived": doc.get("archived") or "", "path": f})
    out.sort(key=lambda r: r["archived"])
    return out


def cmd_read(a) -> int:
    board = Path(a.board).resolve()
    data = load_board(board)
    files = board_files(board)
    current = data.get("round") or "r1"
    ledger = ledger_now(files, current, save=True)
    if a.round and a.round != current:
        arch = next((r for r in read_archive(files["base"]) if r["round"] == a.round), None)
        if not arch:
            sys.exit(f"error: no round {a.round!r}; archived: {', '.join(r['round'] for r in read_archive(files['base'])) or 'none'}")
        doc = read_json(arch["path"])
        fb = empty_feedback()
        fb.update({k: doc[k] for k in ("notes", "picks", "done") if k in doc})
        fb["notes"] = [n for n in fb["notes"] or [] if isinstance(n, dict)]
        migrate_notes(fb["notes"])
        s = summarize(data, fb, a.round, files["base"], show_all=True, ledger=ledger)  # a past round: everything
        s["current"] = False
    else:
        def seen(f):
            mark_seen(f, "working")
            return copy.deepcopy(f)
        fb = update_feedback(files["feedback"], seen, bump=False)
        s = summarize(data, fb, current, files["base"], show_all=a.all, ledger=ledger)
    if a.json:
        print(json.dumps(s, ensure_ascii=False, indent=2))
    else:
        print_summary(s, board)
    return 0


def cmd_wait(a) -> int:
    board = Path(a.board).resolve()
    data = load_checked(board)
    files = board_files(board)
    for w in owner_warnings(files, a.name):
        print(f"warning: {w}", flush=True)
    deadline = time.time() + a.timeout if a.timeout > 0 else None
    # by default the user's notes and picks gather on the board and come to you together when they press
    # I'm done; --each returns on every new note, pick, confirm or reopen (reading along, when they ask for it)
    listening = "reading" if a.each else "waiting"
    update_feedback(files["feedback"], lambda fb: beat(fb, listening, a.name), bump=False)
    last_beat = time.time()
    try:
        while True:
            fb = load_feedback(files["feedback"])
            found = news(fb)
            ready = found["done"] or (a.each and (found["notes"] or found["picks"] or found["status"]))
            if ready:
                data = load_board(board)  # the agent may have edited it meanwhile
                print_news(board, data, fb, found)
                update_feedback(files["feedback"], lambda f: mark_seen(f, "working", a.name), bump=False)
                return 0
            if deadline and time.time() > deadline:
                update_feedback(files["feedback"], lambda f: beat(f, "working", a.name), bump=False)
                if a.each:
                    print(f"NO NEW FEEDBACK in {a.timeout} s. Run wait again to keep listening.")
                else:
                    saved = len(found["notes"]) + len(found["picks"]) + len(found["status"])
                    print(f"NOT DONE YET: the user has not pressed I'm done in {a.timeout} s"
                          + (f" ({saved} note(s), pick(s) or confirm(s) saved so far)" if saved else "")
                          + ". Run wait again to keep waiting.")
                return 0
            if time.time() - last_beat > 5:
                update_feedback(files["feedback"], lambda f: beat(f, listening, a.name), bump=False)
                last_beat = time.time()
            time.sleep(0.5)
    except KeyboardInterrupt:
        update_feedback(files["feedback"], lambda f: beat(f, "working", a.name), bump=False)
        return 130


def print_news(board: Path, data: dict, fb: dict, found: dict) -> None:
    s = summarize(data, fb, base=board.parent, ledger=load_ledger(board.parent / "ledger.json"))
    new_ids = {n["id"] for n in found["notes"]}
    status_roots = {root.get("id") for root, _ in found["status"]}
    touched = [t for t in s["threads"] if t["id"] in status_roots or any(m["id"] in new_ids for m in t["messages"])]
    new_files = sum(len(n.get("attachments") or []) for n in found["notes"])
    parts = []
    if new_ids:
        parts.append(f"{len(new_ids)} new note(s) in {len(touched)} thread(s)")
    reopened = [r.get("id") for r, h in found["status"] if h.get("status") == "reopened"]
    confirmed = [r.get("id") for r, h in found["status"] if h.get("status") == "verified"]
    if reopened:
        parts.append(f"REOPENED: {', '.join(reopened)}")
    if confirmed:
        parts.append(f"confirmed: {', '.join(confirmed)}")
    if new_files:
        parts.append(f"{new_files} attached file(s)")
    if found["picks"]:
        parts.append(f"{len(found['picks'])} changed pick(s)")
    if found["done"]:
        parts.append("the user pressed I'm done")
    print(f"NEW FEEDBACK on {s['title']} (round {s['round']}): " + ", ".join(parts) + ".")
    if new_files:
        print("Open the attached images (and any drawing composite) with your file reader before you act on a note.")
    label = None
    for t in touched:
        if t["label"] != label:
            label = t["label"]
            print(f"\n[{label}]")
        for root, h in found["status"]:
            if root.get("id") == t["id"]:
                who = f" ({h['who']})" if h.get("who") else ""
                word = {"verified": "CONFIRMED by the user", "reopened": "REOPENED by the user: not right yet"}.get(
                    h.get("status"), f"set {h.get('status')} by the user")
                print(f"  {t['id']} {word}{who}")
        print_thread(t, new_ids)
        if t["status"] in NEEDS_AGENT or t["needs_reply"]:
            print(f"    act with: board.py fix {board} {t['id']} \"<what changed>\"  or  board.py reply {board} "
                  f"{t['id']} \"<answer>\" --status answered|wontdo|doing")
    if found["picks"]:
        print()
        picks = fb["picks"]
        for key in found["picks"]:
            kind, k = key.split("/", 1)
            p = (picks.get(kind) or {}).get(k)
            if not p:
                print(f"  {'saved live settings' if kind == 'tweaks' else kind[:-1]} {k}: cleared")
            elif kind == "demos":
                print(f"  demo pick, round {k}: {p.get('choice')}" + (f" (mix: {p.get('mix')})" if p.get("mix") else "")
                      + (f" note: {p.get('note')}" if p.get("note") else ""))
            elif kind == "styles":
                name = (style_catalog() or {}).get(k)
                print(f"  style {k}" + (f" ({name})" if name and name != k else "") + f": {p.get('choice')}"
                      + (f" note: {p.get('note')}" if p.get("note") else ""))
            elif kind == "tweaks":
                print(f"  saved live settings, {k}: {tweak_view(data, k, p)['words']}")
            elif kind == "decisions":
                d = next((d for d in data.get("decisions") or [] if d.get("id") == k), {})
                rec = " (the recommendation)" if p.get("choice") == d.get("recommend") else ""
                print(f"  decision {k}: {p.get('choice')}{rec}" + (f" other: {p.get('other')}" if p.get("other") else "")
                      + (f" note: {p.get('note')}" if p.get("note") else ""))
                if isinstance(d.get("cost"), dict):
                    opt = next((o for o in d.get("options") or [] if isinstance(o, dict) and o.get("id") == p.get("choice")), None)
                    print(f"    cost gate {d['cost'].get('amount') or ''} for {d['cost'].get('service') or '?'}: "
                          + ("APPROVED" if approving(opt) else "not approved"))
            else:
                print(f"  shot {k}: {p.get('status')}")
            if p:
                print_atts(describe_atts(board.parent, p.get("attachments")), "    ")
    if found["done"]:
        print(f"\nThe user pressed I'm done for round {found['done'].get('round')}. Read everything now: "
              f"board.py read {board}")


def text_arg(a, what: str = "reply") -> str:
    if getattr(a, "file", None):
        text = Path(a.file).read_text(encoding="utf-8-sig")
    elif a.text in (None, "-"):
        text = sys.stdin.read()
    else:
        text = a.text
    text = text.strip()
    if not text:
        sys.exit(f"error: the {what} is empty")
    return text


def agent_seen(fb: dict, name: str, ids: list) -> None:
    """The agent's own replies are not news to it."""
    seen = ((fb.get("agent") or {}).get("seen") or {})
    beat(fb, "working", name)
    seen.setdefault("notes", []).extend(ids)  # an empty `seen` means everything is new; these ids are not
    fb["agent"]["seen"] = seen


def cmd_note(a) -> int:
    """A note the user wrote in the chat, put on the board as theirs: it threads, gets fixed, carries rules and
    shows on the page like any note; wait does not report it, since the agent already has it."""
    board = Path(a.board).resolve()
    data = load_board(board)
    files = board_files(board)
    base = files["base"]
    text = text_arg(a, "note")
    srcs = attach_sources(a.attach)
    rnd = data.get("round") or "r1"
    target = parse_target(data, a.target or "general", load_ledger(files["ledger"]))
    fields = {"by": "user", "source": "chat", "text": text[:MAX_TEXT], "round": rnd, "target": target}
    if a.who:
        fields["who"] = one_line(a.who, 60)
    if a.quote:
        fields["anchor"] = {"type": "text", "quote": one_line(a.quote, 1000)}
    if a.rule:
        fields["rule"] = one_line(a.rule, 500)
    enrich_root(fields, data)

    def change(fb, ledger):
        note = new_note(fb, _base=base, **fields)
        if srcs:
            note["attachments"] = copy_attachments(base, srcs, f"uploads/{note['id']}")
            note["text"] = with_tokens(note["text"], note["attachments"])
        name = a.name or (fb.get("agent") or {}).get("name") or "Claude"
        rules = sync_rules(fb, ledger, rnd, by=name) if a.rule else []
        agent_seen(fb, name, [note["id"]])
        return note, rules

    note, rules = update_both(files, change)
    print(f"recorded the user's note {note['id']} ({target_label(data, target, note)}, from the chat)"
          + (f"; attached {', '.join(x['path'] for x in note.get('attachments') or [])}" if note.get("attachments") else "")
          + (f"; standing rule {rules[0]['id']} (pending until the user confirms {note['id']})" if rules else "")
          + f". It is open: answer it with board.py fix {board} {note['id']} \"<what changed>\" (or reply), as any "
          "note; wait will not report it as new")
    return 0


def cmd_reply(a) -> int:
    board = Path(a.board).resolve()
    data = load_board(board)
    files = board_files(board)
    base = files["base"]
    text = text_arg(a)
    srcs = attach_sources(a.attach)
    rnd = data.get("round") or "r1"

    def change(fb):
        root = thread_root(fb["notes"], a.note)
        if root is None:
            raise SystemExit(f"error: no note {a.note} in {files['feedback']}")
        if a.status and root.get("status") == "verified":
            raise SystemExit(f"error: {root['id']} is verified: the user closed it, and only they can reopen it. "
                             "Reply without --status, or ask them in the chat")
        name = a.name or (fb.get("agent") or {}).get("name") or "Claude"
        note = new_note(fb, _base=base, round=rnd, by=name, target=root.get("target"), parent=root["id"],
                        text=text[:MAX_TEXT])
        if srcs:
            note["attachments"] = copy_attachments(base, srcs, f"uploads/{note['id']}")
            note["text"] = with_tokens(note["text"], note["attachments"])
        if a.status:
            set_status(root, a.status, name, rnd, reply=note["id"])
        agent_seen(fb, name, [note["id"]])
        return note, root

    note, root = update_feedback(files["feedback"], change)
    print(f"posted {note['id']} under {note['parent']} ({target_label(data, note.get('target') or {}, root)})"
          + (f"; {root['id']} is now {root['status']}" if a.status else "")
          + (f"; attached {', '.join(x['path'] for x in note.get('attachments') or [])}" if note.get("attachments") else "")
          + "; open pages show it within a second")
    return 0


def board_rel(base: Path, f: str) -> str | None:
    """A file named on the command line as a path inside the board folder (relative to it), or None."""
    for cand in ((base / f), Path(f).resolve()):
        try:
            rel = cand.resolve().relative_to(base.resolve()).as_posix()
        except ValueError:
            continue
        p = safe_path(base, rel)
        if p and p.is_file():
            return rel
    return None


def cmd_fix(a) -> int:
    board = Path(a.board).resolve()
    data = load_board(board)
    files = board_files(board)
    base = files["base"]
    text = text_arg(a, "fix description")
    ids = [x.strip() for x in a.notes.split(",") if x.strip()]
    if not ids:
        sys.exit("error: name the notes this change answers, such as n7 or n7,n9")
    shot_ids = [x.strip() for x in (a.shots or "").split(",") if x.strip()]
    for sid in shot_ids:
        if find_shot(data, sid) is None:
            sys.exit(f"error: --shots {sid}: no such shot in board.json")
        if shot_v(find_shot(data, sid)) is None:
            sys.exit(f"error: shot {sid}: v must be a positive integer")
    evidence = []
    for f in a.evidence or []:
        rel = board_rel(base, f)
        if rel is None:
            sys.exit(f"error: --evidence {f}: not a file inside the board folder ({base})")
        evidence.append(rel)
    srcs = attach_sources(a.attach)
    rnd = data.get("round") or "r1"
    warnings = []

    def change(fb, ledger):
        roots, picks = [], []
        for nid in ids:
            if nid.startswith("pick:"):  # a pick whose note asked for a change: pick:demos:r1, pick:decisions:d-end
                parts = nid.split(":", 2)
                kind = parts[1] if len(parts) == 3 else ""
                pk = (fb.get("picks") or {}).get(kind) or {}
                if len(parts) != 3 or parts[2] not in pk:
                    raise SystemExit(f"error: no pick {nid}; use pick:<demos|decisions|styles|tweaks>:<key> as `read` "
                                     "prints it")
                picks.append((nid, pk[parts[2]]))
                continue
            root = thread_root(fb["notes"], nid)
            if root is None:
                raise SystemExit(f"error: no note {nid} in {files['feedback']}")
            if root.get("status") == "verified":
                raise SystemExit(f"error: {root['id']} is verified: the user closed it, and only they can reopen it")
            if root not in roots:
                roots.append(root)
        name = a.name or (fb.get("agent") or {}).get("name") or "Claude"
        targets, seen_t = [], set()

        def add(kind, tid, **extra):
            if (kind, tid) in seen_t:
                return
            seen_t.add((kind, tid))
            t = {"kind": kind}
            if tid is not None:
                t["id"] = tid
            t.update(extra)
            targets.append(t)
        for sid in shot_ids:
            add("shot", sid, v=shot_v(find_shot(data, sid)))
        if not shot_ids:  # the shots the notes are on, at their current version; else the notes' own targets
            for r in roots:
                for sid in ((r.get("target") or {}).get("id") if (r.get("target") or {}).get("kind") == "shot" else None,
                            (r.get("shot") or {}).get("id")):
                    if sid and find_shot(data, sid) is not None:
                        add("shot", sid, v=shot_v(find_shot(data, sid)) or 1)
            if not targets:
                for r in roots:
                    t = r.get("target") or {"kind": "general"}
                    add(t.get("kind"), t.get("id"), **({"round": t["round"]} if t.get("round") else {}))
        for r in roots:
            made = version_info(data, r)
            if made and made["now"] == made["made"] and any(t.get("id") == made["shot"] for t in targets):
                warnings.append(f"{made['shot']} is still v{made['now']}, the version {r['id']} was made on. If you "
                                "changed the shot, bump its \"v\" in board.json before fix, so the ledger records it")
        numbers = [int(m.group(1)) for c in ledger["changes"] for m in [re.match(r"^c(\d+)$", str(c.get("id")))] if m]
        cid = f"c{max(numbers, default=0) + 1}"
        entry = {"id": cid, "round": rnd, "at": now(), "by": name, "text": text[:MAX_TEXT],
                 "notes": [r["id"] for r in roots] + [pid for pid, _ in picks], "targets": targets, "evidence": evidence}
        for pid, pick in picks:  # the pick shows on the board that its note was acted on
            pick["handled"] = {"change": cid, "text": text[:MAX_TEXT], "by": name, "at": now(), "round": rnd}
        ledger["changes"].append(entry)
        replies = []
        for r in roots:
            note = new_note(fb, _base=base, round=rnd, by=name, target=r.get("target"), parent=r["id"],
                            text=text[:MAX_TEXT], change=cid)
            if srcs:
                note["attachments"] = copy_attachments(base, srcs, f"uploads/{note['id']}")
                note["text"] = with_tokens(note["text"], note["attachments"])
            if a.rule:
                r["rule"] = one_line(a.rule, 500)
                r.pop("rule_dropped", None)
            set_status(r, "fixed", name, rnd, change=cid, reply=note["id"])
            replies.append(note)
        sync_rules(fb, ledger, rnd, by=name)  # a --rule holds from now on, pending until the user confirms
        rules = [x for x in ledger["rules"] if x.get("note") in {r["id"] for r in roots}
                 and x.get("state") != "replaced"] if a.rule else []
        if a.rule and picks:  # a pick has no note to carry the rule: it becomes a rule of its own
            rules.append(new_rule(ledger, text=one_line(a.rule, 500), state="pending", pick=[pid for pid, _ in picks],
                                  round=rnd, targets=[t for t in targets if t.get("kind") not in ("general", "brief")],
                                  at=now(), by=name))
        for rid in [x.strip() for x in (a.replaces or "").split(",") if x.strip()]:
            old = find_rule(ledger, rid)
            if old is None or old.get("state") == "replaced" or any(old is r for r in rules):
                raise SystemExit(f"error: --replaces {rid}: " + ("no such rule" if old is None else
                                 f"already replaced by {old.get('replaced_by')}" if old.get("state") == "replaced"
                                 else "that is the rule this fix sets; its text is simply updated"))
            for r in rules:
                replace_rule(ledger, fb, old, r, keep_notes={x["id"] for x in roots})
            replaced.append(dict(old))
        agent_seen(fb, name, [n["id"] for n in replies])
        return entry, replies, rules

    replaced: list = []
    if a.replaces and not a.rule:
        sys.exit("error: --replaces needs --rule, the rule that takes the old one's place")

    entry, replies, rules = update_both(files, change)
    for w in warnings:
        print(f"warning: {w}")
    tg = ", ".join(t.get("id", t["kind"]) + (f" v{t['v']}" if t.get("v") is not None else "") for t in entry["targets"])
    print(f"{entry['id']}: {', '.join(entry['notes'])} fixed" + (f" on {tg}" if tg else "") + "; replies "
          + ", ".join(f"{n['id']} under {n['parent']}" for n in replies)
          + (f"; evidence {', '.join(entry['evidence'])}" if entry["evidence"] else "")
          + (f"; standing rule {', '.join(r['id'] for r in rules)} ({rules[0]['state']}, holds from now on): "
             f"{one_line(a.rule, 120)}" if rules else "")
          + ". The user confirms or reopens each note on the board.")
    for old in replaced:
        print(f"{old['id']} is replaced and no longer holds: {one_line(old.get('text'), 160)}\n"
              f"  Revise now {revisit_text(old)}.")
    if replaced:
        print(stay_go_text(load_ledger(files["ledger"]), replaced))
    return 0


def cmd_ledger(a) -> int:
    board = Path(a.board).resolve()
    files = board_files(board)
    ledger = ledger_now(files, load_board(board).get("round") or "r1", save=True)
    if a.json:
        print(json.dumps(ledger, ensure_ascii=False, indent=2))
        return 0
    if not ledger["changes"] and not ledger["rules"]:
        print("the ledger is empty: no fixes recorded yet (board.py fix records them)")
        return 0
    rounds = []
    for c in ledger["changes"]:
        if c.get("round") not in rounds:
            rounds.append(c.get("round"))
    for rn in rounds:
        print(f"Changes in round {rn}:")
        for c in ledger["changes"]:
            if c.get("round") == rn:
                print(f"  {describe_change(c)}")
    print(f"\nStanding rules ({rule_counts(ledger['rules'])}; every one holds, pending ones too):" if ledger["rules"]
          else "\nNo standing rules yet (fix --rule, or board.py rule for a spec, adds one at once).")
    for r in ledger["rules"]:
        print(f"  {describe_rule(r)}")
    return 0


def parse_target(data: dict, spec: str, ledger: dict | None = None) -> dict:
    """KIND[:ID] from the command line as a note target: shot:S04a, scene:sc2, decision:d-end, brief, general;
    a demo is demo:A (the newest round) or demo:r1:A."""
    kind, _, tid = str(spec or "").strip().partition(":")
    target = {"kind": kind}
    if tid:
        if kind == "demo" and ":" in tid:
            target["round"], _, tid = tid.partition(":")
        target["id"] = tid
    found = valid_target(data, target, ledger)
    if found is None:
        sys.exit(f"error: no target {spec!r} on the board; use KIND[:ID] with KIND one of {', '.join(NOTE_KINDS)} "
                 "(brief, timing and general take no id), such as shot:S04a or demo:r1:A")
    return found


def cmd_rule(a) -> int:
    board = Path(a.board).resolve()
    data = load_board(board)
    files = board_files(board)
    rnd = data.get("round") or "r1"
    if not a.text and not a.drop and not a.confirm:
        if a.replace or a.proposal:
            sys.exit("error: --replace and --proposal need the rule's text")
        ledger = ledger_now(files, rnd, save=True)
        print(f"Standing rules ({rule_counts(ledger['rules'])}):" if ledger["rules"] else "No standing rules yet.")
        for r in ledger["rules"]:
            print(f"  {describe_rule(r)}")
        return 0
    if sum(bool(x) for x in (a.text, a.drop, a.confirm)) > 1:
        sys.exit("error: give the rule's text, or --drop ID, or --confirm ID, one at a time")
    if a.proposal and a.confirmed:
        sys.exit("error: a proposal is yours until the user confirms it; leave out --confirmed")
    targets = []
    for spec in [x for t in a.targets or [] for x in t.split(",") if x.strip()]:
        t = parse_target(data, spec, load_ledger(files["ledger"]))
        if t.get("kind") in ("general", "brief"):  # the whole film: no narrower target
            continue
        if t not in targets:
            targets.append(t)

    def change(fb, ledger):
        rid = a.drop or a.confirm
        if rid:
            rule = find_rule(ledger, rid)
            if rule is None:
                raise SystemExit(f"error: no rule {rid}; the rules are: "
                                 + (", ".join(r["id"] for r in ledger["rules"]) or "none"))
            if a.confirm:
                if rule.get("state") == "replaced":
                    raise SystemExit(f"error: {rule['id']} was replaced by {rule.get('replaced_by')}")
                if rule.get("note"):
                    raise SystemExit(f"error: {rule['id']} comes from note {rule['note']}; it is confirmed when the "
                                     "user confirms that note on the board")
                rule.update(state="confirmed", confirmed=now())
                return "confirmed", rule
            ledger["rules"].remove(rule)
            root = thread_root(fb["notes"], rule.get("note")) if rule.get("note") else None
            if root is not None:  # the note stays; it no longer makes a rule
                root.pop("rule", None)
                root["rule_dropped"] = True
            return "dropped", rule
        name = a.name or (fb.get("agent") or {}).get("name") or "Claude"
        text = one_line(a.text, 500)
        olds = []
        for rid in [x.strip() for x in (a.replace or "").split(",") if x.strip()]:
            old = find_rule(ledger, rid)
            if old is None:
                raise SystemExit(f"error: no rule {rid}; the rules are: "
                                 + (", ".join(r["id"] for r in ledger["rules"]) or "none"))
            if old.get("state") == "replaced":
                raise SystemExit(f"error: {old['id']} was already replaced by {old.get('replaced_by')}")
            olds.append(old)
        if olds and not targets:  # the new rule watches what the old ones watched, unless told otherwise
            for old in olds:
                for t in old.get("targets") or []:
                    if t not in targets:
                        targets.append(t)
        state = "proposal" if a.proposal else "confirmed" if a.confirmed else "pending"
        rule = new_rule(ledger, text=text, state=state, round=rnd, targets=targets, at=now(), by=name)
        if a.confirmed:
            rule["confirmed"] = rule["at"]
        for old in olds:
            replace_rule(ledger, fb, old, rule)
        replaced[:] = [dict(o) for o in olds]
        return "added", rule

    replaced: list = []
    what, rule = update_both(files, change)
    if what == "dropped":
        print(f"dropped {rule['id']}: {one_line(rule.get('text'), 160)}"
              + (f" (note {rule['note']} stays, without a rule)" if rule.get("note") else ""))
        if rule.get("state") != "proposal":
            print(stay_go_text(load_ledger(files["ledger"]), [rule]))
    elif what == "confirmed":
        print(f"{rule['id']} is confirmed: {one_line(rule.get('text'), 160)}")
    elif rule.get("state") == "proposal":
        print(f"added proposal {describe_rule(rule)}. Put it to the user on its own card, apart from other "
              f"approvals; when they agree, board.py rule <board> --confirm {rule['id']}, otherwise --drop "
              f"{rule['id']}. check warns while it is unconfirmed")
    else:
        print(f"added standing rule {describe_rule(rule)}. It holds from now on: read, ledger and handoff list it, "
              f"and check re-lists it when its shots change" + ("" if a.confirmed else
              "; it shows as pending until you mark it confirmed (board.py rule ... --confirm "
              f"{rule['id']}) when the user agrees"))
    for old in replaced:
        print(f"{old['id']} is replaced by {rule['id']} and no longer holds: {one_line(old.get('text'), 160)}\n"
              f"  Revise now {revisit_text(old)}.")
    if replaced:
        print(stay_go_text(load_ledger(files["ledger"]), [dict(o, replaced_by=rule["id"]) for o in replaced]))
    return 0


# ---------------------------------------------------------------- hand-off

NEXT_STEPS = "## Next steps\n\n(The agent writing this hand-off fills this in: what it was doing, what comes next.)\n"


def latest_picks(base: Path, fb: dict) -> dict:
    """Every pick that still stands: the archived rounds' picks, oldest first, then this round's on top."""
    out = {k: {} for k in PICK_KINDS}
    for r in read_archive(base):
        try:
            doc = read_json(r["path"])
        except (OSError, ValueError):
            continue
        for k in PICK_KINDS:
            for key, p in ((doc.get("picks") or {}).get(k) or {}).items() if isinstance(doc, dict) else []:
                if isinstance(p, dict):
                    out[k][key] = dict(p, round=p.get("round") or r["round"])
    for k in PICK_KINDS:
        out[k].update({key: p for key, p in (fb["picks"].get(k) or {}).items() if isinstance(p, dict)})
    return out


def skill_version() -> str | None:
    """The plugin version this board.py ships in, from the plugin manifest two folders up; None when absent."""
    for name in (".claude-plugin", ".codex-plugin"):
        f = Path(__file__).resolve().parents[3] / name / "plugin.json"
        try:
            v = read_json(f).get("version")
        except (OSError, ValueError, AttributeError, IndexError):
            continue
        if isinstance(v, str) and v:
            return v
    return None


def handoff_text(board: Path, data: dict, files: dict) -> str:
    base = files["base"]
    rnd = data.get("round") or "r1"
    ledger = ledger_now(files, rnd, save=True)
    fb = load_feedback(files["feedback"])
    arch = read_archive(base)
    own = read_owner(files)
    L = [f"# Hand-off: {data.get('title') or board.parent.name}", "",
         f"Written {now()} by board.py handoff from the board's own files; regenerate it rather than edit it "
         f"(only Next steps is kept). Round **{rnd}**"
         + (f" (archived: {', '.join(r['round'] for r in arch)})" if arch else "")
         + (f". Owner: **{own['name']}** since {own.get('at')}" if own else ". Owner: not recorded") + ".", ""]
    b = data.get("brief") or {}
    fmt = b.get("format") or {}
    L.append("## Brief")
    for label, val in (("Purpose", b.get("purpose")), ("Audience", b.get("audience")),
                       ("Length", f"{_num(b.get('length')):.1f} s" if b.get("length") else None),
                       ("Format", f"{fmt.get('w')}x{fmt.get('h')}, {fmt.get('fps')} fps" if fmt.get("w") else None),
                       ("Tone", b.get("tone")), ("Must", "; ".join(map(str, b.get("must") or []))),
                       ("Avoid", "; ".join(map(str, b.get("avoid") or []))),
                       ("Logline", (data.get("treatment") or {}).get("logline"))):
        if val:
            L.append(f"- {label}: {one_line(val, 220)}")
    picks = latest_picks(base, fb)
    L += ["", "## Picks and decisions"]
    n0 = len(L)
    for r in data.get("demos") or []:
        p = picks["demos"].get(r.get("round"))
        if p:
            it = demo_item(data, r.get("round"), p.get("choice"))
            L.append(f"- Demo pick, round {r.get('round')}: " + (f"MIX: {one_line(p.get('mix'), 160)}" if p.get("choice") == "mix"
                     else f"{p.get('choice')} {(it or {}).get('name') or ''}".rstrip())
                     + (f" (note: {one_line(p.get('note'), 120)})" if p.get("note") else ""))
    for d in data.get("decisions") or []:
        p = picks["decisions"].get(d.get("id")) or {}
        opt = next((o for o in d.get("options") or [] if o.get("id") == p.get("choice")), None)
        ans = (f"OTHER: {one_line(p.get('other'), 140)}" if p.get("choice") == "other" else
               f"{p.get('choice')} \"{(opt or {}).get('label') or ''}\"" if p.get("choice") else "OPEN, not answered yet")
        L.append(f"- Decision {d.get('id')} {one_line(d.get('title'), 80)}: {ans}"
                 + (f" (picked in {p['round']})" if p.get("round") and p.get("round") != rnd else ""))
    loved = [k for k, p in picks["styles"].items() if p.get("choice") == "love"]
    if loved:
        L.append(f"- Styles loved: {', '.join(loved)}")
    for k, p in picks["tweaks"].items():
        L.append(f"- Saved live settings {k}: {tweak_view(data, k, p)['words']}")
    shots = fb["picks"].get("shots") or {}
    if shots:
        ok = sorted(s for s, p in shots.items() if (p or {}).get("status") == "ok")
        ch = sorted(s for s, p in shots.items() if (p or {}).get("status") == "change")
        L.append(f"- Shots this round: {len(ok)} OK, {len(ch)} to change" + (f" ({', '.join(ch)})" if ch else ""))
    if len(L) == n0:
        L.append("- none yet")
    L += ["", f"## Standing rules ({rule_counts(ledger['rules'])})", ""]
    L += [f"- {line}" for line in rule_lines(ledger["rules"])] or ["- none yet"]
    L += ["", "Every rule holds, pending ones too. Add one from a spec with `board.py rule`; `check` re-lists a "
          "rule when its shots change."]
    s = summarize(data, fb, rnd, base, show_all=True, ledger=ledger)
    groups = (("Needs the agent", lambda t: t["status"] in NEEDS_AGENT or t["needs_reply"]),
              ("Waits on the user", lambda t: t["status"] in WAITS_USER and not t["needs_reply"]))
    L += ["", "## Open threads"]
    for title, pick in groups:
        ts = [t for t in s["threads"] if pick(t)]
        L += ["", f"{title} ({len(ts)}):"]
        for t in ts[:15]:
            head = t["messages"][0]
            last = t["messages"][-1]
            L.append(f"- {t['id']} [{t['status']}] {t['label']}: {one_line(head.get('text'), 140)}"
                     + (f" (last: {last.get('by')}, {last.get('id')})" if last is not head else "")
                     + (" (from the chat)" if t.get("source") == "chat" else ""))
        if len(ts) > 15:
            L.append(f"- … {len(ts) - 15} more: board.py read {board} --all")
        if not ts:
            L.append("- none")
    closed = sum(1 for t in s["threads"] if t["status"] == "verified")
    if closed:
        L.append(f"\nConfirmed and closed this round: {closed}.")
    L += ["", "## Latest changes"]
    L += [f"- {describe_change(c)}" for c in ledger["changes"][-8:]] or ["- none yet"]
    if len(ledger["changes"]) > 8:
        L.append(f"- ({len(ledger['changes']) - 8} earlier: board.py ledger {board})")
    tm = data.get("timing") or {}
    L += ["", "## Files", "", f"- Board folder: `{base}`",
          "- `board.json` (the agent's), `feedback.json` (the page's), `ledger.json` (changes and rules)"
          + (", `context.md`" if (base / "context.md").is_file() else "")]
    grid = (f", {_num(tm.get('bpm')):g} BPM, first downbeat {_num(tm.get('offset')):.3f} s, "
            f"{int(_num(tm.get('beatsPerBar'), 4) or 4)}/bar (bar 1 beat 1 = the first downbeat)" if tm.get("bpm") else "")
    L.append(f"- Timing source: board.json `timing` ({tm.get('source') or '?'}, {_num(tm.get('duration')):.2f} s{grid}); "
             "pass `--timing board.json` to the media scripts")
    for w in timing_warnings(data, base):
        L.append(f"  - WARNING: {w}")
    if tm.get("audio"):
        L.append(f"- Audio: `{tm['audio']}`")
    frames = [sh.get("frame") for _, sh in all_shots(data) if sh.get("frame")]
    if frames:
        dirs = sorted({str(Path(f).parent.as_posix()) for f in frames})
        L.append(f"- Frames: {len(frames)} of {len(all_shots(data))} shots, in {', '.join(f'`{d}/`' for d in dirs)}")
    clock = Clock(data)
    for r in data.get("demos") or []:
        items = ", ".join(f"{i.get('id')} `{i.get('live') or i.get('video') or i.get('poster') or '-'}`"
                          for i in r.get("items") or [] if isinstance(i, dict))
        sl = r.get("slice") if isinstance(r.get("slice"), dict) else {}
        span = clock.bars(_num(sl.get("from")), _num(sl.get("to"))) if sl and clock.bpm else None
        L.append(f"- Demos {r.get('round')}: {items}" + (f" (slice {_num(sl.get('from')):.2f}–{_num(sl.get('to')):.2f} s"
                 + (f", bars {span[0]}–{span[1]}" if span else "") + ")" if sl else ""))
    if data.get("cuts"):
        L.append("- Cuts: " + ", ".join(f"{c.get('id')} `{c.get('video')}`" for c in data["cuts"] if isinstance(c, dict)))
    if arch:
        L.append(f"- Archived rounds: {', '.join(r['file'] for r in arch)}")
    info = running(files)
    key = read_key(files)
    L += ["", "## Server", ""]
    if info:
        L.append(f"- Running at http://127.0.0.1:{info['port']}/ (pid {info['pid']}). The full address with its key: "
                 f"`board.py serve` prints it again without restarting anything.")
    else:
        L.append("- Not running." + (f" `serve` starts it again on port {key['port']} with the same key, so the "
                                     "link the user has keeps working (unless that port is taken)." if key.get("port") else ""))
    py = "python <skill folder>/scripts/board.py"
    ver = skill_version()
    L += ["", "## Resume", "",
          "Run board.py from the film-studio skill as it is installed now, not from a path an earlier session "
          "used: a plugin update installs into a new folder, and an old path keeps running the old version."
          + (f" This hand-off was written with film-studio {ver}." if ver else ""), "", "```text",
          f"{py} handoff \"{board}\" --owner <your session name>   # take the folder over",
          f"{py} serve \"{board}\"", f"{py} read \"{board}\"",
          f"{py} wait \"{board}\" --name <your session name>", "```", ""]
    return "\n".join(L)


def cmd_handoff(a) -> int:
    board = Path(a.board).resolve()
    data = load_board(board)
    files = board_files(board)
    if a.owner is not None:
        name = one_line(a.owner, 60)
        if name:
            write_json(files["owner"], {"name": name, "at": now()})
            update_feedback(files["feedback"], lambda fb: beat(fb, "working", name), bump=False)
        elif files["owner"].is_file():
            files["owner"].unlink()
    out = None if a.out == "-" else (Path(a.out).resolve() if a.out else files["handoff"])
    nxt = NEXT_STEPS
    if out and out.is_file():  # keep what the last agent wrote under Next steps
        old = out.read_text(encoding="utf-8", errors="replace")
        i = old.find("## Next steps")
        if i >= 0:
            nxt = old[i:].rstrip() + "\n"
    text = handoff_text(board, data, files) + "\n" + nxt
    if out is None:
        print(text)
        return 0
    out.write_text(text, encoding="utf-8")
    own = read_owner(files)
    print(f"wrote {out} ({text.count(chr(10))} lines)" + (f"; the board folder is owned by {own['name']}" if own else "")
          + ". Fill in its Next steps section before you stop; the next agent reads it first and takes over with "
          f"board.py handoff {board} --owner <its name>")
    return 0


# ---------------------------------------------------------------- round

def cmd_round(a) -> int:
    board = Path(a.board).resolve()
    data = load_board(board)
    files = board_files(board)
    old = data.get("round") or "r1"
    if a.name == old:
        sys.exit(f"error: the board is already in round {old}")
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", a.name):
        sys.exit("error: a round name is letters, digits, dots, dashes or underscores, such as r2")
    files["archive"].mkdir(exist_ok=True)
    dest = files["archive"] / f"{old}.json"
    n = 2
    while dest.exists():
        dest = files["archive"] / f"{old}-{n}.json"
        n += 1
    result = {}
    board_copy = copy.deepcopy(data)
    frames = frame_hashes(data, files["base"])

    def change(fb):
        snapshot = {"round": old, "archived": now(), "title": data.get("title"),
                    "notes": copy.deepcopy(fb["notes"]), "picks": copy.deepcopy(fb["picks"]), "done": fb.get("done"),
                    "board": board_copy, "frames": frames}
        write_json(dest, snapshot)
        keep, closed = [], 0
        for root, msgs in threads(fb["notes"]):
            if root.get("status") == "verified":
                closed += 1
            else:
                keep.extend(msgs)
        result.update(archived=len(fb["notes"]), closed=closed,
                      threads=len({m.get("id") for m in keep if not m.get("parent")}))
        fb["notes"] = keep
        fb["picks"] = {k: {} for k in PICK_KINDS}
        fb["done"] = None
        if isinstance(fb.get("agent"), dict) and isinstance(fb["agent"].get("seen"), dict):
            fb["agent"]["seen"]["picks"], fb["agent"]["seen"]["done"] = {}, None

    update_feedback(files["feedback"], change)
    gone = clean_pending(files["base"], 3600)  # an upload in a note still being typed survives
    data["round"] = a.name
    data["updated"] = now()
    write_json(board, data)
    print(f"archived round {old} to {dest.relative_to(files['base']).as_posix()} ({result['archived']} notes, picks (style picks and saved live settings too), "
          f"done, a copy of board.json and {len(frames)} frame hash(es)); {result['closed']} confirmed thread(s) "
          f"closed; {result['threads']} thread(s) carried over with their history; board.json round is now {a.name}"
          + (f"; removed {gone} unused upload(s)" if gone else ""))
    return 0


# ---------------------------------------------------------------- import (static boards)

EXT_FOR = {v.split(";")[0]: k for k, v in list(TYPES.items()) + list(MIME.items())}
EXT_FOR.update({"image/jpeg": ".jpg", "text/plain": ".txt", "audio/mpeg": ".mp3", "video/mp4": ".mp4"})


def decode_data_url(s: str):
    """(bytes, mime) from a data: URL, or (None, why)."""
    m = re.match(r"^data:([^;,]*)((?:;[^;,]*)*),(.*)$", s, re.S)
    if not m:
        return None, "not a data: URL"
    if len(m.group(3)) > MAX_UPLOAD * 4 // 3 + 16:
        return None, f"larger than {MAX_UPLOAD // 1048576} MB"
    try:
        if ";base64" in m.group(2).lower():
            raw = base64.b64decode(re.sub(r"\s+", "", m.group(3)))
        else:
            raw = unquote_to_bytes(m.group(3))
    except (ValueError, TypeError) as e:
        return None, f"cannot decode: {e}"
    return raw, (m.group(1) or "application/octet-stream").lower()


def import_atts(base: Path, items, dest_rel: str, report: list, owner: str) -> list:
    """Attachments from a static board: `data` unpacked into dest_rel/<n>-<name>; a `path` kept if it is an
    existing file under uploads/."""
    out, used = [], set()
    for a in (items if isinstance(items, list) else [])[:MAX_ATTACH]:
        if not isinstance(a, dict):
            continue
        n = a.get("n")
        if isinstance(n, bool) or not isinstance(n, int) or n < 1 or n in used:
            n = max(used | {0}) + 1
        used.add(n)
        name = str(a.get("name") or "file").strip()[:200] or "file"
        role = "markup" if a.get("role") == "markup" else None
        if isinstance(a.get("data"), str):
            raw, mime = decode_data_url(a["data"])
            if raw is None:
                report.append(f"{owner}: attachment {n} ({name}) skipped: {mime}")
                continue
            fname = safe_name(name)
            if not Path(fname).suffix and EXT_FOR.get(mime):
                fname += EXT_FOR[mime]
            dest = base / dest_rel
            dest.mkdir(parents=True, exist_ok=True)
            target = dest / f"{n}-{fname}"
            if not (target.is_file() and target.read_bytes() == raw):  # the same file imported before is reused
                target = unique_path(target)
                target.write_bytes(raw)
            out.append(attachment_entry(base, target, n, name, role))
            report.append(f"{owner}: unpacked {target.relative_to(base).as_posix()}")
        elif isinstance(a.get("path"), str):
            p = safe_path(base, a["path"])
            up = (base / "uploads").resolve()
            if p and p.is_file() and up in p.parents and "_pending" not in p.relative_to(up).parts:
                out.append(attachment_entry(base, p, n, name, role))
            else:
                report.append(f"{owner}: attachment {n} ({name}) skipped: {a['path']} is not a file in uploads/")
    return out


def import_note(n: dict, nid: str, parent, data: dict, base: Path, report: list) -> dict:
    """A note from a static board's download, cleaned like the server cleans a posted one."""
    note = {"id": nid, "round": str(n.get("round") or data.get("round") or "r1")[:40],
            "at": str(n.get("at") or now())[:40], "by": str(n.get("by") or "user")[:60],
            "text": str(n.get("text") or "")[:MAX_TEXT], "parent": parent}
    if isinstance(n.get("who"), str) and n["who"].strip():
        note["who"] = one_line(n["who"], 60)
    t = n.get("target") if isinstance(n.get("target"), dict) else {"kind": "general"}
    note["target"] = {k: t[k] for k in ("kind", "id", "round", "v") if t.get(k) is not None} \
        if t.get("kind") in NOTE_KINDS else {"kind": "general"}
    for k in ("t", "t2"):
        if n.get(k) is not None and _num(n.get(k), -1) >= 0:
            note[k] = round(_num(n[k]), 3)
    for k in ("frame", "frame2"):
        if n.get(k) is not None and _num(n.get(k), -1) >= 0:
            note[k] = int(_num(n[k]))
    if isinstance(n.get("region"), dict):
        r = {k: round(min(1.0, max(0.0, _num(n["region"].get(k), 0))), 4) for k in ("x", "y", "w", "h")}
        if r["w"] > 0 and r["h"] > 0:
            note["region"] = r
    markup, err = clean_markup(n.get("markup"))
    if err:
        report.append(f"{nid}: drawing skipped: {err}")
    elif markup:
        note["markup"] = markup
    anchor = clean_anchor(n.get("anchor"))
    if anchor:
        note["anchor"] = anchor
    if not parent:
        for k in ("params", "param_defaults"):
            vals, err = clean_values(n.get(k))
            if err:
                report.append(f"{nid}: {k} skipped: {err}")
            elif vals is not None:
                note[k] = vals
    if isinstance(n.get("change"), str):
        note["change"] = n["change"][:40]
    if isinstance(n.get("rule"), str) and n["rule"].strip():
        note["rule"] = one_line(n["rule"], 500)
    if not parent:
        note["status"] = n.get("status") if n.get("status") in NOTE_STATUS else (
            "verified" if n.get("resolved") is True else "open")
        note["history"] = [{k: h[k] for k in ("status", "by", "who", "at", "round", "change", "reply") if h.get(k)}
                           for h in n.get("history") or [] if isinstance(h, dict) and h.get("status") in NOTE_STATUS]
        enrich_root(note, data)
    atts = import_atts(base, n.get("attachments"), f"uploads/{nid}", report, nid)
    if atts:
        note["attachments"] = atts
    return note


def enrich_root(note: dict, data: dict) -> None:
    """The versions the server records on a new root note: target.v on a shot target, shot {id, v} under t."""
    target = note.get("target") or {}
    if target.get("kind") == "shot" and target.get("v") is None and find_shot(data, target.get("id")):
        target["v"] = shot_v(find_shot(data, target["id"])) or 1
    if note.get("t") is not None and not note.get("shot"):
        sid = shot_at(data, _num(note["t"]))
        if sid:
            note["shot"] = {"id": sid, "v": shot_v(find_shot(data, sid)) or 1}


def import_plain_picks(data: dict, picks: dict, report: list) -> list:
    """Style picks and saved live settings from a static board's download, checked as the server checks them."""
    out = []
    for kind, fn in (("styles", style_pick), ("tweaks", tweak_pick)):
        got = picks.get(kind) if isinstance(picks.get(kind), dict) else {}
        for key, p in got.items():
            if not isinstance(p, dict):
                continue
            pick, err = fn(data, str(key), p, str(p.get("round") or data.get("round") or "r1"))
            if err and kind == "tweaks" and err[1] == "an earlier demo round is read-only":
                pick, err = dict(p), None  # saved while that round was current; keep it as it was
            if err or pick is None:
                report.append(f"{kind[:-1]} pick {key} skipped: {err[1] if err else 'empty'}")
                continue
            if isinstance(p.get("at"), str):
                pick["at"] = p["at"][:40]
            out.append((kind, str(key)[:120], pick))
    return out


def merge_history(a: list, b: list) -> list:
    out, seen = [], set()
    for h in list(a or []) + list(b or []):
        key = (h.get("status"), h.get("at"), h.get("by"))
        if key not in seen:
            seen.add(key)
            out.append(h)
    return sorted(out, key=lambda h: str(h.get("at") or ""))


def cmd_import(a) -> int:
    board = Path(a.board).resolve()
    data = load_board(board)
    files = board_files(board)
    base = files["base"]
    src = Path(a.file).resolve()
    if src == files["feedback"].resolve():
        sys.exit("error: that is feedback.json itself; give the file the static board downloaded")
    try:
        doc = read_json(src)
    except FileNotFoundError:
        sys.exit(f"error: {a.file} not found")
    except ValueError as e:
        sys.exit(f"error: {a.file} is not valid JSON: {e}")
    if not isinstance(doc, dict) or not isinstance(doc.get("notes", []), list):
        sys.exit(f"error: {a.file} does not look like a board's feedback (no notes list)")
    incoming = [n for n in doc.get("notes") or [] if isinstance(n, dict)]
    rnd = data.get("round") or "r1"
    report, stats = [], {"new": 0, "merged": 0, "renumbered": 0}

    def change(fb, ledger):
        if files["feedback"].is_file():
            shutil.copy2(files["feedback"], base / "feedback.json.bak")
        existing = {n.get("id"): n for n in fb["notes"]}
        by_sig = {(n.get("at"), n.get("by"), n.get("text")): n.get("id") for n in fb["notes"]}
        issued = fb["seq"]
        ids, parents, parent_of, assigned = [], [], {}, set()
        for n in incoming:
            oid = str(n.get("id") or "")
            # a reply's parent is the latest note with that id listed before it (replies follow their notes)
            parents.append(parent_of.get(str(n.get("parent")), n.get("parent")) if n.get("parent") else None)
            old = existing.get(oid)
            sig = (n.get("at"), str(n.get("by") or "user")[:60], str(n.get("text") or "")[:MAX_TEXT])
            if old is not None and old.get("at") == n.get("at") and old.get("by") == n.get("by"):
                nid = oid  # the same note
            elif sig in by_sig:
                nid = by_sig[sig]  # imported before, under the id it got then
            elif (old is None and re.match(r"^[A-Za-z0-9_-]{1,40}$", oid) and oid not in assigned
                  and not (note_number(oid) and note_number(oid) <= issued)):
                nid = oid  # new on the static page
            else:  # an id this board already gave to another note: the incoming one gets the next free id
                fb["seq"] = max([fb["seq"]] + [note_number(i) for i in assigned]) + 1
                while (base / "uploads" / f"n{fb['seq']}").exists():
                    fb["seq"] += 1
                nid = f"n{fb['seq']}"
                stats["renumbered"] += 1
                report.append(f"{oid or '(no id)'} is a different note from this board's {oid}; imported as {nid}")
            ids.append(nid)
            assigned.add(nid)
            parent_of[oid] = nid
        for n, nid, parent in zip(incoming, ids, parents):
            if nid in existing:
                old = existing[nid]
                if not old.get("parent"):
                    hist = merge_history(old.get("history"), [
                        {k: h[k] for k in ("status", "by", "who", "at", "round", "change", "reply") if h.get(k)}
                        for h in n.get("history") or [] if isinstance(h, dict) and h.get("status") in NOTE_STATUS])
                    if len(hist) != len(old.get("history") or []):
                        stats["merged"] += 1
                    old["history"] = hist
                    if hist:
                        old["status"] = hist[-1]["status"]
                    elif old.get("status") == "open" and n.get("status") in NOTE_STATUS:
                        old["status"] = n["status"]
                    if n.get("rule") and not old.get("rule"):
                        old["rule"] = one_line(n["rule"], 500)
                if not old.get("attachments") and n.get("attachments"):
                    old["attachments"] = import_atts(base, n["attachments"], f"uploads/{nid}", report, nid)
                continue
            fb["notes"].append(import_note(n, nid, parent, data, base, report))
            existing[nid] = fb["notes"][-1]
            stats["new"] += 1
        fb["seq"] = max([fb["seq"]] + [note_number(n.get("id")) for n in fb["notes"]])
        picks = doc.get("picks") if isinstance(doc.get("picks"), dict) else {}
        clean = {k: {} for k in PICK_KINDS}
        for kind, key, p in import_plain_picks(data, picks, report):
            clean[kind][key] = p
        for kind in ("demos", "decisions", "shots"):
            for key, p in (picks.get(kind) or {}).items() if isinstance(picks.get(kind), dict) else []:
                if not isinstance(p, dict):
                    continue
                p = {k: v for k, v in p.items() if k in ("choice", "mix", "other", "note", "status", "at", "round")
                     and isinstance(v, str)}
                atts = import_atts(base, (picks[kind][key] or {}).get("attachments"),
                                   f"uploads/pick-{kind}-{safe_name(key)}", report, f"pick {kind}/{key}")
                if kind != "shots":
                    p["attachments"] = atts
                clean[kind][str(key)[:80]] = p
        fb["picks"] = clean
        fb["done"] = doc.get("done") if isinstance(doc.get("done"), dict) else None
        stats["rules"] = len(sync_rules(fb, ledger, rnd))

    update_both(files, change)
    for line in report:
        print(f"  {line}")
    print(f"imported {a.file}: {stats['new']} new note(s), {stats['merged']} with a newer status, "
          f"{stats['renumbered']} renumbered; picks and done taken from the download; "
          f"{stats['rules']} new standing rule(s). The old file is feedback.json.bak. Next: board.py read {board}")
    return 0


# ---------------------------------------------------------------- the page

def prepare(data: dict, base: Path, static: bool, inline_audio: bool = True) -> dict:
    out = copy.deepcopy(data)
    out.setdefault("round", "r1")
    arch = read_archive(base)
    out["_archive"] = [{"round": r["round"], "file": r["file"], "archived": r["archived"]} for r in arch]
    if static:
        out["_archive_rounds"] = {}
        for r in arch:
            try:
                out["_archive_rounds"][r["file"]] = read_json(r["path"])
            except (OSError, ValueError):
                pass
        fbp = base / "feedback.json"
        if fbp.is_file():  # the threads so far, so a static copy shows earlier notes and the agent's replies
            try:
                fb = load_feedback(fbp)
                out["_feedback"] = {"notes": fb["notes"], "picks": fb["picks"], "done": fb.get("done"),
                                    "seq": fb["seq"]}  # a static page numbers its new notes after seq
            except (OSError, ValueError):
                pass
        out["_ledger"] = load_ledger(base / "ledger.json")
        audio = (out.get("timing") or {}).get("audio")
        p = safe_path(base, audio) if isinstance(audio, str) and not is_url(audio) else None
        if inline_audio and p and p.is_file() and p.stat().st_size < 40 * 1024 * 1024:
            mime = MIME.get(p.suffix.lower(), "application/octet-stream")
            out["_audio_inline"] = f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode("ascii")
    out["_page_id"] = hashlib.sha1(str(base.resolve()).encode("utf-8")).hexdigest()[:12]
    out["_generated"] = now()
    return out


def fonts_css(mode: str) -> str:
    faces = []
    for family, weight, name in PLEX:
        path = FONTS / name
        if path.is_file():
            url = (f"data:font/woff2;base64,{base64.b64encode(path.read_bytes()).decode('ascii')}" if mode == "static"
                   else f"/_fonts/{name}")
            faces.append(f'@font-face {{ font-family: "{family}"; font-weight: {weight}; font-style: normal; '
                         f'font-display: swap; src: url("{url}") format("woff2"); }}')
    return "<style>\n" + "\n".join(faces) + "\n</style>\n" if faces else ""


def styles_tag(mode: str) -> str:
    """The style catalogue for the Inspiration section: a script the server serves, or inlined in a static page;
    nothing when the catalogue is not there (the page then shows the ids it was given)."""
    p = styles_path()
    if p is None:
        return ""
    if mode != "static":
        return '<script src="/_styles/styles.js"></script>\n'
    js = p.read_text(encoding="utf-8", errors="replace")
    js = re.sub(r"</(script)", r"<\\/\1", js, flags=re.I)  # the script element must not end early
    return "<script>\n" + js + "\n</script>\n"


def render(data: dict, config: dict, mode: str) -> str:
    template = TEMPLATE.read_text(encoding="utf-8")

    def blob(obj) -> str:  # JSON inside <script>: escape the characters that could end the element
        return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")

    lang = "zh" if str(data.get("lang") or "").startswith("zh") else "en"
    return (template.replace("__PAGE_TITLE__", html.escape(str(data.get("title") or "Film board"), quote=False))
            .replace("__PAGE_LANG__", "zh-CN" if lang == "zh" else "en")
            .replace("<!-- page:fonts -->", fonts_css(mode))
            .replace("<!-- page:styles -->", styles_tag(mode))
            .replace("__BOARD_DATA__", blob(data))
            .replace("__BOARD_CONFIG__", blob(config)))


def cmd_build(a) -> int:
    board = Path(a.board).resolve()
    data = load_checked(board, quiet_warnings=False)
    files = board_files(board)
    out = Path(a.out).resolve() if a.out else files["base"] / "board.html"
    if out.parent != files["base"]:
        print("warning: board.html is written outside the board folder, so its relative media paths will not "
              "resolve; keep it next to board.json", file=sys.stderr)
    page = prepare(data, files["base"], static=True, inline_audio=not a.no_inline_audio)
    out.write_text(render(page, {"mode": "static"}, "static"), encoding="utf-8")
    size = out.stat().st_size
    print(f"wrote {out} ({size // 1024} KB, static: data" + (", fonts and the music inlined" if page.get("_audio_inline")
                                                              else " and fonts inlined") +
          "). Open it in a browser next to its media folders. Feedback, with the files the user attaches, stays "
          "in that browser until the user presses Download feedback.json and gives you the file; take it in with: "
          f"board.py import {board} <downloaded file>, then board.py read {board}")
    return 0


# ---------------------------------------------------------------- server

class BoardServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # on Windows, reuse would let two servers share a port

    def server_bind(self):  # skip HTTPServer's reverse DNS lookup of the address
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class Handler(BaseHTTPRequestHandler):
    server_version = APP
    protocol_version = "HTTP/1.1"
    ctx: dict = {}  # set by serve_foreground(): board, files, token

    def log_message(self, fmt, *args):
        line = str(args[0] if args else "")
        if "/api/state" in line or " 206 " in f" {args[1] if len(args) > 1 else ''} ":
            return  # the page's waiting requests and video ranges would flood the log
        sys.stderr.write(f"{now()} {fmt % args}\n")

    def send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True

    def json(self, code: int, obj):
        self.send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def allowed(self) -> bool:
        """Only this computer's own browser: the Host header must name the loopback address, which keeps out web
        pages that rebind their domain to 127.0.0.1; reads and writes of feedback also need the page's key."""
        port = self.server.server_address[1]
        if self.headers.get("Host", "") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            self.close_connection = True  # the body, if any, is not read
            self.json(403, {"error": "host not allowed"})
            return False
        return True

    def authed(self) -> bool:
        ok = hmac.compare_digest(self.headers.get("X-Board-Token", ""), self.ctx["token"])
        if not ok:
            self.close_connection = True
            self.json(403, {"error": "missing or wrong key; open the address board.py serve printed"})
        return ok

    def body(self):
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            self.close_connection = True
            self.json(415, {"error": "send JSON"})
            return None
        n = int(_num(self.headers.get("Content-Length"), 0))
        if n > MAX_BODY:
            self.close_connection = True
            self.json(413, {"error": "too large"})
            return None
        try:
            doc = json.loads(self.rfile.read(n).decode("utf-8") or "null")
        except (ValueError, UnicodeDecodeError):
            self.json(400, {"error": "not JSON"})
            return None
        if not isinstance(doc, dict):
            self.json(400, {"error": "send an object"})
            return None
        return doc

    def board(self):
        """The current board.json, re-read on every request so edits show on reload."""
        try:
            data = read_json(self.ctx["board"])
            if not isinstance(data, dict):
                raise ValueError("not an object")
            errors, _ = check(data, self.ctx["board"].parent)
            self.ctx["last_good"] = data
            return data, errors
        except (OSError, ValueError) as e:
            return self.ctx.get("last_good"), [f"board.json could not be read: {e}"]

    def mtime(self, key: str) -> float:
        try:
            return (self.ctx["board"] if key == "board" else self.ctx["files"][key]).stat().st_mtime
        except OSError:
            return 0

    def state(self) -> dict:
        fb = load_feedback(self.ctx["files"]["feedback"])
        return {"rev": fb["rev"], "notes": fb["notes"], "picks": fb["picks"], "done": fb.get("done"),
                "agent": agent_status(fb), "board_mtime": self.mtime("board"),
                "ledger": load_ledger(self.ctx["files"]["ledger"])}

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self.allowed():
            return
        url = urlsplit(self.path)
        if url.path in ("/", "/index.html"):
            data, errors = self.board()
            if data is None:
                items = "".join(f"<li>{html.escape(e)}</li>" for e in errors)
                page = ("<!doctype html><meta charset=utf-8><title>board.json has problems</title>"
                        f"<h1>board.json has problems</h1><ul>{items}</ul>")
                return self.send(500, page.encode("utf-8"), "text/html; charset=utf-8")
            page = prepare(data, self.ctx["board"].parent, static=False)
            page["_errors"] = errors
            out = render(page, {"mode": "local", "api": "/api/", "live": "/_live/" + self.ctx["live_key"] + "/"}, "local")
            csp = ("default-src 'none'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'unsafe-inline'; "
                   "script-src 'self' 'unsafe-inline'; font-src 'self'; connect-src 'self'; frame-src 'self'; "
                   "child-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            return self.send(200, out.encode("utf-8"), "text/html; charset=utf-8", {"Content-Security-Policy": csp})
        if url.path == "/api/ping":
            return self.json(200, {"app": APP, "pid": os.getpid(), "board": str(self.ctx["board"])})
        if url.path == "/api/state":
            if not self.authed():
                return
            query = parse_qs(url.query)
            try:
                since = int((query.get("since") or ["-1"])[0])
            except ValueError:
                since = -1
            known = (query.get("agent") or [""])[0]
            try:
                mt = float((query.get("mtime") or ["0"])[0])
            except ValueError:
                mt = 0.0
            deadline = time.time() + POLL_HOLD
            ledger_mt = self.mtime("ledger")
            state = self.state()
            # hold the request until feedback or the ledger changes, the agent starts or stops reading, or
            # board.json changes
            while (state["rev"] == since and state["agent"]["state"] == known
                   and (not mt or state["board_mtime"] == mt) and self.mtime("ledger") == ledger_mt
                   and time.time() < deadline):
                time.sleep(0.4)
                state = self.state()
            return self.json(200, state)
        if url.path.startswith("/api/"):
            return self.json(404, {"error": "not found"})
        if url.path.startswith("/_fonts/"):
            font = FONTS / Path(unquote(url.path)).name
            if font.suffix == ".woff2" and font.is_file():
                return self.send(200, font.read_bytes(), "font/woff2", {"Cache-Control": "max-age=86400"})
            return self.json(404, {"error": "not found"})
        if url.path == "/_styles/styles.js":
            sp = styles_path()
            if sp is None:
                return self.json(404, {"error": "no style catalogue"})
            return self.send(200, sp.read_bytes(), "text/javascript; charset=utf-8")
        base = self.ctx["board"].parent
        rel = unquote(url.path).lstrip("/")
        keyed = False
        prefix = "_live/" + self.ctx.get("live_key", "-") + "/"
        if rel.startswith("_live/"):  # a live demo's own files, as its iframe asks for them (see live_headers)
            if not rel.startswith(prefix):
                return self.json(404, {"error": "not found"})
            rel, keyed = rel[len(prefix):], True
        target = safe_path(base, rel)
        if (target is None or not target.is_file() or target.name in PRIVATE
                or target.name.endswith((".lock", ".tmp", ".part"))):
            return self.json(404, {"error": "not found"})
        ext = target.suffix.lower()
        in_demos = (base / "demos").resolve() in target.parents
        if keyed and not in_demos:
            return self.json(404, {"error": "not found"})
        if in_demos and (ext in LIVE_MIME or ext in MIME):
            return self.send_file(target, LIVE_MIME.get(ext) or MIME[ext], live=True, keyed=keyed)
        if (base / "uploads").resolve() in target.parents:
            # a file someone attached: shown when it is a known media or text type, otherwise only downloaded;
            # pages and scripts are never rendered from here
            if ext in MIME and ext not in RISKY_EXT:
                return self.send_file(target, MIME[ext])
            return self.send_file(target, "application/octet-stream", download=True)
        if ext not in MIME:
            return self.json(404, {"error": "not found"})
        self.send_file(target, MIME[ext])

    def live_headers(self, path: Path, keyed: bool) -> dict:
        """A live demo's page runs sandboxed (scripts only, an opaque origin) even when opened on its own and may be
        framed only by this board. Under /_live/<key>/ (the address the board's iframe uses, so the demo's relative
        loads carry the key) its fonts, images and data come with CORS for that opaque origin ("null"); a page
        elsewhere cannot guess the key, so it cannot read them."""
        port = self.server.server_address[1]
        out = {}
        if path.suffix.lower() in (".html", ".htm"):
            out["Content-Security-Policy"] = (
                "sandbox allow-scripts; default-src 'self' data: blob:; script-src 'self' 'unsafe-inline' 'unsafe-eval' "
                "blob:; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
                "media-src 'self' data: blob:; connect-src 'self' data: blob:; worker-src 'self' blob:; "
                f"frame-ancestors http://127.0.0.1:{port} http://localhost:{port}; base-uri 'self'; form-action 'none'")
        if keyed and self.headers.get("Origin") == "null":
            out["Access-Control-Allow-Origin"] = "null"
            out["Vary"] = "Origin"
        return out

    def send_file(self, path: Path, ctype: str, download: bool = False, live: bool = False, keyed: bool = False):
        """A file from the board folder, with byte ranges (206) so the browser can seek video and audio."""
        ext = path.suffix.lower()
        size = path.stat().st_size
        start, end, code = 0, size - 1, 200
        rng = self.headers.get("Range")
        if rng:
            m = re.match(r"^\s*bytes\s*=\s*(\d*)\s*-\s*(\d*)\s*(?:,.*)?$", rng)
            if not m or (m.group(1) == "" and m.group(2) == ""):
                return self.send(416, b"", "text/plain", {"Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"})
            if m.group(1) == "":
                start, end = max(0, size - int(m.group(2))), size - 1
            else:
                start = int(m.group(1))
                end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
                if not m.group(2) and (ext in VIDEO_EXT or ext in AUDIO_EXT):
                    end = min(end, start + MEDIA_CHUNK - 1)
            if start >= size or start > end:
                return self.send(416, b"", "text/plain", {"Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"})
            code = 206
        headers = {"Accept-Ranges": "bytes", "Last-Modified": formatdate(path.stat().st_mtime, usegmt=True)}
        if live:
            headers.update(self.live_headers(path, keyed))
        elif ext == ".svg" or download:  # opened on its own, a drawing (or anything downloaded) runs nothing
            headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; sandbox"
        if download:
            plain = re.sub(r'[^A-Za-z0-9._-]', "_", path.name)
            headers["Content-Disposition"] = f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(path.name)}"
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(end - start + 1))
            if code == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            if self.command == "HEAD":
                return
            with open(path, "rb") as f:
                f.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = f.read(min(256 * 1024, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True  # the browser cancels ranges it no longer needs; that is normal

    def upload(self):
        """POST /api/uploads: the raw file, streamed to uploads/_pending/<12 hex>-<safe name> in chunks."""
        if self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            return self.json(411, {"error": "send the file with a Content-Length"})
        try:
            n = int(self.headers.get("Content-Length") or "")
        except ValueError:
            self.close_connection = True
            return self.json(411, {"error": "send the file with a Content-Length"})
        if n < 0:
            self.close_connection = True
            return self.json(400, {"error": "bad Content-Length"})
        if n > MAX_UPLOAD:
            self.close_connection = True  # the body is not read
            return self.json(413, {"error": f"too large: at most {MAX_UPLOAD // (1024 * 1024)} MB per file"})
        name = unquote(self.headers.get("X-File-Name") or "").strip()[:255] or "file"
        name = re.split(r"[\\/]", name)[-1] or "file"
        pending = self.ctx["files"]["pending"]
        fname = f"{secrets.token_hex(6)}-{safe_name(name)}"
        final, part = pending / fname, pending / (fname + ".part")
        left = n
        try:
            pending.mkdir(parents=True, exist_ok=True)
            self.connection.settimeout(60)  # a sender that stops does not hold the thread forever
            with open(part, "wb") as f:
                while left > 0:
                    chunk = self.rfile.read(min(UPLOAD_CHUNK, left))
                    if not chunk:
                        break
                    f.write(chunk)
                    left -= len(chunk)
            if left:
                raise ConnectionError("the upload stopped before the end")
            os.replace(part, final)
        except (OSError, ConnectionError) as e:
            self.close_connection = True
            try:
                part.unlink()
            except OSError:
                pass
            return self.json(400 if left else 500, {"error": f"upload failed: {e}"})
        finally:
            try:
                self.connection.settimeout(None)
            except OSError:
                pass
        given = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        ctype = file_type(fname)
        if ctype == "application/octet-stream" and re.match(r"^[a-z0-9.+-]+/[a-z0-9.+-]+$", given):
            ctype = given
        return self.json(200, {"path": f"uploads/_pending/{fname}", "name": name, "size": n, "type": ctype,
                               "kind": file_kind(fname)})

    def do_PUT(self):
        if not self.allowed() or not self.authed():
            return
        parts = [unquote(p) for p in urlsplit(self.path).path.split("/") if p]
        if len(parts) != 4 or parts[:2] != ["api", "picks"] or parts[2] not in PICK_KINDS:
            self.close_connection = True
            return self.json(404, {"error": "not found"})
        kind, key = parts[2], parts[3]
        doc = self.body()
        if doc is None:
            return
        data, _ = self.board()
        data = data or {}
        base = self.ctx["board"].parent
        rnd = data.get("round") or "r1"
        if kind in ("styles", "tweaks"):
            pick, err = (style_pick if kind == "styles" else tweak_pick)(data, key, doc, rnd)
            if err:
                return self.json(err[0], {"error": err[1]})

            def change_plain(fb):
                if pick is None:
                    fb["picks"][kind].pop(key, None)
                else:
                    fb["picks"][kind][key] = pick
            update_feedback(self.ctx["files"]["feedback"], change_plain)
            return self.json(200, pick or {"cleared": True})
        folder = f"uploads/pick-{kind}-{safe_name(key)}"
        atts, err = check_attachments(base, doc.get("attachments"), keep_dir=folder)
        if err:
            return self.json(400, {"error": err})
        if doc.get("clear"):
            pick = None
        elif kind == "demos":
            r = demo_round(data, key)
            if r is None:
                return self.json(404, {"error": f"no demo round {key}"})
            if r is not demo_round(data):
                return self.json(400, {"error": "an earlier demo round is read-only"})
            choice = doc.get("choice")
            if choice != "mix" and choice not in {i.get("id") for i in r.get("items") or []}:
                return self.json(400, {"error": f"unknown demo {choice!r}"})
            pick = {"choice": choice, "mix": str(doc.get("mix") or "")[:MAX_TEXT],
                    "note": str(doc.get("note") or "")[:MAX_TEXT], "at": now(), "round": rnd}
        elif kind == "decisions":
            d = next((d for d in data.get("decisions") or [] if d.get("id") == key), None)
            if d is None:
                return self.json(404, {"error": f"no decision {key}"})
            choice = doc.get("choice")
            if choice is not None and choice not in {o.get("id") for o in d.get("options") or []} | {"other"}:
                return self.json(400, {"error": f"unknown option {choice!r}"})
            pick = {"choice": choice, "other": str(doc.get("other") or "")[:MAX_TEXT],
                    "note": str(doc.get("note") or "")[:MAX_TEXT], "at": now(), "round": rnd}
        else:
            if key not in {sh.get("id") for _, sh in all_shots(data)}:
                return self.json(404, {"error": f"no shot {key}"})
            if doc.get("status") not in ("ok", "change"):
                return self.json(400, {"error": "status must be ok or change"})
            pick = {"status": doc["status"], "at": now(), "round": rnd}
        if pick is not None and kind != "shots":
            pick["who"] = one_line(doc.get("who"), 60) if isinstance(doc.get("who"), str) else ""
            if not pick["who"]:
                del pick["who"]

        def change(fb):
            if pick is None:
                fb["picks"][kind].pop(key, None)
            else:
                if kind != "shots":
                    pick["attachments"] = place_attachments(base, atts, folder)
                fb["picks"][kind][key] = pick
        try:
            update_feedback(self.ctx["files"]["feedback"], change)
        except OSError as e:
            return self.json(500, {"error": f"could not save the attached files: {e}"})
        self.json(200, pick or {"cleared": True})

    def do_POST(self):
        if not self.allowed() or not self.authed():
            return
        parts = [unquote(p) for p in urlsplit(self.path).path.split("/") if p]
        if parts == ["api", "uploads"]:
            return self.upload()
        doc = self.body()
        if doc is None:
            return
        data, _ = self.board()
        data = data or {}
        rnd = data.get("round") or "r1"
        files = self.ctx["files"]
        base = self.ctx["board"].parent
        fbpath = files["feedback"]
        if parts == ["api", "done"]:
            done = {"round": rnd, "at": now()}
            update_feedback(fbpath, lambda fb: fb.__setitem__("done", None if doc.get("undo") else done))
            return self.json(200, done)
        try:
            if parts == ["api", "notes"]:
                return self.post_note(doc, data, rnd, base)
            if len(parts) == 4 and parts[:2] == ["api", "notes"] and parts[3] in ("status", "resolve"):
                return self.post_status(parts[2], parts[3], doc, rnd, base)
            if len(parts) == 4 and parts[:2] == ["api", "notes"] and parts[3] == "delete":
                return self.post_delete(parts[2], base)
        except Refused as e:
            return self.json(e.code, {"error": e.message})
        except OSError as e:
            return self.json(500, {"error": f"could not save: {e}"})
        self.json(404, {"error": "not found"})

    def post_note(self, doc: dict, data: dict, rnd: str, base: Path):
        text = str(doc.get("text") or "").strip()
        atts, err = check_attachments(base, doc.get("attachments"))
        if err:
            raise Refused(400, err)
        if not text and not atts:
            raise Refused(400, "a note needs some text")
        fields = {"by": "user", "text": text[:MAX_TEXT], "round": rnd}
        if isinstance(doc.get("who"), str) and doc["who"].strip():
            fields["who"] = one_line(doc["who"], 60)
        markup, err = clean_markup(doc.get("markup"))
        if err:
            raise Refused(400, err)
        if markup:
            fields["markup"] = markup
        anchor = clean_anchor(doc.get("anchor"))
        if anchor:
            fields["anchor"] = anchor
        parent = doc.get("parent")
        if not parent:
            for k in ("params", "param_defaults"):
                vals, err = clean_values(doc.get(k))
                if err:
                    raise Refused(400, err)
                if vals is not None:
                    fields[k] = vals
            target = valid_target(data, doc.get("target"), load_ledger(self.ctx["files"]["ledger"]))
            if target is None:
                raise Refused(400, "a note needs a known target")
            fields["target"] = target
            duration = _num((data.get("timing") or {}).get("duration"), 0)
            clock = Clock(data)
            if doc.get("t") is not None:
                t = _num(doc.get("t"), -1)
                if t < 0 or (duration and t > duration + 60):
                    raise Refused(400, "t is outside the film")
                fields["t"], fields["frame"] = round(t, 3), clock.frame(t)
                if doc.get("t2") is not None:
                    t2 = _num(doc.get("t2"), -1)
                    if t2 < 0 or (duration and t2 > duration + 60):
                        raise Refused(400, "t2 is outside the film")
                    if abs(t2 - t) > 1e-6:
                        a, b = min(t, t2), max(t, t2)
                        fields.update(t=round(a, 3), frame=clock.frame(a), t2=round(b, 3), frame2=clock.frame(b))
            region = doc.get("region")
            if isinstance(region, dict):
                r = {k: round(min(1.0, max(0.0, _num(region.get(k), 0))), 4) for k in ("x", "y", "w", "h")}
                if r["w"] > 0 and r["h"] > 0:
                    fields["region"] = r
            if isinstance(doc.get("rule"), str) and doc["rule"].strip():
                fields["rule"] = one_line(doc["rule"], 500)
            enrich_root(fields, data)

        def change(fb):
            if parent:
                root = thread_root(fb["notes"], str(parent))
                if root is None:
                    raise Refused(400, "no such thread")
                fields["target"], fields["parent"] = root.get("target"), root["id"]
            note = new_note(fb, _base=base, **fields)
            if atts:
                note["attachments"] = place_attachments(base, atts, f"uploads/{note['id']}")
                if not note["text"]:
                    note["text"] = with_tokens("", note["attachments"])
            return note
        return self.json(200, update_feedback(self.ctx["files"]["feedback"], change))

    def post_status(self, nid: str, action: str, doc: dict, rnd: str, base: Path):
        """Confirm (verified) or Reopen (reopened), the user's actions; /resolve is the v0.1 form of the same."""
        lenient = action == "resolve"
        status = ("verified" if doc.get("resolved", True) else "reopened") if lenient else doc.get("status")
        if status not in ("verified", "reopened"):
            raise Refused(400, "status must be verified or reopened")
        text = str(doc.get("text") or "").strip()
        atts, err = check_attachments(base, doc.get("attachments"))
        if err:
            raise Refused(400, err)
        who = one_line(doc.get("who"), 60) if isinstance(doc.get("who"), str) else ""

        def change(fb, ledger):
            root = thread_root(fb["notes"], nid)
            if root is None:
                raise Refused(400 if lenient else 404, f"no note {nid}")
            cur = root.get("status") or "open"
            if not user_may(cur, status, root):
                if lenient:
                    return {"note": root, "reply": None}
                raise Refused(409, f"cannot set {status} on {root['id']}: it is {cur}")
            reply = None
            if text or atts:
                extra = {"who": who} if who else {}
                reply = new_note(fb, _base=base, round=rnd, by="user", target=root.get("target"), parent=root["id"],
                                 text=text[:MAX_TEXT], **extra)
                if atts:
                    reply["attachments"] = place_attachments(base, atts, f"uploads/{reply['id']}")
                    if not reply["text"]:
                        reply["text"] = with_tokens("", reply["attachments"])
            if status == "verified" and isinstance(doc.get("rule"), str) and doc["rule"].strip():
                root["rule"] = one_line(doc["rule"], 500)
            set_status(root, status, "user", rnd, who=who, reply=reply and reply["id"])
            sync_rules(fb, ledger, rnd)
            return {"note": root, "reply": reply}
        res = update_both(self.ctx["files"], change)
        return self.json(200, res["note"] if lenient else res)

    def post_delete(self, nid: str, base: Path):
        def change(fb, ledger):
            n = next((n for n in fb["notes"] if n.get("id") == nid), None)
            if n is None:
                raise Refused(400, f"cannot delete {nid}: missing")
            if n.get("by") != "user":
                raise Refused(400, f"cannot delete {nid}: not yours")
            if any(m.get("parent") == nid for m in fb["notes"]):
                raise Refused(400, f"cannot delete {nid}: has replies")
            fb["notes"].remove(n)
            ledger["rules"] = [r for r in ledger["rules"] if r.get("note") != nid]
            return {"deleted": nid}
        res = update_both(self.ctx["files"], change)
        folder = safe_path(base, f"uploads/{nid}")
        if folder and folder.parent == (base / "uploads").resolve() and folder.is_dir() and nid != "_pending":
            shutil.rmtree(folder, ignore_errors=True)
        return self.json(200, res)


def style_pick(data: dict, key: str, doc: dict, rnd: str):
    """PUT /api/picks/styles/<id>: (pick or None to clear, None) or (None, (status, error))."""
    cat = style_catalog() or {}
    insp = data.get("inspiration") if isinstance(data.get("inspiration"), dict) else {}
    if key not in cat and key not in (insp.get("styles") or []):
        return None, (404, f"no style {key!r} in the catalogue or in inspiration.styles")
    if doc.get("clear"):
        return None, None
    if doc.get("choice") not in STYLE_CHOICES:
        return None, (400, "choice must be love, maybe or no")
    pick = {"choice": doc["choice"], "note": str(doc.get("note") or "")[:MAX_TEXT], "at": now(), "round": rnd}
    if isinstance(doc.get("who"), str) and doc["who"].strip():
        pick["who"] = one_line(doc["who"], 60)
    return pick, None


def tweak_pick(data: dict, key: str, doc: dict, rnd: str):
    """PUT /api/picks/tweaks/<round>:<demo id>: the knob values the user saved for a live demo, checked against the
    demo's params when board.json has them. (pick or None, None) or (None, (status, error))."""
    rname, sep, iid = key.partition(":")
    r = demo_round(data, rname) if sep else None
    if r is None:
        return None, (404, f"no demo round {rname!r}; the key is <round>:<demo id>, such as r1:A")
    if r is not demo_round(data):
        return None, (400, "an earlier demo round is read-only")
    it = demo_item(data, rname, iid)
    if it is None:
        return None, (404, f"no demo {iid!r} in round {rname}")
    if not it.get("live"):
        return None, (400, f"demo {iid} has no live page, so it has no settings to save")
    if doc.get("clear"):
        return None, None
    values, err = clean_values(doc.get("values"))
    if err or values is None:
        return None, (400, err or "send {\"values\": {knob id: value}}")
    pick = {"at": now(), "round": rnd}
    if isinstance(it.get("params"), list) and it["params"]:
        values, err = fit_values(values, it["params"])
        if err:
            return None, (400, err)
    else:  # the live demo's own knobs: keep its defaults, so read can say what changed
        defaults, err = clean_values(doc.get("defaults"))
        if err:
            return None, (400, err)
        if defaults:
            pick["defaults"] = defaults
    pick["values"] = values
    if isinstance(doc.get("who"), str) and doc["who"].strip():
        pick["who"] = one_line(doc["who"], 60)
    return pick, None


class Refused(Exception):
    """A request the board turns down: the HTTP status and the message the page shows."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def valid_target(data: dict, target, ledger: dict | None = None) -> dict | None:
    if not isinstance(target, dict) or target.get("kind") not in NOTE_KINDS:
        return None
    kind, tid = target["kind"], target.get("id")
    if kind in ("brief", "general", "timing"):
        return {"kind": kind}

    def ids(items):
        return {x.get("id") for x in items or [] if isinstance(x, dict)}
    if kind == "shot" and tid in {sh.get("id") for _, sh in all_shots(data)}:
        return {"kind": kind, "id": tid}
    if kind == "scene" and tid in ids(data.get("scenes")):
        return {"kind": kind, "id": tid}
    if kind == "cut" and tid in ids(data.get("cuts")):
        return {"kind": kind, "id": tid}
    if kind == "decision" and tid in ids(data.get("decisions")):
        return {"kind": kind, "id": tid}
    if kind == "fact" and tid in ids(data.get("facts")):
        return {"kind": kind, "id": tid}
    if kind == "report" and tid in ids(data.get("reports")):
        return {"kind": kind, "id": tid}
    if kind == "change" and ledger is not None and tid in ids(ledger.get("changes")):
        return {"kind": kind, "id": tid}
    if kind == "demo":
        r = demo_round(data, target.get("round"))
        if r and tid in {i.get("id") for i in r.get("items") or []}:
            return {"kind": kind, "id": tid, "round": r.get("round")}
    return None


def target_exists(data: dict, target: dict, ledger: dict) -> bool:
    return valid_target(data, dict(target or {"kind": "general"}), ledger) is not None


def ping(port: int) -> dict | None:
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        conn.request("GET", "/api/ping", headers={"Host": f"127.0.0.1:{port}"})
        r = conn.getresponse()
        body = json.loads(r.read().decode("utf-8")) if r.status == 200 else None
        conn.close()
        return body if body and body.get("app") == APP else None
    except (OSError, ValueError):
        return None


def running(files: dict) -> dict | None:
    """The recorded server, if it is still the one answering on its port."""
    if not files["server"].is_file():
        return None
    try:
        info = read_json(files["server"])
    except (OSError, ValueError):
        return None
    live = ping(int(info.get("port", 0)))
    return info if live and live.get("pid") == info.get("pid") else None


def read_key(files: dict) -> dict:
    """server.key: the page key and port of this board's last server, so a restart keeps the same address."""
    try:
        k = read_json(files["key"])
    except (OSError, ValueError):
        return {}
    if not isinstance(k, dict):
        return {}
    out = {}
    if isinstance(k.get("token"), str) and re.match(r"^[A-Za-z0-9_-]{16,}$", k["token"]):
        out["token"] = k["token"]
    if isinstance(k.get("port"), int) and 0 < k["port"] < 65536:
        out["port"] = k["port"]
    return out


def write_key(files: dict, key: dict) -> None:
    write_json(files["key"], key)
    try:
        os.chmod(files["key"], 0o600)  # only this user reads it (Windows keeps the folder's own permissions)
    except OSError:
        pass
    gi = files["base"] / ".gitignore"  # a board made before 0.2 does not list it yet
    try:
        if gi.is_file() and "server.key" not in gi.read_text(encoding="utf-8").split():
            with open(gi, "a", encoding="utf-8") as f:
                f.write("server.key\nowner.json\n")
    except OSError:
        pass


def serve_foreground(board: Path, files: dict, port: int | None) -> int:
    if files["feedback"].is_file():
        try:
            load_feedback(files["feedback"])
        except ValueError as e:
            sys.exit(f"error: {files['feedback']} is not valid JSON ({e}); fix it or move it away first, so no "
                     "feedback is lost")
        try:  # a board from before 0.2: its fixed notes' --rule become pending rules now, so the page shows them
            ledger_now(files, (read_json(board) or {}).get("round") or "r1", save=True)
        except (OSError, ValueError, AttributeError, TimeoutError):
            pass
    key = read_key(files)
    token = key.get("token") or secrets.token_urlsafe(18)  # the same key as last time, so open pages keep working
    if port is None:
        port = key.get("port") or DEFAULT_PORT
    Handler.ctx = {"board": board, "files": files, "token": token, "live_key": secrets.token_urlsafe(12)}
    gone = clean_pending(files["base"], PENDING_AGE)
    if gone:
        print(f"removed {gone} upload(s) older than a day that never went into a note", flush=True)
    try:
        httpd = BoardServer(("127.0.0.1", port), Handler)
    except OSError:
        httpd = BoardServer(("127.0.0.1", 0), Handler)  # the port is taken: let the system pick a free one
    actual = httpd.server_address[1]
    url = f"http://127.0.0.1:{actual}/#token={token}"
    info = {"url": url, "port": actual, "pid": os.getpid(), "board": str(board), "started": now()}
    write_key(files, {"token": token, "port": actual, "at": now()})
    write_json(files["server"], info)
    print(f"serving {url}  (feedback: {files['feedback']})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        try:
            if read_json(files["server"]).get("pid") == os.getpid():
                files["server"].unlink()
        except (OSError, ValueError):
            pass
    return 0


def cmd_serve(a) -> int:
    board = Path(a.board).resolve()
    data = load_checked(board)
    files = board_files(board)
    _, warnings = check(data, files["base"])
    warnings += owner_warnings(files, a.name)
    for w in warnings:
        print(f"warning: {w}")
    if a.foreground:
        return serve_foreground(board, files, a.port)
    info = running(files)
    if info:
        print(f"already running: {info['url']}  (pid {info['pid']}; the address is unchanged; reloading the page "
              "shows the current board.json)")
        if a.open:
            import webbrowser
            webbrowser.open(info["url"])
        return 0
    before = None
    if files["server"].is_file():  # a server was started and never stopped: it died, or the computer restarted
        try:
            before = read_json(files["server"])
        except (OSError, ValueError):
            before = {}
        files["server"].unlink()
    key = read_key(files)
    port = a.port if a.port is not None else key.get("port") or DEFAULT_PORT
    cmd = [sys.executable, str(Path(__file__).resolve()), "serve", str(board), "--foreground", "--port", str(port)]
    log = open(files["log"], "ab")
    kw = {"stdin": subprocess.DEVNULL, "stdout": log, "stderr": log, "cwd": str(files["base"]), "close_fds": True}
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        try:  # leave the agent's job object, if it allows that, so the server outlives the command
            child = subprocess.Popen(cmd, creationflags=flags | 0x01000000, **kw)  # CREATE_BREAKAWAY_FROM_JOB
        except OSError:
            child = subprocess.Popen(cmd, creationflags=flags, **kw)
    else:
        child = subprocess.Popen(cmd, start_new_session=True, **kw)
    log.close()
    for _ in range(100):
        time.sleep(0.1)
        if child.poll() is not None:
            break
        info = running(files)
        if info:
            last = (f"http://127.0.0.1:{key['port']}/#token={key['token']}" if key.get("port") and key.get("token")
                    else None)
            if before is not None:
                print(f"The board's previous server (pid {before.get('pid', '?')}, port {before.get('port', '?')}) "
                      "is gone: it stopped, or the computer restarted. Started it again.")
            print(f"serving {info['url']}  (pid {info['pid']}; feedback: {files['feedback']})")
            if last and info["url"] == last:
                print("The address is unchanged: a page the user still has open reconnects by itself (or on "
                      f"reload), and the link they have still works. Stop with: board.py stop {board}")
            else:
                why = ""
                if last:
                    why = (f"The address changed: port {port} was taken, so the board is on port {info['port']} now. "
                           if info["port"] != port else f"The address changed: --port {port} was asked for. ")
                print(why + "Give the user this address as it is: the part after # is the key that lets the page "
                      f"save. Reloading shows edits to board.json. Stop with: board.py stop {board}")
            if a.open:
                import webbrowser
                webbrowser.open(info["url"])
            return 0
    tail = files["log"].read_text(encoding="utf-8", errors="replace")[-2000:] if files["log"].is_file() else ""
    print("error: the local server did not start. If this runs in a sandbox that forbids opening a port, build a "
          "static page instead (board.py build --mode static).", file=sys.stderr)
    if tail:
        print(tail, file=sys.stderr)
    return 1


def cmd_stop(a) -> int:
    board = Path(a.board).resolve()
    files = board_files(board)
    info = running(files)
    if not info:
        if files["server"].is_file():
            files["server"].unlink()
        print("no board server is running for this board")
        return 0
    try:
        os.kill(int(info["pid"]), signal.SIGTERM)  # on Windows this ends the process
    except OSError as e:
        print(f"error: could not stop pid {info['pid']}: {e}", file=sys.stderr)
        return 1
    for _ in range(30):
        if not ping(int(info["port"])):
            break
        time.sleep(0.1)
    if files["server"].is_file():
        files["server"].unlink()
    print(f"stopped the server at http://127.0.0.1:{info['port']}/ (pid {info['pid']})")
    return 0


# ---------------------------------------------------------------- new

GITIGNORE = """# film-studio board: feedback, uploads, archives, renders and big media stay out of commits;
# ledger.json (what changed for which note, and the standing rules) is committed with board.json
feedback.json
feedback.json.bak
*.lock
*.tmp
uploads/
server.json
server.log
server.key
owner.json
board.html
archive/
cuts/
demos/**/frames/
*.mp4
*.mov
*.webm
*.m4v
*.wav
*.mp3
*.m4a
*.aac
*.flac
*.ogg
"""

CONTEXT = """# {title}: context for a helper agent

Read board.json first (format: the film-studio skill's references/board-format.md). Answer the user's notes
from what is there and in this file; do not change files.

- What the film is for:
- Who decides:
- What is settled (do not reopen):
- What is still open:
- Where the sources live (fact sheet, brand rules, earlier cuts):
"""


def wav_duration(path: Path) -> float | None:
    try:
        with wave.open(str(path), "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except (wave.Error, EOFError, OSError):
        return None


def cmd_new(a) -> int:
    if not ID_RE.match(a.slug):
        sys.exit("error: the slug must be lowercase letters, digits and dashes, such as team-film")
    root = Path(a.root).resolve()
    task = root / TASK_DIR / a.slug
    if (task / "board.json").exists():
        sys.exit(f"error: {task / 'board.json'} already exists")
    for d in ("assets", "board", "demos", "cuts"):
        (task / d).mkdir(parents=True, exist_ok=True)
    copied, audio, duration = [], None, None
    for f in a.assets or []:
        src = Path(f) if Path(f).is_absolute() else Path.cwd() / f
        if not src.is_file():
            print(f"warning: {f} not found; not copied", file=sys.stderr)
            continue
        dest = task / "assets" / src.name
        linked = False
        if src.suffix.lower() in (".mp4", ".mov", ".m4v", ".webm", ".mkv") and src.stat().st_size > 50e6:
            try:   # a big reference film is only read: a hard link keeps it one file on disk instead of two
                os.link(src, dest)
                linked = True
                print(f"linked {src.name} (a hard link: write any trimmed or converted version to a new file)")
            except OSError:
                pass
        if not linked:
            shutil.copy2(src, dest)
        rel = f"assets/{src.name}"
        copied.append(rel)
        if audio is None and src.suffix.lower() in AUDIO_EXT:
            audio = rel
            duration = wav_duration(dest) if src.suffix.lower() == ".wav" else None
    title = a.slug.replace("-", " ").capitalize()
    timing = {"source": "music" if audio else "free", "duration": round(duration, 3) if duration else 60.0,
              "beatsPerBar": 4, "sections": [], "hits": []}
    if audio:
        timing["audio"] = audio
    board = {
        "title": title, "lang": "en", "round": "r1", "updated": now(),
        "brief": {"purpose": "TODO: what the film must achieve, for whom", "audience": "", "length": timing["duration"],
                  "format": {"w": 1920, "h": 1080, "fps": 30}, "languages": ["en"], "tone": "", "must": [],
                  "avoid": [], "references": [{"label": Path(p).name, "path": p} for p in copied
                                              if Path(p).suffix.lower() in IMAGE_EXT], "notes": ""},
        "timing": timing, "facts": [], "scenes": [], "decisions": [], "demos": [], "cuts": [],
    }
    write_json(task / "board.json", board)
    (task / "context.md").write_text(CONTEXT.format(title=title), encoding="utf-8")
    (task / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    print(f"board folder: {task}")
    print(f"wrote board.json (starter), context.md, .gitignore; folders assets/ board/ demos/ cuts/")
    if copied:
        print("copied: " + ", ".join(copied))
    if audio and not duration:
        print(f"set timing.duration (and bpm, offset, sections, hits) for {audio}: the starter says 60 s")
    print(f"next: fill board.json, then board.py check {task / 'board.json'}")
    return 0


# ---------------------------------------------------------------- example

def click_track(path: Path, bpm: float, bars: int, offset: float, rate: int = 22050) -> float:
    """A click track: a high click on each downbeat, a low one on the other beats, a soft pad from bar 3."""
    beat = 60.0 / bpm
    duration = offset + bars * 4 * beat + 0.5
    n = int(duration * rate)
    samples = [0.0] * n
    for b in range(bars * 4):
        start = int((offset + b * beat) * rate)
        down = b % 4 == 0
        freq, length, amp = (1760.0, 0.06, 0.8) if down else (880.0, 0.04, 0.45)
        for i in range(int(length * rate)):
            if start + i >= n:
                break
            env = math.exp(-i / (rate * length / 5))
            samples[start + i] += amp * env * math.sin(2 * math.pi * freq * i / rate)
    pad_from = int((offset + 8 * beat) * rate)
    for i in range(pad_from, n):
        t = i / rate
        bar_pos = ((t - offset) / beat) % 4 / 4
        samples[i] += 0.12 * (1 - bar_pos) * (math.sin(2 * math.pi * 110 * t) + 0.5 * math.sin(2 * math.pi * 165 * t))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1.0, min(1.0, s)) * 30000)) for s in samples))
    return n / rate


GLYPHS = {  # 3x5 digits for the example videos' frame counter
    "0": "111101101101111", "1": "010110010010111", "2": "111001111100111", "3": "111001111001111",
    "4": "101101111001001", "5": "111100111001111", "6": "111100111101111", "7": "111001010010010",
    "8": "111101111101111", "9": "111101111001111",
}


def example_frames(style: str, w: int, h: int, fps: int, frames: int, bpm: float, start: float):
    """Raw RGB frames for a tiny demo video drawn in code: a bar that sweeps across, a block that lands on every
    downbeat, a flash on the beat, and the frame number."""
    bg, fg, ac = {"A": ((18, 32, 64), (120, 210, 240), (240, 240, 240)),
                  "B": ((238, 234, 224), (40, 40, 40), (232, 72, 150))}[style]
    beat = 60.0 / bpm
    for f in range(frames):
        t = start + f / fps
        beats = (t - 0.0) / beat
        phase = beats % 1.0
        img = bytearray(bytes(bg) * (w * h))

        def rect(x0, y0, x1, y1, c):
            x0, x1 = max(0, int(x0)), min(w, int(x1))
            y0, y1 = max(0, int(y0)), min(h, int(y1))
            if x1 <= x0:
                return
            row = bytes(c) * (x1 - x0)
            for y in range(y0, y1):
                i = (y * w + x0) * 3
                img[i:i + len(row)] = row
        if phase < 0.12:  # the beat flash
            k = 1 - phase / 0.12
            rect(0, h - 8, w, h, tuple(int(b + (a - b) * k) for a, b in zip(ac, bg)))
        x = (f / frames) * w
        rect(x - 3, 30, x + 3, h - 30, fg)
        bar_n = int(beats // 4)
        size = 40 + 30 * (1 - min(1.0, (beats % 4) / 0.5)) if beats % 4 < 0.5 else 40
        cx, cy = w * (0.3 + 0.4 * (bar_n % 2)), h / 2
        rect(cx - size, cy - size, cx + size, cy + size, ac)
        digits = str(f).zfill(3)
        for k, d in enumerate(digits):
            for i, on in enumerate(GLYPHS[d]):
                if on == "1":
                    px, py = 16 + k * 16 + (i % 3) * 4, 16 + (i // 3) * 4
                    rect(px, py, px + 4, py + 4, fg)
        yield bytes(img)


def bmp(w: int, h: int, rgb: bytes) -> bytes:
    row = w * 3
    pad = (4 - row % 4) % 4
    data = bytearray()
    for y in range(h - 1, -1, -1):  # BMP rows go bottom-up, in BGR order
        line = bytearray(rgb[y * row:(y + 1) * row])
        line[0::3], line[2::3] = line[2::3], line[0::3]
        data += line + b"\x00" * pad
    header = struct.pack("<2sIHHI", b"BM", 54 + len(data), 0, 0, 54)
    info = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, len(data), 2835, 2835, 0, 0)
    return header + info + bytes(data)


def find_ffmpeg(given: str | None) -> str | None:
    """--ffmpeg, then the same search as the media scripts (FFMPEG, PATH, imageio-ffmpeg, node_modules)."""
    for c in (given, os.environ.get("FILM_STUDIO_FFMPEG")):
        if c and (Path(c).is_file() or shutil.which(c)):
            return str(Path(c).resolve()) if Path(c).is_file() else shutil.which(c)
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import contextlib
        import io
        import _media  # standard library only at import time
        with contextlib.redirect_stderr(io.StringIO()):  # board.py prints its own message
            return _media.find_ffmpeg(quiet=True)
    except (Exception, SystemExit):
        found = shutil.which("ffmpeg")
        return found


def make_video(ffmpeg: str, out: Path, style: str, audio: Path, start: float, length: float, bpm: float) -> bool:
    w, h, fps = 480, 270, 30
    frames = int(round(length * fps))
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "image2pipe", "-c:v", "bmp", "-framerate", str(fps),
           "-i", "-", "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(audio),
           "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "26",
           "-c:a", "aac", "-b:a", "96k", "-ar", "48000", "-shortest", str(out)]
    p = None
    try:
        # stderr to a temporary file, not a pipe: a chatty ffmpeg can never block on a full pipe
        with tempfile.TemporaryFile() as errf:
            p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=errf)
            for rgb in example_frames(style, w, h, fps, frames, bpm, start):
                p.stdin.write(bmp(w, h, rgb))
            p.stdin.close()
            code = p.wait(timeout=120)
            errf.seek(0)
            err = errf.read().decode("utf-8", "replace")
        if code != 0:
            print(f"note: ffmpeg could not make {out.name}: {err.strip()[:300]}", file=sys.stderr)
            return False
        return True
    except (OSError, subprocess.TimeoutExpired) as e:
        if p is not None and p.poll() is None:
            p.kill()  # never leave a stalled ffmpeg behind holding our output pipe
        print(f"note: ffmpeg could not make {out.name}: {e}", file=sys.stderr)
        return False


def cmd_example(a) -> int:
    dest = Path(a.dir).resolve()
    if dest.exists() and any(dest.iterdir()):
        sys.exit(f"error: {dest} is not empty; pick a new folder")
    shutil.copytree(EXAMPLE, dest, dirs_exist_ok=True)
    board_path = dest / "board.json"
    data = read_json(board_path)
    timing = data["timing"]
    bpm, offset = timing["bpm"], timing["offset"]
    (dest / "assets").mkdir(exist_ok=True)
    track = dest / "assets" / "click-120.wav"
    duration = click_track(track, bpm, 16, offset)
    timing["duration"] = round(duration, 3)
    data["brief"]["length"] = round(duration, 3)
    ffmpeg = find_ffmpeg(a.ffmpeg)
    made = []
    if ffmpeg:
        sl = data["demos"][-1]["slice"]
        for it in data["demos"][-1]["items"]:
            out = dest / "demos" / "r1" / f"{it['id']}.mp4"
            if make_video(ffmpeg, out, it["id"], track, sl["from"], sl["to"] - sl["from"], bpm):
                it["video"] = f"demos/r1/{it['id']}.mp4"
                made.append(it["video"])
        cut = dest / "cuts" / "v1.mp4"
        cut.parent.mkdir(exist_ok=True)
        if make_video(ffmpeg, cut, "B", track, 0.0, duration, bpm):
            data["cuts"] = [{"id": "v1", "label": "Animatic", "video": "cuts/v1.mp4", "round": "r1", "offset": 0,
                             "notes": "Test pattern timed to the click track"}]
            made.append("cuts/v1.mp4")
    write_json(board_path, data)
    print(f"wrote the example board to {dest}: a {duration:.1f} s click track at {bpm:g} BPM, a treatment, storyboard "
          "frames, demo posters and contact sheets, an inspiration list from the style catalogue, a decision with a "
          "figure, a cost gate (a paid voice), and sample notes: one fixed (with its "
          "ledger entry and a pending standing rule), one open with a drawing, quoted words and an attached image, "
          "one confirmed as a standing rule; and a standing rule from a spec")
    if made:
        print(f"made test videos with {ffmpeg}: {', '.join(made)}")
    else:
        print("no ffmpeg found (--ffmpeg, FFMPEG, PATH, imageio-ffmpeg or a project's node_modules), so the demos show posters and there is no "
              "cut; the Demos tab still plays the track under them")
    print(f"try: board.py serve {board_path} --open")
    return 0


# ---------------------------------------------------------------- main

def main() -> int:
    if not sys.stdout.isatty():
        try:  # agents read the output through a pipe; keep non-English titles intact
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass
    ap = argparse.ArgumentParser(description="Serve, check and read a film-studio board.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new", help="create .film-studio/<slug>/ with a starter board.json, context.md, .gitignore")
    n.add_argument("slug")
    n.add_argument("--assets", nargs="*", help="files to copy into assets/ (the music track, references, logos); big videos are hard-linked")
    n.add_argument("--root", default=".", help="the project folder (default: the current folder)")
    c = sub.add_parser("check", help="validate board.json and every path; compare with the last round")
    c.add_argument("board")
    c.add_argument("--name", help="your session name: warns when another session owns the board folder")
    s = sub.add_parser("serve", help="serve the page on 127.0.0.1 in the background")
    s.add_argument("board")
    s.add_argument("--port", type=int, default=None, help="port to try first (default: the board's last port, "
                   f"else {DEFAULT_PORT})")
    s.add_argument("--name", help="your session name: warns when another session owns the board folder")
    s.add_argument("--open", action="store_true", help="open the page in the default browser")
    s.add_argument("--foreground", action="store_true", help="run in this process until stopped")
    w = sub.add_parser("wait", help="block until the user presses I'm done, then print everything new; "
                       "--each returns on every new note or pick")
    w.add_argument("board")
    w.add_argument("--timeout", type=int, default=300, help="seconds to wait; 0 waits until something happens")
    w.add_argument("--name", help="your name on the page, such as Claude")
    w.add_argument("--each", action="store_true", help="return on every new note, pick, confirm or reopen "
                   "(reading along while the user reviews, when they ask for that)")
    r = sub.add_parser("reply", help="post a reply under a note; --status moves the note on")
    r.add_argument("board")
    r.add_argument("note", help="the note id, such as n7")
    r.add_argument("text", nargs="?", help="the reply; - or nothing reads it from stdin")
    r.add_argument("--file", help="read the reply from this file")
    r.add_argument("--status", choices=AGENT_STATUS, help="doing (working on it), answered (a question, "
                   "answered) or wontdo (not done, with the reason); a change is recorded with fix instead")
    r.add_argument("--attach", nargs="+", metavar="FILE", help="files to attach (before/after images); "
                   "[image #n] tokens are added to the text when it lacks them")
    r.add_argument("--name", help="your name on the page, such as Claude")
    fx = sub.add_parser("fix", help="record a change for one or more notes: replies under each, sets them fixed, "
                        "adds a ledger entry")
    fx.add_argument("board")
    fx.add_argument("notes", help="note ids, comma-separated, such as n7,n9")
    fx.add_argument("text", nargs="?", help="what changed and where; - or nothing reads it from stdin")
    fx.add_argument("--file", help="read the text from this file")
    fx.add_argument("--shots", help="the shots changed, comma-separated (default: the notes' shots); the "
                    "ledger records their current v, so bump v in board.json first")
    fx.add_argument("--evidence", nargs="+", metavar="FILE", help="files in the board folder that show the change")
    fx.add_argument("--rule", help="the standing rule this fix sets: it holds at once, pending until the user "
                    "confirms the note")
    fx.add_argument("--replaces", metavar="IDS", help="rules the --rule takes the place of (comma-separated, such "
                    "as R4): they stay in the ledger as replaced and no longer hold")
    fx.add_argument("--attach", nargs="+", metavar="FILE", help="files to attach to each reply (before/after)")
    fx.add_argument("--name", help="your name on the page, such as Claude")
    nt = sub.add_parser("note", help="record a note the user wrote in the chat on the board, as theirs (it threads, "
                        "gets fixed and carries rules like a board note; wait does not report it)")
    nt.add_argument("board")
    nt.add_argument("text", nargs="?", help="the user's words; - or nothing reads them from stdin")
    nt.add_argument("--file", help="read the text from this file")
    nt.add_argument("--target", help="KIND[:ID], such as shot:S04a, scene:sc2, demo:r1:A, decision:d-end, brief "
                    "(default: general, the whole film)")
    nt.add_argument("--quote", help="the words on the board the note is about")
    nt.add_argument("--rule", help="a standing rule the note sets: it holds at once, pending until the user confirms")
    nt.add_argument("--attach", nargs="+", metavar="FILE", help="files the user gave with it")
    nt.add_argument("--who", help="the reviewer's name")
    nt.add_argument("--name", help="your name on the page, such as Claude")
    ru = sub.add_parser("rule", help="add a standing rule from a spec (it holds at once), --drop or --confirm one, "
                        "or list them")
    ru.add_argument("board")
    ru.add_argument("text", nargs="?", help="the rule, such as \"The hood is a hood, not a hat\"")
    ru.add_argument("--targets", nargs="+", metavar="KIND[:ID]", help="what it watches (comma-separated or several): "
                    "shot:S01, scene:sc2, ...; default: the whole film")
    ru.add_argument("--confirmed", action="store_true", help="the user wrote or approved it in their own words")
    ru.add_argument("--drop", metavar="ID", help="remove rule ID (a note it came from stays, without a rule)")
    ru.add_argument("--confirm", metavar="ID", help="mark a spec rule or a proposal confirmed once the user agrees")
    ru.add_argument("--replace", metavar="IDS", help="the new rule takes the place of these (comma-separated, such "
                    "as R4): they stay in the ledger as replaced, no longer hold, and their targets are listed to "
                    "revise; the new rule watches the same targets unless --targets says otherwise")
    ru.add_argument("--proposal", action="store_true", help="a structure or convention you derived, not the user's "
                    "words: listed apart and warned about by check until the user confirms it (--confirm ID)")
    ru.add_argument("--name", help="your name, recorded with the rule")
    ho = sub.add_parser("handoff", help="write handoff.md, a short hand-off another agent resumes from; --owner "
                        "records which session owns the board folder")
    ho.add_argument("board")
    ho.add_argument("--out", help="where to write it (default: handoff.md in the board folder; - prints it)")
    ho.add_argument("--owner", help="the session that owns the board folder from now on (\"\" clears it)")
    lg = sub.add_parser("ledger", help="print the changes by round and the standing rules")
    lg.add_argument("board")
    lg.add_argument("--json", action="store_true", help="machine-readable output")
    rd = sub.add_parser("read", help="print the picks, the done state and the threads that need you, in film order")
    rd.add_argument("board")
    rd.add_argument("--round", help="an archived round to read instead of the current one (shows every thread)")
    rd.add_argument("--all", action="store_true", help="also the threads that wait on the user or are closed")
    rd.add_argument("--json", action="store_true", help="machine-readable output")
    ro = sub.add_parser("round", help="archive this round's feedback and start the next round")
    ro.add_argument("board")
    ro.add_argument("name", help="the new round's name, such as r2")
    b = sub.add_parser("build", help="write a standalone board.html")
    b.add_argument("board")
    b.add_argument("--mode", choices=("static",), default="static")
    b.add_argument("--out", help="output path (default: board.html next to board.json)")
    b.add_argument("--no-inline-audio", action="store_true", help="link the music instead of embedding it (the "
                   "waveform then needs the page served over http)")
    im = sub.add_parser("import", help="take in the feedback.json a static board downloaded")
    im.add_argument("board")
    im.add_argument("file", help="the downloaded feedback.json")
    t = sub.add_parser("stop", help="stop the board's server")
    t.add_argument("board")
    e = sub.add_parser("example", help="write a small example board to try the page")
    e.add_argument("dir")
    e.add_argument("--ffmpeg", help="an ffmpeg with libx264 to make test videos (default: FFMPEG, PATH, imageio-ffmpeg or a project's node_modules)")
    a = ap.parse_args()
    return {"new": cmd_new, "check": cmd_check, "serve": cmd_serve, "wait": cmd_wait, "reply": cmd_reply,
            "fix": cmd_fix, "ledger": cmd_ledger, "note": cmd_note, "rule": cmd_rule, "handoff": cmd_handoff,
            "read": cmd_read, "round": cmd_round, "build": cmd_build,
            "import": cmd_import, "stop": cmd_stop, "example": cmd_example}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
