"""Music-relative Foley levels, mix, limiter, loudness and tail fade. Song analysis lives in sync.py; flux/onsets/level_db here
only re-measure the finished film for the anchor check (a separate code path on purpose)."""
import hashlib
import json
import math
import subprocess as sp
import sys
from fractions import Fraction as Q
from pathlib import Path

import numpy as np

ENGINE = Path(__file__).resolve().parent
SKILL = ENGINE.parent
if str(SKILL / 'scripts') not in sys.path:
    sys.path.insert(0, str(SKILL / 'scripts'))
from mix import foley, write, silences, SR  # noqa: E402  (scripts/mix.py synthesizer)



class AudioError(Exception):
    pass


def decode(path, sr=SR, ch=2):
    try:
        data = sp.run(['ffmpeg', '-v', 'error', '-nostdin', '-i', str(path), '-vn', '-ar', str(sr), '-ac', str(ch),
                       '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    except sp.CalledProcessError as e:
        raise AudioError(f'无法解码音频 {path}：{e.stderr.decode("utf8", "replace").strip().splitlines()[-1:]}')
    x = np.frombuffer(data, '<f4')
    if not len(x):
        raise AudioError(f'音频为空：{path}')
    return x.reshape(-1, ch) if ch > 1 else x


def music_key(path):
    p = Path(path)
    st = p.stat()
    h = hashlib.sha1(f'{st.st_size}:{int(st.st_mtime)}'.encode())
    with p.open('rb') as fh:
        h.update(fh.read(1 << 20))
    return h.hexdigest()[:16]


# ---------------------------------------------------------------- output re-measurement (check.anchor_check)
def flux(x):
    """Spectral flux at 5 ms hops on 16 kHz mono (24 ms windows)."""
    peaks, last, win = [], np.zeros(193, np.float32), np.hanning(384).astype(np.float32)
    for start in range(0, max(0, len(x) - 383), 80 * 2000):
        block = x[start:start + 80 * 1999 + 384]
        if len(block) < 384:
            break
        y = np.lib.stride_tricks.sliding_window_view(block, 384)[::80]
        spec = np.log1p(np.abs(np.fft.rfft(y * win))).astype(np.float32)
        peaks.extend(np.maximum(0, np.diff(spec, axis=0, prepend=last[None, :])).sum(axis=1))
        last = spec[-1]
    return np.asarray(peaks, np.float32)


def onsets(z):
    cand = []
    if len(z) > 2:
        floor = np.percentile(z, 80)
        idx = np.where((z[1:-1] > floor) & (z[1:-1] >= z[:-2]) & (z[1:-1] > z[2:]))[0] + 1
        for i in idx:
            if cand and i - cand[-1] < 12:
                if z[i] > z[cand[-1]]:
                    cand[-1] = i
            else:
                cand.append(int(i))
    return cand


def level_db(x, hop=160):
    n = len(x) // hop
    return 10 * np.log10(np.mean(x[:n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12) if n else np.zeros(0)


# ---------------------------------------------------------------- mix
def limiter(x, thr=10 ** (-2 / 20), blk=256):
    n = len(x)
    nb = (n + blk - 1) // blk
    pad = np.zeros((nb * blk, x.shape[1]), x.dtype)
    pad[:n] = x
    peak = np.abs(pad).reshape(nb, blk * x.shape[1]).max(axis=1)
    req = np.minimum(1, thr / np.maximum(peak, 1e-9))
    g = np.minimum(req, np.minimum(np.r_[req[1:], 1], np.r_[1, req[:-1]]))
    for i in range(1, nb):
        g[i] = min(g[i], g[i - 1] + .02)
    centers = np.arange(nb) * blk + blk / 2
    gain = np.interp(np.arange(n), centers, g)
    y = x * gain[:, None]
    limiter.over3 = float((g < 10 ** (-3 / 20)).sum() * blk / SR)  # seconds with more than 3 dB of reduction
    return np.clip(y, -thr, thr), float(20 * math.log10(max(1e-9, g.min())))


def _kweight_mag(n):
    """|H(f)| of the BS.1770 K-weighting (shelf + high-pass) on an rfft grid of length n."""
    w = 2 * np.pi * np.fft.rfftfreq(n, 1 / SR) / SR
    z = np.exp(-1j * w)

    def biquad(b, a):
        return np.abs((b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z))
    K = math.tan(math.pi * 1681.9744509555319 / SR)
    Qs, Vh = 0.7071752369554193, 10 ** (3.99984385397 / 20)
    Vb = Vh ** 0.4996667741545416
    a0 = 1 + K / Qs + K * K
    h = biquad([(Vh + Vb * K / Qs + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Qs + K * K) / a0],
               [1, 2 * (K * K - 1) / a0, (1 - K / Qs + K * K) / a0])
    K, Qh = math.tan(math.pi * 38.13547087613982 / SR), 0.5003270373253953
    a0 = 1 + K / Qh + K * K
    return h * biquad([1, -2, 1], [1, 2 * (K * K - 1) / a0, (1 - K / Qh + K * K) / a0])


def loudness(x):
    """Integrated loudness (LUFS, BS.1770 gating) of a stereo float array; K-weighting applied in the frequency domain."""
    if len(x) < SR // 2:
        return -70.0
    nfft = 1 << (len(x) - 1).bit_length()  # power of two: odd lengths make the FFT 10x slower
    H = _kweight_mag(nfft)
    y = np.fft.irfft(np.fft.rfft(x, n=nfft, axis=0) * H[:, None], n=nfft, axis=0)[:len(x)]
    blk, hop = int(.4 * SR), int(.1 * SR)
    c = np.concatenate([[0], np.cumsum(np.sum(y ** 2, axis=1))])
    st = np.arange(0, len(y) - blk + 1, hop)
    z = (c[st + blk] - c[st]) / blk
    L = -0.691 + 10 * np.log10(z + 1e-12)
    z = z[L > -70]
    if not len(z):
        return -70.0
    rel = -0.691 + 10 * math.log10(z.mean()) - 10
    z = z[-0.691 + 10 * np.log10(z) > rel]
    return float(-0.691 + 10 * math.log10(z.mean()))


TARGET_LUFS = -12.0
TP_MAX = -1.5   # dBTP before AAC encoding; encoding adds a little, the check warns above -1.0


def true_peak_db(x, up=4, blk=1 << 15, pad=64):
    """Inter-sample peak by 4x FFT oversampling, in overlapping blocks (memory stays small for long films)."""
    best = 1e-9
    for s in range(0, len(x), blk):
        a, b = max(0, s - pad), min(len(x), s + blk + pad)
        seg = x[a:b]
        X = np.fft.rfft(seg, axis=0)
        Y = np.zeros((len(seg) * up // 2 + 1, seg.shape[1]), complex)
        Y[:len(X)] = X
        y = np.fft.irfft(Y, n=len(seg) * up, axis=0) * up
        best = max(best, float(np.abs(y[(s - a) * up:(s - a + min(blk, len(x) - s)) * up]).max()))
    return 20 * math.log10(best)


def mix(film, music_path, out_wav):
    fps, N = film.fps, film.N
    m = decode(music_path)
    start = int(round(film.start * SR))
    count = int(round(Q(N) * SR / fps))
    if start + count > len(m):
        have = max(0, len(m) - start) / SR
        raise AudioError(f'音乐不够长：需要从 {start / SR:.3f} s 起 {count / SR:.3f} s，只剩 {have:.3f} s。把 lead 改短或缩短片子（不循环、不补静音）')
    raw = m[start:start + count].astype(np.float64)
    fade0 = int(round(Q(film.end) * SR / fps))
    synth = {}

    def _duck_music(m, fx, max_dip_db=7.5):
        """Transient FX-triggered auto-ducking with brief hold so SFX punch clearly."""
        n = len(m)
        blk = 480  # 10 ms at 48 kHz
        k = (n + blk - 1) // blk
        pad = np.zeros(k * blk, dtype=np.float64)
        fx_abs = np.abs(fx).max(axis=1)
        pad[:n] = fx_abs
        blk_rms = np.sqrt(np.mean(pad.reshape(k, blk) ** 2, axis=1) + 1e-12)
        thr = max(0.015, float(np.percentile(blk_rms[blk_rms > 0], 55)) * 0.35) if np.any(blk_rms > 0) else 1.0
        target_dip = np.clip((blk_rms - thr * 0.4) / max(thr * 1.2, 1e-6), 0.0, 1.0)
        # Fast attack (10 ms), 80 ms hold, smooth release (~240 ms)
        env = np.zeros(k, dtype=np.float64)
        cur = 0.0
        hold = 0
        rel = math.exp(-blk / (SR * 0.24))
        for j in range(k):
            v = target_dip[j]
            if v >= cur:
                cur = v
                hold = 8
            elif hold > 0:
                hold -= 1
            else:
                cur *= rel
            env[j] = cur
        centers = np.minimum(n - 1, np.arange(k) * blk + blk // 2)
        dip_curve = np.interp(np.arange(n), centers, env)
        return m * (10.0 ** (-max_dip_db * dip_curve / 20.0))[:, None]

    def build(gain):
        m = raw * gain
        pw = np.mean(m ** 2, axis=1)
        cpw = np.concatenate([[0], np.cumsum(pw)])
        fx = np.zeros_like(m)
        rows = []
        for i, e in enumerate(film.events):
            a = int(round(Q(e['frame']) * SR / fps))
            w0, w1 = max(0, a - 7200), min(count, a + 7200)
            rms = 10 * math.log10((cpw[w1] - cpw[w0]) / max(1, w1 - w0) + 1e-12)
            if i not in synth:
                rng=np.random.default_rng(1000+i)
                if e['sound'] in ('pencil','cloth'):
                    import reaction
                    y=reaction.sound(e,rng,SR)
                else:
                    y=foley(e['sound'], e['pitch'], rng)
                # Gentle soft-saturation fattens ultra-thin 18-20 dB crest transients
                # (snap / tap / thud) so they actually read as punchy over music!
                drive = 3.2 if e['sound'] in ('snap', 'tap', 'thud', 'shuffle', 'riffle') else 1.8
                y = np.tanh(y * drive) / math.tanh(drive)
                synth[i]=y[:count-a]
            y = synth[i]
            if e['level'] is not None:
                amp = float(e['level'])
                peak = 20 * math.log10(max(amp, 1e-9))
            else:
                peak = max(rms, -45) + e['db'] + 3.0
                amp = 10 ** (peak / 20)
            fx[a:a + len(y)] += y[:, None] * amp * np.sqrt([1 - e['pan'], 1 + e['pan']])
            rows.append(dict(e, sample=a, music_db=round(rms, 1), peak_db=round(peak, 1), audible=peak >= rms))
        m_ducked = _duck_music(m, fx, max_dip_db=7.5)
        return m_ducked, fx, rows

    gain, auto = film.gain, film.gain is None
    capped = False
    if auto:  # aim the finished mix (after limiter) at TARGET_LUFS, but never crush the loudest moment by more than ~6 dB
        gain, gmax, built = 1.0, 4.0, None
        for k in range(5):
            m, fx, rows = build(gain)
            built = gain
            total, gr = limiter(m + fx)
            if gr < -6.5:   # a very dynamic song: stay quieter than the target instead of flattening its climax
                gmax = gain = gain * 10 ** ((gr + 4.5) / 20)
                capped = True
                continue
            err = TARGET_LUFS - loudness(total[:max(fade0, SR)])
            if abs(err) < .3 or (err > 0 and gain >= gmax * .999):
                break
            gain = min(gmax, gain * 10 ** (err / 20))
        if built != gain:
            m, fx, rows = build(gain)
            total, gr = limiter(m + fx)
    else:
        m, fx, rows = build(gain)
        total, gr = limiter(m + fx)
    tp = true_peak_db(total)
    trim = min(0., TP_MAX - tp)   # hard limiting leaves inter-sample overs: trim the whole mix a little instead
    if trim < 0:
        total *= 10 ** (trim / 20)
    if fade0 < count:
        total[fade0:] *= np.linspace(1, 0, count - fade0)[:, None]
    warnings = []
    db, spans = silences(m, fps, N)
    head = float(db[:10].max()) if len(db) else -120
    if head < -50:
        warnings.append(f'首帧没有音乐（前 100 ms 最大 {head:.1f} dBFS） → 改 music.start，把起点挪过静音段')
    holds = [(c['frame_'], nxt['frame_']) for c, nxt in zip(film.cues, film.cues[1:]) if c.get('role') == 'hold']
    for a, b in spans:
        if a < film.end and not any(h0 - 6 <= a and b <= h1 + 6 for h0, h1 in holds):   # silence inside a hold = intended
            warnings.append(f'音乐在第 {a}–{b} 帧静音 → 有意就在那一镜 ok 里加 "silence"；不是就改 music.start 换选段，或挪 cue 避开')
    write(out_wav, total)
    return dict(rows=rows, warnings=warnings, peak_db=round(20 * math.log10(max(1e-9, float(np.abs(total).max()))), 1),
                limiter_db=round(gr, 1), limiter_over3=round(limiter.over3, 3), gain=round(gain, 3), auto_gain=auto,
                capped=capped, trim_db=round(trim, 2))
