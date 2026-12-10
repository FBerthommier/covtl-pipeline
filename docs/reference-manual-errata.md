# covtl-reference-manual — Errata

Errata for `docs/covtl-reference-manual.pdf` (PDF without LaTeX source
in this repository; corrections are recorded here and not rewritten).

1. **.polar format — version 7** (sections 5.4 and 12.2): replace
   "version 4" with "version 7" — `POLAR_VERSION = 7`
   (`vtl_synth/video/polar_video.py`; v5 added the CV reduced-vowel
   approach anchoring, v6-v7 fixed the consonantal leg geometry:
   branchement on the full departure vowel, engine cos^2 sampling,
   mirrored release-leg phase).
2. **User manual page count**: "covtl-pipeline User Manual (27 pp)" is
   to be read "(28 pp)" — two occurrences (chapter map and reference
   [1]); `pdfinfo docs/manual.pdf` reported 28 pages. Since the
   2026-11-24 schwa-audit documentation round (two-representation-layer
   section + VV waypoint update), the count is **(29 pp)**.
3. **Schwa target and VV waypoint** (§"vowel targets" table — the
   ρ̄ = 0.7167 centroid line — and §4.5 "Vowel-to-vowel coarticulation
   and the schwa waypoint"): the schwa target `'@'` is now the INTERIOR
   mid-central **(0.580, π)**, not the centroid of the calibrated
   triangle (0.7167 stayed one step only, 2026-09-04 → 2026-11-24
   audit; acoustic anchor F1 620 / F2 1463 Hz). The anti-closure
   routing of §4.5 is **mandatory and unconditional** in the engine
   (the waypoint follows `'@'`); only its DRAWN representation in the
   .polar plane is optional (`display_schwa_route`, default off =
   legacy direct arc). The new figure position for '@' is
   (ρ, θ) = (0.580, 180°). Cf. `docs/schwa-position-audit-EN.md`.

3. **Schwa routing / VV closure** (sections describing the waypoint
   routing as unconditional): the effective treatment of closing VV
   arcs is now a SOFT RECTIFICATION — direct path kept, TCY/TBY pulled
   toward the schwa by a probe-tuned sin^2 bump; the two-leg waypoint
   routing remains as the fallback (`VV_RECTIFY_SELECTOR`,
   `VV_RECTIFY_STEPS`, 2026-11-26).
4. **Tongue-side channels TS1/TS2/TS3** (sections describing the
   lateral channels as "quasi-silent" / governed by the additive
   `TS3_ortho` override): since 2026-12-09 the three lateral channels
   are governed by the `ts_activation` policy — `legacy` (default,
   the state the manual describes, bit-identical signal) or
   `selector`, where TS3 = ±1/0 by consonant class and TS2 = 0.998 on
   uvulars are carried by ordinary selector tuples
   (`TS_SELECTOR_TARGETS`, c0 = 0 = canonical contextual invariance)
   and the additive double-deck is disabled. TS1 stays vowel-only in
   every policy. The manual's "quasi-silent" diagnosis (no selector
   coverage, c0 < 0.05) describes the pre-campaign state exactly and
   remains valid as the motivation; the mechanism section is
   superseded by `docs/ARCHITECTURE.md` §0bis and
   `tests/test_ts_activation.py`. The orthogonal-branch transition
   ramps are nominal model constants since Remark 4 (`RAMP_ORTHO_MS`
   = {VS: 15, VO: 40} ms, `TAU_ORTHO_MS` = {VO: 20} ms). The written
   `.tract` columns TRX/TRY (14-15) carry the effective root trace
   for auto-ON speakers since 2026-12-08 (write path only; the
   assembled arrays keep the zeros — `docs/SPEAKERS.md` §7).
