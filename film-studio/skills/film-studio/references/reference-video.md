# Starting from a reference film

Read this when the user gives a film they want theirs to be "like": for its rhythm, or for its whole look
("make it look like this"). A reference shows rhythm, structure and look better than any description: how
long the shots are and how they change, how the cuts sit on the music, the grade, the texture, how type and
pictures sit in the frame, how one shot hands over to the next. Measure what can be measured, look hard at
the rest, then answer it with the film's own ideas and pictures.

## Whose film is it

How closely you may follow a reference depends on whose it is. Find out when the user hasn't said and it
changes what you'd make (one line on the intake card is enough: "Is this your own film or brand, or
someone else's?").

- **The user's own film, brand or house style** (an earlier film of theirs, their brand guidelines, a
  series they're continuing): match it as closely as they want, including the palette, typefaces, logo
  treatment, recurring devices and characters they own. Continuity is the point.
- **Someone else's film:** learn its general qualities and make your own film in that spirit. A grade,
  a grain, a cutting rhythm, a transition grammar, a kind of type (a heavy grotesk, set small and wide),
  a habit of layout: these are the vocabulary of the craft and fair to learn from. Its footage, frames,
  characters, logos, music, voice, illustrations and distinctive compositions are not: never put them in
  the film, the demos or the storyboard, not even as a placeholder. Don't rebuild a look that is one
  artist's or studio's signature, or a brand's identity, so closely that it passes for theirs.
- Use the file the user supplied. Don't download from streaming platforms on your own: ask for a file or a
  link they are entitled to use, and respect the platform's terms.
- The reference and everything made from it (thumbnails, stills, strips) stay in the board folder for
  review. They are not part of any deliverable or export. Keep them out of commits (the board's
  `.gitignore` covers big media) and note the source in `credits.md` as "reference, not used in the film".

## Measure it

In the board folder:

```bash
python scripts/analyze_reference.py assets/ref.mp4 --out reference
```

It prints a summary and writes:
- `reference/reference.json`: the reference's `analysis`;
- a thumbnail per shot and a contact sheet;
- 8 large stills (`--stills`);
- 4 motion strips (`--strips`): six frames across the first second of the busiest shots, showing how things
  enter and move.

The paths in the JSON are relative to the board folder, so you paste the object into the reference as its
`analysis`:

```jsonc
"brief": {"references": [{
  "label": "Ref A", "path": "assets/ref.mp4",
  "note": "Pacing and grade; our own pictures",
  "analysis": { /* the contents of reference/reference.json */ }
}]}
```

The board shows:
- a strip of shot thumbnails, each sized by its duration;
- the palette, and the shadow and highlight colours;
- the measured look in words;
- the stills and strips;
- the video, which seeks to a shot when its thumbnail is clicked.

The user can pin notes to a shot or a still ("this rhythm", "not this").

What it measures:

| Field | Meaning |
|---|---|
| `stats.shots`, `avg`, `median` | the number of shots and their lengths in seconds; the median resists one long title shot |
| `stats.cpm` | shots per minute: 10–20 calm, 25–40 energetic, 60+ frantic |
| `stats.cv`, `trend` | how much the shot lengths vary (under 0.35 regular, over 0.8 very varied); `trend` below −0.35 means the cutting speeds up over the film |
| `stats.bpm`, `onBeat`, `medianBeats` | tempo of the reference's music; the share of its cuts within 2 frames of a beat; the median shot in beats |
| `stats.nearBeat`, `beatLead` | the share of cuts within 4 frames of a beat, and the median offset of those cuts in frames (negative: before the beat) |
| `palette` | the colours that carry the film, by area |
| `look.tone` | `black`, `mid`, `white` (2nd, 50th, 98th percentile of brightness, 0–1), `contrast`, `key` |
| `look.color` | `saturation`, `colourfulness` (under 15 hardly any colour, over 59 very colourful), `warmth` (red minus blue over everything but the deepest shadows and clipped whites, so paper counts), `mono` (share of near-grey pixels), the mean `shadows` and `highlights` colour (the grade's split) |
| `look.texture` | `grain` (noise in flat areas, in 8-bit levels: under 0.8 clean, 2–4 visible), `detail`, `flat` (share of flat areas), `colours80` (how many colours cover 80% of the picture), `rendering`: flat graphic, photographic or mixed |
| `look.frame`, `vignette` | letterbox bars and the picture's aspect inside them; corner brightness against the centre |
| `look.layout` | where the detail sits: a 3×3 grid of weights and its centre of mass |
| `look.transitions` | how shots start: cut, dissolve, fade black or white, dip, flash, "wipe or push" with its direction, or gradual (a morph or an animated reveal) |
| `look.camera` | each shot's camera: static, pan, tilt, push in, pull out, handheld, drift, or animated (the picture changes without moving as a whole, as in motion graphics) |
| `look.words` | all of the above in one line each, the way the summary prints it |
| `shots[]` | per shot: `motion` (0 still … 1 very busy; read the sequence as an energy curve), `camera`, `in` (its transition), `onBeat` |
| `sound` | music or not, tempo, sections and the strong hits |

The summary also reports a consistent lead or lag, such as "the cuts sit a median -2.1 frames from the
beat" (`beatLead`). Many editors cut a frame or two before the attack on purpose. When you match the
reference, that lead is part of its feel: cut the same way, and check the film with
`beatcheck.py --lead 2` so the check expects it.
`--audio-timing` also writes the reference's own timing (tempo, sections, hits) to `reference/timing.json`.

**Limits.**
- Hard cuts are found reliably.
- Dissolves, wipes and fades of up to about a second are found and named; slower ones may be missed.
- In motion graphics a full-screen graphic change counts as a cut, and a long animated reveal may read as
  "gradual". That is usually right for pacing.
- Tuning options:
  - `--min-shot`: the shortest shot, default 0.25 s;
  - `--floor` and `--ratio`: how strong a cut must be;
  - `--no-gradual`: hard cuts only.
- The look measures describe pixels. They can't see typefaces, drawing style, characters or what makes a
  frame beautiful: that part is yours to see in the stills.

## Read it with your eyes

Open the stills and the strips and look at them as a designer would. The numbers say the grade is warm, the
blacks are lifted and there is paper grain. Only the pictures show things like these:
- the type is a condensed grotesk in caps, tracked wide and set small in the corners;
- every frame has one big object and a lot of air;
- things arrive with a fast ease-out and a little overshoot;
- the illustrations are halftone cut-outs with a hard offset shadow.

Those are often what makes the reference feel the way it does.

## Use it to draft

1. **Pacing.** Translate the reference's shot lengths into the film's timing. When the tempos differ,
   match the feel in beats or bars, not in seconds (`medianBeats`): a 4-beat median is 1.8 s at 133 BPM
   and 2.4 s at 100 BPM.
2. **Structure.** Read the shot lengths and the motion over time: where the long establishing shots are,
   where the cutting accelerates, where it holds on a hero image, how it ends. Map that arc onto the
   film's sections in the treatment's `arc`, and say in `why` which part of the reference each part
   answers.
3. **Music.** If the reference has a high `onBeat` share, put it in the storyboard rule ("cuts on
   downbeats"). A low share with long shots means the picture breathes across the bar lines; say so as a
   choice.
4. **Look.** The film's direction takes what the user wants from the reference: its grade, texture, type
   and motion habits when they asked for the look, only its pace when they asked for the rhythm.
5. **Show the mapping.** Put a short note or decision on the board, for example:

   > Ref A: 49 shots, 4 beats a shot, cuts on the beat, warm paper grade with lifted blacks.
   > Ours: one shot a bar in the verses, half a bar in the drops, the same grade.

   The user can confirm the feel before you draw frames.

## Match its style

When the user wants the film to look like the reference, not only move like it:

1. **Write a style profile** on the reference (`profile` in the brief), with one short entry per quality
   that matters for this reference. It is the brief a builder follows, so write it to be built from:
   concrete, with numbers where they help, and in words the user can check against the stills. A profile
   for a motion graphics reference might read:

   ```jsonc
   "profile": {
     "grade": "Warm paper: blacks lifted to about 0.15, whites 0.95; shadows a warm charcoal (#2a2328)",
     "texture": "Fine paper grain over everything (about 2.5 levels); halftone dots inside shapes",
     "palette": "Paper off-white, ink black, one cobalt blue; yellow only for the key number",
     "type": "Heavy grotesk headlines, top left; small mono caps for labels, tracked wide",
     "layout": "One diagram per frame with lots of air; corner marks and a running header",
     "motion": "Elements draw on or pop in with a short overshoot; the camera pulls back through frames",
     "transitions": "Hard cuts almost everywhere; a frame-in-frame zoom between chapters",
     "rhythm": "About 4 beats a shot; cuts lead the beat by 2 frames",
     "ours": "Our own diagrams, characters and copy; the cobalt becomes the client's green"
   }
   ```

   The last entry says what stays the film's own. For someone else's film that is most of the content;
   for the user's own brand it may be nothing.
2. **Make a matched demo.** One of the round's demos is built from the profile and named for it
   ("A · Matched to Ref A"). The others can be matched variants that push one quality further, or other
   directions for comparison; decide by how firmly the user asked for the reference's look. Give each
   builder the profile, the stills and the strips with the shared brief.
3. **Measure the match.** Render the demo and compare it with the reference:

   ```bash
   python scripts/analyze_reference.py demos/r1/A.mp4 --out demos/r1/A_match --compare reference/reference.json
   ```

   For each measure it prints the value in both films, whether they are close, and what would close the gap
   ("lift the blacks", "add grain", "cut more often").
   - Fix the gaps that matter. A grade, grain or saturation gap is quick to fix and usually worth it.
   - A different rhythm in a 10-second demo slice may mean nothing, or be deliberate. When the demo engine can
     draw the whole film, render it once and compare that: the rhythm measures need the length.
   - Copy the `match` object from `demos/r1/A_match/reference.json` onto the demo item, with
     `"ref": "Ref A"`, so the user sees how close it is.
   - Put the matched demo's stills beside the reference's and look: the numbers can't see type, drawing or
     feel.
4. **Check the film later.** Run the same comparison on the animatic or a review cut. A film meant to feel
   like the reference should land in the same range as the reference for shot length in beats,
   transitions, camera and grade.
