"""Reusable realistic handheld smartphone chat UI + dual comparison cards.

``dark_chat`` renders an authentic modern smartphone in a dimly lit room:
  - Blurred moody room backdrop (uses assets/backdrops/office_night if present)
  - Thin titanium chassis, Dynamic Island notch, screen glass sheen, side buttons
  - Real status bar (time, signal bars, battery), chat nav header, bubbles
  - Real dark mobile QWERTY keyboard with live typing highlight, pause, red
    selection delete-box, and realistic message retraction trace
"""
from __future__ import annotations

from functools import lru_cache
from typing import Tuple

from PIL import Image, ImageDraw, ImageFilter

from . import ASSETS_DIR
from .fonts import get_font


def _ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def _hex(c: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    s = c.lstrip("#")
    if len(s) == 6:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), alpha
    return 102, 218, 250, alpha


def _draw_rounded(draw: ImageDraw.ImageDraw, box, radius: int, fill, outline=None, width: int = 2):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


@lru_cache(maxsize=4)
def _blurred_room_bg(size: Tuple[int, int]) -> Image.Image:
    w, h = size
    for name in ("office_night.png", "office_night.webp", "office_night.jpg", "cafe_night.jpg", "cafe_night.png"):
        p = ASSETS_DIR / "backdrops" / name
        if p.is_file():
            im = Image.open(p).convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
            im = im.filter(ImageFilter.GaussianBlur(radius=max(10, w // 70)))
            ov = Image.new("RGBA", (w, h), (6, 9, 16, 175))
            return Image.alpha_composite(im.convert("RGBA"), ov)
    base = Image.new("RGBA", (w, h), (9, 13, 22, 255))
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.ellipse((w * 0.14, h * -0.15, w * 0.86, h * 0.55), fill=_hex("#66dafa", 32))
    od.ellipse((w * 0.25, h * 0.55, w * 1.0, h * 1.2), fill=_hex("#ff6b57", 22))
    ov = ov.filter(ImageFilter.GaussianBlur(radius=max(24, w // 18)))
    return Image.alpha_composite(base, ov)


def _draw_bg_glow(w: int, h: int, tint: str = "#0d1624", glow: str = "#66dafa") -> Image.Image:
    base = Image.new("RGBA", (w, h), _hex(tint, 255))
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.ellipse((w * 0.12, h * -0.18, w * 0.88, h * 0.56), fill=_hex(glow, 34))
    od.ellipse((w * 0.25, h * 0.58, w * 1.05, h * 1.25), fill=_hex("#ff6b57", 24))
    ov = ov.filter(ImageFilter.GaussianBlur(radius=max(24, w // 18)))
    return Image.alpha_composite(base, ov)


def _draw_keyboard(d: ImageDraw.ImageDraw, sx0: int, sy0: int, sw: int, sh: int, sc: float, active_idx: int, send_lit: bool):
    # Keyboard deck background (iOS/WeChat dark keyboard)
    _draw_rounded(d, (sx0, sy0, sx0 + sw, sy0 + sh), int(22 * sc), (22, 24, 30, 255))
    rows = ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"]
    fk = get_font(max(11, int(22 * sc)), bold=False)
    pad_x = int(14 * sc)
    pad_y = int(14 * sc)
    gap = int(6 * sc)
    rh = int((sh - pad_y * 2 - gap * 3) / 4)

    key_counter = 0
    for r_idx, row in enumerate(rows):
        n = len(row)
        inset = int((sw * 0.048) if r_idx == 1 else ((sw * 0.12) if r_idx == 2 else 0))
        usable_w = sw - pad_x * 2 - inset * 2 - gap * (n - 1)
        kw = max(14, usable_w // n)
        rx = sx0 + pad_x + inset
        ry = sy0 + pad_y + r_idx * (rh + gap)
        for ch in row:
            pressed = (key_counter == active_idx)
            kfill = (108, 128, 152, 255) if pressed else (60, 64, 74, 255)
            _draw_rounded(d, (rx, ry, rx + kw, ry + rh), int(7 * sc), kfill)
            bb = d.textbbox((0, 0), ch, font=fk)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            d.text((rx + (kw - tw) // 2, ry + (rh - th) // 2 - int(2 * sc)), ch, font=fk, fill=(238, 242, 248, 255))
            rx += kw + gap
            key_counter += 1

    # Bottom row: 123 | Space | Send button
    by = sy0 + pad_y + 3 * (rh + gap)
    w_num = int(sw * 0.16)
    w_send = int(sw * 0.22)
    w_space = sw - pad_x * 2 - w_num - w_send - gap * 2
    _draw_rounded(d, (sx0 + pad_x, by, sx0 + pad_x + w_num, by + rh), int(7 * sc), (46, 49, 58, 255))
    d.text((sx0 + pad_x + int(22 * sc), by + int(rh * 0.22)), "123", font=fk, fill=(210, 216, 228, 235))
    sp_x = sx0 + pad_x + w_num + gap
    _draw_rounded(d, (sp_x, by, sp_x + w_space, by + rh), int(7 * sc), (60, 64, 74, 255))
    d.text((sp_x + w_space // 2 - int(20 * sc), by + int(rh * 0.22)), "空格", font=get_font(max(10, int(19 * sc)), False), fill=(190, 198, 210, 210))
    se_x = sp_x + w_space + gap
    send_fill = (16, 178, 122, 255) if send_lit else (38, 118, 92, 255)
    _draw_rounded(d, (se_x, by, se_x + w_send, by + rh), int(7 * sc), send_fill)
    fs = get_font(max(11, int(21 * sc)), bold=True)
    d.text((se_x + (w_send - int(44 * sc)) // 2, by + int(rh * 0.20)), "发送", font=fs, fill=(244, 252, 248, 255))


def dark_chat(ctx, f, spec):
    """Render a realistic handheld dark-mode smartphone chat scene (phase='post')."""
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return

    w, h = ctx.im.size
    sc = w / 1920.0
    canvas = _blurred_room_bg((w, h)).copy()

    # Subtle OLED screen spill glow behind the phone
    glow_ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow_ov)
    gd.ellipse((w * 0.30, h * 0.04, w * 0.70, h * 0.96), fill=_hex(spec.get("glow", "#66dafa"), 38))
    glow_ov = glow_ov.filter(ImageFilter.GaussianBlur(radius=max(24, w // 22)))
    canvas = Image.alpha_composite(canvas, glow_ov)

    # Realistic tall phone proportions centered in frame
    pw = int(580 * sc)
    ph = int(990 * sc)
    px = (w - pw) // 2
    py = int(46 * sc)
    bezel = int(12 * sc)
    sx0, sy0, sx1, sy1 = px + bezel, py + bezel, px + pw - bezel, py + ph - bezel
    sw, sh = sx1 - sx0, sy1 - sy0

    # Deep contact shadow under chassis
    sh_ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh_ov)
    _draw_rounded(sd, (px - 18 * sc, py + 18 * sc, px + pw + 18 * sc, py + ph + 34 * sc), int(58 * sc), (0, 0, 0, 175))
    sh_ov = sh_ov.filter(ImageFilter.GaussianBlur(radius=max(12, int(22 * sc))))
    canvas = Image.alpha_composite(canvas, sh_ov)
    d = ImageDraw.Draw(canvas)

    # Titanium side buttons
    d.rounded_rectangle((px - int(5 * sc), py + int(170 * sc), px + 2, py + int(235 * sc)), radius=int(3 * sc), fill=(58, 66, 82, 255))
    d.rounded_rectangle((px - int(5 * sc), py + int(258 * sc), px + 2, py + int(325 * sc)), radius=int(3 * sc), fill=(58, 66, 82, 255))
    d.rounded_rectangle((px + pw - 2, py + int(215 * sc), px + pw + int(5 * sc), py + int(310 * sc)), radius=int(3 * sc), fill=(58, 66, 82, 255))

    # Outer chassis + OLED inner screen
    _draw_rounded(d, (px, py, px + pw, py + ph), int(56 * sc), (34, 38, 46, 255), outline=(112, 124, 146, 175), width=max(2, int(3 * sc)))
    _draw_rounded(d, (sx0, sy0, sx1, sy1), int(46 * sc), (17, 17, 20, 255))

    # Side narrative note floating in clean dark room margin on the LEFT (like real editorial framing)
    note = spec.get("note")
    if note:
        fn = get_font(max(18, int(34 * sc)), bold=True)
        nx = int(96 * sc)
        ny = int(h * 0.44)
        for idx, line in enumerate(note.split("，")):
            txt = line + ("，" if idx == 0 and "，" in note else "")
            d.text((nx + 2, ny + idx * int(54 * sc) + 3), txt, font=fn, fill=(0, 0, 0, 190))
            d.text((nx, ny + idx * int(54 * sc)), txt, font=fn, fill=(238, 242, 250, 240))

    # Status bar (23:44 + Dynamic Island + signal + battery)
    fst = get_font(max(11, int(20 * sc)), bold=True)
    d.text((sx0 + int(36 * sc), sy0 + int(18 * sc)), spec.get("subtitle", "23:44"), font=fst, fill=(236, 240, 246, 245))
    # Dynamic Island pill
    di_w, di_h = int(124 * sc), int(30 * sc)
    _draw_rounded(d, (px + (pw - di_w) // 2, sy0 + int(14 * sc), px + (pw + di_w) // 2, sy0 + int(14 * sc) + di_h), int(16 * sc), (4, 4, 6, 255))
    # Signal bars & battery
    bx0 = sx1 - int(112 * sc)
    by0 = sy0 + int(22 * sc)
    for b in range(4):
        bh = int((6 + b * 4) * sc)
        d.rectangle((bx0 + b * int(7 * sc), by0 + int(18 * sc) - bh, bx0 + b * int(7 * sc) + int(4 * sc), by0 + int(18 * sc)), fill=(232, 236, 242, 235))
    _draw_rounded(d, (sx1 - int(72 * sc), sy0 + int(22 * sc), sx1 - int(34 * sc), sy0 + int(40 * sc)), int(4 * sc), (18, 18, 22, 255), outline=(220, 226, 236, 210), width=max(1, int(1.5 * sc)))
    d.rectangle((sx1 - int(69 * sc), sy0 + int(25 * sc), sx1 - int(44 * sc), sy0 + int(37 * sc)), fill=(230, 235, 242, 235))

    # Chat nav header (< 林岚 ···)
    nav_y = sy0 + int(58 * sc)
    nav_h = int(66 * sc)
    d.rectangle((sx0 + int(4 * sc), nav_y, sx1 - int(4 * sc), nav_y + nav_h), fill=(24, 24, 28, 255))
    d.line([(sx0, nav_y + nav_h), (sx1, nav_y + nav_h)], fill=(255, 255, 255, 20), width=max(1, int(1.2 * sc)))
    fnav = get_font(max(15, int(28 * sc)), bold=True)
    title = spec.get("title", "林岚")
    tb = d.textbbox((0, 0), title, font=fnav)
    d.text((px + (pw - (tb[2] - tb[0])) // 2, nav_y + int(16 * sc)), title, font=fnav, fill=(242, 244, 248, 250))
    # Crisp vector back chevron (cross-host safe, never missing glyph)
    chx, chy = sx0 + int(34 * sc), nav_y + nav_h // 2
    d.line([(chx + int(10 * sc), chy - int(11 * sc)), (chx, chy), (chx + int(10 * sc), chy + int(11 * sc))], fill=(225, 230, 238, 240), width=max(2, int(3 * sc)))
    # Crisp three dots menu icon
    for di in range(3):
        dx = sx1 - int(54 * sc) + di * int(10 * sc)
        d.ellipse((dx - int(2.5 * sc), chy - int(2.5 * sc), dx + int(2.5 * sc), chy + int(2.5 * sc)), fill=(200, 206, 216, 225))

    # Chat timestamp pill
    fsmall = get_font(max(10, int(18 * sc)), bold=False)
    ts_txt = f"今天 {spec.get('subtitle', '23:44')}"
    tsb = d.textbbox((0, 0), ts_txt, font=fsmall)
    cur_y = nav_y + nav_h + int(20 * sc)
    d.text((px + (pw - (tsb[2] - tsb[0])) // 2, cur_y), ts_txt, font=fsmall, fill=(135, 140, 152, 210))
    cur_y += int(38 * sc)

    # Chat bubbles (WeChat-dark proportions)
    fb = get_font(max(13, int(25 * sc)), bold=False)
    accent = spec.get("accent", "#ff7762")
    av_s = int(48 * sc)
    for msg in spec.get("messages", []):
        m_at = ctx.t(msg["at"])
        if f < m_at:
            continue
        p = _ease_out((f - m_at) / max(1, int(ctx.fps * 0.20)))
        dy = int((1.0 - p) * 14 * sc)
        alpha = int(250 * p)
        side = msg.get("side", "in")
        text = msg.get("text", "")
        retract_at = ctx.t(msg["retract_at"]) if "retract_at" in msg else None
        is_retracted = retract_at is not None and f >= retract_at

        if is_retracted:
            rt = f"“{title.split(' ')[0]}”撤回了一条消息"
            rb = d.textbbox((0, 0), rt, font=fsmall)
            rw = rb[2] - rb[0]
            age = (f - retract_at) / ctx.fps
            tcol = (150, 154, 166, 225)
            if age < 0.40:
                fade = 1.0 - age / 0.40
                _draw_rounded(d, (sx0 + int(32 * sc), cur_y + dy, sx1 - int(32 * sc), cur_y + dy + int(42 * sc)), int(10 * sc), (132, 32, 38, int(205 * fade)), outline=(255, 112, 112, int(235 * fade)), width=max(1, int(2 * sc)))
                tcol = (255, 238, 238, 250)
            d.text((px + (pw - rw) // 2, cur_y + dy + int(10 * sc)), rt, font=fsmall, fill=tcol)
            cur_y += int(60 * sc)
            continue

        bb = d.textbbox((0, 0), text, font=fb)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pad_x, pad_y = int(20 * sc), int(14 * sc)
        bw, bh = tw + pad_x * 2, th + pad_y * 2
        if side == "in":
            avx = sx0 + int(22 * sc)
            _draw_rounded(d, (avx, cur_y + dy, avx + av_s, cur_y + dy + av_s), int(8 * sc), _hex(accent, alpha))
            bx = avx + av_s + int(14 * sc)
            bfill = (44, 44, 50, alpha)
            tfill = (240, 242, 246, alpha)
        else:
            avx = sx1 - int(22 * sc) - av_s
            _draw_rounded(d, (avx, cur_y + dy, avx + av_s, cur_y + dy + av_s), int(8 * sc), _hex("#4994ec", alpha))
            bx = avx - int(14 * sc) - bw
            bfill = (18, 138, 92, alpha)
            tfill = (246, 252, 248, alpha)
        _draw_rounded(d, (bx, cur_y + dy, bx + bw, cur_y + dy + bh), int(10 * sc), bfill)
        d.text((bx + pad_x, cur_y + dy + pad_y - int(2 * sc)), text, font=fb, fill=tfill)

        if retract_at is not None and f >= retract_at - int(ctx.fps * 0.45):
            _draw_rounded(d, (bx - int(4 * sc), cur_y + dy - int(4 * sc), bx + bw + int(4 * sc), cur_y + dy + bh + int(4 * sc)), int(12 * sc), (255, 80, 80, 56), outline=(255, 108, 108, 235), width=max(2, int(2.5 * sc)))
        cur_y += max(av_s, bh) + int(22 * sc)

    # Composer input bar right above keyboard
    kb_h = int(286 * sc)
    kb_y = sy1 - kb_h
    comp_h = int(68 * sc)
    comp_y = kb_y - comp_h
    d.rectangle((sx0, comp_y, sx1, kb_y), fill=(26, 26, 30, 255))
    d.line([(sx0, comp_y), (sx1, comp_y)], fill=(255, 255, 255, 18), width=max(1, int(1.2 * sc)))
    ix0, ix1 = sx0 + int(22 * sc), sx1 - int(22 * sc)
    _draw_rounded(d, (ix0, comp_y + int(12 * sc), ix1, kb_y - int(12 * sc)), int(10 * sc), (42, 42, 48, 255))

    draft = spec.get("draft")
    active_key = -1
    send_lit = False
    if draft:
        d_start = ctx.t(draft["start"])
        d_pause = ctx.t(draft["pause"])
        d_del = ctx.t(draft["delete_at"])
        full = draft["full"]
        keep = draft["keep"]
        shown = ""
        hl_part = ""
        if d_start <= f < d_pause:
            frac = min(1.0, (f - d_start) / max(1, d_pause - d_start))
            shown = full[: max(1, int(round(len(full) * frac)))]
            active_key = (f // 6) % 26
        elif d_pause <= f < d_del:
            shown = keep
            hl_part = full[len(keep):]
        elif f >= d_del:
            shown = keep
            send_lit = True
        fd = get_font(max(13, int(24 * sc)), bold=False)
        tx = ix0 + int(16 * sc)
        ty = comp_y + int(20 * sc)
        d.text((tx, ty), shown, font=fd, fill=(240, 244, 250, 250))
        sb = d.textbbox((0, 0), shown, font=fd)
        sx = tx + (sb[2] - sb[0])
        if hl_part:
            hb = d.textbbox((0, 0), hl_part, font=fd)
            hw = hb[2] - hb[0]
            _draw_rounded(d, (sx + int(2 * sc), ty - int(2 * sc), sx + hw + int(10 * sc), ty + int(32 * sc)), int(6 * sc), (255, 76, 76, 86), outline=(255, 112, 112, 235), width=max(1, int(2 * sc)))
            d.text((sx + int(6 * sc), ty), hl_part, font=fd, fill=(255, 210, 210, 250))
            sx += hw + int(10 * sc)
        if (f // max(1, ctx.fps // 3)) % 2 == 0 and f >= d_start:
            d.line([(sx + int(3 * sc), ty + int(2 * sc)), (sx + int(3 * sc), ty + int(28 * sc))], fill=_hex("#66dafa", 245), width=max(1, int(2.5 * sc)))

    # Realistic dark QWERTY keyboard
    _draw_keyboard(d, sx0 + int(4 * sc), kb_y, sw - int(8 * sc), kb_h - int(22 * sc), sc, active_key, send_lit)

    # Home indicator pill at bottom
    hi_w = int(160 * sc)
    _draw_rounded(d, (px + (pw - hi_w) // 2, sy1 - int(14 * sc), px + (pw + hi_w) // 2, sy1 - int(8 * sc)), int(4 * sc), (235, 240, 248, 210))

    # Subtle diagonal screen glass reflection sheen
    sheen = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shd = ImageDraw.Draw(sheen)
    shd.polygon([(sx0, sy0), (sx0 + int(sw * 0.42), sy0), (sx0 + int(sw * 0.14), sy1), (sx0, sy1)], fill=(255, 255, 255, 9))
    canvas = Image.alpha_composite(canvas, sheen)

    ctx.im.paste(canvas.convert("RGB"), (0, 0))


dark_chat.phase = "post"


def compare_cards(ctx, f, spec):
    """Side-by-side dual rhetoric comparison card (phase='post')."""
    f0 = ctx.t(spec["from"]) if "from" in spec else ctx.f0
    f1 = ctx.t(spec["to"]) if "to" in spec else ctx.f1
    if f < f0 or f >= f1:
        return

    w, h = ctx.im.size
    sc = w / 1920.0
    canvas = _draw_bg_glow(w, h, "#0b101b", "#66dafa")
    d = ImageDraw.Draw(canvas)

    title = spec.get("title", "同一件事 · 两种说法")
    ft = get_font(max(20, int(44 * sc)), bold=True)
    tb = d.textbbox((0, 0), title, font=ft)
    d.text(((w - (tb[2] - tb[0])) // 2, int(112 * sc)), title, font=ft, fill=(242, 246, 252, 248))

    hit_f = ctx.t(spec["hit"]) if "hit" in spec else f0 + int(ctx.fps * 0.65)
    cw, ch = int(720 * sc), int(460 * sc)
    gap = int(96 * sc)
    cy = int(248 * sc)

    for idx, side_key in enumerate(("left", "right")):
        data = spec.get(side_key, {})
        appear = f0 if idx == 0 else hit_f
        if f < appear:
            continue
        p = _ease_out((f - appear) / max(1, int(ctx.fps * 0.28)))
        cx = (w // 2 - gap // 2 - cw) if idx == 0 else (w // 2 + gap // 2)
        dy = int((1.0 - p) * 42 * sc)
        col = data.get("color", "#66dafa" if idx == 0 else "#ff6b57")
        alpha = int(245 * p)

        _draw_rounded(d, (cx, cy + dy, cx + cw, cy + dy + ch), int(28 * sc), (18, 24, 38, int(238 * p)), outline=_hex(col, int(200 * p)), width=max(2, int(3 * sc)))
        _draw_rounded(d, (cx + int(32 * sc), cy + dy + int(34 * sc), cx + int(110 * sc), cy + dy + int(42 * sc)), int(4 * sc), _hex(col, alpha))

        fl = get_font(max(16, int(30 * sc)), bold=True)
        fq = get_font(max(20, int(42 * sc)), bold=True)
        fsub = get_font(max(14, int(26 * sc)), bold=False)
        d.text((cx + int(38 * sc), cy + dy + int(68 * sc)), data.get("label", ""), font=fl, fill=_hex(col, alpha))

        qy = cy + dy + int(154 * sc)
        for line in data.get("quote", "").split("\n"):
            d.text((cx + int(38 * sc), qy), line, font=fq, fill=(244, 248, 255, alpha))
            qy += int(62 * sc)

        sub = data.get("sub", "")
        if sub:
            d.line([(cx + int(38 * sc), cy + dy + ch - int(96 * sc)), (cx + cw - int(38 * sc), cy + dy + ch - int(96 * sc))], fill=(255, 255, 255, int(30 * p)), width=max(1, int(1.5 * sc)))
            d.text((cx + int(38 * sc), cy + dy + ch - int(72 * sc)), sub, font=fsub, fill=(180, 198, 220, alpha))

    verdict = spec.get("verdict")
    if verdict and f >= hit_f + int(ctx.fps * 0.25):
        p = _ease_out((f - (hit_f + int(ctx.fps * 0.25))) / max(1, int(ctx.fps * 0.25)))
        fv = get_font(max(18, int(36 * sc)), bold=True)
        vb = d.textbbox((0, 0), verdict, font=fv)
        vw = vb[2] - vb[0] + int(84 * sc)
        vx = (w - vw) // 2
        vy = int(768 * sc)
        _draw_rounded(d, (vx, vy, vx + vw, vy + int(78 * sc)), int(22 * sc), (34, 18, 24, int(235 * p)), outline=_hex("#ff6b57", int(225 * p)), width=max(2, int(2.5 * sc)))
        d.text((vx + int(42 * sc), vy + int(18 * sc)), verdict, font=fv, fill=(255, 214, 140, int(250 * p)))

    ctx.im.paste(canvas.convert("RGB"), (0, 0))


compare_cards.phase = "post"
