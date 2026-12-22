"""本集自定义组件：表情包贴纸（黄色笑脸），用于“哈哈/表情越堆越多”的镜头。"""
import math

from kit import PropDef, shape_geo, wtext


def sticker(ctx, spec, g):
    x, y = g['default']
    r = ctx.val(spec.get('r'), 44)
    p = ctx.p
    p.circle(x + r * 0.08, y + r * 0.1, r, '#2a2233')
    p.circle(x, y, r, '#ffd34d')
    p.circle(x - r * 0.32, y - r * 0.16, r * 0.10, '#2a2233')
    p.circle(x + r * 0.32, y - r * 0.16, r * 0.10, '#2a2233')
    p.circle(x - r * 0.52, y + r * 0.12, r * 0.12, '#ff9a8a')
    p.circle(x + r * 0.52, y + r * 0.12, r * 0.12, '#ff9a8a')
    pts = []
    for i in range(13):
        a = math.radians(20 + i * 140 / 12)
        pts.append((x + r * 0.46 * math.cos(a), y + r * 0.10 + r * 0.46 * math.sin(a)))
    p.line(pts, max(4, r * 0.11), '#2a2233', caps=True)


def backarrow(ctx, spec, g):
    """盖住 phone_cu 内置返回箭头「‹」的缺字方框，换成手绘左箭头。"""
    x, y = g['default']
    p = ctx.p
    p.rect(x - 70, y - 48, 140, 96, '#f7f8fa')
    p.line([(x + 16, y - 25), (x - 10, y), (x + 16, y + 25)], 9, '#151a28')


PROPS = {'sticker': PropDef(shape_geo, sticker, keys={'r'}),
         'backarrow': PropDef(shape_geo, backarrow)}
