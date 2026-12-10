# The spec, the recording and the build

The page is built by `tools/fmap.py` from three things you make for this project, all kept outside the repository:

1. **A recording**: what the code did in each run, made with `tools/record.py`.
2. **A spec**: one Python module that says what to draw and which recorded value goes where. It is the place for every judgment `references/method.md` asks of you.
3. **Meanings** (optional, JSON): what fields, parameters, ids and words mean, written from the code.

The exact contract of the spec (every name it must or may define, and the order hooks are called in) is the docstring at the top of `tools/fmap.py`; read it before writing one. This file says how the parts fit.

## Recording

`record.py` is imported by the process being recorded, before the code you want to see runs, and installs itself: `import record; record.install()`. Where you cannot change how the program starts, a small wrapper script in your work folder does the import and then calls the program's entry point, so the repository stays untouched. Its docstring lists the environment variables: which functions to record (`FMAP_FUNCTIONS`), where to write (`FMAP_TRACE`), how each record is labelled (`FMAP_PHASE`, `FMAP_RUN`, `FMAP_RUN_VAR`), which environment variables stay readable (`FMAP_KEEP_ENV`), and objects written as a handle rather than their insides (`FMAP_HANDLES`). Environment variables are inherited, so a child process the program starts is recorded too when it runs through the same wrapper or imports the recorder.

Record each run into its own trace file, then gather them:

```text
python <skill folder>/tools/fmap.py collect --out recording.json <run>=<trace.jsonl>[+<extra.json>] ...
```

`<extra.json>` is anything else your spec needs about that run: what a stand-in was told and did, files before and after, what was sent out. The runs appear on the page in the order given.

## The spec

- **`drawings()`** returns the drawings. A drawing has `zones` (columns, each with lanes of block ids, an `origin` that colours it, a title and a note), `blocks` and `wires`. A block has a title, `what` it is for, when it `runs`, the `code` it is, its source (`src(...)`), its steps (`does`, each made with `step(sentence, function, text on the line)`, so it is anchored to that line), `starts` when something other than an arrow of the drawing starts it (`{"kind": "timer" | "request" | "command" | "call" | "event", "by": what starts it, "short": the few words shown on the block, "at": at(...) the line that schedules or routes it}`; a run's block may add `started`, what started it in that run), and `inside` when it has a drawing of its own. A wire has `from`, `to`, a `label` (the value that travels) and `what` it is. A drawing with a `parent` opens from that block.
- **`scene(run)`** is called once per run and fills the drawings with that run's values: for each block its state, a one-line `fact`, and the values it took in and gave out (`run.P(name, type, value, ...)`); for each wire its value (`run.W(value, size)`) or why nothing came (`run.OFF(why)`). `run.bind(blocks, block_id=recorded_call)` ties a block to the recorded call it stands for; the library then fills the real signature, the parameters, the return value and who received it, the steps that ran, and the line-by-line values.
- **`via_table()`** says for each wire how its value travels and names the sending and taking lines (`via(how, word, carrier, at(...), at(...), note)`), **`where()`** where each value a block reads or leaves behind lives and the line that does it, **`use()`** what a value is for. `at(function, text on the line)` finds a line by its text, so the spec keeps working when line numbers move.
- **`meta(recording)`** holds the page's own words: its title and subject, how to read it, how the values were obtained, and what each placeholder stands for (`masks`).
- **`ORIGINS`** names where values can come from (inputs, configuration, another program), with the sentence the legend shows for each; **`WAYS`** lists configurations the page switches between, when there is more than one.

The build prints what does not fit: a step whose line was not found, a step that the recording says ran but the spec says not (or the reverse). Each is either a wrong sentence or a wrong line, and is fixed before the page goes on.

**Code paths and links.** The page names each file by its path in the repository, and the reader sets the repository's folder once in the page (kept in their browser, never in the file), so no private path is stored and nothing needs copying. When the modules are read from a flat folder of their own, give `PATHS = {module: "its/path/in/the/repository.py"}`. `meta` may name the repository (`repoName`) for the reader's question; leave `repoRoot` empty unless the folder holds nothing private.

## Build, check, look

```text
python <skill folder>/tools/fmap.py build <spec.py> --recording <recording.json> --code <source folder> --out <page.html> [--meanings <json>] [--masked-out <json>]
python <skill folder>/tools/fmap_check.py <page.html>
python <skill folder>/tools/fmap_look.py <page.html> --out <folder>
```

`--code` is the folder the program's modules are read from, by their syntax only; nothing in it is run or written. `--masked-out` keeps the recording as masked, which is the only form of it to keep: a raw recording holds machine paths and environment values, so it is deleted once the masked one exists. A spec, a masked recording and the meanings rebuild the same page byte for byte, so a page can be rebuilt after the viewer improves without recording again.
