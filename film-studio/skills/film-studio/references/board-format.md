# The film board: data format

The board is one local page that holds a film's pre-production: the brief, the timing, the storyboard, the
style demos, open decisions and every review cut. The agent writes `board.json`; the user's picks, notes, files and
the "I'm done" signal land in `feedback.json` and `uploads/` next to it; `ledger.json` records what the agent
changed for which note. `board.py` serves the page, checks the data and reads the feedback back.

All times are **seconds from the start of the film** (floats). The page converts them to `bar.beat` when the
timing has a tempo, and to frame numbers with `format.fps`. All paths are relative to the folder that holds
`board.json` and must stay inside it.

## Folder

```text
<project>/.film-studio/<slug>/
  board.json        written by the agent
  feedback.json     written by the page (picks, notes, replies, done); never edited by hand
  ledger.json       the change log and the standing rules; written by `board.py`, never by hand
  uploads/          files the user attached to notes and picks (uploads/<note id>/<n>-<name>)
  context.md        a few lines for a helper agent that answers notes without the conversation
  assets/           the music track, reference images, logos the user supplied
  board/            storyboard frames: board/<shot id>.png|jpg|svg
  demos/<round>/    style demo videos, posters and contact sheets
                    a live demo is a folder here too: demos/<round>/<letter>/index.html with film-live.js
  reference/        a reference video's analysis: shot thumbnails and a contact sheet (analyze_reference.py)
  cuts/             animatics and review cuts
  archive/          one <round>.json per finished round: its feedback and a copy of board.json
  .gitignore        keeps feedback, uploads, archive and big media out of commits
```

## board.json

```jsonc
{
  "title": "DFS team film",            // shown in the header and the browser tab
  "lang": "en",                        // "en" or "zh"; the page's own labels follow it
  "round": "r1",                       // the current review round; notes are saved with it
  "updated": "2026-11-26T10:00:00Z",

  "treatment": {                       // the creative answer to the brief, approved before the storyboard;
                                       // shown at the top of the Brief tab, every text field commentable
    "logline": "One sentence: the film in a breath",
    "idea": "The one idea the film leaves behind",
    "arc": [{"part": "Hook", "what": "DFS on paper, then struck out", "from": 0, "to": 14.6}],  // from/to optional (s)
    "tone": "Concise, postmodern",
    "why": "Why this answers the brief"
  },

  "inspiration": {                     // optional: style directions from the catalogue (assets/styles/styles.js)
    "styles": ["riso-print", "swiss-grid"],   // ids; shown first in the Brief tab's Inspiration section
    "note": "Why these fit"
  },

  "brief": {
    "purpose": "Introduce the team at the annual meeting",  // what the film must achieve, for whom
    "audience": "Leadership and colleagues, internal",
    "length": 116.2,                   // seconds (target or measured)
    "format": {"w": 1920, "h": 1080, "fps": 30},
    "languages": ["en", "zh-CN"],
    "tone": "Concise, eye-catching, postmodern",
    "must": ["Team figures exactly as supplied"],          // hard requirements, in the user's words
    "avoid": ["Brand logos", "Invented numbers"],
    "references": [                    // optional; path (image or video in the folder) or url
      {"label": "Moodboard", "path": "assets/mood.jpg"},
      {"label": "Ref A", "path": "assets/ref.mp4", "note": "Pacing only; footage not to be copied",
       "profile": {"grade": "Warm paper, lifted blacks", "type": "Heavy grotesk, top left"},  // optional: the style profile
       "analysis": {                   // optional: reference.json from analyze_reference.py, copied in as it is
         "duration": 31.2, "fps": 25,
         "stats": {"shots": 17, "avg": 1.84, "median": 1.6, "cpm": 32.7, "bpm": 122.0, "onBeat": 0.76},
         "palette": ["#101418", "#e8e2d6", "#c23b22"],
         "sheet": "reference/ref_sheet.jpg",
         "shots": [{"from": 0, "to": 2.1, "thumb": "reference/ref_s01.jpg", "palette": ["#101418"],
                    "motion": 0.42, "onBeat": true}]}}
    ],
    "notes": "free text, optional"
  },

  "timing": {
    "source": "music",                 // "music" | "voiceover" | "free"
    "audio": "assets/track.mp3",       // optional; the page plays it under the timeline
    "duration": 116.208,
    "bpm": 133.007,                    // music only
    "offset": 0.160,                   // seconds of the first downbeat (bar 1 beat 1)
    "beatsPerBar": 4,
    "sections": [                      // the timeline's coloured bands
      {"name": "Intro", "from": 0.16, "to": 14.6, "note": "light percussion, no bass"},
      {"name": "Drop 1", "from": 14.6, "to": 43.5, "energy": 3}
    ],
    "hits": [                          // moments a picture should land on
      {"t": 14.595, "label": "Drop 1", "strength": 3}   // strength 1..3
    ],
    "vo": [                            // voiceover only: the script lines with their times
      {"from": 2.0, "to": 5.5, "text": "Every engine starts with a question."}
    ]
  },

  "facts": [                           // every figure and claim the film may show, with its source
    {"id": "f1", "text": "2–4 weeks → 1–2 days", "source": "Team report 2026, p. 4",
     "rule": "Comes from the multiphysics models; never pair it with PRISM."}
  ],

  "scenes": [
    {
      "id": "S01", "title": "Cold open", "from": 0, "to": 14.6,
      "purpose": "Hook: DFS reads as Depth-First Search, then flips to Development of Full Stack",
      "shots": [
        {
          "id": "S01a", "from": 0, "to": 7.4,
          "picture": "A monumental DFS on paper; the subtitle is struck out on the bar-8 downbeat",
          "text": ["DFS", "Depth-First Search"],            // on-screen words, exactly
          "motion": "Slow push-in; strike on 7.38 s",
          "hit": "7.38 s strike-through",                  // optional, what lands on the beat
          "audio": "Intro pad, light hats",                // optional
          "transition": "Hard cut on the downbeat",         // optional, into the next shot
          "facts": ["f1"],                                  // optional, ids from facts[]
          "frame": "board/S01a.png",                        // optional storyboard frame
          "status": "draft",                                // "draft" | "revised" | "locked"
          "v": 1                                            // version; +1 every time the shot changes
        }
      ]
    }
  ],

  "decisions": [                       // open questions only the user can answer
    {
      "id": "d-ending", "title": "Which ending?",
      "plain": "The last 6 s can close on the team or on the idea.",
      "options": [
        {"id": "team", "label": "Curtain call", "changes": "Warmer; names on screen",
         "figure": "board/ask/ending-team.png", "caption": "The last frame, team version"},
        {"id": "idea", "label": "T-shape lockup", "changes": "Sharper message; no faces",
         "figure": "board/ask/ending-idea.png", "caption": "The last frame, idea version"}
      ],                                   // an option's figure: an image, a short video or a sound; when the
                                           // options have figures the page shows them as picture tiles to pick
      "recommend": "idea", "why": "Ends on the film's one idea",
      "figure": "board/ending-options.png",                // optional picture for the whole question
      "more": "Folded detail for a careful reader"         // optional
    },
    {
      "id": "d-gen", "title": "Generate the hero shots?",  // a cost gate: nothing paid runs before it is approved
      "cost": {"amount": "≈ $4.20", "service": "Video model X", "basis": "12 s at $0.35/s", "paid": true},
                                       // optional "value": 4.2 and "currency": "$" when amount has no plain number
      "options": [{"id": "approve", "label": "Approve"}, {"id": "decline", "label": "Decline"}],
      "recommend": "approve", "why": "The reveal needs real light"
    }
  ],

  "demos": [                           // one entry per demo round, newest last
    {
      "round": "r1",
      "slice": {"from": 10.8, "to": 21.6, "why": "Holds the drop and the PRISM reveal"},
      "script": "Bars 7–8 title tension; bar 9 drop; bars 9–10 mascot reveal; bars 11–12 data shot",
      "brief": "demos/r1/BRIEF.md",     // optional: the shared brief the builders got
      "items": [
        {
          "id": "A", "name": "Blueprint",
          "idea": "A drawing sheet that draws itself; cyan line on navy",
          "video": "demos/r1/A.mp4",      // plays in sync with the others
          "poster": "demos/r1/A.jpg",     // optional
          "sheet": "demos/r1/A_sheet.jpg",// optional contact sheet
          "method": "Code only (Remotion + SVG)",          // how it was made: code / image gen / video gen / 3D
          "cost": "≈0.4 s per frame; full film ≈ 25 min render",
          "risk": "Thin lines shimmer at 540p",
          "checks": "92% of hits on a beat",               // optional, from beatcheck
          "match": {"ref": "Ref A", "close": 15, "of": 20, "rows": []},  // optional: analyze_reference.py --compare
          "recommend": false,
          "live": "demos/r1/A/index.html", // optional: the same demo as a live page (references/live-demos.md)
          "params": [                      // optional: knobs under the live demo; the page's own params otherwise
            {"id": "speed", "label": "Speed", "type": "range", "min": 0.5, "max": 2, "step": 0.05, "value": 1},
            {"id": "accent", "label": "Accent", "type": "color", "value": "#ff3b30"},
            {"id": "grain", "label": "Grain", "type": "toggle", "value": true},
            {"id": "face", "label": "Type", "type": "select", "options": ["Plex", "Serif"], "value": "Plex"}
          ]
        }
      ],
      "recommendation": "C, with A's drawing vocabulary"  // optional
    }
  ],

  "cuts": [                            // animatics and review cuts, newest last
    {"id": "v1", "label": "Animatic", "video": "cuts/v1.mp4", "round": "r1",
     "offset": 0, "notes": "Boards timed to the track"}  // a cut is a version: a changed cut gets a new id
  ],

  "reports": [                         // optional: work the user should check, newest first
    {"id": "rep-1", "title": "Storyboard v2", "text": "What changed and why", "round": "r2",
     "before": "board/S04a_v1.png", "after": "board/S04a.png"}
  ]
}
```

Required: `title`, `brief.purpose`, `brief.format`, `timing.source`, `timing.duration`. Everything else may be
absent; the page hides a section with nothing in it. Ids are unique within their list; shot ids are unique
across the film. Scenes and shots are in time order and do not overlap.

**Treatment.** Notes on it target the brief with a text anchor whose `field` is `treatment.logline`,
`treatment.idea`, `treatment.arc.0.what` and so on (or an element anchor such as "Treatment · Hook"). Ask for its
approval as a decision card when the storyboard depends on it. `check` refuses non-text fields and an arc part
without `part` or `what`, and warns when `logline` or `idea` is missing or an arc part's times are out of order.

**Reference analysis.** A reference with `analysis` gets its own panel in the Brief tab: the video, a strip of
its shots (each as wide as it is long; a bar on its left edge marks a cut on the beat), the palette, and a stats
line. Clicking a shot seeks the video to it; "Note on this shot" makes a brief note with the element anchor
"Reference Ref A, shot 3". All paths must be in the board folder; `check` checks the sheet, every thumbnail and
the shot times, and warns when the reference's own path is not a video (the strip cannot seek).

`analysis.look` (written by analyze_reference.py) adds the shadow and highlight colours, the measured look as
lines of words (`look.words`), and a row of large stills and motion strips (`look.stills`, `look.strips`) that
open large and can be drawn on. A reference's `profile` is an object of text, one entry per quality ("grade",
"type", "motion", "ours"...), shown under it; each entry can be commented on. `check` checks the still and
strip paths and that every profile entry is text.

**Matched demos.** A demo item may carry `match`, the object `analyze_reference.py --compare` writes, with
`ref` set to the reference's label: `{"ref": "Ref A", "close": 15, "of": 20, "rows": [{"what": "blacks",
"ref": "0.15", "ours": "0.04", "close": false, "hint": "lift the blacks"}]}`. The card shows "Matched to Ref A:
15 of 20 measures close" and folds out the rows. `check` warns when `ref` is not the label of a reference.

**Inspiration.** The Brief tab's Inspiration section shows the `inspiration.styles` first, with `note`; "Show all"
opens the whole catalogue. Each card plays the style's 4-second preview (only cards on screen, about 30 frames a
second, none while the tab or the browser tab is hidden) and has Love / Maybe / No (`picks.styles`); "Surprise
me" writes a note that mixes two loved (or maybe) styles, anchored "Inspiration: A × B". The server serves the
catalogue at `/_styles/styles.js`; a static page has it inlined. Without the catalogue the section lists the
suggested ids. `check` warns about ids the catalogue lacks (the page skips them). `FILM_STUDIO_STYLES=<file>`
points board.py at another catalogue (tests).

**Live demos.** A demo item with `live` plays as a live page in a sandboxed iframe (scripts only, no same-origin
access) that follows the board's clock and the slice audio, like the videos; with both `live` and `video` the
tile has a Live / Video switch (Live first). Under a live tile the knobs (`params` from board.json, else those the
page reported) change the demo at once; Reset goes back to the defaults; "Save these settings" writes
`picks.tweaks`; "Note with these settings" opens a note that carries `params`, drawn on a still of the live frame.
`live` must be an .html page under `demos/`; `check` warns when it does not load `film-live.js`. A param has
`id` (letters, digits, `_ . -`), `label`, `type` (`range` with `min` < `max`, optional `step`; `color`, a hex
value; `toggle`, true/false; `select` with `options`, each a string or number or `{"value", "label"}`) and `value`, the default; at most 50.
Write labels in the board's language. The message
protocol is in `references/live-demos.md`.

**Cost gates.** A decision with `cost` is a gate before paid generation: the card shows the amount, the service
and the basis, and the Decisions tab adds up what was approved and what was asked. An option approves the spend
when its id is `approve` (or `approved`, `yes`) or it has `"approve": true`. The amount is read from `amount`
("≈ $4.20" gives 4.2 in $), or from `value` and `currency`; `"paid": false` marks a free step (shown, not added
up). `check` warns when a gate has no options, no approving option, no amount, an amount without a number, or no
service. `read` prints each gate as APPROVED or "not approved; do not spend until it is approved".

**Versions.** A shot's `v` starts at 1 and goes up by one each time its picture, text, motion, timing or frame
changes (with `"status": "revised"`). A cut never changes in place: a new cut gets a new id (v1, v2, …); a new
demo round is the next version of the demos. Notes remember the version they were made on, so the page can
say "made on v2, now v3" and compare the two. `board.py check` compares the board with the last round's copy
and warns when a shot changed without a new `v`.

## feedback.json (written by the page)

```jsonc
{
  "notes": [
    {
      "id": "n7", "round": "r1", "at": "2026-11-26T10:12:00Z",
      "by": "user", "who": "Mina",               // "user" or the agent's name; `who`: the reviewer's name, optional
      "target": {"kind": "cut", "id": "v3"},     // kind: shot | scene | demo | cut | decision | brief | fact |
                                                 //   report | change | timing | general
                                                 // a demo target also carries its round: {"kind":"demo","id":"A","round":"r1"}
                                                 // a shot target carries its version: {"kind":"shot","id":"S04a","v":2}
      "shot": {"id": "S04a", "v": 2},            // set by the server on a timed note: the shot under `t`, its version
      "t": 18.40, "frame": 552,                  // optional: the moment, in FILM time (a demo adds slice.from,
                                                 // a cut adds its offset); `read` also prints the video's own frame
      "t2": 20.10, "frame2": 603,                // optional: the end of a span ("this whole move")
      "region": {"x": 0.62, "y": 0.30, "w": 0.2, "h": 0.15},  // optional box on the frame, 0..1
      "markup": {                                // optional drawing on the frame; coordinates 0..1 of the picture
        "shapes": [
          {"n": 1, "type": "arrow", "color": "#ff453a", "points": [[0.2, 0.7], [0.55, 0.4]]},
          {"n": 2, "type": "rect", "color": "#ffd60a", "points": [[0.6, 0.2], [0.85, 0.5]]},
          {"n": 3, "type": "text", "color": "#ffffff", "points": [[0.1, 0.1]], "text": "slower"}
        ]                                        // type: pen | arrow | line | rect | ellipse | text | highlight
      },                                         // optional per shape: "width", the stroke as a fraction of the
                                                 // picture's width (0..1); at most 500 shapes, 20,000 points
      "anchor": {                                // optional: what exactly the note is about
        "type": "text", "field": "picture",      // selected words: the field they are in, and the quote
        "quote": "the subtitle is struck out", "prefix": "on paper; ", "suffix": " on the bar-8"
      },                                         // or {"type": "element", "label": "Timeline section Drop 1"}
                                                 // words across fields keep the quote with a "label" (the item)
                                                 // instead of a field; words or a click outside any board item
                                                 // make a "general" note whose anchor "label" names the tab and
                                                 // heading, with "view" the tab key
      "text": "Like [image #1]; the strike should follow (1). See [file #2]",
      "attachments": [                           // the files the text refers to as [image #n] / [file #n]
        {"n": 1, "kind": "image", "name": "ref.png", "path": "uploads/n7/1-ref.png", "size": 48211,
         "type": "image/png"},
        {"n": 2, "kind": "file", "name": "notes.pdf", "path": "uploads/n7/2-notes.pdf", "size": 90112,
         "type": "application/pdf"},
        {"n": 3, "kind": "image", "name": "drawing.png", "path": "uploads/n7/3-drawing.png", "role": "markup"}
      ],                                         // role "markup": the frame with the drawing on it, made by the page
      "parent": null,                            // a reply carries the id of the note it answers; a reply
                                                 // written by `fix` also carries "change": "c4"
      "status": "open",                          // root notes only, see "A note's life"
      "history": [                               // every status change, oldest first
        {"status": "fixed", "by": "Claude", "at": "…", "round": "r2", "change": "c4", "reply": "n9"}
      ],                                         // optional in an entry: "who" (the user's name), "change" (the
                                                 // ledger entry), "reply" (the note posted with the change)
      "rule": "The mascot lands on the snare",   // optional: the standing rule this note becomes once confirmed
      "params": {"speed": 1.4, "accent": "#0a84ff"},  // optional: the live demo's knobs when the note was sent
                                                 // from it ("Note with these settings"); at most 50 values, each a
                                                 // number, a string of at most 200 characters or true/false
      "param_defaults": {"speed": 1}             // optional: the demo's own defaults, sent when board.json has no
                                                 // params for it, so read can say what changed
    }
  ],
  "picks": {
    "demos": {"r1": {"choice": "C", "mix": "A's drawing vocabulary", "note": "", "at": "…", "round": "r1",
                     "attachments": []}},       // mix, other and note may hold [image #n] tokens too
    "decisions": {"d-ending": {"choice": "other", "other": "End on [image #1]", "note": "", "at": "…",
                               "round": "r1", "attachments": [{"n": 1, "kind": "image", "name": "end.jpg",
                               "path": "uploads/pick-decisions-d-ending/1-end.jpg"}]}},
                                                 // a pick's files live in uploads/pick-<kind>-<key>/
    "shots": {"S04a": {"status": "ok" , "at": "…", "round": "r1"}},   // "ok" | "change"
    "styles": {"riso-print": {"choice": "love", "note": "", "at": "…", "round": "r1"}},   // love | maybe | no
    "tweaks": {"r1:A": {"values": {"speed": 1.4, "accent": "#0a84ff"}, "at": "…", "round": "r1"}}
                                                 // saved live settings, keyed <demo round>:<demo id>; "defaults"
                                                 // too when board.json has no params for that demo
  },
  "rev": 12,                                     // goes up on every change; the page refreshes on it
  "seq": 27,                                     // the highest note number ever given; new ids continue after it
  "done": {"round": "r1", "at": "…"},            // set by the page's I'm done button
  "agent": {"name": "Claude", "state": "reading", "at": "…", "seen": {}}
                                                 // set by `wait`/`reply`: state "waiting" | "reading" | "working"; the page
                                                 // shows "away" when it goes stale; `seen` is what wait already printed
}
```

Style picks are saved with `PUT /api/picks/styles/<id>` (`{"choice": "love" | "maybe" | "no"}` or `{"clear": true}`);
the id must be in the catalogue or in `inspiration.styles`. Saved live settings use `PUT /api/picks/tweaks/<round>:<demo
id>` (`{"values": {…}}`, optional `"defaults"`); the round must be the current demo round and the demo must have
`live`. With board.json params the values are checked against them: a range is clamped (and snapped to its
step), a select must be one of its options, a colour must be hex, a toggle a bool, unknown names are dropped;
without them each value must be a number, a string of at most 200 characters or a bool. A note's `params` are
checked the same loose way.

A demo pick's `choice` is a demo id, or `"mix"` with the mix described in `mix`; a decision's `choice` is an
option id or `"other"`. So `mix` and `other` are reserved and `check` refuses them as ids.

### A note's life

| status | set by | means |
|---|---|---|
| `open` | user, new note | waiting for the agent |
| `doing` | agent (`reply --status doing`) | being worked on |
| `fixed` | agent (`fix`) | changed; the reply says what and where; waits for the user to check |
| `answered` | agent (`reply --status answered`) | a question, answered; waits for the user |
| `wontdo` | agent (`reply --status wontdo`) | not done, with the reason; waits for the user |
| `verified` | user (Confirm) | done; with a `rule`, it becomes a standing rule |
| `reopened` | user (Reopen) | not right yet; treated like `open` |

Only the user closes a note (Confirm); a user may also close their own open note at any time. Note ids are never
reused, not even after a round archived the note or the user deleted it (`seq` remembers the highest). `board.py round` archives verified threads and carries every other thread into the next round with its
whole history, so nothing open is lost. Older boards with `"resolved": true` read as `verified`, the rest as
`open`; the next write stores the new form and drops `resolved`.

The agent's `reply --status` may move a note to `doing`, `answered` or `wontdo` from anything but `verified`;
`fix` sets `fixed`. The page's Confirm (`verified`) works from `fixed`, `answered` or `wontdo`, and from `open`,
`reopened` or `doing` on the user's own note; Reopen works from `fixed`, `answered`, `wontdo` or `verified`.
A user's reply on a note that waits for them (`fixed`, `answered`, `wontdo`) does not reopen it, but `read`
shows that thread as needing the agent.

## ledger.json (written by board.py)

```jsonc
{
  "changes": [                                   // what the agent changed, newest last
    {"id": "c4", "round": "r2", "at": "…", "by": "Claude",
     "text": "Mascot reveal moved to the snare on bar 9 beat 2",
     "notes": ["n7", "n9"],                       // the notes this change answers
     "targets": [{"kind": "shot", "id": "S04a", "v": 3}],
     "evidence": ["board/S04a.png", "cuts/v3.mp4"]}  // files in the board folder that show it
  ],
  "rules": [                                     // standing rules: confirmed notes that later work must keep
    {"note": "n7", "text": "The mascot lands on the snare", "round": "r2", "at": "…",
     "targets": [{"kind": "shot", "id": "S04a"}]}
  ]
}
```

A rule is added when the user confirms a note that carries a `rule` (or, without one, the note's own text), and
removed if the note is reopened (or deleted). Its targets are the note's target and shot plus the targets of
the changes that fixed it, without versions. When a shot with a rule changes again (or a scene it names holds a
changed shot), `check` lists the rules to check again before the next round goes out: this is how a fix stays
fixed. A change's targets are the `--shots` given to `fix` at their current `v` (so bump `v` before `fix`);
without `--shots`, the shots the notes are on; without those, the notes' own targets.

## archive/{round}.json

`board.py round` writes the finished round's notes (all of them, as they stood), picks (style picks and saved live
settings included; the next round starts without them) and done, a copy of
`board.json` as it was (`"board": {…}`) and `"frames": {"S04a": "<sha1>", …}`, the hash of each shot's frame
file, so `check` also sees a frame redrawn under the same name. It also removes uploads in `uploads/_pending/`
older than an hour (the server removes those older than a day when it starts). The page uses the copies for its round switcher (show the board as it was in r1) and to
compare a shot's frame or a cut between rounds; `check` uses the last copy to find what changed.

## board.py commands

| Command | Does |
|---|---|
| `board.py new <slug> [--assets <files…>] [--root DIR]` | creates `.film-studio/<slug>/` in the current folder with a starter `board.json`, `context.md`, `.gitignore`, and copies the given files into `assets/` |
| `board.py check <board.json>` | validates the data and every path (the treatment, reference analyses, inspiration ids when the catalogue is there, live pages inside `demos/`, params, cost gates); compares with the last round's copy: shots changed without a new `v`, standing rules on changed shots, open notes whose target is gone; prints errors (must fix) and warnings (act on) |
| `board.py serve <board.json> [--port N] [--open] [--foreground]` | serves the page on 127.0.0.1 in the background, prints the address with its `#token=`; renders from board.json on every load; serves media and uploads with byte ranges so videos seek (an upload that is not a known media or text type, and any page or script, is only downloaded) |
| `board.py wait <board.json> [--timeout S] [--name N] [--each]` | blocks until the user presses I'm done, then prints everything new since the agent last looked (style picks, saved live settings as differences from the defaults, and new notes with their live settings); the page says the notes are read when I'm done is pressed. `--each` returns on every new note, pick, confirm or reopen, and the page shows the agent reading along |
| `board.py reply <board.json> <note id> <text or -> [--status doing\|answered\|wontdo] [--attach FILES…]` | posts an agent reply under a note and, with `--status`, moves the note on; `--attach` adds files (before/after images) |
| `board.py fix <board.json> <note ids> <text or -> [--shots IDS] [--evidence FILES…] [--rule TEXT] [--attach FILES…]` | the change for one or more notes (ids comma-separated; a pick whose note asked for the change is `pick:demos:<round>` or `pick:decisions:<id>`, marked `handled` with the change id): replies under each, sets them `fixed`, adds a ledger entry with the shots' current versions, all in one locked write; `--rule` is what the note becomes once confirmed |
| `board.py ledger <board.json> [--json]` | prints the changes by round and the standing rules |
| `board.py read <board.json> [--round R] [--all] [--json]` | prints the picks (with the style picks by love / maybe / no, saved live settings and cost gates), the done state and the threads that need the agent (open, reopened, doing), grouped by target in film order, with each attachment's path, the drawing's shapes and the quoted words; `--all` adds the rest (fixed, answered, wontdo, verified) |
| `board.py round <board.json> <name>` | archives the current round's feedback with a copy of board.json and its frame hashes, closes the verified threads, carries every other thread over with its history, leaves the ledger as it is, and sets `round` to the new name |
| `board.py build <board.json> --mode static [--out F] [--no-inline-audio]` | writes a standalone `board.html` (data, fonts, the style catalogue and the track inlined; media next to it; feedback and attached files kept in the browser with Download feedback.json) |
| `board.py import <board.json> <downloaded feedback.json>` | takes the file a static board downloaded: unpacks its attached files into `uploads/`, merges it into `feedback.json` (notes with their params; style picks and saved settings checked like the server checks them) (the old one is kept as `feedback.json.bak`) |
| `board.py stop <board.json>` | stops the server |
| `board.py example <dir> [--ffmpeg PATH]` | writes a small example board with a generated click track, a treatment, storyboard frames, demo posters, an inspiration list and a cost gate; with an ffmpeg (found as the media scripts find it) also two test demo videos and a cut |

`read` prints each attached file's path relative to the current folder (open images and the drawing composite
with your file reader), each drawing's shapes in words with their numbers, the quoted words or element, the
span (`t`–`t2`), "made on S04a v2 (now v3)", and at the end the standing rules and this round's changes; `--json`
holds the same (`threads[].messages[].attachments[].file`, `.markup.words`, `.composite`, `threads[].version`,
`rules`, `changes`). Without `--all` it shows the threads that are `open`, `reopened` or `doing`, and any other
thread (but `verified`) the user wrote in last. `reply --attach` and `fix --attach` copy files to
`uploads/<reply id>/` and add `[image #n]` / `[file #n]` tokens the text lacks.

`read --json` adds `styles` (`[{id, name, choice, note, at}]`), `tweaks` (`[{key, round, demo, name, values,
changed: [{id, value, default}], words}]`), per decision `cost` and `approved`, and per message `params`,
`params_changed` and `params_words`.

**Serving live demos.** Files under `demos/` are served without the page key, including pages, scripts, styles,
fonts and data (anywhere else a page or script is never served). A live page is served with a CSP that
sandboxes it (scripts only) and lets only this board frame it. The board's iframe loads it from
`/_live/<key>/demos/…`, a path with a key the server makes at start, so the demo's relative loads carry the key
and get CORS for the sandbox's opaque origin (fonts, images for a canvas that must stay readable for the still,
`fetch` of its own data); the same files without the key get no CORS. In a static board (`file://`) the frame
keeps its file origin so it can load its own scripts; browsers still refuse `fetch()` and CORS images there, so
a live demo that must also work in a static board loads only scripts, fonts and plain images (a canvas with a
plain image drawn on it cannot give a still there, so the note is drawn on a blank frame).

`import` matches notes by id when `at` and `by` agree too; a note it took in before (same `at`, `by` and
text) keeps the id it got then; a different note under an id this board already gave out gets the next free id
(its replies follow it). A static page gets `_feedback` (with `seq`, so its new notes continue after it),
`_ledger` and `_archive_rounds` (each with its `board` copy) inlined.

On the page, the Film tab plays the boards, every cut and the newest demo round's videos on one timeline (a
demo sits at its slice, so its look is seen between the shots around it); the Safe area button (G) draws the
action-safe and title-safe guides over every picture.

Python 3.8+, standard library only. MP4 playback needs Edge or Chrome (not a bare Chromium build without H.264).
