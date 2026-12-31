// storagexx Discovery: polls the API and renders the dashboard. No external dependencies.

const POLL_MS = 3000;
const SVG = "http://www.w3.org/2000/svg";
const $ = (id) => document.getElementById(id);
const tooltip = $("tooltip");
let state = { status: null, generations: [], evals: [], pareto: [], feas: null };

// ---------- helpers ----------------------------------------------------------------------

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (v, d = 2) => (v == null || Number.isNaN(v) ? "—" : Number(v).toFixed(d));
const fmtInt = (v) => (v == null ? "—" : Number(v).toLocaleString());
const fmtSci = (v) => (v == null ? "—" : Math.abs(v) >= 0.01 && Math.abs(v) < 1000 ? Number(v).toPrecision(3) : Number(v).toExponential(2));
const cssVar = (name) => getComputedStyle(document.querySelector(".viz-root")).getPropertyValue(name).trim();

async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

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
  // Ticks cover the data outward, so the first and last tick bound the plotted domain.
  const hi = Math.ceil(max / step - 1e-9) * step;
  for (let t = Math.floor(min / step + 1e-9) * step; t <= hi + 1e-9; t += step) ticks.push(+t.toFixed(10));
  return ticks;
}

function showTip(html, x, y) {
  tooltip.innerHTML = html;
  tooltip.hidden = false;
  const r = tooltip.getBoundingClientRect();
  let left = x + 14, top = y + 14;
  if (left + r.width > window.innerWidth - 8) left = x - r.width - 14;
  if (top + r.height > window.innerHeight - 8) top = y - r.height - 14;
  tooltip.style.left = `${left}px`;
  tooltip.style.top = `${top}px`;
}
const hideTip = () => { tooltip.hidden = true; };
const row = (k, v) => `<div class="row"><span>${esc(k)}</span><span>${esc(v)}</span></div>`;

function frame(container, xLabel, yLabel) {
  container.innerHTML = "";
  const W = container.clientWidth || 600, H = container.clientHeight || 280;
  const m = { top: 12, right: 72, bottom: 40, left: 48 };
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img" }, container);
  el("text", { x: m.left + (W - m.left - m.right) / 2, y: H - 4, "text-anchor": "middle", class: "axis-title" }, svg).textContent = xLabel;
  const yt = el("text", { transform: `translate(12 ${m.top + (H - m.top - m.bottom) / 2}) rotate(-90)`, "text-anchor": "middle", class: "axis-title" }, svg);
  yt.textContent = yLabel;
  return { svg, W, H, m, iw: W - m.left - m.right, ih: H - m.top - m.bottom };
}

function axes(f, xs, ys, xTicks, yTicks, xFmt = (v) => v, yFmt = (v) => v) {
  const g = el("g", { class: "grid" }, f.svg);
  const ax = el("g", { class: "axis" }, f.svg);
  for (const t of yTicks) {
    const y = ys(t);
    el("line", { x1: f.m.left, x2: f.m.left + f.iw, y1: y, y2: y }, g);
    el("text", { x: f.m.left - 8, y: y + 4, "text-anchor": "end" }, ax).textContent = yFmt(t);
  }
  for (const t of xTicks) {
    el("text", { x: xs(t), y: f.m.top + f.ih + 16, "text-anchor": "middle" }, ax).textContent = xFmt(t);
  }
  el("line", { x1: f.m.left, x2: f.m.left + f.iw, y1: f.m.top + f.ih, y2: f.m.top + f.ih, class: "baseline" }, f.svg);
}

function empty(container, msg) {
  container.innerHTML = `<div class="empty">${esc(msg)}</div>`;
}

// ---------- learning curve (line) -------------------------------------------------------

function renderLearning() {
  const c = $("learning-chart");
  const gens = state.generations;
  $("lc-legend").innerHTML = `<span><i style="background:var(--series-1)"></i>Best</span><span><i style="background:var(--series-2)"></i>Median</span>`;
  if (gens.length < 2) return empty(c, "Waiting for the first generations…");
  const f = frame(c, "Generation", "Fitness");
  const series = [
    { name: "Best", key: "best_fitness", color: "var(--series-1)" },
    { name: "Median", key: "median_fitness", color: "var(--series-2)" },
  ];
  const xMin = gens[0].generation, xMax = gens[gens.length - 1].generation;
  const vals = gens.flatMap((g) => [g.best_fitness, g.median_fitness]);
  const yT = niceTicks(Math.min(...vals), Math.max(...vals));
  const yMin = yT[0], yMax = yT[yT.length - 1];
  const xs = (x) => f.m.left + ((x - xMin) / Math.max(1, xMax - xMin)) * f.iw;
  const ys = (y) => f.m.top + f.ih - ((y - yMin) / (yMax - yMin)) * f.ih;
  axes(f, xs, ys, niceTicks(xMin, xMax, 6).filter((t) => Number.isInteger(t) && t >= xMin && t <= xMax), yT, (v) => v, (v) => fmt(v, 1));

  for (const s of series) {
    const d = gens.map((g, i) => `${i ? "L" : "M"}${xs(g.generation).toFixed(1)},${ys(g[s.key]).toFixed(1)}`).join("");
    el("path", { d, fill: "none", stroke: s.color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, f.svg);
  }
  // Direct labels at line ends, nudged apart if they would collide.
  const last = gens[gens.length - 1];
  let yb = ys(last.best_fitness), ym = ys(last.median_fitness);
  if (Math.abs(yb - ym) < 14) { const mid = (yb + ym) / 2; yb = mid - 7; ym = mid + 7; }
  el("text", { x: f.m.left + f.iw + 6, y: yb + 4, class: "label" }, f.svg).textContent = `Best ${fmt(last.best_fitness, 2)}`;
  el("text", { x: f.m.left + f.iw + 6, y: ym + 4, class: "label" }, f.svg).textContent = "Median";

  // Crosshair + tooltip.
  const cross = el("line", { class: "crosshair", y1: f.m.top, y2: f.m.top + f.ih, visibility: "hidden" }, f.svg);
  const dots = series.map((s) => el("circle", { r: 4, fill: s.color, stroke: "var(--surface-1)", "stroke-width": 2, visibility: "hidden" }, f.svg));
  const hit = el("rect", { x: f.m.left, y: f.m.top, width: f.iw, height: f.ih, fill: "transparent" }, f.svg);
  hit.addEventListener("mousemove", (ev) => {
    const pt = f.svg.createSVGPoint(); pt.x = ev.clientX; pt.y = ev.clientY;
    const p = pt.matrixTransform(f.svg.getScreenCTM().inverse());
    const gx = xMin + ((p.x - f.m.left) / f.iw) * (xMax - xMin);
    const g = gens.reduce((a, b) => (Math.abs(b.generation - gx) < Math.abs(a.generation - gx) ? b : a));
    const x = xs(g.generation);
    cross.setAttribute("x1", x); cross.setAttribute("x2", x); cross.setAttribute("visibility", "visible");
    series.forEach((s, i) => { dots[i].setAttribute("cx", x); dots[i].setAttribute("cy", ys(g[s.key])); dots[i].setAttribute("visibility", "visible"); });
    showTip(`<b>Generation ${g.generation}</b>${row("Best fitness", fmt(g.best_fitness, 3))}${row("Median fitness", fmt(g.median_fitness, 3))}${row("Best bits", fmt(g.best_bits, 2))}${row("Evaluated so far", fmtInt(g.evaluations_total))}`, ev.clientX, ev.clientY);
  });
  hit.addEventListener("mouseleave", () => { cross.setAttribute("visibility", "hidden"); dots.forEach((d) => d.setAttribute("visibility", "hidden")); hideTip(); });

  // Table view (most recent first, capped).
  const rows = gens.slice(-200).reverse().map((g) => `<tr><td class="num">${g.generation}</td><td class="num">${fmt(g.best_fitness, 3)}</td><td class="num">${fmt(g.median_fitness, 3)}</td><td class="num">${fmt(g.best_bits, 2)}</td><td class="num">${fmtInt(g.evaluations_total)}</td></tr>`).join("");
  $("learning-table").innerHTML = `<table class="data"><thead><tr><th class="num">Gen</th><th class="num">Best</th><th class="num">Median</th><th class="num">Best bits</th><th class="num">Evaluated</th></tr></thead><tbody>${rows}</tbody></table>`;
}

// ---------- precision vs energy (scatter) -----------------------------------------------

function configTip(e, title) {
  return `<b>${esc(title)}</b>${row("Carriers", `${e.f1} + ${e.f2} Hz`)}${row("Drive", fmt(e.drive, 3))}${row("Window", `${e.duration} s`)}${row("ADC", `${e.adc_bits} bits`)}${row("Reference", e.use_reference ? `${e.fr1} + ${e.fr2} Hz` : "none")}${row("Effective bits", fmt(e.effective_bits, 2))}${row("Bits under drift", fmt(e.drift_bits, 2))}${row("Energy", fmtSci(e.energy))}${row("Fitness", fmt(e.fitness, 3))}`;
}

function renderScatter() {
  const c = $("scatter-chart");
  $("sc-legend").innerHTML = `<span><i class="dot" style="background:var(--series-1)"></i>Simulated configuration</span><span><i class="dot" style="background:var(--series-2)"></i>Pareto-optimal</span>`;
  const pts = state.evals.filter((e) => e.energy > 0);
  if (!pts.length) return empty(c, "Waiting for evaluations…");
  const f = frame(c, "Energy per result (log scale, arbitrary units)", "Effective bits");
  const lx = pts.map((e) => Math.log10(e.energy));
  const x0 = Math.floor(Math.min(...lx)), x1 = Math.ceil(Math.max(...lx));
  const yT = niceTicks(Math.min(0, ...pts.map((e) => e.effective_bits)), Math.max(...pts.map((e) => e.effective_bits)));
  const yMin = yT[0], yMax = yT[yT.length - 1];
  const xs = (v) => f.m.left + ((Math.log10(v) - x0) / Math.max(1, x1 - x0)) * f.iw;
  const ys = (y) => f.m.top + f.ih - ((y - yMin) / (yMax - yMin)) * f.ih;
  const xTicks = []; for (let k = x0; k <= x1; k++) xTicks.push(Math.pow(10, k));
  axes(f, xs, ys, xTicks, yT, (v) => (v >= 1 ? fmtInt(v) : `1e${Math.round(Math.log10(v))}`), (v) => fmt(v, 0));

  const paretoIds = new Set(state.pareto.map((e) => e.id));
  const g1 = el("g", {}, f.svg);
  for (const e of pts) if (!paretoIds.has(e.id)) el("circle", { cx: xs(e.energy), cy: ys(e.effective_bits), r: 4, fill: "var(--series-1)", "fill-opacity": 0.55 }, g1);
  const front = state.pareto.filter((e) => e.energy > 0).sort((a, b) => a.energy - b.energy);
  for (const e of front) el("circle", { cx: xs(e.energy), cy: ys(e.effective_bits), r: 5, fill: "var(--series-2)", stroke: "var(--surface-1)", "stroke-width": 2 }, f.svg);
  const best = front.reduce((a, b) => (b.effective_bits > (a?.effective_bits ?? -Infinity) ? b : a), null);
  if (best) el("text", { x: xs(best.energy) + 9, y: ys(best.effective_bits) - 8, class: "label" }, f.svg).textContent = `${fmt(best.effective_bits, 1)} bits`;

  const all = [...front.map((e) => ({ e, p: true })), ...pts.filter((e) => !paretoIds.has(e.id)).map((e) => ({ e, p: false }))];
  const ring = el("circle", { r: 8, fill: "none", stroke: "var(--text-primary)", "stroke-width": 1.5, visibility: "hidden" }, f.svg);
  const hit = el("rect", { x: f.m.left, y: f.m.top, width: f.iw, height: f.ih, fill: "transparent" }, f.svg);
  hit.addEventListener("mousemove", (ev) => {
    const pt = f.svg.createSVGPoint(); pt.x = ev.clientX; pt.y = ev.clientY;
    const p = pt.matrixTransform(f.svg.getScreenCTM().inverse());
    let bestD = 14, hitE = null;
    for (const a of all) {
      const d = Math.hypot(xs(a.e.energy) - p.x, ys(a.e.effective_bits) - p.y);
      if (d < bestD) { bestD = d; hitE = a; }
    }
    if (!hitE) { ring.setAttribute("visibility", "hidden"); return hideTip(); }
    ring.setAttribute("cx", xs(hitE.e.energy)); ring.setAttribute("cy", ys(hitE.e.effective_bits)); ring.setAttribute("visibility", "visible");
    showTip(configTip(hitE.e, hitE.p ? "Pareto-optimal configuration" : "Configuration"), ev.clientX, ev.clientY);
  });
  hit.addEventListener("mouseleave", () => { ring.setAttribute("visibility", "hidden"); hideTip(); });

  const rows = front.map((e) => `<tr><td>${e.f1} + ${e.f2}</td><td class="num">${fmt(e.drive, 3)}</td><td class="num">${e.duration}</td><td class="num">${e.adc_bits}</td><td class="num">${fmt(e.effective_bits, 2)}</td><td class="num">${fmtSci(e.energy)}</td></tr>`).join("");
  $("pareto-table").innerHTML = `<table class="data"><thead><tr><th>Carriers (Hz)</th><th class="num">Drive</th><th class="num">Window (s)</th><th class="num">ADC</th><th class="num">Bits</th><th class="num">Energy</th></tr></thead><tbody>${rows}</tbody></table>`;
}

// ---------- criteria, best, top table ---------------------------------------------------

const ICONS = {
  pass: '<svg width="14" height="14" viewBox="0 0 16 16"><circle cx="8" cy="8" r="7" fill="currentColor"/><path d="M4.5 8.2l2.3 2.3 4.7-4.8" stroke="#fff" stroke-width="1.8" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  partial: '<svg width="14" height="14" viewBox="0 0 16 16"><path d="M8 1.2l7 12.6H1z" fill="currentColor"/><path d="M8 6v3.6" stroke="#191919" stroke-width="1.6" stroke-linecap="round"/><circle cx="8" cy="11.6" r=".9" fill="#191919"/></svg>',
  fail: '<svg width="14" height="14" viewBox="0 0 16 16"><circle cx="8" cy="8" r="7" fill="currentColor"/><path d="M5.3 5.3l5.4 5.4M10.7 5.3l-5.4 5.4" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/></svg>',
  pending: '<svg width="14" height="14" viewBox="0 0 16 16"><circle cx="8" cy="8" r="6.2" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M8 4.6V8l2.2 1.4" stroke="currentColor" stroke-width="1.6" fill="none" stroke-linecap="round"/></svg>',
};
const LABELS = { pass: "Pass", partial: "Partial", fail: "Fail", pending: "Pending" };

function renderFeasibility() {
  const fz = state.feas;
  if (!fz) return;
  $("verdict").textContent = fz.verdict;
  $("caveat").textContent = fz.caveat ?? "";
  $("criteria").innerHTML = (fz.criteria ?? []).map((c) => `<tr><td>${esc(c.name)}</td><td><span class="status ${esc(c.status)}">${ICONS[c.status] ?? ""}${LABELS[c.status] ?? esc(c.status)}</span></td><td>${esc(c.value)}</td><td>${esc(c.threshold)}</td><td>${esc(c.finding)}</td></tr>`).join("");
}

function renderStatus() {
  const s = state.status;
  if (!s) return;
  const pill = $("run-pill");
  pill.className = `pill ${s.error ? "err" : s.running ? "on" : ""}`;
  $("run-state").textContent = s.error ? `Error: ${s.error}` : s.running ? "Training" : "Paused";
  $("toggle").textContent = s.running ? "Pause training" : "Resume training";
  $("t-gen").textContent = fmtInt(s.generation);
  $("t-evals").textContent = fmtInt(s.evaluations);
  const best = state.evals.length ? state.evals : [];
  $("t-bits").textContent = best.length ? fmt(Math.max(...best.map((e) => e.effective_bits)), 1) : "—";
  $("t-drift").textContent = best.length ? fmt(Math.max(...best.map((e) => e.drift_bits)), 1) : "—";
  const run = s.run;
  if (run) {
    const env = run.environment;
    $("run-meta").textContent = `Run ${run.id} · started ${run.started.replace("T", " ")} · χ=(${env.chi1}, ${env.chi2}, ${env.chi3}) · σ=${env.noise_std} · drift ±${Math.round(env.drift * 100)}%${run.note ? " · " + run.note : ""}`;
    $("export-csv").href = `/api/export.csv?run_id=${run.id}`;
    $("export-json").href = `/api/export.json?run_id=${run.id}`;
  }
  const b = s.best;
  $("best").innerHTML = b ? [
    ["Carrier frequencies", `${b.f1} Hz + ${b.f2} Hz (readout at ${b.f1 + b.f2} Hz)`],
    ["Drive amplitude", fmt(b.drive, 3)],
    ["Reference channel", b.use_reference ? `${b.fr1} + ${b.fr2} Hz (strength ${fmt(b.ref_drive, 3)})` : "none"],
    ["Readout window", `${b.duration} s (${fmtInt(b.decoder_macs)} MACs)`],
    ["ADC resolution", `${b.adc_bits} bits`],
    ["Effective precision", `${fmt(b.effective_bits, 2)} bits (RMSE ${fmtSci(b.rmse)})`],
    ["Under ±drift", `${fmt(b.drift_bits, 2)} bits`],
    ["Energy per result", fmtSci(b.energy)],
    ["Mixing collisions", b.collisions ? `${b.collisions} (contaminated)` : "none"],
    ["Null control", b.null_control_ok ? `passed (ratio ${fmt(b.null_ratio, 3)})` : "FAILED"],
    ["Fitness", fmt(b.fitness, 3)],
  ].map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("") : "<dd>No evaluations yet.</dd>";
}

async function renderTop() {
  const top = await api("/api/evaluations?limit=15");
  const head = `<thead><tr><th class="num">#</th><th>Carriers (Hz)</th><th class="num">Drive</th><th class="num">Window (s)</th><th class="num">ADC</th><th>Reference</th><th class="num">Bits</th><th class="num">Drift bits</th><th class="num">Energy</th><th class="num">Fitness</th><th class="num">Gen</th></tr></thead>`;
  const rows = top.map((e, i) => `<tr><td class="num">${i + 1}</td><td>${e.f1} + ${e.f2}</td><td class="num">${fmt(e.drive, 3)}</td><td class="num">${e.duration}</td><td class="num">${e.adc_bits}</td><td>${e.use_reference ? `${e.fr1} + ${e.fr2}` : "—"}</td><td class="num">${fmt(e.effective_bits, 2)}</td><td class="num">${fmt(e.drift_bits, 2)}</td><td class="num">${fmtSci(e.energy)}</td><td class="num">${fmt(e.fitness, 3)}</td><td class="num">${e.generation}</td></tr>`).join("");
  $("top-table").innerHTML = head + `<tbody>${rows}</tbody>`;
}

// ---------- loop & controls -------------------------------------------------------------

async function refresh() {
  try {
    const [status, generations, evals, pareto, feas] = await Promise.all([
      api("/api/status"),
      api("/api/generations"),
      api("/api/evaluations?order=recent&limit=1500"),
      api("/api/pareto"),
      api("/api/feasibility"),
    ]);
    state = { status, generations, evals, pareto, feas };
    renderStatus();
    renderFeasibility();
    renderLearning();
    renderScatter();
    await renderTop();
  } catch (err) {
    $("run-pill").className = "pill err";
    $("run-state").textContent = "Server unreachable";
    console.error(err);
  }
}

$("toggle").addEventListener("click", async () => {
  const running = state.status?.running;
  await api(running ? "/api/trainer/stop" : "/api/trainer/start", { method: "POST" });
  refresh();
});

const MEDIA = { flat: [], one: [[200, 20, 4]], three: [[120, 15, 3], [200, 20, 4], [290, 25, 2]] };
const mediumEnv = (fd, n) => ({ resonances: MEDIA[fd.get("medium")] ?? [], res_shift: n("res_shift"), res_width_drift: n("res_width_pct") / 100, res_strength_drift: n("res_strength_pct") / 100 });
$("new-run").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const fd = new FormData(ev.target);
  const num = (k) => Number(fd.get(k));
  const body = {
    environment: { chi1: num("chi1"), chi2: num("chi2"), chi3: num("chi3"), noise_std: num("noise_std"), drift: num("drift"), ...mediumEnv(fd, num) },
    weights: { latency: num("w_latency"), energy: num("w_energy"), drift: num("w_drift") },
    note: String(fd.get("note") || ""),
  };
  const msg = $("form-msg");
  try {
    const r = await api("/api/runs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    msg.textContent = `Run ${r.run_id} started.`;
    refresh();
  } catch (err) {
    msg.textContent = `Could not start run: ${err.message}`;
  }
});

let resizeTimer;
window.addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => { renderLearning(); renderScatter(); }, 150); });

refresh();
setInterval(refresh, POLL_MS);
