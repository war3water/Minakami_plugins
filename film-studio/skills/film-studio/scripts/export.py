"""Export a film board to editors and to paper: OTIO, FCPXML 1.9, CMX3600 EDL, SRT and WebVTT, a print-ready
storyboard sheet (HTML) and its PDF.

Every shot becomes a still clip of its storyboard frame, lasting exactly its span on the frame grid of
brief.format.fps (start and end frames are round(t * fps), so clips are contiguous). A shot without a frame
becomes a gap with a marker. The track in timing.audio runs under the whole timeline. Sections and hits
become markers (sections blue, hits red, missing frames yellow). See references/export.md.

Usage:
  python export.py <board.json> [--all] [--otio F] [--fcpxml F] [--edl F] [--srt F] [--vtt F] [--sheet F.html]
                   [--pdf F.pdf] [--out DIR] [--name NAME] [--srt-source auto|text|vo|both]
                   [--relative] [--otio-v1] [--drop-frame] [--inline] [--paper a4|letter] [--per-page 6|8]
                   [--browser PATH] [--ffmpeg PATH]
Examples:
  python export.py .film-studio/dfs/board.json                  # everything into .film-studio/dfs/export/
  python export.py board.json --fcpxml cut.fcpxml --srt cut.srt
  python export.py board.json --pdf export/sheet.pdf --inline   # the sheet HTML is written next to the PDF

  --all          every format into --out (default <board folder>/export/) as <name>.otio, .fcpxml, .edl,
                 .srt, <name>_sheet.html, <name>_sheet.pdf; this is the default when no output is named
  --name         base name for --all (default: the board folder's name)
  --caption-chars  most characters in one subtitle: longer lines split at clause breaks, the time shared by length
  --srt-source   auto (default: VO lines if timing.vo has any, else on-screen text), text, vo or both
  --relative     OTIO media paths relative to the .otio file instead of absolute file:// URLs
                 (FCPXML always needs absolute URLs; the EDL carries file names only)
  --otio-v1      write Clip.1 / Marker.1 for OpenTimelineIO older than 0.15
  --drop-frame   drop-frame timecode in the EDL and FCPXML when fps is 29.97 or 59.94
  --inline       embed the frames in the sheet HTML as data URIs (one self-contained file)
  --browser      Edge or Chrome executable for the PDF (default: _media.find_browser, Playwright, PATH)
Exit code: 0 written, 1 a requested output failed (e.g. no browser for --pdf), 2 bad board or usage.
"""
import argparse
import base64
import html
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _media as M  # noqa: E402

COLORS = {'section': 'BLUE', 'hit': 'RED', 'missing': 'YELLOW'}
NTSC = ((24000, 1001), (30000, 1001), (48000, 1001), (60000, 1001), (120000, 1001))


class BoardError(Exception):
    pass


# ---------------------------------------------------------------- model

def fps_rational(fps):
    f = float(fps)
    for n, d in NTSC:
        if abs(f - n / float(d)) < 0.006:
            return Fraction(n, d)
    return Fraction(f).limit_denominator(1001)


def clip_text(s, n=40):
    s = ' '.join(str(s or '').split())
    return s if len(s) <= n else s[:n - 1].rstrip() + '…'


def load_board(path):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            b = json.load(f)
    except (OSError, ValueError) as e:
        raise BoardError('cannot read %s: %s' % (path, e))
    if not isinstance(b, dict):
        raise BoardError('%s is not a board (no JSON object)' % path)
    fmt = (b.get('brief') or {}).get('format')
    if not isinstance(fmt, dict) or not fmt.get('fps'):
        raise BoardError('brief.format.fps is missing: the export needs the frame rate')
    try:
        fps = float(fmt['fps'])
        w, h = int(fmt.get('w') or 1920), int(fmt.get('h') or 1080)
    except (TypeError, ValueError):
        raise BoardError('brief.format must hold numbers: {"w": 1920, "h": 1080, "fps": 30}')
    if fps <= 0 or w <= 0 or h <= 0:
        raise BoardError('brief.format has a zero or negative value')
    return b, fps, w, h


def build_model(board_path, b, fps, w, h):
    bdir = os.path.dirname(os.path.abspath(board_path))
    T = b.get('timing') or {}
    rate = fps_rational(fps)
    fpsf = float(rate)
    warnings = []

    def fr(t):
        return int(round(float(t) * fpsf))

    shots = []
    for sc in b.get('scenes') or []:
        for sh in sc.get('shots') or []:
            try:
                f0, f1 = float(sh['from']), float(sh['to'])
            except (KeyError, TypeError, ValueError):
                raise BoardError('shot %s has no numeric from/to' % sh.get('id', '?'))
            shots.append((f0, f1, sh, sc))
    shots.sort(key=lambda x: x[0])
    dur = T.get('duration')
    try:
        dur = float(dur) if dur is not None else None
    except (TypeError, ValueError):
        dur = None
    last = max([s[1] for s in shots] or [0.0])
    if dur is None and not shots:
        raise BoardError('timing.duration is missing and there are no shots')
    total = fr(max(dur or 0.0, last))
    if total <= 0:
        raise BoardError('the film is zero frames long')

    items, cursor = [], 0
    for f0, f1, sh, sc in shots:
        s, e = max(fr(f0), cursor), min(fr(f1), total)
        if e <= s:
            warnings.append('shot %s is shorter than a frame after snapping (or overlaps); skipped'
                            % sh.get('id'))
            continue
        if s > cursor:
            items.append({'kind': 'gap', 's': cursor, 'e': s, 'shot': None, 'scene': None})
        frame = sh.get('frame')
        absf = os.path.normpath(os.path.join(bdir, frame)) if frame else None
        if absf and not os.path.isfile(absf):
            warnings.append('shot %s: frame %s not found; exported as offline media' % (sh.get('id'), frame))
        if absf and os.path.splitext(absf)[1].lower() == '.svg':
            warnings.append('shot %s: %s is SVG; editors do not import SVG stills (render a PNG)'
                            % (sh.get('id'), frame))
        items.append({'kind': 'clip' if frame else 'gap', 's': s, 'e': e, 'shot': sh, 'scene': sc,
                      'frame': frame, 'abs': absf})
        cursor = e
    if cursor < total:
        items.append({'kind': 'gap', 's': cursor, 'e': total, 'shot': None, 'scene': None})
    for it in items:
        sh = it['shot']
        if sh:
            it['name'] = (sh.get('id') or '?') + (' ' + clip_text(sh.get('picture'), 36) if sh.get('picture') else '')
        else:
            it['name'] = 'Gap'

    markers = []

    def clamp(f):
        return min(max(f, 0), total - 1)
    for sec in T.get('sections') or []:
        try:
            s, e = clamp(fr(sec['from'])), min(fr(sec['to']), total)
        except (KeyError, TypeError, ValueError):
            continue
        note = sec.get('note') or ''
        markers.append({'kind': 'section', 'f': s, 'd': max(e - s, 1), 'name': 'Section: %s' % sec.get('name', ''),
                        'comment': note, 'color': COLORS['section']})
    for hit in T.get('hits') or []:
        try:
            f = clamp(fr(hit['t']))
        except (KeyError, TypeError, ValueError):
            continue
        st = hit.get('strength')
        markers.append({'kind': 'hit', 'f': f, 'd': 0,
                        'name': 'Hit: %s' % (hit.get('label') or 'hit') + (' (%s)' % st if st else ''),
                        'comment': 't=%.3f s' % float(hit['t']), 'color': COLORS['hit']})
    for it in items:
        if it['shot'] is not None and it['kind'] == 'gap':
            sh = it['shot']
            markers.append({'kind': 'missing', 'f': it['s'], 'd': it['e'] - it['s'],
                            'name': '%s: no frame' % sh.get('id'), 'comment': clip_text(sh.get('picture'), 200),
                            'color': COLORS['missing']})
    markers.sort(key=lambda m: (m['f'], m['kind']))

    audio = None
    if T.get('audio'):
        aabs = os.path.normpath(os.path.join(bdir, T['audio']))
        if not os.path.isfile(aabs):
            warnings.append('timing.audio %s not found; exported as offline media' % T['audio'])
        audio = {'rel': T['audio'], 'abs': aabs, 'name': os.path.basename(aabs), 'f': total,
                 'avail': total, 'channels': 2, 'rate': 48000}
    return {'board': b, 'bdir': bdir, 'fps': fps, 'rate': rate, 'fpsf': fpsf, 'w': w, 'h': h,
            'total': total, 'items': items, 'markers': markers, 'audio': audio, 'warnings': warnings,
            'title': b.get('title') or 'Film', 'timing': T, 'fr': fr}


def probe_audio(model, flag):
    """Real length and layout of the track, when an ffmpeg is around; quiet otherwise."""
    a = model['audio']
    if not a or not os.path.isfile(a['abs']):
        return
    old = sys.stderr
    sys.stderr = io.StringIO()
    try:
        ff = M.find_ffmpeg(flag, near=a['abs'], quiet=True)
        info = M.probe(a['abs'], ff)
    except (SystemExit, Exception):
        info = None
    finally:
        sys.stderr = old
    if info and info.get('duration'):
        avail = int(math.floor(info['duration'] * model['fpsf'] + 1e-6))
        a['avail'] = max(avail, 1)
        a['f'] = min(model['total'], a['avail'])


# ---------------------------------------------------------------- timecode

def tc_base(rate):
    return int(round(float(rate)))


def frames_to_tc(f, rate, drop=False):
    base = tc_base(rate)
    sep = ':'
    if drop and base in (30, 60) and rate.denominator == 1001:
        dropn = base // 15
        per10 = base * 600 - dropn * 9
        perm = base * 60 - dropn
        d, m = divmod(f, per10)
        f = f + dropn * 9 * d + (dropn * ((m - dropn) // perm) if m > dropn else 0)
        sep = ';'
    ff = f % base
    s = f // base
    return '%02d:%02d:%02d%s%02d' % (s // 3600, (s // 60) % 60, s % 60, sep, ff)


def is_drop(model, want):
    return bool(want) and model['rate'].denominator == 1001 and tc_base(model['rate']) in (30, 60)


def file_url(p):
    return Path(os.path.abspath(p)).as_uri()


# ---------------------------------------------------------------- OTIO

def rt(v, rate):
    return {'OTIO_SCHEMA': 'RationalTime.1', 'rate': rate, 'value': float(v)}


def trange(s, d, rate):
    return {'OTIO_SCHEMA': 'TimeRange.1', 'duration': rt(d, rate), 'start_time': rt(s, rate)}


def otio_marker(m, rate, v1):
    o = {'OTIO_SCHEMA': 'Marker.1' if v1 else 'Marker.2', 'metadata': {'film_studio': {'kind': m['kind']}},
         'name': m['name'], 'color': m['color'], 'marked_range': trange(m['f'], m['d'], rate)}
    if v1:
        if m['comment']:
            o['metadata']['film_studio']['comment'] = m['comment']
    else:
        o['comment'] = m['comment']
    return o


def otio_item(schema, name, rng, rate, v1, meta=None, markers=None, ref=None):
    o = {'OTIO_SCHEMA': schema, 'metadata': meta or {}, 'name': name, 'source_range': rng,
         'effects': [], 'markers': markers or []}
    if not v1:
        o['enabled'] = True
    if ref is not None:
        if schema == 'Clip.1':
            o['media_reference'] = ref
        else:
            o['active_media_reference_key'] = 'DEFAULT_MEDIA'
            o['media_references'] = {'DEFAULT_MEDIA': ref}
    return o


def otio_ref(path, avail, rate, out_dir, relative):
    if relative:
        url = os.path.relpath(path, out_dir).replace(os.sep, '/')
    else:
        url = file_url(path)
    return {'OTIO_SCHEMA': 'ExternalReference.1', 'metadata': {}, 'name': os.path.basename(path),
            'available_range': trange(0, avail, rate), 'available_image_bounds': None, 'target_url': url}


def shot_meta(sh, sc):
    keep = ('id', 'picture', 'text', 'motion', 'hit', 'transition', 'status', 'v', 'frame')
    d = dict((k, sh[k]) for k in keep if sh.get(k) not in (None, '', []))
    if sc:
        d['scene'] = sc.get('id')
    return {'film_studio': d}


def track_obj(name, kind, children, v1):
    o = {'OTIO_SCHEMA': 'Track.1', 'metadata': {}, 'name': name, 'source_range': None, 'effects': [],
         'markers': [], 'children': children, 'kind': kind}
    if not v1:
        o['enabled'] = True
    return o


def write_otio(model, out, relative=False, v1=False):
    rate = model['fpsf']
    out_dir = os.path.dirname(os.path.abspath(out))
    clip_schema = 'Clip.1' if v1 else 'Clip.2'
    vids, n_clip, n_gap = [], 0, 0
    for it in model['items']:
        d = it['e'] - it['s']
        rng = trange(0, d, rate)
        if it['kind'] == 'clip':
            n_clip += 1
            vids.append(otio_item(clip_schema, it['name'], rng, rate, v1, shot_meta(it['shot'], it['scene']),
                                  ref=otio_ref(it['abs'], d, rate, out_dir, relative)))
        else:
            n_gap += 1
            mk, meta = [], {}
            if it['shot'] is not None:
                sh = it['shot']
                meta = shot_meta(sh, it['scene'])
                mk = [otio_marker({'kind': 'missing', 'f': 0, 'd': d, 'name': '%s: no frame' % sh.get('id'),
                                   'comment': clip_text(sh.get('picture'), 200), 'color': COLORS['missing']},
                                  rate, v1)]
            vids.append(otio_item('Gap.1', it['name'] if it['shot'] else '', rng, rate, v1, meta, mk))
    tracks = [track_obj('V1 Storyboard', 'Video', vids, v1)]
    a = model['audio']
    if a:
        auds = [otio_item(clip_schema, a['name'], trange(0, a['f'], rate), rate, v1,
                          {'film_studio': {'audio': a['rel']}},
                          ref=otio_ref(a['abs'], a['avail'], rate, out_dir, relative))]
        if a['f'] < model['total']:
            auds.append(otio_item('Gap.1', '', trange(0, model['total'] - a['f'], rate), rate, v1))
        tracks.append(track_obj('A1 Music' if model['timing'].get('source') == 'music' else 'A1 Audio', 'Audio',
                                auds, v1))
    stack_markers = [otio_marker(m, rate, v1) for m in model['markers'] if m['kind'] != 'missing']
    stack = {'OTIO_SCHEMA': 'Stack.1', 'metadata': {}, 'name': 'tracks', 'source_range': None, 'effects': [],
             'markers': stack_markers, 'children': tracks}
    if not v1:
        stack['enabled'] = True
    tl = {'OTIO_SCHEMA': 'Timeline.1', 'metadata': {'film_studio': {
        'board': os.path.basename(model['board_path']), 'fps': model['fps'],
        'format': {'w': model['w'], 'h': model['h']}, 'duration': model['total'] / rate}},
        'name': model['title'], 'global_start_time': rt(0, rate), 'tracks': stack}
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(tl, f, ensure_ascii=False, indent=4)
        f.write('\n')
    n_mk = len(stack_markers) + sum(1 for m in model['markers'] if m['kind'] == 'missing')
    return '%d clips, %d gaps, %s, %d markers' % (n_clip, n_gap, '1 audio clip' if a else 'no audio', n_mk)


# ---------------------------------------------------------------- FCPXML

def ftime(f, rate):
    """Frame count to an FCPXML rational time string on the frame grid."""
    t = Fraction(f) / rate
    if t == 0:
        return '0s'
    if t.denominator == 1:
        return '%ds' % t.numerator
    return '%d/%ds' % (t.numerator, t.denominator)


def fcp_format_name(w, h, rate):
    codes = {Fraction(24000, 1001): '2398', Fraction(24): '24', Fraction(25): '25', Fraction(30000, 1001): '2997',
             Fraction(30): '30', Fraction(50): '50', Fraction(60000, 1001): '5994', Fraction(60): '60'}
    c = codes.get(rate)
    sizes = {(1920, 1080): '1080p', (1280, 720): '720p', (3840, 2160): '3840x2160p', (4096, 2160): '4096x2160p'}
    s = sizes.get((w, h))
    return ('FFVideoFormat%s%s' % (s, c)) if (c and s) else None


def image_size(path):
    """(w, h) of a PNG, JPEG or GIF from its header; None when unknown."""
    try:
        with open(path, 'rb') as f:
            head = f.read(26)
            if head[:8] == b'\x89PNG\r\n\x1a\n':
                return int.from_bytes(head[16:20], 'big'), int.from_bytes(head[20:24], 'big')
            if head[:6] in (b'GIF87a', b'GIF89a'):
                return int.from_bytes(head[6:8], 'little'), int.from_bytes(head[8:10], 'little')
            if head[:2] != b'\xff\xd8':
                return None
            f.seek(2)
            while True:
                b = f.read(1)
                while b and b != b'\xff':
                    b = f.read(1)
                while b == b'\xff':
                    b = f.read(1)
                if not b:
                    return None
                mk = b[0]
                if mk in (0xd8, 0x01) or 0xd0 <= mk <= 0xd7:
                    continue
                ln = int.from_bytes(f.read(2), 'big')
                if 0xc0 <= mk <= 0xcf and mk not in (0xc4, 0xc8, 0xcc):
                    d = f.read(5)
                    return int.from_bytes(d[3:5], 'big'), int.from_bytes(d[1:3], 'big')
                f.seek(ln - 2, 1)
    except (OSError, IndexError, ValueError):
        return None


def indent_xml(el, level=0):
    pad = '\n' + '    ' * level
    if len(el):
        if not (el.text or '').strip():
            el.text = pad + '    '
        for ch in el:
            indent_xml(ch, level + 1)
        if not (ch.tail or '').strip():
            ch.tail = pad
    if level and not (el.tail or '').strip():
        el.tail = pad


def write_fcpxml(model, out, drop=False):
    rate = model['rate']
    E = ET.Element
    root = E('fcpxml', version='1.9')
    res = ET.SubElement(root, 'resources')
    fmt = {'id': 'r1'}
    name = fcp_format_name(model['w'], model['h'], rate)
    if name:
        fmt['name'] = name
    fmt.update({'frameDuration': ftime(1, rate), 'width': str(model['w']), 'height': str(model['h'])})
    if name:
        fmt['colorSpace'] = '1-1-1 (Rec. 709)'
    ET.SubElement(res, 'format', fmt)
    nid = [2]

    def new_id():
        nid[0] += 1
        return 'r%d' % (nid[0] - 1)

    still_formats, assets = {}, {}
    for it in model['items']:
        if it['kind'] != 'clip' or it['abs'] in assets:
            continue
        size = image_size(it['abs']) or (model['w'], model['h'])
        if size not in still_formats:
            fid = new_id()
            still_formats[size] = fid
            ET.SubElement(res, 'format', {'id': fid, 'name': 'FFVideoFormatRateUndefined', 'width': str(size[0]),
                                          'height': str(size[1])})
        aid = new_id()
        assets[it['abs']] = aid
        a = ET.SubElement(res, 'asset', {'id': aid, 'name': os.path.splitext(os.path.basename(it['abs']))[0],
                                         'start': '0s', 'duration': '0s', 'hasVideo': '1',
                                         'format': still_formats[size], 'videoSources': '1'})
        ET.SubElement(a, 'media-rep', {'kind': 'original-media', 'src': file_url(it['abs'])})
    au = model['audio']
    if au:
        audio_id = new_id()
        a = ET.SubElement(res, 'asset', {'id': audio_id, 'name': os.path.splitext(au['name'])[0], 'start': '0s',
                                         'duration': ftime(au['avail'], rate), 'hasAudio': '1',
                                         'audioSources': '1', 'audioChannels': str(au['channels']),
                                         'audioRate': str(au['rate'])})
        ET.SubElement(a, 'media-rep', {'kind': 'original-media', 'src': file_url(au['abs'])})
    lib = ET.SubElement(root, 'library')
    ev = ET.SubElement(lib, 'event', name=model['title'])
    proj = ET.SubElement(ev, 'project', name=model['title'] + ' storyboard')
    seq = ET.SubElement(proj, 'sequence', {'format': 'r1', 'duration': ftime(model['total'], rate), 'tcStart': '0s',
                                           'tcFormat': 'DF' if drop else 'NDF', 'audioLayout': 'stereo',
                                           'audioRate': '48k'})
    spine = ET.SubElement(seq, 'spine')
    elems = []
    for it in model['items']:
        d = it['e'] - it['s']
        if it['kind'] == 'clip':
            el = ET.SubElement(spine, 'video', {'ref': assets[it['abs']], 'offset': ftime(it['s'], rate),
                                                'name': it['name'], 'start': '0s', 'duration': ftime(d, rate)})
        else:
            el = ET.SubElement(spine, 'gap', {'name': it['name'] if it['shot'] else 'Gap',
                                              'offset': ftime(it['s'], rate), 'start': '0s',
                                              'duration': ftime(d, rate)})
        elems.append((it, el))
    if au and elems:
        ET.SubElement(elems[0][1], 'asset-clip', {'ref': audio_id, 'lane': '-1', 'offset': '0s',
                                                   'name': os.path.splitext(au['name'])[0], 'start': '0s',
                                                   'duration': ftime(au['f'], rate),
                                                   'audioRole': 'music' if model['timing'].get('source') == 'music'
                                                   else 'dialogue'})
    n = 0
    one = ftime(1, rate)
    for m in model['markers']:
        for it, el in elems:
            if it['s'] <= m['f'] < it['e']:
                break
        else:
            continue
        start = ftime(m['f'] - it['s'], rate)
        if m['kind'] == 'section':
            att = {'start': start, 'duration': one, 'value': m['name'], 'posterOffset': '0s'}
            if m['comment']:
                att['note'] = m['comment']
            ET.SubElement(el, 'chapter-marker', att)
        else:
            att = {'start': start, 'duration': one, 'value': m['name']}
            if m['kind'] == 'missing':
                att['completed'] = '0'
            if m['comment']:
                att['note'] = m['comment']
            ET.SubElement(el, 'marker', att)
        n += 1
    indent_xml(root)
    body = ET.tostring(root, encoding='unicode')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n\n' + body + '\n')
    nc = sum(1 for it in model['items'] if it['kind'] == 'clip')
    return '%d clips, %d gaps, %s, %d markers' % (nc, len(model['items']) - nc,
                                                  '1 audio clip' if au else 'no audio', n)


# ---------------------------------------------------------------- EDL

def edl_line(num, reel, track, s_in, s_out, r_in, r_out, width):
    return '%0*d  %-8s %-5s %-4s %3s %s %s %s %s' % (width, num, reel, track, 'C', '', s_in, s_out, r_in, r_out)


def write_edl(model, out, drop=False):
    rate = model['rate']

    def tc(f):
        return frames_to_tc(f, rate, drop)
    items = model['items']
    n_ev = len(items) + (1 if model['audio'] else 0)
    width = max(3, len(str(n_ev)))
    title = ' '.join(model['title'].split())[:70]
    lines = ['TITLE: %s' % title, 'FCM: %s' % ('DROP FRAME' if drop else 'NON-DROP FRAME'), '']
    locs = {}
    for m in model['markers']:
        for i, it in enumerate(items):
            if it['s'] <= m['f'] < it['e']:
                locs.setdefault(i, []).append(m)
                break
    num = 0
    for i, it in enumerate(items):
        num += 1
        d = it['e'] - it['s']
        reel = 'AX' if it['kind'] == 'clip' else 'BL'
        lines.append(edl_line(num, reel, 'V', tc(0), tc(d), tc(it['s']), tc(it['e']), width))
        if it['kind'] == 'clip':
            lines.append('* FROM CLIP NAME: %s' % os.path.basename(it['abs']))
        if it['shot'] is not None:
            sh = it['shot']
            pic = ' '.join(str(sh.get('picture') or '').split())
            pic = pic if len(pic) <= 60 else pic[:57].rstrip() + '...'
            lines.append('* COMMENT: %s' % ((sh.get('id') or '?') + (' ' + pic if pic else '')))
        for m in locs.get(i, []):
            lines.append('* LOC: %s %-7s %s' % (tc(m['f']), m['color'], ' '.join(m['name'].split())))
        lines.append('')
    if model['audio']:
        a = model['audio']
        num += 1
        lines.append(edl_line(num, 'AX', 'A', tc(0), tc(a['f']), tc(0), tc(a['f']), width))
        lines.append('* FROM CLIP NAME: %s' % a['name'])
        lines.append('')
    with open(out, 'w', encoding='utf-8', newline='\r\n') as f:
        f.write('\n'.join(lines))
    nv = len(items)
    return '%d events (%d V%s), %d LOC' % (num, nv, ', 1 A' if model['audio'] else '',
                                           sum(len(v) for v in locs.values()))


# ---------------------------------------------------------------- SRT

def srt_time(t):
    ms = int(round(max(t, 0.0) * 1000))
    return '%02d:%02d:%02d,%03d' % (ms // 3600000, (ms // 60000) % 60, (ms // 1000) % 60, ms % 1000)


def srt_cues(model, source):
    T = model['timing']
    vo = [v for v in (T.get('vo') or []) if (v.get('text') or '').strip()]
    if source == 'auto':
        source = 'vo' if vo else 'text'
    cues = []
    if source in ('text', 'both'):
        for it in model['items']:
            sh = it['shot']
            if not sh:
                continue
            txt = sh.get('text')
            if isinstance(txt, str):
                txt = [txt]
            lines = [' '.join(str(x).split()) for x in (txt or []) if str(x).strip()]
            if lines:
                cues.append((it['s'] / model['fpsf'], it['e'] / model['fpsf'], '\n'.join(lines)))
    if source in ('vo', 'both'):
        for v in vo:
            try:
                a, b = float(v['from']), float(v['to'])
            except (KeyError, TypeError, ValueError):
                continue
            lines = [' '.join(x.split()) for x in str(v['text']).splitlines() if x.strip()]
            if b > a and lines:
                cues.append((a, b, '\n'.join(lines)))
    cues.sort(key=lambda c: (c[0], c[1]))
    return cues, source


_CJK = re.compile('[⺀-鿿가-힯豈-﫿＀-￯　-〿]')


def _wrap_caption(text, per_line):
    """Two balanced lines at most (a caption that needs more is split in time first)."""
    if len(text) <= per_line:
        return text
    cjk = bool(_CJK.search(text))
    best, cut = None, None
    for i in range(1, len(text)):
        if not (cjk or text[i] == ' '):
            continue
        if cjk and text[i] in '，。、！？；：」』）》':
            continue   # never start a line with closing punctuation
        a, b = text[:i].rstrip(), text[i:].lstrip()
        score = abs(len(a) - len(b)) + (0 if a[-1:] in ',，、;；:：.。' else 12 if cjk else 4)
        if max(len(a), len(b)) > per_line:
            score += 100
        if best is None or score < best:
            best, cut = score, (a, b)
    return '\n'.join(cut) if cut else text


def caption_cues(cues, max_chars=None):
    """Split long subtitle cues into captions people can read: at most two lines of about 42 characters
    (16 for Chinese and Japanese), at sentence or clause breaks, the time shared by length."""
    out = []
    for a, b, txt in cues:
        cjk = bool(_CJK.search(txt))
        flat = ''.join(txt.split('\n')) if cjk else ' '.join(txt.split('\n'))
        per_line = 16 if cjk else 42
        limit = max_chars or per_line * 2
        if len(flat) <= limit:
            out.append((a, b, _wrap_caption(flat, per_line)))
            continue
        parts = re.findall(r'[^，。、！？；：,.!?;:]+[，。、！？；：,.!?;:]*\s*', flat) or [flat]
        chunks, cur = [], ''
        for part in parts:
            if cur and len(cur) + len(part) > limit:
                chunks.append(cur.strip())
                cur = ''
            while len(part) > limit:   # one clause longer than a caption: break at a space (anywhere for CJK)
                k = limit if cjk else part.rfind(' ', 0, limit)
                k = k if k > 0 else limit
                chunks.append(part[:k].strip())
                part = part[k:]
            cur += part
        if cur.strip():
            chunks.append(cur.strip())
        total = float(sum(len(c) for c in chunks)) or 1.0
        t = a
        for c in chunks:
            e = t + (b - a) * len(c) / total
            out.append((t, e, _wrap_caption(c, per_line)))
            t = e
    return out


def write_srt(model, out, source, max_chars=None):
    cues, used = srt_cues(model, source)
    cues = caption_cues(cues, max_chars)
    parts = []
    for i, (a, b, txt) in enumerate(cues, 1):
        parts.append('%d\n%s --> %s\n%s\n' % (i, srt_time(a), srt_time(b), txt))
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    label = {'text': 'on-screen text', 'vo': 'VO', 'both': 'on-screen text + VO'}[used]
    return '%d subtitles (%s)' % (len(cues), label)


def write_vtt(model, out, source, max_chars=None):
    cues, used = srt_cues(model, source)
    cues = caption_cues(cues, max_chars)
    parts = ['WEBVTT\n']
    for a, b, txt in cues:
        parts.append('%s --> %s\n%s\n' % (srt_time(a).replace(',', '.'), srt_time(b).replace(',', '.'), txt))
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    label = {'text': 'on-screen text', 'vo': 'VO', 'both': 'on-screen text + VO'}[used]
    return '%d captions (%s)' % (len(cues), label)


# ---------------------------------------------------------------- sheet

LABELS = {
    'en': {'picture': 'Picture', 'text': 'On screen', 'motion': 'Motion', 'hit': 'Hit', 'transition': 'Transition',
           'vo': 'VO', 'noframe': 'No frame yet', 'gap': 'Gap', 'notes': '%d notes', 'note': '1 note',
           'open': '%d open', 'page': '%d / %d', 'shots': '%d shots', 'bar': 'bar', 'round': 'round',
           'sheet': 'Storyboard', 'draft': 'draft', 'revised': 'revised', 'locked': 'locked', 'sep': ' · '},
    'zh': {'picture': '画面', 'text': '屏幕文字', 'motion': '运动',
           'hit': '卡点', 'transition': '转场', 'vo': '旁白',
           'noframe': '尚无分镜画面', 'gap': '空白',
           'notes': '%d 条意见', 'note': '1 条意见', 'open': '%d 条未处理',
           'page': '第 %d / %d 页', 'shots': '%d 个镜头', 'bar': '小节',
           'round': '轮次', 'sheet': '分镜表', 'draft': '草稿',
           'revised': '已修改', 'locked': '已锁定', 'sep': ' · '},
}

CSS = """
:root { --ink:#1d1d1f; --mute:#6e6e73; --line:#d2d2d7; --soft:#f5f5f7; --draft:#8e8e93; --revised:#c77700;
  --locked:#1f8a3b; --accent:#0a5bd8; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: #fff; color: var(--ink); }
body { font-family: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, "PingFang SC",
  "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif; font-size: 7.6pt; line-height: 1.32;
  -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.mono { font-family: ui-monospace, "SF Mono", "Cascadia Mono", Consolas, Menlo, monospace;
  font-variant-numeric: tabular-nums; }
.page { width: var(--pw); height: var(--ph); display: flex; flex-direction: column; overflow: hidden;
  break-after: page; page-break-after: always; }
.page:last-child { break-after: auto; page-break-after: auto; }
header { display: flex; align-items: flex-end; gap: 6mm; padding-bottom: 2mm; margin-bottom: 3.2mm;
  border-bottom: 1.1pt solid var(--ink); }
header .t { flex: 1; min-width: 0; }
header h1 { font-size: 13.5pt; line-height: 1.1; margin: 0 0 0.8mm; font-weight: 700; letter-spacing: -0.01em; }
header .brief { color: var(--mute); font-size: 8pt; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
header .meta { color: var(--mute); font-size: 7.4pt; text-align: right; white-space: nowrap; }
header .meta b { color: var(--ink); font-weight: 600; }
.grid { flex: 1; min-height: 0; display: grid; grid-template-columns: repeat(var(--cols), minmax(0, 1fr));
  grid-template-rows: repeat(var(--rows), minmax(0, 1fr)); gap: 3.6mm 4mm; }
.card { border: 0.6pt solid var(--line); border-radius: 1.6mm; overflow: hidden; display: flex;
  flex-direction: column; min-height: 0; break-inside: avoid; page-break-inside: avoid; background: #fff; }
.frame { aspect-ratio: var(--ar); background: #fff; border-bottom: 0.6pt solid var(--line);
  display: flex; align-items: center; justify-content: center; flex: 0 1 auto; min-height: 45%;
  overflow: hidden; }
.frame.empty { background: var(--soft); }
.frame img { width: 100%; height: 100%; object-fit: contain; display: block; }
.frame .none { color: var(--mute); font-size: 8pt; letter-spacing: 0.04em; }
.portrait .card { flex-direction: row; }
.portrait .frame { width: var(--fw); height: 100%; aspect-ratio: auto; flex: none; min-height: 0;
  border-bottom: none; border-right: 0.6pt solid var(--line); }
.portrait .body { flex: 1 1 0; }
.body { padding: 1.8mm 2.2mm 2mm; min-height: 0; min-width: 0; overflow: hidden; flex: 1 0 auto; }
.head { display: flex; align-items: baseline; gap: 1.6mm; margin-bottom: 0.8mm; }
.head .id { font-size: 10.5pt; font-weight: 700; letter-spacing: -0.01em; }
.head .scene { color: var(--mute); flex: 1; min-width: 0; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; }
.pill { display: inline-block; border-radius: 99px; padding: 0.15mm 1.5mm; font-size: 6.4pt; font-weight: 600;
  border: 0.6pt solid currentColor; white-space: nowrap; }
.pill.draft { color: var(--draft); } .pill.revised { color: var(--revised); } .pill.locked { color: var(--locked); }
.pill.v { color: var(--ink); border-color: var(--line); }
.pill.notes { color: #fff; background: var(--accent); border-color: var(--accent); }
.times { color: var(--mute); font-size: 6.7pt; line-height: 1.38; margin-bottom: 1.2mm; }
.times b { color: var(--ink); font-weight: 600; }
dl { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 0.55mm 2mm; margin: 0; }
dt { color: var(--mute); font-size: 6pt; text-transform: uppercase; letter-spacing: 0.05em; padding-top: 0.35mm;
  white-space: nowrap; }
dd { margin: 0; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; }
dd.pic { -webkit-line-clamp: 3; }
dd.txt { font-weight: 600; }
@media screen {
  html, body { background: #e8e8ed; }
  .page { margin: 8mm auto; padding: var(--pad); width: var(--sw); height: var(--sh); background: #fff;
    box-shadow: 0 1px 3px rgba(0,0,0,.12), 0 6px 24px rgba(0,0,0,.08); }
}
"""

# A card with a long text shrinks its frame; give every frame on that page the same (smallest) height.
EQUALIZE = """
(function () {
  if (document.body.classList.contains('portrait')) return;
  document.querySelectorAll('.page').forEach(function (pg) {
    var fr = pg.querySelectorAll('.frame'), h = Infinity;
    fr.forEach(function (x) { h = Math.min(h, x.getBoundingClientRect().height); });
    if (isFinite(h)) fr.forEach(function (x) { x.style.flex = '0 1 auto'; x.style.minHeight = '0';
      x.style.height = h + 'px'; x.style.aspectRatio = 'auto'; });
  });
})();
"""

PAPER = {'a4': ('A4 landscape', 297.0, 210.0), 'letter': ('letter landscape', 279.4, 215.9)}


def feedback_counts(bdir):
    p = os.path.join(bdir, 'feedback.json')
    counts = {}
    try:
        with open(p, 'r', encoding='utf-8') as f:
            fb = json.load(f)
    except (OSError, ValueError):
        return counts
    for n in fb.get('notes') or []:
        if not isinstance(n, dict) or n.get('parent'):
            continue
        ids = set()
        tg = n.get('target') or {}
        if tg.get('kind') == 'shot' and tg.get('id'):
            ids.add(tg['id'])
        if isinstance(n.get('shot'), dict) and n['shot'].get('id'):
            ids.add(n['shot']['id'])
        st = n.get('status') or ('verified' if n.get('resolved') else 'open')
        for i in ids:
            c = counts.setdefault(i, [0, 0])
            c[0] += 1
            if st in ('open', 'reopened', 'doing'):
                c[1] += 1
    return counts


def img_src(path, out_dir, inline):
    if inline and os.path.isfile(path):
        ext = os.path.splitext(path)[1].lower().lstrip('.')
        mime = {'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'png': 'image/png', 'gif': 'image/gif',
                'webp': 'image/webp', 'svg': 'image/svg+xml'}.get(ext, 'application/octet-stream')
        with open(path, 'rb') as f:
            return 'data:%s;base64,%s' % (mime, base64.b64encode(f.read()).decode('ascii'))
    try:
        rel = os.path.relpath(path, out_dir).replace(os.sep, '/')
    except ValueError:  # another drive on Windows
        return file_url(path)
    from urllib.parse import quote
    return quote(rel)


def write_sheet(model, out, inline=False, paper='a4', per_page=6):
    b = model['board']
    lang = 'zh' if str(b.get('lang') or '').lower().startswith('zh') else 'en'
    L = LABELS[lang]
    e = html.escape
    out_dir = os.path.dirname(os.path.abspath(out))
    T = model['timing']
    rate, fpsf = model['rate'], model['fpsf']
    grid = None
    if T.get('bpm') and T.get('offset') is not None:
        try:
            grid = (float(T['bpm']), float(T['offset']), int(T.get('beatsPerBar') or 4))
        except (TypeError, ValueError):
            grid = None
    notes = feedback_counts(model['bdir'])
    vo = T.get('vo') or []
    shots = [it for it in model['items'] if it['shot'] is not None]
    portrait = model['h'] > model['w']
    if portrait:  # tall frames sit left of the text: two wide columns
        cols, rows = 2, per_page // 2
    else:
        cols, rows = per_page // 2, 2
    per = cols * rows
    pages = [shots[i:i + per] for i in range(0, len(shots), per)] or [[]]
    pname, pw, ph = PAPER[paper]
    mx, my = 10.0, 9.0
    card_h = (ph - 2 * my - 14.5 - (rows - 1) * 3.6) / rows
    frame_w = card_h * model['w'] / float(model['h'])
    brief = b.get('brief') or {}
    meta_bits = ['%.1f s' % (model['total'] / fpsf), '%d×%d' % (model['w'], model['h']), '%g fps' % model['fps']]
    if grid:
        meta_bits.append('%g BPM' % grid[0])
    meta_bits.append(L['shots'] % len(shots))
    if b.get('round'):
        meta_bits.append('%s %s' % (L['round'], b['round']))
    meta = L['sep'].join(e(x) for x in meta_bits)

    def card(it):
        sh, sc = it['shot'], it['scene']
        s_sec, e_sec = it['s'] / fpsf, it['e'] / fpsf
        if it['kind'] == 'clip':
            fr = '<img src="%s" alt="%s">' % (e(img_src(it['abs'], out_dir, inline)), e(sh.get('id') or ''))
        else:
            fr = '<span class="none">%s</span>' % e(L['noframe'])
        fcls = 'frame' if it['kind'] == 'clip' else 'frame empty'
        st = sh.get('status') or 'draft'
        pills = '<span class="pill %s">%s</span>' % (e(st), e(L.get(st, st)))
        pills += '<span class="pill v">v%s</span>' % e(str(sh.get('v') or 1))
        c = notes.get(sh.get('id'))
        if c:
            txt = (L['note'] if c[0] == 1 else L['notes'] % c[0]) + ((L['sep'] + L['open'] % c[1]) if c[1] else '')
            pills += '<span class="pill notes">%s</span>' % e(txt)
        scene = ''
        if sc:
            scene = e(' '.join(x for x in (sc.get('id') or '', sc.get('title') or '') if x))
        times = '<b>%.2f–%.2f s</b> (%.2f s)<br>%s–%s' % (
            s_sec, e_sec, e_sec - s_sec, frames_to_tc(it['s'], rate), frames_to_tc(it['e'], rate))
        if grid:
            # the bars the shot covers, both ends included, as the board labels them ("bar 3–4")
            b0, b1 = M.Grid({'bpm': grid[0], 'offset': grid[1], 'beatsPerBar': grid[2]}).bars(s_sec, e_sec)
            times += '%s%s %s' % (L['sep'], L['bar'], b0 if b0 == b1 else '%d–%d' % (b0, b1))
        rows = []

        def row(key, val, cls=''):
            if val:
                rows.append('<dt>%s</dt><dd%s>%s</dd>' % (e(L[key]), ' class="%s"' % cls if cls else '', val))
        row('picture', e(sh.get('picture') or ''), 'pic')
        txt = sh.get('text')
        if isinstance(txt, str):
            txt = [txt]
        row('text', ' / '.join(e(str(x)) for x in (txt or []) if str(x).strip()), 'txt')
        lines = []
        for v in vo:
            try:
                if float(v['from']) < e_sec and float(v['to']) > s_sec and v.get('text'):
                    lines.append(e(v['text']))
            except (KeyError, TypeError, ValueError):
                pass
        row('vo', ' '.join(lines))
        row('motion', e(sh.get('motion') or ''))
        row('hit', e(sh.get('hit') or ''))
        row('transition', e(sh.get('transition') or ''))
        return ('<article class="card"><div class="%s">%s</div><div class="body">'
                '<div class="head"><span class="id">%s</span><span class="scene">%s</span>%s</div>'
                '<div class="times mono">%s</div><dl>%s</dl></div></article>'
                % (fcls, fr, e(sh.get('id') or ''), scene, pills, times, ''.join(rows)))

    parts = []
    for i, pg in enumerate(pages, 1):
        parts.append('<section class="page"><header><div class="t"><h1>%s</h1><div class="brief">%s</div></div>'
                     '<div class="meta">%s<br><b>%s</b>%s%s</div></header><div class="grid">%s</div></section>'
                     % (e(model['title']), e(brief.get('purpose') or ''), meta, e(L['sheet']), L['sep'],
                        e(L['page'] % (i, len(pages))), ''.join(card(it) for it in pg)))
    ar = '%d / %d' % (model['w'], model['h'])
    vars_ = (':root { --pw: %.1fmm; --ph: %.1fmm; --sw: %.1fmm; --sh: %.1fmm; --pad: %.1fmm %.1fmm; '
             '--cols: %d; --rows: %d; --ar: %s; --fw: %.1fmm; }\n@page { size: %s; margin: %.1fmm %.1fmm; }\n'
             % (pw - 2 * mx, ph - 2 * my - 0.6, pw, ph - 0.6, my, mx, cols, rows, ar, frame_w, pname, my, mx))
    doc = ('<!doctype html>\n<html lang="%s">\n<head>\n<meta charset="utf-8">\n'
           '<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>%s</title>\n'
           '<style>\n%s%s</style>\n</head>\n<body%s>\n%s\n<script>%s</script>\n</body>\n</html>\n'
           % ('zh-CN' if lang == 'zh' else 'en', e('%s – %s' % (model['title'], L['sheet'])), vars_, CSS,
              ' class="portrait"' if portrait else '', '\n'.join(parts), EQUALIZE))
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(doc)
    return '%d shots on %d page%s (%s, %d per page)' % (len(shots), len(pages), '' if len(pages) == 1 else 's',
                                                       pname, per)


# ---------------------------------------------------------------- PDF

def browser_candidates():
    names = ['msedge', 'microsoft-edge', 'microsoft-edge-stable', 'google-chrome', 'google-chrome-stable', 'chrome',
             'chromium', 'chromium-browser']
    out = [shutil.which(n) for n in names]
    pf = [os.environ.get(k) for k in ('PROGRAMFILES(X86)', 'PROGRAMFILES', 'LOCALAPPDATA')]
    for base in [p for p in pf if p]:
        out.append(os.path.join(base, 'Microsoft', 'Edge', 'Application', 'msedge.exe'))
        out.append(os.path.join(base, 'Google', 'Chrome', 'Application', 'chrome.exe'))
    out += ['/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
            '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
            '/Applications/Chromium.app/Contents/MacOS/Chromium']
    return [p for p in out if p and os.path.isfile(p)]


def media_browser():
    """What _media.find_browser() offers, as (kind, exe): kind 'playwright' or 'cli', exe a path or None.

    find_browser() returns {'kind': 'playwright'|'cli', 'exe': path|None, 'desc': ...} or None; a bare path,
    a tuple or a dict of another shape is read defensively (the first existing file is taken as the exe)."""
    fb = getattr(M, 'find_browser', None)
    if not callable(fb):
        return None, None
    old = sys.stderr
    sys.stderr = io.StringIO()
    try:
        r = fb()
    except (SystemExit, Exception):
        r = None
    finally:
        sys.stderr = old
    kind = r.get('kind') if isinstance(r, dict) else None
    vals = ([r.get('exe')] + list(r.values())) if isinstance(r, dict) else (
        list(r) if isinstance(r, (list, tuple)) else [r])
    exe = next((v for v in vals if isinstance(v, str) and os.path.isfile(v)), None)
    return kind, exe


def pdf_with_exe(exe, html_path, pdf_path):
    tmp = tempfile.mkdtemp(prefix='fs-pdf-')
    try:
        if os.path.exists(pdf_path):
            os.remove(pdf_path)
        cmd = [exe, '--headless', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
               '--user-data-dir=' + tmp, '--no-pdf-header-footer', '--print-to-pdf-no-header',
               '--allow-file-access-from-files', '--print-to-pdf=' + os.path.abspath(pdf_path), file_url(html_path)]
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
        return os.path.isfile(pdf_path) and os.path.getsize(pdf_path) > 0
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def pdf_with_playwright(html_path, pdf_path, exe=None):
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return None
    tries = [({'executable_path': exe}, '%s via Playwright' % os.path.basename(exe))] if exe else []
    tries += [({'channel': 'msedge'}, 'Edge via Playwright'), ({}, 'Chromium via Playwright')]
    try:
        with sync_playwright() as p:
            for kw, label in tries:
                try:
                    br = p.chromium.launch(**kw)
                except Exception:
                    continue
                try:
                    pg = br.new_page()
                    pg.goto(file_url(html_path), wait_until='load')
                    pg.wait_for_function('Array.from(document.images).every(i => i.complete)', timeout=30000)
                    pg.pdf(path=pdf_path, print_background=True, prefer_css_page_size=True)
                    return label
                finally:
                    br.close()
    except Exception:
        return None
    return None


def write_pdf(html_path, pdf_path, browser=None):
    """Print the sheet; returns a label for the engine used, or None.
    Order: --browser; _media.find_browser() (Playwright or the CLI exe it names); Playwright here (Edge channel,
    then its Chromium); Edge/Chrome on PATH or in the usual install folders, printed with --print-to-pdf."""
    if browser and os.path.isfile(browser) and pdf_with_exe(browser, html_path, pdf_path):
        return os.path.basename(browser)
    kind, exe = media_browser()
    if kind == 'playwright':
        label = pdf_with_playwright(html_path, pdf_path, exe)
        if label:
            return label
    if exe and pdf_with_exe(exe, html_path, pdf_path):
        return os.path.basename(exe)
    label = pdf_with_playwright(html_path, pdf_path)
    if label:
        return label
    for exe in browser_candidates():
        if pdf_with_exe(exe, html_path, pdf_path):
            return os.path.basename(exe)
    return None


# ---------------------------------------------------------------- main

def shown(p):
    try:
        r = os.path.relpath(p)
        return p if r.startswith('..' + os.sep + '..') else r
    except ValueError:
        return p


def rasterize_svg_frames(model, outs):
    """Editors take no SVG stills: render each SVG frame to a PNG at the film's size, in frames/ next to the
    first editor file, and point the clips at it. Without a browser the SVG stays and the warning stands."""
    eds = [outs[k] for k in ('otio', 'fcpxml', 'edl') if outs.get(k)]
    svgs = [it for it in model['items'] if it['kind'] == 'clip' and it.get('abs') and os.path.isfile(it['abs'])
            and os.path.splitext(it['abs'])[1].lower() == '.svg']
    if not eds or not svgs:
        return
    folder = os.path.join(os.path.dirname(os.path.abspath(eds[0])), 'frames')
    done = []
    try:
        with M.Browser() as br:
            if not br.ok:
                return
            os.makedirs(folder, exist_ok=True)
            for it in svgs:
                sid = re.sub(r'[^A-Za-z0-9._-]', '_', str(it['shot'].get('id') or 'shot'))
                out = os.path.join(folder, sid + '.png')
                br.shot(it['abs'], out, model['w'], model['h'], bg='#ffffff')
                it['abs'] = out
                done.append(it['shot'].get('id'))
    except Exception as ex:  # keep the SVGs and their warnings
        model['warnings'].append('could not render SVG frames to PNG: %s' % ex)
    if done:
        model['warnings'] = [w for w in model['warnings'] if not (' is SVG; ' in w and any(
            w.startswith('shot %s:' % d) for d in done))]
        print('rendered %d SVG frame(s) to PNG for the editors in %s' % (len(done), shown(folder)))


def main():
    M.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('board', help='board.json')
    ap.add_argument('--all', action='store_true', help='write every format into --out with default names')
    ap.add_argument('--out', help='folder for --all (default: <board folder>/export)')
    ap.add_argument('--name', help='base file name for --all (default: the board folder name)')
    for k, h in (('otio', 'OpenTimelineIO .otio'), ('fcpxml', 'FCPXML 1.9 .fcpxml'), ('edl', 'CMX3600 .edl'),
                 ('srt', 'subtitles .srt'), ('vtt', 'captions .vtt (web players, social uploads)'), ('sheet', 'storyboard sheet .html'), ('pdf', 'storyboard sheet .pdf')):
        ap.add_argument('--' + k, metavar='FILE', help=h)
    ap.add_argument('--srt-source', choices=('auto', 'text', 'vo', 'both'), default='auto')
    ap.add_argument('--caption-chars', type=int, help='most characters in one subtitle (default 84, 32 for CJK)')
    ap.add_argument('--relative', action='store_true', help='OTIO media paths relative to the .otio file')
    ap.add_argument('--otio-v1', action='store_true', help='Clip.1/Marker.1 for OpenTimelineIO < 0.15')
    ap.add_argument('--drop-frame', action='store_true', help='drop-frame timecode at 29.97/59.94 fps')
    ap.add_argument('--inline', action='store_true', help='embed frames in the sheet HTML')
    ap.add_argument('--paper', choices=('a4', 'letter'), default='a4')
    ap.add_argument('--per-page', type=int, choices=(6, 8), default=6, help='shot cards per sheet page')
    ap.add_argument('--browser', help='Edge/Chrome executable for the PDF')
    M.add_ffmpeg_arg(ap)
    a = ap.parse_args()

    try:
        b, fps, w, h = load_board(a.board)
        model = build_model(a.board, b, fps, w, h)
    except BoardError as ex:
        sys.stderr.write('export: %s\n' % ex)
        sys.exit(2)
    model['board_path'] = os.path.abspath(a.board)
    probe_audio(model, a.ffmpeg)

    outs = dict((k, getattr(a, k)) for k in ('otio', 'fcpxml', 'edl', 'srt', 'vtt', 'sheet', 'pdf'))
    explicit_pdf = bool(a.pdf)
    if a.all or not any(outs.values()):
        d = a.out or os.path.join(model['bdir'], 'export')
        name = a.name or os.path.basename(model['bdir']) or 'film'
        defaults = {'otio': name + '.otio', 'fcpxml': name + '.fcpxml', 'edl': name + '.edl', 'srt': name + '.srt', 'vtt': name + '.vtt',
                    'sheet': name + '_sheet.html', 'pdf': name + '_sheet.pdf'}
        for k, v in defaults.items():
            outs[k] = outs[k] or os.path.join(d, v)
    if outs['pdf'] and not outs['sheet']:
        outs['sheet'] = os.path.splitext(outs['pdf'])[0] + '.html'
    for p in outs.values():
        if p:
            os.makedirs(os.path.dirname(os.path.abspath(p)) or '.', exist_ok=True)

    rasterize_svg_frames(model, outs)
    drop = is_drop(model, a.drop_frame)
    if a.drop_frame and not drop:
        model['warnings'].append('--drop-frame ignored: %g fps has no drop-frame timecode' % fps)
    nclip = sum(1 for it in model['items'] if it['kind'] == 'clip')
    print('%s: %d shots -> %d clips, %d gaps; %d frames at %g fps (%.3f s)%s'
          % (model['title'], sum(1 for it in model['items'] if it['shot']), nclip, len(model['items']) - nclip,
             model['total'], fps, model['total'] / model['fpsf'],
             '; audio %s' % model['audio']['rel'] if model['audio'] else '; no audio'))
    rc = 0
    jobs = (('otio', lambda p: write_otio(model, p, a.relative, a.otio_v1)),
            ('fcpxml', lambda p: write_fcpxml(model, p, drop)),
            ('edl', lambda p: write_edl(model, p, drop)),
            ('srt', lambda p: write_srt(model, p, a.srt_source, a.caption_chars)),
            ('vtt', lambda p: write_vtt(model, p, a.srt_source, a.caption_chars)),
            ('sheet', lambda p: write_sheet(model, p, a.inline, a.paper, a.per_page)))
    for k, fn in jobs:
        if outs[k]:
            print('wrote %-34s %s' % (shown(outs[k]), fn(outs[k])))
    if outs['pdf']:
        eng = write_pdf(outs['sheet'], outs['pdf'], a.browser)
        sys.stdout.flush()
        if eng:
            print('wrote %-34s printed with %s' % (shown(outs['pdf']), eng))
        else:
            sys.stderr.write('warning: no headless Edge/Chrome found (tried _media.find_browser, Playwright, PATH and '
                             'the usual install folders); the PDF was not written. Open %s in a browser and print '
                             'it to PDF (landscape, background graphics on), or pass --browser PATH.\n'
                             % shown(outs['sheet']))
            if explicit_pdf:
                rc = 1
    sys.stdout.flush()
    for wmsg in model['warnings']:
        sys.stderr.write('warning: %s\n' % wmsg)
    sys.exit(rc)


if __name__ == '__main__':
    main()
