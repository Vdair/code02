"""High-concept visual metaphor FX for Hoovering & emotional reset stories.

Reusable across episodes, auto-registered via ``shared/flow.py``, with
dict-format ``sfx_events`` and built-in camera tension:
  - ``vortex_pull``: glowing "escaped" orb is dragged backward toward a
    spinning abyss vortex as bait phrases light up around it.
  - ``calendar_loop``: rising "days of no-contact" counter in calm teal that
    violently shatters and resets to ``00`` on the beat.
"""
from __future__ import annotations

import math
from typing import List, Tuple

from PIL import Image, ImageDraw, ImageFilter

from .fonts import get_font


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _ease_out(t: float) -> float:
    t = _clamp(t)
    return 1.0 - (1.0 - t) ** 3


def _ease_in(t: float) -> float:
    t = _clamp(t)
    return t * t * t


def _hex(c: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    s = c.lstrip("#")
    if len(s) == 6:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), alpha
    return 168, 128, 255, alpha


def _cue_frame(film, ref, default: int) -> int:
    if ref is None:
        return default
    try:
        return film.frame_of(ref)
    except Exception:
        return default


# ---------------------------------------------------------------------------
# 1. vortex_pull (Hoovering vortex drags your light back into the pit)
# ---------------------------------------------------------------------------
def vortex_pull(ctx, f, spec):
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return
    u = _clamp((f - f0) / max(1, f1 - f0))
    t = (f - f0) / max(1, ctx.fps)
    w, h = ctx.im.size
    sc = w / 1920.0
    cx, cy = w // 2, int(h * 0.62)

    canvas = Image.new("RGBA", (w, h), (7, 9, 16, 255))
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    # Swirling abyss aura
    col = spec.get("color", "#b07cff")
    danger = spec.get("danger", "#ff5e6c")
    gd.ellipse((cx - 460 * sc, cy - 220 * sc, cx + 460 * sc, cy + 240 * sc), fill=_hex(danger if u > 0.52 else col, int(44 + 42 * u)))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(20, int(42 * sc))))
    canvas = Image.alpha_composite(canvas, glow)
    d = ImageDraw.Draw(canvas)

    # Top hook prompt
    prompt = spec.get("prompt", "你以为他回头，是终于懂了珍惜？")
    if prompt:
        fp = get_font(max(20, int(44 * sc)), bold=True)
        pb = d.textbbox((0, 0), prompt, font=fp)
        pa = int(245 * _ease_out(u / 0.16))
        d.text((cx - (pb[2] - pb[0]) // 2, int(108 * sc)), prompt, font=fp, fill=(246, 242, 236, pa))

    # Concentric spinning suction rings
    for i in range(6):
        phase = (i / 6.0 + t * 0.55) % 1.0
        rx = (52 + 430 * phase) * sc
        ry = (22 + 150 * phase) * sc
        ra = int(195 * (1.0 - phase) * (0.65 + 0.35 * u))
        ring_col = danger if i % 2 == 0 and u > 0.4 else col
        d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=_hex(ring_col, ra), width=max(2, int(3.5 * sc)))

    # Suction streak lines pulling inward
    for k in range(18):
        ang = k * (2 * math.pi / 18) + t * (1.2 + u * 1.4)
        r_out = (480 - (t * 210 + k * 27) % 360) * sc
        r_in = max(20 * sc, r_out - 95 * sc)
        x0, y0 = cx + math.cos(ang) * r_out, cy + math.sin(ang) * r_out * 0.42
        x1, y1 = cx + math.cos(ang) * r_in, cy + math.sin(ang) * r_in * 0.42
        d.line([(x0, y0), (x1, y1)], fill=_hex(col, 115), width=max(1, int(2.2 * sc)))

    # Bait phrases hovering around the vortex edge
    baits = spec.get("baits", ["“我想你了”", "“我知道错了”", "“没有你不行”"])
    fb = get_font(max(14, int(26 * sc)), bold=True)
    for idx, btxt in enumerate(baits):
        bu = 0.16 + idx * 0.22
        if u < bu:
            continue
        bp = _ease_out((u - bu) / 0.14)
        ang = (-2.35 + idx * 0.78)
        bx = cx + math.cos(ang) * (410 * sc * (1.0 - 0.18 * (u - bu)))
        by = cy - 190 * sc + abs(idx - 1) * 58 * sc + (1.0 - bp) * 24 * sc
        bb = d.textbbox((0, 0), btxt, font=fb)
        bw = (bb[2] - bb[0]) + int(34 * sc)
        d.rounded_rectangle((bx - bw // 2, by, bx + bw // 2, by + int(48 * sc)), radius=int(14 * sc), fill=(36, 16, 28, int(230 * bp)), outline=_hex(danger, int(225 * bp)), width=max(2, int(2.2 * sc)))
        d.text((bx - (bb[2] - bb[0]) // 2, by + int(9 * sc)), btxt, font=fb, fill=(255, 224, 226, int(250 * bp)))

    # Glowing "escaped self" orb pulled relentlessly downward into vortex core
    pull = _ease_in(_clamp((u - 0.18) / 0.78))
    orb_y = int(265 * sc + (cy - 265 * sc) * pull)
    orb_r = int((34 - 16 * pull) * sc)
    orb_glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(orb_glow).ellipse((cx - orb_r * 3, orb_y - orb_r * 3, cx + orb_r * 3, orb_y + orb_r * 3), fill=(102, 218, 250, 120))
    orb_glow = orb_glow.filter(ImageFilter.GaussianBlur(radius=max(8, int(14 * sc))))
    canvas = Image.alpha_composite(canvas, orb_glow)
    d = ImageDraw.Draw(canvas)
    # Dashed tether line dragging orb down
    d.line([(cx, orb_y + orb_r), (cx, cy)], fill=_hex(danger, int(130 + 110 * pull)), width=max(2, int(3.2 * sc)))
    d.ellipse((cx - orb_r, orb_y - orb_r, cx + orb_r, orb_y + orb_r), fill=(215, 248, 255, 255), outline=(102, 218, 250, 255), width=max(2, int(3 * sc)))

    ctx.im.paste(canvas.convert("RGB"), (0, 0))


def _vortex_sfx(film, shot, spec) -> List[dict]:
    f0 = _cue_frame(film, spec.get("from"), shot.f0)
    f1 = _cue_frame(film, spec.get("to"), shot.f1)
    dur = max(1, f1 - f0)
    cue = shot.spec.get("id", "vortex_pull")
    return [
        {"frame": f0, "sound": "swish", "db": 7.5, "pitch": 0.65, "cue": cue},
        {"frame": f0 + int(dur * 0.25), "sound": "snap", "db": 6.5, "pitch": 1.15, "cue": cue},
        {"frame": f0 + int(dur * 0.50), "sound": "snap", "db": 7.5, "pitch": 1.0, "cue": cue},
        {"frame": f0 + int(dur * 0.78), "sound": "thud", "db": 9.0, "pitch": 0.72, "cue": cue},
    ]


vortex_pull.phase = "post"
vortex_pull.sfx_events = _vortex_sfx


# ---------------------------------------------------------------------------
# 2. calendar_loop ("Days of Healing" counter climbs... then shatters to 00)
# ---------------------------------------------------------------------------
def calendar_loop(ctx, f, spec):
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return
    u = _clamp((f - f0) / max(1, f1 - f0))
    hit_f = ctx.t(spec["hit"]) if "hit" in spec else f0 + int((f1 - f0) * 0.62)
    reset = f >= hit_f
    age_s = (f - hit_f) / ctx.fps if reset else -1.0

    w, h = ctx.im.size
    sc = w / 1920.0
    cx, cy = w // 2, h // 2
    max_days = int(spec.get("days", 62))

    # Color flips instantly from calm healing teal to shattered crimson!
    if not reset:
        accent = (47, 211, 176)
        bg = (8, 16, 20, 255)
        climb_u = _clamp((f - f0) / max(1, hit_f - f0))
        num_txt = f"{max(1, int(round(1 + (max_days - 1) * _ease_out(climb_u)))):02d}"
        top_lbl = spec.get("before_label", "你以为已经走出来了 · 断联第")
        bot_lbl = spec.get("before_sub", "天 · 终于开始睡得安稳")
    else:
        accent = (255, 86, 98)
        bg = (22, 9, 14, 255)
        num_txt = "00"
        top_lbl = spec.get("after_label", "他忽然发来一句“睡了吗” · 瞬间清零")
        bot_lbl = spec.get("after_sub", "62 天的克制，一秒被拽回原点")

    canvas = Image.new("RGBA", (w, h), bg)
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((cx - 380 * sc, cy - 260 * sc, cx + 380 * sc, cy + 260 * sc), fill=accent + (48 if not reset else 72,))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(20, int(44 * sc))))
    canvas = Image.alpha_composite(canvas, glow)
    d = ImageDraw.Draw(canvas)

    # Top label
    fl = get_font(max(18, int(34 * sc)), bold=True)
    lb = d.textbbox((0, 0), top_lbl, font=fl)
    d.text((cx - (lb[2] - lb[0]) // 2, int(190 * sc)), top_lbl, font=fl, fill=accent + (240,))

    # Big dramatic counter numeral
    fn = get_font(max(72, int(230 * sc)), bold=True)
    nb = d.textbbox((0, 0), num_txt, font=fn)
    nw, nh = nb[2] - nb[0], nb[3] - nb[1]
    jx = int(math.sin(f * 3.1) * 20 * sc * math.exp(-age_s * 10.0)) if reset else 0
    jy = int(math.cos(f * 2.5) * 14 * sc * math.exp(-age_s * 10.0)) if reset else 0
    # Card frame around numeral
    fw, fh = int(420 * sc), int(320 * sc)
    d.rounded_rectangle((cx - fw // 2 + jx, cy - fh // 2 + jy, cx + fw // 2 + jx, cy + fh // 2 + jy), radius=int(28 * sc), fill=(14, 18, 26, 240), outline=accent + (225,), width=max(3, int(4 * sc)))
    d.text((cx - nw // 2 + jx, cy - nh // 2 - int(22 * sc) + jy), num_txt, font=fn, fill=(252, 248, 244, 255))

    # Fracture diagonal lines on reset
    if reset:
        cr = _ease_out(age_s / 0.20)
        d.line([(cx - fw // 2, cy - fh // 2 + int(40 * sc)), (cx + fw // 2 * cr - fw // 2 * (1 - cr), cy + fh // 2 - int(30 * sc))], fill=(255, 210, 210, 235), width=max(2, int(4 * sc)))
        fl_a = int(155 * math.exp(-age_s * 14.0))
        if fl_a > 2:
            canvas = Image.alpha_composite(canvas, Image.new("RGBA", (w, h), (255, 230, 225, fl_a)))
            d = ImageDraw.Draw(canvas)

    # Bottom caption
    fb = get_font(max(16, int(30 * sc)), bold=True)
    bb = d.textbbox((0, 0), bot_lbl, font=fb)
    d.text((cx - (bb[2] - bb[0]) // 2, cy + fh // 2 + int(56 * sc)), bot_lbl, font=fb, fill=(238, 240, 246, 235))

    ctx.im.paste(canvas.convert("RGB"), (0, 0))


def _calendar_sfx(film, shot, spec) -> List[dict]:
    f0 = _cue_frame(film, spec.get("from"), shot.f0)
    hit_f = _cue_frame(film, spec.get("hit"), f0 + int((shot.f1 - f0) * 0.62))
    cue = shot.spec.get("id", "calendar_loop")
    out = []
    # Rising rhythmic ticks as healing days accumulate
    span = max(1, hit_f - f0)
    for k in range(5):
        out.append({"frame": f0 + int(span * (0.12 + k * 0.17)), "sound": "tick", "db": 5.5, "pitch": 1.0 + k * 0.1, "cue": cue})
    # Violent reset impact
    out.append({"frame": hit_f, "sound": "snap", "db": 9.5, "pitch": 1.55, "cue": cue})
    out.append({"frame": hit_f, "sound": "thud", "db": 9.5, "pitch": 0.72, "cue": cue})
    return out


calendar_loop.phase = "post"
calendar_loop.sfx_events = _calendar_sfx
