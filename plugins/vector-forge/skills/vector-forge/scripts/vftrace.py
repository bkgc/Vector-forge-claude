"""Trace a picture (PNG, JPG, a SpriteForge sprite...) into VectorForge shapes.

Colours are reduced to a small palette, each colour region is traced along pixel edges,
simplified (Ramer-Douglas-Peucker) and smoothed into curves. The biggest colour is laid down
as the whole silhouette first, so neighbouring regions never leave hairline gaps.

    python vectorforge.py vectorize hero.png hero.json --colors 8 --size 64

or inside a spec, as a part:

    {"id": "logo", "image": {"path": "logo.png", "box": [0, 0, 32, 32], "colors": 6}}
"""

from __future__ import annotations

import json
import math
import os

from PIL import Image

import vfcore as vc
from vfcore import SpecError

TRACE_MAX = 160  # traced at most this many pixels on the long side


def load_image(path, base_dir="."):
    p = path if os.path.isabs(path) else os.path.join(base_dir, path)
    try:
        im = Image.open(p)
        im.load()
    except OSError as e:
        raise SpecError(f"cannot open image '{path}': {e}")
    return im.convert("RGBA")


def quantize(im, colors=8, alpha_threshold=128, pixel_art=False):
    """-> (index grid [rows of int | -1], palette [(r, g, b, 255)])"""
    W, H = im.size
    rgb = Image.new("RGB", im.size, (0, 0, 0))
    rgb.paste(im, mask=im.getchannel("A"))
    q = rgb.quantize(colors=max(2, min(64, int(colors))), method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    pal = q.getpalette()[: 3 * 256]
    idx = list(q.getdata())
    alpha = list(im.getchannel("A").getdata())
    grid = [[(idx[y * W + x] if alpha[y * W + x] >= alpha_threshold else -1) for x in range(W)] for y in range(H)]
    used = sorted({v for row in grid for v in row if v >= 0})
    remap = {v: k for k, v in enumerate(used)}
    grid = [[remap[v] if v >= 0 else -1 for v in row] for row in grid]
    palette = [(pal[3 * v], pal[3 * v + 1], pal[3 * v + 2], 255) for v in used]
    return grid, palette


def trace_mask(mask, W, H):
    """Boundary loops of a boolean mask along pixel edges. Outer loops run clockwise (screen), holes
    counter-clockwise, so the result fills correctly with the nonzero rule."""
    nxt = {}

    def add(a, b):
        nxt.setdefault(a, []).append(b)
    for y in range(H):
        row = mask[y]
        up = mask[y - 1] if y > 0 else None
        dn = mask[y + 1] if y + 1 < H else None
        for x in range(W):
            if not row[x]:
                continue
            if up is None or not up[x]:
                add((x, y), (x + 1, y))
            if x + 1 >= W or not row[x + 1]:
                add((x + 1, y), (x + 1, y + 1))
            if dn is None or not dn[x]:
                add((x + 1, y + 1), (x, y + 1))
            if x == 0 or not row[x - 1]:
                add((x, y + 1), (x, y))
    loops = []
    while nxt:
        start = next(iter(nxt))
        loop = [start]
        cur = start
        prev_dir = None
        while True:
            outs = nxt.get(cur)
            if not outs:
                break
            if len(outs) == 1:
                n = outs.pop()
            else:  # pinch point: keep turning right so touching corners stay separate loops
                def turn(o):
                    d = (o[0] - cur[0], o[1] - cur[1])
                    if prev_dir is None:
                        return 0
                    cross = prev_dir[0] * d[1] - prev_dir[1] * d[0]
                    return -cross
                outs.sort(key=turn)
                n = outs.pop(0)
            if not outs:
                del nxt[cur]
            prev_dir = (n[0] - cur[0], n[1] - cur[1])
            cur = n
            if cur == start:
                break
            loop.append(cur)
        if len(loop) >= 4:
            loops.append(loop)
    return loops


def _drop_collinear(pts):
    out = []
    n = len(pts)
    for i in range(n):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
        if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) != 0:
            out.append(b)
    return out or pts


def rdp(pts, eps):
    if len(pts) < 3:
        return pts
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy) or 1e-9
    best, bi = -1.0, 0
    for i in range(1, len(pts) - 1):
        d = abs(dy * pts[i][0] - dx * pts[i][1] + x1 * y0 - y1 * x0) / L
        if d > best:
            best, bi = d, i
    if best <= eps:
        return [pts[0], pts[-1]]
    return rdp(pts[: bi + 1], eps)[:-1] + rdp(pts[bi:], eps)


def simplify_loop(pts, eps):
    pts = _drop_collinear(pts)
    if len(pts) < 4:
        return pts
    # split at the two farthest points so a closed loop simplifies symmetrically
    far = max(range(len(pts)), key=lambda i: (pts[i][0] - pts[0][0]) ** 2 + (pts[i][1] - pts[0][1]) ** 2)
    a = rdp(pts[: far + 1], eps)
    b = rdp(pts[far:] + [pts[0]], eps)
    return a[:-1] + b[:-1]


def trace_image(im, colors=8, box=None, smooth=0.5, eps=1.0, min_area=1.5, pixel_art=False):
    """Picture -> (nodes in design units, palette). box = [x0, y0, x1, y1] to place it (default: pixel size)."""
    W0, H0 = im.size
    k = min(1.0, TRACE_MAX / max(W0, H0))
    if k < 1:
        im = im.resize((max(1, int(W0 * k)), max(1, int(H0 * k))), Image.LANCZOS)
    W, H = im.size
    grid, palette = quantize(im, colors)
    counts = [0] * len(palette)
    for row in grid:
        for v in row:
            if v >= 0:
                counts[v] += 1
    order = sorted(range(len(palette)), key=lambda i: -counts[i])
    if box is None:
        box = [0, 0, W0, H0]
    sx, sy = (box[2] - box[0]) / W, (box[3] - box[1]) / H
    m = (sx, 0.0, 0.0, sy, box[0], box[1])
    nodes = []
    for layer, ci in enumerate(order):
        if layer == 0:
            mask = [[v >= 0 for v in row] for row in grid]
        else:
            mask = [[v == ci for v in row] for row in grid]
        cmds = []
        for loop in trace_mask(mask, W, H):
            if abs(vc.signed_area(loop)) < min_area:
                continue
            pts = simplify_loop(loop, eps if not pixel_art else 0.01)
            if len(pts) < 3:
                continue
            if smooth and not pixel_art and len(pts) >= 4:
                cmds += vc.p_smooth(pts, closed=True, tension=smooth)
            else:
                cmds += vc.p_polygon(pts)
        if cmds:
            nodes.append(vc.Shape(vc.path_transform(cmds, m), fill=palette[ci], rule="evenodd"))
    return nodes, [palette[i] for i in order]


_CACHE = {}


def image_nodes(spec, base_dir="."):
    """Part 'image': {"path", "box", "colors", "smooth", "detail", "pixel_art"} -> nodes (cached)."""
    if isinstance(spec, str):
        spec = {"path": spec}
    key = (json.dumps(spec, sort_keys=True), base_dir)
    if key not in _CACHE:
        im = load_image(spec["path"], base_dir)
        _CACHE[key] = trace_image(im, spec.get("colors", 8), spec.get("box"), spec.get("smooth", 0.5),
                                  float(spec.get("detail", 1.0)), pixel_art=bool(spec.get("pixel_art")))[0]
    return _CACHE[key]


def vectorize_to_spec(image_path, out_path, colors=8, size=64.0):
    """Write a VectorForge spec whose single part holds the traced picture as editable paths."""
    im = load_image(image_path)
    W, H = im.size
    k = size / max(W, H)
    box = [0, 0, round(W * k, 2), round(H * k, 2)]
    nodes, palette = trace_image(im, colors, box)
    pal = {f"t{i}": vc.to_hex(c) for i, c in enumerate(palette)}
    rev = {c: f"t{i}" for i, c in enumerate(palette)}
    shapes = [{"type": "path", "d": vc.path_d(s.path), "fill": rev.get(s.fill, vc.to_hex(s.fill)), "rule": "evenodd"}
              for s in vc.walk_shapes(nodes)]
    name = os.path.splitext(os.path.basename(out_path))[0].replace(" ", "_")
    spec = {"name": name, "size": [box[2], box[3]], "margin": 1, "palette": dict({"$base": "sweetie16"}, **pal),
            "parts": [{"id": "art", "pivot": [box[2] / 2, box[3]], "shapes": shapes}],
            "animations": {"idle": {"frames": 1, "fps": 1}}}
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(spec, f, indent=1)
    return out_path
