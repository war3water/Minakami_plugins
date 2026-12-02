# Putting elements into one scene

Read this when a shot combines elements from different sources: a drawn or generated character in a photo or
video plate, a product render on footage, a 3D object in a drawing, figures added to a crowd.

A stack of layers is not a scene. Each element has to share the space, the light and the camera of the plate,
or the eye reads it as pasted on. That holds even when the mix is the style: an animated character in a real
room is already the impossible part, so everything else about it should behave as real.

## For every element

1. **Scale from a measurement.** Find something of known size near where the element stands, at the same depth:
   - a door is about 2 m;
   - a counter 0.9–1.1 m;
   - a queue stanchion about 0.95 m;
   - a chair seat about 0.45 m;
   - floor tiles count well.

   Size the element against it; further back, it shrinks towards the horizon line. Judged by eye, the size can
   easily be off by a factor of two.
2. **Ground contact:**
   - the feet on the floor at that depth;
   - a contact shadow under them (dark, tight, soft at the edges);
   - a cast shadow in the plate's light direction;
   - a reflection on glossy floors, counters and glass.
3. **Relight:**
   - the plate's ambient colour on the shadow side;
   - the key light from the plate's direction;
   - a rim where the plate has light from behind;
   - haze lifting the blacks of distant elements as much as it lifts the plate's.
4. **Occlusion and depth order:** whatever stands in front, such as a counter, a register, a railing or a
   person, masks the element. Composite from far to near.
5. **One finish over the whole frame:** the same black level, colour cast, grain, blur and compression on every
   layer, applied once after the composite, not separately per layer. Match the plate's focus: an element at a
   blurred depth is blurred.
6. **A physical reason to be there.** The cashier stands behind the register, the queue follows the stanchions,
   the customer comes in through the door that exists. Ask how they got there and why there, before you place
   them.

## Plates

- **Cover a location from several angles:** a wide, a reverse angle, a close shot, each made with the first
  as reference. The scene can then cut like a scene instead of one surveillance wide. Keep the props, the light
  and the time of day the same across them.
- **Leave room for the action:** the floor they walk on, the counter they lean on, the door they come in by.
- **Keep a clean plate for each shot,** without the added elements, so a fix needs no new plate.
- **Moving a part of the plate** (a drawer that opens, a door that swings) is an element too. Cut along the
  object's own edges rather than a rectangle, fill the hole it leaves, and give the moved part its new light
  and shadow. Otherwise it reads as a pasted box.

## Check

Look at the composite at full size and at thumbnail size, and ask whether anything looks stuck on. Two quick
tests: view it in greyscale to compare values, and compare the element's darkest black with the plate's. The
continuity pass (`storyboard.md`) checks the same scene across neighbouring shots.
