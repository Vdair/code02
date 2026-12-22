"""Render a cast-roster sheet with the real Beat Story rig.

Usage (from the project root):
    .venv/bin/python characters/preview.py
    .venv/bin/python characters/preview.py characters/cast.json characters/preview.png

Each panel uses the same Look fields as film.json cast, so what you see is what
the engine will draw inside an episode.
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / '.claude/skills/beat-story/scripts'),
                str(ROOT / '.claude/skills/beat-story/engine')]

from PIL import Image, ImageDraw  # noqa: E402

import kit  # noqa: E402
from rig import Arm, Cam, Look, Painter, person  # noqa: E402

LOOK_KEYS = {'body', 'rim', 'hair', 'accent', 'cuff', 'facing', 'scale', 'arm', 'style',
             'glasses', 'hoodie', 'girth', 'beard', 'tie', 'hand', 'name', 'note'}
HAIR = {'short': '短发', 'side': '偏分', 'bun': '盘发', 'buzz': '寸头',
        'bald': '秃顶', 'bob': '波波头', 'ponytail': '马尾'}


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / 'cast.json'
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / 'preview.png'
    cast = json.loads(src.read_text(encoding='utf-8'))
    cols = 4
    rows = max(1, math.ceil(len(cast) / cols))
    W, ch = 1920, 560
    H = rows * ch
    cw = W // cols
    img = Image.new('RGB', (W, H), '#0b1020')
    d = ImageDraw.Draw(img)
    cam = Cam(W)
    pen = Painter(d, cam)

    for i, (who, raw) in enumerate(cast.items()):
        spec = {k: v for k, v in raw.items() if k in LOOK_KEYS}
        accent = spec.get('accent', '#8fb6ff')
        name = spec.pop('name', who)
        note = spec.pop('note', '')
        extra = {k: spec.pop(k) for k in ('tie', 'hand') if k in spec}

        cx, cy = (i % cols) * cw, (i // cols) * ch
        d.rounded_rectangle((cx + 12, cy + 12, cx + cw - 12, cy + ch - 12),
                            radius=20, fill='#111a2e', outline='#2a3a5c', width=2)
        d.rounded_rectangle((cx + 12, cy + 12, cx + cw - 12, cy + ch - 12),
                            radius=20, outline=accent, width=3)
        d.text((cx + 36, cy + 28), who, font=kit.font(20), fill='#8ca0c8', anchor='lt')
        d.text((cx + 72, cy + 24), name, font=kit.font(32), fill=accent, anchor='lt')
        d.text((cx + 36, cy + 70), note, font=kit.font(20, False), fill='#aab6d0', anchor='lt')

        look = Look(**{k: tuple(v) if isinstance(v, list) else v
                       for k, v in spec.items()})
        look.scale *= 0.55
        x, y = cx + cw / 2, cy + 240
        s = look.scale
        g = float(getattr(look, 'girth', 1.0) or 1.0)
        hand = extra.get('hand', 17)
        arms = [Arm((22, 34), (x + 72 * s * g, y + 210 * s), hand=hand),
                Arm((-14, 30), (x + 50 * s * g, y + 220 * s), hand=hand)]
        person(pen, look, x, y, arms=arms, gaze=(x + 120, y + 30))
        if extra.get('tie'):
            fc = look.facing or 1
            pen.line([(x, y + 21 * s), (x + 4 * fc * s, y + 88 * s)], 15, look.accent)

        flags = [HAIR.get(raw.get('hair', 'short'), raw.get('hair', 'short'))]
        for key, label in (('glasses', '眼镜'), ('hoodie', '连帽衫'), ('tie', '领带'), ('beard', '胡须')):
            if raw.get(key):
                flags.append(label)
        h = '高' if raw.get('scale', 1.4) >= 1.5 else ('矮' if raw.get('scale', 1.4) <= 1.36 else '中等')
        b = '胖/壮' if g >= 1.32 else ('瘦' if g <= 0.9 else '匀称')
        txt = f'{h} · {b} · ' + ' / '.join(flags)
        d.text((cx + 36, cy + ch - 44), txt, font=kit.font(18, False), fill='#7e8eae', anchor='lt')

    img.save(out)
    print(out)


if __name__ == '__main__':
    main()
