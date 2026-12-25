# Data contract

The JSON object the viewer (`templates/viewer.html`) reads from its `code-map-data` script block. Build exactly this shape in runbook Step 3; the integrity checks at the end are what Step 4 runs.

All paths are relative to the repository root with forward slashes. Lines are 1-based. Every `id` follows the stable-ID scheme in `extraction.md` §7. Every type object is `{ "type", "desc", "inferred" }` with a boolean `inferred`.

## Top level

| Field | Type | Meaning |
|---|---|---|
| `meta` | object | repository identity, editor scheme, scope summary (below) |
| `overview` | string | short architecture summary of the scope: what the subsystems are for and how they work together |
| `subsystems` | array | layer 1 nodes |
| `modules` | array | layer 2 nodes |
| `moduleEdges` | array | layer 2 import edges |
| `pipeline` | object | layer 3: `entry` (a function id), `stages` in the order a run reaches them, and `requires`: what the entry point needs before it can start, beyond installing the project, as short strings naming the thing, how to provide it and what happens without it (`extraction.md` §2). Leave it out when there is nothing |
| `functions` | array | layer 4 nodes; call edges live inside each function's `calls` |

### `meta`

| Field | Type | Meaning |
|---|---|---|
| `repo` | string | display name, usually the root directory name |
| `repoRoot` | string | absolute path with forward slashes; used only to build editor links |
| `project` | string | project name for editor schemes that need one (JetBrains) |
| `editorScheme` | string | template with `{abs_path}`, `{rel_path}`, `{line}`, `{col}`, `{project}` placeholders |
| `generated` | string | ISO date |
| `lang` | string | language of the explanatory text |
| `scope` | object | `focus` (string or null), `entry` (function id), `kept` (one sentence), `cut` (names of everything left out of the map) |

### Subsystem

`id`, `name`, `summary` (1 to 2 sentences), `modules` (array of module ids).

### Module

`id`, `name`, `path`, `line` (1), `purpose` (one sentence), `subsystem` (subsystem id), `functions` (array: function ids for the functions of layer 4, plain `name@line` strings for every other function and class of the file, a method as `Class.method@line`; the viewer's search finds them all), `flags` (array).

### Module edge

`from`, `to` (module ids), `kind` (`import`, `include`, `use`, or `dynamic`), `confidence` (`seen` or `inferred`), `evidence` (`path:line`).

### Stage

`id`, `name`, `purpose` (1 to 2 sentences), `path`, `line`, `from` (array, below), `input` and `output` (type objects), `functions` (array of function ids), `flags` (array, usually empty).

`from` holds one `{ "stage": stage id, "confidence", "evidence": "path:line" }` for each stage whose output this stage takes, with the line that hands it over; the viewer first draws the main route, leaving out an arrow whose start already leads to its end through the others, and draws them all on request. Several stages may take the same output (a branch) and one stage may take several (a join). It is `[]` where the stage starts from the program's own input.

### Function

| Field | Type | Meaning |
|---|---|---|
| `id`, `name`, `path`, `line`, `endLine` | | identity and location |
| `module` | string | module id |
| `signature` | string | verbatim from the source, one line |
| `purpose` | string | one sentence |
| `inputs` | array | type objects with an extra `name` |
| `outputs` | array | type objects |
| `calls` | array | `{ "to": function id, "confidence", "evidence": "path:line" }` |
| `fanIn`, `length` | number | as defined in `extraction.md` §5 |
| `flags` | array | subset of `no-doc`, `untyped`, `high-fan-in`, `long`, `todo`, `no-callers`, `other-process` |
| `runsIn` | string | only with `other-process`: where the function runs, and how a debugger reaches it (the switch that keeps it in one process, or how to attach), or that nothing does |
| `stage` | string or null | stage id when this is a stage's own function |

## Canonical example

One subsystem, two modules, one import edge, two stages, two functions. Every real map is this shape, larger.

```json
{
  "meta": {
    "repo": "imgpipe",
    "repoRoot": "/home/dev/imgpipe",
    "project": "imgpipe",
    "editorScheme": "vscode://file/{abs_path}:{line}:{col}",
    "generated": "2026-09-02",
    "lang": "English",
    "scope": { "focus": null, "entry": "fn:imgpipe/cli.py#main", "kept": "The CLI pipeline from an image folder to decoded arrays.", "cut": ["tests/", "scripts/bench.py"] }
  },
  "overview": "imgpipe is a command-line image loader. The CLI parses arguments and loads a folder of images into arrays. Loading is a module of its own, so another image source can be added without touching the CLI.",
  "subsystems": [
    { "id": "sub:imgpipe", "name": "imgpipe", "summary": "The package: CLI and loading.", "modules": ["mod:imgpipe/cli.py", "mod:imgpipe/load.py"] }
  ],
  "modules": [
    { "id": "mod:imgpipe/cli.py", "name": "cli", "path": "imgpipe/cli.py", "line": 1, "purpose": "Argument parsing and the top-level run loop.", "subsystem": "sub:imgpipe", "functions": ["fn:imgpipe/cli.py#main"], "flags": [] },
    { "id": "mod:imgpipe/load.py", "name": "load", "path": "imgpipe/load.py", "line": 1, "purpose": "Reads image files into float arrays.", "subsystem": "sub:imgpipe", "functions": ["fn:imgpipe/load.py#load_folder", "_decode@34", "LoadError@52"], "flags": ["no-doc"] }
  ],
  "moduleEdges": [
    { "from": "mod:imgpipe/cli.py", "to": "mod:imgpipe/load.py", "kind": "import", "confidence": "seen", "evidence": "imgpipe/cli.py:3" }
  ],
  "pipeline": {
    "entry": "fn:imgpipe/cli.py#main",
    "stages": [
      { "id": "stage:01-main", "name": "Parse arguments", "purpose": "Turns argv into a Config.", "path": "imgpipe/cli.py", "line": 12, "from": [],
        "input": { "type": "list[str]", "desc": "argv", "inferred": false },
        "output": { "type": "Config", "desc": "validated input folder and options", "inferred": false },
        "functions": ["fn:imgpipe/cli.py#main"], "flags": [] },
      { "id": "stage:02-load_folder", "name": "Load images", "purpose": "Reads every image under the input folder into memory.", "path": "imgpipe/load.py", "line": 8,
        "from": [ { "stage": "stage:01-main", "confidence": "seen", "evidence": "imgpipe/cli.py:22" } ],
        "input": { "type": "Config", "desc": "input folder path", "inferred": false },
        "output": { "type": "list[ndarray]", "desc": "HxWx3 float32 images", "inferred": true },
        "functions": ["fn:imgpipe/load.py#load_folder"], "flags": [] }
    ]
  },
  "functions": [
    { "id": "fn:imgpipe/cli.py#main", "name": "main", "path": "imgpipe/cli.py", "line": 12, "endLine": 40, "module": "mod:imgpipe/cli.py",
      "signature": "def main(argv: list[str] | None = None) -> int",
      "purpose": "Parses arguments, then loads the images.",
      "inputs": [ { "name": "argv", "type": "list[str] | None", "desc": "command line, defaults to sys.argv", "inferred": false } ],
      "outputs": [ { "type": "int", "desc": "process exit code", "inferred": false } ],
      "calls": [ { "to": "fn:imgpipe/load.py#load_folder", "confidence": "seen", "evidence": "imgpipe/cli.py:22" } ],
      "fanIn": 0, "length": 29, "flags": [], "stage": "stage:01-main" },
    { "id": "fn:imgpipe/load.py#load_folder", "name": "load_folder", "path": "imgpipe/load.py", "line": 8, "endLine": 31, "module": "mod:imgpipe/load.py",
      "signature": "def load_folder(folder)",
      "purpose": "Lists image files in a folder and decodes each into a float32 array.",
      "inputs": [ { "name": "folder", "type": "str | Path", "desc": "directory of images", "inferred": true } ],
      "outputs": [ { "type": "list[ndarray]", "desc": "decoded images", "inferred": true } ],
      "calls": [],
      "fanIn": 1, "length": 24, "flags": ["no-doc", "untyped"], "stage": "stage:02-load_folder" }
  ]
}
```

## Integrity checks (runbook Step 4)

`tools/map_render.py` and `tools/map_check.py` make these checks. Without Python 3, make them by reading.

1. The JSON parses, the HTML file contains exactly one `code-map-data` script block whose content is that JSON, and no `__CODE_MAP_…__` placeholder is left.
2. Every id is used once, and every id referenced anywhere (`subsystem`, `modules`, `functions` when not a plain `name@line` string, `from`, `to`, `calls[].to`, `pipeline.entry`, `stages[].from[].stage`, `stages[].functions`, `stage`) exists as a node of that kind. A module's `subsystem` is the one that lists it, and `meta.scope.entry` is `pipeline.entry`.
3. Every field in the tables above is there and of its type; only `focus`, `project`, `requires`, `runsIn` and `stage` may be empty or left out, as their rows say. Every edge has `evidence` in `path:line` form.
4. Every edge has `confidence` equal to `seen` or `inferred`; every type object has a boolean `inferred`.
5. `meta.scope.cut` names everything left out of the map, so nothing disappears silently: every code file of the repository is a module of the map, or is named there by its path, its file name, a pattern or a folder above it (`tests/`).
6. Every function flagged `other-process` has a `runsIn`, and no other function has one.
7. The numbers agree: `length` with `line` and `endLine`; `fanIn` is no lower than the number of functions on the map that call it, and is 0 where `no-callers` is flagged.
8. Only `meta.repoRoot` holds the repository's absolute path.
9. Against the source: every path and line cited exists; a function's name and signature are at its line; the line given as evidence of a `seen` edge names the module or the function it leads to.
