# Understanding the film

Read this in step 1. The goal is a brief good enough to storyboard from, with at most one bundled round of
questions to the user, asked on the board as picture-led cards (`asking.md`).

## What to collect

| Item | Why it matters | Where it often is already |
|---|---|---|
| Purpose and audience | Decides the one idea, the tone and what "done" means | The request; a deck or doc in the project |
| Where it plays | Screen size, sound on or off, attention span (a stage screen, a lobby loop, a feed) | The request |
| Length | Drives the number of shots; for music, the track decides it | The track's duration |
| Format | 16:9 1920×1080 by default; 9:16 1080×1920 for phones; 1:1 for feeds; 4K only when asked | The request |
| Frame rate | 30 for motion graphics and screens; 24 for a cinematic feel; 60 only for UI or sport | — |
| Languages | Each language needs its strings to fit the same boxes; CJK needs fonts that cover it | The request; the audience |
| Tone and references | Words like "postmodern", "warm", "premium" mean little alone; ask for or find 2–3 references | Links or images the user gave |
| Facts | Every figure, name and claim the film may show, with its source | Reports, decks, websites the user pointed to |
| Brand rules | Colours, type, logo use, what must never appear | A brand guide in the project |
| Timing source | Music track, voiceover script or recording, or none yet | Audio files in the project |
| Art and tools | What pictures can be made with (see `art-resources.md`) | The project's assets; installed tools |
| A reference film | "Make it like this": its pacing, structure and palette are measurable (`reference-video.md`) | Links or files the user gave |
| Budget | Whether paid generation or services are possible at all, and how much | The request; ask with the art question |

## Asking

Ask once, in one round of cards, only what changes the film. Give each question your recommendation, so
the user can accept most of them in a click. When the answers decide what you build, wait for them; when the
request is clear and only details are open, build on your defaults and put those cards beside the pictures:

- purpose and audience, if the request does not say;
- length and format;
- the timing source: "Is there a track or a voiceover? If not, I'll storyboard to a shot list and fit music
  later";
- the art question from `art-resources.md`.

**Pin down the words the film hangs on.** Some words decide the structure or the method and read more than
one way:
- "loop": the last image leads into the first, or the film repeats in laps?
- "episodic": separate chapters, or one arc with stops?
- "hand-drawn": drawn frame by frame, or drawn parts moved by code?
- "absurd", "surreal", "minimal", "cinematic", "one take".

Restate each in concrete terms, with your reading as the default ("loop: the last shot leads into the first,
so it can play on repeat; one pass, not three laps"), and get it confirmed before you build on it. Guessing
wrong rebuilds the story; a question costs a minute. When it is a structural word, put the reading on the
treatment card; when it names a technique, check it against `techniques.md`.

**Research what the film depends on.** When the film rests on material you only half know (a reference work's
style, a subculture, a meme, a real person, a craft), study it from several sources before designing. Find what
makes it work: its signifiers, rhythm, construction and numbers. Turn that into rules for the design and the
motion. A surface copy from memory or from one source comes out off-model, and the user notices first.

Everything else becomes an assumption, written into the brief and shown on the board's Brief tab (prefix it
"Assumed:" in `brief.notes` or in a decision card), or a decision card with options and your recommendation.
The user corrects assumptions on the board faster than they answer questions in the chat.

## Writing the brief

- `purpose` in one sentence: what the viewer should think, feel or do afterwards.
- `must` and `avoid` in the user's own words, one item each; add what you learned from their corrections.
- `facts`: copy figures exactly, with their qualifier and source. A figure without a source is asked about,
  not used. Add a `rule` when a fact must not be paired with something (a saving that came from one product
  must not appear next to another product).
- `context.md` next to `board.json`: a few lines on the film, what is decided, where the sources are, for a
  helper agent that answers notes without this conversation.

## The treatment and the inspiration

The brief is the user's; the `treatment` is your answer to it: a logline, the one idea, the arc in three to
five parts (with rough times when the timing is known), the tone in a few words, and why it answers the brief.
Offer one strong treatment, not a menu; when you see two genuinely different films in the brief, make the
second a decision card.

When the user cannot name a look ("make it cool", "cinematic"), do not settle on one. Ask with pictures:
a look card whose options are the film's key moment as a quick still in three or four readings of their words
(three readings of "cinematic"), and add 4–8 more styles from `style-catalog.md` to `inspiration` with one
line on why. The catalogue previews are generic sketches; your stills are this film. Their pick, and their
love, maybe and no marks (`picks.styles`), choose the directions of the style demos; a style they marked no
does not come back.
