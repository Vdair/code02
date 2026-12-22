"""Reusable anime-noir character portrait cutout & compositor.

Loads character portraits from ``assets/characters/<name>.(png|webp|jpg)``.
If an image has an opaque dark background (e.g., generated obsidian-navy JPG),
a border-connected flood-fill matte turns the outer backdrop transparent while
keeping dark hair, suits, and sharp rim lights 100% solid.

Works cross-host with pure NumPy + Pillow (zero external matting binaries).
"""
from __future__ import annotations

from collections import deque
from functools import lru_cache
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import ASSETS_DIR
from .fonts import get_font

_EXTS = (".png", ".webp", ".jpg", ".jpeg")


def find_char(name: str) -> Optional[Path]:
    folder = ASSETS_DIR / "characters"
    if not folder.is_dir():
        return None
    for ext in _EXTS:
        p = folder / f"{name}{ext}"
        if p.is_file():
            return p
    return None


def _flood_cutout(im: Image.Image, tol: int = 11) -> Image.Image:
    """Remove flat outer obsidian backdrop using strict border-connected distance.

    Uses a tight RGB distance tolerance so dark hair, shadowed faces, and black
    suits stay 100% solid and opaque while the uniform outer void is removed.
    """
    rgba = im.convert("RGBA")
    arr = np.asarray(rgba, dtype=np.uint8).copy()
    h, w, _ = arr.shape

    corners = np.array([
        arr[4, 4, :3],
        arr[4, w - 5, :3],
        arr[h - 5, 4, :3],
        arr[h - 5, w - 5, :3],
    ], dtype=np.float32)
    bg = np.median(corners, axis=0)

    # Full-resolution color distance check avoids leaking across thin rim lines
    rgb = arr[..., :3].astype(np.float32)
    dist = np.sqrt(np.sum((rgb - bg[None, None, :]) ** 2, axis=2))
    is_bg_cand = dist <= float(tol)

    # Also treat tiny high-res RGB noise differences strictly near the background
    visited = np.zeros((h, w), dtype=bool)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if is_bg_cand[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if is_bg_cand[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))

    while q:
        cy, cx = q.popleft()
        if cy > 0 and not visited[cy - 1, cx] and is_bg_cand[cy - 1, cx]:
            visited[cy - 1, cx] = True
            q.append((cy - 1, cx))
        if cy + 1 < h and not visited[cy + 1, cx] and is_bg_cand[cy + 1, cx]:
            visited[cy + 1, cx] = True
            q.append((cy + 1, cx))
        if cx > 0 and not visited[cy, cx - 1] and is_bg_cand[cy, cx - 1]:
            visited[cy, cx - 1] = True
            q.append((cy, cx - 1))
        if cx + 1 < w and not visited[cy, cx + 1] and is_bg_cand[cy, cx + 1]:
            visited[cy, cx + 1] = True
            q.append((cy, cx + 1))

    alpha = ((~visited).astype(np.uint8)) * 255
    mask = Image.fromarray(alpha, mode="L").filter(ImageFilter.GaussianBlur(radius=0.8))
    arr[..., 3] = np.asarray(mask, dtype=np.uint8)
    out = Image.fromarray(arr, mode="RGBA")
    bbox = out.getchannel("A").point(lambda v: 255 if v > 32 else 0).getbbox()
    if bbox:
        out = out.crop(bbox)
    return out


@lru_cache(maxsize=16)
def load_char_cutout(name: str, height: int = 720, flip: bool = False, tol: int = 11) -> Optional[Image.Image]:
    p = find_char(name)
    if p is None:
        return None
    raw = Image.open(p)
    if raw.mode == "RGBA":
        a_min = np.asarray(raw.getchannel("A")).min()
        im = raw.copy() if a_min < 200 else _flood_cutout(raw, tol=tol)
    else:
        im = _flood_cutout(raw, tol=tol)
    if flip:
        im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    scale = height / max(1, im.height)
    nw = max(16, int(round(im.width * scale)))
    return im.resize((nw, height), Image.Resampling.LANCZOS)


def _hex_rgb(c: str) -> Tuple[int, int, int]:
    s = c.lstrip("#")
    if len(s) == 6:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    return 102, 218, 250


def _ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def char_portrait(ctx, f, spec):
    """Beat Story FX (phase='post'): composite crisp cutout portrait into frame.

    Spec keys:
      name: asset stem in assets/characters/ (e.g. 'char_a')
      from, to: optional visibility window
      x, y: normalized bottom-center anchor [0..1] (default [0.5, 1.02])
      height: normalized height ratio relative to canvas height (default 0.86)
      flip: bool horizontal mirror
      slide_dx: optional normalized entry slide distance
      rim_color: optional subtle colored halo behind portrait
      tol: flood-fill background tolerance (default 26)
      label: optional subtle character name/role tag near bottom
    """
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return

    w, h = ctx.im.size
    target_h = max(80, int(h * float(spec.get("height", 0.86))))
    cut = load_char_cutout(
        spec["name"],
        height=target_h,
        flip=bool(spec.get("flip", False)),
        tol=int(spec.get("tol", 11)),
    )
    if cut is None:
        return

    p = _ease_out((f - f0) / max(1, int(ctx.fps * float(spec.get("enter_s", 0.32)))))
    slide_dx = float(spec.get("slide_dx", 0.0)) * w * (1.0 - p)
    cx = float(spec.get("x", 0.5)) * w + slide_dx
    by = float(spec.get("y", 1.02)) * h
    ox = int(cx - cut.width / 2)
    oy = int(by - cut.height)

    base = ctx.im.convert("RGBA")

    # Optional subtle ambient rim glow behind character
    rim_hex = spec.get("rim_color")
    if rim_hex:
        rgb = _hex_rgb(rim_hex)
        halo = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        a_ch = cut.getchannel("A")
        col_im = Image.new("RGBA", cut.size, rgb + (90,))
        col_im.putalpha(a_ch.point(lambda v: int(v * 0.42 * p)))
        halo.alpha_composite(col_im, (ox, oy))
        halo = halo.filter(ImageFilter.GaussianBlur(radius=max(10, int(w * 0.018))))
        base = Image.alpha_composite(base, halo)

    if p < 0.99:
        c2 = cut.copy()
        c2.putalpha(cut.getchannel("A").point(lambda v: int(v * p)))
        base.alpha_composite(c2, (ox, oy))
    else:
        base.alpha_composite(cut, (ox, oy))

    label = spec.get("label")
    if label:
        sc = w / 1920.0
        d = ImageDraw.Draw(base)
        fl = get_font(max(13, int(24 * sc)), bold=True)
        bb = d.textbbox((0, 0), label, font=fl)
        tw = bb[2] - bb[0]
        ly = max(12, int(by - target_h * 0.14))
        lx = int(cx - tw / 2)
        d.rounded_rectangle((lx - int(16 * sc), ly - int(8 * sc), lx + tw + int(16 * sc), ly + int(34 * sc)), radius=int(8 * sc), fill=(10, 14, 22, int(205 * p)), outline=_hex_rgb(rim_hex or "#66dafa") + (int(190 * p),), width=max(1, int(2 * sc)))
        d.text((lx, ly), label, font=fl, fill=(246, 248, 254, int(245 * p)))

    ctx.im.paste(base.convert("RGB"), (0, 0))


char_portrait.phase = "post"
