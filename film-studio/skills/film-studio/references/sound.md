# Sound: draft sound design for the review

Read this when a cut or a demo is about to go on the board with only music under it, or with no sound at all.
A few well-placed sounds make an animatic or a style demo feel finished; without them, motion that lands on a
beat still feels weightless, as if things slid into place instead of arriving. This is draft sound: it gives
the user the feel of the finished film while they judge picture and timing. It is not the film's sound mix.

## The music

What happens to the music follows the user's request. With their own track, use it as it is unless they ask
for changes or the film plainly needs one (a cut to length, an extension, a layer under a key moment), and
keep the untouched track playable beside any changed version. Without a track, make a draft in the direction
they prefer: a draft bed (`sound.py bed`), or a generation tool they approved, labelled as a draft. When the track and the
length the user asked for differ, edit on the bar lines: start a bar later, take out whole bars at a quiet
seam, or fade at the end, with a short crossfade (about 10 ms) at each cut. Then measure the edit again
(`analyze_audio.py`, or the attack times) and put the versions on a card to hear side by side. Either
way, say on the board what you did to the music and why it serves the film.

## When it helps

- **Style demos and review cuts with music.** Hits, pops and a riser into the drop let the user judge whether
  a look carries the film's big moments. Mention in the round message that the sound is a draft.
- **An animatic without music yet.** A draft bed (`sound.py bed`) gives the cut a pulse and a drop to time
  against. It replaces the "free" timing with a real grid until the music arrives.
- **Leave it out** when the user is judging the music itself, or a voiceover recording: sound effects then get
  in the way of what they are listening to.

## Placing sound with the picture

The ear forgives less than the eye: a sound a frame late reads as a mistake, and a sound a frame early reads
as anticipation. So each sound has one moment that matters (its `peak` in the SFX index), and that moment sits
on the picture's moment:

- **Hits and pops** on the frame where the visual hit is complete (the same frame the storyboard's `hit`
  names). An element that pops in gets its sound on the frame it reaches full size, not when it starts moving.
- **Whooshes** peak on the cut frame: the loudest part of the air passes the cut, so the sound carries the eye
  from one shot to the next. A whip pan takes a short swish; a push, zoom or wipe a longer whoosh.
- **Risers** end on the downbeat of the louder section and stop dead there; the downbeat's impact takes over.
  A riser that runs past the downbeat blurs the drop.
- **Ticks** on type-ons are the quietest layer and the easiest to overdo: a few soft ticks on the first
  letters say "typing"; one per letter becomes noise.

When the music already has a big hit, an impact layered under it reinforces it rather than replacing it. Keep
it a few LU under the music there: stacking a loud hit on a loud hit mostly feeds the limiter.

## Restraint

Fewer, well-placed sounds beat a sound on every cut. A film where everything makes a noise has no accents;
the big moments sound like the small ones. `sound.py cues` keeps accents about a bar apart by default
(`--density sparse` for two bars, `busy` for half a bar), skips the secondary moments inside a shot, leaves a
music stop silent, and prints what it left out and why. Treat its list as a first draft: read the notes,
cut what crowds the picture, and keep the sounds the film's key moments need.

## The voice comes first

When there is a voiceover, every word stays intelligible. The music dips under the voice (`duck`: −8 dB with a
50 ms attack and 350 ms release by default, starting just before the first word so the dip is already there),
and sounds under a line are turned down or left out (`cues` drops type-on ticks under a line). The mix
report says how far the voice sits over everything under it while it speaks; when it is only a few LU, the
words will fight the music, so duck deeper or lower the music. Sound effects do not duck the music unless you
ask for it (`"duck": {"sfx": true}`).

## Loudness

Deliver to the platform's target, measured as integrated loudness (ITU-R BS.1770) with the true peak held
under a ceiling:

| Where it plays | Integrated | True peak |
|---|---|---|
| Web, social, most streaming players | about −14 LUFS | −1 dBTP |
| Broadcast, EBU R128 (Europe) | −23 LUFS | −1 dBTP |
| Broadcast, ATSC A/85 (US) | −24 LKFS | −2 dBTP is common |

`sound.py mix` normalizes to the target and holds the true peak with a gentle lookahead limiter, and reports
how hard the limiter worked. For versions the user compares on the board, mix to the track's own loudness
(`sound.py loudness` gives it; pass it as `--target`), so the version with sound effects isn't simply
louder; the delivery targets above are for the final mix. Very dynamic music needs a lot of limiting to reach −14; that is fine for a
review cut, but for a final master the music is compressed first (or delivered quieter). AAC encoding adds
a little true peak, so a mix at −1 dBTP can read about −0.3 dBTP after `mux`; aim at −1.5 when a platform
checks it strictly.

## The commands

```bash
python scripts/sound.py sfx --out <b-folder>/sound/sfx --bpm <the film's bpm>     # a draft library
python scripts/sound.py cues <b> --out <b-folder>/sound/sound.json                # a cue list from the board
python scripts/sound.py mix <b-folder>/sound/sound.json --out <b-folder>/sound/mix.wav --stems
python scripts/sound.py mux <b-folder>/cuts/animatic_<id>.mp4 <b-folder>/sound/mix.wav --out <b-folder>/cuts/animatic_<id>_sound.mp4
python scripts/sound.py mux demos/r1/A.mp4 <b-folder>/sound/mix.wav --out demos/r1/A_sound.mp4 --start <slice start>
python scripts/sound.py loudness <any file> --target -14 --tp -1
python scripts/sound.py bed --bpm 120 --bars 16 --key A --minor --sections "intro:4,build:4,drop:8" --out <b-folder>/assets/bed.wav
```

- `sound.json` is the editable truth: cue times in seconds or bar.beat (they follow the board's grid), the
  file, the gain and a note saying why the cue is there. Edit it and mix again; `cues` writes it fresh, so run
  it once and then edit by hand.
- `cues` level-matches each sound to the music around it, so a pop over a quiet intro and a pop over the drop
  sit the same way in the mix. The mix report shows each cue's loudness against the music at its moment.
- `bed` writes `<name>.timing.json` in the board's timing shape: copy it into `board.json` as `timing` and
  point `audio` at the bed. Its sections and drop are exact, because the bed was built on them.
- `--stems` writes the SFX, music and voice stems at the mix's gain: an editor who takes the film over needs
  them more than the mix.

## Drafts and the final sound

The synthesized SFX and the bed exist for timing and review. Say so whenever they are on the board, and list
them in the lock step among the things the build still needs:

- **Sound effects**: a licensed library (one that covers the film's use: commercial, broadcast, online),
  sounds recorded for the film, or a sound designer. Free libraries differ in their terms (CC0, CC BY with
  credit, royalty-free with restrictions); read the licence of each file, not only of the site.
- **Music**: the user's track, a licensed track (check the use, the territory and the term), or a composer.
  The bed only stands in for timing and is never the film's music.
- **Mix**: the final mix and loudness are made from the final stems, usually by an editor or a mixer. The
  draft's `sound.json` and stems tell them where every sound sits and why.

Any sound downloaded for the draft goes into `credits.md` with its source, author and licence, like every
other downloaded asset, so a sound that reaches the final film can be cleared. Synthesized sounds from
`sound.py` need no entry beyond one line saying the draft SFX were synthesized.
