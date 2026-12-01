# Live demos

Read this when you build a style demo that is drawn by code (canvas, SVG, DOM or WebGL). A live demo is
the same demo as a page the board plays in sync with the slice audio, with a few knobs under it. The user
turns a knob, sees the change at once, and saves the setting or sends a note "with these settings". That
is "this, but more like that" without words. The MP4 on the demo card is rendered from the same page,
so the live demo and the video always agree.

Generated images and video, and offline 3D renders, stay video-only. A page that composites generated
stills, or runs three.js, can still be live.

## Make one

1. Copy `assets/live/template/` to `demos/<round>/<letter>/` and copy `assets/live/film-live.js` and
   `assets/live/film-kit.js` (the finishing helpers: easing, type with reveals and plates, grain, paper,
   halftone, captions; `finish.md`) next to its `index.html`. To use the skill's fonts, copy
   `assets/fonts/*.woff2` into `fonts/` beside it. They are IBM Plex subsets: check the glyphs your copy
   needs (arrows such as → are missing) and draw the missing ones as shapes, or use a face that has them.
2. Set the slice in `FilmLive({...})`:
   - `width`, `height` and `fps` from `brief.format`;
   - `duration`, the slice length in seconds;
   - the template's `TIMING` block (tempo, first beat, the hit times) from the brief's frame table.

   Times inside the page are slice seconds: 0 is the slice's first frame.
3. Write `setup(stage)`. It builds the canvas or the DOM inside the stage and loads every font, image and
   model, and it resolves when all of them are ready. The runtime then waits for `document.fonts` before
   the first frame.
4. Write `render(t, p)`. It draws the frame at slice time `t` from `t` and the knob values `p` alone.
   `t` is already on the frame grid (frame / fps).
5. Declare 3–6 `params` (see below), with the defaults set to your best version.
6. Open `index.html` on its own: a double click works, and `board.py serve` also works. Without a board
   around it, the runtime shows its own play/scrub bar and the knobs:
   - space plays and pauses;
   - the arrow keys step one frame, and shift+arrow steps one second;
   - "copy JSON" copies the knob values for `--params`;
   - give `audio: "slice.wav"` in the config to hear the slice while you build (only on its own; the board
     plays the audio itself).
7. Render the card's video from the page and check it like any demo (`demos.md`):

   ```bash
   python scripts/render_live.py demos/r1/A/index.html --out demos/r1/A.mp4 --audio demos/r1/slice.wav
   python scripts/sheet.py demos/r1/A.mp4 demos/r1/A_sheet.jpg --labels --timing board.json --start 10.8
   python scripts/beatcheck.py demos/r1/A.mp4 --timing board.json --start 10.8
   ```

   `--scale 0.5` with `--from F --to F` gives a quick draft of a few frames. `render_live.py` prints the
   seconds per frame and the full-film estimate for the card's `cost`. On the test machine the template took
   about 0.10 s per 1080p frame, and 0.045 s at half scale.
8. Add the page to the demo item in `board.json`:
   `"live": "demos/r1/A/index.html", "params": [...]`. The board's `params` win over the page's defaults
   when both exist, so keep them identical unless you mean to change the defaults on the board only.

## The page contract

```js
FilmLive({
  width: 1920, height: 1080, fps: 30, duration: 10.8,   // the slice
  background: '#000',                                    // letterbox colour (optional)
  params: [ /* same shape as board.json params */ ],
  setup: async function (stage) { /* build, load; resolve when ready */ },
  render: function (t, p) { /* draw slice time t with params p */ },
  still: function () { /* optional: return a PNG data URL of the current frame */ },
  audio: 'slice.wav'                                     // optional: builder mode only
});
```

- The stage (`#stage`, or one the runtime creates) has the fixed logical size. The runtime scales it to fit
  any window, letterboxed, so draw in logical pixels and never read `innerWidth`.
- On the board, the page runs in a sandboxed iframe and receives time and knob values by message. Under
  `render_live.py` it is driven through `window.__film` with no controls shown. On its own, it runs its own
  clock. You write the same `render` for all three.
- Canvas text is invisible to the page. Draw words with `K.text` from `film-kit.js`, or report each block
  with `FilmLive.text({x, y, w, h, text, color, size})` in the frame that draws it, so `textcheck.py` can
  check it. DOM text is found on its own. Text set in two colours (a figure in the accent inside a line) is
  reported as one part per colour, so each is checked against what is behind it.
- The board asks for a still of the current frame when the user draws on a note. The runtime composites
  the stage's canvases and SVGs. Text drawn as HTML outside them is not in the still; draw text into the
  canvas or SVG, or give `still()`. For WebGL, create the context with `preserveDrawingBuffer: true`.

## Knobs (params)

Give the user 3–6 knobs that change the look in ways they care about and can name. Every position of
every knob must still look finished: the user is choosing between good versions, not repairing a broken
one.

| Type | Shape | Good uses |
|---|---|---|
| `color` | `{"id": "accent", "label": "Accent", "type": "color", "value": "#e4572e"}` | the accent, the paper or ground colour, the ink |
| `range` | `{"id": "density", "label": "Density", "type": "range", "min": 4, "max": 24, "step": 1, "value": 12}` | density, line weight, texture amount, energy of secondary motion, camera distance |
| `select` | `{"id": "face", "label": "Type", "type": "select", "options": ["Condensed", "Serif"], "value": "Condensed"}` | type family, layout variant, light or dark mood |
| `toggle` | `{"id": "grain", "label": "Grain", "type": "toggle", "value": true}` | an optional layer: grain, grid, outline, glow |

- Label the knobs in the board's language (`lang`), in words the user would use: "Accent", "Grain",
  "Pace of the drift". Do not use "alpha", "k", "seed" or "noiseScale2".
- Knobs never move the timing. Hits stay on their frames at every setting; a pace knob changes
  secondary motion (drift, boil, stagger spread), not when things land.
- No debug values, no random seeds (unless it is a deliberate "variation" knob with 3–4 picked values as a
  `select`), and no knob whose effect you cannot see at a glance.
- Ranges stay inside the good zone: when 0.2 looks broken, the minimum is 0.4.
- Defaults are your recommendation. A user who changes nothing has seen your best version.

**When the user turns them.** `board.py read` prints saved settings (`picks.tweaks`) and notes sent with
settings as differences from the defaults. Bake the values into the next round: either make them the
new defaults in the page and the board, or render the user's version with
`render_live.py ... --params '{"accent": "#0a84ff"}'` (a saved tweak object works as it is). Say which
values you used in the reply.

## Determinism rules

The board seeks anywhere, at any time, in any order, and the MP4 must match what the user tweaked live.
So every frame is a pure function of `(t, params)`:

- **No clocks.** Never use `Date`, `performance.now()` or a `requestAnimationFrame` loop of your own for
  animation. Time comes only from `t`.
- **No unseeded randomness.** Use a seeded generator (the template's `rng(seed)`). For per-frame variation
  such as grain or boil, seed with the frame number: `rng(Math.round(t * fps))`.
- **No CSS transitions, CSS animations, `<video>` playback, animated GIFs or Web Animations.** They run on
  their own clock. For a CSS-driven look, set the computed style per frame from `t`.
- **No state carried from frame to frame.** Compute positions in closed form from `t`. When a simulation
  is unavoidable (particles, physics), step it at a fixed `dt` from 0 up to `t`. Cache checkpoints so a
  seek backwards is not slow, and get the same result whichever way you arrive.
- **Load everything in `setup`.** Fonts go through `FontFace(...).load()` and `document.fonts.add`, and
  images through `img.decode()`. An image or font that arrives after the first frame changes frames
  between the board and the render. Fonts must have every glyph the text needs (CJK included); check the
  fallback in each language.
- **Fixed pixel ratio.** Draw at the logical size and let the runtime scale it. Do not size the canvas from
  `devicePixelRatio`.
- **Everything local, relative to the page.** No CDNs or network fetches. Copy the libraries you use
  (three.js and so on) into the demo folder and log their licences in `credits.md`.

**Loading inside the board.** The board shows the page in a sandboxed iframe with no same-origin access.
These loads are therefore cross-origin requests. The board serves the page under a private per-server path
and allows CORS only there, so every URL in the demo must be **relative** (`fonts/x.woff2`, `img/a.png`); a
root-absolute `/demos/...` URL leaves that path and fails. What needs the CORS allowance:

- fonts (`FontFace`, `@font-face`);
- `fetch` and XHR;
- ES modules;
- images that you draw into a canvas and read back.

Classic `<script src>`, `<img>` and CSS backgrounds load without CORS. For images drawn into a canvas, set
`img.crossOrigin = 'anonymous'`; otherwise the canvas is tainted and the still comes back empty.
`localStorage`, cookies and `alert` are not available.

**In a static board** (opened as a file, no server) the browser blocks `fetch` and `crossOrigin` images
under `file://`; scripts, fonts and plain images still load. A demo meant to work there too sticks to those;
a plain image drawn into the canvas taints it, so the still comes back empty and the user draws on a blank
frame instead.

## Checks before the board

- The page opens on its own without console errors, and scrubbing back and forth gives the same frames.
- `render_live.py` exits 0 and prints no page errors. The contact sheet shows the intended frames, and the
  beat check shows the hits where the film's timing means them to be.
- `textcheck.py <page>` passes: every word readable and inside the safe area on every frame.
- The knobs at their extremes still look finished, and the hits stay on their frames.
- Two renders with the same params decode to identical frames. The template does: max difference 0.
