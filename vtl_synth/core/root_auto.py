# SPDX-FileCopyrightText: 2026 covtl-pipeline contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# -*- coding: utf-8 -*-
"""
root_auto.py
============
Effective tongue-root (TRX/TRY) trace support.

Audit 2026-12-08 (« audit TRX/TRY ») established the following state of
affairs, which this module turns into guarantees:

  * The COVTL core never drives TRX/TRY: ``AUTO_PARAMS`` (constants.py)
    delegates the tongue root to VocalTractLab.  The assembled tract
    arrays therefore carry TRX = TRY = 0 up to (and including) the
    audio synthesis path — on purpose, and unchanged by this module.
  * When the ACTIVE speaker file has ``<root automatic_calc="1"/>``,
    VTL recomputes the root internally on every frame
    (VocalTract.cpp:3803-3824: TRX = trx_slope*|C-H| + trx_intercept,
    TRY = try_slope*TCX + try_intercept — C = tongue body center,
    H = hyoid) and IGNORES the input TRX/TRY.  The written .tract
    file however kept showing the flat zeros, which read as « the root
    never moves » — the observability defect behind the bug report.
  * When ``automatic_calc="0"`` (m01, w02), the input zeros are used
    verbatim: the root is genuinely frozen at the neutral position.
    This is the calibrated production choice (docs/SPEAKERS.md, D25)
    and stays untouched until the recalibration campaign decides
    otherwise (scripts/root_auto/campagne_recalibration.py).

This module provides ``effective_root_tract(tract)``: a copy of the
tract array whose TRX/TRY columns carry the EFFECTIVE root positions
(post automatic calculation, post restriction) for auto-ON speakers,
obtained from the VTL API ``vtlInputTractToLimitedTract`` (wheel
``tract_state_to_limited_tract_state``).  Writing those values in the
.tract file is replay-neutral for auto-ON speakers (the auto path
overrides its inputs) and leaves auto-OFF speakers exactly as before.

Safety rules (this module must never break a synthesis run):
  * returns the input UNCHANGED (no copy semantics surprise) whenever
    the effective values cannot be trusted: auto-OFF speaker, VTL wheel
    unavailable, wheel speaker != registry active speaker (stale
    resource after an interrupted install_speaker.py), or missing
    <root> element — each case logs a warning and degrades to the
    legacy flat-zero trace;
  * never raises;
  * never modifies its input array in place.
"""
from __future__ import annotations

import hashlib
import logging
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np

from vtl_synth.core.constants import IDX_TRX, IDX_TRY

_log = logging.getLogger(__name__)

# Statuses returned by effective_root_tract()
STATUS_APPLIED = 'auto-on: colonnes TRX/TRY effectives (VTL)'
STATUS_OFF = 'auto-off: colonnes 0 inchangées (racine figée)'
STATUS_NO_WHEEL = 'wheel VTL indisponible: colonnes 0 (legacy)'
STATUS_MISMATCH = ('wheel != locuteur actif du registre: colonnes 0 '
                   '(legacy, coherence)')
STATUS_NO_CONFIG = 'element <root> introuvable: colonnes 0 (legacy)'

_config_cache: Dict[Tuple[str, float], Optional[dict]] = {}

# Status of the last effective_root_tract() call in this process —
# consumed by the CLI summary and the campaign script (never a source
# of truth across processes).
LAST_STATUS: Optional[str] = None


# ==========================================================================
# Parsing of the <root> element
# ==========================================================================

def root_config(speaker_file: Optional[str] = None) -> Optional[dict]:
    """Reads the tongue-root configuration of a .speaker file.

    Parameters
    ----------
    speaker_file : str, optional
        Path of the .speaker file.  None resolves through the speaker
        registry (active speaker marker), like speaker_jd.py.

    Returns
    -------
    dict or None
        ``{'speaker_file', 'automatic_calc', 'trx_slope',
        'trx_intercept', 'try_slope', 'try_intercept'}``, or None when
        the file or the ``<root>`` element cannot be found.
    """
    from vtl_synth.core.speaker_registry import active_speaker_file

    if speaker_file is None:
        speaker_file = active_speaker_file()
    path = Path(speaker_file)
    if not path.is_file():
        _log.warning('root_auto: fichier speaker introuvable: %s', path)
        return None

    key = (str(path), path.stat().st_mtime)
    if key in _config_cache:
        return _config_cache[key]

    config = None
    try:
        tree = ET.parse(str(path))
        node = tree.getroot().find(
            'vocal_tract_model/anatomy/tongue/root')
        if node is None:
            # Some speaker files may nest anatomy differently — one
            # fallback at depth 2 keeps the parser tolerant.
            for candidate in tree.getroot().iter('root'):
                if candidate.get('trx_slope') is not None:
                    node = candidate
                    break
        if node is not None:
            config = {
                'speaker_file': str(path),
                'automatic_calc': node.get('automatic_calc', '0') == '1',
                'trx_slope': float(node.get('trx_slope', '1.0')),
                'trx_intercept': float(node.get('trx_intercept', '0.0')),
                'try_slope': float(node.get('try_slope', '1.0')),
                'try_intercept': float(node.get('try_intercept', '0.0')),
            }
    except (ET.ParseError, ValueError, OSError) as exc:
        _log.warning('root_auto: echec d\'analyse de %s: %s', path, exc)
        config = None

    _config_cache[key] = config
    return config


def try_formula_series(tract: np.ndarray, config: dict) -> np.ndarray:
    """Pure-Python cross-check of the TRY column.

    TRY = try_slope * TCX + try_intercept (VocalTract.cpp:3824).  The
    wheel-limited value may deviate from this formula when the root is
    restriction-clamped into the vocal tract hull; the formula is the
    reference for tests and documentation, not for writing.
    """
    tcx = tract[:, 8]
    return config['try_slope'] * tcx + config['try_intercept']


# ==========================================================================
# Effective root columns
# ==========================================================================

def _wheel_matches_active(config: dict) -> bool:
    """True when the wheel's loaded speaker is the registry's active one.

    The DLL loads its speaker at import time (no hot reload on wheel
    0.0.13-0.0.17).  After an interrupted install_speaker.py the DLL
    resource can belong to another speaker than the registry marker —
    in that case the effective roots would be computed with the WRONG
    anatomy and must not be written.
    """
    try:
        from vtl_synth.core.synth import get_active_speaker
        wheel_file = get_active_speaker()
        if not wheel_file:
            return False

        def _sha(p):
            h = hashlib.sha256()
            with open(p, 'rb') as f:
                for chunk in iter(lambda: f.read(1 << 20), b''):
                    h.update(chunk)
            return h.hexdigest()

        return _sha(wheel_file) == _sha(config['speaker_file'])
    except Exception as exc:            # pragma: no cover — defensive
        _log.warning('root_auto: verif coherence wheel impossible: %s', exc)
        return False


def effective_root_tract(tract: np.ndarray) -> Tuple[np.ndarray, str]:
    """Returns a copy of ``tract`` with effective TRX/TRY columns.

    Parameters
    ----------
    tract : np.ndarray, shape (T, 19)
        Assembled tract frames (TRX/TRY at 0, as produced by the
        COVTL core).  The input array is never modified.

    Returns
    -------
    (np.ndarray, str)
        The array to WRITE (a copy when roots were injected, the input
        array itself when unchanged), and a status string (see the
        STATUS_* constants) for logging / tests / the CLI summary.
    """
    global LAST_STATUS
    out = np.asarray(tract)
    config = root_config()
    if config is None:
        LAST_STATUS = STATUS_NO_CONFIG
        return out, STATUS_NO_CONFIG
    if not config['automatic_calc']:
        LAST_STATUS = STATUS_OFF
        return out, STATUS_OFF

    try:
        from vtl_synth.core.synth import is_vtl_available
    except Exception:                    # pragma: no cover — defensive
        LAST_STATUS = STATUS_NO_WHEEL
        return out, STATUS_NO_WHEEL
    if not is_vtl_available():
        _log.warning(
            'root_auto: %s — la trace .tract garde TRX/TRY = 0 '
            '(audio non affecte: VTL recalcule la racine).', STATUS_NO_WHEEL)
        LAST_STATUS = STATUS_NO_WHEEL
        return out, STATUS_NO_WHEEL
    if not _wheel_matches_active(config):
        _log.warning(
            'root_auto: %s — la wheel charge un .speaker different du '
            'locuteur actif du registre (install_speaker.py interrompu ? '
            'wheel < 0.0.16 sans get_active_speaker ?) — aligner puis '
            'relancer.', STATUS_MISMATCH)
        LAST_STATUS = STATUS_MISMATCH
        return out, STATUS_MISMATCH

    try:
        from vocaltractlab_cython import (
            tract_state_to_limited_tract_state,
        )
    except ImportError:
        LAST_STATUS = STATUS_NO_WHEEL     # pragma: no cover
        return out, STATUS_NO_WHEEL       # pragma: no cover

    limited = np.vstack([
        np.asarray(tract_state_to_limited_tract_state(
            np.asarray(frame, dtype=np.float64)), dtype=np.float64)
        for frame in out
    ])
    eff_trx = limited[:, 14]
    eff_try = limited[:, 15]
    if np.all(eff_trx == 0.0) and np.all(eff_try == 0.0):
        # Defensive: a limited state identical to the (zero) input means
        # the switch was OFF inside the DLL — keep the legacy trace
        # rather than writing values that contradict the XML.
        _log.warning('root_auto: la DLL signale une racine figee alors '
                     'que automatic_calc=1 (switch runtime modifie ?) — '
                     'colonnes 0 conservées.')
        LAST_STATUS = STATUS_MISMATCH
        return out, STATUS_MISMATCH

    written = out.copy()
    written[:, IDX_TRX] = eff_trx
    written[:, IDX_TRY] = eff_try
    LAST_STATUS = STATUS_APPLIED
    return written, STATUS_APPLIED
