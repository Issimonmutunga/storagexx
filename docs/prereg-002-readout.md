# Preregistration 002: can readout get cheap enough?

Written and committed **before** the study below was run. The pass marks here are fixed; the
results go in the README with a link back to this file. If the analysis has to change after
seeing data, the change is listed under *Deviations* at the end, with the reason.

## The question

Experiment 001 and the discovery search pass six of seven feasibility criteria. The one that
fails is **readout cost**: decoding one product with a digital lock-in costs about one
multiply-accumulate (MAC) per sample, ~500 MACs at best, against a pass mark of **≤ 10 MACs per
product** (a digital multiply is 1). The search cannot fix this, because the cost is set by
how the readout is modelled, not by any searched setting.

Two ways out have been proposed:

1. **Shared (parallel) readout.** Run *K* products in the same medium at once, each on its own
   carriers, and read all of them out together, so the readout cost is split *K* ways.
2. **Analog readout.** Do the lock-in (mix with the reference and integrate) in analog
   circuitry, and digitise one number per product.

Study 002 asks whether either reaches **≤ 10 MACs per product while keeping ≥ 6 bits through
drift** (the drift pass mark), with scores taken on held-out noise.

## Model (fixed in advance)

* **Medium and noise**: the reference environment of the discovery run: `chi = (1, 0.2,
  0.05)`, detector noise 0.02 per sample, χ2 drift ±5 % after calibration, 16-bit ADC. Flat
  medium (no resonances).
* **Window**: 1 s at `dt = 1e-3`, so N = 1000 samples; all carriers on whole hertz in
  [5, 495] Hz, so every readout bin is orthogonal over the window.
* **K products**: 2K data carriers plus **one shared reference pair** (the reference tracks a
  drift that is common to all products, so one pair serves all of them).
* **Total field held fixed**: the sum of all carrier amplitudes stays at the single-product
  best setup's value (2 × 4.0 + 2 × 3.4 = 14.8). More products means weaker carriers each:
  a medium cannot be driven arbitrarily hard. Each data input ranges over ±r, with r set by
  that budget, and the reference amplitude is fixed at the same r.
* **Carrier allocation**: carriers are chosen (randomised greedy search) so that no wanted
  readout bin `f_a + f_b` is hit by any other second- or third-order mixing product of *any*
  carriers in the field, nor by a carrier itself. *K* is raised until no such allocation is
  found.
* **Scoring**: effective bits `log2(range / (rmse √12))` per product, the **worst product**
  counts, worst over drift +5 % / −5 %, scored on the held-out panel (seeds 101–103 × 200
  trials).

### Cost per product

* **Per-product lock-in**: N + 1 MACs, plus the shared reference lock-in (N + 1)/K, plus one
  divide.
* **Shared FFT**: a real FFT of N samples, counted as 2 N log2 N real MACs (≈ N/2 · log2(N/2)
  complex multiplies at 4 real MACs each, rounded up), shared by K products, plus a scale and
  a divide per product.
* Digital cost = the cheaper of the two.
* **Analog readout**: 2 digital operations per product (scale and divide). The lock-in itself
  happens in analog parts, whose cost (area, power) is **not** counted in MACs; this study
  only checks precision. Analog error is modelled as additive noise of σ_a × full scale on each
  demodulated output, and the output is digitised once by the 16-bit ADC.

## Pass marks

* **Readout criterion passes** if some configuration reaches **≤ 10 MACs per product** and
  **≥ 6 bits** (worst product, through drift, held out).
* For analog readout, the assumed analog error is **σ_a = 0.25 % of full scale**, between what
  precision analog multipliers (~0.1 %) and general-purpose ones (~1–2 %) typically specify.
  Results at 0.1 % and 1 % are also reported, but the verdict uses 0.25 %.

## Predictions (stated now, so they can be wrong)

* **H1 (digital).** No digital configuration passes. Per-product cost falls as ~2 N log2 N / K,
  so ≤ 10 MACs needs K ≳ 2000 products in a 1000-sample window, more than the N/2 = 500 bins
  that exist. Collision-free allocations should cap K far lower (sum-free carrier sets grow
  roughly like √N), and the fixed field budget weakens each product as ~1/K², so precision
  should fall below 6 bits well before cost approaches 10.
* **H2 (analog).** Analog error alone caps precision at log2(1 / (σ_a √12)) bits: 4.9 bits at
  1 %, 6.9 bits at 0.25 %, 8.2 bits at 0.1 %. So analog readout should pass at 0.25 % for small
  K, and fail at 1 %.

## Exploratory (no pass marks)

Reported for context, not graded:

* **Phase noise and frequency error** of the carriers relative to the readout reference.
* **Weak χ2**: real χ2 materials mix far more weakly, relative to their linear response, than
  this model's χ2 = 0.2. Precision is reported as χ2 is lowered by orders of magnitude.

## Deviations

Made after the first run, before the results were written up:

1. **Anti-aliasing filter added.** The first run sampled the medium's response at the ADC rate
   (1 kHz) with no filter. Third-order products reach ~1.5 kHz, so they aliased onto the readout
   bins and precision collapsed to ~1.6 bits from K = 4 for both readouts alike, an artefact
   of the simulation rather than of the physics: a real detector filters before its ADC. The
   medium is now computed at 4 kHz; digital readout puts an ideal low-pass filter (500 Hz)
   before the ADC, and analog readout integrates the full response. The model, pass marks and
   scoring are otherwise unchanged.
2. **Analog full scale made explicit.** "Full scale" of an analog output is 1.25 × the largest
   product magnitude (headroom for drift and noise). With that definition the cap in H2 is
   log2(2 / (1.25 σ_a √12)) bits: 5.5 at 1 %, 7.5 at 0.25 %, 8.8 at 0.1 %, slightly above the
   figures stated in H2, which assumed full scale equal to the full product range.
