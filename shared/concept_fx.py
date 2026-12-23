"""Reusable high-concept psychological visual-metaphor FX for Beat Story.

Includes BOTH dynamic cinema camera tension (slow push-in, impact zoom punch,
micro shake, flash pulse) AND beat-locked ``sfx_events(film, shot, spec)`` so
every crack, slam, and blade split hits visually and sonically in lockstep.

FX:
  - ``rose_dagger``: gilded "compliment" shell cracks open on beat to expose the
    crimson "dagger" insult hidden inside (blade draw + snap + punch zoom).
  - ``seesaw_power``: animated balance seesaw where escalating "joke" weights
    slam onto the victim's side with rising-weight impact shakes & thuds.
  - ``mirror_crack``: obsidian glass mirror fractures sharply along radial fault
    lines on beat with white impact flash, shatter snap echoes, and zoom punch.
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


def _hex(c: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    s = c.lstrip("#")
    if len(s) == 6:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), alpha
    return 244, 201, 93, alpha


def _dark_radial_bg(w: int, h: int, tint: str, glow: str, strength: int = 44) -> Image.Image:
    base = Image.new("RGBA", (w, h), _hex(tint, 255))
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    d.ellipse((w * 0.18, h * 0.05, w * 0.82, h * 0.95), fill=_hex(glow, strength))
    ov = ov.filter(ImageFilter.GaussianBlur(radius=max(24, w // 18)))
    return Image.alpha_composite(base, ov)


def _apply_camera_tension(
    canvas: Image.Image,
    zoom: float = 1.0,
    shake_x: float = 0.0,
    shake_y: float = 0.0,
    flash_alpha: int = 0,
    flash_color: Tuple[int, int, int] = (255, 240, 232),
) -> Image.Image:
    """Apply smooth zoom push/punch, impact shake, and brief flash pulse."""
    w, h = canvas.size
    z = max(1.0, float(zoom))
    if z > 1.001 or abs(shake_x) > 0.5 or abs(shake_y) > 0.5:
        zw, zh = max(w, int(round(w * z))), max(h, int(round(h * z)))
        scaled = canvas.resize((zw, zh), Image.Resampling.BILINEAR)
        max_ox = max(0, zw - w)
        max_oy = max(0, zh - h)
        ox = int(max(0, min(max_ox, (zw - w) * 0.5 + shake_x)))
        oy = int(max(0, min(max_oy, (zh - h) * 0.5 + shake_y)))
        canvas = scaled.crop((ox, oy, ox + w, oy + h))
    if flash_alpha > 1:
        fl = Image.new("RGBA", (w, h), flash_color + (min(220, int(flash_alpha)),))
        canvas = Image.alpha_composite(canvas, fl)
    return canvas


def _cue_frame(film, shot, ref, default: int) -> int:
    if ref is None:
        return default
    try:
        return film.frame_of(ref)
    except Exception:
        return default


def rose_dagger(ctx, f, spec):
    """FX (phase='post'): gilded compliment shell splits to reveal crimson dagger."""
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return

    w, h = ctx.im.size
    sc = w / 1920.0
    hit_f = ctx.t(spec["hit"]) if "hit" in spec else f0 + int((f1 - f0) * 0.42)
    split_p = _ease_out((f - hit_f) / max(1, int(ctx.fps * 0.30))) if f >= hit_f else 0.0
    intro_p = _ease_out((f - f0) / max(1, int(ctx.fps * 0.22)))
    age_s = (f - hit_f) / ctx.fps if f >= hit_f else -1.0

    glow_hex = "#ff4f5e" if split_p > 0.15 else "#f4c95d"
    canvas = _dark_radial_bg(w, h, "#090b12", glow_hex, int(36 + 44 * split_p))
    d = ImageDraw.Draw(canvas)

    cx, cy = w // 2, h // 2
    tag = spec.get("tag", "包装好的“玩笑”")
    ftag = get_font(max(14, int(28 * sc)), bold=True)
    tb = d.textbbox((0, 0), tag, font=ftag)
    d.text((cx - (tb[2] - tb[0]) // 2, int(150 * sc)), tag, font=ftag, fill=_hex("#f4c95d", int(225 * intro_p)))

    if split_p > 0.02:
        blade_len = int(420 * sc * split_p)
        b_pts = [
            (cx, cy - int(250 * sc) + int((1.0 - split_p) * 60 * sc)),
            (cx + int(34 * sc), cy - int(110 * sc)),
            (cx + int(12 * sc), cy - int(110 * sc) + blade_len),
            (cx, cy - int(110 * sc) + blade_len + int(68 * sc)),
            (cx - int(12 * sc), cy - int(110 * sc) + blade_len),
            (cx - int(34 * sc), cy - int(110 * sc)),
        ]
        bglow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(bglow).polygon(b_pts, fill=(255, 72, 86, int(165 * split_p)))
        bglow = bglow.filter(ImageFilter.GaussianBlur(radius=max(8, int(18 * sc))))
        canvas = Image.alpha_composite(canvas, bglow)
        d = ImageDraw.Draw(canvas)
        d.polygon(b_pts, fill=(255, 92, 102, int(238 * split_p)), outline=(255, 228, 228, int(250 * split_p)), width=max(1, int(2 * sc)))

        inner = spec.get("inner", "但其实是在拆你的自信")
        fi = get_font(max(22, int(48 * sc)), bold=True)
        ib = d.textbbox((0, 0), inner, font=fi)
        iw = ib[2] - ib[0]
        iy = cy - int(28 * sc)
        d.rounded_rectangle(
            (cx - iw // 2 - int(38 * sc), iy - int(22 * sc), cx + iw // 2 + int(38 * sc), iy + int(76 * sc)),
            radius=int(20 * sc), fill=(26, 10, 16, int(246 * split_p)), outline=(255, 92, 104, int(248 * split_p)), width=max(2, int(3.5 * sc)),
        )
        d.text((cx - iw // 2, iy), inner, font=fi, fill=(255, 224, 224, int(255 * split_p)))

    outer = spec.get("outer", "“我只是开个玩笑”")
    fo = get_font(max(24, int(52 * sc)), bold=True)
    ob = d.textbbox((0, 0), outer, font=fo)
    ow = ob[2] - ob[0] + int(110 * sc)
    oh = int(124 * sc)
    shift_y = int(split_p * 172 * sc)
    shell_a = int(245 * intro_p * (1.0 - 0.30 * split_p))

    if split_p < 0.08:
        d.rounded_rectangle((cx - ow // 2, cy - oh // 2, cx + ow // 2, cy + oh // 2), radius=int(20 * sc), fill=(26, 22, 16, shell_a), outline=_hex("#f4c95d", shell_a), width=max(2, int(3 * sc)))
        d.text((cx - (ob[2] - ob[0]) // 2, cy - int(32 * sc)), outer, font=fo, fill=(252, 236, 192, int(255 * intro_p)))
    else:
        d.rounded_rectangle((cx - ow // 2, cy - oh // 2 - shift_y, cx + ow // 2, cy + int(4 * sc) - shift_y), radius=int(20 * sc), fill=(26, 22, 16, shell_a), outline=_hex("#f4c95d", shell_a), width=max(2, int(3 * sc)))
        d.rounded_rectangle((cx - ow // 2, cy - int(4 * sc) + shift_y, cx + ow // 2, cy + oh // 2 + shift_y), radius=int(20 * sc), fill=(22, 18, 14, shell_a), outline=_hex("#f4c95d", shell_a), width=max(2, int(3 * sc)))
        fs = get_font(max(16, int(32 * sc)), bold=True)
        sb = d.textbbox((0, 0), outer, font=fs)
        d.text((cx - (sb[2] - sb[0]) // 2, cy - oh // 2 - shift_y + int(18 * sc)), outer, font=fs, fill=_hex("#f4c95d", 220))
        note = "看似夸奖，实则暗箭"
        nb = d.textbbox((0, 0), note, font=fs)
        d.text((cx - (nb[2] - nb[0]) // 2, cy + shift_y + int(18 * sc)), note, font=fs, fill=(224, 200, 164, 215))

    # Dynamic camera tension: slow build-up -> sharp impact zoom punch + shake + crimson flash
    if age_s < 0:
        pre_u = _clamp((f - f0) / max(1, hit_f - f0))
        zoom = 1.0 + 0.06 * pre_u
        sx = sy = 0.0
        fl = 0
    else:
        decay = math.exp(-age_s * 9.0)
        zoom = 1.08 + 0.14 * decay + 0.03 * _clamp((f - hit_f) / max(1, f1 - hit_f))
        sx = math.sin(f * 2.4) * 18.0 * sc * decay
        sy = math.cos(f * 1.9) * 12.0 * sc * decay
        fl = int(120 * math.exp(-age_s * 14.0))

    canvas = _apply_camera_tension(canvas, zoom=zoom, shake_x=sx, shake_y=sy, flash_alpha=fl, flash_color=(255, 190, 190))
    ctx.im.paste(canvas.convert("RGB"), (0, 0))


def _rose_dagger_sfx(film, shot, spec) -> List[dict]:
    f0 = _cue_frame(film, shot, spec.get("from"), shot.f0)
    hit_f = _cue_frame(film, shot, spec.get("hit"), f0 + int(film.fps * 0.6))
    cue = shot.spec.get("id", "rose_dagger")
    return [
        {"frame": max(shot.f0, f0 + 2), "sound": "swish", "db": 5.5, "pitch": 0.9, "cue": cue},
        {"frame": hit_f, "sound": "snap", "db": 9.0, "pitch": 1.35, "cue": cue},
        {"frame": hit_f, "sound": "thud", "db": 8.5, "pitch": 0.85, "cue": cue},
        {"frame": hit_f + 2, "sound": "swish", "db": 8.0, "pitch": 1.45, "cue": cue},
    ]


rose_dagger.phase = "post"
rose_dagger.sfx_events = _rose_dagger_sfx


def seesaw_power(ctx, f, spec):
    """FX (phase='post'): animated balance seesaw with escalating impact shakes."""
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return

    w, h = ctx.im.size
    sc = w / 1920.0
    canvas = _dark_radial_bg(w, h, "#0a0e18", "#ef5a4f", 40)
    d = ImageDraw.Draw(canvas)

    cx, cy = w // 2, int(h * 0.60)
    title = spec.get("title", "贬低你，是为了抬高他自己")
    ft = get_font(max(20, int(44 * sc)), bold=True)
    tb = d.textbbox((0, 0), title, font=ft)
    d.text((cx - (tb[2] - tb[0]) // 2, int(112 * sc)), title, font=ft, fill=(244, 246, 252, 248))

    drops = spec.get("drops", [])
    tilt_deg = 0.0
    active_texts = []
    shake_x = shake_y = 0.0
    zoom_punch = 0.0
    flash_a = 0

    for idx, dr in enumerate(drops):
        df = ctx.t(dr["at"])
        if f >= df:
            p = _ease_out((f - df) / max(1, int(ctx.fps * 0.24)))
            tilt_deg += 8.6 * p
            active_texts.append((dr.get("text", ""), idx, p))
            age_s = (f - df) / ctx.fps
            dec = math.exp(-age_s * 11.0)
            amp = (9.0 + idx * 4.0) * sc * dec
            shake_x += math.sin(f * 2.7 + idx) * amp
            shake_y += math.cos(f * 2.2 + idx) * amp * 1.1
            zoom_punch += 0.038 * dec
            flash_a = max(flash_a, int((48 + idx * 18) * math.exp(-age_s * 16.0)))

    tilt_rad = math.radians(-tilt_deg)
    arm = 430 * sc
    lx = cx - math.cos(tilt_rad) * arm
    ly = cy + math.sin(-tilt_rad) * arm
    rx = cx + math.cos(tilt_rad) * arm
    ry = cy - math.sin(-tilt_rad) * arm

    d.polygon([(cx, cy), (cx - 58 * sc, cy + 128 * sc), (cx + 58 * sc, cy + 128 * sc)], fill=(26, 32, 46, 255), outline=_hex("#f4c95d", 205), width=max(2, int(3 * sc)))
    d.line([(cx - 320 * sc, cy + 128 * sc), (cx + 320 * sc, cy + 128 * sc)], fill=(255, 255, 255, 55), width=max(2, int(3 * sc)))
    d.line([(lx, ly), (rx, ry)], fill=(235, 224, 200, 242), width=max(6, int(14 * sc)))
    d.ellipse((cx - 16 * sc, cy - 16 * sc, cx + 16 * sc, cy + 16 * sc), fill=_hex("#f4c95d", 255))

    fl = get_font(max(16, int(30 * sc)), bold=True)
    left_lbl = spec.get("left_label", "你的底气")
    d.rounded_rectangle((lx - 135 * sc, ly - 88 * sc, lx + 135 * sc, ly - 16 * sc), radius=int(14 * sc), fill=(20, 32, 52, 245), outline=_hex("#66dafa", 225), width=max(2, int(3 * sc)))
    lb = d.textbbox((0, 0), left_lbl, font=fl)
    d.text((lx - (lb[2] - lb[0]) // 2, ly - 72 * sc), left_lbl, font=fl, fill=_hex("#66dafa", 250))

    right_lbl = spec.get("right_label", "他的优越感")
    d.rounded_rectangle((rx - 145 * sc, ry - 88 * sc, rx + 145 * sc, ry - 16 * sc), radius=int(14 * sc), fill=(46, 18, 22, 245), outline=_hex("#ff6b57", 235), width=max(2, int(3 * sc)))
    rb = d.textbbox((0, 0), right_lbl, font=fl)
    d.text((rx - (rb[2] - rb[0]) // 2, ry - 72 * sc), right_lbl, font=fl, fill=_hex("#ff8c7a", 255))

    fw = get_font(max(14, int(26 * sc)), bold=True)
    for txt, idx, p in active_texts:
        wy = ly - 156 * sc - idx * 66 * sc - (1.0 - p) * 145 * sc
        wb = d.textbbox((0, 0), txt, font=fw)
        bw = (wb[2] - wb[0]) + int(48 * sc)
        d.rounded_rectangle((lx - bw // 2, wy, lx + bw // 2, wy + 52 * sc), radius=int(10 * sc), fill=(116, 28, 36, int(242 * p)), outline=(255, 118, 108, int(248 * p)), width=max(2, int(2.5 * sc)))
        d.text((lx - (wb[2] - wb[0]) // 2, wy + 10 * sc), txt, font=fw, fill=(255, 232, 228, int(255 * p)))

    base_push = 0.08 * _clamp((f - f0) / max(1, f1 - f0))
    canvas = _apply_camera_tension(canvas, zoom=1.0 + base_push + zoom_punch, shake_x=shake_x, shake_y=shake_y, flash_alpha=flash_a, flash_color=(255, 165, 155))
    ctx.im.paste(canvas.convert("RGB"), (0, 0))


def _seesaw_sfx(film, shot, spec) -> List[dict]:
    out = []
    cue = shot.spec.get("id", "seesaw_power")
    for idx, dr in enumerate(spec.get("drops", [])):
        df = _cue_frame(film, shot, dr.get("at"), shot.f0 + idx * int(film.fps * 0.5))
        db = 6.5 + idx * 1.2
        pitch = max(0.70, 1.05 - idx * 0.14)
        out.append({"frame": df, "sound": "thud", "db": db, "pan": -0.28, "pitch": pitch, "cue": cue})
        out.append({"frame": df, "sound": "tap", "db": db, "pan": -0.22, "pitch": 0.95 - idx * 0.08, "cue": cue})
    return out


seesaw_power.phase = "post"
seesaw_power.sfx_events = _seesaw_sfx


def mirror_crack(ctx, f, spec):
    """FX (phase='post'): obsidian mirror fractures sharply with white flash & zoom punch."""
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return

    w, h = ctx.im.size
    sc = w / 1920.0
    hit_f = ctx.t(spec["hit"]) if "hit" in spec else f0 + int((f1 - f0) * 0.35)
    crack_p = _ease_out((f - hit_f) / max(1, int(ctx.fps * 0.24))) if f >= hit_f else 0.0
    age_s = (f - hit_f) / ctx.fps if f >= hit_f else -1.0
    col = spec.get("color", "#ff6b57")

    canvas = _dark_radial_bg(w, h, "#0a0d16", col if crack_p > 0.1 else "#66dafa", int(32 + 40 * crack_p))
    d = ImageDraw.Draw(canvas)
    cx, cy = w // 2, h // 2

    mw, mh = int(680 * sc), int(840 * sc)
    mx0, my0, mx1, my1 = cx - mw // 2, cy - mh // 2, cx + mw // 2, cy + mh // 2
    d.rounded_rectangle((mx0, my0, mx1, my1), radius=int(32 * sc), fill=(18, 24, 38, 245), outline=(180, 204, 232, 165), width=max(3, int(5 * sc)))
    # Proper RGBA translucent glass reflection sheen
    sheen = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(sheen).polygon([(mx0 + int(40 * sc), my0), (mx0 + int(220 * sc), my0), (mx0 + int(60 * sc), my1), (mx0, my1)], fill=(255, 255, 255, 16))
    canvas = Image.alpha_composite(canvas, sheen)
    d = ImageDraw.Draw(canvas)

    text = spec.get("text", "“是不是我真的不够好？”")
    ft = get_font(max(22, int(46 * sc)), bold=True)
    tb = d.textbbox((0, 0), text, font=ft)
    d.text((cx - (tb[2] - tb[0]) // 2, cy - int(36 * sc)), text, font=ft, fill=(244, 248, 254, 252))

    if crack_p > 0.02:
        cracks = [
            [(0, 0), (95, -72), (185, -195), (275, -340)],
            [(0, 0), (-110, -54), (-220, -165), (-320, -290)],
            [(0, 0), (130, 68), (255, 175), (340, 310)],
            [(0, 0), (-105, 88), (-195, 230), (-290, 390)],
            [(0, 0), (22, -138), (-28, -260), (45, -395)],
            [(0, 0), (-14, 145), (42, 285), (-18, 410)],
            [(95, -72), (245, -45), (335, -110)],
            [(-110, -54), (-270, -18), (-335, 65)],
        ]
        gl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(gl)
        for path in cracks:
            pts = [(cx + px * sc * crack_p, cy + py * sc * crack_p) for px, py in path]
            gd.line(pts, fill=_hex(col, int(200 * crack_p)), width=max(3, int(6 * sc)))
        gl = gl.filter(ImageFilter.GaussianBlur(radius=max(3, int(6 * sc))))
        canvas = Image.alpha_composite(canvas, gl)
        d = ImageDraw.Draw(canvas)
        for path in cracks:
            pts = [(cx + px * sc * crack_p, cy + py * sc * crack_p) for px, py in path]
            d.line(pts, fill=(255, 244, 240, int(250 * crack_p)), width=max(2, int(2.6 * sc)))

        sub = spec.get("sub", "一句“玩笑”，就悄悄拆掉了你的自信")
        fs = get_font(max(16, int(30 * sc)), bold=True)
        sb = d.textbbox((0, 0), sub, font=fs)
        d.text((cx - (sb[2] - sb[0]) // 2, cy + int(98 * sc)), sub, font=fs, fill=_hex(col, int(252 * crack_p)))

    if age_s < 0:
        pre_u = _clamp((f - f0) / max(1, hit_f - f0))
        zoom = 1.0 + 0.08 * pre_u
        sx = sy = 0.0
        fl = 0
    else:
        decay = math.exp(-age_s * 8.5)
        zoom = 1.08 + 0.14 * decay + 0.03 * _clamp((f - hit_f) / max(1, f1 - hit_f))
        sx = math.sin(f * 2.9) * 22.0 * sc * decay
        sy = math.cos(f * 2.3) * 16.0 * sc * decay
        fl = int(145 * math.exp(-age_s * 15.0))

    canvas = _apply_camera_tension(canvas, zoom=zoom, shake_x=sx, shake_y=sy, flash_alpha=fl, flash_color=(255, 246, 242))
    ctx.im.paste(canvas.convert("RGB"), (0, 0))


def _mirror_crack_sfx(film, shot, spec) -> List[dict]:
    f0 = _cue_frame(film, shot, spec.get("from"), shot.f0)
    hit_f = _cue_frame(film, shot, spec.get("hit"), f0 + int(film.fps * 0.6))
    cue = shot.spec.get("id", "mirror_crack")
    return [
        {"frame": hit_f, "sound": "snap", "db": 9.0, "pitch": 1.6, "cue": cue},
        {"frame": hit_f + 2, "sound": "snap", "db": 7.5, "pitch": 1.25, "cue": cue},
        {"frame": hit_f, "sound": "thud", "db": 8.5, "pitch": 0.78, "cue": cue},
    ]


mirror_crack.phase = "post"
mirror_crack.sfx_events = _mirror_crack_sfx
