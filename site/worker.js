// storagexx engine worker: runs the real Python package in the browser via Pyodide.
// The same storagexx code that runs locally (physics, Experiment 001, discovery search and
// feasibility assessment) is installed from the wheel built for this site.

const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.2/full/";
importScripts(PYODIDE + "pyodide.js");

let py = null;
let running = false;

const BRIDGE = `
import json
from storagexx.discovery.evaluate import Candidate, Environment, Evaluation, Weights, evaluate
from storagexx.discovery.validate import held_out
from storagexx.discovery.feasibility import assess
from storagexx.discovery.plan import Plan
from storagexx.discovery.search import EvolutionarySearch

FIELDS = ["effective_bits", "drift_bits", "rmse", "latency", "energy", "decoder_macs",
          "collisions", "null_ratio", "null_control_ok", "fitness"]

class Session:
    def __init__(self, env, weights, seed, rows=None, generation=0, plan=None, rescore=False):
        kw = {}
        if plan is not None:
            kw = dict(pop_size=plan.population, n_children=plan.population,
                      mutation_rate=plan.mutation_rate, focus=plan.focus.apply)
        self.search = EvolutionarySearch(Environment.from_dict(env), Weights(**weights), seed=seed, **kw)
        self.rows = []
        self.gens = []
        if rows:
            if rescore:
                # The run reports held-out scores; the search compares on its own seed. Re-score
                # the starting setups on that seed so parents and children are compared alike.
                evals = [evaluate(Candidate.from_dict(r), self.search.env, self.search.weights)
                         for r in rows[:12]]
                for e in evals:
                    self._row(e, generation)
            else:
                self.rows = rows
                evals = [self._to_eval(r) for r in rows]
            self.search.resume(evals, generation)

    def _row(self, e, generation):
        row = dict(id=len(self.rows) + 1, generation=generation, **e.candidate.to_dict())
        row.update({k: getattr(e, k) for k in FIELDS})
        row["null_control_ok"] = int(row["null_control_ok"])
        row["use_reference"] = int(row["use_reference"])
        self.rows.append(row)
        return row

    @staticmethod
    def _to_eval(r):
        c = Candidate.from_dict(r)
        kw = {k: r[k] for k in FIELDS}
        kw["null_control_ok"] = bool(kw["null_control_ok"])
        return Evaluation(candidate=c, **kw)

    def step(self):
        rec = self.search.step()
        new = []
        for e in rec.new_evaluations:
            new.append(self._row(e, rec.generation))
        best = max(self.search.population, key=lambda e: e.fitness)
        gen = dict(generation=rec.generation, best_fitness=rec.best.fitness,
                   median_fitness=rec.median_fitness, best_bits=rec.best.effective_bits,
                   best_drift_bits=rec.best.drift_bits, evaluations_total=len(self.rows))
        return json.dumps({"generation": gen, "new": new})

    def feasibility(self, gens_json):
        return json.dumps(assess(self.rows, json.loads(gens_json)))

session = None

def start_plan(env_json, weights_json, seed, rows_json, generation, plan_json):
    """Continue a previous run under a validated plan; returns the plan as applied."""
    global session
    plan = Plan.from_dict(json.loads(plan_json))
    session = Session(json.loads(env_json), json.loads(weights_json), int(seed),
                      json.loads(rows_json), int(generation), plan, rescore=True)
    seeded = [session._row(e, session.search.generation) for e in session.search.seed_candidates(plan.seeds)]
    best = max(session.search.population, key=lambda e: e.fitness)
    return json.dumps({"plan": plan.to_dict(), "seeded": seeded,
                       "best": dict(fitness=best.fitness, drift_bits=best.drift_bits,
                                    effective_bits=best.effective_bits, **best.candidate.to_dict())})

def best_json():
    best = max(session.search.population, key=lambda e: e.fitness)
    return json.dumps(dict(fitness=best.fitness, drift_bits=best.drift_bits,
                           effective_bits=best.effective_bits, **best.candidate.to_dict()))

def validate(env_json, weights_json, rows_json):
    """Score setups on the held-out panel (as the shared run does); returns rows."""
    env, w = Environment.from_dict(json.loads(env_json)), Weights(**json.loads(weights_json))
    return json.dumps([held_out(Candidate.from_dict(r), env, w).row() for r in json.loads(rows_json)])

def start(env_json, weights_json, seed, rows_json="[]", generation=0):
    global session
    session = Session(json.loads(env_json), json.loads(weights_json), int(seed),
                      json.loads(rows_json), int(generation))
    return len(session.rows)
`;

async function init(wheelUrl) {
  const post = (stage, pct) => self.postMessage({ type: "loading", stage, pct });
  post("Downloading Python runtime", 5);
  py = await loadPyodide({ indexURL: PYODIDE });
  post("Loading NumPy and SciPy", 35);
  await py.loadPackage(["numpy", "scipy", "sqlite3"]);
  post("Installing storagexx", 85);
  // storagexx is pure Python: unpack the wheel straight into site-packages (micropip with
  // deps=False is unreliable in some Pyodide releases).
  const resp = await fetch(wheelUrl);
  if (!resp.ok) throw new Error(`could not download ${wheelUrl}: ${resp.status}`);
  py.unpackArchive(await resp.arrayBuffer(), "wheel");
  py.runPython("import importlib; importlib.invalidate_caches()");
  py.runPython(BRIDGE);
  post("Ready", 100);
  self.postMessage({ type: "ready", version: py.runPython("import storagexx; storagexx.__version__") });
}

function start({ env, weights, seed, rows, generation }) {
  const fn = py.globals.get("start");
  const n = fn(JSON.stringify(env), JSON.stringify(weights), seed, JSON.stringify(rows || []), generation || 0);
  fn.destroy();
  self.postMessage({ type: "started", restored: n });
}

function startPlan({ env, weights, seed, rows, generation, plan }) {
  const fn = py.globals.get("start_plan");
  const out = JSON.parse(fn(JSON.stringify(env), JSON.stringify(weights), seed, JSON.stringify(rows || []), generation || 0, JSON.stringify(plan || {})));
  fn.destroy();
  self.postMessage({ type: "plan-started", ...out });
}

function validate({ env, weights, rows }) {
  const fn = py.globals.get("validate");
  const out = JSON.parse(fn(JSON.stringify(env), JSON.stringify(weights), JSON.stringify(rows || [])));
  fn.destroy();
  self.postMessage({ type: "validated", rows: out });
}

// Run a planned session for a fixed number of generations (or until paused).
async function planLoop(limit) {
  for (let i = 0; i < limit && running; i++) {
    const s = py.globals.get("session");
    const out = JSON.parse(s.step());
    s.destroy();
    const bf = py.globals.get("best_json");
    const best = JSON.parse(bf());
    bf.destroy();
    self.postMessage({ type: "plan-generation", index: i + 1, limit, ...out, best });
    await new Promise((r) => setTimeout(r, 20));
  }
  running = false;
  self.postMessage({ type: "plan-done" });
}

async function loop(gensForFeas) {
  const session = () => py.globals.get("session");
  let gens = gensForFeas || [];
  while (running) {
    const s = session();
    const out = JSON.parse(s.step());
    gens.push(out.generation);
    // Feasibility is cheap (linear in evaluations); recompute every few generations.
    let feas = null;
    if (out.generation.generation % 3 === 0 || gens.length < 4) feas = JSON.parse(s.feasibility(JSON.stringify(gens)));
    s.destroy();
    self.postMessage({ type: "generation", ...out, feasibility: feas });
    await new Promise((r) => setTimeout(r, 30)); // let pause/stop messages in
  }
  self.postMessage({ type: "paused" });
}

self.onmessage = async (ev) => {
  const msg = ev.data;
  try {
    if (msg.type === "init") await init(msg.wheelUrl);
    else if (msg.type === "start") start(msg);
    else if (msg.type === "start-plan") startPlan(msg);
    else if (msg.type === "validate") validate(msg);
    else if (msg.type === "run-plan") { if (!running) { running = true; planLoop(msg.limit); } }
    else if (msg.type === "run") { if (!running) { running = true; loop(msg.generations); } }
    else if (msg.type === "pause") running = false;
  } catch (err) {
    running = false;
    self.postMessage({ type: "error", message: String(err && err.message ? err.message : err) });
  }
};
