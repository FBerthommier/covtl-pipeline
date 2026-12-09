# SPDX-FileCopyrightText: 2026 Frédéric Berthommier
# SPDX-License-Identifier: GPL-3.0-or-later
# -*- coding: utf-8 -*-
"""TS selector activation (arm A, 2026-12-09) — C0 guard tests.

  - class targets locked value by value against the reference
    (ts_activation_reference, 2026-12-09, Tables 3-4);
  - TS1 inactive (strict vowel-only);
  - constant value during selector ownership (contextual invariance);
  - a-i-u invariance by construction;
  - flag governance (legacy default, env var, invalid falls back);
  - legacy bit-identity of the shipped default.
"""
import numpy as np
import pytest

from vtl_synth.core.constants import (
    CO_VTL,
    COVTL_PARAMS,
    TS_CLASS_VALUES,
    TS_SELECTOR_TARGETS,
    resolve_ts_activation,
)
from vtl_synth.core.projection import get_selector_list
from vtl_synth.core.syltraj import (
    _compute_P_consonant,
    _selector_indices,
    _ts_selector_overlay,
)


# ---------------------------------------------------------------------------
# Reference class targets (ts_activation_reference, 2026-12-09,
# Tables 3-4 — JD3.speaker, API 2.6.0quantling)
# ---------------------------------------------------------------------------
REF_TS3 = {
    's': 1.0, 'z': 1.0, 'S': 1.0, 'Z': 1.0,
    'T': 1.0, 'D': 1.0, 'C': 1.0, 'j': 1.0,
    'dZ': 1.0, 'tS': 1.0,        # arbitration (a): +1 recommended
    'l': -1.0, 'L': -1.0,
    'd': 0.0, 't': 0.0, 'n': 0.0,
}
REF_TS2 = {
    'X': 0.998, 'R': 0.998,
}


class TestClassTables:
    """C0: class targets locked value by value (selector arm)."""

    def test_ts_selector_targets_match_reference(self):
        for ph, v in REF_TS3.items():
            assert TS_SELECTOR_TARGETS[ph]['TS3'] == (v, 0.0, 0.0), ph
        for ph, v in REF_TS2.items():
            assert TS_SELECTOR_TARGETS[ph]['TS2'] == (v, 0.0, 0.0), ph

    def test_c0_zero_is_the_canonical_invariance_marker(self):
        """c0 = 0 and c2 = 0 on every selector tuple (canonical reading
        of the contextual invariance: the arc term vanishes)."""
        for ph, entry in TS_SELECTOR_TARGETS.items():
            for ch, (c1, c0, c2) in entry.items():
                assert c0 == 0.0 and c2 == 0.0, (ph, ch)

    def test_ts_class_values_match_reference(self):
        for ph, v in REF_TS3.items():
            assert TS_CLASS_VALUES[ph]['TS3'] == v, ph
        for ph, v in REF_TS2.items():
            assert TS_CLASS_VALUES[ph]['TS2'] == v, ph

    def test_velar_ts2_not_armed(self):
        """Arbitration (b) NOT armed under 'selector' (near no-op
        measured in the A/B report): no TS2 entry for the velars."""
        for ph in ('g_vel', 'g_pal', 'N', 'k', 'g'):
            assert 'TS2' not in TS_SELECTOR_TARGETS.get(ph, {}), ph
            assert 'TS2' not in TS_CLASS_VALUES.get(ph, {}), ph

    def test_no_ts_entry_for_context_variant_classes(self):
        """Labials/labiodentals/glides carry no TS entry (reference:
        context-variant side — the vocalic blend governs)."""
        for ph in ('p', 'b', 'f', 'v', 'm', 'h'):
            assert ph not in TS_SELECTOR_TARGETS, ph
            assert ph not in TS_CLASS_VALUES, ph


class TestTS1VowelOnly:
    """C0: TS1 inactive (strict vowel-only)."""

    def test_ts1_never_in_selector_table(self):
        for ph, entry in TS_SELECTOR_TARGETS.items():
            assert 'TS1' not in entry, ph

    def test_ts1_never_in_class_values(self):
        for ph, entry in TS_CLASS_VALUES.items():
            assert 'TS1' not in entry, ph

    def test_ts1_not_appended_to_any_selector(self, monkeypatch):
        monkeypatch.setenv('VTL_SYNTH_TS_ACTIVATION', 'selector')
        for ph in TS_SELECTOR_TARGETS:
            sel = get_selector_list(ph, 0.0) or []
            assert 'TS1' not in sel, ph
            idx = _selector_indices(ph, 0.0)
            names = [COVTL_PARAMS[i] for i in idx]
            assert 'TS1' not in names, ph

    def test_ts1_covtl_line_unchanged(self):
        """CO_VTL['TS1'] keeps its shipped polar coefficients."""
        assert CO_VTL['TS1'] == (0.248667, 0.049433, 0.545179)


class TestSelectorRule:
    """C0: the selector mechanism — TS channels join the selector
    under the flag, and the owned endpoints project to the class
    constant for any (rho, theta)."""

    @pytest.mark.parametrize('key,channel', [
        ('s', 'TS3'), ('l', 'TS3'), ('d', 'TS3'), ('n', 'TS3'),
        ('X', 'TS2'), ('R', 'TS2'),
    ])
    def test_channel_joins_selector_under_flag(self, key, channel,
                                               monkeypatch):
        monkeypatch.setenv('VTL_SYNTH_TS_ACTIVATION', 'selector')
        idx = _selector_indices(key, 0.0)
        assert COVTL_PARAMS.index(channel) in idx, (key, channel)

    def test_channels_absent_under_legacy(self, monkeypatch):
        monkeypatch.delenv('VTL_SYNTH_TS_ACTIVATION', raising=False)
        assert _ts_selector_overlay('s') == {}
        idx = _selector_indices('s', 0.0)
        assert COVTL_PARAMS.index('TS3') not in idx

    @pytest.mark.parametrize('key,channel,value', [
        ('s', 'TS3', 1.0), ('l', 'TS3', -1.0), ('d', 'TS3', 0.0),
        ('X', 'TS2', 0.998),
    ])
    def test_owned_endpoint_is_class_constant(self, key, channel, value,
                                              monkeypatch):
        """The overlay projects the class value for ANY (rho, theta) —
        contextual invariance by construction."""
        monkeypatch.setenv('VTL_SYNTH_TS_ACTIVATION', 'selector')
        pidx = COVTL_PARAMS.index(channel)
        for rho, theta in [(1.0, 0.0), (1.1, np.pi), (0.9, 1.5),
                           (1.15, 4.73)]:
            P = _compute_P_consonant(key, rho, theta)
            assert P[pidx] == value, (key, channel, rho, theta)

    def test_aiu_invariance_and_class_conditioning(self, monkeypatch):
        """The value never reads the context. /d/ (270°) -> TS3 = 0 vs
        /T/ (271°) -> +1, and /l/ (7°) -> -1 vs /dZ/ (7°) -> +1: the
        class conditioning, not the arc position, carries the target
        (the orthogonality argument of the A/B report)."""
        monkeypatch.setenv('VTL_SYNTH_TS_ACTIVATION', 'selector')
        for ph in ('s', 'l', 'd', 'X', 'R'):
            assert _ts_selector_overlay(ph), ph
        p3 = COVTL_PARAMS.index('TS3')
        assert _compute_P_consonant('d', 1.10, np.radians(270))[p3] == 0.0
        assert _compute_P_consonant('T', 1.15, np.radians(271))[p3] == 1.0
        assert _compute_P_consonant('l', 1.0, np.radians(7))[p3] == -1.0
        assert _compute_P_consonant('dZ', 1.0, np.radians(7))[p3] == 1.0


class TestAdditiveOverrideGating:
    """R5: under 'selector' the additive TS3_ortho double deck is dead
    (not produced upstream); under 'legacy' it stays (status quo).
    The build-level gating is covered by the isolation test below."""

    def test_policy_contract(self, monkeypatch):
        monkeypatch.delenv('VTL_SYNTH_TS_ACTIVATION', raising=False)
        assert resolve_ts_activation() == 'legacy'
        monkeypatch.setenv('VTL_SYNTH_TS_ACTIVATION', 'selector')
        assert resolve_ts_activation() == 'selector'


class TestFlagGovernance:
    """C0: flag resolution — legacy default, env var, invalid falls
    back with a warning; legacy bit-identity; selector isolation."""

    def test_default_is_legacy(self, monkeypatch):
        monkeypatch.delenv('VTL_SYNTH_TS_ACTIVATION', raising=False)
        assert resolve_ts_activation() == 'legacy'
        assert resolve_ts_activation(None) == 'legacy'

    def test_explicit_overrides_env(self, monkeypatch):
        monkeypatch.setenv('VTL_SYNTH_TS_ACTIVATION', 'selector')
        assert resolve_ts_activation('legacy') == 'legacy'
        assert resolve_ts_activation() == 'selector'

    def test_invalid_warns_and_falls_back(self, monkeypatch):
        monkeypatch.setenv('VTL_SYNTH_TS_ACTIVATION', 'bogus')
        with pytest.warns(UserWarning):
            assert resolve_ts_activation() == 'legacy'
        with pytest.warns(UserWarning):
            assert resolve_ts_activation('nope') == 'legacy'

    def test_legacy_bit_identity_when_flag_off(self, monkeypatch):
        """Under 'legacy' the signal is bit-identical to the shipped
        default: the regression-baseline sha256 tests pin this for the
        full corpus; here on one phrase, the full tract equals."""
        from vtl_synth.core.build_phrase_tract import build_phrase_tract
        monkeypatch.delenv('VTL_SYNTH_TS_ACTIVATION', raising=False)

        def build():
            return build_phrase_tract(
                'asa', phrase_id=1, label='guard', return_data=True,
                verbose=False, output_dir=None)[0]

        t_default = build()
        monkeypatch.setenv('VTL_SYNTH_TS_ACTIVATION', 'legacy')
        t_legacy = build()
        assert np.array_equal(t_default, t_legacy)

    def test_selector_touches_only_governed_columns(self, monkeypatch):
        """Isolation: 'selector' vs 'legacy' may differ ONLY on the
        governed TS columns — TS1 (16) never, VS (6) never."""
        from vtl_synth.core.build_phrase_tract import build_phrase_tract

        def build(policy):
            monkeypatch.setenv('VTL_SYNTH_TS_ACTIVATION', policy)
            return build_phrase_tract(
                'asa', phrase_id=1, label='iso', return_data=True,
                verbose=False, output_dir=None)[0]

        t_leg = build('legacy')
        t_sel = build('selector')
        assert t_leg.shape == t_sel.shape
        # TS1 (16) and VS (6): bit-identical
        assert np.array_equal(t_leg[:, 16], t_sel[:, 16])
        assert np.array_equal(t_leg[:, 6], t_sel[:, 6])
        # TS3 (18): governed on /s/ — reaches exactly +1.0
        assert t_sel[:, 18].max() == pytest.approx(1.0)
        assert t_leg[:, 18].max() > 1.0   # legacy double deck overshoots
