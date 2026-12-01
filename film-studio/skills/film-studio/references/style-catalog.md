# Style catalogue

The inspiration catalogue: 30 original art directions that the board shows as small looping previews
(`assets/styles/styles.js`, one `draw(id, ctx, t, w, h)` per style). Read this when you choose the
directions for the style demos (step 4), when you write `inspiration` into `board.json`, and when you read
back the user's love / maybe / no picks.

## How to use it

- **Before the demos**, put 4–8 fitting ids in `board.json` as `"inspiration": {"styles": [...], "note":
  "why these fit"}`. The Brief tab shows those first; "Show all" reveals the rest. The user marks styles
  love, maybe or no (`picks.styles`); `board.py read` prints them.
- **Choose demo directions** from what the user loved, plus one you think fits better than anything they
  picked. A mix of two loved styles is a legitimate direction ("Riso print colour with Single line
  drawing"); the board's "Surprise me" proposes such mixes as notes.
- **A catalogue style is a starting point, not a template.** Build each demo for this film's idea, content and
  hit; borrow the style's palette logic, type and motion signature, not its preview content.
- **The previews are sketches** at 120 BPM: a 4-second loop of two bars with the hit on the bar-2
  downbeat (t = 2 s). They show the look and the motion signature only; the full-quality build is described
  below.
- `method` and `cost` on each style describe the **full-quality build**, not the preview:
  - `method`: `code`, `code+image` (code plus scans, photos or generated stills), `image/video gen`, or
    `3D`;
  - `cost`: `low` (code only; the full film renders in minutes), `mid` (some asset work, generated stills or
    heavy compositing), or `high` (3D renders or generated video; hours of rendering or paid generation per
    shot). Check paid generation with a cost gate (a decision with `cost`) before you spend.
- Every style keeps the skill's rules: no invented numbers, no copied logos or characters, no imitation of a
  named studio, film, brand or artist.

Each entry gives the idea, when it fits and when not, palette and type, the motion signature, and the
build. Hex values are the preview palette; adapt them to the brand.

## Editorial and type-led

### broadsheet · Broadsheet · 报刊版式

- **Idea:** a beautifully set newspaper page: serif headlines, hairline rules, columns filling on the beat.
- **Fits:** thoughtful brand films, reports, manifestos, interviews, a strong line of copy. **Not:** hype
  edits, products that must be seen, audiences that will not read.
- **Look:** newsprint `#f3efe6`, ink `#171513`, one red `#c8381f`. High-contrast text serif (OFL: Source
  Serif 4, Newsreader; Noto Serif SC for Chinese), small tracked sans kickers.
- **Motion:** lines rise out of a mask one beat apart; rules draw left to right; the key word turns red and
  is underlined on the hit.
- **Build:** code (Remotion, Motion Canvas or a canvas page). Real body copy from `facts` only. Low cost.

### beat-type · Beat type · 节拍字

- **Idea:** one huge word per beat, edge to edge; the message is the rhythm.
- **Fits:** teasers, social cut-downs, event openers, music pieces with short copy. **Not:** long copy, calm or
  premium tones.
- **Look:** black, off-white and one acid accent (`#e4ff3a`). A heavy grotesque, condensed, one weight.
- **Motion:** each word snaps in from about 118% in five frames with a one-frame smear; alignment changes
  every beat; the bar downbeat flips to the accent.
- **Build:** code; the work is the word list and its timing to the track (cut every word on a beat). Low cost.
  Keep each word on screen for at least four frames and the whole phrase readable in one pass.

### gallery-white · Gallery white · 展厅留白

- **Idea:** one object and a lot of air; museum-label type; daylight that slowly turns.
- **Fits:** premium products, craft, architecture, culture, quiet brand moments. **Not:** energetic music,
  dense information.
- **Look:** warm white `#f3f1ec`, ink, one clay accent `#b4846c`. Small italic serif captions, tiny tracked
  labels; never large type.
- **Motion:** long holds, one-second ease-in-outs, light and shadow drifting; captions change on the bar,
  no hard hits.
- **Build:** code+image: the object needs a real product photo or a clean 3D render (Blender) with soft
  area light; the layout and captions are code. Mid cost.

## Illustrative

### single-line · Single line · 一笔画

- **Idea:** everything drawn with one unbroken ink line; a spot of colour blooms on the hit.
- **Fits:** ideas and processes, warm human brands, founder stories, charming explainers. **Not:** hard data,
  busy scenes.
- **Look:** cream `#f1ead8`, ink `#1d1a17`, vermilion `#e0533a`. A light italic serif as marginal notes.
- **Motion:** the pen draws with an ease-in-out over a bar, the line boils on twos (12 fps), a flat blot
  pops in slightly off register on the downbeat, the tail erases at the end.
- **Build:** code: author the lines as SVG paths (drawn by hand in a vector tool or traced), animate
  `stroke-dashoffset` or path length, add a seeded boil. Low cost.

### paper-layers · Paper layers · 剪纸层叠

- **Idea:** cut-paper sheets stacked in depth, each casting a soft shadow on the one behind.
- **Fits:** sustainability, travel, community, family, storytelling for all ages. **Not:** tech precision,
  data, edgy tones.
- **Look:** sand, sun orange `#e2683c` and four teals from light to deep. A rounded humanist sans.
- **Motion:** layers rise back to front on eighth notes with a spring overshoot, parallax drift between hits,
  the key element lands on the downbeat.
- **Build:** code with a paper texture (a scan or a procedural fibre noise); real depth with a 3D camera and
  soft shadows if the budget allows. Low cost in code, mid in 3D.

### gouache · Gouache still life · 水粉静物

- **Idea:** matte, chalky painted shapes with wobbling edges, painted on one dab per beat.
- **Fits:** food and drink, lifestyle, children, cultural and seasonal campaigns. **Not:** corporate tech,
  cold premium.
- **Look:** paper `#ece2cc`, ochre, terracotta, green, deep blue. Hand-lettered or soft serif titles.
- **Motion:** stop-motion boil at 8 fps, objects pop in with a soft scale on beats, a brush swipe clears the
  frame.
- **Build:** code+image: painted textures (real gouache scans, or generated texture plates kept consistent
  with one style reference), shapes as masks in code. Mid cost; consistency of generated art is the risk.

### linocut · Linocut · 木刻版画

- **Idea:** a relief print: gouge marks, black ink and one red block, revealed by the roller, stamped on
  the beat.
- **Fits:** craft, food, heritage, social causes, weighty music. **Not:** sleek tech, luxury, airy tones.
- **Look:** paper `#efe6d2`, ink `#1a1714`, red `#b8322a`. Sturdy slab or grotesque capitals.
- **Motion:** a roller reveal in one beat, the red block thumps in on the downbeat (103% to 100% in four
  frames), the sheet slides away to the next print.
- **Build:** code+image: carve-mark vector art or scanned prints; ink and paper texture from scans; the
  printing motion in code. Mid cost.

## Graphic and geometric

### swiss-grid · Swiss grid · 瑞士网格

- **Idea:** a strict, visible modular grid; type and one red square snap between modules on the beat.
- **Fits:** corporate and B2B, architecture, engineering teams, clear information. **Not:** emotional or
  playful tones.
- **Look:** off-white, black, signal red `#e3241b`. One neo-grotesque (OFL: Inter, IBM Plex Sans; Noto Sans
  SC) in two weights, flush left.
- **Motion:** grid lines draw on sixteenths; elements move only along the grid with an expo-out snap; the
  downbeat changes the layout.
- **Build:** code; define the grid once and place everything on it. Low cost.

### primary-forms · Primary forms · 原色几何

- **Idea:** circle, square and triangle in primaries re-compose like a poster that keeps rearranging.
- **Fits:** education, culture, design-led brands, playful adult explainers. **Not:** photographic products,
  serious finance, luxury.
- **Look:** red, yellow, blue and black on warm grey `#ece6da`. A small, wide-spaced geometric sans.
- **Motion:** one shape moves per beat with a back-out overshoot, quarter turns; the composition thumps on
  the downbeat and reverses.
- **Build:** code; design the key compositions as stills first, then animate between them. Low cost.

### riso-print · Riso print · 孔版印刷

- **Idea:** two fluorescent spot inks on uncoated paper, halftones and honest misregistration.
- **Fits:** culture, events, creative teams, indie products, young and warm brands. **Not:** luxury,
  finance, anything glossy.
- **Look:** paper `#f4efe4`, fluoro pink `#ff5c8a`, blue `#3255a4`, their multiply overprint. Chunky
  grotesque capitals and a small monospace.
- **Motion:** each ink prints on its own beat and slides into near-register; dots punch on the downbeat;
  the sheet feeds out; grain on twos.
- **Build:** code: separate ink layers, multiply blending, a halftone shader or dot grid, paper grain.
  Low cost.

### moire · Moire field · 莫尔干涉

- **Idea:** two sets of fine rings slide over each other; the interference pulses with the tempo.
- **Fits:** music visuals, science and tech themes, openers and transitions. **Not:** long text holds,
  flicker-sensitive viewers, small screens.
- **Look:** black and off-white, one red point. A monospace label in a small box.
- **Motion:** the second pattern jumps to a new centre on every beat (expo-out), the widest offset and a
  one-beat inversion on the downbeat.
- **Build:** code (canvas or a shader). Render at full resolution and check the encode: fine lines alias
  and compress badly, so test the delivery bitrate early. Low cost.

### tile-system · Tile system · 图块系统

- **Idea:** simple Truchet tiles turn in waves and keep drawing new continuous paths; a system, not a picture.
- **Fits:** brand systems, identity reveals, transitions, platforms and connection. **Not:** human stories,
  scenes that need a subject.
- **Look:** cream, deep green `#1e3a34`, orange `#f26a3d`. A bold geometric sans inside one tile.
- **Motion:** a diagonal wave of quarter turns every two beats, tiles staggered by a 1/32 delay with a
  back-out; the downbeat flips the palette for a beat.
- **Build:** code; a tile set of 4–6 motifs drawn in the brand's shapes. Low cost.

## Photographic and collage

### paper-collage · Paper collage · 纸本拼贴

- **Idea:** torn paper, halftone photos, tape and one bold label, slapped onto kraft board one piece per beat.
- **Fits:** culture and music, community and team stories, archives. **Not:** sleek launches, finance.
- **Look:** kraft `#cfbc98`, paper white, black halftone, blue, red, yellow. Typewriter serif or bold
  grotesque on cut labels; one label per shot.
- **Motion:** each piece slaps on a beat from 122% with a quick settle and a shrinking shadow; positions
  boil on twos; pieces are pulled off in reverse.
- **Build:** code+image: the user's photos (or licensed ones) cut out and halftoned; paper and tape from
  scans; motion in code. Mid cost.

### contact-sheet · Contact sheet · 印样选片

- **Idea:** a photographer choosing: film strips, a gliding loupe, a grease-pencil circle, a push into the
  chosen frame.
- **Fits:** team and people films, photography, archives, case studies, stories about choosing. **Not:**
  projects without good photography, very fast cutting.
- **Look:** sheet white, film black, warm greys, grease-pencil red `#d8301f`. Small condensed sans edge
  marks.
- **Motion:** a slow loupe glide, the circle closes exactly on the downbeat, a cubic push-in until the frame
  fills the screen, then a pull back.
- **Build:** code+image: real photos (the user's team, products or places) in a strip layout; the push-in
  needs each chosen photo at full resolution. Mid cost.

### photocopy · Photocopy zine · 复印小志

- **Idea:** black toner on cheap paper; every beat a new copy generation, blacker and more crooked.
- **Fits:** music, subculture, grassroots messages, raw behind-the-scenes, social. **Not:** premium and
  corporate, colour-led brands.
- **Look:** paper, toner black, the copier's pale green light. Heavy grotesque blown up until it fills in;
  typewriter for notes.
- **Motion:** hard stutter (no easing) on every beat, a scan-light sweep on bars, a two-frame negative flash
  on the downbeat.
- **Build:** code+image: photos thresholded to one bit, toner speckle and edge darkening as overlays.
  Low cost.

## 3D and material

### soft-clay · Soft clay · 软黏土

- **Idea:** chunky matte clay shapes bounce, squash and stretch on the beat; tactile and friendly.
- **Fits:** consumer apps, kids and family, food, friendly onboarding. **Not:** serious finance or health,
  luxury, data.
- **Look:** warm putty background, coral, mustard, sage. A rounded bold sans.
- **Motion:** parabolic bounces locked to beats, squash on contact and stretch in flight, sympathy squash
  when the big piece lands on the downbeat.
- **Build:** 3D (Blender with a subsurface clay material and fingerprint bump, or a code 3D engine with
  baked lighting); real stop-motion if the budget allows. High cost: render time and modelling.

### frosted-glass · Frosted glass · 磨砂玻璃

- **Idea:** warm colour light behind sheets of frosted glass; panes glide over and soften what they cover.
- **Fits:** software and UI stories, wellness, calm modern brands. **Not:** gritty or handmade tones; overuse
  reads as a template.
- **Look:** warm grey, amber, coral, teal; avoid the purple-blue gradient tell. A clean grotesque in dark ink.
- **Motion:** inertial glides (cubic out, about a beat), panes staggered by an eighth, the front pane lands on
  the downbeat; colours drift underneath.
- **Build:** code with real blur (CSS `backdrop-filter` or a WebGL blur pass); render time grows with blur
  radius. Mid cost.

### liquid-chrome · Liquid chrome · 液态金属

- **Idea:** heavy letters in polished chrome on black, reflecting a warm horizon; a specular sweep on the hit.
- **Fits:** music releases, fashion, automotive and hardware launches, bold titles. **Not:** warm human
  stories, sustainability, modest tones.
- **Look:** black, chrome greys, a warm horizon band `#e9d9bf`. Ultra-bold or extended grotesque; small
  tracked caps.
- **Motion:** letters unfold on sixteenths with a back-out, reflections drift, one sharp sweep in six frames
  on the downbeat.
- **Build:** 3D: extruded type in Blender or three.js with an HDRI environment (CC0, e.g. Poly Haven) and a
  metallic material. High cost: look development and render time.

### iso-blocks · Iso blocks · 等距方块

- **Idea:** a small isometric world built block by block; the tallest piece rises on the hit.
- **Fits:** platforms, infrastructure, how-it-works explainers, logistics, B2B. **Not:** emotional stories.
- **Look:** warm paper, terracotta, sand, teal, deep ink, three shades per hue. A friendly geometric sans.
- **Motion:** blocks drop on sixteenths with a springy landing, back to front; the key block lands on the
  downbeat; everything sinks away at the end.
- **Build:** code (2D isometric with depth sorting) or a 3D engine with an orthographic camera. Low cost.

## Data and diagram

### data-editorial · Data editorial · 数据新闻

- **Idea:** newsroom chart craft: a calm grid, bars in sequence, one annotated moment carries the story.
- **Fits:** results, reports, impact, investor and leadership films with real figures. **Not:** films
  without real numbers: never invent data for the look.
- **Look:** paper `#f7f5f0`, ink, warm grey, one red. A bold serif headline, a small sans for axes, tabular
  figures.
- **Motion:** baseline first, bars on eighths with expo-out, the key bar on the downbeat, then its annotation.
- **Build:** code (D3 scales in any engine). Every value from `facts`, with its qualifier. Low cost.

### living-diagram · Living diagram · 活体图解

- **Idea:** a system diagram that comes alive: nodes grow from a hub, links draw, signals travel on the beat.
- **Fits:** software, AI and data platforms, workflows, org structures. **Not:** consumer emotion; it goes
  cold without a human element.
- **Look:** night `#10161c`, pale line `#c9d3da`, amber signal `#ffb547`. Lowercase monospace labels.
- **Motion:** nodes pop outward on sixteenths with a back-out, links draw outward, pulses run on beats, the
  hub fires on the downbeat.
- **Build:** code; lay out the real system (from the user's diagram), not a decorative network. Low cost.

### contour-map · Contour map · 等高线地图

- **Idea:** the story as terrain: contours rise ring by ring, a dashed route reaches the summit on the hit.
- **Fits:** journeys, milestones, roadmaps, outdoor and travel, company histories. **Not:** fast hype,
  product close-ups.
- **Look:** paper `#ece5d5`, brown contours with index lines, water, a red route. Spaced italic serif caps
  for place names.
- **Motion:** contours appear outer to inner on sixteenths, the route draws over a bar and arrives on the
  downbeat, a slow drift.
- **Build:** code; real terrain from open elevation data (check its licence) or invented terrain, never a
  real map product's style. Low cost.

## Cinematic

### slatted-light · Slatted light · 百叶光影

- **Idea:** widescreen and low-key: warm light through blinds on a dark wall, a leaf shadow, the blinds open on
  the hit.
- **Fits:** drama, premium brands, documentary, reflective moments. **Not:** bright products, dense
  explainers, small phone screens.
- **Look:** dark wall, warm light `#e8b878`, 2.39:1 letterbox, grain. Light sans in wide-tracked capitals.
- **Motion:** slow, nearly still drifts and one decisive light change with an expo-out on the downbeat; dust
  in the beam; 24 fps grain.
- **Build:** image/video gen or a real shoot (a lit set with practical blinds), or a 3D interior with
  volumetric light; titles composited in code. High cost; keep generated shots consistent with one
  reference still per scene.

### title-sequence · Title sequence · 片头字幕

- **Idea:** opening-titles language: graphic match cuts (a line becomes a gap, a horizon, a point).
- **Fits:** openers, launches, chapter cards in longer films, bold brand stories. **Not:** content that needs
  footage or explanation.
- **Look:** cream, near-black, one red. Small tracked sans credits, one heavy condensed title.
- **Motion:** hard cuts on beats, one graphic move per shot (expo-out), every cut matches the previous shape,
  the title on the downbeat.
- **Build:** code; storyboard the match cuts as pairs of stills first. Low cost.

### golden-8mm · Golden 8mm · 金色八毫米

- **Idea:** home-movie warmth: low sun over tall grass, gate weave, grain, a splice flash where reels join.
- **Fits:** founder and family stories, nostalgia, food and travel, human moments. **Not:** futuristic tech,
  precise product shots.
- **Look:** amber sky, deep brown ground, warm-white highlights, rounded gate corners. Small italic serif
  captions.
- **Motion:** sway on a two-beat period, 18 fps weave, a two-frame splice flash and a cut to closer framing
  on bar downbeats.
- **Build:** image/video gen or real footage (the user's own is best), graded warm, with weave, grain, gate
  and splice flashes in code or an editor. High cost if generated.

## Playful

### sticker-sheet · Sticker sheet · 贴纸墙

- **Idea:** die-cut stickers with fat white borders slap on one per beat, then peel away.
- **Fits:** social, consumer apps, events, youth and community brands. **Not:** serious, premium or sensitive
  subjects.
- **Look:** cream with a dot grid, yellow, blue, green, pink, red. Rounded heavy sans, short words.
- **Motion:** each sticker slaps from 150% with an elastic back-out and a settling twist; the big one
  squashes on the downbeat; peel-off in reverse.
- **Build:** code; draw the sticker set in the brand's shapes (no emoji or third-party characters). Low cost.

### notebook-doodle · Notebook doodle · 笔记本涂鸦

- **Idea:** ballpoint on squared paper: a word, a circle, an arrow, a star highlighted on the hit, a page
  turn.
- **Fits:** explainers, education, onboarding, planning, startup stories. **Not:** luxury, cinematic drama.
- **Look:** squared paper, ballpoint blue `#2546a8`, highlighter yellow, a red margin. Real handwriting,
  never a novelty font.
- **Motion:** strokes at hand speed with ease-in-out, boil on twos, the highlighter snaps in on the downbeat,
  a page turn clears it.
- **Build:** code with hand-drawn SVG strokes (drawn on a tablet or traced from paper). Low cost.

## Technical

### blueprint · Blueprint · 工程蓝图

- **Idea:** a technical drawing that draws itself: construction lines, compass arcs, hidden lines, dimensions.
- **Fits:** engineering, hardware, architecture, R&D, how-it-is-made films. **Not:** lifestyle, emotional
  stories.
- **Look:** blueprint blue `#14375e`, pale line, one warm yellow for dimensions. A technical monospace or
  narrow engineering sans in a title block.
- **Motion:** construction lines on sixteenths, compass sweeps with a cubic ease, dimensions and callouts on
  the downbeat.
- **Build:** code from real drawings or CAD exports (SVG/DXF) of the user's product; no fake dimensions:
  show values only from `facts`, otherwise letters. Low cost.

### terminal · Terminal · 终端

- **Idea:** the film is a command line: lines type themselves, a progress bar fills on the beat, an ASCII
  sphere turns.
- **Fits:** developer tools, infrastructure, security, AI and data products. **Not:** non-technical audiences,
  warm consumer brands.
- **Look:** near-black, warm white, dim grey, amber `#ffb000`; avoid the green-on-black cliché. One
  monospace (OFL: JetBrains Mono, IBM Plex Mono), one size.
- **Motion:** typing at a steady rate, one line per beat, the cursor blinking in half beats, the amber
  state on the downbeat, a clear screen to reset.
- **Build:** code; real commands or the product's real output, never fake metrics. Low cost.

### cad-wire · CAD wireframe · 线框建模

- **Idea:** a modelling viewport: a wireframe part orbits in 45-degree snaps, then extrudes with its edge
  loop selected.
- **Fits:** hardware and product design, manufacturing, engineering software. **Not:** consumer emotion,
  fashion, food.
- **Look:** viewport grey `#e4e6e3`, wire black, selection orange `#ff6a13`, axis colours. Small UI
  monospace labels.
- **Motion:** the view snaps every beat with an expo-out, the extrusion lands on the downbeat with a
  back-out, then retracts.
- **Build:** 3D (three.js `EdgesGeometry` or Blender Freestyle) from the user's CAD model or a simple
  stand-in; no copied UI of a real CAD product. Mid cost.
