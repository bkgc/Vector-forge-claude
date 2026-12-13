"""VectorForge core: a small vector scene graph, an SVG writer and a supersampled rasteriser.

Everything VectorForge draws is built from these pieces:

- geometry: paths made of move / line / cubic / close commands, affine matrices, shape builders
  (rect, rounded rect, ellipse, smooth closed curves, stars, rings, arcs, crescents, blobs...).
- paint: flat colours (RGBA), linear and radial gradients.
- nodes: ``Shape`` (a path with a fill and/or a stroke) and ``Group`` (children with opacity and an
  optional clip made of other paths).

The same node list is written as SVG (the vector master that Unity's Vector Graphics package, Godot,
Inkscape, Figma and browsers read) and rasterised with Pillow at any size (PNG sheets for engines).
Transforms are baked into the geometry before writing, so the SVG stays flat and portable: only
plain paths, gradients, group opacity and clip paths are used.

Only Pillow is needed. The rasteriser supersamples every shape (4x by default) and averages, which
gives clean anti-aliased edges that match the SVG closely.
"""

from __future__ import annotations

import colorsys
import math
import random
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw

# ============================================================================= errors


class SpecError(Exception):
    pass


# ============================================================================= colours

def parse_hex(s: str) -> tuple:
    h = s.strip().lstrip("#")
    if len(h) in (3, 4):
        h = "".join(c * 2 for c in h)
    if len(h) not in (6, 8):
        raise SpecError(f"bad colour '{s}' (use #rgb, #rrggbb or #rrggbbaa)")
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        a = int(h[6:8], 16) if len(h) == 8 else 255
    except ValueError:
        raise SpecError(f"bad colour '{s}'")
    return (r, g, b, a)


def to_hex(c) -> str:
    return "#%02x%02x%02x" % tuple(int(v) for v in c[:3])


def mix(a, b, t: float):
    t = max(0.0, min(1.0, t))
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(4))


def with_alpha(c, a: float):
    return (c[0], c[1], c[2], int(round(max(0.0, min(1.0, a)) * c[3])))


def luminance(c) -> float:
    return (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255


def hue_shift_ramp(base, steps=5, hue_shift=0.12, value_range=0.38):
    """Hue-shifted ramp, dark -> light: shadows drift to blue/purple, highlights to yellow."""
    if steps < 2:
        return [base]
    r, g, b = [v / 255 for v in base[:3]]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    mid = (steps - 1) / 2
    out = []
    for i in range(steps):
        t = (i - mid) / mid
        target = 0.69 if t < 0 else 0.14
        dh = ((target - h + 0.5) % 1.0) - 0.5
        hh = (h + dh * abs(t) * hue_shift * 2) % 1.0
        if t < 0:
            vv = v * (1 + value_range * t * 1.4)
            ss = min(1.0, s * (1 + 0.25 * -t))
        else:
            vv = v + (1 - v) * value_range * 1.6 * t
            ss = max(0.0, s * (1 - 0.35 * t))
        vv = max(0.0, min(1.0, vv))
        rr, gg, bb = colorsys.hsv_to_rgb(hh, ss, vv)
        out.append((round(rr * 255), round(gg * 255), round(bb * 255), base[3]))
    return out


def shift_value(c, amount: float):
    """Lighten (amount > 0) or darken (< 0) with a slight hue shift (warm lights, cool darks)."""
    if amount == 0:
        return c
    r, g, b = [v / 255 for v in c[:3]]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    target = 0.14 if amount > 0 else 0.69
    dh = ((target - h + 0.5) % 1.0) - 0.5
    h = (h + dh * min(1.0, abs(amount)) * 0.12) % 1.0
    if amount > 0:
        v = v + (1 - v) * amount
        s = s * (1 - 0.4 * amount)
    else:
        v = v * (1 + amount)
        s = min(1.0, s * (1 - 0.25 * amount))
    rr, gg, bb = colorsys.hsv_to_rgb(h, max(0, min(1, s)), max(0, min(1, v)))
    return (round(rr * 255), round(gg * 255), round(bb * 255), c[3])


def desaturate(c, amount: float):
    r, g, b = [v / 255 for v in c[:3]]
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    rr, gg, bb = colorsys.hls_to_rgb(h, l, s * (1 - amount))
    return (round(rr * 255), round(gg * 255), round(bb * 255), c[3])


# ============================================================================= paint

class Linear:
    """Linear gradient in canvas coordinates (userSpaceOnUse)."""

    __slots__ = ("x1", "y1", "x2", "y2", "stops")

    def __init__(self, x1, y1, x2, y2, stops):
        self.x1, self.y1, self.x2, self.y2 = x1, y1, x2, y2
        self.stops = [(float(o), tuple(c)) for o, c in stops]

    def transformed(self, m):
        x1, y1 = apply(m, self.x1, self.y1)
        x2, y2 = apply(m, self.x2, self.y2)
        return Linear(x1, y1, x2, y2, self.stops)

    def map_colors(self, fn):
        return Linear(self.x1, self.y1, self.x2, self.y2, [(o, fn(c)) for o, c in self.stops])

    def key(self):
        return ("L", round(self.x1, 3), round(self.y1, 3), round(self.x2, 3), round(self.y2, 3),
                tuple(self.stops))


class Radial:
    """Radial gradient: unit circle mapped by the matrix ``m`` (so it can be an ellipse after a transform)."""

    __slots__ = ("m", "stops")

    def __init__(self, cx, cy, rx, ry=None, stops=(), m=None):
        ry = rx if ry is None else ry
        self.m = m if m is not None else (rx, 0.0, 0.0, ry, cx, cy)
        self.stops = [(float(o), tuple(c)) for o, c in stops]

    def transformed(self, mm):
        r = Radial(0, 0, 1, 1, [], m=mul(mm, self.m))
        r.stops = self.stops
        return r

    def map_colors(self, fn):
        r = Radial(0, 0, 1, 1, [], m=self.m)
        r.stops = [(o, fn(c)) for o, c in self.stops]
        return r

    def key(self):
        return ("R", tuple(round(v, 3) for v in self.m), tuple(self.stops))


def paint_colors(p):
    if p is None:
        return []
    if isinstance(p, tuple):
        return [p]
    return [c for _, c in p.stops]


def map_paint(p, fn):
    if p is None:
        return None
    if isinstance(p, tuple):
        return fn(p)
    return p.map_colors(fn)


# ============================================================================= matrices
# (a, b, c, d, e, f) maps (x, y) -> (a*x + c*y + e, b*x + d*y + f), like SVG's matrix().

IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def mul(m1, m2):
    """m1 after m2 (apply m2 first)."""
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (a1 * a2 + c1 * b2, b1 * a2 + d1 * b2,
            a1 * c2 + c1 * d2, b1 * c2 + d1 * d2,
            a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1)


def translate(tx, ty):
    return (1.0, 0.0, 0.0, 1.0, float(tx), float(ty))


def scale(sx, sy=None):
    return (float(sx), 0.0, 0.0, float(sx if sy is None else sy), 0.0, 0.0)


def rotate(deg):
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (c, s, -s, c, 0.0, 0.0)


def skew_x(deg):
    return (1.0, 0.0, math.tan(math.radians(deg)), 1.0, 0.0, 0.0)


def around(px, py, m):
    return mul(translate(px, py), mul(m, translate(-px, -py)))


def apply(m, x, y):
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def mscale(m) -> float:
    """Average linear scale of a matrix (for stroke widths)."""
    a, b, c, d, _, _ = m
    return math.sqrt(abs(a * d - b * c)) or 1.0


def is_identity(m):
    return all(abs(m[i] - IDENTITY[i]) < 1e-9 for i in range(6))


# ============================================================================= paths
# A path is a list of commands: ("M", x, y), ("L", x, y), ("C", x1, y1, x2, y2, x, y), ("Z",).

def path_transform(cmds, m):
    if is_identity(m):
        return list(cmds)
    out = []
    for c in cmds:
        if c[0] == "Z":
            out.append(c)
        elif c[0] == "C":
            x1, y1 = apply(m, c[1], c[2])
            x2, y2 = apply(m, c[3], c[4])
            x, y = apply(m, c[5], c[6])
            out.append(("C", x1, y1, x2, y2, x, y))
        else:
            x, y = apply(m, c[1], c[2])
            out.append((c[0], x, y))
    return out


def flatten(cmds, tol=0.25):
    """Polylines (list of point lists) approximating the path; tol is in output units."""
    polys, cur = [], []
    px = py = 0.0
    sx = sy = 0.0
    for c in cmds:
        op = c[0]
        if op == "M":
            if len(cur) > 1:
                polys.append((cur, False))
            cur = [(c[1], c[2])]
            px, py = sx, sy = c[1], c[2]
        elif op == "L":
            if not cur:
                cur = [(px, py)]
            cur.append((c[1], c[2]))
            px, py = c[1], c[2]
        elif op == "C":
            if not cur:
                cur = [(px, py)]
            x1, y1, x2, y2, x, y = c[1:]
            est = (math.hypot(x1 - px, y1 - py) + math.hypot(x2 - x1, y2 - y1) + math.hypot(x - x2, y - y2))
            n = max(2, min(200, int(math.sqrt(est / max(tol, 1e-3)) * 1.6) + 1))
            for i in range(1, n + 1):
                t = i / n
                u = 1 - t
                cur.append((u * u * u * px + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t * t * t * x,
                            u * u * u * py + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t * t * t * y))
            px, py = x, y
        elif op == "Z":
            if cur:
                if len(cur) > 1:
                    polys.append((cur, True))
                cur = []
            px, py = sx, sy
    if len(cur) > 1:
        polys.append((cur, False))
    return polys


def path_bbox(cmds):
    xs, ys = [], []
    for poly, _ in flatten(cmds, 0.5):
        for x, y in poly:
            xs.append(x)
            ys.append(y)
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def signed_area(poly):
    a = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return a / 2


def reverse_path(cmds):
    """Reverse each subpath (flips winding), used to cut holes with the nonzero rule."""
    out = []
    sub = []

    def flush(closed):
        if not sub:
            return
        pts = []  # list of (segment, end point) walking backwards
        start = sub[0]
        x0, y0 = start[1], start[2]
        segs = []
        px, py = x0, y0
        for c in sub[1:]:
            if c[0] == "L":
                segs.append(("L", px, py, c[1], c[2]))
                px, py = c[1], c[2]
            elif c[0] == "C":
                segs.append(("C", px, py, c[1], c[2], c[3], c[4], c[5], c[6]))
                px, py = c[5], c[6]
        out.append(("M", px, py))
        for s in reversed(segs):
            if s[0] == "L":
                out.append(("L", s[1], s[2]))
            else:
                _, sx_, sy_, x1, y1, x2, y2, ex, ey = s
                out.append(("C", x2, y2, x1, y1, sx_, sy_))
        if closed:
            out.append(("Z",))
        pts.clear()

    closed = False
    for c in cmds:
        if c[0] == "M":
            flush(closed)
            sub = [c]
            closed = False
        elif c[0] == "Z":
            closed = True
            flush(True)
            sub = []
            closed = False
        else:
            sub.append(c)
    flush(closed)
    return out


# ----------------------------------------------------------------------------- shape builders

K = 0.5522847498  # circle control-point factor


def p_rect(x0, y0, x1, y1):
    return [("M", x0, y0), ("L", x1, y0), ("L", x1, y1), ("L", x0, y1), ("Z",)]


def p_ellipse(cx, cy, rx, ry=None):
    ry = rx if ry is None else ry
    kx, ky = rx * K, ry * K
    return [("M", cx + rx, cy),
            ("C", cx + rx, cy + ky, cx + kx, cy + ry, cx, cy + ry),
            ("C", cx - kx, cy + ry, cx - rx, cy + ky, cx - rx, cy),
            ("C", cx - rx, cy - ky, cx - kx, cy - ry, cx, cy - ry),
            ("C", cx + kx, cy - ry, cx + rx, cy - ky, cx + rx, cy),
            ("Z",)]


def p_roundrect(x0, y0, x1, y1, r):
    """r: one radius or [tl, tr, br, bl]."""
    if isinstance(r, (int, float)):
        r = [r] * 4
    w, h = x1 - x0, y1 - y0
    lim = min(w, h) / 2
    tl, tr, br, bl = [max(0.0, min(float(v), lim)) for v in r]
    if max(tl, tr, br, bl) <= 0:
        return p_rect(x0, y0, x1, y1)
    c = []
    c.append(("M", x0 + tl, y0))
    c.append(("L", x1 - tr, y0))
    if tr:
        c.append(("C", x1 - tr + tr * K, y0, x1, y0 + tr - tr * K, x1, y0 + tr))
    c.append(("L", x1, y1 - br))
    if br:
        c.append(("C", x1, y1 - br + br * K, x1 - br + br * K, y1, x1 - br, y1))
    c.append(("L", x0 + bl, y1))
    if bl:
        c.append(("C", x0 + bl - bl * K, y1, x0, y1 - bl + bl * K, x0, y1 - bl))
    c.append(("L", x0, y0 + tl))
    if tl:
        c.append(("C", x0, y0 + tl - tl * K, x0 + tl - tl * K, y0, x0 + tl, y0))
    c.append(("Z",))
    return c


def p_polygon(points, closed=True):
    if not points:
        return []
    c = [("M", points[0][0], points[0][1])] + [("L", x, y) for x, y in points[1:]]
    if closed:
        c.append(("Z",))
    return c


def p_smooth(points, closed=True, tension=0.5):
    """Catmull-Rom spline through the points as cubic Béziers (closed or open)."""
    n = len(points)
    if n < 3:
        return p_polygon(points, closed)
    k = tension / 3  # 0.5 -> 1/6, the classic Catmull-Rom factor
    c = [("M", points[0][0], points[0][1])]
    rng = range(n) if closed else range(n - 1)
    for i in rng:
        p0 = points[(i - 1) % n] if (closed or i > 0) else points[i]
        p1 = points[i]
        p2 = points[(i + 1) % n]
        p3 = points[(i + 2) % n] if (closed or i + 2 < n) else points[(i + 1) % n]
        c1 = (p1[0] + (p2[0] - p0[0]) * k, p1[1] + (p2[1] - p0[1]) * k)
        c2 = (p2[0] - (p3[0] - p1[0]) * k, p2[1] - (p3[1] - p1[1]) * k)
        c.append(("C", c1[0], c1[1], c2[0], c2[1], p2[0], p2[1]))
    if closed:
        c.append(("Z",))
    return c


def p_rounded_polygon(points, radius):
    """Polygon with rounded corners (radius clamped to half of each edge)."""
    n = len(points)
    if n < 3 or radius <= 0:
        return p_polygon(points)
    c = []
    for i in range(n):
        p0, p1, p2 = points[i - 1], points[i], points[(i + 1) % n]
        d1 = math.hypot(p0[0] - p1[0], p0[1] - p1[1]) or 1e-6
        d2 = math.hypot(p2[0] - p1[0], p2[1] - p1[1]) or 1e-6
        r = min(radius, d1 / 2, d2 / 2)
        a = (p1[0] + (p0[0] - p1[0]) * r / d1, p1[1] + (p0[1] - p1[1]) * r / d1)
        b = (p1[0] + (p2[0] - p1[0]) * r / d2, p1[1] + (p2[1] - p1[1]) * r / d2)
        c.append(("L" if c else "M", a[0], a[1]))
        c.append(("C", a[0] + (p1[0] - a[0]) * K, a[1] + (p1[1] - a[1]) * K,
                  b[0] + (p1[0] - b[0]) * K, b[1] + (p1[1] - b[1]) * K, b[0], b[1]))
    c.append(("Z",))
    return c


def arc_cmds(cx, cy, rx, ry, a0, a1, move=True):
    """Elliptical arc from angle a0 to a1 (degrees, 0 = right, clockwise on screen) as cubics."""
    out = []
    span = a1 - a0
    n = max(1, int(math.ceil(abs(span) / 90.0 - 1e-9)))
    step = math.radians(span / n)
    t = math.radians(a0)
    x, y = cx + rx * math.cos(t), cy + ry * math.sin(t)
    if move:
        out.append(("M", x, y))
    k = 4 / 3 * math.tan(step / 4)
    for _ in range(n):
        t2 = t + step
        x2, y2 = cx + rx * math.cos(t2), cy + ry * math.sin(t2)
        c1 = (x - k * rx * math.sin(t), y + k * ry * math.cos(t))
        c2 = (x2 + k * rx * math.sin(t2), y2 - k * ry * math.cos(t2))
        out.append(("C", c1[0], c1[1], c2[0], c2[1], x2, y2))
        t, x, y = t2, x2, y2
    return out


def p_ring(cx, cy, r, inner, ry=None, iry=None):
    ry = r if ry is None else ry
    iry = inner * (ry / r if r else 1) if iry is None else iry
    return p_ellipse(cx, cy, r, ry) + reverse_path(p_ellipse(cx, cy, inner, iry))


def p_sector(cx, cy, r, a0, a1, inner=0.0):
    """Pie slice (inner 0) or ring segment between angles."""
    if inner <= 0:
        c = [("M", cx, cy)]
        arc = arc_cmds(cx, cy, r, r, a0, a1, move=False)
        t = math.radians(a0)
        c.append(("L", cx + r * math.cos(t), cy + r * math.sin(t)))
        return c + arc + [("Z",)]
    c = arc_cmds(cx, cy, r, r, a0, a1)
    t = math.radians(a1)
    c.append(("L", cx + inner * math.cos(t), cy + inner * math.sin(t)))
    c += arc_cmds(cx, cy, inner, inner, a1, a0, move=False)
    c.append(("Z",))
    return c


def p_arc_stroke(cx, cy, r, a0, a1, width, rounded=True):
    """A thick arc as a filled outline (round ends)."""
    ro, ri = r + width / 2, max(0.0, r - width / 2)
    c = arc_cmds(cx, cy, ro, ro, a0, a1)
    t1 = math.radians(a1)
    if rounded:
        ex, ey = cx + r * math.cos(t1), cy + r * math.sin(t1)
        c += arc_cmds(ex, ey, width / 2, width / 2, a1, a1 + 180, move=False)
    else:
        c.append(("L", cx + ri * math.cos(t1), cy + ri * math.sin(t1)))
    c += arc_cmds(cx, cy, ri, ri, a1, a0, move=False)
    t0 = math.radians(a0)
    if rounded:
        sx, sy = cx + r * math.cos(t0), cy + r * math.sin(t0)
        c += arc_cmds(sx, sy, width / 2, width / 2, a0 + 180, a0 + 360, move=False)
    c.append(("Z",))
    return c


def p_star(cx, cy, r, inner, points=5, rot=-90, roundness=0.0):
    pts = []
    for i in range(points * 2):
        rr = r if i % 2 == 0 else inner
        a = math.radians(rot + i * 180 / points)
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    if roundness > 0:
        return p_rounded_polygon(pts, roundness)
    return p_polygon(pts)


def p_capsule(x0, y0, x1, y1, width):
    """Rounded stroke between two points, as a filled outline."""
    ang = math.degrees(math.atan2(y1 - y0, x1 - x0))
    w = width / 2
    nx, ny = -math.sin(math.radians(ang)) * w, math.cos(math.radians(ang)) * w
    c = [("M", x0 + nx, y0 + ny), ("L", x1 + nx, y1 + ny)]
    c += arc_cmds(x1, y1, w, w, ang + 90, ang - 90, move=False)
    c.append(("L", x0 - nx, y0 - ny))
    c += arc_cmds(x0, y0, w, w, ang - 90, ang - 270, move=False)
    c.append(("Z",))
    return c


def p_crescent(cx, cy, r, inner, a0, a1, taper=True):
    """Motion smear: a crescent between angles a0 (trailing, thin) and a1 (leading, thick)."""
    n = 24
    outer, inner_pts = [], []
    for i in range(n + 1):
        t = i / n
        a = math.radians(a0 + (a1 - a0) * t)
        th = t if taper else 1.0
        rin = r - (r - inner) * (0.15 + 0.85 * th)
        outer.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        inner_pts.append((cx + rin * math.cos(a), cy + rin * math.sin(a)))
    pts = outer + inner_pts[::-1]
    return p_smooth(pts, closed=True, tension=0.2)


def blob_points(cx, cy, r, lobes=5, jitter=0.22, squash=1.0, spikes=0, spike_len=0.45, seed=1, n=None, rot=0):
    rnd = random.Random(seed)
    n = n or max(10, lobes * 4)
    phases = [rnd.uniform(0, math.tau) for _ in range(3)]
    amps = [jitter, jitter * 0.5, jitter * 0.25]
    freqs = [lobes, lobes * 2 + 1, lobes * 3 + 2]
    pts = []
    spike_dirs = []
    if isinstance(spikes, list):
        spike_dirs = [math.radians(a) for a in spikes]
    elif spikes:
        spike_dirs = [rnd.uniform(0, math.tau) for _ in range(int(spikes))]
    for i in range(n):
        a = math.tau * i / n + math.radians(rot)
        k = 1.0
        for f, am, ph in zip(freqs, amps, phases):
            k += am * math.sin(f * a + ph)
        for sd in spike_dirs:
            d = abs(((a - sd + math.pi) % math.tau) - math.pi)
            if d < 0.35:
                k += spike_len * (1 - d / 0.35) ** 2
        rr = r * k
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a) * squash))
    return pts


def p_blob(cx, cy, r, **kw):
    return p_smooth(blob_points(cx, cy, r, **kw), closed=True, tension=0.5)


def p_wave(x0, x1, y, amp, period, phase=0.0, bottom=None, steps=None):
    """Closed area under a sine wave from x0 to x1 (bottom = y of the floor)."""
    steps = steps or max(8, int((x1 - x0) / max(period / 8, 0.5)))
    pts = []
    for i in range(steps + 1):
        x = x0 + (x1 - x0) * i / steps
        pts.append((x, y + amp * math.sin((x / period + phase) * math.tau)))
    bottom = y + abs(amp) * 4 if bottom is None else bottom
    c = p_smooth(pts, closed=False, tension=0.5)
    c.append(("L", x1, bottom))
    c.append(("L", x0, bottom))
    c.append(("Z",))
    return c


# ----------------------------------------------------------------------------- SVG path data

def parse_svg_path(d: str):
    """Parse SVG path data (M L H V C S Q T A Z, absolute and relative) into our commands."""
    import re
    toks = re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", d)
    out = []
    i = 0
    cmd = None
    x = y = sx = sy = 0.0
    lcx = lcy = None  # last cubic control (for S)
    lqx = lqy = None  # last quad control (for T)

    def num():
        nonlocal i
        if i >= len(toks) or toks[i].isalpha():
            raise SpecError(f"bad path data near token {i}: '{d[:60]}'")
        v = float(toks[i])
        i += 1
        return v

    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                out.append(("Z",))
                x, y = sx, sy
                lcx = lqx = None
                continue
        elif cmd is None:
            raise SpecError("path data must start with a command")
        rel = cmd.islower()
        C = cmd.upper()
        if C == "M":
            nx, ny = num(), num()
            if rel:
                nx, ny = nx + x, ny + y
            out.append(("M", nx, ny))
            x, y = sx, sy = nx, ny
            cmd = "l" if rel else "L"
            lcx = lqx = None
        elif C == "L":
            nx, ny = num(), num()
            if rel:
                nx, ny = nx + x, ny + y
            out.append(("L", nx, ny))
            x, y = nx, ny
            lcx = lqx = None
        elif C == "H":
            nx = num() + (x if rel else 0)
            out.append(("L", nx, y))
            x = nx
            lcx = lqx = None
        elif C == "V":
            ny = num() + (y if rel else 0)
            out.append(("L", x, ny))
            y = ny
            lcx = lqx = None
        elif C in "CS":
            if C == "C":
                x1, y1 = num(), num()
                if rel:
                    x1, y1 = x1 + x, y1 + y
            else:
                x1, y1 = (2 * x - lcx, 2 * y - lcy) if lcx is not None else (x, y)
            x2, y2, nx, ny = num(), num(), num(), num()
            if rel:
                x2, y2, nx, ny = x2 + x, y2 + y, nx + x, ny + y
            out.append(("C", x1, y1, x2, y2, nx, ny))
            lcx, lcy = x2, y2
            lqx = None
            x, y = nx, ny
        elif C in "QT":
            if C == "Q":
                qx, qy = num(), num()
                if rel:
                    qx, qy = qx + x, qy + y
            else:
                qx, qy = (2 * x - lqx, 2 * y - lqy) if lqx is not None else (x, y)
            nx, ny = num(), num()
            if rel:
                nx, ny = nx + x, ny + y
            out.append(("C", x + 2 / 3 * (qx - x), y + 2 / 3 * (qy - y),
                        nx + 2 / 3 * (qx - nx), ny + 2 / 3 * (qy - ny), nx, ny))
            lqx, lqy = qx, qy
            lcx = None
            x, y = nx, ny
        elif C == "A":
            rx, ry, phi, large, sweep, nx, ny = num(), num(), num(), num(), num(), num(), num()
            if rel:
                nx, ny = nx + x, ny + y
            out += _svg_arc(x, y, rx, ry, phi, int(large), int(sweep), nx, ny)
            x, y = nx, ny
            lcx = lqx = None
        else:
            raise SpecError(f"unsupported path command '{cmd}'")
    return out


def _svg_arc(x1, y1, rx, ry, phi, fa, fs, x2, y2):
    if rx == 0 or ry == 0 or (x1 == x2 and y1 == y2):
        return [("L", x2, y2)]
    rx, ry = abs(rx), abs(ry)
    p = math.radians(phi)
    cp, sp = math.cos(p), math.sin(p)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    x1p, y1p = cp * dx + sp * dy, -sp * dx + cp * dy
    lam = x1p ** 2 / rx ** 2 + y1p ** 2 / ry ** 2
    if lam > 1:
        s = math.sqrt(lam)
        rx, ry = rx * s, ry * s
    num_ = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    co = math.sqrt(max(0.0, num_ / den)) if den else 0.0
    if fa == fs:
        co = -co
    cxp, cyp = co * rx * y1p / ry, -co * ry * x1p / rx
    cx = cp * cxp - sp * cyp + (x1 + x2) / 2
    cy = sp * cxp + cp * cyp + (y1 + y2) / 2

    def ang(ux, uy, vx, vy):
        a = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
        return a

    t1 = ang(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dt = ang((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not fs and dt > 0:
        dt -= math.tau
    elif fs and dt < 0:
        dt += math.tau
    cmds = arc_cmds(0, 0, rx, ry, math.degrees(t1), math.degrees(t1 + dt), move=False)
    m = (cp, sp, -sp, cp, cx, cy)
    return path_transform(cmds, m)


# ============================================================================= nodes

class Shape:
    __slots__ = ("path", "fill", "stroke", "width", "opacity", "rule", "cap", "join", "tag")

    def __init__(self, path, fill=None, stroke=None, width=1.0, opacity=1.0, rule="nonzero",
                 cap="round", join="round", tag=None):
        self.path = path
        self.fill = fill
        self.stroke = stroke
        self.width = float(width)
        self.opacity = float(opacity)
        self.rule = rule
        self.cap = cap
        self.join = join
        self.tag = tag

    def transformed(self, m):
        s = Shape(path_transform(self.path, m),
                  self.fill.transformed(m) if self.fill is not None and not isinstance(self.fill, tuple) else self.fill,
                  self.stroke.transformed(m) if self.stroke is not None and not isinstance(self.stroke, tuple)
                  else self.stroke,
                  self.width * mscale(m), self.opacity, self.rule, self.cap, self.join, self.tag)
        return s

    def recolored(self, fn):
        return Shape(self.path, map_paint(self.fill, fn), map_paint(self.stroke, fn), self.width, self.opacity,
                     self.rule, self.cap, self.join, self.tag)


class Group:
    __slots__ = ("children", "opacity", "clip", "tag")

    def __init__(self, children=None, opacity=1.0, clip=None, tag=None):
        self.children = list(children or [])
        self.opacity = float(opacity)
        self.clip = clip  # list of path command lists (union), in canvas coordinates
        self.tag = tag

    def transformed(self, m):
        return Group([c.transformed(m) for c in self.children], self.opacity,
                     [path_transform(p, m) for p in self.clip] if self.clip else None, self.tag)

    def recolored(self, fn):
        return Group([c.recolored(fn) for c in self.children], self.opacity, self.clip, self.tag)


def walk_shapes(nodes):
    for n in nodes:
        if isinstance(n, Group):
            yield from walk_shapes(n.children)
        else:
            yield n


def transform_nodes(nodes, m):
    if is_identity(m):
        return list(nodes)
    return [n.transformed(m) for n in nodes]


def recolor_nodes(nodes, fn):
    return [n.recolored(fn) for n in nodes]


def nodes_bbox(nodes):
    bb = None
    for s in walk_shapes(nodes):
        b = path_bbox(s.path)
        if b is None:
            continue
        if s.stroke is not None:
            w = s.width / 2
            b = (b[0] - w, b[1] - w, b[2] + w, b[3] + w)
        bb = b if bb is None else (min(bb[0], b[0]), min(bb[1], b[1]), max(bb[2], b[2]), max(bb[3], b[3]))
    return bb


def used_colors(nodes):
    out = set()
    for s in walk_shapes(nodes):
        for c in paint_colors(s.fill) + paint_colors(s.stroke):
            out.add(c)
    return out


# ============================================================================= SVG writer

def fmt(v: float) -> str:
    s = f"{v:.2f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def path_d(cmds) -> str:
    parts = []
    for c in cmds:
        if c[0] == "Z":
            parts.append("Z")
        else:
            parts.append(c[0] + " ".join(fmt(v) for v in c[1:]))
    return "".join(parts)


class SvgWriter:
    def __init__(self):
        self.defs = []
        self.ids = {}
        self.n = 0

    def paint(self, p, prefix="g"):
        if p is None:
            return "none", None
        if isinstance(p, tuple):
            return to_hex(p), (p[3] / 255 if p[3] < 255 else None)
        k = p.key()
        if k in self.ids:
            return f"url(#{self.ids[k]})", None
        self.n += 1
        gid = f"{prefix}{self.n}"
        self.ids[k] = gid
        stops = "".join(
            f'<stop offset="{fmt(o)}" stop-color="{to_hex(c)}"' +
            (f' stop-opacity="{fmt(c[3] / 255)}"' if c[3] < 255 else "") + "/>"
            for o, c in p.stops)
        if isinstance(p, Linear):
            self.defs.append(f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{fmt(p.x1)}" '
                             f'y1="{fmt(p.y1)}" x2="{fmt(p.x2)}" y2="{fmt(p.y2)}">{stops}</linearGradient>')
        else:
            a, b, c, d, e, f = p.m
            self.defs.append(f'<radialGradient id="{gid}" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="1" '
                             f'gradientTransform="matrix({" ".join(fmt(v) if abs(v) >= 0.005 else ("%.4f" % v).rstrip("0").rstrip(".") for v in (a, b, c, d, e, f))})">'
                             f'{stops}</radialGradient>')
        return f"url(#{gid})", None

    def shape(self, s: Shape) -> str:
        d = path_d(s.path)
        if not d:
            return ""
        attrs = [f'd="{d}"']
        fill, fo = self.paint(s.fill)
        attrs.append(f'fill="{fill}"')
        if fo is not None:
            attrs.append(f'fill-opacity="{fmt(fo)}"')
        if s.fill is not None and s.rule == "evenodd":
            attrs.append('fill-rule="evenodd"')
        if s.stroke is not None and s.width > 0:
            st, so = self.paint(s.stroke)
            attrs.append(f'stroke="{st}" stroke-width="{fmt(s.width)}"')
            if so is not None:
                attrs.append(f'stroke-opacity="{fmt(so)}"')
            attrs.append(f'stroke-linejoin="{s.join}" stroke-linecap="{s.cap}"')
        if s.opacity < 1:
            attrs.append(f'opacity="{fmt(s.opacity)}"')
        return "<path " + " ".join(attrs) + "/>"

    def node(self, n) -> str:
        if isinstance(n, Shape):
            return self.shape(n)
        inner = "".join(self.node(c) for c in n.children)
        if not inner:
            return ""
        attrs = []
        if n.opacity < 1:
            attrs.append(f'opacity="{fmt(n.opacity)}"')
        if n.clip:
            self.n += 1
            cid = f"c{self.n}"
            self.defs.append(f'<clipPath id="{cid}">' + "".join(f'<path d="{path_d(p)}"/>' for p in n.clip) +
                             "</clipPath>")
            attrs.append(f'clip-path="url(#{cid})"')
        if not attrs:
            return inner
        return "<g " + " ".join(attrs) + ">" + inner + "</g>"


def to_svg(nodes, w, h, px_w=None, px_h=None, title=None, background=None) -> str:
    """One SVG document. w/h are the viewBox (design units); px_w/px_h the nominal pixel size."""
    sw = SvgWriter()
    body = "".join(sw.node(n) for n in nodes)
    bg = f'<rect width="{fmt(w)}" height="{fmt(h)}" fill="{to_hex(background)}"/>' if background else ""
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" version="1.1" viewBox="0 0 {fmt(w)} {fmt(h)}" '
            f'width="{fmt(px_w or w)}" height="{fmt(px_h or h)}">')
    t = f"<title>{title}</title>" if title else ""
    defs = f"<defs>{''.join(sw.defs)}</defs>" if sw.defs else ""
    return head + t + defs + bg + body + "</svg>\n"


def animated_svg(frames_nodes, durations_ms, w, h, px_w=None, px_h=None, loop=True, title=None) -> str:
    """A self-playing SVG (SMIL): one group per frame, switched on and off by discrete animations."""
    sw = SvgWriter()
    total = max(1, sum(durations_ms))
    groups = []
    t = 0
    for i, (nodes, d) in enumerate(zip(frames_nodes, durations_ms)):
        body = "".join(sw.node(n) for n in nodes)
        a0, a1 = t / total, (t + d) / total
        t += d
        if len(frames_nodes) == 1:
            groups.append(f"<g>{body}</g>")
            continue
        # values: hidden before a0, visible a0..a1, hidden after
        key_times, values = ["0"], ["none" if a0 > 0 else "inline"]
        if a0 > 0:
            key_times.append(fmt(a0))
            values.append("inline")
        if a1 < 1:
            key_times.append(fmt(a1))
            values.append("none")
        rep = "indefinite" if loop else "1"
        fill = "" if loop else (' fill="freeze"' if i == len(frames_nodes) - 1 else "")
        groups.append(f'<g display="{"inline" if a0 == 0 else "none"}"><animate attributeName="display" '
                      f'dur="{total}ms" repeatCount="{rep}" calcMode="discrete" keyTimes="{";".join(key_times)}" '
                      f'values="{";".join(values)}"{fill}/>{body}</g>')
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" version="1.1" viewBox="0 0 {fmt(w)} {fmt(h)}" '
            f'width="{fmt(px_w or w)}" height="{fmt(px_h or h)}">')
    t_ = f"<title>{title}</title>" if title else ""
    defs = f"<defs>{''.join(sw.defs)}</defs>" if sw.defs else ""
    return head + t_ + defs + "".join(groups) + "</svg>\n"


# ============================================================================= rasteriser

SS = 4  # supersampling factor


@lru_cache(maxsize=1)
def _linear_src():
    """1 x 4096 ramp: rows 1536..2559 go 0 -> 255, constant outside (t from -1.5 to 2.5)."""
    im = Image.new("L", (1, 4096))
    data = [0] * 1536 + [min(255, int(i / 1023 * 255 + 0.5)) for i in range(1024)] + [255] * 1536
    im.putdata(data)
    return im


@lru_cache(maxsize=1)
def _radial_src():
    """1024 x 1024: value = distance from the centre, radius 1 = 256 px, clamped at 255."""
    n = 1024
    im = Image.new("L", (n, n))
    c = (n - 1) / 2
    row = []
    data = []
    for y in range(n):
        dy = (y - c) / 256
        dy2 = dy * dy
        row = [min(255, int(math.sqrt(((x - c) / 256) ** 2 + dy2) * 255 + 0.5)) for x in range(n)]
        data.extend(row)
    im.putdata(data)
    return im


def _stops_lut(stops):
    stops = sorted(stops, key=lambda s: s[0])
    luts = [[], [], [], []]
    for i in range(256):
        t = i / 255
        if t <= stops[0][0]:
            c = stops[0][1]
        elif t >= stops[-1][0]:
            c = stops[-1][1]
        else:
            for j in range(len(stops) - 1):
                o0, c0 = stops[j]
                o1, c1 = stops[j + 1]
                if o0 <= t <= o1:
                    u = (t - o0) / (o1 - o0) if o1 > o0 else 0
                    c = tuple(c0[k] + (c1[k] - c0[k]) * u for k in range(4))
                    break
        for k in range(4):
            luts[k].append(int(round(c[k])))
    return luts


def _paint_image(p, box, sc):
    """RGBA image of paint p over integer pixel box (x0, y0, x1, y1); sc maps design -> pixels."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if isinstance(p, tuple):
        return Image.new("RGBA", (w, h), p)
    if isinstance(p, Linear):
        ax, ay = p.x1 * sc, p.y1 * sc
        bx, by = p.x2 * sc, p.y2 * sc
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy or 1e-9
        # t(x, y) = ((x+x0+0.5-ax)*dx + (y+y0+0.5-ay)*dy)/L2 ; v = 1536 + t*1023
        k = 1023 / L2
        a = 0.0
        b = 0.0
        c = 0.5
        d = dx * k
        e = dy * k
        f = 1536 + ((x0 + 0.5 - ax) * dx + (y0 + 0.5 - ay) * dy) * k
        idx = _linear_src().transform((w, h), Image.AFFINE, (a, b, c, d, e, f), resample=Image.BILINEAR)
    else:
        # inverse of the gradient matrix maps a pixel to the unit circle
        a_, b_, c_, d_, e_, f_ = p.m
        a_, b_, c_, d_, e_, f_ = a_ * sc, b_ * sc, c_ * sc, d_ * sc, e_ * sc, f_ * sc
        det = a_ * d_ - b_ * c_
        if abs(det) < 1e-12:
            return Image.new("RGBA", (w, h), p.stops[-1][1])
        ia, ib, ic, id_ = d_ / det, -b_ / det, -c_ / det, a_ / det
        # u = ia*(X-e) + ic*(Y-f), v = ib*(X-e) + id*(Y-f), X = x + x0 + 0.5
        cx = 511.5
        A = ia * 256
        B = ic * 256
        C = (ia * (x0 + 0.5 - e_) + ic * (y0 + 0.5 - f_)) * 256 + cx
        D = ib * 256
        E = id_ * 256
        F = (ib * (x0 + 0.5 - e_) + id_ * (y0 + 0.5 - f_)) * 256 + cx
        idx = _radial_src().transform((w, h), Image.AFFINE, (A, B, C, D, E, F), resample=Image.BILINEAR,
                                      fillcolor=255)
    luts = _stops_lut(p.stops)
    return Image.merge("RGBA", [idx.point(luts[k]) for k in range(4)])


def _fill_mask(cmds, sc, box, rule, ss=SS):
    """Coverage mask ('L') of the path filled, over the pixel box."""
    x0, y0, x1, y1 = box
    W, H = (x1 - x0) * ss, (y1 - y0) * ss
    m = Image.new("L", (W, H), 0)
    polys = [p for p, _ in flatten(cmds, 0.25 / (sc * ss) * ss)]
    polys = [[((x * sc - x0) * ss, (y * sc - y0) * ss) for x, y in p] for p in polys if len(p) >= 3]
    if not polys:
        return None
    if len(polys) == 1 or rule == "evenodd":
        if len(polys) == 1:
            ImageDraw.Draw(m).polygon(polys[0], fill=255)
        else:
            for p in polys:
                tmp = Image.new("L", (W, H), 0)
                ImageDraw.Draw(tmp).polygon(p, fill=255)
                m = ImageChops.logical_xor(m.convert("1"), tmp.convert("1")).convert("L")
    else:
        # nonzero: subpaths wound like the biggest one add, the others cut holes
        areas = [signed_area(p) for p in polys]
        main = max(range(len(polys)), key=lambda i: abs(areas[i]))
        sign = 1 if areas[main] >= 0 else -1
        adds = [p for p, a in zip(polys, areas) if (a >= 0) == (sign > 0)]
        cuts = [p for p, a in zip(polys, areas) if (a >= 0) != (sign > 0)]
        d = ImageDraw.Draw(m)
        for p in adds:
            d.polygon(p, fill=255)
        for p in cuts:
            d.polygon(p, fill=0)
    return m.reduce(ss) if ss > 1 else m


def _stroke_mask(cmds, sc, box, width, cap, ss=SS):
    x0, y0, x1, y1 = box
    W, H = (x1 - x0) * ss, (y1 - y0) * ss
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    wpx = max(1.0, width * sc * ss)
    r = wpx / 2
    for p, closed in flatten(cmds, 0.25 / sc):
        pts = [((x * sc - x0) * ss, (y * sc - y0) * ss) for x, y in p]
        if closed:
            pts = pts + [pts[0], pts[1] if len(pts) > 1 else pts[0]]
        if len(pts) >= 2:
            d.line(pts, fill=255, width=int(round(wpx)), joint="curve")
        # round joins at every vertex keep thick strokes smooth
        if wpx > 6:
            step = max(1, len(pts) // 400)
            for (x, y) in pts[::step]:
                d.ellipse((x - r, y - r, x + r, y + r), fill=255)
        if cap == "round" and not closed and pts:
            for (x, y) in (pts[0], pts[-1]):
                d.ellipse((x - r, y - r, x + r, y + r), fill=255)
    return m.reduce(ss) if ss > 1 else m


def _pixel_box(bb, sc, pad, W, H):
    x0 = max(0, int(math.floor(bb[0] * sc - pad)))
    y0 = max(0, int(math.floor(bb[1] * sc - pad)))
    x1 = min(W, int(math.ceil(bb[2] * sc + pad)))
    y1 = min(H, int(math.ceil(bb[3] * sc + pad)))
    if x1 <= x0 or y1 <= y0:
        return None
    return (x0, y0, x1, y1)


def _composite(canvas, layer_rgba, cov, box, opacity):
    """Paint layer_rgba through coverage cov onto canvas at box."""
    a = layer_rgba.getchannel("A")
    a = ImageChops.multiply(a, cov)
    if opacity < 1:
        a = a.point(lambda v, o=opacity: int(v * o + 0.5))
    layer_rgba.putalpha(a)
    canvas.alpha_composite(layer_rgba, (box[0], box[1]))


def _raster_shape(canvas, s: Shape, sc):
    W, H = canvas.size
    bb = path_bbox(s.path)
    if bb is None:
        return
    pad = 2 + (s.width * sc / 2 if s.stroke is not None else 0)
    box = _pixel_box(bb, sc, pad, W, H)
    if box is None:
        return
    if s.fill is not None:
        cov = _fill_mask(s.path, sc, box, s.rule)
        if cov is not None:
            _composite(canvas, _paint_image(s.fill, box, sc), cov, box, s.opacity)
    if s.stroke is not None and s.width > 0:
        cov = _stroke_mask(s.path, sc, box, s.width, s.cap)
        _composite(canvas, _paint_image(s.stroke, box, sc), cov, box, s.opacity)


def _raster_nodes(canvas, nodes, sc):
    for n in nodes:
        if isinstance(n, Shape):
            _raster_shape(canvas, n, sc)
        else:
            if not n.children:
                continue
            if n.opacity >= 1 and not n.clip:
                _raster_nodes(canvas, n.children, sc)
                continue
            layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
            _raster_nodes(layer, n.children, sc)
            a = layer.getchannel("A")
            if n.clip:
                clip = Image.new("L", canvas.size, 0)
                for p in n.clip:
                    bb = path_bbox(p)
                    if bb is None:
                        continue
                    box = _pixel_box(bb, sc, 2, canvas.width, canvas.height)
                    if box is None:
                        continue
                    cov = _fill_mask(p, sc, box, "nonzero")
                    if cov is not None:
                        region = clip.crop(box)
                        clip.paste(ImageChops.lighter(region, cov), box[:2])
                a = ImageChops.multiply(a, clip)
            if n.opacity < 1:
                a = a.point(lambda v, o=n.opacity: int(v * o + 0.5))
            layer.putalpha(a)
            canvas.alpha_composite(layer)


def rasterize(nodes, w, h, px_w, px_h=None, background=None) -> Image.Image:
    """Render nodes (design units, viewBox 0 0 w h) to an RGBA image of px_w x px_h."""
    px_h = px_h or int(round(px_w * h / w))
    sc = px_w / w
    canvas = Image.new("RGBA", (int(px_w), int(px_h)), background or (0, 0, 0, 0))
    _raster_nodes(canvas, nodes, sc)
    return canvas


# ============================================================================= misc helpers

def ease(kind: str, u: float) -> float:
    u = max(0.0, min(1.0, u))
    if kind == "smooth":
        return u * u * (3 - 2 * u)
    if kind == "in":
        return u * u
    if kind == "out":
        return 1 - (1 - u) * (1 - u)
    if kind == "step":
        return 0.0
    if kind == "back":
        s = 1.70158
        u -= 1
        return u * u * ((s + 1) * u + s) + 1
    if kind == "elastic":
        if u in (0.0, 1.0):
            return u
        return 2 ** (-10 * u) * math.sin((u * 10 - 0.75) * (2 * math.pi / 3)) + 1
    return u


def checkerboard(w, h, cell=8, a=(58, 60, 74, 255), b=(70, 72, 88, 255)):
    im = Image.new("RGBA", (w, h), a)
    d = ImageDraw.Draw(im)
    for y in range(0, h, cell):
        for x in range(0, w, cell):
            if (x // cell + y // cell) % 2:
                d.rectangle((x, y, x + cell - 1, y + cell - 1), fill=b)
    return im
