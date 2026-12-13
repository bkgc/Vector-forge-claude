# Changelog

## Unreleased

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
