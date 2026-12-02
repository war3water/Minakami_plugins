# Media helper scripts

Python 3.8+ with numpy (`python -m pip install numpy`); Pillow is optional everywhere except `drawn.py`, which needs it. All of them need an
ffmpeg. They look for one in this order:

- the `--ffmpeg` flag;
- the `FFMPEG` env var;
- PATH;
- the `imageio_ffmpeg` package;
- a project's `node_modules` (`ffmpeg-static`, `@remotion/compositor-*`), found upward from the current
  folder or the input file.

Remotion's bundled ffmpeg is enough. It has no lavfi colour sources, `drawtext`, `pad` or `fps` filters, so
the scripts draw and pipe frames themselves.

Some scripts need a headless browser: `animatic.py` uses one for SVG frames and cards, and `render_live.py`
needs one. They find it with `_media.find_browser()`:

- Playwright for Python when it can be imported, driving the installed Edge or Chrome, or its own
  Chromium;
- otherwise Edge, Chrome or Chromium on PATH or in the usual install folders (or `FILM_BROWSER=<path>`), run
  as `--headless --screenshot`.

`FILM_NO_BROWSER=1` hides every browser, to test the fallbacks.

Every script prints a readable report, and most take `--json <path>` for machine output. Run any of them
with `-h` for the full usage. Video output is always H.264 `yuv420p`, limited range, BT.709 (tagged in the
stream), with AAC audio.

| Script | What it does | Needs | Example |
|---|---|---|---|
| `analyze_audio.py` | Music track → board `timing` object: BPM, first downbeat (`offset`), sections named by character with energy 1–3, and hits. Also an `analysis` block (confidence, per-bar table, half/double tempo). Low confidence (rubato, no beat) → `source: "free"`. | numpy | `python analyze_audio.py assets/track.mp3 --out timing.json` |
| `beatcheck.py` | Rendered video → visual hits (sharp frame-change peaks) checked against the beat grid. Reports the % on beat, and each off-beat hit with its time, bar.beat and frames early/late. A reference for the timing the film chose; with `--min` it also gives PASS/FAIL and exits 1 below it. Says which timing it used (`--timing board.json` takes the board's `timing`, the one source) and warns when a separate timing file disagrees with the board.json beside it. | numpy | `python beatcheck.py demos/r1/A.mp4 --timing board.json --start-bar 7` |
| `sheet.py` | Contact sheet of evenly spaced frames (`--count N` or `--every N`). Labels show timecode, frame and bar.beat. | numpy (Pillow optional) | `python sheet.py demos/r1/A.mp4 demos/r1/A_sheet.jpg --count 24 --labels --timing board.json --start-bar 7` |
| `animatic.py` | Storyboard → animatic MP4. Each shot's frame is held for exactly its frame span, over `timing.audio`. SVG frames and shots without a frame (cards with id, time, picture, text, motion) go through the browser; without one, they become plain cards. `--burn` adds the shot id, timecode, frame, bar.beat and a progress line. `--add` appends the cut to `board.json`. The script checks that every cut lands on its frame. | numpy; a browser for SVG and cards | `python animatic.py board.json --add` |
| `render_live.py` | Live demo page (`assets/live/film-live.js`) → MP4, frame by frame through `window.__film`, with the audio slice. `--params` bakes in knob values (a saved tweak works as it is). `--from/--to/--scale` give quick drafts. Prints seconds per frame and a full-film estimate. `--stills NAME=FRAME,...` writes pictures instead (storyboard frames from the page). | Playwright + Edge/Chrome/Chromium | `python render_live.py demos/r1/A/index.html --out demos/r1/A.mp4 --audio demos/r1/slice.wav` |
| `textcheck.py` | Live page → every word checked on every frame: contrast against the worst 10% of the picture behind it, how busy that picture is, size, title-safe area, and with `--platform` the app's own UI. Canvas text reports itself through `FilmLive.text` (film-kit.js's `K.text` does it). `--out` writes a picture of each problem. Exits 1 when some text fails. | Playwright + a browser, numpy | `python textcheck.py demos/r1/A/index.html --out demos/r1/A_textcheck` |
| `sound.py` | Draft sound design for reviews. `sfx`: a synthesized SFX library (whoosh, swish, hit, boom, riser, reverse swell, tick, click, pop, shimmer, glitch; 48 kHz), with `index.json` giving each file's peak (the moment that sits on the cue). `cues`: proposes `sound.json` from the board (impacts on the music's hits, risers into louder sections, pops on shot hits, whooshes on named transitions, a few ticks on type-ons), level-matched to the music, each with a note saying why. `mix`: puts every cue's peak on its time to the sample, ducks the music under the voice, and normalizes to `--target` LUFS under a `--tp` true-peak ceiling (`--stems`). `loudness`: BS.1770-4 integrated loudness, loudness range and true peak. `bed`: a procedural draft music bed plus its board timing. `mux`: puts a mix under a video. Everything synthesized is a draft. | numpy | `python sound.py cues board.json --out sound/sound.json` |
| `drawn.py` | Drawn, frame-by-frame animation from sprite sheets, folders of drawings or exported keys. `slice`: cells keyed by a flood fill from each cell's border (tolerance around a smooth background model, so white inside the figure stays; flat, grey, vignetted and half-keyed backgrounds), stray pieces dropped and listed (`--keep largest\|all\|min-area`), ONE scale and ONE anchor for the sequence (`--height`, `--anchor`), `cells.json`. `audit`: contact sheet with the anchor line and an onion-skin row; flags split into certain (empty, cut off, size drift) and look (height or foot pops, background left, parts, style, duplicates, dropped pieces), plus what only eyes can check. `time`: exposure sheet on ones/twos/threes with holds, loops and locks (`5@beat:9.3`, `bar:`, `hit:`, `t:`) that land a drawing on its exact frame. `preview`: the exposure over a colour, plate or video frame with the music → MP4. | numpy + Pillow (both required); scipy optional; ffmpeg for `preview` | `python drawn.py slice sheets/walk.png --grid 4x2 --height 600 --out cells/walk` |
| `analyze_reference.py` | Reference film → shots (adaptive cut detection, minimum shot length), a thumbnail, palette and motion per shot, and an overall palette. With music: tempo, and whether each cut is within 2 frames of a beat. Also a contact sheet. Writes `reference.json` in the board's `analysis` shape. Study only; never copy. | numpy | `python analyze_reference.py assets/ref.mp4 --out reference` |
| `voice.py` | Script → draft voiceover with the machine's offline voices (Windows SAPI, macOS `say`, espeak-ng, piper). Measures every line and writes `vo.wav` and `vo.json` (`{"vo": [{from, to, text}]}` for `timing.vo`). `--recording` times the same script from a real recording instead. `--list-voices` lists the voices. | numpy; a speech engine | `python voice.py vo_script.txt --out vo --start 2` |
| `_media.py` | Shared helpers: ffmpeg/ffprobe discovery, probing, audio and video decoding through pipes, seconds ↔ frames ↔ bar.beat (bars count from 1: `Grid(timing).bar_time(bar, beat=1)`, `.bars(t0, t1)`), H.264 output arguments, BMP frame piping, a 5x7 pixel font, and the headless browser (`find_browser`, `Browser`, `rasterize`). | numpy for decoding | `import _media as M` |

Notes

- Times are seconds from the start of the film. A demo or a cut that starts later in the film takes
  `--start <seconds>` or `--start-bar <bar>` so its frames map to the right beats.
- `analyze_audio.py --out` writes the timing object itself. Copy it into `board.json` as `"timing"` and set
  `"audio"` to the track's path relative to `board.json`. The board ignores `analysis`.
- The offset is the attack of the first downbeat as decoded by ffmpeg. Listen once to bar 1 and to the first
  hit. If the grid sits on the backbeat, rerun with `--bpm-hint` (or edit `offset` by one beat).
- `beatcheck.py` reads `--timing` from `timing.json` or `board.json`. `--eighths 33-40` lets half-beats count in
  bars 33–40 (`57.9s-72.4s` takes seconds).
- `animatic.py` places shot `[from, to)` on frames `round(from × fps)` to `round(to × fps) − 1`. Time no shot
  covers is black.
  - Without `--out`, it writes `cuts/animatic.mp4`. With `--add`, it writes `cuts/animatic_<id>.mp4` so
    that a cut's file never changes in place.
  - On the 33-shot DFS board (116 s, 1080p) it took about 50 s, and 90 s with `--burn`.
- `render_live.py` serves the page from a private local server (CORS open, like the board's `demos/`). It
  serves the board folder above the page, or `--root`.
- `voice.py` is a draft voice for timing. Replace it before the film ships (`references/voiceover.md`).
- `sound.py` makes draft sound for timing and review; `references/sound.md` says what to license or record for the final film. It reads and writes WAV itself (stereo, the file's own rate), because `_media.decode_audio` decodes mono at 22.05 kHz for analysis.
