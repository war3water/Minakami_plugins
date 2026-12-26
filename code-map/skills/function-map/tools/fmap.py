"""Build a function map: one HTML page that draws how a program's functions hand values to each other, filled with
real values recorded while the code ran (record.py records them).

usage:
  python fmap.py build <spec.py> --recording <trace.json> --code <source folder> --out <page.html>
                       [--meanings <json>] [--masked-out <json>] [--viewer <html>] [--font <woff2>] [--why]
  python fmap.py collect --out <recording.json> <run>=<trace.jsonl>[+<extra.json>] ... [--meta <json>]
  python fmap.py check <page.html> [--all] [--json]          (the same as fmap_check.py)
  python fmap.py look <page.html> --out <folder> [--pick N]  (the same as fmap_look.py)

The general machinery is fmap_lib. A spec module holds everything about one program. What it defines:

required
  drawings()            -> list of drawings: {"id", "title", "parent", "zones", "blocks", "wires", ...}.
                           The page's drawings, in the order they are stored. Build them inside this function:
                           src(), step() need the source folder, which is set before it is called.
  scene(run)            -> (scenes, card). Called once per scenario of the recording, run being an fmap_lib.Run.
                           scenes: {drawing id: {"moments": [...], "frames": [{"blocks": {...}, "wires": {...}}]}};
                           card: the run as the page introduces it: {"id": run.key, "label": its name, "small": what was set
                           up differently for it, "outcome": what came of it, in one line, "ok": False when it ended
                           badly, "cols": one text for each of meta()'s "columns", for the table that compares the runs}.
                           Optional: "look", the id of the block in the main drawing where the outcome was decided;
                           "way", the id of the way of working it belongs to (WAYS); "source", required for a run without
                           a recording: one sentence on what its values are, shown in every panel of that run.
                           Set run.srcs before storing values (run.P, run.W, run.val): {source name: {"text": set,
                           "num": {field: number}}}, the places a value's parts may come from, in matching order.
                           Bind a block to its recorded call with run.bind(blocks, block_id=record); the library
                           then fills its parameters, return, steps that ran and lines.
  meta(recording)       -> the page's "meta" dict (title, texts, masks explained, columns, ...). Its "title" is
                           also the page's <title>. recording is the masked recording.

optional settings
  ROOT                  the drawing the page opens on (default: the first drawing without a parent)
  ORIGINS, WAYS         the page's "origins" and "ways" (default {} and [])
  BASE                  {copy drawing id: the drawing it copies}: where() and use() entries of the original
                        count for the copy
  CODE_PREFIX           how the page names the source folder in paths (default "<folder name>/")
  PATHS                 {module: its path in the repository}, when the modules are read from a flat folder
  REPO_ROOT             the folder above it, for links (default: the parent of --code, URL-quoted);
                        read it in meta() as fmap_lib.REPO_ROOT
  MASK_PATTERNS         [(regex, replacement)] run over the raw recording after the path masks
  ENV_FUNCTIONS         functions whose line records hold a machine's environment, one variable at a time
  ENV_KEEP              prefixes of the variable names that are the program's own and stay readable
  ENV_PAIRS             the (name, value) locals of those functions (default (("k", "v"), ("key", "value")))
  ID_PATTERN            a regex: a string that fully matches it is one of the program's ids, never marked as
                        from a source
  HIDDEN_NAMES          arguments and locals never shown as values (a handle passed to every function)
  READ_LONG             a text at least this long is split into its parts (default 300)
  DEFAULT_VIA           how a wire without a via_table() entry carries its value

optional hooks, called in this order
  masks(recording)      -> [(machine path, "‹word›")]; the raw recording. The user's home and temporary
                           folder are masked by the library.
  meanings(d)           -> d. The meanings file as loaded ({"fields", "params", "ids", "terms"}).
  clean_value(v)        -> the value the page shows for a recorded dict, or None to leave it to the library.
                           The page lists each kind of object shown in another form, with one example.
  via_table()           -> {wire id or (drawing id, wire id): fmap_lib.via(...)}. Called after the steps are
                           anchored; at() may be used from here on.
  where()               -> {(drawing id, block id, port name): (where the value lives, at(...) or None)}
  use()                 -> {(drawing id, block id, port name or "returns"): what the value is for}
  after_fill(run, scenes) -> scenes, after the library filled the bound blocks of one scenario.
"""
import argparse
import importlib.util
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import fmap_lib  # noqa: E402

FONT = HERE / "vendor" / "jetbrains-mono-latin.woff2"
VIEWER = HERE / "viewer.html"


def load_spec(path):
    path = Path(path).resolve()
    sys.path.insert(0, str(path.parent))
    found = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(found)
    sys.modules[path.stem] = module
    found.loader.exec_module(module)
    return module


def build(args):
    if not args.code_at:
        fmap_lib.configure(args.code)
        spec = load_spec(args.spec)
        fmap_lib.build(spec, args.recording, args.viewer, args.font, args.out, args.meanings, args.masked_out, args.why)
        return
    import tempfile
    with tempfile.TemporaryDirectory(prefix="fmap-code-") as tmp:   # removed when the build ends
        fmap_lib.configure(fmap_lib.code_at(args.code, args.code_at, tmp), shown_as=Path(args.code).resolve())
        spec = load_spec(args.spec)
        fmap_lib.build(spec, args.recording, args.viewer, args.font, args.out, args.meanings, args.masked_out, args.why)


def check(args):
    import fmap_check
    raise SystemExit(fmap_check.main(args.rest))


def look(args):
    import fmap_look
    raise SystemExit(fmap_look.main(args.rest))


def collect(args):
    """One recording from the trace files record.py wrote: one run per <name>=<trace.jsonl>, with an optional JSON
    object of what else the spec needs for that run (what a stand-in saw, files before and after) merged in."""
    import datetime
    import json
    import platform
    runs = []
    for item in args.runs:
        name, _, files = item.partition("=")
        if not name or not files:
            raise SystemExit(f"not <run>=<trace.jsonl>[+<extra.json>]: {item}")
        trace_file, _, extra_file = files.partition("+")
        lines = [json.loads(x) for x in Path(trace_file).read_text(encoding="utf-8").splitlines() if x.strip()]
        run = {"key": name, "trace": lines}
        if extra_file:
            run.update(json.loads(Path(extra_file).read_text(encoding="utf-8")))
        runs.append(run)
    out = {"captured": datetime.date.today().isoformat(), "python": platform.python_version(), "scenarios": runs}
    if args.meta:
        out.update(json.loads(Path(args.meta).read_text(encoding="utf-8")))
    if args.code:
        out["code"] = fmap_lib.fingerprint(args.code)
        if not out["code"]["files"]:
            raise SystemExit(f"--code {args.code}: no .py files there; give the folder the build reads the modules from")
        began = min((t["began"] for r in runs for t in r["trace"] if isinstance(t.get("began"), (int, float))), default=None)
        newer = [p.name for p in Path(args.code).glob("*.py") if began is not None and p.stat().st_mtime > began]
        if newer:
            print(f"note: {', '.join(sorted(newer)[:6])} changed after the runs began; if the code differs from what ran, record again")
    Path(args.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"wrote {args.out}: {len(runs)} runs, {sum(len(r['trace']) for r in runs)} records")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="fmap.py", description="Build a function map page from a spec and a recording.")
    commands = parser.add_subparsers(dest="command", required=True)
    b = commands.add_parser("build", help="build the page")
    b.add_argument("spec", help="the spec module (a .py file) of the program")
    b.add_argument("--recording", required=True, help="the recording (JSON)")
    b.add_argument("--code", required=True, help="the folder the program's modules are read from, by AST only")
    b.add_argument("--out", required=True, help="the page to write")
    b.add_argument("--meanings", help="meanings of fields, parameters, ids and words (JSON)")
    b.add_argument("--masked-out", help="where to write the recording as masked")
    b.add_argument("--viewer", default=str(VIEWER), help="the page template (default: viewer.html beside this file)")
    b.add_argument("--font", default=str(FONT), help="the font embedded in the page (default: vendor/jetbrains-mono-latin.woff2)")
    b.add_argument("--code-at", help="read the code as it was at this git commit (the one the recording ran), not as it is now")
    b.add_argument("--why", action="store_true", help="explain each step whose recorded run differs from what was written")
    b.set_defaults(run=build)
    g = commands.add_parser("collect", help="gather the trace files of several runs into one recording")
    g.add_argument("runs", nargs="+", help="<run>=<trace.jsonl>[+<extra.json>], one per run, in the order the page shows them")
    g.add_argument("--out", required=True, help="the recording to write")
    g.add_argument("--meta", help="a JSON object merged into the recording's top level")
    g.add_argument("--code", help="the program's code folder: the recording keeps what it held (file hashes, git commit), "
                                  "so a build from code that has changed since stops instead of pairing lines with the wrong code")
    g.set_defaults(run=collect)
    c = commands.add_parser("check", help="list what a reader would have to guess (fmap_check.py)", add_help=False)
    c.add_argument("rest", nargs=argparse.REMAINDER)
    c.set_defaults(run=check)
    k = commands.add_parser("look", help="measure the layout in a browser and take pictures (fmap_look.py)", add_help=False)
    k.add_argument("rest", nargs=argparse.REMAINDER)
    k.set_defaults(run=look)
    args = parser.parse_args(argv)
    args.run(args)


if __name__ == "__main__":
    main()
