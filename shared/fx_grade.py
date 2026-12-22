"""Reusable cinematic color grading, vignette, bloom, light rays, and grain FX.

Works entirely on numpy + Pillow with cached masks per (width, height),
so 960x540 previews and 1920x1080 exports render quickly and consistently
across machines.
"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any, Dict, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import SHARED_DIR

_PRESETS_PATH = SHARED_DIR / "style_presets.json"


@lru_cache(maxsize=1)
def load_presets() -> Dict[str, Dict[str, Any]]:
    with _PRESETS_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


@lru_cache(maxsize=8)
def _vignette_mask(size: Tuple[int, int]) -> np.ndarray:
    w, h = size
    y, x = np.ogrid[:h, :w]
    nx = (x - w * 0.5) / (w * 0.56)
    ny = (y - h * 0.48) / (h * 0.62)
    dist = np.sqrt(nx * nx + ny * ny)
    mask = np.clip((dist - 0.35) / 0.95, 0.0, 1.0) ** 1.7
    return mask.astype(np.float32)


@lru_cache(maxsize=8)
def _grain_bank(size: Tuple[int, int]) -> Tuple[np.ndarray, ...]:
    w, h = size
    rng = np.random.default_rng(20261222)
    # Four precomputed grain tiles keep film texture lively and deterministic.
    gw, gh = max(160, w // 2), max(90, h // 2)
    bank = []
    for _ in range(4):
        g = rng.normal(0.0, 1.0, (gh, gw)).astype(np.float32)
        tile = np.array(
            Image.fromarray(np.clip(g * 32 + 128, 0, 255).astype(np.uint8))
            .resize((w, h), Image.Resampling.BILINEAR),
            dtype=np.float32,
        )
        bank.append((tile - 128.0) / 128.0)
    return tuple(bank)


def _apply_grade(im: Image.Image, preset: Dict[str, Any], frame_idx: int, strength: float = 1.0) -> Image.Image:
    w, h = im.size
    arr = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0

    # Mild bloom on highlights for atmospheric depth (scaled down for speed).
    bloom_amt = float(preset.get("bloom", 0.0)) * strength
    if bloom_amt > 0.005:
        bw, bh = max(96, w // 6), max(54, h // 6)
        small = im.resize((bw, bh), Image.Resampling.BILINEAR)
        s_arr = np.asarray(small, dtype=np.float32) / 255.0
        lum = 0.299 * s_arr[..., 0] + 0.587 * s_arr[..., 1] + 0.114 * s_arr[..., 2]
        hi = np.clip((lum - 0.58) / 0.42, 0.0, 1.0)[..., None] * s_arr
        hi_img = Image.fromarray(np.clip(hi * 255, 0, 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(radius=4)
        ).resize((w, h), Image.Resampling.BILINEAR)
        arr = np.clip(arr + (np.asarray(hi_img, dtype=np.float32) / 255.0) * bloom_amt, 0.0, 1.0)

    # Contrast around mid-tone + saturation tuning.
    contrast = 1.0 + (float(preset.get("contrast", 1.0)) - 1.0) * strength
    arr = np.clip((arr - 0.48) * contrast + 0.48, 0.0, 1.0)

    sat = 1.0 + (float(preset.get("saturation", 1.0)) - 1.0) * strength
    lum = (0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2])[..., None]
    arr = np.clip(lum + (arr - lum) * sat, 0.0, 1.0)

    # Shadow/midtone atmospheric color tint (preserves highlights cleanly).
    tint_rgb = np.array(preset.get("tint", [16, 28, 44]), dtype=np.float32) / 255.0
    tint_alpha = float(preset.get("tint_alpha", 0.0)) * strength
    if tint_alpha > 0.001:
        shadow_weight = (1.0 - lum * 0.65) * tint_alpha
        arr = arr * (1.0 - shadow_weight) + tint_rgb * shadow_weight

    # Soft vignette.
    vig_amt = float(preset.get("vignette", 0.0)) * strength
    if vig_amt > 0.001:
        vig = _vignette_mask((w, h))[..., None]
        arr *= 1.0 - vig * vig_amt

    # Deterministic subtle film grain.
    grain_amt = float(preset.get("grain", 0.0)) * strength
    if grain_amt > 0.001:
        grain = _grain_bank((w, h))[frame_idx % 4][..., None]
        arr = np.clip(arr + grain * grain_amt, 0.0, 1.0)

    return Image.fromarray((arr * 255.0 + 0.5).astype(np.uint8), mode="RGB")


def _hex_to_rgb(color: str) -> Tuple[int, int, int]:
    c = color.lstrip("#")
    if len(c) == 6:
        return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    return 102, 218, 250


def cinema_grade(ctx, f, spec):
    """Beat Story FX (phase='post'): apply a named style preset from style_presets.json."""
    if "from" in spec and f < ctx.t(spec["from"]):
        return
    if "to" in spec and f >= ctx.t(spec["to"]):
        return
    presets = load_presets()
    name = spec.get("preset", "noir_office")
    preset = dict(presets.get(name, presets["noir_office"]))
    for k in ("vignette", "grain", "bloom", "contrast", "saturation", "tint_alpha"):
        if k in spec:
            preset[k] = float(spec[k])
    strength = float(spec.get("strength", 1.0))
    graded = _apply_grade(ctx.im, preset, f // 3, strength=strength)
    ctx.im.paste(graded, (0, 0))


cinema_grade.phase = "post"


def light_beam(ctx, f, spec):
    """Beat Story FX (phase='post'): soft volumetric diagonal/radial light shaft."""
    if "from" in spec and f < ctx.t(spec["from"]):
        return
    if "to" in spec and f >= ctx.t(spec["to"]):
        return
    w, h = ctx.im.size
    color = _hex_to_rgb(spec.get("color", "#66dafa"))
    alpha = int(float(spec.get("alpha", 42)))
    origin = spec.get("origin", [0.18, 0.0])  # normalized 0..1
    spread = spec.get("spread", [0.05, 0.52])  # x0, x1 at bottom
    ox, oy = origin[0] * w, origin[1] * h
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    poly = [
        (ox - w * 0.04, oy),
        (ox + w * 0.06, oy),
        (spread[1] * w, h),
        (spread[0] * w, h),
    ]
    d.polygon(poly, fill=(color[0], color[1], color[2], alpha))
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=max(12, w // 32)))
    base = ctx.im.convert("RGBA")
    comp = Image.alpha_composite(base, overlay).convert("RGB")
    ctx.im.paste(comp, (0, 0))


light_beam.phase = "post"


def spot_glow(ctx, f, spec):
    """Beat Story FX (phase='post'): soft localized glow around a screen, lamp, or clue."""
    if "from" in spec and f < ctx.t(spec["from"]):
        return
    if "to" in spec and f >= ctx.t(spec["to"]):
        return
    w, h = ctx.im.size
    color = _hex_to_rgb(spec.get("color", "#66dafa"))
    alpha = int(float(spec.get("alpha", 70)))
    # Normalized center [0..1, 0..1] or world coordinates if > 1.5
    cx, cy = spec.get("center", [0.5, 0.5])
    if cx > 1.5 or cy > 1.5:
        cx, cy = ctx.cam.p(cx, cy)
    else:
        cx, cy = cx * w, cy * h
    rx = float(spec.get("rx", 0.22)) * w
    ry = float(spec.get("ry", 0.26)) * h
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=(color[0], color[1], color[2], alpha))
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=max(16, int(min(rx, ry) * 0.55))))
    base = ctx.im.convert("RGBA")
    comp = Image.alpha_composite(base, overlay).convert("RGB")
    ctx.im.paste(comp, (0, 0))


spot_glow.phase = "post"
