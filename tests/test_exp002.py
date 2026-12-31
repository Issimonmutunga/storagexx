"""Experiment 002: parallel readout model."""

import numpy as np

from storagexx.experiments.exp002_parallel_readout import (
    Config,
    allocate,
    allocation_ok,
    digital_cost,
    run,
    worst_bits,
)


def test_allocation_rejects_collisions():
    # 100 + 130 = 230 = 2 * 115: a second-order product of the reference carrier hits the bin.
    assert not allocation_ok([100, 130, 115, 50])
    assert not allocation_ok([100, 100, 40, 70])  # carriers must be distinct
    c = allocate(3, np.random.default_rng(0))
    assert c is not None and len(c) == 8 and allocation_ok(c)


def test_single_product_matches_the_noise_floor():
    cfg = Config(tuple(allocate(1, np.random.default_rng(0))), n_trials=60)
    assert 9.5 < worst_bits(cfg) < 12


def test_out_of_band_products_do_not_alias():
    # Without the anti-aliasing filter K = 4 collapsed to ~1.6 bits.
    cfg = Config(tuple(allocate(4, np.random.default_rng(1))), n_trials=40)
    assert worst_bits(cfg) > 6


def test_analog_error_caps_precision():
    cfg = Config(tuple(allocate(1, np.random.default_rng(0))), n_trials=200, readout="analog",
                 analog_error=0.01)
    cap = np.log2(2 / (1.25 * 0.01 * np.sqrt(12)))
    assert abs(run(cfg)[0] - cap) < 0.4


def test_digital_cost_never_reaches_ten():
    assert all(digital_cost(k, 1000) > 10 for k in (1, 10, 100, 500))
