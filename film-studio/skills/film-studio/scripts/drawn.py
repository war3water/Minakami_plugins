"""Drawn, frame-by-frame animation: a sequence of drawings (a sprite sheet, a folder of drawings, exported keys)
cleaned, checked, timed to the music and previewed.

  slice    sheet image(s) or folders of drawings -> clean RGBA cells (one scale, one anchor) + cells.json
  audit    cells -> an audit contact sheet (JPG, with an onion-skin row) and a report: what to fix, what to look at
  time     drawings + timing -> an exposure sheet (which drawing shows on every film frame), with locks on bars,
           beats, hits or seconds
  preview  the exposure over a background (colour, image plate or a video frame), with the music -> H.264 mp4

Needs numpy and Pillow (python -m pip install numpy pillow). scipy is used when it imports (faster connected
components); without it a numpy fallback gives the same result. preview needs an ffmpeg (see README.md).

Usage:
  python drawn.py slice <sheet.png|folder> [...] [--grid 4x2] [--out DIR] [--name c] [--cells 1-7]
                  [--gutter PX] [--crop L,T,R,B] [--erase [N:]X0,Y0,X1,Y1 ...] [--key auto|none] [--tol N]
                  [--keep largest|all|min-area] [--min-area 0.02] [--near PX] [--holes SHARE] [--soften 0.7]
                  [--height PX] [--ref-height PX] [--anchor bottom|top|center] [--mirror] [--pad 8] [--json F]
  python drawn.py audit <cells.json|folder> [--out audit.jpg] [--loop] [--size-tol 0.12] [--foot-tol 0.05]
                  [--style-tol 28] [--strict] [--json F]
  python drawn.py time <cells.json|folder|N> [--on 2] [--hold D:F ...] [--order 1-8,7-2] [--loop]
                  [--lock D@WHEN ...] [--start WHEN] [--end WHEN | --frames N] [--fit spread|hold]
                  [--timing board.json] [--fps 24] [--out xsheet.json]
  python drawn.py preview <xsheet.json|cells.json> [timing options as for time] --out preview.mp4
                  [--bg '#1b1d22'|plate.png|video.mp4@12.5] [--at 0.5,0.88] [--height PX] [--size 1920x1080]
                  [--audio track.mp3|none] [--audio-start S] [--burn] [--crf 20] [--preset veryfast] [--ffmpeg P]
Examples:
  python drawn.py slice sheets/sam_walk.png --grid 4x2 --height 600 --out cells/sam_walk
  python drawn.py audit cells/sam_walk --loop
  python drawn.py time cells/sam_walk --on 2 --loop --lock 1@bar:9 --lock 1@bar:10 --frames 96 \\
                  --timing board.json --out cells/sam_walk/xsheet.json
  python drawn.py preview cells/sam_walk/xsheet.json --bg plates/E02.png --at 0.62,0.9 --height 640 --burn \\
                  --out cells/sam_walk/preview.mp4

WHEN (for --lock, --start, --end), from the film's timing (board.json "timing" or timing.json; bar 1 beat 1 is the
first downbeat, at "offset" seconds):
  t:16.5        seconds of film time            f:495       a film frame
  bar:9         the downbeat of bar 9           bar:9.5     halfway through bar 9
  beat:9.3      bar 9, beat 3                   beat:9.2+0.5  the "and" after beat 2 of bar 9
  beat:37       the 37th beat from the first downbeat (1-based)
  hit:3 / hit:Drop   the 3rd hit in timing.hits (1-based), or the hit with that label
Drawings are numbered from 1 in sheet order (left to right, top to bottom; sheets and files in the order given).
Exit code: 0; audit --strict exits 1 when it finds certain problems; 2 on a usage or encoding error.
"""
import argparse
import math
import os
import re
import subprocess
import sys
import time as _time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _media as M  # noqa: E402

np = M.np
try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError:  # checked after argument parsing, so -h works without Pillow
    Image = None
try:
    from scipy import ndimage as _ndi
except Exception:  # scipy is optional
    _ndi = None

IMAGE_EXT = ('.png', '.jpg', '.jpeg', '.webp', '.bmp', '.gif', '.tif', '.tiff')

# audit thresholds (the report prints them)
EMPTY_SHARE = 0.10      # ink area below 10% of the sequence's median area = empty or near empty
CUT_SHARE = 0.01        # touching a cell edge along at least 1% of that side (and 4 px) = cut off
FRAMING_SHARE = 0.75    # the same edge touched in 75% of cells or more = a framing choice, not a mistake
HCENTRE_POP = 0.12      # horizontal centre differs from both neighbours by > 12% of the median height
BG_SHARE = 0.02         # opaque patches of the old background colour > 2% of the figure
PARTS_SHARE = 0.01      # a component counts as a part when it is > 1% of the figure
DUP_DIFF = 0.015        # neighbours whose pictures differ by < 1.5% = near duplicates


def need_libs():
    M.need_numpy()
    global np
    np = M.np
    if Image is None:
        sys.stderr.write('Pillow is required: install it with  python -m pip install pillow\n')
        sys.exit(2)


def die(msg):
    sys.stderr.write(msg.rstrip() + '\n')
    sys.exit(2)


def natural_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', s)]


def parse_list(spec):
    """'1-4,7,9-8' -> [1, 2, 3, 4, 7, 9, 8] (ranges may run backwards)."""
    out = []
    for part in str(spec).split(','):
        part = part.strip()
        if not part:
            continue
        m = re.match(r'^(\d+)\s*-\s*(\d+)$', part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            out += list(range(a, b + 1)) if a <= b else list(range(a, b - 1, -1))
        elif part.isdigit():
            out.append(int(part))
        else:
            die('bad list %r (use numbers and ranges like 1-4,7)' % spec)
    return out


def font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


# ---------------------------------------------------------------- masks (numpy; scipy when present)

def label(mask, conn=8):
    """Connected components of a bool mask -> (labels int32, count). 4- or 8-connected."""
    mask = np.asarray(mask, bool)
    if _ndi is not None:
        lab, n = _ndi.label(mask, structure=np.ones((3, 3), bool) if conn == 8 else None)
        return lab.astype(np.int32), int(n)
    return _label_runs(mask, conn)


def _label_runs(mask, conn):
    """Run-length union-find labelling: Python loops over runs, not pixels."""
    h, w = mask.shape
    m = np.zeros((h, w + 2), np.int8)
    m[:, 1:-1] = mask
    d = np.diff(m, axis=1)
    sr, sc = np.nonzero(d == 1)       # run starts (inclusive column)
    _, ec = np.nonzero(d == -1)       # run ends (exclusive column); same row-major order
    n = len(sr)
    if n == 0:
        return np.zeros((h, w), np.int32), 0
    par = list(range(n))

    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    k = 1 if conn == 8 else 0
    rp = np.searchsorted(sr, np.arange(h + 1)).tolist()
    s, e = sc.tolist(), ec.tolist()
    for r in range(1, h):
        i, i1, j, j1 = rp[r - 1], rp[r], rp[r], rp[r + 1]
        while i < i1 and j < j1:
            if s[i] < e[j] + k and s[j] < e[i] + k:
                a, b = find(i), find(j)
                if a != b:
                    par[max(a, b)] = min(a, b)
            if e[i] < e[j]:
                i += 1
            else:
                j += 1
    roots = np.array([find(x) for x in range(n)])
    _, inv = np.unique(roots, return_inverse=True)
    lens = ec - sc
    rows = np.repeat(sr, lens)
    cols = np.repeat(sc - np.concatenate([[0], np.cumsum(lens)[:-1]]), lens) + np.arange(int(lens.sum()))
    out = np.zeros((h, w), np.int32)
    out[rows, cols] = np.repeat(inv + 1, lens)
    return out, int(inv.max()) + 1


def dilate(mask, r):
    """Square dilation by r pixels (separable shifts)."""
    if r <= 0:
        return mask.copy()
    acc = mask.copy()
    for k in range(1, r + 1):
        acc[:, k:] |= mask[:, :-k]
        acc[:, :-k] |= mask[:, k:]
    out = acc.copy()
    for k in range(1, r + 1):
        out[k:, :] |= acc[:-k, :]
        out[:-k, :] |= acc[k:, :]
    return out


def shift(a, dy, dx):
    """a shifted by (dy, dx) with zero fill."""
    out = np.zeros_like(a)
    h, w = a.shape[:2]
    ys, yd = (slice(0, h - dy), slice(dy, h)) if dy >= 0 else (slice(-dy, h), slice(0, h + dy))
    xs, xd = (slice(0, w - dx), slice(dx, w)) if dx >= 0 else (slice(-dx, w), slice(0, w + dx))
    out[yd, xd] = a[ys, xs]
    return out


def bbox_of(mask):
    ys, xs = np.nonzero(mask)
    if len(ys) == 0:
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]


# ---------------------------------------------------------------- slice: keying one cell

def bg_model(rgb, alpha, band):
    """Smooth background estimated from the cell border: per channel a fit of 1, u, v, u^2, v^2, uv, r^4 over
    the border band (so flat, graded and vignetted backgrounds all fit), refit twice without outliers (the
    figure where it touches the border, stray marks). Returns (model HxWx3, residual scale) or None when the
    border is already transparent."""
    h, w = alpha.shape
    ring = np.zeros((h, w), bool)
    ring[:band] = ring[-band:] = True
    ring[:, :band] = ring[:, -band:] = True
    sel = ring & (alpha >= 25)
    if sel.sum() < 0.5 * ring.sum():   # the border is mostly transparent already: the drawing's alpha is the key
        return None
    ys, xs = np.nonzero(sel)
    step = max(1, len(ys) // 20000)
    ys, xs = ys[::step], xs[::step]

    def feats(y, x):
        u = x / max(1.0, w - 1.0) * 2 - 1
        v = y / max(1.0, h - 1.0) * 2 - 1
        return np.stack([np.ones_like(u), u, v, u * u, v * v, u * v, (u * u + v * v) ** 2], -1)
    A = feats(ys.astype(np.float64), xs.astype(np.float64))
    Y = rgb[ys, xs].astype(np.float64)
    keep = np.ones(len(ys), bool)
    scale = 1.0
    for _ in range(3):
        coef = np.linalg.lstsq(A[keep], Y[keep], rcond=None)[0]
        res = np.sqrt(((Y - A @ coef) ** 2).sum(1))
        scale = max(0.5, float(np.median(res[keep])) * 1.25)
        keep = res < max(6.0, 3.0 * scale)
        if keep.sum() < 20:
            break
    yy, xx = np.mgrid[0:h, 0:w]
    model = (feats(yy.astype(np.float64), xx.astype(np.float64)) @ coef).astype(np.float32)
    return model, scale


def grid_model(rgb, known_bg, cell):
    """Background as a coarse smooth grid: the mean colour of known background pixels per grid square, squares
    without any diffused in from their neighbours, upsampled bilinearly. Follows paper that is lighter in the
    middle, which a fit from the border alone cannot see."""
    h, w = known_bg.shape
    gh, gw = (h + cell - 1) // cell, (w + cell - 1) // cell
    m = np.zeros((gh * cell, gw * cell), np.float32)
    m[:h, :w] = known_bg
    c = np.zeros((gh * cell, gw * cell, 3), np.float32)
    c[:h, :w] = rgb
    cnt = m.reshape(gh, cell, gw, cell).sum((1, 3))
    sums = (c * m[..., None]).reshape(gh, cell, gw, cell, 3).sum((1, 3))
    known = cnt > 0.15 * cell * cell
    if not known.any():
        return None
    val = np.zeros((gh, gw, 3), np.float32)
    val[known] = sums[known] / cnt[known][:, None]
    while not known.all():
        acc = np.zeros_like(val)
        k = np.zeros((gh, gw), np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            kk = shift(known, dy, dx)
            acc += shift(val, dy, dx) * kk[..., None]
            k += kk
        new = ~known & (k > 0)
        val[new] = acc[new] / k[new][:, None]
        known |= new
    out = np.stack([np.asarray(Image.fromarray(val[..., ch]).resize((gw * cell, gh * cell), Image.BILINEAR))
                    for ch in range(3)], -1)
    return out[:h, :w]


def clean_cell(sub, opt):
    """Key one cell. sub: HxWx4 uint8. Returns (rgba uint8, info). The background is what is flood-connected to
    the cell border and close to the background colour (so white inside the figure survives)."""
    h, w = sub.shape[:2]
    rgb = sub[..., :3].astype(np.float32)
    alpha = sub[..., 3].astype(np.float32)
    info = {'bg': None, 'tol': None, 'kept': 0, 'dropped': [], 'specks': 0, 'touch': {}}
    band = max(3, int(round(0.02 * min(h, w))))
    model = bg_model(rgb, alpha, band) if opt.key == 'auto' else None
    def flood(bglike):
        # flood fill from the border: 4-connected, so it does not leak through diagonal gaps in a thin line
        lab, _ = label(bglike, 4)
        edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
        return np.isin(lab, edge[edge > 0]) | (alpha < 25)

    def near_bg(mdl):
        dist = np.sqrt(((rgb - mdl) ** 2).sum(2)) * (alpha / 255.0)   # semi-transparent residue counts as closer
        return (alpha < 25) | (dist < tol)
    if model is not None:
        mdl, scale = model
        tol = opt.tol if opt.tol else float(np.clip(12 + 3.5 * scale, 16, 70))
        bglike = near_bg(mdl)
        bg = flood(bglike)
        # inside the cell the border fit is only an extrapolation: refit the background from everything found so
        # far (a coarse grid that follows paper lighter in the middle) and flood again, until it stops growing
        for _ in range(4):
            g = grid_model(rgb, bg & (alpha >= 25), max(12, min(h, w) // 24))
            if g is None:
                break
            mdl = g
            bglike = near_bg(mdl)
            grown = flood(bglike)
            if (grown != bg).sum() < 0.001 * h * w:
                bg = grown
                break
            bg = grown
        ring = np.zeros((h, w), bool)
        ring[:band] = ring[-band:] = True
        ring[:, :band] = ring[:, -band:] = True
        info['bg'] = [int(round(v)) for v in mdl[ring].mean(0)]
        info['tol'] = round(tol, 1)
    else:
        bglike = alpha < 25
        bg = flood(bglike)
    fg = ~bg
    # components of what is left: drop specks, then apply --keep
    lab, n = label(fg, 8)
    sizes = np.bincount(lab.ravel(), minlength=n + 1)
    sizes[0] = 0
    floor = max(12, int(0.0002 * h * w))
    specks = [i for i in range(1, n + 1) if 0 < sizes[i] < floor]
    info['specks'] = len(specks)
    big = [i for i in range(1, n + 1) if sizes[i] >= floor]
    keep = set()
    if big:
        main = max(big, key=lambda i: sizes[i])
        keep.add(main)
        if opt.keep == 'all':
            keep |= set(big)
        elif opt.keep == 'min-area':
            keep |= {i for i in big if sizes[i] >= opt.min_area * sizes[main]}
        else:  # largest: plus pieces that sit right next to it (hair tips, a flying coin, a motion line)
            near = opt.near if opt.near is not None else max(4, int(round(0.02 * math.hypot(h, w))))
            if near > 0 and len(big) > 1:
                zone = dilate(lab == main, near)
                for i in big:
                    if i != main and sizes[i] > 0.004 * sizes[main] and (zone & (lab == i)).any():
                        keep.add(i)
        for i in big:
            if i not in keep:
                b = bbox_of(lab == i)
                info['dropped'].append({'area': int(sizes[i]), 'share': round(sizes[i] / float(sizes[main]), 4),
                                        'bbox': b})
        info['kept'] = len(keep)
    fg = np.isin(lab, list(keep)) if keep else np.zeros((h, w), bool)
    # optional: key enclosed holes of background colour (between an arm and the body)
    if opt.holes and fg.any() and model is not None:
        holes, nh = label(bglike & fg, 4)       # background-coloured regions the flood fill could not reach
        area = float(fg.sum())
        hs = np.bincount(holes.ravel(), minlength=nh + 1)
        for i in range(1, nh + 1):
            if hs[i] > opt.holes * area:
                fg &= holes != i
                info.setdefault('holes', 0)
                info['holes'] += 1
    # touching the cell edge = the drawing is probably cut off
    for side, line in (('top', fg[0]), ('bottom', fg[-1]), ('left', fg[:, 0]), ('right', fg[:, -1])):
        c = int(line.sum())
        if c >= max(4, CUT_SHARE * len(line)):
            info['touch'][side] = round(c / float(len(line)), 3)
    # soft matte, times any alpha the drawing already had
    m = Image.fromarray((fg * 255).astype(np.uint8))
    if opt.soften > 0:
        m = m.filter(ImageFilter.GaussianBlur(opt.soften))
    matte = np.asarray(m).astype(np.float32) / 255.0
    a_out = matte * alpha
    # bleed the figure's colours into the soft fringe so it carries no old-background halo
    known = fg.copy()
    rgbf = rgb.copy()
    for _ in range(2):
        acc = np.zeros_like(rgbf)
        cnt = np.zeros((h, w), np.float32)
        for dy, dx in ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)):
            k = shift(known, dy, dx)
            acc += shift(rgbf, dy, dx) * k[..., None]
            cnt += k
        new = ~known & (cnt > 0)
        rgbf[new] = acc[new] / cnt[new][:, None]
        known |= new
    out = np.zeros((h, w, 4), np.uint8)
    out[..., :3] = np.clip(rgbf + 0.5, 0, 255).astype(np.uint8)
    out[..., 3] = np.clip(a_out + 0.5, 0, 255).astype(np.uint8)
    out[out[..., 3] == 0, :3] = 0
    return out, info


# ---------------------------------------------------------------- slice: the command

def gather_inputs(items):
    out = []
    for it in items:
        if os.path.isdir(it):
            fs = [os.path.join(it, f) for f in os.listdir(it) if f.lower().endswith(IMAGE_EXT)]
            if not fs:
                die('no images in folder %s' % it)
            out += sorted(fs, key=lambda p: natural_key(os.path.basename(p)))
        elif os.path.isfile(it):
            out.append(it)
        else:
            die('not found: %s' % it)
    return out


def parse_box(s, n=4, what='--crop'):
    if not s:
        return None
    try:
        v = [float(x) for x in s.split(',')]
    except ValueError:
        v = []
    if len(v) != n:
        die('bad %s %r (use %d comma-separated numbers)' % (what, s, n))
    return v


def _frac(v, size):
    """A fraction of size (values up to 1) or pixels."""
    return v * size if abs(v) <= 1 else v


def cmd_slice(a):
    need_libs()
    srcs = gather_inputs(a.inputs)
    m = re.match(r'^(\d+)\s*[xX]\s*(\d+)$', a.grid or '1x1')
    if not m:
        die('bad --grid %r (use COLSxROWS, e.g. 4x2)' % a.grid)
    cols, rows = int(m.group(1)), int(m.group(2))
    crop = parse_box(a.crop)
    erase = []
    for e in a.erase or []:
        cell, _, box = e.rpartition(':')
        erase.append((int(cell) if cell else None, parse_box(box, 4, '--erase')))
    out_dir = a.out or os.path.join(os.path.dirname(os.path.abspath(srcs[0])),
                                    os.path.splitext(os.path.basename(srcs[0]))[0] + '_cells')
    os.makedirs(out_dir, exist_ok=True)

    # 1. cut the cells
    raw = []
    for p in srcs:
        im = Image.open(p)
        im.load()
        arr = np.asarray(im.convert('RGBA'))
        H, W = arr.shape[:2]
        cw, ch = W / float(cols), H / float(rows)
        g = a.gutter if a.gutter is not None else (max(2, int(round(0.012 * min(cw, ch)))) if cols * rows > 1 else 0)
        for r in range(rows):
            for c in range(cols):
                x0, x1 = int(round(c * cw)) + g, int(round((c + 1) * cw)) - g
                y0, y1 = int(round(r * ch)) + g, int(round((r + 1) * ch)) - g
                if crop:
                    ww, hh = x1 - x0, y1 - y0
                    x0, y0 = x0 + int(_frac(crop[0], ww)), y0 + int(_frac(crop[1], hh))
                    x1, y1 = x1 - int(_frac(crop[2], ww)), y1 - int(_frac(crop[3], hh))
                if x1 - x0 < 8 or y1 - y0 < 8:
                    die('cells of %s are too small after gutter/crop (%dx%d)' % (p, x1 - x0, y1 - y0))
                raw.append({'source': p, 'cell': [c, r], 'region': [x0, y0, x1, y1], 'gutter': g,
                            'px': arr[y0:y1, x0:x1].copy()})
    if a.cells:
        pick = parse_list(a.cells)
        bad = [k for k in pick if not 1 <= k <= len(raw)]
        if bad:
            die('--cells %s: there are %d cells' % (','.join(map(str, bad)), len(raw)))
        raw = [raw[k - 1] for k in pick]

    # 2. key every cell
    t0 = _time.time()
    for n, c in enumerate(raw, 1):
        px = c.pop('px')
        hh, ww = px.shape[:2]
        for cell, (ex0, ey0, ex1, ey1) in erase:
            if cell is None or cell == n:
                px[int(_frac(ey0, hh)):int(_frac(ey1, hh)), int(_frac(ex0, ww)):int(_frac(ex1, ww)), 3] = 0
        c['img'], c['info'] = clean_cell(px, a)
        c['bbox'] = bbox_of(c['img'][..., 3] > 127)

    # 3. one scale for the sequence, one anchor per framing (cells of the same size share a framing)
    full = [c for c in raw if c['bbox']]
    if not full:
        die('every cell came out empty: check --grid, --tol or --key')
    heights = [c['bbox'][3] - c['bbox'][1] for c in full]
    tops = np.median([c['bbox'][1] for c in full])
    bots = np.median([c['bbox'][3] for c in full])
    src_h = float(a.ref_height) if a.ref_height else max(1.0, float(bots - tops))
    s = (a.height / src_h) if a.height else 1.0
    groups = {}
    for c in raw:
        groups.setdefault(c['img'].shape[:2], []).append(c)
    for key, cs in groups.items():
        bb = [c['bbox'] for c in cs if c['bbox']] or [[0, 0, key[1], key[0]]]
        ax = float(np.median([(b[0] + b[2]) / 2.0 for b in bb]))
        ay = float(np.median([b[3] for b in bb] if a.anchor == 'bottom' else
                             [b[1] for b in bb] if a.anchor == 'top' else [(b[1] + b[3]) / 2.0 for b in bb]))
        for c in cs:
            c['anchor_src'] = (ax, ay)
    ux0 = uy0 = 1e9
    ux1 = uy1 = -1e9
    for c in full:
        ax, ay = c['anchor_src']
        b = c['bbox']
        ux0, uy0 = min(ux0, (b[0] - ax) * s), min(uy0, (b[1] - ay) * s)
        ux1, uy1 = max(ux1, (b[2] - ax) * s), max(uy1, (b[3] - ay) * s)
    pad = a.pad
    AX, AY = int(math.ceil(-ux0)) + pad, int(math.ceil(-uy0)) + pad
    CW, CH = AX + int(math.ceil(ux1)) + pad, AY + int(math.ceil(uy1)) + pad

    # 4. write the cells on one canvas each, anchor at the same pixel
    digits = max(2, len(str(len(raw))))
    cells = []
    for n, c in enumerate(raw, 1):
        h0, w0 = c['img'].shape[:2]
        im = Image.fromarray(c['img'])
        if abs(s - 1.0) > 1e-6:
            im = im.resize((max(1, int(round(w0 * s))), max(1, int(round(h0 * s)))), Image.LANCZOS)
        ax, ay = c['anchor_src']
        ox, oy = int(round(AX - ax * s)), int(round(AY - ay * s))
        canvas = Image.new('RGBA', (CW, CH), (0, 0, 0, 0))
        canvas.paste(im, (ox, oy))
        axo = AX
        if a.mirror:
            canvas = canvas.transpose(Image.FLIP_LEFT_RIGHT)
            axo = CW - AX

        def to_out(x, y):
            x, y = x * s + ox, y * s + oy
            return [round(CW - x if a.mirror else x, 1), round(y, 1)]
        name = '%s%0*d' % (a.name, digits, n)
        fn = name + '.png'
        canvas.save(os.path.join(out_dir, fn))
        al = np.asarray(canvas)[..., 3] > 127
        bb = bbox_of(al)
        info = c['info']
        foot = None
        if bb:
            band = al[max(bb[1], bb[3] - max(2, (bb[3] - bb[1]) // 25)):bb[3]]
            xs = np.nonzero(band)[1]
            foot = [round(float(xs.mean()), 1), bb[3]]
        flags = []
        if not bb:
            flags.append('empty')
        flags += ['cut:' + k for k in sorted(info['touch'])]
        if info['dropped']:
            flags.append('dropped:%d' % len(info['dropped']))
        dropped = []
        for d in info['dropped']:
            b = d['bbox']
            p0, p1 = to_out(b[0], b[1]), to_out(b[2], b[3])
            dropped.append({'area': d['area'], 'share': d['share'],
                            'bbox': [min(p0[0], p1[0]), p0[1], max(p0[0], p1[0]), p1[1]]})
        cells.append({'n': n, 'name': name, 'file': fn, 'source': os.path.basename(c['source']), 'cell': c['cell'],
                      'region': c['region'], 'bbox': bb, 'anchor': [axo, AY], 'foot': foot, 'scale': round(s, 5),
                      'bg': info['bg'], 'tol': info['tol'], 'kept': info['kept'], 'dropped': dropped,
                      'specks': info['specks'], 'touch': info['touch'], 'flags': flags})
    doc = {'kind': 'film-studio drawn cells', 'version': 1,
           'sources': [M.rel_to(p, out_dir) or os.path.abspath(p).replace('\\', '/') for p in srcs],
           'grid': '%dx%d' % (cols, rows), 'gutter': raw[0]['gutter'], 'size': [CW, CH],
           'anchor': {'mode': a.anchor, 'x': CW - AX if a.mirror else AX, 'y': AY}, 'scale': round(s, 5),
           'figureHeight': round(src_h * s, 1), 'sourceFigureHeight': round(src_h, 1), 'mirror': bool(a.mirror),
           'keep': a.keep, 'cells': cells}
    M.write_json(os.path.join(out_dir, 'cells.json'), doc)
    if a.json:
        M.write_json(a.json, doc)

    # 5. report
    print('slice: %d cells from %d image%s (grid %s, gutter %d px) -> %s  [%.1f s, %s]'
          % (len(cells), len(srcs), '' if len(srcs) == 1 else 's', doc['grid'], doc['gutter'], out_dir,
             _time.time() - t0, 'scipy' if _ndi is not None else 'numpy components'))
    print('one scale %.4f (figure %s px in the sheet -> %.0f px), anchor %s at (%d, %d) on a %dx%d canvas%s'
          % (s, ('%.0f' % src_h) + (' given' if a.ref_height else ' median'), src_h * s, a.anchor,
             doc['anchor']['x'], AY, CW, CH, ', mirrored' if a.mirror else ''))
    print('heights in the sheet: %d-%d px (median %d)' % (min(heights), max(heights), int(np.median(heights))))
    print('  cell  source(col,row)       figure     bg / tol           kept  dropped                 edge')
    for c in cells:
        bb = c['bbox']
        size = '%dx%d' % (bb[2] - bb[0], bb[3] - bb[1]) if bb else 'EMPTY'
        bgs = ('#%02x%02x%02x / %g' % (tuple(c['bg']) + (c['tol'],))) if c['bg'] else 'alpha only'
        dr = ', '.join('%.1f%%' % (d['share'] * 100) for d in c['dropped'][:4]) or '-'
        if len(c['dropped']) > 4:
            dr += ' +%d' % (len(c['dropped']) - 4)
        print('  %-5s %-21s %-10s %-18s %-5d %-23s %s' % (c['name'], '%s(%d,%d)' % (c['source'][:14], c['cell'][0] + 1, c['cell'][1] + 1),
                                                         size, bgs, c['kept'], dr,
                                                         ' '.join('%s %.0f%%' % (k, v * 100) for k, v in sorted(c['touch'].items())) or '-'))
    nd = sum(len(c['dropped']) for c in cells)
    if nd:
        print('dropped %d piece%s (share = size against the main figure). Effect marks, held props or a detached '
              'hand can be among them: look at the audit, and use --keep all or --keep min-area when they belong.'
              % (nd, '' if nd == 1 else 's'))
    print('next: python drawn.py audit %s' % out_dir)


# ---------------------------------------------------------------- audit

def load_cells(path):
    """cells.json, a folder holding one, or a folder of PNG drawings -> (doc, folder)."""
    import json
    if os.path.isdir(path):
        j = os.path.join(path, 'cells.json')
        if not os.path.isfile(j):
            fs = sorted([f for f in os.listdir(path) if f.lower().endswith(IMAGE_EXT)], key=natural_key)
            if not fs:
                die('no cells.json and no images in %s' % path)
            return {'cells': [{'n': i, 'name': os.path.splitext(f)[0], 'file': f} for i, f in enumerate(fs, 1)]}, path
        path = j
    if not os.path.isfile(path):
        die('not found: %s' % path)
    with open(path, 'r', encoding='utf-8') as f:
        doc = json.load(f)
    if 'cells' not in doc and doc.get('cellsJson'):   # an exposure sheet points at its cells
        return load_cells(os.path.join(os.path.dirname(os.path.abspath(path)), doc['cellsJson']))
    if 'cells' not in doc:
        die('%s is not a cells.json (no "cells")' % path)
    return doc, os.path.dirname(os.path.abspath(path))


def read_cell_images(doc, folder):
    imgs = []
    size = None
    for c in doc['cells']:
        p = os.path.join(folder, c['file'])
        if not os.path.isfile(p):
            die('cell image missing: %s' % p)
        im = Image.open(p).convert('RGBA')
        if size is None:
            size = im.size
        elif im.size != size:   # loose drawings of different sizes: centre them on the largest canvas
            pass
        imgs.append(np.asarray(im))
    W = max(i.shape[1] for i in imgs)
    H = max(i.shape[0] for i in imgs)
    out = []
    for i in imgs:
        if i.shape[:2] != (H, W):
            c = np.zeros((H, W, 4), np.uint8)
            y, x = (H - i.shape[0]) // 2, (W - i.shape[1]) // 2
            c[y:y + i.shape[0], x:x + i.shape[1]] = i
            i = c
        out.append(i)
    return out


def where(x, y, W, H):
    v = 'top' if y < H / 3.0 else ('bottom' if y > 2 * H / 3.0 else 'middle')
    h = 'left' if x < W / 3.0 else ('right' if x > 2 * W / 3.0 else 'centre')
    return 'centre' if (v, h) == ('middle', 'centre') else '%s-%s' % (v, h)


def measure(img, cell, mode):
    """Facts about one drawing on its canvas."""
    al = img[..., 3].astype(np.float32) / 255.0
    ink = al > 0.5
    area = int(ink.sum())
    m = {'area': area}
    bb = bbox_of(ink)
    if not bb:
        return m
    rgb = img[..., :3].astype(np.float32)
    px = rgb[ink]
    ys, xs = np.nonzero(ink)
    m.update(bbox=bb, w=bb[2] - bb[0], h=bb[3] - bb[1], cx=float(xs.mean()),
             line=float(bb[3] if mode == 'bottom' else bb[1] if mode == 'top' else (bb[1] + bb[3]) / 2.0),
             lum=float(px.mean()), sat=float((px.max(1) - px.min(1)).mean()))
    lab, n = label(ink, 8)
    sz = np.bincount(lab.ravel())[1:]
    m['parts'] = int((sz > PARTS_SHARE * area).sum())
    # edges of the canvas (only meaningful for loose drawings: slice pads its canvas)
    m['canvas_touch'] = {s: round(float(l.mean()), 3) for s, l in (('top', ink[0]), ('bottom', ink[-1]),
                                                                    ('left', ink[:, 0]), ('right', ink[:, -1]))
                         if l.sum() >= max(4, CUT_SHARE * len(l))}
    # opaque pixels of the old background colour
    m['bg_share'] = 0.0
    if cell.get('bg'):
        tol = max(16.0, float(cell.get('tol') or 16))
        d = np.sqrt(((rgb - np.array(cell['bg'], np.float32)) ** 2).sum(2))
        mask = (al > 0.9) & (d < tol)
        if mask.any():
            bl, bn = label(mask, 8)
            bs = np.bincount(bl.ravel())
            bs[0] = 0
            big = np.nonzero(bs >= max(30, 0.005 * area))[0]
            if len(big):
                m['bg_share'] = float(bs[big].sum()) / area
                k = big[np.argmax(bs[big])]
                m['bg_patch'] = bbox_of(bl == k)
                m['bg_patch_share'] = float(bs[k]) / area
    # premultiplied grey picture, for near-duplicate checks
    m['grey'] = (rgb.mean(2) * al).astype(np.float32)
    m['ink'] = ink
    return m


def _pop(vals, i, prev, nxt, thr):
    """How far vals[i] stands out from both neighbours in the same direction (0 when it does not)."""
    ds = [vals[i] - vals[j] for j in (prev, nxt) if j is not None]
    if not ds:
        return 0.0
    if all(d > thr for d in ds):
        return min(ds)
    if all(d < -thr for d in ds):
        return max(ds)
    return 0.0


def cmd_audit(a):
    need_libs()
    doc, folder = load_cells(a.cells)
    cells = doc['cells']
    n = len(cells)
    imgs = read_cell_images(doc, folder)
    H, W = imgs[0].shape[:2]
    mode = (doc.get('anchor') or {}).get('mode', 'bottom')
    ms = [measure(im, c, mode) for im, c in zip(imgs, cells)]
    full = [i for i in range(n) if ms[i]['area'] > 0]
    if not full:
        die('every cell is empty')
    med_area = float(np.median([ms[i]['area'] for i in full]))
    flags = [[] for _ in range(n)]       # (level, code, message)
    notes = []                            # sequence-level (level, message)

    def flag(i, level, code, msg):
        flags[i].append((level, code, msg))

    # empty
    for i in range(n):
        if ms[i]['area'] < max(50, EMPTY_SHARE * med_area):
            flag(i, 'certain', 'EMPTY', 'empty or nearly empty (%d px of ink against a median of %d)' % (ms[i]['area'], med_area))
    real = [i for i in full if ms[i]['area'] >= max(50, EMPTY_SHARE * med_area)]
    # cut off at the cell edge: slice's record of the source cell, else the canvas edge
    touch = [cells[i].get('touch') if 'touch' in cells[i] else ms[i].get('canvas_touch', {}) for i in range(n)]
    sides = {}
    for i in real:
        for s in (touch[i] or {}):
            sides.setdefault(s, []).append(i)
    for s, idx in sorted(sides.items()):
        if len(real) >= 2 and len(idx) >= FRAMING_SHARE * len(real):
            notes.append(('look', 'the drawing touches the %s edge of the cell in %d of %d cells: a framing choice '
                          '(waist-up, cropped figure, a counter in front)? Fine if meant; then that edge must sit '
                          'outside the film frame or behind something.' % (s, len(idx), len(real))))
        else:
            for i in idx:
                flag(i, 'certain', 'CUT', 'runs off the %s edge of its cell (%.0f%% of that edge): the drawing is cut off'
                     % (s, touch[i][s] * 100))
    cut = {i for i in real for lv, c, _ in flags[i] if c == 'CUT'}
    ok = [i for i in real if i not in cut]          # cells whose size and position can be judged
    if not ok:
        ok = real
    med_h = float(np.median([ms[i]['h'] for i in ok]))
    med_a = float(np.median([ms[i]['area'] for i in ok]))

    def neighbours(i):
        pos = ok.index(i)
        prev = ok[pos - 1] if pos > 0 else (ok[-1] if a.loop and len(ok) > 2 else None)
        nxt = ok[pos + 1] if pos + 1 < len(ok) else (ok[0] if a.loop and len(ok) > 2 else None)
        return prev, nxt
    hv = {i: ms[i]['h'] for i in ok}
    lv_ = {i: ms[i]['line'] for i in ok}
    cxv = {i: ms[i]['cx'] for i in ok}
    for i in ok:
        prev, nxt = neighbours(i)
        ra = math.sqrt(ms[i]['area'] / med_a)
        rh = ms[i]['h'] / med_h
        sized = False
        if abs(ra - 1) > a.size_tol:
            sized = True
            if (rh - 1) * (ra - 1) > 0 and abs(rh - 1) > a.size_tol:
                flag(i, 'certain', 'SIZE', 'drawn about %.2fx the sequence size (height %.2fx, square root of the ink '
                     'area %.2fx): scale or identity drift; redraw or rescale this cell' % ((ra + rh) / 2, rh, ra))
            else:
                flag(i, 'look', 'SIZE', 'ink area is %.2fx the median while the height is %.2fx: a different size, '
                     'or a pose that shows more or less of the figure' % (ra ** 2, rh))
        d = _pop(hv, i, prev, nxt, a.size_tol * med_h)
        if d and not sized:
            flag(i, 'look', 'H POP', 'height jumps %+.0f px against both neighbours: a crouch or stretch in the action, '
                 'or drift' % d)
        # width alone is not flagged: arms and strides change it from pose to pose
        d = _pop(lv_, i, prev, nxt, a.foot_tol * med_h)
        if d:
            flag(i, 'look', 'FOOT', 'the %s line pops %+.0f px against both neighbours: a hop in the action, or the '
                 'drawing slides off its anchor' % ({'bottom': 'foot', 'top': 'top', 'center': 'centre'}[mode], d))
        d = _pop(cxv, i, prev, nxt, HCENTRE_POP * med_h)
        if d:
            flag(i, 'look', 'X POP', 'the figure jumps %+.0f px sideways against both neighbours' % d)
    # background left behind
    shares = [ms[i]['bg_share'] for i in real]
    med_bg = float(np.median(shares)) if shares else 0.0
    if med_bg > BG_SHARE:
        notes.append(('look', 'opaque areas of the old background colour are inside the figure in most cells (median '
                      '%.1f%% of the figure): white parts of the drawing (eyes, a shirt) or holes between limbs. '
                      'slice --holes SHARE keys every enclosed patch larger than SHARE of the figure, so pick it above '
                      'the white details to keep (here up to %.1f%% each).'
                      % (med_bg * 100, 100 * float(np.median([ms[i].get('bg_patch_share', 0) for i in real])))))
    for i in real:
        sh = ms[i]['bg_share']
        if sh > BG_SHARE and sh > 2 * med_bg + 0.01:
            b = ms[i].get('bg_patch') or [0, 0, W, H]
            ps = ms[i].get('bg_patch_share', sh)
            flag(i, 'look', 'BG?', '%.1f%% of the figure is opaque old-background colour (largest patch %.1f%%, %s): a '
                 'hole between limbs or a white part of the drawing? If a hole: slice --holes %.2f'
                 % (sh * 100, ps * 100, where((b[0] + b[2]) / 2., (b[1] + b[3]) / 2., W, H), max(0.005, ps * 0.8)))
    # number of parts
    med_parts = int(round(float(np.median([ms[i]['parts'] for i in real]))))
    for i in real:
        if ms[i]['parts'] != med_parts:
            flag(i, 'look', 'PARTS', '%d separate parts where the sequence usually has %d: something appears, vanishes '
                 'or broke off' % (ms[i]['parts'], med_parts))
    # style drift
    ml = float(np.median([ms[i]['lum'] for i in real]))
    msat = float(np.median([ms[i]['sat'] for i in real]))
    for i in real:
        dl, ds = ms[i]['lum'] - ml, ms[i]['sat'] - msat
        if abs(dl) > a.style_tol or abs(ds) > a.style_tol:
            flag(i, 'look', 'STYLE', 'brightness %+.0f, saturation %+.0f against the median (of 255): a different hand, '
                 'palette or render' % (dl, ds))
    # near duplicates
    for k in range(1, len(real)):
        i, j = real[k - 1], real[k]
        u = ms[i]['ink'] | ms[j]['ink']
        diff = float(np.abs(ms[i]['grey'][u] - ms[j]['grey'][u]).mean()) / 255.0 if u.any() else 1.0
        if diff < DUP_DIFF:
            flag(j, 'look', 'DUP', 'nearly the same picture as #%d (%.1f%% different): an accidental double, or a hold '
                 'that belongs in the timing instead' % (cells[i]['n'], diff * 100))
    # pieces slice dropped
    for i in range(n):
        ds = cells[i].get('dropped') or []
        if ds:
            at = sorted(set(where((d['bbox'][0] + d['bbox'][2]) / 2., (d['bbox'][1] + d['bbox'][3]) / 2., W, H) for d in ds))
            ds = sorted(ds, key=lambda d: -d['share'])
            flag(i, 'look', 'DROP', 'slice removed %s (%s of the figure; %s): stray props from the prompt or paper '
                 'specks, or part of the drawing (a held prop, effect marks)? Red boxes on the sheet; --keep all keeps them.'
                 % ('a separate piece' if len(ds) == 1 else '%d separate pieces' % len(ds),
                    ('%.1f%%' % (ds[0]['share'] * 100)) if len(ds) == 1 else 'largest ' + ', '.join('%.1f%%' % (d['share'] * 100) for d in ds[:3]),
                    ', '.join(at[:4]) + (' ...' if len(at) > 4 else '')))

    out = a.out or os.path.join(folder, 'audit.jpg')
    draw_audit_sheet(out, doc, imgs, ms, flags, mode, a.loop)

    certain = sum(1 for f in flags for x in f if x[0] == 'certain')
    look = sum(1 for f in flags for x in f if x[0] == 'look') + sum(1 for x in notes if x[0] == 'look')
    anc = doc.get('anchor') or {}
    print('audit: %d cells, canvas %dx%d, anchor %s%s; figure height median %d px'
          % (n, W, H, mode, (' at (%s, %s)' % (anc.get('x'), anc.get('y'))) if anc else '', med_h))
    print('sheet: %s  (top: the cells with the anchor line in cyan; below: each drawing over the previous one in red)' % out)
    print('result: %d certain problem%s, %d thing%s to look at' % (certain, '' if certain == 1 else 's', look, '' if look == 1 else 's'))
    for level, title in (('certain', 'CERTAIN (measured; fix before the user sees it)'),
                         ('look', 'LOOK (measured, but only your eyes can say whether it is wrong)')):
        rows = [(cells[i], c, msg) for i in range(n) for lv, c, msg in flags[i] if lv == level]
        rows_n = [msg for lv, msg in notes if lv == level]
        if rows or rows_n:
            print(title)
            for c, code, msg in rows:
                print('  #%-3d %-8s %-6s %s' % (c['n'], c['name'][:8], code, msg))
            for msg in rows_n:
                print('  all           ' + msg)
    hs = [ms[i]['h'] for i in ok]
    ls = [ms[i]['line'] for i in ok]
    print('SEQUENCE heights %d-%d px (median %d); %s line spread %d px; brightness %.0f, saturation %.0f (medians)'
          % (min(hs), max(hs), med_h, {'bottom': 'foot', 'top': 'top', 'center': 'centre'}[mode], max(ls) - min(ls), ml, msat))
    print('thresholds: size +-%d%% (sqrt of ink area; height agreeing = certain), height pop %d%% of median, %s pop %d%% '
          'of height, sideways pop %d%%, style %d levels, duplicate < %.1f%%, background patch > %d%%, cut >= %d%% of an edge%s'
          % (a.size_tol * 100, a.size_tol * 100, 'foot' if mode == 'bottom' else 'anchor', a.foot_tol * 100,
             HCENTRE_POP * 100, a.style_tol, DUP_DIFF * 100, BG_SHARE * 100, CUT_SHARE * 100,
             '; neighbours wrap (loop)' if a.loop else ''))
    print('STILL TO CHECK BY EYE (no measurement sees these; open the sheet)')
    for line in EYES:
        print('  - ' + line)
    if a.json:
        M.write_json(a.json, {'cells': [{'n': c['n'], 'name': c['name'], 'file': c['file'],
                                         'area': ms[i]['area'], 'bbox': ms[i].get('bbox'),
                                         'flags': [{'level': lv, 'code': code, 'message': msg} for lv, code, msg in flags[i]]}
                                        for i, c in enumerate(cells)],
                              'notes': [{'level': lv, 'message': msg} for lv, msg in notes],
                              'certain': certain, 'look': look, 'sheet': out, 'eyes': EYES})
    if a.strict and certain:
        sys.exit(1)


EYES = ['anatomy in every cell: fingers (count them on each visible hand), toes and feet, eyes and face the same way round',
        'identity and costume: same hair, marks, colours and accessories in every drawing',
        'held props: the same object in the same hand, never vanishing or teleporting between drawings',
        'pose continuity: each drawing follows from the one before (arcs, no backwards step); for a cycle, the last '
        'leads into the first',
        'effect marks (sweat drops, speed lines, sparkles): kept or dropped consistently, never flickering',
        'line weight and colour treatment match across the sheet (and across sheets of the same character)']


def draw_audit_sheet(out, doc, imgs, ms, flags, mode, loop):
    cells = doc['cells']
    n = len(cells)
    H, W = imgs[0].shape[:2]
    k = min(220.0 / W, 300.0 / H)
    tw, th = max(8, int(round(W * k))), max(8, int(round(H * k)))
    cols = max(1, min(n, 8))
    rows = (n + cols - 1) // cols
    gap, lab_h, sec_h = 10, 34, 26
    SW = cols * tw + (cols + 1) * gap
    block = rows * (th + lab_h + gap)
    SH = 40 + 2 * (sec_h + block) + gap
    sheet = Image.new('RGB', (SW, SH), (40, 41, 45))
    dr = ImageDraw.Draw(sheet)
    f_big, f = font(16), font(12)
    anc = doc.get('anchor') or {}
    dr.text((gap, 10), 'drawn audit: %d cells, %dx%d canvas, anchor %s, tiles at %.0f%%' % (n, W, H, mode, k * 100),
            fill=(235, 235, 235), font=f_big)
    ay = anc.get('y')
    ax = anc.get('x')
    # checker for the cells
    yy, xx = np.mgrid[0:th, 0:tw]
    chk = np.where(((yy // 8 + xx // 8) % 2)[..., None] == 0, 214, 236).astype(np.uint8).repeat(3, 2)
    chk_im = Image.fromarray(chk)

    def tile(i, onion):
        im = Image.fromarray(imgs[i]).resize((tw, th), Image.LANCZOS)
        if onion:
            base = Image.new('RGBA', (tw, th), (238, 236, 230, 255))
            j = i - 1 if i > 0 else (n - 1 if loop else None)
            if j is not None:
                pa = np.asarray(Image.fromarray(imgs[j]).resize((tw, th), Image.LANCZOS))[..., 3].astype(np.float32)
                ghost = np.zeros((th, tw, 4), np.uint8)
                ghost[..., :3] = (225, 45, 45)
                ghost[..., 3] = (pa * 0.38).astype(np.uint8)
                base.alpha_composite(Image.fromarray(ghost))
        else:
            base = chk_im.convert('RGBA')
        base.alpha_composite(im)
        t = base.convert('RGB')
        d = ImageDraw.Draw(t)
        if ay is not None:
            y = int(round(ay * k))
            d.line([(0, y), (tw, y)], fill=(0, 175, 205), width=1)
            if ax is not None:
                x = int(round(ax * k))
                d.line([(x, y - 6), (x, y + 6)], fill=(0, 175, 205), width=1)
        if not onion:
            bb = ms[i].get('bbox')
            if bb:
                d.rectangle([bb[0] * k, bb[1] * k, bb[2] * k - 1, bb[3] * k - 1], outline=(150, 150, 150))
            for dp in cells[i].get('dropped') or []:
                b = dp['bbox']
                d.rectangle([b[0] * k, b[1] * k, b[2] * k, b[3] * k], outline=(230, 40, 40), width=2)
        return t

    for sec, onion, title in ((0, False, 'cells (cyan: anchor line; grey: figure box; red box: piece slice dropped)'),
                              (1, True, 'onion skin: each drawing over the previous one (red)%s' % (', the first over the last' if loop else ''))):
        y0 = 40 + sec * (sec_h + block)
        dr.text((gap, y0 + 4), title, fill=(200, 200, 200), font=f)
        for i in range(n):
            x = gap + (i % cols) * (tw + gap)
            y = y0 + sec_h + (i // cols) * (th + lab_h + gap)
            sheet.paste(tile(i, onion), (x, y))
            lv = [l for l, _, _ in flags[i]]
            col = (235, 60, 60) if 'certain' in lv else ((240, 170, 40) if lv else None)
            if col and not onion:
                dr.rectangle([x - 3, y - 3, x + tw + 2, y + th + 2], outline=col, width=3)
            dr.text((x, y + th + 3), '#%d %s' % (cells[i]['n'], cells[i]['name']), fill=(235, 235, 235), font=f)
            if not onion and flags[i]:
                codes = ' '.join(sorted(set(c for _, c, _ in flags[i])))
                dr.text((x, y + th + 18), codes[:40], fill=col, font=f)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    sheet.save(out, quality=90)


# ---------------------------------------------------------------- time (the exposure sheet)

def load_timing_file(path):
    """(timing dict, board format dict, absolute audio path or None) from a timing.json or board.json."""
    import json
    with open(path, 'r', encoding='utf-8') as f:
        j = json.load(f)
    fmt = ((j.get('brief') or {}).get('format') or {}) if isinstance(j, dict) else {}
    T = M.load_timing(path)
    audio = T.get('audio')
    audio = os.path.join(os.path.dirname(os.path.abspath(path)), audio) if audio else None
    return T, fmt, audio


def parse_when(s, T, fps):
    """WHEN -> (film frame, seconds, readable). See the usage for the forms."""
    s = str(s).strip()
    kind, sep, val = s.partition(':')
    if not sep:
        if re.match(r'^-?\d+$', s):
            return int(s), int(s) / float(fps), 'frame %s' % s
        die('bad time %r (use t:SEC, f:FRAME, bar:N, beat:BAR.BEAT, hit:N)' % s)
    kind = kind.lower()
    if kind == 'f':
        f = int(val)
        return f, f / float(fps), 'frame %d' % f
    if kind == 't':
        t = float(val)
    else:
        if not T or T.get('bpm') is None or T.get('offset') is None:
            if kind != 'hit':
                die('%s needs --timing with bpm and offset' % s)
        if kind == 'hit':
            hits = (T or {}).get('hits') or []
            if val.isdigit():
                if not 1 <= int(val) <= len(hits):
                    die('%s: the timing has %d hits' % (s, len(hits)))
                t = float(hits[int(val) - 1]['t'])
            else:
                m = [h for h in hits if str(h.get('label', '')).lower() == val.lower()]
                if not m:
                    die('%s: no hit labelled %r (hits: %s)' % (s, val, ', '.join(str(h.get('label')) for h in hits)))
                t = float(m[0]['t'])
        else:
            bpm, off, bpb = float(T['bpm']), float(T['offset']), int(T.get('beatsPerBar') or 4)
            if kind == 'bar':
                b = float(val)
                t = M.bar_time(1, bpm, off, bpb, 1) + (b - 1) * bpb * 60.0 / bpm
            elif kind == 'beat':
                m = re.match(r'^(\d+)(?:\.(\d+))?(?:\+([\d.]+))?$', val)
                if not m:
                    die('bad %s (use beat:BAR.BEAT, beat:BAR.BEAT+0.5 or beat:N)' % s)
                extra = float(m.group(3) or 0)
                if m.group(2):
                    t = M.bar_time(int(m.group(1)), bpm, off, bpb, int(m.group(2)) + extra)
                else:
                    t = off + (int(m.group(1)) - 1 + extra) * 60.0 / bpm
            else:
                die('bad time %r (use t:, f:, bar:, beat:, hit:)' % s)
    return M.sec_to_frame(t, fps), t, '%s (%.3f s)' % (s, t)


def fill(exps, total, mode):
    """Fit exposures (frames per drawing) into `total` frames, at least 1 each. Returns (list, how)."""
    n, E = len(exps), sum(exps)
    if total < n:
        return None, 'impossible'
    if mode == 'hold' and E <= total:
        out = list(exps)
        out[-1] += total - E
        return out, ('as drawn' if total == E else 'held the last drawing %d extra frame%s' % (total - E, '' if total - E == 1 else 's'))
    ideal = [e * total / float(E) for e in exps]
    out = [max(1, int(math.floor(x))) for x in ideal]
    while sum(out) < total:
        i = max(range(n), key=lambda i: ideal[i] - out[i])
        out[i] += 1
    while sum(out) > total:
        i = max((i for i in range(n) if out[i] > 1), key=lambda i: out[i] - ideal[i])
        out[i] -= 1
    how = 'as drawn' if total == E else ('spread %d -> %d frames (on %.2fs)' % (E, total, total / float(n)))
    if mode == 'hold' and E > total:
        how += '; too short to hold, so spread'
    return out, how


def build_exposure(a, names, T, fps):
    nd = len(names)
    order = parse_list(a.order) if a.order else list(range(1, nd + 1))
    bad = [d for d in order if not 1 <= d <= nd]
    if bad:
        die('--order uses drawing %s; there are %d drawings' % (bad[0], nd))
    holds = {}
    for h in a.hold or []:
        for part in h.split(','):
            d, sep, f = part.partition(':')
            if not sep or not d.strip().isdigit() or not f.strip().isdigit():
                die('bad --hold %r (use DRAWING:FRAMES, e.g. 3:12)' % part)
            holds[int(d)] = int(f)
    L = len(order)
    base = lambda p: holds.get(order[p % L], a.on)
    at = lambda p: order[p % L]
    locks = []
    for spec in a.lock or []:
        d, sep, w = spec.partition('@')
        if not sep or not d.strip().isdigit():
            die('bad --lock %r (use DRAWING@WHEN, e.g. 5@beat:9.3)' % spec)
        F, t, desc = parse_when(w, T, fps)
        locks.append({'drawing': int(d), 'when': w, 'frame': F, 't': t, 'desc': desc})
    locks.sort(key=lambda x: x['frame'])
    S = parse_when(a.start, T, fps)[0] if a.start else None
    E = parse_when(a.end, T, fps)[0] if a.end else None
    if a.frames:
        if S is None and not locks:
            S = 0
        E = None if S is None else S + a.frames
    if a.loop and E is None and not a.frames:
        die('a loop needs an end: --frames N or --end WHEN')

    # bind each lock to the occurrence of its drawing that needs the least stretch from the previous anchor
    ref = (0, S) if S is not None else None     # (position, frame) the next lock is measured from
    for li, lk in enumerate(locks):
        F, d = lk['frame'], lk['drawing']
        best = None
        if ref is None:                          # first lock and no --start: its first occurrence
            best = next((p for p in range(L) if at(p) == d), None)
        else:
            lo = 0 if li == 0 else ref[0] + 1
            span = F - ref[1]                    # frames available; every drawing before it needs at least 1
            hi = ref[0] + span + 1
            if not a.loop:
                hi = min(hi, L)
            acc = sum(base(q) for q in range(ref[0], lo))
            best_err = None
            for p in range(lo, max(lo, hi)):
                if at(p) == d:
                    err = abs(ref[1] + acc - F)  # how far the drawn rate would land from the lock
                    if best is None or err < best_err:
                        best, best_err = p, err
                acc += base(p)
        if best is None:
            nxt = next((p for p in range((ref[0] + (li > 0)) if ref else 0, L * (3 if a.loop else 1)) if at(p) == d), None)
            if ref is not None and nxt is not None:
                die('lock %s: drawing %d comes %d drawings after %s, which needs at least %d frames; there are only %d. '
                    'Move a lock, or cut drawings with --order.'
                    % (lk['desc'], d, nxt - ref[0], 'the start' if li == 0 else 'the previous lock', nxt - ref[0], F - ref[1]))
            die('lock %s: drawing %d does not come after the previous lock in the order%s' % (
                lk['desc'], d, '' if a.loop else ' (add --loop, or check --order)'))
        lk['pos'] = best
        ref = (best, F)
    # exposures per position
    segs = []
    blank = 0
    if locks:
        p0 = locks[0]['pos']
        if S is None:
            S = locks[0]['frame'] - sum(base(p) for p in range(p0))
            expo = [base(p) for p in range(p0)]
            if p0:
                segs.append('start -> %s: %d drawings as drawn' % (locks[0]['when'], p0))
        else:
            expo, how = fill([base(p) for p in range(p0)], locks[0]['frame'] - S, a.fit) if p0 else ([], '')
            if expo is None:
                die('drawings before the lock %s need %d frames; only %d from the start' % (locks[0]['desc'], p0, locks[0]['frame'] - S))
            if p0:
                segs.append('start -> %s: %d drawings in %d frames, %s' % (locks[0]['when'], p0, locks[0]['frame'] - S, how))
            else:
                blank = locks[0]['frame'] - S   # nothing to show before the locked first drawing
        for x, y in zip(locks, locks[1:]):
            ps = list(range(x['pos'], y['pos']))
            got, how = fill([base(p) for p in ps], y['frame'] - x['frame'], a.fit)
            if got is None:
                die('drawings %d..%d (%d of them) do not fit between %s and %s: %d frames'
                    % (at(ps[0]), at(ps[-1]), len(ps), x['desc'], y['desc'], y['frame'] - x['frame']))
            expo += got
            segs.append('%s -> %s: %d drawings in %d frames, %s' % (x['when'], y['when'], len(ps), y['frame'] - x['frame'], how))
        p = locks[-1]['pos']
    else:
        S = S if S is not None else 0
        expo, p = [], 0
    if a.frames:
        E = S + a.frames
    # after the last lock: as drawn, to the end of the order, or looping to the end
    pos_tail = p
    total = blank + sum(expo)
    while True:
        if E is not None and S + total >= E:
            break
        if not a.loop and pos_tail >= L:
            break
        expo.append(base(pos_tail))
        total += expo[-1]
        pos_tail += 1
    positions = list(range(len(expo)))
    frames = [0] * blank
    for q, e in zip(positions, expo):
        frames += [at(q)] * e
    note_end = ''
    if E is not None:
        if len(frames) < E - S:
            note_end = 'held drawing %d for %d frames to reach the end' % (frames[-1], E - S - len(frames))
            frames += [frames[-1]] * (E - S - len(frames))
        elif len(frames) > E - S:
            frames = frames[:E - S]
    return S, frames, expo, locks, segs, blank, note_end, order


def timing_from_args(a, need_board_fps=True):
    T = fmt = audio = None
    if a.timing:
        T, fmt, audio = load_timing_file(a.timing)
    fps = a.fps or float((fmt or {}).get('fps') or 0) or 24.0
    return T, fmt or {}, audio, fps


def xsheet(a, names, files, cells_json, out_path):
    """Build the exposure sheet document (and print it unless quiet)."""
    T, fmt, audio, fps = timing_from_args(a)
    S, frames, expo, locks, segs, blank, note_end, order = build_exposure(a, names, T, fps)
    grid = (float(T['bpm']), float(T['offset']), int(T.get('beatsPerBar') or 4)) if T and T.get('bpm') else None
    bb = lambda f: M.barbeat(f / fps, *grid) if grid else ''
    holds = []
    f0 = 0
    while f0 < len(frames):
        f1 = f0
        while f1 < len(frames) and frames[f1] == frames[f0]:
            f1 += 1
        d = frames[f0]
        holds.append({'drawing': d, 'name': names[d - 1] if d else None, 'from': S + f0, 'to': S + f1,
                      'frames': f1 - f0, 't': round((S + f0) / fps, 4), 'barbeat': bb(S + f0)})
        f0 = f1
    for lk in locks:
        hit = [h for h in holds if h['from'] == lk['frame'] and h['drawing'] == lk['drawing']]
        lk['ok'] = bool(hit) or lk['frame'] >= S + len(frames)   # a lock after the end is not in this sheet
        lk['after_end'] = lk['frame'] >= S + len(frames)
        if hit:
            hit[0]['lock'] = lk['when']
    base = os.path.dirname(os.path.abspath(out_path)) if out_path else os.getcwd()
    doc = {'kind': 'film-studio drawn exposure', 'version': 1, 'fps': fps, 'start': S, 'end': S + len(frames),
           'frames': len(frames), 'startTime': round(S / fps, 4),
           'cellsJson': (M.rel_to(cells_json, base) or os.path.abspath(cells_json).replace('\\', '/')) if cells_json else None,
           'timing': (M.rel_to(a.timing, base) or os.path.abspath(a.timing).replace('\\', '/')) if a.timing else None,
           'audio': (M.rel_to(audio, base) or os.path.abspath(audio).replace('\\', '/')) if audio else None,
           'names': names, 'files': files, 'order': order, 'on': a.on, 'loop': bool(a.loop),
           'exposure': frames, 'holds': holds,
           'locks': [{'drawing': lk['drawing'], 'when': lk['when'], 'frame': lk['frame'], 't': round(lk['t'], 4),
                      'ok': lk['ok'], 'afterEnd': lk['after_end']} for lk in locks],
           'segments': segs, 'notes': [x for x in [note_end, ('no drawing for the first %d frames' % blank) if blank else ''] if x]}
    return doc, grid


def print_xsheet(doc, grid):
    fps = doc['fps']
    print('exposure: %d drawings, %g fps, film frames %d-%d (%s-%s), %d frames, base on %ss%s'
          % (len(doc['names']), fps, doc['start'], doc['end'] - 1, M.timecode(doc['start'] / fps),
             M.timecode(doc['end'] / fps), doc['frames'], doc['on'], ', looping' if doc['loop'] else ''))
    print('  frames        time      %s drawing        held  note' % ('bar.beat  ' if grid else ''))
    for h in doc['holds']:
        print('  %-13s %-9s %s%-14s %-5d %s' % ('%d-%d' % (h['from'], h['to'] - 1), M.timecode(h['t']),
                                            ('%-10s' % h['barbeat']) if grid else '',
                                            ('%d %s' % (h['drawing'], h['name'])) if h['drawing'] else '-',
                                            h['frames'], ('LOCK ' + h['lock']) if h.get('lock') else ''))
    for lk in doc['locks']:
        f = lk['frame']
        if lk.get('afterEnd'):
            print('lock: drawing %d @ %s = frame %d, at or after the end (%d): not in this sheet'
                  % (lk['drawing'], lk['when'], f, doc['end']))
            continue
        print('lock: drawing %d @ %s = %.4f s x %g fps = %.3f -> frame %d; %s%s'
              % (lk['drawing'], lk['when'], lk['t'], fps, lk['t'] * fps, f,
                 ('first shows on frame %d' % f) if lk['ok'] else 'MISSED: it does not start on that frame',
                 (' (%s)' % M.barbeat(f / fps, *grid)) if grid and lk['ok'] else ''))
    for s in doc['segments']:
        print('segment: ' + s)
    for s in doc['notes']:
        print('note: ' + s)


def names_from_source(src):
    """(names, files, cells.json path) from a cells.json / folder, or N plain drawings."""
    if re.match(r'^\d+$', str(src)):
        n = int(src)
        return ['d%02d' % i for i in range(1, n + 1)], [None] * n, None
    doc, folder = load_cells(src)
    cj = os.path.join(folder, 'cells.json')
    return ([c.get('name') or os.path.splitext(c['file'])[0] for c in doc['cells']],
            [c['file'] for c in doc['cells']], cj if os.path.isfile(cj) else None)


def cmd_time(a):
    names, files, cj = names_from_source(a.source)
    out = a.out or a.json
    doc, grid = xsheet(a, names, files, cj, out)
    print_xsheet(doc, grid)
    if out:
        M.write_json(out, doc)
        print('wrote %s (exposure: the drawing number on each film frame from "start"; 0 = none)' % out)
    if not all(lk['ok'] for lk in doc['locks']):
        sys.exit(2)


# ---------------------------------------------------------------- preview

def cmd_preview(a):
    need_libs()
    import json
    src = a.source
    xs = None
    if os.path.isfile(src) and src.lower().endswith('.json'):
        with open(src, 'r', encoding='utf-8') as f:
            j = json.load(f)
        if 'exposure' in j:
            xs = j
            if not j.get('cellsJson'):
                die('%s has no cellsJson: make it from a cells.json, not a drawing count' % src)
            cells_path = os.path.join(os.path.dirname(os.path.abspath(src)), j['cellsJson'])
            base_dir = os.path.dirname(os.path.abspath(src))
    if xs is None:
        names, files, cj = names_from_source(src)
        if cj is None:
            die('preview needs a cells.json or an exposure sheet made from one')
        xs, grid = xsheet(a, names, files, cj, None)
        print_xsheet(xs, grid)
        cells_path = cj
        base_dir = os.getcwd()
        xs['audio'] = os.path.abspath(os.path.join(base_dir, xs['audio'])) if xs.get('audio') else None
    doc, folder = load_cells(cells_path)
    fps = float(xs['fps'])
    fmt = {}
    if a.timing:
        fmt = load_timing_file(a.timing)[1]
    elif xs.get('timing'):
        tp = os.path.join(base_dir, xs['timing'])
        if os.path.isfile(tp):
            fmt = load_timing_file(tp)[1]
    if a.size:
        m = re.match(r'^(\d+)[xX](\d+)$', a.size)
        if not m:
            die('bad --size %r (use WxH)' % a.size)
        W, H = int(m.group(1)) // 2 * 2, int(m.group(2)) // 2 * 2
    else:
        W, H = int(fmt.get('w') or 1920) // 2 * 2, int(fmt.get('h') or 1080) // 2 * 2
    ff = M.find_ffmpeg(a.ffmpeg, near=[cells_path])

    # background: a colour, an image plate (cover-fitted) or one frame of a video (file@seconds)
    bgs = a.bg or '#1b1d22'
    if bgs.startswith('#') or re.match(r'^[0-9a-fA-F]{6}$', bgs):
        bg = Image.new('RGB', (W, H), M.hex_rgb(bgs, (27, 29, 34)))
        bg_desc = 'colour ' + bgs
    else:
        path, _, at = bgs.rpartition('@') if re.search(r'@[\d.]+$', bgs) else (bgs, '', '')
        if not os.path.isfile(path):
            die('background not found: %s' % path)
        if path.lower().endswith(IMAGE_EXT):
            pl = Image.open(path).convert('RGB')
            bg_desc = 'plate ' + os.path.basename(path)
        else:
            info = M.probe(path, ff)
            vw, vh = M.even_size(info['width'], info['height'], min(info['width'] or W, 3840))
            fr = next(iter(M.iter_frames(path, ff, vw, vh, gray=False, start=float(at or 0))))
            pl = Image.fromarray(np.ascontiguousarray(fr))
            bg_desc = 'frame at %ss of %s' % (at or 0, os.path.basename(path))
        s = max(W / float(pl.width), H / float(pl.height))
        pl = pl.resize((max(W, int(round(pl.width * s))), max(H, int(round(pl.height * s)))), Image.LANCZOS)
        x, y = (pl.width - W) // 2, (pl.height - H) // 2
        bg = pl.crop((x, y, x + W, y + H))

    # placement: the cells' anchor goes to --at; --height is the figure height in the frame
    anc = doc.get('anchor') or {}
    imgs = [Image.open(os.path.join(folder, c['file'])).convert('RGBA') for c in doc['cells']]
    cw, ch = imgs[0].size
    mode = anc.get('mode', 'bottom')
    ax, ay = float(anc.get('x', cw / 2.0)), float(anc.get('y', ch if mode == 'bottom' else 0 if mode == 'top' else ch / 2.0))
    fig_h = float(doc.get('figureHeight') or 0) or float(np.median([(c['bbox'][3] - c['bbox'][1]) for c in doc['cells'] if c.get('bbox')] or [ch]))
    k = 1.0
    if a.height:
        target = a.height * H if a.height <= 1 else a.height
        k = target / fig_h
    at_xy = parse_box(a.at, 2, '--at') if a.at else [0.5, 0.88 if mode == 'bottom' else 0.12 if mode == 'top' else 0.5]
    px, py = _frac(at_xy[0], W) if at_xy[0] <= 1 else at_xy[0], _frac(at_xy[1], H) if at_xy[1] <= 1 else at_xy[1]
    pos = (int(round(px - ax * k)), int(round(py - ay * k)))
    cache = {}

    def picture(d):
        if d not in cache:
            fr = bg.convert('RGBA')
            if d:
                im = imgs[d - 1]
                if abs(k - 1) > 1e-6:
                    im = im.resize((max(1, int(round(cw * k))), max(1, int(round(ch * k)))), Image.LANCZOS)
                lay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
                lay.paste(im, pos)
                fr.alpha_composite(lay)
            cache[d] = fr.convert('RGB')
        return cache[d]

    # audio: --audio, else the timing's track; from the film time of the first frame
    audio = None
    if a.audio and a.audio.lower() != 'none':
        audio = a.audio
    elif not a.audio and xs.get('audio'):
        audio = xs['audio'] if os.path.isabs(xs['audio']) else os.path.join(base_dir, xs['audio'])
    if audio and not os.path.isfile(audio):
        print('WARNING: audio %s not found; the preview is silent' % audio)
        audio = None
    a_start = a.audio_start if a.audio_start is not None else xs['start'] / fps
    frames = xs['exposure']
    n = len(frames)
    dur = n / fps
    out = a.out or os.path.join(folder, 'preview.mp4')
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    tail = []
    if audio:
        tail += ['-ss', '%.6f' % max(0.0, a_start), '-i', audio, '-map', '0:v', '-map', '1:a', '-af', 'apad'] + M.aac_args()
    tail += M.h264_args(a.crf, a.preset) + ['-t', '%.6f' % dur, out]
    t0 = _time.time()
    proc = subprocess.Popen([ff, '-v', 'error', '-y'] + M.bmp_pipe_args(fps) + tail, stdin=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    grid = None
    if a.burn:
        tp = a.timing or (os.path.join(base_dir, xs['timing']) if xs.get('timing') else None)
        if tp and os.path.isfile(tp):
            T = M.load_timing(tp)
            if T.get('bpm') and T.get('offset') is not None:
                grid = (float(T['bpm']), float(T['offset']), int(T.get('beatsPerBar') or 4))
        fnt = font(max(16, H // 28))
    names = xs.get('names') or [c.get('name') for c in doc['cells']]
    try:
        last, last_b = None, None
        for i, d in enumerate(frames):
            if a.burn:
                f = xs['start'] + i
                im = picture(d).copy()
                dr = ImageDraw.Draw(im)
                txt = 'f%d  %s  %s  #%s' % (f, M.timecode(f / fps), ('b' + M.barbeat(f / fps, *grid)) if grid else '',
                                            ('%d %s' % (d, names[d - 1])) if d else '-')
                y = H - max(16, H // 28) - 18
                dr.rectangle([0, y - 6, W, H], fill=(0, 0, 0))
                dr.text((14, y), txt, fill=(235, 235, 235), font=fnt)
                proc.stdin.write(M.bmp_bytes(np.asarray(im)))
            else:
                if d != last:
                    last, last_b = d, M.bmp_bytes(np.asarray(picture(d)))
                proc.stdin.write(last_b)
        proc.stdin.close()
    except (BrokenPipeError, OSError):
        pass
    err = proc.stderr.read().decode('utf-8', 'replace')
    proc.wait()
    if proc.returncode != 0 or not os.path.isfile(out):
        die('ffmpeg failed:\n%s' % err.strip()[-800:])
    info = M.probe(out, ff)
    print('preview: %s  %dx%d, %d frames at %g fps (%.2f s), film frames %d-%d  [%.1f s]'
          % (out, W, H, n, fps, dur, xs['start'], xs['start'] + n - 1, _time.time() - t0))
    print('figure: anchor at (%d, %d), height %.0f px (x%.3f of the cells); background: %s'
          % (px, py, fig_h * k, k, bg_desc))
    print('streams: video %s, audio %s%s' % ('yes' if info['has_video'] else 'NO', 'yes' if info['has_audio'] else 'no',
                                            (' (%s from %.3f s)' % (os.path.basename(audio), a_start)) if audio else ''))
    print('next: python sheet.py %s %s --every 2 --labels%s' % (out, os.path.splitext(out)[0] + '_sheet.jpg',
                                                                ' --start %.4f' % (xs['start'] / fps)))
    if a.json:
        M.write_json(a.json, {'out': out, 'width': W, 'height': H, 'fps': fps, 'frames': n, 'start': xs['start'],
                              'audio': audio, 'audioStart': a_start, 'hasVideo': info['has_video'],
                              'hasAudio': info['has_audio'], 'anchor': [px, py], 'scale': k})


# ---------------------------------------------------------------- command line

def add_time_args(p):
    p.add_argument('--on', type=int, default=2, help='frames per drawing: 1 ones, 2 twos (default), 3 threes')
    p.add_argument('--hold', action='append', help='DRAWING:FRAMES, e.g. 3:12 (repeatable or comma-separated)')
    p.add_argument('--order', help='drawing order, e.g. 1-8 or 1-5,4-2 (default: every drawing once, in order)')
    p.add_argument('--loop', action='store_true', help='repeat the order until the end (needs --frames or --end)')
    p.add_argument('--lock', action='append', help='DRAWING@WHEN: that drawing first shows on exactly that frame')
    p.add_argument('--start', help='WHEN of the first frame (default: worked back from the first lock, else 0)')
    g = p.add_mutually_exclusive_group()
    g.add_argument('--end', help='WHEN the sequence ends (exclusive)')
    g.add_argument('--frames', type=int, help='length in frames')
    p.add_argument('--fit', choices=['spread', 'hold'], default='spread',
                   help='between locks: spread the frames evenly (default), or keep the drawn rate and hold the '
                        'drawing before the next lock')
    p.add_argument('--timing', help='board.json or timing.json (bpm, offset, beatsPerBar, hits; a board also gives fps)')
    p.add_argument('--fps', type=float, help="film fps (default: the board's format, else 24)")


def main():
    M.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd')

    p = sub.add_parser('slice', help='sheet(s) or drawings -> clean cells + cells.json',
                       description='Cut sheets into cells, key the background (flood fill from the cell border with '
                                   'a tolerance around a smooth background model, so white inside the figure stays), '
                                   'drop stray pieces, and place every cell with ONE scale and ONE anchor.')
    p.add_argument('inputs', nargs='+', help='sheet images and/or folders of drawings, in order')
    p.add_argument('--grid', default='1x1', help='COLSxROWS of every input image (default 1x1: one drawing per file)')
    p.add_argument('--out', help='output folder (default <first input>_cells beside it)')
    p.add_argument('--name', default='c', help='cell file prefix (default c -> c01.png)')
    p.add_argument('--cells', help='keep only these cells, 1-based over all inputs, e.g. 1-7')
    p.add_argument('--gutter', type=int, help='px trimmed from every cell side (default 1.2%% of the cell, min 2; 0 for single drawings)')
    p.add_argument('--crop', help='L,T,R,B trimmed from every cell, as fractions (<=1) or px')
    p.add_argument('--erase', action='append', help='[CELL:]X0,Y0,X1,Y1 made transparent before keying (fractions or px)')
    p.add_argument('--key', choices=['auto', 'none'], default='auto', help='none: trust the drawings\' own alpha')
    p.add_argument('--tol', type=float, help='background colour tolerance (default: from the border noise, 16-70)')
    p.add_argument('--keep', choices=['largest', 'all', 'min-area'], default='largest',
                   help='largest: the main figure and pieces touching its --near zone (default); all: every piece; '
                        'min-area: pieces at least --min-area of the main figure')
    p.add_argument('--min-area', type=float, default=0.02, help='for --keep min-area: share of the main figure (0.02)')
    p.add_argument('--near', type=int, help='for --keep largest: px around the figure where pieces stay (default 2%% of the cell diagonal; 0 = none)')
    p.add_argument('--holes', type=float, default=0, help='also key enclosed background-coloured holes larger than this share of the figure (e.g. 0.01)')
    p.add_argument('--soften', type=float, default=0.7, help='matte edge blur sigma in px (0.7)')
    p.add_argument('--height', type=float, help='target figure height in px (default: keep the drawn size)')
    p.add_argument('--ref-height', type=float, help='treat this many sheet px as the figure height (match another sheet)')
    p.add_argument('--anchor', choices=['bottom', 'top', 'center'], default='bottom', help='the line kept fixed: feet (bottom), top, centre')
    p.add_argument('--mirror', action='store_true', help='flip horizontally')
    p.add_argument('--pad', type=int, default=8, help='transparent margin around the union of all figures (px)')
    p.add_argument('--json', help='also write cells.json here')

    p = sub.add_parser('audit', help='cells -> audit contact sheet + report',
                       description='Check a sequence before the user sees it: a contact sheet with an onion-skin row, '
                                   'and flags split into certain problems and things to look at.')
    p.add_argument('cells', help='cells.json, its folder, or a folder of PNG drawings')
    p.add_argument('--out', help='audit sheet (default <folder>/audit.jpg)')
    p.add_argument('--loop', action='store_true', help='a cycle: the first and last cells are neighbours')
    p.add_argument('--size-tol', type=float, default=0.12, help='size drift and height pop threshold (0.12 = 12%%)')
    p.add_argument('--foot-tol', type=float, default=0.05, help='anchor-line pop threshold, share of the figure height (0.05)')
    p.add_argument('--style-tol', type=float, default=28, help='brightness / saturation drift in levels of 255 (28)')
    p.add_argument('--strict', action='store_true', help='exit 1 when there are certain problems')
    p.add_argument('--json', help='write the flags here')

    p = sub.add_parser('time', help='drawings + timing -> exposure sheet',
                       description='Which drawing shows on every film frame: ones/twos/threes, holds, loops, and '
                                   'locks that put a named drawing exactly on a bar, beat, hit or time.')
    p.add_argument('source', help='cells.json, its folder, or a number of drawings')
    add_time_args(p)
    p.add_argument('--out', help='write the exposure sheet JSON here')
    p.add_argument('--json', help='same as --out')

    p = sub.add_parser('preview', help='exposure over a background with music -> mp4',
                       description='Render the exposure sheet over a background with the music, to judge the timing.')
    p.add_argument('source', help='an exposure sheet from time, or cells.json / its folder (then the timing options apply)')
    add_time_args(p)
    p.add_argument('--out', help='mp4 (default <cells folder>/preview.mp4)')
    p.add_argument('--bg', help="'#rrggbb', an image plate (cover-fitted), or video.mp4@SECONDS (default #1b1d22)")
    p.add_argument('--at', help='X,Y of the anchor in the frame, fractions (<=1) or px (default 0.5,0.88 for bottom)')
    p.add_argument('--height', type=float, help='figure height in the frame: px, or a fraction of the frame height (<=1)')
    p.add_argument('--size', help="WxH (default: the board's format, else 1920x1080)")
    p.add_argument('--audio', help="audio file, or none (default: the timing's track)")
    p.add_argument('--audio-start', type=float, help='seconds into the audio for the first frame (default: its film time)')
    p.add_argument('--burn', action='store_true', help='burn in film frame, timecode, bar.beat and the drawing')
    p.add_argument('--crf', type=int, default=20)
    p.add_argument('--preset', default='veryfast')
    p.add_argument('--json', help='write a report here')
    M.add_ffmpeg_arg(p)

    a = ap.parse_args()
    if not a.cmd:
        ap.print_help()
        sys.exit(2)
    need_libs()
    {'slice': cmd_slice, 'audit': cmd_audit, 'time': cmd_time, 'preview': cmd_preview}[a.cmd](a)


if __name__ == '__main__':
    main()
