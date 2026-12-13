"""VectorForge stroke font: a rounded single-line typeface drawn as vector strokes.

Every glyph is a few strokes on a small grid: x from 0 to 4 (5 for wide letters), capitals from y = 0
(cap line) to y = 6 (baseline), lowercase x-height at y = 2, descenders to y = 8 and accents above the
capitals at y < 0. A stroke that starts with "~" is drawn as a smooth curve through its points.

The text becomes stroked paths, so it stays crisp at any size and needs no font file at runtime.
Upper and lower case A-Z, digits, Spanish / European accents (á é í ó ú à è ì ò ù ä ë ï ö ü â ê î ô û
ñ ã õ ç and capitals) and ¿ ¡ . , ; : ! ? - + / % ( ) ' " < > = # * _ $ & × @ are included.
"""

from __future__ import annotations

import vfcore as vc

# glyph: (advance width in grid units, [strokes]); a stroke is "x,y x,y ..." (prefix "~" = smooth)
G = {
    " ": (3, []),
    "A": (4, ["0,6 2,0 4,6", "0.7,4 3.3,4"]),
    "B": (4, ["0,6 0,0 2.6,0 ~3.5,0.6 3.6,1.5 3.2,2.6 2.4,3 0,3", "2.4,3 ~3.6,3.6 3.9,4.6 3.5,5.6 2.6,6 0,6"]),
    "C": (4, ["~4,1.2 3,0.1 1.6,0.1 0.4,1.2 0,3 0.4,4.8 1.6,5.9 3,5.9 4,4.8"]),
    "D": (4, ["0,0 0,6 1.8,6 ~3.3,5.3 4,3 3.3,0.7 1.8,0 0,0"]),
    "E": (4, ["4,0 0,0 0,6 4,6", "0,3 3,3"]),
    "F": (4, ["4,0 0,0 0,6", "0,3 3,3"]),
    "G": (4, ["~4,1.2 3,0.1 1.6,0.1 0.4,1.2 0,3 0.4,4.8 1.6,5.9 3,5.9 4,4.8 4,3.4", "4,3.4 2.4,3.4"]),
    "H": (4, ["0,0 0,6", "4,0 4,6", "0,3 4,3"]),
    "I": (2, ["1,0 1,6", "0,0 2,0", "0,6 2,6"]),
    "J": (4, ["4,0 4,4.3", "~4,4.3 3.6,5.6 2.3,6 1,5.7 0.2,4.6"]),
    "K": (4, ["0,0 0,6", "4,0 0,3.6", "1.4,2.6 4,6"]),
    "L": (4, ["0,0 0,6 4,6"]),
    "M": (5, ["0,6 0,0 2.5,3.6 5,0 5,6"]),
    "N": (4, ["0,6 0,0 4,6 4,0"]),
    "O": (4, ["~2,0 3.6,0.8 4,3 3.6,5.2 2,6 0.4,5.2 0,3 0.4,0.8 2,0 3.6,0.8"]),
    "P": (4, ["0,6 0,0 2.5,0 ~3.6,0.6 4,1.6 3.6,2.7 2.5,3.2 0,3.2"]),
    "Q": (4, ["~2,0 3.6,0.8 4,3 3.6,5.2 2,6 0.4,5.2 0,3 0.4,0.8 2,0 3.6,0.8", "2.6,4.4 4.2,6.4"]),
    "R": (4, ["0,6 0,0 2.5,0 ~3.6,0.6 4,1.6 3.6,2.7 2.5,3.2 0,3.2", "2.2,3.2 4,6"]),
    "S": (4, ["~3.9,1 3,0.1 1.7,0.05 0.4,0.8 0.3,2.2 1.6,2.9 2.6,3.2 3.8,4 3.7,5.3 2.4,6 1,5.9 0.1,5"]),
    "T": (4, ["0,0 4,0", "2,0 2,6"]),
    "U": (4, ["0,0 0,4", "~0,4 0.5,5.5 2,6 3.5,5.5 4,4", "4,4 4,0"]),
    "V": (4, ["0,0 2,6 4,0"]),
    "W": (5, ["0,0 1.2,6 2.5,2 3.8,6 5,0"]),
    "X": (4, ["0,0 4,6", "4,0 0,6"]),
    "Y": (4, ["0,0 2,3 4,0", "2,3 2,6"]),
    "Z": (4, ["0,0 4,0 0,6 4,6"]),
    # lowercase (x-height 2 .. 6)
    "a": (4, ["~3.6,2.6 2.6,2 1.4,2 0.3,2.8 0,4 0.3,5.3 1.4,6 2.6,6 3.6,5.3", "3.6,2 3.6,6"]),
    "b": (4, ["0,0 0,6", "~0,4 0.4,2.7 1.6,2 2.8,2 3.7,2.8 4,4 3.7,5.2 2.8,6 1.6,6 0.4,5.3 0,4"]),
    "c": (4, ["~3.7,2.7 2.6,2 1.4,2 0.3,2.8 0,4 0.3,5.2 1.4,6 2.6,6 3.7,5.3"]),
    "d": (4, ["4,0 4,6", "~4,4 3.6,2.7 2.4,2 1.2,2 0.3,2.8 0,4 0.3,5.2 1.2,6 2.4,6 3.6,5.3 4,4"]),
    "e": (4, ["0.1,4 3.9,4", "~3.9,4 3.6,2.7 2.4,2 1.3,2 0.3,2.8 0,4 0.3,5.2 1.4,6 2.6,6 3.6,5.4"]),
    "f": (3, ["~3,0.3 2.2,0 1.4,0.4 1.1,1.4 1.1,6", "0,2.2 2.6,2.2"]),
    "g": (4, ["~3.8,4 3.5,2.6 2.4,2 1.3,2 0.3,2.7 0,3.8 0.3,5 1.3,5.6 2.4,5.6 3.5,5 3.8,4",
              "3.8,2 3.8,6.6", "~3.8,6.6 3.3,7.7 2,8 0.8,7.8 0.2,7.2"]),
    "h": (4, ["0,0 0,6", "~0,3.4 1,2.2 2.2,2 3.4,2.3 4,3.4 4,6"]),
    "i": (1.4, ["0.7,2.2 0.7,6", "0.7,0.6 0.7,0.7"]),
    "j": (2.4, ["1.7,2.2 1.7,6.6", "~1.7,6.6 1.3,7.7 0.4,8 0,7.9", "1.7,0.6 1.7,0.7"]),
    "k": (4, ["0,0 0,6", "3.6,2 0,4.6", "1.4,3.6 3.8,6"]),
    "l": (1.6, ["~0.6,0 0.6,5 0.9,5.8 1.6,6"]),
    "m": (5, ["0,2 0,6", "~0,3.2 0.6,2.2 1.6,2 2.3,2.4 2.5,3.4 2.5,6", "~2.5,3.4 2.9,2.3 3.8,2 4.6,2.4 5,3.4 5,6"]),
    "n": (4, ["0,2 0,6", "~0,3.4 1,2.2 2.2,2 3.4,2.3 4,3.4 4,6"]),
    "o": (4, ["~2,2 3.5,2.6 4,4 3.5,5.4 2,6 0.5,5.4 0,4 0.5,2.6 2,2 3.5,2.6"]),
    "p": (4, ["0,2 0,8", "~0,4 0.4,2.7 1.6,2 2.8,2 3.7,2.8 4,4 3.7,5.2 2.8,6 1.6,6 0.4,5.3 0,4"]),
    "q": (4, ["4,2 4,8", "~4,4 3.6,2.7 2.4,2 1.2,2 0.3,2.8 0,4 0.3,5.2 1.2,6 2.4,6 3.6,5.3 4,4"]),
    "r": (3, ["0,2 0,6", "~0,3.6 0.8,2.4 2,2 3,2.2"]),
    "s": (4, ["~3.6,2.6 2.6,2 1.3,2 0.3,2.6 0.5,3.6 2,4 3.4,4.4 3.7,5.4 2.7,6 1.2,6 0.2,5.4"]),
    "t": (3, ["1,0.6 1,5", "~1,5 1.3,5.8 2,6 2.8,5.8", "0,2.2 2.6,2.2"]),
    "u": (4, ["0,2 0,4.6", "~0,4.6 0.6,5.8 2,6 3.4,5.6 4,4.6", "4,2 4,6"]),
    "v": (4, ["0,2 2,6 4,2"]),
    "w": (5, ["0,2 1.2,6 2.5,3 3.8,6 5,2"]),
    "x": (4, ["0,2 4,6", "4,2 0,6"]),
    "y": (4, ["0,2 2,5.6", "4,2 1.6,7.2", "~1.6,7.2 1.1,7.9 0.3,8"]),
    "z": (4, ["0,2 4,2 0,6 4,6"]),
    # digits
    "0": (4, ["~2,0 3.6,0.8 4,3 3.6,5.2 2,6 0.4,5.2 0,3 0.4,0.8 2,0 3.6,0.8", "3.2,1 0.8,5"]),
    "1": (3, ["0.2,1.2 1.8,0 1.8,6", "0.4,6 3,6"]),
    "2": (4, ["~0.2,1.2 1.2,0.1 2.6,0 3.7,0.8 3.8,2 3,3.2 0,6", "0,6 4,6"]),
    "3": (4, ["~0.2,0.9 1.4,0 2.8,0 3.7,0.8 3.6,2 2.6,2.8 1.4,2.9", "~2.6,2.9 3.7,3.6 3.9,4.8 3.2,5.8 1.8,6 0.6,5.6 0,4.9"]),
    "4": (4, ["3,6 3,0 0,4.2 4,4.2"]),
    "5": (4, ["3.8,0 0.4,0 0.2,2.8", "~0.2,2.8 1.4,2.3 2.6,2.3 3.6,2.9 4,4.2 3.6,5.4 2.4,6 1.2,6 0,5.3"]),
    "6": (4, ["~3.6,0.6 2.6,0 1.4,0.1 0.4,1.1 0,3 0,4.2 0.4,5.4 1.6,6 2.6,6 3.6,5.4 4,4.2 3.6,3 2.6,2.5 1.4,2.6 0.3,3.4"]),
    "7": (4, ["0,0 4,0 1.4,6"]),
    "8": (4, ["~2,2.8 3.4,2.2 3.6,1 2.8,0.1 2,0 1.2,0.1 0.4,1 0.6,2.2 2,2.8 3.6,3.6 4,4.6 3.4,5.7 2,6 0.6,5.7 0,4.6 0.4,3.6 2,2.8"]),
    "9": (4, ["~3.7,2.6 2.6,3.4 1.4,3.5 0.4,3 0,1.8 0.4,0.6 1.4,0 2.6,0 3.6,0.6 4,1.8 4,3 3.6,4.9 2.6,5.9 1.4,6 0.4,5.4"]),
    # punctuation
    ".": (1.4, ["0.7,5.9 0.7,6"]),
    ",": (1.6, ["1,5.6 1,6.2 0.4,7.2"]),
    ";": (1.6, ["1,2.5 1,2.6", "1,5.6 1,6.2 0.4,7.2"]),
    ":": (1.4, ["0.7,2.5 0.7,2.6", "0.7,5.9 0.7,6"]),
    "!": (1.4, ["0.7,0 0.7,4.2", "0.7,5.9 0.7,6"]),
    "¡": (1.4, ["0.7,1.8 0.7,6", "0.7,0 0.7,0.1"]),
    "?": (4, ["~0.2,1.2 1.2,0.1 2.6,0 3.7,0.8 3.7,2 2.8,2.8 2,3.4 2,4.2", "2,5.9 2,6"]),
    "¿": (4, ["2,0 2,0.1", "~2,1.8 2,2.6 1.2,3.2 0.3,4 0.3,5.2 1.4,6 2.8,6 3.8,4.8"]),
    "-": (3, ["0.3,3.6 2.7,3.6"]),
    "_": (4, ["0,6.6 4,6.6"]),
    "+": (4, ["0.4,3.4 3.6,3.4", "2,1.8 2,5"]),
    "=": (4, ["0.4,2.6 3.6,2.6", "0.4,4.4 3.6,4.4"]),
    "/": (3, ["3,0 0,6"]),
    "\\": (3, ["0,0 3,6"]),
    "%": (5, ["5,0 0,6", "~1,0 1.8,0.6 1.8,1.4 1,2 0.2,1.4 0.2,0.6 1,0 1.8,0.6", "~4,4 4.8,4.6 4.8,5.4 4,6 3.2,5.4 3.2,4.6 4,4 4.8,4.6"]),
    "(": (2, ["~1.8,-0.2 0.6,1.4 0.2,3 0.6,4.6 1.8,6.2"]),
    ")": (2, ["~0.2,-0.2 1.4,1.4 1.8,3 1.4,4.6 0.2,6.2"]),
    "[": (2, ["1.8,-0.2 0.4,-0.2 0.4,6.2 1.8,6.2"]),
    "]": (2, ["0.2,-0.2 1.6,-0.2 1.6,6.2 0.2,6.2"]),
    "'": (1.4, ["0.7,0 0.7,1.6"]),
    '"': (2.4, ["0.5,0 0.5,1.6", "1.9,0 1.9,1.6"]),
    "<": (4, ["3.6,1 0.4,3.4 3.6,5.8"]),
    ">": (4, ["0.4,1 3.6,3.4 0.4,5.8"]),
    "#": (5, ["1.6,0.4 1,5.6", "3.8,0.4 3.2,5.6", "0.4,2 4.8,2", "0.2,4 4.6,4"]),
    "*": (4, ["2,1 2,5", "0.4,2 3.6,4", "3.6,2 0.4,4"]),
    "×": (4, ["0.6,1.8 3.4,4.8", "3.4,1.8 0.6,4.8"]),
    "$": (4, ["~3.8,1.4 2.8,0.8 1.4,0.8 0.4,1.6 0.6,2.8 2,3.4 3.4,3.9 3.7,4.9 2.6,5.6 1.2,5.6 0.2,4.8", "2,-0.2 2,6.6"]),
    "&": (5, ["~4.6,6 1.6,2.6 1.2,1.4 1.6,0.3 2.6,0 3.4,0.5 3.4,1.6 2.4,2.6 0.6,3.8 0.2,5 1,5.9 2.2,6 3.4,5.3 4.4,3.8"]),
    "@": (6, ["~4.2,2.6 3.4,2.1 2.4,2.2 1.8,3.2 2.2,4.2 3.2,4.4 4,3.8 4.2,2.6 4.4,4.2 5.2,4.4 5.8,3.4 5.6,1.6 4.4,0.3 2.8,0 1.2,0.6 0.2,2 0.2,4 1.2,5.6 3,6 4.6,5.6"]),
    "|": (1.4, ["0.7,-0.4 0.7,6.6"]),
}

ACCENTS = {
    "acute": ["1.6,-0.6 2.6,-1.8"],
    "grave": ["1.4,-1.8 2.4,-0.6"],
    "diaeresis": ["1.1,-0.9 1.1,-0.8", "2.9,-0.9 2.9,-0.8"],
    "circumflex": ["1,-0.6 2,-1.6 3,-0.6"],
    "tilde": ["~0.8,-0.8 1.4,-1.5 2.4,-0.9 3,-1.5"],
}
LOWER_ACCENT_DY = 2.2  # accents over lowercase sit lower (above the x-height)

_ACC = {"á": ("a", "acute"), "à": ("a", "grave"), "ä": ("a", "diaeresis"), "â": ("a", "circumflex"),
        "ã": ("a", "tilde"), "é": ("e", "acute"), "è": ("e", "grave"), "ë": ("e", "diaeresis"),
        "ê": ("e", "circumflex"), "í": ("ı", "acute"), "ì": ("ı", "grave"), "ï": ("ı", "diaeresis"),
        "î": ("ı", "circumflex"), "ó": ("o", "acute"), "ò": ("o", "grave"), "ö": ("o", "diaeresis"),
        "ô": ("o", "circumflex"), "õ": ("o", "tilde"), "ú": ("u", "acute"), "ù": ("u", "grave"),
        "ü": ("u", "diaeresis"), "û": ("u", "circumflex"), "ñ": ("n", "tilde")}
G["ı"] = (1.4, ["0.7,2.2 0.7,6"])
G["ç"] = (4, G["c"][1] + ["2.2,6 2.4,6.8 1.6,7.4"])
G["Ç"] = (4, G["C"][1] + ["2.2,6 2.4,6.8 1.6,7.4"])


def _parse(stroke, dx=0.0, dy=0.0):
    """One stroke string -> [(smooth, points)]. A "~" before a point starts a smooth run that also
    passes through the point before it (so straight and curved pieces share their joint)."""
    toks = stroke.split()
    runs = []
    cur, smooth = [], False
    for tok in toks:
        tilde = tok.startswith("~")
        x, y = tok.lstrip("~").split(",")
        p = (float(x) + dx, float(y) + dy)
        if tilde and not smooth:
            if len(cur) > 1:
                runs.append((False, cur))
            cur = cur[-1:] if cur else []
            smooth = True
        cur.append(p)
    if cur:
        runs.append((smooth, cur))
    return runs


def glyph(ch):
    """(advance, [(smooth, points)]) for one character; unknown characters become '?'."""
    if ch in G:
        adv, strokes = G[ch]
        return adv, [r for s in strokes for r in _parse(s)]
    low = ch.lower()
    if low in _ACC:
        base, acc = _ACC[low]
        if ch != low:  # capital with accent
            base = base.upper() if base != "ı" else "I"
            adv, strokes = G[base]
            off = (adv - 4) / 2
            return adv, [r for s in strokes for r in _parse(s)] + [r for s in ACCENTS[acc] for r in _parse(s, off, 0)]
        adv, strokes = G[base]
        off = (adv - 4) / 2
        return adv, [r for s in strokes for r in _parse(s)] + [r for s in ACCENTS[acc]
                                                              for r in _parse(s, off, LOWER_ACCENT_DY)]
    adv, strokes = G["?"]
    return adv, [r for s in strokes for r in _parse(s)]


def text_layout(text, size=7.0, spacing=1.0):
    """Strokes for a line of text in design units; size = cap height. Returns (paths, width)."""
    u = size / 6.0
    x = 0.0
    paths = []
    for i, ch in enumerate(text):
        adv, strokes = glyph(ch)
        for smooth, pts in strokes:
            sp = [(x + px * u, py * u) for px, py in pts]
            if len(sp) == 2 and abs(sp[0][0] - sp[1][0]) < 1e-6 and abs(sp[0][1] - sp[1][1]) < 0.3 * u:
                # a dot: tiny line, its round caps make it a circle
                paths.append([("M",) + sp[0], ("L",) + sp[1]])
                continue
            paths.append(vc.p_smooth(sp, closed=False) if smooth and len(sp) > 2 else vc.p_polygon(sp, closed=False))
        x += adv * u + (spacing * u if i < len(text) - 1 else 0)
    return paths, x


def text_nodes(text, pos=None, center=None, size=7.0, fill=(244, 244, 244, 255), weight=None, align="left",
               spacing=1.0, shadow=None, shadow_offset=(0.0, 0.6), italic=0.0, outline=None, outline_width=None):
    """Vector text as stroked paths. pos = top-left of the capitals (aligned by `align`), or center."""
    paths, w = text_layout(text, size, spacing)
    weight = size * 0.16 if weight is None else weight
    if center is not None:
        ox, oy = center[0] - w / 2, center[1] - size / 2
    else:
        px, py = pos or (0.0, 0.0)
        ox = px - (w / 2 if align == "center" else w if align == "right" else 0)
        oy = py
    m = vc.translate(ox, oy)
    if italic:
        m = vc.mul(m, vc.around(0, size, vc.skew_x(-italic)))
    paths = [vc.path_transform(p, m) for p in paths]
    nodes = []
    if shadow is not None:
        sm = vc.translate(*shadow_offset)
        for p in paths:
            nodes.append(vc.Shape(vc.path_transform(p, sm), stroke=shadow, width=weight + (outline_width or 0) * 2))
    if outline is not None:
        ow = weight + (outline_width if outline_width is not None else weight * 0.9) * 2
        for p in paths:
            nodes.append(vc.Shape(p, stroke=outline, width=ow))
    for p in paths:
        nodes.append(vc.Shape(p, stroke=fill, width=weight))
    return nodes, w
