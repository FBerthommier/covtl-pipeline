# SPDX-FileCopyrightText: 2026 Frédéric Berthommier
# SPDX-License-Identifier: GPL-3.0-or-later
# -*- coding: utf-8 -*-
"""
pipeline.py
===========
High-level orchestration: text -> SAMPA -> tract -> WAV -> MP4.

This module is the ``vtl-synth`` counterpart of the reference
repository's ``vtl_pipeline.core.pipeline``.  It keeps the
COVTL synthesis chain (Berthommier COVTL place model,
syltraj syllabic engine, TimedEnvelope source, orthogonal branch,
inter-word pauses) and adds:

  * an optional English g2p front-end (CMUdict -> engine SAMPA);
  * the F0 declination applied by the former ``synthesize_tract.py``;

Usage
-----
    from vtl_synth import Pipeline
    pipe = Pipeline()
    result = pipe.run("this is easy for us", output_dir="./out")

Equivalent command line::

    vtl-synth run "this is easy for us" -o ./out
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np

from vtl_synth.core.assemble_tract import AssembleTract
from vtl_synth.core.build_phrase_tract import build_phrase_tract
from vtl_synth.core.constants import TRACT_SR, SpeakerConfig
from vtl_synth.core.synth import synthesize_audio
from vtl_synth.utils.g2p import text_to_sampa
from vtl_synth.utils.setlang import (
    get_active_profile as _get_active_lang_profile,
    get_profile as _get_lang_profile,
    setlang as _setlang,
    text_to_sampa as _text_to_sampa_lang,
)

# Expressive prosody (v1.1.0, option — default OFF). Non-critical
# import: when unavailable, Pipeline(expressive=True) falls back to
# monotone declination with a warning.
try:
    from vtl_synth.core.syltraj import get_last_build as _get_last_build
    from vtl_synth.utils.prosody_f0 import (
        apply_expressive_f0 as _apply_expressive_f0,
        plan_expressive_text as _plan_expressive_text,
    )
    _EXPRESSIVE_OK = True
except Exception:                                        # pragma: no cover
    _EXPRESSIVE_OK = False

# Sandhi hook (covtl-sandhi, Branch A — option, default OFF).
# Non-critical import: the stub shipped with the hook patch is the
# IDENTITY, so the pipeline stays bit-identical until the Branch B
# rule package is installed — either copied over the stub
# (cp -r sandhi/ vtl_synth/utils/sandhi/) or pip-installed
# (resolved as a top-level 'sandhi' import below).
from vtl_synth.utils import sandhi as _sandhi_pkg
if not getattr(_sandhi_pkg, 'SANDHI_FULL', False):
    try:                                   # pragma: no cover
        import sandhi as _sandhi_full      # pip-installed covtl-sandhi
        _sandhi_pkg = _sandhi_full
    except Exception:
        pass
_SANDHI_LEVELS = _sandhi_pkg.SANDHI_LEVELS
_SANDHI_MODES = _sandhi_pkg.SANDHI_MODES


# ==========================================================================
# Result container
# ==========================================================================

@dataclass
class PipelineResult:
    """Artifacts produced by one Pipeline.run()."""
    sampa: str
    phrases: List[str]
    tract_path: Path
    wav_path: Path
    mp4_path: Optional[Path] = None
    transcript_path: Optional[Path] = None
    polar_path: Optional[Path] = None
    n_frames: int = 0
    duration_s: float = 0.0
    warnings: List[str] = field(default_factory=list)

    @property
    def audio(self) -> np.ndarray:
        """The synthesized audio signal (read back from the WAV)."""
        import wave
        with wave.open(str(self.wav_path), 'rb') as w:
            pcm = np.frombuffer(w.readframes(w.getnframes()), '<i2')
        return pcm.astype(np.float64) / 32768.0


# ==========================================================================
# Helpers (ported verbatim from the former root synthesize_tract.py)
# ==========================================================================

def label_of(phrase: str) -> str:
    """Short label for a phrase."""
    keep = ''.join(ch if (ch.isalnum() or ch == '.') else '_'
                   for ch in phrase)
    return keep[:30].strip('_') or 'phrase'


# ==========================================================================
# Label sanitization (audit N3, 2026-11-07)
# ==========================================================================
# An explicit ``label`` becomes a FILE STEM: the engine writes
# ``out_dir / f'{stem}.wav'`` (plus .tract/.txt/.polar and
# ``phrases/001_{stem}_1.tract``).  A label such as
# ``..\..\trav_poc`` used to be taken verbatim -- writing OUTSIDE
# out/ on Windows (relative path traversal).  The guard below:
#   * REJECTS path separators '/', '\', ':' (traversal + Windows
#     drive letters / NTFS alternate data streams) with a
#     ValueError -- the caller (bridge, CLI) surfaces it instead
#     of writing outside the output directory;
#   * maps every other character outside [A-Za-z0-9_.-] to '_'
#     (neutralizes glob metacharacters '*'/'?'/'[' -- a label '*'
#     would have made a downstream ``glob(f'{stem}.*')`` match
#     every file of the directory -- as well as control chars).
# Dots are KEPT: the engine's own label_of keeps them
# ('ta~.a~ta' -> 'ta_.a_ta'), so explicit labels stay consistent.
_LABEL_SEPARATORS = re.compile(r'[\\/:]')
_LABEL_SAFE = re.compile(r'[^A-Za-z0-9_.\-]')


def sanitize_label(label: str) -> str:
    """Validates and sanitizes an explicit output label (N3)."""
    if _LABEL_SEPARATORS.search(label):
        raise ValueError(
            f"label must not contain path separators ('/', '\\', ':'): "
            f"{label!r}")
    return _LABEL_SAFE.sub('_', label)


# ==========================================================================
# Speaker resolution (audit N1, 2026-11-07)
# ==========================================================================

def resolve_speaker(speaker):
    """Registry lookup for a speaker name -- the N1 fix.

    Returns ``(canonical_name, speaker_file_path, f0_default)``
    for a REGISTERED speaker (case-insensitive: 'JD3' resolves
    to 'jd3'); ``None`` when the registry is unavailable
    (degraded mode: the name stays a decorative label and f0
    follows the installed constants -- the historical
    behaviour); RAISES ``ValueError`` for an unknown name: the
    former silent acceptance (any string, jd3 audio, happy
    'job done') disappears.

    Two layers follow the resolved speaker PER REQUEST, inside
    the same process:
      * the orthogonal branch (VS/VO/TRX/TRY/TS3) reads the
        registered ``.speaker`` file (``speaker_file`` returned
        here, forwarded to ``build_phrase_tract``);
      * ``f0`` (the registry carries each speaker's
        ``f0_default``).
    The geometry/constants layer and the audio anatomy (wheel
    resource loaded at DLL import) remain process-global: a
    FULL speaker swap still goes through ``install_speaker.py``
    + restart (the wheel exposes no hot reload -- see
    speaker_registry.py).
    """
    try:
        from vtl_synth.core import speaker_registry as sr
    except Exception:                                # pragma: no cover
        return None
    if not sr.registry_available():
        return None
    names = sr.list_speakers()
    wanted = str(speaker).strip().lower()
    for name in names:
        if name.lower() == wanted:
            entry = sr.get_entry(name)
            try:
                spk_file = str(sr.speaker_file_path(name))
            except Exception:                        # pragma: no cover
                spk_file = None
            f0 = entry.get('f0_default')
            return (name, spk_file,
                    float(f0) if f0 is not None else None)
    raise ValueError(
        f"unknown speaker {speaker!r} -- registered: {names} "
        "(vtl_synth/data/speakers/registry.json; a full speaker "
        "swap also needs install_speaker.py + restart)")


def apply_f0_declination(glott400: np.ndarray,
                         f0_base: float = 102.216,
                         onset_gain: float = 1.03,
                         final_gain: float = 0.85,
                         ) -> np.ndarray:
    """Applies a declarative declination to the glottis F0 contour.

    French declarative F0 contour (reference: Jun & Fougeron 2002):
      1. Initialization at the base level
      2. Slight initial peak (+3%)
      3. Progressive declination across the phrase
      4. Low final fall (-15%)

    Detects phrase boundaries from the silences in rel_amp
    (rel_amp < 0.1 for > 80 frames = 200 ms @400 Hz).

    Modifies glott400 in place (column 0 = f0).
    """
    n = len(glott400)
    if n < 40:
        return glott400
    voiced = glott400[:, 6] > 0.1  # rel_amp > 0.1 = voiced

    # --- detect phrases: voiced spans separated by silences ---
    phrase_starts = []
    phrase_ends = []
    in_voice = False
    voice_start = 0
    gap = 0
    for t in range(n):
        if voiced[t]:
            if not in_voice:
                in_voice = True
                voice_start = t
            gap = 0
        else:
            if in_voice:
                gap += 1
                if gap > 80:  # 200 ms of silence = end of phrase
                    if voice_start < t - gap:
                        phrase_starts.append(voice_start)
                        phrase_ends.append(t - gap)
                    in_voice = False
    if in_voice:
        phrase_starts.append(voice_start)
        phrase_ends.append(n)

    for ps, pe in zip(phrase_starts, phrase_ends):
        if pe - ps < 40:
            continue
        # contour: linear declination onset -> final
        progress = np.linspace(0, 1, pe - ps)
        decl = onset_gain + (final_gain - onset_gain) * progress
        # smooth the onset (contour attack, no jump)
        ramp_len = min(10, len(decl) // 5)
        if ramp_len > 0:
            decl[:ramp_len] = np.linspace(1.0, decl[ramp_len - 1], ramp_len)
        glott400[ps:pe, 0] = f0_base * decl

    return glott400


def _write_wav_09(audio: np.ndarray, wav_path: Path) -> float:
    """Write a 44.1 kHz 16-bit mono WAV, normalized to 0.9 (legacy
    behaviour of synthesize_tract.py)."""
    audio = np.asarray(audio, dtype=np.float64)
    peak = float(np.max(np.abs(audio)))
    if peak > 0:
        audio = audio / peak * 0.9
    pcm = (audio * 32767).astype('<i2')
    import wave
    with wave.open(str(wav_path), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(pcm.tobytes())
    return len(audio) / 44100.0


# ==========================================================================
# Pipeline
# ==========================================================================

class Pipeline:
    """Text -> tract -> audio (+ video) orchestrator.

    Parameters
    ----------
    f0_hz, speaker, engine, use_orthogonal :
        Engine configuration, passed through to
        :func:`build_phrase_tract` (defaults = validated
        settings: JD3 speaker, syl engine, orthogonal branch on).
        ``f0_hz=None`` (default) resolves to ``f0_default`` of the
        installed constants — i.e. the active speaker of the registry
        (see vtl_synth.core.speaker_registry).
        Since the N1 fix (2026-11-07) ``speaker`` is VALIDATED
        against the registry (case-insensitive; unknown name →
        ValueError) and two layers follow it per request inside
        the same process: the orthogonal branch reads the
        registered ``.speaker`` file, and ``f0_hz=None`` resolves
        to the REQUESTED speaker's registry ``f0_default``
        (identical to the previous behaviour when the requested
        speaker IS the active one). Geometry/constants and the
        audio anatomy (wheel resource) remain process-global —
        full swap: ``install_speaker.py`` + restart.
    lang :
        Active language profile (language pack; default ``en`` =
        the CMUdict gateway, i.e. the historical behaviour).
    t_cons_ms, t_voy_ms :
        Consonant / vowel gesture duration (ms).
    pause_short_ms, pause_long_ms :
        Inter-word (space) and end-of-sentence ('|') pause duration.
    expressive : bool
        Expressive prosody (v1.1.0): syntactic breathing (short
        pauses at block boundaries — no chain of coarticulated
        words longer than ``max_chain_words``) and a sculpted F0
        contour (pitch accents on accented syllables, per-block
        attack reset, nuclear fall). DEFAULT OFF: bit-identical
        outputs to monotone mode. Only acts on the glottal f0
        column and pause durations — never on the tract.
        Requires ``use_g2p=True`` (phonetic input has no
        syntactic structure).
    sandhi : str
        Cross-word sandhi level (covtl-sandhi, default ``'off'``) —
        a monotone coverage filter over the language's rule set:
        ``'minimal'`` (categorical, exceptionless rules only),
        ``'standard'`` (recommended; for fr/it/es/pt/de equals the
        historical 5-language liaison patch), ``'careful'
        (hyperarticulate register: fr style soutenu, de boundary
        before function words too). fr: liaison (faut il ->
        fo.til), en: a->an + onset linking (far away -> fa.R@.we),
        it: raddoppiamento + euphonic d, es: enlace + y->e/o->u,
        pt: encadeamento + EP voicing, de: Glottalversatz. Needs the
        Branch B rule package; without it the option degrades to
        ``'off'`` with a printed warning and bit-identical outputs.
        Requires ``use_g2p=True``.
    sandhi_mode : str
        Sandhi implementation (default ``'g2p'``): ``'g2p'`` =
        liaison-aware language gateway (recommended), ``'post'`` =
        SAMPA post-processor with the base g2p untouched, ``'pre'``
        = orthographic rewrite before the g2p (no-op with a warning
        for de/en — the phenomenon has no spelling).
    """

    def __init__(self,
                 f0_hz: Optional[float] = None,
                 speaker: str = 'JD3',
                 engine: str = 'syl',
                 use_orthogonal: bool = True,
                 t_cons_ms: Optional[float] = None,
                 t_voy_ms: Optional[float] = None,
                 pause_short_ms: Optional[float] = None,
                 pause_long_ms: Optional[float] = None,
                 lang: str = 'en',
                 expressive: bool = False,
                 sandhi: str = 'off',
                 sandhi_mode: str = 'g2p',
                 tag_overrides: Optional[Dict[str, Dict]] = None):
        # None -> f0_default of the installed constants, i.e. the active
        # speaker of the registry (D14 fix: was the hardcoded JD3
        # literal 102.216; JD3 behaviour is unchanged since its
        # f0_default is 102.216).
        # Speaker resolution (audit N1, 2026-11-07): validate and
        # resolve the name against the registry. Per request, in
        # process: the orthogonal branch reads the registered
        # .speaker file (self.speaker_file) and f0_hz=None follows
        # the REQUESTED speaker's registry f0_default (identical
        # to the legacy value when the requested speaker IS the
        # active one). Geometry/constants and the audio anatomy
        # (wheel resource, loaded at import) stay process-global;
        # a full swap remains install_speaker.py + restart.
        # Unknown name -> ValueError (the former silent acceptance
        # of any string with jd3 audio disappears). Registry
        # unavailable -> historical label semantics, unchanged.
        _resolved = resolve_speaker(speaker)      # raises on unknown
        if f0_hz is None:
            f0_hz = (_resolved[2] if _resolved is not None
                     and _resolved[2] is not None
                     else SpeakerConfig().f0_default)
        self.f0_hz = f0_hz
        self.speaker = _resolved[0] if _resolved is not None else speaker
        self.speaker_file = _resolved[1] if _resolved is not None else None
        self.engine = engine
        self.use_orthogonal = use_orthogonal
        # Multilingual support (language pack v1.0.7, merged with the
        # multi-speaker branch 2026-09-15): the active language profile
        # is selected at construction time. The g2p dispatch and the
        # F0 declination gains are taken from the profile; when
        # t_cons_ms / t_voy_ms / pause_*_ms are None (the CLI passes
        # explicit values), the LangProfile defaults apply.
        self.lang = lang
        try:
            _setlang(lang)
        except LookupError as exc:
            raise ValueError(str(exc)) from exc
        _profile = _get_lang_profile(lang)
        self._lang_profile = _profile
        if t_cons_ms is None:
            t_cons_ms = _profile.t_cons_ms if _profile is not None else 100.0
        if t_voy_ms is None:
            t_voy_ms = _profile.t_voy_ms if _profile is not None else 80.0
        if pause_short_ms is None:
            pause_short_ms = (_profile.pause_short_ms
                              if _profile is not None else 200.0)
        if pause_long_ms is None:
            pause_long_ms = (_profile.pause_long_ms
                             if _profile is not None else 320.0)
        self.t_cons_ms = t_cons_ms
        self.t_voy_ms = t_voy_ms
        self.pause_short_ms = pause_short_ms
        self.pause_long_ms = pause_long_ms
        # Expressive prosody (v1.1.0, default OFF)
        self.expressive = bool(expressive)
        self._expressivity = getattr(_profile, 'expressivity', None)
        if self.expressive:
            if not _EXPRESSIVE_OK:
                print('[pipeline] prosody_f0 unavailable: '
                      'falling back to monotone declination')
                self.expressive = False
            elif self._expressivity is None:
                print(f'[pipeline] no expressive profile for '
                      f'{lang!r}: falling back to monotone declination')
                self.expressive = False

        # Sandhi hook (covtl-sandhi Branch A, default OFF)
        self.sandhi = str(sandhi or 'off').lower()
        self.sandhi_mode = str(sandhi_mode or 'g2p').lower()
        if self.sandhi not in _SANDHI_LEVELS:
            raise ValueError(
                f"sandhi must be one of {'/'.join(_SANDHI_LEVELS)}, "
                f"got {sandhi!r}")
        if self.sandhi_mode not in _SANDHI_MODES:
            raise ValueError(
                f"sandhi_mode must be one of "
                f"{'/'.join(_SANDHI_MODES)}, got {sandhi_mode!r}")
        if self.sandhi != 'off' and not _sandhi_pkg.SANDHI_FULL:
            print('[pipeline] covtl-sandhi rule package (Branch B) '
                  'not installed: sandhi falls back to off')
            self.sandhi = 'off'

        # Level-C phonetic tag overrides (wave-4 enveloppe fix, redo of
        # 269b23a): forwarded to build_phrase_tract → TagInterpreter, so
        # the phonation modes (breathy/creaky/whisper) are reachable from
        # the Pipeline API — the reading gap of the first fix: the events
        # were built but nothing upstream could drive them.
        # Keys are CONVERTED segment keys ('@' for a vowel — cf. bfc19bb),
        # values are tag dicts, e.g. {'@': {'voicing': 'breathy'}}.
        self.tag_overrides = dict(tag_overrides) if tag_overrides else None

    # ------------------------------------------------------------------
    # Full chain
    # ------------------------------------------------------------------

    def run(self,
            text: str,
            output_dir: str = 'out',
            use_g2p: bool = True,
            video: bool = True,
            fps: int = 25,
            scale: int = 2,
            label: Optional[str] = None,
            polar: bool = False,
            sampa_guard: Optional[str] = None,
            display_schwa_route: bool = False) -> PipelineResult:
        """Synthesize ``text`` into .tract + .wav (+ .mp4).

        Parameters
        ----------
        text : str
            English text (g2p applied) or engine SAMPA when
            ``use_g2p=False``; phrases separated by '|' or sentence
            punctuation.
        output_dir : str
            Output directory (created; default ``out``).
        use_g2p : bool
            Convert orthographic English through CMUdict.
        video : bool
            Also render the sagittal MP4 (needs Pillow +
            imageio-ffmpeg).
        label : str, optional
            File stem (default: derived from the first phrase).
            Validated/sanitized since the N3 fix (2026-11-07): no
            path separators (ValueError), other unsafe characters
            map to '_' (glob metacharacters neutralized); dots are
            kept, as in the engine's own label_of.
        sampa_guard : str, optional
            Input guard policy (CORRECTIONS v2.1 s.2): 'warn'
            (default), 'error' or 'off'; ``None`` resolves through
            the ``VTL_SAMPA_GUARD`` environment variable.
        display_schwa_route : bool
            Display-only toggle for the ``.polar`` export (schwa
            audit 2026-11-24): when True the drawn vocalic branch
            shows the routed dep → @ → arr legs of the closing VV
            arcs; False (default) draws the legacy direct arcs. The
            MOTOR routing of those arcs is unconditional — this flag
            never changes audio, .tract or baselines.
        """
        from vtl_synth.core.speaker_registry import announce
        announce(f0_used=self.f0_hz)

        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        warnings: List[str] = []
        expressive = self.expressive and use_g2p
        if self.expressive and not use_g2p:
            warnings.append(
                'expressive mode ignored: phonetic input '
                '(use_g2p=False) has no syntactic structure')
            print(f'[pipeline] {warnings[-1]}')
        # --- Sandhi hook (covtl-sandhi, option — default off) -------
        # Resolve the level for THIS run: off for phonetic input (no
        # orthography) and for languages without a rule module —
        # every degradation is a printed warning, never a silent
        # change. The hook rewrites text / SAMPA only, never the
        # engine; the inserted key is never a syllable nucleus, so
        # the expressive F0 plans stay aligned.
        sandhi = self.sandhi
        sandhi_mode = self.sandhi_mode
        if sandhi != 'off':
            if not use_g2p:
                warnings.append(
                    'sandhi ignored: phonetic input '
                    '(use_g2p=False) has no orthography')
                print(f'[pipeline] {warnings[-1]}')
                sandhi = 'off'
            elif not _sandhi_pkg.sandhi_supported(self.lang):
                warnings.append(
                    f'sandhi {sandhi!r} ignored: no rule module for '
                    f'{self.lang!r} '
                    f"({'/'.join(sorted(_sandhi_pkg.SANDHI_LANGS))})")
                print(f'[pipeline] {warnings[-1]}')
                sandhi = 'off'
        _g2p = getattr(self._lang_profile, 'g2p_callable', None)
        if sandhi != 'off' and sandhi_mode == 'pre' and use_g2p:
            # Mode PRE: rewrite the orthographic text BEFORE the g2p
            # stage — both the monotone and the expressive path get
            # it (the respelled porteur becomes one word of the plan).
            text = _sandhi_pkg.sandhi_rewrite_text(
                self.lang, text, _g2p, sandhi, warnings)
        expressive_plans = None
        if expressive:
            # Syntactic breathing + accent plan: the assembled
            # SAMPA is the language g2p's, split into breath
            # groups by the '%' marker.
            plan_g2p = self._lang_profile.g2p_callable
            if sandhi != 'off' and sandhi_mode == 'g2p':
                # the sandhi gateway owns the g2p view: per-word
                # calls return the oracle tokens of the language
                # module (closed-class fixes for fr, identity for
                # the other profiles)
                plan_g2p = lambda w, warnings=None, **kw: \
                    _sandhi_pkg.sandhi_oracle(self.lang, w, _g2p)
            sampa, expressive_plans = _plan_expressive_text(
                text, self.lang, plan_g2p,
                self._expressivity, warnings)
            if sandhi != 'off' and sandhi_mode in ('g2p', 'post'):
                # never inserts across a '%' breath pause; the F0
                # plans stay aligned (a consonant is not a nucleus)
                sampa = _sandhi_pkg.apply_sandhi_sampa(
                    self.lang, text, sampa, _g2p, sandhi, sandhi_mode,
                    warnings)
        elif use_g2p:
            # Dispatch via the language registry (language pack): the
            # active profile (set at __init__ time via lang) selects
            # the appropriate g2p callable (en = CMUdict gateway).
            if sandhi != 'off' and sandhi_mode == 'g2p':
                sampa = _sandhi_pkg.apply_sandhi_text(
                    self.lang, text, _g2p, sandhi, 'g2p', warnings)
            else:
                sampa = _text_to_sampa_lang(text, warnings)
                if sandhi != 'off' and sandhi_mode == 'post':
                    sampa = _sandhi_pkg.apply_sandhi_text(
                        self.lang, text, _g2p, sandhi, 'post', warnings)
        else:
            sampa = text.strip()
        phrases = [p.strip() for p in sampa.split('|') if p.strip()]
        if not phrases:
            raise ValueError(f'no phonetic content in: {text!r}')
        if expressive_plans is not None and \
                len(expressive_plans) != len(phrases):
            # guard: the plan and the SAMPA must stay aligned
            expressive_plans = None

        # File stem from the *original* text (not the SAMPA), so that
        # "this is easy for us" -> this_is_easy_for_us.tract.
        # N3 (audit 2026-11-07): an EXPLICIT label is validated and
        # sanitized before it becomes a stem -- the engine writes
        # out_dir / f'{stem}.wav' (+ .tract/.txt/.polar and
        # phrases/001_{stem}_1.tract), so '..\..\trav_poc' used
        # to write OUTSIDE out/ on Windows. Separators raise
        # ValueError; other unsafe characters map to '_'.
        if label is not None:
            label = sanitize_label(label)
        stem = (label or label_of(text)).rstrip('._') or 'output'
        # Conversion ms -> gesture steps (1 step = 10 ms @100 Hz)
        t_cons_steps = max(1, round(self.t_cons_ms / 10.0))
        t_voy_steps = max(1, round(self.t_voy_ms / 10.0))

        all_tracts, all_glottis, all_audio = [], [], []
        pause_breath_ms = None
        if self.expressive and self._expressivity is not None:
            pause_breath_ms = self._expressivity.pause_breath_ms
        for pi, phrase in enumerate(phrases):
            # probe12 (audit 2026-12-04): the SAMPA guard reports the
            # unknown symbols it drops through the Python warnings
            # channel (inside build_phrase_tract), while
            # PipelineResult.warnings only carried the g2p/sandhi
            # diagnostics. Capture the channel here so both arrive in
            # the same list; engine behaviour is untouched.
            import warnings as _py_warnings
            with _py_warnings.catch_warnings(record=True) as caught:
                _py_warnings.simplefilter('always')
                tract400, glott400 = build_phrase_tract(
                    phrase,
                    phrase_id=pi + 1,
                    label=f'{stem}_{pi + 1}',
                    output_dir=str(out_dir / 'phrases'),
                    f0_hz=self.f0_hz,
                    speaker=self.speaker,
                    speaker_file=self.speaker_file,  # N1: ortho layer
                    use_orthogonal=self.use_orthogonal,
                    return_data=True,
                    sampa_guard=sampa_guard,
                    verbose=False,
                    t_cons=t_cons_steps,
                    t_voy=t_voy_steps,
                    pause_short_ms=self.pause_short_ms,
                    pause_long_ms=self.pause_long_ms,
                    pause_breath_ms=pause_breath_ms,
                    tag_overrides=self.tag_overrides,
                )
            seen = set(warnings)
            for _w in caught:
                if not issubclass(_w.category, UserWarning):
                    continue  # keep DeprecationWarning etc. off the list
                msg = f'phrase {pi + 1}: {_w.message}'
                if msg not in seen:
                    seen.add(msg)
                    warnings.append(msg)
                    # catch_warnings(record=True) suppresses the default
                    # stderr display; re-emit on stderr so CLI users
                    # keep seeing the guard diagnostics as before.
                    import sys
                    print(f'[pipeline] {warnings[-1]}', file=sys.stderr)
            # F0 prosody: expressive (pitch accents + attack resets +
            # nuclear fall, plan aligned on the syltraj blocks) or
            # monotone declination (language pack: gains of the
            # active profile).
            applied = False
            if expressive and expressive_plans is not None:
                last_build = _get_last_build()
                applied = _apply_expressive_f0(
                    glott400,
                    f0_base=self.f0_hz,
                    onset_gain=self._lang_profile.onset_gain,
                    final_gain=self._lang_profile.final_gain,
                    expr=self._expressivity,
                    chunk_plans=expressive_plans[pi],
                    block_info=last_build['block_info'],
                )
            if not applied:
                if self._lang_profile is not None:
                    glott400 = apply_f0_declination(
                        glott400,
                        f0_base=self.f0_hz,
                        onset_gain=self._lang_profile.onset_gain,
                        final_gain=self._lang_profile.final_gain,
                    )
                else:
                    glott400 = apply_f0_declination(glott400, self.f0_hz)
            all_tracts.append(tract400)
            all_glottis.append(glott400)
            all_audio.append(np.asarray(
                synthesize_audio(tract400, glott400), dtype=np.float64))

        tract_all = np.vstack(all_tracts)
        glott_all = np.vstack(all_glottis)
        audio_all = np.concatenate(all_audio)

        tract_path = out_dir / f'{stem}.tract'
        wav_path = out_dir / f'{stem}.wav'
        transcript_path = out_dir / f'{stem}.txt'
        polar_path = out_dir / f'{stem}.polar'

        AssembleTract.write_tract_file(
            tract_all, glott_all, str(tract_path), sr=int(TRACT_SR))
        duration_s = _write_wav_09(audio_all, wav_path)
        transcript_path.write_text(sampa + '\n', encoding='utf-8')

        result = PipelineResult(
            sampa=sampa,
            phrases=phrases,
            tract_path=tract_path,
            wav_path=wav_path,
            transcript_path=transcript_path,
            n_frames=int(tract_all.shape[0]),
            duration_s=duration_s,
            warnings=warnings,
        )

        if polar:
            # Intermediate .polar file: 100 Hz polar trajectories +
            # phoneme targets + per-phoneme timing, re-run with the
            # same engine parameters as the synthesis above (so the
            # .polar timeline matches the .tract / audio timeline).
            # display_schwa_route is the display-only toggle of the
            # closing-VV schwa routing (audit 2026-11-24): the motor
            # routing above is unconditional.
            from vtl_synth.video.polar_video import build_polar, write_polar
            polar_data = build_polar(
                phrases, t_cons=t_cons_steps, t_voy=t_voy_steps,
                pause_short_ms=self.pause_short_ms,
                pause_long_ms=self.pause_long_ms,
                display_schwa_route=display_schwa_route)
            write_polar(polar_path, polar_data)
            result.polar_path = polar_path

        if video:
            if polar:
                from vtl_synth.video.polar_video import make_polar_video
                result.mp4_path = make_polar_video(
                    tract_path, polar_path, wav_path=wav_path,
                    out_path=out_dir / f'{stem}.mp4',
                    fps=fps, scale=scale,
                    work_dir=out_dir / 'temp_video')
            else:
                result.mp4_path = self.tract_to_mp4(
                    tract_path, wav_path,
                    out_path=out_dir / f'{stem}.mp4',
                    fps=fps, scale=scale,
                    work_dir=out_dir / 'temp_video')
        return result

    # ------------------------------------------------------------------
    # Audio only
    # ------------------------------------------------------------------

    def text_to_wav(self, text: str, output_dir: str = 'out',
                    use_g2p: bool = True,
                    label: Optional[str] = None,
                    sampa_guard: Optional[str] = None) -> PipelineResult:
        """Same as :meth:`run` without the video step."""
        return self.run(text, output_dir=output_dir, use_g2p=use_g2p,
                        video=False, label=label, sampa_guard=sampa_guard)

    # ------------------------------------------------------------------
    # Video from existing files
    # ------------------------------------------------------------------

    @staticmethod
    def tract_to_mp4(tract_path, wav_path=None, out_path=None,
                     fps: int = 25, scale: int = 2, work_dir=None) -> Path:
        """Render a sagittal MP4 from an existing .tract (+ .wav).

        Port of the former root ``make_video.py``.
        """
        from vtl_synth.video.encoder import encode_mp4
        from vtl_synth.video.renderer import read_tract, render_frames

        tract_path = Path(tract_path)
        out_path = Path(out_path) if out_path is not None \
            else tract_path.with_suffix('.mp4')
        data, sr = read_tract(tract_path)
        png_dir, n_frames = render_frames(
            data, sr, fps=fps, scale=scale, work_dir=work_dir)
        mp4 = encode_mp4(png_dir, out_path, fps=fps, wav_path=wav_path)
        print(f'video: {mp4} ({n_frames} frames @{fps} Hz, '
              f'{mp4.stat().st_size / 1e6:.1f} MB)')
        return mp4
