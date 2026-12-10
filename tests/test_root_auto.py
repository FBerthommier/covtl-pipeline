# SPDX-FileCopyrightText: 2026 covtl-pipeline contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# -*- coding: utf-8 -*-
"""Tests of the effective tongue-root trace (fix 2026-12-08).

Guarantees under test — all derived from the « audit TRX/TRY »
(2026-12-08, see docs/SPEAKERS.md §Racine de langue):

  1. root_config() reads <root automatic_calc .../> of every registered
     speaker file (jd3/s1/s2: ON with jd3 slopes; m01: OFF with its own
     slopes; w02: OFF with jd3 slopes).
  2. effective_root_tract() never modifies its input, never raises, and
     degrades to the legacy flat zeros when the values cannot be
     trusted (auto-OFF speaker, no wheel, wheel/registry mismatch).
  3. With VTL available and an auto-ON ACTIVE speaker, the injected
     columns are the effective post-auto root positions, and the input
     root is IGNORED by the DLL (input-independence — the semantic
     guarantee behind replay neutrality).
  4. Replay neutrality (the core non-regression of the fix): the
     synthesized audio of the zeros-trace and of the effective-trace
     are bit-identical.
  5. The ASSEMBLED arrays (audio path + regression baselines) keep
     TRX = TRY = 0 — only the WRITTEN file changes.
"""
from pathlib import Path

import numpy as np
import pytest

from vtl_synth.core import root_auto
from vtl_synth.core.root_auto import (
    effective_root_tract, root_config, try_formula_series,
    STATUS_APPLIED, STATUS_OFF, STATUS_NO_CONFIG, STATUS_NO_WHEEL,
    STATUS_MISMATCH,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
SPEAKERS = REPO_ROOT / 'vtl_synth' / 'data' / 'speakers'

EXPECTED_ROOTS = {
    # speaker: (automatic_calc, trx_slope, trx_intercept,
    #           try_slope, try_intercept)
    'jd3': (True, 0.938, -5.11, 0.831, -3.03),
    's1': (True, 0.938, -5.11, 0.831, -3.03),
    's2': (True, 0.938, -5.11, 0.831, -3.03),
    'm01': (False, 1.23, -7.55, 1.18, -8.11),
    'w02': (False, 0.938, -5.11, 0.831, -3.03),
}


def _frames(n=6):
    """Synthetic assembled frames: TRX/TRY=0, moving tongue body."""
    tract = np.zeros((n, 19))
    tract[:, 8] = np.linspace(-0.5, 3.5, n)      # TCX
    tract[:, 9] = -1.4                            # TCY
    tract[:, 0], tract[:, 1] = 0.5, -4.5           # HX, HY
    tract[:, 12] = 2.0                            # TBX
    return tract


# ===========================================================================
# 1. Parsing (offline)
# ===========================================================================

@pytest.mark.parametrize('name,expected', sorted(EXPECTED_ROOTS.items()))
def test_root_config_per_speaker(name, expected):
    cfg = root_config(str(SPEAKERS / f'{name}.speaker'))
    assert cfg is not None
    auto, txs, txi, tys, tyi = expected
    assert cfg['automatic_calc'] is auto
    assert cfg['trx_slope'] == pytest.approx(txs)
    assert cfg['trx_intercept'] == pytest.approx(txi)
    assert cfg['try_slope'] == pytest.approx(tys)
    assert cfg['try_intercept'] == pytest.approx(tyi)


def test_root_config_missing_file():
    assert root_config(str(SPEAKERS / 'inexistant.speaker')) is None


def test_try_formula_series():
    cfg = EXPECTED_ROOTS['jd3']
    tract = _frames()
    expected = 0.831 * tract[:, 8] - 3.03
    assert np.allclose(try_formula_series(tract, {
        'try_slope': cfg[3], 'try_intercept': cfg[4]}), expected)


# ===========================================================================
# 2. Degradation paths (offline — no VTL call must happen)
# ===========================================================================

def test_effective_root_auto_off_unchanged(monkeypatch):
    """m01/w02 (auto OFF): the input array is returned as-is, zeros."""
    cfg_m01 = root_config(str(SPEAKERS / 'm01.speaker'))
    assert cfg_m01['automatic_calc'] is False
    monkeypatch.setattr(root_auto, 'root_config',
                        lambda speaker_file=None: cfg_m01)
    tract = _frames()
    out, status = effective_root_tract(tract)
    assert status == STATUS_OFF
    assert out is tract                       # no copy: nothing to write


def test_effective_root_no_wheel(monkeypatch):
    """Auto-ON speaker but the VTL wheel is unavailable -> legacy zeros."""
    import vtl_synth.core.synth as synth_mod
    monkeypatch.setattr(root_auto, 'root_config',
                        lambda speaker_file=None: {
                            'speaker_file': str(SPEAKERS / 'jd3.speaker'),
                            'automatic_calc': True,
                            'trx_slope': 0.938, 'trx_intercept': -5.11,
                            'try_slope': 0.831, 'try_intercept': -3.03})
    monkeypatch.setattr(synth_mod, 'is_vtl_available', lambda: False)
    tract = _frames()
    out, status = effective_root_tract(tract)
    assert status == STATUS_NO_WHEEL
    assert out is tract
    assert np.all(out[:, 14] == 0.0) and np.all(out[:, 15] == 0.0)


def test_effective_root_wheel_mismatch(monkeypatch):
    """Auto-ON speaker, wheel alive but loaded with ANOTHER speaker file
    (interrupted install_speaker.py) -> legacy zeros, never wrong values."""
    import vtl_synth.core.synth as synth_mod
    monkeypatch.setattr(root_auto, 'root_config',
                        lambda speaker_file=None: {
                            'speaker_file': str(SPEAKERS / 'jd3.speaker'),
                            'automatic_calc': True,
                            'trx_slope': 0.938, 'trx_intercept': -5.11,
                            'try_slope': 0.831, 'try_intercept': -3.03})
    monkeypatch.setattr(synth_mod, 'is_vtl_available', lambda: True)
    monkeypatch.setattr(root_auto, '_wheel_matches_active',
                        lambda config: False)
    tract = _frames()
    out, status = effective_root_tract(tract)
    assert status == STATUS_MISMATCH
    assert out is tract


def test_effective_root_no_config(monkeypatch):
    monkeypatch.setattr(root_auto, 'root_config', lambda speaker_file=None: None)
    tract = _frames()
    out, status = effective_root_tract(tract)
    assert status == STATUS_NO_CONFIG
    assert out is tract


# ===========================================================================
# 3. Live VTL paths (require the wheel; the ACTIVE speaker decides)
# ===========================================================================

def _vl_available():
    try:
        from vtl_synth.core.synth import is_vtl_available
        return is_vtl_available()
    except Exception:
        return False


def _active_auto_on():
    cfg = root_config()
    return bool(cfg and cfg['automatic_calc'])


def _wheel_aligned():
    """True when the wheel's loaded .speaker is the registry's active one.

    The STATUS_APPLIED assertions below require root_auto's trust
    precondition — it otherwise degrades to the legacy zeros. A fresh
    CI runner uses the stock wheel resource unless install_speaker.py
    has been run (the maintainer machine is always aligned)."""
    try:
        from vtl_synth.core.root_auto import _wheel_matches_active
        return _wheel_matches_active(root_config())
    except Exception:
        return False


pytestmark_vtl = pytest.mark.skipif(
    not _vl_available() or not _wheel_aligned(),
    reason='vocaltractlab-cython indisponible, ou roue non alignée sur '
           "le locuteur actif du registre (aligner : python "
           'install_speaker.py)')


@pytestmark_vtl
class TestEffectiveRootVtl:
    def test_active_auto_on_applies_effective_columns(self):
        if not _active_auto_on():
            pytest.skip('locuteur actif a la racine auto OFF (m01/w02)')
        tract = _frames()
        out, status = effective_root_tract(tract)
        assert status == STATUS_APPLIED
        assert out is not tract                       # a copy was written
        assert np.all(tract[:, 14] == 0.0) and np.all(tract[:, 15] == 0.0)
        # Effective root actually moves with the tongue body
        assert np.ptp(out[:, 14]) > 0.1
        assert np.ptp(out[:, 15]) > 0.1
        # Within the VTL parameter bounds
        from vtl_synth.core.synth import get_tract_param_info
        info = {p['name']: p for p in get_tract_param_info()}
        assert (out[:, 14] >= info['TRX']['min']).all()
        assert (out[:, 14] <= info['TRX']['max']).all()
        assert (out[:, 15] >= info['TRY']['min']).all()
        assert (out[:, 15] <= info['TRY']['max']).all()

    def test_input_root_ignored_under_auto_on(self):
        """Semantic core: under automatic_calc=1 the DLL overrides the
        input root — two different input TRX/TRY give the SAME effective
        values (this is why writing them in the trace is neutral)."""
        if not _active_auto_on():
            pytest.skip('locuteur actif a la racine auto OFF (m01/w02)')
        a = _frames()
        b = a.copy()
        b[:, 14] = -2.0
        b[:, 15] = -2.0
        out_a, st_a = effective_root_tract(a)
        out_b, st_b = effective_root_tract(b)
        assert st_a == STATUS_APPLIED == st_b
        assert np.allclose(out_a[:, 14], out_b[:, 14], atol=1e-9)
        assert np.allclose(out_a[:, 15], out_b[:, 15], atol=1e-9)


@pytestmark_vtl
def test_replay_audio_bit_identical():
    """Non-regression core of the fix: synthesizing the zeros trace and
    the effective trace produces the SAME audio (the DLL recomputes the
    root of an auto-ON speaker; input roots are ignored)."""
    if not _active_auto_on():
        pytest.skip('locuteur actif a la racine auto OFF (m01/w02)')
    from vocaltractlab_cython import synth_block, get_constants

    tract = _frames(8)
    eff, status = effective_root_tract(tract)
    assert status == STATUS_APPLIED
    glottis = np.tile([100.0, 400.0, 0.5, 0.5, 0.05, 0.2, 1.0, 0.0,
                       0.0, 0.0, 0.0], (8, 1))
    state_samples = int(get_constants()['n_samples_per_state'])
    audio_zeros = synth_block(tract.astype(np.float64), glottis,
                              state_samples=state_samples)
    audio_eff = synth_block(eff.astype(np.float64), glottis,
                            state_samples=state_samples)
    assert audio_zeros.shape == audio_eff.shape
    assert np.array_equal(audio_zeros, audio_eff), (
        'le rejeu de la trace a racines effectives doit etre '
        'bit-identique a la trace a zeros')


# ===========================================================================
# 5. Assembled arrays and written file
# ===========================================================================

@pytestmark_vtl
def test_assembled_arrays_keep_zeros():
    """The audio/baselines path is untouched by the fix: the assembled
    arrays still carry TRX = TRY = 0."""
    from vtl_synth.core.build_phrase_tract import build_phrase_tract
    tract, glottis = build_phrase_tract('a i u', phrase_id=None,
                                        label='root_auto_test',
                                        return_data=True, verbose=False)
    tract = np.asarray(tract)
    assert tract.shape[1] >= 19
    assert np.all(tract[:, 14] == 0.0)
    assert np.all(tract[:, 15] == 0.0)


@pytestmark_vtl
def test_write_tract_file_injects_effective_roots(tmp_path):
    """End-to-end write path (auto-ON active speaker): the written file
    carries non-zero TRX/TRY while the input array stays at zeros."""
    if not _active_auto_on():
        pytest.skip('locuteur actif a la racine auto OFF (m01/w02)')
    from vtl_synth.core.assemble_tract import AssembleTract

    tract = _frames(5)
    glottis = np.tile([100.0, 400.0, 0.5, 0.5, 0.05, 0.2, 1.0, 0.0,
                       0.0, 0.0, 0.0], (5, 1))
    out = tmp_path / 'root.tract'
    AssembleTract.write_tract_file(tract, glottis, str(out), sr=400)
    rows = [l.split() for l in out.read_text().splitlines()
            if l and not l.startswith('#')]
    assert len(rows) == 5
    trx = np.array([float(r[14]) for r in rows])
    try_ = np.array([float(r[15]) for r in rows])
    assert np.ptp(trx) > 0.1 and np.ptp(try_) > 0.1
    # the input array was not modified in place
    assert np.all(tract[:, 14] == 0.0) and np.all(tract[:, 15] == 0.0)


@pytestmark_vtl
def test_write_tract_file_auto_off_keeps_zeros(tmp_path, monkeypatch):
    """Write path with an auto-OFF speaker (m01): the file keeps the
    historical zeros at TRX/TRY."""
    from vtl_synth.core.assemble_tract import AssembleTract

    m01_cfg = root_config(str(SPEAKERS / 'm01.speaker'))
    monkeypatch.setattr(root_auto, 'root_config',
                        lambda speaker_file=None: m01_cfg)
    tract = _frames(4)
    glottis = np.zeros((4, 11))
    out = tmp_path / 'off.tract'
    AssembleTract.write_tract_file(tract, glottis, str(out), sr=400)
    rows = [l.split() for l in out.read_text().splitlines()
            if l and not l.startswith('#')]
    trx = np.array([float(r[14]) for r in rows])
    try_ = np.array([float(r[15]) for r in rows])
    assert np.all(trx == 0.0) and np.all(try_ == 0.0)
    assert root_auto.LAST_STATUS == STATUS_OFF
