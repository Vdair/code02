"""Beat Story 3.0 component kit: sets, props, fx and actor drawing.

Do not read this file to write a film. ref/guide.md lists every set, prop, fx and anchor.
Every drawing function takes (ctx, spec); ctx is film.Scene (val/step/on/pt/t/actor/p/im/cam).
Coordinates are world pixels, 1920x1080, origin top left. Looks are lifted from the 2.1.6 film 《伞》.
"""
import math
import os
import reaction
import midnight
import random
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter

from rig import Arm, Painter, person, ease, clamp

UMB, UMB_D, HANDLE, INK = '#ffca59', '#d9962b', '#7a4a26', '#1a1422'
_MAC = ['/System/Library/Fonts/PingFang.ttc', '/System/Library/Fonts/Hiragino Sans GB.ttc',
        '/System/Library/Fonts/STHeiti Medium.ttc', '/System/Library/Fonts/STHeiti Light.ttc']
_LINUX = ['/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', '/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc',
          '/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc', '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
          '/usr/share/fonts/wenquanyi/wqy-zenhei/wqy-zenhei.ttc']
FONT_FILES = {
    True: ['C:/Windows/Fonts/msyhbd.ttc', 'C:/Windows/Fonts/msyh.ttc'] + _MAC[:1]
          + ['/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc'] + _MAC[1:] + _LINUX,
    False: ['C:/Windows/Fonts/msyh.ttc'] + _MAC + _LINUX,
}


class KitError(Exception):
    pass


@lru_cache(None)
def font_file(bold=True):
    """The CJK font file used for every drawn label and, by family name, for the burned-in captions.
    BEATSTORY_FONT=<path> overrides; fontconfig (fc-match) is the last resort on Linux/macOS."""
    own = os.environ.get('BEATSTORY_FONT')
    if own:
        if not Path(own).is_file():
            raise KitError('BEATSTORY_FONT 指向的字体不存在，请改正路径或清除该变量')
        return own
    for n in FONT_FILES[bold]:
        if Path(n).is_file():
            return n
    if shutil.which('fc-match'):
        r = subprocess.run(['fc-match', '-f', '%{file}', ':lang=zh' + (':weight=bold' if bold else '')],
                           capture_output=True, text=True)
        if r.returncode == 0 and Path(r.stdout.strip()).is_file():
            return r.stdout.strip()
    raise KitError('找不到中文字体：装一个中文字体（如 Noto Sans CJK），或设置环境变量 BEATSTORY_FONT=<字体文件路径>')


def font_family():
    """Family name of font_file(), for the ASS caption style (libass finds the installed font by this name)."""
    return ImageFont.truetype(font_file(True), 20).getname()[0]


@lru_cache(None)
def font(px, bold=True):
    return ImageFont.truetype(font_file(bold), max(6, int(px)))


# ---------------------------------------------------------------- shared drawing helpers
def wtext(ctx, txt, x, y, size, fill, anchor='mm', bold=True):
    """Text in world space (scales with the camera)."""
    cam = ctx.cam
    ImageDraw.Draw(ctx.im).text(cam.p(x, y), str(txt), font=font(round(size * cam.s * cam.zoom), bold),
                                fill=fill, anchor=anchor)


def text_len(txt, size, bold=True):
    return font(size, bold).getlength(str(txt))


def stamp(ctx, txt):
    """Time card, top left of the screen. Same look in every scene."""
    cam = ctx.cam
    d = ImageDraw.Draw(ctx.im, 'RGBA')
    px = round(cam.H * 0.052)
    ft = font(px)
    x0, y0 = round(cam.W * 0.04), round(cam.H * 0.065)
    l, t, r, b = d.textbbox((x0, y0), txt, font=ft, anchor='lt')
    pad = round(px * 0.42)
    d.rounded_rectangle((l - pad, t - pad, r + pad, b + pad), radius=pad, fill=(9, 12, 26, 178))
    d.rectangle((l - pad, t - pad, l - pad + max(3, px // 7), b + pad), fill=(255, 202, 89, 230))
    d.text((x0 + px // 5, y0), txt, font=ft, fill='#fff4d9', anchor='lt')


def glow(ctx, shapes, color, alpha, blur=22):
    """Soft light. shapes in world space: ('poly', pts) or ('ell', x, y, rx, ry)."""
    if alpha <= 0.003:
        return
    cam, im = ctx.cam, ctx.im
    q = 4
    m = Image.new('L', (cam.W // q + 1, cam.H // q + 1), 0)
    d = ImageDraw.Draw(m)
    for s in shapes:
        if s[0] == 'poly':
            d.polygon([(px / q, py / q) for px, py in (cam.p(*v) for v in s[1])], fill=255)
        else:
            _, x, y, rx, ry = s
            (a, b), (c, e) = cam.p(x - rx, y - ry), cam.p(x + rx, y + ry)
            d.ellipse((a / q, b / q, c / q, e / q), fill=255)
    m = m.filter(ImageFilter.GaussianBlur(max(1, blur * cam.s * cam.zoom / q)))
    m = m.resize(im.size, Image.Resampling.BILINEAR).point(lambda v: int(v * min(1, alpha)))
    im.paste(Image.new('RGB', im.size, color), (0, 0), m)


def brighten(ctx, k):
    if abs(k - 1) > 1e-3:
        ctx.im = ImageEnhance.Brightness(ctx.im).enhance(k)


def minutes(v):
    """'18:00' -> 1080. Hours may exceed 24 to keep the hands spinning forward ('46:50')."""
    if isinstance(v, str):
        h, _, m = v.partition(':')
        try:
            return int(h) * 60 + float(m or 0)
        except ValueError:
            raise KitError(f'时间要写成 "HH:MM"，得到 {v!r}')
    return float(v)


def clock_hands(p, x, y, r, mins):
    mn = mins % 60
    hr = (mins / 60) % 12
    for ang, L, w in ((hr / 12 * 2 * math.pi, r * .5, 9), (mn / 60 * 2 * math.pi, r * .78, 6)):
        p.line([(x, y), (x + L * math.sin(ang), y - L * math.cos(ang))], w, '#22202e')
    p.circle(x, y, 7, '#c0473c')


def clock_face(d, x, y, r, face, ink, tick=(.74, .87)):
    d.ellipse((x - r, y - r, x + r, y + r), fill=face, outline=ink, width=9)
    for k in range(12):
        a = k / 12 * 2 * math.pi
        r0, r1 = r * tick[0], r * tick[1]
        d.line((x + r0 * math.sin(a), y - r0 * math.cos(a), x + r1 * math.sin(a), y - r1 * math.cos(a)),
               fill=ink, width=5 if k % 3 == 0 else 3)


def gradient(d, box, top, bot):
    x0, y0, x1, y1 = box
    for y in range(y0, y1):
        u = (y - y0) / max(1, y1 - y0)
        d.line((x0, y, x1, y), fill=tuple(int(a + (b - a) * u) for a, b in zip(top, bot)))


def skyline(d, box, bld, lit, seed, wrange=(50, 130), hrange=(80, 300), step=(18, 24), win=(7, 10),
            colors=('#f3c27a', '#e9a65f', '#8fb1d4')):
    x0, y0, x1, y1 = box
    rng = random.Random(seed)
    x = x0
    while x < x1:
        w, h = rng.randint(*wrange), rng.randint(*hrange)
        d.rectangle((x, y1 - h, min(x1, x + w), y1), fill=bld)
        if lit:
            for i in range(x + 8, min(x1, x + w) - 8, step[0]):
                for j in range(y1 - h + 12, y1 - 10, step[1]):
                    if rng.random() < lit:
                        d.rectangle((i, j, i + win[0], j + win[1]), fill=rng.choice(colors))
        x += w + 4


def hexrgb(c):
    c = c.lstrip('#')
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def mrect(p, x, dx, y, w, h, col, r=0, fc=1):
    """rect at x+dx (mirrored about x when fc=-1)."""
    x0 = x + dx if fc >= 0 else x - dx - w
    p.rect(x0, y, w, h, col, r)


def chair(p, x, col, fc=1, wheel='#0d0f1a'):
    """Office chair, side view; x = sitter's neck x, fc = sitter's facing."""
    mrect(p, x, -212, 598, 72, 306, col, 26, fc)
    p.line([(x - fc * 176, 896), (x - fc * 70, 928)], 16, col)
    mrect(p, x, -184, 900, 336, 40, col, 14, fc)
    p.line([(x - fc * 10, 940), (x - fc * 10, 990)], 18, col)
    p.line([(x - fc * 120, 996), (x + fc * 100, 996)], 14, col)
    for wx in (x - fc * 120, x + fc * 100):
        p.circle(wx, 1003, 9, wheel)


def cafe_chair(p, x, col, fc=1):
    mrect(p, x, -206, 610, 22, 300, col, 8, fc)
    mrect(p, x, -200, 890, 290, 24, col, 8, fc)
    for dx in (-190, 64):
        mrect(p, x, dx, 914, 14, 92, col, 4, fc)


# ---------------------------------------------------------------- actors
class _Bend:
    """Rotate the torso around the hip. Keep leg and wrist targets in world space."""
    def __init__(self, cam, x, y, angle):
        self.cam, self.x, self.y = cam, x, y
        self.c, self.s = math.cos(angle), math.sin(angle)
        self.n = cam.n

    def point(self, xy, inverse=False):
        x, y = xy[0]-self.x, xy[1]-self.y
        s = -self.s if inverse else self.s
        return self.x+x*self.c-y*s, self.y+x*s+y*self.c

    def p(self, x, y):
        return self.cam.p(*self.point((x,y)))


def actor_geo(ctx, a, look, at):
    """Named body points of one actor at the current frame (hands excluded)."""
    x, y = at
    y += ctx.val(a.get('drop'), 0)
    lean, tilt = ctx.val(a.get('lean'), 0), ctx.val(a.get('tilt'), 0)
    s, fc = look.scale, (look.facing or 1)
    g = clamp(float(getattr(look, 'girth', 1.0) or 1.0), .65, 1.7)
    if a.get('react'):
        v=reaction.response(ctx,'flinch')*a['react']
        lean-=v*21
        y-=v*10
        tilt-=.22*v
    k = s / 1.4
    nx = x + lean * s
    head = (nx + math.sin(tilt) * 70 * s, y - 70 * s * math.cos(tilt))
    sh = (nx + fc * 22 * s * g, y + 34 * s)

    def front(dy):
        """On the torso's front outline at neck+dy*s, 4*s inside it (torso: 92*s at the shoulder → 104*s at the hem)."""
        u = (dy - 34) / 246
        return ((nx + fc * 92 * s * g) * (1 - u) + (x + fc * 104 * s * g) * u - fc * 4 * s * g, y + dy * s)
    seated = a.get('pose', 'seated') == 'seated'  # seated: thigh top meets the torso at 235*s
    g = dict(look=look, x=x, y=y, lean=lean, tilt=tilt, s=s, fc=fc, neck=(nx, y), head=head, shoulder=sh,
                mouth=(head[0] + fc * 58 * s, head[1] + 22 * s), read=(sh[0] + fc * 160, sh[1] + 90),
                chest=(nx + fc * 40 * s, y + 120 * s), rest=(sh[0] + fc * 55 * k, sh[1] + 240 * k),
                lap=(x + fc * 150 * k, y + 330 * k), top=(head[0], head[1] - 64 * s),
                waist=front(200 if seated else 220), hip=front(235 if seated else 266))
    angle = fc * 1.02 * ctx.val(a.get('slump'), 0)
    if angle:
        bend = _Bend(ctx.cam, x, y + 252*s, angle)
        for key in ('head','neck','shoulder','mouth','read','chest','rest','lap','waist','hip'):
            g[key] = bend.point(g[key])
        g['top'] = (g['head'][0], g['head'][1]-64*s)
        g['_bend'] = bend
    return g


def back_leg(look):
    """The far leg. Dark silhouettes keep the fixed navy (their intended shading, unchanged); a recoloured, lighter
    character (an art pass) gets its own body colour darkened, so a warm palette does not grow one navy leg."""
    r, g, b = (v / 255 for v in hexrgb(look.body)[:3])
    return '#0b1224' if .2126 * r + .7152 * g + .0722 * b < .2 else shade(look.body, .7)


def legs_seated(p, look, x, y, floor):
    fc, k = look.facing or 1, look.scale / 1.4
    w = k * math.sqrt(clamp(float(getattr(look, 'girth', 1.0) or 1.0), .65, 1.7))
    hip, knee = (x - fc * 20 * k, y + 352 * k), (x + fc * 170 * k, y + 368 * k)
    foot, toe = (x + fc * 186 * k, floor), (x + fc * 252 * k, floor + 3)
    for col, g in ((look.rim, 3), (look.body, 0)):
        p.line([hip, knee, foot], 66 * w + 2 * g, col)
        p.line([foot, toe], 30 * w + 2 * g, col)


def legs_standing(p, look, x, y, lean):
    fc, k = look.facing or 1, look.scale / 1.4
    w = k * math.sqrt(clamp(float(getattr(look, 'girth', 1.0) or 1.0), .65, 1.7))
    top = y + 372 * k
    for dx, col in ((26, back_leg(look)), (-8, look.body)):
        pts = [(x + fc * dx * k + lean * .25, top), (x + fc * dx * k + fc * 6, 1120)]
        p.line(pts, 76 * w, look.rim if col == look.body else col)
        p.line(pts, 70 * w, col)


def draw_actor(ctx, a, g, part, floor):
    """part: 'body' (legs, far arm, torso, head; near arm too when arms are 'back') or 'arms'."""
    look, p = g['look'], ctx.p
    hands = ctx.hands(a['who'])
    hr = a.get('hand', look_extra(ctx, a['who'], 'hand', 17))
    back = ctx.step(a.get('arms'), 'front') == 'back'
    bend = g.get('_bend')
    def arm(u, v, target):
        if bend:
            scale, fc = g['s'], g['fc']
            x, y = g['x']+g['lean']*scale, g['y']
            sx, sy = bend.point((x+fc*u*scale, y+v*scale))
            u, v = fc*(sx-x)/scale, (sy-y)/scale
        return Arm((u, v), target, hand=hr)
    near = [arm(22, 34, hands[0])] if hands else []
    if part == 'body':
        pose = a.get('pose', 'seated')
        if pose == 'seated':
            legs_seated(p, look, g['x'], g['y'], floor)
        elif pose == 'standing':
            if ctx.film.motion:
                x,y,lean=g['x'],g['y'],g['lean']
                k=look.scale/1.4
                w=k*math.sqrt(clamp(float(getattr(look,'girth',1.0) or 1.0),.65,1.7))
                for side,col in [(-1,back_leg(look)),(1,look.body)]:
                    hip=(x+side*33*k+lean*.32,y+366*k)
                    knee=(x+side*43*k,(hip[1]+floor)/2)
                    foot=(x+side*52*k,floor-20*k)
                    p.line([hip,knee,foot],66*w,look.rim)
                    p.line([hip,knee,foot],60*w,col)
                    p.line([foot,(foot[0]+(look.facing or 1)*37*k,foot[1])],39*w,col)
            else:
                legs_standing(p, look, g['x'], g['y'], g['lean'])
        if len(hands) > 1:
            person(p, look, g['x'], g['y'], lean=g['lean'], arms=[arm(-14, 30, hands[1])], layer='arms')
        body = Painter(p.d, bend) if bend else p
        gaze = ctx.gaze(a['who'])
        if bend and gaze is not None:
            gaze = bend.point(gaze, inverse=True)
        person(body, look, g['x'], g['y'], lean=g['lean'], tilt=g['tilt'], gaze=gaze, layer='body',
               eye=ctx.step(a.get('eyes'), 'open'), glasses_slip=ctx.val(a.get('glasses_slip'), 0))
        if look_extra(ctx, a['who'], 'tie', False):
            s, nx = g['s'], g['x'] + g['lean']*g['s']
            body.line([(nx, g['y'] + 21 * s), (nx + 4 * g['fc'], g['y'] + 88 * s)], 15, look.accent)
        if back and near:
            person(p, look, g['x'], g['y'], lean=g['lean'], arms=near, layer='arms')
    elif part == 'arms' and near and not back:
        person(p, look, g['x'], g['y'], lean=g['lean'], arms=near, layer='arms')


def look_extra(ctx, who, key, default):
    return ctx.film.cast_extra.get(who, {}).get(key, default)


# ---------------------------------------------------------------- sets
class SetDef:
    def __init__(self, name, variants, anchors, keys=(), bg=None, back=None, occlude=None, glow=None,
                 cam=(960, 540, 1.0), window=None, floor=1000):
        self.name, self.variants, self.anchors, self.keys = name, variants, anchors, set(keys)
        self._bg, self.back, self.occlude, self.glow = bg, back, occlude, glow
        self.cam, self.window, self.floor = cam, window, floor

    def bg(self, ctx, variant, spec):
        return self._bg(variant, spec) if self._bg else Image.new('RGB', (1920, 1080), '#20243a')


# office ---------------------------------------------------------
OFFICE = {
    'dusk': dict(wall='#3b3452', top=(50, 42, 92), bot=(244, 152, 98), bld='#2b2646', lit=.33, frame='#1d1930',
                 floor='#2a2438', edge='#4e4566', desk='#6e4a3e', desk_hi='#d9925e', mug='#e6dfd1', pot='#b1583f',
                 leaf='#4f9a6a', face='#efe7da', chair='#252940', clock='18:00'),
    'night': dict(wall='#1d2036', top=(10, 14, 34), bot=(36, 36, 74), bld='#14172e', lit=.16, frame='#101226',
                  floor='#141626', edge='#262a44', desk='#3a2b2b', desk_hi='#6a4a3e', mug='#6d6a70', pot='#4a2f2b',
                  leaf='#22402f', face='#55576a', chair='#14172a', clock='20:40'),
    'morning': dict(wall='#cdd5dc', top=(148, 198, 236), bot=(248, 238, 208), bld='#8fa7be', lit=0, frame='#7b8592',
                    floor='#a99c8e', edge='#8c8073', desk='#8a5f4a', desk_hi='#e6b48a', mug='#e6dfd1', pot='#b1583f',
                    leaf='#4f9a6a', face='#f6f2ea', chair='#252940', clock='09:30'),
    'day': dict(wall='#dfe3e8', top=(120, 180, 230), bot=(205, 228, 245), bld='#9db3c8', lit=0, frame='#8a94a2',
                floor='#b5a898', edge='#978a7c', desk='#8a5f4a', desk_hi='#e6b48a', mug='#f0ece4', pot='#b1583f',
                leaf='#4f9a6a', face='#f6f2ea', chair='#2b3048', clock='14:00'),
}


@lru_cache(None)
def bg_office(kind):
    c = OFFICE[kind]
    im = Image.new('RGB', (1920, 1080), c['wall'])
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = 140, 110, 1180, 560
    gradient(d, (x0, y0, x1, y1), c['top'], c['bot'])
    skyline(d, (x0, y0, x1, y1), c['bld'], c['lit'], 7)
    fr = c['frame']
    d.rectangle((x0 - 16, y0 - 16, x1 + 16, y1 + 16), outline=fr, width=16)
    for mx in (x0 + (x1 - x0) // 3, x0 + 2 * (x1 - x0) // 3):
        d.rectangle((mx - 7, y0, mx + 7, y1), fill=fr)
    d.rectangle((x0 - 30, y1 + 10, x1 + 30, y1 + 26), fill=fr)
    d.rectangle((0, 1010, 1920, 1080), fill=c['floor'])
    d.rectangle((0, 1006, 1920, 1012), fill=c['edge'])
    d.rectangle((870, 690, 1700, 714), fill=c['desk'])
    d.rectangle((870, 690, 1700, 693), fill=c['desk_hi'])
    for lx in (900, 1644):
        d.rectangle((lx, 714, lx + 26, 1010), fill=c['desk'])
    d.rounded_rectangle((1404, 630, 1458, 690), radius=8, fill=c['mug'])
    d.arc((1446, 642, 1482, 676), -90, 90, fill=c['mug'], width=8)
    d.polygon([(1556, 640), (1604, 640), (1596, 690), (1564, 690)], fill=c['pot'])
    for lx, ly, rx, ry in ((1560, 600, 14, 40), (1594, 596, 14, 42), (1578, 584, 13, 46), (1544, 618, 12, 28), (1612, 616, 12, 28)):
        d.ellipse((lx - rx, ly - ry, lx + rx, ly + ry), fill=c['leaf'])
    clock_face(d, 1520, 230, 70, c['face'], '#262236', tick=(52 / 70, 62 / 70))
    return im


def office_back(ctx, spec, variant):
    c = OFFICE[variant]
    clock_hands(ctx.p, 1520, 230, 62, ctx.val(spec.get('clock'), minutes(c['clock']), conv=minutes))
    ch = spec.get('chair', 0)
    if ch is not False:
        chair(ctx.p, 680 + ctx.val(ch, 0), c['chair'])


# home -----------------------------------------------------------
HOME = {
    'eve': dict(wall='#2c3150', top=(16, 22, 52), bot=(58, 62, 112), bld='#171b36', lit=.34, frame='#151829',
                cur='#5d3e5a', face='#e9e2d4', floor='#1d2036', rug='#3c2f4f', lamp='#2a2a3c', shade='#f3d39a',
                sofa='#3e4470', cush='#4c5384', glow=.2, rain='#7d93c6', paper='#f1ece2', head='#d2483d', ink='#262634',
                clock='21:40'),
    'night_lamp': dict(wall='#262a46', top=(20, 26, 50), bot=(46, 52, 86), bld='#171b36', lit=.26, frame='#151829',
                       cur='#523854', face='#dcd5c8', floor='#1a1c31', rug='#352a47', lamp='#2a2a3c', shade='#e9c88e',
                       sofa='#383e66', cush='#454b78', glow=.15, rain='#7d93c6', paper='#f1ece2', head='#d2483d',
                       ink='#262634', clock='23:00'),
    'dark': dict(wall='#12152a', top=(6, 8, 20), bot=(20, 22, 44), bld='#0b0d1c', lit=.05, frame='#090b16',
                 cur='#21172a', face='#4c4d5e', floor='#0b0c17', rug='#16121f', lamp='#121220', shade='#3a3546',
                 sofa='#1a1d33', cush='#20243d', glow=0, rain='#4a5884', paper='#55566a', head='#5a2a2a', ink='#1b1b26',
                 clock='03:00'),
}
HX = 700


@lru_cache(None)
def bg_home(kind):
    c = HOME[kind]
    im = Image.new('RGB', (1920, 1080), c['wall'])
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = 1240, 140, 1780, 620
    gradient(d, (x0, y0, x1, y1), c['top'], c['bot'])
    skyline(d, (x0, y0, x1, y1), c['bld'], c['lit'], 11, (40, 110), (90, 330), (16, 22), (6, 9),
            ('#f3c27a', '#e9a65f', '#a8c4e6'))
    fr = c['frame']
    d.rectangle((x0 - 14, y0 - 14, x1 + 14, y1 + 14), outline=fr, width=14)
    d.rectangle(((x0 + x1) // 2 - 6, y0, (x0 + x1) // 2 + 6, y1), fill=fr)
    d.rectangle((x0 - 90, y0 - 40, x0 - 20, 660), fill=c['cur'])
    d.rectangle((x1 + 20, y0 - 40, x1 + 90, 660), fill=c['cur'])
    clock_face(d, 930, 230, 85, c['face'], '#1a1828', tick=(62 / 85, 74 / 85))
    d.rectangle((0, 1010, 1920, 1080), fill=c['floor'])
    d.ellipse((260, 990, 1400, 1060), fill=c['rug'])
    d.rectangle((242, 420, 256, 1010), fill=c['lamp'])
    d.ellipse((200, 998, 300, 1018), fill=c['lamp'])
    d.polygon([(190, 420), (310, 420), (282, 330), (218, 330)], fill=c['shade'])
    d.rounded_rectangle((HX - 236, 600, HX - 120, 960), radius=36, fill=c['sofa'])
    d.rounded_rectangle((HX - 236, 878, HX + 178, 962), radius=28, fill=c['cush'])
    d.rectangle((HX - 246, 950, HX + 190, 1004), fill=c['sofa'])
    return im


def rain(ctx, box, color, n=34):
    x0, y0, x1, y1 = box
    g = ctx.f * ctx.k60
    for i in range(n):
        x = x0 + 12 + ((i * 137 + g * 7) % max(1, x1 - x0 - 24))
        y = y0 + 10 + ((i * 89 + g * 29) % max(1, y1 - y0 - 50))
        ctx.p.line([(x, y), (x - 7, y + 34)], 2, color, caps=False)


def amount(ctx, v, default=0.0):
    """0..1 from true/false, an on-spec ("cue", [a,b], [[t,true],...]) or a number / number track."""
    if v is None:
        return default
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return float(v)
    if (isinstance(v, list) and v and all(isinstance(e, list) and len(e) in (2, 3) and isinstance(e[1], (int, float))
                                          and not isinstance(e[1], bool) for e in v)):
        return clamp(ctx.val(v), 0, 1)
    return float(ctx.on(v))


def mark_amount(ctx, v):
    """Calendar ring: true = drawn; "cue" = draws itself in over ~14 frames from that cue; else on-spec."""
    if v is None or v is False:
        return 0.0
    if v is True:
        return 1.0
    if isinstance(v, (int, str)):
        return clamp((ctx.f - ctx.t(v)) / ctx.fr(14), 0, 1)
    return float(ctx.on(v))


def ring(ctx, x, y, rx, ry, u, color, w=7):
    """Hand-drawn ring (slightly more than one turn), u = 0..1 drawn so far."""
    if u <= 0:
        return
    n = max(2, int(40 * u))
    pts = [(x + rx * (1 + .05 * k / 40) * math.cos(a), y + ry * math.sin(a))
           for k in range(n + 1) for a in [math.radians(-150 + 400 * u * k / n)]]
    ctx.p.line(pts, w, color)


def calendar(ctx, x0, y0, days, month, paper, head, ink, mark=0.0, mark_color='#ffc23a'):
    p, f = ctx.p, ctx.f
    p.rect(x0 + 4, y0 + 6, 220, 270, '#141626', 8)
    p.rect(x0, y0, 220, 270, paper, 8)
    p.rect(x0, y0, 220, 58, head, 8)
    ks = ctx.track(days)
    flip = None
    for (t0, v0), (t1, v1) in zip(ks, ks[1:]):
        if v1 != v0 and t1 - ctx.fr(8) <= f < t1 + ctx.fr(6):
            flip = (t1, v0)
    shown = ctx.step(days, '', at=f + ctx.fr(2))
    wtext(ctx, shown, x0 + 110, y0 + 166, 150, ink)
    if flip:
        t1, old = flip
        u = ease((f - (t1 - ctx.fr(8))) / ctx.fr(14))
        bot = (y0 + 270) - 212 * u
        if bot > y0 + 62:
            p.rect(x0, y0 + 58, 220, bot - (y0 + 58), '#ece6da', 4)
            if bot - (y0 + 58) > 150:
                wtext(ctx, old, x0 + 110, y0 + 166, 150, '#262634')
        p.poly([(x0, bot), (x0 + 220, bot), (x0 + 204 + 30 * u, bot - 34 * u), (x0 + 16 - 30 * u, bot - 34 * u)], '#d9d2c4')
    elif mark > 0:
        ring(ctx, x0 + 110, y0 + 166, 86, 70, mark, mark_color)
    wtext(ctx, month, x0 + 110, y0 + 29, 30, '#fff2ea')


def cal_spec(v):
    if isinstance(v, dict):
        return v.get('days', [[0, '六']]), v.get('month', '十二月')
    return v, '十二月'


def home_back(ctx, spec, variant):
    c = HOME[variant]
    if ctx.on(spec.get('rain'), False):
        rain(ctx, (1240, 140, 1780, 620), c['rain'])
    if spec.get('calendar') is not False:
        cal = spec.get('calendar', [[0, '六']])
        days, month = cal_spec(cal)
        mk = mark_amount(ctx, cal.get('mark')) if isinstance(cal, dict) else 0.0
        calendar(ctx, 446, 170, days, month, c['paper'], c['head'], c['ink'], mk)
    clock_hands(ctx.p, 930, 230, 85, ctx.val(spec.get('clock'), minutes(c['clock']), conv=minutes))


def home_glow(ctx, spec, variant):
    c = HOME[variant]
    if ctx.on(spec.get('lamp'), variant != 'dark'):
        glow(ctx, [('ell', 250, 380, 330, 300)], '#ffcf8a', c['glow'] or .12, 60)


# boss office ----------------------------------------------------
@lru_cache(None)
def bg_boss(kind='day'):
    im = Image.new('RGB', (1920, 1080), '#d6cfc4')
    d = ImageDraw.Draw(im)
    y0, y1 = 70, 640
    for y in range(y0, y1):
        u = (y - y0) / (y1 - y0)
        d.line((0, y, 1920, y), fill=(int(166 + 80 * u), int(208 + 28 * u), int(240 - 30 * u)))
    rng = random.Random(5)
    for col, lo, hi in (('#aebfd0', 220, 470), ('#8ea3b7', 330, 560)):
        x = 0
        while x < 1920:
            w, h = rng.randint(70, 170), rng.randint(lo, hi)
            d.rectangle((x, y1 - (h - 200), x + w, y1), fill=col)
            x += w + rng.randint(4, 30)
    for y in range(y0, 190, 22):
        d.line((0, y, 1920, y), fill='#eef2f4', width=12)
    for mx in range(0, 1921, 480):
        d.rectangle((mx - 9, y0, mx + 9, y1), fill='#6c7480')
    d.rectangle((0, y0 - 12, 1920, y0), fill='#6c7480')
    d.rectangle((0, y1, 1920, y1 + 14), fill='#6c7480')
    d.rectangle((0, y1 + 14, 1920, 1080), fill='#c6bdb0')
    d.polygon([(110, 900), (210, 900), (196, 1080), (124, 1080)], fill='#8b5a44')
    for lx, ly, rx, ry in ((130, 820, 22, 90), (186, 800, 24, 100), (160, 760, 20, 110), (100, 860, 18, 60), (222, 858, 18, 60)):
        d.ellipse((lx - rx, ly - ry, lx + rx, ly + ry), fill='#4a8a60')
    d.rounded_rectangle((1520, 360, 1690, 800), radius=46, fill='#3a2a2a')
    d.rounded_rectangle((1532, 372, 1678, 790), radius=40, fill='#46302f')
    return im


def boss_desk(ctx, spec, variant):
    p = ctx.p
    p.rect(1010, 700, 880, 28, '#4b3530')
    p.rect(1010, 700, 880, 4, '#a5735e')
    p.rect(1030, 728, 840, 400, '#3a2925')
    p.rect(1060, 760, 780, 6, '#4a3530')
    if spec.get('papers', True):
        p.poly([(1150, 694), (1300, 690), (1306, 700), (1146, 700)], '#f4f1ea')
        p.rect(1664, 648, 40, 52, '#2c3240', 6)
        for k, col in enumerate(('#e0644f', '#5aa0e6', '#f2c14e')):
            p.line([(1672 + k * 12, 650), (1668 + k * 14, 618)], 5, col)
        p.rect(1770, 470, 22, 200, '#1f222b', 6)
        p.rect(1760, 668, 70, 10, '#1f222b', 4)


# phone close-up -------------------------------------------------
SCREEN = (452, 72, 1468, 1470)


@lru_cache(None)
def bg_phone(mode, date, time, title):
    im = Image.new('RGB', (1920, 1080), '#6d4636')
    d = ImageDraw.Draw(im)
    rng = random.Random(3)
    for _ in range(26):
        y = rng.randrange(0, 1080)
        d.line((0, y, 1920, y + rng.randrange(-30, 30)), fill='#5f3d30', width=rng.randrange(2, 6))
    d.rounded_rectangle((420, 40, 1500, 1500), radius=120, fill='#151a2b', outline='#5f6a8c', width=8)
    x0, y0, x1, y1 = SCREEN
    sc = Image.new('RGB', (x1 - x0, y1 - y0))
    sd = ImageDraw.Draw(sc)
    for y in range(y1 - y0):
        u = y / (y1 - y0)
        col = (int(26 + 40 * u), int(34 + 6 * u), int(78 + 30 * u)) if mode == 'lock' else (233, 237, 243)
        sd.line((0, y, x1 - x0, y), fill=col)
    if mode == 'chat':
        sd.rectangle((0, 0, x1 - x0, 140), fill='#f7f8fa')
        sd.line((0, 140, x1 - x0, 140), fill='#d5d9e0', width=3)
        sd.text(((x1 - x0) // 2, 84), title, font=font(54), fill='#151a28', anchor='mm')
        sd.text((60, 84), '‹', font=font(80), fill='#151a28', anchor='lm')
        sd.rectangle((0, 700, x1 - x0, y1 - y0), fill='#f7f8fa')
        sd.line((0, 700, x1 - x0, 700), fill='#d5d9e0', width=3)
        sd.rounded_rectangle((40, 724, x1 - x0 - 160, 800), radius=30, fill='#ffffff', outline='#d5d9e0', width=3)
        sd.rounded_rectangle((x1 - x0 - 140, 724, x1 - x0 - 40, 800), radius=30, fill='#57b26a')
        sd.text((x1 - x0 - 90, 762), '发送', font=font(34), fill='#ffffff', anchor='mm')
    mask = Image.new('L', sc.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, sc.size[0], sc.size[1]), radius=96, fill=255)
    im.paste(sc, (x0, y0), mask)
    if mode == 'lock':
        d.text((960, 140), date, font=font(40, False), fill='#c9d2f0', anchor='mm')
        d.text((960, 262), time, font=font(170), fill='#f4f6ff', anchor='mm')
    return im


def fit(txt, size, width, bold=True):
    L = text_len(txt, size, bold)
    return size if L <= width else max(24, size * width / L)


def phone_back(ctx, spec, variant):
    mode = spec.get('mode', 'lock')
    p, f = ctx.p, ctx.f
    if mode == 'lock':
        notes = spec.get('notify', [])
        notes = [notes] if isinstance(notes, dict) else notes
        for i, n in enumerate(notes):
            a = ctx.t(n.get('at', ctx.f0))
            if f < a:
                continue
            dy = ctx.val([[a, -250], [a + ctx.fr(9), 0]], 0)
            y0 = 392 + i * 262 + dy
            p.rect(436, y0 + 6, 1048, 236, '#0b0e1a', 52)
            p.rect(430, y0, 1060, 232, '#eef1f7', 52)
            p.rect(468, y0 + 36, 104, 104, n.get('icon', '#ff7762'), 26)
            p.circle(520, y0 + 86, 30, '#ffffff')
            p.poly([(500, y0 + 104), (492, y0 + 126), (518, y0 + 112)], '#ffffff')
            wtext(ctx, n.get('sender', ''), 604, y0 + 64, 58, '#151a28', 'lm')
            wtext(ctx, n.get('label', '现在'), 1452, y0 + 64, 38, '#7a8194', 'rm', bold=False)
            msg = n.get('message', '')
            wtext(ctx, msg, 604, y0 + 160, fit(msg, 72, 850), '#151a28', 'lm')
        return
    chat = spec.get('chat', {})
    shown = [m for m in chat.get('msgs', []) if f >= ctx.t(m.get('at', ctx.f0))]
    y = 270 - max(0, 270 + len(shown) * 148 - 36 - 750)
    last_out = None
    for m in shown:
        a = ctx.t(m.get('at', ctx.f0))
        gone = m.get('deleted') is not None and f >= ctx.t(m['deleted'])
        txt = '此消息已撤回' if gone else m.get('text', '')
        side = m.get('side', 'in')
        size = fit(txt, 40 if gone else 52, 700, False)
        w = text_len(txt, size, False) + 64
        h = 112
        dy = ctx.val([[a, 30], [a + ctx.fr(6), 0]], 0)
        if side == 'out':
            x0 = 1420 - w
            p.rect(x0, y + dy, w, h, '#dfe3ea' if gone else '#a5e7a0', 28)
            last_out = (1420, y + h)
        else:
            p.circle(510, y + 56 + dy, 38, chat.get('avatar', '#ff7762'))
            x0 = 566
            p.rect(x0, y + dy, w, h, '#ffffff', 28)
        wtext(ctx, txt, x0 + 32, y + 56 + dy, size, '#8a90a0' if gone else '#151a28', 'lm', bold=False)
        y += h + 36
    if y > 750:
        p.rect(452, 72, 1016, 140, '#f7f8fa')
        wtext(ctx, chat.get('title', ''), 960, 156, 54, '#151a28')
    if last_out and chat.get('read') is not None and f >= ctx.t(chat['read']):
        wtext(ctx, '已读', last_out[0], last_out[1] + 26, 32, '#8a90a0', 'rm', bold=False)
    inp = spec.get('input') or chat.get('input')
    if inp:
        txt = inp.get('text', '')
        a, b = ctx.t(inp.get('from', ctx.f0)), ctx.t(inp.get('to', ctx.f0 + 30))
        n = len(txt) * clamp((f - a) / max(1, b - a))
        if inp.get('clear') is not None:
            c = ctx.t(inp['clear'])
            n = min(n, len(txt) * (1 - clamp((f - c) / ctx.fr(4 * max(1, len(txt))))))
        typed = txt[:int(round(n))]
        wtext(ctx, typed + ('|' if (f // max(1, ctx.fr(15))) % 2 == 0 else ''), 530, 834, 44, '#151a28', 'lm', bold=False)


# meeting --------------------------------------------------------
MEET = {
    'day': dict(wall='#c9ced8', top=(150, 195, 232), bot=(225, 234, 242), bld='#9fb2c6', lit=0, frame='#6c7480',
                floor='#a99c8e', table='#6b4a3c', hi='#c88f68', panel='#4d3429', chair='#2b3048', face='#f6f2ea', clock='10:00'),
    'night': dict(wall='#23273f', top=(10, 14, 34), bot=(36, 36, 74), bld='#14172e', lit=.2, frame='#101226',
                  floor='#141626', table='#3a2b2b', hi='#6a4a3e', panel='#2a1f1d', chair='#14172a', face='#55576a', clock='21:00'),
}


@lru_cache(None)
def bg_meeting(kind):
    c = MEET[kind]
    im = Image.new('RGB', (1920, 1080), c['wall'])
    d = ImageDraw.Draw(im)
    box = (300, 100, 1620, 470)
    gradient(d, box, c['top'], c['bot'])
    skyline(d, box, c['bld'], c['lit'], 9)
    d.rectangle((box[0] - 14, box[1] - 14, box[2] + 14, box[3] + 14), outline=c['frame'], width=14)
    for mx in (740, 1180):
        d.rectangle((mx - 7, box[1], mx + 7, box[3]), fill=c['frame'])
    clock_face(d, 1770, 190, 70, c['face'], '#262236', tick=(52 / 70, 62 / 70))
    d.rectangle((0, 1010, 1920, 1080), fill=c['floor'])
    return im


def meeting_back(ctx, spec, variant):
    c = MEET[variant]
    clock_hands(ctx.p, 1770, 190, 62, ctx.val(spec.get('clock'), minutes(c['clock']), conv=minutes))
    for x, fc in ((520, 1), (1400, -1)):
        mrect(ctx.p, x, -212, 548, 72, 200, c['chair'], 26, fc)


def meeting_table(ctx, spec, variant):
    c, p = MEET[variant], ctx.p
    p.rect(300, 690, 1320, 26, c['table'])
    p.rect(300, 690, 1320, 4, c['hi'])
    p.rect(330, 716, 1260, 300, c['panel'])
    p.rect(360, 750, 1200, 6, c['table'])


# cafe -----------------------------------------------------------
CAFE = {
    'day': dict(wall='#e8dccb', top=(160, 205, 235), bot=(235, 240, 235), bld='#a9bccd', lit=0, frame='#5a4636',
                floor='#8c6f58', edge='#6e5644', table='#2f2a33', hi='#6b6270', chair='#4a3328', lamp='#2f2a33',
                bulb='#ffe2a8', glow=.14),
    'night': dict(wall='#3a2f35', top=(14, 16, 38), bot=(48, 40, 70), bld='#1a1a30', lit=.3, frame='#22181a',
                  floor='#2a2024', edge='#3c2e30', table='#1b171e', hi='#4a4250', chair='#2e211c', lamp='#1b171e',
                  bulb='#ffd48a', glow=.3),
}


@lru_cache(None)
def bg_cafe(kind):
    c = CAFE[kind]
    im = Image.new('RGB', (1920, 1080), c['wall'])
    d = ImageDraw.Draw(im)
    box = (260, 120, 1660, 560)
    gradient(d, box, c['top'], c['bot'])
    skyline(d, box, c['bld'], c['lit'], 13, (60, 150), (60, 260))
    d.rectangle((box[0] - 16, box[1] - 16, box[2] + 16, box[3] + 16), outline=c['frame'], width=16)
    for mx in (727, 1193):
        d.rectangle((mx - 8, box[1], mx + 8, box[3]), fill=c['frame'])
    d.rectangle((box[0] - 30, box[3] + 10, box[2] + 30, box[3] + 30), fill=c['frame'])
    d.rectangle((0, 1010, 1920, 1080), fill=c['floor'])
    d.rectangle((0, 1006, 1920, 1012), fill=c['edge'])
    d.line((960, 0, 960, 150), fill=c['lamp'], width=6)
    d.polygon([(920, 150), (1000, 150), (1050, 220), (870, 220)], fill=c['lamp'])
    d.ellipse((935, 205, 985, 235), fill=c['bulb'])
    d.polygon([(1780, 900), (1860, 900), (1850, 1010), (1790, 1010)], fill='#8b5a44')
    for lx, ly, rx, ry in ((1800, 830, 22, 80), (1842, 812, 24, 92), (1820, 780, 20, 100)):
        d.ellipse((lx - rx, ly - ry, lx + rx, ly + ry), fill='#4a8a60')
    return im


def cafe_back(ctx, spec, variant):
    c = CAFE[variant]
    for x, fc in ((600, 1), (1320, -1)):
        cafe_chair(ctx.p, x, c['chair'], fc)


def cafe_table(ctx, spec, variant):
    c, p = CAFE[variant], ctx.p
    p.rect(952, 700, 16, 300, c['table'])
    p.ellipse(960, 1002, 80, 10, c['table'])
    p.rect(790, 682, 340, 20, c['table'], 8)
    p.rect(796, 682, 328, 4, c['hi'])


def cafe_glow(ctx, spec, variant):
    c = CAFE[variant]
    if ctx.on(spec.get('lamp'), True):
        glow(ctx, [('poly', [(900, 220), (1020, 220), (1230, 720), (690, 720)])], '#ffd9a0', c['glow'], 50)


# dining (home) ----------------------------------------------------
DINING = {
    'eve': dict(wall='#5b4239', stripe='#634940', wains='#3f2d28', rail='#80604c', floor='#3b2a23', plank='#2f211b',
                top=(34, 34, 74), bot=(150, 96, 104), bld='#241f3c', lit=.32, frame='#3a2a22', cur='#9a5444',
                table='#5e3b2a', cloth='#d8c3a0', hem='#b4503b', chair='#4b3024', kitchen='#f1d49c', tile='#d9b97f',
                counter='#a87a52', cab='#7d5a40', fridge='#e6dfd2', trim='#6e4c38', shade='#d99a52', bulb='#ffe2a6',
                glow=.3, photo='#c49a72', pic='#2b1e19', lamp=True),
    'day': dict(wall='#d9c4a4', stripe='#d2bc9b', wains='#a98d6e', rail='#efe0c6', floor='#8e6d52', plank='#7d5f47',
                top=(130, 186, 232), bot=(214, 232, 244), bld='#a2b6c8', lit=0, frame='#8a6c52', cur='#c4765e',
                table='#7d5236', cloth='#efe4cf', hem='#c4604a', chair='#6b4630', kitchen='#f4ead8', tile='#e6d8bd',
                counter='#b98d64', cab='#9b7354', fridge='#f2eee6', trim='#9b7658', shade='#c98c4a', bulb='#fff0cf',
                glow=.12, photo='#d8b48c', pic='#5a4232', lamp=False),
    'night': dict(wall='#2f2329', stripe='#34272d', wains='#241a1e', rail='#4a3830', floor='#1f1715', plank='#191210',
                  top=(10, 12, 30), bot=(30, 28, 58), bld='#121226', lit=.22, frame='#1e1614', cur='#5a3230',
                  table='#3e271d', cloth='#a8967a', hem='#7a3a2c', chair='#2e1e17', kitchen='#e8c47e', tile='#c9a668',
                  counter='#8a6040', cab='#5e4230', fridge='#cfc8bb', trim='#4a3226', shade='#c98a46', bulb='#ffd894',
                  glow=.34, photo='#8a6c54', pic='#1a1210', lamp=True),
}
KITCHEN = (1540, 250, 1800, 1006)


@lru_cache(None)
def bg_dining(kind):
    c = DINING[kind]
    im = Image.new('RGB', (1920, 1080), c['wall'])
    d = ImageDraw.Draw(im)
    for x in range(0, 1920, 64):  # wallpaper stripes
        d.rectangle((x, 0, x + 22, 636), fill=c['stripe'])
    d.rectangle((0, 636, 1920, 1006), fill=c['wains'])
    d.rectangle((0, 628, 1920, 642), fill=c['rail'])
    for x in range(40, 1920, 230):  # wainscot panels
        d.rectangle((x, 676, x + 190, 960), outline=c['rail'], width=3)
    x0, y0, x1, y1 = 150, 170, 470, 520  # small window with curtains
    gradient(d, (x0, y0, x1, y1), c['top'], c['bot'])
    skyline(d, (x0, y0, x1, y1), c['bld'], c['lit'], 5, (30, 80), (60, 200), (14, 18), (5, 7))
    d.rectangle((x0 - 12, y0 - 12, x1 + 12, y1 + 12), outline=c['frame'], width=12)
    d.rectangle(((x0 + x1) // 2 - 5, y0, (x0 + x1) // 2 + 5, y1), fill=c['frame'])
    d.rectangle((x0, (y0 + y1) // 2 - 5, x1, (y0 + y1) // 2 + 5), fill=c['frame'])
    for a, b in ((x0 - 70, x0 + 10), (x1 - 10, x1 + 70)):
        d.polygon([(a, y0 - 30), (b, y0 - 30), (b - 8, 470), (b + 6, 600), (a - 4, 600), (a + 8, 470)], fill=c['cur'])
    d.rectangle((x0 - 90, y0 - 40, x1 + 90, y0 - 28), fill=c['frame'])
    for (a, b, e, f) in ((660, 214, 780, 300), (800, 240, 860, 300)):  # family photos
        d.rectangle((a, b, e, f), fill=c['pic'])
        d.rectangle((a + 8, b + 8, e - 8, f - 8), fill=c['photo'])
        d.ellipse(((a + e) // 2 - 12, b + 18, (a + e) // 2 + 12, b + 42), fill=c['pic'])
    kx0, ky0, kx1, ky1 = KITCHEN  # kitchen doorway, lit inside
    d.rectangle((kx0 - 18, ky0 - 18, kx1 + 18, ky1), fill=c['trim'])
    d.rectangle((kx0, ky0, kx1, ky1), fill=c['kitchen'])
    for ty in range(560, 720, 26):
        d.line((kx0, ty, kx1, ty), fill=c['tile'], width=2)
    for tx in range(kx0 + 20, kx1, 40):
        d.line((tx, 560, tx, 720), fill=c['tile'], width=2)
    d.rectangle((kx0, 300, kx1 - 120, 420), fill=c['cab'])
    d.line((kx0 + 70, 300, kx0 + 70, 420), fill=c['counter'], width=3)
    d.rectangle((kx0, 720, kx1, 742), fill=c['counter'])
    d.rectangle((kx0, 742, kx1, ky1), fill=c['cab'])
    for tx in range(kx0 + 64, kx1, 64):
        d.line((tx, 750, tx, ky1 - 10), fill=c['counter'], width=3)
    d.rounded_rectangle((kx1 - 96, 330, kx1 + 4, ky1), radius=10, fill=c['fridge'])
    d.line((kx1 - 96, 560, kx1, 560), fill=c['tile'], width=3)
    d.rectangle((0, 1006, 1920, 1080), fill=c['floor'])
    for x in range(0, 1920, 150):
        d.line((x, 1008, x - 40, 1080), fill=c['plank'], width=3)
    d.line((960, 0, 960, 196), fill=c['pic'], width=5)  # pendant cord + shade
    d.polygon([(892, 262), (1028, 262), (1000, 206), (920, 206)], fill=c['shade'])
    d.rectangle((944, 192, 976, 208), fill=c['pic'])
    return im


def home_chair(p, x, col, fc=1):
    """Wooden dining chair, side view, behind a seated sitter (x = neck x)."""
    mrect(p, x, -214, 560, 22, 350, col, 6, fc)
    mrect(p, x, -226, 548, 46, 20, col, 10, fc)
    mrect(p, x, -200, 890, 280, 24, col, 6, fc)
    for dx in (-196, 58):
        mrect(p, x, dx, 914, 16, 92, col, 4, fc)


def dining_back(ctx, spec, variant):
    c = DINING[variant]
    for x, fc in ((600, 1), (1320, -1)):
        home_chair(ctx.p, x, c['chair'], fc)
    if not ctx.on(spec.get('kitchen'), True):  # kitchen light off
        kx0, ky0, kx1, ky1 = KITCHEN
        ctx.p.rect(kx0, ky0, kx1 - kx0, ky1 - ky0, '#1b1416')


def dining_table(ctx, spec, variant):
    c, p = DINING[variant], ctx.p
    for lx in (724, 1172):
        p.rect(lx, 760, 24, 246, c['table'])
    p.rect(700, 676, 520, 14, c['table'], 4)
    p.poly([(694, 686), (1226, 686), (1238, 784), (682, 784)], c['cloth'])
    p.rect(682, 770, 556, 14, c['hem'])


def dining_glow(ctx, spec, variant):
    c = DINING[variant]
    if ctx.on(spec.get('lamp'), c['lamp']):
        glow(ctx, [('poly', [(900, 262), (1020, 262), (1250, 760), (670, 760)])], '#ffd9a0', c['glow'], 50)
        glow(ctx, [('ell', 960, 252, 70, 26)], c['bulb'], .8, 14)


# plain ----------------------------------------------------------
@lru_cache(None)
def bg_plain(top, bot, floor_y, floor):
    im = Image.new('RGB', (1920, 1080))
    d = ImageDraw.Draw(im)
    gradient(d, (0, 0, 1920, floor_y), hexrgb(top), hexrgb(bot))
    d.rectangle((0, floor_y, 1920, 1080), fill=floor)
    d.rectangle((0, floor_y - 4, 1920, floor_y + 2), fill=tuple(min(255, v + 24) for v in hexrgb(floor)))
    return im


def plain_bg(variant, spec):
    top, bot = (spec.get('colors') or ['#2c3150', '#1d2036'])[:2]
    return bg_plain(top, bot, int(spec.get('floor_y', 1006)), spec.get('floor', '#141626'))


# elevator (seen from the landing, looking into the car) ---------------
ELEV = {
    'day': dict(wall='#2b2740', top=(90, 98, 116), bot=(52, 58, 72), side='#3e4454', ceil='#3a4050', strip='#dfe8f5',
                cfloor='#2a2f3a', floor='#24212f', frame='#9aa3b5', rail='#9aa3b5', panel='#1a1828', lit='#7fd0ff',
                dark='#3a3f55', disp='#141620'),
    'night': dict(wall='#1a1826', top=(58, 64, 80), bot=(34, 38, 48), side='#2a2e3a', ceil='#262a36', strip='#aab6c8',
                  cfloor='#1c1f28', floor='#15131d', frame='#6c7486', rail='#6c7486', panel='#100f1a', lit='#5fb0e0',
                  dark='#2a2e40', disp='#0c0d14'),
}
ELEV_DOOR = (520, 140, 1400, 1080)


@lru_cache(None)
def bg_elevator(kind):
    c = ELEV[kind]
    im = Image.new('RGB', (1920, 1080), c['wall'])
    d = ImageDraw.Draw(im)
    gradient(d, (600, 200, 1320, 960), c['top'], c['bot'])
    d.polygon([(520, 140), (600, 200), (600, 960), (520, 1006)], fill=c['side'])
    d.polygon([(1400, 140), (1320, 200), (1320, 960), (1400, 1006)], fill=c['side'])
    d.polygon([(520, 140), (1400, 140), (1320, 200), (600, 200)], fill=c['ceil'])
    d.rectangle((800, 156, 1120, 166), fill=c['strip'])
    d.polygon([(600, 960), (1320, 960), (1400, 1006), (520, 1006)], fill=c['cfloor'])
    d.line((620, 720, 1300, 720), fill=c['rail'], width=8)
    d.polygon([(1336, 470), (1368, 466), (1368, 650), (1336, 642)], fill=c['panel'])   # car button panel
    for k in range(5):
        d.ellipse((1346, 486 + k * 30, 1358, 498 + k * 30), fill=c['lit'] if k == 1 else c['dark'])
    d.rectangle((0, 1006, 1920, 1080), fill=c['floor'])
    d.rectangle((520, 998, 1400, 1012), fill=c['frame'])                                 # sill
    d.line([(520, 1006), (520, 140), (1400, 140), (1400, 1006)], fill=c['frame'], width=10, joint='curve')
    d.rounded_rectangle((1450, 520, 1494, 610), 8, fill=c['panel'])                       # landing call buttons
    d.ellipse((1463, 539, 1481, 557), fill=c['lit'])
    d.ellipse((1463, 573, 1481, 591), fill=c['dark'])
    return im


def elevator_back(ctx, spec, variant):
    c = ELEV[variant]
    txt = str(ctx.step(spec.get('display'), '1'))
    w = text_len(txt, 40) + 48
    ctx.p.rect(960 - w / 2, 38, w, 68, c['disp'], 10)
    wtext(ctx, txt, 960, 72, 40, c['lit'])


# corridor (landing with a numbered apartment door) -----------------
CORR = {
    'day': dict(wall='#cfc4b4', base='#a39584', floor='#7a6a5c', edge='#8c7b6c', door='#6e4a3e', door_hi='#8a5f4a',
                frame='#3e2c28', inside='#15121d', plate='#e9dfc9', ink='#2a2230', lamp='#f3d39a', metal='#d9c27a'),
    'night': dict(wall='#3a3446', base='#2c2738', floor='#221e2a', edge='#302a3a', door='#3e2c2a', door_hi='#4e3a34',
                  frame='#1e1618', inside='#0b0a10', plate='#8c8474', ink='#15121d', lamp='#ffd48a', metal='#8c7a4a'),
}
APT = (770, 240, 1090, 1006)


@lru_cache(None)
def bg_corridor(kind):
    c = CORR[kind]
    im = Image.new('RGB', (1920, 1080), c['wall'])
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = APT
    d.rectangle((x0 - 18, y0 - 18, x1 + 18, y1), fill=c['frame'])
    d.rectangle(APT, fill=c['inside'])
    d.rectangle((0, 976, 1920, 1006), fill=c['base'])
    d.rectangle((0, 1006, 1920, 1080), fill=c['floor'])
    d.rectangle((0, 1004, 1920, 1010), fill=c['edge'])
    d.rectangle((1300, 280, 1340, 330), fill=c['frame'])                                # wall sconce
    d.ellipse((1290, 250, 1350, 300), fill=c['lamp'])
    d.rectangle((300, 520, 340, 600), fill=c['frame'])                                  # light switch / intercom
    d.rectangle((308, 532, 332, 560), fill=c['plate'])
    return im


def corridor_back(ctx, spec, variant):
    c, p = CORR[variant], ctx.p
    x0, y0, x1, y1 = APT
    o = max(0.0, min(1.0, ctx.val(spec.get('door_open'), 0)))
    a = o * math.radians(80)
    xf = x0 + (x1 - x0) * math.cos(a)                        # swings inward, hinge on the left
    dy0, dy1 = 40 * math.sin(a), 14 * math.sin(a)
    if xf - x0 > 2:
        p.poly([(x0, y0), (xf, y0 + dy0), (xf, y1 - dy1), (x0, y1)], c['door'] if o < .5 else c['door_hi'])
        k = (xf - x0) / (x1 - x0)
        if k > .45:
            num = str(ctx.step(spec.get('number'), '1302'))
            mx = x0 + (xf - x0) / 2
            w = (text_len(num, 34) + 30) * k
            p.rect(mx - w / 2, y0 + 70, w, 56, c['plate'], 6)
            wtext(ctx, num, mx, y0 + 98, 34, c['ink'])
            p.circle(mx, y0 + 200, 9 * k, c['ink'])                          # peephole
            p.rect(xf - 44 * k, y0 + 330, 26 * k, 12, c['metal'], 4)        # handle


# study (3.0): desk at home, bookshelf, window, desk lamp ------------------------------------------------
STUDY = {
    'night': dict(wall='#272b47', top=(10, 16, 40), bot=(34, 42, 82), frame='#15182b', floor='#1b1d31', edge='#2c2f4b',
                  desk='#5b4535', desk_hi='#8a6a4e', shelf='#352f4c', lamp='#2b2b3d', shade='#f6d48c', glow=.34,
                  chair='#2c3150', face='#e6dfd0', clock='23:40', moon=True),
    'dusk': dict(wall='#40385a', top=(56, 46, 98), bot=(242, 150, 100), frame='#1f1a33', floor='#2a2438', edge='#4e4566',
                 desk='#6e4a3e', desk_hi='#d9925e', shelf='#3d3352', lamp='#2b2b3d', shade='#f6d48c', glow=.22,
                 chair='#252940', face='#efe7da', clock='18:30', moon=False),
    'day': dict(wall='#dfe3e8', top=(120, 180, 230), bot=(205, 228, 245), frame='#8a94a2', floor='#b5a898', edge='#978a7c',
                desk='#8a5f4a', desk_hi='#e6b48a', shelf='#9a8268', lamp='#3a3a4c', shade='#f3e2b8', glow=0,
                chair='#2b3048', face='#f6f2ea', clock='15:00', moon=False),
}
STUDY['midnight']=dict(STUDY['night'],wall='#22213b',desk='#824742',desk_hi='#ffbe77',glow=.45,chair='#454268')
SPINES = ('#c84b4b', '#3f78c0', '#e0a93a', '#4c9a6e', '#8a62c4', '#e07b3c', '#3aa6a6', '#d9d2c3')


@lru_cache(None)
def bg_study(kind):
    if kind=='midnight':return midnight.room()
    c = STUDY[kind]
    im = Image.new('RGB', (1920, 1080), c['wall'])
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = 250, 140, 800, 560
    gradient(d, (x0, y0, x1, y1), c['top'], c['bot'])
    if c['moon']:
        d.ellipse((640, 200, 712, 272), fill='#f3ecd2')
        d.ellipse((662, 192, 730, 260), fill=tuple(int(v) for v in c['top']))
        for i in range(14):
            sx, sy = x0 + 30 + (i * 151) % (x1 - x0 - 60), y0 + 30 + (i * 97) % 300
            d.ellipse((sx - 2, sy - 2, sx + 2, sy + 2), fill='#d8dcf0')
    d.rectangle((x0 - 14, y0 - 14, x1 + 14, y1 + 14), outline=c['frame'], width=14)
    d.rectangle(((x0 + x1) // 2 - 6, y0, (x0 + x1) // 2 + 6, y1), fill=c['frame'])
    d.rectangle((x0 - 26, y1 + 10, x1 + 26, y1 + 24), fill=c['frame'])
    d.rectangle((1360, 150, 1850, 640), fill=c['shelf'])                         # bookshelf
    for k, sy in enumerate((250, 370, 490, 610)):
        d.rectangle((1360, sy, 1850, sy + 12), fill=c['frame'])
        x = 1376
        while x < 1820:
            w, h = 18 + (x * 7 + k * 13) % 22, 62 + (x * 11 + k * 5) % 34
            if (x // 37 + k) % 9 == 0:
                x += 30
                continue
            d.rectangle((x, sy - h, x + w, sy), fill=SPINES[(x // 23 + k) % len(SPINES)])
            x += w + 3
    d.rectangle((0, 1010, 1920, 1080), fill=c['floor'])
    d.rectangle((0, 1006, 1920, 1012), fill=c['edge'])
    d.rectangle((870, 690, 1700, 714), fill=c['desk'])                           # desk: same geometry as office
    d.rectangle((870, 690, 1700, 693), fill=c['desk_hi'])
    for lx in (900, 1644):
        d.rectangle((lx, 714, lx + 26, 1010), fill=c['desk'])
    d.ellipse((1535, 676, 1615, 694), fill=c['lamp'])                            # desk lamp
    d.line([(1575, 684), (1545, 590), (1600, 540)], fill=c['lamp'], width=10)
    d.polygon([(1580, 520), (1640, 548), (1612, 590), (1560, 566)], fill=c['shade'])
    clock_face(d, 1080, 230, 58, c['face'], '#262236', tick=(44 / 58, 52 / 58))
    return im


def study_back(ctx, spec, variant):
    if variant=='midnight':midnight.sky(ctx)
    c = STUDY[variant]
    clock_hands(ctx.p, 1080, 230, 52, ctx.val(spec.get('clock'), minutes(c['clock']), conv=minutes))
    ch = spec.get('chair', 0)
    if ch is not False:
        chair(ctx.p, 680 + ctx.val(ch, 0), c['chair'])


def study_glow(ctx, spec, variant):
    if variant=='midnight':
        midnight.lighting(ctx,spec)
        return
    c = STUDY[variant]
    if ctx.on(spec.get('lamp'), c['glow'] > 0):
        glow(ctx, [('poly', [(1600, 560), (1340, 700), (1760, 700)]), ('ell', 1600, 560, 70, 50)], '#ffd98f',
             c['glow'] or .2, 40)


SETS = {
    'study': SetDef('study', list(STUDY), dict(seat=(680, 520), desk=(991, 690), desk_mid=(1200, 690), desk_end=(1480, 690),
                                             lamp=(1600, 556), shelf=(1600, 300), window=(525, 350), clock=(1080, 230),
                                             floor=(960, 1006)),
                    keys=('clock', 'chair', 'lamp'), bg=lambda v, s: bg_study(v), back=study_back, glow=study_glow,
                    window=(250, 140, 800, 560)),
    'elevator': SetDef('elevator', list(ELEV), dict(left=(760, 470), right=(1180, 480), door=(960, 470), display=(960, 72),
                                                    panel=(1352, 560), call=(1472, 565), out=(300, 470), floor=(960, 1006)),
                       keys=('display',), bg=lambda v, s: bg_elevator(v), back=elevator_back),
    'corridor': SetDef('corridor', list(CORR), dict(door=(930, 470), number=(930, 338), mat=(930, 1000), left=(520, 470),
                                                    right=(1380, 470), lamp=(1320, 275), floor=(960, 1006)),
                       keys=('number', 'door_open'), bg=lambda v, s: bg_corridor(v), back=corridor_back),
    'office':SetDef('office', list(OFFICE), dict(seat=(680, 520), desk=(991, 690), desk_end=(1718, 712), clock=(1520, 230),
                                                 window=(660, 335), desk_right=(1262, 690), cup=(1431, 660), floor=(960, 1000)),
                     keys=('clock', 'chair'), bg=lambda v, s: bg_office(v), back=lambda c, s, v: office_back(c, s, v),
                     window=(140, 110, 1180, 560)),
    'home': SetDef('home', list(HOME), dict(seat=(700, 520), calendar=(556, 305), clock=(930, 230), window=(1510, 380),
                                           lamp=(250, 375), floor=(960, 1000), side=(1000, 860)),
                   keys=('clock', 'rain', 'calendar', 'lamp'), bg=lambda v, s: bg_home(v), back=home_back, glow=home_glow,
                   window=(1240, 140, 1780, 620)),
    'boss_office': SetDef('boss_office', ['day'], dict(boss_seat=(1440, 520), visitor=(540, 430), desk_top=(1450, 700),
                                                      hand_over=(1010, 640), plant=(160, 800), floor=(960, 1080)),
                          keys=('papers',), bg=lambda v, s: bg_boss(), occlude=boss_desk, window=(0, 70, 1920, 640)),
    'meeting': SetDef('meeting', list(MEET), dict(left=(520, 470), right=(1400, 470), center=(960, 640), table=(960, 690),
                                                 table_l=(720, 690), table_r=(1200, 690), clock=(1770, 190), window=(960, 285),
                                                 floor=(960, 1010)),
                      keys=('clock',), bg=lambda v, s: bg_meeting(v), back=meeting_back, occlude=meeting_table,
                      window=(300, 100, 1620, 470)),
    'cafe': SetDef('cafe', list(CAFE), dict(left=(600, 520), right=(1320, 520), table=(960, 682), table_l=(870, 682),
                                           table_r=(1050, 682), lamp=(960, 220), window=(960, 340), floor=(960, 1000)),
                   keys=('lamp',), bg=lambda v, s: bg_cafe(v), back=cafe_back, occlude=cafe_table, glow=cafe_glow,
                   window=(260, 120, 1660, 560)),
    'dining': SetDef('dining', list(DINING), dict(left=(600, 520), right=(1320, 520), table=(960, 682), table_l=(820, 682),
                                                 table_r=(1100, 682), lamp=(960, 250), calendar=(1140, 300), photo=(720, 257),
                                                 window=(310, 345), kitchen=(1670, 440), floor=(960, 1006)),
                     keys=('lamp', 'kitchen'), bg=lambda v, s: bg_dining(v), back=dining_back, occlude=dining_table,
                     glow=dining_glow, window=(150, 170, 470, 520)),
    'phone_cu': SetDef('phone_cu', ['default'], dict(screen=(960, 500), banner=(960, 508), time=(960, 262), input=(960, 834)),
                       keys=('mode', 'date', 'time', 'notify', 'chat', 'input'),
                       bg=lambda v, s: bg_phone(s.get('mode', 'lock'), s.get('date', '12月18日 星期五'), s.get('time', '18:02'),
                                                (s.get('chat') or {}).get('title', '')),
                       back=phone_back, cam=(960, 500, 1.2), window=SCREEN),
    'plain': SetDef('plain', ['default'], dict(center=(960, 520), left=(620, 520), right=(1300, 520), floor=(960, 1006)),
                    keys=('colors', 'floor_y', 'floor'), bg=plain_bg, window=(0, 0, 1920, 1006)),
}


# ---------------------------------------------------------------- props
def held(ctx, s):
    who = ctx.step(s.get('held_by'), None)
    if isinstance(who, str) and '.' in who:
        who = who.split('.')[0]   # "A.hand" means A's hand too
    return who if who else None


def origin(ctx, s, default=None):
    if 'toss' in s:return reaction.toss(ctx,s)
    who = held(ctx, s)
    if who:
        w = ctx.hand(who)
        gs = s.get('grip')  # offset from the hand: [dx,dy] or [[t,[dx,dy]],...] (umbrella's words are handled there)
        g = (0, 0) if gs is None or isinstance(gs, str) else ctx.pos(gs)
        return (w[0] + g[0], w[1] + g[1])
    at = s.get('at', default)
    if at is None:
        raise KitError(f"道具 {s.get('id', s['type'])} 需要 at 或 held_by")
    x, y = ctx.pos(at)
    return (x, y + fall(ctx, s.get('drop')) - s.get('kick',0)*reaction.response(ctx,'hop'))


def fall(ctx, spec):
    """drop: the prop falls under gravity and lands exactly on a cue, then bounces a little.
    "drop": "hit1" or {"at": "hit1", "h": 1100, "bounce": 1}. Before release it waits out of frame."""
    if spec is None:
        return 0
    land, h, bounce = (spec.get('at'), spec.get('h', 1100), spec.get('bounce', 1)) if isinstance(spec, dict) else (spec, 1100, 1)
    L, fps = ctx.t(land), ctx.film.fps
    T = max(3, round(math.sqrt(max(h, 1) / 1100) * .36 * fps))
    f = ctx.f
    if f < L - T:
        return -h - 4000
    if f < L:
        u = (f - (L - T)) / T
        return -h * (1 - u * u)
    g = (f - L) * 60 / fps
    return -bounce * 16 * math.exp(-g / 5) * abs(math.sin(g * .5)) if g < 30 else 0


def set_default(ctx, *names):
    for n in names:
        if n in ctx.set.anchors:
            return ctx.set.anchors[n]
    return None


# laptop
def laptop_geo(ctx, s):
    at = ctx.pos(s['at']) if 'at' in s else (set_default(ctx, 'desk', 'table') or (991, 690))
    m = -1 if s.get('facing', -1) == 1 else 1
    hinge = (at[0] + 91 * m, at[1] - 12)
    th = ctx.val(s.get('lid'), 110, wobble=s.get('wobble', 2.4))
    t = math.radians(th)
    e = (hinge[0] - m * 212 * math.cos(t), hinge[1] - 212 * math.sin(t))
    return dict(at=at, m=m, hinge=hinge, theta=th, end=e, screen_v=ctx.val(s.get('screen'), 1),
                default=(e[0] + 2 * m, e[1] + 5), lid=(e[0] + 2 * m, e[1] + 5), screen=e, keys=(at[0] - 6 * m, at[1] - 22))


def laptop_draw(ctx, s, g):
    p, at, hinge, e, th, sc = ctx.p, g['at'], g['hinge'], g['end'], g['theta'], g['screen_v']
    p.rect(at[0] - 93, at[1] - 15, 186, 15, '#535a74', 4)
    p.line([(at[0] - 89, at[1] - 14), (at[0] + 89, at[1] - 14)], 3, '#9aa3c4')
    p.line([hinge, e], 17, '#8890b2')
    p.line([hinge, e], 12, '#3c425c')
    if sc > 0 and th > 12:
        t = math.radians(th)
        nx, ny = -math.sin(t) * 7 * g['m'], math.cos(t) * 7
        c = tuple(int(60 + (v - 60) * sc) for v in (190, 232, 255))
        p.line([(hinge[0] + nx + (e[0] - hinge[0]) * .08, hinge[1] + ny + (e[1] - hinge[1]) * .08),
                (e[0] + nx - (e[0] - hinge[0]) * .06, e[1] + ny - (e[1] - hinge[1]) * .06)], 5, c)


def laptop_glow(ctx, s, g):
    th = g['theta']
    if th < 15:
        return
    e, h, m = g['end'], g['hinge'], g['m']
    k = g['screen_v'] * min(1, (th - 15) / 60)
    glow(ctx, [('poly', [e, h, (h[0] - m * 470, g['at'][1] + 70), (e[0] - m * 470, e[1] - 150)])], '#a9dcff', .16 * k, 30)


# phone
def ranges(ctx, v):
    if not v:
        return []
    if isinstance(v[0], (list, tuple)):
        return [(ctx.t(a), ctx.t(b)) for a, b in v]
    return [(ctx.t(v[0]), ctx.t(v[1]))]


def phone_geo(ctx, s):
    who = held(ctx, s)
    lit = ctx.on(s.get('lit'), bool(who))
    if who:
        w, g = ctx.hand(who), ctx.actor(who)
        fc = g['fc']
        top, bot = (w[0] + 18 * fc, w[1] - 46), (w[0] + 14 * fc, w[1] + 26)
        d = ((top[0] + bot[0]) / 2 - 6 * fc, w[1] - 14)
        return dict(who=who, top=top, bot=bot, fc=fc, lit=lit, default=d, screen=d, head=g['head'])
    x, y = origin(ctx, s, None if 'at' in s else (set_default(ctx, 'desk_right', 'table_r', 'table') or (1262, 690)))
    j = 0
    for a, b in ranges(ctx, s.get('buzz')):
        if a <= ctx.f < b:
            j = 4 * math.sin((ctx.f - a) * ctx.k60 * 3.1) or .001
    return dict(who=None, x=x, y=y, j=j, lit=lit, default=(x, y - 14), screen=(x, y - 14))


def phone_draw(ctx, s, g):
    p = ctx.p
    if g['who']:
        top, bot, fc = g['top'], g['bot'], g['fc']
        p.line([top, bot], 14, '#1b2030')
        p.line([(top[0] - 8 * fc, top[1] + 4), (bot[0] - 8 * fc, bot[1] - 4)], 4, '#c3e8ff' if g['lit'] else '#3a4058')
        return
    x, y, j = g['x'], g['y'], g['j']
    p.rect(x - 48 + j, y - 10, 96, 10, '#1b2030', 3)
    if g['lit']:
        p.line([(x - 44 + j, y - 10), (x + 44 + j, y - 10)], 4, '#a8dcff')
    if j:
        for sgn in (-1, 1):
            for k in (0, 1):
                xx = x + sgn * (66 + 16 * k)
                p.line([(xx, y - 38 - 6 * k), (xx + sgn * 6, y)], 4, '#c3e6ff')


def phone_glow(ctx, s, g):
    if not g['lit']:
        return
    a = ctx.val(s.get('glow'), .3 if g['who'] else .26)
    if g['who']:
        top, bot, h, fc = g['top'], g['bot'], g['head'], g['fc']
        glow(ctx, [('poly', [top, bot, (h[0] + 30 * fc, h[1] + 90), (h[0] - 10 * fc, h[1] - 70)])], '#bfe4ff', a, 24)
    else:
        x, y = g['x'], g['y']
        glow(ctx, [('poly', [(x - 50, y - 6), (x + 50, y - 6), (x + 96, y - 238), (x - 104, y - 238)])], '#c3e6ff', a, 26)


# umbrella
GRIP = {'handle': (-6, 8), 'mid': (0, 150), 'tip': (0, 280)}


def umb_T(ax, ay, ang, flip):
    ca, sa = math.cos(ang), math.sin(ang)
    m = -1 if flip else 1
    return lambda u, v: (ax + m * u * ca - v * sa, ay + m * u * sa + v * ca)


def umbrella_geo(ctx, s):
    who = held(ctx, s)
    if who:
        ang = math.radians(ctx.val(s.get('angle'), -88))
        flip = s.get('flip', False)
        gu, gv = GRIP.get(ctx.step(s.get('grip'), 'handle'), GRIP['handle'])
        off = umb_T(0, 0, ang, flip)(gu, gv)
        w = ctx.hand(who)
        ax, ay = w[0] - off[0], w[1] - off[1]
    else:
        hang = s.get('hang', s.get('at'))
        ax, ay = ctx.pos(hang) if hang is not None else (set_default(ctx, 'desk_end') or (1718, 712))
        ang = math.radians(ctx.val(s.get('angle'), 0))
        flip = s.get('flip', 'hang' in s or 'at' not in s)
    T = umb_T(ax, ay, ang, flip)
    return dict(ax=ax, ay=ay, ang=ang, flip=flip, T=T, default=T(0, 120), mid=T(0, 140), handle=T(-6, 8),
                hook=(ax, ay), tip=T(0, 292))


def umbrella_draw(ctx, s, g):
    p, T = ctx.p, g['T']
    col, dark = s.get('color', UMB), s.get('dark', UMB_D)
    hook = [T(0, 30), T(0, 0), T(2, -18), T(14, -31), T(27, -25), T(31, -9)]
    p.line(hook, 17, INK)
    p.line(hook, 11, HANDLE)
    p.poly([T(*q) for q in ((0, 24), (23, 100), (28, 165), (20, 236), (0, 274), (-20, 236), (-28, 165), (-23, 100))], INK)
    p.poly([T(*q) for q in ((0, 30), (19, 100), (24, 165), (16, 232), (0, 266), (-16, 232), (-24, 165), (-19, 100))], col)
    p.line([T(0, 40), T(-4, 255)], 4, dark, caps=False)
    p.line([T(-21, 148), T(21, 148)], 13, dark, caps=False)
    p.line([T(0, 262), T(0, 292)], 7, '#3a3040')


# simple props
def simple_geo(default_size):
    def geo(ctx, s):
        x, y = origin(ctx, s, None if 'at' in s or 'held_by' in s else set_default(ctx, 'table', 'desk', 'center'))
        top = y - s['h'] if isinstance(s.get('h'), (int, float)) else y - default_size * 2   # explicit height: stack exactly
        return dict(x=x, y=y, default=(x, y - default_size), top=(x, top), base=(x, y))
    return geo


def clock_draw(ctx, s, g):
    x, y, r = g['x'], g['y'], s.get('r', 70)
    p = ctx.p
    p.circle(x, y, r, s.get('rim', '#262236'))
    p.circle(x, y, r - 9, s.get('face', '#efe7da'))
    for k in range(12):
        a = k / 12 * 2 * math.pi
        r0, r1 = r * .74, r * .87
        p.line([(x + r0 * math.sin(a), y - r0 * math.cos(a)), (x + r1 * math.sin(a), y - r1 * math.cos(a))],
               5 if k % 3 == 0 else 3, '#262236', caps=False)
    clock_hands(p, x, y, r * .88, ctx.val(s.get('time'), 600, conv=minutes))


def calendar_draw(ctx, s, g):
    days, month = cal_spec(s.get('days', [[0, '一']]) if 'days' in s else s.get('calendar', [[0, '一']]))
    month = s.get('month', month)
    dark = ctx.on(s.get('dark'), False)
    calendar(ctx, g['x'] - 110, g['y'] - 135, days, month, '#55566a' if dark else '#f1ece2',
             '#5a2a2a' if dark else '#d2483d', '#1b1b26' if dark else '#262634',
             mark_amount(ctx, s.get('mark')), s.get('mark_color', '#ffc23a'))


def steam(ctx, x, y, n=3, span=16, h=14):
    g60 = ctx.f * ctx.k60
    for k in range(n):
        ph = g60 * .08 + k * 2
        ctx.p.line([(x + (k - (n - 1) / 2) * span + 6 * math.sin(ph + i), y - i * h) for i in range(4)], 4, '#e8eef6',
                   caps=False)


def bowl_draw(ctx, s, g):
    """Rice/soup bowl seen from table height; at = bottom centre on the table top."""
    x, y, w = g['x'], g['y'], s.get('w', 70)
    col, food = s.get('color', '#e9e4da'), s.get('food', '#d9b98a')
    lvl = clamp(amount(ctx, s.get('fill'), 1.0))
    h, ry = w * .42, w * .12
    ctx.p.rect(x - w * .2, y - 6, w * .4, 6, col, 2)
    ctx.p.poly([(x + w / 2 * math.cos(a), y - h + (h - 6) * math.sin(a)) for a in [math.pi * i / 16 for i in range(17)]], col)
    ctx.p.ellipse(x, y - h, w / 2, ry, col)
    ctx.p.ellipse(x, y - h, w / 2 - 4, ry - 3, '#b9b0a2')
    if lvl > .04:
        k = .5 + .5 * lvl
        ctx.p.ellipse(x, y - h + (1 - lvl) * 4, (w / 2 - 4) * k, (ry - 3) * k, food)
    if amount(ctx, s.get('steam'), 0) > .5:
        steam(ctx, x, y - h - 18)


def cake_draw(ctx, s, g):
    """Birthday cake on a plate; at = plate centre on the table top. lit: candles burning."""
    x, y, w = g['x'], g['y'], s.get('w', 140)
    h = w * .46
    p = ctx.p
    p.ellipse(x, y - 4, w * .62, 8, s.get('plate', '#e8e4dc'))
    p.rect(x - w / 2, y - 8 - h, w, h, s.get('color', '#f3d6bf'), 6)
    fr = s.get('frosting', '#fff4ea')
    p.rect(x - w / 2 - 3, y - 14 - h, w + 6, 18, fr, 8)
    for k in range(7):
        p.circle(x - w / 2 + 6 + k * (w - 12) / 6, y + 2 - h, 6, fr)
    for k in range(6):
        p.circle(x - w * .4 + k * w * .16, y - 14 - h, 5, s.get('berry', '#d8434a'))
    n = int(s.get('candles', 3))
    lit = amount(ctx, s.get('lit'), 1.0) > .5
    g60 = ctx.f * ctx.k60
    for k in range(n):
        cx = x + (k - (n - 1) / 2) * min(30, w * .7 / max(1, n - 1))
        p.rect(cx - 4, y - 14 - h - 40, 8, 40, '#ffca59' if k % 2 == 0 else '#9fd3f2', 2)
        if lit:
            fl = 1 + .18 * math.sin(g60 * .9 + k * 1.7)
            p.ellipse(cx, y - 14 - h - 52, 7 * fl, 13 * fl, '#ffb43c')
            p.ellipse(cx, y - 14 - h - 50, 3.5, 7, '#fff6d6')


def cake_glow(ctx, s, g):
    if amount(ctx, s.get('lit'), 1.0) > .5:
        w = s.get('w', 140)
        glow(ctx, [('ell', g['x'], g['y'] - w * .46 - 70, w * .9, 60)], '#ffcf7a', .35, 26)


def dishes_draw(ctx, s, g):
    """Plate(s) of food; at = bottom centre on the table top. fill 0..1 = how much food is left, n = stacked plates."""
    x, y, w = g['x'], g['y'], s.get('w', 120)
    col, food = s.get('color', '#e6e9ec'), s.get('food', '#c98b4a')
    n = int(s.get('n', 1))
    for k in range(n):
        ctx.p.ellipse(x, y - 5 - k * 7, w / 2, 7, col)
        ctx.p.rect(x - w * .3, y - 5 - k * 7, w * .6, 5, col)
    lvl = clamp(amount(ctx, s.get('fill'), 1.0))
    if lvl > .04:
        top = y - 8 - (n - 1) * 7
        r = w * .36 * (.45 + .55 * lvl)
        ctx.p.poly([(x + r * math.cos(a), top - r * .55 * lvl * math.sin(a)) for a in [math.pi * i / 12 for i in range(13)]], food)
    if amount(ctx, s.get('steam'), 0) > .5:
        steam(ctx, x, y - 30 - (n - 1) * 7, 2)


def cup_draw(ctx, s, g):
    x, y, col = g['x'], g['y'], s.get('color', '#e6dfd1')
    ctx.p.rect(x - 27, y - 60, 54, 60, col, 8)
    pts = [(x + 25 + 17 * math.cos(a), y - 31 + 17 * math.sin(a)) for a in [math.pi * (-.5 + i / 8) for i in range(9)]]
    ctx.p.line(pts, 8, col)
    if ctx.on(s.get('steam'), False):
        g60 = ctx.f * ctx.k60
        for k in range(2):
            ph = g60 * .08 + k * 2
            ctx.p.line([(x - 8 + 16 * k + 6 * math.sin(ph + i), y - 80 - i * 14) for i in range(4)], 4, '#e8eef6', caps=False)


def paper_draw(ctx, s, g):
    x, y = g['x'], g['y']
    w, h = s.get('w', 150), s.get('h', 200)
    col = s.get('color', '#f4f1ea')
    if s.get('flat'):
        ctx.p.poly([(x - w / 2 + 4, y - 6), (x + w / 2, y - 10), (x + w / 2 + 6, y), (x - w / 2, y)], col)
        return
    ctx.p.rect(x - w / 2 + 5, y - h + 6, w, h, '#20243a', 4)
    ctx.p.rect(x - w / 2, y - h, w, h, col, 4)
    for i in range(1, int(h // 34)):
        ctx.p.line([(x - w / 2 + 18, y - h + i * 30), (x + w / 2 - 18 - (30 if i % 3 == 0 else 0), y - h + i * 30)], 4,
                   s.get('ink', '#c9c3b6'), caps=False)


def box_draw(ctx, s, g):
    x, y = g['x'], g['y']
    w, h = s.get('w', 180), s.get('h', 130)
    col = s.get('color', '#b98a5a')
    ctx.p.rect(x - w / 2, y - h, w, h, col, 6)
    ctx.p.rect(x - w / 2, y - h, w, 18, s.get('lid', '#a77a4c'), 6)
    ctx.p.rect(x - 14, y - h, 28, h * .55, s.get('tape', '#d9b27a'))


def lamp_draw(ctx, s, g):
    x, y, h = g['x'], g['y'], s.get('h', 590)
    p = ctx.p
    p.rect(x - 7, y - h, 14, h, s.get('color', '#2a2a3c'))
    p.ellipse(x, y, 50, 10, s.get('color', '#2a2a3c'))
    on = ctx.on(s.get('on'), True)
    p.poly([(x - 60, y - h), (x + 60, y - h), (x + 32, y - h - 90), (x - 32, y - h - 90)], '#f3d39a' if on else '#3a3546')


def lamp_glow(ctx, s, g):
    if ctx.on(s.get('on'), True):
        h = s.get('h', 590)
        glow(ctx, [('ell', g['x'], g['y'] - h - 40, 330, 300)], '#ffcf8a', ctx.val(s.get('glow'), .2), 60)


def rain_draw(ctx, s, g):
    if ctx.on(s.get('on', True), True):
        box = s.get('area') or ctx.set.window or (0, 0, 1920, 1080)
        rain(ctx, box, s.get('color', '#7d93c6'), int(s.get('n', 34)))


def sign_draw(ctx, s, g):
    txt, size = str(s.get('text', '')), s.get('size', 48)
    x, y = g['x'], g['y']
    w = text_len(txt, size) + size * 1.2
    h = size * 1.9
    ctx.p.rect(x - w / 2, y - h / 2, w, h, s.get('bg', '#1d2036'), size * .3)
    wtext(ctx, txt, x, y, size, s.get('color', '#fff4d9'))


def shape_draw(ctx, s, g):
    ox, oy = g['x'], g['y']
    p = ctx.p
    for it in s.get('items', []):
        kind = it[0]
        if kind == 'poly':
            p.poly([(ox + a, oy + b) for a, b in it[1]], it[2])
        elif kind == 'line':
            p.line([(ox + a, oy + b) for a, b in it[1]], it[2], it[3])
        elif kind == 'rect':
            p.rect(ox + it[1], oy + it[2], it[3], it[4], it[5], it[6] if len(it) > 6 else 0)
        elif kind == 'circle':
            p.circle(ox + it[1], oy + it[2], it[3], it[4])
        else:
            raise KitError(f'shape 只支持 poly/line/rect/circle，得到 {kind!r}')


def shape_geo(ctx, s):
    x, y = origin(ctx, s, [0, 0])
    return dict(x=x, y=y, default=(x, y))


def door_box(ctx, s):
    return tuple(s.get('area') or ELEV_DOOR)


def door_geo(ctx, s):
    x0, y0, x1, y1 = door_box(ctx, s)
    w = (x1 - x0) / 2 * (1 - max(0.0, min(1.0, ctx.val(s.get('open'), 1.0))))
    cy = (y0 + y1) / 2
    return dict(x=(x0 + x1) / 2, y=y1, default=((x0 + x1) / 2, cy), left=(x0 + w, cy), right=(x1 - w, cy))


def door_draw(ctx, s, g):
    """Two sliding panels that close from the doorway edges toward the middle; never drawn outside `area`."""
    x0, y0, x1, y1 = door_box(ctx, s)
    xl, xr = g['left'][0], g['right'][0]
    if xl - x0 < 1:
        return
    col, seam, p = s.get('color', '#8b94a8'), s.get('seam', '#5d6578'), ctx.p
    p.rect(x0, y0, xl - x0, y1 - y0, col)
    p.rect(xr, y0, x1 - xr, y1 - y0, col)
    for xe in (xl, xr):
        p.rect(max(x0, xe - 3), y0, min(x1, xe + 3) - max(x0, xe - 3), y1 - y0, seam)


def text_geo(ctx, s):
    x, y = origin(ctx, s, set_default(ctx, 'center', 'window'))
    return dict(x=x, y=y, default=(x, y))


class PropDef:
    def __init__(self, geo, draw, layer='front', glow=None, keys=()):
        self.geo, self.draw, self.layer, self.glow, self.keys = geo, draw, layer, glow, set(keys)


def shade(c, k):
    r, g, b = hexrgb(c)[:3]
    return '#%02x%02x%02x' % tuple(max(0, min(255, int(v * k))) for v in (r, g, b))


def book_geo(ctx, s):
    x, y = origin(ctx, s, None if 'at' in s or 'held_by' in s else set_default(ctx, 'desk_mid', 'desk', 'table', 'center'))
    n = max(0, round(ctx.val(s.get('n'), 1)))
    h = s.get('h', 26)
    return dict(x=x, y=y, default=(x, y - n * h / 2), top=(x, y - n * h), base=(x, y))


def book_draw(ctx, s, g):
    """A stack of n closed books seen from the side; n may be keyframed (a pile that grows)."""
    x, y = g['x'], g['y']
    n = max(0, round(ctx.val(s.get('n'), 1)))
    w, h, mess = s.get('w', 170), s.get('h', 26), s.get('mess', .5)
    cols = s.get('color')
    cols = [cols] if isinstance(cols, str) else (cols or list(SPINES[:7]))
    seed = sum(map(ord, str(s.get('id', 'book'))))
    for i in range(n):
        dx = ((seed * 37 + i * 53) % 21 - 10) * mess * 2.4
        ww = w * (.86 + ((seed + i * 7) % 5) * .05)
        col = cols[(seed + i) % len(cols)]
        top, l = y - (i + 1) * h, x - ww / 2 + dx
        ctx.p.rect(l, top, ww, h - 2, col, 4)
        ctx.p.rect(l + ww - 18, top + 4, 12, h - 10, '#f2ecdc', 2)
        ctx.p.rect(l + 12, top + h * .5 - 3, ww * .35, 4, shade(col, .72))


def pen_nib(ctx, s):
    """Distance from the grip to the nib end. A held pen is drawn under its hand, so the nib must reach past the hand
    circle (radius hand*scale, centred half a radius along the forearm) or the writing end is hidden in the fist."""
    d = s.get('len', 64) * .3 + 8
    who = held(ctx, s)
    if who and who in ctx.film.cast:
        hr = look_extra(ctx, who, 'hand', 17) * ctx.film.cast[who].scale
        d = max(d, 1.5 * hr + 10)
    return d


def pen_geo(ctx, s):
    x, y = origin(ctx, s, set_default(ctx, 'desk_mid', 'desk', 'table', 'center'))
    if ctx.film.motion:
        a = math.radians(ctx.val(s.get('angle'), -60))
        d = pen_nib(ctx, s)
        return dict(x=x,y=y,tip=(x-d*math.cos(a),y-d*math.sin(a)),default=(x,y))
    return dict(x=x, y=y, tip=(x - 10, y + 22), default=(x, y))


def pen_draw(ctx, s, g):
    x, y = g['x'], g['y']
    ang = math.radians(ctx.val(s.get('angle'), -60))
    ln = s.get('len', 64)
    ex, ey = x + math.cos(ang) * ln * .7, y + math.sin(ang) * ln * .7
    back = pen_nib(ctx, s) - 8 if ctx.film.motion else ln * .3   # unchanged when the nib already clears the hand
    bx, by = x - math.cos(ang) * back, y - math.sin(ang) * back
    ctx.p.line([(bx, by), (ex, ey)], 8, s.get('color', '#ffcf4a'))
    ctx.p.line([(bx, by), (bx - math.cos(ang) * 8, by - math.sin(ang) * 8)], 6, '#2a2a36')


PROPS = {
    'book': PropDef(book_geo, book_draw, keys=('n', 'w', 'h', 'color', 'mess')),
    'pen': PropDef(pen_geo, pen_draw, keys=('angle', 'len', 'color')),
    'laptop': PropDef(laptop_geo, laptop_draw, glow=laptop_glow, keys=('lid', 'screen', 'facing', 'wobble')),
    'phone': PropDef(phone_geo, phone_draw, glow=phone_glow, keys=('buzz', 'lit', 'glow')),
    'umbrella': PropDef(umbrella_geo, umbrella_draw, keys=('hang', 'angle', 'flip', 'color', 'dark')),
    'clock': PropDef(simple_geo(0), clock_draw, layer='back', keys=('time', 'r', 'face', 'rim')),
    'calendar': PropDef(simple_geo(0), calendar_draw, layer='back', keys=('days', 'month', 'dark', 'mark', 'mark_color')),
    'cup': PropDef(simple_geo(30), cup_draw, keys=('color', 'steam')),
    'bowl': PropDef(simple_geo(30), bowl_draw, keys=('w', 'fill', 'food', 'color', 'steam')),
    'cake': PropDef(simple_geo(60), cake_draw, glow=cake_glow, keys=('w', 'lit', 'candles', 'color', 'frosting', 'berry', 'plate')),
    'dishes': PropDef(simple_geo(20), dishes_draw, keys=('w', 'fill', 'food', 'color', 'n', 'steam')),
    'paper': PropDef(simple_geo(60), paper_draw, keys=('w', 'h', 'color', 'ink', 'flat')),
    'box': PropDef(simple_geo(60), box_draw, keys=('w', 'h', 'color', 'lid', 'tape')),
    'lamp': PropDef(simple_geo(300), lamp_draw, layer='back', glow=lamp_glow, keys=('h', 'on', 'color', 'glow')),
    'rain': PropDef(lambda c, s: dict(default=(960, 300)), rain_draw, layer='back', keys=('area', 'color', 'n', 'on')),
    'sign': PropDef(text_geo, sign_draw, keys=('text', 'size', 'color', 'bg')),
    'shape': PropDef(shape_geo, shape_draw, keys=('items',)),
    'door': PropDef(door_geo, door_draw, keys=('open', 'area', 'color', 'seam')),
}
PROP_COMMON = {'toss','kick','type', 'id', 'at', 'layer', 'visible', 'held_by', 'grip', 'clue', 'drop'}


# ---------------------------------------------------------------- fx
def fx_flash(ctx, s):
    k = ctx.f - ctx.t(s['at'])
    lv = s.get('levels', [1.28, 1.14, 1.05])
    if 0 <= k < len(lv):
        brighten(ctx, lv[k])


def fx_dim(ctx, s):
    if 'keys' in s:
        brighten(ctx, ctx.val(s['keys'], 1))
    elif ctx.t(s['from']) <= ctx.f < ctx.t(s['to']):
        brighten(ctx, s.get('value', .75))


def fx_burst(ctx, s):
    t0 = ctx.t(s['at'])
    n = ctx.fr(s.get('len', 16))
    if not 0 <= ctx.f - t0 < n:
        return
    u = (ctx.f - t0) / n
    cx, cy = ctx.pt(s.get('center', [960, 540]))
    r = s.get('r', 120)
    for j in range(10):
        t = j / 10 * 2 * math.pi
        if abs(math.cos(t)) > .92:
            continue
        r0, r1 = r + 70 * u, r + 55 + 50 * u
        ctx.p.line([(cx + math.cos(t) * r0 * 1.5, cy + math.sin(t) * r0 * .7),
                    (cx + math.cos(t) * r1 * 1.5, cy + math.sin(t) * r1 * .7)], 5, s.get('color', '#fff2b8'))


def fx_sweat(ctx, s):
    a, b = ctx.t(s['from']), ctx.t(s['to'])
    if not a <= ctx.f < b:
        return
    g = ctx.actor(s.get('who', 'A'))
    u = ease((ctx.f - a) / ctx.fr(60))
    sc, fc = g['s'], g['fc']
    sx = g['head'][0] + fc * (46 * sc - 8 * u)
    if ctx.film.motion:sx=g['head'][0]-fc*sc*(38+u*4)
    sy = g['head'][1] - 34 * sc + 70 * u
    p = ctx.p
    p.poly([(sx, sy - 26), (sx + 14, sy + 4), (sx + 8, sy + 16), (sx - 8, sy + 16), (sx - 14, sy + 4)], '#0c1426')
    p.poly([(sx, sy - 22), (sx + 11, sy + 4), (sx + 6, sy + 13), (sx - 6, sy + 13), (sx - 11, sy + 4)], '#9fe0ff')
    p.circle(sx - 4, sy + 4, 3, '#ffffff')


def fx_puff(ctx, s):
    a = ctx.t(s['at'])
    n = ctx.fr(s.get('len', 30))
    if not 0 <= ctx.f - a < n:
        return
    g = ctx.actor(s.get('who', 'A'))
    k = s.get('size', 1.8)
    mx, my = g['mouth']
    fc = g['fc']
    u = (ctx.f - a) / n
    for i, (dx, dy, r) in enumerate(((40, -10, 13), (78, -30, 18), (122, -58, 23))):
        v = clamp(u * 1.6 - i * .22)
        if 0 < v < 1:
            rr = r * k * (1 - abs(2 * v - 1) * .6)
            x, y = mx + fc * dx * k * v, my + dy * k * v
            ctx.p.circle(x, y, rr + 3, '#9aa6b6')
            ctx.p.circle(x, y, rr, '#f4f7fb')


def fx_shake(ctx, s):
    a = ctx.t(s.get('from', s.get('at', ctx.f0)))
    k = (ctx.f - a) * ctx.k60
    n = s.get('len', 24)
    if 0 <= k < n:
        amp = s.get('amp', 7)
        d = amp * math.sin(k * 2.4) * math.exp(-k / 6)
        return (d, 0) if s.get('axis', 'x') == 'x' else (0, d)
    return (0, 0)


def fx_glow(ctx, s):
    if not ctx.on(s.get('on', True), True):
        return
    shapes = []
    for sh in s.get('shapes', []):
        if sh[0] == 'poly':
            shapes.append(('poly', [tuple(q) for q in sh[1]]))
        else:
            shapes.append(('ell', *sh[1:5]))
    glow(ctx, shapes, s.get('color', '#ffe2a8'), ctx.val(s.get('alpha'), .25), s.get('blur', 30))


@lru_cache(8)
def vignette_mask(w, h, strength):
    m = Image.new('L', (w // 4, h // 4), 0)
    d = ImageDraw.Draw(m)
    d.ellipse((-w // 16, -h // 16, w // 4 + w // 16, h // 4 + h // 16), fill=255)
    m = m.filter(ImageFilter.GaussianBlur(w // 40)).resize((w, h), Image.Resampling.BILINEAR)
    return m.point(lambda v: int(255 - (255 - v) * strength))


def fx_vignette(ctx, s):
    if ctx.on(s.get('on', True), True):
        im = ctx.im
        ctx.im = Image.composite(im, Image.new('RGB', im.size, '#000000'), vignette_mask(im.size[0], im.size[1], s.get('strength', .45)))


def fx_title(ctx, s):
    a, b = ctx.t(s['from']), ctx.t(s['to'])
    if not a <= ctx.f < b:
        return
    cam = ctx.cam
    fade = ctx.fr(8)
    al = min(1, (ctx.f - a + 1) / fade, (b - ctx.f) / fade)
    d = ImageDraw.Draw(ctx.im, 'RGBA')
    px = round(cam.H * s.get('size', .11))
    y = round(cam.H * s.get('y', .45))
    col = hexrgb(s.get('color', '#fff4d9'))
    d.text((cam.W // 2, y), s.get('text', ''), font=font(px), fill=col + (int(255 * al),), anchor='mm')
    if s.get('sub'):
        d.text((cam.W // 2, y + round(px * 1.1)), s['sub'], font=font(round(px * .38), False),
               fill=(220, 226, 240, int(230 * al)), anchor='mm')


FX = {
    'flash': (fx_flash, 'post'), 'dim': (fx_dim, 'post'), 'vignette': (fx_vignette, 'post'),
    'burst': (fx_burst, 'fx'), 'sweat': (fx_sweat, 'fx'), 'puff': (fx_puff, 'fx'),
    'shake': (fx_shake, 'cam'), 'glow': (fx_glow, 'glow'), 'title': (fx_title, 'top'),
}
