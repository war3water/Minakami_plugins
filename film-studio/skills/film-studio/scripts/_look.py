"""Measures of a film's look and movement, used by analyze_reference.py (the reference and the comparison).

Everything here works on numpy arrays; decoding is the caller's job.
  camera     global motion between frames by phase correlation (whole frame and quadrants: pan, tilt, zoom)
  gradual    transitions that take several frames (dissolve, fade through black or white, wipe or push)
  look       tone, colour grade, texture, frame and layout, from a sample of full frames
  compare    a reference's analysis against another film's, measure by measure, with a hint for each gap
The thresholds are calibrated on test clips with known content (see the test notes in analyze_reference.py).
They describe; they do not judge: a measure "off" is a thing to look at, not a failure.
"""
import math

import numpy as np

# ---------------------------------------------------------------- colour helpers


def to_hex(c):
    return '#%02x%02x%02x' % tuple(int(max(0, min(255, round(v)))) for v in c)


def hex_rgb(h):
    h = h.lstrip('#')
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def lab(rgb255):
    """sRGB (0..255, any shape ending in 3) to CIE Lab (D65)."""
    c = np.asarray(rgb255, np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116.0)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def delta_e(a_hex, b_hex):
    return float(np.linalg.norm(lab(hex_rgb(a_hex)) - lab(hex_rgb(b_hex))))


def hue_name(hx):
    """A plain colour word for a hex: 'near black', 'warm grey', 'teal', 'orange'..."""
    r, g, b = [v / 255.0 for v in hex_rgb(hx)]
    mx, mn = max(r, g, b), min(r, g, b)
    light = (mx + mn) / 2
    sat = 0 if mx == mn else (mx - mn) / (1 - abs(2 * light - 1) + 1e-9)
    if light < 0.08:
        return 'near black'
    if light > 0.94 and sat < 0.5:
        return 'near white'
    if sat < 0.12 or mx - mn < 0.06:
        warm = r - b
        return ('warm ' if warm > 0.025 else 'cool ' if warm < -0.025 else '') + ('dark grey' if light < 0.35 else 'light grey' if light > 0.7 else 'grey')
    h = 0.0
    if mx == r:
        h = ((g - b) / (mx - mn)) % 6
    elif mx == g:
        h = (b - r) / (mx - mn) + 2
    else:
        h = (r - g) / (mx - mn) + 4
    h *= 60
    names = [(15, 'red'), (40, 'orange'), (65, 'yellow'), (90, 'lime'), (150, 'green'), (190, 'teal'),
             (215, 'cyan blue'), (255, 'blue'), (285, 'violet'), (330, 'magenta'), (360, 'red')]
    name = next(n for lim, n in names if h < lim)
    if name == 'orange' and light < 0.35:
        name = 'brown'
    tone = 'dark ' if light < 0.3 else 'pale ' if light > 0.78 else ''
    return tone + ('muted ' if sat < 0.3 else '') + name


# ---------------------------------------------------------------- camera: phase correlation

_WIN = {}


def _win(h, w):
    k = (h, w)
    if k not in _WIN:
        _WIN[k] = np.outer(np.hanning(h), np.hanning(w)).astype(np.float32)
    return _WIN[k]


def _sub(m1, c, p1):
    d = m1 - 2 * c + p1
    return 0.5 * (m1 - p1) / d if abs(d) > 1e-12 else 0.0


def shift(a, b):
    """Translation (dx, dy) in pixels that carries the content of a onto b, and the peak height (0..1, 1 =
    the same picture moved). Low peaks (under about 0.15) mean the change is not a rigid move."""
    h, w = a.shape
    win = _win(h, w)
    A = np.fft.rfft2((a - a.mean()) * win)
    B = np.fft.rfft2((b - b.mean()) * win)
    R = B * np.conj(A)
    mag = np.abs(R)
    if mag.max() < 1e-6:
        return 0.0, 0.0, 0.0
    R /= mag + 1e-9 * mag.max()
    r = np.fft.irfft2(R, s=(h, w))
    i = int(np.argmax(r))
    y, x = divmod(i, w)
    dy = y + _sub(r[(y - 1) % h, x], r[y, x], r[(y + 1) % h, x])
    dx = x + _sub(r[y, (x - 1) % w], r[y, x], r[y, (x + 1) % w])
    if dy > h / 2:
        dy -= h
    if dx > w / 2:
        dx -= w
    return float(dx), float(dy), float(r[y, x])


def camera_step(a, b):
    """Motion between two grey frames (float arrays, same size): content shift as a fraction of the frame
    (dx, dy), zoom per frame (s > 0: content grows, the camera pushes in) and confidence."""
    h, w = a.shape
    if float(np.abs(b - a).mean()) < 0.4:          # nothing moved
        return 0.0, 0.0, 0.0, 1.0
    dx, dy, pk = shift(a, b)
    h2, w2 = h // 2, w // 2
    q = {}
    for name, ys, xs in (('tl', slice(0, h2), slice(0, w2)), ('tr', slice(0, h2), slice(w2, 2 * w2)),
                         ('bl', slice(h2, 2 * h2), slice(0, w2)), ('br', slice(h2, 2 * h2), slice(w2, 2 * w2))):
        q[name] = shift(a[ys, xs], b[ys, xs])
    qconf = min(v[2] for v in q.values())
    s = 0.0
    if qconf > 0.12:
        sx = ((q['tr'][0] + q['br'][0]) - (q['tl'][0] + q['bl'][0])) / 2.0 / w2
        sy = ((q['bl'][1] + q['br'][1]) - (q['tl'][1] + q['tr'][1])) / 2.0 / h2
        s = (sx + sy) / 2.0
        mx = np.mean([v[0] for v in q.values()])
        my = np.mean([v[1] for v in q.values()])
        if pk < 0.2:                               # a zoom smears the whole-frame peak: use the quadrants
            dx, dy, pk = mx, my, qconf
    return dx / w, dy / h, s, min(pk, 1.0)


def camera_label(steps, motion, fps):
    """Name a shot's camera from its per-frame steps [(dx, dy, s, conf)] and its content motion (0..1)."""
    if not steps:
        return 'static'
    arr = np.array(steps, np.float64)
    good = arr[arr[:, 3] >= 0.15]
    if len(good) < 0.5 * len(arr):
        return 'animated' if motion > 0.05 else 'static'
    tx, ty = good[:, 0].sum() * len(arr) / len(good), good[:, 1].sum() * len(arr) / len(good)
    zoom = float(np.prod(1 + good[:, 2]) ** (len(arr) / len(good)) - 1)
    pan = math.hypot(tx, ty)
    k = max(3, int(round(fps / 6)))
    jit = 0.0
    if len(good) > k + 2:
        dxs = good[:, 0] * 160
        sm = np.convolve(dxs, np.ones(k) / k, mode='same')
        jit = float(np.std((dxs - sm)[k:-k])) if len(dxs) > 2 * k else 0.0
    if abs(zoom) >= 0.04 and abs(zoom) >= pan * 0.8:
        return 'push in' if zoom > 0 else 'pull out'
    if pan >= 0.05:
        if abs(tx) >= abs(ty):
            return 'pan right' if tx < 0 else 'pan left'      # content moving left: the camera turns right
        return 'tilt up' if ty > 0 else 'tilt down'
    if jit >= 0.25:
        return 'handheld'
    if pan >= 0.015 or abs(zoom) >= 0.015:
        return 'drift'
    return 'static'


# ---------------------------------------------------------------- transitions over several frames

def _hist(fr):
    q = (fr >> 6).astype(np.int32)
    idx = q[..., 0] * 16 + q[..., 1] * 4 + q[..., 2]
    h = np.bincount(idx.ravel(), minlength=64).astype(np.float32)
    return h / h.sum()


def _dist(a, b):
    hd = np.abs(_hist(a) - _hist(b)).sum() / 2.0
    px = np.abs(a.astype(np.float32).mean(2) - b.astype(np.float32).mean(2)).mean() / 255.0
    return 0.5 * hd + 0.5 * min(1.0, px * 2.5)


def _fades(lum, fps):
    """Dips through black or white: (darkest or brightest frame, first, last) where the picture ramps to near
    black (or white) and back within about 1.5 s."""
    n, out = len(lum), []
    lim = int(round(1.5 * fps))
    for kind, sgn, edge in (('black', 1, 0.05), ('white', -1, 0.92)):
        v = sgn * lum
        i = 1
        while i < n - 1:
            if (lum[i] < edge if sgn > 0 else lum[i] > edge):
                j = i
                while j + 1 < n and (lum[j + 1] < edge if sgn > 0 else lum[j + 1] > edge):
                    j += 1
                a = i
                while a > 0 and i - a < lim and v[a - 1] > v[a] + 0.004:
                    a -= 1
                b = j
                while b < n - 1 and b - j < lim and v[b + 1] > v[b] + 0.004:
                    b += 1
                ra, rb = sgn * (lum[a] - lum[i]), sgn * (lum[b] - lum[j])
                if a < i and b > j and min(ra, rb) > 0.08 and j - i < fps:   # ramps both ways, not a black shot
                    out.append(((i + j) // 2, a, b))
                i = j + 1
            else:
                i += 1
    return out


def _real_cut(score, c, i, k):
    """A hard cut stands well above the changes around it; a step inside a dissolve does not."""
    nb = np.concatenate([score[max(1, i - k):c - 1], score[c + 2:i + k + 1]])
    return len(nb) == 0 or score[c] > 3.0 * float(np.median(nb)) + 0.03


def find_gradual(frames, pix, cuts, fps, min_shot=0.25, score=None):
    """Shot changes that take several frames: dissolves and wipes up to about a second, and dips through black
    or white. frames (n, h, w, 3) uint8, pix the per-frame mean change (0..1), cuts the hard cuts already
    found. Returns ([(mid, first, last)], cuts) with the hard cuts that were steps inside a gradual change
    removed.

    A dissolve or wipe: the pictures either side of it differ a lot, the change is spread over many frames
    (a hard cut puts most of it in one frame), and the difference across the same span a little earlier and
    a little later is small (a camera move or an animation keeps changing the picture throughout)."""
    n = len(frames)
    g = frames.astype(np.float32).mean(axis=3) / 255.0
    lum = g.mean(axis=(1, 2))
    found = _fades(lum, fps)
    minf = max(1, int(round(min_shot * fps)))
    for sec in (0.25, 0.5):
        k = max(3, int(round(sec * fps)))
        if n < 6 * k + 2:
            continue
        D = np.zeros(n, np.float32)
        for i in range(k, n - k):
            D[i] = _dist(frames[i - k], frames[i + k])
        for i in range(3 * k, n - 3 * k):
            if D[i] < 0.2 or D[i] < D[i - k:i + k + 1].max():
                continue
            seg = pix[i - k + 1:i + k + 1]
            if seg.sum() < 0.04 or seg.sum() < 3.0 * seg.max():    # change concentrated in a frame or two: a cut
                continue
            if max(D[i - 2 * k], D[i + 2 * k]) > 0.5 * D[i]:           # it keeps changing: a move, not a transition
                continue
            if score is not None and any(_real_cut(score, c, i, k) for c in cuts if i - k < c <= i + k):
                continue                                               # a hard cut next to a camera move
            A, B = g[i - 2 * k], g[i + 2 * k]
            d = A - B
            dd = float((d * d).sum()) or 1e-6
            al = np.array([float(((g[j] - B) * d).sum() / dd) for j in range(i - 2 * k, i + 2 * k + 1)])
            c = 2 * k
            lo = c
            while lo > 0 and al[lo - 1] < 0.9:
                lo -= 1
            hi = c
            while hi < len(al) - 1 and al[hi + 1] > 0.1:
                hi += 1
            f0, f1 = i - 2 * k + lo, i - 2 * k + hi
            if f1 - f0 < 2:
                continue
            mid = (f0 + f1 + 1) // 2
            if any(not (f1 < x0 - minf or f0 > x1 + minf) for _, x0, x1 in found):
                continue
            found.append((mid, f0, f1))
    found.sort()
    keep = [c for c in cuts if not any(f0 - 1 <= c <= f1 + 1 for _, f0, f1 in found)]
    found = [x for x in found if not any(abs(x[0] - c) < minf for c in keep)]
    return found, keep


def classify_transition(frames, a, b, fps):
    """Name a change from frame a (last of the old shot) to frame b (first of the new one, a+1 for a hard cut)."""
    n = len(frames)
    g = frames.astype(np.float32).mean(axis=3) / 255.0
    lum = g.mean(axis=(1, 2))
    pad = max(2, int(round(0.1 * fps)))
    A, B = max(0, a - 1), min(n - 1, b + 1)
    span = range(a, b + 1)
    ends_lo = min(lum[max(0, A - pad)], lum[min(n - 1, B + pad)])
    ends_hi = max(lum[max(0, A - pad)], lum[min(n - 1, B + pad)])
    win = lum[max(0, a - pad):min(n, b + pad + 1)]
    if win.min() < 0.05 and ends_lo > 0.1 and win.min() < 0.5 * ends_lo:
        return 'fade black' if b - a > 2 else 'dip black'
    if win.max() > 0.9 and win.max() > ends_hi + 0.2:
        return 'fade white' if b - a > 3 else 'flash'
    if b - a <= 1:
        return 'cut'
    # dissolve or wipe: in each cell of an 8 x 4 grid, how far the picture has gone from the old shot to the new
    # (1 = still the old, 0 = already the new). A dissolve moves every cell together; a wipe or push sweeps
    # across, so the cells differ in an order along one axis. Per cell, so camera moves in the shots matter less.
    fa, fb = g[A], g[B]
    h, w = fa.shape
    gy, gx = 4, 8
    cy, cx = h // gy, w // gx

    def cells(x):
        return x[:cy * gy, :cx * gx].reshape(gy, cy, gx, cx)
    dA = cells(fa - fb)
    den = (dA * dA).sum(axis=(1, 3))
    use = den > 0.02 * cy * cx * 0.01
    if use.sum() < 8:
        return 'gradual'
    L0 = len(span)
    mids = [t for j, t in enumerate(span) if 0.2 * L0 <= j <= 0.8 * L0] or list(span)
    spreads, colgrad, rowgrad = [], [], []
    for t in mids:
        al = ((cells(g[t] - fb) * dA).sum(axis=(1, 3)) / np.maximum(den, 1e-9)).clip(-0.2, 1.2)
        al = np.where(use, al, np.nan)
        spreads.append(float(np.nanstd(al)))
        col = np.nanmean(al, axis=0)
        row = np.nanmean(al, axis=1)
        colgrad.append(float(np.nanmax(col) - np.nanmin(col)) * (1 if np.nanargmin(col) > np.nanargmax(col) else -1))
        rowgrad.append(float(np.nanmax(row) - np.nanmin(row)) * (1 if np.nanargmin(row) > np.nanargmax(row) else -1))
    cg, rg = float(np.median(colgrad)), float(np.median(rowgrad))
    if max(abs(cg), abs(rg)) > 0.5:
        if abs(cg) >= abs(rg):
            return 'wipe or push ' + ('←' if cg > 0 else '→')     # new picture on the left first: it moves right
        return 'wipe or push ' + ('↑' if rg > 0 else '↓')
    if float(np.median(spreads)) < 0.3:                            # moving shots either side blur this a little
        return 'dissolve'
    return 'gradual'
    res, alphas = [], []
    for t in span:
        f = g[t]
        al = float(((f - fb) * (fa - fb)).sum() / dd)
        r = f - (al * fa + (1 - al) * fb)
        res.append(math.sqrt(float((r * r).sum()) / dd))
        alphas.append(al)
    mid = [r for r, al in zip(res, alphas) if 0.15 < al < 0.85]
    if mid and float(np.median(mid)) < 0.3 and alphas[0] > alphas[-1]:
        return 'dissolve'
    # wipe or push: the part that already looks like the new shot grows from one side
    big = np.abs(d) > 0.06
    if big.mean() > 0.2:
        prof_x, prof_y = [], []
        for t in span:
            nb = (np.abs(g[t] - fb) < np.abs(g[t] - fa)) & big
            cnt_c = big.sum(axis=0).clip(1)
            cnt_r = big.sum(axis=1).clip(1)
            prof_x.append(nb.sum(axis=0) / cnt_c)
            prof_y.append(nb.sum(axis=1) / cnt_r)

        def stepness(profs):
            pos, fit = [], []
            for p in profs:
                m = float(p.mean())
                L = len(p)
                k = int(round(m * L))
                s1 = np.r_[np.ones(k), np.zeros(L - k)]
                s2 = s1[::-1]
                e1, e2 = np.abs(p - s1).mean(), np.abs(p - s2).mean()
                fit.append(1 - min(e1, e2))
                pos.append((m, 1 if e1 <= e2 else -1))
            ms = [p[0] for p in pos]
            side = np.sign(sum(p[1] for p in pos if 0.1 < p[0] < 0.9) or 1)
            mono = all(y >= x - 0.05 for x, y in zip(ms, ms[1:]))
            return float(np.mean(fit)), mono, side
        fx, mx, sx = stepness(prof_x)
        fy, my, sy = stepness(prof_y)
        if max(fx, fy) > 0.8:
            if fx >= fy and mx:
                return 'wipe or push ' + ('→' if sx > 0 else '←')
            if my:
                return 'wipe or push ' + ('↓' if sy > 0 else '↑')
    return 'gradual'


# ---------------------------------------------------------------- the look of a sample of frames

def _box3(y):
    p = np.pad(y, 1, mode='edge')
    return (p[:-2, :-2] + p[:-2, 1:-1] + p[:-2, 2:] + p[1:-1, :-2] + p[1:-1, 1:-1] + p[1:-1, 2:]
            + p[2:, :-2] + p[2:, 1:-1] + p[2:, 2:]) / 9.0


def letterbox(frames):
    """Bars that are black on (nearly) every sampled frame: (top, bottom, left, right) as fractions."""
    if not len(frames):
        return (0.0, 0.0, 0.0, 0.0)
    Y = np.stack([f.astype(np.float32).mean(axis=2) / 255.0 for f in frames])
    rows = (Y.max(axis=2) < 0.07).mean(axis=0) >= 0.9      # a row dark across the whole width on 90% of frames
    cols = (Y.max(axis=1) < 0.07).mean(axis=0) >= 0.9
    H, W = Y.shape[1], Y.shape[2]

    def run(mask):
        k = 0
        while k < len(mask) and mask[k]:
            k += 1
        return k
    t, b = run(rows), run(rows[::-1])
    l, r = run(cols), run(cols[::-1])
    if t + b >= H * 0.9 or l + r >= W * 0.9:     # a black film, not bars
        return (0.0, 0.0, 0.0, 0.0)
    return (t / H, b / H, l / W, r / W)


def measure_look(frames):
    """Tone, colour, texture, frame and layout of a list of RGB uint8 frames (full width, about 960 px)."""
    bars = letterbox(frames)
    H, W = frames[0].shape[:2]
    t0, b0 = int(round(bars[0] * H)), H - int(round(bars[1] * H))
    l0, r0 = int(round(bars[2] * W)), W - int(round(bars[3] * W))
    lum_s, std_s, sat_s, cf_s, warm_s, tint_s, mono_s = [], [], [], [], [], [], []
    sh_px, hi_px, grain_s, detail_s, flat_s, vig_s, grid_s, ncol_s = [], [], [], [], [], [], [], []
    for f in frames:
        f = f[t0:b0, l0:r0].astype(np.float32) / 255.0
        R, G, Bc = f[..., 0], f[..., 1], f[..., 2]
        Y = 0.2126 * R + 0.7152 * G + 0.0722 * Bc
        lum_s.append(Y[::2, ::2].ravel())
        std_s.append(float(Y.std()))
        mx, mn = f.max(axis=2), f.min(axis=2)
        chroma = mx - mn
        sat = np.where(mx > 0.06, chroma / np.maximum(mx, 1e-6), 0)
        sat_s.append(float(sat.mean()))
        mono_s.append(float((chroma < 0.05).mean()))
        rg = (R - G) * 255
        yb = (0.5 * (R + G) - Bc) * 255
        cf_s.append(float(math.sqrt(rg.std() ** 2 + yb.std() ** 2) + 0.3 * math.sqrt(rg.mean() ** 2 + yb.mean() ** 2)))
        mids = (Y > 0.15) & (Y < 0.97)   # everything with colour to judge, paper included; not the clipped whites
        if mids.mean() > 0.05:
            warm_s.append(float((R - Bc)[mids].mean()))
            tint_s.append(float((G - (R + Bc) / 2)[mids].mean()))
        sp = f[Y < 0.2]
        hp = f[Y > 0.75]
        if len(sp) > 0.02 * Y.size:
            sh_px.append(sp[::max(1, len(sp) // 3000)])
        if len(hp) > 0.02 * Y.size:
            hi_px.append(hp[::max(1, len(hp) // 3000)])
        # texture: what a 3x3 blur takes away where the picture is otherwise flat
        bl = _box3(Y)
        gy, gx = np.gradient(bl)
        gm = np.hypot(gx, gy)
        resid = Y - bl
        flat = gm < 0.004
        if flat.mean() > 0.02:
            grain_s.append(float(1.4826 * np.median(np.abs(resid[flat] - np.median(resid[flat]))) * 255))
        flat_s.append(float(flat.mean()))
        gy2, gx2 = np.gradient(Y)
        e = np.hypot(gx2, gy2)
        detail_s.append(float((e > 0.06).mean()))
        q = (f[::2, ::2] * 15.99).astype(np.int32)
        idx = (q[..., 0] * 256 + q[..., 1] * 16 + q[..., 2]).ravel()
        cnt = np.sort(np.bincount(idx, minlength=4096))[::-1]
        ncol_s.append(int(np.searchsorted(np.cumsum(cnt), 0.8 * idx.size) + 1))
        h, w = Y.shape
        cy, cx = int(h * 0.12), int(w * 0.12)
        corners = np.concatenate([Y[:cy, :cx].ravel(), Y[:cy, -cx:].ravel(), Y[-cy:, :cx].ravel(), Y[-cy:, -cx:].ravel()])
        centre = Y[int(h * 0.35):int(h * 0.65), int(w * 0.35):int(w * 0.65)]
        if centre.mean() > 0.08:
            vig_s.append(float(corners.mean() / centre.mean()))
        g = np.zeros((3, 3))
        for i in range(3):
            for j in range(3):
                g[i, j] = e[i * h // 3:(i + 1) * h // 3, j * w // 3:(j + 1) * w // 3].sum()
        if g.sum() > 0:
            grid_s.append(g / g.sum())
    lum = np.concatenate(lum_s)
    black, mid, white = [float(np.percentile(lum, p)) for p in (2, 50, 98)]
    out = {}
    if any(bars):
        aw, ah = (r0 - l0), (b0 - t0)
        out['frame'] = {'bars': [round(v, 3) for v in bars], 'aspect': '%.2f:1' % (aw * 1.0 / ah)}
    contrast = float(np.mean(std_s))
    out['tone'] = {'black': round(black, 3), 'mid': round(mid, 3), 'white': round(white, 3),
                   'contrast': round(contrast, 3),
                   'key': 'low' if mid < 0.25 else 'high' if mid > 0.6 else 'mid'}
    col = {'saturation': round(float(np.mean(sat_s)), 3), 'colourfulness': round(float(np.mean(cf_s)), 1),
           'mono': round(float(np.mean(mono_s)), 2)}
    if warm_s:
        col['warmth'] = round(float(np.mean(warm_s)), 3)
        col['tint'] = round(float(np.mean(tint_s)), 3)
    if sh_px:
        col['shadows'] = to_hex(np.concatenate(sh_px).mean(axis=0) * 255)
    if hi_px:
        col['highlights'] = to_hex(np.concatenate(hi_px).mean(axis=0) * 255)
    out['color'] = col
    flat_share = float(np.mean(flat_s))
    ncol = float(np.median(ncol_s))
    # few colours carry the picture: drawn or designed, even under a paper or grain texture; many colours and
    # few flat areas: filmed or rendered with light
    if ncol <= 16 or (flat_share > 0.55 and ncol < 60):
        rendering = 'flat graphic'
    elif flat_share < 0.3 and ncol > 60:
        rendering = 'photographic'
    else:
        rendering = 'mixed'
    out['texture'] = {'grain': round(float(np.median(grain_s)), 2) if grain_s else None,
                      'detail': round(float(np.mean(detail_s)), 3), 'flat': round(flat_share, 2),
                      'colours80': int(ncol), 'rendering': rendering}
    if vig_s:
        v = np.array(vig_s)
        out['vignette'] = round(float(np.median(v)), 2)
    if grid_s:
        G = np.mean(grid_s, axis=0)
        ys, xs = np.mgrid[0:3, 0:3]
        mass = [float((G * (xs + 0.5)).sum() / 3), float((G * (ys + 0.5)).sum() / 3)]
        out['layout'] = {'grid': [round(float(v), 3) for v in G.ravel()], 'mass': [round(m, 2) for m in mass],
                         'centre': round(float(G[1, 1]), 3)}
    return out


def look_words(look):
    """One line per part of the look, in words a reader can check against the stills."""
    lines = []
    t = look.get('tone') or {}
    if t:
        bk = 'crushed' if t['black'] < 0.02 else 'deep' if t['black'] < 0.06 else 'lifted' if t['black'] > 0.12 else 'soft'
        wh = 'clipped' if t['white'] > 0.97 else 'bright' if t['white'] > 0.85 else 'held down' if t['white'] < 0.7 else 'soft'
        ct = 'high' if t['contrast'] > 0.26 else 'low' if t['contrast'] < 0.14 else 'medium'
        lines.append('tone: %s key; blacks %.2f (%s), whites %.2f (%s), contrast %.2f (%s)'
                     % (t['key'], t['black'], bk, t['white'], wh, t['contrast'], ct))
    c = look.get('color') or {}
    if c:
        cf = c['colourfulness']
        cw = 'not colourful' if cf < 15 else 'slightly colourful' if cf < 33 else 'moderately colourful' if cf < 45 else 'quite colourful' if cf < 59 else 'highly colourful'
        s = 'colour: saturation %.2f, colourfulness %.0f (%s), %d%% near grey' % (c['saturation'], cf, cw, round(c['mono'] * 100))
        if 'warmth' in c:
            w = c['warmth']
            s += ', %s (%+.3f)' % ('warm' if w > 0.03 else 'cool' if w < -0.03 else 'neutral', w)
        if c.get('shadows'):
            s += '; shadows %s (%s)' % (c['shadows'], hue_name(c['shadows']))
        if c.get('highlights'):
            s += ', highlights %s (%s)' % (c['highlights'], hue_name(c['highlights']))
        lines.append(s)
    x = look.get('texture') or {}
    if x:
        gr = x.get('grain')
        gw = '' if gr is None else ' (%s)' % ('clean' if gr < 0.8 else 'fine grain' if gr < 2.0 else 'visible grain' if gr < 4 else 'heavy grain')
        lines.append('texture: %s; grain %s%s, detail %.3f, %d%% flat areas, 80%% of pixels in %d colours'
                     % (x['rendering'], 'n/a' if gr is None else '%.2f' % gr, gw, x['detail'], round(x['flat'] * 100), x['colours80']))
    fr = look.get('frame')
    v = look.get('vignette')
    lines.append('frame: %s%s' % ('letterboxed to ' + fr['aspect'] if fr else 'full frame',
                                  '' if v is None else '; corners at %d%% of the centre\'s brightness%s'
                                  % (round(v * 100), ' (vignette or dark surround)' if v < 0.75 else '')))
    ly = look.get('layout')
    if ly:
        mx, my = ly['mass']
        side = 'left' if mx < 0.44 else 'right' if mx > 0.56 else 'centre'
        vert = 'high' if my < 0.44 else 'low' if my > 0.56 else 'middle'
        lines.append('layout: detail weighted %s/%s (x %.2f, y %.2f); centre third holds %d%%'
                     % (side, vert, mx, my, round(ly['centre'] * 100)))
    return lines


# ---------------------------------------------------------------- compare two analyses

def _mix(d):
    tot = float(sum(d.values())) or 1.0
    return {k: v / tot for k, v in d.items()}


def compare(ref, ours):
    """Rows (what, ref, ours, close, hint) comparing two analysis objects from analyze_reference.py."""
    rows = []

    def add(what, r, o, close, hint=''):
        rows.append({'what': what, 'ref': r, 'ours': o, 'close': bool(close), 'hint': '' if close else hint})

    rs, os_ = ref.get('stats') or {}, ours.get('stats') or {}
    if rs.get('median') and os_.get('median'):
        if rs.get('bpm') and os_.get('bpm'):
            rb, ob = rs['median'] * rs['bpm'] / 60.0, os_['median'] * os_['bpm'] / 60.0
            add('median shot', '%.1f beats' % rb, '%.1f beats' % ob, 0.67 <= ob / rb <= 1.5,
                'cut %s' % ('more often' if ob > rb else 'less often'))
        else:
            add('median shot', '%.2f s' % rs['median'], '%.2f s' % os_['median'], 0.67 <= os_['median'] / rs['median'] <= 1.5,
                'cut %s' % ('more often' if os_['median'] > rs['median'] else 'less often'))
    if rs.get('cv') is not None and os_.get('cv') is not None:
        add('shot length variety', '%.2f' % rs['cv'], '%.2f' % os_['cv'], abs(rs['cv'] - os_['cv']) <= 0.3,
            'vary the shot lengths %s' % ('more' if os_['cv'] < rs['cv'] else 'less'))
    rn, on_ = rs.get('nearBeat', rs.get('onBeat')), os_.get('nearBeat', os_.get('onBeat'))
    if rn is not None and on_ is not None:
        add('cuts near a beat', '%d%%' % round(rn * 100), '%d%%' % round(on_ * 100), abs(rn - on_) <= 0.2,
            'put %s cuts on beats' % ('more' if on_ < rn else 'fewer'))
    if rs.get('beatLead') is not None and os_.get('beatLead') is not None:
        rl, ol = rs['beatLead'], os_['beatLead']
        add('cut timing', '%+.1f frames' % rl, '%+.1f frames' % ol, abs(rl - ol) <= 1,
            'cut about %.0f frame%s %s (beatcheck --lead %d)' % (abs(rl - ol), '' if round(abs(rl - ol)) == 1 else 's',
                                                               'earlier' if ol > rl else 'later', max(0, -round(rl))))
    rsh, osh = ref.get('shots') or [], ours.get('shots') or []
    if rsh and osh:
        rm = float(np.mean([s.get('motion') or 0 for s in rsh]))
        om = float(np.mean([s.get('motion') or 0 for s in osh]))
        add('movement in the picture', '%.2f' % rm, '%.2f' % om, abs(rm - om) <= max(0.06, 0.35 * rm),
            'move %s' % ('more' if om < rm else 'less'))
    rl, ol = ref.get('look') or {}, ours.get('look') or {}
    rt, ot = rl.get('transitions') or {}, ol.get('transitions') or {}
    if rt and ot:
        rmx, omx = _mix(rt), _mix(ot)
        rtop = max(rmx, key=rmx.get)
        otop = max(omx, key=omx.get)
        diff = 0.5 * sum(abs(rmx.get(k, 0) - omx.get(k, 0)) for k in set(rmx) | set(omx))
        fmt = lambda m: ', '.join('%s %d%%' % (k, round(v * 100)) for k, v in sorted(m.items(), key=lambda kv: -kv[1])[:3])
        add('transitions', fmt(rmx), fmt(omx), rtop == otop and diff <= 0.3,
            'use more %s' % ', '.join(k for k in rmx if rmx[k] > omx.get(k, 0) + 0.1) or 'match the transition mix')
    rc, oc = rl.get('camera') or {}, ol.get('camera') or {}
    if rc and oc:
        rmx, omx = _mix(rc), _mix(oc)
        diff = 0.5 * sum(abs(rmx.get(k, 0) - omx.get(k, 0)) for k in set(rmx) | set(omx))
        fmt = lambda m: ', '.join('%s %d%%' % (k, round(v * 100)) for k, v in sorted(m.items(), key=lambda kv: -kv[1])[:3])
        add('camera', fmt(rmx), fmt(omx), diff <= 0.35,
            'more %s' % ', '.join(k for k in rmx if rmx[k] > omx.get(k, 0) + 0.15) or 'match the camera moves')
    a, b = rl.get('tone') or {}, ol.get('tone') or {}
    if a and b:
        add('blacks', '%.2f' % a['black'], '%.2f' % b['black'], abs(a['black'] - b['black']) <= 0.04,
            'lift the blacks' if b['black'] < a['black'] else 'deepen the blacks')
        add('whites', '%.2f' % a['white'], '%.2f' % b['white'], abs(a['white'] - b['white']) <= 0.06,
            'brighter highlights' if b['white'] < a['white'] else 'hold the highlights down')
        add('midtones', '%.2f' % a['mid'], '%.2f' % b['mid'], abs(a['mid'] - b['mid']) <= 0.08,
            'brighter overall' if b['mid'] < a['mid'] else 'darker overall')
        add('contrast', '%.2f' % a['contrast'], '%.2f' % b['contrast'], abs(a['contrast'] - b['contrast']) <= 0.04,
            'more contrast' if b['contrast'] < a['contrast'] else 'less contrast')
    a, b = rl.get('color') or {}, ol.get('color') or {}
    if a and b:
        add('saturation', '%.2f' % a['saturation'], '%.2f' % b['saturation'], abs(a['saturation'] - b['saturation']) <= 0.08,
            'more saturated' if b['saturation'] < a['saturation'] else 'less saturated')
        add('colourfulness', '%.0f' % a['colourfulness'], '%.0f' % b['colourfulness'],
            abs(a['colourfulness'] - b['colourfulness']) <= 12, 'more colour variety' if b['colourfulness'] < a['colourfulness'] else 'fewer, quieter colours')
        if 'warmth' in a and 'warmth' in b:
            add('warmth', '%+.3f' % a['warmth'], '%+.3f' % b['warmth'], abs(a['warmth'] - b['warmth']) <= 0.04,
                'warm the grade (more red, less blue, the paper or whites too)' if b['warmth'] < a['warmth']
                else 'cool the grade (less red, more blue)')
        for key, word in (('shadows', 'shadow colour'), ('highlights', 'highlight colour')):
            if a.get(key) and b.get(key):
                de = delta_e(a[key], b[key])
                add(word, '%s %s' % (a[key], hue_name(a[key])), '%s %s' % (b[key], hue_name(b[key])), de <= 12,
                    'move toward %s (ΔE %.0f)' % (hue_name(a[key]), de))
    rp, op = ref.get('palette') or [], ours.get('palette') or []
    if rp and op:
        des = [min(delta_e(c, d) for d in op) for c in rp[:5]]
        add('palette', ' '.join(rp[:5]), ' '.join(op[:5]), float(np.mean(des)) <= 15,
            'missing %s' % ', '.join('%s (%s)' % (c, hue_name(c)) for c, d in zip(rp[:5], des) if d > 15))
    a, b = rl.get('texture') or {}, ol.get('texture') or {}
    if a and b:
        if a.get('grain') is not None and b.get('grain') is not None:
            add('grain', '%.2f' % a['grain'], '%.2f' % b['grain'], abs(a['grain'] - b['grain']) <= max(0.5, 0.35 * a['grain']),
                'add grain' if b['grain'] < a['grain'] else 'less grain')
        add('rendering', a['rendering'], b['rendering'], a['rendering'] == b['rendering'] or abs(a['flat'] - b['flat']) <= 0.2,
            'flatter, fewer colours' if b['flat'] < a['flat'] else 'more texture and tonal range')
        add('detail', '%.3f' % a['detail'], '%.3f' % b['detail'], abs(a['detail'] - b['detail']) <= max(0.02, 0.4 * a['detail']),
            'busier pictures' if b['detail'] < a['detail'] else 'simpler pictures, more empty space')
    if rl.get('vignette') is not None and ol.get('vignette') is not None:
        add('corners vs centre', '%d%%' % round(rl['vignette'] * 100), '%d%%' % round(ol['vignette'] * 100),
            abs(rl['vignette'] - ol['vignette']) <= 0.15, 'darker corners' if ol['vignette'] > rl['vignette'] else 'lighter corners')
    ra, oa = (rl.get('frame') or {}).get('aspect'), (ol.get('frame') or {}).get('aspect')
    if ra or oa:
        add('frame', ra or 'full frame', oa or 'full frame', ra == oa, 'letterbox to %s' % ra if ra else 'remove the bars')
    if rl.get('layout') and ol.get('layout'):
        g1, g2 = np.array(rl['layout']['grid']), np.array(ol['layout']['grid'])
        d = float(np.abs(g1 - g2).sum())
        m1, m2 = rl['layout']['mass'], ol['layout']['mass']
        add('layout weight', 'x %.2f y %.2f' % tuple(m1), 'x %.2f y %.2f' % tuple(m2), d <= 0.35,
            'place the subject %s' % ('more to the centre' if rl['layout']['centre'] > ol['layout']['centre'] + 0.05
                                       else 'off centre' if rl['layout']['centre'] < ol['layout']['centre'] - 0.05 else 'like the reference'))
    return rows
