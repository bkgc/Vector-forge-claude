#!/usr/bin/env python3
"""VectorForge: vector game art from a JSON spec, written as SVG and rasterised to PNG at any size.

    python vectorforge.py render spec.json [more.json ...] [--out DIR] [--frames] [--zoom N]
    python vectorforge.py lint spec.json
    python vectorforge.py template <kind> out.json     (template --list)
    python vectorforge.py palettes
    python vectorforge.py ramp "#e0a070" [--steps 5]
    python vectorforge.py vectorize picture.png out.json [--colors 8] [--size 64]
    python vectorforge.py install-unity <UnityProject>

A spec describes parts made of vector shapes plus animation tracks (see references/spec-format.md).
Each render writes, for a sprite named <name>:

    <name>_sheet.png / .json      PNG atlas (uniform cells) + frame tags, fps, pivots, 9-slice borders
    <name>_sheet.svg              the same atlas as one vector file
    <name>_<anim>.svg             every animation as a self-playing SVG (single frames: a still SVG)
    <name>_<anim>.png             one PNG per single-frame animation (UI states, icons)
    <name>_<anim>.gif             preview of every multi-frame animation
    svg/<name>_<anim>_<i>.svg     one SVG per frame (Unity Vector Graphics, Godot, Figma, Inkscape)
    <name>_preview.png            contact sheet for review
    x<N>/...                      extra raster sizes from "export_scales"

Only Pillow is needed (python -m pip install pillow).
"""

from __future__ import annotations

import argparse
import glob
import json
import math
import os
import random
import shutil
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vfcore as vc  # noqa: E402
import vffont  # noqa: E402
import vfgame  # noqa: E402  game pipeline metadata (Animator layout, gameplay events, hitboxes)
from vfcore import SpecError  # noqa: E402

VERSION = "0.1.0"
MAX_CELL_PX = 2048
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES_DIR = os.path.join(SKILL_DIR, "examples")
UNITY_DIR = os.path.join(SKILL_DIR, "unity")
PREVIEW_BG = (40, 42, 54, 255)

# ============================================================================= palettes
# The same palettes as SpriteForge, so a project can mix both plugins with one colour system.

NAMED_PALETTES = {"forge": {
    "ink": "1b1424", "shadow": "1b142466", "wh": "f4efe4",
    "g0": "3d5a2a", "g1": "55752f", "g2": "6f8f34", "g3": "93ab3c", "g4": "b9c55a",
    "l0": "2b3d24", "l1": "3f5a28", "l2": "5d7a2c", "l3": "84a034", "l4": "b4c24a", "l5": "dfe08a",
    "s0": "3a3946", "s1": "5f5d68", "s2": "8b8790", "s3": "b5b0b0", "s4": "d9d3c9",
    "w0": "3b2326", "w1": "6b3d2e", "w2": "9a5f3c", "w3": "c98d55",
    "r0": "4a1f2b", "r1": "7d2c33", "r2": "a8423b", "r3": "cf6a4a",
    "a0": "1e3a5f", "a1": "2f6b9a", "a2": "4fa3c9", "a3": "9fe0e8",
    "k0": "7a3f37", "k1": "c06f52", "k2": "eba77f", "k3": "ffd6ad",
    "m0": "2d2f3e", "m1": "555a6e", "m2": "8d93a8", "m3": "c8cde0", "m4": "f4f6ff",
    "o0": "7a4a1c", "o1": "c5862b", "o2": "f2c650",
    "c0": "4b1a2c", "c1": "8e2638", "c2": "c94448", "c3": "e8806a",
    "b0": "1f2350", "b1": "34408f", "b2": "5571c9", "b3": "8fb0ec",
    "p0": "2e1a45", "p1": "533077", "p2": "8350a8", "p3": "b583d6",
    "d0": "4a3328", "d1": "7a5638", "d2": "a77c52", "d3": "cfa874",
    "n0": "6e6458", "n1": "a89c86", "n2": "ddd3bd", "n3": "f6f0e0",
    "e0": "2f4a24", "e1": "55802c", "e2": "8cb83e", "e3": "c4e070",
}}

PALETTES = {
    "sweetie16": ["1a1c2c", "5d275d", "b13e53", "ef7d57", "ffcd75", "a7f070", "38b764", "257179",
                  "29366f", "3b5dc9", "41a6f6", "73eff7", "f4f4f4", "94b0c2", "566c86", "333c57"],
    "pico8": ["000000", "1d2b53", "7e2553", "008751", "ab5236", "5f574f", "c2c3c7", "fff1e8",
              "ff004d", "ffa300", "ffec27", "00e436", "29adff", "83769c", "ff77a8", "ffccaa"],
}
HEX_KEYS = "0123456789abcdef"


def build_palette(spec_pal) -> dict:
    pal = {}
    if spec_pal is None:
        spec_pal = "sweetie16"
    if isinstance(spec_pal, str):
        spec_pal = {"$base": spec_pal}
    if not isinstance(spec_pal, dict):
        raise SpecError("'palette' must be a palette name or an object")
    base = spec_pal.get("$base")
    if base:
        if base in NAMED_PALETTES:
            for k, hx in NAMED_PALETTES[base].items():
                pal[k] = vc.parse_hex(hx)
        elif base in PALETTES:
            for k, hx in zip(HEX_KEYS, PALETTES[base]):
                pal[k] = vc.parse_hex(hx)
        else:
            raise SpecError(f"unknown base palette '{base}'. Available: {', '.join(list(PALETTES) + list(NAMED_PALETTES))}")
    for k, v in spec_pal.items():
        if k in ("$base", "$ramps"):
            continue
        pal[k] = (0, 0, 0, 0) if v in (None, "transparent") else vc.parse_hex(v)
    for rname, rdef in (spec_pal.get("$ramps") or {}).items():
        if not isinstance(rdef, dict) or "base" not in rdef:
            raise SpecError(f"ramp '{rname}' needs at least {{\"base\": \"#hex\"}}")
        bcol = pal[rdef["base"]] if rdef["base"] in pal else vc.parse_hex(rdef["base"])
        cols = vc.hue_shift_ramp(bcol, int(rdef.get("steps", 5)), float(rdef.get("hue_shift", 0.12)),
                                 float(rdef.get("value_range", 0.38)))
        for i, c in enumerate(cols):
            pal[f"{rname}{i}"] = c
    return pal


def color(pal, c):
    """A palette key, '#hex', 'key@0.5' (alpha multiplier), 'transparent' or an [r, g, b(, a)] list."""
    if c is None:
        return None
    if isinstance(c, (list, tuple)) and len(c) in (3, 4) and all(isinstance(v, (int, float)) for v in c):
        return tuple(int(v) for v in c) + ((255,) if len(c) == 3 else ())
    if isinstance(c, str):
        alpha = None
        if "@" in c:
            c, a = c.rsplit("@", 1)
            try:
                alpha = float(a)
            except ValueError:
                raise SpecError(f"bad alpha in colour '{c}@{a}'")
        if c in pal:
            col = pal[c]
        elif c.startswith("#"):
            col = vc.parse_hex(c)
        elif c == "transparent":
            col = (0, 0, 0, 0)
        else:
            raise SpecError(f"unknown colour '{c}' (not in the palette and not #hex)")
        return vc.with_alpha(col, alpha) if alpha is not None else col
    raise SpecError(f"bad colour {c!r}")


LIGHT_DIRS = {"tl": (-1, -1), "t": (0, -1), "tr": (1, -1), "l": (-1, 0), "r": (1, 0),
              "bl": (-1, 1), "b": (0, 1), "br": (1, 1)}


def _dir_line(bb, d):
    """Gradient end points across a bbox from the lit side (dir) to the opposite side."""
    dx, dy = LIGHT_DIRS.get(d, (-1, -1))
    cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
    hw, hh = (bb[2] - bb[0]) / 2, (bb[3] - bb[1]) / 2
    n = math.hypot(dx, dy) or 1
    ux, uy = dx / n, dy / n
    ext = abs(ux) * hw + abs(uy) * hh
    return (cx + ux * ext, cy + uy * ext, cx - ux * ext, cy - uy * ext)


def paint(pal, p, bb=None):
    """Fill/stroke paint: colour, {"linear": [x1,y1,x2,y2], "stops": [[o, c], ...]},
    {"radial": [cx, cy, r(, ry)], "stops": ...} or {"ramp": [c, ...], "dir": "tl"} (across the shape)."""
    if p is None:
        return None
    if isinstance(p, dict):
        if "linear" in p:
            x1, y1, x2, y2 = [float(v) for v in p["linear"]]
            return vc.Linear(x1, y1, x2, y2, _stops(pal, p))
        if "radial" in p:
            r = [float(v) for v in p["radial"]]
            return vc.Radial(r[0], r[1], r[2], r[3] if len(r) > 3 else r[2], _stops(pal, p))
        if "ramp" in p:
            cols = [color(pal, c) for c in p["ramp"]]
            if bb is None:
                return cols[len(cols) // 2]
            if p.get("radial"):
                pass
            x1, y1, x2, y2 = _dir_line(bb, p.get("dir", "t"))
            n = len(cols)
            return vc.Linear(x1, y1, x2, y2, [(i / max(1, n - 1), c) for i, c in enumerate(cols)])
        raise SpecError(f"paint object needs 'linear', 'radial' or 'ramp': {json.dumps(p)[:80]}")
    return color(pal, p)


def _stops(pal, p):
    st = p.get("stops")
    if not st or len(st) < 2:
        raise SpecError("a gradient needs at least two 'stops': [[0, colour], [1, colour]]")
    return [(float(o), color(pal, c)) for o, c in st]


# ============================================================================= animated values

def shift_frame(i, n, delay, loop):
    d = int(delay or 0)
    if not d:
        return i
    return (i - d) % n if loop else max(0, min(n - 1, i - d))


def _lerp(a, b, u):
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b):
        return [_lerp(x, y, u) for x, y in zip(a, b)]
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return a + (b - a) * u
    return a if u < 1 else b


def track_value(track, i, n, default, loop, mode="linear"):
    """Per-frame list, constant, keyframes [[t, v], ...] or {"keys"|"values", "ease", "delay"}.
    Values may be numbers or lists of numbers (interpolated element by element)."""
    if track is None:
        return default
    ease_kind = mode
    if isinstance(track, dict):
        ease_kind = track.get("ease", mode)
        i = shift_frame(i, n, track.get("delay"), loop)
        if "values" in track:
            vals = track["values"]
            if len(vals) != n:
                raise SpecError(f"per-frame values: {len(vals)} values for {n} frames")
            return vals[i]
        keys = track.get("keys")
        if keys is None:
            raise SpecError("an animated value needs 'keys' (keyframes) or 'values' (one per frame)")
    elif isinstance(track, list) and track and isinstance(track[0], list) and len(track[0]) == 2 \
            and isinstance(track[0][0], (int, float)) and not isinstance(track[0][0], bool) and track[0][0] <= 1 \
            and all(isinstance(k, list) and len(k) == 2 for k in track) and mode != "raw":
        keys = track
    elif isinstance(track, list) and mode != "raw":
        if len(track) != n:
            raise SpecError(f"per-frame track: {len(track)} values for {n} frames")
        return track[i]
    else:
        return track
    keys = sorted(keys, key=lambda k: k[0])
    t = i / n if loop else (i / (n - 1) if n > 1 else 0.0)
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t0 <= t <= t1:
            if ease_kind == "step":
                return v0 if t < t1 else v1
            u = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
            return _lerp(v0, v1, vc.ease(ease_kind, u))
    if loop and len(keys) > 1 and ease_kind != "step":
        t0, v0 = keys[-1]
        t1, v1 = 1.0 + keys[0][0], keys[0][1]
        u = (t - t0) / (t1 - t0) if t1 != t0 else 0.0
        return _lerp(v0, v1, vc.ease(ease_kind, u))
    return keys[-1][1]


def is_dynamic(v):
    return isinstance(v, dict) and ("keys" in v or "values" in v)


def resolve_shape(s, i, n, loop):
    """Evaluate animated shape fields ({"keys": ...} / {"values": ...}) for frame i."""
    if not any(is_dynamic(v) for v in s.values()):
        return s
    return {k: (track_value(v, i, n, None, loop) if is_dynamic(v) else v) for k, v in s.items()}


# ============================================================================= shapes

SHAPE_BUILDERS = {}
GENERATOR_SHAPES = {}  # filled by vfgen (trees, rocks, buildings...) when present


def shape(kind):
    def deco(fn):
        SHAPE_BUILDERS[kind] = fn
        return fn
    return deco


def _box(s):
    b = s.get("box")
    if not (isinstance(b, list) and len(b) == 4):
        raise SpecError(f"{s.get('type')} needs 'box': [x0, y0, x1, y1]")
    x0, y0, x1, y1 = [float(v) for v in b]
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def _pts(s, key="points", minimum=2):
    p = s.get(key)
    if not isinstance(p, list) or len(p) < minimum:
        raise SpecError(f"{s.get('type')} needs '{key}' with at least {minimum} [x, y] points")
    return [(float(a), float(b)) for a, b in p]


@shape("rect")
def _rect(s):
    return vc.p_rect(*_box(s))


@shape("roundrect")
def _roundrect(s):
    return vc.p_roundrect(*_box(s), s.get("radius", 2))


@shape("ellipse")
def _ellipse(s):
    x0, y0, x1, y1 = _box(s)
    return vc.p_ellipse((x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2)


@shape("circle")
def _circle(s):
    cx, cy = s.get("center", [0, 0])
    return vc.p_ellipse(float(cx), float(cy), float(s.get("r", 4)))


@shape("polygon")
def _polygon(s):
    pts = _pts(s, minimum=3)
    if s.get("smooth"):
        return vc.p_smooth(pts, closed=True, tension=float(s.get("tension", 0.5)))
    if s.get("radius"):
        return vc.p_rounded_polygon(pts, float(s["radius"]))
    return vc.p_polygon(pts)


@shape("line")
def _line(s):
    pts = _pts(s)
    if s.get("smooth") and len(pts) > 2:
        return vc.p_smooth(pts, closed=False, tension=float(s.get("tension", 0.5)))
    return vc.p_polygon(pts, closed=False)


@shape("path")
def _path(s):
    d = s.get("d")
    if not isinstance(d, str):
        raise SpecError("path needs 'd' (SVG path data)")
    return vc.parse_svg_path(d)


@shape("star")
def _star(s):
    cx, cy = s.get("center", [0, 0])
    r = float(s.get("r", 6))
    return vc.p_star(float(cx), float(cy), r, float(s.get("inner", r * 0.45)), int(s.get("points", 5)),
                     float(s.get("rot", -90)), float(s.get("round", 0)))


@shape("ring")
def _ring(s):
    cx, cy = s.get("center", [0, 0])
    r = float(s.get("r", 6))
    return vc.p_ring(float(cx), float(cy), r, float(s.get("inner", r * 0.7)))


@shape("arc")
def _arc(s):
    cx, cy = s.get("center", [0, 0])
    return vc.p_arc_stroke(float(cx), float(cy), float(s.get("r", 6)), float(s.get("start", 0)),
                           float(s.get("end", 90)), float(s.get("width", 1.5)), s.get("round", True))


@shape("sector")
def _sector(s):
    cx, cy = s.get("center", [0, 0])
    return vc.p_sector(float(cx), float(cy), float(s.get("r", 6)), float(s.get("start", 0)),
                       float(s.get("end", 90)), float(s.get("inner", 0)))


@shape("capsule")
def _capsule(s):
    (x0, y0), (x1, y1) = _pts(s)[:2]
    return vc.p_capsule(x0, y0, x1, y1, float(s.get("width", 2)))


@shape("blob")
def _blob(s):
    cx, cy = s.get("center", [0, 0])
    return vc.p_blob(float(cx), float(cy), float(s.get("r", 6)), lobes=int(s.get("lobes", 6)),
                     jitter=float(s.get("jitter", 0.14)), squash=float(s.get("squash", 1)),
                     spikes=s.get("spikes", 0), spike_len=float(s.get("spike_len", 0.45)),
                     seed=s.get("seed", 1), rot=float(s.get("rot", 0)))


@shape("smear")
def _smear(s):
    cx, cy = s.get("center", [0, 0])
    r = float(s.get("r", 10))
    return vc.p_crescent(float(cx), float(cy), r, float(s.get("inner", r * 0.6)), float(s.get("start", -60)),
                         float(s.get("end", 60)), s.get("taper", True))


@shape("wave")
def _wave(s):
    x0, y0, x1, y1 = _box(s)
    return vc.p_wave(x0, x1, y0, float(s.get("amp", 1)), float(s.get("period", 8)), float(s.get("phase", 0)), y1)


def _base_nodes(s, pal, path):
    """Fill / stroke / shade / gloss for one shape path, in local coordinates."""
    bb = vc.path_bbox(path) or (0, 0, 1, 1)
    fill = paint(pal, s.get("fill"), bb) if s.get("fill") is not None else None
    stroke = paint(pal, s.get("stroke"), bb) if s.get("stroke") is not None else None
    kind = s.get("type")
    if fill is None and stroke is None and kind not in ("line",):
        fill = None
    width = float(s.get("width", 1))
    if kind == "line":
        # a line is a stroke; 'fill' is accepted as its colour
        stroke = stroke or fill
        fill = None
    sh = s.get("shade")
    if sh and isinstance(fill, tuple):
        if sh is True:
            sh = {}
        d = sh.get("dir", "tl")
        amt = float(sh.get("amount", 0.28))
        light = color(pal, sh["light"]) if sh.get("light") else vc.shift_value(fill, amt)
        dark = color(pal, sh["dark"]) if sh.get("dark") else vc.shift_value(fill, -amt * 1.25)
        x1, y1, x2, y2 = _dir_line(bb, d)
        fill = vc.Linear(x1, y1, x2, y2, [(0, light), (float(sh.get("mid", 0.45)), fill), (1, dark)])
    out = [vc.Shape(path, fill=fill, stroke=stroke, width=width, opacity=float(s.get("opacity", 1)),
                    rule=s.get("rule", "nonzero"), cap=s.get("cap", "round"), join=s.get("join", "round"))]
    gl = s.get("gloss")
    if gl and fill is not None:
        g = {"opacity": float(gl)} if isinstance(gl, (int, float)) else dict(gl)
        gc = color(pal, g.get("color", "#ffffff"))
        d = g.get("dir", "tl")
        dx, dy = LIGHT_DIRS.get(d, (-1, -1))
        w, h = bb[2] - bb[0], bb[3] - bb[1]
        k = float(g.get("size", 0.42))
        cx = (bb[0] + bb[2]) / 2 + dx * w * 0.2
        cy = (bb[1] + bb[3]) / 2 + dy * h * 0.22
        hl = vc.p_ellipse(cx, cy, w * k, h * k * 0.8)
        out.append(vc.Group([vc.Shape(hl, fill=vc.Radial(cx, cy, w * k, h * k * 0.8,
                                                         [(0, vc.with_alpha(gc, g.get("opacity", 0.45))),
                                                          (1, vc.with_alpha(gc, 0))]))],
                            clip=[path]))
    return out


def build_shape(s, pal, ctx):
    """One shape dict -> nodes in its part's local coordinates."""
    if not isinstance(s, dict) or "type" not in s:
        raise SpecError(f"{ctx}: each shape needs a 'type'")
    kind = s["type"]
    if kind == "text":
        fill = color(pal, s.get("fill", "#f4f4f4"))
        nodes, _ = vffont.text_nodes(
            str(s.get("text", "")), pos=s.get("pos"), center=s.get("center"), size=float(s.get("size", 7)),
            fill=fill, weight=s.get("weight"), align=s.get("align", "left"), spacing=float(s.get("spacing", 1.2)),
            shadow=color(pal, s["shadow"]) if s.get("shadow") else None,
            shadow_offset=tuple(s.get("shadow_offset", [0, 0.6])), italic=float(s.get("italic", 0)),
            outline=color(pal, s["outline"]) if isinstance(s.get("outline"), str) else None,
            outline_width=s.get("outline_width"))
        return nodes
    if kind == "bevel":
        return _bevel(s, pal)
    if kind == "gradient":
        x0, y0, x1, y1 = _box(s)
        cols = [color(pal, c) for c in (s.get("colors") or [s.get("from"), s.get("to")]) if c is not None]
        if len(cols) < 2:
            raise SpecError(f"{ctx}: gradient needs 'colors' (2+) or 'from' and 'to'")
        if s.get("direction", "vertical") == "vertical":
            g = vc.Linear(x0, y0, x0, y1, [(i / (len(cols) - 1), c) for i, c in enumerate(cols)])
        else:
            g = vc.Linear(x0, y0, x1, y0, [(i / (len(cols) - 1), c) for i, c in enumerate(cols)])
        path = vc.p_roundrect(x0, y0, x1, y1, s.get("radius", 0))
        return [vc.Shape(path, fill=g, opacity=float(s.get("opacity", 1)))]
    if kind in GENERATOR_SHAPES:
        return GENERATOR_SHAPES[kind](s, pal, ctx)
    fn = SHAPE_BUILDERS.get(kind)
    if fn is None:
        raise SpecError(f"{ctx}: unknown shape type '{kind}'. Known: "
                        f"{', '.join(sorted(list(SHAPE_BUILDERS) + ['text', 'bevel', 'gradient'] + list(GENERATOR_SHAPES)))}")
    path = fn(s)
    nodes = _base_nodes(s, pal, path)
    if s.get("transform"):
        nodes = vc.transform_nodes(nodes, _shape_matrix(s["transform"]))
    return nodes


def _shape_matrix(t):
    """{"rotate": deg, "scale": [sx, sy], "translate": [x, y], "skew": deg, "origin": [x, y]}"""
    ox, oy = t.get("origin", [0, 0])
    m = vc.IDENTITY
    if "scale" in t:
        sx = t["scale"] if isinstance(t["scale"], (int, float)) else t["scale"][0]
        sy = t["scale"] if isinstance(t["scale"], (int, float)) else t["scale"][1]
        m = vc.mul(vc.scale(sx, sy), m)
    if "skew" in t:
        m = vc.mul(vc.skew_x(t["skew"]), m)
    if "rotate" in t:
        m = vc.mul(vc.rotate(t["rotate"]), m)
    m = vc.around(ox, oy, m)
    if "translate" in t:
        m = vc.mul(vc.translate(*t["translate"]), m)
    return m


def _bevel(s, pal):
    """Raised (or pressed, inset: true) panel: face, lit top edge, dark bottom lip, optional stroke."""
    x0, y0, x1, y1 = _box(s)
    r = float(s.get("radius", 1.5))
    size = float(s.get("size", 1))
    fill = color(pal, s.get("fill", "e"))
    light = color(pal, s["light"]) if s.get("light") else vc.shift_value(fill, 0.3)
    dark = color(pal, s["dark"]) if s.get("dark") else vc.shift_value(fill, -0.35)
    inset = bool(s.get("inset"))
    out = []
    if not inset:
        out.append(vc.Shape(vc.p_roundrect(x0, y0, x1, y1, r), fill=dark))
        out.append(vc.Shape(vc.p_roundrect(x0, y0, x1, y1 - size, r), fill=light))
        face = vc.p_roundrect(x0 + size * 0.6, y0 + size, x1 - size * 0.6, y1 - size, max(0, r - size * 0.5))
        out.append(vc.Shape(face, fill=vc.Linear(0, y0, 0, y1, [(0, vc.shift_value(fill, 0.08)), (1, fill)])))
    else:
        out.append(vc.Shape(vc.p_roundrect(x0, y0, x1, y1, r), fill=light))
        out.append(vc.Shape(vc.p_roundrect(x0, y0, x1, y1 - size * 0.4, r), fill=dark))
        face = vc.p_roundrect(x0 + size * 0.5, y0 + size, x1 - size * 0.5, y1 - size * 0.4, max(0, r - size * 0.5))
        out.append(vc.Shape(face, fill=vc.Linear(0, y0, 0, y1, [(0, vc.shift_value(fill, -0.12)), (1, fill)])))
    if s.get("stroke"):
        out.append(vc.Shape(vc.p_roundrect(x0, y0, x1, y1, r), stroke=color(pal, s["stroke"]),
                            width=float(s.get("width", 0.75))))
    return out


# ============================================================================= particles

def particle_nodes(ps, pal, i, n, offset):
    """Ballistic sparks / embers / debris (deterministic with 'seed'): circles, streaks or stars."""
    rng = random.Random(ps.get("seed", 1))
    ox, oy = ps.get("origin", [0, 0])
    ox, oy = ox + offset[0], oy + offset[1]
    a0, a1 = ps.get("angle", [0, 360])
    s0, s1 = ps.get("speed", [1.0, 2.5])
    l0, l1 = ps.get("life", [3, 6])
    st0, st1 = ps.get("start", [0, 0])
    g = float(ps.get("gravity", 0.25))
    drag = float(ps.get("drag", 0.0))
    sizes = ps.get("size", [0.6, 0.9, 1.2])
    cols = [color(pal, c) for c in ps.get("colors", ["c", "4", "3"])]
    floor = ps.get("floor")
    spread = float(ps.get("spread", 0))
    kind = ps.get("shape", "dot")
    out = []
    for _ in range(int(ps.get("count", 8))):
        ang = math.radians(rng.uniform(a0, a1))
        sp = rng.uniform(s0, s1)
        life = rng.randint(int(l0), int(l1))
        start = rng.randint(int(st0), int(st1))
        sz = float(rng.choice(sizes))
        jx, jy = rng.uniform(-spread, spread), rng.uniform(-spread, spread)
        t = i - start
        if ps.get("wrap") and n:
            t %= n
        if t < 0 or t >= life:
            continue

        def pos(tt):
            dist = sp * (tt if drag <= 0 else (1 - (1 - drag) ** tt) / drag)
            return (ox + jx + math.cos(ang) * dist, oy + jy + math.sin(ang) * dist + 0.5 * g * tt * tt)
        x, y = pos(t)
        if floor is not None and y >= floor + offset[1]:
            continue
        age = t / max(1, life - 1)
        c = cols[min(len(cols) - 1, int(age * len(cols)))]
        r = sz * (1 - 0.55 * max(0.0, age - 0.5) * 2) / 2
        if kind == "streak":
            px, py = pos(max(0.0, t - 0.8))
            out.append(vc.Shape(vc.p_polygon([(px, py), (x, y)], closed=False), stroke=c, width=r * 2))
        elif kind == "star":
            out.append(vc.Shape(vc.p_star(x, y, r * 2.2, r * 0.7, 4, -90 + t * 20), fill=c))
        else:
            out.append(vc.Shape(vc.p_ellipse(x, y, r), fill=c))
    return out


# ============================================================================= spec

def load_spec(path):
    try:
        with open(path, encoding="utf-8") as f:
            spec = json.load(f)
    except json.JSONDecodeError as e:
        raise SpecError(f"invalid JSON: {e}")
    except OSError as e:
        raise SpecError(f"cannot read spec: {e}")
    if isinstance(spec, dict):
        spec["_dir"] = os.path.dirname(os.path.abspath(path))
        apply_style(spec)
        apply_target(spec)
    return spec


# ============================================================================= mobile / PC scale presets
# "target": "mobile" or "pc" (in a spec or the game style). Vectors raster at any size, so the preset picks how
# many pixels a sprite gets: plain specs without "scale" fit their longest side in max_side pixels, and the
# unity block gets the platform's texture compression and sheet size limit (the spec's own values win).
TARGETS = {
    "mobile": {"max_side": 128, "unity": {"compression": "auto", "max_size": 2048}},
    "pc": {"max_side": 256, "unity": {"compression": "none", "max_size": 4096}},
}


def apply_target(spec):
    t = TARGETS.get(spec.get("target"))
    if t:
        spec["unity"] = dict(t["unity"], **(spec.get("unity") or {}))
    return spec


# ============================================================================= game style profile
# One game_style.json shared by every asset of a game: palette, PPU, outline, scale, colour budget and the
# cell size per role (design units). A spec uses it with "style": "path/to/game_style.json", or automatically
# when a game_style.json sits in the spec's folder or up to three folders above. "style": false opts out.
# Spec values always win over the style.

STYLE_FILE = "game_style.json"
STYLE_KEYS = ("name", "palette", "unity", "outline", "scale", "drop_shadow", "margin", "max_colors", "sizes",
              "light", "notes", "normal_map", "target")


def find_style(spec_dir, explicit=None):
    if explicit is False:
        return None
    if isinstance(explicit, str):
        p = explicit if os.path.isabs(explicit) else os.path.join(spec_dir, explicit)
        if not os.path.isfile(p):
            raise SpecError(f"style: cannot find '{explicit}'")
        return os.path.abspath(p)
    d = os.path.abspath(spec_dir)
    for _ in range(4):
        p = os.path.join(d, STYLE_FILE)
        if os.path.isfile(p):
            return p
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return None


def load_style(path):
    try:
        with open(path, encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise SpecError(f"style '{path}': {e}")
    if not isinstance(st, dict):
        raise SpecError(f"style '{path}' must be a JSON object")
    bad = [k for k in st if k not in STYLE_KEYS and not k.startswith("$")]
    if bad:
        raise SpecError(f"style: unknown key(s) {', '.join(bad)} ({', '.join(STYLE_KEYS)})")
    sizes = st.get("sizes") or {}
    if not isinstance(sizes, dict) or not all(isinstance(v, list) and len(v) == 2 for v in sizes.values()):
        raise SpecError("style: 'sizes' maps a role to [width, height] in design units, e.g. {\"player\": [32, 32]}")
    return st


def normal_opts(spec):
    """None, or the options for vfgame.normal_map_hd: "normal_map": true or
    {"bevel": design units, "relief": 0-1, "strength": n}."""
    nm = spec.get("normal_map")
    if not nm:
        return None
    if nm is True:
        return {}
    if not isinstance(nm, dict) or any(k not in ("bevel", "relief", "strength") for k in nm):
        raise SpecError("'normal_map' is true or {\"bevel\": units, \"relief\": 0-1, \"strength\": n}")
    if "bevel" in nm and (not isinstance(nm["bevel"], (int, float)) or not 0.5 <= nm["bevel"] <= 8):
        raise SpecError("'normal_map.bevel' must be a number of design units from 0.5 to 8")
    return dict(nm)


_NORMALS = [None]  # normal-map options of the spec being rendered (generators write sheets through HELPERS)


def spec_role(spec):
    ch = spec.get("character") or {}
    if spec.get("role"):
        return spec["role"]
    if isinstance(ch, dict) and ch.get("role"):
        return ch["role"]
    if spec.get("ui") or spec.get("uikit") or spec.get("cards"):
        return "ui"
    if spec.get("vfx") or spec.get("magic"):
        return "vfx"
    if spec.get("background"):
        return "background"
    return None


def apply_style(spec):
    path = find_style(spec["_dir"], spec.get("style"))
    if not path:
        return spec
    st = load_style(path)
    gen = generator_block(spec)
    # generators draw with named colour keys of their own palettes: only plain specs take the style palette
    if "palette" in st and "palette" not in spec and not gen:
        spec["palette"] = st["palette"]
    if isinstance(st.get("unity"), dict):
        spec["unity"] = dict(st["unity"], **(spec.get("unity") or {}))
        if isinstance(spec.get("magic"), dict) and "ppu" in st["unity"]:
            spec["magic"].setdefault("ppu", st["unity"]["ppu"])
    for k in ("outline", "scale", "drop_shadow", "margin"):
        if k in st and k not in spec and not gen:
            spec[k] = st[k]
    if "normal_map" in st and "normal_map" not in spec and not (spec.get("ui") or spec.get("uikit") or spec.get("cards")):
        spec["normal_map"] = st["normal_map"]
    if "target" in st and "target" not in spec:
        spec["target"] = st["target"]
    spec["_style"] = dict(st, _path=path)
    return spec


def style_name(st):
    return st.get("name") or os.path.basename(st["_path"])


def style_palette_rgb(st):
    """Opaque RGB colours of the style's palette (named base, hex dict, or $base + overrides + $ramps)."""
    if not st or "palette" not in st:
        return None
    try:
        pal = build_palette(st["palette"])
    except SpecError:
        return None
    return {v[:3] for v in pal.values() if isinstance(v, tuple) and len(v) == 4 and v[3] > 0}


COMPRESSIONS = ("none", "auto", "astc4", "astc6", "etc2", "rgba32")
MOBILE_SIDE = 2048  # older phones refuse textures past this
MOBILE_KEYS = ("compression", "max_size")


def lint_mobile(spec, counts, PW, PH):
    """Sheet size against the mobile texture limit, and the unity mobile keys. counts: {anim: frame count}."""
    warns = []
    u = spec.get("unity") or {}
    comp = u.get("compression")
    if comp is not None and comp not in COMPRESSIONS:
        warns.append(f"unity.compression '{comp}' is not one of {', '.join(COMPRESSIONS)}")
    ms = u.get("max_size")
    if ms is not None and (not isinstance(ms, int) or ms < 32 or ms & (ms - 1)):
        warns.append(f"unity.max_size {ms} should be a power of two of at least 32 (e.g. 1024, 2048)")
        ms = None
    if not counts:
        return warns
    cols = max(counts.values())
    if ms and PW > ms:
        warns.append(f"unity.max_size {ms} is smaller than one {PW}px frame")
        return warns
    per_row = max(1, ms // PW) if ms and cols * PW > ms else cols
    rows = sum(-(-n // per_row) for n in counts.values())
    sw, sh = min(cols, per_row) * PW, rows * PH
    # sprites meant for phones (a mobile target or compression) are held to what older phones load;
    # everything else to 4096, which desktop GPUs take and Unity imports without shrinking
    mobile = spec.get("target") == "mobile" or (comp not in (None, "none") and spec.get("target") != "pc")
    limit, what = (MOBILE_SIDE, "mobile") if mobile else (2 * MOBILE_SIDE, "texture")
    if max(sw, sh) > limit:
        hint = "set unity.max_size (or a \"target\") to wrap long animations onto more rows" \
            if sw > limit and not ms else "split the animations over two specs or lower 'scale'"
        warns.append(f"sheet is {sw}x{sh}px, over the {limit}px {what} limit: {hint}")
    return warns


def _json_stamps(out_dir):
    return {f: os.path.getmtime(os.path.join(out_dir, f)) for f in os.listdir(out_dir) if f.endswith(".json")}


def stamp_mobile(out_dir, before, spec):
    """Generators write their own unity block; copy the spec's (or game style's) mobile import keys into
    every VectorForge JSON this render wrote, so the Unity importer compresses those textures too."""
    keys = {k: v for k, v in (spec.get("unity") or {}).items() if k in MOBILE_KEYS}
    if not keys:
        return
    for f, t in _json_stamps(out_dir).items():
        if before.get(f) == t:
            continue
        path = os.path.join(out_dir, f)
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, ValueError):
            continue
        meta = doc.get("meta") if isinstance(doc, dict) else None
        if not isinstance(meta, dict) or meta.get("app") != "VectorForge":
            continue
        u = meta.setdefault("unity", {})
        for k, v in keys.items():
            u.setdefault(k, v)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=2)


def lint_style(spec, flat, cw, ch):
    """Checks against the game's style profile: cell size for the role, flat colour budget, palette."""
    st = spec.get("_style")
    if not st:
        return []
    warns = []
    name = style_name(st)
    role = spec_role(spec)
    want = (st.get("sizes") or {}).get(role) if role else None
    if want and [round(cw, 3), round(ch, 3)] != [float(v) for v in want]:
        warns.append(f"style {name}: {role} cells are {want[0]:g}x{want[1]:g} units in this game, "
                     f"this one is {cw:g}x{ch:g}")
    mc = st.get("max_colors")
    if mc and len(flat) > mc and role != "background":
        warns.append(f"style {name}: {len(flat)} flat colours, the game's budget is {mc} (gradients don't count)")
    pal = style_palette_rgb(st)
    if pal and "palette" in spec and spec["palette"] != st.get("palette"):
        off = sorted(c for c in flat if c not in pal)
        if off:
            sample = ", ".join("#%02x%02x%02x" % c for c in off[:3])
            warns.append(f"style {name}: {len(off)} flat colour(s) outside the game palette ({sample}...)")
    return warns


def audit(folder, style_path=None):
    """Check a whole asset folder (a game's Assets/Art, an output folder) for consistency.
    Vector art is anti-aliased, so colours are checked when each spec renders (lint), not here.
    Returns (report lines, issue count)."""
    folder = os.path.abspath(folder)
    st_path = find_style(folder, style_path) if style_path else find_style(folder)
    st = load_style(st_path) if st_path else None
    style_ppu = ((st or {}).get("unity") or {}).get("ppu")
    sizes = (st or {}).get("sizes") or {}
    lines, issues = [], 0
    world, texel = {}, {}
    files = 0
    for root, _, names in os.walk(folder):
        for fn in sorted(names):
            if not fn.endswith(".json") or fn == STYLE_FILE:
                continue
            jp = os.path.join(root, fn)
            try:
                with open(jp, encoding="utf-8") as f:
                    doc = json.load(f)
            except (OSError, json.JSONDecodeError):
                continue
            meta = doc.get("meta") if isinstance(doc, dict) else None
            if not isinstance(meta, dict) or meta.get("app") != "VectorForge":
                continue
            files += 1
            if meta.get("variant_of") or meta.get("overlay_for") or meta.get("layer_of"):
                continue  # recolours, effects and layers follow their base sheet
            rel = os.path.relpath(jp, folder)
            design = meta.get("design") or {}
            ui = bool(meta.get("ui")) or meta.get("kind") in ("ui_kit", "card_kit") or meta.get("role") == "ui"
            ppu = (meta.get("unity") or {}).get("ppu")
            sc = design.get("scale") or meta.get("scale")
            if ppu and not ui:
                texel.setdefault(round(float(ppu), 3), []).append(rel)
                if sc:
                    dppu = float(ppu) / float(sc)
                    world.setdefault(round(dppu, 3), []).append(rel)
                    if style_ppu and abs(dppu - style_ppu) > 1e-6:
                        lines.append(f"{rel}: {dppu:g} design units per Unity unit, the game uses {style_ppu}")
                        issues += 1
            role = meta.get("role")
            size = design.get("size")
            if role in sizes and size and [float(v) for v in size] != [float(v) for v in sizes[role]]:
                w, h = sizes[role]
                lines.append(f"{rel}: {role} cells are {size[0]:g}x{size[1]:g} units, the game uses {w:g}x{h:g}")
                issues += 1
    if len(world) > 1:
        groups = "; ".join(f"{k:g} units: {len(v)} file(s), e.g. {v[0]}" for k, v in sorted(world.items()))
        lines.insert(0, f"mixed world scale (design units per Unity unit): {groups}")
        issues += 1
    if texel and max(texel) >= 2 * min(texel):
        lo, hi = min(texel), max(texel)
        lines.append(f"texture density goes from {lo:g} to {hi:g} pixels per Unity unit (e.g. {texel[lo][0]} and "
                     f"{texel[hi][0]}): side by side the lower one looks blurry; render it with a larger scale")
        issues += 1
    head = f"{files} VectorForge file(s) in {folder}" + (f", style {os.path.relpath(st_path, folder)}" if st_path else
                                                           ", no game_style.json found")
    return [head] + (lines or ["no problems found"]), issues


POST_KEYS = ("from", "flip_x", "reverse", "pingpong")


def resolve_animations(spec):
    raw = spec.get("animations") or {"idle": {"frames": 1, "fps": 1}}
    out = {}

    def res(name, stack=()):
        if name in out:
            return out[name]
        if name not in raw:
            raise SpecError(f"animation '{stack[-1] if stack else name}' copies unknown animation '{name}'")
        if name in stack:
            raise SpecError(f"animation 'from' cycle: {' -> '.join(stack + (name,))}")
        a = raw[name]
        if a.get("from"):
            base = dict(res(a["from"], stack + (name,)))
            base = {k: v for k, v in base.items() if k not in POST_KEYS}
            base.update({k: v for k, v in a.items() if k != "from"})
            base["_src"] = a["from"]
            a = base
        out[name] = a
        return a

    for n_ in raw:
        res(n_)
    return {n_: out[n_] for n_ in raw}


GENERATOR_BLOCKS = {}  # "interior": (validate, render), ... registered by the kit modules


def register_block(key, validate_fn, render_fn):
    GENERATOR_BLOCKS[key] = (validate_fn, render_fn)


def generator_block(spec):
    return next((k for k in GENERATOR_BLOCKS if isinstance(spec, dict) and spec.get(k) is not None), None)


def margins(spec):
    m = spec.get("margin", 0)
    if isinstance(m, (int, float)):
        return [float(m)] * 4
    return [float(v) for v in m]


def cell_size(spec):
    """Cell size in design units (canvas + margin)."""
    w, h = spec["size"]
    ml, mt, mr, mb = margins(spec)
    return (w + ml + mr, h + mt + mb)


def default_scale(spec):
    cw, ch = cell_size(spec)
    side = (TARGETS.get(spec.get("target")) or {}).get("max_side", 256)
    return max(0.25, round(side / max(cw, ch), 3))


def raster_scale(spec):
    s = spec.get("scale")
    return float(s) if s else default_scale(spec)


def cell_px(spec, sc=None):
    sc = raster_scale(spec) if sc is None else sc
    cw, ch = cell_size(spec)
    return max(1, int(round(cw * sc))), max(1, int(round(ch * sc)))


def validate(spec):
    if not isinstance(spec, dict):
        raise SpecError("spec must be a JSON object")
    name = spec.get("name")
    if not name or not all(c.isalnum() or c in "-_" for c in name):
        raise SpecError("'name' is required and may only use letters, digits, '-' and '_'")
    if "target" in spec and spec["target"] not in TARGETS:
        raise SpecError(f"'target' must be one of {', '.join(TARGETS)}")
    gb = generator_block(spec)
    if gb:
        return
    size = spec.get("size")
    if not (isinstance(size, list) and len(size) == 2 and all(isinstance(v, (int, float)) and v > 0 for v in size)):
        raise SpecError("'size' must be [width, height] in design units (> 0)")
    sc = raster_scale(spec)
    pw, ph = cell_px(spec, sc)
    if max(pw, ph) > MAX_CELL_PX:
        raise SpecError(f"raster cell {pw}x{ph} px is over {MAX_CELL_PX}; lower 'scale' (vectors stay sharp at any "
                        "size, so export bigger sizes with 'export_scales' only when needed)")
    for es in spec.get("export_scales") or []:
        ew, eh = cell_px(spec, float(es))
        if max(ew, eh) > MAX_CELL_PX:
            raise SpecError(f"export_scales {es}: cell {ew}x{eh} px is over {MAX_CELL_PX}")
    parts = spec.get("parts")
    if not isinstance(parts, list) or not parts:
        raise SpecError("'parts' must be a non-empty list")
    ids = set()
    for p in parts:
        pid = p.get("id")
        if not pid:
            raise SpecError("every part needs an 'id'")
        if pid in ids:
            raise SpecError(f"duplicate part id '{pid}'")
        ids.add(pid)
    for p in parts:
        if p.get("parent") and p["parent"] not in ids:
            raise SpecError(f"part '{p['id']}': unknown parent '{p['parent']}'")
    # parent cycles
    pmap = {p["id"]: p.get("parent") for p in parts}
    for pid in pmap:
        seen, cur = set(), pid
        while cur:
            if cur in seen:
                raise SpecError(f"parent cycle at part '{pid}'")
            seen.add(cur)
            cur = pmap.get(cur)
    anims = resolve_animations(spec)
    for an, a in anims.items():
        fr = a.get("frames", 1)
        if not isinstance(fr, int) or not 1 <= fr <= 120:
            raise SpecError(f"animation '{an}': 'frames' must be an integer 1..120")
        for pid in (a.get("tracks") or {}):
            if pid not in ids:
                raise SpecError(f"animation '{an}' animates unknown part '{pid}'")
        d = a.get("durations")
        if isinstance(d, list) and len(d) != fr:
            raise SpecError(f"animation '{an}': 'durations' has {len(d)} values for {fr} frames")
    pal = build_palette(spec.get("palette"))
    for k in ("recolors",):
        for vn, cmap in (spec.get(k) or {}).items():
            for a_, b_ in cmap.items():
                color(pal, a_)
                color(pal, b_)
    if spec.get("nine_slice") is not None and not (isinstance(spec["nine_slice"], list) and len(spec["nine_slice"]) == 4):
        raise SpecError("'nine_slice' must be [left, top, right, bottom] in design units")
    for ln, members in (spec.get("layers") or {}).items():
        for m in members:
            if m not in ids:
                raise SpecError(f"layer '{ln}' lists unknown part '{m}'")


# ============================================================================= frame building

def anim_durations(anim):
    n = anim.get("frames", 1)
    fps = anim.get("fps", 8)
    base = int(round(1000 / fps)) if fps else 100
    d = anim.get("durations")
    if d is None:
        out = [base] * n
    elif isinstance(d, (int, float)):
        out = [int(d)] * n
    elif isinstance(d, list):
        out = [int(v) for v in d]
    else:
        out = [base] * n
        for k, v in d.items():
            if 0 <= int(k) < n:
                out[int(k)] = int(v)
    if anim.get("pingpong") and n > 2:
        out = out + out[-2:0:-1]
    if anim.get("reverse"):
        out = out[::-1]
    return out


def _erode_clip(bb, amount, seed, grain):
    """Clip made of surviving cells: interior and clustered-noise cells vanish first (vector dissolve)."""
    x0, y0, x1, y1 = bb
    w, h = x1 - x0, y1 - y0
    g = float(grain) if grain else max(w, h) / 9
    g = max(g, 0.3)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    maxd = math.hypot(w / 2, h / 2) or 1
    circles = []
    ny, nx = int(h / g) + 2, int(w / g) + 2
    for j in range(ny):
        for k in range(nx):
            px = x0 + (k - 0.5) * g + (g / 2 if j % 2 else 0)
            py = y0 + (j - 0.5) * g
            hsh = random.Random((int(seed) * 73856093) ^ (k * 19349663) ^ (j * 83492791)).random()
            inner = 1 - math.hypot(px - cx, py - cy) / maxd
            score = 0.55 * inner + 0.45 * hsh
            left = (1 - amount) - score
            if left <= 0:
                continue
            r = g * 0.74 * min(1.0, 0.35 + left / 0.18)
            circles.append(vc.p_ellipse(px, py, r))
    return circles or [vc.p_rect(0, 0, 0.001, 0.001)]


def _ramp_cool(pal, ramp, amount):
    cols = [color(pal, c) for c in ramp]
    keyed = {c[:3]: k for k, c in enumerate(cols)}
    steps = amount * (len(cols) - 1)

    def fn(c):
        k = keyed.get(c[:3])
        if k is None:
            return c
        pos = min(len(cols) - 1.0, k + steps)
        lo = int(pos)
        hi = min(len(cols) - 1, lo + 1)
        mixed = vc.mix(cols[lo], cols[hi], pos - lo)
        return mixed[:3] + (c[3],)
    return fn


def _ramp_shade(pal, ramp, steps):
    cols = [color(pal, c) for c in ramp]
    keyed = {c[:3]: k for k, c in enumerate(cols)}

    def fn(c):
        k = keyed.get(c[:3])
        if k is None:
            return c
        nk = max(0, min(len(cols) - 1, k + int(round(steps))))
        return cols[nk][:3] + (c[3],)
    return fn


def part_world_matrices(spec, anim, i, n, loop):
    """World matrix, visibility, opacity and per-part values for frame i."""
    parts = spec["parts"]
    tracks = anim.get("tracks") or {}
    by_id = {p["id"]: p for p in parts}
    cw, ch = spec["size"]
    ml, mt, _, _ = margins(spec)
    cache = {}

    def val(pid, prop, default, mode="linear"):
        tr = tracks.get(pid) or {}
        ii = shift_frame(i, n, tr.get("delay"), loop)
        return track_value(tr.get(prop), ii, n, default, loop, mode)

    def world(pid):
        if pid in cache:
            return cache[pid]
        p = by_id[pid]
        piv = p.get("pivot", [cw / 2, ch / 2])
        tx, ty = val(pid, "x", 0), val(pid, "y", 0)
        rot = val(pid, "rot", 0)
        sx, sy = val(pid, "sx", 1), val(pid, "sy", 1)
        skx = val(pid, "skew", 0)
        lin = vc.mul(vc.rotate(rot), vc.mul(vc.skew_x(skx), vc.scale(sx, sy)))
        local = vc.mul(vc.translate(tx, ty), vc.around(piv[0], piv[1], lin))
        vis = bool(val(pid, "visible", 1, "step"))
        op = float(val(pid, "opacity", 1.0)) * float(p.get("opacity", 1.0)) * (1 - float(val(pid, "fade", 0)))
        if p.get("parent"):
            pm, pv, po = world(p["parent"])
            res = (vc.mul(pm, local), vis and pv, op * po)
        else:
            res = (vc.mul(vc.translate(ml, mt), local), vis, op)
        cache[pid] = res
        return res

    return world, val


def frame_nodes(spec, pal, anim, i, only=None, skip=None, outline=True, flip=False):
    """All vector nodes of frame i (cell coordinates, margin included)."""
    n = anim.get("frames", 1)
    loop = anim.get("loop", True)
    world, val = part_world_matrices(spec, anim, i, n, loop)
    cw_, ch_ = spec["size"]
    ml, mt, _, _ = margins(spec)
    out_spec = spec.get("outline")
    oc = ow = None
    if outline and out_spec:
        if isinstance(out_spec, str):
            out_spec = {"color": out_spec}
        oc = color(pal, out_spec.get("color", "0"))
        ow = float(out_spec.get("width", 0.8))
    mode = (out_spec or {}).get("mode", "part") if isinstance(out_spec, dict) else "part"
    nodes, outline_under = [], []
    erode_clips = {}  # children dissolve with their parent
    for p in spec["parts"]:
        pid = p["id"]
        if only is not None and pid not in only:
            continue
        if skip is not None and pid in skip:
            continue
        m, vis, op = world(pid)
        if not vis or op <= 0:
            continue
        variant = int(val(pid, "variant", 0, "step"))
        src = p
        if p.get("variants"):
            vlist = p["variants"]
            src = vlist[variant % len(vlist)] if variant else (p if p.get("shapes") else vlist[0])
        local = []
        for k, s in enumerate(src.get("shapes") or []):
            s = resolve_shape(s, i, n, loop)
            if s.get("type") in GENERATOR_SHAPES and "canvas" not in s:
                s = dict(s, canvas=[cw_, ch_])  # generators that wrap or fill need the canvas size
            local.append((s, build_shape(s, pal, f"part '{pid}' shape {k}")))
        if p.get("image"):
            import vftrace
            local.append(({"outline": True}, vftrace.image_nodes(p["image"], spec.get("_dir", "."))))
        flat = [nd for _, nds in local for nd in nds]
        if p.get("mirror"):
            ax = float(p.get("mirror_axis", cw_ / 2))
            mm = (-1.0, 0.0, 0.0, 1.0, 2 * ax, 0.0)
            flat = flat + vc.transform_nodes(flat, mm)
            local = local + [(s, vc.transform_nodes(nds, mm)) for s, nds in local]
        # colour tracks: cool (VFX temperature) and shade (ramp steps)
        cool = float(val(pid, "cool", 0))
        if cool > 0 and p.get("ramp"):
            fn = _ramp_cool(pal, p["ramp"], cool)
            flat = vc.recolor_nodes(flat, fn)
            local = [(s, vc.recolor_nodes(nds, fn)) for s, nds in local]
        shd = float(val(pid, "shade", 0))
        if shd and p.get("ramp"):
            fn = _ramp_shade(pal, p["ramp"], shd)
            flat = vc.recolor_nodes(flat, fn)
            local = [(s, vc.recolor_nodes(nds, fn)) for s, nds in local]
        world_nodes = vc.transform_nodes(flat, m)
        if p.get("particles"):
            world_nodes += particle_nodes(p["particles"], pal, i, n, (ml, mt))
        # outline: the part's silhouette stroked behind it
        part_outline = []
        if oc is not None and p.get("outline", True):
            for s, nds in local:
                if s.get("outline", True) is False or s.get("type") in ("text",):
                    continue
                for shp in _outline_shapes(vc.transform_nodes(nds, m)):
                    if shp.fill is None and shp.stroke is None:
                        continue
                    w_ = (shp.width if shp.stroke is not None and shp.fill is None else 0) + ow * 2
                    part_outline.append(vc.Shape(shp.path, fill=oc if shp.fill is not None else None,
                                                 stroke=oc, width=w_, rule=shp.rule))
        erode = float(val(pid, "erode", 0))
        if erode <= 0 and p.get("parent") in erode_clips:
            erode_clips[pid] = erode_clips[p["parent"]]
        group_children = (part_outline if mode == "part" else []) + world_nodes
        if mode == "sprite":
            outline_under += part_outline
        clip = None
        if erode > 0:
            bb = vc.nodes_bbox(world_nodes)
            if bb:
                clip = _erode_clip(bb, min(1.0, erode), p.get("erode_seed", 1), p.get("erode_grain"))
                erode_clips[pid] = clip
        elif pid in erode_clips:
            clip = erode_clips[pid]
        if p.get("clip_box"):  # a fixed window the part moves inside (water streaks, scrolling panels)
            x0, y0, x1, y1 = [float(v) for v in p["clip_box"]]
            group_children = [vc.Group(group_children, clip=[vc.p_rect(x0 + ml, y0 + mt, x1 + ml, y1 + mt)])]
        if op < 1 or clip:
            nodes.append(vc.Group(group_children, opacity=op, clip=clip, tag=pid))
        else:
            nodes.append(vc.Group(group_children, tag=pid))
    if outline_under:
        nodes = [vc.Group(outline_under, tag="outline")] + nodes
    if flip:
        cw, chh = cell_size(spec)
        nodes = vc.transform_nodes(nodes, (-1.0, 0.0, 0.0, 1.0, cw, 0.0))
    return nodes


def _outline_shapes(nodes):
    """Shapes that define a silhouette: clipped decorations (gloss, sheen) stay inside and are skipped."""
    for n in nodes:
        if isinstance(n, vc.Group):
            if not n.clip:
                yield from _outline_shapes(n.children)
        else:
            yield n


def anim_frame_nodes(spec, pal, anim, **kw):
    """Node lists for every frame of an animation, with flip / reverse / pingpong applied."""
    n = anim.get("frames", 1)
    frames = [frame_nodes(spec, pal, anim, i, flip=bool(anim.get("flip_x")), **kw) for i in range(n)]
    if anim.get("pingpong") and n > 2:
        frames = frames + frames[-2:0:-1]
    if anim.get("reverse"):
        frames = frames[::-1]
    sheen = anim.get("sheen")
    if sheen:
        frames = [f + sheen_nodes(spec, pal, f, sheen, k, len(frames)) for k, f in enumerate(frames)]
    ds = spec.get("drop_shadow")
    if ds:
        dc = color(pal, ds.get("color", "0"))
        off = ds.get("offset", [0, 1])
        m = vc.translate(*off)
        frames = [[vc.Group(vc.recolor_nodes(vc.transform_nodes(f, m), lambda c, dc=dc: dc[:3] + (int(c[3] * dc[3] / 255),)),
                            tag="drop_shadow")] + f for f in frames]
    return frames


def sheen_nodes(spec, pal, nodes, sheen, k, n):
    """A diagonal light band that sweeps across the art, clipped to its silhouette."""
    cw, ch = cell_size(spec)
    col = color(pal, sheen.get("color", "c"))
    width = float(sheen.get("width", 3))
    opacity = float(sheen.get("opacity", 0.6))
    direction = sheen.get("direction", "/")
    span = cw + ch + width * 2
    pos = -width - ch + span * (k / max(1, n - 1))
    if direction == "/":
        band = [(pos, ch), (pos + width, ch), (pos + width + ch, 0), (pos + ch, 0)]
    else:
        band = [(pos, 0), (pos + width, 0), (pos + width + ch, ch), (pos + ch, ch)]
    clip = [s.path for s in vc.walk_shapes(nodes) if s.fill is not None]
    if not clip:
        return []
    return [vc.Group([vc.Shape(vc.p_polygon(band), fill=col)], opacity=opacity, clip=clip, tag="sheen")]


# ============================================================================= variants

def recolor_fn(pal, cmap):
    m = {color(pal, a)[:3]: color(pal, b) for a, b in cmap.items()}

    def fn(c):
        t = m.get(c[:3])
        return c if t is None else (t[0], t[1], t[2], int(c[3] * t[3] / 255))
    return fn


def solid_fn(col):
    return lambda c: (col[0], col[1], col[2], int(c[3] * col[3] / 255))


def build_variants(spec, pal, frames_by_anim, anims=None, skip=None):
    """{variant name: {anim: [nodes per frame]}} for recolors and effects.
    A recolor of palette keys re-renders with the swapped palette, so shading, gloss and gradients
    derived from those colours follow the new colours; #hex entries are swapped after drawing."""
    out = {}
    for vn, cmap in (spec.get("recolors") or {}).items():
        pal2, rest = dict(pal), {}
        for k, v in cmap.items():
            if k in pal:
                pal2[k] = color(pal, v)
            else:
                rest[k] = v
        if anims is not None:
            fba = {an: anim_frame_nodes(spec, pal2, a, skip=skip or None) for an, a in anims.items()}
        else:
            fn0 = recolor_fn(pal, cmap)
            fba = {an: [vc.recolor_nodes(f, fn0) for f in frs] for an, frs in frames_by_anim.items()}
            rest = {}
        if spec.get("background"):
            import vfenv
            fba = vfenv.apply_background(spec, pal2, fba)
        if rest:
            fn = recolor_fn(pal, rest)
            fba = {an: [vc.recolor_nodes(f, fn) for f in frs] for an, frs in fba.items()}
        out[vn] = fba
    eff = spec.get("effects") or {}
    for en, default in (("flash", (255, 255, 255, 255)), ("silhouette", (20, 18, 28, 255))):
        if eff.get(en):
            col = default if eff[en] is True else color(pal, eff[en])
            fn = solid_fn(col)
            out[en] = {an: [vc.recolor_nodes(f, fn) for f in frs] for an, frs in frames_by_anim.items()}
    if eff.get("outline_only"):
        col = color(pal, "#ffffff" if eff["outline_only"] is True else eff["outline_only"])
        w = float((spec.get("outline") or {}).get("width", 0.8)) if isinstance(spec.get("outline"), dict) else 0.8

        def oo(f):
            shapes = [s for s in vc.walk_shapes(f) if s.fill is not None or s.stroke is not None]
            return [vc.Shape(s.path, stroke=col, width=max(w, s.width if s.fill is None else w)) for s in shapes]
        out["outline_only"] = {an: [oo(f) for f in frs] for an, frs in frames_by_anim.items()}
    return out


# ============================================================================= writing

def write_sheet(prefix, raster, anims, out_dir, PW, PH, meta_extra):
    """raster: {anim: [Image]}; writes <prefix>_sheet.png/.json and one PNG per single-frame animation."""
    meta_extra = dict(meta_extra)
    spec_events = meta_extra.pop("_spec_events", None)
    want_normals = meta_extra.pop("_normal_map", _NORMALS[0])
    cols = max(len(f) for f in raster.values())
    # unity.max_size: long animations wrap onto extra rows so no side of the sheet passes the mobile limit
    max_size = int(((meta_extra.get("unity") or {}).get("max_size")) or 0)
    per_row = max(1, max_size // PW) if max_size and cols * PW > max_size else cols
    rows_of = {an: -(-len(f) // per_row) for an, f in raster.items()}
    cols = min(cols, per_row)
    sheet = Image.new("RGBA", (cols * PW, sum(rows_of.values()) * PH), (0, 0, 0, 0))
    meta_frames, tags = [], []
    idx = 0
    r = 0
    for an, frames in raster.items():
        fps = anims[an].get("fps", 8)
        durs = anim_durations(anims[an])
        start = idx
        for c, fr in enumerate(frames):
            x, y = (c % per_row) * PW, (r + c // per_row) * PH
            sheet.paste(fr, (x, y))
            meta_frames.append({"filename": f"{prefix}_{an}_{c}", "frame": {"x": x, "y": y, "w": PW, "h": PH},
                                "duration": durs[c] if c < len(durs) else durs[-1]})
            idx += 1
        tag = {"name": an, "from": start, "to": idx - 1, "direction": "forward", "fps": fps,
               "loop": anims[an].get("loop", True), "row": r}
        if rows_of[an] > 1:
            tag["rows"] = rows_of[an]
        tags.append(tag)
        r += rows_of[an]
    png = os.path.join(out_dir, f"{prefix}_sheet.png")
    sheet.save(png, optimize=True)
    meta = {"app": "VectorForge", "version": VERSION, "image": f"{prefix}_sheet.png",
            "size": {"w": sheet.width, "h": sheet.height}, "cell": {"w": PW, "h": PH}, "frameTags": tags}
    meta.update(meta_extra)
    # recolour/flash variants and drop shadows are flat colours or copies: lighting them makes no sense
    if want_normals is not None and not (meta_extra.get("variant_of") or meta_extra.get("overlay_for")
                                         or meta_extra.get("layer") == "shadow" or meta_extra.get("ui")):
        ppu_px = (meta_extra.get("design") or {}).get("scale") or meta_extra.get("scale")
        nsheet = Image.new("RGBA", sheet.size, (128, 128, 255, 0))
        fi = 0
        for frames in raster.values():
            for fr in frames:
                rect = meta_frames[fi]["frame"]
                fi += 1
                nsheet.paste(vfgame.normal_map_hd(fr, ppu_px, want_normals), (rect["x"], rect["y"]))
        nsheet.save(os.path.join(out_dir, f"{prefix}_sheet_normal.png"), optimize=True)
        meta["normal_map"] = f"{prefix}_sheet_normal.png"
    vfgame.enrich_sheet_meta(meta, raster, anims, spec_events, {an: anim_durations(anims[an]) for an in raster},
                            meta_frames)
    with open(os.path.join(out_dir, f"{prefix}_sheet.json"), "w", encoding="utf-8") as f:
        json.dump({"frames": meta_frames, "meta": meta}, f, indent=2)
    states = []
    for an, frames in raster.items():
        if len(frames) == 1:
            p = os.path.join(out_dir, f"{prefix}_{an}.png")
            frames[0].save(p, optimize=True)
            states.append(p)
    return png, states


def write_vectors(prefix, frames_by_anim, anims, out_dir, cw, ch, PW, PH, write_frames=True):
    """Animated / still SVG per animation, the vector atlas, and one SVG per frame."""
    written = []
    for an, frames in frames_by_anim.items():
        p = os.path.join(out_dir, f"{prefix}_{an}.svg")
        if len(frames) == 1:
            txt = vc.to_svg(frames[0], cw, ch, PW, PH, title=f"{prefix} {an}")
        else:
            txt = vc.animated_svg(frames, anim_durations(anims[an]), cw, ch, PW, PH,
                                  loop=anims[an].get("loop", True), title=f"{prefix} {an}")
        with open(p, "w", encoding="utf-8") as f:
            f.write(txt)
        written.append(p)
    # atlas: same grid as the PNG sheet, in design units
    cols = max(len(f) for f in frames_by_anim.values())
    atlas = []
    for r, frames in enumerate(frames_by_anim.values()):
        for c, fr in enumerate(frames):
            atlas.extend(vc.transform_nodes(fr, vc.translate(c * cw, r * ch)))
    p = os.path.join(out_dir, f"{prefix}_sheet.svg")
    with open(p, "w", encoding="utf-8") as f:
        f.write(vc.to_svg(atlas, cols * cw, len(frames_by_anim) * ch, cols * PW, len(frames_by_anim) * PH,
                          title=f"{prefix} sheet"))
    written.append(p)
    if write_frames:
        sd = os.path.join(out_dir, "svg")
        os.makedirs(sd, exist_ok=True)
        for an, frames in frames_by_anim.items():
            for c, fr in enumerate(frames):
                with open(os.path.join(sd, f"{prefix}_{an}_{c}.svg"), "w", encoding="utf-8") as f:
                    f.write(vc.to_svg(fr, cw, ch, PW, PH))
    return written


def write_gifs(prefix, raster, anims, out_dir):
    out = []
    for an, frames in raster.items():
        if len(frames) < 2:
            continue
        durs = anim_durations(anims[an])
        imgs = []
        for fr in frames:
            bg = Image.new("RGBA", fr.size, PREVIEW_BG)
            bg.alpha_composite(fr)
            imgs.append(bg.convert("RGB").quantize(colors=255, method=Image.Quantize.MEDIANCUT))
        p = os.path.join(out_dir, f"{prefix}_{an}.gif")
        imgs[0].save(p, save_all=True, append_images=imgs[1:], duration=durs[:len(imgs)],
                     loop=0 if anims[an].get("loop", True) else 1, disposal=2)
        out.append(p)
    return out


def nine_slice_stretch(img, border, tw, th):
    l, t, r, b = border
    W, H = img.size
    out = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    xs = [(0, l, 0, l), (l, W - r, l, tw - r), (W - r, W, tw - r, tw)]
    ys = [(0, t, 0, t), (t, H - b, t, th - b), (H - b, H, th - b, th)]
    for sx0, sx1, dx0, dx1 in xs:
        for sy0, sy1, dy0, dy1 in ys:
            if sx1 <= sx0 or sy1 <= sy0 or dx1 <= dx0 or dy1 <= dy0:
                continue
            piece = img.crop((sx0, sy0, sx1, sy1)).resize((dx1 - dx0, dy1 - dy0), Image.BILINEAR)
            out.alpha_composite(piece, (dx0, dy0))
    return out


def write_preview(name, raster, variants_raster, border, out_dir, PW, PH, zoom=None):
    """Contact sheet: one row per animation, variants below, 9-slice stretch test."""
    z = zoom or (1 if max(PW, PH) >= 96 else max(1, 96 // max(PW, PH)))
    cw, chh = PW * z, PH * z
    rows = list(raster.items()) + [(f"[{vn}]", [fr[next(iter(fr))][0]]) for vn, fr in variants_raster.items()]
    cols = max(len(f) for _, f in rows)
    label_h = 14
    pad = 6
    W = cols * (cw + pad) + pad
    H = len(rows) * (chh + label_h + pad) + pad
    extra = None
    if border and raster:
        first = next(iter(raster.values()))[0]
        st = nine_slice_stretch(first, border, PW * 3, int(PH * 1.6))
        extra = st.resize((st.width * z, st.height * z), Image.NEAREST)
        H += extra.height + label_h + pad
        W = max(W, extra.width + pad * 2)
    im = vc.checkerboard(W, H, 8)
    d = ImageDraw.Draw(im)
    y = pad
    for label, frames in rows:
        d.text((pad, y), label, fill=(240, 240, 240, 255))
        y += label_h
        for c, fr in enumerate(frames):
            tile = fr.resize((cw, chh), Image.NEAREST) if z != 1 else fr
            x = pad + c * (cw + pad)
            im.alpha_composite(tile, (x, y))
            d.rectangle((x - 1, y - 1, x + cw, y + chh), outline=(120, 124, 150, 255))
        y += chh + pad
    if extra is not None:
        d.text((pad, y), "9-slice stretch", fill=(240, 240, 240, 255))
        y += label_h
        im.alpha_composite(extra, (pad, y))
    p = os.path.join(out_dir, f"{name}_preview.png")
    im.save(p)
    return p


# ============================================================================= lint

GENRES = ("platformer", "topdown", "isometric", "brawler", "mobile")
GENRE_NEEDS = {
    "platformer": [("idle",), ("run", "walk"), ("jump",), ("attack", "slash", "shoot", "punch"), ("hurt", "hit"),
                   ("death", "die")],
    "topdown": [("idle",), ("walk", "run"), ("attack", "slash", "shoot", "cast"), ("hurt", "hit")],
    "isometric": [("idle",), ("walk", "run"), ("attack", "cast", "shoot"), ("hurt", "hit")],
    "brawler": [("idle", "guard"), ("walk",), ("attack", "punch", "combo"), ("grab",), ("knockdown", "fall"),
                ("getup", "get_up", "rise")],
    "mobile": [("idle", "run"), ("jump", "tap", "hop"), ("hurt", "hit", "death")],
}
FIXED_BASELINE = ("idle", "walk", "run", "stand", "talk", "breath", "blink")
FOLLOW_WORDS = ("scarf", "cape", "cloak", "hair", "tail", "ponytail", "ribbon", "braid")
EQUIP_WORDS = ("sword", "shield", "helmet", "weapon", "axe", "bow", "staff", "hat", "armor", "gun")
IMPACT_WORDS = ("hit", "impact", "explosion", "explode", "burst", "slash", "cut", "shot", "blast", "pop")
TRANSITION_WORDS = ("open", "close", "show", "hide", "appear", "enter", "exit", "popup", "unfold")
STATE_NAMES = ("normal", "hover", "pressed", "disabled", "selected")


def _alpha_bbox(img, thr=96):
    return img.getchannel("A").point(lambda v: 255 if v >= thr else 0).getbbox()


def _area(img):
    return sum(img.getchannel("A").point(lambda v: 1 if v >= 128 else 0).getdata())


def _stats(img):
    """mean luminance and saturation of opaque pixels."""
    px = [p for p in img.getdata() if p[3] >= 128]
    if not px:
        return 0.0, 0.0
    lum = sum(vc.luminance(p) for p in px) / len(px)
    import colorsys
    sat = sum(colorsys.rgb_to_hls(p[0] / 255, p[1] / 255, p[2] / 255)[2] for p in px) / len(px)
    return lum, sat


def lint(spec, pal, anims, frames_by_anim, raster):
    warns = []
    sc = raster_scale(spec)
    cw, ch = cell_size(spec)
    flat = set()
    for frs in frames_by_anim.values():
        for f in frs:
            for s in vc.walk_shapes(f):
                for p in (s.fill, s.stroke):
                    if isinstance(p, tuple) and p[3] > 0:
                        flat.add(p[:3])
    is_vfx = bool(spec.get("vfx"))
    is_ui = bool(spec.get("ui"))
    if len(flat) > 24 and not spec.get("background"):
        warns.append(f"palette: {len(flat)} flat colours; keep a sprite to about 6-16 hue-shifted colours "
                     "(gradients from 'shade' don't count) so a kit stays consistent")
    if (0, 0, 0) in flat:
        warns.append("palette: pure black #000000 used; use a very dark blue/purple (sweetie16 '0', forge 'ink')")
    if (255, 255, 255) in flat and not is_vfx:
        warns.append("palette: pure white #ffffff used; prefer an off-white (sweetie16 'c', forge 'wh')")
    warns += lint_style(spec, flat, cw, ch)
    PW, PH = cell_px(spec, sc)
    warns += lint_mobile(spec, {an: len(frs) for an, frs in raster.items()}, PW, PH)
    # edges: art cut by the cell
    moving = any(a.get("frames", 1) > 1 for a in anims.values())
    for an, frs in raster.items():
        for k, f in enumerate(frs):
            bb = _alpha_bbox(f)
            if not bb:
                continue
            W, H = f.size
            touch = [s for s, hit in (("left", bb[0] <= 0), ("top", bb[1] <= 0), ("right", bb[2] >= W))
                     if hit]
            if touch and moving and not spec.get("tileset") and not spec.get("background") and not is_ui:
                warns.append(f"{an}: art touches the {'/'.join(touch)} edge of the cell (frame {k}); add a 'margin' so "
                             "arcs, jumps and smears are not cut")
                break
    # baseline
    for an, frs in raster.items():
        creature = (spec.get("character") or {}).get("body") == "creature"  # hops, floats, flies
        if any(w in an for w in FIXED_BASELINE) and "run" not in an and len(frs) > 1 and not is_vfx and not is_ui \
                and not creature:
            bottoms = [b[3] for b in (_alpha_bbox(f) for f in frs) if b]
            if bottoms and (max(bottoms) - min(bottoms)) / sc > 1.0:
                warns.append(f"{an}: the lowest point moves {(max(bottoms) - min(bottoms)) / sc:.1f} units between frames; "
                             "keep the feet on one baseline (fixed pivot)")
    # volume
    for an, frs in raster.items():
        if len(frs) < 2 or is_vfx or is_ui:
            continue
        areas = [_area(f) for f in frs]
        if min(areas) > 0 and max(areas) / min(areas) > 1.3 and not any(w in an for w in ("spin", "turn", "flip", "death", "die", "spawn",
                                                                                             "appear", "vanish")):
            warns.append(f"{an}: the drawn area changes by {max(areas) / min(areas) - 1:.0%}; with squash & stretch keep "
                         "sx * sy about 1 so the volume stays constant")
    # timing
    for an, a in anims.items():
        if a.get("frames", 1) >= 4 and any(w in an for w in ("attack", "jump", "hit", "cast", "slash", "punch")):
            if len(set(anim_durations(a))) == 1 and not is_vfx:
                warns.append(f"{an}: every frame lasts the same; hold the key poses (anticipation, impact, apex) "
                             "120-200 ms with 'durations' and keep the in-betweens fast")
    if (spec.get("character") or moving) and not spec.get("unity") and not is_ui and not is_vfx \
            and not spec.get("background"):
        warns.append("unity: no 'unity' block; set {\"ppu\": ..., \"pivot\": [0.5, y]} with one ppu for the whole game")
    if spec.get("character"):
        warns += lint_character(spec, anims, raster)
    if is_ui:
        warns += lint_ui(spec, anims, raster)
    if is_vfx:
        warns += lint_vfx(spec, pal, anims, frames_by_anim, raster, flat)
    for hook in LINT_HOOKS:
        warns += hook(spec, pal, anims, frames_by_anim, raster)
    return warns


def lint_character(spec, anims, raster):
    warns = []
    ch = spec["character"]
    genre, role = ch.get("genre", "platformer"), ch.get("role", "player")
    if genre not in GENRES:
        return [f"character: unknown genre '{genre}' ({', '.join(GENRES)})"]
    names = list(anims)

    def has(*words):
        return [an for an in names if any(w in an for w in words)]
    needs = GENRE_NEEDS[genre] if role == "player" else \
        [("idle", "guard"), ("walk", "run", "move", "jump", "hop", "fly"), ("hurt", "hit", "damage", "death", "die")]
    for group in needs:
        if group[0] == "hurt" and (spec.get("effects") or {}).get("flash"):
            continue
        if not has(*group):
            warns.append(f"{genre}: no '{group[0]}' animation (or {', '.join(group[1:]) or 'equivalent'}); "
                         f"a {genre} {role} needs it")
    for an in has("attack", "slash", "punch", "kick", "shoot", "jump", "dash", "combo"):
        a = anims[an]
        if a.get("frames", 1) < 2 or "land" in an or "fall" in an:
            continue
        durs = anim_durations(a)
        widths = [(b[2] - b[0]) if b else 0 for b in (_alpha_bbox(f) for f in raster[an])]
        strike = 1 + widths[1:].index(max(widths[1:])) if "jump" not in an and "dash" not in an else 1
        if isinstance(ch.get("strike_frame"), dict) and an in ch["strike_frame"]:
            strike = int(ch["strike_frame"][an])
        t = sum(durs[:strike])
        if role == "player" and t > 120:
            warns.append(f"{an}: the player's action reaches its strike pose after {t} ms; respond on the first frame "
                         "(<= 120 ms) and keep long anticipation for enemies")
        if role == "enemy" and any(w in an for w in ("attack", "slash", "punch", "kick", "shoot")) and t < 200:
            warns.append(f"{an}: an enemy attack telegraphs for only {t} ms; give it 200+ ms of readable wind-up")
    followers = [pp["id"] for pp in spec["parts"] if any(w in pp["id"] for w in FOLLOW_WORDS)]
    if followers and not any("delay" in json.dumps((a.get("tracks") or {}).get(f, {}))
                             for a in anims.values() for f in followers):
        warns.append(f"character: {', '.join(followers)} never lag behind the body; add \"delay\": 1 to their tracks")
    if genre == "topdown":
        for grp, label in ((("down", "front", "south"), "down/front"), (("up", "back", "north"), "up/back"),
                           (("side", "right", "left", "east", "west"), "side")):
            if not has(*grp):
                warns.append(f"topdown: no {label} view; draw at least down, up and side")
    if genre == "isometric" and not any("shadow" in pp["id"] for pp in spec["parts"]):
        warns.append("isometric: add a soft oval shadow under the feet so the tile under the character reads")
    if genre == "brawler" and len(has("attack", "punch", "kick", "combo", "jab", "hook")) < 3:
        warns.append("brawler: give the character a 3-hit combo (attack1, attack2, attack3)")
    if genre == "mobile":
        for an in has("jump", "land", "bounce", "hop"):
            trk = json.dumps(anims[an].get("tracks") or {})
            if '"sx"' not in trk and '"sy"' not in trk:
                warns.append(f"{an}: squash on contact and stretch on take-off (sx/sy) so touch controls feel elastic")
    if any(w in pp["id"] for pp in spec["parts"] for w in EQUIP_WORDS) and not spec.get("layers") \
            and ch.get("equipment", True) and role == "player":
        warns.append("character: if gear can change, list it in 'layers' to export synced equipment sheets; "
                     "set character.equipment: false otherwise")
    return warns


def lint_ui(spec, anims, raster):
    warns = []
    ui = spec["ui"]
    sc = raster_scale(spec)
    if not spec.get("drop_shadow") and not spec.get("outline") and ui.get("role") != "fill" and \
            not any(s.get("stroke") for p in spec["parts"] for s in p.get("shapes") or []):
        warns.append("ui: no outline, stroke or drop_shadow; give panels and buttons a dark edge or a shadow so they "
                     "read over any background")
    states = {an: raster[an][0] for an in raster if an in STATE_NAMES}
    if "normal" in states:
        ln, sn = _stats(states["normal"])
        for need in ("hover", "pressed"):
            if need not in states and len(states) > 1:
                warns.append(f"ui: button has no '{need}' state")
        if "hover" in states and _stats(states["hover"])[0] < ln:
            warns.append("ui: 'hover' is darker than 'normal'; make it one step brighter")
        if "pressed" in states and _stats(states["pressed"])[0] > ln + 0.02:
            warns.append("ui: 'pressed' is brighter than 'normal'; press it down and darken it")
        if "disabled" in states and _stats(states["disabled"])[1] > sn * 0.8:
            warns.append("ui: 'disabled' is still saturated; grey it out")
    for an, a in anims.items():
        if any(w in an for w in TRANSITION_WORDS):
            durs = anim_durations(a)
            if len(durs) > 8 or sum(durs) > 200:
                warns.append(f"{an}: transitions read snappy in 4-8 frames and <= 200 ms ({len(durs)} frames, "
                             f"{sum(durs)} ms now)")
    if any(w in spec["name"] for w in ("cursor", "selector", "pointer")) and \
            not any(a.get("frames", 1) > 1 and a.get("loop", True) for a in anims.values()):
        warns.append("ui: a cursor/selector should loop a bob or blink so the eye finds it")
    if sc and spec.get("nine_slice"):
        l, t, r, b = spec["nine_slice"]
        w, h = spec["size"]
        if l + r >= w or t + b >= h:
            warns.append("ui: nine_slice borders leave no stretchable centre")
    return warns


def lint_vfx(spec, pal, anims, frames_by_anim, raster, flat):
    warns = []
    vfx = spec["vfx"]
    energy = vfx.get("energy", vfx.get("blend") == "additive")
    if energy and spec.get("outline"):
        warns.append("vfx: energy effects (light, fire, magic) read better without a dark outline")
    if energy and not any(min(c) >= 225 for c in flat) and not any(
            min(cc[:3]) >= 225 for frs in frames_by_anim.values() for f in frs for s in vc.walk_shapes(f)
            for cc in vc.paint_colors(s.fill)):
        warns.append("vfx: no white-hot core; the most intense point should be (near) white, then saturated colours")
    for an, a in anims.items():
        frs = raster[an]
        if len(frs) < 3:
            continue
        durs = anim_durations(a)
        impact = vfx.get("impact") or any(w in an or w in spec["name"] for w in IMPACT_WORDS)
        if impact and not a.get("loop", True):
            if durs[0] > durs[-1]:
                warns.append(f"{an}: fast-in, slow-out: early frames should be shorter than late ones")
            areas = [_area(f) for f in frs]
            peak = max(areas) or 1
            if areas[0] < 0.2 * peak:
                warns.append(f"{an}: frame 0 is tiny; impacts start on a big flash with no anticipation")
            if areas[min(2, len(areas) - 1)] < 0.75 * peak and areas.index(peak) > 2:
                warns.append(f"{an}: reach ~75% of the full size by frame 2")
            if areas[-1] > 0.25 * peak:
                warns.append(f"{an}: the last frame still holds {areas[-1] / peak:.0%} of the peak; erode or fade it out")
    return warns


# ============================================================================= render

def render_layers(spec, pal, anims, sc, out_dir, frames_meta):
    out = []
    for ln, members in (spec.get("layers") or {}).items():
        fba = {an: anim_frame_nodes(spec, pal, a, only=set(members)) for an, a in anims.items()}
        cw, ch = cell_size(spec)
        PW, PH = cell_px(spec, sc)
        raster = {an: [vc.rasterize(f, cw, ch, PW, PH) for f in frs] for an, frs in fba.items()}
        meta = dict(frames_meta, layer_of=spec["name"], layer=ln)
        png, _ = write_sheet(f"{spec['name']}_{ln}", raster, anims, out_dir, PW, PH, meta)
        out.append(png)
    return out


def sheet_meta(spec, sc):
    meta = {"design": {"size": cell_size(spec), "scale": sc}, "svg": {"frames_dir": "svg"},
            "_spec_events": spec.get("events")}
    if spec.get("_style"):
        meta["style"] = style_name(spec["_style"])
    if spec_role(spec):
        meta["role"] = spec_role(spec)
    if spec.get("unity"):
        u = dict(spec["unity"])
        if "ppu" in u:
            u["ppu"] = float(u["ppu"]) * sc
        meta["unity"] = u
    for k in ("ui", "vfx", "background", "character"):
        if spec.get(k):
            meta[k] = spec[k]
    if spec.get("nine_slice"):
        l, t, r, b = spec["nine_slice"]
        ml, mt, mr, mb = margins(spec)
        L, T, R, B = [int(round(v * sc)) for v in (l + ml, t + mt, r + mr, b + mb)]
        meta["unity_border_LBRT"] = [L, B, R, T]
        meta["godot_patch_margins"] = {"left": L, "top": T, "right": R, "bottom": B}
    return meta


def render(spec_path, out_dir=None, write_frames=False, zoom=None, normals=None):
    spec = load_spec(spec_path)
    if normals:
        spec["normal_map"] = spec.get("normal_map") or True
    validate(spec)
    _NORMALS[0] = normal_opts(spec)
    try:
        return _render(spec, spec_path, out_dir, write_frames, zoom)
    finally:
        _NORMALS[0] = None


def _render(spec, spec_path, out_dir, write_frames, zoom):
    name = spec["name"]
    out_dir = out_dir or os.path.join(os.path.dirname(os.path.abspath(spec_path)), f"{name}_out")
    os.makedirs(out_dir, exist_ok=True)
    gb = generator_block(spec)
    if gb:
        before = _json_stamps(out_dir)
        res = GENERATOR_BLOCKS[gb][1](spec, out_dir, zoom, HELPERS)
        stamp_mobile(out_dir, before, spec)
        return res
    if spec.get("tileset"):
        import vfenv
        before = _json_stamps(out_dir)
        res = vfenv.render_tileset(spec, out_dir, zoom, HELPERS)
        stamp_mobile(out_dir, before, spec)
        return res
    pal = build_palette(spec.get("palette"))
    anims = resolve_animations(spec)
    skip = set()
    for members in (spec.get("layers") or {}).values():
        skip |= set(members)
    skip -= set((spec.get("layers") or {}).get("shadow", [])) & set()  # shadows also leave the base sheet
    frames_by_anim = {an: anim_frame_nodes(spec, pal, a, skip=skip or None) for an, a in anims.items()}
    full_by_anim = frames_by_anim if not skip else {an: anim_frame_nodes(spec, pal, a) for an, a in anims.items()}
    if spec.get("background"):
        import vfenv
        frames_by_anim = vfenv.apply_background(spec, pal, frames_by_anim)
        full_by_anim = frames_by_anim
    cw, ch = cell_size(spec)
    sc = raster_scale(spec)
    PW, PH = cell_px(spec, sc)
    raster = {an: [vc.rasterize(f, cw, ch, PW, PH) for f in frs] for an, frs in frames_by_anim.items()}
    meta = sheet_meta(spec, sc)
    png, states = write_sheet(name, raster, anims, out_dir, PW, PH, meta)
    vec = write_vectors(name, frames_by_anim, anims, out_dir, cw, ch, PW, PH, write_frames=True)
    gifs = write_gifs(name, {an: [vc.rasterize(f, cw, ch, PW, PH) for f in frs] for an, frs in full_by_anim.items()}
                      if skip else raster, anims, out_dir)
    variants = build_variants(spec, pal, frames_by_anim, anims, skip)
    var_raster = {}
    for vn, fba in variants.items():
        vr = {an: [vc.rasterize(f, cw, ch, PW, PH) for f in frs] for an, frs in fba.items()}
        var_raster[vn] = vr
        write_sheet(f"{name}_{vn}", vr, anims, out_dir, PW, PH, dict(meta, variant_of=name))
        write_vectors(f"{name}_{vn}", fba, anims, out_dir, cw, ch, PW, PH, write_frames=True)
    layers = render_layers(spec, pal, anims, sc, out_dir, meta)
    extra = []
    for es in spec.get("export_scales") or []:
        es = float(es)
        if abs(es - sc) < 1e-9:
            continue
        sub = os.path.join(out_dir, f"x{es:g}")
        os.makedirs(sub, exist_ok=True)
        EW, EH = cell_px(spec, es)
        er = {an: [vc.rasterize(f, cw, ch, EW, EH) for f in frs] for an, frs in frames_by_anim.items()}
        p, _ = write_sheet(name, er, anims, sub, EW, EH, sheet_meta(spec, es))
        extra.append(p)
    if write_frames:
        fd = os.path.join(out_dir, "frames")
        os.makedirs(fd, exist_ok=True)
        for an, frs in raster.items():
            for k, f in enumerate(frs):
                f.save(os.path.join(fd, f"{name}_{an}_{k}.png"))
    border = None
    if spec.get("nine_slice"):
        l, t, r, b = spec["nine_slice"]
        ml, mt, mr, mb = margins(spec)
        border = [int(round(v * sc)) for v in (l + ml, t + mt, r + mr, b + mb)]
    prev_src = raster if not skip else {an: [vc.rasterize(f, cw, ch, PW, PH) for f in frs]
                                        for an, frs in full_by_anim.items()}
    preview = write_preview(name, prev_src, var_raster, border, out_dir, PW, PH, zoom)
    warns = lint(spec, pal, anims, frames_by_anim, raster)
    result = {"name": name, "sheet": png, "json": png[:-4] + ".json", "svg": vec, "states": states, "gifs": gifs,
            "preview": preview, "variants": list(variants), "layers": layers, "exports": extra,
            "cell_px": [PW, PH], "lint": warns}
    for hook in RENDER_HOOKS:
        hook(spec, pal, anims, frames_by_anim, out_dir, sc, result)
    return result


def render_lint_only(spec_path):
    spec = load_spec(spec_path)
    validate(spec)
    if generator_block(spec) or spec.get("tileset"):
        return []
    pal = build_palette(spec.get("palette"))
    anims = resolve_animations(spec)
    fba = {an: anim_frame_nodes(spec, pal, a) for an, a in anims.items()}
    cw, ch = cell_size(spec)
    PW, PH = cell_px(spec)
    raster = {an: [vc.rasterize(f, cw, ch, PW, PH) for f in frs] for an, frs in fba.items()}
    return lint(spec, pal, anims, fba, raster)


class _Helpers:
    """What kit modules (interiors, scenery, actors, UI, magic) use from the core."""
    VERSION = VERSION
    SpecError = SpecError
    build_palette = staticmethod(build_palette)
    color = staticmethod(color)
    paint = staticmethod(paint)
    build_shape = staticmethod(build_shape)
    write_sheet = staticmethod(write_sheet)
    write_vectors = staticmethod(write_vectors)
    write_gifs = staticmethod(write_gifs)
    write_preview = staticmethod(write_preview)
    anim_durations = staticmethod(anim_durations)
    frame_nodes = staticmethod(frame_nodes)
    anim_frame_nodes = staticmethod(anim_frame_nodes)
    resolve_animations = staticmethod(resolve_animations)
    track_value = staticmethod(track_value)
    margins = staticmethod(margins)
    cell_size = staticmethod(cell_size)

    @staticmethod
    def normal_map():
        """Normal-map options of the spec being rendered (None: no normal maps)."""
        return _NORMALS[0]


HELPERS = _Helpers()

# kit modules register their generator blocks / shapes when present
LINT_HOOKS = []    # fn(spec, pal, anims, frames_by_anim, raster) -> [warnings]
RENDER_HOOKS = []  # fn(spec, pal, anims, frames_by_anim, out_dir, scale, result) -> None (extra outputs)
SCENE_HOOKS = []   # fn([(spec, result), ...]) -> [warnings] across specs rendered together

for _mod in ("vfenv", "vfgen", "vfkit", "vfinterior", "vfscene", "vfactor", "vfui", "vfmagic", "vfcards"):
    try:
        _m = __import__(_mod)
    except ModuleNotFoundError as _e:
        if _e.name != _mod:
            raise
    else:
        if hasattr(_m, "register"):
            _m.register(sys.modules[__name__])


# ============================================================================= CLI

def list_templates():
    return sorted(os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(EXAMPLES_DIR, "*.json")))


def write_template(kind, out):
    src = os.path.join(EXAMPLES_DIR, f"{kind}.json")
    if not os.path.exists(src):
        raise SpecError(f"unknown template '{kind}'. Available: {', '.join(list_templates())}")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(src, encoding="utf-8") as f:
        spec = json.load(f)
    spec["name"] = os.path.splitext(os.path.basename(out))[0].replace(" ", "_")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(spec, f, indent=2, ensure_ascii=False)
    return out


def install_unity(project):
    assets = os.path.join(project, "Assets")
    if not os.path.isdir(assets):
        raise SpecError(f"'{project}' has no Assets folder; give the root of a Unity project")
    dst = os.path.join(assets, "VectorForge")
    copied = []
    for rel in ("Editor", "Runtime", "Shaders"):
        src = os.path.join(UNITY_DIR, rel)
        if not os.path.isdir(src):
            continue
        d = os.path.join(dst, rel)
        os.makedirs(d, exist_ok=True)
        for fp in glob.glob(os.path.join(src, "*")):
            shutil.copy2(fp, d)
            copied.append(os.path.join(d, os.path.basename(fp)))
    return copied


def _print(obj):
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="vectorforge", description="Vector game art from JSON specs (SVG + PNG).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("render", help="render one or more specs")
    r.add_argument("specs", nargs="+")
    r.add_argument("--out")
    r.add_argument("--frames", action="store_true", help="also write one PNG per frame")
    r.add_argument("--zoom", type=int)
    r.add_argument("--normals", action="store_true", help="also write normal maps for 2D lights (<name>_sheet_normal.png)")
    li = sub.add_parser("lint", help="check a spec against the quality rules")
    li.add_argument("specs", nargs="+")
    t = sub.add_parser("template", help="copy an example spec")
    t.add_argument("kind", nargs="?")
    t.add_argument("out", nargs="?")
    t.add_argument("--list", action="store_true")
    sub.add_parser("palettes", help="list palettes")
    rp = sub.add_parser("ramp", help="print a hue-shifted ramp")
    rp.add_argument("base")
    rp.add_argument("--steps", type=int, default=5)
    v = sub.add_parser("vectorize", help="trace a picture into a vector spec")
    v.add_argument("image")
    v.add_argument("out")
    v.add_argument("--colors", type=int, default=8)
    v.add_argument("--size", type=float, default=64)
    u = sub.add_parser("install-unity", help="copy the Unity importer and components into a project")
    u.add_argument("project")
    au = sub.add_parser("audit", help="check a whole asset folder against the game style (world scale, sizes)")
    au.add_argument("folder")
    au.add_argument("--style", help="game_style.json (default: found in the folder or above)")
    au.add_argument("--strict", action="store_true", help="exit with status 1 when problems are found")
    k = sub.add_parser("kit", help="build a chibi kit character spec")
    k.add_argument("out", nargs="?")
    k.add_argument("--preset")
    k.add_argument("--list", action="store_true")
    for opt in ("head", "top", "body", "arms", "legs", "weapon", "shield", "primary", "secondary", "metal", "skin",
                "hair", "role"):
        k.add_argument(f"--{opt}")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "render":
            specs = []
            for s in a.specs:
                specs.extend(sorted(glob.glob(s)) or [s])
            results = []
            for s in specs:
                out = a.out
                if out and len(specs) > 1:
                    out = os.path.join(a.out, load_spec(s).get("name", os.path.splitext(os.path.basename(s))[0]))
                results.append(render(s, out, a.frames, a.zoom, a.normals))
            if len(specs) > 1:
                pairs = [(load_spec(s), r) for s, r in zip(specs, results)]
                for hook in SCENE_HOOKS:
                    for w in hook(pairs):
                        results.append({"scene_lint": w})
            _print(results if len(results) > 1 else results[0])
        elif a.cmd == "lint":
            out = {}
            for s in a.specs:
                for p in sorted(glob.glob(s)) or [s]:
                    out[p] = render_lint_only(p)
            _print(out)
        elif a.cmd == "template":
            if a.list or not a.kind:
                print("\n".join(list_templates()))
            else:
                print(write_template(a.kind, a.out or f"{a.kind}.json"))
        elif a.cmd == "palettes":
            for nm, cols in PALETTES.items():
                print(nm + ": " + " ".join(f"{k}={c}" for k, c in zip(HEX_KEYS, cols)))
            for nm, cols in NAMED_PALETTES.items():
                print(nm + ": " + " ".join(f"{k}={c}" for k, c in cols.items()))
        elif a.cmd == "ramp":
            base = vc.parse_hex(a.base)
            print(" ".join(vc.to_hex(c) for c in vc.hue_shift_ramp(base, a.steps)))
        elif a.cmd == "vectorize":
            import vftrace
            print(vftrace.vectorize_to_spec(a.image, a.out, a.colors, a.size))
        elif a.cmd == "install-unity":
            _print(install_unity(a.project))
        elif a.cmd == "audit":
            report, n = audit(a.folder, a.style)
            print("\n".join(report))
            if n and a.strict:
                return 1
        elif a.cmd == "kit":
            import vfkit
            if a.list:
                print(vfkit.describe())
            else:
                opts = {k_: getattr(a, k_) for k_ in ("head", "top", "body", "arms", "legs", "weapon", "shield",
                                                       "primary", "secondary", "metal", "skin", "hair", "role")
                        if getattr(a, k_)}
                print(vfkit.write_kit_spec(a.out or "kit.json", a.preset, opts))
    except SpecError as e:
        print(f"SPEC ERROR: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
