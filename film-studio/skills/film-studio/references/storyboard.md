# Writing the storyboard

Read this in step 3. A good storyboard lets the user see the film before it exists: every shot's picture,
words, motion and timing, against the music or the voice.

## Start from the one idea

Write the film's one idea in a sentence before any shot ("DFS = depth-first search turned into a way of
working"; "this charger makes the car the battery for the house"). Every scene serves it; a scene that
doesn't is cut. Then fit a story arc to the timing:

| Film | Arc that usually works |
|---|---|
| Music-driven motion piece / team or brand film | Hook in the first 3–5 s → set-up during the intro → the big reveal on the first drop → chapters through the body → the strongest image on the biggest hit → a calm ending that restates the one idea |
| Product launch teaser (15–45 s) | Problem or tension → the product revealed on the hit → 2–3 benefits shown, not listed → name and call to action held at least 2 s |
| Explainer with voiceover | The viewer's problem → why it is hard → how it works in 3 steps, each a picture → proof (a fact from `facts`) → what to do next |
| Cinematic trailer | World → disturbance → rising stakes in faster cuts → title on the biggest hit → button (a last short beat) |
| Social cut-down (6–15 s, 9:16) | The payoff image in the first second, then the reason; readable without sound; text inside the safe area |

## The world's rules

Every film has a world, and the audience believes it as long as it keeps its own rules. Write those rules into
the treatment's `world` field when the film bends reality: a surreal, absurd,
satirical or fantastical film.
- **What may be impossible:** the gag, the magic, the one thing this world allows. The user decides how far it
  goes; it is part of the style.
- **What stays physical and causal:** space, gravity, entrances and exits, cause and effect, who can see what.

"Absurd" is not "anything goes": the absurdity lands because everything around it behaves. Give every gag a
cause and an effect a viewer can follow without sound. Keep the level of absurdity steady across the film,
unless a change is the point of the film.

## One picture per shot

- Each shot is built around one image that carries its idea (a mechanism, a symbol, a product in use, a face).
  Words label the picture; they never replace it. If you cannot name the picture, the shot is not designed
  yet.
- At most about three ideas on screen at once; generous space; no wall of text. Hold any text long enough to
  read twice (about 1.5 s minimum for a short line; a figure at least 1.5 s after it lands).
- Choose pictures for the audience: a gear train for transmission design, file icons for a document tool, a
  real product angle for a product. Abstract shapes only when the idea itself is abstract.
- Repeat a visual motif across the film (a tree, a line, a shape) so the chapters feel like one film.

## Timing with music

How the picture sits on the music is a choice of expression, made for this film and this user. Take it from
the brief and the request, write it into the storyboard, and tell the user why it suits the film.

- Music-driven pieces (a launch teaser, a trailer, a sizzle) often cut on downbeats and change shots on a
  regular phrase (every 2 or 4 bars): primary hits on downbeats and drops, secondary moves on the snares,
  small staggers (type-on, ticks) on 1/16 notes.
- Brand, concept and documentary-style films often do the opposite: shots breathe across the bar lines,
  cuts follow a movement, a phrase or a line, and only a few moments lock to the music (the reveal, the end
  card). A cut a little against the beat can build tension; a long hold can carry more than a cut.
- A moment meant to hit lands on its beat or accent frame, or a frame early; a film matching a reference
  that cuts ahead of the beat can take that lead as its house feel. The strongest image is complete on that
  frame: full size, full colour, then it settles. A picture that grows or fades into a hit over several
  frames reads as late.
- `scripts/beatcheck.py` shows where the visual hits of a render sit against the grid. Read it against the
  choice: nearly every hit on a beat suits a beat-driven teaser and would be wrong for a film meant to
  breathe.
- Calm sections (breakdowns, intros) get slow moves and fewer cuts; builds get acceleration; drops get the
  reveals.
- For voiceover, cut at the end of a line or on the stressed word; the picture shows what the line says at
  the moment it says it.

## Shot fields

Write each field so a builder could make the shot without asking:

- `picture`: what we see, concretely (subject, composition, shot size and camera angle for live-action-like
  shots: wide / medium / close-up, eye level / low / top-down);
- `text`: every on-screen string exactly as it will appear, in the first language; translations live in the
  build's strings files later;
- `motion`: camera and element motion with its timing ("slow push-in; the strike lands on 7.38 s");
- `hit`: what lands on which beat, if anything;
- `transition`: into the next shot (hard cut by default; a match cut, wipe or morph when it carries meaning);
- `facts`: the ids of every figure the shot shows;
- `frame`: the storyboard frame, when drawn.

## Continuity

Shots drawn one at a time contradict each other: a character comes in from the left in one shot and from the
right in the next, a door appears that wasn't there, a prop moves. Give each scene a model of its space, and
make the frames from it.

- **A layout per scene:** a small floor plan or a wide master frame showing:
  - the entrances and exits;
  - where the fixed props stand;
  - where the camera is for each shot;
  - which way the action moves across the screen.

  Keep the camera on one side of the action line unless a cut across it is meant.
- **Each frame from the one before:** draw a shot with the previous shot's frame (and the layout) as its
  reference. Then where people stand, what they hold, the light and the costume carry over.
- **A continuity pass before the round:** walk the storyboard pair by pair and flag every change between
  neighbouring shots that has no reason in the story. That covers the entry or exit point, screen direction,
  a prop's place, the number of doors or people, the light, the time of day, the costume. Fix them or make
  them deliberate.

Elements from different sources in one frame also need to share its space: `compositing.md`.

## Drawing frames

Give every shot a frame, and make it look like a still from the finished film: the user reads a storyboard
of grey outlines as "nothing has been made yet", and a storyboard of real stills as "this is my film". Draw in
the look of the demo you recommend (its palette, type, texture and light), at the film's size, with the
shot's real text in its real place. Pick the fastest method that reaches that:

- **A still from the recommended demo's live page or engine** (default): reuse its drawing code with the
  shot's content, and render the frame at the shot's key moment
  (`scripts/render_live.py <page> --stills S01a=24,S01b=96 --out board`). A demo page covers only its slice:
  give the recommended one a film-length twin (the same engine with the whole timeline) for frames outside
  it, which later also renders the full-motion preview. The truest preview, and the frames,
  the demos and later the build stay one look.
- **A designed SVG** at the film's size, in the demo's palette and type, when the shot needs a picture the
  demo code does not draw yet.
- **A frame built from layers**, for illustrated, mixed-media and live-action-like films when the user agreed
  to generated or drawn art: the plate, the characters from their model sheets (`characters.md`), the props,
  the type and the texture, put together the way the film will be (`techniques.md`). One generated painting
  per frame drifts from shot to shot and reads as AI art; use it only when the style truly is a painted
  image.
- Mark the motion on the frame with an arrow or a second faint position when it matters.

Grey line sketches are for one case only: a shot that waits on the user's own footage or photos, labelled
as a placeholder for it. Keep frames at the film's aspect, named by shot id (`board/S04a.png`), and look at
each one before publishing: the text fits inside the safe margins, the picture reads at thumbnail size, and
it would not look out of place in the film. After the user picks a style, redraw them in the picked style.

## Checks before the round

- The arc fits the timing: the biggest picture on the biggest hit, no scene starting mid-phrase.
- Every on-screen number is in `facts`, with its qualifier; every `rule` in `facts` is respected.
- The total text is readable at the film's pace; no shot holds more than its picture can carry.
- The continuity pass is clean, and every gag keeps the world's rules.
- Every frame passed your own look first: characters on model with correct anatomy (`characters.md`),
  added elements sitting in the scene (`compositing.md`), no stray artifacts.
- `board.py check` passes with no warnings you have not acted on.
