"""Render a live demo page (assets/live/film-live.js) to an MP4, frame by frame and deterministically.

The page is served from a private local server (so fonts and fetches load as they do on the board), opened
in a headless browser through Playwright, and driven through window.__film: for every frame
`await __film.seek(frame)`, then one screenshot, piped into ffmpeg. The output follows the house format:
H.264 yuv420p, limited range, BT.709, with the audio slice muxed in when given.

Usage:
  python render_live.py <index.html> --out A.mp4 [--audio slice.wav] [--params JSON|file]
                        [--from F] [--to F] [--scale 0.5] [--crf 18] [--preset medium] [--root DIR]
                        [--json report.json] [--ffmpeg PATH]
  python render_live.py <index.html> --stills NAME=FRAME[,NAME=FRAME...] --out DIR [--params ...] [--scale 1]
Examples:
  python render_live.py demos/r1/A/index.html --out demos/r1/A.mp4 --audio demos/r1/slice.wav
  python render_live.py demos/r1/A/index.html --out demos/r2/A.mp4 --params '{"accent": "#0a84ff"}'
  python render_live.py demos/r1/A/index.html --out test.mp4 --from 110 --to 140 --scale 0.5   # a quick look
  python render_live.py demos/r1/film/index.html --stills S01a=24,S01b=96,S02a=210 --out board   # storyboard frames

  --params   the knob values to bake in: a JSON object, or a file holding one. A saved tweak from the board
             ({"values": {...}, "at": ..., "round": ...}) works as it is.
  --from/--to  first frame and the frame after the last (default: the whole slice); the audio is cut to match
  --scale    render the stage at this fraction of its size (0.5 = 960x540 for a 1080p stage), for drafts
  --stills   write still pictures instead of a video: NAME=FRAME pairs (or bare frames), saved as DIR/NAME.jpg
             (.png with --png); the frames are the page's own frame numbers
  --root     the folder the local server serves (default: the board folder above the page, else the page's
             own folder); the page may load files anywhere below it
Needs Playwright for Python (python -m pip install playwright) and a Chromium browser: the installed Edge or
Chrome, or Playwright's own (python -m playwright install chromium). Exit code 0, 1 on a page error, 2 on a
usage or setup error.
"""
import argparse
import base64
import functools
import json
import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _media as M  # noqa: E402


def load_params(spec):
    if not spec:
        return None
    if os.path.isfile(spec):
        with open(spec, 'r', encoding='utf-8') as f:
            v = json.load(f)
    else:
        try:
            v = json.loads(spec)
        except ValueError as e:
            sys.stderr.write('--params is neither a file nor valid JSON: %s\n' % e)
            sys.exit(2)
    if isinstance(v, dict) and isinstance(v.get('values'), dict):
        v = v['values']  # a picks.tweaks entry
    if not isinstance(v, dict):
        sys.stderr.write('--params must be a JSON object of {param id: value}\n')
        sys.exit(2)
    return v


def default_root(page):
    d = os.path.dirname(os.path.abspath(page))
    cur = d
    while True:
        if os.path.isfile(os.path.join(cur, 'board.json')):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return d
        cur = parent


def start_server(root):
    """A quiet local HTTP server on a free port, serving root, with CORS open (as the board serves demos/)."""
    import http.server

    class Handler(http.server.SimpleHTTPRequestHandler):
        def end_headers(self):
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Cache-Control', 'no-store')
            http.server.SimpleHTTPRequestHandler.end_headers(self)

        def log_message(self, *a):
            pass
    Handler.extensions_map = dict(Handler.extensions_map, **{'.js': 'text/javascript', '.mjs': 'text/javascript',
                                                             '.woff2': 'font/woff2', '.svg': 'image/svg+xml',
                                                             '.wasm': 'application/wasm'})
    httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Handler, directory=root))
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    return httpd


def wait_ready(page, errors, timeout):
    """Poll for window.__film.isReady (polling with evaluate also works under a strict page CSP)."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        if page.evaluate('() => !!(window.__film && window.__film.isReady)'):
            page.evaluate('() => window.__film.ready')
            return page.evaluate('() => window.__film.info')
        if any(e.startswith('pageerror') for e in errors) and time.time() - t0 > 3:
            break
        time.sleep(0.1)
    return None


def main():
    M.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('page', help='the live demo page (index.html)')
    ap.add_argument('--out', required=True, help='output .mp4 (with --stills: the folder for the pictures)')
    ap.add_argument('--stills', help='NAME=FRAME,... : save these frames as pictures instead of rendering a video')
    ap.add_argument('--png', action='store_true', help='stills as PNG (default JPEG, quality 92)')
    ap.add_argument('--audio', help='audio slice to mux in (cut to match --from/--to)')
    ap.add_argument('--params', help='param values: a JSON object or a file (a saved tweak works too)')
    ap.add_argument('--from', dest='frm', type=int, default=0, help='first frame (default 0)')
    ap.add_argument('--to', type=int, default=None, help='the frame after the last one (default: the end)')
    ap.add_argument('--scale', type=float, default=1.0, help='render size as a fraction of the stage (e.g. 0.5)')
    ap.add_argument('--crf', type=int, default=18, help='x264 quality (default 18); grain and noise make files large: 20-22 keeps a board preview small')
    ap.add_argument('--preset', default='medium')
    ap.add_argument('--root', help='folder the local server serves (default: the board folder, else the page folder)')
    ap.add_argument('--timeout', type=float, default=60, help='seconds to wait for the page to be ready')
    ap.add_argument('--json', help='write a report here')
    M.add_ffmpeg_arg(ap)
    a = ap.parse_args()

    page_path = os.path.abspath(a.page)
    if not os.path.isfile(page_path):
        ap.error('page not found: %s' % a.page)
    if not M.have_playwright():
        sys.stderr.write('render_live.py needs Playwright for Python to drive the page:\n'
                         '  python -m pip install playwright\n'
                         'It uses the installed Edge or Chrome; without one, also run:  python -m playwright install chromium\n')
        sys.exit(2)
    if not (0 < a.scale <= 4):
        ap.error('--scale must be in (0, 4]')
    params = load_params(a.params)
    stills = []
    for k, part in enumerate((a.stills or '').split(',')):
        part = part.strip()
        if not part:
            continue
        name, sep, fr = part.rpartition('=')
        try:
            stills.append((name if sep else 'f%04d' % int(fr), int(fr)))
        except ValueError:
            ap.error('bad --stills entry %r (use NAME=FRAME)' % part)
    ff = None if stills else M.find_ffmpeg(a.ffmpeg, near=[a.page])
    root = os.path.abspath(a.root) if a.root else default_root(page_path)
    rel = M.rel_to(page_path, root)
    if rel is None:
        ap.error('the page is not inside --root %s' % root)
    from urllib.parse import quote

    httpd = start_server(root)
    url = 'http://127.0.0.1:%d/%s?capture' % (httpd.server_address[1], quote(rel))
    info = M.find_browser(need_js=True)
    errors = []
    t_start = time.time()
    pw = browser = proc = None
    try:
        pw, browser = M.launch_playwright(info.get('exe'))
        bname = '%s %s' % (os.path.basename(info['exe']) if info.get('exe') else 'Chromium', browser.version)
        ctx = browser.new_context(viewport={'width': 1280, 'height': 720}, device_scale_factor=1)
        page = ctx.new_page()
        page.on('pageerror', lambda e: errors.append('pageerror: %s' % e))
        page.on('console', lambda m: errors.append('console: %s' % m.text)
                if m.type == 'error' and not m.text.startswith('Failed to load resource') else None)
        page.on('requestfailed', lambda r: errors.append('failed to load %s (%s)' % (r.url, r.failure)))
        page.on('response', lambda r: errors.append('HTTP %d for %s' % (r.status, r.url))
                if r.status >= 400 and not r.url.endswith('/favicon.ico') else None)
        page.goto(url, wait_until='load')
        fi = wait_ready(page, errors, a.timeout)
        if not fi:
            sys.stderr.write('the page never became ready (window.__film.ready). Does it load film-live.js and call '
                             'FilmLive({...})? Does setup() resolve?\n' + '\n'.join('  ' + e for e in errors[:12]) + '\n')
            sys.exit(2)
        W, H, fps, frames = int(fi['width']), int(fi['height']), float(fi['fps']), int(fi['frames'])
        vw, vh = int(round(W * a.scale / 2.0)) * 2, int(round(H * a.scale / 2.0)) * 2
        page.set_viewport_size({'width': vw, 'height': vh})
        if params:
            page.evaluate('(v) => window.__film.setParams(v)', params)
            used = page.evaluate('() => window.__film.params')
            ignored = sorted(k for k in params if k not in used)
            if ignored:
                sys.stderr.write('warning: the page has no param(s) %s; ignored\n' % ', '.join(ignored))
        else:
            used = page.evaluate('() => window.__film.params')
        if stills:
            os.makedirs(a.out, exist_ok=True)
            ext, fmt = ('png', {'format': 'png'}) if a.png else ('jpg', {'format': 'jpeg', 'quality': 92})
            cdp = ctx.new_cdp_session(page)
            for name, fr in stills:
                if not 0 <= fr < frames:
                    sys.stderr.write('warning: frame %d is outside the page (0-%d); skipped\n' % (fr, frames - 1))
                    continue
                page.evaluate('(f) => window.__film.seek(f)', fr)
                r = cdp.send('Page.captureScreenshot', dict(fmt, captureBeyondViewport=False))
                path = os.path.join(a.out, name + '.' + ext)
                with open(path, 'wb') as fh:
                    fh.write(base64.b64decode(r['data']))
                print('wrote %s (frame %d)' % (path, fr))
            page_errors = [e for e in errors if not e.startswith('console: [film-live]')]
            for e in page_errors[:10]:
                sys.stderr.write('page: %s\n' % e)
            sys.exit(1 if page_errors else 0)
        f0 = max(0, a.frm)
        f1 = min(frames, a.to if a.to is not None else frames)
        if f1 <= f0:
            ap.error('nothing to render: frames %d..%d of %d' % (f0, f1, frames))
        n = f1 - f0
        cdp = ctx.new_cdp_session(page)

        out = os.path.abspath(a.out)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        cmd = [ff, '-v', 'error', '-y'] + ['-f', 'image2pipe', '-framerate', '%g' % fps, '-c:v', 'png', '-i', '-']
        if a.audio:
            if not os.path.isfile(a.audio):
                ap.error('audio not found: %s' % a.audio)
            if f0:
                cmd += ['-ss', '%.6f' % (f0 / fps)]
            cmd += ['-i', a.audio, '-map', '0:v', '-map', '1:a', '-af', 'apad'] + M.aac_args()
        cmd += M.h264_args(a.crf, a.preset) + ['-t', '%.6f' % (n / fps), out]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        print('%s: %dx%d stage at %g fps, %d frames (%d-%d of %d) at %dx%d via %s'
              % (os.path.basename(page_path), W, H, fps, n, f0, f1 - 1, frames, vw, vh, bname))
        t0 = time.time()
        tty = sys.stdout.isatty()
        t_seek = t_shot = 0.0
        for i in range(f0, f1):
            s0 = time.time()
            page.evaluate('(f) => window.__film.seek(f)', i)
            s1 = time.time()
            r = cdp.send('Page.captureScreenshot', {'format': 'png', 'optimizeForSpeed': True,
                                                    'captureBeyondViewport': False})
            t_seek += s1 - s0
            t_shot += time.time() - s1
            try:
                proc.stdin.write(base64.b64decode(r['data']))
            except (BrokenPipeError, OSError):
                break
            k = i - f0 + 1
            if k % 60 == 0 or k == n:
                el = time.time() - t0
                line = '  frame %d/%d  %.3f s/frame  eta %ds' % (k, n, el / k, (n - k) * el / k)
                # a console redraws one line; a log (a background run) gets one line per update
                sys.stdout.write('\r' + line + '   ' if tty else line + '\n')
                sys.stdout.flush()
        if tty:
            sys.stdout.write('\n')
        proc.stdin.close()
        err = proc.stderr.read().decode('utf-8', 'replace')
        proc.wait()
        if proc.returncode != 0:
            sys.stderr.write('ffmpeg failed:\n%s\n' % err.strip()[-800:])
            sys.exit(2)
        el = time.time() - t0
    finally:
        try:
            if browser:
                browser.close()
            if pw:
                pw.stop()
        except Exception:
            pass
        httpd.shutdown()

    spf = el / n
    page_errors = [e for e in errors if not e.startswith('console: [film-live]')]
    print('wrote %s: %d frames, %.2f s render (%.3f s/frame: %.3f seek+draw, %.3f capture), %.1f s total'
          % (a.out, n, el, spf, t_seek / n, t_shot / n, time.time() - t_start))
    print('params: %s' % json.dumps(used, ensure_ascii=False))
    print('full-film estimate at this speed: %.1f s per minute of film' % (spf * fps * 60))
    for e in page_errors[:10]:
        print('PAGE ' + e)
    if a.json:
        M.write_json(a.json, {'page': a.page, 'out': a.out, 'width': W, 'height': H, 'fps': fps, 'from': f0, 'to': f1,
                              'frames': n, 'scale': a.scale, 'params': used, 'secondsPerFrame': round(spf, 4),
                              'seconds': round(el, 2), 'browser': bname, 'errors': page_errors})
    sys.exit(1 if page_errors else 0)


if __name__ == '__main__':
    main()
