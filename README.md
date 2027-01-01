<div align="center">

<p>
  <img src="docs/assets/sg-03-cart-256.png" width="96" height="96" alt="SG-03 Tape Deck Cartridge" />
  &nbsp;&nbsp;&nbsp;&nbsp;
  <img src="docs/assets/sg-03-unit-256.png" width="96" height="96" alt="SG-03 Tape Deck Unit" />
</p>

# SG-03 · Tape Deck

<p>
  <strong>Local-First AI Music &amp; SFX Workshop</strong><br />
  <sub>SG-03 本地作曲工坊 · Powered by <a href="https://huggingface.co/ACE-Music/ACE-Music-V1-Flash">ACE-Music-V1-Flash</a> by <a href="https://acemusic.ai">ACE Music</a> · Formerly <b>ACE Music Studio</b> · Part of the <a href="https://slassgear.com">SlassGear</a> creator suite</sub>
</p>

<p>
  <a href="https://github.com/SlassGear/tape-deck/actions/workflows/ci.yml"><img src="https://github.com/SlassGear/tape-deck/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/SlassGear/tape-deck/releases"><img src="https://img.shields.io/github/v/release/SlassGear/tape-deck?style=flat-square&labelColor=14171D&color=4ADE80" alt="Latest Release" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-FSL--1.1--MIT-3B82F6?style=flat-square&labelColor=14171D" alt="License: FSL-1.1-MIT" /></a>
  <a href="https://slassgear.com/en/tools/tape-deck/"><img src="https://img.shields.io/badge/SlassGear-SG--03-4ADE80?style=flat-square&labelColor=14171D" alt="SlassGear SG-03" /></a>
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20Linux-252A34?style=flat-square&labelColor=14171D" alt="Windows and Linux" />
  <img src="https://img.shields.io/badge/Audio-48%20kHz%20Stereo-252A34?style=flat-square&labelColor=14171D" alt="48 kHz Stereo" />
</p>

<p>
  <strong>English</strong> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="#showcase">Showcase</a> ·
  <a href="#key-features">Features</a> ·
  <a href="#quick-start-desktop">Quick Start</a> ·
  <a href="#drive-tape-deck-with-ai-agents">AI Agent Skill</a> ·
  <a href="#cli--development">CLI</a> ·
  <a href="#benchmarks">Benchmarks</a> ·
  <a href="#documentation">Docs</a> ·
  <a href="#license">License</a>
</p>

> *Twin open-reel decks riding on caterpillar tracks. Once the seed latch clicks shut, the exact same melody can play again.*

</div>

---

**Tape Deck (`SG-03`)** is a **local-first AI music and film SFX desktop workshop & CLI** for indie game developers and creators on **Windows and Linux** — **Fair Source (source-available), free for personal and commercial use** (no commercial competing use, paid reselling, or hosted substitutes). Run **48 kHz stereo** inference locally on your own NVIDIA GPU via [ACE-Music-V1-Flash](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash) with zero cloud subscriptions, audition **81 verified playable recipes** and **52 online showcases** without a GPU, reverse-engineer reference audio on CPU, edit sections and stems, or let [AI agents drive the workflow](#drive-tape-deck-with-ai-agents) through the `tape-deck` CLI.

---

<a id="showcase"></a>

## Showcase

> **Audition Live in Browser**: Listen to the 8-genre benchmark showcase at **[slassgear.com/en/tools/tape-deck/#showcase](https://slassgear.com/en/tools/tape-deck/#showcase)** or explore the interactive illustrated guide at **[slassgear.com/en/tools/tape-deck/manual/](https://slassgear.com/en/tools/tape-deck/manual/)**.

| Quick Create · Focused Prompt & Multi-Take | Musician Mode · Modular Sound, Colour & Sections |
| :---: | :---: |
| <img src="docs/manual/images/en/01-quick-lofi.webp" alt="SG-03 Tape Deck Quick Create workspace (English)" /> | <img src="docs/manual/images/en/04-musician-8bit-kage.webp" alt="SG-03 Tape Deck Musician Mode modular composer (English)" /> |

| Song Reverse · CPU Audio Profiling & Variations | Works · Multi-Lane Timeline, 100-Pt QA & Post-Production |
| :---: | :---: |
| <img src="docs/manual/images/en/07-reverse-audio.webp" alt="SG-03 Tape Deck Song Reverse workspace (English)" /> | <img src="docs/manual/images/en/09-works-qa-post.webp" alt="SG-03 Tape Deck Works timeline, QA scorecard and post-production menu (English)" /> |

<details>
<summary><b>Templates &amp; Showcase Library + Three Built-in Themes</b></summary>
<p align="center">
  <img src="docs/manual/images/en/08-template-library.webp" width="100%" alt="SG-03 Tape Deck Built-in Presets and Online Showcases Library (English)" />
</p>
<p align="center">
  <img src="docs/manual/images/shared/10-themes-compare.webp" width="100%" alt="SG-03 Tape Deck Dark Studio, Light, and SlassGear themes comparison" />
</p>
</details>

---

## Key Features

- **Three Creative Modes**:
  - **Quick Create**: Start from a focused prompt bar or pick any preset, tune duration/BPM/key inline, generate `×1 / ×2 / ×4` takes with **New seeds** or **Safe + creative**, and drop styles, `.txt`/`.lrc` lyrics, or reference audio anywhere on the editor.
  - **Musician Mode**: Arrange songs visually with searchable Sound, Colour, and Form building blocks across the whole song and individual sections, backed by a contextual Inspector that flags modified parameters and supports one-click undo (`Ctrl+Z`).
  - **Song Reverse**: Drop any `.mp3`/`.wav`/`.flac`/`.ogg`/`.m4a`/`.aac` reference track for instant zero-VRAM CPU profiling (BPM, 12-TET 24-key/19-mode detection, reference-only beat-synchronous chord progression & calibrated confidence, spectral balance, instruments, and 13-class vocal profile via PANNs ONNX, with optional local CLI / Multimodal Audio LLM enrichment), then choose what to keep across **Stay close**, **Fresh twist**, or **Mashup**.
- **81 Verified Recipes & 52 Online Showcases (Zero-GPU Audition)**: Includes **67 top-level archetype presets + 14 inline sub-variants** across 9 families (`75` full-form music + `6` Film SFX), 8 unified categories, 10 ensembles, 19 standard & world/ethnic/game modes, 163 instrument/SFX modules, and 9 song-form blueprints. All showcases and recipe previews stream on demand and cache locally with SHA-256 verification (**0 MB** of audio bundled in installers).
- **Dual Instrumental Forms, Quality Tiers & Film SFX**: Compose structured instrumentals via **Method 1 · Organic Stage-Arc** (with seamless **Game Loop Mode**) or **Method 2 · Fast 6-Section Score Transfer (`Vocal → Ins`)**. Pick **Fast (`ab3/15`)**, **Default (`midpoint/16`)**, or **High (`euler50/50`)** generation tiers (with `abc` notation opt-in or automatic for score covers and Vocal-to-Ins), or switch to dedicated `1.0–10.0s` **Film & Cinema SFX** with automatic silence trimming, edge fades, and `-1 dBFS` peak normalization.
- **Full Post-Production & Editing Loop**: Edit tracks with native **Continue from Cut Point**, **Section Replace / Insert / Cut**, **Rerender Variation**, **External Audio Encode**, and **OGG Vorbis** output; separate 4-stem or 6-stem tracks via **HTDemucs** and remix in-app; inspect or edit ABC scores as sheet music or piano roll (plus optional **SheetSage2** melody cover); and export 720p/1080p `.mp4` videos (waveform, spectrum, or black screen) with `ffmpeg`.
- **True 5-Channel NES 2A03 Synth & 3-Domain Pluggable QA**: Render any ABC score deterministically on CPU (`< 1s`, zero VRAM) into authentic 5-channel NES 2A03 hardware waveforms (`Pulse 1/2`, 4-bit Triangle bass, 15-bit LFSR noise percussion, and 1-bit DPCM drums). Every generated or edited track is scored automatically on CPU across **3 pluggable domain analyzers** (Standard Music, Chiptune Hardware, Film SFX) with two-tier severity (hard defects vs non-blocking advisory warnings).
- **Unified Environment & Offline Bundles (`kakunouko`)**: Automatic GPU detection and precision recommendation, resumable online downloads with pinned SHA-256 verification (ModelScope and slassgear.com first, GitHub and Hugging Face after them; the GPU environment through PyPI and PyTorch mirrors), shared model storage across SlassGear tools, and direct folder-based offline bundle import.
- **Bilingual UI & Three Themes**: Instant `English` / `简体中文` switching with **Dark Studio**, **Light**, **System**, and optional **SlassGear Tactical Dark (`#14171D` / `#4ADE80`)** themes plus 90–150% UI zoom.

---

## Quick Start (Desktop)

1. **Download & Install**: Grab the installer from [GitHub Releases](https://github.com/SlassGear/tape-deck/releases) or [slassgear.com Downloads](https://slassgear.com/en/downloads/#ace-music-studio) (which also hosts the full Windows offline bundle via cloud mirrors):
   - **Windows x64**: `Tape-Deck-<version>-win-x64.exe` (installer) or `Tape-Deck-<version>-win-x64.zip` (portable)
   - **Linux x64**: `Tape-Deck-<version>-linux-x86_64.AppImage` or `Tape-Deck-<version>-linux-x64.tar.gz`
2. **Audition with Zero GPU**: Open **Templates & Showcases** right after launch to preview all 52 showcases and 81 preset/variant recipes, inspect compiled prompts, or test the NES 2A03 CPU synth without a GPU.
3. **Set Up Local Generation (NVIDIA GPU)**: Click the bottom-left engine status indicator to start the local service or open **Engine & Settings**:
   - **Import Offline Bundle (Recommended)**: Select the downloaded `kakunouko` offline bundle folder directly—no JSON manifest file required (legacy `0.2.0` / `0.3.2` bundles remain supported).
   - **One-Click Online Setup**: Automatically detects your GPU, recommends precision, and downloads missing engine binaries, runtime, and model weights with resumable SHA-256 verification. To install or repair only the GPU environment, use **Engine & Settings → Environment → GPU environment**.
4. **Stay Up to Date**: From `0.4.3` on, Tape Deck looks for a new version at startup, at most every 6 hours, and under **Engine & Settings → Appearance**. The Windows installer version and the AppImage download it, check its SHA-512 and restart into it, each only after your click; they wait until running tasks have ended, and can go back to the version before. The portable zip, the tar.gz and a checkout open the download page instead. Songs, settings and models stay where they are.

### System Requirements

| Use Case | OS | GPU VRAM | Recommended Mode |
| --- | --- | --- | --- |
| Showcase audition, Song Reverse (CPU), NES 2A03 synth | Windows x64 / Linux x64 | None required | Built-in CPU & online cached library |
| Local music & SFX generation (minimum) | Windows x64 / Linux x64 | 6–8 GB NVIDIA GPU | `INT4` + `--staged` |
| Local music & SFX generation (recommended) | Windows x64 / Linux x64 | 10–16 GB NVIDIA GPU | `INT8` / `FP8` |
| Full-precision local generation | Windows x64 / Linux x64 | 24 GB+ NVIDIA GPU | `BF16` |

<details>
<summary><b>Upgrading from ACE Music Studio (0.1.0)</b></summary>

Tape Deck `0.1.0` shipped as **ACE Music Studio**. Newer versions no longer read anything under the old name:

- **One-time automatic data migration**: On first start, Tape Deck (desktop or CLI) renames `~/.ace-music-studio` to `~/.tape-deck`, rewrites internal paths (settings, works, models, GPU runtime), and moves desktop preferences from `ACE Music Studio` (`%APPDATA%` on Windows, `~/.config` on Linux) to `Tape Deck`. Close ACE Music Studio before launching; if migration fails, nothing is modified and Tape Deck exits with the reason so you can retry.
- **If both folders exist**: Tape Deck uses the new folder, leaves the old one untouched, and displays a notice on startup. Move anything you need, then remove the old folder.
- **Uninstall the old app separately**: Tape Deck installs side-by-side rather than overwriting ACE Music Studio. On Windows, uninstall *ACE Music Studio* in **Settings → Apps** (your data is kept); on Linux, delete the old AppImage/unpacked directory and desktop entry.
- **Windows GPU runtime**: If the migrated Python runtime fails to start, **Engine & Settings** (and `tape-deck doctor`) marks it missing—run one-click deploy (`tape-deck deploy`) to rebuild while keeping downloaded models. If that still fails, delete `%USERPROFILE%\.tape-deck\.runtime` and deploy again.
- **Moving to another disk**: Use **Settings → Environment** or `tape-deck data --move <folder>` (requires a filesystem supporting links; not exFAT/FAT32), and `tape-deck components folder` for shared SlassGear component storage.
- **Offline bundles**: Legacy `0.1.0` (`ace-offline/`) bundles no longer import. Use the current `kakunouko` offline bundle folder via **Settings → Environment → Import Offline Bundle**.
- **Environment variables, CLI & skill**: `ACE_MUSIC_STUDIO_HOME` / `ACE_STUDIO_ROOT` → `TAPE_DECK_HOME`; `ACE_MUSIC_LIBRARY_ORIGIN` → `TAPE_DECK_LIBRARY_ORIGIN`; `ACE_MUSIC_STUDIO_PYTHON` → `TAPE_DECK_PYTHON`. CLI commands `acemusic-cli` / `ace-music-studio` are replaced by `tape-deck`, and `skills/ace-music-studio/` by [`skills/tape-deck/`](skills/tape-deck/SKILL.md).

</details>

---

## Drive Tape Deck with AI Agents

Claude Code, Codex, and other AI coding agents can select presets, customize instrumentation and harmony, render local 48 kHz audio, separate stems, and run QA checks through the `tape-deck` CLI.

1. **Install the Agent Skill**:

   ```bash
   npx skills add SlassGear/tape-deck
   ```

   Or copy [`skills/tape-deck/`](skills/tape-deck/SKILL.md) into `~/.agents/skills/tape-deck/` or `.claude/skills/tape-deck/`.
2. **Start a fresh agent session** and describe what you want, for example:
   - *"Use Tape Deck to compose a 60s seamless D-minor Guofeng boss loop at 144 BPM and check its QA score."*
   - *"Reverse-engineer `refs/boss.mp3`, keep the tempo and key, and render a fresh 8-bit chiptune mashup."*
   - *"Generate four cinematic sub-bass impact SFX takes as WAV files and export the best one."*

> The desktop app and CLI share the same data folder (`~/.tape-deck` by default) and hold a directory lock while active—close the desktop app while an agent runs, then reopen it to audition the results.

---

## CLI & Development

The command is `tape-deck` (or `./tape-deck` from a source checkout).

### Common CLI Commands

```bash
# Check local binary, GPU runtime, model weights, and service health
./tape-deck doctor
./tape-deck deploy --source huggingface   # or --source modelscope
./tape-deck service start                 # optional persistent service

# Quick generation (default: midpoint/16, --quality fast|default|high, --abc opt-in)
./tape-deck gen --preset 8bit-bgm -d 30 -o outputs/tracks/game.mp3
./tape-deck gen "Warm jazz piano trio, brushed drums, instrumental" --bpm 92 --key "B♭ major" --quality high -o outputs/tracks/jazz.mp3

# Musician Mode (81 recipes, variants, loop mode, Score-Only Vocal->Ins transfer)
./tape-deck musician presets
./tape-deck musician gen --preset 70-kage-cyber-ninja-8bit --variant boss-phrygian -o outputs/tracks/boss.mp3
./tape-deck musician gen --preset 56-guofeng-battle-anthem --form-transfer -o outputs/tracks/battle_ins.mp3
./tape-deck musician gen --preset 59-guofeng-boss-demon-loop --loop-mode -o outputs/tracks/boss_loop.mp3

# Zero-VRAM 5-Channel NES 2A03 hardware render (<1s) & Film SFX
./tape-deck nes-render outputs/tracks/kage.abc --drums full_5ch_dpcm -o outputs/tracks/kage_nes.wav
./tape-deck sfx --preset 37-sfx-cinema-boom-braam --takes 4 -f wav

# Style Reverse, Section Edit, Stems, MP4 Export & Storage Management
./tape-deck reverse reference.mp3 --json
./tape-deck replace <session_id> --from 20 --until 30 -o outputs/tracks/replaced.mp3
./tape-deck stems <session_id> --model htdemucs-6s --install -o outputs/stems/demo/
./tape-deck export-mp4 outputs/tracks/boss.mp3 --style waveform --resolution 1080p -o outputs/videos/boss.mp4
./tape-deck components status
./tape-deck data --move /path/to/tape-deck-data
```

### Development & Testing

Requirements: **Python 3.12** and **Node.js 24+**. Note that `Makefile` sets `TAPE_DECK_HOME=$(CURDIR)` automatically so dev runs never touch your real `~/.tape-deck`.

```bash
make bootstrap    # Install desktop Node dependencies and kakunouko kit
make dev-demo     # Launch Electron in offline fixture/demo mode (no GPU required)
make dev          # Build frontend and launch Electron with full local Python backend
make test         # Run Python backend unit tests
make e2e          # Build UI and run headless Electron Playwright E2E suite
make pack         # Package platform installers + SHA256SUMS
```

Before opening a Pull Request, run the mandatory verification gates:

```bash
TAPE_DECK_HOME="$PWD" PYTHONUTF8=1 PYTHONPATH=src python3 -W error::ResourceWarning -m unittest discover -s tests -v
TAPE_DECK_HOME="$PWD" ./tape-deck qa check-static --root .
TAPE_DECK_HOME="$PWD" ./tape-deck qa check-reverse --root . --require-onnx
npm --prefix desktop run build && npm --prefix desktop test
```

---

<a id="benchmarks"></a>

## Benchmarks & QA Scorecard

Every preset, non-standard scale, and control axis is objectively scored on local GPU (`RTX 4070 SUPER`, `ACE-Music-V1-Flash`) and enforced by zero-GPU CI gates (`2027-01-01` snapshot, synced with [`docs/QA_REPORT.md`](docs/QA_REPORT.md) and [`docs/qa_benchmark_summary.json`](docs/qa_benchmark_summary.json)):

| QA Tier / Gate | Measured Score | Pass Rate | Summary & Enforcement |
| --- | ---: | ---: | --- |
| **Overall Composite Score** | **97.59 / 100 (S)** | **PASS** | Threshold `>= 90.0`; synced across `QA_REPORT.md`, `qa_benchmark_summary.json` & CI |
| **Tier 1 · Static Catalog & Lint Gate** | **100.0 / 100** | **81 / 81** | 67 top-level presets + 14 inline variants (9 families) = 81 verified recipes (`75` Music + `6` SFX), 52 showcases, 163 modules, 19 modes, Rule 9 `75/75`, Prompt Lint `100.0`, 0 conflicts (`qa check-static`) |
| **Tier 2 · 18-Axis Control Ablations** | **96.43 / 100 (S)** | **18 / 18** | Base 6 axes (`99.68`) + Style Reverse, Retake, ONNX tagging, world/ethnic scales, ABC skeleton, Section Edit, HTDemucs/MP4, Organic Arc, Score-Only Vocal→Ins, Game OST & 12-TET modal reverse |
| **Tier 3 · All 81 Recipes (Real GPU Audio)** | **96.35 / 100 (S)** | **81 / 81** | `75` full-form music + `6` Film SFX · min **92.2 (A)** · all `>= 90.0` (Rule 6 & Rule 10) |
| **Rule 8 · Mandatory CPU ONNX Reverse Gate** | **97.86 / 100 (S)** | **9 / 13 Exact Keys** | Local PANNs MobileNetV2 ONNX (~20 MB, 0 VRAM) · `min 92.6`, `fp = 0` · enforced on Linux & Windows CI (`--allow-fallback` smoke `80.30`) |
| **Desktop Capabilities** *(excluded from composite)* | **92.7 / 100 (A)** | **9 / 9** | Recipe restore, reverse switches, timeline, score editing, quick create & queue, section edit/stems/MP4, dual-form timeline & real-time QA |

Reproduce CI QA gates locally with `./tape-deck qa check-static --root .` and `./tape-deck qa check-reverse --root . --require-onnx`. Full per-preset acoustic metrics, ablation logs, and historical milestones live in [`docs/QA_REPORT.md`](docs/QA_REPORT.md).

---

## Documentation

| Topic | Link |
| --- | --- |
| Online Interactive Manual (Audition + Screenshots) | [English](https://slassgear.com/en/tools/tape-deck/manual/) · [简体中文](https://slassgear.com/tools/tape-deck/manual/) |
| In-Repo Illustrated User Manual | [docs/USER_MANUAL.md](docs/USER_MANUAL.md) |
| Musician Prompting & Arrangement Handbook | [docs/MUSICIAN_HANDBOOK.md](docs/MUSICIAN_HANDBOOK.md) |
| Engine, Music Theory & World Scales Knowledge Base | [docs/knowledge/README.md](docs/knowledge/README.md) |
| Information Architecture & UX Baseline | [docs/DESIGN_INFORMATION_ARCHITECTURE.md](docs/DESIGN_INFORMATION_ARCHITECTURE.md) |
| QA Specification, Methodology & Full Report | [QA_SPEC.md](docs/QA_SPEC.md) · [QA_METHODOLOGY.md](docs/QA_METHODOLOGY.md) · [QA_REPORT.md](docs/QA_REPORT.md) · [qa_benchmark_summary.json](docs/qa_benchmark_summary.json) |
| Third-Party Licenses & Provenance | [THIRD_PARTY.md](THIRD_PARTY.md) · [LICENSE-VI.md](LICENSE-VI.md) |

---

## License

Tape Deck is licensed under the **[Functional Source License, Version 1.1, MIT Future License (`FSL-1.1-MIT`)](LICENSE)** (Fair Source / Source-Available):

- **Free for personal & commercial use**: Individuals, indie teams, and studios may use it free of charge and pass on free copies that keep the copyright notice and license.
- **No commercial competing use, paid reselling, or hosted substitutes**: For 2 years from each version's release, you may not sell it, repackage or rebrand it as a competing commercial product, or offer it as a paid hosted service.
- **Converts to MIT after 2 years**: Each version automatically becomes available under the MIT License on the second anniversary of its release.
- **Your outputs**: SlassGear claims no rights or royalties over what you create.
- **SlassGear visual identity**: Names, logos, animations, and machine artwork are not covered by this license, nor by MIT later; they are governed by [LICENSE-VI.md](LICENSE-VI.md).
- **Third-party components and models** stay under their own licenses, listed in [THIRD_PARTY.md](THIRD_PARTY.md).
- **Earlier versions**: Applies from `v0.3.2` onward. `v0.3.1` remains under the SlassGear license shipped with it; `v0.3.0` and earlier remain under MIT permanently.

### ACE Music v1 Flash

Local music generation uses [ACE-Music-V1-Flash](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash) by [ACE Music](https://acemusic.ai):

- **Code & LM base**: Engine code and Qwen3.5-2B-Base are licensed under **Apache 2.0**.
- **Model weights**: Licensed under the **ACE Music v1 Flash Community License Agreement** (full texts in [`licenses/ace-music/`](licenses/ace-music/) and summarized in [THIRD_PARTY.md](THIRD_PARTY.md)). Commercial use is subject to its conditions, including a revenue threshold and a separate license for services built primarily for music generation.

---

## More from SlassGear

- **[SG-00 Magi Dock](https://github.com/SlassGear/magi-dock)** — Local-first web command dock for Claude Code, Codex & Antigravity CLIs (`#F59E0B`)
- **[SG-01 Rift Frame](https://github.com/SlassGear/rift-frame)** — Offline-first pixel character animation workshop (`#F43F5E`)
- **[SG-02 Null Matte](https://github.com/SlassGear/null-matte)** — Browser-local sprite sheet chroma-key & alpha-matting workbench (`#22D3EE`)
- **[SG-03 Tape Deck](https://github.com/SlassGear/tape-deck)** *(this repo)* — Local-first AI music & SFX workshop powered by ACE-Music (`#4ADE80`)
- **[SG-04 Shot Rail](https://github.com/SlassGear/shot-rail-releases)** — Local AI video director's desk on one timeline (`#A855F7`)
- **[SG-05 The Silent Cartographer](https://github.com/SlassGear/silent-cartographer)** — Local image & style workshop for game and concept art (`#3B82F6`)
- **[SG-06 Beat Cel](https://github.com/SlassGear/beat-cel)** — Browser-local frame timing editor for pixel animation (`#F472B6`)

<sub>Tool hangar & downloads: <a href="https://slassgear.com">slassgear.com</a> · Made by <b>winkidney</b></sub>
