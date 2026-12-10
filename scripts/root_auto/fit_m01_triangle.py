# -*- coding: utf-8 -*-
"""fit_grid.py — phase 1 du fitting : grilles ON par voyelle + dump.

Pour chaque voyelle demandée (coins a/i/u ou secondaires), grille
rho ∈ [0.30, 1.30] pas 0.05 x theta = cible actuelle ±40 deg pas 5 deg,
réalisation ON (synthèse tenue + LPC, D25) ; dump JSON pour la phase
de sélection (fit_select.py) — itérer sans re-synthétiser.
"""
import importlib.util as u
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / 'scripts' / 'root_auto'))
from campagne_recalibration import SPEAKERS_DIR  # noqa: E402

OUT = REPO / 'recalib_out'
OUT.mkdir(parents=True, exist_ok=True)  # artefacts de fitting

s = u.spec_from_file_location('c_m01', SPEAKERS_DIR / 'm01_constants.py')
const = u.module_from_spec(s)
sys.modules['c_m01'] = const
s.loader.exec_module(const)

from vocaltractlab_cython import (  # noqa: E402
    calculate_tongueroot_automatically, get_constants, get_shape,
    synth_block)
from vocaltractlab_cython.VocalTractLabApi import _initialize  # noqa: E402

_initialize(str(SPEAKERS_DIR / 'm01.speaker'))

from scipy.linalg import solve_toeplitz  # noqa: E402
from scipy.signal import lfilter  # noqa: E402

glot = np.array(get_shape('default', 'glottis'), dtype=np.float64)
NS = int(get_constants()['n_samples_per_state'])


def vowel_vector(v, rho, th):
    vec = np.zeros(19)
    for p in const.COVTL_PARAMS:
        c1, c0, c2 = const.CO_VTL[p]
        vec[const.COVTL_TO_FULL[p]] = c1 + rho * c0 * math.cos(c2 - th)
    return vec


def lpc_formants(audio, sr=44100, order=None, fmax=5000):
    a = np.asarray(audio, dtype=np.float64)
    a = a - a.mean()
    a = lfilter([1.0, -0.97], [1.0], a)
    if order is None:
        order = int(sr / 1000) + 4
    frame = a[len(a) // 4: len(a) // 4 + int(0.4 * sr)]
    if len(frame) < 100:
        return None
    frame = frame * np.hanning(len(frame))
    r = np.correlate(frame, frame, mode='full')[len(frame) - 1:]
    r[0] *= 1.0001
    try:
        coef = solve_toeplitz((r[:order], r[:order]), -1 * r[1:order + 1])
    except Exception:
        return None
    roots = np.roots(np.concatenate([[1.0], coef]))
    roots = [rt for rt in roots if np.imag(rt) > 1e-6]
    out = []
    for rt in roots:
        f = np.angle(rt) * sr / (2 * np.pi)
        bw = -np.log(np.abs(rt)) * sr / np.pi
        if 90 < f < fmax and bw < 500:
            out.append((f, bw))
    out.sort()
    return [round(float(f), 1) for f, _ in out[:4]]


def realize_on(v, rho, th):
    vec = vowel_vector(v, rho, th)
    tract = np.tile(vec, (60, 1))
    gl = np.tile(glot, (60, 1))
    calculate_tongueroot_automatically(True)
    audio = synth_block(tract, gl, state_samples=NS)
    calculate_tongueroot_automatically(False)
    f = lpc_formants(audio)
    if not f or len(f) < 2:
        return None
    return (f[0], f[1])


def grid_for(v):
    rho0, th0 = const.VOWEL_TARGETS[v]
    rhos = np.round(np.arange(0.30, 1.3001, 0.05), 3)
    ths = np.round(np.arange(th0 - math.radians(40),
                             th0 + math.radians(40) + 1e-9,
                             math.radians(5)), 6)
    pts = []
    t0 = time.time()
    for rho in rhos:
        for th in ths:
            r = realize_on(v, float(rho), float(th))
            pts.append({'rho': float(rho), 'th': float(th),
                        'F1': None if r is None else r[0],
                        'F2': None if r is None else r[1]})
    dt = time.time() - t0
    n_ok = sum(1 for p in pts if p['F1'] is not None)
    print(f'[grid {v}] {n_ok}/{len(pts)} valides en {dt:.0f}s '
          f'({dt / len(pts):.3f}s/éval)', flush=True)
    return {'target_current': [rho0, th0], 'points': pts}


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else 'corners'
    vowels = (['a', 'i', 'u'] if which == 'corners'
              else ['e', 'E', 'o', 'O', 'y', '2', '9'])
    dump = {}
    for v in vowels:
        dump[v] = grid_for(v)
    dest = OUT / f'grids_{which}.json'
    dest.write_text(json.dumps(dump, indent=1), encoding='utf-8')
    print(f'-> {dest}', flush=True)


if __name__ == '__main__':
    main()
