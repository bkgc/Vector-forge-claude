"""VectorForge scenery: level-building packs from one `"scenery"` spec, drawn in vectors.

  terrain    47-tile blob autotiles from one A2 source, in a side view (platformer blocks with a grass, snow,
             sand, lava or metal cap) or a top-down view (paths, water or a raised plateau on grass), with
             square or rounded ("curves") corners, in any number of themes / seasons
  platforms  one-way platforms (left / mid / right / single), a narrow pillar and a rope bridge per side theme
  background darker, tinted copies of every terrain set for a background layer, plus a seamless far tile
  sky        a smooth vertical gradient strip
  skyline    city silhouettes in depth-tinted parallax layers that wrap sideways, each building also a piece
  foreground a dark silhouette strip for the front parallax layer
  facades    modular building fronts (wall, window, lit window, door, shop, awning, cornice, base)
  props      nature, dungeon and street props; trees and grass sway, vines swing, torches flicker, lamps buzz
             at night and traffic lights cycle
  items      item icons: base shapes x material or colour tiers, named for slicing
  pickups    looping pickup animations (coin spin, gem shine)
  night      every output again as a night version: darker and cooler, with lights kept bright

Everything is drawn in 16-unit design tiles and exported at each size in `export_scales`, plus one SVG per
piece and per tileset. All drawing is deterministic. This is the vector counterpart of SpriteForge's scenery:
the same spec keys, themes, prop kinds, item shapes and materials.
"""
from __future__ import annotations

import json
import math
import os
import random

from PIL import Image, ImageDraw, ImageFont

import vfcore as vc
import vfgame  # normal maps
import vfinterior as vi

VF = None
T = 16
OLW = vi.OLW
WHITE = (255, 255, 255, 255)
BLACK = (0, 0, 0, 255)
rect, S, line, lift, _hash = vi.rect, vi.S, vi.line, vi.lift, vi._hash


def darken(c, k=0.3):
    return vc.mix(c, (0, 0, 0, c[3]), k)


# ============================================================================= themes

SIDE_THEMES = {
    # cap: surface ramp dark -> light (None = no cap), body: block ramp, pattern: body texture,
    # edge: how the cap ends (grass blades, snow drips, sand, molten crust, metal plate), deco: tiny details
    "spring": {"cap": ["g1", "g2", "g3", "g4"], "body": ["w0", "w1", "w2", "w3"], "pattern": "dirt",
               "deco": ["o2", "wh", "c3"], "edge": "grass"},
    "summer": {"cap": ["l1", "l2", "l3", "l4"], "body": ["d0", "d1", "d2", "d3"], "pattern": "dirt", "edge": "grass"},
    "autumn": {"cap": ["r1", "r2", "o1", "o2"], "body": ["w0", "w1", "w2", "w3"], "pattern": "dirt",
               "deco": ["c2", "o2"], "edge": "leaves"},
    "winter": {"cap": ["m2", "m3", "m4", "wh"], "body": ["s0", "s1", "s2", "s3"], "pattern": "stone", "edge": "snow"},
    "lava": {"cap": ["r2", "o1", "o2", "wh"], "body": ["p0", "s0", "s1", "s2"], "pattern": "cracks",
             "glow": ["r2", "o1", "o2"], "edge": "molten"},
    "ice": {"cap": ["b2", "a2", "a3", "wh"], "body": ["b0", "b1", "a1", "a2"], "pattern": "ice", "edge": "snow"},
    "desert": {"cap": ["d2", "d3", "n2", "n3"], "body": ["d1", "d2", "d3", "n2"], "pattern": "bricks", "edge": "sand"},
    "dungeon": {"cap": None, "body": ["s0", "s1", "s2", "s3"], "pattern": "bricks"},
    "industrial": {"cap": ["m1", "m2", "m3", "m4"], "body": ["m0", "m1", "m2", "s2"], "pattern": "panels",
                   "edge": "metal"},
}
TOP_THEMES = {
    # top-down overworld patches laid over a grass ground tile
    "dirt": {"body": ["d0", "d1", "d2", "d3"], "edge": "path", "pattern": "dirt"},
    "sand": {"body": ["d2", "d3", "n2", "n3"], "edge": "path", "pattern": "sand"},
    "water": {"body": ["a0", "a1", "a2", "a3"], "edge": "water", "pattern": "water"},
    "plateau": {"body": ["s0", "s1", "s2", "s3"], "top": ["g2", "g3", "g4", "l5"], "edge": "cliff",
                "pattern": "grass"},
    "stone": {"body": ["s1", "s2", "s3", "s4"], "edge": "path", "pattern": "flagstone"},
}
GROUND = ["g1", "g2", "g3", "g4"]
PATTERNS = ("dirt", "stone", "cracks", "ice", "bricks", "panels", "sand", "water", "grass", "flagstone",
            "boards", "curtain", "plain")
EDGES = ("grass", "leaves", "snow", "sand", "molten", "metal")


# ============================================================================= seamless patterns

def pattern_tile(kind, r, seed=1, glow=None):
    """A T x T tile of the body texture that repeats with no seam (r = ramp dark -> light). Glowing parts
    (lava cracks) are tagged 'lit' so the night version keeps them bright."""
    r = vi._r4(r)
    rnd = random.Random(_hash(kind, seed))
    els, bg = [], [rect(0, 0, T, T, r[1] if kind not in ("ice", "water", "plain", "curtain") else r[2])]
    if kind == "dirt":
        for _ in range(7):
            x, y, s = rnd.uniform(0, T), rnd.uniform(0, T), rnd.uniform(0.5, 1.2)
            els.append(S(vc.p_ellipse(x, y, s * 1.3, s), r[0], op=0.8))
            els.append(S(vc.p_ellipse(x - 0.3, y - 0.3, s * 0.6, s * 0.45), r[2], op=0.9))
        for _ in range(4):
            x, y = rnd.uniform(0, T), rnd.uniform(0, T)
            els.append(S(vc.p_ellipse(x, y, rnd.uniform(1.6, 2.6), rnd.uniform(0.8, 1.2)), r[2], op=0.35))
        for _ in range(2):
            x, y = rnd.uniform(0, T), rnd.uniform(0, T)
            els.append(line([(x, y), (x + 1.5, y + 1.0), (x + 2.2, y + 2.4)], r[0], 0.4, 0.7))
    elif kind in ("stone", "flagstone"):
        return vi.floor_nodes("stone", r, seed)
    elif kind == "bricks":
        return vi.floor_nodes("bricks", r, seed)
    elif kind == "cracks":
        bg = [rect(0, 0, T, T, r[0])]
        for _ in range(5):
            x, y = rnd.uniform(0, T), rnd.uniform(0, T)
            els.append(S(vc.p_ellipse(x, y, rnd.uniform(1.5, 3), rnd.uniform(1, 2)), r[1], op=0.9))
        g = vi._r4(glow or r)
        pts = [(0, 5.5), (3.5, 7), (6, 5), (9.5, 8.5), (12.5, 7), (16, 5.5)]
        lit = [line(pts, g[0], 1.3), line(pts, g[1], 0.7), line([(6, 5), (6.6, 2.4), (8.2, 0)], g[1], 0.6),
               line([(9.5, 8.5), (9, 11.5), (10.5, 14), (10.2, 16)], g[0], 0.9),
               line([(9.5, 8.5), (9, 11.5), (10.5, 14), (10.2, 16)], g[2], 0.4),
               line([(10.2, 0), (10.5, 0.01)], g[0], 0.9), line([(8.2, 16), (8.4, 15.6)], g[1], 0.6)]
        els.append(vc.Group(lit, tag="lit"))
    elif kind == "ice":
        for i in range(3):
            x = rnd.uniform(0, T)
            els.append(S(vc.p_polygon([(x, 0), (x + 3, 0), (x - 3, T), (x - 6, T)]), r[3], op=0.35))
        for _ in range(3):
            x, y = rnd.uniform(0, T), rnd.uniform(0, T)
            els.append(S(vc.p_polygon([(x, y), (x + 2.5, y + 1), (x + 1, y + 3)]), r[1], op=0.55))
        for _ in range(3):
            x, y = rnd.uniform(0, T), rnd.uniform(0, T)
            els.append(line([(x, y), (x + 1.2, y - 1.2)], r[3], 0.5))
    elif kind == "panels":
        for px in (0, 8):
            for py in (0, 8):
                els += [rect(px + 0.3, py + 0.3, px + 7.7, py + 7.7, r[2]),
                        rect(px + 0.3, py + 0.3, px + 7.7, py + 1.1, r[3]),
                        rect(px + 0.3, py + 6.9, px + 7.7, py + 7.7, r[0], op=0.7),
                        S(vc.p_ellipse(px + 1.6, py + 2.2, 0.45), r[0]), S(vc.p_ellipse(px + 6.4, py + 2.2, 0.45), r[0]),
                        S(vc.p_ellipse(px + 1.6, py + 6, 0.45), r[0]), S(vc.p_ellipse(px + 6.4, py + 6, 0.45), r[0])]
        els.append(line([(0, 12), (5, 12.5), (6, 15)], r[0], 0.35, 0.6))
    elif kind == "sand":
        for i in range(4):
            y0 = 2 + i * 4 + rnd.uniform(-0.5, 0.5)
            els.append(vc.Shape(vc.p_smooth([(x, y0 + 0.7 * math.sin(2 * math.pi * x / T + i)) for x in
                                             (-1, 3, 7, 11, 15, 17)], closed=False), stroke=r[3], width=0.45,
                                opacity=0.7))
            els.append(vc.Shape(vc.p_smooth([(x, y0 + 0.7 + 0.7 * math.sin(2 * math.pi * x / T + i)) for x in
                                             (-1, 3, 7, 11, 15, 17)], closed=False), stroke=r[0], width=0.35,
                                opacity=0.35))
        for _ in range(6):
            els.append(S(vc.p_ellipse(rnd.uniform(0, T), rnd.uniform(0, T), 0.35), r[0], op=0.6))
    elif kind == "water":
        bg = [rect(0, 0, T, T, r[1])]
        for i, y0 in enumerate((3, 8.5, 13.5)):
            ph = i * 1.7
            pts = [(x, y0 + 0.8 * math.sin(2 * math.pi * x / 8 + ph)) for x in range(-1, 18)]
            els.append(vc.Shape(vc.p_polygon(pts, closed=False), stroke=r[2], width=0.8, opacity=0.75, cap="butt"))
        for _ in range(3):
            x, y = rnd.uniform(1, T - 1), rnd.uniform(1, T - 1)
            els.append(line([(x - 0.9, y), (x + 0.9, y)], r[3], 0.5))
    elif kind == "grass":
        for _ in range(10):
            x, y = rnd.uniform(0, T), rnd.uniform(0, T)
            c = r[2] if rnd.random() < 0.6 else r[3]
            els.append(vc.Shape(vc.p_polygon([(x - 0.7, y + 1), (x - 0.2, y - 1.3), (x + 0.2, y + 0.2),
                                              (x + 0.9, y - 1.0), (x + 0.8, y + 1)]), fill=c, opacity=0.9))
        for _ in range(3):
            x, y = rnd.uniform(0, T), rnd.uniform(0, T)
            els.append(S(vc.p_ellipse(x, y, 1.6, 0.9), r[0], op=0.35))
    elif kind == "boards":
        bg = [rect(0, 0, T, T, r[2])]
        for i in range(4):
            y = i * 4
            c = r[2] if _hash(seed, i) % 3 else r[1]
            els += [rect(0, y, T, y + 4, c), rect(0, y, T, y + 0.6, r[3], op=0.8), rect(0, y + 3.4, T, y + 4, r[0])]
            sx = (_hash(seed, i, 7) % 12) + 2
            els.append(line([(sx, y + 0.6), (sx, y + 3.4)], r[0], 0.4))
            els.append(S(vc.p_ellipse(sx + 1.6, y + 2, 0.35), r[0], op=0.7))
    elif kind == "curtain":
        bg = [rect(0, 0, T, T, r[1])]
        for px in (0, 8):
            for py in (0, 8):
                els += [S(vc.p_rect(px + 0.6, py + 0.6, px + 7.4, py + 7.4),
                          vc.Linear(px, py, px + 8, py + 8, [(0, r[3]), (0.5, r[2]), (1, r[1])])),
                        S(vc.p_polygon([(px + 1.5, py + 7.4), (px + 5.5, py + 0.6), (px + 6.6, py + 0.6),
                                        (px + 2.6, py + 7.4)]), WHITE, op=0.18)]
        els += [rect(0, 0, T, 0.6, r[0]), rect(0, 7.4, T, 8.6, r[0]), rect(0, 15.4, T, 16, r[0]),
                rect(0, 0, 0.6, T, r[0]), rect(7.4, 0, 8.6, T, r[0]), rect(15.4, 0, 16, T, r[0])]
    elif kind == "plain":
        for _ in range(14):
            els.append(S(vc.p_ellipse(rnd.uniform(0, T), rnd.uniform(0, T), rnd.uniform(0.25, 0.5)),
                         r[3] if rnd.random() < 0.6 else r[1], op=0.7))
    else:
        raise ValueError(f"unknown pattern '{kind}'")
    return vi.wrap(els, bg=bg)


def tiled(tile_nodes, w, h):
    """Copies of a seamless T x T tile across a w x h area."""
    out = []
    for ty in range(int(math.ceil(h / T))):
        for tx in range(int(math.ceil(w / T))):
            out += vc.transform_nodes(tile_nodes, vc.translate(tx * T, ty * T))
    return out


# ============================================================================= A2 terrain sources
# Layout (2T x 3T): top-left a thumbnail, top-right the inner corners (a full tile with corner bites),
# a 2 x 2 island below. Every texture repeats every T units, so the 47 composed tiles meet with no seam.

def _arc(cx, cy, rad, a0, a1, n=10):
    return [(cx + rad * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + rad * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def island_points(rr):
    x0, y0, x1, y1 = 0, T, 2 * T, 3 * T
    if rr <= 0:
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return (_arc(x0 + rr, y0 + rr, rr, 180, 270) + _arc(x1 - rr, y0 + rr, rr, 270, 360) +
            _arc(x1 - rr, y1 - rr, rr, 0, 90) + _arc(x0 + rr, y1 - rr, rr, 90, 180))


def _bite(cx, cy, sx, sy, rb, square):
    """Notch at an inner-tile corner, from the horizontal edge to the vertical edge (sx, sy point inward)."""
    if square:
        return [(cx + sx * rb, cy), (cx + sx * rb, cy + sy * rb), (cx, cy + sy * rb)]
    a0 = 0 if sx > 0 else 180
    a1 = 90 if sy > 0 else -90
    if sx < 0:
        a1 = 90 if sy > 0 else 270
    return _arc(cx, cy, rb, a0, a1, 8)


def inner_bites(rr):
    square = rr <= 0
    rb = 1.0 if square else max(1.5, rr * 0.6)
    return {"tl": _bite(T, 0, 1, 1, rb, square), "tr": _bite(2 * T, 0, -1, 1, rb, square),
            "bl": _bite(T, T, 1, -1, rb, square), "br": _bite(2 * T, T, -1, -1, rb, square)}, rb


def inner_points(rr):
    b, _ = inner_bites(rr)
    rev = lambda p: list(reversed(p))  # noqa: E731
    # clockwise: top edge from tl bite to tr bite, right edge, bottom edge, left edge
    return b["tl"] + rev(b["tr"]) + b["br"] + rev(b["bl"])


def corner_ls(ext=6.0):
    """Open L paths through each inner-tile corner: stroked and clipped to the tile, they leave the small
    rounded corner piece that joins the outlines of the two neighbouring tiles."""
    out = {}
    for key, cx, cy, sx, sy in (("tl", T, 0, 1, 1), ("tr", 2 * T, 0, -1, 1), ("bl", T, T, 1, -1),
                                ("br", 2 * T, T, -1, -1)):
        out[key] = vc.p_polygon([(cx, cy - sy * ext), (cx, cy), (cx - sx * ext, cy)], closed=False)
    return out


def _surface_y(pts, x, top=True):
    """Height of a closed outline's top (or bottom) surface at x, by sampling its segments."""
    best = None
    for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
        if min(ax, bx) - 1e-9 <= x <= max(ax, bx) + 1e-9 and abs(bx - ax) > 1e-9:
            y = ay + (by - ay) * (x - ax) / (bx - ax)
            if best is None or (y < best if top else y > best):
                best = y
    return best


def wave(style, x, seed=0):
    """Extra depth of a cap below its band, periodic in T so the cap joins across tiles."""
    u = 2 * math.pi * x / T
    if style == "grass":
        return 1.3 * abs(math.sin(u * 4 + 0.3)) ** 3 + 0.6 * max(0.0, math.sin(u * 2 + seed))
    if style == "leaves":
        return 1.1 * abs(math.sin(u * 3)) ** 2 + 0.7 * max(0.0, math.sin(u + seed))
    if style == "snow":
        return 2.4 * max(0.0, math.cos(u - 1.2)) ** 8 + 1.4 * max(0.0, math.cos(u * 2 - 0.4)) ** 10 + 0.3 * math.sin(u * 3)
    if style == "sand":
        return 0.8 * math.sin(u) + 0.4 * math.sin(u * 2 + 1)
    if style == "molten":
        return 1.8 * max(0.0, math.cos(u * 2 - 0.8)) ** 6 + 0.4 * math.sin(u * 3)
    return 0.0


def band(xs, ytop, depth, style, seed=0, down=True):
    """Polygon of the strip between a surface (ytop(x)) and that surface pushed `depth` + the edge wave."""
    s = 1 if down else -1
    top = [(x, ytop(x)) for x in xs]
    bot = [(x, ytop(x) + s * (depth + wave(style, x, seed))) for x in reversed(xs)]
    return vc.p_polygon(top + bot)


def _xs(a, b, step=0.5):
    n = max(1, int(round((b - a) / step)))
    return [a + (b - a) * i / n for i in range(n + 1)]


def cap_nodes(xs, ytop, cap, style, ol, deco=None, glow=None, seed=1, depth=3.6):
    """The surface layer on a side-view block: the cap band with its edge, a lit top line and details."""
    c = vi._r4(cap)
    out = [S(band(xs, ytop, depth + 0.9, style, seed), c[0]), S(band(xs, ytop, depth, style, seed), c[2]),
           S(band(xs, ytop, 1.3, "flat"), c[3])]
    out.append(vc.Shape(vc.p_polygon([(x, ytop(x) + 0.35) for x in xs], closed=False), stroke=lift(c[3], 0.35),
                        width=0.5, cap="butt"))
    if style == "grass":
        for x in xs[::3]:
            if _hash(seed, round(x * 2)) % 4 == 0:
                out.append(S(vc.p_polygon([(x - 0.5, ytop(x) + 1.6), (x, ytop(x) + 0.2), (x + 0.5, ytop(x) + 1.6)]),
                             c[1], op=0.8))
    if style == "metal":
        for x in xs:
            if abs((x % 8) - 4) < 0.26:
                out.append(S(vc.p_ellipse(x, ytop(x) + 2.2, 0.45), c[0]))
    if style == "molten" and glow:
        g = vi._r4(glow)
        out.append(vc.Group([S(band(xs, ytop, 1.6, "flat"), g[2], op=0.85),
                             vc.Shape(vc.p_polygon([(x, ytop(x) + depth + wave(style, x, seed) - 0.3) for x in xs],
                                                   closed=False), stroke=g[1], width=0.7, opacity=0.8)], tag="lit"))
    if deco:
        for x in xs:
            h = _hash(seed, "deco", round(x * 2))
            if h % 11 == 0 and (x % T) > 1 and (x % T) < T - 1:
                dc = deco[h % len(deco)]
                y = ytop(x) + 1.0
                out += [S(vc.p_ellipse(x, y, 0.75), darken(dc, 0.35)), S(vc.p_ellipse(x, y - 0.15, 0.5), dc)]
    return out


def side_source(th, col, ol, rr):
    """A2 source for a side-view terrain theme: textured blocks with a cap on every upward surface."""
    body = [col(c) for c in th["body"]]
    cap = [col(c) for c in th["cap"]] if th.get("cap") else None
    glow = [col(c) for c in th["glow"]] if th.get("glow") else None
    deco = [col(c) for c in th["deco"]] if th.get("deco") else None
    style = th.get("edge", "grass") if cap else None
    seed = int(th.get("seed", 1))
    fill = tiled(pattern_tile(th.get("pattern", "dirt"), body, seed, glow), 2 * T, 3 * T)
    shade = body[0]
    # ---- island
    ip = island_points(rr)
    ipath = vc.p_polygon(ip)
    isl = [vc.Group(fill, clip=[ipath]),
           vc.Group([S(ipath, None, stroke=shade, w=3.4, op=0.32), S(ipath, None, stroke=shade, w=1.6, op=0.3)],
                    clip=[ipath])]
    isl.append(vc.Group([S(vc.p_rect(0, 2 * T + 6, 2 * T, 3 * T), vc.Linear(0, 2 * T + 6, 0, 3 * T,
                         [(0, vc.with_alpha(shade, 0)), (1, vc.with_alpha(shade, 0.45))]))], clip=[ipath]))
    if cap:
        xs = _xs(0, 2 * T)
        isl.append(vc.Group(cap_nodes(xs, lambda x: _surface_y(ip, x, True), cap, style, ol, deco, glow, seed),
                            clip=[ipath]))
    isl.append(vc.Group([S(ipath, None, stroke=ol, w=OLW * 2)], clip=[ipath]))
    island = vc.Group(isl, clip=[vc.p_rect(0, T, 2 * T, 3 * T)])
    # ---- inner corners tile: full, with the outline turning each corner and the cap tucked into the top ones
    tile = vc.p_rect(T, 0, 2 * T, T)
    Ls = corner_ls()
    inn = [vc.Group(fill, clip=[tile])]
    inn += [vc.Shape(p, stroke=shade, width=3.4, opacity=0.32, join="round") for p in Ls.values()]
    if cap:
        cw = 2.2 if rr <= 0 else 3.4
        for cx, sx in ((T, 1), (2 * T, -1)):
            xs = _xs(min(cx, cx + sx * cw), max(cx, cx + sx * cw), 0.25)
            tuck = vc.p_ellipse(cx, 0, cw, 6.5)
            inn.append(vc.Group(cap_nodes(xs, lambda x: 0.0, cap, style, ol, None, glow, seed), clip=[tuck]))
    inn += [vc.Shape(p, stroke=ol, width=OLW * 2, join="round") for p in Ls.values()]
    inner = vc.Group(inn, clip=[tile])
    # ---- thumbnail: the island at half size
    thumb = vc.Group(vc.transform_nodes([island], (0.5, 0, 0, 0.5, 0, -T * 0.5)), clip=[vc.p_rect(0, 0, T, T)])
    return [thumb, inner, island]


def top_source(th, col, ol, ground, rr):
    """A2 source for a top-down patch (path, water or a raised plateau) laid over the grass ground."""
    body = [col(c) for c in th["body"]]
    top = [col(c) for c in th["top"]] if th.get("top") else None
    edge = th.get("edge", "path")
    seed = int(th.get("seed", 1))
    pat = th.get("pattern", "dirt")
    ip = island_points(rr)
    ipath = vc.p_polygon(ip)
    lo = vc.mix(ol, body[0], 0.45)

    def dressing(shape_path, edge_paths, bottom_bands):
        out = []
        if edge == "cliff":
            out.append(vc.Group(tiled(pattern_tile("grass", top, seed), 2 * T, 3 * T), clip=[shape_path]))
            face = tiled(cliff_face_tile(body, seed), 2 * T, 3 * T)
            for bb in bottom_bands:
                out.append(vc.Group(face, clip=[bb]))
                out.append(vc.Group([S(bb, None, stroke=top[0], w=1.0)], clip=[bb]))
            out += [vc.Shape(p, stroke=lift(top[3], 0.2), width=1.0, opacity=0.6, cap="butt") for p in edge_paths]
            out += [vc.Shape(p, stroke=ol, width=OLW * 2, cap="butt") for p in edge_paths]
            return [vc.Group(out, clip=[shape_path])]
        out.append(vc.Group(tiled(pattern_tile(pat, body, seed), 2 * T, 3 * T), clip=[shape_path]))
        if edge == "water":
            out += [vc.Shape(p, stroke=body[0], width=7, opacity=0.25, cap="butt") for p in edge_paths]
            out += [vc.Shape(p, stroke=body[3], width=3.2, opacity=0.55, cap="butt") for p in edge_paths]
            out += [vc.Shape(p, stroke=WHITE, width=1.4, opacity=0.6, cap="butt") for p in edge_paths]
            out += [vc.Shape(p, stroke=vc.mix(ground[0], ol, 0.3), width=1.6, cap="butt") for p in edge_paths]
        else:
            out += [vc.Shape(p, stroke=body[0], width=3.0, opacity=0.35, cap="butt") for p in edge_paths]
            out += [vc.Shape(p, stroke=lo, width=1.8, cap="butt") for p in edge_paths]
        return [vc.Group(out, clip=[shape_path])]

    # the cliff face sits above every downward-facing outline
    face_h = 5.0
    isl_band = band(_xs(0, 2 * T), lambda x: _surface_y(ip, x, False), face_h, "flat", down=False)
    island = vc.Group(dressing(ipath, [ipath], [isl_band]), clip=[vc.p_rect(0, T, 2 * T, 3 * T)])
    Ls = corner_ls()
    tile = vc.p_rect(T, 0, 2 * T, T)
    ib = [vc.p_ellipse(cx, T, 2.6 if rr <= 0 else 3.6, face_h + 0.2) for cx in (T, 2 * T)]
    inner = vc.Group(dressing(tile, list(Ls.values()), ib), clip=[tile])
    thumb = vc.Group(vc.transform_nodes([island], (0.5, 0, 0, 0.5, 0, -T * 0.5)), clip=[vc.p_rect(0, 0, T, T)])
    return [thumb, inner, island]


def cliff_face_tile(body, seed):
    r = vi._r4(body)
    els = []
    rnd = random.Random(seed * 7 + 3)
    for x in (0, 4, 8, 12):
        w = 4
        els += [rect(x, 0, x + w, T, r[2] if (x // 4) % 2 else r[1]), rect(x, 0, x + 0.8, T, r[3], op=0.5),
                rect(x + w - 0.6, 0, x + w, T, r[0], op=0.6)]
    for _ in range(4):
        x, y = rnd.uniform(0, T), rnd.uniform(0, T)
        els.append(line([(x, y), (x + 0.6, y + 2)], r[0], 0.4, 0.7))
    return vi.wrap(els, bg=[rect(0, 0, T, T, r[1])])


def ground_tile(ground, seed=5):
    return pattern_tile("grass", ground, seed)


# ============================================================================= platforms, pillars, bridge

def platform_nodes(which, th, col, ol):
    """One-way platform piece (T x T): a slab at the top of the tile. Joined sides run past the tile edge so
    the outline only shows on the free ends."""
    body = [col(c) for c in th["body"]]
    cap = [col(c) for c in th["cap"]] if th.get("cap") else None
    style = th.get("edge", "grass")
    glow = [col(c) for c in th["glow"]] if th.get("glow") else None
    x0 = 1.0 if which in ("left", "single") else -3
    x1 = T - 1.0 if which in ("right", "single") else T + 3
    top, bot = 1.0, 8.0
    pts = []
    rl = 3.2 if which in ("left", "single") else 0
    rr_ = 3.2 if which in ("right", "single") else 0
    if rl:
        pts += _arc(x0 + rl, top + rl, rl, 180, 270)
    else:
        pts.append((x0, top))
    if rr_:
        pts += _arc(x1 - rr_, top + rr_, rr_, 270, 360) + [(x1 - 1.5, bot)]
    else:
        pts += [(x1, top), (x1, bot)]
    pts += [(x0 + 1.5, bot)] if rl else [(x0, bot)]
    path = vc.p_polygon(pts)
    fill = tiled(pattern_tile(th.get("pattern", "dirt"), body, int(th.get("seed", 1)), glow), T * 2, T)
    fill = vc.transform_nodes(fill, vc.translate(-T / 2, 0))
    els = [vc.Group(fill, clip=[path]),
           vc.Group([S(vc.p_rect(-4, bot - 2.4, T + 4, bot), body[0], op=0.55),
                     S(path, None, stroke=body[0], w=2.4, op=0.3)], clip=[path])]
    if cap:
        xs = _xs(x0, x1)
        els.append(vc.Group(cap_nodes(xs, lambda x: _surface_y(pts, x, True), cap, style, ol, None, glow,
                                      int(th.get("seed", 1)), depth=2.6), clip=[path]))
    els.append(vc.Group([S(path, None, stroke=ol, w=OLW * 2)], clip=[path]))
    # hanging roots / rivets under the slab
    for x in (3.5, 9, 13):
        if x0 < x < x1:
            if style == "metal":
                els.append(S(vc.p_rect(x - 0.6, bot, x + 0.6, bot + 1.6), body[0]))
            elif cap is not None and style != "molten":
                els.append(vc.Shape(vc.p_polygon([(x, bot - 0.3), (x + 0.5, bot + 1.6), (x - 0.2, bot + 2.8)],
                                                 closed=False), stroke=body[0], width=0.6))
    return [vc.Group(els, clip=[vc.p_rect(0, 0, T, T)])]


def pillar_nodes(which, th, col, ol):
    """A narrow column, 8 units wide: top (with a cap), mid and bottom (with a flared foot)."""
    body = [col(c) for c in th["body"]]
    cap = [col(c) for c in th["cap"]] if th.get("cap") else None
    glow = [col(c) for c in th["glow"]] if th.get("glow") else None
    x0, x1 = 4.0, 12.0
    y0 = 0.5 if which == "top" else -3
    y1 = T - 0.5 if which == "bottom" else T + 3
    pts = [(x0, y0), (x1, y0)]
    if which == "bottom":
        pts += [(x1, y1 - 3), (x1 + 1.8, y1), (x0 - 1.8, y1), (x0, y1 - 3)]
    else:
        pts += [(x1, y1), (x0, y1)]
    path = vc.p_polygon(pts)
    fill = tiled(pattern_tile(th.get("pattern", "dirt"), body, int(th.get("seed", 1)) + 3, glow), T, T * 2)
    els = [vc.Group(vc.transform_nodes(fill, vc.translate(0, -T / 2)), clip=[path]),
           vc.Group([S(vc.p_rect(x1 - 2.2, -4, x1, T + 4), body[0], op=0.45),
                     S(vc.p_rect(x0, -4, x0 + 1.2, T + 4), body[3], op=0.35)], clip=[path])]
    if which == "top" and cap:
        els.append(vc.Group(cap_nodes(_xs(x0, x1), lambda x: y0, cap, th.get("edge", "grass"), ol, None, glow,
                                      depth=2.6), clip=[path]))
    els.append(vc.Group([S(path, None, stroke=ol, w=OLW * 2)], clip=[path]))
    return [vc.Group(els, clip=[vc.p_rect(0, 0, T, T)])]


def bridge_nodes(col, ol, wood=("w0", "w1", "w2", "w3"), rope=("d1", "d3")):
    """Rope bridge piece (T x T) that repeats sideways: planks on two ropes, with a hand rope above."""
    w = [col(c) for c in wood]
    rp = [col(c) for c in rope]
    els = [vc.Shape(vc.p_smooth([(x, 3 + 0.9 * math.sin(math.pi * (x + 2) / 10)) for x in (-2, 3, 8, 13, 18)],
                                closed=False), stroke=ol, width=1.3),
           vc.Shape(vc.p_smooth([(x, 3 + 0.9 * math.sin(math.pi * (x + 2) / 10)) for x in (-2, 3, 8, 13, 18)],
                                closed=False), stroke=rp[1], width=0.6)]
    for x in (0.0, 8.0):
        els += [line([(x + 0.5, 3.6), (x + 0.5, 9)], ol, 0.9), line([(x + 0.5, 3.6), (x + 0.5, 9)], rp[0], 0.4)]
    for i in range(4):
        x = i * 4 + 0.3
        els += [S(vc.p_roundrect(x - 0.3, 8.4, x + 3.7, 12.2, 0.6), ol),
                S(vc.p_roundrect(x, 8.7, x + 3.4, 11.9, 0.5), w[2] if i % 2 else w[1]),
                rect(x, 8.7, x + 3.4, 9.4, w[3], op=0.8), rect(x + 2.6, 9.4, x + 3.4, 11.9, w[0], op=0.5)]
    els += [line([(-1, 9.6), (17, 9.6)], rp[0], 0.5), line([(-1, 11.2), (17, 11.2)], rp[0], 0.5)]
    return [vc.Group(els, clip=[vc.p_rect(0, 0, T, T)])]


def far_tile(size, th, col, darken_k=0.55, tint=None, seed=1):
    """Seamless distant ground for a far parallax layer: soft rounded mounds in the theme's colours."""
    body = [col(c) for c in th["body"]]
    cap = [col(c) for c in th["cap"]] if th.get("cap") else body
    rnd = random.Random(seed * 13 + 1)
    els = []
    for row in range(3):
        y = size * (0.25 + 0.3 * row)
        c = vc.mix(cap[1 + (row % 2)], body[1], 0.35 * row)
        for i in range(4):
            x = rnd.uniform(0, size)
            rx, ry = rnd.uniform(size * 0.18, size * 0.32), rnd.uniform(size * 0.12, size * 0.2)
            els.append(S(vc.p_ellipse(x, y, rx, ry), c))
            els.append(S(vc.p_ellipse(x - rx * 0.25, y - ry * 0.45, rx * 0.5, ry * 0.3), lift(c, 0.12), op=0.6))
    nodes = vi.wrap(els, size, size, bg=[rect(0, 0, size, size, body[1])])
    tc = col(tint) if tint else None
    return vc.recolor_nodes(nodes, lambda c: depth_color(c, darken_k, tc, 0.35))


def depth_color(c, dk=0.45, tint=None, amount=0.35, desat=0.3):
    """Atmospheric depth: less saturation, pulled toward the tint, darker."""
    g = int(round(c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11))
    c = vc.mix(c, (g, g, g, c[3]), desat)
    if tint is not None:
        c = vc.mix(c, (tint[0], tint[1], tint[2], c[3]), amount)
    return vc.mix(c, (0, 0, 0, c[3]), dk)


def night_nodes(nodes, darken_k=0.42, tint=(31, 35, 80, 255), amount=0.45):
    """Night version: every colour darker and cooler, except what is tagged 'lit' (flames, lit windows)."""
    fn = lambda c: vc.mix(vc.mix(c, (tint[0], tint[1], tint[2], c[3]), amount), (0, 0, 0, c[3]), darken_k)  # noqa
    out = []
    for n in nodes:
        if getattr(n, "tag", None) == "lit":
            out.append(n)
        elif isinstance(n, vc.Group):
            out.append(vc.Group(night_nodes(n.children, darken_k, tint, amount), n.opacity, n.clip, n.tag))
        else:
            out.append(n.recolored(fn))
    return out


def sky_nodes(ramp, h, w=16):
    stops = [(i / (len(ramp) - 1), c) for i, c in enumerate(ramp)]
    return [S(vc.p_rect(0, 0, w, h), vc.Linear(0, 0, 0, h, stops))]


# ============================================================================= skyline

def skyline_building(rnd, h, near, body, win, lit, night):
    """One city silhouette (its own piece): a block with a roof shape, a darker side and a window grid.
    Returns (nodes, width, height) with the base at y = height."""
    bw = rnd.choice([10, 12, 14, 16, 18, 20, 24])
    bh = rnd.uniform(0.35, 0.92) * h * (0.6 + 0.4 * near)
    roof = rnd.choice(["flat", "flat", "antenna", "stepped", "dome", "slant", "spire"])
    top = 0
    H = bh + (8 if roof in ("antenna", "spire") else 4)
    y0 = H - bh
    els = []
    shape = [vc.p_rect(0, y0, bw, H)]
    if roof == "stepped":
        shape.append(vc.p_rect(bw * 0.2, y0 - 4, bw * 0.8, y0 + 1))
    elif roof == "dome":
        shape.append(vc.p_ellipse(bw / 2, y0, bw * 0.32, 3.2))
    elif roof == "slant":
        shape.append(vc.p_polygon([(0, y0 + 0.5), (bw, y0 - 3.5), (bw, y0 + 0.5)]))
    elif roof == "spire":
        shape.append(vc.p_polygon([(bw * 0.35, y0 + 0.5), (bw / 2, y0 - 8), (bw * 0.65, y0 + 0.5)]))
    elif roof == "antenna":
        shape.append(vc.p_rect(bw * 0.6, y0 - 7, bw * 0.6 + 0.8, y0 + 0.5))
    for p in shape:
        els.append(S(p, body[1]))
    els.append(vc.Group([S(vc.p_rect(bw * 0.68, top - 10, bw, H), body[0], op=0.7)], clip=shape))
    els.append(vc.Group([S(vc.p_rect(0, top - 10, bw * 0.12, H), body[2], op=0.5)], clip=shape))
    if win is not None:
        cols = max(1, int((bw - 3) // 3))
        rows = max(1, int((bh - 4) // 4))
        wins, lits = [], []
        for j in range(rows):
            for i in range(cols):
                x = 2 + i * 3
                y = y0 + 2.5 + j * 4
                if x + 1.4 > bw - 1.2:
                    continue
                hsh = rnd.random()
                if lit is not None and hsh < 0.45:
                    lits.append((x, y))
                elif hsh < 0.8:
                    wins.append(rect(x, y, x + 1.4, y + 2, win, op=0.75))
        els += wins
        if lits:
            els.append(vc.Group([rect(x, y, x + 1.4, y + 2, lit) for x, y in lits], tag="lit"))
    return els, bw, H


def skyline_layer(w, h, near, seed, body, win=None, lit=None, frames=1):
    """A row of buildings that wraps sideways. Returns (frames of nodes, [(piece nodes, bw, bh)])."""
    rnd = random.Random(seed)
    pieces = []
    x = 0.0
    placed = []
    while x < w - 6:
        b = skyline_building(random.Random(rnd.randint(1, 10 ** 6)), h, near, body, win, lit, lit is not None)
        pieces.append(b)
        placed.append((x, b))
        x += b[1] + rnd.choice([0, 0, 1, 2, 3])
    # stretch the spacing so the row fills exactly w (it wraps)
    k = w / max(1.0, x)
    out_frames = []
    for f in range(frames):
        els = []
        for i, (px, (nodes, bw, bh)) in enumerate(placed):
            ns = nodes
            if f and lit is not None:   # living windows: a few switch on or off each frame
                ns = [n if getattr(n, "tag", None) != "lit" else
                      vc.Group([c for j, c in enumerate(n.children) if _hash(seed, i, j, f) % 5], tag="lit")
                      for n in nodes]
            els += vc.transform_nodes(ns, vc.translate(px * k, h - bh))
        out_frames.append(vi.wrap(els, w, h, wrap_y=False))
    return out_frames, pieces


def foreground_nodes(w, h, c0):
    """Dark front silhouette that wraps sideways: rolling ground with grass blades."""
    pts = [(x, h - 10 - 4 * math.sin(2 * math.pi * x / w * 3) - 3 * math.sin(2 * math.pi * x / w * 7))
           for x in _xs(0, w, 1.0)]
    els = [S(vc.p_polygon(pts + [(w, h), (0, h)]), c0)]
    for i, (x, y) in enumerate(pts):
        if _hash(7, i) % 3 == 0:
            hh = 1.5 + _hash(9, i) % 5
            lean = ((_hash(11, i) % 5) - 2) * 0.4
            els.append(S(vc.p_polygon([(x - 0.7, y + 0.5), (x + lean, y - hh), (x + 0.7, y + 0.5)]), c0))
    return vi.wrap(els, w, h, wrap_y=False)


# ============================================================================= facades

FACADES = {
    "brick": {"wall": ["r0", "r1", "r2", "r3"], "trim": ["s1", "s2", "s3", "s4"], "pattern": "bricks"},
    "wood": {"wall": ["w0", "w1", "w2", "w3"], "trim": ["d1", "d2", "d3", "n2"], "pattern": "boards"},
    "glass": {"wall": ["m0", "m1", "m2", "m3"], "trim": ["s0", "s1", "s2", "s3"], "pattern": "curtain"},
    "panel": {"wall": ["c0", "c1", "c2", "c3"], "trim": ["n0", "n1", "n2", "n3"], "pattern": "panels"},
    "stone": {"wall": ["s0", "s1", "s2", "s3"], "trim": ["n0", "n1", "n2", "n3"], "pattern": "stone"},
    "stucco": {"wall": ["d1", "d2", "d3", "n2"], "trim": ["w0", "w1", "w2", "w3"], "pattern": "plain"},
}
FACADE_PIECES = ("wall", "window", "window_lit", "door", "shop", "awning", "cornice", "base")


def facade_nodes(material, piece, col, ol, night=False, f=None, seed=1):
    """One T x T building-front tile that repeats sideways and up. Windows show glass by day and a lit room
    at night; `window_lit` is always lit. Light is tagged 'lit' so the night version keeps it bright."""
    f = dict(FACADES.get(material, {}), **(f or {}))
    wall = [col(c) for c in f["wall"]]
    trim = [col(c) for c in f["trim"]]
    glass = [col(c) for c in f.get("glass", ["a0", "a1", "a2", "a3"])]
    light = [col(c) for c in f.get("light", ["o1", "o2", "n3"])]
    els = list(pattern_tile(f.get("pattern", "plain"), wall, seed))

    def frame(x0, y0, x1, y1):
        return [S(vc.p_rect(x0 - 1.2, y0 - 1.2, x1 + 1.2, y1 + 1.2), ol), rect(x0 - 0.9, y0 - 0.9, x1 + 0.9, y1 + 0.9, trim[2]),
                rect(x0 - 0.9, y0 - 0.9, x1 + 0.9, y0 - 0.3, trim[3]), rect(x1 + 0.3, y0 - 0.3, x1 + 0.9, y1 + 0.9, trim[1])]

    def window(x0, y0, x1, y1, on, curtains=True):
        out = frame(x0, y0, x1, y1)
        if on:
            ins = [S(vc.p_rect(x0, y0, x1, y1), vc.Linear(0, y0, 0, y1, [(0, light[2]), (1, light[0])]))]
            if curtains:
                ins += [S(vc.p_polygon([(x0, y0), (x0 + 2, y0), (x0 + 1, y1)]), darken(light[0], 0.35), op=0.8),
                        S(vc.p_polygon([(x1, y0), (x1 - 2, y0), (x1 - 1, y1)]), darken(light[0], 0.35), op=0.8)]
            ins += [rect((x0 + x1) / 2 - 0.3, y0, (x0 + x1) / 2 + 0.3, y1, trim[1]),
                    rect(x0, (y0 + y1) / 2 - 0.3, x1, (y0 + y1) / 2 + 0.3, trim[1])]
            out.append(vc.Group(ins, tag="lit"))
        else:
            out += [S(vc.p_rect(x0, y0, x1, y1), vc.Linear(x0, y0, x1, y1, [(0, glass[3]), (0.45, glass[1]), (1, glass[0])])),
                    vc.Group([S(vc.p_polygon([(x0 + 1, y1), (x1 - 2, y0), (x1 - 0.6, y0), (x0 + 2.4, y1)]), WHITE, op=0.25)],
                             clip=[vc.p_rect(x0, y0, x1, y1)]),
                    rect((x0 + x1) / 2 - 0.3, y0, (x0 + x1) / 2 + 0.3, y1, trim[1]),
                    rect(x0, (y0 + y1) / 2 - 0.3, x1, (y0 + y1) / 2 + 0.3, trim[1])]
        out += [S(vc.p_rect(x0 - 1.8, y1 + 0.9, x1 + 1.8, y1 + 2.2), ol), rect(x0 - 1.5, y1 + 0.9, x1 + 1.5, y1 + 1.9, trim[3])]
        return out

    if piece == "window":
        els += window(4, 3, 12, 11, night)
    elif piece == "window_lit":
        els += window(4, 3, 12, 11, True)
    elif piece == "door":
        els += [S(vc.p_rect(2.6, 2.4, 13.4, T), ol), rect(3.2, 3, 12.8, T, trim[2]), rect(3.2, 3, 12.8, 3.8, trim[3]),
                S(vc.p_roundrect(4.6, 4.4, 11.4, T + 1, 0.6), ol), rect(5, 4.8, 11, T, wall[0] if material != "wood" else trim[0]),
                rect(5.6, 5.4, 10.4, 9.6, lift(trim[1], 0.1)), rect(5.6, 10.6, 10.4, 15.4, lift(trim[1], 0.1)),
                rect(5.6, 5.4, 10.4, 6, trim[3], op=0.6), rect(5.6, 10.6, 10.4, 11.2, trim[3], op=0.6),
                S(vc.p_ellipse(9.6, 10.2, 0.6), ol), S(vc.p_ellipse(9.5, 10.1, 0.35), light[1])]
        if night:
            els.append(vc.Group([S(vc.p_ellipse(8, 2.2, 2.2, 1.2), light[2]),
                                 S(vc.p_ellipse(8, 3.6, 5, 2.6), vc.Radial(8, 3.6, 5, 3, [(0, vc.with_alpha(light[1], 0.5)),
                                                                                    (1, vc.with_alpha(light[1], 0))]))],
                                tag="lit"))
    elif piece == "shop":
        els += [S(vc.p_rect(0, 0.6, T, 4.6), ol), rect(0, 1, T, 4.2, trim[2]), rect(0, 1, T, 1.6, trim[3]),
                rect(2, 2, 14, 3.2, lift(trim[1], 0.25))]
        els += [S(vc.p_rect(0, 5.4, T, T), ol)]
        if night:
            shop = [S(vc.p_rect(0, 6, T, T - 2), vc.Linear(0, 6, 0, T - 2, [(0, light[2]), (1, light[0])]))]
            for x in (2.5, 7, 11.5):
                shop += [S(vc.p_roundrect(x, 10.5, x + 2.8, 13.6, 0.5), darken(light[0], 0.4))]
            els.append(vc.Group(shop, tag="lit"))
        else:
            els += [S(vc.p_rect(0, 6, T, T - 2), vc.Linear(0, 6, T, T - 2, [(0, glass[3]), (0.5, glass[1]), (1, glass[0])])),
                    vc.Group([S(vc.p_polygon([(1, T - 2), (8, 6), (10, 6), (3, T - 2)]), WHITE, op=0.22)],
                             clip=[vc.p_rect(0, 6, T, T - 2)])]
            for i, x in enumerate((2.5, 7, 11.5)):
                c = [col("r2"), col("o2"), col("e2")][i]
                els += [S(vc.p_roundrect(x, 10.5, x + 2.8, 13.6, 0.5), c), rect(x, 10.5, x + 2.8, 11.2, lift(c, 0.3))]
        els += [rect(0, T - 2, T, T, trim[1]), rect(0, T - 2, T, T - 1.5, trim[3])]
    elif piece == "awning":
        stripes = [trim[2], wall[2] if material != "glass" else col("r2")]
        canopy = vc.p_polygon([(0, 2)] + [(T, 2)] + [(T, 8.5)] +
                              [(x, 8.5 + (1.6 if (x % 4) == 2 else 0)) for x in (14, 12, 10, 8, 6, 4, 2, 0)])
        stripe_els = [rect(i * 2, 0, i * 2 + 2, 11, stripes[i % 2]) for i in range(8)]
        els += [S(vc.p_rect(0, 1.4, T, 2.8), ol), vc.Shape(canopy, fill=ol, stroke=ol, width=OLW),
                vc.Group(stripe_els + [S(vc.p_rect(0, 2, T, 4), WHITE, op=0.25),
                                       S(vc.p_rect(0, 7, T, 11), darken(stripes[0], 0.4), op=0.35)], clip=[canopy]),
                S(vc.p_rect(0, 10.8, T, 12.5), (0, 0, 0, 80))]
    elif piece == "cornice":
        els = [vc.Group(els, clip=[vc.p_rect(0, 8, T, T)])]
        els += [S(vc.p_rect(0, 3.4, T, 8.8), ol), rect(0, 4, T, 8.2, trim[2]), rect(0, 4, T, 4.8, trim[3]),
                rect(0, 7.2, T, 8.2, trim[1])]
        for x in (1, 5, 9, 13):
            els += [rect(x, 8.2, x + 2, 9.6, trim[2]), rect(x, 9.2, x + 2, 9.6, trim[0])]
        els += [S(vc.p_rect(-1, 1.2, T + 1, 4), ol), rect(0, 1.8, T, 3.6, trim[3]), rect(0, 3.0, T, 3.6, trim[1])]
    elif piece == "base":
        st = vi.floor_nodes("bricks", [trim[0], trim[1], trim[2], trim[3]], seed + 3)
        els += [S(vc.p_rect(0, 7.4, T, 8.8), ol), vc.Group(st, clip=[vc.p_rect(0, 8.2, T, T)]),
                rect(0, 8.2, T, 9.0, trim[3]), rect(0, T - 1.2, T, T, trim[0])]
    elif piece != "wall":
        raise ValueError(f"unknown facade piece '{piece}'")
    return [vc.Group(els, clip=[vc.p_rect(0, 0, T, T)])]


# ============================================================================= side props

SIDE_PROPS = {
    "pine": (1, 2, "nature"), "round_tree": (2, 2, "nature"), "palm": (2, 3, "nature"), "bush": (1, 1, "nature"),
    "rock": (1, 1, "nature"), "mushroom": (1, 1, "nature"), "flowers": (1, 1, "nature"), "grass_tuft": (1, 1, "nature"),
    "beehive": (1, 2, "nature"), "vine": (1, 2, "hanging"), "chain": (1, 2, "hanging"),
    "barrel": (1, 1, "objects"), "crate": (1, 1, "objects"), "sign": (1, 1, "objects"), "fence": (1, 1, "objects"),
    "torch": (1, 1, "objects"), "spikes": (1, 1, "objects"), "chest": (1, 1, "objects"),
    "lamp": (1, 3, "street"), "traffic_light": (1, 3, "street"), "bin": (1, 1, "street"), "trash_bag": (1, 1, "street"),
    "hydrant": (1, 1, "street"), "bench": (2, 1, "street"), "cone": (1, 1, "street"), "street_sign": (1, 2, "street"),
    "pole": (1, 3, "street"),
}
# motion, amplitude, frames, fps: slow loops so a level never looks frozen
PROP_MOTIONS = {
    "pine": ("sway", 0.8, 4, 4), "round_tree": ("sway", 1.0, 4, 4), "palm": ("sway", 1.8, 8, 6),
    "bush": ("sway", 0.6, 4, 4), "flowers": ("sway", 0.9, 4, 4), "grass_tuft": ("sway", 1.0, 4, 4),
    "mushroom": ("sway", 0.4, 4, 4), "vine": ("swing", 4.0, 4, 4), "chain": ("swing", 3.0, 4, 4),
    "torch": ("flicker", 0, 4, 8), "lamp": ("buzz", 0, 6, 4), "traffic_light": ("signal", 0, 8, 1),
}


def _shadow(cx, cy, rx, ry=1.1):
    return S(vc.p_ellipse(cx, cy, rx, ry), (0, 0, 0, 70))


def _crown(d, cx, cy, r, lv, rnd, n=7):
    """Leafy crown of overlapping clumps with a lit top-left and a shaded bottom-right."""
    cl = [(cx, cy, r * 0.75)]
    for i in range(n):
        a = 2 * math.pi * i / n + rnd.uniform(-0.3, 0.3)
        cl.append((cx + math.cos(a) * r * 0.5, cy + math.sin(a) * r * 0.42, r * rnd.uniform(0.42, 0.55)))
    paths = [vc.p_ellipse(x, y, rr, rr * 0.92) for x, y, rr in cl]
    for p in paths:
        d.body(p, lv[2])
    d.add(vc.Group([S(vc.p_ellipse(cx + r * 0.45, cy + r * 0.5, r * 0.95, r * 0.7), lv[1]),
                    S(vc.p_ellipse(cx + r * 0.6, cy + r * 0.7, r * 0.6, r * 0.4), lv[0], op=0.6)]
                   + [S(vc.p_ellipse(x - rr * 0.3, y - rr * 0.35, rr * 0.55, rr * 0.4), lv[3], op=0.85)
                      for x, y, rr in cl if x <= cx + 0.5 and y <= cy + 0.5]
                   + [S(vc.p_ellipse(x - rr * 0.4, y - rr * 0.5, rr * 0.2, rr * 0.14), lv[4], op=0.8)
                      for x, y, rr in cl[:4]], clip=paths))


def prop_nodes(kind, col, ol, p=None, t=0.0, night=False):
    """One side-view prop in its tile box (base at the bottom, hanging props from the top). `t` is the loop
    phase 0..1 of its motion; lights are tagged 'lit'."""
    p = p or {}
    C = lambda key, dflt: [col(c) for c in p.get(key, dflt)]  # noqa: E731
    wd = C("wood", ["w0", "w1", "w2", "w3"])
    lv = C("leaves", ["g0", "g1", "g2", "g3", "g4"])
    st = C("stone", ["s0", "s1", "s2", "s3"])
    mt = C("metal", ["m0", "m1", "m2", "m3"])
    w, h, _ = SIDE_PROPS[kind]
    W, H = w * T, h * T
    rnd = random.Random(_hash(kind, p.get("seed", 1)))
    d = vi.Draw(ol)
    pre = []
    lit = []
    s1 = math.sin(2 * math.pi * t)
    if kind == "pine":
        pre.append(_shadow(8.5, H - 0.6, 5))
        d.body(vc.p_rect(7, H - 7, 9.4, H), wd[1])
        d.add(rect(8.4, H - 7, 9.4, H, wd[0]))
        for i, (top, half) in enumerate(((3, 3.6), (9, 5.4), (15, 7.0))):
            bot = top + 11
            poly = vc.p_polygon([(8, top), (8 + half, bot), (8 + half * 0.4, bot - 1), (8, bot + 0.4),
                                 (8 - half * 0.4, bot - 1), (8 - half, bot)])
            d.body(poly, lv[2])
            d.clipped(poly, [S(vc.p_polygon([(8, top), (8 + half * 1.3, bot + 1), (8.3, bot + 1)]), lv[1]),
                             S(vc.p_polygon([(8, top), (8 - half * 0.8, bot - 0.6), (8 - half * 0.4, bot - 1.6)]), lv[3]),
                             rect(0, bot - 1.2, W, bot + 1, lv[0], op=0.6)])
    elif kind == "round_tree":
        pre.append(_shadow(17, H - 0.6, 9))
        trunk = vc.p_polygon([(12.5, H), (14.2, H - 2.5), (14.6, 16), (17.6, 16), (18, H - 2.5), (19.8, H)])
        d.body(trunk, wd[1])
        d.clipped(trunk, [rect(16.6, 10, 21, H, wd[0]), rect(14.6, 16, 15.3, H - 2, wd[2])])
        _crown(d, 16, 12.5, 11, lv, rnd, 8)
        for _ in range(3):
            x, y = rnd.uniform(9, 22), rnd.uniform(8, 17)
            d.add(S(vc.p_ellipse(x, y, 0.9), col(p.get("fruit", "r2"))), S(vc.p_ellipse(x - 0.3, y - 0.3, 0.3), WHITE, op=0.6))
    elif kind == "palm":
        pre.append(_shadow(15, H - 0.6, 6))
        pts = [(14 + 4 * (1 - (1 - u) ** 2) * 1.0, H - u * 34) for u in [i / 8 for i in range(9)]]
        for i in range(8):
            (x0, y0), (x1, y1) = pts[i], pts[i + 1]
            seg = vc.p_polygon([(x0 - 1.8, y0), (x0 + 1.8, y0), (x1 + 1.6, y1), (x1 - 1.6, y1)])
            d.body(seg, wd[2] if i % 2 else wd[1])
            d.clipped(seg, [rect(x0 + 0.4, y1 - 1, x0 + 3, y0 + 1, wd[0], op=0.6), rect(x0 - 2, y0 - 0.8, x0 + 2, y0, wd[3], op=0.5)])
        tx, ty = pts[-1]
        for a, ln in ((200, 13), (230, 12), (265, 10), (300, 12), (335, 13), (160, 10), (20, 10)):
            ar = math.radians(a)
            ex, ey = tx + math.cos(ar) * ln, ty + math.sin(ar) * ln * 0.6 + 4
            mx, my = tx + math.cos(ar) * ln * 0.5, ty + math.sin(ar) * ln * 0.4 - 1.5
            nx, ny = -math.sin(ar) * 1.8, math.cos(ar) * 1.8
            leaf = vc.p_smooth([(tx, ty), (mx + nx, my + ny), (ex, ey), (mx - nx, my - ny)])
            d.body(leaf, lv[2])
            d.clipped(leaf, [vc.Shape(vc.p_polygon([(tx, ty), (mx, my), (ex, ey)], closed=False), stroke=lv[3], width=0.5),
                             S(vc.p_ellipse(mx - nx, my - ny + 1, 4, 1.4), lv[1], op=0.7)])
        for dx in (-1.6, 0.8):
            d.body(vc.p_ellipse(tx + dx, ty + 2.2, 1.3), wd[0])
    elif kind == "bush":
        pre.append(_shadow(8, H - 0.6, 6.5))
        paths = [vc.p_ellipse(5, H - 5, 4.2, 3.8), vc.p_ellipse(11, H - 5, 4.2, 3.8), vc.p_ellipse(8, H - 8, 4.6, 4.2)]
        for pp in paths:
            d.body(pp, lv[2])
        d.add(vc.Group([S(vc.p_ellipse(11, H - 2.5, 7, 3), lv[1]), S(vc.p_ellipse(6.4, H - 9.6, 2.2, 1.4), lv[3]),
                        S(vc.p_ellipse(3.8, H - 6.4, 1.6, 1.1), lv[3]), S(vc.p_ellipse(6, H - 10, 0.7, 0.45), lv[4])],
                       clip=paths))
        for x, y in ((6, H - 6), (10.5, H - 8), (12, H - 4.5)):
            d.add(S(vc.p_ellipse(x, y, 0.75), col(p.get("berries", "c2"))))
    elif kind == "rock":
        pre.append(_shadow(8.5, H - 0.5, 7))
        pts = [(1.6, H), (2.6, H - 6), (5.5, H - 10), (10.5, H - 10.6), (14, H - 6.5), (14.6, H)]
        body = vc.p_rounded_polygon(pts, 1.4)
        d.body(body, st[2])
        d.clipped(body, [S(vc.p_polygon([(8, H - 7), (16, H - 9), (16, H + 1), (9, H + 1)]), st[1]),
                         S(vc.p_polygon([(8, H - 7), (2, H - 5), (5, H - 11), (9, H - 11)]), st[3]),
                         line([(8, H - 7), (9, H)], st[0], 0.5), line([(8, H - 7), (4, H - 3)], st[1], 0.4),
                         S(vc.p_ellipse(5.6, H - 9.2, 1.4, 0.6), lift(st[3], 0.4))])
        if p.get("moss", True):
            d.clipped(body, [S(vc.p_ellipse(7, H - 10.4, 4, 1.4), lv[2]), S(vc.p_ellipse(6.4, H - 10.8, 2.4, 0.6), lv[3])])
    elif kind == "mushroom":
        cap = C("cap", ["r0", "r1", "r2", "r3"])
        pre.append(_shadow(8, H - 0.5, 5))
        stem = vc.p_roundrect(6.4, H - 7, 9.6, H, 1.0)
        d.body(stem, col("n2"))
        d.clipped(stem, [rect(8.6, H - 8, 10, H, col("n1")), rect(6.4, H - 1.2, 10, H, col("n0"), op=0.6)])
        cp = vc.p_smooth([(1.6, H - 6.4), (3, H - 11.5), (8, H - 13.6), (13, H - 11.5), (14.4, H - 6.4), (8, H - 5.6)])
        d.body(cp, cap[2])
        d.clipped(cp, [S(vc.p_ellipse(11.5, H - 6, 6, 3), cap[1]), S(vc.p_ellipse(5.6, H - 11.4, 2.6, 1.2), cap[3]),
                       S(vc.p_ellipse(5, H - 8.6, 1.3, 1.0), col("n3")), S(vc.p_ellipse(9.6, H - 11, 1.1, 0.8), col("n3")),
                       S(vc.p_ellipse(11.6, H - 7.8, 0.9, 0.7), col("n3"))])
    elif kind == "flowers":
        pre.append(_shadow(8, H - 0.4, 5.5))
        heads = p.get("colors", ["o2", "c2", "n3"])
        for i, (x, top) in enumerate(((4, H - 8), (8, H - 11), (12, H - 7.5))):
            d.add(line([(x, H), (x + 0.5, top)], lv[1], 0.8))
            d.add(S(vc.p_polygon([(x, H - 3), (x - 2.4, H - 5), (x - 0.4, H - 4.4)]), lv[2]))
            c = col(heads[i % len(heads)])
            for k in range(5):
                a = 2 * math.pi * k / 5 + i
                d.body(vc.p_ellipse(x + 0.5 + math.cos(a) * 1.3, top + math.sin(a) * 1.3, 1.1), c)
            d.add(S(vc.p_ellipse(x + 0.5, top, 0.8), col("o1")))
    elif kind == "grass_tuft":
        for i, (x, ht, lean) in enumerate(((4, 6, -1.6), (6, 9, -0.6), (8, 11, 0.4), (10, 8, 1.2), (12, 6, 2))):
            blade = vc.p_polygon([(x - 1.1, H), (x + lean, H - ht), (x + 1.1, H)])
            d.body(blade, lv[2] if i % 2 else lv[3])
            d.clipped(blade, [rect(x, H - ht, x + 2, H, lv[1], op=0.6)])
    elif kind == "beehive":
        pre.append(_shadow(8, H - 0.5, 4.5))
        d.body(vc.p_rect(7.2, H - 10, 8.8, H), wd[1])
        dome = vc.p_smooth([(2.4, H - 9), (2.8, H - 17), (8, H - 23), (13.2, H - 17), (13.6, H - 9)])
        d.body(dome, col("o1"))
        bands = [rect(0, y, W, y + 0.8, col("o0")) for y in (H - 20, H - 17, H - 14, H - 11.4)]
        d.clipped(dome, bands + [S(vc.p_ellipse(11.5, H - 12, 3.4, 6), col("o0"), op=0.5),
                                 S(vc.p_ellipse(5.4, H - 18.4, 1.6, 2.6), col("n3"), op=0.7),
                                 S(vc.p_ellipse(8, H - 11, 1.4, 1.2), ol)])
        for k in range(3):
            a = 2 * math.pi * (t + k / 3)
            bx, by = 8 + 5 * math.cos(a), H - 14 + 3 * math.sin(a * 2) - 6
            d.add(S(vc.p_ellipse(bx, by, 0.8, 0.6), col("o2")), line([(bx - 0.3, by - 0.5), (bx + 0.3, by + 0.5)], ol, 0.3),
                  S(vc.p_ellipse(bx - 0.2, by - 0.8, 0.5, 0.3), WHITE, op=0.7))
    elif kind == "vine":
        pts = [(8 + 1.8 * math.sin(i * 1.3), i * 3.4) for i in range(9)]
        d.add(vc.Shape(vc.p_smooth(pts, closed=False), stroke=ol, width=2.0),
              vc.Shape(vc.p_smooth(pts, closed=False), stroke=lv[1], width=0.9))
        for i, (x, y) in enumerate(pts[1:], 1):
            sx = 1 if i % 2 else -1
            leaf = vc.p_smooth([(x, y), (x + sx * 2.2, y - 1.6), (x + sx * 4, y + 0.2), (x + sx * 2, y + 1.4)])
            d.body(leaf, lv[2] if i % 3 else lv[3])
            d.clipped(leaf, [line([(x, y), (x + sx * 3.5, y)], lv[1], 0.35)])
    elif kind == "chain":
        for i in range(8):
            y = 1.5 + i * 3.2
            if i % 2 == 0:
                d.body(vc.p_ellipse(8, y + 1.2, 1.5, 2.2), mt[2])
                d.add(S(vc.p_ellipse(8, y + 1.2, 0.6, 1.3), (0, 0, 0, 0)), S(vc.p_ellipse(7.4, y + 0.4, 0.4, 0.8), mt[3]))
                d.add(S(vc.p_ellipse(8, y + 1.2, 0.55, 1.2), ol))
            else:
                d.body(vc.p_roundrect(7.4, y - 0.5, 8.6, y + 2.9, 0.6), mt[1])
        d.body(vc.p_ellipse(8, 28.6, 2.6), mt[1])
        d.add(S(vc.p_ellipse(7.2, 27.8, 0.9, 0.7), mt[3]))
    elif kind == "barrel":
        pre.append(_shadow(8.5, H - 0.4, 6))
        body = vc.p_roundrect(3.4, H - 12, 12.6, H, 2.4)
        d.body(body, wd[2])
        d.clipped(body, [rect(9.6, H - 13, 13, H + 1, wd[1]), rect(4.4, H - 13, 5.8, H + 1, wd[3]),
                         rect(3, H - 10, 13, H - 8.8, mt[1]), rect(3, H - 3.6, 13, H - 2.4, mt[1]),
                         rect(3, H - 10, 13, H - 9.6, mt[3]), rect(3, H - 3.6, 13, H - 3.2, mt[3]),
                         line([(8, H - 12), (8, H)], wd[0], 0.35)])
        d.add(S(vc.p_ellipse(8, H - 11.6, 3.8, 0.9), wd[1]))
    elif kind == "crate":
        pre.append(_shadow(8.5, H - 0.4, 6.5))
        d.body(vc.p_rect(2.5, H - 11.5, 13.5, H), wd[2])
        d.add(rect(2.5, H - 11.5, 13.5, H - 10.3, wd[3]), rect(2.5, H - 1.2, 13.5, H, wd[1]),
              rect(2.5, H - 11.5, 3.8, H, wd[3]), rect(12.2, H - 11.5, 13.5, H, wd[1]),
              S(vc.p_polygon([(3.8, H - 2), (5, H - 1.2), (12.2, H - 9.5), (11, H - 10.3)]), wd[1]),
              line([(3.8, H - 6), (12.2, H - 6)], wd[0], 0.35))
        for x, y in ((3.2, H - 10.8), (12.8, H - 10.8), (3.2, H - 0.7), (12.8, H - 0.7)):
            d.add(S(vc.p_ellipse(x, y, 0.35), mt[1]))
    elif kind == "sign":
        pre.append(_shadow(8, H - 0.4, 3))
        d.body(vc.p_rect(7.2, H - 8, 8.8, H), wd[1])
        board = vc.p_polygon([(2, H - 14), (12.4, H - 14), (14.6, H - 11), (12.4, H - 8), (2, H - 8)])
        d.body(board, wd[2])
        d.clipped(board, [rect(0, H - 14, W, H - 13, wd[3]), rect(0, H - 9, W, H - 8, wd[1]),
                          line([(4, H - 11.6), (10.5, H - 11.6)], wd[0], 0.6), line([(4, H - 10), (8.5, H - 10)], wd[0], 0.6)])
    elif kind == "fence":
        for x in (3.5, 11.5):
            post = vc.p_polygon([(x - 1.3, H), (x - 1.3, H - 11), (x, H - 12.6), (x + 1.3, H - 11), (x + 1.3, H)])
            d.body(post, wd[2])
            d.clipped(post, [rect(x + 0.4, H - 13, x + 1.4, H, wd[1]), rect(x - 1.3, H - 13, x - 0.6, H, wd[3])])
        for y in (H - 9.5, H - 4.5):
            d.body(vc.p_rect(-1, y, T + 1, y + 2), wd[2])
            d.add(rect(-1, y, T + 1, y + 0.6, wd[3]), rect(-1, y + 1.5, T + 1, y + 2, wd[1]))
        return [vc.Group(pre + d.nodes(), clip=[vc.p_rect(0, 0, W, H)])]
    elif kind == "torch":
        d.body(vc.p_polygon([(7, H), (6.6, H - 7), (9.4, H - 7), (9, H)]), wd[1])
        d.add(rect(8.3, H - 7, 9.4, H, wd[0]))
        d.body(vc.p_roundrect(5.8, H - 8.6, 10.2, H - 6.4, 0.6), mt[1])
        d.add(rect(5.8, H - 8.6, 10.2, H - 8, mt[3]))
        lit += flame(8, H - 8.8, 2.4, 5.6 + 0.7 * math.sin(2 * math.pi * t * 2), 0.6 * math.sin(2 * math.pi * t), col)
    elif kind == "spikes":
        d.body(vc.p_rect(0.5, H - 3, 15.5, H), st[1])
        d.add(rect(0.5, H - 3, 15.5, H - 2.3, st[3]))
        for x in (2.5, 6.2, 9.8, 13.5):
            sp = vc.p_polygon([(x - 1.6, H - 3), (x, H - 12), (x + 1.6, H - 3)])
            d.body(sp, mt[2])
            d.clipped(sp, [S(vc.p_polygon([(x, H - 12), (x + 2, H - 3), (x, H - 3)]), mt[1]),
                           line([(x - 0.4, H - 4), (x - 0.1, H - 10)], mt[3], 0.4)])
    elif kind == "chest":
        gold = C("trim", ["o0", "o1", "o2", "n3"])
        pre.append(_shadow(8.5, H - 0.4, 7))
        lid = vc.p_smooth([(2, H - 7), (2.4, H - 11), (8, H - 13), (13.6, H - 11), (14, H - 7)])
        d.body(vc.p_rect(2, H - 7.4, 14, H), wd[2])
        d.body(lid, wd[2])
        d.clipped(lid, [S(vc.p_ellipse(6, H - 11.4, 3.4, 1.2), wd[3]), rect(11.8, H - 14, 14, H - 6, wd[1])])
        d.add(rect(2, H - 7.4, 14, H - 6.4, wd[0]), rect(11.8, H - 6.4, 14, H, wd[1]),
              rect(3.6, H - 13, 5, H, gold[1]), rect(11, H - 13, 12.4, H, gold[1]),
              rect(3.6, H - 13, 4.1, H, gold[3]), rect(11, H - 13, 11.5, H, gold[3]))
        d.body(vc.p_roundrect(6.6, H - 8.4, 9.4, H - 4.8, 0.6), gold[2])
        d.add(rect(7.7, H - 7.2, 8.3, H - 5.6, ol), S(vc.p_ellipse(7.3, H - 7.8, 0.4), gold[3]))
    elif kind == "lamp":
        pre.append(_shadow(8, H - 0.4, 3.5))
        d.body(vc.p_rect(7, H - 36, 9, H - 2), mt[1])
        d.add(rect(8.2, H - 36, 9, H - 2, mt[0]), rect(7, H - 36, 7.5, H - 2, mt[3]))
        d.body(vc.p_roundrect(5, H - 3.4, 11, H, 0.8), mt[1])
        d.add(rect(5, H - 3.4, 11, H - 2.8, mt[3]))
        d.body(vc.p_polygon([(4.4, H - 41), (11.6, H - 41), (10.4, H - 36), (5.6, H - 36)]), mt[1])
        d.body(vc.p_polygon([(5.4, H - 43), (8, H - 45), (10.6, H - 43), (11.8, H - 41), (4.2, H - 41)]), mt[0])
        if night:
            k = 1.0 - 0.35 * p.get("_dip", 0.0)
            lit += [S(vc.p_ellipse(8, H - 34, 7.8 * k, 14 * k), vc.Radial(8, H - 36, 7.8, 16, [(0, vc.with_alpha(col("o2"), 0.5 * k)),
                                                                                              (1, vc.with_alpha(col("o2"), 0))])),
                    S(vc.p_polygon([(5.6, H - 40.6), (10.4, H - 40.6), (9.8, H - 36.4), (6.2, H - 36.4)]),
                      vc.mix(col("o1"), col("n3"), k))]
        else:
            d.add(S(vc.p_polygon([(5.6, H - 40.6), (10.4, H - 40.6), (9.8, H - 36.4), (6.2, H - 36.4)]),
                    vc.Linear(5, H - 41, 10, H - 36, [(0, col("a3")), (1, col("a1"))])))
    elif kind == "traffic_light":
        on = int(p.get("on", 2))
        pre.append(_shadow(8, H - 0.4, 3))
        d.body(vc.p_rect(7, H - 30, 9, H - 2), mt[1])
        d.add(rect(8.2, H - 30, 9, H - 2, mt[0]))
        d.body(vc.p_roundrect(5.2, H - 3, 10.8, H, 0.8), mt[1])
        box = vc.p_roundrect(4, H - 46, 12, H - 29, 1.6)
        d.body(box, mt[0])
        d.add(rect(4, H - 46, 4.8, H - 29, mt[1]))
        cols_ = [col("r2"), col("o2"), col("e2")]
        for i, (cy, c) in enumerate(zip((H - 42.5, H - 37.5, H - 32.5), cols_)):
            d.add(S(vc.p_ellipse(8, cy, 2.2), ol), S(vc.p_rect(5, cy - 3, 11, cy - 2.2), mt[2]))
            if i == on:
                lit += [S(vc.p_ellipse(8, cy, 5), vc.Radial(8, cy, 5, 5, [(0, vc.with_alpha(c, 0.55)), (1, vc.with_alpha(c, 0))])),
                        S(vc.p_ellipse(8, cy, 1.8), lift(c, 0.25)), S(vc.p_ellipse(7.4, cy - 0.6, 0.6), WHITE, op=0.8)]
            else:
                d.add(S(vc.p_ellipse(8, cy, 1.8), darken(c, 0.65)))
    elif kind == "bin":
        pre.append(_shadow(8.5, H - 0.4, 5.5))
        body = vc.p_polygon([(3.6, H - 11), (12.4, H - 11), (11.6, H), (4.4, H)])
        d.body(body, mt[2])
        d.clipped(body, [rect(9.6, H - 12, 13, H, mt[1])] + [line([(x, H - 10), (x - 0.2 * (x - 8) / 4, H - 1)], mt[1], 0.5)
                                                              for x in (5.5, 8, 10.5)])
        d.body(vc.p_roundrect(2.8, H - 12.6, 13.2, H - 10.4, 0.8), mt[1])
        d.add(rect(2.8, H - 12.6, 13.2, H - 12, mt[3]), S(vc.p_roundrect(6.8, H - 13.8, 9.2, H - 12.6, 0.5), mt[0]))
    elif kind == "trash_bag":
        k = C("bag", ["ink", "m0", "m1", "m2"])
        pre.append(_shadow(8, H - 0.4, 6))
        bag = vc.p_smooth([(2.6, H - 0.8), (2.2, H - 5), (4.6, H - 9.6), (8, H - 10.6), (11.6, H - 9), (13.8, H - 4.6),
                           (13.4, H - 0.8)])
        d.body(bag, k[2])
        d.clipped(bag, [S(vc.p_ellipse(12, H - 3, 4.6, 5), k[1]), S(vc.p_ellipse(5.6, H - 7.6, 2.4, 1.2), k[3]),
                        line([(8, H - 9), (7, H - 4)], k[1], 0.5)])
        d.body(vc.p_polygon([(6.6, H - 10), (8, H - 13.5), (9.4, H - 10)]), k[2])
        d.add(S(vc.p_ellipse(8, H - 10.4, 1.2, 0.6), k[1]))
    elif kind == "hydrant":
        r_ = C("paint", ["r0", "r1", "r2", "r3"])
        pre.append(_shadow(8, H - 0.4, 4.5))
        d.body(vc.p_roundrect(4.6, H - 2.4, 11.4, H, 0.5), r_[1])
        body = vc.p_roundrect(5.4, H - 10.6, 10.6, H - 2, 1.0)
        d.body(body, r_[2])
        d.clipped(body, [rect(8.8, H - 11, 11, H, r_[1]), rect(5.4, H - 11, 6.4, H, r_[3])])
        d.body(vc.p_smooth([(5, H - 10.2), (5.6, H - 13), (8, H - 14), (10.4, H - 13), (11, H - 10.2)]), r_[2])
        d.body(vc.p_roundrect(3, H - 8.6, 13, H - 6.6, 0.6), r_[1])
        d.add(S(vc.p_ellipse(8, H - 7.6, 1.0), mt[2]), S(vc.p_ellipse(6.6, H - 12.6, 1.0, 0.6), r_[3]))
    elif kind == "bench":
        pre.append(_shadow(16, H - 0.4, 13))
        for x in (5, 27):
            d.body(vc.p_rect(x - 1, H - 6, x + 1, H), mt[0])
        d.body(vc.p_roundrect(2, H - 7.6, 30, H - 5.6, 0.6), wd[2])
        d.add(rect(2, H - 7.6, 30, H - 7, wd[3]))
        for y in (H - 14, H - 11):
            d.body(vc.p_roundrect(3, y, 29, y + 2, 0.6), wd[2])
            d.add(rect(3, y, 29, y + 0.6, wd[3]))
        for x in (5, 27):
            d.add(rect(x - 0.7, H - 14, x + 0.7, H - 7.6, mt[1]))
    elif kind == "cone":
        o = C("paint", ["r1", "o0", "o1", "n3"])
        pre.append(_shadow(8, H - 0.4, 5.5))
        d.body(vc.p_roundrect(2.4, H - 2, 13.6, H, 0.5), o[0])
        cone = vc.p_polygon([(4.4, H - 2), (7, H - 13), (9, H - 13), (11.6, H - 2)])
        d.body(cone, o[2])
        d.clipped(cone, [rect(0, H - 9.6, W, H - 7.6, o[3]), rect(0, H - 5.4, W, H - 4, o[3]),
                         S(vc.p_polygon([(8.4, H - 13), (9.6, H - 13), (12.4, H - 1), (10, H - 1)]), o[1], op=0.7)])
    elif kind == "street_sign":
        g = C("plate", ["e0", "e1", "e2", "n3"])
        pre.append(_shadow(8, H - 0.4, 3))
        d.body(vc.p_rect(7.1, H - 24, 8.9, H), mt[1])
        d.add(rect(8.2, H - 24, 8.9, H, mt[0]))
        plate = vc.p_roundrect(1, H - 29.6, 15, H - 24.2, 0.8)
        d.body(plate, g[1])
        d.clipped(plate, [rect(0, H - 30, W, H - 29, g[2]), line([(3, H - 27), (12, H - 27)], g[3], 0.7),
                          vc.Shape(vc.p_roundrect(1.8, H - 28.8, 14.2, H - 25, 0.5), stroke=g[3], width=0.35)])
        sign = vc.p_polygon([(8 + 3.2 * math.cos(math.radians(22.5 + 45 * i)), H - 17 + 3.2 * math.sin(math.radians(22.5 + 45 * i)))
                             for i in range(8)])
        d.body(sign, col("r2"))
        d.add(vc.Shape(vc.p_polygon([(8 + 2.6 * math.cos(math.radians(22.5 + 45 * i)), H - 17 + 2.6 * math.sin(math.radians(22.5 + 45 * i)))
                                     for i in range(8)]), stroke=col("n3"), width=0.4), line([(6.3, H - 17), (9.7, H - 17)], col("n3"), 0.8))
    elif kind == "pole":
        pre.append(_shadow(8, H - 0.4, 3))
        d.body(vc.p_polygon([(6.8, H), (7.2, H - 44), (8.8, H - 44), (9.2, H)]), wd[1])
        d.add(S(vc.p_polygon([(8.2, H), (8.3, H - 44), (8.8, H - 44), (9.2, H)]), wd[0]))
        for y in (H - 41, H - 35):
            d.body(vc.p_rect(1, y, 15, y + 1.6), wd[2])
            for x in (2.4, 13.6):
                d.body(vc.p_roundrect(x - 0.8, y - 1.8, x + 0.8, y, 0.4), col("n3"))
        d.add(line([(2.4, H - 42.8), (0.3, H - 40.6)], ol, 0.4), line([(13.6, H - 42.8), (15.7, H - 40.6)], ol, 0.4),
              line([(2.4, H - 36.8), (0.3, H - 34.8)], ol, 0.4), line([(13.6, H - 36.8), (15.7, H - 34.8)], ol, 0.4))
        d.body(vc.p_roundrect(9.2, H - 30, 12.4, H - 25, 0.8), mt[1])
    else:
        raise ValueError(f"unknown prop kind '{kind}'")
    nodes = pre + d.nodes() + ([vc.Group(lit, tag="lit")] if lit else [])
    m = PROP_MOTIONS.get(kind)
    if m and t and m[0] == "sway":
        off = m[1] * s1
        top = (vc.nodes_bbox(nodes) or (0, 0, W, H))[1]
        k = off / max(1.0, H - top)
        nodes = vc.transform_nodes(nodes, (1, 0, -k, 1, k * H, 0))
    elif m and t and m[0] == "swing":
        nodes = vc.transform_nodes(nodes, vc.around(W / 2, 0, vc.rotate(m[1] * s1)))
    return [vc.Group(nodes, clip=[vc.p_rect(0, 0, W, H)])]


def flame(x, y, rw, rh, lean, col):
    """A flame standing on (x, y): outer red, orange, a white-hot core; all lit, with a soft glow."""
    def tongue(w, h, dx):
        return vc.p_smooth([(x - w, y), (x - w * 0.8, y - h * 0.45), (x + lean + dx, y - h), (x + w * 0.8, y - h * 0.45),
                            (x + w, y), (x, y + w * 0.5)])
    return [S(vc.p_ellipse(x, y - rh * 0.45, rh * 1.15, rh * 0.8),
              vc.Radial(x, y - rh * 0.45, rh * 1.15, rh * 0.8, [(0, vc.with_alpha(col("o2"), 0.45)),
                                                                   (1, vc.with_alpha(col("o2"), 0))])),
            S(tongue(rw, rh, 0), col("r2")), S(tongue(rw * 0.7, rh * 0.75, -0.2), col("o1")),
            S(tongue(rw * 0.38, rh * 0.45, -0.3), col("n3"))]


def prop_motion_frames(kind, col, ol, p, night):
    """[(nodes)] frames and fps for a living prop, or (None, None) when it holds still (a lamp by day)."""
    m = PROP_MOTIONS.get(kind)
    if not m or not p.get("animate", True):
        return None, None
    motion, amp, n, fps = m
    if motion in ("sway", "swing", "flicker"):
        return [prop_nodes(kind, col, ol, p, i / n, night) for i in range(n)], fps
    if motion == "buzz":
        if not night:
            return None, None
        dips = [0, 0, 0, 1, 0, 0.6]
        return [prop_nodes(kind, col, ol, dict(p, _dip=dips[i % len(dips)]), 0, night) for i in range(n)], fps
    if motion == "signal":   # green, amber, red, held like a street: 4 + 1 + 3 seconds
        seq = [2, 2, 2, 2, 1, 0, 0, 0]
        return [prop_nodes(kind, col, ol, dict(p, on=s), 0, night) for s in seq], fps
    return None, None


# ============================================================================= item icons

ITEM_SHAPES = ("sword", "axe", "pickaxe", "shield", "helmet", "armor", "ring", "potion", "book", "chest", "gem",
               "key", "bow", "staff", "scroll", "apple", "bread", "meat")
ITEM_MATERIALS = {
    "wood": {"ramp": ["w0", "w1", "w2", "w3"], "gem": ["e1", "e3"]},
    "leather": {"ramp": ["d0", "d1", "d2", "d3"], "gem": ["r1", "r3"]},
    "bronze": {"ramp": ["w1", "o0", "o1", "d3"], "gem": ["e1", "e3"]},
    "iron": {"ramp": ["m1", "s1", "s2", "s3"], "gem": ["b1", "b3"]},
    "steel": {"ramp": ["m1", "m2", "m3", "m4"], "gem": ["a1", "a3"]},
    "gold": {"ramp": ["o0", "o1", "o2", "n3"], "gem": ["r2", "r3"]},
    "crystal": {"ramp": ["a1", "a2", "a3", "wh"], "gem": ["p2", "p3"]},
    "obsidian": {"ramp": ["ink", "p0", "p1", "p2"], "gem": ["c2", "c3"]},
    "red": {"ramp": ["r0", "r1", "r2", "r3"], "gem": ["o1", "o2"]},
    "crimson": {"ramp": ["c0", "c1", "c2", "c3"], "gem": ["o1", "o2"]},
    "blue": {"ramp": ["b0", "b1", "b2", "b3"], "gem": ["o1", "o2"]},
    "cyan": {"ramp": ["a0", "a1", "a2", "a3"], "gem": ["o1", "o2"]},
    "green": {"ramp": ["e0", "e1", "e2", "e3"], "gem": ["o1", "o2"]},
    "purple": {"ramp": ["p0", "p1", "p2", "p3"], "gem": ["o1", "o2"]},
    "yellow": {"ramp": ["o0", "o1", "o2", "n3"], "gem": ["r1", "r3"]},
    "white": {"ramp": ["n0", "n1", "n2", "n3"], "gem": ["a1", "a3"]},
    "dark": {"ramp": ["ink", "m0", "m1", "m2"], "gem": ["c2", "c3"]},
    "bread": {"ramp": ["w1", "w2", "w3", "d3"], "gem": ["o1", "o2"]},
}


def item_nodes(shape, material, col, ol, mat=None):
    """A 16 x 16 item icon: one silhouette with an outline, lit from the top-left, in the material's ramp."""
    m = mat or ITEM_MATERIALS[material]
    r = [col(c) for c in m["ramp"]]
    g = [col(c) for c in m["gem"]]
    wd = [col(c) for c in ("w0", "w1", "w2", "w3")]
    d = vi.Draw(ol)

    def gem_at(x, y, rad):
        d.body(vc.p_polygon([(x, y - rad), (x + rad, y), (x, y + rad), (x - rad, y)]), g[0])
        d.add(S(vc.p_polygon([(x, y - rad), (x - rad, y), (x, y)]), g[1]), S(vc.p_ellipse(x - rad * 0.35, y - rad * 0.35, rad * 0.25), WHITE, op=0.8))

    def along(x0, y0, x1, y1, w0, w1=None):
        w1 = w0 if w1 is None else w1
        dx, dy = x1 - x0, y1 - y0
        L = math.hypot(dx, dy) or 1
        nx, ny = -dy / L, dx / L
        return vc.p_polygon([(x0 + nx * w0, y0 + ny * w0), (x1 + nx * w1, y1 + ny * w1),
                             (x1 - nx * w1, y1 - ny * w1), (x0 - nx * w0, y0 - ny * w0)])

    if shape == "sword":
        blade = vc.p_polygon([(5.4, 9.2), (12.6, 2), (14, 2), (14, 3.4), (6.8, 10.6)])
        d.body(blade, r[2])
        d.clipped(blade, [S(vc.p_polygon([(5.4, 9.2), (12.6, 2), (14, 2), (6.1, 9.9)]), r[3]),
                          S(vc.p_polygon([(6.8, 10.6), (14, 3.4), (14, 2.7), (6.5, 10.2)]), r[1])])
        d.body(along(3.2, 7.8, 8.2, 12.8, 0.9), r[1])
        d.body(along(2.6, 13.4, 5.6, 10.4, 0.85), wd[1])
        d.add(line([(3.4, 12.2), (4.6, 11)], wd[3], 0.4))
        gem_at(2.2, 13.8, 1.3)
    elif shape == "axe":
        d.body(along(3, 14, 11, 4, 0.8), wd[2])
        d.add(line([(3.4, 13.2), (10.4, 4.6)], wd[3], 0.4))
        head = vc.p_smooth([(8.6, 3.2), (11.2, 1.2), (14.6, 3.6), (14.8, 8.4), (12.2, 7.6), (10.4, 6.4)])
        d.body(head, r[2])
        d.clipped(head, [S(vc.p_ellipse(14.4, 6, 1.5, 3), r[3]), S(vc.p_ellipse(11, 6.6, 2.4, 1.4), r[1])])
    elif shape == "pickaxe":
        d.body(along(3, 14, 10.4, 4.4, 0.8), wd[2])
        d.add(line([(3.4, 13.2), (9.8, 5)], wd[3], 0.4))
        head = vc.p_smooth([(3, 5.4), (6.6, 2.6), (10.6, 2.2), (14.2, 4.6), (13.4, 5.6), (10.4, 4.4), (6.8, 4.6), (3.6, 6.6)],
                           closed=True)
        d.body(head, r[2])
        d.clipped(head, [S(vc.p_ellipse(9, 2.6, 4, 1.2), r[3]), S(vc.p_ellipse(9, 5.2, 4, 1), r[1])])
    elif shape == "shield":
        sh = vc.p_smooth([(2.6, 2.4), (8, 1.4), (13.4, 2.4), (13.2, 8.4), (8, 14.6), (2.8, 8.4)])
        d.body(sh, r[2])
        d.clipped(sh, [S(vc.p_rect(8, 0, 16, 16), r[1]), vc.Shape(vc.p_smooth([(3.8, 3.4), (8, 2.6), (12.2, 3.4), (12, 8.2),
                                                                              (8, 13.2), (4, 8.2)]), stroke=r[3], width=0.6),
                       S(vc.p_ellipse(5.4, 4.4, 1.6, 1.0), lift(r[3], 0.4), op=0.8)])
        gem_at(8, 7.2, 2)
    elif shape == "helmet":
        dome = vc.p_smooth([(2.6, 12), (2.6, 7), (5, 3), (8, 2), (11, 3), (13.4, 7), (13.4, 12)])
        d.body(dome, r[2])
        d.clipped(dome, [S(vc.p_rect(9, 0, 16, 16), r[1]), S(vc.p_ellipse(6, 5, 2.2, 1.4), r[3]),
                         rect(3, 7.6, 13, 9.4, ol), rect(3, 10.4, 13, 12, r[1]), rect(7.4, 9.4, 8.6, 12, r[1])])
        d.body(vc.p_roundrect(1.8, 11.6, 14.2, 13.6, 0.8), r[1])
        d.add(rect(1.8, 11.6, 14.2, 12.2, r[3]))
        gem_at(8, 3.4, 1.3)
    elif shape == "armor":
        bp = vc.p_smooth([(3, 4), (6, 3.4), (8, 5), (10, 3.4), (13, 4), (12.4, 10), (11, 14), (5, 14), (3.6, 10)])
        d.body(vc.p_ellipse(3.4, 5, 2.6, 2.2), r[1])
        d.body(vc.p_ellipse(12.6, 5, 2.6, 2.2), r[1])
        d.body(bp, r[2])
        d.clipped(bp, [S(vc.p_rect(8.4, 0, 16, 16), r[1]), S(vc.p_ellipse(5.6, 7, 1.6, 2.2), r[3]),
                       line([(8, 5.4), (8, 14)], r[0], 0.4), rect(3, 10.6, 13, 11.6, r[0], op=0.6)])
        gem_at(8, 8.6, 1.2)
    elif shape == "ring":
        band = vc.p_ellipse(8, 9.6, 5, 4.4) + vc.reverse_path(vc.p_ellipse(8, 10, 2.6, 2.0))
        d.body(band, r[2])
        d.clipped(band, [S(vc.p_ellipse(9.4, 11.4, 4.6, 3.6), r[1]), S(vc.p_ellipse(5.6, 7.6, 1.4, 1.0), r[3])])
        gem_at(8, 4.6, 2.4)
    elif shape == "potion":
        glass = col("n3")
        d.body(vc.p_roundrect(6.4, 1.6, 9.6, 4, 0.6), wd[2])
        d.body(vc.p_rect(6.8, 3.6, 9.2, 6), glass)
        flask = vc.p_ellipse(8, 10.2, 5.4, 4.8)
        d.body(flask, lift(r[3], 0.5))
        d.clipped(flask, [S(vc.p_rect(0, 8.4, 16, 16), r[2]), S(vc.p_rect(0, 8.4, 16, 9.2), r[3]),
                          S(vc.p_ellipse(10.4, 12.4, 3.6, 3), r[1]), S(vc.p_ellipse(5.4, 8, 1.2, 2), WHITE, op=0.75),
                          S(vc.p_ellipse(9.4, 11, 0.6), lift(r[3], 0.6)), S(vc.p_ellipse(7, 12.6, 0.45), lift(r[3], 0.6))])
    elif shape == "book":
        cover = vc.p_polygon([(3, 3.2), (11.6, 2), (13.6, 3.6), (13.6, 14), (5, 15), (3, 13.4)])
        d.body(cover, r[2])
        d.add(S(vc.p_polygon([(11.6, 2), (13.6, 3.6), (13.6, 14), (12.2, 12.6)]), col("n3")),
              line([(12.4, 3.4), (12.4, 12.8)], col("n1"), 0.35))
        d.clipped(cover, [rect(3, 2, 4.6, 16, r[1]), rect(3, 2, 13.6, 3.4, r[3], op=0.6)])
        gem_at(8.4, 8.2, 2)
    elif shape == "chest":
        d.body(vc.p_rect(2, 7.4, 14, 14), r[2])
        lid = vc.p_smooth([(2, 7.6), (2.4, 4), (8, 2.4), (13.6, 4), (14, 7.6)])
        d.body(lid, r[2])
        d.clipped(lid, [S(vc.p_ellipse(6, 4, 3.4, 1.2), r[3]), rect(11.4, 0, 14, 8, r[1])])
        d.add(rect(2, 7.4, 14, 8.4, r[0]), rect(11.4, 8.4, 14, 14, r[1]))
        gem_at(8, 9.6, 1.8)
    elif shape == "gem":
        top = [(4, 5.4), (6.4, 2.6), (9.6, 2.6), (12, 5.4)]
        d.body(vc.p_polygon(top + [(8, 14)]), r[2])
        d.add(S(vc.p_polygon([(4, 5.4), (12, 5.4), (8, 14)]), r[1]), S(vc.p_polygon([(4, 5.4), (8, 14), (6.6, 5.4)]), r[2]),
              S(vc.p_polygon([(6.4, 2.6), (9.6, 2.6), (8.8, 5.4), (7.2, 5.4)]), r[3]),
              S(vc.p_polygon([(4, 5.4), (6.4, 2.6), (7.2, 5.4)]), lift(r[3], 0.3)), S(vc.p_ellipse(6.6, 3.8, 0.6), WHITE, op=0.9))
    elif shape == "key":
        bow_ = vc.p_ellipse(4.6, 5, 3.4) + vc.reverse_path(vc.p_ellipse(4.6, 5, 1.2))
        d.body(bow_, r[2])
        d.clipped(bow_, [S(vc.p_ellipse(6, 6.6, 3, 2.4), r[1]), S(vc.p_ellipse(3.2, 3.4, 0.9, 0.6), r[3])])
        d.body(along(6.6, 7, 13.4, 13.8, 0.8), r[2])
        d.body(vc.p_polygon([(10.6, 11), (12.6, 9), (13.6, 10), (11.6, 12)]), r[2])
        d.body(vc.p_polygon([(12.2, 12.6), (14, 10.8), (14.8, 11.6), (13, 13.4)]), r[2])
        d.add(line([(7, 6.6), (13, 12.6)], r[3], 0.35))
    elif shape == "bow":
        limb = [(5, 1.6), (10.6, 4.4), (12.6, 9), (10.6, 13.4), (5, 14.6)]
        d.add(vc.Shape(vc.p_smooth(limb, closed=False), stroke=ol, width=3.0),
              vc.Shape(vc.p_smooth(limb, closed=False), stroke=r[2], width=1.6),
              vc.Shape(vc.p_smooth(limb[:3], closed=False), stroke=r[3], width=0.5))
        d.add(line([(5, 1.6), (5, 14.6)], col("n3"), 0.45))
        d.body(along(2, 8, 13, 8, 0.45), wd[2])
        d.body(vc.p_polygon([(13, 6.6), (15.4, 8), (13, 9.4)]), col("s2"))
        d.body(vc.p_polygon([(2, 8), (0.8, 6.4), (3.6, 7.6)]), col("n3"))
    elif shape == "staff":
        d.body(along(3, 14.6, 11.6, 5, 0.9, 0.7), r[2])
        d.add(line([(3.4, 13.8), (11, 5.4)], r[3], 0.4))
        d.body(vc.p_ellipse(12.4, 3.6, 3, 3), g[0])
        d.add(S(vc.p_ellipse(12, 3.2, 1.8), g[1]), S(vc.p_ellipse(11.2, 2.6, 0.7), WHITE, op=0.9))
    elif shape == "scroll":
        paper = [col(c) for c in ("n1", "n2", "n3")]
        d.body(vc.p_rect(4, 3, 12.4, 13), paper[2])
        d.add(rect(10.6, 3, 12.4, 13, paper[1]), line([(5.6, 6), (10, 6)], paper[0], 0.5), line([(5.6, 8), (9.2, 8)], paper[0], 0.5),
              line([(5.6, 10), (10, 10)], paper[0], 0.5))
        for y in (3, 13):
            d.body(vc.p_roundrect(2.4, y - 1.4, 13.6, y + 1.4, 1.4), paper[1])
            d.add(rect(2.4, y - 1.4, 13.6, y - 0.6, paper[2]))
        d.body(vc.p_rect(7.4, 7.2, 8.6, 15), col("r2"))
    elif shape == "apple":
        a = vc.p_smooth([(8, 4.6), (11.6, 3.6), (14, 7), (12.6, 12.6), (8, 14.4), (3.4, 12.6), (2, 7), (4.4, 3.6)])
        d.body(a, r[2])
        d.clipped(a, [S(vc.p_ellipse(11, 11, 4.6, 4), r[1]), S(vc.p_ellipse(5.4, 6.6, 1.6, 2), r[3]),
                      S(vc.p_ellipse(5, 6, 0.6, 0.8), WHITE, op=0.8)])
        d.body(along(8, 4.6, 8.8, 1.4, 0.45), wd[1])
        d.body(vc.p_smooth([(8.8, 3), (11, 1.2), (13, 1.8), (11, 3.4)]), col("e2"))
    elif shape == "bread":
        loaf = vc.p_smooth([(1.6, 11), (2.4, 6.6), (6, 4.2), (10, 4.2), (13.6, 6.6), (14.4, 11), (8, 12.8)])
        d.body(loaf, r[2])
        d.clipped(loaf, [S(vc.p_ellipse(8, 12.4, 7, 2.6), r[1]), S(vc.p_ellipse(6, 5.8, 3.4, 1.4), r[3])] +
                  [line([(x, 6.6), (x + 1.8, 9.2)], r[0], 0.6) for x in (4.6, 7.4, 10.2)])
    elif shape == "meat":
        bone = col("n3")
        d.body(along(10, 10, 13.6, 13.6, 0.9), bone)
        d.body(vc.p_ellipse(14, 12.8, 1.2), bone)
        d.body(vc.p_ellipse(12.8, 14, 1.2), bone)
        meat = vc.p_smooth([(2, 6), (4.6, 2.4), (9, 2.2), (11.6, 5.6), (11, 10), (7, 11.4), (3, 10)])
        d.body(meat, r[2])
        d.clipped(meat, [S(vc.p_ellipse(9, 9.4, 4, 3), r[1]), S(vc.p_ellipse(5, 4.6, 2.2, 1.2), r[3]),
                         line([(4, 7), (7, 5)], r[1], 0.5)])
    else:
        raise ValueError(f"unknown item shape '{shape}'")
    return [vc.Group(d.nodes(), clip=[vc.p_rect(0, 0, T, T)])]


def coin_frames(n, col, ramp=("o0", "o1", "o2", "n3"), ol=None):
    """Spinning coin: the face narrows to its edge and opens again, with a glint on the turn."""
    r = [col(c) for c in ramp]
    ol = ol or col("ink")
    out = []
    for i in range(n):
        a = 2 * math.pi * i / n
        w = max(0.9, 5.4 * abs(math.cos(a)))
        d = vi.Draw(ol)
        if w > 1.2:
            d.body(vc.p_ellipse(8, 8, w, 5.6), r[1])
            d.add(S(vc.p_ellipse(8 - 0.25 * w / 5.4, 8, w * 0.86, 4.9), r[2]),
                  S(vc.p_ellipse(8 - 0.25 * w / 5.4, 8, w * 0.55, 3.2), r[1], op=0.6),
                  S(vc.p_rect(8 - w * 0.12, 5.6, 8 + w * 0.12, 10.4), r[3], op=0.8))
            if math.cos(a) > 0:
                d.add(S(vc.p_ellipse(8 - w * 0.45, 5.6, w * 0.2, 1.0), WHITE, op=0.8))
        else:
            d.body(vc.p_roundrect(7.4, 2.4, 8.6, 13.6, 0.6), r[1])
            d.add(rect(7.4, 2.4, 8.0, 13.6, r[3]))
        out.append(d.nodes())
    return out


def gem_frames(n, col, ramp=("a0", "a1", "a2", "a3"), ol=None):
    """A gem that bobs and catches the light: a glint sweeps across and a star sparkles."""
    r = [col(c) for c in ramp]
    ol = ol or col("ink")
    out = []
    for i in range(n):
        u = i / n
        dy = 0.8 * math.sin(2 * math.pi * u)
        d = vi.Draw(ol)
        body = vc.p_polygon([(4, 6.4 + dy), (6.4, 3.6 + dy), (9.6, 3.6 + dy), (12, 6.4 + dy), (8, 13.4 + dy)])
        d.body(body, r[2])
        d.clipped(body, [S(vc.p_polygon([(4, 6.4 + dy), (12, 6.4 + dy), (8, 13.4 + dy)]), r[1]),
                         S(vc.p_polygon([(6.4, 3.6 + dy), (9.6, 3.6 + dy), (8.8, 6.4 + dy), (7.2, 6.4 + dy)]), r[3]),
                         S(vc.p_rect(2 + 14 * u, 0, 3.4 + 14 * u, 16), WHITE, op=0.5)])
        if i in (1, 2):
            k = 1.6 if i == 1 else 2.4
            d.add(S(vc.p_star(11.6, 3.4 + dy, k, k * 0.3, 4, 0), WHITE))
        out.append(d.nodes())
    return out


# ============================================================================= spec

SCENERY_KEYS = ("export_scales", "tile", "outline", "side", "topdown", "sky", "skyline", "foreground", "facades",
                "props", "items", "pickups", "night", "demo", "columns", "animate")
NIGHT_DEFAULT = {"darken": 0.42, "tint": "b0", "amount": 0.45}


def _theme(table, name, val, where, err):
    if isinstance(val, dict):
        base = val.get("base", name if name in table else None)
        if base is not None and base not in table:
            raise err(f"{where}: unknown base theme '{base}' ({', '.join(table)})")
        th = dict(table.get(base, {}), **{k: v for k, v in val.items() if k != "base"})
        if "body" not in th:
            raise err(f"{where}: a new theme needs 'body' (4 colours dark -> light) or a 'base' theme")
    elif name in table:
        th = dict(table[name])
    else:
        raise err(f"{where}: unknown theme '{name}' ({', '.join(table)}); or give an object with 'base'")
    return th


def themes_of(block, table, where, err=ValueError):
    """`themes` as a list of names (or one-key objects), or an object of name -> overrides."""
    t = block.get("themes", [])
    if isinstance(t, list):
        out = []
        for n in t:
            if isinstance(n, dict):
                out += [(k, _theme(table, k, v or {}, f"{where}.themes.{k}", err)) for k, v in n.items()]
            else:
                out.append((n, _theme(table, n, None, f"{where}.themes", err)))
        return out
    if isinstance(t, dict):
        return [(n, _theme(table, n, v or {}, f"{where}.themes.{n}", err)) for n, v in t.items()]
    raise err(f"{where}.themes: a list of names or an object of name -> overrides")


def bg_versions(side):
    b = side.get("background")
    if not b:
        return []
    if b is True:
        return [{"name": "bg", "darken": 0.45, "tint": None, "amount": 0.35}]
    if isinstance(b, dict):
        b = [b]
    return [{"name": v.get("name", "bg" if i == 0 else f"bg{i + 1}"), "darken": float(v.get("darken", 0.45)),
             "tint": v.get("tint"), "amount": float(v.get("amount", 0.35))} for i, v in enumerate(b)]


def _facades(sc):
    f = sc.get("facades") or []
    return list(f.items()) if isinstance(f, dict) else [(m, {}) for m in f]


def _props(sc):
    out = []
    for p in sc.get("props") or []:
        pd = {"kind": p} if isinstance(p, str) else dict(p)
        pd.setdefault("id", pd.get("kind"))
        out.append(pd)
    return out


def validate_scenery(spec, H=None):
    """Raise SpecError with a readable message for a bad `scenery` block."""
    H = H or VF.HELPERS
    err = H.SpecError
    sc = spec["scenery"]
    if not isinstance(sc, dict):
        raise err("'scenery' must be an object")
    for k in sc:
        if k not in SCENERY_KEYS:
            raise err(f"scenery: unknown key '{k}' ({', '.join(SCENERY_KEYS)})")
    scales = sc.get("export_scales", [1, 2, 3])
    if not isinstance(scales, list) or not scales or any(not isinstance(s, int) or not 1 <= s <= 8 for s in scales):
        raise err("scenery.export_scales: whole numbers 1..8, e.g. [1, 2, 3] for 16/32/48 px tiles")
    if sc.get("tile", 16) != 16:
        raise err("scenery.tile: the design tile is 16 units; use export_scales for 32 / 48 px")
    if not any(sc.get(k) for k in ("side", "topdown", "sky", "skyline", "foreground", "facades", "props", "items",
                                   "pickups")):
        raise err("scenery: give at least one of side, topdown, sky, skyline, foreground, facades, props, items "
                  "or pickups")
    colours = []
    if sc.get("side"):
        s = sc["side"]
        if not isinstance(s, dict):
            raise err("scenery.side: an object with 'themes'")
        ths = themes_of(s, SIDE_THEMES, "scenery.side", err)
        if not ths:
            raise err("scenery.side.themes: name at least one theme")
        for n, th in ths:
            colours += list(th.get("cap") or []) + list(th["body"]) + list(th.get("deco") or []) + \
                list(th.get("glow") or [])
            if th.get("pattern", "dirt") not in PATTERNS:
                raise err(f"scenery.side.themes.{n}.pattern: one of {', '.join(PATTERNS)}")
            if th.get("cap") and th.get("edge", "grass") not in EDGES:
                raise err(f"scenery.side.themes.{n}.edge: one of {', '.join(EDGES)}")
            for key in ("cap", "body"):
                if th.get(key) is not None and len(th[key]) != 4:
                    raise err(f"scenery.side.themes.{n}.{key}: 4 colours dark -> light")
        for v in bg_versions(s):
            if v["tint"]:
                colours.append(v["tint"])
            if not 0 <= v["darken"] <= 0.9:
                raise err("scenery.side.background.darken: 0 .. 0.9")
        if s.get("far_tint"):
            colours.append(s["far_tint"])
    if sc.get("topdown"):
        t = sc["topdown"]
        ths = themes_of(t, TOP_THEMES, "scenery.topdown", err)
        if not ths:
            raise err("scenery.topdown.themes: name at least one theme")
        for n, th in ths:
            colours += list(th["body"]) + list(th.get("top") or [])
            if th.get("edge", "path") not in ("path", "water", "cliff"):
                raise err(f"scenery.topdown.themes.{n}.edge: path, water or cliff")
            if th.get("edge") == "cliff" and not th.get("top"):
                raise err(f"scenery.topdown.themes.{n}: a cliff needs 'top' (4 colours for the grass on top)")
            if th.get("pattern", "dirt") not in PATTERNS:
                raise err(f"scenery.topdown.themes.{n}.pattern: one of {', '.join(PATTERNS)}")
        ground = t.get("ground", GROUND)
        if len(ground) != 4:
            raise err("scenery.topdown.ground: 4 colours dark -> light")
        colours += ground
    if sc.get("sky"):
        k = sc["sky"]
        if len(k.get("ramp", [])) < 2:
            raise err("scenery.sky.ramp: at least 2 colours, top -> bottom")
        if k.get("night_ramp") is not None and len(k["night_ramp"]) < 2:
            raise err("scenery.sky.night_ramp: at least 2 colours, top -> bottom")
        colours += k["ramp"] + list(k.get("night_ramp") or [])
    if sc.get("skyline"):
        k = sc["skyline"]
        if not 1 <= int(k.get("layers", 3)) <= 5:
            raise err("scenery.skyline.layers: 1..5")
        if not 32 <= int(k.get("width", 256)) <= 1024 or not 32 <= int(k.get("height", 96)) <= 512:
            raise err("scenery.skyline: width 32..1024 and height 32..512")
        colours += list(k.get("ramp", ["p0", "p1", "p2"])) + [k.get("windows", "o1"), k.get("tint", "p2")]
    if sc.get("foreground"):
        colours.append(sc["foreground"].get("color", "ink"))
    for m, over in _facades(sc):
        if m not in FACADES and not (isinstance(over, dict) and over.get("wall") and over.get("trim")):
            raise err(f"scenery.facades: unknown material '{m}' ({', '.join(FACADES)}), or give "
                      "{\"wall\": [...], \"trim\": [...]}")
        if isinstance(over, dict):
            colours += list(over.get("wall") or []) + list(over.get("trim") or [])
            if over.get("pattern") and over["pattern"] not in PATTERNS:
                raise err(f"scenery.facades.{m}.pattern: one of {', '.join(PATTERNS)}")
    ids = set()
    for pd in _props(sc):
        if pd.get("kind") not in SIDE_PROPS:
            raise err(f"scenery.props: unknown kind '{pd.get('kind')}' ({', '.join(sorted(SIDE_PROPS))})")
        if pd["id"] in ids:
            raise err(f"scenery.props: '{pd['id']}' is listed twice; give the second one an 'id'")
        ids.add(pd["id"])
        for k, v in pd.items():
            if k in ("wood", "leaves", "stone", "metal", "cap", "trim", "bag", "paint", "plate", "colors"):
                colours += list(v)
            elif k in ("fruit", "berries"):
                colours.append(v)
    if sc.get("items"):
        if not isinstance(sc["items"], dict):
            raise err("scenery.items: an object of shape -> [materials], e.g. {\"sword\": [\"iron\", \"gold\"]}")
        for shape, mats in sc["items"].items():
            if shape not in ITEM_SHAPES:
                raise err(f"scenery.items: unknown shape '{shape}' ({', '.join(ITEM_SHAPES)})")
            for m in mats:
                if m not in ITEM_MATERIALS:
                    raise err(f"scenery.items.{shape}: unknown material '{m}' ({', '.join(ITEM_MATERIALS)})")
    for p in sc.get("pickups") or []:
        if p not in ("coin", "gem"):
            raise err("scenery.pickups: coin and / or gem")
    n = sc.get("night")
    if n:
        nd = dict(NIGHT_DEFAULT, **(n if isinstance(n, dict) else {}))
        if not 0 <= float(nd["darken"]) <= 0.9:
            raise err("scenery.night.darken: 0 .. 0.9")
        colours.append(nd["tint"])
    colours.append(sc.get("outline", "m0"))
    pal = H.build_palette(spec.get("palette"))
    for c in colours:
        try:
            H.color(pal, c)
        except H.SpecError as e:
            raise err(f"scenery: {e}")
    return sc


# ============================================================================= build (vectors)

class Piece:
    """A sprite: one or more frames of vector nodes in a w x h box (design units)."""
    __slots__ = ("name", "frames", "w", "h", "group", "info", "fps")

    def __init__(self, name, frames, w, h, group, info, fps=None):
        self.name, self.frames, self.w, self.h, self.group, self.info, self.fps = name, frames, w, h, group, info, fps


class TileSet:
    """A 47-tile blob set: the A2 source (2T x 3T) and, for top-down sets, the ground under every tile."""
    __slots__ = ("name", "src", "under", "extra")

    def __init__(self, name, src, under, extra):
        self.name, self.src, self.under, self.extra = name, src, under, extra

    def tile_nodes(self, mask):
        import vfenv
        return list(self.under or []) + vfenv.compose_tile_nodes(self.src, T, mask)


class Build:
    def __init__(self):
        self.tilesets = []     # TileSet
        self.pieces = []       # Piece (atlas)
        self.items = []        # (name, nodes, shape, material)
        self.sheets = []       # (name, {anim: [frames]}, {anim: meta}, meta_extra, w, h)
        self.images = []       # (name, nodes, w, h)


def build_scenery(spec, H, night=False):
    sc = spec["scenery"]
    err = H.SpecError
    pal = H.build_palette(spec.get("palette"))
    col = lambda c: H.color(pal, c)  # noqa: E731
    ol = col(sc.get("outline", "m0"))
    nd = dict(NIGHT_DEFAULT, **(sc["night"] if isinstance(sc.get("night"), dict) else {}))
    ntint = col(nd["tint"])
    animate = sc.get("animate", True)

    def nite(nodes, k=1.0):
        return night_nodes(nodes, float(nd["darken"]) * k, ntint, float(nd["amount"]) * k) if night else nodes

    B = Build()
    if sc.get("side"):
        s = sc["side"]
        rounds = [("", 0)] + ([("_curves", 4)] if s.get("curves") else [])
        for name, th in themes_of(s, SIDE_THEMES, "scenery.side", err):
            for sfx, rr in rounds:
                src = nite(side_source(th, col, ol, rr))
                B.tilesets.append(TileSet(f"side_{name}{sfx}", src, None,
                                          {"view": "side", "theme": name, "curves": bool(rr)}))
                for v in bg_versions(s):
                    tint = col(v["tint"]) if v["tint"] else None
                    bsrc = vc.recolor_nodes(src, lambda c, v=v, tint=tint: depth_color(c, v["darken"], tint, v["amount"]))
                    B.tilesets.append(TileSet(f"side_{name}{sfx}_{v['name']}", bsrc, None,
                                              {"view": "side", "theme": name, "curves": bool(rr), "layer": "background",
                                               "background": {"depth": 0.3, "role": "layer"}}))
            if s.get("platforms", True):
                for w in ("left", "mid", "right", "single"):
                    B.pieces.append(Piece(f"platform_{name}_{w}", [nite(platform_nodes(w, th, col, ol))], T, T,
                                          "platforms", {"set": name, "part": w}))
                for w in ("top", "mid", "bottom"):
                    B.pieces.append(Piece(f"pillar_{name}_{w}", [nite(pillar_nodes(w, th, col, ol))], T, T,
                                          "platforms", {"set": name, "part": f"pillar_{w}"}))
            if s.get("far", True):
                ft = nite(far_tile(2 * T, th, col, float(s.get("far_darken", 0.55)), s.get("far_tint"),
                                   int(th.get("seed", 1))))
                B.sheets.append((f"far_{name}", {"layer": [ft]}, {"layer": {"frames": 1, "fps": 1, "loop": False}},
                                 {"background": {"depth": 0.8, "role": "layer", "seamless": True},
                                  "scenery": {"part": "far_tile", "theme": name}}, 2 * T, 2 * T))
        if s.get("platforms", True):
            B.pieces.append(Piece("bridge", [nite(bridge_nodes(col, ol))], T, T, "platforms",
                                  {"set": "bridge", "part": "bridge"}))
    if sc.get("topdown"):
        t = sc["topdown"]
        ground = [col(c) for c in t.get("ground", GROUND)]
        gnodes = nite(ground_tile(ground))
        B.pieces.append(Piece("ground_grass", [gnodes], T, T, "ground", {"set": "grass", "part": "ground"}))
        rounds = [("", 0)] + ([("_curves", 4)] if t.get("curves") else [])
        for name, th in themes_of(t, TOP_THEMES, "scenery.topdown", err):
            for sfx, rr in rounds:
                B.tilesets.append(TileSet(f"top_{name}{sfx}", nite(top_source(th, col, ol, ground, rr)), gnodes,
                                          {"view": "top", "theme": name, "curves": bool(rr), "over": "ground_grass"}))
    sky_ramp = None
    if sc.get("sky"):
        k = sc["sky"]
        own = night and k.get("night_ramp")
        sky_ramp = [col(c) for c in (k["night_ramp"] if own else k["ramp"])]
        if night and not own:
            sky_ramp = [night_nodes([S(vc.p_rect(0, 0, 1, 1), c)], nd["darken"], ntint, nd["amount"])[0].fill
                        for c in sky_ramp]
        sh, sw = int(k.get("height", 128)), int(k.get("width", 16))
        B.sheets.append(("sky", {"layer": [sky_nodes(sky_ramp, sh, sw)]},
                         {"layer": {"frames": 1, "fps": 1, "loop": False}},
                         {"background": {"depth": 1.0, "role": "sky", "seamless": True}, "scenery": {"part": "sky"}},
                         sw, sh))
    if sc.get("skyline"):
        k = sc["skyline"]
        n = int(k.get("layers", 3))
        w, h = int(k.get("width", 256)), int(k.get("height", 96))
        ramp = [col(c) for c in k.get("ramp", ["p0", "p1", "p2"])]
        tint = col(k.get("tint", "p2"))
        win, litc = col(k.get("windows", "o1")), col("o2")
        layer_nodes = []
        for i in range(n):
            depth = 0.9 - 0.5 * i / max(1, n - 1) if n > 1 else 0.6
            near = 1 - (depth - 0.4) / 0.5
            body = [vc.mix(c, tint, 0.55 * (1 - near)) for c in (ramp[0], ramp[1], ramp[min(2, len(ramp) - 1)])]
            seed = int(k.get("seed", 3)) + i * 17
            living = bool(night and animate and near > 0.3)
            nfr = 4 if living else 1
            frames, bpieces = skyline_layer(w, h, near, seed, body,
                                            (litc if night else vc.mix(win, body[1], 0.5)) if near > 0.3 else None,
                                            litc if night and near > 0.3 else None, nfr)
            frames = [nite(f, 0.6) for f in frames]
            layer_nodes.append(frames)
            B.sheets.append((f"skyline{i + 1}", {"layer": frames}, {"layer": {"frames": nfr, "fps": 2, "loop": nfr > 1}},
                             {"background": {"depth": round(depth, 2), "role": "layer", "seamless": True},
                              "scenery": {"part": "skyline", "layer": i + 1, "pieces": len(bpieces)}}, w, h))
            for j, (bn, bw, bh) in enumerate(bpieces):           # each building as its own piece
                pw, ph = math.ceil(bw / T) * T, math.ceil(bh / T) * T
                nodes = vc.transform_nodes(bn, vc.translate((pw - bw) / 2, ph - bh))
                B.pieces.append(Piece(f"skyline{i + 1}_building{j + 1}", [nite(nodes, 0.6)], pw, ph, "skyline",
                                      {"set": f"skyline{i + 1}", "part": "building", "depth": round(depth, 2)}))
        comp = []
        if sky_ramp:
            comp += sky_nodes(sky_ramp, h, w)
        for fr in layer_nodes:
            comp += fr[0]
        B.images.append(("skyline_composite", comp, w, h))
    if sc.get("foreground"):
        fg = sc["foreground"]
        w, h = int(fg.get("width", 256)), int(fg.get("height", 48))
        B.sheets.append(("foreground", {"layer": [foreground_nodes(w, h, col(fg.get("color", "ink")))]},
                         {"layer": {"frames": 1, "fps": 1, "loop": False}},
                         {"background": {"depth": -0.4, "role": "foreground", "seamless": True},
                          "scenery": {"part": "foreground"}}, w, h))
    for m, over in _facades(sc):
        for piece in FACADE_PIECES:
            B.pieces.append(Piece(f"facade_{m}_{piece}", [nite(facade_nodes(m, piece, col, ol, night, over or None))],
                                  T, T, "facades", {"set": m, "part": piece}))
    for pd in _props(sc):
        kind, pid = pd["kind"], pd["id"]
        w, h, set_ = SIDE_PROPS[kind]
        place = "ceiling" if set_ == "hanging" else "ground"
        info = {"set": set_, "kind": kind, "place": place}
        frames, fps = prop_motion_frames(kind, col, ol, pd, night) if animate else (None, None)
        if frames:
            frames = [nite(f) for f in frames]
            info["motion"] = PROP_MOTIONS[kind][0]
            B.pieces.append(Piece(f"prop_{pid}", frames, w * T, h * T, "props", info, fps))
            B.sheets.append((f"prop_{pid}", {info["motion"]: frames},
                             {info["motion"]: {"frames": len(frames), "fps": fps, "loop": True}},
                             {"scenery": {"part": "prop", "kind": kind, "motion": info["motion"]},
                              "unity": {"pivot": _pivot("props", info)}}, w * T, h * T))
        else:
            B.pieces.append(Piece(f"prop_{pid}", [nite(prop_nodes(kind, col, ol, pd, 0.0, night))], w * T, h * T,
                                  "props", info))
    for shape, mats in (sc.get("items") or {}).items():
        for m in mats:
            B.items.append((f"{shape}_{m}", nite(item_nodes(shape, m, col, ol)), shape, m))
    if sc.get("pickups"):
        rendered, anims = {}, {}
        for p in sc["pickups"]:
            fr = coin_frames(8, col, ol=ol) if p == "coin" else gem_frames(8, col, ol=ol)
            rendered[p] = [nite(x) for x in fr]
            anims[p] = {"frames": 8, "fps": 10, "loop": True}
        B.sheets.append(("pickups", rendered, anims, {"scenery": {"part": "pickups"}}, T, T))
    return B


def _pivot(group, info):
    if group == "props":
        return [0.5, 1.0] if info.get("place") == "ceiling" else [0.5, 0.0]
    return [0.5, 0.5]


# ============================================================================= demo scenes

SIDE_DEMO = [
    "....................",
    "....................",
    "....................",
    "............LMR.....",
    "....................",
    "......##............",
    "......##.......###..",
    "###...##..===.#####.",
    "####..##......######",
    "####################",
]
TOP_DEMO = [
    "..............",
    ".AAAA....WWW..",
    ".AAAAA..WWWWW.",
    ".AA.AA..WWWWW.",
    ".AAAAA...WWW..",
    "..AAA.........",
    "......PPPPP...",
    "......PPPPP...",
    "..............",
]


def _blob_at(grid, x, y, ch, floor=True):
    import vfenv
    gh, gw = len(grid), len(grid[0])
    cell = lambda X, Y: grid[Y][X] if 0 <= X < gw and 0 <= Y < gh else (ch if floor and Y >= gh else ".")  # noqa
    m = 0
    for _, bit, (dx, dy) in vfenv.BLOB_DIRS:
        if cell(x + dx, y - dy) == ch:
            m |= bit
    return vfenv.reduce_mask(m)


class Placed:
    """One thing in a demo: a tile of a set (by mask), a piece (maybe animated) or plain nodes, at (x, y)."""
    __slots__ = ("key", "x", "y", "w", "h", "frames", "fps", "tileset", "mask", "wrap")

    def __init__(self, key, x, y, w, h, frames=None, fps=None, tileset=None, mask=None):
        self.key, self.x, self.y, self.w, self.h = key, x, y, w, h
        self.frames, self.fps, self.tileset, self.mask = frames, fps, tileset, mask

    def frame_index(self, t):
        if t is None or not self.frames or len(self.frames) < 2:
            return 0
        return int(t * (self.fps or 4)) % len(self.frames)

    def nodes(self, fi=0):
        return self.tileset.tile_nodes(self.mask) if self.tileset is not None else self.frames[fi]


def side_demo(B, theme):
    """A small platformer scene: sky, skyline (or far layer), a background hill, the first theme's blocks,
    platforms, a bridge and the ground props, as placements in design units."""
    gh, gw = len(SIDE_DEMO), len(SIDE_DEMO[0])
    W, Hh = gw * T, gh * T
    out = []
    sheets = {s[0]: s for s in B.sheets}
    if "sky" in sheets:
        sk = sheets["sky"]
        ramp_nodes = sk[1]["layer"][0]
        stretched = vc.transform_nodes(ramp_nodes, (W / sk[4], 0, 0, Hh / sk[5], 0, 0))
        out.append(Placed("sky", 0, 0, W, Hh, [stretched]))
    layers = [s for n, s in sheets.items() if n.startswith("skyline")][:2]
    for li in layers:
        lw, lh = li[4], li[5]
        for x in range(0, W, lw):
            out.append(Placed(li[0], x, Hh - lh - T, lw, lh, li[1]["layer"], 2))
    far = sheets.get(f"far_{theme}")
    if far is not None and "sky" not in sheets and not layers:
        for y in range(0, Hh, far[5]):
            for x in range(0, W, far[4]):
                out.append(Placed(far[0], x, y, far[4], far[5], far[1]["layer"]))
    sets = {t.name: t for t in B.tilesets}
    bg = next((t for t in B.tilesets if t.extra.get("theme") == theme and t.extra.get("layer") == "background"), None)
    fg = sets.get(f"side_{theme}_curves") or sets.get(f"side_{theme}")
    if bg:
        hill = ["...####...", "..######..", ".########."]
        grid = [r.ljust(gw, ".") for r in hill]
        for yy, row in enumerate(hill):
            for xx, ch in enumerate(row):
                if ch == "#":
                    m = _blob_at(grid, xx, yy, "#")
                    out.append(Placed(f"{bg.name}_m{m}", (xx + 4) * T, (gh - 4 + yy) * T, T, T, tileset=bg, mask=m))
    pieces = {p.name: p for p in B.pieces}
    for y in range(gh):
        for x in range(gw):
            ch = SIDE_DEMO[y][x]
            if ch == "#" and fg:
                m = _blob_at(SIDE_DEMO, x, y, "#")
                out.append(Placed(f"{fg.name}_m{m}", x * T, y * T, T, T, tileset=fg, mask=m))
            elif ch in "LMR" and f"platform_{theme}_left" in pieces:
                p = pieces[f"platform_{theme}_" + {"L": "left", "M": "mid", "R": "right"}[ch]]
                out.append(Placed(p.name, x * T, y * T, T, T, p.frames))
            elif ch == "=" and "bridge" in pieces:
                p = pieces["bridge"]
                out.append(Placed(p.name, x * T, y * T - T // 2, T, T, p.frames))
    spots = [(1, 7), (3, 8), (15, 6), (17, 6), (19, 6), (13, 3), (7, 5)]
    props = [p for p in B.pieces if p.group == "props" and p.info["place"] == "ground"]
    for (sx, sy), p in zip(spots, props):
        if sx * T + p.w <= W:
            out.append(Placed(p.name, sx * T, sy * T - p.h, p.w, p.h, p.frames, p.fps))
    hang = [p for p in B.pieces if p.group == "props" and p.info["place"] == "ceiling"][:2]
    for x, p in zip((12, 14), hang):                     # hanging props under the floating platform
        out.append(Placed(p.name, x * T, 4 * T, p.w, p.h, p.frames, p.fps))
    return out, W, Hh


def top_demo(B):
    sets = [t for t in B.tilesets if t.extra.get("view") == "top"]
    if not sets:
        return None
    straight = [s for s in sets if not s.name.endswith("_curves")] or sets
    curves = [s for s in sets if s.name.endswith("_curves")]
    water = next((s for s in curves + straight if s.extra["theme"] == "water"), None)
    pick = {"A": straight[0], "W": water or (curves or straight)[min(1, len(curves or straight) - 1)],
            "P": straight[min(2, len(straight) - 1)]}
    ground = next(p for p in B.pieces if p.name == "ground_grass")
    gh, gw = len(TOP_DEMO), len(TOP_DEMO[0])
    out = []
    for y in range(gh):
        for x in range(gw):
            ch = TOP_DEMO[y][x]
            if ch in pick:
                m = _blob_at(["".join(c if c == ch else "." for c in r) for r in TOP_DEMO], x, y, ch, False)
                ts = pick[ch]
                out.append(Placed(f"{ts.name}_m{m}", x * T, y * T, T, T, tileset=ts, mask=m))
            else:
                out.append(Placed("ground_grass", x * T, y * T, T, T, ground.frames))
    return out, gw * T, gh * T


class Rasters:
    """Rasters at k px per design unit, cached: tiles are composed from one raster of their set's source."""

    def __init__(self):
        self.src, self.cache = {}, {}

    def tile(self, ts, mask, k):
        import vfenv
        key = ("tile", ts.name, mask, k)
        if key not in self.cache:
            sk = (ts.name, k)
            if sk not in self.src:
                self.src[sk] = vc.rasterize(ts.src, 2 * T, 3 * T, 2 * T * k, 3 * T * k)
                if ts.under is not None:
                    self.src[(ts.name, "under", k)] = vc.rasterize(ts.under, T, T, T * k, T * k)
            img = vfenv.compose_tile_raster(self.src[sk], T * k, mask)
            if ts.under is not None:
                base = self.src[(ts.name, "under", k)].copy()
                base.alpha_composite(img)
                img = base
            self.cache[key] = img
        return self.cache[key]

    def nodes(self, key, nodes, w, h, k):
        ck = (key, k)
        if ck not in self.cache:
            self.cache[ck] = vc.rasterize(nodes, w, h, int(round(w * k)), int(round(h * k)))
        return self.cache[ck]

    def placed(self, p, k, fi=0):
        if p.tileset is not None:
            return self.tile(p.tileset, p.mask, k)
        return self.nodes((p.key, fi, p.w, p.h), p.frames[fi], p.w, p.h, k)


def demo_raster(placed, W, Hh, k, R, t=None):
    img = Image.new("RGBA", (W * k, Hh * k), (0, 0, 0, 0))
    for p in placed:
        img.alpha_composite(R.placed(p, k, p.frame_index(t)), (int(round(p.x * k)), int(round(p.y * k))))
    return img


def demo_svg(placed, W, Hh, scale, title, nd=1, fps=8):
    """The demo as one small SVG: every tile source and piece drawn once in <defs> and placed with <use>;
    living pieces play their frames (SMIL), so it moves in a browser."""
    sw = vc.SvgWriter()
    defs, seen, body = [], set(), []
    clips = "".join(f'<clipPath id="q{i}"><rect x="{qx * 8}" y="{qy * 8}" width="8" height="8"/></clipPath>'
                    for i, (qx, qy) in enumerate(((0, 0), (1, 0), (0, 1), (1, 1))))
    import vfenv
    total = int(round(1000 / fps)) * nd
    ids = {}
    for p in placed:
        if p.tileset is not None:
            sid = f"s_{p.tileset.name}"
            if sid not in seen:
                seen.add(sid)
                defs.append(f'<g id="{sid}">' + "".join(sw.node(n) for n in p.tileset.src) + "</g>")
                if p.tileset.under is not None:
                    defs.append(f'<g id="{sid}_u">' + "".join(sw.node(n) for n in p.tileset.under) + "</g>")
            tid = f"t_{p.tileset.name}_m{p.mask}"
            if tid not in seen:
                seen.add(tid)
                parts = [f'<use href="#{sid}_u" xlink:href="#{sid}_u"/>'] if p.tileset.under is not None else []
                for (px, py), (qx, qy) in vfenv.quad_sources(p.mask):
                    qi = py * 2 + px
                    dx, dy = px * 8 - qx * 8, py * 8 - qy * 8
                    parts.append(f'<g clip-path="url(#q{qi})"><use href="#{sid}" xlink:href="#{sid}" '
                                 f'x="{vc.fmt(dx)}" y="{vc.fmt(dy)}"/></g>')
                defs.append(f'<g id="{tid}">' + "".join(parts) + "</g>")
            body.append(f'<use href="#{tid}" xlink:href="#{tid}" x="{vc.fmt(p.x)}" y="{vc.fmt(p.y)}"/>')
            continue
        n = len(p.frames)
        pid = ids.setdefault((p.key, p.w, p.h), f"p{len(ids)}")
        if pid not in seen:
            seen.add(pid)
            if n == 1 or nd == 1:
                inner = "".join(sw.node(x) for x in p.frames[0])
            else:
                inner = ""
                steps = max(1, int(round(nd * (p.fps or 4) / fps)))   # frames of this piece over the loop
                for i in range(steps):
                    fr = "".join(sw.node(x) for x in p.frames[i % n])
                    a0, a1 = i / steps, (i + 1) / steps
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
            defs.append(f'<g id="{pid}">{inner}</g>')
        body.append(f'<use href="#{pid}" xlink:href="#{pid}" x="{vc.fmt(p.x)}" y="{vc.fmt(p.y)}"/>')
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" version="1.1" '
            f'viewBox="0 0 {vc.fmt(W)} {vc.fmt(Hh)}" width="{vc.fmt(W * scale)}" height="{vc.fmt(Hh * scale)}">')
    return (head + f"<title>{title}</title><defs>{clips}" + "".join(sw.defs) + "".join(defs) + "</defs>" +
            "".join(body) + "</svg>\n")


def tileset_svg(ts, scale, title):
    """All 47 tiles of a set in one SVG (8 per row): the source once in <defs>, each quadrant a clipped <use>."""
    import vfenv
    sw = vc.SvgWriter()
    masks = vfenv.BLOB_MASKS
    cols, rows = 8, math.ceil(len(masks) / 8)
    src = "".join(sw.node(n) for n in ts.src)
    under = "".join(sw.node(n) for n in ts.under) if ts.under is not None else None
    clips = "".join(f'<clipPath id="q{i}"><rect x="{qx * 8}" y="{qy * 8}" width="8" height="8"/></clipPath>'
                    for i, (qx, qy) in enumerate(((0, 0), (1, 0), (0, 1), (1, 1))))
    body = []
    for j, m in enumerate(masks):
        x, y = (j % cols) * T, (j // cols) * T
        parts = ['<use href="#u" xlink:href="#u"/>'] if under is not None else []
        for (px, py), (qx, qy) in vfenv.quad_sources(m):
            parts.append(f'<g clip-path="url(#q{py * 2 + px})"><use href="#src" xlink:href="#src" '
                         f'x="{vc.fmt(px * 8 - qx * 8)}" y="{vc.fmt(py * 8 - qy * 8)}"/></g>')
        body.append(f'<g id="tile_{j:02d}_m{m}" transform="translate({x} {y})">' + "".join(parts) + "</g>")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" version="1.1" '
            f'viewBox="0 0 {cols * T} {rows * T}" width="{cols * T * scale}" height="{rows * T * scale}">'
            f"<title>{title}</title><defs>{clips}" + "".join(sw.defs) + f'<g id="src">{src}</g>' +
            (f'<g id="u">{under}</g>' if under is not None else "") + "</defs>" + "".join(body) + "</svg>\n")


# ============================================================================= render

def _gif(path, frames, ms):
    rgb = []
    for im in frames:
        bg = Image.new("RGBA", im.size, (40, 40, 48, 255))
        bg.alpha_composite(im)
        rgb.append(bg.convert("RGB").quantize(colors=255, method=Image.Quantize.MEDIANCUT))
    rgb[0].save(path, save_all=True, append_images=rgb[1:], duration=ms, loop=0, disposal=2)


def lint_scenery(B, R):
    import vfenv
    warns = []
    full = max(vfenv.BLOB_MASKS)
    for ts in B.tilesets:
        # the full tile must join itself: the step across its edge may be no bigger than the steps inside it
        # (a texture with lines on the border, like panels or bricks, has big steps inside too)
        im = R.tile(ts, full, 2)
        px, n = im.load(), im.width

        def step(a, b, vertical):
            return sum(sum(abs(px[(a, i) if vertical else (i, a)][j] - px[(b, i) if vertical else (i, b)][j])
                           for j in range(4)) for i in range(n)) / n
        for vertical in (True, False):
            edge = step(n - 1, 0, vertical)
            inside = max(step(i, i + 1, vertical) for i in range(n - 1))
            if edge > inside * 1.15 + 24:
                warns.append(f"{ts.name}: the full tile does not repeat cleanly {'sideways' if vertical else 'upwards'}"
                             f" (edge step {edge:.0f}, largest step inside {inside:.0f})")
                break
    for p in B.pieces:
        if p.group != "props" or p.info["kind"] == "fence":     # fence rails run on into the next fence
            continue
        for fr in p.frames:
            body = fr[0].children if len(fr) == 1 and isinstance(fr[0], vc.Group) else fr
            bb = vi._bbox_clipped(body)
            if bb and (bb[0] < -1 or bb[1] < -1 or bb[2] > p.w + 1 or bb[3] > p.h + 1):
                warns.append(f"{p.name}: art goes outside its {p.w // T}x{p.h // T} tile box and is cut off")
                break
    return warns


def render_scenery(spec, out_dir, zoom, H):
    """Render a scenery spec: per export size and lighting the autotile sets (PNG + JSON with Rule Tiles), the
    piece atlas (platforms, facades, props with their animation frames), the item atlas, the sheets (sky, far,
    skyline, foreground, living props, pickups) and demo scenes; once, the vectors (SVG per tileset, atlas,
    piece and demo); and a preview."""
    import vfenv
    validate_scenery(spec, H)
    sc = spec["scenery"]
    name = spec["name"]
    scales = list(sc.get("export_scales", [1, 2, 3]))
    cols = int(sc.get("columns", 16))
    lightings = [("", False)] + ([("_night", True)] if sc.get("night") else [])
    sd = os.path.join(out_dir, "svg")
    os.makedirs(sd, exist_ok=True)
    svg_scale = max(scales)
    masks = vfenv.BLOB_MASKS
    first_side = themes_of(sc["side"], SIDE_THEMES, "scenery.side", H.SpecError)[0][0] if sc.get("side") else None
    out = {"name": name, "out_dir": out_dir, "atlas": [], "items": [], "tilesets": [], "sheets": [], "images": [],
           "demos": [], "gifs": [], "svgs": [], "sizes": [T * k for k in scales], "lint": []}
    previews = []
    z = max(1, min(int(zoom or 2), 4))
    for lsfx, night in lightings:
        B = build_scenery(spec, H, night)
        R = Rasters()
        light = "night" if night else "day"
        # ---- piece atlas layout (animated props take one cell per frame)
        entries, order = [], []
        for p in B.pieces:
            for fi in range(len(p.frames)):
                sname = p.name if fi == 0 else f"{p.name}_f{fi}"
                entries.append((sname, p, fi))
                order.append((sname, p.w // T, p.h // T, p.group + ("_anim" if len(p.frames) > 1 else "")))
        pos, arows = vi.shelf_pack(order, cols) if order else ({}, 0)
        anims = [{"name": p.name, "sprites": [p.name] + [f"{p.name}_f{i}" for i in range(1, len(p.frames))],
                  "fps": p.fps, "loop": True} for p in B.pieces if len(p.frames) > 1]
        ishapes = []
        for _, _, shape, _ in B.items:
            if shape not in ishapes:
                ishapes.append(shape)
        icols = max([sum(1 for it in B.items if it[2] == s) for s in ishapes] or [0])
        ipos = {}
        for r, s in enumerate(ishapes):
            for c, it in enumerate([it for it in B.items if it[2] == s]):
                ipos[it[0]] = (c, r)
        # ---- demos (design units)
        demos = []
        if first_side:
            demos.append(("side_demo",) + side_demo(B, first_side))
        td = top_demo(B)
        if td is not None:
            demos.append(("top_demo",) + td)
        # ---- vectors
        vpre = f"{name}{lsfx}"
        for ts in B.tilesets:
            p = os.path.join(sd, f"{vpre}_{ts.name}_tileset.svg")
            with open(p, "w", encoding="utf-8") as f:
                f.write(tileset_svg(ts, svg_scale, f"{name} {ts.name} ({light})"))
            out["svgs"].append(p)
            with open(os.path.join(sd, f"{vpre}_{ts.name}_source.svg"), "w", encoding="utf-8") as f:
                f.write(vc.to_svg(ts.src, 2 * T, 3 * T, 2 * T * svg_scale, 3 * T * svg_scale,
                                  title=f"{name} {ts.name} A2 source"))
        if entries:
            atlas_nodes = []
            for sname, p, fi in entries:
                tx, ty = pos[sname]
                atlas_nodes += vc.transform_nodes(p.frames[fi], vc.translate(tx * T, ty * T))
            p_ = os.path.join(out_dir, f"{vpre}_atlas.svg")
            with open(p_, "w", encoding="utf-8") as f:
                f.write(vc.to_svg(atlas_nodes, cols * T, arows * T, cols * T * svg_scale, arows * T * svg_scale,
                                  title=f"{name} scenery atlas ({light})"))
            out["svgs"].append(p_)
            for p in B.pieces:
                with open(os.path.join(sd, f"{vpre}_{p.name}.svg"), "w", encoding="utf-8") as f:
                    if len(p.frames) > 1:
                        f.write(vc.animated_svg(p.frames, [int(round(1000 / p.fps))] * len(p.frames), p.w, p.h,
                                                p.w * svg_scale, p.h * svg_scale, loop=True, title=f"{name} {p.name}"))
                    else:
                        f.write(vc.to_svg(p.frames[0], p.w, p.h, p.w * svg_scale, p.h * svg_scale,
                                          title=f"{name} {p.name}"))
        if B.items:
            inodes = []
            for sfx, nodes, _, _ in B.items:
                c, r = ipos[sfx]
                inodes += vc.transform_nodes(nodes, vc.translate(c * T, r * T))
                with open(os.path.join(sd, f"{vpre}_item_{sfx}.svg"), "w", encoding="utf-8") as f:
                    f.write(vc.to_svg(nodes, T, T, T * svg_scale, T * svg_scale, title=f"{name} {sfx}"))
            p_ = os.path.join(out_dir, f"{vpre}_items_atlas.svg")
            with open(p_, "w", encoding="utf-8") as f:
                f.write(vc.to_svg(inodes, icols * T, len(ishapes) * T, icols * T * svg_scale,
                                  len(ishapes) * T * svg_scale, title=f"{name} items ({light})"))
            out["svgs"].append(p_)
        for sfx, frames_by, an, meta_extra, W, Hh in B.sheets:
            out["svgs"] += H.write_vectors(f"{vpre}_{sfx}", frames_by, an, sd, W, Hh, W * svg_scale, Hh * svg_scale,
                                           write_frames=False)
        for sfx, nodes, W, Hh in B.images:
            with open(os.path.join(out_dir, f"{vpre}_{sfx}.svg"), "w", encoding="utf-8") as f:
                f.write(vc.to_svg(nodes, W, Hh, W * svg_scale, Hh * svg_scale, title=f"{name} {sfx}"))
        for dname, placed, W, Hh in demos:
            living = any(p.frames and len(p.frames) > 1 for p in placed)
            p_ = os.path.join(out_dir, f"{vpre}_{dname}.svg")
            with open(p_, "w", encoding="utf-8") as f:
                f.write(demo_svg(placed, W, Hh, 2, f"{name} {dname.replace('_', ' ')} ({light})",
                                 nd=32 if living else 1, fps=8))
            out["svgs"].append(p_)
        # ---- rasters per export size
        for k in scales:
            TS = T * k
            pre = f"{name}_{TS}{lsfx}"
            for ts in B.tilesets:
                tiles = [R.tile(ts, m, k) for m in masks]
                bcols, brows = 8, math.ceil(len(masks) / 8)
                sheet = Image.new("RGBA", (bcols * TS, brows * TS), (0, 0, 0, 0))
                meta_tiles = []
                setpre = f"{pre}_{ts.name}"
                for j, (m, tl) in enumerate(zip(masks, tiles)):
                    x, y = (j % bcols) * TS, (j // bcols) * TS
                    sheet.alpha_composite(tl, (x, y))
                    meta_tiles.append({"index": j, "name": f"{setpre}_tile_{j:02d}_m{m}", "mask": m, "variant": 0,
                                       "x": x, "y": y, "w": TS, "h": TS})
                png = os.path.join(out_dir, f"{setpre}_tileset.png")
                sheet.save(png)
                names = [t["name"] for t in meta_tiles]
                with open(os.path.join(out_dir, f"{setpre}_tileset.json"), "w", encoding="utf-8") as f:
                    json.dump({"tiles": meta_tiles, "meta": {
                        "app": "VectorForge", "version": H.VERSION, "image": f"{setpre}_tileset.png",
                        "svg": f"svg/{vpre}_{ts.name}_tileset.svg",
                        "size": {"w": sheet.width, "h": sheet.height}, "tile": {"w": TS, "h": TS}, "columns": bcols,
                        "count": len(meta_tiles),
                        "bitmask": "8-neighbour blob: N=1 NE=2 E=4 SE=8 S=16 SW=32 W=64 NW=128; "
                                   "corner bits only count when both adjacent edges are set",
                        "lookup": {str(m): masks.index(vfenv.reduce_mask(m)) for m in range(256)}, "variants": 1,
                        "unity": {"ppu": TS}, "rule_tiles": [vfenv.blob_rule_tile(setpre, names, list(masks))],
                        "scenery": dict(ts.extra, lighting=light)}}, f, indent=2)
                out["tilesets"].append(png)
            if entries:
                atlas = Image.new("RGBA", (cols * TS, arows * TS), (0, 0, 0, 0))
                sprites = []
                for sname, p, fi in entries:
                    tx, ty = pos[sname]
                    atlas.alpha_composite(R.nodes((p.name, fi, p.w, p.h), p.frames[fi], p.w, p.h, k), (tx * TS, ty * TS))
                    ent = dict({"name": f"{pre}_{sname}", "x": tx * TS, "y": ty * TS, "w": p.w * k, "h": p.h * k,
                                "pivot": _pivot(p.group, p.info), "group": p.group}, **p.info)
                    if len(p.frames) > 1:
                        ent["frame"] = fi
                    sprites.append(ent)
                png = os.path.join(out_dir, f"{pre}_atlas.png")
                atlas.save(png)
                if H.normal_map() is not None:  # lit 2D: ground pieces stay seamless, props are bevelled
                    vfgame.normal_atlas(atlas.size, [
                        (R.nodes((p.name, fi, p.w, p.h), p.frames[fi], p.w, p.h, k), (pos[sn][0] * TS, pos[sn][1] * TS),
                         p.group in ("ground", "platforms", "facades")) for sn, p, fi in entries],
                        H.normal_map(), k).save(os.path.join(out_dir, f"{pre}_atlas_normal.png"))
                with open(os.path.join(out_dir, f"{pre}_atlas.json"), "w", encoding="utf-8") as f:
                    json.dump({"sprites": sprites, "meta": {
                        "app": "VectorForge", "version": H.VERSION, "kind": "scenery_atlas", "image": f"{pre}_atlas.png",
                        "svg": f"{vpre}_atlas.svg", "size": {"w": atlas.width, "h": atlas.height},
                        "tile": {"w": TS, "h": TS}, "design_tile": T, "scale": k, "unity": {"ppu": TS},
                        "lighting": light,
                        "animations": [dict(a, sprites=[f"{pre}_{s}" for s in a["sprites"]]) for a in anims]}},
                        f, indent=2)
                out["atlas"].append(png)
            if B.items:
                img = Image.new("RGBA", (icols * TS, len(ishapes) * TS), (0, 0, 0, 0))
                sprites = []
                for sfx, nodes, shape, mat in B.items:
                    c, r = ipos[sfx]
                    img.alpha_composite(R.nodes(("item", sfx), nodes, T, T, k), (c * TS, r * TS))
                    sprites.append({"name": f"{pre}_item_{sfx}", "x": c * TS, "y": r * TS, "w": TS, "h": TS,
                                    "pivot": [0.5, 0.5], "group": "item", "shape": shape, "material": mat})
                png = os.path.join(out_dir, f"{pre}_items_atlas.png")
                img.save(png)
                with open(os.path.join(out_dir, f"{pre}_items_atlas.json"), "w", encoding="utf-8") as f:
                    json.dump({"sprites": sprites, "meta": {
                        "app": "VectorForge", "version": H.VERSION, "kind": "item_atlas",
                        "image": f"{pre}_items_atlas.png", "svg": f"{vpre}_items_atlas.svg",
                        "size": {"w": img.width, "h": img.height}, "tile": {"w": TS, "h": TS}, "design_tile": T,
                        "scale": k, "unity": {"ppu": TS}, "lighting": light}}, f, indent=2)
                out["items"].append(png)
            for sfx, frames_by, an, meta_extra, W, Hh in B.sheets:
                up = {a: [R.nodes((sfx, a, i), fr, W, Hh, k) for i, fr in enumerate(frs)] for a, frs in frames_by.items()}
                png, _ = H.write_sheet(f"{pre}_{sfx}", up, an, out_dir, W * k, Hh * k,
                                       dict(meta_extra, unity=dict(meta_extra.get("unity", {}), ppu=TS),
                                            lighting=light, svg=f"svg/{vpre}_{sfx}_sheet.svg"))
                out["sheets"].append(png)
                if len(up.get("layer", [])) > 1:                         # a living layer keeps its still PNG too
                    up["layer"][0].save(os.path.join(out_dir, f"{pre}_{sfx}_layer.png"))
            for sfx, nodes, W, Hh in B.images:
                p_ = os.path.join(out_dir, f"{pre}_{sfx}.png")
                R.nodes(("image", sfx), nodes, W, Hh, k).save(p_)
                out["images"].append(p_)
            for dname, placed, W, Hh in demos:
                p_ = os.path.join(out_dir, f"{pre}_{dname}.png")
                demo_raster(placed, W, Hh, k, R).save(p_)
                out["demos"].append(p_)
        # ---- living demo GIF (4 s at 8 fps) and the preview parts
        for dname, placed, W, Hh in demos:
            still = demo_raster(placed, W, Hh, z, R)
            previews.append((f"{dname.replace('_', ' ')} ({light})", still))
            if sc.get("animate", True) and any(p.frames and len(p.frames) > 1 for p in placed):
                gp = os.path.join(out_dir, f"{vpre}_{dname}.gif")
                _gif(gp, [demo_raster(placed, W, Hh, z, R, t=i / 8) for i in range(32)], 125)
                out["gifs"].append(gp)
        out["lint"] += [w for w in lint_scenery(B, R) if w not in out["lint"]]
        if not night:
            if entries:
                previews.append((f"atlas: {len(entries)} sprites ({len(B.pieces)} pieces, {len(anims)} animated)",
                                 vc.rasterize(atlas_nodes, cols * T, arows * T, cols * T * z, arows * T * z)))
            if B.items:
                previews.append((f"items: {len(B.items)} icons, one row per shape",
                                 vc.rasterize(inodes, icols * T, len(ishapes) * T, icols * T * z,
                                              len(ishapes) * T * z)))
            if B.tilesets:
                n = len(B.tilesets)
                strip = Image.new("RGBA", (min(n, 8) * 40 * z, math.ceil(n / 8) * 40 * z), (0, 0, 0, 0))
                for i, ts in enumerate(B.tilesets):
                    x0, y0 = (i % 8) * 40 * z, (i // 8) * 40 * z
                    for j, mi in enumerate((0, 5, 20, 46)):
                        strip.alpha_composite(R.tile(ts, masks[mi], z), (x0 + 4 * z + (j % 2) * T * z,
                                                                          y0 + 4 * z + (j // 2) * T * z))
                previews.append((f"{n} autotile sets (47 tiles each, Rule Tiles in the JSON)", strip))
            pk = next((s for s in B.sheets if s[0] == "pickups"), None)
            if pk:
                fr = [f for a in pk[1].values() for f in a]
                st = Image.new("RGBA", (8 * T * z, math.ceil(len(fr) / 8) * T * z), (0, 0, 0, 0))
                for i, f in enumerate(fr):
                    st.alpha_composite(R.nodes(("pk", i), f, T, T, z), ((i % 8) * T * z, (i // 8) * T * z))
                previews.append(("pickups (8-frame loops)", st))
    if not previews:
        sh = next((s for s in B.sheets), None)
        if sh:
            previews.append((sh[0], vc.rasterize(sh[1][next(iter(sh[1]))][0], sh[4], sh[5], sh[4] * z, sh[5] * z)))
    gap, label = 6, 14
    pw = gap * 2 + max(p[1].width for p in previews)
    ph = gap + sum(label + p[1].height + gap for p in previews)
    prev = Image.new("RGBA", (pw, ph), (40, 40, 48, 255))
    dr = ImageDraw.Draw(prev)
    font = ImageFont.load_default()
    y = gap
    for text, im in previews:
        dr.text((gap, y), text, fill=(235, 235, 235, 255), font=font)
        y += label
        cell = vc.checkerboard(im.width, im.height, max(4, z * 2))
        cell.alpha_composite(im)
        prev.paste(cell, (gap, y))
        y += im.height + gap
    pp = os.path.join(out_dir, f"{name}_preview.png")
    prev.save(pp)
    out["preview"] = pp
    out["sheet"] = (out["atlas"] or out["tilesets"] or out["sheets"] or out["items"] or [pp])[0]
    out["gif"] = out["gifs"][0] if out["gifs"] else None
    out["svg"] = next((p for p in out["svgs"] if p.endswith("_atlas.svg")), out["svgs"][0] if out["svgs"] else pp)
    return out


# ============================================================================= registration

def register(vf):
    global VF
    VF = vf
    vf.register_block("scenery", lambda spec: validate_scenery(spec, vf.HELPERS), render_scenery)
