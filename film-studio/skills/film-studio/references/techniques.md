# Techniques: how the pictures are made and how they move

Read this in step 1 when the request names or implies a way of making a film (hand-drawn, frame-by-frame,
anime, cut-out, collage, stop-motion, 3D, footage, generated video), in step 4 when you choose the demos'
methods, and before you build a shot in a technique this film hasn't used yet.

## Take the method from the style, not from the tool

A look is a construction:
- how many layers make a frame;
- what kind of line, and where the detail sits;
- how the texture lies;
- how often the drawing changes.

Study the target style for that construction. With a reference film, `analyze_reference.py` measures how often
frames change. A run of 20–30 consecutive frames side by side shows the holds, the smears and the flash frames.
Then name the method before you build, in a sentence the user can check, for example: "hazy photo plates; the
character in flat cel paint on twos; flash frames on ones; grain over everything". The tools then serve that
method.

A tool's default is a look too. One generated painting per frame gives even detail everywhere, airbrushed
shading and a coloured rim light, which viewers read as "AI art" whatever the prompt said. Use a single
generated image as the finished frame only when the target style really is one painted image.

## When the request asks for a technique you don't have

"Hand-drawn sequential frames" delivered as cut-outs moved by code is a different film, even when it is faster
to make. When the request names or clearly implies a technique your current tools don't cover, tell the user
in plain words:
- what the technique takes;
- what you can build now;
- the difference they would see.

Then either build the missing pipeline (often a script and one test shot), or agree a substitute with them, on
a card with a picture of both when you can. A substitute the user didn't agree to costs a whole round when they
spot it.

## The techniques

A film can mix them. The table says what each one looks like and what it takes here.

| Technique | Looks like | Build it with | Cost and risk |
|---|---|---|---|
| **Motion design** | Type, shapes, diagrams, UI, data | Live pages (`live-demos.md`), Remotion and similar engines, SVG | Cheap to change, deterministic; reads as graphics, not as drawing |
| **Cut-out / puppet** | Drawn parts moved on pivots, a camera over flat layers | Layers in a live page or engine; parts cut from one drawing | Consistent and cheap; reads as puppetry. Right for explainers and graphic films, wrong when the user asks for drawn animation |
| **Limited animation** | Key drawings held for several frames, camera and effects moving on ones over the holds, a few in-betweens on fast moves (the anime and TV look) | Drawings or sprite sheets; `scripts/drawn.py` for holds and beat locks | Medium cost; the holds must be designed as poses |
| **Full frame-by-frame** | A new drawing every one or two frames | Drawing sequences or sheets per action; `drawn.py` | The most alive and the most expensive; keep it for the actions the film is about |
| **Rotoscope / traced motion** | Realistic weight and timing in a drawn line | Drawing over footage, a 3D blocking or a pose video, frame by frame | Needs a motion source with the right action and camera |
| **2.5D / parallax** | Flat layers moving in depth, a camera travelling through a picture | Layers at depths in a live page, three.js or an engine | Cheap depth; ruined by layers cut badly at their edges |
| **3D** | Modelled objects, product shots, built spaces | Blender or three.js | Slow to set up, fast to vary; the look depends on the shading |
| **Footage and photo plates** | Real places and people, or photo-real generated ones | The user's footage, generated plates; `compositing.md` for adding drawn or generated elements | The plate fixes the camera and the light; everything else must match it |
| **Collage and flash** | Torn paper, photo cut-outs, single-frame flashes, type as image | Layers and masks in code, scanned or generated textures | Easy to overdo; give the flashes a rhythm (`reference-video.md` measures one) |
| **Generated video** | Filmic motion from a still or a prompt | An image-to-video service the user approved (`art-resources.md`) | Hard to keep on model; best for short shots started from an approved still; check every frame and the service's terms |

## Progressive: the cheapest thing that sells each shot, built up in passes

**Per shot.** Choose the cheapest technique that sells each shot, and spend the expensive one where the film's
idea lives: the hero action, the key moment, the character's signature move. A held drawing with a moving
camera can carry a quiet shot; the moment the film is about may need full animation. Write each shot's
technique into its `motion` field, so the cost of the film is visible on the storyboard.

**Per technique, in passes.** Build each pass and look at it before the next one, so a mistake is caught while
it is still cheap:

1. **Layout:** the space, the camera, the entrances and exits (`storyboard.md`, Continuity).
2. **Key poses:** the story told in still drawings, timed to the music as a pose test.
3. **Breakdowns:** the drawings that decide how it moves between the keys.
4. **In-betweens:** the drawings in between.
5. **Clean-up:** the final line.
6. **Colour.**
7. **Composite and grade.**

Put the pose test on the board before the in-betweens are drawn: a key that changes afterwards redoes them all.

**A new technique starts with one test shot:** one action, start to finish, at final quality, with its cost
measured. That test is the demo for the method, and the user judges the technique on it before the film
depends on it.

## Drawn animation: timing

- **Ones, twos and threes** mean a new drawing every 1, 2 or 3 frames at 24 fps:
  - twos are the usual rate for character animation;
  - ones suit fast actions, smears and anything the camera tracks;
  - threes and long holds suit a limited, graphic feel.
- **Holds read as poses.** Keep something moving on ones under a held drawing, such as the camera, the
  background, grain or an effect, so the frame stays alive (a moving hold).
- **Pose to pose:** plan the key poses first, then the breakdowns. An action has three parts:
  - anticipation before it;
  - the action itself;
  - follow-through and a settle after it.
- **Spacing:** drawings bunch up near the key poses (slow in, slow out) and spread out in the fast part. On a
  very fast move, one smear or multiple-image drawing beats three clean ones.
- **On the music:** the contact (a foot lands, a hand hits, an object lands) is the drawing locked to the
  beat, with the anticipation before it. `drawn.py time --lock` puts a named drawing on an exact bar, beat or
  time.
- **Faces:** expressions change pose to pose on holds; mouth shapes on twos follow the voice.

## Sprite sheets and drawing sequences

Generation tools and artists often deliver an action as one sheet of cells. `scripts/drawn.py` turns sheets or
folders of drawings into animation:
- `slice`: cut the cells, key out the background (grey and vignetted ones included) and drop stray objects;
  one scale and one anchor for the whole sequence keep the drawn motion true;
- `audit`: an audit sheet with an onion-skin row, flagging empty or cut-off cells, size and anchor jumps,
  leftover background and style drift;
- `time`: an exposure sheet of which drawing shows on each frame, with ones, twos, holds and drawings locked
  to bars or beats;
- `preview`: the sequence over a plate or a colour with the music, to judge the timing.

Habits that save rounds:
- **One action per sheet, drawn from the model sheet** as reference (`characters.md`). A longer action
  continues from the previous sheet's last cell, so the two join.
- **Ask for a plain background and only the props the action needs.** Extra props and grey backgrounds still
  arrive, so audit every sheet.
- **Read the audit:** its flags come in two kinds.
  - CERTAIN flags (an empty cell, a cut-off figure, a size jump) get fixed: redraw the cell, or use `--erase`
    or `--crop`.
  - LOOK flags get judged in the onion-skin row.
  - A DROP flag means `slice` removed separate pieces. Effect marks and flying props come back with
    `--keep all` or `--keep min-area`; junk from the prompt stays dropped.
- **Look at every cell yourself** before it goes into a shot: anatomy, held props, and start and end poses that
  join the neighbouring shots. The audit flags the measurable problems, not these.
- **Use one exposure sheet:** check that every lock line in `time`'s output lands on its frame, and hand its
  JSON to the live page or engine, so the build shows the same drawing on the same frame as the preview.
- **Keep the sheets, prompts and seeds** in `assets/gen/`, so an action can be redrawn.

## Frames built from layers

For a stylised film, build each frame the way the finished film will be built, storyboard frames included:
plate, characters, props, type, texture and effects as separate layers. Each layer can then be fixed alone,
characters stay on model because they come from their sheets, and the frame looks made rather than generated.
A storyboard frame painted in one generation shows a film nobody can build shot by shot.
