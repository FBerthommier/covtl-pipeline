# SPDX-FileCopyrightText: 2026 Frédéric Berthommier
# SPDX-License-Identifier: GPL-3.0-or-later
# -*- coding: utf-8 -*-
r"""Registry integrity tests (install_speaker.py, 2026-09-11).

TestRegistry — pure checks on vtl_synth/data/speakers/ (files present,
hashes match registry.json, f0_default consistent with the constants
sources, s1/s2 differ from the JD3 102.216 Hz default).

NOTE (v1.1.0, slimmed-down tests): the TestInstallRestore class from
the development repository (install/restore idempotence in real
subprocesses, swap of the shared wheel resource) is NOT migrated
here: it is slow (several installs + synthesis smoke tests) and
depended on local machine backups. It remains available in the
development repository
P:\covtl-pipeline\tests\test_speaker_registry.py.
"""
import hashlib
import sys
from pathlib import Path

import pytest

from vtl_synth.core import speaker_registry as sr

PIPE_ROOT = Path(sr._PKG_ROOT).parent
INSTALL_TOOL = PIPE_ROOT / 'install_speaker.py'

# Reference = the COMMITTED bytes of jd3_constants.py, now pinned by
# .gitattributes `vtl_synth/data/speakers/*_constants.py -text` (the
# blobs are the CRLF form historically generated on Windows; the former
# renormalization attempt cca8007def7ab431... hashed an LF-normalized
# variant that no longer exists in the repository).  2026-12-18: prefix
# updated after the de-French pass (comment-only translation, no
# numeric change — precedent: the 2026-11-26 @-comment hash regen).
JD3_CONSTANTS_HASH_PREFIX = '1d6c9317525c'


def sha256(p) -> str:
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def _load_constants_source(name):
    """Imports a registry constants source as an isolated module."""
    import importlib.util
    cpath = sr.constants_source_path(name)
    spec = importlib.util.spec_from_file_location(f'_chk_{name}', cpath)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod          # dataclasses py3.9 need this
    spec.loader.exec_module(mod)
    return mod


class TestRegistry:
    def test_files_present(self):
        for name in sr.list_speakers():
            entry = sr.get_entry(name)
            assert (sr.REGISTRY_DIR / entry['speaker']).is_file(), name
            assert (sr.REGISTRY_DIR / entry['constants']).is_file(), name

    def test_hashes_match_registry(self):
        for name in sr.list_speakers():
            entry = sr.get_entry(name)
            assert sha256(sr.REGISTRY_DIR / entry['speaker']) \
                == entry['speaker_sha256'], name
            assert sha256(sr.REGISTRY_DIR / entry['constants']) \
                == entry['constants_sha256'], name

    def test_jd3_constants_is_the_reference(self):
        assert sr.get_entry('jd3')['constants_sha256'] \
            .startswith(JD3_CONSTANTS_HASH_PREFIX)

    def test_jd3_source_matches_shipped_default(self):
        # Guard added 2026-12-04 after the FIX-2 drift incident: the
        # registry's jd3 constants source had silently diverged from the
        # shipped default core/constants.py (stale palatal 'j' entry,
        # shadowed duplicate — no audio/test signal, invisible in the
        # editable-install workflow) until the first fresh wheel
        # install printed CONSTANTS INCONSISTENCY. Canonical equality
        # is what announce()/constants_coherent() actually compares,
        # so any future edit to one file without the other MUST fail
        # here and block the release.
        assert sr.canonical_hash12(sr.REGISTRY_DIR / 'jd3_constants.py') \
            == sr.canonical_hash12(sr._PKG_ROOT / 'core' / 'constants.py')

    def test_jd3_f0_is_102_216(self):
        assert sr.get_entry('jd3')['f0_default'] == pytest.approx(102.216)

    def test_s1_s2_f0_differ_from_jd3(self):
        # DVTD speakers are NOT JD3-derived on f0 (D14 was exactly this
        # hardcoded default staying at 102.216 for every speaker)
        assert sr.get_entry('s1')['f0_default'] == pytest.approx(114.908)
        assert sr.get_entry('s2')['f0_default'] == pytest.approx(181.008)
        for name in ('s1', 's2'):
            assert sr.get_entry(name)['f0_default'] \
                != pytest.approx(102.216), name

    def test_f0_default_matches_constants_source(self):
        for name in sr.list_speakers():
            mod = _load_constants_source(name)
            assert mod.SpeakerConfig().f0_default \
                == pytest.approx(sr.get_entry(name)['f0_default']), name

    def test_active_name_registered(self):
        assert sr.active_name() in sr.list_speakers()

    def test_announce_lists_all_layers(self):
        text = sr.describe()
        assert 'Active speaker:' in text
        assert 'geometry:' in text and 'ortho:' in text
        assert 'audio wheel:' in text and 'video:' in text
