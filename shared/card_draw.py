"""Parameterized 3D beveled, gilded dossier card-draw FX.

Full choreography matching AGENTS.md:
  1. Angular narrator bust emerges & zooms slightly with chest seam glow
  2. Chest burst shockwave launches 3..5 metallic dossier cards into a fan arc
  3. Animated metallic shimmer & rim sweep highlights each card in turn
  4. Non-selected cards scatter; selected card zooms forward with glowing flare
  5. Full-screen concept title impact

Visual craftsmanship:
  - 2x supersampled card faces for razor-sharp rotated edges & glyphs
  - 3D extruded metallic bevel thickness + ambient drop shadow per card
  - Vertical obsidian gradient + subtle diamond guilloche pattern
  - Ornate mitered corner brackets, double hairline inner frame & rivets
  - Masked diagonal glossy light sweep (strictly clipped to rounded card mask)
  - Multi-layer astrolabe ring + crisp glowing emblem icons

Uses ``assets/characters/narrator_bust.jpg`` (or ``.png``/``.webp``) when
present, with an angular vector fallback silhouette when absent.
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


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _ease_out(t: float) -> float:
    t = _clamp(t)
    return 1.0 - (1.0 - t) ** 3


def _ease_out_back(t: float) -> float:
    t = _clamp(t)
    c1 = 1.70158
    return 1.0 + (c1 + 1.0) * (t - 1.0) ** 3 + c1 * (t - 1.0) ** 2


def _ease_in_out(t: float) -> float:
    t = _clamp(t)
    return t * t * (3.0 - 2.0 * t)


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


@lru_cache(maxsize=4)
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


def _draw_emblem(d: ImageDraw.ImageDraw, kind: str, cx: float, cy: float, r: float, color: Tuple[int, int, int], hl: float):
    bright = _lighten(color, 0.35 + 0.3 * hl)
    col_a = color + (int(220 + 35 * hl),)
    br_a = bright + (255,)
    lw = max(2, int(r * 0.085))
    lw_thin = max(1, int(r * 0.035))

    # Astrolabe double circle + cardinal ticks behind every emblem
    ro = r * 1.18
    ri = r * 1.02
    d.ellipse((cx - ro, cy - ro, cx + ro, cy + ro), outline=color + (int(70 + 75 * hl),), width=lw_thin)
    d.ellipse((cx - ri, cy - ri, cx + ri, cy + ri), outline=color + (int(42 + 60 * hl),), width=lw_thin)
    for k in range(12):
        ang = k * (math.pi / 6)
        r0 = ri if k % 3 != 0 else r * 0.90
        r1 = ro + r * 0.08
        d.line([(cx + math.cos(ang) * r0, cy + math.sin(ang) * r0), (cx + math.cos(ang) * r1, cy + math.sin(ang) * r1)], fill=color + (int(85 + 85 * hl),), width=lw_thin)

    if kind == "triangle":
        pts = [(cx, cy - r * 0.88), (cx - r * 0.82, cy + r * 0.62), (cx + r * 0.82, cy + r * 0.62)]
        inner = [(cx, cy - r * 0.44), (cx - r * 0.42, cy + r * 0.32), (cx + r * 0.42, cy + r * 0.32)]
        d.polygon(pts, outline=br_a, width=lw)
        d.polygon(inner, outline=color + (165,), width=lw_thin)
        for px, py in pts:
            d.ellipse((px - r * 0.16, py - r * 0.16, px + r * 0.16, py + r * 0.16), fill=(18, 16, 22, 255), outline=br_a, width=lw_thin * 2)
            d.ellipse((px - r * 0.07, py - r * 0.07, px + r * 0.07, py + r * 0.07), fill=br_a)
        d.line([(pts[0][0], pts[0][1]), (cx, cy + r * 0.14)], fill=color + (190,), width=lw_thin)
        d.ellipse((cx - r * 0.11, cy + r * 0.04, cx + r * 0.11, cy + r * 0.26), fill=br_a)
    elif kind == "split":
        d.line([(cx, cy - r * 0.72), (cx, cy + r * 0.06)], fill=br_a, width=lw)
        d.line([(cx, cy + r * 0.06), (cx - r * 0.68, cy + r * 0.64)], fill=br_a, width=lw)
        d.line([(cx, cy + r * 0.06), (cx + r * 0.68, cy + r * 0.64)], fill=br_a, width=lw)
        for px, py in ((cx, cy - r * 0.72), (cx - r * 0.68, cy + r * 0.64), (cx + r * 0.68, cy + r * 0.64)):
            d.ellipse((px - r * 0.15, py - r * 0.15, px + r * 0.15, py + r * 0.15), fill=(18, 16, 22, 255), outline=br_a, width=lw_thin * 2)
            d.ellipse((px - r * 0.06, py - r * 0.06, px + r * 0.06, py + r * 0.06), fill=br_a)
    elif kind == "nodes":
        for sx in (-r * 0.56, r * 0.56):
            d.ellipse((cx + sx - r * 0.24, cy - r * 0.24, cx + sx + r * 0.24, cy + r * 0.24), outline=br_a, width=lw)
            d.ellipse((cx + sx - r * 0.09, cy - r * 0.09, cx + sx + r * 0.09, cy + r * 0.09), fill=br_a)
        d.line([(cx - r * 0.30, cy), (cx + r * 0.30, cy)], fill=col_a, width=lw_thin * 2)
        d.line([(cx, cy - r * 0.16), (cx, cy + r * 0.16)], fill=br_a, width=lw_thin * 2)
    elif kind == "shield":
        pts = [(cx, cy - r * 0.88), (cx + r * 0.68, cy - r * 0.44), (cx + r * 0.55, cy + r * 0.30), (cx, cy + r * 0.82), (cx - r * 0.55, cy + r * 0.30), (cx - r * 0.68, cy - r * 0.44)]
        d.polygon(pts, outline=br_a, width=lw)
        d.line([(cx, cy - r * 0.48), (cx, cy + r * 0.42)], fill=br_a, width=lw)
        d.line([(cx - r * 0.24, cy - r * 0.12), (cx + r * 0.24, cy - r * 0.12)], fill=col_a, width=lw_thin * 2)
    else:  # eye
        d.arc((cx - r * 0.82, cy - r * 0.48, cx + r * 0.82, cy + r * 0.48), 0, 180, fill=br_a, width=lw)
        d.arc((cx - r * 0.82, cy - r * 0.48, cx + r * 0.82, cy + r * 0.48), 180, 360, fill=br_a, width=lw)
        d.ellipse((cx - r * 0.34, cy - r * 0.34, cx + r * 0.34, cy + r * 0.34), outline=col_a, width=lw_thin * 2)
        d.ellipse((cx - r * 0.16, cy - r * 0.16, cx + r * 0.16, cy + r * 0.16), fill=br_a)


@lru_cache(maxsize=64)
def _base_card_face(code: str, name: str, icon: str, accent: str, hl_step: int, w: int, h: int) -> Image.Image:
    """Build a 2x supersampled 3D beveled gilded dossier card face."""
    hl = hl_step / 10.0
    rgb = _hex_rgb(accent)
    hi_rgb = _lighten(rgb, 0.42)
    dk_rgb = _darken(rgb, 0.58)

    # Extra canvas margin for 3D extrusion shadow & subtle glow halo
    pad = max(14, int(w * 0.10))
    depth_x = max(4, int(w * 0.026))
    depth_y = max(5, int(w * 0.032))
    cw, ch = w + pad * 2, h + pad * 2
    rad = int(w * 0.085)

    out = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    # 1. Soft outer drop shadow & colored bloom when highlighted
    sh = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.rounded_rectangle((pad + depth_x, pad + depth_y + 4, pad + w + depth_x, pad + h + depth_y + 4), radius=rad, fill=(0, 0, 0, 175))
    sh = sh.filter(ImageFilter.GaussianBlur(radius=max(6, int(w * 0.045))))
    out = Image.alpha_composite(out, sh)

    if hl > 0.08:
        gl = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        gd = ImageDraw.Draw(gl)
        gd.rounded_rectangle((pad - 3, pad - 3, pad + w + 3, pad + h + 3), radius=rad + 2, outline=rgb + (int(215 * hl),), width=max(4, int(w * 0.025)))
        gl = gl.filter(ImageFilter.GaussianBlur(radius=max(6, int(w * 0.048))))
        out = Image.alpha_composite(out, gl)

    # 2. 3D Extruded metallic thickness edge (right & bottom side bevel)
    d = ImageDraw.Draw(out)
    for step in range(depth_y, 0, -1):
        ox = int(step * (depth_x / max(1, depth_y)))
        shade = _darken(rgb, 0.48 + 0.30 * (step / depth_y))
        d.rounded_rectangle((pad + ox, pad + step, pad + w + ox, pad + h + step), radius=rad, fill=shade + (255,))

    # 3. Rounded face mask + rich obsidian vertical gradient + diagonal guilloche texture
    face = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    if hl > 0.35:
        top_c = np.array([42, 26, 30], dtype=np.float32)
        bot_c = np.array([14, 10, 18], dtype=np.float32)
    else:
        top_c = np.array([26, 32, 46], dtype=np.float32)
        bot_c = np.array([9, 12, 20], dtype=np.float32)
    grad = (top_c * (1.0 - yy) + bot_c * yy)[None, :, :]
    grad_rgb = np.broadcast_to(grad.transpose(1, 0, 2), (h, w, 3)).astype(np.uint8)
    face_rgb = Image.fromarray(grad_rgb, mode="RGB").convert("RGBA")

    # Subtle radial spotlight behind emblem
    spot = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    spd = ImageDraw.Draw(spot)
    sr = int(w * 0.48)
    spd.ellipse((w // 2 - sr, int(h * 0.44) - sr, w // 2 + sr, int(h * 0.44) + sr), fill=rgb + (int(42 + 65 * hl),))
    spot = spot.filter(ImageFilter.GaussianBlur(radius=max(10, int(w * 0.14))))
    face_rgb = Image.alpha_composite(face_rgb, spot)

    # Diagonal engraved diamond lattice (subtle luxury card stock feel)
    fd = ImageDraw.Draw(face_rgb)
    step_g = max(14, int(w * 0.095))
    pat_col = rgb + (int(14 + 14 * hl),)
    for x in range(-h, w + h, step_g):
        fd.line([(x, 0), (x + h, h)], fill=pat_col, width=1)
        fd.line([(x, h), (x + h, 0)], fill=pat_col, width=1)

    # Ornate metallic outer & inner double border + mitered corner brackets
    bw_out = max(3, int(w * 0.022))
    fd.rounded_rectangle((1, 1, w - 2, h - 2), radius=rad, outline=hi_rgb + (int(205 + 50 * hl),), width=bw_out)
    m = int(w * 0.055)
    fd.rounded_rectangle((m, m, w - m, h - m), radius=max(4, rad - m // 2), outline=rgb + (int(110 + 115 * hl),), width=max(1, int(w * 0.008)))
    # Top-left beveled specular rim highlight
    fd.arc((2, 2, rad * 2 + 2, rad * 2 + 2), 180, 270, fill=(255, 250, 232, int(190 + 60 * hl)), width=max(1, int(w * 0.010)))

    # Ornate corner brackets & tiny diamond rivets
    bl = int(w * 0.10)
    bm = m + int(w * 0.025)
    bc = hi_rgb + (int(190 + 65 * hl),)
    for (cx, cy, dx, dy) in ((bm, bm, 1, 1), (w - bm, bm, -1, 1), (bm, h - bm, 1, -1), (w - bm, h - bm, -1, -1)):
        fd.line([(cx, cy), (cx + dx * bl, cy)], fill=bc, width=max(2, int(w * 0.010)))
        fd.line([(cx, cy), (cx, cy + dy * bl)], fill=bc, width=max(2, int(w * 0.010)))
        rr = max(2, int(w * 0.014))
        fd.polygon([(cx + dx * rr, cy), (cx + dx * rr * 2, cy + dy * rr), (cx + dx * rr, cy + dy * rr * 2), (cx, cy + dy * rr)], fill=hi_rgb + (235,))

    # Header index pill ("CASE 03")
    fc = get_font(max(12, int(w * 0.105)), bold=True)
    code_txt = f"CASE {code}"
    cb = fd.textbbox((0, 0), code_txt, font=fc)
    cw_t = cb[2] - cb[0]
    fd.text(((w - cw_t) // 2, int(h * 0.088)), code_txt, font=fc, fill=hi_rgb + (int(205 + 50 * hl),))

    # Central detailed emblem inside astrolabe rings
    _draw_emblem(fd, icon, w * 0.5, h * 0.445, w * 0.225, rgb, hl)

    # Ornate divider + diamond center
    dy_div = int(h * 0.705)
    fd.line([(int(w * 0.16), dy_div), (int(w * 0.44), dy_div)], fill=rgb + (135,), width=max(1, int(w * 0.008)))
    fd.line([(int(w * 0.56), dy_div), (int(w * 0.84), dy_div)], fill=rgb + (135,), width=max(1, int(w * 0.008)))
    dr = max(3, int(w * 0.022))
    fd.polygon([(w // 2, dy_div - dr), (w // 2 + dr, dy_div), (w // 2, dy_div + dr), (w // 2 - dr, dy_div)], fill=hi_rgb + (240,))

    # Crisp card title with subtle drop shadow
    fn = get_font(max(14, int(w * 0.155)), bold=True)
    bb = fd.textbbox((0, 0), name, font=fn)
    tw = bb[2] - bb[0]
    ty = int(h * 0.755)
    fd.text(((w - tw) // 2 + 2, ty + 3), name, font=fn, fill=(0, 0, 0, 210))
    fd.text(((w - tw) // 2, ty), name, font=fn, fill=(252, 248, 240, 255))

    # Strictly mask face to rounded rectangle so NOTHING bleeds outside
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=rad, fill=255)
    face.paste(face_rgb, (0, 0), mask)

    out.alpha_composite(face, (pad, pad))
    return out


def _apply_masked_shimmer(card_im: Image.Image, glint_pos: float, color: Tuple[int, int, int], strength: float) -> Image.Image:
    """Slide a crisp diagonal specular glint strictly inside the card's alpha mask."""
    if strength <= 0.02:
        return card_im
    w, h = card_im.size
    sheen = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sheen)
    cx = int(w * (-0.3 + 1.6 * glint_pos))
    bw = int(w * 0.20)
    sd.polygon([(cx - bw, 0), (cx + bw * 0.35, 0), (cx - bw * 0.35, h), (cx - bw * 1.7, h)], fill=(255, 248, 224, int(92 * strength)))
    sd.polygon([(cx + bw * 0.35, 0), (cx + bw * 0.58, 0), (cx - bw * 0.12, h), (cx - bw * 0.35, h)], fill=_lighten(color, 0.55) + (int(115 * strength),))
    # Clip strictly to card alpha channel (prevents any bleed outside rounded corners!)
    alpha_mask = card_im.getchannel("A")
    sheen_a = ImageChops.multiply(sheen.getchannel("A"), alpha_mask)
    sheen.putalpha(sheen_a)
    return Image.alpha_composite(card_im, sheen)


def dossier_cards(ctx, f, spec):
    """Beat Story FX (phase='post'): narrator chest-burst -> 3D gilded fan -> sweep -> title."""
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return

    dur = max(0.5, (f1 - f0) / ctx.fps)
    t = (f - f0) / ctx.fps
    u = _clamp(t / dur)

    w, h = ctx.im.size
    sc = w / 1920.0
    cards: List[Dict[str, Any]] = spec.get("cards", _DEFAULT_CARDS)
    n = max(1, len(cards))
    sel = int(spec.get("selected", n // 2)) % n
    accent = spec.get("accent", "#f4c95d")
    danger = spec.get("danger", "#ff6b57")
    prompt = spec.get("prompt", "她使用的暗黑心理学技巧是")

    rcx, rcy = w // 2, h // 2
    chest_y = int(h * 0.62)

    nar = _load_narrator((w, h))
    if nar is None:
        nar = _draw_fallback_narrator(w, h, accent, _ease_out(u / 0.24))

    intro_z = 1.0 + 0.08 * _ease_out(u / 0.22)
    recede = _ease_in_out((u - 0.22) / 0.20) if u >= 0.22 else 0.0
    nz = intro_z - 0.12 * recede
    nw, nh = max(w, int(w * nz)), max(h, int(h * nz))
    if nw != w or nh != h:
        nar_scaled = nar.resize((nw, nh), Image.Resampling.BILINEAR)
        canvas = nar_scaled.crop(((nw - w) // 2, (nh - h) // 2, (nw + w) // 2, (nh + h) // 2))
    else:
        canvas = nar.copy()

    dim_alpha = int(175 * recede + 60 * _ease_out((u - 0.72) / 0.18))
    if dim_alpha > 0:
        canvas = Image.alpha_composite(canvas, Image.new("RGBA", (w, h), (6, 8, 15, min(230, dim_alpha))))

    d = ImageDraw.Draw(canvas)

    # Intro prompt
    if u < 0.24 and prompt:
        qa = 1.0 - _clamp((u - 0.17) / 0.07)
        qp = _ease_out(u / 0.08)
        fp = get_font(max(20, int(42 * sc)), bold=True)
        pb = d.textbbox((0, 0), prompt, font=fp)
        pw = pb[2] - pb[0]
        py = int(h * 0.80 - (1.0 - qp) * 18 * sc)
        d.text(((w - pw) // 2 + 2, py + 3), prompt, font=fp, fill=(0, 0, 0, int(210 * qa)))
        d.text(((w - pw) // 2, py), prompt, font=fp, fill=(246, 240, 224, int(250 * qa)))

    # Chest burst shockwave
    if 0.16 <= u <= 0.42:
        bp = _clamp((u - 0.16) / 0.26)
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gr = (80 + 380 * _ease_out(bp)) * sc
        gd.ellipse((rcx - gr, chest_y - gr * 0.72, rcx + gr, chest_y + gr * 0.72), fill=_hex(accent, int(175 * (1.0 - bp) ** 1.3)))
        rr = (40 + 580 * _ease_out(bp)) * sc
        gd.ellipse((rcx - rr, chest_y - rr * 0.65, rcx + rr, chest_y + rr * 0.65), outline=_hex(accent, int(215 * (1.0 - bp))), width=max(2, int(6 * sc * (1.0 - bp * 0.6))))
        for i in range(16):
            ang = i * (2 * math.pi / 16) + 0.12
            r0 = (40 + 190 * bp) * sc
            r1 = (190 + 510 * bp) * sc
            gd.line([(rcx + math.cos(ang) * r0, chest_y + math.sin(ang) * r0 * 0.7), (rcx + math.cos(ang) * r1, chest_y + math.sin(ang) * r1 * 0.7)], fill=_hex(accent, int(160 * (1.0 - bp))), width=max(2, int(3 * sc)))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=max(6, int(12 * sc))))
        canvas = Image.alpha_composite(canvas, glow)
        d = ImageDraw.Draw(canvas)

    # Subtle reticle rings
    if u >= 0.22:
        rp = _ease_out((u - 0.22) / 0.20)
        for rr in (int(260 * sc), int(385 * sc), int(515 * sc)):
            d.ellipse((rcx - rr, rcy - rr, rcx + rr, rcy + rr), outline=_hex(accent, int(28 * rp)), width=max(1, int(1.5 * sc)))

    # Floating deterministic dust motes (kept outside face shadow)
    for i in range(26):
        ang = i * 2.3999 + t * 0.22
        rad = (120 + (i * 31) % 640) * sc
        px = rcx + math.cos(ang) * rad * 1.45
        py = rcy + math.sin(ang) * rad * 0.85
        if abs(px - rcx) < 175 * sc and py < h * 0.56:
            continue
        dr = max(1, int((2 + (i % 3)) * sc))
        d.ellipse((px - dr, py - dr, px + dr, py + dr), fill=_hex(accent, 48 + (i % 5) * 20))

    # 3D Supersampled Cards
    cw, ch = int(248 * sc), int(356 * sc)
    mid = (n - 1) / 2.0
    order = [i for i in range(n) if i != sel] + [sel]

    burst_p = _ease_out_back((u - 0.19) / 0.22) if u >= 0.19 else 0.0
    sweep_pos = (u - 0.40) / 0.24 * n if u >= 0.40 else -1.0
    zoom_p = _ease_in_out((u - 0.64) / 0.18) if u >= 0.64 else 0.0
    title_p = _ease_out((u - 0.80) / 0.12) if u >= 0.80 else 0.0

    if u >= 0.19 and title_p < 0.92:
        for i in order:
            meta = cards[i]
            offset = i - mid
            fan_x = rcx + offset * 246 * sc
            fan_y = rcy + abs(offset) * 32 * sc - 10 * sc
            base_x = rcx + (fan_x - rcx) * burst_p
            base_y = chest_y + (fan_y - chest_y) * burst_p
            angle = -offset * 9.5 * _clamp(burst_p)
            scale = 0.26 + 0.74 * _clamp(burst_p)
            alpha = _clamp((u - 0.19) / 0.05)
            hl = 0.0
            glint_pos = -1.0

            if 0.40 <= u < 0.64:
                dist = abs(sweep_pos - i)
                hl = max(0.0, 1.0 - dist * 1.15)
                glint_pos = _clamp((sweep_pos - i + 0.6) / 1.2)
            elif u >= 0.64:
                if i == sel:
                    hl = 1.0
                    glint_pos = ((u - 0.64) * 2.6) % 1.2
                    base_x = base_x * (1.0 - zoom_p) + rcx * zoom_p
                    base_y = base_y * (1.0 - zoom_p) + rcy * zoom_p
                    angle *= 1.0 - zoom_p
                    scale *= 1.0 + 0.44 * zoom_p
                    alpha = 1.0 - title_p * 0.88
                else:
                    base_x += offset * 520 * sc * zoom_p
                    base_y += 240 * sc * zoom_p
                    alpha = max(0.0, 1.0 - zoom_p * 1.4)

            if alpha <= 0.02:
                continue
            card_hex = danger if (i == sel and u >= 0.56) else accent
            hl_step = int(round(hl * 10))
            card_im = _base_card_face(meta.get("code", f"0{i+1}"), meta.get("name", ""), meta.get("icon", "triangle"), card_hex, hl_step, cw, ch)
            if 0.0 <= glint_pos <= 1.0 and hl > 0.15:
                card_im = _apply_masked_shimmer(card_im, glint_pos, _hex_rgb(card_hex), hl)
            if abs(scale - 1.0) > 0.01:
                card_im = card_im.resize((max(10, int(card_im.width * scale)), max(10, int(card_im.height * scale))), Image.Resampling.LANCZOS)
            if abs(angle) > 0.2:
                card_im = card_im.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
            if alpha < 0.99:
                a_ch = card_im.getchannel("A").point(lambda v: int(v * alpha))
                card_im.putalpha(a_ch)
            canvas.alpha_composite(card_im, (int(base_x - card_im.width / 2), int(base_y - card_im.height / 2)))

    # Full-screen concept title impact
    if title_p > 0.01:
        title = spec.get("title", cards[sel].get("name", ""))
        subtitle = spec.get("subtitle", "")
        ft = get_font(max(36, int((116 - 14 * title_p) * sc)), bold=True)
        fs = get_font(max(18, int(34 * sc)), bold=False)
        tb = d.textbbox((0, 0), title, font=ft)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        ty = rcy - th // 2 - int(22 * sc)
        tg = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        tgd = ImageDraw.Draw(tg)
        tgd.ellipse((rcx - tw * 0.65, ty - th * 0.4, rcx + tw * 0.65, ty + th * 1.4), fill=_hex(danger, int(115 * title_p)))
        tg = tg.filter(ImageFilter.GaussianBlur(radius=max(16, int(38 * sc))))
        canvas = Image.alpha_composite(canvas, tg)
        d = ImageDraw.Draw(canvas)
        d.text((rcx - tw // 2, ty), title, font=ft, fill=(252, 246, 236, int(255 * title_p)))
        if subtitle:
            sb = d.textbbox((0, 0), subtitle, font=fs)
            d.text((rcx - (sb[2] - sb[0]) // 2, ty + th + int(34 * sc)), subtitle, font=fs, fill=_hex(accent, int(235 * title_p)))

    ctx.im.paste(canvas.convert("RGB"), (0, 0))


dossier_cards.phase = "post"
