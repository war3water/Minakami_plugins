"""Analyse a reference film: its shots, pacing, how its cuts sit on the music, and its look (grade, texture,
frame, layout, transitions, camera), or compare another film with it.

Use it to learn what a reference does so the film can answer "like this" with its own pictures: its rhythm,
and when the user wants it, its look. How closely to follow it depends on whose film it is (the skill's
references/reference-video.md); never copy its footage, characters, or a distinctive protected look.

What it measures
  shots     hard cuts from a change score per frame (colour-histogram distance plus mean pixel change on a small
            decode), accepted as clear local peaks above an adaptive threshold (--ratio times the local median,
            at least --floor) at least --min-shot apart; then changes over several frames: dips through black
            or white, and dissolves and wipes of up to about a second (--no-gradual turns these off).
  per shot  a thumbnail, a palette, motion energy (0 = still, 1 = the picture changes by 8% or more per frame),
            the camera (static, pan, tilt, push in, pull out, handheld, drift, or animated: phase correlation of
            the whole frame and its quarters), how it starts (cut, dissolve, fade, wipe or push...) and, on
            music, whether it starts within --tolerance frames of a beat.
  look      from 24 frames at 960 px in the middle of shots: tone (black, mid and white points, contrast), colour
            (saturation, colourfulness, warmth, the shadow and highlight colour), texture (grain, detail, flat
            areas, flat graphic or photographic), letterbox, vignette and where the detail sits.
  overall   shot count, average and median length, shots per minute, variety and trend of the shot lengths,
            the tempo and share of cuts on a beat, a palette, a contact sheet, large stills (--stills) and
            motion strips (--strips) for reading type, drawing and movement by eye.
  --compare another film's analysis against this reference.json: each measure side by side, whether it is
            close, and what would close the gap. The tolerances are a guide for looking, not a pass mark.

Usage:
  python analyze_reference.py <video> --out <folder> [--compare reference.json] [--audio-timing]
                              [--board board.json] [--min-shot 0.25] [--floor 0.10] [--ratio 3.0]
                              [--no-gradual] [--tolerance 2] [--colors 5] [--stills 8] [--strips 4]
                              [--json report.json] [--ffmpeg PATH]
Examples:
  python analyze_reference.py assets/ref.mp4 --out reference          # run in the board folder
  python analyze_reference.py demos/r1/A.mp4 --out demos/r1/A_match --compare reference/reference.json

Writes <out>/reference.json: the `analysis` object for a brief reference in board.json (paths relative to the
board folder when --out is inside one: the board.json found above --out, or --board), with `match` when
comparing; thumbnails <out>/<name>_sNN.jpg, the sheet <out>/<name>_sheet.jpg, stills <out>/<name>_lookNN.jpg
and strips <out>/<name>_stripNN.jpg. --audio-timing also writes the full timing object to <out>/timing.json.
Exit code 0, or 2 on a usage or decoding error.
"""
import argparse
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _media as M  # noqa: E402
import _look as L  # noqa: E402

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image = None

SW, SH = 80, 45          # cut and transition scores
CW, CH = 160, 90         # decode size; the camera moves are measured here


# ---------------------------------------------------------------- cuts

def histogram(fr):
    """Normalised 4x4x4 RGB histogram."""
    np = M.np
    q = (fr >> 6).astype(np.int32)
    idx = q[..., 0] * 16 + q[..., 1] * 4 + q[..., 2]
    h = np.bincount(idx.ravel(), minlength=64).astype(np.float32)
    return h / h.sum()


def change_scores(frames):
    """score[i]: how much the picture changes arriving at frame i (0..1), and the pixel part alone."""
    np = M.np
    n = len(frames)
    gray = frames.astype(np.float32).mean(axis=3)
    hists = np.stack([histogram(f) for f in frames])
    score, pix = np.zeros(n, np.float32), np.zeros(n, np.float32)
    if n > 1:
        pix[1:] = np.abs(np.diff(gray, axis=0)).mean(axis=(1, 2)) / 255.0
        hd = np.abs(np.diff(hists, axis=0)).sum(axis=1) / 2.0
        score[1:] = 0.5 * hd + 0.5 * np.minimum(1.0, pix[1:] * 2.5)
    return score, pix


def find_cuts(score, fps, min_shot=0.25, floor=0.10, ratio=3.0):
    np = M.np
    n = len(score)
    win = max(4, int(round(fps * 0.5)))
    cand = []
    for i in range(1, n):
        lo, hi = max(1, i - win), min(n, i + win + 1)
        nb = np.concatenate([score[lo:i], score[i + 1:hi]])
        base = float(np.median(nb)) if len(nb) else 0.0
        if score[i] >= floor and score[i] >= ratio * base + 0.02 and score[i] >= score[max(1, i - 2):i + 3].max():
            cand.append((float(score[i]), i))
    min_f = max(1, int(round(min_shot * fps)))
    taken = []
    for s, i in sorted(cand, reverse=True):     # strongest first; no two cuts closer than the minimum shot
        if i >= min_f and all(abs(i - j) >= min_f for j in taken) and n - i >= 1:
            taken.append(i)
    return sorted(taken)


# ---------------------------------------------------------------- colour

def kmeans(px, k, iters=12, seed=1):
    """Plain k-means on (n, 3) float pixels with k-means++ seeding (fixed seed: same input, same palette).
    Returns (centres sorted by weight, weights)."""
    np = M.np
    rng = np.random.RandomState(seed)
    if len(px) > 6000:
        px = px[rng.choice(len(px), 6000, replace=False)]
    k = max(1, min(k, len(px)))
    c = [px[rng.randint(len(px))]]
    for _ in range(1, k):
        d = np.min(((px[:, None, :] - np.array(c)[None]) ** 2).sum(axis=2), axis=1)
        if d.sum() <= 0:
            break
        c.append(px[rng.choice(len(px), p=d / d.sum())])
    c = np.array(c, np.float32)
    for _ in range(iters):
        lab = np.argmin(((px[:, None, :] - c[None]) ** 2).sum(axis=2), axis=1)
        for j in range(len(c)):
            m = px[lab == j]
            if len(m):
                c[j] = m.mean(axis=0)
    lab = np.argmin(((px[:, None, :] - c[None]) ** 2).sum(axis=2), axis=1)
    w = np.bincount(lab, minlength=len(c)).astype(np.float32) / len(px)
    order = np.argsort(-w)
    return c[order], w[order]


def to_hex(c):
    return '#%02x%02x%02x' % tuple(int(max(0, min(255, round(v)))) for v in c)


def palette(px, k):
    c, w = kmeans(px.reshape(-1, 3).astype(M.np.float32), k)
    out = []
    for col, wt in zip(c, w):          # drop near-duplicates and specks
        if wt < 0.02 and out:
            continue
        if any(sum(abs(int(round(col[j])) - int(x[1:][2 * j:2 * j + 2], 16)) for j in range(3)) < 24 for x in out):
            continue
        out.append(to_hex(col))
    return out


# ---------------------------------------------------------------- output

def thumb(video, ff, t, out, width=320):
    r = subprocess.run([ff, '-v', 'error', '-y', '-ss', '%.4f' % max(0.0, t), '-i', video, '-frames:v', '1',
                        '-vf', 'scale=%d:-2' % width, '-q:v', '3', out], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return r.returncode == 0 and os.path.isfile(out)


def contact_sheet(thumbs, labels, out, ff, cols=6):
    """A grid of the shot thumbnails with their labels (Pillow when present, else numpy and the pixel font)."""
    np = M.np
    tiles = []
    for p in thumbs:
        try:
            tiles.append(M.load_image(p, ff, 320, 180))
        except Exception:
            tiles.append(np.zeros((180, 320, 3), np.uint8))
    if not tiles:
        return None
    gap, lab_h = 4, 22
    cols = max(1, min(cols, len(tiles)))
    rows = (len(tiles) + cols - 1) // cols
    W, H = cols * 320 + (cols + 1) * gap, rows * (180 + lab_h) + (rows + 1) * gap
    img = np.empty((H, W, 3), np.uint8)
    img[:] = (18, 18, 18)
    pos = []
    for k, t in enumerate(tiles):
        x, y = gap + (k % cols) * (320 + gap), gap + (k // cols) * (180 + lab_h + gap)
        img[y:y + 180, x:x + 320] = t
        pos.append((x, y + 180 + 4))
    if Image is not None:
        im = Image.fromarray(img)
        dr = ImageDraw.Draw(im)
        try:
            font = ImageFont.load_default(size=14)
        except TypeError:
            font = ImageFont.load_default()
        for (x, y), l in zip(pos, labels):
            dr.text((x + 3, y - 1), l, fill=(235, 235, 235), font=font)
        im.save(out, quality=88)
        return out
    for (x, y), l in zip(pos, labels):
        M.draw_text_px(img, x + 3, y + 1, l, scale=2)
    import sheet  # its PNG writer and the ffmpeg JPEG path
    return sheet.save_without_pillow(img, out, ff)


def find_board(folder):
    d = os.path.abspath(folder)
    while True:
        if os.path.isfile(os.path.join(d, 'board.json')):
            return d
        p = os.path.dirname(d)
        if p == d:
            return None
        d = p


def decode(video, ff, fps):
    """Every frame at 160x90: small RGB frames (80x45) for the cut and transition scores, and the camera step
    between each pair of frames (from the 160x90 grey picture)."""
    np = M.np
    small, steps = [], [None]
    prev = None
    for fr in M.iter_frames(video, ff, CW, CH, gray=False):
        f32 = fr.astype(np.float32)
        small.append(f32.reshape(SH, 2, SW, 2, 3).mean(axis=(1, 3)).round().astype(np.uint8))
        g = f32 @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        if prev is not None:
            steps.append(L.camera_step(prev, g))
        prev = g
    return np.stack(small), steps


def sample_frames(video, ff, times, width, info):
    np = M.np
    w, h = M.even_size(info['width'] or 1920, info['height'] or 1080, width)
    out = []
    for t in times:
        r = subprocess.run([ff, '-v', 'error', '-ss', '%.4f' % max(0.0, t), '-i', video, '-frames:v', '1', '-an',
                            '-vf', 'scale=%d:%d:flags=area,format=rgb24' % (w, h), '-c:v', 'rawvideo', '-f', 'image2pipe', '-'],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if len(r.stdout) >= w * h * 3:
            out.append(np.frombuffer(r.stdout[:w * h * 3], np.uint8).reshape(h, w, 3))
    return out


def pick_times(shots, fps, nbins, edge=3):
    """One time per bin of the film: the middle of the longest shot in it (away from transitions)."""
    if not shots:
        return []
    n = shots[-1][1]
    out, used = [], set()
    for b in range(nbins):
        lo, hi = n * b / nbins, n * (b + 1) / nbins
        best = None
        for k, (f0, f1) in enumerate(shots):
            ov = min(f1, hi) - max(f0, lo)
            if ov > 0 and k not in used and (best is None or f1 - f0 > shots[best][1] - shots[best][0]):
                best = k
        if best is None:
            continue
        used.add(best)
        f0, f1 = shots[best]
        a, b2 = f0 + min(edge, (f1 - f0) // 3), f1 - min(edge, (f1 - f0) // 3)
        mid = max(a, min(b2, (max(f0, lo) + min(f1, hi)) / 2.0))
        out.append((best, mid / fps))
    return out


def strip_image(video, ff, shot_rows, picks, fps, out, stem, tmp):
    """A strip of 6 frames across the first second of each picked shot: how things enter and move."""
    paths = []
    for j, k in enumerate(picks):
        r = shot_rows[k]
        f0, f1 = r['from'], r['to']
        span = min(1.2, f1 - f0 - 1.0 / fps)
        tiles, labels = [], []
        for i in range(6):
            t = f0 + span * i / 5.0
            p = os.path.join(tmp, 'st_%d_%d.jpg' % (j, i))
            if thumb(video, ff, t, p):
                tiles.append(p)
                labels.append('s%02d +%.2fs' % (k + 1, t - f0))
        if tiles:
            sp = os.path.join(out, '%s_strip%02d.jpg' % (stem, k + 1))
            if contact_sheet(tiles, labels, sp, ff, cols=6):
                paths.append(sp)
    return paths


def main():
    M.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('video')
    ap.add_argument('--out', required=True, help='folder for reference.json, thumbnails and the sheet')
    ap.add_argument('--compare', metavar='REFERENCE_JSON',
                    help="compare this film's measures with a reference's reference.json (a demo or cut against its reference)")
    ap.add_argument('--audio-timing', action='store_true', help="also write the reference's full timing object to <out>/timing.json")
    ap.add_argument('--board', help='board.json whose folder the paths are relative to (default: found above --out)')
    ap.add_argument('--min-shot', type=float, default=0.25, help='shortest shot in seconds (default 0.25)')
    ap.add_argument('--floor', type=float, default=0.10, help='lowest change score (0..1) that can be a cut')
    ap.add_argument('--ratio', type=float, default=3.0, help='a cut must exceed this x the local median change')
    ap.add_argument('--no-gradual', action='store_true', help='find hard cuts only (no dissolves, fades or wipes)')
    ap.add_argument('--tolerance', type=int, default=2, help='frames from a beat that still count as on the beat')
    ap.add_argument('--colors', type=int, default=5, help='colours in the overall palette (3 per shot)')
    ap.add_argument('--stills', type=int, default=8, help='large stills for studying the look (default 8, 0 for none)')
    ap.add_argument('--strips', type=int, default=4, help='motion strips: 6 frames over the first second of the busiest shots (default 4)')
    ap.add_argument('--name', help='file name stem for thumbnails (default: the video name)')
    ap.add_argument('--json', help='write a detailed report (scores, bar.beat of every cut) here')
    M.add_ffmpeg_arg(ap)
    a = ap.parse_args()
    M.need_numpy()
    np = M.np
    t_start = time.time()

    ff = M.find_ffmpeg(a.ffmpeg, near=[a.video])
    info = M.probe(a.video, ff)
    if not info['has_video']:
        sys.stderr.write('%s has no video stream\n' % a.video)
        sys.exit(2)
    ref_an = None
    if a.compare:
        try:
            ref_an = json.load(open(a.compare, encoding='utf-8'))
            ref_an = ref_an.get('analysis', ref_an) if 'stats' not in ref_an else ref_an
        except (OSError, ValueError) as e:
            sys.stderr.write('cannot read %s: %s\n' % (a.compare, e))
            sys.exit(2)
    fps = info['fps'] or 25.0
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    stem = a.name or os.path.splitext(os.path.basename(a.video))[0]
    stem = ''.join(ch if ch.isalnum() or ch in '-_' else '_' for ch in stem)[:40] or 'ref'
    board_dir = os.path.dirname(os.path.abspath(a.board)) if a.board else find_board(out)

    def rel(p):
        r = M.rel_to(p, board_dir) if board_dir else None
        return r if r else M.rel_to(p, out)

    # 1. decode small, score every frame, find the cuts and the gradual changes
    frames, steps = decode(a.video, ff, fps)
    n = len(frames)
    duration = n / fps
    score, pix = change_scores(frames)
    cuts = find_cuts(score, fps, a.min_shot, a.floor, a.ratio)
    gradual = []
    if not a.no_gradual:
        gradual, cuts = L.find_gradual(frames, pix, cuts, fps, a.min_shot, score)
    trans = {}                                    # first frame of a shot -> (name, frames it took)
    for i in cuts:
        trans[i] = (L.classify_transition(frames, i - 1, i, fps), 1)
    for mid, f0, f1 in gradual:
        trans[mid] = (L.classify_transition(frames, f0, f1, fps), f1 - f0 + 1)
    bounds = [0] + sorted(trans) + [n]
    shots = [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)]
    busy = set()                                  # frames inside a gradual transition: not camera moves
    for mid, f0, f1 in gradual:
        busy.update(range(f0, f1 + 1))

    # 2. the beat grid, when there is audio with a steady beat (analyze_audio's tempo and downbeat)
    grid, timing, beat_note = None, None, 'no audio'
    if info['has_audio']:
        import analyze_audio as AA
        try:
            devnull = open(os.devnull, 'w')
            old, sys.stdout = sys.stdout, devnull
            try:
                timing = AA.analyze(a.video, ff, fps=fps)
            finally:
                sys.stdout = old
                devnull.close()
            if timing.get('source') == 'music':
                grid = (float(timing['bpm']), float(timing['offset']), int(timing.get('beatsPerBar') or 4))
                beat_note = '%.2f BPM, confidence %.2f' % (grid[0], timing['analysis']['confidence'])
            else:
                beat_note = 'no steady beat (confidence %.2f)' % timing['analysis']['confidence']
        except SystemExit:
            beat_note = 'audio too short or unreadable'

    def on_beat(f):
        if not grid:
            return None, None
        t = f / fps
        beat = 60.0 / grid[0]
        k = round((t - grid[1]) / beat)
        off = (t - (grid[1] + k * beat)) * fps
        return abs(off) <= a.tolerance + 1e-6, round(off, 2)

    # 3. per shot: thumbnail, palette, motion, camera, how it starts, beat
    rows, thumbs, labels, all_px = [], [], [], []
    for k, (f0, f1) in enumerate(shots):
        mid = (f0 + f1 - 1) / 2.0
        tp = os.path.join(out, '%s_s%02d.jpg' % (stem, k + 1))
        if not thumb(a.video, ff, mid / fps, tp):
            tp = None
        sub = frames[f0:f1:max(1, (f1 - f0) // 8)]
        px = sub.reshape(-1, 3)
        all_px.append(px[::max(1, len(px) // 4000)])
        inner = pix[f0 + 1:f1]
        motion = float(np.clip(inner.mean() / 0.08, 0, 1)) if len(inner) else 0.0
        ob, off = on_beat(f0) if k > 0 else (None, None)
        cam = L.camera_label([steps[i] for i in range(f0 + 1, f1) if i not in busy and steps[i] is not None], motion, fps)
        row = {'from': round(f0 / fps, 3), 'to': round(f1 / fps, 3)}
        if tp:
            row['thumb'] = rel(tp)
            thumbs.append(tp)
        row['palette'] = palette(px, 3)
        row['motion'] = round(motion, 2)
        row['camera'] = cam
        if k > 0:
            row['in'] = trans[f0][0]
        row['onBeat'] = ob
        rows.append((row, f0, off))
        mark = '' if ob is None else (' on beat' if ob else ' off %+.0ff' % off)
        labels.append('s%02d %s %.2fs%s' % (k + 1, M.timecode(f0 / fps), (f1 - f0) / fps, mark))

    lens = np.array([(f1 - f0) / fps for f0, f1 in shots])
    cut_flags = [r[0]['onBeat'] for r in rows[1:] if r[0]['onBeat'] is not None]
    trend = None
    if len(lens) >= 5:
        rk = np.argsort(np.argsort(lens)).astype(float)
        trend = round(float(np.corrcoef(np.arange(len(lens)), rk)[0, 1]), 2)
    stats = {'shots': len(shots), 'avg': round(float(lens.mean()), 2), 'median': round(float(np.median(lens)), 2),
             'cpm': round(len(shots) / duration * 60.0, 1),
             'cv': round(float(lens.std() / lens.mean()), 2) if len(lens) > 1 else 0.0,
             'trend': trend,
             'bpm': round(grid[0], 2) if grid else None,
             'onBeat': round(sum(cut_flags) / float(len(cut_flags)), 2) if cut_flags else None}
    if grid:
        stats['medianBeats'] = round(stats['median'] * grid[0] / 60.0, 2)
        offs = np.array([r[2] for r in rows[1:] if r[2] is not None])
        near = offs[np.abs(offs) <= 4] if len(offs) else offs
        if len(offs):
            stats['nearBeat'] = round(len(near) / float(len(offs)), 2)   # within 4 frames, either side
        if len(near) >= 3:
            stats['beatLead'] = round(float(np.median(near)), 1)        # frames; negative = before the beat
    overall = palette(np.concatenate(all_px), a.colors)
    sheet_path = os.path.join(out, '%s_sheet.jpg' % stem)
    sheet_path = contact_sheet(thumbs, labels, sheet_path, ff) if thumbs else None

    # 4. the look: tone, colour, texture, frame, layout from large frames in the middle of shots
    look_t = pick_times(shots, fps, 24)
    look = L.measure_look(sample_frames(a.video, ff, [t for _, t in look_t], 960, info)) if look_t else {}
    tcount, ccount = {}, {}
    for r in rows:
        if 'in' in r[0]:
            tcount[r[0]['in']] = tcount.get(r[0]['in'], 0) + 1
        ccount[r[0]['camera']] = ccount.get(r[0]['camera'], 0) + 1
    look['transitions'] = tcount
    look['camera'] = ccount
    stills, strips = [], []
    if a.stills > 0:
        for j, (k, t) in enumerate(pick_times(shots, fps, a.stills)):
            sp = os.path.join(out, '%s_look%02d.jpg' % (stem, j + 1))
            if thumb(a.video, ff, t, sp, width=1280):
                stills.append(rel(sp))
    if a.strips > 0:
        import tempfile
        cand = sorted([k for k, (f0, f1) in enumerate(shots) if (f1 - f0) / fps >= 0.5],
                      key=lambda k: -float(pix[shots[k][0] + 1:min(shots[k][1], shots[k][0] + int(fps))].mean() if shots[k][1] - shots[k][0] > 2 else 0))
        picks = sorted(cand[:a.strips])
        with tempfile.TemporaryDirectory() as tmp:
            strips = [rel(p) for p in strip_image(a.video, ff, [r[0] for r in rows], picks, fps, out, stem, tmp)]
    look['words'] = L.look_words(look) + [
        'transitions: ' + (', '.join('%s %d' % kv for kv in sorted(tcount.items(), key=lambda kv: -kv[1])) or 'none (one shot)'),
        'camera: ' + ', '.join('%s %d' % kv for kv in sorted(ccount.items(), key=lambda kv: -kv[1]))]
    if stills:
        look['stills'] = stills
    if strips:
        look['strips'] = strips

    analysis = {'duration': round(duration, 3), 'fps': round(fps, 3), 'stats': stats, 'palette': overall}
    if sheet_path:
        analysis['sheet'] = rel(sheet_path)
    analysis['look'] = look
    if timing:
        snd = {'music': timing.get('source') == 'music'}
        if snd['music']:
            snd['bpm'] = round(float(timing['bpm']), 2)
        snd['sections'] = [{'name': s['name'], 'from': s['from'], 'to': s['to']} for s in timing.get('sections') or []]
        snd['hits'] = [{'t': h['t'], 'label': h['label']} for h in timing.get('hits') or [] if h.get('strength', 1) >= 2]
        analysis['sound'] = snd
    else:
        analysis['sound'] = {'music': False, 'note': beat_note}
    analysis['shots'] = [r[0] for r in rows]
    if ref_an:
        mrows = L.compare(ref_an, analysis)
        analysis['match'] = {'against': os.path.relpath(os.path.abspath(a.compare), board_dir).replace(os.sep, '/') if board_dir else a.compare,
                             'close': sum(1 for r in mrows if r['close']), 'of': len(mrows), 'rows': mrows}
    M.write_json(os.path.join(out, 'reference.json'), analysis)
    if a.audio_timing and timing:
        M.write_json(os.path.join(out, 'timing.json'), timing)

    # 5. summary
    el = time.time() - t_start
    print('%s: %s, %d frames at %g fps, %dx%d; %.1f s to analyse'
          % (os.path.basename(a.video), M.timecode(duration), n, fps, info['width'] or 0, info['height'] or 0, el))
    print('%d shots: average %.2f s, median %.2f s, shortest %.2f s, longest %.2f s, %.1f shots per minute'
          % (len(shots), stats['avg'], stats['median'], lens.min(), lens.max(), stats['cpm']))
    if trend is not None:
        print('  shot lengths vary %s (cv %.2f)%s' % ('a lot' if stats['cv'] > 0.8 else 'little' if stats['cv'] < 0.35 else 'moderately', stats['cv'],
              '; the cutting speeds up over the film' if trend < -0.35 else '; shots get longer over the film' if trend > 0.35 else ''))
    if grid:
        print('music: %s; %d of %d cuts within %d frames of a beat (%.0f%%); median shot %.1f beats'
              % (beat_note, sum(cut_flags), len(cut_flags), a.tolerance, 100.0 * (stats['onBeat'] or 0), stats['medianBeats']))
        offs = np.array([r[2] for r in rows[1:] if r[2] is not None])
        near = offs[np.abs(offs) <= 4] if len(offs) else offs
        if len(near) >= 3 and abs(float(np.median(near))) >= 0.75:
            med = float(np.median(near))
            print('  the cuts near a beat sit a median %+.1f frames from it: they %s the measured attack consistently'
                  % (med, 'lead' if med < 0 else 'trail'))
    else:
        print('music: %s; no beat check' % beat_note)
    print('palette: ' + ' '.join('%s %s' % (c, L.hue_name(c)) for c in overall))
    for line in look['words']:
        print(line)
    print('motion: ' + ' '.join('%.1f' % r[0]['motion'] for r in rows))
    print('wrote %s (%d thumbnails%s%s)' % (os.path.join(a.out, 'reference.json'), len(thumbs),
                                            ', sheet ' + os.path.basename(sheet_path) if sheet_path else '',
                                            ', %d stills and %d motion strips to look at' % (len(stills), len(strips)) if stills or strips else ''))
    if ref_an:
        m = analysis['match']
        print('\ncompared with %s: %d of %d measures close' % (a.compare, m['close'], m['of']))
        w = max(len(r['what']) for r in m['rows']) if m['rows'] else 10
        for r in m['rows']:
            print('  %s %-*s  ref %-30s ours %-30s %s' % ('=' if r['close'] else '≠', w, r['what'], r['ref'][:30], r['ours'][:30], r['hint']))
        print('The measures describe; judge the match by eye on the stills too.')
    elif board_dir:
        print('paths are relative to the board folder %s: paste the object as the reference\'s "analysis"' % board_dir)
    if not ref_an:
        print('Study its pacing, structure and look; never copy its footage, characters or a distinctive protected look.')
    if a.json:
        det = []
        for (row, f0, off), (s0, s1) in zip(rows, shots):
            d = {'shot': len(det) + 1, 'frame': s0, 'frames': s1 - s0, 'score': round(float(score[s0]), 3)}
            if s0 in trans:
                d['transition'], d['transitionFrames'] = trans[s0]
            if grid:
                d['barBeat'] = M.barbeat(s0 / fps, *grid)
                d['beatOffsetFrames'] = off
            det.append(d)
        M.write_json(a.json, {'video': a.video, 'analysis': analysis, 'cuts': det, 'music': beat_note,
                              'timing': {k: v for k, v in (timing or {}).items() if k != 'analysis'} or None,
                              'settings': {'minShot': a.min_shot, 'floor': a.floor, 'ratio': a.ratio,
                                           'tolerance': a.tolerance}})


if __name__ == '__main__':
    main()
