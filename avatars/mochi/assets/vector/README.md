# Mochi Classic Vector

Mochi remains its own avatar. These are the ten legacy Mochi performances rebuilt
as editable geometry, separate from Jaeger's mascot rig. The original and enhanced
videos remain selectable, unchanged, elsewhere in this same pack.

- `source/mochi-face.js`: shared eye, mouth and shape definitions.
- `source/mochi/cell_*.js`: the ten authored mathematical performances, with
  measured pose timing and cleaned-up geometry.
- `source/mochi-scenes.js`: the complete clip registry.
- `pairs.json`: one-to-one mapping of all ten video clips to named vectors,
  with hashes for each original video and the compiled vector asset.
- `classic.json`: portable `vector-clip/v1` drawing data. Canvas paths, gradients,
  transforms and pose timing; no pixel frames, video samples or executable code.

Rebuild from the JaegerAvatar checkout with `node scripts/build_vector_performances.mjs`.
Use `--check` to verify reproducibility. This also refreshes the Studio's static
math copies used by the existing 3D comparison and exported embedded consumer.
Edit the pack source, not those generated app copies.

The source originated in JaegerAvatar's procedural Mochi study. The original
reference videos are `../classic/cell_<row>_<column>.mp4` from this directory
(the pack-relative location is `assets/classic/`). Their conversion provenance
is recorded in `assets/classic/conversion.json`; the imported originals and
hashes remain under the pack's `sources/` and `avatar.yaml`.

The runtime draws at the requested display resolution, keeping the source's
24 fps pose timing and 16.708333-second performances. Each named action plays
once and returns to rest; replacement and Stop cancel the previous action.
It uses the same screen/video stream as other appearances. These performances
are not phoneme tracks or a new live speech rig. Mochi's other representations,
including its existing live face, remain independently selectable.
