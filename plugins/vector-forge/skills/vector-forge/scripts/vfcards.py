"""VectorForge card-battle kit: the `"cards"` spec block, drawn in vectors.

Everything a Clash Royale style hand of cards needs, on the same material system as the UI kit: card
frames per rarity (common, rare, epic, legendary) with a portrait window, a name banner and an
elixir-cost drop, a card back, selected / disabled / cooldown states, a segmented elixir bar with
pre-filled levels and a segment-fill clip, and the small effects around a hand: a tap ripple, a deploy
puff for the arena, a legendary shimmer loop and a pulsing selection glow.

Every piece is vector shapes in design units (the same sizes as SpriteForge's pixels). The kit is exported
as one SVG and one PNG per piece, a named-sprite atlas (PNG + JSON + SVG, kind "card_kit") at the main
`scale` and at each of `export_scales`, animated sheets and SVGs for the clips, and a preview. Portraits
can be PNG pictures: they are traced into vector shapes. This is the vector counterpart of SpriteForge's
card kit: the same spec keys, pieces and sprite names.
"""
from __future__ import annotations

import json
import math
import os
import re

from PIL import Image

import vfcore as vc
import vffont
import vfui
from vfui import S, bbox, bevel, dome, inset, mixc, moved, rim

VF = None

RARITIES = ("common", "rare", "epic", "legendary")
RARITY_RAMPS = {  # dark -> light, keys of the forge palette
    "common": ["m0", "m1", "m2", "m3", "m4"],
    "rare": ["w1", "o0", "o1", "o2", "wh"],
    "epic": ["p0", "p1", "p2", "p3", "wh"],
    "legendary": ["p0", "p1", "p2", "p3", "wh"],
}
LEGENDARY_BANDS = (["a0", "a1", "a2", "a3", "wh"], ["p0", "p1", "p2", "p3", "wh"], ["o0", "o1", "o2", "n3", "wh"])
CARD_KEYS = ("size", "rarities", "cards", "elixir", "vfx", "back", "states", "outline", "elixir_color",
             "reference_resolution", "columns", "preview_zoom", "portrait_bg")
SPEC_KEYS = ("name", "cards", "palette", "scale", "export_scales", "zoom", "description", "role", "unity", "style",
             "target")
DEFAULT_CARDS = [{"name": "Knight", "cost": 3, "rarity": "common"}, {"name": "Archers", "cost": 3, "rarity": "rare"},
                 {"name": "Witch", "cost": 5, "rarity": "epic"}, {"name": "Dragon", "cost": 4, "rarity": "legendary"}]
DEFAULT_SCALE = 4
NAME_SIZE = 3.6   # cap height of the card name, design units
BANNER_H = 9


def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", str(s).lower()).strip("_") or "card"


def card_name(name):
    return str(name).upper()


def _cfg(spec):
    c = spec["cards"]
    return {} if c is True else c


def _palette(spec, H):
    return H.build_palette(spec.get("palette") or "forge")


# ---------------------------------------------------------------- validation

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
            raise ValueError(f"cards spec: unknown top-level key '{k}' ({', '.join(SPEC_KEYS)})")
    sc = spec.get("scale", DEFAULT_SCALE)
    if not isinstance(sc, (int, float)) or isinstance(sc, bool) or not 1 <= sc <= 8:
        raise ValueError("scale: the raster size per design unit, 1..8 (4 draws a 40x52 card at 160x208 px)")
    es = spec.get("export_scales") or []
    if not isinstance(es, list) or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and 1 <= v <= 8
                                           for v in es):
        raise ValueError("export_scales: a list of extra sizes 1..8, e.g. [2]")
    pal = _palette(spec, H)
    col = lambda c: H.color(pal, c)  # noqa: E731
    c = _cfg(spec)
    if not isinstance(c, dict):
        raise ValueError("cards: give an object (an empty one builds the default kit)")
    for k in c:
        if k not in CARD_KEYS:
            raise ValueError(f"cards: unknown key '{k}' ({', '.join(CARD_KEYS)})")
    size = c.get("size", [40, 52])
    if not (isinstance(size, list) and len(size) == 2):
        raise ValueError("cards.size: [w, h] in design units")
    W, Hh = size
    if not (isinstance(W, int) and isinstance(Hh, int) and 32 <= W <= 96 and 40 <= Hh <= 128 and Hh > W):
        raise ValueError("cards.size: [w, h] with w 32..96, h 40..128 and taller than wide")
    for r in c.get("rarities", list(RARITIES)):
        if r not in RARITIES:
            raise ValueError(f"cards.rarities: '{r}' is not one of {', '.join(RARITIES)}")
    cards = c.get("cards", DEFAULT_CARDS)
    if not isinstance(cards, list):
        raise ValueError("cards.cards: a list of {\"name\", \"cost\", \"rarity\", \"portrait\"}")
    for i, cd in enumerate(cards):
        if not isinstance(cd, dict) or not cd.get("name"):
            raise ValueError(f"cards.cards[{i}]: an object with at least a 'name'")
        cost = cd.get("cost", 3)
        if not (isinstance(cost, int) and not isinstance(cost, bool) and 0 <= cost <= 10):
            raise ValueError(f"cards.cards[{i}].cost: a whole number 0..10")
        if cd.get("rarity", "common") not in RARITIES:
            raise ValueError(f"cards.cards[{i}].rarity: one of {', '.join(RARITIES)}")
        if cd.get("portrait") is not None and not isinstance(cd["portrait"], str):
            raise ValueError(f"cards.cards[{i}].portrait: a PNG path relative to the spec")
    el = c.get("elixir", {})
    if el not in (True, False) and not isinstance(el, dict):
        raise ValueError("cards.elixir: true, false or an object")
    if isinstance(el, dict):
        seg = el.get("segments", 10)
        sw = el.get("segment_width", 10)
        if not (isinstance(seg, int) and 1 <= seg <= 20) or not (isinstance(sw, int) and 4 <= sw <= 24):
            raise ValueError("cards.elixir: segments 1..20, segment_width 4..24")
    for key in ("elixir_color", "outline", "portrait_bg"):
        if key in c:
            try:
                col(c[key])
            except Exception:
                raise ValueError(f"cards.{key}: '{c[key]}' is not a palette key or #hex")
    rr = c.get("reference_resolution", [270, 480])
    if not (isinstance(rr, list) and len(rr) == 2 and all(isinstance(v, int) and v > 0 for v in rr)):
        raise ValueError("cards.reference_resolution: [w, h] at 1x, e.g. [270, 480] for a portrait phone")


# ---------------------------------------------------------------- geometry

def ramp(col, keys):
    return [tuple(col(k)) for k in keys]


def card_geom(W, H):
    return lambda d: vc.p_roundrect(d, d, W - d, H - d, max(0.0, 3.5 - d))


def layout(W, H):
    """Window and banner boxes [x0, y0, x1, y1] (design units) inside a W x H card."""
    win = (3.0, 3.0, W - 3.0, H - BANNER_H - 3.0)
    ban = (2.0, H - BANNER_H - 3.0, W - 2.0, H - 3.0)
    return win, ban


def border_path(W, H):
    """The frame without its window: where the rarity colour shows."""
    (wx0, wy0, wx1, wy1), _ = layout(W, H)
    return card_geom(W, H)(0) + vc.reverse_path(vc.p_roundrect(wx0, wy0, wx1, wy1, 1.5))


def drop_geom(S, top=0.0):
    """Elixir drop: a circle with a point on top, in an S x (S + 2) box."""
    def g(d):
        r = S / 2 - d
        cx, cy = S / 2, S + 2 - S / 2
        tip = (cx, top + d * 1.7)
        a = math.radians(36)
        pts = [tip]
        n = 24
        for i in range(n + 1):  # from the right shoulder round the bottom to the left shoulder
            t = -math.pi / 2 + a + (2 * math.pi - 2 * a) * i / n
            pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        return vc.p_smooth(pts, closed=True, tension=0.25) if r > 0.5 else vc.p_ellipse(cx, cy, 0.5)
    return g


# ---------------------------------------------------------------- pieces

def frame(W, H, rarity, col, ol, wbg):
    """Card frame: a bevelled plate in the rarity's ramp and a sunken portrait window."""
    R = ramp(col, RARITY_RAMPS[rarity])
    g = card_geom(W, H)
    out = bevel(g, R, ol, lip=2)
    if rarity == "legendary":  # iridescent: three ramps in diagonal bands over the border
        mids = [tuple(col(b[2])) for b in LEGENDARY_BANDS]
        stops = []
        n = 6
        for i in range(n + 1):
            stops.append((i / n, mids[i % 3]))
        sheen = vc.Linear(0, 0, W, H, stops)
        out.append(vc.Group([S(g(1), sheen, opacity=0.62)], clip=[border_path(W, H)]))
        out.append(vc.Group([rim(g(1), tuple(col("wh")))], clip=[vc.p_rect(-1, -1, W + 1, H / 2)], opacity=0.6))
    (wx0, wy0, wx1, wy1), _ = layout(W, H)
    wg = lambda d: vc.p_roundrect(wx0 + d - 1, wy0 + d - 1, wx1 - d + 1, wy1 - d + 1, max(0.0, 2.0 - d))  # noqa: E731
    out += inset(wg, wbg, ol)
    inner = wg(1)
    out.append(vc.Group([S(inner, vc.Linear(0, wy0, 0, wy0 + 6, [(0, alpha(wbg[3], 120)), (1, alpha(wbg[3], 0))]))],
                        clip=[inner]))
    return out, R


def alpha(c, a):
    return (c[0], c[1], c[2], int(a))


def banner(W, H, R, ol):
    _, (bx0, by0, bx1, by1) = layout(W, H)
    g = lambda d: vc.p_roundrect(bx0 + d, by0 + d, bx1 - d, by1 - d, max(0.0, 2.2 - d))  # noqa: E731
    return bevel(g, [R[0], R[0], R[1], R[2], R[3]], ol, lip=1, gloss=False)


def name_nodes(name, W, H, light, dark):
    """The card's name centred in the banner; shrinks to fit and reports whether it fits."""
    _, (bx0, by0, bx1, by1) = layout(W, H)
    nm = card_name(name)
    room = bx1 - bx0 - 3
    size = NAME_SIZE
    _, w = vffont.text_layout(nm, size, 1.0)
    if w > room:
        size = max(2.6, size * room / w)
        _, w = vffont.text_layout(nm, size, 1.0)
    nodes, _ = vffont.text_nodes(nm, center=((bx0 + bx1) / 2, (by0 + by1) / 2), size=size, fill=light,
                                 weight=size * 0.22, shadow=dark, shadow_offset=(0.0, 0.7))
    return nodes, w <= bx1 - bx0 - 1


def drop(S_, E, ol, cost=None, num=None):
    out = dome(drop_geom(S_), E, ol)
    if cost is not None:
        size = S_ * 0.52
        nodes, _ = vffont.text_nodes(str(cost), center=(S_ / 2, S_ / 2 + 2.4), size=size, fill=num,
                                     weight=size * 0.28, outline=ol, outline_width=0.7)
        out += nodes
    return out


def portrait_placeholder(W, H, R, ol):
    """A hooded figure in the window, tinted by rarity, for sample cards without a portrait."""
    (wx0, wy0, wx1, wy1), _ = layout(W, H)
    ww, wh = wx1 - wx0, wy1 - wy0
    cx = (wx0 + wx1) / 2
    body = lambda d: vc.p_ellipse(cx, wy1 + wh * 0.15, ww * 0.38 - d, wh * 0.45 - d)  # noqa: E731
    head = lambda d: vc.p_ellipse(cx, wy0 + wh * 0.42, ww * 0.2 - d, wh * 0.22 - d)  # noqa: E731
    clip = [vc.p_roundrect(wx0, wy0, wx1, wy1, 1)]
    return [vc.Group(dome(body, R, ol, spec=False) + dome(head, R, ol), clip=clip)]


def portrait_nodes(path, W, H):
    """A PNG portrait traced into vector shapes, fitted to the bottom of the window."""
    import vftrace
    (wx0, wy0, wx1, wy1), _ = layout(W, H)
    with Image.open(path) as src:
        im = src.convert("RGBA")
    bb = im.getbbox()
    if bb:
        im = im.crop(bb)
    ww, wh = wx1 - wx0 - 1, wy1 - wy0 - 1
    k = min(ww / im.width, wh / im.height)
    nw, nh = im.width * k, im.height * k
    x0 = wx0 + 0.5 + (ww - nw) / 2
    y0 = wy0 + 0.5 + wh - nh
    nodes = vftrace.trace_image(im, 10, [x0, y0, x0 + nw, y0 + nh], 0.5, 1.0)[0]
    return [vc.Group(nodes, clip=[vc.p_roundrect(wx0, wy0, wx1, wy1, 1)])]


def card_back(W, H, col, ol):
    D = ramp(col, ["b0", "b0", "b1", "b2", "b3"])
    out = bevel(card_geom(W, H), D, ol, lip=2)
    wg = lambda d: vc.p_roundrect(3 + d - 1, 3 + d - 1, W - 3 - d + 1, H - 3 - d + 1, max(0.0, 2.5 - d))  # noqa: E731
    out += inset(wg, ramp(col, ["ink", "b0", "b1", "b1", "b2"]), ol)
    inner = wg(1)
    weave = [S(vc.p_capsule(x, 0, x + H, H, 0.35), D[1]) for x in range(-int(H), int(W) + 6, 4)]
    weave += [S(vc.p_capsule(x, H, x + H, 0, 0.25), alpha(D[2], 150)) for x in range(-int(H), int(W) + 6, 8)]
    out.append(vc.Group(weave, clip=[inner]))
    G = ramp(col, ["o0", "o0", "o1", "o2", "n3"])
    Sz = min(W, H) / 2
    out += vc.transform_nodes(vfui.gem(Sz, G, ol), vc.translate(W / 2 - Sz / 2, H / 2 - Sz / 2))
    return out


def selected_ring(W, H, col, t=1.0, pad=3):
    """Glow around the card: a bright inner ring and fainter outer ones; t (0..1) scales the glow."""
    Y = ramp(col, ["o0", "o1", "o2", "n3", "wh"])
    p = vc.p_roundrect(pad, pad, W + pad, H + pad, 3.5)
    out = [S(p, None, stroke=alpha(Y[1], 70 + 90 * t), width=5.2 * (0.6 + 0.4 * t)),
           S(p, None, stroke=alpha(Y[2], 160 + 80 * t), width=3.0),
           S(p, None, stroke=Y[4] if t > 0.66 else Y[3], width=1.3)]
    hole = vc.p_roundrect(pad + 0.4, pad + 0.4, W + pad - 0.4, H + pad - 0.4, 3.1)
    full = vc.p_rect(0, 0, W + 2 * pad, H + 2 * pad)
    return [vc.Group(out, clip=[full + vc.reverse_path(hole)])]


def dim_overlay(W, H, a=150):
    return [S(card_geom(W, H)(0), alpha(vfui_ink(), a))]


_INK = [(26, 28, 44, 255)]


def vfui_ink():
    return _INK[0]


def cooldown_overlay(W, H, t, a=170):
    """Dark clock sweep over the card: t=0 fully covered, t=1 clear, revealed clockwise from 12 o'clock."""
    if t >= 1:
        return []
    cx, cy = W / 2, H / 2
    R = math.hypot(W, H)
    g = card_geom(W, H)(0)
    a0 = -90 + 360 * t
    sec = vc.p_sector(cx, cy, R, a0, 270) if t > 0 else vc.p_rect(-1, -1, W + 1, H + 1)
    out = [vc.Group([S(sec, alpha(vfui_ink(), a))], clip=[g])]
    if 0 < t < 1:
        ang = math.radians(a0)
        out.append(vc.Group([S(vc.p_capsule(cx, cy, cx + R * math.cos(ang), cy + R * math.sin(ang), 0.7),
                               (244, 239, 228, 150))], clip=[g]))
    return out


def grey(c):
    if not isinstance(c, tuple):
        return c
    v = int((c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11) * 0.7)
    return (v, v, min(255, int(v * 1.05)), c[3])


def desaturate(nodes):
    return [n.recolored(grey) for n in nodes]


def elixir_parts(seg, sw, E, col, ol):
    """Bar frame, one segment fill, the x of every slot, and the bar's size (design units)."""
    T = 10.0
    L = seg * sw + 4.0
    g = lambda d: vc.p_roundrect(d, d, L - d, T - d, max(0.0, 3.2 - d))  # noqa: E731
    bar = inset(g, ramp(col, ["ink", "ink", "s0", "s1", "s1"]), ol)
    slots = [2.0 + i * sw for i in range(seg)]
    dv = tuple(col("s0"))
    bar += [S(vc.p_rect(x - 0.6, 2.2, x + 0.1, T - 2.2), dv) for x in slots[1:]]
    fw, fh = sw - 1.0, T - 4.0
    fill = [S(vc.p_roundrect(0, 0, fw, fh, 0.8), vc.Linear(0, 0, 0, fh, [(0, E[3]), (0.35, E[2]), (1, E[1])])),
            S(vc.p_capsule(1.0, 1.0, max(1.2, fw / 2), 1.0, 0.8), E[4])]
    return bar, fill, slots, (L, T), (fw, fh)


def elixir_bar(bar, fill, slots, n):
    out = list(bar)
    for x in slots[:n]:
        out += vc.transform_nodes(fill, vc.translate(x, 2.0))
    return out


def segment_fill_frames(fill, size, E, n=6):
    """One segment filling from the bottom, ending with a bright flash."""
    fw, fh = size
    frames = []
    for i in range(n):
        lvl = fh * (i + 1) / (n - 1) if i < n - 1 else fh
        lvl = min(fh, lvl)
        fr = [vc.Group(fill, clip=[vc.p_rect(-1, fh - lvl, fw + 1, fh + 1)])]
        if 0 < lvl < fh:
            fr.append(S(vc.p_rect(0, fh - lvl - 0.35, fw, fh - lvl + 0.35), E[4]))
        if i == n - 1:
            fr.append(S(vc.p_roundrect(0, 0, fw, fh, 0.8), alpha(E[4], 140)))
        frames.append(fr)
    return frames


def full_bar_frames(bar_nodes, size, slots, fsize, E, n=8):
    """A shine sliding across the full bar, then a pause."""
    L, T = size
    fw, fh = fsize
    clip = [vc.p_roundrect(x, 2.0, x + fw, 2.0 + fh, 0.8) for x in slots]
    frames = []
    for i in range(n):
        fr = list(bar_nodes)
        if i < n - 2:
            x0 = -6 + (L + 12) * i / (n - 3)
            band = vc.p_polygon([(x0 + 3, 0), (x0 + 6, 0), (x0 + 3, T), (x0, T)])
            fr.append(vc.Group([S(band, alpha(E[4], 220))], clip=clip))
        frames.append(fr)
    return frames


def ripple_frames(Sz, col, n=8):
    Wc = ramp(col, ["wh", "a3", "a2"])
    c = Sz / 2
    frames = []
    for i in range(n):
        t = i / (n - 1)
        r = 2 + (Sz / 2 - 3) * t
        w = 2.0 if i < n // 2 else 1.1
        fr = [S(vc.p_ring(c, c, r, max(0.3, r - w)), Wc[0] if i < n // 2 else Wc[1], opacity=1.0 - 0.75 * t ** 2)]
        if i < 2:
            fr.append(S(vc.p_ellipse(c, c, 2.2 - i), Wc[0]))
        if i >= 1:
            r2 = max(0.5, r * 0.6)
            fr.append(S(vc.p_ring(c, c, r2, max(0.2, r2 - 0.8)), Wc[2], opacity=0.8 * (1 - t)))
        frames.append(fr)
    return frames


def puff_frames(W, H, col, ol, n=8):
    """Deploy dust: round clouds bursting out along the ground, swelling, rising and thinning out, with sparks."""
    G = ramp(col, ["s1", "s2", "s3", "s4", "wh"])
    gy = H - 5
    frames = []
    for i in range(n):
        t = i / (n - 1)
        fade = 1.0 if i < n - 3 else (0.7, 0.45, 0.2)[i - (n - 3)]
        blobs = []
        for k in range(7):
            a = math.pi * (k / 6)
            d = 2 + (W / 2 - 8) * math.sqrt(t)
            bx = W / 2 + math.cos(a) * d
            by = gy - math.sin(a) * d * 0.5 - t * 5
            rr = (2.2 + 2.6 * math.sin(math.pi * min(1.0, 0.25 + t * 1.1))) * (1.15 if k in (2, 3, 4) else 0.9)
            blobs.append((bx, by, rr))
        geom = lambda d, bl=blobs: [c for (bx, by, rr) in bl for c in vc.p_ellipse(bx, by, max(0.3, rr - d),  # noqa: E731
                                                                                     max(0.3, rr * 0.85 - d))]
        nodes = dome(geom, G, ol, spec=False)
        fr = [vc.Group(nodes, opacity=fade)]
        if 1 <= i <= 4:
            for k in range(4):
                a = math.pi * (0.18 + 0.21 * k)
                d = 7 + i * 3
                fr.append(S(vc.p_ellipse(W / 2 + math.cos(a) * d * (-1 if k % 2 else 1), gy - 4 - math.sin(a) * d * 0.6,
                                         0.7), G[4]))
        frames.append(fr)
    return frames


def shimmer_frames(W, H, col, n=12):
    """A white band sweeping over the frame border (not the portrait), then a rest; loops."""
    wh = tuple(col("wh"))
    clip = [border_path(W, H)]
    sweep = n - 4
    frames = []
    for i in range(n):
        fr = []
        if i < sweep:
            p = -8 + (W + H + 16) * i / (sweep - 1)
            b1 = vc.p_polygon([(p, 0), (p + 3, 0), (p + 3 - H, H), (p - H, H)])
            b2 = vc.p_polygon([(p + 3, 0), (p + 5, 0), (p + 5 - H, H), (p + 3 - H, H)])
            fr = [vc.Group([S(b1, alpha(wh, 200)), S(b2, alpha(wh, 90))], clip=clip)]
        frames.append(fr)
    return frames


# ---------------------------------------------------------------- build

def build(spec, col):
    c = _cfg(spec)
    W, H = c.get("size", [40, 52])
    ol = tuple(col(c.get("outline", "ink")))
    _INK[0] = tuple(col("ink"))
    E = vfui._ramp(col, c.get("elixir_color", "#c43c9a"), {})
    wbg = ramp(col, ["ink", "s0", "s1", "s1", "s2"]) if "portrait_bg" not in c else \
        vfui._ramp(col, c["portrait_bg"], {})
    light, num = tuple(col("wh")), tuple(col("wh"))
    K = vfui.Kit()
    sheets, notes, samples = [], [], []
    rar = list(c.get("rarities", list(RARITIES)))
    frames, ramps = {}, {}
    win, ban = layout(W, H)
    window = [win[0], win[1], win[2] - win[0], win[3] - win[1]]
    for r in rar:
        fr, R = frame(W, H, r, col, ol, wbg)
        frames[r], ramps[r] = fr, R
        K.add(f"frame_{r}", fr, W, H, "frames", rarity=r, window=window)
        K.add(f"banner_{r}", banner(W, H, R, ol), W, H, "frames", rarity=r)
    DS = 13 if W < 56 else 15
    K.add("cost_drop", drop(DS, E, ol), DS, DS + 2, "cost")
    for n in range(11):
        K.add(f"cost_{n}", drop(DS, E, ol, n, num), DS, DS + 2, "cost", cost=n)
    if c.get("back", True):
        K.add("card_back", card_back(W, H, col, ol), W, H, "frames")
    states = c.get("states", True)
    if states:
        K.add("selected", selected_ring(W, H, col), W + 6, H + 6, "states", pad=3)
        K.add("disabled", dim_overlay(W, H), W, H, "states")
        K.add("cooldown", cooldown_overlay(W, H, 0.0), W, H, "states")
        sheets.append(("selected_pulse", {"pulse": [selected_ring(W, H, col, t) for t in (1.0, 0.8, 0.5, 0.3, 0.5, 0.8)]},
                       {"pulse": {"frames": 6, "fps": 8, "loop": True}}, W + 6, H + 6, "ui"))
        sheets.append(("cooldown", {"cooldown": [cooldown_overlay(W, H, i / 11) for i in range(12)]},
                       {"cooldown": {"frames": 12, "fps": 12, "loop": False}}, W, H, "ui"))
    base_dir = spec.get("_dir", ".")
    for cd in c.get("cards", DEFAULT_CARDS):
        r = cd.get("rarity", "common")
        if r not in frames:
            frames[r], ramps[r] = frame(W, H, r, col, ol, wbg)
        R = ramps[r]
        nodes = list(frames[r])
        if cd.get("portrait"):
            p = cd["portrait"] if os.path.isabs(cd["portrait"]) else os.path.join(base_dir, cd["portrait"])
            if not os.path.exists(p):
                raise ValueError(f"cards: portrait '{cd['portrait']}' not found")
            nodes += portrait_nodes(p, W, H)
        else:
            nodes += portrait_placeholder(W, H, R, ol)
        nodes += banner(W, H, R, ol)
        nm_nodes, fits = name_nodes(cd["name"], W, H, light, ol)
        nodes += nm_nodes
        if not fits:
            notes.append(f"card '{cd['name']}': the name is wider than the banner; shorten it or make the card wider")
        cost = cd.get("cost", 3)
        nodes += drop(DS, E, ol, cost, num)
        s = slug(cd["name"])
        K.add(f"card_{s}", nodes, W, H, "cards", rarity=r, cost=cost, title=cd["name"])
        if states:
            K.add(f"card_{s}_disabled", desaturate(nodes), W, H, "cards", rarity=r, cost=cost, title=cd["name"])
        samples.append(s)
    el = c.get("elixir", True)
    if el:
        el = el if isinstance(el, dict) else {}
        seg, sw = el.get("segments", 10), el.get("segment_width", 10)
        bar, fill, slots, (L, T), fsize = elixir_parts(seg, sw, E, col, ol)
        K.add("elixir_bar_frame", bar, L, T, "elixir", slots=slots, slot_y=2)
        K.add("elixir_segment", fill, fsize[0], fsize[1], "elixir")
        for n in range(seg + 1):
            K.add(f"elixir_bar_{n}", elixir_bar(bar, fill, slots, n), L, T, "elixir", level=n)
        K.add("elixir_drop", drop(DS, E, ol), DS, DS + 2, "elixir")
        sf = segment_fill_frames(fill, fsize, E)
        sheets.append(("elixir_segment_fill", {"fill": sf}, {"fill": {"frames": len(sf), "fps": 12, "loop": False}},
                       fsize[0], fsize[1], "ui"))
        fb = full_bar_frames(elixir_bar(bar, fill, slots, seg), (L, T), slots, fsize, E)
        sheets.append(("elixir_full", {"shine": fb}, {"shine": {"frames": len(fb), "fps": 12, "loop": True}},
                       L, T, "ui"))
    if c.get("vfx", True):
        rp = ripple_frames(24, col)
        sheets.append(("tap_ripple", {"tap": rp}, {"tap": {"frames": len(rp), "fps": 16, "loop": False}}, 24, 24,
                       "ui_vfx"))
        pf = puff_frames(32, 24, col, ol)
        sheets.append(("deploy_puff", {"deploy": pf}, {"deploy": {"frames": len(pf), "fps": 14, "loop": False}},
                       32, 24, "world_vfx"))
        if "legendary" in rar or any(cd.get("rarity") == "legendary" for cd in c.get("cards", DEFAULT_CARDS)):
            sh = shimmer_frames(W, H, col)
            sheets.append(("legendary_shimmer", {"shimmer": sh},
                           {"shimmer": {"frames": len(sh), "fps": 12, "loop": True}}, W, H, "ui"))
    return K, sheets, samples, notes


def _write_atlas(name, K, pos, width, height, k, out_dir, c, H, pieces_dir=None):
    atlas = Image.new("RGBA", (int(round(width * k)), int(round(height * k))), (0, 0, 0, 0))
    sprites, rasters = [], {}
    for nm, nodes, w, h, group, extra in K.pieces:
        x, y = pos[nm]
        img = vc.rasterize(nodes, w, h, int(round(w * k)), int(round(h * k)))
        rasters[nm] = img
        atlas.alpha_composite(img, (int(round(x * k)), int(round(y * k))))
        sp = {"name": f"{name}_{nm}", "x": int(round(x * k)), "y": int(round(y * k)), "w": img.width,
              "h": img.height, "pivot": [0.5, 0.5], "group": group}
        for kk, v in extra.items():
            if kk == "window":
                v = [round(t * k, 2) for t in v]
            elif kk in ("slots",):
                v = [round(t * k, 2) for t in v]
            elif kk in ("slot_y", "pad"):
                v = round(v * k, 2)
            sp[kk] = v
        sprites.append(sp)
        if pieces_dir:
            img.save(os.path.join(pieces_dir, f"{name}_{nm}.png"))
    os.makedirs(out_dir, exist_ok=True)
    png = os.path.join(out_dir, f"{name}_atlas.png")
    atlas.save(png, optimize=True)
    W, Hc = c.get("size", [40, 52])
    rr = c.get("reference_resolution", [270, 480])
    win, ban = layout(W, Hc)
    with open(os.path.join(out_dir, f"{name}_atlas.json"), "w", encoding="utf-8") as f:
        json.dump({"sprites": sprites, "meta": {
            "app": "VectorForge", "version": H.VERSION, "kind": "card_kit", "image": f"{name}_atlas.png",
            "size": {"w": atlas.width, "h": atlas.height}, "scale": k, "unity": {"ppu": 100}, "role": "ui",
            "vector": f"{name}_atlas.svg",
            "card": {"size": [W * k, Hc * k], "window": [v * k for v in win], "banner": [v * k for v in ban],
                     "design_size": [W, Hc]},
            "ui": {"reference_resolution": [int(round(rr[0] * k)), int(round(rr[1] * k))], "grid": 4 * k}}},
            f, indent=2)
    return png, atlas, rasters


def render_cards(spec, out_dir, zoom, H):
    validate(spec, H)
    c = _cfg(spec)
    name = spec["name"]
    pal = _palette(spec, H)
    col = lambda v: H.color(pal, v)  # noqa: E731
    k = spec.get("scale", DEFAULT_SCALE)
    extra_scales = [s for s in (spec.get("export_scales") or []) if s != k]
    K, sheets, samples, notes = build(spec, col)
    width = max(int(c.get("columns", 256)), max(w for _, _, w, _, _, _ in K.pieces) + 4)
    pos, height = vfui.pack(K.pieces, width)
    os.makedirs(out_dir, exist_ok=True)
    pdir = os.path.join(out_dir, "pieces")
    sdir = os.path.join(out_dir, "svg")
    os.makedirs(pdir, exist_ok=True)
    os.makedirs(sdir, exist_ok=True)
    png, atlas, rasters = _write_atlas(name, K, pos, width, height, k, out_dir, c, H, pdir)
    out = {"name": name, "out_dir": out_dir, "sheet": png, "atlas": png, "pieces": len(K.pieces), "sheets": [],
           "svgs": [], "gifs": [], "exports": [], "scale": k}
    atlas_nodes = []
    for nm, nodes, w, h, _, _ in K.pieces:
        x, y = pos[nm]
        atlas_nodes += vc.transform_nodes(nodes, vc.translate(x, y))
        with open(os.path.join(sdir, f"{name}_{nm}.svg"), "w", encoding="utf-8") as f:
            f.write(vc.to_svg(nodes, w, h, w * k, h * k, title=f"{name} {nm}"))
    p = os.path.join(out_dir, f"{name}_atlas.svg")
    with open(p, "w", encoding="utf-8") as f:
        f.write(vc.to_svg(atlas_nodes, width, height, width * k, height * k, title=f"{name} card kit"))
    out["svg"] = p
    out["svgs"].append(p)
    for s in extra_scales:
        d = os.path.join(out_dir, f"x{s:g}")
        out["exports"].append(_write_atlas(name, K, pos, width, height, s, d, c, H)[0])
    rr = c.get("reference_resolution", [270, 480])
    ui_meta = {"reference_resolution": [int(rr[0] * k), int(rr[1] * k)], "grid": 4 * k}
    world_ppu = float((spec.get("unity") or {}).get("ppu") or 16)
    gdir = os.path.join(out_dir, "gifs")
    sheet_rasters = {}
    for sname, by_anim, anims, w, h, kind in sheets:
        PW, PH = int(round(w * k)), int(round(h * k))
        raster = {an: [vc.rasterize(fr, w, h, PW, PH) for fr in frs] for an, frs in by_anim.items()}
        sheet_rasters[sname] = raster
        if kind == "world_vfx":
            extra = {"vfx": {"blend": "normal", "layer": "front"}, "role": "vfx",
                     "unity": {"ppu": world_ppu * k, "pivot": [0.5, 3 / h]}, "scale": k}
        elif kind == "ui_vfx":
            extra = {"vfx": {"blend": "normal", "layer": "front"}, "ui": ui_meta, "role": "ui",
                     "unity": {"ppu": 100, "pivot": [0.5, 0.5]}, "scale": k}
        else:
            extra = {"ui": ui_meta, "role": "ui", "unity": {"ppu": 100, "pivot": [0.5, 0.5]}, "scale": k}
        sp, _ = H.write_sheet(f"{name}_{sname}", raster, anims, out_dir, PW, PH, extra)
        out["sheets"].append(sp)
        out["svgs"] += H.write_vectors(f"{name}_{sname}", by_anim, anims, out_dir, w, h, PW, PH, write_frames=False)
        os.makedirs(gdir, exist_ok=True)
        out["gifs"] += H.write_gifs(f"{name}_{sname}", raster, anims, gdir)
    out["preview"] = preview(name, rasters, sheet_rasters, samples, atlas, out_dir, k)
    out["lint"] = notes + lint_cards(K)
    return out


def lint_cards(K):
    return vfui.lint_uikit(K)


def preview(name, rasters, sheet_rasters, samples, atlas, out_dir, k):
    """The atlas, then a hand: normal, selected, disabled and cooling-down cards, and the elixir bar at 6."""
    pad = int(4 * k)
    hand = []
    for i, s in enumerate(samples):
        img = rasters[f"card_{s}"]
        if i == 1 and "selected" in rasters:
            ring = rasters["selected"].copy()
            ring.alpha_composite(img, (int(round(3 * k)), int(round(3 * k))))
            hand.append(ring)
        elif i == 2 and f"card_{s}_disabled" in rasters:
            hand.append(rasters[f"card_{s}_disabled"])
        elif i == 3 and "cooldown" in sheet_rasters:
            cd = img.copy()
            cd.alpha_composite(sheet_rasters["cooldown"]["cooldown"][5])
            hand.append(cd)
        else:
            hand.append(img)
    bar = rasters.get("elixir_bar_6")
    row_h = max([h.height for h in hand] or [0])
    W = max(atlas.width, sum(h.width + pad for h in hand) + pad, (bar.width if bar else 0) + 2 * pad) + 2 * pad
    Hh = atlas.height + row_h + (bar.height + pad if bar else 0) + 5 * pad
    canvas = vc.checkerboard(W, Hh, cell=max(8, int(4 * k)))
    canvas.alpha_composite(atlas, (pad, pad))
    x, y = pad, atlas.height + 2 * pad
    for h in hand:
        canvas.alpha_composite(h, (x, y + row_h - h.height))
        x += h.width + pad
    if bar:
        canvas.alpha_composite(bar, (pad, y + row_h + pad))
    p = os.path.join(out_dir, f"{name}_preview.png")
    canvas.save(p, optimize=True)
    return p


def register(vf):
    global VF
    VF = vf
    vf.register_block("cards", lambda spec: validate(spec, vf.HELPERS), render_cards)
