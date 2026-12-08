#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 covtl-pipeline contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# -*- coding: utf-8 -*-
"""campagne_recalibration.py — visite des locuteurs + campagne racine auto.

Mise en œuvre de la recommandation R3/R6 de l'audit TRX/TRY
(2026-12-08) : le correctif « trace à racines effectives » est neutre
par construction ; l'ACTIVATION du calcul automatique de la racine
chez m01/w02, elle, exige une campagne de recalibration — ce script.

Deux phases, l'une après l'autre :

PHASE 1 — VISITE (tous les locuteurs du registre, jd3/s1/s2/m01/w02).
  Pour chaque locuteur : installation complète par permutation
  (constants.py + ressource .speaker de la wheel + marqueur
  ACTIVE_SPEAKER + transport de la LANG SECTION — exactement
  install_speaker.py, avec restauration vérifiée par hachage), puis
  dans un NOUVEAU processus :
    * génération de la phrase test (« This was easy for us ») ;
    * vérification du statut racine annoncé par le CLI ;
    * lecture du .tract : TRX/TRY non plats si automatic_calc=1,
      plats à 0 si automatic_calc=0 (m01/w02 — comportement livré) ;
    * rejeu : audio(trace à racines effectives) == audio(trace à
      zéros), bit à bit (neutralité du correctif) ;
    * mesure de l'état par défaut du switch VTL (comparaison d'aires
      sous défaut/ON/OFF) — doit suivre l'attribut XML.
  Échec de phase 1 = correctif cassé -> exit 1.

PHASE 2 — CAMPAGNE (m01 et w02 : essai de recalibration).
  Pour chacun : sous switch runtime ON vs OFF, sur les 12 voyelles de
  référence et les shapes de fermeture (labiales, alvéolaires,
  vélaires × contextes a/i/u) du locuteur :
    * aire minimale du conduit (constriction) ;
    * F1/F2 (fonction de transfert, détection de crêtes) ;
    * différence d'aires par section.
  Verdict GO/NO-GO provisoire :
    * NO-GO si une fermeture se dégrade (min(ON) > 0.02 cm² alors que
      min(OFF) <= 0.02 cm²) ou si |ΔF2| médian voyelles > 150 Hz ;
    * sinon GO PROVISOIRE, avec recalibration obligatoire des cibles
      (scripts/calibrate_fine_v2.py + scripts/regen_baselines.py)
      AVANT toute modification du .speaker.
  La campagne N'ACTIVE rien : elle mesure et documente.

Usage (depuis la racine du dépôt) ::
    python scripts/root_auto/campagne_recalibration.py
    python scripts/root_auto/campagne_recalibration.py \
        --phrase "This was easy for us" --out campagne_racine.json

Sortie : JSON (mesures + verdicts) ; exit 0 si la phase 1 passe
(le NO-GO de phase 2 est un résultat attendu, pas un échec de script),
exit 1 si la visite échoue.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import numpy as np

PIPE_ROOT = Path(__file__).resolve().parent.parent.parent
SPEAKERS = ['jd3', 's1', 's2', 'm01', 'w02']
SPEAKERS_DIR = PIPE_ROOT / 'vtl_synth' / 'data' / 'speakers'
CONSTANTS_PY = PIPE_ROOT / 'vtl_synth' / 'core' / 'constants.py'
MARKER = SPEAKERS_DIR / 'ACTIVE_SPEAKER'
VOWELS = ['a', 'e', 'i', 'o', 'u', 'E', 'O', 'U', '@', '2', 'y', '9']
CLOSURE_PREFIXES = ['ll-labial-closure', 'tt-alveolar-closure',
                    'tb-velar-closure']
CLOSURE_CONTEXTS = ['a', 'i', 'u']

LANG_BEGIN = '# === LANG SECTION — BEGIN'
LANG_END = '# === LANG SECTION — END'
IDX_TRX, IDX_TRY = 14, 15


# ==========================================================================
# Utilitaires
# ==========================================================================

def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def purge_pyc() -> None:
    cache = PIPE_ROOT / 'vtl_synth' / 'core' / '__pycache__'
    if cache.is_dir():
        for pyc in cache.glob('constants.cpython-*.pyc'):
            try:
                pyc.unlink()
            except OSError:
                pass


def extract_lang_section_bytes(raw: bytes) -> bytes:
    """LANG SECTION en octets (fins de ligne CRLF préservées)."""
    pattern = (re.escape(LANG_BEGIN.encode('utf-8')) + rb'.*?'
               + re.escape(LANG_END.encode('utf-8')) + rb'[^\r\n]*\r?\n?')
    m = re.search(pattern, raw, re.S)
    return m.group(0) if m else b''


def carry_lang_section_bytes(dest: Path, section: bytes) -> None:
    """Reproduit install_speaker._carry_lang_section (marqueur seul),
    en binaire — read_text/write_text normaliserait CRLF -> LF et
    casserait les hachages du registre."""
    if not section or b'ACTIVE_LANG' not in section:
        return
    raw = dest.read_bytes()
    native = re.compile(rb'(?ms)^VOWEL_TARGETS:.*?^VOWEL_EFFORT_GAIN:'
                        rb'.*?^\}\r?\n?')
    if not native.search(raw):
        raise RuntimeError('bloc VOWEL_TARGETS natif introuvable')
    dest.write_bytes(native.sub(lambda m: m.group(0) + section, raw,
                                count=1))


def swap_in(spk: str, lang_section: bytes) -> None:
    """Installation complète du locuteur (constants + wheel + marqueur) —
    binaire byte-exact (CRLF préservés, hachages du registre intacts)."""
    import vocaltractlab_cython

    shutil.copyfile(SPEAKERS_DIR / f'{spk}_constants.py', CONSTANTS_PY)
    carry_lang_section_bytes(CONSTANTS_PY, lang_section)
    shutil.copyfile(SPEAKERS_DIR / f'{spk}.speaker',
                    Path(vocaltractlab_cython.speaker_path()))
    MARKER.write_text(spk, encoding='utf-8')
    purge_pyc()


def read_root_config(spk: str) -> dict:
    node = ET.parse(str(SPEAKERS_DIR / f'{spk}.speaker')).getroot().find(
        'vocal_tract_model/anatomy/tongue/root')
    return {
        'automatic_calc': node.get('automatic_calc', '0') == '1',
        'trx_slope': float(node.get('trx_slope', '1.0')),
        'trx_intercept': float(node.get('trx_intercept', '0.0')),
        'try_slope': float(node.get('try_slope', '1.0')),
        'try_intercept': float(node.get('try_intercept', '0.0')),
    }


def read_tract_file(path: Path):
    meta, rows = {}, []
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if line.startswith('#'):
            k = line.lstrip('# ').split(':', 1)
            if len(k) == 2:
                meta[k[0].strip()] = k[1].strip()
        elif line:
            rows.append([float(x) for x in line.split()])
    data = np.asarray(rows)
    n_t = len(meta['tract_param_names'].split())
    return meta, data[:, :n_t], data[:, n_t:]


def formants(tf, sr=44100, fmax=5000, n_peaks=2):
    from scipy.signal import find_peaks
    mag = np.asarray(tf['magnitude_spectrum'], dtype=np.float64)
    freqs = np.linspace(0, sr / 2, len(mag))
    sel = freqs <= fmax
    f, m = freqs[sel], mag[sel]
    m_s = np.convolve(m, np.ones(5) / 5, mode='same')
    pk, _ = find_peaks(m_s, prominence=np.max(m_s) * 0.02)
    if len(pk) == 0:
        return None
    order = pk[np.argsort(m_s[pk])[::-1]][:n_peaks]
    return sorted(f[order].tolist())


# ==========================================================================
# Phase 1 — visite d'un locuteur (dans le processus du script)
# ==========================================================================

def visit_speaker(spk: str, phrase: str, workdir: Path) -> dict:
    """Après swap_in(spk) : sous-processus CLI + vérifications + mesures."""
    outdir = workdir / spk
    outdir.mkdir(parents=True, exist_ok=True)
    res = {'speaker': spk, 'config': read_root_config(spk)}

    # --- génération dans un NOUVEAU processus (la DLL charge son
    # .speaker a l'import ; le swap ne prend effet qu'au prochain run) ---
    cmd = [sys.executable, '-m', 'vtl_synth.cli.main', 'run', phrase,
           '-l', 'en', '--no-video', '-s', spk, '-o', str(outdir)]
    run = subprocess.run(cmd, capture_output=True, text=True, timeout=900,
                         cwd=str(PIPE_ROOT))
    res['cli_success'] = 'SUCCESS' in run.stdout
    res['cli_rc'] = run.returncode
    if not res['cli_success']:
        res['cli_tail'] = run.stdout[-1200:] + run.stderr[-400:]
        return res

    root_line = [l for l in run.stdout.splitlines()
                 if l.strip().startswith('racine')]
    res['cli_root_status'] = (root_line[0].split(':', 1)[1].strip()
                               if root_line else None)

    # --- vérification du fichier .tract ---
    tract_path = outdir / 'This_was_easy_for_us.tract'
    meta, tract, glot = read_tract_file(tract_path)
    trx, try_ = tract[:, IDX_TRX], tract[:, IDX_TRY]
    res['tract_frames'] = int(len(tract))
    res['trx_range'] = round(float(np.ptp(trx)), 4)
    res['try_range'] = round(float(np.ptp(try_)), 4)
    if res['config']['automatic_calc']:
        res['trace_ok'] = bool(np.ptp(trx) > 0.1 and np.ptp(try_) > 0.1)
    else:
        res['trace_ok'] = bool(np.all(trx == 0.0) and np.all(try_ == 0.0))

    # --- mesures VTL : charger EXPLICITEMENT le locuteur dans la DLL de
    # CE processus (le swap ci-dessus ne vaut que pour le sous-processus ;
    # la DLL ne se recharge pas a chaud apres son import initial) ---
    from vocaltractlab_cython.VocalTractLabApi import _initialize
    from vocaltractlab_cython import (
        calculate_tongueroot_automatically, get_cross_sections,
        get_shape, synth_block, get_constants,
    )
    _initialize(str(SPEAKERS_DIR / f'{spk}.speaker'))

    # 1) état par défaut du switch : sondes d'aires sur 2 voyelles
    probes = {}
    for vowel in ('a', 'i'):
        st = get_shape(vowel, 'tract')
        st = np.array(st, dtype=np.float64)
        a_def = get_cross_sections(st)['areas']
        calculate_tongueroot_automatically(True)
        a_on = get_cross_sections(st)['areas']
        calculate_tongueroot_automatically(False)
        a_off = get_cross_sections(st)['areas']
        default_on = bool(np.allclose(a_def, a_on, atol=1e-6))
        default_off = bool(np.allclose(a_def, a_off, atol=1e-6))
        probes[vowel] = {
            'defaut_on': default_on, 'defaut_off': default_off,
            'on_vs_off_max_cm2': round(float(
                np.abs(a_on - a_off).max()), 4)}
        calculate_tongueroot_automatically(res['config']
                                           ['automatic_calc'])
    res['switch_default_on'] = bool(
        all(p['defaut_on'] for p in probes.values()))
    res['switch_default_off'] = bool(
        all(p['defaut_off'] for p in probes.values()))
    res['switch_probes'] = probes
    res['default_follows_xml'] = (
        res['switch_default_on'] if res['config']['automatic_calc']
        else res['switch_default_off'])

    # 2) neutralité du rejeu (locuteurs auto-ON uniquement)
    if res['config']['automatic_calc']:
        glot = np.asarray(glot, dtype=np.float64)
        n = int(get_constants()['n_samples_per_state'])
        eff = tract.astype(np.float64)
        zeros = eff.copy()
        zeros[:, IDX_TRX] = 0.0
        zeros[:, IDX_TRY] = 0.0
        a_eff = synth_block(eff, glot, state_samples=n)
        a_zero = synth_block(zeros, glot, state_samples=n)
        L = min(len(a_eff), len(a_zero))
        res['replay_bit_identical'] = bool(
            np.array_equal(a_eff[:L], a_zero[:L]))

    res['phase1_ok'] = bool(
        res['cli_success'] and res['trace_ok']
        and res.get('default_follows_xml')
        and (not res['config']['automatic_calc']
             or res.get('replay_bit_identical')))
    return res


# ==========================================================================
# Phase 2 — campagne de recalibration (m01/w02)
# ==========================================================================

def campaign_speaker(spk: str) -> dict:
    """Essai ON vs OFF pour un locuteur auto-OFF (m01 ou w02)."""
    from vocaltractlab_cython import (
        calculate_tongueroot_automatically, get_cross_sections,
        get_shape, tract_state_to_transfer_function,
    )

    vowel_rows, closure_rows = [], []
    for v in VOWELS:
        try:
            st = np.array(get_shape(v, 'tract'), dtype=np.float64)
        except Exception:
            continue
        calculate_tongueroot_automatically(True)
        cs_on = get_cross_sections(st)
        f_on = formants(tract_state_to_transfer_function(
            st, n_spectrum_samples=4096))
        calculate_tongueroot_automatically(False)
        cs_off = get_cross_sections(st)
        f_off = formants(tract_state_to_transfer_function(
            st, n_spectrum_samples=4096))
        row = {
            'shape': v,
            'min_on_cm2': round(float(cs_on['areas'].min()), 4),
            'min_off_cm2': round(float(cs_off['areas'].min()), 4),
        }
        if f_on and f_off:
            row.update(F1_on=round(f_on[0], 1), F2_on=round(f_on[1], 1),
                       F1_off=round(f_off[0], 1), F2_off=round(f_off[1], 1),
                       dF2=round(abs(f_on[1] - f_off[1]), 1))
        vowel_rows.append(row)

    for prefix in CLOSURE_PREFIXES:
        for ctx in CLOSURE_CONTEXTS:
            name = f'{prefix}({ctx})'
            try:
                st = np.array(get_shape(name, 'tract'), dtype=np.float64)
            except Exception:
                continue
            calculate_tongueroot_automatically(True)
            on = get_cross_sections(st)['areas']
            calculate_tongueroot_automatically(False)
            off = get_cross_sections(st)['areas']
            closure_rows.append({
                'shape': name,
                'min_on_cm2': round(float(on.min()), 4),
                'min_off_cm2': round(float(off.min()), 4),
                'degraded': bool(on.min() > 0.02 and off.min() <= 0.02),
            })
    # retour à l'état XML (OFF pour m01/w02)
    calculate_tongueroot_automatically(False)

    df2 = [r.get('dF2') for r in vowel_rows if r.get('dF2') is not None]
    degraded = [c for c in closure_rows if c['degraded']]
    median_df2 = float(np.median(df2)) if df2 else None
    no_go = bool(degraded) or (median_df2 is not None and median_df2 > 150.0)
    return {
        'speaker': spk,
        'voyelles': vowel_rows,
        'fermetures': closure_rows,
        'dF2_median_hz': round(median_df2, 1) if median_df2 is not None
                         else None,
        'fermetures_degradees': degraded,
        'verdict': ('NO-GO' if no_go else
                    'GO PROVISOIRE (recalibration des cibles requise '
                    'avant activation: calibrate_fine_v2.py + '
                    'regen_baselines.py)'),
        'nb_voyelles': len(vowel_rows),
        'nb_fermetures': len(closure_rows),
    }


# ==========================================================================
# Orchestration
# ==========================================================================

def main() -> int:
    ap = argparse.ArgumentParser(
        description='Visite des locuteurs + campagne racine auto '
                    '(audit TRX/TRY 2026-12-08, R3/R6)')
    ap.add_argument('--phrase', default='This was easy for us')
    ap.add_argument('--out', default=None,
                    help='chemin du rapport JSON (defaut: campagne_racine_'
                         '<date>.json a la racine du depot)')
    ap.add_argument('--skip-campaign', action='store_true',
                    help='phase 1 seulement (visite)')
    args = ap.parse_args()

    out_path = Path(args.out) if args.out else (
        PIPE_ROOT / f'campagne_racine_{date.today():%Y%m%d}.json')
    workdir = PIPE_ROOT / 'campagne_travail'
    workdir.mkdir(exist_ok=True)

    import vocaltractlab_cython
    wheel_speaker = Path(vocaltractlab_cython.speaker_path())

    # --- sauvegarde de l'état d'origine (jd3) — binaire byte-exact
    # (read_text/write_text normaliserait les fins de ligne CRLF -> LF
    # et casserait les hachages du registre à la restauration) ---
    lang_section = extract_lang_section_bytes(CONSTANTS_PY.read_bytes())
    backup_const = workdir / 'constants.py.backup'
    shutil.copyfile(CONSTANTS_PY, backup_const)
    backup_wheel = workdir / 'JD3.speaker.backup'
    shutil.copyfile(wheel_speaker, backup_wheel)
    marker_existed = MARKER.exists()
    h_const0, h_wheel0 = sha256_of(CONSTANTS_PY), sha256_of(wheel_speaker)

    report = {'date': str(date.today()), 'phrase': args.phrase,
              'phase1_visite': [], 'phase2_campagne': [],
              'phase1_all_ok': None}
    try:
        for spk in SPEAKERS:
            print(f'[visite] {spk} ...', flush=True)
            swap_in(spk, lang_section)
            res = visit_speaker(spk, args.phrase, workdir)
            report['phase1_visite'].append(res)
            ok = res.get('phase1_ok')
            print(f'  trace_ok={res.get("trace_ok")} '
                  f'defaut==XML={res.get("default_follows_xml")} '
                  f'rejeu_identique={res.get("replay_bit_identical", "n/a")}'
                  f' -> {"OK" if ok else "ECHEC"}', flush=True)

        report['phase1_all_ok'] = all(
            r.get('phase1_ok') for r in report['phase1_visite'])

        if not args.skip_campaign:
            # Phase 2 : mesures dans CE processus, DLL explicitement
            # rechargee sur le .speaker du locuteur (pas besoin du swap
            # complet : aucune generation CLI ici).
            from vocaltractlab_cython.VocalTractLabApi import _initialize
            for spk in ('m01', 'w02'):
                print(f'[campagne] {spk} ...', flush=True)
                _initialize(str(SPEAKERS_DIR / f'{spk}.speaker'))
                report['phase2_campagne'].append(campaign_speaker(spk))
                camp = report['phase2_campagne'][-1]
                print(f'  dF2 median={camp["dF2_median_hz"]} Hz | '
                      f'fermetures degradees={len(camp["fermetures_degradees"])}'
                      f' | verdict: {camp["verdict"]}', flush=True)
    finally:
        # --- restauration de l'état d'origine, vérifiée (binaire) ---
        shutil.copyfile(backup_const, CONSTANTS_PY)
        shutil.copyfile(backup_wheel, wheel_speaker)
        if marker_existed:
            MARKER.write_text('jd3', encoding='utf-8')
        elif MARKER.exists():
            MARKER.unlink()
        purge_pyc()
        restored = (sha256_of(CONSTANTS_PY) == h_const0
                    and sha256_of(wheel_speaker) == h_wheel0)
        print(f'[restauration] {"OK" if restored else "ERREUR"}',
              flush=True)
        report['restauration_ok'] = restored

    out_path.write_text(json.dumps(report, indent=1, ensure_ascii=False),
                        encoding='utf-8')
    print(f'Rapport -> {out_path}')
    ok = bool(report['phase1_all_ok'] and report['restauration_ok'])
    print('VERDICT PHASE 1 (visite) :',
          'PASS' if report['phase1_all_ok'] else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
