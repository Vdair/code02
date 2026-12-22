#!/usr/bin/env python3
"""Card-burst FX used by the emotion-intermittent episode.
Adapted from the 8-18s reference-structure prototype; original vector assets only.
"""
from __future__ import annotations

import argparse
import math
import os
import random
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
FRAMES = OUT / "frames"
STILLS = OUT / "stills"

FINAL_W, FINAL_H = 1280, 720
K = 1.5
W, H = int(FINAL_W * K), int(FINAL_H * K)  # 1920 x 1080 internal, downsampled to 720p
FPS = 30
DURATION = 10.0

FONT_SERIF_BLACK = "/System/Library/Fonts/Supplemental/Songti.ttc"
FONT_SERIF_BOLD = "/System/Library/Fonts/Supplemental/Songti.ttc"
FONT_SANS = "/System/Library/Fonts/Hiragino Sans GB.ttc"

GOLD = (218, 180, 108)
GOLD_BRIGHT = (246, 216, 150)
GOLD_DIM = (150, 122, 72)
PALE = (224, 229, 238)
DARK = (7, 9, 16)


def s(v: float) -> int:
    return int(round(v * K))


def font(path: str, size: float, index: int = 0) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, max(1, int(round(size * K))), index=index)


def serif(size: float, black: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_SERIF_BLACK, max(1, int(round(size * K))), index=0 if black else 1)


def sans(size: float, bold: bool = True) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_SANS, max(1, int(round(size * K))), index=2 if bold else 0)


def clamp(x: float, a: float = 0.0, b: float = 1.0) -> float:
    return max(a, min(b, x))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def smoothstep(a: float, b: float, x: float) -> float:
    if a == b:
        return 1.0 if x >= b else 0.0
    t = clamp((x - a) / (b - a))
    return t * t * (3 - 2 * t)


def ease_out_cubic(x: float) -> float:
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_in_out(x: float) -> float:
    x = clamp(x)
    return 0.5 - 0.5 * math.cos(math.pi * x)


def ease_out_back(x: float) -> float:
    x = clamp(x)
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def text(draw: ImageDraw.ImageDraw, xy, txt, fnt, fill, anchor="mm", align="center", spacing=4, shadow=True, stroke=0, stroke_fill=None):
    if shadow:
        draw.multiline_text((xy[0] + s(2), xy[1] + s(3)), txt, font=fnt, fill=(0, 0, 0, 190), anchor=anchor, align=align, spacing=s(spacing))
    draw.multiline_text(xy, txt, font=fnt, fill=fill, anchor=anchor, align=align, spacing=s(spacing), stroke_width=stroke, stroke_fill=stroke_fill)


def screen_layer(base: Image.Image, layer: Image.Image) -> Image.Image:
    """Screen one RGBA light layer onto an RGB/RGBA frame without losing brightness."""
    was_rgba = base.mode == "RGBA"
    rgb = base.convert("RGB")
    add = Image.new("RGB", base.size, (0, 0, 0))
    add.paste(layer.convert("RGB"), (0, 0), layer.getchannel("A"))
    out = ImageChops.screen(rgb, add)
    return out.convert("RGBA") if was_rgba else out


def glow_mask(img: Image.Image, radius: float, color=(255, 210, 130), strength: float = 1.0) -> Image.Image:
    m = img.getchannel("A").filter(ImageFilter.GaussianBlur(radius))
    if strength != 1.0:
        m = m.point(lambda a: int(a * strength))
    color_layer = Image.new("RGBA", img.size, color + (255,))
    color_layer.putalpha(m)
    return color_layer


def star_points(cx: float, cy: float, r_out: float, r_in: float, n: int, rot: float = 0.0):
    pts = []
    for i in range(n * 2):
        ang = rot + math.pi * i / n
        r = r_out if i % 2 == 0 else r_in
        pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
    return pts


# ---------------------------------------------------------------------------
# Backgrounds
# ---------------------------------------------------------------------------

def make_dark_bg() -> Image.Image:
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx / W - 0.5)
    ny = (yy / H - 0.43)
    d = np.sqrt(nx * nx * 1.15 + ny * ny * 1.35)
    t = np.clip(d / 0.78, 0, 1)
    center = np.array([13, 18, 33], dtype=np.float32)
    edge = np.array([2, 3, 7], dtype=np.float32)
    arr = center[None, None, :] * (1 - t[..., None]) + edge[None, None, :] * t[..., None]
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, "RGB").convert("RGBA")

    # faint arcana rings behind the figure
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    cx, cy = s(640), s(430)
    for r, a in [(220, 34), (255, 28), (290, 22), (325, 16)]:
        d.ellipse((cx - s(r), cy - s(r), cx + s(r), cy + s(r)), outline=(126, 133, 160, a), width=max(1, s(1)))
    rng = random.Random(7)
    for _ in range(150):
        x = rng.uniform(0, FINAL_W)
        y = rng.uniform(0, FINAL_H)
        r = rng.choice([0.5, 0.7, 0.9, 1.2, 1.5])
        a = rng.randint(18, 100)
        d.ellipse((s(x - r), s(y - r), s(x + r), s(y + r)), fill=(210, 220, 255, a))
    img = Image.alpha_composite(img, lay)

    # vignette
    vignette = np.zeros((H, W, 4), dtype=np.uint8)
    yy2, xx2 = np.mgrid[0:H, 0:W].astype(np.float32)
    dx = (xx2 - W / 2) / (W / 2)
    dy = (yy2 - H / 2) / (H / 2)
    rr = np.sqrt(dx * dx + dy * dy)
    alpha = np.clip((rr - 0.55) / 0.65, 0, 1) ** 1.7 * 170
    vignette[..., 3] = alpha.astype(np.uint8)
    img = Image.alpha_composite(img, Image.fromarray(vignette, "RGBA"))
    return img


def make_bedroom() -> Image.Image:
    """A simple original bedroom plate for the 1.13s opening beat."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    top = np.array([8, 15, 30], dtype=np.float32)
    bot = np.array([40, 28, 40], dtype=np.float32)
    t = np.clip(yy / H, 0, 1)
    arr = top[None, None, :] * (1 - t[..., None]) + bot[None, None, :] * t[..., None]
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    d = ImageDraw.Draw(img)
    # window and skyline
    d.rectangle((s(690), s(70), s(1190), s(520)), fill=(10, 24, 47, 255))
    d.rectangle((s(690), s(70), s(1190), s(520)), outline=(150, 170, 200, 160), width=s(3))
    rng = random.Random(3)
    for i in range(18):
        x = 710 + i * 28 + rng.uniform(-6, 6)
        h = rng.uniform(70, 240)
        w = rng.uniform(18, 34)
        d.rectangle((s(x), s(500 - h), s(x + w), s(510)), fill=(4, 12, 25, 255))
        for j in range(int(h // 35)):
            if rng.random() < 0.55:
                d.rectangle((s(x + 5), s(500 - h + 16 + j * 30), s(x + 10), s(510 - h + 32 + j * 30)), fill=(215, 180, 95, 170))
    # window mullions
    d.line((s(940), s(70), s(940), s(520)), fill=(120, 140, 170, 130), width=s(4))
    d.line((s(690), s(290), s(1190), s(290)), fill=(120, 140, 170, 130), width=s(4))
    # moon
    d.ellipse((s(1080), s(105), s(1140), s(165)), fill=(226, 214, 172, 220))
    d.ellipse((s(1100), s(95), s(1168), s(165)), fill=(13, 25, 48, 255))
    # bed / blanket
    d.polygon([(s(0), s(720)), (s(0), s(560)), (s(240), s(510)), (s(660), s(600)), (s(860), s(720))], fill=(2, 3, 8, 255))
    d.polygon([(s(0), s(600)), (s(320), s(555)), (s(650), s(650)), (s(720), s(720)), (s(0), s(720))], fill=(10, 15, 28, 255))
    # seated man silhouette
    d.ellipse((s(430), s(265), s(575), s(430)), fill=(2, 3, 7, 255))  # head
    d.polygon([(s(430), s(440)), (s(480), s(355)), (s(545), s(355)), (s(610), s(440)), (s(650), s(720)), (s(410), s(720))], fill=(2, 3, 7, 255))
    d.polygon([(s(545), s(455)), (s(645), s(420)), (s(700), s(510)), (s(660), s(560))], fill=(2, 3, 7, 255))  # arm / phone
    d.rectangle((s(585), s(380), s(625), s(470)), fill=(20, 28, 42, 255), outline=(160, 180, 205, 120), width=s(2))
    # warm lamp glow
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for r, a in [(220, 24), (130, 48), (60, 90)]:
        gd.ellipse((s(300 - r), s(380 - r), s(300 + r), s(380 + r)), fill=(255, 170, 95, a))
    glow = glow.filter(ImageFilter.GaussianBlur(s(26)))
    img = Image.alpha_composite(img, glow)
    d = ImageDraw.Draw(img)
    d.rectangle((s(270), s(300), s(330), s(480)), fill=(60, 40, 30, 255))
    d.polygon([(s(245), s(300)), (s(355), s(300)), (s(335), s(250)), (s(265), s(250))], fill=(120, 75, 45, 255))
    return img


# ---------------------------------------------------------------------------
# Cards
# ---------------------------------------------------------------------------

CARD_ITEMS = [
    ("I", "冷暴力", "snow"),
    ("II", "情感勒索", "heartlock"),
    ("III", "双重标准", "scales"),
    ("IV", "间歇性强化", "cycle"),
    ("V", "煤气灯效应", "lantern"),
]
CARD_SPRITE_W, CARD_SPRITE_H = 820, 1320
CARD_W_FINAL, CARD_H_FINAL = 205, 330


def draw_snowflake(d: ImageDraw.ImageDraw, cx, cy, r, color, w=12):
    for ang in (0, math.pi / 3, 2 * math.pi / 3):
        cos, sin = math.cos(ang), math.sin(ang)
        d.line((cx - r * cos, cy - r * sin, cx + r * cos, cy + r * sin), fill=color, width=w)
        for side in (-1, 1):
            bx, by = cx + side * r * 0.62 * cos, cy + side * r * 0.62 * sin
            for off in (-0.55, 0.55):
                a2 = ang + off
                d.line((bx, by, bx - side * r * 0.30 * math.cos(a2), by - side * r * 0.30 * math.sin(a2)), fill=color, width=w)
    d.ellipse((cx - w * 1.5, cy - w * 1.5, cx + w * 1.5, cy + w * 1.5), fill=color)


def draw_heartlock(d: ImageDraw.ImageDraw, cx, cy, r, color):
    # heart
    hw, hh = r * 0.9, r * 0.9
    pts = []
    for i in range(240):
        t = 2 * math.pi * i / 240
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((cx + x / 17 * hw, cy - (y + 2) / 17 * hh))
    d.polygon(pts, fill=color)
    # dark lock + shackle
    d.arc((cx - r * 0.30, cy - r * 0.28, cx + r * 0.30, cy + r * 0.35), 180, 360, fill=(20, 20, 26, 255), width=int(r * 0.16))
    d.rounded_rectangle((cx - r * 0.36, cy + r * 0.02, cx + r * 0.36, cy + r * 0.58), radius=int(r * 0.10), fill=(20, 20, 26, 255), outline=(245, 220, 160, 255), width=int(r * 0.06))
    d.ellipse((cx - r * 0.08, cy + r * 0.19, cx + r * 0.08, cy + r * 0.35), fill=(230, 190, 115, 255))
    d.line((cx, cy + r * 0.31, cx, cy + r * 0.46), fill=(230, 190, 115, 255), width=int(r * 0.07))


def draw_scales(d: ImageDraw.ImageDraw, cx, cy, r, color, w=12):
    d.line((cx, cy - r, cx, cy + r), fill=color, width=w)
    d.line((cx - r * 0.9, cy - r * 0.62, cx + r * 0.9, cy - r * 0.62), fill=color, width=w)
    d.line((cx - r * 0.55, cy + r * 0.78, cx + r * 0.55, cy + r * 0.78), fill=color, width=w)
    d.polygon([(cx, cy - r * 1.12), (cx - r * 0.18, cy - r * 0.94), (cx + r * 0.18, cy - r * 0.94)], fill=color)
    for side in (-1, 1):
        px = cx + side * r * 0.78
        d.line((px, cy - r * 0.62, px - r * 0.34, cy + r * 0.05), fill=color, width=max(4, w - 4))
        d.line((px, cy - r * 0.62, px + r * 0.34, cy + r * 0.05), fill=color, width=max(4, w - 4))
        d.arc((px - r * 0.42, cy - r * 0.18, px + r * 0.42, cy + r * 0.42), 0, 180, fill=color, width=w)


def draw_bubble(d: ImageDraw.ImageDraw, cx, cy, r, color, w=12):
    x0, y0, x1, y1 = cx - r * 0.92, cy - r * 0.62, cx + r * 0.92, cy + r * 0.42
    d.rounded_rectangle((x0, y0, x1, y1), radius=int(r * 0.18), outline=color, width=w)
    d.polygon([(cx - r * 0.48, y1 - w * 0.3), (cx - r * 0.60, y1 + r * 0.34), (cx - r * 0.18, y1 - w * 0.3)], fill=color)
    for dx in (-0.38, 0, 0.38):
        d.ellipse((cx + dx * r - r * 0.085, cy - r * 0.19, cx + dx * r + r * 0.085, cy + r * 0.05), fill=color)


def draw_cycle(d: ImageDraw.ImageDraw, cx, cy, r, color, w=12):
    # two arrows chasing each other: the unpredictable reward loop
    rr = r * 0.67
    box = (cx - rr, cy - rr, cx + rr, cy + rr)
    d.arc(box, 25, 155, fill=color, width=w)
    d.arc(box, 205, 335, fill=color, width=w)
    for ang in (25, 205):
        a = math.radians(ang)
        px, py = cx + rr * math.cos(a), cy + rr * math.sin(a)
        d.polygon([(px, py), (px + r*0.24, py - r*0.10), (px + r*0.10, py + r*0.24)], fill=color)


def draw_lantern(d: ImageDraw.ImageDraw, cx, cy, r, color, w=12):
    d.rounded_rectangle((cx - r * 0.42, cy - r * 0.38, cx + r * 0.42, cy + r * 0.62), radius=int(r * 0.12), outline=color, width=w)
    d.polygon([(cx - r * 0.58, cy - r * 0.40), (cx, cy - r * 0.82), (cx + r * 0.58, cy - r * 0.40)], outline=color, fill=None)
    d.line((cx - r * 0.58, cy - r * 0.40, cx + r * 0.58, cy - r * 0.40), fill=color, width=w)
    d.line((cx - r * 0.55, cy + r * 0.64, cx + r * 0.55, cy + r * 0.64), fill=color, width=w)
    # flame
    d.polygon([(cx, cy - r * 0.22), (cx - r * 0.16, cy + r * 0.16), (cx, cy + r * 0.42), (cx + r * 0.16, cy + r * 0.16)], fill=color)
    d.line((cx - r * 0.75, cy + r * 0.86, cx + r * 0.75, cy + r * 0.86), fill=color, width=w)


def make_card_sprite(item) -> Image.Image:
    roman, label, icon = item
    cw, ch = CARD_SPRITE_W, CARD_SPRITE_H
    # vertical gradient card ground
    yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32)
    dnorm = np.sqrt(((xx - cw / 2) / (cw * 0.78)) ** 2 + ((yy - ch * 0.44) / (ch * 0.72)) ** 2)
    t = np.clip(dnorm, 0, 1)
    c0 = np.array([26, 27, 38], dtype=np.float32)
    c1 = np.array([5, 6, 11], dtype=np.float32)
    arr = c0[None, None, :] * (1 - t[..., None]) + c1[None, None, :] * t[..., None]
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    d = ImageDraw.Draw(img)

    # outer frame
    d.rounded_rectangle((18, 18, cw - 18, ch - 18), radius=34, outline=(214, 176, 108, 255), width=9)
    d.rounded_rectangle((42, 42, cw - 42, ch - 42), radius=22, outline=(122, 100, 64, 220), width=3)
    # corner ornaments
    for x in (60, cw - 60):
        for y in (60, ch - 60):
            d.polygon([(x, y - 18), (x + 18, y), (x, y + 18), (x - 18, y)], fill=(214, 176, 108, 255))
            d.polygon([(x, y - 8), (x + 8, y), (x, y + 8), (x - 8, y)], fill=(15, 16, 24, 255))
    # Roman numeral
    d.text((cw / 2, 150), roman, font=ImageFont.truetype(FONT_SERIF_BOLD, 68, index=1), fill=(222, 190, 122, 255), anchor="mm")
    # arcana dial
    cx, cy = cw / 2, 530
    for r, a, w in [(240, 130, 3), (225, 120, 2), (190, 220, 4), (170, 100, 2)]:
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(205, 168, 102, a), width=w)
    for i in range(72):
        ang = 2 * math.pi * i / 72
        r1 = 202
        r2 = 236 if i % 3 == 0 else 218
        d.line((cx + math.cos(ang) * r1, cy + math.sin(ang) * r1, cx + math.cos(ang) * r2, cy + math.sin(ang) * r2), fill=(192, 156, 94, 170 if i % 3 else 230), width=3 if i % 3 else 5)
    # faint inner star
    d.polygon(star_points(cx, cy, 156, 115, 8, math.pi / 8), outline=(90, 80, 64, 90))
    # icon
    ic = (228, 188, 112, 255)
    if icon == "snow":
        draw_snowflake(d, cx, cy, 115, ic, 10)
    elif icon == "heartlock":
        draw_heartlock(d, cx, cy + 10, 115, ic)
    elif icon == "scales":
        draw_scales(d, cx, cy + 10, 105, ic, 10)
    elif icon == "bubble":
        draw_bubble(d, cx, cy + 10, 110, ic, 10)
    elif icon == "lantern":
        draw_lantern(d, cx, cy + 20, 105, ic, 10)
    elif icon == "cycle":
        draw_cycle(d, cx, cy + 10, 115, ic, 12)
    # divider + label
    d.line((150, 920, cw - 150, 920), fill=(154, 128, 80, 180), width=3)
    d.polygon([(cw / 2, 906), (cw / 2 + 14, 920), (cw / 2, 934), (cw / 2 - 14, 920)], fill=(214, 176, 108, 220))
    lf = ImageFont.truetype(FONT_SERIF_BOLD, 92, index=1)
    d.text((cw / 2, 1030), label, font=lf, fill=(236, 208, 152, 255), anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0, 180))
    # tiny footer decoration
    d.line((120, 1160, 330, 1160), fill=(110, 92, 62, 180), width=2)
    d.line((cw - 330, 1160, cw - 120, 1160), fill=(110, 92, 62, 180), width=2)
    d.ellipse((cw / 2 - 5, 1155, cw / 2 + 5, 1165), fill=(214, 176, 108, 220))
    return img


def build_card_assets():
    cards, auras = [], []
    for item in CARD_ITEMS:
        c = make_card_sprite(item)
        a = glow_mask(c, 28, (255, 194, 106), 1.0)
        cards.append(c)
        auras.append(a)
    return cards, auras


# ---------------------------------------------------------------------------
# Figure
# ---------------------------------------------------------------------------

def poly(d, pts, fill=None, outline=None, width=0):
    pp = [(s(x), s(y)) for x, y in pts]
    if fill is not None:
        d.polygon(pp, fill=fill)
    if outline is not None:
        d.line(pp + [pp[0]], fill=outline, width=max(1, s(width)), joint="curve")


def make_figure(t: float, chest_p: float, phone_p: float, phone_glow: float) -> Image.Image:
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    rim = (232, 236, 248, 235)

    # cloak / broad shoulders
    poly(d, [(350, 790), (350, 520), (405, 410), (480, 365), (560, 330), (575, 275), (705, 275), (720, 330), (800, 365), (875, 410), (930, 520), (930, 790)], fill=(5, 6, 12, 255), outline=rim, width=2.4)
    # high collar wings
    poly(d, [(590, 335), (440, 385), (395, 475), (520, 462), (620, 385)], fill=(5, 6, 12, 255), outline=rim, width=2.2)
    poly(d, [(690, 335), (840, 385), (885, 475), (760, 462), (660, 385)], fill=(5, 6, 12, 255), outline=rim, width=2.2)
    # neck
    d.polygon([(s(590), s(275)), (s(690), s(275)), (s(710), s(350)), (s(570), s(350))], fill=(5, 6, 12, 255))
    # head
    d.ellipse((s(512), s(40), s(768), s(300)), fill=(5, 6, 12, 255), outline=rim, width=s(2.4))
    # ear planes
    d.arc((s(502), s(115), s(548), s(230)), 90, 270, fill=(165, 170, 190, 170), width=s(2))
    d.arc((s(732), s(115), s(778), s(230)), 270, 90, fill=(165, 170, 190, 170), width=s(2))
    # eyes
    for ex in (590, 690):
        d.ellipse((s(ex - 18), s(185 - 18), s(ex + 18), s(185 + 18)), fill=(248, 250, 255, 255))
    # chest opening glow
    if chest_p > 0:
        d.ellipse((s(640 - 14 * chest_p), s(365 - 66 * chest_p), s(640 + 14 * chest_p), s(375 + 96 * chest_p)), fill=(255, 232, 170, int(235 * clamp(chest_p))))
    # phone / arm
    if phone_p > 0:
        hx, hy = lerp(430, 405, phone_p), lerp(575, 445, phone_p)
        d.line((s(390), s(560), s(hx), s(hy)), fill=(5, 6, 12, 255), width=s(36))
        d.line((s(390), s(560), s(hx), s(hy)), fill=rim, width=s(1.5))
        tx, ty = 420, 380
        pw, ph = 56, 102
        box = (s(tx - pw / 2), s(ty - ph / 2), s(tx + pw / 2), s(ty + ph / 2))
        d.rounded_rectangle(box, radius=s(8), fill=(12, 18, 30, 255), outline=(190, 200, 220, 210), width=s(2))
        d.rounded_rectangle((s(tx - pw / 2 + 6), s(ty - ph / 2 + 8), s(tx + pw / 2 - 6), s(ty + ph / 2 - 9)), radius=s(4), fill=(36, 54, 75, 255))
        if phone_glow > 0:
            d.rectangle((s(tx - pw / 2 + 9), s(ty - ph / 2 + 11), s(tx + pw / 2 - 9), s(ty + ph / 2 - 12)), fill=(150, 190, 220, int(130 * clamp(phone_glow))))
    else:
        d.line((s(385), s(520), s(445), s(690)), fill=(5, 6, 12, 255), width=s(30))
        d.line((s(385), s(520), s(445), s(690)), fill=rim, width=s(1.2))
        d.line((s(895), s(520), s(835), s(690)), fill=(5, 6, 12, 255), width=s(30))
        d.line((s(895), s(520), s(835), s(690)), fill=rim, width=s(1.2))
    return lay


# ---------------------------------------------------------------------------
# Title
# ---------------------------------------------------------------------------

def make_title_assets() -> tuple[Image.Image, Image.Image, Image.Image]:
    # radial burst rays behind title
    rays = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(rays)
    cx, cy = s(640), s(360)
    rng = random.Random(19)
    for i in range(54):
        ang = 2 * math.pi * i / 54 + rng.uniform(-0.04, 0.04)
        r1 = s(150)
        r2 = s(rng.uniform(320, 560))
        half = rng.uniform(0.005, 0.022)
        pts = [(cx + math.cos(ang - half) * r1, cy + math.sin(ang - half) * r1),
               (cx + math.cos(ang) * r2, cy + math.sin(ang) * r2),
               (cx + math.cos(ang + half) * r1, cy + math.sin(ang + half) * r1)]
        d.polygon(pts, fill=(255, 205, 115, rng.randint(25, 82)))
    rays = rays.filter(ImageFilter.GaussianBlur(s(1.5)))

    # central glow field
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dnorm = np.sqrt(((xx - W / 2) / (W * 0.38)) ** 2 + ((yy - H / 2) / (H * 0.55)) ** 2)
    a = np.clip(1 - dnorm, 0, 1) ** 2 * 130
    glow = np.zeros((H, W, 4), dtype=np.uint8)
    glow[..., 0] = 255
    glow[..., 1] = 190
    glow[..., 2] = 105
    glow[..., 3] = a.astype(np.uint8)
    center = Image.fromarray(glow, "RGBA")

    # text
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    td = ImageDraw.Draw(txt)
    tf = serif(124, black=True)
    td.multiline_text((s(640), s(336)), "间歇性强化", font=tf, fill=(247, 224, 174, 255), anchor="mm", stroke_width=s(2), stroke_fill=(80, 45, 10, 210))
    td.multiline_text((s(640), s(462)), "…", font=serif(48), fill=(232, 203, 148, 230), anchor="mm")
    # small top rule
    td.line((s(520), s(268), s(610), s(268)), fill=(200, 166, 104, 200), width=s(2))
    td.line((s(670), s(268), s(760), s(268)), fill=(200, 166, 104, 200), width=s(2))
    return rays, center, txt


# ---------------------------------------------------------------------------
# Card fan transform
# ---------------------------------------------------------------------------

FINAL_X = [182, 410, 640, 870, 1098]
FINAL_Y = [445, 438, 432, 438, 445]
FINAL_ROT = [-5, -2.5, 0, 2.5, 5]


def card_transform(i: int, t: float):
    x, y, rot, scale, alpha = FINAL_X[i], FINAL_Y[i], FINAL_ROT[i], 1.0, 1.0
    # burst from chest at 5.17-5.95
    start = 5.17 + i * 0.035
    p = ease_out_cubic(clamp((t - start) / 0.62))
    if p < 1:
        x = lerp(640, x, p)
        y = lerp(365, y, p) - math.sin(p * math.pi) * 30
        rot = lerp([-44, 24, -12, 34, -30][i], rot, p)
        scale = lerp(0.10, 1.0, p)
        alpha = min(1.0, p * 2.5)
    else:
        # idle float after settle
        y += math.sin(t * 1.7 + i * 0.8) * 1.6
        rot += math.sin(t * 1.2 + i) * 0.7

    # scan/focus
    scan = 0.0
    if t >= 6.4:
        scan_x = lerp(110, 1170, clamp((t - 6.4) / 1.55))
        scan = math.exp(-((FINAL_X[i] - scan_x) / 150) ** 2) * 1.25
    if i == 3:
        scan = max(scan, smoothstep(7.65, 8.05, t) * 1.0)

    # zoom: selected card remains, others peel away
    if t >= 7.95:
        z = ease_in_out(clamp((t - 7.95) / 0.82))
        if i == 3:
            x = lerp(x, 640, z)
            y = lerp(y, 355, z)
            scale = lerp(scale, 2.78, z)
            rot = lerp(rot, 0, z)
        else:
            side = -1 if i < 3 else 1
            x += side * (150 + 360 * z) + (i - 3) * 70 * z
            y += 50 * z
            alpha *= max(0.0, 1 - z * 1.8)
            rot += side * 16 * z
            scale *= (1 - 0.14 * z)
    # fade selected card out right as title lands
    if i == 3 and t >= 8.83:
        alpha *= max(0.0, 1 - (t - 8.83) / 0.20)
    return x, y, rot, scale, alpha, scan


def render_title(t: float, rays, center, txt) -> Image.Image:
    # black base with subtle warm center
    base = Image.new("RGBA", (W, H), (2, 2, 4, 255))
    p = clamp((t - 8.83) / 0.24)
    e = ease_out_cubic(p)
    # screen the gold field/rays
    base = screen_layer(base, ImageEnhance.Brightness(center).enhance(0.55 + 0.45 * e))
    base = screen_layer(base, ImageEnhance.Brightness(rays).enhance(0.15 + 0.85 * e))

    # title text glow + text
    glow = glow_mask(txt, s(10), (255, 198, 105), 1.0)
    base = screen_layer(base, ImageEnhance.Brightness(glow).enhance(0.55 + 0.45 * e))
    # scale title slightly
    scale = 1.06 - 0.06 * e
    if abs(scale - 1) > 0.002:
        nw, nh = int(W * scale), int(H * scale)
        t2 = txt.resize((nw, nh), Image.LANCZOS)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        layer.alpha_composite(t2, ((W - nw) // 2, (H - nh) // 2))
    else:
        layer = txt
    a = clamp((t - 8.80) / 0.18)
    if a < 1:
        layer = layer.copy()
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * a)))
    base = Image.alpha_composite(base, layer)

    # drifting particles
    rng = random.Random(23)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for i in range(70):
        x = rng.uniform(0, FINAL_W) + math.sin(t * 1.3 + i) * 8
        y = rng.uniform(0, FINAL_H) - ((t - 8.83) * 26 + i * 7) % FINAL_H + 120
        r = rng.choice([0.6, 0.9, 1.2, 1.6])
        a = rng.randint(25, 100)
        d.ellipse((s(x - r), s(y - r), s(x + r), s(y + r)), fill=(255, 220, 160, a))
    base = screen_layer(base, layer)
    return base


# ---------------------------------------------------------------------------
# Frame
# ---------------------------------------------------------------------------



def make_eye_glow() -> Image.Image:
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for ex in (590, 690):
        d.ellipse((s(ex - 25), s(185 - 25), s(ex + 25), s(185 + 25)), fill=(240, 245, 255, 180))
    return lay.filter(ImageFilter.GaussianBlur(s(12)))


def radial_glow(cx: float, cy: float, r: float, color=(255, 210, 130), strength: int = 150) -> Image.Image:
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt((xx - s(cx)) ** 2 + (yy - s(cy)) ** 2)
    a = np.clip(1 - d / s(r), 0, 1) ** 2 * strength
    arr = np.zeros((H, W, 4), dtype=np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = color
    arr[..., 3] = a.astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


FIG_BBOX = (250, 0, 1030, 720)
FIG_PIVOT = (640, 170)


def figure_scale(t: float) -> float:
    return 1.0 + 0.78 * (1 - smoothstep(1.133, 4.3, t))


def transform_layer(layer: Image.Image, scale: float, pivot=FIG_PIVOT, bbox=FIG_BBOX) -> Image.Image:
    if abs(scale - 1.0) < 1e-4:
        return layer
    x0, y0, x1, y1 = [s(v) for v in bbox]
    crop = layer.crop((x0, y0, x1, y1))
    nw, nh = max(1, int(round(crop.width * scale))), max(1, int(round(crop.height * scale)))
    resized = crop.resize((nw, nh), Image.LANCZOS)
    pvx, pvy = s(pivot[0]), s(pivot[1])
    px = int(round(pvx + (x0 - pvx) * scale))
    py = int(round(pvy + (y0 - pvy) * scale))
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.alpha_composite(resized, (px, py))
    return out


class Renderer:
    def __init__(self):
        self.dark_bg = make_dark_bg()
        self.bedroom = make_bedroom()
        self.cards, self.auras = build_card_assets()
        self.rays, self.center, self.title_txt = make_title_assets()
        self.eye_glow = make_eye_glow()
        self.phone_glow = radial_glow(420, 380, 170, (160, 200, 235), 100)
        self.chest_glow = radial_glow(640, 390, 290, (255, 205, 120), 200)
        rng = random.Random(31)
        self.dust = [(rng.uniform(0, FINAL_W), rng.uniform(0, FINAL_H), rng.choice([0.6, 0.9, 1.2, 1.6]), rng.uniform(0, 6.28), rng.uniform(0.2, 1.0)) for _ in range(70)]

    def frame(self, t: float) -> Image.Image:
        # Opening: bedroom text plate
        if t < 1.133:
            frame = self.bedroom.copy()
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(lay)
            a = smoothstep(0.05, 0.35, t) * (1 - smoothstep(1.02, 1.133, t))
            if a <= 0:
                a = 1e-6
            # text on right side, two lines, white + gold
            text(d, (s(950), s(245)), "忽冷忽热，", serif(46, black=True), (238, 235, 228, int(255 * a)), anchor="mm")
            text(d, (s(950), s(315)), "忍不住回你？", serif(54, black=True), (246, 213, 143, int(255 * a)), anchor="mm")
            d.line((s(790), s(365), s(1110), s(365)), fill=(205, 170, 105, int(120 * a)), width=s(2))
            frame = Image.alpha_composite(frame, lay)
            return frame

        # Dark mask scene
        frame = self.dark_bg.copy()
        # chest / phone / figure animation
        chest = clamp((t - 4.82) / 0.38) * (1 - smoothstep(5.22, 5.58, t))
        phone_p = smoothstep(2.2, 2.65, t) * (1 - smoothstep(3.75, 4.35, t))
        phone_glow = smoothstep(2.75, 3.25, t) * (1 - smoothstep(4.1, 4.55, t))
        fs = figure_scale(t)
        fig = transform_layer(make_figure(t, chest, phone_p, phone_glow), fs)
        eye_glow = transform_layer(self.eye_glow, fs)
        phone_glow_layer = transform_layer(self.phone_glow, fs)
        chest_glow_layer = transform_layer(self.chest_glow, fs)
        if phone_glow > 0:
            frame = screen_layer(frame, ImageEnhance.Brightness(phone_glow_layer).enhance(phone_glow))
        if chest > 0:
            frame = screen_layer(frame, ImageEnhance.Brightness(chest_glow_layer).enhance(chest * (1 - smoothstep(5.6, 6.3, t))))
        # eye bloom + figure rim glow
        frame = screen_layer(frame, eye_glow)
        frame = screen_layer(frame, glow_mask(fig, s(18), (120, 140, 190), 0.35))
        frame = Image.alpha_composite(frame, fig)

        # drifting dust
        dust_l = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dd = ImageDraw.Draw(dust_l)
        for dx, dy, dr, ph, sp in self.dust:
            yy0 = (dy - t * 9 * sp) % FINAL_H
            xx0 = dx + math.sin(t * 0.7 + ph) * 10
            aa = int(45 + 55 * (0.5 + 0.5 * math.sin(t * 1.6 + ph)))
            dd.ellipse((s(xx0 - dr), s(yy0 - dr), s(xx0 + dr), s(yy0 + dr)), fill=(190, 210, 255, aa))
        frame = screen_layer(frame, dust_l)

        # captions
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        cap_a = 1 - smoothstep(5.05, 5.35, t)
        a1 = smoothstep(1.16, 1.42, t) * cap_a
        a2 = smoothstep(1.95, 2.22, t) * cap_a
        if a1 > 0:
            text(d, (s(640), s(532)), "这个情景里，", sans(34, bold=True), (225, 229, 237, int(255 * a1)), anchor="mm")
        if a2 > 0:
            text(d, (s(640), s(584)), "他使用的心理学技巧是", sans(34, bold=True), (236, 204, 139, int(255 * a2)), anchor="mm")
        frame = Image.alpha_composite(frame, lay)

        # burst flash and rays at 5.17
        bp = smoothstep(5.05, 5.22, t) * (1 - smoothstep(5.25, 5.65, t))
        if bp > 0:
            flash = Image.new("RGBA", (W, H), (255, 232, 180, int(80 * bp)))
            frame = screen_layer(frame, flash)
            # radial streaks from chest
            rays_l = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            rd = ImageDraw.Draw(rays_l)
            rng = random.Random(11)
            for k in range(34):
                ang = rng.uniform(0, 2 * math.pi)
                r1 = rng.uniform(18, 60) * s(1)
                r2 = rng.uniform(120, 300) * s(1)
                rd.line((s(640) + math.cos(ang) * r1, s(365) + math.sin(ang) * r1,
                         s(640) + math.cos(ang) * r2, s(365) + math.sin(ang) * r2),
                        fill=(255, 210, 130, rng.randint(60, 150)), width=s(rng.uniform(0.8, 2.2)))
            rays_l = rays_l.filter(ImageFilter.GaussianBlur(s(1.2)))
            frame = screen_layer(frame, rays_l)

        # cards
        for i in range(5):
            x, y, rot, scale, alpha, scan = card_transform(i, t)
            if t < 5.17 or alpha <= 0:
                continue
            base_w = CARD_W_FINAL * K
            base_h = CARD_H_FINAL * K
            tw, th = max(2, int(base_w * scale)), max(2, int(base_h * scale))
            card = self.cards[i].resize((tw, th), Image.LANCZOS)
            aura = self.auras[i].resize((tw, th), Image.LANCZOS)
            if abs(rot) > 0.05:
                card = card.rotate(rot, resample=Image.BICUBIC, expand=True)
                aura = aura.rotate(rot, resample=Image.BICUBIC, expand=True)
            if alpha < 1:
                card = card.copy()
                card.putalpha(card.getchannel("A").point(lambda v: int(v * alpha)))
                aura = aura.copy()
                aura.putalpha(aura.getchannel("A").point(lambda v: int(v * alpha)))
            px, py = int(round(x * K - card.width / 2)), int(round(y * K - card.height / 2))
            if scan > 0.02:
                ga = ImageEnhance.Brightness(aura).enhance(0.7 + 1.45 * scan)
                frame = screen_layer(frame, self._place(ga, px, py))
            # card itself, slightly brighter when selected
            if scan > 0.02:
                card = ImageEnhance.Brightness(card).enhance(1.0 + 0.34 * scan)
            frame.alpha_composite(card, (px, py))
            # gold spark at top of bright card
            if scan > 0.25:
                sp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                sd = ImageDraw.Draw(sp)
                sx, sy = x, y - CARD_H_FINAL * scale * 0.52
                r = 14 + 8 * scan
                sd.polygon(star_points(sx * K, sy * K, r * K, r * 0.22 * K, 4, math.pi / 4), fill=(255, 231, 166, int(220 * scan)))
                sd.ellipse((sx * K - 4 * K, sy * K - 4 * K, sx * K + 4 * K, sy * K + 4 * K), fill=(255, 248, 220, int(230 * scan)))
                sp = sp.filter(ImageFilter.GaussianBlur(s(3)))
                frame = screen_layer(frame, sp)

        # white-gold puff as selected card passes the chest during burst
        if 5.17 <= t < 5.7:
            p = clamp((t - 5.17) / 0.5)
            puff = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            pd = ImageDraw.Draw(puff)
            pd.ellipse((s(640 - 90 * p), s(365 - 90 * p), s(640 + 90 * p), s(365 + 90 * p)), fill=(255, 210, 130, int(60 * (1 - p) ** 2)))
            frame = screen_layer(frame, puff.filter(ImageFilter.GaussianBlur(s(24))))

        # Title
        if t >= 8.80:
            title = render_title(t, self.rays, self.center, self.title_txt)
            # flash into title
            frame = title
        # flash to white at 9.77, then fade to black
        if t >= 9.72:
            fl = smoothstep(9.72, 9.78, t) * (1 - smoothstep(9.84, 9.98, t))
            if fl > 0:
                white = Image.new("RGBA", (W, H), (255, 245, 220, int(255 * fl)))
                frame = Image.alpha_composite(frame, white)
        if t >= 9.84:
            fade = clamp((t - 9.84) / 0.16)
            black = Image.new("RGBA", (W, H), (0, 0, 0, int(255 * ease_in_out(fade))))
            frame = Image.alpha_composite(frame, black)
        return frame

    def _place(self, layer: Image.Image, px: int, py: int) -> Image.Image:
        out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        # negative px/py are allowed in alpha_composite
        out.alpha_composite(layer, (px, py))
        return out


def render_still(renderer: Renderer, t: float, path: Path):
    img = renderer.frame(t).convert("RGB").resize((FINAL_W, FINAL_H), Image.LANCZOS)
    img.save(path, quality=94)


def render_video(renderer: Renderer, out_path: Path):
    FRAMES.mkdir(parents=True, exist_ok=True)
    for f in FRAMES.glob("*.png"):
        f.unlink()
    n = int(round(DURATION * FPS))
    for i in range(n):
        t = i / FPS
        img = renderer.frame(t).convert("RGB").resize((FINAL_W, FINAL_H), Image.LANCZOS)
        img.save(FRAMES / f"f{i:04d}.png")
        if i % 30 == 0:
            print(f"frame {i}/{n} t={t:.1f}s", flush=True)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS),
        "-i", str(FRAMES / "f%04d.png"), "-c:v", "libx264", "-preset", "medium",
        "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_path),
    ]
    subprocess.run(cmd, check=True)
    print(f"wrote {out_path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", nargs="*", type=float, help="render only these times")
    ap.add_argument("--video", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    STILLS.mkdir(parents=True, exist_ok=True)
    r = Renderer()
    if args.stills:
        for t in args.stills:
            render_still(r, t, STILLS / f"t{t:05.2f}.jpg")
        print("stills:", [str(STILLS / f"t{t:05.2f}.jpg") for t in args.stills])
    if args.video:
        render_video(r, OUT / "card-draw-v1.mp4")


if __name__ == "__main__":
    main()
