"""VectorForge tests: the vector core, spec validation, every example, and golden files.

    python tests/test_vectorforge.py -v
    VF_UPDATE_GOLDEN=1 python tests/test_vectorforge.py     (after an intended visual change)

Golden hashes are made with the Pillow version pinned in requirements-dev.txt.
"""

import glob
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "plugins", "vector-forge", "skills", "vector-forge")
sys.path.insert(0, os.path.join(SKILL, "scripts"))

import vectorforge as vf  # noqa: E402
import vfcore as vc  # noqa: E402
import vftrace  # noqa: E402
import vfenv  # noqa: E402
import vfkit  # noqa: E402
import vfinterior  # noqa: E402
import vfscene  # noqa: E402
import vfactor  # noqa: E402
import vfui  # noqa: E402
import vfmagic  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

EXAMPLES = sorted(glob.glob(os.path.join(SKILL, "examples", "*.json")))
GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "golden.json")
GOLDEN_SPECS = ["slime", "ui_button", "vfx_explosion", "humanoid"]
# Examples whose lint list is allowed to be non-empty, with the reason.
LINT_EXPECTED = {"topdown_hero": "shows the genre lint: a top-down player without attack/hurt"}


def sha(data):
    return hashlib.sha256(data).hexdigest()[:16]


def spec(**kw):
    base = {"name": "t", "size": [16, 16], "parts": [{"id": "a", "shapes": [{"type": "rect", "box": [4, 4, 12, 12], "fill": "8"}]}]}
    base.update(kw)
    return base


def read_json(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return json.load(f)


def load(*parts):
    with Image.open(os.path.join(*parts)) as im:
        return im.convert("RGBA")


def render_dict(d, **kw):
    tmp = tempfile.mkdtemp()
    p = os.path.join(tmp, d["name"] + ".json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f)
    return vf.render(p, os.path.join(tmp, "out"), **kw), os.path.join(tmp, "out")


class Core(unittest.TestCase):
    def test_colours(self):
        self.assertEqual(vc.parse_hex("#1a1c2c"), (26, 28, 44, 255))
        self.assertEqual(vc.parse_hex("fff8"), (255, 255, 255, 136))
        self.assertEqual(vc.to_hex((26, 28, 44, 255)), "#1a1c2c")
        ramp = vc.hue_shift_ramp(vc.parse_hex("#e0a070"), 5)
        self.assertEqual(len(ramp), 5)
        self.assertLess(vc.luminance(ramp[0]), vc.luminance(ramp[-1]))

    def test_matrices(self):
        m = vc.around(10, 10, vc.rotate(90))
        x, y = vc.apply(m, 20, 10)
        self.assertAlmostEqual(x, 10, places=6)
        self.assertAlmostEqual(y, 20, places=6)
        self.assertTrue(vc.is_identity(vc.mul(vc.translate(3, 4), vc.translate(-3, -4))))

    def test_svg_path_parser(self):
        cmds = vc.parse_svg_path("M0 0 h10 v10 H0 Z m2 2 c1 0 2 1 2 2 s1 2 2 2 q1 1 2 0 t2 0 a3 3 0 0 1 3 3")
        self.assertEqual(cmds[0], ("M", 0.0, 0.0))
        self.assertIn("Z", [c[0] for c in cmds])
        self.assertTrue(all(c[0] in "MLCZ" for c in cmds))
        bb = vc.path_bbox(vc.parse_svg_path("M1 2 L9 2 L9 8 Z"))
        self.assertEqual(tuple(round(v, 6) for v in bb), (1, 2, 9, 8))

    def test_rasterize_coverage(self):
        nodes = [vc.Shape(vc.p_rect(0, 0, 5, 10), fill=(255, 0, 0, 255))]
        im = vc.rasterize(nodes, 10, 10, 40, 40)
        self.assertEqual(im.size, (40, 40))
        self.assertEqual(im.getpixel((5, 20))[3], 255)
        self.assertEqual(im.getpixel((35, 20))[3], 0)
        # an anti-aliased edge: half-covered pixels are partly transparent
        nodes = [vc.Shape(vc.p_rect(0, 0, 5.5, 10), fill=(255, 0, 0, 255))]
        a = vc.rasterize(nodes, 10, 10, 10, 10).getpixel((5, 5))[3]
        self.assertTrue(60 < a < 200, a)

    def test_evenodd_hole(self):
        ring = vc.p_rect(0, 0, 10, 10) + vc.p_rect(3, 3, 7, 7)
        im = vc.rasterize([vc.Shape(ring, fill=(0, 0, 255, 255), rule="evenodd")], 10, 10, 20, 20)
        self.assertEqual(im.getpixel((10, 10))[3], 0)
        self.assertEqual(im.getpixel((2, 2))[3], 255)

    def test_svg_writer(self):
        nodes = [vc.Shape(vc.p_ellipse(5, 5, 4), fill=vc.Radial(5, 5, 4, 4, [(0, (255, 255, 255, 255)), (1, (0, 0, 0, 0))]))]
        svg = vc.to_svg(nodes, 10, 10, 100, 100, title="t")
        self.assertTrue(svg.startswith("<svg") or svg.startswith("<?xml"))
        self.assertIn("radialGradient", svg)
        self.assertIn('viewBox="0 0 10 10"', svg)

    def test_animated_svg(self):
        f = [[vc.Shape(vc.p_rect(0, 0, 4, 4), fill=(255, 0, 0, 255))], [vc.Shape(vc.p_rect(4, 4, 8, 8), fill=(0, 255, 0, 255))]]
        svg = vc.animated_svg(f, [100, 200], 8, 8, 64, 64, loop=True, title="a")
        self.assertIn("<animate", svg)
        self.assertIn("indefinite", svg)


class Spec(unittest.TestCase):
    def test_palette_and_colours(self):
        pal = vf.build_palette({"$base": "sweetie16", "$ramps": {"skin": {"base": "#e0a070", "steps": 4}}, "x": "#102030"})
        self.assertIn("skin3", pal)
        self.assertEqual(vf.color(pal, "x"), (16, 32, 48, 255))
        self.assertIn(vf.color(pal, "0@0.5")[3], (127, 128))
        with self.assertRaises(vf.SpecError):
            vf.color(pal, "nope")

    def test_track_values(self):
        self.assertEqual(vf.track_value([1, 2, 3], 1, 3, 0, True), 2)
        self.assertEqual(vf.track_value(5, 1, 3, 0, True), 5)
        self.assertAlmostEqual(vf.track_value([[0, 0], [0.5, 10]], 1, 4, 0, True), 5)
        self.assertEqual(vf.track_value({"values": [7, 8]}, 1, 2, 0, True), 8)
        self.assertEqual(vf.track_value({"values": [7, 8], "delay": 1}, 1, 2, 0, True), 7)
        with self.assertRaises(vf.SpecError):
            vf.track_value([1, 2], 0, 3, 0, True)

    def test_validation_errors(self):
        for bad in (spec(size=[0, 4]),
                    spec(parts=[{"id": "a", "parent": "zz", "shapes": []}]),
                    spec(parts=[{"id": "a", "shapes": [{"type": "unknown"}]}]),
                    spec(nine_slice=[1, 2])):
            with self.assertRaises(vf.SpecError, msg=json.dumps(bad)[:80]):
                render_dict(bad)

    def test_parent_cycle(self):
        with self.assertRaises(vf.SpecError):
            vf.validate(spec(parts=[{"id": "a", "parent": "b", "shapes": []}, {"id": "b", "parent": "a", "shapes": []}]))

    def test_outputs_and_scale(self):
        d = spec(name="box", scale=4, export_scales=[8], margin=2,
                 animations={"idle": {"frames": 2, "fps": 4, "tracks": {"a": {"rot": [0, 45]}}},
                             "still": {"frames": 1}})
        res, out = render_dict(d, write_frames=True)
        meta = read_json(out, "box_sheet.json")
        self.assertEqual(meta["meta"]["app"], "VectorForge")
        self.assertEqual(meta["frames"][0]["frame"]["w"], (16 + 4) * 4)
        self.assertEqual([t["name"] for t in meta["meta"]["frameTags"]], ["idle", "still"])
        for f in ("box_sheet.png", "box_sheet.svg", "box_idle.svg", "box_idle.gif", "box_still.png",
                  "box_still.svg", "box_preview.png", "svg/box_idle_0.svg", "x8/box_sheet.png"):
            self.assertTrue(os.path.exists(os.path.join(out, f)), f)
        with Image.open(os.path.join(out, "box_sheet.png")) as a, Image.open(os.path.join(out, "x8", "box_sheet.png")) as b:
            self.assertEqual((b.size[0], b.size[1]), (a.size[0] * 2, a.size[1] * 2))

    def test_recolor_follows_shading(self):
        d = spec(name="rc", parts=[{"id": "a", "shapes": [{"type": "circle", "center": [8, 8], "r": 6, "fill": "9", "shade": True}]}],
                 recolors={"red": {"9": "2"}}, effects={"flash": True})
        res, out = render_dict(d)
        base, red = load(out, "rc_sheet.png"), load(out, "rc_red_sheet.png")
        cx, cy = base.size[0] // 2, base.size[1] // 2
        b, r = base.getpixel((cx, cy)), red.getpixel((cx, cy))
        self.assertGreater(b[2], b[0])   # blue
        self.assertGreater(r[0], r[2])   # red
        flash = load(out, "rc_flash_sheet.png").getpixel((cx, cy))
        self.assertEqual(flash[:3], (255, 255, 255))

    def test_layers_split(self):
        d = spec(name="ly", parts=[{"id": "body", "shapes": [{"type": "rect", "box": [2, 2, 8, 14], "fill": "8"}]},
                                   {"id": "sword", "shapes": [{"type": "rect", "box": [10, 2, 14, 14], "fill": "c"}]}],
                 layers={"sword": ["sword"]})
        res, out = render_dict(d)
        base, lay = load(out, "ly_sheet.png"), load(out, "ly_sword_sheet.png")
        self.assertEqual(base.size, lay.size)
        x = int(12 / 16 * base.size[0])
        self.assertEqual(base.getpixel((x, base.size[1] // 2))[3], 0)
        self.assertEqual(lay.getpixel((x, lay.size[1] // 2))[3], 255)

    def test_nine_slice_meta(self):
        d = spec(name="ns", scale=2, nine_slice=[3, 3, 3, 3], ui={"role": "panel"},
                 parts=[{"id": "a", "shapes": [{"type": "bevel", "box": [0, 0, 16, 16], "fill": "e", "stroke": "0"}]}])
        res, out = render_dict(d)
        meta = read_json(out, "ns_sheet.json")["meta"]
        self.assertEqual(meta["unity_border_LBRT"], [6, 6, 6, 6])
        self.assertEqual(meta["godot_patch_margins"]["left"], 6)

    def test_trace(self):
        im = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
        for x in range(4, 16):
            for y in range(4, 16):
                im.putpixel((x, y), (200, 40, 40, 255))
        for x in range(8, 12):
            for y in range(8, 12):
                im.putpixel((x, y), (0, 0, 0, 0))
        nodes, _ = vftrace.trace_image(im, 2, (0, 0, 20, 20))
        shapes = list(vc.walk_shapes(nodes))
        self.assertTrue(shapes)
        r = vc.rasterize(nodes, 20, 20, 20, 20)
        self.assertEqual(r.getpixel((10, 10))[3], 0)      # the hole stays a hole
        self.assertGreater(r.getpixel((5, 5))[3], 200)

    def test_template_list(self):
        names = vf.list_templates()
        self.assertIn("humanoid", names)
        self.assertIn("ui_button", names)


class Examples(unittest.TestCase):
    def test_every_example_renders_clean(self):
        self.assertGreaterEqual(len(EXAMPLES), 40)
        tmp = tempfile.mkdtemp()
        for p in EXAMPLES:
            name = os.path.splitext(os.path.basename(p))[0]
            with self.subTest(example=name):
                res = vf.render(p, os.path.join(tmp, name))
                if name in LINT_EXPECTED:
                    self.assertTrue(res["lint"], f"{name}: {LINT_EXPECTED[name]}")
                else:
                    self.assertEqual(res["lint"], [], f"{name} lint: {res['lint']}")
                main = res["svg"] if isinstance(res.get("svg"), str) else os.path.join(tmp, name, f"{res['name']}_sheet.svg")  # tilesets write an atlas
                self.assertTrue(os.path.exists(main))


class Environments(unittest.TestCase):
    """Backgrounds by layers and pieces, tilesets, scenery generators (vfenv, vfgen)."""

    def test_blob_masks(self):
        self.assertEqual(len(vfenv.BLOB_MASKS), 47)
        self.assertEqual(vfenv.reduce_mask(255), 255)
        self.assertEqual(vfenv.reduce_mask(2), 0)            # a corner alone does not count
        self.assertEqual(vfenv.reduce_mask(1 | 2 | 4), 7)    # ... it does between its two edges

    def test_tileset(self):
        tmp = tempfile.mkdtemp()
        res = vf.render(os.path.join(SKILL, "examples", "tileset_grass.json"), tmp)
        self.assertEqual(res["lint"], [])
        meta = read_json(res["json"])
        self.assertEqual(len(meta["tiles"]), 47 * 3)
        lookup = meta["meta"]["lookup"]
        self.assertEqual(len(lookup), 256)
        self.assertTrue(all(0 <= i < 47 for i in lookup.values()))
        self.assertTrue(meta["meta"]["rule_tiles"])
        for t in meta["tiles"][:5]:
            self.assertTrue(os.path.exists(os.path.join(tmp, t["svg"])))

    def test_background_pieces_and_wrap(self):
        tmp = tempfile.mkdtemp()
        res = vf.render(os.path.join(SKILL, "examples", "bg_forest_far.json"), tmp)
        self.assertEqual(res["lint"], [])
        d = res["pieces"] if isinstance(res["pieces"], str) else None
        pj = d if d and d.endswith(".json") else glob.glob(os.path.join(tmp, "*_pieces", "*_pieces.json"))[0]
        info = read_json(pj)
        self.assertGreaterEqual(len(info["pieces"]), 5)      # the layer plus each tree as its own piece
        for pc in info["pieces"]:
            self.assertTrue(os.path.exists(os.path.join(os.path.dirname(pj), pc["png"])))
        # the layer tiles horizontally: its left and right columns match
        meta = read_json(tmp, res["name"] + "_sheet.json")
        f = meta["frames"][0]["frame"]
        im = load(tmp, res["name"] + "_sheet.png").crop((f["x"], f["y"], f["x"] + f["w"], f["y"] + f["h"]))
        left = [im.getpixel((0, y))[3] for y in range(im.height)]
        right = [im.getpixel((im.width - 1, y))[3] for y in range(im.height)]
        self.assertLess(sum(abs(a - b) for a, b in zip(left, right)) / len(left), 24)

    def test_haze_moves_colours_toward_the_sky(self):
        d = spec(name="hz", background={"depth": 0.5, "haze": {"color": "c", "amount": 0.5}})
        res, out = render_dict(d)
        im = load(out, "hz_sheet.png")
        r, g, b, a = im.getpixel((im.width // 2, im.height // 2))
        want = [(int(x, 16) + int(y, 16)) / 2 for x, y in (("29", "f4"), ("36", "f4"), ("6f", "f4"))]
        for got, w in zip((r, g, b), want):
            self.assertAlmostEqual(got, w, delta=6)

    def test_every_generator_has_an_example(self):
        text = ""
        for p in EXAMPLES:
            with open(p, encoding="utf-8") as f:
                text += f.read()
        for kind in vf.GENERATOR_SHAPES:
            with self.subTest(kind=kind):
                self.assertIn(f'"type": "{kind}"', text)


class Interiors(unittest.TestCase):
    """Rooms by pieces: floors, walls, room border autotile and furniture, with animated props (vfinterior)."""

    def test_home_example(self):
        tmp = tempfile.mkdtemp()
        res = vf.render(os.path.join(SKILL, "examples", "interior_home.json"), tmp)
        self.assertEqual(res["lint"], [])
        self.assertEqual(res["sizes"], [16, 32, 64])
        for want in ("prop_clock", "prop_plant", "prop_window", "prop_floor_lamp", "prop_stove"):
            self.assertIn(want, res["animations"])
        doc = read_json(tmp, "home_32_atlas.json")
        names = {sp["name"] for sp in doc["sprites"]}
        self.assertIn("home_32_prop_bed", names)
        self.assertIn("home_32_prop_clock_f1", names)
        bed = next(sp for sp in doc["sprites"] if sp["name"] == "home_32_prop_bed")
        self.assertEqual(bed["pivot"], [0.5, 0.0])
        self.assertEqual((bed["w"], bed["h"]), (64, 64))            # a double bed is 2 x 2 tiles
        kinds = {rt["kind"] for rt in doc["meta"]["rule_tiles"]}
        self.assertEqual(kinds, {"floor", "wall"})
        clock = next(a for a in doc["meta"]["animations"] if a["name"] == "prop_clock")
        self.assertEqual(len(clock["sprites"]), 8)
        self.assertTrue(all(n in names for n in clock["sprites"]))
        with Image.open(os.path.join(tmp, "home_32_atlas.png")) as im:
            self.assertEqual(im.size, (doc["meta"]["size"]["w"], doc["meta"]["size"]["h"]))
            for sp in doc["sprites"]:
                self.assertLessEqual(sp["x"] + sp["w"], im.width)
                self.assertLessEqual(sp["y"] + sp["h"], im.height)
        border = read_json(tmp, "home_32_border_tileset.json")
        self.assertEqual(len(border["tiles"]), 47)
        self.assertEqual(len(border["meta"]["lookup"]), 256)
        for t in border["tiles"][:3]:
            self.assertTrue(os.path.exists(os.path.join(tmp, t["svg"])))
        with open(os.path.join(tmp, "svg", "home_prop_clock.svg"), encoding="utf-8") as f:
            self.assertIn("<animate", f.read())                     # the clock ticks in its own SVG
        with open(os.path.join(tmp, "home_demo.svg"), encoding="utf-8") as f:
            demo = f.read()
        self.assertIn("<use ", demo)                                # each tile is drawn once and reused
        self.assertIn("<animate", demo)
        self.assertLess(len(demo), 2_000_000)
        self.assertTrue(os.path.exists(res["gif"]))

    def test_every_floor_wall_and_prop(self):
        pal = vf.build_palette("forge")
        col = lambda c: vf.color(pal, c)  # noqa: E731
        ramp = [col(c) for c in ("d0", "d1", "d2", "d3")]
        for kind in vfinterior.FLOORS:
            with self.subTest(floor=kind):
                im = vc.rasterize(vfinterior.floor_nodes(kind, ramp), 16, 16, 32, 32)
                self.assertEqual(im.getbbox(), (0, 0, 32, 32))      # covers the whole tile
                self.assertEqual(min(a for *_, a in im.getdata()), 255)
        for kind in vfinterior.WALLS:
            with self.subTest(wall=kind):
                im = vc.rasterize(vfinterior.wall_nodes(kind, ramp, 3), 16, 48, 16, 48)
                self.assertEqual(im.getbbox(), (0, 0, 16, 48))
        ol = col("m0")
        pieces = []
        for kind in vfinterior.PROPS:
            w, h = vfinterior.prop_size(kind, {})
            for t in (0.0, 0.5):
                nodes = vfinterior.prop_nodes(kind, {"on": True}, col, ol, t)
                pieces.append(vfinterior.Piece(f"prop_{kind}", [nodes], w * 16, h * 16, "props", kind))
                with self.subTest(prop=kind, t=t):
                    im = vc.rasterize(nodes, w * 16, h * 16, w * 32, h * 32)
                    self.assertIsNotNone(im.getbbox())
        self.assertEqual(vfinterior.lint_interior(pieces), [])

    def test_floors_are_seamless(self):
        pal = vf.build_palette("forge")
        ramp = [vf.color(pal, c) for c in ("s0", "s1", "s2", "s3")]

        def col_diff(im, a, b, horizontal=True):
            px = im.load()
            n = im.width if not horizontal else im.height
            tot = 0
            for i in range(n):
                p, q = (px[a, i], px[b, i]) if horizontal else (px[i, a], px[i, b])
                tot += sum(abs(p[c] - q[c]) for c in range(3))
            return tot / n

        for kind in vfinterior.FLOORS:
            with self.subTest(floor=kind):
                im = vc.rasterize(vfinterior.floor_nodes(kind, ramp, 3), 16, 16, 64, 64)
                inner = max(col_diff(im, x, x + 1) for x in range(63))
                inner_y = max(col_diff(im, y, y + 1, False) for y in range(63))
                # the wrap-around seam is no harsher than the strongest edge inside the tile
                self.assertLessEqual(col_diff(im, 63, 0), inner + 1)
                self.assertLessEqual(col_diff(im, 63, 0, False), inner_y + 1)

    def test_animation_moves_and_still_props_stay(self):
        pal = vf.build_palette("forge")
        col = lambda c: vf.color(pal, c)  # noqa: E731
        ol = col("m0")
        a = vc.rasterize(vfinterior.prop_nodes("clock", {}, col, ol, 0.0), 16, 16, 64, 64)
        b = vc.rasterize(vfinterior.prop_nodes("clock", {}, col, ol, 0.25), 16, 16, 64, 64)
        self.assertNotEqual(a.tobytes(), b.tobytes())
        a = vc.rasterize(vfinterior.prop_nodes("plant", {"animate": False}, col, ol, 0.0), 16, 32, 32, 64)
        b = vc.rasterize(vfinterior.prop_nodes("plant", {"animate": False}, col, ol, 0.25), 16, 32, 32, 64)
        self.assertEqual(a.tobytes(), b.tobytes())
        self.assertFalse(vfinterior.prop_animated("stove", {}))      # a stove burns only when it is on
        self.assertTrue(vfinterior.prop_animated("stove", {"on": True}))

    def test_wall_rule_tile(self):
        rt = vfinterior.wall_rule_tile("w", ["r0", "r1", "r2"], "fill")
        self.assertEqual(rt["default"], "fill")
        self.assertEqual(rt["rules"][0]["neighbors"], [0, 1, 2])    # top row: nothing of this wall above
        self.assertEqual(rt["rules"][1]["neighbors"], [0, -1, 2])   # baseboard: nothing below
        self.assertEqual(rt["rules"][2]["neighbors"], [0, 1, 1, 0, 2, 2])

    def test_bad_interiors(self):
        bad = [
            {"props": {"x": {"kind": "spaceship"}}},
            {"floors": {"f": {"pattern": "lava", "ramp": ["d1"]}}},
            {"floors": {"f": {"pattern": "planks"}}},
            {"walls": {"w": {"ramp": ["n1"], "rows": 9}}},
            {"export_scales": [0], "props": {"bed": {}}},
            {"frames": 1, "props": {"bed": {}}},
            {"props": {"bed": {"color": ["nope"]}}},
            {"props": {"bed": {"tiles": [2, 2]}}},
            {"wall": {}},
            {},
        ]
        for i, it in enumerate(bad):
            with self.subTest(case=i), self.assertRaises(vf.SpecError):
                vfinterior.validate_interior({"name": "x", "palette": "forge", "interior": it})


class Scenery(unittest.TestCase):
    """Level packs by pieces: terrain autotiles, platforms, sky and skyline, facades, living props, items (vfscene)."""

    def test_city_example(self):
        tmp = tempfile.mkdtemp()
        res = vf.render(os.path.join(SKILL, "examples", "scenery_city.json"), tmp)
        self.assertEqual(res["lint"], [])
        self.assertEqual(res["sizes"], [16, 32, 48])
        doc = read_json(tmp, "town_32_atlas.json")
        self.assertEqual(doc["meta"]["kind"], "scenery_atlas")
        names = {sp["name"] for sp in doc["sprites"]}
        for want in ("town_32_facade_brick_window", "town_32_prop_bench", "town_32_platform_rust_left",
                     "town_32_skyline1_building1"):
            self.assertIn(want, names)
        light = next(a for a in doc["meta"]["animations"] if a["name"] == "prop_traffic_light")
        self.assertEqual(len(light["sprites"]), 8)                   # green, amber, red, held
        self.assertTrue(all(n in names for n in light["sprites"]))
        self.assertNotIn("prop_lamp", [a["name"] for a in doc["meta"]["animations"]])  # a lamp buzzes at night
        night = read_json(tmp, "town_32_night_atlas.json")
        self.assertEqual(night["meta"]["lighting"], "night")
        self.assertIn("prop_lamp", [a["name"] for a in night["meta"]["animations"]])
        lamp = next(sp for sp in night["sprites"] if sp["name"] == "town_32_night_prop_lamp")
        self.assertEqual((lamp["w"], lamp["h"], lamp["pivot"]), (32, 96, [0.5, 0.0]))
        with Image.open(os.path.join(tmp, "town_32_atlas.png")) as im:
            self.assertEqual(im.size, (doc["meta"]["size"]["w"], doc["meta"]["size"]["h"]))
        ts = read_json(tmp, "town_48_side_rust_tileset.json")
        self.assertEqual(len(ts["tiles"]), 47)
        self.assertEqual(len(ts["meta"]["lookup"]), 256)
        self.assertEqual(ts["meta"]["scenery"]["theme"], "rust")
        self.assertTrue(ts["meta"]["rule_tiles"])
        with open(os.path.join(tmp, ts["meta"]["svg"]), encoding="utf-8") as f:
            svg = f.read()
        self.assertIn("<use ", svg)                                  # the source is drawn once and reused
        self.assertLess(len(svg), 600_000)
        top = read_json(tmp, "town_16_top_water_curves_tileset.json")
        self.assertEqual(top["meta"]["scenery"]["over"], "ground_grass")
        sky = read_json(tmp, "town_16_night_skyline2_sheet.json")
        self.assertEqual(sky["meta"]["frameTags"][0]["to"], 3)       # night windows switch on and off
        with open(os.path.join(tmp, "town_side_demo.svg"), encoding="utf-8") as f:
            demo = f.read()
        self.assertIn("<animate", demo)
        self.assertLess(len(demo), 3_000_000)
        self.assertTrue(os.path.exists(res["gif"]))
        self.assertTrue(os.path.exists(os.path.join(tmp, "town_48_night_side_demo.png")))

    def test_platformer_example(self):
        tmp = tempfile.mkdtemp()
        res = vf.render(os.path.join(SKILL, "examples", "scenery_platformer.json"), tmp)
        self.assertEqual(res["lint"], [])
        items = read_json(tmp, "meadow_32_items_atlas.json")
        self.assertEqual(items["meta"]["kind"], "item_atlas")
        sword = next(sp for sp in items["sprites"] if sp["name"] == "meadow_32_item_sword_gold")
        self.assertEqual((sword["shape"], sword["material"], sword["w"]), ("sword", "gold", 32))
        pk = read_json(tmp, "meadow_16_pickups_sheet.json")
        self.assertEqual([(t["name"], t["to"] - t["from"] + 1) for t in pk["meta"]["frameTags"]], [("coin", 8), ("gem", 8)])
        vine = read_json(tmp, "meadow_16_prop_vine_sheet.json")
        self.assertEqual(vine["meta"]["frameTags"][0]["name"], "swing")
        self.assertEqual(vine["meta"]["unity"]["pivot"], [0.5, 1.0])  # hangs from the ceiling
        bg = read_json(tmp, "meadow_16_side_spring_curves_violet_tileset.json")
        self.assertEqual(bg["meta"]["scenery"]["layer"], "background")
        with open(os.path.join(tmp, "svg", "meadow_prop_palm.svg"), encoding="utf-8") as f:
            self.assertIn("<animate", f.read())

    def test_every_prop_facade_and_item(self):
        pal = vf.build_palette("forge")
        col = lambda c: vf.color(pal, c)  # noqa: E731
        ol = col("ink")
        B = vfscene.Build()
        for kind, (w, h, _) in vfscene.SIDE_PROPS.items():
            for night in (False, True):
                with self.subTest(prop=kind, night=night):
                    nodes = vfscene.prop_nodes(kind, col, ol, {}, 0.0, night)
                    self.assertIsNotNone(vc.rasterize(nodes, w * 16, h * 16, w * 32, h * 32).getbbox())
                    frames, fps = vfscene.prop_motion_frames(kind, col, ol, {}, night)
                    if frames:
                        a, b = (vc.rasterize(f, w * 16, h * 16, w * 32, h * 32).tobytes() for f in frames[:2])
                        moving = len({vc.rasterize(f, w * 16, h * 16, w * 16, h * 16).tobytes() for f in frames})
                        self.assertGreater(moving, 1, "an animated prop has to move")
                        B.pieces.append(vfscene.Piece(f"prop_{kind}", frames, w * 16, h * 16, "props",
                                                      {"kind": kind, "place": "ground"}, fps))
        for kind in ("pine", "palm", "vine", "torch", "lamp", "traffic_light"):
            self.assertIn(kind, vfscene.PROP_MOTIONS)
        self.assertEqual(vfscene.lint_scenery(B, vfscene.Rasters()), [])
        for m in vfscene.FACADES:
            for piece in vfscene.FACADE_PIECES:
                with self.subTest(facade=m, piece=piece):
                    im = vc.rasterize(vfscene.facade_nodes(m, piece, col, ol), 16, 16, 32, 32)
                    self.assertIsNotNone(im.getbbox())
        for shape in vfscene.ITEM_SHAPES:
            for mat in vfscene.ITEM_MATERIALS:
                with self.subTest(item=shape, material=mat):
                    im = vc.rasterize(vfscene.item_nodes(shape, mat, col, ol), 16, 16, 32, 32)
                    bb = im.getbbox()
                    self.assertIsNotNone(bb)
                    self.assertGreater((bb[2] - bb[0]) * (bb[3] - bb[1]), 200)

    def test_every_theme_tiles_cleanly(self):
        sides = list(vfscene.SIDE_THEMES)
        tops = list(vfscene.TOP_THEMES)
        d = {"name": "all", "palette": "forge",
             "scenery": {"export_scales": [1], "outline": "ink", "side": {"themes": sides, "curves": True},
                         "topdown": {"themes": tops, "curves": True}}}
        B = vfscene.build_scenery(d, vf.HELPERS)
        self.assertEqual(len(B.tilesets), 2 * (len(sides) + len(tops)))
        self.assertEqual(vfscene.lint_scenery(B, vfscene.Rasters()), [])
        R = vfscene.Rasters()
        full = max(vfenv.BLOB_MASKS)
        for ts in B.tilesets:
            with self.subTest(set=ts.name):
                im = R.tile(ts, full, 2)
                self.assertEqual(min(a for *_, a in im.getdata()), 255)  # a full tile covers the whole square
                self.assertNotEqual(im.tobytes(), R.tile(ts, 0, 2).tobytes())

    def test_night_keeps_lights(self):
        pal = vf.build_palette("forge")
        col = lambda c: vf.color(pal, c)  # noqa: E731
        ol = col("ink")
        day = vc.rasterize(vfscene.facade_nodes("brick", "window_lit", col, ol), 16, 16, 32, 32)
        night = vc.rasterize(vfscene.night_nodes(vfscene.facade_nodes("brick", "window_lit", col, ol, True)),
                             16, 16, 32, 32)
        self.assertEqual(day.getpixel((12, 12)), night.getpixel((12, 12)))   # the lit room stays bright
        self.assertLess(sum(night.getpixel((1, 30))[:3]), sum(day.getpixel((1, 30))[:3]))  # the wall gets darker

    def test_bad_scenery(self):
        bad = [
            {"side": {"themes": ["moon"]}},
            {"side": {"themes": [{"x": {"cap": ["g1"]}}]}},
            {"side": {"themes": [{"spring": {"pattern": "lava"}}]}},
            {"topdown": {"themes": [{"hill": {"base": "dirt", "edge": "fence"}}]}},
            {"sky": {"ramp": ["b1"]}},
            {"skyline": {"layers": 9}},
            {"props": ["spaceship"]},
            {"props": ["bush", "bush"]},
            {"items": {"sword": ["paper"]}},
            {"items": {"laser": ["gold"]}},
            {"pickups": ["heart"]},
            {"facades": ["cardboard"]},
            {"export_scales": [0], "props": ["bush"]},
            {"tile": 32, "props": ["bush"]},
            {"props": ["bush"], "outline": "nope"},
            {"sky": {"ramp": ["b1", "b2"]}, "colour": 1},
            {},
        ]
        for i, sc in enumerate(bad):
            with self.subTest(case=i), self.assertRaises(vf.SpecError):
                vfscene.validate_scenery({"name": "x", "palette": "forge", "scenery": sc}, vf.HELPERS)


class Actors(unittest.TestCase):
    """Procedural characters, animals and mushrooms drawn as vectors (vfactor)."""

    def test_side_party_example(self):
        tmp = tempfile.mkdtemp()
        res = vf.render(os.path.join(SKILL, "examples", "actor_side_party.json"), tmp)
        self.assertEqual(res["lint"], [])
        self.assertEqual(set(res["actors"]), {"knight", "mage", "archer"})
        doc = read_json(tmp, "knight_sheet.json")
        tags = {t["name"]: t for t in doc["meta"]["frameTags"]}
        self.assertEqual(tags["RUN_Right"]["to"] - tags["RUN_Right"]["from"] + 1, 16)   # per-action frame counts
        self.assertFalse(tags["ATTACK_Right"]["loop"])
        self.assertTrue(tags["IDLE_Left"]["loop"])
        self.assertEqual(doc["meta"]["cell"], {"w": 80, "h": 80})                       # 40 units at scale 2
        self.assertEqual(doc["meta"]["unity"]["ppu"], 32)
        self.assertIn("strike", {e["name"] for e in doc["meta"]["actor"]["events"]["ATTACK_Right"]})
        self.assertEqual(read_json(tmp, "knight_flash_sheet.json")["meta"]["variant_of"], "knight")
        self.assertEqual(read_json(tmp, "knight_shadow_sheet.json")["meta"]["layer_of"], "knight")
        self.assertEqual(read_json(tmp, "mage_projectile_sheet.json")["meta"]["cell"], {"w": 32, "h": 32})
        for f in ("knight_sheet.svg", "knight_IDLE_Right.svg", "svg/knight_RUN_Left_3.svg", "knight_portrait.svg",
                  "knight_portrait_framed.png", "strips/knight/Knight-RUN-Left.png",
                  "strips/knight/Knight-Death-Right_Shadow.png", "grids/knight_combo_grid.png",
                  "gifs/archer_shoot.gif", "knight_stunfx_sheet.png"):
            self.assertTrue(os.path.exists(os.path.join(tmp, f)), f)
        with open(os.path.join(tmp, "knight_IDLE_Right.svg"), encoding="utf-8") as fh:
            svg = fh.read()
        self.assertIn("<animate", svg)
        self.assertIn("Gradient", svg)                                          # shaded parts, not flat fills
        with Image.open(os.path.join(tmp, "knight_portrait_framed.png")) as im:
            self.assertEqual(im.size, (104, 104))

    def test_mirror_shares_the_pivot(self):
        pal = vf.build_palette("forge")
        col = lambda c: vf.color(pal, c)  # noqa: E731
        A = vfactor.resolve({"name": "k", "mirror": True, "weapon": "sword"}, {"name": "k"}, col)
        right, _, _, _ = vfactor.render_frame(A, "E", "idle", 0, 6)
        left, _, _, _ = vfactor.render_frame(A, "W", "idle", 0, 6)
        r = vc.nodes_bbox(right)
        l_ = vc.nodes_bbox(left)
        c = A["cx"] + 0.5
        self.assertAlmostEqual(r[0] - c, c - l_[2], places=6)
        self.assertAlmostEqual(r[3], l_[3], places=6)

    def test_topdown_and_animals(self):
        tmp = tempfile.mkdtemp()
        res = vf.render(os.path.join(SKILL, "examples", "actor_topdown_hero.json"), tmp)
        doc = read_json(tmp, "hero_sheet.json")
        self.assertEqual(len(doc["meta"]["actor"]["directions"]), 8)
        self.assertEqual(len(doc["meta"]["frameTags"]), 8 * 8)
        self.assertTrue(os.path.exists(os.path.join(tmp, "strips", "hero", "Walk_UpLeft.png")))
        self.assertEqual(len(res["grids"]), 8)
        tmp2 = tempfile.mkdtemp()
        res = vf.render(os.path.join(SKILL, "examples", "actor_animals.json"), tmp2)
        self.assertEqual(len(res["actors"]), 8)
        bear = read_json(tmp2, "bear_sheet.json")
        self.assertEqual(bear["meta"]["actor"]["species"], "bear")
        self.assertIn("stand", {t["name"] for t in bear["meta"]["frameTags"]})
        self.assertFalse(os.path.exists(os.path.join(tmp2, "bear_portrait.png")))   # portraits are for humanoids
        tmp3 = tempfile.mkdtemp()
        vf.render(os.path.join(SKILL, "examples", "actor_mushroom.json"), tmp3)
        shroom = read_json(tmp3, "Mushroom_sheet.json")
        events = [e["name"] for evs in shroom["meta"]["actor"]["events"].values() for e in evs]
        self.assertIn("stun", events)
        self.assertFalse([f for f in os.listdir(tmp3) if "projectile" in f])

    def test_every_rig_draws_inside_its_cell(self):
        pal = vf.build_palette("forge")
        col = lambda c: vf.color(pal, c)  # noqa: E731
        cases = [{"name": n, "kind": "animal", "species": n} for n in vfactor.SPECIES]
        cases.append({"name": "m", "kind": "mushroom", "variant": 2})
        cases += [{"name": "h", "view": "topdown", "directions": 4, "weapon": w, "hat": h, "hair": hr}
                  for w, h, hr in (("axe", "horns", "spiky"), ("spear", "hood", "long"), ("hammer", "band", "bald"),
                                   ("dagger", "none", "ponytail"))]
        for a in cases:
            with self.subTest(actor=a["name"]):
                A = vfactor.resolve(a, {"name": "x"}, col)
                for act in A["actions"]:
                    for i in range(act["frames"]):
                        fr, sh, _, _ = vfactor.render_frame(A, A["dirs"][0], act["motion"], i, act["frames"])
                        self.assertTrue(fr)
                        x0, y0, x1, y1 = vc.nodes_bbox(fr)
                        self.assertGreater(x1, x0)
                        self.assertLess(y0, A["gy"])

    def test_export_scales_and_baked_shadow(self):
        d = {"name": "duo", "scale": 1, "export_scales": [3],
             "actor": {"name": "rogue", "shadow": "baked", "weapon": "dagger", "actions": {"idle": 2, "attack": 4},
                       "portrait": False, "gif": False}}
        res, out = render_dict(d)
        self.assertEqual(res["actors"]["rogue"]["cell_px"], [40, 40])
        self.assertTrue(os.path.exists(os.path.join(out, "x3", "rogue_sheet.png")))
        with Image.open(os.path.join(out, "x3", "rogue_sheet.png")) as im:
            self.assertEqual(im.size, (4 * 120, 2 * 120))
        self.assertFalse(os.path.exists(os.path.join(out, "rogue_shadow_sheet.png")))
        self.assertFalse(os.path.exists(os.path.join(out, "gifs")))

    def test_bad_actor(self):
        bad = [
            {"kind": "robot"},
            {"kind": "animal", "species": "cat"},
            {"kind": "animal", "species": "bird", "variant": 7},
            {"kind": "animal", "species": "fox", "view": "topdown"},
            {"view": "topdown", "directions": 6},
            {"view": "side", "directions": 4},
            {"hat": "crown"},
            {"weapon": "laser"},
            {"actions": {"fly": 4}},
            {"actions": {"idle": 40}},
            {"colors": {"top": "nope"}},
            {"size": [8, 8]},
            {"shadow": "soft"},
            {"wings": True},
        ]
        for i, a in enumerate(bad):
            with self.subTest(case=i), self.assertRaises(vf.SpecError):
                vfactor.validate({"name": "x", "actor": a}, vf.HELPERS)
        for extra in ({"scale": 0}, {"export_scales": [20]}, {"tiles": 1}):
            with self.subTest(extra=extra), self.assertRaises(vf.SpecError):
                vfactor.validate(dict({"name": "x", "actor": {}}, **extra), vf.HELPERS)


class UIKit(unittest.TestCase):
    """A whole UI kit from one spec, drawn as vectors (vfui)."""

    def test_scifi_example(self):
        tmp = tempfile.mkdtemp()
        res = vf.render(os.path.join(SKILL, "examples", "uikit_scifi.json"), tmp)
        self.assertEqual(res["lint"], [])
        doc = read_json(tmp, "scifi_ui_atlas.json")
        self.assertEqual(doc["meta"]["kind"], "ui_kit")
        self.assertEqual(doc["meta"]["scale"], 4)
        self.assertEqual(doc["meta"]["ui"]["reference_resolution"], [1920, 1080])
        sprites = {s["name"]: s for s in doc["sprites"]}
        self.assertEqual(len(sprites), res["pieces"])
        b = sprites["scifi_ui_button_steel_32x12_normal"]
        self.assertEqual((b["w"], b["h"]), (128, 48))
        self.assertEqual(b["border"], [24, 16, 24, 12])                   # L, B, R, T at 4 px per unit
        self.assertEqual(b["nine_slice"], [24, 12, 24, 16])
        for nm in ("icon_dark_close_pressed", "round_red_normal", "toggle_bronze_on", "radio_on", "bar_h_frame",
                   "bar_v_green_50", "frame_purple_32", "panel_steel_screen", "gem_blue_up", "orb_green",
                   "badge_crest_wings_yellow", "star_half", "heart_full", "led_red_off", "spinner_petals_white"):
            self.assertIn(f"scifi_ui_{nm}", sprites)
            self.assertTrue(os.path.exists(os.path.join(tmp, "svg", f"scifi_ui_{nm}.svg")), nm)
            self.assertTrue(os.path.exists(os.path.join(tmp, "pieces", f"scifi_ui_{nm}.png")), nm)
        tg = read_json(tmp, "scifi_ui_toggle_steel_sheet.json")
        self.assertEqual({t["name"]: t["loop"] for t in tg["meta"]["frameTags"]}, {"turn_on": False, "turn_off": False})
        sp = read_json(tmp, "scifi_ui_spinner_dots_white_sheet.json")
        self.assertEqual(sp["meta"]["frameTags"][0]["to"], 11)
        self.assertTrue(sp["meta"]["frameTags"][0]["loop"])
        with open(os.path.join(tmp, "scifi_ui_frame_cyan_16_pulse.svg"), encoding="utf-8") as f:
            self.assertIn("<animate", f.read())
        with open(os.path.join(tmp, "scifi_ui_atlas.svg"), encoding="utf-8") as f:
            self.assertIn("Gradient", f.read())
        self.assertTrue(os.path.exists(os.path.join(tmp, "gifs", "scifi_ui_spinner_segments_white_spin.gif")))
        with Image.open(os.path.join(tmp, "scifi_ui_atlas.png")) as im:
            self.assertEqual(im.size, (doc["meta"]["size"]["w"], doc["meta"]["size"]["h"]))

    def test_export_scales_and_sections(self):
        d = {"name": "mini", "scale": 2, "export_scales": [1],
             "uikit": {"materials": ["steel"], "colors": ["red"], "buttons": {"sizes": [[32, 12]]},
                       "icon_buttons": ["plus"], "round_buttons": False, "toggles": False, "checkboxes": False, "bars": False, "frames": False, "panels": False, "gems": False, "badges": False, "stars": False, "hearts": False, "leds": False, "spinners": False}}
        res, out = render_dict(d)
        self.assertEqual(res["pieces"], 6)                                # 4 button states + 2 icon states
        a2 = read_json(out, "mini_atlas.json")
        a1 = read_json(out, "x1", "mini_atlas.json")
        self.assertEqual(a1["meta"]["size"]["w"] * 2, a2["meta"]["size"]["w"])
        self.assertEqual(a1["sprites"][0]["border"], [6, 4, 6, 3])
        self.assertEqual(res["sheets"], [])

    def test_custom_colours_capsule_bars_and_segments_stay_in_their_boxes(self):
        d = {"name": "c", "scale": 1,
             "uikit": {"materials": ["#4a6a8a", "gold"], "colors": ["#e04080", "cyan"],
                       "bars": {"style": "capsule", "segments": 4, "length": 64, "thickness": 9,
                                "levels": [60, 5]},
                       "frames": {"sizes": [20], "colors": ["#ffcc00"]},
                       "spinners": {"list": ["dots"], "size": 32, "colors": ["cyan"]}}}
        res, out = render_dict(d)
        self.assertEqual(res["lint"], [])
        doc = read_json(out, "c_atlas.json")
        self.assertIn("c_bar_h_#e04080_60", {s["name"] for s in doc["sprites"]})

    def test_bad_uikit(self):
        bad = [
            [],
            {"materials": ["plastic"]},
            {"colors": ["mauve"]},
            {"buttons": {"sizes": [[8, 4]]}},
            {"buttons": {"states": ["glowing"]}},
            {"icon_buttons": ["star"]},
            {"bars": {"style": "zigzag"}},
            {"bars": {"levels": [120]}},
            {"frames": {"sizes": [200]}},
            {"spinners": ["swirl"]},
            {"badges": ["ribbon"]},
            {"gems": {"arrows": ["sideways"]}},
            {"toggles": 3},
            {"widgets": True},
        ]
        for i, u in enumerate(bad):
            with self.subTest(case=i), self.assertRaises(vf.SpecError):
                vfui.validate({"name": "x", "uikit": u}, vf.HELPERS)
        for extra in ({"scale": 0}, {"export_scales": [9]}, {"size": [8, 8]}):
            with self.subTest(extra=extra), self.assertRaises(vf.SpecError):
                vfui.validate(dict({"name": "x", "uikit": {}}, **extra), vf.HELPERS)


class Magic(unittest.TestCase):
    """Spell VFX: one effect drawn once as glowing marks, coloured per element (vfmagic)."""

    def test_spells_example(self):
        tmp = tempfile.mkdtemp()
        res = vf.render(os.path.join(SKILL, "examples", "magic_spells.json"), tmp)
        self.assertEqual(res["lint"], [])
        self.assertEqual(set(res["effects"]), {"nova", "flare", "vortex", "portal", "bolt", "pillar"})
        nova = read_json(tmp, "spells_nova_sheet.json")
        tags = {t["name"]: t for t in nova["meta"]["frameTags"]}
        self.assertEqual(list(tags), ["fire", "arcane", "ice", "nature", "earth", "wind", "spirit", "blood", "void"])
        self.assertTrue(all(not t["loop"] and t["to"] - t["from"] == 16 for t in tags.values()))
        self.assertEqual(nova["meta"]["cell"], {"w": 128, "h": 128})              # 64 units at scale 2
        self.assertEqual(nova["meta"]["vfx"]["blend"], "additive")
        self.assertEqual(nova["meta"]["unity"], {"ppu": 64, "pivot": [0.5, 0.5]})
        bolt = read_json(tmp, "spells_bolt_sheet.json")
        names = [t["name"] for t in bolt["meta"]["frameTags"]]
        self.assertEqual(names[:3], ["holy_initial", "holy_loop", "holy_impact"])
        self.assertEqual(len(names), 15)
        self.assertEqual({t["name"]: t["loop"] for t in bolt["meta"]["frameTags"][:3]},
                         {"holy_initial": False, "holy_loop": True, "holy_impact": False})
        self.assertEqual(bolt["meta"]["vfx"]["end_phase"], "impact")
        pillar = read_json(tmp, "spells_pillar_sheet.json")
        self.assertEqual(pillar["meta"]["unity"]["pivot"], [0.5, 0.125])
        for f in ("spells_vortex_fire_loop.svg", "spells_portal_sheet.svg", "spells_pillar_holy.svg"):
            self.assertTrue(os.path.exists(os.path.join(tmp, f)), f)
        with open(os.path.join(tmp, "spells_vortex_fire_loop.svg"), encoding="utf-8") as f:
            txt = f.read()
        self.assertIn("<animate", txt)
        self.assertIn('repeatCount="indefinite"', txt)
        self.assertEqual(len(res["gifs"]), 6)
        with Image.open(os.path.join(tmp, "spells_nova_sheet.png")) as im:
            self.assertEqual(im.size, (17 * 128, 9 * 128))
            core = im.getpixel((10 * 128 + 64, 64))                            # fire at its peak: white-hot core
            self.assertGreater(sum(core[:3]), 600)

    def test_one_geometry_many_colours(self):
        """Every element row has the same silhouette; only the colours change."""
        d = {"name": "m", "scale": 1, "magic": {"elements": ["fire", "ice"], "gif": False,
                                                 "effects": [{"style": "burst", "frames": 6}]}}
        res, out = render_dict(d)
        with Image.open(os.path.join(out, "m_burst_sheet.png")) as im:
            a = im.crop((0, 0, im.width, 64)).getchannel("A")
            b = im.crop((0, 64, im.width, 128)).getchannel("A")
            self.assertEqual(list(a.getdata()), list(b.getdata()))
            ca = {px for px in im.crop((0, 0, im.width, 64)).getdata() if px[3] == 255}
            cb = {px for px in im.crop((0, 64, im.width, 128)).getdata() if px[3] == 255}
            self.assertTrue(ca and cb and not ca & cb)

    def test_custom_ramp_phases_and_export_scales(self):
        d = {"name": "c", "scale": 1, "export_scales": [3],
             "magic": {"elements": [{"name": "acid", "ramp": ["#102010", "#40a040", "#e0ffc0"]}], "ppu": 16,
                       "effects": [{"id": "hole", "style": "vortex", "phases": {"loop": 6}, "size": 48, "seed": 3}]}}
        res, out = render_dict(d)
        doc = read_json(out, "c_hole_sheet.json")
        self.assertEqual([t["name"] for t in doc["meta"]["frameTags"]], ["acid_initial", "acid_loop", "acid_end"])
        self.assertEqual(doc["meta"]["frameTags"][1]["to"] - doc["meta"]["frameTags"][1]["from"], 5)
        self.assertEqual(doc["meta"]["unity"]["ppu"], 16)
        big = read_json(out, "x3", "c_hole_sheet.json")
        self.assertEqual(big["meta"]["cell"], {"w": 144, "h": 144})
        self.assertEqual(big["meta"]["unity"]["ppu"], 48)
        with Image.open(os.path.join(out, "c_hole_sheet.png")) as im:
            cols = {px[:3] for px in im.getdata() if px[3] == 255}
        self.assertTrue({(16, 32, 16), (224, 255, 192)} <= cols)            # the custom ramp, dark edge to core

    def test_vortex_eye_stays_dark(self):
        F = vfmagic.style_vortex(64, {"initial": 1, "loop": 4, "end": 1}, 7)["loop"][0]
        lv = F.levels(vfmagic.thresholds(6))
        self.assertIsNone(lv[0][2])                     # the faintest step keeps the eye
        self.assertIsNotNone(lv[3][2])                  # brighter steps are cut out of it
        img = vc.rasterize(vfmagic.frame_nodes(lv, [(i * 40, 0, 0, 255) for i in range(6)], 64), 64, 64, 64)
        self.assertLessEqual(img.getpixel((32, 32))[0], 40)

    def test_bad_magic(self):
        bad = [
            [],
            {"effects": []},
            {"effects": [{"style": "meteor"}]},
            {"effects": [{"style": "nova"}]},
            {"elements": ["plasma"], "effects": [{"style": "burst"}]},
            {"elements": [{"name": "x", "ramp": ["#000"]}], "effects": [{"style": "burst"}]},
            {"effects": [{"style": "burst", "frames": 2}]},
            {"effects": [{"style": "burst", "phases": {"loop": 4}}]},
            {"effects": [{"style": "vortex", "frames": 8}]},
            {"effects": [{"style": "vortex", "phases": {"loop": 2}}]},
            {"effects": [{"style": "beam", "size": 300}]},
            {"effects": [{"style": "burst"}, {"style": "burst"}]},
            {"effects": [{"style": "burst"}], "ppu": 0},
            {"effects": [{"style": "burst"}], "sound": True},
        ]
        for i, m in enumerate(bad):
            with self.subTest(case=i), self.assertRaises(vf.SpecError):
                vfmagic.validate({"name": "x", "magic": m}, vf.HELPERS)
        for extra in ({"scale": 0}, {"export_scales": [9]}, {"size": [8, 8]}):
            with self.subTest(extra=extra), self.assertRaises(vf.SpecError):
                vfmagic.validate(dict({"name": "x", "magic": {"effects": [{"style": "burst"}]}}, **extra), vf.HELPERS)


class Kit(unittest.TestCase):
    """The chibi kit: every preset and monster composes into a valid, animated spec."""

    def test_every_preset_and_monster_composes(self):
        for name in vfkit.PRESETS:
            with self.subTest(preset=name):
                sp = vfkit.compose(name, name)
                vf.validate(sp)
                self.assertIn("idle", sp["animations"])
                self.assertEqual(sp["kit"]["head"], vfkit.PRESETS[name]["head"])
        for name in vfkit.MONSTERS:
            with self.subTest(monster=name):
                sp = vfkit.compose_monster(name, name)
                vf.validate(sp)
                self.assertEqual(sp["character"]["role"], "enemy")

    def test_presets_render_clean(self):
        # the examples cover knight, wizard, archer, goblin, skeleton, farmer, slime, bat, ghost
        for name in ("princess", "dwarf", "reaper", "mushroom", "wisp"):
            with self.subTest(preset=name):
                sp = vfkit.compose_monster(name, name) if name in vfkit.MONSTERS else vfkit.compose(name, name)
                res, _ = render_dict(sp)
                self.assertEqual(res["lint"], [], f"{name}: {res['lint']}")

    def test_enemy_telegraphs_and_player_responds(self):
        hero = vfkit.compose("h", "knight")["animations"]["attack"]["durations"]
        foe = vfkit.compose("e", "orc")["animations"]["attack"]["durations"]
        self.assertLessEqual(hero[0], 120)
        self.assertGreaterEqual(foe[0], 200)

    def test_slots_recolour_every_piece(self):
        red = vfkit.compose("a", "knight", primary="red")["palette"]
        blue = vfkit.compose("a", "knight", primary="blue")["palette"]
        self.assertNotEqual(red["P"], blue["P"])
        self.assertEqual(red["N"], blue["N"])

    def test_bad_options_and_cli(self):
        with self.assertRaises(ValueError):
            vfkit.compose("x", head="nope")
        with self.assertRaises(ValueError):
            vfkit.compose_monster("x", "dragon")
        out = os.path.join(tempfile.mkdtemp(), "hero.json")
        vfkit.write_kit_spec(out, None, {"head": "elf", "weapon": "bow"})
        sp = read_json(out)
        self.assertEqual(sp["name"], "hero")
        self.assertEqual(sp["kit"]["weapon"], "bow")
        self.assertIn("shoot", sp["animations"])
        self.assertIn("presets:", vfkit.describe())


PROPS_PLACE = {k: v[2] for k, v in vfinterior.PROPS.items()}


class Game(unittest.TestCase):
    """Game pipeline metadata: Animator layout (meta.animator) and gameplay events (meta.events)."""

    @classmethod
    def setUpClass(cls):
        import vfgame
        cls.g = vfgame

    def tags(self, *names):
        return [{"name": n, "from": 0, "to": 3, "loop": not any(w in n for w in ("attack", "hurt", "death", "jump"))}
                for n in names]

    def test_side_view_layout(self):
        m = self.g.animator_meta(self.tags("idle", "walk", "run", "attack", "hurt", "death"))
        roles = {s["name"]: s["role"] for s in m["states"]}
        self.assertEqual(roles, {"idle": "locomotion", "walk": "locomotion", "run": "locomotion",
                                 "attack": "action", "hurt": "action", "death": "death"})
        self.assertEqual(m["default"], "idle")
        self.assertTrue(m["flip_x"])

    def test_directional_layout(self):
        names = [f"{a}_{d}" for a in ("idle", "walk", "attack") for d in ("down", "up", "left", "right")]
        m = self.g.animator_meta(self.tags(*names))
        self.assertTrue(m["directional"])
        walk = next(s for s in m["states"] if s["name"] == "walk")
        self.assertEqual({(c["x"], c["y"]) for c in walk["clips"]}, {(0.0, -1.0), (0.0, 1.0), (-1.0, 0.0), (1.0, 0.0)})

    def test_events_on_kit_character(self):
        (res, out) = render_dict(read_json(SKILL, "examples", "kit_knight.json"))
        meta = read_json(res["sheet"][:-4] + ".json")["meta"]
        self.assertIn("animator", meta)
        self.assertNotIn("_spec_events", meta)
        ev = {(e["tag"], e["name"]) for e in meta["events"]}
        self.assertIn(("attack", "strike"), ev)
        self.assertIn(("death", "ground"), ev)

    def test_spec_events_override(self):
        s = read_json(SKILL, "examples", "kit_knight.json")
        s["events"] = {"attack": [{"frame": 1, "name": "swing_sfx"}]}
        res, _ = render_dict(s)
        evs = read_json(res["sheet"][:-4] + ".json")["meta"]["events"]
        self.assertIn({"tag": "attack", "frame": 1, "name": "swing_sfx"}, evs)

    def test_hurtbox_and_hitbox(self):
        res, _ = render_dict(read_json(SKILL, "examples", "kit_knight.json"))
        doc = read_json(res["json"])
        cell = doc["meta"]["cell"]
        strike = next(e for e in doc["meta"]["events"] if e["name"] == "strike")
        tag = next(t for t in doc["meta"]["frameTags"] if t["name"] == "attack")
        hit_frames = [i - tag["from"] for i in range(tag["from"], tag["to"] + 1) if "hitbox" in doc["frames"][i]]
        self.assertIn(strike["frame"], hit_frames)
        self.assertNotIn(0, hit_frames)
        for fr in doc["frames"]:
            x, y, w, h = fr["hurtbox"]
            self.assertTrue(w > 0 and h > 0 and x + w <= cell["w"] and y + h <= cell["h"])
        f = doc["frames"][tag["from"] + strike["frame"]]
        hx, hy, hw, hh = f["hitbox"]
        bx, by, bw, bh = f["hurtbox"]
        self.assertGreater(hx + hw, bx + bw)  # the attack reaches past the body, facing right

    def test_interior_footprints(self):
        res, _ = render_dict(read_json(SKILL, "examples", "interior_home.json"))
        path = res["atlas"][0]
        sprites = read_json(path[:-4] + ".json")["sprites"]
        fps = {s["set"]: s for s in sprites if "footprint" in s}
        self.assertIn("double_bed", fps)
        self.assertNotIn("rug", fps)
        self.assertFalse(any(PROPS_PLACE.get(k) == "wall" for k in fps))
        s = fps["double_bed"]
        x, y, w, h = s["footprint"]
        self.assertTrue(0 < h < s["h"] / 2 and x + w <= s["w"])

    def test_ui_and_vfx_have_no_animator(self):
        for ex in ("ui_button.json", "vfx_explosion.json"):
            res, _ = render_dict(read_json(SKILL, "examples", ex))
            meta = read_json(res["sheet"][:-4] + ".json")["meta"]
            self.assertNotIn("animator", meta, ex)


class Style(unittest.TestCase):
    """game_style.json: shared palette, PPU, sizes and colour budget, style lint and the folder audit."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        st = {"name": "g", "palette": "sweetie16", "unity": {"ppu": 16}, "max_colors": 1, "sizes": {"enemy": [32, 32]}}
        with open(os.path.join(self.tmp, "game_style.json"), "w", encoding="utf-8") as f:
            json.dump(st, f)
        os.makedirs(os.path.join(self.tmp, "art"))

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp)

    def write(self, sp, name="s"):
        sp = dict(sp, name=name)
        p = os.path.join(self.tmp, "art", name + ".json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(sp, f)
        return p

    def test_found_and_merged(self):
        s = vf.load_spec(self.write(spec(role="enemy")))
        self.assertEqual(s["unity"]["ppu"], 16)
        self.assertEqual(s["palette"], "sweetie16")
        self.assertNotIn("_style", vf.load_spec(self.write(spec(style=False), "b")))
        self.assertEqual(vf.load_spec(self.write(spec(unity={"ppu": 32}), "c"))["unity"]["ppu"], 32)  # spec wins

    def test_lint_and_meta(self):
        res = vf.render(self.write(spec(role="enemy", parts=[
            {"id": "a", "shapes": [{"type": "rect", "box": [2, 2, 8, 8], "fill": "8"},
                                   {"type": "rect", "box": [8, 8, 14, 14], "fill": "3"}]}])),
            os.path.join(self.tmp, "out"))
        text = " | ".join(res["lint"])
        self.assertIn("enemy cells are 32x32 units", text)
        self.assertIn("the game's budget is 1", text)
        meta = read_json(res["json"])["meta"]
        self.assertEqual((meta["style"], meta["role"]), ("g", "enemy"))

    def test_unknown_key(self):
        with open(os.path.join(self.tmp, "game_style.json"), "w", encoding="utf-8") as f:
            json.dump({"pallete": "x"}, f)
        with self.assertRaises(vc.SpecError):
            vf.load_spec(self.write(spec()))

    def test_audit(self):
        vf.render(self.write(spec(role="enemy", scale=8)), os.path.join(self.tmp, "out", "a"))
        vf.render(self.write(spec(unity={"ppu": 32}, scale=2), "b"), os.path.join(self.tmp, "out", "b"))
        report, n = vf.audit(os.path.join(self.tmp, "out"), os.path.join(self.tmp, "game_style.json"))
        text = "\n".join(report)
        self.assertIn("mixed world scale", text)
        self.assertIn("32 design units per Unity unit, the game uses 16", text)
        self.assertIn("enemy cells are 16x16 units, the game uses 32x32", text)
        self.assertIn("texture density", text)
        self.assertGreaterEqual(n, 4)
        self.assertEqual(vf.main(["audit", os.path.join(self.tmp, "out"), "--strict"]), 1)


class Normals(unittest.TestCase):
    """Normal maps for URP 2D lights."""

    @classmethod
    def setUpClass(cls):
        import vfgame
        cls.g = vfgame

    def test_dome_points_outwards(self):
        img = Image.new("RGBA", (128, 128))
        ImageDraw.Draw(img).ellipse((16, 16, 112, 112), fill=(120, 120, 120, 255))
        n = self.g.normal_map_hd(img, 4)
        self.assertGreater(n.getpixel((108, 64))[0], 140)   # right edge leans right
        self.assertLess(n.getpixel((20, 64))[0], 116)       # left edge leans left
        self.assertGreater(n.getpixel((64, 20))[1], 140)    # top edge leans up (green up)
        self.assertEqual(n.getpixel((0, 0)), (128, 128, 255, 0))  # transparent outside, flat normal
        c = n.getpixel((64, 64))
        self.assertTrue(abs(c[0] - 128) <= 2 and abs(c[1] - 128) <= 2 and c[2] > 250)

    def test_tiles_are_seamless(self):
        n = self.g.normal_map_hd(Image.new("RGBA", (64, 64), (100, 100, 100, 255)), 4, open_border=True)
        self.assertEqual({px[:3] for px in n.getdata()}, {(128, 128, 255)})

    def test_sheet_and_flag(self):
        p = os.path.join(SKILL, "examples", "kit_knight.json")
        out = os.path.join(tempfile.mkdtemp(), "k")
        res = vf.render(p, out, normals=True)
        meta = read_json(res["json"])["meta"]
        with Image.open(os.path.join(out, meta["normal_map"])) as a, Image.open(res["sheet"]) as b:
            self.assertEqual(a.size, b.size)
        self.assertFalse(any(fn.endswith("_normal.png") and ("flash" in fn or "silhouette" in fn)
                             for fn in os.listdir(out)))
        res, out = render_dict(read_json(SKILL, "examples", "slime.json"))
        self.assertFalse(any(fn.endswith("_normal.png") for fn in os.listdir(out)))

    def test_interior_atlas(self):
        res, out = render_dict(dict(read_json(SKILL, "examples", "interior_home.json"), normal_map=True))
        a = res["atlas"][0]
        with Image.open(a[:-4] + "_normal.png") as n, Image.open(a) as b:
            self.assertEqual(n.size, b.size)

    def test_bad_options(self):
        with self.assertRaises(vc.SpecError):
            vf.normal_opts({"normal_map": {"bevel": 20}})
        self.assertEqual(vf.normal_opts({"normal_map": True}), {})


def golden_hashes():
    out = {}
    tmp = tempfile.mkdtemp()
    for nm in GOLDEN_SPECS:
        p = os.path.join(SKILL, "examples", nm + ".json")
        d = os.path.join(tmp, nm)
        vf.render(p, d)
        name = vf.load_spec(p)["name"]
        with open(os.path.join(d, f"{name}_sheet.svg"), "rb") as f:
            out[f"{nm}.svg"] = sha(f.read())
        im = load(d, f"{name}_sheet.png")
        out[f"{nm}.png"] = sha(im.tobytes())
    return out


class Mobile(unittest.TestCase):
    """unity.max_size wraps long animations, the mobile lint, target presets and keys reaching generator JSONs."""

    def test_wrap_rows(self):
        res, out = render_dict(spec(scale=1, style=False, unity={"ppu": 16, "max_size": 64},
                                    animations={"walk": {"frames": 10, "fps": 8}, "idle": {"frames": 2, "fps": 4}}))
        doc = read_json(res["json"])
        meta = doc["meta"]
        self.assertEqual(meta["size"], {"w": 64, "h": 64})  # 3 rows of walk + 1 of idle, 4 cells a row
        walk, idle = meta["frameTags"]
        self.assertEqual((walk["row"], walk["rows"], idle["row"]), (0, 3, 3))
        self.assertNotIn("rows", idle)
        self.assertEqual(len({(f["frame"]["x"], f["frame"]["y"]) for f in doc["frames"]}), 12)
        self.assertEqual(doc["frames"][9]["frame"], {"x": 16, "y": 32, "w": 16, "h": 16})
        self.assertEqual(meta["unity"]["max_size"], 64)
        with Image.open(res["sheet"]) as im:
            self.assertEqual(im.size, (64, 64))

    def test_lint(self):
        big = spec(size=[64, 64], scale=4, target="mobile", unity={"ppu": 64})
        warns = vf.lint_mobile(big, {"run": 10}, 256, 256)
        self.assertTrue(any("mobile limit" in w and "unity.max_size" in w for w in warns), warns)
        ok = dict(big, unity={"ppu": 64, "max_size": 1024})
        self.assertFalse(any("limit" in w for w in vf.lint_mobile(ok, {"run": 10}, 256, 256)))
        pc = dict(big, target="pc")
        self.assertFalse(any("limit" in w for w in vf.lint_mobile(pc, {"run": 12}, 256, 256)))  # 3072 px is fine on PC
        self.assertTrue(any("4096px texture limit" in w for w in vf.lint_mobile(pc, {"run": 20}, 256, 256)))
        bad = dict(big, unity={"compression": "dxt", "max_size": 1000})
        warns = vf.lint_mobile(bad, {}, 256, 256)
        self.assertTrue(any("compression 'dxt'" in w for w in warns), warns)
        self.assertTrue(any("power of two" in w for w in warns), warns)

    def test_target_presets(self):
        tmp = tempfile.mkdtemp()
        p = os.path.join(tmp, "m.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(spec(size=[32, 16], target="mobile", style=False, unity={"ppu": 32, "max_size": 1024}), f)
        s = vf.load_spec(p)
        self.assertEqual(vf.cell_px(s), (128, 64))  # longest side in 128 px on mobile
        self.assertEqual(s["unity"], {"compression": "auto", "max_size": 1024, "ppu": 32})  # spec values win
        s = dict(s, target="pc")
        self.assertEqual(vf.cell_px(s), (256, 128))
        with self.assertRaises(vf.SpecError):
            vf.validate(dict(s, target="console"))

    def test_generator_json_gets_keys(self):
        d = read_json(SKILL, "examples", "tileset_grass.json")
        d["unity"] = dict(d.get("unity") or {}, compression="auto")
        d["style"] = False
        res, out = render_dict(d)
        ours = [m for m in (read_json(out, fn).get("meta", {}) for fn in os.listdir(out) if fn.endswith(".json"))
                if m.get("app") == "VectorForge"]
        self.assertTrue(ours)
        for m in ours:
            self.assertEqual(m["unity"]["compression"], "auto")


class Cards(unittest.TestCase):
    """Card-battle kit: rarity frames, cost drops, sample cards and states, elixir bar, hand VFX."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.res = vf.render(os.path.join(SKILL, "examples", "cards_arena.json"), os.path.join(cls.tmp, "out"))
        cls.doc = read_json(cls.res["atlas"][:-4] + ".json")
        cls.sprites = {sp["name"][len("cards_arena_"):]: sp for sp in cls.doc["sprites"]}

    @classmethod
    def tearDownClass(cls):
        import shutil
        shutil.rmtree(cls.tmp)

    def test_pieces(self):
        names = set(self.sprites)
        for r in ("common", "rare", "epic", "legendary"):
            self.assertIn(f"frame_{r}", names)
            self.assertIn(f"banner_{r}", names)
        for n in range(11):
            self.assertIn(f"cost_{n}", names)
        for n in ("card_back", "selected", "disabled", "cooldown", "card_knight", "card_knight_disabled",
                  "card_dragon", "elixir_bar_frame", "elixir_segment", "elixir_bar_0", "elixir_bar_10"):
            self.assertIn(n, names)
        meta = self.doc["meta"]
        self.assertEqual(meta["kind"], "card_kit")
        self.assertEqual(meta["role"], "ui")
        self.assertTrue(self.res["svg"].endswith(".svg"))
        self.assertEqual(self.sprites["card_witch"]["cost"], 5)
        self.assertEqual(len(self.sprites["elixir_bar_frame"]["slots"]), 10)
        win = self.sprites["frame_rare"]["window"]
        self.assertTrue(win[2] > 80 and win[3] > 80, win)
        self.assertEqual(self.res["lint"], [])

    def test_disabled_is_grey(self):
        im = load(self.res["atlas"])
        sp = self.sprites["card_archers_disabled"]
        crop = im.crop((sp["x"], sp["y"], sp["x"] + sp["w"], sp["y"] + sp["h"]))
        sat = [max(p[:3]) - min(p[:3]) for p in crop.getdata() if p[3] > 200]
        self.assertLess(max(sat), 12)

    def test_sheets(self):
        names = {os.path.basename(p) for p in self.res["sheets"]}
        for n in ("tap_ripple", "deploy_puff", "legendary_shimmer", "selected_pulse", "cooldown",
                  "elixir_segment_fill", "elixir_full"):
            self.assertIn(f"cards_arena_{n}_sheet.png", names)
        meta = read_json(self.res["out_dir"], "cards_arena_deploy_puff_sheet.json")["meta"]
        self.assertEqual(meta["vfx"]["layer"], "front")
        self.assertNotIn("animator", meta)

    def test_validation(self):
        for bad, word in (({"wat": 1}, "unknown key"), ({"size": [60, 40]}, "taller"),
                          ({"cards": [{"name": "X", "cost": 12}]}, "0..10"),
                          ({"rarities": ["mythic"]}, "rarities")):
            with self.assertRaises(vf.SpecError) as e:
                vf.GENERATOR_BLOCKS["cards"][0]({"name": "c", "cards": bad})
            self.assertIn(word, str(e.exception))

    def test_portrait_and_long_name(self):
        tmp = tempfile.mkdtemp()
        im = Image.new("RGBA", (12, 12), (0, 0, 0, 0))
        for x in range(2, 10):
            for y in range(2, 12):
                im.putpixel((x, y), (200, 40, 40, 255))
        im.save(os.path.join(tmp, "hero.png"))
        p = os.path.join(tmp, "c.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"name": "c", "style": False, "cards": {"cards": [
                {"name": "Hero", "cost": 1, "portrait": "hero.png"},
                {"name": "Very long name for a card", "cost": 2}], "vfx": False, "elixir": False}}, f)
        res = vf.render(p, os.path.join(tmp, "out"))
        self.assertTrue(any("wider than the banner" in w for w in res["lint"]), res["lint"])
        card = load(res["out_dir"], "pieces", "c_card_hero.png")
        reds = sum(1 for px in card.getdata() if px[3] > 200 and px[0] > 150 and px[1] < 90 and px[2] < 90)
        self.assertGreater(reds, 400)


class Gallery(unittest.TestCase):
    def test_readme_gallery_is_complete(self):
        import re
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        used = set(re.findall(r"samples/gallery/([\w.]+\.(?:gif|png))", readme))
        folder = os.path.join(ROOT, "samples", "gallery")
        on_disk = set(os.listdir(folder))
        self.assertTrue(used)
        self.assertEqual(used - on_disk, set(), "README links missing gallery files")
        self.assertEqual(on_disk - used, set(), "gallery files the README never shows")
        names = {os.path.splitext(os.path.basename(p))[0] for p in EXAMPLES}
        for ex in re.findall(r"`((?:bg|env|tileset|interior|scenery|actor|kit|uikit|ui|magic|vfx|imported)_\w+)`", readme):
            if ex not in ("kit_",):
                self.assertIn(ex, names, f"README names an example that does not exist: {ex}")
        self.assertLess(sum(os.path.getsize(os.path.join(folder, n)) for n in on_disk), 3 * 1024 * 1024)

    def test_gallery_script_lists_real_examples(self):
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        try:
            import build_gallery
        finally:
            sys.path.pop(0)
        names = {os.path.splitext(os.path.basename(p))[0] for p in EXAMPLES}
        self.assertEqual(set(build_gallery.NEEDED) - names, set())


class Golden(unittest.TestCase):
    def test_golden(self):
        got = golden_hashes()
        if os.environ.get("VF_UPDATE_GOLDEN"):
            with open(GOLDEN, "w") as f:
                json.dump(got, f, indent=2, sort_keys=True)
                f.write("\n")
        with open(GOLDEN) as f:
            want = json.load(f)
        self.assertEqual(got, want, "renders changed; if intended, run with VF_UPDATE_GOLDEN=1")


if __name__ == "__main__":
    unittest.main()
