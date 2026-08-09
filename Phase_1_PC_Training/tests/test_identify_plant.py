"""Tests for M1 — Phase 1 system identification (Linear MPC plant model)."""

import json
from pathlib import Path

import numpy as np
import pytest

from Phase_1_PC_Training.identification.identify_plant import (
    STATE_NAMES,
    INPUT_NAMES,
    collect_excitation_data,
    fit_state_space,
    identify_plant,
    validate_model,
)
from Phase_1_PC_Training.identification.prbs_input import (
    generate_multi_level_prbs,
    generate_prbs,
)


# ---------------------------------------------------------------------------
# PRBS generator
# ---------------------------------------------------------------------------

def test_prbs_length_and_range():
    sig = generate_prbs(n_steps=1000, operating_point=1500.0, amplitude=200.0,
                        period=10, seed=42)
    assert sig.shape == (1000,)
    assert sig.min() == pytest.approx(1300.0)
    assert sig.max() == pytest.approx(1700.0)


def test_prbs_holds_value_for_period():
    sig = generate_prbs(n_steps=100, operating_point=0.0, amplitude=1.0,
                        period=10, seed=0)
    # Within each block of 10 ticks the value should be constant
    for block_start in range(0, 100, 10):
        block = sig[block_start:block_start + 10]
        assert np.all(block == block[0]), f"non-constant block at {block_start}"


def test_prbs_seed_reproducibility():
    a = generate_prbs(n_steps=500, operating_point=1500.0, amplitude=200.0,
                      period=8, seed=123)
    b = generate_prbs(n_steps=500, operating_point=1500.0, amplitude=200.0,
                      period=8, seed=123)
    np.testing.assert_array_equal(a, b)


def test_prbs_invalid_args():
    with pytest.raises(ValueError):
        generate_prbs(n_steps=0, operating_point=0, amplitude=1, period=1)
    with pytest.raises(ValueError):
        generate_prbs(n_steps=10, operating_point=0, amplitude=0, period=1)
    with pytest.raises(ValueError):
        generate_prbs(n_steps=10, operating_point=0, amplitude=1, period=0)


def test_multi_level_prbs_uses_only_provided_levels():
    levels = [1000.0, 1500.0, 2000.0]
    sig = generate_multi_level_prbs(n_steps=300, levels=levels, period=5, seed=7)
    unique = set(np.unique(sig).tolist())
    assert unique.issubset(set(levels))


# ---------------------------------------------------------------------------
# fit_state_space
# ---------------------------------------------------------------------------

def test_fit_recovers_known_linear_system():
    """If data came from x_{k+1} = A_true x_k + B_true u_k with no noise,
    least-squares should recover (A_true, B_true) within tight tolerance."""
    rng = np.random.default_rng(0)
    A_true = np.array([[0.9, 0.05, 0.0],
                       [0.0, 0.8, 0.0],
                       [0.0, 0.01, 0.99]])
    B_true = np.array([[0.1], [0.05], [0.0]])

    N = 2000
    X = rng.standard_normal((3, N))
    U = rng.standard_normal((1, N))
    X_plus = A_true @ X + B_true @ U

    A_hat, B_hat, C, D = fit_state_space(X, U, X_plus)
    np.testing.assert_allclose(A_hat, A_true, atol=1e-8)
    np.testing.assert_allclose(B_hat, B_true, atol=1e-8)
    assert C.shape == (1, 3)
    assert D.shape == (1, 1)
    assert C[0, STATE_NAMES.index("speed_rpm")] == 1.0


def test_validate_model_returns_high_r2_on_perfect_fit():
    rng = np.random.default_rng(1)
    A = np.array([[0.9, 0.0, 0.0],
                  [0.0, 0.8, 0.0],
                  [0.0, 0.0, 0.99]])
    B = np.array([[0.1], [0.0], [0.0]])
    X = rng.standard_normal((3, 500))
    U = rng.standard_normal((1, 500))
    X_plus = A @ X + B @ U
    metrics = validate_model(A, B, X, U, X_plus)
    for state, r2 in metrics["r2_per_state"].items():
        assert r2 > 0.999, f"{state} R² too low for noiseless data: {r2}"


# ---------------------------------------------------------------------------
# collect_excitation_data (uses ServoConveyorSim)
# ---------------------------------------------------------------------------

def test_collect_excitation_data_shapes():
    X, U, X_plus, signal, x_eq, u_eq = collect_excitation_data(
        operating_point=1500.0,
        amplitude=200.0,
        period=8,
        n_steps=500,
        seed=0,
    )
    assert X.shape == (2, 500)   # [speed_rpm, current_lp15_a] since 2026-08-04
    assert U.shape == (1, 500)
    assert X_plus.shape == (2, 500)
    assert signal.shape == (500,)
    assert x_eq.shape == (2,)
    assert u_eq.shape == (1,)


# ---------------------------------------------------------------------------
# Acceptance gate: end-to-end identification
# ---------------------------------------------------------------------------

def test_identify_plant_speed_r2_above_threshold(tmp_path):
    """M1 acceptance gate: validation R² for speed_rpm must be ≥ 0.95."""
    out = tmp_path / "plant_model_ss.npz"
    rep = tmp_path / "plant_id_report.md"
    result = identify_plant(
        output_path=out,
        report_path=rep,
        operating_point=1500.0,
        amplitude=150.0,         # small-signal → near-linear regime
        period=8,
        n_steps=3000,
        seed=0,
    )
    assert result["r2_per_state"]["speed_rpm"] >= 0.95, (
        f"speed_rpm R² below acceptance gate: {result['r2_per_state']}"
    )
    assert out.exists()
    assert rep.exists()


def test_identify_plant_npz_contents(tmp_path):
    out = tmp_path / "plant_model_ss.npz"
    rep = tmp_path / "plant_id_report.md"
    identify_plant(
        output_path=out,
        report_path=rep,
        operating_point=1500.0,
        amplitude=100.0,
        period=8,
        n_steps=1500,
        seed=0,
    )
    data = np.load(out, allow_pickle=False)
    assert data["A"].shape == (2, 2)
    assert data["B"].shape == (2, 1)
    assert data["C"].shape == (1, 2)
    assert data["D"].shape == (1, 1)
    assert data["x_eq"].shape == (2,)
    assert data["u_eq"].shape == (1,)
    assert float(data["dt"]) == pytest.approx(0.1)
    meta = json.loads(str(data["identification_metadata"]))
    assert meta["state_names"] == STATE_NAMES
    assert meta["input_names"] == INPUT_NAMES
    assert "metrics_val" in meta
    assert "discrete_pole_time_constants_s" in meta


def test_identify_plant_report_mentions_threshold(tmp_path):
    out = tmp_path / "plant_model_ss.npz"
    rep = tmp_path / "plant_id_report.md"
    identify_plant(output_path=out, report_path=rep,
                   operating_point=1500.0, amplitude=100.0,
                   period=8, n_steps=1500, seed=0)
    text = rep.read_text()
    assert "Acceptance gate" in text
    assert "speed_rpm" in text
    assert "operating point" in text.lower()
