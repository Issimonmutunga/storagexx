// onexx: one screen. Press the button, an AI (or this device) reads the shared run and writes a plan,
// this device runs it, and the calibration moves a little closer.
import { PROVIDERS, aiPlan, detectProvider, devicePlan, describeSetup, focusText, parseRunFile, pickModel, runFile } from "./planner.js";

const $ = (id) => document.getElementById(id);
// The key keeps its old storage name so keys saved before other providers existed still work.
const KEY = { state: "storagexx.run.v1", groq: "storagexx.groqKey", model: "storagexx.groqModel", asked: "storagexx.askedKey", provider: "storagexx.provider" };
const providerOf = (key) => store.get(KEY.provider) || detectProvider(key) || "groq";
const CEILING = 16; // bits: the best detector in the search space
const TIME_BUDGET_S = 180;
const FIELDS = ["f1", "f2", "duration", "drive", "adc_bits", "use_reference", "fr1", "fr2", "ref_drive",
  "effective_bits", "drift_bits", "rmse", "latency", "energy", "decoder_macs", "collisions", "null_ratio", "null_control_ok", "fitness"];

const store = {
  get: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem(k, v); return true; } catch { return false; } },
  del: (k) => { try { localStorage.removeItem(k); } catch { /* ignore */ } },
};

let state = null; // the run, persisted in localStorage
let live = null; // best setup while a session runs
let worker = null, engineReady = false, session = null;
let sharedUrl = ""; // the shared-run server, from config.json; empty = this device only

// ---------- state ------------------------------------------------------------------------------

const slim = (r) => Object.fromEntries(FIELDS.map((k) => [k, r[k]]));

// Report held-out scores (unseen noise) where the reference has them: the search's own scores
// favour lucky winners. The shared run scores the same way.
const heldOut = (r) => (r.held_out ? { ...r, effective_bits: r.held_out.effective_bits, drift_bits: r.held_out.drift_bits, fitness: r.held_out.fitness } : r);

function stateFromReference(ref) {
  const rows = ref.top.map(heldOut).map(slim).sort((a, b) => b.fitness - a.fitness);
  const last = ref.generations[ref.generations.length - 1];
  return {
    version: 1,
    origin: `reference run ${ref.run.id} (${ref.summary.evaluations.toLocaleString()} setups, ${ref.summary.generations} rounds)`,
    env: ref.run.environment, weights: ref.run.weights,
    generation: last.generation,
    base: { setups: ref.summary.evaluations, fitness: rows[0].fitness },
    rows: rows.slice(0, 32), best: rows[0],
    history: [{ at: ref.run.started, fitness: rows[0].fitness, drift_bits: rows[0].drift_bits, by: "reference" }],
    totals: { sessions: 0, setups: 0, seconds: 0 },
    plans: [],
  };
}

function save() {
  if (!store.set(KEY.state, JSON.stringify(state))) {
    state.rows = state.rows.slice(0, 16); // tight storage (private mode): keep the essentials
    store.set(KEY.state, JSON.stringify(state));
  }
}

async function loadState() {
  const saved = store.get(KEY.state);
  let s = null;
  if (saved) { try { s = JSON.parse(saved); if (s.version !== 1) s = null; } catch { s = null; } }
  if (!s) s = stateFromReference(await (await fetch("data/reference.json")).json());
  // This device's own effort, kept apart from the run's totals (everyone's, once shared).
  if (!s.device) s.device = s.shared ? { sessions: 0, setups: 0, seconds: 0 } : { ...s.totals };
  s.pending = s.pending || [];
  return s;
}

// ---------- the shared run: everyone continues one calibration ---------------------------------
// The server re-scores every setup it receives, so its run is the source of truth. A device keeps
// its own effort and any setups it could not share yet, and adopts the shared run otherwise.

async function sharedFetch(path, opts = {}, timeoutMs = 90000) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeoutMs); // free hosts can take a minute to wake
  try {
    const r = await fetch(`${sharedUrl}${path}`, { ...opts, signal: ctl.signal });
    if (!r.ok) throw Object.assign(new Error(`shared run: HTTP ${r.status}`), { status: r.status });
    return await r.json();
  } finally { clearTimeout(timer); }
}

function adopt(shared) {
  if (!shared || shared.version !== 1) return;
  state = { ...shared, device: state.device, pending: state.pending };
  save();
  if (!session) renderReadout();
}

async function pullShared() {
  if (!sharedUrl) return;
  try { adopt(await sharedFetch("/run")); } catch (err) { console.warn("Shared run unavailable:", err); }
}

// Send a session's best setups (and any left over from before), then wait while the server
// checks them on held-out noise. Returns { ok, gained } (gained is null if still checking).
async function pushShared(rows, setups, seconds, plan) {
  if (!sharedUrl) return { ok: false };
  const send = [...state.pending, ...rows].sort((a, b) => b.fitness - a.fitness).slice(0, 24);
  let job;
  try {
    job = await sharedFetch("/run/session", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ rows: send, setups, seconds, plan }),
    });
  } catch (err) {
    console.warn("Could not share this session yet:", err);
    state.pending = send.slice(0, 24);
    save();
    return { ok: false };
  }
  state.pending = [];
  save();
  const until = Date.now() + 6 * 60 * 1000;
  while (Date.now() < until) {
    await new Promise((r) => setTimeout(r, 4000));
    try {
      const st = await sharedFetch(`/run/session/${job.id}`, {}, 30000);
      if (st.status === "done") { adopt(st.state); return { ok: true, gained: st.gained }; }
      if (st.status === "failed") return { ok: true, gained: null };
    } catch (err) {
      if (err.status === 404) return { ok: true, gained: null }; // server restarted
    }
  }
  return { ok: true, gained: null };
}

// Without a shared run, this device checks its own best setups on the same held-out panel.
let validating = null;
function validateHere(rows) {
  return new Promise((resolve) => {
    validating = resolve;
    worker.postMessage({ type: "validate", env: state.env, weights: state.weights, rows });
  });
}

// ---------- readout ----------------------------------------------------------------------------

const fmt = (v, d = 1) => Number(v).toFixed(d);

function renderReadout() {
  const b = live || state.best;
  $("bits").textContent = fmt(b.drift_bits, 1);
  $("values").innerHTML = [
    `${b.f1} Hz`, `${b.f2} Hz`, `${b.duration} s`, `${b.adc_bits}-bit`,
    b.use_reference ? `ref ${b.fr1} + ${b.fr2} Hz` : "no reference",
  ].map((v) => `<span>${v}</span>`).join("");
  $("values").title = describeSetup(b);
  const t = state.device;
  $("device").textContent = t.sessions
    ? `${t.sessions} session${t.sessions > 1 ? "s" : ""} · ${t.setups.toLocaleString()} setups · ${Math.max(1, Math.round(t.seconds / 60))} min`
    : "Not lent yet";
  const all = state.totals;
  $("everyone-item").hidden = !state.shared;
  $("everyone").textContent = `${all.sessions.toLocaleString()} session${all.sessions === 1 ? "" : "s"} · ${all.setups.toLocaleString()} setups`;
  knot.setTarget(b);
}

function status(text) { $("status").textContent = text || ""; }

// ---------- the figure: a ball resting where a shelf meets a ramp ---------------------------
// The shelf is the precision reached so far (out of 16 bits); the ramp is what is left. When a
// device finds a better setup, the hinge moves right and the ball rolls with it.

const knot = (() => {
  const canvas = $("scene");
  const ctx = canvas.getContext("2d");
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let target = 0.6, shown = 0.6, roll = 0, t = 0, busy = 0, first = true;

  function setTarget(s) {
    target = Math.max(0.03, Math.min(1, s.drift_bits / CEILING));
    if (first) { shown = target * 0.82; first = false; } // the opening settle
    if (still) { shown = target; draw(); }
  }

  function size() {
    const dpr = Math.min(2, devicePixelRatio || 1);
    const r = canvas.getBoundingClientRect();
    canvas.width = Math.round(r.width * dpr); canvas.height = Math.round(r.height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    draw();
  }

  // A thick, soft-edged bar with a lit top and a cast shadow: the reference's matte plank.
  function bar(x0, y0, x1, y1, th) {
    ctx.save();
    ctx.lineCap = "round";
    ctx.shadowColor = "rgba(0, 45, 110, 0.38)";
    ctx.shadowBlur = th * 3.2; ctx.shadowOffsetX = th * 1.1; ctx.shadowOffsetY = th * 2.2;
    ctx.strokeStyle = "#1394df"; ctx.lineWidth = th;
    ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
    ctx.restore();
    ctx.save();
    ctx.lineCap = "round";
    const g = ctx.createLinearGradient(x0, y0 - th, x0, y0 + th);
    g.addColorStop(0, "#5fe3fb"); g.addColorStop(1, "#21b3ee");
    ctx.strokeStyle = g; ctx.lineWidth = th * 0.42;
    const nx = 0, ny = -th * 0.22;
    ctx.beginPath(); ctx.moveTo(x0 + nx, y0 + ny); ctx.lineTo(x1 + nx, y1 + ny); ctx.stroke();
    ctx.restore();
  }

  function draw() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    ctx.clearRect(0, 0, w, h);
    const th = Math.max(8, Math.min(w, h) * 0.028);
    const R = Math.max(16, Math.min(w, h) * 0.07);
    const x0 = w * 0.06, y = h * 0.6;
    const span = w * 0.78;
    const hx = x0 + shown * span * 0.72; // hinge
    const ang = (36 + 6 * busy) * Math.PI / 180;
    const rampLen = (1 - shown) * span * 0.62 + th * 2;
    const ex = hx + Math.cos(ang) * rampLen, ey = y + Math.sin(ang) * rampLen;

    // Ticks along the shelf line: 0 and 16 bits, very quiet.
    ctx.fillStyle = "rgba(18,18,20,0.38)";
    ctx.font = `500 ${Math.max(10, th * 1.05)}px ui-sans-serif, system-ui, sans-serif`;
    ctx.fillText("0", x0 - 2, y + th * 3.6);
    ctx.textAlign = "right";
    ctx.fillText("16 bits", x0 + span, y + th * 3.6);
    ctx.textAlign = "left";
    ctx.strokeStyle = "rgba(18,18,20,0.16)"; ctx.lineWidth = 1; ctx.setLineDash([2, 6]);
    ctx.beginPath(); ctx.moveTo(hx + R * 1.4, y); ctx.lineTo(x0 + span, y); ctx.stroke();
    ctx.setLineDash([]);

    bar(hx, y, ex, ey, th); // ramp first, so the shelf sits on top at the hinge
    bar(x0, y, hx, y, th);

    // The ball: warm, lit from the upper left, resting (or rocking) on the hinge.
    const rock = busy * Math.sin(t * 2.4) * R * 0.18;
    const bob = still ? 0 : Math.sin(t * 1.1) * R * 0.03 * (1 - busy);
    const bx = hx + rock, by = y - th * 0.5 - R + bob;
    ctx.save();
    ctx.fillStyle = "rgba(120, 20, 60, 0.22)";
    ctx.filter = `blur(${R * 0.35}px)`;
    ctx.beginPath(); ctx.ellipse(bx + R * 0.45, y + th * 0.3, R * 0.95, R * 0.28, 0, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
    const g = ctx.createRadialGradient(bx - R * 0.35, by - R * 0.45, R * 0.1, bx, by, R * 1.05);
    g.addColorStop(0, "#ffd6a8"); g.addColorStop(0.45, "#ff8f8a"); g.addColorStop(1, "#ec3f7c");
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.arc(bx, by, R, 0, Math.PI * 2); ctx.fill();
    // A faint mark on the ball so rolling reads as rolling.
    ctx.save();
    ctx.translate(bx, by); ctx.rotate(roll);
    ctx.strokeStyle = "rgba(255,255,255,0.28)"; ctx.lineWidth = R * 0.06;
    ctx.beginPath(); ctx.arc(0, 0, R * 0.62, -0.5, 0.5); ctx.stroke();
    ctx.restore();
  }

  function frame() {
    t += 1 / 60;
    busy += ((session ? 1 : 0) - busy) * 0.04;
    const prev = shown;
    shown += (target - shown) * 0.035;
    roll += (shown - prev) * 40 + busy * Math.cos(t * 2.4) * 0.03;
    draw();
    requestAnimationFrame(frame);
  }

  addEventListener("resize", size);
  size();
  if (!still) requestAnimationFrame(frame);
  return { setTarget, redraw: draw };
})();

// ---------- engine -----------------------------------------------------------------------------

function engine() {
  if (worker) return Promise.resolve();
  return new Promise(async (resolve, reject) => {
    let manifest = { wheel: "storagexx-0.1.0.dev0-py3-none-any.whl", build: "dev" };
    try { manifest = { ...manifest, ...(await (await fetch("wheel.json", { cache: "no-store" })).json()) }; } catch { /* default */ }
    worker = new Worker(`worker.js?v=${encodeURIComponent(manifest.build)}`);
    worker.onmessage = (ev) => onEngine(ev.data, resolve, reject);
    const wheelUrl = new URL(manifest.wheel, location.href);
    wheelUrl.searchParams.set("v", manifest.build);
    worker.postMessage({ type: "init", wheelUrl: wheelUrl.href });
  });
}

function onEngine(m, resolve, reject) {
  if (m.type === "loading") status(`Waking up${engineReady ? "" : " · first time only"}`);
  else if (m.type === "ready") { engineReady = true; resolve?.(); }
  else if (m.type === "plan-started") onPlanStarted(m);
  else if (m.type === "plan-generation") onGeneration(m);
  else if (m.type === "plan-done") finishSession();
  else if (m.type === "validated") { validating?.(m.rows); validating = null; }
  else if (m.type === "error") {
    if (!engineReady) { worker = null; reject?.(new Error(m.message)); return; }
    status(`Something went wrong: ${m.message}`);
    endUI();
  }
}

// ---------- a session --------------------------------------------------------------------------

async function lend() {
  if (session) { stop(); return; }
  const key = store.get(KEY.groq);
  if (!key && !store.get(KEY.asked)) { openSheet("key"); return; }
  hideResult();
  session = { t0: performance.now(), startBest: state.best, rows: [], by: "this device", plan: null };
  $("lend").textContent = "Stop";
  document.body.classList.add("running");

  let plan;
  if (key) {
    const provider = providerOf(key), name = PROVIDERS[provider].name;
    status(`${name} is thinking…`);
    try {
      const model = await pickModel(provider, key, store.get(KEY.model));
      store.set(KEY.model, model);
      plan = await aiPlan(provider, key, model, state);
      session.by = `${name} (${model})`;
    } catch (err) {
      plan = devicePlan(state);
      session.note = err.code === "key" ? `${name} rejected the key`
        : err.code === "rate" ? `${name} was busy`
        : err.code === "parse" ? `${name}'s plan was unreadable`
        : `${name} could not be reached`;
      console.warn("AI planning failed:", err);
      store.del(KEY.model); // pick afresh next time (key, quota or model may have changed)
    }
  } else {
    plan = devicePlan(state);
  }
  if (!session) return; // stopped while planning

  try {
    await engine();
  } catch (err) {
    status(`The engine could not start: ${err.message}`);
    endUI();
    return;
  }
  if (!session) return;
  status("Starting the plan…");
  worker.postMessage({
    type: "start-plan", env: state.env, weights: state.weights, seed: (Math.random() * 1e9) | 0,
    rows: state.rows, generation: state.generation, plan,
  });
}

function onPlanStarted(m) {
  if (!session) return;
  session.plan = m.plan;
  session.rows.push(...m.seeded);
  session.base = m.best; // the starting best, scored on the search's own seed
  session.top = m.best;
  $("plan-line").textContent = m.plan.rationale ? `“${m.plan.rationale}”` : "";
  worker.postMessage({ type: "run-plan", limit: m.plan.generations });
}

function onGeneration(m) {
  if (!session) return;
  session.rows.push(...m.new);
  session.generation = m.generation.generation;
  if (m.best.fitness > session.top.fitness) {
    // The run reports held-out scores; the search scores on its own seed. Show the change the
    // search sees, added to the run's best: an estimate until the check at the end.
    session.top = m.best;
    live = { ...m.best, drift_bits: state.best.drift_bits + (m.best.drift_bits - session.base.drift_bits),
      fitness: state.best.fitness + (m.best.fitness - session.base.fitness) };
    renderReadout();
  }
  const secs = (performance.now() - session.t0) / 1000;
  status(`Calibrating · round ${m.index} of ${m.limit}`);
  if (secs > TIME_BUDGET_S) worker.postMessage({ type: "pause" });
}

function stop() {
  if (!session) return;
  if (worker && engineReady && session.plan) { status("Finishing this round…"); worker.postMessage({ type: "pause" }); }
  else { session = null; status(""); endUI(); }
}

function finishSession() {
  if (!session) return;
  const s = session;
  const seconds = (performance.now() - s.t0) / 1000;
  const before = state.best;
  const found = s.rows.map(slim).sort((a, b) => b.fitness - a.fitness).slice(0, 16);
  const plan = { by: s.by, rationale: s.plan?.rationale || "", focusText: focusText(s.plan?.focus) };
  state.generation = s.generation || state.generation;
  state.device.sessions += 1; state.device.setups += s.rows.length; state.device.seconds += seconds;
  save();
  live = null;
  session = null;
  endUI();
  renderReadout();
  showChecking(s);
  const n = s.rows.length;
  if (sharedUrl) {
    pushShared(found, n, seconds, plan).then((r) => {
      if (!r.ok) showResult(null, before, before, n, seconds, s, "Saved here. It will be checked and shared next time.");
      else if (r.gained == null) showResult(null, before, before, n, seconds, s, "Shared. Still being checked; you will see it next visit.");
      else showResult(r.gained, before, state.best, n, seconds, s, "Checked on unseen noise and shared with everyone.");
    });
    return;
  }
  validateHere(found.slice(0, 2)).then((checked) => {
    state.rows = mergeRows(state.rows, checked.map(slim));
    state.best = state.rows[0];
    const gained = state.best.fitness - before.fitness;
    state.totals.sessions += 1; state.totals.setups += n; state.totals.seconds += seconds;
    const at = new Date().toISOString();
    state.history = [...state.history, { at, fitness: state.best.fitness, drift_bits: state.best.drift_bits, by: "device" }].slice(-50);
    state.plans = [...state.plans, { at, ...plan, gained, setups: n }].slice(-20);
    save();
    renderReadout();
    showResult(gained, before, state.best, n, seconds, s, "Checked on unseen noise.");
  });
}

function mergeRows(old, add) {
  const seen = new Map();
  for (const r of [...old, ...add]) {
    if (!r.null_control_ok) continue;
    const k = [r.f1, r.f2, r.duration, Number(r.drive).toFixed(4), r.adc_bits, r.use_reference ? `${r.fr1},${r.fr2},${Number(r.ref_drive).toFixed(4)}` : ""].join("|");
    if (!seen.has(k) || seen.get(k).fitness < r.fitness) seen.set(k, r);
  }
  return [...seen.values()].sort((a, b) => b.fitness - a.fitness).slice(0, 32);
}

function endUI() {
  session = null;
  $("lend").textContent = "Lend this device";
  document.body.classList.remove("running");
}

// ---------- result card ------------------------------------------------------------------------

function showChecking(s) {
  $("r-kicker").textContent = "Checking on unseen noise…";
  $("r-big").textContent = "·  ·  ·";
  $("r-unit").textContent = "";
  $("r-detail").textContent = `${s.rows.length} setups tried. The best are re-scored on noise the search never saw.`;
  $("r-plan").textContent = `${s.by === "this device" ? "Planned on this device" : `Planned by ${s.by}`}${s.note ? ` · ${s.note}` : ""}`;
  $("r-share").textContent = "";
  status("");
  $("plan-line").textContent = "";
  $("result").hidden = false;
  requestAnimationFrame(() => $("result").classList.add("shown"));
}

// gained: change in the run's best score (held out), or null when not known yet.
function showResult(gained, before, after, n, seconds, s, shareText) {
  const mins = seconds >= 90 ? `${Math.round(seconds / 60)} min` : `${Math.round(seconds)} s`;
  const up = gained != null && gained > 1e-6;
  $("r-kicker").textContent = up ? "Your resources brought this closer." : "Your resources narrowed the search.";
  $("r-big").textContent = up ? `+${gained.toFixed(3)}` : `${n}`;
  $("r-unit").textContent = up ? "calibration score" : "setups ruled out";
  $("r-detail").textContent = up
    ? `Precision under drift ${before.drift_bits.toFixed(2)} → ${after.drift_bits.toFixed(2)} bits · ${n} setups in ${mins}`
    : gained == null ? `${n} setups in ${mins}` : `No gain on unseen noise. The next plan skips these · ${mins}`;
  $("r-share").textContent = shareText || "";
}

function hideResult() { $("result").classList.remove("shown"); $("result").hidden = true; }

// ---------- settings sheet ---------------------------------------------------------------------

function openSheet(mode) {
  const sheet = $("sheet");
  sheet.dataset.mode = mode || "";
  const key = store.get(KEY.groq) || "";
  $("groq-key").value = key;
  $("provider").value = key ? providerOf(key) : "groq";
  providerChanged();
  $("key-state").textContent = key ? `A ${PROVIDERS[providerOf(key)].name} key is saved on this device.` : "No key saved.";
  sheet.showModal();
  if (mode === "key") $("groq-key").focus();
}

function providerChanged() {
  const p = PROVIDERS[$("provider").value];
  $("key-link").href = p.keys;
  $("key-link").textContent = `Get an API key from ${p.name}`;
}

function download(name, text) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function wire() {
  $("lend").addEventListener("click", lend);
  $("menu").addEventListener("click", () => openSheet(""));
  $("result-close").addEventListener("click", hideResult);
  $("sheet-close").addEventListener("click", () => $("sheet").close());
  $("key-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const v = $("groq-key").value.trim();
    store.del(KEY.model);
    if (v) { store.set(KEY.groq, v); store.set(KEY.provider, $("provider").value); } else { store.del(KEY.groq); store.del(KEY.provider); }
    store.set(KEY.asked, "1");
    const wasPrompt = $("sheet").dataset.mode === "key";
    $("sheet").close();
    if (wasPrompt) lend();
  });
  $("key-skip").addEventListener("click", () => {
    store.set(KEY.asked, "1");
    const wasPrompt = $("sheet").dataset.mode === "key";
    $("sheet").close();
    if (wasPrompt) lend();
  });
  $("key-forget").addEventListener("click", () => { store.del(KEY.groq); store.del(KEY.model); store.del(KEY.provider); $("groq-key").value = ""; $("key-state").textContent = "Key removed from this device."; });
  $("provider").addEventListener("change", providerChanged);
  $("groq-key").addEventListener("input", () => { // pasting a recognisable key picks its provider
    const guess = detectProvider($("groq-key").value);
    if (guess && guess !== "openai") { $("provider").value = guess; providerChanged(); }
  });
  $("save-run").addEventListener("click", () => download(`onexx-run-${new Date().toISOString().slice(0, 10)}.txt`, runFile(state)));
  $("load-run").addEventListener("change", async (ev) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    try {
      const next = parseRunFile(await file.text());
      if (sharedUrl) {
        // With a shared run, a file's setups are offered to everyone (the server re-scores them).
        $("run-msg").textContent = "Sharing its setups; the server checks them on unseen noise…";
        const r = await pushShared(next.rows.slice(0, 24), 0, 0, { by: "run file", rationale: "", focusText: "" });
        $("run-msg").textContent = !r.ok ? "Saved here. They will be shared next time."
          : r.gained > 1e-6 ? `Shared. They raised the score by ${r.gained.toFixed(3)}.` : "Shared and checked.";
        return;
      }
      if (state.device.sessions && !confirm("Replace this device's progress with the run in this file?")) return;
      state = { ...next, device: state.device, pending: [] }; save(); renderReadout();
      $("run-msg").textContent = `Loaded. Best so far: ${next.best.drift_bits.toFixed(2)} bits.`;
    } catch (err) {
      $("run-msg").textContent = err.message;
    } finally { ev.target.value = ""; }
  });
  $("reset-run").addEventListener("click", async () => {
    if (!confirm("Forget this device's progress and start again from the reference run?")) return;
    const device = state.device;
    store.del(KEY.state);
    state = await loadState(); state.device = device; save(); renderReadout();
    await pullShared();
    $("run-msg").textContent = state.shared ? "Back on the shared run." : "Starting again from the reference run.";
  });
}

(async function boot() {
  wire();
  try {
    state = await loadState();
    save();
    renderReadout();
    document.body.classList.add("ready");
  } catch (err) {
    status("Could not load the previous run.");
    console.error(err);
    return;
  }
  try { sharedUrl = ((await (await fetch("config.json", { cache: "no-cache" })).json()).shared || "").replace(/\/$/, ""); } catch { sharedUrl = ""; }
  const override = new URLSearchParams(location.search).get("shared");
  if (override !== null) sharedUrl = override.replace(/\/$/, "");
  await pullShared();
  if (state.pending.length) pushShared([], 0, 0, { by: "this device", rationale: "", focusText: "" });
})();
