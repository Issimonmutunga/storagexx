// storagexx engine worker: runs the real Python package in the browser via Pyodide.
// The same storagexx code that runs locally (physics, Experiment 001, discovery search and
// feasibility assessment) is installed from the wheel built for this site.

const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.2/full/";
importScripts(PYODIDE + "pyodide.js");

let py = null;
let running = false;

const BRIDGE = `
import json
from storagexx.discovery.evaluate import Candidate, Environment, Evaluation, Weights
from storagexx.discovery.feasibility import assess
from storagexx.discovery.search import EvolutionarySearch

FIELDS = ["effective_bits", "drift_bits", "rmse", "latency", "energy", "decoder_macs",
          "collisions", "null_ratio", "null_control_ok", "fitness"]

class Session:
    def __init__(self, env, weights, seed, rows=None, generation=0):
        self.search = EvolutionarySearch(Environment(**env), Weights(**weights), seed=seed)
        self.rows = []
        self.gens = []
        if rows:
            self.rows = rows
            evals = [self._to_eval(r) for r in rows]
            self.search.resume(evals, generation)

    @staticmethod
    def _to_eval(r):
        c = Candidate(int(r["f1"]), int(r["f2"]), float(r["duration"]), float(r["drive"]), int(r["adc_bits"]))
        kw = {k: r[k] for k in FIELDS}
        kw["null_control_ok"] = bool(kw["null_control_ok"])
        return Evaluation(candidate=c, **kw)

    def step(self):
        rec = self.search.step()
        new = []
        for e in rec.new_evaluations:
            row = dict(id=len(self.rows) + 1, generation=rec.generation, **e.candidate.to_dict())
            row.update({k: getattr(e, k) for k in FIELDS})
            row["null_control_ok"] = int(row["null_control_ok"])
            self.rows.append(row)
            new.append(row)
        best = max(self.search.population, key=lambda e: e.fitness)
        gen = dict(generation=rec.generation, best_fitness=rec.best.fitness,
                   median_fitness=rec.median_fitness, best_bits=rec.best.effective_bits,
                   best_drift_bits=rec.best.drift_bits, evaluations_total=len(self.rows))
        return json.dumps({"generation": gen, "new": new})

    def feasibility(self, gens_json):
        return json.dumps(assess(self.rows, json.loads(gens_json)))

session = None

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
    else if (msg.type === "run") { if (!running) { running = true; loop(msg.generations); } }
    else if (msg.type === "pause") running = false;
  } catch (err) {
    running = false;
    self.postMessage({ type: "error", message: String(err && err.message ? err.message : err) });
  }
};
