"""VectorForge environment generators: vector shapes for maps and scenery.

Every generator is a shape `type` usable in any part: ground, foliage, tree, rock, masonry, decor, window,
door, water, fence, crops, building, prop. Light comes from the top-left; every object has a light side,
a shadow side and a soft ground shadow, and stays a few flat tones (forge palette by default) so a kit
reads as one set. Animatable fields (water `phase`, tree/foliage `sway`) make scenery feel alive.

Put each object in its own part: parts are exported one by one (`<name>_pieces/`) so a scene can be
assembled from pieces in the engine.
"""
import math
import random

import vfcore as vc

VF = None
GENERATORS = {}


def gen(name):
    def deco(fn):
        def build(s, pal, ctx):
            nodes = fn(s, lambda c: VF.color(pal, c), ctx)
            if s.get("transform"):
                nodes = vc.transform_nodes(nodes, VF._shape_matrix(s["transform"]))
            return nodes
        GENERATORS[name] = build
        return fn
    return deco


def _ramp(s, col, key, default):
    r = s.get(key, default)
    return [col(c) for c in r]


def _shadow(col, s, cx, cy, rx, ry):
    sc = s.get("shadow", "shadow")
    if sc is False:
        return []
    return [vc.Shape(vc.p_ellipse(cx, cy, rx, ry), fill=col(sc))]


def _poisson(rnd, box, spacing, count, tries=30):
    """Evenly spread points (no clumps, no grid)."""
    x0, y0, x1, y1 = box
    pts = []
    for _ in range(count * tries):
        if len(pts) >= count:
            break
        p = (rnd.uniform(x0, x1), rnd.uniform(y0, y1))
        if all((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 >= spacing * spacing for q in pts):
            pts.append(p)
    return pts


def _clip(nodes, paths):
    return vc.Group(nodes, clip=paths)


# ============================================================================= ground & foliage

@gen("ground")
def ground(s, col, ctx):
    """Ground fill in `box` with large soft patches of the `ramp` tones (painted variation, not noise)."""
    x0, y0, x1, y1 = s.get("box", [0, 0, 64, 64])
    ramp = _ramp(s, col, "ramp", ["g1", "g2", "g3"])
    base = ramp[int(s.get("base", len(ramp) // 2)) % len(ramp)]
    rnd = random.Random(s.get("seed", 1))
    patch = float(s.get("patch", 24))
    rect = vc.p_rect(x0, y0, x1, y1)
    out = [vc.Shape(rect, fill=base)]
    n = max(2, int((x1 - x0) * (y1 - y0) / (patch * patch) * 0.9))
    blobs = []
    for k in range(n):
        c = ramp[k % len(ramp)]
        if c == base:
            continue
        cx, cy = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
        r = patch * rnd.uniform(0.35, 0.7)
        blobs.append(vc.Shape(vc.p_blob(cx, cy, r, lobes=5, jitter=0.18, seed=rnd.randint(1, 9999),
                                        squash=rnd.uniform(0.55, 0.85)), fill=vc.mix(base, c, float(s.get("strength", 0.6)))))
    out.append(_clip(blobs, [rect]))
    return out


def _clump_list(cx, cy, r, rnd, n, squash=0.85, jitter=0.3):
    cl = []
    for k in range(n):
        a = rnd.uniform(0, 2 * math.pi)
        d = r * math.sqrt(rnd.uniform(0.05, 1)) * 0.62
        rr = r * rnd.uniform(0.32, 0.46) * (1 + rnd.uniform(-jitter, jitter) * 0.4)
        cl.append((cx + math.cos(a) * d, cy + math.sin(a) * d * squash, rr))
    cl.sort(key=lambda t: t[1])  # higher clumps first, lower ones overlap them
    return cl


def _foliage_nodes(cl, ramp, lx=-0.6, ly=-0.8, rnd=None, specks=0):
    """ramp: [rim/dark, shadow, body, light, (highlight)]."""
    dark, shade, body, light = ramp[0], ramp[1], ramp[2], ramp[3]
    hi = ramp[4] if len(ramp) > 4 else light
    union = [vc.p_ellipse(x, y, r) for x, y, r in cl]
    cx = sum(x for x, _, _ in cl) / len(cl)
    cy = sum(y for _, y, _ in cl) / len(cl)
    out = [vc.Shape(vc.p_ellipse(x, y, r + 0.7), fill=dark) for x, y, r in cl]  # silhouette rim
    for x, y, r in cl:
        facing = ((x - cx) * lx + (y - cy) * ly) / max(1e-6, math.hypot(x - cx, y - cy) or 1)
        tone = light if facing > 0.35 else (body if facing > -0.4 else shade)
        disc = vc.p_ellipse(x, y, r)
        out.append(vc.Shape(disc, fill=tone))
        out.append(_clip([vc.Shape(vc.p_ellipse(x - lx * r * 0.5, y - ly * r * 0.5, r * 0.85), fill=shade)], [disc]))
        if facing > 0.1:
            out.append(_clip([vc.Shape(vc.p_ellipse(x + lx * r * 0.35, y + ly * r * 0.4, r * 0.42, r * 0.3),
                                       fill=hi)], [disc]))
    if rnd and specks:
        dots = []
        for _ in range(specks):
            x, y, r = cl[rnd.randrange(len(cl))]
            dots.append(vc.Shape(vc.p_ellipse(x + rnd.uniform(-r, r) * 0.6, y + rnd.uniform(-r, r) * 0.6, 0.5),
                                 fill=hi))
        out.append(_clip(dots, union))
    return out


@gen("foliage")
def foliage(s, col, ctx):
    """Leafy mass of overlapping round clumps around `center` (radius `r`); `sway` shifts the top."""
    cx, cy = s.get("center", [16, 16])
    r = float(s.get("r", 10))
    rnd = random.Random(s.get("seed", 1))
    ramp = _ramp(s, col, "ramp", ["l0", "l1", "l2", "l3", "l4"])
    cl = _clump_list(cx, cy, r, rnd, int(s.get("density", max(5, int(r * 0.9)))), float(s.get("squash", 0.85)))
    nodes = _foliage_nodes(cl, ramp, rnd=rnd, specks=int(s.get("specks", 4)))
    sway = float(s.get("sway", 0))
    if sway:
        nodes = vc.transform_nodes(nodes, vc.around(cx, cy + r, vc.skew_x(-math.degrees(math.atan2(sway, 2 * r)))))
    return nodes


@gen("tree")
def tree(s, col, ctx):
    """Tree standing on `base` [x, y]: soft shadow, trunk with flared roots and bark shading, crown.
    kind: round (default), pine, bush. height = trunk + crown; r = crown radius."""
    bx, by = s.get("base", [16, 40])
    kind = s.get("kind", "round")
    r = float(s.get("r", 9))
    h = float(s.get("height", r * 3))
    rnd = random.Random(s.get("seed", 1))
    leaves = _ramp(s, col, "leaves", ["l0", "l1", "l2", "l3", "l4"])
    bark = _ramp(s, col, "bark", ["w0", "w1", "w2"])
    sway = float(s.get("sway", 0))
    out = _shadow(col, s, bx + r * 0.2, by, r * 1.05, r * 0.38)
    if kind == "pine":
        tw = r * 0.22
        out.append(vc.Shape(vc.p_rect(bx - tw, by - h * 0.25, bx + tw, by), fill=bark[1]))
        out.append(vc.Shape(vc.p_rect(bx, by - h * 0.25, bx + tw, by), fill=bark[0]))
        tiers = int(s.get("tiers", 4))
        crown = []
        for t in range(tiers):
            u = t / tiers
            top = by - h + h * 0.72 * u
            bot = top + h * 0.38
            half = r * (0.45 + 0.6 * (t + 1) / tiers)
            body = vc.p_polygon([(bx - half, bot), (bx - half * 0.5, bot - 1), (bx, bot + 0.6),
                                 (bx + half * 0.5, bot - 1), (bx + half, bot), (bx, top)])
            crown += [vc.Shape(body, fill=leaves[2]),
                      _clip([vc.Shape(vc.p_polygon([(bx, top), (bx + half * 1.2, bot + 1), (bx + half * 0.05, bot + 1)]),
                                      fill=leaves[1])], [body]),
                      _clip([vc.Shape(vc.p_polygon([(bx, top), (bx - half * 0.8, bot - 0.6), (bx - half * 0.4, bot - 1.2)]),
                                      fill=leaves[3])], [body]),
                      vc.Shape(vc.p_polygon([(bx - half, bot), (bx - half * 0.5, bot - 1), (bx, bot + 0.6),
                                             (bx + half * 0.5, bot - 1), (bx + half, bot), (bx + half, bot + 0.8),
                                             (bx - half, bot + 0.8)]), fill=leaves[0])]
        nodes = out + crown
        if sway:
            nodes = out + vc.transform_nodes(crown, vc.around(bx, by, vc.skew_x(-math.degrees(math.atan2(sway, h)))))
        return nodes
    crown_y = by - (r * 0.9 if kind == "bush" else h - r)
    if kind != "bush":
        tw = float(s.get("trunk_width", r * 0.28))
        trunk = vc.p_polygon([(bx - tw * 1.7, by), (bx - tw, by - 2), (bx - tw * 0.8, crown_y + r * 0.4),
                              (bx + tw * 0.8, crown_y + r * 0.4), (bx + tw, by - 2), (bx + tw * 1.7, by)])
        out += [vc.Shape(trunk, fill=bark[1]),
                _clip([vc.Shape(vc.p_rect(bx + tw * 0.15, crown_y, bx + tw * 2, by + 1), fill=bark[0])], [trunk]),
                _clip([vc.Shape(vc.p_rect(bx - tw * 0.75, crown_y, bx - tw * 0.35, by - 1), fill=bark[2])], [trunk])]
    cl = _clump_list(bx, crown_y, r, rnd, int(s.get("clumps", max(6, int(r * 0.9)))), float(s.get("squash", 0.85)))
    crown = _foliage_nodes(cl, leaves, rnd=rnd, specks=int(s.get("specks", 5)))
    if sway:
        crown = vc.transform_nodes(crown, vc.around(bx, by, vc.skew_x(-math.degrees(math.atan2(sway, h)))))
    return out + crown


# ============================================================================= rocks & surfaces

@gen("rock")
def rock(s, col, ctx):
    """Faceted boulder at `center`: irregular silhouette split into facets lit by their direction, creases,
    a lit rim and optional moss. ramp: [outline, dark, mid, light, (highlight)]."""
    cx, cy = s.get("center", [16, 16])
    r = float(s.get("r", 8))
    sq = float(s.get("squash", 0.75))
    rnd = random.Random(s.get("seed", 1))
    ramp = _ramp(s, col, "ramp", ["s0", "s1", "s2", "s3", "s4"])
    n = int(s.get("facets", 7))
    pts = []
    for k in range(n):
        a = 2 * math.pi * k / n + rnd.uniform(-0.2, 0.2)
        rr = r * rnd.uniform(0.78, 1.0)
        y = math.sin(a) * rr * sq
        pts.append((cx + math.cos(a) * rr, cy + min(y, r * sq * 0.55)))
    body = vc.p_rounded_polygon(pts, r * 0.12)
    top = (cx - r * 0.12, cy - r * sq * 0.35)
    out = _shadow(col, s, cx + r * 0.15, cy + r * sq * 0.55, r * 1.1, r * 0.32)
    out.append(vc.Shape(vc.p_rounded_polygon([(x + (x - cx) * 0.08, y + (y - cy) * 0.08) for x, y in pts], r * 0.14),
                        fill=ramp[0]))
    out.append(vc.Shape(body, fill=ramp[2]))
    facets = []
    for k in range(n):
        a, b = pts[k], pts[(k + 1) % n]
        mx, my = (a[0] + b[0]) / 2 - cx, (a[1] + b[1]) / 2 - cy
        lit = (-mx * 0.6 - my * 0.8) / max(1e-6, math.hypot(mx, my))
        tone = ramp[3] if lit > 0.3 else (ramp[2] if lit > -0.3 else ramp[1])
        facets.append(vc.Shape(vc.p_polygon([top, a, b]), fill=tone))
        facets.append(vc.Shape([("M", top[0], top[1]), ("L", a[0], a[1])], stroke=ramp[1], width=0.35))
    facets.append(vc.Shape(vc.p_polygon([top, (top[0] - r * 0.3, top[1] + r * 0.05), (top[0], top[1] - r * 0.2)]),
                           fill=ramp[4] if len(ramp) > 4 else ramp[3]))
    if s.get("moss"):
        mc = col(s["moss"]) if isinstance(s["moss"], str) else col("g2")
        facets.append(vc.Shape(vc.p_blob(cx - r * 0.2, cy - r * sq * 0.6, r * 0.5, lobes=4, jitter=0.3,
                                         seed=rnd.randint(1, 99), squash=0.45), fill=mc))
    if s.get("cracks"):
        x, y = cx + r * 0.2, cy - r * sq * 0.2
        facets.append(vc.Shape([("M", x, y), ("L", x + r * 0.15, y + r * 0.25), ("L", x + r * 0.05, y + r * 0.45)],
                               stroke=ramp[0], width=0.4))
    out.append(_clip(facets, [body]))
    return out


def _bevel_block(x0, y0, x1, y1, ramp, rnd, chip=0.0):
    dark, mid, light = ramp[0], ramp[1], ramp[2]
    alt = ramp[3] if len(ramp) > 3 else mid
    b = min(x1 - x0, y1 - y0) * 0.18
    face = alt if rnd.random() < 0.3 else mid
    blk = vc.p_roundrect(x0, y0, x1, y1, b * 0.8)
    out = [vc.Shape(blk, fill=face),
           _clip([vc.Shape(vc.p_polygon([(x0, y0), (x1, y0), (x1 - b, y0 + b), (x0 + b, y0 + b), (x0 + b, y1 - b),
                                         (x0, y1)]), fill=light),
                  vc.Shape(vc.p_polygon([(x1, y0), (x1, y1), (x0, y1), (x0 + b, y1 - b), (x1 - b, y1 - b),
                                         (x1 - b, y0 + b)]), fill=dark)], [blk])]
    if chip and rnd.random() < chip:
        cx = rnd.choice([x0 + b, x1 - b])
        out.append(vc.Shape(vc.p_polygon([(cx - b, y0), (cx + b, y0), (cx, y0 + b * 1.6)]), fill=dark))
    return out


@gen("masonry")
def masonry(s, col, ctx):
    """Surfaces in `box`. kind: bricks | blocks (running bond), flagstone, cobble, planks (`dir` h|v),
    shingles. ramp: [dark, mid, light, (alt mid)]; size: [w, h] of one unit; mortar: colour or null."""
    x0, y0, x1, y1 = s.get("box", [0, 0, 32, 32])
    kind = s.get("kind", "bricks")
    rnd = random.Random(s.get("seed", 1))
    defaults = {"planks": ["w0", "w1", "w2", "w3"], "shingles": ["r0", "r1", "r2", "r3"]}
    ramp = _ramp(s, col, "ramp", defaults.get(kind, ["s1", "s2", "s3", "s2"]))
    uw, uh = s.get("size", [8, 4] if kind in ("bricks", "blocks") else [6, 6])
    rect = vc.p_rect(x0, y0, x1, y1)
    mortar = s.get("mortar", "s0" if kind not in ("planks", "shingles") else None)
    out = [vc.Shape(rect, fill=col(mortar))] if mortar else []
    gap = float(s.get("gap", 0.6))
    missing = float(s.get("missing", 0))
    tiles = []
    if kind in ("bricks", "blocks", "shingles"):
        row, y = 0, y0
        while y < y1:
            off = (uw / 2) * (row % 2)
            x = x0 - off
            while x < x1:
                if kind == "shingles":
                    tone = ramp[-1] if rnd.random() < 0.12 else ramp[1]
                    tiles.append((row, [vc.Shape(vc.p_rect(x, y, x + uw, y + uh * 1.25), fill=tone),
                                        vc.Shape(vc.p_rect(x, y, x + uw, y + uh * 0.22), fill=ramp[2]),
                                        vc.Shape(vc.p_rect(x + uw - 0.45, y, x + uw, y + uh * 1.25), fill=ramp[0]),
                                        vc.Shape(vc.p_rect(x, y + uh * 0.95, x + uw, y + uh * 1.25), fill=ramp[0])]))
                elif rnd.random() >= missing:
                    tiles += _bevel_block(x + gap / 2, y + gap / 2, x + uw - gap / 2, y + uh - gap / 2, ramp, rnd,
                                          float(s.get("chip", 0.15)))
                x += uw
            y += uh
            row += 1
        if kind == "shingles":  # each upper course overlaps the one below it
            tiles = [nd for _, nds in sorted(tiles, key=lambda t: -t[0]) for nd in nds]
    elif kind in ("flagstone", "cobble"):
        y, row = y0, 0
        while y < y1:
            x = x0 + (rnd.uniform(0, uw / 3) if kind == "cobble" else 0)
            while x < x1:
                if rnd.random() >= missing:
                    j = uw * 0.12 if kind == "cobble" else 0
                    w_ = uw * (rnd.uniform(0.75, 1.0) if kind == "cobble" else 1)
                    tiles += _bevel_block(x + gap / 2 + rnd.uniform(-j, j), y + gap / 2 + rnd.uniform(-j, j),
                                          x + w_ - gap / 2, y + uh - gap / 2, ramp, rnd)
                x += uw
            y += uh
            row += 1
    elif kind == "planks":
        vertical = s.get("dir", "h") == "v"
        n = int(((x1 - x0) if vertical else (y1 - y0)) / (uw if vertical else uh)) + 1
        for k in range(n):
            if vertical:
                a0, a1 = x0 + k * uw, x0 + (k + 1) * uw
                tiles += [vc.Shape(vc.p_rect(a0, y0, a1, y1), fill=ramp[1] if k % 3 else ramp[-1]),
                          vc.Shape(vc.p_rect(a0, y0, a0 + 0.5, y1), fill=ramp[2]),
                          vc.Shape(vc.p_rect(a1 - 0.5, y0, a1, y1), fill=ramp[0])]
                gy = rnd.uniform(y0, y1)
                tiles.append(vc.Shape([("M", a0 + uw * 0.4, gy), ("L", a0 + uw * 0.5, gy + uh * 1.5)],
                                      stroke=ramp[0], width=0.3))
            else:
                a0, a1 = y0 + k * uh, y0 + (k + 1) * uh
                tiles += [vc.Shape(vc.p_rect(x0, a0, x1, a1), fill=ramp[1] if k % 3 else ramp[-1]),
                          vc.Shape(vc.p_rect(x0, a0, x1, a0 + 0.5), fill=ramp[2]),
                          vc.Shape(vc.p_rect(x0, a1 - 0.5, x1, a1), fill=ramp[0])]
                seam = x0 + rnd.uniform(0.2, 0.8) * (x1 - x0)
                tiles.append(vc.Shape(vc.p_rect(seam, a0, seam + 0.5, a1), fill=ramp[0]))
                if s.get("nails", True):
                    for nx in (seam - 1.2, seam + 1.7):
                        tiles.append(vc.Shape(vc.p_ellipse(nx, (a0 + a1) / 2, 0.35), fill=col("m1")))
    else:
        raise VF.SpecError(f"{ctx}: masonry 'kind' must be bricks, blocks, flagstone, cobble, planks or shingles")
    if s.get("moss"):
        mc = col(s["moss"] if isinstance(s["moss"], str) else "g2")
        for _ in range(max(1, int((x1 - x0) / 24))):
            tiles.append(vc.Shape(vc.p_blob(rnd.uniform(x0, x1), rnd.choice([y0, y1]), uh * 1.1, lobes=4, jitter=0.3,
                                            seed=rnd.randint(1, 999), squash=0.5), fill=mc))
    out.append(_clip(tiles, [rect]))
    return out


# ============================================================================= small details

@gen("decor")
def decor(s, col, ctx):
    """Details spread evenly in `box`: tuft, flower, pebble, sparkle. colors: dark -> light."""
    box = s.get("box", [0, 0, 64, 64])
    kind = s.get("kind", "tuft")
    rnd = random.Random(s.get("seed", 1))
    dflt = {"tuft": ["g1", "g3"], "flower": ["o2", "wh"], "pebble": ["s1", "s3"], "sparkle": ["a2", "wh"]}
    cols = [col(c) for c in s.get("colors", dflt.get(kind, ["g1", "g3"]))]
    out = []
    for x, y in _poisson(rnd, box, float(s.get("spacing", 8)), int(s.get("count", 20))):
        sz = float(s.get("size", 1))
        if kind == "tuft":
            out.append(vc.Shape(vc.p_polygon([(x - 1.6 * sz, y), (x - 1.1 * sz, y - 2.2 * sz), (x - 0.4 * sz, y - 0.6 * sz),
                                              (x + 0.1 * sz, y - 2.8 * sz), (x + 0.6 * sz, y - 0.6 * sz),
                                              (x + 1.3 * sz, y - 2 * sz), (x + 1.6 * sz, y)]), fill=cols[0]))
            out.append(vc.Shape(vc.p_polygon([(x - 0.3 * sz, y - 0.2), (x + 0.1 * sz, y - 2.8 * sz), (x + 0.5 * sz, y - 0.2)]),
                                fill=cols[-1]))
        elif kind == "flower":
            for k in range(rnd.randint(2, 3)):
                fx, fy = x + rnd.uniform(-1.5, 1.5) * sz, y + rnd.uniform(-1, 1) * sz
                out.append(vc.Shape(vc.p_ellipse(fx, fy, 0.85 * sz), fill=cols[k % len(cols)]))
                out.append(vc.Shape(vc.p_ellipse(fx, fy, 0.35 * sz), fill=col("o2") if cols[k % len(cols)] != col("o2")
                                    else col("wh")))
        elif kind == "pebble":
            out.append(vc.Shape(vc.p_ellipse(x, y + 0.3, 1.2 * sz, 0.5 * sz), fill=col("shadow")))
            out.append(vc.Shape(vc.p_ellipse(x, y, 1.1 * sz, 0.75 * sz), fill=cols[0]))
            out.append(vc.Shape(vc.p_ellipse(x - 0.3 * sz, y - 0.25 * sz, 0.5 * sz, 0.3 * sz), fill=cols[-1]))
        elif kind == "sparkle":
            out.append(vc.Shape(vc.p_star(x, y, 1.6 * sz, 0.4 * sz, points=4, rot=0), fill=cols[-1]))
        else:
            raise VF.SpecError(f"{ctx}: decor 'kind' must be tuft, flower, pebble or sparkle")
    return out


@gen("window")
def window(s, col, ctx):
    """Window in `box`: ink outline, wooden frame, glass with a diagonal glint, cross mullion, sill.
    `lit`: true for a warm lit window at night."""
    x0, y0, x1, y1 = s.get("box", [0, 0, 8, 8])
    wood = _ramp(s, col, "wood", ["w1", "w2", "w3"])
    glass = _ramp(s, col, "glass", ["o1", "o2"] if s.get("lit") else ["a0", "a2"])
    f = min(x1 - x0, y1 - y0) * 0.14
    gx0, gy0, gx1, gy1 = x0 + f, y0 + f, x1 - f, y1 - f
    pane = vc.p_rect(gx0, gy0, gx1, gy1)
    arch = vc.p_roundrect(x0, y0, x1, y1, (x1 - x0) / 2) if s.get("arch") else vc.p_rect(x0, y0, x1, y1)
    out = [vc.Shape(vc.p_rect(x0 - 0.5, y0 - 0.5, x1 + 0.5, y1 + 0.5) if not s.get("arch") else
                    vc.p_roundrect(x0 - 0.5, y0 - 0.5, x1 + 0.5, y1 + 0.5, (x1 - x0) / 2 + 0.5), fill=col("ink")),
           vc.Shape(arch, fill=wood[1]),
           vc.Shape(pane, fill=vc.Linear(gx0, gy0, gx1, gy1, [(0, glass[1]), (1, glass[0])])),
           _clip([vc.Shape(vc.p_polygon([(gx0, gy1 - (gy1 - gy0) * 0.45), (gx0 + (gx1 - gx0) * 0.45, gy0),
                                          (gx0 + (gx1 - gx0) * 0.65, gy0), (gx0, gy1 - (gy1 - gy0) * 0.2)]),
                           fill=vc.with_alpha(col("wh"), 0.55))], [pane]),
           vc.Shape(vc.p_rect((x0 + x1) / 2 - f * 0.4, gy0, (x0 + x1) / 2 + f * 0.4, gy1), fill=wood[0]),
           vc.Shape(vc.p_rect(gx0, (y0 + y1) / 2 - f * 0.4, gx1, (y0 + y1) / 2 + f * 0.4), fill=wood[0]),
           vc.Shape(vc.p_rect(x0 - f, y1 - f * 0.2, x1 + f, y1 + f), fill=wood[2]),
           vc.Shape(vc.p_rect(x0 - f, y1 + f * 0.6, x1 + f, y1 + f), fill=wood[0])]
    return out


@gen("door")
def door(s, col, ctx):
    """Plank door in `box` with frame, iron hinges and a knob; `arch` rounds the top; `open` 0..1 swings it."""
    x0, y0, x1, y1 = s.get("box", [0, 0, 8, 12])
    wood = _ramp(s, col, "wood", ["w0", "w1", "w2"])
    metal = _ramp(s, col, "metal", ["m0", "m2"])
    w = x1 - x0
    r = w / 2 if s.get("arch") else w * 0.08
    frame = vc.p_roundrect(x0 - 0.8, y0 - 0.8, x1 + 0.8, y1, r + 0.8)
    leaf = vc.p_roundrect(x0, y0, x1, y1, r)
    out = [vc.Shape(frame, fill=col("ink")), vc.Shape(vc.p_roundrect(x0 - 0.3, y0 - 0.3, x1 + 0.3, y1, r + 0.3),
                                                      fill=wood[0])]
    opened = float(s.get("open", 0))
    if opened > 0:
        out.append(vc.Shape(leaf, fill=col("ink")))
        x1 = x0 + w * (1 - 0.85 * opened)
        leaf = vc.p_roundrect(x0, y0, x1, y1, r * (1 - opened))
    boards = []
    n = max(2, int(w / 2.4))
    for k in range(n):
        a = x0 + (x1 - x0) * k / n
        boards += [vc.Shape(vc.p_rect(a, y0, a + (x1 - x0) / n, y1), fill=wood[1] if k % 2 else wood[2]),
                   vc.Shape(vc.p_rect(a, y0, a + 0.3, y1), fill=wood[0])]
    for hy in (y0 + (y1 - y0) * 0.28, y1 - (y1 - y0) * 0.22):
        boards += [vc.Shape(vc.p_rect(x0, hy, x0 + (x1 - x0) * 0.55, hy + 0.9), fill=metal[0]),
                   vc.Shape(vc.p_rect(x0, hy, x0 + (x1 - x0) * 0.55, hy + 0.3), fill=metal[1])]
    out.append(_clip(boards, [leaf]))
    if s.get("knob", True):
        kx, ky = x1 - (x1 - x0) * 0.22, (y0 + y1) / 2 + (y1 - y0) * 0.08
        out += [vc.Shape(vc.p_ellipse(kx, ky, 0.7), fill=metal[0]), vc.Shape(vc.p_ellipse(kx - 0.2, ky - 0.2, 0.3),
                                                                             fill=col("o2"))]
    return out


@gen("water")
def water(s, col, ctx):
    """Pond / pool from above in `box` (shape pond|rect): deep colour toward the middle, dark band under the
    far bank, light foam on the near shore, ripple glints that slide with `phase` (animate 0..1 for a loop).
    ramp: [deep, mid, light, foam]; bank: colour of the ground lip."""
    x0, y0, x1, y1 = s.get("box", [0, 0, 48, 32])
    ramp = _ramp(s, col, "ramp", ["a0", "a1", "a2", "a3"])
    rnd = random.Random(s.get("seed", 1))
    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    if s.get("shape", "pond") == "rect":
        body = vc.p_roundrect(x0, y0, x1, y1, min(rx, ry) * 0.15)
        lip = vc.p_roundrect(x0 - 1.2, y0 - 1.2, x1 + 1.2, y1 + 1.6, min(rx, ry) * 0.15 + 1.2)
    else:
        body = vc.p_blob(cx, cy, rx, lobes=int(s.get("lobes", 4)), jitter=float(s.get("jitter", 0.06)),
                         seed=s.get("seed", 1), squash=ry / rx)
        lip = vc.p_blob(cx, cy + 0.6, rx + 1.4, lobes=int(s.get("lobes", 4)), jitter=float(s.get("jitter", 0.06)),
                        seed=s.get("seed", 1), squash=(ry + 1.6) / (rx + 1.4))
    out = []
    if s.get("bank", "d1"):
        out.append(vc.Shape(lip, fill=col(s.get("bank", "d1"))))
    out.append(vc.Shape(body, fill=vc.Radial(cx, cy + ry * 0.1, rx, ry, [(0, ramp[0]), (0.7, ramp[1]), (1, ramp[2])])))
    inner = [vc.Shape(vc.p_ellipse(cx, y0 - ry * 0.55, rx * 1.3, ry * 0.75), fill=vc.with_alpha(ramp[0], 0.55)),
             vc.Shape(vc.p_ellipse(cx, y1 + ry * 0.62, rx * 1.2, ry * 0.75), fill=None, stroke=ramp[3], width=0.9)]
    phase = float(s.get("phase", 0)) % 1.0
    for k in range(int(s.get("ripples", 6))):
        bx = rnd.uniform(x0 + rx * 0.3, x1 - rx * 0.3)
        by = rnd.uniform(y0 + ry * 0.35, y1 - ry * 0.3)
        L = rnd.uniform(2.5, 5)
        dx = math.sin(2 * math.pi * (phase + k / 6)) * 1.6
        a = 0.35 + 0.45 * (0.5 + 0.5 * math.cos(2 * math.pi * (phase + k / 3)))
        inner.append(vc.Shape([("M", bx + dx, by), ("L", bx + dx + L, by)], stroke=vc.with_alpha(ramp[3], a), width=0.6))
    out.append(_clip(inner, [body]))
    return out


@gen("fence")
def fence(s, col, ctx):
    """Fence from `start` [x, y] (bottom of the first post) along +x for `length`.
    kind: picket, rail, stone. wood: [dark, mid, light]."""
    sx, sy = s.get("start", [0, 16])
    L = float(s.get("length", 32))
    kind = s.get("kind", "rail")
    h = float(s.get("height", 8))
    sp = float(s.get("spacing", 8 if kind == "rail" else 3))
    wood = _ramp(s, col, "wood", ["w0", "w1", "w2"])
    stone = _ramp(s, col, "stone", ["s1", "s2", "s3"])
    ink = col(s.get("outline", "ink"))
    out = []
    if s.get("shadow", "shadow"):
        out.append(vc.Shape(vc.p_rect(sx, sy - 0.6, sx + L + 1, sy + 1.4), fill=col(s.get("shadow", "shadow"))))
    if kind == "stone":
        out.append(vc.Shape(vc.p_roundrect(sx - 0.5, sy - h - 0.5, sx + L + 0.5, sy + 0.5, 1.2), fill=ink))
        rnd = random.Random(s.get("seed", 1))
        x = sx
        row_h = h / 2
        for row in range(2):
            x = sx - (2 if row else 0)
            while x < sx + L:
                w_ = rnd.uniform(3, 5)
                out += _bevel_block(max(sx, x) + 0.2, sy - h + row * row_h + 0.2, min(sx + L, x + w_) - 0.2,
                                    sy - h + (row + 1) * row_h - 0.2, stone, rnd)
                x += w_
        out.append(vc.Shape(vc.p_roundrect(sx - 0.8, sy - h - 1.4, sx + L + 0.8, sy - h + 0.4, 0.8), fill=stone[2]))
        return out
    posts = [sx + k * sp for k in range(int(L / sp) + 1)]
    if kind == "rail":
        for ry in (sy - h * 0.75, sy - h * 0.35):
            out += [vc.Shape(vc.p_rect(sx, ry - 0.9, sx + L, ry + 0.9), fill=ink),
                    vc.Shape(vc.p_rect(sx, ry - 0.6, sx + L, ry + 0.6), fill=wood[1]),
                    vc.Shape(vc.p_rect(sx, ry - 0.6, sx + L, ry - 0.2), fill=wood[2])]
        for x in posts:
            out += [vc.Shape(vc.p_roundrect(x - 1.2, sy - h - 0.4, x + 1.2, sy + 0.4, 0.5), fill=ink),
                    vc.Shape(vc.p_rect(x - 0.9, sy - h, x + 0.9, sy), fill=wood[1]),
                    vc.Shape(vc.p_rect(x - 0.9, sy - h, x - 0.3, sy), fill=wood[2]),
                    vc.Shape(vc.p_rect(x + 0.4, sy - h, x + 0.9, sy), fill=wood[0])]
    else:  # picket
        out.append(vc.Shape(vc.p_rect(sx, sy - h * 0.6, sx + L, sy - h * 0.45), fill=wood[0]))
        for x in posts:
            out += [vc.Shape(vc.p_polygon([(x - 1.1, sy + 0.4), (x - 1.1, sy - h + 1), (x, sy - h - 0.6),
                                           (x + 1.1, sy - h + 1), (x + 1.1, sy + 0.4)]), fill=ink),
                    vc.Shape(vc.p_polygon([(x - 0.8, sy), (x - 0.8, sy - h + 1), (x, sy - h), (x + 0.8, sy - h + 1),
                                           (x + 0.8, sy)]), fill=wood[2]),
                    vc.Shape(vc.p_rect(x + 0.2, sy - h + 1, x + 0.8, sy), fill=wood[1])]
    return out


@gen("crops")
def crops(s, col, ctx):
    """Tilled field in `box`: soil furrows and a plant every `spacing`. plant: sprout, leafy, wheat, carrot,
    pumpkin, flower. soil: [dark, mid, light]; colors: plant colours dark -> light (+ fruit); `sway` bends them."""
    x0, y0, x1, y1 = s.get("box", [0, 0, 48, 32])
    soil = _ramp(s, col, "soil", ["d0", "d1", "d2"])
    plant = s.get("plant", "sprout")
    dflt = {"pumpkin": ["l1", "l3", "o0", "o1", "o2"], "carrot": ["l1", "l3", "k1"], "wheat": ["o0", "o1", "o2"],
            "flower": ["l1", "l3", "c2", "wh"]}
    cols = [col(c) for c in s.get("colors", dflt.get(plant, ["l1", "l2", "l3"]))]
    row = float(s.get("row", 6))
    sp = float(s.get("spacing", 5))
    sway = float(s.get("sway", 0))
    rnd = random.Random(s.get("seed", 1))
    rect = vc.p_roundrect(x0, y0, x1, y1, 1.2)
    out = [vc.Shape(vc.p_roundrect(x0 - 0.8, y0 - 0.8, x1 + 0.8, y1 + 0.8, 1.8), fill=soil[0]),
           vc.Shape(rect, fill=soil[1])]
    furrows, plants = [], []
    y = y0 + row / 2
    while y < y1:
        furrows += [vc.Shape(vc.p_rect(x0, y - row * 0.18, x1, y + row * 0.18), fill=soil[2]),
                    vc.Shape(vc.p_rect(x0, y + row * 0.18, x1, y + row * 0.3), fill=soil[0])]
        x = x0 + sp / 2
        while x < x1:
            px, py = x + rnd.uniform(-0.4, 0.4), y + row * 0.15
            b = sway * rnd.uniform(0.7, 1)
            if plant == "wheat":
                for k in (-1, 0, 1):
                    tx = px + k * 0.9 + b
                    plants += [vc.Shape([("M", px + k * 0.6, py), ("Q", px + k * 0.7, py - 2.5, tx, py - 4.5)],
                                        stroke=cols[0], width=0.45),
                               vc.Shape(vc.p_ellipse(tx, py - 5, 0.55, 1.2), fill=cols[2 if k else 1])]
            elif plant == "pumpkin":
                plants += [vc.Shape(vc.p_ellipse(px - 1.2 + b * 0.3, py - 1.6, 1.4, 0.8), fill=cols[0]),
                           vc.Shape(vc.p_ellipse(px + 0.6, py - 0.9, 1.7, 1.3), fill=cols[3]),
                           vc.Shape(vc.p_ellipse(px + 0.2, py - 1.3, 0.6, 0.4), fill=cols[4]),
                           vc.Shape(vc.p_rect(px + 0.4, py - 2.6, px + 0.8, py - 2), fill=cols[0])]
            elif plant == "carrot":
                plants += [vc.Shape(vc.p_polygon([(px - 0.6, py - 0.3), (px + 0.6, py - 0.3), (px, py + 0.6)]), fill=cols[2])]
                for k in (-1, 0, 1):
                    plants.append(vc.Shape(vc.p_ellipse(px + k * 0.7 + b * 0.5, py - 1.8, 0.45, 1.3), fill=cols[1 if k else 0]))
            elif plant == "flower":
                plants += [vc.Shape([("M", px, py), ("L", px + b, py - 3)], stroke=cols[0], width=0.4),
                           vc.Shape(vc.p_ellipse(px + b, py - 3.4, 1.1), fill=cols[2]),
                           vc.Shape(vc.p_ellipse(px + b, py - 3.4, 0.45), fill=cols[3])]
            elif plant == "leafy":
                for k, a in enumerate((200, 270, 340)):
                    ra = math.radians(a)
                    plants.append(vc.Shape(vc.p_ellipse(px + math.cos(ra) * 1.1 + b * 0.3, py - 1.2 + math.sin(ra) * 0.8,
                                                        1.2, 0.9), fill=cols[0]))
                plants.append(vc.Shape(vc.p_ellipse(px, py - 1.4, 1.1, 0.9), fill=cols[-1]))
            else:  # sprout
                plants += [vc.Shape(vc.p_ellipse(px - 0.7 + b, py - 1.3, 0.8, 0.45), fill=cols[0]),
                           vc.Shape(vc.p_ellipse(px + 0.7 + b, py - 1.5, 0.8, 0.45), fill=cols[-1]),
                           vc.Shape([("M", px, py), ("L", px + b, py - 1.2)], stroke=cols[0], width=0.35)]
            x += sp
        y += row
    out.append(_clip(furrows, [rect]))
    return out + plants


@gen("building")
def building(s, col, ctx):
    """3/4 top-down house in `box`: shingled roof with a lit ridge and dark eaves, optional chimney (with
    `smoke` 0..1 animatable), front wall (planks, blocks or timber) on a stone footing, windows, a door,
    soft shadow. roof/wall/wood/stone are ramps."""
    x0, y0, x1, y1 = s.get("box", [0, 0, 48, 40])
    roof = _ramp(s, col, "roof", ["r0", "r1", "r2", "r3"])
    wall_kind = s.get("wall_kind", "planks")
    wall = _ramp(s, col, "wall", ["n0", "n1", "n2"] if wall_kind == "timber" else
                 (["w0", "w1", "w2", "w3"] if wall_kind == "planks" else ["s1", "s2", "s3"]))
    wood = _ramp(s, col, "wood", ["w0", "w1", "w2"])
    stone = _ramp(s, col, "stone", ["s1", "s2", "s3"])
    ink = col(s.get("outline", "ink"))
    rh = float(s.get("roof_height", (y1 - y0) * 0.55))
    ry = y0 + rh
    fy = y1 - 2.5
    out = []
    if s.get("shadow", "shadow"):
        out.append(vc.Shape(vc.p_roundrect(x0 + 2, y0 + 4, x1 + 3, y1 + 1.6, 3), fill=col(s.get("shadow", "shadow"))))
    # wall
    out.append(vc.Shape(vc.p_rect(x0 + 1.2, ry - 1, x1 - 1.2, y1 + 0.5), fill=ink))
    wrect = vc.p_rect(x0 + 1.8, ry, x1 - 1.8, fy)
    mk = {"planks": "planks", "blocks": "blocks", "bricks": "bricks", "timber": None}[wall_kind]
    if mk:
        out += masonry({"box": [x0 + 1.8, ry, x1 - 1.8, fy], "kind": mk, "ramp": [vc.to_hex(c) for c in wall],
                        "size": [5, 2.5] if mk == "planks" else [5, 3], "seed": s.get("seed", 1), "nails": False}, col, ctx)
    else:
        out.append(vc.Shape(wrect, fill=wall[2]))
        beams = [vc.Shape(vc.p_rect(x0 + 1.8, ry, x1 - 1.8, ry + 1), fill=wood[0])]
        bs = float(s.get("beam_spacing", 10))
        x = x0 + 1.8
        while x < x1 - 2:
            beams.append(vc.Shape(vc.p_rect(x, ry, x + 1.1, fy), fill=wood[1]))
            x += bs
        beams.append(vc.Shape(vc.p_rect(x1 - 2.9, ry, x1 - 1.8, fy), fill=wood[1]))
        out.append(_clip(beams, [wrect]))
    out.append(_clip([vc.Shape(vc.p_rect(x1 - 7, ry, x1, fy), fill=vc.with_alpha(ink, 0.18))], [wrect]))
    out += masonry({"box": [x0 + 1.8, fy, x1 - 1.8, y1], "kind": "blocks", "ramp": [vc.to_hex(c) for c in stone],
                    "size": [4, 2.5], "seed": 3}, col, ctx)
    # door and windows
    dw = float(s.get("door_width", 7))
    dx = float(s.get("door_at", (x0 + x1) / 2 - dw / 2))
    out += door({"box": [dx, fy - (fy - ry) * 0.78, dx + dw, fy], "arch": s.get("arch", True),
                 "open": s.get("door_open", 0)}, col, ctx)
    for wx in s.get("windows", [x0 + (x1 - x0) * 0.2, x1 - (x1 - x0) * 0.2 - 6]):
        out += window({"box": [wx, ry + (fy - ry) * 0.25, wx + 6, ry + (fy - ry) * 0.25 + 5], "lit": s.get("lit")},
                      col, ctx)
    # roof
    if s.get("chimney"):
        cxp = float(s["chimney"]) if isinstance(s["chimney"], (int, float)) and s["chimney"] is not True else x1 - (x1 - x0) * 0.28
        out += [vc.Shape(vc.p_rect(cxp - 2.6, y0 - 4.5, cxp + 2.6, y0 + rh * 0.5), fill=ink),
                vc.Shape(vc.p_rect(cxp - 2, y0 - 4, cxp + 2, y0 + rh * 0.5), fill=stone[1]),
                vc.Shape(vc.p_rect(cxp - 2, y0 - 4, cxp - 0.8, y0 + rh * 0.5), fill=stone[2]),
                vc.Shape(vc.p_rect(cxp - 2.8, y0 - 5, cxp + 2.8, y0 - 3.8), fill=stone[0])]
        sm = s.get("smoke")
        if sm is not None:
            t = float(sm) % 1.0
            for k in range(3):
                u = (t + k / 3) % 1.0
                out.append(vc.Shape(vc.p_ellipse(cxp + math.sin(u * 5) * 1.5 + u * 3, y0 - 6 - u * 10, 1.4 + u * 2),
                                    fill=vc.with_alpha(col("n2"), 0.7 * (1 - u))))
    rr = vc.p_polygon([(x0 - 1, ry + 0.5), (x0 + 2, y0), (x1 - 2, y0), (x1 + 1, ry + 0.5)])
    out.append(vc.Shape(vc.p_polygon([(x0 - 1.8, ry + 1.2), (x0 + 1.5, y0 - 0.8), (x1 - 1.5, y0 - 0.8), (x1 + 1.8, ry + 1.2)]),
                        fill=ink))
    out += [vc.Shape(rr, fill=roof[1])]
    tiles = masonry({"box": [x0 - 1, y0, x1 + 1, ry + 0.5], "kind": "shingles", "ramp": [vc.to_hex(c) for c in roof],
                     "size": [float(s.get("tile", 4)), 2.4], "seed": s.get("seed", 1)}, col, ctx)
    out.append(_clip(tiles + [vc.Shape(vc.p_rect(x0 - 1, y0, x1 + 1, y0 + 1.6), fill=roof[3]),
                              vc.Shape(vc.p_rect(x0 - 1, ry - 1, x1 + 1, ry + 0.6), fill=roof[0]),
                              vc.Shape(vc.p_polygon([(x0 - 1, ry + 0.5), (x0 + 2, y0), (x0 + 3.5, y0), (x0 + 0.5, ry + 0.5)]),
                                       fill=roof[3]),
                              vc.Shape(vc.p_polygon([(x1 + 1, ry + 0.5), (x1 - 2, y0), (x1 - 3.5, y0), (x1 - 0.5, ry + 0.5)]),
                                       fill=roof[0])], [rr]))
    return out


@gen("prop")
def prop(s, col, ctx):
    """Prop standing on `at` [x, y]: barrel, crate, pot, sack, lamp (lit 0..1 animatable), sign, well, stump.
    Every prop has an ink outline and a soft shadow; `size` scales it."""
    x, y = s.get("at", [8, 16])
    k = s.get("kind", "barrel")
    z = float(s.get("size", 1))
    ink = col(s.get("outline", "ink"))
    W = lambda i: col(["w0", "w1", "w2", "w3"][i])  # noqa: E731
    M = lambda i: col(["m0", "m1", "m2", "m3"][i])  # noqa: E731
    out = _shadow(col, s, x + 0.6 * z, y, 5 * z, 1.6 * z)

    def R(a, b, c, d, f, r=0):
        return vc.Shape(vc.p_roundrect(x + a * z, y + b * z, x + c * z, y + d * z, r * z), fill=f)
    if k == "barrel":
        body = vc.p_roundrect(x - 4 * z, y - 10 * z, x + 4 * z, y, 2.2 * z)
        out += [R(-4.6, -10.6, 4.6, 0.6, ink, 2.6), vc.Shape(body, fill=W(2)),
                _clip([R(1.2, -11, 5, 1, W(1)), R(-3.6, -11, -2.2, 1, W(3)), R(-5, -8.4, 5, -7.2, M(1)),
                       R(-5, -3, 5, -1.8, M(1)), R(-5, -8.4, 5, -8, M(3)), R(-5, -3, 5, -2.6, M(3))], [body]),
                vc.Shape(vc.p_ellipse(x, y - 9.6 * z, 3.4 * z, 1.1 * z), fill=W(1))]
    elif k == "crate":
        out += [R(-5.6, -10.6, 5.6, 0.6, ink, 0.6), R(-5, -10, 5, 0, W(2)), R(-5, -10, 5, -9, W(3)),
                R(-5, -1, 5, 0, W(1)), R(3.6, -10, 5, 0, W(1)), R(-5, -10, -3.6, 0, W(3)),
                vc.Shape(vc.p_polygon([(x - 3.6 * z, y - 1 * z), (x - 2.4 * z, y - 1 * z), (x + 3.6 * z, y - 8 * z),
                                       (x + 3.6 * z, y - 9 * z), (x + 2.4 * z, y - 9 * z), (x - 3.6 * z, y - 2 * z)]),
                         fill=W(1))]
    elif k == "pot":
        body = vc.p_blob(x, y - 4 * z, 4.2 * z, lobes=3, jitter=0.02, seed=1, squash=0.95)
        out += [vc.Shape(vc.p_ellipse(x, y - 4 * z, 4.8 * z, 4.6 * z), fill=ink), vc.Shape(body, fill=col("k1")),
                _clip([vc.Shape(vc.p_ellipse(x + 2 * z, y - 2.6 * z, 3.4 * z), fill=col("k0")),
                       vc.Shape(vc.p_ellipse(x - 1.8 * z, y - 6 * z, 1.2 * z, 0.8 * z), fill=col("k2"))], [body]),
                R(-2.6, -9.4, 2.6, -7.6, ink, 0.8), R(-2.2, -9, 2.2, -8, col("k2"), 0.5)]
    elif k == "sack":
        body = vc.p_blob(x, y - 4.2 * z, 4.4 * z, lobes=4, jitter=0.08, seed=4, squash=0.9)
        out += [vc.Shape(vc.p_blob(x, y - 4.2 * z, 5 * z, lobes=4, jitter=0.08, seed=4, squash=0.9), fill=ink),
                vc.Shape(body, fill=col("n1")),
                _clip([vc.Shape(vc.p_ellipse(x + 2.2 * z, y - 2.6 * z, 3.6 * z), fill=col("n0"))], [body]),
                vc.Shape(vc.p_polygon([(x - 1.5 * z, y - 8 * z), (x, y - 10.5 * z), (x + 1.5 * z, y - 8 * z)]), fill=col("n1")),
                R(-1.6, -8.4, 1.6, -7.6, W(1))]
    elif k == "lamp":
        lit = float(s.get("lit", 1))
        out += [R(-0.9, -16, 0.9, 0, ink), R(-0.5, -16, 0.5, 0, M(1)), R(-2, -1, 2, 0.4, M(0), 0.4),
                R(-2.8, -21, 2.8, -15.4, ink, 1), R(-2.2, -20.4, 2.2, -16, col("o2") if lit > 0.5 else M(0), 0.6),
                R(-3.2, -22, 3.2, -20.6, M(0), 0.5)]
        if lit > 0:
            out.insert(1, vc.Shape(vc.p_ellipse(x, y - 18 * z, 9 * z * (0.9 + 0.1 * lit)),
                                   fill=vc.Radial(x, y - 18 * z, 9 * z, 9 * z,
                                                  [(0, vc.with_alpha(col("o2"), 0.45 * lit)), (1, vc.with_alpha(col("o2"), 0))])))
    elif k == "sign":
        out += [R(-0.9, -8, 0.9, 0, ink), R(-0.5, -8, 0.5, 0, W(1)), R(-6.6, -13.6, 6.6, -6.4, ink, 1),
                R(-6, -13, 6, -7, W(2), 0.7), R(-6, -13, 6, -12.2, W(3), 0.4), R(-4, -10.5, 3, -10, W(0)),
                R(-4, -9, 1.5, -8.5, W(0))]
    elif k == "well":
        out += [R(-7.6, -9, 7.6, 0.6, ink, 2), R(-7, -8.4, 7, 0, col("s2"), 1.6)]
        out += masonry({"box": [x - 7 * z, y - 8.4 * z, x + 7 * z, y], "kind": "blocks", "size": [3.5 * z, 2.8 * z],
                        "seed": 5}, col, ctx)
        out += [vc.Shape(vc.p_ellipse(x, y - 8.4 * z, 7 * z, 2.2 * z), fill=ink),
                vc.Shape(vc.p_ellipse(x, y - 8.4 * z, 6 * z, 1.6 * z), fill=col("a0")),
                R(-7, -20, -5.6, -8.4, W(1)), R(5.6, -20, 7, -8.4, W(1)),
                vc.Shape(vc.p_polygon([(x - 9 * z, y - 18 * z), (x, y - 24 * z), (x + 9 * z, y - 18 * z)]), fill=ink),
                vc.Shape(vc.p_polygon([(x - 8 * z, y - 18.6 * z), (x, y - 23.2 * z), (x + 8 * z, y - 18.6 * z)]), fill=col("r2")),
                vc.Shape(vc.p_polygon([(x - 8 * z, y - 18.6 * z), (x, y - 23.2 * z), (x - 1 * z, y - 18.6 * z)]), fill=col("r3"))]
    elif k == "stump":
        out += [vc.Shape(vc.p_roundrect(x - 5 * z, y - 6 * z, x + 5 * z, y + 0.6 * z, 1.5 * z), fill=ink),
                R(-4.4, -5.4, 4.4, 0, W(1), 1), R(1.5, -5.4, 4.4, 0, W(0), 1),
                vc.Shape(vc.p_ellipse(x, y - 5.4 * z, 4.6 * z, 1.8 * z), fill=ink),
                vc.Shape(vc.p_ellipse(x, y - 5.4 * z, 4 * z, 1.3 * z), fill=col("d3")),
                vc.Shape(vc.p_ellipse(x, y - 5.4 * z, 2.2 * z, 0.7 * z), fill=None, stroke=col("d2"), width=0.35 * z)]
    else:
        raise VF.SpecError(f"{ctx}: prop 'kind' must be barrel, crate, pot, sack, lamp, sign, well or stump")
    return out


def register(vf):
    global VF
    VF = vf
    vf.GENERATOR_SHAPES.update(GENERATORS)
