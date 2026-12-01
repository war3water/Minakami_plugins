"""Draft voiceover: speak a script with the machine's own offline voices, measure every line, lay the lines out
in time, and write vo.wav plus vo.json ({"vo": [{from, to, text}]}, ready for board.json timing.vo).

It is a DRAFT voice for timing and review, not the film's voice: replace it with a recording or a licensed
voice before the film ships (references/voiceover.md).

Engines (the first one found, or --engine):
  sapi     Windows: System.Speech through PowerShell (the installed SAPI voices, e.g. Zira, David, Huihui)
  say      macOS: the system voices
  espeak   espeak-ng or espeak, on any system where it is installed
  piper    piper (neural, offline); --voice is the path of a .onnx voice model

Script format: one voiceover line per text line; empty lines and lines starting with # are skipped.
  [pause 1.5]          adds 1.5 s of silence before the next line
  @12.5 Some words.    the line starts at film time 12.5 s at the earliest (to sit it on a shot)

The real voice: --recording <file> times the same script from a recording instead of speaking it (the
speech parts are split into lines where the pauses and the line lengths fit best), and writes vo.wav (the
recording placed at --start) and vo.json with "draft": false.

Usage:
  python voice.py <script.txt | -> --out <folder> [--lang en|zh-CN] [--voice NAME] [--rate 1.0] [--gap 0.35]
                  [--start S] [--engine sapi|say|espeak|piper] [--words] [--list-voices] [--ffmpeg PATH]
  python voice.py <script.txt> --out <folder> --recording take3.wav [--start S]
Examples:
  python voice.py vo_script.txt --out .film-studio/dfs/vo --start 2.0
  python voice.py vo_zh.txt --out vo_zh --lang zh-CN --rate 1.1
  python voice.py --list-voices
  python voice.py vo_script.txt --out vo_final --recording assets/vo_take3.wav --start 2.0

  --rate    speaking speed as a factor (1.0 normal, 1.2 = 20% faster), mapped to each engine's own scale
  --gap     seconds of silence between lines (default 0.35)
  --start   film time of the first line (default 0)
  --words   word times from faster-whisper or whisper when one is installed (added to each line as "words")
Exit code 0, or 2 when no engine or voice is available or a line fails.
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _media as M  # noqa: E402

SR = 24000

PS_SPEAK = r'''
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$job = Get-Content -Raw -Encoding UTF8 -LiteralPath $jobPath | ConvertFrom-Json
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
if ($job.voice) { $s.SelectVoice($job.voice) }
$s.Rate = [int]$job.rate
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo ([int]$job.sr), ([System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen), ([System.Speech.AudioFormat.AudioChannel]::Mono)
foreach ($l in $job.lines) {
  $s.SetOutputToWaveFile($l.out, $fmt)
  $s.Speak([string]$l.text)
  $s.SetOutputToNull()
}
$s.Dispose()
Write-Output ('voice=' + $job.voice)
'''

PS_LIST = r'''
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.GetInstalledVoices() | Where-Object { $_.Enabled } | ForEach-Object { $v = $_.VoiceInfo; '{0}|{1}|{2}' -f $v.Name, $v.Culture, $v.Gender }
'''


# ---------------------------------------------------------------- engines

def powershell():
    for n in ('powershell', 'pwsh'):
        p = shutil.which(n)
        if p:
            return p
    return None


def run_ps(script, **vars):
    """Run a PowerShell script (passed with -EncodedCommand: no temp file, no execution-policy prompt).
    Keyword arguments become string variables defined before the script."""
    import base64
    head = ''.join("$%s = '%s'\n" % (k, str(v).replace("'", "''")) for k, v in vars.items())
    enc = base64.b64encode((head + script).encode('utf-16-le')).decode('ascii')
    r = subprocess.run([powershell(), '-NoProfile', '-NonInteractive', '-EncodedCommand', enc],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return r.returncode, r.stdout.decode('utf-8', 'replace'), r.stderr.decode('utf-8', 'replace')


def espeak_exe():
    return shutil.which('espeak-ng') or shutil.which('espeak')


def available_engines():
    out = []
    if os.name == 'nt' and powershell():
        out.append('sapi')
    if sys.platform == 'darwin' and shutil.which('say'):
        out.append('say')
    if espeak_exe():
        out.append('espeak')
    if shutil.which('piper'):
        out.append('piper')
    return out


def list_voices(engine):
    """[(name, lang, note)]"""
    if engine == 'sapi':
        code, out, err = run_ps(PS_LIST)
        return [tuple((l.split('|') + ['', ''])[:3]) for l in out.splitlines() if '|' in l]
    if engine == 'say':
        r = subprocess.run(['say', '-v', '?'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        res = []
        for l in r.stdout.decode('utf-8', 'replace').splitlines():
            m = re.match(r'^(.+?)\s+([a-z]{2}[_-][A-Z]{2})\s', l)
            if m:
                res.append((m.group(1).strip(), m.group(2).replace('_', '-'), ''))
        return res
    if engine == 'espeak':
        r = subprocess.run([espeak_exe(), '--voices'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        res = []
        for l in r.stdout.decode('utf-8', 'replace').splitlines()[1:]:
            p = l.split()
            if len(p) >= 4:
                res.append((p[1], p[1], p[3]))
        return res
    if engine == 'piper':
        return [('<path to a .onnx voice model>', '', 'pass it with --voice')]
    return []


def lang_matches(lang, culture):
    lang, culture = (lang or '').lower(), (culture or '').lower()
    return culture == lang or culture.split('-')[0] == lang.split('-')[0]


def pick_voice(engine, voices, lang, want):
    if want:
        for v in voices:
            if v[0].lower() == want.lower():
                return v[0]
        for v in voices:
            if want.lower() in v[0].lower():
                return v[0]
        return None if engine != 'piper' else want
    for v in voices:
        if lang_matches(lang, v[1]):
            return v[0]
    return None


def synth(engine, voice, lang, rate, lines, folder):
    """Write one WAV per line into folder; returns the paths."""
    outs = [os.path.join(folder, 'line_%03d.wav' % (i + 1)) for i in range(len(lines))]
    if engine == 'sapi':
        r = int(round(max(-10, min(10, 10 * math.log(rate) / math.log(3)))))   # SAPI: +10 is about 3x faster
        job = os.path.join(folder, 'job.json')
        M.write_json(job, {'voice': voice, 'rate': r, 'sr': SR, 'lines': [{'text': t, 'out': o} for t, o in zip(lines, outs)]})
        code, out, err = run_ps(PS_SPEAK, jobPath=job)
        if code != 0:
            raise RuntimeError('SAPI failed: ' + err.strip()[-500:])
    else:
        for text, o in zip(lines, outs):
            if engine == 'say':
                cmd = ['say', '-r', str(int(175 * rate)), '-o', o, '--file-format=WAVE', '--data-format=LEI16@%d' % SR]
                cmd += (['-v', voice] if voice else []) + [text]
                r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            elif engine == 'espeak':
                cmd = [espeak_exe(), '-s', str(int(175 * rate)), '-w', o] + (['-v', voice or lang] if (voice or lang) else []) + [text]
                r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            else:
                cmd = ['piper', '--model', voice, '--output_file', o, '--length_scale', '%.3f' % (1.0 / rate)]
                r = subprocess.run(cmd, input=text.encode('utf-8'), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if r.returncode != 0 or not os.path.isfile(o):
                raise RuntimeError('%s failed on %r: %s' % (engine, text[:40], r.stderr.decode('utf-8', 'replace').strip()[-300:]))
    return outs


# ---------------------------------------------------------------- script and timing

def parse_script(text):
    """[(kind, value, pin)]: ('line', text, pin seconds or None) or ('pause', seconds, None)."""
    items = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith('#'):
            continue
        m = re.match(r'^\[\s*pause\s+([\d.]+)\s*s?\s*\]$', s, re.I)
        if m:
            items.append(('pause', float(m.group(1)), None))
            continue
        pin = None
        m = re.match(r'^@\s*([\d.]+)\s+(.*)$', s)
        if m:
            pin, s = float(m.group(1)), m.group(2).strip()
        items.append(('line', s, pin))
    return items


def trim(x, sr, db=-45.0, pad=0.02):
    """The speech inside a line's audio: leading and trailing silence removed (a short pad kept)."""
    np = M.np
    if not len(x):
        return x
    hop = max(1, int(sr * 0.01))
    n = len(x) // hop
    if n == 0:
        return x
    rms = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
    loud = np.where(20 * np.log10(rms) > db)[0]
    if not len(loud):
        return x[:0]
    a = max(0, loud[0] * hop - int(pad * sr))
    b = min(len(x), (loud[-1] + 1) * hop + int(pad * sr))
    return x[a:b]


def write_wav(path, x, sr):
    np = M.np
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    w = wave.open(path, 'wb')
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(sr)
    w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())
    w.close()


def word_times(path, lang):
    """Word times from faster-whisper or whisper when importable, else None."""
    code = 'zh' if (lang or '').lower().startswith('zh') else (lang or 'en').split('-')[0]
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel('base', device='cpu', compute_type='int8')
        segs, _ = model.transcribe(path, language=code, word_timestamps=True)
        return [{'t': round(w.start, 3), 'to': round(w.end, 3), 'w': w.word.strip()} for s in segs for w in (s.words or [])]
    except ImportError:
        pass
    try:
        import whisper
        model = whisper.load_model('base')
        r = model.transcribe(path, language=code, word_timestamps=True)
        return [{'t': round(w['start'], 3), 'to': round(w['end'], 3), 'w': w['word'].strip()}
                for s in r.get('segments', []) for w in s.get('words', [])]
    except ImportError:
        return None


def from_recording(a, items, ff):
    """Time the script from a real recording: speech regions split by silence, one region per script line."""
    np = M.np
    lines = [v for k, v, _ in items if k == 'line']
    x = M.decode_audio(a.recording, ff, SR)
    hop = int(SR * 0.01)
    n = len(x) // hop
    db = 20 * np.log10(np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12))
    thr = min(-25.0, max(-50.0, float(np.percentile(db, 10)) + 15.0))   # above the room tone
    loud = db > thr
    regs, i = [], 0
    while i < n:
        if loud[i]:
            j = i
            while j < n and loud[j]:
                j += 1
            regs.append([i, j])
            i = j
        else:
            i += 1
    merged = []
    for r in regs:          # gaps under 0.15 s are inside a word
        if merged and r[0] - merged[-1][1] < 15:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    merged = [r for r in merged if r[1] - r[0] >= 8]       # drop clicks and short breaths
    if len(merged) < len(lines):
        sys.stderr.write('the recording has %d speech parts but the script %d lines. Parts: %s\n'
                         'Put lines that are read without a pause on one script line.\n'
                         %(len(merged), len(lines), ', '.join('%.2f-%.2f' % (r[0] * 0.01, r[1] * 0.01) for r in merged)))
        sys.exit(2)
    # Which pauses end a line? A pause inside a line (a comma) can be longer than one between lines, so choose
    # the split that best fits both: line lengths in proportion to their words (or characters), and long pauses
    # at the line ends (dynamic programming over the speech parts).
    cjk = re.compile(u'[㐀-鿿]')
    wts = [max(1.0, len(cjk.findall(t)) / 2.0 + len(cjk.sub(' ', t).split())) for t in lines]
    span = (merged[-1][1] - merged[0][0]) * 0.01
    exp = [span * w / sum(wts) for w in wts]
    gaps = [(merged[q + 1][0] - merged[q][1]) * 0.01 for q in range(len(merged) - 1)]
    gmed = max(0.05, float(np.median(gaps))) if gaps else 1.0
    R, N, INF = len(merged), len(lines), float('inf')
    best = [[INF] * (R + 1) for _ in range(N + 1)]      # best[i][j]: lines 0..i-1 use parts 0..j-1
    back = [[0] * (R + 1) for _ in range(N + 1)]
    best[0][0] = 0.0
    for i in range(1, N + 1):
        for j in range(i, R - (N - i) + 1):
            for k in range(i - 1, j):                   # line i-1 is parts k..j-1
                if best[i - 1][k] == INF:
                    continue
                dur = (merged[j - 1][1] - merged[k][0]) * 0.01
                c = best[i - 1][k] + math.log(max(dur, 0.05) / exp[i - 1]) ** 2
                if j < R:
                    c -= 0.7 * math.log(max(gaps[j - 1], 0.01) / gmed)
                if c < best[i][j]:
                    best[i][j], back[i][j] = c, k
    spans, j = [], R
    for i in range(N, 0, -1):
        k = back[i][j]
        spans.append([merged[k][0], merged[j - 1][1]])
        j = k
    merged = spans[::-1]
    short = min([(merged[q + 1][0] - merged[q][1]) * 0.01 for q in range(len(merged) - 1)] or [0.0])
    vo = [{'from': round(a.start + r[0] * 0.01, 3), 'to': round(a.start + r[1] * 0.01, 3), 'text': t}
          for r, t in zip(merged, lines)]
    return vo, x, thr, short


def main():
    M.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('script', nargs='?', help='script file, one line per voiceover line ("-" reads stdin)')
    ap.add_argument('--out', help='folder for vo.wav, vo.json and the line files')
    ap.add_argument('--lang', help='en, zh-CN, ... (default: zh-CN when the script has Chinese, else en)')
    ap.add_argument('--voice', help='voice name (or part of it); piper: the .onnx model path')
    ap.add_argument('--rate', type=float, default=1.0, help='speed factor: 1.0 normal, 1.2 = 20%% faster')
    ap.add_argument('--gap', type=float, default=0.35, help='seconds between lines (default 0.35)')
    ap.add_argument('--start', type=float, default=0.0, help='film time of the first line (default 0)')
    ap.add_argument('--engine', choices=['sapi', 'say', 'espeak', 'piper'])
    ap.add_argument('--words', action='store_true', help='word times with faster-whisper or whisper, when installed')
    ap.add_argument('--list-voices', action='store_true', help='list the voices of every engine found, then exit')
    ap.add_argument('--recording', help='a real recording of the script: time its lines (split by silence) instead of speaking')
    M.add_ffmpeg_arg(ap)
    a = ap.parse_args()

    engines = [a.engine] if a.engine else available_engines()
    if a.list_voices:
        if not engines:
            print('no speech engine found (Windows SAPI, macOS say, espeak-ng, piper)')
            sys.exit(2)
        for e in engines:
            vs = list_voices(e)
            print('%s: %d voice%s' % (e, len(vs), '' if len(vs) == 1 else 's'))
            for v in vs:
                print('  %-34s %-8s %s' % v)
        return
    if not a.script or not a.out:
        ap.error('give a script and --out (or --list-voices)')
    if a.recording:
        M.need_numpy()
        items = parse_script(sys.stdin.read() if a.script == '-' else open(a.script, 'r', encoding='utf-8-sig').read())
        ff = M.find_ffmpeg(a.ffmpeg, near=[a.recording])
        vo, x, thr, short = from_recording(a, items, ff)
        out = os.path.abspath(a.out)
        lead = M.np.zeros(int(round(a.start * SR)), M.np.float32)
        write_wav(os.path.join(out, 'vo.wav'), M.np.concatenate([lead, x]), SR)
        M.write_json(os.path.join(out, 'vo.json'), {'vo': vo, 'draft': False, 'engine': 'recording',
                                                    'recording': a.recording.replace(os.sep, '/'), 'audio': 'vo.wav'})
        print('recording %s: %d lines timed (shortest pause between lines %.2f s; silence below %.0f dBFS)'
              % (os.path.basename(a.recording), len(vo), short, thr))
        for i, l in enumerate(vo):
            print('  %2d  %7.2f - %7.2f s  %s' % (i + 1, l['from'], l['to'], l['text'][:70]))
        if any(p is not None for k, v, p in items):
            print('note: @time pins are ignored for a recording; the recording sets the times')
        print('wrote %s (the recording placed at film time %.2f s) and vo.json' % (os.path.join(a.out, 'vo.wav'), a.start))
        return
    if not engines:
        sys.stderr.write('no offline speech engine found. Windows has SAPI through PowerShell; on macOS `say`; on '
                         'Linux install espeak-ng, or piper with a voice model. Without one, time the lines by '
                         'hand: about 2.5 words a second in English, 4-5 characters a second in Chinese.\n')
        sys.exit(2)
    M.need_numpy()
    np = M.np
    if a.rate <= 0:
        ap.error('--rate must be > 0')
    text = sys.stdin.read() if a.script == '-' else open(a.script, 'r', encoding='utf-8-sig').read()
    items = parse_script(text)
    lines = [v for k, v, _ in items if k == 'line']
    if not lines:
        ap.error('the script has no lines')
    lang = a.lang or ('zh-CN' if re.search(u'[㐀-鿿]', text) else 'en')

    engine = voice = None
    for e in engines:
        vs = list_voices(e)
        v = pick_voice(e, vs, lang, a.voice)
        if v or e in ('espeak',) and not a.voice:
            engine, voice = e, v
            break
    if not engine:
        sys.stderr.write('no %s voice for %s found in %s. Installed: %s\n'
                         % ('matching "%s"' % a.voice if a.voice else 'installed', lang, ', '.join(engines),
                            '; '.join('%s (%s)' % (v[0], v[1]) for e in engines for v in list_voices(e)) or 'none'))
        sys.exit(2)

    out = os.path.abspath(a.out)
    lines_dir = os.path.join(out, 'lines')
    os.makedirs(lines_dir, exist_ok=True)
    t0 = time.time()
    try:
        wavs = synth(engine, voice, lang, a.rate, lines, lines_dir)
    except RuntimeError as e:
        sys.stderr.write(str(e) + '\n')
        sys.exit(2)
    try:
        os.remove(os.path.join(lines_dir, 'job.json'))
    except OSError:
        pass
    ff = M.find_ffmpeg(a.ffmpeg, near=[out])

    # measure each line (silence trimmed) and lay them out from --start
    clips = [trim(M.decode_audio(w, ff, SR), SR) for w in wavs]
    vo, placed, t, k = [], [], a.start, 0
    pause = 0.0
    for kind, val, pin in items:
        if kind == 'pause':
            pause += val
            continue
        x = clips[k]
        start = t + pause
        if pin is not None:
            if pin < start - 1e-6:
                sys.stderr.write('warning: line %d is pinned at %.2f s but the lines before it end at %.2f s; it starts late\n'
                                 % (k + 1, pin, start))
            start = max(start, pin)
        end = start + len(x) / float(SR)
        vo.append({'from': round(start, 3), 'to': round(end, 3), 'text': val})
        placed.append((start, x))
        t, pause, k = end + a.gap, 0.0, k + 1
    total = vo[-1]['to'] + 0.5
    mix = np.zeros(int(math.ceil(total * SR)), np.float32)
    for start, x in placed:
        i = int(round(start * SR))
        mix[i:i + len(x)] += x[:max(0, len(mix) - i)]
    peak = float(np.abs(mix).max()) or 1.0
    if peak > 0.98:
        mix *= 0.98 / peak
    vo_wav = os.path.join(out, 'vo.wav')
    write_wav(vo_wav, mix, SR)

    words_note = ''
    if a.words:
        wt = word_times(vo_wav, lang)
        if wt is None:
            words_note = 'no word times: neither faster-whisper nor whisper is installed'
        else:
            for line in vo:
                line['words'] = [w for w in wt if line['from'] - 0.05 <= w['t'] < line['to'] + 0.05]
            words_note = '%d words timed' % len(wt)
    doc = {'vo': vo, 'draft': True, 'engine': engine, 'voice': voice, 'lang': lang, 'rate': a.rate, 'gap': a.gap,
           'audio': 'vo.wav', 'note': 'Draft voice for timing and review; replace it before the film ships.'}
    M.write_json(os.path.join(out, 'vo.json'), doc)

    el = time.time() - t0
    print('DRAFT voice: %s / %s (%s), rate %g, %d lines, %.1f s synthesised in %.1f s'
          % (engine, voice or '(default)', lang, a.rate, len(vo), total, el))
    for i, l in enumerate(vo):
        n = len(l['text']) if lang.lower().startswith('zh') else len(l['text'].split())
        unit = 'chars' if lang.lower().startswith('zh') else 'words'
        print('  %2d  %7.2f - %7.2f s  (%.2f s, %.1f %s/s)  %s' % (i + 1, l['from'], l['to'], l['to'] - l['from'],
                                                              n / max(0.01, l['to'] - l['from']), unit, l['text'][:70]))
    if words_note:
        print(words_note)
    print('wrote %s and %s: paste "vo" into board.json timing.vo; the board can play vo.wav as the timing audio'
          % (os.path.join(a.out, 'vo.wav'), os.path.join(a.out, 'vo.json')))
    print('This is a draft voice: replace it with a recording or a licensed voice before the film ships.')


if __name__ == '__main__':
    main()
