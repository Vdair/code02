"""Reusable 2D human-silhouette rig for beat-story films. Needs Pillow.

Everything is a pure function of the absolute film frame, so any frame renders on its own
(random access, segment caching, before/after frame checks). World space is 1920x1080, origin
top left. A new story writes its own scene: positions, keys and camera. This module only
supplies the parts every silhouette film needs:

  keys(f, [(frame, value), ...])   eased hold-and-move curve, value = number or tuple
  lagged(fn, f, delay)             same curve some frames later (hair, collar, sleeves)
  ik(shoulder, wrist, a, b, bend)  two-bone arm IK
  Cam                              world -> pixels with pan and zoom
  Look + person(...)               upper-body silhouette (head, torso, arms; no legs or
                                   walk cycle) with rim light, hair,
                                   collar/accent, eye, cuffs and IK arms
"""
import math
from dataclasses import dataclass, field

def clamp(t, a=0., b=1.):
    return a if t < a else b if t > b else t

def ease(t):
    t = clamp(t)
    return t*t*(3-2*t)

def mix(a, b, u):
    if isinstance(a, (tuple, list)):
        return tuple(x+(y-x)*u for x, y in zip(a, b))
    return a+(b-a)*u

def keys(f, table):
    """Hold the first value before the first key and the last after the last; ease between keys."""
    if f <= table[0][0]:
        return table[0][1]
    for (f0, v0), (f1, v1) in zip(table, table[1:]):
        if f < f1:
            return mix(v0, v1, ease((f-f0)/max(1e-9, f1-f0)))
    return table[-1][1]

def lagged(fn, f, delay):
    return fn(f-delay)

def ik(shoulder, wrist, a, b, bend=0):
    """Elbow and (reachable) wrist. Distance clamped into |a-b|+e .. a+b-e.
    bend=+1/-1 picks a side; 0 lets the elbow hang (the lower of the two solutions)."""
    sx, sy = shoulder
    dx, dy = wrist[0]-sx, wrist[1]-sy
    d = math.hypot(dx, dy) or 1e-9
    dc = clamp(d, abs(a-b)+1e-3, a+b-1e-3)
    ux, uy = dx/d, dy/d
    x = (a*a-b*b+dc*dc)/(2*dc)
    h = math.sqrt(max(0., a*a-x*x))
    if not bend:
        bend = 1 if ux >= 0 else -1                   # elbow y = sy+uy*x+bend*ux*h: take the lower one
    h *= bend
    return (sx+ux*x-uy*h, sy+uy*x+ux*h), (sx+ux*dc, sy+uy*dc)

class Cam:
    def __init__(self, width, world=(1920, 1080)):
        self.world = world
        self.W, self.H = width, round(width*world[1]/world[0])
        self.s = width/world[0]
        self.set()
    def set(self, cx=None, cy=None, zoom=1.):
        self.cx = self.world[0]/2 if cx is None else cx
        self.cy = self.world[1]/2 if cy is None else cy
        self.zoom = zoom
        return self
    def p(self, x, y):
        return (round(((x-self.cx)*self.zoom+self.world[0]/2)*self.s),
                round(((y-self.cy)*self.zoom+self.world[1]/2)*self.s))
    def n(self, v):
        return max(1, round(v*self.zoom*self.s))

class Painter:
    """Thin Pillow wrapper in world coordinates."""
    def __init__(self, draw, cam):
        self.d, self.c = draw, cam
    def circle(self, x, y, r, fill):
        r = self.c.n(r); px, py = self.c.p(x, y)
        self.d.ellipse([px-r, py-r, px+r, py+r], fill=fill)
    def ellipse(self, x, y, rx, ry, fill):
        (a, b), (c, d) = self.c.p(x-rx, y-ry), self.c.p(x+rx, y+ry)
        self.d.ellipse([a, b, c, d], fill=fill)
    def rect(self, x, y, w, h, fill, r=0):
        self.d.rounded_rectangle([self.c.p(x, y), self.c.p(x+w, y+h)], radius=self.c.n(r) if r else 0, fill=fill)
    def poly(self, pts, fill):
        self.d.polygon([self.c.p(*q) for q in pts], fill=fill)
    def line(self, pts, w, fill, caps=True):
        q = [self.c.p(*v) for v in pts]; wpx = self.c.n(w)
        self.d.line(q, fill=fill, width=wpx, joint='curve')
        for x, y in ((q[0], q[-1]) if caps else ()):
            r = wpx/2
            self.d.ellipse([x-r, y-r, x+r, y+r], fill=fill)

@dataclass
class Look:
    body: str = '#121a33'
    rim: str = '#f4c88c'          # thin environment light around the silhouette
    hair: str = 'short'           # short | side | bun | buzz | bald | bob | ponytail
    accent: str = '#5aa0e6'       # collar, hair clip
    cuff: tuple = ('#5aa0e6',)    # one colour, or several for stripes
    facing: int = 1               # +1 faces screen right, -1 left, 0 back to camera
    scale: float = 1.0
    arm: tuple = (150, 140)       # upper arm, forearm
    style: str = "profile"        # profile | classic
    glasses: bool = None          # None = only on short hair in profile style
    hoodie: bool = None           # same default, independently adjustable
    girth: float = 1.0            # body/arm width multiplier (0.65 slim .. 1.6 heavy)
    beard: bool = None            # chin/jaw beard in the profile style

@dataclass
class Arm:
    shoulder: tuple               # offset from the neck base, before facing is applied
    to: tuple                     # wrist target in world space
    bend: int = 0                 # 0 = elbow hangs; +1/-1 force a side (screen space)
    hand: float = 22              # hand radius; 0 hides the hand (behind a prop)

def _parts(look, x, y, lean, tilt, swing, arms):
    s = look.scale; fc = look.facing or 1
    g = clamp(float(getattr(look, 'girth', 1.0) or 1.0), .65, 1.7)
    nx, ny = x+lean*s, y
    hx, hy = nx+math.sin(tilt)*70*s, ny-70*s*math.cos(tilt)
    body = [('poly', [(nx-38*s*g, y+4*s), (nx+38*s*g, y+4*s), (nx+92*s*g, y+34*s), (x+104*s*g, y+280*s),
                      (x-104*s*g, y+280*s), (nx-92*s*g, y+34*s)]),
            ('poly', [(nx-22*s*g, ny+20*s), (nx+22*s*g, ny+20*s), (hx+18*s, hy+20*s), (hx-18*s, hy+20*s)]),
            ('circle', hx, hy, 58*s)]
    if look.hair == 'short':
        body += [('circle', hx-fc*8*s, hy-12*s, 58*s),
                 ('poly', [(hx+fc*4*s, hy-60*s), (hx+fc*50*s, hy-40*s), (hx+fc*22*s, hy-30*s)])]
    elif look.hair == 'side':
        sw = swing*40*s
        body += [('circle', hx-fc*6*s, hy-14*s, 57*s),
                 ('poly', [(hx-fc*40*s, hy-44*s), (hx-fc*92*s+sw, hy+4*s), (hx-fc*84*s+sw*1.6, hy+66*s), (hx-fc*52*s, hy+8*s)])]
    elif look.hair == 'bun':
        body += [('circle', hx, hy-4*s, 56*s), ('circle', hx-fc*8*s, hy-62*s, 26*s)]
    elif look.hair == 'buzz':
        body += [('circle', hx-fc*6*s, hy-11*s, 57*s)]
    elif look.hair == 'bob':
        body += [('circle', hx-fc*7*s, hy-12*s, 57*s),
                 ('poly', [(hx-fc*40*s, hy-44*s), (hx-fc*74*s, hy-10*s), (hx-fc*72*s, hy+36*s),
                           (hx-fc*50*s, hy+58*s), (hx-fc*30*s, hy+30*s), (hx-fc*36*s, hy-8*s)])]
    elif look.hair == 'ponytail':
        sw = clamp(swing, -.65, .65)*44*s*fc
        body += [('circle', hx-fc*6*s, hy-13*s, 57*s),
                 ('poly', [(hx-fc*42*s, hy-48*s), (hx-fc*84*s+sw, hy-14*s), (hx-fc*92*s+sw*1.5, hy+42*s),
                           (hx-fc*64*s+sw, hy+34*s), (hx-fc*56*s, hy-6*s)])]
    if look.facing:
        body.append(('poly', [(hx+fc*52*s, hy-8*s), (hx+fc*66*s, hy+8*s), (hx+fc*50*s, hy+14*s)]))  # nose
    else:
        body += [('circle', hx-58*s, hy+4*s, 11*s), ('circle', hx+58*s, hy+4*s, 11*s)]  # ears
    limbs, cuffs, hands = [], [], []
    a, b = look.arm[0]*s, look.arm[1]*s
    for arm in arms:
        sh = (nx+fc*arm.shoulder[0]*s*g, ny+arm.shoulder[1]*s)
        el, wr = ik(sh, arm.to, a, b, arm.bend)
        limbs.append([sh, el, wr])
        ux, uy = wr[0]-el[0], wr[1]-el[1]; L = math.hypot(ux, uy) or 1
        cuffs.append(((wr[0]-ux/L*44*s, wr[1]-uy/L*44*s), (wr[0]-ux/L*26*s, wr[1]-uy/L*26*s)))
        if arm.hand:
            hands.append((wr[0]+ux/L*arm.hand*.5*s, wr[1]+uy/L*arm.hand*.5*s, arm.hand*s*math.sqrt(g)))
    return body, limbs, cuffs, hands, (hx, hy)

def _profile(pen, look, x, y, lean, tilt, gaze, swing, arms, rim, eye, layer, head, limbs, slip):
    """Flat cutout in the same coordinate system as the classic rig."""
    from PIL import ImageColor
    s, fc = look.scale, look.facing or 1
    g = clamp(float(getattr(look, 'girth', 1.0) or 1.0), .65, 1.7)
    nx = x + lean*s
    hx, hy = head
    ink, edge, accent = look.body, look.rim, look.accent

    def tint(a, b, t):
        rgb = lambda c: ImageColor.getrgb(c) if isinstance(c, str) else c
        return tuple(round(v) for v in mix(rgb(a), rgb(b), t))

    dark = tint(ink, '#040513', .57)
    light = tint(ink, edge, .105)
    seam = tint(ink, edge, .46) if rim else ink
    glint = tint(ink, edge, .73) if rim else ink

    if layer in ('all', 'body'):
        # Body tapers from the moving shoulders to fixed hips.
        def coat(u, v):
            return mix(nx, x, clamp((v-25)/236))+fc*u*s*g, y+v*s
        def panel(col, *pts):
            pen.poly([coat(*q) for q in pts], col)
        back = [(-69,264),(-61,195),(-67,87),(-64,49),(-57,31),(-43,20),(-20,10)]
        front = [(25,10),(50,28),(65,54),(72,101),(65,198),(75,262)]
        if rim:
            pen.line([coat(*q) for q in back+front], 3*s, glint)
        panel(ink, *back, *front, (31,269),(-38,270))
        panel(dark, (-61,52),(-25,103),(-42,198),(-24,221),(-55,212),(-30,246),(-65,259))
        panel(light, (-55,32),(-26,12),(16,13),(52,38),(19,29),(-28,25))
        panel(light, (62,71),(71,105),(61,177),(52,148))
        # Collar folds over the base of the neck.
        pen.poly([coat(-21,16), (hx-20*fc*s, hy+6*s), (hx+16*fc*s, hy+18*s),
                  coat(23,17)], dark)
        hoodie = look.hair == 'short' if look.hoodie is None else look.hoodie
        if hoodie:
            hood = [(-46,-18),(-26,-13),(8,6),(24,4),(43,18),(11,33),
                    (-18,46),(-65,78),(-78,60),(-82,38),(-78,19),(-64,0)]
            panel(light,*hood)
            panel(dark,(-78,33),(-61,1),(-36,-5),(12,23),(-35,36),(-67,63))
            panel(ink,(-69,51),(-24,27),(22,22),(-65,76))
            pen.line([coat(*pt) for pt in hood[8:]+hood[:3]],2.5*s,glint)
            panel(tint(ink,accent,.76),(-61,1),(-46,-10),(-33,-8),(12,18),(-29,3))
            panel(accent,(-52,44),(-40,38),(-36,44),(-49,51))
            pen.line([coat(34,15),coat(52,57),coat(53,83)],2*s,seam)
        else:
            panel(dark,(-30,-5),(6,9),(27,6),(34,21),(19,32),(-31,19))
            panel(tint(ink,accent,.76),(-30,-5),(6,7),(27,4),(27,10),(6,14),(-30,2))

        a = clamp(tilt, -.50, .50)
        c, d = math.cos(a), math.sin(a)
        def h(u,v):
            return hx+s*(fc*u*c-v*d), hy+s*(v*c+fc*u*d)
        def cut(col, *pts):
            pen.poly([h(*pt) for pt in pts], col)
        def trace(pts, w=2.0, colour=glint):
            pen.line([h(*pt) for pt in pts], w*s, colour, caps=False)
        drift = clamp(swing,-.65,.65)*fc*31
        if look.hair == 'bun':
            pen.circle(*h(-44,-53), 27*s, glint)
            pen.circle(*h(-43,-52), 26*s, dark)
            cut(accent, (-67,-26),(-30,-54),(-28,-51),(-60,-26))
        if look.hair == 'ponytail':
            tail = [(-42,-50),(-80,-28),(-94+drift*.7,14),(-88+drift,58),(-68+drift,50),(-58,0)]
            cut(dark,*tail)
            trace([(-44,-44),(-74,-26),(-89+drift*.7,10)],1.5,seam)
            cut(accent, (-48,-52),(-40,-58),(-36,-50),(-44,-44))
        if not look.facing:
            cap = [(-51,-6),(-54,-28),(-42,-51),(-21,-65),(8,-68),(34,-57),
                   (50,-37),(55,-9),(48,16),(31,37),(32,47),(11,40),(0,46),(-30,36)]
            for side in (-1,1):
                pen.ellipse(*h(51*side,5), 8*s, 13*s, ink)
            if look.hair != 'bald':
                cut(dark,*cap)
                trace(cap[:8] if look.hair != 'buzz' else cap[:4])
                if look.hair == 'side':
                    cut(dark,(-53,-14),(-68+drift,60),(drift,47),(63+drift,59),(51,-23))
                    cut(accent,(-46,-42),(-40,-49),(-34,-42),(-40,-35))
                elif look.hair == 'bob':
                    cut(dark,(-53,-14),(-66,42),(-38,60),(0,48),(50,60),(64,42),(51,-23))
                    cut(accent,(-46,-42),(-40,-49),(-34,-42),(-40,-35))
                elif look.hair == 'ponytail':
                    cut(dark,(-51,-20),(-70,14),(-68+drift,64),(-50+drift,56),(-45,8),(48,-20))
                    cut(accent,(-48,-50),(-40,-57),(-35,-49),(-44,-43))
        else:
            jaw = [(38,-43),(50,-25),(51,-13),(49,-6),(52,0),(61,9),(60,11),
                   (53,13),(54,18),(49,20),(53,22),(49,26),(48,35),(44,39),
                   (32,38),(9,30),(-19,34),(-44,5),(-39,-43)]
            cut(ink,*jaw)
            trace(jaw[1:16],1.65)
            cut(light,(15,27),(43,37),(48,32),(44,39),(33,38))
            if look.beard:
                cut(dark,(4,26),(20,24),(34,27),(43,31),(48,36),(45,41),(36,40),(24,38),(10,34),(-8,33),(-20,30),(-16,25),(-2,28))
                trace([(6,30),(20,29),(32,32),(42,36)],1.3,seam)
            if look.hair == 'short':
                # A curved part above close-cut sides. The near lock frames the eye.
                top = [(-51,12),(-57,0),(-59,-16),(-57,-31),(-51,-45),(-41,-55),
                       (-28,-62),(-12,-66),(4,-65),(17,-61),(25,-56),(34,-60),
                       (45,-60),(56,-56),(64,-48),(68,-36),(67,-23),(61,-12)]
                fringe = [(59,-25),(55,-34),(49,-40),(39,-43),(45,-36),
                          (47,-28),(44,-20),(38,-15),(39,-25),(35,-33),(26,-40),
                          (23,-30),(19,-23),(10,-16),(4,-14),(-1,-2),(-6,2),
                          (-8,-5),(-16,-6),(-20,0),(-17,9),(-11,13),(-18,23),
                          (-24,33),(-36,30),(-46,22)]
                cut(dark,*top,*fringe)
                trace(top[1:])
                cut(light,(-55,-9),(-44,-12),(-29,-13),(-16,-11),(-22,-4),
                    (-21,6),(-14,14),(-22,22),(-28,28),(-42,22),(-51,11))
                cut(ink,(-52,4),(-36,3),(-20,9),(-14,14),(-26,29),(-40,23))
                cut(light,(-49,-29),(-38,-45),(-22,-53),(-7,-55),(7,-52),
                    (-11,-51),(-25,-46),(-39,-38))
                cut(light,(27,-55),(43,-56),(54,-52),(62,-44),(65,-34),(55,-46),(44,-51))
                cut(ink,(-33,-20),(-8,-27),(8,-40),(16,-52),(13,-40),(4,-30),(-10,-23))
                trace([(-14,-1),(-11,5)],1.8,seam)
            elif look.hair == 'bald':
                pass
            elif look.hair == 'buzz':
                top = [(-51,10),(-55,-6),(-54,-25),(-47,-42),(-34,-54),(-17,-60),(1,-60),
                       (18,-56),(32,-48),(43,-38),(50,-26),(53,-10)]
                cut(dark,*top)
                trace(top[:9])
                cut(light,(-48,-30),(-38,-46),(-22,-54),(-5,-55),(9,-52),(-9,-48),(-26,-42),(-40,-34))
            else:
                top = [(-56,1),(-56,-22),(-51,-40),(-42,-53),(-27,-64),(-8,-68),
                       (11,-67),(29,-61),(44,-49),(54,-34),(59,-14)]
                if look.hair == 'side':
                    locks = [(40,-22),(22,-35),(16,-20),(3,-7),(-4,16),(0,28),
                             (12,36),(0,42),(-29+drift,36),(-56+drift,45),
                             (-72+drift,42),(-86+drift,30),(-68+drift,29),(-57,15)]
                elif look.hair == 'bob':
                    locks = [(40,-22),(22,-35),(16,-20),(3,-7),(-4,16),(0,28),(12,36),
                             (-4,46),(-28,50),(-52,40),(-64,18),(-59,-8),(-49,-24)]
                elif look.hair == 'ponytail':
                    locks = [(33,-26),(24,-21),(11,-8),(8,12),(2,-4),(-6,-5),(-9,7),
                             (-1,16),(-17,15),(-31,27),(-33,38),(-43,26),(-53,8)]
                else:
                    locks = [(33,-26),(24,-21),(11,-8),(8,12),(2,-4),(-6,-5),(-9,7),
                             (-1,16),(-17,15),(-31,27),(-33,38),(-43,26),(-53,8)]
                cut(dark,*top,*locks)
                trace(top)
                cut(light,(-52,-9),(-49,-36),(-32,-54),(-20,-58),(-40,-38))
                cut(light,(10,-12),(8,17),(14,31),(6,24))
                if look.hair == 'side':
                    trace([(-57,15),(-68+drift,29),(-86+drift,30)],1.8)
                    cut(accent,(-46,-42),(-40,-49),(-34,-42),(-40,-35))
                elif look.hair == 'bob':
                    trace([(-57,15),(-60+drift*.35,30),(-45+drift*.35,43)],1.8)
                    cut(accent,(-46,-42),(-40,-49),(-34,-42),(-40,-35))
                elif look.hair == 'ponytail':
                    cut(accent,(-46,-42),(-40,-49),(-34,-42),(-40,-35))
            glasses = look.hair == 'short' if look.glasses is None else look.glasses
            if glasses:
                wire = tint(edge, accent, .32)
                ring = [(39+9*slip+15*math.cos(i*math.pi/12),-2+18*slip+18*math.sin(i*math.pi/12))
                        for i in range(25)]
                cut(ink,*ring)
                trace([(-8,0),(24+9*slip,-5+18*slip)],2.2,wire)
                trace(ring,2.6,wire)
                trace(ring[14:19],3.2,edge)
            if eye == 'closed':
                trace([(26,-3),(32,0),(39,1),(45,-2)],2.8,edge)
            elif eye:
                ex,ey = h(36,-3)
                dx,dy = (gaze[0]-ex,gaze[1]-ey) if gaze else (fc,0)
                length = math.hypot(dx,dy) or 1
                # Shape the lids independently of gaze. Keep the pupil inside the eye.
                u, v = 36, -2
                px = u + clamp(fc*(c*dx+d*dy)/length,-1,1)*3.8
                py = v + clamp((-d*dx+c*dy)/length,-1,1)*2.0
                cut(edge,(u-11,v-2),(u-4,v-6),(u+4,v-6),(u+10,v-3),
                    (u+8,v+3),(u+3,v+6),(u-4,v+5),(u-8,v+2))
                pen.circle(*h(px,py),4.0*s,dark)
                cut(edge,(px+.3,py-1.6),(px+1.4,py-2.7),(px+2.5,py-1.6),(px+1.4,py-.5))
                trace([(u-12,v-3),(u-5,v-7),(u+4,v-7),(u+10,v-4)],2,dark)
                cut(seam,(u-9,v-9),(u-4,v-12),(u+5,v-11),(u+8,v-9),(u-4,v-9))

    if layer in ('all', 'arms'):
        aw = math.sqrt(g)
        for arm, (sh, el, wr) in zip(arms, limbs):
            # Both sleeve sections share the elbow, even when the forearm folds back.
            for i,(p,q,r0,r1) in enumerate(((sh,el,27*aw,20*aw),(el,wr,20*aw,13*aw))):
                length = math.dist(p,q) or 1
                ux,uy = (q[0]-p[0])/length,(q[1]-p[1])/length
                def offset(t, w):
                    return q[0]+s*(ux*t-uy*w), q[1]+s*(uy*t+ux*w)
                def shape(col,*pts):
                    pen.poly([offset(t,w) for t,w in pts],col)
                start = -length/s
                if rim:
                    pen.circle(*p, (r0+1.05)*s, seam)
                    pen.line([offset(start,-r0),offset(0,-r1)],3*s,glint)
                    pen.line([offset(start,r0),offset(0,r1)],3*s,seam)
                pen.circle(*p,r0*s,ink)
                shape(ink,(start,-r0),(0,-r1),(0,r1),(start,r0))
                shape(light,(start,-r0),(start*.45,-r1),(start*.8,2-r0),(start+6,-r0+7))
                shape(dark,(start,r0-2),(-28,r1-11),(-39,r1-3),(-6,r1-6),(0,r1))
            hw = 16*aw
            shape(dark,(-32,-hw),(-5,-hw+2),(-5,hw-2),(-32,hw))
            for j,col in enumerate(look.cuff):
                t = -30+13*j/len(look.cuff)
                z = t+13/len(look.cuff)
                shape(col,(t,-hw),(z,-hw),(z,hw),(t,hw))
            if arm.hand:
                k = arm.hand/17*aw
                pts = [(-8,-10),(2,-12),(9,-16),(15,-16),(17,-13),(14,-10),(21,-9),
                       (25,-5),(26,1),(23,8),(17,12),(5,12),(-8,9)]
                palm = [offset(t*k,w*k) for t,w in pts]
                if rim:
                    pen.line(palm,3*s,glint)
                pen.poly(palm,ink)
                shape(light,(2*k,-11*k),(15*k,-14*k),(10*k,-7*k))

def person(pen, look, x, y, *, lean=0., tilt=0., gaze=None, swing=0., arms=(), rim=True, eye=True, layer='all', glasses_slip=0.):
    """Draw one silhouette. (x, y) is the neck base. lean shifts the head and shoulders in world x,
    tilt in radians (+ = head toward screen right), gaze = world point the eye looks at,
    swing = hair swing in radians (feed it lagged motion). layer = 'body' or 'arms' lets a
    prop (a table) sit between torso and arms. Returns the head centre and the reached wrists."""
    s = look.scale
    body, limbs, cuffs, hands, head = _parts(look, x, y, lean, tilt, swing, arms)
    do_body, do_arms = layer in ('all', 'body'), layer in ('all', 'arms')
    if look.style == 'profile':
        _profile(pen, look, x, y, lean, tilt, gaze, swing, arms, rim, eye, layer, head, limbs, glasses_slip)
        return head, [pts[-1] for pts in limbs]
    def shapes(colour, grow):
        if do_body:
            for kind, *v in body:
                if kind == 'poly':
                    pen.poly(v[0], colour) if not grow else pen.line(v[0]+[v[0][0]], grow*2, colour)
                else:
                    pen.circle(v[0], v[1], v[2]+grow, colour)
        if do_arms:
            for pts in limbs:
                pen.line(pts, 40*s*math.sqrt(clamp(float(getattr(look, 'girth', 1.0) or 1.0), .65, 1.7))+grow*2, colour)
            for hx, hy, r in hands:
                pen.circle(hx, hy, r+grow, colour)
    if rim:
        shapes(look.rim, 3)
    shapes(look.body, 0)
    nx = x+lean*s
    if do_body:
        pen.line([(nx-26*s, y+14*s), (nx+26*s, y+14*s)], 9*s, look.accent)          # collar
        if look.hair == 'side':
            pen.circle(head[0]-(look.facing or 1)*40*s, head[1]-34*s, 9*s, look.accent)  # hair clip
    for (p0, p1) in (cuffs if do_arms else ()):
        cols = look.cuff
        for i, col in enumerate(cols):
            u0, u1 = i/len(cols), (i+1)/len(cols)
            q0 = (p0[0]+(p1[0]-p0[0])*u0, p0[1]+(p1[1]-p0[1])*u0)
            q1 = (p0[0]+(p1[0]-p0[0])*u1, p0[1]+(p1[1]-p0[1])*u1)
            pen.line([q0, q1], 41*s, col, caps=False)
    if do_arms:                                   # hands stay on top of the cuffs
        for hx, hy, r in hands:
            if rim:
                pen.circle(hx, hy, r+3, look.rim)
            pen.circle(hx, hy, r, look.body)
    if eye and look.facing and do_body:
        ex, ey = head[0]+look.facing*30*s, head[1]-6*s
        gx, gy = (gaze[0]-ex, gaze[1]-ey) if gaze else (look.facing, 0)
        L = math.hypot(gx, gy) or 1
        if eye == 'closed':
            pen.line([(ex-6*s,ey),(ex,ey+3*s),(ex+6*s,ey)],3*s,look.rim)
        else:
            pen.line([(ex, ey), (ex+gx/L*12*s, ey+gy/L*12*s)], 6*s, look.rim)
    return head, [pts[-1] for pts in limbs]
