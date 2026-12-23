"""Reusable cinema camera-movement FX library for Beat Story.

Auto-registered via ``shared/flow.py`` so any episode can drop cinematic camera
tension directly into ``film.json`` shots with zero boilerplate:
  - ``punch_zoom``: beat-locked snap zoom-in + elastic settle + optional flash
  - ``hit_shake``: directional damped impact shake
  - ``whip_pan``: energetic horizontal whip-blur snap on shot entry
  - ``dutch_tilt``: subtle psychological horizon tilt for tension / unease
  - ``handheld``: organic subtle breathing drift so still frames stay alive
"""
from __future__ import annotations

import math
from typing import Tuple

from PIL import Image, ImageFilter


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _hex(c: str) -> Tuple[int, int, int]:
    s = c.lstrip("#")
    if len(s) == 6:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    return 255, 240, 232


def punch_zoom(ctx, f, spec):
    """Beat-locked zoom punch (phase='post').

    Spec keys:
      at: cue/frame when the punch fires (default shot start)
      amount: peak extra zoom ratio (default 0.16 = +16%)
      decay: exponential settle speed (default 7.5)
      center: normalized [cx, cy] focal point (default [0.5, 0.48])
      flash: flash opacity 0..200 (default 0)
      flash_color: hex color (default "#fff4ee")
    """
    hit_f = ctx.t(spec["at"]) if "at" in spec else ctx.f0
    if f < hit_f:
        return
    age_s = (f - hit_f) / ctx.fps
    if age_s > 1.2:
        return
    w, h = ctx.im.size
    decay = float(spec.get("decay", 7.5))
    amt = float(spec.get("amount", 0.16)) * math.exp(-age_s * decay)
    if amt < 0.002:
        return
    z = 1.0 + amt
    cx, cy = spec.get("center", [0.5, 0.48])
    zw, zh = max(w, int(round(w * z))), max(h, int(round(h * z)))
    scaled = ctx.im.resize((zw, zh), Image.Resampling.BILINEAR)
    ox = int(max(0, min(zw - w, (zw - w) * float(cx))))
    oy = int(max(0, min(zh - h, (zh - h) * float(cy))))
    out = scaled.crop((ox, oy, ox + w, oy + h))
    fl_max = int(spec.get("flash", 0))
    if fl_max > 0:
        fa = int(fl_max * math.exp(-age_s * 14.0))
        if fa > 2:
            fl = Image.new("RGBA", (w, h), _hex(spec.get("flash_color", "#fff4ee")) + (fa,))
            out = Image.alpha_composite(out.convert("RGBA"), fl).convert("RGB")
    ctx.im.paste(out, (0, 0))


punch_zoom.phase = "post"


def hit_shake(ctx, f, spec):
    """Damped directional impact shake (phase='post')."""
    hit_f = ctx.t(spec["at"]) if "at" in spec else ctx.f0
    if f < hit_f:
        return
    age_s = (f - hit_f) / ctx.fps
    if age_s > 0.65:
        return
    w, h = ctx.im.size
    sc = w / 1920.0
    amp = float(spec.get("amp", 22.0)) * sc * math.exp(-age_s * 10.5)
    if amp < 0.8:
        return
    z = 1.0 + (amp * 2.4) / max(w, 1)
    zw, zh = max(w, int(round(w * z))), max(h, int(round(h * z)))
    sx = math.sin(f * 2.8) * amp
    sy = math.cos(f * 2.1) * amp * 0.72
    scaled = ctx.im.resize((zw, zh), Image.Resampling.BILINEAR)
    ox = int(max(0, min(zw - w, (zw - w) * 0.5 + sx)))
    oy = int(max(0, min(zh - h, (zh - h) * 0.5 + sy)))
    ctx.im.paste(scaled.crop((ox, oy, ox + w, oy + h)), (0, 0))


hit_shake.phase = "post"


def whip_pan(ctx, f, spec):
    """Fast energetic whip-blur snap on shot entry (phase='post')."""
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    dur = float(spec.get("dur_s", 0.22))
    age_s = (f - f0) / ctx.fps
    if age_s < 0 or age_s > dur:
        return
    u = 1.0 - _clamp(age_s / dur)
    w, h = ctx.im.size
    blur_r = max(1, int(u * u * (w * 0.016)))
    # Horizontal slide + mild motion blur proxy
    dx = int(float(spec.get("dir", 1)) * u * u * w * 0.10)
    z = 1.12
    zw, zh = int(w * z), int(h * z)
    im = ctx.im.resize((zw, zh), Image.Resampling.BILINEAR)
    if blur_r >= 2:
        im = im.filter(ImageFilter.GaussianBlur(radius=blur_r))
    ox = int(max(0, min(zw - w, (zw - w) * 0.5 + dx)))
    oy = (zh - h) // 2
    ctx.im.paste(im.crop((ox, oy, ox + w, oy + h)), (0, 0))


whip_pan.phase = "post"


def dutch_tilt(ctx, f, spec):
    """Subtle ominous horizon tilt for tension / unease (phase='post')."""
    if "from" in spec and f < ctx.t(spec["from"]):
        return
    if "to" in spec and f >= ctx.t(spec["to"]):
        return
    w, h = ctx.im.size
    deg = float(spec.get("deg", 2.8))
    if abs(deg) < 0.05:
        return
    z = 1.0 + abs(deg) * 0.024
    zw, zh = int(w * z), int(h * z)
    scaled = ctx.im.resize((zw, zh), Image.Resampling.BILINEAR)
    rot = scaled.rotate(deg, resample=Image.Resampling.BILINEAR)
    ox = (zw - w) // 2
    oy = (zh - h) // 2
    ctx.im.paste(rot.crop((ox, oy, ox + w, oy + h)), (0, 0))


dutch_tilt.phase = "post"


def handheld(ctx, f, spec):
    """Organic breathing micro-drift so static scenes feel alive (phase='post')."""
    w, h = ctx.im.size
    sc = w / 1920.0
    amp = float(spec.get("amp", 8.0)) * sc
    t = f / max(1, ctx.fps)
    dx = math.sin(t * 1.15) * amp + math.sin(t * 2.35) * amp * 0.35
    dy = math.cos(t * 0.92) * amp * 0.65
    z = 1.028
    zw, zh = max(w, int(round(w * z))), max(h, int(round(h * z)))
    scaled = ctx.im.resize((zw, zh), Image.Resampling.BILINEAR)
    ox = int(max(0, min(zw - w, (zw - w) * 0.5 + dx)))
    oy = int(max(0, min(zh - h, (zh - h) * 0.5 + dy)))
    ctx.im.paste(scaled.crop((ox, oy, ox + w, oy + h)), (0, 0))


handheld.phase = "post"
