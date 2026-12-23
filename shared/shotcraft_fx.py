"""Pure-Python ports of 6 high-value Shotcraft shot recipes for Beat Story.

Faithfully translates the timing curves, visual signatures, and motion grammar
of Shotcraft cards (from Remotion specs) into fast, cross-host Pillow + NumPy
FX with dict-format ``sfx_events`` auto-registered via ``shared/flow.py``:

  1. ``spotlight_sweep``      - strict-linear searchlight reveal + glowing edge
  2. ``scan_bracket_sweep``   - staggered L-brackets + clipped scanning trail
  3. ``circle_match_iris``    - concentric semantic circular iris reveal
  4. ``before_after_slider``  - 5:1 fast-whip / slow-scrub truth-reveal slider
  5. ``doc_typewriter``       - floating dark-stage dossier typewriter reveal
  6. ``grain_dissolve``       - sentence boils into grain -> bold wordmark outro
"""
from __future__ import annotations

import math
from typing import List, Tuple

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .fonts import get_font


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _ease_out(t: float) -> float:
    t = _clamp(t)
    return 1.0 - (1.0 - t) ** 3


def _ease_in_out(t: float) -> float:
    t = _clamp(t)
    return t * t * (3.0 - 2.0 * t)


def _ease_out_back(t: float) -> float:
    t = _clamp(t)
    c1 = 1.70158
    return 1.0 + (c1 + 1.0) * (t - 1.0) ** 3 + c1 * (t - 1.0) ** 2


def _hex_rgb(c: str) -> Tuple[int, int, int]:
    s = c.lstrip("#")
    if len(s) == 6:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    return 168, 128, 255


def _cue_frame(film, ref, default: int) -> int:
    if ref is None:
        return default
    try:
        return film.frame_of(ref)
    except Exception:
        return default


# ---------------------------------------------------------------------------
# 1. spotlight_sweep (Shotcraft: spotlight-sweep-moves, strict linear!)
# ---------------------------------------------------------------------------
def spotlight_sweep(ctx, f, spec):
    """Dark searchlight sweeps linearly across frame with 3-layer glowing edge."""
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return
    u = _clamp((f - f0) / max(1, f1 - f0))  # STRICT LINEAR per Shotcraft spec
    w, h = ctx.im.size
    col = _hex_rgb(spec.get("color", "#b07cff"))
    rad_end = float(spec.get("radius", 0.58)) * w
    cx = int((-0.12 + 1.24 * u) * w)
    cy = int(float(spec.get("y", 0.48)) * h)
    r = max(16, int(rad_end * (0.68 + 0.32 * u)))

    # Radial visibility mask (light reveals, outside stays moody dark)
    darkness = int(spec.get("darkness", 220))
    mask = Image.new("L", (w, h), darkness)
    hole = Image.new("L", (w, h), 0)
    ImageDraw.Draw(hole).ellipse((cx - r, cy - r, cx + r, cy + r), fill=darkness)
    hole = hole.filter(ImageFilter.GaussianBlur(radius=max(14, int(r * 0.24))))
    alpha = ImageChops.subtract(mask, hole)
    dark = Image.new("RGBA", (w, h), (5, 7, 13, 255))
    dark.putalpha(alpha)

    # Signature 3-layer glowing edge light line tracing the sweep head
    edge = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ed = ImageDraw.Draw(edge)
    ed.line([(cx, 0), (cx, h)], fill=col + (120,), width=max(4, int(w * 0.018)))
    edge_wide = edge.filter(ImageFilter.GaussianBlur(radius=max(10, int(w * 0.016))))
    core = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    cd = ImageDraw.Draw(core)
    cd.line([(cx, 0), (cx, h)], fill=col + (210,), width=max(2, int(w * 0.005)))
    cd.line([(cx, 0), (cx, h)], fill=(255, 240, 255, 235), width=max(1, int(w * 0.0018)))
    core = core.filter(ImageFilter.GaussianBlur(radius=max(2, int(w * 0.0025))))

    comp = Image.alpha_composite(ctx.im.convert("RGBA"), dark)
    comp = Image.alpha_composite(comp, edge_wide)
    comp = Image.alpha_composite(comp, core)
    ctx.im.paste(comp.convert("RGB"), (0, 0))


def _spotlight_sfx(film, shot, spec) -> List[dict]:
    f0 = _cue_frame(film, spec.get("from"), shot.f0)
    return [{"frame": f0, "sound": "swish", "db": 5.0, "pitch": 0.72, "cue": shot.spec.get("id", "spotlight")}]


spotlight_sweep.phase = "post"
spotlight_sweep.sfx_events = _spotlight_sfx


# ---------------------------------------------------------------------------
# 2. scan_bracket_sweep (Shotcraft: staggered L-brackets + clipped scan trail)
# ---------------------------------------------------------------------------
def scan_bracket_sweep(ctx, f, spec):
    """Still dossier card pops in, staggered L-brackets snap, clipped beam scans."""
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return
    u = _clamp((f - f0) / max(1, f1 - f0))
    w, h = ctx.im.size
    sc = w / 1920.0
    col = _hex_rgb(spec.get("color", "#66dafa"))

    canvas = Image.new("RGBA", (w, h), (8, 11, 19, 255))
    dw, dh = int(980 * sc), int(580 * sc)
    pop_p = _ease_out(u / 0.14)
    scale_d = 0.88 + 0.12 * pop_p
    cur_w, cur_h = int(dw * scale_d), int(dh * scale_d)
    dx0, dy0 = (w - cur_w) // 2, (h - cur_h) // 2
    rad = int(18 * sc)

    # Floating card body (strictly still after pop-in!)
    doc = Image.new("RGBA", (cur_w, cur_h), (0, 0, 0, 0))
    dd = ImageDraw.Draw(doc)
    dd.rounded_rectangle((0, 0, cur_w - 1, cur_h - 1), radius=rad, fill=(18, 24, 36, 252), outline=col + (110,), width=max(2, int(2.5 * sc)))

    # Card header & evidence rows
    ft = get_font(max(18, int(34 * sc)), bold=True)
    fr = get_font(max(14, int(26 * sc)), bold=False)
    fs = get_font(max(12, int(22 * sc)), bold=True)
    dd.text((int(42 * sc), int(34 * sc)), spec.get("title", "孤立信号检测档案"), font=ft, fill=(242, 246, 254, 250))
    dd.line([(int(42 * sc), int(94 * sc)), (cur_w - int(42 * sc), int(94 * sc))], fill=col + (70,), width=max(1, int(2 * sc)))

    rows = spec.get("rows", [
        {"k": "信号 01", "v": "“你朋友其实没那么替你着想”", "tag": "挑拨"},
        {"k": "信号 02", "v": "“周末别出去了，就陪我待着”", "tag": "断联"},
        {"k": "信号 03", "v": "“出了事只有我真正懂你”", "tag": "绑定"},
        {"k": "信号 04", "v": "“删掉你前任和闺蜜的微信”", "tag": "清场"},
    ])

    # Compute scan beam Y inside doc (3 smooth passes with brief end pause)
    scan_y = -1.0
    scan_dir = 1
    if 0.16 <= u <= 0.96:
        su = (u - 0.16) / 0.80 * 3.0
        p_idx = int(su)
        local = su - p_idx
        local_e = _ease_in_out(min(1.0, local / 0.88))
        scan_dir = 1 if (p_idx % 2 == 0) else -1
        pos = local_e if scan_dir == 1 else (1.0 - local_e)
        scan_y = (0.18 + 0.74 * pos) * cur_h

    row_y = int(128 * sc)
    row_h = int(92 * sc)
    for r_item in rows:
        hit = 0.0
        if scan_y >= 0:
            dist = abs(scan_y - (row_y + row_h * 0.45))
            hit = max(0.0, 1.0 - dist / (row_h * 0.95))
        if hit > 0.05:
            dd.rounded_rectangle((int(36 * sc), row_y, cur_w - int(36 * sc), row_y + row_h - int(14 * sc)), radius=int(10 * sc), fill=col + (int(42 * hit),))
        dd.text((int(52 * sc), row_y + int(20 * sc)), r_item.get("k", ""), font=fs, fill=col + (225,))
        dd.text((int(178 * sc), row_y + int(18 * sc)), r_item.get("v", ""), font=fr, fill=(238, 244, 252, int(205 + 50 * hit)))
        tag = r_item.get("tag", "")
        if tag:
            tw = int(92 * sc)
            dd.rounded_rectangle((cur_w - int(146 * sc), row_y + int(18 * sc), cur_w - int(146 * sc) + tw, row_y + int(56 * sc)), radius=int(8 * sc), fill=(116, 30, 38, int(185 + 70 * hit)), outline=(255, 108, 108, int(180 + 75 * hit)), width=1)
            dd.text((cur_w - int(126 * sc), row_y + int(24 * sc)), tag, font=fs, fill=(255, 224, 224, 250))
        row_y += row_h

    # Clipped scanning beam & directional trailing fade strictly inside doc rounded rect
    if scan_y >= 0:
        beam = Image.new("RGBA", (cur_w, cur_h), (0, 0, 0, 0))
        bd = ImageDraw.Draw(beam)
        tail = int(78 * sc)
        for s_i in range(0, tail, 4):
            ty = int(scan_y - s_i * scan_dir)
            if 0 <= ty < cur_h:
                ta = int(58 * (1.0 - s_i / tail) ** 1.4)
                bd.line([(0, ty), (cur_w, ty)], fill=col + (ta,), width=4)
        bd.line([(0, int(scan_y)), (cur_w, int(scan_y))], fill=(240, 252, 255, 235), width=max(2, int(3 * sc)))
        mask = Image.new("L", (cur_w, cur_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, cur_w - 1, cur_h - 1), radius=rad, fill=255)
        beam.putalpha(ImageChops.multiply(beam.getchannel("A"), mask))
        doc = Image.alpha_composite(doc, beam)

    canvas.alpha_composite(doc, (dx0, dy0))

    # Four staggered L-shaped viewfinder brackets with slight overshoot
    d = ImageDraw.Draw(canvas)
    arm_l = int(52 * sc)
    bw = max(3, int(5 * sc))
    corners = [(dx0, dy0, 1, 1), (dx0 + cur_w, dy0, -1, 1), (dx0, dy0 + cur_h, 1, -1), (dx0 + cur_w, dy0 + cur_h, -1, -1)]
    for i, (cx, cy, sx, sy) in enumerate(corners):
        st = 0.08 + i * 0.035
        bp = _ease_out_back((u - st) / 0.12)
        if u < st:
            continue
        off = int((1.0 - bp) * 26 * sc) - int(10 * sc)
        px, py = cx - sx * off, cy - sy * off
        d.line([(px, py), (px + sx * arm_l, py)], fill=col + (245,), width=bw)
        d.line([(px, py), (px, py + sy * arm_l)], fill=col + (245,), width=bw)

    ctx.im.paste(canvas.convert("RGB"), (0, 0))


def _scan_sfx(film, shot, spec) -> List[dict]:
    f0 = _cue_frame(film, spec.get("from"), shot.f0)
    fps = film.fps
    cue = shot.spec.get("id", "scan_bracket")
    return [
        {"frame": f0 + int(fps * 0.08), "sound": "snap", "db": 6.0, "pitch": 1.4, "cue": cue},
        {"frame": f0 + int(fps * 0.20), "sound": "tick", "db": 6.5, "pitch": 1.25, "cue": cue},
        {"frame": f0 + int(fps * 0.45), "sound": "swish", "db": 5.5, "pitch": 1.1, "cue": cue},
        {"frame": f0 + int(fps * 1.15), "sound": "swish", "db": 5.5, "pitch": 0.95, "cue": cue},
    ]


scan_bracket_sweep.phase = "post"
scan_bracket_sweep.sfx_events = _scan_sfx


# ---------------------------------------------------------------------------
# 3. circle_match_iris (Shotcraft: concentric circular iris reveal)
# ---------------------------------------------------------------------------
def circle_match_iris(ctx, f, spec):
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    dur = float(spec.get("dur_s", 0.55))
    age_s = (f - f0) / ctx.fps
    if age_s < 0 or age_s > dur:
        return
    u = _ease_out(age_s / max(0.05, dur))
    w, h = ctx.im.size
    cx, cy = spec.get("center", [0.5, 0.48])
    px, py = cx * w, cy * h
    max_r = math.hypot(w, h) * 0.72
    r = max(4, int(max_r * u))
    col = _hex_rgb(spec.get("color", "#f4c95d"))

    mask = Image.new("L", (w, h), 255)
    ImageDraw.Draw(mask).ellipse((px - r, py - r, px + r, py + r), fill=0)
    dark = Image.new("RGBA", (w, h), (5, 7, 13, 255))
    dark.putalpha(mask)
    comp = Image.alpha_composite(ctx.im.convert("RGBA"), dark)
    rd = ImageDraw.Draw(comp)
    rd.ellipse((px - r, py - r, px + r, py + r), outline=col + (int(235 * (1.0 - u * 0.7)),), width=max(2, int(6 * (w / 1920.0))))
    ctx.im.paste(comp.convert("RGB"), (0, 0))


def _iris_sfx(film, shot, spec) -> List[dict]:
    f0 = _cue_frame(film, spec.get("from"), shot.f0)
    return [{"frame": f0, "sound": "swish", "db": 7.0, "pitch": 1.15, "cue": shot.spec.get("id", "iris")}]


circle_match_iris.phase = "post"
circle_match_iris.sfx_events = _iris_sfx


# ---------------------------------------------------------------------------
# 4. before_after_slider (Shotcraft: 5:1 fast-whip -> overshoot -> slow scrub)
# ---------------------------------------------------------------------------
def before_after_slider(ctx, f, spec):
    """Split comparison card scrubbed by a 5:1 whip-then-slow-scan bar."""
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return
    u = _clamp((f - f0) / max(1, f1 - f0))
    w, h = ctx.im.size
    sc = w / 1920.0

    # 5:1 velocity curve: hold 8% -> fast whip 78% -> settle 72% -> slow scrub 46%
    if u < 0.10:
        pos = 0.08
    elif u < 0.22:
        pos = 0.08 + 0.70 * _ease_out((u - 0.10) / 0.12)
    elif u < 0.34:
        pos = 0.78 - 0.06 * _ease_in_out((u - 0.22) / 0.12)
    elif u < 0.46:
        pos = 0.72
    elif u < 0.80:
        pos = 0.72 - 0.26 * _ease_in_out((u - 0.46) / 0.34)
    else:
        pos = 0.46

    split_x = int(w * pos)

    # BEFORE layer (cool muted illusion — right-aligned / visible before whip!)
    before = Image.new("RGBA", (w, h), (16, 22, 32, 255))
    bd = ImageDraw.Draw(before)
    f_lbl = get_font(max(15, int(28 * sc)), bold=True)
    f_big = get_font(max(24, int(52 * sc)), bold=True)
    f_sub = get_font(max(16, int(30 * sc)), bold=False)
    bd.rounded_rectangle((int(120 * sc), int(160 * sc), w - int(120 * sc), h - int(160 * sc)), radius=int(28 * sc), fill=(24, 32, 46, 255), outline=(102, 218, 250, 120), width=max(2, int(3 * sc)))
    bd.text((int(980 * sc), int(220 * sc)), spec.get("before_label", "表面 · 你听到的"), font=f_lbl, fill=(138, 212, 240, 220))
    qy = int(340 * sc)
    for ln in spec.get("before_text", "“我只是想\n多陪陪你”").split("\n"):
        bd.text((int(980 * sc), qy), ln, font=f_big, fill=(228, 236, 246, 245))
        qy += int(76 * sc)
    bd.text((int(980 * sc), h - int(250 * sc)), spec.get("before_sub", "包装成深情与偏爱"), font=f_sub, fill=(155, 175, 198, 200))

    # AFTER layer (crimson exposed truth — left-aligned so revealed cleanly as bar wipes right!)
    after = Image.new("RGBA", (w, h), (26, 12, 18, 255))
    ad = ImageDraw.Draw(after)
    ad.rounded_rectangle((int(120 * sc), int(160 * sc), w - int(120 * sc), h - int(160 * sc)), radius=int(28 * sc), fill=(42, 16, 24, 255), outline=(255, 92, 102, 220), width=max(2, int(3 * sc)))
    ad.text((int(200 * sc), int(220 * sc)), spec.get("after_label", "真相 · 他在做的"), font=f_lbl, fill=(255, 132, 132, 240))
    qy = int(340 * sc)
    for ln in spec.get("after_text", "悄悄剪断\n你的退路和支援").split("\n"):
        ad.text((int(200 * sc), qy), ln, font=f_big, fill=(255, 228, 224, 255))
        qy += int(76 * sc)
    ad.text((int(200 * sc), h - int(250 * sc)), spec.get("after_sub", "让你只剩下他一个人"), font=f_sub, fill=(255, 172, 168, 225))

    # Composite: AFTER revealed to the right of split_x? No — wipe reveals AFTER from left!
    comp = before.copy()
    if split_x > 0:
        crop = after.crop((0, 0, split_x, h))
        comp.paste(crop, (0, 0))

    # Draw crisp vertical scrub bar + circular handle
    d = ImageDraw.Draw(comp)
    d.line([(split_x, int(130 * sc)), (split_x, h - int(130 * sc))], fill=(255, 240, 220, 250), width=max(3, int(5 * sc)))
    hr = int(28 * sc)
    hy = h // 2
    d.ellipse((split_x - hr, hy - hr, split_x + hr, hy + hr), fill=(244, 201, 93, 255), outline=(20, 14, 10, 240), width=max(2, int(3 * sc)))
    d.line([(split_x - int(10 * sc), hy), (split_x - int(4 * sc), hy - int(7 * sc))], fill=(20, 14, 10, 240), width=max(2, int(3 * sc)))
    d.line([(split_x - int(10 * sc), hy), (split_x - int(4 * sc), hy + int(7 * sc))], fill=(20, 14, 10, 240), width=max(2, int(3 * sc)))
    d.line([(split_x + int(10 * sc), hy), (split_x + int(4 * sc), hy - int(7 * sc))], fill=(20, 14, 10, 240), width=max(2, int(3 * sc)))
    d.line([(split_x + int(10 * sc), hy), (split_x + int(4 * sc), hy + int(7 * sc))], fill=(20, 14, 10, 240), width=max(2, int(3 * sc)))

    ctx.im.paste(comp.convert("RGB"), (0, 0))


def _slider_sfx(film, shot, spec) -> List[dict]:
    f0 = _cue_frame(film, spec.get("from"), shot.f0)
    f1 = _cue_frame(film, spec.get("to"), shot.f1)
    dur = max(1, f1 - f0)
    cue = shot.spec.get("id", "slider")
    return [
        {"frame": f0 + int(dur * 0.11), "sound": "swish", "db": 8.0, "pitch": 1.35, "cue": cue},
        {"frame": f0 + int(dur * 0.22), "sound": "snap", "db": 7.5, "pitch": 1.25, "cue": cue},
        {"frame": f0 + int(dur * 0.46), "sound": "tap", "db": 5.5, "pitch": 0.9, "cue": cue},
    ]


before_after_slider.phase = "post"
before_after_slider.sfx_events = _slider_sfx


# ---------------------------------------------------------------------------
# 5. doc_typewriter (Shotcraft: floating dossier window writes line by line)
# ---------------------------------------------------------------------------
def doc_typewriter(ctx, f, spec):
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return
    u = _clamp((f - f0) / max(1, f1 - f0))
    w, h = ctx.im.size
    sc = w / 1920.0
    col = _hex_rgb(spec.get("accent", "#f4c95d"))

    canvas = Image.new("RGBA", (w, h), (9, 12, 20, 255))
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((w * 0.15, h * 0.08, w * 0.85, h * 0.92), fill=col + (34,))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(24, w // 18)))
    canvas = Image.alpha_composite(canvas, glow)
    d = ImageDraw.Draw(canvas)

    # Floating window
    px0, py0, px1, py1 = int(260 * sc), int(140 * sc), w - int(260 * sc), h - int(140 * sc)
    d.rounded_rectangle((px0, py0, px1, py1), radius=int(24 * sc), fill=(20, 24, 34, 248), outline=(255, 255, 255, 48), width=max(2, int(2.5 * sc)))
    # Top chrome bar
    d.line([(px0 + int(28 * sc), py0 + int(76 * sc)), (px1 - int(28 * sc), py0 + int(76 * sc))], fill=(255, 255, 255, 26), width=1)
    ft = get_font(max(16, int(30 * sc)), bold=True)
    fl = get_font(max(18, int(36 * sc)), bold=False)
    d.text((px0 + int(42 * sc), py0 + int(24 * sc)), spec.get("header", "案卷记录 · 孤立操控步骤"), font=ft, fill=col + (240,))

    lines = spec.get("lines", [
        "第一步：先贬低你的闺蜜和家人，让你开始怀疑他们",
        "第二步：每次你想出门社交，他就突然生病或生气",
        "第三步：把你的圈子清空后，再告诉你“只有我爱你”",
    ])
    n = max(1, len(lines))
    y = py0 + int(128 * sc)
    for i, ln in enumerate(lines):
        st = 0.06 + (i / n) * 0.68
        en = st + (0.68 / n) * 0.88
        lp = _clamp((u - st) / max(0.01, en - st))
        if lp <= 0:
            y += int(128 * sc)
            continue
        shown = ln[: max(1, int(round(len(ln) * lp)))]
        d.text((px0 + int(56 * sc), y), shown, font=fl, fill=(242, 246, 252, 250))
        if 0.0 < lp < 1.0:
            sb = d.textbbox((0, 0), shown, font=fl)
            cx = px0 + int(56 * sc) + (sb[2] - sb[0]) + int(6 * sc)
            d.line([(cx, y + int(4 * sc)), (cx, y + int(44 * sc))], fill=col + (255,), width=max(2, int(4 * sc)))
        elif lp >= 1.0:
            # Highlight accent line once line completes
            d.line([(px0 + int(56 * sc), y + int(54 * sc)), (px0 + int(220 * sc), y + int(54 * sc))], fill=col + (185,), width=max(2, int(3 * sc)))
        y += int(128 * sc)

    ctx.im.paste(canvas.convert("RGB"), (0, 0))


def _typewriter_sfx(film, shot, spec) -> List[dict]:
    f0 = _cue_frame(film, spec.get("from"), shot.f0)
    f1 = _cue_frame(film, spec.get("to"), shot.f1)
    dur = max(1, f1 - f0)
    cue = shot.spec.get("id", "typewriter")
    out = []
    for k in range(6):
        fr = f0 + int(dur * (0.08 + k * 0.11))
        out.append({"frame": fr, "sound": "tick", "db": 5.8 - k * 0.25, "pitch": 1.15 + (k % 2) * 0.12, "cue": cue})
    return out


doc_typewriter.phase = "post"
doc_typewriter.sfx_events = _typewriter_sfx


# ---------------------------------------------------------------------------
# 6. grain_dissolve (Shotcraft: sentence boils into grain -> bold wordmark)
# ---------------------------------------------------------------------------
def grain_dissolve(ctx, f, spec):
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return
    u = _clamp((f - f0) / max(1, f1 - f0))
    w, h = ctx.im.size
    sc = w / 1920.0
    col = _hex_rgb(spec.get("accent", "#f4c95d"))

    canvas = Image.new("RGBA", (w, h), (7, 9, 15, 255))
    d = ImageDraw.Draw(canvas)
    sentence = spec.get("sentence", "他让你以为，世界只剩下他")
    wordmark = spec.get("title", "孤立操控")
    subtitle = spec.get("sub", "真正爱你的人，不会剪断你的退路")

    # Burst (0.12-0.38) -> Crossfade (0.48-0.66) -> Condense lock (0.66-0.90)
    burst = _ease_out((u - 0.12) / 0.24) if u < 0.56 else max(0.0, 1.0 - _ease_out((u - 0.56) / 0.26))
    cross = _ease_in_out((u - 0.44) / 0.20)
    cx, cy = w // 2, h // 2

    txt_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    td = ImageDraw.Draw(txt_layer)
    if cross < 0.99:
        fs = get_font(max(22, int(48 * sc)), bold=True)
        sb = td.textbbox((0, 0), sentence, font=fs)
        td.text((cx - (sb[2] - sb[0]) // 2, cy - int(32 * sc)), sentence, font=fs, fill=(238, 240, 246, int(255 * (1.0 - cross))))
    if cross > 0.01:
        ft = get_font(max(36, int(104 * sc)), bold=True)
        tb = td.textbbox((0, 0), wordmark, font=ft)
        td.text((cx - (tb[2] - tb[0]) // 2, cy - int(72 * sc)), wordmark, font=ft, fill=(252, 246, 232, int(255 * cross)))
        if u > 0.72 and subtitle:
            fsub = get_font(max(16, int(30 * sc)), bold=False)
            ub = td.textbbox((0, 0), subtitle, font=fsub)
            sa = int(235 * _ease_out((u - 0.72) / 0.16))
            td.text((cx - (ub[2] - ub[0]) // 2, cy + int(56 * sc)), subtitle, font=fsub, fill=col + (sa,))

    # Boiling deterministic grain displacement during burst peak
    if burst > 0.04:
        arr = np.asarray(txt_layer, dtype=np.uint8)
        rng = np.random.default_rng(int(u * 48) + 77)
        jitter = rng.integers(-int(2 + 26 * burst * sc), int(3 + 26 * burst * sc), size=h, dtype=np.int32)
        out_arr = np.empty_like(arr)
        for ry in range(h):
            out_arr[ry] = np.roll(arr[ry], int(jitter[ry]), axis=0)
        txt_layer = Image.fromarray(out_arr, mode="RGBA")
        # Subtle selection box while boiling
        if u < 0.62:
            bw, bh = int(960 * sc), int(150 * sc)
            d.rectangle((cx - bw // 2, cy - bh // 2, cx + bw // 2, cy + bh // 2), outline=col + (int(165 * burst),), width=max(1, int(2.5 * sc)))

    # Subtle bloom around wordmark
    bloom = txt_layer.filter(ImageFilter.GaussianBlur(radius=max(4, int((10 + 18 * burst) * sc))))
    canvas = Image.alpha_composite(canvas, bloom)
    canvas = Image.alpha_composite(canvas, txt_layer)
    ctx.im.paste(canvas.convert("RGB"), (0, 0))


def _grain_sfx(film, shot, spec) -> List[dict]:
    f0 = _cue_frame(film, spec.get("from"), shot.f0)
    f1 = _cue_frame(film, spec.get("to"), shot.f1)
    dur = max(1, f1 - f0)
    cue = shot.spec.get("id", "grain_dissolve")
    return [
        {"frame": f0 + int(dur * 0.16), "sound": "swish", "db": 7.0, "pitch": 1.25, "cue": cue},
        {"frame": f0 + int(dur * 0.62), "sound": "thud", "db": 9.0, "pitch": 0.78, "cue": cue},
        {"frame": f0 + int(dur * 0.62), "sound": "snap", "db": 7.5, "pitch": 1.2, "cue": cue},
    ]


grain_dissolve.phase = "post"
grain_dissolve.sfx_events = _grain_sfx
