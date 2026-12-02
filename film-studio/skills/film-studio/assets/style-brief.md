# Style brief: {film title}

<!-- Written at lock (step 5). The contract every scene of the build follows. Fill every {…} from the picked
demo, the user's notes and what the builders learned; delete comments. When a decision changes later,
rewrite the lines it touches in place; the ledger keeps the history, so the brief only ever says what holds
now. -->

## The film

{One paragraph: what it is, for whom, its one idea, length, format, languages.} The user picked
**{demo letter · name}**{, mixed with …}. Quality reference: {path to the picked demo video and its source}.
The user's words about the style: {quotes from their notes}.

## Look

- Idea of the style in one sentence: {…}
- Palette (with hex values) and what each colour means: {…}
- Type system (`references/finish.md`):

  | Role | Face | Weight | Size | Tracking | Case |
  |---|---|---|---|---|---|
  | {hero, headline, sub-line, label, figure, caption} | {…} | {…} | {px at the film's resolution} | {…} | {…} |

  CJK faces: {…}. How words stay readable over pictures: {composition, plates, scrims, ink}.
- Texture, light, materials: {…}
- How 3D, photos or generated art are treated so they match the style: {…}
- Fixed identities and how they are drawn: {logo, mascot, product, characters}
- Making method, from the style's construction (`references/techniques.md`): {layers per frame; technique per
  kind of shot, e.g. limited animation on twos for the lead, motion design for type; where full animation is
  spent}
- Characters (`references/characters.md`): {model sheets and their paths; the design spec, every line also a
  standing rule on the board; one hand for the whole cast; palette contract: who may carry saturation and the
  accent}
- The world's rules: {what may be impossible; what stays physical and causal}; elements from different sources
  placed into the scene by `references/compositing.md`
- End card: {what is on it, when it lands, how long it holds, how it moves}

## Motion and timing

- Timing grid: {bpm, first downbeat, sections with bars and times} (or the voiceover timing).
- How the picture sits on the music: {cuts on downbeats / shots across bar lines / cuts on movement and
  lines}, and why; shot length inside a chapter: {…}.
- Moments locked to the music: {which hits, any lead}; the strongest image complete on its frame.
- Arrivals: {easing and duration}; drifts: {…}; staggers: {subdivision}.
- Transitions the film uses and where: {…}

## Sound

- Music: {track, licence; or the draft bed to replace}. Voice: {draft or recorded, licence}.
- Sound design: {which moments get which sounds, how restrained}; mix target {−14 LUFS for web, or the
  broadcast spec}, true peak {−1 dBTP} (`references/sound.md`).
- Captions: {burned in for social / sidecar SRT or VTT / none}, style {…}.

## Content rules

- Figures only from the board's facts, exactly as written, with qualifiers; no decorative numbers.
- {Pairing rules from facts, e.g. a saving never shown next to the wrong product.}
- Pictures over words: at most about three ideas per shot; text held at least 1.5 s.
- {Brand rules: logos, names, what never appears.}

## Do / don't

| Do | Don't |
|---|---|
| {from the picked demo and the notes} | {the tells and the rejected elements} |

## Build facts

- Engine and versions: {…}; licence status for this use: {…}
- Measured render cost: {s per frame}; full film ≈ {time}.
- Traps found in the demos and their fixes: {fonts loading late, colour range, WebGL contexts, …}
- Assets and their licences: see `credits.md`.

## Checks every scene passes

Beat check read against the film's timing (music), every word readable on every frame (`textcheck.py`) and fitting in every
language, stills and contact sheet reviewed, colour range `yuv420p` limited BT.709, audio in sync and at
the loudness target. Characters on model and anatomically right in every drawing, composites sitting in their
plates, continuity with the neighbouring shots, every standing rule on the board still true, and nothing changed
that no note asked for.
