"""Contact sheet from a video: evenly spaced frames tiled into one image, optionally labelled.

Frames are decoded from the video itself through an ffmpeg pipe (works with Remotion's bundled ffmpeg, which
has no select/tile filters). Tiles are laid out with Pillow when it is installed, otherwise with numpy and a
built-in pixel font; without Pillow a .jpg is encoded by ffmpeg from a PNG written with zlib.

Usage:
  python sheet.py <video> <out.jpg|out.png> [--every N | --count N] [--cols 6] [--width 320]
                  [--start S | --start-bar N] [--timing timing.json] [--labels] [--json info.json] [--ffmpeg PATH]
Examples:
  python sheet.py demos/r1/A.mp4 demos/r1/A_sheet.jpg --count 24 --labels
  python sheet.py demos/r1/A.mp4 A_sheet.jpg --every 7 --timing board.json --start-bar 7 --labels

  --every N      every Nth frame (default: --count 24, evenly spaced)
  --start S      film time (s) of the video's first frame, for the labels; --start-bar N = downbeat of bar N
  --labels       write film timecode, film frame (and bar.beat with --timing) under each tile
"""
import argparse
import os
import struct
import subprocess
import sys
import tempfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _media as M  # noqa: E402

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image = None

# 5x7 pixel font for the label characters (used when Pillow is missing)
GLYPHS = {
    '0': '01110 10001 10011 10101 11001 10001 01110', '1': '00100 01100 00100 00100 00100 00100 01110',
    '2': '01110 10001 00001 00010 00100 01000 11111', '3': '11110 00001 00001 01110 00001 00001 11110',
    '4': '00010 00110 01010 10010 11111 00010 00010', '5': '11111 10000 11110 00001 00001 10001 01110',
    '6': '00110 01000 10000 11110 10001 10001 01110', '7': '11111 00001 00010 00100 01000 01000 01000',
    '8': '01110 10001 10001 01110 10001 10001 01110', '9': '01110 10001 10001 01111 00001 00010 01100',
    ':': '00000 00100 00100 00000 00100 00100 00000', '.': '00000 00000 00000 00000 00000 00100 00100',
    '+': '00000 00100 00100 11111 00100 00100 00000', '-': '00000 00000 00000 11111 00000 00000 00000',
    'f': '00110 01001 01000 11100 01000 01000 01000', 'b': '10000 10000 10110 11001 10001 10001 11110',
    ' ': '00000 00000 00000 00000 00000 00000 00000', '&': '01100 10010 10100 01000 10101 10010 01101',
}


def draw_text_np(img, x, y, text, scale=2, color=(235, 235, 235)):
    np = M.np
    for ch in text:
        g = GLYPHS.get(ch, GLYPHS[' '])
        bits = np.array([[c == '1' for c in row] for row in g.split()], bool)
        bits = np.kron(bits, np.ones((scale, scale), bool))
        h, w = bits.shape
        sub = img[y:y + h, x:x + w]
        sub[bits[:sub.shape[0], :sub.shape[1]]] = color
        x += (5 + 1) * scale
    return img


def png_bytes(rgb):
    np = M.np
    h, w, _ = rgb.shape
    raw = b''.join(b'\x00' + rgb[r].tobytes() for r in range(h))

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def save_without_pillow(rgb, out, ff):
    ext = os.path.splitext(out)[1].lower()
    data = png_bytes(rgb)
    if ext == '.png':
        open(out, 'wb').write(data)
        return out
    fd, tmp = tempfile.mkstemp(suffix='.png')
    os.close(fd)
    try:
        open(tmp, 'wb').write(data)
        r = subprocess.run([ff, '-v', 'error', '-y', '-i', tmp, '-q:v', '3', '-frames:v', '1', '-update', '1', out],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if r.returncode != 0 or not os.path.isfile(out):
            r = subprocess.run([ff, '-v', 'error', '-y', '-i', tmp, '-q:v', '3', '-frames:v', '1', out],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if r.returncode == 0 and os.path.isfile(out):
            return out
        alt = os.path.splitext(out)[0] + '.png'
        open(alt, 'wb').write(data)
        sys.stderr.write('could not encode JPEG without Pillow; wrote PNG instead\n')
        return alt
    finally:
        os.remove(tmp)


def main():
    M.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('video')
    ap.add_argument('out')
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--every', type=int, help='take every Nth frame')
    g.add_argument('--count', type=int, help='take N evenly spaced frames (default 24)')
    ap.add_argument('--cols', type=int, default=6)
    ap.add_argument('--width', type=int, default=320, help='tile width in pixels')
    ap.add_argument('--start', type=float, default=None, help="film time (s) of the video's first frame")
    ap.add_argument('--start-bar', type=int, default=None, help="the video's first frame is the downbeat of this bar")
    ap.add_argument('--timing', help='timing.json or board.json, for bar.beat labels')
    ap.add_argument('--labels', action='store_true', help='write timecode / frame (/ bar.beat) under each tile')
    ap.add_argument('--json', help='write the list of tiles (frame, time, bar.beat) here')
    M.add_ffmpeg_arg(ap)
    a = ap.parse_args()
    M.need_numpy()
    np = M.np

    T = M.load_timing(a.timing) if a.timing else None
    grid = None
    if T and T.get('bpm') and T.get('offset') is not None:
        grid = (float(T['bpm']), float(T['offset']), int(T.get('beatsPerBar') or 4))
    if a.start_bar is not None:
        if not grid:
            ap.error('--start-bar needs --timing with bpm and offset')
        start = M.bar_time(a.start_bar, *grid)
    else:
        start = a.start or 0.0

    ff = M.find_ffmpeg(a.ffmpeg, near=[a.video])
    info = M.probe(a.video, ff)
    fps = info['fps'] or 30.0
    w, h = M.even_size(info['width'], info['height'], a.width)
    est = info['nb_frames'] or (int(round(info['duration'] * fps)) if info['duration'] else None)

    # choose frame indices; the exact count is only known after decoding, so pick on the fly and fix the tail
    if a.every:
        want = None
        step = max(1, a.every)
    else:
        count = a.count or 24
        want = [int(round(i * (est - 1) / max(1, count - 1))) for i in range(count)] if est else None
        step = None
    keep = {}
    last = None
    n = 0
    for i, fr in enumerate(M.iter_frames(a.video, ff, w, h, gray=False)):
        n = i + 1
        last = fr
        if (step and i % step == 0) or (want and i in want):
            keep[i] = fr.copy()
    if not step and (want is None or len(keep) < len(want)):
        # the estimate overshot (or was missing): make sure the last frame is in
        if last is not None and (n - 1) not in keep:
            keep[n - 1] = last.copy()
    idx = sorted(keep)
    if not step and a.count and len(idx) > a.count:
        idx = idx[:a.count - 1] + [idx[-1]]

    lab_h = 0
    labels = []
    for i in idx:
        t = start + i / fps
        s = '%s f%d' % (M.timecode(t), int(round(t * fps)))
        if grid:
            s += ' b' + M.barbeat(t, *grid)
        labels.append(s)
    if a.labels:
        lab_h = 22 if Image is not None else 2 * 7 + 8
    cols = max(1, min(a.cols, len(idx)))
    rows = (len(idx) + cols - 1) // cols
    gap = 4
    W = cols * w + (cols + 1) * gap
    H = rows * (h + lab_h) + (rows + 1) * gap
    bg = (18, 18, 18)

    if Image is not None:
        sheet = Image.new('RGB', (W, H), bg)
        draw = ImageDraw.Draw(sheet)
        try:
            font = ImageFont.load_default(size=14)
        except TypeError:
            font = ImageFont.load_default()
        for k, i in enumerate(idx):
            x = gap + (k % cols) * (w + gap)
            y = gap + (k // cols) * (h + lab_h + gap)
            sheet.paste(Image.fromarray(keep[i]), (x, y))
            if a.labels:
                draw.text((x + 3, y + h + 3), labels[k], fill=(235, 235, 235), font=font)
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        if os.path.splitext(a.out)[1].lower() in ('.jpg', '.jpeg'):
            sheet.save(a.out, quality=88)
        else:
            sheet.save(a.out)
        out = a.out
    else:
        img = np.empty((H, W, 3), np.uint8)
        img[:] = bg
        for k, i in enumerate(idx):
            x = gap + (k % cols) * (w + gap)
            y = gap + (k // cols) * (h + lab_h + gap)
            img[y:y + h, x:x + w] = keep[i]
            if a.labels:
                draw_text_np(img, x + 3, y + h + 4, labels[k], scale=2)
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        out = save_without_pillow(img, a.out, ff)
    print('%s: %d tiles (%dx%d each, %d cols) from %d frames at %g fps%s'
          % (out, len(idx), w, h, cols, n, fps, '' if Image is not None else ' [no Pillow: numpy tiling]'))
    if a.json:
        M.write_json(a.json, {'video': a.video, 'out': out, 'fps': fps, 'frames': n, 'start': start,
                              'tiles': [{'frame': i, 'filmT': round(start + i / fps, 3), 'label': l} for i, l in zip(idx, labels)]})


if __name__ == '__main__':
    main()
