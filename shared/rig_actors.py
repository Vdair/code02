"""Reusable articulated anime-noir character renderer (sharp, stylish, rigged).

Bridges the gap between static portrait stickers and Beat Story's rounded
default silhouettes: draws sharp, sculpted anime-noir characters purely in
code so they support full keyframed motion (breathing, lean, head tilt,
2-segment arm & hand IK, gaze/nod, facing flip) on every beat!

Profiles:
  - ``xiao_zhou`` (A): lean build, layered swept short hair, half-rim glasses
    with cyan gleam, rolled-sleeve navy shirt + charcoal vest, cyan rim light.
  - ``lin_lan`` (B): slender neck, razor-cut chin bob tucked behind studded
    ear, peak-lapel tailored blazer over black silk V-neck + gold collarbone
    chain, coral-crimson rim light.
  - ``director`` (C): towering broad power shoulders, squared jaw, slicked-back
    hair, double-breasted charcoal suit, dark-gold tie + gold tie bar, amber rim.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from PIL import Image, ImageDraw, ImageFilter

from .fonts import get_font

_PROFILES: Dict[str, Dict[str, Any]] = {
    "xiao_zhou": {
        "shoulder_w": 84,
        "waist_w": 56,
        "torso_h": 212,
        "neck_w": 22,
        "neck_h": 34,
        "head_scale": 1.0,
        "body": (16, 24, 38),
        "suit": (24, 30, 42),
        "shirt": (24, 42, 72),
        "accent": (102, 218, 250),
        "rim": (118, 224, 255),
        "skin": (24, 28, 36),
    },
    "lin_lan": {
        "shoulder_w": 72,
        "waist_w": 46,
        "torso_h": 200,
        "neck_w": 17,
        "neck_h": 42,
        "head_scale": 0.94,
        "body": (19, 17, 26),
        "suit": (30, 26, 36),
        "shirt": (16, 15, 22),
        "accent": (255, 107, 87),
        "rim": (255, 122, 102),
        "skin": (30, 26, 32),
    },
    "director": {
        "shoulder_w": 116,
        "waist_w": 86,
        "torso_h": 238,
        "neck_w": 30,
        "neck_h": 30,
        "head_scale": 1.08,
        "body": (15, 17, 24),
        "suit": (26, 28, 36),
        "shirt": (195, 198, 206),
        "accent": (244, 201, 93),
        "rim": (255, 214, 118),
        "skin": (46, 38, 34),
    },
}


def _rot(pt: Tuple[float, float], origin: Tuple[float, float], ang: float) -> Tuple[float, float]:
    c, s = math.cos(ang), math.sin(ang)
    dx, dy = pt[0] - origin[0], pt[1] - origin[1]
    return (origin[0] + dx * c - dy * s, origin[1] + dx * s + dy * c)


def _solve_ik_2(sh: Tuple[float, float], target: Tuple[float, float], l1: float, l2: float, bend_dir: float) -> Tuple[Tuple[float, float], Tuple[float, float]]:
    dx, dy = target[0] - sh[0], target[1] - sh[1]
    dist = max(1e-3, math.hypot(dx, dy))
    max_d = (l1 + l2) * 0.99
    min_d = abs(l1 - l2) + 2.0
    d = max(min_d, min(max_d, dist))
    ux, uy = dx / dist, dy / dist
    hand = (sh[0] + ux * d, sh[1] + uy * d)
    cos_a = max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)))
    sin_a = math.sqrt(max(0.0, 1.0 - cos_a * cos_a)) * bend_dir
    px, py = -uy, ux
    elbow = (
        sh[0] + (ux * cos_a + px * sin_a) * l1,
        sh[1] + (uy * cos_a + py * sin_a) * l1,
    )
    return elbow, hand


def _xf(pts: List[Tuple[float, float]], origin: Tuple[float, float], scale: float, facing: int, lean_ang: float) -> List[Tuple[float, float]]:
    out = []
    for x, y in pts:
        rx, ry = _rot((x * facing * scale, y * scale), (0.0, 0.0), lean_ang)
        out.append((origin[0] + rx, origin[1] + ry))
    return out


def _draw_head(d: ImageDraw.ImageDraw, profile: str, cfg: dict, neck_top: Tuple[float, float], scale: float, facing: int, head_ang: float):
    hs = cfg["head_scale"] * scale
    rim = cfg["rim"] + (240,)
    rim_soft = cfg["rim"] + (120,)
    acc = cfg["accent"] + (255,)
    lw = max(2, int(2.6 * scale))

    def tp(pts):
        out = []
        for x, y in pts:
            rx, ry = _rot((x * facing * hs, y * hs), (0.0, 0.0), head_ang)
            out.append((neck_top[0] + rx, neck_top[1] + ry))
        return out

    # Sharp sculpted face contour (distinct per character!)
    if profile == "xiao_zhou":
        jaw = [(-22, -6), (-27, -28), (-24, -56), (4, -64), (27, -50), (31, -24), (22, -2), (4, 8)]
        d.polygon(tp(jaw), fill=cfg["skin"] + (255,))
        # Rim light along nose bridge & sharp jawline
        d.line(tp([(24, -48), (31, -24), (22, -2), (4, 8)]), fill=rim, width=lw)
        # Layered swept sharp dark hair with spiky bangs
        hair = [
            (-30, -34), (-38, -56), (-22, -80), (6, -86), (34, -74),
            (40, -52), (30, -40), (22, -56), (14, -44), (6, -58),
            (-2, -46), (-14, -58), (-24, -44),
        ]
        d.polygon(tp(hair), fill=(11, 14, 22, 255))
        d.line(tp([(-38, -56), (-22, -80), (6, -86), (34, -74), (40, -52)]), fill=rim, width=lw)
        # Sleek thin half-rim glasses with cyan lens reflection gleam
        g_pts = tp([(1, -35), (27, -34), (28, -23), (3, -24)])
        d.polygon(g_pts, fill=(102, 218, 250, 95), outline=acc, width=max(2, int(2.2 * scale)))
        d.line(tp([(-23, -34), (1, -35)]), fill=acc, width=max(1, int(1.8 * scale)))
        # Crisp slash gleam on glass
        d.line(tp([(8, -33), (18, -25)]), fill=(235, 252, 255, 235), width=max(1, int(1.8 * scale)))

    elif profile == "lin_lan":
        # Slender sculpted face with subtle chin contour
        jaw = [(-20, -4), (-24, -26), (-20, -52), (6, -60), (25, -46), (27, -22), (17, 1), (3, 9)]
        d.polygon(tp(jaw), fill=cfg["skin"] + (255,))
        d.line(tp([(24, -44), (27, -22), (17, 1), (3, 9)]), fill=rim, width=lw)
        # Tiny sharp cold eye catchlight + subtle half-smile contour
        d.line(tp([(8, -32), (19, -33)]), fill=(255, 212, 206, 215), width=max(1, int(1.8 * scale)))
        d.line(tp([(6, -12), (16, -14)]), fill=rim_soft, width=max(1, int(1.5 * scale)))
        # Chic razor-cut chin-length layered bob tucked behind ear
        bob_back = [
            (-36, -16), (-42, -46), (-28, -76), (2, -84), (30, -72),
            (36, -42), (28, -48), (18, -56), (4, -60), (-14, -52),
            (-22, -26), (-18, 12), (-32, 8),
        ]
        d.polygon(tp(bob_back), fill=(18, 14, 24, 255))
        d.line(tp([(-42, -46), (-28, -76), (2, -84), (30, -72)]), fill=rim, width=lw)
        # Front cheek-framing sharp hair lock
        lock = [(20, -64), (34, -44), (32, -8), (22, 12), (20, -14), (24, -40)]
        d.polygon(tp(lock), fill=(20, 15, 26, 255))
        d.line(tp([(34, -44), (32, -8), (22, 12)]), fill=rim, width=max(1, int(1.8 * scale)))
        # Minimalist gleaming stud earring on exposed ear
        ex, ey = tp([(-20, -18)])[0]
        er = max(2, int(3.2 * hs))
        d.ellipse((ex - er, ey - er, ex + er, ey + er), fill=(255, 232, 200, 255))

    else:  # director
        # Strong commanding squared jawline & heavy brow shadow
        jaw = [(-26, -2), (-30, -30), (-26, -58), (6, -66), (31, -52), (35, -26), (30, 0), (14, 12), (-8, 10)]
        d.polygon(tp(jaw), fill=cfg["skin"] + (255,))
        # Deep shadowed eye sockets under heavy brow
        d.polygon(tp([(2, -40), (26, -40), (24, -29), (4, -30)]), fill=(12, 12, 18, 235))
        d.line(tp([(2, -40), (26, -40)]), fill=rim_soft, width=max(1, int(1.8 * scale)))
        d.line(tp([(31, -52), (35, -26), (30, 0), (14, 12)]), fill=rim, width=lw)
        # Sharp slicked-back dark hair with clean tapered sides
        hair = [
            (-32, -26), (-36, -54), (-22, -80), (10, -84), (36, -68),
            (38, -48), (24, -56), (4, -60), (-16, -54), (-22, -32),
        ]
        d.polygon(tp(hair), fill=(16, 16, 22, 255))
        d.line(tp([(-36, -54), (-22, -80), (10, -84), (36, -68)]), fill=rim, width=lw)
        d.line(tp([(-18, -70), (16, -70)]), fill=rim_soft, width=max(1, int(1.6 * scale)))


def _draw_arm(d: ImageDraw.ImageDraw, sh: Tuple[float, float], hand_target: Tuple[float, float], scale: float, facing: int, cfg: dict, is_near: bool):
    l1, l2 = 104 * scale, 100 * scale
    bend = 1.0 if facing >= 0 else -1.0
    elbow, hand = _solve_ik_2(sh, hand_target, l1, l2, bend)
    w_up = max(8, int((24 if is_near else 20) * scale))
    w_lo = max(7, int((20 if is_near else 17) * scale))
    col = cfg["suit"] + (255,) if is_near else (int(cfg["suit"][0] * 0.72), int(cfg["suit"][1] * 0.72), int(cfg["suit"][2] * 0.72), 255)
    rim = cfg["rim"] + (225 if is_near else 120,)
    # Upper arm & forearm sleeves
    d.line([sh, elbow], fill=col, width=w_up, joint="curve")
    d.line([elbow, hand], fill=col, width=w_lo, joint="curve")
    # Crisp edge rim light along outer arm edge only
    d.line([sh, elbow, hand], fill=rim, width=max(1, int(1.6 * scale)), joint="curve")
    # Subtle cuff accent & wrist watch band
    dx, dy = hand[0] - elbow[0], hand[1] - elbow[1]
    ln = max(1e-3, math.hypot(dx, dy))
    cx, cy = hand[0] - dx / ln * 12 * scale, hand[1] - dy / ln * 12 * scale
    px, py = -dy / ln * (w_lo * 0.48), dx / ln * (w_lo * 0.48)
    d.line([(cx - px, cy - py), (cx + px, cy + py)], fill=cfg["accent"] + (235,), width=max(2, int(3.2 * scale)))
    # Crisp hand silhouette
    hr = max(5, int(9.5 * scale))
    d.ellipse((hand[0] - hr, hand[1] - hr, hand[0] + hr, hand[1] + hr), fill=cfg["skin"] + (255,), outline=rim, width=max(1, int(1.5 * scale)))


def rig_actor(ctx, f, spec):
    """Beat Story FX (phase='post'): draw an articulated sharp anime-noir actor.

    Spec keys:
      profile: 'xiao_zhou' | 'lin_lan' | 'director'
      from, to: optional cue/frame window
      pos: [x, y] or keyframe track (world 1920x1080 hip/seat anchor)
      scale: float (default 1.35)
      facing: 1 (right) | -1 (left)
      lean: degrees (positive leans forward toward facing direction), keyframeable
      tilt: head tilt degrees (positive nods down/forward), keyframeable
      hand: [x, y] world target or keyframe track (optional; otherwise relaxed)
      breath: subtle breathing amplitude (default 3.0 px)
    """
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return

    profile = spec.get("profile", "xiao_zhou")
    cfg = _PROFILES.get(profile, _PROFILES["xiao_zhou"])
    sc_world = float(spec.get("scale", 1.35))
    facing = int(ctx.step(spec.get("facing", 1), default=1))
    lean_deg = float(ctx.val(spec.get("lean", 0.0), default=0.0))
    tilt_deg = float(ctx.val(spec.get("tilt", 0.0), default=0.0))
    wx, wy = ctx.pos(spec.get("pos", [960, 860]))

    # Subtle living breathing cycle
    breath_amp = float(spec.get("breath", 3.5))
    breath = math.sin((f / ctx.fps) * 2.15 + (0.0 if facing > 0 else 1.7)) * breath_amp

    # Convert world position to current output frame pixels
    ox, oy = ctx.cam.p(wx, wy)
    scale = ctx.cam.n(sc_world)
    lean_rad = math.radians(lean_deg) * facing
    head_rad = lean_rad + math.radians(tilt_deg) * facing

    sw = cfg["shoulder_w"]
    ww = cfg["waist_w"]
    th = cfg["torso_h"] + breath
    nw = cfg["neck_w"]
    nh = cfg["neck_h"]

    w, h = ctx.im.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rim = cfg["rim"] + (240,)
    lw = max(2, int(2.6 * scale))

    # Optional hand target in screen pixels
    if "hand" in spec:
        hx, hy = ctx.pos(spec["hand"])
        hand_px = ctx.cam.p(hx, hy)
    else:
        hx_local, hy_local = _rot((facing * (sw * 0.62) * scale, (-th * 0.22) * scale), (0.0, 0.0), lean_rad)
        hand_px = (ox + hx_local, oy + hy_local)

    # Shoulder & hip anchor in screen coords
    sh_far = _xf([(-sw * 0.42, -th + 18)], (ox, oy), scale, facing, lean_rad)[0]
    sh_near = _xf([(sw * 0.32, -th + 24)], (ox, oy), scale, facing, lean_rad)[0]
    far_hand = (hand_px[0] + facing * 18 * scale, hand_px[1] + 10 * scale)

    # 1. Far arm (behind torso)
    _draw_arm(d, sh_far, far_hand, scale, facing, cfg, is_near=False)

    # 2. Structured sharp torso / tailored suit jacket / vest
    torso_pts = _xf([
        (-ww * 0.72, 160),   # hip/lower skirt/jacket extending cleanly below frame
        (-ww * 0.62, 0),
        (-sw * 0.64, -th + 18),
        (-sw * 0.28, -th),
        (sw * 0.28, -th),
        (sw * 0.68, -th + 16),
        (ww * 0.66, 0),
        (ww * 0.78, 160),
    ], (ox, oy), scale, facing, lean_rad)
    d.polygon(torso_pts, fill=cfg["suit"] + (255,))
    # Sharp rim light tracing leading shoulder and back edge
    d.line([torso_pts[1], torso_pts[2], torso_pts[3]], fill=rim, width=lw)
    d.line([torso_pts[4], torso_pts[5], torso_pts[6]], fill=rim, width=lw)

    # Outfit signature details!
    if profile == "xiao_zhou":
        # Open navy shirt collar V + vest buttons
        v_pts = _xf([(-18, -th), (0, -th + 74), (22, -th)], (ox, oy), scale, facing, lean_rad)
        d.polygon(v_pts, fill=cfg["shirt"] + (255,))
        d.line(_xf([(-20, -th + 2), (-2, -th + 74), (22, -th + 2)], (ox, oy), scale, facing, lean_rad), fill=cfg["accent"] + (210,), width=max(1, int(2.0 * scale)))
        for bi in range(3):
            bx, by = _xf([(2, -th + 96 + bi * 28)], (ox, oy), scale, facing, lean_rad)[0]
            br = max(2, int(2.5 * scale))
            d.ellipse((bx - br, by - br, bx + br, by + br), fill=(110, 130, 155, 210))
    elif profile == "lin_lan":
        # Sleek black silk V-neck + peak blazer lapels + delicate gold collarbone chain
        v_pts = _xf([(-14, -th), (4, -th + 92), (24, -th)], (ox, oy), scale, facing, lean_rad)
        d.polygon(v_pts, fill=(14, 12, 18, 255))
        # Sharp peak lapels
        d.polygon(_xf([(-14, -th), (-34, -th + 28), (-14, -th + 52), (4, -th + 92)], (ox, oy), scale, facing, lean_rad), fill=(36, 30, 42, 255), outline=rim, width=max(1, int(1.5 * scale)))
        d.polygon(_xf([(24, -th), (40, -th + 28), (22, -th + 54), (4, -th + 92)], (ox, oy), scale, facing, lean_rad), fill=(36, 30, 42, 255), outline=rim, width=max(1, int(1.5 * scale)))
        # Delicate gold collarbone necklace
        d.line(_xf([(-10, -th + 10), (4, -th + 24), (18, -th + 10)], (ox, oy), scale, facing, lean_rad), fill=(248, 214, 130, 235), width=max(1, int(1.8 * scale)))
    else:  # director
        # Crisp shirt triangle + dark-gold silk tie + gleaming gold tie bar + double-breasted lapels
        v_pts = _xf([(-22, -th), (2, -th + 108), (26, -th)], (ox, oy), scale, facing, lean_rad)
        d.polygon(v_pts, fill=cfg["shirt"] + (255,))
        tie_pts = _xf([(-6, -th + 10), (8, -th + 10), (14, -th + 96), (2, -th + 114), (-10, -th + 96)], (ox, oy), scale, facing, lean_rad)
        d.polygon(tie_pts, fill=(138, 106, 42, 255))
        # Gleaming gold tie bar
        d.line(_xf([(-9, -th + 56), (13, -th + 56)], (ox, oy), scale, facing, lean_rad), fill=(255, 224, 128, 255), width=max(2, int(3.0 * scale)))
        # Wide authoritative peak lapels
        d.polygon(_xf([(-22, -th), (-54, -th + 30), (-26, -th + 66), (2, -th + 114)], (ox, oy), scale, facing, lean_rad), fill=(34, 36, 46, 255), outline=rim, width=max(1, int(1.6 * scale)))
        d.polygon(_xf([(26, -th), (56, -th + 30), (28, -th + 66), (2, -th + 114)], (ox, oy), scale, facing, lean_rad), fill=(34, 36, 46, 255), outline=rim, width=max(1, int(1.6 * scale)))

    # 3. Sculpted neck
    neck_pts = _xf([
        (-nw * 0.55, -th + 4),
        (-nw * 0.45, -th - nh),
        (nw * 0.45, -th - nh),
        (nw * 0.55, -th + 4),
    ], (ox, oy), scale, facing, lean_rad)
    d.polygon(neck_pts, fill=cfg["skin"] + (255,))
    neck_top = _xf([(0, -th - nh + 6)], (ox, oy), scale, facing, lean_rad)[0]

    # 4. Head (independently articulated with tilt!)
    _draw_head(d, profile, cfg, neck_top, scale, facing, head_rad)

    # 5. Near arm (in front of torso)
    _draw_arm(d, sh_near, hand_px, scale, facing, cfg, is_near=True)

    # Subtle ambient rim glow behind silhouette for cinematic integration
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ga = layer.getchannel("A").point(lambda v: int(v * 0.30))
    col_im = Image.new("RGBA", (w, h), cfg["rim"] + (255,))
    col_im.putalpha(ga)
    glow = col_im.filter(ImageFilter.GaussianBlur(radius=max(6, int(10 * scale))))

    base = ctx.im.convert("RGBA")
    base = Image.alpha_composite(base, glow)
    base = Image.alpha_composite(base, layer)
    ctx.im.paste(base.convert("RGB"), (0, 0))


rig_actor.phase = "post"
