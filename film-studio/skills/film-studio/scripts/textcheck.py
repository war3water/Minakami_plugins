"""Text check: is every word in a live demo readable, big enough and inside the safe area, on every frame?

Opens the live page as render_live.py does, steps through it (every --every seconds, plus each text's first
settled frame), and asks the page where its text is (window.__film.textBoxes(): DOM text is found on its
own; canvas text is reported by FilmLive.text, which film-kit.js's K.text calls for you). For each box it
screenshots the frame and measures:

  contrast   WCAG contrast between the text colour and the picture behind it, at the worst 10% of the
             background pixels (a light word over a sky with one bright cloud fails where an average passes);
             needs 4.5:1 for small text and 3:1 for large text (4% of the frame height or more)
  busy       how much the picture behind the words varies (detail and edges): busy pictures need a plate,
             a scrim or a calmer frame even when the average contrast is fine
  size       text smaller than --min-size pixels at 1080p is hard to read on a phone
  safe       outside the title-safe area (5% in from each edge), or cut off by the frame
  ui         with --platform reels|tiktok|shorts, under the app's own buttons and captions

Text that is still moving in (alpha below 0.95) is skipped on that frame; it is checked once it settles.

Usage:
  python textcheck.py <index.html> [--every 0.5] [--params JSON|file] [--min-size 24] [--platform reels]
                      [--out DIR] [--json report.json] [--root DIR] [--timeout 60]
Examples:
  python textcheck.py demos/r1/A/index.html
  python textcheck.py demos/r1/film/index.html --every 0.25 --out demos/r1/film_textcheck
  python textcheck.py demos/r2/B/index.html --params '{"accent": "#0a84ff"}' --platform reels

  --out    write a picture of each problem (the frame with the box outlined) into DIR
Needs Playwright for Python and Edge, Chrome or Chromium (as render_live.py), and numpy.
Exit code 0 when nothing fails (warnings allowed), 1 when some text fails, 2 on a usage or setup error.
"""
import argparse
import base64
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _media as M  # noqa: E402
import render_live as R  # noqa: E402


def parse_color(c):
    """(r, g, b), alpha from '#rrggbb', '#rrggbbaa', 'rgb()' or 'rgba()'; (None, 0) when unreadable."""
    if not c:
        return None, 0.0
    c = str(c).strip()
    if c.startswith('#'):
        h = c[1:]
        if len(h) == 8:
            return M.hex_rgb('#' + h[:6], None), int(h[6:], 16) / 255.0
        return M.hex_rgb(c, None), 1.0
    if c.startswith('rgb'):
        v = c[c.index('(') + 1:c.rindex(')')].replace('/', ' ').replace(',', ' ').split()
        try:
            rgb = tuple(int(round(float(x))) for x in v[:3])
            a = 1.0
            if len(v) > 3:
                a = float(v[3].rstrip('%')) / (100.0 if v[3].endswith('%') else 1.0)
            return rgb, a
        except ValueError:
            return None, 0.0
    return None, 0.0


def lin(rgb):
    np = M.np
    x = np.asarray(rgb, np.float32) / 255.0
    return np.where(x <= 0.03928, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def luminance(rgb):
    v = lin(rgb)
    return 0.2126 * v[..., 0] + 0.7152 * v[..., 1] + 0.0722 * v[..., 2]


def measure(img, box, rgb, H, alpha=1.0):
    """Contrast (median, worst 10%) and busyness of the background behind one text box. Translucent text
    (alpha < 1) is blended with the background first, as the eye sees it."""
    np = M.np
    h, w = img.shape[:2]
    pad = 0.12 * box['size']
    x0, y0 = int(max(0, box['x'] - pad)), int(max(0, box['y'] - pad))
    x1, y1 = int(min(w, box['x'] + box['w'] + pad)), int(min(h, box['y'] + box['h'] + pad))
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    crop = img[y0:y1, x0:x1].astype(np.float32)
    rgb = np.array(rgb, np.float32)
    if alpha < 0.99:
        d0 = np.sqrt(((crop - rgb) ** 2).sum(axis=2))
        far = crop[d0 > np.percentile(d0, 60)]
        bg0 = np.median(far, axis=0) if len(far) else np.median(crop.reshape(-1, 3), axis=0)
        rgb = alpha * rgb + (1 - alpha) * bg0
    d = np.sqrt(((crop - rgb) ** 2).sum(axis=2))
    bg = crop[d > 90]
    if len(bg) < 20:
        bg = crop[d > 45]
    if len(bg) < 20:
        return {'contrast': None, 'worst': None, 'busy': 0.0, 'bgShare': 0.0}
    lt = float(luminance(rgb))
    lb = luminance(bg)
    c = (np.maximum(lb, lt) + 0.05) / (np.minimum(lb, lt) + 0.05)
    # busy: spread of the background's brightness plus how much of it is edges
    y = 0.2126 * crop[..., 0] + 0.7152 * crop[..., 1] + 0.0722 * crop[..., 2]
    mask = d > 90
    gx = np.abs(np.diff(y, axis=1))
    gy = np.abs(np.diff(y, axis=0))
    edges = ((gx[:-1, :] > 24) | (gy[:, :-1] > 24)) & mask[:-1, :-1]
    edge_share = float(edges.sum()) / max(1, int(mask[:-1, :-1].sum()))
    busy = (float(np.std(y[mask]) / 255.0) if mask.sum() > 1 else 0.0) + 0.5 * edge_share
    return {'contrast': round(float(np.median(c)), 2), 'worst': round(float(np.percentile(c, 10)), 2),
            'busy': round(busy, 3), 'bgShare': round(len(bg) / float(crop.shape[0] * crop.shape[1]), 2),
            'bgColor': '#%02x%02x%02x' % tuple(int(v) for v in np.median(bg, axis=0))}


def ui_zones(platform, w, h):
    p = (platform or '').lower()
    table = {'reels': (0.20, 0.12, 0.10), 'tiktok': (0.22, 0.14, 0.09), 'shorts': (0.19, 0.13, 0.08)}
    if p not in table:
        return []
    b, r, t = table[p]
    return [((0, h * (1 - b), w, h), 'its caption and handle area'), ((w * (1 - r), h * 0.35, w, h * (1 - b)), 'its buttons'),
            ((0, 0, w, h * t), 'its top bar')]


def main():
    M.utf8_stdout()
    ap = argparse.ArgumentParser(description='Check that the text in a live demo reads on every frame.')
    ap.add_argument('page')
    ap.add_argument('--every', type=float, default=0.5, help='seconds between checked frames (default 0.5)')
    ap.add_argument('--params', help='param values: a JSON object or a file (a saved tweak works too)')
    ap.add_argument('--min-size', type=float, default=24, help='smallest text height in px at 1080p (default 24)')
    ap.add_argument('--platform', help='reels, tiktok or shorts: also flag text under the app UI')
    ap.add_argument('--out', help='write a picture of each problem here')
    ap.add_argument('--json', help='write the report here')
    ap.add_argument('--root', help='folder the local server serves (default: the board folder above the page)')
    ap.add_argument('--timeout', type=float, default=60)
    a = ap.parse_args()
    M.need_numpy()
    np = M.np
    page_path = os.path.abspath(a.page)
    if not os.path.isfile(page_path):
        ap.error('page not found: %s' % a.page)
    if not M.have_playwright():
        sys.stderr.write('textcheck.py needs Playwright for Python: python -m pip install playwright\n')
        sys.exit(2)
    params = R.load_params(a.params)
    root = os.path.abspath(a.root) if a.root else R.default_root(page_path)
    rel = M.rel_to(page_path, root)
    if rel is None:
        ap.error('the page is not inside --root %s' % root)
    from urllib.parse import quote
    httpd = R.start_server(root)
    url = 'http://127.0.0.1:%d/%s?capture' % (httpd.server_address[1], quote(rel))
    info = M.find_browser(need_js=True)
    try:
        from PIL import Image  # noqa: F401  (decodes the screenshots; without it ffmpeg does)
        ff = None
    except ImportError:
        ff = M.find_ffmpeg(None, near=[a.page])
    errors, found, problems = [], {}, []
    tmp = tempfile.mkdtemp(prefix='textcheck_')
    t0 = time.time()
    pw = browser = None
    try:
        pw, browser = M.launch_playwright(info.get('exe'))
        ctx = browser.new_context(viewport={'width': 1280, 'height': 720}, device_scale_factor=1)
        page = ctx.new_page()
        page.on('pageerror', lambda e: errors.append('pageerror: %s' % e))
        page.goto(url, wait_until='load')
        fi = R.wait_ready(page, errors, a.timeout)
        if not fi:
            sys.stderr.write('the page never became ready (window.__film.ready)\n' + '\n'.join(errors[:8]) + '\n')
            sys.exit(2)
        W, H, fps, frames = int(fi['width']), int(fi['height']), float(fi['fps']), int(fi['frames'])
        page.set_viewport_size({'width': W, 'height': H})
        if params:
            page.evaluate('(v) => window.__film.setParams(v)', params)
        if not page.evaluate('() => typeof window.__film.textBoxes === "function"'):
            sys.stderr.write('this page\'s film-live.js has no textBoxes(): copy the current assets/live/film-live.js next to it\n')
            sys.exit(2)
        cdp = ctx.new_cdp_session(page)
        step = max(1, int(round(a.every * fps)))
        todo = list(range(0, frames, step))
        if frames - 1 not in todo:
            todo.append(frames - 1)
        seen_frames = set()
        safe = (W * 0.05, H * 0.05, W * 0.95, H * 0.95)
        zones = ui_zones(a.platform, W, H)
        k = 0
        while k < len(todo):
            f = todo[k]
            k += 1
            if f in seen_frames:
                continue
            seen_frames.add(f)
            page.evaluate('(f) => window.__film.seek(f)', f)
            boxes = page.evaluate('() => window.__film.textBoxes()') or []
            if not boxes:
                continue
            shot = cdp.send('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': False})
            pth = os.path.join(tmp, 'f.png')
            with open(pth, 'wb') as fh:
                fh.write(base64.b64decode(shot['data']))
            img = M.load_image(pth, ff, W, H)
            for b in boxes:
                text = (b.get('text') or '').strip()
                if not text:
                    continue
                key = text[:60]
                rec = found.setdefault(key, {'text': key, 'frames': [], 'worst': None, 'issues': {}})
                if (b.get('alpha') or 1) < 0.95:
                    # still arriving: look again a few frames later so a settled frame gets checked
                    nxt = f + max(1, int(fps / 6))
                    if nxt < frames and nxt not in seen_frames and nxt not in todo[k:k + 3]:
                        todo.insert(k, nxt)
                    continue
                rec['frames'].append(f)
                rgb, calpha = parse_color(b.get('color'))
                size1080 = (b.get('size') or b['h']) * 1080.0 / H
                issues = []
                if rgb is not None:
                    m = measure(img, b, rgb, H, calpha * float(b.get('alpha') or 1))
                    if m and m['worst'] is not None:
                        need = 3.0 if size1080 >= 43 else 4.5
                        if rec['worst'] is None or m['worst'] < rec['worst']['worst']:
                            rec['worst'] = dict(m, frame=f, need=need)
                        if m['worst'] < need:
                            issues.append(('fail', 'contrast', m['worst'], 'contrast %.1f:1 at its worst against %s (needs %.1f:1)'
                                           % (m['worst'], m['bgColor'], need)))
                        elif m['busy'] > 0.28 and m['worst'] < need * 1.6:
                            issues.append(('warn', 'busy', -m['busy'], 'busy picture behind it (%.2f); a plate, a scrim or a calmer frame would help'
                                           % m['busy']))
                if size1080 < a.min_size:
                    issues.append(('warn', 'small', size1080, 'small: %.0f px at 1080p (under %.0f)' % (size1080, a.min_size)))
                x0, y0, x1, y1 = b['x'], b['y'], b['x'] + b['w'], b['y'] + b['h']
                if x0 < -1 or y0 < -1 or x1 > W + 1 or y1 > H + 1:
                    issues.append(('fail', 'cut', 0, 'cut off by the frame edge'))
                elif x0 < safe[0] - 1 or y0 < safe[1] - 1 or x1 > safe[2] + 1 or y1 > safe[3] + 1:
                    issues.append(('warn', 'safe', 0, 'outside the title-safe area'))
                for (zx0, zy0, zx1, zy1), what in zones:
                    if x0 < zx1 and x1 > zx0 and y0 < zy1 and y1 > zy0:
                        issues.append(('warn', 'ui', 0, 'under %s on %s' % (what, a.platform)))
                for lvl, kind, score, msg in issues:
                    cur = rec['issues'].get(kind)
                    if cur is None:
                        rec['issues'][kind] = {'level': lvl, 'msg': msg, 'score': score, 'frame': f, 'frames': [f]}
                        if a.out:
                            problems.append([f, b, kind, img, key])
                    else:
                        cur['frames'].append(f)
                        if score < cur['score']:   # keep the worst case
                            cur.update(msg=msg, score=score, frame=f)
                            for pr in problems:
                                if pr[4] == key and pr[2] == kind:
                                    pr[0], pr[1], pr[3] = f, b, img
    finally:
        try:
            if browser:
                browser.close()
            if pw:
                pw.stop()
        except Exception:
            pass
        httpd.shutdown()

    fails = sum(1 for r in found.values() for v in r['issues'].values() if v['level'] == 'fail')
    warns = sum(1 for r in found.values() for v in r['issues'].values() if v['level'] == 'warn')
    print('%s: %d frames checked, %d pieces of text, %.1f s' % (os.path.basename(page_path), len(seen_frames), len(found), time.time() - t0))
    for r in found.values():
        w = r['worst']
        head = '  "%s"' % r['text']
        if w:
            head += '  worst %.1f:1 at f%d (median %.1f:1, busy %.2f)' % (w['worst'], w['frame'], w['contrast'], w['busy'])
        elif not r['frames']:
            head += '  never settled (always moving or fading)'
        print(head)
        for v in r['issues'].values():
            fr = v['frames']
            print('    %s %s  (worst at f%d; %d of %d checked frames)' % ('FAIL' if v['level'] == 'fail' else 'warn', v['msg'], v['frame'], len(fr), len(r['frames'])))
    if a.out and problems:
        os.makedirs(a.out, exist_ok=True)
        try:
            from PIL import Image, ImageDraw
            for n, (f, b, kind, img, _) in enumerate(problems[:40]):
                im = Image.fromarray(img)
                d = ImageDraw.Draw(im)
                d.rectangle([b['x'] - 4, b['y'] - 4, b['x'] + b['w'] + 4, b['y'] + b['h'] + 4], outline=(255, 40, 40), width=4)
                p = os.path.join(a.out, 'text_%02d_%s_f%d.jpg' % (n + 1, kind, f))
                im.convert('RGB').save(p, quality=88)
            print('pictures of the problems in %s' % a.out)
        except ImportError:
            print('(Pillow is not installed: no problem pictures)')
    for e in errors[:6]:
        print('page: ' + e)
    print('%d failing, %d warnings: %s' % (fails, warns, 'FAIL' if fails else 'PASS'))
    if a.json:
        M.write_json(a.json, {'page': a.page, 'frames': sorted(seen_frames), 'texts': list(found.values()),
                              'fails': fails, 'warnings': warns, 'pass': not fails})
        print('wrote ' + a.json)
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
