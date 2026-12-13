---
description: Create and animate vector game art (SVG + PNG at any size) with VectorForge
argument-hint: <what to draw: character, enemy, item, background, tileset, scenery or level pack, interior, button, icon set, effect... view, animations or states, display size>
---

Use the vector-forge skill to create this game art: $ARGUMENTS

The renderer is at `${CLAUDE_PLUGIN_ROOT}/skills/vector-forge/scripts/vectorforge.py`.
If the request leaves out the view, size or animations, choose sensible defaults (for example a 32-unit side-view character with idle, or normal/hover/pressed/disabled for a button) and say which you chose.
For characters, start from the chibi kit (`vectorforge.py kit --list`) when it fits; for a whole animated cast (heroes, enemies, animals, top-down in 4 or 8 directions), use an `actor` spec. For a whole game UI (buttons, bars, frames, panels, icons, spinners), use a `uikit` spec. For spells and magic effects in several elements, use a `magic` spec. For rooms and houses, use an `interior` spec (floors, walls, border and furniture as separate pieces). For a whole level (terrain, platforms, sky, city, props, items), use a `scenery` spec. Build backgrounds and scenery from separate pieces and give them gentle animation.
Render, review the preview image, refine it, then report the output files and the import steps for the user's engine.
