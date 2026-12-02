# Art resources and tools

Read this in step 1, before you ask the user anything. The question is: what will the pictures be made with?
The answer shapes the demos, the cost and the licences.

## Decide in this order

1. **The user said.** The request names its tools, art or purpose ("use our product renders", "make the
   characters with image generation", "only code, no AI art", "we have a 3D model"): use exactly that setup,
   and check it works (the files open, the tool runs) before you plan around it.
2. **The user did not say, and their background tells you.** Look at the project and the conversation: brand
   assets, photos, 3D files, an earlier film's source, a configured image tool. Propose the setup that uses
   what they have, and confirm it in the bundled question.
3. **Nothing tells you.** Ask directly, in the bundled question: which image or video generation they can
   use (and on whose account), which art they can supply (logos, photos, product shots, footage, characters),
   and whether generated art is acceptable for this film (some companies forbid it in external material).
4. **There is no art and no preference.** Recommend that the demos span the methods, so the user picks the
   method together with the look:
   - **pure code**: vector and procedural motion, type, diagrams, code-built 3D; fully controllable,
     deterministic, no rights questions, best for data, product logic and abstract ideas;
   - **code plus generated images**: generated characters, textures, backgrounds or product scenes, animated
     and composited in code; richer pictures, slower to iterate, needs consistency work across shots;
   - **code plus generated video**: generated clips for live-action-like or cinematic shots, cut and
     finished in code; most "filmic", least controllable, check the service's terms for commercial use.
   Say which one you would recommend for this film and why.

## Check what is installed

Look before asking, and tell the user what you found in one line. Typical checks:

- ffmpeg (PATH, or inside a project's `node_modules`, e.g. `ffmpeg-static` or Remotion's compositor);
- Node.js and an existing render project (`remotion`, `@motion-canvas`, `@revideo`, `manim`, a Blender file);
- Blender (`blender --version`), for physically rendered plates;
- image generation the user already uses: an agent CLI with image generation (for example Codex's image
  tool), an OpenAI-compatible image endpoint the user runs locally, or an image tool in your own runtime;
- video generation the user has access to (ask; it is rarely on the machine).

Never send the user's private material to an outside service without their yes. Prompts for generated art
describe the picture, not the user or their company, unless the user agrees.

## Using generated art well

- Fix a character or product look once and generate every shot from it, so it stays the same across the
  film. For characters this means a model sheet with a written spec, drawn in one hand for the whole cast
  (`characters.md`).
- The generator's default look (even detail, airbrushed shading, coloured rim light) is not the film's style.
  Build frames from layers in the target style's construction (`techniques.md`).
- Generate at the size the film needs, or larger; check edges, hands, text and logos in every image (generated
  text is usually wrong: set text in code instead).
- Keep every prompt, seed and output in the board folder (`assets/gen/`) and log the tool and its terms in
  `credits.md`, so a shot can be regenerated and its rights checked later.
- Art that must move (blinks, lip shapes, poses, a whole action) needs frames made to match: same framing,
  same light. Ask for an action as a sprite sheet and clean it with `scripts/drawn.py` (`techniques.md`).
