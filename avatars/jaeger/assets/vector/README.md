# Jaeger square performances

Ten vector performances adapted from Mochi Classic Vector, owned by Jaeger's
pack. Mochi keeps its original video and vector appearances unchanged.

The authoring source in `source/` is a deliberate copy of Mochi's mathematical
recreation, with a square 360×360 layout: the large eyes keep their geometry,
the display adds 20 units above them, and explicit mouth groups move down by
90 units. Mouth details, tongue, bubbles and kiss effects move as groups.
Pong and the speedometer centre themselves as the face transforms. Timing and
clip IDs match the Mochi source. The source filenames retain their original
clip IDs for comparison, while the runtime identity remains Jaeger.

Rebuild: `node scripts/build_vector_performances.mjs --jaeger` from the repository
root; add `--check` to verify it. `classic.json` is data-only vector drawing data.
No source code is executed when the pack is selected. All live Jaeger
representations reference this asset through `render.performance_asset`.

Named actions play once. Stop cancels them; speaking returns to the live rig
so these performance mouths cannot freeze speech animation. The live rig has
matching large eyes and vertical spacing, and still drives phoneme lip sync.
All views use the normal screen/video output pathway. `ink_colors` identifies
neutral artwork ink that follows the live face colour. Hearts, tongue and
other authored coloured details keep their own palette. Additional expression
contours and colour modes are in `rigs/mascot.json`, not in renderer code.

Provenance: adapted from JaegerAvatar's Mochi pack v0.4, vector asset SHA256
`5d14db8f42f6ac3fb54cb35791068a2afc21ad83f1ac85b454521e1eaabfb111`.
This is a layout adaptation of cleaned-up vector artwork, not a claim that the
original raster videos and the vector versions are pixel-identical.
