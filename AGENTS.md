# SG-03 Tape Deck · Agent Rules

## Capability Scoring & Benchmark Sync Gate (Mandatory)

After adding or updating **any** music style, non-standard scale/mode, preset, generation/control/analysis/DSP capability, or showcase track:

1. **Score the new or updated style/preset/capability** using the established 100-point objective QA suite (`evaluate_track` / `evaluate_sfx_track` for audio & presets, Rule 8 `qa check-reverse` for reverse/tagging, or controlled ablation for new control axes) with concrete measured acoustic and plan evidence.
2. **Update ALL QA artifacts in the repository before declaring the task complete**:
   - `docs/QA_REPORT.md` — add/update the corresponding preset row(s), control-axis scorecard, Tier averages, and timestamp.
   - `docs/qa_benchmark_summary.json` — keep the machine-readable benchmark summary synchronized with `docs/QA_REPORT.md`.
   - `README.md` (**Benchmarks & QA Scorecard** section) — update the headline preset count, control-axis count, Tier 1/2/3 & Rule 8 scores, and summary benchmark table whenever music styles, presets, or capabilities change.
3. **Pass all hard gates** (`qa check-static` = 100/100; `qa check-reverse` passing; promoted audio/presets ≥ 90.0 S/A; Python strict unit tests + desktop build & Playwright E2E all green).

## Reference Pointers

- **Hard admission rules & CLI gates** (presets, lyrics, SFX, showcase integrity, capability scoring, Rule 8 reverse gate): read `docs/QA_SPEC.md` before adding/changing any preset, scale, showcase, or capability.
- **Recorded capability & preset scorecards**: read and update `docs/QA_REPORT.md`, `docs/qa_benchmark_summary.json`, and the `README.md` Benchmark section after every music style, preset, or capability update.
- **6-axis & non-standard scale ablation methodology**: read `docs/QA_METHODOLOGY.md` and `docs/knowledge/07_WORLD_FOLK_AND_NONSTANDARD_SCALES.md`.

## Keep in the product

- The clickable "ACE Music" link (`https://acemusic.ai`) in the Engine settings subtab and About nameplate modal (moved out of the player dock by explicit user request).
- Multi-take count (`x1/x2/x4`) and seed / steady strategies stay beside the generate button with a concise `?` `InfoPopover` explaining their effect; "先写乐谱" (`abc`) defaults OFF (restored to upstream default in V8.8 by explicit user consent to avoid single-staff ABC monotony, while auto-enabling for score covers / Vocal-to-Ins) and lives inside Output & Render / Engine parameters with a `?` `InfoPopover` (while active custom/edited scores remain visible as a removable status chip beside the generate button). Never remove a feature without the user's consent.
- Information Architecture & Calm-UI design baseline: see `docs/DESIGN_INFORMATION_ARCHITECTURE.md`.

## Components

acemusic, `audiocpp_server`, the stem models and the PANNs model are pinned in `src/tape_deck/data/components.json` and fetched by kakunouko. When you change a pin, take size and SHA-256 from the downloaded file itself. The first source must be one that works in mainland China: put the file on ModelScope (and on slassgear.com when it is small) before the release, then run `python3 desktop/verify_sources.py`. The GPU environment does not come from kakunouko: `src/tape_deck/gpu_env.py` names its mirrors, Python and vLLM files, which follow the pinned acemusic. A checkout needs `python3 desktop/package.py kit` once (`make bootstrap` runs it); A component that a feature shares with another also needs an `-only` feature, so that one already installed is not fetched again. Whatever reads or writes the data folder holds `data_folder.InUse` first; `main()` of the CLI and of the worker do. Tests with kakunouko set `HOME` and `SLASSGEAR_HOME` to a folder of their own.

## Verification Commands

Run them with `TAPE_DECK_HOME` set (the Makefile sets it to the checkout): without it, the CLI moves a real `~/.ace-music-studio` to `~/.tape-deck`.

- Python strict suite: `TAPE_DECK_HOME="$PWD" PYTHONUTF8=1 PYTHONPATH=src python3 -W error::ResourceWarning -m unittest discover -s tests -v`
- Static QA gate (Rules 1–5 & Rule 9 Section Restoration): `TAPE_DECK_HOME="$PWD" PYTHONUTF8=1 PYTHONPATH=src python3 -m tape_deck.cli qa check-static --root .`
- Section Restoration QA gate (Rule 9 standalone / single ABC + audio): `TAPE_DECK_HOME="$PWD" PYTHONUTF8=1 PYTHONPATH=src python3 -m tape_deck.cli qa check-sections`
- Reverse & Instrument QA gate (Rule 8): `TAPE_DECK_HOME="$PWD" PYTHONUTF8=1 PYTHONPATH=src python3 -m tape_deck.cli qa check-reverse --root .` (add `--require-onnx` when `panns_mnv2.onnx` + `onnxruntime` are installed)
- Audio functions of a built app, with only what it contains (both CI jobs run it; needed after changing `desktop/python-packages.txt`, the FFmpeg pin or any ffmpeg call): `python3 desktop/verify_audio.py desktop/resources --models DIR`
- Desktop build & E2E: `npm --prefix desktop run build && npm --prefix desktop test`

## Release

Push tag `vX.Y.Z` matching `pyproject.toml`; `.github/workflows/release.yml` builds and uploads to a draft release. When it finishes, check the draft's six files, then publish it by hand.
