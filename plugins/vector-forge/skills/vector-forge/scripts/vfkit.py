"""VectorForge chibi kit: build a complete, animated character spec from named vector pieces.

The kit mirrors SpriteForge's kit (same slots, pieces, presets, monsters and animation timing), but every
piece is a set of vector shapes in a 28 x 28 design cell, facing right, feet on y = 25.2. Colours come from
the 'forge' palette through palette letters, so recolouring a slot (skin, hair, primary, secondary, metal)
recolours every piece, its shading and its gloss at once.

    python vectorforge.py kit --list
    python vectorforge.py kit knight.json --preset knight
    python vectorforge.py kit hero.json --head elf --body cloak --weapon bow --primary teal
"""
import importlib
import json
import os

VF = None  # the vectorforge module, set by register()

# ------------------------------------------------------------------ colour slots (same as SpriteForge)
SLOTS = {
    "skin": {"human": ["k1", "k2", "k3"], "pale": ["k2", "k3", "wh"], "dark": ["k0", "k1", "k2"],
             "goblin": ["e1", "e2", "e3"], "orc": ["e0", "e1", "e2"], "bone": ["n1", "n2", "n3"],
             "demon": ["c1", "c2", "c3"], "undead": ["n0", "n1", "n2"]},
    "hair": {"brown": ["w0", "w1", "w2"], "blonde": ["o0", "o1", "o2"], "red": ["c0", "c1", "c2"],
             "black": ["ink", "s0", "s1"], "white": ["s2", "s3", "s4"], "blue": ["b0", "b1", "b2"],
             "purple": ["p0", "p1", "p2"], "green": ["l1", "l2", "l3"]},
    "primary": {"red": ["c0", "c1", "c2"], "blue": ["b0", "b1", "b2"], "green": ["l1", "l2", "l3"],
                "purple": ["p0", "p1", "p2"], "brown": ["w0", "w1", "w2"], "gold": ["o0", "o1", "o2"],
                "white": ["s3", "s4", "wh"], "grey": ["s0", "s1", "s2"], "teal": ["a0", "a1", "a2"],
                "black": ["ink", "s0", "s1"]},
    "metal": {"steel": ["m1", "m2", "m3", "wh"], "dark": ["m0", "m1", "m2", "m3"], "gold": ["o0", "o1", "o2", "wh"],
              "bronze": ["w1", "w2", "w3", "o2"]},
}
SLOTS["secondary"] = SLOTS["primary"]
# letters, darkest first: K k j = skin, h H I = hair, M N O Q = metal, p P R = primary, s S T = secondary
SLOT_CHARS = {"skin": "Kkj", "hair": "hHI", "metal": "MNOQ", "primary": "pPR", "secondary": "sST"}
BASE_CHARS = {"l": "w1", "L": "w2", "w": "w2", "g": "o1", "G": "o2", "e": "ink", "E": "wh",
              "b": "n2", "B": "n3", "x": "ink", "r": "c2", "y": "o2"}

GROUND = 25.2
HAND_F = (16.8, 20.1)   # front hand, where the weapon is held
HAND_B = (11.4, 20.0)   # back hand, where the shield is held
SH = {"dir": "tl", "amount": 0.22}


# ------------------------------------------------------------------ shape helpers
def _s(kind, fill=None, **kw):
    d = {"type": kind}
    if fill is not None:
        d["fill"] = fill
    d.update(kw)
    return d


def rr(box, fill, r=0.8, **kw):
    return _s("roundrect", fill, box=box, radius=r, **kw)


def circ(cx, cy, r, fill, **kw):
    return _s("circle", fill, center=[cx, cy], r=r, **kw)


def ell(box, fill, **kw):
    return _s("ellipse", fill, box=box, **kw)


def poly(points, fill, **kw):
    return _s("polygon", fill, points=points, **kw)


def path(d, fill, **kw):
    return _s("path", fill, d=d, **kw)


def line(points, width, stroke, **kw):
    return _s("line", None, points=points, width=width, stroke=stroke, **kw)


def cap(p0, p1, width, fill, **kw):
    return _s("capsule", fill, points=[list(p0), list(p1)], width=width, **kw)


def flat(*shapes):
    return [dict(s, outline=False) for s in shapes]


# ------------------------------------------------------------------ heads (head pivot 14, 14.6)
FACE_BOX = [8.2, 3.4, 20.2, 14.6]


def _face(skin="k"):
    return [rr(FACE_BOX, skin, 5, shade={"dir": "tl", "amount": 0.18})]


def _eyes(color="e", glint="E"):
    return flat(ell([15.4, 8.2, 16.9, 10.9], color), ell([18.1, 8.3, 19.3, 10.8], color),
                circ(15.9, 8.9, 0.38, glint), circ(18.6, 9.0, 0.33, glint))


def _cheeks():
    return flat(ell([17.4, 11.3, 19.6, 12.3], "K", opacity=0.45),
                line([[17.1, 12.7], [18.1, 12.9]], 0.4, "K"))


def _ear(x=10.6, y=10.2):
    return [circ(x, y, 1.3, "k"), *flat(circ(x + 0.1, y + 0.1, 0.6, "K", opacity=0.6))]


HAIR_CAP = ("M7.9 10.8 C7.2 5.2 10.2 2.4 14.4 2.4 C18.8 2.4 21.2 4.8 20.8 7.6 C18.8 6.4 16.4 6.2 14.6 7 "
            "C13.6 6.2 12.4 6.8 12.2 8 C11.2 7.8 10.4 8.8 10.2 11 Z")


def _hair_cap(d=HAIR_CAP):
    return [path(d, "H", shade={"dir": "t", "amount": 0.3}, gloss={"opacity": 0.3, "size": 0.25})]


def _helm_dome(fill="N"):
    return [path("M7.8 8.6 C7.6 4.2 10.4 2.2 14.2 2.2 C18 2.2 20.8 4.2 20.6 8.6 Z", fill,
                 shade={"dir": "tl", "amount": 0.25}, gloss={"opacity": 0.4, "size": 0.3})]


HEADS = {
    "human": lambda: _face() + _hair_cap() + _ear() + _eyes() + _cheeks(),
    "long_hair": lambda: _face() + _hair_cap("M7.8 12.6 C7 5.4 10.2 2.4 14.4 2.4 C18.8 2.4 21.2 4.8 20.8 7.8 "
                                             "C18.6 6.6 16.2 6.4 14.4 7.2 C13.2 6.4 12 7 11.8 8.6 C10.8 8.6 "
                                             "10.4 10.4 10.4 13 Z") + _eyes() + _cheeks(),
    "knight": lambda: [rr([7.8, 2.8, 20.6, 15], "N", [5, 5, 3, 3], shade={"dir": "tl", "amount": 0.25},
                          gloss={"opacity": 0.4, "size": 0.3}),
                       rr([13.2, 8.2, 20.9, 10.2], "e", 0.6),
                       *flat(line([[9.4, 4.2], [19, 4.2]], 0.5, "O", opacity=0.6),
                             circ(17.4, 12.4, 0.35, "M"), circ(18.8, 12.4, 0.35, "M"), circ(16, 12.4, 0.35, "M"))],
    "soldier": lambda: _face() + _ear() + _eyes() + _cheeks() + _helm_dome()
                       + [rr([6.8, 7.6, 21.6, 8.9], "N", 0.6, shade={"dir": "t", "amount": 0.2})],
    "horned": lambda: _face() + _ear() + _eyes() + _cheeks() + _helm_dome()
                      + [rr([7.6, 7.4, 20.8, 8.8], "g", 0.5, shade=True), rr([17.4, 7.6, 18.3, 10.6], "N", 0.4)],
    "wizard": lambda: _face() + _hair_cap("M7.9 11.6 C7.4 7.6 8.6 6.2 10.6 6.4 C10.4 8.4 10.4 10 10.6 12 Z")
                      + _ear() + _eyes()
                      + [path("M12.8 11.2 C13.4 15.6 15.4 18.8 17.8 19.4 C19.8 17.6 20.6 14.6 20.4 11 "
                              "C18.6 12.6 15.2 12.8 12.8 11.2 Z", "I", shade={"dir": "t", "amount": 0.25})]
                      + flat(line([[15.2, 7.4], [17, 7.1]], 0.7, "I"), line([[18, 7.3], [19.4, 7.5]], 0.6, "I"),
                             line([[16.6, 12.6], [18.6, 12.7]], 0.4, "h")),
    "hood": lambda: [rr([7.4, 2.4, 20.8, 15.2], "P", 5.6, shade={"dir": "tl", "amount": 0.25}),
                     poly([[8.4, 6], [5.4, 11.4], [9, 12]], "P", shade=True),
                     ell([12.6, 6.4, 20.6, 14.6], "k"),
                     *flat(ell([12.4, 5.6, 21, 9.6], "x", opacity=0.35)),
                     *_eyes(), *_cheeks()],
    "goblin": lambda: _face() + [poly([[9.6, 8], [3.8, 5.6], [8.8, 11.8]], "k", shade=True),
                                 *flat(poly([[9.2, 8.6], [5.6, 7], [8.8, 10.6]], "K", opacity=0.6)),
                                 *flat(ell([15.4, 8.2, 17, 10.6], "G"), ell([18.1, 8.3, 19.4, 10.5], "G"),
                                       circ(16.4, 9.5, 0.5, "e"), circ(18.9, 9.5, 0.45, "e")),
                                 ell([18.8, 9.8, 21.8, 11.8], "k", shade=True),
                                 *flat(line([[15.4, 12.6], [19.4, 12.8]], 0.5, "e"),
                                       poly([[16.2, 12.6], [16.6, 13.6], [17, 12.7]], "E"))],
    "skull": lambda: [rr([8.4, 3.4, 20.2, 13.6], "b", 5, shade={"dir": "tl", "amount": 0.2}),
                      rr([13.6, 11.4, 19.8, 15], "b", [0.8, 0.8, 1.6, 1.6], shade=True),
                      *flat(ell([14.6, 7.4, 17, 10.6], "x"), ell([17.8, 7.6, 19.7, 10.4], "x"),
                            circ(15.9, 9.1, 0.5, "r"), circ(18.8, 9.1, 0.45, "r"),
                            poly([[18.6, 11], [19.4, 12.3], [18.2, 12.3]], "x"),
                            line([[14.4, 13.6], [19.4, 13.6]], 0.35, "x"),
                            line([[15.6, 12.8], [15.6, 14.4]], 0.3, "x"), line([[17, 12.8], [17, 14.4]], 0.3, "x"),
                            line([[12, 5.6], [13, 7]], 0.3, "K", opacity=0.7))],
    "elf": lambda: _face() + _hair_cap() + [poly([[10.8, 9.4], [5.2, 6], [10.4, 12]], "k", shade=True)]
                   + _eyes() + _cheeks(),
    "dwarf": lambda: _face() + _hair_cap() + _ear() + _eyes()
                     + [path("M10.8 10.4 C10.2 15.4 12.4 20 15.6 20.6 C19 20 21.2 15.8 20.8 10.6 "
                             "C18.6 12.4 13.4 12.6 10.8 10.4 Z", "H", shade={"dir": "t", "amount": 0.3}),
                        ell([18.4, 9.6, 21, 12], "k", shade=True)]
                     + flat(line([[15, 7.2], [17, 7]], 0.8, "h"), line([[18, 7], [19.6, 7.3]], 0.7, "h")),
    "bald": lambda: _face() + _ear() + _eyes() + _cheeks()
                    + flat(ell([10.6, 4.4, 14.4, 6.2], "j", opacity=0.55)),
    "ninja": lambda: [rr([7.8, 2.8, 20.6, 15], "P", 5.2, shade={"dir": "tl", "amount": 0.25}),
                      rr([12.8, 7.4, 21, 11.4], "k", 1.6),
                      *_eyes(),
                      rr([7.6, 5.4, 20.8, 6.6], "S", 0.4)],
}

# long hair, cape and similar parts hang behind and lag one frame behind the body
LONG_HAIR = {
    "long_hair": "M8.6 6.4 C6.4 10 6.4 16 7.6 20.4 C8.8 21.2 10.6 21 11.4 20 C10.8 15.6 11 11.2 12.4 7.6 Z",
    "elf": "M8.8 7 C7.6 10.4 7.6 14.4 8.4 17.4 C9.4 18 10.6 17.8 11.2 17 C10.8 13.8 11 10.8 12 8 Z",
}

TOPS = {
    None: lambda: [],
    "none": lambda: [],
    "plume": lambda: [path("M12.6 3.4 C11 0.2 7.2 -1 4.2 1 C7.2 1.2 8.8 2.6 10 4.8 Z", "R",
                           shade={"dir": "t", "amount": 0.3}),
                      path("M13.8 3.2 C13.6 0.6 11.4 -1.6 8.2 -1.8 C10.4 -0.6 11.6 1 12.2 3.6 Z", "P", shade=True)],
    "wizard_hat": lambda: [ell([5.6, 3.6, 22.8, 6.6], "P", shade={"dir": "t", "amount": 0.25}),
                           poly([[8.6, 5], [19.6, 5], [16.4, -0.4], [10.8, -4], [12.6, -0.2]], "P",
                                smooth=True, tension=0.25, shade={"dir": "tl", "amount": 0.25}),
                           rr([8.8, 3.4, 19.4, 5.2], "S", 0.6),
                           _s("star", "G", center=[15, 1.8], r=1.4, inner=0.6, points=5, rot=-90)],
    "horns": lambda: [path("M9.6 6 C7.2 5.2 5.2 2.6 5.8 -0.8 C7.2 1.4 8.8 2.6 11.2 3.4 Z", "B",
                           shade={"dir": "tl", "amount": 0.3}),
                      path("M17.4 3.6 C19.2 2.4 20.2 0.6 19.8 -2 C21.8 0 22.4 3.4 20.4 5.8 Z", "B",
                           shade={"dir": "tl", "amount": 0.3})],
    "crown": lambda: [poly([[10.4, 3.8], [10.2, 0.2], [12.2, 1.8], [14.2, -0.8], [16.2, 1.8], [18.2, 0.2],
                            [18, 3.8]], "g", shade={"dir": "tl", "amount": 0.3}, gloss=0.3),
                      *flat(circ(14.2, 2.4, 0.75, "R"))],
    "straw_hat": lambda: [ell([4.4, 4.2, 23.8, 7.2], "y", shade={"dir": "t", "amount": 0.3}),
                          path("M8.6 5.8 C8.6 1.4 11 0 14.2 0 C17.4 0 19.8 1.4 19.8 5.8 Z", "y",
                               shade={"dir": "tl", "amount": 0.25}),
                          rr([8.6, 3.8, 19.8, 5.4], "P", 0.4)],
    "bandana": lambda: [path("M7.8 8.6 C7.4 4 10.4 2.2 14.4 2.2 C18.4 2.2 21 4 20.8 7.2 L20.6 7.8 L8 9.2 Z", "P",
                             shade={"dir": "tl", "amount": 0.25}),
                        poly([[8.2, 7.2], [4.6, 6.2], [5.4, 8.4], [4.4, 10.8], [8.4, 9.2]], "P", shade=True),
                        *flat(circ(12.4, 4.6, 0.45, "T"), circ(15.4, 3.8, 0.45, "T"), circ(18.2, 5, 0.45, "T"))],
    "halo": lambda: flat(_s("ring", "G", center=[14.2, -1.4], r=3.6, inner=2.8,
                            transform={"scale": [1, 0.32], "origin": [14.2, -1.4]}),
                         _s("ring", "G", center=[14.2, -1.4], r=4.6, inner=3.6, opacity=0.3,
                            transform={"scale": [1, 0.32], "origin": [14.2, -1.4]})),
    "hood_up": lambda: [path("M6.4 15.4 C5.4 8 8 1.8 14.4 1.6 C20.8 1.8 22.6 6.4 22 10.4 C19.6 6.8 16.6 6.4 "
                             "13.8 7.4 C12.4 10.2 12.4 13.2 12.8 15.8 Z", "P", shade={"dir": "tl", "amount": 0.28})],
}

# ------------------------------------------------------------------ bodies (body pivot 14, 21.4)
TORSO = [10.2, 14.4, 17.8, 21.4]


def _belt(fill="l", buckle="g"):
    return [rr([10.2, 18.6, 17.8, 19.7], fill, 0.3), rr([14.6, 18.3, 15.9, 20], buckle, 0.3)]


BODIES = {
    "tunic": lambda: [rr(TORSO, "P", [2.4, 2.4, 1.2, 1.2], shade=SH)] + _belt()
                     + flat(line([[12.6, 14.8], [14, 16.2], [15.4, 14.8]], 0.4, "p")),
    "armor": lambda: [rr(TORSO, "N", [2.4, 2.4, 1.2, 1.2], shade={"dir": "tl", "amount": 0.25},
                         gloss={"opacity": 0.35, "size": 0.3})]
                     + flat(line([[14, 15], [14, 18.2]], 0.4, "M")) + _belt(),
    "tabard": lambda: [rr(TORSO, "N", [2.4, 2.4, 1.2, 1.2], shade={"dir": "tl", "amount": 0.25}),
                       rr([11.8, 15, 16.6, 22.4], "P", [0.6, 0.6, 1.4, 1.4], shade=SH)]
                      + _belt() + [poly([[14.2, 15.8], [15.2, 17], [14.2, 18.2], [13.2, 17]], "g", shade=True)],
    "robe": lambda: [poly([[10.6, 14.4], [17.4, 14.4], [19.6, 24.8], [8.4, 24.8]], "P", radius=1.2,
                          shade={"dir": "tl", "amount": 0.25}),
                     rr([8.4, 23.6, 19.6, 24.8], "p", 0.4),
                     rr([10.4, 18.4, 17.6, 19.6], "S", 0.4, shade=True),
                     *flat(line([[12.6, 14.8], [14, 16.2], [15.4, 14.8]], 0.4, "p"))],
    "ribs": lambda: [rr([13, 14.6, 14.2, 21], "b", 0.5),
                     *[line([[11, y], [16.6, y]], 0.8, "b", smooth=True) for y in (15.8, 17.2, 18.6)],
                     rr([11.2, 19.8, 16.8, 21.6], "b", 0.8, shade=True)],
    "leather": lambda: [rr(TORSO, "l", [2.4, 2.4, 1.2, 1.2], shade=SH)]
                       + flat(*[line([[13.4, y], [14.8, y + 0.6]], 0.3, "L") for y in (15.4, 16.6, 17.8)])
                       + _belt("s"),
    "apron": lambda: [rr(TORSO, "P", [2.4, 2.4, 1.2, 1.2], shade=SH),
                      rr([11.6, 16.2, 17.2, 22.4], "E", [0.6, 0.6, 1.2, 1.2], shade={"dir": "tl", "amount": 0.15}),
                      *flat(line([[11.8, 16.4], [11, 14.6]], 0.4, "E"), line([[17, 16.4], [17, 14.6]], 0.4, "E"),
                            rr([13.2, 18.6, 15.8, 20.2], "S", 0.3, opacity=0.6))],
    "cloak": lambda: [rr(TORSO, "P", [2.4, 2.4, 1.2, 1.2], shade=SH)] + _belt() + [circ(16.4, 15.2, 0.75, "g")],
    "vest": lambda: [rr(TORSO, "E", [2.4, 2.4, 1.2, 1.2], shade={"dir": "tl", "amount": 0.15}),
                     poly([[10.2, 15], [13.4, 14.4], [13.2, 21.4], [10.2, 21.4]], "P", radius=0.8, shade=SH),
                     poly([[15.6, 14.4], [17.8, 15], [17.8, 21.4], [15.4, 21.4]], "P", radius=0.8, shade=SH),
                     rr([10.2, 18.8, 17.8, 19.8], "s", 0.3)],
}
CAPE = "M10.6 14.6 L16 14.6 C15.6 18 15 21 14.8 23.6 C12 24.2 9 24 6.6 23.4 C7.8 20.6 9 17.6 10.6 14.6 Z"

# ------------------------------------------------------------------ arms (shoulder, hand) and legs (hip, foot)
ARM_F = ((16.6, 15.6), (16.8, 19.4))
ARM_B = ((11.6, 15.6), (11.4, 19.4))


def _arm(kind, sh, el, hand):
    hx, hy = hand
    if kind == "bone":
        return [cap(sh, el, 1.1, "b"), circ(hx, hy, 0.9, "b")]
    sleeve, glove = {"cloth": ("P", "k"), "armor": ("N", "M"), "bare": ("k", "k"), "leather": ("l", "L")}[kind]
    out = [cap(sh, el, 2.4, sleeve, shade={"dir": "l", "amount": 0.2}), circ(hx, hy, 1.15, glove)]
    if kind == "armor":
        out.insert(1, ell([sh[0] - 1.9, sh[1] - 1.5, sh[0] + 1.9, sh[1] + 1.5], "N", shade=True, gloss=0.3))
    return out


ARMS = ("cloth", "armor", "bone", "bare", "leather")


def _leg(kind, hip, foot, boot_box):
    if kind == "none":
        return [rr([boot_box[0] + 0.4, boot_box[1] + 1, boot_box[2], boot_box[3]], "s", [1.2, 0.8, 0.4, 0.4])]
    if kind == "bone":
        return [cap(hip, foot, 1.1, "b"), ell([boot_box[0] + 0.6, boot_box[1] + 1.2, boot_box[2], boot_box[3]], "b")]
    pants, boot = {"cloth": ("S", "s"), "armor": ("N", "M"), "bare": ("k", "K")}[kind]
    return [cap(hip, foot, 2.6, pants, shade={"dir": "l", "amount": 0.18}),
            rr(boot_box, boot, [1.4, 0.9, 0.5, 0.5], shade={"dir": "t", "amount": 0.2})]


LEGS = ("cloth", "armor", "bone", "bare", "none")
LEG_B = ((12.6, 20.6), (12.5, 23.2), [10.9, 22.9, 14.4, GROUND])
LEG_F = ((15.6, 20.6), (15.7, 23.2), [14.1, 22.9, 17.8, GROUND])

# ------------------------------------------------------------------ weapons (held in the front hand, pointing up)
WEAPONS = {
    "none": lambda: [],
    "sword": lambda: [poly([[16.2, 19], [16.2, 9.8], [16.8, 8.2], [17.4, 9.8], [17.4, 19]], "O",
                           shade={"dir": "l", "light": "Q", "dark": "M"}),
                      *flat(line([[16.8, 10.2], [16.8, 18.4]], 0.25, "M", opacity=0.6)),
                      rr([14.6, 18.8, 19, 19.8], "g", 0.4, shade=True),
                      rr([16.3, 19.8, 17.3, 22], "l", 0.3), circ(16.8, 22.5, 0.65, "g")],
    "axe": lambda: [cap((16.8, 9.4), (16.8, 23), 1, "w", shade={"dir": "l", "amount": 0.2}),
                    path("M17.2 9.4 C19.8 8.8 21.8 10.4 22.2 13.4 C21 12.4 19.2 12.6 17.2 13.8 Z", "N",
                         shade={"dir": "tl", "light": "Q", "dark": "M"}),
                    *flat(line([[21.4, 10.6], [21.9, 12.6]], 0.35, "Q"))],
    "staff": lambda: [cap((16.8, 5.8), (16.8, 24.4), 1.1, "w", shade={"dir": "l", "amount": 0.2}),
                      path("M15.2 6.6 C14.6 4.6 15.2 3 16.8 2.6 C18.4 3 19 4.6 18.4 6.6 Z", "w"),
                      circ(16.8, 4.8, 1.5, "R", gloss={"opacity": 0.6, "size": 0.4})],
    "spear": lambda: [cap((16.8, 4.6), (16.8, 24.6), 0.9, "w", shade={"dir": "l", "amount": 0.2}),
                      poly([[16, 5.4], [16.8, 1.4], [17.6, 5.4], [16.8, 6.4]], "O",
                           shade={"dir": "l", "light": "Q", "dark": "M"}),
                      *flat(poly([[16.4, 6.6], [17.2, 6.6], [17.6, 8.6], [16.8, 8], [16, 8.6]], "R"))],
    "dagger": lambda: [poly([[16.4, 19], [16.4, 14.4], [16.8, 13], [17.2, 14.4], [17.2, 19]], "O",
                            shade={"dir": "l", "light": "Q", "dark": "M"}),
                       rr([15.4, 18.8, 18.2, 19.6], "g", 0.3), rr([16.4, 19.6, 17.2, 21.4], "l", 0.3)],
    "bow": lambda: [line([[16.4, 14.6], [18.6, 17.2], [18.6, 23], [16.4, 25.6]], 1, "w", smooth=True),
                    *flat(line([[16.4, 14.6], [16.4, 25.6]], 0.3, "E"))],
    "hammer": lambda: [cap((16.8, 11), (16.8, 23), 1, "w", shade={"dir": "l", "amount": 0.2}),
                       rr([13.6, 8.2, 20, 12], "N", 0.6, shade={"dir": "tl", "light": "Q", "dark": "M"}),
                       *flat(rr([15.6, 8.2, 16.4, 12], "M", 0.2), rr([17.2, 8.2, 18, 12], "M", 0.2))],
    "mace": lambda: [cap((16.8, 12), (16.8, 22.6), 0.9, "w", shade={"dir": "l", "amount": 0.2}),
                     _s("star", "M", center=[16.8, 10.6], r=3.2, inner=2, points=8, rot=-90),
                     circ(16.8, 10.6, 2.2, "N", shade={"dir": "tl", "light": "Q", "dark": "M"}, gloss=0.35)],
    "wand": lambda: [cap((16.8, 13.4), (16.8, 21.8), 0.7, "w"),
                     _s("star", "G", center=[16.8, 12.6], r=1.6, inner=0.7, points=5, rot=-90)],
    "scythe": lambda: [cap((16.8, 3), (16.8, 24.8), 1, "w", shade={"dir": "l", "amount": 0.2}),
                       path("M17.2 3.2 C13.2 1.2 8.4 2.2 6 6.4 C9.2 4.8 12.8 4.6 17 5.8 Z", "O",
                            shade={"dir": "t", "light": "Q", "dark": "M"})],
    "pitchfork": lambda: [cap((16.8, 6), (16.8, 24.6), 1, "w", shade={"dir": "l", "amount": 0.2}),
                          rr([14.8, 5.6, 18.8, 6.6], "N", 0.3),
                          cap((15.2, 6), (15.2, 2.4), 0.6, "N"), cap((16.8, 6), (16.8, 1.8), 0.6, "N"),
                          cap((18.4, 6), (18.4, 2.4), 0.6, "N")],
}
# resting tilt of the held weapon (deg, clockwise = tip forward); long poles stay upright
REST_TILT = {"sword": 35, "axe": 30, "dagger": 40, "hammer": 30, "mace": 30, "wand": 30, "spear": 6, "staff": 6,
             "scythe": 4, "pitchfork": 6, "bow": 0}
POLES = {"spear", "staff", "scythe", "pitchfork"}  # long: a diagonal strike keeps them inside the cell
SWING = {"sword", "axe", "dagger", "spear", "staff", "hammer", "mace", "scythe", "pitchfork"}
MAGIC = {"wand"}
SPELL_TIP = {"staff": (16.8, 4.8), "wand": (16.8, 12.6)}

SHIELDS = {
    "none": lambda: [],
    "round": lambda: [circ(10.4, 18.6, 3.7, "N", shade={"dir": "tl", "light": "Q", "dark": "M"}),
                      circ(10.4, 18.6, 2.8, "w", shade=SH),
                      *flat(line([[10.4, 16], [10.4, 21.2]], 0.3, "l", opacity=0.7)),
                      circ(10.4, 18.6, 0.9, "O", gloss=0.4)],
    "kite": lambda: [poly([[7.2, 15], [13.6, 15], [13.6, 19.2], [10.4, 23.8], [7.2, 19.2]], "N", radius=1,
                          shade={"dir": "tl", "light": "Q", "dark": "M"}),
                     poly([[8, 15.8], [12.8, 15.8], [12.8, 19], [10.4, 22.6], [8, 19]], "P", radius=0.8, shade=SH),
                     rr([10, 15.8, 10.8, 22.2], "S", 0.2)],
}

# ------------------------------------------------------------------ presets (same as SpriteForge)
PRESETS = {
    "knight":   dict(head="knight", top="plume", body="tabard", arms="armor", legs="armor", weapon="sword",
                     shield="kite", primary="red", metal="steel"),
    "soldier":  dict(head="soldier", body="armor", arms="armor", legs="armor", weapon="spear", primary="blue",
                     metal="steel", skin="human"),
    "warrior":  dict(head="human", body="leather", arms="bare", legs="cloth", weapon="axe", hair="red",
                     secondary="brown", skin="human"),
    "wizard":   dict(head="wizard", top="wizard_hat", body="robe", arms="cloth", legs="none", weapon="staff",
                     primary="blue", hair="white", skin="human"),
    "rogue":    dict(head="hood", body="leather", arms="leather", legs="cloth", weapon="dagger", primary="green",
                     secondary="brown", skin="human"),
    "archer":   dict(head="long_hair", body="tunic", arms="cloth", legs="cloth", weapon="bow", hair="blonde",
                     primary="green", secondary="brown", skin="human"),
    "princess": dict(head="long_hair", top="crown", body="robe", arms="cloth", legs="none", weapon="none",
                     hair="red", primary="purple", skin="pale"),
    "viking":   dict(head="horned", top="horns", body="leather", arms="bare", legs="cloth", weapon="axe",
                     shield="round", primary="red", secondary="brown", metal="steel", skin="human"),
    "goblin":   dict(head="goblin", body="leather", arms="bare", legs="bare", weapon="dagger", skin="goblin",
                     secondary="brown", role="enemy"),
    "orc":      dict(head="horned", top="horns", body="armor", arms="bare", legs="armor", weapon="axe",
                     skin="orc", metal="dark", role="enemy"),
    "skeleton": dict(head="skull", body="ribs", arms="bone", legs="bone", weapon="sword", shield="round",
                     skin="bone", primary="brown", metal="dark", role="enemy"),
    "elf":         dict(head="elf", body="tunic", arms="cloth", legs="cloth", weapon="bow", hair="blonde",
                        primary="green", secondary="brown", skin="pale"),
    "dwarf":       dict(head="dwarf", top="horns", body="armor", arms="armor", legs="armor", weapon="hammer",
                        hair="red", metal="bronze", skin="human"),
    "paladin":     dict(head="knight", top="halo", body="tabard", arms="armor", legs="armor", weapon="mace",
                        shield="kite", primary="gold", metal="steel"),
    "cleric":      dict(head="bald", top="halo", body="robe", arms="cloth", legs="none", weapon="mace",
                        primary="white", skin="human"),
    "monk":        dict(head="bald", body="robe", arms="bare", legs="none", weapon="staff", primary="red",
                        skin="dark"),
    "witch":       dict(head="long_hair", top="wizard_hat", body="robe", arms="cloth", legs="none", weapon="wand",
                        hair="black", primary="purple", skin="pale"),
    "ninja":       dict(head="ninja", body="leather", arms="leather", legs="cloth", weapon="dagger", primary="black",
                        secondary="black", skin="human"),
    "pirate":      dict(head="human", top="bandana", body="vest", arms="bare", legs="cloth", weapon="sword",
                        hair="brown", primary="red", secondary="brown", skin="human"),
    "farmer":      dict(head="human", top="straw_hat", body="apron", arms="cloth", legs="cloth", weapon="pitchfork",
                        hair="brown", primary="blue", secondary="brown", skin="human"),
    "ranger":      dict(head="hood", body="cloak", arms="leather", legs="cloth", weapon="bow", primary="green",
                        secondary="brown", skin="human"),
    "necromancer": dict(head="hood", body="robe", arms="cloth", legs="none", weapon="wand", primary="purple",
                        skin="undead", role="enemy"),
    "reaper":      dict(head="skull", top="hood_up", body="cloak", arms="bone", legs="none", weapon="scythe",
                        primary="black", skin="bone", metal="steel", role="enemy"),
    "demon":       dict(head="human", top="horns", body="armor", arms="bare", legs="armor", weapon="axe",
                        hair="black", skin="demon", metal="dark", role="enemy"),
}
DEFAULTS = dict(head="human", top=None, body="tunic", arms="cloth", legs="cloth", weapon="sword", shield="none",
                skin="human", hair="brown", primary="blue", secondary="brown", metal="steel", role="player")


def _vf():
    return VF or importlib.import_module("vectorforge")


def _palette(o):
    forge = _vf().NAMED_PALETTES["forge"]
    pal = {"$base": "forge"}
    for ch, key in BASE_CHARS.items():
        pal[ch] = "#" + forge[key][:6]
    for slot, chars in SLOT_CHARS.items():
        for ch, key in zip(chars, SLOTS[slot][o[slot]]):
            pal[ch] = "#" + forge[key][:6]
    return pal


def _options(preset=None, over=None):
    o = dict(DEFAULTS)
    if preset:
        if preset not in PRESETS:
            raise ValueError(f"unknown preset '{preset}' ({', '.join(PRESETS)})")
        o.update(PRESETS[preset])
    o.update({k: v for k, v in (over or {}).items() if v is not None})
    checks = [("head", HEADS), ("top", TOPS), ("body", BODIES), ("arms", ARMS), ("legs", LEGS),
              ("weapon", WEAPONS), ("shield", SHIELDS)] + [(s, SLOTS[s]) for s in SLOT_CHARS]
    for key, table in checks:
        if o[key] not in table:
            raise ValueError(f"unknown {key} '{o[key]}' ({', '.join(str(k) for k in table if k)})")
    if o["role"] not in ("player", "enemy", "npc"):
        raise ValueError("role must be player, enemy or npc")
    return o


# margins [left, top, right, bottom]: room for hats in a jump and for falling backwards in 'death'
HERO_MARGIN = [16, 12, 14, 0]
MONSTER_MARGIN = [8, 8, 8, 0]


def _pivot(m):
    """Unity pivot (0..1) at the feet: x = 14, y = GROUND in design units."""
    w, h = 28 + m[0] + m[2], 28 + m[1] + m[3]
    return [round((m[0] + 14) / w, 3), round((28 - GROUND + m[3]) / h, 3)]


def _part(pid, shapes, pivot, parent=None, **kw):
    p = {"id": pid, "pivot": list(pivot)}
    if parent:
        p["parent"] = parent
    p["shapes"] = shapes
    p.update(kw)
    return p


def compose(name="hero", preset=None, **over):
    """Return a full character spec for a kit hero (dict)."""
    o = _options(preset, over)
    weapon = o["weapon"]
    act = "shoot" if weapon == "bow" else "attack"
    head_pivot = (14, 14.6)
    parts = [
        _part("shadow", flat(ell([8.4, 24.4, 19.8, 26.2], "x", opacity=0.28)), (14, GROUND)),
        _part("root", [], (14, GROUND)),
    ]
    followers = []
    if o["body"] == "cloak":
        parts.append(_part("cape", [path(CAPE, "S", shade={"dir": "t", "amount": 0.25})], (13, 14.8), "body"))
        followers.append("cape")
    if o["head"] in LONG_HAIR:
        parts.append(_part("hair", [path(LONG_HAIR[o["head"]], "H", shade={"dir": "t", "amount": 0.3})],
                           (10, 7.4), "head"))
        followers.append("hair")
    if o["shield"] != "none":
        parts.append(_part("shield", SHIELDS[o["shield"]](), HAND_B, "arm_back"))
    parts += [
        _part("arm_back", _arm(o["arms"], *ARM_B, HAND_B), ARM_B[0], "body"),
        _part("leg_back", _leg(o["legs"], *LEG_B), LEG_B[0], "root"),
        _part("leg_front", _leg(o["legs"], *LEG_F), LEG_F[0], "root"),
        _part("body", BODIES[o["body"]](), (14, 21.4), "root"),
        _part("head", HEADS[o["head"]](), head_pivot, "body"),
    ]
    top = TOPS[o["top"]]()
    if top:
        parts.append(_part("top", top, head_pivot, "head"))
    if weapon != "none":
        parts.append(_part("weapon", WEAPONS[weapon](), HAND_F, "arm_front"))
    parts.append(_part("arm_front", _arm(o["arms"], *ARM_F, HAND_F), ARM_F[0], "body"))
    if weapon == "bow":
        parts.append(_part("arrow", [line([[16.8, 18.4], [16.8, 26.6]], 0.5, "w"),
                                     poly([[16.2, 26.2], [16.8, 28], [17.4, 26.2]], "O"),
                                     *flat(poly([[16.3, 18.2], [16.8, 19.6], [17.3, 18.2]], "R"))],
                           HAND_F, "arm_front"))
    if weapon in SPELL_TIP:
        tx, ty = SPELL_TIP[weapon]
        parts.append(_part("spark", flat(circ(tx, ty, 3.4, {"radial": [tx, ty, 3.4], "stops": [[0, "G@0.7"],
                                                                                               [1, "G@0"]]}),
                                         _s("star", "G", center=[tx, ty], r=2.6, inner=0.7, points=4, rot=-90),
                                         circ(tx, ty, 0.8, "E")), (tx, ty), "weapon"))
    if weapon in SWING and weapon not in SPELL_TIP:  # staves cast instead of swinging
        r = 9 if weapon == "dagger" else 12.5
        parts.append(_part("smear", flat(
            _s("smear", "O", center=[16, 18], r=r, inner=r - 3.6, start=205, end=345, opacity=0.75),
            _s("smear", "E", center=[16, 18], r=r, inner=r - 1.4, start=240, end=345)), (16, 18), "root"))

    enemy = o["role"] == "enemy"
    windup = 260 if enemy else 40
    anims = _hero_anims(o, act, windup, followers)
    return {
        "name": name,
        "character": {"genre": "platformer", "role": o["role"], "equipment": False, "max_colors": 16,
                      "strike_frame": {act: 1}},
        "size": [28, 28], "scale": 2, "margin": HERO_MARGIN,
        "palette": _palette(o), "outline": {"color": "x", "width": 0.55},
        "unity": {"ppu": 16, "pivot": _pivot(HERO_MARGIN)},
        "kit": {k: o[k] for k in ("head", "top", "body", "arms", "legs", "weapon", "shield", "skin", "hair",
                                  "primary", "secondary", "metal", "role") if o[k] is not None},
        "parts": parts, "animations": anims,
        "effects": {"flash": "E", "silhouette": "x"},
    }


def _hero_anims(o, act, windup, followers):
    weapon = o["weapon"]
    has = {"weapon": weapon != "none", "smear": weapon in SWING and weapon not in SPELL_TIP, "arrow": weapon == "bow",
           "spark": weapon in SPELL_TIP}

    rest = REST_TILT.get(weapon, 0)

    def hide(*names, val=0):  # also holds the weapon at its resting tilt (rotation is clockwise, + = tip forward)
        out = {n: {"visible": val} for n in names if has.get(n)}
        if has["weapon"]:
            out["weapon"] = {"rot": rest}
        return out

    def trail(tracks, rots):  # hair and cape lag one frame behind and swing opposite to the motion
        for f in followers:
            tracks[f] = {"delay": 1, "rot": rots}
        return tracks

    idle = {"frames": 4, "durations": [260, 200, 260, 200], "tracks": trail({
        "body": {"sy": [1, 0.985, 0.97, 0.985]}, "head": {"y": [0, 0.2, 0.4, 0.2]},
        "arm_front": {"rot": [0, 3, 5, 3]}, "arm_back": {"rot": [0, -3, -5, -3]},
        **hide("smear", "arrow", "spark")}, [0, 3, 5, 3])}
    walk = {"frames": 6, "fps": 10, "tracks": trail({
        "root": {"y": [0, -0.5, -0.8, 0, -0.5, -0.8]},
        "leg_front": {"rot": {"keys": [[0, 28], [0.5, -28]], "ease": "smooth"}},
        "leg_back": {"rot": {"keys": [[0, -28], [0.5, 28]], "ease": "smooth"}},
        "arm_front": {"rot": {"keys": [[0, -24], [0.5, 24]], "ease": "smooth"}},
        "arm_back": {"rot": {"keys": [[0, 24], [0.5, -24]], "ease": "smooth"}},
        "head": {"rot": [0, 2, 3, 0, 2, 3]}, **hide("smear", "arrow", "spark")},
        {"keys": [[0, 10], [0.5, 2]], "ease": "smooth"})}
    jump = {"frames": 5, "loop": False, "durations": [80, 80, 140, 80, 80], "tracks": trail({
        "root": {"y": [-1, -3.5, -5, -3.5, -1]},
        "body": {"sy": [1.06, 1.03, 1, 1, 0.97], "sx": [0.95, 0.97, 1, 1, 1.03]},
        "leg_front": {"rot": [-20, -30, -40, -20, 5]}, "leg_back": {"rot": [20, 30, 40, 20, -5]},
        "arm_front": {"rot": [-60, -120, -140, -90, -40]}, "arm_back": {"rot": [-50, -100, -120, -70, -30]},
        **hide("smear", "arrow", "spark")}, [24, 30, 12, -10, -18])}
    hurt = {"frames": 3, "loop": False, "durations": [80, 120, 120], "tracks": trail({
        "root": {"x": [-1.5, -0.8, 0]}, "body": {"rot": [-10, -5, 0]}, "head": {"rot": [-12, -6, 0]},
        "arm_front": {"rot": [20, 10, 0]}, "arm_back": {"rot": [-20, -10, 0]},
        **hide("smear", "arrow", "spark")}, [16, 8, 0])}
    death = {"frames": 5, "loop": False, "durations": [100, 100, 120, 140, 400], "tracks": trail({
        "root": {"rot": [0, -12, -40, -78, -90], "y": [0, 0, -1.6, -4.2, -5], "x": [0, -0.4, -0.8, -1.2, -1.2]},
        "shadow": {"sx": [1, 1.05, 1.15, 1.25, 1.3]}, "head": {"rot": [0, -10, -16, -10, -6]},
        "arm_front": {"rot": [0, 30, 60, 80, 80]}, "arm_back": {"rot": [0, -20, -40, -50, -50]},
        **({"top": {"rot": [0, 12, 30, 50, 56]}} if o["top"] not in (None, "none") else {}),
        **hide("smear", "arrow", "spark")}, [0, 20, 30, 20, 10])}
    player_d = [windup, 50, 160, 100, 100]
    if act == "shoot":
        aim = [-88, -92, -90, -86, -80]
        action = {"frames": 5, "loop": False, "durations": [windup, 60, 160, 100, 100], "tracks": trail({
            "arm_front": {"rot": aim}, "weapon": {"rot": [-a for a in aim]},
            "arm_back": {"rot": [-70, -96, -60, -50, -30]}, "body": {"rot": [-3, -5, 2, 1, 0]},
            "root": {"x": [0, -0.4, -0.8, -0.4, 0]}, "arrow": {"visible": [1, 1, 0, 0, 0]}}, [6, 10, -4, -2, 0])}
    elif has["spark"]:
        action = {"frames": 5, "loop": False, "durations": player_d, "tracks": trail({
            "arm_front": {"rot": [-160, -95, -100, -70, -30]}, "weapon": {"rot": [160, 95, 100, 70, 30 + rest]},
            "arm_back": {"rot": [-30, 20, 15, 10, 0]},
            "body": {"rot": [-6, 6, 7, 4, 1]}, "root": {"x": [-0.6, 0.8, 1, 0.5, 0]},
            "spark": {"visible": [0, 1, 1, 0, 0], "sx": [1, 1.3, 1, 1, 1], "sy": [1, 1.3, 1, 1, 1],
                      "opacity": [1, 1, 0.6, 1, 1]}}, [10, -16, -20, -10, -4])}
    else:
        action = {"frames": 5, "loop": False, "durations": player_d, "tracks": trail({
            "arm_front": {"rot": [150, -60, -80, -50, -15]}, "arm_back": {"rot": [-20, 25, 30, 15, 5]},
            "body": {"rot": [-5, 6, 8, 4, 2]}, "root": {"x": [-0.6, 1, 1.2, 0.6, 0]},
            "head": {"rot": [-4, 3, 4, 2, 0]},
            **({"smear": {"visible": [0, 1, 0, 0, 0]}} if has["smear"] else {}),
            **({"weapon": {"rot": [120, 0, 140, 130, 40 + rest] if weapon in POLES else [120, 0, 170, 160, 60 + rest], **({"visible": [1, 0, 1, 1, 1]} if has["smear"] else {})}}
               if has["weapon"] else {})}, [12, -18, -24, -12, -6])}
    return {"idle": idle, "walk": walk, "walk_left": {"from": "walk", "flip_x": True}, "jump": jump,
            act: action, "hurt": hurt, "death": death}


# ------------------------------------------------------------------ monsters
def _slime():
    body = [path("M5.6 25 C5 19.6 8.6 14 14 14 C19.4 14 23 19.6 22.4 25 Z", "R",
                 shade={"dir": "tl", "amount": 0.3}, gloss={"opacity": 0.5, "size": 0.35}),
            *flat(ell([8.4, 16.4, 11.6, 18.4], "E", opacity=0.55),
                  ell([14.6, 18.2, 16.4, 21], "e"), ell([18, 18.4, 19.6, 21], "e"),
                  circ(15.2, 18.9, 0.4, "E"), circ(18.5, 19, 0.35, "E"),
                  line([[15.8, 22.4], [17, 23], [18.2, 22.4]], 0.45, "e"))]
    return [_part("shadow", flat(ell([5.4, 24.4, 22.6, 26.2], "x", opacity=0.28)), (14, GROUND)),
            _part("body", body, (14, GROUND))]


def _bat():
    wing = "M0 0 C-2.6 -3.8 -6.6 -4.6 -9.2 -2.6 C-8 -1.6 -7.8 -0.4 -8.2 0.8 C-6.8 0 -5.6 0.4 -5 1.6 " \
           "C-3.8 0.6 -2.4 0.8 -1.6 2 Z"

    def w(x, y, flip, fill):
        return [path(wing, fill, shade={"dir": "t", "amount": 0.25},
                     transform={"translate": [x, y], "scale": [-1 if flip else 1, 1]})]
    return [_part("shadow", flat(ell([9.6, 24.6, 18.4, 26], "x", opacity=0.22)), (14, GROUND)),
            _part("body", [], (14, 13)),
            _part("wing_back", w(12.8, 12.4, False, "p"), (12.8, 12.4), "body"),
            _part("torso", [circ(14, 13, 3.6, "P", shade=SH, gloss=0.3),
                            poly([[11.4, 10.8], [11.8, 7.4], [13.4, 10]], "P"),
                            poly([[14.8, 10], [16.6, 7.2], [16.8, 10.8]], "P"),
                            *flat(ell([14.4, 11.6, 15.8, 13.4], "r"), ell([16.2, 11.6, 17.2, 13.2], "r"),
                                  circ(14.9, 12.1, 0.3, "E"), poly([[15.2, 14.6], [15.6, 15.6], [16, 14.6]], "E"))],
                  (14, 13), "body"),
            _part("wing_front", w(15.4, 12.6, True, "P"), (15.4, 12.6), "body")]


def _ghost():
    sheet = ("M7.6 22.6 C7 14 9.2 7.4 14.4 7.4 C19.6 7.4 21.8 13 21.2 21.4 C20.2 23 19.2 21.6 18.4 22.8 "
             "C17.4 24.4 16.2 22.4 15.2 23.6 C14 25 12.8 22.6 11.6 23.8 C10.4 25 9.2 22.4 7.6 22.6 Z")
    return [_part("shadow", flat(ell([8.4, 24.6, 20.4, 26], "x", opacity=0.2)), (14, GROUND)),
            _part("body", [path(sheet, "T", shade={"dir": "tl", "amount": 0.25}, gloss={"opacity": 0.5, "size": 0.3}),
                           *flat(ell([14.8, 11.6, 16.6, 14.6], "e"), ell([18, 11.8, 19.4, 14.4], "e"),
                                 ell([15.8, 16, 18.2, 18.6], "e"))], (14, 16))]


def _mushroom():
    return [_part("shadow", flat(ell([7.6, 24.4, 20.4, 26.2], "x", opacity=0.28)), (14, GROUND)),
            _part("stem", [rr([10.6, 15.4, 17.6, 25], "B", [2, 2, 1.6, 1.6], shade=SH),
                           *flat(ell([13.6, 18, 14.9, 20.4], "e"), ell([15.9, 18, 17, 20.2], "e"),
                                 line([[14.4, 21.6], [16.4, 21.8]], 0.4, "e"))], (14, GROUND)),
            _part("cap", [path("M4.6 16.6 C4.2 10.4 8.6 6.4 14.2 6.4 C19.8 6.4 24 10.4 23.4 16.6 "
                               "C19.6 17.8 8.6 17.8 4.6 16.6 Z", "P", shade={"dir": "tl", "amount": 0.25},
                               gloss={"opacity": 0.4, "size": 0.3}),
                          *flat(ell([8, 9.4, 10.6, 11.6], "E"), ell([13.4, 7.6, 15.8, 9.4], "E"),
                                ell([17.6, 10.4, 20.2, 12.6], "E"), ell([10.6, 13.2, 12.4, 14.6], "E"))],
                  (14, 16.4), "stem")]


def _wisp():
    flame = ("M14 8 C15.2 10.6 18.8 12 18.8 16.2 C18.8 19.4 16.6 21.4 14 21.4 C11.4 21.4 9.2 19.4 9.2 16.2 "
             "C9.2 13.6 11 12.4 11.6 10.8 C12.4 12 12.8 12.6 13.4 12.8 C13.2 11.2 13.4 9.4 14 8 Z")
    return [_part("shadow", flat(ell([10, 24.6, 18, 26], "x", opacity=0.2)), (14, GROUND)),
            _part("body", flat(circ(14, 16.4, 7, {"radial": [14, 16.4, 7], "stops": [[0, "R@0.55"], [1, "R@0"]]}),
                               path(flame, "R"),
                               path(flame, "T", transform={"scale": 0.62, "origin": [14, 21]}),
                               circ(14, 17.6, 1.6, "E"),
                               ell([12.4, 15.8, 13.4, 17.6], "e"), ell([14.8, 15.8, 15.8, 17.6], "e")),
                  (14, 18))]


MONSTERS = {"slime": (_slime, dict(primary="green")), "bat": (_bat, dict(primary="purple")),
            "ghost": (_ghost, dict(secondary="white")), "mushroom": (_mushroom, dict(primary="red")),
            "wisp": (_wisp, dict(primary="teal", secondary="white"))}


def _monster_anims(kind):
    if kind == "slime":
        return {
            "idle": {"frames": 4, "durations": [260, 200, 260, 200], "tracks": {
                "body": {"sy": [1, 0.94, 0.9, 0.94], "sx": [1, 1.06, 1.11, 1.06]}}},
            "walk": {"frames": 6, "fps": 10, "tracks": {
                "body": {"y": [0, -2, -4, -3, 0, 0], "sy": [0.85, 1.12, 1.08, 1, 0.82, 0.92],
                         "sx": [1.17, 0.9, 0.93, 1, 1.2, 1.08]},
                "shadow": {"sx": [1, 0.85, 0.75, 0.8, 1, 1]}}},
            "attack": {"frames": 5, "loop": False, "durations": [260, 60, 140, 100, 100], "tracks": {
                "body": {"sy": [0.78, 1.15, 0.95, 1, 1], "sx": [1.25, 0.88, 1.05, 1, 1], "x": [-1.5, 3, 4, 1.5, 0]}}},
            "hurt": {"frames": 3, "loop": False, "durations": [80, 120, 120], "tracks": {
                "body": {"x": [-2, -1, 0], "sx": [0.85, 0.95, 1], "sy": [1.15, 1.05, 1]}}},
            "death": {"frames": 5, "loop": False, "durations": [100, 100, 120, 140, 300], "tracks": {
                "body": {"sy": [0.8, 0.6, 0.4, 0.25, 0.2], "sx": [1.2, 1.4, 1.6, 1.7, 1.7],
                         "fade": [0, 0.1, 0.3, 0.6, 0.85]}}},
        }
    if kind == "bat":
        flap_b, flap_f = [-30, 10, 40, 10], [30, -10, -40, -10]
        return {
            "idle": {"frames": 4, "fps": 10, "tracks": {
                "body": {"y": [0, -0.6, -1, -0.6]}, "wing_back": {"rot": flap_b}, "wing_front": {"rot": flap_f},
                "shadow": {"sx": [1, 0.95, 0.9, 0.95]}}},
            "walk": {"frames": 4, "fps": 12, "tracks": {
                "body": {"y": [0, -1, -1.4, -1], "x": [0, 0.4, 0.8, 0.4], "rot": 10},
                "wing_back": {"rot": flap_b}, "wing_front": {"rot": flap_f}}},
            "attack": {"frames": 5, "loop": False, "durations": [260, 60, 140, 100, 100], "tracks": {
                "body": {"y": [-2, 3, 4, 1, 0], "x": [-2, 3, 4, 2, 0], "rot": [-20, 30, 35, 15, 0]},
                "wing_back": {"rot": [-50, 40, 40, 10, 0]}, "wing_front": {"rot": [50, -40, -40, -10, 0]}}},
            "hurt": {"frames": 3, "loop": False, "durations": [80, 120, 120], "tracks": {
                "wing_back": {"rot": [40, 10, 0]}, "wing_front": {"rot": [-40, -10, 0]},
                "body": {"x": [-2, -1, 0], "rot": [-15, -8, 0]}}},
            "death": {"frames": 5, "loop": False, "durations": [100, 100, 100, 120, 300], "tracks": {
                "body": {"y": [0, 3, 6, 9, 9.6], "rot": [30, 90, 150, 180, 180]},
                "wing_back": {"rot": [0, 30, 60, 60, 60]}, "wing_front": {"rot": [0, -30, -60, -60, -60]}}},
        }
    if kind == "ghost":
        return {
            "idle": {"frames": 4, "durations": [240, 200, 240, 200], "tracks": {
                "body": {"y": [-1, -2, -3, -2], "rot": [0, -3, 0, 3], "opacity": 0.9}}},
            "walk": {"frames": 6, "fps": 10, "tracks": {
                "body": {"y": [-1, -2, -3, -3, -2, -1], "rot": 8, "x": [0, 0, 1, 1, 0, 0], "opacity": 0.9}}},
            "attack": {"frames": 5, "loop": False, "durations": [260, 60, 120, 100, 100], "tracks": {
                "body": {"sx": [0.9, 1.15, 1.1, 1, 1], "sy": [1.1, 0.88, 0.92, 1, 1], "x": [-3, 4, 5, 2, 0],
                         "y": [-2, -1, -1, -2, -2]}}},
            "hurt": {"frames": 3, "loop": False, "durations": [80, 120, 120], "tracks": {
                "body": {"x": [-3, -1, 0], "fade": [0.4, 0.2, 0]}}},
            "death": {"frames": 5, "loop": False, "durations": [100, 100, 120, 140, 300], "tracks": {
                "body": {"y": [-2, -4, -6, -8, -9], "fade": [0.1, 0.3, 0.55, 0.8, 0.95]}}},
        }
    if kind == "mushroom":
        return {
            "idle": {"frames": 4, "durations": [240, 200, 240, 200], "tracks": {
                "cap": {"y": [0, 0.3, 0.6, 0.3], "delay": 1}, "stem": {"sy": [1, 0.98, 0.96, 0.98]}}},
            "walk": {"frames": 6, "fps": 10, "tracks": {
                "stem": {"y": [0, -1.4, -2, -1.4, 0, 0], "rot": [-5, 0, 5, 0, -5, 0]},
                "cap": {"rot": [5, 0, -5, 0, 5, 0]}, "shadow": {"sx": [1, 0.9, 0.85, 0.9, 1, 1]}}},
            "attack": {"frames": 5, "loop": False, "durations": [260, 60, 120, 100, 100], "tracks": {
                "stem": {"rot": [-12, 16, 20, 8, 0], "x": [-2, 2.4, 3, 1, 0]}, "cap": {"rot": [-10, 14, 18, 5, 0]}}},
            "hurt": {"frames": 3, "loop": False, "durations": [80, 120, 120], "tracks": {
                "stem": {"rot": [-12, -6, 0], "x": [-2, -1, 0]}}},
            "death": {"frames": 5, "loop": False, "durations": [100, 100, 120, 140, 300], "tracks": {
                "stem": {"sy": [0.9, 0.75, 0.6, 0.5, 0.45], "sx": [1.08, 1.15, 1.2, 1.25, 1.25]},
                "cap": {"rot": [0, -10, -20, -25, -25]}}},
        }
    return {  # wisp
        "idle": {"frames": 4, "fps": 8, "tracks": {
            "body": {"y": [-1, -2, -3, -2], "sy": [1, 1.07, 1, 0.94], "sx": [1, 0.94, 1, 1.06]}}},
        "walk": {"frames": 4, "fps": 12, "tracks": {
            "body": {"y": [-1, -3, -2, -1], "rot": [10, 12, 8, 10], "sy": [1.04, 1.08, 1, 1.04],
                     "sx": [0.96, 0.93, 1, 0.96]}}},
        "attack": {"frames": 5, "loop": False, "durations": [260, 60, 120, 100, 100], "tracks": {
            "body": {"sy": [0.86, 1.18, 1.1, 1, 1], "sx": [1.16, 0.86, 0.91, 1, 1], "x": [-2, 4, 5, 2, 0],
                     "y": [-1, -2, -2, -1, -1]}}},
        "hurt": {"frames": 3, "loop": False, "durations": [80, 120, 120], "tracks": {
            "body": {"x": [-2, -1, 0], "sy": [0.85, 0.95, 1], "sx": [1.15, 1.05, 1]}}},
        "death": {"frames": 5, "loop": False, "durations": [100, 100, 120, 140, 300], "tracks": {
            "body": {"sy": [1.2, 1.3, 1.1, 0.8, 0.5], "sx": [0.9, 0.8, 0.7, 0.6, 0.5],
                     "erode": [0, 0.25, 0.5, 0.75, 0.95], "y": [-2, -4, -6, -7, -8]}}},
    }


def compose_monster(name, kind, **over):
    """Return a full enemy spec for a kit monster (slime, bat, ghost, mushroom, wisp)."""
    if kind not in MONSTERS:
        raise ValueError(f"unknown monster '{kind}' ({', '.join(MONSTERS)})")
    build, colours = MONSTERS[kind]
    o = dict(DEFAULTS, **colours)
    o.update({k: v for k, v in over.items() if v is not None and k in SLOT_CHARS})
    for s in SLOT_CHARS:
        if o[s] not in SLOTS[s]:
            raise ValueError(f"unknown {s} '{o[s]}' ({', '.join(SLOTS[s])})")
    return {
        "name": name,
        # creatures lunge with their whole body (no smear) and may float or bob freely
        "character": {"genre": "platformer", "role": "enemy", "body": "creature", "equipment": False,
                      "max_colors": 16, "strike_frame": {"attack": 1}},
        "size": [28, 28], "scale": 2, "margin": MONSTER_MARGIN,
        "palette": _palette(o), "outline": {"color": "x", "width": 0.55},
        "unity": {"ppu": 16, "pivot": _pivot(MONSTER_MARGIN)},
        "kit": {"monster": kind, **{k: o[k] for k in SLOT_CHARS}},
        "parts": build(), "animations": _monster_anims(kind),
        "effects": {"flash": "E", "silhouette": "x"},
    }


# ------------------------------------------------------------------ CLI helpers
def describe():
    lines = ["VectorForge chibi kit (vector pieces, 28 x 28 design cell, facing right)", ""]
    lines.append("presets:  " + ", ".join(PRESETS))
    lines.append("monsters: " + ", ".join(MONSTERS) + "  (use --preset slime, etc.)")
    for key, table in (("head", HEADS), ("top", TOPS), ("body", BODIES), ("arms", ARMS), ("legs", LEGS),
                       ("weapon", WEAPONS), ("shield", SHIELDS)):
        lines.append(f"--{key}: " + ", ".join(str(k) for k in table if k))
    for slot in SLOT_CHARS:
        lines.append(f"--{slot}: " + ", ".join(SLOTS[slot]))
    lines.append("--role: player, enemy, npc")
    return "\n".join(lines)


def write_kit_spec(out, preset=None, opts=None):
    """Write a kit spec to 'out' and return its path."""
    opts = dict(opts or {})
    name = os.path.splitext(os.path.basename(out))[0]
    if preset in MONSTERS:
        spec = compose_monster(name, preset, **opts)
    else:
        spec = compose(name, preset, **opts)
    d = os.path.dirname(out)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(spec, f, indent=1)
        f.write("\n")
    return out


def register(vf):
    global VF
    VF = vf
