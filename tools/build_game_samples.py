#!/usr/bin/env python3
"""Build the README pictures for the game features.

Renders the humanoid and interior examples into a temporary folder and draws:
  samples/game/animator_events.png   Animator states, triggers and events on their frames
  samples/game/hitboxes.gif          hurtbox and hitbox per attack frame, plus a furniture footprint
  samples/game/normal_lighting.gif   sprite, normal map and a 2D light moving around it
  samples/game/equipment_layers.png  body, sword layer and both together
and prints a folder audit against a game style, for the README.

Run from the repository root:  python tools/build_game_samples.py
"""
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SKILL = next((ROOT / "plugins").glob("*/skills/*"))
CLI = next((SKILL / "scripts").glob("*forge.py"))
EXAMPLES = SKILL / "examples"
OUT = ROOT / "samples" / "game"
PIXEL = CLI.name == "spriteforge.py"      # pixel art scales with NEAREST, vector art smoothly
BG = (30, 33, 44, 255)
PANEL = (44, 48, 63, 255)
TEXT = (232, 234, 240, 255)
MUTED = (160, 166, 182, 255)
EVENT = (255, 196, 64, 255)
HURT = (80, 220, 120)
HIT = (255, 80, 80)
FOOT = (90, 170, 255)


def font(size):
    return ImageFont.load_default(size=size)


def render(spec, out, *extra):
    subprocess.run([sys.executable, str(CLI), "render", str(spec), "--out", str(out), *extra],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def scaled(img, factor):
    w, h = max(1, round(img.width * factor)), max(1, round(img.height * factor))
    return img.resize((w, h), Image.NEAREST if PIXEL else Image.LANCZOS)


def frames_of(meta, sheet, tag):
    out = []
    for fr in meta["frames"]:
        if fr["filename"].rsplit("_", 1)[0] == f"{meta['_name']}_{tag}":
            r = fr["frame"]
            out.append((fr, sheet.crop((r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"]))))
    return out


def load_character(folder):
    sheet_json = next(p for p in sorted(folder.glob("*_sheet.json"))
                      if json.load(open(p))["meta"].get("animator"))
    meta = json.load(open(sheet_json))
    meta["_name"] = sheet_json.name[:-len("_sheet.json")]
    sheet = Image.open(sheet_json.with_suffix(".png")).convert("RGBA")
    return meta, sheet, sheet_json


def with_layer(meta, sheet, sheet_json):
    """The body sheet with the first equipment layer drawn on top, as the game shows it."""
    spec = json.load(open(EXAMPLES / "humanoid.json"))
    layer = sheet_json.parent / f"{meta['_name']}_{next(iter(spec['layers']))}_sheet.png"
    return Image.alpha_composite(sheet, Image.open(layer).convert("RGBA")) if layer.exists() else sheet


def char_scale(meta):
    cell = meta["meta"]["cell"]
    return 3 if PIXEL else 120 / cell["h"]


def label(draw, xy, text, size=14, fill=TEXT, anchor="la"):
    draw.text(xy, text, font=font(size), fill=fill, anchor=anchor)


# ----------------------------------------------------------------- animator

def animator_picture(meta, sheet):
    anim = meta["meta"]["animator"]
    events = {}
    for ev in meta["meta"].get("events", []):
        events.setdefault((ev["tag"], ev["frame"]), []).append(ev["name"])
    k = char_scale(meta)
    cw, ch = [round(v * k) for v in (meta["meta"]["cell"]["w"], meta["meta"]["cell"]["h"])]
    left, gap, row_h = 190, 8, ch + 44
    rows = []
    loco = [s for s in anim["states"] if s["role"] == "locomotion"]
    if loco:
        rows.append(("Speed", "float", [(s["clips"][0]["tag"], 0, f"{s['name']}  {s['speed']:g}") for s in loco]))
    for s in anim["states"]:
        if s["role"] == "locomotion":
            continue
        tag = s["clips"][0]["tag"]
        n = len(frames_of(meta, sheet, tag))
        kind = "bool" if s["role"] == "death" or s["role"] == "hold" else "trigger"
        rows.append((s["param"], kind, [(tag, i, None) for i in range(n)]))
    cols = max(len(r[2]) for r in rows)
    W = left + cols * (cw + gap) + 16
    H = 64 + len(rows) * row_h + 10
    img = Image.new("RGBA", (W, H), BG)
    d = ImageDraw.Draw(img)
    label(d, (16, 14), "Animator built on import", 20)
    label(d, (16, 40), "Speed blends idle, walk and run. Actions are triggers from Any State. "
          "Gold tags are AnimationEvents on their frame.", 13, MUTED)
    y = 64
    for param, kind, cells in rows:
        label(d, (16, y + ch // 2 - 10), param, 17)
        label(d, (16, y + ch // 2 + 12), kind, 13, MUTED)
        x = left
        for tag, i, caption in cells:
            fr = frames_of(meta, sheet, tag)[i][1]
            d.rounded_rectangle((x - 2, y - 2, x + cw + 2, y + ch + 2), 6, fill=PANEL)
            evs = events.get((tag, i), [])
            if evs:
                d.rounded_rectangle((x - 2, y - 2, x + cw + 2, y + ch + 2), 6, outline=EVENT, width=3)
            img.alpha_composite(scaled(fr, k), (x, y))
            if caption:
                label(d, (x + cw // 2, y + ch + 6), caption, 13, MUTED, "ma")
            elif evs:
                label(d, (x + cw // 2, y + ch + 6), ", ".join(evs), 14, EVENT, "ma")
            else:
                label(d, (x + cw // 2, y + ch + 6), str(i), 12, MUTED, "ma")
            x += cw + gap
        y += row_h
    return img


# ----------------------------------------------------------------- hitboxes

def box_overlay(size, box, colour, k):
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    if box:
        x, y, w, h = [round(v * k) for v in box]
        d = ImageDraw.Draw(layer)
        d.rectangle((x, y, x + w - 1, y + h - 1), fill=colour + (40,), outline=colour + (255,), width=2)
    return layer


def hitbox_gif(meta, sheet, atlas_json, out):
    k = char_scale(meta) * 1.3
    attack = frames_of(meta, sheet, "attack")
    atlas = json.load(open(atlas_json))
    atlas_img = Image.open(atlas_json.with_suffix(".png")).convert("RGBA")
    bed = next(s for s in atlas["sprites"] if s.get("footprint") and s.get("kind") == "double_bed") \
        if any(s.get("kind") == "double_bed" for s in atlas["sprites"]) \
        else next(s for s in atlas["sprites"] if s.get("footprint"))
    piece = atlas_img.crop((bed["x"], bed["y"], bed["x"] + bed["w"], bed["y"] + bed["h"]))
    pk = (attack[0][1].height * k) / piece.height
    piece_big = scaled(piece, pk)
    piece_big.alpha_composite(box_overlay(piece_big.size, bed["footprint"], FOOT, pk))
    cw, ch = scaled(attack[0][1], k).size
    W = 32 + cw + 48 + piece_big.width + 32
    H = 56 + max(ch, piece_big.height) + 40
    frames, durations = [], []
    for fr, cell in attack:
        img = Image.new("RGBA", (W, H), BG)
        d = ImageDraw.Draw(img)
        big = scaled(cell, k)
        big.alpha_composite(box_overlay(big.size, fr.get("hurtbox"), HURT, k))
        big.alpha_composite(box_overlay(big.size, fr.get("hitbox"), HIT, k))
        d.rounded_rectangle((24, 48, 24 + cw + 16, 56 + ch + 8), 8, fill=PANEL)
        img.alpha_composite(big, (32, 56))
        px = 32 + cw + 48
        d.rounded_rectangle((px - 8, 48, px + piece_big.width + 8, 56 + piece_big.height + 8), 8, fill=PANEL)
        img.alpha_composite(piece_big, (px, 56))
        label(d, (24, 14), "hurtbox", 16, HURT + (255,))
        label(d, (104, 14), "hitbox", 16, HIT + (255,))
        label(d, (172, 14), "footprint", 16, FOOT + (255,))
        label(d, (24, H - 28), "attack frames", 13, MUTED)
        label(d, (px, H - 28), "furniture collider", 13, MUTED)
        frames.append(img.convert("RGB"))
        durations.append(max(fr.get("duration", 100), 60) * 3)
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)


# ----------------------------------------------------------------- normal maps

def light(albedo, normal, lx, ly, height):
    a, n = albedo.load(), normal.load()
    out = Image.new("RGBA", albedo.size, (0, 0, 0, 0))
    o = out.load()
    for y in range(albedo.height):
        for x in range(albedo.width):
            r, g, b, al = a[x, y]
            if al == 0:
                continue
            nr, ng, nb = n[x, y][:3]
            nx, ny, nz = nr / 127.5 - 1, ng / 127.5 - 1, nb / 127.5 - 1
            vx, vy, vz = lx - x, -(ly - y), height
            ln = math.sqrt(vx * vx + vy * vy + vz * vz) or 1
            dist = max(0.35, 1 - ln / (max(albedo.size) * 1.2))
            diff = max(0.0, (nx * vx + ny * vy + nz * vz) / ln) * dist
            f = 0.3 + 1.35 * diff
            o[x, y] = (min(255, int(r * f * 1.08)), min(255, int(g * f * 0.98)), min(255, int(b * f * 0.82)), al)
    return out


def normal_gif(meta, sheet, sheet_json, atlas_json, out):
    n_sheet = Image.open(str(sheet_json.with_suffix("")) + "_normal.png").convert("RGBA")
    fr = frames_of(meta, sheet, "idle")[0][0]["frame"]
    box = (fr["x"], fr["y"], fr["x"] + fr["w"], fr["y"] + fr["h"])
    alb, nrm = sheet.crop(box), n_sheet.crop(box)
    atlas = json.load(open(atlas_json))
    a_img = Image.open(atlas_json.with_suffix(".png")).convert("RGBA")
    a_nrm = Image.open(str(atlas_json.with_suffix("")) + "_normal.png").convert("RGBA")
    props = [s for s in atlas["sprites"] if s.get("group") == "prop"][:4]
    walls = [s for s in atlas["sprites"] if s.get("group") == "wall"][:1]
    floors = [s for s in atlas["sprites"] if s.get("group") == "floor"][:1]
    # a small room strip: wall on top, floor below, furniture in front
    tile = floors[0]["w"]
    strip_w = sum(p["w"] for p in props) + tile
    wall_h = walls[0]["h"] if walls else tile
    room = Image.new("RGBA", (strip_w, wall_h + tile * 2), (0, 0, 0, 0))
    room_n = Image.new("RGBA", room.size, (128, 128, 255, 0))

    def put(s, x, y):
        c = (s["x"], s["y"], s["x"] + s["w"], s["y"] + s["h"])
        room.alpha_composite(a_img.crop(c), (x, y))
        room_n.alpha_composite(a_nrm.crop(c), (x, y))
    for x in range(0, strip_w, tile):
        if walls:
            put(walls[0], x, 0)
        for y in range(wall_h, room.height, tile):
            put(floors[0], x, y)
    x = tile // 2
    for p in props:
        put(p, x, room.height - p["h"] - tile // 2)
        x += p["w"]
    if not PIXEL:
        f = 128 / alb.height
        alb, nrm = alb.resize((round(alb.width * f), 128), Image.LANCZOS), nrm.resize((round(alb.width * f), 128), Image.LANCZOS)
        g = 128 / room.height
        room = room.resize((round(room.width * g), 128), Image.LANCZOS)
        room_n = room_n.resize(room.size, Image.LANCZOS)
    subjects = [(alb, nrm, 4 if PIXEL else 1.1), (room, room_n, 2 if PIXEL else 1.1)]
    sizes = [scaled(sub[0], sub[2]).size for sub in subjects]
    W = 24 + 3 * max(w for w, _ in sizes) + 2 * 16 + 24
    H = 40 + sum(h + 20 for _, h in sizes) + 4
    frames = []
    steps = 16
    for t in range(steps):
        ang = 2 * math.pi * t / steps
        img = Image.new("RGBA", (W, H), BG)
        d = ImageDraw.Draw(img)
        col = max(w for w, _ in sizes) + 16
        for i, name in enumerate(("sprite", "normal map", "lit by a moving 2D light")):
            label(d, (24 + i * col, 12), name, 15, MUTED)
        y = 40
        for (albedo, norm, k), (w, h) in zip(subjects, sizes):
            lx = albedo.width / 2 + math.cos(ang) * albedo.width * 0.42
            ly = albedo.height * 0.5 + math.sin(ang) * albedo.height * 0.42
            lit = light(albedo, norm, lx, ly, max(albedo.width, albedo.height) * 0.3)
            for i, im in enumerate((albedo, norm, lit)):
                x = 24 + i * col
                d.rounded_rectangle((x - 6, y - 6, x + w + 6, y + h + 6), 6,
                                    fill=(12, 13, 18, 255) if i == 2 else PANEL)
                img.alpha_composite(scaled(im, k), (x, y))
                if i == 2:
                    cx, cy = x + lx * k, y + ly * k
                    d.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=(255, 226, 150, 255))
            y += h + 20
        frames.append(img.convert("RGB"))
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=120, loop=0, optimize=True)


# ----------------------------------------------------------------- equipment layers

def layers_picture(meta, sheet, sheet_json):
    spec = json.load(open(EXAMPLES / "humanoid.json"))
    layer_name = next(iter(spec["layers"]))
    layer_json = sheet_json.parent / f"{meta['_name']}_{layer_name}_sheet.json"
    layer = Image.open(layer_json.with_suffix(".png")).convert("RGBA")
    k = char_scale(meta)
    walk = frames_of(meta, sheet, "attack")
    cw, ch = scaled(walk[0][1], k).size
    left = 120
    W = left + len(walk) * (cw + 8) + 16
    H = 20 + 3 * (ch + 12) + 10
    img = Image.new("RGBA", (W, H), BG)
    d = ImageDraw.Draw(img)
    for row, name in enumerate(("body", layer_name, "together")):
        y = 20 + row * (ch + 12)
        label(d, (16, y + ch // 2 - 8), name, 16, TEXT if row == 2 else MUTED)
        for i, (fr, cell) in enumerate(walk):
            r = fr["frame"]
            lay = layer.crop((r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"]))
            pic = cell if row == 0 else lay if row == 1 else Image.alpha_composite(cell.copy(), lay)
            x = left + i * (cw + 8)
            d.rounded_rectangle((x - 2, y - 2, x + cw + 2, y + ch + 2), 6, fill=PANEL)
            img.alpha_composite(scaled(pic, k), (x, y))
    return img


# ----------------------------------------------------------------- audit

def audit_text(tmp):
    folder = tmp / "audit_demo"
    (folder / "enemies").mkdir(parents=True)
    style = {"name": "my-game", "palette": "sweetie16", "unity": {"ppu": 16},
             "sizes": {"enemy": [32, 32]}}
    json.dump(style, open(folder / "game_style.json", "w"))
    slime = json.load(open(EXAMPLES / "slime.json"))
    slime["role"] = "enemy"
    json.dump(slime, open(folder / "enemies" / "slime.json", "w"))
    gem = json.load(open(EXAMPLES / ("gem_256.json" if PIXEL else "gem.json")))
    slime.pop("unity", None)
    gem.setdefault("unity", {})["ppu"] = 100
    json.dump(gem, open(folder / "gem.json", "w"))
    for spec in [folder / "enemies" / "slime.json", folder / "gem.json"]:
        render(spec, spec.parent / spec.stem)
    res = subprocess.run([sys.executable, str(CLI), "audit", str(folder)], capture_output=True, text=True)
    return (res.stdout + res.stderr).replace(str(folder), "art")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        render(EXAMPLES / "humanoid.json", tmp / "hero", "--normals")
        render(EXAMPLES / "interior_home.json", tmp / "home", "--normals")
        meta, sheet, sheet_json = load_character(tmp / "hero")
        atlas_json = sorted((tmp / "home").glob("*_16_atlas.json"))[0]
        big_atlas = sorted((tmp / "home").glob("*_atlas.json"), key=lambda p: int(p.name.split("_")[-2]))[-1]
        dressed = with_layer(meta, sheet, sheet_json)
        animator_picture(meta, dressed).convert("RGB").save(OUT / "animator_events.png", optimize=True)
        hitbox_gif(meta, dressed, atlas_json if PIXEL else big_atlas, OUT / "hitboxes.gif")
        normal_gif(meta, sheet, sheet_json, atlas_json if PIXEL else big_atlas, OUT / "normal_lighting.gif")
        layers_picture(meta, sheet, sheet_json).convert("RGB").save(OUT / "equipment_layers.png", optimize=True)
        print(audit_text(tmp))
    for p in sorted(OUT.iterdir()):
        print(p.relative_to(ROOT), p.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
