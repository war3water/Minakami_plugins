"""Shared helpers for the film-studio media scripts: find ffmpeg, probe and decode media through pipes,
and convert between seconds, frames and bar.beat.

Bars and beats are counted from 1 wherever a person or an agent sees them, as on the board: bar 1 beat 1 is the
first downbeat (timing.offset); bar 0 is a pickup before it. A bar range such as "bars 11-18" includes both ends.
Grid(timing).bar_time(bar, beat=1) gives the time of a bar; only internal indices (beat_time's k) start at 0.

Works with a full ffmpeg and with Remotion's bundled one, which has no rawvideo/f32le muxer and no
select/tile filters: audio comes back as 16-bit WAV on stdout, video as raw frames through image2pipe.

ffmpeg is looked up in this order:
  1. the --ffmpeg flag   2. the FFMPEG environment variable   3. PATH   4. the imageio_ffmpeg package
  5. node_modules (ffmpeg-static, @remotion/compositor-*), searched upward from the current folder and
     from the input file, including the node_modules of direct subfolders (e.g. <project>/src/node_modules)
ffprobe is optional: a sibling of the chosen ffmpeg (or FFPROBE / PATH); otherwise the facts are parsed
from `ffmpeg -i` output.

Also here: the headless browser (find_browser, Browser, rasterize) used to turn HTML and SVG into PNG, the
H.264 output arguments every script shares (h264_args), and numpy-only image helpers (load_image, bmp_bytes,
a 5x7 pixel font) so the core scripts work without Pillow.
"""
import glob
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time

try:
    import numpy as np
except ImportError:  # the scripts call need_numpy() after parsing arguments, so --help still works
    np = None

EXE = '.exe' if os.name == 'nt' else ''


def need_numpy():
    if np is None:
        sys.stderr.write('numpy is required: install it with  python -m pip install numpy\n')
        sys.exit(2)


def utf8_stdout():
    """Print non-ASCII file names on any console instead of crashing."""
    for s in (sys.stdout, sys.stderr):
        try:
            # line-buffered, so an agent tailing a background run's log sees each line as it is printed
            s.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
        except Exception:
            pass


def add_ffmpeg_arg(ap):
    ap.add_argument('--ffmpeg', default=None, help='path to ffmpeg (default: FFMPEG env, PATH, imageio_ffmpeg, node_modules)')


# ---------------------------------------------------------------- discovery

def _node_candidates(start_dir):
    """ffmpeg binaries in node_modules folders at and above start_dir (and in their direct subfolders)."""
    names = [os.path.join('ffmpeg-static', 'ffmpeg' + EXE)]
    out, seen = [], set()
    d = os.path.abspath(start_dir)
    depth = 0
    while True:
        roots = [os.path.join(d, 'node_modules')]
        if depth < 4:  # also <ancestor>/<child>/node_modules for the nearest ancestors
            try:
                roots += [os.path.join(d, c, 'node_modules') for c in sorted(os.listdir(d))
                          if not c.startswith('.') and c != 'node_modules' and os.path.isdir(os.path.join(d, c, 'node_modules'))]
            except OSError:
                pass
        for nm in roots:
            if nm in seen or not os.path.isdir(nm):
                continue
            seen.add(nm)
            for n in names:
                out.append(os.path.join(nm, n))
            out += sorted(glob.glob(os.path.join(nm, '@remotion', 'compositor-*', 'ffmpeg' + EXE)))
        parent = os.path.dirname(d)
        if parent == d:
            break
        d, depth = parent, depth + 1
    return out


def find_ffmpeg(flag=None, near=None, quiet=False):
    """Return a working ffmpeg path, or exit with a message saying where it looked."""
    looked = []
    if flag:
        if os.path.isfile(flag) or shutil.which(flag):
            return shutil.which(flag) or flag
        looked.append('--ffmpeg %s (not found)' % flag)
    env = os.environ.get('FFMPEG')
    if env:
        if os.path.isfile(env) or shutil.which(env):
            return shutil.which(env) or env
        looked.append('FFMPEG=%s (not found)' % env)
    p = shutil.which('ffmpeg')
    if p:
        return p
    looked.append('PATH')
    try:
        import imageio_ffmpeg  # noqa
        p = imageio_ffmpeg.get_ffmpeg_exe()
        if p and os.path.isfile(p):
            return p
    except Exception:
        pass
    looked.append('the imageio_ffmpeg package')
    starts = [os.getcwd()]
    for f in ([near] if isinstance(near, str) else (near or [])):
        if f:
            starts.append(os.path.dirname(os.path.abspath(f)))
    for s in starts:
        for c in _node_candidates(s):
            if os.path.isfile(c):
                return c
        looked.append('node_modules above ' + s)
    msg = ['ffmpeg not found. Looked in: ' + '; '.join(looked) + '.',
           'Get one of: a system ffmpeg on PATH (https://ffmpeg.org/download.html, or winget/brew/apt install ffmpeg),',
           '  python -m pip install imageio-ffmpeg,  or pass --ffmpeg <path> / set FFMPEG=<path>.']
    sys.stderr.write('\n'.join(msg) + '\n')
    sys.exit(2)


def find_ffprobe(ffmpeg):
    d = os.path.dirname(os.path.abspath(ffmpeg))
    for c in (os.path.join(d, 'ffprobe' + EXE), os.environ.get('FFPROBE') or '', shutil.which('ffprobe') or ''):
        if c and os.path.isfile(c):
            return c
    return None


def _run(cmd, **kw):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)


# ---------------------------------------------------------------- probe

def probe(path, ffmpeg):
    """Facts about a media file: duration, has_video, has_audio, width, height, fps, nb_frames (may be None)."""
    if not os.path.isfile(path):
        sys.stderr.write('file not found: %s\n' % path)
        sys.exit(2)
    info = {'duration': None, 'has_video': False, 'has_audio': False, 'width': None, 'height': None,
            'fps': None, 'nb_frames': None}
    fp = find_ffprobe(ffmpeg)
    if fp:
        r = _run([fp, '-v', 'error', '-print_format', 'json', '-show_format', '-show_streams', path])
        try:
            j = json.loads(r.stdout.decode('utf-8', 'replace'))
            for s in j.get('streams', []):
                if s.get('codec_type') == 'video' and not info['has_video']:
                    info['has_video'] = True
                    info['width'], info['height'] = s.get('width'), s.get('height')
                    for key in ('avg_frame_rate', 'r_frame_rate'):
                        num, _, den = (s.get(key) or '0/0').partition('/')
                        if float(den or 0) > 0 and float(num) > 0:
                            info['fps'] = float(num) / float(den)
                            break
                    if s.get('nb_frames', '').isdigit():
                        info['nb_frames'] = int(s['nb_frames'])
                elif s.get('codec_type') == 'audio':
                    info['has_audio'] = True
            if j.get('format', {}).get('duration'):
                info['duration'] = float(j['format']['duration'])
            if info['duration']:
                return info
        except Exception:
            pass
    # fallback: parse `ffmpeg -i` (it exits non-zero because there is no output; that's expected)
    err = _run([ffmpeg, '-hide_banner', '-i', path]).stderr.decode('utf-8', 'replace')
    m = re.search(r'Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)', err)
    if m:
        info['duration'] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    for line in err.splitlines():
        if 'Stream #' in line and 'Video:' in line and not info['has_video']:
            info['has_video'] = True
            m = re.search(r'\b(\d{2,5})x(\d{2,5})\b', line)
            if m:
                info['width'], info['height'] = int(m.group(1)), int(m.group(2))
            m = re.search(r'([\d.]+)\s*fps', line) or re.search(r'([\d.]+)\s*tbr', line)
            if m:
                info['fps'] = float(m.group(1))
        elif 'Stream #' in line and 'Audio:' in line:
            info['has_audio'] = True
    if info['duration'] is None and not (info['has_video'] or info['has_audio']):
        sys.stderr.write('ffmpeg could not read %s:\n%s\n' % (path, err.strip()[-400:]))
        sys.exit(2)
    return info


# ---------------------------------------------------------------- decode

def decode_audio(path, ffmpeg, sr=22050):
    """Mono float32 samples in [-1, 1] at sample rate sr (decoded as 16-bit WAV through a pipe)."""
    need_numpy()
    r = _run([ffmpeg, '-v', 'error', '-i', path, '-vn', '-ac', '1', '-ar', str(sr), '-c:a', 'pcm_s16le', '-f', 'wav', '-'])
    raw = r.stdout
    i = raw.find(b'data', 12)
    if raw[:4] != b'RIFF' or i < 0:
        sys.stderr.write('could not decode audio from %s:\n%s\n' % (path, r.stderr.decode('utf-8', 'replace').strip()[-400:]))
        sys.exit(2)
    body = raw[i + 8:]  # the size field is unreliable on a pipe; take everything after it
    body = body[: len(body) // 2 * 2]
    return np.frombuffer(body, '<i2').astype(np.float32) / 32768.0


def even_size(src_w, src_h, width):
    """(w, h) with the given width, the source aspect, both even."""
    w = int(width) // 2 * 2
    h = max(2, int(round(w * float(src_h) / float(src_w) / 2.0)) * 2) if src_w and src_h else w * 9 // 16 // 2 * 2
    return w, h


def iter_frames(path, ffmpeg, w, h, gray=True, start=None, duration=None):
    """Yield frames as uint8 arrays (h, w) or (h, w, 3), decoded and scaled by ffmpeg through image2pipe."""
    need_numpy()
    ch = 1 if gray else 3
    cmd = [ffmpeg, '-v', 'error']
    if start:
        cmd += ['-ss', '%.6f' % start]
    cmd += ['-i', path]
    if duration:
        cmd += ['-t', '%.6f' % duration]
    cmd += ['-an', '-vf', 'scale=%d:%d:flags=area,format=%s' % (w, h, 'gray' if gray else 'rgb24'),
            '-c:v', 'rawvideo', '-f', 'image2pipe', '-']
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    size = w * h * ch
    n = 0
    try:
        while True:
            buf = p.stdout.read(size)
            if len(buf) < size:
                break
            a = np.frombuffer(buf, np.uint8)
            yield a.reshape(h, w) if gray else a.reshape(h, w, 3)
            n += 1
    finally:
        p.stdout.close()
        err = p.stderr.read().decode('utf-8', 'replace')
        p.wait()
        if n == 0:
            sys.stderr.write('could not decode video frames from %s:\n%s\n' % (path, err.strip()[-400:]))
            sys.exit(2)


def read_frames(path, ffmpeg, w, h, gray=True):
    return np.stack(list(iter_frames(path, ffmpeg, w, h, gray)))


# ---------------------------------------------------------------- timing helpers

def beat_len(bpm):
    return 60.0 / float(bpm)


def beat_time(k, bpm, offset):
    """Time of beat index k, counted from 0 = the first downbeat (an internal index; people count from 1)."""
    return offset + k * 60.0 / bpm


def bar_time(bar, bpm, offset, bpb=4, beat=1):
    """Time of bar `bar` beat `beat`, both counted from 1: bar_time(1, ...) is the first downbeat, `offset`."""
    return offset + ((bar - 1) * bpb + (beat - 1)) * 60.0 / bpm


def bar_of(t, bpm, offset, bpb=4):
    """1-based bar number holding time t (bar 0 and below = before the first downbeat)."""
    return int(math.floor((t - offset) / (bpb * 60.0 / bpm) + 1e-9)) + 1


class Grid:
    """A timing's beat grid, with bars counted from 1 as on the board (bar 1 beat 1 = the first downbeat).

        g = Grid.load('board.json')      # or Grid(board['timing']), or Grid({'bpm': 120, 'offset': 0.5})
        g.bar_time(11)                   # seconds of bar 11's downbeat
        g.bar_time(11, beat=3)           # bar 11 beat 3
        g.bar_of(21.3)                   # the bar holding 21.3 s
        g.bars(20.5, 36.5)               # (11, 18): the bars a span covers, both ends included
        g.barbeat(21.3)                  # '11.2'
    """

    def __init__(self, timing):
        self.bpm = float(timing.get('bpm') or 0)
        self.offset = float(timing.get('offset') or 0.0)
        self.bpb = int(timing.get('beatsPerBar') or 4)
        if self.bpm <= 0:
            raise ValueError('the timing has no bpm, so it has no bars')

    @classmethod
    def load(cls, path):
        return cls(load_timing(path))

    def bar_time(self, bar, beat=1):
        return bar_time(bar, self.bpm, self.offset, self.bpb, beat)

    def bar_of(self, t):
        return bar_of(t, self.bpm, self.offset, self.bpb)

    def bars(self, t0, t1):
        """(first, last) bar of the span [t0, t1), both counted from 1 and included: a span from bar 11's
        downbeat to bar 19's is (11, 18), which the board shows as "bar 11-18"."""
        eps = 1e-3
        return self.bar_of(t0 + eps), self.bar_of(max(t0, t1 - eps))

    def barbeat(self, t, snap=0.12):
        return barbeat(t, self.bpm, self.offset, self.bpb, snap)


def barbeat(t, bpm, offset, bpb=4, snap=0.12):
    """'bar.beat' for time t; off-grid times get '+0.37' (beats after that beat). Snap is in beats."""
    b = (t - offset) / (60.0 / bpm)
    k = int(round(b))
    if abs(b - k) > snap:
        k = int(math.floor(b))
    bar, beat = k // bpb + 1, k % bpb + 1
    s = '%d.%d' % (bar, beat)
    frac = b - k
    if abs(frac) > snap:
        s += '%+.2f' % frac
    return s


def sec_to_frame(t, fps):
    return int(round(t * fps))


def frame_to_sec(f, fps):
    return f / float(fps)


def fps_str(fps):
    """An exact ffmpeg rate: '30', '30000/1001' for 29.97, else '%g'."""
    fps = float(fps)
    if abs(fps - round(fps)) < 1e-6:
        return '%d' % round(fps)
    n = fps * 1001 / 1000.0
    if abs(n - round(n)) < 1e-3:
        return '%d/1001' % (round(n) * 1000)
    return '%g' % fps


def timecode(t):
    """mm:ss.cc"""
    sign = '-' if t < 0 else ''
    t = abs(t)
    m = int(t // 60)
    return '%s%02d:%05.2f' % (sign, m, t - 60 * m)


def load_timing(path):
    """Read a timing object from timing.json or from a board.json (its 'timing' key)."""
    return load_timing_source(path)[0]


def load_timing_source(path):
    """(timing, where it came from in words): a board.json's 'timing', or a separate timing file."""
    with open(path, 'r', encoding='utf-8') as f:
        j = json.load(f)
    name = os.path.basename(path)
    where = '%s (a separate timing file)' % name
    if isinstance(j, dict) and isinstance(j.get('timing'), dict):
        j, where = j['timing'], "%s's timing" % name
    if not isinstance(j, dict):
        sys.stderr.write('%s holds no timing object\n' % path)
        sys.exit(2)
    return j, where


def board_beside(path):
    """The board.json in a timing file's folder or the folder above, or None: the board's timing is the source."""
    d = os.path.dirname(os.path.abspath(path))
    for cand in (os.path.join(d, 'board.json'), os.path.join(os.path.dirname(d), 'board.json')):
        if os.path.isfile(cand) and os.path.abspath(cand) != os.path.abspath(path):
            return cand
    return None


def grid_differs(a, b):
    """Words for how two timing objects' grids differ (bpm, first downbeat, beats per bar); [] when they agree."""
    out = []
    if abs(float(a.get('bpm') or 0) - float(b.get('bpm') or 0)) > 0.005:
        out.append('bpm %g vs %g' % (float(a.get('bpm') or 0), float(b.get('bpm') or 0)))
    if abs(float(a.get('offset') or 0) - float(b.get('offset') or 0)) > 0.0015:
        out.append('first downbeat %.3f s vs %.3f s' % (float(a.get('offset') or 0), float(b.get('offset') or 0)))
    if int(a.get('beatsPerBar') or 4) != int(b.get('beatsPerBar') or 4):
        out.append('%d vs %d beats per bar' % (int(a.get('beatsPerBar') or 4), int(b.get('beatsPerBar') or 4)))
    return out


def write_json(path, obj):
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write('\n')


def rel_to(path, folder):
    """path relative to folder with forward slashes when it lies inside it, else None."""
    p, d = os.path.abspath(path), os.path.abspath(folder)
    try:
        r = os.path.relpath(p, d)
    except ValueError:  # another drive on Windows
        return None
    if r == '..' or r.startswith('..' + os.sep) or os.path.isabs(r):
        return None
    return r.replace('\\', '/')


# ---------------------------------------------------------------- encoding

def h264_args(crf=18, preset='medium', vf=None):
    """ffmpeg output arguments for the house format: H.264, yuv420p, limited range, BT.709 (matrix, primaries
    and transfer tagged). RGB input is converted with the BT.709 matrix: swscale's default is BT.601, which
    shifts colours once the file is tagged 709. `vf` is a filter chain run before the conversion. The tags go
    through -x264-params too: some ffmpeg builds drop -color_primaries/-color_trc after a scale filter."""
    conv = 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p'
    return ['-vf', (vf + ',' if vf else '') + conv,
            '-c:v', 'libx264', '-preset', preset, '-crf', str(crf), '-pix_fmt', 'yuv420p',
            '-x264-params', 'colorprim=bt709:transfer=bt709:colormatrix=bt709',  # the tags reach the stream
            '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv',
            '-movflags', '+faststart']


def aac_args(bitrate='192k'):
    # 48 kHz, the video standard; it also keeps ffmpeg 9.1's AAC encoder from stalling silently on some
    # bitrate and sample-rate pairs (96k from a 22.05 kHz mono source never finished)
    return ['-c:a', 'aac', '-b:a', bitrate, '-ar', '48000']


def count_frames(path, ffmpeg):
    """Exact number of decoded video frames (ffprobe -count_frames, or a null decode as the fallback)."""
    fp = find_ffprobe(ffmpeg)
    if fp:
        r = _run([fp, '-v', 'error', '-select_streams', 'v:0', '-count_frames', '-show_entries',
                  'stream=nb_read_frames', '-of', 'csv=p=0', path])
        s = r.stdout.decode('ascii', 'replace').strip().split(',')[0]
        if s.isdigit():
            return int(s)
    err = _run([ffmpeg, '-hide_banner', '-i', path, '-map', '0:v:0', '-f', 'null', '-']).stderr.decode('utf-8', 'replace')
    m = re.findall(r'frame=\s*(\d+)', err)
    return int(m[-1]) if m else None


def video_stream_info(path, ffmpeg):
    """pix_fmt, color_range, color_space, color_primaries, color_transfer, codec_name of the first video stream
    (empty dict without ffprobe)."""
    fp = find_ffprobe(ffmpeg)
    if not fp:
        return {}
    r = _run([fp, '-v', 'error', '-select_streams', 'v:0', '-show_entries',
              'stream=codec_name,pix_fmt,color_range,color_space,color_primaries,color_transfer,width,height,r_frame_rate',
              '-print_format', 'json', path])
    try:
        return json.loads(r.stdout.decode('utf-8', 'replace'))['streams'][0]
    except Exception:
        return {}


# ---------------------------------------------------------------- images without Pillow

def bmp_bytes(rgb):
    """A 24-bit BMP of an (h, w, 3) uint8 array: what the scripts pipe into ffmpeg (`-f image2pipe -c:v bmp`).
    Uncompressed, so making and decoding it costs almost nothing."""
    need_numpy()
    h, w, _ = rgb.shape
    row = w * 3
    pad = (4 - row % 4) % 4
    data = np.ascontiguousarray(rgb[::-1, :, ::-1]).reshape(h, row)
    if pad:
        data = np.concatenate([data, np.zeros((h, pad), np.uint8)], axis=1)
    body = data.tobytes()
    head = b'BM' + struct.pack('<IHHI', 54 + len(body), 0, 0, 54)
    info = struct.pack('<IiiHHIIiiII', 40, w, h, 1, 24, 0, len(body), 2835, 2835, 0, 0)
    return head + info + body


def bmp_pipe_args(fps):
    """ffmpeg input arguments for a stream of BMP frames on stdin (works with Remotion's ffmpeg too)."""
    return ['-f', 'image2pipe', '-framerate', '%g' % fps, '-c:v', 'bmp', '-i', '-']


def fit_size(src_w, src_h, w, h):
    """Largest even (fw, fh) with the source aspect that fits inside w x h."""
    s = min(float(w) / src_w, float(h) / src_h)
    return min(w, max(2, int(round(src_w * s / 2.0)) * 2)), min(h, max(2, int(round(src_h * s / 2.0)) * 2))


def hex_rgb(s, default=(0, 0, 0)):
    s = (s or '').strip().lstrip('#')
    if len(s) == 3:
        s = ''.join(c * 2 for c in s)
    try:
        return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return default


def load_image(path, ffmpeg, w, h, bg=(0, 0, 0)):
    """An image file (PNG, JPG, BMP, WebP...) as an (h, w, 3) uint8 array, scaled to fit and letterboxed on bg,
    alpha composited onto bg. Decoded by Pillow when present, otherwise by ffmpeg through a pipe."""
    need_numpy()
    out = np.empty((h, w, 3), np.uint8)
    out[:] = bg
    try:
        from PIL import Image
    except ImportError:
        Image = None
    if Image is not None:
        im = Image.open(path)
        im.load()
        fw, fh = fit_size(im.size[0], im.size[1], w, h)
        im = im.convert('RGBA')
        if im.size != (fw, fh):
            im = im.resize((fw, fh), Image.LANCZOS)
        a = np.asarray(im)
    else:
        info = probe(path, ffmpeg)
        if not info['width']:
            raise ValueError('not an image: %s' % path)
        fw, fh = fit_size(info['width'], info['height'], w, h)
        r = _run([ffmpeg, '-v', 'error', '-i', path, '-frames:v', '1', '-vf', 'scale=%d:%d:flags=lanczos,format=rgba' % (fw, fh),
                  '-c:v', 'rawvideo', '-f', 'image2pipe', '-'])
        if len(r.stdout) < fw * fh * 4:
            raise ValueError('ffmpeg could not decode %s: %s' % (path, r.stderr.decode('utf-8', 'replace').strip()[-300:]))
        a = np.frombuffer(r.stdout[:fw * fh * 4], np.uint8).reshape(fh, fw, 4)
    x, y = (w - fw) // 2, (h - fh) // 2
    alpha = a[:, :, 3:4].astype(np.float32) / 255.0
    region = out[y:y + fh, x:x + fw].astype(np.float32)
    out[y:y + fh, x:x + fw] = (a[:, :, :3] * alpha + region * (1 - alpha) + 0.5).astype(np.uint8)
    return out


# 5x7 pixel font for labels and plain cards when Pillow is missing: 7 rows of 5 bits per glyph, as hex pairs.
# Lower case is drawn as upper case; other characters as a small box.
_FONT = {
    ' ': '00000000000000', '0': '0e11131519110e', '1': '040c040404040e', '2': '0e11010204081f', '3': '1e01010e01011e',
    '4': '02060a121f0202', '5': '1f101e0101110e', '6': '0608101e11110e', '7': '1f010204080808', '8': '0e11110e11110e',
    '9': '0e11110f01020c', 'A': '0e11111f111111', 'B': '1e11111e11111e', 'C': '0e11101010110e', 'D': '1c12111111121c',
    'E': '1f10101e10101f', 'F': '1f10101e101010', 'G': '0e11101711110f', 'H': '1111111f111111', 'I': '0e04040404040e',
    'J': '0702020202120c', 'K': '11121418141211', 'L': '1010101010101f', 'M': '111b1515111111', 'N': '11191513111111',
    'O': '0e11111111110e', 'P': '1e11111e101010', 'Q': '0e11111115120d', 'R': '1e11111e141211', 'S': '0f10100e01011e',
    'T': '1f040404040404', 'U': '1111111111110e', 'V': '11111111110a04', 'W': '11111115151b11', 'X': '11110a040a1111',
    'Y': '11110a04040404', 'Z': '1f01020408101f', ':': '00040400040400', '.': '00000000000c0c', ',': '000000000c0408',
    '+': '0004041f040400', '-': '0000001f000000', '/': '01010204081010', '(': '02040808080402', ')': '08040202020408',
    '&': '0c12140815120d', '#': '0a0a1f0a1f0a0a', '%': '18190204081303', '?': '0e110102040004', '!': '04040404040004',
    "'": '04040800000000', '"': '0a0a0000000000', '_': '0000000000001f', '=': '00001f001f0000', '[': '0e08080808080e',
    ']': '0e02020202020e', '<': '02040810080402', '>': '08040201020408', '|': '04040404040404', '·': '00000004000000',
}


_TRANSLIT = {'–': '-', '—': '-', '−': '-', '→': '>', '←': '<', '“': '"', '”': '"',
             '‘': "'", '’': "'", '…': '...', '×': 'x', '≈': '~', ' ': ' '}


def _plain(text):
    return ''.join(_TRANSLIT.get(c, c) for c in str(text))


def _glyph(ch):
    code = _FONT.get(ch.upper(), '001f1111111f00')
    return [int(code[i:i + 2], 16) for i in range(0, 14, 2)]


def text_width_px(text, scale=2):
    return len(_plain(text)) * 6 * scale


def draw_text_px(img, x, y, text, scale=2, color=(235, 235, 235)):
    """Draw text with the 5x7 pixel font into an (h, w, 3) uint8 array in place; returns the x after the text."""
    need_numpy()
    H, W = img.shape[:2]
    for ch in _plain(text):
        rows = _glyph(ch)
        bits = np.array([[(r >> (4 - c)) & 1 for c in range(5)] for r in rows], bool)
        bits = np.kron(bits, np.ones((scale, scale), bool))
        if 0 <= x < W and 0 <= y < H:
            sub = img[y:y + bits.shape[0], x:x + bits.shape[1]]
            sub[bits[:sub.shape[0], :sub.shape[1]]] = color
        x += 6 * scale
    return x


def wrap_px(text, max_chars):
    """Greedy word wrap for the pixel font."""
    lines, cur = [], ''
    for word in str(text).split():
        if cur and len(cur) + 1 + len(word) > max_chars:
            lines.append(cur)
            cur = word
        else:
            cur = (cur + ' ' + word).strip()
    if cur:
        lines.append(cur)
    return lines


# ---------------------------------------------------------------- headless browser

_BROWSER_PATHS = {
    'nt': [r'%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe', r'%ProgramFiles%\Microsoft\Edge\Application\msedge.exe',
           r'%ProgramFiles%\Google\Chrome\Application\chrome.exe', r'%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe',
           r'%LocalAppData%\Google\Chrome\Application\chrome.exe', r'%LocalAppData%\Chromium\Application\chrome.exe'],
    'darwin': ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
               '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
               '/Applications/Chromium.app/Contents/MacOS/Chromium'],
    'posix': ['/usr/bin/chromium', '/usr/bin/chromium-browser', '/usr/bin/google-chrome', '/snap/bin/chromium'],
}
_BROWSER_NAMES = ['msedge', 'microsoft-edge', 'microsoft-edge-stable', 'google-chrome', 'google-chrome-stable',
                  'chrome', 'chromium', 'chromium-browser']


def browser_exe():
    """A Chromium-based browser: the FILM_BROWSER / CHROME_PATH env var, PATH, then the usual install paths."""
    for env in ('FILM_BROWSER', 'CHROME_PATH'):
        v = os.environ.get(env)
        if v and os.path.isfile(v):
            return v
    for n in _BROWSER_NAMES:
        p = shutil.which(n)
        if p:
            return p
    key = 'nt' if os.name == 'nt' else ('darwin' if sys.platform == 'darwin' else 'posix')
    for c in _BROWSER_PATHS[key]:
        c = os.path.expandvars(c)
        if os.path.isfile(c):
            return c
    return None


def have_playwright():
    try:
        import playwright.sync_api  # noqa: F401
        return True
    except Exception:
        return False


def find_browser(need_js=False):
    """Find a headless browser. Returns a dict, or None when there is none:
      {'kind': 'playwright', 'exe': path|None, 'desc': ...}  Playwright for Python is importable; it drives the
                                                             installed Edge/Chrome (exe), else its own Chromium
      {'kind': 'cli', 'exe': path, 'desc': ...}              no Playwright: `<exe> --headless --screenshot=...`
    need_js=True accepts only Playwright (render_live runs code in the page). FILM_NO_BROWSER=1 hides every
    browser (to test the fallbacks)."""
    if os.environ.get('FILM_NO_BROWSER'):
        return None
    exe = browser_exe()
    if have_playwright():
        name = os.path.basename(exe) if exe else "Playwright's bundled Chromium"
        return {'kind': 'playwright', 'exe': exe, 'desc': 'Playwright + %s' % name}
    if exe and not need_js:
        return {'kind': 'cli', 'exe': exe, 'desc': '%s --headless --screenshot (Playwright not installed)' % os.path.basename(exe)}
    return None


def launch_playwright(exe=None):
    """(playwright, browser): the installed Edge/Chrome when exe is given (or found), else Playwright's Chromium."""
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    exe = exe or browser_exe()
    errors = []
    for kw in ([{'executable_path': exe}] if exe else []) + [{}]:
        try:
            return pw, pw.chromium.launch(**kw)
        except Exception as e:
            errors.append(str(e).strip().splitlines()[0] if str(e).strip() else repr(e))
    pw.stop()
    raise RuntimeError('Playwright could not start a browser: ' + ' / '.join(errors))


def file_url(path):
    from urllib.parse import quote
    p = os.path.abspath(path).replace('\\', '/')
    if not p.startswith('/'):
        p = '/' + p
    return 'file://' + quote(p, safe='/:')


class Browser(object):
    """Rasterise HTML or SVG to PNG, starting the browser once for many pictures:

        with M.Browser() as b:        # b.ok is False when there is no browser (b.why says why)
            b.shot('<!doctype html>...', 'card.png', 1920, 1080)
            b.shot('board/S01a.svg', 'S01a.png', 1920, 1080, bg='#ffffff')

    `src` is an HTML string, or a path to an .html or .svg file (an SVG is fitted and centred on `bg`). HTML
    strings are written to a temp file in `base_dir` (default: a temp folder) so relative URLs resolve there.
    The page is shot once it has loaded and document.fonts is ready (Playwright), or after a 1.5 s
    virtual-time budget (CLI)."""

    def __init__(self, info=None):
        self.info = info if info is not None else find_browser()
        self.ok = self.info is not None
        self.why = '' if self.ok else 'no headless browser found (Edge, Chrome or Chromium; or pip install playwright)'
        self._pw = self._browser = self._page = None
        self._tmp = tempfile.mkdtemp(prefix='film-raster-')

    @property
    def desc(self):
        return self.info['desc'] if self.info else 'none'

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _ensure(self):
        if self.info['kind'] != 'playwright' or self._browser is not None:
            return
        try:
            self._pw, self._browser = launch_playwright(self.info.get('exe'))
        except Exception as e:
            exe = self.info.get('exe')
            if exe:  # keep going with the plain CLI
                self.info = {'kind': 'cli', 'exe': exe, 'desc': '%s --headless --screenshot (%s)' % (os.path.basename(exe), e)}
            else:
                self.ok, self.why = False, str(e)
                raise RuntimeError(self.why)

    def shot(self, src, out_png, w, h, bg='#000000', base_dir=None):
        """Render src at exactly w x h CSS pixels into out_png. Returns out_png; raises RuntimeError on failure."""
        if not self.ok:
            raise RuntimeError(self.why)
        is_file = len(src) < 2000 and '<' not in src and os.path.isfile(src)
        if is_file and src.lower().endswith('.svg'):
            src = ('<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;width:%dpx;height:%dpx;'
                   'background:%s;overflow:hidden}img{width:100%%;height:100%%;object-fit:contain;display:block}'
                   '</style></head><body><img src="%s"></body></html>' % (w, h, bg, file_url(src)))
            is_file = False
        if is_file:
            page = os.path.abspath(src)
        else:
            fd, page = tempfile.mkstemp(suffix='.html', prefix='.film-raster-', dir=base_dir or self._tmp)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(src)
        out_png = os.path.abspath(out_png)
        d = os.path.dirname(out_png)
        if d:
            os.makedirs(d, exist_ok=True)
        try:
            self._ensure()
            if self.info['kind'] == 'playwright':
                if self._page is None:
                    self._page = self._browser.new_page(viewport={'width': w, 'height': h})
                else:
                    self._page.set_viewport_size({'width': w, 'height': h})
                self._page.goto(file_url(page), wait_until='load')
                self._page.evaluate('() => document.fonts ? document.fonts.ready.then(() => true) : true')
                self._page.screenshot(path=out_png)
            else:
                self._cli_shot(page, out_png, w, h)
        finally:
            if not is_file:
                try:
                    os.remove(page)
                except OSError:
                    pass
        if not os.path.isfile(out_png):
            raise RuntimeError('the browser wrote no screenshot')
        return out_png

    def _cli_shot(self, page, out_png, w, h):
        if os.path.isfile(out_png):
            os.remove(out_png)
        cmd = [self.info['exe'], '--headless', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
               '--no-default-browser-check', '--disable-extensions', '--mute-audio', '--force-device-scale-factor=1',
               '--user-data-dir=' + os.path.join(self._tmp, 'profile'), '--window-size=%d,%d' % (w, h),
               '--virtual-time-budget=1500', '--allow-file-access-from-files', '--screenshot=' + out_png, file_url(page)]
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
        if not os.path.isfile(out_png):
            raise RuntimeError('%s --screenshot failed: %s' % (os.path.basename(self.info['exe']),
                                                               r.stderr.decode('utf-8', 'replace').strip()[-300:]))

    def close(self):
        try:
            if self._browser is not None:
                self._browser.close()
            if self._pw is not None:
                self._pw.stop()
        except Exception:
            pass
        self._browser = self._pw = self._page = None
        shutil.rmtree(self._tmp, ignore_errors=True)


def rasterize(html_or_path, out_png, w, h, bg='#000000', info=None):
    """One-off: an HTML string or an .html/.svg file to a w x h PNG. Returns out_png; raises RuntimeError.
    For many pictures use `with Browser() as b: b.shot(...)`, which starts the browser once."""
    with Browser(info) as b:
        return b.shot(html_or_path, out_png, w, h, bg=bg)
