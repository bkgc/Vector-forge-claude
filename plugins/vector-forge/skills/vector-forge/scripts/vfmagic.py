"""VectorForge magic VFX generator: the `"magic"` spec block, drawn in vectors.

A "magic" block lists effects. Each effect is drawn once as a set of glowing marks (discs, tapered strokes,
diamonds, bars) with a brightness each; then every element colours the same marks with its own ramp, from a
dark tint to a white-hot core. So every element row has the same timing and silhouette, as in a spell pack.

The brightness of a mark falls off from its centre. Where SpriteForge rounds that brightness to the nearest
ramp step pixel by pixel, VectorForge cuts each mark into nested shapes, one per ramp step (the outline where
its brightness crosses that step's threshold), and stacks the steps from dark to bright. The result has the
same banded, cel-shaded glow, but every band is a vector path: it stays sharp at any size and exports as SVG.

Two kinds of effect, with the same names, phases and tags as SpriteForge:

* one-shot styles (pinwheel, burst, beam): build-up, peak and dissipate in one clip. Tags are named by
  element ("fire", "ice"...), one row each, so Unity gets one clip per element.
* phased styles (vortex, portal, projectile): an intro that plays once, a loop that repeats while the spell
  lives, and an end (impact for projectiles). Tags are "<element>_initial", "<element>_loop" and
  "<element>_end" / "<element>_impact"; the Unity importer chains initial into loop.

Outputs per effect: the PNG sheet and JSON at `scale` (and each of `export_scales` under x<N>/), the vector
atlas `<name>_<id>_sheet.svg`, one self-playing SVG per tag, and a GIF with every element side by side.
"""
from __future__ import annotations

import math
import os
import random

from PIL import Image, ImageChops

import vfcore as vc

VF = None

ELEMENTS = {
    "fire":   ["#3d0c1c", "#8c1d2e", "#d6403a", "#f5803a", "#ffc65c", "#fff3c4"],
    "arcane": ["#1f0f4d", "#4a1ea6", "#8838ec", "#c467f2", "#f0a6ff", "#fff0ff"],
    "ice":    ["#0b1a4f", "#1550b8", "#2b8cf2", "#68cfff", "#b6f1ff", "#ffffff"],
    "nature": ["#0b2b1b", "#14653a", "#2ca84a", "#7dd94b", "#c6f57c", "#f4ffd9"],
    "earth":  ["#2b140c", "#6c3a1e", "#a9622d", "#d9954e", "#f2c58b", "#fff1d6"],
    "wind":   ["#25252e", "#55555f", "#8f8f99", "#c9c9d1", "#efeff4", "#ffffff"],
    "spirit": ["#2a1631", "#5d3466", "#91608f", "#c08f95", "#e8bf9f", "#fff0dc"],
    "blood":  ["#26050f", "#6b0d2b", "#b81b3c", "#f04a4a", "#ff9e5c", "#fff0b8"],
    "void":   ["#160a2b", "#36145c", "#5d2a91", "#6a55c2", "#7d8be0", "#c9d4ff"],
    # extra presets, not in the default set
    "holy":      ["#3d2a05", "#8a5a0a", "#e0961a", "#ffc93c", "#ffe98a", "#ffffff"],
    "lightning": ["#0f1a3d", "#2a3fa6", "#4f7cff", "#8fc2ff", "#d6f0ff", "#ffffff"],
    "poison":    ["#1a2408", "#3f5c0f", "#6f9e14", "#a8d62a", "#e0f56b", "#fbffd1"],
}
DEFAULT_ELEMENTS = ["fire", "arcane", "ice", "nature", "earth", "wind", "spirit", "blood", "void"]

ONE_SHOT, PHASED = "one_shot", "phased"
STYLES = {
    # style: (kind, default cell size, default frames or phases, default fps, end phase name)
    "pinwheel":   (ONE_SHOT, 64, 17, 15, None),
    "burst":      (ONE_SHOT, 64, 17, 15, None),
    "beam":       (ONE_SHOT, 48, 16, 14, None),
    "vortex":     (PHASED, 64, {"initial": 3, "loop": 12, "end": 4}, 12, "end"),
    "portal":     (PHASED, 64, {"initial": 3, "loop": 12, "end": 5}, 12, "end"),
    "projectile": (PHASED, 32, {"initial": 2, "loop": 8, "impact": 7}, 12, "impact"),
}
EFFECT_KEYS = {"id", "style", "size", "frames", "phases", "fps", "seed", "elements"}
MAGIC_KEYS = {"elements", "effects", "ppu", "gif"}
THRESHOLDS = [0.10, 0.24, 0.40, 0.56, 0.72, 0.88]



SPEC_KEYS = ("name", "magic", "palette", "scale", "export_scales", "zoom", "description")
DEFAULT_SCALE = 2
BG = (22, 22, 30, 255)


# ----------------------------------------------------------------------------------------------- validation

def _hex(c):
    if not (isinstance(c, str) and c.startswith("#") and len(c) in (4, 7)):
        return None
    try:
        h = c[1:]
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (255,)
    except ValueError:
        return None


def _elements(spec_list, col):
    """Resolve an element list: preset names, "all", or {"name", "ramp": [3-8 colours dark->light]}."""
    if spec_list is None:
        spec_list = DEFAULT_ELEMENTS
    if spec_list == "all":
        spec_list = list(ELEMENTS)
    if not isinstance(spec_list, list) or not spec_list:
        raise ValueError("'magic.elements' must be a list of element names (e.g. [\"fire\", \"ice\"]), "
                         "\"all\", or objects {\"name\": \"acid\", \"ramp\": [3-8 colours, dark to light]}")
    out = []
    for e in spec_list:
        if isinstance(e, str):
            if e not in ELEMENTS:
                raise ValueError(f"unknown element '{e}' in 'elements'; presets: {', '.join(ELEMENTS)}, "
                                 "or give {\"name\": ..., \"ramp\": [...]}")
            out.append((e, [_hex(c) for c in ELEMENTS[e]]))
        elif isinstance(e, dict) and set(e) <= {"name", "ramp"}:
            nm, ramp = e.get("name"), e.get("ramp")
            if not nm or not isinstance(nm, str) or not all(ch.isalnum() or ch in "-_" for ch in nm):
                raise ValueError("custom element needs a 'name' of letters, digits, '-' or '_'")
            if not isinstance(ramp, list) or not 3 <= len(ramp) <= 8:
                raise ValueError(f"element '{nm}': 'ramp' must list 3-8 colours from dark to light")
            cols = []
            for c in ramp:
                rgba = _hex(c) if isinstance(c, str) and c.startswith("#") else None
                if rgba is None:
                    try:
                        rgba = col(c)
                    except Exception:
                        raise ValueError(f"element '{nm}': bad colour {c!r} (use #hex or a palette key)")
                cols.append(tuple(rgba))
            out.append((nm, cols))
        else:
            raise ValueError(f"bad element {e!r}: use a preset name or {{\"name\", \"ramp\"}}")
    names = [n for n, _ in out]
    if len(set(names)) != len(names):
        raise ValueError("element names must be unique")
    return out


def _effect(e, base_elements, col):
    if not isinstance(e, dict):
        raise ValueError("each entry of 'magic.effects' must be an object like {\"id\": \"nova\", \"style\": \"pinwheel\"}")
    bad = set(e) - EFFECT_KEYS
    if bad:
        raise ValueError(f"unknown key(s) {sorted(bad)} in magic effect; allowed: {sorted(EFFECT_KEYS)}")
    style = e.get("style")
    if style not in STYLES:
        raise ValueError(f"magic effect 'style' must be one of {', '.join(STYLES)}")
    kind, size, frames, fps, end = STYLES[style]
    eid = e.get("id", style)
    if not isinstance(eid, str) or not eid or not all(ch.isalnum() or ch in "-_" for ch in eid):
        raise ValueError("magic effect 'id' must be letters, digits, '-' or '_'")
    S = e.get("size", size)
    if not isinstance(S, int) or not 16 <= S <= 128:
        raise ValueError(f"effect '{eid}': 'size' must be an integer 16-128 (square cell in pixels)")
    fps_v = e.get("fps", fps)
    if not isinstance(fps_v, (int, float)) or not 1 <= fps_v <= 60:
        raise ValueError(f"effect '{eid}': 'fps' must be 1-60")
    out = {"id": eid, "style": style, "kind": kind, "S": S, "fps": fps_v, "seed": e.get("seed", 7), "end": end}
    if kind == ONE_SHOT:
        if "phases" in e:
            raise ValueError(f"effect '{eid}': '{style}' is one-shot; use 'frames', not 'phases'")
        n = e.get("frames", frames)
        if not isinstance(n, int) or not 4 <= n <= 32:
            raise ValueError(f"effect '{eid}': 'frames' must be 4-32 (build-up, peak and dissipate in one clip)")
        out["frames"] = n
    else:
        if "frames" in e:
            raise ValueError(f"effect '{eid}': '{style}' has phases; set 'phases': "
                             f"{{\"initial\": n, \"loop\": n, \"{end}\": n}} instead of 'frames'")
        ph = dict(frames)
        given = e.get("phases", {})
        if not isinstance(given, dict) or set(given) - set(ph):
            raise ValueError(f"effect '{eid}': 'phases' takes {sorted(ph)}")
        ph.update(given)
        for k, v in ph.items():
            lo = 4 if k == "loop" else 1
            if not isinstance(v, int) or not lo <= v <= 24:
                raise ValueError(f"effect '{eid}': phase '{k}' must have {lo}-24 frames")
        out["phases"] = ph
    out["elements"] = _elements(e["elements"], col) if "elements" in e else base_elements
    return out


def _parse(spec, col):
    m = spec["magic"]
    if not isinstance(m, dict):
        raise ValueError("'magic' must be an object: {\"elements\": [...], \"effects\": [{\"style\": \"pinwheel\"}]}")
    bad = set(m) - MAGIC_KEYS
    if bad:
        raise ValueError(f"unknown key(s) {sorted(bad)} in 'magic'; allowed: {sorted(MAGIC_KEYS)}")
    els = _elements(m.get("elements"), col)
    effs = m.get("effects")
    if not isinstance(effs, list) or not effs:
        raise ValueError("'magic.effects' must list at least one effect, e.g. [{\"style\": \"pinwheel\"}]")
    effects = [_effect(e, els, col) for e in effs]
    ids = [e["id"] for e in effects]
    if len(set(ids)) != len(ids):
        raise ValueError("magic effect ids must be unique (give two effects of one style different 'id's)")
    ppu = m.get("ppu", 32)
    if not isinstance(ppu, (int, float)) or ppu <= 0:
        raise ValueError("'magic.ppu' must be a positive number (Unity pixels per design unit; the sheet gets ppu x scale)")
    return {"elements": els, "effects": effects, "ppu": ppu, "gif": m.get("gif", True)}



def _palette(spec, H):
    return H.build_palette(spec.get("palette") or "forge")


def _check_top(spec):
    for k in spec:
        if k not in SPEC_KEYS and not k.startswith("_"):
            raise ValueError(f"magic spec: unknown top-level key '{k}' ({', '.join(SPEC_KEYS)})")
    sc = spec.get("scale", DEFAULT_SCALE)
    if not isinstance(sc, (int, float)) or isinstance(sc, bool) or not 1 <= sc <= 8:
        raise ValueError("scale: the raster size per design unit, 1..8 (2 draws a 64-unit cell at 128x128 px)")
    es = spec.get("export_scales") or []
    if not isinstance(es, list) or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and 1 <= v <= 8
                                           for v in es):
        raise ValueError("export_scales: a list of extra sizes 1..8, e.g. [1, 4]")


def validate(spec, H):
    try:
        _check_top(spec)
        pal = _palette(spec, H)
        _parse(spec, lambda c: H.color(pal, c))
    except H.SpecError:
        raise
    except (ValueError, TypeError, KeyError) as e:
        raise H.SpecError(str(e))


# ------------------------------------------------------------------------------------------ brightness marks

Q = 0.25  # stroke widths step in quarter design units along a taper


def _disc_r(r, val, th, falloff):
    """Radius inside which a disc of brightness val * (1 - falloff * d^2 / r^2) reaches th."""
    if val < th or r <= 0:
        return 0.0
    if falloff <= 0:
        return r
    return r * math.sqrt(min(1.0, (1 - th / val) / falloff))


class Field:
    """The vector twin of SpriteForge's brightness field: the same drawing calls, kept as marks.

    Each mark has a brightness that falls off from its centre. `levels(thresholds)` turns the marks into one
    path per ramp step: the region where the brightest mark reaches that step. Paths are unions of convex
    pieces wound one way, so they fill correctly with the nonzero rule in the rasteriser and in SVG.
    """

    def __init__(self, W, H=None):
        self.W, self.H = W, H or W
        self.marks = []  # ("disc"|"stroke"|"diamond"|"rect"|"ellipse"|"hole", ...)

    def put(self, x, y, val):
        if val > 0:
            self.marks.append(("rect", int(x), int(y), int(x) + 1, int(y) + 1, val))

    def disc(self, cx, cy, r, val, falloff=0.55):
        if r <= 0 or val <= 0:
            return
        if r < 0.75:
            self.put(cx, cy, val)
            return
        self.marks.append(("disc", cx, cy, r, val, falloff))

    def stroke(self, pts, w0, w1, v0, v1, falloff=0.35):
        """Polyline whose width and brightness go from (w0, v0) at the start to (w1, v1) at the end."""
        if len(pts) >= 2:
            self.marks.append(("stroke", [tuple(p) for p in pts], w0, w1, v0, v1, falloff))

    def diamond(self, cx, cy, r, val):
        if r > 0 and val > 0:
            self.marks.append(("diamond", cx, cy, r, val))

    def rect(self, x0, y0, x1, y1, val):
        if x1 > x0 and y1 > y0 and val > 0:
            self.marks.append(("rect", x0, y0, x1, y1, val))

    def ellipse(self, cx, cy, rx, ry, val):
        """Flat ellipse at one brightness (the beam's ground flare)."""
        if rx > 0 and ry > 0 and val > 0:
            self.marks.append(("ellipse", cx, cy, rx, ry, val))

    def hole(self, cx, cy, rx, ry, cap):
        """Dims everything drawn so far inside the ellipse to at most `cap` (a dark eye)."""
        self.marks.append(("hole", cx, cy, rx, ry, cap))

    # --------------------------------------------------------------------------------------- geometry

    @staticmethod
    def _pieces(m, th):
        """("fill", path) and ("line", path, width) items covering where mark m reaches brightness th."""
        kind = m[0]
        if kind == "disc":
            _, cx, cy, r, val, fo = m
            rr = _disc_r(r, val, th, fo)
            return [("fill", vc.p_ellipse(cx, cy, rr))] if rr > 0.05 else []
        if kind == "rect":
            _, x0, y0, x1, y1, val = m
            return [("fill", vc.p_polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]))] if val >= th else []
        if kind == "ellipse":
            _, cx, cy, rx, ry, val = m
            return [("fill", vc.p_ellipse(cx, cy, rx, ry))] if val >= th else []
        if kind == "diamond":
            _, cx, cy, r, val = m
            if val < th:
                return []
            d = min(r, r * (1 - th / val) / 0.15)
            if d <= 0.05:
                return []
            return [("fill", vc.p_polygon([(cx + d, cy), (cx, cy + d), (cx - d, cy), (cx, cy - d)]))]
        if kind == "stroke":
            return Field._stroke_pieces(m, th)
        return []

    @staticmethod
    def _stroke_pieces(m, th):
        """The stroke as runs of round-capped lines; the width steps in quarter units along the taper."""
        _, pts, w0, w1, v0, v1, fo = m
        segs = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])]
        total = sum(segs) or 1.0
        samples = []  # (x, y, radius at this threshold, brightness)
        acc = 0.0
        last = len(segs) - 1
        for j, ((a, b), L) in enumerate(zip(zip(pts, pts[1:]), segs)):
            steps = max(1, int(math.ceil(L / 2.5)))
            for k in range(steps + (1 if j == last else 0)):
                f = k / steps
                s = (acc + L * f) / total
                w = w0 + (w1 - w0) * s
                v = v0 + (v1 - v0) * s
                r = _disc_r(w / 2, v, th, fo) if w / 2 >= 0.375 else (0.5 if v >= th else 0.0)
                samples.append((round(a[0] + (b[0] - a[0]) * f, 1), round(a[1] + (b[1] - a[1]) * f, 1), r, v))
            acc += L
        # where the brightness crosses the threshold between two samples, add a thin tip at the crossing
        pts2 = []
        for i, (x, y, r, v) in enumerate(samples):
            if i and (r > 0) != (samples[i - 1][2] > 0):
                px, py, pr, pv = samples[i - 1]
                t = (pv - th) / (pv - v) if pv != v else 0.5
                t = min(1.0, max(0.0, t))
                pts2.append((px + (x - px) * t, py + (y - py) * t, Q / 2))
            pts2.append((x, y, r))
        runs, cur, cw = [], [], None
        for x, y, r in pts2:
            wq = max(Q, round(2 * r / Q) * Q) if r > 0 else 0.0
            if wq != cw:
                if cur and cw:
                    runs.append((cur + [(x, y)] if wq else cur, cw))
                cur = [cur[-1], (x, y)] if (cur and wq and cw) else [(x, y)]
                cw = wq
            else:
                cur.append((x, y))
        if cur and cw:
            runs.append((cur, cw))
        out = []
        for line, w in runs:
            if len(line) == 1 or all(p == line[0] for p in line):
                out.append(("fill", vc.p_ellipse(line[0][0], line[0][1], w / 2)))
            else:
                out.append(("line", vc.p_polygon(line, closed=False), w))
        return out

    def levels(self, thresholds):
        """One entry per ramp step: (items drawn whole, items dimmed by a hole, hole ellipse or None)."""
        holes = [i for i, m in enumerate(self.marks) if m[0] == "hole"]
        out = []
        for k, th in enumerate(thresholds):
            before, after, hole = [], [], None
            cut = holes[-1] if holes else -1
            for i, m in enumerate(self.marks):
                if m[0] == "hole":
                    continue
                for p in self._pieces(m, th):
                    (before if i < cut else after).append(p)
            if cut >= 0:
                _, cx, cy, rx, ry, cap = self.marks[cut]
                if cap < th:  # this step is brighter than the eye allows: cut the eye out of earlier marks
                    hole = (cx, cy, rx, ry)
                else:
                    after, before = before + after, []
            else:
                after, before = before + after, []
            out.append((after, before, hole))
        return out


def _item_nodes(items, color):
    fills = [it[1] for it in items if it[0] == "fill"]
    nodes = []
    if fills:
        cmds = []
        for f in fills:
            cmds.extend(f)
        nodes.append(vc.Shape(cmds, fill=color))
    by_width = {}
    for it in items:
        if it[0] == "line":
            by_width.setdefault(it[2], []).extend(it[1])
    nodes += [vc.Shape(cmds, stroke=color, width=w) for w, cmds in sorted(by_width.items())]
    return nodes


def _level_nodes(level, color, S):
    """Nodes for one ramp step in one colour."""
    whole, dimmed, hole = level
    nodes = _item_nodes(whole, color)
    if dimmed and hole:
        cx, cy, rx, ry = hole
        outside = vc.p_rect(-S, -S, 2 * S, 2 * S) + vc.reverse_path(vc.p_ellipse(cx, cy, rx, ry))
        nodes.append(vc.Group(_item_nodes(dimmed, color), clip=[outside]))
    return nodes


def _ss(a, b, t):
    """smoothstep"""
    if t <= a:
        return 0.0
    if t >= b:
        return 1.0
    x = (t - a) / (b - a)
    return x * x * (3 - 2 * x)


def _envelope(t):
    """build-up, peak, dissipate: brightness and size multipliers for one-shot spells."""
    build = _ss(0.0, 0.45, t)
    fade = 1 - _ss(0.7, 1.0, t)
    return (0.3 + 0.7 * build) * (0.15 + 0.85 * fade), (0.5 + 0.5 * build) * (0.25 + 0.75 * fade)


# ------------------------------------------------------------------------------------------- one-shot styles

def style_pinwheel(S, n, seed):
    """Curved blades spinning out of a hot core, then collapsing into a twinkle."""
    frames = []
    c = S / 2
    R = S * 0.44
    k = 8
    u = S / 64
    for i in range(n):
        t = i / (n - 1)
        rng = random.Random(seed * 1000 + i)
        env, scale = _envelope(t)
        rot = t * math.pi * 1.5
        frag = max(0.0, 1 - t / 0.38)  # early frames: scattered fragments of the blades
        F = Field(S)
        for b in range(k):
            th0 = rot + b * 2 * math.pi / k
            pts = []
            for j in range(13):
                s = j / 12
                r = R * scale * (0.22 + 0.78 * s)
                th = th0 + 1.25 * s
                pts.append((c + r * math.cos(th), c + r * math.sin(th)))
            for j in range(len(pts) - 1):
                if rng.random() < frag * 0.65:
                    continue
                s = j / 11
                w = (1.0 + 4.2 * math.sin(math.pi * min(1, s * 1.15))) * u * scale + 0.6
                v = env * (0.95 - 0.45 * s)
                F.stroke(pts[j:j + 2], w, w, v, v)
            # bright inner edge of each blade (the curl highlight)
            if t > 0.3:
                F.stroke(pts[1:7], 1.2 * u + 0.4, 0.8, env * 1.05, env * 0.8)
        core = _ss(0.25, 0.5, t) * (1 - _ss(0.72, 0.9, t))
        F.disc(c, c, R * 0.2 * scale + 1, env * (0.7 + 0.45 * core))
        if t > 0.72:  # twinkle left behind as the blades collapse
            q = (t - 0.72) / 0.28
            L = R * 0.55 * (1 - 0.7 * q)
            F.stroke([(c - L, c), (c + L, c)], 1.1, 1.1, 0.95 * (1 - 0.6 * q), 0.95 * (1 - 0.6 * q))
            F.stroke([(c, c - L), (c, c + L)], 1.1, 1.1, 0.95 * (1 - 0.6 * q), 0.95 * (1 - 0.6 * q))
            F.disc(c, c, 2.2 * u + 0.5, 1.0 - 0.4 * q)
        frames.append(F)
    return frames


def style_burst(S, n, seed):
    """Swirling sparks gather, flare up into curling flame tongues, then sink into a glowing crown."""
    frames = []
    c = S / 2
    u = S / 64
    base = S * 0.66
    R = S * 0.38
    rng0 = random.Random(seed)
    curls = [(rng0.uniform(-1, 1), rng0.uniform(-0.8, 0.5), rng0.uniform(0, 2 * math.pi)) for _ in range(14)]
    tongues = [(-0.85 + 1.7 * j / 6, 0.75 + 0.35 * math.sin(j * 2.1), 1 if j % 2 else -1) for j in range(7)]
    for i in range(n):
        t = i / (n - 1)
        rng = random.Random(seed * 1000 + i)
        env, _ = _envelope(t)
        F = Field(S)
        cw = 1 - _ss(0.28, 0.5, t)  # little ring curls before the flare
        if cw > 0:
            spread = 0.5 + 0.5 * _ss(0.0, 0.3, t)
            for (ox, oy, a0) in curls:
                if rng.random() < 0.25:
                    continue
                cx, cy = c + ox * R * spread, c + oy * R * spread
                r = (2.0 + 2.5 * t) * u + 0.5
                pts = [(cx + r * math.cos(a0 + t * 6 + s * 0.45), cy + r * math.sin(a0 + t * 6 + s * 0.45))
                       for s in range(9)]
                F.stroke(pts, 1.0, 1.4 * u + 0.4, env * cw * 0.8, env * cw)
        h = _ss(0.25, 0.48, t) * (1 - 0.8 * _ss(0.7, 0.95, t))  # tongue height
        if h > 0.02:
            for (ox, tall, side) in tongues:
                x0 = c + ox * R
                y0 = base - (1 - ox * ox) * R * 0.25
                top = R * 1.45 * tall * h
                pts = []
                for j in range(13):
                    s = j / 12
                    lean = ox * 0.45 * top * s  # flames fan out from the middle
                    sway = math.sin(s * 3.0 + t * 9 + ox * 3) * 2.5 * u * s
                    hook = side * (s ** 4) * 6 * u * h  # the tip flicks sideways
                    pts.append((x0 + lean + sway + hook, y0 - top * s + (s ** 4) * 2 * u * h))
                F.stroke(pts, (6.0 * u + 1) * (0.6 + 0.4 * h), 0.8, env * 0.98, env * 0.5)
                F.stroke(pts[:8], 2.2 * u + 0.4, 0.8, min(1.0, env * 1.12), env * 0.82)
        cr = _ss(0.68, 0.85, t)  # crown: a low arc with spikes as the flames sink
        if cr > 0:
            w = 1 - _ss(0.88, 1.0, t) * 0.6
            pts = [(c + R * x, base - (1 - x * x) * R * 0.25 + 1) for x in [j / 10 - 1 for j in range(21)]]
            F.stroke(pts, 1.6 * u + 0.6, 1.6 * u + 0.6, env * cr * w, env * cr * w)
            for j in range(-3, 4):
                x = j / 3.5
                px, py = c + R * x, base - (1 - x * x) * R * 0.25
                L = (3 + 2 * (j % 2)) * u * cr
                F.stroke([(px, py), (px + j * u, py - L)], 1.2, 0.6, env * cr * w, env * cr * w * 0.6)
        frames.append(F)
    return frames


def style_beam(S, n, seed):
    """Holy pillar: a ground line, a glowing disc, a column of light that narrows to a thread, rising sparks."""
    frames = []
    c = S / 2
    u = S / 48
    gy = S - 6 * u
    rng0 = random.Random(seed)
    sparks = [(rng0.uniform(-0.35, 0.35), rng0.uniform(0.0, 1.0), rng0.uniform(0.6, 1.0)) for _ in range(14)]
    for i in range(n):
        t = i / (n - 1)
        rng = random.Random(seed * 1000 + i)
        F = Field(S)
        if t < 0.08:  # thin line on the ground
            F.stroke([(S * 0.04, gy), (S * 0.96, gy)], 1.4 * u, 1.4 * u, 0.62, 0.62)
            F.stroke([(S * 0.2, gy), (S * 0.8, gy)], 1.4 * u, 1.4 * u, 0.8, 0.8)
        elif t < 0.15:  # disc flares on the ground
            F.ellipse(c, gy, S * 0.48, S * 0.2, 0.72)
            F.ellipse(c, gy, S * 0.48 * math.sqrt(0.35), S * 0.2 * math.sqrt(0.35), 1.0)
        else:
            q = _ss(0.15, 0.6, t)  # 0 = full column, 1 = thread
            w = S * (0.2 - 0.17 * q)
            if t < 0.72:
                core = max(0.8 * u, w * 0.35)
                F.rect(c - w, 0, c + w, gy + 2 * u, 0.72 - 0.15 * q)
                F.rect(c - core, 0, c + core, gy + 2 * u, 1.0)
                # one bright ring slides up the column
                by = (S * 0.8 - t * S * 2.2) % (gy - 4 * u)
                F.rect(c - w - u, by, c + w + u, by + 2 * u, 0.9)
                F.disc(c, gy, w * 1.2 + 2 * u, 0.62 - 0.3 * q)
                for _ in range(int(4 * (1 - q)) + 1):  # sparks shed from the column
                    side = rng.choice((-1, 1))
                    F.stroke([(c + side * (w + 2 * u), rng.uniform(S * 0.1, gy)),
                              (c + side * (w + 4 * u), rng.uniform(S * 0.1, gy))], 1.2, 1.0, 0.85, 0.5)
            if t >= 0.5:  # rising sparks after the light goes out
                k = _ss(0.5, 1.0, t)
                for (ox, oy, v) in sparks:
                    y = gy - (oy * 0.6 + k * 0.9) * S
                    if 0 <= y < S:
                        val = v * (1 - k) * 0.95
                        F.stroke([(c + ox * S, y), (c + ox * S, y + 2 * u)], 1.2 * u, 0.8, val, val * 0.6)
        frames.append(F)
    return frames


# -------------------------------------------------------------------------------------------- phased styles

def _ring_frame(S, rot, scale, env, squash=1.0, tilt=0.0, seed=0, t_local=0.0):
    """Concentric broken rings around a dark eye (vortex) or the same squashed and tilted (portal)."""
    F = Field(S)
    c = S / 2
    u = S / 64
    R = S * 0.42 * scale
    ca, sa = math.cos(tilt), math.sin(tilt)

    def P(r, th):
        x, y = r * math.cos(th), r * math.sin(th) * squash
        return (c + x * ca - y * sa, c + x * sa + y * ca)

    rings = [(1.0, 1.0, 0.0, 300), (0.74, -1.0, 1.7, 250), (0.5, 2.0, 3.1, 220)]
    for (rf, spd, off, span) in rings:
        a0 = off + rot * spd
        pts = [P(R * rf, a0 + math.radians(span) * s / 30) for s in range(31)]
        w = (3.6 * rf + 1.2) * u * scale + 0.6
        F.stroke(pts, w * 0.5, w, env * 0.55, env * 0.95)
        F.stroke(pts[18:], 1.0 * u + 0.5, 1.2 * u + 0.5, env * 0.9, min(1.0, env * 1.1))
    # inner spiral arm into the eye
    pts = [P(R * (0.42 - 0.34 * s), -rot * 2 + s * 4.2) for s in [j / 16 for j in range(17)]]
    F.stroke(pts, 2.0 * u + 0.6, 0.8, env * 0.95, env * 0.6)
    # dark eye: clear a small hole so the centre reads as depth
    er = max(1.0, R * 0.12)
    F.hole(c, c, er, er * max(0.3, squash), 0.12)
    return F


def _sparks(F, S, cx, cy, k, seed, count=10, reach=0.45, val=0.95):
    rng = random.Random(seed)
    u = S / 64
    for _ in range(count):
        a = rng.uniform(0, 2 * math.pi)
        sp = rng.uniform(0.5, 1.0)
        d = S * reach * sp * k
        x, y = cx + d * math.cos(a), cy + d * math.sin(a)
        v = val * (1 - k) ** 0.6 * rng.uniform(0.75, 1.0)
        L = max(1.5, 3.5 * u * (1 - k) + 1)
        F.stroke([(x, y), (x - L * math.cos(a), y - L * math.sin(a))], 1.2 * u + 0.3, 0.8, v, v * 0.5)


def _ringed(S, ph, seed, squash, tilt, end_style):
    out = {}
    L = ph["loop"]
    step = 2 * math.pi / 3 / L  # step * 3 * L = one full turn; ring speeds (1, -1, 2) are whole turns
    # the loop: rotate by exactly one period so the last frame flows back into the first
    out["loop"] = [_ring_frame(S, i * step * 3, 1.0, 0.92 + 0.08 * math.sin(i * 2 * math.pi / L), squash, tilt, seed)
                   for i in range(L)]
    n = ph["initial"]
    out["initial"] = [_ring_frame(S, -(n - i) * step * 3, 0.3 + 0.7 * (i + 1) / (n + 1),
                                  0.4 + 0.5 * (i + 1) / (n + 1), squash, tilt, seed) for i in range(n)]
    n = ph["end"]
    end = []
    for i in range(n):
        k = (i + 1) / (n + 1)
        if end_style == "collapse":
            F = _ring_frame(S, L * step * 3 + i * step * 6, 1.0 - 0.8 * k, 0.95 - 0.5 * k, squash, tilt, seed)
            _sparks(F, S, S / 2, S / 2, k, seed + 3)
        else:  # petals: the disc tears into four lobes flying apart
            F = _ring_frame(S, L * step * 3, 1.0 - 0.6 * k, 0.9 - 0.55 * k, squash, tilt, seed)
            c, u = S / 2, S / 64
            for p in range(4):
                a = math.pi / 4 + p * math.pi / 2 + tilt
                d = S * (0.12 + 0.25 * k)
                px, py = c + d * math.cos(a), c + d * math.sin(a) * (0.5 + 0.5 * squash)
                F.disc(px, py, (5.5 - 2.5 * k) * u + 0.5, 0.95 - 0.55 * k)
            _sparks(F, S, c, c, k, seed + 5, count=8)
        end.append(F)
    out["end"] = end
    return out


def style_vortex(S, ph, seed):
    return _ringed(S, ph, seed, 1.0, 0.0, "collapse")


def style_portal(S, ph, seed):
    return _ringed(S, ph, seed, 0.38, math.radians(-22), "petals")


def _bolt(S, i, seed, grow=1.0):
    """Projectile body: white-hot head, flame cone and a thin trail pointing left (travels right)."""
    F = Field(S)
    rng = random.Random(seed * 100 + i)
    u = S / 32
    cx, cy = S * 0.64, S / 2
    head = 2.4 * u * grow
    F.disc(cx + u, cy, head * 1.9, 0.72)
    # flickering flame tongues behind the head
    for k in range(3):
        L = S * (0.22 + rng.uniform(0, 0.12)) * grow
        dy = rng.uniform(-1.6, 1.6) * u
        F.stroke([(cx, cy), (cx - L * 0.5, cy + dy * 0.6), (cx - L, cy + dy)], head * 2.6, 0.8, 0.78, 0.5)
    F.stroke([(cx - S * 0.25 * grow, cy), (cx - S * 0.55 * grow, cy)], 1.2 * u, 0.9, 0.6, 0.38)
    for _ in range(rng.randint(1, 3)):
        x = cx - S * rng.uniform(0.15, 0.45) * grow
        y = cy + rng.choice((-1, 1)) * rng.uniform(2.5, 5.5) * u
        F.stroke([(x, y), (x - 1.5 * u, y)], 1.1, 1.0, 0.7, 0.55)
    F.disc(cx, cy, head, 1.0, falloff=0.1)
    F.stroke([(cx - head, cy), (cx + head * 2.2, cy)], 1.2 * u, 1.0, 1.0, 1.0)
    return F


def style_projectile(S, ph, seed):
    u = S / 32
    out = {}
    n = ph["initial"]
    init = []
    for i in range(n):
        k = (i + 1) / n
        F = Field(S)
        cx, cy = S * 0.3 + S * 0.25 * k, S / 2
        F.disc(cx, cy, (1.5 + 2.5 * k) * u, 0.75)
        F.disc(cx, cy, (0.8 + 1.4 * k) * u, 1.0, falloff=0.1)
        F.stroke([(cx - S * 0.2 * k, cy), (cx, cy)], 1.0, 1.3 * u, 0.45, 0.8)
        init.append(F)
    out["initial"] = init
    out["loop"] = [_bolt(S, i, seed) for i in range(ph["loop"])]
    n = ph["impact"]
    imp = []
    c = S / 2
    for i in range(n):
        F = Field(S)
        if i == 0:
            F.diamond(c, c, S * 0.24, 1.0)
        elif i == 1 and n > 2:
            L = S * 0.42
            F.stroke([(c - L, c), (c + L, c)], 1.6 * u, 1.6 * u, 0.85, 0.85)
            F.stroke([(c, c - L), (c, c + L)], 1.6 * u, 1.6 * u, 0.85, 0.85)
            F.disc(c, c, 2.2 * u, 0.95)
            F.stroke([(c - L * 0.4, c + L * 0.3), (c - L * 0.4, c + L * 0.55)], 1.2 * u, 1.0, 0.85, 0.7)
        else:
            k = (i - 1) / max(1, n - 2)
            _sparks(F, S, c, c, min(0.9, 0.25 + 0.65 * k), seed + 11, count=12, reach=0.6, val=1.0)
            if k < 0.35:
                F.disc(c, c, 1.5 * u, 0.7)
        imp.append(F)
    out["impact"] = imp
    return out


STYLE_FUNCS = {"pinwheel": style_pinwheel, "burst": style_burst, "beam": style_beam,
               "vortex": style_vortex, "portal": style_portal, "projectile": style_projectile}

# ------------------------------------------------------------------------------------------------ colouring

def thresholds(n):
    """Brightness where each of n ramp steps starts (the first one is the faint edge, the last the core)."""
    return [THRESHOLDS[0] + (THRESHOLDS[-1] - THRESHOLDS[0]) * i / (n - 1) for i in range(n)]


def frame_nodes(levels, ramp, S):
    """One frame in one element's colours: the steps stacked dark to bright, clipped to the cell."""
    nodes = []
    for lv, c in zip(levels, ramp):
        nodes += _level_nodes(lv, c, S)
    return [vc.Group(nodes, clip=[vc.p_rect(0, 0, S, S)])]


def level_masks(levels, S, px):
    """Coverage mask per ramp step at px x px, shared by every element with the same ramp length."""
    white = (255, 255, 255, 255)
    out = []
    for lv in levels:
        nodes = _level_nodes(lv, white, S)
        out.append(vc.rasterize(nodes, S, S, px, px).getchannel("A") if nodes else None)
    return out


def colorize(masks, ramp, px):
    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    for m, c in zip(masks, ramp):
        if m is None:
            continue
        layer = Image.new("RGBA", (px, px), tuple(c[:3]) + (255,))
        a = m if c[3] >= 255 else m.point(lambda v, o=c[3] / 255: int(v * o + 0.5))
        layer.putalpha(a)
        img.alpha_composite(layer)
    return img


# --------------------------------------------------------------------------------------------------- render

def _effect_frames(E):
    f = STYLE_FUNCS[E["style"]]
    if E["kind"] == ONE_SHOT:
        return {"": f(E["S"], E["frames"], E["seed"])}
    return f(E["S"], dict(E["phases"]), E["seed"])


def _phase_order(E):
    return ["initial", "loop", E["end"]]


def _tags(E):
    """[(tag, phase, element, ramp)] in sheet row order."""
    out = []
    for el, ramp in E["elements"]:
        if E["kind"] == ONE_SHOT:
            out.append((el, "", el, ramp))
        else:
            out += [(f"{el}_{ph}", ph, el, ramp) for ph in _phase_order(E)]
    return out


def build_effect(E):
    """Vector frames and per-step geometry for one effect: (frames_by_tag, anims, levels_by_phase)."""
    S = E["S"]
    fields = _effect_frames(E)
    levels = {}
    for n in sorted({len(r) for _, r in E["elements"]}):
        th = thresholds(n)
        levels[n] = {ph: [F.levels(th) for F in frs] for ph, frs in fields.items()}
    frames, anims = {}, {}
    for tag, ph, el, ramp in _tags(E):
        frames[tag] = [frame_nodes(lv, ramp, S) for lv in levels[len(ramp)][ph]]
        anims[tag] = {"frames": len(frames[tag]), "fps": E["fps"],
                      "loop": E["kind"] == PHASED and ph == "loop"}
    return frames, anims, levels


def raster_effect(E, levels, px):
    masks = {n: {ph: [level_masks(lv, E["S"], px) for lv in frs] for ph, frs in by.items()}
             for n, by in levels.items()}
    return {tag: [colorize(m, ramp, px) for m in masks[len(ramp)][ph]] for tag, ph, el, ramp in _tags(E)}


def _meta(E, M, k):
    S = E["S"]
    pivot = [0.5, round(6 * (S / 48) / S, 4)] if E["style"] == "beam" else [0.5, 0.5]
    return {"vfx": {"blend": "additive", "layer": "front", "phased": E["kind"] == PHASED,
                    "end_phase": E["end"] or "", "elements": [el for el, _ in E["elements"]]},
            "unity": {"ppu": M["ppu"] * k, "pivot": pivot},
            "magic": {"style": E["style"], "kind": E["kind"]},
            "scale": k}


def render_magic(spec, out_dir, zoom, H):
    validate(spec, H)
    pal = _palette(spec, H)
    M = _parse(spec, lambda c: H.color(pal, c))
    name = spec["name"]
    k = spec.get("scale", DEFAULT_SCALE)
    extra_scales = [s for s in (spec.get("export_scales") or []) if s != k]
    os.makedirs(out_dir, exist_ok=True)
    out = {"name": name, "out_dir": out_dir, "effects": {}, "sheets": [], "gifs": [], "svgs": [], "exports": [],
           "scale": k}
    blocks = []
    for E in M["effects"]:
        S = E["S"]
        px = int(round(S * k))
        prefix = f"{name}_{E['id']}"
        frames, anims, levels = build_effect(E)
        rendered = raster_effect(E, levels, px)
        png, _ = H.write_sheet(prefix, rendered, anims, out_dir, px, px, _meta(E, M, k))
        svgs = H.write_vectors(prefix, frames, anims, out_dir, S, S, px, px, write_frames=False)
        out["sheets"].append(png)
        out["svgs"] += svgs
        for s in extra_scales:
            d = os.path.join(out_dir, f"x{s:g}")
            os.makedirs(d, exist_ok=True)
            spx = int(round(S * s))
            ep, _ = H.write_sheet(prefix, raster_effect(E, levels, spx), anims, d, spx, spx, _meta(E, M, s))
            out["exports"].append(ep)
        out["effects"][E["id"]] = {"sheet": png, "svg": os.path.join(out_dir, f"{prefix}_sheet.svg"),
                                   "style": E["style"], "cell": S, "px": px, "kind": E["kind"],
                                   "tags": list(rendered)}
        if M["gif"]:
            out["gifs"].append(_gif(prefix, E, rendered, out_dir, px))
        blocks.append((E, rendered, px))
    out["sheet"] = out["sheets"][0]
    out["svg"] = out["effects"][M["effects"][0]["id"]]["svg"]
    out["preview"] = _preview(name, blocks, out_dir)
    out["notes"] = ["magic: check the preview and GIFs on a dark background; the sheets are meant for an "
                    "additive material"]
    out["lint"] = []
    return out


def _play_order(E, rendered, el):
    if E["kind"] == ONE_SHOT:
        return rendered[el]
    return rendered[f"{el}_initial"] + rendered[f"{el}_loop"] * 2 + rendered[f"{el}_{E['end']}"]


def _gif(prefix, E, rendered, out_dir, px):
    """All elements side by side, playing together (one-shots get a short pause before repeating)."""
    els = [el for el, _ in E["elements"]]
    seqs = [_play_order(E, rendered, el) for el in els]
    n = len(seqs[0])
    cols = min(len(els), 9)
    rows = (len(els) + cols - 1) // cols
    frames = []
    for i in range(n + (4 if E["kind"] == ONE_SHOT else 0)):
        im = Image.new("RGBA", (cols * px, rows * px), BG)
        for j, seq in enumerate(seqs):
            if i < n:
                im.alpha_composite(seq[i], ((j % cols) * px, (j // cols) * px))
        frames.append(im.convert("RGB").quantize(colors=255, method=Image.Quantize.MEDIANCUT))
    p = os.path.join(out_dir, f"{prefix}.gif")
    frames[0].save(p, save_all=True, append_images=frames[1:], duration=int(1000 / E["fps"]), loop=0, disposal=2)
    return p


def _preview(name, blocks, out_dir):
    pad = 4
    sheets = []
    for E, rendered, px in blocks:
        tags = list(rendered)
        cols = max(len(v) for v in rendered.values())
        if E["kind"] == PHASED:  # phased sheets are tall: show the first two elements only
            tags = tags[:6]
        im = Image.new("RGBA", (cols * px, len(tags) * px), BG)
        for r, t in enumerate(tags):
            for c, fr in enumerate(rendered[t]):
                im.alpha_composite(fr, (c * px, r * px))
        sheets.append(im)
    W = max(s.width for s in sheets) + pad * 2
    Hh = sum(s.height for s in sheets) + pad * (len(sheets) + 1)
    canvas = Image.new("RGBA", (W, Hh), (12, 12, 16, 255))
    y = pad
    for s in sheets:
        canvas.alpha_composite(s, (pad, y))
        y += s.height + pad
    p = os.path.join(out_dir, f"{name}_preview.png")
    canvas.save(p)
    return p


def register(vf):
    global VF
    VF = vf
    vf.register_block("magic", lambda spec: validate(spec, vf.HELPERS), render_magic)
