#!/usr/bin/env python3
"""Rebuild the README gallery in samples/gallery/ from the bundled examples.

    python tools/build_gallery.py            # renders the examples it needs
    python tools/build_gallery.py --from DIR # reuse renders in DIR/<example>/

Only Pillow is needed. Every picture is downscaled and palette-reduced so the
gallery stays small; the full-size outputs come from rendering the examples.
"""
import argparse, os, subprocess, sys, tempfile
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "plugins", "vector-forge", "skills", "vector-forge")
CLI = os.path.join(SKILL, "scripts", "vectorforge.py")
OUT = os.path.join(ROOT, "samples", "gallery")

NEEDED = ["bg_sky", "bg_clouds", "bg_mountains", "bg_forest_far", "bg_forest_near",
          "bg_foreground", "bg_waterfall", "env_village", "env_farm", "env_props",
          "tileset_grass", "interior_home", "scenery_city", "scenery_platformer",
          "actor_side_party", "actor_animals", "actor_mushroom", "actor_topdown_hero",
          "kit_knight", "kit_archer", "kit_wizard", "kit_farmer", "kit_goblin",
          "kit_skeleton", "kit_custom", "kit_slime", "kit_bat", "kit_ghost",
          "uikit_scifi", "cards_arena", "magic_spells", "ui_banner", "ui_bar", "ui_cursor",
          "vfx_dust", "vfx_hit", "imported_orb"]


def render(src):
    for name in NEEDED:
        d = os.path.join(src, name)
        if os.path.isdir(d):
            continue
        spec = os.path.join(SKILL, "examples", name + ".json")
        subprocess.run([sys.executable, CLI, "render", spec, "--out", d],
                       check=True, cwd=SKILL, stdout=subprocess.DEVNULL)


def frames(path):
    im = Image.open(path)
    out, durs = [], []
    for i in range(getattr(im, "n_frames", 1)):
        im.seek(i)
        out.append(im.convert("RGBA").copy())
        durs.append(im.info.get("duration", 100))
    return out, durs


def sheet_frames(path, cell_w):
    im = Image.open(path).convert("RGBA")
    return [im.crop((x, 0, x + cell_w, im.height)) for x in range(0, im.width, cell_w)]


def fit(im, width):
    if im.width <= width:
        return im
    h = round(im.height * width / im.width)
    return im.resize((width, h), Image.LANCZOS)


def save_png(im, name, width=None, colors=128):
    if width:
        im = fit(im, width)
    im = im.convert("RGBA").quantize(colors, method=Image.FASTOCTREE)
    im.save(os.path.join(OUT, name), optimize=True)


def save_gif(fr, name, duration, width=None, colors=96):
    if width:
        fr = [fit(f, width) for f in fr]
    pal = fr[0].convert("RGB")
    strip = Image.new("RGB", (pal.width, pal.height * min(len(fr), 8)))
    step = max(1, len(fr) // 8)
    for k, f in enumerate(fr[::step][:8]):
        strip.paste(f.convert("RGB"), (0, k * pal.height))
    ref = strip.quantize(colors, method=Image.MEDIANCUT)
    out = [f.convert("RGB").quantize(palette=ref, dither=Image.NONE) for f in fr]
    out[0].save(os.path.join(OUT, name), save_all=True, append_images=out[1:],
                duration=duration, loop=0, optimize=True, disposal=1)


def copy_gif(src, name, width=None, colors=96):
    fr, d = frames(src)
    save_gif(fr, name, d, width, colors)


def parallax(src):
    W, H = 512, 288
    layers = [("bg_sky/forest_sky_sheet.png", 0), ("bg_clouds/forest_clouds_sheet.png", 1),
              ("bg_mountains/forest_mountains_sheet.png", 2),
              ("bg_forest_far/forest_far_sheet.png", 4),
              ("bg_forest_near/forest_near_sheet.png", 8),
              ("bg_foreground/forest_foreground_sheet.png", 16)]
    loaded = [(sheet_frames(os.path.join(src, p), W), v) for p, v in layers]
    out = []
    for t in range(16):
        canvas = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        for fr, v in loaded:
            f = fr[(t // 2) % len(fr)]
            off = (t * v) % W
            canvas.alpha_composite(f, (-off, 0))
            if off:
                canvas.alpha_composite(f, (W - off, 0))
        out.append(canvas)
    save_gif(out, "parallax_forest.gif", 140, colors=128)


def row(paths, name, pad=8, bg=(40, 42, 54), scale=1, colors=96):
    loaded = [frames(p) for p in paths]
    n = max(len(f) for f, _ in loaded)
    h = max(f[0].height for f, _ in loaded)
    w = sum(f[0].width for f, _ in loaded) + pad * (len(loaded) + 1)
    out = []
    for t in range(n):
        c = Image.new("RGBA", (w, h + 2 * pad), bg + (255,))
        x = pad
        for fr, _ in loaded:
            f = fr[t % len(fr)]
            c.alpha_composite(f, (x, pad + h - f.height))
            x += f.width + pad
        if scale != 1:
            c = c.resize((round(c.width * scale), round(c.height * scale)), Image.LANCZOS)
        out.append(c)
    save_gif(out, name, loaded[0][1][0], colors=colors)


def stack(paths, name, width, bg=(22, 22, 30), colors=128, step=1):
    loaded = [frames(p) for p in paths]
    loaded = [([fit(f, width) for f in fr][::step], [x * step for x in d]) for fr, d in loaded]
    n = max(len(f) for f, _ in loaded)
    h = sum(f[0].height for f, _ in loaded)
    out = []
    for t in range(n):
        c = Image.new("RGBA", (width, h), bg + (255,))
        y = 0
        for fr, _ in loaded:
            c.alpha_composite(fr[t % len(fr)], (0, y))
            y += fr[0].height
        out.append(c)
    save_gif(out, name, loaded[0][1][0], colors=colors)


def build(src):
    os.makedirs(OUT, exist_ok=True)
    j = lambda *p: os.path.join(src, *p)
    # Backgrounds and environments
    parallax(src)
    copy_gif(j("bg_waterfall", "waterfall_flow.gif"), "waterfall_flow.gif")
    copy_gif(j("env_village", "village_breeze.gif"), "village_breeze.gif", 448)
    copy_gif(j("env_farm", "farm_breeze.gif"), "farm_breeze.gif", 448)
    save_png(Image.open(j("env_props", "props_preview.png")), "props_preview.png", 900)
    save_png(Image.open(j("tileset_grass", "grass_preview.png")), "tileset_grass.png", 400)
    # Interiors and scenery
    copy_gif(j("interior_home", "home_demo.gif"), "interior_home.gif", 480, 128)
    save_png(Image.open(j("scenery_city", "town_32_side_demo.png")), "town_day.png", 480)
    copy_gif(j("scenery_city", "town_night_side_demo.gif"), "town_night.gif", 480)
    save_png(Image.open(j("scenery_city", "town_32_top_demo.png")), "town_top.png", 360)
    copy_gif(j("scenery_platformer", "meadow_side_demo.gif"), "meadow_platformer.gif", 480)
    # Characters
    save_png(Image.open(j("actor_side_party", "party_preview.png")), "party.png", 520)
    save_png(Image.open(j("actor_animals", "critters_preview.png")), "critters.png", 300)
    save_png(Image.open(j("actor_mushroom", "mushroom_pack_preview.png")), "mushrooms.png", 340)
    save_png(Image.open(j("actor_topdown_hero", "hero8_preview.png")), "hero8.png", 300)
    kits = ["knight", "archer", "wizard", "farmer", "goblin", "skeleton", "custom",
            "slime", "bat", "ghost"]
    row([j("kit_" + k, "kit_%s_idle.gif" % k) for k in kits], "kit_lineup.gif")
    # UI, effects and import
    save_png(Image.open(j("uikit_scifi", "scifi_ui_preview.png")), "scifi_ui.png", 560)
    save_png(Image.open(j("cards_arena", "cards_arena_preview.png")), "cards_kit.png", 420)
    copy_gif(j("ui_banner", "ui_banner_pulse.gif"), "banner_pulse.gif", 360)
    copy_gif(j("ui_bar", "ui_bar_demo_damage.gif"), "bar_damage.gif")
    row([j("ui_cursor", "ui_cursor_idle.gif"), j("ui_cursor", "ui_cursor_select.gif")],
        "cursors.gif")
    row([j("vfx_dust", "vfx_dust_puff.gif"), j("vfx_hit", "vfx_hit_hit.gif")],
        "dust_hit.gif", scale=0.75)
    ms = lambda e: j("magic_spells", "spells_%s.gif" % e)
    stack([ms("nova"), ms("vortex")], "spells_elements.gif", 480, colors=64, step=2)
    row([ms("bolt"), ms("pillar")], "spells_bolt_pillar.gif", bg=(22, 22, 30))
    copy_gif(j("imported_orb", "imported_orb_float.gif"), "imported_orb.gif", 180)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from", dest="src", help="folder with renders, one subfolder per example")
    a = ap.parse_args()
    if a.src:
        render(a.src)
        build(a.src)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            render(tmp)
            build(tmp)
    total = sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT))
    print("gallery: %d files, %d KB in %s" % (len(os.listdir(OUT)), total // 1024, OUT))


if __name__ == "__main__":
    main()
