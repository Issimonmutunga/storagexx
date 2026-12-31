// onexx study page: the reference run's results and the resonance study (static data).

const SVG = "http://www.w3.org/2000/svg";
const $ = (id) => document.getElementById(id);
const tooltip = $("tooltip");

const state = { reference: null };

// ---------- formatting ------------------------------------------------------------------

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (v, d = 1) => (v == null || Number.isNaN(+v) ? "—" : Number(v).toFixed(d));
const fmtInt = (v) => (v == null ? "—" : Number(v).toLocaleString());
const fmtSci = (v) => (v == null ? "—" : Math.abs(v) >= 0.01 && Math.abs(v) < 1000 ? Number(v).toPrecision(3) : Number(v).toExponential(1));
const row = (k, v) => `<div class="row"><span>${esc(k)}</span><span>${esc(v)}</span></div>`;

// ---------- data helpers ----------------------------------------------------------------

function dataset() {
  const r = state.reference;
  if (!r) return null;
  return {
    kind: "reference", env: r.run.environment, generations: r.generations, scatter: r.sample,
    pareto: r.pareto, top: r.top.slice(0, 15), feas: r.feasibility, evaluations: r.summary.evaluations,
    meta: `${fmtInt(r.summary.evaluations)} setups over ${fmtInt(r.summary.generations)} rounds · exported ${r.exported.slice(0, 10)}`,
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
  $("lc-legend").innerHTML = `<span><i style="background:var(--series-1)"></i>Best setup</span><span><i style="background:var(--series-2)"></i>Typical</span>`;
  const gens = d.generations;
  if (gens.length < 2) { $("learning-table").innerHTML = ""; return empty(c, "No data."); }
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
  if (!pts.length) { $("pareto-table").innerHTML = ""; return empty(c, "No data."); }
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
  precision: ["Sharp enough", "Answers you can trust."],
  drift: ["Shrugs off drift", "No recalibration needed."],
  attribution: ["The material does the maths", "Switch it off, the answer dies."],
  readout: ["Cheaper than digital", "Reading it must cost less."],
  encoding: ["No crosstalk", "Stray waves stay clear."],
  convergence: ["Search has settled", "No more gains to find."],
  evidence: ["Enough evidence", "Hundreds of setups tested."],
};

// "all pass" -> "needs all"; ">= 8 bits" -> "needs ≥ 8 bits"; drop parenthetical asides.
const passText = (t) => `needs ${String(t).replace(/\s*\(.*?\)/g, "").replace(/>=/g, "≥").replace(/<=/g, "≤").replace(/^all (pass|collision-free)$/, "all")}`;

// One catchy line from the scorecard; the full verdict lives in the paper.
function verdictLine(feas) {
  if (!feas?.criteria?.length) return "Loading…";
  const st = Object.fromEntries(feas.criteria.map((c) => [c.key, c.status]));
  const works = st.precision === "pass" && st.attribution === "pass";
  if (!works) return "Not there yet.";
  const drift = st.drift === "pass" ? " It shrugs off drift." : " Drift still bites.";
  const cost = st.readout === "pass" ? " And it's cheap to read." : " Cheap to read only with analog parts.";
  return "It multiplies." + drift + cost;
}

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
  $("verdict").textContent = verdictLine(feas);
  $("source-meta").textContent = d.meta;

  const best = d.top[0];
  if (best) {
    const levels = Math.round(Math.pow(2, best.held_out?.effective_bits ?? best.effective_bits));
    $("best-sentence").innerHTML = `<b>${best.f1} + ${best.f2} Hz</b> in. <b>${best.f1 + best.f2} Hz</b> out. Good to 1 part in <b>${fmtInt(levels)}</b>.${best.use_reference ? ` Reference at ${best.fr1} + ${best.fr2} Hz.` : ""}`;
  } else {
    $("best-sentence").textContent = "—";
  }

  const crits = feas?.criteria ?? [];
  const passed = crits.filter((c) => c.status === "pass").length;
  $("criteria").innerHTML = crits.length
    ? `<div class="check-head"><span class="check-count"><b>${passed}</b> of ${crits.length} pass</span></div><ul class="checklist">${crits.map((c) => {
      const [title, plain] = PLAIN[c.key] ?? [c.name, c.finding];
      return `<li class="${esc(c.status)}" title="${esc(c.finding)}"><span class="status ${esc(c.status)}" aria-label="${esc(STATUS_LABEL[c.status] ?? c.status)}">${ICONS[c.status]?.(18) ?? ""}</span><span class="check-text"><span class="check-title">${esc(title)}</span><span class="check-plain">${esc(plain)}</span></span><span class="check-value"><b>${esc(c.value)}</b><span>${esc(passText(c.threshold))}</span></span></li>`;
    }).join("")}</ul>`
    : `<p class="muted">The scorecard appears once there is data.</p>`;

  const head = `<thead><tr><th class="num">#</th><th>Waves (Hz)</th><th class="num">Strength</th><th class="num">Listen (s)</th><th class="num">Detector bits</th><th>Reference</th><th class="num">Precision</th><th class="num">If drifting</th><th class="num" title="Re-scored on unseen noise">Held out</th><th class="num">Energy</th><th class="num">Score</th></tr></thead>`;
  $("top-table").innerHTML = head + `<tbody>${d.top.map((e, i) => `<tr><td class="num">${i + 1}</td><td>${e.f1} + ${e.f2}</td><td class="num">${fmt(e.drive, 2)}</td><td class="num">${e.duration}</td><td class="num">${e.adc_bits}</td><td>${e.use_reference ? `${e.fr1} + ${e.fr2}` : "—"}</td><td class="num">${fmt(e.effective_bits, 2)}</td><td class="num">${fmt(e.drift_bits, 2)}</td><td class="num">${e.held_out ? fmt(e.held_out.drift_bits, 2) : "—"}</td><td class="num">${fmtSci(e.energy)}</td><td class="num">${fmt(e.fitness, 3)}</td></tr>`).join("")}</tbody>`;
}

function render() {
  const d = dataset();
  if (!d) return;
  renderSummary(d);
  renderLearning(d);
  renderScatter(d);
}


const COLUMNS = ["id", "generation", "f1", "f2", "duration", "drive", "adc_bits", "use_reference", "fr1", "fr2", "ref_drive", "effective_bits", "drift_bits", "rmse", "latency", "energy", "decoder_macs", "collisions", "null_ratio", "null_control_ok", "fitness"];
function download(name, text, type) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
$("dl-csv").addEventListener("click", () => {
  const rows = state.reference.sample;
  const csv = [COLUMNS.join(","), ...rows.map((r) => COLUMNS.map((k) => r[k] ?? "").join(","))].join("\n");
  download("onexx-reference-sample.csv", csv, "text/csv");
});
$("dl-json").addEventListener("click", () => {
  download("onexx-reference.json", JSON.stringify(state.reference), "application/json");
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
  el("text", { x: f.m.left + f.iw, y: f.m.top + 10, "text-anchor": "end", class: "label" }, f.svg).textContent = k ? "Solid: calibrated · dashed: drifted" : "Calibrated";
  if (lastRef) {
    const marks = [{ x: lastRef.best_ref.data_hz, name: "data" }, { x: lastRef.best_ref.ref_hz, name: "reference" }].sort((p, q) => p.x - q.x);
    marks.forEach((m, i) => {
      el("line", { x1: xs(m.x), x2: xs(m.x), y1: f.m.top, y2: f.m.top + f.ih, stroke: "var(--series-1)", "stroke-width": 2, "stroke-dasharray": m.name === "reference" ? "2 3" : null }, f.svg);
      el("text", { x: xs(m.x) + (i ? 6 : -6), y: f.m.top + 26 + i * 14, "text-anchor": i ? "start" : "end", class: "label" }, f.svg).textContent = `${m.name} ${m.x} Hz`;
    });
    $("res-shape-caption").textContent = `Grey: the material's peaks. Blue: where the best setup listens.`;
  }
}

// ---------- study 002: readout cost ------------------------------------------------------------

function renderReadout(r) {
  const g = String(r.pass_marks.analog_error);
  const pct = (x) => `${(Number(x) * 100).toLocaleString(undefined, { maximumFractionDigits: 2 })}%`;
  const okBits = (b) => (b >= r.pass_marks.bits ? `<b>${fmt(b, 1)}</b>` : `<span class="muted">${fmt(b, 1)}</span>`);
  const last = r.rows[r.rows.length - 1];
  $("readout-verdict").innerHTML = `Digital: <b>${fmtInt(Math.round(last.digital.cost))}</b> sums per product, never under ${Math.round(r.verdict.digital_floor_macs)} even in theory. The pass mark is ${r.pass_marks.macs_per_product}. Analog: <b>2</b>, and ${okBits(last.analog[g].bits)} bits with ${last.k} products, if its parts are accurate to ${pct(g)}.`;
  const head = `<thead><tr><th class="num">Products at once</th><th class="num">Digital bits</th><th class="num">Digital sums / product</th>${Object.keys(last.analog).map((e) => `<th class="num">Analog bits (${pct(e)} error)</th>`).join("")}</tr></thead>`;
  $("readout-table").innerHTML = head + `<tbody>${r.rows.map((row) => `<tr><td class="num">${row.k}</td><td class="num">${okBits(row.digital.bits)}</td><td class="num">${fmtInt(Math.round(row.digital.cost))}</td>${Object.values(row.analog).map((a) => `<td class="num">${okBits(a.bits)}</td>`).join("")}</tr>`).join("")}</tbody>`;
  const x = r.exploratory;
  const at = (list, v) => list.find((e) => e.value === v);
  $("readout-real").innerHTML = `Real-world limits: carriers must share the readout's clock (1 part in 10<sup>5</sup> off costs ${fmt(x.freq_error[0].bits - at(x.freq_error, 1e-5).bits, 1)} bits), and each 10× weaker nonlinearity costs ${fmt(x.nonlinearity[0].bits - x.nonlinearity[1].bits, 1)} bits.`;
}

const COMPONENT_NAMES = { position: "Resonances move only", width: "Widths change only", strength: "Strengths change only" };

function renderDispersion() {
  const study = state.dispersion, c = $("disp-chart");
  if (!study?.levels?.length) { $("dispersion").hidden = true; return; }
  renderResonanceShape(study);
  const L = study.levels, u = study.unit;
  $("disp-legend").innerHTML = `<span><i class="dot" style="background:var(--series-1)"></i>With reference</span><span><i class="dot" style="background:var(--series-2)"></i>Calibration only</span><span><i style="background:var(--axis)"></i>Pass mark (${DRIFT_PASS} bits)</span>`;
  const f = frame(c, "Drift severity", "Precision under drift, bits");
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
  const comps = study.components ?? [];
  $("disp-finding").innerHTML = `No reference: <b>${fmt(Math.max(...L.map((l) => l.plain_drift_bits ?? 0)), 1)} bits</b> at best. With one: ${firstFail ? `fails at severity ${fmt(firstFail.severity, 2)}` : `<b>${fmt(Math.min(...L.map((l) => l.ref_drift_bits ?? 99)), 1)} bits</b> or more, at every severity`}. The search steers clear of the peaks.`;
  const rowsHtml = L.map((l) => `<tr><td>Severity ${fmt(l.severity, 2)}</td><td class="num">${fmt(l.ref_drift_bits, 2)}</td><td class="num">${fmt(l.plain_drift_bits, 2)}</td><td class="num">${l.best_ref ? `${l.best_ref.data_hz} / ${l.best_ref.ref_hz}` : "—"}</td></tr>`)
    .concat(comps.map((l) => `<tr><td>${COMPONENT_NAMES[l.component]} (severity 1)</td><td class="num">${fmt(l.ref_drift_bits, 2)}</td><td class="num">${fmt(l.plain_drift_bits, 2)}</td><td class="num">${l.best_ref ? `${l.best_ref.data_hz} / ${l.best_ref.ref_hz}` : "—"}</td></tr>`)).join("");
  $("disp-table").innerHTML = `<table class="data"><thead><tr><th>Drift</th><th class="num">With reference, bits</th><th class="num">Calibration only, bits</th><th class="num">Data / reference readout, Hz</th></tr></thead><tbody>${rowsHtml}</tbody></table>`;
}

let resizeTimer;
addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => { render(); renderDispersion(); }, 150); });

(async function boot() {
  try {
    state.reference = await (await fetch("data/reference.json")).json();
  } catch (err) {
    $("verdict").textContent = "Could not load the reference run.";
    console.error(err);
  }
  render();
  try {
    state.dispersion = await (await fetch("data/resonance.json")).json();
    // Show held-out figures (unseen noise and drift scenarios) where the study has them.
    for (const l of [...(state.dispersion.levels || []), ...(state.dispersion.components || [])]) {
      if (l.ref_held_out != null) l.ref_drift_bits = l.ref_held_out;
      if (l.plain_held_out != null) l.plain_drift_bits = l.plain_held_out;
    }
  } catch (err) {
    console.error(err);
  }
  renderDispersion();
  try {
    renderReadout(await (await fetch("data/readout.json")).json());
  } catch (err) {
    console.error(err);
  }
})();
