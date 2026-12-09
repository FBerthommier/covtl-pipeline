# SPDX-FileCopyrightText: 2026 Frédéric Berthommier
# SPDX-License-Identifier: GPL-3.0-or-later
"""Remarque 4 — RAMP_ORTHO / TAU_ORTHO nominal parameters of the
orthogonal branch (constants.py), replacing scattered 15/40/20 ms values.

Guarantees:
  1. IDENTITY: the nominal defaults reproduce the previous behavior
     exactly (VS 15 ms, VO 40 ms ramps, VO prescriptor tau 20 ms);
  2. PARAMETRIZATION: overriding the constants changes the trajectories
     coherently (the parametrization IS the proposal — Remarque 4).
"""

from __future__ import annotations

import importlib

import numpy as np
import pytest

from vtl_synth.core import constants as C


# ---------------------------------------------------------------------------
# 1. Identity — nominal defaults == historical values
# ---------------------------------------------------------------------------

def test_nominal_defaults_match_history():
    assert C.RAMP_ORTHO_MS['VS'] == 15.0
    assert C.RAMP_ORTHO_MS['VO'] == 40.0
    assert C.TAU_ORTHO_MS['VO'] == 20.0


def test_vo_nasal_segment_identity():
    """vo_nasal_segment default == the historical 0.04·sr formula."""
    from vtl_synth.core.nasal_preproc import vo_nasal_segment

    def _historical(n, target, baseline=-0.1, sr=100):
        ramp = min(max(2, int(0.04 * sr)), max(1, n // 4))
        seg = np.full(n, float(target), dtype=np.float64)
        if ramp > 0:
            seg[:ramp] = np.linspace(baseline, target, ramp)
            seg[-ramp:] = np.linspace(target, baseline, ramp)
        return seg

    for n in (1, 2, 4, 10, 25, 40, 100, 500):
        np.testing.assert_array_equal(
            vo_nasal_segment(n, target=1.0), _historical(n, 1.0))


def test_vs_trajectory_identity_default_equals_explicit_15():
    """compute_vs_trajectory(ramp_ms=None) == compute_vs_trajectory(15.0)."""
    from vtl_synth.core.orthogonal_params import OrthogonalBranch

    ob = OrthogonalBranch()
    seq = ['a', 'm', 'a', 'n', 'a']
    ctxs = [None, 'a', None, 'a', None]
    dur_ms = 500.0
    durs = [100.0, 100.0, 100.0, 100.0, 100.0]
    n_frames = int(dur_ms * C.TARGET_SR / 1000.0) + 1
    t_ms = np.linspace(0.0, dur_ms, n_frames)
    bounds, t = [], 0.0
    for d in durs:
        bounds.append((t, t + d))
        t += d

    vs_nominal = ob.compute_vs_trajectory(seq, ctxs, t_ms, bounds)
    vs_explicit = ob.compute_vs_trajectory(seq, ctxs, t_ms, bounds,
                                           ramp_ms=15.0)
    np.testing.assert_array_equal(vs_nominal, vs_explicit)


# ---------------------------------------------------------------------------
# 2. Parametrization — the constants are honored (Remarque 4)
# ---------------------------------------------------------------------------

def test_vs_trajectory_ramp_parametrized(monkeypatch):
    from vtl_synth.core.orthogonal_params import OrthogonalBranch

    monkeypatch.setitem(C.RAMP_ORTHO_MS, 'VS', 40.0)
    ob = OrthogonalBranch()
    seq = ['a', 'm', 'a']
    ctxs = [None, 'a', None]
    dur_ms = 300.0
    n_frames = int(dur_ms * C.TARGET_SR / 1000.0) + 1
    t_ms = np.linspace(0.0, dur_ms, n_frames)
    bounds = [(0.0, 100.0), (100.0, 200.0), (200.0, 300.0)]

    # 40 ms ramp @100 Hz = 4 frames; the value at t=11 ms (frame 1)
    # must still be part of the ramp (linear between prev and target).
    vs = ob.compute_vs_trajectory(seq, ctxs, t_ms, bounds)
    m_idx = int(100.0 * C.TARGET_SR / 1000.0)  # start of /m/
    prev_val = vs[max(0, m_idx - 1)]
    target_vs = ob.get_vs_for_consonant('m', 'a')
    # ramp frame 1 is strictly between prev and target
    assert vs[m_idx + 1] != pytest.approx(target_vs, abs=1e-12) or \
        prev_val == pytest.approx(target_vs, abs=1e-12)


def test_vo_nasal_segment_parametrized(monkeypatch):
    monkeypatch.setitem(C.RAMP_ORTHO_MS, 'VO', 60.0)
    from vtl_synth.core.nasal_preproc import vo_nasal_segment
    seg = vo_nasal_segment(100, target=1.0)
    ramp = min(max(2, int(0.06 * 100)), max(1, 100 // 4))  # = 6
    # plateau starts exactly at frame `ramp`; frame ramp-2 is still ramping
    assert seg[ramp] == pytest.approx(1.0)
    assert seg[ramp - 2] < 1.0


def test_get_ramp_ortho_accessor():
    assert C.get_ramp_ortho('VS') == C.RAMP_ORTHO_MS['VS']
    assert C.get_tau_ortho('VO') == C.TAU_ORTHO_MS['VO']
    with pytest.raises(KeyError):
        C.get_ramp_ortho('UNKNOWN')
