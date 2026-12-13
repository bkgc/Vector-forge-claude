# VectorForge for Claude Code

**Vector game art made by Claude: sprites, animations, game UI and VFX as SVG, plus PNG spritesheets at any resolution, imported into Unity automatically.**

*[Español más abajo](#español).*

VectorForge is a [Claude Code](https://claude.com/claude-code) plugin and the vector sibling of [SpriteForge](https://github.com/bkgc/SpriteForge-Claude). Describe what you need (*"a slime enemy with idle, hop and death"*, *"a button with hover and pressed states and six icons"*) and Claude designs it as a small JSON spec of curves and gradients, renders it, looks at the result and refines it. Everything runs locally with Python + Pillow: no accounts, no API keys, no credits.

![Hero attack](samples/humanoid_attack.gif) ![Hero run](samples/humanoid_run.gif) ![Robot walk](samples/robot_walk.gif) ![Slime hop](samples/slime_hop.gif) ![Top-down walk](samples/topdown_hero_walk_down.gif) ![Isometric cast](samples/iso_mage_cast_front.gif)

![Potion](samples/potion_idle.gif) ![Gem spin](samples/gem_spin.gif) ![Button sheen](samples/ui_button_shine.gif)

![Colour variants, hit flash and silhouette](samples/variants.png)

![UI: button states, icon set, banner with vector text, 9-slice panel, bar and cursor](samples/ui_overview.png)

![VFX: explosion, smoke, fire, slash, hit spark and dust](samples/vfx_overview.png)

The two animated SVGs in [`samples/`](samples) ([hero attack](samples/humanoid_attack.svg), [slime hop](samples/slime_hop.svg)) play in any browser.

## Why vector

- **One master, any size.** The spec is drawn once in design units. VectorForge writes it as SVG and rasterises it with its own anti-aliased renderer at whatever size the game needs (`scale`, plus `export_scales` for extra sizes). A 4K export is drawn from the curves, not upscaled.
- **Smooth, modern look.** Curves, gradients, gloss highlights, soft shadows and smooth outlines, with sub-unit motion and easing in the animations.
- **Engine friendly.** PNG sheets work everywhere; the per-frame SVGs go to Unity's Vector Graphics package, Godot (native SVG import), Figma, Inkscape and the web.

## Features

- **Characters with full rigs**: parts with pivots and parents, rotation and squash & stretch, eased keyframes, per-frame timing (holds), follow-through delays, smear frames, and derived animations (`flip_x`, `reverse`, `pingpong`). Templates for a side-view humanoid (idle, walk, run, jump, attack, hurt, death), a jointed robot, a 4-direction top-down hero and an isometric mage.
- **Chibi kit**: `vectorforge.py kit hero.json --preset knight` builds a complete animated character from vector pieces (13 heads, 8 hats, 9 bodies, arms, legs, 11 weapons, 2 shields, 5 colour slots), with 24 presets (knight, wizard, archer, goblin, skeleton, witch, ninja, reaper…) and 5 monsters (slime, bat, ghost, mushroom, wisp). Enemies get a readable wind-up; players respond on the first frame.
- **Worlds by pieces**: parallax backgrounds by depth with atmospheric haze and seamless wrapping, where every tree, cloud, rock and house is also exported as its own SVG and PNG; 47-tile blob autotilesets with variants, a bitmask lookup and Unity Rule Tile rules; scenery generators (ground, paths, brick and stone walls, shingle roofs, houses with chimney smoke, doors, windows, fences, crops, ponds, trees, rocks, barrels, lamps, wells) that sway, ripple, smoke and glow so the scene feels alive.
- **Interiors by pieces**: a room kit with seamless floors (planks, herringbone, parquet, checker, tiles, bricks, stone, carpet, mosaic) and walls, a room border autotile and 28 pieces of furniture, where clocks tick, plants sway, lamps and TVs glow, stoves burn and sinks drip; exported as an atlas at any size with Unity Rule Tiles and looping clips.
- **Characters and animals drawn by code**: humanoids with hair, hats, weapons, shields and capes, seven animal species and a mushroom enemy, in side view or top-down with 4 or 8 directions, with attacks, casts, jumps, hurts, stuns and deaths, plus shadow, hit-flash, stun and projectile layers, strips, GIFs and portraits.
- **UI kits from one spec**: buttons, icon buttons, toggles, bars, glowing frames, panels, gems, badges, stars, hearts, LEDs and spinners on one material and colour system, as a 9-slice atlas at any size, with sliding toggles, pulsing frames and spinning loaders.
- **Spell VFX by element**: pinwheels, flame bursts, light pillars, vortices, portals and projectiles, each drawn once and coloured in nine elements (or your own), with intro, seamless loop and impact clips and additive-blend data for Unity.
- **Scenery packs by pieces**: level kits with terrain autotiles in 14 themes (side view and top-down), platforms, sky, skyline, building facades, 27 props and item icons in many materials; trees sway, torches flicker, street lamps buzz, the traffic light cycles and coins spin, with a full night version that keeps the lights on.
- **Shapes made for game art**: rounded rects, capsules (limbs), smooth polygons, SVG paths, stars, rings, arcs, sectors, organic blobs, smears, waves, bevels and gradients; linear, radial and ramp fills; `shade` (lit-to-shadow gradient from one light direction) and `gloss`.
- **Variants for games**: recolours that re-render the shading with swapped palette keys (enemy tiers, teams), white hit-flash, silhouettes and outline-only sheets, frame-aligned with the base sheet; equipment and shadow `layers` as synced sheets.
- **Game UI**: bevel buttons with normal / hover / pressed / disabled states and a sheen, 9-slice panels and bars with a damage trail, icon sets, an animated cursor, banners with a built-in vector font (upper and lower case, Spanish accents `¡ ¿ á é ñ`), drop shadows. Lint checks states, contrast and transition timing.
- **VFX that follow the craft**: explosions, fire loops, slashes, hits and dust from organic blobs, white-hot cores that cool down a ramp, erosion from the inside out, rings that open the centre, ballistic particles (dots, streaks, stars) and fast-in / slow-out timing.
- **Picture tracing**: `vectorize` turns a PNG (yours or AI-generated) into editable vector shapes with holes kept, ready to split into parts and animate.
- **Quality rules built in**: Claude follows a checklist (silhouette, limited hue-shifted palette, one light, one outline rule, anticipation by role, holds, squash & stretch with constant volume, follow-through, margin and fixed baseline), and `lint` measures what can be measured on every render, including genre checks for platformer, top-down, isometric, brawler and mobile characters.
- **Unity importer**: drop the output into `Assets/` and get sliced sprites (Bilinear, no compression), pivots, 9-slice borders, PPU, AnimationClips and an Animator Controller automatically, plus additive VFX prefabs, a Canvas Scaler setup, sorting layers, equipment layers and clips built from the SVG frames with Vector Graphics.
- **Self-review**: every render also writes a preview that Claude inspects before handing the art over.

## Install

```
/plugin marketplace add bkgc/Vector-forge-claude
/plugin install vector-forge@vector-forge-marketplace
```

Python 3 with Pillow is needed (`python -m pip install pillow`).

## Use

Ask Claude in plain words, or use the command:

```
/vector a slime enemy, side view, with idle, hop, hurt and death, plus a fire variant and a hit flash
```

Claude writes a spec, renders it, reviews the preview and lists the files. You can also run the renderer yourself:

```
python plugins/vector-forge/skills/vector-forge/scripts/vectorforge.py render art/slime.json --out art/slime
python .../vectorforge.py template --list            # starting points
python .../vectorforge.py kit art/hero.json --preset wizard --primary purple   # chibi kit character
python .../vectorforge.py render "art/bg_*.json" --out art/bg                   # a parallax scene, layer by layer
python .../vectorforge.py render examples/interior_home.json --out art/home   # a furnished room kit
python .../vectorforge.py render examples/scenery_city.json --out art/town    # a city level pack, day and night
python .../vectorforge.py render examples/actor_side_party.json --out art/party  # knight, mage and archer, animated
python .../vectorforge.py render examples/uikit_scifi.json --out art/ui           # a whole UI kit as a 9-slice atlas
python .../vectorforge.py render examples/magic_spells.json --out art/vfx        # six spells in nine elements
python .../vectorforge.py vectorize ref.png art/ref.json --colors 8
python .../vectorforge.py install-unity ~/MyGame      # copies the Unity importer into Assets/VectorForge
```

Each render writes `<name>_sheet.png/.json/.svg`, a self-playing `<name>_<anim>.svg` per animation, `svg/<name>_<anim>_<i>.svg` per frame, a PNG per single-frame state, GIF previews, variant and layer sheets, `x<N>/` extra sizes and `<name>_preview.png`. The spec format is in [`spec-format.md`](plugins/vector-forge/skills/vector-forge/references/spec-format.md) and the examples in [`examples/`](plugins/vector-forge/skills/vector-forge/examples).

## Unity

1. `vectorforge.py install-unity <project>` copies `Editor/`, `Runtime/` and `Shaders/` into `Assets/VectorForge/`.
2. Copy a render folder into `Assets/`. Sheets are sliced and animated on import; *Tools → VectorForge → Reimport VectorForge Assets* redoes it.
3. For true vector sprites, install **Vector Graphics** (`com.unity.vectorgraphics`) and run *Tools → VectorForge → Build Clips From SVG Frames* on a `*_sheet.json`.
4. UI: *Tools → VectorForge → UI → Setup Canvas Scaler* and *Create Sprite Atlas From Selected Folder*. VFX: additive prefabs and *Create Spark Particles From Selected Sprite*.

## Godot

Import the `svg/` frames (set the import *Scale*) or the PNG sheet; the sheet JSON carries `godot_patch_margins` for NinePatchRect.

## Development

```
python -m pip install -r requirements-dev.txt
python tests/test_vectorforge.py -v
VF_UPDATE_GOLDEN=1 python tests/test_vectorforge.py   # after an intended visual change
```

CI validates the manifests, runs the tests (with golden hashes made with the pinned Pillow) and renders every example.

## License

MIT, see [LICENSE](LICENSE).

---

## Español

**Arte vectorial para juegos hecho por Claude: sprites, animaciones, UI y efectos en SVG, más spritesheets PNG a cualquier resolución, con importación automática a Unity.**

VectorForge es un plugin de [Claude Code](https://claude.com/claude-code), el hermano vectorial de [SpriteForge](https://github.com/bkgc/SpriteForge-Claude). Describe lo que necesitas (*"un slime enemigo con idle, salto y muerte"*, *"un botón con estados hover y pressed y seis iconos"*) y Claude lo diseña como un spec JSON de curvas y degradados, lo renderiza, revisa el resultado y lo mejora. Todo corre en tu máquina con Python + Pillow: sin cuentas, sin API keys, sin créditos.

**Por qué vectorial**: se dibuja una sola vez y se exporta a cualquier tamaño (un PNG 4K se dibuja desde las curvas, no se agranda); tiene un acabado suave y moderno (curvas, degradados, brillos, contornos suaves y animación con easing); y sirve en cualquier motor (PNG en todos, SVG por frame para Vector Graphics de Unity, Godot, Figma, Inkscape y la web).

**Qué incluye**: personajes con rig completo (humanoide lateral, robot, héroe top-down de 4 direcciones, mago isométrico), variantes de color, destello de golpe y siluetas, capas de equipo, UI (botones con estados, paneles 9-slice, barras con estela de daño, iconos, cursor, banners con fuente vectorial con acentos), efectos (explosión, fuego en bucle, corte, impacto, polvo, partículas), un kit chibi (`vectorforge.py kit --preset knight`: 24 personajes y 5 monstruos armados con piezas vectoriales), fondos por capas de profundidad con neblina y bucle sin costuras, exportados también pieza por pieza (cada árbol, nube, roca o casa en su propio SVG y PNG), tilesets autotile de 47 piezas con reglas para Unity, interiores por piezas (pisos y paredes sin costuras, borde autotile y 28 muebles, con reloj, plantas, lámparas, tele, cocina y lavabo animados), paquetes de escenario por piezas (terreno autotile en 14 temas, plataformas, cielo, siluetas de ciudad, fachadas, 27 objetos y objetos de inventario, con árboles que se mecen, antorchas, faroles, semáforo, monedas que giran y versión de noche), kits de interfaz completos desde un solo spec (botones, interruptores animados, barras, marcos que brillan, paneles, gemas, insignias, estrellas, corazones y cargadores, en atlas 9-slice a cualquier tamaño), hechizos por elemento (remolinos, llamaradas, pilares de luz, vórtices, portales y proyectiles, dibujados una vez y coloreados en nueve elementos o con tu propia rampa, con inicio, bucle e impacto), personajes y animales hechos por código (humanoides con armas, siete especies de animales y un enemigo hongo, de lado o top-down en 4 u 8 direcciones, con sombra, destello, aturdimiento, proyectiles, tiras, GIF y retratos), generadores de escenario animados (árboles que se mecen, agua, humo de chimenea, faroles, luciérnagas, cascadas), vectorización de imágenes, reglas de calidad con `lint` y un importador de Unity que corta los sprites y crea los clips y el Animator.

**Instalar**:

```
/plugin marketplace add bkgc/Vector-forge-claude
/plugin install vector-forge@vector-forge-marketplace
```

**Usar**: pídeselo a Claude con tus palabras o con `/vector <qué dibujar>`. Para Unity, ejecuta `vectorforge.py install-unity <proyecto>` y copia la carpeta generada dentro de `Assets/`.
