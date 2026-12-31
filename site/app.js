// storagexx static site: reference results plus live in-browser training (Pyodide worker).

const SVG = "http://www.w3.org/2000/svg";
const $ = (id) => document.getElementById(id);
const tooltip = $("tooltip");
const DEFAULT_ENV = { chi1: 1.0, chi2: 0.2, chi3: 0.05, noise_std: 0.02, drift: 0.05 };
const DEFAULT_WEIGHTS = { latency: 0.5, energy: 0.1, drift: 1.0 };

const state = {
  tab: "reference",
  reference: null,
  live: { env: { ...DEFAULT_ENV }, weights: { ...DEFAULT_WEIGHTS }, seed: 1, rows: [], gens: [], feas: null, pareto: [], engine: "idle" },
};
let worker = null;

// ---------- formatting ------------------------------------------------------------------

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (v, d = 1) => (v == null || Number.isNaN(+v) ? "—" : Number(v).toFixed(d));
const fmtInt = (v) => (v == null ? "—" : Number(v).toLocaleString());
const fmtSci = (v) => (v == null ? "—" : Math.abs(v) >= 0.01 && Math.abs(v) < 1000 ? Number(v).toPrecision(3) : Number(v).toExponential(1));
const row = (k, v) => `<div class="row"><span>${esc(k)}</span><span>${esc(v)}</span></div>`;

// ---------- persistence (IndexedDB, one record) -----------------------------------------

function idb() {
  return new Promise((resolve, reject) => {
    const r = indexedDB.open("storagexx", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("kv");
    r.onsuccess = () => resolve(r.result);
    r.onerror = () => reject(r.error);
  });
}
async function idbGet(key) {
  const db = await idb();
  return new Promise((res) => { const t = db.transaction("kv").objectStore("kv").get(key); t.onsuccess = () => res(t.result); t.onerror = () => res(undefined); });
}
async function idbSet(key, value) {
  const db = await idb();
  return new Promise((res) => { const t = db.transaction("kv", "readwrite"); value === undefined ? t.objectStore("kv").delete(key) : t.objectStore("kv").put(value, key); t.oncomplete = () => res(); t.onerror = () => res(); });
}
const saveLive = () => { const l = state.live; return idbSet("live", { env: l.env, weights: l.weights, seed: l.seed, rows: l.rows, gens: l.gens, feas: l.feas }); };

// ---------- data helpers ----------------------------------------------------------------

// Non-dominated set: maximise bits, minimise latency and energy. Latency takes few values,
// so a sweep in energy order with a running best-bits-per-latency is O(n log n).
function paretoFront(evals) {
  const lats = [...new Set(evals.map((e) => e.latency))].sort((a, b) => a - b);
  const best = lats.map(() => -Infinity);
  const sorted = [...evals].sort((a, b) => a.energy - b.energy || b.effective_bits - a.effective_bits || a.latency - b.latency);
  const front = [];
  for (const e of sorted) {
    const li = lats.indexOf(e.latency);
    let dominated = false;
    for (let i = 0; i <= li; i++) if (best[i] >= e.effective_bits) { dominated = true; break; }
    if (!dominated) front.push(e);
    best[li] = Math.max(best[li], e.effective_bits);
  }
  return front;
}

function dataset() {
  if (state.tab === "reference") {
    const r = state.reference;
    if (!r) return null;
    return {
      kind: "reference", env: r.run.environment, generations: r.generations, scatter: r.sample,
      pareto: r.pareto, top: r.top.slice(0, 15), feas: r.feasibility, evaluations: r.summary.evaluations,
      meta: `Reference run · ${fmtInt(r.summary.evaluations)} setups over ${fmtInt(r.summary.generations)} rounds · exported ${r.exported.slice(0, 10)}`,
    };
  }
  const l = state.live;
  const top = [...l.rows].sort((a, b) => b.fitness - a.fitness).slice(0, 15);
  return {
    kind: "live", env: l.env, generations: l.gens, scatter: l.rows.slice(-1500), pareto: l.pareto, top,
    feas: l.feas, evaluations: l.rows.length,
    meta: l.rows.length ? `Your run · ${fmtInt(l.rows.length)} setups over ${fmtInt(l.gens.length)} rounds · saved in this browser` : "",
  };
}

// ---------- tooltip & chart scaffolding -------------------------------------------------

function showTip(html, x, y) {
  tooltip.innerHTML = html; tooltip.hidden = false;
  const r = tooltip.getBoundingClientRect();
  let left = x + 14, top = y + 14;
  if (left + r.width > innerWidth - 8) left = x - r.width - 14;
  if (top + r.height > innerHeight - 8) top = y - r.height - 14;
  tooltip.style.left = `${left}px`; tooltip.style.top = `${top}px`;
}
const hideTip = () => { tooltip.hidden = true; };

function el(tag, attrs = {}, parent) {
  const n = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (parent) parent.appendChild(n);
  return n;
}

function niceTicks(min, max, count = 5) {
  if (min === max) { min -= 1; max += 1; }
  const span = max - min;
  const step0 = Math.pow(10, Math.floor(Math.log10(span / count)));
  const err = (count * step0) / span;
  const step = step0 * (err <= 0.15 ? 10 : err <= 0.35 ? 5 : err <= 0.75 ? 2 : 1);
  const ticks = [];
  const hi = Math.ceil(max / step - 1e-9) * step;
  for (let t = Math.floor(min / step + 1e-9) * step; t <= hi + 1e-9; t += step) ticks.push(+t.toFixed(10));
  return ticks;
}

function frame(container, xLabel, yLabel) {
  container.innerHTML = "";
  const W = container.clientWidth || 600, H = container.clientHeight || 280;
  const m = { top: 12, right: 76, bottom: 40, left: 46 };
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${yLabel} by ${xLabel}` }, container);
  el("text", { x: m.left + (W - m.left - m.right) / 2, y: H - 4, "text-anchor": "middle", class: "axis-title" }, svg).textContent = xLabel;
  el("text", { transform: `translate(12 ${m.top + (H - m.top - m.bottom) / 2}) rotate(-90)`, "text-anchor": "middle", class: "axis-title" }, svg).textContent = yLabel;
  return { svg, W, H, m, iw: W - m.left - m.right, ih: H - m.top - m.bottom };
}

function axes(f, xs, ys, xTicks, yTicks, xFmt, yFmt) {
  const g = el("g", { class: "grid" }, f.svg), ax = el("g", { class: "axis" }, f.svg);
  for (const t of yTicks) {
    el("line", { x1: f.m.left, x2: f.m.left + f.iw, y1: ys(t), y2: ys(t) }, g);
    el("text", { x: f.m.left - 8, y: ys(t) + 4, "text-anchor": "end" }, ax).textContent = yFmt(t);
  }
  for (const t of xTicks) el("text", { x: xs(t), y: f.m.top + f.ih + 16, "text-anchor": "middle" }, ax).textContent = xFmt(t);
  el("line", { x1: f.m.left, x2: f.m.left + f.iw, y1: f.m.top + f.ih, y2: f.m.top + f.ih, class: "baseline" }, f.svg);
}

function svgPoint(svg, ev) {
  const pt = svg.createSVGPoint(); pt.x = ev.clientX; pt.y = ev.clientY;
  return pt.matrixTransform(svg.getScreenCTM().inverse());
}

const empty = (c, msg) => { c.innerHTML = `<div class="empty">${esc(msg)}</div>`; };

// ---------- charts ----------------------------------------------------------------------

function renderLearning(d) {
  const c = $("learning-chart");
  $("lc-legend").innerHTML = `<span><i style="background:var(--series-1)"></i>Best setup</span><span><i style="background:var(--series-2)"></i>Typical setup (median)</span>`;
  const gens = d.generations;
  if (gens.length < 2) { $("learning-table").innerHTML = ""; return empty(c, d.kind === "live" ? "Start training to watch the search learn." : "No data."); }
  const f = frame(c, "Round of the search", "Score");
  const series = [{ key: "best_fitness", color: "var(--series-1)" }, { key: "median_fitness", color: "var(--series-2)" }];
  const xMin = gens[0].generation, xMax = gens[gens.length - 1].generation;
  const vals = gens.flatMap((g) => [g.best_fitness, g.median_fitness]);
  const yT = niceTicks(Math.min(...vals), Math.max(...vals));
  const yMin = yT[0], yMax = yT[yT.length - 1];
  const xs = (x) => f.m.left + ((x - xMin) / Math.max(1, xMax - xMin)) * f.iw;
  const ys = (y) => f.m.top + f.ih - ((y - yMin) / (yMax - yMin)) * f.ih;
  axes(f, xs, ys, niceTicks(xMin, xMax, 6).filter((t) => Number.isInteger(t) && t >= xMin && t <= xMax), yT, fmtInt, (v) => fmt(v, 0));
  // Thin long series for drawing (keep every point under ~600).
  const stride = Math.max(1, Math.ceil(gens.length / 600));
  const drawn = gens.filter((_, i) => i % stride === 0 || i === gens.length - 1);
  for (const s of series) {
    const p = drawn.map((g, i) => `${i ? "L" : "M"}${xs(g.generation).toFixed(1)},${ys(g[s.key]).toFixed(1)}`).join("");
    el("path", { d: p, fill: "none", stroke: s.color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, f.svg);
  }
  const last = gens[gens.length - 1];
  let yb = ys(last.best_fitness), ym = ys(last.median_fitness);
  if (Math.abs(yb - ym) < 14) { const mid = (yb + ym) / 2; yb = mid - 7; ym = mid + 7; }
  el("text", { x: f.m.left + f.iw + 6, y: yb + 4, class: "label" }, f.svg).textContent = `Best ${fmt(last.best_fitness, 2)}`;
  el("text", { x: f.m.left + f.iw + 6, y: ym + 4, class: "label" }, f.svg).textContent = "Typical";

  const cross = el("line", { class: "crosshair", y1: f.m.top, y2: f.m.top + f.ih, visibility: "hidden" }, f.svg);
  const dots = series.map((s) => el("circle", { r: 4, fill: s.color, stroke: "var(--surface-1)", "stroke-width": 2, visibility: "hidden" }, f.svg));
  const hit = el("rect", { x: f.m.left, y: f.m.top, width: f.iw, height: f.ih, fill: "transparent" }, f.svg);
  hit.addEventListener("mousemove", (ev) => {
    const p = svgPoint(f.svg, ev);
    const gx = xMin + ((p.x - f.m.left) / f.iw) * (xMax - xMin);
    let lo = 0, hi = gens.length - 1;
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (gens[mid].generation < gx) lo = mid; else hi = mid; }
    const g = Math.abs(gens[lo].generation - gx) < Math.abs(gens[hi].generation - gx) ? gens[lo] : gens[hi];
    const x = xs(g.generation);
    cross.setAttribute("x1", x); cross.setAttribute("x2", x); cross.setAttribute("visibility", "visible");
    series.forEach((s, i) => { dots[i].setAttribute("cx", x); dots[i].setAttribute("cy", ys(g[s.key])); dots[i].setAttribute("visibility", "visible"); });
    showTip(`<b>Round ${fmtInt(g.generation)}</b>${row("Best score", fmt(g.best_fitness, 3))}${row("Typical score", fmt(g.median_fitness, 3))}${row("Best precision", `${fmt(g.best_bits, 2)} bits`)}${row("Setups tested", fmtInt(g.evaluations_total))}`, ev.clientX, ev.clientY);
  });
  hit.addEventListener("mouseleave", () => { cross.setAttribute("visibility", "hidden"); dots.forEach((x) => x.setAttribute("visibility", "hidden")); hideTip(); });

  const rows = gens.slice(-200).reverse().map((g) => `<tr><td class="num">${g.generation}</td><td class="num">${fmt(g.best_fitness, 3)}</td><td class="num">${fmt(g.median_fitness, 3)}</td><td class="num">${fmt(g.best_bits, 2)}</td></tr>`).join("");
  $("learning-table").innerHTML = `<table class="data"><thead><tr><th class="num">Round</th><th class="num">Best score</th><th class="num">Typical</th><th class="num">Best bits</th></tr></thead><tbody>${rows}</tbody></table>`;
}

const refText = (e) => (e.use_reference ? `${e.fr1} + ${e.fr2} Hz, strength ${fmt(e.ref_drive, 2)}` : "none");

function setupTip(e, title) {
  return `<b>${esc(title)}</b>${row("Waves", `${e.f1} Hz + ${e.f2} Hz`)}${row("Reference pair", refText(e))}${row("Wave strength", fmt(e.drive, 2))}${row("Listening time", `${e.duration} s`)}${row("Detector", `${e.adc_bits} bits`)}${row("Precision", `${fmt(e.effective_bits, 2)} bits`)}${row("If material drifts", `${fmt(e.drift_bits, 2)} bits`)}${row("Energy", fmtSci(e.energy))}`;
}

function renderScatter(d) {
  const c = $("scatter-chart");
  $("sc-legend").innerHTML = `<span><i class="dot" style="background:var(--series-1)"></i>Tested setup</span><span><i class="dot" style="background:var(--series-2)"></i>Best trade-off</span>`;
  const pts = d.scatter.filter((e) => e.energy > 0);
  if (!pts.length) { $("pareto-table").innerHTML = ""; return empty(c, d.kind === "live" ? "Tested setups will appear here." : "No data."); }
  const f = frame(c, "Energy per answer (log scale)", "Precision (bits)");
  const front = d.pareto.filter((e) => e.energy > 0).sort((a, b) => a.energy - b.energy);
  const all = pts.concat(front);
  const lx = all.map((e) => Math.log10(e.energy));
  const x0 = Math.floor(Math.min(...lx)), x1 = Math.ceil(Math.max(...lx));
  const yT = niceTicks(Math.min(0, ...all.map((e) => e.effective_bits)), Math.max(...all.map((e) => e.effective_bits)));
  const yMin = yT[0], yMax = yT[yT.length - 1];
  const xs = (v) => f.m.left + ((Math.log10(v) - x0) / Math.max(1, x1 - x0)) * f.iw;
  const ys = (y) => f.m.top + f.ih - ((y - yMin) / (yMax - yMin)) * f.ih;
  const xTicks = []; for (let k = x0; k <= x1; k++) xTicks.push(Math.pow(10, k));
  axes(f, xs, ys, xTicks, yT, (v) => (v >= 1 ? fmtInt(v) : String(v)), (v) => fmt(v, 0));
  const frontIds = new Set(front.map((e) => `${e.f1}-${e.f2}-${e.duration}-${e.drive}-${e.adc_bits}`));
  const keyOf = (e) => `${e.f1}-${e.f2}-${e.duration}-${e.drive}-${e.adc_bits}`;
  const g1 = el("g", {}, f.svg);
  const plain = pts.filter((e) => !frontIds.has(keyOf(e)));
  for (const e of plain) el("circle", { cx: xs(e.energy), cy: ys(e.effective_bits), r: 4, fill: "var(--series-1)", "fill-opacity": 0.5 }, g1);
  for (const e of front) el("circle", { cx: xs(e.energy), cy: ys(e.effective_bits), r: 5, fill: "var(--series-2)", stroke: "var(--surface-1)", "stroke-width": 2 }, f.svg);
  const top = front.reduce((a, b) => (!a || b.effective_bits > a.effective_bits ? b : a), null);
  if (top) el("text", { x: xs(top.energy) - 8, y: ys(top.effective_bits) - 10, "text-anchor": "end", class: "label" }, f.svg).textContent = `${fmt(top.effective_bits, 1)} bits`;

  const targets = front.map((e) => ({ e, p: true })).concat(plain.map((e) => ({ e, p: false })));
  const ring = el("circle", { r: 8, fill: "none", stroke: "var(--text-primary)", "stroke-width": 1.5, visibility: "hidden" }, f.svg);
  const hit = el("rect", { x: f.m.left, y: f.m.top, width: f.iw, height: f.ih, fill: "transparent" }, f.svg);
  hit.addEventListener("mousemove", (ev) => {
    const p = svgPoint(f.svg, ev);
    let bd = 14, h = null;
    for (const t of targets) { const dd = Math.hypot(xs(t.e.energy) - p.x, ys(t.e.effective_bits) - p.y); if (dd < bd) { bd = dd; h = t; } }
    if (!h) { ring.setAttribute("visibility", "hidden"); return hideTip(); }
    ring.setAttribute("cx", xs(h.e.energy)); ring.setAttribute("cy", ys(h.e.effective_bits)); ring.setAttribute("visibility", "visible");
    showTip(setupTip(h.e, h.p ? "Best trade-off" : "Tested setup"), ev.clientX, ev.clientY);
  });
  hit.addEventListener("mouseleave", () => { ring.setAttribute("visibility", "hidden"); hideTip(); });

  const rows = front.map((e) => `<tr><td>${e.f1} + ${e.f2}</td><td class="num">${fmt(e.drive, 2)}</td><td class="num">${e.duration}</td><td class="num">${e.adc_bits}</td><td class="num">${fmt(e.effective_bits, 2)}</td><td class="num">${fmtSci(e.energy)}</td></tr>`).join("");
  $("pareto-table").innerHTML = `<table class="data"><thead><tr><th>Waves (Hz)</th><th class="num">Strength</th><th class="num">Listen (s)</th><th class="num">Detector bits</th><th class="num">Precision</th><th class="num">Energy</th></tr></thead><tbody>${rows}</tbody></table>`;
}

// ---------- verdict, tiles, best setup, scorecard ---------------------------------------

const ICONS = {
  pass: (s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 16 16"><circle cx="8" cy="8" r="7" fill="currentColor"/><path d="M4.5 8.2l2.3 2.3 4.7-4.8" stroke="#fff" stroke-width="1.8" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  partial: (s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 16 16"><path d="M8 1.2l7 12.6H1z" fill="currentColor"/><path d="M8 6v3.6" stroke="#191919" stroke-width="1.6" stroke-linecap="round"/><circle cx="8" cy="11.6" r=".9" fill="#191919"/></svg>`,
  fail: (s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 16 16"><circle cx="8" cy="8" r="7" fill="currentColor"/><path d="M5.3 5.3l5.4 5.4M10.7 5.3l-5.4 5.4" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/></svg>`,
  pending: (s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 16 16"><circle cx="8" cy="8" r="6.2" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M8 4.6V8l2.2 1.4" stroke="currentColor" stroke-width="1.6" fill="none" stroke-linecap="round"/></svg>`,
};
const STATUS_LABEL = { pass: "Yes", partial: "Partly", fail: "No", pending: "Too early" };
const PLAIN = {
  precision: ["Is it accurate enough?", "Answers must be good to 8 bits (about 1 part in 256), despite detector noise and imperfect hardware."],
  drift: ["Does it survive the material drifting?", "Real materials change slightly over time. Can it stay usefully accurate without being recalibrated?"],
  attribution: ["Is the material really doing the maths?", "With the nonlinearity switched off, the same setup must stop producing the product. Otherwise the software is cheating."],
  readout: ["Is it cheaper than multiplying digitally?", "Counts the work the detector does to read one answer, compared with a single digital multiplication."],
  encoding: ["Did the search learn to avoid interference?", "Some frequency pairs create stray waves that land on the answer. The best setups should avoid them."],
  convergence: ["Has the search finished learning?", "Results are only final once new rounds stop finding better setups."],
  evidence: ["Is there enough evidence?", "At least 200 different setups must be tested before drawing conclusions."],
};

function verdictStatus(feas) {
  if (!feas || !feas.criteria?.length) return "pending";
  const s = Object.fromEntries(feas.criteria.map((c) => [c.key, c.status]));
  if (s.convergence === "pending" || s.evidence === "pending") return "pending";
  if (s.precision === "fail") return "fail";
  return Object.values(s).every((v) => v === "pass") ? "pass" : "partial";
}

function renderSummary(d) {
  const feas = d.feas;
  const vs = verdictStatus(feas);
  const icon = $("verdict-icon");
  icon.innerHTML = `<span class="status ${vs}">${ICONS[vs](30)}</span>`;
  $("verdict-label").textContent = d.kind === "reference" ? "Verdict from the reference run" : "Verdict from your run so far";
  $("verdict").textContent = feas?.verdict ?? (d.kind === "live" ? "No verdict yet. Start training below." : "Loading…");
  $("source-meta").textContent = d.meta;

  const crit = Object.fromEntries((feas?.criteria ?? []).map((c) => [c.key, c]));
  const best = d.top[0];
  const evals = d.scatter.concat(d.pareto, d.top);
  $("t-evals").textContent = fmtInt(d.evaluations || 0);
  $("t-gens").textContent = d.generations.length ? `over ${fmtInt(d.generations.length)} rounds` : "";
  $("t-bits").textContent = evals.length ? fmt(Math.max(...evals.map((e) => e.effective_bits)), 1) : "—";
  $("t-drift").textContent = evals.length ? fmt(Math.max(...evals.map((e) => e.drift_bits)), 1) : "—";
  $("t-drift-note").textContent = `bits at ±${Math.round((d.env?.drift ?? 0.05) * 100)}% drift, no recalibration (reference channel allowed)`;
  $("t-macs").textContent = crit.readout ? fmtInt(parseInt(crit.readout.value, 10)) : best ? fmtInt(best.decoder_macs) : "—";

  if (best) {
    const levels = Math.round(Math.pow(2, best.effective_bits));
    $("best-sentence").innerHTML = `Send waves at <b>${best.f1} Hz</b> and <b>${best.f2} Hz</b> with strength <b>${fmt(best.drive, 2)}</b>, then listen at <b>${best.f1 + best.f2} Hz</b> for <b>${best.duration} s</b> with a <b>${best.adc_bits}-bit</b> detector.${best.use_reference ? ` Alongside the data, send a known <b>reference pair</b> at <b>${best.fr1} Hz</b> and <b>${best.fr2} Hz</b>; dividing by its product at ${best.fr1 + best.fr2} Hz cancels drift in the material.` : ""} Answers come out good to <b>${fmt(best.effective_bits, 1)} bits</b>, about 1 part in ${fmtInt(levels)}.`;
    $("best-kv").innerHTML = [
      ["Reference channel", best.use_reference ? `yes (${best.fr1} + ${best.fr2} Hz)` : "no"],
      ["Typical error", fmtSci(best.rmse)],
      ["If the material drifts", `${fmt(best.drift_bits, 1)} bits`],
      ["Energy per answer", fmtSci(best.energy)],
      ["Readout work", `${fmtInt(best.decoder_macs)} operations`],
      ["Stray-wave collisions", best.collisions ? `${best.collisions}` : "none"],
      ["Control test", best.null_control_ok ? "passed" : "FAILED"],
    ].map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("");
  } else {
    $("best-sentence").textContent = d.kind === "live" ? "Nothing yet. Start training and the best setup will appear here." : "—";
    $("best-kv").innerHTML = "";
  }

  $("criteria").innerHTML = (feas?.criteria ?? []).map((c) => {
    const [title, plain] = PLAIN[c.key] ?? [c.name, c.finding];
    return `<article class="crit" title="${esc(c.finding)}"><div class="crit-head"><h3>${esc(title)}</h3><span class="status ${esc(c.status)}">${ICONS[c.status]?.() ?? ""}${STATUS_LABEL[c.status] ?? esc(c.status)}</span></div><p>${esc(plain)}</p><div class="measure">Measured <b>${esc(c.value)}</b> · pass mark ${esc(c.threshold)}</div></article>`;
  }).join("") || `<p class="muted">The scorecard appears once there is data.</p>`;

  const head = `<thead><tr><th class="num">#</th><th>Waves (Hz)</th><th class="num">Strength</th><th class="num">Listen (s)</th><th class="num">Detector bits</th><th>Reference</th><th class="num">Precision</th><th class="num">If drifting</th><th class="num">Energy</th><th class="num">Score</th></tr></thead>`;
  $("top-table").innerHTML = head + `<tbody>${d.top.map((e, i) => `<tr><td class="num">${i + 1}</td><td>${e.f1} + ${e.f2}</td><td class="num">${fmt(e.drive, 2)}</td><td class="num">${e.duration}</td><td class="num">${e.adc_bits}</td><td>${e.use_reference ? `${e.fr1} + ${e.fr2}` : "—"}</td><td class="num">${fmt(e.effective_bits, 2)}</td><td class="num">${fmt(e.drift_bits, 2)}</td><td class="num">${fmtSci(e.energy)}</td><td class="num">${fmt(e.fitness, 3)}</td></tr>`).join("")}</tbody>`;
}

function render() {
  const d = dataset();
  $("live-panel").hidden = state.tab !== "live";
  for (const b of document.querySelectorAll(".tabs button")) b.setAttribute("aria-selected", String(b.dataset.tab === state.tab));
  if (!d) return;
  renderSummary(d);
  renderLearning(d);
  renderScatter(d);
}

function setTab(tab) { state.tab = tab; render(); }

// ---------- live engine -----------------------------------------------------------------

function engineUI() {
  const l = state.live, btn = $("engine-start"), prog = $("progress");
  $("engine-reset").hidden = !(l.rows.length || l.engine === "running" || l.engine === "paused");
  btn.disabled = l.engine === "loading";
  prog.hidden = l.engine !== "loading";
  const titles = { idle: "Run the search yourself", loading: "Starting the engine…", running: "Training in your browser", paused: "Training paused", error: "Something went wrong" };
  $("engine-title").textContent = titles[l.engine] ?? titles.idle;
  btn.textContent = l.engine === "running" ? "Pause" : l.engine === "paused" || l.rows.length ? "Resume training" : "Start training";
}

function ensureWorker(build) {
  if (worker) return;
  // Versioned URL so a new deployment is never shadowed by a cached worker.
  worker = new Worker(`worker.js?v=${encodeURIComponent(build || "dev")}`);
  worker.onmessage = async (ev) => {
    const m = ev.data, l = state.live;
    if (m.type === "loading") {
      $("progress-bar").style.width = `${m.pct}%`;
      $("engine-text").textContent = `${m.stage}… (first start downloads about 30 MB; later starts are faster)`;
    } else if (m.type === "ready") {
      worker.postMessage({ type: "start", env: { ...l.env, seed: 0 }, weights: l.weights, seed: l.seed, rows: l.rows, generation: l.gens.length ? l.gens[l.gens.length - 1].generation : 0 });
    } else if (m.type === "started") {
      l.ready = true;
      l.engine = "running";
      $("engine-text").textContent = m.restored ? `Resumed your saved run (${fmtInt(m.restored)} setups). Each round tests up to 16 new setups.` : "Each round breeds and tests up to 16 new setups. Leave this tab open to keep training.";
      worker.postMessage({ type: "run", generations: l.gens });
      engineUI();
    } else if (m.type === "generation") {
      l.rows.push(...m.new);
      l.gens.push(m.generation);
      if (m.feasibility) l.feas = m.feasibility;
      if (m.generation.generation % 3 === 0 || l.gens.length < 4) l.pareto = paretoFront(l.rows);
      if (m.generation.generation % 5 === 0) saveLive();
      if (state.tab === "live") render();
    } else if (m.type === "paused") {
      l.engine = "paused"; saveLive(); engineUI();
    } else if (m.type === "error") {
      l.engine = "error";
      $("engine-text").textContent = `Error: ${m.message}`;
      engineUI();
    }
  };
}

async function startOrPause() {
  const l = state.live;
  if (l.engine === "running") { worker.postMessage({ type: "pause" }); return; }
  if (l.ready) { l.engine = "running"; worker.postMessage({ type: "run", generations: l.gens }); engineUI(); return; }
  l.engine = "loading"; engineUI();
  let manifest = { wheel: "storagexx-0.1.0.dev0-py3-none-any.whl", build: "dev" };
  try { manifest = { ...manifest, ...(await (await fetch("wheel.json", { cache: "no-store" })).json()) }; } catch { /* use default */ }
  ensureWorker(manifest.build);
  const wheelUrl = new URL(manifest.wheel, location.href);
  wheelUrl.searchParams.set("v", manifest.build);
  worker.postMessage({ type: "init", wheelUrl: wheelUrl.href });
}

async function resetLive(env = state.live.env, weights = state.live.weights) {
  const l = state.live;
  if (l.engine === "running") worker.postMessage({ type: "pause" });
  Object.assign(l, { env, weights, seed: l.seed + 1, rows: [], gens: [], feas: null, pareto: [] });
  await idbSet("live", undefined);
  if (l.ready) {
    worker.postMessage({ type: "start", env: { ...env, seed: 0 }, weights, seed: l.seed, rows: [], generation: 0 });
  } else {
    l.engine = "idle";
  }
  engineUI(); render();
}

// ---------- downloads -------------------------------------------------------------------

const COLUMNS = ["id", "generation", "f1", "f2", "duration", "drive", "adc_bits", "use_reference", "fr1", "fr2", "ref_drive", "effective_bits", "drift_bits", "rmse", "latency", "energy", "decoder_macs", "collisions", "null_ratio", "null_control_ok", "fitness"];
function download(name, text, type) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function rowsForDownload() {
  return state.tab === "reference" ? state.reference.sample : state.live.rows;
}
$("dl-csv").addEventListener("click", () => {
  const rows = rowsForDownload();
  const csv = [COLUMNS.join(","), ...rows.map((r) => COLUMNS.map((k) => r[k] ?? "").join(","))].join("\n");
  download(state.tab === "reference" ? "storagexx-reference-sample.csv" : "storagexx-my-run.csv", csv, "text/csv");
});
$("dl-json").addEventListener("click", () => {
  const l = state.live;
  const payload = state.tab === "reference" ? state.reference : { kind: "storagexx-browser-run", environment: l.env, weights: l.weights, feasibility: l.feas, generations: l.gens, evaluations: l.rows };
  download(state.tab === "reference" ? "storagexx-reference.json" : "storagexx-my-run.json", JSON.stringify(payload), "application/json");
});

// ---------- wiring ----------------------------------------------------------------------

for (const b of document.querySelectorAll("[data-tab]")) b.addEventListener("click", () => setTab(b.dataset.tab));
$("engine-start").addEventListener("click", startOrPause);
$("engine-reset").addEventListener("click", () => resetLive());
const MEDIA = { flat: [], one: [[200, 20, 4]], three: [[120, 15, 3], [200, 20, 4], [290, 25, 2]] };
const mediumEnv = (fd, n) => ({ resonances: MEDIA[fd.get("medium")] ?? [], res_shift: n("res_shift"), res_width_drift: n("res_width_pct") / 100, res_strength_drift: n("res_strength_pct") / 100 });
$("env-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const fd = new FormData(ev.target), n = (k) => Number(fd.get(k));
  resetLive(
    { chi1: n("chi1"), chi2: n("chi2"), chi3: n("chi3"), noise_std: n("noise_std"), drift: n("drift"), ...mediumEnv(fd, n) },
    { latency: n("latency"), energy: n("energy"), drift: n("w_drift") },
  );
});
// ---------- resonance study (static) ----------------------------------------------------------

const DRIFT_PASS = 6;

const resGain = (res, f, k = 0, unit = null) => res.reduce((g, [f0, w, R]) => {
  const sh = unit ? k * unit.res_shift : 0, dw = unit ? k * unit.res_width_drift : 0, ds = unit ? k * unit.res_strength_drift : 0;
  const x = (f - f0 - sh) / (w * (1 + dw));
  return g + (R * (1 + ds)) / (1 + x * x);
}, 1);

function renderResonanceShape(study) {
  const c = $("res-shape"), L = study.levels, res = study.resonances;
  const lastRef = [...L].reverse().find((l) => l.best_ref);
  const k = lastRef ? lastRef.severity : 0;
  const f = frame(c, "Frequency of the mixed wave, Hz", "Mixing strength");
  const xMax = 320, peak = Math.max(...Array.from({ length: 321 }, (_, x) => Math.max(resGain(res, x), resGain(res, x, k, study.unit))));
  const yT = niceTicks(0, peak, 3), yMax = yT[yT.length - 1];
  const xs = (x) => f.m.left + (x / xMax) * f.iw, ys = (y) => f.m.top + f.ih - (y / yMax) * f.ih;
  axes(f, xs, ys, [0, 80, 160, 240, 320], yT, (v) => fmt(v, 0), (v) => `${fmt(v, 0)}×`);
  const curve = (kk) => Array.from({ length: 321 }, (_, x) => `${x ? "L" : "M"}${xs(x).toFixed(1)},${ys(resGain(res, x, kk, study.unit)).toFixed(1)}`).join("");
  el("path", { d: curve(0), fill: "none", stroke: "var(--text-secondary)", "stroke-width": 2 }, f.svg);
  if (k) el("path", { d: curve(k), fill: "none", stroke: "var(--text-secondary)", "stroke-width": 2, "stroke-dasharray": "4 4" }, f.svg);
  el("text", { x: f.m.left + f.iw, y: f.m.top + 10, "text-anchor": "end", class: "label" }, f.svg).textContent = k ? `At calibration (solid); one possible drift at severity ${fmt(k, 0)} (dashed)` : "At calibration";
  if (lastRef) {
    const marks = [{ x: lastRef.best_ref.data_hz, name: "data" }, { x: lastRef.best_ref.ref_hz, name: "reference" }].sort((p, q) => p.x - q.x);
    marks.forEach((m, i) => {
      el("line", { x1: xs(m.x), x2: xs(m.x), y1: f.m.top, y2: f.m.top + f.ih, stroke: "var(--series-1)", "stroke-width": 2, "stroke-dasharray": m.name === "reference" ? "2 3" : null }, f.svg);
      el("text", { x: xs(m.x) + (i ? 6 : -6), y: f.m.top + 26 + i * 14, "text-anchor": i ? "start" : "end", class: "label" }, f.svg).textContent = `${m.name} ${m.x} Hz`;
    });
    $("res-shape-caption").textContent = `Grey: how strongly the material mixes waves at each frequency, with resonances at ${res.map((r) => `${r[0]} Hz`).join(", ")}. Blue lines: where the most drift-robust setup at the highest severity reads out its answer and its reference.`;
  }
}

const isNearPeak = (study, hz) => study.resonances.some(([f0, w]) => Math.abs(hz - f0) <= 2 * w);

function copeText(study, readouts) {
  const still = readouts.find((l) => l.severity === 0);
  const moving = readouts.filter((l) => l.severity > 0);
  const away = moving.filter((l) => !isNearPeak(study, l.best_ref.data_hz) && !isNearPeak(study, l.best_ref.ref_hz));
  const parts = [];
  if (still) parts.push(isNearPeak(study, still.best_ref.data_hz) ? `with no resonance drift, the search reads out on a peak (${still.best_ref.data_hz} Hz) to use its extra strength, reaching <b>${fmt(still.ref_drift_bits, 1)} bits</b>` : `with no resonance drift it reads out at ${still.best_ref.data_hz} Hz (${fmt(still.ref_drift_bits, 1)} bits)`);
  if (moving.length) parts.push(`once the resonances can drift, it ${away.length === moving.length ? "keeps both readouts off every peak" : `keeps both readouts off every peak in ${away.length} of ${moving.length} cases`} (${moving.map((l) => `${l.best_ref.data_hz} Hz`).join(", ")}) and keeps the reference within ${Math.max(...moving.map((l) => l.best_ref.spacing_hz))} Hz of the data readout`);
  return parts.join("; ");
}

const COMPONENT_NAMES = { position: "Resonances move only", width: "Widths change only", strength: "Strengths change only" };

function renderDispersion() {
  const study = state.dispersion, c = $("disp-chart");
  if (!study?.levels?.length) { $("dispersion").hidden = true; return; }
  renderResonanceShape(study);
  const L = study.levels, u = study.unit;
  $("disp-legend").innerHTML = `<span><i class="dot" style="background:var(--series-1)"></i>With reference channel</span><span><i class="dot" style="background:var(--series-2)"></i>Calibration only</span><span><i style="background:var(--axis)"></i>Pass mark (${DRIFT_PASS} bits)</span>`;
  const f = frame(c, "Drift severity (1 = move 5 Hz, width and strength ±10%)", "Precision under drift, bits");
  const series = [{ key: "ref_drift_bits", color: "var(--series-1)" }, { key: "plain_drift_bits", color: "var(--series-2)" }];
  const xMax = Math.max(...L.map((l) => l.severity));
  const vals = L.flatMap((l) => [l.ref_drift_bits, l.plain_drift_bits]).filter((v) => v != null).concat([0, DRIFT_PASS]);
  const yT = niceTicks(0, Math.max(...vals)), yMax = yT[yT.length - 1];
  const xs = (x) => f.m.left + Math.sqrt(x / xMax) * f.iw;
  const ys = (y) => f.m.top + f.ih - (y / yMax) * f.ih;
  axes(f, xs, ys, L.map((l) => l.severity), yT, (v) => fmt(v, v % 1 ? 2 : 0), (v) => fmt(v, 0));
  el("line", { x1: f.m.left, x2: f.m.left + f.iw, y1: ys(DRIFT_PASS), y2: ys(DRIFT_PASS), stroke: "var(--axis)", "stroke-dasharray": "4 4" }, f.svg);
  el("text", { x: f.m.left + f.iw + 6, y: ys(DRIFT_PASS) + 4, class: "axis-title" }, f.svg).textContent = "Pass mark";
  const lastY = {};
  for (const s of series) {
    const pts = L.filter((l) => l[s.key] != null);
    el("path", { d: pts.map((l, i) => `${i ? "L" : "M"}${xs(l.severity).toFixed(1)},${ys(l[s.key]).toFixed(1)}`).join(""), fill: "none", stroke: s.color, "stroke-width": 2, "stroke-linejoin": "round" }, f.svg);
    for (const l of pts) el("circle", { cx: xs(l.severity), cy: ys(l[s.key]), r: 4.5, fill: s.color, stroke: "var(--surface-1)", "stroke-width": 2 }, f.svg);
    if (pts.length) lastY[s.key] = ys(pts[pts.length - 1][s.key]);
  }
  let yr = lastY.ref_drift_bits, yp = lastY.plain_drift_bits;
  if (yr != null && yp != null && Math.abs(yr - yp) < 14) { const mid = (yr + yp) / 2; yr = mid - 7; yp = mid + 7; }
  if (yr != null) el("text", { x: f.m.left + f.iw + 6, y: yr + 4, class: "label" }, f.svg).textContent = "Reference";
  if (yp != null) el("text", { x: f.m.left + f.iw + 6, y: yp + 4, class: "label" }, f.svg).textContent = "Calibration";
  const sevText = (k) => `move ${fmt(k * u.res_shift, 1)} Hz, width ±${fmt(k * u.res_width_drift * 100, 0)}%, strength ±${fmt(k * u.res_strength_drift * 100, 0)}%`;
  const tip = (l) => `<b>Severity ${fmt(l.severity, 2)}</b><div class="muted small">${sevText(l.severity)}</div>${row("With reference", `${fmt(l.ref_drift_bits, 2)} bits`)}${row("Calibration only", `${fmt(l.plain_drift_bits, 2)} bits`)}${l.best_ref ? row("Readouts (data / reference)", `${l.best_ref.data_hz} / ${l.best_ref.ref_hz} Hz`) : ""}${row("Top setups using a reference", `${Math.round((l.ref_share_top50 ?? 0) * 100)}%`)}${row("Setups tested", fmtInt(l.evaluations))}`;
  L.forEach((l, i) => {
    const x0 = i ? (xs(L[i - 1].severity) + xs(l.severity)) / 2 : f.m.left;
    const x1 = i < L.length - 1 ? (xs(l.severity) + xs(L[i + 1].severity)) / 2 : f.m.left + f.iw;
    const hit = el("rect", { x: x0, y: f.m.top, width: Math.max(1, x1 - x0), height: f.ih, fill: "transparent" }, f.svg);
    hit.addEventListener("mousemove", (ev) => showTip(tip(l), ev.clientX, ev.clientY));
    hit.addEventListener("mouseleave", hideTip);
  });
  const firstFail = L.find((l) => (l.ref_drift_bits ?? 0) < DRIFT_PASS);
  const last = L[L.length - 1];
  const readouts = L.filter((l) => l.best_ref);
  const comps = study.components ?? [];
  const worstComp = comps.length ? comps.reduce((p, q) => ((q.plain_drift_bits ?? 99) < (p.plain_drift_bits ?? 99) ? q : p)) : null;
  $("disp-finding").innerHTML = `Without a reference channel, precision under drift is at most <b>${fmt(Math.max(...L.map((l) => l.plain_drift_bits ?? 0)), 1)} bits</b>, and falls as the resonances drift more. With one, it ${firstFail ? `falls below the pass mark at severity ${fmt(firstFail.severity, 2)} (<b>${fmt(firstFail.ref_drift_bits, 1)} bits</b>)` : `passes at every severity tested, still <b>${fmt(last.ref_drift_bits, 1)} bits</b> at ${fmt(last.severity, 0)} (${sevText(last.severity)})`}. How it copes: ${copeText(study, readouts)}.${worstComp ? ` Taken one at a time, <b>${COMPONENT_NAMES[worstComp.component].toLowerCase()}</b> hurts a setup without a reference most (${fmt(worstComp.plain_drift_bits, 1)} bits): changes in width and strength spread far beyond the peaks, through their tails.` : ""}`;
  $("disp-caption").textContent = `Best precision under drift found by the search (${fmtInt(study.generations)} rounds per setting, worst of ${study.drift_scenarios} drift scenarios each). Chi2 also drifts ±${Math.round(study.drift * 100)}% overall.`;
  const rowsHtml = L.map((l) => `<tr><td>Severity ${fmt(l.severity, 2)}</td><td class="num">${fmt(l.ref_drift_bits, 2)}</td><td class="num">${fmt(l.plain_drift_bits, 2)}</td><td class="num">${l.best_ref ? `${l.best_ref.data_hz} / ${l.best_ref.ref_hz}` : "—"}</td></tr>`)
    .concat(comps.map((l) => `<tr><td>${COMPONENT_NAMES[l.component]} (severity 1)</td><td class="num">${fmt(l.ref_drift_bits, 2)}</td><td class="num">${fmt(l.plain_drift_bits, 2)}</td><td class="num">${l.best_ref ? `${l.best_ref.data_hz} / ${l.best_ref.ref_hz}` : "—"}</td></tr>`)).join("");
  $("disp-table").innerHTML = `<table class="data"><thead><tr><th>Drift</th><th class="num">With reference, bits</th><th class="num">Calibration only, bits</th><th class="num">Data / reference readout, Hz</th></tr></thead><tbody>${rowsHtml}</tbody></table>`;
}

let resizeTimer;
addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => { render(); renderDispersion(); }, 150); });

(async function boot() {
  try {
    state.reference = await (await fetch("data/reference.json")).json();
    $("hero-verdict").hidden = false;
    $("hero-verdict-text").textContent = state.reference.feasibility.verdict;
  } catch (err) {
    $("verdict").textContent = "Could not load the reference run.";
    console.error(err);
  }
  const saved = await idbGet("live").catch(() => undefined);
  if (saved?.rows?.length) {
    Object.assign(state.live, saved);
    state.live.pareto = paretoFront(saved.rows);
  }
  engineUI();
  render();
  try {
    state.dispersion = await (await fetch("data/resonance.json")).json();
  } catch (err) {
    console.error(err);
  }
  renderDispersion();
})();
