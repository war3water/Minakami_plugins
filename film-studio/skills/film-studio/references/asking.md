# Asking the user: question cards they answer by looking

Read this before you put questions on the board, in the first round or any later one. The questions are
decision cards in `board.json` (`decisions`). The user answers them on the board in one pass, with a click
where they can and words where they want, and you read them back with `board.py read`.

## When to ask, and when to build

Ask first, and wait for the answers before building, when the answer changes the film:

- whom it is for and where it plays;
- what it must say;
- what the pictures can be made from (their footage, image or video generation, budget);
- a look the user cannot name ("cool", "cinematic", "premium").

Build straight away when the request settles these. Smaller open points (an end-card wording, 16:9 only or
also 9:16) ride along as cards next to the pictures, with your default already built in.

Ask once: every open question of this step on the board together, never one by one in the chat. In the
chat, say in a line or two that the questions are on the board, and which one matters most.

## Write each card for a newcomer

The reader is smart but new to the film work. They have not read this conversation, and they came to decide.
A card fits on one laptop screen with its options in view.

- **Title**: the question itself, in plain words ("Which kind of 'cinematic' fits the lab?").
- **`plain`**: what is at stake for the film, in a sentence or two. Name what changes for the viewer, not how
  you would build it.
- **Options**: two to four, each with what it changes in one line, its gain and its catch ("Real lab
  footage: the most convincing; needs half a day of shooting"). The page adds Other with its own text box.
- **One recommendation** (`recommend`, `why`): what this option gains over the others for this film, and
  what weakens it if you know.
- **`more`**: anything only a careful reader wants (cost arithmetic, history). It folds away. Nothing that
  could change the choice goes there.

Spell out every technical word where it appears (aspect ratio, 9:16, B-roll, LUT), or leave it out. Write in
the user's language.

## Show the options

A film choice is usually a visual one, so most cards need a picture for every option rather than more words.
Give each option its own `figure` (and a short `caption` saying what to look at); the board then shows the
options as tiles the user picks by looking, opens any of them large, and dims the others once one is picked.

| The question | What each option shows |
|---|---|
| The look ("cinematic", "cool", "premium") | the film's key moment as a quick still in that look |
| How the pictures are made (footage, code, generated) | the same shot made each way, or the closest honest stand-in, labelled |
| Format (16:9, 9:16, both) | one layout mock per format with the title and safe area |
| Music direction | 5–10 seconds of each direction, made or found under a free licence |
| Voice (none, draft voice, a hired voice) | a few seconds of each on the opening line |
| The ending, a key shot | the last frame or the key frame of each version |

- Make every option's picture with the same care, the same size and the same subject: the recommended option
  is not bigger, brighter or first by design. The point is a fair choice.
- Quick means minutes, not hours: a still from a small live page or an SVG, at the film's aspect. It need not
  be final, but it must show the difference truly. Label a stand-in as one ("generated look: stand-in made with
  code").
- When one method can be shown finished and another only as a stand-in (no footage, no generation tool), the
  card leans toward the finished one. Bring them level: render the stand-ins at the same finish, in the same
  framing and grade, or put the difference in words on each tile ("this is what code makes; with your footage
  the subject would be real"), so the user chooses the method and not the better picture.
- Sound options (music directions, voice reads) are WAV files: the reduced ffmpeg some machines carry has no
  m4a muxer. Trim and fade them in numpy when it lacks `afade`.
- When one method can be shown finished and another only as a stand-in (no footage, no generation tool), the
  card leans toward the finished one. Bring them level: render the stand-ins at the same finish, in the same
  framing and grade, or put the difference in words on each tile ("this is what code makes; with your footage
  the subject would be real"), so the user chooses the method and not the better picture.
- Sound options (music directions, voice reads) are WAV files: the reduced ffmpeg some machines carry has no
  m4a muxer. Trim and fade them in numpy when it lacks `afade`.
- A picture that only repeats the words is noise; leave a card text-only when the words make the choice plain
  (a yes or no on the treatment, an end-card wording).
- Put the pictures in `board/ask/` and look at each card in a headless-browser screenshot before you send the
  link: the tiles read at their size, captions match, nothing overflows at phone width.

## Read the answers back

`board.py read` prints each pick, the Other text, the notes and any drawing on a picture. A pick is the
answer even when its note pulls a little another way: act on it and mention the note. When an Other answer
or a note can be read two ways, ask one direct question naming both readings. Then build the round the
answers call for, and close the cards you acted on with a reply that says what you did.
