"""Beat Story 3.0: the one entry point.

  bs.py doctor | ref [topics ...] | onsets <audio> <begin> <end>
  bs.py music <audio>                               music summary (cached analysis); `new --music` does this too
  bs.py new <episode_dir> --music <audio> [--recipe build-drop|short|wait-reveal|repeat | --template blank|umbrella|homework|window
            | --from <other_episode>] [--force]
  bs.py check <episode_dir>                         validate film.json, list every problem, no rendering
  bs.py beats <episode_dir> [cue ...]               musical events around cues (for "move it to the next hit")
  bs.py still <episode_dir> [frames or cue refs...] [--shots]
  bs.py build <episode_dir> [--music <audio>] [--name vNN] [--width 960] [--no-sub]
"""
import argparse
import csv
import json
import os
import re
import shutil
import subprocess as sp
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
ENGINE = Path(__file__).resolve().parent
SKILL = ENGINE.parent
REPO_ROOT = SKILL.parents[2]
for _p in (SKILL / 'scripts', ENGINE, REPO_ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import quick  # noqa: E402

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError):
        pass

# These two commands work even before third-party packages are installed.
if __name__ == '__main__' and sys.argv[1:] == ['doctor']:
    raise SystemExit(quick.doctor())
if __name__ == '__main__' and sys.argv[1:2] == ['ref'] and not set(sys.argv[2:]) & {'-h', '--help'}:
    try:
        quick.reference(sys.argv[2:] or ['quick'])
    except ValueError as exc:
        sys.exit(str(exc))
    raise SystemExit(0)

try:
    import audio  # noqa: E402
    import kit  # noqa: E402
except ModuleNotFoundError as exc:
    if exc.name not in ('numpy', 'PIL'):
        raise
    sys.exit(f'缺少 {exc.name}，请在项目根目录运行 python install.py 并使用 .venv 中的 Python。')
import check  # noqa: E402
import sync  # noqa: E402
from film import Film, FilmError, Renderer, Scene, black, load  # noqa: E402

CHUNK = 150


class Fail(Exception):
    pass


def run(cmd, what, **kw):
    p = sp.run(cmd, capture_output=True, **kw)
    if p.returncode:
        tail = (p.stderr.decode('utf8', 'replace').strip().splitlines() or [''])[-1]
        raise Fail(f'{what}失败：{tail[:200]}')
    return p


# ---------------------------------------------------------------- render workers
_FILMS = {}


def render_chunk(ep, shot_i, f0, f1, width, out):
    t0 = time.time()
    key = (ep, os.path.getmtime(Path(ep) / 'film.json'))
    film = _FILMS.get(key) or _FILMS.setdefault(key, Film(ep))
    H = round(width * 9 / 16)
    cmd = ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{width}x{H}', '-r', str(film.fps),
           '-i', 'pipe:0', '-frames:v', str(f1 - f0), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '17', '-bf', '0',
           '-g', str(2 * film.fps), '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-f', 'mp4', out + '.part']
    proc = sp.Popen(cmd, stdin=sp.PIPE, stderr=sp.PIPE)
    try:
        if shot_i < 0:
            blk = black(width).tobytes()
            for _ in range(f0, f1):
                proc.stdin.write(blk)
        else:
            sc = Scene(film, film.shots[shot_i], width)
            for f in range(f0, f1):
                try:
                    proc.stdin.write(sc.frame(f).tobytes())
                except FilmError as e:
                    raise FilmError(f'镜头 {film.shots[shot_i].id} 第 {f} 帧：{e}')
    finally:
        proc.stdin.close()
        err = proc.stderr.read().decode('utf8', 'replace')
        rc = proc.wait()
    if rc:
        raise Fail(f'编码失败：{err.strip()[-200:]}')
    os.replace(out + '.part', out)
    return time.time() - t0


def render_picture(film, width, work, jobs_max):
    cache = film.ep / '.cache'
    cache.mkdir(exist_ok=True)
    parts, jobs, new, reused = [], [], 0, 0
    for sh in film.shots:
        h = film.shot_hash(sh.i, width)
        bounds = list(range(sh.f0, sh.f1, CHUNK)) + [sh.f1]
        paths = [cache / f'shot-{h}-{k}.mp4' for k in range(len(bounds) - 1)]
        parts += paths
        if all(p.is_file() for p in paths):
            reused += 1
            continue
        new += 1
        jobs += [(str(film.ep), sh.i, a, b, width, str(p)) for a, b, p in zip(bounds, bounds[1:], paths) if not p.is_file()]
    if film.N > film.end:
        p = cache / f'black-{film.N - film.end}-{width}-{film.fps}.mp4'
        parts.append(p)
        if not p.is_file():
            jobs.append((str(film.ep), -1, film.end, film.N, width, str(p)))
    if jobs:
        n = max(1, min(len(jobs), jobs_max or os.cpu_count() or 2))
        if n == 1:
            for j in jobs:
                render_chunk(*j)
        else:
            with ProcessPoolExecutor(n) as ex:
                for fut in [ex.submit(render_chunk, *j) for j in jobs]:
                    fut.result()
    lst = work / 'parts.txt'
    lst.write_text(''.join(f"file '{p.as_posix()}'\n" for p in parts), encoding='utf8')
    pic = work / 'picture.mp4'
    run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(lst), '-c', 'copy', '-movflags', '+faststart',
         str(pic)], '拼接画面')
    got = check.probe(pic)
    if got['frames'] != film.N:
        raise Fail(f'拼接后帧数 {got["frames"]} ≠ {film.N}：删除 {cache} 后重试')
    return pic, new, reused


# ---------------------------------------------------------------- commands
def presets():
    return [json.loads(p.read_text(encoding='utf8')) for p in sorted((SKILL / 'presets').glob('*.json'))]


def cmd_music(a):
    T = time.time()
    for line in sync.summary(a.audio, presets()):
        print(line)
    print(f'（分析 {time.time() - T:.2f} s）')


def sync_lines(film):
    """Report the scheduled segment, frame rounding and cue evidence."""
    p = getattr(film, 'sync_plan', None)
    if not p:
        return []
    seg, c = p['seg'], p['counts']
    bpm = 60 / seg['period'] if seg.get('period') else None   # a beatless stretch has no period: say so instead of crashing
    grid = ({'stable': f"稳定节拍 {bpm:.1f} BPM", 'borrowed': f"弱节拍（借全曲 {bpm:.1f} BPM 推算）",
             'given': f"指定 {bpm:.1f} BPM"}.get(seg['quality']) if bpm else None) or '无稳定节拍（只用实测起音和剧情时间）'
    names = dict(attack='起音', fall='收住', grid='推算拍', story='剧情时间', start='片头', manual='指定', attack_anchor='高潮',
                 fixed='固定')
    rise = '' if seg.get('rise') is None else '，跳升 %+.1f dB' % seg['rise']
    L = [f"排拍：原曲 {seg['start']:.6f}–{seg['start'] + film.N / film.fps:.6f} s，高潮 {film.anchor['cue']} = 原曲 "
         f"{seg['anchor']:.3f} s → 第 {film.anchor_frame} 帧（{'指定' if seg['basis'] == 'manual' else '自动'}{rise}），{grid}",
         quick.timing_line(film, seg),
         'cue 落点：' + '，'.join(f"{names.get(k, k)} {v}" for k, v in sorted(c.items(), key=lambda kv: -kv[1]))
         + ('；备选高潮 ' + ' / '.join(f"{x['at']:.2f}s" for x in p['alternatives']) if p.get('alternatives') else '')]
    return L + [f'提示：{w}' for w in p['warnings'][:2]]


def remember_music(ep, music):
    (ep / '.cache').mkdir(parents=True, exist_ok=True)
    (ep / '.cache' / 'music.txt').write_text(str(music), encoding='utf8')


def compact(d):
    """film.json in the one-item-per-line style the recipes use."""
    c = lambda v: json.dumps(v, ensure_ascii=False)
    out = ['{']
    for i, (k, v) in enumerate(d.items()):
        end = ',' if i < len(d) - 1 else ''
        if k in ('cast', 'cues', 'shots', 'captions') and isinstance(v, (list, dict)) and v:
            items = [f'{c(a)}: {c(b)}' for a, b in v.items()] if isinstance(v, dict) else [c(x) for x in v]
            o, cl = ('{', '}') if isinstance(v, dict) else ('[', ']')
            out += [f'  {c(k)}: {o}'] + [f'    {x}' + (',' if j < len(items) - 1 else '') for j, x in enumerate(items)] + [f'  {cl}{end}']
        else:
            out.append(f'  {c(k)}: {c(v)}{end}')
    return '\n'.join(out + ['}']) + '\n'


def source_song(src):
    """The audio a project (or one of its runs/vNN snapshots) was built with, if known."""
    for p in (src / '.cache' / 'music.txt', src.parent.parent / '.cache' / 'music.txt'):
        if p.is_file():
            q = Path(p.read_text(encoding='utf8').strip())
            if q.is_file():
                return q
    return None


def strip_song(d, src):
    """Swapping songs: drop the old song's seconds, tempo and gain; cues pinned with "at" become pos (from their last frame)."""
    m, out = d.setdefault('music', {}), []
    for k in ('start', 'lead', 'start_beat', 'bpm', 'gain', 'file'):
        if k in m:
            out.append(f'music.{k}={m.pop(k)}')
    if isinstance(m.get('anchor'), dict) and 'at' in m['anchor']:
        out.append(f"music.anchor.at={m['anchor'].pop('at')}")
    frames = {}
    for csvp in [src / 'cues.csv'] + sorted((src / 'runs').glob('v[0-9]*/cues.csv'))[-1:]:
        if csvp.is_file():
            with csvp.open(encoding='utf-8-sig') as fh:
                frames = {r['id']: int(r['frame']) for r in csv.DictReader(fh)}
            break
    N = round(float(m.get('seconds', 0)) * int(d.get('fps', 60)))
    for c in d.get('cues') or []:
        if isinstance(c, dict) and 'at' in c:
            if 'pos' not in c and c.get('id') in frames and N:
                c['pos'] = round(frames[c['id']] / N, 3)
            if 'pos' in c:
                out.append(f"cue {c['id']}.at={c.pop('at')} → pos {c['pos']}")
    return out


def absolute_seconds(d):
    """film.json fields that hold seconds (or the tempo) of one particular song."""
    m = d.get('music') or {}
    out = [f'music.{k}' for k in ('start', 'lead', 'start_beat', 'bpm') if k in m]
    if isinstance(m.get('anchor'), dict) and 'at' in m['anchor']:
        out.append('music.anchor.at')
    out += [f"cue {c.get('id')}.at" for c in d.get('cues') or [] if isinstance(c, dict) and 'at' in c]
    return out


def cmd_new(a):
    if a.recipe:
        src, kind = SKILL / 'recipes' / f'{a.recipe}.json', f'节奏骨架 {a.recipe}'
        if not src.is_file():
            raise Fail(f"没有 recipe {a.recipe}（可用：{', '.join(p.stem for p in (SKILL / 'recipes').glob('*.json'))}）")
    elif a.source:
        src, kind = Path(a.source).resolve() / 'film.json', f'复制自 {Path(a.source).name}'
        if not src.is_file():
            raise Fail(f'找不到 {src}')
    else:
        src, kind = SKILL / 'templates' / a.template / 'film.json', f'模板 {a.template}'
        if not src.is_file():
            raise Fail(f"没有模板 {a.template}（可用：{', '.join(p.name for p in (SKILL / 'templates').iterdir())}）")
    try:
        overrides = quick.configure(src, a)
    except ValueError as exc:
        raise Fail(str(exc)) from exc
    if a.extras and (a.source or (Path(a.episode) / 'custom.py').exists()):
        raise Fail('--extras 仅用于新工程，不覆盖现有 custom.py')
    music, swap = None, False
    ep = Path(a.episode).resolve()
    remember = ep / '.cache' / 'music.txt'
    if a.music:
        music = Path(a.music).resolve()
        if not music.is_file():
            raise Fail(f'找不到音频：{music}')
    elif a.force and remember.is_file():
        music = Path(remember.read_text(encoding='utf8').strip())  # switching recipe keeps the music
        music = music if music.is_file() else None
    old = ep / 'film.json'
    if ep.exists() and any(ep.iterdir()):
        if not a.force:
            raise Fail(f'{ep} 已存在且不为空：换一个目录名；要在原工程换骨架就加 --force（旧 film.json 留作 film.json.bak）')
        if old.is_file():
            shutil.copyfile(old, ep / 'film.json.bak')
    ep.mkdir(parents=True, exist_ok=True)
    if overrides is None:
        shutil.copyfile(src, old)
    else:
        old.write_text(compact(overrides), encoding='utf8')
    if a.extras:
        shutil.copyfile(SKILL/'examples'/'custom.py', ep/'custom.py')
    if a.source:
        home = src.parent.parent.parent if src.parent.parent.name == 'runs' else src.parent
        for extra in ('custom.py',):   # a runs/vNN snapshot has no custom.py of its own: take the project's
            for where in (src.parent, home):
                if (where / extra).is_file():
                    shutil.copyfile(where / extra, ep / extra)
                    break
        d = json.loads(old.read_text(encoding='utf-8-sig'))
        prev = source_song(src.parent)
        if music is None and prev is not None:
            music = prev   # copying a confirmed project for an art pass: same song, so the same window and frames
        swap = music is not None and (prev is None or sync.song_key(prev) != sync.song_key(music))
        is_sync = any(isinstance(c, dict) and 'pos' in c for c in d.get('cues') or [])
        if swap and is_sync:
            gone = strip_song(d, src.parent)
            if gone:
                old.write_text(compact(d), encoding='utf8')
                print(f"换歌：去掉了旧歌专用的 {'、'.join(gone)}（新歌自动选高潮、速度和音量；源工程不动）")
        elif swap and absolute_seconds(d):
            print(f"注意：这条片按拍号/秒数写（{'、'.join(absolute_seconds(d))}），换歌后要把 music.anchor.at 改成新歌高潮的秒数"
                  "（看上面的高潮候选），其余跟着高潮走")
    if music:
        remember_music(ep, music)
        T = time.time()
        if not a.brief:
            for line in sync.summary(music, presets()):
                print(line)
            print(f'（音乐分析 {time.time() - T:.2f} s）')
    try:
        film = Film(ep)
        if a.align:
            frame = film.anchor_frame
            overrides['music']['start'] = round(a.climax - frame / film.fps, 6)
            original = old.read_bytes()
            try:
                old.write_text(compact(overrides), encoding='utf8')
                film = Film(ep)
                if film.anchor_frame != frame:
                    raise FilmError('微调后帧号变化，已恢复初排，请检查边界')
            except Exception:
                old.write_bytes(original)
                raise
            print('已将起点与高潮同时锁定。以后重排请先移除 music.start。')
    except FilmError as e:
        if overrides is not None and music:
            raise Fail(f'已保留 {old}，初排失败，改完后运行 check（勿覆盖工程）：{e}') from e
        print(f'新工程：{old}（{kind}）；film.json 还不能排拍：{str(e).splitlines()[0]}')
    else:
        print(f"新工程：{old}（{kind}：{film.N / film.fps:.1f} s，{len(film.shots)} 镜，{len(film.cues)} 个 cue）"
              + ('；旧稿 film.json.bak' if (ep / 'film.json.bak').is_file() and a.force else ''))
        for line in sync_lines(film):
            print(line)
    if a.source and not swap:
        print('下一步：同一首歌，选段、cue、字幕和拟音原样沿用 → 只改造型、场景、道具（需要时写本工程的 custom.py），'
              'build 后对比新旧 runs 的 cues.csv、motion.csv、fx.csv 确认帧号没变')
    elif a.source:
        print('下一步：人物和故事已复制、cue 已按新歌重排 → 直接 bs.py build <目录>，看 check.jpg 和 timing.json；'
              '新歌更短或结构不同再调 music.seconds 或个别 cue 的 pos')
    else:
        if a.extras:
            print('已复制 custom.py：reading 场景、fan、page、divider、rays；用 bs.py ref quick 查写法')
        print('下一步：' + ('按故事替换 film.json 的占位内容 → ' if a.recipe else '') +
              'bs.py build <目录>' + ('' if music else ' --music <音频>'))


def cmd_beats(a):
    film = load(a.episode, render_check=False)
    p = getattr(film, 'sync_plan', None)
    if not p:
        raise Fail('这个工程没有用 pos 排拍（cue 是 beat/at/frame）：直接改那个 cue 的 beat 或 at')
    d = sync.analyze(film.music_path())
    seg = dict(p['seg'])
    names = a.cues or [film.anchor['cue']]
    for cid in names:
        if cid not in film.cue_frames:
            raise Fail(f'没有 cue {cid}')
        f = film.cue_frames[cid]
        t = seg['start'] + f / film.fps
        row = next(r for r in p['rows'] if r['id'] == cid)
        print(f"cue {cid}：第 {f} 帧 = 原曲 {t:.3f} s（{row['basis']}）。附近：")
        for src_t, fr, what in sync.near(d, seg, film.N, film.fps, t):
            print(f"  {'→' if fr == f else ' '} 原曲 {src_t:7.3f} s  第 {fr:4d} 帧 ({fr - f:+d})  {what}")
    print('改法：普通 cue 写 "at": 原曲秒（钉住这一个，其余不动）；高潮写 music.anchor.at，再写 music.start 锁住选段')


def parse_frames(film, items):
    out = []
    for x in items:
        out.append(int(x) if x.lstrip('-').isdigit() else film.t(x))
    bad = [f for f in out if not 0 <= f < film.N]
    if bad:
        raise Fail(f'帧 {bad} 超出 0..{film.N - 1}')
    return out


def cmd_check(a):
    T = time.time()
    film = load(a.episode)
    print(f'film.json 检查通过（{time.time() - T:.1f} s）：{film.N / film.fps:.2f} s，{len(film.shots)} 镜，'
          f'{len(film.cues)} 个 cue，拟音 {len(film.events)} 个，字幕 {len(film.captions)} 句')
    for line in sync_lines(film):
        print(line)
    for w in film.caption_warn:
        print(f'提示：{w}')


def cmd_still(a):
    film = load(a.episode)
    frames = parse_frames(film, a.frames)
    if a.shots or not frames:
        frames = sorted(set(frames) | {sh.f0 for sh in film.shots})
    r = Renderer(film, 960)
    cells = []
    for f in frames:
        img = check.caption_overlay(r.frame(f).copy(), film, f)
        cells.append((img, check.label(film, f)))
    n = len(cells)
    w = 480 if n <= 4 else (400 if n <= 9 else 320)
    cols = min(n, 2 if n <= 4 else (3 if n <= 9 else 4))
    out = film.ep / 'stills.jpg'
    check.sheet(cells, out, cols=cols, w=w, h=round(w * 9 / 16))
    print(f'{out}（{n} 格：{" ".join(map(str, frames))}）')


def changed_cues(film, ep, name):
    """Frames of cues that are new, edited or moved since the previous run (they go into check.jpg)."""
    runs = sorted(p for p in (ep / 'runs').glob('v[0-9]*') if p.name != name and (p / 'cues.csv').is_file())
    if not runs:
        return []
    try:
        old = {c['id']: c for c in json.loads((runs[-1] / 'film.json').read_text(encoding='utf-8-sig')).get('cues', [])
               if isinstance(c, dict) and 'id' in c}
        with (runs[-1] / 'cues.csv').open(encoding='utf-8-sig') as fh:
            oldf = {r['id']: int(r['frame']) for r in csv.DictReader(fh)}
    except (OSError, ValueError, KeyError):
        return []
    raw = {c['id']: c for c in film.d.get('cues', []) if isinstance(c, dict) and 'id' in c}
    return [c['frame_'] for c in film.cues
            if c['id'] not in old or old[c['id']] != raw.get(c['id']) or oldf.get(c['id']) != c['frame_']]


def next_name(ep):
    runs = ep / 'runs'
    k = 1
    while (runs / f'v{k:02d}').exists():
        k += 1
    return f'v{k:02d}'


def require_ass_filter():
    filters = run(['ffmpeg', '-hide_banner', '-filters'], '检查 FFmpeg 字幕滤镜').stdout
    if not any(line.split()[1:3] == [b'ass', b'V->V'] for line in filters.splitlines()):
        raise Fail('当前 FFmpeg 缺少 ass 字幕滤镜。请安装含 libass 的版本并将其 bin 放在 PATH 最前面。'
                   'macOS 可按 README 安装 ffmpeg-full。只预览无字幕版可用 --no-sub。')


def cmd_build(a):
    T = time.time()
    ep = Path(a.episode).resolve()
    remember = ep / '.cache' / 'music.txt'
    if a.music:
        new_song = Path(a.music).resolve()
        if not new_song.is_file():
            raise Fail(f'找不到音频：{new_song}')
        old_song = remember.read_text(encoding='utf8').strip() if remember.is_file() else None
        if old_song and Path(old_song) != new_song and (ep / 'film.json').is_file():
            locked = absolute_seconds(json.loads((ep / 'film.json').read_text(encoding='utf-8-sig')))
            if locked:
                raise Fail(f"换歌了，但 {'、'.join(locked)} 还是上一首的秒数 → 删掉它们（自动对新歌）或改成新歌的秒数再 build；"
                           '想保留旧工程就先 bs.py new <新目录> --from <本工程> --music <新歌>')
        remember_music(ep, new_song)
    film = load(a.episode, subtitles=not a.no_sub)
    music = a.music or (film.music.get('file')) or (remember.read_text(encoding='utf8').strip() if remember.is_file() else None)
    if not music:
        raise Fail('需要 --music <音频路径>（第一次 build 时给一次，之后会记住）')
    music = str(Path(music).resolve())
    if not Path(music).is_file():
        raise Fail(f'找不到音频：{music}')
    if film.captions and not a.no_sub:
        require_ass_filter()
    name = a.name or next_name(ep)
    run_dir = ep / 'runs' / name
    if run_dir.exists():
        raise Fail(f'{run_dir} 已存在：换一个 --name')
    work = run_dir / '.work'
    work.mkdir(parents=True)
    (ep / '.cache').mkdir(exist_ok=True)
    remember.write_text(music, encoding='utf8')
    shutil.copyfile(film.path, run_dir / 'film.json')
    width = a.width
    with (run_dir / 'cues.csv').open('w', encoding='utf-8-sig', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['frame', 'source_s', 'film_s', 'id', 'action', 'fx'])
        for c in film.cues:
            fx = ' '.join(f"{e['sound']}@{e['frame']}" for e in film.events if e['cue'] == c['id'])
            w.writerow([c['frame_'], round(film.source_s(c['frame_']), 5), round(c['frame_'] / film.fps, 4), c['id'],
                        c.get('action', ''), fx])
    if getattr(film, 'sync_plan', None):
        (run_dir / 'timing.json').write_text(json.dumps(dict(film.sync_plan, song=Path(film.sync_plan['song']).name),  # no local paths in shared files
                                                          ensure_ascii=False, indent=1), encoding='utf8')
    if not a.no_sub:
        import storytext
        storytext.save(film, run_dir)
    if film.motion:
        with (run_dir / 'motion.csv').open('w',encoding='utf-8-sig',newline='') as h:
            w=csv.writer(h)
            w.writerow(['id','gesture','frame','end_exclusive','basis','sound'])
            w.writerows(film.motion.trace)
    t1 = time.time()
    pic, new, reused = render_picture(film, width, work, a.jobs)
    t2 = time.time()
    mixed = audio.mix(film, music, work / 'mix.wav')
    nosub = run_dir / ('film-nosub.mp4' if film.captions and not a.no_sub else 'film.mp4')
    run(['ffmpeg', '-v', 'error', '-y', '-nostdin', '-i', str(pic), '-i', str(work / 'mix.wav'), '-map', '0:v:0', '-map', '1:a:0',
         '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', str(nosub)], '合成音画')
    with (run_dir / 'fx.csv').open('w', encoding='utf-8-sig', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['frame', 'cue', 'sound', 'db_vs_music', 'pan', 'pitch', 'music_rms_db', 'peak_db', 'audible'])
        for r in mixed['rows']:
            w.writerow([r['frame'], r['cue'], r['sound'], r['db'] if r['level'] is None else f"level {r['level']}", r['pan'],
                        r['pitch'], r['music_db'], r['peak_db'], 'yes' if r['audible'] else 'NO'])
    t3 = time.time()
    sil_ok = lambda w: (lambda m: m is not None and 'silence' in ((film.shot_at(int(m.group(1))).spec.get('ok') or [])
                                                                   if film.shot_at(int(m.group(1))) else []))(re.match(r'音乐在第 (\d+)', w))
    warns = [w for w in mixed['warnings'] if not sil_ok(w)] + list(film.caption_warn)
    silenced = [w.split(' →')[0] for w in mixed['warnings'] if sil_ok(w)]
    final = nosub
    if film.captions and not a.no_sub:
        cj = work / 'captions.json'
        cj.write_text(json.dumps(dict(fps=film.fps, frames=film.N, font=kit.font_family(), captions=film.captions),
                                 ensure_ascii=False), encoding='utf8')
        p = run([sys.executable, '-B', str(SKILL / 'scripts' / 'captions.py'), str(nosub), str(cj), '--out', str(work / 'sub')],
                '烧录字幕')
        final = run_dir / 'film.mp4'
        os.replace(work / 'sub' / 'film.mp4', final)
        for n in ('story.ass', 'story.srt', 'captions.csv'):
            os.replace(work / 'sub' / n, run_dir / n)
    t4 = time.time()
    # ---- checks
    info = check.probe(final)
    checks, fails = [], []
    if info['frames'] != film.N or info['fps'] != film.fps or abs(info['start']) > 1e-4 or abs(info['astart'] or 0) > .03:
        fails.append(f"时序不符：{info['frames']} 帧 {info['fps']} fps，起点 {info['start']}")
    ok, lufs, peak, err = check.decode_loudness(final)
    if not ok:
        fails.append(f'全片解码出错：{err}')
    checks.append(f"{info['frames']} 帧，{film.fps} fps，{info['w']}×{info['h']}，音画起点 0；全片解码{'通过' if ok else '失败'}")
    gtxt = f"自动增益 {mixed['gain']}" if mixed['auto_gain'] else f"music.gain {mixed['gain']}"
    o3 = mixed['limiter_over3']
    checks.append(f"响度 {lufs} LUFS，真峰值 {peak} dBFS（{gtxt}；限幅器最多压 {abs(mixed['limiter_db']):.1f} dB，压过 3 dB 共 {o3:.2f} s）")
    # >3 dB on a few Foley transients is harmless; sustained >3 dB (or a hot master) means the music is too loud
    if o3 > .25:
        warns.append(f"限幅器压过 3 dB 共 {o3:.2f} s → " + ('这首歌动态大，自动增益已经让步：可接受（试听高潮），或写 music.gain 调小（整体更轻）'
                                                       if mixed['auto_gain'] else '调小 music.gain，或删掉它用自动增益'))
    if mixed.get('capped'):
        checks[-1] += f"；这首歌安静段和高潮差得多，自动增益让步（不把高潮压扁），整体低于 -12 LUFS 目标；要更响写 music.gain"
    if peak is not None and peak > -1.0:
        warns.append(f'真峰值 {peak} dBFS 高于 -1.0 → ' + ('调低最响那几个拟音的 dB，或写 music.gain 比 '
                                                         f"{mixed['gain']} 小一点" if mixed['auto_gain'] else '调小 music.gain，或调低拟音 dB'))
    if lufs is not None and lufs > -10:
        warns.append(f'响度 {lufs} LUFS 偏响（目标约 -12）→ 删掉 music.gain 用自动增益')
    anc = None
    a_cfg = film.music.get('check_anchor')
    if film.anchor_frame is not None and a_cfg is not False:
        lifts = [s[0] for s in (film.preset or {}).get('sections', []) if s[1] == 'lift']
        if a_cfg or film.sync or any(abs(t - film.anchor['at']) < .1 for t in lifts):
            anc = check.anchor_check(final, film.anchor_frame, film.fps)
            line = (f"锚点 {film.anchor.get('cue')} 第 {film.anchor_frame} 帧（原曲 {film.anchor['at']} s）："
                    f"段落跳升 {anc['jump']:+.1f} dB，起音排名 {anc['rank'] or '—'} → 强度{'达标' if anc['ok'] else '偏弱'}")
            checks.append(line)
            if not anc['ok']:
                note = '成片重音未达强度阈值（跳升 ≥6 dB 或起音前五），对齐误差另看排拍简报。'
                if (film.music.get('anchor') or {}).get('at') is not None:
                    warns.append(note + '保留指定高潮，请试听确认，不自动换拍。')
                else:
                    warns.append(note + '可用 bs.py beats <工程> 试听前查看邻近起音。')
    if anc is None:
        why = ('没有设 music.anchor' if film.anchor_frame is None else
               'music.check_anchor=false：节拍网格锚点，按 BPM 网格对齐，不是段落跳变' if a_cfg is False else
               '锚点不是预设里的段落跳变；要做就设 music.check_anchor=true')
        checks.append(f'锚点复核：未做（{why}）')
    quiet = [r for r in mixed['rows'] if not r['audible']]
    shot_ok = lambda fr: 'foley' in ((film.shot_at(fr).spec.get('ok') or []) if film.shot_at(fr) else [])
    ignored = [f"拟音偏轻 {r['sound']}@{r['frame']}" for r in quiet if shot_ok(r['frame'])] + silenced
    quiet = [r for r in quiet if not shot_ok(r['frame'])]
    checks.append(f"拟音 {len(mixed['rows'])} 个，" + (f"{len(quiet)} 个峰值低于局部音乐：" + '、'.join(f"{r['sound']}@{r['frame']}" for r in quiet[:6])
                                                       if quiet else '全部高于局部音乐 RMS'))
    if quiet:  # only negative dB (or a low absolute level) ends up under the music: one line, not one per sound
        lv = lambda r: f"level {r['level']}" if r['level'] is not None else f"{r['db']:+g} dB"
        warns.append(f"拟音偏轻 {len(quiet)} 个，会被音乐盖住：" + '、'.join(f"{r['sound']}@{r['frame']}（cue {r['cue']}，{lv(r)}）"
                                                                   for r in quiet[:4]) + ('等' if len(quiet) > 4 else '') +
                     ' → 要听得见就把 dB 改成 ≥ 0 或删掉用默认；有意做弱可忽略')
    pw, pi = check.picture_checks(film, captions=bool(film.captions) and not a.no_sub)
    warns, ignored = warns + pw, ignored + pi
    checks.append('字幕：' + ('未加' if not film.captions or a.no_sub else f"{len(film.captions)} 句，越界检查通过" +
                             ('；' + '；'.join(film.caption_warn) if film.caption_warn else '，阅读时长正常')))
    checks += [f'警告：{x}' for x in warns] + [f'错误：{x}' for x in fails] + [f'已忽略（ok）：{x}' for x in ignored]
    changed = changed_cues(film, ep, name)
    frames = check.check_frames(film, changed)
    W, H = 320, 180
    got = check.grab(final, frames, W, H)
    out = run_dir / 'check.jpg'
    check.sheet([(got[f], check.label(film, f)) for f in frames if f in got], out, cols=4, w=W, h=H)
    (run_dir / 'report.txt').write_text('\n'.join(checks) + '\n', encoding='utf8')
    check.readme(film, run_dir, music, dict(w=info['w'], h=info['h'], checks=checks))
    shutil.rmtree(work, ignore_errors=True)
    t5 = time.time()
    # ---- brief (≤ 15 lines)
    print(f"{'完成' if not fails else '有错误'} {name}：{final}")
    print(f"{film.N / film.fps:.2f} s，{film.N} 帧，{film.fps} fps，{info['w']}×{info['h']}；镜头 {len(film.shots)} 个，拟音 {len(mixed['rows'])} 个，字幕 {len(film.captions)} 句")
    print(f"用时 {t5 - T:.1f} s：画面 {t2 - t1:.1f} s（新渲 {new} 镜，复用 {reused} 镜），混音 {t3 - t2:.1f} s，字幕 {t4 - t3:.1f} s，检查 {t5 - t4:.1f} s")
    for line in sync_lines(film)[:2]:
        print(line)
    print(checks[2])
    print(f"响度 {lufs} LUFS，峰值 {peak} dBFS（{gtxt}，限幅 {abs(mixed['limiter_db']):.1f} dB）；" + checks[3])
    shown = [f'错误：{x}' for x in fails] + [f'警告：{x}' for x in warns]
    for x in shown[:7]:
        print(x)
    if len(shown) > 7:
        print(f'另有 {len(shown) - 7} 条，见 {run_dir / "report.txt"}')
    if not shown:
        print('警告：无')
    if ignored:
        print(f'已忽略 {len(ignored)} 条（ok）')
    print(f'检查图：{out}')
    print(f'说明与可调项：{ep / "README.md"}')
    if fails:
        raise SystemExit(1)


def main():
    ap = argparse.ArgumentParser(prog='bs.py', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    m = sub.add_parser('music', help='分析一首歌：卡点等级、高潮候选、收住点（缓存）')
    m.add_argument('audio')
    n = sub.add_parser('new', help='新建工程：--recipe 骨架 / --template 示例 / --from 旧工程或 runs/vNN（换歌保留故事）')
    sub.add_parser('doctor', help='检查当前环境，不安装软件')
    ref = sub.add_parser('ref', help='按需查表：quick sets actor props fx json custom motion revise')
    ref.add_argument('topics', nargs='*')
    on = sub.add_parser('onsets', help='直接查询音频的起音，原曲秒 [begin, end)')
    on.add_argument('audio')
    on.add_argument('begin', type=float)
    on.add_argument('end', type=float)
    on.add_argument('--limit', type=int, default=16)
    n.add_argument('episode')
    n.add_argument('--seconds', type=float, help='新 pos 工程的片长（秒）')
    n.add_argument('--climax', type=float, help='指定原曲高潮秒，不吸附到其他起音')
    n.add_argument('--start', type=float, help='指定原曲起点秒，可为 0')
    n.add_argument('--reveal-pos', type=float, help='高潮在片中的目标比例 0–1，前后 pos 分别缩放')
    n.add_argument('--align', action='store_true', help='从指定高潮倒推并微调起点，将目标对齐到帧首，起点写入工程')
    n.add_argument('--brief', action='store_true', help='跳过候选列表，保留选段结果与警告')
    n.add_argument('--extras', action='store_true', help='复制示例场景和风扇、翻页、隔板、提示线到新工程')
    n.add_argument('--template', default='blank', help='homework / window / umbrella / blank')
    n.add_argument('--recipe', help='build-drop / repeat / wait-reveal / short')
    n.add_argument('--from', dest='source', help='复制旧工程或它的某个版本 runs/vNN；配 --music 换歌时自动去掉旧歌的秒数、速度和音量')
    n.add_argument('--music', help='音频路径（之后 build 会记住）')
    n.add_argument('--force', action='store_true', help='在原工程换骨架，旧稿存为 film.json.bak')
    c = sub.add_parser('check')
    c.add_argument('episode')
    bt = sub.add_parser('beats', help='列出某个 cue 附近的鼓点、推算拍和收住点（返修用）')
    bt.add_argument('episode')
    bt.add_argument('cues', nargs='*')
    s = sub.add_parser('still', help='只渲染几帧看画面（帧号或 cue，如 freeze hit6+10），约 1 s')
    s.add_argument('episode')
    s.add_argument('frames', nargs='*')
    s.add_argument('--shots', action='store_true')
    b = sub.add_parser('build')
    b.add_argument('episode')
    b.add_argument('--music')
    b.add_argument('--name')
    b.add_argument('--width', type=int, default=960, choices=[640, 960, 1280, 1920])
    b.add_argument('--no-sub', action='store_true')
    b.add_argument('--jobs', type=int, default=0)
    a = ap.parse_args()
    try:
        if a.cmd == 'onsets':
            try:
                return quick.onsets(a)
            except ValueError as exc:
                raise Fail(str(exc)) from exc
        {'music': cmd_music, 'new': cmd_new, 'check': cmd_check, 'still': cmd_still, 'build': cmd_build,
         'beats': cmd_beats}[a.cmd](a)
    except (FilmError, Fail, audio.AudioError, check.CheckError, sync.SyncError) as e:
        print(f'错误：{e}')
        raise SystemExit(1)
    except KeyboardInterrupt:
        raise SystemExit(130)
    except Exception as e:  # noqa: BLE001
        log = Path(getattr(a, 'episode', '.')) / '.cache' / 'last_error.txt'
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text(traceback.format_exc(), encoding='utf8')
        except OSError:
            log = None
        print(f'引擎内部错误：{type(e).__name__}: {e}' + (f'（详情 {log}）' if log else ''))
        raise SystemExit(2)


if __name__ == '__main__':
    main()
