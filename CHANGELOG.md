# Changelog

All notable changes to this package are documented here.
Format: Keep a Changelog — https://keepachangelog.com/

## [Unreleased]

### Changed
- **Without-hold pause timing (`PAUSE_HOLDS=False`, both engines)** — the
  attack/decay hold plateaus around inter-word pauses are removed by
  default in the legacy engine (`trajectory.py`, path A) and in the
  `syl` engine (`syltraj.py`, path B); the vowel nucleus plateau
  (`t_voy`) is untouched.  Intentional audible change: regression
  baselines regenerated (`--force`); 3 structural tests made
  conditional on `PAUSE_HOLDS`; prosody re-anchors added so the
  phrase-final nuclear fall completes inside the voiced signal.
  Measured on `dad bad`: path A −320 ms, path B −118 ms; full phrase
  table, quality benchmark (DTW spectral distance ≤ 1.0 dB, no clicks;
  median voiced F0 +5–7 % documented) and 9 before/after WAV pairs
  under `examples/without_hold/`.  Full write-up:
  `docs/PAUSE_HOLDS.md`.  Set `PAUSE_HOLDS = True` in BOTH modules +
  regenerate baselines to restore upstream.


## [1.2.7] - 2026-12-11

### Fixed

- Documentation of the legacy TS3 additive path (extensive-test
  campaign, 2026-12-09): three anomalies detected by the pre-commit
  campaign are now documented at their exact sites. (1) The
  `t_cons`/`t_voy` parameters of `build_phrase_tract` (engine='syl')
  are STEPS of 10 ms, not milliseconds â€” the docstring wrongly said
  "(ms)" (passing t_cons=160 means a 1600 ms arc; the historical
  'T160' setting is t_cons=16); docstring-only fix, no signal change.
  (2)+(3) Under `ts_activation='legacy'` ONLY, the additive TS3_ortho
  override is applied at the parser segment clock â€” which lags the
  realized polar arc (~62-145 ms vs ~300-410 ms on the /pV-C-Vp/
  probe, same parser-clock discrepancy as the glottal shape events) â€”
  and also resolves labial closures from the JD contextual shapes
  (+0.149 in /a/), adding a spurious off-arc bump on /p b m/ in /a i/
  context. Both are DOCUMENTED on `OrthogonalBranch.
  get_orthogonal_trajectories` / `get_ts3_for_phoneme` (comments
  only, no signal change): 'legacy' is the frozen bit-identical
  reference pinned by the regression baselines and the flag
  contract, and the 'selector' policy (Remark 5) removes both
  anomalies by construction. Measurements: the 2026-12-09 extensive
  campaign (84/84 legacy bit-identity, P1 isolation, /aba//ibi/
  artifact attribution, P3 arc-region check).
- Tongue-root trace (audit TRX/TRY, 2026-12-08): the written `.tract`
  files kept `TRX = TRY = 0` for every speaker â€” correct for the
  assembled arrays (the COVTL core delegates the root to VTL,
  `AUTO_PARAMS`) but misleading as a TRACE: for auto-ON speakers
  (jd3/s1/s2, `<root automatic_calc="1"/>`) VTL recomputes the root
  on every frame and the flat columns read as Â« the root never
  moves Â», while for m01/w02 (`automatic_calc="0"`) the root is
  genuinely frozen at the neutral position (calibrated choice, D25 â€”
  unchanged by this fix). `write_tract_file` now injects the
  EFFECTIVE root positions (post automatic calculation, post
  restriction, via `vtlInputTractToLimitedTract` â€” new module
  `vtl_synth/core/root_auto.py`) for auto-ON speakers only; the CLI
  `run` summary prints the status on a new `racine` line.
  Non-regression guarantees (tests/test_root_auto.py, 17 tests):
  the assembled arrays keep the historical zeros (audio path and
  regression baselines hash the arrays, not the file â€” baselines
  stay green WITHOUT regeneration), the written values are
  replay-neutral (under auto-ON the DLL ignores the input root:
  bit-identical `synth_block` output), auto-OFF speakers keep the
  legacy zeros, and any trust issue (wheel unavailable, wheel
  speaker != registry active speaker after an interrupted
  install_speaker.py) degrades to the legacy zeros with a logged
  warning. Docs: docs/SPEAKERS.md Â§7 (convention + per-speaker
  switch state + recalibration policy); the m01/w02 activation
  decision requires the campaign protocol
  `scripts/root_auto/campagne_recalibration.py` (visit of the five
  speakers + ON/OFF trial with closure/formant gates, JSON report).
- Speaker registry: `jd3_constants.py` (the registry's jd3 constants
  source) had drifted from the shipped default `core/constants.py` â€”
  it still carried the palatal `'j'` entry (1.22, 1Â°) removed by the
  FIX-2 audit (2026-09-17, shadowed duplicate key) plus older Glide
  comments. Because the wheel installs `core/constants.py` verbatim,
  every FRESH `pip install covtl-synth` reported
  `!! CONSTANTS INCONSISTENCY (constants.py 8bebcd77ad38 != active
  speaker source 5998296f09c8) â€” rerun install_speaker.py` although
  the effective synthesis was unchanged (the stale `'j'` was shadowed
  by the Glides entry in both files). `jd3_constants.py` is now
  canonically identical to the shipped default (canonical hash
  8bebcd77ad38): palatal `'j'` entry removed (NB comment kept), Glide
  comments re-aligned, `registry.json` hashes
  (`jd3.constants_sha256`, `_meta.jd3_constants_reference_sha256`)
  regenerated (60345bdd009b0195â€¦), `_meta.note` updated.
  `test_speaker_registry.JD3_CONSTANTS_HASH_PREFIX` re-pinned.
  **New guard:** `test_jd3_source_matches_shipped_default` asserts
  canonical equality between the registry's jd3 source and the
  shipped `core/constants.py` â€” the missing sensor that let the
  FIX-2 drift stay silent for 2026-09-17 â†’ 2026-12-04; any future
  edit to one file without the other now fails CI and blocks the
  release.
  No synthesis change: 106 targeted tests pass (registry, resolution,
  version coherence, notation, sampa guard, schwa waypoint,
  trajectory, glottal classification). **To ship in the next
  TestPyPI â†’ PyPI wave** so fresh installs are clean.

## [1.2.4] - 2026-11-26

### Changed

- Engine (VV arcs, schwa): closing vowel-vowel background arcs now keep
  their DIRECT path with a probe-tuned SOFT RECTIFICATION instead of
  the two-half-arc routing through the schwa waypoint (audit
  2026-11-26). The 2026-11-24 routing put a stationary schwa at the leg
  junction â€” each half-arc is a full cos^Pexp sigmoid with zero
  endpoint velocity, so at the production D=4 the motor states were
  [dep, @, @, arr]: half the diphthong frozen on the exact P(@) state,
  an unjustified pause on the schwa (f2 plateau; Â« buib Â» heard
  Â« buiÉ™b Â»). The rectification keeps the direct arc and pulls ONLY
  the tongue-height columns of `VV_RECTIFY_SELECTOR` (TCY, TBY â€” the
  constriction-forming parameters; the 12 other parameters follow the
  direct glide, no rerouting) toward the schwa values with a sinÂ² bump
  exactly zero at the endpoints (anchors bit-exact): amplitude s is
  tuned by the closure probe (smallest value of `VV_RECTIFY_STEPS`
  opening the corridor â‰¥ 0.18 cmÂ²). Measured: iu opens 0.062 â†’ 0.229
  cmÂ² at s = 0.3; all 8 closing pairs of the 132-pair sweep (10 at the
  fine D=12 sampling) open at s â‰¤ 0.3 â€” zero fallback; the trajectory
  never stalls (min |dP| 0.05 > 0 at D=12, no repeated state, never
  approaches P(@)); Hausdorff(buib, buaib) = 1.0 (criterion â‰¥ 0.40).
  The 2026-11-24 two-leg routing survives as the FALLBACK when no
  amplitude opens the corridor (block vowel_key '@'). `SylBlock` gains
  `rectify_s` (0 = direct/fallback legs, > 0 = rectified amplitude).
  Tests: `test_schwa_waypoint.py` rewritten (rectification structure,
  fallback legs, display ON/OFF, acoustic criteria) â€” 534 passed /
  3 skipped (baselines untouched: no in-word closing VV pair in the
  corpus).

## [1.2.3] - 2026-11-24

### Changed

- Engine (schwa): `VOWEL_TARGETS['@']` moved from the polar centroid
  (0.7167, Ï€) of 2026-09-04 to the INTERIOR mid-central (0.580, Ï€)
  (audit 2026-11-24). Global change as planned in RELEASING.md: the
  closing-VV-arc waypoint (`syl._vv_waypoint`) and the '@' phoneme
  entry of the .polar manifest follow the target; s1/s2 speaker
  constants follow the jd3 scheme (m01/w02 keep their own
  multi-criteria schwa). Routing is MANDATORY and unconditional â€” it
  is the physics validated by the audit. Rationale: the centroid
  radius placed the waypoint near the open-central periphery, so the
  routed Â« buib Â» (uâ†’i) trajectory hugged the /a/ meridian and
  mimicked Â« buaib Â» (Hausdorff 0.283 on the polar disk); at
  Ï = 0.580 the corridor crosses at quasi-constant aperture
  (Ï 0.55 â†’ 0.58 â†’ 0.60, single sigmoid glide), the dissimilarity
  rises to H = 0.42 and every routed leg of the 10 closing pairs
  stays â‰¥ 0.170 cmÂ² (probe), above the /u/ plateau (0.152). Acoustic
  anchor: Ï 0.580 = F1 620 / F2 1463 Hz measured (ref 600/1400, cf.
  lang_blocks calibration passes).
- Polar display (OPTIONAL toggle, default OFF): `polar_video` gains
  `_vv_probe` + `display_schwa_route` â€” the .polar re-run hooks the
  VV closure probe like the motor chain and draws the routed
  dep â†’ @ â†’ arr legs ONLY when the flag is ON (CLI
  `--display-schwa-route` on `run --polar` and `polar-build`,
  console payload/checkbox); OFF (default) draws the legacy direct
  arc, byte-identical to the .polar of the pre-audit revision. The
  engine routing is never conditional; display-only â€” audio and
  baselines untouched.
- Tests: new `tests/test_schwa_waypoint.py` locking the audit
  acceptance criteria (target value, waypoint follow, polar manifest
  entry, stubbed routing structure, display toggle ON = routed
  junction / OFF = legacy direct arc identity, legs â‰¥ /u/ plateau,
  quasi-constant aperture, H(buib, buaib) â‰¥ 0.40).

### Docs

- F1 README: polar-build/polar-video CLI examples corrected (PHRASE arg; .tract first for polar-video).
- F2 README: `calibrate` marked deprecated (D24); LANG SECTION marker-only guard-rail.
- F3 README + docs/polar_visualization.tex + errata: .polar format v4 -> v5 (CV reduced-vowel approach anchoring).
- F4 docs/manual.tex: two pressure mappings documented (active min(E,1.5)^1.2 vs legacy E^2, pulmonary_effort.py not imported).
- F5 docs/manual.tex: /i,u/ radius chronology corrected (1.00 -> 0.60 / 0.55, August unit-radius fit).
- F6 docs/From_Phonetics_errata.md (new): didactic manual errata (dental target 270 deg; .polar v5).
- F7 docs/language_pack.tex: banner label aligned to the compiled PDF (v1.0.9 update, 2026-09-23).
- F8 README: test counts updated (529 tests collected; 519 green at the wave-5 CI run).
- F9 lang_pack/README: regression baselines = 40 pins (8 phrases x 5 speakers, schema 3).
- F10 docs/README: "Seven PDF documents" + no-source note for the didactic and reference manuals.
- F11 docs/reference-manual-errata.md (new): User Manual is 28 pp (was cited 27 pp).
- F12 docs/speakers.tex + docs/SPEAKERS.md: tract-length conventions cross-referenced (17.00 cm tense-vowel average vs 16.83 cm static Route A).
- F13 README: arXiv:2609.31508 (EMA/CTW 2026) added to the References.

- F14 docs/html + examples/polar_demo_en.mp4: demos regenerated on the 0.580 schwa target (13 inline 0.7167 trajectory values refreshed, audio resynthesized; INDEX_TEMPLATE now carries the permanent VocalTractLab credit).
## [1.2.2] â€” 2026-11-17

### Changed

- Packaging only: the shipped README now carries the pypi.org badge and
  the `pip install covtl` quick start (the 1.2.1 files still carried
  the TestPyPI badge; PyPI renders the description embedded in the
  file and offers no post-upload edit). Code unchanged from 1.2.1.

## [1.2.1] â€” 2026-11-17

### Changed

- Distribution renamed `vtl-synth` â†’ **`covtl-synth`** (owner decision,
  naming consistency with `covtl-console` / `covtl-sandhi`). The Python
  module (`vtl_synth`) and the CLI (`vtl-synth`) are unchanged; the
  console chain is re-pinned accordingly (`covtl-synth==1.2.1`,
  console 3.1.9). Already-published `vtl-synth` releases stay on
  TestPyPI (immutable, no re-upload).

### Added

- `tag_overrides` accepts the special key `'*'`: one entry applies the
  mode to the whole phrase (`Pipeline(tag_overrides={'*':
  {'voicing': 'breathy'}})`); an explicit per-key entry always wins
  over the wildcard. The one-entry form the console's phonation
  selector needs.
- The full-path phonation checks (preset resolution, schedule
  conversion, block-event relabelling, distinct glott400 per mode,
  `Pipeline` forwarding) are now **pytest-collected**
  (`tests/test_phonation_full_path.py`) â€” they ran standalone-only
  before, invisible to CI. The standalone checker stays.
- README: the all-five-speakers CI baseline matrix
  (`scripts/run_baselines_matrix.py`, `baselines` job) and the
  tract+glottis pinning (schema 3) are documented (Â§ Multi-speakers).
- Example `examples/demo_phonation.py` â€” the four modes side by side.

### Changed

- Packaging metadata: `description` mentions the phonation modes and
  the sandhi rule package (the 1.2.0 headline features were absent
  from the one-line PyPI summary); Python 3.13/3.14 classifiers added
  (the chain is validated on 3.14 in the TestPyPI verification venv).

## [1.2.0] â€” 2026-11-15

### Fixed

- **enveloppe/phonation (wave 4 Â§7.4, redo)**: the phonation modes
  (breathy/creaky/whisper) were built as FeatureEvents but never
  survived the assembly â€” `AssembleTract` rebuilt the glottis from the
  shape events alone, discarding `extension_data['glottis']`. The
  modes now ride the shape-event channel at the JD3 preset scale
  (`classify_block_events(phonation_schedule=...)`), 'creaky' resolves
  through the generic presets (no JD3 entry â€” it silently collapsed
  onto modal). Measured on "this is easy for us": 4 distinct WAVs
  (RMS delta vs normal: breathy 0.017, creaky 0.048, whisper 0.026;
  all 0.000 before the fix).
- **notation**: `ALL_K` derives from the complete phoneme registry â€”
  the voiceless consonants p, t, k, f, s, S, T, tS are no longer
  reported as "ignored characters" (wave 4 Â§7.1).
- **enveloppe**: `parse_to_anchors` repaired (stale `pause_marker`
  kwarg â†’ TypeError since the `parse_ipa_with_markers` rename).
- **packaging**: `TimedEnvelope.get_all_extensions()` exports
  `E_fallback` instead of an `E` overwritten at the junction.

### Added

- `Pipeline(tag_overrides=...)` â€” level-C phonetic tag overrides
  exposed on the Pipeline API (phonation modes, VOT, per-key tags).
- The **covtl-sandhi rule package (Branch B)** ships in the wheel:
  `--sandhi standard` works out of the box (fr/en/de/es/it/pt).
- Wave-4 hardening: phonetic corpus at 98 tests, quantized SHA pins,
  26 targeted tests, fast CI lane, dedicated sandhi CI job.
- Coverage dossier waves 1â€“4 (COVERAGE_REPORT.md + addendum + PDF
  synthesis) â€” 500 green tests, 76.6 % combined coverage, honest
  ceiling 78.6 %.

### Removed

- The four dead arms of `build_global_pval` (wave 4 Â§7.2) â€” replaced
  the wave-3 `pragma: no cover` markers with actual deletion,
  bit-identity proven by SHA-256 over 22 pause phrases.

## [1.1.3] â€” 2026-11-13

### Fixed

- **registry**: the nine speaker/constants SHA-256 entries in
  `vtl_synth/data/speakers/registry.json` are renormalized to the
  committed (LF) bytes. They previously recorded the CRLF-smudged
  working-tree form, so the install-time integrity check warned
  spuriously on Windows checkouts (`796028b`);
  `vtl_synth/data/speakers/*_constants.py` is now marked `-text` in
  `.gitattributes` (like `*.speaker`) so checkouts stay byte-stable.
- **packaging**: dropped the UTF-8 BOM that the 1.1.1 release edit
  accidentally left in `vtl_synth/__init__.py` â€” CPython imports a
  BOM'd file, but `ast.parse`-based tooling and `tomllib` reject it
  (`9637c67`).
- **continuous**: a V1 `text_to_tract()` call leaked its last
  perceived-value interpolation state (`continuous._LAST_PVAL_STATE`)
  into later syllable builds, drifting the planned F0 in long-lived
  processes that mix both APIs (observed in the console bridge:
  116.6 Hz instead of 112.1 Hz; `25d4923`). The state is now cleared
  before each dispatch â€” all reference outputs stay bit-identical.
- **assemble_tract**: latent `IndexError` on out-of-range tract
  segment indices fixed (`67bd71e`).

### Added

- Baselines matrix over the five registered speakers
  (`regression_baselines_{m01,s1,s2,w02}.json` +
  `scripts/run_baselines_matrix.py`) with an anti-drift guard
  (`scripts/regen_baselines.py` refuses to regenerate on drift), and
  CI on `windows-latest` in addition to Linux
  (`.github/workflows/ci.yml`). Test coverage 62.4 % â†’ 74.4 %
  (syllable chain â‰ˆ 84.7 %) with **no change to any reference
  signal** (coverage-hardening merge, `ade6e6e`).
- `LEGACY.md` â€” the legacy/dead-code policy for the code base.

## [Unreleased]

### Fixed (external audit N1/N3 â€” 2026-11-07)

- **fix(speaker): the `speaker` argument of `Pipeline` is now validated
  and resolved per request** â€” it used to be a decorative label
  (`SpeakerConfig(name=speaker)`) while the vocal tract file came from
  the registry's ACTIVE speaker: the covtl-console bridge offered 5
  speakers and all 5 produced byte-identical jd3 audio, and any
  unknown name (e.g. `speaker='nobody'`) was silently accepted.
  `resolve_speaker()` (new, in `core/pipeline.py`) does a
  case-insensitive registry lookup and raises `ValueError` for unknown
  names; a registered name resolves, inside the same process: the
  orthogonal branch reads the registered `.speaker` file
  (`speaker_file` forwarded to `build_phrase_tract`) and
  `f0_hz=None` follows the REQUESTED speaker's registry
  `f0_default`. Requesting the ACTIVE speaker is byte-identical to
  the previous output; 5 speakers now yield 5 distinct WAVs. The
  geometry/constants layer and the audio anatomy (wheel resource,
  loaded at DLL import) remain process-global â€” a full swap still
  needs `install_speaker.py` + restart (no hot reload in the wheel).
  Tests: `tests/test_speaker_resolution.py` (23).
- **fix(label): an explicit `label` is sanitized before it becomes a
  file stem** â€” `Pipeline.run(label='..\\..\\trav_poc')` used to write
  OUTSIDE the output directory on Windows (relative path traversal
  from the console bridge, audit N3). `sanitize_label()` (new) rejects
  path separators `/ \ :` with `ValueError` (surfaced by the bridge as
  422 `InvalidLabel`, by the CLI as a hard error) and maps every other
  character outside `[A-Za-z0-9_.-]` to `_` â€” glob metacharacters
  neutralized as a side effect; dots stay (`label_of` keeps them).
  Defense in depth for the CLI and any direct API user.

### Added (covtl-sandhi hook â€” 2026-11-02)

- **feat(sandhi): covtl-sandhi hook (Branch A) â€” cross-word sandhi as
  an option, default OFF** â€” `vtl_synth/utils/sandhi/` ships as an
  identity STUB (`SANDHI_FULL = False`) plus the
  `--sandhi` / `--sandhi-mode` options (`Pipeline(sandhi=...,
  sandhi_mode=...)`). Without the rule package the stub is the pure
  identity â€” **bit-identical outputs to the unpatched repository**
  (`tests/test_sandhi_hook.py`). The rule package (covtl-sandhi,
  Branch B â€” https://github.com/FBerthommier/covtl-sandhi) is
  installed either by copying its `sandhi/` folder over the stub
  (`cp -r sandhi/. vtl_synth/utils/sandhi/`) or via pip
  (`import sandhi`); it brings six languages â€” fr liaison
  (`faut il` â†’ `fo.til`), en aâ†’an + onset linking / linking-r
  (`far away` â†’ `fa.R@.we`), it raddoppiamento + euphonic d
  (`a casa` â†’ `a.kka.sa`), es enlace + yâ†’e/oâ†’u (`los amigos` â†’
  `lo.sa.mi.gos`), pt encadeamento + EP voicing (`os amigos` â†’
  `o.Z@.mi.guS`), de Glottalversatz (`ein Apfel` â†’ `ajn a.pf@l`) â€”
  under four COVERAGE LEVELS: `off | minimal | standard | careful`
  (a monotone filter over each language's rule set, never a
  phonology change). The three implementations stay available as
  `--sandhi-mode g2p|post|pre`. The hook rewrites text/SAMPA only â€”
  never the engine â€” and the inserted key is never a syllable
  nucleus, so the expressive F0 plans stay aligned; no insertion
  across a `%` breath pause. This is the SINGLE sandhi dispatch of
  the pipeline: the historical 5-language liaison pack
  (fr/it/es/pt/de `liaison_*` modules, `--liaison`) was never
  merged to main and is superseded by the covtl-sandhi package
  (rule parity archived: 39/39 identical outputs on the shared
  battery).

### Added (mission P6 â€” 2026-11-02, execution)

- **fix(P6): V1V2 validation extended to the full language pack.**
  Dedicated Portuguese corpus `AUDIT_V1V2/corpus_v1v2_pt.json` (18
  items on the fr typology: S1 inter-word V~.V, S2 inter-word V.V~,
  S3 intra-word V.V~, oral/nasal/`cÃ£o` diphthong controls, H minimal
  pairs in direct SAMPA) â€” run through the parameterized harness
  (`run_corpus.py --lang pt` â†’ `results_pt/`): all nasal halves reach
  VO >= 0.489 (threshold 0.3), oral controls at VO = -0.1,
  `nasalite_perdue` = false everywhere. Documented pt peculiarity:
  `g2p_pt` never emits intra-word V~.V (0/35690 words) â€” S4 is
  covered by the H items in direct SAMPA, as planned in Â§7.1.
  es/it/de/en inertness proven (`p6_multilingue.py` â†’
  `results_p6/inertie.json`): g2p without `~`, lexicons without `~`,
  bit-identical syntheses with the gate active/neutralized. Engine
  inventory: the nasal keys of every language are covered by
  `phonemes.SAMPA_VOWELS` (`tout_couvert = True`). Tests extended
  (`TestP6Portuguese`, 38/38). Harness parameterized per language
  (`--lang`/`--corpus`/`--results`/`--no-preproc`), fr remaining in
  `results/`. Details: `AUDIT_V1V2/P6_MULTILINGUE.md`.


### Added (V1V2 agent instructions â€” 2026-10-31, after the fix)

- **docs(mission): P5/P6 â€” new instructions for the fixing agent.**
  **P5 (MISSION Â§6)**: definitive decommissioning of the changes that
  became unnecessary â€” the g2p/prosody workarounds (`dea71c6`,
  `f62f185`) must never be re-applied (the P3 re-inversion clause is
  cancelled); the removal is final, superseded by fix `304f04c`.
  **P6 (MISSION Â§7)**: extending the fix to the pack's other
  languages (de, en, es, it, pt) â€” Portuguese first (corpus
  `corpus_v1v2_pt.json` on the fr typology, harness parameterized per
  language), inertness proof for es/it/de/en, `phonemes.py` inventory
  covering the nasal keys of every language. Added the self-contained
  tutorial HTML `correction_V1V2_avant_apres.html` (20 before/after
  examples, embedded audio). See `AUDIT_V1V2/MISSION.md` Â§6-Â§7.

### Added (V1V2 engine fix â€” 2026-10-31)

- **fix(engine): nasal/oral toggle across linked V1V2 hiatus via an
  orthogonal velar-port layer (nasal_preproc)** â€” syltraj's parametric
  elaboration is left untouched: hiatus-member nasal vowels are oralized
  in the motor chain by a new preprocessing gate
  (`vtl_synth/core/nasal_preproc.py`), so the background arc carries the
  base diphthong transition on oral targets, and nasality is re-injected
  downstream in the existing orthogonal VO control space (target 0.5,
  20% ramps) shaped by the existing 20 ms velar timer
  (build_phrase_tract step 3b-bis). Surgical scope: held nasal vowels
  keep the working plateau path; tokenizer round-trip verified with a
  conservative fallback (original chain, warning) so the gate can never
  produce an unexpected chain. Results (AUDIT_V1V2, 20 items): nasal
  halves reach VO 0.49-0.50 (healthy plateau reference), the audit's
  byte-identity `ta.ata â‰¡ ta~.ata â‰¡ ta.a~ta â‰¡ ta~.a~ta` is broken into
  4 distinct outputs, the 5 control items are bit-identical, and only
  the VO column of the .tract changes for the 15 corrected items.
  33 new unit tests (tests/test_nasal_preproc.py). See
  `AUDIT_V1V2/IMPLEMENTATION_V1V2.md`.

### Reverted (audit V1V2 â€” 2026-10-31)

- **revert(audit): remove the g2p-fr / prosody nasal-boundary workaround
  (commits `dea71c6` + `f62f185`)** â€” these two commits masked an engine
  defect instead of fixing it: the syltraj walk cannot articulate the
  nasal/oral toggle across a linked `V~.V` boundary and silently reduces
  the pair to an unlabeled background block (nasality lost, both vowel
  nuclei lost). The workaround (short pause after any word ending on a
  nasal vowel) is removed so that the engine defect is observable again,
  in view of fixing the walk itself. See `AUDIT_V1V2/` (audit report +
  reproduction harness) shipped with this clone.

### Fixed
- **fix(lang-pack): refresh the stale integration pipeline.py** â€”
  `lang_pack/integration/pipeline.py` shipped a pre-sampa_guard revision
  of the engine pipeline, and every `setup_lang.py install` copies it over
  `vtl_synth/core/pipeline.py` (PATCHED_FILES, backed up as `.bak`),
  silently regressing the engine: the console bridge and the CLI pass
  `sampa_guard=...`, which the stale pipeline rejects (TypeError). The
  integration copy is now the current v1.1.0 pipeline (expressive v1.1.0 +
  sampa_guard); installs no longer regress.
- **chore(lang): sync the installed `vtl_synth/utils/` copies with
  `lang_pack/profiles`** â€” the committed utils copies were a stale
  snapshot; installs now leave no spurious dirty state.

### Changed
- **fix(syltraj): preserve the pending anchor point across consecutive pause
  nodes (audit D-11)** â€” pause arcs now depart from the preceding vowel
  (paper Â§2.2 pause-diphthong V_e â†’ V_o); max inter-step jump on `bi |`
  reduced from 0.908 to 0.106 VTL units; `bi |` and `bi | ba` are the only
  affected corpus sequences (90/92 corpus notations byte-identical; the
  console splits phrases on `|` and is unaffected).

### Added
- **Interactive HTML demos** (`docs/html/`): self-contained pages
  (no server or network, opened directly via `file://`) generated by
  `python docs/html/make_html_demos.py` â€” `index.html` + one page
  per phrase (`polar_demo_fr.html` "ba.da.ga",
  `polar_demo_en.html` "this is easy for us", same parameters as the
  MP4 demo). Each page embeds its data (`.polar` v4 trajectories at
  100 Hz, VTL sagittal SVG frames at 25 Hz, AAC audio as data URI)
  and renders on canvas the interactive counterpart of the
  dual-panel MP4: sagittal view, two-branch polar figure (rendering
  identical to `render_polar_frame` â€” K=30/Î½=+1 vocalic,
  K=10/Î½=âˆ’1 consonantal, 300 ms fading trail, transient phonemic
  labels, inventory), Ï/Î¸ traces with phonemic bands, and full
  transport (play/pause, scrub, speed 0.25Ã—â€“1Ã—, loop, keyboard).
  Verified: geometric equivalence of the polar figures with the
  manual figures (`fig_frame_b`, `fig_frame_da`), exact round-trip
  from embedded data to pipeline outputs, no console errors.
  Repository assets only: never installed by pip (excluded from the
  wheel and sdist â€” pyproject `vtl_synth*` allowlist + MANIFEST.in
  `prune examples`, verified on built distributions).

### Changed
- **Polar video trail default raised to 300 ms**: the fading trail of
  each branch (red vocalic / blue consonantal) goes from
  $\approx$ 0.75 s to $\approx$ 0.30 s (`_TRAIL_S`) to shorten the
  visual afterglow â€” past trajectories fade faster and no longer
  mask brief gestures (clusters, views close to figure 4 of the
  paper). Display-only change: engine, `.tract`, audio, `.polar`
  format and branch geometry unchanged. **Polar manual figures
  regenerated** (`fig_branches_full`, `fig_frame_b`, `fig_frame_da` +
  demo `examples/polar_demo_en.mp4`): they dated from v1.1.0 and
  still showed the pre-fix geometry (symmetric lenses instead of the
  arcplot teardrops, vocalic branch diving toward the origin at the
  edges, dental /d/ angle at the pre-recalibration 23Ï€/16); they now
  show the current v4 rendering (teardrops, periphery, 300 ms
  trail) and the captions are aligned
  (`docs/polar_visualization.tex` + recompiled PDF).
- **US English translation of the remaining comments, docstrings and
  displays**: core user-facing messages (active speaker announcement
  `describe()`/`announce()`, expressive prosody fallbacks in
  `Pipeline`, TSV warning of the lexicon loader, outputs of the
  vowel calibrator and its CLI), docstrings and comments of the
  multilingual g2p (de/es/it/pt + legacy fr) and of the common
  loader, COVTL calibration notes of the DVTD speakers
  (s1/s2/m01/w02 â€” `jd3_constants.py` deliberately untouched: its
  hash is doubly pinned (registry + test prefix) and already the
  subject of the known upstream inconsistency); `registry.json`
  limited to the mechanical refresh of the corresponding 4
  `constants_sha256`. Display-only change, proven by AST equality
  (normalized strings) on the 18 modified files; test suite
  unchanged (152 passed + identical jd3 upstream failure).
  Legitimately untranslated data: lexicons and g2p dictionaries,
  IPA symbols, native language names, legacy French dictionary
  entries annotated in French phonetic terminology.

### Documentation
- **Documentation aligned with the single trajectory path**:
  `docs/manual.tex` (and recompiled `manual.pdf`) â€” the "The legacy
  engine" section still described the old superposition-graph
  executor (`execute_superposition_segment`, explicit
  CV/CVC/CCV graphs); it now describes the actual chain
  (`gesture.py` nodes/anchors + `trajectory.py` block builder, fixed
  timing T_cons=T_voy=160 ms, not parameterizable); the "Key
  features" bullet wrongly claimed that a "legacy superposition-graph
  engine" remained selectable. `docs/ARCHITECTURE.md` â€”
  `core/trajectory*.py` â†’ `core/trajectory.py` (B(t) and engine
  table), core/ tree raised to 28 modules (addition of
  `orthogonal_params.py`, `sampa_guard.py`, `speaker_registry.py`),
  test counter 111 â†’ 153 with mention of the single-trajectory-path
  guards, clarification that `syltraj` embeds its own block builder.
  Stale code comments revised (`polar.py` Ã—2, `types.py`,
  `polar_video.py`: no active reference to `trajectory_legacy`
  left).

### Removed
- **Removal of the dual trajectory engine (trajectory_legacy)**: the
  superposition-graph engine `vtl_synth/core/trajectory_legacy.py`
  (1025 lines) and its cluster of dead executors in
  `continuous.py` (`_execute_syllable_element`, `_execute_*_diphthong*`,
  `_build_{cv,cccv,ccvc,cvc_extended}_graph`, `_build_transition_arc`,
  `_generate_pause` â€” 1189 lines) were removed. These functions were
  called by no production or test path (the active engine is
  `syltraj` via `engine='syl'` by default; the deprecated alignment
  path `engine='legacy'` already uses `trajectory.py`). Production
  synthesis now follows a single algorithmic path, proven by the
  guard `tests/test_single_trajectory_path.py` (module not
  importable, AST scan of imports, default engine = syltraj,
  deprecated path = trajectory.py). Default numeric outputs
  **bit-identical** on the reference corpus
  (16/16 `test_regression_baselines.py` unchanged).

### Fixed
- **Polar display teardrop**: the consonantal sub-arcs (blue branch)
  were drawn with the Î½/K phase carried by the *arrival* point
  (`polar.polar_arc`) â€” on a Vâ†’C approach leg that point is the
  large-radius consonant, so the bulge occurred on the consonant
  side and a closed Vâ†’Câ†’V loop rendered like a symmetric lens
  instead of the "teardrop" of the paper's planning figures
  (arXiv:2307.02299, Fig. 4). `polar_video.py` now draws the blue
  sub-arcs in the original *arcplot* anchor of Syllable_Synthesis
  (`_z_leg_arcplot`: phase carrier = the shortest-radius endpoint,
  Ï = cos(Î¸/2), first sample dropped; cf. the counterpart fix of
  big.bi-supplement): belly measured at 0.34â€“0.36 of the chord from
  the vowel (reference: 0.35), exact taper toward the consonantal
  target. `.polar` format bumped 3 â†’ 4 (trajectory geometry
  changed); red branch unchanged; no engine test covers the
  rendering, validation is metric + visual (16/16 on
  `-k "video or pipeline or cli or polar"`).
- **BUG-001 (critical, external audit 09/25)**: `setup_lang.py` broke
  `constants.py` on a fresh clone â€” the old "rich" LANG SECTION
  (v1.1.0) contains the `VOWEL_TARGETS`; replacing them with the
  marker alone removed the definition and the `vtl_synth` import
  failed (`NameError`). The migration now extracts the vowel region
  from the old section and rewrites it after the marker.
- **BUG-002 (major)**: `install_speaker.py` â€” editable-pointer guard
  made portable (OS-neutral message, POSIX paths preserved).
- **BUG-009 (minor)**: `setup_lang.py restore` now invalidates the
  `__pycache__` (stale ACTIVE_LANG).
- **BUG-011 (minor)**: CLI default `-s/--speaker` = `jd3` (lowercase,
  consistent with the registry).
### Added
- **SAMPA guard (CORRECTIONS v2.1 s.2, engine fix)**: the parsers
  (`continuous.parse_ipa_with_markers`, `parsing._tokenize_word`,
  `syltraj.tokenize_phrase`) silently dropped unknown symbols
  (e.g. `klincan`: `c` is not an engine key and vanished without any
  diagnosis). New guard at the public frontiers
  (`vtl_synth/core/sampa_guard.py`): `build_phrase_tract`,
  `parse_to_segments`, `parse_input`, `build_phrase_pval`,
  `Pipeline.run`/`text_to_wav` and CLI `--sampa-guard {warn,error,off}`
  (+ environment variable `VTL_SAMPA_GUARD`). Default `warn`:
  `UnknownSegmentWarning` warning listing symbols and positions,
  bit-identical outputs; `error`: `SampaGuardError` before synthesis;
  `off`: previous behavior. Tests: `tests/test_sampa_guard.py`
  (bitwise neutrality included). One diagnosis per synthesis
  (internal 'off' plumbing).
- **g2p fixes (CORRECTIONS v2.1, de/pt synthesis leaks, 2026-10-23)**:
  two PRE-EXISTING leaks revealed by the SAMPA guard (which itself
  changed no output) â€” (a) g2p-de: the Wikipron lexicon (table
  `_DE_IPA_TO_KEYS`) and the exceptions emitted the keys
  `I`/`U`/`Y` (lax Éª/ÊŠ/Ê), absent from the engine inventory: vowels
  silently dropped ("Butter" -> /bt@/, "MÃ¼tter" -> /mt@/,
  "ist" -> /st/); now mapped to i/u/y (documented lax->tense
  approximation, consistent with "Ã¶/Ã¼ always tense"); (b) g2p-pt:
  "qu" not covered by que/qui/qua/quo leaked `q` ("quente" ->
  /@~t@/); a "qu" -> "k" fallback rule added. en/fr/es/it outputs
  unchanged (non-regression tests); `lang_pack/profiles` mirrors
  synchronized. Tests: `tests/test_g2p_leaks.py`.
- **Expressive prosody option** (v1.0.8 â€” default OFF, outputs
  bit-identical to the monotone mode; carried over from
  covtl-languages into the multi-speakers branch, compatible with
  speaker switching): `Pipeline(expressive=True)` / CLI
  `--expressive` (banner "prosody: expressive") adds (a) *syntactic
  breathing* â€” lexical chunking into breath groups
  (`vtl_synth/utils/chunking.py`, function-word dictionaries for the
  6 languages, balanced hard limit of 5 words, unbreakable
  connectors "parce que"/"so that"/â€¦) and a 130 ms breath pause `%`
  in the syl engine (`syltraj` `T_pause_breath`, bit-identical
  without the marker); (b) the *sculpted F0 contour*
  (`vtl_synth/utils/prosody_f0.py`): kept declination + per-block
  onset reset + pitch accents (asymmetric Gaussian bump, per-language
  amplitude 0.16-0.24 Ã— f0_base, German downstep) + terminal nuclear
  fall per language (Jun 2005/2014, Ladd 2008; Pierrehumbert 1980 /
  Jun & Fougeron 2002 / Face 2003 / Grice et al. 2005 / Avesani 1995 /
  Frota 2000, cf. setlang.py). Lexical stress travels OUT OF BAND
  (never in the SAMPA): `lexicon_loader.ipa_to_keys_stress` keeps
  Wikipron Ëˆ/ËŒ (`stress_for` channel), CMUdict digits for English,
  fallback orthographic rules es/it/pt/de. Acts only on the glottis
  f0 column and the pause durations â€” never on the tract (the
  speaker mechanics â€” per-speaker f0, register, .polar â€” is
  unchanged; the expressive contour's `f0_base` = the active f0,
  whatever the speaker). Per-language `ExpressivityProfile` carried
  by `LangProfile.expressivity`. Demos:
  `python examples/demo_prosody.py`; measurements:
  `python scripts/f0_report.py <tract...>`. Tests:
  `tests/test_expressive.py` (off bit-identity, per-language
  chunking, stress, measurable accents, smoothness, nuclear fall).
  `lang_pack/profiles/` enriched (`chunking.py`, `prosody_f0.py`;
  `setlang.py`, `lexicon_loader.py`, `integration/pipeline.py`
  synchronized; `setup_lang.LANG_MODULES` â†’ 13 modules).
- **`docs/expressive_prosody.tex/.pdf`**: tutorial guide
  (US English, pure pdflatex, transportable) â€” quick start,
  syntactic breathing, F0 contour, out-of-band stress, measurements
  (`f0_report`), tests, limitations, and a detailed chapter on the
  interaction with the multi-speakers installation
  (registry, LANG SECTION transport, JD3 guard,
  language-first/speaker-first workflows, guarantees matrix).
- **`PROVENANCE_PROSODY_CHUNKING.md` / `.json`**: provenance report
  for the `chunking.py` / `prosody_f0.py` modules â€” original project
  implementation (specification of 2026-09-15, human-led session
  **assisted by AI**; no third-party software source found;
  scientific references = parameter sources, no code); public
  history: commit `e991ff9` (v1.1.0, 2026-09-17). Regularization
  actions applied: Wikipron notice (CC BY-SA 3.0) in
  `THIRD_PARTY_NOTICES.md`, specification archived in `docs/`.

### Changed
- **Vowel triangle of the 4 production speakers** (v1.2.0):
  CO_VTL matrices recalibrated at the parametric level (port of the
  jd3 gesture repertoire: c1_jd3, s_LÂ·c0_jd3, c2_jd3 â€” s1 complete;
  s2 hybrid jd3 lips + tongue Ã—1.2; m01 kept after in-situ
  arbitration; w02 unchanged), jd3-referenced vowel targets re-fit
  per speaker, `SYL_THETA_DENTAL` fix 23Ï€/16 â†’ 3Ï€/2 (270Â° â€” the
  d/t apical closure was open in all speakers, jd3 included:
  13/18 â†’ 18/18 occlusives realized). a-i-u triangles:
  s1 4 â†’ 70 %, s2 11 â†’ 44 % of the jd3 area; registry and 5
  baselines regenerated.
- **Language pack: the LANG SECTION is a bare marker** (D24
  resolution): `setup_lang.py` no longer writes vowel targets â€”
  `VOWEL_TARGETS`/`VOWEL_EFFORT_GAIN` remain the property of the
  active speaker; `_ensure_jd3` becomes a no-op,
  `calibrate`/`--calibrate` deprecated, `install_speaker.py`
  transports the marker without touching the native region;
  canonical hash neutralizing section and region
  (`speaker_registry`).
### Changed
- **Polar video v3 â€” dissociated vocalic/consonantal branches**: the
  polar figure is no longer an inversion of the blended Pval parameter
  frames (v2 `polar_from_pval`, which produced a single zigzag path:
  during a cluster the parameter frames are off-manifold so the two
  branches of the superposition model collapsed into one). The syl
  engine block helpers (`_append_arc`, `_append_background`,
  `_append_decay`, `_append_attack`, `build_cluster_pval`) are now
  temporarily monkeypatched during the `.polar` build to record the
  polar points the engine drives toward (anchor pairs, consonant node
  targets), and BOTH branches are rebuilt directly with
  `core.polar.polar_arc` / `stationary_point` at the reference-model
  curvature (**K=30**, Î½=+1 vocalic / âˆ’1 consonantal â€” a display
  choice: not the quasi-rectilinear SYL_K=1000 parameter arcs):
  vocalic branch (red) = continuous anchor-to-anchor background +
  vowel plateaus, flowing under the clusters; consonantal branch
  (blue) = cluster sub-arcs anchor â†’ Câ‚ â†’ â€¦ â†’ C_m â†’ anchor, peaking
  exactly on the consonant node targets. Each branch has its own
  fading trail (~0.75 s) and current position; inventory dots,
  orientation (Î¸=0 East, CCW), transient labels and the sagittal
  panel are unchanged. `.polar` format **version 3**: two 100 Hz
  trajectories `vocalic` / `consonantal` (null while a branch is
  inactive) + phoneme timing as before; v2 files remain readable by
  `read_polar`. `polar_from_pval` is kept as a diagnostic only.
  Demos regenerated: `out/polar_demo_en.mp4` ("this is easy for us",
  en/JD3, dissociation visible on /z/, /f/, /R/) and
  `out/polar_e2e.mp4` ("ba.da.ga").
- **Polar video fix â€” stale work-dir frames**: the dual-panel encoder
  silently appended leftover `frame_*.png` from a previous LONGER
  render in the persistent `temp_video` work directory (observed: a
  `polar_e2e.mp4` 0.64 s longer than its audio, ending with frames of
  an earlier "this is easy for us" render). `make_polar_video` now
  purges `frame_*.png` in the sagittal/polar/compo work
  subdirectories before rendering and verifies the composed frame
  count before encoding; the log reports the actual encoded count.
- **s1/s2 bunching fix (constants v3)**: root cause of the raised tongue
  tip / "bunch" (worst on schwa) found in the stage-2 TTY rule of the
  adapter â€” it substitutes c0 = (0.80âˆ’Va)/2.3, calibrated on JD3 only, which
  on the DVTD anatomies raises the tip at the anchors (s2: V(Ï€) âˆ’1.299 â†’
  +0.394, i.e. an apical closure on /a/). `scripts/calibrate_fine_v2.py`
  now keeps the native analytic c0/c2 of TTY and only adds the +0.15 apical
  occlusion bonus (JD3 untouched). Full phase 1+2 rerun; the '@' target is
  additionally chosen by multi-criteria area-function cost instead of the
  a-i-u centroid (s1 (0.70, 160Â°), s2 (0.35, 170Â°)). Result: no vowel
  background has a lingual occlusion any more (s2 /a/ 0.00 â†’ 0.71 cmÂ²,
  /6/ 0.04 â†’ 1.04; all â‰¥ 0.59), humps reduced. Baselines regenerated;
  previous constants in `data/speakers/sauvegarde/`.
- **Fine calibration v2 of s1/s2 (`s1_constants.py`, `s2_constants.py`)**:
  redone with `scripts/calibrate_fine_v2.py` implementing the D15
  corrections from the DVTD transfer report (covtl-speaker). Occlusive
  targets now come from a 2D (Ï, Î¸) area-function cost centered on the
  canonical JD3 place angle (exact closure + place margin when it exists,
  documented compromise otherwise â€” closure is not reachable on every
  vowel background for these anatomies); fricative gap windows are
  rescaled by s_LÂ² (subglottal length ratio: s1 1.179, s2 0.887). New
  baseline files `regression_baselines_s1/s2.json`; reports under
  `out/fine/<spk>_fine_v2/`. Previous constants kept in
  `data/speakers/sauvegarde/*_pre_v2.py`.

### Added
- **`plot-tract` command**: graphical counterpart of `inspect` â€”
  draws the 400 Hz trajectory of every `.tract` parameter into a PNG
  figure (shared time axis; `--which all` adds the glottis f0 and
  pressure, `--params` selects a subset, `--ranges` prints the
  min/max/mean table). New module `vtl_synth/video/tract_figure.py`,
  optional `plot` extra (`pip install .[plot]`, matplotlib).

## [1.0.2] â€” 2026-09-08

### Changed
- **Inter-word coarticulation**: adjacent words inside a phrase are
  now connected with '.' (`Dis.iz.i.zi.fOR.@s`) instead of being
  separated by an inter-word pause â€” the chopped-listening defect
  (a silence at every word boundary) is gone. A comma still inserts
  the short inter-word pause (space); `|` remains the long phrase
  pause.
- **Timing rebalance** (defaults of `Pipeline` and the CLI):
  `--tcons` 60 â†’ **100 ms**, `--tvoy` 60 â†’ **80 ms**,
  short pause stays **200 ms**.

### Audit (on "this is easy for us", v1.0.1 â†’ v1.0.2)
- pause runs â‰¥ 100 ms: 6 â†’ 4; silence fraction: 69.7 % â†’ 45.5 %
  (âˆ’24.2 pts); longest voiced run: 0.25 s â†’ 0.65 s (Ã—2.6);
  RMS +21 %; duration 2.87 s â†’ 2.37 s.

## [1.0.1] â€” 2026-09-08

### Fixed
- **g2p broke coarticulation**: the ARPAbetâ†’SAMPA conversion emitted
  a space-separated phoneme list (`D i s i z i ...`), so the engine
  treated every phoneme as its own word and inserted an inter-word
  pause after each one. Words are now emitted as **connected engine
  tokens** syllabified by onset maximization with '.' separators
  (`Dis iz i.zi fOR @s`). Added `phonemes.syllabify_keys`,
  `keys_to_connected`, `sampa_to_connected`.
- Quantified on "this is easy for us": pause runs (â‰¥100 ms silence)
  drop from **14 to 6** (exactly the structural ones: onset, 4 word
  boundaries, offset), duration from 5.0 s to 2.6 s â€” the 8 spurious
  intra-word pauses are gone and intra-word coarticulation is
  restored. Inter-word short pauses and `|` long pauses unchanged.

## [1.0.0] â€” 2026-09-07

First packaged release: the Berthommier COVTL synthesis engine
(articulatory model coupled with VocalTractLab) packaged as the
installable `vtl_synth` package, with the layout aligned on the
vtl-pipeline reference repository.

### Added
- Installable package `vtl_synth` (`pip install .` / `-e .`),
  console script `vtl-synth` with subcommands `run`, `text-to-wav`,
  `tract-to-mp4`, `inspect`.
- `vtl_synth.core.pipeline`: `Pipeline` orchestrator (text â†’ tract â†’
  wav â†’ mp4), port of the former root `synthesize_tract.py` (F0
  declination included) plus integrated video rendering.
- `vtl_synth.core.phonemes` + `vtl_synth.utils.g2p`: English g2p
  (CMUdict ARPAbet â†’ engine SAMPA) with verbatim passthrough of
  already-phonetic tokens.
- `vtl_synth.video`: `renderer` (tract â†’ SVG â†’ PNG, ported from
  `make_video.py`) and `encoder` (MP4 H.264/AAC via imageio-ffmpeg).
- `vtl_synth.vtl.api`: VocalTractLab API facade.
- Package data: `JD3.speaker` under `vtl_synth/data/vtl_binaries/`.
- `examples/demo.py`, `launch.bat`, README/INSTALL/LICENSE
  (GPL-3.0-or-later)/THIRD_PARTY_NOTICES.
- Tests: 49 engine non-regression tests migrated unchanged (except
  import paths) + 6 new CLI/g2p tests.

### Changed
- Package `pipeline` â†’ `vtl_synth.core` (156 import statements
  rewritten; module code otherwise untouched).
- Speaker file resolution: `vtl_synth/data/vtl_binaries/JD3.speaker`
  (package data) instead of the repository root.
- Default debug output dir of `build_phrase_tract`: `./out/phrases`
  (cwd-based) instead of `<repo>/output/phrases`, so an installed
  package never writes into site-packages.

### Fixed / compatibility
- `synth.py`: the four analysis bindings added in
  vocaltractlab-cython 0.0.16 (`active_speaker`, `get_cross_sections`,
  `get_centerline`, `get_outlines`) are now optional â€” older wheels
  (0.0.13, the last installable under Python 3.9 on Windows) load
  with the full synthesis path available; the matching getters raise
  a clear error. Previously one missing symbol disabled the whole VTL
  layer.

