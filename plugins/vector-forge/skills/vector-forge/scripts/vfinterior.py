"""VectorForge interiors: a room builder (walls, floors, room border / ceiling autotile) and furniture, drawn
as vectors on a 16-unit design grid in a 3/4 top-down view and exported at any tile size (16, 32, 48, 64 ...).

Every piece is its own sprite: floor tiles, wall rows, the 47 border tiles and each piece of furniture, so a
room is assembled from pieces in the engine. Lamps glow, clocks tick, plants sway, curtains move, the TV
flickers, water ripples and a stove that is on burns: those props export as short looping animations
(animated SVG + frames in the atlas + Unity clips), so a room feels alive.

  floor_nodes(kind, ramp, ...)   one seamless 16x16 floor tile: planks, herringbone, parquet, checker, tiles,
                                 bricks, stone, carpet, mosaic
  wall_nodes(kind, ramp, rows)   one seamless 16-unit wide column of wall, `rows` tiles tall, with a top trim
                                 and a baseboard: plain, stripes, vstripes, dots, wood, panel, bricks, tiles
  border_nodes(...)              RPG Maker A2-style source (32x48) for the room border / ceiling blob autotile
  prop_nodes(kind, ..., t)       furniture and props sized in whole tiles (see PROPS); t is the loop phase 0..1

Everything is deterministic (same spec -> same vectors), drawn from palette ramps ordered dark -> light, with
one outline colour and light from the top-left, so walls, floors and props made separately still match.
"""
from __future__ import annotations

import json
import math
import os
import random

from PIL import Image, ImageDraw, ImageFont

import vfcore as vc
import vfgame  # collision footprints

VF = None  # the vectorforge module, set by register()
T = 16     # design tile size; exports are T * export_scale pixels per tile

# kind -> (tiles wide, tiles tall, placement) ; "wall" props hang on a wall, the others stand on the floor
PROPS = {
    "bed": (1, 2, "floor"), "double_bed": (2, 2, "floor"), "sofa": (2, 2, "floor"), "armchair": (1, 2, "floor"),
    "chair": (1, 2, "floor"), "table": (2, 2, "floor"), "nightstand": (1, 1, "floor"), "desk": (2, 2, "floor"),
    "bookshelf": (1, 2, "floor"), "wardrobe": (2, 2, "floor"), "dresser": (2, 2, "floor"), "rug": (3, 2, "floor"),
    "plant": (1, 2, "floor"), "floor_lamp": (1, 2, "floor"), "table_lamp": (1, 1, "floor"), "tv": (2, 2, "floor"),
    "fridge": (1, 2, "floor"), "stove": (1, 2, "floor"), "counter": (1, 2, "floor"), "sink": (1, 2, "floor"),
    "bathtub": (2, 2, "floor"), "toilet": (1, 2, "floor"), "crate": (1, 1, "floor"),
    "window": (2, 1, "wall"), "door": (1, 2, "wall"), "painting": (1, 1, "wall"), "clock": (1, 1, "wall"),
    "shelf": (2, 1, "wall"),
}
# props that move by default (a stove only while "on": true); "animate": false keeps any prop still
ANIMATED = ("clock", "plant", "floor_lamp", "table_lamp", "tv", "window", "stove", "sink", "bathtub")
FLOORS = ("planks", "herringbone", "parquet", "checker", "tiles", "bricks", "stone", "carpet", "mosaic")
WALLS = ("plain", "stripes", "vstripes", "dots", "wood", "panel", "bricks", "tiles")

# default ramps (forge palette names, dark -> light)
WOOD = ["d0", "d1", "d2", "d3"]
DARK_WOOD = ["w0", "w1", "w2", "w3"]
CLOTH = ["c0", "c1", "c2", "c3"]
LINEN = ["n0", "n1", "n2", "n3"]
METAL = ["m1", "m2", "m3", "m4"]
GLASS = ["a1", "a2", "a3"]
LEAF = ["l1", "l2", "l3", "l4"]
CLAY = ["r1", "r2", "r3", "k2"]
BOOKS = ["c2", "b2", "e2", "o1", "p2", "k1", "a1"]
GLOW = ["o0", "o1", "o2"]

WHITE = (255, 255, 255, 255)
OLW = 1.3  # outline: the silhouette is drawn first in the outline colour with this stroke width


def _hash(*v):
    h = 2166136261
    for x in v:
        for ch in str(x):
            h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h


def _r4(r):
    r = list(r)
    return r + [r[-1]] * (4 - len(r))


def lift(c, k=0.3):
    return vc.mix(c, WHITE, k)


def S(path, fill=None, stroke=None, w=0.6, op=1.0):
    return vc.Shape(path, fill=fill, stroke=stroke, width=w, opacity=op)


def rect(x0, y0, x1, y1, c, op=1.0):
    return S(vc.p_rect(x0, y0, x1, y1), c, op=op)


def line(points, c, w=0.6, op=1.0):
    return vc.Shape(vc.p_polygon(points, closed=False), fill=None, stroke=c, width=w, opacity=op, cap="butt")


def _node_bbox(n):
    if isinstance(n, vc.Group):
        if n.clip:
            return vc.path_bbox([c for p in n.clip for c in p])
        return vc.nodes_bbox(n.children)
    return vc.nodes_bbox([n])


def wrap(nodes, w=T, h=T, wrap_y=True, bg=None):
    """Seamless tile: the background `bg` once, then the art plus copies one tile away on every side, all
    clipped to the tile (so art that crosses an edge comes back on the other side)."""
    out = list(bg or [])
    for dx in (-w, 0, w):
        for dy in ((-h, 0, h) if wrap_y else (0,)):
            for n in nodes:
                b = _node_bbox(n)
                if b is None or b[2] + dx <= 0 or b[0] + dx >= w or b[3] + dy <= 0 or b[1] + dy >= h:
                    continue  # this copy would be clipped away entirely
                out.extend(vc.transform_nodes([n], vc.translate(dx, dy)) if dx or dy else [n])
    return [vc.Group(out, clip=[vc.p_rect(0, 0, w, h)])]


# ============================================================================= floors

def floor_nodes(kind, ramp, seed=1, variant=0, accent=None):
    """One seamless 16x16 floor tile. ramp: 3-4 colours dark -> light; accent: second ramp (checker, mosaic)."""
    if kind not in FLOORS:
        raise ValueError(f"unknown floor kind '{kind}' ({', '.join(FLOORS)})")
    r = _r4(ramp)
    a = _r4(accent or ramp)
    rnd = random.Random(_hash(seed, variant, kind))
    bg = [rect(0, 0, T, T, r[2])]
    els = []
    if kind == "planks":
        offs = [rnd.uniform(0, 16)]
        for _ in range(3):
            offs.append((offs[-1] + rnd.uniform(5, 11)) % 16)
        for row in range(4):
            y = row * 4
            sx = offs[row]
            c = (r[2], vc.mix(r[2], r[3], 0.45), vc.mix(r[1], r[2], 0.55))[(row + variant + int(sx)) % 3]
            bg.append(rect(0, y, T, y + 4, c))
            bg.append(line([(0, y + 0.5), (T, y + 0.5)], lift(c, 0.12), 0.5, 0.8))
            for k in range(2):                                              # grain
                gx = (sx + rnd.uniform(3, 12)) % 16
                gy = y + 1.6 + k * 1.0
                els.append(line([(gx, gy), (gx + rnd.uniform(2, 4.5), gy)], r[1], 0.4, 0.55))
            els.append(line([(sx, y + 0.2), (sx, y + 3.8)], r[0], 0.5))       # one butt joint per board row
            els.append(line([(sx + 0.5, y + 0.6), (sx + 0.5, y + 3.4)], lift(c, 0.2), 0.4, 0.7))
            bg.append(line([(0, y + 3.75), (16, y + 3.75)], r[1], 0.5))
    elif kind == "herringbone":
        for n in range(4):
            for bx, by, bw, bh in ((4 * n, 4 * n, 8, 4), (4 * n, 4 * n + 4, 4, 8)):
                c = r[3] if bw > bh else r[2]
                c = vc.mix(c, r[1], rnd.uniform(0, 0.25))
                els.append(S(vc.p_roundrect(bx + 0.25, by + 0.25, bx + bw - 0.25, by + bh - 0.25, 0.4), c,
                             stroke=r[1], w=0.5))
                if bw > bh:
                    els.append(line([(bx + 1, by + 1.2), (bx + bw - 1.5, by + 1.2)], lift(c, 0.2), 0.4))
                else:
                    els.append(line([(bx + 1.2, by + 1), (bx + 1.2, by + bh - 1.5)], lift(c, 0.2), 0.4))
    elif kind == "parquet":
        for i in range(2):
            for j in range(2):
                x0, y0 = i * 8, j * 8
                horiz = (i + j) % 2 == 0
                for k in range(3):
                    c = (r[2], r[3], vc.mix(r[2], r[3], 0.5))[(k + i + j + variant) % 3]
                    if horiz:
                        box = (x0, y0 + k * 8 / 3, x0 + 8, y0 + (k + 1) * 8 / 3)
                    else:
                        box = (x0 + k * 8 / 3, y0, x0 + (k + 1) * 8 / 3, y0 + 8)
                    els.append(S(vc.p_rect(*box), c, stroke=r[1], w=0.45))
                els.append(S(vc.p_rect(x0, y0, x0 + 8, y0 + 8), None, stroke=r[0], w=0.5))
    elif kind == "checker":
        for i in range(2):
            for j in range(2):
                x0, y0 = i * 8, j * 8
                rr = r if (i + j) % 2 == 0 else a
                bg.append(rect(x0, y0, x0 + 8, y0 + 8, rr[2]))
                els.append(line([(x0 + 0.6, y0 + 0.6), (x0 + 7.4, y0 + 0.6)], rr[3], 0.6))
                els.append(line([(x0 + 0.6, y0 + 0.6), (x0 + 0.6, y0 + 7.4)], rr[3], 0.6, 0.7))
                els.append(line([(x0 + 7.6, y0 + 1), (x0 + 7.6, y0 + 7.6), (x0 + 1, y0 + 7.6)], rr[1], 0.6))
    elif kind == "tiles":
        for i in range(2):
            for j in range(2):
                x0, y0 = i * 8, j * 8
                c = vc.mix(r[2], r[3], rnd.uniform(0, 0.4))
                els.append(S(vc.p_roundrect(x0 + 0.4, y0 + 0.4, x0 + 7.6, y0 + 7.6, 0.8), c))
                els.append(S(vc.p_polygon([(x0 + 1.5, y0 + 4.5), (x0 + 4.5, y0 + 1.5), (x0 + 5.5, y0 + 1.5),
                                           (x0 + 1.5, y0 + 5.5)]), lift(c, 0.35), op=0.7))
        for v in (0, 8, 16):
            els.append(line([(v, 0), (v, 16)], r[1], 0.8))
            els.append(line([(0, v), (16, v)], r[1], 0.8))
    elif kind == "bricks":
        bg[0] = rect(0, 0, T, T, r[1])
        for row in range(4):
            off = 4 if row % 2 else 0
            for k in range(-1, 2):
                x0 = k * 8 + off
                c = (r[2], r[3], vc.mix(r[2], r[3], 0.5))[_hash(seed, variant, row, k % 2) % 3]
                els.append(S(vc.p_roundrect(x0 + 0.35, row * 4 + 0.35, x0 + 7.65, row * 4 + 3.65, 0.5), c))
                els.append(line([(x0 + 0.9, row * 4 + 0.9), (x0 + 6.5, row * 4 + 0.9)], lift(c, 0.2), 0.45))
    elif kind == "stone":
        bg[0] = rect(0, 0, T, T, r[1])
        layout = [(0, 0, 9, 6), (9, 0, 16, 5), (0, 6, 6, 12), (6, 6, 12, 11), (12, 5, 16, 11),
                  (0, 12, 7, 16), (7, 11, 16, 16)]
        sx = rnd.choice((0, 4, 8, 12))
        for (x0, y0, x1, y1) in layout:
            c = (r[2], r[3], vc.mix(r[2], r[3], 0.5))[rnd.randrange(3)]
            pts = [(x0 + 0.5 + rnd.uniform(0, .6), y0 + 0.5), (x1 - 0.5, y0 + 0.5 + rnd.uniform(0, .6)),
                   (x1 - 0.5 - rnd.uniform(0, .6), y1 - 0.5), (x0 + 0.5, y1 - 0.5 - rnd.uniform(0, .6))]
            pts = [(x + sx, y) for x, y in pts]
            els.append(S(vc.p_rounded_polygon(pts, 1.2), c))
            els.append(S(vc.p_rounded_polygon([(x, y) for x, y in pts[:2]] + [(pts[1][0], pts[1][1] + 1.2),
                                                                                (pts[0][0], pts[0][1] + 1.2)], 0.5),
                         lift(c, 0.22), op=0.8))
    elif kind == "carpet":
        for i in range(2):
            for j in range(2):
                cx, cy = i * 8 + 4, j * 8 + 4
                els.append(S(vc.p_polygon([(cx, cy - 3), (cx + 3, cy), (cx, cy + 3), (cx - 3, cy)]), r[1], op=0.55))
                els.append(S(vc.p_ellipse(cx, cy, 0.8), r[3], op=0.8))
        for _ in range(14):
            x, y = rnd.uniform(0, 16), rnd.uniform(0, 16)
            els.append(line([(x, y), (x + 0.6, y + 0.4)], lift(r[2], 0.2), 0.5, 0.6))
    elif kind == "mosaic":
        cols = [r[1], r[2], r[3], a[1], a[2], a[3]]
        for i in range(4):
            for j in range(4):
                c = cols[_hash(seed, variant, i, j) % len(cols)]
                els.append(S(vc.p_roundrect(i * 4 + 0.35, j * 4 + 0.35, i * 4 + 3.65, j * 4 + 3.65, 0.6), c,
                             stroke=r[0], w=0.4))
    return wrap(els, bg=bg)


# ============================================================================= walls

def wall_nodes(kind, ramp, rows=2, seed=1, variant=0, trim=None, base=None, ol=None, accent=None):
    """One 16-unit wide, seamless wall column `rows` tiles tall: an outlined top trim, the wall face and a
    baseboard. ramp: 3-4 colours dark -> light for the face; trim / base: ramps for the trim and the
    baseboard; accent: second ramp (stripes, panel, dots)."""
    if kind not in WALLS:
        raise ValueError(f"unknown wall kind '{kind}' ({', '.join(WALLS)})")
    r = _r4(ramp)
    tr = list(trim or ramp)
    bs = list(base or r)
    ac = _r4(accent or r)
    H = rows * T
    top, bot = 3.0, H - 4.0
    rnd = random.Random(_hash(seed, variant, kind))
    face = [rect(0, top, T, bot, r[2])]
    if kind == "plain":
        face.append(S(vc.p_rect(0, top, T, bot), vc.Linear(0, top, 0, bot, [(0, lift(r[2], 0.12)), (1, r[2])])))
    elif kind == "stripes":
        y = top
        while y < bot:
            face.append(rect(0, y, T, y + 1.6, ac[3]))
            face.append(rect(0, y + 4.6, T, y + 5.4, ac[1], op=0.8))
            y += 8
    elif kind == "vstripes":
        for x in (0, 8):
            face.append(rect(x, top, x + 2, bot, ac[3]))
            face.append(rect(x + 2, top, x + 2.7, bot, ac[1], op=0.8))
    elif kind == "dots":
        y = top
        while y < bot:
            for cx, cy in ((3.5, y + 3.5), (11.5, y + 7.5)):
                face.append(S(vc.p_star(cx, cy, 1.4, 0.6, 4, rot=-90), ac[1]))
            y += 8
    elif kind == "wood":
        for x in range(0, 16, 4):
            c = vc.mix(r[2], r[3], (_hash(seed, variant, x) % 3) / 4)
            face.append(rect(x, top, x + 4, bot, c))
            face.append(line([(x + 0.4, top), (x + 0.4, bot)], r[3], 0.6))
            face.append(line([(x + 3.7, top), (x + 3.7, bot)], r[1], 0.6))
            k = top + 3 + (_hash(seed, variant, x, 1) % 9)
            if k < bot - 2:
                face.append(S(vc.p_ellipse(x + 2, k, 0.6, 1.1), r[1], op=0.8))
    elif kind == "panel":
        split = top + (bot - top) * 5 / 9
        face.append(rect(0, split, T, bot, ac[2]))
        face.append(rect(0, split, T, split + 1.2, ac[3]))
        face.append(line([(0, split + 1.4), (T, split + 1.4)], ac[0], 0.6))
        for x0 in (1.2, 9.2):
            px0, py0, px1, py1 = x0, split + 3, x0 + 5.6, bot - 2
            if py1 - py0 > 2:
                face.append(S(vc.p_rect(px0, py0, px1, py1), ac[2], stroke=ac[1], w=0.6))
                face.append(line([(px0 + 0.6, py0 + 0.6), (px1 - 0.6, py0 + 0.6)], ac[3], 0.6))
    elif kind == "bricks":
        face[0] = rect(0, top, T, bot, r[1])
        row, y = 0, top
        while y < bot:
            off = 4 if row % 2 else 0
            for k in range(-1, 2):
                x0 = k * 8 + off
                c = r[3] if _hash(seed, variant, k % 2, row) % 4 == 0 else r[2]
                face.append(S(vc.p_roundrect(x0 + 0.35, y + 0.35, x0 + 7.65, min(bot, y + 4) - 0.35, 0.4), c))
            y += 4
            row += 1
    elif kind == "tiles":
        y = top
        while y < bot:
            for x0 in (0, 8):
                face.append(S(vc.p_roundrect(x0 + 0.4, y + 0.4, x0 + 7.6, min(bot, y + 8) - 0.4, 0.7), r[2],
                              stroke=r[1], w=0.5))
                face.append(line([(x0 + 1.2, y + 1.2), (x0 + 4, y + 1.2)], r[3], 0.6))
            y += 8
    if variant and kind in ("plain", "stripes", "vstripes", "dots"):
        face.append(S(vc.p_ellipse(rnd.uniform(3, 12), top + rnd.uniform(3, max(4, (bot - top) / 2)), 0.7, 0.5),
                      r[1], op=0.9))
    # soft ambient shade just above the baseboard
    face.append(S(vc.p_rect(0, bot - 3, T, bot), vc.Linear(0, bot - 3, 0, bot, [(0, vc.with_alpha(r[0], 0)),
                                                                                 (1, vc.with_alpha(r[0], 0.45))])))
    els = [vc.Group(face, clip=[vc.p_rect(0, top, T, bot)])]
    olc = ol or tr[0]
    # top trim: outline, light band, shade
    els += [rect(0, 0, T, top, tr[-1]), rect(0, 1.9, T, top, tr[-2] if len(tr) > 1 else tr[-1]),
            line([(0, 0.4), (T, 0.4)], olc, 0.8), line([(0, top), (T, top)], olc, 0.5)]
    # baseboard: dark line, board, lit edge
    els += [rect(0, bot, T, H, bs[-2] if len(bs) > 1 else bs[-1]), rect(0, bot, T, bot + 1.2, bs[-1]),
            rect(0, H - 1, T, H, bs[1] if len(bs) > 2 else bs[0]), line([(0, bot), (T, bot)], olc, 0.7)]
    return wrap(els, T, H, wrap_y=False)


# ============================================================================= room border / ceiling

def border_nodes(fill, line_c, shade=None, inset=0):
    """A2 source (2T x 3T) for the room border: `fill` with a `line_c` outline where it meets the room, a
    `shade` ring just inside it and, with inset > 0, a second line `inset` units in (double wall line)."""
    els = [rect(0, 0, 2 * T, 3 * T, fill)]
    rings = [(0, line_c)]
    if shade is not None:
        rings.append((1, shade))
    if inset:
        rings.append((inset, line_c))
        if shade is not None:
            rings.append((inset + 1, shade))
    for k, c in sorted(rings, key=lambda kc: -kc[0]):
        d = k + 0.5
        els.append(S(vc.p_rect(d, T + d, 2 * T - d, 3 * T - d), None, stroke=c, w=1.0))
        for cx, cy, sx, sy in ((T, 0, 1, 1), (2 * T, 0, -1, 1), (T, T, 1, -1), (2 * T, T, -1, -1)):
            els.append(vc.Shape(vc.p_polygon([(cx + sx * d, cy), (cx + sx * d, cy + sy * d), (cx, cy + sy * d)],
                                             closed=False), stroke=c, width=1.0, cap="butt", join="miter"))
    return [vc.Group(els, clip=[vc.p_rect(0, 0, 2 * T, 3 * T)])]


# ============================================================================= props

class Draw:
    """Collects a prop: `body` shapes get the silhouette outline (drawn underneath in the outline colour),
    everything else is detail on top."""

    def __init__(self, ol):
        self.ol = ol
        self.under = []
        self.over = []

    def body(self, path, fill, op=1.0):
        self.under.append(vc.Shape(path, fill=self.ol, stroke=self.ol, width=OLW, opacity=op))
        self.over.append(vc.Shape(path, fill=fill, opacity=op))
        return path

    def add(self, *shapes):
        self.over.extend(shapes)

    def clipped(self, path, shapes):
        self.over.append(vc.Group(shapes, clip=[path]))

    def nodes(self):
        return [vc.Group(self.under)] + self.over


def block(d, x0, y0, x1, y1, top, r, rad=0.9):
    """A piece of furniture seen in 3/4 view: a lit top face `top` units deep over a front face.
    r = ramp [dark, mid-dark, mid, light]."""
    p = d.body(vc.p_roundrect(x0, y0, x1, y1, rad), r[2])
    d.clipped(p, [rect(x0, y0, x1, y0 + top, r[3]),
                  rect(x0, y0 + top, x1, y0 + top + 0.9, r[1], op=0.9),
                  rect(x1 - 1.3, y0 + top, x1, y1, r[1], op=0.55),
                  rect(x0, y1 - 1.1, x1, y1, r[1], op=0.6),
                  line([(x0 + 1, y0 + 0.7), (x1 - 1.6, y0 + 0.7)], lift(r[3], 0.35), 0.6)])
    d.add(line([(x0 + 0.3, y0 + top), (x1 - 0.3, y0 + top)], d.ol, 0.45))
    return p


def legs(d, xs, y0, y1, c, w=1.5):
    for x in xs:
        d.body(vc.p_rect(x, y0, x + w, y1), c)


def _ramp(spec, key, default, col):
    return _r4([col(n) for n in spec.get(key, default)])


def _glow(cx, cy, r, c, strength):
    return S(vc.p_ellipse(cx, cy, r), vc.Radial(cx, cy, r, r, [(0, vc.with_alpha(c, strength)),
                                                             (1, vc.with_alpha(c, 0))]))


def _books(d, x0, x1, base, rnd, cols, hmin=4.5, hmax=6.5):
    x = x0
    while x < x1 - 1:
        bw = 1.3 + 0.8 * (rnd.random() < 0.4)
        if rnd.random() < 0.12:
            x += 0.9
            continue
        bh = rnd.uniform(hmin, hmax)
        c = cols[rnd.randrange(len(cols))]
        bx1 = min(x + bw, x1)
        if rnd.random() < 0.15 and x1 - x > 4:   # a leaning book
            d.add(S(vc.p_polygon([(x, base), (x + bw, base), (x + bw + 1.6, base - bh + 0.4), (x + 1.6, base - bh)]), c,
                    stroke=d.ol, w=0.35))
            x += bw + 1.8
            continue
        d.add(S(vc.p_rect(x, base - bh, bx1, base), c, stroke=d.ol, w=0.35),
              line([(x + 0.4, base - bh + 1), (x + 0.4, base - 0.8)], lift(c, 0.3), 0.4))
        x += bw


def prop_nodes(kind, spec, col, ol, t=0.0):
    """Vector nodes for prop `kind` on a canvas of whole tiles (see PROPS). spec: colour options (`color`,
    `wood`, `metal`, `linen`, `glass`, `leaf`, `pot`, `books`, `accent`, `frame`, `top`, `cloth`), `seed`,
    `tiles` [w, h] for rugs / shelves / counters, `curtains`, `items`, `on` (stove). t: loop phase 0..1."""
    if kind not in PROPS:
        raise ValueError(f"unknown prop '{kind}' ({', '.join(sorted(PROPS))})")
    W, H = prop_size(kind, spec)
    W, H = W * T, H * T
    d = Draw(ol)
    wd = _ramp(spec, "wood", WOOD, col)
    cl = _ramp(spec, "color", CLOTH, col)
    ln = _ramp(spec, "linen", LINEN, col)
    mt = _ramp(spec, "metal", METAL, col)
    gl = _ramp(spec, "glass", GLASS, col)
    lf = _ramp(spec, "leaf", LEAF, col)
    pot = _ramp(spec, "pot", CLAY, col)
    acc = _ramp(spec, "accent", GLOW, col)
    rnd = random.Random(spec.get("seed", 1))
    wave = math.sin(2 * math.pi * t)
    wave2 = math.cos(2 * math.pi * t)
    still = spec.get("animate", True) is False
    if still:
        wave, wave2, t = 0.0, 1.0, 0.0
    shadow = col(spec.get("shadow", "shadow")) if spec.get("shadow", "shadow") else None
    front = []  # drawn after the body (glow, steam, drips)

    if shadow is not None and PROPS[kind][2] == "floor" and kind != "rug":
        d.add(S(vc.p_ellipse(W / 2, H - 1.4, W / 2 - 1, 1.6), shadow, op=0.5))

    if kind in ("bed", "double_bed"):
        x1 = W - 0.5
        block(d, 0.5, 0.5, x1, 10, 3, wd)                                   # headboard
        sheet = d.body(vc.p_rect(1.4, 9.5, x1 - 0.9, H - 5), ln[3])
        pillows = [(2.4, x1 - 2.4)] if kind == "bed" else [(2.4, W / 2 - 1.2), (W / 2 + 1.2, x1 - 2.4)]
        for a, b in pillows:
            d.add(S(vc.p_roundrect(a, 10.2, b, 15.4, 2), ln[3], stroke=ln[1], w=0.6),
                  line([(a + 1.2, 11.2), (b - 1.6, 11.2)], WHITE, 0.6, 0.7))
        bl = vc.p_rect(1.4, 17, x1 - 0.9, H - 5)
        d.clipped(sheet, [S(bl, cl[2]), rect(1.4, 17, x1 - 0.9, 19.6, cl[3]),
                          line([(1.4, 19.8), (x1 - 0.9, 19.8)], cl[1], 0.7),
                          rect(x1 - 2.2, 20, x1 - 0.9, H - 5, cl[1], op=0.6)]
                  + [S(vc.p_ellipse(4 + (k % 3) * (W - 8) / 2, 23 + (k // 3) * 3.5, 0.7), cl[1], op=0.8)
                     for k in range(6) if 23 + (k // 3) * 3.5 < H - 6])
        block(d, 0.5, H - 5.5, x1, H - 0.5, 1.2, wd)                         # footboard
    elif kind in ("sofa", "armchair"):
        y0 = 10 if kind == "sofa" else 12
        d.body(vc.p_roundrect(0.6, y0 + 3, W - 0.6, H - 2.5, 1.2), cl[1])
        block(d, 2.4, y0, W - 2.4, y0 + 9, 3, cl, rad=1.6)                  # backrest
        seats = ((3.4, W / 2 - 0.4), (W / 2 + 0.4, W - 3.4)) if kind == "sofa" else ((3.4, W - 3.4),)
        for a, b in seats:
            block(d, a, y0 + 8.4, b, y0 + 16, 4, cl, rad=1.2)
        for a in (0.6, W - 4.0):                                            # arms
            block(d, a, y0 + 4.6, a + 3.4, H - 2.5, 3, cl, rad=1.4)
        legs(d, (2.2, W - 3.7), H - 2.6, H - 0.6, wd[1])
    elif kind == "chair":
        y0 = 12
        back = d.body(vc.p_roundrect(3, y0, W - 3, y0 + 10, 1), wd[2])
        d.clipped(back, [rect(3, y0, W - 3, y0 + 2.2, wd[3])] +
                  [line([(x, y0 + 3.6), (x, y0 + 9)], wd[1], 0.9) for x in (6, 8, 10)])
        block(d, 2, y0 + 9, W - 2, y0 + 15, 3, wd)
        legs(d, (3, W - 4.5), y0 + 15, H - 0.6, wd[1])
    elif kind == "table":
        y0 = 10
        block(d, 0.5, y0, W - 0.5, y0 + 15, 11, wd)
        for y in (y0 + 3.7, y0 + 7.4):
            d.add(line([(2, y), (W - 2.5, y)], wd[2], 0.6))
        legs(d, (1.5, W - 3), y0 + 15, H - 0.6, wd[1])
        if spec.get("cloth"):
            cc = _ramp(spec, "cloth", LINEN, col)
            d.add(S(vc.p_polygon([(4, y0 + 2), (W - 4, y0 + 2), (W - 3.4, y0 + 13), (3.4, y0 + 13)]), cc[3],
                    stroke=cc[1], w=0.6),
                  S(vc.p_ellipse(W / 2, y0 + 6.5, 2.4, 1.4), acc[1], stroke=ol, w=0.4))  # a bowl
    elif kind == "nightstand":
        block(d, 1.5, 1.5, W - 1.5, H - 2.5, 4, wd)
        d.add(S(vc.p_rect(4, 8, W - 4, 11), wd[1], stroke=ol, w=0.4), line([(4.5, 8.6), (W - 4.6, 8.6)], wd[3], 0.5),
              S(vc.p_ellipse(W / 2, 9.6, 0.6), acc[2]))
        legs(d, (2.4, W - 3.9), H - 2.6, H - 0.6, wd[1])
    elif kind == "desk":
        y0 = 10
        block(d, 0.5, y0, W - 0.5, y0 + 13, 9, wd)
        block(d, W - 12, y0 + 9, W - 0.5, H - 1.5, 1, wd)                  # drawer pedestal
        for y in (y0 + 13, y0 + 17):
            d.add(line([(W - 10, y), (W - 2.5, y)], wd[1], 0.7), S(vc.p_ellipse(W - 6.3, y + 2, 0.6), acc[2]))
        legs(d, (1.5,), y0 + 13, H - 0.6, wd[1])
        if spec.get("items", True):
            d.add(S(vc.p_polygon([(3, y0 + 2), (9, y0 + 1.6), (9.6, y0 + 6.2), (3.4, y0 + 6.6)]), ln[3], stroke=ln[1], w=0.4),
                  line([(4.2, y0 + 3.6), (8.2, y0 + 3.3)], ln[1], 0.5), line([(4.3, y0 + 5), (7.4, y0 + 4.8)], ln[1], 0.5),
                  S(vc.p_roundrect(12, y0 + 0.6, 15.4, y0 + 5.4, 0.8), mt[2], stroke=ol, w=0.5),
                  S(vc.p_ellipse(13.7, y0 + 1.2, 1.3, 0.6), mt[0]))
    elif kind == "bookshelf":
        block(d, 0.5, 0.5, W - 0.5, H - 0.5, 3, wd)
        d.add(rect(2, 4, W - 2, H - 3.5, wd[0]))
        books = [col(c) for c in spec.get("books", BOOKS)]
        for sy in (5, 14, 23):
            _books(d, 2.3, W - 2.3, sy + 7, rnd, books)
            d.add(rect(1.2, sy + 7, W - 1.2, sy + 8, wd[3]), rect(1.2, sy + 8, W - 1.2, sy + 8.8, wd[1]))
    elif kind == "wardrobe":
        block(d, 0.5, 0.5, W - 0.5, H - 2.5, 4, wd)
        d.add(line([(W / 2, 6), (W / 2, H - 4.5)], wd[0], 0.8))
        for a, b in ((3, W / 2 - 2), (W / 2 + 2, W - 3.5)):
            d.add(S(vc.p_rect(a, 7, b, H - 7), wd[2], stroke=wd[1], w=0.8), line([(a + 0.8, 7.9), (b - 0.8, 7.9)], wd[3], 0.6))
        d.add(S(vc.p_ellipse(W / 2 - 2.6, 16, 0.6, 1.2), acc[2]), S(vc.p_ellipse(W / 2 + 2.6, 16, 0.6, 1.2), acc[2]))
        legs(d, (1.5, W - 3), H - 2.6, H - 0.6, wd[1])
    elif kind == "dresser":
        y0 = 10
        block(d, 0.5, y0, W - 0.5, H - 2.5, 4, wd)
        for row in range(2):
            y = y0 + 6 + row * 7
            for a, b in ((3, W / 2 - 1.5), (W / 2 + 1.5, W - 3.5)):
                d.add(S(vc.p_rect(a, y, b, y + 5), wd[2], stroke=wd[1], w=0.8),
                      S(vc.p_roundrect((a + b) / 2 - 1.4, y + 2.1, (a + b) / 2 + 1.4, y + 2.9, 0.4), acc[2]))
        legs(d, (1.5, W - 3), H - 2.6, H - 0.6, wd[1])
        if spec.get("items", True):
            d.body(vc.p_smooth([(4.5, y0 + 1.5), (4, y0 - 2), (5, y0 - 5), (6.5, y0 - 5), (7.5, y0 - 2), (7, y0 + 1.5)]),
                   gl[1])
            d.add(line([(5.4, y0 - 3.6), (5.4, y0 - 0.5)], gl[-1], 0.6))
    elif kind == "rug":
        p = S(vc.p_roundrect(0.5, 0.5, W - 0.5, H - 0.5, 1.5), cl[1])
        d.add(p, S(vc.p_roundrect(2.2, 2.2, W - 2.2, H - 2.2, 1), acc[2]), S(vc.p_roundrect(4, 4, W - 4, H - 4, 0.8), cl[2]))
        for x in range(6, int(W) - 4, 4):
            d.add(S(vc.p_ellipse(x, 3.1, 0.5), cl[1]), S(vc.p_ellipse(x, H - 3.1, 0.5), cl[1]))
        cx, cy = W / 2, H / 2
        rx, ry = max(2, (W - 12) / 2), max(2, (H - 12) / 2)
        d.add(S(vc.p_polygon([(cx, cy - ry), (cx + rx, cy), (cx, cy + ry), (cx - rx, cy)]), cl[3], stroke=acc[1], w=0.8),
              S(vc.p_polygon([(cx, cy - ry / 2), (cx + rx / 2, cy), (cx, cy + ry / 2), (cx - rx / 2, cy)]), acc[1]),
              line([(1.6, 1.3), (W - 1.6, 1.3)], cl[3], 0.6))
        for x in range(2, int(W) - 1, 2):                                  # fringe
            d.add(line([(x, 0), (x, 0.6)], ln[2], 0.5), line([(x, H - 0.6), (x, H)], ln[2], 0.5))
    elif kind == "plant":
        d.body(vc.p_polygon([(4, 23), (W - 4, 23), (W - 5, H - 1), (5, H - 1)]), pot[2])
        d.body(vc.p_roundrect(3, 21.5, W - 3, 24.5, 0.8), pot[3])
        d.add(rect(W - 6, 25, W - 5.2, H - 1.5, pot[1], op=0.8))
        sway = 4 * wave
        leaves = [(8, 8, 5, 0), (4, 13, 4, -30), (12, 13, 4, 30), (7, 17, 4, -15), (10.5, 5, 3, 20), (5, 6.5, 3, -25)]
        foliage = []
        for i, (cx, cy, rr, rot) in enumerate(leaves):
            k = (22 - cy) / 17                                              # higher leaves move more
            m = vc.around(8, 22, vc.rotate(sway * k))
            lp = vc.path_transform(vc.p_ellipse(cx, cy, rr * 0.8, rr), vc.around(cx, cy, vc.rotate(rot)))
            lp = vc.path_transform(lp, m)
            hx, hy = vc.apply(m, cx - rr * 0.25, cy - rr * 0.45)
            foliage.append((lp, hx, hy, rr))
            stem = vc.path_transform(vc.p_polygon([(8, 22), (cx, cy)], closed=False), m)
            d.add(vc.Shape(stem, stroke=lf[0], width=0.6))
        for lp, hx, hy, rr in foliage:
            d.body(lp, lf[1])
        for lp, hx, hy, rr in foliage:
            d.clipped(lp, [S(vc.p_ellipse(hx, hy, rr * 0.55, rr * 0.7), lf[2]),
                           S(vc.p_ellipse(hx - 0.6, hy - rr * 0.3, rr * 0.18, rr * 0.3), lf[3])])
    elif kind in ("floor_lamp", "table_lamp"):
        on = spec.get("on", True)
        if kind == "floor_lamp":
            d.body(vc.p_roundrect(4, H - 3, W - 4, H - 0.6, 1), mt[1])
            d.add(line([(5, H - 2.6), (W - 5, H - 2.6)], mt[3], 0.6))
            d.body(vc.p_rect(7.3, 9, 8.7, H - 3), mt[2])
            shade = [(4.6, 1), (W - 4.6, 1), (W - 2.6, 9.4), (2.6, 9.4)]
            gy = 9.6
        else:
            d.body(vc.p_smooth([(5, H - 0.6), (4.6, 13), (6, 11), (10, 11), (11.4, 13), (11, H - 0.6)]), mt[1])
            d.add(line([(5.8, 12.4), (7.4, 11.6)], mt[3], 0.6))
            d.body(vc.p_rect(7.4, 7, 8.6, 11), mt[2])
            shade = [(5, 1), (W - 5, 1), (W - 3.2, 7.4), (3.2, 7.4)]
            gy = 7.6
        sp = d.body(vc.p_rounded_polygon(shade, 0.6), ln[3])
        d.clipped(sp, [rect(W - 6, 0, W, 10, ln[2], op=0.7), line([(0, gy - 0.6), (W, gy - 0.6)], ln[1], 0.8)])
        if on:
            k = 0.75 + 0.12 * wave + 0.05 * math.sin(6 * math.pi * t)
            d.clipped(sp, [S(vc.p_ellipse(W / 2, gy - 1, 4, 3), vc.Radial(W / 2, gy - 1, 4, 3, [(0, vc.with_alpha(acc[2], k)),
                                                                                             (1, vc.with_alpha(acc[2], 0))]))])
            front.append(S(vc.p_polygon([(shade[3][0] + 0.4, gy), (shade[2][0] - 0.4, gy), (W - 0.5, min(H, gy + 9)),
                                         (0.5, min(H, gy + 9))]),
                           vc.Linear(0, gy, 0, gy + 9, [(0, vc.with_alpha(acc[2], 0.35 * k)), (1, vc.with_alpha(acc[2], 0))])))
    elif kind == "tv":
        y0 = 4
        scr = d.body(vc.p_roundrect(1, y0, W - 1, y0 + 16, 1.2), mt[0])
        screen = vc.p_roundrect(3, y0 + 2, W - 3, y0 + 14, 0.6)
        on = spec.get("on", True)
        sc_cols = [gl[0], gl[1]] if not on else [vc.mix(gl[1], acc[1], 0.15 + 0.15 * wave), gl[2]]
        content = [S(screen, vc.Linear(0, y0 + 2, 0, y0 + 14, [(0, sc_cols[1]), (1, sc_cols[0])]))]
        if on:
            sy = y0 + 2 + 12 * (t % 1.0)
            content += [rect(3, sy, W - 3, sy + 1.2, lift(gl[2], 0.4), op=0.35),
                        S(vc.p_ellipse(W / 2 + 4 * wave2, y0 + 9, 3, 2), lf[2], op=0.7),
                        S(vc.p_rect(4, y0 + 11, W - 4, y0 + 14), lf[1], op=0.7)]
        content.append(S(vc.p_polygon([(5, y0 + 8), (9, y0 + 3.5), (11, y0 + 3.5), (7, y0 + 8)]), WHITE, op=0.25))
        d.clipped(screen, content)
        d.body(vc.p_rect(W / 2 - 2, y0 + 16, W / 2 + 2, y0 + 18.4), mt[1])
        block(d, 2, y0 + 18, W - 2, H - 0.5, 3, wd)
        d.add(line([(W / 2, y0 + 22), (W / 2, H - 2.5)], wd[1], 0.7), S(vc.p_ellipse(W - 4.5, y0 + 16.8, 0.5), acc[2] if on else mt[2]))
        if on:
            front.append(_glow(W / 2, y0 + 8, 11, gl[2], 0.18 + 0.06 * wave))
    elif kind == "fridge":
        fr = _ramp(spec, "color", LINEN, col)
        block(d, 0.5, 0.5, W - 0.5, H - 0.5, 3, fr, rad=1.4)
        d.add(line([(1.2, 12), (W - 1.2, 12)], fr[1], 0.8),
              S(vc.p_roundrect(W - 4.4, 6, W - 3.2, 10.4, 0.5), mt[1]), S(vc.p_roundrect(W - 4.4, 15, W - 3.2, 21.6, 0.5), mt[1]),
              line([(2.2, 4.5), (2.2, H - 3)], fr[3], 0.7),
              S(vc.p_star(5.5, 18, 1.3, 0.6, 5), acc[2]), S(vc.p_roundrect(6.5, 20, 9.5, 22.5, 0.3), cl[3]))  # magnets
    elif kind == "stove":
        y0 = 9
        fr = _ramp(spec, "color", LINEN, col)
        on = spec.get("on", False)
        block(d, 0.5, y0, W - 0.5, H - 0.5, 7, fr)
        for i, (cx, cy) in enumerate(((4.4, y0 + 2.2), (11.6, y0 + 2.2), (4.4, y0 + 5), (11.6, y0 + 5))):
            d.add(S(vc.p_ellipse(cx, cy, 2.2, 1.2), mt[0]), S(vc.p_ellipse(cx, cy, 1.3, 0.7), None, stroke=mt[2], w=0.4))
            if on and i in (0, 3):
                fl = 1.6 + 0.5 * math.sin(2 * math.pi * (t + i * 0.37)) + 0.2 * math.sin(6 * math.pi * t)
                for k in (-1, 0, 1):
                    fx = cx + k * 0.9
                    d.add(S(vc.p_smooth([(fx - 0.5, cy), (fx, cy - fl * (1.2 - abs(k) * 0.35)), (fx + 0.5, cy)]),
                            acc[1] if k else acc[2]))
        oven = vc.p_roundrect(3, y0 + 9.6, W - 3, H - 3.5, 0.6)
        d.add(S(oven, mt[0]))
        d.clipped(oven, [S(vc.p_roundrect(4, y0 + 10.6, W - 4, H - 4.5, 0.4),
                           acc[0] if on else gl[0], op=0.6 + (0.25 * (0.5 + 0.5 * wave) if on else 0)),
                         S(vc.p_polygon([(4.5, H - 5), (8, y0 + 11), (9.5, y0 + 11), (6, H - 5)]), WHITE, op=0.18)])
        d.add(line([(3, y0 + 8.8), (W - 3, y0 + 8.8)], mt[2], 0.9))
        if on:
            front.append(_glow(W / 2, y0 + 3, 8, acc[2], 0.22 + 0.08 * wave))
    elif kind in ("counter", "sink"):
        y0 = 9
        top_r = _ramp(spec, "top", METAL if kind == "sink" else LINEN, col)
        block(d, 0.5, y0 + 6, W - 0.5, H - 0.5, 1, wd)
        d.body(vc.p_rect(0.5, y0, W - 0.5, y0 + 6.4), top_r[3])
        d.add(line([(0.5, y0 + 6.2), (W - 0.5, y0 + 6.2)], top_r[1], 0.8), line([(0.5, y0 + 7), (W - 0.5, y0 + 7)], top_r[0], 0.6),
              line([(W / 2, y0 + 9), (W / 2, H - 2.5)], wd[1], 0.6),
              S(vc.p_ellipse(W / 2 - 2, y0 + 12, 0.6), acc[2]), S(vc.p_ellipse(W / 2 + 2, y0 + 12, 0.6), acc[2]))
        if kind == "sink":
            basin = vc.p_roundrect(3, y0 + 1, W - 3, y0 + 5.2, 1)
            d.add(S(basin, mt[1]), S(vc.p_roundrect(4, y0 + 2, W - 4, y0 + 4.4, 0.8), gl[1]))
            d.body(vc.p_polygon([(W / 2 - 0.6, y0 + 1), (W / 2 - 0.6, y0 - 3.4), (W / 2 - 2.8, y0 - 3.4), (W / 2 - 2.8, y0 - 2.4),
                                 (W / 2 + 0.6, y0 - 2.4), (W / 2 + 0.6, y0 + 1)]), mt[2])
            dy = (t * 1.0) % 1.0
            if not still:                                              # a drop falls and splashes
                yy = y0 - 2 + dy * 5.4
                if dy < 0.8:
                    front.append(S(vc.p_smooth([(W / 2 - 2.2, yy), (W / 2 - 1.7, yy - 1), (W / 2 - 1.2, yy)]), gl[2]))
                    front.append(S(vc.p_ellipse(W / 2 - 1.7, yy + 0.2, 0.5), gl[2]))
                else:
                    k = (dy - 0.8) / 0.2
                    front.append(S(vc.p_ellipse(W / 2 - 1.7, y0 + 3.4, 0.8 + 1.8 * k, 0.4 + 0.6 * k), None,
                                   stroke=gl[2], w=0.4))
    elif kind == "bathtub":
        y0 = 6
        tub = _ramp(spec, "color", LINEN, col)
        block(d, 0.5, y0, W - 0.5, H - 2, 18, tub, rad=3)
        water = vc.p_roundrect(3, y0 + 3, W - 3, y0 + 15, 2.4)
        rip = [S(water, gl[1]), line([(3, y0 + 3.2), (W - 3, y0 + 3.2)], tub[1], 1.0)]
        for i in range(3):
            ph = (t + i / 3) % 1.0
            cx, cy = 7 + i * 7.5, y0 + 8 + (i % 2) * 3
            rip.append(S(vc.p_ellipse(cx, cy, 1 + 3 * ph, 0.5 + 1.4 * ph), None, stroke=gl[2], w=0.5, op=1 - ph))
        for i in range(4):                                                  # bubbles
            bx, by = 5 + i * 6.5, y0 + 5 + (i % 2) * 6
            rip.append(S(vc.p_ellipse(bx + 0.5 * math.sin(2 * math.pi * (t + i / 4)), by, 0.9), WHITE, op=0.7))
        d.clipped(water, rip)
        d.body(vc.p_polygon([(W - 6.6, y0 + 1), (W - 6.6, y0 - 4), (W - 9, y0 - 4), (W - 9, y0 - 3), (W - 5.4, y0 - 3),
                             (W - 5.4, y0 + 1)]), mt[2])
        legs(d, (1.5, W - 3), H - 2.2, H - 0.6, mt[1])
    elif kind == "toilet":
        tw_ = _ramp(spec, "color", LINEN, col)
        block(d, 3, 5.5, W - 3, 13.5, 2, tw_, rad=1.2)                     # tank
        bowl = d.body(vc.p_smooth([(2.5, 14), (W - 2.5, 14), (W - 3, 22), (W - 5, H - 1), (5, H - 1), (3, 22)]), tw_[3])
        d.clipped(bowl, [S(vc.p_ellipse(W / 2, 18.3, 5, 3.6), tw_[1]), S(vc.p_ellipse(W / 2, 18.7, 3.8, 2.6), gl[1]),
                         rect(W - 5, 23, W, H, tw_[1], op=0.5)])
        d.add(S(vc.p_roundrect(W - 6, 6.6, W - 4, 7.6, 0.4), mt[2]))
    elif kind == "crate":
        block(d, 1, 1, W - 1, H - 0.6, 4, wd, rad=0.5)
        d.add(line([(2.5, 6.5), (W - 2.5, H - 2)], wd[1], 1.1), line([(2.5, H - 2), (W - 2.5, 6.5)], wd[1], 0.6, 0.5),
              S(vc.p_rect(1, 5, W - 1, 6.2), wd[1], op=0.6))
        for x, y in ((2.5, 6.6), (W - 2.5, 6.6), (2.5, H - 2), (W - 2.5, H - 2)):
            d.add(S(vc.p_ellipse(x, y, 0.45), mt[1]))
    elif kind == "window":
        fr = _ramp(spec, "frame", LINEN, col)
        d.body(vc.p_rect(1, 1, W - 1, H - 2.5), fr[2])
        glass = vc.p_rect(3, 3, W - 3, H - 4.4)
        sky = [S(glass, vc.Linear(0, 3, 0, H - 4.4, [(0, gl[1]), (1, gl[0])]))]
        cx = 3 + ((t * (W - 2)) % (W + 4)) - 4                             # a cloud drifts by
        sky += [S(vc.p_ellipse(cx, 6, 2.6, 1.1), WHITE, op=0.8), S(vc.p_ellipse(cx + 1.6, 5.4, 1.6, 1.0), WHITE, op=0.8)]
        sky += [S(vc.p_polygon([(5, 10), (9, 4), (10.5, 4), (6.5, 10)]), WHITE, op=0.2),
                S(vc.p_polygon([(W / 2 + 4, 10), (W / 2 + 8, 4), (W / 2 + 9, 4), (W / 2 + 5, 10)]), WHITE, op=0.2)]
        d.clipped(glass, sky)
        d.add(rect(W / 2 - 1, 3, W / 2 + 1, H - 4.4, fr[2]), line([(W / 2 + 0.6, 3), (W / 2 + 0.6, H - 4.4)], fr[1], 0.6))
        d.body(vc.p_rect(0.5, H - 3, W - 0.5, H - 0.5), fr[3])
        d.add(line([(0.5, H - 0.9), (W - 0.5, H - 0.9)], fr[1], 0.7))
        if spec.get("curtains", True):
            for side in (0, 1):
                sw = 1.0 * wave * (1 if side == 0 else -1)
                if side == 0:
                    pts = [(0.3, 0.3), (4.2, 0.3), (3.6 + sw, H / 2), (4.6 + sw * 1.4, H - 2.2), (0.3, H - 2.2)]
                else:
                    pts = [(W - 4.2, 0.3), (W - 0.3, 0.3), (W - 0.3, H - 2.2), (W - 4.6 + sw * 1.4, H - 2.2), (W - 3.6 + sw, H / 2)]
                cp = d.body(vc.p_polygon(pts), cl[2])
                xm = 2.2 if side == 0 else W - 2.2
                d.clipped(cp, [line([(xm, 0.5), (xm + sw * 0.6, H - 2.5)], cl[3], 0.9),
                               line([(xm + (1.3 if side == 0 else -1.3), 0.5), (xm + (1.3 if side == 0 else -1.3) + sw, H - 2.5)],
                                    cl[1], 0.7)])
            d.body(vc.p_rect(0, 0, W, 1.1), mt[1])                          # rail
    elif kind == "door":
        d.body(vc.p_rect(0.5, 0.5, W - 0.5, H), wd[1])
        dp = vc.p_rect(2, 2.4, W - 2, H)
        d.add(S(dp, wd[2]), line([(2, 3), (W - 2, 3)], wd[3], 0.6))
        for y0_, y1_ in ((6, 14), (17, H - 4)):
            d.add(S(vc.p_rect(4, y0_, W - 4, y1_), wd[2], stroke=wd[1], w=0.8), line([(4.8, y0_ + 0.9), (W - 4.8, y0_ + 0.9)], wd[3], 0.6))
        d.add(S(vc.p_ellipse(W - 4.6, 16.2, 0.9), acc[2], stroke=ol, w=0.35), S(vc.p_ellipse(W - 4.9, 15.9, 0.3), lift(acc[2], 0.5)))
    elif kind == "painting":
        fr = _ramp(spec, "frame", ["o0", "o1", "o2", "o2"], col)
        d.body(vc.p_rect(1, 2, W - 1, H - 2.5), fr[1])
        art = vc.p_rect(3, 4, W - 3, H - 4.5)
        d.clipped(art, [S(art, gl[1]), S(vc.p_ellipse(10.5, 6.6, 1.4), acc[2]),
                        S(vc.p_smooth([(1, H - 4), (3, 8.5), (7, 7.6), (11, 9.5), (15, 8.2), (15, H - 4)]), lf[2]),
                        S(vc.p_smooth([(1, H - 4), (5, 10), (10, 10.6), (15, H - 4)]), lf[1])])
        d.add(line([(1.6, 2.6), (W - 1.6, 2.6)], fr[2], 0.7), S(vc.p_polygon([(W / 2 - 2, 2), (W / 2, 0.3), (W / 2 + 2, 2)]),
                                                               None, stroke=ol, w=0.4))
    elif kind == "clock":
        rim = d.body(vc.p_ellipse(W / 2, W / 2, W / 2 - 1), wd[1])
        d.add(S(vc.p_ellipse(W / 2, W / 2, W / 2 - 2.6), ln[3]), S(vc.p_ellipse(W / 2 - 1, W / 2 - 1.4, W / 2 - 4.5, 2), WHITE, op=0.35))
        for k in range(12):
            a = math.radians(k * 30)
            r0, r1 = (W / 2 - 4.2, W / 2 - 3.2) if k % 3 else (W / 2 - 4.8, W / 2 - 3.2)
            d.add(line([(W / 2 + r0 * math.sin(a), W / 2 - r0 * math.cos(a)), (W / 2 + r1 * math.sin(a), W / 2 - r1 * math.cos(a))],
                       ln[0], 0.45))
        hand_a = math.radians(360 * t)                                     # the second hand goes round once per loop
        d.add(line([(W / 2, W / 2), (W / 2 + 2.6 * math.sin(math.radians(300)), W / 2 - 2.6 * math.cos(math.radians(300)))], ln[0], 0.8),
              line([(W / 2, W / 2), (W / 2 + 3.8 * math.sin(math.radians(60)), W / 2 - 3.8 * math.cos(math.radians(60)))], ln[0], 0.6),
              line([(W / 2 - 1 * math.sin(hand_a), W / 2 + 1 * math.cos(hand_a)),
                    (W / 2 + 4.6 * math.sin(hand_a), W / 2 - 4.6 * math.cos(hand_a))], acc[0], 0.4),
              S(vc.p_ellipse(W / 2, W / 2, 0.6), ol))
    elif kind == "shelf":
        y0 = 9
        d.body(vc.p_rect(0.5, y0, W - 0.5, y0 + 3), wd[2])
        d.add(line([(0.5, y0 + 0.5), (W - 0.5, y0 + 0.5)], wd[3], 0.8))
        d.body(vc.p_polygon([(3, y0 + 3), (4.2, y0 + 3), (3, y0 + 6)]), wd[1])
        d.body(vc.p_polygon([(W - 4.2, y0 + 3), (W - 3, y0 + 3), (W - 3, y0 + 6)]), wd[1])
        _books(d, 3, W - 9, y0, rnd, [col(c) for c in spec.get("books", BOOKS)], 4.5, 6.5)
        d.body(vc.p_polygon([(W - 7, y0 - 4), (W - 3, y0 - 4), (W - 3.6, y0), (W - 6.4, y0)]), pot[2])
        d.body(vc.p_ellipse(W - 5, y0 - 6, 3, 2.4), lf[2])
        d.add(S(vc.p_ellipse(W - 5.8, y0 - 6.8, 1.2, 0.9), lf[3]))
    out = d.nodes() + front
    return [vc.Group(out, clip=[vc.p_rect(0, 0, W, H)])]


def prop_size(kind, spec):
    tw, th, _ = PROPS[kind]
    if kind in ("rug", "shelf", "counter") and spec.get("tiles"):
        tw, th = spec["tiles"]
    return int(tw), int(th)


def prop_animated(kind, spec):
    if spec.get("animate") is False or kind not in ANIMATED:
        return False
    if kind == "stove":
        return bool(spec.get("on", False))
    if kind in ("tv", "floor_lamp", "table_lamp") and spec.get("on", True) is False:
        return False
    return True


# ============================================================================= Unity Rule Tile definitions

def wall_rule_tile(name, row_sprites, fill_sprite):
    """Rule Tile for a wall painted as a vertical strip: the top row where nothing of this wall is above,
    the baseboard row where nothing is below, the in-between rows counted from the top, the plain face
    (`fill_sprite`) for anything taller than the drawn wall."""
    R = len(row_sprites)
    rules = [{"sprites": [row_sprites[0]], "output": "single", "neighbors": [0, 1, 2]},
             {"sprites": [row_sprites[-1]], "output": "single", "neighbors": [0, -1, 2]}]
    for i in range(1, R - 1):
        nb = []
        for k in range(1, i + 1):
            nb += [0, k, 1]
        rules.append({"sprites": [row_sprites[i]], "output": "single", "neighbors": nb + [0, i + 1, 2]})
    return {"name": name, "kind": "wall", "default": fill_sprite, "rules": rules}


def floor_rule_tile(name, sprites):
    return {"name": name, "kind": "floor", "default": sprites[0],
            "rules": [{"sprites": list(sprites), "output": "random" if len(sprites) > 1 else "single",
                       "neighbors": []}]}


# ============================================================================= packing + demo room

def shelf_pack(items, cols):
    """items: [(key, w_tiles, h_tiles, group)] in order -> ({key: (tx, ty)}, rows used). Greedy shelf packing in
    whole tiles; a new shelf starts when the next item does not fit or its group changes."""
    pos, x, y, shelf_h, last_group = {}, 0, 0, 0, None
    for key, w, h, group in items:
        if x + w > cols or (group != last_group and x > 0):
            x, y, shelf_h = 0, y + shelf_h, 0
        pos[key] = (x, y)
        x += w
        shelf_h = max(shelf_h, h)
        last_group = group
    return pos, y + shelf_h


DEMO_ROOM = [
    "BBBBBBBBBBBBBBBBBBBB",
    "BwwwwwwwwwBvvvvvvvvB",
    "BwwwwwwwwwBvvvvvvvvB",
    "BfffffffffBggggggggB",
    "BfffffffffBggggggggB",
    "BffffffffffggggggggB",
    "BfffffffffBggggggggB",
    "BfffffffffBggggggggB",
    "BfffffffffBggggggggB",
    "BBBBBBBBBBBBBBBBBBBB",
]
# (kind, x, y of the bottom-left tile) - drawn only when the spec has a prop of that kind
DEMO_PROPS = [
    ("window", 2, 1), ("painting", 6, 1), ("bookshelf", 9, 3), ("double_bed", 1, 4), ("bed", 1, 4),
    ("nightstand", 3, 3), ("wardrobe", 7, 3), ("dresser", 7, 3), ("rug", 4, 7), ("plant", 1, 8), ("crate", 9, 8),
    ("clock", 14, 1), ("shelf", 12, 1), ("window", 16, 1), ("door", 13, 2), ("tv", 11, 3), ("sofa", 11, 8),
    ("table", 15, 6), ("chair", 17, 6), ("floor_lamp", 18, 4), ("armchair", 14, 4), ("fridge", 18, 3),
    ("counter", 17, 3), ("stove", 16, 3), ("sink", 15, 3), ("desk", 15, 8), ("table_lamp", 18, 8),
]


# ============================================================================= spec checks

INTERIOR_KEYS = ("export_scales", "outline", "border", "walls", "floors", "props", "demo", "columns", "frames", "fps")
COLOR_SKIP = ("pattern", "kind", "rows", "variants", "seed", "tiles", "items", "curtains", "on", "inset", "demo",
              "animate")


def validate_interior(spec, H=None):
    """Raise SpecError with a readable message for a bad `interior` block."""
    H = H or VF.HELPERS
    err = H.SpecError
    it = spec["interior"]
    if not isinstance(it, dict):
        raise err("'interior' must be an object")
    for k in it:
        if k not in INTERIOR_KEYS:
            raise err(f"interior: unknown key '{k}' ({', '.join(INTERIOR_KEYS)})")
    sc = it.get("export_scales", [1, 2, 3])
    if not isinstance(sc, list) or not sc or any(not isinstance(s, int) or s < 1 or s > 8 for s in sc):
        raise err("interior.export_scales: whole numbers 1..8, e.g. [1, 2, 3] for 16/32/48 px tiles")
    if not (it.get("walls") or it.get("floors") or it.get("props")):
        raise err("interior: give at least one of 'walls', 'floors' or 'props'")
    fr = it.get("frames", 8)
    if not isinstance(fr, int) or not 2 <= fr <= 24:
        raise err("interior.frames: 2..24 frames for the animated props")
    fps = it.get("fps", 8)
    if not isinstance(fps, (int, float)) or not 1 <= fps <= 30:
        raise err("interior.fps: 1..30")
    for g, w in (it.get("walls") or {}).items():
        if w.get("pattern", "plain") not in WALLS:
            raise err(f"interior.walls.{g}.pattern: one of {', '.join(WALLS)}")
        if not 1 <= int(w.get("rows", 2)) <= 4:
            raise err(f"interior.walls.{g}.rows: 1..4 tiles")
        if not w.get("ramp"):
            raise err(f"interior.walls.{g}: needs a 'ramp' (3-4 colours dark -> light)")
    for g, f in (it.get("floors") or {}).items():
        if f.get("pattern", "planks") not in FLOORS:
            raise err(f"interior.floors.{g}.pattern: one of {', '.join(FLOORS)}")
        if not f.get("ramp"):
            raise err(f"interior.floors.{g}: needs a 'ramp' (3-4 colours dark -> light)")
    for pid, p in (it.get("props") or {}).items():
        if not isinstance(p, dict):
            raise err(f"interior.props.{pid}: must be an object")
        kind = p.get("kind", pid)
        if kind not in PROPS:
            raise err(f"interior.props.{pid}: unknown kind '{kind}' ({', '.join(sorted(PROPS))})")
        if p.get("tiles") is not None:
            tl = p["tiles"]
            if kind not in ("rug", "shelf", "counter"):
                raise err(f"interior.props.{pid}.tiles: only rugs, shelves and counters take a size")
            if not (isinstance(tl, list) and len(tl) == 2 and all(isinstance(v, int) and 1 <= v <= 6 for v in tl)):
                raise err(f"interior.props.{pid}.tiles: [w, h] in whole tiles, 1..6")
    pal = H.build_palette(spec.get("palette"))

    def walk(v, where):  # resolve every colour once so a typo fails here, not half-way through a render
        if isinstance(v, str):
            try:
                H.color(pal, v)
            except H.SpecError as e:
                raise err(f"interior.{where}: {e}")
        elif isinstance(v, list):
            for x in v:
                walk(x, where)
        elif isinstance(v, dict):
            for k, x in v.items():
                if k not in COLOR_SKIP or (k == "cloth" and isinstance(x, list)):
                    walk(x, f"{where}.{k}")
    for key in ("border", "walls", "floors", "props"):
        if it.get(key):
            walk(it[key], key)
    walk(it.get("outline", "m0"), "outline")
    return it


# ============================================================================= pieces

class Piece:
    __slots__ = ("name", "frames", "w", "h", "group", "set", "variant", "row", "column")

    def __init__(self, name, frames, w, h, group, set_, variant=0, row=None, column=None):
        self.name, self.frames, self.w, self.h = name, frames, w, h
        self.group, self.set, self.variant, self.row, self.column = group, set_, variant, row, column


def _crop_rows(nodes, r):
    """Row r of a wall column (design units), moved to the origin."""
    return [vc.Group(vc.transform_nodes(nodes, vc.translate(0, -r * T)), clip=[vc.p_rect(0, 0, T, T)])]


def build_pieces(spec, H):
    """Every sprite of the interior as vector frames in design units, plus the data for rule tiles."""
    it = spec["interior"]
    pal = H.build_palette(spec.get("palette"))
    col = lambda c: H.color(pal, c)  # noqa: E731
    ol = col(it.get("outline", "m0"))
    nfr = int(it.get("frames", 8))
    pieces = []
    floors_by_group, walls_by_group, props = {}, {}, {}
    for g, f in (it.get("floors") or {}).items():
        ramp = [col(c) for c in f["ramp"]]
        acc = [col(c) for c in f["accent"]] if f.get("accent") else None
        names = []
        for v in range(int(f.get("variants", 1))):
            nodes = floor_nodes(f.get("pattern", "planks"), ramp, f.get("seed", 1), v, acc)
            pieces.append(Piece(f"floor_{g}_{v}", [nodes], T, T, "floors", g, v))
            names.append(f"floor_{g}_{v}")
        floors_by_group[g] = names
    for g, w in (it.get("walls") or {}).items():
        R = int(w.get("rows", 2))
        kw = dict(trim=[col(c) for c in w["trim"]] if w.get("trim") else None,
                  base=[col(c) for c in w["baseboard"]] if w.get("baseboard") else None,
                  accent=[col(c) for c in w["accent"]] if w.get("accent") else None, ol=ol)
        ramp = [col(c) for c in w["ramp"]]
        rows_names = []
        for v in range(int(w.get("variants", 1))):
            colnodes = wall_nodes(w.get("pattern", "plain"), ramp, R, w.get("seed", 1), v, **kw)
            names = []
            for r in range(R):
                nm = f"wall_{g}_{v}_r{r}"
                pieces.append(Piece(nm, [_crop_rows(colnodes, r)], T, T, "walls", g, v, r, (f"wallcol_{g}_{v}", R, r)))
                names.append(nm)
            rows_names.append(names)
        tall = wall_nodes(w.get("pattern", "plain"), ramp, R + 2, w.get("seed", 1), 0, **kw)
        pieces.append(Piece(f"wall_{g}_fill", [_crop_rows(tall, 1)], T, T, "walls", g, 0, "fill"))
        walls_by_group[g] = (rows_names, f"wall_{g}_fill")
    for pid, p in (it.get("props") or {}).items():
        kind = p.get("kind", pid)
        tw, th = prop_size(kind, p)
        if prop_animated(kind, p):
            frames = [prop_nodes(kind, p, col, ol, i / nfr) for i in range(nfr)]
        else:
            frames = [prop_nodes(kind, p, col, ol, 0.0)]
        pieces.append(Piece(f"prop_{pid}", frames, tw * T, th * T, "props", kind))
        props[pid] = kind
    b = it.get("border") or {}
    src = border_nodes(col(b.get("fill", "m1")), col(b.get("line", it.get("outline", "m0"))),
                       col(b["shade"]) if b.get("shade") else None, float(b.get("inset", 0)))
    return pieces, floors_by_group, walls_by_group, props, src


def demo_layout(pieces, floors_by_group, walls_by_group, props, src):
    """Autotiled demo room in design units: the static room nodes and the props placed on it."""
    import vfenv
    byname = {p.name: p for p in pieces}
    gh, gw = len(DEMO_ROOM), len(DEMO_ROOM[0])
    fl, wl = list(floors_by_group), list(walls_by_group)
    cell = lambda x, y: DEMO_ROOM[y][x] if 0 <= x < gw and 0 <= y < gh else "B"  # noqa: E731
    cells = []  # (key, nodes, x, y): every tile of the room, by reference
    blob_cache = {}
    for y in range(gh):
        for x in range(gw):
            c = cell(x, y)
            if c == "B":
                m = 0
                for _, bit, (dx, dy) in vfenv.BLOB_DIRS:
                    if cell(x + dx, y - dy) == "B":
                        m |= bit
                m = vfenv.reduce_mask(m)
                if m not in blob_cache:
                    blob_cache[m] = vfenv.compose_tile_nodes(src, T, m)
                cells.append((f"border_m{m}", blob_cache[m], x * T, y * T))
            elif c in "fg" and fl:
                names = floors_by_group[fl[min(len(fl) - 1, "fg".index(c))]]
                nm = names[((x * 7 + y * 13) ^ (x * y)) % 5 % len(names)]
                cells.append((nm, byname[nm].frames[0], x * T, y * T))
            elif c in "wv":
                if wl:
                    rows_names, fill = walls_by_group[wl[min(len(wl) - 1, "wv".index(c))]]
                    above = 0
                    while cell(x, y - above - 1) == c:
                        above += 1
                    below = 0
                    while cell(x, y + below + 1) == c:
                        below += 1
                    R = len(rows_names[0])
                    names = rows_names[x % len(rows_names) if len(rows_names) > 1 and x % 3 == 0 else 0]
                    nm = names[0] if above == 0 else names[-1] if below == 0 else (names[above] if above < R - 1 else fill)
                    cells.append((nm, byname[nm].frames[0], x * T, y * T))
                elif fl:
                    nm = floors_by_group[fl[0]][0]
                    cells.append((nm, byname[nm].frames[0], x * T, y * T))
    placed = []
    used, taken = set(), set()
    kinds = {}
    for pid, kind in props.items():
        kinds.setdefault(kind, pid)
    for kind, tx, ty in DEMO_PROPS:
        pid = kinds.get(kind)
        if pid is None or (kind in used and kind != "window"):
            continue
        pc = byname[f"prop_{pid}"]
        tw, th = pc.w // T, pc.h // T
        occ = {(tx + i, ty - j) for i in range(tw) for j in range(th)}
        if occ & taken or tx + tw > gw or (kind == "bed" and "double_bed" in used):
            continue
        taken |= occ
        used.add(kind)
        placed.append((pc, tx * T, (ty + 1) * T - pc.h))
    base = []
    for _, nodes, x, y in cells:
        base += vc.transform_nodes(nodes, vc.translate(x, y))
    return cells, base, placed, gw * T, gh * T


def demo_svg(cells, placed, dw, dh, nd, fps, scale, title):
    """The demo room as one small SVG: each tile drawn once in <defs> and placed with <use>, static props as
    they are and animated props as self-playing frame groups (SMIL), so it plays in a browser."""
    sw = vc.SvgWriter()
    defs, seen, uses = [], set(), []
    for key, nodes, x, y in cells:
        if key not in seen:
            seen.add(key)
            defs.append(f'<g id="t_{key}">' + "".join(sw.node(n) for n in nodes) + "</g>")
        uses.append(f'<use href="#t_{key}" xlink:href="#t_{key}" x="{vc.fmt(x)}" y="{vc.fmt(y)}"/>')
    body = []
    total = int(round(1000 / fps)) * nd
    for pc, px, py in placed:
        inner = ""
        if len(pc.frames) == 1 or nd == 1:
            inner = "".join(sw.node(n) for n in pc.frames[0])
        else:
            for i in range(nd):
                fr = "".join(sw.node(n) for n in pc.frames[i % len(pc.frames)])
                a0, a1 = i / nd, (i + 1) / nd
                kt, vals = ["0"], ["none" if a0 > 0 else "inline"]
                if a0 > 0:
                    kt.append(vc.fmt(a0))
                    vals.append("inline")
                if a1 < 1:
                    kt.append(vc.fmt(a1))
                    vals.append("none")
                inner += (f'<g display="{"inline" if i == 0 else "none"}"><animate attributeName="display" '
                          f'dur="{total}ms" repeatCount="indefinite" calcMode="discrete" keyTimes="{";".join(kt)}" '
                          f'values="{";".join(vals)}"/>{fr}</g>')
        body.append(f'<g transform="translate({vc.fmt(px)} {vc.fmt(py)})">{inner}</g>')
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" version="1.1" '
            f'viewBox="0 0 {vc.fmt(dw)} {vc.fmt(dh)}" width="{vc.fmt(dw * scale)}" height="{vc.fmt(dh * scale)}">')
    return (head + f"<title>{title}</title><defs>" + "".join(sw.defs) + "".join(defs) + "</defs>" + "".join(uses) +
            "".join(body) + "</svg>\n")


def demo_nodes(base, placed, i):
    fr = list(base)
    for pc, px, py in placed:
        fr += vc.transform_nodes(pc.frames[i % len(pc.frames)], vc.translate(px, py))
    return fr


def demo_raster(base_img, placed, i, k, cache):
    """Demo frame i at k px per design unit: the static room once, the props pasted on top (whole tiles)."""
    img = base_img.copy()
    for pc, px, py in placed:
        fi = i % len(pc.frames)
        key = (pc.name, fi, k)
        if key not in cache:
            cache[key] = vc.rasterize(pc.frames[fi], pc.w, pc.h, int(pc.w * k), int(pc.h * k))
        img.alpha_composite(cache[key], (int(round(px * k)), int(round(py * k))))
    return img


# ============================================================================= render

def _bbox_clipped(nodes):
    bb = None
    for n in nodes:
        if isinstance(n, vc.Group):
            b = vc.path_bbox([c for p in n.clip for c in p]) if n.clip else _bbox_clipped(n.children)
        else:
            b = vc.nodes_bbox([n])
        if b is None:
            continue
        bb = b if bb is None else (min(bb[0], b[0]), min(bb[1], b[1]), max(bb[2], b[2]), max(bb[3], b[3]))
    return bb


def lint_interior(pieces):
    warns = []
    for p in pieces:
        if p.group != "props":
            continue
        for fr in p.frames:
            body = fr[0].children if len(fr) == 1 and isinstance(fr[0], vc.Group) else fr
            bb = _bbox_clipped(body)
            if bb and (bb[0] < -0.8 or bb[1] < -0.8 or bb[2] > p.w + 0.8 or bb[3] > p.h + 0.8):
                warns.append(f"{p.name}: art goes outside its {p.w // T}x{p.h // T} tile box and is cut off")
                break
    return warns


def render_interior(spec, out_dir, zoom, H):
    """Render an interior spec: per export size an atlas (PNG + JSON with Unity Rule Tiles and prop clips),
    the border tileset and a demo room; once, the vectors (atlas SVG, one SVG per piece, animated demo)."""
    validate_interior(spec, H)
    it = spec["interior"]
    name = spec["name"]
    scales = list(it.get("export_scales", [1, 2, 3]))
    nfr = int(it.get("frames", 8))
    fps = float(it.get("fps", 8))
    import vfenv
    pieces, floors_by_group, walls_by_group, props, src = build_pieces(spec, H)
    masks = vfenv.BLOB_MASKS
    blob_nodes = [vfenv.compose_tile_nodes(src, T, m) for m in masks]
    cols = int(it.get("columns", 16))
    # atlas layout: a wall column packs as one block so its rows stay stacked; animated props get one cell per frame
    order, seen, entries = [], set(), []
    for p in pieces:
        for fi in range(len(p.frames)):
            sname = p.name if fi == 0 else f"{p.name}_f{fi}"
            entries.append((sname, p, fi))
        if p.column:
            key, h = p.column[0], p.column[1]
            if key not in seen:
                seen.add(key)
                order.append((key, 1, h, p.group))
        else:
            for fi in range(len(p.frames)):
                order.append((p.name if fi == 0 else f"{p.name}_f{fi}", p.w // T, p.h // T,
                              p.group + ("_anim" if len(p.frames) > 1 else "")))
    bpos, rows_used = shelf_pack(order, cols)
    pos = {}
    for sname, p, fi in entries:
        if p.column:
            bx, by = bpos[p.column[0]]
            pos[sname] = (bx, by + p.column[2])
        else:
            pos[sname] = bpos[sname]
    anims = [{"name": p.name, "sprites": [p.name] + [f"{p.name}_f{i}" for i in range(1, len(p.frames))],
              "fps": fps, "loop": True} for p in pieces if len(p.frames) > 1]

    # ---- vectors (scale free)
    sd = os.path.join(out_dir, "svg")
    os.makedirs(sd, exist_ok=True)
    atlas_nodes = []
    for sname, p, fi in entries:
        tx, ty = pos[sname]
        atlas_nodes += vc.transform_nodes(p.frames[fi], vc.translate(tx * T, ty * T))
    svg_scale = max(scales)
    atlas_svg = os.path.join(out_dir, f"{name}_atlas.svg")
    with open(atlas_svg, "w", encoding="utf-8") as f:
        f.write(vc.to_svg(atlas_nodes, cols * T, rows_used * T, cols * T * svg_scale, rows_used * T * svg_scale,
                          title=f"{name} interior atlas"))
    for p in pieces:
        with open(os.path.join(sd, f"{name}_{p.name}.svg"), "w", encoding="utf-8") as f:
            if len(p.frames) > 1:
                f.write(vc.animated_svg(p.frames, [int(round(1000 / fps))] * len(p.frames), p.w, p.h,
                                        p.w * svg_scale, p.h * svg_scale, loop=True, title=f"{name} {p.name}"))
            else:
                f.write(vc.to_svg(p.frames[0], p.w, p.h, p.w * svg_scale, p.h * svg_scale, title=f"{name} {p.name}"))
    for j, (m, bn) in enumerate(zip(masks, blob_nodes)):
        with open(os.path.join(sd, f"{name}_border_tile_{j:02d}_m{m}.svg"), "w", encoding="utf-8") as f:
            f.write(vc.to_svg(bn, T, T, T * svg_scale, T * svg_scale))
    with open(os.path.join(out_dir, f"{name}_border_source.svg"), "w", encoding="utf-8") as f:
        f.write(vc.to_svg(src, 2 * T, 3 * T, 2 * T * svg_scale, 3 * T * svg_scale, title=f"{name} border source (A2)"))
    demo = None
    if it.get("demo", True):
        cells, base, placed, dw, dh = demo_layout(pieces, floors_by_group, walls_by_group, props, src)
        nd = nfr if any(len(pc.frames) > 1 for pc, _, _ in placed) else 1
        demo = (base, placed, dw, dh, nd)
        with open(os.path.join(out_dir, f"{name}_demo.svg"), "w", encoding="utf-8") as f:
            f.write(demo_svg(cells, placed, dw, dh, nd, fps, 2, f"{name} demo room"))
    prop_cache = {}

    # ---- rasters per export size
    out = {"name": name, "out_dir": out_dir, "atlas": [], "tilesets": [], "demos": [], "sizes": [],
           "svg": atlas_svg, "animations": [a["name"] for a in anims]}
    for k in scales:
        TS = T * k
        pre = f"{name}_{TS}"
        atlas = Image.new("RGBA", (cols * TS, rows_used * TS), (0, 0, 0, 0))
        sprites = []
        for sname, p, fi in entries:
            tx, ty = pos[sname]
            key = (p.name, fi, k)
            if key not in prop_cache:
                prop_cache[key] = vc.rasterize(p.frames[fi], p.w, p.h, p.w * k, p.h * k)
            img = prop_cache[key]
            atlas.alpha_composite(img, (tx * TS, ty * TS))
            ent = {"name": f"{pre}_{sname}", "x": tx * TS, "y": ty * TS, "w": p.w * k, "h": p.h * k,
                   "pivot": [0.5, 0.0] if p.group == "props" else [0.5, 0.5], "group": p.group[:-1], "set": p.set,
                   "variant": p.variant}
            if p.row is not None:
                ent["row"] = p.row
            if p.group == "props":
                ent["kind"] = p.set
                ent["place"] = PROPS[p.set][2]
                fp = vfgame.footprint(img) if PROPS[p.set][2] == "floor" and p.set != "rug" else None
                if fp:  # collision base (top-left, sprite pixels): the Unity importer makes it the physics shape
                    ent["footprint"] = fp
                if len(p.frames) > 1:
                    ent["frame"] = fi
            sprites.append(ent)
        rule_tiles = [floor_rule_tile(f"{pre}_floor_{g}", [f"{pre}_{n}" for n in names])
                      for g, names in floors_by_group.items()]
        for g, (rows_names, fill) in walls_by_group.items():
            rt = wall_rule_tile(f"{pre}_wall_{g}", [f"{pre}_{n}" for n in rows_names[0]], f"{pre}_{fill}")
            if len(rows_names) > 1:  # variants of a row share a rule: the rest are random alternates
                for i, r in enumerate(rt["rules"]):
                    idx = 0 if i == 0 else (len(rows_names[0]) - 1 if i == 1 else i - 1)
                    r["sprites"] = [f"{pre}_{rn[idx]}" for rn in rows_names]
                    r["output"] = "random"
            rule_tiles.append(rt)
        a_png = os.path.join(out_dir, f"{pre}_atlas.png")
        atlas.save(a_png)
        if H.normal_map() is not None:  # lit 2D: floors and walls stay seamless, furniture is bevelled
            vfgame.normal_atlas(atlas.size, [(prop_cache[(p.name, fi, k)], (pos[sn][0] * TS, pos[sn][1] * TS),
                                              p.group != "props") for sn, p, fi in entries],
                                H.normal_map(), k).save(os.path.join(out_dir, f"{pre}_atlas_normal.png"))
        with open(os.path.join(out_dir, f"{pre}_atlas.json"), "w", encoding="utf-8") as f:
            json.dump({"sprites": sprites,
                       "meta": {"app": "VectorForge", "version": H.VERSION, "kind": "interior_atlas",
                                "image": f"{pre}_atlas.png", "svg": f"{name}_atlas.svg",
                                "size": {"w": atlas.width, "h": atlas.height}, "tile": {"w": TS, "h": TS},
                                "design_tile": T, "scale": k, "unity": {"ppu": TS}, "rule_tiles": rule_tiles,
                                "animations": [dict(a, sprites=[f"{pre}_{s}" for s in a["sprites"]]) for a in anims]}},
                      f, indent=2)
        # border / ceiling blob tileset in the tileset format, plus its Rule Tile
        bcols = 8
        brows = math.ceil(len(masks) / bcols)
        sheet = Image.new("RGBA", (bcols * TS, brows * TS), (0, 0, 0, 0))
        tiles = []
        bpre = f"{pre}_border"
        for j, (m, bn) in enumerate(zip(masks, blob_nodes)):
            x, y = (j % bcols) * TS, (j // bcols) * TS
            sheet.alpha_composite(vc.rasterize(bn, T, T, TS, TS), (x, y))
            tiles.append({"index": j, "name": f"{bpre}_tile_{j:02d}_m{m}", "mask": m, "variant": 0, "x": x, "y": y,
                          "w": TS, "h": TS, "svg": f"svg/{name}_border_tile_{j:02d}_m{m}.svg"})
        b_png = os.path.join(out_dir, f"{bpre}_tileset.png")
        sheet.save(b_png)
        lookup = {str(m): masks.index(vfenv.reduce_mask(m)) for m in range(256)}
        bnames = [t["name"] for t in tiles]
        with open(os.path.join(out_dir, f"{bpre}_tileset.json"), "w", encoding="utf-8") as f:
            json.dump({"tiles": tiles,
                       "meta": {"app": "VectorForge", "version": H.VERSION, "image": f"{bpre}_tileset.png",
                                "size": {"w": sheet.width, "h": sheet.height}, "tile": {"w": TS, "h": TS},
                                "columns": bcols, "count": len(tiles),
                                "bitmask": "8-neighbour blob: N=1 NE=2 E=4 SE=8 S=16 SW=32 W=64 NW=128; "
                                           "corner bits only count when both adjacent edges are set",
                                "lookup": lookup, "variants": 1, "unity": {"ppu": TS},
                                "rule_tiles": [vfenv.blob_rule_tile(bpre, bnames, list(masks))]}}, f, indent=2)
        out["atlas"].append(a_png)
        out["tilesets"].append(b_png)
        out["sizes"].append(TS)
        if demo is not None:
            base, placed, dw, dh, nd = demo
            d_png = os.path.join(out_dir, f"{pre}_demo.png")
            demo_raster(vc.rasterize(base, dw, dh, dw * k, dh * k), placed, 0, k, prop_cache).save(d_png)
            out["demos"].append(d_png)

    # ---- preview: demo room (and its GIF) + atlas at the design size, zoomed
    z = max(1, zoom or 2)
    parts = []
    if demo is not None:
        base, placed, dw, dh, nd = demo
        base_img = vc.rasterize(base, dw, dh, dw * z, dh * z)
        dimgs = [demo_raster(base_img, placed, i, z, prop_cache) for i in range(nd)]
        parts.append(("demo room (autotiled border, walls, floors, props)", dimgs[0]))
        if len(dimgs) > 1:
            gif = os.path.join(out_dir, f"{name}_demo.gif")
            frames_rgb = []
            for im in dimgs:
                bg = Image.new("RGBA", im.size, (40, 40, 48, 255))
                bg.alpha_composite(im)
                frames_rgb.append(bg.convert("RGB").quantize(colors=255, method=Image.Quantize.MEDIANCUT))
            frames_rgb[0].save(gif, save_all=True, append_images=frames_rgb[1:], duration=int(round(1000 / fps)),
                               loop=0, disposal=2)
            out["gif"] = gif
    atlas_img = vc.rasterize(atlas_nodes, cols * T, rows_used * T, cols * T * z, rows_used * T * z)
    parts.append((f"atlas: {len(entries)} sprites ({len(anims)} animated props), exported at "
                  f"{', '.join(str(T * k) for k in scales)} px", atlas_img))
    gap, label = 6, 14
    pw = gap * 2 + max(p[1].width for p in parts)
    ph = gap + sum(label + p[1].height + gap for p in parts)
    prev = Image.new("RGBA", (pw, ph), (40, 40, 48, 255))
    dr = ImageDraw.Draw(prev)
    font = ImageFont.load_default()
    y = gap
    for text, im in parts:
        dr.text((gap, y), text, fill=(235, 235, 235, 255), font=font)
        y += label
        cell = vc.checkerboard(im.width, im.height, max(4, z * 2))
        cell.alpha_composite(im)
        prev.paste(cell, (gap, y))
        y += im.height + gap
    prev_png = os.path.join(out_dir, f"{name}_preview.png")
    prev.save(prev_png)
    out["preview"] = prev_png
    out["sheet"] = out["atlas"][0]
    out["pieces"] = len(entries)
    out["lint"] = lint_interior(pieces)
    return out


# ============================================================================= registration

def register(vf):
    global VF
    VF = vf
    vf.register_block("interior", lambda spec: validate_interior(spec, vf.HELPERS), render_interior)
