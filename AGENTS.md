# SG-03 Tape Deck · Agent Rules

## Capability Scoring Gate (Mandatory)

After adding or updating **any** generation, control, analysis, DSP, preset, or showcase capability:

1. **Score the new capability** with an explicit 100-point objective rubric and concrete measured evidence (acoustic metrics, plan adherence, or A/B ablation).
2. **Record the score** in `docs/QA_REPORT.md` (add a new control axis or preset/case row with measured evidence and date) before declaring the task complete.
3. **Pass all hard gates** (`qa check-static` = 100/100; promoted audio/presets ≥ 90.0 S/A; capability evaluations explicitly scored and passing).

## Reference Pointers

- **Hard admission rules & CLI gates** (presets, lyrics, SFX, showcase integrity, capability scoring): read `docs/QA_SPEC.md` before adding/changing any preset, showcase, or capability.
- **Recorded capability & 42-preset scorecards**: read and update `docs/QA_REPORT.md` after every capability update.
- **6-axis ablation scoring design**: read `docs/QA_METHODOLOGY.md` when designing a new control-axis test.

## Verification Commands

Run them with `TAPE_DECK_HOME` set (the Makefile sets it to the checkout): without it, the CLI moves a real `~/.ace-music-studio` to `~/.tape-deck`.

- Python strict suite: `TAPE_DECK_HOME="$PWD" PYTHONUTF8=1 PYTHONPATH=src python3 -W error::ResourceWarning -m unittest discover -s tests -v`
- Static QA gate: `TAPE_DECK_HOME="$PWD" PYTHONUTF8=1 PYTHONPATH=src python3 -m tape_deck.cli qa check-static --root .`
- Desktop build & E2E: `npm --prefix desktop run build && npm --prefix desktop test`

## Release

Push tag `vX.Y.Z` matching `pyproject.toml`; `.github/workflows/release.yml` builds and uploads to a draft release. When it finishes, check the draft's six files, then publish it by hand.
