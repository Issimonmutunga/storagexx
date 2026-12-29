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
