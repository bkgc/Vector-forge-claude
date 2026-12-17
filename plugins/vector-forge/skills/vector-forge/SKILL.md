---
name: vector-forge
description: Create and animate vector game art (SVG masters plus PNG at any size) locally and for free. Covers characters with full rigs (idle, walk, run, attack, hurt, death), 4-direction top-down and isometric sprites, enemies with colour variants and hit-flash, items and props, game UI (buttons with states, 9-slice panels, bars with a damage trail, icons, cursors, banners with vector text and Spanish accents), VFX (explosions, fire, slashes, impacts, dust, particles), and tracing a reference picture into editable vector shapes. Exports self-playing SVGs, one SVG per frame, PNG spritesheets + JSON at any resolution, GIF previews, and auto-imports into Unity (slicing, 9-slice, AnimationClips, Animator, Vector Graphics clips); Godot imports the SVGs natively. Use when the user asks to make, draw, design or animate 2D game art that should be vector, smooth, scalable, flat, cartoon or "not pixel art".
---

# VectorForge

You design the sprite or UI element as a JSON **spec** (parts made of vector shapes, plus animation tracks), and `scripts/vectorforge.py` (in this skill's base directory) renders it. The vector drawing is the master: it is written as SVG and rasterised by VectorForge's own anti-aliased renderer to PNG at whatever size the game needs. Only Pillow is needed; nothing leaves the machine and no account or API key is used.

The spec format is the same idea as SpriteForge's (parts, pivots, parents, tracks, variants, recolors, effects, layers, unity, ui, vfx, character), so a SpriteForge spec ports with few changes. The differences: coordinates are **design units** and may be fractional, shapes are curves (paths, capsules, blobs, stars, gradients), strokes have widths, and nothing snaps to a pixel grid.

## Workflow

1. **Clarify briefly** (only what is missing): subject, view (side / top-down / isometric / front), animations or states, style (flat, soft-shaded, glossy), and the size the game shows it at. If the user gave enough, pick sensible defaults and go.
2. **Write the spec** to `<project>/art/<name>.json` (or the folder the user names). Read `references/spec-format.md` the first time in a session and copy patterns from `examples/`:
   - `slime.json`: squash & stretch with volume kept, a gloss highlight, a timed hop, a death that erodes, a fire recolour and hit-flash
   - `humanoid.json`: **full side-view character rig** (idle, walk, walk_left via `flip_x`, run, jump, attack with holds and a smear, hurt, death), a scarf with follow-through, `margin`, `recolors`, `effects`, an equipment layer and a `unity` pivot. Start every side-view character from this (`template humanoid`)
   - `robot.json`: jointed limbs with `parent` and a walk cycle, metallic shading and a glowing core
   - `topdown_hero.json`: 4-direction top-down walk (down/up/right + mirrored left) with `variants`
   - `iso_mage.json`: isometric front/back views, a cast with a spark and held key poses, and a separate shadow layer
   - `potion.json`, `gem.json`: items with hue-shifted ramps, gradients and gloss; `gem.json` also exports a large `x8/` raster
   - `imported_orb.json`: a reference PNG traced into vector shapes (`image`)
   - `ui_button.json`: 9-slice bevel button with normal/hover/pressed/disabled and a sheen, plus extra PNG sizes
   - `ui_panel.json`, `ui_bar.json` + `ui_bar_fill.json`, `ui_icons.json`, `ui_cursor.json`, `ui_banner.json`: panel, bar frame and fills with a damage trail, an icon set, a bobbing cursor, a title banner with vector text (`¡VICTORIA!`)
   - `vfx_explosion.json`, `vfx_fire.json`, `vfx_slash.json`, `vfx_hit.json`, `vfx_dust.json`, `vfx_particles.json`: effects with white-hot cores, cooling ramps, erosion, rings and particles

   - **Worlds** (backgrounds, tilesets and scenery, see *World rules* below): `bg_sky`, `bg_clouds`, `bg_mountains`, `bg_forest_far`, `bg_forest_near`, `bg_foreground` (one forest scene in parallax layers), `bg_waterfall` and `bg_fireflies` (animated props for those layers), `tileset_grass` (a 47-tile autotile set with 3 variants), `env_props`, `env_village`, `env_farm` (scenery generators: ground, paths, walls, doors, windows, houses with smoke, fences, crops, a pond, trees, rocks and props)
   - **Kit characters**: `kit_knight`, `kit_wizard`, `kit_archer`, `kit_goblin`, `kit_skeleton`, `kit_farmer`, `kit_custom` and the monsters `kit_slime`, `kit_bat`, `kit_ghost`. Make any other with the kit (below) instead of drawing from zero

   `python "<skill dir>/scripts/vectorforge.py" template <kind> art/<name>.json` copies any example as a starting point (`template --list`).

   **Chibi kit.** `vectorforge.py kit art/hero.json --preset knight` writes a complete, animated character spec (idle, walk, walk_left, jump, attack or shoot, hurt, death) from vector pieces. Presets: knight, soldier, warrior, wizard, rogue, archer, princess, viking, goblin, orc, skeleton, elf, dwarf, paladin, cleric, monk, witch, ninja, pirate, farmer, ranger, necromancer, reaper, demon, and the monsters slime, bat, ghost, mushroom, wisp. Mix pieces with `--head --top --body --arms --legs --weapon --shield` and recolour with `--skin --hair --primary --secondary --metal`; `--role enemy` gives attacks a 260 ms wind-up. `kit --list` prints every option. Edit the written spec freely afterwards.
3. **Render**:
   ```
   python "<skill dir>/scripts/vectorforge.py" render art/<name>.json --out art/<name>
   ```
   Add `--frames` for one PNG per frame. Several specs render at once (`render art/ui/*.json --out art/ui`). On `SPEC ERROR`, fix the spec and rerun.
4. **Review it**: fix every warning in the render output's `lint` list, then open `<name>_preview.png` with the Read tool and go through the *Quality rules* below. Is the silhouette readable? Do the curves flow, or are there lumps and kinks? Is the light consistent? Do the feet stay on the baseline? Is anything cut at the edges? Fix and re-render, usually 1–3 passes.
5. **Deliver**: list the output files, show the preview or a GIF, and give the import notes for the user's engine (below).

If Pillow is missing: `python -m pip install pillow`.

## What a render writes

For a spec named `<name>`:

| File | Use |
|---|---|
| `<name>_sheet.png` + `.json` | PNG atlas with uniform cells, Aseprite-style frame list, `frameTags`, durations, pivot, PPU, 9-slice borders |
| `<name>_sheet.svg` | the same atlas as one vector file |
| `<name>_<anim>.svg` | each animation as a self-playing SVG (SMIL); single-frame animations are still SVGs |
| `svg/<name>_<anim>_<i>.svg` | one SVG per frame, for Unity Vector Graphics, Godot, Figma, Inkscape, the web |
| `<name>_<anim>.png` | a PNG for every single-frame animation (button states, icons) |
| `<name>_<anim>.gif` | preview of every multi-frame animation |
| `<name>_preview.png` | contact sheet for review (with a stretched 9-slice test for UI) |
| `<name>_<variant>_sheet.*` | recolours and effects (flash, silhouette, outline_only), cell for cell with the base sheet |
| `<name>_<layer>_sheet.*` | equipment layers from `layers`, synced with the base sheet |
| `x<N>/...` | the same PNGs rasterised again at `export_scales` (crisp, not upscaled) |

**Resolution.** `size` is in design units; `scale` is pixels per unit for the PNGs (by default the cell is rasterised to about 256 px on its longest side). Pick `scale` for the size the game shows the sprite at, and add `export_scales` for other targets (`[2, 4]` → `x2/`, `x4/`). Each PNG is drawn from the vectors at that size, so large exports stay sharp. One cell is at most 2048 px.

## Quality rules (apply them to every sprite and animation)

`render` returns a `lint` list (and `vectorforge.py lint <spec>` prints it) with the rules it can measure. Fix every warning or tell the user why it is intentional.

### 1. Static art

- **Readable silhouette.** The sprite must read when filled solid (export the `silhouette` effect to check). Keep arms and weapons off the body outline in key poses.
- **Limited, shared palette.** About 6–16 flat colours per sprite (gradients count by their stops), shared across the project. No pure black `#000000` or pure white `#ffffff`: use a very dark blue/purple (sweetie16 `0`) and an off-white (`c`). Lint warns on both.
- **Hue-shift the shading.** Build ramps with `"$ramps": {"skin": {"base": "#e0a070", "steps": 5}}` → `skin0` (darker, cooler) … `skin4` (lighter, warmer). `vectorforge.py ramp "#hex"` prints one. Never shade by darkening the same hue only.
- **One light, top-left.** `shade` puts the light on the lit side and the shadow on the opposite side (`"dir": "tl"` by default) as a smooth gradient; `gloss` adds a soft highlight clipped to the shape. Keep the same direction for the whole project, and avoid concentric "pillow" gradients.
- **One outline rule for the whole project.** `"outline": {"color": "0", "width": 0.8}` draws a smooth dark contour behind each part (`mode: "part"`, default, so limbs keep their line over the body) or around the whole sprite (`mode: "sprite"`). Shadows, glows, smears and particles opt out with `"outline": false`. Keep the width consistent across a set: about 0.6–1.0 units on a 32-unit character.
- **Smooth, intentional curves.** Prefer `ellipse`, `roundrect`, `capsule`, `polygon` with `smooth` or `radius`, and `path` with `C` curves over long chains of straight segments. Avoid tiny slivers and overlaps that produce dark seams; round joints at limbs with `capsule` ends.
- **Exaggerated proportions at small display sizes**: heads, hands, eyes and weapons larger than real proportions so actions read.
- Ground shadow: a semi-transparent ellipse (`"0@0.3"`) as the first part, with `"outline": false`.

### 2. Preparing a sprite to animate

- **Separate parts like layers**: head, torso, front/back arm and leg, accessories (sword, scarf, cape, hair), each with its `pivot` at the joint and a `parent`. Draw back limbs first and front limbs last. Start characters from `template humanoid`.
- **Safety margin**: `"margin": [left, top, right, bottom]` in design units, so weapon arcs, jumps and falls are not cut. Lint warns when art touches an edge.
- **Fixed ground baseline**: the feet sit on the same line in idle/walk/run (lint measures the lowest point), and `"unity": {"ppu": ..., "pivot": [0.5, y]}` puts the pivot between the feet.

### 3. Animation principles

- **Anticipation depends on who presses the button.** Player actions react on the first frame (at most ~120 ms before the strike pose). Enemies and bosses get a readable wind-up of 200+ ms. Lint checks both with `character.role`.
- **Timing & spacing**: hold key poses 120–200 ms and keep in-betweens 50–80 ms with `"durations"` (a list in ms, or `{"2": 160}` holds over `fps`). Lint reminds you on attack, jump, hit and cast animations with uniform timing.
- **Squash & stretch** with `sx`/`sy` around a pivot at the feet, keeping the volume (`sx * sy ≈ 1`). Lint warns when the drawn area changes by more than 30%.
- **Smear frames**: for very fast swings, hide the weapon for one frame and show a `smear` (a tapered crescent along the arc).
- **Easing**: vector parts can move by fractions of a unit, so use keyframes with `"ease": "smooth"` (or `in`, `out`) for breathing, bobbing and floating instead of stepped values.
- **Follow-through & overlapping action**: hair, capes, scarves and tails lag one frame (`"delay": 1` on the part's track or on one property).
- **Arcs**: animate limbs and weapons with `rot` around their joints rather than sliding them with `x`/`y`.
- Typical lengths: idle 4–6 frames @ 6–8 fps; walk/run 6–8 @ 10–12; jump 6–8; attack 4–6 with holds. Looping animations wrap, so don't repeat the first pose at the end. Reuse animations with `"from"` plus `flip_x`, `reverse` or `pingpong`.
- **Enemy/team variants and hit feedback**: `"recolors": {"red": {"9": "2", "8": "1"}}` re-renders the sprite with swapped palette keys (gradients and gloss follow), and `"effects": {"flash": "c", "silhouette": "0", "outline_only": "4"}` export sheets that line up frame by frame with the base sheet.

### 3b. Character type by genre (`"character": {"genre": ..., "role": "player" | "enemy" | "npc"}`)

Lint checks the animation set and the genre's key trick:

- **platformer**: profile or 3/4 facing right (left is a flip); idle, run, jump phases, a quick attack with a smear, hurt, death.
- **topdown**: at least down, up and side views (side flipped for the other); a small head bob and shoulder swing.
- **isometric**: front diagonal and back diagonal (flipped for the other corners) plus a soft oval shadow as its own layer (`"layers": {"shadow": ["shadow"]}`), see `iso_mage.json`.
- **brawler**: large sprites, a guard idle, a 3-hit combo, knockdown and getting up; hold the impact frame and call `VectorForgeHitstop.Freeze(0.06f, attacker, victim)` on contact.
- **mobile**: short 2–4 frame cycles with strong squash & stretch.
- **Equipment layers**: when gear can change, list the gear parts in `"layers": {"sword": ["sword", "smear"]}`. The base sheet leaves them out and `<name>_sword_sheet.png` has the same cells and timing.

## UI rules (buttons, panels, bars, icons, cursors, HUD)

Add a `"ui"` block to every UI spec (`{"reference_resolution": [1920, 1080]}`); lint then runs the UI checks.

- **Design at the reference resolution.** Vector UI scales smoothly, so design for the Canvas Scaler's reference resolution (1280×720 or 1920×1080, or portrait 720×1280 / 1080×1920) and set `scale` so 1 unit is the size you want there. Add `export_scales` for other targets (a 2× set for 4K or retina, for example).
- **9-slice everything that resizes** (`"nine_slice": [l, t, r, b]` in design units): corners hold the decoration, edges and centre stay flat. Check the stretched test in the preview.
- **Contrast against any background**: an outline or stroke and/or `"drop_shadow": {"color": "0@0.5", "offset": [0, 1]}`. Lint warns when both are missing.
- **Text**: the built-in vector font has upper and lower case and Spanish accents (`text` shape with `size`, `weight`, `outline`, `shadow`). Bake text only into titles, logos and badges; leave localisable labels to the engine (TextMeshPro).
- **Readable icons**: bold silhouettes with one highlight, a shared outline width and corner radius across the set. Put a set in one spec as single-frame animations (`ui_icons.json`).
- **Colour hierarchy**: muted panels, saturated colours only for interactive and important things.
- **Button states**: normal (raised `bevel`), hover (one step brighter), pressed (`"inset": true`, darker, no lip), disabled (desaturated). Lint checks the states and their brightness order.
- **Bars with a damage trail**: frame and fills are separate sprites (`ui_bar.json` + `ui_bar_fill.json`); `VectorForgeBar` drops the fill at once and lets the trail follow.
- **Transitions** in 4–8 frames (≤ 200 ms) named open/close/show/hide; `VectorForgeUITransition` animates scale, slide or fade smoothly.
- **Attention micro-animations**: a `sheen` across important buttons with a long hold on the last frame, and a looping bob or blink on cursors (lint checks cursors).

## VFX rules (explosions, fire, magic, smoke, slashes, impacts, dust)

Every effect spec gets a `"vfx"` block: `{"blend": "additive" | "normal", "layer": "front" | "back", "energy": true, "impact": true}`.

- **Organic, asymmetric shapes**: `blob` (broad `lobes`, `jitter`, directed `spikes`), `smear`, `polygon` with `smooth`. No perfect circles for blasts and smoke.
- **No dark outline on energy** (light, fire, lightning, magic, sparks). Lint warns.
- **White-hot core** then saturated colours, darker edges: list the ramp on the part (`"ramp": ["c", "4", "3", "2", "1", "f"]`) and animate `cool` 0 → 1 so the colours slide down it. Lint checks for the core.
- **Open the centre** with rings and arcs, or let `erode` hollow the mass out, so the effect never hides the action.
- **Fast-in, slow-out**: full size within 1–2 frames, then spread and dissipate (`durations` such as `[40, 40, 50, 60, 80, 90, 110, 130]`). No anticipation on impacts; frame 0 is already a big flash. Lint checks both.
- **Erosion and fading**: `erode` (0..1) bites growing holes out of the shape (`erode_grain`, `erode_seed`); `fade` and `opacity` fade it. The last frame should be almost empty.
- **Seamless loops** for fire and auras: looping keyframes, cycled `variants`, `"wrap": true` particles.
- **Secondary particles**: `"particles": {...}` on a part emits dots, streaks or stars that fly out in arcs (`count`, `origin`, `angle`, `speed`, `drag`, `gravity`, `life`, `start`, `colors`, `size`, `floor`, `wrap`, `seed`, `shape`).
- **Unity**: `"blend": "additive"` imports with the `VectorForge/Additive` material in `<name>_VFX.prefab`. Leave random sparks to Unity's Particle System with sprites from `vfx_particles.json` (*Tools → VectorForge → VFX → Create Spark Particles From Selected Sprite*). *Tools → VectorForge → Create Sorting Layers* adds Background < GroundFX < Characters < VFX < Foreground.

## World rules (backgrounds, tilesets, scenery)

- **Always by pieces.** Build scenery and backgrounds from separate parts, like pieces to assemble: each house, tree, rock, fence, wall and prop is its own part, with more detail per piece. A `background` spec also exports every part and every ridge piece (each tree, cloud, rock) as its own SVG and PNG in `<name>_pieces/`, with positions in `<name>_pieces.json`, so the scene can be re-assembled or rearranged in the engine.
- **Alive where possible.** Give the scene slow loops: trees and bushes `sway`, water `phase`, chimney `smoke`, lamps `lit`, twinkling stars, fireflies, a waterfall. Loops of 150 ms or more per frame; lint checks it.
- **Parallax by depth.** `"background": {"depth": 0.7, "scene": "forest", "haze": {"color": "e", "amount": 0.5}, "role": "layer"}`. `depth` goes from 1 (sky) through 0 (the gameplay plane) to -1 (foreground). Farther layers get more haze (lower contrast, closer to the sky colour), fewer details and slower scroll; the foreground is darkest. Lint checks contrast for the depth, the seam when a layer wraps, busy textures behind the action, and, when several layers of one `scene` render together, that there are at least three and that they fade toward the sky.
- **Seamless layers.** `ridge` and `scatter` wrap sideways, so a layer tiles horizontally with no seam.
- **Tilesets.** A tileset source is 2 x 3 tiles (`"size": [2T, 3T]`, `"tileset": {"tile": T, "variants": n}`): top-left a thumbnail, top-right the inner corners (a full tile with corner holes), and a 2 x 2 island below. VectorForge cuts it into the 47 blob-autotile cases per variant: `<name>_tileset.png/.svg`, one SVG per tile, `<name>_tileset.json` with the 8-neighbour bitmask lookup and Unity Rule Tile rules, and `<name>_demo.svg` + `<name>_preview.png` with a demo map. Tiles must match at the edges; lint checks the seams.
- Keep the gameplay plane readable: the characters must stand out from everything behind them.

## Interior rules (rooms, houses, shops)

- **By pieces, like the rest of the world.** An `interior` spec builds a room kit, not a picture: floor tiles, wall strips (top, middle and baseboard rows), a 47-case room border autotile and each piece of furniture as its own sprite and SVG. The demo room only shows how they fit; the engine assembles the real rooms.
- **Floors and walls tile with no seam.** Every floor pattern wraps on both axes and every wall wraps sideways; give 2–3 `variants` so a large room does not repeat visibly. Floors and walls also get Unity Rule Tile rules.
- **Furniture stands on its tile.** Props are drawn in 3/4 view inside whole-tile boxes (a double bed is 2 x 2, a single bed, chair or bookshelf 1 x 2) with a soft outline, one light from the top-left and the pivot at the bottom centre. Lint warns when art leaves its box.
- **Alive where possible.** The clock ticks, plants sway, lamps and the TV glow, the stove burns when `"on": true`, the sink drips, the bath ripples and the window's clouds and curtains drift. Each animated prop gets `frames` sprites, an animated SVG and an entry in `meta.animations`, which the Unity importer turns into a looping clip. Use `"animate": false` to keep one still.

## Scenery rules (level packs: terrain, platforms, sky, city, props, items)

- **A pack of pieces, not a picture.** A `scenery` spec builds everything a level needs as separate sprites: terrain autotiles, platform pieces (left, middle, right, single), pillars and bridges, sky, skyline layers, building facades, props and item icons. The side and top-down demos only show how the pieces fit; the engine assembles the level.
- **Terrain is a 47-case autotile per theme.** Side-view themes (`spring`, `summer`, `autumn`, `winter`, `lava`, `ice`, `desert`, `dungeon`, `industrial`) get a cap with its own edge (grass blades, leaves, snow, sand, molten crust, metal plate) over a seamless body; `curves: true` adds a rounded version. Top-down themes (`dirt`, `sand`, `water`, `plateau`, `stone`) are patches laid over a grass ground. Every set also gets Unity Rule Tile rules. Lint checks that the full tile repeats with no seam.
- **Depth by layer.** `background` versions of the side themes are darker and hazier for a back layer; `far` makes a soft distant tile; the sky is a gradient (with a night ramp), the skyline has up to 5 layers fading toward the sky, and the foreground is a dark silhouette strip. Each layer wraps sideways.
- **Alive where possible.** Trees, bushes, flowers and grass sway, vines and chains swing, torches flicker, street lamps buzz at night, the traffic light cycles green, amber, red, skyline windows switch on and off at night, and coins and gems spin. Each moving piece gets frames in the atlas, an animated SVG and an entry in `meta.animations`.
- **Night is a second pack.** With `night`, every piece is drawn again darker and cooler, except lights (lit windows, flames, lamp glow), which keep their colour.
- **Props stand in whole tiles** with the pivot at the bottom centre (hanging props at the top centre). Lint warns when art leaves its box.

## Actor rules (characters, enemies and animals drawn by code)

For a whole animated cast without drawing parts by hand, write a spec with an `"actor"` block (one actor or a list); see `examples/actor_side_party.json`, `examples/actor_topdown_hero.json`, `examples/actor_mushroom.json`, `examples/actor_animals.json` and *Actors (`actor`)* in `references/spec-format.md`. Every frame is built from vector pieces (head, torso, limbs, hair, hat, weapon, shield, cape) with gradient shading and an outline, so it stays sharp at any size.

- **Kinds**: `humanoid` (hair, hat, weapon, shield, cape, colour slots), `animal` (bunny, bird, boar, fox, deer, wolf, bear, each with colour variants and a special action such as fly, graze, howl or stand) and `mushroom` (an enemy with stun, a stun attack and a death that ends with the cap on the ground).
- **Views**: `side` (faces right; `mirror: true` adds the left versions) or `topdown` with 4 or 8 directions. West-facing directions are mirrored from the east ones around the same pivot, so a character never changes shape when it turns.
- **Actions with their own frame counts**: `actions` is a list or a map such as `{"IDLE": 10, "RUN": 16, "ATTACK": 7}`. Names keep your capitalisation; common words (`hit`, `die`, `slash`) map to motions, and `{"frames", "motion", "label", "fps", "loop"}` gives full control.
- **The craft is in the motion**: anticipation before attacks, a smear on the swing, a hit frame marked as an event, squash on landing, a knock-back on hurt, a fall that ends low and still inside the cell. Check the GIFs and animated SVGs: a sword should read in one frame and the body should keep its volume.
- **Layers that stay in sync**: a separate shadow sheet (default; `baked` or `none`), a white hit-flash sheet, a looping stun-stars overlay and, for casters and archers, a projectile with fly and impact clips. All share the cell size and pivot of the main sheet.
- **Files the way engines and asset packs expect**: an SVG sheet and a self-playing SVG per action and direction, one SVG per frame, PNG strips per action (`Name-Action.png`, `Action_Direction.png` or `name_action`), `_Shadow` strips, grids per action for multi-direction actors, GIFs, and a portrait (plain and framed) in PNG and SVG. `scale` sets the PNG size (default 2: a 40-unit cell is 80 px) and `export_scales` adds more sizes.
- **Unity**: events in `meta.actor.events` name the frames where a hit lands (`strike`), a projectile leaves (`spawn`), damage is taken (`hit`), a jump leaves or lands (`takeoff`, `ground`) and a stun starts (`stun`).

## UI kits (a whole kit from one spec)

For a complete game UI on one material and colour system, write a spec with a `"uikit"` block; see `examples/uikit_scifi.json` and *UI kits (`uikit`)* in `references/spec-format.md`. Every section is on by default; `false` turns one off.

- **Pieces**: pill buttons in four states, icon buttons, round buttons, toggles, checkboxes and radios, slanted or capsule bars (frame, fill and pre-filled levels, horizontal and vertical), glowing frames, panels with and without a screen, gems and orbs, shields, crests and winged badges, stars, hearts, LEDs and spinners. All are drawn as shaded vector shapes, so they stay sharp at any size.
- **Sizes**: pieces are designed at SpriteForge's 1x sizes in units; `scale` (default 4) sets the PNG size, so the default 480x270 reference resolution becomes 1920x1080, and `export_scales` adds more atlases in `x<N>/`.
- **Alive where it helps**: toggles slide with an ease-out (`turn_on`, `turn_off`), spinners loop, and glowing frames pulse. Each has a sheet, an animated SVG and a GIF.
- **9-slice**: buttons, bar frames and fills, frames and panels carry borders in the atlas JSON, scaled to the PNG size. Check the stretched tests in the preview.

## Card games (a hand of cards from one spec)

For card-battle games (Clash Royale style), write a spec with a `"cards"` block; see `examples/cards_arena.json` and *Cards (`cards`)* in `references/spec-format.md`. List the real cards with name, cost and rarity, and point `portrait` at the game's own sprites when they exist (PNGs are traced into vector shapes) so the hand matches the arena. Keep names short enough for the banner (lint says when one is not), and check the preview for the cost numbers, the four rarities and the grey disabled cards.

## Magic VFX (spell packs coloured by element)

For spells, write a spec with a `"magic"` block; see `examples/magic_spells.json` and *Magic (`magic`)* in `references/spec-format.md`.

- **One effect, many elements**: each effect is drawn once as glowing marks, then coloured with each element's ramp, from a dark tint to a white-hot core. Every element row has the same timing and silhouette. Nine elements by default (fire, arcane, ice, nature, earth, wind, spirit, blood, void), plus holy, lightning, poison or your own ramp.
- **Styles**: one-shots (`pinwheel`, `burst`, `beam`) build up, peak and fade in one clip; phased styles (`vortex`, `portal`, `projectile`) have an `initial` clip, a seamless `loop` and an `end` or `impact`. Keep the loop as long as the spell lives.
- **Vector bands**: each mark is cut into nested shapes, one per ramp step, so the glow keeps clean cel-shaded bands at any `scale` (default 2) and in the SVGs.
- **Engine**: the sheets are meant for an additive material on a front layer (`meta.vfx`); check them in the preview and GIFs on a dark background, never on white.

## Tracing a picture (`vectorize` and `image`)

- `vectorforge.py vectorize picture.png art/thing.json --colors 8 --size 64` traces a reference into a spec of editable `path` shapes (one per colour, largest first, holes kept), ready to split into parts and animate.
- A part can also trace on the fly: `"image": {"path": "assets/ref.png", "box": [x0, y0, x1, y1], "colors": 8}` (`imported_orb.json`). Add `"pixel_art": true` to keep hard pixel corners.
- Traced shapes are a starting point: clean the main contours by hand for hero assets.

**Lit 2D**: when the game uses URP 2D lights (torches, spells, day and night), render with `--normals` or set `"normal_map": true` (in the game style for every asset); the importer wires the normal maps to the sprites.

**Mobile**: for phone games put `"target": "mobile"` in the game style (or a spec): plain sprites render at a phone-friendly size, and the importer compresses with ASTC and keeps sheets under 2048 px. Use `"target": "pc"` for desktop games. Tell the user about *Tools → VectorForge → Build Game Sprite Atlases* once the art is in Unity.

**Game style**: for a game with several assets, write one `game_style.json` at the root of its art folder (palette, `unity.ppu`, outline, `scale`, `max_colors`, `sizes` per role in design units) before drawing, give each spec a `"role"`, and run `python "<skill dir>/scripts/vectorforge.py" audit "<art folder>"` after a batch to catch a mixed world scale, wrong sizes and blurry low-density sheets. See `references/spec-format.md` (Game style).

## Engine import

### Unity

1. `python "<skill dir>/scripts/vectorforge.py" install-unity <UnityProject>` copies the importer, runtime components and shaders into `Assets/VectorForge/`.
2. Copy the render folder anywhere under `Assets/`. Each `*_sheet.png` + `.json` is imported automatically: Sprite (Multiple) sliced into named frames with the pivot and 9-slice borders, **Bilinear** filtering, no compression, PPU from `unity.ppu` (times `scale`), one AnimationClip per animation with the frame durations, an Animator Controller, and prefabs for VFX. Character sheets (an `idle` or `stand` plus other actions) get a game-ready Animator (`Speed` for idle/walk/run, `DirX`/`DirY` facing, a trigger per action, `Dead`), AnimationEvents for `strike`/`spawn`/`hit`/`ground` (move or add them with the spec's `"events"` block) and `<name>_Character.prefab` with `VectorForgeCharacter` (`Move`, `Play("attack")`, `SetHold`, `Die`, `onEvent`). Name animations `idle`, `walk`, `run`, `attack`, `hurt`, `death`, with `_down`/`_up`/`_left`/`_right` for directions, so this works out of the box. Each frame also carries a `hurtbox` and attack frames a `hitbox`; the prefab gets a `BoxCollider2D` that follows the body and `VectorForgeHitboxes` (`onHit` once per target per swing). Interior floor props get a `footprint` physics shape. *Tools → VectorForge → Reimport VectorForge Assets* redoes it.
3. For true vector sprites in Unity, install **Vector Graphics** (`com.unity.vectorgraphics`), keep the `svg/` folder, and run *Tools → VectorForge → Build Clips From SVG Frames* on a selected `*_sheet.json`; it builds clips and an Animator from the per-frame SVG sprites.
4. UI: *Tools → VectorForge → UI → Setup Canvas Scaler* (1280×720, 1920×1080, 720×1280, 1080×1920) and *Create Sprite Atlas From Selected Folder*. Use the button state PNGs with Sprite Swap, Image type Sliced for 9-slice.
5. Characters: *Tools → VectorForge → Characters → Add Layer Sheet To Selected Character...* adds a synced equipment layer (`VectorForgeEquipment`).
6. Runtime helpers: `VectorForgeBar`, `VectorForgeUITransition`, `VectorForgeBob`, `VectorForgeHitstop`, `VectorForgeVFX`, `VectorForgeParallax`.

### Godot

Import the `svg/` frames (Godot rasterises SVG at import; set the import *Scale* for the size you need) or the PNG sheet. The JSON carries `godot_patch_margins` for NinePatchRect and the frame list for SpriteFrames.

### Web, Figma, Inkscape

The SVGs are plain SVG 1.1 with gradients and clip paths; the animated SVGs play in any browser.
