"""VectorForge UI kit generator: the `"uikit"` spec block, drawn in vectors.

One spec builds a whole game-UI kit on a shared material and colour system: pill and round buttons with
normal / hover / pressed / disabled states, icon buttons, toggles with turn-on / turn-off clips, checkboxes
and radios, slanted or capsule bars with fill pieces and pre-filled levels, glowing 9-slice frames (with a
pulse clip) and panels, gems, crests and winged badges, stars, hearts, LEDs and loading spinners.

Every piece is drawn as vector shapes in design units (the same sizes as SpriteForge's pixels) and exported
as its own SVG, its own PNG, a named-sprite atlas (PNG + JSON with 9-slice borders per sprite, and an SVG) at
the main `scale` and at each of `export_scales`, animated sheets and SVGs for toggles, spinners and frame
pulses, and a preview with stretched 9-slice tests. This is the vector counterpart of SpriteForge's UI kit:
the same spec keys, materials, colours, pieces and sprite names.
"""
from __future__ import annotations

import json
import math
import os

from PIL import Image

import vfcore as vc

VF = None

MATERIALS = {
    "steel": ["m0", "m1", "m2", "m3", "m4"],
    "dark": ["ink", "s0", "s1", "s2", "s3"],
    "bronze": ["w0", "w1", "w2", "w3", "o2"],
    "gold": ["o0", "o1", "o2", "n3", "wh"],
    "wood": ["w0", "d1", "d2", "d3", "n2"],
    "stone": ["s0", "s1", "s2", "s3", "s4"],
}
COLORS = {
    "red": ["c0", "c1", "c2", "c3", "wh"],
    "orange": ["w1", "o0", "o1", "o2", "wh"],
    "yellow": ["o0", "o1", "o2", "n3", "wh"],
    "green": ["e0", "e1", "e2", "e3", "wh"],
    "cyan": ["a0", "a1", "a2", "a3", "wh"],
    "blue": ["b0", "b1", "b2", "b3", "wh"],
    "purple": ["p0", "p1", "p2", "p3", "wh"],
    "white": ["s1", "s2", "s3", "s4", "wh"],
}
DISABLED = ["s0", "s1", "s1", "s2", "s2"]
TRACK = ["ink", "ink", "s0", "s1", "s1"]
GLYPH_SIZE = {"right": (4, 5), "left": (4, 5), "up": (5, 3), "down": (5, 3), "plus": (5, 5), "minus": (5, 1),
              "close": (5, 5), "check": (6, 5), "pause": (5, 5), "play": (4, 7)}
GLYPHS = tuple(GLYPH_SIZE)
SPINNERS = ("segments", "petals", "dots")
BADGES = ("shield", "crest", "wings", "crest_wings")
UIKIT_KEYS = ("materials", "colors", "outline", "buttons", "round_buttons", "icon_buttons", "toggles",
              "checkboxes", "bars", "frames", "panels", "gems", "badges", "stars", "hearts", "leds", "spinners",
              "columns", "reference_resolution", "preview_zoom")
SPEC_KEYS = ("name", "uikit", "palette", "scale", "export_scales", "zoom", "description")
STATES = ("normal", "hover", "pressed", "disabled")
DEFAULT_SCALE = 4
FAR = 1000.0


# ---------------------------------------------------------------- small helpers

def S(path, fill, **kw):
    return vc.Shape(path, fill=fill, **kw)


def moved(path, dx, dy):
    return vc.path_transform(path, vc.translate(dx, dy))


def rim(path, color, dx=0.0, dy=1.0):
    """The band of `path` that `path` moved by (dx, dy) does not cover: dy=1 is the top rim, dy=-1 the bottom
    rim, dx=1 the left rim (all one unit wide)."""
    return vc.Group([S(path + moved(path, dx, dy), color, rule="evenodd")], clip=[path])


def alpha(c, a):
    return (c[0], c[1], c[2], int(a))


def mixc(a, b, t):
    return vc.mix(a, b, t)


def bbox(path):
    return vc.path_bbox(path)


def vgrad(y0, y1, stops):
    return vc.Linear(0, y0, 0, y1, stops)


def face_paint(R, x0, y0, x1, y1):
    """Lit from the top-left: lighter there, darker toward the bottom-right."""
    return vc.Linear(x0, y0, x1, y1, [(0, mixc(R[3], R[2], 0.35)), (0.5, R[2]), (1, mixc(R[2], R[1], 0.45))])


def ring(path_out, path_in, color):
    return S(path_out + path_in, color, rule="evenodd")


# ---------------------------------------------------------------- shading

def bevel(geom, R, ol, lip=2, gloss=True):
    """Raised plate: outline, shaded face, light top edge, a darker lip of `lip` units at the bottom, gloss."""
    out = [S(geom(0), ol)]
    inner = geom(1)
    x0, y0, x1, y1 = bbox(inner)
    kids = [S(inner, face_paint(R, x0, y0, x1, y1 - lip))]
    if lip:
        kids.append(S(vc.p_rect(x0 - 1, y1 - lip, x1 + 1, y1 + 1), R[1]))
        kids.append(rim(inner, R[0], 0, -1))
    kids.append(vc.Group([rim(inner, R[3])], clip=[vc.p_rect(x0 - 1, y0 - 1, x1 + 1, y1 - lip)]))
    if gloss and y1 - lip - y0 >= 3:
        a = x0 + 2.2
        b = min(x1 - 2.2, a + max(1.0, (x1 - x0) / 3))
        kids.append(S(vc.p_capsule(a, y0 + 1.5, b, y0 + 1.5, 0.9), R[4]))
    out.append(vc.Group(kids, clip=[inner]))
    return out


def inset(geom, R, ol):
    """Sunken well: outline, dark top inner edge, light bottom inner edge."""
    inner = geom(1)
    return [S(geom(0), ol), S(inner, R[2]), rim(inner, R[0]), rim(inner, R[3], 0, -1)]


def dome(geom, R, ol, spec=True):
    """Rounded, lit from the top-left: a radial ramp, a dark bottom edge and a specular spot."""
    inner = geom(1)
    x0, y0, x1, y1 = bbox(inner)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    rx, ry = max(0.5, (x1 - x0) / 2), max(0.5, (y1 - y0) / 2)
    paint = vc.Radial(cx - 0.35 * rx, cy - 0.45 * ry, 1.55 * rx, 1.55 * ry,
                      [(0, R[3]), (0.45, R[2]), (1, R[1])])
    out = [S(geom(0), ol), S(inner, paint), rim(inner, R[1], 0, -1)]
    if spec:
        sr = max(0.5, min(rx, ry) * 0.22)
        out.append(S(vc.p_ellipse(cx - 0.42 * rx, cy - 0.45 * ry, sr * 1.3, sr), R[4]))
    return out


def facets(inner, R, cx, cy):
    """Cut gem: four facets around (cx, cy), lit from the top-left."""
    x0, y0, x1, y1 = bbox(inner)
    q = [(vc.p_rect(x0 - 1, y0 - 1, cx, cy), R[3]), (vc.p_rect(cx, y0 - 1, x1 + 1, cy), R[2]),
         (vc.p_rect(x0 - 1, cy, cx, y1 + 1), R[2]), (vc.p_rect(cx, cy, x1 + 1, y1 + 1), R[1])]
    return vc.Group([S(inner, R[2])] + [S(p, c) for p, c in q], clip=[inner])


# ---------------------------------------------------------------- glyphs

def glyph_paths(name, x, y):
    w, h = GLYPH_SIZE[name]
    P = lambda pts: vc.p_rounded_polygon([(x + a, y + b) for a, b in pts], 0.25)  # noqa: E731
    R = lambda a, b, c, d: vc.p_roundrect(x + a, y + b, x + c, y + d, 0.25)  # noqa: E731
    C = lambda a, b, c, d, wd: vc.p_capsule(x + a, y + b, x + c, y + d, wd)  # noqa: E731
    if name == "right":
        return [P([(0, 0), (w, h / 2), (0, h)])]
    if name == "left":
        return [P([(w, 0), (0, h / 2), (w, h)])]
    if name == "up":
        return [P([(0, h), (w / 2, 0), (w, h)])]
    if name == "down":
        return [P([(0, 0), (w, 0), (w / 2, h)])]
    if name == "plus":
        return [R(2, 0, 3, 5), R(0, 2, 5, 3)]
    if name == "minus":
        return [R(0, 0, 5, 1)]
    if name == "close":
        return [C(0.6, 0.6, 4.4, 4.4, 1.2), C(4.4, 0.6, 0.6, 4.4, 1.2)]
    if name == "check":
        return [C(0.7, 2.5, 2.3, 4.2, 1.3), C(2.3, 4.2, 5.4, 0.7, 1.3)]
    if name == "pause":
        return [R(0, 0, 2, 5), R(3, 0, 5, 5)]
    return [P([(0, 0), (w, h / 2), (0, h)])]  # play


def glyph(name, x, y, c, shadow=None):
    out = []
    if shadow is not None:
        out += [S(moved(p, 0, 1), shadow) for p in glyph_paths(name, x, y)]
    out += [S(p, c) for p in glyph_paths(name, x, y)]
    return out


# ---------------------------------------------------------------- pieces (each returns nodes in a w x h box)

def state_ramp(R, state, dis):
    if state == "hover":
        return [R[1], R[2], R[3], R[4], R[4]]
    if state == "disabled":
        return dis
    return R


def rr_geom(x0, y0, x1, y1, r):
    return lambda d: vc.p_roundrect(x0 + d, y0 + d, x1 - d, y1 - d, max(0.0, r - d))


def pressed_top(geom, R):
    inner = geom(1)
    return [rim(inner, R[1])]


def pill_button(W, H, R, ol, state, dis, lip=2):
    r = (H - lip) / 2
    if state == "pressed":
        g = rr_geom(0, lip, W, H, r)
        return bevel(g, R, ol, lip=0, gloss=False) + pressed_top(g, R)
    return bevel(rr_geom(0, 0, W, H, r), state_ramp(R, state, dis), ol, lip=lip, gloss=state != "disabled")


def square_button(Sz, R, ol, state, dis, icon, light, lip=2):
    pressed = state == "pressed"
    g = rr_geom(0, lip if pressed else 0, Sz, Sz, 3)
    RR = state_ramp(R, state, dis)
    out = bevel(g, R if pressed else RR, ol, lip=0 if pressed else lip, gloss=not pressed and state != "disabled")
    if pressed:
        out += pressed_top(g, R)
    if icon:
        gw, gh = GLYPH_SIZE[icon]
        gx = (Sz - gw) // 2
        gy = (Sz - lip - gh) // 2 + (lip if pressed else 0)
        gc = light if state != "disabled" else dis[3]
        out += glyph(icon, gx, gy, gc, shadow=RR[1])
    return out


def ell_geom(cx, cy, rx, ry):
    return lambda d: vc.p_ellipse(cx, cy, max(0.4, rx - d), max(0.4, ry - d))


def round_button(Sz, R, base, ol, pressed):
    rb = Sz / 2
    out = dome(ell_geom(rb, rb + 2, rb, rb - 1.5), base, ol, spec=False)
    cap_y = rb + (1.5 if pressed else 0)
    out += dome(ell_geom(rb, cap_y, rb - 2, rb - 3), R if not pressed else [R[0], R[1], R[1], R[2], R[3]], ol,
                spec=not pressed)
    return out


def toggle(W, H, R, track_on, ol, t, trk):
    """t in 0..1: knob position (0 = off, left; 1 = on, right)."""
    on = t >= 0.5
    out = inset(rr_geom(0, 1, W, H - 1, (H - 2) / 2), track_on if on else trk, ol)
    if on:
        out.append(S(vc.p_roundrect(3.6, H / 2 - 1.1, 4.8, H / 2 + 1.1, 0.5), track_on[4]))
    else:
        out.append(S(vc.p_ellipse(W - 5.5, H / 2, 1.6, 1.6), trk[3]))
    d = H
    kx = t * (W - d)
    out += dome(ell_geom(kx + d / 2, d / 2, d / 2, d / 2), R, ol)
    return out


def checkbox(Sz, trk, color, ol, on, radio=False):
    g = ell_geom(Sz / 2, Sz / 2, Sz / 2, Sz / 2) if radio else rr_geom(0, 0, Sz, Sz, 2)
    out = inset(g, trk, ol)
    if on:
        if radio:
            out += dome(ell_geom(Sz / 2, Sz / 2, Sz / 2 - 2.2, Sz / 2 - 2.2), color, ol)
        else:
            gw, gh = GLYPH_SIZE["check"]
            out += glyph("check", (Sz - gw) / 2, (Sz - gh) / 2, color[3], shadow=color[0])
    return out


def bar_geom(L, T, style, vertical):
    if vertical:
        return rr_geom(0, 0, T, L, T / 2)
    if style == "capsule":
        return rr_geom(0, 0, L, T, T / 2)
    q = math.sqrt(2) - 1

    def g(d):
        return vc.p_polygon([(T + d * q, d), (L - d * math.sqrt(2) - d, d),
                             (L - T - d * math.sqrt(2) + d, T - d), (d + d * math.sqrt(2), T - d)])
    return g


def bar_frame(L, T, M, ol, style, vertical, trk):
    g = bar_geom(L, T, style, vertical)
    inner = g(1)
    return [S(g(0), ol), vc.Group([S(inner, M[2]), rim(inner, M[3]), rim(inner, M[1], 0, -1)], clip=[inner]),
            S(g(2), trk[1])]


def bar_fill(L, T, C, style, vertical, level=1.0, segments=0):
    if level <= 0:
        return []
    well = bar_geom(L, T, style, vertical)(2)
    x0, y0, x1, y1 = bbox(well)
    if vertical:
        cut = y1 - (y1 - y0) * level
        region = vc.p_rect(-FAR, cut, FAR, FAR)
        edge = vc.p_rect(-FAR, cut, FAR, cut + 1)
    else:
        cut = x0 + (x1 - x0) * level
        sl = 0 if style == "capsule" else 1
        yc = (y0 + y1) / 2
        region = vc.p_polygon([(-FAR, -FAR), (cut + sl * (yc + FAR), -FAR), (cut - sl * (FAR - yc), FAR), (-FAR, FAR)])
        edge = vc.p_polygon([(cut - 1 + sl * (yc + FAR), -FAR), (cut + sl * (yc + FAR), -FAR),
                             (cut - sl * (FAR - yc), FAR), (cut - 1 - sl * (FAR - yc), FAR)])
    kids = [S(well, vgrad(y0, y1, [(0, C[3]), (0.35, C[2]), (1, mixc(C[2], C[1], 0.6))])),
            rim(well, C[3]), rim(well, C[1], 0, -1)]
    if vertical:
        kids.append(rim(well, C[3], 1, 0))
    else:
        n = max(2.0, (x1 - x0) / 5)
        kids.append(S(vc.p_capsule(x0 + 1.5, y0 + 0.55, x0 + 1.5 + n, y0 + 0.55, 0.9), C[4]))
    if segments:
        step = segments
        if vertical:
            y = y1 - step
            while y > y0 + 0.5:
                kids.append(S(vc.p_rect(-FAR, y, FAR, y + 1), C[1]))
                y -= step
        else:
            sl = 0 if style == "capsule" else 1
            x = x0 + step
            while x < x1 + T:
                kids.append(S(vc.p_polygon([(x - 1, y0 - 1), (x, y0 - 1), (x - sl * (y1 - y0 + 2), y1 + 1),
                                            (x - 1 - sl * (y1 - y0 + 2), y1 + 1)]), C[1]))
                x += step
    if level < 1:
        kids.append(S(edge, C[3]))
    return [vc.Group([vc.Group(kids, clip=[region])], clip=[well])]


def glow_frame(Sz, C, corners=True, Sh=None, pulse=1.0):
    Sh = Sh or Sz
    mid = vc.p_roundrect(2.5, 2.5, Sz - 2.5, Sh - 2.5, 1.5)
    out = [S(mid, None, stroke=alpha(C[1], min(255, 70 * pulse)), width=4.6),
           S(mid, None, stroke=alpha(C[2], min(255, 145 * pulse)), width=2.8),
           S(mid, None, stroke=C[3], width=1.0)]
    if corners:
        n = 2.6
        for (ax, ay, bx, by) in ((2.5, 2.5, 2.5 + n, 2.5), (2.5, 2.5, 2.5, 2.5 + n),
                                 (Sz - 2.5, Sh - 2.5, Sz - 2.5 - n, Sh - 2.5), (Sz - 2.5, Sh - 2.5, Sz - 2.5, Sh - 2.5 - n)):
            out.append(S(vc.p_capsule(ax, ay, bx, by, 1.0), C[4]))
    return out


def panel(Sz, M, ol, screen, trk):
    out = bevel(rr_geom(0, 0, Sz, Sz, 3), M, ol, lip=2, gloss=False)
    for (x, y) in ((2.5, 2.5), (Sz - 2.5, 2.5), (2.5, Sz - 4.5), (Sz - 2.5, Sz - 4.5)):
        out.append(S(vc.p_ellipse(x, y + 0.35, 0.75), M[1]))
        out.append(S(vc.p_ellipse(x, y, 0.7), M[4]))
    if screen:
        out += inset(rr_geom(4, 4, Sz - 4, Sz - 6, 2), trk, M[0])
        out.append(S(vc.p_polygon([(6, 5.5), (10, 5.5), (6, 9.5)]), alpha(trk[4], 60)))
    return out


def diamond_geom(Sz):
    c = Sz / 2
    k = math.sqrt(2)
    return lambda d: vc.p_polygon([(c, d * k), (Sz - d * k, c), (c, Sz - d * k), (d * k, c)])


def gem(Sz, C, ol, arrow=None):
    g = diamond_geom(Sz)
    c = Sz / 2
    inner = g(1)
    out = [S(g(0), ol), facets(inner, C, c, c)]
    t = 2.4
    out.append(S(vc.p_polygon([(c, c - t), (c + t, c), (c, c + t), (c - t, c)]), C[2]))
    out.append(S(vc.p_polygon([(c, c - t), (c, c), (c - t, c)]), C[3]))
    out.append(S(vc.p_ellipse(c * 0.6, c * 0.62, 0.75), C[4]))
    if arrow and arrow != "none":
        gw, gh = GLYPH_SIZE[arrow]
        out += glyph(arrow, int(c - gw / 2), int(c - gh / 2), C[4], shadow=C[0])
    return out


def orb(Sz, C, ol):
    return dome(ell_geom(Sz / 2, Sz / 2, Sz / 2, Sz / 2), C, ol)


def shield_geom(W, H):
    pts = [(0, 3.4), (W * 0.12, 2.2), (W * 0.3, 3.2), (W * 0.42, 1.0), (W * 0.5, 0.15), (W * 0.58, 1.0),
           (W * 0.7, 3.2), (W * 0.88, 2.2), (W, 3.4), (W, H * 0.5), (W * 0.8, H * 0.73), (W * 0.5, H),
           (W * 0.2, H * 0.73), (0, H * 0.5)]
    base = vc.p_rounded_polygon(pts, 1.0)
    cx, cy = W / 2, H * 0.45

    def g(d):
        if not d:
            return base
        return vc.path_transform(base, vc.around(cx, cy, vc.scale((W - 2 * d) / W, (H - 2 * d) / H)))
    return g


def shield(W, H, C, ol, filled):
    g = shield_geom(W, H)
    if filled:
        return [S(g(0), ol), facets(g(1), C, W / 2, H * 0.42),
                S(g(3.5), None, stroke=alpha(C[4], 120), width=0.9)]
    band = g(1) + g(3)
    return [ring(g(0), g(4), ol),
            S(band, vgrad(0, H, [(0, C[3]), (0.4, C[2]), (1, C[1])]), rule="evenodd")]


def wings(W, H, C, ol):
    """Rank banner: three feathered bands per side, shorter toward the bottom."""
    c = W / 2
    bh = max(2, (H - 2) // 3)
    polys = []
    for i in range(3):
        y0 = 1 + i * bh
        reach = c - 1 - i * (c * 0.22)
        for sgn in (1, -1):
            pts = [(c + sgn * 1, y0), (c + sgn * reach, y0), (c + sgn * (reach - bh), y0 + bh), (c + sgn * 1, y0 + bh)]
            polys.append((i, vc.p_polygon(pts)))
    out = [S(p, ol, stroke=ol, width=2.0) for _, p in polys]
    for i, p in polys:
        R = C if i % 2 == 0 else [C[0], C[1], C[1], C[2], C[3]]
        y0 = 1 + i * bh
        out.append(S(p, vgrad(y0, y0 + bh, [(0, R[3]), (0.35, R[2]), (1, R[1])])))
    return out


def crest_wings(W, H, C, ol):
    out = vc.transform_nodes(wings(W, H - 4, C, ol), vc.translate(0, 2))
    sw = max(10, W // 3)
    return out + vc.transform_nodes(shield(sw, H, C, ol, True), vc.translate((W - sw) // 2, 0))


def star_geom(Sz):
    cx, cy, r = Sz / 2, Sz / 2 + 0.4, Sz / 2
    return lambda d: vc.p_star(cx, cy, r - d * 1.6, (r - d * 1.6) * 0.5, 5, -90, 0.35)


def star(Sz, C, empty, ol, fill):
    g = star_geom(Sz)
    inner = g(1)
    out = [S(g(0), ol), S(inner, empty[1]), rim(inner, empty[0], 0, -1)]
    if fill > 0:
        part = [S(inner, vc.Linear(0, 0, Sz, Sz, [(0, C[3]), (0.5, C[2]), (1, C[1])])), rim(inner, C[3])]
        out.append(vc.Group([vc.Group(part, clip=[vc.p_rect(-1, -1, fill * Sz, Sz + 1)])], clip=[inner]))
        if fill >= 1:
            out.append(S(vc.p_ellipse(Sz / 2 - 0.6, Sz / 2 - 0.4, 0.7), C[4]))
    return out


def heart_paths(Sz, d):
    r = Sz * 0.27 - d
    tri = vc.p_polygon([(0.3 + d * 1.3, Sz * 0.42), (Sz - 0.3 - d * 1.3, Sz * 0.42), (Sz / 2, Sz - 1 - d * 1.5)])
    return vc.p_ellipse(Sz * 0.29, Sz * 0.32, r, r) + vc.p_ellipse(Sz * 0.71, Sz * 0.32, r, r) + tri


def heart(Sz, C, empty, ol, fill):
    outer, inner = heart_paths(Sz, 0), heart_paths(Sz, 1)
    out = [S(outer, ol), S(inner, empty[1])]
    if fill > 0:
        part = [S(inner, vc.Linear(0, 0, Sz, Sz, [(0, C[3]), (0.45, C[2]), (1, C[1])]))]
        out.append(vc.Group(part, clip=[vc.p_rect(-1, -1, fill * Sz, Sz + 1)]))
        out.append(vc.Group([S(vc.p_ellipse(Sz * 0.27, Sz * 0.27, 0.9, 0.7), C[4])],
                            clip=[vc.p_rect(-1, -1, fill * Sz, Sz + 1)]))
    return out


def led(W, H, C, ol, on):
    R = C if on else [C[0], C[0], C[1], C[1], C[2]]
    out = []
    if on:
        out.append(S(vc.p_roundrect(0, 0, W, H, H / 2), alpha(C[3], 90)))
    return out + dome(rr_geom(0, 0, W, H, H / 2), R, ol, spec=on)


def spinner_frames(style, Sz, C, ol, n=None):
    """Loading spinner: n pieces around a ring; the lit piece walks round with a two-step fading trail."""
    n = n or (12 if style == "dots" else 8)
    c = Sz / 2
    frames = []
    for f in range(n):
        pieces = []
        for k in range(n):
            lag = (f - k) % n
            colr = C[4] if lag == 0 else C[3] if lag == 1 else C[2] if lag == 2 else C[1]
            a0 = 360 * k / n - 90
            if style == "dots":
                rr = Sz * (0.085 if lag == 0 else 0.07 if lag < 3 else 0.055) + 0.4
                t = math.radians(a0)
                p = vc.p_ellipse(c + Sz * 0.36 * math.cos(t), c + Sz * 0.36 * math.sin(t), rr, rr)
            elif style == "segments":
                h = 180 / n * 0.6
                p = vc.p_sector(c, c, Sz * 0.45 - 0.5, a0 - h, a0 + h, inner=Sz * 0.25 + 0.5)
            else:
                ri, ro, h = Sz * 0.2 + 0.5, Sz * 0.45 - 0.5, math.radians(180 / n * 0.42)
                t = math.radians(a0)
                pts = [(c + ri * math.cos(t + s * h * 0.5), c + ri * math.sin(t + s * h * 0.5)) for s in (-1, 1)]
                pts = [pts[0], (c + ro * math.cos(t - h * 1.2), c + ro * math.sin(t - h * 1.2)),
                       (c + ro * math.cos(t + h * 1.2), c + ro * math.sin(t + h * 1.2)), pts[1]]
                p = vc.p_rounded_polygon(pts, 0.8)
            pieces.append((p, colr))
        fr = [S(p, ol, stroke=ol, width=2.0) for p, _ in pieces]
        fr += [S(p, colr) for p, colr in pieces]
        frames.append(fr)
    return frames


# ---------------------------------------------------------------- spec

def _section(u, key, default):
    v = u.get(key, True)
    if v is False:
        return None
    if v is True or v is None:
        return dict(default)
    if isinstance(v, list):
        return dict(default, list=v)
    if isinstance(v, dict):
        return dict(default, **v)
    raise ValueError(f"uikit.{key}: true, false, a list or an object")


def _ramp(col, name, table):
    if name in table:
        return [tuple(col(k)) for k in table[name]]
    c = tuple(col(name))  # a palette key or #hex
    ink = tuple(col("ink"))
    return [mixc(c, ink, 0.6), mixc(c, ink, 0.3), c, mixc(c, (255, 250, 240, 255), 0.35),
            mixc(c, (255, 250, 240, 255), 0.75)]


def _palette(spec, H):
    return H.build_palette(spec.get("palette") or "forge")


def validate(spec, H):
    try:
        _validate(spec, H)
    except H.SpecError:
        raise
    except (ValueError, TypeError, KeyError) as e:
        raise H.SpecError(str(e))


def _validate(spec, H):
    for k in spec:
        if k not in SPEC_KEYS and not k.startswith("_"):
            raise ValueError(f"uikit spec: unknown top-level key '{k}' ({', '.join(SPEC_KEYS)})")
    sc = spec.get("scale", DEFAULT_SCALE)
    if not isinstance(sc, (int, float)) or isinstance(sc, bool) or not 1 <= sc <= 8:
        raise ValueError("scale: the raster size per design unit, 1..8 (4 draws a 32x12 button at 128x48 px)")
    es = spec.get("export_scales") or []
    if not isinstance(es, list) or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and 1 <= v <= 8
                                           for v in es):
        raise ValueError("export_scales: a list of extra sizes 1..8, e.g. [1, 2]")
    pal = _palette(spec, H)
    col = lambda c: H.color(pal, c)  # noqa: E731
    u = spec["uikit"]
    if not isinstance(u, dict):
        raise ValueError("uikit: give an object (an empty one builds the whole default kit)")
    for k in u:
        if k not in UIKIT_KEYS:
            raise ValueError(f"uikit: unknown key '{k}' ({', '.join(UIKIT_KEYS)})")
    for key, table in (("materials", MATERIALS), ("colors", COLORS)):
        for n in u.get(key, []):
            try:
                _ramp(col, n, table)
            except Exception:
                raise ValueError(f"uikit.{key}: '{n}' is not one of {', '.join(table)}, a palette key or #hex")
    try:
        col(u.get("outline", "ink"))
    except Exception:
        raise ValueError("uikit.outline: a palette key or #hex")
    for key in ("buttons", "round_buttons", "icon_buttons", "toggles", "checkboxes", "bars", "frames", "panels",
                "gems", "badges", "stars", "hearts", "leds", "spinners"):
        _section(u, key, {})
    b = _section(u, "buttons", {})
    if b:
        for s in b.get("sizes", []):
            if not (isinstance(s, list) and len(s) == 2 and 16 <= s[0] <= 160 and 8 <= s[1] <= 32):
                raise ValueError("uikit.buttons.sizes: [w, h] with w 16..160 and h 8..32")
        for st in b.get("states", []):
            if st not in STATES:
                raise ValueError(f"uikit.buttons.states: {', '.join(STATES)}")
    ib = _section(u, "icon_buttons", {})
    if ib:
        for g in ib.get("list", ib.get("icons", [])):
            if g not in GLYPHS:
                raise ValueError(f"uikit.icon_buttons: '{g}' is not one of {', '.join(GLYPHS)}")
        if not 10 <= ib.get("size", 14) <= 48:
            raise ValueError("uikit.icon_buttons.size: 10..48")
    br = _section(u, "bars", {})
    if br:
        if br.get("style", "slant") not in ("slant", "capsule"):
            raise ValueError("uikit.bars.style: slant or capsule")
        if not 24 <= br.get("length", 48) <= 160 or not 5 <= br.get("thickness", 7) <= 16:
            raise ValueError("uikit.bars: length 24..160, thickness 5..16")
        for lv in br.get("levels", []):
            if not (isinstance(lv, (int, float)) and 0 <= lv <= 100):
                raise ValueError("uikit.bars.levels: percentages 0..100")
        if not (isinstance(br.get("segments", 0), int) and 0 <= br.get("segments", 0) <= 32):
            raise ValueError("uikit.bars.segments: 0 (none) or a spacing 2..32")
    fr = _section(u, "frames", {})
    if fr:
        for s in fr.get("sizes", []):
            if not (isinstance(s, int) and 12 <= s <= 96):
                raise ValueError("uikit.frames.sizes: 12..96 units")
        for cn in fr.get("colors") or []:
            try:
                _ramp(col, cn, COLORS)
            except Exception:
                raise ValueError(f"uikit.frames.colors: '{cn}' is not one of {', '.join(COLORS)}, a key or #hex")
    sp = _section(u, "spinners", {})
    if sp:
        for s in sp.get("list", sp.get("styles", [])):
            if s not in SPINNERS:
                raise ValueError(f"uikit.spinners: '{s}' is not one of {', '.join(SPINNERS)}")
        if not 12 <= sp.get("size", 24) <= 96:
            raise ValueError("uikit.spinners.size: 12..96")
    bd = _section(u, "badges", {})
    if bd:
        for s in bd.get("list", bd.get("kinds", [])):
            if s not in BADGES:
                raise ValueError(f"uikit.badges: '{s}' is not one of {', '.join(BADGES)}")
    gm = _section(u, "gems", {})
    if gm:
        for a in gm.get("arrows", []):
            if a != "none" and a not in ("up", "down", "left", "right"):
                raise ValueError("uikit.gems.arrows: none, up, down, left, right")
    rr = u.get("reference_resolution", [480, 270])
    if not (isinstance(rr, list) and len(rr) == 2 and all(isinstance(v, int) and v > 0 for v in rr)):
        raise ValueError("uikit.reference_resolution: [w, h] at 1x, e.g. [480, 270]")


class Kit:
    def __init__(self):
        self.pieces = []  # (name, nodes, w, h, group, extra)

    def add(self, name, nodes, w, h, group, **extra):
        self.pieces.append((name, nodes, w, h, group, extra))


def build_kit(spec, col):
    u = spec["uikit"]
    ol = tuple(col(u.get("outline", "ink")))
    mats = u.get("materials") or ["steel", "dark", "bronze"]
    cols = u.get("colors") or ["red", "yellow", "blue", "green"]
    M = {m: _ramp(col, m, MATERIALS) for m in mats}
    C = {c: _ramp(col, c, COLORS) for c in cols}
    dis = [tuple(col(k)) for k in DISABLED]
    light = tuple(col("n3"))
    trk = [tuple(col(k)) for k in TRACK]
    K = Kit()
    sheets = []  # (sheet name, {anim: [nodes]}, anims, w, h)

    b = _section(u, "buttons", {"sizes": [[32, 12], [48, 16], [64, 20]], "states": list(STATES)})
    if b:
        for mname, R in M.items():
            for (w, h) in b["sizes"]:
                for st in b["states"]:
                    r = (h - 2) // 2
                    K.add(f"button_{mname}_{w}x{h}_{st}", pill_button(w, h, R, ol, st, dis), w, h, "buttons",
                          border=[r + 1, 4, r + 1, 3], material=mname, state=st)
    ib = _section(u, "icon_buttons", {"list": ["left", "right", "up", "down", "plus", "minus", "close", "check"],
                                      "size": 14})
    if ib:
        icons = ib.get("list", ib.get("icons"))
        s = ib["size"]
        for mname, R in M.items():
            lc = light if mname in ("dark", "wood") else ol
            for g in icons:
                for st in ("normal", "pressed"):
                    K.add(f"icon_{mname}_{g}_{st}", square_button(s, R, ol, st, dis, g, lc), s, s, "icon_buttons",
                          material=mname, icon=g, state=st)
    rb = _section(u, "round_buttons", {"size": 14})
    if rb:
        base = _ramp(col, "dark", MATERIALS)
        s = rb["size"]
        for cname, R in C.items():
            for st in ("normal", "pressed"):
                K.add(f"round_{cname}_{st}", round_button(s, R, base, ol, st == "pressed"), s, s + 2, "round_buttons",
                      color=cname, state=st)
    tg = _section(u, "toggles", {"size": [24, 12], "color": None})
    if tg:
        W, H = tg["size"]
        on_c = C.get(tg.get("color")) or (_ramp(col, tg["color"], COLORS) if tg.get("color") else
                                          C.get("green") or C[cols[0]])
        for mname, R in M.items():
            K.add(f"toggle_{mname}_off", toggle(W, H, R, on_c, ol, 0, trk), W, H, "toggles", material=mname,
                  state="off")
            K.add(f"toggle_{mname}_on", toggle(W, H, R, on_c, ol, 1, trk), W, H, "toggles", material=mname,
                  state="on")
            n = 6
            ease = [vc.ease("out", (i + 1) / n) for i in range(n)]
            on = [toggle(W, H, R, on_c, ol, e, trk) for e in ease]
            off = [toggle(W, H, R, on_c, ol, 1 - e, trk) for e in ease]
            sheets.append((f"toggle_{mname}", {"turn_on": on, "turn_off": off},
                           {"turn_on": {"frames": n, "fps": 30, "loop": False},
                            "turn_off": {"frames": n, "fps": 30, "loop": False}}, W, H))
    cb = _section(u, "checkboxes", {"size": 10})
    if cb:
        cc = C.get("green") or next(iter(C.values()))
        s = cb["size"]
        for on in (False, True):
            st = "on" if on else "off"
            K.add(f"checkbox_{st}", checkbox(s, trk, cc, ol, on), s, s, "checkboxes", state=st)
            K.add(f"radio_{st}", checkbox(s, trk, cc, ol, on, radio=True), s, s, "checkboxes", state=st)
    br = _section(u, "bars", {"length": 48, "thickness": 7, "style": "slant", "levels": [100, 75, 50, 25, 0],
                              "segments": 0, "vertical": True, "material": None})
    if br:
        L, T, sty = br["length"], br["thickness"], br["style"]
        frame_m = M.get(br.get("material")) or (_ramp(col, br["material"], MATERIALS) if br.get("material")
                                                else M[mats[0]])
        for vertical in ((False, True) if br["vertical"] else (False,)):
            tag = "v" if vertical else "h"
            Lv = L if not vertical else max(24, L * 2 // 3)
            sty_v = "capsule" if vertical else sty
            W, H = (T, Lv) if vertical else (Lv, T)
            fnodes = bar_frame(Lv, T, frame_m, ol, sty_v, vertical, trk)
            end = T if not vertical else 3
            lbrt = [3, end, 3, end] if vertical else [end, 3, end, 3]
            K.add(f"bar_{tag}_frame", fnodes, W, H, "bars", border=lbrt, role="frame")
            for cname, R in C.items():
                K.add(f"bar_{tag}_{cname}_fill", bar_fill(Lv, T, R, sty_v, vertical, 1.0, br["segments"]), W, H,
                      "bars", border=lbrt, role="fill", color=cname)
                for lv in br["levels"]:
                    K.add(f"bar_{tag}_{cname}_{int(lv)}",
                          fnodes + bar_fill(Lv, T, R, sty_v, vertical, lv / 100, br["segments"]), W, H,
                          "bars_levels_" + tag, color=cname, level=lv)
    fr = _section(u, "frames", {"sizes": [16, 24, 32], "colors": None, "corners": True})
    if fr:
        fcols = fr.get("colors") or cols
        for cname in fcols:
            R = C.get(cname) or _ramp(col, cname, COLORS)
            for s in fr["sizes"]:
                K.add(f"frame_{cname}_{s}", glow_frame(s, R, fr["corners"]), s, s, "frames", border=[5, 5, 5, 5],
                      color=cname)
            s = fr["sizes"][0]
            n = 10
            pulse = [glow_frame(s, R, fr["corners"], pulse=0.75 + 0.5 * (0.5 - 0.5 * math.cos(2 * math.pi * i / n)))
                     for i in range(n)]
            sheets.append((f"frame_{cname}_{s}", {"pulse": pulse}, {"pulse": {"frames": n, "fps": 10, "loop": True}},
                           s, s))
    pn = _section(u, "panels", {"size": 32})
    if pn:
        s = pn["size"]
        for mname, R in M.items():
            K.add(f"panel_{mname}", panel(s, R, ol, False, trk), s, s, "panels", border=[6, 7, 6, 6], material=mname)
            K.add(f"panel_{mname}_screen", panel(s, R, ol, True, trk), s, s, "panels", border=[8, 10, 8, 8],
                  material=mname)
    gm = _section(u, "gems", {"size": 13, "arrows": ["none", "up"], "orbs": True})
    if gm:
        s = gm["size"]
        for cname, R in C.items():
            for a in gm["arrows"]:
                nm = f"gem_{cname}" + ("" if a == "none" else f"_{a}")
                K.add(nm, gem(s, R, ol, a), s, s, "gems", color=cname)
            if gm["orbs"]:
                K.add(f"orb_{cname}", orb(s - 3, R, ol), s - 3, s - 3, "gems", color=cname)
    bd = _section(u, "badges", {"list": list(BADGES)})
    if bd:
        kinds = bd.get("list", bd.get("kinds"))
        for cname, R in C.items():
            for k in kinds:
                if k == "shield":
                    nodes, w, h = shield(20, 22, R, ol, False), 20, 22
                elif k == "crest":
                    nodes, w, h = shield(20, 22, R, ol, True), 20, 22
                elif k == "wings":
                    nodes, w, h = wings(34, 11, R, ol), 34, 11
                else:
                    nodes, w, h = crest_wings(40, 18, R, ol), 40, 18
                K.add(f"badge_{k}_{cname}", nodes, w, h, "badges", color=cname)
    stc = [tuple(col(k)) for k in COLORS["yellow"]]
    empty = [tuple(col(k)) for k in ("ink", "s0", "s1", "s2", "s3")]
    st = _section(u, "stars", {"size": 13})
    if st:
        s = st["size"]
        for f, nm in ((1, "full"), (0.5, "half"), (0, "empty")):
            K.add(f"star_{nm}", star(s, stc, empty, ol, f), s, s, "icons", fill=f)
    ht = _section(u, "hearts", {"size": 11})
    if ht:
        s = ht["size"]
        hc = [tuple(col(k)) for k in COLORS["red"]]
        for f, nm in ((1, "full"), (0.5, "half"), (0, "empty")):
            K.add(f"heart_{nm}", heart(s, hc, empty, ol, f), s, s, "icons", fill=f)
    ld = _section(u, "leds", {"size": [7, 4]})
    if ld:
        w, h = ld["size"]
        for cname, R in C.items():
            for on in (True, False):
                K.add(f"led_{cname}_{'on' if on else 'off'}", led(w, h, R, ol, on), w, h, "icons", color=cname)
    sp = _section(u, "spinners", {"list": list(SPINNERS), "size": 24, "colors": ["white"]})
    if sp:
        s = sp["size"]
        for style in sp.get("list", sp.get("styles")):
            for cname in sp["colors"]:
                R = C.get(cname) or _ramp(col, cname, COLORS)
                frs = spinner_frames(style, s, R, ol)
                K.add(f"spinner_{style}_{cname}", frs[0], s, s, "spinners", style=style, color=cname)
                sheets.append((f"spinner_{style}_{cname}", {"spin": frs},
                               {"spin": {"frames": len(frs), "fps": 12, "loop": True}}, s, s))
    return K, sheets


def pack(pieces, width, pad=2):
    pos, x, y, shelf, last = {}, pad, pad, 0, None
    for name, _, w, h, group, _ in pieces:
        if (x + w + pad > width and x > pad) or (group != last and x > pad):
            x, y, shelf = pad, y + shelf + pad, 0
        pos[name] = (x, y)
        x += w + pad
        shelf = max(shelf, h)
        last = group
    return pos, y + shelf + pad


def clipped_bbox(nodes):
    """Bounding box of what is drawn, honouring clip groups (a clip limits its children)."""
    box = None
    for n in nodes:
        if isinstance(n, vc.Group):
            b = clipped_bbox(n.children)
            if b is not None and n.clip:
                cb = vc.nodes_bbox([vc.Shape(p, fill=(0, 0, 0, 255)) for p in n.clip])
                if cb is not None:
                    b = (max(b[0], cb[0]), max(b[1], cb[1]), min(b[2], cb[2]), min(b[3], cb[3]))
                    if b[0] >= b[2] or b[1] >= b[3]:
                        b = None
        else:
            b = vc.nodes_bbox([n])
        if b is not None:
            box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
    return box


def lint_uikit(K):
    warns = []
    for nm, nodes, w, h, _, extra in K.pieces:
        bb = clipped_bbox(nodes)
        if bb is None:
            if extra.get("role") != "fill" and extra.get("level") != 0:
                warns.append(f"{nm}: nothing drawn")
            continue
        if bb[0] < -0.35 or bb[1] < -0.35 or bb[2] > w + 0.35 or bb[3] > h + 0.35:
            warns.append(f"{nm}: art leaves its {w}x{h} box")
        if extra.get("border"):
            L, B, R, T = extra["border"]
            if L + R >= w or T + B >= h:
                warns.append(f"{nm}: 9-slice borders leave no middle to stretch")
    return warns


def _write_atlas(name, K, pos, width, height, k, out_dir, rr, H, pieces_dir=None):
    atlas = Image.new("RGBA", (int(round(width * k)), int(round(height * k))), (0, 0, 0, 0))
    sprites = []
    rasters = {}
    for nm, nodes, w, h, group, extra in K.pieces:
        x, y = pos[nm]
        img = vc.rasterize(nodes, w, h, int(round(w * k)), int(round(h * k)))
        rasters[nm] = img
        atlas.alpha_composite(img, (int(round(x * k)), int(round(y * k))))
        sp = dict({"name": f"{name}_{nm}", "x": int(round(x * k)), "y": int(round(y * k)), "w": img.width,
                   "h": img.height, "pivot": [0.5, 0.5], "group": group},
                  **{kk: v for kk, v in extra.items() if kk != "border"})
        if extra.get("border"):
            L, B, R, T = [int(round(v * k)) for v in extra["border"]]
            sp["border"] = [L, B, R, T]
            sp["nine_slice"] = [L, T, R, B]
        sprites.append(sp)
        if pieces_dir:
            img.save(os.path.join(pieces_dir, f"{name}_{nm}.png"))
    os.makedirs(out_dir, exist_ok=True)
    png = os.path.join(out_dir, f"{name}_atlas.png")
    atlas.save(png, optimize=True)
    with open(os.path.join(out_dir, f"{name}_atlas.json"), "w", encoding="utf-8") as f:
        json.dump({"sprites": sprites, "meta": {
            "app": "VectorForge", "version": H.VERSION, "kind": "ui_kit", "image": f"{name}_atlas.png",
            "size": {"w": atlas.width, "h": atlas.height}, "scale": k, "unity": {"ppu": 100},
            "vector": f"{name}_atlas.svg",
            "ui": {"reference_resolution": [int(round(rr[0] * k)), int(round(rr[1] * k))], "grid": 4 * k}}},
            f, indent=2)
    return png, atlas, rasters


def render_uikit(spec, out_dir, zoom, H):
    validate(spec, H)
    u = spec["uikit"]
    name = spec["name"]
    pal = _palette(spec, H)
    col = lambda c: H.color(pal, c)  # noqa: E731
    k = spec.get("scale", DEFAULT_SCALE)
    extra_scales = [s for s in (spec.get("export_scales") or []) if s != k]
    K, sheets = build_kit(spec, col)
    width = int(u.get("columns", 256))
    width = max(width, max(w for _, _, w, _, _, _ in K.pieces) + 4)
    pos, height = pack(K.pieces, width)
    rr = u.get("reference_resolution", [480, 270])
    os.makedirs(out_dir, exist_ok=True)
    pdir = os.path.join(out_dir, "pieces")
    sdir = os.path.join(out_dir, "svg")
    os.makedirs(pdir, exist_ok=True)
    os.makedirs(sdir, exist_ok=True)
    png, atlas, rasters = _write_atlas(name, K, pos, width, height, k, out_dir, rr, H, pdir)
    out = {"name": name, "out_dir": out_dir, "sheet": png, "atlas": png, "pieces": len(K.pieces), "sheets": [],
           "svgs": [], "gifs": [], "exports": [], "scale": k}
    # vectors: the atlas, one SVG per piece
    atlas_nodes = []
    for nm, nodes, w, h, _, _ in K.pieces:
        x, y = pos[nm]
        atlas_nodes += vc.transform_nodes(nodes, vc.translate(x, y))
        with open(os.path.join(sdir, f"{name}_{nm}.svg"), "w", encoding="utf-8") as f:
            f.write(vc.to_svg(nodes, w, h, w * k, h * k, title=f"{name} {nm}"))
    p = os.path.join(out_dir, f"{name}_atlas.svg")
    with open(p, "w", encoding="utf-8") as f:
        f.write(vc.to_svg(atlas_nodes, width, height, width * k, height * k, title=f"{name} UI kit"))
    out["svg"] = p
    out["svgs"].append(p)
    for s in extra_scales:
        d = os.path.join(out_dir, f"x{s:g}")
        out["exports"].append(_write_atlas(name, K, pos, width, height, s, d, rr, H)[0])
    # animated sheets: toggles, frame pulses, spinners
    gdir = os.path.join(out_dir, "gifs")
    sheet_rasters = []
    for sname, by_anim, anims, W, Hh in sheets:
        PW, PH = int(round(W * k)), int(round(Hh * k))
        raster = {an: [vc.rasterize(fr, W, Hh, PW, PH) for fr in frs] for an, frs in by_anim.items()}
        sheet_rasters.append(raster)
        sp, _ = H.write_sheet(f"{name}_{sname}", raster, anims, out_dir, PW, PH,
                              {"ui": {"reference_resolution": [int(rr[0] * k), int(rr[1] * k)], "grid": 4 * k},
                               "unity": {"ppu": 100, "pivot": [0.5, 0.5]}, "scale": k})
        out["sheets"].append(sp)
        out["svgs"] += H.write_vectors(f"{name}_{sname}", by_anim, anims, out_dir, W, Hh, PW, PH, write_frames=False)
        os.makedirs(gdir, exist_ok=True)
        out["gifs"] += H.write_gifs(f"{name}_{sname}", raster, anims, gdir)
    out["preview"] = uikit_preview(name, K, rasters, sheet_rasters, atlas, out_dir, k)
    out["lint"] = lint_uikit(K)
    return out


def uikit_preview(name, K, rasters, sheet_rasters, atlas, out_dir, k):
    by = {nm: (rasters[nm], extra) for nm, _, _, _, _, extra in K.pieces}

    def first(pred):
        return next((nm for nm in by if pred(nm) and by[nm][1].get("border")), None)

    def stretch(nm, gw, gh):
        img, extra = by[nm]
        L, B, R, T = [int(round(v * k)) for v in extra["border"]]
        return VF.nine_slice_stretch(img, (L, T, R, B), img.width + int(gw * k), img.height + int(gh * k))

    tiles = []
    for nm, grow in ((first(lambda n: n.startswith("button_") and n.endswith("_normal")), (48, 0)),
                     (first(lambda n: n.startswith("button_") and n.endswith("_pressed")), (48, 0)),
                     (first(lambda n: n.startswith("panel_") and n.endswith("_screen")), (40, 16)),
                     (first(lambda n: n.startswith("frame_")), (40, 16))):
        if nm:
            tiles.append(stretch(nm, *grow))
    for tag, grow in (("h", (40, 0)), ("v", (0, 24))):
        fills = [nm for nm in by if nm.startswith(f"bar_{tag}_") and nm.endswith("_fill")]
        if f"bar_{tag}_frame" in by and fills:
            big = stretch(f"bar_{tag}_frame", *grow)
            big.alpha_composite(stretch(fills[0], *grow))
            tiles.append(big)
    anim = [fr for raster in sheet_rasters for frs in raster.values() for fr in frs[:12]]
    pad = int(4 * k)
    row1_h = max([t.height for t in tiles] or [0])
    rows, row, rw = [], [], pad
    lim = max(atlas.width, 1200)
    for f in anim:
        if rw + f.width + pad > lim and row:
            rows.append(row)
            row, rw = [], pad
        row.append(f)
        rw += f.width + pad
    if row:
        rows.append(row)
    W = max(atlas.width, sum(t.width + pad for t in tiles) + pad, lim) + 2 * pad
    Hh = atlas.height + row1_h + sum(max(f.height for f in r) + pad for r in rows) + 4 * pad
    canvas = vc.checkerboard(W, Hh, cell=max(8, int(4 * k)))
    canvas.alpha_composite(atlas, (pad, pad))
    x, y = pad, atlas.height + 2 * pad
    for t in tiles:
        canvas.alpha_composite(t, (x, y))
        x += t.width + pad
    y += row1_h + pad
    for r in rows:
        x = pad
        for f in r:
            canvas.alpha_composite(f, (x, y))
            x += f.width + pad
        y += max(f.height for f in r) + pad
    p = os.path.join(out_dir, f"{name}_preview.png")
    canvas.save(p, optimize=True)
    return p


def register(vf):
    global VF
    VF = vf
    vf.register_block("uikit", lambda spec: validate(spec, vf.HELPERS), render_uikit)
