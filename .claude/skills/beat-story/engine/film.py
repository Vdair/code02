"""film.json -> frames. Declarative engine of Beat Story 3.0 (schema: ref/guide.md)."""
import hashlib
import importlib.util
import json
import math
import re
import sys
from dataclasses import replace, fields
from fractions import Fraction as Q
from pathlib import Path

from PIL import Image, ImageDraw

ENGINE = Path(__file__).resolve().parent
SKILL = ENGINE.parent
REPO_ROOT = SKILL.parents[2]
for _p in (SKILL / 'scripts', ENGINE, REPO_ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from rig import Cam, Painter, Look, ease, mix as lerp  # noqa: E402
import reaction
import kit  # noqa: E402

SOUNDS = ('tap', 'thud', 'snap', 'paper', 'ping', 'swish', 'tick', 'slide')
TIME_RE = re.compile(r'^\s*([A-Za-z_]\w*)\s*(?:([+-])\s*(\d+))?\s*$')
ANCHOR_RE = re.compile(r'^\s*([A-Za-z_]\w*)(?:\.([A-Za-z_]\w*))?(~(?:type|write)(?:\d+(?:\.\d+)?)?)?\s*'
                       r'(?:\+\s*\[\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\])?\s*$')
TOP_KEYS = {'caption_mode', 'motion', 'title', 'fps', 'size', 'music', 'cast', 'cues', 'shots', 'captions', 'frames', 'end', 'note', 'width'}
MUSIC_KEYS = {'preset', 'anchor', 'start', 'lead', 'start_beat', 'end_cue', 'tail', 'gain', 'bpm', 'file', 'check_anchor',
              'seconds'}
CUE_KEYS = {'id', 'frame', 'at', 'beat', 'pos', 'role', 'min', 'window', 'sound', 'action', 'camera', 'fx', 'note'}
# cue.sound: what the action sounds like -> layered synth hits, dB over the local music (from Music Sync 0.1 profiles)
SOUND_KITS = {
    'stamp': [['thud', 0, 5], ['tap', 0, -1.7]], 'book': [['thud', 0, 5], ['paper', 0, .6]],
    'books': [['thud', 0, 6], ['paper', 0, 2], ['paper', 3, 1]], 'crash': [['thud', 0, 6], ['snap', 0, 0], ['paper', 0, 1.4]],
    'switch': [['snap', 0, 5]], 'message': [['ping', 0, 5]], 'paperwork': [['paper', 0, 5]], 'clock': [['tick', 0, 6]],
    'glance': [['swish', -6, 2.8]], 'whoosh': [['swish', -6, 5]], 'chair': [['slide', 0, 4]], 'knock': [['tap', 0, 6], ['tap', 9, 4]],
    'door': [['thud', 0, 3], ['slide', -10, 2]], 'snap': [['snap', 0, 6]], 'write': [['paper', 0, 1, {'pitch': 1.6}]],
    'cup': [['tap', 0, 4, {'pitch': .8}]], 'step': [['tap', 0, 2, {'pitch': .6}]], 'type': [['tap', 0, 1], ['tap', 4, -1]],
}
SYNC_ROLES = ('action', 'impact', 'detail', 'cut', 'hold', 'motion')
SHOT_KEYS = {'id', 'from', 'set', 'variant', 'cam', 'actors', 'props', 'fx', 'stamp', 'stamp_until', 'note', 'like', 'ok'}
OK_KINDS = ('frame', 'door', 'caption', 'foley', 'silence', 'pen')  # shot.ok: warning kinds the author accepts for that shot
ACTOR_KEYS = {'eyes', 'glasses_slip', 'slump', 'react', 'who', 'pose', 'at', 'lean', 'tilt', 'gaze', 'hands', 'drop', 'facing', 'rim', 'visible', 'arms', 'front',
              'hand', 'note'}
CAP_KEYS = {'from', 'to', 'hit', 'text', 'key', 'reveal', 'color', 'pos', 'scale', 'role'}
LOOK_KEYS = {f.name for f in fields(Look)}
CAST_EXTRA = {'tie', 'hand', 'name', 'note'}


class FilmError(Exception):
    pass


class Skip(FilmError):
    """Refers to something already reported (a broken cue): stay quiet, no second error."""


class Placed(FilmError):
    """Message already names its field."""


MAX_ERRORS = 12
SOUND_DB = {'tick': 8, 'slide': 8}  # default dB over local music when a cue fx gives none (others: 5)


def num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def is_time(k):
    return num(k) or (isinstance(k, str) and TIME_RE.match(k) is not None)


EASES = {'smooth': None, 'in': lambda u: u * u, 'out': lambda u: 1 - (1 - u) ** 3, 'linear': lambda u: u,
         'hold': lambda u: 0.0}


def is_track(v):
    """Keyframes: a list of [time, value] or [time, value, ease] (ease of the move that starts at this key:
    smooth / in (accelerate, falls) / out (snap then settle) / linear / hold); time is a frame or "cue" / "cue+12"."""
    return isinstance(v, list) and len(v) > 0 and all(
        isinstance(e, list) and (len(e) == 2 or (len(e) == 3 and isinstance(e[2], str) and e[2] in EASES)) and is_time(e[0]) for e in v)


def is_point(v):
    return isinstance(v, (list, tuple)) and len(v) == 2 and all(num(x) for x in v)


def is_place(v):
    """A fixed place: [x, y] or an anchor name."""
    return is_point(v) or isinstance(v, str)


def place_track(v):
    return is_track(v) and all(is_place(e[1]) for e in v)


def place_error(v):
    if isinstance(v, list) and len(v) >= 2 and all(is_point(x) for x in v):
        return f'{v} 是 {len(v)} 个坐标，这里只能放一个位置 → 固定写 [x,y]；要移动写 [[时间,[x,y]],...]'
    if is_track(v):
        return f'关键帧的值要是坐标或锚点，得到 {v[0][1]!r} → 写 [[时间,[x,y]],...] 或 [[时间,"A.head"],...]'
    return f'要写 [x,y]、锚点名或关键帧 [[时间,[x,y]],...]，得到 {v!r}'


def hand_specs(hs):
    """hands → one spec per hand, decided by structure: a pair of numbers is always a fixed point here,
    a track is a list of [time, place] pairs. One hand: place or track; two hands: [hand1, hand2]."""
    if hs == []:
        return []  # no visible arms
    if is_place(hs) or place_track(hs):
        return [hs]
    if isinstance(hs, list) and 1 <= len(hs) <= 2 and all(is_place(h) or place_track(h) for h in hs):
        return hs
    raise FilmError(f'看不懂 {json.dumps(hs, ensure_ascii=False)[:80]} → 一只手写 [x,y]、"A.rest" 或 [[时间,[x,y]],...]；'
                    '两只手写 [手1, 手2]，每只手同上')


def strip_nulls(d):
    """null on any field = back to the default (also undoes a value inherited through like)."""
    return {k: v for k, v in d.items() if v is not None}


def labeled(label, fn):
    """Run fn; name the field in any error it raises (once)."""
    try:
        return fn()
    except (Skip, Placed):
        raise
    except (FilmError, kit.KitError) as e:
        raise Placed(f'{label}：{e}')
    except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError, AttributeError) as e:
        raise Placed(f'{label}：{type(e).__name__}: {e}')


def error_text(errs):
    errs = list(dict.fromkeys(errs))
    groups = {}  # the same render-time problem in several shots → one line
    for e in errs:
        m = re.match(r'^镜头 (\S+) 第 \d+ 帧：(.*)$', e)
        groups.setdefault(m.group(2) if m else e, []).append(m.group(1) if m else None)
    errs = [msg if ids == [None] else f"镜头 {'、'.join(i for i in ids if i)}：{msg}" for msg, ids in groups.items()]
    head = f'film.json 有 {len(errs)} 处问题（已全部列出，一次改完再运行；只检查不渲染：bs.py check <目录>）：'
    lines = [f'  {i}. {e}' for i, e in enumerate(errs[:MAX_ERRORS], 1)]
    if len(errs) > MAX_ERRORS:
        lines.append(f'  …另有 {len(errs) - MAX_ERRORS} 处，改完上面的再检查')
    return '\n'.join([head] + lines)


def load_json(path, what):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except json.JSONDecodeError as e:
        raise FilmError(f'{what} 第 {e.lineno} 行第 {e.colno} 列 JSON 格式错误：{e.msg}')


class Shot:
    def __init__(self, i, spec, f0, f1):
        self.i, self.spec, self.f0, self.f1 = i, spec, f0, f1
        self.id = spec['id']


class Film:
    """Loading validates everything and reports all problems at once (up to MAX_ERRORS lines).
    defer=True keeps them in self.errors so load() can add render-time problems before raising."""

    def __init__(self, ep, defer=False):
        self.ep = Path(ep).resolve()
        self.path = self.ep / 'film.json'
        if not self.path.is_file():
            raise FilmError(f'找不到 {self.path}')
        d = self.d = load_json(self.path, 'film.json')
        if not isinstance(d, dict):
            raise FilmError('film.json 顶层必须是对象 {...}')
        self.errors, self.bad_cues, self.bad_shots = [], set(), set()
        bad = set(d) - TOP_KEYS
        if bad:
            self.err(f'顶层：未知字段 {sorted(bad)} → 删掉或改成 {sorted(TOP_KEYS)} 之一')
        self.title = d.get('title', self.ep.name)
        self.fps = d.get('fps', 60)
        if self.fps not in (24, 25, 30, 50, 60):
            self.err(f'fps：只支持 24/25/30/50/60，得到 {self.fps!r} → 写 60')
            self.fps = 60
        if d.get('size', [1920, 1080]) != [1920, 1080]:
            self.err('size：只支持 [1920,1080]（横版世界坐标）→ 删掉 size')
        self.sets, self.props, self.fxs = dict(kit.SETS), dict(kit.PROPS), dict(kit.FX)
        self.props.update(reaction.register(kit))
        self.motion = None
        self._shared()
        self._custom()
        for part in (self._cast, self._music, self._cues):
            self.guard(part)
        if not hasattr(self, 'N'):  # no timeline: nothing after this can be checked
            self.raise_errors(force=True)
        if 'motion' in d:
            # build it even when earlier parts had errors, so shots that name a cycle are not reported as unknown anchors
            try:
                self.motion = reaction.Motion(self)
            except (ValueError, KeyError, TypeError, IndexError, AttributeError, FilmError) as exc:
                if not self.errors:
                    raise FilmError(f'motion：{exc}') from exc
        for part in (self._shots, self._captions, self._events):
            self.guard(part)
        self.code_hash = self._code_hash()
        if not defer:
            self.raise_errors()

    def err(self, msg):
        self.errors.append(str(msg))

    def guard(self, fn, *args, where=''):
        try:
            return fn(*args)
        except Skip:
            return None
        except FilmError as e:
            self.err(f'{where}{e}')
            return None

    def raise_errors(self, force=False):
        if self.errors:
            raise FilmError(error_text(self.errors))
        if force:
            raise FilmError('film.json 无法建立时间线：检查 cues 和 music.end_cue')

    # ------------------------------------------------------------ parts
    def _shared(self):
        """Register the repo-wide shared FX layer; episode custom.py overrides later."""
        flow_path = REPO_ROOT / 'shared' / 'flow.py'
        if not flow_path.is_file():
            return
        try:
            import shared.flow as flow
        except Exception as e:  # noqa: BLE001
            raise FilmError(f'shared/flow.py 加载失败：{type(e).__name__}: {e}')
        for name, fn in getattr(flow, 'FX', {}).items():
            g = fn
            def _w(c, s, _g=g):
                return _g(c, c.f, s)
            _w.sfx_events = getattr(fn, 'sfx_events', None)
            self.fxs[name] = (_w, getattr(fn, 'phase', 'fx'))

    def _custom(self):
        self.custom = self.ep / 'custom.py'
        if not self.custom.is_file():
            return
        spec = importlib.util.spec_from_file_location(f'bs_custom_{abs(hash(str(self.custom)))}', self.custom)
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
        except Exception as e:  # noqa: BLE001
            raise FilmError(f'custom.py 加载失败：{type(e).__name__}: {e}')
        for name, fn in getattr(mod, 'PROPS', {}).items():
            if isinstance(fn, kit.PropDef):
                self.props[name] = fn
            else:
                self.props[name] = kit.PropDef(kit.shape_geo, (lambda g: lambda c, s, _g: g(c, c.f, s))(fn),
                                               keys=set(getattr(fn, 'keys', ())) | {'*'})
        for name, fn in getattr(mod, 'FX', {}).items():
            g = fn
            def _cw(c, s, _g=g):
                return _g(c, c.f, s)
            _cw.sfx_events = getattr(fn, 'sfx_events', None)
            self.fxs[name] = (_cw, getattr(fn, 'phase', 'fx'))
        anchors = getattr(mod, 'ANCHORS', {})
        for name, fn in getattr(mod, 'SETS', {}).items():
            if isinstance(fn, kit.SetDef):
                self.sets[name] = fn
            else:
                self.sets[name] = kit.SetDef(name, ['default'], anchors.get(name, {}), keys={'*'},
                                             back=(lambda g: lambda c, s, v: g(c, c.f, s))(fn))

    def _cast(self):
        self.cast, self.cast_extra = {}, {}
        for who, v in (self.d.get('cast') or {}).items():
            self.cast[who], self.cast_extra[who] = Look(), {}  # stand-in, so a bad cast entry is reported once
            self.guard(self._cast_one, who, v, where=f'cast.{who}')

    def _cast_one(self, who, v):
        if not isinstance(v, dict):
            raise FilmError('：必须是对象 {"hair": "short", ...}')
        v = strip_nulls(v)
        bad = set(v) - LOOK_KEYS - CAST_EXTRA
        if bad:
            act = sorted(bad & {'react', 'lean', 'tilt', 'gaze', 'pose', 'hands', 'arms', 'at', 'drop'})
            raise FilmError(f'：未知字段 {sorted(bad)} → 可用 {sorted(LOOK_KEYS | CAST_EXTRA)}'
                            + (f"；{'、'.join(act)} 是表演字段，写在镜头的 actors 里" if act else ''))
        if v.get('hair', 'short') not in ('short', 'side', 'bun', 'buzz', 'bald', 'bob', 'ponytail'):
            raise FilmError('.hair：只能是 short/side/bun/buzz/bald/bob/ponytail')
        for field in ('glasses', 'hoodie', 'beard'):
            if field in v and not isinstance(v[field], bool):
                raise FilmError(f'.{field}：只能是 true/false')
        if 'girth' in v and (not num(v['girth']) or not 0.65 <= float(v['girth']) <= 1.7):
            raise FilmError('.girth：写 0.65–1.7 之间的数（1 为标准，>1 更宽，<1 更瘦）')
        if v.get('style', 'profile') not in ('profile', 'classic'):
            raise FilmError('.style：只能是 profile/classic')
        self.cast[who] = Look(**{k: tuple(x) if isinstance(x, list) else x for k, x in v.items() if k in LOOK_KEYS})
        self.cast_extra[who] = {k: x for k, x in v.items() if k in CAST_EXTRA}

    def _music(self):
        m = self.music = strip_nulls(dict(self.d.get('music') or {}))
        bad = set(m) - MUSIC_KEYS
        if bad:
            self.err(f'music：未知字段 {sorted(bad)} → 可用 {sorted(MUSIC_KEYS)}')
        self.preset = None
        if m.get('preset'):
            pf = SKILL / 'presets' / f"{m['preset']}.json"
            if pf.is_file():
                self.preset = load_json(pf, pf.name)
            else:
                self.err(f"music.preset：没有 {m['preset']!r} → 用 {[p.stem for p in (SKILL / 'presets').glob('*.json')]} 或删掉")
        self.bpm = m.get('bpm') or (self.preset or {}).get('bpm')
        cues = self.d.get('cues')
        self.sync = isinstance(cues, list) and any(isinstance(c, dict) and 'pos' in c for c in cues)
        an = m.get('anchor')
        if self.sync:   # music-driven: the payoff second may be left to the analysis
            an = {'cue': 'reveal'} if an is None else an
            if not isinstance(an, dict) or not isinstance(an.get('cue', 'reveal'), str) or ('at' in an and not num(an['at'])):
                self.err('music.anchor：写 {"cue": "reveal"}（自动挑高潮）或 {"cue": "reveal", "at": 原曲秒}（指定）')
                an = {'cue': 'reveal'}
            an = dict(an, cue=an.get('cue', 'reveal'))
        elif an is not None and (not isinstance(an, dict) or not num(an.get('at'))):
            self.err('music.anchor：要写成 {"cue": "reveal", "at": 91.634}（at 为原曲秒）；或给 cue 写 pos 让音乐自动排拍')
            an = None
        self.anchor = an
        fps = Q(self.fps)
        self.start = Q(0)
        if self.sync:
            pass   # start comes from the scheduler (or music.start as a lock) in _cues_sync
        elif 'start' in m and num(m['start']):
            self.start = Q(str(m['start']))
        elif an and ('lead' in m or 'start_beat' in m):
            lead = None
            if 'lead' in m and num(m['lead']):
                lead = Q(str(m['lead']))
            elif 'lead' in m:
                self.err('music.lead：要写秒数（锚点前留多长）')
            elif not self.bpm:
                self.err('music.start_beat：需要 bpm → 写 music.bpm 或用预设')
            else:
                lead = -Q(str(m['start_beat'])) * 60 / Q(str(self.bpm))
            if lead is not None:
                af = math.floor(lead * fps + Q(1, 2))
                self.start = Q(str(an['at'])) - Q(af) / fps
        if self.start < 0:
            self.err(f'music：音乐起点为负（{float(self.start):.3f} s）→ 减小 lead 或改 start')
            self.start = Q(0)
        self.gain = m.get('gain')  # None = automatic, mix lands near -12 LUFS
        self.tail = m.get('tail', .5)
        if not (self.gain is None or (num(self.gain) and 0 < self.gain <= 4)):
            self.err('music.gain：要在 0–4 之间 → 或删掉用自动增益')
            self.gain = None
        if not num(self.tail) or not 0 <= self.tail <= 10:
            self.err('music.tail：要在 0–10 秒之间')
            self.tail = .5

    def _cue_frame(self, c):
        fps = Q(self.fps)
        has = [k for k in ('frame', 'at', 'beat') if k in c]
        if len(has) > 1:
            raise FilmError('：frame/at/beat 只能写一个')
        if not has:
            if self.anchor and self.anchor.get('cue') == c['id']:
                at = Q(str(self.anchor['at']))
            else:
                raise FilmError('：缺少时间 → 写 beat（相对锚点的拍数）、at（原曲秒）或 frame')
        elif has[0] == 'frame':
            if type(c['frame']) is not int:
                raise FilmError('.frame：必须是整数')
            return c['frame']
        elif has[0] == 'at':
            if not num(c['at']):
                raise FilmError('.at：必须是原曲秒数')
            at = Q(str(c['at']))
        else:
            if not self.anchor or not self.bpm:
                raise FilmError('.beat：需要 music.anchor 和 bpm（预设或 music.bpm）')
            if not num(c['beat']):
                raise FilmError('.beat：必须是数字')
            at = Q(str(self.anchor['at'])) + Q(str(c['beat'])) * 60 / Q(str(self.bpm))
        return math.floor((at - self.start) * fps + Q(1, 2))

    def _cue_one(self, i, c):
        if not isinstance(c, dict) or not isinstance(c.get('id'), str) or not re.fullmatch(r'[A-Za-z_]\w*', c['id']):
            raise FilmError(f'cues[{i}]：需要 id（字母、数字、下划线，不以数字开头）')
        cid = c['id']
        if cid in self.cue_frames or cid in self.bad_cues:
            raise FilmError(f'cue {cid}：id 重复 → 改名')
        bad = set(c) - CUE_KEYS
        if bad:
            self.err(f'cue {cid}：未知字段 {sorted(bad)} → 可用 {sorted(CUE_KEYS)}')
        try:
            f = self._cue_frame(c)
        except FilmError as e:
            self.bad_cues.add(cid)
            raise FilmError(f'cue {cid}{e}')
        if f < 0:
            self.bad_cues.add(cid)
            raise FilmError(f'cue {cid}：在音乐起点之前（第 {f} 帧）→ 加大 music.lead 或改这个 cue')
        self.cue_frames[cid] = f
        self.cues.append(dict(c, frame_=f))

    # ------------------------------------------------------------ music-driven timeline (cue.pos + role)
    def music_path(self):
        m = self.music.get('file')
        if m:
            for base in (self.ep, Path.cwd()):
                p = (base / m) if not Path(m).is_absolute() else Path(m)
                if p.is_file():
                    return p.resolve()
            raise FilmError(f'music.file：找不到 {m}')
        rem = self.ep / '.cache' / 'music.txt'
        if rem.is_file():
            p = Path(rem.read_text(encoding='utf8').strip())
            if p.is_file():
                return p
        raise FilmError('cue 用 pos 排拍需要音乐 → bs.py build <工程> --music <音频>（之后会记住）')

    def cue_fx(self, c):
        """sound kit layers + explicit fx, offsets scaled to this fps (kits are written for 60 fps)."""
        out = []
        kit_name = c.get('sound')
        if kit_name is not None:
            if kit_name not in SOUND_KITS:
                raise FilmError(f".sound：没有 {kit_name!r} → 可用 {' '.join(SOUND_KITS)}；或直接写 fx")
            for e in SOUND_KITS[kit_name]:
                e = list(e)
                e[1] = round(e[1] * self.fps / 60)
                out.append(e)
        return out + list(c.get('fx') or [])

    def _sync_spec(self, i, c):
        if not isinstance(c, dict) or not isinstance(c.get('id'), str) or not re.fullmatch(r'[A-Za-z_]\w*', c['id']):
            raise FilmError(f'cues[{i}]：需要 id（字母、数字、下划线，不以数字开头）')
        cid = c['id']
        bad = set(c) - CUE_KEYS
        if bad:
            self.err(f'cue {cid}：未知字段 {sorted(bad)} → 可用 {sorted(CUE_KEYS)}')
        has = [k for k in ('frame', 'at', 'beat', 'pos') if k in c]
        if len(has) != 1:
            raise FilmError(f'cue {cid}：时间写一个 → pos（0–1 进度，自动对音乐）、beat、at（原曲秒）或 frame' if not has else
                            f'cue {cid}：{"/".join(has)} 只能写一个')
        spec = dict(id=cid)
        if 'pos' in c:
            if not (num(c['pos']) and 0 <= c['pos'] < 1):
                raise FilmError(f'cue {cid}.pos：要在 0（片头）到 1（片尾，不含）之间')
            spec['pos'] = c['pos']
        role = c.get('role', 'action')
        if role not in SYNC_ROLES:
            raise FilmError(f'cue {cid}.role：只能是 {" / ".join(SYNC_ROLES)}')
        spec['role'] = role
        for k in ('min', 'window'):
            if k in c:
                if not (num(c[k]) and (c[k] > 0 if k == 'min' else c[k] >= 0)):
                    raise FilmError(f'cue {cid}.{k}：要写秒数（min 是离上一个 cue 至少几秒，window 是允许前后挪动几秒）')
                spec[k] = c[k]
        offs = [e[1] if isinstance(e, list) and len(e) > 1 and type(e[1]) is int else 0 for e in self.cue_fx(c)]
        spec['lead'], spec['lag'] = max([0] + [-o for o in offs]), max([0] + offs)
        return spec

    def _cues_sync(self):
        import sync
        cues = self.d.get('cues')
        if not cues:
            raise FilmError('cues：不能为空')
        m, fps = self.music, self.fps
        if 'frames' in self.d:
            if type(self.d['frames']) is not int or self.d['frames'] <= 2 * fps:
                raise FilmError('frames：必须是大于 2 秒的整数帧')
            N = self.d['frames']
        elif num(m.get('seconds')) and m['seconds'] >= 2:
            N = round(m['seconds'] * fps)
        else:
            raise FilmError('music.seconds：cue 用 pos 时写片长（秒），例如 24')
        specs, broken = [], False
        for i, c in enumerate(cues):
            sp_ = self.guard(self._sync_spec, i, c)
            if sp_ is None:
                broken = True
            elif sp_['id'] in {s['id'] for s in specs}:
                self.err(f"cue {sp_['id']}：id 重复 → 改名")
                broken = True
            else:
                specs.append(sp_)
        if broken:
            raise Skip()
        an_id = self.anchor['cue']
        an_spec = next((s for s in specs if s['id'] == an_id), None)
        if an_spec is None:
            raise FilmError(f'music.anchor.cue：{an_id!r} 不在 cues 里 → 改成已有 cue（高潮那一下）')
        if 'pos' not in an_spec:
            raise FilmError(f'cue {an_id}：高潮 cue 用 pos 写它在片中的大致位置；要指定原曲秒就写 music.anchor.at')
        song = self.music_path()
        start = m.get('start')
        if start is not None and not num(start):
            raise FilmError('music.start：要写原曲秒（锁定选段起点）')
        bpm0 = self.bpm
        by_id = {c['id']: c for c in cues}

        def pinned(seg):
            self.start = Q(str(seg['start']))
            self.anchor = dict(self.anchor, at=seg['anchor'])
            self.bpm = bpm0 or (round(60 / seg['period'], 4) if seg['period'] else None)
            out = {}
            for s in specs:
                if 'pos' not in s:
                    try:
                        out[s['id']] = self._cue_frame(by_id[s['id']])
                    except FilmError as e:
                        raise sync.SyncError(f"cue {s['id']}{e}")
            return out
        code = hashlib.sha1(Path(sync.__file__).read_bytes()).hexdigest()[:12]   # scheduler changes invalidate the memo
        key = hashlib.sha1(json.dumps(dict(rev=sync.REV, code=code, specs=specs, N=N, fps=fps, an=self.anchor, start=start,
                                           bpm=bpm0, song=sync.song_key(song)), sort_keys=True).encode()).hexdigest()[:16]
        memo = self.ep / '.cache' / 'sync-plan.json'
        res = None
        if memo.is_file():
            try:
                old = json.loads(memo.read_text(encoding='utf8'))
                res = old if old.get('key') == key else None
            except (ValueError, OSError):
                res = None
        if res is None:
            try:
                d = sync.analyze(song)
                res = sync.plan(d, specs, N, fps, an_id, an_spec['pos'], self.anchor.get('at'), start, bpm0, pinned)
            except sync.SyncError as e:
                raise FilmError(str(e))
            seg = res['seg']
            res = dict(key=key, song=Path(song).name, seg={k: seg[k] for k in ('start', 'anchor', 'period', 'phase', 'quality', 'local_bpm', 'basis', 'rise')},
                       frames=res['frames'], rows=res['rows'], counts=res['counts'], warnings=res['warnings'],
                       alternatives=[dict(at=round(t, 3), rise=r, counts=c) for _, t, r, c in res['alternatives']])
            memo.parent.mkdir(exist_ok=True)
            memo.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf8')
        pinned(res['seg'])
        self.sync_plan = res
        self.cues, self.cue_frames = [], {}
        for c in cues:
            f = res['frames'][c['id']]
            self.cue_frames[c['id']] = f
            self.cues.append(dict(c, frame_=f))
        self.N = N
        ec = m.get('end_cue') or self.d.get('end')
        self.end = self.t(ec) if ec is not None else N - round(self.tail * fps)
        if not 0 < self.end <= N:
            raise FilmError('music.end_cue：要在片头之后、片尾之前')
        self.cues.sort(key=lambda c: c['frame_'])
        self.anchor_frame = self.cue_frames[an_id]

    def _cues(self):
        if self.sync:
            return self._cues_sync()
        cues = self.d.get('cues') or []
        self.cues, self.cue_frames = [], {}
        if not isinstance(cues, list) or not cues:
            raise FilmError('cues：不能为空 → 至少要有开场 cue {"id": "open", "frame": 0}')
        for i, c in enumerate(cues):
            self.guard(self._cue_one, i, c)
        if self.anchor and self.anchor.get('cue') and self.anchor['cue'] not in set(self.cue_frames) | self.bad_cues:
            self.err(f"music.anchor.cue：{self.anchor['cue']!r} 不在 cues 里 → 改成已有 cue 或加上这个 cue")
        fps = self.fps
        if 'frames' in self.d:
            if type(self.d['frames']) is not int or self.d['frames'] <= 0:
                raise FilmError('frames：必须是正整数')
            self.end = self.d['frames'] - round(self.tail * fps)
        else:
            ec = self.music.get('end_cue') or self.d.get('end')
            if ec is None:
                raise FilmError('music.end_cue：缺少 → 写切黑的 cue，例如 "black"')
            try:
                self.end = self.t(ec)
            except Skip:
                raise
            except FilmError as e:
                raise FilmError(f'music.end_cue：{e}')
        if self.end <= 0:
            raise FilmError('music.end_cue：片长为 0 → end_cue 要在开场之后')
        self.N = self.end + round(self.tail * fps)
        for c in list(self.cues):
            if c['frame_'] >= self.N:
                self.err(f"cue {c['id']}：在第 {c['frame_']} 帧，超出成片 0..{self.N - 1} → 提前它或推后 end_cue")
        self.cues.sort(key=lambda c: c['frame_'])
        self.anchor_frame = self.cue_frames.get((self.anchor or {}).get('cue')) if self.anchor else None

    def t(self, ref):
        if type(ref) is int:
            return ref
        if isinstance(ref, float):
            return int(ref) if ref.is_integer() else ref
        if isinstance(ref, str):
            m = TIME_RE.match(ref)
            if m:
                if m.group(1) in self.bad_cues:
                    raise Skip(m.group(1))
                if m.group(1) not in self.cue_frames:
                    raise FilmError(f"未知 cue {m.group(1)!r} → 用已有 cue（{', '.join(self.cue_frames)}）或在 cues 里加上")
                off = int(m.group(3) or 0) * (-1 if m.group(2) == '-' else 1)
                return self.cue_frames[m.group(1)] + off
        raise FilmError(f'时间要写成帧号、"cue" 或 "cue+12"，得到 {ref!r}')

    def _merge(self, base, over):
        """like: start from the base shot; actors merge by who, props by id (or type); null removes."""
        out = {k: v for k, v in base.items() if k not in ('id', 'from', 'note', 'like')}
        for k, v in over.items():
            if k in ('actors', 'props') and isinstance(v, list):
                items = [dict(x) for x in base.get(k, [])]
                for x in v:
                    if not isinstance(x, dict):
                        items.append(x)
                        continue
                    key = 'who' if k == 'actors' else ('id' if 'id' in x else 'type')
                    hit = next((it for it in items if isinstance(it, dict) and it.get(key) == x.get(key)), None)
                    if hit is None:
                        items.append(dict(x))
                    else:
                        hit.update(x)
                out[k] = items
            elif v is None:
                out.pop(k, None)
            else:
                out[k] = v
        return out

    def _shot_spec(self, i, s, by_id):
        if not isinstance(s, dict):
            raise FilmError(f'shots[{i}]：必须是对象 {{"id": "s{i + 1}", "from": "...", "set": "..."}}')
        s = dict(s)
        s.setdefault('id', f's{i + 1}')
        if s['id'] in by_id:
            raise FilmError(f"镜头 {s['id']}：id 重复 → 改名")
        if 'like' in s:
            if s['like'] not in by_id:
                raise FilmError(f"镜头 {s['id']}.like：{s['like']!r} 不在它前面 → 只能继承前面的镜头")
            s = dict(self._merge(by_id[s['like']], s), id=s['id'], **({'from': s['from']} if 'from' in s else {}),
                     **({'note': s['note']} if 'note' in s else {}))
        s = strip_nulls(s)
        for k in ('actors', 'props'):
            if isinstance(s.get(k), list):
                s[k] = [strip_nulls(x) if isinstance(x, dict) else x for x in s[k]]
        return s

    def _shots(self):
        shots = self.d.get('shots') or []
        self.shots = []
        if not isinstance(shots, list) or not shots:
            raise FilmError('shots：不能为空 → 至少一个镜头 {"id": "s1", "from": "open", "set": "plain"}')
        specs, by_id = [], {}
        for i, s in enumerate(shots):
            s = self.guard(self._shot_spec, i, s, by_id)
            if s:
                by_id[s['id']] = s
                specs.append(s)
        starts = []
        for s in specs:
            if 'from' not in s:
                self.err(f"镜头 {s['id']}.from：缺少 → 写开始的 cue，例如 \"open\"")
                continue
            f0 = self.guard(self.t, s['from'], where=f"镜头 {s['id']}.from：")
            if f0 is not None:
                starts.append((s, f0))
        for i, (s, f0) in enumerate(starts):
            where = f"镜头 {s['id']}"
            f1 = starts[i + 1][1] if i + 1 < len(starts) else self.end
            if i == 0 and f0 != 0:
                self.err(f'{where}.from：第一个镜头要从第 0 帧开始（现在第 {f0} 帧）→ from 写开场 cue')
            if not f0 < f1:
                self.err(f'{where}：长度 ≤ 0（第 {f0}–{f1} 帧）→ 镜头 from 要递增，且早于 end_cue')
                continue
            ok = self._check_shot(s, where)
            sh = Shot(len(self.shots), s, f0, f1)
            self.shots.append(sh)
            if not ok:
                self.bad_shots.add(sh.id)

    def _check_shot(self, s, where):
        n0, quiet = len(self.errors), []
        st = s.get('set')
        sd = self.sets.get(st) if isinstance(st, str) else None
        if sd is None:
            self.err(f"{where}.set：{'缺少' if st is None else repr(st) + ' 不存在'} → 用 {', '.join(self.sets)} 之一")
        else:
            extra = set(s) - SHOT_KEYS - sd.keys
            if extra and '*' not in sd.keys:
                self.err(f'{where}：未知字段 {sorted(extra)} → 通用 {sorted(SHOT_KEYS)}；{st} 专用 {sorted(sd.keys)}')
        ok = s.get('ok', [])
        if not (isinstance(ok, list) and all(k in OK_KINDS for k in ok)):
            self.err(f'{where}.ok：要写列表，可选 {list(OK_KINDS)}，得到 {ok!r}')
        for a in s.get('actors') or []:
            self._check_actor(a, where, st, sd)
        for p in s.get('props') or []:
            self._check_prop(p, where)
        for x in s.get('fx') or []:
            if not isinstance(x, dict) or x.get('type') not in self.fxs:
                t = x.get('type') if isinstance(x, dict) else x
                self.err(f"{where}.fx：效果 {t!r} 不存在 → 用 {', '.join(self.fxs)} 之一")
                continue
            for k in ('at', 'from', 'to'):
                if k in x:
                    try:
                        self.t(x[k])
                    except Skip:
                        quiet.append(k)
                    except FilmError as e:
                        self.err(f"{where}.fx.{x['type']}.{k}：{e}")
        for k, v in s.items():
            if k not in ('actors', 'props', 'fx'):
                self._walk_tracks(v, f'{where}.{k}', quiet)
        for a in s.get('actors') or []:
            if isinstance(a, dict):
                for k, v in a.items():
                    self._walk_tracks(v, f"{where}.{a.get('who')}.{k}", quiet, k)
        for p in s.get('props') or []:
            if isinstance(p, dict):
                for k, v in p.items():
                    if k not in ('items', 'shapes', 'area'):
                        self._walk_tracks(v, f"{where}.{p.get('id', p.get('type'))}.{k}", quiet)
        return len(self.errors) == n0 and not quiet

    def _check_actor(self, a, where, st, sd):
        who = a.get('who') if isinstance(a, dict) else a
        if not isinstance(a, dict) or who not in self.cast:
            self.err(f"{where}.actors：人物 {who!r} 不在 cast 里 → 用 {list(self.cast)} 之一，或先加进 cast")
            return
        w = f'{where}.{who}'
        bad = set(a) - ACTOR_KEYS
        if bad:
            self.err(f'{w}：未知字段 {sorted(bad)} → 可用 {sorted(ACTOR_KEYS)}')
        if a.get('pose', 'seated') not in ('seated', 'standing', 'bust'):
            self.err(f'{w}.pose：只能是 seated/standing/bust（整个镜头不变；换姿势就切镜）')
        for field in ('eyes', 'glasses_slip', 'slump'):
            if field not in a:
                continue
            v = a[field]
            values = [item[1] for item in v] if is_track(v) else [v]
            if field == 'eyes':
                if any(z not in ('open', 'closed') for z in values):
                    self.err(w + '.eyes：用 open 或 closed（支持关键帧）')
            elif any(not num(z) or not 0 <= z <= 1 for z in values):
                self.err(w + '.' + field + '：用 0–1 的数值或关键帧')
            if field == 'glasses_slip' and self.cast[who].style != 'profile':
                self.err(w + '.glasses_slip：仅支持 profile 造型')
        if 'react' in a and (not num(a['react']) or not 0<=a['react']<=3):
            self.err(w+'：react 为 0–3')
        if 'at' not in a:
            ex = next(iter(sd.anchors), 'seat') if sd else 'seat'
            self.err(f'{w}.at：缺少 → 例如 "{st}.{ex}" 或 [x,y]')
        elif not (is_place(a['at']) or place_track(a['at'])):
            self.err(f"{w}.at：{place_error(a['at'])}")
        if 'gaze' in a and not (is_place(a['gaze']) or place_track(a['gaze'])):
            self.err(f"{w}.gaze：{place_error(a['gaze'])}")
        if 'hands' in a:
            try:
                hand_specs(a['hands'])
            except FilmError as e:
                self.err(f'{w}.hands：{e}')

    def _check_prop(self, p, where):
        t = p.get('type') if isinstance(p, dict) else p
        if not isinstance(p, dict) or t not in self.props:
            self.err(f"{where}.props：道具 {t!r} 不存在 → 用 {', '.join(self.props)} 之一，或在 custom.py 里加")
            return
        w = f"{where}.{p.get('id', t)}"
        pd = self.props[t]
        if 'toss' in p:
            if 'at' not in p or any(n in p for n in ('held_by','drop','kick')):
                self.err(w+'：toss 需要 at 作为落点，不可与 held_by/drop/kick 同用')
            if t not in ('book','paper','cup','pen','pencilcup','box'):
                self.err(w+'：该道具不支持 toss')
        if 'kick' in p and (not num(p['kick']) or not 0<=p['kick']<=300):
            self.err(w+'：kick 为 0–300')
        pd = self.props[t]
        bad = set(p) - kit.PROP_COMMON - pd.keys
        if bad and '*' not in pd.keys:
            self.err(f'{w}：未知字段 {sorted(bad)} → {t} 可用 {sorted(kit.PROP_COMMON | pd.keys)}')
        if p.get('layer', 'front') not in ('back', 'front', 'over'):
            self.err(f'{w}.layer：只能是 back/front/over')
        for k in ('at', 'hang', 'grip'):
            if k in p and not (is_place(p[k]) or place_track(p[k])):
                self.err(f'{w}.{k}：{place_error(p[k])}')

    def _walk_tracks(self, v, where, quiet, key=None):
        """Key times must exist and run early → late. hands are split per hand first (see hand_specs)."""
        if key == 'hands':
            try:
                specs = hand_specs(v)
            except FilmError:
                return  # reported by _check_actor
            for h in specs:
                self._walk_tracks(h, where, quiet)
            return
        if is_track(v):
            last = None
            for k in (e[0] for e in v):
                try:
                    f = self.t(k)
                except Skip:
                    quiet.append(where)
                    return
                except FilmError as e:
                    self.err(f'{where}：{e}')
                    return
                if last is not None and f < last:
                    self.err(f'{where}：关键帧要从早到晚，{k!r}（第 {f} 帧）排在第 {last} 帧之后 → 调换顺序或改时间')
                    return
                last = f
            for e in v:
                self._walk_tracks(e[1], where, quiet)
        elif isinstance(v, dict):
            for k, x in v.items():
                if k not in ('items', 'shapes', 'area'):
                    self._walk_tracks(x, where, quiet)
        elif isinstance(v, list):
            for x in v:
                self._walk_tracks(x, where, quiet)

    def _caption_one(self, i, c, prev):
        if not isinstance(c, dict):
            raise FilmError(f'字幕 {i}：必须是对象 {{"from", "to", "text", ...}}')
        c = strip_nulls(c)
        text = str(c.get('text', ''))
        w = f'字幕 {i}「{text[:12]}」'
        bad = set(c) - CAP_KEYS
        if bad:
            raise FilmError(f'{w}：未知字段 {sorted(bad)} → 可用 {sorted(CAP_KEYS)}')
        if 'from' not in c or 'to' not in c or not text:
            raise FilmError(f'{w}：需要 from、to、text')
        try:
            a, b = self.t(c['from']), self.t(c['to'])
            hit = self.t(c['hit']) if 'hit' in c else a
        except Skip:
            raise
        except FilmError as e:
            raise FilmError(f'{w}：{e}')
        key = str(c.get('key', ''))
        reveal = bool(c.get('reveal'))
        errs = []
        if not prev <= a < b <= self.N:
            errs.append(f'时间无效或与上一句重叠：第 {a}–{b} 帧（上一句到 {prev}，片长 {self.N}）→ 改 from/to')
        if any(ch in text for ch in '{}\\\r\n'):
            errs.append('不能含花括号、反斜杠或换行')
        if key and key not in text:
            errs.append(f'key「{key}」不在 text 里 → key 要逐字取自 text')
        if reveal and not key:
            errs.append('reveal 需要 key（hit 时亮出的词）')
        # reveal with hit == from (or no hit): no prefix phase, the whole line appears with the key coloured
        if not errs and not a <= hit < b:
            errs.append(f'hit（第 {hit} 帧）要在 from..to 之间（第 {a}–{b} 帧）→ 改 hit')
        if c.get('color', 'gold') not in ('gold', 'red', 'blue', 'green'):
            errs.append('color 只能是 gold/red/blue/green')
        x, y = c.get('pos', [.5, .86])
        sc = c.get('scale', 1)
        width = sum(.58 if ord(ch) < 128 else 1 for ch in text)
        if width * .078 * 540 / 960 * sc > 2 * min(x - .045, .955 - x) or not (.08 <= y <= .92 and .1 <= x <= .9):
            errs.append('超出画面 → 拆成两句或把 scale 调小')
        if errs:
            raise FilmError(f'{w}：' + '；'.join(errs))
        if width * self.fps / (b - a) > 8.5:
            self.caption_warn.append(f'{w} 只有 {(b - a) / self.fps:.1f} s，可能读不完 → 延后 to 或缩短句子')
        out = dict(start=a, end=b, hit=hit, text=text, key=key, reveal=reveal, color=c.get('color', 'gold'),
                   role=c.get('role', ''))
        if 'pos' in c:
            out['pos'] = c['pos']
        if 'scale' in c:
            out['scale'] = sc
        self.captions.append(out)
        return b

    def _captions(self):
        self.captions, self.caption_warn = [], []
        prev = 0
        for i, c in enumerate(self.d.get('captions') or [], 1):
            b = self.guard(self._caption_one, i, c, prev)
            if b is not None:
                prev = b

    def _event_one(self, c, i, e):
        where = f"cue {c['id']}.fx[{i}]"
        if not isinstance(e, list) or not e or e[0] not in SOUNDS:
            raise FilmError(f'{where}：要写成 [音色, 偏移帧, dB, {{pan,pitch,level}}]，音色 {", ".join(SOUNDS)}')
        opts = e[-1] if isinstance(e[-1], dict) else {}
        body = e[:-1] if isinstance(e[-1], dict) else e
        off = body[1] if len(body) > 1 else 0
        db = body[2] if len(body) > 2 else SOUND_DB.get(e[0], 5)
        if type(off) is not int or not num(db) or len(body) > 3 or set(opts) - {'pan', 'pitch', 'level'}:
            raise FilmError(f'{where}：格式错误 {e} → [音色, 偏移帧(整数), dB, {{pan,pitch,level}}]')
        pan, pitch = opts.get('pan', 0), opts.get('pitch', 1)
        if not (num(pan) and -1 <= pan <= 1 and num(pitch) and 0 < pitch <= 10):
            raise FilmError(f'{where}：pan 要在 -1..1，pitch 在 0..10')
        if 'level' in opts and not (num(opts['level']) and 0 <= opts['level'] <= 10):
            raise FilmError(f'{where}：level 要在 0..10')
        f = c['frame_'] + off
        if not 0 <= f < self.N:
            raise FilmError(f'{where}：落在第 {f} 帧，超出成片 0..{self.N - 1} → 改偏移帧')
        self.events.append(dict(frame=f, sound=e[0], db=db, pan=pan, pitch=pitch, level=opts.get('level'), cue=c['id']))

    def _events(self):
        self.events = []
        for c in self.cues:
            try:
                fx = self.cue_fx(c)
            except FilmError as e:
                self.err(f"cue {c['id']}{e}")
                continue
            for i, e in enumerate(fx):
                self.guard(self._event_one, c, i, e)
        if self.motion: self.events.extend(self.motion.events)
        # FX-owned sound schedules (e.g. dossier_cards four-stage foley)
        for sh in self.shots:
            for spec in (sh.spec.get('fx') or []):
                if not isinstance(spec, dict):
                    continue
                wrap = self.fxs.get(spec.get('type'), (None, None))[0]
                gen = getattr(wrap, 'sfx_events', None)
                if gen is None:
                    continue
                try:
                    extra = gen(self, sh, spec) or []
                except Exception as exc:  # noqa: BLE001
                    self.err(f"镜头 {sh.id}.fx.{spec.get('type')} 拟音失败：{type(exc).__name__}: {exc}")
                    continue
                for e in extra:
                    if not isinstance(e, dict) or not isinstance(e.get('frame'), int) or 'sound' not in e:
                        continue
                    if not 0 <= e['frame'] < self.N:
                        continue
                    ev = dict(frame=e['frame'], sound=e['sound'], db=e.get('db', 5), pan=e.get('pan', 0),
                              pitch=e.get('pitch', 1), level=e.get('level'), cue=e.get('cue', sh.id))
                    self.events.append(ev)
        self.events.sort(key=lambda x: x['frame'])

    def _code_hash(self):
        h = hashlib.sha1()
        for p in (ENGINE / 'kit.py', ENGINE / 'reaction.py', ENGINE / 'midnight.py', ENGINE / 'film.py', SKILL / 'scripts' / 'rig.py', self.custom):
            if p.is_file():
                h.update(p.read_bytes())
        for folder, patterns in ((REPO_ROOT / 'shared', ('*.py', '*.json')), (REPO_ROOT / 'assets', ('*',))):
            if not folder.is_dir():
                continue
            for pattern in patterns:
                for p in sorted(folder.rglob(pattern)):
                    if not p.is_file():
                        continue
                    h.update(str(p.relative_to(REPO_ROOT)).encode('utf8'))
                    h.update(p.read_bytes())
        return h.hexdigest()[:12]

    # ------------------------------------------------------------ queries
    def shot_hash(self, i, width):
        sh = self.shots[i]
        spec = {k: v for k, v in sh.spec.items() if k != 'ok'}  # accepting a warning does not re-render
        txt = json.dumps(spec, sort_keys=True, ensure_ascii=False)
        used = sorted(c for c in set(re.findall(r'[A-Za-z_]\w*', txt)) if c in self.cue_frames)
        dynamic = self.motion or self.custom.is_file()
        if self.custom.is_file(): used = sorted(self.cue_frames)
        extra = None
        if dynamic:
            extra = [self.bpm,self.d.get('motion'),self.cue_frames if self.custom.is_file() else None]
            if self.motion:
                extra += [[(t,k) for t,k in self.motion.hits if sh.f0 - 2*self.fps <= t < sh.f1],
                          {k:v for k,v in self.motion.cycles.items() if k in txt}]
        payload = json.dumps(dict(extra=extra,spec=spec, f0=sh.f0, f1=sh.f1, cues={c: self.cue_frames[c] for c in used},
                                  cast=self.d.get('cast'), code=self.code_hash, width=width, fps=self.fps),
                             sort_keys=True, ensure_ascii=False)
        return hashlib.sha1(payload.encode('utf8')).hexdigest()[:16]

    def shot_at(self, f):
        for s in self.shots:
            if s.f0 <= f < s.f1:
                return s
        return None

    def source_s(self, f):
        return float(self.start + Q(f) / self.fps)

    def cue_at(self, f):
        return [c['id'] for c in self.cues if c['frame_'] == f]


# ---------------------------------------------------------------- per-shot renderer (also the ctx of kit/custom code)
class Scene:
    def __init__(self, film, shot, width):
        self.film, self.shot, self.spec = film, shot, shot.spec
        self.cam = Cam(width)
        self.fps, self.k60 = film.fps, 60 / film.fps
        self.f0, self.f1 = shot.f0, shot.f1
        self.set = film.sets[self.spec['set']]
        self.actors = {a['who']: a for a in self.spec.get('actors', [])}
        self.looks = {}
        for who, a in self.actors.items():
            look = film.cast[who]
            over = {k: a[k] for k in ('rim', 'facing') if k in a and not is_track(a[k])}
            self.looks[who] = replace(look, **over) if over else look
        self.prop_list = list(self.spec.get('props', []))
        self.names = {}
        counts = {}
        for i, p in enumerate(self.prop_list):
            counts[p['type']] = counts.get(p['type'], 0) + 1
            if 'id' in p:
                self.names[p['id']] = i
        for i, p in enumerate(self.prop_list):
            if p['type'] not in self.names:
                self.names[p['type']] = i if counts[p['type']] == 1 else None
        self.fx = [(film.fxs[x['type']][0], film.fxs[x['type']][1] if 'phase' not in x else x['phase'], x)
                   for x in self.spec.get('fx', [])]
        self._tracks = {}
        self.hide, self.hide_who, self.hide_arms = set(), set(), set()  # left out by check.py's with/without diffs
        self._im = None
        self._painter = None
        self.f = shot.f0

    # image + painter ---------------------------------------------
    @property
    def im(self):
        return self._im

    @im.setter
    def im(self, v):
        self._im, self._painter = v, None

    @property
    def p(self):
        if self._painter is None:
            self._painter = Painter(ImageDraw.Draw(self._im), self.cam)
        return self._painter

    # time + values -----------------------------------------------
    def t(self, ref):
        return self.film.t(ref)

    def fr(self, n):
        return n / self.k60

    def track(self, spec):
        if not is_track(spec):
            return [(self.f0, spec)]
        hit = self._tracks.get(id(spec))
        if hit is None or hit[0] is not spec:
            hit = (spec, [(self.t(e[0]), e[1]) for e in spec], [EASES[e[2]] if len(e) == 3 else None for e in spec])
            self._tracks[id(spec)] = hit
        return hit[1]

    def eases(self, spec):
        self.track(spec)
        return self._tracks[id(spec)][2]

    def conv(self, v):
        if num(v):
            return float(v)
        if isinstance(v, str):
            return self.pt(v)
        if isinstance(v, (list, tuple)) and v and all(num(x) for x in v):
            return tuple(float(x) for x in v)
        raise FilmError(f'需要数字、坐标或锚点，得到 {v!r}')

    def val(self, spec, default=None, conv=None, wobble=0, at=None):
        if spec is None:
            return default
        cv = conv or self.conv
        if not is_track(spec):
            return cv(spec)
        ks = self.track(spec)
        f = self.f if at is None else at
        if f <= ks[0][0]:
            v = cv(ks[0][1])
        elif f >= ks[-1][0]:
            v = cv(ks[-1][1])
        else:
            for (a, x), (b, y), e in zip(ks, ks[1:], self.eases(spec)):
                if a <= f < b:
                    u = (f - a) / (b - a)
                    v = lerp(cv(x), cv(y), e(u) if e else ease(u))
                    break
        if wobble:
            for (_, x), (b, y) in zip(ks, ks[1:]):
                g = (f - b) * self.k60
                if 0 <= g < 30 and x != y:
                    v += wobble * math.exp(-g / 3) * math.sin(g * 1.7)
        return v

    def step(self, spec, default=None, conv=None, at=None):
        if spec is None:
            return default
        if is_track(spec):
            ks = self.track(spec)
            f = self.f if at is None else at
            v = ks[0][1]
            for k, x in ks:
                if k <= f:
                    v = x
        else:
            v = spec
        return conv(v) if conv else v

    def on(self, spec, default=False):
        if spec is None:
            return default
        if isinstance(spec, bool):
            return spec
        if isinstance(spec, (int, str)):
            return self.f >= self.t(spec)
        if isinstance(spec, list) and spec:
            if is_track(spec) and all(isinstance(e[1], bool) for e in spec):
                return bool(self.step(spec))
            if isinstance(spec[0], list):
                return any(self.t(a) <= self.f < self.t(b) for a, b in spec)
            if len(spec) == 2:
                return self.t(spec[0]) <= self.f < self.t(spec[1])
        raise FilmError(f'开关要写成 true/false、"cue"（从此开始）、["a","b"]（区间）或 [["a",true],["b",false]]，得到 {spec!r}')

    # anchors -----------------------------------------------------
    def pos(self, v):
        """A place that may move: anchor / [x,y] or a keyframe track of them (interpolated)."""
        if is_place(v):
            return self.pt(v)
        if place_track(v):
            return self.val(v)
        raise FilmError(place_error(v))

    def place_step(self, v):
        """A place that jumps (gaze): anchor / [x,y] or a track of them, no interpolation."""
        if v is None:
            return None
        if is_place(v):
            return self.pt(v)
        if place_track(v):
            return self.pt(self.step(v))
        raise FilmError(place_error(v))

    def pt(self, v):
        if isinstance(v, (list, tuple)) and len(v) == 2 and all(num(x) for x in v):
            return (float(v[0]), float(v[1]))
        if not isinstance(v, str):
            raise FilmError(f'需要坐标 [x,y] 或锚点名，得到 {v!r}')
        m = ANCHOR_RE.match(v)
        if not m:
            raise FilmError(f'锚点格式不对：{v!r}（例："office.seat"、"A.head"、"laptop.lid+[10,0]"）')
        name, sub, typ, dx, dy = m.groups()
        key = (name, sub)
        if key not in self._memo:
            self._memo[key] = self._anchor(name, sub, v)
        x, y = self._memo[key]
        if typ:   # ~type / ~write, optional speed: ~write2 is twice as fast
            k = float(typ.lstrip('~typewri') or 1)
            g = self.f * self.k60 * k
            if typ.startswith('~write'):
                x, y = x + 14 * math.sin(g * .23) + 6 * math.sin(g * 1.9), y - 5 * abs(math.sin(g * 1.3))
            else:
                x, y = x + 7 * math.sin(g * .9), y - 5 * abs(math.sin(g * 1.7))
        if dx is not None:
            x, y = x + float(dx), y + float(dy)
        return (x, y)

    def _anchor(self, name, sub, raw):
        if self.film.motion and name in self.film.motion.cycles:
            return self.film.motion.point(name,self.f)
        if name == self.set.name:
            if sub is None or sub not in self.set.anchors:
                raise FilmError(f"锚点 {raw!r}：{name} 的锚点有 {', '.join(self.set.anchors)}")
            return self.set.anchors[sub]
        if name in self.actors:
            sub = sub or 'head'
            if sub in ('hand', 'hand2'):
                hs = self.hands(name)
                i = 0 if sub == 'hand' else 1
                if len(hs) <= i:
                    raise FilmError(f'锚点 {raw!r}：{name} 没有第 {i + 1} 只手')
                return hs[i]
            g = self.actor(name)
            if sub not in g or not isinstance(g[sub], tuple):
                raise FilmError(f'锚点 {raw!r}：人物锚点有 head neck shoulder mouth read chest rest waist hip lap top hand hand2')
            return g[sub]
        if name in self.names:
            i = self.names[name]
            if i is None:
                raise FilmError(f'锚点 {raw!r}：这个镜头有多个 {name}，给道具加 id 再用 id 引用')
            g = self.prop_geo(i)
            sub = sub or 'default'
            if sub not in g or not isinstance(g[sub], tuple):
                raise FilmError(f"锚点 {raw!r}：{name} 的锚点有 {', '.join(k for k, x in g.items() if isinstance(x, tuple) and len(x) == 2)}")
            return g[sub]
        if name in self.film.cast:
            raise FilmError(f'锚点 {raw!r}：人物 {name} 不在镜头 {self.shot.id} 里')
        raise FilmError(f"未知锚点 {raw!r}（本镜：{self.set.name}.*、{', '.join(list(self.actors) + [n for n in self.names if self.names[n] is not None])}）")

    def _guard(self, key, fn):
        if key in self._memo:
            return self._memo[key]
        if key in self._busy:
            raise FilmError(f'锚点循环引用（{key[0]} {key[1]}）：把其中一个关键帧改成坐标 [x,y]')
        self._busy.add(key)
        try:
            self._memo[key] = fn()
        finally:
            self._busy.discard(key)
        return self._memo[key]

    def actor(self, who):
        if who not in self.actors:
            raise FilmError(f'人物 {who} 不在镜头 {self.shot.id} 里')
        a = self.actors[who]
        look = self.looks[who]
        if is_track(a.get('facing')):  # facing may switch inside a shot: [[t, 1], [t2, -1]]
            look = replace(look, facing=self.step(a['facing'], look.facing))
        return self._guard(('actor', who), lambda: labeled(who, lambda: kit.actor_geo(
            self, a, look, labeled(f'{who}.at', lambda: self.pos(a['at'])))))

    def gaze(self, who):
        return labeled(f'{who}.gaze', lambda: self.place_step(self.actors[who].get('gaze')))

    def hands(self, who):
        a = self.actors[who]

        def solve():
            try:
                return [self.pos(h) for h in hand_specs(a.get('hands', f'{who}.rest'))]
            except (Skip, Placed):
                raise
            except FilmError as e:
                raise Placed(f'{who}.hands：{e}')
        return self._guard(('hands', who), solve)

    def hand(self, who):
        hs = self.hands(who)
        if not hs:
            raise FilmError(f'人物 {who} 没有手（hands 为空）')
        return hs[0]

    def prop_geo(self, i):
        s = self.prop_list[i]
        pd = self.film.props[s['type']]
        return self._guard(('prop', i), lambda: pd.geo(self, s))

    # frame -------------------------------------------------------
    def view(self, cx, cy, z):
        z = max(1.0, z)
        hw, hh = 960 / z, 540 / z
        self.cam.set(min(max(cx, hw), 1920 - hw), min(max(cy, hh), 1080 - hh), z)

    def frame(self, f):
        self.f, self._memo, self._busy = f, {}, set()
        try:
            return self._frame(f)
        except FilmError:
            raise
        except kit.KitError as e:
            raise FilmError(str(e))
        except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError) as e:
            raise FilmError(f'{type(e).__name__}: {e}')

    def _frame(self, f):
        cam, spec, sd = self.cam, self.spec, self.set
        cx, cy, z = self.val(spec.get('cam'), sd.cam)
        for fn, ph, s in self.fx:
            if ph == 'cam':
                d = fn(self, s) or (0, 0)
                cx, cy = cx + d[0], cy + d[1]
        if self.film.motion:
            amount=self.film.motion.lens*reaction.response(self,'lens')
            cy+=9*amount
            z*=1+.023*amount
        self.view(cx, cy, z)
        variant = self.step(spec.get('variant'), sd.variants[0])
        if variant not in sd.variants and '*' not in sd.keys:
            raise FilmError(f"{sd.name} 没有 variant {variant!r}（可用：{', '.join(sd.variants)}）")
        bg = sd.bg(self, variant, spec)
        rect = (cam.cx - 960 / cam.zoom, cam.cy - 540 / cam.zoom, cam.cx + 960 / cam.zoom, cam.cy + 540 / cam.zoom)
        self.im = bg.transform((cam.W, cam.H), Image.Transform.EXTENT, rect, resample=Image.Resampling.BILINEAR)
        if sd.back:
            sd.back(self, spec, variant)
        floor = sd.anchors.get('floor', (0, sd.floor))[1]
        seen = [(who, a) for who, a in self.actors.items() if self.on(a.get('visible'), True)]
        live = [(who, a) for who, a in seen if who not in self.hide_who]
        props = [(i, p) for i, p in enumerate(self.prop_list) if self.on(p.get('visible'), True) and i not in self.hide]
        back_arms = {who for who, a in seen if self.step(a.get('arms'), 'front') == 'back'}

        def layer_of(p):
            """Held front props follow the holder: right after its body when arms are "back", else just under the arms."""
            # a held pen without its own layer goes over the hand: under it, the forearm covers the nib
            pen = p['type'] == 'pen' and 'layer' not in p and self.step(p.get('held_by'), None)
            lay = 'over' if pen else p.get('layer', self.film.props[p['type']].layer)
            who = self.step(p.get('held_by'), None) if lay == 'front' else None
            return lay if not who else (('with', who) if who in back_arms else 'held')

        def draw_props(layer):
            for i, p in props:
                if labeled(p.get('id', p['type']), lambda: layer_of(p)) == layer:
                    labeled(p.get('id', p['type']), lambda: self.film.props[p['type']].draw(self, p, self.prop_geo(i)))

        def body(who, a):
            labeled(who, lambda: kit.draw_actor(self, a, self.actor(who), 'body', floor))
            draw_props(('with', who))

        # order: back props < bodies (+ their held props if arms "back") < set occluder < front props
        #        < front:true bodies < held props < arms < over props
        draw_props('back')
        for who, a in live:
            if not a.get('front'):
                body(who, a)
        if sd.occlude:
            sd.occlude(self, spec, variant)
        draw_props('front')
        for who, a in live:
            if a.get('front'):
                body(who, a)
        draw_props('held')
        for who, a in live:
            if who not in self.hide_arms:
                labeled(who, lambda: kit.draw_actor(self, a, self.actor(who), 'arms', floor))
        draw_props('over')
        for fn, ph, s in self.fx:
            if ph == 'fx':
                fn(self, s)
        if sd.glow:
            sd.glow(self, spec, variant)
        for i, p in props:
            pd = self.film.props[p['type']]
            if pd.glow:
                labeled(p.get('id', p['type']), lambda: pd.glow(self, p, self.prop_geo(i)))
        for fn, ph, s in self.fx:
            if ph == 'glow':
                fn(self, s)
        for fn, ph, s in self.fx:
            if ph == 'post':
                fn(self, s)
        st = self.step(spec.get('stamp'), None)
        if st and ('stamp_until' not in spec or f < self.t(spec['stamp_until'])):
            kit.stamp(self, str(st))
        for fn, ph, s in self.fx:
            if ph == 'top':
                fn(self, s)
        return self.im


def black(width):
    return Image.new('RGB', (width, round(width * 9 / 16)), '#000000')


class Renderer:
    """Frame access across shots, scenes created lazily."""
    def __init__(self, film, width):
        self.film, self.width, self.scenes = film, width, {}

    def frame(self, f):
        film = self.film
        if f >= film.end:
            return black(self.width)
        sh = film.shot_at(f)
        if sh.i not in self.scenes:
            self.scenes[sh.i] = Scene(film, sh, self.width)
        try:
            return self.scenes[sh.i].frame(f)
        except Skip:
            raise
        except FilmError as e:
            raise FilmError(f'镜头 {sh.id} 第 {f} 帧：{e}')

    def validate(self, errors):
        """Render sample frames of every statically clean shot at 320 px (start, middle, end and its keyframe
        times, ≤ 12 per shot) to catch anchor/value errors; at most one error per shot goes into `errors`."""
        film = self.film
        r = Renderer(film, 320)
        for sh in film.shots:
            if sh.id in film.bad_shots:
                continue
            keys = set()
            collect_times(film, sh.spec, keys)
            fs = sorted({sh.f0, (sh.f0 + sh.f1) // 2, sh.f1 - 1} | {f for f in keys if sh.f0 <= f < sh.f1})
            if len(fs) > 12:
                fs = sorted({fs[round(k * (len(fs) - 1) / 11)] for k in range(12)})
            for f in fs:
                try:
                    r.frame(f)
                except Skip:
                    break
                except FilmError as e:
                    errors.append(str(e))
                    break


def collect_times(film, v, out):
    if is_track(v):
        for k, x, *_ in v:
            try:
                f = film.t(k)
                out.update({math.floor(f), math.ceil(f)})
            except FilmError:
                pass
            collect_times(film, x, out)
    elif isinstance(v, dict):
        for x in v.values():
            collect_times(film, x, out)
    elif isinstance(v, list):
        for x in v:
            collect_times(film, x, out)


def load(ep, render_check=True, subtitles=True):
    """Film + render-time checks, every problem reported in one FilmError."""
    film = Film(ep, defer=True)
    if render_check:
        Renderer(film, 320).validate(film.errors)
    film.raise_errors()
    if film.d.get('caption_mode') == 'off':
        film.captions.clear()
    elif subtitles and render_check:
        import storytext
        try:
            storytext.prepare(film)
        except ValueError as exc:
            raise FilmError(str(exc)) from exc
    return film
