# film-studio

Making a film with an agent usually goes wrong before the first frame: the agent picks a look on its own, writes
the shots as a wall of text, and you only see the result after the whole build. This plugin does the
pre-production the way a studio would. It storyboards the film against its real timing, builds a few short live
style demos of the same moment, and puts both on one review board. There you play the demos side by side in
sync, pick one or describe a mix, and pin notes to exact frames. The agent reads everything back at once,
answers every note, and revises round by round until the storyboard and the style are locked into a build brief.
One `SKILL.md` serves every runtime.

It works for any film that should look professionally made: a brand or team introduction, a product teaser, a
trailer, an explainer with voiceover, a music-driven motion piece, a social cut-down.

## What it does

1. **Understands the film.** It collects purpose, audience, length, format, languages, facts and brand rules
   from what you gave and from the project, and asks once, in one message, only what blocks the storyboard.
   It also asks what the pictures should be made with: your tools and art when you name them, otherwise what
   is installed and what you can use. With no art at all, it recommends demos that span the methods (pure
   code; code plus generated images or video), so you pick the method together with the look. Give it a film
   you like and it measures its pacing, cuts on the beat, grade, grain, transitions and camera moves, and
   writes stills to study. Give it your own earlier film and it can match that look closely: it writes a style
   profile, builds a demo from it and measures how close the demo comes ("18 of 21 measures close"). Someone
   else's film lends only its general qualities. Have no look in mind and it shows a catalogue of 30
   original styles as small live previews to mark love, maybe or no. Words the film hangs on ("loop",
   "hand-drawn", "absurd") are restated as concrete definitions for you to confirm, and a technique it can't
   do yet is said out loud, never quietly swapped for a nearer one.
2. **Finds the timing.** From a music track, a script reads the tempo, the first downbeat, the sections and the
   strongest hits; from a voiceover, the lines are timed (with a free offline draft voice when there is no
   recording yet); without either, it works from a shot list.
3. **Writes the treatment, then the storyboard.** A logline, the one idea and the arc first, and for a film
   that bends reality, the rules of its world. Then one picture per shot, the strongest image on the biggest
   hit, the picture's relation to the music chosen for this film (and explained), and every figure taken from
   a facts list with its source: the film never shows an invented number. Characters get a model sheet and a
   design spec that become rules on the board at once; every scene gets a layout so the shots stay
   continuous; drawn or generated elements are placed into photo plates with measured scale, contact shadows
   and matching light. Frames look like stills from the film, built from layers, and an animatic times them
   to the track from the first round.
4. **Builds 3–5 style demos.** Each demo is a real 8–12 s render of the same moment with the real audio, made
   by parallel builders from one shared brief, and finished and checked before you see it: a small type
   system, every word readable over the picture on every frame (a text check), consistent texture, stills, a
   contact sheet, a beat check, and draft sound (hits, risers and whooshes placed on the picture's moments,
   mixed to a loudness target). Each card says how the demo was made, what it costs to render the full film and what could go wrong,
   and what you are looking at: a look test, a test of one part on the film as decided so far, or final
   quality, with anything decided that it does not show yet. Once the look is chosen, a test of one part (the
   type, a transition) is built on the approved film, not on a blank base.
   Code-drawn demos also play live on the board with a few knobs (colour, pace, density, type) you can turn
   while it plays. The making technique follows the style: motion design, cut-out, limited or full
   frame-by-frame animation (with a toolkit that cleans sprite sheets, audits every cell and locks drawings to
   beats), 3D, collage or footage, the cheapest one that sells each shot, built up in reviewed passes.
   Every picture passes the agent's own check (anatomy, objects, composites, continuity) before you see it.
   Nothing paid is generated before you approve its cost on the board.
5. **Locks** the picked style into a style brief, the contract for the build, and lists every choice you have
   not seen. It exports a storyboard PDF for clients, FCPXML, OTIO or EDL for an editor, and subtitles (SRT,
   or VTT for web players and social uploads).

## The board

A local page served from 127.0.0.1 (or one standalone file):

- **Film**: the storyboard and every cut on one timeline (music waveform, sections, bars, hits, shots, cuts,
  notes). Play the boards as a live animatic or any cut, compare two side by side, click a frame to open it
  large and zoom. The shot under the playhead sits beside it; mark each shot OK or Change.
- **Demos**: all demos of a round playing in sync from one clock, frame by frame or beat by beat; live demos
  with their knobs. **Pick this**, or **Mix…** with your own words. Earlier rounds stay browsable.
- **Decisions**: open questions with options, a recommendation and an Other answer; cost approvals.
- **Brief**: the treatment, purpose, format, rules, the facts table with sources, the reference analysis and
  the style inspiration.
- **Inbox**: every note with its status. The agent marks what it fixed; only you confirm or reopen.
- **Changes**: what changed for which note, round by round; the standing rules the film follows now (from
  your notes, your picks and the specs), the agent's own proposals you have not confirmed yet, and the rules a
  later decision replaced, folded away; what changed since the last round.

Notes go anywhere: pause any video and draw on the frame (pen, arrows, shapes, text; numbered so your words can
point at them), select any text, or click any element. Paste or attach images and files; they appear in your
sentence as `[image #1]`. Notes save as you go and reach the agent together when you press **I'm done**
(or, if you ask, it reads along and answers note by note). A revision changes what your notes asked and keeps
the rest. When you change direction, it says which standing rules stay and which go before it builds, and
rewrites the brief where it said the old thing; the round switcher shows the board as it was in any earlier
round. Long productions hand off
between sessions with a generated hand-off file.

## Install

The [repository README](../README.md) has a one-command installer that sets this plugin up in every runtime. By
hand:

```bash
claude plugin install film-studio@minakami-plugins   # Claude Code
codex plugin add film-studio@minakami-plugins        # Codex CLI
```

## Start

| Runtime | Command |
|---|---|
| Claude Code | `/film-studio:film-studio <your idea, track or script>` |
| Codex CLI | `$film-studio` |
| Grok Build | `/film-studio` |
| pi | `/skill:film-studio` |

**User-invoked only.** A run builds demos and opens a local board, so the model never starts it on its own: start
the request with the command above (`disable-model-invocation: true` on the skill;
`policy.allow_implicit_invocation: false` in the Codex skill policy).

`/film-studio:film-studio example` opens a small example board to try the page.

## Requirements

- Python 3.8 or later for the board (standard library only).
- numpy and ffmpeg for the audio analysis, beat check, contact sheets, animatic, reference analysis and draft
  sound. The scripts find ffmpeg on PATH, in
  `imageio-ffmpeg`, or inside a project's `node_modules` (`ffmpeg-static`, Remotion's compositor).
- A headless Edge or Chrome (or Playwright for Python) for live demo renders, the text check, SVG frames in the
  animatic and the PDF sheet.
- For the demos, whatever render engine the film uses; the agent checks what is installed and reports anything
  it installs with its version, licence and location.

## Scope of this version

Version 0.1 covers pre-production: brief, timing, storyboard, style demos, the review board and the lock. The
full build and render of the film, with its review rounds on the cuts, is planned for a later version; until
then the style brief and the locked storyboard are the hand-off to the build.
