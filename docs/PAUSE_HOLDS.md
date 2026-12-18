# The without-hold mode (`PAUSE_HOLDS`)

Status: **default since the without-hold merge on `main`** (engine-level
constant; see *Switching back* below). Applies to BOTH trajectory
engines. Release-chain note: the PyPI wheel / covtl.org still serve the
pre-without-hold 1.2.7 build until the next version bump — install from
source (`git`) to get the without-hold behavior today.

## What the holds are

In both trajectory engines, around every inter-word pause the builder
stacks, on top of the pause arc itself:

- a **decay plateau** — `T_cons` frames tiled at the departure target
  (`_append_decay_block` in `trajectory.py`, path A legacy;
  `_append_decay` in `syltraj.py`, path B `engine='syl'`);
- an **attack plateau** — `T_cons` frames at the arrival target
  (appended only when the envelope amplitude is significant).

Unlike the silent geometry holds of the Timit-to-Maeda sibling
project, these plateaus are **audible**: they carry `pre_amp=1.0`
(sustained voiced material before/after the pause). Removing them is
therefore an *intentional, audible* signal change — not a transparent
edit — and the regression baselines were regenerated accordingly
(`scripts/regen_baselines.py --force`).

## The switch

Each engine module owns its own constant:

| Engine | Module | Constant | Gated helpers |
|---|---|---|---|
| path A (legacy) | `vtl_synth/core/trajectory.py` | `PAUSE_HOLDS` | `_append_decay_block`, `_append_attack_block` |
| path B (`engine='syl'`, default) | `vtl_synth/core/syltraj.py` | `PAUSE_HOLDS` | `_append_decay`, `_append_attack` |

`PAUSE_HOLDS = False` (current default) removes the pause attack/decay
plateaus; `True` restores the upstream timing bit-for-bit. The vowel
nucleus plateau (`t_voy`) is NOT affected — it is the phonetic core of
the vowel and remains controllable through `t_voy`/`vowel_duration_factor`.

Helper + `BlockInfo`/`SylBlock` are gated together, so Pval, block
bookkeeping and envelope stay frame-aligned in both states.

## Measured effect (`dad bad`, 400 Hz tract)

| Engine | upstream | without-hold | Δ |
|---|---:|---:|---:|
| path A (legacy) | 1136 frames | 1008 | **−320 ms** (−128 hold frames) |
| path B (syl) | 496 frames | 449 | **−118 ms** (−47 hold frames) |

Remaining stationary runs after the patch are ≤ 9 frames: arc
zero-velocity touches and the `t_voy` vowel plateau itself.

## Full-phrase durations (path B, jd3, 44.1 kHz WAV)

| Phrase (SAMPA) | upstream | without-hold | Δ |
|---|---:|---:|---:|
| `a i u` | 1.64 s | 1.04 s | −37 % |
| `dad bad` | 1.76 s | 1.56 s | −11 % |
| `ba.na.na % ba.da.ga` | 2.47 s | 2.27 s | −8 % |
| `pla stRi` | 1.66 s | 1.46 s | −12 % |
| `ba % da` | 1.36 s | 1.16 s | −15 % |
| `bas Rab` | 1.76 s | 1.56 s | −11 % |
| `ma na` | 1.36 s | 1.16 s | −15 % |
| `b9 d9` | 1.36 s | 1.16 s | −15 % |
| `ba da ga ba.na.na % pla stRi bas Rab` | 6.09 s | 5.29 s | −13 % |

Before/after WAV pairs for all nine phrases are committed under
[`examples/without_hold/`](../examples/without_hold/) with an
`index.html` player.

## Quality benchmark — what changes and what does not

`scripts/bench_without_hold.py` synthesizes the comparison corpus in
both `PAUSE_HOLDS` states and scores nine criteria. Summary of the
recorded run (path B, the corpus above):

**Preserved (no artifact effects):**

- DTW log-band spectral distance after time alignment: **≤ 1.0 dB on
  every phrase** — segmental identity is intact;
- max sample-to-sample jump ratio 0.97–1.07 → no clicks at the cuts;
- max spectral flux comparable; no clipping; signal finite everywhere;
- voiced proportion *increases* (less silence, same speech).

**Systematic audible effects (intended design, documented):**

- median voiced F0 **+5–7 %** in every phrase: the low-F0 tail of the
  declination previously lived inside the decay plateaus;
- normalized-time F0 contour correlation 0.44–0.78: the same prosodic
  shapes are compressed into less time;
- LTAS below 0.98 on vowel-heavy phrases (`a i u` 0.926): sustained
  vowel time was removed, so the long-term timbre shifts.

**Prosody rules are untouched** — but they are anchored on
`block_info` (`prosody_f0.py`: segments and accent plateaus are
located by block offsets), so the same shapes land on a faster clock.
Two re-anchors were added so the phrase-final contour stays complete
in the voiced signal (both active only when `PAUSE_HOLDS` is `False`;
upstream behaviour is bit-identical):

1. the nuclear fall window is re-anchored to the last vowel plateau
   (onset → end) instead of 35 %-plateau → chunk end;
2. the last chunk's accent bump is tapered to zero from its plateau
   onset to the chunk end (its Gaussian tail used to overflow past the
   phrase end, capping bump × fall at ~0.95× base).

`test_apply_expressive_f0_accents_and_smoothness` passes un-gated with
these re-anchors (final voiced F0 back under 0.9× base).

## Tests

Full suite: **573 passed, 15 skipped**. Three structural tests are
conditional on `PAUSE_HOLDS` because they encode the upstream hold
presence: `test_syltraj_double_pause` (module skipif),
`test_syltraj_structure::test_ba_has_plateau_and_arc_blocks`,
`test_expressive::test_apply_expressive_f0_accents_and_smoothness`.
`regression_baselines.json` encodes the without-hold state; after any
further intentional signal change, regenerate with
`scripts/regen_baselines.py --force`.

## Switching back

Set `PAUSE_HOLDS = True` in **both** `vtl_synth/core/trajectory.py`
and `vtl_synth/core/syltraj.py`, then regenerate the baselines
(`scripts/regen_baselines.py --force`) — the pre-merge baselines and
the unconditional test variants are the upstream state.

## Ecosystem: covtl-console and the release hold

`covtl-console` (GUI) runs the engine through **its own frozen
copies** — the pip-installed `vtl_synth` (1.1.0) and the PyInstaller
bundle's `covtl_synth` 1.2.4 (`COVTL-Console-Windows-x64`), each
shipping its own paired `data/speakers/registry.json`. Verified on
2026-12-18: **no `PAUSE_HOLDS`** exists in either console engine copy,
and the console does not import the git repositories — therefore the
without-hold merge on `main` has **no effect on covtl-console today**.

At release time (version bump + build + PyPI), the interaction must be
planned rather than assumed absent:

1. a console build against the new `covtl_synth` wheel will ship the
   without-hold synthesis behaviour;
2. it MUST bundle the **paired** `registry.json` (the one committed
   with the new wheel — hashes of the five constants files were
   regenerated in the without-hold pass; shipping an old registry
   with a new engine fails the registry hash checks);
3. the console's own embedded demos/videos, if any, were rendered
   with the pre-hold timing — re-render for visual consistency.

Until step 2-4 of the release chain runs, `covtl-console` installs
and the published wheel stay in the pre-hold world: no interaction,
by construction (version pinning).
