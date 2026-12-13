# Changelog

## Unreleased

- **Worlds** (`scripts/vfenv.py`): `background` specs (depth, haze, scene, role) with seamless `ridge` skylines (pines, round trees, bushes, rocks, houses, spires, cumulus clouds) and twinkling `scatter`; every part and ridge piece is exported on its own (`<name>_pieces/` + `<name>_pieces.json`); background and scene lint (contrast by depth, haze, seams, busy textures, loop timing, layer order). `tileset` specs: a 2 x 3 tile source cut into the 47 blob-autotile cases with variants, atlas PNG and SVG, one SVG per tile, bitmask lookup, Unity Rule Tile rules, a demo map and seam lint.
- **Scenery generators** (`scripts/vfgen.py`): `ground`, `foliage`, `tree`, `rock`, `masonry` (bricks, blocks, shingles, flagstone, cobble, planks), `decor`, `window`, `door`, `water`, `fence`, `crops`, `building` (with chimney smoke) and `prop` (barrel, crate, pot, sack, lamp, sign, well, stump), with animatable sway, ripples, smoke and light. Parts take `clip_box`.
- **Chibi kit** (`scripts/vfkit.py`, `vectorforge.py kit`): SpriteForge's kit redrawn in vectors, with the same slots, pieces, 24 presets, 5 monsters and animation timing.
- **Interiors** (`scripts/vfinterior.py`, `interior` specs): a room kit drawn in vectors, with 9 floor patterns and 8 wall patterns that tile with no seam, a 47-case room border autotile, and 28 pieces of furniture in 3/4 view (beds, sofas, shelves, kitchen, bathroom, doors, windows, lamps, plants). The clock, plants, lamps, TV, stove, sink, bath and window are animated. Exports an atlas at several sizes with pivots, Rule Tile rules and animation lists, one SVG per piece and a demo room. The Unity importer builds a looping clip for each animated prop.
- Examples: a furnished house interior, a forest scene in six parallax layers plus a waterfall and fireflies, a grass tileset, props, a village, a farm, seven kit characters and three kit monsters.

### 0.1.0 (first version)
- **Vector core** (`scripts/vfcore.py`): paths (lines, cubic curves), affine transforms, linear and radial gradients, clip groups, nonzero and even-odd fills, an SVG writer (still and SMIL-animated) and an anti-aliased rasteriser to PNG at any size. Only Pillow is needed.
- **Vector font** (`scripts/vffont.py`): upper and lower case, digits, punctuation and Spanish accents, with weight, italic, outline and shadow.
- **Renderer** (`scripts/vectorforge.py`): the SpriteForge spec model in design units. Parts with pivots and parents, 17 shape types plus `bevel`, `gradient` and `text`, `shade` and `gloss`, animated shape fields, tracks (`x`, `y`, `rot`, `sx`, `sy`, `skew`, `opacity`, `fade`, `visible`, `variant`, `cool`, `shade`, `erode`, `delay`) with eased keyframes, `durations`, `from` + `flip_x` / `reverse` / `pingpong`, `sheen`, particles, `recolors` that re-render the shading, `effects` (flash, silhouette, outline_only), `layers`, `drop_shadow`, `nine_slice`, `export_scales`.
- **Outputs**: PNG sheet + Aseprite-style JSON, SVG sheet, a self-playing SVG per animation, one SVG per frame, PNG per single-frame state, GIFs, a preview with a 9-slice stretch test, variant and layer sheets, extra sizes.
- **Lint**: palette, pure black and white, art at the edges, baseline, volume, timing, Unity block, character genre checks, UI states and transitions, VFX core, fast-in / slow-out and dissipation.
- **Picture tracing** (`scripts/vftrace.py`): `vectorize` and the part `image` field turn a PNG into editable vector shapes.
- **Unity** (`unity/`): the SpriteForge importer adapted for smooth art (Bilinear), clips from SVG frames for Vector Graphics, Canvas Scaler presets, runtime components (bar, bob, equipment, hitstop, parallax, UI transition, VFX) and additive and scroll shaders. `install-unity` copies them.
- **Examples**: slime, humanoid, robot, top-down hero, isometric mage, potion, gem, imported orb, six UI elements and six VFX.
- Tests with golden hashes and CI.
