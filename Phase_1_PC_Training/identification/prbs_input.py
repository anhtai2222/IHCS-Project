"""Pseudo-Random Binary Sequence (PRBS) excitation signal generator.

Used by ``identify_plant`` to excite the simulation plant across the operating
range so that the resulting (state, input, next_state) tuples carry enough
information to identify a linear state-space model via least-squares.

The generated signal toggles between ``operating_point - amplitude`` and
``operating_point + amplitude``, holding each value for ``period`` simulation
steps. The amplitude must be small enough that the plant stays in its
near-linear regime (see M1 warnings in AGENT_HANDOFF).
"""

from __future__ import annotations

import numpy as np


def generate_prbs(
    n_steps: int,
    operating_point: float,
    amplitude: float,
    period: int,
    seed: int | None = 0,
) -> np.ndarray:
    """Return a length-``n_steps`` PRBS sequence of setpoint commands.

    Parameters
    ----------
    n_steps:
        Number of simulation ticks to produce.
    operating_point:
        Setpoint value the PRBS is centred on (e.g. 1500.0 RPM).
    amplitude:
        Magnitude of the binary excitation (e.g. 200.0 RPM). The signal toggles
        between ``operating_point - amplitude`` and ``operating_point + amplitude``.
    period:
        Number of consecutive ticks each value is held before the next coin
        flip. Should be at least ~3x the dominant plant time constant so the
        plant has time to respond — but not so long that the dataset becomes
        dominated by steady-state.
    seed:
        RNG seed for reproducibility. ``None`` for non-deterministic.

    Returns
    -------
    np.ndarray
        Shape ``(n_steps,)``, dtype ``float32``.

    Notes
    -----
    The PRBS is symmetric around ``operating_point`` so the identified linear
    model captures bidirectional response (acceleration and deceleration).
    """
    if n_steps <= 0:
        raise ValueError(f"n_steps must be positive, got {n_steps}")
    if period <= 0:
        raise ValueError(f"period must be positive, got {period}")
    if amplitude <= 0:
        raise ValueError(f"amplitude must be positive, got {amplitude}")

    rng = np.random.default_rng(seed)
    n_blocks = int(np.ceil(n_steps / period))
    block_signs = rng.choice([-1.0, 1.0], size=n_blocks).astype(np.float32)

    signal = np.repeat(block_signs, period)[:n_steps]
    signal = operating_point + amplitude * signal
    return signal.astype(np.float32)


def generate_multi_level_prbs(
    n_steps: int,
    levels: list[float],
    period: int,
    seed: int | None = 0,
) -> np.ndarray:
    """Return a length-``n_steps`` random-level excitation across ``levels``.

    Useful when the plant has noticeable non-linearity and a single
    operating-point PRBS leaves part of the state space unexplored. Each block
    of ``period`` steps holds a value uniformly drawn from ``levels``.
    """
    if n_steps <= 0:
        raise ValueError(f"n_steps must be positive, got {n_steps}")
    if period <= 0:
        raise ValueError(f"period must be positive, got {period}")
    if not levels:
        raise ValueError("levels must be a non-empty list")

    rng = np.random.default_rng(seed)
    n_blocks = int(np.ceil(n_steps / period))
    block_values = rng.choice(np.asarray(levels, dtype=np.float32), size=n_blocks)
    signal = np.repeat(block_values, period)[:n_steps]
    return signal.astype(np.float32)
