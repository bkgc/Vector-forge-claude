"""Game-pipeline metadata shared by every VectorForge sheet.

write_sheet() calls enrich_sheet_meta() for each character-like sheet. It adds what an engine needs to *play*
the art, not only to show it:

  meta.animator   a game-ready Animator layout: locomotion (idle / walk / run by a Speed value), one-shot
                  actions fired by triggers (attack, cast, hurt...), looping holds driven by a bool (stun,
                  block) and death driven by a Dead bool. Directional sheets (actions per direction) get one
                  2D blend tree per action on DirX / DirY. The Unity importer builds the controller from it.
  meta.events     [{"tag", "frame", "name"}]: gameplay moments on exact frames (strike, spawn, hit, takeoff,
                  ground, footstep...). Actor events, spec "events" and sensible defaults for attacks, hurts
                  and deaths. Unity gets an AnimationEvent per entry that calls VectorForgeEvent(name).

Pure Python + Pillow, no engine knowledge beyond names.
"""

import re

# ----------------------------------------------------------------------------- directions

DIR_VECTORS = {
    "down": (0.0, -1.0), "up": (0.0, 1.0), "right": (1.0, 0.0), "left": (-1.0, 0.0),
    "downright": (0.7071, -0.7071), "downleft": (-0.7071, -0.7071),
    "upright": (0.7071, 0.7071), "upleft": (-0.7071, 0.7071),
    "front": (0.0, -1.0), "back": (0.0, 1.0), "side": (1.0, 0.0),
    "s": (0.0, -1.0), "n": (0.0, 1.0), "e": (1.0, 0.0), "w": (-1.0, 0.0),
    "se": (0.7071, -0.7071), "sw": (-0.7071, -0.7071), "ne": (0.7071, 0.7071), "nw": (-0.7071, 0.7071),
}
# longest suffix first so "DownRight" is not read as "Right"
_DIR_KEYS = sorted(DIR_VECTORS, key=len, reverse=True)

# ----------------------------------------------------------------------------- action roles

LOCOMOTION = {"idle": 0.0, "stand": 0.0, "walk": 0.1, "move": 0.1, "run": 0.6, "sprint": 0.9}
DEATH_WORDS = ("death", "die", "dead", "defeat")
HURT_WORDS = ("hurt", "hit", "damage", "damaged")
STRIKE_WORDS = ("attack", "slash", "punch", "kick", "combo", "strike", "bite", "stab", "smash", "special")
SPAWN_WORDS = ("shoot", "cast", "throw", "fire", "spell")


def split_dir(tag):
    """'walk_DownRight' -> ('walk', 'downright'); 'AttackWithStun' -> ('attack_with_stun', '')."""
    low = tag.lower()
    base, d = tag, ""
    for k in _DIR_KEYS:
        if any(low.endswith(sep + k) for sep in ("_", "-", " ")) and len(low) > len(k) + 1:
            base, d = tag[: -len(k) - 1], k
            break
    base = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", base).lower()
    return re.sub(r"[^a-z0-9]+", "_", base).strip("_"), d


def pascal(name):
    """'death_normal' -> 'DeathNormal', 'attack with stun' -> 'AttackWithStun'."""
    parts = re.split(r"[^0-9a-zA-Z]+", name)
    out = "".join(p[:1].upper() + p[1:] for p in parts if p)
    return out or "Action"


def _word_in(base, words):
    toks = [t for t in re.split(r"[^a-z0-9]+", base) if t]
    if not toks:
        return False
    # "attackwithstun" style names from CamelCase tags: also match prefixes
    return any(t in words for t in toks) or any(base.startswith(w) for w in words)


def _death_rank(base):
    # the plain "death" / "die" wins the Dead state; variants ("death_normal") stay triggers
    return 0 if base in DEATH_WORDS else 1


def animator_meta(tags):
    """Build meta.animator from frameTags ({name, loop, from, to}). Returns None for non-character sheets."""
    groups = {}  # base -> {dir: tag}
    loops = {}
    order = []
    for t in tags:
        base, d = split_dir(t["name"])
        if base not in groups:
            groups[base] = {}
            order.append(base)
        groups[base].setdefault(d, t["name"])
        loops[base] = loops.get(base, False) or bool(t.get("loop", True))
    if not any(b in ("idle", "stand") for b in groups):
        return None  # no idle: not a character sheet (props, VFX, UI, backgrounds)
    if len(groups) < 2:
        return None

    multi = [b for b in order if len([d for d in groups[b] if d]) >= 2]
    directional = len(multi) * 2 >= len(order)
    dirs_seen = []
    states = []
    for base in order:
        g = groups[base]
        if directional and any(d for d in g):
            clips = [{"tag": tag, "x": DIR_VECTORS[d][0], "y": DIR_VECTORS[d][1]} for d, tag in g.items() if d]
            for c in clips:
                dn = split_dir(c["tag"])[1]
                if dn not in dirs_seen:
                    dirs_seen.append(dn)
        else:
            # one clip: the plain tag, or the first one found ("walk" beats "walk_left")
            tag = g.get("", next(iter(g.values())))
            clips = [{"tag": tag, "x": 0.0, "y": 0.0}]
        st = {"name": base, "param": pascal(base), "clips": clips}
        if base in LOCOMOTION and not (base == "stand" and "idle" in groups):
            st["role"], st["speed"] = "locomotion", LOCOMOTION[base]
        elif _word_in(base, DEATH_WORDS) and not loops[base]:
            st["role"] = "death"
        elif loops[base]:
            st["role"] = "hold"
        else:
            st["role"] = "action"
        states.append(st)

    deaths = sorted([s for s in states if s["role"] == "death"], key=lambda s: _death_rank(s["name"]))
    for s in deaths[1:]:
        s["role"] = "action"  # extra deaths (death_normal) play by trigger
    if deaths:
        deaths[0]["param"] = "Dead"

    loco = sorted([s for s in states if s["role"] == "locomotion"], key=lambda s: s["speed"])
    # without a walk, run starts at the walk threshold
    for i, s in enumerate(loco):
        if i == 1 and s["speed"] > LOCOMOTION["walk"]:
            s["speed"] = LOCOMOTION["walk"]
    default = loco[0]["name"] if loco else states[0]["name"]
    has_left = any(DIR_VECTORS[d][0] < 0 for d in dirs_seen)
    return {
        "default": default,
        "directional": directional,
        "directions": dirs_seen,
        # side-view sheets drawn facing right: the runtime mirrors the sprite when moving left
        "flip_x": not has_left,
        "parameters": {"speed": "Speed", "dir_x": "DirX", "dir_y": "DirY", "dead": "Dead"},
        "states": states,
    }


# ----------------------------------------------------------------------------- events

def _reach(img, facing):
    """How far the opaque pixels reach along the facing direction (image y points down)."""
    bb = img.getchannel("A").getbbox()
    if bb is None:
        return -1e9
    fx, fy = facing
    return max(x * fx - y * fy for x in (bb[0], bb[2]) for y in (bb[1], bb[3]))


def infer_events(tag, frames, loop, durations=None):
    """Default gameplay events for a tag that declares none."""
    base, d = split_dir(tag)
    n = len(frames)
    if n < 2 or loop:
        return []
    if _word_in(base, DEATH_WORDS):
        return [{"frame": 0, "name": "hit"}, {"frame": n - 1, "name": "ground"}]
    if _word_in(base, HURT_WORDS):
        return [{"frame": 0, "name": "hit"}]
    name = "spawn" if _word_in(base, SPAWN_WORDS) else ("strike" if _word_in(base, STRIKE_WORDS) else None)
    if name is None:
        if base.startswith("jump"):
            return [{"frame": min(1, n - 1), "name": "takeoff"}]
        return []
    # the strike lands where the pose reaches farthest forward after the anticipation frame; on a tie the
    # longer-held frame wins (contact poses are held, smears are fast)
    facing = DIR_VECTORS.get(d, (1.0, 0.0))
    durs = durations or [100] * n
    best = max(range(1, n), key=lambda i: (_reach(frames[i], facing), durs[i] if i < len(durs) else 0, -i))
    return [{"frame": best, "name": name}]


def collect_events(meta, rendered, anims, spec_events=None, durations=None):
    """meta.events as a flat list: actor events, then spec events, then inferred defaults."""
    declared = {}
    actor = meta.get("actor") or {}
    for tag, evs in (actor.get("events") or {}).items():
        declared.setdefault(tag, []).extend(evs)
    for tag, evs in (spec_events or {}).items():
        for e in evs:
            if isinstance(e, dict) and "frame" in e and "name" in e:
                declared.setdefault(tag, []).append({"frame": int(e["frame"]), "name": str(e["name"])})
    out = []
    for tag, frames in rendered.items():
        evs = declared.get(tag)
        if evs is None:
            evs = infer_events(tag, frames, anims.get(tag, {}).get("loop", True), (durations or {}).get(tag))
        for e in evs:
            if 0 <= e["frame"] < len(frames):
                out.append({"tag": tag, "frame": e["frame"], "name": e["name"]})
    return out


SKIP_META = ("ui", "vfx", "background", "variant_of", "layer_of", "overlay_for", "magic", "kind")


def is_character_sheet(meta):
    return not any(meta.get(k) for k in SKIP_META)


# ----------------------------------------------------------------------------- hurtboxes and hitboxes
# Boxes are [x, y, w, h] in cell pixels, top-left origin, like frames[].frame.

def _mask_counts(img):
    a = img.getchannel("A").point(lambda v: 1 if v >= 128 else 0)
    w, h = img.size
    px = a.load()
    cols = [0] * w
    rows = [0] * h
    for y in range(h):
        for x in range(w):
            if px[x, y]:
                cols[x] += 1
                rows[y] += 1
    return cols, rows, px


def hurtbox(img, core=0.35):
    """The body: opaque columns and rows trimmed of thin parts (weapons, ears, tails, smears)."""
    cols, rows, _ = _mask_counts(img)
    if not any(cols):
        return None

    def span(counts):
        lim = max(counts) * core
        idx = [i for i, c in enumerate(counts) if c >= lim and c > 0]
        return idx[0], idx[-1]
    x0, x1 = span(cols)
    y0, y1 = span(rows)
    return [x0, y0, x1 - x0 + 1, y1 - y0 + 1]


def _facing(tag):
    _, d = split_dir(tag)
    return DIR_VECTORS.get(d, (1.0, 0.0)) if d else (1.0, 0.0)


def hitbox(img, body, facing, min_px=2):
    """Attack area on a strike frame: opaque pixels past the body's front edge, or a box just ahead of it."""
    w, h = img.size
    bx, by, bw, bh = body
    fx, fy = facing
    _, _, px = _mask_counts(img)

    def ahead(x, y):
        hx = (fx > 0.3 and x >= bx + bw) or (fx < -0.3 and x < bx)
        vy = (fy > 0.3 and y < by) or (fy < -0.3 and y >= by + bh)  # facing up = towards smaller image y
        return hx or vy
    xs, ys = [], []
    for y in range(h):
        for x in range(w):
            if px[x, y] and ahead(x, y):
                xs.append(x)
                ys.append(y)
    # a box half the body's size just ahead of it: punches and bites that stay inside the outline, and
    # top-down swings that only peek past the body
    rw, rh = max(2, bw // 2), max(2, bh // 2)
    cx = bx + bw / 2 + fx * (bw / 2 + rw / 2)
    cy = by + bh / 2 - fy * (bh / 2 + rh / 2)
    ax0 = int(round(min(max(cx - rw / 2, 0), w - rw)))
    ay0 = int(round(min(max(cy - rh / 2, 0), h - rh)))
    if len(xs) < min_px:
        return [ax0, ay0, rw, rh]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    if (x1 - x0 + 1) * (y1 - y0 + 1) * 10 < bw * bh:
        x0, y0 = min(x0, ax0), min(y0, ay0)
        x1, y1 = max(x1, ax0 + rw - 1), max(y1, ay0 + rh - 1)
    return [x0, y0, x1 - x0 + 1, y1 - y0 + 1]


def frame_boxes(rendered, events, active=2):
    """Per frame {'hurtbox', 'hitbox'?}. The hurtbox stays the body of the animation's first frame (games keep
    it steady so a sword swing or a smear does not grow it); it follows each frame only for locomotion, death and
    knockdowns, where the body really moves. Hitboxes cover each strike frame and the next active-1 frames."""
    strikes = {}
    for e in events:
        if e["name"] == "strike":
            strikes.setdefault(e["tag"], []).append(e["frame"])
    out = []
    for tag, frames in rendered.items():
        live = set()
        for f in strikes.get(tag, []):
            live.update(range(f, min(f + active, len(frames))))
        facing = _facing(tag)
        base, _ = split_dir(tag)
        follow = base in LOCOMOTION or _word_in(base, DEATH_WORDS) or _word_in(base, ("jump", "fall", "knock", "dash", "roll"))
        ref = hurtbox(frames[0]) if frames else None
        for i, img in enumerate(frames):
            box = {}
            body = hurtbox(img) if (follow or ref is None) else ref
            if body:
                box["hurtbox"] = body
                if i in live:
                    box["hitbox"] = hitbox(img, body, facing)
            out.append(box)
    return out


def footprint(img, depth=0.3):
    """Collision base of a prop seen from 3/4 top-down: the bottom band of its opaque area."""
    bb = img.getchannel("A").point(lambda v: 255 if v >= 128 else 0).getbbox()
    if bb is None:
        return None
    x0, y0, x1, y1 = bb
    hgt = max(1, int(round((y1 - y0) * depth)))
    band = img.crop((x0, y1 - hgt, x1, y1)).getchannel("A").point(lambda v: 255 if v >= 128 else 0).getbbox()
    if band is None:
        return [x0, y1 - hgt, x1 - x0, hgt]
    return [x0 + band[0], y1 - hgt, band[2] - band[0], hgt]


def enrich_sheet_meta(meta, rendered, anims, spec_events=None, durations=None, frames=None):
    """Add meta.animator and meta.events to a character sheet's meta (in place), and per-frame hurtbox /
    hitbox to `frames` (the sheet JSON's frame list, same order as `rendered`)."""
    if not is_character_sheet(meta):
        return meta
    am = animator_meta(meta.get("frameTags", []))
    if am is None:
        return meta
    meta["animator"] = am
    meta["events"] = collect_events(meta, rendered, anims, spec_events, durations)
    if frames is not None:
        for fr, box in zip(frames, frame_boxes(rendered, meta["events"])):
            fr.update(box)
    return meta
