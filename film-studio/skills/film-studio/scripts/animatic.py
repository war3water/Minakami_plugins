"""Animatic: the storyboard frames timed to the film's track, as one MP4 the board plays as a cut.

Every shot becomes a still for exactly its frame span (frames round(from*fps) .. round(to*fps)-1) at the board's
format size and fps, over the board's audio track. PNG/JPG/WebP frames are letterboxed to the format; SVG frames
are rasterised with the headless browser; a shot without a frame becomes a card with its id, time, picture,
on-screen text and motion (drawn by the browser, or plainly without one). Time not covered by a shot is black.
Output: H.264 yuv420p, limited range, BT.709, AAC audio.

Usage:
  python animatic.py <board.json> [--out cuts/animatic.mp4] [--add] [--burn] [--label Animatic]
                     [--crf 20] [--preset veryfast] [--json report.json] [--ffmpeg PATH]
Examples:
  python animatic.py .film-studio/dfs/board.json --add            # writes cuts/animatic_v4.mp4, adds cut v4
  python animatic.py .film-studio/dfs/board.json --burn --out cuts/animatic_burn.mp4

  --add    append the cut {"id": "v<next>", "label": "Animatic", "video": ..., "round": <current>} to board.json.
           Without --out it writes cuts/animatic_<id>.mp4, so an earlier cut's file never changes in place.
  --burn   burn a small strip into each frame: shot id and version, film timecode, frame and bar.beat
  --out    relative to the board folder unless absolute (default cuts/animatic.mp4)
Exit code 0, or 2 on a usage or encoding error.
"""
import argparse
import base64
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _media as M  # noqa: E402

RASTER = ('.png', '.jpg', '.jpeg', '.webp', '.bmp', '.gif')
FONTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'fonts')


def font_face(name, file, weight):
    p = os.path.join(FONTS, file)
    if not os.path.isfile(p):
        return ''
    with open(p, 'rb') as f:
        data = base64.b64encode(f.read()).decode('ascii')
    return "@font-face{font-family:'%s';src:url(data:font/woff2;base64,%s) format('woff2');font-weight:%s}" % (name, data, weight)


_CSS = None


def card_css():
    global _CSS
    if _CSS is None:
        _CSS = (font_face('Plex', 'plex-sans.woff2', '100 700') + font_face('Plex Mono', 'plex-mono-500.woff2', 500) +
                font_face('Plex Cond', 'plex-sans-condensed-600.woff2', 600))
    return _CSS


def card_html(shot, scene, w, h, grid, fps, lang):
    """A storyboard card for a shot without a frame: the board's paper look, readable at a glance."""
    e = lambda s: html.escape(str(s))
    t0, t1 = float(shot.get('from', 0)), float(shot.get('to', 0))
    when = '%s – %s' % (M.timecode(t0), M.timecode(t1))
    if grid:
        when += ' · bar ' + M.barbeat(t0, *grid)
    texts = shot.get('text') or []
    if isinstance(texts, str):
        texts = [texts]
    chips = ''.join('<span class="chip">“%s”</span>' % e(x) for x in texts)
    rows = ''
    for key, lab in (('motion', 'Motion' if lang != 'zh' else '运动'), ('hit', 'Hit' if lang != 'zh' else '重拍'),
                     ('transition', 'Cut' if lang != 'zh' else '转场')):
        if shot.get(key):
            rows += '<div class="row"><b>%s</b><span>%s</span></div>' % (lab, e(shot[key]))
    s = w / 1920.0
    return ('<!doctype html><html><head><meta charset="utf-8"><style>%s'
            'html,body{margin:0;width:%dpx;height:%dpx;overflow:hidden;background:#f1ede4;color:#17181b}'
            'body{font-family:Plex,"Segoe UI","Microsoft YaHei","PingFang SC","Noto Sans CJK SC",sans-serif;'
            'box-sizing:border-box;padding:%dpx %dpx;display:flex;flex-direction:column;gap:%dpx}'
            '.top{display:flex;align-items:baseline;gap:%dpx;font-family:"Plex Mono",Consolas,monospace;font-size:%dpx;color:#55565c}'
            '.id{font-family:"Plex Cond","Plex",sans-serif;font-weight:600;font-size:%dpx;color:#17181b;letter-spacing:.01em}'
            '.tag{margin-left:auto;border:2px solid #b8b2a6;border-radius:%dpx;padding:%dpx %dpx;font-size:%dpx;color:#77736b}'
            '.scene{font-size:%dpx;color:#77736b;margin-top:-%dpx}'
            '.pic{font-size:%dpx;line-height:1.22;font-weight:500;max-width:88%%;flex:1;display:-webkit-box;'
            '-webkit-line-clamp:6;-webkit-box-orient:vertical;overflow:hidden}'
            '.chips{display:flex;flex-wrap:wrap;gap:%dpx}'
            '.chip{background:#17181b;color:#f1ede4;padding:%dpx %dpx;border-radius:%dpx;font-size:%dpx;font-weight:600}'
            '.row{display:flex;gap:%dpx;font-size:%dpx;color:#3a3b40}.row b{font-family:"Plex Mono",monospace;font-weight:500;'
            'color:#8a857b;min-width:%dpx;font-size:.8em;padding-top:.2em;text-transform:uppercase}'
            '.rule{height:3px;background:#17181b;opacity:.85}'
            '</style></head><body>'
            '<div class="top"><span class="id">%s</span><span>v%s</span><span>%s</span><span class="tag">%s</span></div>'
            '<div class="scene">%s</div><div class="rule"></div>'
            '<div class="pic">%s</div><div class="chips">%s</div>%s</body></html>'
            % (card_css(), w, h, 96 * s, 120 * s, 28 * s, 28 * s, 30 * s, 92 * s, 40 * s, 6 * s, 14 * s, 24 * s,
               32 * s, 14 * s, 64 * s, 16 * s, 12 * s, 22 * s, 10 * s, 40 * s, 22 * s, 32 * s, 150 * s,
               e(shot.get('id', '?')), e(shot.get('v', 1)), e(when),
               'no frame yet' if lang != 'zh' else '尚无画面',
               e(((scene or {}).get('id', '') + '  ' + (scene or {}).get('title', '')).strip()),
               e(shot.get('picture') or ''), chips, rows))


def plain_card(shot, w, h, grid):
    """A card without a browser: pixel-font text on paper."""
    np = M.np
    img = np.empty((h, w, 3), np.uint8)
    img[:] = (241, 237, 228)
    sc = max(2, int(round(5 * w / 1920.0)))
    ink = (23, 24, 27)
    x0, y = int(w * 0.06), int(h * 0.09)
    M.draw_text_px(img, x0, y, str(shot.get('id', '?')), scale=sc * 2, color=ink)
    t0, t1 = float(shot.get('from', 0)), float(shot.get('to', 0))
    meta = '%s - %s' % (M.timecode(t0), M.timecode(t1)) + ((' BAR ' + M.barbeat(t0, *grid)) if grid else '')
    M.draw_text_px(img, x0, y + 7 * sc * 2 + sc * 4, meta, scale=sc - 1 if sc > 2 else sc, color=(85, 86, 92))
    y += 7 * sc * 2 + sc * 16
    maxc = int((w * 0.88) / (6 * sc))
    for line in M.wrap_px(shot.get('picture') or '', maxc)[:8]:
        M.draw_text_px(img, x0, y, line, scale=sc, color=ink)
        y += 10 * sc
    texts = shot.get('text') or []
    for tx in ([texts] if isinstance(texts, str) else texts)[:4]:
        y += 4 * sc
        M.draw_text_px(img, x0, y, '"%s"' % tx, scale=sc, color=(140, 60, 40))
        y += 8 * sc
    return img


def strip_height(w):
    sc = max(2, int(round(3 * w / 1920.0)))
    return sc, 7 * sc + 2 * (3 * sc) + 2 * (3 * sc)


def burn_band(band, shot, f, fps, grid, total):
    """Burn into `band`, the bottom rows of a frame (strip_height rows): shot id and version, timecode, frame and
    bar.beat in a small dark box, and a thin progress line along the bottom edge."""
    h, w = band.shape[:2]
    sc, _ = strip_height(w)
    t = f / float(fps)
    label = '%s V%s  %s  F%d' % (shot.get('id', '--') if shot else '--', shot.get('v', 1) if shot else '-', M.timecode(t), f)
    if grid:  # the bar.beat the frame is in (no fractions: it counts like a sequencer)
        k = int(M.math.floor((t - grid[1]) / (60.0 / grid[0]) + 1e-6))
        label += '  %d.%d' % (k // grid[2] + 1, k % grid[2] + 1)
    pad = 3 * sc
    bw, bh = M.text_width_px(label, sc) + 2 * pad, 7 * sc + 2 * pad
    x0, y0 = 2 * pad, 0
    region = band[y0:y0 + bh, x0:x0 + bw]
    region[:] = (region.astype(M.np.uint16) * 3 // 10).astype(M.np.uint8)
    M.draw_text_px(band, x0 + pad, y0 + pad, label, scale=sc, color=(245, 245, 245))
    px = int(round(w * (f + 1) / float(total)))
    band[h - sc:h, :px] = (255, 214, 10)
    return band


def burned_frames(pic, shot, f0, f1, fps, grid, total):
    """BMP bytes for frames f0..f1-1 of a still with the burn-in strip. Only the bottom band changes per frame;
    BMP rows are stored bottom-up, so a frame is header + the new band + the still's cached upper rows."""
    h, w = pic.shape[:2]
    _, bandh = strip_height(w)
    base = M.bmp_bytes(pic)
    row = (w * 3 + 3) // 4 * 4
    upper = base[54 + bandh * row:]
    for f in range(f0, f1):
        band = burn_band(pic[h - bandh:].copy(), shot, f, fps, grid, total)
        bb = M.bmp_bytes(band)
        yield base[:54] + bb[54:] + upper


def next_cut_id(cuts):
    n = 0
    for c in cuts or []:
        m = re.match(r'^v(\d+)', str(c.get('id', '')))
        if m:
            n = max(n, int(m.group(1)))
    return 'v%d' % (n + 1)


def main():
    M.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('board', help='board.json')
    ap.add_argument('--out', help='output .mp4 (default cuts/animatic.mp4, or cuts/animatic_<id>.mp4 with --add)')
    ap.add_argument('--add', action='store_true', help='append the animatic to board.json "cuts"')
    ap.add_argument('--burn', action='store_true', help='burn shot id, timecode, frame and bar.beat into the picture')
    ap.add_argument('--label', default='Animatic', help='the cut label with --add')
    ap.add_argument('--crf', type=int, default=20)
    ap.add_argument('--preset', default='veryfast')
    ap.add_argument('--json', help='write a report (shots, frame spans, sources) here')
    M.add_ffmpeg_arg(ap)
    a = ap.parse_args()
    M.need_numpy()
    np = M.np

    bpath = os.path.abspath(a.board)
    if not os.path.isfile(bpath):
        ap.error('board not found: %s' % a.board)
    with open(bpath, 'r', encoding='utf-8') as f:
        board = json.load(f)
    folder = os.path.dirname(bpath)
    fmt = (board.get('brief') or {}).get('format') or {}
    W, H, fps = int(fmt.get('w') or 1920), int(fmt.get('h') or 1080), float(fmt.get('fps') or 30)
    W, H = W // 2 * 2, H // 2 * 2
    T = board.get('timing') or {}
    grid = (float(T['bpm']), float(T['offset']), int(T.get('beatsPerBar') or 4)) if T.get('bpm') and T.get('offset') is not None else None
    lang = board.get('lang', 'en')

    shots = []
    for sc in board.get('scenes') or []:
        for sh in sc.get('shots') or []:
            shots.append((float(sh.get('from', 0)), sh, sc))
    shots.sort(key=lambda x: x[0])
    if not shots:
        sys.stderr.write('board has no shots\n')
        sys.exit(2)
    duration = float(T.get('duration') or (board.get('brief') or {}).get('length') or 0) or max(float(s[1].get('to', 0)) for s in shots)
    total = int(round(duration * fps))

    # frame spans: exactly [round(from*fps), round(to*fps)), clipped, no overlaps
    spans, prev_end, warnings = [], 0, []
    for t0, sh, sc in shots:
        f0, f1 = int(round(t0 * fps)), int(round(float(sh.get('to', t0)) * fps))
        if f0 < prev_end:
            warnings.append('%s starts at frame %d, inside the previous shot (ends %d); clipped' % (sh.get('id'), f0, prev_end))
            f0 = prev_end
        f1 = min(f1, total)
        if f1 <= f0:
            warnings.append('%s has no frames left after clipping; skipped' % sh.get('id'))
            continue
        spans.append((f0, f1, sh, sc))
        prev_end = f1

    if a.out:
        out = a.out if os.path.isabs(a.out) else os.path.join(folder, a.out)
    else:
        cid = next_cut_id(board.get('cuts')) if a.add else None
        out = os.path.join(folder, 'cuts', 'animatic_%s.mp4' % cid if cid else 'animatic.mp4')
    out = os.path.abspath(out)
    rel_out = M.rel_to(out, folder)
    if a.add and rel_out is None:
        ap.error('--add needs --out inside the board folder (%s)' % folder)
    os.makedirs(os.path.dirname(out), exist_ok=True)

    ff = M.find_ffmpeg(a.ffmpeg, near=[bpath])
    audio = T.get('audio')
    audio_path = os.path.join(folder, audio) if audio else None
    if audio and not os.path.isfile(audio_path):
        warnings.append('timing.audio %s not found; the animatic is silent' % audio)
        audio_path = None
    t_start = time.time()

    # 1. pictures: one (H, W, 3) array per shot. SVG frames and frameless shots go through the browser in one batch.
    need_browser = [(f0, f1, sh, sc) for f0, f1, sh, sc in spans
                    if not (sh.get('frame') and os.path.splitext(sh['frame'])[1].lower() in RASTER
                            and os.path.isfile(os.path.join(folder, sh['frame'])))]
    tmp = tempfile.mkdtemp(prefix='film-animatic-')
    rendered, kinds = {}, {}
    browser_desc = 'not needed'
    if need_browser:
        with M.Browser() as b:
            browser_desc = b.desc if b.ok else 'none (%s)' % b.why
            if not b.ok:
                warnings.append('no headless browser: SVG frames and frameless shots become plain cards (%s)' % b.why)
            for f0, f1, sh, sc in need_browser:
                sid = sh.get('id', 'shot')
                fr = sh.get('frame')
                fpath = os.path.join(folder, fr) if fr else None
                png = os.path.join(tmp, '%s.png' % re.sub(r'[^\w.-]', '_', sid))
                try:
                    if fr and fpath and os.path.isfile(fpath) and fr.lower().endswith('.svg'):
                        if not b.ok:
                            raise RuntimeError(b.why)
                        b.shot(fpath, png, W, H, bg='#ffffff')
                        kinds[sid] = 'svg'
                    else:
                        if fr and not (fpath and os.path.isfile(fpath)):
                            warnings.append('%s: frame %s not found; drawn as a card' % (sid, fr))
                        elif fr:
                            warnings.append('%s: frame type %s not supported; drawn as a card' % (sid, os.path.splitext(fr)[1]))
                        if not b.ok:
                            raise RuntimeError(b.why)
                        b.shot(card_html(sh, sc, W, H, grid, fps, lang), png, W, H)
                        kinds[sid] = 'card'
                    rendered[sid] = png
                except RuntimeError as e:
                    kinds[sid] = 'plain card'
                    if b.ok:
                        warnings.append('%s: browser failed (%s); plain card' % (sid, e))

    def picture(sh):
        sid = sh.get('id', 'shot')
        if sid in rendered:
            return M.load_image(rendered[sid], ff, W, H)
        fr = sh.get('frame')
        if fr and os.path.splitext(fr)[1].lower() in RASTER and os.path.isfile(os.path.join(folder, fr)):
            kinds[sid] = 'image'
            return M.load_image(os.path.join(folder, fr), ff, W, H)
        kinds[sid] = 'plain card'
        return plain_card(sh, W, H, grid)

    # 2. encode: every frame goes to ffmpeg as a BMP through a pipe, so each cut lands on its exact frame.
    # (Letting ffmpeg repeat one picture per shot is faster, but its constant-frame-rate logic moves cuts by a frame.)
    black = np.zeros((H, W, 3), np.uint8)
    segs = []                        # (f0, f1, shot or None for a gap); pictures are made one at a time
    pos = 0
    for f0, f1, sh, sc in spans:
        if f0 > pos:
            segs.append((pos, f0, None))
        segs.append((f0, f1, sh))
        pos = f1
    if pos < total:
        segs.append((pos, total, None))
    tail = []
    if audio_path:
        tail += ['-i', audio_path, '-map', '0:v', '-map', '1:a', '-af', 'apad'] + M.aac_args()
    tail += M.h264_args(a.crf, a.preset) + ['-t', '%.6f' % (total / fps), out]
    proc = subprocess.Popen([ff, '-v', 'error', '-y'] + M.bmp_pipe_args(fps) + tail, stdin=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    sw, sh_ = 96, max(2, int(round(96 * H / float(W) / 2)) * 2)
    small = []                       # each picture at 96 px, for the check below
    try:
        for f0, f1, sh in segs:
            pic = picture(sh) if sh else black
            small.append(pic[::max(1, H // sh_), ::max(1, W // sw)][:sh_, :sw].mean(axis=2))
            if a.burn:
                for b in burned_frames(pic, sh, f0, f1, fps, grid, total):
                    proc.stdin.write(b)
            else:
                b = M.bmp_bytes(pic)
                for _ in range(f0, f1):
                    proc.stdin.write(b)
        proc.stdin.close()
    except (BrokenPipeError, OSError):
        pass
    err = proc.stderr.read().decode('utf-8', 'replace')
    proc.wait()
    shutil.rmtree(tmp, ignore_errors=True)
    if proc.returncode != 0:
        sys.stderr.write('ffmpeg failed:\n%s\n' % err.strip()[-800:])
        sys.exit(2)
    written = total
    report = [{'id': sh.get('id'), 'v': sh.get('v', 1), 'from': f0, 'to': f1, 'frames': f1 - f0,
               'source': kinds.get(sh.get('id'), '?'), 'frame': sh.get('frame')} for f0, f1, sh in segs if sh]

    # 3. check: decode small, and every boundary between two different pictures must change on its exact frame
    keep = int(sh_ * 0.82) if a.burn else sh_            # leave out the burn-in band
    dec = M.read_frames(out, ff, sw, sh_, gray=True).astype(np.int16)[:, :keep]
    d = np.abs(np.diff(dec, axis=0)).mean(axis=(1, 2)) if len(dec) > 1 else np.zeros(0)
    checked = bad = 0
    for k in range(1, len(segs)):
        f = segs[k][0]
        if np.abs(small[k][:keep] - small[k - 1][:keep]).mean() < 3 or f >= len(dec):
            continue                                      # same picture on both sides: no visible cut
        checked += 1
        lo, hi = max(1, f - 2), min(len(d), f + 2)
        win = d[lo - 1:hi]
        if not len(win) or int(np.argmax(win)) + lo != f:
            bad += 1
            warnings.append('cut into %s expected on frame %d, the picture changes on frame %d'
                            % ((segs[k][2] or {}).get('id', 'gap'), f, int(np.argmax(win)) + lo if len(win) else -1))
    if len(dec) != total:
        warnings.append('the file has %d frames, the board %d' % (len(dec), total))
    el = time.time() - t_start

    counts = {}
    for r in report:
        counts[r['source']] = counts.get(r['source'], 0) + 1
    print('%s: %d shots, %d frames (%s) at %dx%d %g fps, %s; %.1f s'
          % (rel_out or out, len(report), written, M.timecode(written / fps), W, H, fps,
             ', '.join('%d %s' % (v, k) for k, v in sorted(counts.items())), el))
    print('audio: %s; browser: %s%s' % (audio if audio_path else 'none', browser_desc, '; burn-in on' if a.burn else ''))
    print('check: %d frames; %d of %d cuts land on their exact frame' % (len(dec), checked - bad, checked))
    for w in warnings:
        print('WARNING: ' + w)

    if a.add:
        cid = next_cut_id(board.get('cuts'))
        cut = {'id': cid, 'label': a.label, 'video': rel_out, 'round': board.get('round'), 'offset': 0,
               'notes': 'Storyboard frames timed to the track' + (' (burn-in)' if a.burn else '')}
        board.setdefault('cuts', []).append(cut)
        tmpb = bpath + '.tmp'
        with open(tmpb, 'w', encoding='utf-8') as f:
            f.write(json.dumps(board, ensure_ascii=False, indent=2) + '\n')
        os.replace(tmpb, bpath)
        print('added cut %s "%s" (%s, round %s) to %s' % (cid, a.label, rel_out, board.get('round'), os.path.basename(bpath)))
    if a.json:
        M.write_json(a.json, {'board': a.board, 'out': rel_out or out, 'fps': fps, 'width': W, 'height': H,
                              'frames': written, 'seconds': round(el, 2), 'audio': audio, 'burn': a.burn,
                              'shots': report, 'warnings': warnings})


if __name__ == '__main__':
    main()
