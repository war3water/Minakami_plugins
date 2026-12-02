"""Beat check: do a rendered video's visual hits land on the music's beats?

Measures frame-to-frame change on a downscaled grey decode, finds the visual hits (local peaks of change that
stand clearly above their neighbourhood, so slow continuous motion does not count) and matches each one to the
beat grid. A hit is on the beat when it is within --tolerance frames of a beat frame (shifted --lead frames
earlier when the film cuts ahead of the beat on purpose); inside --eighths ranges half-beats count too.

It is a reference: it reports where the hits sit, and a film that breathes across the bar lines is meant to
score low. Give --min only when the film's timing calls for a pass mark (a beat-driven teaser): then it
reports PASS or FAIL and exits 1 below it.

Usage:
  python beatcheck.py <video> (--timing timing.json | --bpm N --offset S) [--beats-per-bar 4]
                      [--start S | --start-bar N] [--fps N] [--tolerance 1] [--lead 0] [--min PERCENT]
                      [--eighths A-B ...] [--json report.json] [--ffmpeg PATH]
Examples:
  python beatcheck.py out/film.mp4 --timing timing.json
  python beatcheck.py demos/r1/A.mp4 --timing board.json --start-bar 7     # a demo cut from bar 7 on
  python beatcheck.py cut.mp4 --bpm 133.007 --offset 0.16 --start 10.98664 --eighths 33-40

  --timing     a board.json (its "timing": the one source of truth), or a timing.json from analyze_audio.py;
               the report says which grid it used, and warns when a timing file disagrees with the board.json
               beside it
  Bars count from 1: bar 1 beat 1 is the first downbeat (offset); --start-bar 7 is bar 7's downbeat.
  --start      film time (seconds) of the video's first frame; --start-bar N = the downbeat of bar N
  --fps        read from the video when omitted
  --lead       the film's chosen lead in frames: 2 when it matches a reference that cuts 2 frames before the beat
  --eighths    bar ranges (inclusive, e.g. 33-40) or second ranges (57.9s-72.4s) where half-beats count
Exit code: 0 pass, 1 fail, 2 usage or decoding error.
"""
import argparse
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _media as M  # noqa: E402


def parse_ranges(specs, bpm, offset, bpb):
    out = []
    for spec in specs or []:
        for part in spec.split(','):
            part = part.strip()
            if not part:
                continue
            a, sep, b = part.partition('-')
            if not sep:
                sys.stderr.write('bad --eighths range %r (use A-B)\n' % part)
                sys.exit(2)
            if a.endswith('s') or b.endswith('s'):
                out.append((float(a.rstrip('s')), float(b.rstrip('s'))))
            else:
                out.append((M.bar_time(int(a), bpm, offset, bpb), M.bar_time(int(b) + 1, bpm, offset, bpb)))
    return out


def detect_hits(d, floor=4.0, ratio=2.5):
    """Indices i where the change arriving at frame i is a clear local peak."""
    np = M.np
    n = len(d)
    peaks = []
    for i in range(2, n - 2):
        if d[i] > floor and d[i] == d[i - 2:i + 3].max() and d[i] > ratio * np.median(d[max(1, i - 8):i + 9]):
            peaks.append(i)
    return peaks


def main():
    M.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('video')
    ap.add_argument('--timing', help='timing.json or board.json')
    ap.add_argument('--bpm', type=float)
    ap.add_argument('--offset', type=float, help='seconds of the first downbeat (bar 1 beat 1)')
    ap.add_argument('--beats-per-bar', type=int, default=None)
    ap.add_argument('--start', type=float, default=None, help="film time (s) of the video's first frame")
    ap.add_argument('--start-bar', type=int, default=None, help="the video's first frame is the downbeat of this bar")
    ap.add_argument('--fps', type=float, default=None)
    ap.add_argument('--tolerance', type=int, default=1, help='frames either side of a beat that still count')
    ap.add_argument('--lead', type=int, default=0, help='frames before the beat the film cuts on purpose (a house lead)')
    ap.add_argument('--min', type=float, default=None, help='optional pass mark, percent of hits on a beat')
    ap.add_argument('--eighths', action='append', default=[], help='bar range A-B (or 12.5s-20s) where half-beats count')
    ap.add_argument('--floor', type=float, default=4.0, help='minimum mean change (0-255) for a hit')
    ap.add_argument('--ratio', type=float, default=2.5, help='a hit must exceed this x the local median change')
    ap.add_argument('--width', type=int, default=480, help='analysis width in pixels')
    ap.add_argument('--json', help='write the report here')
    M.add_ffmpeg_arg(ap)
    a = ap.parse_args()
    M.need_numpy()
    np = M.np

    bpm, offset, bpb = a.bpm, a.offset, a.beats_per_bar
    source = 'the command line (--bpm/--offset)'
    if a.timing:
        T, source = M.load_timing_source(a.timing)
        bpm = bpm if bpm is not None else T.get('bpm')
        offset = offset if offset is not None else T.get('offset')
        bpb = bpb if bpb is not None else T.get('beatsPerBar')
        if a.bpm is not None or a.offset is not None or a.beats_per_bar is not None:
            source += ', with --bpm/--offset/--beats-per-bar given on top'
        if T.get('source') not in (None, 'music') and not a.bpm:
            sys.stderr.write('note: timing.source is %r; using its bpm/offset anyway\n' % T.get('source'))
        board = M.board_beside(a.timing) if 'separate' in source else None
        if board:
            try:
                BT = M.load_timing(board)
                diff = M.grid_differs(T, BT) if BT.get('bpm') else []
            except (OSError, ValueError, SystemExit):
                diff = []
            if diff:
                sys.stderr.write('WARNING: %s is on another beat grid than %s (%s). The board\'s timing is the source '
                                 'of truth: rerun with --timing %s\n' % (a.timing, board, '; '.join(diff), board))
    if bpm is None or offset is None:
        ap.error('give --timing (with bpm and offset) or --bpm and --offset')
    bpb = bpb or 4
    if a.start_bar is not None:
        start = M.bar_time(a.start_bar, bpm, offset, bpb)
    else:
        start = a.start or 0.0

    ff = M.find_ffmpeg(a.ffmpeg, near=[a.video])
    info = M.probe(a.video, ff)
    fps = a.fps or info['fps']
    if not fps:
        sys.stderr.write('could not read the frame rate of %s; pass --fps\n' % a.video)
        sys.exit(2)
    t0 = time.time()
    w, h = M.even_size(info['width'], info['height'], a.width)
    d, prev = [0.0], None
    for f in M.iter_frames(a.video, ff, w, h, gray=True):
        cur = f.astype(np.int16)
        if prev is not None:
            d.append(float(np.abs(cur - prev).mean()))
        prev = cur
    d = np.array(d)
    n = len(d)

    beat = 60.0 / bpm
    ranges = parse_ranges(a.eighths, bpm, offset, bpb)
    # beat (and allowed half-beat) frames in video frame numbers: frame = round((film t - start) * fps)
    t_lo, t_hi = start - beat, start + n / fps + beat
    k0, k1 = int(math.floor((t_lo - offset) / beat)), int(math.ceil((t_hi - offset) / beat))
    grid = []
    for k in range(k0, k1 + 1):
        t = offset + k * beat
        grid.append((t, False))
        th = t + beat / 2
        if any(lo <= th < hi for lo, hi in ranges):
            grid.append((th, True))
    gframes = [((t - start) * fps, t, half) for t, half in grid]

    peaks = detect_hits(d, a.floor, a.ratio)
    rows = []
    for i in peaks:
        gf, gt, half = min(gframes, key=lambda g: abs(i - g[0]))
        off = i - int(round(gf))
        film_t = start + i / fps
        rows.append({'frame': i, 'filmFrame': int(round(film_t * fps)), 't': round(i / fps, 3), 'filmT': round(film_t, 3),
                     'barBeat': M.barbeat(film_t, bpm, offset, bpb), 'change': round(float(d[i]), 1),
                     'beatFrame': int(round(gf)), 'beatBarBeat': M.barbeat(gt, bpm, offset, bpb) + ('&' if half else ''),
                     'offset': off, 'on': abs(off + a.lead) <= a.tolerance})
    on = sum(r['on'] for r in rows)
    pct = 100.0 * on / len(rows) if rows else 0.0
    ok = a.min is None or (bool(rows) and pct >= a.min)   # without --min it only reports

    name = os.path.basename(a.video)
    print('%s: %d frames at %g fps, film %s - %s (bar %s - %s), %.1f s to analyse'
          % (name, n, fps, M.timecode(start), M.timecode(start + n / fps), M.barbeat(start, bpm, offset, bpb),
             M.barbeat(start + (n - 1) / fps, bpm, offset, bpb), time.time() - t0))
    print('timing from %s' % source)
    print('grid %.3f BPM, first downbeat (bar 1 beat 1) %.3f s, %d/bar; tolerance +-%d frame%s%s%s'
          % (bpm, offset, bpb, a.tolerance, '' if a.tolerance == 1 else 's',
             (' around %d frame%s before the beat' % (a.lead, '' if a.lead == 1 else 's')) if a.lead else '',
             ('; half-beats count in ' + ', '.join('%.2f-%.2f s' % r for r in ranges)) if ranges else ''))
    if not rows:
        print('no visual hits found (nothing changes sharply)' + ('; FAIL' if a.min is not None else ''))
    else:
        if a.min is None:
            print('%d visual hits, %d on a beat (%.0f%%)' % (len(rows), on, pct))
        else:
            print('%d visual hits, %d on a beat (%.0f%%), need >= %.0f%%: %s' % (len(rows), on, pct, a.min, 'PASS' if ok else 'FAIL'))
        print('on the beat:  ' + ', '.join('f%d (%s)' % (r['frame'], r['barBeat']) for r in rows if r['on']))
        near = sorted(r['offset'] for r in rows if abs(r['offset']) <= 4)
        if len(near) >= 3:
            print('median hit sits %+d frames from its beat' % near[len(near) // 2])
        off_rows = [r for r in rows if not r['on']]
        if off_rows:
            print('off the beat (video frame, film time, bar.beat, change, nearest beat, frames early/late):')
            for r in off_rows:
                print('  f%-5d %s  %-10s change %5.1f  beat %-6s at f%-5d  %d frame%s %s'
                      % (r['frame'], M.timecode(r['filmT']), r['barBeat'], r['change'], r['beatBarBeat'], r['beatFrame'],
                         abs(r['offset']), '' if abs(r['offset']) == 1 else 's', 'early' if r['offset'] < 0 else 'late'))
    if a.json:
        M.write_json(a.json, {'video': a.video, 'fps': fps, 'frames': n, 'start': start, 'timingSource': source,
                              'bars': 'counted from 1: bar 1 beat 1 = offset', 'bpm': bpm, 'offset': offset,
                              'beatsPerBar': bpb, 'tolerance': a.tolerance, 'lead': a.lead, 'eighths': ranges, 'hits': rows,
                              'onBeat': on, 'pct': round(pct, 1), 'min': a.min, 'pass': ok,
                              'checks': '%.0f%% of hits on a beat' % pct})
        print('wrote ' + a.json)
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
