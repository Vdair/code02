"""Reusable 14-recipe cinema camera-movement library for Beat Story.

Inspired by Shotcraft camera recipe patterns (crash-zoom-punch, slow creep,
pullback reveal, rack focus, iris focus, glitch jolt, letterbox snap, etc.).
Auto-registered via ``shared/flow.py`` so any episode on any host/IDE can
compose diverse, story-matched camera tension directly in ``film.json``.

All 14 recipes:
  1. punch_zoom       - beat-locked snap zoom-in + elastic settle + flash
  2. crash_zoom_punch - 6-frame wide->CU crash zoom (overshoot or slam mode)
  3. slow_creep       - ominous slow push-in across a tense shot
  4. pullback_reveal  - close-up pullback to wide reveal on beat
  5. hit_shake        - directional damped impact shake
  6. whip_pan         - high-energy horizontal whip-blur snap on entry
  7. dutch_tilt       - subtle psychological horizon tilt for unease
  8. handheld         - organic breathing drift so still frames feel alive
  9. rack_focus       - cinematic blur->sharp (or sharp->blur) focus pull
 10. iris_focus       - dark vignette aperture tightens onto focal subject
 11. split_flash      - brief beat-synced white / crimson / black flash cut
 12. glitch_jolt      - brief RGB chromatic split jolt for shocks/retracts
 13. letterbox_snap   - cinematic 2.39:1 black bars snap in for climax weight
 14. freeze_pulse     - rhythmic heartbeat zoom pulse during hold/countdown
"""
from __future__ import annotations

import math
from typing import List, Tuple

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _ease_out(t: float) -> float:
    t = _clamp(t)
    return 1.0 - (1.0 - t) ** 3


def _ease_in_out(t: float) -> float:
    t = _clamp(t)
    return t * t * (3.0 - 2.0 * t)


def _hex(c: str) -> Tuple[int, int, int]:
    s = c.lstrip("#")
    if len(s) == 6:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    return 255, 240, 232


def _crop_zoom(im: Image.Image, z: float, cx: float = 0.5, cy: float = 0.5, sx: float = 0.0, sy: float = 0.0) -> Image.Image:
    w, h = im.size
    z = max(1.0, float(z))
    zw, zh = max(w, int(round(w * z))), max(h, int(round(h * z)))
    scaled = im.resize((zw, zh), Image.Resampling.BILINEAR)
    ox = int(max(0, min(zw - w, (zw - w) * float(cx) + sx)))
    oy = int(max(0, min(zh - h, (zh - h) * float(cy) + sy)))
    return scaled.crop((ox, oy, ox + w, oy + h))


def _cue_frame(film, ref, default: int) -> int:
    if ref is None:
        return default
    try:
        return film.frame_of(ref)
    except Exception:
        return default


# ---------------------------------------------------------------------------
# 1. punch_zoom
# ---------------------------------------------------------------------------
def punch_zoom(ctx, f, spec):
    hit_f = ctx.t(spec["at"]) if "at" in spec else ctx.f0
    if f < hit_f:
        return
    age_s = (f - hit_f) / ctx.fps
    if age_s > 1.2:
        return
    decay = float(spec.get("decay", 7.5))
    amt = float(spec.get("amount", 0.16)) * math.exp(-age_s * decay)
    if amt < 0.002:
        return
    cx, cy = spec.get("center", [0.5, 0.48])
    out = _crop_zoom(ctx.im, 1.0 + amt, cx, cy)
    fl_max = int(spec.get("flash", 0))
    if fl_max > 0:
        fa = int(fl_max * math.exp(-age_s * 14.0))
        if fa > 2:
            fl = Image.new("RGBA", ctx.im.size, _hex(spec.get("flash_color", "#fff4ee")) + (fa,))
            out = Image.alpha_composite(out.convert("RGBA"), fl).convert("RGB")
    ctx.im.paste(out, (0, 0))


punch_zoom.phase = "post"


# ---------------------------------------------------------------------------
# 2. crash_zoom_punch (Shotcraft 6f rapid wide->CU + overshoot or slam)
# ---------------------------------------------------------------------------
def crash_zoom_punch(ctx, f, spec):
    """6-frame rapid crash zoom with two landing modes: 'overshoot' | 'slam'."""
    hit_f = ctx.t(spec["at"]) if "at" in spec else ctx.f0
    ramp = max(3, int(spec.get("frames", 6)))
    f_start = hit_f - ramp
    if f < f_start:
        return
    target = float(spec.get("zoom", 1.32))
    cx, cy = spec.get("center", [0.5, 0.45])
    mode = spec.get("mode", "overshoot")
    w, h = ctx.im.size
    sc = w / 1920.0
    sx = sy = 0.0

    if f < hit_f:
        u = (f - f_start) / ramp
        z = 1.0 + (target - 1.0) * (u * u * u)
    else:
        age_s = (f - hit_f) / ctx.fps
        if mode == "slam":
            dec = math.exp(-age_s * 10.5)
            z = target + 0.04 * dec
            sx = math.sin(f * 3.1) * 18.0 * sc * dec
            sy = math.cos(f * 2.4) * 13.0 * sc * dec
        else:  # overshoot elastic rebound
            osc = math.exp(-age_s * 7.5) * math.cos(age_s * 22.0)
            z = target + (target - 1.0) * 0.22 * osc

    out = _crop_zoom(ctx.im, z, cx, cy, sx, sy)
    if mode == "slam" and f >= hit_f:
        age_s = (f - hit_f) / ctx.fps
        fa = int(85 * math.exp(-age_s * 16.0))
        if fa > 2:
            fl = Image.new("RGBA", (w, h), _hex(spec.get("flash_color", "#ffe6e0")) + (fa,))
            out = Image.alpha_composite(out.convert("RGBA"), fl).convert("RGB")
    ctx.im.paste(out, (0, 0))


def _crash_zoom_sfx(film, shot, spec) -> List[dict]:
    hit_f = _cue_frame(film, spec.get("at"), shot.f0 + int(film.fps * 0.2))
    cue = shot.spec.get("id", "crash_zoom")
    mode = spec.get("mode", "overshoot")
    out = [{"frame": max(shot.f0, hit_f - 4), "sound": "swish", "db": 6.5, "pitch": 1.35, "cue": cue}]
    if mode == "slam":
        out.append({"frame": hit_f, "sound": "thud", "db": 9.0, "pitch": 0.78, "cue": cue})
        out.append({"frame": hit_f, "sound": "snap", "db": 8.0, "pitch": 1.3, "cue": cue})
    else:
        out.append({"frame": hit_f, "sound": "tap", "db": 7.0, "pitch": 1.25, "cue": cue})
    return out


crash_zoom_punch.phase = "post"
crash_zoom_punch.sfx_events = _crash_zoom_sfx


# ---------------------------------------------------------------------------
# 3. slow_creep (ominous continuous push-in)
# ---------------------------------------------------------------------------
def slow_creep(ctx, f, spec):
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return
    u = _ease_in_out((f - f0) / max(1, f1 - f0))
    z0 = float(spec.get("start_zoom", 1.0))
    z1 = float(spec.get("end_zoom", 1.22))
    cx, cy = spec.get("center", [0.5, 0.45])
    ctx.im.paste(_crop_zoom(ctx.im, z0 + (z1 - z0) * u, cx, cy), (0, 0))


slow_creep.phase = "post"


# ---------------------------------------------------------------------------
# 4. pullback_reveal (tight CU -> wide reveal on beat)
# ---------------------------------------------------------------------------
def pullback_reveal(ctx, f, spec):
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    hit_f = ctx.t(spec["at"]) if "at" in spec else f0 + int((ctx.f1 - f0) * 0.3)
    if f < f0:
        return
    z_start = float(spec.get("start_zoom", 1.42))
    cx, cy = spec.get("center", [0.5, 0.46])
    if f < hit_f:
        z = z_start
    else:
        dur = max(1, int(ctx.fps * float(spec.get("dur_s", 0.55))))
        u = _ease_out((f - hit_f) / dur)
        z = z_start + (1.0 - z_start) * u
    if z > 1.002:
        ctx.im.paste(_crop_zoom(ctx.im, z, cx, cy), (0, 0))


pullback_reveal.phase = "post"


# ---------------------------------------------------------------------------
# 5. hit_shake
# ---------------------------------------------------------------------------
def hit_shake(ctx, f, spec):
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
    sx = math.sin(f * 2.8) * amp
    sy = math.cos(f * 2.1) * amp * 0.72
    ctx.im.paste(_crop_zoom(ctx.im, z, 0.5, 0.5, sx, sy), (0, 0))


hit_shake.phase = "post"


# ---------------------------------------------------------------------------
# 6. whip_pan
# ---------------------------------------------------------------------------
def whip_pan(ctx, f, spec):
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    dur = float(spec.get("dur_s", 0.22))
    age_s = (f - f0) / ctx.fps
    if age_s < 0 or age_s > dur:
        return
    u = 1.0 - _clamp(age_s / dur)
    w, h = ctx.im.size
    blur_r = max(1, int(u * u * (w * 0.016)))
    dx = int(float(spec.get("dir", 1)) * u * u * w * 0.10)
    im = _crop_zoom(ctx.im, 1.12, 0.5, 0.5, dx, 0.0)
    if blur_r >= 2:
        im = im.filter(ImageFilter.GaussianBlur(radius=blur_r))
    ctx.im.paste(im, (0, 0))


whip_pan.phase = "post"


# ---------------------------------------------------------------------------
# 7. dutch_tilt
# ---------------------------------------------------------------------------
def dutch_tilt(ctx, f, spec):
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
    rot = ctx.im.resize((zw, zh), Image.Resampling.BILINEAR).rotate(deg, resample=Image.Resampling.BILINEAR)
    ctx.im.paste(rot.crop(((zw - w) // 2, (zh - h) // 2, (zw + w) // 2, (zh + h) // 2)), (0, 0))


dutch_tilt.phase = "post"


# ---------------------------------------------------------------------------
# 8. handheld
# ---------------------------------------------------------------------------
def handheld(ctx, f, spec):
    w, h = ctx.im.size
    sc = w / 1920.0
    amp = float(spec.get("amp", 8.0)) * sc
    t = f / max(1, ctx.fps)
    dx = math.sin(t * 1.15) * amp + math.sin(t * 2.35) * amp * 0.35
    dy = math.cos(t * 0.92) * amp * 0.65
    ctx.im.paste(_crop_zoom(ctx.im, 1.028, 0.5, 0.5, dx, dy), (0, 0))


handheld.phase = "post"


# ---------------------------------------------------------------------------
# 9. rack_focus (blur -> sharp or sharp -> blur focus pull)
# ---------------------------------------------------------------------------
def rack_focus(ctx, f, spec):
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    dur = float(spec.get("dur_s", 0.35))
    age_s = (f - f0) / ctx.fps
    if age_s < 0 or age_s > dur:
        return
    u = _ease_out(age_s / max(0.05, dur))
    direction = spec.get("mode", "in")  # 'in' blur->sharp | 'out' sharp->blur
    amt = (1.0 - u) if direction == "in" else u
    max_r = float(spec.get("radius", 12.0)) * (ctx.im.size[0] / 1920.0)
    r = max_r * amt
    if r >= 0.8:
        ctx.im.paste(ctx.im.filter(ImageFilter.GaussianBlur(radius=r)), (0, 0))


rack_focus.phase = "post"


# ---------------------------------------------------------------------------
# 10. iris_focus (dark aperture tightens on focal subject)
# ---------------------------------------------------------------------------
def iris_focus(ctx, f, spec):
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return
    w, h = ctx.im.size
    u = _ease_out((f - f0) / max(1, int(ctx.fps * float(spec.get("dur_s", 0.35)))))
    cx, cy = spec.get("center", [0.5, 0.45])
    rad_end = float(spec.get("radius", 0.34))
    rad = (0.95 + (rad_end - 0.95) * u) * min(w, h)
    darkness = int(float(spec.get("darkness", 175)) * u)
    ov = Image.new("RGBA", (w, h), (4, 6, 12, darkness))
    hole = Image.new("L", (w, h), 255)
    hd = ImageDraw.Draw(hole)
    px, py = cx * w, cy * h
    hd.ellipse((px - rad, py - rad, px + rad, py + rad), fill=0)
    hole = hole.filter(ImageFilter.GaussianBlur(radius=max(12, int(w * 0.045))))
    ov.putalpha(ImageChops.multiply(ov.getchannel("A"), hole))
    ctx.im.paste(Image.alpha_composite(ctx.im.convert("RGBA"), ov).convert("RGB"), (0, 0))


iris_focus.phase = "post"


# ---------------------------------------------------------------------------
# 11. split_flash (brief beat-synced white / crimson / black cut flash)
# ---------------------------------------------------------------------------
def split_flash(ctx, f, spec):
    hit_f = ctx.t(spec["at"]) if "at" in spec else ctx.f0
    frames = max(2, int(spec.get("frames", 6)))
    if f < hit_f or f >= hit_f + frames:
        return
    u = 1.0 - (f - hit_f) / frames
    col = _hex(spec.get("color", "#fff5f0"))
    fa = int(float(spec.get("alpha", 175)) * u)
    fl = Image.new("RGBA", ctx.im.size, col + (fa,))
    ctx.im.paste(Image.alpha_composite(ctx.im.convert("RGBA"), fl).convert("RGB"), (0, 0))


split_flash.phase = "post"


# ---------------------------------------------------------------------------
# 12. glitch_jolt (brief RGB chromatic split jolt for shocks / retractions)
# ---------------------------------------------------------------------------
def glitch_jolt(ctx, f, spec):
    hit_f = ctx.t(spec["at"]) if "at" in spec else ctx.f0
    frames = max(2, int(spec.get("frames", 8)))
    if f < hit_f or f >= hit_f + frames:
        return
    u = 1.0 - (f - hit_f) / frames
    w, h = ctx.im.size
    shift = max(2, int(float(spec.get("shift", 16)) * (w / 1920.0) * u))
    arr = np.asarray(ctx.im.convert("RGB"), dtype=np.uint8)
    out = arr.copy()
    out[..., 0] = np.roll(arr[..., 0], shift, axis=1)
    out[..., 2] = np.roll(arr[..., 2], -shift, axis=1)
    # Subtle horizontal scanline jitter
    if u > 0.4:
        row0 = (f * 37) % max(1, h - 16)
        out[row0:row0 + 12] = np.roll(out[row0:row0 + 12], shift * 2, axis=1)
    ctx.im.paste(Image.fromarray(out, mode="RGB"), (0, 0))


def _glitch_sfx(film, shot, spec) -> List[dict]:
    hit_f = _cue_frame(film, spec.get("at"), shot.f0)
    return [{"frame": hit_f, "sound": "snap", "db": 7.5, "pitch": 1.65, "cue": shot.spec.get("id", "glitch")}]


glitch_jolt.phase = "post"
glitch_jolt.sfx_events = _glitch_sfx


# ---------------------------------------------------------------------------
# 13. letterbox_snap (cinematic 2.39:1 bars snap in for climax drama)
# ---------------------------------------------------------------------------
def letterbox_snap(ctx, f, spec):
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return
    w, h = ctx.im.size
    in_p = _ease_out((f - f0) / max(1, int(ctx.fps * 0.22)))
    out_p = _ease_out((f1 - f) / max(1, int(ctx.fps * 0.20)))
    amt = min(in_p, out_p)
    bar_h = int(h * float(spec.get("ratio", 0.115)) * amt)
    if bar_h < 2:
        return
    d = ImageDraw.Draw(ctx.im)
    d.rectangle((0, 0, w, bar_h), fill=(4, 5, 10))
    d.rectangle((0, h - bar_h, w, h), fill=(4, 5, 10))


letterbox_snap.phase = "post"


# ---------------------------------------------------------------------------
# 14. freeze_pulse (rhythmic heartbeat zoom pulse during hold/countdown)
# ---------------------------------------------------------------------------
def freeze_pulse(ctx, f, spec):
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return
    bpm = float(spec.get("bpm", 120.0))
    t = (f - f0) / max(1, ctx.fps)
    beat_phase = (t * (bpm / 60.0)) % 1.0
    pulse = math.exp(-beat_phase * 7.5)
    amt = float(spec.get("amount", 0.045)) * pulse
    if amt > 0.002:
        ctx.im.paste(_crop_zoom(ctx.im, 1.0 + amt, 0.5, 0.46), (0, 0))


freeze_pulse.phase = "post"
