# Finish

Read this while you build demos and storyboard frames, before the user sees them, and again when you write
the style brief at lock. A demo with the right idea and a rough finish reads as "not there yet": viewers can't
always say why, but they feel the cramped type, the word lost in a busy picture, the logo slapped on at the
end. Finish is what makes the same idea look made by a studio.

`assets/live/film-kit.js` holds the tools mentioned here. Copy it next to a live page's `film-live.js` and
load it after it.

## A type system, not a font choice

Decide the type the way a designer does: a small system the whole film follows, so every frame looks like it
belongs.

- **Two faces at most:** a display face that carries the voice of the film, and a plain face for labels,
  numbers and captions. A third face usually means one of them is doing the wrong job.
- **A few sizes from a scale,** tied to the frame height so they hold at any resolution. For a 1080p
  landscape film, a starting point:

  | Role | Size |
  |---|---|
  | hero word | 10–16% of the height |
  | headline | 6–9% |
  | sub-line | 3.5–5% |
  | label | 2.2–3% (24 px or more at 1080p) |
  | caption | about 4.4% |

  Vertical video for phones wants everything a step bigger.
- **Tracking with the size:** big display type tightens (−1% to −3%), small caps labels open up (+8% to
  +15%). `K.text(..., {tracking: 0.12})` does both.
- **Line breaks by meaning,** not by the box. Keep one idea per frame. A frame stays up long enough to read
  it twice, roughly 0.5 s plus a third of a second per word. When it can't, cut words rather than speed up
  the reader.
- **Real fonts.** Use fonts the user owns or that are licensed for the use; log them in `credits.md`. Check
  every glyph the copy needs, CJK included, in the face itself rather than the fallback.

Write the system into the style brief as a small table (role, face, weight, size, tracking, case) so every
scene of the build sets type the same way.

## Words over pictures

Readable is part of the look. In order of preference:

1. **Compose for it.** Put the words where the picture is calm, or keep a calm area in the picture for them.
   This is the strongest fix and it costs nothing.
2. **A plate.** A solid or nearly solid shape behind the words (`K.text(..., {plate: {...}})`). Plates fit
   graphic, editorial and print styles, and can become part of the style.
3. **A scrim.** A soft darkening or lightening that leaves the picture visible (`scrim`). It suits
   photographic and cinematic looks.
4. **The ink.** Choose the text colour against what is actually behind it (`K.ink(bg)`), not against the
   palette swatch.

Avoid the soft, blurred duplicate behind type, the default "drop shadow" or "glow". It smears the letter
edges and looks like a rendering error. If the style wants a shadow, make it a hard, offset copy in a chosen
colour (`shadow: {dx, dy, color}` or `K.offsetShadow`): crisp, and plainly deliberate.

**Check every frame, not the poster frame.** Text is drawn over moving pictures, so one frame passing proves
little. `scripts/textcheck.py` steps through a live page and asks it where every word is: DOM text is found
on its own, and `K.text` reports canvas text. For each word it measures:
- the contrast against the worst 10% of what's behind it;
- how busy that background is;
- the size;
- whether it sits inside the title-safe area, and, with `--platform`, clear of the app's own buttons.

```bash
python scripts/textcheck.py demos/r1/A/index.html --out demos/r1/A_textcheck
```

A fail comes with a picture of the frame and the word outlined. Fix it with one of the four moves above, then
check again. Canvas text drawn without the kit is invisible to the check: report it with
`FilmLive.text({x, y, w, h, text, color, size})` in the same frame.

## The end card

The last seconds are what people remember and act on. An end card that is a template slide undoes the film.

- **Contents:**
  - the name (the user's logo, from their own files; never redraw it);
  - the one line the film leaves;
  - the action: a date, a URL, a handle or "available now";
  - small legal lines only when the user gives them.
- **In the film's look:** the same type system, palette, texture and motion grammar as the rest of the film.
  It is the film's last shot, not an appendix.
- **Timing:**
  - it lands on the final hit or the last downbeat, complete on that frame;
  - it then settles with small motion and holds 2–3 seconds (about two bars at most tempos);
  - the music ends or rings out under it.
- **Read-through test:** someone who only sees this frame knows what this is and what to do next.
- **Placement:** inside the title-safe area, and clear of platform UI for social versions (`K.ui('reels', w, h)`
  gives the zones the app covers).

When the user has no logo files, use the product name in the display face and ask for the files on the
board (a decision card with the picture of both).

## Texture and illustration

Texture glues the frames into one world; inconsistent texture breaks it.

- **Grain** runs on its own clock (`K.grain(ctx, t, {fps: 12})` for a printed feel; 24 or 30 for film). Keep
  it at one strength across the film and over everything, type included, so the words sit in the world. It
  must not lower the type's contrast: check with `textcheck.py`.
- **Paper, halftone, vignette:**
  - `K.paper` gives a warm or cool ground with fibre;
  - `K.halftone` gives print dots, as a fill or a shadow;
  - `K.vignette` should be gentle: viewers notice corners that go dark.
- **One drawing language for illustrations:** the same line weight, light direction, corner radius, shadow
  treatment and colour count in every drawing. A motif that comes back (a shape, a line, a mascot's pose) ties
  the chapters together.
- **Measure when you match a reference:** with a reference film, measure grain, palette and grade with
  `analyze_reference.py --compare` instead of eyeballing them (`reference-video.md`).

## Motion that feels made

- **Arrivals:** things arrive fast and settle (`K.ease.outExpo` or `outCubic` over 6–12 frames). Linear motion
  reads as mechanical; save it for things that are mechanical.
- **Overshoot is a personality:** `outBack` or a spring for playful films, none for serious ones. Pick one and
  keep it.
- **Staggers:**
  - 2–3 frames between items keeps a group reading as one gesture;
  - `K.stagger` and the text reveals (`reveal: {by: 'words' | 'chars' | 'lines' | 'mask'}`) do the arithmetic.
- **Exits and holds:**
  - exits are quicker than entrances, or a cut;
  - every arrival holds long enough to be read before the next thing moves.
- **Hits:** the strongest image is complete on the hit frame itself (`storyboard.md`).

## Captions

Most social video plays muted at first, so a social cut needs its words on screen.
- **Burned-in captions:** draw them in the page from the voiceover times. `K.cue(vo, t, start)` gives the
  current line, and `K.caption(ctx, cue)` sets it on a plate in the title-safe area, at most two lines, clear
  of the platform zones.
- **Sidecar files:** players and uploads take `scripts/export.py --srt` or `--vtt`. These split long lines at
  clause breaks, into captions of at most two lines.
- **Chinese and Japanese:** look at the line breaks by eye. Without punctuation, a break can fall inside a
  word.

## Before the board

Look at the demo's stills at full size, the way an art director would:
- the edges and the type: spacing, alignment, rag;
- whether every frame could be a poster.

Run `textcheck.py` on each live page. Put its result on the demo card's `checks` with the beat check's
reading, for example "all text readable; the drop and the reveal land on their beats". Then add the draft sound (`sound.md`): a demo with a few
well-placed sounds feels finished, and motion in silence feels floaty.
