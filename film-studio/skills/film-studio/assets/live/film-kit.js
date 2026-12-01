/*! film-kit.js v1: finishing helpers for film-studio live demos (no dependencies; load after film-live.js).
 *
 * Small, pure tools for the things that separate a finished frame from a draft. Every function is a function
 * of its arguments (and seeds), so pages stay deterministic and the board, the stills and render_live.py agree.
 *
 *   motion   K.ease.*, K.at(t, t0, dur, ease), K.stagger(i, n, t, t0, dur, each, ease), K.spring(x, freq, damp),
 *            K.grid({bpm, offset, beatsPerBar, start}) -> {t(bar, beat), beat(t), bar(t)}
 *   chance   K.rng(seed), K.noise(x, y, seed): smooth value noise in 0..1
 *   texture  K.paper(ctx, w, h, opts), K.grain(ctx, t, opts), K.halftone(ctx, x, y, w, h, opts),
 *            K.vignette(ctx, w, h, opts), K.offsetShadow(ctx, dx, dy, color, draw)
 *   type     K.text(ctx, text, x, y, opts) -> box: tracking, wrapping, CJK, reveals (chars, words, lines,
 *            mask, fade), plates, scrims, hard shadows; registers the box for scripts/textcheck.py
 *            K.fit(ctx, text, opts, maxW, maxH), K.wrap(ctx, text, maxW), K.font(opts)
 *   behind   K.plate(ctx, x, y, w, h, opts), K.scrim(ctx, x, y, w, h, opts)
 *   colour   K.rgb(c), K.luminance(c), K.contrast(a, b), K.ink(bg, light, dark), K.mixColor(a, b, k)
 *   frame    K.safe(w, h) -> {action, title} rects, K.ui(platform, w, h) -> rects that app UI covers
 *   captions K.cue(lines, t) -> the active line ({text, p, word}), K.caption(ctx, cue, opts)
 *
 * references/finish.md says when and why to use each.
 */
(function () {
  'use strict';
  var K = {};

  function clamp(x, a, b) { return x < a ? a : x > b ? b : x; }
  K.clamp = clamp;
  K.lerp = function (a, b, k) { return a + (b - a) * k; };

  // ------------------------------------------------------------------ easing

  var E = K.ease = {
    linear: function (x) { return x; },
    inQuad: function (x) { return x * x; },
    outQuad: function (x) { return 1 - (1 - x) * (1 - x); },
    inOutQuad: function (x) { return x < 0.5 ? 2 * x * x : 1 - Math.pow(-2 * x + 2, 2) / 2; },
    inCubic: function (x) { return x * x * x; },
    outCubic: function (x) { return 1 - Math.pow(1 - x, 3); },
    inOutCubic: function (x) { return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; },
    outQuart: function (x) { return 1 - Math.pow(1 - x, 4); },
    inOutQuart: function (x) { return x < 0.5 ? 8 * x * x * x * x : 1 - Math.pow(-2 * x + 2, 4) / 2; },
    outExpo: function (x) { return x >= 1 ? 1 : 1 - Math.pow(2, -10 * x); },
    inExpo: function (x) { return x <= 0 ? 0 : Math.pow(2, 10 * x - 10); },
    inOutExpo: function (x) {
      return x <= 0 ? 0 : x >= 1 ? 1 : x < 0.5 ? Math.pow(2, 20 * x - 10) / 2 : (2 - Math.pow(2, -20 * x + 10)) / 2;
    },
    /** overshoot then settle; s = 1.70158 is a classic, 1.2 subtle, 2.5 bouncy */
    outBack: function (x, s) { s = s == null ? 1.70158 : s; var c = s + 1; return 1 + c * Math.pow(x - 1, 3) + s * Math.pow(x - 1, 2); },
    inOutBack: function (x, s) {
      s = (s == null ? 1.70158 : s) * 1.525;
      return x < 0.5 ? (Math.pow(2 * x, 2) * ((s + 1) * 2 * x - s)) / 2 : (Math.pow(2 * x - 2, 2) * ((s + 1) * (x * 2 - 2) + s) + 2) / 2;
    },
    outElastic: function (x) {
      return x <= 0 ? 0 : x >= 1 ? 1 : Math.pow(2, -10 * x) * Math.sin((x * 10 - 0.75) * (2 * Math.PI) / 3) + 1;
    },
    /** a cubic-bezier(x1, y1, x2, y2) easing, like CSS: K.ease.bezier(.2, .8, .2, 1)(x) */
    bezier: function (x1, y1, x2, y2) {
      function bz(t, a, b) { return 3 * a * t * (1 - t) * (1 - t) + 3 * b * t * t * (1 - t) + t * t * t; }
      return function (x) {
        if (x <= 0) return 0; if (x >= 1) return 1;
        var lo = 0, hi = 1, t = x;
        for (var i = 0; i < 24; i++) { var v = bz(t, x1, x2); if (Math.abs(v - x) < 1e-5) break; if (v < x) lo = t; else hi = t; t = (lo + hi) / 2; }
        return bz(t, y1, y2);
      };
    }
  };

  /** A damped spring's position 0 -> 1 at progress x (seconds since start): freq in Hz, damp 0..1 (1 = no bounce). */
  K.spring = function (x, freq, damp) {
    if (x <= 0) return 0;
    var w = 2 * Math.PI * (freq || 3), z = clamp(damp == null ? 0.45 : damp, 0.01, 0.999);
    var wd = w * Math.sqrt(1 - z * z);
    return 1 - Math.exp(-z * w * x) * (Math.cos(wd * x) + (z * w / wd) * Math.sin(wd * x));
  };

  function easeFn(e) { return typeof e === 'function' ? e : (E[e] || E.outCubic); }
  /** 0..1 progress of a move that starts at t0 and lasts dur seconds, eased (default outCubic). */
  K.at = function (t, t0, dur, ease) { return easeFn(ease)(clamp((t - t0) / Math.max(1e-6, dur), 0, 1)); };
  /** Progress of item i of n in a stagger: each starts `each` seconds after the previous one. */
  K.stagger = function (i, n, t, t0, dur, each, ease) { return K.at(t, t0 + i * (each == null ? 0.04 : each), dur, ease); };

  /** The beat grid in the page's own time: start = film time of the page's first frame. */
  K.grid = function (g) {
    var bpm = g.bpm || 120, beat = 60 / bpm, bpb = g.beatsPerBar || 4, off = (g.offset || 0) - (g.start || 0);
    return {
      beatLen: beat, barLen: beat * bpb,
      /** page time of bar `bar` (1-based), beat `b` (1-based, fractions allowed: 2.5 = the "and" of 2) */
      t: function (bar, b) { return off + ((bar - 1) * bpb + ((b || 1) - 1)) * beat; },
      beat: function (t) { return Math.floor((t - off) / beat + 1e-6); },
      bar: function (t) { return Math.floor((t - off) / (beat * bpb) + 1e-6) + 1; },
      /** seconds since the last beat */
      since: function (t) { var k = (t - off) / beat; return (k - Math.floor(k + 1e-6)) * beat; }
    };
  };

  // ------------------------------------------------------------------ chance

  /** A seeded random generator (mulberry32). */
  K.rng = function (seed) {
    var s = (seed | 0) || 1;
    return function () {
      s = s + 0x6D2B79F5 | 0;
      var r = Math.imul(s ^ s >>> 15, 1 | s);
      r = r + Math.imul(r ^ r >>> 7, 61 | r) ^ r;
      return ((r ^ r >>> 14) >>> 0) / 4294967296;
    };
  };
  function hash(x, y, seed) {
    var h = Math.imul(x | 0, 374761393) + Math.imul(y | 0, 668265263) + Math.imul(seed | 0, 2147483647) | 0;
    h = Math.imul(h ^ h >>> 13, 1274126177);
    return ((h ^ h >>> 16) >>> 0) / 4294967296;
  }
  /** Smooth value noise in 0..1 (bilinear with smoothstep); scale the inputs to set the feature size. */
  K.noise = function (x, y, seed) {
    var xi = Math.floor(x), yi = Math.floor(y), fx = x - xi, fy = y - yi;
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy);
    var a = hash(xi, yi, seed), b = hash(xi + 1, yi, seed), c = hash(xi, yi + 1, seed), d = hash(xi + 1, yi + 1, seed);
    return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
  };

  // ------------------------------------------------------------------ texture

  var cache = {};
  function canvas(w, h) { var c = document.createElement('canvas'); c.width = w; c.height = h; return c; }

  /** Paper: a base colour with soft mottling and fine fibres, made once per (w, h, opts) and cached.
   *  opts: color '#ece6da', mottle 0.03, fibre 0.06, seed 1 */
  K.paper = function (ctx, w, h, o) {
    o = o || {};
    var key = ['paper', w, h, o.color, o.mottle, o.fibre, o.seed].join('|');
    var c = cache[key];
    if (!c) {
      c = cache[key] = canvas(w, h);
      var g = c.getContext('2d'), base = K.rgb(o.color || '#ece6da'), seed = o.seed || 1;
      var mottle = o.mottle == null ? 0.03 : o.mottle, fibre = o.fibre == null ? 0.06 : o.fibre;
      var img = g.createImageData(w, h), d = img.data, r = K.rng(seed);
      for (var y = 0; y < h; y++) {
        for (var x = 0; x < w; x++) {
          var m = (K.noise(x / 180, y / 180, seed) - 0.5) * 2 * mottle + (K.noise(x / 40, y / 40, seed + 7) - 0.5) * mottle * 0.6;
          var f = (r() - 0.5) * fibre;
          var k = 1 + m + f, i = (y * w + x) * 4;
          d[i] = clamp(base[0] * k, 0, 255); d[i + 1] = clamp(base[1] * k, 0, 255); d[i + 2] = clamp(base[2] * k, 0, 255); d[i + 3] = 255;
        }
      }
      g.putImageData(img, 0, 0);
    }
    ctx.drawImage(c, 0, 0);
  };

  /** Film or print grain over everything drawn so far. Changes on its own clock (fps, default 12 for a
   *  printed feel, 24-30 for film), the same for the same t.
   *  opts: amount 0.08 (opacity), size 1 (1 = one pixel), fps 12, mode 'overlay' | 'multiply' | 'soft-light', seed */
  K.grain = function (ctx, t, o) {
    o = o || {};
    var size = Math.max(1, o.size || 1), n = 8, tile = 256, seed = o.seed || 3;
    var key = ['grain', size, seed].join('|');
    var tiles = cache[key];
    if (!tiles) {
      tiles = cache[key] = [];
      for (var k = 0; k < n; k++) {
        var c = canvas(tile, tile), g = c.getContext('2d'), img = g.createImageData(tile, tile), d = img.data, r = K.rng(seed * 131 + k);
        for (var i = 0; i < d.length; i += 4) {
          var v = 128 + (r() + r() + r() - 1.5) * 120;   // roughly gaussian
          d[i] = d[i + 1] = d[i + 2] = clamp(v, 0, 255); d[i + 3] = 255;
        }
        g.putImageData(img, 0, 0);
        tiles.push(c);
      }
    }
    var f = Math.floor(t * (o.fps || 12) + 1e-6), r2 = K.rng(f * 977 + seed);
    var W = ctx.canvas.width, H = ctx.canvas.height;
    ctx.save();
    ctx.globalAlpha = o.amount == null ? 0.08 : o.amount;
    ctx.globalCompositeOperation = o.mode || 'overlay';
    ctx.imageSmoothingEnabled = false;
    var ox = Math.floor(r2() * tile), oy = Math.floor(r2() * tile);
    ctx.translate(-ox * size, -oy * size);
    ctx.scale(size, size);
    ctx.fillStyle = ctx.createPattern(tiles[((f % n) + n) % n], 'repeat');
    ctx.fillRect(0, 0, W / size + tile, H / size + tile);
    ctx.restore();
  };

  /** Halftone dots over a rectangle: each dot's radius follows value(u, v) in 0..1 (u, v = 0..1 across the
   *  rect), or a linear ramp given as {from: 0.9, to: 0.1, angle: 90}. Clip first to fill a shape.
   *  opts: cell 14, angle 45 (screen angle), color, value, shape 'circle' | 'square' | 'line' */
  K.halftone = function (ctx, x, y, w, h, o) {
    o = o || {};
    var cell = o.cell || 14, ang = (o.angle == null ? 45 : o.angle) * Math.PI / 180, ca = Math.cos(ang), sa = Math.sin(ang);
    var val = o.value;
    if (!val || typeof val !== 'function') {
      var ramp = val || { from: 0.85, to: 0.1, angle: 0 }, ra = (ramp.angle || 0) * Math.PI / 180;
      val = function (u, v) {
        var k = clamp((u - 0.5) * Math.cos(ra) + (v - 0.5) * Math.sin(ra) + 0.5, 0, 1);
        return ramp.from + (ramp.to - ramp.from) * k;
      };
    }
    var cx = x + w / 2, cy = y + h / 2, R = Math.sqrt(w * w + h * h) / 2 + cell;
    ctx.save();
    ctx.fillStyle = o.color || '#141416';
    ctx.strokeStyle = o.color || '#141416';
    ctx.beginPath();
    for (var j = -R; j <= R; j += cell) {
      for (var i = -R; i <= R; i += cell) {
        var px = cx + i * ca - j * sa, py = cy + i * sa + j * ca;
        if (px < x - cell || px > x + w + cell || py < y - cell || py > y + h + cell) continue;
        var v = clamp(val((px - x) / w, (py - y) / h), 0, 1);
        if (v <= 0.01) continue;
        if (o.shape === 'square') { var s = cell * Math.sqrt(v); ctx.rect(px - s / 2, py - s / 2, s, s); }
        else if (o.shape === 'line') { ctx.rect(px - cell / 2, py - cell * v / 2, cell, cell * v); }
        else { var rr = cell * 0.5 * Math.sqrt(v) * 1.15; ctx.moveTo(px + rr, py); ctx.arc(px, py, rr, 0, Math.PI * 2); }
      }
    }
    ctx.fill();
    ctx.restore();
  };

  /** Darken (or tint) the corners. opts: amount 0.25, color '#000', inner 0.55 (radius where it starts) */
  K.vignette = function (ctx, w, h, o) {
    o = o || {};
    var g = ctx.createRadialGradient(w / 2, h / 2, Math.min(w, h) * (o.inner == null ? 0.55 : o.inner) / 2 * 1.4,
      w / 2, h / 2, Math.sqrt(w * w + h * h) / 2);
    var c = K.rgb(o.color || '#000');
    g.addColorStop(0, 'rgba(' + c.join(',') + ',0)');
    g.addColorStop(1, 'rgba(' + c.join(',') + ',' + (o.amount == null ? 0.25 : o.amount) + ')');
    ctx.save(); ctx.fillStyle = g; ctx.fillRect(0, 0, w, h); ctx.restore();
  };

  /** A hard, offset print shadow: draw(ctx, color) is called twice, once offset in the shadow colour and
   *  once in place. A crisp offset reads as a style; a blurred duplicate reads as a mistake. */
  K.offsetShadow = function (ctx, dx, dy, color, draw) {
    ctx.save(); ctx.translate(dx, dy); draw(ctx, color, true); ctx.restore();
    draw(ctx, null, false);
  };

  // ------------------------------------------------------------------ colour

  /** [r, g, b] (0-255) from '#rgb', '#rrggbb', 'rgb()' or 'rgba()'. */
  K.rgb = function (c) {
    if (Array.isArray(c)) return c.slice(0, 3);
    c = String(c || '#000').trim();
    var m = /^#([0-9a-f]{3})$/i.exec(c);
    if (m) c = '#' + m[1][0] + m[1][0] + m[1][1] + m[1][1] + m[1][2] + m[1][2];
    m = /^#([0-9a-f]{6})/i.exec(c);
    if (m) { var n = parseInt(m[1], 16); return [n >> 16 & 255, n >> 8 & 255, n & 255]; }
    m = /rgba?\(([^)]+)\)/i.exec(c);
    if (m) return m[1].split(/[ ,/]+/).slice(0, 3).map(Number);
    return [0, 0, 0];
  };
  /** WCAG relative luminance 0..1 */
  K.luminance = function (c) {
    var v = K.rgb(c).map(function (x) { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); });
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2];
  };
  /** WCAG contrast ratio 1..21 between two colours */
  K.contrast = function (a, b) {
    var la = K.luminance(a), lb = K.luminance(b);
    return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
  };
  /** Of a light and a dark ink, the one that reads better on bg. */
  K.ink = function (bg, light, dark) {
    light = light || '#ffffff'; dark = dark || '#111111';
    return K.contrast(bg, light) >= K.contrast(bg, dark) ? light : dark;
  };
  K.mixColor = function (a, b, k) {
    var x = K.rgb(a), y = K.rgb(b);
    return 'rgb(' + [0, 1, 2].map(function (i) { return Math.round(x[i] + (y[i] - x[i]) * k); }).join(',') + ')';
  };
  function rgba(c, a) { var x = K.rgb(c); return 'rgba(' + x[0] + ',' + x[1] + ',' + x[2] + ',' + a + ')'; }

  // ------------------------------------------------------------------ behind text

  /** A solid (or translucent) plate, the surest way to put type over a busy picture. opts: color, alpha 1, radius 0 */
  K.plate = function (ctx, x, y, w, h, o) {
    o = o || {};
    ctx.save();
    ctx.fillStyle = rgba(o.color || '#111', o.alpha == null ? 1 : o.alpha);
    ctx.beginPath();
    if (o.radius && ctx.roundRect) ctx.roundRect(x, y, w, h, o.radius); else ctx.rect(x, y, w, h);
    ctx.fill();
    ctx.restore();
  };
  /** A soft darkening (or lightening) behind type that leaves the picture visible: a gradient from the
   *  text side. opts: color '#000', alpha 0.55, dir 'up' (dark at the bottom) | 'down' | 'left' | 'right' | 'radial', feather 0.6 */
  K.scrim = function (ctx, x, y, w, h, o) {
    o = o || {};
    var a = o.alpha == null ? 0.55 : o.alpha, c = o.color || '#000', f = clamp(o.feather == null ? 0.6 : o.feather, 0.05, 1), g;
    if (o.dir === 'radial') {
      g = ctx.createRadialGradient(x + w / 2, y + h / 2, 0, x + w / 2, y + h / 2, Math.max(w, h) / 2);
      g.addColorStop(0, rgba(c, a)); g.addColorStop(1 - f * 0.5, rgba(c, a * 0.6)); g.addColorStop(1, rgba(c, 0));
    } else {
      var d = o.dir || 'up';
      g = d === 'up' ? ctx.createLinearGradient(0, y + h, 0, y) : d === 'down' ? ctx.createLinearGradient(0, y, 0, y + h)
        : d === 'left' ? ctx.createLinearGradient(x + w, 0, x, 0) : ctx.createLinearGradient(x, 0, x + w, 0);
      g.addColorStop(0, rgba(c, a)); g.addColorStop(1 - f, rgba(c, a)); g.addColorStop(1, rgba(c, 0));
    }
    ctx.save(); ctx.fillStyle = g; ctx.fillRect(x, y, w, h); ctx.restore();
  };

  // ------------------------------------------------------------------ type

  var CJK = /[⺀-鿿가-힯豈-﫿＀-￯　-〿]/;

  /** The canvas font string for opts {size, family, weight, style}. */
  K.font = function (o) {
    return (o.style || 'normal') + ' ' + (o.weight || 400) + ' ' + Math.round((o.size || 48) * 100) / 100 + 'px ' +
      (o.family || 'system-ui, sans-serif');
  };
  function trackPx(o) { return (o.tracking || 0) * (o.size || 48); }
  function measure(ctx, s, o) {
    var w = ctx.measureText(s).width;
    return w + trackPx(o) * Math.max(0, Array.from(s).length - 1);
  }
  /** Lines of text broken to fit maxW (words for Latin, characters for CJK; '\n' always breaks). */
  K.wrap = function (ctx, text, maxW, o) {
    o = o || {};
    var out = [];
    String(text).split('\n').forEach(function (para) {
      if (!maxW) { out.push(para); return; }
      var tokens = [], buf = '';
      Array.from(para).forEach(function (ch) {
        if (CJK.test(ch)) { if (buf) tokens.push(buf); buf = ''; tokens.push(ch); }
        else if (ch === ' ') { buf += ch; tokens.push(buf); buf = ''; }
        else buf += ch;
      });
      if (buf) tokens.push(buf);
      var line = '';
      tokens.forEach(function (tk) {
        var trial = line + tk;
        if (line && measure(ctx, trial.replace(/\s+$/, ''), o) > maxW) {
          // keep closing punctuation with the previous CJK line
          if (/^[，。、！？；：」』）》,.!?;:]$/.test(tk)) { line = trial; return; }
          out.push(line.replace(/\s+$/, '')); line = tk.replace(/^\s+/, '');
        } else line = trial;
      });
      out.push(line.replace(/\s+$/, ''));
    });
    return out;
  };
  /** The largest size (<= opts.size) at which text fits in maxW (and maxH when given), wrapped as K.text would. */
  K.fit = function (ctx, text, o, maxW, maxH) {
    var lo = 4, hi = o.size || 200, best = lo;
    ctx.save();
    for (var i = 0; i < 18; i++) {
      var mid = (lo + hi) / 2, oo = Object.assign({}, o, { size: mid });
      ctx.font = K.font(oo);
      var lines = o.maxWidth ? K.wrap(ctx, text, o.maxWidth, oo) : String(text).split('\n');
      var w = Math.max.apply(null, lines.map(function (l) { return measure(ctx, l, oo); }));
      var h = lines.length * mid * (o.lineHeight || 1.1);
      if (w <= maxW && (!maxH || h <= maxH)) { best = mid; lo = mid; } else hi = mid;
    }
    ctx.restore();
    return Math.floor(best);
  };

  function drawRun(ctx, s, x, y, o) {
    var tr = trackPx(o);
    if (!tr) { ctx.fillText(s, x, y); return; }
    if ('letterSpacing' in ctx) { ctx.letterSpacing = tr + 'px'; ctx.fillText(s, x, y); ctx.letterSpacing = '0px'; return; }
    Array.from(s).forEach(function (ch) { ctx.fillText(ch, x, y); x += ctx.measureText(ch).width + tr; });
  }

  /** Set type. Returns its box {x, y, w, h, lines}. (x, y) is the top-left of the block unless align/valign say
   *  otherwise. opts:
   *    size, family, weight, style, color, tracking (em, e.g. 0.12 for small caps labels, -0.02 for big heads),
   *    lineHeight 1.1, align 'left' | 'center' | 'right', valign 'top' | 'middle' | 'bottom', maxWidth (wraps),
   *    caps, alpha,
   *    reveal: {by: 'chars' | 'words' | 'lines' | 'mask' | 'fade', p: 0..1, from: 'bottom' | 'top' | 'left',
   *             distance (px, default 0.35 em), overlap 0.6 (how much units overlap in time), ease},
   *    plate: {color, alpha, pad (px or [x, y]), radius}, scrim: {color, alpha, pad, dir, feather},
   *    shadow: {dx, dy, color} (hard offset only), register: false to keep it out of the text check */
  K.text = function (ctx, text, x, y, o) {
    o = Object.assign({ size: 48, lineHeight: 1.1, color: '#111' }, o || {});
    text = String(text == null ? '' : text);
    if (o.caps) text = text.toUpperCase();
    ctx.save();
    ctx.font = K.font(o);
    ctx.textBaseline = 'alphabetic';
    var lines = K.wrap(ctx, text, o.maxWidth, o);
    var widths = lines.map(function (l) { return measure(ctx, l, o); });
    var lh = o.size * o.lineHeight, w = Math.max.apply(null, widths.concat([0])), h = lh * (lines.length - 1) + o.size * 1.0;
    var bx = o.align === 'center' ? x - w / 2 : o.align === 'right' ? x - w : x;
    var by = o.valign === 'middle' ? y - h / 2 : o.valign === 'bottom' ? y - h : y;
    var asc = o.size * 0.8;   // baseline below the block's top, close for most faces
    var rv = o.reveal, p = rv ? clamp(rv.p == null ? 1 : rv.p, 0, 1) : 1, alpha = o.alpha == null ? 1 : o.alpha;
    var visible = p > 0 && alpha > 0;

    if (visible && (o.scrim || o.plate)) {
      var bp = o.scrim || o.plate, pad = bp.pad == null ? o.size * 0.4 : bp.pad, px = Array.isArray(pad) ? pad[0] : pad, py = Array.isArray(pad) ? pad[1] : pad;
      var k = rv ? Math.min(1, p * 3) : 1;
      if (o.scrim) K.scrim(ctx, bx - px, by - py, w + 2 * px, h + 2 * py, Object.assign({}, o.scrim, { alpha: (o.scrim.alpha == null ? 0.55 : o.scrim.alpha) * k * alpha }));
      if (o.plate) K.plate(ctx, bx - px, by - py, rv && rv.by === 'mask' ? (w + 2 * px) * E.outCubic(Math.min(1, p * 2)) : w + 2 * px, h + 2 * py,
        Object.assign({}, o.plate, { alpha: (o.plate.alpha == null ? 1 : o.plate.alpha) * (rv && rv.by === 'mask' ? 1 : k) * alpha }));
    }

    function paint(color, dx, dy) {
      ctx.fillStyle = color;
      var units = [];   // [lineIndex, start, end] character ranges that animate as one
      lines.forEach(function (l, li) {
        var chars = Array.from(l);
        if (!rv || rv.by === 'fade' || rv.by === 'mask' || rv.by === 'lines') units.push([li, 0, chars.length]);
        else if (rv.by === 'words') {
          var s = null;
          for (var i = 0; i < chars.length; i++) {
            var ch = chars[i];
            if (ch === ' ' || CJK.test(ch)) {
              if (s !== null) { units.push([li, s, i]); s = null; }
              if (ch !== ' ') units.push([li, i, i + 1]);
            } else if (s === null) s = i;
          }
          if (s !== null) units.push([li, s, chars.length]);
        } else for (var c = 0; c < chars.length; c++) if (chars[c] !== ' ') units.push([li, c, c + 1]);
      });
      var n = units.length, ov = rv && rv.overlap != null ? rv.overlap : 0.6, ease = easeFn(rv && rv.ease || 'outCubic');
      var span = rv && rv.by !== 'fade' && n > 1 ? 1 / (n - (n - 1) * ov) : 1;
      units.forEach(function (u, k) {
        var li = u[0], chars = Array.from(lines[li]);
        var lx = bx + (o.align === 'center' ? (w - widths[li]) / 2 : o.align === 'right' ? w - widths[li] : 0);
        var pre = chars.slice(0, u[1]).join(''), seg = chars.slice(u[1], u[2]).join('');
        var ux = lx + (pre ? measure(ctx, pre, o) + trackPx(o) : 0), uy = by + asc + li * lh;
        var q = 1;
        if (rv && rv.by !== 'fade') { var st = k * span * (1 - ov); q = ease(clamp((p - st) / span, 0, 1)); }
        else if (rv) q = ease(p);
        if (q <= 0) return;
        ctx.save();
        ctx.globalAlpha = alpha * (rv && rv.by === 'mask' ? 1 : Math.min(1, q * 1.25));
        var dist = rv && rv.distance != null ? rv.distance : o.size * 0.35, off = (1 - q) * dist;
        var ox = 0, oy = 0;
        if (rv && rv.by !== 'fade') { if (rv.from === 'left') ox = -off; else if (rv.from === 'top') oy = -off; else oy = off; }
        if (rv && rv.by === 'mask') {   // the line rises out of a slot: clipped to its own line box
          ctx.beginPath(); ctx.rect(bx - o.size, by + li * lh - o.size * 0.1, w + 2 * o.size, lh + o.size * 0.15); ctx.clip();
          oy = (1 - q) * lh;
        }
        drawRun(ctx, seg, ux + ox + dx, uy + oy + dy, o);
        ctx.restore();
      });
    }
    if (visible) {
      if (o.shadow) paint(o.shadow.color || 'rgba(0,0,0,.35)', o.shadow.dx || 0, o.shadow.dy == null ? o.size * 0.05 : o.shadow.dy);
      paint(o.color, 0, 0);
    }
    ctx.restore();
    var box = { x: bx, y: by, w: w, h: h, lines: lines };
    if (visible && o.register !== false && window.FilmLive && FilmLive.text) {
      // map through the canvas's current transform, so a scaled or translated layer reports stage pixels
      var m = ctx.getTransform ? ctx.getTransform() : null, cs = ctx.canvas, sx = 1, sy = 1, ox0 = 0, oy0 = 0;
      if (cs.clientWidth && cs.width) { sx = cs.clientWidth / cs.width; sy = cs.clientHeight / cs.height; ox0 = cs.offsetLeft || 0; oy0 = cs.offsetTop || 0; }
      var x0 = bx, y0 = by, x1 = bx + w, y1 = by + h;
      if (m) { var a0 = m.a * x0 + m.c * y0 + m.e, b0 = m.b * x0 + m.d * y0 + m.f, a1 = m.a * x1 + m.c * y1 + m.e, b1 = m.b * x1 + m.d * y1 + m.f; x0 = Math.min(a0, a1); x1 = Math.max(a0, a1); y0 = Math.min(b0, b1); y1 = Math.max(b0, b1); }
      var scale = m ? Math.sqrt(m.a * m.a + m.b * m.b) : 1;
      FilmLive.text({ x: ox0 + x0 * sx, y: oy0 + y0 * sy, w: (x1 - x0) * sx, h: (y1 - y0) * sy, text: text,
        color: o.color, size: o.size * scale * sy, alpha: alpha * (rv ? Math.min(1, p) : 1) });
    }
    return box;
  };

  // ------------------------------------------------------------------ frame

  /** Safe areas: action (3.5% in from each edge) and title (5%), the broadcast convention that also keeps
   *  words clear of rounded phone corners and overscan. */
  K.safe = function (w, h) {
    function r(k) { return { x: w * k, y: h * k, w: w * (1 - 2 * k), h: h * (1 - 2 * k) }; }
    return { action: r(0.035), title: r(0.05) };
  };
  /** Areas of the frame that a platform's own UI covers (approximate, for vertical 9:16 unless noted):
   *  'reels', 'tiktok', 'shorts' -> [{x, y, w, h, what}]. Keep words and faces out of them. */
  K.ui = function (platform, w, h) {
    var p = String(platform || '').toLowerCase();
    var bottom = { reels: 0.20, tiktok: 0.22, shorts: 0.19 }[p], right = { reels: 0.12, tiktok: 0.14, shorts: 0.13 }[p], top = { reels: 0.10, tiktok: 0.09, shorts: 0.08 }[p];
    if (bottom == null) return [];
    return [
      { x: 0, y: h * (1 - bottom), w: w, h: h * bottom, what: 'caption, handle and audio line' },
      { x: w * (1 - right), y: h * 0.35, w: w * right, h: h * (0.65 - bottom), what: 'like, comment and share buttons' },
      { x: 0, y: 0, w: w, h: h * top, what: 'top bar' }
    ];
  };

  // ------------------------------------------------------------------ captions

  /** The caption line on screen at page time t. lines: [{from, to, text, words?: [{from, to, text}]}] in
   *  film time (vo.json's "vo"); start = the film time of the page's first frame. Returns null between lines,
   *  else {text, p (0..1 through the line), word (index of the word being spoken, when words are timed)}. */
  K.cue = function (lines, t, start) {
    var ft = t + (start || 0);
    for (var i = 0; i < (lines || []).length; i++) {
      var l = lines[i];
      if (ft >= l.from && ft < l.to) {
        var word = -1;
        (l.words || []).forEach(function (w, k) { if (ft >= w.from) word = k; });
        return { text: l.text, p: (ft - l.from) / Math.max(1e-6, l.to - l.from), word: word, line: i };
      }
    }
    return null;
  };
  /** Draw a caption (from K.cue) at the bottom of the title-safe area, on a plate, at most 2 lines.
   *  opts: size (default 4.4% of the height), family, weight 600, color '#fff', plate {color '#000', alpha .72},
   *  maxWidth (default 80% of the width), y (baseline area bottom), avoid (rects from K.ui to stay above) */
  K.caption = function (ctx, cue, o) {
    if (!cue) return null;
    o = o || {};
    var W = ctx.canvas.width, H = ctx.canvas.height, size = o.size || Math.round(H * 0.044);
    var bottom = o.y || H * 0.95;
    (o.avoid || []).forEach(function (r) { if (r.y > H * 0.5 && r.w > W * 0.5) bottom = Math.min(bottom, r.y - size * 0.4); });
    return K.text(ctx, cue.text, W / 2, bottom, {
      size: size, family: o.family || 'system-ui, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif',
      weight: o.weight || 600, color: o.color || '#fff', align: 'center', valign: 'bottom', lineHeight: 1.22,
      maxWidth: o.maxWidth || W * 0.8, plate: o.plate === false ? null : Object.assign({ color: '#000', alpha: 0.72, pad: [size * 0.45, size * 0.22], radius: size * 0.18 }, o.plate || {})
    });
  };

  K.version = 1;
  window.FilmKit = K;
})();
