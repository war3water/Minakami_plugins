/* film-studio style catalogue (contract 4).
 *
 * window.FilmStyles = { version, loop, bpm, styles: [...], draw(id, ctx, t, w, h) }
 *
 * Each style is an original art direction with a 4-second looping canvas preview drawn at 120 BPM
 * (a beat every 0.5 s, a bar every 2 s, the loop's hit on the bar-2 downbeat at t = 2 s unless noted).
 * draw() is a pure function of t: seeded pseudo-randomness only, no clocks, no images, no web fonts.
 * It works at any size, restores the context it was given and fills the whole w x h area.
 * references/style-catalog.md describes each style for the agent and how to build it at full quality.
 */
(function (root) {
  'use strict';

  var TAU = Math.PI * 2;
  var LOOP = 4;

  var SANS = '"Helvetica Neue", Helvetica, Arial, "PingFang SC", "Microsoft YaHei", sans-serif';
  var SERIF = 'Georgia, "Times New Roman", "Songti SC", SimSun, serif';
  var DIDONE = '"Bodoni 72", Didot, "Bodoni MT", Georgia, "Songti SC", serif';
  var MONO = '"SF Mono", Consolas, Menlo, "Courier New", monospace';
  var ROUND = '"Arial Rounded MT Bold", "Nunito", "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif';
  var HAND = '"Segoe Print", "Bradley Hand", "Chalkboard SE", "Kaiti SC", KaiTi, cursive';

  // ------------------------------------------------------------------ maths and easing

  function clamp(x, a, b) { return x < a ? a : x > b ? b : x; }
  function sat(x) { return x < 0 ? 0 : x > 1 ? 1 : x; }
  function seg(t, a, b) { return sat((t - a) / (b - a)); }
  function lerp(a, b, x) { return a + (b - a) * x; }
  function expoOut(x) { x = sat(x); return x >= 1 ? 1 : 1 - Math.pow(2, -10 * x); }
  function expoIn(x) { x = sat(x); return x <= 0 ? 0 : Math.pow(2, 10 * x - 10); }
  function cubicOut(x) { x = 1 - sat(x); return 1 - x * x * x; }
  function cubicIn(x) { x = sat(x); return x * x * x; }
  function cubicInOut(x) { x = sat(x); return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; }
  function sineInOut(x) { return -(Math.cos(Math.PI * sat(x)) - 1) / 2; }
  function backOut(x, s) {
    if (s == null) { s = 1.70158; }
    x = sat(x) - 1;
    return 1 + (s + 1) * x * x * x + s * x * x;
  }
  // a damped spring that overshoots and settles; exactly 1 at x >= 1
  function springOut(x, bounces) {
    x = sat(x);
    if (x >= 1) { return 1; }
    var b = bounces || 1.5;
    return 1 - Math.exp(-6.5 * x) * Math.cos(b * TAU * x);
  }
  // an impulse at t0 that decays with time constant tau (0 before t0)
  function decay(t, t0, tau) { return t < t0 ? 0 : Math.exp(-(t - t0) / tau); }

  // integer hash -> [0, 1)
  function ih(a) {
    a = a | 0;
    a = Math.imul(a ^ (a >>> 16), 0x45d9f3b);
    a = Math.imul(a ^ (a >>> 16), 0x45d9f3b);
    a = a ^ (a >>> 16);
    return (a >>> 0) / 4294967296;
  }
  function h2(i, j) { return ih(Math.imul(i | 0, 374761393) + Math.imul(j | 0, 668265263)); }
  // seeded generator (mulberry32)
  function rng(seed) {
    var s = seed >>> 0;
    return function () {
      s = (s + 0x6D2B79F5) >>> 0;
      var r = s;
      r = Math.imul(r ^ (r >>> 15), r | 1);
      r ^= r + Math.imul(r ^ (r >>> 7), r | 61);
      return ((r ^ (r >>> 14)) >>> 0) / 4294967296;
    };
  }
  // smooth 1-D value noise, periodic with integer period p
  function vnoise(x, seed, p) {
    var i = Math.floor(x), f = x - i;
    var a = h2(p ? ((i % p) + p) % p : i, seed), b = h2(p ? (((i + 1) % p) + p) % p : i + 1, seed);
    f = f * f * (3 - 2 * f);
    return a + (b - a) * f;
  }

  // ------------------------------------------------------------------ drawing helpers

  function font(ctx, weight, size, fam) { ctx.font = weight + ' ' + Math.max(1, size).toFixed(2) + 'px ' + fam; }
  // set the largest font size <= maxSize at which text is at most maxW wide; returns the size
  function fit(ctx, text, weight, fam, maxW, maxSize) {
    font(ctx, weight, maxSize, fam);
    var m = ctx.measureText(text).width;
    var s = m > maxW ? maxSize * maxW / m : maxSize;
    font(ctx, weight, s, fam);
    return s;
  }
  // letter-spaced text that honours ctx.textAlign (left, center, right)
  function track(ctx, text, x, y, px) {
    var al = ctx.textAlign;
    if ('letterSpacing' in ctx) {
      ctx.letterSpacing = px.toFixed(2) + 'px';
      ctx.fillText(text, x + (al === 'center' ? px / 2 : al === 'right' || al === 'end' ? px : 0), y);
      ctx.letterSpacing = '0px';
      return;
    }
    var chars = text.split(''), widths = [], total = 0, i;
    for (i = 0; i < chars.length; i++) { widths.push(ctx.measureText(chars[i]).width); total += widths[i]; }
    total += px * (chars.length - 1);
    var cx = al === 'center' ? x - total / 2 : al === 'right' || al === 'end' ? x - total : x;
    ctx.textAlign = 'left';
    for (i = 0; i < chars.length; i++) { ctx.fillText(chars[i], cx, y); cx += widths[i] + px; }
    ctx.textAlign = al;
  }
  function rrect(ctx, x, y, w, h, r) {
    r = Math.max(0, Math.min(r, w / 2, h / 2));
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }
  function disc(ctx, x, y, r) { ctx.moveTo(x + r, y); ctx.arc(x, y, Math.max(0, r), 0, TAU); }
  function poly(ctx, pts) {
    ctx.moveTo(pts[0], pts[1]);
    for (var i = 2; i < pts.length; i += 2) { ctx.lineTo(pts[i], pts[i + 1]); }
    ctx.closePath();
  }

  var CACHE = {};
  function canvas(w, h) {
    var c = null;
    if (typeof document !== 'undefined' && document.createElement) { c = document.createElement('canvas'); }
    else if (typeof OffscreenCanvas !== 'undefined') { c = new OffscreenCanvas(w, h); }
    if (c) { c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h)); }
    return c;
  }
  // the device-pixel scale of the context being drawn (set by draw()), so caches stay sharp on HiDPI screens
  var SCALE = 1;
  // a cached offscreen picture, built once by paint(ctx, w, h) in logical units at the current device scale;
  // draw it back with drawImage(c, x, y, w, h)
  function cached(key, w, h, paint, fixedScale) {
    var sc = fixedScale || SCALE;
    var k = key + '@' + Math.round(w) + 'x' + Math.round(h) + '@' + sc;
    if (!(k in CACHE)) {
      var c = canvas(w * sc, h * sc);
      if (c) {
        var g = c.getContext('2d');
        g.scale(c.width / w, c.height / h);
        paint(g, w, h);
      }
      CACHE[k] = c;
    }
    return CACHE[k];
  }
  // dashes added to the current path along a polyline [x0, y0, x1, y1, ...]; pat is the on/off list
  // (cheaper than setLineDash on GPU canvases)
  function dashed(ctx, pts, pat) {
    var idx = 0, left = pat[0];
    for (var i = 2; i < pts.length; i += 2) {
      var x0 = pts[i - 2], y0 = pts[i - 1], x1 = pts[i], y1 = pts[i + 1], len = Math.hypot(x1 - x0, y1 - y0), pos = 0;
      while (pos < len - 1e-9) {
        var step = Math.min(left, len - pos);
        if (idx % 2 === 0) {
          ctx.moveTo(lerp(x0, x1, pos / len), lerp(y0, y1, pos / len));
          ctx.lineTo(lerp(x0, x1, (pos + step) / len), lerp(y0, y1, (pos + step) / len));
        }
        pos += step; left -= step;
        if (left <= 1e-9) { idx = (idx + 1) % pat.length; left = pat[idx]; }
      }
    }
  }
  // a 128 px tile of film grain: light and dark specks on transparent
  function grainTile(kind) {
    return cached('grain-' + kind, 128, 128, function (g, w, h) {
      g.setTransform(1, 0, 0, 1, 0, 0);
      var img = g.createImageData(w, h), d = img.data, r = rng(kind === 'toner' ? 99 : 7);
      for (var i = 0; i < w * h; i++) {
        var v = r(), o = i * 4;
        if (kind === 'toner') {
          var on = v > 0.985;
          d[o] = d[o + 1] = d[o + 2] = 10; d[o + 3] = on ? 200 + r() * 55 : 0;
        } else {
          var c = v > 0.5 ? 255 : 0;
          d[o] = d[o + 1] = d[o + 2] = c; d[o + 3] = Math.pow(Math.abs(v - 0.5) * 2, 2) * 255;
        }
      }
      g.putImageData(img, 0, 0);
    }, 1);
  }
  var PATTERNS = typeof WeakMap !== 'undefined' ? new WeakMap() : null;
  // tile grain over the frame; it changes `fps` times a second (deterministic in t)
  function grain(ctx, t, w, h, u, alpha, fps, kind) {
    var tile = grainTile(kind || 'film');
    if (!tile) { return; }
    kind = kind || 'film';
    var pats = PATTERNS ? PATTERNS.get(ctx) : null;
    if (!pats) { pats = {}; if (PATTERNS) { PATTERNS.set(ctx, pats); } }
    if (!pats[kind]) { pats[kind] = ctx.createPattern(tile, 'repeat'); }
    var r = rng(Math.floor(t * (fps || 12)) * 7919 + 17);
    var s = Math.max(1, Math.round(u * 0.9)), size = 128 * s;
    var ox = -Math.floor(r() * size), oy = -Math.floor(r() * size);
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.imageSmoothingEnabled = false;
    ctx.translate(ox, oy); ctx.scale(s, s);
    ctx.fillStyle = pats[kind];
    ctx.fillRect(-ox / s, -oy / s, w / s, h / s);
    ctx.restore();
  }
  function vignette(ctx, w, h, strength, color) {
    var g = ctx.createRadialGradient(w / 2, h / 2, Math.min(w, h) * 0.35, w / 2, h / 2, Math.hypot(w, h) * 0.58);
    g.addColorStop(0, 'rgba(0,0,0,0)');
    g.addColorStop(1, color || 'rgba(0,0,0,' + strength + ')');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);
  }
  function bg(ctx, w, h, c) { ctx.fillStyle = c; ctx.fillRect(0, 0, w, h); }

  // a procedural black-and-white "photograph" (sky, sun, ridge, a figure of trees), used by the collage styles
  function photoLum(x, y, seed) {
    var ridge = 0.58 + 0.08 * Math.sin(x * 5.1 + seed) + 0.04 * Math.sin(x * 13.7 + seed * 2);
    var sun = Math.hypot(x - 0.68, (y - 0.32) * 1.2);
    var v;
    if (y < ridge) { v = 0.92 - y * 0.55 + (sun < 0.11 ? 0.5 : 0.2 * Math.exp(-sun * 9)); }
    else { v = 0.25 - (y - ridge) * 0.35 + 0.12 * Math.sin(x * 40 + y * 9); }
    var tree = Math.abs(x - 0.22) < 0.012 + (y - 0.3) * 0.06 && y > 0.3 && y < ridge + 0.05;
    if (tree) { v = 0.08; }
    return sat(v);
  }
  function halftonePhoto(key, w, h, spacing, seed, ink, paper) {
    return cached(key, w, h, function (g, W, H) {
      g.fillStyle = paper; g.fillRect(0, 0, W, H);
      g.fillStyle = ink; g.beginPath();
      var s = spacing;
      for (var y = s / 2, row = 0; y < H + s; y += s * 0.87, row++) {
        for (var x = (row % 2) * s / 2; x < W + s; x += s) {
          var d = 1 - photoLum(x / W, y / H, seed);
          if (d > 0.04) { disc(g, x, y, s * 0.58 * Math.sqrt(d)); }
        }
      }
      g.fill();
    });
  }

  // ------------------------------------------------------------------ the catalogue

  var STYLES = [];
  var DRAW = {};
  function def(meta, fn) { STYLES.push(meta); DRAW[meta.id] = fn; }

  // ============ EDITORIAL AND TYPE-LED ============

  def({
    id: 'broadsheet', name: 'Broadsheet', zh: '报刊版式',
    idea: 'The film reads like a beautifully set newspaper page: serif headlines, hairline rules and columns that fill in on the beat.',
    idea_zh: '像一张排得极好的报纸版面：衬线大标题、细线和分栏，随节拍逐行出现。',
    palette: ['#f3efe6', '#171513', '#c8381f', '#bdb6aa'],
    type: 'A high-contrast text serif for headlines, a small letter-spaced sans for kickers, grey bars for body copy.',
    type_zh: '标题用高反差衬线体，导语用小号加字距无衬线，正文以灰条示意。',
    motion: 'Lines rise out of a mask one beat apart; rules draw left to right; the key word turns red and is underlined on the hit.',
    motion_zh: '每拍一行从遮罩中升起；细线从左到右画出；重拍时关键词变红并加下划线。',
    fits: 'Thoughtful brand films, annual reports, manifestos, interviews, anything with a strong line of copy.',
    fits_zh: '有分量的品牌片、年报、宣言、访谈，以及有一句好文案的片子。',
    avoid: 'Fast hype edits, products that need to be seen, audiences who will not read.',
    avoid_zh: '快节奏炒作剪辑、必须看见产品的片子、不愿读字的观众。',
    method: 'code', cost: 'low',
    tags: ['editorial', 'type', 'light', 'calm', 'serif']
  }, function (ctx, t, w, h, u) {
    var ink = '#171513', red = '#c8381f';
    bg(ctx, w, h, '#f3efe6');
    var out = cubicIn(seg(t, 3.5, 3.92));
    ctx.globalAlpha = 1 - out;
    ctx.translate(0, -out * h * 0.06);
    var mx = w * 0.075, top = h * 0.16, cw = w - 2 * mx;
    var r = expoOut(seg(t, 0, 0.4));
    ctx.fillStyle = ink;
    ctx.fillRect(mx, top, cw * r, 1.6 * u);
    ctx.fillRect(mx, top + 3.4 * u, cw * expoOut(seg(t, 0.06, 0.46)), 0.6 * u);
    var k = expoOut(seg(t, 0.25, 0.5));
    ctx.globalAlpha = (1 - out) * k;
    font(ctx, 600, 6.2 * u, SANS);
    ctx.fillStyle = red; ctx.textAlign = 'left';
    track(ctx, 'ESSAY · 随笔', mx, top - 4 * u, 1.6 * u);
    ctx.fillStyle = '#8f887c'; ctx.textAlign = 'right';
    track(ctx, 'THE LONG READ', mx + cw, top - 4 * u, 1.6 * u);
    ctx.globalAlpha = 1 - out;
    ctx.textAlign = 'left';
    var size = Math.min(fit(ctx, 'The quiet part', 400, SERIF, cw * 0.98, h * 0.2), h * 0.2);
    var lines = [['The quiet part', ''], ['is the ', 'point.']];
    for (var i = 0; i < 2; i++) {
      var t0 = 0.5 + i * 0.5, p = expoOut(seg(t, t0, t0 + 0.32));
      var y = top + h * 0.07 + size * 0.86 + i * size * 1.04;
      ctx.save();
      ctx.beginPath(); ctx.rect(0, y - size * 0.95, w, size * 1.2); ctx.clip();
      var yy = y + (1 - p) * size * 1.15;
      font(ctx, 400, size, SERIF);
      ctx.fillStyle = ink;
      ctx.fillText(lines[i][0], mx, yy);
      if (lines[i][1]) {
        var x2 = mx + ctx.measureText(lines[i][0]).width;
        var hit = expoOut(seg(t, 2, 2.12));
        ctx.font = 'italic 400 ' + size.toFixed(2) + 'px ' + SERIF;
        ctx.fillStyle = hit > 0 ? red : ink;
        ctx.fillText(lines[i][1], x2, yy);
        var wd = ctx.measureText(lines[i][1]).width;
        ctx.fillStyle = red;
        ctx.fillRect(x2, yy + size * 0.12, wd * expoOut(seg(t, 2, 2.22)), 1.4 * u);
      }
      ctx.restore();
    }
    // body columns
    var by = top + h * 0.07 + size * 2.15 + 4 * u, cols = 3, gut = 6 * u, colw = (cw - gut * (cols - 1)) / cols;
    ctx.fillStyle = '#bdb6aa';
    for (var c = 0; c < cols; c++) {
      for (var l = 0, y2 = by; y2 < h * 0.9; l++, y2 += 3.8 * u) {
        var n = c * 12 + l, p2 = expoOut(seg(t, 2.05 + n * 0.022, 2.3 + n * 0.022));
        var len = (l % 5 === 4) ? 0.45 + 0.3 * h2(n, 3) : 0.92 + 0.08 * h2(n, 4);
        ctx.fillRect(mx + c * (colw + gut), y2, colw * len * p2, 1.25 * u);
      }
    }
  });

  def({
    id: 'beat-type', name: 'Beat type', zh: '节拍字',
    idea: 'One huge word per beat, cut hard on the downbeat, filling the frame; the message is the rhythm.',
    idea_zh: '每拍一个巨大的词，硬切在拍点上，撑满画面；信息本身就是节奏。',
    palette: ['#0d0d0d', '#f5f3ee', '#e4ff3a'],
    type: 'A heavy grotesque, condensed, set tight and edge to edge; one weight only.',
    type_zh: '粗黑怪诞体，压窄、紧排、撑满画幅；只用一个字重。',
    motion: 'Each word snaps in from 118% scale in five frames with a one-frame smear, changes alignment every beat; the bar-2 downbeat flips to the accent colour.',
    motion_zh: '每个词从118%缩放在五帧内落定，带一帧拖影，每拍换对齐；第二小节重拍翻成强调色。',
    fits: 'Launch teasers, social cut-downs, event openers, music-led pieces with a short script.',
    fits_zh: '发布预告、社媒短版、活动开场、文案短的音乐片。',
    avoid: 'Long copy, calm or premium tones, anything that needs pictures to explain.',
    avoid_zh: '长文案、安静或高端的调性、需要画面解释的内容。',
    method: 'code', cost: 'low',
    tags: ['type', 'bold', 'dark', 'fast', 'social']
  }, function (ctx, t, w, h, u) {
    var words = ['EVERY', 'WORD', 'LANDS', 'ON', 'THE', 'BEAT', 'AND', 'HITS'];
    var i = Math.floor(t / 0.5), lt = t - i * 0.5;
    var bgc = i === 4 ? '#e4ff3a' : i === 7 ? '#f5f3ee' : '#0d0d0d';
    var fg = (i === 4 || i === 7) ? '#0d0d0d' : '#f5f3ee';
    bg(ctx, w, h, bgc);
    var p = expoOut(lt / 0.17), sc = lerp(1.18, 1, p);
    var cond = 0.8, word = words[i];
    var size = fit(ctx, word, 900, SANS, w * 0.88 / cond, h * 0.66);
    var tw = ctx.measureText(word).width * cond;
    var al = [0, 1, 2, 1, 1, 0, 2, 1][i];
    var x = al === 0 ? w * 0.06 : al === 2 ? w * 0.94 - tw : (w - tw) / 2;
    var y = h * 0.5 + size * 0.36;
    var cx = x + tw / 2;
    function put(alpha, dx) {
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.translate(cx + dx, h * 0.5);
      ctx.scale(sc * cond, sc);
      ctx.translate(-tw / 2 / cond, y - h * 0.5);
      ctx.fillStyle = fg;
      ctx.fillText(word, 0, 0);
      ctx.restore();
    }
    if (lt < 0.07) { put(0.25, (al === 2 ? 1 : -1) * 9 * u); }
    put(1, 0);
    if (i === 7) {
      ctx.fillStyle = '#e4ff3a';
      ctx.fillRect(x, y + size * 0.1, tw * expoOut(seg(lt, 0.05, 0.25)), 4 * u);
    }
    // beat ticks
    for (var b = 0; b < 8; b++) {
      ctx.fillStyle = fg;
      ctx.globalAlpha = b === i ? 1 : 0.28;
      ctx.fillRect(w * 0.06 + b * 7 * u, h - 9 * u, 4.5 * u, b === i ? 2.4 * u : 1.2 * u);
    }
  });

  def({
    id: 'gallery-white', name: 'Gallery white', zh: '展厅留白',
    idea: 'One object, a lot of air: museum-label typography, soft daylight that slowly turns, nothing hurried.',
    idea_zh: '一件物体，大量留白：博物馆标签式排字，柔和日光缓缓转动，毫不匆忙。',
    palette: ['#f3f1ec', '#1b1b1b', '#b4846c', '#d9d4cb'],
    type: 'Small italic serif captions and tiny letter-spaced sans labels; never large.',
    type_zh: '小号斜体衬线说明文字与极小的加字距标签；从不放大。',
    motion: 'Long holds and one-second ease-in-outs; light and shadow drift with the loop; the caption gives way to the next on the bar instead of hitting.',
    motion_zh: '长停留与一秒的缓入缓出；光影随循环漂移；说明文字在小节处轻轻换成下一句，而不是重击。',
    fits: 'Premium products, craft, architecture, culture and arts, quiet brand moments.',
    fits_zh: '高端产品、手作、建筑、文化艺术、安静的品牌时刻。',
    avoid: 'Energetic music, dense information, young social audiences that scroll fast.',
    avoid_zh: '强劲音乐、信息密集、快速滑动的年轻社媒观众。',
    method: 'code+image', cost: 'mid',
    tags: ['minimal', 'light', 'calm', 'premium', 'editorial']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#f3f1ec');
    var cx = w * 0.5, floor = h * 0.7;
    ctx.fillStyle = '#e6e2da'; ctx.fillRect(0, floor, w, h - floor);
    var ph = TAU * t / 4;
    var a = -2.25 + 0.3 * Math.sin(ph);
    // shadow
    var sx = cx - Math.cos(a) * h * 0.08, sw = h * 0.2;
    ctx.save();
    ctx.translate(sx, floor + 1 * u); ctx.scale(1, 0.16);
    var g = ctx.createRadialGradient(0, 0, 0, 0, 0, sw);
    g.addColorStop(0, 'rgba(60,50,40,0.32)'); g.addColorStop(1, 'rgba(60,50,40,0)');
    ctx.fillStyle = g; ctx.beginPath(); disc(ctx, 0, 0, sw); ctx.fill();
    ctx.restore();
    // the object: a standing stone
    var rx = h * 0.11 * (1 + 0.04 * Math.sin(ph + 1)), ry = h * 0.2;
    var oy = floor - ry * 0.98;
    var lg = ctx.createLinearGradient(cx + Math.cos(a) * rx, oy + Math.sin(a) * ry, cx - Math.cos(a) * rx, oy - Math.sin(a) * ry);
    lg.addColorStop(0, '#e9e2d6'); lg.addColorStop(0.55, '#b9ab98'); lg.addColorStop(1, '#7d6f60');
    ctx.fillStyle = lg;
    ctx.beginPath(); ctx.ellipse(cx, oy, rx, ry, 0.06 * Math.sin(ph), 0, TAU); ctx.fill();
    ctx.fillStyle = '#b4846c';
    ctx.beginPath(); ctx.ellipse(cx + rx * 0.18, oy - ry * 0.35, rx * 0.12, rx * 0.12, 0, 0, TAU); ctx.globalAlpha = 0.85; ctx.fill();
    ctx.globalAlpha = 1;
    // hairline under the object
    var ln = cubicInOut(seg(t, 0.2, 1.6)) * (1 - cubicInOut(seg(t, 3.0, 3.9)));
    ctx.fillStyle = '#1b1b1b';
    ctx.fillRect(cx - w * 0.2 * ln, h * 0.82, w * 0.4 * ln, 0.6 * u);
    // captions
    // one caption gives way to the next: out over half a bar, in on the bar-2 downbeat
    var aA = 1 - sineInOut(seg(t, 1.5, 1.95)) + sineInOut(seg(t, 3.6, 4));
    var aB = sineInOut(seg(t, 2.0, 2.5)) - sineInOut(seg(t, 3.15, 3.55));
    ctx.textAlign = 'left';
    ctx.font = 'italic 400 ' + (7.4 * u).toFixed(2) + 'px ' + SERIF;
    ctx.fillStyle = '#1b1b1b';
    ctx.globalAlpha = sat(aA); ctx.fillText('Object, held still.', w * 0.08, h * 0.91 - (1 - sat(aA)) * 2 * u);
    ctx.globalAlpha = sat(aB); ctx.fillText('Nothing extra.', w * 0.08, h * 0.91 + (1 - sat(aB)) * 2 * u);
    ctx.globalAlpha = 1;
    font(ctx, 500, 5 * u, SANS); ctx.fillStyle = '#8a857c'; ctx.textAlign = 'right';
    track(ctx, 'ROOM II · STONE', w * 0.92, h * 0.12, 1.4 * u);
  });

  // ============ ILLUSTRATIVE ============

  def({
    id: 'single-line', name: 'Single line', zh: '一笔画',
    idea: 'Everything is drawn with one unbroken ink line that loops and travels; a spot of colour blooms on the hit.',
    idea_zh: '一切都由一条不断的墨线画出，它绕圈、行进；重拍时一块色斑晕开。',
    palette: ['#f1ead8', '#1d1a17', '#e0533a'],
    type: 'A light italic serif in small sizes, as if written beside the drawing.',
    type_zh: '小号细斜体衬线，像写在画旁的批注。',
    motion: 'The pen draws with an ease-in-out over a bar, the line boils on twos (12 fps), a flat colour blot pops in on the downbeat slightly off register, the tail erases at the end.',
    motion_zh: '笔在一个小节内缓入缓出地画；线条以每秒12帧轻微抖动；色块在重拍时略带错位弹出；结尾从尾部擦除。',
    fits: 'Ideas and processes, human and warm brands, founders stories, explainers that need charm.',
    fits_zh: '讲想法与流程、温暖的人文品牌、创始人故事、需要亲和力的讲解片。',
    avoid: 'Hard data, technical precision, very busy scenes.',
    avoid_zh: '硬数据、技术精度、非常繁忙的场景。',
    method: 'code', cost: 'low',
    tags: ['illustrative', 'line', 'warm', 'light', 'hand']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#f1ead8');
    var N = 3, x0 = w * 0.1, L = w * 0.8, yc = h * 0.52;
    var a = L / (N * TAU), steps = 150;
    var boil = Math.floor(t * 12);
    function pt(s, j) {
      var th = s * N * TAU;
      var b = a * (1.5 + 0.9 * Math.sin(Math.PI * s));
      var x = x0 + a * th - b * Math.sin(th);
      var y = yc - b * Math.cos(th) * 1.05 + Math.sin(s * Math.PI * 2) * h * 0.06;
      var jx = (h2(j, boil) - 0.5) * 0.9 * u, jy = (h2(j + 999, boil) - 0.5) * 0.9 * u;
      return [x + jx, y + jy];
    }
    var p = cubicInOut(seg(t, 0, 1.9)), q = cubicInOut(seg(t, 3.15, 3.95));
    // blot inside the middle loop
    var bl = backOut(seg(t, 2, 2.28), 2.2) * (1 - cubicIn(seg(t, 3.4, 3.8)));
    if (bl > 0) {
      var th = 1.5 * TAU, bb = a * 2.4;
      var bx = x0 + a * th + 2 * u, by = yc + Math.sin(0.5 * Math.PI * 2) * h * 0.06 - bb * 0.05 + 1.5 * u;
      ctx.fillStyle = '#e0533a';
      ctx.beginPath();
      for (var k = 0; k <= 24; k++) {
        var an = k / 24 * TAU, rr = bb * 0.62 * bl * (1 + 0.06 * Math.sin(an * 3 + 1));
        if (k === 0) { ctx.moveTo(bx + Math.cos(an) * rr, by + Math.sin(an) * rr); }
        else { ctx.lineTo(bx + Math.cos(an) * rr, by + Math.sin(an) * rr); }
      }
      ctx.fill();
    }
    var i0 = Math.floor(q * steps), i1 = Math.floor(p * steps);
    if (i1 > i0) {
      ctx.strokeStyle = '#1d1a17'; ctx.lineWidth = 1.7 * u; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
      ctx.beginPath();
      for (var i = i0; i <= i1; i++) {
        var P = pt(i / steps, i);
        if (i === i0) { ctx.moveTo(P[0], P[1]); } else { ctx.lineTo(P[0], P[1]); }
      }
      ctx.stroke();
      if (p < 1 && p > 0) {
        var H = pt(i1 / steps, i1);
        ctx.fillStyle = '#1d1a17'; ctx.beginPath(); disc(ctx, H[0], H[1], 2.2 * u); ctx.fill();
      }
    }
    var tx = expoOut(seg(t, 2.3, 2.7)) * (1 - seg(t, 3.4, 3.7));
    ctx.globalAlpha = tx;
    ctx.font = 'italic 400 ' + (7 * u).toFixed(2) + 'px ' + SERIF;
    ctx.fillStyle = '#1d1a17'; ctx.textAlign = 'right';
    ctx.fillText('draw it once', w * 0.9, h * 0.88);
  });

  def({
    id: 'paper-layers', name: 'Paper layers', zh: '剪纸层叠',
    idea: 'A landscape of cut paper sheets stacked in depth, each casting a soft shadow on the one behind.',
    idea_zh: '一层层剪纸叠出纵深的风景，每层在后一层上投下柔和阴影。',
    palette: ['#f2e3c6', '#e2683c', '#9fc1b5', '#5f9a90', '#2f6c6a', '#1d4547'],
    type: 'A rounded humanist sans, set small, cut out of the same paper when it appears.',
    type_zh: '圆润人文无衬线体，小号，出现时像从同一张纸上剪下。',
    motion: 'Layers rise back to front on eighth notes with a spring overshoot, parallax drift between hits, the sun lands on the bar-2 downbeat; layers drop away in reverse.',
    motion_zh: '各层由后往前按八分音符弹起；节拍间视差漂移；太阳在第二小节重拍落定；结尾按相反顺序落下。',
    fits: 'Sustainability, travel, community and family brands, storytelling for all ages.',
    fits_zh: '可持续、旅行、社区与家庭品牌，老少皆宜的讲故事。',
    avoid: 'Tech precision, data, urgent or edgy tones.',
    avoid_zh: '技术精度、数据、紧迫或尖锐的调性。',
    method: 'code', cost: 'low',
    tags: ['illustrative', 'paper', 'warm', 'depth', 'calm']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#f2e3c6');
    var cols = ['#9fc1b5', '#5f9a90', '#2f6c6a', '#1d4547'];
    // sun
    var sun = springOut(seg(t, 1.45, 2.0), 1) * (1 - cubicIn(seg(t, 3.25, 3.75)));
    var sy = lerp(h * 0.95, h * 0.33, sun);
    ctx.fillStyle = '#e2683c'; ctx.beginPath(); disc(ctx, w * 0.66, sy, h * 0.13); ctx.fill();
    for (var i = 0; i < 4; i++) {
      var tin = i * 0.25, tout = 3.35 + (3 - i) * 0.12;
      var up = springOut(seg(t, tin, tin + 0.7), 1.2) * (1 - cubicIn(seg(t, tout, tout + 0.35)));
      if (up <= 0) { continue; }
      var dy = (1 - up) * h * 0.75;
      var base = h * (0.42 + i * 0.13) + dy;
      var drift = Math.sin(TAU * t / 4) * (i + 1) * 1.6 * u;
      var A1 = h * (0.07 - i * 0.008), f1 = 1.4 + i * 0.6, ph = i * 1.7;
      var pts = [];
      for (var k = 0; k <= 32; k++) {
        var x = k / 32 * (w + 20 * u) - 10 * u;
        var y = base + A1 * Math.sin(x / w * f1 * TAU + ph) + A1 * 0.4 * Math.sin(x / w * (f1 * 2.3) * TAU + ph * 2);
        pts.push(x + drift, y);
      }
      pts.push(w + 20 * u, h + 2, -20 * u, h + 2);
      ctx.save(); ctx.translate(0, -2.4 * u);
      ctx.fillStyle = 'rgba(30,40,40,0.2)';
      ctx.beginPath(); poly(ctx, pts); ctx.fill();
      ctx.restore();
      ctx.fillStyle = cols[i];
      ctx.beginPath(); poly(ctx, pts); ctx.fill();
    }
    grain(ctx, 0, w, h, u, 0.08, 1);
  });

  def({
    id: 'gouache', name: 'Gouache still life', zh: '水粉静物',
    idea: 'Matte, chalky painted shapes with wobbling hand-cut edges; objects are painted on, one dab per beat.',
    idea_zh: '哑光、带粉感的手绘色块，边缘手工般微微晃动；物件一拍一笔被画上。',
    palette: ['#ece2cc', '#e3a33b', '#c4553b', '#2e5d4b', '#253b5b'],
    type: 'A hand-lettered or soft serif title, warm and imperfect.',
    type_zh: '手写字或柔和的衬线标题，温暖而不完美。',
    motion: 'Stop-motion boil at 8 fps; each object pops in with a soft scale on a beat, the last lands on the bar-2 downbeat; a broad brush swipe wipes the canvas clean.',
    motion_zh: '以每秒8帧的定格抖动；每个物件在一拍上柔和弹出，最后一个落在第二小节重拍；一记宽笔刷把画面抹净。',
    fits: 'Food and drink, lifestyle, children, cultural and seasonal campaigns.',
    fits_zh: '餐饮、生活方式、儿童、文化与节令活动。',
    avoid: 'Corporate tech, precision, cold premium tones.',
    avoid_zh: '企业科技、精确感、冷峻的高端调性。',
    method: 'code+image', cost: 'mid',
    tags: ['illustrative', 'painterly', 'warm', 'hand', 'texture']
  }, function (ctx, t, w, h, u) {
    var wall = cached('gouache-wall', w, h, function (g, W, H) {
      g.fillStyle = '#ece2cc'; g.fillRect(0, 0, W, H);
      var r = rng(31), U = Math.min(W / 320, H / 180);
      for (var i = 0; i < 70; i++) {
        var y = r() * H * 0.72, x = r() * W, len = (30 + r() * 80) * U;
        g.strokeStyle = r() > 0.5 ? 'rgba(214,196,160,0.35)' : 'rgba(250,244,230,0.5)';
        g.lineWidth = (3 + r() * 7) * U; g.lineCap = 'round';
        g.beginPath(); g.moveTo(x, y); g.lineTo(x + len, y + (r() - 0.5) * 6 * U); g.stroke();
      }
      g.fillStyle = '#253b5b'; g.fillRect(0, H * 0.72, W, H * 0.28);
      for (var j = 0; j < 40; j++) {
        var yy = H * 0.72 + r() * H * 0.28, xx = r() * W;
        g.strokeStyle = r() > 0.5 ? 'rgba(20,40,70,0.5)' : 'rgba(70,95,130,0.4)';
        g.lineWidth = (2 + r() * 5) * U;
        g.beginPath(); g.moveTo(xx, yy); g.lineTo(xx + (40 + r() * 60) * U, yy + (r() - 0.5) * 3 * U); g.stroke();
      }
    });
    if (wall) { ctx.drawImage(wall, 0, 0, w, h); } else { bg(ctx, w, h, '#ece2cc'); }
    var boil = Math.floor(t * 8);
    function blob(x, y, rx, ry, col, shade, seed, sc) {
      if (sc <= 0) { return; }
      var n = 28, pts = [];
      for (var k = 0; k < n; k++) {
        var an = k / n * TAU;
        var j = 1 + (h2(seed * 31 + k, boil) - 0.5) * 0.07 + 0.04 * Math.sin(an * 3 + seed);
        pts.push(x + Math.cos(an) * rx * j * sc, y + Math.sin(an) * ry * j * sc);
      }
      ctx.fillStyle = col; ctx.beginPath(); poly(ctx, pts); ctx.fill();
      ctx.save(); ctx.beginPath(); poly(ctx, pts); ctx.clip();
      ctx.fillStyle = shade; ctx.beginPath(); ctx.ellipse(x + rx * 0.55 * sc, y + ry * 0.45 * sc, rx * 0.95 * sc, ry * 0.9 * sc, 0, 0, TAU); ctx.fill();
      ctx.fillStyle = 'rgba(255,248,232,0.35)'; ctx.beginPath(); ctx.ellipse(x - rx * 0.35 * sc, y - ry * 0.4 * sc, rx * 0.25 * sc, ry * 0.18 * sc, -0.5, 0, TAU); ctx.fill();
      ctx.restore();
    }
    var sweep = cubicInOut(seg(t, 3.5, 3.95));
    ctx.save();
    if (sweep > 0) { ctx.beginPath(); ctx.rect(w * sweep * 1.1, 0, w, h); ctx.clip(); }
    var pop = function (t0) { return backOut(seg(t, t0, t0 + 0.22), 2); };
    var ty = h * 0.72;
    // window with a scrap of sky
    var wp = pop(0);
    if (wp > 0) {
      ctx.save(); ctx.translate(w * 0.2, h * 0.3); ctx.scale(wp, wp);
      blob(0, 0, w * 0.13, h * 0.2, '#9cb8c9', '#89a9bd', 9, 1);
      ctx.strokeStyle = '#ece2cc'; ctx.lineWidth = 2.6 * u;
      ctx.beginPath(); ctx.moveTo(0, -h * 0.19); ctx.lineTo((h2(1, boil) - 0.5) * u, h * 0.19); ctx.moveTo(-w * 0.12, (h2(2, boil) - 0.5) * u); ctx.lineTo(w * 0.12, 0); ctx.stroke();
      ctx.restore();
    }
    // shadows on the table
    ctx.fillStyle = 'rgba(15,25,45,0.45)';
    ctx.beginPath(); ctx.ellipse(w * 0.5, ty + 3 * u, h * 0.13 * pop(0.5), h * 0.025, 0, 0, TAU); ctx.fill();
    // stems and leaves grow from the vase
    var st = cubicOut(seg(t, 1.0, 1.35));
    if (st > 0) {
      ctx.strokeStyle = '#2e5d4b'; ctx.lineWidth = 1.6 * u; ctx.lineCap = 'round';
      var tips = [[-0.1, -0.62], [0.09, -0.7], [0.02, -0.5]];
      for (var sIdx = 0; sIdx < 3; sIdx++) {
        var tx = w * 0.5 + tips[sIdx][0] * h * st, tyy = ty - h * 0.3 + tips[sIdx][1] * h * 0.5 * st;
        ctx.beginPath(); ctx.moveTo(w * 0.5, ty - h * 0.33);
        ctx.quadraticCurveTo(w * 0.5 + tips[sIdx][0] * h * 0.2, tyy + h * 0.12, tx, tyy); ctx.stroke();
        ctx.fillStyle = sIdx === 1 ? '#3d7358' : '#2e5d4b';
        ctx.beginPath(); ctx.ellipse(tx + (h2(sIdx, boil) - 0.5) * 0.8 * u, tyy, 3.2 * u * st, 8 * u * st, tips[sIdx][0] * 4, 0, TAU); ctx.fill();
      }
    }
    // vase
    var j1 = pop(0.5);
    blob(w * 0.5, ty - h * 0.15, h * 0.1, h * 0.15, '#c4553b', '#a8432e', 1, j1);
    blob(w * 0.5, ty - h * 0.31, h * 0.04, h * 0.05, '#c4553b', '#a8432e', 2, j1);
    // fruit in a bowl; the fruit lands on the hit
    blob(w * 0.72, ty - h * 0.06, h * 0.06, h * 0.058, '#e3a33b', '#c9862a', 3, pop(1.82));
    blob(w * 0.8, ty - h * 0.05, h * 0.05, h * 0.07, '#2e5d4b', '#224a3b', 5, pop(1.88));
    blob(w * 0.76, ty - h * 0.005, h * 0.13, h * 0.045, '#f4ead6', '#dccfb4', 4, pop(1.5));
    ctx.restore();
    if (sweep > 0 && sweep < 1) {
      ctx.fillStyle = 'rgba(236,226,204,0.95)';
      ctx.fillRect(w * sweep * 1.1 - 14 * u, 0, 14 * u, h);
    }
    grain(ctx, t, w, h, u, 0.07, 8);
  });

  def({
    id: 'linocut', name: 'Linocut', zh: '木刻版画',
    idea: 'A relief print: carved gouge marks, black ink and one red block, revealed as the roller passes and stamped on the beat.',
    idea_zh: '凸版印刷：刻刀痕、黑墨和一块红版，随滚筒推过显现，在拍点上压印。',
    palette: ['#efe6d2', '#1a1714', '#b8322a'],
    type: 'A sturdy slab or grotesque, as if cut from wood, set in capitals.',
    type_zh: '敦实的粗衬线或怪诞体大写，像刻在木板上。',
    motion: 'A roller reveal in one beat, a thump of the red block on the bar-2 downbeat (scale 103% to 100% in four frames), the sheet slides away to the next print.',
    motion_zh: '一拍内滚筒显影；第二小节重拍红版重重压下（四帧内从103%到100%）；纸张滑走换下一张。',
    fits: 'Craft, food, heritage, social causes, music with weight.',
    fits_zh: '手作、食品、传承、公益议题、厚重的音乐。',
    avoid: 'Sleek tech, luxury, light and airy tones.',
    avoid_zh: '光滑科技感、奢华、轻盈通透的调性。',
    method: 'code+image', cost: 'mid',
    tags: ['illustrative', 'print', 'texture', 'bold', 'warm']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#efe6d2');
    var slide = cubicIn(seg(t, 3.55, 3.95));
    ctx.save();
    ctx.translate(-slide * w * 1.05, 0);
    if (slide > 0) {
      ctx.fillStyle = 'rgba(40,30,20,0.25)'; ctx.fillRect(w, 0, 3 * u, h);
      bg(ctx, w, h, '#efe6d2');
    }
    var roll = cubicInOut(seg(t, 0.02, 0.8));
    var cx = w * 0.5, cy = h * 0.44, R = h * 0.15, hor = h * 0.62;
    ctx.save();
    ctx.beginPath(); ctx.rect(0, 0, w * roll, h); ctx.clip();
    var ink = '#1a1714';
    ctx.fillStyle = ink;
    // rays: tapered wedges with jittered length
    ctx.beginPath();
    for (var i = 0; i < 22; i++) {
      var an = Math.PI + i / 21 * Math.PI, wd = 0.045;
      var r1 = R * 1.35, r2 = R * (2.0 + 0.6 * h2(i, 5));
      ctx.moveTo(cx + Math.cos(an - wd) * r1, cy + Math.sin(an - wd) * r1);
      ctx.lineTo(cx + Math.cos(an) * r2, cy + Math.sin(an) * r2);
      ctx.lineTo(cx + Math.cos(an + wd) * r1, cy + Math.sin(an + wd) * r1);
    }
    ctx.fill();
    // sun ring
    ctx.beginPath(); disc(ctx, cx, cy, R * 1.18); ctx.fill();
    // sea block with carved waves
    ctx.fillRect(0, hor, w, h - hor);
    ctx.fillStyle = '#efe6d2';
    for (var row = 0; row < 7; row++) {
      var y = hor + (row + 0.6) * (h - hor) / 7.2;
      for (var k = 0; k < 9; k++) {
        var x = (k + (row % 2) * 0.5) * w / 8 - w * 0.06 + (h2(row, k) - 0.5) * 6 * u;
        var len = w * (0.06 + 0.035 * h2(k, row + 9)), th = (0.9 + row * 0.25) * u;
        ctx.beginPath();
        ctx.moveTo(x, y);
        ctx.quadraticCurveTo(x + len / 2, y - th * 3, x + len, y);
        ctx.quadraticCurveTo(x + len / 2, y - th * 1.2, x, y);
        ctx.fill();
      }
    }
    // carved rings inside the sun
    ctx.strokeStyle = '#efe6d2'; ctx.lineWidth = 0.9 * u;
    ctx.beginPath(); ctx.arc(cx, cy, R * 1.07, 0.2, Math.PI * 1.9); ctx.stroke();
    ctx.restore();
    // red block, stamped on the hit
    if (t >= 2) {
      var th2 = seg(t, 2, 2.13), s = lerp(1.035, 1, cubicOut(th2));
      ctx.save();
      ctx.translate(cx + 1.2 * u, cy + 0.8 * u); ctx.scale(s, s);
      ctx.fillStyle = '#b8322a'; ctx.beginPath(); disc(ctx, 0, 0, R); ctx.fill();
      ctx.fillStyle = 'rgba(239,230,210,0.5)';
      for (var m = 0; m < 14; m++) {
        var a2 = h2(m, 3) * TAU, d2 = Math.sqrt(h2(m, 4)) * R * 0.9;
        ctx.fillRect(Math.cos(a2) * d2, Math.sin(a2) * d2, 1.2 * u, 0.6 * u);
      }
      ctx.restore();
      font(ctx, 800, 7.5 * u, SANS); ctx.fillStyle = '#b8322a'; ctx.textAlign = 'left';
      ctx.globalAlpha = expoOut(seg(t, 2.5, 2.6));
      track(ctx, 'FIRST LIGHT', w * 0.07, h * 0.12, 2.2 * u);
      ctx.globalAlpha = 1;
    }
    if (roll > 0 && roll < 1) {
      ctx.fillStyle = 'rgba(26,23,20,0.35)'; ctx.fillRect(w * roll - 2 * u, 0, 4 * u, h);
    }
    ctx.restore();
    grain(ctx, 0, w, h, u, 0.12, 1);
  });

  // ============ GRAPHIC AND GEOMETRIC ============

  def({
    id: 'swiss-grid', name: 'Swiss grid', zh: '瑞士网格',
    idea: 'A strict modular grid you can see; type and one red square snap between modules on the beat.',
    idea_zh: '看得见的严格模块网格；文字和一块红色方块随拍在模块间跳格。',
    palette: ['#f2f2ee', '#111111', '#e3241b', '#cfcfc8'],
    type: 'One neo-grotesque in two weights, flush left, ragged right, sizes on a fixed scale.',
    type_zh: '单一新怪诞体两种字重，左对齐右侧自然参差，字号按固定级差。',
    motion: 'Grid lines draw in on sixteenths; every element moves only along the grid with an expo-out snap; on the bar-2 downbeat the square jumps modules and the headline changes.',
    motion_zh: '网格线按十六分音符画出；所有元素只沿网格移动，以指数缓出吸附；第二小节重拍方块跳格、标题更换。',
    fits: 'Corporate and B2B, architecture, design and engineering teams, clear information.',
    fits_zh: '企业与B2B、建筑、设计和工程团队、清晰的信息传达。',
    avoid: 'Emotional storytelling, warm lifestyle, playful youth brands.',
    avoid_zh: '情感叙事、温暖的生活方式、俏皮的年轻品牌。',
    method: 'code', cost: 'low',
    tags: ['graphic', 'grid', 'type', 'light', 'corporate']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#f2f2ee');
    var m = w * 0.06, cols = 6, gut = w * 0.015, cw = (w - 2 * m - gut * (cols - 1)) / cols;
    var out = cubicIn(seg(t, 3.6, 3.95));
    function colx(c) { return m + c * (cw + gut); }
    ctx.fillStyle = '#d6d6cf';
    for (var c = 0; c <= cols; c++) {
      var g = expoOut(seg(t, c * 0.0625, c * 0.0625 + 0.35)) * (1 - out);
      var x = c < cols ? colx(c) : w - m;
      ctx.fillRect(x, h * 0.08, 0.6 * u, h * 0.84 * g);
      if (c > 0 && c < cols) { ctx.fillRect(x - gut, h * 0.08, 0.6 * u, h * 0.84 * g); }
    }
    ctx.globalAlpha = 1 - out;
    ctx.fillStyle = '#111';
    ctx.fillRect(m, h * 0.5, (w - 2 * m) * expoOut(seg(t, 0.25, 0.6)), 0.8 * u);
    // red square: module A -> B on the hit
    var sq = cw * 2 + gut, sqh = Math.min(sq, h * 0.36);
    var inP = expoOut(seg(t, 0.5, 0.8)), jump = expoOut(seg(t, 2, 2.22));
    var ax = lerp(w + sq, colx(4), inP), bx = colx(2);
    var sx = lerp(ax, bx, jump), sy = lerp(h * 0.1, h * 0.5 - sqh, jump);
    ctx.fillStyle = '#e3241b'; ctx.fillRect(sx, sy, sq, sqh);
    // headline
    var words = t < 2 ? 'Grid' : 'Order';
    var hp = expoOut(seg(t, t < 2 ? 1.0 : 2.0, (t < 2 ? 1.0 : 2.0) + 0.28));
    var size = fit(ctx, 'Order', 700, SANS, cw * 3 + gut * 2, h * 0.3);
    ctx.save(); ctx.beginPath(); ctx.rect(0, h * 0.5 + 2 * u, w, h * 0.42); ctx.clip();
    ctx.fillStyle = '#111'; ctx.textAlign = 'left';
    ctx.fillText(words, m - size * 0.04, h * 0.88 + (1 - hp) * size);
    ctx.restore();
    // small copy in column 4
    font(ctx, 400, 6.4 * u, SANS); ctx.fillStyle = '#111';
    var lines = ['Form follows', 'the grid,', 'not the mood.'];
    for (var i = 0; i < 3; i++) {
      ctx.globalAlpha = (1 - out) * expoOut(seg(t, 1.25 + i * 0.125, 1.45 + i * 0.125));
      ctx.fillText(lines[i], colx(4), h * 0.6 + i * 8 * u);
    }
    ctx.globalAlpha = 1 - out;
    font(ctx, 700, 6.4 * u, SANS); ctx.fillStyle = '#e3241b';
    ctx.fillText(t < 2 ? '01' : '02', colx(0), h * 0.15);
  });

  def({
    id: 'primary-forms', name: 'Primary forms', zh: '原色几何',
    idea: 'Circle, square and triangle in primary colours re-compose themselves like a poster that keeps rearranging.',
    idea_zh: '原色的圆、方、三角不断重组，像一张会自己重新排版的海报。',
    palette: ['#ece6da', '#d6402b', '#f0b323', '#1f4f9a', '#161616'],
    type: 'A geometric sans in capitals, small and wide-spaced, as a quiet counterpoint.',
    type_zh: '几何无衬线大写，小号宽字距，作为安静的对位。',
    motion: 'One shape moves per beat with a back-out overshoot, rotating in quarter turns; the whole composition thumps on the bar-2 downbeat and reverses back into its first layout.',
    motion_zh: '每拍移动一个形状，带回弹过冲，按四分之一圈旋转；第二小节重拍整体一震，再逆向回到最初布局。',
    fits: 'Education, culture, design-led brands, playful explainers for adults.',
    fits_zh: '教育、文化、设计导向的品牌、给成年人的轻松讲解。',
    avoid: 'Photographic products, serious finance, luxury.',
    avoid_zh: '以摄影呈现的产品、严肃金融、奢侈品。',
    method: 'code', cost: 'low',
    tags: ['graphic', 'geometric', 'bold', 'colour', 'playful']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#ece6da');
    var S = h * 0.76, c = S / 2, ox = (w - S) / 2, oy = (h - S) / 2;
    var thump = 1 + 0.035 * decay(t, 2, 0.12);
    ctx.save();
    ctx.translate(w / 2, h / 2); ctx.scale(thump, thump); ctx.translate(-w / 2, -h / 2);
    ctx.strokeStyle = '#161616'; ctx.lineWidth = 0.8 * u;
    ctx.strokeRect(ox, oy, S, S);
    ctx.beginPath(); ctx.moveTo(ox + c, oy); ctx.lineTo(ox + c, oy + S); ctx.moveTo(ox, oy + c); ctx.lineTo(ox + S, oy + c); ctx.stroke();
    // shape k: cell A -> cell B, rotation +90
    var shapes = [
      {k: 'quarter', col: '#d6402b', A: 0, B: 1, r: 0},
      {k: 'circle', col: '#f0b323', A: 1, B: 3, r: 0},
      {k: 'half', col: '#1f4f9a', A: 3, B: 2, r: 1},
      {k: 'tri', col: '#161616', A: 2, B: 0, r: 2}
    ];
    for (var i = 0; i < 4; i++) {
      var s = shapes[i];
      var go = backOut(seg(t, i * 0.5, i * 0.5 + 0.34), 1.6);
      var back = backOut(seg(t, 2 + i * 0.5, 2 + i * 0.5 + 0.34), 1.6);
      var p = go - back;
      var ax = ox + (s.A % 2) * c, ay = oy + Math.floor(s.A / 2) * c;
      var bx = ox + (s.B % 2) * c, by = oy + Math.floor(s.B / 2) * c;
      var x = lerp(ax, bx, p) + c / 2, y = lerp(ay, by, p) + c / 2;
      ctx.save();
      ctx.translate(x, y); ctx.rotate((s.r + p) * Math.PI / 2);
      var q = c * 0.42;
      ctx.fillStyle = s.col; ctx.beginPath();
      if (s.k === 'quarter') { ctx.moveTo(-q, -q); ctx.arc(-q, -q, 2 * q, 0, Math.PI / 2); ctx.closePath(); }
      else if (s.k === 'circle') { disc(ctx, 0, 0, q * 0.9); }
      else if (s.k === 'half') { ctx.arc(0, q * 0.4, q, Math.PI, TAU); ctx.closePath(); }
      else { ctx.moveTo(-q, q); ctx.lineTo(q, q); ctx.lineTo(-q, -q); ctx.closePath(); }
      ctx.fill();
      ctx.restore();
    }
    ctx.restore();
    font(ctx, 600, 5.4 * u, SANS); ctx.fillStyle = '#161616'; ctx.textAlign = 'left';
    track(ctx, 'FORM', w * 0.05, h * 0.92, 2 * u);
    ctx.textAlign = 'right';
    track(ctx, '形 · 色', w * 0.95, h * 0.92, 1.5 * u);
  });

  def({
    id: 'riso-print', name: 'Riso print', zh: '孔版印刷',
    idea: 'Two fluorescent spot inks on uncoated paper, halftone dots and honest misregistration, like a zine coming off the drum.',
    idea_zh: '两种荧光专色印在未涂布纸上，网点与真实的套印偏差，像刚从滚筒下来的小志。',
    palette: ['#f4efe4', '#ff5c8a', '#3255a4', '#2a2340'],
    type: 'A chunky grotesque in capitals plus a small monospace, both printed in one ink.',
    type_zh: '粗壮怪诞体大写配小号等宽字，都用单色专色印出。',
    motion: 'Each ink prints on its own beat and slides into near-register; dots punch bigger on the bar-2 downbeat; the sheet feeds out at the end; grain on twos.',
    motion_zh: '每种油墨在各自的拍点印上并滑到接近对准；第二小节重拍网点放大一震；结尾纸张送出；颗粒每两帧变化。',
    fits: 'Culture, events, creative teams, indie products, young and warm brands.',
    fits_zh: '文化、活动、创意团队、独立产品、年轻温暖的品牌。',
    avoid: 'Luxury, finance, anything that must look precise or glossy.',
    avoid_zh: '奢侈品、金融、必须精确或光亮的内容。',
    method: 'code', cost: 'low',
    tags: ['graphic', 'print', 'colour', 'texture', 'warm']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#f4efe4');
    var feed = cubicIn(seg(t, 3.6, 3.95));
    ctx.save();
    ctx.translate(0, -feed * h * 1.05);
    var bump = 2 * u * decay(t, 2, 0.08) * (t < 2.25 ? 1 : 0);
    ctx.translate(0, bump);
    ctx.globalCompositeOperation = 'multiply';
    // pink halftone disc
    var pa = expoOut(seg(t, 0, 0.32));
    if (t >= 0) {
      var mx = 1.2 * u + (1 - pa) * 9 * u, my = -0.8 * u - (1 - pa) * 5 * u;
      var cx = w * 0.36 + mx, cy = h * 0.5 + my, R = h * 0.36;
      var punch = 1 + 0.35 * decay(t, 2, 0.22) * (t >= 2 ? 1 : 0);
      var sp = 5.2 * u;
      ctx.fillStyle = '#ff5c8a';
      ctx.beginPath();
      for (var y = cy - R; y <= cy + R; y += sp * 0.87) {
        var row = Math.round((y - cy) / (sp * 0.87));
        for (var x = cx - R + (row % 2 ? sp / 2 : 0); x <= cx + R; x += sp) {
          var d = Math.hypot(x - cx, y - cy);
          if (d > R) { continue; }
          var v = 0.25 + 0.75 * sat((x - cx + y - cy) / (2 * R) + 0.5);
          disc(ctx, x, y, sp * 0.55 * Math.sqrt(v) * punch);
        }
      }
      ctx.fill();
    }
    // blue ink: type and bar, prints on beat 2
    var ba = expoOut(seg(t, 1.0, 1.3));
    if (t >= 1.0) {
      var bmx = -0.6 * u - (1 - ba) * 7 * u, bmy = 0.9 * u + (1 - ba) * 4 * u;
      ctx.fillStyle = '#3255a4';
      var size = fit(ctx, 'RISO', 900, SANS, w * 0.5, h * 0.42);
      ctx.textAlign = 'left';
      ctx.fillText('RISO', w * 0.44 + bmx, h * 0.6 + bmy);
      ctx.fillRect(w * 0.44 + bmx, h * 0.66 + bmy, w * 0.48, h * 0.035);
      font(ctx, 400, 6 * u, MONO);
      ctx.fillText('two inks, one pass', w * 0.44 + bmx, h * 0.78 + bmy);
      ctx.fillRect(w * 0.06 + bmx, h * 0.08 + bmy, w * 0.13, 11 * u);
      ctx.globalCompositeOperation = 'source-over';
      ctx.fillStyle = '#f4efe4'; font(ctx, 800, 6.4 * u, SANS);
      track(ctx, 'ZINE', w * 0.06 + bmx + 4 * u, h * 0.08 + bmy + 8 * u, 1.6 * u);
      ctx.globalCompositeOperation = 'multiply';
      void size;
    }
    ctx.restore();
    ctx.globalCompositeOperation = 'source-over';
    grain(ctx, t, w, h, u, 0.16, 12);
  });

  def({
    id: 'moire', name: 'Moire field', zh: '莫尔干涉',
    idea: 'Two sets of fine rings slide over each other and make interference patterns that pulse with the tempo; pure black and white, one red point.',
    idea_zh: '两组细密圆环彼此滑动，产生随节拍脉动的干涉纹；纯黑白，加一个红点。',
    palette: ['#efede6', '#141414', '#e0402b'],
    type: 'A monospace label in a small white box; everything else is pattern.',
    type_zh: '白色小框里的等宽标签；其余全是图案。',
    motion: 'The second ring set jumps to a new centre on every beat with an expo-out, the widest offset lands on the bar-2 downbeat, which also inverts the frame for one beat.',
    motion_zh: '第二组圆环每拍以指数缓出跳到新圆心；最大偏移落在第二小节重拍，同时画面反相一拍。',
    fits: 'Music visuals, tech and science themes, openers and transitions, bold art direction.',
    fits_zh: '音乐视觉、科技与科学主题、开场与转场、大胆的美术方向。',
    avoid: 'Long holds with text, viewers sensitive to flicker, small screens (fine lines alias).',
    avoid_zh: '长时间的文字停留、对闪烁敏感的观众、小屏幕（细线会锯齿）。',
    method: 'code', cost: 'low',
    tags: ['graphic', 'pattern', 'mono', 'fast', 'optical']
  }, function (ctx, t, w, h, u) {
    var inv = t >= 2 && t < 2.5;
    var paper = inv ? '#141414' : '#efede6', ink = inv ? '#efede6' : '#141414';
    bg(ctx, w, h, paper);
    var P = [[0, 0], [0.05, 0.02], [-0.04, 0.05], [0.02, -0.05], [0.15, 0.02], [0.09, -0.06], [-0.05, -0.03], [0.03, 0.04]];
    var i = Math.floor(t / 0.5), e = expoOut((t - i * 0.5) / 0.24);
    var a = P[(i + 7) % 8], b = P[i];
    var dx = lerp(a[0], b[0], e) * w, dy = lerp(a[1], b[1], e) * h;
    var sp = 4.4 * u;
    function rings(g, cx, cy, s, col) {
      var R = Math.max(Math.hypot(cx, cy), Math.hypot(w - cx, cy), Math.hypot(cx, h - cy), Math.hypot(w - cx, h - cy));
      g.strokeStyle = col; g.lineWidth = sp * 0.46;
      g.beginPath();
      for (var r = s; r < R + s; r += s) { g.moveTo(cx + r, cy); g.arc(cx, cy, r, 0, TAU); }
      g.stroke();
    }
    // the centred ring set never moves: draw it once per size and colour
    var fixed = cached('moire-' + (inv ? 'inv' : 'pos'), w, h, function (g, W, H) {
      g.scale(W / w, H / h);
      rings(g, w * 0.5, h * 0.5, sp, ink);
    });
    if (fixed) { ctx.drawImage(fixed, 0, 0, w, h); } else { rings(ctx, w * 0.5, h * 0.5, sp, ink); }
    rings(ctx, w * 0.5 + dx, h * 0.5 + dy, sp * 1.035, ink);
    var pr = 3.2 * u * (1 + 0.5 * decay(t % 0.5, 0, 0.08));
    ctx.fillStyle = '#e0402b'; ctx.beginPath(); disc(ctx, w * 0.5, h * 0.5, pr); ctx.fill();
    font(ctx, 500, 5.4 * u, MONO);
    var label = 'PHASE · 相位', lw = ctx.measureText(label).width + 8 * u;
    ctx.fillStyle = paper; ctx.fillRect(w * 0.05, h * 0.84, lw, 10 * u);
    ctx.fillStyle = ink; ctx.fillText(label, w * 0.05 + 4 * u, h * 0.84 + 7 * u);
  });

  def({
    id: 'tile-system', name: 'Tile system', zh: '图块系统',
    idea: 'A field of simple Truchet tiles that turn in waves and keep drawing new continuous paths; a visual system rather than a picture.',
    idea_zh: '一片简单的特鲁谢图块按波浪翻转，不断连出新的连续路径；是一套视觉系统而非一张画。',
    palette: ['#f3ead7', '#1e3a34', '#f26a3d'],
    type: 'A bold geometric sans placed inside one tile when needed; the pattern carries the rest.',
    type_zh: '需要时把粗几何无衬线放进一块图块里；其余交给图案。',
    motion: 'A diagonal wave of quarter turns crosses the grid every two beats, tiles staggered on a 1/32 delay with a back-out; the bar-2 downbeat flips the palette for one beat.',
    motion_zh: '每两拍一道对角波穿过网格，图块以三十二分音符的延迟错开、回弹转四分之一圈；第二小节重拍配色翻转一拍。',
    fits: 'Brand systems, identity reveals, transitions, tech and platform stories about connection.',
    fits_zh: '品牌系统、标识揭示、转场、讲连接的科技与平台故事。',
    avoid: 'Emotional human stories, scenes that need a focal subject.',
    avoid_zh: '情感化的人物故事、需要明确主体的画面。',
    method: 'code', cost: 'low',
    tags: ['graphic', 'pattern', 'system', 'colour', 'geometric']
  }, function (ctx, t, w, h, u) {
    var inv = t >= 2 && t < 2.5;
    var paper = inv ? '#1e3a34' : '#f3ead7', ink = inv ? '#f26a3d' : '#1e3a34';
    bg(ctx, w, h, paper);
    var s = h / 5, cols = Math.ceil(w / s) + 1, rows = 6;
    var ox = (w - cols * s) / 2, oy = (h - rows * s) / 2;
    var fills = [];
    ctx.lineWidth = s * 0.2; ctx.strokeStyle = ink; ctx.lineCap = 'butt';
    ctx.beginPath();
    for (var j = 0; j < rows; j++) {
      for (var i = 0; i < cols; i++) {
        var rot = (h2(i, j) < 0.5 ? 0 : 1), d = (i + j) * 0.032;
        for (var k = 0; k < 4; k++) { rot += backOut(seg(t, k + d, k + d + 0.3), 1.4); }
        var th = rot * Math.PI / 2, cx = ox + (i + 0.5) * s, cy = oy + (j + 0.5) * s;
        var c = Math.cos(th), sn = Math.sin(th), q = s / 2;
        var c1x = cx + (-q * c + q * sn), c1y = cy + (-q * sn - q * c);
        var c2x = cx + (q * c - q * sn), c2y = cy + (q * sn + q * c);
        ctx.moveTo(c1x + Math.cos(th) * q, c1y + Math.sin(th) * q);
        ctx.arc(c1x, c1y, q, th, th + Math.PI / 2);
        ctx.moveTo(c2x + Math.cos(th + Math.PI) * q, c2y + Math.sin(th + Math.PI) * q);
        ctx.arc(c2x, c2y, q, th + Math.PI, th + Math.PI * 1.5);
        if (h2(i + 50, j) < 0.13) { fills.push([c1x, c1y, th, q]); }
      }
    }
    ctx.stroke();
    ctx.fillStyle = inv ? '#f3ead7' : '#f26a3d';
    for (var f = 0; f < fills.length; f++) {
      var F = fills[f];
      ctx.beginPath(); ctx.moveTo(F[0], F[1]); ctx.arc(F[0], F[1], F[3] * 0.82, F[2], F[2] + Math.PI / 2); ctx.closePath(); ctx.fill();
    }
  });

  // ============ PHOTOGRAPHIC AND COLLAGE ============

  function torn(cx, cy, wd, ht, seed, step) {
    var pts = [], n, k, x, y, j;
    var edges = [[-wd / 2, -ht / 2, wd / 2, -ht / 2], [wd / 2, -ht / 2, wd / 2, ht / 2], [wd / 2, ht / 2, -wd / 2, ht / 2], [-wd / 2, ht / 2, -wd / 2, -ht / 2]];
    for (var e = 0; e < 4; e++) {
      var E = edges[e], len = Math.hypot(E[2] - E[0], E[3] - E[1]);
      n = Math.max(2, Math.round(len / step));
      var nx = -(E[3] - E[1]) / len, ny = (E[2] - E[0]) / len;
      for (k = 0; k < n; k++) {
        j = (h2(seed * 97 + e * 13, k) - 0.5) * step * 0.7;
        x = lerp(E[0], E[2], k / n) + nx * j; y = lerp(E[1], E[3], k / n) + ny * j;
        pts.push(cx + x, cy + y);
      }
    }
    return pts;
  }

  def({
    id: 'paper-collage', name: 'Paper collage', zh: '纸本拼贴',
    idea: 'Torn paper, halftone photographs, masking tape and one bold label, slapped onto kraft board one piece per beat.',
    idea_zh: '撕纸、网点照片、美纹纸胶带和一张醒目的标签，一拍一块地拍在牛皮纸板上。',
    palette: ['#cfbc98', '#f6f2ea', '#1d1b19', '#2d4b8e', '#d2412f', '#f2c14e'],
    type: 'Typewriter-like serif or a bold grotesque on cut labels; never more than one label per shot.',
    type_zh: '剪下的标签上用打字机式衬线或粗怪诞体；每个镜头最多一张标签。',
    motion: 'Each piece slaps on a beat from 122% with a quick settle and a shrinking shadow, the label lands on the bar-2 downbeat, positions boil on twos; pieces are pulled off in reverse.',
    motion_zh: '每块素材在一拍上从122%拍下并迅速落定、阴影收小；标签落在第二小节重拍；位置每两帧微抖；结尾倒序撕走。',
    fits: 'Culture and music, community and team stories, archives and memories, youth campaigns.',
    fits_zh: '文化与音乐、社区与团队故事、档案与回忆、年轻群体的活动。',
    avoid: 'Sleek product launches, finance, tech that must feel precise.',
    avoid_zh: '光滑的产品发布、金融、需要精确感的科技。',
    method: 'code+image', cost: 'mid',
    tags: ['collage', 'photo', 'paper', 'texture', 'warm']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#cfbc98');
    grain(ctx, 0, w, h, u, 0.18, 1);
    var tick = Math.floor(t * 12);
    var pw = w * 0.42, ph = h * 0.62;
    var photo = halftonePhoto('collage-photo', pw - 8 * u, ph - 8 * u, 3.2 * u, 1, '#1d1b19', '#f6f2ea');
    var items = [
      {t0: 0, x: 0.34, y: 0.47, r: -0.05, k: 'photo'},
      {t0: 0.5, x: 0.7, y: 0.27, r: 0.08, k: 'strip'},
      {t0: 1.0, x: 0.73, y: 0.6, r: 0, k: 'circle'},
      {t0: 1.5, x: 0.34, y: 0.47, r: -0.05, k: 'tape'},
      {t0: 2.0, x: 0.62, y: 0.83, r: 0.035, k: 'label'},
      {t0: 2.5, x: 0.12, y: 0.17, r: 0.3, k: 'tri'}
    ];
    var n = items.length;
    for (var i = 0; i < n; i++) {
      var it = items[i];
      if (t < it.t0) { continue; }
      var o0 = 3.45 + (n - 1 - i) * 0.06, out = cubicIn(seg(t, o0, o0 + 0.25));
      if (out >= 1) { continue; }
      var land = expoOut(seg(t, it.t0, it.t0 + 0.14));
      var big = it.k === 'label' ? 1.4 : 1.22;
      var sc = lerp(big, 1, land), rot = it.r + (1 - land) * 0.14 + out * 0.4;
      var jx = (h2(i, tick) - 0.5) * 0.8 * u, jy = (h2(i + 9, tick) - 0.5) * 0.8 * u;
      var sh = lerp(8, 1.6, land) * u;
      ctx.save();
      ctx.translate(it.x * w + jx, it.y * h + jy - out * h * 1.2);
      ctx.rotate(rot); ctx.scale(sc, sc);
      for (var pass = 0; pass < 2; pass++) {
        if (it.k === 'tape' && pass === 0) { continue; }
        ctx.save();
        ctx.fillStyle = 'rgba(40,28,10,0.28)';
        if (pass === 0) { ctx.translate(sh * 0.6, sh); }
        if (it.k === 'photo') {
          if (pass === 1) { ctx.fillStyle = '#f6f2ea'; }
          ctx.beginPath(); poly(ctx, torn(0, 0, pw, ph, 3, 4 * u)); ctx.fill();
          if (pass === 1 && photo) { ctx.drawImage(photo, -pw / 2 + 4 * u, -ph / 2 + 4 * u, pw - 8 * u, ph - 8 * u); }
        } else if (it.k === 'strip') {
          if (pass === 1) { ctx.fillStyle = '#2d4b8e'; }
          ctx.beginPath(); poly(ctx, torn(0, 0, w * 0.4, h * 0.13, 5, 3 * u)); ctx.fill();
        } else if (it.k === 'circle') {
          if (pass === 1) { ctx.fillStyle = '#d2412f'; }
          ctx.beginPath(); disc(ctx, 0, 0, h * 0.17); ctx.fill();
        } else if (it.k === 'tape') {
          ctx.fillStyle = 'rgba(236,226,190,0.82)';
          ctx.save(); ctx.translate(-pw / 2 + 2 * u, -ph / 2 + 2 * u); ctx.rotate(-0.7); ctx.fillRect(-12 * u, -3.5 * u, 24 * u, 7 * u); ctx.restore();
          ctx.save(); ctx.translate(pw / 2 - 2 * u, ph / 2 - 2 * u); ctx.rotate(-0.65); ctx.fillRect(-12 * u, -3.5 * u, 24 * u, 7 * u); ctx.restore();
        } else if (it.k === 'label') {
          ctx.font = 'italic 400 ' + (9 * u).toFixed(2) + 'px ' + SERIF;
          var lw = ctx.measureText('kept, not made').width + 12 * u;
          if (pass === 1) { ctx.fillStyle = '#1d1b19'; }
          ctx.fillRect(-lw / 2, -8 * u, lw, 16 * u);
          if (pass === 1) { ctx.fillStyle = '#f6f2ea'; ctx.textAlign = 'center'; ctx.fillText('kept, not made', 0, 3 * u); }
        } else if (it.k === 'tri') {
          if (pass === 1) { ctx.fillStyle = '#f2c14e'; }
          ctx.beginPath(); ctx.moveTo(0, -h * 0.08); ctx.lineTo(h * 0.07, h * 0.05); ctx.lineTo(-h * 0.07, h * 0.05); ctx.closePath(); ctx.fill();
        }
        ctx.restore();
      }
      ctx.restore();
    }
  });

  def({
    id: 'contact-sheet', name: 'Contact sheet', zh: '印样选片',
    idea: 'The film is a photographer choosing: strips of frames, a loupe gliding over them, a grease-pencil circle on the one, then we push into it.',
    idea_zh: '影片就是摄影师在选片：一条条底片、滑过的放大镜、红蜡笔圈中的那一张，然后推进到它里面。',
    palette: ['#f2f0eb', '#161514', '#8d877c', '#d8301f'],
    type: 'Small condensed sans for edge markings and a handwritten red mark; titles live inside the chosen frame.',
    type_zh: '片边标记用小号窄体无衬线，红色手写标记；标题放在被选中的画格里。',
    motion: 'A slow glide of the loupe, the pencil circle completes exactly on the bar-2 downbeat, a cubic push-in fills the screen with the chosen frame, then a pull back.',
    motion_zh: '放大镜缓慢滑动；红笔圈恰好在第二小节重拍闭合；三次缓动推进到选中画格满屏，再拉回。',
    fits: 'Team and people films, photography and archives, case studies, stories about choosing.',
    fits_zh: '团队与人物片、摄影与档案、案例研究、讲“如何选择”的故事。',
    avoid: 'Projects without real photography (it depends on good frames), very fast cutting.',
    avoid_zh: '没有真实照片的项目（依赖好照片）、极快的剪辑。',
    method: 'code+image', cost: 'mid',
    tags: ['photo', 'editorial', 'light', 'story', 'people']
  }, function (ctx, t, w, h, u) {
    var rowsY = [0.08, 0.38, 0.68], sh = h * 0.27, x0 = w * 0.05, sw = w * 0.9;
    var band = sh * 0.16, gap = 2.4 * u, fw = (sw - gap * 6) / 5, fh = sh - band * 2;
    function frameRect(r, c) { return [x0 + gap + c * (fw + gap), h * rowsY[r] + band, fw, fh]; }
    function sheet() {
      bg(ctx, w, h, '#f2f0eb');
      for (var r = 0; r < 3; r++) {
        var y = h * rowsY[r];
        ctx.fillStyle = '#161514'; ctx.fillRect(x0, y, sw, sh);
        ctx.fillStyle = '#6b665e';
        for (var hx = x0 + 3 * u; hx < x0 + sw - 3 * u; hx += 6 * u) {
          ctx.fillRect(hx, y + band * 0.3, 2.6 * u, band * 0.42);
          ctx.fillRect(hx, y + sh - band * 0.72, 2.6 * u, band * 0.42);
        }
        for (var c = 0; c < 5; c++) {
          var F = frameRect(r, c), k = r * 5 + c;
          var sky = 150 + Math.floor(h2(k, 1) * 70), gr = 40 + Math.floor(h2(k, 2) * 50);
          var hz = F[1] + F[3] * (0.45 + 0.3 * h2(k, 3));
          ctx.fillStyle = 'rgb(' + sky + ',' + (sky - 4) + ',' + (sky - 10) + ')'; ctx.fillRect(F[0], F[1], F[2], F[3]);
          ctx.fillStyle = 'rgb(' + gr + ',' + gr + ',' + (gr - 3) + ')'; ctx.fillRect(F[0], hz, F[2], F[1] + F[3] - hz);
          var fx = F[0] + F[2] * (0.2 + 0.6 * h2(k, 4)), fhh = F[3] * (0.2 + 0.35 * h2(k, 5));
          ctx.fillStyle = 'rgb(' + (gr - 20) + ',' + (gr - 20) + ',' + (gr - 22) + ')';
          if (h2(k, 6) < 0.5) { ctx.fillRect(fx, hz - fhh, F[2] * 0.08, fhh); ctx.beginPath(); disc(ctx, fx + F[2] * 0.04, hz - fhh - F[2] * 0.04, F[2] * 0.045); ctx.fill(); }
          else { ctx.fillRect(fx, hz - fhh, F[2] * 0.22, fhh); }
          if (h2(k, 7) < 0.6) { ctx.fillStyle = 'rgba(255,252,240,0.8)'; ctx.beginPath(); disc(ctx, F[0] + F[2] * (0.15 + 0.7 * h2(k, 8)), F[1] + F[3] * 0.22, F[3] * 0.07); ctx.fill(); }
          if (k === 7) {
            ctx.fillStyle = 'rgba(255,250,235,0.95)';
            ctx.font = 'italic 400 ' + (F[3] * 0.17).toFixed(2) + 'px ' + SERIF; ctx.textAlign = 'left';
            ctx.fillText('the one', F[0] + F[2] * 0.07, F[1] + F[3] * 0.9);
          }
        }
      }
    }
    var C = frameRect(1, 2), fcx = C[0] + C[2] / 2, fcy = C[1] + C[3] / 2;
    var Z = cubicInOut(seg(t, 2.35, 3.2)) - cubicInOut(seg(t, 3.55, 3.98));
    var sZ = Math.max(w / C[2], h / C[3]) * 1.02, sc = Math.pow(sZ, Z);
    ctx.save();
    ctx.translate(w / 2, h / 2); ctx.scale(sc, sc);
    ctx.translate(-lerp(w / 2, fcx, Math.min(1, Z * 1.2)), -lerp(h / 2, fcy, Math.min(1, Z * 1.2)));
    sheet();
    var gp = seg(t, 1.5, 2.0), ga = 1 - seg(t, 3.55, 3.8);
    if (gp > 0 && ga > 0) {
      ctx.strokeStyle = '#d8301f'; ctx.globalAlpha = 0.9 * ga; ctx.lineWidth = 2.1 * u; ctx.lineCap = 'round';
      ctx.beginPath();
      var steps = Math.floor(48 * cubicOut(gp) * 1.12);
      for (var s = 0; s <= steps; s++) {
        var a = -2.2 + s / 48 * TAU, rr = 1 + 0.05 * Math.sin(s * 0.7) + s / 48 * 0.06;
        var px = fcx + Math.cos(a) * C[2] * 0.62 * rr, py = fcy + Math.sin(a) * C[3] * 0.74 * rr;
        if (s === 0) { ctx.moveTo(px, py); } else { ctx.lineTo(px, py); }
      }
      ctx.stroke();
      ctx.globalAlpha = 1;
    }
    ctx.restore();
    var la = sat(1 - seg(t, 2.05, 2.3) + seg(t, 3.75, 4));
    if (la > 0) {
      var A = frameRect(0, 1), B = frameRect(2, 3);
      var m1 = cubicInOut(seg(t, 0, 0.8)), m2 = expoOut(seg(t, 0.8, 1.45));
      var lx = lerp(lerp(A[0] + A[2] / 2, B[0] + B[2] / 2, m1), fcx, m2);
      var ly = lerp(lerp(A[1] + A[3] / 2, B[1] + B[3] / 2, m1), fcy, m2);
      var LR = h * 0.15;
      ctx.save();
      ctx.globalAlpha = la;
      ctx.beginPath(); disc(ctx, lx, ly, LR); ctx.clip();
      ctx.translate(lx, ly); ctx.scale(1.9, 1.9); ctx.translate(-lx, -ly);
      sheet();
      ctx.restore();
      ctx.save(); ctx.globalAlpha = la;
      ctx.strokeStyle = '#2a2826'; ctx.lineWidth = 2.6 * u; ctx.beginPath(); disc(ctx, lx, ly, LR); ctx.stroke();
      ctx.strokeStyle = 'rgba(255,255,255,0.5)'; ctx.lineWidth = 0.8 * u; ctx.beginPath(); ctx.arc(lx, ly, LR - 2.4 * u, 3.6, 4.6); ctx.stroke();
      ctx.restore();
    }
  });

  def({
    id: 'photocopy', name: 'Photocopy zine', zh: '复印小志',
    idea: 'Black toner on cheap paper: every beat is a new generation of the copy, a little blacker, a little crooked, scanned by the copier light.',
    idea_zh: '廉价纸上的黑色碳粉：每一拍都是复印的新一代，更黑一点、更歪一点，被复印机的光扫过。',
    palette: ['#f3f2ee', '#111111', '#c9f0d6'],
    type: 'A heavy grotesque, blown up until its edges fill in; typewriter for small notes.',
    type_zh: '粗怪诞体放大到边缘糊起；小字用打字机体。',
    motion: 'Hard stutter: the layout jumps on every beat (no easing), the scan light sweeps on bars, a two-frame negative flash on the bar-2 downbeat.',
    motion_zh: '硬顿挫：版面每拍跳一下（不缓动），扫描光在小节上扫过，第二小节重拍闪两帧负片。',
    fits: 'Music, subculture, protest and grassroots messages, raw behind-the-scenes, social.',
    fits_zh: '音乐、亚文化、抗议与草根信息、粗粝的幕后、社媒。',
    avoid: 'Premium and corporate tones, long reading, colour-led brands.',
    avoid_zh: '高端与企业调性、长篇阅读、以色彩为主的品牌。',
    method: 'code+image', cost: 'low',
    tags: ['photo', 'mono', 'texture', 'raw', 'fast']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#f3f2ee');
    var gen = Math.floor(t / 0.5), r = rng(gen * 131 + 7);
    var ox = (r() - 0.5) * 5 * u, oy = (r() - 0.5) * 5 * u, rot = (r() - 0.5) * 0.035;
    var pw = w * 0.4, ph = h * 0.7;
    var photo = halftonePhoto('copy-photo', pw, ph, 4.2 * u, 4, '#111', '#f3f2ee');
    ctx.save();
    ctx.translate(w / 2 + ox, h / 2 + oy); ctx.rotate(rot); ctx.translate(-w / 2, -h / 2);
    if (photo) { ctx.drawImage(photo, w * 0.07, h * 0.15, pw, ph); }
    ctx.strokeStyle = '#111'; ctx.lineWidth = 1.4 * u; ctx.strokeRect(w * 0.07, h * 0.15, pw, ph);
    ctx.fillStyle = '#111'; ctx.strokeStyle = '#111'; ctx.lineJoin = 'round';
    ctx.lineWidth = (0.4 + gen * 0.32) * u;
    var size = fit(ctx, 'AGAIN', 900, SANS, w * 0.42, h * 0.27);
    ctx.fillText('SAME', w * 0.53, h * 0.42); ctx.strokeText('SAME', w * 0.53, h * 0.42);
    ctx.fillText('AGAIN', w * 0.53, h * 0.42 + size * 0.95); ctx.strokeText('AGAIN', w * 0.53, h * 0.42 + size * 0.95);
    font(ctx, 400, 5.4 * u, MONO);
    ctx.fillText('copy of a copy of a copy', w * 0.53, h * 0.84);
    ctx.restore();
    var lid = ctx.createLinearGradient(0, 0, w * 0.06, 0);
    lid.addColorStop(0, 'rgba(10,10,10,' + (0.5 + gen * 0.04) + ')'); lid.addColorStop(1, 'rgba(10,10,10,0)');
    ctx.fillStyle = lid; ctx.fillRect(0, 0, w * 0.06, h);
    grain(ctx, gen, w, h, u, 1, 1, 'toner');
    var sweep = t < 2 ? seg(t, 0, 0.45) : seg(t, 2.05, 2.5);
    if (sweep > 0 && sweep < 1) {
      var sy = h * cubicInOut(sweep);
      var lg = ctx.createLinearGradient(0, sy - 14 * u, 0, sy + 2 * u);
      lg.addColorStop(0, 'rgba(201,240,214,0)'); lg.addColorStop(1, 'rgba(201,240,214,0.75)');
      ctx.fillStyle = lg; ctx.fillRect(0, sy - 14 * u, w, 16 * u);
      ctx.fillStyle = 'rgba(255,255,255,0.95)'; ctx.fillRect(0, sy, w, 1.4 * u);
    }
    if (t >= 2 && t < 2.067) {
      ctx.globalCompositeOperation = 'difference'; ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, w, h);
    }
  });

  // ============ 3D AND MATERIAL (drawn in 2D) ============

  function shade(hex, k) {
    var n = parseInt(hex.slice(1), 16), rr = n >> 16, gg = (n >> 8) & 255, bb = n & 255;
    function f(c) { return Math.round(k > 0 ? c + (255 - c) * k : c * (1 + k)); }
    return 'rgb(' + f(rr) + ',' + f(gg) + ',' + f(bb) + ')';
  }

  def({
    id: 'soft-clay', name: 'Soft clay', zh: '软黏土',
    idea: 'Chunky matte clay shapes that bounce, squash and stretch on the beat; tactile, friendly, a little silly.',
    idea_zh: '敦实的哑光黏土形状随拍弹跳、挤压与拉伸；有手感、亲切、带点憨。',
    palette: ['#eadfd2', '#e58b6b', '#f3c46b', '#7fb2a3', '#3f3a36'],
    type: 'A rounded bold sans, as if it were made of the same clay.',
    type_zh: '圆体粗字，像用同一种黏土捏成。',
    motion: 'Parabolic bounces locked to beats; squash on contact (stretch in flight), the big ball lands on the bar-2 downbeat and the others squash in sympathy.',
    motion_zh: '抛物线弹跳锁在拍点上；触地挤压、空中拉伸；大球在第二小节重拍落地，其他形状随之一挤。',
    fits: 'Consumer apps, kids and family, food, friendly explainers, onboarding.',
    fits_zh: '消费类应用、儿童与家庭、食品、亲切的讲解与新手引导。',
    avoid: 'Serious finance or health, luxury, data-heavy pieces.',
    avoid_zh: '严肃的金融或医疗、奢侈品、数据密集的内容。',
    method: '3D', cost: 'high',
    tags: ['3d', 'material', 'playful', 'warm', 'bouncy']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#eadfd2');
    var floor = h * 0.8;
    ctx.fillStyle = '#ddcfbf'; ctx.fillRect(0, floor, w, h - floor);
    var objs = [
      {x: 0.24, r: 0.1, col: '#e58b6b', per: 1, ph: 0, H: 0.34, k: 'cube'},
      {x: 0.78, r: 0.085, col: '#7fb2a3', per: 1, ph: 0.5, H: 0.3, k: 'pill'},
      {x: 0.52, r: 0.17, col: '#f3c46b', per: 4, ph: 2, H: 1.15, k: 'ball'}
    ];
    var hitWob = t >= 2 ? decay(t, 2, 0.1) * Math.cos((t - 2) * 45) : 0;
    for (var i = 0; i < 3; i++) {
      var o = objs[i], r = o.r * h, x = o.x * w;
      var p = (((t - o.ph) / o.per) % 1 + 1) % 1;
      var hgt = o.H * h * 4 * p * (1 - p);
      var near = Math.min(p, 1 - p) * o.per;
      var c = sat(1 - near / 0.07);
      var v = Math.abs(1 - 2 * p);
      var sy = 1 - 0.3 * c + 0.12 * v * (1 - c), sx = 1 / Math.sqrt(sy);
      if (o.k !== 'ball') { sy -= 0.12 * hitWob; sx += 0.1 * hitWob; }
      var sa = 0.28 * sat(1 - hgt / (h * 0.6));
      ctx.fillStyle = 'rgba(70,50,30,' + sa.toFixed(3) + ')';
      ctx.beginPath(); ctx.ellipse(x, floor + 1.5 * u, r * 1.1 * (1 - 0.4 * sat(hgt / (h * 0.6))) * sx, r * 0.16, 0, 0, TAU); ctx.fill();
      var cy = floor - r * sy * (o.k === 'pill' ? 1.2 : 1) - hgt;
      var g = ctx.createRadialGradient(x - r * 0.35, cy - r * 0.45 * sy, r * 0.05, x, cy, r * 1.25);
      g.addColorStop(0, shade(o.col, 0.35)); g.addColorStop(0.45, o.col); g.addColorStop(1, shade(o.col, -0.32));
      ctx.fillStyle = g;
      ctx.beginPath();
      if (o.k === 'ball') { ctx.ellipse(x, cy, r * sx, r * sy, 0, 0, TAU); }
      else if (o.k === 'cube') { rrect(ctx, x - r * sx, cy - r * sy, 2 * r * sx, 2 * r * sy, r * 0.45); }
      else { rrect(ctx, x - r * 0.75 * sx, cy - r * 1.2 * sy, 1.5 * r * sx, 2.4 * r * sy, r * 0.75); }
      ctx.fill();
    }
    font(ctx, 700, 7 * u, ROUND); ctx.fillStyle = '#3f3a36'; ctx.textAlign = 'left';
    ctx.globalAlpha = 0.85; ctx.fillText('squish', w * 0.06, h * 0.93);
    ctx.globalAlpha = 1;
    grain(ctx, 0, w, h, u, 0.07, 1);
  });

  def({
    id: 'frosted-glass', name: 'Frosted glass', zh: '磨砂玻璃',
    idea: 'Warm colour light behind sheets of frosted glass; panes glide over it and soften whatever they cover.',
    idea_zh: '磨砂玻璃后面是温暖的色光；玻璃片滑过，柔化它覆盖的一切。',
    palette: ['#e6e1d8', '#f0a35e', '#e7684f', '#2f7f7a', '#2a2a2a'],
    type: 'A clean grotesque in dark ink on the glass, medium weight, generous size.',
    type_zh: '玻璃上用深色中等字重的干净怪诞体，字号舒展。',
    motion: 'Inertial glides (cubic out, about a beat long), panes staggered by an eighth, the front pane arrives exactly on the bar-2 downbeat; colours drift slowly underneath.',
    motion_zh: '惯性滑行（三次缓出，约一拍），玻璃片错开八分音符；最前一片恰在第二小节重拍到位；底下的颜色缓慢漂移。',
    fits: 'Software and product UI stories, wellness, modern brands that want calm and depth.',
    fits_zh: '软件与产品界面故事、健康、追求安静与层次的现代品牌。',
    avoid: 'Gritty or handmade tones; overuse makes it look like a template.',
    avoid_zh: '粗粝或手作的调性；用多了会像模板。',
    method: 'code', cost: 'mid',
    tags: ['material', 'glass', 'calm', 'light', 'ui']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#e6e1d8');
    var ph = TAU * t / 4;
    var blobs = [
      [0.3 + 0.05 * Math.sin(ph), 0.38, 0.5, '240,163,94'],
      [0.64, 0.66 + 0.06 * Math.cos(ph), 0.42, '231,104,79'],
      [0.8 + 0.04 * Math.cos(ph + 1), 0.22, 0.32, '47,127,122']
    ];
    function paint(spread, dx, dy, alpha) {
      for (var i = 0; i < blobs.length; i++) {
        var B = blobs[i], x = B[0] * w + dx, y = B[1] * h + dy, R = B[2] * h * spread;
        var g = ctx.createRadialGradient(x, y, 0, x, y, R);
        g.addColorStop(0, 'rgba(' + B[3] + ',' + alpha + ')'); g.addColorStop(1, 'rgba(' + B[3] + ',0)');
        ctx.fillStyle = g; ctx.fillRect(x - R, y - R, 2 * R, 2 * R);
      }
    }
    paint(1, 0, 0, 0.95);
    var panes = [
      {x: 0.1, y: 0.16, w: 0.38, h: 0.58, t0: 0, from: -1},
      {x: 0.4, y: 0.34, w: 0.48, h: 0.52, t0: 0.25, from: 1},
      {x: 0.6, y: 0.1, w: 0.26, h: 0.2, t0: 1.7, from: -1}
    ];
    for (var k = 0; k < panes.length; k++) {
      var P = panes[k];
      var inP = P.t0 === 1.7 ? expoOut(seg(t, 1.72, 2.0)) : cubicOut(seg(t, P.t0, P.t0 + 0.6));
      var outP = cubicIn(seg(t, 3.35 + k * 0.12, 3.75 + k * 0.12));
      var dx = (1 - inP) * P.from * w * 0.9 + outP * w * 1.1;
      var x = P.x * w + dx, y = P.y * h, pw = P.w * w, phh = P.h * h, rad = 5 * u;
      if (x > w || x + pw < 0) { continue; }
      ctx.fillStyle = 'rgba(60,40,20,0.08)';
      ctx.beginPath(); rrect(ctx, x + 1.5 * u, y + 3 * u, pw, phh, rad); ctx.fill();
      ctx.save();
      ctx.beginPath(); rrect(ctx, x, y, pw, phh, rad); ctx.clip();
      ctx.fillStyle = '#ebe6de'; ctx.fillRect(x, y, pw, phh);
      paint(1.5, -dx * 0.08 + 4 * u, 3 * u, 0.6);
      ctx.fillStyle = 'rgba(255,255,255,0.3)'; ctx.fillRect(x, y, pw, phh);
      var hl = ctx.createLinearGradient(x, y, x, y + phh);
      hl.addColorStop(0, 'rgba(255,255,255,0.35)'); hl.addColorStop(0.25, 'rgba(255,255,255,0)');
      ctx.fillStyle = hl; ctx.fillRect(x, y, pw, phh);
      ctx.restore();
      ctx.strokeStyle = 'rgba(255,255,255,0.75)'; ctx.lineWidth = 0.8 * u;
      ctx.beginPath(); rrect(ctx, x + 0.4 * u, y + 0.4 * u, pw - 0.8 * u, phh - 0.8 * u, rad); ctx.stroke();
      if (k === 1) {
        ctx.fillStyle = '#2a2a2a'; ctx.textAlign = 'left';
        fit(ctx, 'Layered', 600, SANS, pw * 0.7, h * 0.12);
        ctx.fillText('Layered', x + 8 * u, y + phh - 18 * u);
        font(ctx, 400, 5.6 * u, SANS); ctx.globalAlpha = 0.7;
        ctx.fillText('clarity, softly', x + 8.5 * u, y + phh - 8 * u);
        ctx.globalAlpha = 1;
      }
    }
  });

  def({
    id: 'liquid-chrome', name: 'Liquid chrome', zh: '液态金属',
    idea: 'Heavy letters in polished chrome on black, reflecting a warm horizon; a hard specular sweep crosses them on the hit.',
    idea_zh: '黑底上抛光金属质感的粗重字母，映着温暖的地平线；重拍时一道锐利高光扫过。',
    palette: ['#0b0b0c', '#f4f4f2', '#2a2b2e', '#e9d9bf', '#8d847a'],
    type: 'An ultra-bold or extended grotesque, few letters, big; small tracked caps for the rest.',
    type_zh: '超粗或宽体怪诞体，字少而大；其余用小号加字距大写。',
    motion: 'Letters unfold vertically on sixteenths with a back-out, the reflection band drifts slowly, a specular sweep crosses in six frames on the bar-2 downbeat; letters fold away to a line.',
    motion_zh: '字母按十六分音符纵向展开并回弹；反射带缓慢漂移；第二小节重拍一道高光六帧扫过；结尾字母收成一条线。',
    fits: 'Music releases, fashion, automotive and hardware launches, bold event titles.',
    fits_zh: '音乐发行、时尚、汽车与硬件发布、醒目的活动标题。',
    avoid: 'Warm human stories, sustainability, anything that should feel modest.',
    avoid_zh: '温暖的人文故事、可持续议题、需要低调的内容。',
    method: '3D', cost: 'high',
    tags: ['3d', 'material', 'dark', 'bold', 'type']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#0b0b0c');
    var work = cached('chrome-work', w, h, function () {});
    var word = 'FORM';
    var g = work ? work.getContext('2d') : ctx;
    if (work) { g.setTransform(1, 0, 0, 1, 0, 0); g.globalCompositeOperation = 'source-over'; g.clearRect(0, 0, work.width, work.height); g.scale(work.width / w, work.height / h); }
    var size = fit(g, word, 900, SANS, w * 0.8, h * 0.46);
    var tw = g.measureText(word).width, x = (w - tw) / 2, base = h * 0.56, top = base - size * 0.74;
    var s = 0.06 * Math.sin(TAU * t / 4);
    var lg = g.createLinearGradient(0, top, 0, base);
    var stops = [[0, '#f4f4f2'], [0.32 + s, '#a9abae'], [0.48 + s, '#2a2b2e'], [0.52 + s, '#5a5046'], [0.56 + s, '#e9d9bf'], [0.78, '#8d847a'], [1, '#e2ddd6']];
    for (var i = 0; i < stops.length; i++) { lg.addColorStop(clamp(stops[i][0], 0, 1), stops[i][1]); }
    g.fillStyle = lg; g.textAlign = 'left'; g.textBaseline = 'alphabetic';
    var cx = x;
    for (var k = 0; k < word.length; k++) {
      var ch = word[k], cw = g.measureText(ch).width;
      var sy = backOut(seg(t, k * 0.125, k * 0.125 + 0.32), 1.8) * (1 - cubicIn(seg(t, 3.45 + k * 0.06, 3.75 + k * 0.06)));
      if (sy > 0.001) {
        var mid = base - size * 0.37;
        g.save(); g.translate(0, mid); g.scale(1, sy); g.translate(0, -mid);
        g.fillText(ch, cx, base);
        g.restore();
      }
      cx += cw;
    }
    var sw = seg(t, 2, 2.2);
    if (sw > 0 && sw < 1) {
      g.globalCompositeOperation = 'source-atop';
      var sx = lerp(-0.3 * w, 1.3 * w, sw);
      var sg = g.createLinearGradient(sx - 0.12 * w, 0, sx + 0.12 * w, 0);
      sg.addColorStop(0, 'rgba(255,255,255,0)'); sg.addColorStop(0.5, 'rgba(255,255,255,0.95)'); sg.addColorStop(1, 'rgba(255,255,255,0)');
      g.fillStyle = sg; g.fillRect(0, 0, w, h);
      g.globalCompositeOperation = 'source-over';
    }
    if (work) {
      ctx.drawImage(work, 0, 0, w, h);
      ctx.save(); ctx.globalAlpha = 0.2;
      ctx.translate(0, base * 2 + 2 * u); ctx.scale(1, -1);
      ctx.drawImage(work, 0, 0, w, h);
      ctx.restore();
      var fade = ctx.createLinearGradient(0, base, 0, base + size * 0.5);
      fade.addColorStop(0, 'rgba(11,11,12,0.2)'); fade.addColorStop(1, 'rgba(11,11,12,1)');
      ctx.fillStyle = fade; ctx.fillRect(0, base + 1, w, h - base);
    }
    ctx.fillStyle = '#2a2b2e'; ctx.fillRect(w * 0.1, base + 1.5 * u, w * 0.8, 0.5 * u);
    font(ctx, 500, 5 * u, SANS); ctx.fillStyle = '#8d847a'; ctx.textAlign = 'center';
    track(ctx, 'SURFACE STUDY', w / 2, h * 0.9, 2.4 * u);
  });

  def({
    id: 'iso-blocks', name: 'Iso blocks', zh: '等距方块',
    idea: 'A small isometric world built block by block: things drop in, stack and settle, the tallest piece rises on the hit.',
    idea_zh: '一块块搭起来的等距小世界：方块落下、堆叠、站稳，最高的一块在重拍升起。',
    palette: ['#efe9df', '#e07a5f', '#f2cc8f', '#3d7a78', '#2b2d42'],
    type: 'A friendly geometric sans; labels sit on the ground plane in isometric if used.',
    type_zh: '友好的几何无衬线；如需标签，按等距透视贴在地面上。',
    motion: 'Blocks drop on sixteenths with a springy landing, back to front; the tower grows with a back-out to land on the bar-2 downbeat; everything sinks back into the ground at the end.',
    motion_zh: '方块按十六分音符由后往前落下、弹性着地；塔楼回弹生长，在第二小节重拍到位；结尾全部沉回地面。',
    fits: 'Platforms and infrastructure, how-it-works explainers, cities and logistics, B2B products.',
    fits_zh: '平台与基础设施、原理讲解、城市与物流、B2B产品。',
    avoid: 'Emotional or human stories; the style is cool and diagrammatic.',
    avoid_zh: '情感或人物故事；这种风格冷静而偏图解。',
    method: 'code', cost: 'low',
    tags: ['3d', 'diagram', 'geometric', 'light', 'build']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#efe9df');
    var cw = h * 0.105, ch = cw * 0.5, hh = cw * 0.66, ox = w * 0.5, oy = h * 0.3;
    function P(i, j, k) { return [ox + (i - j) * cw, oy + (i + j) * ch - k * hh]; }
    ctx.strokeStyle = '#ddd3c4'; ctx.lineWidth = 0.6 * u;
    ctx.beginPath();
    for (var g = 0; g <= 6; g++) {
      var a = P(g, 0, 0), b = P(g, 6, 0), c = P(0, g, 0), d = P(6, g, 0);
      ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.moveTo(c[0], c[1]); ctx.lineTo(d[0], d[1]);
    }
    ctx.stroke();
    var pal = [['#ec9479', '#c8644a', '#a24f3a'], ['#f6d9a6', '#ddb375', '#c09659'], ['#54918f', '#2f6462', '#244f4d'], ['#4a4d66', '#2b2d42', '#1f2033']];
    var blocks = [[0, 0, 1, 0], [1, 0, 2, 1], [2, 0, 1, 2], [0, 1, 1, 1], [3, 0, 1, 0], [1, 1, 1, 2], [0, 2, 2, 2], [2, 1, 1, 1], [1, 2, 1, 0], [4, 1, 1, 2], [2, 2, 1, 0], [0, 3, 1, 1], [3, 2, 1, 1], [1, 4, 1, 2], [3, 3, 4, 3]];
    var n = blocks.length, order = [];
    for (var o = 0; o < n; o++) { order.push(o); }
    order.sort(function (a1, a2) { return (blocks[a1][0] + blocks[a1][1]) - (blocks[a2][0] + blocks[a2][1]) || a1 - a2; });
    for (var oi = 0; oi < n; oi++) {
      var q = order[oi];
      var B = blocks[q], tower = q === n - 1;
      var t0 = q * 0.11, dy = 0, kh = B[2];
      if (tower) { kh = B[2] * backOut(seg(t, 1.78, 2.0), 1.4); }
      else { if (t < t0) { continue; } dy = (1 - springOut(seg(t, t0, t0 + 0.42), 1.2)) * -h * 0.9; }
      var sink = 1 - cubicIn(seg(t, 3.35 + (n - q) * 0.025, 3.7 + (n - q) * 0.025));
      kh *= sink;
      if (kh <= 0.01) { continue; }
      var i = B[0], j = B[1], col = pal[B[3]];
      ctx.save(); ctx.translate(0, dy);
      var t1 = P(i, j, kh), t2 = P(i + 1, j, kh), t3 = P(i + 1, j + 1, kh), t4 = P(i, j + 1, kh);
      var b2 = P(i + 1, j, 0), b3 = P(i + 1, j + 1, 0), b4 = P(i, j + 1, 0);
      ctx.fillStyle = col[1]; ctx.beginPath(); poly(ctx, [t4[0], t4[1], t3[0], t3[1], b3[0], b3[1], b4[0], b4[1]]); ctx.fill();
      ctx.fillStyle = col[2]; ctx.beginPath(); poly(ctx, [t2[0], t2[1], t3[0], t3[1], b3[0], b3[1], b2[0], b2[1]]); ctx.fill();
      ctx.fillStyle = col[0]; ctx.beginPath(); poly(ctx, [t1[0], t1[1], t2[0], t2[1], t3[0], t3[1], t4[0], t4[1]]); ctx.fill();
      ctx.restore();
    }
  });

  // ============ DATA AND DIAGRAM ============

  def({
    id: 'data-editorial', name: 'Data editorial', zh: '数据新闻',
    idea: 'Newsroom chart craft: a calm grid, bars that grow in sequence and one annotated moment that carries the story.',
    idea_zh: '新闻编辑部的图表手艺：安静的网格、依次生长的柱子，以及承载故事的一处标注。',
    palette: ['#f7f5f0', '#1c1c1c', '#b9b4aa', '#d1462f', '#efe6dc'],
    type: 'A bold serif headline, a small sans for axes and notes, tabular figures for real numbers.',
    type_zh: '粗衬线标题，坐标轴和注释用小号无衬线，真实数字用等宽数字。',
    motion: 'Baseline first, bars on eighth notes with expo-out, the key bar lands on the bar-2 downbeat, the annotation draws after it; everything retracts to the baseline.',
    motion_zh: '先画基线，柱子按八分音符指数缓出生长，关键柱落在第二小节重拍，随后画出标注；结尾全部收回基线。',
    fits: 'Results, reports, impact stories, investor and leadership films with real figures.',
    fits_zh: '成果、报告、影响力故事、带真实数据的投资人与管理层影片。',
    avoid: 'Films without real numbers (never invent data for the look).',
    avoid_zh: '没有真实数字的影片（绝不为了好看而编数据）。',
    method: 'code', cost: 'low',
    tags: ['data', 'editorial', 'light', 'clear', 'corporate']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#f7f5f0');
    var out = cubicIn(seg(t, 3.45, 3.85));
    var x0 = w * 0.1, x1 = w * 0.9, base = h * 0.84, top = h * 0.32;
    ctx.globalAlpha = 1 - out;
    font(ctx, 700, 10.5 * u, SERIF); ctx.fillStyle = '#1c1c1c'; ctx.textAlign = 'left';
    ctx.fillText('Where it turns', x0, h * 0.15);
    font(ctx, 400, 5.6 * u, SANS); ctx.fillStyle = '#7d786f';
    ctx.fillText('One series, one turn', x0, h * 0.22);
    ctx.globalAlpha = 1;
    var gl = expoOut(seg(t, 0, 0.3)) * (1 - out);
    ctx.strokeStyle = '#dcd7cd'; ctx.lineWidth = 0.6 * u;
    ctx.beginPath();
    for (var g = 1; g <= 3; g++) { var gy = lerp(base, top, g / 3); if (gl > 0) { dashed(ctx, [x0, gy, lerp(x0, x1, gl), gy], [2 * u, 2 * u]); } }
    ctx.stroke();
    var vals = [0.3, 0.36, 0.33, 0.41, 0.39, 0.45, 0.5, 0.94], n = vals.length;
    var slot = (x1 - x0) / n, bw = slot * 0.56;
    var hl = expoOut(seg(t, 2, 2.2)) * (1 - out);
    ctx.fillStyle = '#efe6dc'; ctx.globalAlpha = hl;
    ctx.fillRect(x0 + (n - 1) * slot, top - 6 * u, slot, base - top + 6 * u);
    ctx.globalAlpha = 1;
    for (var i = 0; i < n; i++) {
      var last = i === n - 1;
      var grow = last ? expoOut(seg(t, 1.8, 2.0)) : expoOut(seg(t, 0.25 + i * 0.125, 0.55 + i * 0.125));
      grow *= 1 - cubicIn(seg(t, 3.3 + (n - i) * 0.03, 3.6 + (n - i) * 0.03));
      var bh = (base - top) * vals[i] * grow;
      ctx.fillStyle = last ? '#d1462f' : '#b9b4aa';
      ctx.fillRect(x0 + i * slot + (slot - bw) / 2, base - bh, bw, bh);
    }
    ctx.fillStyle = '#1c1c1c';
    ctx.fillRect(x0, base, (x1 - x0) * expoOut(seg(t, 0, 0.35)) * (1 - out), 1 * u);
    var an = expoOut(seg(t, 2.1, 2.4)) * (1 - out);
    if (an > 0) {
      var bx = x0 + (n - 1) * slot + slot / 2, by = base - (base - top) * vals[n - 1];
      var ex = bx - slot * 2.2, ey = by + 4 * u;
      ctx.strokeStyle = '#1c1c1c'; ctx.lineWidth = 0.7 * u;
      ctx.beginPath(); ctx.moveTo(bx - bw / 2 - 1.5 * u, by + 2 * u); ctx.lineTo(lerp(bx - bw / 2 - 1.5 * u, ex, an), lerp(by + 2 * u, ey, an)); ctx.stroke();
      ctx.globalAlpha = an * (1 - out);
      ctx.font = 'italic 400 ' + (7.4 * u).toFixed(2) + 'px ' + SERIF; ctx.fillStyle = '#1c1c1c'; ctx.textAlign = 'right';
      ctx.fillText('the turn', ex - 2 * u, ey + 2.5 * u);
      ctx.globalAlpha = 1;
    }
  });

  def({
    id: 'living-diagram', name: 'Living diagram', zh: '活体图解',
    idea: 'A system diagram that comes alive: nodes grow out from a hub, links draw themselves and signals travel along them on the beat.',
    idea_zh: '会呼吸的系统图：节点从中心长出，连线自己画出，信号随拍在线上流动。',
    palette: ['#10161c', '#c9d3da', '#ffb547', '#4e5d69'],
    type: 'A monospace for node labels, lowercase, small; one sans for the occasional title.',
    type_zh: '节点标签用小写小号等宽字；偶尔的标题用一种无衬线。',
    motion: 'Nodes pop out from the hub on sixteenths with a back-out, links draw outward, a signal pulse runs along some links on every beat; the hub fires and rings on the bar-2 downbeat.',
    motion_zh: '节点按十六分音符从中心回弹弹出，连线向外画出，每拍有信号沿部分连线奔跑；第二小节重拍中心点亮并扩散一圈。',
    fits: 'Software, AI and data platforms, processes and workflows, org and team structures.',
    fits_zh: '软件、AI与数据平台、流程与工作流、组织与团队结构。',
    avoid: 'Consumer emotion, food and lifestyle; it gets cold if nothing human appears.',
    avoid_zh: '消费情感、餐饮与生活方式；若没有人的元素会显得冷。',
    method: 'code', cost: 'low',
    tags: ['diagram', 'tech', 'dark', 'system', 'data']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#10161c');
    var N = [[0.5, 0.5], [0.3, 0.3], [0.27, 0.72], [0.72, 0.27], [0.76, 0.7], [0.42, 0.13], [0.6, 0.88], [0.1, 0.5], [0.9, 0.47], [0.13, 0.86], [0.88, 0.12], [0.12, 0.16], [0.86, 0.88]];
    var E = [[0, 1], [0, 2], [0, 3], [0, 4], [1, 5], [1, 7], [2, 7], [2, 9], [3, 10], [3, 8], [4, 8], [4, 6], [6, 2], [1, 11], [4, 12], [5, 3]];
    var out = cubicIn(seg(t, 3.45, 3.9));
    function at(k) { return [N[k][0] * w, N[k][1] * h]; }
    function born(k) {
      var d = Math.hypot(N[k][0] - 0.5, (N[k][1] - 0.5) * h / w);
      return k === 0 ? 0 : 0.125 + Math.floor(d / 0.09) * 0.125 + (k % 2) * 0.0625;
    }
    ctx.lineWidth = 0.8 * u; ctx.lineCap = 'round';
    for (var e = 0; e < E.length; e++) {
      var a = at(E[e][0]), b = at(E[e][1]), t0 = born(E[e][1]);
      var p = cubicOut(seg(t, t0, t0 + 0.3)) * (1 - out);
      if (p <= 0) { continue; }
      ctx.strokeStyle = 'rgba(201,211,218,0.45)';
      ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(lerp(a[0], b[0], p), lerp(a[1], b[1], p)); ctx.stroke();
      var bi = Math.floor(t / 0.5);
      if ((e + bi) % 3 === 0 && p >= 1) {
        var q = seg(t, bi * 0.5, bi * 0.5 + 0.42);
        if (q > 0 && q < 1) {
          var qq = cubicInOut(q);
          ctx.fillStyle = '#ffb547';
          ctx.beginPath(); disc(ctx, lerp(a[0], b[0], qq), lerp(a[1], b[1], qq), 1.6 * u); ctx.fill();
        }
      }
    }
    var labels = {7: 'input', 3: 'review', 8: 'ship', 9: 'archive'};
    for (var k = 0; k < N.length; k++) {
      var P = at(k), s = backOut(seg(t, born(k), born(k) + 0.25), 2) * (1 - out);
      if (s <= 0) { continue; }
      var r = (k === 0 ? 7 : k < 5 ? 4 : 2.8) * u * s;
      var fire = k === 0 && t >= 2 && t < 3.45;
      ctx.fillStyle = fire ? '#ffb547' : '#10161c';
      ctx.strokeStyle = fire ? '#ffb547' : '#c9d3da'; ctx.lineWidth = 1 * u;
      ctx.beginPath(); disc(ctx, P[0], P[1], r); ctx.fill(); ctx.stroke();
      if (labels[k] && s > 0.5) {
        font(ctx, 400, 5.2 * u, MONO); ctx.fillStyle = '#8b98a3';
        ctx.textAlign = P[0] > w / 2 ? 'right' : 'left';
        ctx.fillText(labels[k], P[0] + (P[0] > w / 2 ? -1 : 1) * (r + 3 * u), P[1] - r - 2 * u);
      }
    }
    if (t >= 2) {
      var ring = seg(t, 2, 2.6);
      ctx.strokeStyle = 'rgba(255,181,71,' + (0.8 * (1 - ring)).toFixed(3) + ')'; ctx.lineWidth = 1.2 * u;
      ctx.beginPath(); disc(ctx, w * 0.5, h * 0.5, lerp(7, 40, expoOut(ring)) * u); ctx.stroke();
    }
  });

  def({
    id: 'contour-map', name: 'Contour map', zh: '等高线地图',
    idea: 'The story as terrain: hand-drawn contour lines rise ring by ring and a dashed route climbs to the summit on the hit.',
    idea_zh: '把故事画成地形：等高线一圈圈升起，一条虚线路线在重拍时登上山顶。',
    palette: ['#ece5d5', '#9a7a58', '#6e5236', '#a9c2bd', '#c43d2e'],
    type: 'A spaced italic serif in capitals for place names, a small sans for notes.',
    type_zh: '地名用加字距的斜体衬线大写，注释用小号无衬线。',
    motion: 'Contours appear outer to inner on sixteenths, the route draws with an ease-in-out over a bar and reaches the top on the bar-2 downbeat, where a flag pops; a slow drift between.',
    motion_zh: '等高线由外向内按十六分音符出现；路线在一个小节内缓入缓出地画出，在第二小节重拍到达山顶并弹出小旗；其间缓慢漂移。',
    fits: 'Journeys and milestones, strategy and roadmaps, outdoor and travel, company histories.',
    fits_zh: '旅程与里程碑、战略与路线图、户外与旅行、公司历史。',
    avoid: 'Fast hype, product close-ups, abstract tech without a journey.',
    avoid_zh: '快速炒作、产品特写、没有“旅程”的抽象科技。',
    method: 'code', cost: 'low',
    tags: ['diagram', 'map', 'light', 'calm', 'journey']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#ece5d5');
    var out = cubicIn(seg(t, 3.45, 3.95));
    ctx.save();
    ctx.translate(Math.sin(TAU * t / 4) * 2 * u, 0);
    ctx.fillStyle = '#a9c2bd';
    ctx.beginPath(); ctx.ellipse(w * 0.12, h * 0.86, w * 0.14, h * 0.12, -0.2, 0, TAU); ctx.fill();
    var peaks = [[0.38, 0.47, 11, 0.042, 1.1], [0.74, 0.36, 7, 0.038, 2.7]];
    for (var p = 0; p < 2; p++) {
      var Pk = peaks[p], n = Pk[2];
      for (var L = n; L >= 1; L--) {
        var t0 = (n - L) * 0.07 + p * 0.25, a = expoOut(seg(t, t0, t0 + 0.3)) * (1 - seg(t, 3.45 + L * 0.03, 3.75 + L * 0.03));
        if (a <= 0) { continue; }
        var base = L * Pk[3] * h * (0.92 + 0.08 * a);
        ctx.strokeStyle = L % 5 === 0 ? '#6e5236' : '#9a7a58';
        ctx.lineWidth = (L % 5 === 0 ? 1.1 : 0.6) * u;
        ctx.globalAlpha = a;
        ctx.beginPath();
        for (var k = 0; k <= 64; k++) {
          var th = k / 64 * TAU;
          var r = base * (1 + 0.16 * Math.sin(3 * th + L * 0.35 + Pk[4]) + 0.08 * Math.sin(5 * th + 1.3 + L * 0.2) + 0.05 * Math.sin(2 * th + Pk[4] * 2));
          var x = Pk[0] * w + Math.cos(th) * r * 1.35, y = Pk[1] * h + Math.sin(th) * r;
          if (k === 0) { ctx.moveTo(x, y); } else { ctx.lineTo(x, y); }
        }
        ctx.stroke();
      }
    }
    ctx.globalAlpha = 1;
    var route = [[0.04, 0.95], [0.16, 0.7], [0.12, 0.55], [0.22, 0.42], [0.2, 0.3], [0.3, 0.28], [0.33, 0.4], [0.38, 0.47]];
    var total = 0, lens = [];
    for (var i = 1; i < route.length; i++) { var l = Math.hypot((route[i][0] - route[i - 1][0]) * w, (route[i][1] - route[i - 1][1]) * h); lens.push(l); total += l; }
    var pr = cubicInOut(seg(t, 0.4, 2.0)) * total, ra = 1 - out;
    ctx.strokeStyle = '#c43d2e'; ctx.lineWidth = 1.3 * u; ctx.globalAlpha = ra;
    var acc = 0, hx = route[0][0] * w, hy = route[0][1] * h, rp = [hx, hy];
    for (i = 1; i < route.length && acc < pr; i++) {
      var f = Math.min(1, (pr - acc) / lens[i - 1]);
      hx = lerp(route[i - 1][0], route[i][0], f) * w; hy = lerp(route[i - 1][1], route[i][1], f) * h;
      rp.push(hx, hy); acc += lens[i - 1];
    }
    if (pr > 0) { ctx.beginPath(); dashed(ctx, rp, [3 * u, 2.2 * u]); ctx.stroke(); }
    if (pr > 0 && t < 2) { ctx.fillStyle = '#c43d2e'; ctx.beginPath(); disc(ctx, hx, hy, 2.2 * u); ctx.fill(); }
    var fl = backOut(seg(t, 2, 2.2), 2.4) * (1 - out);
    if (fl > 0) {
      var fx = 0.38 * w, fy = 0.47 * h;
      ctx.strokeStyle = '#2b2118'; ctx.lineWidth = 0.9 * u;
      ctx.beginPath(); ctx.moveTo(fx, fy); ctx.lineTo(fx, fy - 14 * u * fl); ctx.stroke();
      ctx.fillStyle = '#c43d2e';
      ctx.beginPath(); ctx.moveTo(fx, fy - 14 * u * fl); ctx.lineTo(fx + 9 * u * fl, fy - 11 * u * fl); ctx.lineTo(fx, fy - 8 * u * fl); ctx.closePath(); ctx.fill();
    }
    ctx.globalAlpha = (1 - out) * expoOut(seg(t, 0.6, 1.0));
    ctx.font = 'italic 400 ' + (6.4 * u).toFixed(2) + 'px ' + SERIF; ctx.fillStyle = '#5b4630'; ctx.textAlign = 'center';
    track(ctx, 'THE NORTH RIDGE', w * 0.74, h * 0.66, 1.8 * u);
    font(ctx, 400, 5.4 * u, SERIF);
    track(ctx, '北岭', w * 0.74, h * 0.73, 1.5 * u);
    ctx.restore();
  });

  // ============ CINEMATIC ============

  def({
    id: 'slatted-light', name: 'Slatted light', zh: '百叶光影',
    idea: 'Widescreen, low-key and quiet: warm light through blinds falls across a dark wall, a leaf shadow sways, and the blinds open on the hit.',
    idea_zh: '宽银幕、低调而安静：暖光穿过百叶窗落在暗墙上，叶影摇曳，重拍时百叶打开。',
    palette: ['#1b1714', '#e8b878', '#e8d5b5', '#0a0908'],
    type: 'A light sans in wide-tracked capitals, small and centred, like a film title card.',
    type_zh: '细体无衬线、宽字距大写，小而居中，像电影片名卡。',
    motion: 'Slow, almost still drifts; one decisive light change (the slats open with an expo-out on the bar-2 downbeat), dust drifting in the beam, 24 fps grain.',
    motion_zh: '缓慢近乎静止的漂移；一次果断的光线变化（第二小节重拍百叶以指数缓出打开）；光束里浮尘飘动；24帧颗粒。',
    fits: 'Drama and narrative, premium brands, documentaries, reflective or emotional moments.',
    fits_zh: '剧情与叙事、高端品牌、纪录片、沉思或动情的段落。',
    avoid: 'Bright upbeat products, information-heavy explainers, small phone screens (too dark).',
    avoid_zh: '明亮欢快的产品、信息密集的讲解片、手机小屏（太暗）。',
    method: 'image/video gen', cost: 'high',
    tags: ['cinematic', 'dark', 'light', 'calm', 'premium']
  }, function (ctx, t, w, h, u) {
    var wall = ctx.createLinearGradient(0, 0, w, h);
    wall.addColorStop(0, '#231d18'); wall.addColorStop(1, '#14110e');
    ctx.fillStyle = wall; ctx.fillRect(0, 0, w, h);
    var A = [0.16 * w, 0.1 * h], B = [0.7 * w, 0.0 * h], C = [0.98 * w, 0.82 * h], D = [0.36 * w, 0.98 * h];
    var open = 0.3 + 0.38 * expoOut(seg(t, 2, 2.3)) - 0.38 * cubicInOut(seg(t, 3.15, 3.95)) + 0.025 * Math.sin(TAU * t / 4);
    var N = 9;
    var lg = ctx.createLinearGradient(A[0], A[1], C[0], C[1]);
    lg.addColorStop(0, 'rgba(245,200,135,0.95)'); lg.addColorStop(1, 'rgba(200,140,80,0.55)');
    function quad(v0, v1, grow) {
      var l0 = [lerp(A[0], D[0], v0), lerp(A[1], D[1], v0)], r0 = [lerp(B[0], C[0], v0), lerp(B[1], C[1], v0)];
      var l1 = [lerp(A[0], D[0], v1), lerp(A[1], D[1], v1)], r1 = [lerp(B[0], C[0], v1), lerp(B[1], C[1], v1)];
      ctx.beginPath(); poly(ctx, [l0[0] - grow, l0[1] - grow, r0[0] + grow, r0[1] - grow, r1[0] + grow, r1[1] + grow, l1[0] - grow, l1[1] + grow]);
    }
    for (var k = 0; k < N; k++) {
      var v0 = k / N, v1 = v0 + open / N;
      ctx.fillStyle = 'rgba(232,184,120,0.12)'; quad(v0, v1, 2.2 * u); ctx.fill();
      ctx.fillStyle = lg; quad(v0, v1, 0); ctx.fill();
    }
    // leaf shadow swaying across the beam
    var sway = 0.05 * Math.sin(TAU * t / 2);
    ctx.save();
    ctx.translate(w * 0.5, -h * 0.04); ctx.scale(1.5, 1.5); ctx.rotate(0.45 + sway);
    ctx.fillStyle = 'rgba(20,16,13,0.82)'; ctx.strokeStyle = 'rgba(20,16,13,0.82)'; ctx.lineWidth = 1.2 * u;
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.quadraticCurveTo(6 * u, h * 0.25, -2 * u, h * 0.42); ctx.stroke();
    for (var j = 0; j < 5; j++) {
      var yy = h * (0.08 + j * 0.075), side = j % 2 ? 1 : -1;
      ctx.save(); ctx.translate(3 * u, yy); ctx.rotate(side * (0.9 + 0.08 * Math.sin(TAU * t / 2 + j)));
      ctx.beginPath(); ctx.ellipse(0, -h * 0.06, 3.6 * u, h * 0.065, 0, 0, TAU); ctx.fill();
      ctx.restore();
    }
    ctx.restore();
    for (var m = 0; m < 16; m++) {
      var ph = (t / 4 + h2(m, 1)) % 1;
      var mx = w * (0.35 + 0.5 * h2(m, 2)) + Math.sin(TAU * (t / 4 + h2(m, 3))) * 6 * u;
      var my = h * (0.85 - 0.6 * ph);
      ctx.fillStyle = 'rgba(255,230,190,' + (0.55 * Math.sin(Math.PI * ph)).toFixed(3) + ')';
      ctx.beginPath(); disc(ctx, mx, my, (0.5 + h2(m, 4) * 0.7) * u); ctx.fill();
    }
    vignette(ctx, w, h, 0.6);
    grain(ctx, t, w, h, u, 0.1, 24);
    var ta = expoOut(seg(t, 0.5, 1.3)) * (1 - seg(t, 3.0, 3.5));
    if (ta > 0) {
      ctx.globalAlpha = ta; font(ctx, 300, 6.4 * u, SANS); ctx.fillStyle = '#e8d5b5'; ctx.textAlign = 'center';
      track(ctx, 'AFTER HOURS', w * 0.5, h * 0.74, 4.2 * u);
      ctx.globalAlpha = 1;
    }
    var bar = Math.max(0, (h - w / 2.39) / 2);
    ctx.fillStyle = '#0a0908'; ctx.fillRect(0, 0, w, bar); ctx.fillRect(0, h - bar, w, bar);
  });

  def({
    id: 'title-sequence', name: 'Title sequence', zh: '片头字幕',
    idea: 'An opening-titles language of graphic match cuts: a line becomes a gap, the gap becomes a horizon, the horizon shrinks to a point, one cut per beat pair.',
    idea_zh: '片头字幕式的图形匹配剪辑：一条线变成缝隙，缝隙变成地平线，地平线缩成一点，每两拍一切。',
    palette: ['#efe7d6', '#141210', '#c43a24'],
    type: 'Small tracked sans capitals for credits, one heavy condensed title on the hit.',
    type_zh: '演职员字幕用小号加字距无衬线大写，重拍时一个粗压缩体标题。',
    motion: 'Hard cuts every second on the beat, each shot one graphic move with an expo-out, every cut matches the previous shape; the title arrives on the bar-2 downbeat.',
    motion_zh: '每秒在拍点上硬切，每个镜头一个图形动作（指数缓出），每次剪切都匹配上一个形状；标题在第二小节重拍出现。',
    fits: 'Film and event openers, launches, chapter cards inside longer films, bold brand stories.',
    fits_zh: '影片与活动开场、发布、长片中的章节卡、大胆的品牌故事。',
    avoid: 'Content that needs real footage or explanation; it is a frame, not the story.',
    avoid_zh: '需要真实素材或解释的内容；它是画框，不是故事本身。',
    method: 'code', cost: 'low',
    tags: ['cinematic', 'graphic', 'type', 'bold', 'opener']
  }, function (ctx, t, w, h, u) {
    var cream = '#efe7d6', black = '#141210', red = '#c43a24';
    var shot = Math.floor(t), lt = t - shot;
    var credits = ['A FILM ABOUT', 'THE SPACE', '', 'TWO BEATS'];
    var cc = cream;
    if (shot === 0) {
      bg(ctx, w, h, cream);
      var bh = h * expoOut(lt / 0.4), bw = w * 0.035;
      ctx.fillStyle = black; ctx.fillRect(w / 2 - bw / 2, h / 2 - Math.max(bh, bw) / 2, bw, Math.max(bh, bw));
      cc = black;
    } else if (shot === 1) {
      bg(ctx, w, h, black);
      var sw = lerp(w * 0.035, w * 0.24, cubicInOut(lt / 0.9));
      ctx.fillStyle = red; ctx.fillRect(w / 2 - sw / 2, 0, sw, h);
    } else if (shot === 2) {
      var push = 1 + 0.04 * cubicOut(lt);
      ctx.save(); ctx.translate(w / 2, h / 2); ctx.scale(push, push); ctx.translate(-w / 2, -h / 2);
      bg(ctx, w, h, red);
      ctx.fillStyle = black; ctx.fillRect(-w, h * 0.62, w * 3, h);
      ctx.fillStyle = cream; ctx.fillRect(-w, h * 0.62 - 0.9 * u, w * 3, 1.8 * u);
      var size = fit(ctx, 'BETWEEN', 900, SANS, w * 0.8 / 0.72, h * 0.34);
      var tp = expoOut(lt / 0.26);
      ctx.save(); ctx.beginPath(); ctx.rect(0, 0, w, h * 0.62 - 1 * u); ctx.clip();
      ctx.translate(w / 2, h * 0.62 - 4 * u + (1 - tp) * size); ctx.scale(0.72, 1);
      ctx.fillStyle = cream; ctx.textAlign = 'center'; ctx.fillText('BETWEEN', 0, 0);
      ctx.restore();
      ctx.restore();
    } else {
      bg(ctx, w, h, cream);
      var len = lerp(w * 0.8, w * 0.035, cubicInOut(seg(lt, 0.05, 0.85)));
      var th = lerp(1.8 * u, w * 0.035, cubicInOut(seg(lt, 0.5, 0.95)));
      ctx.fillStyle = black; ctx.fillRect(w / 2 - len / 2, h / 2 - th / 2, len, th);
      cc = black;
    }
    if (credits[shot]) {
      ctx.globalAlpha = expoOut(seg(lt, 0.25, 0.5)) * (1 - seg(lt, 0.85, 0.98));
      font(ctx, 600, 5.6 * u, SANS); ctx.fillStyle = cc; ctx.textAlign = 'left';
      track(ctx, credits[shot], w * 0.08, h * 0.86, 2.6 * u);
      ctx.globalAlpha = 1;
    }
  });

  def({
    id: 'golden-8mm', name: 'Golden 8mm', zh: '金色八毫米',
    idea: 'Home-movie warmth: a low sun over tall grass, gate weave, grain and a burned splice flash where reels were joined.',
    idea_zh: '家庭电影般的温暖：低垂的太阳、高高的草、片门晃动、颗粒，以及胶片接头处烧白的闪帧。',
    palette: ['#d98b4f', '#f2c27b', '#f8e0b0', '#4a2f22', '#fff1cf'],
    type: 'A small italic serif caption in warm white, low in frame, like a handwritten reel label.',
    type_zh: '画面下方暖白色小号斜体衬线字幕，像手写的片盒标签。',
    motion: 'Grass sways on a two-beat period, the frame weaves at 18 fps, a two-frame splice flash and a cut to a closer framing on each bar downbeat.',
    motion_zh: '草以两拍为周期摇摆；画面以每秒18帧轻微晃动；每个小节重拍一次两帧接头闪白并切到更近的景别。',
    fits: 'Founders and family stories, nostalgia, food and travel, human moments in brand films.',
    fits_zh: '创始人与家庭故事、怀旧、餐饮与旅行、品牌片里的人情时刻。',
    avoid: 'Futuristic tech, precise product shots, data.',
    avoid_zh: '未来科技、精确的产品镜头、数据。',
    method: 'image/video gen', cost: 'high',
    tags: ['cinematic', 'film', 'warm', 'nostalgic', 'texture']
  }, function (ctx, t, w, h, u) {
    var f = Math.floor(t * 18);
    var close = t >= 2;
    ctx.save();
    ctx.translate((h2(f, 1) - 0.5) * 1.4 * u, (h2(f, 2) - 0.5) * 1.8 * u);
    if (close) { ctx.translate(w * 0.62, h * 0.62); ctx.scale(1.45, 1.45); ctx.translate(-w * 0.62, -h * 0.62); }
    var sky = ctx.createLinearGradient(0, 0, 0, h * 0.7);
    sky.addColorStop(0, '#c97843'); sky.addColorStop(0.55, '#f2c27b'); sky.addColorStop(1, '#f8e0b0');
    ctx.fillStyle = sky; ctx.fillRect(-w, -h, w * 3, h * 3);
    var sx = w * 0.62, sy = h * 0.56;
    var glow = ctx.createRadialGradient(sx, sy, 0, sx, sy, h * 0.45);
    glow.addColorStop(0, 'rgba(255,240,200,0.75)'); glow.addColorStop(1, 'rgba(255,240,200,0)');
    ctx.fillStyle = glow; ctx.fillRect(sx - h * 0.5, sy - h * 0.5, h, h);
    ctx.fillStyle = '#fff1cf'; ctx.beginPath(); disc(ctx, sx, sy, h * 0.065); ctx.fill();
    ctx.fillStyle = 'rgba(150,90,60,0.55)';
    ctx.beginPath(); ctx.moveTo(-w, h * 0.66);
    for (var x = 0; x <= 20; x++) { ctx.lineTo(x / 20 * w, h * (0.62 + 0.03 * Math.sin(x * 0.9 + 1))); }
    ctx.lineTo(w * 2, h * 0.66); ctx.lineTo(w * 2, h * 2); ctx.lineTo(-w, h * 2); ctx.closePath(); ctx.fill();
    ctx.fillStyle = '#4a2f22'; ctx.fillRect(-w, h * 0.78, w * 3, h * 2);
    ctx.strokeStyle = '#2e1d15'; ctx.lineCap = 'round';
    ctx.beginPath();
    for (var k = 0; k < 46; k++) {
      var gx = (h2(k, 5) * 1.1 - 0.05) * w, gh = h * (0.22 + 0.3 * h2(k, 6));
      var a = 0.12 * Math.sin(TAU * t / 2 + gx / w * 4) + (h2(k, 7) - 0.5) * 0.3;
      var tx = gx + Math.sin(a) * gh, ty = h * 0.82 - Math.cos(a) * gh;
      ctx.moveTo(gx, h * 0.84); ctx.quadraticCurveTo(gx + Math.sin(a) * gh * 0.3, h * 0.84 - gh * 0.6, tx, ty);
    }
    ctx.lineWidth = 0.9 * u; ctx.stroke();
    ctx.fillStyle = '#2e1d15';
    for (k = 0; k < 46; k += 3) {
      var gx2 = (h2(k, 5) * 1.1 - 0.05) * w, gh2 = h * (0.22 + 0.3 * h2(k, 6));
      var a2 = 0.12 * Math.sin(TAU * t / 2 + gx2 / w * 4) + (h2(k, 7) - 0.5) * 0.3;
      ctx.beginPath(); ctx.ellipse(gx2 + Math.sin(a2) * gh2, h * 0.82 - Math.cos(a2) * gh2, 1.2 * u, 3.4 * u, a2, 0, TAU); ctx.fill();
    }
    ctx.restore();
    ctx.fillStyle = 'rgba(255,236,200,' + (0.05 * h2(f, 3)).toFixed(3) + ')'; ctx.fillRect(0, 0, w, h);
    var fl = Math.max(decay(t, 0, 0.06), decay(t, 2, 0.06));
    if (fl > 0.01) { ctx.fillStyle = 'rgba(255,246,225,' + (0.9 * fl).toFixed(3) + ')'; ctx.fillRect(0, 0, w, h); }
    vignette(ctx, w, h, 0.55, 'rgba(60,25,10,0.6)');
    grain(ctx, t, w, h, u, 0.22, 18);
    ctx.globalAlpha = expoOut(seg(t, 0.4, 1.0)) * (1 - seg(t, 3.6, 3.95));
    ctx.font = 'italic 400 ' + (7.2 * u).toFixed(2) + 'px ' + SERIF; ctx.fillStyle = '#fff3dc'; ctx.textAlign = 'left';
    ctx.fillText('summer, somewhere', w * 0.08, h * 0.88);
    ctx.globalAlpha = 1;
    ctx.fillStyle = '#000';
    ctx.beginPath(); ctx.rect(0, 0, w, h); rrect(ctx, 2.5 * u, 2.5 * u, w - 5 * u, h - 5 * u, 12 * u); ctx.fill('evenodd');
  });

  // ============ PLAYFUL ============

  function starPath(ctx, r, pts, inner) {
    for (var i = 0; i < pts * 2; i++) {
      var a = -Math.PI / 2 + i * Math.PI / pts, rr = i % 2 ? r * inner : r;
      if (i === 0) { ctx.moveTo(Math.cos(a) * rr, Math.sin(a) * rr); } else { ctx.lineTo(Math.cos(a) * rr, Math.sin(a) * rr); }
    }
    ctx.closePath();
  }

  def({
    id: 'sticker-sheet', name: 'Sticker sheet', zh: '贴纸墙',
    idea: 'Die-cut stickers with fat white borders slap onto the frame one per beat, bright and bouncy, then peel away.',
    idea_zh: '带粗白边的模切贴纸一拍一张拍到画面上，明亮弹跳，最后被揭走。',
    palette: ['#f6efe2', '#ffc93c', '#3b6cf6', '#36b37e', '#ff7aa8', '#ff5a3c'],
    type: 'A rounded heavy sans inside the stickers, short words only.',
    type_zh: '贴纸里用圆润的粗无衬线，只放短词。',
    motion: 'Each sticker slaps from 150% with an elastic back-out and a settling twist, the big one lands with a squash on the bar-2 downbeat; stickers peel off in reverse at the end.',
    motion_zh: '每张贴纸从150%弹性落下并扭转着站稳；大贴纸在第二小节重拍挤压着落定；结尾倒序揭走。',
    fits: 'Social content, consumer apps, events, youth and community brands, announcements.',
    fits_zh: '社媒内容、消费类应用、活动、年轻与社群品牌、公告。',
    avoid: 'Serious, premium or sensitive subjects.',
    avoid_zh: '严肃、高端或敏感的题材。',
    method: 'code', cost: 'low',
    tags: ['playful', 'colour', 'bouncy', 'social', 'bold']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#f6efe2');
    ctx.fillStyle = '#e8dfcd';
    ctx.beginPath();
    for (var gy = 6 * u; gy < h; gy += 12 * u) { for (var gx = 6 * u; gx < w; gx += 12 * u) { disc(ctx, gx, gy, 0.7 * u); } }
    ctx.fill();
    var R = h * 0.13;
    var S = [
      {t0: 0, x: 0.18, y: 0.3, r: -0.2, k: 'star', c: '#ffc93c'},
      {t0: 0.5, x: 0.82, y: 0.28, r: 0.25, k: 'bolt', c: '#3b6cf6'},
      {t0: 1.0, x: 0.22, y: 0.74, r: 0.12, k: 'ok', c: '#36b37e'},
      {t0: 1.5, x: 0.8, y: 0.74, r: -0.1, k: 'flower', c: '#ff7aa8'},
      {t0: 2.0, x: 0.5, y: 0.5, r: -0.06, k: 'pill', c: '#ff5a3c'}
    ];
    var n = S.length;
    function shape(s) {
      ctx.beginPath();
      if (s.k === 'star') { starPath(ctx, R, 5, 0.5); }
      else if (s.k === 'bolt') { poly(ctx, [-0.2 * R, -R, 0.55 * R, -R, 0.15 * R, -0.15 * R, 0.6 * R, -0.15 * R, -0.35 * R, R, -0.05 * R, 0.1 * R, -0.55 * R, 0.1 * R]); }
      else if (s.k === 'ok') { disc(ctx, 0, 0, R * 0.85); }
      else if (s.k === 'flower') {
        for (var i = 0; i <= 60; i++) { var a = i / 60 * TAU, rr = R * (0.72 + 0.22 * Math.cos(6 * a)); if (i === 0) { ctx.moveTo(rr, 0); } else { ctx.lineTo(Math.cos(a) * rr, Math.sin(a) * rr); } }
        ctx.closePath();
      } else { rrect(ctx, -R * 1.9, -R * 0.62, R * 3.8, R * 1.24, R * 0.62); }
    }
    for (var k = 0; k < n; k++) {
      var s = S[k];
      if (t < s.t0) { continue; }
      var o0 = 3.4 + (n - 1 - k) * 0.07, peel = cubicIn(seg(t, o0, o0 + 0.24));
      if (peel >= 1) { continue; }
      var land = seg(t, s.t0, s.t0 + 0.26);
      var sc = lerp(1.5, 1, backOut(land, 2.6));
      var sq = s.k === 'pill' ? decay(t, s.t0 + 0.12, 0.08) * (t > s.t0 + 0.12 ? 1 : 0) : 0;
      ctx.save();
      ctx.translate(s.x * w + peel * w * 0.1, s.y * h - peel * h * 0.9);
      ctx.rotate(s.r + (1 - cubicOut(land)) * 0.4 + peel * 0.8);
      ctx.scale(sc * (1 + 0.12 * sq), sc * (1 - 0.14 * sq));
      var lift = lerp(7, 1.8, cubicOut(land)) * u;
      ctx.save(); ctx.translate(lift * 0.4, lift); ctx.fillStyle = 'rgba(80,60,30,0.2)'; shape(s); ctx.lineWidth = 6 * u; ctx.lineJoin = 'round'; ctx.strokeStyle = 'rgba(80,60,30,0.2)'; ctx.stroke(); ctx.fill(); ctx.restore();
      shape(s); ctx.lineWidth = 6 * u; ctx.lineJoin = 'round'; ctx.strokeStyle = '#ffffff'; ctx.stroke();
      ctx.fillStyle = s.c; ctx.fill();
      if (s.k === 'ok' || s.k === 'pill') {
        ctx.fillStyle = '#ffffff'; ctx.textAlign = 'center';
        var txt = s.k === 'ok' ? 'OK!' : 'NEW DROP';
        fit(ctx, txt, 800, ROUND, s.k === 'ok' ? R * 1.2 : R * 3.2, R * (s.k === 'ok' ? 0.62 : 0.72));
        ctx.fillText(txt, 0, R * (s.k === 'ok' ? 0.2 : 0.24));
      }
      ctx.restore();
    }
  });

  function partial(ctx, pts, p, jit, tick, seed) {
    var n = pts.length / 2, m = Math.max(0, Math.min(n - 1, p * (n - 1)));
    if (m <= 0) { return; }
    ctx.beginPath();
    for (var i = 0; i <= Math.ceil(m); i++) {
      var k = Math.min(i, m), i0 = Math.floor(k), i1 = Math.min(n - 1, i0 + 1), f = k - i0;
      var x = lerp(pts[i0 * 2], pts[i1 * 2], f) + (h2(seed + i, tick) - 0.5) * jit;
      var y = lerp(pts[i0 * 2 + 1], pts[i1 * 2 + 1], f) + (h2(seed + i + 500, tick) - 0.5) * jit;
      if (i === 0) { ctx.moveTo(x, y); } else { ctx.lineTo(x, y); }
    }
    ctx.stroke();
  }

  def({
    id: 'notebook-doodle', name: 'Notebook doodle', zh: '笔记本涂鸦',
    idea: 'Ballpoint on squared paper: a word, a circle round it, an arrow to a star that gets a highlighter fill on the hit, then the page turns.',
    idea_zh: '方格纸上的圆珠笔：一个词、圈住它的圆、指向星星的箭头，星星在重拍被荧光笔涂满，然后翻页。',
    palette: ['#fbfaf5', '#d6e4ec', '#2546a8', '#ffe14a', '#e8a0a0'],
    type: 'Real handwriting (scanned or drawn), or a handwriting typeface with alternates; never a novelty font.',
    type_zh: '真实手写（扫描或绘制），或带替换字形的手写字体；不用花哨的趣味字体。',
    motion: 'Strokes draw on at hand speed with ease-in-out, lines boil on twos, the highlighter fill snaps in on the bar-2 downbeat, a page turn wipes it clean.',
    motion_zh: '笔画以手速缓入缓出地画出，线条每两帧抖动，荧光笔在第二小节重拍迅速涂满，翻页把一切抹净。',
    fits: 'Explainers, education, onboarding, ideas and planning, startup stories.',
    fits_zh: '讲解片、教育、新手引导、想法与规划、创业故事。',
    avoid: 'Luxury, cinematic drama, anything that must feel finished and expensive.',
    avoid_zh: '奢侈品、电影感剧情、必须显得精致昂贵的内容。',
    method: 'code', cost: 'low',
    tags: ['playful', 'hand', 'light', 'explainer', 'line']
  }, function (ctx, t, w, h, u) {
    function page(dx) {
      ctx.fillStyle = '#fbfaf5'; ctx.fillRect(dx, 0, w, h);
      ctx.strokeStyle = '#d6e4ec'; ctx.lineWidth = 0.5 * u; ctx.beginPath();
      for (var gx = 7 * u; gx < w; gx += 7 * u) { ctx.moveTo(dx + gx, 0); ctx.lineTo(dx + gx, h); }
      for (var gy = 7 * u; gy < h; gy += 7 * u) { ctx.moveTo(dx, gy); ctx.lineTo(dx + w, gy); }
      ctx.stroke();
      ctx.fillStyle = '#e8a0a0'; ctx.fillRect(dx + w * 0.1, 0, 0.8 * u, h);
    }
    page(0);
    var tick = Math.floor(t * 12), jit = 0.8 * u, ink = '#2546a8';
    var sc = [w * 0.74, h * 0.46], sr = h * 0.17;
    var star = [];
    for (var i = 0; i <= 5; i++) { var a = -Math.PI / 2 + i * 4 * Math.PI / 5; star.push(sc[0] + Math.cos(a) * sr, sc[1] + Math.sin(a) * sr); }
    var hl = expoOut(seg(t, 2, 2.18));
    if (hl > 0) {
      ctx.save(); ctx.globalCompositeOperation = 'multiply';
      ctx.strokeStyle = '#ffe14a'; ctx.lineWidth = 5.5 * u; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
      var zz = [];
      for (var z = 0; z <= 9; z++) { zz.push(sc[0] - sr * 0.8 + z * sr * 0.18, sc[1] + (z % 2 ? -1 : 1) * sr * 0.55 + sr * 0.05); }
      partial(ctx, zz, hl, 0, 0, 0);
      ctx.restore();
    }
    ctx.strokeStyle = ink; ctx.fillStyle = ink; ctx.lineWidth = 1.2 * u; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    var wp = cubicInOut(seg(t, 0, 0.5));
    if (wp > 0) {
      ctx.save(); ctx.beginPath(); ctx.rect(0, 0, w * 0.17 + w * 0.3 * wp, h); ctx.clip();
      font(ctx, 400, 20 * u, HAND); ctx.textAlign = 'left';
      ctx.fillText('idea', w * 0.18 + (h2(1, tick) - 0.5) * 0.6 * u, h * 0.52);
      ctx.restore();
    }
    var circ = [];
    for (var c = 0; c <= 40; c++) { var ca = 2.6 + c / 34 * TAU; circ.push(w * 0.285 + Math.cos(ca) * w * 0.14 * (1 + c * 0.003), h * 0.46 + Math.sin(ca) * h * 0.2); }
    partial(ctx, circ, cubicInOut(seg(t, 0.5, 1.0)), jit, tick, 10);
    var arrow = [];
    for (var r = 0; r <= 16; r++) { var s = r / 16; arrow.push(lerp(w * 0.44, w * 0.6, s), h * 0.5 - Math.sin(s * Math.PI) * h * 0.14); }
    partial(ctx, arrow, cubicInOut(seg(t, 1.0, 1.35)), jit, tick, 80);
    var head = seg(t, 1.35, 1.45);
    if (head > 0) { partial(ctx, [w * 0.585, h * 0.43, w * 0.6, h * 0.5, w * 0.57, h * 0.52], head, jit, tick, 120); }
    partial(ctx, star, cubicInOut(seg(t, 1.45, 1.95)), jit, tick, 200);
    var ul = [];
    for (var q = 0; q <= 20; q++) { ul.push(w * 0.17 + q / 20 * w * 0.24, h * 0.72 + Math.sin(q * 1.6) * 1.6 * u); }
    partial(ctx, ul, cubicInOut(seg(t, 2.45, 2.8)), jit, tick, 300);
    var turn = cubicInOut(seg(t, 3.55, 3.95));
    if (turn > 0) {
      var px = w * (1 - turn);
      var sh = ctx.createLinearGradient(px - 12 * u, 0, px, 0);
      sh.addColorStop(0, 'rgba(0,0,0,0)'); sh.addColorStop(1, 'rgba(0,0,0,0.18)');
      ctx.fillStyle = sh; ctx.fillRect(px - 12 * u, 0, 12 * u, h);
      page(px);
    }
  });

  // ============ TECHNICAL ============

  def({
    id: 'blueprint', name: 'Blueprint', zh: '工程蓝图',
    idea: 'A technical drawing that draws itself: construction lines, compass arcs, hidden lines and dimensions on deep blueprint blue.',
    idea_zh: '自己画出来的工程图：构造线、圆规弧、虚线与尺寸标注，铺在深蓝晒图纸上。',
    palette: ['#14375e', '#dbe9f6', '#7fa6cc', '#f4d58d'],
    type: 'A technical monospace or a narrow engineering sans in capitals, small, inside a title block.',
    type_zh: '技术感等宽字或窄体工程无衬线大写，小号，放在图框标题栏里。',
    motion: 'Construction lines on sixteenths, compass sweeps with a cubic ease, bolt holes one per sixteenth, dimensions and callouts snap in on the bar-2 downbeat.',
    motion_zh: '构造线按十六分音符出现，圆规以三次缓动扫出，螺栓孔每十六分音符一个，尺寸与标注在第二小节重拍弹入。',
    fits: 'Engineering, hardware, architecture, R&D teams, how-it-is-made films.',
    fits_zh: '工程、硬件、建筑、研发团队、“如何制造”类影片。',
    avoid: 'Lifestyle, emotional stories, audiences who find drawings dry.',
    avoid_zh: '生活方式、情感故事、觉得图纸枯燥的观众。',
    method: 'code', cost: 'low',
    tags: ['technical', 'line', 'dark', 'precise', 'engineering']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#14375e');
    ctx.strokeStyle = 'rgba(200,225,250,0.07)'; ctx.lineWidth = 0.5 * u; ctx.beginPath();
    for (var gx = 0; gx < w; gx += 8 * u) { ctx.moveTo(gx, 0); ctx.lineTo(gx, h); }
    for (var gy = 0; gy < h; gy += 8 * u) { ctx.moveTo(0, gy); ctx.lineTo(w, gy); }
    ctx.stroke();
    var out = 1 - cubicIn(seg(t, 3.55, 3.95));
    ctx.globalAlpha = out;
    var cx = w * 0.34, cy = h * 0.5, R = h * 0.27, rb = h * 0.11, rh = h * 0.19;
    var line = '#dbe9f6';
    ctx.strokeStyle = 'rgba(219,233,246,0.35)'; ctx.lineWidth = 0.5 * u;
    var c1 = expoOut(seg(t, 0, 0.3)), c2 = expoOut(seg(t, 0.125, 0.45));
    ctx.beginPath();
    ctx.moveTo(w * 0.04, cy); ctx.lineTo(lerp(w * 0.04, w * 0.96, c1), cy);
    ctx.moveTo(cx, h * 0.08); ctx.lineTo(cx, lerp(h * 0.08, h * 0.92, c1));
    ctx.moveTo(cx, cy - R); ctx.lineTo(lerp(cx, w * 0.92, c2), cy - R);
    ctx.moveTo(cx, cy + R); ctx.lineTo(lerp(cx, w * 0.92, c2), cy + R);
    ctx.moveTo(cx, cy - rb); ctx.lineTo(lerp(cx, w * 0.92, c2), cy - rb);
    ctx.moveTo(cx, cy + rb); ctx.lineTo(lerp(cx, w * 0.92, c2), cy + rb);
    ctx.stroke();
    ctx.strokeStyle = line; ctx.lineWidth = 1.1 * u;
    var o1 = cubicInOut(seg(t, 0.25, 0.75));
    if (o1 > 0) { ctx.beginPath(); ctx.arc(cx, cy, R, -Math.PI / 2, -Math.PI / 2 + TAU * o1); ctx.stroke(); }
    if (o1 > 0 && o1 < 1) {
      var pa = -Math.PI / 2 + TAU * o1;
      ctx.strokeStyle = '#f4d58d'; ctx.lineWidth = 0.6 * u;
      ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(cx + Math.cos(pa) * R, cy + Math.sin(pa) * R); ctx.stroke();
      ctx.strokeStyle = line; ctx.lineWidth = 1.1 * u;
    }
    var o2 = cubicInOut(seg(t, 0.75, 1.0));
    if (o2 > 0) { ctx.beginPath(); ctx.arc(cx, cy, rb, -Math.PI / 2, -Math.PI / 2 + TAU * o2); ctx.stroke(); }
    for (var b = 0; b < 4; b++) {
      var bp = expoOut(seg(t, 1.0 + b * 0.125, 1.15 + b * 0.125));
      if (bp <= 0) { continue; }
      var ba = Math.PI / 4 + b * Math.PI / 2;
      ctx.beginPath(); ctx.arc(cx + Math.cos(ba) * rh, cy + Math.sin(ba) * rh, h * 0.026, 0, TAU * bp); ctx.stroke();
    }
    ctx.lineWidth = 0.5 * u; ctx.strokeStyle = 'rgba(219,233,246,0.6)';
    var cp = expoOut(seg(t, 1.0, 1.4)), cpts = [];
    for (var ci = 0; ci <= 72 * cp; ci++) { cpts.push(cx + Math.cos(ci / 72 * TAU) * rh, cy + Math.sin(ci / 72 * TAU) * rh); }
    if (cpts.length > 2) { ctx.beginPath(); dashed(ctx, cpts, [5 * u, 1.5 * u, 1 * u, 1.5 * u]); ctx.stroke(); }
    var sx0 = w * 0.66, sx1 = w * 0.8;
    var side = [sx0, cy - R, sx1, cy - R, sx1, cy + R, sx0, cy + R, sx0, cy - R];
    ctx.strokeStyle = line; ctx.lineWidth = 1.1 * u;
    partial(ctx, side, cubicInOut(seg(t, 1.25, 1.75)), 0, 0, 0);
    var hid = expoOut(seg(t, 1.6, 1.85));
    if (hid > 0) {
      ctx.lineWidth = 0.7 * u;
      ctx.beginPath();
      dashed(ctx, [sx0, cy - rb, lerp(sx0, sx1, hid), cy - rb], [2.5 * u, 1.5 * u]);
      dashed(ctx, [sx0, cy + rb, lerp(sx0, sx1, hid), cy + rb], [2.5 * u, 1.5 * u]);
      ctx.stroke();
    }
    var dm = expoOut(seg(t, 2, 2.15));
    if (dm > 0) {
      ctx.strokeStyle = '#f4d58d'; ctx.fillStyle = '#f4d58d'; ctx.lineWidth = 0.6 * u;
      var dy = cy + R + 8 * u, dx0 = cx - R, dx1 = lerp(cx - R, cx + R, dm);
      ctx.beginPath(); ctx.moveTo(dx0, dy); ctx.lineTo(dx1, dy); ctx.moveTo(dx0, cy + R + 2 * u); ctx.lineTo(dx0, dy + 3 * u); ctx.moveTo(cx + R, cy + R + 2 * u); ctx.lineTo(cx + R, dy + 3 * u * dm); ctx.stroke();
      ctx.beginPath(); poly(ctx, [dx0, dy, dx0 + 4 * u, dy - 1.4 * u, dx0 + 4 * u, dy + 1.4 * u]); ctx.fill();
      ctx.beginPath(); poly(ctx, [dx1, dy, dx1 - 4 * u, dy - 1.4 * u, dx1 - 4 * u, dy + 1.4 * u]); ctx.fill();
      var vx = sx1 + 8 * u, vy1 = lerp(cy - R, cy + R, dm);
      ctx.beginPath(); ctx.moveTo(vx, cy - R); ctx.lineTo(vx, vy1); ctx.stroke();
      var callouts = [['A', cx + R * 0.72, cy - R * 0.95], ['B', sx1 + 10 * u, cy - R - 6 * u]];
      for (var k = 0; k < 2; k++) {
        var s = backOut(seg(t, 2 + k * 0.125, 2.2 + k * 0.125), 2);
        if (s <= 0) { continue; }
        ctx.strokeStyle = '#f4d58d'; ctx.beginPath(); disc(ctx, callouts[k][1], callouts[k][2], 4.5 * u * s); ctx.stroke();
        font(ctx, 700, 5.4 * u * s, MONO); ctx.textAlign = 'center'; ctx.fillText(callouts[k][0], callouts[k][1], callouts[k][2] + 1.9 * u * s);
      }
    }
    var tb = expoOut(seg(t, 2.25, 2.5));
    if (tb > 0) {
      ctx.globalAlpha = out * tb;
      ctx.strokeStyle = line; ctx.lineWidth = 0.7 * u;
      var bx = w * 0.68, by = h * 0.86, bw = w * 0.28, bh = h * 0.1;
      ctx.strokeRect(bx, by, bw, bh); ctx.beginPath(); ctx.moveTo(bx + bw * 0.62, by); ctx.lineTo(bx + bw * 0.62, by + bh); ctx.stroke();
      font(ctx, 600, 5 * u, MONO); ctx.fillStyle = line; ctx.textAlign = 'left';
      ctx.fillText('BUSHING', bx + 3 * u, by + bh * 0.66);
      ctx.fillText('SHEET A', bx + bw * 0.62 + 3 * u, by + bh * 0.66);
    }
    ctx.globalAlpha = 1;
  });

  def({
    id: 'terminal', name: 'Terminal', zh: '终端',
    idea: 'The film is a command line: lines type themselves, a progress bar fills on the beat, and an ASCII-shaded sphere turns beside the text.',
    idea_zh: '影片就是命令行：文字自己敲出，进度条随拍填满，旁边一个ASCII字符明暗的球体缓缓转动。',
    palette: ['#0e0f0c', '#e6e1cf', '#7d7a6e', '#ffb000'],
    type: 'One monospace at one size; hierarchy by colour and indentation only.',
    type_zh: '一种等宽字一个字号；只用颜色和缩进区分层级。',
    motion: 'Typing at a steady character rate, one new line per beat, a cursor blinking in beat halves, the sphere turning once per loop and flashing amber on the bar-2 downbeat; a clear screen resets it.',
    motion_zh: '以稳定字速打字，每拍一行，光标按半拍闪烁；球体每个循环转一圈，第二小节重拍闪琥珀色；清屏后重来。',
    fits: 'Developer tools, infrastructure, security, AI and data products, technical teams.',
    fits_zh: '开发者工具、基础设施、安全、AI与数据产品、技术团队。',
    avoid: 'Non-technical audiences, warm consumer brands, long emotional stories.',
    avoid_zh: '非技术观众、温暖的消费品牌、长篇情感故事。',
    method: 'code', cost: 'low',
    tags: ['technical', 'type', 'dark', 'tech', 'mono']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#0e0f0c');
    var clear = t >= 3.75;
    var fs = 6.4 * u, lh = 10 * u, x0 = w * 0.06, y0 = h * 0.22;
    font(ctx, 400, fs, MONO); ctx.textAlign = 'left';
    ctx.fillStyle = '#4a4943'; ctx.fillText('~/film-studio', x0, h * 0.1);
    var L = [['$ ', 'make film --look terminal', 0, '#e6e1cf'], ['  ', 'reading the board', 0.5, '#7d7a6e'], ['  ', 'timing locked to the beat', 1.0, '#7d7a6e'], ['  ', 'building frames ', 1.5, '#7d7a6e'], ['✓ ', 'done', 2.0, '#ffb000'], ['$ ', '', 2.5, '#e6e1cf']];
    var cx = x0, cy = y0, last = 0;
    if (!clear) {
      for (var i = 0; i < L.length; i++) {
        if (t < L[i][2]) { break; }
        var lt = t - L[i][2], body = L[i][1];
        var nch = i === 0 ? Math.min(body.length, Math.floor(lt * 60)) : body.length;
        var txt = L[i][0] + body.slice(0, nch);
        var y = y0 + i * lh;
        ctx.fillStyle = L[i][3]; ctx.fillText(txt, x0, y);
        cx = x0 + ctx.measureText(txt).width; cy = y; last = i;
        if (i === 3) {
          var cells = 10, fill = Math.min(cells, Math.floor(seg(t, 1.5, 2.0) * cells + (t >= 2 ? cells : 0)));
          var bar = '[' + new Array(fill + 1).join('#') + new Array(cells - fill + 1).join('.') + ']';
          ctx.fillStyle = t >= 2 ? '#ffb000' : '#e6e1cf'; ctx.fillText(bar, cx, y);
          cx += ctx.measureText(bar).width;
        }
      }
    }
    if ((t % 0.5) < 0.25 || (last === 0 && t < 0.45)) {
      ctx.fillStyle = '#e6e1cf'; ctx.fillRect(clear ? x0 : cx + 1 * u, (clear ? y0 : cy) - fs * 0.8, fs * 0.55, fs);
    }
    var cols = 24, rows = 13, ax = w * 0.56, ay = h * 0.16, aw = w * 0.38, ah = h * 0.72;
    var cw = aw / cols, chh = ah / rows;
    var ramp = ' .:-=+*#%@', rot = TAU * t / 4;
    var L0 = [-0.5, -0.55, 0.67];
    font(ctx, 700, Math.min(cw / 0.6, chh * 1.05), MONO);
    ctx.fillStyle = (t >= 2 && t < 2.5) ? '#ffb000' : '#cfc9b6';
    for (var r = 0; r < rows; r++) {
      var row = '';
      for (var c = 0; c < cols; c++) {
        var nx = ((c + 0.5) / cols * 2 - 1) * (aw / ah) * 1.05, ny = (r + 0.5) / rows * 2 - 1;
        var d = nx * nx + ny * ny;
        if (d >= 1) { row += ' '; continue; }
        var nz = Math.sqrt(1 - d);
        var rx = nx * Math.cos(rot) + nz * Math.sin(rot), rz = -nx * Math.sin(rot) + nz * Math.cos(rot);
        var lum = 0.1 + 0.9 * Math.max(0, nx * L0[0] + ny * L0[1] + nz * L0[2]);
        var lon = Math.atan2(rx, rz);
        lum *= Math.sin(lon * 4) > 0 ? 1 : 0.55;
        row += ramp.charAt(Math.min(ramp.length - 1, Math.floor(lum * ramp.length)));
      }
      ctx.fillText(row, ax, ay + (r + 0.8) * chh);
    }
  });

  def({
    id: 'cad-wire', name: 'CAD wireframe', zh: '线框建模',
    idea: 'A modelling viewport: a wireframe part orbits in 45-degree snaps like a view cube, then extrudes on the hit with the edge loop selected.',
    idea_zh: '建模视窗：线框零件像视图方块一样以45度吸附环绕，重拍时选中边环并向上挤出。',
    palette: ['#e4e6e3', '#1f2326', '#cfd3cf', '#ff6a13'],
    type: 'Small UI monospace labels (view name, axis letters); headings in a plain sans if needed.',
    type_zh: '小号界面等宽标签（视图名、坐标轴字母）；如需标题用朴素无衬线。',
    motion: 'The view snaps 45 degrees every beat with an expo-out, the selected edge loop turns orange and the part extrudes with a back-out on the bar-2 downbeat, then retracts.',
    motion_zh: '视角每拍以指数缓出吸附转45度；第二小节重拍选中的边环变橙，零件回弹着挤出，随后收回。',
    fits: 'Hardware and product design, manufacturing, engineering software, R&D.',
    fits_zh: '硬件与产品设计、制造、工程软件、研发。',
    avoid: 'Consumer emotion, fashion, food; it reads as a tool, not a story.',
    avoid_zh: '消费情感、时尚、餐饮；它读起来像工具而不是故事。',
    method: '3D', cost: 'mid',
    tags: ['technical', '3d', 'light', 'precise', 'product']
  }, function (ctx, t, w, h, u) {
    bg(ctx, w, h, '#e4e6e3');
    var i = Math.floor(t / 0.5), yaw = (i + expoOut((t - i * 0.5) / 0.22)) * Math.PI / 4 + 0.35;
    var pitch = 0.55, S = h * 0.24, cx = w * 0.52, cy = h * 0.56;
    var H = 0.8 + 0.45 * backOut(seg(t, 2, 2.25), 1.6) - 0.45 * cubicInOut(seg(t, 3.5, 3.9));
    function pr(x, y, z) {
      var X = x * Math.cos(yaw) - z * Math.sin(yaw), Z = x * Math.sin(yaw) + z * Math.cos(yaw);
      var Y = y * Math.cos(pitch) - Z * Math.sin(pitch);
      return [cx + X * S, cy - Y * S];
    }
    ctx.strokeStyle = '#cfd3cf'; ctx.lineWidth = 0.6 * u; ctx.beginPath();
    for (var g = -4; g <= 4; g++) {
      var a = pr(g * 0.5, -0.4, -2), b = pr(g * 0.5, -0.4, 2), c = pr(-2, -0.4, g * 0.5), d = pr(2, -0.4, g * 0.5);
      ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.moveTo(c[0], c[1]); ctx.lineTo(d[0], d[1]);
    }
    ctx.stroke();
    function ring(n, r, y) { var p = []; for (var k = 0; k < n; k++) { var an = k / n * TAU; p.push(pr(Math.cos(an) * r, y, Math.sin(an) * r)); } return p; }
    var y0 = -0.4, y1 = y0 + H;
    var hb = ring(6, 1, y0), ht = ring(6, 1, y1), ib = ring(16, 0.42, y0), it = ring(16, 0.42, y1);
    function loop(P) { ctx.beginPath(); ctx.moveTo(P[0][0], P[0][1]); for (var k = 1; k < P.length; k++) { ctx.lineTo(P[k][0], P[k][1]); } ctx.closePath(); ctx.stroke(); }
    ctx.strokeStyle = '#1f2326'; ctx.lineWidth = 0.9 * u;
    loop(hb); loop(ib);
    ctx.beginPath();
    for (var k = 0; k < 6; k++) { ctx.moveTo(hb[k][0], hb[k][1]); ctx.lineTo(ht[k][0], ht[k][1]); }
    for (k = 0; k < 16; k += 4) { ctx.moveTo(ib[k][0], ib[k][1]); ctx.lineTo(it[k][0], it[k][1]); }
    ctx.stroke();
    var sel = t >= 2 && t < 3.5;
    ctx.strokeStyle = sel ? '#ff6a13' : '#1f2326'; ctx.lineWidth = (sel ? 1.8 : 0.9) * u;
    loop(ht); loop(it);
    ctx.fillStyle = sel ? '#ff6a13' : '#1f2326';
    for (k = 0; k < 6; k++) { ctx.fillRect(ht[k][0] - 1.2 * u, ht[k][1] - 1.2 * u, 2.4 * u, 2.4 * u); ctx.fillRect(hb[k][0] - 1 * u, hb[k][1] - 1 * u, 2 * u, 2 * u); }
    var gx = w * 0.08, gy = h * 0.86, gl = 9 * u;
    var axes = [[1, 0, 0, '#d64541', 'x'], [0, 1, 0, '#3e9b50', 'y'], [0, 0, 1, '#3d6fd6', 'z']];
    var o = pr(0, 0, 0);
    font(ctx, 500, 4.6 * u, MONO);
    for (k = 0; k < 3; k++) {
      var e = pr(axes[k][0], axes[k][1], axes[k][2]);
      var ex = (e[0] - o[0]) / S * gl, ey = (e[1] - o[1]) / S * gl;
      ctx.strokeStyle = axes[k][3]; ctx.lineWidth = 1.1 * u;
      ctx.beginPath(); ctx.moveTo(gx, gy); ctx.lineTo(gx + ex, gy + ey); ctx.stroke();
      ctx.fillStyle = axes[k][3]; ctx.fillText(axes[k][4], gx + ex * 1.3 - 1.2 * u, gy + ey * 1.3 + 1.5 * u);
    }
    ctx.fillStyle = '#6b706b'; ctx.textAlign = 'left';
    ctx.fillText('PERSPECTIVE · WIRE', w * 0.05, h * 0.1);
    ctx.textAlign = 'right';
    ctx.fillText(sel ? 'EXTRUDE' : 'ORBIT', w * 0.95, h * 0.1);
  });


  // ------------------------------------------------------------------ export

  function draw(id, ctx, t, w, h) {
    var fn = DRAW[id];
    t = ((t % LOOP) + LOOP) % LOOP;
    if (!(t >= 0)) { t = 0; }
    ctx.save();
    ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = 'source-over';
    ctx.lineCap = 'butt'; ctx.lineJoin = 'miter'; ctx.lineWidth = 1;
    ctx.shadowBlur = 0; ctx.shadowColor = 'rgba(0,0,0,0)';
    ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
    if (ctx.setLineDash) { ctx.setLineDash([]); }
    if ('letterSpacing' in ctx) { ctx.letterSpacing = '0px'; }
    ctx.beginPath();
    var m = ctx.getTransform ? ctx.getTransform() : null;
    SCALE = m ? clamp(Math.round(Math.hypot(m.a, m.b) * 2) / 2, 1, 3) : 1;
    try {
      if (fn) {
        fn(ctx, t, w, h, Math.min(w / 320, h / 180));
      } else {
        bg(ctx, w, h, '#222');
      }
    } finally {
      ctx.restore();
    }
  }

  var api = {
    version: 1,
    loop: LOOP,
    bpm: 120,
    styles: STYLES,
    draw: draw,
    get: function (key) {
      for (var i = 0; i < STYLES.length; i++) { if (STYLES[i].id === key) { return STYLES[i]; } }
      return null;
    }
  };
  root.FilmStyles = api;
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; }
})(typeof window !== 'undefined' ? window : this);
