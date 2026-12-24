"""High-detail cinematic dossier card-draw FX.

Compact five-second choreography:
  Stage 1  cut + waterfall riffle (default 0.85 s, scaled to the anchor)
  Stage 2  70 ms arc throw, Y-axis flip, easeOutBack landing (0.80 s)
  Stage 3  decelerating roulette, narrator head/rim tracking
  Stage 4  anchor-locked burst, 16:9 left-card / right-text cinematic layout

All timings derive from the FX window and the anchor cue (``reveal`` by
default), so Stage 4 starts on the exact anchor frame.  Rendering is pure
Pillow + NumPy and deterministic: cached multi-stop champagne-gold card layers,
UV foil sheen masks, true perspective homography, Pillow MESH narrator
deformation (breathing / head tracking / launch inertia), dynamic rim light
driven by Sobel edge masks, and cached blurred background variants.

Sound events are exposed through ``dossier_cards.sfx_events(film, shot, spec)``
and collected by the engine's ``Film._events``; timings share this timeline.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from . import ASSETS_DIR
from .fonts import get_font

_DEFAULT_CARDS = [
    {"code": "01", "name": "孤立信息", "icon": "nodes"},
    {"code": "02", "name": "两头传话", "icon": "split"},
    {"code": "03", "name": "三角操控", "icon": "triangle"},
    {"code": "04", "name": "借刀问责", "icon": "shield"},
    {"code": "05", "name": "暗黑甩锅", "icon": "eye"},
]

_FOCAL = 1500.0          # pinhole focal length in px at 1920 width
_CARD_W, _CARD_H = 248.0, 356.0
_MODES = {"base": 1.0, "dim": 0.34, "dim_hi": 0.56, "active": 1.52,
          "fade": 0.2, "blur": 0.18, "ghost": 0.55}
_DECK_COUNT = 9
_RIFFLE_STAGGER = 0.030
_LAUNCH_INTERVAL = 0.070
_DEFAULT_STAGE_SECONDS = (0.85, 0.80, 1.70)  # cut, deal, roulette (before the anchor)

_GOLD_STOPS = (
    (0.00, (110, 80, 32)),
    (0.22, (243, 220, 155)),
    (0.42, (255, 247, 221)),
    (0.64, (184, 137, 48)),
    (0.82, (243, 220, 155)),
    (1.00, (110, 80, 32)),
)
_CARD_MOODS = ("#241b3d", "#12263a", "#3a1720", "#0f2b24", "#33230f")


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _ease_out(t: float) -> float:
    t = _clamp(t)
    return 1.0 - (1.0 - t) ** 3


def _ease_in_out(t: float) -> float:
    t = _clamp(t)
    return t * t * (3.0 - 2.0 * t)


def _ease_in(t: float) -> float:
    t = _clamp(t)
    return t * t


def _ease_out_back(t: float) -> float:
    t = _clamp(t)
    c1 = 1.70158
    return 1.0 + (c1 + 1.0) * (t - 1.0) ** 3 + c1 * (t - 1.0) ** 2


def _hex_rgb(c: str) -> Tuple[int, int, int]:
    s = c.lstrip("#")
    if len(s) == 6:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    return 244, 201, 93


def _hex(c: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    r, g, b = _hex_rgb(c)
    return r, g, b, alpha


def _lighten(rgb: Tuple[int, int, int], amt: float) -> Tuple[int, int, int]:
    return (
        min(255, int(rgb[0] + (255 - rgb[0]) * amt)),
        min(255, int(rgb[1] + (255 - rgb[1]) * amt)),
        min(255, int(rgb[2] + (255 - rgb[2]) * amt)),
    )


def _darken(rgb: Tuple[int, int, int], amt: float) -> Tuple[int, int, int]:
    return (
        max(0, int(rgb[0] * (1.0 - amt))),
        max(0, int(rgb[1] * (1.0 - amt))),
        max(0, int(rgb[2] * (1.0 - amt))),
    )


# ------------------------------------------------------------------ 3D / perspective
def _rot(rx: float, ry: float, rz: float) -> np.ndarray:
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    Rx = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]])
    Ry = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]])
    Rz = np.array([[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]])
    return Rz @ Rx @ Ry


def _project(pose: Dict[str, float], cw: float, ch: float, f: float, w: int, h: int):
    """Project card corners -> screen quad + rotated normal z.

    ``pose``: x, y (screen offset from canvas centre, px), z (world depth px,
    negative = closer), rx/ry/rz radians, sx/sy local scale.
    """
    sx, sy = pose.get("sx", 1.0), pose.get("sy", 1.0)
    quad = np.array([
        [-cw * 0.5 * sx, -ch * 0.5 * sy, 0.0],
        [cw * 0.5 * sx, -ch * 0.5 * sy, 0.0],
        [cw * 0.5 * sx, ch * 0.5 * sy, 0.0],
        [-cw * 0.5 * sx, ch * 0.5 * sy, 0.0],
    ], dtype=np.float64)
    R = _rot(pose.get("rx", 0.0), pose.get("ry", 0.0), pose.get("rz", 0.0))
    P = quad @ R.T
    P[:, 0] += pose.get("x", 0.0)
    P[:, 1] += pose.get("y", 0.0)
    P[:, 2] += pose.get("z", 0.0)
    denom = np.maximum(f + P[:, 2], f * 0.22)
    xs = w * 0.5 + f * P[:, 0] / denom
    ys = h * 0.5 + f * P[:, 1] / denom
    nz = float(R[2, 2])
    return np.stack([xs, ys], axis=1), nz


def _homography(src: np.ndarray, dst: np.ndarray) -> Tuple[float, ...]:
    """Solve the 8 homography coefficients mapping dst -> src (Pillow PERSPECTIVE)."""
    A: List[List[float]] = []
    b: List[float] = []
    for (x, y), (u, v) in zip(dst, src):
        A.append([x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y])
        b.append(float(u))
        A.append([0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y])
        b.append(float(v))
    coeff = np.linalg.solve(np.array(A, dtype=np.float64), np.array(b, dtype=np.float64))
    return tuple(float(v) for v in coeff)


def _warp_texture(tex: Image.Image, quad: np.ndarray, size: Tuple[int, int],
                  mirror: bool = False, opacity: float = 1.0) -> Optional[Image.Image]:
    """Warp ``tex`` onto the screen ``quad`` (TL,TR,BR,BL) with true perspective."""
    w, h = size
    xs, ys = quad[:, 0], quad[:, 1]
    if not np.all(np.isfinite(quad)):
        return None
    # Reject cards that are entirely off-screen or degenerate
    if xs.max() < -4 or xs.min() > w + 4 or ys.max() < -4 or ys.min() > h + 4:
        return None
    area = 0.5 * abs(np.sum(quad[:, 0] * np.roll(quad[:, 1], -1)) - np.sum(quad[:, 1] * np.roll(quad[:, 0], -1)))
    if area < 0.5:
        return None
    x0 = max(0, int(math.floor(xs.min())) - 2)
    y0 = max(0, int(math.floor(ys.min())) - 2)
    x1 = min(w, int(math.ceil(xs.max())) + 2)
    y1 = min(h, int(math.ceil(ys.max())) + 2)
    if x1 - x0 < 1 or y1 - y0 < 1:
        return None
    tw, th = tex.size
    dst_local = quad - np.array([x0, y0], dtype=np.float64)
    src = np.array([[0.0, 0.0], [tw - 1.0, 0.0], [tw - 1.0, th - 1.0], [0.0, th - 1.0]], dtype=np.float64)
    if mirror:
        src[:, 0] = tw - 1.0 - src[:, 0]
    try:
        coeff = _homography(src, dst_local)
    except np.linalg.LinAlgError:
        return None
    warped = tex.transform((x1 - x0, y1 - y0), Image.Transform.PERSPECTIVE, coeff,
                           resample=Image.Resampling.BICUBIC)
    if opacity < 0.995:
        a = warped.getchannel("A").point(lambda v: int(v * opacity))
        warped.putalpha(a)
    return warped


# ------------------------------------------------------------------ shared helpers
@lru_cache(maxsize=8)
def _load_narrator(target_size: Tuple[int, int]) -> Optional[Image.Image]:
    for name in ("narrator_bust.png", "narrator_bust.webp", "narrator_bust.jpg"):
        p = ASSETS_DIR / "characters" / name
        if p.is_file():
            im = Image.open(p).convert("RGBA")
            tw, th = target_size
            scale = max(tw / im.width, th / im.height)
            nw, nh = int(im.width * scale), int(im.height * scale)
            im = im.resize((nw, nh), Image.Resampling.LANCZOS)
            left = (nw - tw) // 2
            top = (nh - th) // 2
            return im.crop((left, top, left + tw, top + th))
    return None


@lru_cache(maxsize=12)
def _hand_asset(name: str, target_w: int) -> Optional[Image.Image]:
    for ext in (".png", ".webp", ".jpg"):
        p = ASSETS_DIR / "characters" / (name + ext)
        if p.is_file():
            im = Image.open(p).convert("RGBA")
            h = max(1, int(im.height * target_w / im.width))
            return im.resize((target_w, h), Image.Resampling.LANCZOS)
    return None


def _draw_fallback_narrator(w: int, h: int, accent: str, glow: float) -> Image.Image:
    sc = w / 1920.0
    im = Image.new("RGBA", (w, h), (7, 10, 18, 255))
    d = ImageDraw.Draw(im)
    cx = w * 0.5
    body = [
        (cx - 430 * sc, h), (cx - 380 * sc, h * 0.58), (cx - 210 * sc, h * 0.44),
        (cx - 125 * sc, h * 0.30), (cx - 95 * sc, h * 0.43), (cx, h * 0.49),
        (cx + 95 * sc, h * 0.43), (cx + 125 * sc, h * 0.30), (cx + 210 * sc, h * 0.44),
        (cx + 380 * sc, h * 0.58), (cx + 430 * sc, h),
    ]
    d.polygon(body, fill=(10, 13, 22, 255), outline=_hex(accent, int(110 + 90 * glow)), width=max(2, int(3 * sc)))
    head = [
        (cx - 68 * sc, h * 0.22), (cx - 86 * sc, h * 0.16), (cx - 20 * sc, h * 0.08),
        (cx + 76 * sc, h * 0.11), (cx + 96 * sc, h * 0.20), (cx + 62 * sc, h * 0.34),
        (cx, h * 0.39), (cx - 58 * sc, h * 0.33),
    ]
    d.polygon(head, fill=(9, 11, 19, 255), outline=_hex("#66dafa", 145), width=max(2, int(2.5 * sc)))
    return im


def _figure_matte_from_base(base: Image.Image) -> Image.Image:
    lum = np.asarray(base.convert("L"), dtype=np.float32)
    hh, ww = lum.shape
    mask = lum > 20.0
    matte = np.zeros((hh, ww), dtype=np.uint8)
    x0r, x1r = int(ww * 0.12), int(ww * 0.88)
    for y in range(hh):
        xs = np.where(mask[y, x0r:x1r])[0]
        if len(xs) >= 4:
            lo, hi = np.percentile(xs, 1.0), np.percentile(xs, 99.0)
            matte[y, x0r + int(lo): x0r + int(hi) + 1] = 255
    return Image.fromarray(matte, "L").filter(ImageFilter.GaussianBlur(max(2.0, ww * 0.006)))


@lru_cache(maxsize=16)
def _bg_plate(w: int, h: int, zoom_q: int, state: int, accent: str):
    """Cached narrator plate + Sobel rim masks + figure matte."""
    base = _load_narrator((w, h))
    if base is None:
        base = _draw_fallback_narrator(w, h, accent, 0.85)
    zoom = zoom_q / 200.0
    if abs(zoom - 1.0) > 1e-4:
        cw, ch = max(2, int(round(w / zoom))), max(2, int(round(h / zoom)))
        left, top = (w - cw) // 2, (h - ch) // 2
        base = base.crop((left, top, left + cw, top + ch)).resize((w, h), Image.Resampling.BILINEAR)
    matte = _figure_matte_from_base(base)
    occluder = ImageChops.invert(matte)
    lum = np.asarray(base.convert("L"), dtype=np.float32)
    gx = np.gradient(lum, axis=1)
    weight = np.ones_like(gx)
    edge = max(1, int(w * 0.04))
    weight[:, :edge] = 0.0
    weight[:, -edge:] = 0.0
    larr = np.clip(gx, 0.0, None) * weight
    rarr = np.clip(-gx, 0.0, None) * weight
    norm = max(14.0, float(np.percentile(larr + rarr, 99.5)) * 1.5)
    rim_l = Image.fromarray(np.clip(larr / norm * 255.0, 0, 255).astype(np.uint8), "L")
    rim_r = Image.fromarray(np.clip(rarr / norm * 255.0, 0, 255).astype(np.uint8), "L")
    sc = w / 1920.0
    rim_blur = (1.2 if state == 0 else 2.2 if state == 1 else 6.5) * sc
    rim_l = rim_l.filter(ImageFilter.GaussianBlur(max(0.6, rim_blur)))
    rim_r = rim_r.filter(ImageFilter.GaussianBlur(max(0.6, rim_blur)))
    if state == 1:
        base = _scale_rgb(base.filter(ImageFilter.GaussianBlur(max(1.0, 1.4 * sc))), 0.50)
    elif state == 2:
        base = _scale_rgb(base.filter(ImageFilter.GaussianBlur(max(2.0, 6.5 * sc))), 0.36)
    return base, rim_l, rim_r, occluder, matte


def _apply_rim(plate: Image.Image, rim_l: Image.Image, rim_r: Image.Image, wl: float, wr: float) -> Image.Image:
    if wl <= 0.004 and wr <= 0.004:
        return plate.copy()
    l_lut = [max(0, min(255, int(i * wl))) for i in range(256)]
    r_lut = [max(0, min(255, int(i * wr))) for i in range(256)]
    alpha = ImageChops.add(rim_l.point(l_lut), rim_r.point(r_lut))
    ov = Image.new("RGBA", plate.size, (255, 228, 176, 0))
    ov.putalpha(alpha)
    out = plate.copy()
    out.alpha_composite(ov)
    return out


def _smoothstep(v: float) -> float:
    v = _clamp(v)
    return v * v * (3.0 - 2.0 * v)


def _deform_narrator(plate: Image.Image, w: int, h: int, head_dx: float,
                     head_tilt: float, chest_dy: float, breath_dy: float) -> Image.Image:
    """Pillow MESH drive: head track/tilt, chest breathing and impact inertia."""
    cols, rows = 6, 8

    def vertex(c: int, r: int):
        xn, yn = c / cols, r / rows
        x, y = xn * w, yn * h
        w_head = 1.0 - _smoothstep((yn - 0.22) / 0.14)
        w_chest = _smoothstep((yn - 0.26) / 0.14) * (1.0 - _smoothstep((yn - 0.86) / 0.12))
        wx_head = 1.0 - _smoothstep((abs(xn - 0.5) - 0.10) / 0.18)
        wx_chest = 1.0 - _smoothstep((abs(xn - 0.5) - 0.25) / 0.22)
        dx = head_dx * w_head * wx_head + math.tan(head_tilt) * (y - 0.22 * h) * w_head * wx_head
        dy = (breath_dy + chest_dy) * w_chest * wx_chest + 0.12 * breath_dy * w_head * wx_head
        return x - dx, y - dy

    data = []
    for r in range(rows):
        for c in range(cols):
            x0, y0 = int(round(c * w / cols)), int(round(r * h / rows))
            x1, y1 = int(round((c + 1) * w / cols)), int(round((r + 1) * h / rows))
            tl, bl, br, tr = vertex(c, r), vertex(c, r + 1), vertex(c + 1, r + 1), vertex(c + 1, r)
            quad = tuple(max(0.0, min(float(w), v)) if i % 2 == 0 else max(0.0, min(float(h), v))
                         for i, v in enumerate(tl + bl + br + tr))
            data.append(((x0, y0, x1, y1), quad))
    return plate.transform(plate.size, Image.Transform.MESH, data, resample=Image.Resampling.BILINEAR)


def _head_follow_x(t: float, trans: List[Tuple[float, int]], n: int) -> float:
    if not trans:
        return 0.0
    mid = (n - 1) / 2.0
    acc = 0.0
    wsum = 0.0
    for tm, idx in trans:
        if tm <= t + 1e-6:
            wt = math.exp(-(t - tm) / 0.10)
            acc += wt * (idx - mid) / max(1e-6, mid)
            wsum += wt
        else:
            break
    return acc / wsum if wsum else 0.0


def _impulses(t: float, events: List[Tuple[float, float]]) -> float:
    v = 0.0
    for te, amp in events:
        dt = t - te
        if 0.0 <= dt < 0.34:
            v += amp * math.exp(-dt * 20.0) * math.sin(dt * 55.0)
    return v


@lru_cache(maxsize=4)
def _right_scrim(w: int, h: int) -> Image.Image:
    x = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    a = np.clip((x - 0.40) / 0.46, 0.0, 1.0)
    a = a * a * (3.0 - 2.0 * a)
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = 4, 6, 12
    arr[..., 3] = np.broadcast_to((a * 155.0).astype(np.uint8), (h, w))
    return Image.fromarray(arr, "RGBA")


@lru_cache(maxsize=128)
def _radial_glow(n: int, color: str, power: float = 2.0) -> Image.Image:
    """Cached soft radial sprite (n x n RGBA)."""
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    cx = (xx - (n - 1) / 2.0) / (n / 2.0)
    cy = (yy - (n - 1) / 2.0) / (n / 2.0)
    r = np.clip(np.sqrt(cx * cx + cy * cy), 0.0, 1.0)
    a = np.clip(1.0 - r, 0.0, 1.0) ** power
    rgb = _hex_rgb(color)
    arr = np.empty((n, n, 4), dtype=np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = rgb
    arr[..., 3] = (a * 255.0).astype(np.uint8)
    return Image.fromarray(arr, mode="RGBA")


def _glow_sprite(size: Tuple[int, int], color: str, alpha: float, power: float = 2.0) -> Image.Image:
    sw = max(8, int(size[0]))
    sh = max(8, int(size[1]))
    # Generate/cache at a modest fixed resolution, resize per frame (cheap).
    base = _radial_glow(256, color, power)
    sp = base.resize((sw, sh), Image.Resampling.BILINEAR)
    if alpha < 0.995:
        sp = sp.copy()
        sp.putalpha(sp.getchannel("A").point(lambda v: int(v * alpha)))
    return sp


def _scale_rgb(im: Image.Image, factor: float) -> Image.Image:
    r, g, b, a = im.split()
    lut = [min(255, max(0, int(i * factor))) for i in range(256)]
    return Image.merge("RGBA", (r.point(lut), g.point(lut), b.point(lut), a))


def _scale_alpha(im: Image.Image, factor: float) -> Image.Image:
    a = im.getchannel("A").point(lambda v: min(255, int(v * factor)))
    out = im.copy()
    out.putalpha(a)
    return out


# ------------------------------------------------------------------ emblems & textures
@lru_cache(maxsize=32)
def _metal_gradient(w: int, h: int, seed: float = 0.0) -> np.ndarray:
    """Multi-stop champagne metal gradient (NumPy, cached)."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = (xx / max(1, w - 1) * 0.62 + yy / max(1, h - 1) * 0.38 + seed) % 1.0
    out = np.zeros((h, w, 3), dtype=np.float32)
    stops = _GOLD_STOPS
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        m = (t >= p0) & (t <= p1)
        if not m.any():
            continue
        local = (t[m] - p0) / max(1e-6, p1 - p0)
        out[m] = np.array(c0, dtype=np.float32) * (1.0 - local[:, None]) + \
                 np.array(c1, dtype=np.float32) * local[:, None]
    return out


def _gold_rgba(w: int, h: int, mask: Image.Image, seed: float) -> Image.Image:
    grad = _metal_gradient(w, h, seed)
    im = Image.fromarray(np.clip(grad, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    im.putalpha(mask)
    return im


@lru_cache(maxsize=48)
def _rounded_mask(w: int, h: int, rad: int) -> Image.Image:
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius=rad, fill=255)
    return m


def _draw_emblem_mask(md: ImageDraw.ImageDraw, kind: str, cx: float, cy: float, r: float):
    lw = max(2, int(r * 0.09))
    thin = max(1, int(r * 0.030))
    for mult, val, wd in ((1.20, 72, thin), (1.04, 120, thin + 1), (0.88, 82, thin)):
        md.ellipse((cx - r * mult, cy - r * mult, cx + r * mult, cy + r * mult), outline=val, width=wd)
    for k in range(24):
        ang = k * math.pi / 12.0
        r0 = r * (0.96 if k % 3 else 0.90)
        r1 = r * (1.16 if k % 4 == 0 else 1.08)
        md.line([(cx + math.cos(ang) * r0, cy + math.sin(ang) * r0),
                 (cx + math.cos(ang) * r1, cy + math.sin(ang) * r1)],
                fill=170 if k % 4 == 0 else 95, width=thin)
    if kind == "triangle":
        pts = [(cx, cy - r * 0.88), (cx - r * 0.80, cy + r * 0.60), (cx + r * 0.80, cy + r * 0.60)]
        md.polygon(pts, fill=70)
        md.polygon([pts[0], pts[1], (cx, cy + r * 0.30)], fill=205)
        md.polygon([pts[0], (cx, cy + r * 0.30), pts[2]], fill=120)
        md.line(pts + [pts[0]], fill=255, width=lw)
        inner = [(cx, cy - r * 0.42), (cx - r * 0.36, cy + r * 0.28), (cx + r * 0.36, cy + r * 0.28)]
        md.line(inner + [inner[0]], fill=215, width=max(1, thin * 2))
        for px, py in pts:
            md.ellipse((px - lw * 1.5, py - lw * 1.5, px + lw * 1.5, py + lw * 1.5), fill=245)
    elif kind == "split":
        fork = (cx, cy + r * 0.05)
        md.line([(cx, cy + r * 0.78), fork], fill=230, width=lw * 2)
        md.line([fork, (cx - r * 0.62, cy - r * 0.52)], fill=225, width=lw * 2)
        md.line([fork, (cx + r * 0.62, cy - r * 0.52)], fill=165, width=lw * 2)
        md.polygon([fork, (cx - r * 0.62, cy - r * 0.52), (cx - r * 0.20, cy - r * 0.18)], fill=150)
        md.polygon([fork, (cx + r * 0.16, cy - r * 0.22), (cx + r * 0.62, cy - r * 0.52)], fill=95)
        for sgn in (-1, 1):
            tx, ty = cx + sgn * r * 0.62, cy - r * 0.52
            md.polygon([(tx, ty), (tx - sgn * r * 0.18, ty - r * 0.16),
                        (tx - sgn * r * 0.06, ty + r * 0.18)], fill=255)
        md.ellipse((cx - lw * 1.6, cy + r * 0.72 - lw * 1.6,
                    cx + lw * 1.6, cy + r * 0.72 + lw * 1.6), fill=255)
    elif kind == "nodes":
        off = r * 0.54
        md.line([(cx - off, cy), (cx + off, cy)], fill=235, width=lw)
        for sgn in (-1, 1):
            px = cx + sgn * off
            rr = r * 0.36
            md.ellipse((px - rr, cy - rr, px + rr, cy + rr), outline=240, width=lw)
            md.ellipse((px - rr * 0.55, cy - rr * 0.55, px + rr * 0.55, cy + rr * 0.55), fill=195)
            md.ellipse((px - rr * 0.22, cy - rr * 0.22, px + rr * 0.22, cy + rr * 0.22), fill=80)
        md.polygon([(cx, cy - r * 0.18), (cx + r * 0.16, cy), (cx, cy + r * 0.18), (cx - r * 0.16, cy)], fill=255)
    elif kind == "shield":
        pts = [(cx, cy - r * 0.80), (cx + r * 0.58, cy - r * 0.50), (cx + r * 0.50, cy + r * 0.20),
               (cx, cy + r * 0.86), (cx - r * 0.50, cy + r * 0.20), (cx - r * 0.58, cy - r * 0.50)]
        md.polygon(pts, fill=95)
        md.polygon([pts[0], pts[5], pts[4], pts[3]], fill=185)
        md.line(pts + [pts[0]], fill=255, width=lw)
        md.line([(cx, cy - r * 0.68), (cx, cy + r * 0.70)], fill=235, width=thin * 2)
        md.line([(cx - r * 0.26, cy - r * 0.05), (cx, cy + r * 0.26), (cx + r * 0.26, cy - r * 0.05)],
                fill=245, width=lw)
    else:  # eye
        md.polygon([(cx - r * 0.85, cy), (cx, cy - r * 0.46), (cx + r * 0.85, cy), (cx, cy + r * 0.46)], fill=85)
        md.line([(cx - r * 0.85, cy), (cx, cy - r * 0.46), (cx + r * 0.85, cy),
                 (cx, cy + r * 0.46), (cx - r * 0.85, cy)], fill=255, width=lw)
        md.ellipse((cx - r * 0.42, cy - r * 0.42, cx + r * 0.42, cy + r * 0.42), outline=240, width=lw)
        md.ellipse((cx - r * 0.24, cy - r * 0.24, cx + r * 0.24, cy + r * 0.24), fill=195)
        md.polygon([(cx, cy - r * 0.30), (cx + r * 0.22, cy), (cx, cy + r * 0.30), (cx - r * 0.22, cy)], fill=70)
        md.ellipse((cx - r * 0.08, cy - r * 0.08, cx + r * 0.08, cy + r * 0.08), fill=255)


def _base_card_array(w: int, h: int, seed: int, top_rgb, bot_rgb, glow_rgb, glow_amt: float) -> Image.Image:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn, yn = xx / max(1, w - 1), yy / max(1, h - 1)
    base = np.array(top_rgb, np.float32)[None, None, :] * (1.0 - yn[..., None]) + \
           np.array(bot_rgb, np.float32)[None, None, :] * yn[..., None]
    glow = np.exp(-(((xn - 0.5) / 0.42) ** 2 + ((yn - 0.44) / 0.34) ** 2) * 1.6) * glow_amt
    base += np.array(glow_rgb, np.float32)[None, None, :] * glow[..., None]
    r2 = (xn - 0.5) ** 2 * 1.25 + (yn - 0.5) ** 2 * 0.90
    base *= (1.0 - 0.36 * np.clip(r2 - 0.08, 0.0, 1.0))[..., None]
    rng = np.random.default_rng(seed)
    base += rng.normal(0.0, 3.6, (h, w, 1)).astype(np.float32)
    base += rng.normal(0.0, 2.0, (h, 1, 1)).astype(np.float32)
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


def _add_lattice(face: Image.Image, accent: str, w: int, h: int, alpha: int = 11):
    pat = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pat)
    step = max(14, int(w * 0.095))
    pcol = tuple(int(v) for v in (np.array(_hex_rgb(accent)) * 0.65).astype(int)) + (alpha,)
    for x0 in range(-h, w + h, step):
        pd.line([(x0, 0), (x0 + h, h)], fill=pcol, width=1)
        pd.line([(x0 + h, 0), (x0, h)], fill=pcol, width=1)
    face.alpha_composite(pat)


@lru_cache(maxsize=24)
def _face_full(code: str, name: str, icon: str, accent: str, w: int, h: int):
    digits = "".join(ch for ch in code if ch.isdigit())
    idx = int(digits or 0) % len(_CARD_MOODS)
    mood = np.array(_hex_rgb(_CARD_MOODS[idx]), np.float32)
    top = np.array((18, 20, 30), np.float32) + mood * 0.30
    bot = np.array((5, 6, 12), np.float32)
    face = _base_card_array(w, h, 12345 + idx * 97, top, bot, mood, 0.55)
    acc = np.array(_hex_rgb(accent), np.float32)
    ar = np.asarray(face, np.float32).copy()
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn, yn = xx / max(1, w - 1), yy / max(1, h - 1)
    ar[..., :3] += acc[None, None, :] * (np.exp(-(((xn - 0.5) / 0.27) ** 2 + ((yn - 0.43) / 0.27) ** 2) * 3.0) * 0.10)[..., None]
    face = Image.fromarray(np.clip(ar, 0, 255).astype(np.uint8), "RGBA")
    _add_lattice(face, accent, w, h)
    bd = ImageDraw.Draw(face)
    rad = max(6, int(min(w, h) * 0.055))
    inset = int(w * 0.042)
    bd.rounded_rectangle((inset, inset, w - inset, h - inset), radius=max(3, rad - inset // 2),
                         outline=(0, 0, 0, 150), width=max(1, int(w * 0.010)))
    spot = _radial_glow(max(8, int(w * 0.92)), accent, 2.0)
    spot = _scale_alpha(spot, 0.22)
    face.alpha_composite(spot, ((w - spot.width) // 2, int(h * 0.43) - spot.height // 2))
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    bw = max(2, int(w * 0.020))
    md.rounded_rectangle((1, 1, w - 2, h - 2), radius=rad, outline=255, width=bw)
    m = max(4, int(w * 0.055))
    md.rounded_rectangle((m, m, w - m, h - m), radius=max(3, rad - m // 3),
                         outline=170, width=max(1, int(w * 0.006)))
    cut = int(w * 0.070)
    for cx0, cy0, sx, sy in ((m, m, 1, 1), (w - m, m, -1, 1),
                              (w - m, h - m, -1, -1), (m, h - m, 1, -1)):
        md.line([(cx0 + sx * cut, cy0), (cx0 + sx * cut, cy0 + sy * cut * 0.35),
                 (cx0 + sx * cut * 0.35, cy0 + sy * cut), (cx0, cy0 + sy * cut)],
                fill=230, width=max(1, int(w * 0.007)))
        dcx, dcy, dr = cx0 + sx * cut * 0.55, cy0 + sy * cut * 0.55, max(2, int(w * 0.014))
        md.polygon([(dcx, dcy - dr), (dcx + dr, dcy), (dcx, dcy + dr), (dcx - dr, dcy)], fill=220)
    for side in (0, 1):
        xs = m + int(w * 0.024) if side == 0 else w - m - int(w * 0.024)
        for k in range(11):
            ytic = int(h * (0.25 + 0.044 * k))
            ln = int(w * (0.034 if k % 3 == 0 else 0.020))
            x2 = xs + (ln if side == 0 else -ln)
            md.line([(xs, ytic), (x2, ytic)], fill=235 if k % 3 == 0 else 150,
                    width=max(1, int(w * 0.006)))
    fc = get_font(max(10, int(w * 0.092)), bold=True)
    txt = f"CASE {code}"
    bb = md.textbbox((0, 0), txt, font=fc)
    md.text(((w - (bb[2] - bb[0])) // 2 - bb[0], int(h * 0.075) - bb[1]), txt, font=fc, fill=245)
    try:
        ft = get_font(max(8, int(w * 0.04)), bold=False)
        ti = Image.new("L", (max(10, int(w * 0.5)), max(10, int(w * 0.09))), 0)
        ImageDraw.Draw(ti).text((0, 0), f"ARCH. {code}", font=ft, fill=200)
        bb2 = ti.getbbox()
        if bb2:
            ti = ti.crop(bb2).rotate(90, expand=True)
            mask.paste(ti, (int(w * 0.085), int(h * 0.80)), ti)
    except Exception:
        pass
    _draw_emblem_mask(md, icon, w * 0.5, h * 0.43, w * 0.215)
    yd = int(h * 0.705)
    md.line([(w * 0.18, yd), (w * 0.42, yd)], fill=200, width=max(1, int(w * 0.007)))
    md.line([(w * 0.58, yd), (w * 0.82, yd)], fill=200, width=max(1, int(w * 0.007)))
    dr = max(2, int(w * 0.020))
    md.polygon([(w * 0.5, yd - dr), (w * 0.5 + dr, yd), (w * 0.5, yd + dr), (w * 0.5 - dr, yd)], fill=255)
    fn = get_font(max(12, int(w * 0.150)), bold=True)
    bbn = md.textbbox((0, 0), name, font=fn)
    md.text(((w - (bbn[2] - bbn[0])) // 2 - bbn[0], int(h * 0.752) - bbn[1]), name, font=fn, fill=255)
    face.alpha_composite(_gold_rgba(w, h, mask, 0.13 * idx + 0.07))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.paste(face, (0, 0), _rounded_mask(w, h, rad))
    return out, mask


@lru_cache(maxsize=160)
def _face_tex(code: str, name: str, icon: str, accent: str, mode: str, w: int, h: int) -> Image.Image:
    full, _ = _face_full(code, name, icon, accent, w, h)
    factor = _MODES.get(mode, 1.0)
    out = full if abs(factor - 1.0) < 1e-3 else _scale_rgb(full, factor)
    if mode == "blur":
        out = out.filter(ImageFilter.GaussianBlur(max(2, int(w * 0.018))))
    return out


@lru_cache(maxsize=48)
def _face_mask(code: str, name: str, icon: str, accent: str, w: int, h: int) -> Image.Image:
    return _face_full(code, name, icon, accent, w, h)[1]


@lru_cache(maxsize=8)
def _back_full(accent: str, w: int, h: int):
    top = np.array((14, 18, 32), np.float32)
    bot = np.array((4, 6, 14), np.float32)
    accent_rgb = np.array(_hex_rgb(accent), np.float32)
    back = _base_card_array(w, h, 771 + 13 * w, top, bot, accent_rgb * 0.35, 0.42)
    _add_lattice(back, "#b8a06a", w, h, alpha=10)
    rad = max(6, int(min(w, h) * 0.055))
    bd = ImageDraw.Draw(back)
    inset = int(w * 0.042)
    bd.rounded_rectangle((inset, inset, w - inset, h - inset), radius=max(3, rad - inset // 2),
                         outline=(0, 0, 0, 165), width=max(1, int(w * 0.010)))
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    lw = max(2, int(w * 0.014))
    thin = max(1, int(w * 0.006))
    bw = max(2, int(w * 0.020))
    md.rounded_rectangle((1, 1, w - 2, h - 2), radius=rad, outline=255, width=bw)
    m = max(4, int(w * 0.055))
    md.rounded_rectangle((m, m, w - m, h - m), radius=max(3, rad - m // 3), outline=190,
                         width=max(1, int(w * 0.007)))
    cut = int(w * 0.070)
    for cx0, cy0, sx, sy in ((m, m, 1, 1), (w - m, m, -1, 1),
                              (w - m, h - m, -1, -1), (m, h - m, 1, -1)):
        md.line([(cx0 + sx * cut, cy0), (cx0 + sx * cut, cy0 + sy * cut * 0.35),
                 (cx0 + sx * cut * 0.35, cy0 + sy * cut), (cx0, cy0 + sy * cut)],
                fill=230, width=max(1, int(w * 0.007)))
        dcx, dcy, dr = cx0 + sx * cut * 0.55, cy0 + sy * cut * 0.55, max(2, int(w * 0.014))
        md.polygon([(dcx, dcy - dr), (dcx + dr, dcy), (dcx, dcy + dr), (dcx - dr, dcy)], fill=230)
    cx, cy, rw = w * 0.5, h * 0.5, w * 0.32
    for mult, val, wd in ((1.06, 150, thin), (0.90, 205, lw), (0.70, 130, thin)):
        md.ellipse((cx - rw * mult, cy - rw * mult, cx + rw * mult, cy + rw * mult),
                   outline=val, width=wd)
    for k in range(48):
        ang = k * math.pi / 24.0
        r0, r1 = rw * 1.07, rw * (1.18 if k % 4 == 0 else 1.12)
        md.line([(cx + math.cos(ang) * r0, cy + math.sin(ang) * r0),
                 (cx + math.cos(ang) * r1, cy + math.sin(ang) * r1)],
                fill=220 if k % 4 == 0 else 100, width=thin)
    top_apex, bot_apex = (cx, cy - h * 0.34), (cx, cy + h * 0.34)
    lp, rp = (cx - w * 0.22, cy), (cx + w * 0.22, cy)
    md.polygon([top_apex, lp, rp], fill=60)
    md.polygon([top_apex, lp, (cx, cy)], fill=165)
    md.polygon([top_apex, rp, (cx, cy)], fill=95)
    md.polygon([bot_apex, lp, rp], fill=60)
    md.polygon([bot_apex, lp, (cx, cy)], fill=95)
    md.polygon([bot_apex, rp, (cx, cy)], fill=165)
    md.line([top_apex, lp, bot_apex, rp, top_apex], fill=240, width=lw)
    md.polygon([(cx, cy - rw * 0.26), (cx + rw * 0.20, cy),
                (cx, cy + rw * 0.26), (cx - rw * 0.20, cy)], fill=235)
    md.polygon([(cx, cy - rw * 0.14), (cx + rw * 0.11, cy),
                (cx, cy + rw * 0.14), (cx - rw * 0.11, cy)], fill=70)
    md.polygon([(cx, cy - rw * 0.07), (cx + rw * 0.055, cy),
                (cx, cy + rw * 0.07), (cx - rw * 0.055, cy)], fill=255)
    for sgn in (-1, 1):
        tx = cx + sgn * rw * 1.50
        md.line([(cx + sgn * rw * 0.62, cy), (tx, cy)], fill=200, width=lw)
        md.polygon([(tx, cy), (tx - sgn * rw * 0.18, cy - rw * 0.08),
                    (tx - sgn * rw * 0.18, cy + rw * 0.08)], fill=255)
    for k in range(16):
        ang = k * math.pi / 8.0
        rr = rw * (0.82 if k % 2 else 1.24)
        px, py = cx + math.cos(ang) * rr, cy + math.sin(ang) * rr
        dr = max(1, int(w * 0.010))
        md.ellipse((px - dr, py - dr, px + dr, py + dr), fill=190 if k % 2 else 235)
    for sgn in (-1, 1):
        md.arc((cx - rw * 1.42, cy - h * 0.10 + sgn * 0.16 * h, cx + rw * 1.42, cy + h * 0.10 + sgn * 0.16 * h),
               0 if sgn > 0 else 180, 180 if sgn > 0 else 360, fill=120, width=max(1, thin))
    back.alpha_composite(_gold_rgba(w, h, mask, 0.31))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.paste(back, (0, 0), _rounded_mask(w, h, rad))
    return out, mask


@lru_cache(maxsize=64)
def _back_tex(accent: str, mode: str, w: int, h: int) -> Image.Image:
    full, _ = _back_full(accent, w, h)
    factor = _MODES.get(mode, 1.0)
    out = full if abs(factor - 1.0) < 1e-3 else _scale_rgb(full, factor)
    if mode == "blur":
        out = out.filter(ImageFilter.GaussianBlur(max(2, int(w * 0.018))))
    return out


@lru_cache(maxsize=16)
def _back_mask(accent: str, w: int, h: int) -> Image.Image:
    return _back_full(accent, w, h)[1]


@lru_cache(maxsize=8)
def _shadow_tex(w: int, h: int) -> Image.Image:
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rad = max(4, int(min(w, h) * 0.075))
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=rad, fill=(0, 0, 0, 255))
    return im.filter(ImageFilter.GaussianBlur(max(1, int(min(w, h) * 0.09))))


# ------------------------------------------------------------------ timeline / sfx
def _fx_window(film, shot, spec):
    f0 = film.t(spec["from"]) if "from" in spec else shot.f0
    f1 = film.t(spec["to"]) if "to" in spec else shot.f1
    return f0, f1


def _anchor_frame(film, f0, f1, spec) -> Optional[int]:
    if film is None:
        return None
    cue = spec.get("anchor_cue", "reveal")
    f = (getattr(film, "cue_frames", {}) or {}).get(cue)
    if f is None:
        return None
    return f if f0 <= f < f1 else None


def _selected_index(spec, n: int) -> int:
    import hashlib
    if "selected_index" in spec:
        v = spec.get("selected_index")
    else:
        v = spec.get("selected", "auto")
    if v in (None, "auto", "random"):
        seed = str(spec.get("title") or spec.get("prompt") or spec.get("label") or "")
        h = int(hashlib.md5(seed.encode("utf-8")).hexdigest()[:8], 16)
        return h % n
    try:
        return int(v) % n
    except (TypeError, ValueError):
        return n // 2


def _timeline(dur: float, fps: float, n: int, anchor_f: Optional[int], f0: int) -> Dict[str, Any]:
    """Compact timeline; stage 1/2/3 are scaled to the pre-anchor window."""
    dur = max(1.0 / max(fps, 1), dur)
    A = 0.75
    if anchor_f is not None:
        rel = (anchor_f - f0) / max(fps, 1)
        if 0.25 * dur <= rel <= 0.93 * dur:
            A = rel / dur
    pre = dur * A
    scale = pre / sum(_DEFAULT_STAGE_SECONDS)
    s1, s2, s3 = (x * scale for x in _DEFAULT_STAGE_SECONDS)
    s4 = dur - pre
    b1, b2, b3 = s1, s1 + s2, s1 + s2 + s3
    b4 = b3
    split_end = b1 * 0.30
    riffle_start = b1 * 0.33
    riffle_end = b1 * 0.76
    riffle_len = max(0.0, riffle_end - riffle_start)
    stagger = min(0.035, max(0.025, _RIFFLE_STAGGER * (riffle_len / 0.35 if riffle_len else 1.0)))
    riffle_ins = max(0.05, riffle_len - stagger * (_DECK_COUNT - 1)) if riffle_len else 0.0
    if n <= 1:
        interval, flight = 0.0, min(0.90, max(0.20, s2 * 0.55))
        launches, lands = [b1], [b1 + flight]
    else:
        interval = _LAUNCH_INTERVAL
        flight = s2 - interval * (n - 1) - 0.10
        if flight < 0.22:
            flight = 0.22
            interval = max(0.025, (s2 - 0.10 - flight) / (n - 1))
        launches = [b1 + i * interval for i in range(n)]
        lands = [x + flight for x in launches]
    return dict(dur=dur, A=A, pre=pre, s1=s1, s2=s2, s3=s3, s4=s4,
                b1=b1, b2=b2, b3=b3, b4=b4,
                split_end=split_end, riffle_start=riffle_start, riffle_end=riffle_end,
                riffle_stagger=stagger, riffle_ins=riffle_ins,
                interval=interval, flight=flight, launches=launches, lands=lands)


def _roulette_schedule(n: int, t3: float, t4: float, sel: int, fps: float) -> List[Tuple[float, int]]:
    """Transitions starting at t3 and ending exactly at t4 on ``sel``; intervals grow geometrically."""
    dur = max(1.0 / max(fps, 1), t4 - t3)
    base = 0.055
    m = max(2, min(28, int(round(dur / 0.13))))
    def gsum(r: float, mm: int) -> float:
        if abs(r - 1.0) < 1e-6:
            return base * mm
        return base * (r ** mm - 1.0) / (r - 1.0)
    if gsum(1.0001, m) >= dur:
        dts = [dur / m] * m
    else:
        lo, hi = 1.0001, 2.6
        for _ in range(48):
            mid = (lo + hi) * 0.5
            if gsum(mid, m) < dur:
                lo = mid
            else:
                hi = mid
        raw = [base * (hi ** i) for i in range(m)]
        sc = dur / sum(raw)
        dts = [v * sc for v in raw]
    dts[-1] += dur - sum(dts)
    times: List[float] = []
    acc = 0.0
    for d in dts:
        acc += d
        times.append(t3 + acc)
    times[-1] = t4
    if n <= 1:
        seq = [0] * (m + 1)
    else:
        others = [i for i in range(n) if i != sel] or [0]
        seq = []
        last = None
        for k in range(m):
            choices = [i for i in others if i != last] or others
            pick = choices[(k * 5 + 3 + sel) % len(choices)]
            seq.append(pick)
            last = pick
        seq.append(sel)
    trans: List[Tuple[float, int]] = [(t3, seq[0])]
    for k, tm in enumerate(times):
        trans.append((tm, seq[k + 1]))
    return trans


def _active_at(trans: List[Tuple[float, int]], t: float) -> Tuple[int, float, int]:
    cur_i, cur_t = trans[0][1], trans[0][0]
    ord_i = 0
    for k, (tm, idx) in enumerate(trans):
        if tm <= t + 1e-9:
            cur_i, cur_t, ord_i = idx, tm, k
        else:
            break
    return cur_i, max(0.0, t - cur_t), ord_i


def _sfx_events(film, shot, spec):
    """Tight stage-aligned foley; final roulette hit shares the anchor frame with the impact."""
    f0, f1 = _fx_window(film, shot, spec)
    fps = film.fps
    cards = spec.get("cards", _DEFAULT_CARDS) or _DEFAULT_CARDS
    n = max(1, len(cards))
    sel = _selected_index(spec, n)
    anchor_f = _anchor_frame(film, f0, f1, spec)
    tl = _timeline((f1 - f0) / fps, fps, n, anchor_f, f0)
    trans = _roulette_schedule(n, tl["b2"], tl["b3"], sel, fps)
    cue = shot.spec.get("id", "card_draw") if not isinstance(shot, str) else shot
    out: List[Dict[str, Any]] = []

    def add(t: float, sound: str, db: float, pan: float = 0.0, pitch: float = 1.0, level=None):
        fr = int(round(f0 + t * fps))
        if not (f0 <= fr < f1):
            return
        out.append(dict(frame=fr, sound=sound, db=db, pan=max(-1.0, min(1.0, pan)),
                        pitch=pitch, level=level, cue=cue))

    # Stage 1: split shuffle + tight waterfall riffle
    add(tl["b1"] * 0.04, "shuffle", 3.2, -0.10, 1.04)
    add(tl["riffle_start"], "riffle", 4.5, 0.0, 1.02)

    # Stage 2: swish on launch + snap on landing only
    mid = (n - 1) / 2.0
    for i in range(n):
        off = i - mid
        pan = max(-0.7, min(0.7, off / max(1.0, mid) * 0.55))
        add(tl["launches"][i], "swish", 4.8, pan, 1.08 + 0.05 * i)
        add(tl["lands"][i], "snap", 4.2, pan, 0.94 + 0.04 * i)

    # Stage 3: decelerating ticks, ascending pitch
    jumps = [tm for tm, _ in trans if tm < tl["b3"] - 1e-4]
    total = max(1, len(jumps))
    for k, tm in enumerate(jumps):
        progress = k / total
        sound = "tick" if progress < 0.70 else "ping"
        add(tm, sound, 2.2 + 2.2 * progress, 0.0, 0.86 + 0.60 * progress)

    # Stage 4: final hit is exactly on the anchor
    add(tl["b4"], "ping", 4.8, 0.0, 1.50)
    add(tl["b4"], "thud", 9.0, 0.0, 0.74)
    add(tl["b4"], "chime_impact", 7.5, 0.0, 1.0)
    return out


# ------------------------------------------------------------------ stage helpers
def _fan_pose(i: int, n: int, sc: float) -> Dict[str, float]:
    mid = (n - 1) / 2.0
    off = i - mid
    return dict(
        x=off * 250.0 * sc,
        y=(abs(off) * 26.0 - 6.0) * sc,
        z=(40.0 * abs(off) - 20.0) * sc,
        rx=0.04 * off,
        ry=off * 0.10,
        rz=-off * 0.045,
        sx=1.0, sy=1.0,
    )


def _flight_pose(i: int, e: float, n: int, sc: float, w: int, h: int, tl: Dict[str, Any]) -> Dict[str, float]:
    e = _clamp(e)
    fan = _fan_pose(i, n, sc)
    mid = (n - 1) / 2.0
    off = i - mid
    p0x, p0y = 0.0, (h * 0.64 - h * 0.5)
    p2x, p2y = fan["x"], fan["y"]
    p1x = (p0x + p2x) * 0.5 + off * 26.0 * sc
    p1y = min(p0y, p2y) - (240.0 - abs(off) * 22.0) * sc
    ee = _ease_in_out(e)
    x = (1 - ee) ** 2 * p0x + 2 * (1 - ee) * ee * p1x + ee * ee * p2x
    y = (1 - ee) ** 2 * p0y + 2 * (1 - ee) * ee * p1y + ee * ee * p2y
    z = (240.0 * (1 - ee)) + (-150.0 * math.sin(math.pi * ee)) + fan["z"] * ee
    ry = math.pi * (1 - ee) + 0.12 * math.sin(math.pi * ee)
    rx = 0.32 * math.sin(math.pi * ee) + fan["rx"] * ee
    rz = 0.15 * math.sin(math.pi * ee) + fan["rz"] * ee
    sy = 1.0 + 0.16 * math.sin(math.pi * ee) * (1.0 - 0.45 * e)
    sx = 1.0 - 0.07 * math.sin(math.pi * ee)
    return dict(x=x, y=y, z=z, rx=rx, ry=ry, rz=rz, sx=sx, sy=sy)


def _settle_pose(base: Dict[str, float], tau: float, sc: float) -> Dict[str, float]:
    if tau <= 0:
        return base
    p = dict(base)
    k = math.exp(-tau * 13.0)
    overshoot = 0.10 * k * math.sin(tau * 27.0)
    p["sx"] = base.get("sx", 1.0) * (1.0 + overshoot)
    p["sy"] = base.get("sy", 1.0) * (1.0 + overshoot)
    p["rz"] = base.get("rz", 0.0) + 0.06 * k * math.sin(tau * 24.0)
    return p


def _draw_shadow(canvas: Image.Image, pose: Dict[str, float], cw: float, ch: float, f: float,
                 w: int, h: int, sc: float, alpha: float = 0.62, inward: float = 0.0):
    if alpha <= 0.02:
        return
    sh_tex = _shadow_tex(int(cw), int(ch))
    pad = (sh_tex.width - int(cw)) * 0.5
    shadow_pose = dict(pose)
    shadow_pose["x"] = pose.get("x", 0) + inward * 7.0 * sc
    shadow_pose["y"] = pose.get("y", 0) + 12.0 * sc
    shadow_pose["z"] = pose.get("z", 0) + 40.0 * sc
    quad, _ = _project(shadow_pose, cw + pad * 2, ch + pad * 2, f, w, h)
    warped = _warp_texture(sh_tex, quad, (w, h), mirror=False, opacity=alpha)
    if warped is not None:
        x0 = max(0, int(math.floor(quad[:, 0].min())) - 2)
        y0 = max(0, int(math.floor(quad[:, 1].min())) - 2)
        canvas.alpha_composite(warped, (x0, y0))


@lru_cache(maxsize=8)
def _sheen_grid(w: int, h: int) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return (xx / max(1, w) * 0.62 + yy / max(1, h) * 0.38).astype(np.float32)


def _foil_sheen(tex: Image.Image, foil_mask: Image.Image, pos: float,
                color: Tuple[int, int, int] = (255, 246, 220), strength: float = 1.0,
                sharp: bool = True) -> Image.Image:
    """UV-space hot-foil sheen, clipped strictly to the gold foil mask."""
    if strength <= 0.02:
        return tex
    w, h = tex.size
    tgrid = _sheen_grid(w, h)
    cx = -0.25 + 1.55 * pos
    bw = 0.12 if sharp else 0.20
    band = np.exp(-((tgrid - cx) / max(0.02, bw)) ** 2 * 2.5) * 0.55
    core = np.exp(-((tgrid - cx - 0.045) / max(0.010, bw * 0.16)) ** 2)
    m = np.asarray(foil_mask, dtype=np.float32) * (1.0 / 255.0)
    a = np.clip((band + core) * m * strength, 0.0, 1.0)
    arr = np.empty((h, w, 4), dtype=np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = color
    arr[..., 3] = (a * 215.0).astype(np.uint8)
    return Image.alpha_composite(tex, Image.fromarray(arr, "RGBA"))


def _draw_card(canvas: Image.Image, tex: Image.Image, quad: np.ndarray, nz: float, mirror: bool,
               w: int, h: int, sc: float, opacity: float = 1.0, outline: bool = True):
    if opacity <= 0.02:
        return
    warped = _warp_texture(tex, quad, (w, h), mirror=mirror, opacity=opacity)
    if warped is None:
        return
    x0 = max(0, int(math.floor(quad[:, 0].min())) - 2)
    y0 = max(0, int(math.floor(quad[:, 1].min())) - 2)
    canvas.alpha_composite(warped, (x0, y0))
    if outline and abs(nz) < 0.14:
        a = 1.0 - abs(nz) / 0.14
        col = (255, 238, 196, int(200 * a * opacity))
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        pts = [tuple(map(float, p)) for p in quad]
        od.line(pts + [pts[0]], fill=col, width=max(1, int(2.2 * sc)))
        canvas.alpha_composite(ov)


def _draw_rings(overlay: Image.Image, w: int, h: int, sc: float, accent: str, alpha: float, spin: float,
                cx: float, cy: float, radii: Tuple[float, float, float], dim: float = 1.0):
    if alpha <= 0.01:
        return
    d = ImageDraw.Draw(overlay)
    base_a = int(110 * alpha * dim)
    for idx, rr in enumerate(radii):
        al = int(base_a * (0.55 if idx != 1 else 0.9))
        d.ellipse((cx - rr, cy - rr * 0.92, cx + rr, cy + rr * 0.92),
                  outline=_hex(accent, al), width=max(1, int(1.5 * sc)))
        n_ticks = 24 if idx == 1 else 12
        for k in range(n_ticks):
            ang = spin * (1.0 if idx != 2 else -0.7) + k * (2 * math.pi / n_ticks)
            r0 = rr * 0.985
            r1 = rr * (1.035 if k % 3 else 1.055)
            d.line([(cx + math.cos(ang) * r0, cy + math.sin(ang) * r0 * 0.92),
                    (cx + math.cos(ang) * r1, cy + math.sin(ang) * r1 * 0.92)],
                   fill=_hex(accent, int(al * 0.9)), width=max(1, int(1.2 * sc)))


@lru_cache(maxsize=256)
def _text_metrics(text: str, size: int, bold: bool):
    font = get_font(int(size), bold=bold)
    probe = ImageDraw.Draw(Image.new("L", (8, 8)))
    bb = probe.textbbox((0, 0), text, font=font)
    return font, (int(bb[0]), int(bb[1]), int(bb[2]), int(bb[3]))


@lru_cache(maxsize=64)
def _fit_title(text: str, max_w: int, base_size: int, bold: bool = True):
    size = max(12, int(base_size))
    while size > 20:
        font, bb = _text_metrics(text, size, bold)
        if bb[2] - bb[0] <= max_w:
            return size, font, bb
        size -= 2
    font, bb = _text_metrics(text, max(12, size), bold)
    return max(12, size), font, bb


# ------------------------------------------------------------------ main FX
def dossier_cards(ctx, f, spec):
    """Beat Story FX (phase='post'): 5s high-fidelity tarot dossier draw."""
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return

    w, h = ctx.im.size
    sc = w / 1920.0
    fps = max(1, ctx.fps)
    film = getattr(ctx, "film", None)
    cards: List[Any] = spec.get("cards", _DEFAULT_CARDS) or _DEFAULT_CARDS
    n = max(1, len(cards))
    sel = _selected_index(spec, n)
    accent = spec.get("accent", "#f4c95d")
    prompt = spec.get("prompt", "")
    anchor_f = _anchor_frame(film, f0, f1, spec)
    dur = max(0.5, (f1 - f0) / fps)
    t = (f - f0) / fps
    tl = _timeline(dur, fps, n, anchor_f, f0)
    b1, b2, b3, b4 = tl["b1"], tl["b2"], tl["b3"], tl["b4"]
    s1, s2, s3, s4 = tl["s1"], tl["s2"], tl["s3"], tl["s4"]
    f_focal = _FOCAL * sc
    cw, ch = _CARD_W * sc, _CARD_H * sc
    cw_t, ch_t = max(8, int(round(cw * 2))), max(8, int(round(ch * 2)))
    cw_g, ch_g = max(6, int(round(cw))), max(6, int(round(ch)))

    stage = 1 if t < b1 else 2 if t < b2 else 3 if t < b3 else 4
    turns = _roulette_schedule(n, b2, b3, sel, fps) if stage >= 3 else []
    active, since = 0, 0.0
    if stage == 3 and turns:
        active, since, _ = _active_at(turns, t)

    icon_cycle = ("nodes", "split", "triangle", "shield", "eye")

    def card_meta(i: int):
        c = cards[i % len(cards)]
        if isinstance(c, dict):
            return (str(c.get("code", f"{i+1:02d}")), str(c.get("name", "")),
                    str(c.get("icon", icon_cycle[i % 5])))
        return f"{i+1:02d}", str(c), icon_cycle[i % 5]

    def draw_one(idx: int, pose: Dict[str, float], mode: str = "base", opacity: float = 1.0,
                 sheen=None, force_back: bool = False, shadow: bool = False,
                 shadow_alpha: float = 0.55, glow_alpha: float = 0.0, outline: bool = True):
        quad, nz = _project(pose, cw, ch, f_focal, w, h)
        is_back = force_back or (nz < 0.0)
        if is_back:
            tex = _back_tex(accent, mode, cw_t, ch_t)
            foil = _back_mask(accent, cw_t, ch_t)
        else:
            code, name, icon = card_meta(idx)
            tex = _face_tex(code, name, icon, accent, mode, cw_t, ch_t)
            foil = _face_mask(code, name, icon, accent, cw_t, ch_t)
        if sheen is not None:
            spos, sstr, ssharp = sheen
            if sstr > 0.02:
                tex = _foil_sheen(tex, foil, spos, (255, 246, 220), sstr, ssharp)
        if glow_alpha > 0.02:
            cxs = float(np.mean(quad[:, 0]))
            cys = float(np.mean(quad[:, 1]))
            gw, gh = max(32, int(cw * 2.6)), max(32, int(ch * 2.8))
            gl = _glow_sprite((gw, gh), accent, glow_alpha, 2.0)
            canvas.alpha_composite(gl, (max(0, int(cxs - gl.width * 0.5)),
                                        max(0, int(cys - gl.height * 0.5))))
        if shadow and opacity > 0.05:
            _draw_shadow(canvas, pose, cw, ch, f_focal, w, h, sc, alpha=shadow_alpha)
        _draw_card(canvas, tex, quad, nz, is_back and not force_back, w, h, sc,
                   opacity=opacity, outline=outline)

    def draw_ghost(idx: int, pose: Dict[str, float], opacity: float, force_back: bool = False):
        quad, nz = _project(pose, cw, ch, f_focal, w, h)
        is_back = force_back or (nz < 0.0)
        if is_back:
            tex = _back_tex(accent, "ghost", cw_g, ch_g)
        else:
            code, name, icon = card_meta(idx)
            tex = _face_tex(code, name, icon, accent, "ghost", cw_g, ch_g)
        _draw_card(canvas, tex, quad, nz, is_back and not force_back, w, h, sc,
                   opacity=opacity, outline=False)

    def draw_prompt(alpha: float):
        if not prompt or alpha <= 0.01:
            return
        size = max(14, int(34 * sc))
        font, bb = _text_metrics(prompt, size, False)
        tw = bb[2] - bb[0]
        py = h * 0.915 - (1.0 - _ease_out(_clamp(t / max(0.12, s1 * 0.18)))) * 14.0 * sc
        pov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        pd = ImageDraw.Draw(pov)
        px = (w - tw) * 0.5 - bb[0]
        pd.text((px + 2, py + 3), prompt, font=font, fill=(0, 0, 0, int(190 * alpha)))
        pd.text((px, py), prompt, font=font, fill=(242, 235, 220, int(245 * alpha)))
        canvas.alpha_composite(pov)

    # ---- background narrator, dynamic rim light, breathing/tracking/impact MESH
    if stage == 1:
        zoom = 1.0 + 0.05 * _ease_out(_clamp(t / max(b1, 1e-6)))
        state = 0
    elif stage == 2:
        zoom = 1.05 + 0.02 * _ease_in_out(_clamp((t - b1) / max(s2, 1e-6)))
        state = 0
    elif stage == 3:
        zoom, state = 1.07, 1
    else:
        zoom, state = 1.07, 2
    plate, rim_l, rim_r, occluder, matte = _bg_plate(w, h, int(round(zoom * 200.0)), state, accent)
    mid = (n - 1) / 2.0
    if stage == 1:
        head_norm = 0.0
    elif stage == 2:
        launched = [i for i, lt in enumerate(tl["launches"]) if t >= lt]
        head_norm = (((max(launched) - mid) / max(1e-6, mid)) * 0.65) if (launched and mid > 0) else 0.0
    elif stage == 3 and turns:
        head_norm = _head_follow_x(t, turns, n)
    else:
        head_norm = ((sel - mid) / max(1e-6, mid)) if (stage == 4 and mid > 0) else 0.0
    head_dx = 13.0 * sc * head_norm
    head_tilt = 0.026 * head_norm
    imp = ([(b1 * 0.84, 16.0 * sc)] + [(lt, 15.0 * sc) for lt in tl["launches"]] +
           [(b4, 22.0 * sc)])
    chest_dy = _impulses(t, imp)
    breath_dy = math.sin(2.0 * math.pi * t / 3.4) * 3.0 * sc
    wl = wr = 0.20
    if stage == 3:
        wl = 0.20 + 0.60 * max(0.0, -head_norm)
        wr = 0.20 + 0.60 * max(0.0, head_norm)
    elif stage == 4:
        tau = t - b4
        pulse = math.exp(-max(0.0, tau) / 0.075) if 0.0 <= tau < 0.6 else 0.0
        wl = 0.34 + 0.90 * pulse
        wr = 0.24 + 0.75 * pulse
    narr = _apply_rim(plate, rim_l, rim_r, wl, wr)
    narr = _deform_narrator(narr, w, h, head_dx, head_tilt, chest_dy, breath_dy)
    canvas = narr.copy()

    # golden rings behind the figure (occluded by the figure matte)
    ring_ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ring_alpha = 0.52 if stage <= 2 else (0.30 if stage == 3 else 0.24)
    _draw_rings(ring_ov, w, h, sc, accent, ring_alpha, t * 0.35, w * 0.5, h * 0.5,
                (300.0 * sc, 420.0 * sc, 545.0 * sc))
    ring_ov.putalpha(ImageChops.multiply(ring_ov.getchannel("A"), occluder))
    canvas.alpha_composite(ring_ov)

    # drifting ambient dust (+ riffle sparks)
    decor = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dd = ImageDraw.Draw(decor)
    for k in range(24):
        seed = k * 2.39996
        px = (0.12 + 0.76 * ((0.5 + 0.5 * math.sin(seed * 3.1 + t * 0.27)) % 1.0)) * w
        py = (0.08 + 0.82 * ((0.5 + 0.5 * math.sin(seed * 1.7 + t * 0.19 + 1.3)) % 1.0)) * h
        al = int(22 + 26 * (0.5 + 0.5 * math.sin(t * 1.4 + seed * 2.2)))
        rr = max(1, int(1.4 * sc)) if k % 4 else max(1, int(2.4 * sc))
        dd.ellipse((px - rr, py - rr, px + rr, py + rr), fill=(240, 210, 150, al))
    if stage == 1 and t >= tl["riffle_start"]:
        rp = _clamp((t - tl["riffle_start"]) / max(tl["riffle_end"] - tl["riffle_start"], 1e-6))
        if rp <= 1.25:
            for k in range(16):
                ang = k * 2.39996 + 0.7
                rad = (60.0 + 220.0 * rp * (0.5 + 0.5 * math.sin(k * 1.7 + 2.0))) * sc
                px = w * 0.5 + math.cos(ang) * rad * 1.6
                py = h * 0.68 + math.sin(ang) * rad * 0.7
                al = int(120 * (1.0 - 0.6 * min(1.0, rp)))
                dd.ellipse((px - 1.5 * sc, py - 1.5 * sc, px + 1.5 * sc, py + 1.5 * sc),
                           fill=(250, 220, 150, al))
    canvas.alpha_composite(decor)

    # ================= Stage 1: split + waterfall riffle + settle =================
    if stage == 1:
        p = _clamp(t / max(b1, 1e-6))
        split_e = _ease_out(_clamp(p / 0.30))
        deck_cy = (h * 0.67 - h * 0.5)
        nd = _DECK_COUNT
        left_ids = list(range(0, nd // 2))
        right_ids = list(range(nd // 2, nd))
        order = []
        li, ri, turn = len(left_ids) - 1, len(right_ids) - 1, 0
        while li >= 0 or ri >= 0:
            if turn % 2 == 0 and ri >= 0:
                order.append(right_ids[ri])
                ri -= 1
            elif li >= 0:
                order.append(left_ids[li])
                li -= 1
            else:
                break
            turn += 1
        pos_in_order = {j: k for k, j in enumerate(order)}
        settle = _ease_in(_clamp((p - 0.78) / 0.22)) if p > 0.78 else 0.0
        base_pose = dict(x=0.0, y=deck_cy, z=0.0, rx=-0.10, ry=0.06, rz=0.0, sx=0.82, sy=0.82)
        _draw_shadow(canvas, base_pose, cw, ch, f_focal, w, h, sc, alpha=0.42)
        deck_poses = []
        for j in range(nd):
            base = dict(x=0.0, y=deck_cy + j * 3.6 * sc, z=j * 10.0 * sc,
                        rx=-0.10, ry=0.06, rz=0.0, sx=0.82, sy=0.82)
            sign = -1.0 if j < nd // 2 else 1.0
            split = dict(base)
            split["x"] = base["x"] + sign * 98.0 * sc * split_e
            split["y"] = base["y"] - 18.0 * sc * split_e
            split["z"] = base["z"] - 35.0 * sc * split_e
            split["rz"] = base["rz"] + sign * 0.14 * split_e
            split["ry"] = base["ry"] + sign * 0.10 * split_e
            k = pos_in_order.get(j, j)
            s_j = tl["riffle_start"] + k * tl["riffle_stagger"]
            local = _clamp((t - s_j) / max(tl["riffle_ins"], 1e-3))
            if local <= 0.0:
                pose = split
            elif local < 1.0:
                b = _ease_in_out(local)
                pose = {key: split.get(key, 0.0) * (1.0 - b) + base.get(key, 0.0) * b
                        for key in base}
                pose["y"] += -30.0 * sc * math.sin(math.pi * local)
                pose["rz"] += sign * 0.11 * math.sin(math.pi * local)
            else:
                pose = base
            pose = dict(pose)
            pose["y"] += 14.0 * sc * settle - math.sin(p * math.pi * 2.0) * 4.0 * sc * (1.0 - p)
            pose["z"] -= 22.0 * sc * settle
            deck_poses.append((j, pose))
        deck_poses.sort(key=lambda it: it[1]["z"], reverse=True)
        for j, pose in deck_poses:
            draw_one(j, pose, mode="base", force_back=True, outline=True)
        qa = _clamp(t / max(0.10, b1 * 0.12)) * (1.0 - _clamp((t - b1 * 0.86) / max(1e-3, b1 * 0.14)))
        draw_prompt(qa)

    # ================= Stage 2: balletic arc deal + 3-frame ghosts =================
    elif stage == 2:
        p2 = t - b1
        if p2 < 0.12:
            rd = p2 / 0.12
            op = 1.0 - rd
            deck_cy = h * 0.67 - h * 0.5
            for j in range(_DECK_COUNT):
                pose = dict(x=0.0, y=deck_cy + j * 3.6 * sc + 14.0 * sc + 28.0 * sc * rd,
                            z=j * 10.0 * sc - 22.0 * sc + 160.0 * sc * rd,
                            rx=-0.10, ry=0.06, rz=0.0, sx=0.82, sy=0.82)
                draw_one(j, pose, mode="base", opacity=op, force_back=True, outline=False)
        land_ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ld = ImageDraw.Draw(land_ov)
        for i in range(n):
            ltau = t - tl["lands"][i]
            if 0.0 <= ltau < 0.35:
                pose = _fan_pose(i, n, sc)
                quad, _ = _project(pose, cw, ch, f_focal, w, h)
                cxs, cys = float(np.mean(quad[:, 0])), float(np.mean(quad[:, 1]))
                k = ltau / 0.35
                rr = cw * 0.55 + cw * 0.90 * k
                al = int(180 * (1.0 - k))
                ld.ellipse((cxs - rr * 1.2, cys - rr * 0.75, cxs + rr * 1.2, cys + rr * 0.75),
                           outline=(255, 225, 150, al), width=max(1, int(2.2 * sc)))
                for j in range(8):
                    ang = j * math.pi / 4.0 + i
                    lr = rr * (0.8 + 0.25 * k)
                    px = cxs + math.cos(ang) * lr
                    py = cys + math.sin(ang) * lr * 0.75
                    ld.ellipse((px - 1.5 * sc, py - 1.5 * sc, px + 1.5 * sc, py + 1.5 * sc),
                               fill=(250, 220, 150, int(al * 0.9)))
        if land_ov.getbbox():
            canvas.alpha_composite(land_ov)
        for i in range(n):
            lt = tl["launches"][i]
            if t < lt:
                continue
            e = (t - lt) / max(tl["flight"], 1e-6)
            if e < 1.0:
                for k in (3, 2, 1):
                    eg = e - 0.055 * k
                    if eg > 0.0:
                        draw_ghost(i, _flight_pose(i, eg, n, sc, w, h, tl), 0.05 * (4 - k))
                pose = _flight_pose(i, e, n, sc, w, h, tl)
                draw_one(i, pose, mode="base", sheen=(0.12 + 0.85 * e, 0.95, True), outline=True)
            else:
                tau_l = t - tl["lands"][i]
                base = _fan_pose(i, n, sc)
                pose = _settle_pose(base, tau_l, sc)
                sh = None
                if tau_l < 0.28:
                    k = _clamp(tau_l / 0.28)
                    sh = (k * 1.10 - 0.05, 1.0 - k, True)
                draw_one(i, pose, mode="base", sheen=sh, shadow=True, shadow_alpha=0.55)

    # ================= Stage 3: fast-to-slow suspense roulette =================
    elif stage == 3:
        for i in range(n):
            if i == active:
                continue
            pose = _fan_pose(i, n, sc)
            pose["y"] += math.sin(t * 1.7 + i * 0.9) * 2.2 * sc
            draw_one(i, pose, mode=("dim" if i % 2 == 0 else "dim_hi"),
                     shadow=True, shadow_alpha=0.42)
        base = _fan_pose(active, n, sc)
        pose = dict(base)
        pose["y"] += -8.0 * sc + math.sin(t * 1.8 + active * 0.9) * 2.5 * sc
        pose["z"] = base["z"] - 90.0 * sc
        spring = 1.0 + 0.07 * (1.0 + 0.10 * math.exp(-since * 10.0) * math.sin(since * 30.0))
        pose["sx"] = base["sx"] * spring
        pose["sy"] = base["sy"] * spring
        sh = (_clamp(since / 0.26) * 1.15 - 0.08, _clamp(1.0 - since / 0.38), True)
        glow = 0.52 + 0.12 * math.sin(t * 22.0)
        draw_one(active, pose, mode="active", sheen=sh, shadow=True, shadow_alpha=0.45,
                 glow_alpha=glow)

    # ================= Stage 4: anchor burst + layout A (left card / right text) =================
    else:
        tau = t - b4
        p4 = _clamp(tau / max(s4, 1e-6))
        fall = _ease_out(_clamp(p4 / 0.42))
        for i in range(n):
            if i == sel:
                continue
            off = i - mid
            sign = -1.0 if off < 0 else (1.0 if off > 0 else (1.0 if i % 2 else -1.0))
            pose = _fan_pose(i, n, sc)
            pose["x"] += (off * 180.0 + sign * 260.0) * sc * fall
            pose["y"] += (170.0 + abs(off) * 40.0) * sc * fall + 80.0 * sc * (p4 * p4)
            pose["z"] += 180.0 * sc * fall
            pose["rx"] += sign * 0.35 * fall
            pose["rz"] += sign * 0.45 * fall
            op = 1.0 - 0.92 * _clamp(p4 / 0.70)
            if op > 0.02:
                draw_one(i, pose, mode="blur", opacity=op, outline=False)
        canvas.alpha_composite(_right_scrim(w, h))

        z_t = -420.0 * sc
        s_t = f_focal / (f_focal + z_t)
        target = dict(x=(w * 0.28 - w * 0.5) / s_t, y=0.0, z=z_t,
                      rx=-0.055 + 0.030 * math.sin(t * 1.5),
                      ry=0.035 * math.sin(t * 1.1 + 0.4),
                      rz=0.012 * math.sin(t * 0.9),
                      sx=1.34, sy=1.34)
        fan = _fan_pose(sel, n, sc)
        move = _ease_in_out(_clamp(tau / 0.40))
        pose = {key: fan.get(key, 0.0) * (1.0 - move) + target[key] * move for key in target}
        quad, _ = _project(pose, cw, ch, f_focal, w, h)
        cxs, cys = float(np.mean(quad[:, 0])), float(np.mean(quad[:, 1]))

        scale_p = pose.get("sy", 1.0) * f_focal / (f_focal + pose.get("z", 0.0))
        chp = ch * scale_p
        radii = (chp * 0.34, chp * 0.45, chp * 0.58)
        ros = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        _draw_rings(ros, w, h, sc, accent, 0.85, t * 0.65, cxs, cys, radii, dim=1.0)
        rod = ImageDraw.Draw(ros)
        for k in range(26):
            ang = k * 2.39996 + t * 0.35
            frac = 0.55 + 0.45 * ((k * 37) % 100) / 100.0
            rr2 = radii[1] * frac * (0.92 + 0.08 * math.sin(t * 1.3 + k))
            px = cxs + math.cos(ang) * rr2
            py = cys + math.sin(ang) * rr2 * 0.90
            al = int(150 * (0.5 + 0.5 * math.sin(t * 2.0 + k)))
            rr3 = max(1.0, 2.0 * sc)
            rod.ellipse((px - rr3, py - rr3, px + rr3, py + rr3), fill=(255, 236, 180, al))
        canvas.alpha_composite(ros)
        glow_a = 0.40 + 0.10 * math.sin(t * 3.0)
        gw, gh = max(64, int(cw * 2.6)), max(64, int(ch * 2.8))
        gl = _glow_sprite((gw, gh), accent, glow_a, 2.0)
        canvas.alpha_composite(gl, (max(0, int(cxs - gl.width * 0.5)),
                                    max(0, int(cys - gl.height * 0.5))))
        spos = ((0.12 + 0.33 * tau) % 1.30) - 0.10
        draw_one(sel, pose, mode="active", sheen=(spos, 0.95, True), shadow=True,
                 shadow_alpha=0.60, outline=True)

        code_sel, name_sel, _ = card_meta(sel)
        label = spec.get("label") or f"CASE {code_sel} // PSYCHOLOGY ARCHIVE"
        title = spec.get("title") or name_sel
        subtitle = spec.get("subtitle", "")
        x0 = int(w * 0.49)
        max_w = int(w * 0.385)
        line_y = int(h * 0.278)
        label_y = int(h * 0.296)
        title_y = int(h * 0.372)
        sub_y = int(h * 0.560)
        tov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        td = ImageDraw.Draw(tov)
        line_p = _ease_out(_clamp(tau / 0.22))
        if line_p > 0.01:
            td.rectangle((x0, line_y, x0 + int(max_w * line_p), line_y + max(1, int(2 * sc))),
                         fill=(244, 205, 110, int(210 * line_p)))
        label_p = _ease_out(_clamp((tau - 0.04) / 0.20))
        if label and label_p > 0.01:
            fl, lbb = _text_metrics(label, max(12, int(20 * sc)), True)
            ly = label_y + int((1.0 - label_p) * 10.0 * sc)
            td.text((x0 - lbb[0], ly - lbb[1]), label, font=fl,
                    fill=(216, 192, 138, int(235 * label_p)))
        title_size, tfont, tbb = _fit_title(title, max_w, int(118 * sc), True)
        title_p = _ease_out(_clamp((tau - 0.16) / 0.26))
        if title and title_p > 0.01:
            ty = title_y + int((1.0 - title_p) * 22.0 * sc)
            tx = x0 - tbb[0]
            td.text((tx + int(3 * sc), ty - tbb[1] + int(4 * sc)), title, font=tfont,
                    fill=(0, 0, 0, int(165 * title_p)))
            td.text((tx, ty - tbb[1]), title, font=tfont, fill=(251, 244, 230, int(250 * title_p)))
        sub_p = _ease_out(_clamp((tau - 0.28) / 0.22))
        if subtitle and sub_p > 0.01:
            fsub, sbb = _text_metrics(subtitle, max(14, int(34 * sc)), False)
            sy = sub_y + int((1.0 - sub_p) * 14.0 * sc)
            td.text((x0 - sbb[0], sy - sbb[1]), subtitle, font=fsub,
                    fill=(246, 213, 132, int(240 * sub_p)))
        canvas.alpha_composite(tov)

        if tau < 2.0 / fps - 1e-9:
            fa = int(105.0 * (1.0 - tau / (2.0 / fps)))
            canvas.alpha_composite(Image.new("RGBA", (w, h), (255, 247, 226, fa)))
        if tau < 0.09:
            amp = 4.2 * sc * math.exp(-tau / 0.030)
            dx = int(round(math.sin(tau * 175.0) * amp))
            dy = int(round(math.cos(tau * 135.0) * amp * 0.8))
            if dx or dy:
                shifted = Image.new("RGBA", (w, h), (0, 0, 0, 255))
                shifted.paste(canvas, (dx, dy))
                canvas = shifted

    ctx.im.paste(canvas.convert("RGB"), (0, 0))


dossier_cards.phase = "post"
dossier_cards.sfx_events = _sfx_events
