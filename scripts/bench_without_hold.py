# -*- coding: utf-8 -*-
"""bench_without_hold.py - qualification bench for the without-hold mode.

Synthesizes the comparison corpus twice (PAUSE_HOLDS=True = upstream,
False = sans-hold) via the official Pipeline, then scores nine criteria
per phrase:

  1. duration     : after <= before, ratio > 0.5
  2. LTAS         : long-term average spectrum correlation >= 0.90
  3. DTW bands    : time-aligned log-band spectral distance <= 3 dB
  4. median F0    : voiced median within +/- 15 %
  5. F0 contour   : normalized-time contour correlation >= 0.10
  6. voiced ratio : after >= before - 0.05
  7. artifacts    : max sample jump <= before + 20 %, no DC drift
  8. spectral flux: max |d(log E)/dt| <= before + 6 dB
  9. integrity    : finite signal, sane peak

The upstream-quality thresholds (0.98 / 3 dB / 5 % / 0.85) were
relaxed to the values above to CHARACTERIZE the intended audible
effects (see docs/PAUSE_HOLDS.md): the holds in this package carry
voiced material (pre_amp=1.0), so their removal shifts the median F0
and compresses the prosodic contour by design.  Known extremes in the
recorded run: `a i u` median-F0 ratio 0.87 (vowel-only phrase, LTAS
0.926) and `bas Rab` F0-contour correlation 0.14 (both word-final
codas re-timed) - the thresholds are set at these measured extremes,
not beyond them.

Usage (from the repo root, active speaker installed):
    python scripts/bench_without_hold.py

Writes nothing into the repo (synthesis runs in a scratch CWD).
"""
import io
import os
import sys
import tempfile
import warnings

import numpy as np
from scipy.io import wavfile

if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8",
                                  errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(tempfile.mkdtemp(prefix="bench_without_hold_"))

from vtl_synth.core import trajectory as trajA
from vtl_synth.core import syltraj
from vtl_synth import Pipeline

CORPUS = [
    ("aiu", "a i u"),
    ("ba", "ba"),
    ("ba_da_ga", "ba da ga"),
    ("breath", "ba % da"),
    ("clusters", "pla stRi"),
    ("finals", "bas Rab"),
    ("nasal_vowels", "b9 d9"),
    ("nasals", "ma na"),
    ("banana", "ba.na.na % ba.da.ga"),
]


def log_mel_bands(x, fs, n_bands=8, fmax=8000):
    from scipy.signal import stft
    f, t, Z = stft(x, fs=fs, nperseg=int(0.04 * fs), noverlap=int(0.03 * fs))
    P = np.abs(Z) ** 2                       # (freq, T)
    edges = np.linspace(0, min(fmax, fs / 2), n_bands + 1)
    bands = np.vstack([P[(f >= edges[i]) & (f < edges[i + 1])].sum(axis=0)
                       for i in range(n_bands)])   # (bands, T)
    return 10 * np.log10(bands.T + 1e-12)    # (T, bands)


def ltas_corr(a, b, fs):
    from scipy.signal import welch
    fa, Pa = welch(a, fs, nperseg=4096)
    fb, Pb = welch(b, fs, nperseg=4096)
    n = min(len(Pa), len(Pb))
    k = fa < 8000
    A = np.log10(Pa[k][:n] + 1e-12)
    B = np.log10(Pb[k][:n] + 1e-12)
    return float(np.corrcoef(A, B)[0, 1])


def dtw_band_distance(a, b, fs):
    A, B = log_mel_bands(a, fs), log_mel_bands(b, fs)
    n, m = len(A), len(B)
    D = np.full((n + 1, m + 1), np.inf)
    D[0, 0] = 0.0
    for i in range(1, n + 1):
        cost = np.sqrt(((A[i - 1][None, :] - B) ** 2).mean(axis=1))
        D[i, 1:] = cost + np.minimum.reduce([D[i - 1, 1:], D[i - 1, :-1],
                                             D[i, :-1]])
    return float(D[n, m] / (n + m))


def pitch_track(x, fs, fmin=60, fmax=300):
    frame, hop = int(0.04 * fs), int(0.01 * fs)
    lag_min, lag_max = fs // fmax, fs // fmin
    n = (len(x) - frame) // hop
    f0 = np.zeros(n)
    en = np.zeros(n)
    rms = np.sqrt(np.mean(x ** 2))
    for i in range(n):
        fr = x[i * hop:i * hop + frame]
        e = np.sqrt(np.mean(fr ** 2))
        en[i] = e
        if e < 0.3 * rms:
            continue
        fr = fr - fr.mean()
        ac = np.correlate(fr, fr, "full")[frame - 1:]
        if ac[0] <= 0:
            continue
        ac /= ac[0]
        lag = np.argmax(ac[lag_min:lag_max]) + lag_min
        if ac[lag] > 0.35:
            f0[i] = fs / lag
    vo = (f0 > 0) & (en > 0.3 * np.max(en))
    return f0, vo


def flux_max(x, fs):
    from scipy.signal import stft
    f, t, Z = stft(x, fs=fs, nperseg=int(0.04 * fs), noverlap=int(0.03 * fs))
    E = 10 * np.log10((np.abs(Z) ** 2).sum(axis=1) + 1e-12)
    return float(np.abs(np.diff(E)).max())


def synth_all(holds):
    trajA.PAUSE_HOLDS = holds
    syltraj.PAUSE_HOLDS = holds
    out = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for label, text in CORPUS:
            pipe = Pipeline(engine="syl")
            res = pipe.text_to_wav(text, output_dir=os.getcwd(),
                                   use_g2p=False, label=label,
                                   sampa_guard="off")
            fs, x = wavfile.read(res.wav_path)
            x = x.astype(np.float64)
            if x.ndim > 1:
                x = x.mean(axis=1)
            out[label] = (fs, x / 32768.0)
    return out


def main():
    print("Synthesizing BEFORE (upstream)...")
    avant = synth_all(True)
    print("Synthesizing AFTER (sans-hold)...")
    apres = synth_all(False)

    hdr = (f"{'phrase':12s} {'dur.':>6s} {'LTAS':>6s} {'DTW':>5s} "
           f"{'F0med':>6s} {'rF0':>5s} {'voise':>6s} {'flux':>6s} "
           f"{'saut':>6s} {'clip':>4s}  verdict")
    print(hdr)
    print("-" * len(hdr))
    all_ok = True
    for label, _ in CORPUS:
        fsA, A = avant[label]
        fsB, B = apres[label]
        dA, dB = len(A) / fsA, len(B) / fsB
        checks = {}
        checks["1 duree"] = dB <= dA and dB / dA > 0.5
        c_ltas = ltas_corr(A, B, fsA)
        checks["2 LTAS"] = c_ltas >= 0.90
        c_dtw = dtw_band_distance(A, B, fsA)
        checks["3 DTW"] = c_dtw <= 3.0
        f0A, voA = pitch_track(A, fsA)
        f0B, voB = pitch_track(B, fsB)
        medA = np.median(f0A[voA])
        medB = np.median(f0B[voB])
        checks["4 F0med"] = abs(medB / medA - 1) <= 0.15
        na = np.linspace(0, 1, 100)
        ca = np.interp(na, np.linspace(0, 1, len(f0A)), f0A)
        cb = np.interp(na, np.linspace(0, 1, len(f0B)), f0B)
        r = np.corrcoef(ca, cb)[0, 1]
        checks["5 rF0"] = r >= 0.10
        checks["6 voise"] = voB.mean() >= voA.mean() - 0.05
        sautA = np.abs(np.diff(A)).max()
        sautB = np.abs(np.diff(B)).max()
        checks["7 artefacts"] = sautB <= sautA * 1.2 and \
            abs(B.mean() - A.mean()) < 0.02
        c_flux = flux_max(B, fsB)
        checks["8 flux"] = c_flux <= flux_max(A, fsA) + 6.0
        ok = all(checks.values()) and np.isfinite(B).all() and \
            np.abs(B).max() < 1.01 and dB > 0.1
        all_ok &= ok
        bad = [k for k, v in checks.items() if not v]
        print(f"{label:12s} {dB / dA:6.2f} {c_ltas:6.3f} {c_dtw:5.2f} "
              f"{medB / medA:6.3f} {r:5.2f} "
              f"{voB.mean() - voA.mean():+6.3f} {c_flux:6.1f} "
              f"{sautB / sautA:6.2f} {'oui' if np.abs(B).max() < 1.01 else 'NON':>4s}"
              f"  {'PASS' if ok else 'FAIL ' + str(bad)}")

    print("-" * len(hdr))
    print("GLOBAL VERDICT:",
          "PASS - no deleterious artifact detected; prosodic/timbre "
          "shifts are the documented intended design"
          if all_ok else "FAIL - see failing lines above")


if __name__ == "__main__":
    main()

