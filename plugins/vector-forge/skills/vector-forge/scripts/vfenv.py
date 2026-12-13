"""VectorForge environments: parallax background layers and 47-tile blob tilesets, in vectors.

Backgrounds
  * `background` block: depth (-1 foreground .. 0 gameplay .. 1 sky), role (sky|layer|foreground|prop),
    haze {color, amount} pulls every colour toward the sky/fog colour (atmospheric perspective), scene
    (layers of one parallax scene share a name), seamless (default true, the layer repeats sideways),
    pieces (default true: every part and every ridge piece is also exported on its own, so scenery can be
    assembled from pieces in the engine).
  * shape `ridge`: seamless silhouette (mountains, hills, forest edge, bushes, city) from a wavy top line;
    `pieces` stand on the line (pine, round, bush, rock, house, spire, cloud), each with its own light side,
    shadow and detail; `sway` (animatable) bends the tips for breeze loops.
  * shape `scatter`: stars, far windows, specks, wrapping sideways; `phase` (animatable) makes them twinkle.

Tilesets
  * `tileset` block {tile, variants, columns, preview_background}: the spec draws an RPG Maker A2-style
    source (2 x 3 tiles: top-left thumbnail, top-right inner corners, below a 2 x 2 island). The 47 blob
    tiles are composed from its quadrants, as PNG atlas and as SVG (one per tile and an atlas), with a
    lookup table for all 256 neighbourhoods and a Unity Rule Tile definition.
"""
import json
import math
import os
import random

from PIL import Image, ImageDraw, ImageFont

import vfcore as vc

VF = None  # the vectorforge module, set by register()


# ============================================================================= helpers

def _col(pal, c):
    return VF.color(pal, c)


def periodic_noise(n, seed, octaves):
    """n samples of a smooth curve in -1..1 whose end meets its start (integer periods)."""
    rnd = random.Random(seed)
    vals, tot = [0.0] * n, 0.0
    for k, amp in octaves:
        ph = rnd.random() * 2 * math.pi
        tot += amp
        for x in range(n):
            vals[x] += amp * math.sin(2 * math.pi * k * x / n + ph)
    return [v / (tot or 1) for v in vals]


def _hsl_stats(img):
    lums, sats = [], []
    for r, g, b, a in img.getdata():
        if a < 128:
            continue
        mx, mn = max(r, g, b) / 255, min(r, g, b) / 255
        lums.append(vc.luminance((r, g, b)))
        l_ = (mx + mn) / 2
        sats.append(0 if mx == mn else (mx - mn) / max(1e-6, 1 - abs(2 * l_ - 1)))
    return lums, sats


def bg_contrast(img):
    lums, _ = _hsl_stats(img)
    if not lums:
        return 0.0
    lums.sort()
    return lums[int(len(lums) * 0.97) - 1 if len(lums) > 30 else -1] - lums[int(len(lums) * 0.03)]


def _lighter(c, k=0.22):
    return vc.shift_value(c, k)


def _darker(c, k=0.22):
    return vc.shift_value(c, -k)


# ============================================================================= ridge pieces
# Each piece is drawn standing on (0, 0) (ground point), growing up (negative y), light from the left.

def _piece_pine(w, h, fill, hl, sh, rnd):
    tiers = max(2, int(h / max(4.0, w * 0.55)))
    nodes = [vc.Shape(vc.p_rect(-w * 0.07, -h * 0.18, w * 0.07, 0.6), fill=_darker(fill, 0.3))]
    for t in range(tiers):
        u0 = t / tiers
        top = -h + h * u0 * 0.78
        bot = top + h * 0.42
        half = w / 2 * (0.45 + 0.55 * (t + 1) / tiers)
        jag = [(-half, bot), (-half * 0.55, bot - h * 0.03), (0, bot + h * 0.015), (half * 0.55, bot - h * 0.03),
               (half, bot), (0, top)]
        body = vc.p_polygon(jag)
        nodes.append(vc.Shape(body, fill=fill))
        # shadow side (right) and lit edge (left)
        nodes.append(vc.Group([vc.Shape(vc.p_polygon([(0, top), (half * 1.1, bot + 1), (half * 0.1, bot + 1)]),
                                        fill=sh)], clip=[body]))
        nodes.append(vc.Group([vc.Shape(vc.p_polygon([(0, top), (-half * 0.75, bot - h * 0.02), (-half * 0.45, bot - h * 0.04)]),
                                        fill=hl)], clip=[body]))
    return nodes


def _clumps(cx, cy, w, h, rnd, n):
    """Overlapping round clumps filling an ellipse of w x h around (cx, cy): leafy crowns, bushes, clouds."""
    out = []
    for k in range(n):
        a = math.pi * (0.15 + 0.7 * k / max(1, n - 1)) + rnd.uniform(-0.15, 0.15)
        r = min(w, h) * rnd.uniform(0.3, 0.38)
        x = cx - math.cos(a) * (w / 2 - r)
        y = cy - math.sin(a) * (h / 2 - r) * 0.9 + h * 0.08
        out.append((x, y, r))
    out.append((cx, cy + h * 0.05, min(w, h) * 0.42))
    return out


def _clump_mass(cl, fill, hl, sh):
    """Clumps drawn as one mass: body, a darker rim on the lower right of each clump, a lit cap top left."""
    body = [vc.Shape(vc.p_ellipse(x, y, r), fill=fill) for x, y, r in cl]
    shade = [vc.Group([vc.Shape(vc.p_ellipse(x + r * 0.35, y + r * 0.4, r * 0.9), fill=sh)],
                      clip=[vc.p_ellipse(x, y, r)]) for x, y, r in cl]
    lit = [vc.Group([vc.Shape(vc.p_ellipse(x - r * 0.3, y - r * 0.38, r * 0.55, r * 0.42), fill=hl)],
                    clip=[vc.p_ellipse(x, y, r)]) for x, y, r in cl]
    out = []
    for b, s_, l_ in zip(body, shade, lit):  # back to front: each clump covers the shadow of the one behind
        out += [b, s_, l_]
    return out


def _piece_round(w, h, fill, hl, sh, rnd):
    ch_ = min(h * 0.72, w * 1.05)
    trunk_h = h - ch_ * 0.8
    trunk = _darker(sh, 0.12)
    nodes = [vc.Shape(vc.p_polygon([(-w * 0.12, 0.6), (-w * 0.06, -trunk_h), (w * 0.06, -trunk_h), (w * 0.12, 0.6)]),
                      fill=trunk)]
    nodes += _clump_mass(_clumps(0, -h + ch_ / 2, w, ch_, rnd, 4), fill, hl, sh)
    return nodes


def _piece_bush(w, h, fill, hl, sh, rnd):
    return _clump_mass(_clumps(0, -h / 2, w, h, rnd, 5), fill, hl, sh)


def _piece_rock(w, h, fill, hl, sh, rnd):
    pts = [(-w / 2, 0.5), (-w * 0.42, -h * 0.55), (-w * 0.1, -h), (w * 0.3, -h * 0.82), (w / 2, -h * 0.3), (w / 2, 0.5)]
    body = vc.p_rounded_polygon(pts, min(w, h) * 0.12)
    return [vc.Shape(body, fill=fill),
            vc.Group([vc.Shape(vc.p_polygon([(w * 0.02, -h * 1.1), (w * 0.6, -h * 0.4), (w * 0.6, 1), (w * 0.1, 1)]),
                               fill=sh)], clip=[body]),
            vc.Group([vc.Shape(vc.p_polygon([(-w * 0.42, -h * 0.55), (-w * 0.1, -h), (-w * 0.05, -h * 0.7),
                                             (-w * 0.32, -h * 0.4)]), fill=hl)], clip=[body])]


def _piece_house(w, h, fill, hl, sh, rnd):
    wall_h = h * 0.55
    nodes = [vc.Shape(vc.p_rect(-w / 2, -wall_h, w / 2, 0.6), fill=fill),
             vc.Shape(vc.p_rect(w * 0.1, -wall_h, w / 2, 0.6), fill=sh),
             vc.Shape(vc.p_polygon([(-w * 0.6, -wall_h), (0, -h), (w * 0.6, -wall_h)]), fill=_darker(fill, 0.12)),
             vc.Shape(vc.p_polygon([(-w * 0.6, -wall_h), (0, -h), (-w * 0.1, -wall_h)]), fill=hl)]
    if rnd.random() < 0.75:
        ww = w * 0.18
        nodes.append(vc.Shape(vc.p_rect(-w * 0.28, -wall_h * 0.7, -w * 0.28 + ww, -wall_h * 0.7 + ww * 1.2),
                              fill=_lighter(hl, 0.12)))
    return nodes


def _piece_spire(w, h, fill, hl, sh, rnd):
    return [vc.Shape(vc.p_rect(-w * 0.3, -h * 0.7, w * 0.3, 0.6), fill=fill),
            vc.Shape(vc.p_rect(0, -h * 0.7, w * 0.3, 0.6), fill=sh),
            vc.Shape(vc.p_polygon([(-w * 0.38, -h * 0.7), (0, -h), (w * 0.38, -h * 0.7)]), fill=hl),
            vc.Shape(vc.p_rect(-w * 0.08, -h * 0.55, w * 0.08, -h * 0.42), fill=_lighter(hl, 0.1))]


def _piece_cloud(w, h, fill, hl, sh, rnd):
    """Cumulus: round clumps on a flat base, lit top, soft shadow along the base."""
    cl = _clumps(0, -h / 2, w, h * 1.3, rnd, 4)
    base = vc.p_rect(-w, -h * 2, w, 0)
    mass = [vc.Shape(vc.p_ellipse(x, y, r), fill=fill) for x, y, r in cl]
    lit = [vc.Group([vc.Shape(vc.p_ellipse(x - r * 0.2, y - r * 0.45, r * 0.75, r * 0.5), fill=hl)],
                    clip=[vc.p_ellipse(x, y, r)]) for x, y, r in cl]
    shade = vc.Shape(vc.p_rect(-w, -h * 0.28, w, 0), fill=sh)
    union = [vc.p_ellipse(x, y, r) for x, y, r in cl]
    return [vc.Group(mass + lit + [vc.Group([shade], clip=union)], clip=[base])]


PIECES = {"pine": _piece_pine, "round": _piece_round, "bush": _piece_bush, "rock": _piece_rock,
          "house": _piece_house, "spire": _piece_spire, "cloud": _piece_cloud}


def _rng_pair(v, default):
    v = default if v is None else v
    return (float(v[0]), float(v[1])) if isinstance(v, list) else (float(v), float(v))


def ridge(s, pal, ctx):
    """Seamless silhouette: top line from periodic noise around `base` (+- `amp`), filled down to `bottom`."""
    W, H = s.get("canvas", [256, 144])
    W = float(s.get("span", W))
    fill = _col(pal, s.get("fill", "7"))
    base, amp = float(s.get("base", H * 0.7)), float(s.get("amp", 6))
    octs = s.get("octaves", [[1, 1], [2, 0.5], [5, 0.22], [11, 0.1]])
    n = int(s.get("samples", max(64, int(W))))
    noise = periodic_noise(n, s.get("seed", 1), octs)
    line = [base - amp * v for v in noise]

    def at(x):
        u = (x % W) / W * n
        i0 = int(u) % n
        f = u - int(u)
        return line[i0] * (1 - f) + line[(i0 + 1) % n] * f

    bottom = float(s.get("bottom", H + 1))
    xs = [W * k / n for k in range(n + 1)]
    top = [(x, at(x)) for x in xs]
    body = vc.p_polygon([(0, bottom)] + top + [(W, bottom)])
    nodes = [vc.Shape(body, fill=fill)]
    if s.get("shade"):  # darker toward the bottom (depth inside the mass)
        dark = _col(pal, s["shade"]) if isinstance(s["shade"], str) else _darker(fill, 0.18)
        nodes = [vc.Shape(body, fill=vc.Linear(0, base - amp, 0, bottom, [(0, fill), (1, dark)]))]
    hl = s.get("highlight")
    if hl:
        hc = _col(pal, hl)
        hw = float(s.get("highlight_width", 1.2))
        edge = [("M", top[0][0], top[0][1])] + [("L", x, y) for x, y in top[1:]]
        nodes.append(vc.Group([vc.Shape(edge, stroke=hc, width=hw * 2)], clip=[body]))
    pc = s.get("pieces") or s.get("trees")
    if pc:
        kind = pc.get("shape", "pine")
        if kind not in PIECES:
            raise VF.SpecError(f"{ctx}: ridge pieces 'shape' must be one of {', '.join(sorted(PIECES))}")
        rnd = random.Random(int(pc.get("seed", s.get("seed", 1))) * 31 + 7)
        pfill = _col(pal, pc.get("fill", s.get("fill", "7")))
        phl = _col(pal, pc["highlight"]) if pc.get("highlight") else _lighter(pfill, 0.16)
        psh = _col(pal, pc["shadow"]) if pc.get("shadow") else _darker(pfill, 0.16)
        sp = max(2.0, float(pc.get("spacing", 10)))
        jit = float(pc.get("jitter", sp / 3))
        h0, h1 = _rng_pair(pc.get("height"), [10, 16])
        w0, w1 = _rng_pair(pc.get("width"), [6, 9])
        sway = float(s.get("sway", pc.get("sway", 0)))
        sink = float(pc.get("sink", 1.5))
        count = max(1, int(round(W / sp)))
        for i in range(count):
            cx = i * W / count + rnd.uniform(-jit, jit)
            h, w = rnd.uniform(h0, h1), rnd.uniform(w0, w1)
            gy = at(cx) + sink
            local = PIECES[kind](w, h, pfill, phl, psh, rnd)
            lean = sway * rnd.uniform(0.7, 1.0)
            m = vc.translate(cx, gy)
            if lean:
                m = vc.mul(m, vc.skew_x(-math.degrees(math.atan2(lean, h))))
            grp = vc.transform_nodes(local, m)
            nodes.append(vc.Group(grp, tag=f"piece:{kind}:{i}"))
            for off in (-W, W):  # copies across the seam so the layer tiles sideways
                if cx - w < 0 and off > 0 or cx + w > W and off < 0:
                    nodes.append(vc.Group(vc.transform_nodes(grp, vc.translate(off, 0)), tag=f"wrap:{kind}:{i}"))
    if s.get("transform"):
        nodes = vc.transform_nodes(nodes, VF._shape_matrix(s["transform"]))
    return nodes


def scatter(s, pal, ctx):
    """Specks in `box` (seeded, wrapping sideways). Every `period`-th one (shifted by `phase`) is a bright
    4-point star, so animating `phase` makes them twinkle."""
    W, H = s.get("canvas", [256, 144])
    x0, y0, x1, y1 = s.get("box", [0, 0, W, H])
    rnd = random.Random(s.get("seed", 1))
    fill = _col(pal, s.get("fill", "c"))
    bright = _col(pal, s.get("bright", s.get("fill", "c")))
    period, phase = max(1, int(s.get("period", 3))), int(round(float(s.get("phase", 0))))
    r = float(s.get("size", 0.6))
    shape = s.get("shape", "dot")
    out = []
    for i in range(int(s.get("count", 20))):
        x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
        twinkle = s.get("twinkle", True) and (i + phase) % period == 0
        for xx in {x % W, (x % W) - W if x % W > W - 3 * r else x % W, (x % W) + W if x % W < 3 * r else x % W}:
            if shape == "window":
                out.append(vc.Shape(vc.p_rect(xx - r, y - r * 1.4, xx + r, y + r * 1.4),
                                    fill=bright if twinkle else fill))
            elif twinkle:
                out.append(vc.Shape(vc.p_star(xx, y, r * 3, r * 0.7, points=4, rot=0), fill=fill))
                out.append(vc.Shape(vc.p_ellipse(xx, y, r * 0.9), fill=bright))
            else:
                out.append(vc.Shape(vc.p_ellipse(xx, y, r), fill=fill))
    return out


# ============================================================================= background block

def validate_background(spec, pal):
    bg = spec.get("background")
    if bg is None:
        return
    if not isinstance(bg, dict) or not isinstance(bg.get("depth", 0.5), (int, float)) \
            or not -1 <= bg.get("depth", 0.5) <= 1:
        raise VF.SpecError("'background' must be an object with 'depth' from -1 (foreground) through 0 (gameplay "
                           "plane) to 1 (farthest sky), e.g. {\"depth\": 0.6, \"haze\": {\"color\": \"b\", \"amount\": 0.4}}")
    hz = bg.get("haze")
    if hz is not None:
        if not isinstance(hz, dict) or "color" not in hz or not 0 <= hz.get("amount", 0.5) <= 1:
            raise VF.SpecError("'background.haze' must be {\"color\": <sky/fog colour>, \"amount\": 0..1}")
        _col(pal, hz["color"])
    if bg.get("role", "layer") not in ("sky", "layer", "foreground", "prop"):
        raise VF.SpecError("'background.role' must be sky, layer, foreground or prop")


def apply_background(spec, pal, frames_by_anim):
    """Atmospheric perspective: every colour (flat or gradient stop) moves toward the haze colour."""
    bg = spec.get("background") or {}
    validate_background(spec, pal)
    hz = bg.get("haze")
    if not hz or not hz.get("amount", 0.5):
        return frames_by_anim
    hc = _col(pal, hz["color"])
    k = float(hz.get("amount", 0.5))

    def fn(c):
        return tuple(int(round(c[j] + (hc[j] - c[j]) * k)) for j in range(3)) + (c[3],)
    return {an: [vc.recolor_nodes(f, fn) for f in frs] for an, frs in frames_by_anim.items()}


def _top_groups(nodes):
    for n in nodes:
        if isinstance(n, vc.Group) and n.tag and n.tag != "outline":
            yield n


def _find_pieces(nodes, out):
    for n in nodes:
        if isinstance(n, vc.Group):
            if n.tag and n.tag.startswith("piece:"):
                out.append(n)
            else:
                _find_pieces(n.children, out)
    return out


def export_pieces(spec, pal, anims, frames_by_anim, out_dir, sc, result):
    """Every part, and every ridge piece, as its own SVG + PNG with its place in the layer, so scenery can be
    assembled (or rearranged) piece by piece in the engine."""
    bg = spec.get("background")
    if not bg or bg.get("pieces", True) is False:
        return
    name = spec["name"]
    d = os.path.join(out_dir, f"{name}_pieces")
    os.makedirs(d, exist_ok=True)
    cw, ch = VF.cell_size(spec)
    first = next(iter(frames_by_anim.values()))[0]
    entries = []

    def emit(pid, nodes, kind):
        bb = vc.nodes_bbox(nodes)
        if not bb:
            return
        x0, y0 = max(0.0, math.floor(bb[0] - 1)), max(0.0, math.floor(bb[1] - 1))
        x1, y1 = min(cw, math.ceil(bb[2] + 1)), min(ch, math.ceil(bb[3] + 1))
        if x1 - x0 < 0.5 or y1 - y0 < 0.5:
            return
        w, h = x1 - x0, y1 - y0
        loc = vc.transform_nodes(nodes, vc.translate(-x0, -y0))
        PW, PH = max(1, int(round(w * sc))), max(1, int(round(h * sc)))
        with open(os.path.join(d, f"{pid}.svg"), "w", encoding="utf-8") as f:
            f.write(vc.to_svg(loc, w, h, PW, PH, title=f"{name} {pid}"))
        vc.rasterize(loc, w, h, PW, PH).save(os.path.join(d, f"{pid}.png"))
        entries.append({"id": pid, "kind": kind, "svg": f"{pid}.svg", "png": f"{pid}.png",
                        "x": round(x0 * sc, 2), "y": round(y0 * sc, 2), "w": PW, "h": PH,
                        "design": {"x": x0, "y": y0, "w": w, "h": h}})

    for g in _top_groups(first):
        emit(g.tag, g.children, "part")
        for p in _find_pieces(g.children, []):
            _, kind, idx = p.tag.split(":")
            emit(f"{g.tag}_{kind}_{idx}", p.children, kind)
    meta = {"app": "VectorForge", "version": VF.VERSION, "layer": name, "size": {"w": int(round(cw * sc)),
                                                                                  "h": int(round(ch * sc))},
            "depth": bg.get("depth", 0.5), "role": bg.get("role", "layer"), "scene": bg.get("scene"),
            "origin": "top-left of the layer, pixels at the layer's scale", "pieces": entries}
    p = os.path.join(d, f"{name}_pieces.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    result["pieces"] = p


def lint_background(spec, pal, anims, frames_by_anim, raster):
    bg = spec.get("background")
    if not bg:
        return []
    warns = []
    depth = bg.get("depth", 0.5)
    role = bg.get("role", "layer")
    behind = depth > 0 and role != "foreground"
    f0 = next(iter(raster.values()))[0]
    W, H = f0.size
    if spec.get("outline"):
        warns.append("background: no dark outlines on background art (clouds, far trees, rocks); outlines are for "
                     "interactive sprites and make the scenery compete with them")
    if behind and role != "prop":
        lums, sats = _hsl_stats(f0)
        if lums:
            n = len(lums)
            dark = sum(1 for v in lums if v < 0.13) / n
            light = sum(1 for v in lums if v > 0.9) / n
            if dark > 0.01 and depth >= 0.15:
                warns.append(f"background: {dark:.0%} near-black pixels at depth {depth}; keep deep blacks for the "
                             "characters, enemies and solid platforms")
            if light > 0.01:
                warns.append(f"background: {light:.0%} near-white pixels; keep bright whites for the characters, "
                             "pickups and effects (a small moon/sun or stars are fine)")
            sat = sorted(sats)[n // 2]
            if sat > 0.55 and depth >= 0.15:
                warns.append(f"background: median saturation {sat:.2f}; use muted, softer colours behind the action "
                             "(saturated colours belong to the player, enemies and hazards)")
            con = bg_contrast(f0)
            limit = 0.65 - 0.35 * depth
            if con > limit and role != "sky":
                warns.append(f"background: contrast {con:.2f} is high for depth {depth} (aim < {limit:.2f}); far layers "
                             "need less contrast than near ones")
        if depth >= 0.4 and role != "sky" and not bg.get("haze"):
            warns.append(f"background: depth {depth} without 'haze'; pull distant layers toward the sky/fog colour "
                         "(\"haze\": {\"color\": <sky>, \"amount\": 0.3-0.6}) for atmospheric perspective")
    if bg.get("seamless", True) and role != "prop":
        px = f0.load()

        def same(a, b):
            if (a[3] >= 128) != (b[3] >= 128):
                return False
            return a[3] < 128 or sum(abs(a[j] - b[j]) for j in range(3)) <= 24

        def diff(xa, xb):
            return sum(1 for y in range(H) if not same(px[xa, y], px[xb, y])) / H
        step = max(1, W // 32)
        cols = range(0, W - 1, step)
        inner = sum(diff(x, x + 1) for x in cols) / len(cols)
        seam = diff(W - 1, 0)
        if seam > max(0.08, 3 * inner):
            warns.append(f"background: the right edge does not continue into the left edge ({seam:.0%} of rows differ, "
                         f"{inner:.0%} between neighbouring columns); the layer will show a seam when it repeats. Use "
                         "'ridge'/'scatter' (they wrap) and keep other shapes away from the sides, or set "
                         "\"seamless\": false for a one-off layer")
    # detail density: strong value changes between neighbours (anti-aliased edges don't count)
    if role != "prop":
        small = f0.resize((max(1, W // 2), max(1, H // 2)), Image.BILINEAR) if W > 160 else f0
        px = small.load()
        sw, shh = small.size
        edges = tot = 0
        for y in range(shh - 1):
            for x in range(sw - 1):
                c = px[x, y]
                if c[3] < 128:
                    continue
                tot += 1
                lc = vc.luminance(c)
                if abs(lc - vc.luminance(px[x + 1, y])) > 0.09 or abs(lc - vc.luminance(px[x, y + 1])) > 0.09:
                    edges += 1
        if tot and edges / tot > 0.3:
            warns.append(f"background: {edges / tot:.0%} of the layer sits on a strong value change (busy texture); "
                         "group details (bricks, leaves, cracks) into a few spots and leave wide calm areas")
    for an, a in anims.items():
        if a.get("frames", 1) > 1:
            durs = VF.anim_durations(a)
            if min(durs) < 150:
                warns.append(f"{an}: ambient background loops should be slow, 150-300 ms per frame (now "
                             f"{min(durs)} ms); fast motion behind the player distracts")
    if any(p.get("particles") for p in spec.get("parts") or []):
        warns.append("background: falling leaves, fireflies and floating dust should be separate engine particles "
                     "(Tools > VectorForge > Backgrounds > Create Ambient Particles), not baked into the layer")
    return warns


def lint_scene(pairs):
    """Across the layers of one parallax scene (same background.scene)."""
    warns = []
    scenes = {}
    for spec, res in pairs:
        bg = spec.get("background")
        if bg and bg.get("scene") and isinstance(res, dict) and res.get("sheet"):
            scenes.setdefault(bg["scene"], []).append((spec, res))
    for scene, items in scenes.items():
        layers = [(s["background"].get("depth", 0.5), s, r) for s, r in items if s["background"].get("depth", 0.5) > 0
                  and s["background"].get("role", "layer") not in ("foreground", "prop")]
        if len(layers) < 3:
            warns.append(f"scene '{scene}': {len(layers)} layer(s) behind the action; split the background into 3-5 "
                         "parallax layers (sky, far mountains, mid forest, near structures, foreground) so depth reads")
        hazes = [(s, s["background"]["haze"]["color"]) for _, s, _ in layers if s["background"].get("haze")]
        if not hazes:
            warns.append(f"scene '{scene}': no layer has 'haze'; pull distant layers toward the sky colour so depth reads")
            continue
        s0, hc = hazes[0]
        sky = VF.color(VF.build_palette(s0.get("palette")), hc)
        rated = []
        for depth, s, r in sorted(layers, key=lambda t: t[0]):
            if s["background"].get("role") == "sky":
                continue
            with Image.open(r["sheet"]) as im:
                PW, PH = r["cell_px"]
                fr = im.convert("RGBA").crop((0, 0, PW, PH))
            ops = [c for c in fr.getdata() if c[3] >= 128]
            if not ops:
                continue
            mean = [sum(c[j] for c in ops) / len(ops) for j in range(3)]
            rated.append((depth, s["name"], math.dist(mean, sky[:3])))
        for (d1, n1, c1), (d2, n2, c2) in zip(rated, rated[1:]):
            if c2 > c1 + 6:
                warns.append(f"scene '{scene}': '{n2}' (depth {d2}) stands out more from the sky colour ({c2:.0f}) than "
                             f"the nearer '{n1}' (depth {d1}, {c1:.0f}); colours must approach the sky colour with "
                             "distance (raise its haze amount)")
    return warns


# ============================================================================= tilesets (47-tile blob)

N, NE, E, SE, S, SW, W_, NW = 1, 2, 4, 8, 16, 32, 64, 128


def reduce_mask(m):
    """Drop corner bits whose two adjacent edges are not both set (standard 47-tile blob)."""
    if not (m & N and m & E):
        m &= ~NE
    if not (m & S and m & E):
        m &= ~SE
    if not (m & S and m & W_):
        m &= ~SW
    if not (m & N and m & W_):
        m &= ~NW
    return m


BLOB_MASKS = sorted({reduce_mask(m) for m in range(256)})  # 47 masks

QUADS = {(0, 0): (N, W_, NW), (1, 0): (N, E, NE), (0, 1): (S, W_, SW), (1, 1): (S, E, SE)}


def quad_sources(mask):
    """[(dest quadrant (px, py), source quadrant origin in half-tile units (qx, qy_total))] for one tile."""
    out = []
    for (px, py), (vb, hb, db) in QUADS.items():
        v, hz, dg = bool(mask & vb), bool(mask & hb), bool(mask & db)
        if v and hz and dg:
            qx, qy, oy = (2 if px == 0 else 1), (2 if py == 0 else 1), 2
        elif v and hz:
            qx, qy, oy = 2 + px, py, 0  # inner corner: quadrant (px, py) of the top-right source tile
        elif v:
            qx, qy, oy = (0 if px == 0 else 3), (2 if py == 0 else 1), 2
        elif hz:
            qx, qy, oy = (2 if px == 0 else 1), (0 if py == 0 else 3), 2
        else:
            qx, qy, oy = (0 if px == 0 else 3), (0 if py == 0 else 3), 2
        out.append(((px, py), (qx, oy + qy)))
    return out


def compose_tile_raster(src, T, mask):
    h = T // 2
    tile = Image.new("RGBA", (T, T), (0, 0, 0, 0))
    for (px, py), (qx, qy) in quad_sources(mask):
        tile.paste(src.crop((qx * h, qy * h, qx * h + h, qy * h + h)), (px * h, py * h))
    return tile


def compose_tile_nodes(src_nodes, T, mask):
    """The same tile as vectors: each quadrant is the source moved into place and clipped to its square."""
    h = T / 2
    out = []
    for (px, py), (qx, qy) in quad_sources(mask):
        moved = vc.transform_nodes(src_nodes, vc.translate(px * h - qx * h, py * h - qy * h))
        out.append(vc.Group(moved, clip=[vc.p_rect(px * h, py * h, px * h + h, py * h + h)]))
    return out


BLOB_DIRS = (("N", 1, (0, 1)), ("NE", 2, (1, 1)), ("E", 4, (1, 0)), ("SE", 8, (1, -1)),
             ("S", 16, (0, -1)), ("SW", 32, (-1, -1)), ("W", 64, (-1, 0)), ("NW", 128, (-1, 1)))
CORNER_EDGES = {2: (1, 4), 8: (16, 4), 32: (16, 64), 128: (1, 64)}


def blob_rule_neighbors(mask):
    """Flat [dx, dy, type, ...] (Unity tilemap axes, y up; 1 = This, 2 = NotThis) for one reduced mask."""
    out = []
    for _, bit, (dx, dy) in BLOB_DIRS:
        if bit in CORNER_EDGES:
            a, b = CORNER_EDGES[bit]
            if not (mask & a and mask & b):
                continue
        out += [dx, dy, 1 if mask & bit else 2]
    return out


def blob_rule_tile(name, sprite_names, masks, default=None):
    full = max(masks)
    rules = [{"sprites": [sprite_names[i]], "output": "single", "neighbors": blob_rule_neighbors(m)}
             for i, m in enumerate(masks) if m != full]
    rules.append({"sprites": [sprite_names[masks.index(full)]], "output": "single",
                  "neighbors": blob_rule_neighbors(full)})
    return {"name": name, "kind": "blob", "default": default or sprite_names[masks.index(full)], "rules": rules}


def tileset_rule_tile(name, nv):
    n = len(BLOB_MASKS)
    rt = blob_rule_tile(name, [f"{name}_tile_{j:02d}_m{m}" for j, m in enumerate(BLOB_MASKS)], list(BLOB_MASKS))
    if nv > 1:
        for r in rt["rules"]:
            j = next(j for j, m in enumerate(BLOB_MASKS) if r["sprites"][0] == f"{name}_tile_{j:02d}_m{m}")
            r["sprites"] = [f"{name}_tile_{v * n + j:02d}_m{BLOB_MASKS[j]}" for v in range(nv)]
            r["output"] = "random"
    return rt


DEMO_MAP = [
    "..............",
    ".####.....###.",
    ".######..####.",
    ".##..##..##.#.",
    ".######..####.",
    "..####...###..",
    "......##......",
    "..........#...",
]


def mask_at(grid, x, y):
    gh, gw = len(grid), len(grid[0])
    m = 0
    for bit, dx, dy in ((N, 0, -1), (NE, 1, -1), (E, 1, 0), (SE, 1, 1), (S, 0, 1), (SW, -1, 1),
                        (W_, -1, 0), (NW, -1, -1)):
        X, Y = x + dx, y + dy
        if 0 <= X < gw and 0 <= Y < gh and grid[Y][X]:
            m |= bit
    return reduce_mask(m)


def validate_tileset(spec):
    ts = spec["tileset"]
    T = ts.get("tile") if isinstance(ts, dict) else None
    if not isinstance(T, (int, float)) or T <= 0 or T % 2:
        raise VF.SpecError("'tileset.tile' must be an even tile size in design units, e.g. {\"tile\": 16}")
    size = spec.get("size")
    if size != [2 * T, 3 * T]:
        raise VF.SpecError(f"a tileset source is 2 x 3 tiles: set \"size\": [{2 * T}, {3 * T}] (top-left thumbnail, "
                           "top-right inner corners, a 2 x 2 island below)")
    nv = ts.get("variants", 1)
    if not isinstance(nv, int) or not 1 <= nv <= 8:
        raise VF.SpecError("'tileset.variants' must be 1..8")


def render_tileset(spec, out_dir, zoom, H):
    validate_tileset(spec)
    name = spec["name"]
    ts = spec["tileset"]
    T = int(ts["tile"])
    sc = float(spec.get("scale", 2))
    nv = int(ts.get("variants", 1))
    pal = H.build_palette(spec.get("palette"))
    anims = H.resolve_animations(spec)
    first = next(iter(anims.values()), None) or {"frames": 1}
    src_nodes = []
    for v in range(nv):
        a_ = dict(first, frames=max(nv, first.get("frames", 1))) if nv > 1 else {"frames": 1}
        src_nodes.append(H.frame_nodes(dict(spec, margin=0), pal, a_, v, outline=bool(spec.get("outline"))))
    TS = int(round(T * sc))
    src_r = [vc.rasterize(sn, 2 * T, 3 * T, 2 * TS, 3 * TS) for sn in src_nodes]
    var_tiles = [[compose_tile_raster(sr, TS, m) for m in BLOB_MASKS] for sr in src_r]
    cols = int(ts.get("columns", 8))
    rows = math.ceil(len(BLOB_MASKS) / cols)
    sheet = Image.new("RGBA", (cols * TS, rows * TS * nv), (0, 0, 0, 0))
    atlas_nodes, meta_tiles = [], []
    sd = os.path.join(out_dir, "svg")
    os.makedirs(sd, exist_ok=True)
    for v in range(nv):
        for j, m in enumerate(BLOB_MASKS):
            i = v * len(BLOB_MASKS) + j
            cx, cy = j % cols, v * rows + j // cols
            sheet.paste(var_tiles[v][j], (cx * TS, cy * TS))
            tn = compose_tile_nodes(src_nodes[v], T, m)
            atlas_nodes += vc.transform_nodes(tn, vc.translate(cx * T, cy * T))
            sname = f"{name}_tile_{i:02d}_m{m}"
            with open(os.path.join(sd, f"{sname}.svg"), "w", encoding="utf-8") as f:
                f.write(vc.to_svg(tn, T, T, TS, TS, title=sname))
            meta_tiles.append({"index": i, "name": sname, "mask": m, "variant": v, "x": cx * TS, "y": cy * TS,
                               "w": TS, "h": TS, "svg": f"svg/{sname}.svg"})
    sheet_png = os.path.join(out_dir, f"{name}_tileset.png")
    sheet.save(sheet_png)
    svg_path = os.path.join(out_dir, f"{name}_tileset.svg")
    with open(svg_path, "w", encoding="utf-8") as f:
        f.write(vc.to_svg(atlas_nodes, cols * T, rows * T * nv, sheet.width, sheet.height, title=f"{name} tileset"))
    src_svg = os.path.join(out_dir, f"{name}_source.svg")
    with open(src_svg, "w", encoding="utf-8") as f:
        f.write(vc.to_svg(src_nodes[0], 2 * T, 3 * T, 2 * TS, 3 * TS, title=f"{name} source (A2 layout)"))
    lookup = {str(m): BLOB_MASKS.index(reduce_mask(m)) for m in range(256)}
    unity = dict(spec["unity"]) if spec.get("unity") else None
    if unity and "ppu" in unity:
        unity["ppu"] = float(unity["ppu"]) * sc
    json_path = os.path.join(out_dir, f"{name}_tileset.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"tiles": meta_tiles,
                   "meta": {"app": "VectorForge", "version": H.VERSION, "image": f"{name}_tileset.png",
                            "svg": f"{name}_tileset.svg", "size": {"w": sheet.width, "h": sheet.height},
                            "tile": {"w": TS, "h": TS}, "design": {"tile": T, "scale": sc}, "columns": cols,
                            "count": len(meta_tiles),
                            "bitmask": "8-neighbour blob: N=1 NE=2 E=4 SE=8 S=16 SW=32 W=64 NW=128; "
                                       "corner bits only count when both adjacent edges are set",
                            "lookup": lookup, "variants": nv, "unity": unity,
                            "rule_tiles": [tileset_rule_tile(name, nv)]}}, f, indent=2)
    # demo map, drawn from the vector tiles
    grid = [[c == "#" for c in row] for row in DEMO_MAP]
    gh, gw = len(grid), len(grid[0])
    demo_nodes = []
    for y in range(gh):
        for x in range(gw):
            if grid[y][x]:
                v = ((x * 7 + y * 13) ^ (x * y)) % 5 % nv if nv > 1 else 0
                demo_nodes += vc.transform_nodes(compose_tile_nodes(src_nodes[v], T, mask_at(grid, x, y)),
                                                 vc.translate(x * T, y * T))
    z = zoom or 2
    bgc = _col(pal, ts["preview_background"]) if ts.get("preview_background") else None
    demo = vc.rasterize(demo_nodes, gw * T, gh * T, gw * T * z, gh * T * z, background=bgc)
    with open(os.path.join(out_dir, f"{name}_demo.svg"), "w", encoding="utf-8") as f:
        f.write(vc.to_svg(demo_nodes, gw * T, gh * T, gw * T * z, gh * T * z, title=f"{name} demo map",
                          background=bgc))
    src_big = vc.rasterize(src_nodes[0], 2 * T, 3 * T, 2 * T * z, 3 * T * z, background=bgc)
    gap, label = 6, 14
    pw = gap * 3 + max(demo.width + gap + src_big.width, sheet.width)
    ph = gap * 3 + label * 2 + max(demo.height, src_big.height) + sheet.height
    prev = Image.new("RGBA", (pw, ph), (40, 40, 48, 255))
    d = ImageDraw.Draw(prev)
    font = ImageFont.load_default()
    d.text((gap, gap), "demo map (autotiled)  |  source (A2 layout)", fill=(235, 235, 235, 255), font=font)
    y = gap + label
    for img, x in ((demo, gap), (src_big, gap * 2 + demo.width)):
        cell = vc.checkerboard(img.width, img.height, max(4, z * 2))
        cell.alpha_composite(img)
        prev.paste(cell, (x, y))
    y += max(demo.height, src_big.height) + gap
    d.text((gap, y), f"{len(BLOB_MASKS)} blob tiles" + (f" x {nv} variants" if nv > 1 else ""),
           fill=(235, 235, 235, 255), font=font)
    y += label
    cell = vc.checkerboard(sheet.width, sheet.height, 8)
    cell.alpha_composite(sheet)
    prev.paste(cell, (gap, y))
    prev_png = os.path.join(out_dir, f"{name}_preview.png")
    prev.save(prev_png)
    warns = lint_tileset(var_tiles, TS)
    return {"name": name, "out_dir": out_dir, "tileset": sheet_png, "json": json_path, "svg": svg_path,
            "preview": prev_png, "tiles": len(meta_tiles), "variants": nv, "tile": [TS, TS], "lint": warns}


def lint_tileset(var_tiles, TS):
    """Seams: where two filled tiles meet (full tile next to full tile) the touching columns must match."""
    warns = []
    full = BLOB_MASKS.index(max(BLOB_MASKS))
    t = var_tiles[0][full]
    px = t.load()

    def col_diff(xa, xb):
        return sum(sum(abs(px[xa, y][j] - px[xb, y][j]) for j in range(4)) for y in range(TS)) / TS
    seam = max(col_diff(TS - 1, 0), sum(sum(abs(px[x, TS - 1][j] - px[x, 0][j]) for j in range(4))
                                         for x in range(TS)) / TS)
    if seam > 60:
        warns.append(f"tileset: the full tile does not repeat cleanly (edge difference {seam:.0f}); keep details "
                     "away from the borders of the 2 x 2 island's middle so neighbouring tiles join without a seam")
    return warns


# ============================================================================= registration

def register(vf):
    global VF
    VF = vf
    vf.GENERATOR_SHAPES["ridge"] = ridge
    vf.GENERATOR_SHAPES["scatter"] = scatter
    vf.LINT_HOOKS.append(lint_background)
    vf.RENDER_HOOKS.append(export_pieces)
    vf.SCENE_HOOKS.append(lint_scene)
