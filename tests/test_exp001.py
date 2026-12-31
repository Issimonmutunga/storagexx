from dataclasses import replace

import numpy as np
import pytest

from storagexx.experiments.exp001_multiplication import (
    Exp001Config,
    main,
    make_decoder,
    measure,
    run,
)
from storagexx.interpretation import AmplitudeEncoding, LockInDecoder, error_stats, is_linear
from storagexx.physics import add_noise, quantise

BASE = Exp001Config(n_trials=60, seed=1)


# --- measurement model -------------------------------------------------------------------


def test_quantise_bounds_and_resolution():
    x = np.linspace(-2, 2, 1001)
    q = quantise(x, bits=3, full_scale=1.0)
    assert q.min() >= -1 and q.max() <= 1
    assert len(np.unique(q)) == 8
    inside = np.abs(x) < 1
    assert np.max(np.abs(q[inside] - x[inside])) <= 2 / 8 / 2 + 1e-12


def test_zero_noise_is_identity():
    x = np.arange(5.0)
    np.testing.assert_array_equal(add_noise(x, 0.0, np.random.default_rng(0)), x)


# --- encoding / decoding -----------------------------------------------------------------


def test_default_carriers_have_no_mixing_collisions():
    assert AmplitudeEncoding(30.0, 42.0).collisions() == []


def test_collision_detector_flags_harmonic_carriers():
    assert (3, 0) in AmplitudeEncoding(30.0, 60.0).collisions()


def test_decoder_rejects_non_integer_cycle_window():
    with pytest.raises(ValueError):
        LockInDecoder(frequency=72.5, dt=1e-3, n_samples=1001)


def test_decoder_is_linear():
    dec = make_decoder(BASE, np.random.default_rng(0))
    assert is_linear(dec.decode, BASE.n_samples, np.random.default_rng(0))


def test_error_stats_exact():
    s = error_stats([1.0, 2.0], [1.0, 2.0], full_range=2.0)
    assert s.rmse == 0 and s.effective_bits == float("inf")


# --- the experiment ----------------------------------------------------------------------


def test_noise_free_chi2_medium_multiplies():
    res = run(BASE)
    assert res.stats.rmse < 1e-9
    assert res.stats.max_abs < 1e-9


def test_signed_inputs_give_signed_products():
    cfg = BASE
    dec = make_decoder(cfg, np.random.default_rng(0))
    rng = np.random.default_rng(0)
    for a, b in [(0.5, -0.4), (-0.7, -0.3), (-0.9, 0.2), (0.0, 0.8)]:
        assert dec.decode(measure(a, b, cfg, rng)) == pytest.approx(a * b, abs=1e-9)


def test_null_control_linear_medium_cannot_multiply():
    """Same encoder and decoder, no chi2: the product must NOT come out."""
    cfg = replace(BASE, chi=(1.0, 0.0, 0.0))
    rng = np.random.default_rng(0)
    raw = LockInDecoder(cfg.encoding.sum_frequency, cfg.dt, cfg.n_samples)
    for a, b in [(0.9, 0.8), (-0.5, 0.7)]:
        assert abs(raw.raw(measure(a, b, cfg, rng))) < 1e-9
    res = run(cfg)
    # Decoding to zero means the error equals the product itself (RMS ~ 1/3 for U(-1,1)^2).
    assert res.calibration_scale == 0.0
    assert res.stats.rmse == pytest.approx(1 / 3, rel=0.2)


def test_noise_rmse_matches_lock_in_prediction():
    res = run(replace(BASE, noise_std=0.1, n_trials=400))
    assert res.stats.rmse == pytest.approx(res.predicted_noise_rmse, rel=0.15)


def test_longer_window_averages_down_noise():
    short = run(replace(BASE, noise_std=0.1, duration=0.25))
    long = run(replace(BASE, noise_std=0.1, duration=4.0))
    assert long.stats.rmse < short.stats.rmse / 2.5  # ideal factor is 4


def test_more_adc_bits_reduce_error():
    coarse = run(replace(BASE, adc_bits=4, noise_std=1e-3))
    fine = run(replace(BASE, adc_bits=12, noise_std=1e-3))
    assert fine.stats.rmse < coarse.stats.rmse


def test_chi2_drift_after_calibration_scales_output():
    nominal = BASE.chi
    res = run(replace(BASE, chi=(0.0, 1.1, 0.0), calibration_chi=nominal))
    # Uncorrected 10% gain error: error = 0.1 * a*b, RMS(a*b) = 1/3 for U(-1,1).
    assert res.stats.rmse == pytest.approx(0.1 / 3, rel=0.25)


def test_chi3_harmless_without_collision_but_corrupts_with_one():
    clean = run(replace(BASE, chi=(0.0, 1.0, 0.5)))
    collided = run(replace(BASE, chi=(0.0, 1.0, 0.5), f1=30.0, f2=60.0))
    assert clean.stats.rmse < 1e-9
    assert collided.stats.rmse > 0.01


def test_cli_writes_json(tmp_path, capsys):
    assert main(["--trials", "5", "--out", str(tmp_path)]) == 0
    assert list(tmp_path.glob("exp001-*.json"))
    assert "null_control_linear_medium" in capsys.readouterr().out


# --- reference channel -------------------------------------------------------------------

from storagexx.experiments.exp001_multiplication import REFERENCE  # noqa: E402


def test_reference_carriers_are_collision_free_and_flagged_when_not():
    assert AmplitudeEncoding(30.0, 42.0, 47.0, 59.0).collisions() == []
    assert AmplitudeEncoding(30.0, 42.0, 50.0, 61.0).collisions()  # 2*61 - 50 = 72


def test_reference_rejects_shared_readout_frequency():
    with pytest.raises(ValueError):
        AmplitudeEncoding(30.0, 42.0, 15.0, 57.0)  # 15 + 57 = 72 = 30 + 42


@pytest.mark.parametrize("drift", [-0.2, 0.05, 0.2])
def test_reference_channel_cancels_chi2_drift(drift):
    nominal = BASE.chi
    drifted = (0.0, nominal[1] * (1 + drift), 0.0)
    without = run(replace(BASE, chi=drifted, calibration_chi=nominal))
    with_ref = run(replace(BASE, chi=drifted, calibration_chi=nominal, **REFERENCE))
    assert without.stats.rmse > 0.01
    assert with_ref.stats.rmse < 1e-9


def test_reference_null_control_still_fails_without_chi2():
    res = run(replace(BASE, chi=(1.0, 0.0, 0.0), **REFERENCE))
    assert res.stats.rmse == pytest.approx(1 / 3, rel=0.2)


def test_reference_data_path_is_linear():
    dec = make_decoder(replace(BASE, **REFERENCE), np.random.default_rng(0))
    assert is_linear(dec.data.raw, BASE.n_samples, np.random.default_rng(0))
    assert dec.multiply_accumulates == 2 * BASE.n_samples + 2


def test_reference_noise_close_to_prediction():
    cfg = replace(BASE, noise_std=0.05, n_trials=400, **REFERENCE)
    res = run(cfg)
    # Reference noise adds a little on top of the data-channel prediction.
    assert res.predicted_noise_rmse <= res.stats.rmse < 1.5 * res.predicted_noise_rmse


# --- resonant (dispersive) chi2 ------------------------------------------------------------

from storagexx.experiments.exp001_multiplication import (  # noqa: E402
    MULTI_RESONANCE,
    NEAR_REFERENCE,
    RESONANCE,
    predicted_error,
    shift_drift,
)

CLEAN = replace(BASE, noise_std=0.0, adc_bits=None)


def test_quadratic_response_matches_square_without_dispersion():
    from storagexx.physics import Mode, field, quadratic_response

    t = np.arange(0, 1, 1e-3)
    modes = [Mode(30, 0.7, 0.2), Mode(42, -0.4), Mode(47, 1.0, 1.1), Mode(59, 0.3)]
    assert np.allclose(quadratic_response(modes, t), field(modes, t) ** 2, atol=1e-12)


def test_quadratic_response_applies_complex_gain_per_product():
    from storagexx.physics import Mode, quadratic_response

    t = np.arange(0, 1, 1e-3)
    out = quadratic_response([Mode(30, 1.0), Mode(42, 1.0)], t, lambda f: 1j if f == 72 else 0)
    # Only the sum term survives, shifted by +90 degrees: cos(x + pi/2) = -sin(x).
    assert np.allclose(out, -np.sin(2 * np.pi * 72 * t), atol=1e-12)


def test_uniform_drift_in_resonance_model_matches_chi2_scaling():
    a = run(replace(BASE, chi2_drift=0.05))
    b = run(replace(BASE, chi=(0.0, BASE.chi[1] * 1.05, 0.0), calibration_chi=BASE.chi))
    assert a.stats.rmse == pytest.approx(b.stats.rmse, rel=1e-6)


def test_static_resonance_is_calibrated_out():
    assert run(replace(CLEAN, **RESONANCE)).stats.rmse < 1e-9
    assert run(replace(CLEAN, **RESONANCE, **REFERENCE)).stats.rmse < 1e-9


def test_reference_still_cancels_uniform_drift_in_resonant_medium():
    assert run(replace(CLEAN, chi2_drift=0.05, **RESONANCE, **REFERENCE)).stats.rmse < 1e-9


@pytest.mark.parametrize("ref", [None, (47.0, 59.0), (5.0, 155.0)])
def test_resonance_shift_error_matches_prediction(ref):
    extra = {} if ref is None else {"ref_f1": ref[0], "ref_f2": ref[1]}
    cfg = replace(CLEAN, res_drift=shift_drift(5.0), **RESONANCE, **extra)
    rel = run(cfg).stats.max_abs / BASE.input_range**2
    assert rel == pytest.approx(abs(predicted_error(cfg)), rel=0.15)


def test_reference_near_resonance_is_worse_than_none():
    def bits(**kw):
        return run(replace(CLEAN, res_drift=shift_drift(5.0), **RESONANCE, **kw)).stats.effective_bits

    near_data = bits(ref_f1=5.0, ref_f2=68.0)  # readout 73 Hz, 1 Hz from data, far from peak
    plain = bits()
    near_peak = bits(ref_f1=5.0, ref_f2=155.0)  # readout 160 Hz, on the resonance flank
    assert near_data > plain + 4
    assert plain > near_peak + 2


def test_calibration_ignores_post_calibration_drift():
    res = run(replace(BASE, chi2_drift=0.05, res_drift=shift_drift(5.0), **RESONANCE))
    assert res.calibration_scale == pytest.approx(run(replace(BASE, **RESONANCE)).calibration_scale)


@pytest.mark.parametrize("drift", [(0.0, 0.1, 0.0), (0.0, 0.0, 0.1), (3.0, -0.1, 0.1)])
def test_multi_resonance_drift_matches_prediction(drift):
    cfg = replace(CLEAN, res_drift=(drift,) * 3, **MULTI_RESONANCE, **NEAR_REFERENCE)
    plain = replace(cfg, ref_f1=None, ref_f2=None)
    for c in (cfg, plain):
        rel = run(c).stats.max_abs / BASE.input_range**2
        assert rel == pytest.approx(abs(predicted_error(c)), rel=0.15)


def test_width_and_strength_drift_reach_far_from_peaks():
    # Data at 72 Hz is 3 half-widths below the 120 Hz resonance, yet tail changes matter.
    for drift in [(0.0, 0.1, 0.0), (0.0, 0.0, 0.1)]:
        plain = run(replace(CLEAN, res_drift=(drift,) * 3, **MULTI_RESONANCE))
        near = run(replace(CLEAN, res_drift=(drift,) * 3, **MULTI_RESONANCE, **NEAR_REFERENCE))
        assert plain.stats.effective_bits < 7
        assert near.stats.effective_bits > plain.stats.effective_bits + 4


def test_static_multi_resonance_is_calibrated_out():
    assert run(replace(CLEAN, **MULTI_RESONANCE)).stats.rmse < 1e-9
    assert run(replace(CLEAN, **MULTI_RESONANCE, **NEAR_REFERENCE)).stats.rmse < 1e-9


def test_missing_drift_entries_mean_no_drift():
    cfg = replace(CLEAN, res_drift=((5.0, 0.0, 0.0),), **MULTI_RESONANCE)
    explicit = replace(cfg, res_drift=((5.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)))
    for f in (73.0, 120.0, 290.0):
        assert cfg.chi2_gain(f) == explicit.chi2_gain(f)
    assert abs(cfg.chi2_gain(120.0) / cfg.chi2_gain(120.0, drifted=False) - 1) > 0.01
