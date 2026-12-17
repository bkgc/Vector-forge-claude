"""vfactor: procedural actors for VectorForge, drawn as vectors.

An `actor` block (one object, or a list for a pack) draws whole characters from a small rig instead of
hand-authored parts:

  humanoid   side view (1 direction, optional mirror) or top-down with 4 / 8 directions; hair, hats,
             weapons, shield, cape; idle / walk / run / jump / attack / attack2 / combo / cast / shoot /
             hurt / stun / dash / block / cheer / death / death_normal
  animal     small side-view animals (bunny, bird, boar, fox, deer, wolf, bear) with colour/shape variants,
             idle / walk / run / attack / hurt / death and a species-specific special row
  mushroom   a walking-mushroom enemy: idle / run / attack / hurt / stun / attack_stun / death

Every body part is a vector shape (capsule limbs, ellipse heads and bodies, polygon capes and weapons) shaded
with a light-to-shadow gradient, and the whole figure gets one ink outline. Every action can have its own
frame count. Output per actor:
  <actor>_sheet.png/.json/.svg   one row per action (and direction), frameTags with loop flags and events
  <actor>_<action>.svg           every action as a self-playing SVG; svg/<actor>_<action>_<i>.svg per frame
  <actor>_shadow_sheet.*         the ground shadow alone, same cells (jumps shrink it)
  <actor>_flash_sheet.*          white silhouettes of every frame (hit flash)
  <actor>_stunfx_sheet.*         orbiting stars overlay, aligned to the actor's cell
  <actor>_projectile_sheet.*     cast / shoot projectile: fly loop + impact
  <actor>_portrait.png/.svg      head-and-shoulders portrait for UI (+ _portrait_framed)
  strips/<actor>/...             one PNG strip per action: Name-Action.png, or action_Direction.png
  grids/<actor>_<action>_grid.png  directions x frames grid per action (multi-direction actors)
  gifs/<actor>_<action>.gif      animated previews
  x<N>/...                       extra raster sizes from "export_scales"
"""

import math
import os

from PIL import Image

import vfcore as vc

VF = None  # the vectorforge module, set by register()

DIRS8 = ["S", "SE", "E", "NE", "N", "NW", "W", "SW"]
DIRS4 = ["S", "E", "N", "W"]
DIR_WORDS = {"S": "Down", "SE": "DownRight", "E": "Right", "NE": "UpRight", "N": "Up", "NW": "UpLeft",
             "W": "Left", "SW": "DownLeft"}
BASE_PHI = {"S": 0.0, "SE": 45.0, "E": 90.0, "NE": 135.0, "N": 180.0}
MIRROR_OF = {"W": "E", "NW": "NE", "SW": "SE"}
BAYER4 = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]
INK = (27, 20, 36, 255)
WHITE = (244, 239, 228, 255)

ALIASES = {"hit": "hurt", "damage": "hurt", "die": "death", "dead": "death", "move": "walk", "slash": "attack",
           "attack1": "attack", "spell": "cast", "ranged": "shoot", "guard": "block", "victory": "cheer",
           "attackwithstun": "attack_stun", "stun_attack": "attack_stun", "death_fade": "death"}

HUMAN_MOTIONS = ["idle", "walk", "run", "jump", "attack", "attack2", "combo", "cast", "shoot", "hurt", "stun",
                 "dash", "block", "cheer", "death", "death_normal"]
ANIMAL_MOTIONS = ["idle", "walk", "run", "attack", "hurt", "stun", "death", "special"]
MUSHROOM_MOTIONS = ["idle", "walk", "run", "attack", "combo", "hurt", "stun", "attack_stun", "death"]

FPS = {"idle": 8, "walk": 10, "run": 14, "jump": 12, "attack": 14, "attack2": 14, "combo": 14, "cast": 12,
       "shoot": 12, "hurt": 12, "stun": 8, "dash": 16, "block": 10, "cheer": 10, "death": 10, "death_normal": 10,
       "special": 10, "attack_stun": 12}
NO_LOOP = {"jump", "attack", "attack2", "combo", "cast", "shoot", "hurt", "dash", "death", "death_normal",
           "attack_stun", "cheer"}
DEFAULT_FRAMES = {"idle": 6, "walk": 8, "run": 8, "jump": 6, "attack": 6, "attack2": 6, "combo": 10, "cast": 8,
                  "shoot": 7, "hurt": 3, "stun": 6, "dash": 4, "block": 4, "cheer": 6, "death": 10,
                  "death_normal": 8, "special": 8, "attack_stun": 10}

ELEMENTS = {"fire": ("o", "r"), "ice": ("a", "b"), "poison": ("e", "g"), "arcane": ("p", "b"), "light": ("n", "o"),
            "shadow": ("p", "m"), "nature": ("l", "e"), "water": ("b", "a"), "blood": ("c", "r"),
            "electric": ("o", "a")}

SPECIES = {
    # body (length, height), leg (length, width), head radius, neck (dx, dy) from the body's front-top,
    # snout (length, height), ears, tail, gait, special motion, variants (colours / extras)
    "bunny": dict(size=[24, 24], body=(10, 7), leg=(2, 2), head=3.5, neck=(0, -1), snout=(1, 2), ears="long",
                  tail="puff", gait="hop", special="sniff",
                  variants=[dict(fur="n", belly="n"), dict(fur="s", belly="n"), dict(fur="d", belly="n")]),
    "bird": dict(size=[20, 20], body=(7, 5), leg=(3, 1), head=3, neck=(0, -2), snout=(2, 1), ears="none",
                 tail="fan", gait="hop", special="fly",
                 variants=[dict(fur="a", belly="n", beak="o"), dict(fur="w", belly="r", beak="o"),
                           dict(fur="o", belly="n", beak="w")]),
    "boar": dict(size=[32, 28], body=(15, 9), leg=(4, 3), head=4, neck=(1, 1), snout=(3, 3), ears="small",
                 tail="curl", gait="trot", special="charge", tusks=True, mane=True,
                 variants=[dict(fur="w", belly="w"), dict(fur="d", belly="d"), dict(fur="s", belly="s")]),
    "fox": dict(size=[32, 24], body=(13, 6), leg=(4, 2), head=4, neck=(1, -2), snout=(3, 2), ears="pointy",
                tail="brush", gait="trot", special="pounce",
                variants=[dict(fur="r", belly="n", tip="n"), dict(fur="s", belly="n", tip="n"),
                          dict(fur="n", belly="n", tip="n")]),
    "deer": dict(size=[36, 36], body=(15, 7), leg=(8, 2), head=4, neck=(2, -6), snout=(3, 2), ears="leaf",
                 tail="short", gait="trot", special="graze",
                 variants=[dict(fur="d", belly="n", antlers=True), dict(fur="w", belly="n", spots=True)]),
    "wolf": dict(size=[36, 28], body=(16, 7), leg=(5, 2), head=4, neck=(2, -2), snout=(4, 2), ears="pointy",
                 tail="brush", gait="trot", special="howl", mane=True,
                 variants=[dict(fur="s", belly="n"), dict(fur="m", belly="s"), dict(fur="d", belly="n")]),
    "bear": dict(size=[40, 36], body=(19, 11), leg=(5, 4), head=6, neck=(2, 0), snout=(3, 3), ears="round",
                 tail="short", gait="trot", special="stand",
                 variants=[dict(fur="w", belly="d"), dict(fur="m", belly="s"), dict(fur="n", belly="n")]),
}
MUSHROOM_VARIANTS = [dict(cap="r", spots="n", stem="n"), dict(cap="p", spots="n", stem="n"),
                     dict(cap="a", spots="n", stem="n"), dict(cap="d", spots="n", stem="n")]

HAIRS = ("short", "long", "spiky", "bald", "ponytail")
HATS = ("none", "helmet", "hood", "wizard", "band", "horns")
WEAPONS = {"none": 0, "sword": 9, "axe": 8, "spear": 15, "staff": 15, "dagger": 5, "bow": 8, "hammer": 8}
ACTOR_KEYS = ("name", "kind", "species", "variant", "view", "directions", "mirror", "size", "colors", "hair", "hat",
              "weapon", "shield", "cape", "element", "actions", "shadow", "portrait", "gif", "naming", "outline",
              "dir_names", "slash", "plume")
OLW = 1.0  # outline width outside the silhouette, in design units (1 = one pixel at scale 1)


# ============================================================================= small helpers

def _hash(x, y, s=0):
    h = (x * 374761393 + y * 668265263 + s * 974634127) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFF) / 65535.0


def _clamp(v, a=0.0, b=1.0):
    return a if v < a else b if v > b else v


def _ease(u):
    u = _clamp(u)
    return u * u * (3 - 2 * u)


def _lerp(a, b, u):
    return a + (b - a) * u


def _keys(t, pts):
    """Piecewise-linear value over [(t, v), ...] (t in 0..1)."""
    if t <= pts[0][0]:
        return pts[0][1]
    for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
        if t <= t1:
            return _lerp(v0, v1, (t - t0) / ((t1 - t0) or 1))
    return pts[-1][1]


def _mix(c1, c2, u):
    return tuple(int(round(a + (b - a) * u)) for a, b in zip(c1, c2))


def _sin(d):
    return math.sin(math.radians(d))


def _cos(d):
    return math.cos(math.radians(d))


def pascal(s):
    return "".join(p[:1].upper() + p[1:] for p in str(s).replace("-", "_").split("_") if p)


def make_ramp(col, key):
    """'a' -> the palette ramp a0..a3 (dark to light); 'a2' / '#hex' -> a 4-step ramp around that colour."""
    if isinstance(key, str) and len(key) == 1:
        out = []
        for i in range(8):
            try:
                out.append(tuple(col(f"{key}{i}")))
            except Exception:
                break
        if out:
            return out
    c = tuple(col(key))
    return [_mix(c, INK, 0.55), _mix(c, INK, 0.28), c, _mix(c, WHITE, 0.35)]


def tone(r, t=0):
    b = len(r) // 2
    return tuple(r[max(0, min(len(r) - 1, b + t))])


def alpha(c, a):
    """Colour c with alpha a (0..255)."""
    return tuple(c[:3]) + (int(a),)


# ============================================================================= geometry (pixel-grid coordinates)
# The rig works on the same integer grid as a pixel sprite of the cell size: a 1-wide line from (x, y) covers the
# square x..x+1, so lines and polygons sit on cell centres (+0.5) and rectangles include their last row/column.

def g_ell(cx, cy, rx, ry=None):
    ry = rx if ry is None else ry
    return vc.p_ellipse(cx, cy, max(0.5, rx), max(0.5, ry))


def g_rect(x0, y0, x1, y1):
    return vc.p_rect(x0, y0, max(x1, x0) + 1, max(y1, y0) + 1)


def g_poly(pts):
    return vc.p_polygon([(x + 0.5, y + 0.5) for x, y in pts])


def g_dot(x, y, w=1):
    o = w / 2
    return vc.p_rect(x + 0.5 - o, y + 0.5 - o, x + 0.5 + o, y + 0.5 + o)


def g_line(p0, p1, w=1):
    (x0, y0), (x1, y1) = p0, p1
    if abs(x1 - x0) < 1e-6 and abs(y1 - y0) < 1e-6:
        return vc.p_ellipse(x0 + 0.5, y0 + 0.5, w / 2, w / 2)
    return vc.p_capsule(x0 + 0.5, y0 + 0.5, x1 + 0.5, y1 + 0.5, w)


def g_polyline(pts, w=1):
    out = []
    for a, b in zip(pts, pts[1:]):
        out += g_line(a, b, w)
    return out


def g_union(*paths):
    out = []
    for p in paths:
        out += p
    return out


def shade(r, t, path, flat=False):
    """Fill paint for ramp r at base tone t: lit from the top-left (lighter there, darker toward the bottom-right)."""
    if flat:
        return tone(r, t)
    bb = vc.path_bbox(path)
    if bb is None:
        return tone(r, t)
    x0, y0, x1, y1 = bb
    if x1 - x0 < 1.6 and y1 - y0 < 1.6:
        return tone(r, t)
    return vc.Linear(x0, y0, x1, y1, [(0.0, tone(r, t + 1)), (0.32, tone(r, t)), (0.7, tone(r, t)),
                                      (1.0, tone(r, t - 1))])


class Body:
    """The parts of one figure in paint order. Every solid adds to the silhouette that gets one ink outline (as in
    a pixel sprite: the outline runs around the whole figure, not between its parts)."""

    def __init__(self, ol, width=OLW):
        self.ol, self.width = ol, width
        self.items, self.sil = [], []

    def solid(self, path, r, t=0, flat=False):
        """Paint `path` with ramp r (tone t, shaded unless flat) and add it to the silhouette."""
        self.items.append(vc.Shape(path, shade(r, t, path, flat)))
        self.sil.append(path)

    def colour(self, path, c, outline=True):
        self.items.append(vc.Shape(path, c))
        if outline:
            self.sil.append(path)

    def inside(self, clip, path, paint):
        """A detail clipped to another part (a belt on the torso, a belly patch): no outline of its own."""
        self.items.append(vc.Group([vc.Shape(path, paint)], clip=[clip]))

    def detail(self, node):
        self.items.append(node)

    def mark(self):
        return len(self.items), len(self.sil)

    def apply(self, mark, m):
        """Transform everything added since `mark` (a squash or tilt of one part, like a mushroom's cap)."""
        if m is None:
            return
        i0, s0 = mark
        self.items[i0:] = vc.transform_nodes(self.items[i0:], m)
        self.sil[s0:] = [vc.path_transform(p, m) for p in self.sil[s0:]]

    def nodes(self):
        if not self.items:
            return []
        out = []
        if self.sil:
            out.append(vc.Shape(g_union(*self.sil), self.ol, stroke=self.ol, width=2 * self.width))
        return out + self.items


def around(px, py, m):
    return vc.around(px, py, m)


def m_squash(sx, sy, px, py):
    if abs(sx - 1) < 0.005 and abs(sy - 1) < 0.005:
        return None
    return vc.around(px, py, vc.scale(sx, sy))


def tf(nodes, m):
    return nodes if m is None else vc.transform_nodes(nodes, m)


def white_nodes(nodes):
    return vc.recolor_nodes(nodes, lambda c: (255, 255, 255, c[3] if len(c) > 3 else 255))


def tint_nodes(nodes, c, amount=0.6):
    return vc.recolor_nodes(nodes, lambda q: _mix(q[:3], c[:3], amount) + ((q[3] if len(q) > 3 else 255),))


def coverage(nodes, W, H):
    """Which grid squares the figure covers (alpha >= 128), as a set of (x, y)."""
    a = vc.rasterize(nodes, W, H, W, H).getchannel("A")
    px = a.load()
    return {(x, y) for y in range(H) for x in range(W) if px[x, y] >= 128}


def erode_nodes(nodes, amount, W, H, seed=7, rise=6, mote=WHITE):
    """Disintegrate: grid squares vanish in a dithered order (a clip made of the squares that are left) and some
    drift upward as bright motes."""
    if amount <= 0:
        return list(nodes)
    cells = coverage(nodes, W, H)
    keep = {}
    motes = []
    for (x, y) in cells:
        th = (BAYER4[y % 4][x % 4] + 0.5) / 16 * 0.6 + _hash(x, y, seed) * 0.4
        if th >= amount:
            keep.setdefault(y, []).append(x)
        elif _hash(x, y, seed + 1) < 0.22 and amount < 1:
            k = amount - th
            nx, ny = x + (_hash(x, y, seed + 2) - 0.5) * 4 * k, y - rise * k * 2
            if 0 <= nx < W and 0 <= ny < H and k < 0.45:
                motes.append(vc.Shape(vc.p_rect(nx + 0.1, ny + 0.1, nx + 0.9, ny + 0.9),
                                      alpha(mote, 255 * (1 - k * 1.8))))
    clip = []
    for y, xs in keep.items():
        xs.sort()
        x0 = prev = xs[0]
        for x in xs[1:] + [None]:
            if x is not None and x == prev + 1:
                prev = x
                continue
            clip += vc.p_rect(x0, y, prev + 1, y + 1)
            if x is not None:
                x0 = prev = x
    out = [vc.Group(list(nodes), clip=[clip])] if clip else []
    return out + motes


# ============================================================================= shared effects

def stars_nodes(cx, cy, t, col, n=3, rx=6, ry=2):
    """Dizzy stars orbiting an ellipse around (cx, cy); the back half is drawn small."""
    gold, light = tone(col["accent"], 1), WHITE
    out = []
    for k in range(n):
        a = 2 * math.pi * (t + k / n)
        x, y = cx + rx * math.cos(a) + 0.5, cy + ry * math.sin(a) + 0.5
        if math.sin(a) >= 0:
            out.append(vc.Shape(vc.p_star(x, y, 1.9, 0.75, 4, rot=-90, roundness=0.2), gold))
            out.append(vc.Shape(vc.p_ellipse(x, y, 0.45), light))
        else:
            out.append(vc.Shape(vc.p_star(x, y, 1.0, 0.45, 4, rot=-90), tone(col["accent"], 0)))
    return out


def glow_nodes(x, y, r, er, phase=0.0):
    rr = max(1, r - 0.5 + 0.5 * math.sin(phase))
    return [vc.Shape(vc.p_ellipse(x, y, r + 1.6), vc.Radial(x, y, r + 1.6, r + 1.6, [
        (0, alpha(tone(er, 0), 190)), (0.6, alpha(tone(er, 0), 150)), (1, alpha(tone(er, 0), 0))])),
            vc.Shape(vc.p_ellipse(x, y, rr), tone(er, 1)),
            vc.Shape(vc.p_ellipse(x, y, 0.6), WHITE)]


def spores_nodes(cx, cy, u, r_spore, r_glow):
    """A ring of spores puffing out from (cx, cy); u in 0..1."""
    if u <= 0 or u >= 1:
        return []
    out = []
    if u < 0.4:
        out.append(vc.Shape(vc.p_ellipse(cx, cy, 2 + u * 10, 1 + u * 5),
                            alpha(tone(r_glow, 1), 120 * (1 - u / 0.4))))
    R = 3 + u * 11
    for k in range(10):
        a = 2 * math.pi * k / 10 + u * 0.8
        x, y = cx + R * math.cos(a), cy + R * math.sin(a) * 0.55
        rr = 1.6 * (1 - u) + 0.6
        out.append(vc.Shape(vc.p_ellipse(x, y, rr), alpha(tone(r_spore, 1 if k % 2 else 0), 255 * (1 - u * 0.6))))
    return out


def shadow_nodes(x, y, w, h, col):
    return [vc.Shape(vc.p_ellipse(x, y, max(1.5, w / 2), max(1, h / 2)), col)]


def streaks(lines, a=200, w=0.8):
    """Thin white motion streaks: [(p0, p1), ...] in grid coordinates."""
    return [vc.Shape(g_union(*[g_line(p0, p1, w) for p0, p1 in lines]), alpha(WHITE, a))] if lines else []
# ----------------------------------------------------------------------------- humanoid rig

def humanoid_pose(motion, t, i, n, A):
    """Pose for frame i of n (t = i / n). Angles in degrees; positive limb swing = forward."""
    P = dict(dx=0.0, dy=0.0, bob=0, lean=0.0, legs=[(0, 0), (0, 0)], arms=[6, -6], wa=None, plane="v",
             smear=None, rot=0.0, erode=0.0, fx=[], eyes="open", sq=(1.0, 1.0), ghosts=0, glow=None, event=None,
             head=(0, 0), knock=0.0, lie=0.0, alpha=1.0)
    s2 = math.sin(2 * math.pi * t)
    topdown = A["view"] == "topdown"
    slash_h = A["slash"] == "horizontal" if A.get("slash") else topdown
    rest = A["rest"]
    wkind = A["weapon"]
    thrust = wkind in ("spear", "dagger")
    if motion == "idle":
        P["bob"] = -1 if (i * 2 // max(1, n)) % 2 else 0
        P["arms"] = [5 + 4 * s2, -5 - 4 * s2]
        if n >= 6 and i == n - 2:
            P["eyes"] = "closed"
    elif motion in ("walk", "run"):
        sw, lift, asw = (28, 1.0, 26) if motion == "walk" else (44, 2.2, 55)
        P["legs"] = [(sw * s2, max(0.0, s2) * lift), (-sw * s2, max(0.0, -s2) * lift)]
        P["arms"] = [-asw * s2, asw * s2]
        P["bob"] = -int(round(abs(s2) * (1 if motion == "walk" else 1.6)))
        P["lean"] = 0.0 if motion == "walk" else 1.5
        if motion == "run" and wkind != "none":
            P["arms"][0] = 20 - 20 * s2
            P["wa"] = rest + 10 if rest > 90 else rest - 20
    elif motion == "jump":
        if t < 0.17:
            P["sq"] = (1.15, 0.85)
            P["legs"] = [(20, 0), (-20, 0)]
            P["arms"] = [-30, -30]
        elif t < 0.83:
            u = (t - 0.17) / 0.66
            h = math.sin(math.pi * u) * 7
            P["dy"] = -h
            P["legs"] = [(40, 3), (-25, 2)] if u < 0.5 else [(15, 1), (-10, 1)]
            P["arms"] = [150, 140] if u < 0.5 else [100, 90]
            P["sq"] = (0.92, 1.08) if u < 0.3 else (1.0, 1.0)
            P["shadow"] = 1 - 0.55 * h / 7
        else:
            P["sq"] = (1.15, 0.85)
            P["legs"] = [(15, 0), (-15, 0)]
            P["arms"] = [40, 30]
        if i == 1 or (n <= 3 and i == 0):
            P["event"] = "takeoff"
    elif motion in ("attack", "attack2", "combo"):
        sub, u = motion, t
        if motion == "combo":
            sub, u = ("attack", t * 2) if t < 0.5 else ("attack2", (t - 0.5) * 2)
        P.update(_attack_pose(sub, u, n if motion != "combo" else max(2, n // 2), A, slash_h, thrust, rest))
    elif motion == "cast":
        up = _keys(t, [(0, 0), (0.3, 120), (0.55, 150), (0.75, 95), (1, 10)])
        P["arms"] = [up, up * 0.9]
        P["lean"] = _keys(t, [(0, 0), (0.3, -1), (0.6, 1.5), (1, 0)])
        if wkind in ("staff", "spear"):
            P["wa"] = _keys(t, [(0, rest), (0.4, -10), (0.6, 40), (1, rest)])
            P["arms"][0] = 180 - P["wa"] if P["wa"] < 150 else 20
        if 0.25 <= t < 0.75:
            P["glow"] = 1.5 + 1.5 * _clamp((t - 0.25) / 0.3)
        if abs(t - 0.6) < 0.5 / n + 1e-6 and P["event"] is None:
            P["event"] = "spawn"
        P["bob"] = -1 if 0.3 < t < 0.7 else 0
    elif motion == "shoot":
        P["arms"] = [_keys(t, [(0, 20), (0.25, 80), (0.55, 85), (0.7, 70), (1, 20)]),
                     _keys(t, [(0, 10), (0.25, 90), (0.8, 90), (1, 10)])]
        P["draw"] = _keys(t, [(0, 0), (0.25, 0.4), (0.5, 1.0), (0.56, 0), (1, 0)])
        P["lean"] = _keys(t, [(0, 0), (0.5, -1), (0.6, 0.5), (1, 0)])
        if abs(t - 0.56) < 0.5 / n + 1e-6:
            P["event"] = "spawn"
        P["wa"] = None
    elif motion == "hurt":
        k = 1 - t
        P["knock"] = 2.0 * k
        P["lean"] = -2.0 * k
        P["arms"] = [-35 * k + 5, 45 * k - 5]
        P["eyes"] = "hurt"
        P["head"] = (0, -1 if i == 0 else 0)
        if i == 0:
            P["event"] = "hit"
    elif motion == "stun":
        P["dx"] = round(math.sin(2 * math.pi * t))
        P["lean"] = math.sin(2 * math.pi * t) * 0.8
        P["arms"] = [14, -14]
        P["eyes"] = "dizzy"
        P["fx"] = [("stars", t)]
        P["bob"] = 0 if i % 2 else -1
    elif motion == "dash":
        P["lean"] = 2.5
        P["legs"] = [(60, 2), (-50, 1)]
        P["arms"] = [-55, -40]
        P["ghosts"] = 2 if t < 0.75 else 1
        P["fx"] = [("dust", t)]
        if wkind != "none":
            P["wa"] = rest + 20 if rest > 90 else 100
    elif motion == "block":
        P["arms"] = [40, 85]
        P["lean"] = -0.8
        P["legs"] = [(15, 0), (-15, 0)]
        if A["shield"]:
            P["shield_up"] = True
        elif wkind != "none":
            P["wa"] = 20
            P["arms"][0] = 100
        P["sq"] = (1.04, 0.96) if i == 0 else (1.0, 1.0)
    elif motion == "cheer":
        up = _keys(t, [(0, 10), (0.3, 165), (0.7, 165), (1, 40)])
        P["arms"] = [up, up]
        P["dy"] = -math.sin(math.pi * _clamp((t - 0.15) / 0.6)) * 4
        P["shadow"] = 1 + P["dy"] / 10
        if wkind != "none":
            P["wa"] = 0 if 0.2 < t < 0.85 else rest
    elif motion in ("death", "death_normal"):
        if t < 0.2:
            k = t / 0.2
            P["knock"] = 1.5 * k
            P["lean"] = -2 * k
            P["eyes"] = "hurt"
        else:
            P["eyes"] = "x"
            P["lie"] = _ease((t - 0.2) / 0.45)
            P["knock"] = 1.5
        P["arms"] = [-60, 50]
        P["legs"] = [(-10, 0), (15, 0)]
        if motion == "death":
            P["erode"] = _clamp((t - 0.62) / 0.38 * 1.05)
        if P["lie"] >= 1 and P["event"] is None and _keys((i - 1) / n, [(0, 0), (1, 1)]) < 0.65:
            P["event"] = "ground"
        if i == 0:
            P["event"] = "hit"
    return P


def _attack_pose(sub, u, n, A, slash_h, thrust, rest):
    P = {}
    if thrust:
        reach = _keys(u, [(0, 30), (0.3, 10), (0.45, 100), (0.65, 95), (1, 30)])
        P["arms"] = [reach, -10]
        P["wa"] = 90 if sub == "attack" else 70
        P["lean"] = _keys(u, [(0, 0), (0.3, -1), (0.45, 2), (1, 0)])
        P["dx_f"] = _keys(u, [(0, 0), (0.3, -1), (0.45, 3), (0.7, 2), (1, 0)])
        P["thrust"] = reach > 60 and 0.35 < u < 0.7
        P["plane"] = "v"
        if 0.38 <= u < 0.38 + 1.0 / n:
            P["event"] = "strike"
        return P
    if sub == "attack":
        if slash_h:
            a = _keys(u, [(0, 20), (0.3, -50), (0.42, 70), (0.56, 210), (0.8, 200), (1, 120)])
            P["plane"] = "h"
        else:
            a = _keys(u, [(0, rest), (0.3, -45), (0.42, 70), (0.56, 175), (0.8, 165), (1, rest)])
            P["plane"] = "v"
    else:  # attack2: upward / reverse sweep
        if slash_h:
            a = _keys(u, [(0, 200), (0.3, 230), (0.42, 120), (0.56, -20), (0.8, -10), (1, 40)])
            P["plane"] = "h"
        else:
            a = _keys(u, [(0, 170), (0.3, 185), (0.42, 100), (0.56, -10), (0.8, 10), (1, rest)])
            P["plane"] = "v"
    P["wa"] = a
    P["lean"] = _keys(u, [(0, 0), (0.3, -1), (0.48, 2), (0.8, 1), (1, 0)])
    P["dx_f"] = _keys(u, [(0, 0), (0.3, -1), (0.5, 2), (1, 0)])
    P["arms"] = [None, -20]
    return P


def _attack_angle(sub, u, slash_h, rest):
    if sub == "attack":
        if slash_h:
            return _keys(u, [(0, 20), (0.3, -50), (0.42, 70), (0.56, 210), (0.8, 200), (1, 120)])
        return _keys(u, [(0, rest), (0.3, -45), (0.42, 70), (0.56, 175), (0.8, 165), (1, rest)])
    if slash_h:
        return _keys(u, [(0, 200), (0.3, 230), (0.42, 120), (0.56, -20), (0.8, -10), (1, 40)])
    return _keys(u, [(0, 170), (0.3, 185), (0.42, 100), (0.56, -10), (0.8, 10), (1, rest)])




def humanoid_frame(A, d, motion, i, n):
    """One frame of a humanoid for an un-mirrored direction d (S, SE, E, NE, N): (nodes, shadow, event, head)."""
    W, H = A["W"], A["H"]
    C = A["colors"]
    t = i / n
    P = humanoid_pose(motion, t, i, n, A)
    topdown = A["view"] == "topdown"
    phi = BASE_PHI[d] if topdown else 90.0
    fx_, fy_ = (_sin(phi), 0.5 * _cos(phi)) if topdown else (1.0, 0.0)
    rx_, ry_ = (-_cos(phi), 0.5 * _sin(phi)) if topdown else (0.0, 0.35)
    wkind = A["weapon"]
    slash_h = (A["slash"] == "horizontal") if A.get("slash") else topdown
    thrust = wkind in ("spear", "dagger")

    # weapon angle and smear for slashes (recomputed here so the previous frame's angle is known)
    sub, u, uprev = motion, t, (i - 1) / n
    if motion == "combo":
        half = max(2, n // 2)
        if i < half:
            sub, u, uprev = "attack", i / half, (i - 1) / half
        else:
            sub, u, uprev = "attack2", (i - half) / (n - half), (i - half - 1) / (n - half)
    if sub in ("attack", "attack2") and wkind not in ("none", "bow") and not thrust:
        P["wa"] = _attack_angle(sub, u, slash_h, A["rest"])
        a_prev = _attack_angle(sub, uprev, slash_h, A["rest"]) if uprev >= 0 else P["wa"]
        P["plane"] = "h" if slash_h else "v"
        if abs(P["wa"] - a_prev) > 60:
            P["smear"] = (a_prev, P["wa"])
            if P.get("event") is None and abs(a_prev - _attack_angle(sub, max(0, uprev - 1 / n), slash_h,
                                                                       A["rest"])) <= 60:
                P["event"] = "strike"
    elif sub in ("attack", "attack2") and wkind in ("none", "bow"):  # punch
        reach = _keys(u, [(0, 20), (0.3, 0), (0.45, 95), (0.7, 90), (1, 20)])
        P["arms"] = [reach, -10]
        P["wa"] = None
        P["punch"] = 0.38 <= u < 0.62
        if 0.38 <= u < 0.38 + 1.0 / n:
            P["event"] = "strike"
    if P.get("wa") is None and wkind not in ("none", "bow") and motion not in ("cast", "cheer"):
        P["wa"] = A["rest"]
    if P.get("wa") == A["rest"] and wkind in ("spear", "staff") and P["arms"][0] is not None:
        P["arms"][0] += 45  # upright poles are held out in front, clear of the face

    k = A["k"]
    ox = A["cx"] + P["dx"] + (P.get("dx_f", 0) - P["knock"]) * fx_
    oy = A["gy"] + P["dy"] + (P.get("dx_f", 0) - P["knock"]) * fy_
    leg_len = 5 * k
    hip_x, hip_y = ox, oy - leg_len
    lean_x = P["lean"] * fx_
    st_x, st_y = hip_x + lean_x, hip_y - 6 * k + P["bob"]
    tw = (6 + 2 * abs(_cos(phi))) * k if topdown else 6 * k
    hr = 6 * k
    hx, hy = st_x + lean_x * 0.3 + P["head"][0], st_y - 5 * k + P["head"][1]
    B = Body(A["outline"])
    parts = []

    # legs
    for j, al in enumerate((-90, 90)):
        sw, lift = P["legs"][j]
        jx = hip_x + 2 * k * _sin(phi + al)
        dep = -0.5 + 0.2 * _cos(phi + al)
        fxp = jx + leg_len * _sin(sw) * fx_
        fyp = hip_y + leg_len * (_cos(sw) + _sin(sw) * fy_ * 2 * 0.5) - lift
        parts.append((dep, "leg", (jx, hip_y, fxp, fyp, dep)))
    parts.append((0.0, "torso", None))
    # arms
    hands = {}
    for j, al in enumerate((-90, 90)):
        sx = st_x + (tw / 2 + 0.5) * _sin(phi + al)
        sy = st_y + 1
        dep = _cos(phi + al) * 0.8 + 0.05
        sw = P["arms"][j]
        if sw is None:  # follows the weapon
            a = P["wa"]
            if P["plane"] == "v":
                sw = 180 - a if -60 <= 180 - a <= 200 else (200 if 180 - a > 200 else -60)
            else:
                sw = 70
        if P["plane"] == "h" and j == 0 and P.get("wa") is not None and motion in ("attack", "attack2", "combo"):
            a = P["wa"]
            dx_, dy_ = _cos(a) * rx_ + _sin(a) * fx_, _cos(a) * ry_ + _sin(a) * fy_
            hxp, hyp = sx + 3.5 * k * dx_, sy + 2.5 * k + 3.5 * k * dy_
        else:
            al_ = 5 * k
            hxp = sx + al_ * _sin(sw) * fx_
            hyp = sy + al_ * (_cos(sw) + _sin(sw) * fy_)
        if P.get("draw") and j == 0:
            hxp -= fx_ * 3 * P["draw"]
            hyp -= fy_ * 3 * P["draw"]
        hands[j] = (hxp, hyp, dep)
        parts.append((dep, "arm", (sx, sy, hxp, hyp, dep, j)))
    # head (+ long hair behind, hat on top)
    if A["hair"] in ("long", "ponytail") and A["hat"] not in ("helmet", "hood"):
        parts.append((-0.95 if _cos(phi) > -0.3 else 0.9, "hairback", None))
    parts.append((1.0, "head", None))
    if A["cape"]:
        parts.append((-0.97 * _cos(phi) if topdown else -0.97, "cape", None))
    if A["shield"]:
        hx1, hy1, dep1 = hands[1]
        parts.append((dep1 + 0.03 if not P.get("shield_up") else max(dep1, 0.5) + 0.06, "shield", None))
    if P.get("wa") is not None and wkind not in ("none", "bow"):
        hxp, hyp, dep0 = hands[0]
        wdep = _sin(phi) + 0.6 * _cos(phi) if topdown else 1.05
        if P["plane"] == "h":
            a = P["wa"]
            wdep = 0.9 if (_cos(a) * ry_ + _sin(a) * fy_) >= -0.05 else -0.9
        if topdown and wdep > 0.3:
            wdep = 1.05  # held in front: drawn over the head too (upright spears and staves)
        parts.append((wdep, "weapon", None))
    if wkind == "bow":
        parts.append((hands[1][2] + 0.04, "bow", None))

    parts.sort(key=lambda p: p[0])
    for dep, kind, data in parts:
        if kind == "leg":
            jx, jy, fxp, fyp, dp = data
            B.solid(g_line((jx, jy), (fxp, fyp - 1), max(2, round(2.4 * k))), C["bottom"], -1 if dp < -0.6 else 0)
            bx0 = fxp - 1 + (0.5 * fx_ if abs(fx_) > 0.3 else 0)
            B.solid(vc.p_roundrect(bx0, fyp - 1, bx0 + 2 * k + 1, fyp + 1, 0.5), C["boots"], -1 if dp < -0.6 else 0,
                    flat=True)
        elif kind == "torso":
            top, bot = st_y - 1, hip_y + 1
            pts = [(st_x - tw / 2, top + 1), (st_x - tw / 2 + 1, top), (st_x + tw / 2 - 2, top),
                   (st_x + tw / 2 - 1, top + 1), (hip_x + tw / 2 - 1, bot), (hip_x - tw / 2, bot)]
            torso = g_poly(pts)
            B.solid(torso, C["top"])
            B.inside(torso, g_rect(hip_x - tw / 2, hip_y - 1, hip_x + tw / 2 - 1, hip_y - 1), tone(C["accent"], -1))
            if topdown and _cos(phi) > 0.3:
                bx = math.floor(hip_x - 0.5 + (tw / 2 - 1) * 0.6 * _sin(phi) + 0.5)
                B.detail(vc.Shape(vc.p_rect(bx, round(hip_y - 1), bx + 1, round(hip_y)), tone(C["accent"], 1)))
                cx_ = math.floor(st_x - 0.5 + (tw / 2 - 1) * 0.6 * _sin(phi) + 0.5)
                B.detail(vc.Shape(vc.p_rect(cx_ + 0.15, round(top + 1), cx_ + 0.85, round(top + 3)),
                                  tone(C["top"], -1)))
        elif kind == "arm":
            sx, sy, hxp, hyp, dp, j = data
            B.solid(g_line((sx, sy), (hxp, hyp), max(2, round(2 * k))), C["top"], -1 if dp < -0.3 else 0)
            B.solid(vc.p_ellipse(hxp + 0.5, hyp + 0.5, max(2, round(2 * k)) / 2 + 0.1), C["skin"],
                    -1 if dp < -0.3 else 0, flat=True)
            if P.get("punch") and j == 0:
                P["fx"] = P["fx"] + [("speed", hxp, hyp)]
        elif kind == "hairback":
            # un-mirrored views face right or toward / away from the camera: in profile only the back
            # half of the head carries the long hair
            if A["hair"] == "ponytail":
                path = g_polyline([(hx - fx_ * (hr - 1), hy - 1), (hx - fx_ * (hr + 1.5), hy + hr * 0.45),
                                   (hx - fx_ * (hr + 2), hy + hr)], 2)
            else:
                path = vc.p_roundrect(hx - hr + 1, hy, hx + hr - 1 - fx_ * (hr - 1), hy + hr + 2 * k + 1, 1.2)
            B.solid(path, C["hair"], -1)
        elif kind == "head":
            draw_head(B, A, hx, hy, hr, phi if topdown else 90.0, P["eyes"])
        elif kind == "cape":
            top = st_y
            flut = 1 + (2 if motion in ("run", "dash") else 0) + (1 if motion == "jump" else 0)
            pts = [(st_x - tw / 2 - fx_, top), (st_x + tw / 2 - 1 - fx_, top),
                   (hip_x + tw / 2 + 1 - fx_ * (1 + flut), hip_y + 3 * k),
                   (hip_x - tw / 2 - 1 - fx_ * (1 + flut), hip_y + 3 * k)]
            B.solid(g_poly(pts), C["cape"], -1 if _cos(phi) > 0 else 0)
        elif kind == "shield":
            hx1, hy1, _ = hands[1]
            if P.get("shield_up"):
                hx1, hy1 = hx1 + fx_ * 2, hy1 - 2
            w_ = 2.5 * k * (0.5 + 0.5 * abs(_cos(phi))) if topdown else 1.5 * k
            B.solid(g_ell(hx1 + 0.5, hy1 + 0.5, w_ + 0.5, 3 * k), C["metal"], 0)
            B.detail(vc.Shape(vc.p_ellipse(hx1 + 0.5, hy1 + 0.5, 0.6), tone(C["accent"], 1)))
        elif kind == "weapon":
            draw_weapon(B, A, hands[0][0], hands[0][1], P["wa"], P["plane"], fx_, fy_, rx_, ry_, k)
        elif kind == "bow":
            hx1, hy1, _ = hands[1]
            pts = [(hx1 + 2.5 * fx_ * _cos(a), hy1 + 4 * k * _sin(a)) for a in range(-80, 81, 20)]
            dr = P.get("draw", 0)
            mid = (hx1 - fx_ * 2.5 * dr, hy1)
            B.colour(g_polyline([pts[0], mid, pts[-1]], 0.6), tone(C["metal"], 1))
            B.solid(g_polyline(pts, 1.2), C["wood"], 0, flat=True)
            if motion == "shoot" and dr > 0.05:
                B.solid(g_line(mid, (mid[0] + fx_ * 7, mid[1] + fy_ * 7), 1), C["wood"], 1, flat=True)

    body = B.nodes()
    # whole-body transforms
    body = tf(body, m_squash(P["sq"][0], P["sq"][1], ox, A["gy"] + P["dy"]))
    if P["lie"] > 0:
        body = tf(body, lie_down(P["lie"], ox, A["gy"] + P["dy"], fx_ if abs(fx_) > 0.2 else 1.0, topdown, phi))
        body = tf(body, keep_in_cell(body, W, A["gy"] + 2.2))
    if P["erode"] > 0:
        body = erode_nodes(body, P["erode"], W, H, seed=3, mote=_mix(tone(C["top"], 1), WHITE, 0.5))
    frame = []
    if P["ghosts"]:
        gc = tone(A["elem"], 1)
        for g in range(P["ghosts"], 0, -1):
            gh = tint_nodes(body, gc, 0.7)
            frame.append(vc.Group(tf(gh, vc.translate(-fx_ * 4 * g, -fy_ * 4 * g)), opacity=0.45 / g))
    frame += body
    # effects on top (not outlined)
    if P["smear"] and P.get("wa") is not None:
        frame += smear_nodes(A, hands[0][0], hands[0][1], P["smear"], P["plane"], fx_, fy_, rx_, ry_, k)
    if P.get("thrust"):
        tip = (hands[0][0] + fx_ * WEAPONS[wkind] * k, hands[0][1] + fy_ * WEAPONS[wkind] * k)
        frame += streaks([((tip[0] - fx_ * 6, tip[1] - fy_ * 6 + o * 1.5), (tip[0] - fx_ * 2, tip[1] - fy_ * 2 + o * 1.5))
                          for o in (-1, 1)], 200)
    if P["glow"]:
        for j in (0, 1):
            frame += glow_nodes(hands[j][0] + 0.5, hands[j][1] - 0.5, P["glow"], A["elem"], phase=i)
    for fx in P["fx"]:
        if fx[0] == "stars":
            frame += stars_nodes(hx, hy - hr - 1, fx[1], C)
        elif fx[0] == "speed":
            frame += streaks([((fx[1] - fx_ * 5, fx[2] + o * 2), (fx[1] - fx_ * 2, fx[2] + o * 2)) for o in (-1, 1)],
                             190)
        elif fx[0] == "dust":
            frame += [vc.Shape(g_union(*[g_ell(ox - fx_ * (3 + q * 3 + fx[1] * 4), A["gy"] - 1 - q % 2,
                                                 1.5 - q * 0.3, 1.2) for q in range(3)]),
                               alpha(tone(C["dust"], 1), 170))]
    sh = []
    if A["shadow"] != "none":
        ssc = P.get("shadow", 1.0) if P["lie"] <= 0 else 1.0 + 0.5 * P["lie"]
        sw_ = (10 * k) * ssc
        sh = shadow_nodes(A["cx"] + P["dx"] + (P.get("dx_f", 0) - P["knock"]) * fx_
                          - (fx_ * 5 * P["lie"] if not topdown else 0),
                          A["gy"] + 1, sw_, 3 * k * min(1.0, ssc), A["shadow_col"])
        if P["erode"] > 0:
            sh = [vc.Group(sh, opacity=max(0.0, 1 - P["erode"]))]
    return frame, sh, P.get("event"), (hx, hy - hr)


def keep_in_cell(nodes, W, floor_y, m=1.0):
    """A fallen body can stick out past the cell (a long staff, the head) or sink under the ground line: slide it
    back so it rests on the ground and stays whole in the sheet."""
    bb = vc.nodes_bbox(nodes)
    if bb is None:
        return None
    x0, y0, x1, y1 = bb
    dx = (m - x0) if x0 < m else ((W - m) - x1 if x1 > W - m else 0.0)
    dy = (floor_y - y1) if y1 > floor_y else 0.0
    return vc.translate(dx, dy) if (dx or dy) else None


def lie_down(u, px, py, fsign, topdown, phi):
    """Fall backwards: rotate about the feet, then slide so the body rests on the ground line."""
    sgn = 1 if fsign >= 0 else -1
    deg = 90 * u * sgn
    if topdown and abs(_cos(phi)) > 0.6:  # facing the camera or away: fall sideways, to the left
        deg = 90 * u
        sgn = 1
    # counter-clockwise on screen (y points down), like a pixel image rotated by +deg
    return vc.mul(vc.translate(sgn * 7 * u, 2 * u), vc.around(px, py, vc.rotate(-deg)))


def _head_outline(r, hat, hair, hx, hy):
    """The head's silhouette (hair or hat): a circle, a slightly larger one under a hood, spikes for spiky hair."""
    spiky = hair == "spiky" and hat in ("none", "band")
    extra0 = 0.12 if hat == "hood" else 0.0
    if not spiky:
        return vc.p_ellipse(hx, hy, r * (1 + extra0))
    pts = []
    for q in range(180):
        a = 2 * math.pi * q / 180
        rho = 1.0
        if math.cos(a) > 0.17:
            rho += 0.28 * max(0.0, math.cos(a * 5 + 0.6)) ** 2
        pts.append((hx + r * rho * math.sin(a), hy - r * rho * math.cos(a)))
    return vc.p_polygon(pts)


def _face_region(r, lam_f, win, ny0, ny1, hx, hy):
    """The skin part of a head seen on a sphere: longitudes within `win` of the face direction, rows ny0..ny1.
    A meridian at longitude L projects to x = sin(L) * sqrt(1 - y^2), so the region is bounded by two such arcs."""
    lo, hi = max(lam_f - win, -90.0), min(lam_f + win, 90.0)
    if lo >= hi or ny0 >= ny1:
        return None
    steps = 16
    ys = [ny0 + (ny1 - ny0) * s / steps for s in range(steps + 1)]
    left = [(hx + r * _sin(lo) * math.sqrt(max(0.0, 1 - y * y)), hy + r * y) for y in ys]
    right = [(hx + r * _sin(hi) * math.sqrt(max(0.0, 1 - y * y)), hy + r * y) for y in ys]
    return vc.p_polygon(left + right[::-1])


def draw_head(B, A, hx, hy, r, phi, eyes, eye_scale=1.0):
    C = A["colors"]
    hat = A["hat"]
    hair = A["hair"]
    lam_f = phi  # face longitude: 0 = toward the camera
    win = 50 if hat == "helmet" else (55 if hat == "hood" else 68)
    sil = _head_outline(r, hat, hair, hx, hy)
    hr_ramp = C["metal"] if hat == "helmet" else (C["cape"] if hat == "hood" else C["hair"])
    if hair == "bald" and hat in ("none", "band", "horns"):
        face = vc.p_ellipse(hx, hy, r)
        B.solid(face, C["skin"])
    else:
        B.solid(sil, hr_ramp)
        ny0 = -0.28 if hat in ("none", "band", "horns") else -0.1
        ny1 = 0.55 if hat == "helmet" else 1.0
        face = _face_region(r, lam_f, win, ny0, ny1, hx, hy)
        if face is not None:
            if hat == "helmet":  # only a narrow opening around the visor slit shows
                y = math.floor(hy + r * 0.12)
                B.inside(face, vc.p_rect(hx - r - 1, y, hx + r + 1, y + 2), shade(C["skin"], 0, face))
                B.inside(face, vc.p_rect(hx - r - 1, y, hx + r + 1, y + 1), tone(C["metal"], -2))
            else:
                B.colour(face, shade(C["skin"], 0, face))
    # eyes
    for s in (-1, 1):
        lam = lam_f + s * 28
        if _cos(lam) < 0.2 or (hat == "helmet" and _cos(lam) < 0.35):
            continue
        ex = math.floor(hx + r * 0.78 * _sin(lam))
        ey = math.floor(hy + r * 0.12)
        B.detail(eye_nodes(eyes, ex, ey, A["eye"], tone(C["skin"], -1), s, eye_scale))
    if hat == "band":
        y = round(hy - r * 0.35)
        B.inside(sil, vc.p_rect(hx - r, y, hx + r, y + 1), tone(C["accent"], 0))
    if hat == "horns":
        for s in (-1, 1):
            lam = lam_f + s * 70
            if _cos(lam) < -0.5:
                continue
            bx = hx + r * 0.7 * _sin(lam)
            B.solid(g_polyline([(bx, hy - r * 0.6), (bx + s * 1.5 * (0.4 + abs(_cos(lam))), hy - r - 2),
                                (bx + s * 2.5 * (0.3 + abs(_cos(lam))), hy - r - 3)], 2), C["horn"], 1)
    if hat == "wizard":
        bx = hx - _sin(phi) * 1.5
        B.solid(g_ell(hx, hy - r * 0.55, r + 2, 1.6), C["cape"], -1)
        cone = g_poly([(hx - r + 1, hy - r * 0.55), (hx + r - 1, hy - r * 0.55), (bx - _sin(phi) * 3, hy - r - 7)])
        B.solid(cone, C["cape"], 0)
        yb = hy - r * 0.55 - 1
        B.inside(cone, g_rect(hx - r + 2, yb, hx + r - 2, yb), tone(C["accent"], 1))
    if hat == "helmet" and A.get("plume"):
        bx = hx - _sin(phi) * 1
        B.solid(g_polyline([(bx, hy - r), (bx - _sin(phi) * 2, hy - r - 3), (bx - _sin(phi) * 5, hy - r - 2)], 2),
                C["cape"], 0)


def eye_nodes(eyes, ex, ey, ink, skin_dark, s, sc=1.0):
    """The eye drawn in grid square (ex, ey) (two rows tall when open)."""
    def R(x0, y0, x1, y1, c=ink, rr=0.0):
        cx, cy = ex + 0.5, ey + 1
        p = [(cx + (x - cx) * sc, cy + (y - cy) * sc) for x, y in ((x0, y0), (x1, y1))]
        if rr:
            return vc.Shape(vc.p_roundrect(p[0][0], p[0][1], p[1][0], p[1][1], rr * sc), c)
        return vc.Shape(vc.p_rect(p[0][0], p[0][1], p[1][0], p[1][1]), c)
    if eyes == "open":
        return vc.Group([R(ex, ey, ex + 1, ey + 2, rr=0.45)])
    if eyes == "closed":
        return vc.Group([R(ex - 0.1, ey + 1.1, ex + 1.1, ey + 1.9, rr=0.3)])
    if eyes == "hurt":
        return vc.Group([vc.Shape(vc.p_capsule(ex + 0.5 - 0.4 * sc - (0.6 * sc if s < 0 else 0), ey + 1.5,
                                               ex + 0.5 + 0.4 * sc + (0.6 * sc if s > 0 else 0), ey + 1.5, 0.8 * sc),
                                  ink)])
    if eyes == "x":
        cx, cy = ex + 0.5, ey + 1
        d = 0.95 * sc
        return vc.Group([vc.Shape(g_union(vc.p_capsule(cx - d, cy - d, cx + d, cy + d, 0.6 * sc),
                                           vc.p_capsule(cx - d, cy + d, cx + d, cy - d, 0.6 * sc)), ink)])
    if eyes == "dizzy":
        return vc.Group([R(ex, ey, ex + 1, ey + 1, rr=0.4), R(ex, ey + 1, ex + 1, ey + 2, c=skin_dark)])
    if eyes == "angry":
        return vc.Group([R(ex, ey, ex + 1, ey + 2, rr=0.45),
                         vc.Shape(vc.p_capsule(ex + 0.5 - s * 1.1, ey - 1, ex + 0.5 + s * 0.2, ey - 0.2, 0.7), ink)])
    return vc.Group([])


def _wdir(a, plane, fx_, fy_, rx_, ry_):
    if plane == "h":
        return _cos(a) * rx_ + _sin(a) * fx_, _cos(a) * ry_ + _sin(a) * fy_
    # raised weapons lean a little toward the hand's side so they don't cover the face in top-down views
    lean = 0.35 * max(0.0, _cos(a)) if fy_ else 0.0
    return _sin(a) * fx_ + lean * rx_, -_cos(a) + _sin(a) * fy_


def draw_weapon(B, A, hx, hy, a, plane, fx_, fy_, rx_, ry_, k):
    C = A["colors"]
    w = A["weapon"]
    L = WEAPONS[w] * k
    dx, dy = _wdir(a, plane, fx_, fy_, rx_, ry_)
    nrm = math.hypot(dx, dy) or 1
    ux, uy = dx / nrm, dy / nrm
    flat = 0.55 + 0.45 * nrm if plane == "h" else 1.0  # foreshortening in the ground plane
    tip = (hx + dx * L, hy + dy * L)
    if w in ("sword", "dagger"):
        g0 = (hx + ux * 1.2 - uy * 1.6, hy + uy * 1.2 + ux * 1.6)
        g1 = (hx + ux * 1.2 + uy * 1.6, hy + uy * 1.2 - ux * 1.6)
        bw = 2 if w == "sword" and flat > 0.7 else 1.2
        b0 = (hx + ux * 1.5, hy + uy * 1.5)
        # blade: a long tapered shape with a pointed tip
        nx, ny = -uy * bw / 2, ux * bw / 2
        blade = vc.p_polygon([(b0[0] + 0.5 + nx, b0[1] + 0.5 + ny), (tip[0] + 0.5 - ux * bw * 0.6 + nx,
                                                                      tip[1] + 0.5 - uy * bw * 0.6 + ny),
                              (tip[0] + 0.5 + ux * 0.6, tip[1] + 0.5 + uy * 0.6),
                              (tip[0] + 0.5 - ux * bw * 0.6 - nx, tip[1] + 0.5 - uy * bw * 0.6 - ny),
                              (b0[0] + 0.5 - nx, b0[1] + 0.5 - ny)])
        B.solid(blade, C["metal"], 1)
        B.detail(vc.Shape(g_line((b0[0] + ux, b0[1] + uy), (tip[0] - ux * 1.5, tip[1] - uy * 1.5), 0.4),
                          alpha(WHITE, 150)))
        B.solid(g_line(g0, g1, 1.1), C["accent"], 0, flat=True)
        B.solid(g_line((hx - ux * 1.5, hy - uy * 1.5), (hx, hy), 1.1), C["wood"], -1, flat=True)
    elif w in ("axe", "hammer"):
        B.solid(g_line((hx - ux * 1.5, hy - uy * 1.5), tip, 1.1), C["wood"], 0, flat=True)
        bx, by = hx + dx * (L - 1.5), hy + dy * (L - 1.5)
        if w == "axe":
            head = vc.p_smooth([(bx - ux * 1.5 + 0.5, by - uy * 1.5 + 0.5), (bx + ux * 1.5 + 0.5, by + uy * 1.5 + 0.5),
                                (bx + ux * 2.7 - uy * 3.6 + 0.5, by + uy * 2.7 + ux * 3.6 + 0.5),
                                (bx - uy * 4.1 + 0.5, by + ux * 4.1 + 0.5),
                                (bx - ux * 2.7 - uy * 3.6 + 0.5, by - uy * 2.7 + ux * 3.6 + 0.5)], tension=0.25)
        else:
            head = vc.p_capsule(bx - uy * 2.5 + 0.5, by + ux * 2.5 + 0.5, bx + uy * 2.5 + 0.5, by - ux * 2.5 + 0.5, 3)
        B.solid(head, C["metal"], 0)
    elif w in ("spear", "staff"):
        B.solid(g_line((hx - ux * 3, hy - uy * 3), tip, 1.1), C["wood"], 0, flat=True)
        if w == "spear":
            b0 = (tip[0] - ux * 2.5 + 0.5, tip[1] - uy * 2.5 + 0.5)
            B.solid(vc.p_polygon([(b0[0] - uy * 1.1, b0[1] + ux * 1.1), (tip[0] + 0.5 + ux * 1.6, tip[1] + 0.5 + uy * 1.6),
                                  (b0[0] + uy * 1.1, b0[1] - ux * 1.1)]), C["metal"], 1)
        else:
            orb = g_ell(tip[0] + 0.5, tip[1] + 0.5, 1.6 * k, 1.6 * k)
            B.solid(orb, A["elem"], 0)
            B.detail(vc.Shape(vc.p_ellipse(tip[0] + 0.1, tip[1] + 0.1, 0.5), alpha(WHITE, 220)))


def smear_nodes(A, hx, hy, arc, plane, fx_, fy_, rx_, ry_, k):
    """A crescent of the weapon's sweep between the previous and current angle."""
    a0, a1 = arc
    L = WEAPONS[A["weapon"]] * k
    steps = max(3, int(abs(a1 - a0) / 8))
    outer, inner = [], []
    for s in range(steps + 1):
        a = _lerp(a0, a1, s / steps)
        dx, dy = _wdir(a, plane, fx_, fy_, rx_, ry_)
        w = 0.25 + 0.75 * (s / steps)
        outer.append((hx + dx * (L + 0.5), hy + dy * (L + 0.5)))
        inner.append((hx + dx * (L - 1.5 - 3 * w), hy + dy * (L - 1.5 - 3 * w)))
    body = g_union(g_poly(outer + inner[::-1]), g_polyline(outer, 1))
    return [vc.Shape(body, alpha(tone(A["elem"], 1), 210)),
            vc.Shape(g_polyline(outer[len(outer) // 3:], 0.9), WHITE)]


# ============================================================================= animal rig

def animal_pose(motion, t, i, n, A):
    P = dict(dx=0.0, dy=0.0, pitch=0.0, head=(0.0, 0.0), legs=[0, 0, 0, 0], lift=[0, 0, 0, 0], eyes="open",
             mouth=0, tail=0.0, ear=0.0, sq=(1.0, 1.0), fx=[], event=None, wing=0.0, fold=0.0, rear=0.0,
             shadow=1.0, erode=0.0)
    sp = A["species"]
    gait = A["gait"]
    s2 = math.sin(2 * math.pi * t)
    if motion == "idle":
        P["sq"] = (1.0, 1.0 if (i * 2 // max(1, n)) % 2 == 0 else 0.94)
        P["tail"] = s2
        P["ear"] = 1.0 if i == n // 2 else 0.0
        P["head"] = (0, 0.5 if (i * 2 // max(1, n)) % 2 else 0)
        if n >= 6 and i == n - 1:
            P["eyes"] = "closed"
        if sp == "bird":
            P["head"] = (1 if i % 4 == 2 else 0, 1 if i % 4 == 2 else 0)
    elif motion in ("walk", "run"):
        fast = motion == "run"
        if gait == "hop" or sp == "bird":
            u = (t * (2 if fast and sp == "bird" else 1)) % 1
            h = math.sin(math.pi * u) * (3 if not fast else 4)
            P["dy"] = -h
            P["shadow"] = 1 - 0.08 * h
            sw = 35 * math.cos(2 * math.pi * u)
            P["legs"] = [sw, sw, -sw, -sw]
            P["sq"] = (1.08, 0.92) if u < 0.12 or u > 0.88 else (0.96, 1.05)
            P["ear"] = -0.6 * math.sin(math.pi * u)
        else:
            amp = 32 if fast else 24
            ph = [0.0, 0.5, 0.5, 0.0] if not fast else [0.0, 0.12, 0.5, 0.62]
            P["legs"] = [amp * math.sin(2 * math.pi * (t + p)) for p in ph]
            P["lift"] = [max(0.0, math.sin(2 * math.pi * (t + p))) * (1.5 if fast else 1) for p in ph]
            P["dy"] = -abs(s2) * (1.2 if fast else 0.6)
            if fast:
                P["pitch"] = 1.0 * math.sin(2 * math.pi * t)
                P["head"] = (0.5, 0.5 * math.sin(2 * math.pi * t))
        P["tail"] = s2 * (1.5 if fast else 1)
        if sp == "bird" and fast:
            P["wing"] = 0.6 + 0.4 * s2
    elif motion == "attack":
        if sp == "bear":
            up = _keys(t, [(0, 0), (0.35, 1), (0.55, 0.3), (1, 0)])
            P["rear"] = up * 0.45
            P["paw"] = _keys(t, [(0, 0), (0.35, -60), (0.5, 80), (1, 0)])
            P["mouth"] = 1 if 0.2 < t < 0.6 else 0
            if 0.45 <= t < 0.45 + 1 / n:
                P["event"] = "strike"
            P["smear_paw"] = 0.4 <= t < 0.62
        else:
            P["dx"] = _keys(t, [(0, 0), (0.3, -1.5), (0.45, 3.5), (0.7, 2.5), (1, 0)])
            P["head"] = (_keys(t, [(0, 0), (0.3, -1), (0.45, 2), (1, 0)]),
                         _keys(t, [(0, 0), (0.3, -1), (0.45, 1.5 if sp in ("boar", "deer") else 0.5), (1, 0)]))
            P["mouth"] = 1 if 0.35 < t < 0.65 and sp not in ("boar", "deer") else 0
            P["pitch"] = _keys(t, [(0, 0), (0.3, -1), (0.45, 1.5), (1, 0)])
            P["legs"] = [_keys(t, [(0, 0), (0.3, -15), (0.45, 30), (1, 0)])] * 2 + \
                        [_keys(t, [(0, 0), (0.3, 20), (0.45, -30), (1, 0)])] * 2
            if 0.4 <= t < 0.4 + 1 / n:
                P["event"] = "strike"
            P["bite"] = 0.4 <= t < 0.62
    elif motion == "hurt":
        kk = 1 - t
        P["dx"] = -2.5 * kk
        P["head"] = (-1 * kk, -1 * kk)
        P["eyes"] = "hurt"
        P["ear"] = -1
        P["sq"] = (0.94, 1.04) if i == 0 else (1.0, 1.0)
        if i == 0:
            P["event"] = "hit"
    elif motion == "stun":
        P["dx"] = round(math.sin(2 * math.pi * t))
        P["eyes"] = "dizzy"
        P["fx"] = [("stars", t)]
        P["ear"] = -1
        P["head"] = (0, 1)
    elif motion == "death":
        u = _ease(t / 0.6)
        P["fold"] = u
        P["dy"] = 0.0
        P["head"] = (-0.5 * u, 2.5 * u)
        P["eyes"] = "hurt" if t < 0.15 else "x"
        P["ear"] = -1
        P["tail"] = -1
        if i == 0:
            P["event"] = "hit"
        if u >= 1 and _ease((i - 1) / n / 0.6) < 1:
            P["event"] = "ground"
    elif motion == "special":
        sp_m = A["special"]
        if sp_m == "fly":
            P["dy"] = -6 - 1.5 * s2
            P["wing"] = s2
            P["legs"] = [60, 60, 60, 60]
            P["shadow"] = 0.55
        elif sp_m == "sniff":
            P["head"] = (0.5 if i % 2 else 0, 0.5 if i % 2 else 0)
            P["ear"] = 0.8 * s2
            P["sq"] = (1.0, 0.96)
        elif sp_m == "charge":
            amp = 36
            ph = [0.0, 0.12, 0.5, 0.62]
            P["legs"] = [amp * math.sin(2 * math.pi * (t + p)) for p in ph]
            P["lift"] = [max(0.0, math.sin(2 * math.pi * (t + p))) * 1.5 for p in ph]
            P["head"] = (1.5, 2.0)
            P["pitch"] = 1.0
            P["fx"] = [("dust", t)]
        elif sp_m == "pounce":
            if t < 0.3:
                P["sq"] = (1.08, 0.86)
                P["head"] = (0, 1)
            else:
                u = (t - 0.3) / 0.7
                P["dy"] = -math.sin(math.pi * u) * 6
                P["dx"] = u * 4
                P["legs"] = [50, 50, -50, -50] if u < 0.6 else [30, 30, -10, -10]
                P["pitch"] = 1 if u < 0.5 else -1
                P["shadow"] = 1 - 0.07 * -P["dy"]
        elif sp_m == "graze":
            down = _keys(t, [(0, 0), (0.25, 1), (0.8, 1), (1, 0)])
            P["graze"] = down
            P["mouth"] = 1 if (0.3 < t < 0.8 and i % 2) else 0
        elif sp_m == "howl":
            up = _keys(t, [(0, 0), (0.25, 1), (0.85, 1), (1, 0)])
            P["howl"] = up
            P["mouth"] = 1 if 0.25 < t < 0.85 else 0
            P["sq"] = (0.97, 1.03) if up > 0.5 else (1.0, 1.0)
            P["fx"] = [("notes", t)] if 0.3 < t < 0.85 else []
        elif sp_m == "stand":
            up = _keys(t, [(0, 0), (0.3, 1), (0.75, 1), (1, 0)])
            P["rear"] = up
            P["mouth"] = 1 if 0.35 < t < 0.75 else 0
    return P



def animal_frame(A, motion, i, n):
    W, H = A["W"], A["H"]
    C = A["colors"]
    sp = SPECIES[A["species"]]
    t = i / n
    P = animal_pose(motion, t, i, n, A)
    bl, bh = sp["body"]
    ll, lw = sp["leg"]
    r = sp["head"]
    bird = A["species"] == "bird"
    gy = A["gy"]
    bx = A["cx"] - 1 + P["dx"] - (2 if A["species"] in ("deer", "wolf") else 0)
    fold = P["fold"]
    by = gy - ll - bh / 2 + 1 + P["dy"] + fold * (ll - 0.5)
    fur, belly = C["fur"], C["belly"]
    parts = []
    rear = P["rear"]
    # legs: 0 front-near, 1 front-far, 2 back-near, 3 back-far
    fxj, bxj = bx + bl / 2 - 3, bx - bl / 2 + 3
    jy = by + bh / 2 - 2
    for j in range(4 if not bird else 2):
        front = j in (0, 1)
        near = j in (0, 2)
        x0 = (fxj if front else bxj) + (0 if near else 1)
        if bird:
            x0 = bx + (0 if j == 0 else -1)
        y0 = jy
        sw = P["legs"][j]
        if fold > 0:
            sw = _lerp(sw, (75 if front else -75), fold)
        lift = P["lift"][j]
        L = ll * (1 - 0.4 * fold)
        if rear > 0 and front:
            sw = _lerp(sw, 100, rear)
            L = ll * 0.8
        xf = x0 + L * _sin(sw)
        yf = y0 + L * _cos(sw) - lift
        dep = 0.5 if near else -0.5
        parts.append((dep, "leg", (x0, y0, xf, yf, near, front)))
    parts.append((0.0, "body", None))
    parts.append((0.6, "head", None))
    parts.append((-0.6 if not bird else 0.7, "tail", None))
    if bird:
        parts.append((0.65, "wing", None))
    parts.sort(key=lambda p: p[0])

    pitch = P["pitch"]
    graze = P.get("graze", 0.0)
    howl = P.get("howl", 0.0)
    ndx, ndy = sp["neck"]
    hx = bx + bl / 2 + ndx + P["head"][0] + graze * 2
    hy = by - bh / 2 + ndy + P["head"][1] + pitch + graze * (ll + bh / 2 + 1 - ndy) - howl * 3
    rot_body = 50 * rear if rear > 0 else 0.0
    B = Body(A["outline"])
    for dep, kind, data in parts:
        if kind == "leg":
            x0, y0, xf, yf, near, front = data
            if bird:
                B.solid(g_line((x0, y0), (xf, yf), 0.9), C["beak"], 0, flat=True)
                B.solid(vc.p_roundrect(round(xf), round(yf), round(xf) + 2, round(yf) + 1, 0.35), C["beak"], -1,
                        flat=True)
                continue
            kx = (x0 + xf) / 2 + (0.6 if front else -0.8)
            ky = (y0 + yf) / 2
            B.solid(g_polyline([(x0, y0), (kx, ky), (xf, yf)], lw), fur, 0 if near else -1)
            hx0 = xf - lw / 2
            B.solid(vc.p_roundrect(hx0, yf - 0.5, hx0 + lw + (1 if lw >= 3 else 0), yf + 1, 0.4), C["hoof"],
                    -1 if not near else 0, flat=True)
        elif kind == "body":
            top = by - bh / 2
            path = g_ell(bx + 0.5, by + 0.5 - pitch * 0.3, bl / 2, bh / 2)
            if A["species"] in ("boar", "bear"):
                path = g_union(path, g_ell(bx - bl * 0.12, by - pitch * 0.2, bl * 0.42, bh * 0.52))
            B.solid(path, fur)
            if C["belly"] is not C["fur"]:
                B.inside(path, g_ell(bx + 1, by + bh * 0.35, bl * 0.38, bh * 0.28), tone(belly, 1))
            if A.get("spots"):
                for q in range(5):
                    sx = round(bx - bl / 2 + 3 + q * (bl - 6) / 4)
                    sy = round(top + 2 + (q % 2))
                    B.inside(path, vc.p_ellipse(sx + 0.5, sy + 0.5, 0.65), tone(C["belly"], 1))
            if sp.get("mane"):
                tufts = []
                for q in range(int(bl * 0.6)):
                    if q % 2 == 0:
                        x = bx + bl / 2 - 2 - q
                        tufts.append(g_poly([(x - 0.7, top + 0.6 + pitch * 0.2), (x + 0.1, top - 1.1 + pitch * 0.2),
                                             (x + 0.8, top + 0.6 + pitch * 0.2)]))
                B.solid(g_union(*tufts), fur, -1, flat=True)
        elif kind == "head":
            draw_animal_head(B, A, sp, hx, hy, r, P, bx, by, bl, bh)
        elif kind == "tail":
            draw_tail(B, A, sp, bx - bl / 2, by - bh / 4 + pitch * 0.3, P)
        elif kind == "wing":
            w = P["wing"]
            wx, wy = bx - 1, by - 1
            if abs(w) < 0.01 and motion != "special":
                path = g_ell(wx - 0.5, wy + 0.5, 3, 2)
            else:
                tipy = wy - 4 * w
                path = vc.p_smooth([(wx + 2.5, wy - 0.5), (wx - 1.5, wy + 0.5), (wx - 2.5, tipy + 0.5),
                                    (wx + 1.5, tipy - 0.5 if w > 0 else tipy + 1.5)], tension=0.2)
            B.solid(path, fur, -1)
            # two feather lines across the wing
            B.inside(path, g_union(*[g_line((wx - 2 + q * 1.5, wy - 3), (wx - 1 + q * 1.5, wy + 3), 0.35)
                                     for q in range(2)]), tone(fur, -2))
    body = B.nodes()
    if rot_body:
        body = tf(body, vc.around(bx - bl / 2 + 2, gy, vc.rotate(-rot_body)))
    body = tf(body, m_squash(P["sq"][0], P["sq"][1], bx, gy))
    frame = list(body)
    if P.get("bite"):
        cx_, cy_ = hx + r + sp["snout"][0] + 1, hy + 1
        frame += [vc.Shape(g_polyline([(cx_, cy_ - 3), (cx_ + 2, cy_ - 1), (cx_ + 2, cy_ + 1), (cx_, cy_ + 3)], 0.9),
                           alpha(WHITE, 220))]
    if P.get("smear_paw"):
        cx_, cy_ = hx + 2, hy + 3
        frame += streaks([((cx_ + q * 2, cy_ - 4 + q), (cx_ + 3 + q * 2, cy_ + 3 + q)) for q in range(3)], 220, 0.9)
    for fx in P["fx"]:
        if fx[0] == "stars":
            frame += stars_nodes(hx, hy - r - 2, fx[1], C, rx=max(4, r + 1))
        elif fx[0] == "dust":
            frame += [vc.Shape(g_union(*[g_ell(bx - bl / 2 - 2 - q * 3 - fx[1] * 3, gy - 1 - q % 2, 1.6 - q * 0.3, 1.2)
                                         for q in range(3)]), alpha(tone(C["dust"], 1), 170))]
        elif fx[0] == "notes":
            u = (fx[1] - 0.3) / 0.55
            for q in range(2):
                uu = (u + q * 0.5) % 1
                x, y = round(hx + 3 + uu * 4), round(hy - r - 2 - uu * 6)
                if 0 <= x < W - 1 and 0 <= y < H - 2:
                    frame += note_nodes(x, y, alpha(tone(C["accent"], 1), 255 * (1 - uu)))
    sh = shadow_nodes(bx, gy + 1, (bl + 2) * P["shadow"], 3 * min(1.0, P["shadow"]), A["shadow_col"])
    return frame, sh, P.get("event"), (hx, hy - r)


def note_nodes(x, y, c):
    """A small music note whose head sits in grid square (x, y + 1)."""
    return [vc.Shape(g_union(vc.p_ellipse(x + 0.45, y + 1.55, 0.6, 0.45),
                             vc.p_rect(x + 0.85, y - 0.4, x + 1.15, y + 1.5),
                             vc.p_polygon([(x + 1.15, y - 0.4), (x + 2.0, y + 0.2), (x + 1.15, y + 0.3)])), c)]


def draw_animal_head(B, A, sp, hx, hy, r, P, bx, by, bl, bh):
    C = A["colors"]
    fur = C["fur"]
    kind = A["species"]
    howl = P.get("howl", 0.0)
    # neck
    B.solid(g_line((bx + bl / 2 - 2, by - bh / 2 + 2), (hx, hy + 1), max(2, int(r * 1.3))), fur, 0)
    # ears behind the head
    ear = P["ear"]
    et = sp["ears"]
    ears = []
    if et == "long":
        for s, off in ((0, 0), (1, -1.5)):
            tilt = -1.5 + ear * 1.5
            ears.append(g_line((hx - 1 + off, hy - r + 1), (hx - 2 + off + tilt, hy - r - 5), 2.2))
    elif et == "pointy":
        for off in (0, -2):
            ears.append(g_poly([(hx - 1 + off, hy - r + 2), (hx + 1.5 + off, hy - r + 1), (hx + off - ear, hy - r - 2.5)]))
    elif et == "round":
        ears += [g_ell(hx - 1, hy - r + 1, 1.8, 1.8), g_ell(hx - 3.5, hy - r + 1.5, 1.6, 1.6)]
    elif et == "small":
        ears.append(g_poly([(hx - 2, hy - r + 2), (hx + 0.5, hy - r + 1), (hx + 1.5 + ear, hy - r - 1.5)]))
    elif et == "leaf":
        ears.append(vc.p_smooth([(hx - 1.5, hy - r + 2.5), (hx - 0.5, hy - r + 1), (hx - 4.5 - ear, hy - r - 1),
                                 (hx - 4.5, hy - r + 0.5)], tension=0.3))
    if ears:
        epath = g_union(*ears)
        B.solid(epath, fur, -1)
        if et == "long":
            B.inside(epath, g_line((hx - 1, hy - r), (hx - 2.5 + ear * 1.5, hy - r - 4), 0.9), tone(C["inner"], 1))
        elif et in ("pointy", "round"):
            B.inside(epath, g_ell(hx - 0.8, hy - r + 0.6, 0.7, 1.0), tone(C["inner"], 0))
    if A.get("antlers"):
        bx_, by_ = hx - 1, hy - r + 1
        B.solid(g_union(g_polyline([(bx_, by_), (bx_ - 1, by_ - 4), (bx_ - 3, by_ - 7)], 1),
                        g_polyline([(bx_ - 1, by_ - 4), (bx_ + 1, by_ - 6)], 1),
                        g_polyline([(bx_ - 2, by_ - 6), (bx_ - 4, by_ - 6)], 1)), C["horn"], 1, flat=True)
    # skull
    skull = g_ell(hx + 0.5, hy + 0.5, r, r * 0.9)
    B.solid(skull, fur)
    # snout (points up when howling)
    sl, sh_ = sp["snout"]
    if kind == "bird":
        beak = vc.p_polygon([(hx + r, hy - 0.5), (hx + r + sl + 1, hy + (1 if not P["mouth"] else 0.5)),
                             (hx + r, hy + 1.5)])
        B.solid(beak, C["beak"], 0, flat=True)
        if P["mouth"]:
            B.detail(vc.Shape(g_line((hx + r, hy + 0.5), (hx + r + sl - 0.5, hy + 0.6), 0.4), tone(C["beak"], -2)))
    else:
        sx = hx + r - 1 + sl / 2 - howl * 1.5
        sy = hy + 1 - howl * (r * 0.7)
        snout = g_ell(sx + 0.5, sy + 0.5, sl / 2 + 1.2, sh_ / 2 + 0.2)
        B.solid(snout, C["belly"] if kind not in ("boar", "bear") else fur, 0 if kind != "bear" else 1)
        nx, ny = round(sx + sl / 2 + 0.7), round(sy - 0.2)
        nh = 2 if kind == "boar" else 1
        B.colour(vc.p_roundrect(nx - 0.1, ny, nx + 1.1, ny + nh, 0.45), C["nose"])
        if P["mouth"]:
            mx = round(sx - sl / 2)
            my = round(sy + sh_ / 2)
            B.colour(vc.p_roundrect(mx, my, round(sx + sl / 2 + 1), my + 1, 0.4), C["mouth"])
        if sp.get("tusks"):
            tx, ty = round(sx + sl / 2 - 1), round(sy + sh_ / 2)
            B.colour(vc.p_smooth([(tx, ty + 1), (tx + 1, ty + 1), (tx + 1.6, ty - 2.6), (tx + 0.6, ty - 2.2)],
                                 tension=0.2), tone(C["tusk"], 1))
    # eye
    ex, ey = math.floor(hx + r * 0.35), math.floor(hy - r * 0.25)
    eye = P["eyes"]
    eh = 2 if r >= 5 else 1
    if eye == "open":
        B.detail(vc.Shape(vc.p_roundrect(ex, ey, ex + 1, ey + eh, 0.45), A["eye"]))
        if eh == 2:
            B.detail(vc.Shape(vc.p_ellipse(ex + 0.65, ey + 0.45, 0.22), alpha(WHITE, 230)))
    elif eye in ("closed", "hurt"):
        B.detail(vc.Shape(vc.p_roundrect(ex - (1 if eye == "hurt" else 0), ey + eh - 0.8, ex + 1, ey + eh - 0.1,
                                         0.3), A["eye"]))
    elif eye == "x":
        B.detail(vc.Shape(g_union(vc.p_capsule(ex - 0.5, ey - 0.5, ex + 1.5, ey + 1.5, 0.55),
                                  vc.p_capsule(ex - 0.5, ey + 1.5, ex + 1.5, ey - 0.5, 0.55)), A["eye"]))
    elif eye == "dizzy":
        B.detail(vc.Shape(vc.p_ellipse(ex + 0.5, ey + 0.5, 0.5), A["eye"]))


def draw_tail(B, A, sp, tx, ty, P):
    C = A["colors"]
    tt = sp["tail"]
    w = P["tail"]
    if tt == "puff":
        B.solid(g_ell(tx - 0.5, ty + 0.5 + w * 0.3, 2, 2), C["belly"], 1)
    elif tt == "brush":
        pts = [(tx + 1, ty), (tx - 3, ty + 1 + w * 0.5), (tx - 6, ty - 1 + w), (tx - 8, ty - 3 + w * 1.5)]
        if w < -0.9:
            pts = [(tx + 1, ty), (tx - 3, ty + 2), (tx - 6, ty + 3), (tx - 8, ty + 3)]
        # a bushy tail: a smooth band that is widest in the middle and rounds off at the tip
        path = g_union(*[g_line(a, b, 3 + (0.6 if q == 1 else 0)) for q, (a, b) in enumerate(zip(pts, pts[1:]))])
        B.solid(path, C["fur"], 0)
        B.inside(path, vc.p_ellipse(pts[-1][0] + 0.5, pts[-1][1] + 0.5, 1.9), tone(C["tip"], 1))
    elif tt == "curl":
        B.solid(vc.p_arc_stroke(tx - 0.6, ty + 0.4 + w * 0.25, 1.4, 200, 520, 0.9), C["fur"], -1, flat=True)
    elif tt == "short":
        B.solid(g_ell(tx, ty + w * 0.3, 1.6, 1.6), C["fur"], 0)
    elif tt == "fan":
        B.solid(g_poly([(tx + 1, ty), (tx - 4, ty - 1 + w), (tx - 4.6, ty + 0.5 + w), (tx - 4, ty + 2 + w)]),
                C["fur"], -1)


# ============================================================================= mushroom rig

def mushroom_pose(motion, t, i, n):
    P = dict(dx=0.0, dy=0.0, cap=(0.0, 0.0), csq=(1.0, 1.0), ssq=(1.0, 1.0), feet=(0.0, 0.0), eyes="open",
             lean=0.0, fx=[], event=None, fall=0.0, puff=0.0)
    s2 = math.sin(2 * math.pi * t)
    if motion == "idle":
        up = (i * 2 // max(1, n)) % 2
        P["cap"] = (0, 1 if up else 0)
        P["ssq"] = (1.0, 0.92 if up else 1.0)
        if n >= 6 and i == n - 1:
            P["eyes"] = "closed"
    elif motion in ("walk", "run"):
        fast = motion == "run"
        P["feet"] = (2 * s2 * (1.4 if fast else 1), -2 * s2 * (1.4 if fast else 1))
        P["dy"] = -abs(s2) * (1.5 if fast else 1)
        P["lean"] = 1.5 if fast else 0.5
        P["cap"] = (0.5 * s2, 0)
    elif motion in ("attack", "combo"):
        u = (t * 2) % 1 if motion == "combo" else t
        P["dx"] = _keys(u, [(0, 0), (0.3, -2), (0.45, 4), (0.65, 3), (1, 0)])
        P["lean"] = _keys(u, [(0, 0), (0.3, -2), (0.45, 3), (1, 0)])
        P["cap"] = (_keys(u, [(0, 0), (0.3, -1), (0.45, 2), (1, 0)]), _keys(u, [(0, 0), (0.45, 1), (1, 0)]))
        P["csq"] = (1.1, 0.88) if 0.42 <= u < 0.6 else (1.0, 1.0)
        P["ssq"] = (1.12, 0.85) if 0.2 <= u < 0.35 else (1.0, 1.0)
        P["eyes"] = "angry"
        if 0.42 <= u < 0.42 + (1 / n) * (2 if motion == "combo" else 1):
            P["event"] = "strike"
            P["fx"] = [("impact",)]
    elif motion == "hurt":
        kk = 1 - t
        P["dx"] = -2.5 * kk
        P["lean"] = -2 * kk
        P["eyes"] = "hurt"
        P["csq"] = (1.08, 0.92) if i == 0 else (1.0, 1.0)
        if i == 0:
            P["event"] = "hit"
    elif motion == "stun":
        P["dx"] = round(math.sin(2 * math.pi * t))
        P["lean"] = 0.8 * s2
        P["eyes"] = "dizzy"
        P["fx"] = [("stars", t)]
    elif motion == "attack_stun":
        P["ssq"] = (_keys(t, [(0, 1), (0.3, 1.15), (0.42, 0.9), (1, 1)]), _keys(t, [(0, 1), (0.3, 0.82),
                                                                                (0.42, 1.12), (1, 1)]))
        P["csq"] = (_keys(t, [(0, 1), (0.3, 1.0), (0.42, 1.2), (0.6, 1.05), (1, 1)]),
                    _keys(t, [(0, 1), (0.3, 0.9), (0.42, 1.15), (0.6, 1.0), (1, 1)]))
        P["dy"] = -_keys(t, [(0, 0), (0.3, 0), (0.42, 3), (0.6, 0), (1, 0)])
        P["eyes"] = "angry" if t < 0.42 else "closed"
        P["puff"] = _clamp((t - 0.38) / 0.62)
        if 0.38 <= t < 0.38 + 1 / n:
            P["event"] = "stun"
    elif motion == "death":
        u = _ease(t / 0.7)
        P["fall"] = u
        P["eyes"] = "hurt" if t < 0.15 else "x"
        if i == 0:
            P["event"] = "hit"
        if u >= 1 and _ease((i - 1) / n / 0.7) < 1:
            P["event"] = "ground"
    return P



def mushroom_frame(A, motion, i, n):
    W, H = A["W"], A["H"]
    C = A["colors"]
    t = i / n
    P = mushroom_pose(motion, t, i, n)
    gy = A["gy"]
    cx = A["cx"] + P["dx"]
    fall = P["fall"]
    B = Body(A["outline"])
    # stem, feet and face (squashed together)
    mk = B.mark()
    sw, sh = 9, 8
    sx0 = cx - sw / 2 + P["lean"] * 0.5
    sy1 = gy - 1 + P["dy"]
    for f, fx_ in enumerate(P["feet"]):
        x = cx + (-2 if f == 0 else 2) + fx_
        lift = max(0.0, -fx_ if f == 0 else fx_) * 0.5 if motion in ("walk", "run") else 0
        B.solid(g_ell(x + 0.5, gy - 0.5 - lift + P["dy"] * 0.3, 1.8, 1.2), C["feet"], -1 if f else 0, flat=True)
    stem = vc.p_smooth([(sx0 + 1.5, sy1 - sh + 0.5), (sx0 + sw - 0.5, sy1 - sh + 0.5), (sx0 + sw + 0.5, sy1 - 1.5),
                        (sx0 + sw - 0.5, sy1 + 0.5), (sx0 + 1.5, sy1 + 0.5), (sx0 + 0.5, sy1 - 1.5)], tension=0.35)
    B.solid(stem, C["stem"])
    ey = round(sy1 - sh + 3)
    e = P["eyes"]
    ink = A["eye"]
    for s in (-1, 1):
        ex = round(cx + P["lean"] * 0.5 + 1 + s * 1.5)
        if e == "open":
            B.detail(vc.Shape(vc.p_roundrect(ex, ey, ex + 1, ey + 2, 0.45), ink))
        elif e == "angry":
            B.detail(vc.Shape(g_union(vc.p_roundrect(ex, ey, ex + 1, ey + 2, 0.45),
                                      vc.p_capsule(ex + 0.5 - s * 1.2, ey - 1.1, ex + 0.5 + s * 0.3, ey - 0.2, 0.7)),
                              ink))
        elif e in ("closed", "hurt"):
            paths = [vc.p_roundrect(ex - 0.1, ey + 1.1, ex + 1.1, ey + 1.9, 0.3)]
            if e == "hurt":
                paths.append(vc.p_capsule(ex + 0.5, ey + 1.5, ex + 0.5 + s * 1.0, ey + 0.4, 0.6))
            B.detail(vc.Shape(g_union(*paths), ink))
        elif e == "x":
            B.detail(vc.Shape(g_union(vc.p_capsule(ex - 0.5, ey + 0.5, ex + 1.5, ey + 2.5, 0.6),
                                      vc.p_capsule(ex - 0.5, ey + 2.5, ex + 1.5, ey + 0.5, 0.6)), ink))
        elif e == "dizzy":
            B.detail(vc.Shape(vc.p_ellipse(ex + 0.5, ey + 0.5 + (i % 2), 0.5), ink))
    B.apply(mk, m_squash(P["ssq"][0], P["ssq"][1], cx, gy))
    if fall > 0:
        B.apply(mk, m_squash(1 + 0.25 * fall, 1 - 0.45 * fall, cx, gy))
    # cap
    mk = B.mark()
    cw, ch = 17, 9
    ccx = cx + P["lean"] + P["cap"][0] + 0.5
    ccy = sy1 - sh - ch / 2 + 2 + P["cap"][1]
    if fall > 0:
        ccx += -6 * fall
        ccy = _lerp(ccy, gy - 3, fall)
    rim_y = ccy + ch / 2 - 1.5
    cap = vc.p_smooth([(ccx - cw / 2, ccy), (ccx - cw / 2 + 2.2, ccy - ch / 2 + 0.6), (ccx, ccy - ch / 2),
                       (ccx + cw / 2 - 2.2, ccy - ch / 2 + 0.6), (ccx + cw / 2, ccy),
                       (ccx + cw / 2 - 1, rim_y + 1), (ccx - cw / 2 + 1, rim_y + 1)], tension=0.42)
    B.solid(cap, C["cap"])
    B.inside(cap, vc.p_rect(ccx - cw / 2, rim_y, ccx + cw / 2, rim_y + 2), tone(C["cap"], -2))
    spots = [vc.p_ellipse(ccx + ox, ccy + oy, rr) for ox, oy, rr in ((-4, -1, 1.5), (2, -2.5, 1.2), (5, 0, 1.0),
                                                                     (-1, 1, 0.8))]
    B.inside(cap, g_union(*spots), tone(C["spots"], 1))
    B.detail(vc.Shape(vc.p_crescent(ccx - 2, ccy - 1.2, 4.6, 3.6, 200, 280), alpha(WHITE, 90)))
    B.apply(mk, m_squash(P["csq"][0], P["csq"][1], ccx, ccy + ch / 2))
    if fall > 0:
        B.apply(mk, vc.around(ccx, ccy + ch / 2, vc.rotate(-25 * fall)))
    frame = B.nodes()
    head_top = (cx, ccy - ch / 2)
    for fx in P["fx"]:
        if fx[0] == "stars":
            frame += stars_nodes(ccx, ccy - ch / 2 - 1, fx[1], C, rx=7)
        elif fx[0] == "impact":
            x = ccx + cw / 2 + 1
            frame += streaks([((x, ccy + o * 0.8), (x + 3, ccy + o * 1.3)) for o in (-3, 0, 3)], 220, 0.9)
    if P["puff"] > 0:
        frame += spores_nodes(ccx, ccy, P["puff"], C["spore"], C["cap"])
    sh_ = shadow_nodes(cx, gy + 1, 12 if fall <= 0 else 12 + 6 * fall, 3, A["shadow_col"])
    return frame, sh_, P.get("event"), head_top


# ============================================================================= projectile + portrait

def projectile_frames(A, n_fly=4, n_hit=4):
    """The actor's element as a 16x16 bolt (flying, facing right) and its impact burst."""
    er = A["elem"]
    fly, hit = [], []
    for i in range(n_fly):
        ph = i / n_fly
        nodes = []
        for q in range(3):  # trail
            nodes.append(vc.Shape(g_ell(8 - 3 - q * 2.2, 8 + (1 if (i + q) % 2 else 0) * 0.5, 2 - q * 0.5, 1.6 - q * 0.4),
                                  alpha(tone(er, 0), 200 - q * 60)))
        rr = 3 + 0.5 * math.sin(2 * math.pi * ph)
        nodes.append(vc.Shape(vc.p_ellipse(9, 8, rr + 1.2), vc.Radial(9, 8, rr + 1.2, rr + 1.2, [
            (0.0, alpha(tone(er, 0), 160)), (1.0, alpha(tone(er, 0), 0))])))
        nodes.append(vc.Shape(vc.p_ellipse(9, 8, rr), vc.Radial(8.4, 7.4, rr * 1.4, rr * 1.4, [
            (0.0, tone(er, 2)), (0.45, tone(er, 1)), (1.0, tone(er, 0))])))
        nodes.append(vc.Shape(vc.p_ellipse(9.5, 7.5, 0.8), WHITE))
        fly.append(nodes)
    for i in range(n_hit):
        u = (i + 1) / n_hit
        nodes = [vc.Shape(vc.p_ring(8, 8, 2 + u * 6, max(0.5, u * 6 - 1.5)),
                          alpha(tone(er, 1 if u < 0.6 else 0), 255 * (1 - u * 0.5)))]
        if u < 0.5:
            nodes.append(vc.Shape(vc.p_ellipse(8, 8, 2.5 * (1 - u)), WHITE))
        sparks = []
        for q in range(6):
            a = q * math.pi / 3 + 0.3
            x, y = 8 + math.cos(a) * (3 + u * 6), 8 + math.sin(a) * (3 + u * 6)
            if 0 <= x < 16 and 0 <= y < 16:
                sparks.append(vc.p_star(x, y, 1.1, 0.4, 4, rot=math.degrees(a)))
        if sparks:
            nodes.append(vc.Shape(g_union(*sparks), tone(er, 1)))
        hit.append(nodes)
    return fly, hit


def portrait(A, framed=False):
    """A 48x48 head-and-shoulders bust in the actor's colours, looking slightly to the right (52x52 framed)."""
    S = 48
    C = A["colors"]
    B = Body(A["outline"])
    B.solid(g_ell(24, 50, 18, 12), C["top"])
    B.colour(g_poly([(19, 38), (29, 38), (24, 44)]), tone(C["accent"], 0))
    B.solid(g_rect(21, 33, 27, 39), C["skin"], -1, flat=True)
    if A["kind"] == "humanoid" and A["hair"] in ("long", "ponytail") and A["hat"] not in ("helmet", "hood"):
        B.solid(vc.p_roundrect(11, 20, 38, 41, 3), C["hair"], -1)
    hy = 25 if A["hat"] == "wizard" else 22
    draw_head(B, A, 24, hy, 13, 20.0, "open", eye_scale=1.0)
    # bigger eyes with a highlight, mouth, cheeks
    for s in (-1, 1):
        lam = 20 + s * 28
        if _cos(lam) < 0.2 or A["hat"] == "helmet":
            continue
        ex = math.floor(24 + 13 * 0.78 * _sin(lam))
        ey = math.floor(hy + 13 * 0.12)
        B.detail(vc.Shape(vc.p_roundrect(ex - 1, ey - 1, ex + 1, ey + 3, 0.9), A["eye"]))
        B.detail(vc.Shape(vc.p_ellipse(ex - 0.45, ey - 0.4, 0.5), WHITE))
        B.detail(vc.Shape(vc.p_ellipse(ex, ey + 4.5, 1.1, 0.5), alpha(tone(C["skin"], -1), 170)))
    mx = round(24 + 13 * 0.6 * _sin(20))
    if A["hat"] != "helmet":
        B.detail(vc.Shape(vc.p_arc_stroke(mx + 0.5, hy + 7.2, 1.6, 30, 150, 0.8), tone(C["skin"], -2)))
    img = B.nodes()
    if not framed:
        return img, S
    F = 52
    out = [vc.Shape(vc.p_roundrect(0, 0, F, F, 2), shade(C["metal"], 0, vc.p_rect(0, 0, F, F)))]
    inner = vc.p_rect(2, 2, F - 2, F - 2)
    out.append(vc.Shape(inner, tone(C["bg"], -1)))
    out.append(vc.Group([vc.Shape(g_ell(F / 2, F / 2 - 4, 18, 16), tone(C["bg"], 0))], clip=[inner]))
    out.append(vc.Group(tf(img, vc.translate(2, 2)), clip=[inner]))
    out.append(vc.Shape(g_union(*[vc.p_ellipse(x + 0.5, y + 0.5, 0.7) for x, y in ((1, 1), (F - 2, 1), (1, F - 2),
                                                                                    (F - 2, F - 2))]),
                        tone(C["accent"], 1)))
    return out, F


# ============================================================================= spec handling

def _actors(spec):
    a = spec["actor"]
    return a if isinstance(a, list) else [a]


def _actions(a):
    kind = a.get("kind", "humanoid")
    acts = a.get("actions")
    if acts is None:
        acts = {"humanoid": ["idle", "walk", "run", "attack", "hurt", "death"],
                "animal": ["idle", "walk", "run", "attack", "hurt", "death", "special"],
                "mushroom": ["idle", "run", "attack", "hurt", "stun", "attack_stun", "death"]}[kind]
    out = []
    items = acts.items() if isinstance(acts, dict) else [(x, None) for x in acts]
    for name, v in items:
        motion = ALIASES.get(str(name).lower(), str(name).lower())
        cfg = {"frames": None, "label": None, "fps": None, "loop": None}
        if isinstance(v, int) and not isinstance(v, bool):
            cfg["frames"] = v
        elif isinstance(v, dict):
            cfg.update({k: v.get(k) for k in ("frames", "label", "fps", "loop")})
            motion = ALIASES.get(str(v.get("motion", motion)).lower(), str(v.get("motion", motion)).lower())
        elif v is not None:
            raise ValueError(f"actor.actions.{name}: give a frame count or {{frames, label, fps, loop, motion}}")
        out.append((str(name), motion, cfg))
    return out


SPEC_KEYS = ("name", "actor", "palette", "scale", "export_scales", "zoom", "description")


def _palette(spec, H):
    return H.build_palette(spec.get("palette", "forge"))


def validate(spec, H):
    """Raise H.SpecError with a readable message when the actor spec is wrong."""
    try:
        _validate(spec, H)
    except H.SpecError:
        raise
    except ValueError as e:
        raise H.SpecError(str(e))


def _validate(spec, H):
    for k in spec:
        if k not in SPEC_KEYS and not k.startswith("_"):
            raise ValueError(f"actor spec: unknown top-level key '{k}' ({', '.join(SPEC_KEYS)})")
    sc = spec.get("scale", 2)
    if not isinstance(sc, (int, float)) or isinstance(sc, bool) or not 1 <= sc <= 8:
        raise ValueError("scale: the raster size per design unit, 1..8 (2 draws a 40x40 actor at 80x80 px)")
    es = spec.get("export_scales") or []
    if not isinstance(es, list) or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and 1 <= v <= 8
                                           for v in es):
        raise ValueError("export_scales: a list of extra sizes 1..8, e.g. [1, 4]")
    pal = _palette(spec, H)
    col = lambda c: H.color(pal, c)  # noqa: E731
    actors = _actors(spec)
    if not actors:
        raise ValueError("actor: give an object or a list of objects")
    names = set()
    for a in actors:
        if not isinstance(a, dict):
            raise ValueError("actor: each actor is an object")
        for k in a:
            if k not in ACTOR_KEYS:
                raise ValueError(f"actor: unknown key '{k}' ({', '.join(ACTOR_KEYS)})")
        kind = a.get("kind", "humanoid")
        if kind not in ("humanoid", "animal", "mushroom"):
            raise ValueError(f"actor.kind '{kind}': humanoid, animal or mushroom")
        nm = a.get("name") or (a.get("species") if kind == "animal" else None) or spec["name"]
        if not all(c.isalnum() or c in "-_" for c in str(nm)):
            raise ValueError(f"actor.name '{nm}': letters, digits, '-' and '_' only")
        if nm in names:
            raise ValueError(f"actor: two actors are named '{nm}'")
        names.add(nm)
        if kind == "animal":
            if a.get("species") not in SPECIES:
                raise ValueError(f"actor '{nm}': species must be one of {', '.join(SPECIES)}")
            nv = len(SPECIES[a["species"]]["variants"])
            if not isinstance(a.get("variant", 0), int) or not 0 <= a.get("variant", 0) < nv:
                raise ValueError(f"actor '{nm}': {a['species']} has variants 0..{nv - 1}")
        if kind == "mushroom" and not (isinstance(a.get("variant", 0), int)
                                       and 0 <= a.get("variant", 0) < len(MUSHROOM_VARIANTS)):
            raise ValueError(f"actor '{nm}': mushroom variants 0..{len(MUSHROOM_VARIANTS) - 1}")
        view = a.get("view", "side")
        if view not in ("side", "topdown"):
            raise ValueError(f"actor '{nm}': view is 'side' or 'topdown'")
        if kind != "humanoid" and view != "side":
            raise ValueError(f"actor '{nm}': only humanoids have a top-down view")
        dirs = a.get("directions", 8 if view == "topdown" else 1)
        if dirs not in (1, 4, 8) or (view == "side" and dirs != 1):
            raise ValueError(f"actor '{nm}': directions is 4 or 8 for topdown, 1 for side (use mirror for left)")
        size = a.get("size")
        if size is not None and not (isinstance(size, list) and len(size) == 2 and all(
                isinstance(v, int) and 16 <= v <= 96 for v in size)):
            raise ValueError(f"actor '{nm}': size is [w, h] in design units, 16..96")
        if a.get("hair", "short") not in HAIRS:
            raise ValueError(f"actor '{nm}': hair is one of {', '.join(HAIRS)}")
        if a.get("hat", "none") not in HATS:
            raise ValueError(f"actor '{nm}': hat is one of {', '.join(HATS)}")
        if a.get("weapon", "none") not in WEAPONS:
            raise ValueError(f"actor '{nm}': weapon is one of {', '.join(WEAPONS)}")
        if a.get("element", "fire") not in ELEMENTS:
            raise ValueError(f"actor '{nm}': element is one of {', '.join(ELEMENTS)}")
        if a.get("shadow", "separate") not in ("separate", "baked", "none"):
            raise ValueError(f"actor '{nm}': shadow is separate, baked or none")
        if a.get("slash") not in (None, "vertical", "horizontal"):
            raise ValueError(f"actor '{nm}': slash is vertical or horizontal")
        if a.get("naming") not in (None, "Name-Action", "action_Direction", "name_action"):
            raise ValueError(f"actor '{nm}': naming is Name-Action, action_Direction or name_action")
        if a.get("dir_names", "words") not in ("words", "compass"):
            raise ValueError(f"actor '{nm}': dir_names is words (Down, UpLeft...) or compass (S, NW...)")
        vocab = {"humanoid": HUMAN_MOTIONS, "animal": ANIMAL_MOTIONS, "mushroom": MUSHROOM_MOTIONS}[kind]
        acts = _actions(a)
        if not acts:
            raise ValueError(f"actor '{nm}': actions is empty")
        seen = set()
        for name, motion, cfg in acts:
            if motion not in vocab:
                raise ValueError(f"actor '{nm}': action '{name}' has no {kind} motion (use one of "
                                 f"{', '.join(vocab)}, or {{\"motion\": ...}})")
            if not all(c.isalnum() or c in "-_" for c in name):
                raise ValueError(f"actor '{nm}': action name '{name}': letters, digits, '-' and '_' only")
            if name in seen:
                raise ValueError(f"actor '{nm}': action '{name}' is listed twice")
            seen.add(name)
            fr = cfg["frames"]
            if fr is not None and (not isinstance(fr, int) or not 1 <= fr <= 32):
                raise ValueError(f"actor '{nm}': action '{name}' frames 1..32")
            fps = cfg["fps"]
            if fps is not None and (not isinstance(fps, (int, float)) or not 1 <= fps <= 60):
                raise ValueError(f"actor '{nm}': action '{name}' fps 1..60")
        for slot, key in (a.get("colors") or {}).items():
            try:
                make_ramp(col, key)
            except Exception:
                raise ValueError(f"actor '{nm}': colors.{slot} '{key}' is not a palette ramp letter, key or #hex")
        if a.get("outline") is not None:
            try:
                col(a["outline"])
            except Exception:
                raise ValueError(f"actor '{nm}': outline '{a['outline']}' is not a palette key or #hex")


def resolve(a, spec, col):
    kind = a.get("kind", "humanoid")
    view = a.get("view", "side")
    A = {"kind": kind, "view": view}
    A["name"] = a.get("name") or (a.get("species") if kind == "animal" else None) or spec["name"]
    defaults = {"skin": "k", "hair": "d", "top": "a", "bottom": "w", "boots": "d", "metal": "m", "accent": "o",
                "wood": "w", "cape": "c", "dust": "n", "horn": "n", "bg": "b", "inner": "c", "hoof": "d",
                "fur": "d", "belly": "n", "beak": "o", "tusk": "n", "tip": "n", "cap": "r", "spots": "n",
                "stem": "n", "feet": "d", "spore": "e"}
    var = {}
    if kind == "animal":
        sp = SPECIES[a["species"]]
        var = dict(sp["variants"][a.get("variant", 0)])
        A.update(species=a["species"], gait=sp["gait"], special=sp["special"], antlers=var.pop("antlers", False),
                 spots=var.pop("spots", False))
        size = a.get("size") or sp["size"]
    elif kind == "mushroom":
        var = dict(MUSHROOM_VARIANTS[a.get("variant", 0)])
        size = a.get("size") or [32, 32]
    else:
        size = a.get("size") or ([32, 32] if view == "topdown" else [40, 40])
    keys = dict(defaults, **var, **(a.get("colors") or {}))
    C = {k: make_ramp(col, v) for k, v in keys.items()}
    C["nose"] = tuple(col("ink"))
    C["mouth"] = tone(make_ramp(col, "c"), -1)
    A["colors"] = C
    A["W"], A["H"] = size
    A["cx"] = A["W"] // 2
    A["gy"] = A["H"] - max(3, A["H"] // 10)
    A["k"] = 1.0
    A["hair"] = a.get("hair", "short")
    A["hat"] = a.get("hat", "none")
    A["plume"] = a.get("plume", False)
    A["weapon"] = a.get("weapon", "none") if kind == "humanoid" else "none"
    A["rest"] = 15 if A["weapon"] in ("spear", "staff") else 150
    A["shield"] = bool(a.get("shield", False))
    A["cape"] = bool(a.get("cape", False))
    A["slash"] = a.get("slash")
    el = ELEMENTS[a.get("element", "fire")]
    A["element"] = a.get("element", "fire")
    A["elem"] = make_ramp(col, el[0])
    A["elem2"] = make_ramp(col, el[1])
    A["outline"] = tuple(col(a.get("outline", "ink")))
    A["eye"] = tuple(col("ink"))
    A["shadow_col"] = tuple(col("shadow"))
    A["shadow"] = a.get("shadow", "separate")
    dirs = a.get("directions", 8 if view == "topdown" else 1)
    if view == "topdown":
        A["dirs"] = DIRS8 if dirs == 8 else DIRS4
    else:
        A["dirs"] = ["E"] + (["W"] if a.get("mirror") else [])
    A["dir_names"] = a.get("dir_names", "words")
    A["naming"] = a.get("naming") or ("action_Direction" if len(A["dirs"]) > 1 and view == "topdown"
                                      else "Name-Action")
    A["portrait"] = a.get("portrait", kind == "humanoid")
    A["gif"] = a.get("gif", True)
    A["actions"] = []
    for name, motion, cfg in _actions(a):
        n = cfg["frames"] or DEFAULT_FRAMES.get(motion, 6)
        A["actions"].append(dict(name=name, motion=motion, frames=n, label=cfg["label"] or pascal(name),
                                 fps=cfg["fps"] or FPS.get(motion, 10),
                                 loop=cfg["loop"] if cfg["loop"] is not None else motion not in NO_LOOP))
    return A


def dir_label(A, d):
    return DIR_WORDS[d] if A["dir_names"] == "words" else d


def mirror_matrix(A):
    """Left-facing frames: mirror about the figure's centre line (cx + 0.5), so both sides share the pivot."""
    c = 2 * A["cx"] + 1
    return vc.mul(vc.translate(c, 0), vc.scale(-1, 1))


def render_frame(A, d, motion, i, n):
    base = MIRROR_OF.get(d, d)
    if A["kind"] == "humanoid":
        fr, sh, ev, head = humanoid_frame(A, base, motion, i, n)
    elif A["kind"] == "animal":
        fr, sh, ev, head = animal_frame(A, motion, i, n)
    else:
        fr, sh, ev, head = mushroom_frame(A, motion, i, n)
    if A["shadow"] == "baked" and sh:
        fr = list(sh) + list(fr)
    if d in MIRROR_OF:
        m = mirror_matrix(A)
        fr = vc.transform_nodes(fr, m)
        sh = vc.transform_nodes(sh, m) if sh else sh
        head = (2 * A["cx"] + 1 - head[0], head[1])
    return fr, (sh or []), ev, head


def _strip_name(A, act, d, multi):
    name = A["name"]
    if A["naming"] == "action_Direction":
        return f"{act['label']}_{dir_label(A, d)}" if multi else f"{act['label']}"
    if A["naming"] == "name_action":
        return f"{name}_{act['name']}" + (f"_{dir_label(A, d)}" if multi else "")
    return f"{pascal(name)}-{act['label']}" + (f"-{dir_label(A, d)}" if multi else "")


def _hstrip(frames, PW, PH):
    s = Image.new("RGBA", (PW * len(frames), PH), (0, 0, 0, 0))
    for c, fr in enumerate(frames):
        s.alpha_composite(fr, (c * PW, 0))
    return s


def _over(a, b):
    out = a.copy()
    out.alpha_composite(b)
    return out


def render_actor_sheets(A, out_dir, H, sc, export_scales, gif_zoom):
    name = A["name"]
    W, Hh = A["W"], A["H"]
    PW, PH = int(round(W * sc)), int(round(Hh * sc))
    vec, shadows, anims, events = {}, {}, {}, {}
    multi = len(A["dirs"]) > 1
    head_ref = None
    for act in A["actions"]:
        for d in A["dirs"]:
            tag = f"{act['name']}_{dir_label(A, d)}" if multi else act["name"]
            frames, shs, evs = [], [], []
            for i in range(act["frames"]):
                fr, sh, ev, head = render_frame(A, d, act["motion"], i, act["frames"])
                frames.append(fr)
                shs.append(sh)
                if ev:
                    evs.append({"frame": i, "name": ev})
                if head_ref is None and act["motion"] in ("idle", "walk", "run") and d == A["dirs"][0]:
                    head_ref = head
            vec[tag] = frames
            shadows[tag] = shs
            anims[tag] = {"frames": len(frames), "fps": act["fps"], "loop": act["loop"]}
            if evs:
                events[tag] = evs
    if head_ref is None:
        head_ref = (W / 2, Hh / 3)
    flashes = {tag: [white_nodes(f) for f in frs] for tag, frs in vec.items()}
    pivot = [0.5, round((Hh - A["gy"] - 0.5) / Hh, 4)]

    def meta_at(s):
        m = {"actor": {"kind": A["kind"], "view": A["view"], "directions": [dir_label(A, d) for d in A["dirs"]],
                       "actions": {a["name"]: {"frames": a["frames"], "loop": a["loop"], "motion": a["motion"],
                                               "label": a["label"]} for a in A["actions"]},
                       "events": events, "shadow": A["shadow"]},
             "design": {"size": [W, Hh], "scale": s}, "svg": {"frames_dir": "svg"},
             "unity": {"ppu": A.get("ppu", 16) * s, "pivot": pivot}}
        if A["kind"] == "animal":
            m["actor"]["species"] = A["species"]
        return m

    def ras(frames_by, s, w=W, h=Hh):
        pw, ph = int(round(w * s)), int(round(h * s))
        return {t: [vc.rasterize(f, w, h, pw, ph) for f in frs] for t, frs in frames_by.items()}

    # stun overlay: stars around the head of the first idle / walk pose, same cell
    n_st = 8
    stun = {"stun_fx": [stars_nodes(head_ref[0], head_ref[1] - 1, i / n_st, A["colors"], rx=max(5, W // 6), ry=2)
                        for i in range(n_st)]}
    stun_anim = {"stun_fx": {"frames": n_st, "fps": 10, "loop": True}}
    proj = None
    if any(a["motion"] in ("cast", "shoot") for a in A["actions"]):
        fly, hit = projectile_frames(A)
        proj = ({"fly": fly, "impact": hit}, {"fly": {"frames": 4, "fps": 12, "loop": True},
                                               "impact": {"frames": 4, "fps": 14, "loop": False}})

    def write_set(dir_, s, vectors):
        """All sheets at raster scale s into dir_ (vectors only once, in the main folder)."""
        pw, ph = int(round(W * s)), int(round(Hh * s))
        R = ras(vec, s)
        files = {}
        files["sheet"], _ = H.write_sheet(name, R, anims, dir_, pw, ph, meta_at(s))
        S = ras(shadows, s) if A["shadow"] == "separate" else None
        if S is not None:
            files["shadow"], _ = H.write_sheet(f"{name}_shadow", S, anims, dir_, pw, ph,
                                               dict(meta_at(s), layer_of=name, layer="shadow"))
        files["flash"], _ = H.write_sheet(f"{name}_flash", ras(flashes, s), anims, dir_, pw, ph,
                                          dict(meta_at(s), variant_of=name))
        files["stunfx"], _ = H.write_sheet(f"{name}_stunfx", ras(stun, s), stun_anim, dir_, pw, ph,
                                           {"overlay_for": name, "design": {"size": [W, Hh], "scale": s},
                                            "unity": {"ppu": A.get("ppu", 16) * s, "pivot": pivot}})
        if proj:
            files["projectile"], _ = H.write_sheet(f"{name}_projectile", ras(proj[0], s, 16, 16), proj[1], dir_,
                                                   int(round(16 * s)), int(round(16 * s)),
                                                   {"element": A["element"], "design": {"size": [16, 16], "scale": s},
                                                    "unity": {"ppu": A.get("ppu", 16) * s, "pivot": [0.5, 0.5]}})
        if vectors:
            H.write_vectors(name, vec, anims, dir_, W, Hh, pw, ph, write_frames=True)
            if S is not None:
                H.write_vectors(f"{name}_shadow", shadows, anims, dir_, W, Hh, pw, ph, write_frames=False)
            H.write_vectors(f"{name}_stunfx", stun, stun_anim, dir_, W, Hh, pw, ph, write_frames=False)
            if proj:
                H.write_vectors(f"{name}_projectile", proj[0], proj[1], dir_, 16, 16, int(round(16 * s)),
                                int(round(16 * s)), write_frames=False)
        return files, R, S

    files, R, S = write_set(out_dir, sc, True)
    extra = []
    for es in export_scales:
        if abs(es - sc) < 1e-9:
            continue
        sub = os.path.join(out_dir, f"x{es:g}")
        os.makedirs(sub, exist_ok=True)
        f2, _, _ = write_set(sub, es, False)
        extra.append(f2["sheet"])
    if A["portrait"] and A["kind"] == "humanoid":
        ps = []
        for framed in (False, True):
            nodes, size = portrait(A, framed=framed)
            stem = f"{name}_portrait" + ("_framed" if framed else "")
            p = os.path.join(out_dir, stem + ".png")
            vc.rasterize(nodes, size, size, int(round(size * sc)), int(round(size * sc))).save(p, optimize=True)
            with open(os.path.join(out_dir, stem + ".svg"), "w", encoding="utf-8") as f:
                f.write(vc.to_svg(nodes, size, size, size * sc, size * sc, title=f"{name} portrait"))
            ps.append(p)
        files["portrait"] = ps
    # strips, grids, gifs
    strips = []
    sdir = os.path.join(out_dir, "strips", name)
    os.makedirs(sdir, exist_ok=True)
    for act in A["actions"]:
        for d in A["dirs"]:
            tag = f"{act['name']}_{dir_label(A, d)}" if multi else act["name"]
            fn = _strip_name(A, act, d, multi)
            p = os.path.join(sdir, fn + ".png")
            _hstrip(R[tag], PW, PH).save(p, optimize=True)
            strips.append(p)
            if S is not None and act["motion"] in ("jump", "cheer", "death", "death_normal"):
                sp = os.path.join(sdir, fn + "_Shadow.png")
                _hstrip(S[tag], PW, PH).save(sp, optimize=True)
                strips.append(sp)
    grids = []
    if multi:
        gdir = os.path.join(out_dir, "grids")
        os.makedirs(gdir, exist_ok=True)
        for act in A["actions"]:
            g = Image.new("RGBA", (PW * act["frames"], PH * len(A["dirs"])), (0, 0, 0, 0))
            for r_, d in enumerate(A["dirs"]):
                for c, fr in enumerate(R[f"{act['name']}_{dir_label(A, d)}"]):
                    g.alpha_composite(fr, (c * PW, r_ * PH))
            p = os.path.join(gdir, f"{name}_{act['name']}_grid.png")
            g.save(p, optimize=True)
            grids.append(p)
    gifs = []
    if A["gif"]:
        gdir = os.path.join(out_dir, "gifs")
        os.makedirs(gdir, exist_ok=True)
        d0 = A["dirs"][0]
        gz = gif_zoom
        sel, sel_anims = {}, {}
        for act in A["actions"]:
            tag = f"{act['name']}_{dir_label(A, d0)}" if multi else act["name"]
            if len(vec[tag]) < 2:
                continue
            frs = [list(sh) + list(fr) if A["shadow"] == "separate" else fr
                   for fr, sh in zip(vec[tag], shadows[tag])]
            sel[act["name"]] = [vc.rasterize(f, W, Hh, int(round(W * gz)), int(round(Hh * gz))) for f in frs]
            sel_anims[act["name"]] = anims[tag]
        gifs = H.write_gifs(name, sel, sel_anims, gdir) if sel else []
    return dict(files=files, strips=strips, grids=grids, gifs=gifs, R=R, S=S, anims=anims, events=events,
                exports=extra, PW=PW, PH=PH)


def actor_preview(A, RS):
    """Rows: every action in the first direction; for multi-direction actors also one frame per direction."""
    PW, PH = RS["PW"], RS["PH"]
    R, S = RS["R"], RS["S"]
    multi = len(A["dirs"]) > 1
    d0 = A["dirs"][0]

    def cell(tag, k):
        f = R[tag][k]
        return _over(S[tag][k], f) if S is not None else f

    rows = []
    for act in A["actions"]:
        tag = f"{act['name']}_{dir_label(A, d0)}" if multi else act["name"]
        rows.append([cell(tag, k) for k in range(len(R[tag]))])
    if multi:
        first = A["actions"][0]
        rows.insert(0, [cell(f"{first['name']}_{dir_label(A, d)}", 0) for d in A["dirs"]])
    cols = max(len(r) for r in rows)
    img = Image.new("RGBA", (cols * PW, len(rows) * PH), (0, 0, 0, 0))
    for r, row in enumerate(rows):
        for c, f in enumerate(row):
            img.alpha_composite(f, (c * PW, r * PH))
    return img


def render_actor(spec, out_dir, zoom, H):
    validate(spec, H)
    pal = _palette(spec, H)
    col = lambda c: H.color(pal, c)  # noqa: E731
    actors = [resolve(a, spec, col) for a in _actors(spec)]
    for A in actors:  # Unity pixels per design unit: the game style's or the spec's unity.ppu, else 16
        A["ppu"] = float((spec.get("unity") or {}).get("ppu") or 16)
    name = spec["name"]
    sc = float(spec.get("scale", 2))
    scales = [float(v) for v in (spec.get("export_scales") or [])]
    gif_zoom = sc * max(1, min(4, int(zoom))) if zoom else sc
    out = {"name": name, "out_dir": out_dir, "actors": {}, "strips": [], "grids": [], "gifs": [], "exports": [],
           "lint": []}
    previews = []
    for A in actors:
        RS = render_actor_sheets(A, out_dir, H, sc, scales, gif_zoom)
        out["actors"][A["name"]] = dict(RS["files"], cell=[A["W"], A["H"]], cell_px=[RS["PW"], RS["PH"]],
                                        animations={k: len(v) for k, v in RS["R"].items()},
                                        events=RS["events"])
        out["strips"] += RS["strips"]
        out["grids"] += RS["grids"]
        out["gifs"] += RS["gifs"]
        out["exports"] += RS["exports"]
        out.setdefault("sheet", RS["files"]["sheet"])
        out.setdefault("svg", os.path.join(out_dir, f"{A['name']}_sheet.svg"))
        previews.append(actor_preview(A, RS))
    pad = 8
    Wp = max(p.width for p in previews) + pad * 2
    Hp = sum(p.height for p in previews) + pad * (len(previews) + 1)
    canvas = vc.checkerboard(Wp, Hp, 8)
    y = pad
    for p in previews:
        canvas.alpha_composite(p, (pad, y))
        y += p.height + pad
    pp = os.path.join(out_dir, f"{name}_preview.png")
    canvas.save(pp, optimize=True)
    out["preview"] = pp
    return out


def register(vf):
    global VF
    VF = vf
    vf.register_block("actor", lambda spec: validate(spec, vf.HELPERS), render_actor)
