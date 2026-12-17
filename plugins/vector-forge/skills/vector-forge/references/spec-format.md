# VectorForge spec format

A spec is one JSON file. Coordinates are **design units** (fractions allowed), origin top-left, y down. The PNGs are rasterised from the vectors at `scale` pixels per unit; the SVGs keep the design units in their `viewBox`.

```json
{
  "name": "slime",
  "size": [32, 24],
  "margin": [3, 6, 3, 1],
  "scale": 8,
  "export_scales": [16],
  "palette": {"$base": "sweetie16", "$ramps": {"jelly": {"base": "#38b764", "steps": 5}}},
  "outline": {"color": "0", "width": 0.8},
  "parts": [ ... ],
  "animations": { ... },
  "recolors": {"fire": {"jelly0": "1", "jelly2": "2"}},
  "effects": {"flash": true},
  "layers": {},
  "unity": {"ppu": 32, "pivot": [0.5, 0.05]},
  "character": {"genre": "platformer", "role": "enemy"}
}
```

## Top level

| Key | Meaning |
|---|---|
| `name` | file prefix for every output (letters, digits, `_`, `-`) |
| `size` | `[w, h]` of the art in design units |
| `margin` | safety room around the art: a number or `[left, top, right, bottom]`. The cell is `size + margin` |
| `scale` | pixels per unit for the PNGs. Default: the cell's longest side becomes about 256 px. A cell is at most 2048 px |
| `export_scales` | more PNG sizes, each written to `x<N>/` with `N` pixels per unit |
| `palette` | colours, see *Palette* |
| `outline` | `{"color": "0", "width": 0.8, "mode": "part" \| "sprite"}` or a colour string. Omit for no outline |
| `parts` | the drawing, see *Parts* |
| `animations` | see *Animations*. Without it the sprite has one `idle` frame |
| `recolors` | `{"variant": {"from key": "to colour", ...}}`: extra sheets drawn with swapped palette keys |
| `effects` | `{"flash": true \| colour, "silhouette": true \| colour, "outline_only": true \| colour}` |
| `layers` | `{"layer": ["part", ...]}`: those parts leave the base sheet and get their own synced sheet. A layer named `shadow` is exported the same way |
| `unity` | `{"ppu": N, "pivot": [x, y]}`. `ppu` is in design units (multiplied by `scale` for the texture); `pivot` is normalised, `[0.5, 0]` = bottom centre |
| `target` | `"mobile"` or `"pc"`: scale preset, see *Mobile and PC* |
| `nine_slice` | `[left, top, right, bottom]` borders in design units |
| `drop_shadow` | `{"color": "0@0.5", "offset": [0, 1]}`: a copy of the art drawn behind it |
| `ui` | marks a UI element: `{"role": "button" \| "panel" \| "bar" \| "fill" \| "icon" \| "cursor" \| "banner", "reference_resolution": [w, h]}` |
| `vfx` | marks an effect: `{"blend": "additive" \| "normal", "layer": "front" \| "back", "energy": bool, "impact": bool}` |
| `character` | `{"genre": "platformer" \| "topdown" \| "isometric" \| "brawler" \| "mobile", "role": "player" \| "enemy" \| "npc", "equipment": bool}` |

## Palette

```json
"palette": {
  "$base": "sweetie16",
  "$ramps": {"skin": {"base": "#e0a070", "steps": 5, "hue_shift": 0.12, "value_range": 0.38}},
  "steel": "#8d93a8",
  "glass": "#73eff7aa"
}
```

- `$base`: `sweetie16` or `pico8` (keys `0`–`f`), or `forge` (named ramps: `g*` grass, `l*` leaves, `s*` stone, `w*` wood, `r*` roof, `a*` water, `k*` skin, `m*` metal, `o*` gold, `c*` red, `b*` blue, `p*` purple, `d*` dirt, `n*` bone, `e*` goblin, `ink`, `shadow`, `wh`). `vectorforge.py palettes` lists them.
- `$ramps`: hue-shifted ramps; `skin` with 5 steps gives `skin0` (darkest, coolest) … `skin4` (lightest, warmest). The base may be a palette key. `vectorforge.py ramp "#hex"` prints one.
- Any other key adds a colour (`#rgb`, `#rrggbb`, `#rrggbbaa`, or `transparent`).

**Colours** anywhere in a spec: a palette key, `#hex`, `[r, g, b(, a)]`, `transparent`, or `key@0.4` (the colour with its alpha multiplied by 0.4).

**Paints** (`fill`, `stroke`) may also be gradients:

```json
{"linear": [x1, y1, x2, y2], "stops": [[0, "c"], [0.5, "4"], [1, "3"]]}
{"radial": [cx, cy, r], "stops": [[0, "c"], [1, "9@0"]]}          // [cx, cy, rx, ry] for an ellipse
{"ramp": ["jelly4", "jelly2", "jelly0"], "dir": "t"}               // spread across the shape's box
```

Gradient coordinates are in the shape's own coordinates (before the part moves).

## Parts

Parts are drawn in list order (first = behind).

| Key | Meaning |
|---|---|
| `id` | unique name, used by tracks, layers and lint (`head`, `shadow`, `sword`...) |
| `parent` | another part; this part follows its parent's movement, rotation, scale, opacity and erosion |
| `pivot` | `[x, y]` joint the part rotates and scales around (default: the canvas centre) |
| `shapes` | list of shapes |
| `variants` | list of `{"shapes": [...]}`; the `variant` track picks one (facings, blinks, frames of a flame) |
| `outline` | `false` to skip the spec outline for this part |
| `opacity` | constant opacity multiplier |
| `mirror`, `mirror_axis` | also draw the shapes mirrored around x = `mirror_axis` (default the centre) |
| `ramp` | ordered colour keys (`["c", "4", "3", "2", "1", "f"]`) used by the `cool` and `shade` tracks |
| `particles` | a particle emitter, see *Particles* |
| `erode_seed`, `erode_grain` | pattern and hole size of the `erode` track |
| `image` | trace a picture into shapes: `{"path": "assets/ref.png", "box": [x0, y0, x1, y1], "colors": 8, "smooth": 0.5, "detail": 1.0, "pixel_art": false}` |

## Shapes

Every shape has a `type` and may have:

- `fill`, `stroke` (paints), `width` (stroke width, default 1), `opacity`
- `rule`: `nonzero` (default) or `evenodd` (overlapping sub-paths make holes)
- `cap`, `join`: `round` (default), `butt`/`square`, `miter`/`bevel`
- `outline: false`: this shape is not outlined
- `shade`: `true` or `{"dir": "tl", "light": key, "dark": key, "amount": 0.28, "mid": 0.45}`: a lit-to-shadow gradient across the shape (only on flat fills)
- `gloss`: a number (opacity) or `{"opacity": 0.45, "size": 0.42, "dir": "tl", "color": "c"}`: a soft highlight clipped inside the shape
- `transform`: `{"rotate": deg, "scale": s | [sx, sy], "skew": deg, "translate": [x, y], "origin": [x, y]}`

| type | fields |
|---|---|
| `rect` | `box: [x0, y0, x1, y1]` |
| `roundrect` | `box`, `radius` (number or `[tl, tr, br, bl]`) |
| `ellipse` | `box` |
| `circle` | `center`, `r` |
| `polygon` | `points: [[x, y], ...]`; `smooth: true` (+`tension`) for a closed curve through the points, or `radius` for rounded corners |
| `line` | `points`, `width`, colour in `stroke` (or `fill`); `smooth: true` for a curve |
| `path` | `d`: SVG path data (`M L H V C S Q T A Z`, absolute and relative) |
| `star` | `center`, `r`, `inner`, `points` (5), `rot` (−90 = point up), `round` (0..1) |
| `ring` | `center`, `r`, `inner` (radius of the hole) |
| `arc` | `center`, `r`, `start`, `end` (degrees, 0 = right, clockwise), `width`, `round` (round ends) |
| `sector` | `center`, `r`, `start`, `end`, `inner` (0 = pie slice, > 0 = ring segment) |
| `capsule` | `points: [[x0, y0], [x1, y1]]`, `width`: a limb with round ends |
| `blob` | `center`, `r`, `lobes` (6), `jitter` (0.14), `squash` (y scale), `spikes` (count or list of angles), `spike_len`, `seed`, `rot` |
| `smear` | `center`, `r`, `inner`, `start`, `end`, `taper`: a tapered crescent along a swing arc |
| `wave` | `box`, `amp`, `period`, `phase`: a filled band whose top edge is a sine wave (water, grass edges) |
| `bevel` | `box`, `radius`, `size` (lip), `fill`, `light`, `dark`, `inset` (pressed), `stroke`, `width` |
| `gradient` | `box`, `colors` (or `from` + `to`), `direction` (`vertical`/`horizontal`), `radius` |
| `text` | `text`, `pos` or `center`, `size` (cap height), `fill`, `weight`, `align`, `spacing`, `italic`, `outline` (colour), `outline_width`, `shadow` (colour), `shadow_offset`. The font covers A–Z, a–z, digits, punctuation and Spanish accents (`ÁÉÍÓÚÜÑ ¡¿`) |

**World generators** (one shape, many curves; all are seeded, so the same `seed` gives the same art):

| type | fields |
|---|---|
| `ridge` | seamless skyline across the canvas: `base`, `amp`, `seed`, `octaves`, `bottom`, `fill`, `shade` (colour or `true`), `highlight`, `highlight_width`, `pieces` / `trees` `{shape: pine\|round\|bush\|rock\|house\|spire\|cloud, spacing, jitter, height, width, sink, fill, highlight, shadow, seed}`, animatable `sway` |
| `scatter` | specks that wrap sideways: `box`, `count`, `fill`, `bright`, `size`, `period`, `shape` (`dot` \| `window`), animatable `phase` (twinkle) |
| `ground` | `box`, `ramp`, `base`, `patch`, `strength`, `seed` |
| `foliage` | `center`, `r`, `density`, `squash`, `specks`, `sway` |
| `tree` | `base`, `kind` (`round` \| `pine` \| `bush`), `r`, `height`, `leaves`, `bark`, `clumps`, `sway` |
| `rock` | `center`, `r`, `squash`, `facets`, `moss`, `cracks`, `ramp` |
| `masonry` | `box`, `kind` (`bricks` \| `blocks` \| `shingles` \| `flagstone` \| `cobble` \| `planks`), `size`, `ramp`, `mortar`, `gap`, `missing`, `chip`, `moss`, `dir`, `nails` |
| `decor` | `box`, `kind` (`tuft` \| `flower` \| `pebble` \| `sparkle`), `count`, `spacing`, `colors` |
| `window`, `door` | `box`, `lit`, `arch`; door `open`, `knob` |
| `water` | `box`, `shape` (`pond` \| `rect`), `lobes`, `jitter`, `bank`, animatable `phase` (ripples) |
| `fence` | `start`, `length`, `kind` (`rail` \| `picket` \| `stone`), `height`, `spacing` |
| `crops` | `box`, `plant` (`sprout` \| `leafy` \| `wheat` \| `carrot` \| `pumpkin` \| `flower`), `soil`, `colors`, `spacing`, `sway` |
| `building` | `box`, `roof`, `wall`, `wood`, `stone`, `wall_kind` (`planks` \| `blocks` \| `bricks` \| `timber`), `roof_height`, `chimney`, animatable `smoke`, `door_at`, `door_width`, `door_open`, `arch`, `windows`, `lit` |
| `prop` | `at`, `kind` (`barrel` \| `crate` \| `pot` \| `sack` \| `lamp` \| `sign` \| `well` \| `stump`), `size`, animatable `lit` |

A part may also have `clip_box: [x0, y0, x1, y1]`: a fixed window its shapes move inside (water streaks, scrolling panels).

**Animated shape fields.** Any shape field can change over an animation: `{"keys": [[0, a], [1, b]], "ease": "smooth"}` or `{"values": [one per frame]}`. Use it for a flame's `seed`, a wave's `phase`, a ring's `r`, a bar's `box`.

## Particles

```json
"particles": {"count": 14, "origin": [24, 24], "angle": [0, 360], "speed": [1.2, 3], "drag": 0.12,
              "gravity": 0.12, "life": [3, 6], "start": [0, 1], "colors": ["c", "4", "3"],
              "size": [0.6, 1, 1.4], "shape": "dot" | "streak" | "star", "floor": 40, "spread": 0,
              "wrap": false, "seed": 3}
```

Positions are in canvas units; `life` and `start` are in frames; colours run hot → cool with age; `wrap: true` makes a seamless loop.

## Animations

```json
"animations": {
  "idle":   {"frames": 4, "fps": 6, "tracks": {"body": {"sy": [1, 0.98, 0.96, 0.98]}}},
  "walk":   {"frames": 8, "fps": 10, "tracks": {"leg": {"rot": {"keys": [[0, 20], [0.5, -20]], "ease": "smooth"}}}},
  "attack": {"frames": 5, "durations": [60, 60, 160, 80, 120], "loop": false, "tracks": {...}},
  "walk_left": {"from": "walk", "flip_x": true},
  "shine":  {"frames": 8, "fps": 12, "sheen": {"color": "c", "width": 3, "opacity": 0.6}, "durations": {"7": 1500}}
}
```

| Key | Meaning |
|---|---|
| `frames`, `fps` | frame count and speed |
| `durations` | ms per frame (a list), or holds on top of `fps` (`{"2": 160}`) |
| `loop` | default `true`; a looping animation wraps from the last frame to the first |
| `tracks` | `{"part": {"property": value, ...}}` |
| `from` | copy another animation, then apply `flip_x`, `reverse`, `pingpong` and any keys given here |
| `sheen` | a diagonal light band sweeping across the art (`color`, `width`, `opacity`, `direction` `/` or `\`) |

**Track properties**: `x`, `y` (offset in units), `rot` (degrees around the pivot), `sx`, `sy` (scale around the pivot), `skew` (degrees), `opacity`, `fade` (0..1, removes opacity), `visible` (0/1, stepped), `variant` (index, stepped), `cool` (0..1 along the part's `ramp`), `shade` (ramp steps, +1 darker), `erode` (0..1 holes eaten out of the part), and `delay` (frames this part lags, for follow-through).

**Track values**: a constant; a list with one value per frame; keyframes `[[t, v], ...]` with `t` from 0 to 1; or `{"keys": [...], "ease": "linear" | "smooth" | "in" | "out" | "step", "delay": 1}` / `{"values": [...]}`. A `delay` inside one property delays only that property.

### Gameplay events

Character sheets (any sheet with an `idle` or `stand` animation plus other actions) get `meta.animator`, the Animator layout the Unity importer builds, and `meta.events`, a list of `{"tag", "frame", "name"}`. Events are filled in automatically: `strike` on the attack frame that reaches furthest forward (`attack`, `slash`, `punch`, `kick`, `combo`, `bite`, `smash`…), `spawn` on `shoot`, `cast`, `throw` and `spell`, `hit` on the first frame of `hurt` and `death`, `ground` on the last death frame and `takeoff` on frame 1 of `jump`. Actor specs keep their own `meta.actor.events`. Add or move events in the spec; they win over the defaults for that animation:

```jsonc
"events": {
  "attack": [{"frame": 3, "name": "strike"}, {"frame": 1, "name": "swing_sfx"}],
  "cast":   [{"frame": 4, "name": "spawn"}]
}
```

Animation names decide the Animator role: `idle`, `walk`, `run` (and `stand`, `move`, `sprint`) are locomotion driven by `Speed`; a direction suffix (`_down`, `_up`, `_left`, `_right`, `_side`, diagonals, `N`/`S`/`E`/`W`) groups clips into one state per action; looping actions become bools (`Stun`, `Block`); non-looping ones become triggers (`Attack`, `HeavyAttack`); and `death` / `die` becomes the `Dead` bool.

### Hurtboxes, hitboxes and footprints

Every frame of a character sheet gets `hurtbox: [x, y, w, h]` (cell pixels, top-left origin): the body without thin parts such as weapons, ears or smears. It stays the body of the animation's first frame during attacks and follows each frame in locomotion, jumps and deaths. Frames from each `strike` event (and the next one) get `hitbox`: the opaque pixels past the body's front edge, or an area half the body's size just ahead of it. Floor props in interior atlases get `footprint`, the bottom band of the sprite in its pixels, which the Unity importer turns into the physics shape.

## Recolours and effects

- `recolors` re-renders the sprite with palette keys swapped, so gradients, `shade` and `gloss` built from those keys follow. `#hex` entries are swapped after drawing.
- `effects.flash` (white by default) and `silhouette` (very dark by default) fill the sprite with one colour; `outline_only` draws only contours. Each writes `<name>_<effect>_sheet.*` cell for cell with the base sheet.

## Normal maps

`"normal_map": true` (or `{"bevel": 3, "relief": 0.35, "strength": 1.6}`; also in the game style, or `render --normals`) writes `<name>_sheet_normal.png` next to each sheet and `<name>_atlas_normal.png` next to interior and scenery atlases. Height comes from the distance to the silhouette edge (`bevel`, 0.5-8 design units) mixed with the colour's brightness (`relief`), then Sobel slopes (`strength`). The map is worked out at about two pixels per design unit and smoothed back up to the sheet's size, so the bevel looks the same at any `scale` and edges stay soft like the art. Repeating floor, wall, ground and platform pieces get no bevel on their border, so tiles stay seamless. Flash, silhouette, shadow and UI sheets get none. The Unity importer imports them as normal maps (Bilinear, no compression) and sets them as the sheet's `_NormalMap` secondary texture for URP 2D lights.

## Game style (`game_style.json`)

A style file shared by every asset of a game. It is picked up automatically from the spec's folder or up to three folders above; `"style": "<path>"` names one, `"style": false` ignores it. Keys: `name`, `palette` (used by plain specs that set none; generators keep their own palettes), `unity` (merged under the spec's `unity`; its `ppu` also applies to actors and to `magic` when they set none), `outline`, `scale`, `drop_shadow`, `margin`, `max_colors` (the flat colour budget; gradients don't count), `sizes` (role → `[w, h]` cell in design units), `light` and `notes` (free text for the art direction). Spec values always win.

`"role"` (top level, or `character.role`) names what a sprite is for (`player`, `enemy`, `npc`, `prop`, `icon`...). It goes into the sheet JSON (`meta.role`) with `meta.style`. Lint warns when the cell differs from `sizes[role]`, when flat colours exceed `max_colors`, or when a spec with its own palette uses flat colours outside the style palette. `vectorforge.py audit <folder> [--style file] [--strict]` checks every VectorForge JSON in a folder: one world scale for the whole game (`unity.ppu` divided by the raster scale, UI excluded), PPU and cell size against the style, and texture density (a sprite rendered at half the pixels per unit of another looks blurry next to it).

## Mobile and PC

`"target": "mobile"` or `"pc"` (in a spec or the game style) picks a resolution preset. Plain specs without `"scale"` fit their longest side in 128 px on mobile and 256 px on PC (256 px is also the default without a target). The preset also fills the `unity` block: mobile gets `"compression": "auto"` and `"max_size": 2048`, PC gets `"compression": "none"` and `"max_size": 4096`. A spec's own `scale` and `unity` values always win. Generators (actors, magic, UI kits, scenery, interiors) keep their own `scale` and take only the `unity` keys.

The two `unity` keys can also be set by hand, in a spec or the game style, where they reach every generator's JSON too:

- `"compression"`: `"none"` (default: uncompressed, your own platform overrides are left alone), `"auto"` (ASTC 4x4 for textures of 512 px or more, RGBA32 below), `"astc4"`, `"astc6"`, `"etc2"` or `"rgba32"`. The importer writes the Android and iOS overrides.
- `"max_size"`: a power of two (e.g. `1024`, `2048`). Long animations wrap onto more rows of the PNG sheet so no side passes it; the tag keeps its first `row` and gets `"rows"`, and each frame keeps its own rect. The SVG atlas keeps one row per animation. Lint warns when a sheet passes 2048 px on a side without it for sprites meant for phones (`"target": "mobile"` or a `compression`), and 4096 px otherwise, and about unknown `compression` or `max_size` values.

The importer always sets the texture's max size to the next power of two of the sheet (2048 at least), so Unity never shrinks a big sheet. *Tools → VectorForge → Build Game Sprite Atlases* packs every VectorForge texture into `Assets/VectorForgeAtlases/Characters`, `Environment`, `UI` and `VFX.spriteatlas` (Bilinear, padding 2, no rotation, 2048 max, the group's compression on Android and iOS); scrolling background layers and sheets over 2048 px stay unpacked. Running it again adds new sprites to the same atlases.

## Output JSON (`<name>_sheet.json`)

Aseprite-style: `frames` (array of `{filename, frame: {x, y, w, h}, duration}`), `meta.frameTags` (`{name, from, to, direction, loop}`), `meta.size`, `meta.cell` (cell size in pixels), `meta.app: "VectorForge"`, `meta.design` (cell in design units and the scale), `meta.svg` (folder of the per-frame SVGs), `meta.unity` (`ppu` already multiplied by `scale`, `pivot`), and for 9-slice `meta.unity_border_LBRT` and `meta.godot_patch_margins` in pixels.

## Backgrounds (`background`)

```json
"background": {"depth": 0.45, "scene": "forest", "role": "layer", "haze": {"color": "e", "amount": 0.35}, "pieces": true}
```

`depth` 1 (sky) … 0 (gameplay plane) … -1 (foreground); `role` `sky` | `layer` | `foreground` | `prop`; `haze` mixes every colour, gradients included, toward the sky colour; `scene` groups layers for the scene lint; `pieces: false` skips the `<name>_pieces/` export.

## Tilesets (`tileset`)

```json
"size": [32, 48], "tileset": {"tile": 16, "variants": 3, "columns": 8, "preview_background": "8"}
```

The source is 2 x 3 tiles: top-left a thumbnail, top-right the inner corners, a 2 x 2 island below. With `variants` > 1, the first animation's frames are the variants (use `"variant"` tracks or `{"values": [...]}` fields). Outputs: `<name>_tileset.png/.svg/.json`, `svg/<name>_tile_XX_mM.svg`, `<name>_source.svg`, `<name>_demo.svg`, `<name>_preview.png`. The JSON gives each tile's `mask`, `variant` and rectangle, `meta.lookup` (any 8-neighbour mask, N=1 NE=2 E=4 SE=8 S=16 SW=32 W=64 NW=128, to a tile index) and `meta.rule_tiles` for Unity's Rule Tile.

## Interiors (`interior`)

```json
"interior": {
  "export_scales": [1, 2, 4], "outline": "m0", "frames": 8, "fps": 8,
  "border": {"fill": "m1", "line": "m0", "shade": "m2", "inset": 3},
  "walls": {"cream": {"pattern": "panel", "ramp": ["n0", "n1", "n2", "n3"], "trim": ["m0", "n3", "n2"], "baseboard": ["m0", "d1", "d2", "d3"], "rows": 2, "variants": 2}},
  "floors": {"oak": {"pattern": "planks", "ramp": ["d0", "d1", "d2", "d3"], "variants": 3}},
  "props": {"bed": {"kind": "double_bed", "cloth": ["r0", "r1", "r2", "r3"]}, "clock": {}, "stove": {"on": true}, "rug": {"tiles": [3, 2]}}
}
```

Tiles are 16 units; `export_scales` gives the PNG sizes (`[1, 2, 4]` → 16, 32 and 64 px tiles). Give at least one of `walls`, `floors` and `props`. Colours are palette keys or hex.

- `floors.<name>.pattern`: `planks`, `herringbone`, `parquet`, `checker`, `tiles`, `bricks`, `stone`, `carpet`, `mosaic`. Needs a `ramp` (3–4 colours, dark → light); `accent` and `variants` are optional.
- `walls.<name>.pattern`: `plain`, `stripes`, `vstripes`, `dots`, `wood`, `panel`, `bricks`, `tiles`; `rows` 1–4 tiles high, `ramp` required, `accent`, `trim`, `baseboard` and `variants` optional.
- `props.<id>`: `kind` defaults to the id. Kinds: `armchair`, `bathtub`, `bed`, `bookshelf`, `chair`, `clock`, `counter`, `crate`, `desk`, `door`, `double_bed`, `dresser`, `floor_lamp`, `fridge`, `nightstand`, `painting`, `plant`, `rug`, `shelf`, `sink`, `sofa`, `stove`, `table`, `table_lamp`, `toilet`, `tv`, `wardrobe`, `window`. Options: `color` / `cloth` / other ramps, `on` (stove), `curtains` (window), `items` (shelves), `tiles: [w, h]` (rugs, shelves and counters only, 1–6), `animate: false`.
- `frames` (2–24) and `fps` (1–30) time the animated props: `clock`, `plant`, `floor_lamp`, `table_lamp`, `tv`, `window`, `sink`, `bathtub`, and `stove` when it is on.
- `demo: false` skips the demo room.

Outputs: `<name>_atlas.svg`; `svg/<name>_<piece>.svg` (animated SVGs for animated props) and `svg/<name>_border_tile_XX_mM.svg`; `<name>_border_source.svg`; `<name>_demo.svg` (tiles defined once and reused); per size `<name>_<px>_atlas.png/.json` (each sprite's rectangle, pivot, group, kind and frame, `meta.rule_tiles` for floors and walls, `meta.animations` with sprite names, fps and loop), `<name>_<px>_border_tileset.png/.json` (47 tiles, bitmask lookup, blob rule tile) and `<name>_<px>_demo.png`; `<name>_demo.gif` and `<name>_preview.png`.

## Scenery (`scenery`)

```json
"scenery": {
  "export_scales": [1, 2, 3], "outline": "ink",
  "side": {"themes": ["spring", {"rust": {"base": "industrial", "cap": ["r0", "w1", "r2", "r3"]}}], "curves": true,
           "background": [{"name": "bg", "darken": 0.5, "tint": "p1", "amount": 0.4}], "far": true},
  "topdown": {"themes": ["dirt", "water", "plateau"], "curves": true},
  "sky": {"ramp": ["p1", "p2", "c2", "c3"], "night_ramp": ["ink", "b0", "p0", "p1"], "height": 96},
  "skyline": {"layers": 3, "width": 256, "height": 96, "ramp": ["p0", "p1", "m1"], "tint": "c3", "windows": "o1"},
  "foreground": {"color": "ink"},
  "facades": ["brick", "glass"],
  "props": ["pine", "lamp", {"id": "big_rock", "kind": "rock", "seed": 3}],
  "items": {"sword": ["iron", "gold"], "potion": ["red", "blue"]},
  "pickups": ["coin", "gem"],
  "night": true
}
```

Tiles are 16 units; `export_scales` gives the PNG sizes (`[1, 2, 3]` → 16, 32 and 48 px tiles). Give at least one of `side`, `topdown`, `sky`, `skyline`, `foreground`, `facades`, `props`, `items` and `pickups`. Colours are palette keys or hex.

- `side.themes`: `spring`, `summer`, `autumn`, `winter`, `lava`, `ice`, `desert`, `dungeon`, `industrial`, or `{"name": {...}}` with `base` (a theme to start from), `cap` and `body` (4 colours dark → light; `cap: null` for none), `pattern` (`dirt`, `stone`, `cracks`, `ice`, `bricks`, `panels`, `sand`, `water`, `grass`, `flagstone`, `boards`, `curtain`, `plain`), `edge` (`grass`, `leaves`, `snow`, `sand`, `molten`, `metal`), `deco` and `glow`. `curves: true` adds a rounded set. `background` adds darker versions (`darken` 0–0.9, `tint`, `amount`); `far: true` adds a soft distant tile per theme. Each side theme also gets platform pieces, a pillar and a bridge.
- `topdown.themes`: `dirt`, `sand`, `water`, `plateau`, `stone`, or custom with `body`, `pattern`, `edge` (`path`, `water`, `cliff`; a cliff needs `top`); `ground` sets the grass ramp under them.
- `sky`: `ramp` (top → bottom), optional `night_ramp` and `height`. `skyline`: `layers` 1–5, `width` 32–1024, `height` 32–512, `ramp`, `tint`, `windows`. `foreground`: `color`, `width`, `height`.
- `facades`: `brick`, `wood`, `glass`, `panel`, `stone`, `stucco`, or `{"name": {"wall": [...], "trim": [...], "pattern": ...}}`. Each gives `wall`, `window`, `window_lit`, `door`, `shop`, `awning`, `cornice` and `base` pieces.
- `props`: names or `{"id", "kind", ...}`. Kinds: `barrel`, `beehive`, `bench`, `bin`, `bush`, `chain`, `chest`, `cone`, `crate`, `fence`, `flowers`, `grass_tuft`, `hydrant`, `lamp`, `mushroom`, `palm`, `pine`, `pole`, `rock`, `round_tree`, `sign`, `spikes`, `street_sign`, `torch`, `traffic_light`, `trash_bag`, `vine`. Options: `wood` / `leaves` / `stone` / `metal` ramps, `seed`, `animate: false`. Animated: trees, bushes, flowers, grass and mushrooms `sway`; `vine` and `chain` `swing`; `torch` `flicker`; `lamp` `buzz` (at night); `traffic_light` `signal`.
- `items`: shape → materials. Shapes: `sword`, `axe`, `pickaxe`, `shield`, `helmet`, `armor`, `ring`, `potion`, `book`, `chest`, `gem`, `key`, `bow`, `staff`, `scroll`, `apple`, `bread`, `meat`. Materials: `wood`, `leather`, `bronze`, `iron`, `steel`, `gold`, `crystal`, `obsidian`, `red`, `crimson`, `blue`, `cyan`, `green`, `purple`, `yellow`, `white`, `dark`, `bread`.
- `pickups`: `coin` and / or `gem` (8-frame spins).
- `night`: `true` or `{"darken", "tint", "amount"}` renders a second, night pack. `animate: false` keeps everything still; `demo: false` skips the demos.

Outputs per size: `<name>_<px>[_night]_atlas.png/.json` (kind `scenery_atlas`: each sprite's rectangle, pivot, group and info, `meta.animations`), `<name>_<px>_items_atlas.png/.json`, `<name>_<px>[_night]_<set>_tileset.png/.json` (47 tiles, bitmask lookup, `meta.rule_tiles`), sheets for the far tiles, sky, skyline layers, foreground, animated props and pickups, and the side and top-down demos. Vectors: `<name>_atlas.svg`, `svg/<name>_<piece>.svg` (animated where it moves), item SVGs, tileset and source SVGs, demo SVGs (tiles defined once and reused). Also `<name>[_night]_side_demo.gif` and `<name>_preview.png`.

## Actors (`actor`)

Animated characters, enemies and animals drawn by code, as vectors. No `size` or `parts` at the top level; the palette defaults to `forge`. `actor` is one object or a list. Top-level keys: `name`, `actor`, `palette`, `scale` (1–8, default 2: pixels per unit in the PNGs), `export_scales`, `zoom` (GIF size), `description`.

```jsonc
{"name": "party", "scale": 2, "actor": [
  {"name": "knight", "kind": "humanoid", "view": "side", "mirror": true,
   "size": [40, 40],                       // cell in units, 16..96 (side 40x40, top-down 32x32 by default)
   "hair": "short",                        // short | long | spiky | bald | ponytail
   "hat": "helmet", "plume": true,         // none | helmet | hood | wizard | band | horns
   "weapon": "sword", "shield": true, "cape": true,  // none | sword | axe | spear | staff | dagger | bow | hammer
   "element": "fire",                      // casts and projectiles: fire ice poison arcane light shadow nature water blood electric
   "colors": {"top": "c", "metal": "m", "cape": "r"},   // ramp letters, palette keys or #hex per slot
   "actions": {"IDLE": 10, "RUN": 16, "ATTACK": 7, "HURT": 3,
               "Finisher": {"frames": 10, "motion": "combo", "fps": 16}},
   "slash": "vertical",                    // or horizontal (top-down default)
   "shadow": "separate"},                  // separate | baked | none
  {"name": "hero", "view": "topdown", "directions": 8, "naming": "action_Direction", "dir_names": "words"},
  {"name": "Mushroom", "kind": "mushroom", "variant": 0,
   "actions": {"Idle": 6, "Hit": 3, "Die": 10, "AttackWithStun": {"frames": 10, "motion": "attack_stun"}}},
  {"name": "deer2", "kind": "animal", "species": "deer", "variant": 1}
]}
```

- Humanoid motions: idle, walk, run, jump, attack, attack2, combo, cast, shoot, hurt, stun, dash, block, cheer, death, death_normal. Animal motions: idle, walk, run, attack, hurt, stun, death, special. Mushroom motions: idle, walk, run, attack, combo, hurt, stun, attack_stun, death. Aliases: hit, damage → hurt; die, dead → death; slash → attack; move → walk. Frames 1–32, fps 1–60.
- Colour slots: skin, hair, top, bottom, boots, metal, accent, wood, cape (humanoids); fur, belly, hoof, horn, beak, tusk, tip (animals); cap, spots, stem, feet, spore (mushroom).
- Other keys: `portrait` (humanoids, default true), `gif` (default true), `outline` (palette key), `naming` Name-Action | action_Direction | name_action, `dir_names` words (Down, UpRight...) | compass (S, NE...).

Outputs per actor:

- `<actor>_sheet.png` + `.json` + `.svg`: one row per action (and per direction), `meta.actor` with directions, actions (frames, motion, label, loop) and `events`, `meta.unity` with PPU (16 × scale) and pivot.
- `<actor>_<action>[_<direction>].svg` (self-playing) and `svg/<actor>_<action>_<frame>.svg`.
- `<actor>_shadow_sheet` (`layer_of`), `<actor>_flash_sheet` (`variant_of`), `<actor>_stunfx_sheet` and, with cast or shoot, `<actor>_projectile_sheet` (fly, impact), each as PNG, JSON and SVG.
- `strips/<actor>/…png` per action and direction, with `_Shadow` strips; `grids/<actor>_<action>_grid.png`; `gifs/<actor>_<action>.gif`; `<actor>_portrait.png/.svg` and `_portrait_framed.png/.svg`; `x<N>/` sheets for each `export_scales` entry.
- `<name>_preview.png`: every actor and action on one checkerboard.

## UI kits (`uikit`)

A whole UI kit from one spec, drawn in vectors. No `size` or `parts` at the top level; the palette defaults to `forge`. Top-level keys: `name`, `uikit`, `palette`, `scale` (1–8, default 4: pixels per unit in the PNGs), `export_scales`, `description`. Every section is on unless set to `false`; a list sets the section's items, an object its options.

```jsonc
{"name": "scifi_ui", "scale": 4, "uikit": {
  "materials": ["steel", "dark", "bronze"],      // steel dark bronze gold wood stone, a palette key or #hex
  "colors": ["red", "yellow", "blue", "green"],  // red orange yellow green cyan blue purple white, a key or #hex
  "outline": "ink",
  "buttons": {"sizes": [[32, 12], [48, 16]], "states": ["normal", "hover", "pressed", "disabled"]},
  "icon_buttons": ["left", "right", "up", "down", "plus", "minus", "close", "check", "play", "pause"],
  "round_buttons": {"size": 14},
  "toggles": {"size": [24, 12], "color": "green"},
  "checkboxes": {"size": 10},
  "bars": {"length": 48, "thickness": 7, "style": "slant", "levels": [100, 75, 50, 25, 0],
           "segments": 0, "vertical": true, "material": "steel"},
  "frames": {"sizes": [16, 24, 32], "colors": ["white", "cyan"], "corners": true},
  "panels": {"size": 32},
  "gems": {"size": 13, "arrows": ["none", "up"], "orbs": true},
  "badges": ["shield", "crest", "wings", "crest_wings"],
  "stars": {"size": 13}, "hearts": {"size": 11}, "leds": {"size": [7, 4]},
  "spinners": {"list": ["segments", "petals", "dots"], "size": 24, "colors": ["white"]},
  "reference_resolution": [480, 270], "columns": 256
}}
```

Sizes are in design units (SpriteForge's 1x pixels): buttons 16–160 x 8–32, bars 24–160 long and 5–16 thick, frames 12–96, spinners 12–96.

Outputs:

- `<name>_atlas.png` + `.json` (`meta.kind` `ui_kit`, `meta.scale`, `unity.ppu` 100, `ui.reference_resolution` scaled): every piece as a named sprite `<name>_<piece>` with `group` and its material, colour, state or level. 9-slice pieces carry `border` in Unity order (L, B, R, T) and `nine_slice` as (L, T, R, B), in pixels of that atlas.
- `<name>_atlas.svg` and `svg/<name>_<piece>.svg`: the vectors. `pieces/<name>_<piece>.png`: one PNG per piece. `x<N>/<name>_atlas.png/.json` for each `export_scales` entry.
- `<name>_toggle_<material>_sheet` (`turn_on`, `turn_off`), `<name>_frame_<color>_<size>_sheet` (`pulse`, looping) and `<name>_spinner_<style>_<color>_sheet` (`spin`, looping), each with an animated SVG and a GIF in `gifs/`.
- `<name>_preview.png`: the atlas, stretched 9-slice tests and the animation frames.

## Cards (`cards`)

A card-battle hand (Clash Royale style) from one spec, drawn in vectors: card frames per rarity, cost drops, sample cards with their states, an elixir bar and the effects around a hand. No `size` or `parts` at the top level; the palette defaults to `forge`. Top-level keys: `name`, `cards`, `palette`, `scale` (1–8, default 4: pixels per unit in the PNGs), `export_scales`, `description`, `unity`, `style`, `target`.

```jsonc
{"name": "cards_arena", "cards": {
  "size": [40, 52],                                    // card w 32..96, h 40..128, taller than wide (units)
  "rarities": ["common", "rare", "epic", "legendary"], // frames and banners to draw
  "cards": [{"name": "Knight", "cost": 3, "rarity": "common", "portrait": "art/knight.png"}],
  "elixir": {"segments": 10, "segment_width": 10},    // or false
  "elixir_color": "#c43c9a", "outline": "ink", "portrait_bg": "s0",
  "back": true, "states": true, "vfx": true,
  "reference_resolution": [270, 480], "columns": 256
}}
```

Names use the vector font (accents included); lint warns when a name is wider than the banner after shrinking. `portrait` is a PNG relative to the spec, traced into vector shapes and fitted to the bottom of the window; cards without one get a placeholder figure in their rarity colour. The legendary frame carries a diagonal multicolour sheen.

Outputs:

- `<name>_atlas.png` + `.json` (`meta.kind` `card_kit`, `meta.role` `ui`, `unity.ppu` 100, `meta.card` with the size and the window and banner boxes as [x0, y0, x1, y1] in atlas pixels): `frame_<rarity>` (with `window` [x, y, w, h] in units for your own portraits), `banner_<rarity>`, `cost_drop` and `cost_0`...`cost_10`, `card_back`, the overlays `selected` (3 units larger on each side), `disabled` and `cooldown`, every sample card as `card_<name>` and `card_<name>_disabled` (grey), and the elixir bar: `elixir_bar_frame` (with the `slots` x positions and `slot_y`), `elixir_segment`, `elixir_bar_0`...`elixir_bar_<segments>` and `elixir_drop`.
- `<name>_atlas.svg` and `svg/<name>_<piece>.svg`: the vectors. `pieces/<name>_<piece>.png`: one PNG per piece. `x<N>/` for each `export_scales` entry.
- Sheets, each with an animated SVG and a GIF: `selected_pulse` (looping glow), `cooldown` (clock wipe from covered to clear), `elixir_segment_fill` (one segment filling), `elixir_full` (shine on the full bar), `tap_ripple` (screen tap, UI), `deploy_puff` (ground dust where a card lands, world PPU from the spec or game style, pivot at the ground) and `legendary_shimmer` (looping shine over the legendary frame).
- `<name>_preview.png`: the atlas and a hand showing normal, selected, disabled and cooldown cards over a partly filled bar.

## Magic (`magic`)

Spell effects drawn once and coloured per element, in vectors. No `size` or `parts` at the top level. Top-level keys: `name`, `magic`, `palette`, `scale` (1–8, default 2: pixels per unit in the PNGs), `export_scales`, `description`.

```jsonc
{"name": "spells", "scale": 2, "magic": {
  "elements": ["fire", "arcane", "ice"],          // presets, "all", or {"name": "acid", "ramp": [3-8 colours, dark to light]}
  "ppu": 32,                                      // Unity pixels per unit at scale 1; the sheet gets ppu x scale
  "gif": true,
  "effects": [
    {"id": "nova", "style": "pinwheel"},          // one-shot: "frames" 4-32
    {"id": "flare", "style": "burst", "frames": 17, "fps": 15},
    {"id": "pillar", "style": "beam", "elements": ["holy", "ice"]},
    {"id": "vortex", "style": "vortex", "phases": {"initial": 3, "loop": 12, "end": 4}},
    {"id": "portal", "style": "portal"},
    {"id": "bolt", "style": "projectile", "size": 32, "seed": 7}   // phases initial, loop, impact
  ]
}}
```

Presets: fire, arcane, ice, nature, earth, wind, spirit, blood, void (the default set), holy, lightning, poison. `size` is the square cell in design units (16–128; pinwheel, burst, vortex and portal 64, beam 48, projectile 32). `fps` 1–60. A phased effect takes `phases` (loop 4–24 frames, the others 1–24) and no `frames`; a one-shot takes `frames` and no `phases`. An effect can list its own `elements`.

Outputs per effect (`<name>_<id>`):

- `_sheet.png` + `.json`: one row per tag. One-shot tags are the element names; phased tags are `<element>_initial`, `<element>_loop` (looping) and `<element>_end` or `<element>_impact`. `meta.vfx` has `blend` `additive`, `layer` `front`, `phased`, `end_phase` and `elements`; `meta.unity` has `ppu` and `pivot` (centre, or the ground line for `beam`); `meta.magic` has the style.
- `_sheet.svg` (the vector atlas) and `<name>_<id>_<tag>.svg`, one self-playing SVG per tag.
- `<name>_<id>.gif`: every element side by side on a dark background. `x<N>/` sheets for each `export_scales` entry. `<name>_preview.png` shows every effect.

## Kit characters (`vectorforge.py kit`)

`kit` writes an ordinary spec, so everything above applies to it. The pieces live in a 28 x 28 design cell, facing right, with the feet on y = 25.2. Parts: `shadow`, `root` (moves the whole body), `cape` / `hair` (follow with `delay`), `shield`, `arm_back`, `leg_back`, `leg_front`, `body`, `head`, `top`, `weapon`, `arm_front`, `arrow` (bows), `spark` (staves and wands), `smear` (swings). Palette letters (darkest first): skin `K k j`, hair `h H I`, metal `M N O Q`, primary `p P R`, secondary `s S T`, plus `l L` leather, `w` wood, `g G` gold, `b B` bone, `e` ink, `E` off-white, `r` red glow, `y` straw. Change a slot's letters in `palette` to recolour every piece. The written spec keeps the options in `kit`.
