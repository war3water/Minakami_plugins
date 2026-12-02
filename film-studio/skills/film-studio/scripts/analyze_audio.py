"""Turn a music track into the board's timing object: tempo, first downbeat, bars, sections and hits.

Usage:
  python analyze_audio.py <audio> [--out timing.json] [--bpm-hint N] [--beats-per-bar 4] [--fps 30]
                          [--source auto|music|free] [--json report.json] [--ffmpeg PATH]
Examples:
  python analyze_audio.py assets/track.mp3 --out timing.json
  python analyze_audio.py song.wav --bpm-hint 90 --beats-per-bar 3

What it measures
  tempo     onset-strength autocorrelation picks the tempo octave (prior around 120 BPM, or --bpm-hint),
            epoch folding finds the beat phase, then a least-squares fit of every clear beat onset over the
            whole track refines BPM (to ~0.01) and phase.
  downbeat  which beat of the bar is beat 1: low-band (kick) accents, chord changes and section changes
            (which land on bar lines) vote; the offset is the first downbeat at or after the music starts.
  bars      per-bar energy, low-band (<150 Hz) energy, high-band energy and onset count.
  sections  novelty between per-bar feature windows, boundaries snapped to 4-bar phrases; silence and big
            changes (a sustained level jump, the bass coming in or out) may fall on any bar line. Each section
            is named by character with energy 1..3.
  hits      section starts (drops strongest), the stop (its last hit before the tail), big kicks after a gap,
            and impacts (a beat far louder and
            brighter than its neighbours: a crash, a slam, a stinger).

Output: the board `timing` object ({source, audio, duration, bpm, offset, beatsPerBar, sections, hits}) plus
an `analysis` object the board ignores (confidence, per-bar table, tempo alternatives). With --out the file
holds that object; paste it into board.json as "timing". With --out, "audio" is written relative to the --out
file's folder, so write timing.json into the board folder and it is already right for board.json.
When the beat is unclear (rubato, beatless) the source becomes "free" and bpm/offset move into `analysis`;
pass --source music (or a --bpm-hint) to force a grid. Exit code 0, or 2 on a usage/decoding error.
"""
import argparse
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _media as M  # noqa: E402

SR = 22050
NFFT = 1024
HOP = 128
FR = SR / HOP              # onset-envelope frames per second (~172)


# ---------------------------------------------------------------- features

def frame_features(x):
    """Per STFT frame: full and low-band spectral flux, band powers and a 12-bin chroma."""
    np = M.np
    pad = np.concatenate([np.zeros(NFFT // 2, np.float32), x, np.zeros(NFFT // 2, np.float32)])
    nf = 1 + (len(pad) - NFFT) // HOP
    win = np.hanning(NFFT).astype(np.float32)
    f = np.fft.rfftfreq(NFFT, 1.0 / SR)
    low = (f >= 30) & (f < 150)
    mid = (f >= 150) & (f < 4000)
    high = f >= 4000
    cm = (f >= 110) & (f <= 4000)
    pc = (np.round(12 * np.log2(f[cm] / 440.0)).astype(int)) % 12
    P = np.zeros((nf, 3), np.float32)
    flux = np.zeros(nf, np.float32)
    lflux = np.zeros(nf, np.float32)
    chroma = np.zeros((nf, 12), np.float32)
    ref = None
    prev = None
    step = 2048
    for s in range(0, nf, step):
        e = min(nf, s + step)
        idx = (np.arange(s, e) * HOP)[:, None] + np.arange(NFFT)[None, :]
        S = np.abs(np.fft.rfft(pad[idx] * win, axis=1)).astype(np.float32)
        if ref is None:
            ref = max(float(np.abs(x).max()) * NFFT / 4.0, 1e-6)  # magnitude of a full-scale sine, roughly
        pw = S * S
        P[s:e, 0] = pw[:, low].sum(1)
        P[s:e, 1] = pw[:, mid].sum(1)
        P[s:e, 2] = pw[:, high].sum(1)
        for k in range(12):
            chroma[s:e, k] = pw[:, cm][:, pc == k].sum(1)
        L = np.log1p(1000.0 * S / ref)
        first = L[:1] if prev is None else prev
        d = np.maximum(0.0, np.diff(np.concatenate([first, L]), axis=0))
        flux[s:e] = d.sum(1)
        lflux[s:e] = d[:, low].sum(1)
        prev = L[-1:]
    return {'flux': flux, 'lflux': lflux, 'P': P, 'chroma': chroma, 'n': nf}


def moving_mean(a, w):
    np = M.np
    w = max(1, int(w))
    c = np.cumsum(np.concatenate([[0.0], a.astype(np.float64)]))
    i = np.arange(len(a))
    lo = np.clip(i - w // 2, 0, len(a))
    hi = np.clip(i + w // 2 + 1, 0, len(a))
    return ((c[hi] - c[lo]) / np.maximum(1, hi - lo)).astype(np.float32)


def onset_env(F):
    """Beat-tracking envelope: full + low-band flux, each normalised, local mean removed."""
    np = M.np
    fl, lf = F['flux'], F['lflux']
    e = fl / (np.percentile(fl, 99) + 1e-9) + 0.5 * lf / (np.percentile(lf, 99) + 1e-9)
    e = np.maximum(0.0, e - moving_mean(e, FR * 1.0))
    return e


def music_span(F):
    """(start, end) seconds of the audible music, from frame power (-40 dB re the loud frames)."""
    np = M.np
    pw = F['P'].sum(1)
    db = 10 * np.log10(pw + 1e-12)
    ref = np.percentile(db, 95)
    on = np.where(db > ref - 40)[0]
    if len(on) == 0:
        return 0.0, F['n'] / FR
    return on[0] / FR, (on[-1] + 1) / FR


# ---------------------------------------------------------------- tempo

def acf_tempi(env, lo_bpm=50, hi_bpm=220):
    """Candidate tempi from the envelope autocorrelation: list of (bpm, acf value), strongest first."""
    np = M.np
    n = len(env)
    e = env - env.mean()
    nfft = 1 << int(math.ceil(math.log2(2 * n)))
    E = np.fft.rfft(e, nfft)
    ac = np.fft.irfft(E * np.conj(E), nfft)[:n]
    ac = ac / (ac[0] + 1e-12)
    lmin, lmax = int(FR * 60.0 / hi_bpm), int(FR * 60.0 / lo_bpm) + 1
    out = []
    for L in range(max(2, lmin), min(lmax, n - 2)):
        if ac[L] > ac[L - 1] and ac[L] >= ac[L + 1] and ac[L] > 0:
            a, b, c = ac[L - 1], ac[L], ac[L + 1]
            den = a - 2 * b + c
            dl = 0.5 * (a - c) / den if den != 0 else 0.0
            out.append((60.0 * FR / (L + dl), float(b)))
    out.sort(key=lambda r: -r[1])
    return out


def fold(env, times, period, nb=96):
    """Epoch folding: (contrast = peak/mean of the smoothed phase histogram, peak phase in seconds)."""
    np = M.np
    ph = (times / period) % 1.0
    H = np.bincount((ph * nb).astype(int) % nb, weights=env, minlength=nb)
    Hs = (np.roll(H, 1) + 2 * H + np.roll(H, -1)) / 4.0
    k = int(np.argmax(Hs))
    a, b, c = Hs[(k - 1) % nb], Hs[k], Hs[(k + 1) % nb]
    den = a - 2 * b + c
    dk = 0.5 * (a - c) / den if den != 0 else 0.0
    return float(b / (Hs.mean() + 1e-12)), ((k + 0.5 + dk) / nb) * period


def half_ratio(env, bpm, nb=96):
    """Height of the folded profile half a beat after its peak, relative to the peak (0 = no off-beat pulse)."""
    np = M.np
    times = np.arange(len(env)) / FR
    ph = (times * bpm / 60.0) % 1.0
    H = np.bincount((ph * nb).astype(int) % nb, weights=env, minlength=nb)
    H = (np.roll(H, 1) + 2 * H + np.roll(H, -1)) / 4.0
    base = np.median(H)
    k = int(np.argmax(H))
    opp = H[[(k + nb // 2 + d) % nb for d in (-2, -1, 0, 1, 2)]].max()
    return float((opp - base) / (H[k] - base + 1e-12))


def pick_level(env, bpm, target):
    """Choose the metrical level (bpm/2, bpm, 2*bpm) nearest the target tempo among those actually pulsed."""
    levels = [bpm]
    if bpm / 2 >= 55:
        levels.append(bpm / 2)
    if bpm * 2 <= 210 and half_ratio(env, bpm) > 0.35:
        levels.append(bpm * 2)
        if bpm * 4 <= 210 and half_ratio(env, bpm * 2) > 0.35:
            levels.append(bpm * 4)
    return min(levels, key=lambda b: abs(math.log2(b / target)))


def fine_tempo(env, bpm0, span=0.015):
    """Best (contrast, bpm, phase) by folding over bpm0*(1±span), coarse then fine."""
    np = M.np
    times = np.arange(len(env)) / FR
    best = (-1, bpm0, 0.0)
    for step, width in ((0.02, bpm0 * span), (0.002, 0.04)):
        centre = best[1] if best[0] > 0 else bpm0
        for b in np.arange(centre - width, centre + width + step / 2, step):
            c, ph = fold(env, times, 60.0 / b)
            if c > best[0]:
                best = (c, float(b), ph)
    return best


def attack_envelope(x):
    """Log energy at 1 ms steps (2 ms window) and its 4 ms slope, for locating attacks precisely."""
    np = M.np
    w = int(SR * 0.002)
    c = np.cumsum(np.concatenate([[0.0], (x.astype(np.float64)) ** 2]))
    step = int(SR * 0.001)
    i = np.arange(0, len(x) - w, step)
    e = 10 * np.log10((c[i + w] - c[i]) / w + 1e-10)
    slope = np.zeros_like(e)
    slope[2:-2] = e[4:] - e[:-4]
    return slope, step / SR, w / 2.0 / SR


def attack_times(slope, dt, centre, ts):
    """Move each flux-peak time to the steepest energy rise within -30..+20 ms."""
    out = []
    for t in ts:
        i0, i1 = int((t - 0.03 - centre) / dt), int((t + 0.02 - centre) / dt) + 1
        if i0 < 2 or i1 >= len(slope) - 2:
            out.append(t)
            continue
        j = int(M.np.argmax(slope[i0:i1]))
        out.append((i0 + j) * dt + centre)
    return M.np.array(out)


def fit_grid(env, period, phase, t_end, x=None):
    """Refine the beat grid by least squares on the clear beat onsets. Returns dict with period, phase, stats."""
    np = M.np
    loc = moving_mean(env, FR * 2.0) + 1e-9
    win = min(0.07, period / 6.0)
    for it in range(4):
        k0 = int(math.ceil(-phase / period))
        ks, ts, ws, allk = [], [], [], 0
        k = k0
        while phase + k * period < t_end:
            t = phase + k * period
            i0, i1 = int((t - win) * FR), int((t + win) * FR) + 1
            if i0 >= 1 and i1 < len(env) - 1:
                seg = env[i0:i1]
                j = int(np.argmax(seg))
                pk = float(seg[j])
                i = i0 + j
                if loc[i] > 1e-6:
                    allk += 1
                    if pk > 2.0 * loc[i] and 0 < j < len(seg) - 1:
                        a, b, c = env[i - 1], env[i], env[i + 1]
                        den = a - 2 * b + c
                        di = 0.5 * (a - c) / den if den != 0 else 0.0
                        ks.append(k)
                        ts.append((i + di) / FR)
                        ws.append(min(pk / loc[i], 10.0))
            k += 1
        if len(ks) < 8:
            return {'period': period, 'phase': phase, 'coverage': len(ks) / max(1, allk), 'jitter': 999.0, 'n': len(ks)}
        ks, ts, ws = np.array(ks, float), np.array(ts), np.array(ws)
        keep = np.ones(len(ks), bool)
        for _ in range(3):
            A = np.stack([np.ones(keep.sum()), ks[keep]], 1)
            W = ws[keep]
            sol = np.linalg.lstsq(A * W[:, None] ** 0.5, ts[keep] * W ** 0.5, rcond=None)[0]
            res = ts - (sol[0] + sol[1] * ks)
            mad = np.median(np.abs(res[keep])) + 1e-4
            keep = np.abs(res) < max(0.025, 3 * 1.4826 * mad)
            if keep.sum() < 8:
                keep = np.abs(res) < 0.05
        phase, period = float(sol[0]), float(sol[1])
        win = min(0.05, period / 8.0)
    if x is not None:  # final fit on attack times instead of flux peaks (flux leads attacks in quiet passages)
        slope, dt, centre = attack_envelope(x)
        ta = attack_times(slope, dt, centre, ts)
        A = M.np.stack([M.np.ones(keep.sum()), ks[keep]], 1)
        W = ws[keep]
        sol = M.np.linalg.lstsq(A * W[:, None] ** 0.5, ta[keep] * W ** 0.5, rcond=None)[0]
        phase, period, ts = float(sol[0]), float(sol[1]), ta
    res = ts[keep] - (phase + period * ks[keep])
    jitter = float(np.sqrt(np.average(res ** 2, weights=ws[keep]))) * 1000
    return {'period': period, 'phase': phase, 'coverage': float(keep.sum()) / max(1, allk), 'jitter': jitter,
            'n': int(keep.sum())}


# ---------------------------------------------------------------- bars and downbeat

def seg_mean(a, t0, t1):
    i0, i1 = max(0, int(t0 * FR)), max(0, int(t1 * FR))
    i1 = max(i1, i0 + 1)
    return a[i0:i1].mean(axis=0) if i0 < len(a) else a[-1:].mean(axis=0)


def choose_downbeat(F, env, period, phase, bpb, start, end):
    """Score each beat-of-bar phase; return (best phase index, scores)."""
    np = M.np
    nb = int((end - phase) / period)
    k_first = int(math.ceil((start - 0.06 - phase) / period))
    ks = list(range(max(k_first, 0), nb))
    if len(ks) < bpb * 4:
        return 0, [0.0] * bpb
    lflux, flux, P, chroma = F['lflux'], F['flux'], F['P'], F['chroma']
    acc_l, acc_f, ch, lowdb, totdb = [], [], [], [], []
    for k in ks:
        t = phase + k * period
        i0, i1 = int((t - 0.03) * FR), int((t + 0.04) * FR) + 1
        acc_l.append(float(lflux[max(0, i0):i1].max()) if i0 < len(lflux) else 0.0)
        acc_f.append(float(flux[max(0, i0):i1].max()) if i0 < len(flux) else 0.0)
        c = seg_mean(chroma, t, t + period)
        ch.append(c / (np.linalg.norm(c) + 1e-12))
        p = seg_mean(P, t, t + period)
        lowdb.append(10 * np.log10(p[0] + 1e-10))
        totdb.append(10 * np.log10(p.sum() + 1e-10))
    acc_l, acc_f = np.array(acc_l), np.array(acc_f)
    ch, lowdb, totdb = np.array(ch), np.array(lowdb), np.array(totdb)
    n = len(ks)
    # chord change: chroma of the bar starting here vs the bar before
    chg = np.zeros(n)
    nov = np.zeros(n)
    for j in range(bpb, n - bpb):
        a = ch[j - bpb:j].mean(0)
        b = ch[j:j + bpb].mean(0)
        chg[j] = 1 - float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))
        nov[j] = abs(lowdb[j:j + bpb].mean() - lowdb[j - bpb:j].mean()) + abs(totdb[j:j + bpb].mean() - totdb[j - bpb:j].mean())
    # structural novelty matters only where it is large: keep the strongest few percent
    top = np.sort(nov)[-max(3, n // 25):].min() if n > 10 else 0
    nov = np.where(nov >= top, nov, 0)
    comps = []
    for v in (acc_l / (acc_l.mean() + 1e-9), acc_f / (acc_f.mean() + 1e-9), chg, nov):
        s = np.array([v[[j for j in range(n) if (ks[j] - 0) % bpb == p]].mean() for p in range(bpb)])
        comps.append((s - s.mean()) / (s.std() + 1e-9) if s.std() > 1e-9 else np.zeros(bpb))
    w = (1.0, 0.5, 1.0, 1.5)
    score = sum(wi * c for wi, c in zip(w, comps))
    return int(np.argmax(score)), [round(float(s), 2) for s in score]


def onset_times(F):
    np = M.np
    e = F['flux']
    thr = 1.5 * moving_mean(e, FR * 0.5) + 0.08 * np.percentile(e, 99)
    pk = (e[1:-1] > thr[1:-1]) & (e[1:-1] >= e[:-2]) & (e[1:-1] > e[2:])
    idx = np.where(pk)[0] + 1
    keep, last = [], -999
    for i in idx:
        if i - last >= int(0.045 * FR):
            keep.append(i)
            last = i
    return np.array(keep) / FR


def bar_table(F, onsets, starts, blen):
    np = M.np
    rows = []
    P = F['P']
    for b, t in enumerate(starts):
        e = t + blen - NFFT / 2.0 / SR - 0.005  # stop before the window reaches the next bar's attack
        p = seg_mean(P, t, e)
        p_last = seg_mean(P, t + blen * 0.75, e)
        p_first = seg_mean(P, t, t + blen * 0.25)
        n_on = int(((onsets >= t - 0.02) & (onsets < t + blen - 0.02)).sum())
        ch = seg_mean(F['chroma'], t, e)
        rows.append({'bar': b + 1, 't': round(t, 3),
                     'energy': 10 * math.log10(float(p.sum()) + 1e-10),
                     'low': 10 * math.log10(float(p[0]) + 1e-10),
                     'high': 10 * math.log10(float(p[2]) + 1e-10),
                     'rise': 10 * math.log10((float(p_last[2]) + 1e-10) / (float(p_first[2]) + 1e-10)),
                     'onsets': n_on, '_chroma': ch / (np.linalg.norm(ch) + 1e-12)})
    if rows:
        ref = max(r['energy'] for r in rows)
        lref = max(r['low'] for r in rows)
        href = max(r['high'] for r in rows)
        for r in rows:
            r['energy'] -= ref
            r['low'] -= lref
            r['high'] -= href
    return rows


# ---------------------------------------------------------------- sections

def novelty(rows, w=4):
    np = M.np
    X = np.array([[max(r['energy'], -40) / 4.0, max(r['low'], -40) / 4.0, max(r['high'], -40) / 5.0,
                   r['onsets'] / 3.0] + list(r['_chroma'] * 1.0) for r in rows])
    n = len(rows)
    nov = np.zeros(n + 1)
    for b in range(1, n):
        lo, hi = max(0, b - w), min(n, b + w)
        a, c = X[lo:b].mean(0), X[b:hi].mean(0)
        nov[b] = float(np.linalg.norm(a - c))
    return nov


def segment(rows, phrase=4, origin=0, min_len=4, silent_db=-30.0):
    """Boundaries (bar indices, 0-based): silence edges and stops anywhere, other changes on the phrase grid."""
    np = M.np
    n = len(rows)
    nov = novelty(rows, 4) + 0.5 * novelty(rows, 2)
    if n < 2:
        return [0, n], nov, None
    E = np.array([r['energy'] for r in rows])
    silent = E < silent_db
    fixed = {0, n}
    for b in range(1, n):
        if silent[b] != silent[b - 1]:
            fixed.add(b)
    # a stop: the last few bars fall far below what came before
    stop = None
    for b in range(max(1, n - 4), n):
        if not silent[b - 1] and E[b:].max() < E[max(0, b - 2):b].mean() - 8:
            fixed.add(b)
            stop = b
            break
    # a big change counts wherever it falls: short and edited tracks (a 15 s spot, a 6-bar intro) often put
    # their drop off the 4-bar grid, and snapping it away loses the moment the film most needs
    L = np.array([r['low'] for r in rows])
    for b in range(2, n - 1):
        if any(abs(b - f) <= 1 for f in fixed) or nov[b] < max(nov[b - 1], nov[b + 1]):
            continue
        de = E[b:b + 2].mean() - E[b - 2:b].mean()
        dl = L[b:b + 2].mean() - L[b - 2:b].mean()
        if abs(de) >= 6 or (abs(dl) >= 15 and max(L[b:b + 2].mean(), L[b - 2:b].mean()) >= -20):
            fixed.add(b)
    bounds = set(fixed)
    cands = [b for b in range(2, n - 1) if (b - origin) % phrase == 0 and all(abs(b - f) > 1 for f in fixed)]
    if cands:
        vals = np.array([nov[b] for b in cands])
        med = float(np.median(vals))
        # sections run in 8-bar phrases: a change on the 8-bar grid needs less evidence than one between
        long_ = 2 * phrase if phrase > 1 else 1
        o8 = origin
        if phrase > 1:
            o8 = max((origin, origin + phrase), key=lambda o: sum(nov[b] for b in cands if (b - o) % long_ == 0))
        def thr(b):
            if phrase == 1:  # free mode: no phrase grid, ask for clearer changes
                return max(2.0 * med, 1.2)
            return max(1.8 * med, 1.2) if (b - o8) % long_ == 0 else max(3.0 * med, 2.0)
        for b in sorted(cands, key=lambda b: -nov[b] / thr(b)):
            if nov[b] < thr(b):
                break
            if all(abs(b - o) >= min_len or (o in (0, n) and abs(b - o) >= 2) for o in bounds):
                bounds.add(b)
    return sorted(bounds), nov, stop


def describe(rows, bounds, stop=None, free=False):
    """Section dicts with names, energy 1..3 and notes."""
    np = M.np
    secs = []
    for i in range(len(bounds) - 1):
        r = rows[bounds[i]:bounds[i + 1]]
        e = float(np.mean([x['energy'] for x in r]))
        lo = float(np.mean([x['low'] for x in r]))
        hi = float(np.mean([x['high'] for x in r]))
        on = float(np.mean([x['onsets'] for x in r]))
        half = max(1, len(r) // 2)
        trend = float(np.mean([x['energy'] for x in r[half:]]) - np.mean([x['energy'] for x in r[:half]])) if len(r) > 1 else 0
        on_trend = float(np.mean([x['onsets'] for x in r[half:]]) - np.mean([x['onsets'] for x in r[:half]])) if len(r) > 1 else 0
        secs.append({'b0': bounds[i], 'b1': bounds[i + 1], 'e': e, 'lo': lo, 'hi': hi, 'on': on, 'trend': trend,
                     'on_trend': on_trend, 'rise': r[-1]['rise'], 'silent': e < -30})
    if not secs:
        return secs
    loud = [s for s in secs if not s['silent']] or secs
    eref = max(s['e'] for s in loud)
    lref = max(s['lo'] for s in loud)
    for s in secs:
        sc = 0.5 * (s['e'] - eref) + 0.5 * (s['lo'] - lref)
        s['energy'] = 3 if sc >= -3.0 else (2 if sc >= -9.0 else 1)
        s['score'] = sc
    on_med = float(np.median([s['on'] for s in loud]))
    first_high = next((i for i, s in enumerate(secs) if s['energy'] == 3), None)
    last_high = max((i for i, s in enumerate(secs) if s['energy'] == 3), default=None)
    drop_no = 0
    for i, s in enumerate(secs):
        nxt = secs[i + 1] if i + 1 < len(secs) else None
        prv = secs[i - 1] if i > 0 else None
        notes = []
        if stop is not None and s['b0'] == stop:
            name, s['stop'], s['energy'] = 'Outro', True, 1
            notes.append('tail after the stop')
        elif s['silent']:
            name = 'Silence' if nxt is not None else 'Outro'
            notes.append('silence' if nxt is not None else 'tail after the stop')
        elif s['energy'] == 3:
            if prv is not None and prv.get('name', '').startswith(('Drop', 'Peak')) and not prv['silent']:
                name = prv['name'] + ' (cont.)' if not prv['name'].endswith('(cont.)') else prv['name']
            else:
                drop_no += 1
                name = ('Peak %d' if free else 'Drop %d') % drop_no
        elif i == 0 or (first_high is not None and i < first_high and all(x['energy'] < 3 for x in secs[:i])
                        and not (nxt is not None and nxt['energy'] == 3 and i > 0)):
            name = 'Intro'
        elif last_high is not None and i > last_high and (nxt is None or all(x['energy'] < 3 for x in secs[i:])) \
                and (nxt is None or nxt['silent']):
            name = 'Outro'
        elif nxt is not None and nxt['energy'] == 3 and (s['on_trend'] > 0.5 or s['trend'] > 1.0 or s['rise'] > 3.0
                                                         or (prv is not None and s['on'] > prv['on'] + 1)
                                                         or s['on'] > on_med + 2):
            name = 'Build'
        elif first_high is not None and i > first_high:
            name = 'Breakdown'
        elif nxt is not None and nxt['energy'] == 3:
            name = 'Build'
        else:
            name = 'Verse-like'
        if i == 0 and name != 'Intro' and s['energy'] < 3 and not s['silent']:
            name = 'Intro'
        s['name'] = name
        if not s['silent'] and not s.get('stop'):
            if s['lo'] - lref < -12:
                notes.append('no sub-bass')
            elif s['lo'] - lref < -6:
                notes.append('light bass')
            if s['on'] >= on_med + 3 or s['on_trend'] > 2:
                notes.append('dense onsets (rolls)' if s['on'] >= on_med + 3 else 'onsets thicken')
            if s['trend'] > 2:
                notes.append('rising')
            elif s['trend'] < -2:
                notes.append('fading')
            if s['rise'] > 4 and nxt is not None and s['energy'] < 3:
                notes.append('riser into next section')
            if s['energy'] == 3 and drop_no and name == 'Drop %d' % drop_no and prv is not None:
                notes.append('full kick and bass')
        s['note'] = ', '.join(notes)
    return secs


# ---------------------------------------------------------------- hits

def find_hits(secs, rows, starts, blen, F, onsets, beat, t_of_bar, grid=None):
    """Section starts (drops strongest), the stop, big kicks after a gap."""
    np = M.np
    hits = []
    P = F['P']
    tot = 10 * np.log10(P.sum(1) + 1e-12)
    low = 10 * np.log10(P[:, 0] + 1e-12)
    for i, s in enumerate(secs):
        if i == 0:
            continue
        t = t_of_bar(s['b0'])
        before = float(seg_mean(tot, t - blen, t))
        after = float(seg_mean(tot, t, t + blen))
        lb = float(seg_mean(low, t - blen, t))
        la = float(seg_mean(low, t, t + blen))
        jump = (after - before) + 0.5 * (la - lb)
        if s['silent'] or s.get('stop'):
            ts = t
            if s.get('stop'):
                # the stop is the last hit before the tail (a crash, a final chord), not where the tail has faded:
                # a beat in the two bars before whose attack stands well above the moment before it, followed only
                # by a tail with no attack of its own. Music that plays on to the end has no such beat: keep t.
                def attack(b):
                    i0 = int(b * FR)
                    if i0 >= len(tot):
                        return -1e9
                    return float(tot[max(0, i0 - 3):i0 + int(0.12 * FR)].max()) - float(seg_mean(tot, b - 0.2, b - 0.03))
                beats_back = [t - k * beat for k in range(1, int(2 * blen / beat) + 1) if t - (k + 1) * beat > 0]
                later = -1e9  # the strongest attack after the beat being looked at
                for b in beats_back:  # latest first
                    j = attack(b)
                    if j >= 8 and later < 3 and float(seg_mean(tot, t - beat, t)) < float(seg_mean(tot, b, b + beat)) - 3:
                        ts = b
                        break
                    later = max(later, j)
            hits.append({'t': round(ts, 3), 'label': 'Stop' if i == len(secs) - 1 else 'Cut to silence',
                         'strength': 2, '_j': abs(jump)})
            continue
        if s['name'].startswith(('Drop', 'Peak')) and '(cont.)' not in s['name']:
            st = 3
        elif jump > 3 or s['name'] in ('Breakdown', 'Build') or abs(jump) > 6:
            st = 2
        else:
            st = 1
        hits.append({'t': round(t, 3), 'label': s['name'], 'strength': st, '_j': jump + (10 if st == 3 else 0) + s['e']})
    # big kicks after a gap: a strong low onset preceded by >= 1 beat of quiet low band, away from section starts
    lflux = F['lflux']
    thr = np.percentile(lflux, 99.5)
    audible = tot > np.percentile(tot, 95) - 40
    low_med = float(np.median(low[audible])) if audible.any() else float(np.median(low))
    # a gap must be rare: quieter than the low band before 90% of the beats (or onsets)
    refs = [grid[0] + k * grid[1] for k in range(int(len(low) / FR / grid[1]) + 1)] if grid else list(onsets)
    pre = [float(seg_mean(low, t - beat, t - 0.03)) for t in refs if t - beat > 0 and seg_mean(tot, t, t + beat / 2) > np.percentile(tot, 95) - 40]
    rare = (np.percentile(pre, 10) - 3) if len(pre) > 10 else -1e9
    used = [h['t'] for h in hits] + [starts[0] if starts else 0]
    cand = []
    for t in onsets:
        i = int(t * FR)
        if i >= len(lflux) or lflux[max(0, i - 2):i + 3].max() < thr:
            continue
        gap = float(seg_mean(low, t - beat, t - 0.03))
        aft = float(seg_mean(low, t, t + beat / 2))
        tgap = float(seg_mean(tot, t - beat, t - 0.03))
        taft = float(seg_mean(tot, t, t + beat / 2))
        if grid is not None:  # with a beat grid, a kick lands on a beat
            k = round((t - grid[0]) / grid[1])
            if abs(t - (grid[0] + k * grid[1])) > 0.06:
                continue
            t = grid[0] + k * grid[1]
        if aft - gap > 12 and taft - tgap > 9 and gap < low_med - 10 and gap < rare and all(abs(t - u) > beat * 2 for u in used):
            cand.append((aft - gap, t))
    for j, t in sorted(cand, reverse=True)[:max(2, int(len(rows) / 16))]:
        if all(abs(t - u) > beat * 2 for u in used):
            hits.append({'t': round(float(t), 3), 'label': 'Kick after a gap', 'strength': 2 if j > 20 else 1, '_j': j})
            used.append(t)
    # impacts: a beat after which the sound stays far louder and brighter than after the beats that led up to it
    # (a crash, a slam, a stinger) inside a section. Measured on the sustain 80-400 ms after the beat, so a short
    # clap or snare does not count; a section start that coincides with one only gets stronger.
    high = 10 * np.log10(P[:, 2] + 1e-12)
    if grid is not None:
        beats = [grid[0] + k * grid[1] for k in range(int(len(tot) / FR / grid[1]) + 1)]
        beats = [t for t in beats if t >= grid[0] - 1e-6]
    else:
        beats = list(onsets)
    Hs = np.array([float(seg_mean(high, t + 0.08, t + 0.4)) for t in beats])
    Ts = np.array([float(seg_mean(tot, t + 0.08, t + 0.4)) for t in beats])
    loud = np.percentile(tot, 95) - 30
    imp = []
    for k, t in enumerate(beats):
        if k < 2 or Ts[k] < loud:
            continue
        dh = Hs[k] - float(np.median(Hs[max(0, k - 8):k]))
        dt = Ts[k] - float(np.median(Ts[max(0, k - 8):k]))
        if dh + dt >= 28 and dt >= 3:
            imp.append((dh + dt, t))
    imp.sort(reverse=True)
    kept = []
    for r, t in imp:   # the strongest of a cluster stands for it
        if all(abs(t - u) > beat * 1.5 for u in kept):
            kept.append(t)
        else:
            continue
        if len(kept) > max(3, int(len(rows) / 4)):
            break
        # the same moment as a section start, or the first bar after it (the arrival already marks it)
        near = [h for h in hits if abs(h['t'] - t) <= beat * 1.01 or 0 <= t - h['t'] < blen - beat * 0.5]
        if near:
            for h in near:
                if h['strength'] < 3 and h['label'] not in ('Stop', 'Cut to silence'):
                    h['strength'] = min(3, h['strength'] + 1)
                h['_j'] = h.get('_j', 0) + r
            continue
        if all(abs(t - u) > beat * 1.5 for u in [h['t'] for h in hits]):
            hits.append({'t': round(float(t), 3), 'label': 'Impact', 'strength': 3 if r >= 32 else 2, '_j': r / 4.0})
    if hits:
        # the biggest hit is the loudest arrival: the level just after it, measured the same way for all
        for h in hits:
            if h['strength'] == 3:
                h['_loud'] = float(seg_mean(tot, h['t'] + 0.08, h['t'] + 0.6))
        big = max((h for h in hits if h['strength'] == 3), key=lambda h: (h['_loud'], h['_j']), default=None)
        if big is not None and sum(1 for h in hits if h['strength'] == 3) > 1:
            big['label'] += ' (biggest)'
    hits.sort(key=lambda h: h['t'])
    for h in hits:
        h.pop('_j', None)
        h.pop('_loud', None)
    return hits


# ---------------------------------------------------------------- main

def analyze(path, ff, bpm_hint=None, bpb=4, fps=30, source='auto'):
    np = M.np
    info = M.probe(path, ff)
    x = M.decode_audio(path, ff, SR)
    if len(x) < SR * 2:
        sys.stderr.write('audio too short to analyse (%.2f s)\n' % (len(x) / SR))
        sys.exit(2)
    duration = float(info['duration'] or len(x) / SR)
    F = frame_features(x)
    env = onset_env(F)
    start, end = music_span(F)
    warnings = []

    # tempo: octave from the autocorrelation (with a prior or the hint), precision from folding + fit
    cands = acf_tempi(env)
    def prior(b):
        if bpm_hint:
            return math.exp(-0.5 * (math.log2(b / bpm_hint) / 0.08) ** 2)
        return math.exp(-0.5 * (math.log2(b / 120.0) / 0.9) ** 2)
    scored = sorted(((v * prior(b), b, v) for b, v in cands[:12]), reverse=True)
    if bpm_hint and (not scored or abs(math.log2(scored[0][1] / bpm_hint)) > 0.1):
        bpm0 = float(bpm_hint)
    elif scored:
        bpm0 = pick_level(env, scored[0][1], bpm_hint or 120.0)
    else:
        bpm0 = 120.0
    contrast, bpm1, ph1 = fine_tempo(env, bpm0)
    g = fit_grid(env, 60.0 / bpm1, ph1, end, x)
    period = g['period'] if g['n'] >= 8 and abs(g['period'] * bpm1 / 60.0 - 1) < 0.01 else 60.0 / bpm1
    phase = g['phase'] if g['n'] >= 8 else ph1
    bpm = 60.0 / period

    # tempo alternatives (half, double, 2/3, 3/2) by fold contrast
    times = np.arange(len(env)) / FR
    alts = []
    for mul, lab in ((0.5, 'half'), (2.0, 'double'), (2.0 / 3, 'two-thirds'), (1.5, 'three-halves')):
        b = bpm * mul
        if 40 <= b <= 260:
            alts.append({'bpm': round(b, 3), 'kind': lab, 'contrast': round(fold(env, times, 60.0 / b)[0], 2)})

    # confidence
    # a steady beat needs all three: a sharp folded profile, onsets on most beats, little timing scatter
    c_con = min(1.0, max(0.0, (contrast - 2.0) / 3.0))
    c_cov = min(1.0, max(0.0, (g['coverage'] - 0.4) / 0.4))
    c_jit = math.exp(-(g['jitter'] / 15.0) ** 2) if g['jitter'] < 900 else 0.0
    conf = round((c_con ** 0.35) * (c_cov ** 0.4) * (c_jit ** 0.25), 2)
    level = 'high' if conf >= 0.7 else ('medium' if conf >= 0.45 else 'low')

    # downbeat
    p_db, db_scores = choose_downbeat(F, env, period, phase, bpb, start, end)
    k = int(math.ceil((start - 0.06 - phase) / period))
    while (k % bpb) != p_db:
        k += 1
    offset = phase + k * period
    blen = period * bpb
    db_sorted = sorted(db_scores, reverse=True)
    if len(db_sorted) > 1 and db_sorted[0] - db_sorted[1] < 0.8:
        warnings.append('downbeat is ambiguous (scores %s for beat 1..%d of the bar); check bar 1 by ear' % (db_scores, bpb))

    if source == 'auto':
        source = 'music' if (level != 'low' or bpm_hint) else 'free'
    if source == 'free':
        warnings = [w for w in warnings if not w.startswith('downbeat')]
        blen = 2.0
        offset_f = start
        starts = list(np.arange(offset_f, duration - 0.25, blen))
    else:
        starts = []
        t = offset
        while t < duration - 0.1 * blen:
            starts.append(t)
            t += blen

    onsets = onset_times(F)
    rows = bar_table(F, onsets, starts, blen)
    phrase = 4 if source == 'music' else 1
    # phrase origin: the 4-bar grid with the most novelty (normally bar 1)
    nov4 = novelty(rows, 4)
    origin = 0
    if source == 'music' and len(rows) >= 12:
        sums = [sum(nov4[b] for b in range(1, len(rows)) if (b - o) % 4 == 0) for o in range(4)]
        origin = int(np.argmax(sums))
        if origin != 0:
            warnings.append('phrases start at bar %d, not bar 1 (pickup or odd intro?)' % (origin + 1))
    bounds, nov, stop_bar = segment(rows, phrase=phrase, origin=origin, min_len=4 if source == 'music' else 3)
    secs = describe(rows, bounds, stop_bar, free=source == 'free')
    if source == 'free':  # without phrases, neighbours with the same name are one section
        merged = []
        for s in secs:
            if merged and s['name'].endswith('(cont.)'):
                merged[-1]['b1'] = s['b1']
            else:
                merged.append(s)
        secs = merged

    def t_of_bar(b):
        return starts[b] if b < len(starts) else duration
    stop_t = None
    sections, sec_bars = [], []
    for s in secs:
        a, b = t_of_bar(s['b0']), (t_of_bar(s['b1']) if s['b1'] < len(starts) else duration)
        if s['b1'] >= len(starts) and not s['silent'] and end < duration - 0.3 and end > a + blen:
            b = end  # the music stops before the file ends: end the section at the stop
        sec = {'name': s['name'], 'from': round(a, 3), 'to': round(b, 3), 'energy': s['energy']}
        if s['note']:
            sec['note'] = s['note']
        sections.append(sec)
        if source == 'music':
            sec_bars.append([s['b0'] + 1, s['b1']])
    if sections and sections[-1]['to'] < duration - 0.3 and secs and not secs[-1]['silent']:
        tail = {'name': 'Outro', 'from': sections[-1]['to'], 'to': round(duration, 3), 'energy': 1, 'note': 'tail after the stop'}
        stop_t = sections[-1]['to']
        sections.append(tail)
    hits = find_hits(secs, rows, starts, blen, F, onsets, period, t_of_bar,
                     grid=(offset, period) if source == 'music' else None)
    if stop_t is not None:
        hits.append({'t': round(stop_t, 3), 'label': 'Stop', 'strength': 2})
        hits.sort(key=lambda h: h['t'])

    timing = {'source': source, 'audio': path.replace('\\', '/'), 'duration': round(duration, 3)}
    analysis = {
        'confidence': conf, 'confidenceLevel': level,
        'tempo': {'bpm': round(bpm, 3), 'offset': round(offset, 3), 'bar': round(blen if source == 'music' else period * bpb, 4),
                  'foldContrast': round(contrast, 2), 'beatCoverage': round(g['coverage'], 2),
                  'jitterMs': round(g['jitter'], 1), 'beatsFitted': g['n'], 'downbeatScores': db_scores,
                  'alternatives': alts},
        'musicStart': round(start, 3), 'musicEnd': round(end, 3),
        'fps': fps, 'barSeconds': round(blen, 4), 'barFrames': round(blen * fps, 2),
        'warnings': warnings,
        'sectionBars': [{'name': s['name'], 'bars': b} for s, b in zip(sections, sec_bars)],
        'bars': [{'bar': r['bar'], 't': r['t'], 'energy': round(r['energy'], 1), 'low': round(r['low'], 1),
                  'high': round(r['high'], 1), 'onsets': r['onsets'], 'novelty': round(float(nov[i]), 2)}
                 for i, r in enumerate(rows)],
    }
    if source == 'music':
        timing.update({'bpm': round(bpm, 3), 'offset': round(offset, 3), 'beatsPerBar': bpb})
    else:
        analysis['barSeconds'] = None
        analysis['blockSeconds'] = blen
        analysis['barFrames'] = None
    if level == 'low':
        warnings.append('low beat confidence (%.2f): rubato or no clear beat; use timing.source "free" '
                        '(or pass --bpm-hint N / --source music to force a grid)' % conf)
    timing['sections'] = sections
    timing['hits'] = hits
    timing['analysis'] = analysis
    return timing


def summary(T):
    A = T['analysis']
    tp = A['tempo']
    music = T['source'] == 'music'
    out = []
    out.append('%s  (%.3f s)' % (os.path.basename(T['audio']), T['duration']))
    if music:
        out.append('tempo %.3f BPM   first downbeat (bar 1 beat 1) %.3f s   %d/bar   bar %.4f s = %.2f frames at %g fps'
                   % (T['bpm'], T['offset'], T['beatsPerBar'], A['barSeconds'], A['barFrames'], A['fps']))
    else:
        out.append('source: free (no beat grid). Best tempo guess %.2f BPM, offset %.3f s' % (tp['bpm'], tp['offset']))
    out.append('confidence %.2f (%s): fold contrast %.2f, %d%% of beats have a clear onset, jitter %.1f ms'
               % (A['confidence'], A['confidenceLevel'], tp['foldContrast'], round(100 * tp['beatCoverage']), tp['jitterMs']))
    out.append('alternatives: ' + ', '.join('%s %.2f (contrast %.2f)' % (a['kind'], a['bpm'], a['contrast']) for a in tp['alternatives']))
    out.append('music %.3f - %.3f s' % (A['musicStart'], A['musicEnd']))
    out.append('')
    out.append('sections:')
    sb = {(x['name']): x['bars'] for x in A.get('sectionBars', [])}
    for s in T['sections']:
        bars = ('bars %3d-%-3d ' % tuple(sb[s['name']])) if s['name'] in sb else ('%-13s' % '')
        out.append('  %-18s %s %7.3f - %7.3f s  energy %d  %s' % (s['name'], bars, s['from'], s['to'], s['energy'], s.get('note', '')))
    out.append('hits:')
    for h in T['hits']:
        where = M.barbeat(h['t'], T['bpm'], T['offset'], T['beatsPerBar']) if music else ''
        out.append('  %7.3f s  %-8s %s %s' % (h['t'], where, '*' * h['strength'], h['label']))
    for w in A['warnings']:
        out.append('WARNING: ' + w)
    return '\n'.join(out)


def main():
    M.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('audio')
    ap.add_argument('--out', help='write the timing object (board.json "timing") here')
    ap.add_argument('--json', help='write the full report (same object) here')
    ap.add_argument('--bpm-hint', type=float, default=None, help='expected tempo; picks the octave and forces a grid')
    ap.add_argument('--beats-per-bar', type=int, default=4)
    ap.add_argument('--fps', type=float, default=30, help='film frame rate, for bar lengths in frames')
    ap.add_argument('--source', choices=['auto', 'music', 'free'], default='auto')
    M.add_ffmpeg_arg(ap)
    a = ap.parse_args()
    M.need_numpy()
    ff = M.find_ffmpeg(a.ffmpeg, near=[a.audio])
    t0 = time.time()
    T = analyze(a.audio, ff, a.bpm_hint, a.beats_per_bar, a.fps, a.source)
    T['analysis']['seconds'] = round(time.time() - t0, 2)
    if a.out:   # "audio" relative to the timing file's folder: the board folder when it is written there
        try:
            T['audio'] = os.path.relpath(os.path.abspath(a.audio), os.path.dirname(os.path.abspath(a.out))).replace(os.sep, '/')
        except ValueError:   # another drive on Windows
            T['audio'] = os.path.abspath(a.audio).replace(os.sep, '/')
    print(summary(T))
    for p in (a.out, a.json):
        if p:
            M.write_json(p, T)
            print('wrote ' + p)


if __name__ == '__main__':
    main()
