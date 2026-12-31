# onexx

*Frequency + data + analogue.* The Python package and repository are still named
`storagexx`.

A research platform for investigating **emergent computation in electromagnetic systems**:
whether interacting electromagnetic states can perform useful computation through their own
dynamics, rather than through explicitly sequenced digital instructions.

The full research programme, experiments and roadmap are in [BLUEPRINT.md](BLUEPRINT.md).

> Status: Month 2–3 of the roadmap. Experiment 001 (simulated χ⁽²⁾ multiplication) runs end
> to end; see [results](#experiment-001-emergent-multiplication). Everything here is numerical
> simulation of an idealised medium, not demonstrated physics. We keep mathematical
> possibility, numerical simulation and experimentally demonstrated physics clearly separate.

## Layout

```
src/storagexx/
  physics/            # What happens when these electromagnetic states interact?
    fields.py         #   superposed oscillatory modes, intensity
    material.py       #   linear and nonlinear polarisation (chi1, chi2, chi3, ...)
    oscillators.py    #   coupled, damped, nonlinear resonant-mode networks
    spectrum.py       #   amplitude / phase spectra and peak finding
    measurement.py    #   detector noise and finite-precision ADC
  interpretation/     # Can the resulting behaviour perform a useful computation?
    encoding.py       #   numbers -> field configurations
    decoding.py       #   linear lock-in readout + calibration
    verification.py   #   error statistics, decoder linearity check
  experiments/
    exp001_multiplication.py
  discovery/          # Self-training search: space, evaluation, evolution, SQLite store, feasibility
  web/                # Discovery site: FastAPI backend + static dashboard
tests/
```

**Architectural rule:** `physics` must never import from `interpretation`. A test enforces it.
This separation is how we avoid programming the answer into the simulation and mistaking it
for emergent computation.

## Getting started

Requires Python 3.11+.

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\Activate.ps1
```

```powershell
pip install -e ".[dev]"
```

```powershell
pytest
```

## Quick example

Two tones passing through a second-order (χ⁽²⁾) nonlinear medium produce sum and difference
frequencies — the physical starting point for Experiment 001 (emergent multiplication):

```python
import numpy as np
from storagexx.physics import Mode, field, polarisation, amplitude_spectrum, peak_frequencies

dt = 1e-3
t = np.arange(0, 4, dt)
e = field([Mode(30.0), Mode(42.0)], t)
p = polarisation(e, chi=(0.0, 1.0))           # pure chi2 response
print(peak_frequencies(amplitude_spectrum(p, dt), max_peaks=4))
# -> [ 0.25 72.   12.   60.  ]  strongest first: near-DC, sum (f1+f2), difference, 2*f1
```

Note that generating a sum frequency is not the same as multiplying two encoded numbers:
encoding, interaction and readout must jointly implement that mapping.

## Experiment 001: emergent multiplication

```powershell
python -m storagexx.experiments.exp001_multiplication --trials 300
```

This prints a full report and saves a JSON record (config, seed, all results) to `runs/`.

**Pipeline.** `a`, `b` ∈ [-1, 1] become the amplitudes of carriers at 30 and 42 Hz. The field
drives a medium with `P = χ1·E + χ2·E² + χ3·E³`. Noise and an ADC are applied to `P(t)`. A
*linear* lock-in readout at the sum frequency, 72 Hz, plus one calibration constant gives the
result, which is compared with digital `a·b` over random inputs.

**Why the multiplication is in the medium, not the software.** The encoder is linear in each
input, and the decoder is a linear functional (checked by test). Neither can form `a·b`. The
`χ2·E²` term's cross product `2ab·cos(ω1t)·cos(ω2t)` is the only source of a 72 Hz component.
The **null control** confirms it: with a linear medium (`χ2 = 0`), the same encoder and
decoder output nothing, and the error equals the product itself.

**Results** (300 random pairs, seed 0, 1 s window, 1000 samples):

| Condition | RMSE | Effective bits |
|---|---|---|
| χ2 medium, no noise | 2×10⁻¹⁶ | float64 limit |
| **Null control: linear medium** | **0.32** (≈ RMS of `a·b`, i.e. no product) | — |
| Detector noise σ = 0.01 / 0.1 / 0.3 | 4.7×10⁻⁴ / 4.7×10⁻³ / 1.4×10⁻² | 10.3 / 7.0 / 5.4 |
| ADC 6 / 8 / 12 bits (σ = 10⁻³) | 8.8×10⁻³ / 1.3×10⁻³ / 5.3×10⁻⁵ | 6.0 / 8.8 / 13.4 |
| Window 0.25 s → 4 s (σ = 0.1) | 8.9×10⁻³ → 2.2×10⁻³ | 6.0 → 8.0 |
| χ2 drift ±5% / ±20% after calibration | 1.6×10⁻² / 6.4×10⁻² | 5.2 / 3.2 |
| **Same drift, with a reference channel** (47 + 59 Hz) | 3×10⁻¹⁵ at every drift | float64 limit |
| χ3 up to 1.0, carriers 30/42 Hz | 3×10⁻¹⁶ | unaffected |
| χ3 = 0.1 / 0.5, carriers 30/60 Hz (3·f1 = f1+f2) | 3.9×10⁻² / 0.14 | 3.9 / 2.0 |

**What this shows:**

- Noise error matches the lock-in prediction `σ·√(2/N)/χ2` to within a few percent. Precision
  grows as √(window length): each extra bit costs about 4× the latency.
- Uncorrected gain drift in χ2 is the main source of error. A 5% drift limits the result to
  about 5 bits.
- **A reference channel removes it.** A known pair `(r, r)` rides on two more carriers in the
  same field, so the medium mixes it with whatever χ2 it has at that moment.
  `RatiometricDecoder` divides the data product by the reference product, which cancels any
  χ2 drift. It costs two extra carriers (more energy and more mixing products to avoid) and a
  second lock-in (2N instead of N multiply-accumulates). The data path stays linear, and the
  null control still fails with χ2 removed. This works fully only if χ2 drifts equally at
  the data and reference frequencies.
- **In a resonant medium, the reference cancels only part of the drift.** The medium can carry
  a Lorentzian χ2 resonance, `χ2(f) = χ2·(1 + R/(1 − i(f − f_res)/γ))`, applied to each mixing
  product at its own output frequency (`physics.quadratic_response`, with a complex gain that
  also shifts phase). The sweeps use a peak 5× the background (R = 4) at 200 Hz with a 20 Hz
  half-width. The fixed difference in χ2 between the data and reference readouts is calibrated
  once. After that, drift moves the resonance by `res_shift` hertz. The decoded product is then
  off by the ratio of the in-phase χ2 changes at the two readouts, minus 1
  (`predicted_error`), which the simulation matches. Data at 72 Hz, no noise:

  | Resonance moves (Hz) | 0 | 1 | 2 | 5 | 10 | 20 |
  |---|---|---|---|---|---|---|
  | No reference | exact | 10.3 | 9.3 | 8.1 | 7.1 | 6.3 |
  | Reference at 106 Hz (closer to the peak) | exact | 10.0 | 9.0 | 7.8 | 6.9 | 6.0 |
  | Reference at 73 Hz (1 Hz from the data) | exact | 15.9 | 14.9 | 13.6 | 12.7 | 11.9 |

  | Reference readout, resonance moved 5 Hz | 73 | 106 | 136 | 160 | 180 | 200 (peak) |
  |---|---|---|---|---|---|---|
  | Effective bits | 13.6 | 7.8 | 5.9 | 4.4 | 3.4 | 5.3 |

  A reference on the side of the peak is worse than none: it drifts more than the data does.
  Right on the peak is less bad, because the top of the curve is flat. The reference should sit
  next to the data readout, both well clear of the resonance's flanks.
- Choosing the encoding is part of the computation. Carriers whose mixing products collide
  with `f1 + f2` corrupt the result. `AmplitudeEncoding.collisions()` checks for this.

**What this does not show.** The medium is idealised: an instantaneous, lossless point medium
with no phase matching, and dispersion only as the single resonance above. There is no advantage over digital hardware either: the
decoder spends about 1000 multiply-accumulates to read out one product. This experiment
validates the method (encode → physics → linear readout → independent verification, with
controls), not an efficient multiplier.

## Public site (GitHub Pages)

**https://issimonmutunga.github.io/storagexx/** is one quiet screen. It shows the best
precision reached so far (bits that survive drift, out of 16) and the calibration values
behind it, plus one button: **Lend this device**. Any phone or laptop that presses it continues
one **shared** calibration run, picking up where the last device stopped, then shows what its
resources added ("Your resources brought this
closer."). The full explainer and study live on [`lab.html`](site/lab.html).

**How a session works.**

1. The run so far is written out as a plain-text **run file**: the environment, the score
   formula, the best setup, the top setups, the best score after each session, and the
   previous plans and what they gained.
2. A **planner** reads it and writes the next plan. If the visitor has saved an API key from
   Groq (free), Google Gemini, OpenRouter, OpenAI, Anthropic, xAI, Mistral or DeepSeek, that
   provider's LLM writes the plan. Otherwise a
   simple planner on the device does. It refines around the best setup and widens the search
   after two sessions in a row with no gain.
3. The device runs the plan with the same storagexx engine (Pyodide in a Web Worker) for up
   to three minutes, then sends its best setups to the shared run.

The LLM writes a **plan, not code**: a focus region (frequency range, windows, drive and ADC
ranges, reference on or off), a mutation rate, a population size, a number of rounds and up
to eight seed setups. `storagexx.discovery.plan.Plan.from_dict` clamps every field to the
search space and drops anything malformed, so a bad reply can only waste a session. It cannot
run code on the visitor's device.

**The shared run.** A small server ([`src/storagexx/shared.py`](src/storagexx/shared.py), on
Render's free plan via [`render.yaml`](render.yaml)) holds the one run everyone continues.
Devices send only the genes of their best setups. The server repairs each into the search
space and **re-scores it with this package on the held-out panel** (devices select on one
noise seed, the run ranks on others), so neither a faked score nor a lucky one can enter the
run. Checking is slow on the free plan's small CPU share, so sessions are queued and checked
in the background while the device waits for the outcome; it also
caps the reported effort, trims text fields and allows one session per address every 20 s.
Render's free disk is wiped on restart, so the run is saved as `shared/run.json` on the
`shared-run` branch of this repository: every session is a commit, and the history is the
audit trail. The free server sleeps when idle and takes about a minute to wake; meanwhile a
device works from its last copy, and anything it could not send is kept and sent next time.

**Storage and privacy.** Each browser keeps a copy of the run, its own totals and any unsent
setups in `localStorage`. The settings sheet (the menu at top right) still saves a `.txt` run
file; loading one offers its setups to the shared run. An API key is stored only in that
browser and sent only to its own provider (all eight accept direct browser calls). The shared
run never sees a key, and nothing personal is sent to it: setups, counts, and the plan's
one-line rationale.

**Running your own shared run.** Fork, then on Render: *New > Blueprint*, pick the fork, and
paste a fine-grained GitHub token (that repository only, *Contents: read and write*) as
`GITHUB_TOKEN`. Put the service's URL in [`site/config.json`](site/config.json) (empty means each device keeps its own run). Locally:
`pip install -e ".[web]"` then `uvicorn storagexx.shared:app --port 8010` (without a token
the run lives in memory) and open the site with `?shared=http://localhost:8010`.

- Source: [`site/`](site/) (`index.html`, `main.js`, `planner.js`, `main.css`, plus
  `lab.html`/`app.js` for the explainer, and `worker.js` for the engine). Deployed by
  [`.github/workflows/pages.yml`](.github/workflows/pages.yml), which runs the tests,
  builds the wheel and publishes `site/` plus the wheel.
- Reference data: `site/data/reference.json`, exported from a local discovery run with
  `python scripts/build_reference.py`. A fresh visitor's run starts from it.
- Preview locally: build the wheel into `site/` (`pip wheel . --no-deps -w site`), write
  `site/wheel.json` as `{"wheel": "<filename>"}`, then run
  `python -m http.server 8001 --directory site`.

## Discovery site: self-training feasibility assessment

```powershell
python -m storagexx.web
```

Open http://127.0.0.1:8000. Training starts automatically and continues until paused. Restart
the server and it resumes from the database.

**What trains.** An elitist evolutionary search (`storagexx/discovery/`) evolves the settings
an experimenter controls: carrier frequencies, drive amplitude, readout window and ADC bits.
The environment stays fixed and is not optimised: linear background χ1, computing
nonlinearity χ2, parasitic χ3, detector noise and χ2 drift. Every candidate runs the
Experiment 001 pipeline four times: nominal, ±drift without recalibration, and a null control
with χ2 removed (six times in a resonant medium: both directions of resonance drift). Each candidate can also switch on a **reference channel** (two extra carriers
and a reference strength are genes too), and the search decides whether it pays off. Fitness is
`worst-case bits − 0.5·log2(latency) − 0.1·log2(energy)`, where worst-case bits is the lower
of calibrated and ±drift precision. The drift weight (0–1) trades worst-case against freshly
calibrated precision, and all weights are adjustable per run. Headless runs:
`python scripts/run_discovery.py --generations 400`.

**Guarding against the optimiser doing the computation.** The decoder stays linear and every
candidate carries its own null control. Any candidate whose readout still finds `a·b` without
the χ2 medium is rejected and shows up in the data.

**Data.** Every evaluation and generation goes into `runs/discovery.sqlite` (append-only, one
row per configuration). You can export it from the site as CSV or JSON, with the feasibility
report included.

**Feasibility criteria** (thresholds in `storagexx/discovery/feasibility.py`): precision
≥ 8 bits, ≥ 6 bits under drift, null controls pass, readout cost vs a digital multiply, no
mixing collisions, convergence, and ≥ 200 evaluations.

Results with the default environment (400 generations, 4,737 setups):

| | Calibration only | With reference channel |
|---|---|---|
| Best precision (search / held out) | 12.3 bits | 12.1 / 12.0 bits |
| Best precision under ±5% χ2 drift (search / held out) | 5.1 / 5.2 bits (fails ≥ 6) | **12.0 / 11.9 bits (passes)** |
| Readout cost of best overall setup | 501 MACs | 1,002 MACs (two lock-ins, 0.5 s window) |

The search converges on reference channels by itself: about 82% of sampled setups use one,
and every top setup does. Without one, no configuration beats about 5 bits under drift,
because a 5% gain error cannot be designed out. With one, drift stops being the limit. The
verdict becomes *precise and drift-robust in this model*, with digital readout cost still
failing as modelled (study 002 below asks whether anything can fix that).

**Held-out validation (the winner's curse).** Every setup in a search is scored on the same
noise seed with 48 trials, and the best of thousands is then reported. That favours setups that
happened to suit that one test, so the winners' scores are biased upwards. Every reported
figure is therefore re-scored on a **held-out panel**: noise seeds the search never used
(101–103) with 200 trials each ([`discovery/validate.py`](src/storagexx/discovery/validate.py);
the scorecard grades on these). The most robust setup barely moves (12.0 → 11.9 bits), but the
setups that win on overall score, which use short 0.5 s windows, drop by about half a bit:
the top setup scores 10.8 bits under drift in the search and 10.4 held out, and the top 10 are
tied within the panel's spread. The verdict is unchanged: drift robustness passes with a wide
margin. But it means continued searching on this run mostly chases noise: the last 320 rounds
gained 0.03, less than the seed-to-seed spread.

**Resonance study** (`python scripts/resonance_study.py`, 150 generations per setting; results
in `site/data/resonance.json` and on the site). Default environment, plus a χ2 resonance 5×
the background at 200 Hz (20 Hz half-width) that can move either way after calibration, on top
of the ±5% overall drift. Each candidate is scored on the worst combination of directions:

| Resonance moves (Hz) | 0 | 1 | 2 | 5 | 10 | 20 |
|---|---|---|---|---|---|---|
| Best bits under drift, calibration only | 5.1 | 5.1 | 5.0 | 5.0 | 4.8 | 4.8 |
| Best bits under drift, with reference | 13.9 | 12.1 | 11.7 | 11.2 | 10.9 | 11.8 |
| Data readout of the most robust setup (Hz) | 204 | 87 | 88 | 80 | 101 | 34 |

The drift criterion passes at every setting. The search's strategy changes with the drift.
When the resonance holds still, it reads out *on* the peak, using the 5× stronger mixing to
reach 13.9 bits. Once the peak can move, even by 1 Hz, it gives that up: both readouts move
well off the peak, within 1–2 Hz of each other. This is a real trade-off: the most sensitive
frequency is also the least stable. A single Lorentzian resonance in a medium whose loss and
response are otherwise ideal is still a simplification; real media have several resonances,
loss and phase matching.

**Several resonances that drift in position, width and strength.** The medium now carries
three resonances (120 Hz at 3×, 200 Hz at 4×, 290 Hz at 2× the background; half-widths 15,
20 and 25 Hz). After calibration each can move, broaden or narrow, and strengthen or weaken.
Severity 1 means up to 5 Hz of movement and ±10% in width and strength. Each candidate is
scored on its worst of six drift corners (all up, all down, four random). Same command, 120
generations per setting:

| Severity | 0 | 0.25 | 0.5 | 1 | 2 |
|---|---|---|---|---|---|
| Best bits under drift, calibration only (held out) | 5.2 | 4.6 | 4.3 | 3.8 | 4.1 |
| Best bits under drift, with reference (search) | 13.3 | 11.5 | 11.3 | 11.4 | 11.0 |
| Best bits under drift, with reference (held out) | 13.1 | 11.2 | 11.1 | 10.9 | 10.6 |
| Data / reference readout of the best setup (Hz) | 114 / 100 | 75 / 76 | 60 / 61 | 50 / 49 | 35 / 34 |

The drift criterion still passes at every severity, with about 11 bits. As drift grows, the
search moves both readouts steadily lower and away from all three peaks, and keeps them
within a hertz of each other.

Each kind of drift on its own (severity 1):

| Only this drifts | Calibration only (held out) | With reference (search → held out) | Best data / reference readout |
|---|---|---|---|
| Width ±10% | 4.9 bits | 13.4 → 11.1 bits | 195 / 205 Hz |
| Strength ±10% | 4.6 bits | 13.1 → 12.9 bits | 200 / 201 Hz |
| Position ±5 Hz | 5.0 bits | 11.6 → 11.5 bits | 39 / 38 Hz |

Held out (`python scripts/validate_resonance.py`), the resonant results drop by 0.1–0.5 bits,
with one exception: **width-only drift falls from 13.4 to 11.1 bits, with a spread of ±1.8
bits across seeds**. Fresh seeds also draw fresh random drift corners, and that setup, which
reads out near the 200 Hz peak, had been tuned to the particular corners the search saw.
Reading out on a peak is fragile; reading out far from all of them (the position-only answer)
holds up.

Width and strength drift scale both readouts almost equally, so a reference next to the data
readout cancels them, even on a peak. Movement is harder. A first 120-round run stalled near
the 200 Hz peak without ever using a reference (5.1 bits). Rerun for 300 rounds with three new
seeds (`python scripts/resonance_study.py --only position --generations 300 --seeds 1 2 3`), two
seeds found reference setups at 8.6 and 8.9 bits, both on the low side of the 200 Hz peak; the
third stalled at 4.9 bits. So position drift can be cancelled, but the search was sensitive to
where it started, and it was not finding the best answer: the combined run at severity 1 had
found a setup at 11.4 bits reading out at 50 Hz, far from every peak.

So the search was **warm-started**: each seed began from the eight most robust distinct setups of
the combined severity runs (`--warm-start`, using `robust_seeds`). All three seeds then agreed:
11.56, 11.64 and 11.50 bits with the reference, against 4.9 bits without, each reading out at
29–41 Hz, well below the lowest peak. The cold runs' 8.9 bits was a local optimum on the side of
a peak. The robust answer to moving resonances is to read out far from all of them, and starting
from setups that survived harder drift finds it reliably.

| Endpoint | Purpose |
|---|---|
| `GET /api/status` | trainer state, current run, best configuration |
| `POST /api/trainer/start` · `/stop` | resume / pause training |
| `GET /api/runs` · `POST /api/runs` | list runs / start a new run with environment and weights |
| `GET /api/generations` · `/api/evaluations` · `/api/pareto` | raw data (`run_id`, `limit`, `order`) |
| `GET /api/feasibility` | criteria, verdict, evidence |
| `GET /api/export.csv` · `/api/export.json` | full run export |

## Study 002: can readout get cheap enough?

The one criterion that fails is readout cost: a digital lock-in spends about one MAC per sample,
~500 per product, against a pass mark of ≤ 10. The search cannot fix it, so study 002 changes
the model instead. It was **preregistered** in [`docs/prereg-002-readout.md`](docs/prereg-002-readout.md)
(model, pass marks and predictions committed before the run; two later fixes listed there
under *Deviations*). Code: [`experiments/exp002_parallel_readout.py`](src/storagexx/experiments/exp002_parallel_readout.py),
run with `python scripts/readout_study.py`; data in `site/data/readout.json`.

**Setup.** K products share one medium (the discovery run's environment, 1 s window, 16-bit
ADC), each on its own pair of carriers, with one shared reference pair for drift. The total
field is held fixed, so more products means weaker carriers. Carriers are chosen so that no
readout bin is hit by any other second- or third-order mixing product. Scores are the worst
product, worst of ±5 % drift, on the held-out panel. Pass: **≤ 10 MACs per product and ≥ 6 bits**;
analog parts are assumed accurate to 0.25 % of full scale.

| Products at once (K) | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| Digital readout, bits | 10.7 | 9.4 | 8.6 | 7.9 | 7.4 | 6.9 | 6.5 | 6.2 |
| Digital, MACs per product | 2,003 | 1,502 | 1,336 | 1,252 | 1,202 | 1,169 | 1,145 | 1,127 |
| Analog readout, 0.1% error, bits | 8.6 | 8.5 | 8.1 | 7.7 | 7.3 | 6.9 | 6.4 | 6.2 |
| Analog readout, 0.25% error, bits | 7.3 | 7.3 | 7.2 | 7.1 | 6.9 | 6.6 | 6.2 | 6.0 |
| Analog readout, 1% error, bits | 5.3 | 5.4 | 5.3 | 5.3 | 5.3 | 5.2 | 5.1 | 5.1 |

**Digital readout fails, as predicted.** Sharing helps only a little: per-product cost falls
from ~2,000 to ~1,100 MACs. Third-order mixing products fill the spectrum, so only 8 or 9
products fit collision-free in one window (about 19 if the medium had no χ3). Even with all 500 bins in use, a shared FFT would cost about 40 MACs per product, so no
digital readout of a sampled waveform can reach 10.

**Analog readout passes, as predicted, if the analog parts are good enough.** Mixing with the
reference and integrating in analog circuitry leaves 2 digital operations per product, and
keeps ≥ 6 bits for up to 8 products at 0.25 % analog error. At 1 % it fails (about 5.3 bits):
analog error alone caps precision at log2(2 / (1.25 σ √12)) bits. The catch is what the MAC
count leaves out: one analog mixer and integrator per product, whose area and power this model
does not price. So the honest verdict is: **the medium can multiply cheaply only if its readout
stays analog, and that analog readout has to be accurate to a fraction of a percent.**

**Exploratory: how much realism costs** (single product, digital readout; no pass marks):

* **Frequency error.** Carriers off from the readout reference by 1 part in 10⁶ cost
  0.2 bits, 1 in 10⁵ costs 2.5, 1 in 10⁴ costs 5.9. Sources and readout must share one clock.
* **Phase noise** (independent random walk per carrier): 0.01 rad/√s costs 1.6 bits, 0.1 rad/√s
  costs 4.9.
* **Weaker nonlinearity.** Each 10× weaker χ2 (χ3 scaled alike) costs 3.3 bits, as expected
  from log2 10. This model's χ2 = 0.2 relative to χ1 is generous; at 100× weaker, 8 bits would
  need a ~4 min window per product, and at 1000× weaker ~15 h, unless the drive can rise.

## Roadmap

See [BLUEPRINT.md §11](BLUEPRINT.md#11-roadmap-first-six-months). Next up:

- Run Experiment 001 through the coupled-mode network (resonant, dispersive medium)
- Compare other encodings: phase, frequency/log, spatial modes (Experiment 01)
- Meep-based 2D FDTD field engine alongside the coupled-mode model
- Price analog readout: mixer and integrator area and power per product (study 002's open cost)
- Shared-clock carrier generation with realistic phase noise, and realistic χ2 magnitudes per material
