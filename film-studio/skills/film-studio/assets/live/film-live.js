/*! film-live.js v1: the runtime for a film-studio live demo (no dependencies).
 *
 * A live demo is one HTML page that draws every frame as a pure function of (t, params):
 *
 *   <div id="stage"></div>            (optional: created when missing)
 *   <script src="film-live.js"></script>
 *   <script>
 *     FilmLive({
 *       width: 1920, height: 1080, fps: 30, duration: 10.8,     // the slice, in seconds
 *       params: [{id: "accent", label: "Accent", type: "color", value: "#ff3b30"}, ...],
 *       setup: async function (stage) { ... load fonts and images, build the DOM ... },
 *       render: function (t, p) { ... draw slice time t (seconds) with params p ({id: value}) ... }
 *     });
 *   </script>
 *
 * The page runs in one of three modes:
 *   board     inside the review board's sandboxed iframe: time and params arrive as postMessage
 *             {film:1, type:"time", t, playing} / {film:1, type:"params", values}; it answers
 *             {film:1, type:"ready", params (definitions), values, width, height, duration, fps}, {film:1, type:"error", message}
 *             and, asked {film:1, type:"still"}, {film:1, type:"still", dataUrl}.
 *   capture   driven by render_live.py through window.__film (navigator.webdriver, or ?capture in the URL):
 *             no controls, no clock.
 *   builder   opened on its own: its own clock, a play/scrub bar and the params as controls
 *             (space = play/pause, arrows = one frame, shift+arrows = one second).
 *
 * The stage has a fixed logical size (width x height) and is scaled to fit the window, letterboxed.
 * Render with canvas, SVG or DOM inside it. Rules (see references/live-demos.md): no clocks, no unseeded
 * randomness, no CSS transitions or animations; everything that loads asynchronously loads in setup.
 *
 * Text on a canvas is invisible to the page, so a canvas page tells the runtime where it drew words:
 * FilmLive.text({x, y, w, h, text, color, size}) in stage pixels, once per frame per text block (film-kit.js's
 * K.text does it for you). DOM text in the stage is found on its own. window.__film.textBoxes() returns both
 * for the current frame; scripts/textcheck.py uses it to check that every word is readable and title-safe.
 */
(function () {
  'use strict';

  var VERSION = 1;

  // ------------------------------------------------------------------ params

  /** A value made valid for its param definition (the board validates the same way); an invalid value gives
   *  `fallback` (default: the param's default). */
  function coerce(def, v, fallback) {
    var fb = arguments.length > 2 ? fallback : def.value;
    switch (def.type) {
      case 'range': {
        var n = Number(v);
        if (!isFinite(n)) return fb;
        if (def.min != null) n = Math.max(Number(def.min), n);
        if (def.max != null) n = Math.min(Number(def.max), n);
        return n;
      }
      case 'color':
        if (typeof v === 'string' && /^#[0-9a-fA-F]{3}$/.test(v)) v = '#' + v[1] + v[1] + v[2] + v[2] + v[3] + v[3];
        return typeof v === 'string' && /^#[0-9a-fA-F]{6}$/.test(v) ? v.toLowerCase() : fb;
      case 'toggle':
        return typeof v === 'boolean' ? v : v === 'true' ? true : v === 'false' ? false : fb;
      case 'select': {
        var opts = (def.options || []).map(optValue);
        return opts.indexOf(v) >= 0 ? v : fb;
      }
      default:
        return v;
    }
  }
  function optValue(o) { return o && typeof o === 'object' ? o.value : o; }
  function optLabel(o) { return o && typeof o === 'object' ? (o.label || o.value) : o; }

  // ------------------------------------------------------------------ runtime

  function FilmLive(cfg) {
    if (FilmLive._instance) throw new Error('FilmLive() may be called once per page');
    cfg = cfg || {};
    var W = cfg.width || 1920, H = cfg.height || 1080, FPS = cfg.fps || 30;
    var DURATION = Number(cfg.duration) || 1;
    var FRAMES = Math.max(1, Math.round(DURATION * FPS));
    var defs = (cfg.params || []).filter(function (d) { return d && d.id; });
    var defaults = {};
    defs.forEach(function (d) { defaults[d.id] = coerce(d, d.value); });
    var values = Object.assign({}, defaults);

    var embedded = window.parent !== window;
    var capture = !embedded && (navigator.webdriver === true || /[?&#]capture\b/.test(location.href));
    var builder = !embedded && !capture;
    var BAR = builder ? 44 : 0;          // height of the builder's control bar

    var t = 0;                           // the current slice time, in seconds
    var isReady = false, lastError = '';
    var marks = [];                      // text drawn on canvas during the current frame (FilmLive.text)

    // the stage: a fixed logical size, scaled to fit the window
    var stage = (typeof cfg.stage === 'string' ? document.querySelector(cfg.stage) : cfg.stage) ||
      document.getElementById('stage');
    if (!stage) { stage = document.createElement('div'); stage.id = 'stage'; document.body.appendChild(stage); }
    var css = document.createElement('style');
    css.textContent =
      'html,body{margin:0;height:100%;overflow:hidden;background:' + (cfg.background || '#000') + '}' +
      '#' + (stage.id || 'stage') + '{position:absolute;left:0;top:0;overflow:hidden;transform-origin:0 0}';
    document.head.appendChild(css);
    stage.style.width = W + 'px';
    stage.style.height = H + 'px';
    function fit() {
      var vw = window.innerWidth, vh = Math.max(1, window.innerHeight - BAR);
      var s = Math.min(vw / W, vh / H);
      stage.style.transform = 'translate(' + (vw - W * s) / 2 + 'px,' + (vh - H * s) / 2 + 'px) scale(' + s + ')';
    }
    window.addEventListener('resize', fit);
    fit();

    // ---------------------------------------------------------------- drawing

    function frameOf(time) { return Math.min(FRAMES - 1, Math.max(0, Math.floor(time * FPS + 1e-6))); }

    /** Draw slice time `time`, snapped to the frame grid so the live page matches the rendered video. */
    function draw(time) {
      t = Math.min(DURATION, Math.max(0, Number(time) || 0));
      var ft = frameOf(t) / FPS;
      marks = [];
      try {
        return Promise.resolve(cfg.render(ft, Object.assign({}, values)));
      } catch (e) {
        report(e);
        return Promise.resolve();
      }
    }

    // coalesce bursts of time messages into one draw per animation frame
    var pending = false;
    function request() {
      if (pending || !isReady) return;
      pending = true;
      requestAnimationFrame(function () { pending = false; draw(t); if (ui) ui.sync(); });
    }

    function setValues(v) {
      if (!v || typeof v !== 'object') return;
      defs.forEach(function (d) { if (Object.prototype.hasOwnProperty.call(v, d.id)) values[d.id] = coerce(d, v[d.id], values[d.id]); });
    }

    // ---------------------------------------------------------------- messages

    function post(msg) {
      if (!embedded) return;
      msg.film = 1;
      try { window.parent.postMessage(msg, '*'); } catch (e) { /* the parent is gone */ }
    }
    function report(e) {
      var m = (e && (e.message || e.reason && e.reason.message || e.reason)) || String(e);
      if (m === lastError) return;   // one report per distinct error, not one per frame
      lastError = m;
      post({ type: 'error', message: String(m) });
      if (typeof console !== 'undefined') console.error('[film-live]', e);
    }
    window.addEventListener('error', function (e) { report(e.error || e.message); });
    window.addEventListener('unhandledrejection', function (e) { report(e.reason || e); });

    function readyMsg() {
      // params: the knob definitions with their defaults (the board draws controls from them); values: the current settings
      var list = defs.map(function (d) { return Object.assign({}, d, { value: defaults[d.id] }); });
      return { type: 'ready', params: list, values: Object.assign({}, values), width: W, height: H, duration: DURATION, fps: FPS };
    }

    window.addEventListener('message', function (e) {
      var m = e.data;
      if (!m || m.film !== 1 || e.source !== window.parent) return;
      if (m.type === 'time') { t = Number(m.t) || 0; request(); }
      else if (m.type === 'params') { setValues(m.values); request(); }
      else if (m.type === 'still') { still().then(function (url) { post({ type: 'still', dataUrl: url }); }); }
      else if (m.type === 'ping' && isReady) post(readyMsg());
    });

    // ---------------------------------------------------------------- still

    /** The current frame as a PNG data URL: cfg.still() when given, else the stage's canvases and SVGs
     *  composited in document order. DOM text outside them is not in the still. Null when it cannot be read
     *  (a canvas tainted by an image served without CORS, for example). */
    function still() {
      if (typeof cfg.still === 'function') {
        return Promise.resolve().then(function () { return cfg.still(); }).catch(function () { return null; });
      }
      var out = document.createElement('canvas');
      out.width = W; out.height = H;
      var ctx = out.getContext('2d');
      ctx.fillStyle = cfg.background || '#000';
      ctx.fillRect(0, 0, W, H);
      var sr = stage.getBoundingClientRect(), s = sr.width / W;
      var layers = Array.prototype.slice.call(stage.querySelectorAll('canvas, svg')).filter(function (el) {
        return !(el.tagName.toLowerCase() === 'svg' && el.ownerSVGElement);   // outermost SVGs only
      });
      var chain = Promise.resolve();
      layers.forEach(function (el) {
        var r = el.getBoundingClientRect();
        var x = (r.left - sr.left) / s, y = (r.top - sr.top) / s, w = r.width / s, h = r.height / s;
        chain = chain.then(function () {
          if (el.tagName.toLowerCase() === 'canvas') { ctx.drawImage(el, x, y, w, h); return; }
          return new Promise(function (res) {
            var xml = new XMLSerializer().serializeToString(el);
            if (xml.indexOf('xmlns=') < 0) xml = xml.replace('<svg', '<svg xmlns="http://www.w3.org/2000/svg"');
            var img = new Image();
            img.onload = function () { ctx.drawImage(img, x, y, w, h); res(); };
            img.onerror = function () { res(); };
            img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(xml);
          });
        });
      });
      return chain.then(function () {
        try { return out.toDataURL('image/png'); } catch (e) { report('still: ' + e.message); return null; }
      });
    }

    // ---------------------------------------------------------------- capture hook

    var readyResolve;
    var info = { width: W, height: H, fps: FPS, duration: DURATION, frames: FRAMES };
    window.__film = {
      version: VERSION,
      info: info,
      ready: new Promise(function (res) { readyResolve = res; }),
      /** Draw frame `frame` (0-based); resolves once it is drawn and the fonts are settled. */
      seek: function (frame) {
        return draw(Number(frame) / FPS).then(function () {
          return document.fonts ? document.fonts.ready : null;
        }).then(function () { return frame; });
      },
      setParams: function (v) {
        setValues(v); if (ui) ui.sync();
        return draw(t).then(function () { return Object.assign({}, values); });
      },
      get isReady() { return isReady; },
      get params() { return Object.assign({}, values); },
      get time() { return t; },
      still: still,
      /** Every piece of text on the current frame, in stage pixels: what the page registered with
       *  FilmLive.text, plus the visible DOM text inside the stage. */
      textBoxes: function () { return marks.slice().concat(domText()); }
    };
    mark = function (b) {
      if (!b || !(b.w > 0) || !(b.h > 0)) return;
      marks.push({ x: +b.x, y: +b.y, w: +b.w, h: +b.h, text: String(b.text == null ? '' : b.text).slice(0, 200),
        color: b.color || null, size: +b.size || +b.h, alpha: b.alpha == null ? 1 : +b.alpha, source: 'canvas' });
    };

    /** Visible text nodes inside the stage, with their box (stage pixels), colour, size and opacity. */
    function domText() {
      var out = [], sr = stage.getBoundingClientRect(), s = sr.width / W || 1;
      var walker = document.createTreeWalker(stage, NodeFilter.SHOW_TEXT, null);
      var node, range = document.createRange();
      while ((node = walker.nextNode())) {
        if (!/\S/.test(node.nodeValue)) continue;
        var elt = node.parentElement, cs = elt && getComputedStyle(elt);
        if (!cs || cs.visibility === 'hidden' || cs.display === 'none') continue;
        var alpha = 1;
        for (var e = elt; e && e !== stage.parentNode; e = e.parentElement) alpha *= Number(getComputedStyle(e).opacity);
        if (alpha < 0.05) continue;
        range.selectNodeContents(node);
        var r = range.getBoundingClientRect();
        if (r.width < 1 || r.height < 1) continue;
        var scale = elt.offsetWidth ? elt.getBoundingClientRect().width / elt.offsetWidth / s : 1;
        out.push({ x: (r.left - sr.left) / s, y: (r.top - sr.top) / s, w: r.width / s, h: r.height / s,
          text: node.nodeValue.trim().slice(0, 200), color: cs.color, size: parseFloat(cs.fontSize) * scale,
          alpha: alpha, source: 'dom' });
      }
      return out;
    }

    // ---------------------------------------------------------------- start

    var ui = null;
    Promise.resolve()
      .then(function () { return typeof cfg.setup === 'function' ? cfg.setup(stage) : null; })
      .then(function () { return document.fonts ? document.fonts.ready : null; })
      .then(function () {
        isReady = true;
        if (builder) ui = builderUI();
        return draw(t);
      })
      .then(function () {
        post(readyMsg());
        readyResolve(info);
      })
      .catch(function (e) { report(e); });

    // ---------------------------------------------------------------- builder mode

    function builderUI() {
      var audio = cfg.audio ? new Audio(cfg.audio) : null;   // optional, for builders only
      var playing = false, t0 = 0, clock0 = 0;
      var bar = el('div', 'position:fixed;left:0;right:0;bottom:0;height:' + BAR + 'px;display:flex;align-items:center;' +
        'gap:10px;padding:0 12px;box-sizing:border-box;background:#16171a;color:#d6d6d6;' +
        'font:12px/1 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;z-index:9;user-select:none');
      var play = el('button', btnCss(), '▶');
      var scrub = el('input', 'flex:1;accent-color:#e8e2d6');
      scrub.type = 'range'; scrub.min = 0; scrub.max = FRAMES - 1; scrub.step = 1; scrub.value = 0;
      var clock = el('span', 'min-width:150px;text-align:right;font-variant-numeric:tabular-nums');
      var knobsBtn = el('button', btnCss(), 'params');
      bar.append(play, scrub, clock);
      if (defs.length) bar.append(knobsBtn);
      document.body.appendChild(bar);

      var panel = el('div', 'position:fixed;right:12px;bottom:' + (BAR + 12) + 'px;width:260px;padding:12px;' +
        'background:rgba(22,23,26,.94);color:#d6d6d6;border:1px solid #2c2e33;border-radius:8px;' +
        'font:12px/1.3 system-ui,sans-serif;z-index:9;display:' + (defs.length ? 'grid' : 'none') + ';gap:10px');
      var inputs = {};
      defs.forEach(function (d) {
        var row = el('label', 'display:grid;gap:4px');
        var head = el('span', 'display:flex;justify-content:space-between');
        var name = el('span', '', d.label || d.id), val = el('span', 'opacity:.6;font-family:ui-monospace,monospace');
        head.append(name, val);
        var input;
        if (d.type === 'select') {
          input = el('select', 'background:#0e0f11;color:inherit;border:1px solid #2c2e33;padding:3px');
          (d.options || []).forEach(function (o) {
            var op = el('option', '', String(optLabel(o))); op.value = optValue(o); input.append(op);
          });
        } else {
          input = el('input', d.type === 'color' ? 'width:100%;height:24px;border:0;padding:0;background:none' : 'width:100%');
          input.type = d.type === 'toggle' ? 'checkbox' : d.type === 'color' ? 'color' : 'range';
          if (d.type === 'range') { input.min = d.min; input.max = d.max; input.step = d.step || 'any'; }
          if (d.type === 'toggle') input.style.cssText = 'width:auto;justify-self:start;margin:0';
        }
        input.addEventListener('input', function () {
          var v = d.type === 'toggle' ? input.checked : d.type === 'range' ? Number(input.value) : input.value;
          values[d.id] = coerce(d, v);
          sync(); draw(t);
        });
        inputs[d.id] = { input: input, val: val, def: d };
        row.append(head, input);
        panel.append(row);
      });
      var actions = el('div', 'display:flex;gap:6px');
      var reset = el('button', btnCss(), 'reset'), copy = el('button', btnCss(), 'copy JSON');
      reset.onclick = function () { values = Object.assign({}, defaults); sync(); draw(t); };
      copy.onclick = function () {
        var s = JSON.stringify(values);
        if (navigator.clipboard) navigator.clipboard.writeText(s).catch(function () { prompt('params', s); });
        else prompt('params', s);
      };
      actions.append(reset, copy);
      panel.append(actions);
      document.body.appendChild(panel);
      knobsBtn.onclick = function () { panel.style.display = panel.style.display === 'none' ? 'grid' : 'none'; };

      function now() { return audio && !audio.paused ? audio.currentTime : t0 + (performance.now() - clock0) / 1000; }
      function setPlaying(p) {
        playing = p;
        play.textContent = p ? '❚❚' : '▶';
        t0 = t; clock0 = performance.now();
        if (audio) { if (p) { audio.currentTime = t; audio.play().catch(function () {}); } else audio.pause(); }
        if (p) requestAnimationFrame(tick);
      }
      function tick() {
        if (!playing) return;
        var nt = now();
        if (nt >= DURATION) { nt = 0; t0 = 0; clock0 = performance.now(); if (audio) audio.currentTime = 0; }
        draw(nt); sync();
        requestAnimationFrame(tick);
      }
      function seekTo(time) { draw(time); t0 = t; clock0 = performance.now(); if (audio) audio.currentTime = t; sync(); }
      function sync() {
        var f = frameOf(t);
        scrub.value = f;
        clock.textContent = t.toFixed(2) + ' s  f' + f + '/' + (FRAMES - 1);
        Object.keys(inputs).forEach(function (id) {
          var x = inputs[id], v = values[id];
          if (x.def.type === 'toggle') x.input.checked = !!v; else if (document.activeElement !== x.input) x.input.value = v;
          x.val.textContent = x.def.type === 'toggle' ? (v ? 'on' : 'off') : String(v);
        });
      }
      play.onclick = function () { setPlaying(!playing); };
      scrub.addEventListener('input', function () { if (playing) setPlaying(false); seekTo(Number(scrub.value) / FPS); });
      window.addEventListener('keydown', function (e) {
        if (e.target && /INPUT|SELECT|TEXTAREA/.test(e.target.tagName) && e.target.type !== 'range') return;
        if (e.code === 'Space') { e.preventDefault(); setPlaying(!playing); }
        else if (e.code === 'ArrowRight' || e.code === 'ArrowLeft') {
          e.preventDefault(); if (playing) setPlaying(false);
          var step = (e.shiftKey ? FPS : 1) * (e.code === 'ArrowRight' ? 1 : -1);
          seekTo((frameOf(t) + step) / FPS);
        }
      });
      sync();
      return { sync: sync };
    }

    function el(tag, style, text) {
      var e = document.createElement(tag);
      if (style) e.style.cssText = style;
      if (text != null) e.textContent = text;
      return e;
    }
    function btnCss() {
      return 'background:#26282d;color:#e8e8e8;border:1px solid #34363c;border-radius:5px;padding:5px 9px;' +
        'font:inherit;cursor:pointer';
    }

    FilmLive._instance = window.__film;
    return window.__film;
  }

  var mark = null;
  /** Register text drawn on a canvas this frame: {x, y, w, h (stage pixels), text, color, size, alpha}. */
  FilmLive.text = function (box) { if (mark) mark(box); };
  FilmLive.version = VERSION;
  FilmLive.coerce = coerce;
  window.FilmLive = FilmLive;
})();
