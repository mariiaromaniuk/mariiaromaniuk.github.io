// Page background: soft color gradients that follow the mouse. Without a
// mouse (phones, or the cursor outside the window) they rest in place.
// Dark mode: a full-page wash of teal, green and a little pink, added
//   together like light. The first light follows the cursor, the second
//   drifts to the opposite side, the third moves along the bottom.
// Light mode: the site's original pastels (light blue, lavender,
//   periwinkle) moving the same smooth way as dark mode, with slightly
//   smaller patches so the cream background still shows.
// Follows the theme from theme.js.
(function () {
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // color: [r, g, b, opacity]. ease: how quickly it follows (0..1).
  var DARK_LIGHTS = [
    { color: [15, 143, 134, 0.30], ease: 0.06,             // teal
      radius: function (w, h) { return Math.max(w, h) * 0.6; },
      follow: function (x, y) { return [x, y]; },
      rest: function (w, h) { return [w * 0.2, h * 0.8]; } },
    { color: [44, 96, 76, 0.22], ease: 0.04,              // muted green
      radius: function (w, h) { return Math.max(w, h) * 0.65; },
      follow: function (x, y, w, h) { return [w - x * 0.6, h - y * 0.6]; },
      rest: function (w, h) { return [w * 0.85, h * 0.15]; } },
    { color: [255, 0, 84, 0.16], ease: 0.025,              // pink
      radius: function (w, h) { return Math.max(w, h) * 0.55; },
      follow: function (x, y, w, h) { return [w * 0.5 + (x - w / 2) * 0.25, h * 0.95]; },
      rest: function (w, h) { return [w * 0.55, h]; } }
  ];

  // light mode moves like dark mode: three large round patches that glide
  // together (one at the cursor, one drifting to the opposite side, one
  // along the bottom), a little smaller so the cream still shows through
  var LIGHT_LIGHTS = [
    { color: [189, 229, 240, 0.92], ease: 0.06,             // light blue
      radius: function (w, h) { return Math.max(w, h) * 0.5; },
      follow: function (x, y) { return [x, y]; },
      rest: function (w, h) { return [w * 0.12, h * 0.85]; } },
    { color: [221, 211, 255, 0.92], ease: 0.045,            // lavender
      radius: function (w, h) { return Math.max(w, h) * 0.5; },
      follow: function (x, y, w, h) { return [w - x * 0.6, h - y * 0.6]; },
      rest: function (w, h) { return [w * 0.45, h * 1.0]; } },
    { color: [204, 218, 251, 0.88], ease: 0.035,          // periwinkle
      radius: function (w, h) { return Math.max(w, h) * 0.45; },
      follow: function (x, y, w, h) { return [w * 0.5 + (x - w / 2) * 0.4, h * 0.9]; },
      rest: function (w, h) { return [w * 0.02, h * 0.5]; } }
  ];

  // soft falloff with no visible edge (roughly a bell curve)
  var FALLOFF = [[0, 1], [0.2, 0.85], [0.4, 0.55], [0.6, 0.27], [0.8, 0.08], [1, 0]];

  var canvas = document.createElement("canvas");
  canvas.className = "bg-canvas";
  canvas.setAttribute("aria-hidden", "true");
  document.body.prepend(canvas);
  var ctx = canvas.getContext("2d");

  var w = 0, h = 0;
  var mouse = null;            // { x, y } while the cursor is over the page
  var running = false;
  // both themes keep their own lights moving, so switching themes is smooth
  var sets = [DARK_LIGHTS, LIGHT_LIGHTS].map(function (cfg) {
    return { cfg: cfg, lights: cfg.map(function () { return { x: 0, y: 0 }; }) };
  });

  function rgba(c, alpha) {
    return "rgba(" + c[0] + "," + c[1] + "," + c[2] + "," + alpha + ")";
  }

  function isDark() {
    return window.isDarkTheme ? window.isDarkTheme() : false;
  }

  function target(l) {
    return mouse ? l.follow(mouse.x, mouse.y, w, h) : l.rest(w, h);
  }

  function draw() {
    var dark = isDark(), set = sets[dark ? 0 : 1];
    ctx.clearRect(0, 0, w, h);
    // in dark mode the colors add up like light; in light mode they blend
    ctx.globalCompositeOperation = dark ? "lighter" : "source-over";
    set.lights.forEach(function (l, i) {
      var c = set.cfg[i], r = c.radius(w, h), col = c.color;
      var g = ctx.createRadialGradient(0, 0, 0, 0, 0, r);
      FALLOFF.forEach(function (s) { g.addColorStop(s[0], rgba(col, col[3] * s[1])); });
      ctx.save();
      ctx.translate(l.x, l.y);
      ctx.fillStyle = g;
      ctx.fillRect(-r, -r, r * 2, r * 2);
      ctx.restore();
    });
    ctx.globalCompositeOperation = "source-over";
  }

  function place() {
    sets.forEach(function (set) {
      set.lights.forEach(function (l, i) {
        var t = target(set.cfg[i]);
        l.x = t[0]; l.y = t[1];
      });
    });
  }

  function resize() {
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    // size comes from the CSS (full screen, including the space under
    // the phone browser's bars)
    w = canvas.clientWidth || window.innerWidth;
    h = canvas.clientHeight || window.innerHeight;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (!running) place();
    draw();
  }

  // animate only while the lights are still moving toward their targets
  function tick() {
    var moving = false;
    sets.forEach(function (set) {
      set.lights.forEach(function (l, i) {
        var c = set.cfg[i], t = target(c);
        l.x += (t[0] - l.x) * c.ease;
        l.y += (t[1] - l.y) * c.ease;
        if (Math.abs(t[0] - l.x) > 0.5 || Math.abs(t[1] - l.y) > 0.5) moving = true;
      });
    });
    draw();
    if (moving) {
      requestAnimationFrame(tick);
    } else {
      running = false;
    }
  }

  function wake() {
    if (reduceMotion) {
      place();
      draw();
      return;
    }
    if (!running) {
      running = true;
      requestAnimationFrame(tick);
    }
  }

  window.addEventListener("pointermove", function (e) {
    if (e.pointerType === "touch") return;
    mouse = { x: e.clientX, y: e.clientY };
    wake();
  }, { passive: true });

  function leave() {
    mouse = null;
    wake();
  }

  document.documentElement.addEventListener("pointerleave", leave);
  window.addEventListener("blur", leave);
  window.addEventListener("resize", resize);
  window.addEventListener("themechange", draw);

  resize();
})();
