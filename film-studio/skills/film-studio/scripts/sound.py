"""Draft sound design for a film: a synthesized SFX library, a cue list proposed from the storyboard, a mix with
the music ducked under the voice and brought to a loudness target, a loudness meter, a procedural draft music
bed with its board timing, and a mux of the mix under a rendered video.

Everything this script makes is a DRAFT for timing and review (references/sound.md): the SFX and the bed are
synthesized here and stand in for licensed or recorded sound in the final film.

Subcommands
  sfx       synthesize an SFX library (48 kHz WAV) and index.json with each file's kind, length and peak (seconds
            from the file start to the moment that sits on the cue: a whoosh's loudest point, a hit's
            transient, a riser's end)
  cues      propose sound.json from board.json: impacts on the music's big hits, a riser into each section
            with more energy, pops on the shots' visual hits, whooshes on named transitions, a few soft ticks
            on type-ons; spaced out so the film does not get a sound on every cut; every cue says why
  mix       render sound.json: music + voice + cues with each cue's peak on its time (sample-accurate),
            the music ducked under the voice, normalized to the target loudness under a true-peak ceiling
  loudness  integrated loudness (ITU-R BS.1770-4), loudness range (EBU Tech 3342), sample and true peak
  bed       a procedural draft music bed on an exact grid with sections of rising energy, plus
            <name>.timing.json in the board's timing shape (as analyze_audio.py writes it)
  mux       put a mix under a rendered video: video stream copied, AAC audio, from film time --start

Usage:
  python sound.py sfx --out DIR [--kinds whoosh,hit,...] [--seed 1] [--variants 3] [--bpm 120]
                      [--riser-bars 1,2,4] [--peak -3] [--bits 24]
  python sound.py cues <board.json> --out sound.json [--sfx DIR] [--density sparse|normal|busy]
                       [--music PATH] [--vo PATH] [--target -14]
  python sound.py mix <sound.json> --out mix.wav [--target -14] [--tp -1] [--duration S] [--stems]
  python sound.py loudness <file> [--json report.json] [--target LUFS] [--tp DBTP]
  python sound.py bed --bpm 120 --bars 16 [--key A] [--minor|--major] [--mood pulse|drive|ambient]
                      [--sections "intro:4,build:4,drop:8"] [--seed 1] [--target -14] --out bed.wav
  python sound.py mux <video> <audio> --out OUT.mp4 [--start S]
Examples:
  python sound.py sfx --out .film-studio/relay/sound/sfx --bpm 123.965
  python sound.py cues .film-studio/relay/board.json --out .film-studio/relay/sound/sound.json
  python sound.py mix .film-studio/relay/sound/sound.json --out .film-studio/relay/sound/mix.wav --stems
  python sound.py mux .film-studio/relay/cuts/motion_v1.mp4 .film-studio/relay/sound/mix.wav --out cuts/motion_v1_sound.mp4
  python sound.py mux demos/r1/A.mp4 sound/mix.wav --out demos/r1/A_sound.mp4 --start 10.8
  python sound.py bed --bpm 120 --bars 16 --key A --minor --sections "intro:4,build:4,drop:8" --out bed/bed.wav
  python sound.py loudness sound/mix.wav --target -14 --tp -1

sound.json (paths relative to sound.json; written by `cues`, edited by hand or by you freely):
  {"board": "../board.json",            # bar.beat times resolve on its timing (or give "timing": {...})
   "music": "../assets/track.wav",      # optional; starts at film time "musicStart" (default 0)
   "vo": "../vo/vo.wav",                # optional; at film time (voice.py writes it that way)
   "library": "sfx",                    # optional; lets a cue name only "sfx": "hit"
   "duck": {"db": -8, "attack": 0.05, "release": 0.35},   # music under the voice; "sfx": true ducks under SFX too
   "target": -14, "tp": -1, "duration": 32.0, "musicGain": 0, "voGain": 0, "sfxGain": 0,
   "cues": [{"at": "9.1", "sfx": "hit", "file": "sfx/hit_02.wav", "gain": -6, "note": "the biggest hit"},
            {"at": 12.48, "sfx": "whoosh", "file": "sfx/whoosh_01.wav", "gain": -10, "pan": 0.3,
             "lead": 1.0, "note": "into S03a, the push"}]}
  "at" is seconds (a number, or "12.48s") or "bar.beat" ("9.1", "9.2.3" = the third sixteenth of beat 2,
  "9.1+0.5" = half a beat later). The cue's peak lands on it. "lead" cuts the file to at most that many seconds
  before the peak (with a short fade), to use a long riser over a shorter build.

Loudness: K-weighting biquads designed for the file's own sample rate, 400 ms blocks with 75% overlap, an
absolute gate at -70 LUFS and a relative gate at -10 LU; LRA from 3 s short-term blocks (gates -70 LUFS and
-20 LU, 10th to 95th percentile); true peak from 4x FFT oversampling. A mono file is one channel (a 0 dBFS
997 Hz sine reads -3.01 LUFS), as BS.1770 defines it.

Exit code 0; 1 when a result misses its check (mix or loudness outside the target, a cue outside the film);
2 on a usage, file or decoding error.
"""
import argparse
import json
import math
import os
import re
import struct
import subprocess
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _media as M  # noqa: E402

np = M.np  # None without numpy; every command calls M.need_numpy() first

SR = 48000
KINDS = ['whoosh', 'swish', 'hit', 'boom', 'riser', 'reverse', 'tick', 'click', 'pop', 'shimmer', 'glitch']
ALIASES = {'impact': 'hit', 'thump': 'hit', 'subdrop': 'boom', 'sub': 'boom', 'sparkle': 'shimmer',
           'swell': 'reverse', 'reverse-swell': 'reverse', 'whip': 'swish'}
DEFAULT_DUCK = {'db': -8.0, 'attack': 0.05, 'release': 0.35}
TARGETS = [('web / social', -14.0), ('EBU R128 broadcast', -23.0), ('ATSC A/85 broadcast', -24.0)]


def fail(msg, code=2):
    sys.stderr.write(msg.rstrip() + '\n')
    sys.exit(code)


def db2a(d):
    return 10.0 ** (d / 20.0)


def a2db(a):
    return 20.0 * math.log10(max(float(a), 1e-12))


def rel(path, start):
    """path relative to start, forward slashes (absolute when on another drive)."""
    try:
        return os.path.relpath(path, start).replace('\\', '/')
    except ValueError:
        return os.path.abspath(path).replace('\\', '/')


# ---------------------------------------------------------------- WAV in and out

def parse_wav(raw, name='audio'):
    """(samples as float64 (n, channels), sample rate) from WAV bytes: PCM 8/16/24/32-bit or float 32/64,
    WAVE_FORMAT_EXTENSIBLE too. A data size of 0 or past the end (ffmpeg on a pipe) means 'to the end'."""
    if raw[:4] != b'RIFF' or raw[8:12] != b'WAVE':
        raise ValueError('%s is not a WAV file' % name)
    pos, fmt, data = 12, None, None
    while pos + 8 <= len(raw):
        cid = raw[pos:pos + 4]
        size = struct.unpack('<I', raw[pos + 4:pos + 8])[0]
        if cid == b'fmt ':
            fmt = raw[pos + 8:pos + 8 + size]
        elif cid == b'data':
            end = pos + 8 + size
            if size in (0, 0xFFFFFFFF) or end > len(raw):
                end = len(raw)
            data = raw[pos + 8:end]
            break
        pos += 8 + size + (size & 1)
    if fmt is None or data is None:
        raise ValueError('%s: no fmt or data chunk' % name)
    tag, ch, sr, _, align, bits = struct.unpack('<HHIIHH', fmt[:16])
    if tag == 0xFFFE and len(fmt) >= 26:
        tag = struct.unpack('<H', fmt[24:26])[0]
    w = align // max(1, ch)
    data = data[:len(data) // align * align]
    if tag == 3 and w in (4, 8):
        x = np.frombuffer(data, '<f4' if w == 4 else '<f8').astype(np.float64)
    elif tag == 1 and w == 2:
        x = np.frombuffer(data, '<i2') / 32768.0
    elif tag == 1 and w == 3:
        b = np.frombuffer(data, np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        x = np.where(v >= 1 << 23, v - (1 << 24), v) / 8388608.0
    elif tag == 1 and w == 4:
        x = np.frombuffer(data, '<i4') / 2147483648.0
    elif tag == 1 and w == 1:
        x = (np.frombuffer(data, np.uint8).astype(np.float64) - 128.0) / 128.0
    else:
        raise ValueError('%s: unsupported WAV format (tag %d, %d bits)' % (name, tag, bits))
    return x.reshape(-1, ch).astype(np.float64), sr


def write_wav(path, x, sr, bits=24, seed=0):
    """Write (n,) or (n, ch) float samples as 16- or 24-bit PCM (16-bit gets TPDF dither)."""
    x = np.asarray(x, np.float64)
    if x.ndim == 1:
        x = x[:, None]
    ch = x.shape[1]
    if bits == 16:
        rng = np.random.default_rng(seed)
        d = (rng.random(x.shape) - rng.random(x.shape)) / 32768.0
        body = np.clip(np.round((x + d) * 32767.0), -32768, 32767).astype('<i2').tobytes()
    else:
        bits = 24
        v = np.clip(np.round(x * 8388607.0), -8388608, 8388607).astype('<i4')
        body = v.reshape(-1).view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    align = ch * bits // 8
    head = b'RIFF' + struct.pack('<I', 36 + len(body)) + b'WAVE'
    head += b'fmt ' + struct.pack('<IHHIIHH', 16, 1, ch, sr, sr * align, align, bits)
    head += b'data' + struct.pack('<I', len(body))
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    with open(path, 'wb') as f:
        f.write(head)
        f.write(body)


_FF = {}


def ffmpeg(near=None):
    if 'ff' not in _FF:
        _FF['ff'] = M.find_ffmpeg(_FF.get('flag'), near=near)
    return _FF['ff']


def load_audio(path, sr=None, channels=None):
    """(float64 (n, ch), sr). WAV files are read directly when no conversion is needed; anything else (and a
    WAV at another rate) is decoded by ffmpeg as 24-bit PCM through a pipe."""
    if not os.path.isfile(path):
        fail('file not found: %s' % path)
    if path.lower().endswith(('.wav', '.wave')):
        try:
            with open(path, 'rb') as f:
                x, fsr = parse_wav(f.read(), path)
            if sr is None or fsr == sr:
                return fit_channels(x, channels), fsr
        except ValueError:
            pass
    cmd = [ffmpeg(path), '-v', 'error', '-i', path, '-vn']
    if sr:
        cmd += ['-ar', str(int(sr))]
    if channels:
        cmd += ['-ac', str(int(channels))]
    r = subprocess.run(cmd + ['-c:a', 'pcm_s24le', '-f', 'wav', '-'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        return parse_wav(r.stdout, path)
    except ValueError:
        fail('could not decode audio from %s:\n%s' % (path, r.stderr.decode('utf-8', 'replace').strip()[-400:]))


def fit_channels(x, channels):
    if not channels or x.shape[1] == channels:
        return x
    if x.shape[1] == 1:
        return np.repeat(x, channels, axis=1)
    if channels == 1:
        return x.mean(axis=1, keepdims=True)
    return x[:, :channels] if x.shape[1] > channels else np.concatenate([x] + [x[:, -1:]] * (channels - x.shape[1]), 1)


# ---------------------------------------------------------------- filters

def rbj(kind, f0, sr, q=0.7071):
    """RBJ biquad (b, a) with a[0] = 1: 'hp' or 'lp'."""
    w = 2 * math.pi * f0 / sr
    cw, al = math.cos(w), math.sin(w) / (2 * q)
    b = [(1 + cw) / 2, -(1 + cw), (1 + cw) / 2] if kind == 'hp' else [(1 - cw) / 2, 1 - cw, (1 - cw) / 2]
    a0 = 1 + al
    return [v / a0 for v in b], [1.0, -2 * cw / a0, (1 - al) / a0]


def kweight_stages(sr):
    """The two BS.1770 K-weighting biquads (pre-filter shelf, RLB high-pass) for any sample rate, from the
    analogue prototype the 48 kHz coefficients come from (as libebur128 computes them)."""
    f0, G, Q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    K = math.tan(math.pi * f0 / sr)
    Vh = 10 ** (G / 20.0)
    Vb = Vh ** 0.4996667741545416
    a0 = 1 + K / Q + K * K
    s1 = ([(Vh + Vb * K / Q + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0],
          [1.0, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0])
    f0, Q = 38.13547087602444, 0.5003270373238773
    K = math.tan(math.pi * f0 / sr)
    a0 = 1 + K / Q + K * K
    s2 = ([1.0, -2.0, 1.0], [1.0, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0])
    return [s1, s2]


def biquad_run(b, a, x):
    """Direct-form I on a short array (pure Python; used for impulse responses)."""
    b0, b1, b2 = b
    a1, a2 = a[1], a[2]
    y = [0.0] * len(x)
    x1 = x2 = y1 = y2 = 0.0
    for i, x0 in enumerate(x):
        y0 = b0 * x0 + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        y[i] = y0
        x2, x1, y2, y1 = x1, x0, y1, y0
    return y


_IR = {}


def biquad_ir(stages, tol=1e-11, cap=1 << 19):
    """Impulse response of a cascade of biquads, long enough that the rest is below tol."""
    key = tuple(tuple(round(v, 15) for v in b + a) for b, a in stages)
    if key in _IR:
        return _IR[key]
    r = max(max(abs(p) for p in np.roots(a)) for _, a in stages)
    n = cap if r >= 1 else min(cap, int(math.log(tol) / math.log(max(r, 1e-6))) + 512)
    h = [0.0] * n
    h[0] = 1.0
    for b, a in stages:
        h = biquad_run(b, a, h)
    _IR[key] = np.array(h)
    return _IR[key]


def fftconv(x, h):
    """Causal FIR filtering by overlap-add FFT convolution; output as long as x. x is (n,) or (n, ch)."""
    if x.ndim == 2:
        return np.stack([fftconv(x[:, c], h) for c in range(x.shape[1])], 1)
    n, L = len(x), len(h)
    if n == 0:
        return x.copy()
    nfft = 1 << int(math.ceil(math.log2(max(8 * L, 1 << 15))))
    seg = nfft - L + 1
    H = np.fft.rfft(h, nfft)
    y = np.zeros(n + L - 1)
    for s in range(0, n, seg):
        xs = x[s:s + seg]
        ys = np.fft.irfft(np.fft.rfft(xs, nfft) * H, nfft)[:len(xs) + L - 1]
        y[s:s + len(ys)] += ys
    return y[:n]


def filt(x, stages):
    return fftconv(x, biquad_ir(stages))


def hann(N):
    return 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N)


def _ola(F, hop):
    """Overlap-add frames (k, N) placed every hop samples (hop = N/4): four interleaved non-overlapping sets."""
    k, N = F.shape
    r = N // hop
    out = np.zeros((k + r + 1) * hop + N)
    for j in range(r):
        flat = F[j::r].reshape(-1)
        out[j * hop:j * hop + len(flat)] += flat
    return out


def stft_noise(n, sr, rng, shape, N=1024):
    """Noise with a time-varying spectrum: shape(t, f) -> magnitude, evaluated per 1/4-overlapped frame.
    Each frame's spectrum has unit power, so the loudness is set by the caller's envelope. Unit RMS out."""
    hop, pad = N // 4, N
    k = (n + 2 * pad - N) // hop + 1
    t = (np.arange(k) * hop + N / 2.0 - pad) / sr
    f = np.fft.rfftfreq(N, 1.0 / sr)
    G = np.broadcast_to(shape(t[:, None], f[None, :]), (k, len(f))).astype(np.float64)
    G = G / (np.sqrt(np.mean(G * G, axis=1, keepdims=True)) + 1e-12)
    Z = (rng.standard_normal(G.shape) + 1j * rng.standard_normal(G.shape)) * G
    Z[:, 0] = 0
    y = _ola(np.fft.irfft(Z, N, axis=1) * hann(N), hop)[pad:pad + n]
    return y / (np.sqrt(np.mean(y * y)) + 1e-12)


def stft_filter(x, sr, gain, N=2048):
    """Time-varying zero-phase filter: gain(t, f) -> magnitude per frame (Hann analysis and synthesis, 75%
    overlap). For pads and beds, not for sharp transients (it smears them by up to N/2 samples)."""
    if x.ndim == 2:
        return np.stack([stft_filter(x[:, c], sr, gain, N) for c in range(x.shape[1])], 1)
    n = len(x)
    hop, pad = N // 4, N
    xp = np.concatenate([np.zeros(pad), x, np.zeros(pad + N)])
    k = (len(xp) - N) // hop + 1
    w = hann(N)
    t = (np.arange(k) * hop + N / 2.0 - pad) / sr
    f = np.fft.rfftfreq(N, 1.0 / sr)
    out = np.zeros(len(xp) + N)
    step = 512
    for s in range(0, k, step):
        e = min(k, s + step)
        idx = (np.arange(s, e) * hop)[:, None] + np.arange(N)[None, :]
        S = np.fft.rfft(xp[idx] * w, axis=1) * np.broadcast_to(gain(t[s:e, None], f[None, :]), (e - s, len(f)))
        Fr = np.fft.irfft(S, N, axis=1) * w
        seg = _ola(Fr, hop)
        out[s * hop:s * hop + len(seg)] += seg[:len(out) - s * hop]
    return out[pad:pad + n] / 1.5


def logband(f, fc, octs):
    """A band in log frequency (Gaussian, octs = standard deviation in octaves)."""
    return np.exp(-0.5 * (np.log2(np.maximum(f, 1.0) / fc) / octs) ** 2)


def lowpass_mag(f, fc, order=2):
    return 1.0 / np.sqrt(1.0 + (np.maximum(f, 0) / fc) ** (2 * order))


def highpass_mag(f, fc, order=2):
    r = (np.maximum(f, 1e-3) / fc) ** (2 * order)
    return np.sqrt(r / (1.0 + r))


def pan2(mono, pos):
    """Equal-power pan to stereo; pos in -1..1 (scalar or per sample); the centre keeps unit gain."""
    th = (np.clip(pos, -1, 1) + 1) * np.pi / 4
    return np.stack([mono * np.cos(th), mono * np.sin(th)], 1) * math.sqrt(2)


def fades(x, sr, fin=0.002, fout=0.02):
    n = len(x)
    a, b = min(n, max(1, int(fin * sr))), min(n, max(1, int(fout * sr)))
    x[:a] *= (0.5 - 0.5 * np.cos(np.pi * np.arange(a) / a))[:, None] if x.ndim == 2 else 0.5 - 0.5 * np.cos(np.pi * np.arange(a) / a)
    r = 0.5 + 0.5 * np.cos(np.pi * (np.arange(b) + 1) / b)
    x[n - b:] *= r[:, None] if x.ndim == 2 else r
    return x


def rms_env(x, sr, win=0.03):
    """RMS envelope (mono sum) at 1 ms steps, window centred: (times, values)."""
    m = x.mean(axis=1) if x.ndim == 2 else x
    c = np.cumsum(np.concatenate([[0.0], m * m]))
    w = max(1, int(win * sr))
    step = max(1, sr // 1000)
    i = np.arange(0, max(1, len(m) - w), step)
    return (i + w / 2.0) / sr, np.sqrt((c[i + w] - c[i]) / w)


# ---------------------------------------------------------------- true peak and loudness

def os_peak(x, factor=4, chunk=1 << 15, margin=512):
    """Per sample: the largest |value| of the signal reconstructed between that sample and the next
    (factor x FFT oversampling in overlapping chunks; zero outside the file). Max over channels."""
    if x.ndim == 1:
        x = x[:, None]
    n = len(x)
    out = np.zeros(n)
    taper = np.ones(chunk + 2 * margin)
    ramp = 0.5 - 0.5 * np.cos(np.pi * np.arange(margin) / margin)
    taper[:margin], taper[-margin:] = ramp, ramp[::-1]
    for c in range(x.shape[1]):
        xp = np.concatenate([np.zeros(margin), x[:, c], np.zeros(chunk + margin)])
        for s in range(0, n, chunk):
            seg = xp[s:s + chunk + 2 * margin] * taper
            m = len(seg)
            up = np.fft.irfft(np.fft.rfft(seg), factor * m) * factor
            k = min(chunk, n - s)
            a = np.abs(up[factor * margin:factor * (margin + k)]).reshape(k, factor).max(axis=1)
            np.maximum(out[s:s + k], a, out=out[s:s + k])
    return out


def kweighted_power(x, sr):
    """K-weighted, channel-weighted power per sample (BS.1770: L, R, C weight 1; surrounds 1.41; LFE 0)."""
    if x.ndim == 1:
        x = x[:, None]
    ch = x.shape[1]
    G = {6: [1, 1, 1, 0, 1.41, 1.41], 5: [1, 1, 1, 1.41, 1.41]}.get(ch, [1.0] * ch)
    y = filt(x, kweight_stages(sr))
    return (y * y * np.array(G, np.float64)[None, :]).sum(axis=1)


def block_loudness(p, sr, T, step):
    """Loudness (LUFS) of windows of T seconds every `step` seconds over a power-per-sample array."""
    c = np.concatenate([[0.0], np.cumsum(p)])
    L = int(round(T * sr))
    if len(p) < L:
        return np.array([])
    starts = np.round(np.arange(0, len(p) - L + 1, step * sr)).astype(int)
    z = (c[starts + L] - c[starts]) / L
    return -0.691 + 10 * np.log10(np.maximum(z, 1e-20))


def gated_mean(lk, rel_gate):
    a = lk[lk > -70.0]
    if not len(a):
        return None, a
    rel_thr = 10 * np.log10(np.mean(10 ** (a / 10.0))) + rel_gate
    return rel_thr, a[a > rel_thr]


def measure(x, sr, tp=True):
    """{'I', 'LRA', 'Mmax', 'Smax', 'spk', 'tp', 'duration'}; I is None for a file under 0.4 s or all silence."""
    p = kweighted_power(x, sr)
    mom = block_loudness(p, sr, 0.4, 0.1)
    out = {'duration': len(x) / float(sr), 'I': None, 'LRA': None, 'Mmax': None, 'Smax': None}
    if len(mom):
        out['Mmax'] = float(mom.max())
        thr, g = gated_mean(mom, -10.0)
        if thr is not None and len(g):
            out['I'] = float(10 * np.log10(np.mean(10 ** (g / 10.0))))
    st = block_loudness(p, sr, 3.0, 0.1)
    if len(st):
        out['Smax'] = float(st.max())
        thr, g = gated_mean(st, -20.0)
        if thr is not None and len(g) > 1:
            out['LRA'] = float(np.percentile(g, 95) - np.percentile(g, 10))
        elif thr is not None:
            out['LRA'] = 0.0
    out['spk'] = a2db(np.abs(x).max()) if len(x) else -240.0
    if tp:
        out['tp'] = a2db(os_peak(x).max()) if len(x) else -240.0
    return out


def fmt_lufs(v):
    return '  n/a ' if v is None else '%6.1f' % v


# ---------------------------------------------------------------- limiter and gain to target

def tp_limit(x, sr, ceiling_db, look=0.005, release=0.1, block=16):
    """Lookahead limiter on the 4x-oversampled peak: the gain ramps down over `look` seconds before a peak
    (smooth, no clipping) and recovers with a `release` time constant. Returns (y, gain per sample)."""
    n = len(x)
    ceil = db2a(ceiling_db)
    req = np.minimum(1.0, ceil / np.maximum(os_peak(x), 1e-12))
    nb = -(-n // block)
    bm = np.concatenate([req, np.ones(nb * block - n)]).reshape(nb, block).min(axis=1)
    L = max(1, int(round(look * sr / block)))
    padded = np.concatenate([[1.0], bm, np.ones(L + 1)])
    h = np.lib.stride_tricks.sliding_window_view(padded, L + 2).min(axis=1)[:nb + 1]  # min of bm[k-1 .. k+L]
    a = 1.0 - math.exp(-block / (release * sr))
    r = np.empty_like(h)
    cur = 1.0
    hl = h.tolist()
    for k, v in enumerate(hl):
        cur = cur + (1.0 - cur) * a
        if v < cur:
            cur = v
        r[k] = cur
    cs = np.concatenate([np.zeros(1), np.cumsum(np.concatenate([np.ones(L), r]))])
    c = (cs[L + 1:] - cs[:-L - 1]) / (L + 1)                       # mean of r[k-L .. k]
    g = np.interp(np.arange(n) / float(block), np.arange(len(c)), c)
    return x * g[:, None], g


def master(x, sr, target, tp, look=0.005, release=0.1):
    """Gain to the target integrated loudness, then hold the true peak under tp with the limiter (a few
    passes, since limiting lowers the loudness). Returns (y, info)."""
    m0 = measure(x, sr, tp=False)
    if m0['I'] is None:
        return x, {'gain': 0.0, 'gr_max': 0.0, 'gr_time': 0.0, 'm': measure(x, sr), 'm0': m0}
    gain = target - m0['I']
    y, g = x, np.ones(len(x))
    tried = []
    for _ in range(8):
        y, g = tp_limit(x * db2a(gain), sr, tp - 0.15, look, release)
        m = measure(y, sr, tp=True)
        if m['tp'] > tp:
            y = y * db2a(tp - 0.05 - m['tp'])
            m = measure(y, sr, tp=True)
        err = target - m['I']
        if abs(err) < 0.05:
            break
        tried.append((gain, m['I']))
        if len(tried) >= 2 and abs(tried[-1][1] - tried[-2][1]) > 0.01:   # secant: limiting flattens the slope
            (g0, l0), (g1, l1) = tried[-2], tried[-1]
            gain = g1 + (target - l1) * max(1.0, min(4.0, (g1 - g0) / (l1 - l0)))
        else:
            gain += err
    gr = -20 * np.log10(np.maximum(g, 1e-9))
    return y, {'gain': gain, 'gr_max': float(gr.max()), 'gr_time': float((gr > 1.0).mean()), 'm': m, 'm0': m0}


# ---------------------------------------------------------------- SFX synthesis

def _t(n, sr):
    return np.arange(n) / float(sr)


def _tone(f, sr):
    """Sine with a time-varying frequency array (phase accumulated, so sweeps stay smooth)."""
    return np.sin(2 * np.pi * np.cumsum(f) / sr)


def _saw(f, sr, top=15000.0, kmax=40):
    """Band-limited sawtooth for a frequency array: each harmonic fades out before `top` (no aliasing)."""
    ph = 2 * np.pi * np.cumsum(f) / sr
    out = np.zeros(len(f))
    for k in range(1, kmax + 1):
        g = np.clip((top - k * f) / (0.15 * top), 0, 1)
        if not g.any():
            break
        out += g * np.sin(k * ph) / k
    return out


def sfx_whoosh(rng, sr, short=False, **_):
    if short:
        dur = rng.uniform(0.34, 0.5)
        tp = dur * rng.uniform(0.5, 0.6)
        lo, hi = rng.uniform(900, 1400), rng.uniform(5000, 8000)
        wr, wf, sw = tp * 0.5, rng.uniform(0.04, 0.06), 0.06
    else:
        dur = rng.uniform(1.2, 1.7)
        tp = dur * rng.uniform(0.56, 0.66)
        lo, hi = rng.uniform(250, 420), rng.uniform(2200, 4200)
        wr, wf, sw = tp * 0.42, rng.uniform(0.13, 0.2), 0.25
    n = int(dur * sr)
    t = _t(n, sr)

    def bell(tt):
        return np.where(tt < tp, np.exp(-0.5 * ((tt - tp) / wr) ** 2), np.exp(-0.5 * ((tt - tp) / wf) ** 2))

    def shape(tt, f):
        b = bell(tt)
        return logband(f, lo * (hi / lo) ** b, 1.0 - 0.3 * b) + 0.03 * logband(f, 160.0, 0.8)
    a, b, c = (stft_noise(n, sr, rng, shape) for _ in range(3))
    env = bell(t) ** 1.3
    d = rng.choice([-1.0, 1.0])
    x = 0.85 * pan2(a * env, d * 0.8 * np.tanh((t - tp) / sw)) + 0.25 * np.stack([b * env, c * env], 1)
    return x, tp, {'fout': 0.03}


def sfx_swish(rng, sr, **kw):
    return sfx_whoosh(rng, sr, short=True)


def sfx_hit(rng, sr, **_):
    dur, t0 = 1.6, 0.002
    n = int(dur * sr)
    t = _t(n, sr) - t0
    on = (t >= 0).astype(float)
    tt = np.maximum(t, 0)
    fs, fe = rng.uniform(140, 190), rng.uniform(42, 55)
    att = 1 - np.exp(-tt / 0.0008)
    thump = _tone(fe + (fs - fe) * np.exp(-tt / 0.035), sr) * att * np.exp(-tt / rng.uniform(0.18, 0.26)) * on
    thump = np.tanh(1.8 * thump) / math.tanh(1.8)
    fk = rng.uniform(170, 240)                                # the knock: what small speakers hear of the hit
    knock = _tone(fk * (1 + 0.6 * np.exp(-tt / 0.012)), sr) * att * np.exp(-tt / 0.05) * on
    cc = rng.uniform(1500, 2800)
    crack = stft_noise(n, sr, rng, lambda _, f: (logband(f, cc, 1.0) + 0.5 * highpass_mag(f, 5000)) * lowpass_mag(f, 15000, 4)) \
        * np.exp(-tt / rng.uniform(0.03, 0.045)) * att * on
    click = stft_noise(n, sr, rng, lambda _, f: highpass_mag(f, 2500) * lowpass_mag(f, 15000, 4)) * np.exp(-tt / 0.006) * att * on
    tail_shape = lambda _, f: lowpass_mag(f, 5000) * highpass_mag(f, 150)  # noqa: E731
    td = rng.uniform(0.35, 0.55)
    tl, tr = (stft_noise(n, sr, rng, tail_shape) * np.exp(-tt / td) * (1 - np.exp(-tt / 0.008)) * on for _ in range(2))
    centre = 0.8 * thump + 0.7 * knock + 0.45 * crack + 0.2 * click
    x = np.stack([centre + 0.14 * tl, centre + 0.14 * tr], 1)
    return x, t0, {'fin': 0.001, 'fout': 0.08}


def sfx_boom(rng, sr, **_):
    dur, t0 = 3.5, 0.002
    n = int(dur * sr)
    t = _t(n, sr) - t0
    on = (t >= 0).astype(float)
    tt = np.maximum(t, 0)
    fs = rng.uniform(80, 100)
    f = 29 + (fs - 29) * np.exp(-tt / rng.uniform(0.35, 0.6))
    att = 1 - np.exp(-tt / 0.0015)
    ph = 2 * np.pi * np.cumsum(f) / sr
    sub = (np.sin(ph) + (0.5 * np.sin(2 * ph) + 0.2 * np.sin(3 * ph)) * np.exp(-tt / 0.7)) * att * np.exp(-tt / 1.1) * on
    sub = np.tanh(1.5 * sub) / math.tanh(1.5)
    click = stft_noise(n, sr, rng, lambda _, f: highpass_mag(f, 1500) * lowpass_mag(f, 9000)) * np.exp(-tt / 0.006) * att * on
    rl, rr = (stft_noise(n, sr, rng, lambda _, f: lowpass_mag(f, 300) * highpass_mag(f, 30)) * np.exp(-tt / 0.6) * att * on for _ in range(2))
    c = sub + 0.08 * click
    return np.stack([c + 0.12 * rl, c + 0.12 * rr], 1), t0, {'fin': 0.001, 'fout': 0.4}


def sfx_riser(rng, sr, bars=2, bpm=120.0, **_):
    beat = 60.0 / bpm
    dur = bars * 4 * beat
    n = int(round(dur * sr))
    t = _t(n, sr)
    u = t / dur
    lo, hi = rng.uniform(250, 400), rng.uniform(7000, 10000)
    shape = lambda tt, f: logband(f, lo * (hi / lo) ** (np.clip(tt / dur, 0, 1) ** 1.6), 1.3)  # noqa: E731
    nl, nr = stft_noise(n, sr, rng, shape), stft_noise(n, sr, rng, shape)
    env_n = u ** 2.0
    f0 = 110.0 * 2 ** (int(rng.integers(0, 7)) / 12.0)
    f = f0 * 2 ** (2.0 * u ** 1.4)
    tl = _saw(f * 2 ** (-8 / 1200.0), sr)
    tr = _saw(f * 2 ** (8 / 1200.0), sr)
    env_n = env_n * (1 + 0.35 * np.clip((u - 0.9) / 0.1, 0, 1) ** 2)   # a last push into the downbeat
    env_t = 0.35 * u ** 1.6
    rate = 1.0 + 3.0 * u ** 2                                 # tremolo from quarter notes to sixteenths,
    depth = 0.3 * u * (1 - np.clip((u - 0.85) / 0.15, 0, 1))   # opening fully before the end
    gate = 1.0 - depth * (0.5 - 0.5 * np.cos(2 * np.pi * np.cumsum(rate / beat) / sr))
    width = 0.3 + 0.7 * u
    L = (0.6 * nl * env_n + env_t * (tl * (1 + width) + tr * (1 - width)) / 2) * gate
    R = (0.6 * nr * env_n + env_t * (tr * (1 + width) + tl * (1 - width)) / 2) * gate
    return np.stack([L, R], 1), n / float(sr), {'fin': 0.02, 'fout': 0.003, 'bars': bars, 'bpm': round(bpm, 3)}


def sfx_reverse(rng, sr, **_):
    dur = rng.uniform(1.4, 2.0)
    n = int(dur * sr)
    t = _t(n, sr)
    tau = rng.uniform(0.45, 0.7)
    shape = lambda _, f: (logband(f, 6000, 1.3) + 0.4 * logband(f, 1800, 0.8)) * lowpass_mag(f, 16000, 4)  # noqa: E731
    nl, nr = (stft_noise(n, sr, rng, shape) * np.exp(-t / tau) for _ in range(2))
    root = 220.0 * 2 ** (int(rng.integers(0, 12)) / 12.0)
    tone = np.zeros(n)
    for ratio, g, d in ((1.0, 1.0, 0.9), (1.5, 0.6, 0.7), (2.0, 0.5, 0.6), (3.0, 0.25, 0.4)):
        tone += g * np.sin(2 * np.pi * root * ratio * t) * np.exp(-t / (d * tau / 0.6))
    x = np.stack([0.5 * nl + 0.35 * tone, 0.5 * nr + 0.35 * tone], 1)[::-1].copy()
    return x, n / float(sr), {'fin': 0.03, 'fout': 0.003}


def sfx_tick(rng, sr, **_):
    dur, t0 = 0.08, 0.001
    n = int(dur * sr)
    t = _t(n, sr) - t0
    on = (t >= 0).astype(float)
    tt = np.maximum(t, 0)
    f = rng.uniform(2400, 3600)
    s = (np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.004) + 0.5 * np.sin(2 * np.pi * 1.5 * f * tt) * np.exp(-tt / 0.0025)) * on
    s += 0.3 * stft_noise(n, sr, rng, lambda _, fr: highpass_mag(fr, 4000) * lowpass_mag(fr, 16000)) * np.exp(-tt / 0.0015) * on
    return pan2(s, rng.uniform(-0.15, 0.15)), t0, {'fin': 0.0005, 'fout': 0.02}


def sfx_click(rng, sr, **_):
    dur, t0 = 0.05, 0.001
    n = int(dur * sr)
    t = _t(n, sr) - t0
    on = (t >= 0).astype(float)
    tt = np.maximum(t, 0)
    f = rng.uniform(4500, 6500)
    s = (np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.0015) + 0.15 * np.sin(2 * np.pi * rng.uniform(800, 1100) * tt) * np.exp(-tt / 0.004)) * on
    s += 0.25 * stft_noise(n, sr, rng, lambda _, fr: highpass_mag(fr, 3000) * lowpass_mag(fr, 15000, 4), N=256) * np.exp(-tt / 0.001) * on
    return pan2(s, rng.uniform(-0.1, 0.1)), t0, {'fin': 0.0005, 'fout': 0.015}


def sfx_pop(rng, sr, **_):
    dur, t0 = 0.22, 0.001
    n = int(dur * sr)
    t = _t(n, sr) - t0
    on = (t >= 0).astype(float)
    tt = np.maximum(t, 0)
    f0 = rng.uniform(260, 360)
    f1 = f0 * rng.uniform(2.2, 3.0)
    f = f1 - (f1 - f0) * np.exp(-tt / 0.012)
    ph = 2 * np.pi * np.cumsum(f) / sr
    env = (1 - np.exp(-tt / 0.0006)) * np.exp(-tt / rng.uniform(0.045, 0.07)) * on
    s = (np.sin(ph) + 0.18 * np.sin(2 * ph)) * env
    s += 0.08 * stft_noise(n, sr, rng, lambda _, fr: highpass_mag(fr, 3000)) * np.exp(-tt / 0.002) * on
    return pan2(s, rng.uniform(-0.2, 0.2)), t0, {'fin': 0.0005, 'fout': 0.03}


def sfx_shimmer(rng, sr, **_):
    dur, tp = 2.6, 0.12
    n = int(dur * sr)
    t = _t(n, sr)
    air_env = np.where(t < tp, (t / tp) ** 2, np.exp(-(t - tp) / 0.9))
    al, ar = (stft_noise(n, sr, rng, lambda _, f: logband(f, 9000, 0.7)) * air_env for _ in range(2))
    L, R = 0.2 * al, 0.2 * ar
    root = 96 + int(rng.integers(0, 5))                       # around C7: 2-4 kHz sparkles
    pent = [0, 2, 4, 7, 9, 12, 14, 16]
    onsets = [tp, tp, tp]
    while len(onsets) < 15:
        onsets.append(onsets[-1] + rng.exponential(0.06 + 0.012 * len(onsets)))
    for i, on in enumerate(onsets):
        note = root + pent[int(rng.integers(0, len(pent)))] - (12 if i < 3 else 0)
        f = 440.0 * 2 ** ((note - 69) / 12.0)
        tt = t - on
        m = tt >= 0
        if not m.any():
            continue
        tt = np.maximum(tt, 0)
        d = rng.uniform(0.25, 0.7)
        s = (np.sin(2 * np.pi * f * tt) * np.exp(-tt / d) * (1 - np.exp(-tt / 0.001)))
        if 2.76 * f < 18000:
            s += 0.3 * np.sin(2 * np.pi * 2.76 * f * tt) * np.exp(-tt / (d / 3))
        s *= m * (0.4 * 0.88 ** (i - 3) if i >= 3 else 1.0)    # the reveal chord is the loudest moment
        p = rng.uniform(-0.7, 0.7)
        L += s * math.cos((p + 1) * math.pi / 4) * math.sqrt(2) * 0.5
        R += s * math.sin((p + 1) * math.pi / 4) * math.sqrt(2) * 0.5
    return np.stack([L, R], 1), tp, {'fin': 0.005, 'fout': 0.15}


def sfx_glitch(rng, sr, **_):
    dur, t0 = rng.uniform(0.35, 0.55), 0.002
    n = int(dur * sr)
    L, R = np.zeros(n), np.zeros(n)
    pos, prev, i = int(t0 * sr), None, 0
    while pos < n - int(0.02 * sr):
        ln = int(rng.choice([0.018, 0.024, 0.036, 0.048]) * sr)
        ln = min(ln, n - pos)
        kind = 'tone' if i == 0 else rng.choice(['tone', 'noise', 'stutter', 'gap', 'chirp'], p=[0.3, 0.25, 0.2, 0.1, 0.15])
        tt = np.arange(ln) / float(sr)
        if kind == 'stutter' and prev is not None:
            seg = np.resize(prev, ln)
        elif kind == 'gap':
            seg = np.zeros(ln)
        elif kind == 'noise':
            fc = rng.uniform(800, 6000)
            seg = 0.5 * stft_noise(ln, sr, rng, lambda _, f, fc=fc: logband(f, fc, 0.6), N=256)
        elif kind == 'chirp':
            f = rng.uniform(300, 900) * 2 ** (3 * tt / tt[-1])
            seg = 0.8 * _saw(f, sr, top=12000, kmax=12)
        else:
            f = np.full(ln, rng.uniform(150, 1800))
            seg = 0.7 * _saw(f, sr, top=12000, kmax=15)
        seg = seg * rng.uniform(0.6, 1.0)
        fl = min(len(seg) // 2, int(0.0015 * sr))
        if fl:
            r = 0.5 - 0.5 * np.cos(np.pi * np.arange(fl) / fl)
            seg[:fl] *= r
            seg[-fl:] *= r[::-1]
        p = rng.uniform(-0.6, 0.6)
        L[pos:pos + ln] += seg * math.cos((p + 1) * math.pi / 4) * math.sqrt(2)
        R[pos:pos + ln] += seg * math.sin((p + 1) * math.pi / 4) * math.sqrt(2)
        if kind != 'gap':
            prev = seg
        pos += ln
        i += 1
    return np.stack([L, R], 1), t0, {'fin': 0.001, 'fout': 0.01}


SYNTH = {'whoosh': sfx_whoosh, 'swish': sfx_swish, 'hit': sfx_hit, 'boom': sfx_boom, 'riser': sfx_riser,
         'reverse': sfx_reverse, 'tick': sfx_tick, 'click': sfx_click, 'pop': sfx_pop, 'shimmer': sfx_shimmer,
         'glitch': sfx_glitch}


def finish(x, sr, peak_db=-3.0, fin=0.002, fout=0.02):
    """High-pass at 20 Hz (no DC or rumble), click-free fades at both ends, sample peak at peak_db."""
    x = filt(x, [rbj('hp', 20.0, sr)])
    x = fades(x, sr, fin, fout)
    pk = np.abs(x).max()
    return x * (db2a(peak_db) / pk) if pk > 0 else x


def loud_peak(x, sr, win=0.05):
    """Seconds to the loudest `win` of K-weighted sound (the centre of that window)."""
    p = kweighted_power(x, sr)
    w = max(1, int(win * sr))
    c = np.concatenate([[0.0], np.cumsum(p)])
    e = c[w:] - c[:-w]
    return (int(np.argmax(e)) + w / 2.0) / sr


def file_loudness(x, sr, peak):
    """(loudest 400 ms in LUFS, where that window starts relative to the peak) for level-matching cues."""
    p = kweighted_power(x, sr)
    L = int(0.4 * sr)
    if len(p) < L:
        p = np.concatenate([p, np.zeros(L - len(p))])
    lk = block_loudness(p, sr, 0.4, 0.01)
    j = int(np.argmax(lk))
    return round(float(lk[j]), 2), round(j * 0.01 - peak, 3)


def spectral_centroid(x, sr):
    m = x.mean(axis=1) if x.ndim == 2 else x
    S = np.abs(np.fft.rfft(m)) ** 2  # no window: the files start and end faded, and a window would hide attacks
    f = np.fft.rfftfreq(len(m), 1.0 / sr)
    return float((S * f).sum() / (S.sum() + 1e-20))


def parse_kinds(s):
    if not s:
        return list(KINDS)
    out = []
    for k in re.split(r'[,\s]+', s.strip()):
        if not k:
            continue
        k = ALIASES.get(k.lower(), k.lower())
        if k not in SYNTH:
            fail('unknown SFX kind %r; kinds: %s' % (k, ', '.join(KINDS)))
        if k not in out:
            out.append(k)
    return out


def build_library(out, kinds, seed=1, variants=3, bpm=120.0, riser_bars=(1, 2, 4), peak_db=-3.0, bits=24, quiet=False):
    os.makedirs(out, exist_ok=True)
    files = []
    for kind in kinds:
        for v in range(1, variants + 1):
            for bars in (riser_bars if kind == 'riser' else [None]):
                rng = np.random.default_rng([int(seed), zlib.crc32(kind.encode()), v, int(bars or 0)])
                x, pk, meta = SYNTH[kind](rng, SR, bars=bars, bpm=bpm)
                x = finish(x, SR, peak_db, meta.get('fin', 0.002), meta.get('fout', 0.02))
                if kind in ('whoosh', 'swish'):  # the loudest moment as heard, not the design value
                    pk = loud_peak(x, SR, 0.08)
                name =('riser_%dbar_%02d.wav' % (bars, v)) if kind == 'riser' else '%s_%02d.wav' % (kind, v)
                write_wav(os.path.join(out, name), x, SR, bits, seed=v)
                e = {'file': name, 'kind': kind, 'variant': v, 'length': round(len(x) / float(SR), 4),
                     'peak': round(float(pk), 4), 'samplePeak': round(a2db(np.abs(x).max()), 2),
                     'truePeak': round(a2db(os_peak(x).max()), 2),
                     'centroid': int(round(spectral_centroid(x, SR)))}
                e['loudness'], e['loudAt'] = file_loudness(x, SR, pk)
                if bars:
                    e['bars'], e['bpm'] = bars, round(bpm, 3)
                files.append(e)
                if not quiet:
                    print('  %-22s %-8s %6.3f s   peak at %6.3f s   %5.1f dBFS  TP %5.1f dBTP  centroid %5d Hz'
                          % (name, kind, e['length'], e['peak'], e['samplePeak'], e['truePeak'], e['centroid']))
    index = {'draft': True, 'sr': SR, 'bits': bits, 'seed': seed, 'bpm': round(bpm, 3),
             'note': 'Synthesized by sound.py sfx for timing and review. "peak" = seconds from the file start '
                     'to the moment that sits on the cue. Replace with licensed or recorded sound for the final film.',
             'files': files}
    M.write_json(os.path.join(out, 'index.json'), index)
    return index


def load_index(folder):
    p = os.path.join(folder, 'index.json')
    if not os.path.isfile(p):
        return None
    with open(p, 'r', encoding='utf-8') as f:
        return json.load(f)


# ---------------------------------------------------------------- timing

def grid(T):
    if T and T.get('bpm'):
        return float(T['bpm']), float(T.get('offset') or 0.0), int(T.get('beatsPerBar') or 4)
    return None


def resolve_at(at, T):
    """Seconds for a cue time: a number (seconds), '12.48s', or bar.beat ('9.1', '9.2.3', '9.1+0.5')."""
    if isinstance(at, (int, float)):
        return float(at)
    s = str(at).strip()
    m = re.match(r'^(-?\d+(?:\.\d+)?)\s*s$', s)
    if m:
        return float(m.group(1))
    m = re.match(r'^(\d+)\.(\d+)(?:\.(\d))?\s*([+-]\s*\d*\.?\d+)?$', s)
    if not m:
        raise ValueError('cannot read the time %r (seconds as a number, or "bar.beat" like "9.1")' % (at,))
    g = grid(T)
    if not g:
        raise ValueError('"%s" is bar.beat, but there is no tempo (give the board or "timing" with bpm)' % s)
    bpm, off, bpb = g
    bar, beat = int(m.group(1)), int(m.group(2))
    if not 1 <= beat <= bpb:
        raise ValueError('"%s": beat %d is not in 1..%d (write seconds as a number)' % (s, beat, bpb))
    k = (bar - 1) * bpb + (beat - 1)
    if m.group(3):
        k += (int(m.group(3)) - 1) * 0.25
    if m.group(4):
        k += float(m.group(4).replace(' ', ''))
    return off + k * 60.0 / bpm


def fmt_at(t, T, tol=0.003):
    """'bar.beat' (or 'bar.beat.sixteenth') when t sits on the grid within tol seconds, else seconds."""
    g = grid(T)
    if g:
        bpm, off, bpb = g
        bl = 60.0 / bpm
        for div in (1, 4):
            k = round((t - off) / bl * div)
            if k >= 0 and abs(off + k * bl / div - t) <= tol:
                if div == 1:
                    return '%d.%d' % (k // bpb + 1, k % bpb + 1)
                kb, s16 = divmod(int(k), 4)
                return '%d.%d.%d' % (kb // bpb + 1, kb % bpb + 1, s16 + 1)
    return round(float(t), 3)


def where(t, T):
    g = grid(T)
    return M.barbeat(t, g[0], g[1], g[2]) if g else ''


# ---------------------------------------------------------------- cues from the board

SEC_RE = re.compile(r'(?<![\w.])(\d+(?:\.\d+)?)\s*s\b')
BB_RE = re.compile(r'(?<![\w.])(\d{1,3})\.(\d)(?![\d.x%])')
BAR_RE = re.compile(r'\bbar\s+(\d{1,3})(?![\d.])(?:\s*,?\s*beats?\s+(\d))?', re.I)
TRANS_RE = re.compile(r'\b(whip|swish|swipe|flick|push|wipe|zoom|slide|fly|pan)(?:s|es|ed|ing|ning|ped)?\b', re.I)
TYPE_RE = re.compile(r'type[sd]?[- ]?on|typewriter|typing|letter by letter|character by character|types? (in|out)', re.I)


def hit_times(text, T, lo, hi):
    """Times named in a shot's `hit` text: seconds ('8.137 s') first, else bar.beat ('7.2', 'Bar 6.1',
    'bar 11 beats 1-3'), kept when they fall inside [lo, hi]."""
    if not text:
        return []
    found = [(m.start(), float(m.group(1))) for m in SEC_RE.finditer(text)]
    g = grid(T)
    if not found and g:
        bpm, off, bpb = g
        for m in BB_RE.finditer(text):
            bar, beat = int(m.group(1)), int(m.group(2))
            if bar >= 1 and 1 <= beat <= bpb:
                found.append((m.start(), M.bar_time(bar, bpm, off, bpb, beat)))
        for m in BAR_RE.finditer(text):
            beat = int(m.group(2) or 1)
            if 1 <= beat <= bpb:
                found.append((m.start(), M.bar_time(int(m.group(1)), bpm, off, bpb, beat)))
    found.sort()
    out = []
    for _, t in found:
        if lo <= t <= hi and all(abs(t - u) > 1e-3 for u in out):
            out.append(t)
    return out


def accent_kind(text):
    s = text.lower()
    if re.search(r'glitch|misregist|rgb|datamosh|distort|jitter|scramble', s):
        return 'glitch'
    if re.search(r'strike|slam|stamp|impact|punch|smash|crash|thud', s):
        return 'hit'
    if re.search(r'sparkle|shine|glint|gleam|shimmer|twinkle', s):
        return 'shimmer'
    return 'pop'


GAIN = {'hit': -6, 'boom': -9, 'riser': -10, 'reverse': -11, 'whoosh': -10, 'swish': -12, 'pop': -12,
        'glitch': -14, 'shimmer': -13, 'tick': -20, 'click': -20}       # without music to match against
# With music: each cue's loudest 400 ms sits this many LU from the music around it (a riser: from the bar it lands
# in, so the arrival is louder than the lift). Short transients read louder than their LUFS, hence the small ones.
REL = {'hit': -6, 'boom': -9, 'riser': -3, 'reverse': -5, 'whoosh': -5, 'swish': -7, 'pop': -6, 'glitch': -7,
       'shimmer': -7, 'tick': -14, 'click': -14}


class Level(object):
    """The music's K-weighted loudness and sample peak over any window, for level-matching cues to it."""

    def __init__(self, path):
        x, self.sr = load_audio(path)
        self.c = np.concatenate([[0.0], np.cumsum(kweighted_power(x, self.sr))])
        self.pk = np.abs(x).max(axis=1)
        self.top = a2db(self.pk.max())
        self.I = measure(x, self.sr, tp=False)['I']

    def _ij(self, a, b):
        return (min(len(self.pk), max(0, int(round(v * self.sr)))) for v in (a, b))

    def at(self, a, b):
        i, j = self._ij(a, b)
        if j <= i:
            return -70.0
        return max(-70.0, -0.691 + 10 * math.log10(max((self.c[j] - self.c[i]) / (j - i), 1e-20)))

    def peak(self, a, b):
        i, j = self._ij(a, b)
        return a2db(self.pk[i:j].max()) if j > i else -120.0


class Picker(object):
    """Rotates through a kind's variants so repeated sounds are not identical."""

    def __init__(self, index, folder, base):
        self.files = {}
        for e in (index or {}).get('files', []):
            self.files.setdefault(e['kind'], []).append(e)
        self.folder, self.base, self.n = folder, base, {}

    def has(self, kind):
        return bool(self.files.get(kind))

    def pick(self, kind, want_len=None):
        lst = self.files.get(kind) or []
        if not lst:
            return None, None
        if want_len is not None:  # risers: the shortest at least as long as wanted, else the longest
            longer = sorted([e for e in lst if e['peak'] >= want_len - 0.02], key=lambda e: e['peak'])
            pool = [e for e in longer if abs(e['peak'] - longer[0]['peak']) < 0.05] if longer else \
                [max(lst, key=lambda e: e['peak'])]
        else:
            pool = lst
        i = self.n.get(kind, 0)
        self.n[kind] = i + 1
        e = pool[i % len(pool)]
        return rel(os.path.join(self.folder, e['file']), self.base), e


def propose(board, board_path, out_path, sfx_dir, density='normal', vo_path=None, music_path=None, target=-14.0):
    T = board.get('timing') or {}
    bdir = os.path.dirname(os.path.abspath(board_path))
    base = os.path.dirname(os.path.abspath(out_path))
    index = load_index(sfx_dir)
    pk = Picker(index, sfx_dir, base)
    fps = float(((board.get('brief') or {}).get('format') or {}).get('fps') or 30)
    g = grid(T)
    beat = 60.0 / g[0] if g else 0.5
    bpb = g[2] if g else 4
    space = {'sparse': 2.0, 'normal': 1.0, 'busy': 0.5}[density] * (beat * bpb if g else 2.0)
    shots = sorted([s for sc in board.get('scenes') or [] for s in sc.get('shots') or []], key=lambda s: s.get('from', 0))
    scene_of = {s.get('id'): sc for sc in board.get('scenes') or [] for s in sc.get('shots') or []}
    vo_lines = [(float(v['from']), float(v['to'])) for v in T.get('vo') or [] if 'from' in v and 'to' in v]
    cues, skipped = [], []
    if music_path:
        music_path = os.path.abspath(music_path)
    elif T.get('audio') and T.get('source') != 'voiceover':
        music_path = os.path.join(bdir, T['audio'])
    lv = Level(music_path) if music_path and os.path.isfile(music_path) else None
    if lv is not None and lv.I is None:
        lv = None

    def in_vo(t):
        return any(a - 0.1 <= t <= b + 0.1 for a, b in vo_lines)

    def gain_for(t, kind, e, adj):
        """Level-matched to the music around the cue, with a floor tied to the music's overall loudness (so a
        cue over a near-silent intro stays audible but modest), and its peak kept 3 dB under the music's own peak
        there (a hit stacked on the music's hit otherwise just feeds the limiter)."""
        if lv is None or e is None or 'loudness' not in e:
            return GAIN[kind] + adj
        if kind in ('riser', 'reverse'):
            ref = lv.at(t, t + 0.4)
        else:
            w0 = t - e['peak'] + e.get('loudAt', 0.0)
            ref = lv.at(w0, w0 + 0.4)
        # the floor only keeps a cue audible over near-silence; over a quiet intro it would make the cue
        # jump out (+6 LU over the music in the Relay test), so it sits well under the music's overall level
        floor = lv.I + (-30 if kind in ('tick', 'click') else -22)
        want = max(ref + REL[kind], floor) + adj
        g = want - e['loudness']
        mp = max(lv.peak(t - 0.05, t + 0.25), lv.top - 6.0)
        if mp > -60:
            g = min(g, mp - 3.0 - e.get('samplePeak', -3.0))
        return int(round(max(-40.0, min(6.0, g))))

    def add(t, kind, note, adj=0, shot=None, want_len=None, **extra):
        f, e = pk.pick(kind, want_len)
        c = {'at': fmt_at(t, T), 'sfx': kind, 'file': f, 'gain': gain_for(t, kind, e, adj), 'note': note}
        if shot:
            c['shot'] = shot
        if want_len is not None and e is not None and e['peak'] > want_len + 0.05:
            c['lead'] = round(want_len, 3)
        if vo_lines and in_vo(t) and kind not in ('riser', 'reverse'):
            c['gain'] -= 3
            c['note'] += '; 3 dB down under the voice'
        c.update(extra)
        c['_t'] = t
        cues.append(c)
        return c

    # 1. risers into sections with more energy (end on the section's downbeat)
    secs = T.get('sections') or []
    for i in range(1, len(secs)):
        a, b = secs[i - 1], secs[i]
        ea, eb = a.get('energy', 2), b.get('energy', 2)
        if eb <= ea or b.get('from') is None:
            continue
        t = float(b['from'])
        prev = t - float(a.get('from', 0))
        if eb - ea >= 2:
            prev_bars = prev / (beat * bpb) if g else prev / 2.0
            bars = 4 if prev_bars >= 8 else (2 if prev_bars >= 3 else 1)
            kind = 'riser' if pk.has('riser') else 'reverse'
            ln = bars * bpb * beat if g else min(4.0, prev / 2.0)
            size = ('a %d-bar' % bars) if g else ('a %.1f s' % ln)
            add(t, kind, 'into %s at %s: %s riser ending on its downbeat' % (b.get('name', 'the next section'), where(t, T) or '%.2f s' % t, size),
                want_len=ln if kind == 'riser' else None)
        else:
            add(t, 'reverse', 'into %s: a reverse swell ending on its downbeat (a smaller lift than a riser)' % b.get('name', 'the next section'))

    # 2. accents ("moments"): the music's big hits first, then the shots' visual hits, kept apart by `space`
    moments = []
    drops = {round(float(s['from']), 3) for s in secs if s.get('energy') == 3}
    hits = sorted(T.get('hits') or [], key=lambda h: -h.get('strength', 1))
    for h in hits:
        t, st, lab = float(h['t']), h.get('strength', 1), h.get('label', '')
        if lab in ('Stop', 'Cut to silence'):
            skipped.append((t, 'music hit "%s": left silent, the stop is the effect' % lab))
            continue
        if st < 3 and density != 'busy':
            skipped.append((t, 'music hit "%s" (strength %d): the music carries it' % (lab, st)))
            continue
        moments.append({'t': t, 'src': 'music', 'label': lab, 'strength': st, 'shots': [],
                        'drop': any(abs(t - d) < 0.05 for d in drops), 'biggest': 'biggest' in lab})
    cands = []
    for s in shots:
        lo, hi = float(s.get('from', 0)) - 2 * beat, float(s.get('to', 0)) + beat
        ts = hit_times(s.get('hit') or '', T, lo, hi)
        if not ts and s.get('hit'):
            ts = [float(s['from'])]
        for j, t in enumerate(ts):
            if j > 0 and density != 'busy':
                skipped.append((t, '%s: a secondary moment in the same shot' % s['id']))
                continue
            ph = ((t - g[1]) / beat) % bpb if g else 0.5
            on_one = ph < 0.05 or ph > bpb - 0.05
            cands.append({'t': t, 'shot': s, 'prio': 0 if on_one else 1, 'text': ' '.join([s.get('hit') or '', s.get('motion') or ''])})
    for c in sorted(cands, key=lambda c: (c['prio'], c['t'])):
        t = c['t']
        near = [m for m in moments if abs(m['t'] - t) <= beat * 1.01]
        if near:
            near[0]['shots'].append(c['shot']['id'])
            continue
        clash = [m for m in moments if abs(m['t'] - t) < space - beat * 0.25]
        if clash:
            skipped.append((t, '%s hit: within %.1f s of the accent at %s' % (c['shot']['id'], abs(clash[0]['t'] - t), where(clash[0]['t'], T) or '%.2f s' % clash[0]['t'])))
            continue
        moments.append({'t': t, 'src': 'shot', 'shot': c['shot'], 'kind': accent_kind(c['text']), 'shots': [c['shot']['id']],
                        'offbeat': c['prio'] == 1})
    shimmer_used = False
    for m in sorted(moments, key=lambda m: m['t']):
        t = m['t']
        at = where(t, T) or '%.2f s' % t
        with_shots = (' (%s lands on it)' % ', '.join(m['shots'])) if m['shots'] else ''
        if m['src'] == 'music':
            if m['drop']:
                add(t, 'hit', '%s at %s: impact on the drop%s' % (m['label'], at, with_shots))
                add(t, 'boom', 'sub drop under the %s impact: the arrival you feel' % m['label'])
            elif m['biggest']:
                add(t, 'hit', 'the biggest hit at %s%s: the strongest impact of the film' % (at, with_shots), adj=2)
                add(t, 'boom', 'sub under the biggest hit')
            else:
                add(t, 'hit', '%s at %s%s: impact on the music\'s hit' % (m['label'] or 'hit', at, with_shots), adj=-2)
            reveal = [sid for sid in m['shots'] if re.search(r'reveal|logo|title', ' '.join(
                [scene_of.get(sid, {}).get('title', ''), next((s.get('picture', '') for s in shots if s.get('id') == sid), '')]), re.I)]
            if reveal and not shimmer_used and pk.has('shimmer'):
                add(t, 'shimmer', 'sparkle on the reveal (%s)' % reveal[0], shot=reveal[0])
                shimmer_used = True
        else:
            s = m['shot']
            kind = m['kind'] if pk.has(m['kind']) else 'pop'
            why = {'pop': 'a pop as it lands', 'glitch': 'a glitch for the misregistration snap',
                   'hit': 'a small impact for the strike', 'shimmer': 'a sparkle as it appears'}[kind]
            adj = -(2 if m.get('offbeat') else 0) - (3 if kind == 'hit' else 0)
            add(t, kind, '%s at %s: %s ("%s")' % (s['id'], at, why, (s.get('hit') or '').strip()[:60]), adj=adj, shot=s['id'])

    # 3. whooshes on named transitions, peaking on the cut frame
    last_w = -1e9
    for i, s in enumerate(shots[:-1]):
        tr = s.get('transition') or ''
        m = TRANS_RE.search(tr)
        if not m:
            continue
        nxt = shots[i + 1]
        t = round(float(nxt['from']) * fps) / fps
        word = m.group(1).lower()
        kind = 'swish' if word in ('whip', 'swish', 'swipe', 'flick') and pk.has('swish') else 'whoosh'
        if t - last_w < beat:
            skipped.append((t, 'whoosh into %s: too close to the previous one' % nxt['id']))
            continue
        last_w = t
        add(t, kind, 'into %s, the %s: peaks on the cut frame %d' % (nxt['id'], word, int(round(t * fps))), shot=nxt['id'])

    # 4. soft ticks on type-ons, sparingly (at most three shots, six ticks each)
    typed = 0
    for s in shots:
        if not TYPE_RE.search(' '.join([s.get('motion') or '', s.get('picture') or ''])):
            continue
        t0 = float(s.get('from', 0))
        if typed >= 3 or density == 'sparse':
            skipped.append((t0, '%s type-on: ticks kept to a few shots' % s['id']))
            continue
        if g:
            k = math.ceil((t0 - g[1]) / (beat / 4) - 1e-6)
            t0 = g[1] + k * beat / 4
        chars = len(''.join(s.get('text') or []))
        n = max(2, min(6, chars // 3))
        step = beat / 4 if g else 2.0 / fps
        ticks = [t0 + j * step for j in range(n)]
        if vo_lines and any(in_vo(t) for t in ticks):
            skipped.append((t0, '%s type-on: under a voice line, left quiet for the words' % s['id']))
            continue
        if any(abs(c['_t'] - ticks[0]) < step / 2 and c.get('shot') == s['id'] for c in cues):
            ticks = ticks[1:]                       # the shot's accent already marks the first letter
        for j, t in enumerate(ticks):
            add(t, 'tick' if j % 3 != 2 or not pk.has('click') else 'click',
                '%s type-on: soft tick %d of %d' % (s['id'], j + 1, len(ticks)), adj=-(j % 2) * 2, shot=s['id'])
        typed += 1

    cues.sort(key=lambda c: (c['_t'], c['sfx']))
    for c in cues:
        c.pop('_t')
    music = rel(music_path, base) if music_path else None
    vo = None
    if vo_path:
        vo = rel(vo_path, base)
    elif T.get('source') == 'voiceover' and T.get('audio'):
        vo = rel(os.path.join(bdir, T['audio']), base)
    elif T.get('vo') and os.path.isfile(os.path.join(bdir, 'vo', 'vo.wav')):
        vo = rel(os.path.join(bdir, 'vo', 'vo.wav'), base)
    doc = {'draft': True,
           'note': 'Draft sound design proposed by sound.py cues from the storyboard. Edit freely: remove what '
                   'crowds the picture, move cues, change gains. Synthesized SFX are stand-ins for licensed sound.',
           'board': rel(board_path, base), 'music': music, 'vo': vo, 'library': rel(sfx_dir, base),
           'duck': dict(DEFAULT_DUCK), 'target': target, 'tp': -1.0,
           'duration': T.get('duration'), 'musicGain': 0, 'voGain': 0, 'sfxGain': 0, 'cues': cues}
    return doc, sorted(skipped)


# ---------------------------------------------------------------- mix

def duck_curve(key, sr, depth_db, attack, release, hold=0.15, frame=0.01):
    """Music gain (linear, per sample) that dips by depth_db while the key (the voice) is active. Activity: 10 ms
    RMS above max(-50 dBFS, the key's loud level - 30 dB); it starts 2 x attack early (the music is down when
    the word begins), holds 150 ms between words, and moves with one-pole attack/release smoothing in dB."""
    n = len(key)
    hop = int(frame * sr)
    nf = -(-n // hop)
    k = np.concatenate([key, np.zeros(nf * hop - n)]).reshape(nf, hop)
    lev = 10 * np.log10((k * k).mean(axis=1) + 1e-12)
    loud = lev[lev > -80]
    if not len(loud):
        return np.ones(n), 0, 0.0
    act = lev > max(-50.0, float(np.percentile(loud, 95)) - 30.0)
    pre, post = int(round(2 * attack / frame)), int(round(hold / frame))
    c = np.concatenate([[0], np.cumsum(act)])
    i = np.arange(nf)
    act2 = (c[np.minimum(nf, i + pre + 1)] - c[np.maximum(0, i - post)]) > 0
    tgt = np.where(act2, float(depth_db), 0.0)
    aA, aR = 1 - math.exp(-frame / max(attack, 1e-3)), 1 - math.exp(-frame / max(release, 1e-3))
    gd = np.empty(nf)
    cur = 0.0
    for j, v in enumerate(tgt.tolist()):
        cur += (v - cur) * (aA if v < cur else aR)
        gd[j] = cur
    regions = int(np.sum(act2[1:] & ~act2[:-1]) + (1 if act2[0] else 0))
    g = np.interp(np.arange(n), (np.arange(nf) + 0.5) * hop, gd)
    return 10 ** (g / 20.0), regions, float(act2.mean() * nf * frame)


def place(bus, x, start):
    """Add x (n, 2) into bus starting at sample `start` (may be negative or run past the end)."""
    a, b = max(0, start), min(len(bus), start + len(x))
    if b > a:
        bus[a:b] += x[a - start:b - start]


def cue_vs_music(cue, start, music_p, sr):
    """Loudest 400 ms of the cue alone vs the (ducked) music in the same window, in LU."""
    p = kweighted_power(cue, sr)
    if len(p) < int(0.4 * sr):
        p = np.concatenate([p, np.zeros(int(0.4 * sr) - len(p))])
    lk = block_loudness(p, sr, 0.4, 0.05)
    j = int(np.argmax(lk))
    a = start + int(round(j * 0.05 * sr))
    b = a + int(0.4 * sr)
    if music_p is None or b <= 0 or a >= len(music_p):
        return float(lk[j]), None
    seg = music_p[max(0, a):min(len(music_p), b)]
    lm = -0.691 + 10 * math.log10(max(seg.sum() / (0.4 * sr), 1e-20))
    return float(lk[j]), float(lk[j] - lm)


def do_mix(a):
    path = a.sound
    with open(path, 'r', encoding='utf-8') as f:
        S = json.load(f)
    base = os.path.dirname(os.path.abspath(path))
    T = S.get('timing')
    if not T and S.get('board'):
        T = M.load_timing(os.path.join(base, S['board']))
    T = T or {}
    target = a.target if a.target is not None else float(S.get('target', -14))
    tp = a.tp if a.tp is not None else float(S.get('tp', -1))
    duck = dict(DEFAULT_DUCK)
    duck.update(S.get('duck') or {})
    music = vo = None
    if S.get('music'):
        music, _ = load_audio(os.path.join(base, S['music']), SR, 2)
        music = music * db2a(float(S.get('musicGain', 0)))
        ms = int(round(float(S.get('musicStart', 0)) * SR))
        music = np.concatenate([np.zeros((ms, 2)), music]) if ms > 0 else music[-ms:]
    if S.get('vo'):
        vo, _ = load_audio(os.path.join(base, S['vo']), SR, 2)
        vo = vo * db2a(float(S.get('voGain', 0)))
    dur = a.duration or S.get('duration') or T.get('duration')
    if not dur:
        dur = max([len(x) / float(SR) for x in (music, vo) if x is not None] or [0])
    if not dur:
        fail('no duration: give --duration, "duration" in sound.json, a board with timing.duration, or music')
    n = int(round(float(dur) * SR))

    def fit(x):
        if x is None:
            return None
        return x[:n] if len(x) >= n else np.concatenate([x, np.zeros((n - len(x), 2))])
    music, vo = fit(music), fit(vo)
    lib = os.path.join(base, S['library']) if S.get('library') else None
    pick = Picker(load_index(lib) if lib else None, lib or base, base)
    sfx = np.zeros((n, 2))
    placed, problems, cache = [], [], {}
    for i, c in enumerate(S.get('cues') or []):
        try:
            t = resolve_at(c.get('at'), T)
        except ValueError as e:
            problems.append('cue %d: %s' % (i + 1, e))
            continue
        fpath = c.get('file')
        if not fpath and c.get('sfx'):
            fpath, _ = pick.pick(ALIASES.get(c['sfx'], c['sfx']))
        if not fpath:
            problems.append('cue %d (%s at %s): no file' % (i + 1, c.get('sfx'), c.get('at')))
            continue
        full = os.path.join(base, fpath)
        if full not in cache:
            if not os.path.isfile(full):
                problems.append('cue %d: file not found: %s' % (i + 1, fpath))
                continue
            x, _ = load_audio(full, SR, 2)
            peak = c.get('peak')
            if peak is None:
                ent = next((e for e in (load_index(os.path.dirname(full)) or {}).get('files', [])
                            if e['file'] == os.path.basename(full)), None)
                peak = ent['peak'] if ent else None
            if peak is None:  # an outside file: its loudest moment
                tt, ev = rms_env(x, SR, 0.01)
                peak = float(tt[int(np.argmax(ev))])
            cache[full] = (x, float(peak))
        x, peak = cache[full]
        if c.get('peak') is not None:
            peak = float(c['peak'])
        x = x * db2a(float(c.get('gain', 0)))
        if c.get('pan'):
            p = float(c['pan'])
            x = x * np.array([math.sqrt(2) * math.cos((p + 1) * math.pi / 4), math.sqrt(2) * math.sin((p + 1) * math.pi / 4)])
        if c.get('lead') is not None and peak > float(c['lead']):
            cut = int(round((peak - float(c['lead'])) * SR))
            x = fades(x[cut:].copy(), SR, 0.03, 0.0001)
            peak -= cut / float(SR)
        start = int(round(t * SR)) - int(round(peak * SR))
        if t < 0 or t > n / float(SR):
            problems.append('cue %d (%s at %s = %.3f s) is outside the film (0-%.2f s)' % (i + 1, c.get('sfx'), c.get('at'), t, n / float(SR)))
        if start < 0:
            x = fades(x[-start:].copy(), SR, 0.01, 0.0001)
            start = 0
        place(sfx, x, start)
        placed.append({'i': i + 1, 't': t, 'at': c.get('at'), 'sfx': c.get('sfx') or '', 'file': fpath,
                       'gain': float(c.get('gain', 0)), 'note': c.get('note', ''), 'start': start, 'x': x,
                       'peak': peak})
    sfx *= db2a(float(S.get('sfxGain', 0)))
    duck_info = 'none (no voice)'
    if music is not None and (vo is not None or duck.get('sfx')):
        key = np.zeros(n)
        if vo is not None:
            key += vo.mean(axis=1)
        if duck.get('sfx'):
            key += sfx.mean(axis=1)
        g, regions, secs = duck_curve(key, SR, float(duck['db']), float(duck['attack']), float(duck['release']))
        music = music * g[:, None]
        duck_info = '%d regions, %.1f s under the %s at %+.0f dB (attack %.2f s, release %.2f s)' % (
            regions, secs, 'voice and SFX' if duck.get('sfx') and vo is not None else ('SFX' if vo is None else 'voice'),
            float(duck['db']), float(duck['attack']), float(duck['release']))
    mix = sfx.copy()
    if music is not None:
        mix += music
    if vo is not None:
        mix += vo
    mix = filt(mix, [rbj('hp', 20.0, SR)])      # no DC or sub-sonic rumble from any source (draft voices carry DC)
    mix = fades(mix, SR, 0.0005, 0.01)
    y, info = master(mix, SR, target, tp)
    write_wav(a.out, y, SR, a.bits)
    gain = db2a(info['gain'])
    mp = kweighted_power(music * gain, SR) if music is not None else None

    print('%s  %.3f s  48 kHz stereo %d-bit' % (a.out, n / float(SR), a.bits))
    for lab, k in (('music', 'music'), ('voice', 'vo')):
        if S.get(k):
            print('%-6s %s' % (lab, S[k]))
    if not placed:
        print('no cues')
    else:
        print('cues (each peak placed on its time):')
    rows = []
    for p in placed:
        lk, vs = cue_vs_music(p['x'] * gain, p['start'], mp, SR)
        rows.append({'at': p['at'], 't': round(p['t'], 4), 'barbeat': where(p['t'], T), 'sfx': p['sfx'], 'file': p['file'],
                     'gain': p['gain'], 'start': round(p['start'] / float(SR), 4), 'peak': round(p['peak'], 4),
                     'loudness': round(lk, 1), 'vsMusic': None if vs is None else round(vs, 1), 'note': p['note']})
        print('  %8.3f s  %-9s %-8s %-24s %+4.0f dB  M %5.1f LUFS %s  %s' % (
            p['t'], where(p['t'], T), p['sfx'], p['file'][-24:], p['gain'], lk,
            ('%+5.1f LU vs music' % vs) if vs is not None else ' ' * 17, p['note'][:60]))
    m, m0 = info['m'], info['m0']
    if vo is not None and music is not None:
        # while the voice speaks: its loudness over the (ducked) music and the SFX under it
        pv = kweighted_power(vo, SR)
        hop = int(0.4 * SR)
        k = n // hop
        blk = pv[:k * hop].reshape(k, hop).mean(axis=1)
        talk = np.repeat(blk > blk.max() * 10 ** (-2.5), hop)
        if talk.any():
            under = kweighted_power(music + sfx, SR)[:k * hop]
            lvo = 10 * math.log10(pv[:k * hop][talk].mean() + 1e-20)
            lun = 10 * math.log10(under[talk].mean() + 1e-20)
            duck_info += '; while the voice speaks it sits %+.1f LU over the music and SFX under it' % (lvo - lun)
    print('ducking: ' + duck_info)
    print('loudness: before %s LUFS, gain %+.1f dB, limiter max %.1f dB gain reduction (%.1f%% of the time over 1 dB)'
          % (fmt_lufs(m0['I']).strip(), info['gain'], max(0.0, info['gr_max']), 100 * info['gr_time']))
    print('final: %s LUFS integrated (target %.1f), LRA %s LU, true peak %.2f dBTP (ceiling %.1f), sample peak %.2f dBFS'
          % (fmt_lufs(m['I']).strip(), target, fmt_lufs(m['LRA']).strip(), m['tp'], tp, m['spk']))
    if info['gr_max'] > 6:
        print('NOTE: the limiter takes up to %.0f dB off the loudest peaks (the sources are very dynamic). Fine for a '
              'review cut; for a final master compress the music first, or aim lower (about %.0f LUFS keeps the limiter '
              'near 4 dB).' % (info['gr_max'], target - (info['gr_max'] - 4)))
    if a.stems:
        stem = os.path.splitext(a.out)[0]
        for name, x in (('sfx', sfx), ('music', music), ('vo', vo)):
            if x is not None:
                write_wav('%s_%s.wav' % (stem, name), x * gain, SR, a.bits)
        print('stems: %s_{sfx,music,vo}.wav at the mix gain, before the limiter' % os.path.basename(stem))
    for p in problems:
        print('PROBLEM: ' + p)
    ok = m['I'] is not None and abs(m['I'] - target) <= 0.5 and m['tp'] <= tp + 0.05 and not problems
    if a.json:
        M.write_json(a.json, {'out': a.out.replace('\\', '/'), 'duration': n / float(SR), 'cues': rows, 'ducking': duck_info,
                              'gain': round(info['gain'], 2), 'limiterMax': round(info['gr_max'], 2),
                              'integrated': m['I'], 'lra': m['LRA'], 'truePeak': m['tp'], 'samplePeak': m['spk'],
                              'target': target, 'tp': tp, 'problems': problems, 'ok': ok})
    return 0 if ok else 1


# ---------------------------------------------------------------- bed (procedural draft music)

NOTE = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
SEC_ENERGY = {'intro': 1, 'break': 1, 'breakdown': 1, 'outro': 1, 'verse': 2, 'build': 2, 'pre': 2,
              'drop': 3, 'chorus': 3, 'peak': 3, 'hook': 3}


def parse_key(key, minor):
    m = re.match(r'^\s*([A-Ga-g])([#b]?)(m|min|minor|maj|major)?\s*$', key or 'A')
    if not m:
        fail('cannot read --key %r (e.g. A, F#, Bb, Am)' % key)
    pc = (NOTE[m.group(1).upper()] + {'#': 1, 'b': -1, '': 0}[m.group(2)]) % 12
    if m.group(3):
        minor = m.group(3).startswith('m') and not m.group(3).startswith('maj')
    return pc, minor


def parse_sections(spec, bars):
    if not spec:
        if bars >= 12:
            q = bars // 4
            spec = 'intro:%d,build:%d,drop:%d' % (q, q, bars - 2 * q)
        elif bars >= 6:
            spec = 'intro:%d,drop:%d' % (bars // 2, bars - bars // 2)
        else:
            spec = 'drop:%d' % bars
    out = []
    for part in spec.split(','):
        bits = [b.strip() for b in part.split(':')]
        if len(bits) < 2 or not bits[1].isdigit():
            fail('cannot read section %r (name:bars or name:bars:energy)' % part)
        name = bits[0].lower()
        energy = int(bits[2]) if len(bits) > 2 and bits[2] else SEC_ENERGY.get(re.sub(r'\d+$', '', name), 2)
        out.append({'name': name, 'bars': int(bits[1]), 'energy': max(1, min(3, energy))})
    total = sum(s['bars'] for s in out)
    if total != bars:
        fail('--sections add up to %d bars, --bars is %d' % (total, bars))
    return out


def midi_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12.0)


def wavetable(f, n, sr, fc, ph0=0.0, size=4096):
    """A band-limited saw at constant frequency f through a gentle low-pass at fc (wavetable, no aliasing)."""
    K = int(min(size // 2 - 1, (sr * 0.45) // f))
    k = np.arange(1, K + 1)
    spec = np.zeros(size // 2 + 1, complex)
    spec[1:K + 1] = -1j * (1.0 / k) * lowpass_mag(k * f, fc, 2)
    table = np.fft.irfft(spec, size)
    table /= np.abs(table).max() + 1e-12
    ph = (ph0 + f * np.arange(n) / sr) % 1.0 * size
    i = ph.astype(int)
    fr = ph - i
    return table[i] * (1 - fr) + table[(i + 1) % size] * fr


def env_adsr(n, sr, a, d, s, r_start, r):
    t = _t(n, sr)
    e = np.where(t < a, t / max(a, 1e-4), s + (1 - s) * np.exp(-(t - a) / max(d, 1e-4)))
    rel_ = np.clip(1 - (t - r_start) / max(r, 1e-4), 0, 1)
    return e * np.where(t > r_start, rel_, 1.0)


def bed(a):
    sr = SR
    rng = np.random.default_rng(a.seed)
    bpm = float(a.bpm)
    beat = 60.0 / bpm
    barlen = 4 * beat
    secs = parse_sections(a.sections, a.bars)
    pc, minor = parse_key(a.key, not a.major)
    scale = [0, 2, 3, 5, 7, 8, 10] if minor else [0, 2, 4, 5, 7, 9, 11]
    prog = [0, 5, 2, 6] if minor else [0, 4, 5, 3]                    # i VI III VII  /  I V vi IV
    total_bars = a.bars + 1                                           # + one bar for the final hit's ring-out
    n = int(round(total_bars * barlen * sr))
    mood = a.mood

    def chord(bar_i):
        d = prog[bar_i % 4]
        return [scale[(d + j) % 7] + 12 * ((d + j) // 7) for j in (0, 2, 4)]

    # one-shot drum sounds (a few variants each, chosen round-robin)
    def kick():
        m = int(0.5 * sr)
        t = _t(m, sr)
        f = 48 + 110 * np.exp(-t / 0.028)
        s = _tone(f, sr) * np.exp(-t / 0.32) * (1 - np.exp(-t / 0.0007))
        s += 0.15 * stft_noise(m, sr, rng, lambda _, fr: highpass_mag(fr, 2000), N=256) * np.exp(-t / 0.003)
        return fades(np.tanh(1.4 * s) / math.tanh(1.4), sr, 0.0003, 0.05)

    def clap():
        m = int(0.4 * sr)
        t = _t(m, sr)
        nz = stft_noise(m, sr, rng, lambda _, fr: logband(fr, 1600, 0.9) + 0.3 * highpass_mag(fr, 5000), N=256)
        e = np.zeros(m)
        for d in (0.0, 0.009, 0.019):
            e += (t >= d) * np.exp(-np.maximum(t - d, 0) / 0.006)
        e += (t >= 0.028) * 0.7 * np.exp(-np.maximum(t - 0.028, 0) / 0.11)
        return fades(nz * e * 0.5, sr, 0.0003, 0.05)

    def snare():
        m = int(0.3 * sr)
        t = _t(m, sr)
        s = 0.5 * stft_noise(m, sr, rng, lambda _, fr: logband(fr, 3500, 1.2), N=256) * np.exp(-t / 0.12)
        s += 0.5 * np.sin(2 * np.pi * 185 * t) * np.exp(-t / 0.05)
        return fades(s, sr, 0.0003, 0.04)

    def hat(open_=False):
        m = int((0.45 if open_ else 0.09) * sr)
        t = _t(m, sr)
        s = stft_noise(m, sr, rng, lambda _, fr: highpass_mag(fr, 7000, 3) * lowpass_mag(fr, 16000), N=256)
        return fades(0.4 * s * np.exp(-t / (0.2 if open_ else 0.03)), sr, 0.0003, 0.03)

    def crash():
        m = int(3.0 * sr)
        t = _t(m, sr)
        sh = lambda _, fr: logband(fr, 6000, 1.4) + 0.3 * highpass_mag(fr, 9000)  # noqa: E731
        s = np.stack([stft_noise(m, sr, rng, sh), stft_noise(m, sr, rng, sh)], 1) * (np.exp(-t / 1.4) * (1 - np.exp(-t / 0.002)))[:, None]
        return fades(0.35 * s, sr, 0.0003, 0.3)

    K = [kick() for _ in range(2)]
    KF = filt(K[1], [rbj('hp', 160.0, sr), rbj('hp', 160.0, sr)])   # the build's kick: no low end yet
    CL = [clap() for _ in range(3)]
    SN = [snare() for _ in range(3)]
    HC = [hat() for _ in range(4)]
    HO = [hat(True) for _ in range(2)]
    CR = crash()

    drums = np.zeros((n, 2))
    bass = np.zeros(n)
    pad = np.zeros((n, 2))
    arp = np.zeros((n, 2))
    fx = np.zeros((n, 2))
    kicks = []

    def hit(bus, s, t, g=1.0, p=0.0):
        x = s if s.ndim == 2 else pan2(s, p)
        place(bus, x * g, int(round(t * sr)))

    bar0 = 0
    sec_info, hits, drop_no = [], [], 0
    for si, s in enumerate(secs):
        e = s['energy']
        nxt = secs[si + 1] if si + 1 < len(secs) else None
        into_drop = nxt is not None and nxt['energy'] == 3 and e < 3
        lift = nxt is not None and nxt['energy'] > e and not into_drop
        build = e == 2 and into_drop             # a build holds back the low end so the drop lands
        parts = []
        for b in range(s['bars']):
            bi = bar0 + b
            tb = bi * barlen
            last_bar = b == s['bars'] - 1
            for q in range(16):                                    # sixteenth steps
                t = tb + q * beat / 4
                on_beat, off8 = q % 4 == 0, q % 4 == 2
                # kick
                if e == 3 and on_beat and (mood != 'ambient' or q in (0, 8)):
                    hit(drums, K[0], t, 0.95)
                    kicks.append(t)
                elif e == 2 and on_beat and (mood != 'ambient' or q == 0) and not (last_bar and into_drop and q >= 8):
                    hit(drums, KF if build else K[1], t, 0.6 if build else 0.75)
                    if not build:
                        kicks.append(t)
                # clap / snare
                if e == 3 and ((mood != 'ambient' and q in (4, 12)) or (mood == 'ambient' and q == 8)):
                    hit(drums, CL[(bi + q) % 3], t, 0.55)
                if e == 2 and last_bar and into_drop:              # the roll into the drop
                    if (q % 2 == 0) or q >= 8:
                        hit(drums, SN[q % 3], t, 0.12 + 0.4 * q / 15.0)
                # hats
                if mood != 'ambient' or e >= 2:
                    if e == 1 and off8:
                        hit(drums, HC[q % 4], t, 0.18, 0.25)
                    elif e == 2 and (q % 2 == 0 or mood == 'drive'):
                        hit(drums, HC[q % 4], t, (0.1 + 0.1 * (b + q / 16.0) / s['bars']) * (1.3 if off8 else 1.0), 0.25)
                    elif e == 3:
                        if off8 and mood == 'pulse':
                            hit(drums, HO[q % 2], t, 0.22, -0.2)
                        elif q % 2 == 0 or mood == 'drive':
                            hit(drums, HC[q % 4], t, 0.16 * (1.4 if off8 else 1.0), 0.25)
            # bass: the drop's groove; half notes in a section that is not building
            ch = chord(bi)
            root = 33 + ((pc + ch[0]) % 12)                         # A1 .. G#2
            if root > 40:
                root -= 12
            if e == 3 or (e == 2 and not build):
                steps = {'pulse': [2, 6, 10, 14], 'drive': list(range(16)), 'ambient': [0]}[mood] if e == 3 else [0, 8]
                ln = {'pulse': beat / 2 * 0.85, 'drive': beat / 4 * 0.8, 'ambient': barlen * 0.95}[mood] if e == 3 else beat * 1.9
                for q in steps:
                    m_ = int(ln * sr) + int(0.02 * sr)
                    f = midi_hz(root)
                    v = wavetable(f, m_, sr, 380 if e == 3 else 250) * 0.6 + np.sin(2 * np.pi * f * _t(m_, sr))
                    v *= env_adsr(m_, sr, 0.004, 0.08, 0.7, ln, 0.015) * (0.7 if e == 2 else 1.0)
                    place(bass[:, None], v[:, None], int(round((tb + q * beat / 4) * sr)))
            # pad: the chord, three detuned voices per note, a slow attack and a tail into the next chord
            m_ = int((barlen + 0.6) * sr)
            env = env_adsr(m_, sr, 0.25 if b or si else 0.8, 0.5, 0.85, barlen, 0.6)
            for j, iv in enumerate(ch):
                f = midi_hz(57 + ((pc + iv) % 12) + (12 if j == 0 and (pc + iv) % 12 < 3 else 0))
                for dc, pp in ((-9, -0.6), (0, 0.0), (9, 0.6)):
                    v = wavetable(f * 2 ** (dc / 1200.0), m_, sr, 6000, ph0=rng.random()) * env * (0.15 if e == 3 else 0.12)
                    place(pad, pan2(v, pp), int(round(tb * sr)))
            # pluck arpeggio
            if (e >= 2 and mood != 'ambient') or e == 3 or (e == 1 and mood == 'drive'):
                every = 2 if (mood == 'drive' or e == 3) and mood != 'ambient' else 4
                pat = [0, 1, 2, 1, 2, 0, 1, 2]
                for k_, q in enumerate(range(0, 16, every)):
                    iv = ch[pat[k_ % len(pat)]] + (12 if k_ % 4 == 3 else 0)
                    f = midi_hz(69 + ((pc + iv) % 12) + (12 if (k_ % 8) >= 6 else 0))
                    m_ = int(0.45 * sr)
                    t = _t(m_, sr)
                    v = np.zeros(m_)
                    for h in range(1, 11):
                        if h * f > 16000:
                            break
                        v += np.sin(2 * np.pi * h * f * t) * np.exp(-t * (6 + 4 * h)) / h
                    v *= (1 - np.exp(-t / 0.002)) * (0.13 if e == 3 else 0.08) * (0.6 if e == 1 else 1.0)
                    place(arp, pan2(v, 0.35 if k_ % 2 else -0.35), int(round((tb + q * beat / 4) * sr)))
        # what plays, for the section note on the board
        if e == 3:
            parts.append({'pulse': 'four-on-the-floor kick, claps, open hats, offbeat bass, pad and plucks',
                          'drive': 'kick, claps, sixteenth hats and rolling bass, pad and plucks',
                          'ambient': 'half-time kick and clap, long bass notes, bright pad and plucks'}[mood])
        elif build:
            parts.append('filtered kick, rising hats' + (' and plucks' if mood != 'ambient' else '') + ', no bass')
        elif e == 2:
            parts.append('kick, hats and half-note bass, pad' + (' and plucks' if mood != 'ambient' else ''))
        else:
            parts.append('pad' + (' and offbeat hats' if mood != 'ambient' else '')
                         + (' and plucks' if mood == 'drive' else '') + ', no kick or bass')
        start_t = bar0 * barlen
        end_t = (bar0 + s['bars']) * barlen
        if e == 3:
            drop_no += 1
            name = 'Drop %d' % drop_no
            hit(fx, CR, start_t, 0.8)
            bx, _, _ = sfx_boom(np.random.default_rng([a.seed, 7, si]), sr)
            hit(fx, finish(bx, sr, -3, 0.001, 0.4), start_t - 0.002, 0.35)
            parts.append('crash and sub drop on its downbeat')
            for ph in range(8, s['bars'], 8):
                hit(fx, CR, start_t + ph * barlen, 0.55)
                hits.append({'t': round(start_t + ph * barlen, 3), 'label': 'Phrase (crash)', 'strength': 2})
        else:
            name = {'intro': 'Intro', 'build': 'Build', 'break': 'Breakdown', 'breakdown': 'Breakdown',
                    'verse': 'Verse-like', 'outro': 'Outro'}.get(re.sub(r'\d+$', '', s['name']), s['name'].capitalize())
        if into_drop:                                              # a riser over the section's last bars
            rb = min(4, s['bars'], 2 if s['bars'] < 4 else 4)
            rx, rpk, meta = sfx_riser(np.random.default_rng([a.seed, 11, si]), sr, bars=rb, bpm=bpm)
            rx = finish(rx, sr, -3, 0.02, 0.003)
            place(fx, rx * 0.22, int(round(end_t * sr)) - len(rx))
            parts.append('a %d-bar riser%s into the drop' % (rb, ' and a snare roll' if e == 2 else ''))
        elif lift:                                                 # a smaller lift: a reverse swell into the next part
            rx, rpk, meta = sfx_reverse(np.random.default_rng([a.seed, 13, si]), sr)
            rx = finish(rx, sr, -3, 0.03, 0.003)
            place(fx, rx * 0.25, int(round(end_t * sr)) - len(rx))
            parts.append('a reverse swell into the next section')
        sec_info.append({'name': name, 'from': round(start_t, 3), 'to': round(end_t, 3), 'energy': e,
                         'bars': [bar0 + 1, bar0 + s['bars']], 'note': ', '.join(parts)})
        if si > 0:
            hits.append({'t': round(start_t, 3), 'label': name, 'strength': 3 if e == 3 else 2})
        bar0 += s['bars']
    # the ending: the tonic chord ringing out over one more bar; after a loud last section with a kick and a
    # crash (a button), after a quiet one on its own
    t_end = a.bars * barlen
    loud_end = secs[-1]['energy'] >= 2
    if loud_end:
        hit(drums, K[0], t_end, 0.95)
        kicks.append(t_end)
        hit(fx, CR, t_end, 0.7)
    m_ = int(barlen * sr)
    env = env_adsr(m_, sr, 0.005, 0.6, 0.5, barlen * 0.3, barlen * 0.7)
    for j, iv in enumerate([scale[0], scale[2], scale[4]]):
        f = midi_hz(57 + ((pc + iv) % 12))
        for dc, pp in ((-9, -0.6), (0, 0.0), (9, 0.6)):
            place(pad, pan2(wavetable(f * 2 ** (dc / 1200.0), m_, sr, 6000, ph0=rng.random()) * env * 0.12, pp), int(round(t_end * sr)))
    rootf = midi_hz(33 + pc if 33 + pc <= 40 else 21 + pc)
    bv = np.sin(2 * np.pi * rootf * _t(m_, sr)) * env_adsr(m_, sr, 0.004, 0.3, 0.6, barlen * 0.2, barlen * 0.75)
    place(bass[:, None], bv[:, None], int(round(t_end * sr)))
    hits.append({'t': round(t_end, 3), 'label': 'Ending hit' if loud_end else 'Last chord', 'strength': 2 if loud_end else 1})

    # pad brightness follows the energy: dark intro, opening through the build, bright drop
    def cutoff(tt):
        fcs = np.full(np.shape(tt), 2000.0)
        for s_ in sec_info:
            a_, b_ = s_['from'], s_['to']
            m = (tt >= a_) & (tt < b_)
            if s_['energy'] == 1:
                fcs = np.where(m, 700.0, fcs)
            elif s_['energy'] == 2:
                fcs = np.where(m, 900.0 * (4.0 ** ((tt - a_) / max(b_ - a_, 1e-6))), fcs)
            else:
                fcs = np.where(m, 3500.0, fcs)
        return fcs
    pad = stft_filter(pad, sr, lambda tt, f: lowpass_mag(f, cutoff(tt), 2))
    # sidechain pump: bass (and the pad in the drops) duck under each kick
    tt = _t(n, sr)
    sc = np.ones(n)
    for k_ in kicks:
        i0 = int(round(k_ * sr))
        m_ = min(n - i0, int(0.3 * sr))
        if m_ > 0:
            d = 1 - 0.7 * np.exp(-np.arange(m_) / (0.07 * sr)) * (1 - np.exp(-np.arange(m_) / (0.004 * sr)))
            sc[i0:i0 + m_] = np.minimum(sc[i0:i0 + m_], d)
    bass = filt(bass * sc, [rbj('lp', 900, sr), rbj('hp', 30, sr)])
    drop_mask = np.zeros(n, bool)
    for s_ in sec_info:
        if s_['energy'] == 3:
            drop_mask[int(s_['from'] * sr):int(s_['to'] * sr)] = True
    pad = pad * np.where(drop_mask, 0.6 + 0.4 * sc, 1.0)[:, None]
    # a dotted-eighth echo on the plucks
    d = int(round(0.75 * beat * sr))
    echo = np.zeros_like(arp)
    for i in range(1, 4):
        sh = arp[:-d * i] * (0.35 ** i)
        echo[d * i:] += sh[:, ::-1] if i % 2 else sh
    arp = arp + filt(echo, [rbj('lp', 5000, sr)])
    mix = drums + pan2(bass * 0.5, 0.0) + pad * 0.9 + arp + fx
    mix = filt(mix, [rbj('hp', 25, sr)])
    mix = fades(mix, sr, 0.002, 0.3)
    y, info = master(mix, sr, a.target, a.tp)
    write_wav(a.out, y, sr, 24)

    # the timing object, in analyze_audio.py's shape
    tdir = os.path.dirname(os.path.abspath(a.out))
    tpath = a.timing or os.path.splitext(a.out)[0] + '.timing.json'
    sections = [{'name': s['name'], 'from': s['from'], 'to': s['to'], 'energy': s['energy'], 'note': s['note']}
                for s in sec_info]
    sections.append({'name': 'Ending' if sections and sections[-1]['name'] == 'Outro' else 'Outro',
                     'from': round(t_end, 3), 'to': round(n / float(sr), 3), 'energy': 1,
                     'note': 'tail after the stop: the %s rings out' % ('ending hit' if loud_end else 'last chord')})
    timing = {'source': 'music', 'audio': rel(a.out, os.path.dirname(os.path.abspath(tpath))),
              'duration': round(n / float(sr), 3), 'bpm': round(bpm, 3), 'offset': 0.0, 'beatsPerBar': 4,
              'sections': sections, 'hits': sorted(hits, key=lambda h: h['t']),
              'analysis': {'draft': True, 'generator': 'sound.py bed (procedural draft music, not the final music)',
                           'confidence': 1.0, 'confidenceLevel': 'exact',
                           'tempo': {'bpm': round(bpm, 3), 'offset': 0.0, 'bar': round(barlen, 4)},
                           'key': '%s %s' % (['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B'][pc], 'minor' if minor else 'major'),
                           'mood': mood, 'fps': a.fps, 'barSeconds': round(barlen, 4), 'barFrames': round(barlen * a.fps, 2),
                           'warnings': [], 'sectionBars': [{'name': s['name'], 'bars': s['bars']} for s in sec_info]}}
    M.write_json(tpath, timing)
    m = info['m']
    p = kweighted_power(y, sr)
    print('%s  %.3f s  DRAFT music bed (procedural, for timing and review; never the final music)' % (a.out, n / float(sr)))
    print('tempo %.3f BPM   first downbeat 0.000 s   4/bar   bar %.4f s = %.2f frames at %g fps   %s, mood %s'
          % (bpm, barlen, barlen * a.fps, a.fps, timing['analysis']['key'], mood))
    print('sections:')
    for s in sections:
        i0, i1 = int(s['from'] * sr), int(s['to'] * sr)
        seg = p[i0:i1]
        ld = -0.691 + 10 * math.log10(max(seg.mean(), 1e-20)) if len(seg) else float('nan')
        print('  %-12s %7.3f - %7.3f s  energy %d  %6.1f LUFS  %s' % (s['name'], s['from'], s['to'], s['energy'], ld, s['note']))
    print('hits:')
    for h in timing['hits']:
        print('  %7.3f s  %-6s %s %s' % (h['t'], M.barbeat(h['t'], bpm, 0.0, 4), '*' * h['strength'], h['label']))
    print('final: %s LUFS integrated (target %.1f), LRA %s LU, true peak %.2f dBTP, limiter max %.1f dB'
          % (fmt_lufs(m['I']).strip(), a.target, fmt_lufs(m['LRA']).strip(), m['tp'], max(0.0, info['gr_max'])))
    print('wrote %s: copy it into board.json as "timing" (set "audio" to the bed\'s path relative to board.json)' % tpath)
    return 0


# ---------------------------------------------------------------- mux

def do_mux(a):
    ff = ffmpeg([a.video, a.audio])
    info = M.probe(a.video, ff)
    if not info['has_video']:
        fail('%s has no video stream' % a.video)
    dur = info['duration']
    cmd = [ff, '-y', '-v', 'error', '-i', a.video]
    if a.start:
        cmd += ['-ss', '%.6f' % a.start]
    cmd += ['-i', a.audio, '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-af', 'apad', '-ar', '48000']
    cmd += M.aac_args() + ['-t', '%.6f' % dur, '-movflags', '+faststart', a.out]
    d = os.path.dirname(os.path.abspath(a.out))
    os.makedirs(d, exist_ok=True)
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if r.returncode != 0 or not os.path.isfile(a.out):
        fail('ffmpeg failed:\n' + r.stderr.decode('utf-8', 'replace').strip()[-600:])
    x, sr = load_audio(a.out)
    m = measure(x, sr)
    print('%s  %.3f s video (copied, %s fps), audio from film time %.3f to %.3f s as AAC 192k'
          % (a.out, dur, ('%g' % info['fps']) if info['fps'] else '?', a.start or 0.0, (a.start or 0.0) + dur))
    print('audio in the file: %s LUFS, true peak %.2f dBTP (after AAC)' % (fmt_lufs(m['I']).strip(), m['tp']))
    if m['tp'] > -0.5:
        print('NOTE: the AAC encode overshoots; mix with --tp -1.5 or lower if the platform checks true peak.')
    return 0


# ---------------------------------------------------------------- commands

def cmd_sfx(a):
    kinds = parse_kinds(a.kinds)
    bars = [int(b) for b in re.split(r'[,\s]+', a.riser_bars.strip()) if b]
    t0 = time.time()
    print('SFX library (DRAFT, synthesized) -> %s   48 kHz stereo %d-bit, seed %d, %d variant(s), risers at %g BPM'
          % (a.out, a.bits, a.seed, a.variants, a.bpm))
    idx = build_library(a.out, kinds, a.seed, a.variants, a.bpm, bars, a.peak, a.bits)
    print('wrote %d files and index.json in %.1f s' % (len(idx['files']), time.time() - t0))
    return 0


def cmd_cues(a):
    with open(a.board, 'r', encoding='utf-8') as f:
        board = json.load(f)
    T = board.get('timing') or {}
    base = os.path.dirname(os.path.abspath(a.out))
    sfx_dir = a.sfx or os.path.join(base, 'sfx')
    if load_index(sfx_dir) is None:
        bpm = float(T.get('bpm') or 120.0)
        print('no SFX library in %s: synthesizing one (risers at the board\'s %g BPM)' % (sfx_dir, bpm))
        build_library(sfx_dir, list(KINDS), 1, 3, bpm, (1, 2, 4), -3.0, 24, quiet=True)
    doc, skipped = propose(board, a.board, a.out, sfx_dir, a.density, a.vo, a.music, a.target)
    M.write_json(a.out, doc)
    print('%s: %d cues (DRAFT) from %s, density %s' % (a.out, len(doc['cues']), a.board, a.density))
    print('music: %s   voice: %s' % (doc['music'], doc['vo']))
    for c in doc['cues']:
        t = resolve_at(c['at'], T)
        print('  %8.3f s  %-9s %-8s %-28s %+4d dB  %s' % (t, where(t, T), c['sfx'], (c['file'] or 'MISSING')[-28:], c['gain'], c['note']))
    if skipped:
        print('left out (restraint):')
        for t, why in skipped:
            print('  %8.3f s  %-9s %s' % (t, where(t, T), why))
    kinds = {}
    for c in doc['cues']:
        kinds[c['sfx']] = kinds.get(c['sfx'], 0) + 1
    print('summary: ' + ', '.join('%d %s' % (v, k) for k, v in sorted(kinds.items())))
    return 0


def cmd_loudness(a):
    x, sr = load_audio(a.file)
    m = measure(x, sr)
    print('%s  %.3f s  %d Hz  %d channel(s)' % (a.file, m['duration'], sr, x.shape[1]))
    print('integrated   %s LUFS   (ITU-R BS.1770-4, gated)' % fmt_lufs(m['I']))
    print('range (LRA)  %s LU     (EBU Tech 3342)' % fmt_lufs(m['LRA']))
    print('momentary max %s LUFS  short-term max %s LUFS' % (fmt_lufs(m['Mmax']), fmt_lufs(m['Smax'])))
    print('sample peak  %6.2f dBFS   true peak %6.2f dBTP (4x oversampled)' % (m['spk'], m['tp']))
    if m['I'] is not None:
        print('to reach: ' + ',  '.join('%s %.0f LUFS: %+.1f dB' % (n, t, t - m['I']) for n, t in TARGETS))
    ok = True
    if a.target is not None and (m['I'] is None or abs(m['I'] - a.target) > a.tol):
        print('OFF TARGET: %s LUFS vs %.1f (tolerance %.1f LU)' % (fmt_lufs(m['I']).strip(), a.target, a.tol))
        ok = False
    if a.tp is not None and m['tp'] > a.tp:
        print('TRUE PEAK OVER: %.2f dBTP vs ceiling %.1f' % (m['tp'], a.tp))
        ok = False
    if a.json:
        M.write_json(a.json, {'file': a.file.replace('\\', '/'), 'sr': sr, 'channels': int(x.shape[1]), 'duration': m['duration'],
                              'integrated': m['I'], 'lra': m['LRA'], 'momentaryMax': m['Mmax'], 'shortTermMax': m['Smax'],
                              'samplePeak': m['spk'], 'truePeak': m['tp'], 'ok': ok})
    return 0 if ok else 1


def main():
    M.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    M.add_ffmpeg_arg(ap)
    sub = ap.add_subparsers(dest='cmd')

    p = sub.add_parser('sfx', help='synthesize an SFX library with index.json')
    p.add_argument('--out', required=True, help='folder for the WAV files and index.json')
    p.add_argument('--kinds', default='', help='comma list (default all): ' + ','.join(KINDS))
    p.add_argument('--seed', type=int, default=1)
    p.add_argument('--variants', type=int, default=3)
    p.add_argument('--bpm', type=float, default=120.0, help='tempo the risers are cut to (default 120)')
    p.add_argument('--riser-bars', default='1,2,4', help='riser lengths in bars (default 1,2,4)')
    p.add_argument('--peak', type=float, default=-3.0, help='sample peak of every file in dBFS (default -3)')
    p.add_argument('--bits', type=int, choices=[16, 24], default=24)

    p = sub.add_parser('cues', help='propose sound.json from board.json')
    p.add_argument('board')
    p.add_argument('--out', required=True, help='sound.json to write')
    p.add_argument('--sfx', help='SFX library folder (default: sfx next to sound.json; synthesized when missing)')
    p.add_argument('--density', choices=['sparse', 'normal', 'busy'], default='normal',
                   help='accent spacing: sparse = 2 bars, normal = 1 bar, busy = half a bar and the secondary moments')
    p.add_argument('--music', help='music file (default: the board\'s timing.audio)')
    p.add_argument('--vo', help='voiceover WAV at film time (default: vo/vo.wav next to the board when timing.vo exists)')
    p.add_argument('--target', type=float, default=-14.0, help='loudness target written into sound.json')

    p = sub.add_parser('mix', help='render sound.json into a mix')
    p.add_argument('sound')
    p.add_argument('--out', required=True)
    p.add_argument('--target', type=float, default=None, help='integrated LUFS (default: sound.json "target", -14)')
    p.add_argument('--tp', type=float, default=None, help='true-peak ceiling in dBTP (default: sound.json "tp", -1)')
    p.add_argument('--duration', type=float, default=None)
    p.add_argument('--stems', action='store_true', help='also write <out>_sfx/_music/_vo.wav')
    p.add_argument('--bits', type=int, choices=[16, 24], default=24)
    p.add_argument('--json', help='write the report here')

    p = sub.add_parser('loudness', help='measure loudness and true peak')
    p.add_argument('file')
    p.add_argument('--json')
    p.add_argument('--target', type=float, default=None, help='exit 1 when the integrated loudness is off by more than --tol')
    p.add_argument('--tol', type=float, default=1.0)
    p.add_argument('--tp', type=float, default=None, help='exit 1 when the true peak is above this')

    p = sub.add_parser('bed', help='procedural draft music bed + timing')
    p.add_argument('--bpm', type=float, default=120.0)
    p.add_argument('--bars', type=int, default=16)
    p.add_argument('--key', default='A')
    g = p.add_mutually_exclusive_group()
    g.add_argument('--minor', action='store_true', help='minor key (default)')
    g.add_argument('--major', action='store_true')
    p.add_argument('--mood', choices=['pulse', 'drive', 'ambient'], default='pulse')
    p.add_argument('--sections', default='', help='name:bars[:energy],... e.g. "intro:4,build:4,drop:8"')
    p.add_argument('--seed', type=int, default=1)
    p.add_argument('--target', type=float, default=-14.0)
    p.add_argument('--tp', type=float, default=-1.0)
    p.add_argument('--fps', type=float, default=30.0, help='film frame rate, for bar lengths in frames')
    p.add_argument('--timing', help='timing JSON path (default <out>.timing.json)')
    p.add_argument('--out', required=True)

    p = sub.add_parser('mux', help='put a mix under a rendered video')
    p.add_argument('video')
    p.add_argument('audio')
    p.add_argument('--out', required=True)
    p.add_argument('--start', type=float, default=0.0, help='film time of the video\'s first frame')

    a = ap.parse_args()
    if not a.cmd:
        ap.print_help()
        return 2
    M.need_numpy()
    global np
    np = M.np
    _FF['flag'] = a.ffmpeg
    if a.cmd == 'sfx':
        return cmd_sfx(a)
    if a.cmd == 'cues':
        return cmd_cues(a)
    if a.cmd == 'mix':
        return do_mix(a)
    if a.cmd == 'loudness':
        return cmd_loudness(a)
    if a.cmd == 'bed':
        if a.bars < 1 or a.bpm <= 0:
            fail('--bars and --bpm must be positive')
        return bed(a)
    if a.cmd == 'mux':
        return do_mux(a)
    return 2


if __name__ == '__main__':
    sys.exit(main())
