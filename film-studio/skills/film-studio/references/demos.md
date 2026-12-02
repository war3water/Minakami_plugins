# Style demos

Read this in step 4. The demos are how the user chooses the film's look: short, real renders of the same
moment in different styles, played side by side on the board.

## Choosing the directions

- 3–5 directions. Fewer gives no real choice; more blurs the comparison and costs a build each.
- Make them differ in **idea**, not in colour: a blueprint that draws itself, a risograph zine printing
  itself, a dark 3D optics lab, a particle field, a photographic studio. A palette swap is a variant of one
  direction, not a second one.
- Every direction fits the brief's tone and audience; say in one line why. Include one safe direction the
  user will surely accept and at least one bolder one.
- When the user has not fixed the making method, span it (`art-resources.md`): for example two code-only,
  one code plus generated images, one 3D rendered. With animated characters, the technique is part of the
  method: cut-out, limited animation or full frame-by-frame look and cost very different (`techniques.md`).
  A demo in a technique new to this film doubles as its test shot.
- Name each demo with a letter and two words ("C · Riso Collage"); the letters stay fixed through the rounds.

## The slice and the mini-script

- One slice for every demo, about 8–12 s, taken from the real timing: the hardest and most important moment,
  usually the run-up to the biggest hit, the hit, and the shot after it. Cut the audio slice from the real
  track at exact frame boundaries.
- A mini-script that is identical for all demos: the same text, the same beats, the same figures, the same
  mascot or product. Content is secondary in a demo; the look and the motion are what is judged, so keep the
  content fixed and simple.
- Write the slice's frame table into the brief: the frame of every bar and every hit inside it, so builders
  land hits without measuring.

## The shared brief

Fill `assets/demo-brief.md` into `demos/<round>/BRIEF.md`. It tells each builder the project, the format,
the timing and frame table, the mini-script, the fixed identities (logo, mascot, product), the asset and
licence rules, the quality bar, the checks and the report to return. Each builder gets the shared brief plus
its own direction (2–4 sentences: the idea, the references, the signature moment on the hit). A demo made to
match a reference gets the reference's style profile, stills and strips as well, and is measured against it
after rendering (`references/reference-video.md`, "Match its style").

## Building

- One builder per demo, in parallel where your runtime can run helper agents; otherwise build them one after
  another, and keep each in its own folder.
- One project for all demos when they share an engine (one entry or composition per demo), with shared
  timing helpers and fonts; each builder edits only its own folder. Install packages once, before the
  builders start: concurrent installs into one `node_modules` corrupt it.
- Every frame is a pure function of time (no clocks, no unseeded randomness, no CSS transitions), and every
  asynchronous asset (fonts, images, models) has loaded before the first frame is captured. A font that
  arrives late changes text widths between frames.
- Encode H.264 `yuv420p` limited range, BT.709, with the audio slice muxed in; some pipelines write full-range
  `yuvj420p`, which shifts colours on most players.

### Engines and their licences

Use what the project already has; otherwise choose by the look and the user's licence situation:

| Engine | Good for | Licence to check |
|---|---|---|
| Remotion (React, with three.js) | Motion design, type, data, code-built 3D; frame-exact | Free for individuals and very small companies; a company licence is needed above that size: check the current terms at remotion.dev before using it for company work |
| Motion Canvas / Revideo | Vector motion, explainers, code animation | MIT |
| Own frame pipeline: an HTML/canvas/WebGL page with a `frame(t)` function, captured by a headless browser and encoded with ffmpeg | Anything a browser draws; no framework licence | Only the libraries you use (three.js MIT, etc.) |
| Manim (Community) | Mathematical and diagram animation | MIT |
| Blender | Physically rendered 3D plates and products | GPL for the program; your renders are yours |
| Generated images or video, composited in one of the above | Illustrated or live-action-like shots | The generation service's terms for commercial use |

When the film is company work and the licence is unclear, say so on the demo card and ask before the build.

## Checks before a demo reaches the board

Each builder (or you) checks its demo before reporting:

- stills at the key frames: the first frame, each bar start, the hit frame, one frame after it, the last
  frame. Look at every one;
- a contact sheet decoded from the rendered file itself: `scripts/sheet.py <video> <out.jpg> --labels`;
- on music, `scripts/beatcheck.py <video> --timing <timing.json> --start <slice start>`: where the visual
  hits sit against the grid, as a reference for the timing the film chose, and whether the payoff image is
  complete on its hit frame. Add `--eighths A-B` where half-beats count and `--lead 2` when the film cuts 2
  frames ahead on purpose; note on the card which grid you used;
- text readable on every frame, inside the safe margins in every language, no overflow, the right glyphs
  for CJK: `scripts/textcheck.py <page>` checks a live page frame by frame (`finish.md`). Text that grows
  (a punch-in, a "bigger on the drop") is easiest to clip at its largest frame; the board's Safe area
  button (G) draws the guides over any frame;
- the audio stream is present and in sync, the duration is right.

Fix what fails before the user sees it. The user judges craft; a demo with a late hit or a clipped word loses
to a weaker idea executed cleanly.

## Quality bar

Aim for the craft of a top motion studio, not a template:

- one strong idea per demo, executed well, with a signature moment on the hit;
- motion with intent: fast decisive arrivals (expo-out or critically damped over 6–9 frames), slow drifts
  between hits, staggers on a musical subdivision, no constant wiggle;
- avoid the generic tells: random glows, purple-blue gradients, lens flares, particle confetti, camera shake,
  everything easing the same way, stock-looking 3D;
- type set with care: real fonts with the needed glyphs, a clear hierarchy, nothing below readable size at
  the film's playback size.

## The demo card

For each demo record on the board: `idea` (one line), `method` (how it was made), `cost` (render time per
frame, and the measured or estimated time for the full film), `risk` (what could go wrong scaling it up:
render time, consistency of generated art, licences), `checks` (the beat check result), `stage` and, for
element tests and finals, `leaves_out` (below), and `recommend` on the one you recommend. Add a round
`recommendation` that can name a mix.

`stage` says what the user is looking at, so they judge it for what it is: `look` (the same slice in
different styles: the first round's comparison), `element` (one part tried on the film as decided so far) or
`final` (everything decided, at the quality of the finished film). `leaves_out` lists what the film has
decided that the demo does not show yet ("the cast still held drawings", "no sound design"); an empty list
says it shows everything. Call a demo final only when that list is empty.

## Tests after the look is chosen

The identical mini-script above is right while the user compares looks. Once a look is picked, most rounds
test one part of it: the type, the line, a transition, a character's motion. Those tests change shape:

- Build on the approved stretch, with everything decided so far: the picked look, the confirmed characters,
  the standing rules. Change only the part under test, so the difference the user sees is that part.
- When part of the base is not ready (a character not yet redrawn, sound not made), say so in `leaves_out`
  rather than leave it to be noticed.
- Two to four variants of the part are usually enough; the same stretch for each, as with the looks.
- A request the user phrased as a still ("show me the line in one pose") stays a still: the user chose what
  they need to judge.

## Live demos

A code-drawn demo can also be a live page (`live-demos.md`): the board plays it in sync with the slice audio,
and shows its knobs. Choose 3–6 knobs that change the look in ways the user cares about (accent colour, pace,
density, type, texture), never debug values, with the default set to your best version. A user who turns them
says "this, but more like that" without words: `read` prints their saved settings and any note sent "with
these settings" as differences from the defaults. Bake those values into the next round's demo and say so in
the reply. The MP4 for the card is rendered from the same page (`render_live.py`), so live and video agree.

## Paid generation

Image and video generation can cost real money per second or per picture. Before a demo or a build uses a paid
service, estimate the cost (units × price, from the service's current price page) and put it on the board as a
decision with `cost` and Approve / Decline options, or ask in the chat. Build nothing paid until it is
approved; record the actual cost on the demo card afterwards.

## After the pick

- A clean pick: the style is chosen; move to step 5 (lock) when the storyboard has no open notes.
- A mix or notes on the picked demo: build one or two refined demos from the pick (a second round, same
  slice), so the user sees the mix before it is locked. Keep earlier rounds on the board for comparison.
- Keep what the builders learned (what worked, render times, traps) for the style brief.
