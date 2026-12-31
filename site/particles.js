// Particles that only oscillate. Each one swings back and forth along its own short line, out of
// step with its neighbours, so together they read as a cloud. The swing dies away and every
// particle comes to rest on a point of a word; then it grows again, the cloud re-forms and the
// particles drift to their places in the next word. Superposition, then a definite answer.

const WORDS = ["storagexx", "a × b"];
const HOLD = 2.6, SWING = 3.2; // seconds resting on a word / scattered between words

const canvas = document.getElementById("word");
if (canvas) {
  const ctx = canvas.getContext("2d");
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let W = 0, H = 0, N = 0, targets = [], particles = [];

  // Sample points from a word drawn off-screen, evenly thinned to n points.
  function sample(word, n) {
    const off = document.createElement("canvas");
    off.width = Math.max(1, Math.round(W)); off.height = Math.max(1, Math.round(H));
    const o = off.getContext("2d");
    let size = H * 0.82;
    o.font = `800 ${size}px ui-sans-serif, system-ui, "Segoe UI", sans-serif`;
    const fit = (W * 0.98) / o.measureText(word).width;
    if (fit < 1) { size *= fit; o.font = `800 ${size}px ui-sans-serif, system-ui, "Segoe UI", sans-serif`; }
    o.textBaseline = "middle";
    o.fillText(word, 0, H * 0.52);
    const data = o.getImageData(0, 0, off.width, off.height).data;
    const step = Math.max(2, Math.round(size / 26));
    const pts = [];
    for (let y = 0; y < off.height; y += step)
      for (let x = 0; x < off.width; x += step)
        if (data[(y * off.width + x) * 4 + 3] > 128) pts.push([x, y]);
    // Left-align, as the page's type is.
    const out = [];
    for (let i = 0; i < n; i++) out.push(pts[Math.floor((i * pts.length) / n)] || [W / 2, H / 2]);
    return out;
  }

  function build() {
    const dpr = Math.min(2, devicePixelRatio || 1);
    const r = canvas.getBoundingClientRect();
    W = r.width; H = r.height;
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    N = Math.round(Math.min(1400, Math.max(500, W * 1.1)));
    targets = WORDS.map((w) => sample(w, N));
    // Each particle keeps a fixed line direction, frequency and phase for its whole life.
    const rand = mulberry(7);
    particles = Array.from({ length: N }, () => ({
      dir: rand() * Math.PI,
      f: 0.7 + rand() * 0.9,
      ph: rand() * Math.PI * 2,
      reach: 0.5 + rand() * 0.8,
    }));
  }

  function mulberry(a) {
    return () => {
      a |= 0; a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  const ease = (x) => x * x * (3 - 2 * x);

  function draw(t) {
    ctx.clearRect(0, 0, W, H);
    const cycle = HOLD + SWING;
    const k = Math.floor(t / cycle), u = t - k * cycle;
    const from = targets[k % WORDS.length], to = targets[(k + 1) % WORDS.length];
    // Amplitude: zero while holding a word, swelling and dying away between words.
    const s = u < HOLD ? 0 : (u - HOLD) / SWING;
    const amp = Math.sin(Math.PI * s) ** 2 * Math.min(W, H) * 0.32;
    const mix = ease(Math.min(1, Math.max(0, (s - 0.2) / 0.6)));
    const dot = Math.max(1.3, H / 120);
    ctx.fillStyle = "rgba(255,255,255,0.92)";
    for (let i = 0; i < N; i++) {
      const p = particles[i];
      const x0 = from[i][0] + (to[i][0] - from[i][0]) * mix;
      const y0 = from[i][1] + (to[i][1] - from[i][1]) * mix;
      const d = amp * p.reach * Math.cos(t * p.f * 2 * Math.PI + p.ph);
      ctx.fillRect(x0 + Math.cos(p.dir) * d - dot / 2, y0 + Math.sin(p.dir) * d - dot / 2, dot, dot);
    }
  }

  build();
  addEventListener("resize", () => { build(); if (still) draw(0); });
  if (still) draw(0);
  else {
    const t0 = performance.now();
    const loop = (now) => { draw(Math.max(0, now - t0) / 1000); requestAnimationFrame(loop); };
    requestAnimationFrame(loop);
  }
}
