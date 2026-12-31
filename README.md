<div align="center">
  <p>
    <img src="docs/assets/sg-03-cart-256.png" alt="SG-03 Tape Deck Cartridge" width="112" height="112" />
    &nbsp;&nbsp;&nbsp;&nbsp;
    <img src="docs/assets/sg-03-unit-256.png" alt="SG-03 Tape Deck Unit" width="112" height="112" />
  </p>

  <h1>SG-03 Tape Deck</h1>

  <p>
    <strong>Local-first AI Music Creation Studio &amp; CLI</strong> · Powered by <a href="https://huggingface.co/ACE-Music/ACE-Music-V1-Flash">ACE-Music-V1-Flash</a> by <a href="https://acemusic.ai">ACE Music</a><br />
    <sub>SG-03 本地作曲工坊 · Part of the <a href="https://slassgear.com">SlassGear</a> Creator Toolkit · Formerly <em>ACE Music Studio</em></sub>
  </p>

  <p>
    <a href="https://github.com/SlassGear/tape-deck/actions/workflows/ci.yml"><img src="https://github.com/SlassGear/tape-deck/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
    <a href="https://github.com/SlassGear/tape-deck/releases"><img src="https://img.shields.io/github/v/release/SlassGear/tape-deck?include_prereleases&amp;label=release" alt="Release" /></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-FSL--1.1--MIT-4ADE80.svg" alt="License: FSL-1.1-MIT" /></a>
    <img src="https://img.shields.io/badge/platform-Windows%20x64%20%7C%20Linux%20x64-252A34.svg" alt="Platforms" />
    <img src="https://img.shields.io/badge/audio-48%20kHz%20Stereo-252A34.svg" alt="48 kHz Stereo" />
  </p>

  <p>
    <a href="#english">English</a> ·
    <a href="#简体中文">简体中文</a> ·
    <a href="docs/USER_MANUAL.md">User Manual (图文手册)</a> ·
    <a href="https://slassgear.com/tools/tape-deck/manual/">Interactive Manual</a> ·
    <a href="#benchmarks">Benchmarks</a> ·
    <a href="#quick-start">Quick Start</a> ·
    <a href="#cli-reference">CLI</a> ·
    <a href="#ai-agent-skill">Agent Skill</a> ·
    <a href="#development">Development</a> ·
    <a href="#license">License</a>
  </p>
</div>

<p align="center">
  <img src="docs/screenshots/21-slassgear-theme-simple-zh.png" alt="Quick create (SlassGear Dark Theme)" width="49%" />
  <img src="docs/screenshots/22-slassgear-theme-pro-zh.png" alt="Pro Modular DAW Studio (SlassGear Dark Theme)" width="49%" />
</p>
<p align="center">
  <img src="docs/screenshots/15-simple-studio-en-light.png" alt="Quick create (Light Theme · English)" width="49%" />
  <img src="docs/screenshots/20-about-nameplate-zh-dark.png" alt="SG-03 Tape Deck Unit Nameplate" width="49%" />
</p>
<p align="center">
  <img src="docs/screenshots/18-style-reverse-zh-dark.png" alt="Song reverse in three steps" width="49%" />
  <img src="docs/screenshots/19-retake-dialog-zh-dark.png" alt="Native Engine Retake Timeline Dialog" width="49%" />
</p>

---

<a id="english"></a>

## Overview

**Tape Deck (`SG-03`)** is a cross-platform, offline-first desktop application and CLI for local AI music composition, sound effect design, and audio-driven remixing. It runs **48 kHz stereo** inference locally on your own GPU (powered by [ACE-Music-V1-Flash](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash)), requires zero cloud subscriptions, and ships with **52 verified audio showcases** plus **67 top-level archetype presets + 14 inline sub-variants = 81 verified playable recipes** (`75` Music + `6` Film SFX) you can audition without a GPU (Scheme A online-first SHA-256 cached audio; `0 MB` bundled in installers).

> **Upgrading from ACE Music Studio?** See [Upgrading from ACE Music Studio](#upgrading-from-ace-music-studio).

---

## Features

- **Three ways to make a track**:
  - **Quick create**: Starts blank: write one sentence or pick a style, then compare two takes. All **67 top-level styles** (with **14 inline sub-variants** across **9 archetype families** = **81 verified playable recipes**) and your own presets can be searched and auditioned on the page; score first (`abc=False` by default in V8.8 to match upstream polyphony & anti-repetition, opt-in 1-click toggle or auto-enabled for score covers / Vocal-to-Ins), ×1/×2/×4 and **New seeds** or **Safe + creative** sit next to the generate button. Styles, showcase examples, `.txt`/`.lrc` lyrics and reference audio can be dropped anywhere on the editor.
  - **V8.8 Restored Anti-Repetition & Quality Defaults (`midpoint/16` + 3-Tier Quality + Upstream `abc=False`)**: Music & SFX both default to the balanced official production solver **`midpoint / 16`** (`32 NFE`), while Studio UI and CLI (`--quality {fast,default,high}`) offer 3 one-click music quality tiers — **Fast (`ab3 / 15`, 16 NFE, ~2× faster drafting)**, **Default (`midpoint / 16`, 32 NFE)**, and **High (`euler50 / 50`, 50 NFE, fine high-frequency detail, ~1.6× slower)** — with manual `sampler`/`steps` overrides right below (`Custom` badge when deviating). Following controlled GPU A/B diagnostics, V8.8 restores upstream **`abc = False`** across music recipes, Worker, and CLI (`--abc` opt-in; auto-enabled for `.abc` score covers and `vocal-score-transfer`), raises Game Loop Mode **`loop_penalty`** floor from `1.05 → 1.18` (preserving explicit overrides such as `1.20` while regular music keeps `1.25`), fixes `safe-vs-creative` Take A so unlocked presets retain rich CoT arrangement expansion (`0.95 / 1.10`), and automatically skips **`hissyfilter`** on 8-bit chiptune tracks (keeping smart `0.25` for regular music when installed). Film & Cinema SFX remains strictly isolated on **`midpoint / 16`**, **`abc = False`**, **`loop_penalty = 1.2`**, **`hissyfilter = 0`**, and **`lock_plan_caption = True`**.
  - **V7.4 Restored Showcase Prompt Purity & 3-Tier Duration-Structure Adaptation**: Applying any offline showcase (`01`–`64`) keeps unmodified prompts 100% verbatim via `baseStageCues`, duplicate-progression guard, and CJK-in-EN guard (`01-8bit-bgm-ambient`: `327 / 327` chars, zero bloat). Duration-structure health uses 3 severity tiers (`ok | advisory | warning`): **Strict (`structure_enforced=True`)** covers vocal songs, locked ABC scores, and **Method ② (`vocal-score-transfer` with `draftLyrics`)** (clicking built-in 6-section templates auto-syncs `<75s`/`>140s` durations to `100–105s` with Undo, leaving `Auto` untouched); **Soft Advisory (`structure_enforced=False`)** gives Method ① plain instrumentals non-blocking density tips plus 1-click duration/blueprint sync (and a generous `30–95s` window in Game Loop Mode).
  - **Tracks keep their whole recipe**: **Edit again** brings back the description, modules, sections, lyrics and settings a track was made from, and shows what has changed since. Replacing actions can be undone (`Ctrl+Z`).
  - **Two Proven Instrumental Form Methods (V7.2)**:
    - **Method ① Organic Stage-Arc + Game Loop Mode** (default): Compiles stage instrumentation evolution into natural `arrangement_arc` prose while preserving organic phrasing and seamless game BGM loops (`loop_mode=True`, `loop_penalty=1.18`).
    - **Method ② Fast Score-Only 6-Section Transfer (`Vocal → Ins`)**: Calls `acemusic v0.4.1` native Score-Only (`music=False, abc=True` in **`11.45s`** on RTX 4070 SUPER, ~5× faster than full vocal render) using 4 built-in 6-section `DRAFT_LYRICS_TEMPLATES` → deterministic `transfer_vocal_to_ins()` (`4.12 ms`) → single pure-instrumental render (`99.0/100 S`, with optional `keep_vocal_reference=True` for same-timestamp A/B comparison).
  - **Native 4-Theme Synchronized Multi-Lane Timeline (`TrackTimelineView`) & V8.6 3-Domain Pluggable QA Scorecard**: Scrubbable waveform + playhead + Lane A (actual ABC sections, bar counts, chord progressions) + Lane B (intended stage instrumentation & arc) + Loop & A/B toggles + automatic CPU 100-point QA routed across **3 Pluggable Domain Analyzers** (`StandardMusicAnalyzer`, `ChiptuneHardwareAnalyzer` with 4-D DSP purity gate + 5th LFSR snare/hi-hat `sfm_burst` sensor + ONNX negative modern-instrument guard, and `FilmSfxAnalyzer`) with **Two-Tier Severity** (hard-veto `fatal_issues` capped at `<= 79.9 C` vs non-blocking amber advisory `warnings` for ABC anti-monotony & missing LFSR drums) and on-demand `track.evaluateQa` RPC.
  - **V8.6 True 5-Channel NES 2A03 Hardware Waveform Synthesizer (`src/tape_deck/nes_synth.py`)**: Zero-VRAM deterministic CPU renderer (`< 1s` for a 55s track) turning any ACE-composed or user-edited ABC score directly into 100% pure NES 2A03 hardware waveforms (`Pulse 1` lead, `Pulse 2` arpeggio/harmony, `4-bit 16-step quantized Triangle Bass` in authentic `98–196 Hz` register, `15-bit LFSR Noise` snare/16th hi-hats/metallic ticks, and `1-bit DMC/DPCM` chip kick `360→92 Hz`, snare & bar-4/8 tom fills), with 3 switchable drum modes (`full_5ch_dpcm` / `lfsr_only` / `none`) via CLI (`tape-deck nes-render`) and 1-click Desktop UI re-render (`track.renderNesHardware`).
  - **Scores you can go on from & 1-Click Instrumental Transfer**: See a track's score as sheet music, a piano roll or ABC, listen to it, change notes, or click **Turn instrumental** (YuE2-style `Vocal → Ins` note transfer keeping chords) to render any vocal melody purely instrumentally.
  - **Works and queue**: Search, filter and sort your tracks, and favourite, export or delete many at once. New requests wait in line while one is rendering.
  - **Song reverse**: Start from a song you like, see its tempo, key, sections and instruments, and choose what to keep and what to change.
  - **Musician**: A searchable library, a timeline and an inspector. Drag modules onto the whole song or one section (or click, or use the keyboard); the inspector shows only what is selected and says what it affects. Advanced engine settings live in one place that lists what you changed. Ships with **67 top-level archetype presets + 14 inline sub-variants across 9 archetype families = 81 QA-verified playable recipes** (`75` full-form music — including `#70` KAGE 3 variants K1/K2/K3, locked-caption hardware 8-bit chiptune loops, anti-cinematic Game OSTs, high-energy Guofeng battle & seamless Game Earworm Loop presets, Chinese Guofeng, Japanese traditional, Viking-age Nordic Neo-Folk, Celtic & Silk Road folk — plus `6` Film SFX, with `12` backward-compatible `PRESET_ID_ALIASES`), **10 ensembles**, **19 musical modes & non-standard ethnic/game scales**, **163 instrument/SFX modules**, **9 song forms** (including `game-earworm-loop`), and **4 curated 6-section draft lyrics templates**.
- **Audio-Driven Creation Loop**:
  - **Style Reverse (`Audio → Style`)**: Drop any `.mp3`/`.wav`/`.flac`/`.ogg`/`.m4a`/`.aac` reference track for instant offline MIR profiling (BPM, 24-key detection, spectral/rhythm/space descriptors, Top-3 preset matches, bilingual prompts), with optional OpenAI-compatible Multimodal Audio LLM enrichment and automatic local fallback.
  - **Native Edit Suite (`acemusic v0.4.1`)**: Visual 3-tab edit dialog supporting **Continue from Cut Point** (with ABC score-prefix retake), **Native Section Replace / Insert / Cut** (with optional lyric & caption edits and sample-exact preservation outside the join), and **Rerender Variation** (`strength` + `hissyfilter`), plus **Upload & Encode External Audio** (`POST /api/sessions/{id}/encode`) and **Ogg Vorbis (`.ogg`)** output.
  - **HTDemucs 4-Stem & 6-Stem Separation & DAW Mixer**: One-click SHA-256 verified install of `audiocpp_server` + `htdemucs` (4-stem) / `htdemucs-6s` (6-stem: drums, bass, other, vocals, guitar, piano) with Solo/Mute/0–200% gain preview and remix export directly into your Works library.
  - **Lightweight `ffmpeg` MP4 Video Export**: Export any track to 720p/1080p H.264/AAC `.mp4` with **Waveform**, **Spectrum**, or **Black Screen** visuals in 2–6s — zero extra ML models required.
  - **ABC Cover Transcription**: Optional local [SheetSage2](https://huggingface.co/spaces/chrisdonahue/sheetsage) audio-to-ABC melody transcription with transpose and octave shifting.
- **Fast Film & Cinema SFX Workflow**: Dedicated `1.0–10.0s` SFX mode with 6 cinema presets, `×4` take bursts, automatic silence trimming (`-45 dBFS`), click-free edge fades (`5ms`/`35ms`), `-1 dBFS` peak normalization, and direct WAV export.
- **Unified 8-Category × 8-Mood Showcase & Online-First Cached Library**: **52 verified audio showcases** (including 8-genre A/B benchmarks, bilingual vocal demos, Film SFX, 10 V7.2 original **320 kbps MP3** showcases, and 9 V8.3 Game OST showcases with `score_abc`, `stage_markers`, and precomputed 4-dimension QA) + **67 top-level archetype presets & 14 inline sub-variants (`81` unique verified recipes, `93` manifest keys incl. `12` legacy aliases, `103` unique SHA-256 MP3 objects online)** with 100% SHA-256 verified preview audio streamed & cached on demand from `https://slassgear.com/music/library/index.json` (**0 MB bundled audio in installers**), direct 1-click prompt copy on preset cards & building blocks, and 1-click audition audio download.
- **One-Click Local Engine & Offline Bundles**: Automatic GPU detection and precision recommendation, Hugging Face / ModelScope and PyPI mirror selection, plus zero-copy offline bundle import.
- **Bilingual & Themed**: Instant English / Simplified Chinese switching with **Dark Studio**, **Light**, **System**, and optional **SlassGear Tactical Dark (`#14171D` / `#4ADE80`)** themes, and 90–150 % zoom.

---

## System Requirements

| Use Case | OS | GPU VRAM | Recommended Mode |
| --- | --- | --- | --- |
| Offline showcase audition & prompt library | Windows x64 / Linux x64 | None required | Built-in showcase & templates |
| Local music & SFX generation (minimum) | Windows x64 / Linux x64 | 6–8 GB NVIDIA GPU | `INT4` + `--staged` |
| Local music & SFX generation (recommended) | Windows x64 / Linux x64 | 10–16 GB NVIDIA GPU | `INT8` / `FP8` |
| Full-precision local generation | Windows x64 / Linux x64 | 24 GB+ NVIDIA GPU | `BF16` |

---

<a id="quick-start"></a>

## Quick Start

### 1. Download a Prebuilt Release

Grab the latest installer from [GitHub Releases](https://github.com/SlassGear/tape-deck/releases):

- **Windows x64**: `Tape-Deck-<version>-win-x64.exe` (NSIS installer) or `Tape-Deck-<version>-win-x64.zip` (portable)
- **Linux x64**: `Tape-Deck-<version>-linux-x86_64.AppImage` or `Tape-Deck-<version>-linux-x64.tar.gz`

### 2. Audition Offline or Deploy Local Engine

1. Open **Tape Deck** and browse **Templates & Showcase** to audition all 52 verified audio showcases and 81 preset/variant recipes — no GPU needed.
2. To generate new tracks locally, open **Engine & Settings** and click **One-Click Auto Deploy & Download** (or **Import Offline Bundle** if you already have the model weights), then click **Start Local Service**.

### 3. Run from Source

```bash
git clone https://github.com/SlassGear/tape-deck.git
cd tape-deck
make bootstrap   # Install desktop frontend dependencies
make dev-demo    # Launch Electron in offline fixture/demo mode (no GPU needed)
make dev         # Launch Electron with full local Python backend
```

---

<a id="cli-reference"></a>

## CLI Reference

The command is `tape-deck` (or `./tape-deck` from a source checkout).

```bash
# Check local binary, Python/GPU runtime, model weights, and service health
./tape-deck doctor

# One-click deploy native acemusic binary, GPU runtime, and model weights
./tape-deck deploy --source huggingface

# Optional persistent background service (auto-managed per run if omitted)
./tape-deck service start
./tape-deck service stop

# Quick music generation from presets or prompts (V7.4 defaults: midpoint/16, --abc on, --penalty 1.25, smart hissyfilter 0.25; --quality fast|default|high)
./tape-deck gen --preset 8bit-bgm -d 30 -o outputs/tracks/game.mp3
./tape-deck gen --preset 8bit-bgm --quality high -d 60 -o outputs/tracks/game_high.mp3
./tape-deck gen --preset lofi-chill --ambient -d 45 --seed 42 --quality fast --no-abc -o outputs/tracks/lofi.flac
./tape-deck gen "Warm jazz piano trio, brushed drums, instrumental" --bpm 92 --key "B♭ major" -o outputs/tracks/jazz.mp3

# Musician Mode (67 top-level presets + 14 inline variants = 81 recipes, 19 modes/scales, 9 blueprints, 4 draft lyrics templates, Score-Only transfer & Loop mode, 100-pt QA)
./tape-deck musician presets
./tape-deck musician compile --preset 08-lofi-tokyo-rain --bpm 72 --key "D minor" --lang en --json
./tape-deck musician skeleton --preset 46-guofeng-wuxia-jianghu -o outputs/tracks/wuxia_skeleton.abc
./tape-deck musician gen --preset 46-guofeng-wuxia-jianghu --lock-plan -o outputs/tracks/wuxia.mp3
./tape-deck musician gen --preset 56-guofeng-battle-anthem --form-transfer -o outputs/tracks/battle_ins.mp3
./tape-deck musician gen --preset 59-guofeng-boss-demon-loop --loop-mode -o outputs/tracks/boss_loop.mp3
./tape-deck musician gen --preset 61-8bit-nes-pure-chip -o outputs/tracks/nes_chip.mp3
./tape-deck musician gen --preset 70-kage-cyber-ninja-8bit --variant boss-phrygian
./tape-deck score to-instrumental song.abc -o song_instrumental.abc --json

# True 5-Channel NES 2A03 Hardware Waveform Synthesizer (zero-VRAM CPU render < 1s; drums: full_5ch_dpcm | lfsr_only | none)
./tape-deck nes-render outputs/tracks/kage.abc --drums full_5ch_dpcm -o outputs/tracks/kage_nes_5ch.wav
./tape-deck nes-render outputs/tracks/kage.abc --drums lfsr_only -o outputs/tracks/kage_nes_lfsr.wav

# Fast Film & Cinema SFX (auto silence trim + fade + -1 dBFS normalize)
./tape-deck sfx --preset 37-sfx-cinema-boom-braam --takes 4 -f wav

# Audio-driven workflows: Style Reverse, Native Retake / Section Edit / Rerender / Upload Encode, Stems & MP4 Export
./tape-deck reverse examples/showcase/audio/01_8bit-bgm_ambient.mp3 --json
./tape-deck retake <session_id> --at 18.0 --seed 2026 -o outputs/tracks/retake.mp3
./tape-deck replace <session_id> --from 20 --until 30 --hissyfilter 0.4 -o outputs/tracks/replaced.mp3
./tape-deck replace <session_id> --from 24 --length 8 -o outputs/tracks/inserted.mp3
./tape-deck replace <session_id> --from 20 --until 30 --cut -o outputs/tracks/cut.mp3
./tape-deck rerender <session_id> --strength 0.45 --hissyfilter 0.5 -f ogg -o outputs/tracks/variation.ogg
./tape-deck encode my_song.mp3 --title "Demo" --json
./tape-deck stems <session_id> --model htdemucs-6s --install -o outputs/stems/demo/
./tape-deck export-mp4 outputs/tracks/wuxia.mp3 --style waveform --resolution 1080p -o outputs/videos/wuxia.mp4
./tape-deck cover melody.wav "8-bit chiptune adventure synth" --transpose 2 -o outputs/tracks/cover.mp3

# Zero-GPU static QA admission gate (Rules 1-5 & Rule 9 Section Restoration), prompt linter & Rule 9 check
./tape-deck qa check-static
./tape-deck qa check-sections
./tape-deck qa check-prompt "Warm lo-fi beats, dusty Rhodes piano, 78 BPM" -d 90
./tape-deck qa check-case --id 01-8bit-bgm-generic --json
```

---

<a id="ai-agent-skill"></a>

## AI Agent Skill

Tape Deck ships a ready-to-use Agent Skill at [`skills/tape-deck/`](skills/tape-deck/SKILL.md). Copy `skills/tape-deck/` into `~/.agents/skills/tape-deck/` or `.claude/skills/tape-deck/` so coding assistants can select presets, edit instrumentation/harmony/mixing, render local audio, and run QA checks automatically.

---

<a id="upgrading-from-ace-music-studio"></a>

## Upgrading from ACE Music Studio

Tape Deck 0.1.0 shipped as ACE Music Studio. Newer versions no longer read anything under the old name:

- **Your data moves once.** On first start, Tape Deck (desktop or CLI) renames `~/.ace-music-studio` to `~/.tape-deck` and updates the paths stored inside it (settings, track library, model folder, GPU runtime), so nothing is downloaded again. The desktop app also moves its preferences from the `ACE Music Studio` app-data folder (`%APPDATA%` on Windows, `~/.config` on Linux) to `Tape Deck`. Close ACE Music Studio first; if the move fails, nothing is changed and Tape Deck says why and exits, so the move is tried again at the next start.
- **If both folders exist**, Tape Deck uses the new one, leaves the old one untouched and shows a notice at each start. Move anything you still need into the new folder, then delete the old one.
- **The old install stays separate.** Tape Deck installs as a new app instead of upgrading ACE Music Studio in place. On Windows, uninstall *ACE Music Studio* from *Settings → Apps* (its uninstaller keeps your data); on Linux, delete the old `ACE-Music-Studio-*.AppImage` or unpacked folder and any menu entry it added.
- **GPU runtime on Windows:** after the move Tape Deck checks that the engine's Python runtime still starts. If it does not, *Engine & Settings* shows the runtime as missing (`tape-deck doctor` too); run the one-click deploy (or `tape-deck deploy`) to rebuild it, which keeps the downloaded models. If that still fails, delete `%USERPROFILE%\.tape-deck\.runtime` and deploy again.
- **Another disk:** *Settings → Environment* moves songs, settings, runtime and music model together (`tape-deck data --move FOLDER`); that disk needs a file system with links, so not exFAT or FAT32, and the folders for stem models and packs that all SG tools share (`tape-deck components folder`).
- **Offline bundles:** bundles made for ACE Music Studio 0.1.0 (`ace-offline/`) no longer import. Starting with `0.4.0-preview.1`, Tape Deck uses native `kakunouko` offline bundle folders—open *Settings → Environment* → *Import Offline Bundle* and select the downloaded folder directly (no JSON manifest file needed; legacy `0.2.0` / `0.3.2` bundles with `tape-deck-offline-*.json` remain supported).
- **Environment variables:** `ACE_MUSIC_STUDIO_HOME` and `ACE_STUDIO_ROOT` are no longer read; set `TAPE_DECK_HOME` instead (a folder chosen that way is used where it is and not moved). `ACE_MUSIC_LIBRARY_ORIGIN` is now `TAPE_DECK_LIBRARY_ORIGIN` and `ACE_MUSIC_STUDIO_PYTHON` is now `TAPE_DECK_PYTHON`.
- **Commands and skill:** `acemusic-cli` and `ace-music-studio` are gone; use `tape-deck`. If you copied `skills/ace-music-studio/`, replace it with [`skills/tape-deck/`](skills/tape-deck/SKILL.md).

---

## Benchmarks & QA Scorecard

<a id="benchmarks"></a>

Every preset, non-standard scale, and control capability in Tape Deck is objectively scored on local GPU (`RTX 4070 SUPER`, `ACE-Music-V1-Flash`) and enforced by zero-GPU CI gates (`qa check-static` & Rule 8 `qa check-reverse --require-onnx`). Full per-preset acoustic metrics live in [`docs/QA_REPORT.md`](docs/QA_REPORT.md) and [`docs/qa_benchmark_summary.json`](docs/qa_benchmark_summary.json).

### Project QA Summary (`2026-12-29`)

| QA Tier / Gate | Measured Score | Pass Rate | Highlights & Enforcement |
| --- | ---: | ---: | --- |
| **Overall Composite Score** | **97.57 / 100 (S)** | **PASS** | Threshold `>= 90.0`; synced across `docs/QA_REPORT.md`, `qa_benchmark_summary.json` & CI |
| **Tier 1 · Static Catalog & Lint Gate** | **100.0 / 100** | **81 / 81** | **67 top-level archetype presets** (`61` Music + `6` SFX) + **14 inline sub-variants** across **9 families** = **81 unique verified recipes** (`75` Music + `6` SFX) + **12 `PRESET_ID_ALIASES`** · **8 unified categories** · **8 mood colors** · 10 ensembles · **163** modules · **20** motifs · **19** modes · **29** mixing · **41** atmospheres · 9 blueprints · 4 draft lyrics templates · **100% Scheme A SHA-256 audio coverage (`81/81` recipes, `93` manifest keys, `103` unique SHA-256 MP3 objects online, `0 MB` in installers + `52/52` showcases)** · **Rule 9 `75/75` (`100.0`)** · **Prompt Lint `81/81` (`min 100.0 / 0 warnings`)** (`qa check-static`) |
| **Tier 2 · 18-Axis Control Ablations** | **96.43 / 100 (S)** | **18 / 18** | Base 6 axes + Style Reverse, Retake, 3-mode variation, ONNX tagging, non-standard scales, V6.6 ABC skeleton, V7.0 Section Edit (`96.0`) & HTDemucs/MP4 (`97.5`), V7.1 Organic Arc & Vocal→Ins (`96.5`), V7.2 Score-Only Transfer & Multi-Lane QA Timeline (`97.6`), V8.3 Anti-Cinematic Game OST & 0-VRAM Vocal Reverse (`95.2`), **V8.4 Mandatory CPU ONNX 12-TET Modal Reverse, Closed-Loop QA & 1990 KAGE Remake (`96.4`)** |
| **Tier 3 · All 81 Verified Recipes Real GPU Audio** | **96.27 / 100 (S)** | **81 / 81** | `67` top-level presets + `14` inline sub-variants (`75` full-form music + `6` Film SFX) · min **92.2 (A)** · **V8.5 `#70` KAGE 3 variants live: K1 `95.6 (S)` / K2 `95.6 (S)` / K3 `95.0 (S)`** · V7.3 locked 8-bit `3/3 × 100.0 (S)` · V8.3/V8.4 Game OST `64`–`79` **16/16 avg 94.42 (0 issues)** · all `>= 90.0` (Rule 6 & Rule 10) |
| **Rule 8 · Mandatory CPU ONNX Reverse Gate** | **97.86 / 100 (S)** | **9 / 13 Exact Keys** | PANNs MobileNetV2 ONNX (~20 MB, 0 VRAM, mandatory by default via `OnnxTaggerRequiredError` + `deploy` auto-install) · 12-TET parabolic chromagram lifted exact keys **`6/13 → 9/13`** · `min 92.6`, **`fp = 0`** · enforced on **both Linux & Windows CI**; explicit `--allow-fallback` smoke **`80.30`** (`fp = 2 <= 2`) |
| **Desktop Capabilities** (not in the composite) | **92.7 / 100 (A)** | **9 / 9** | Recipe restore 92 · reverse switches 90 · timeline 91 · score editing 92 · quick create & queue 91 · ABC skeleton & score retake 93 · V7.0 Section Edit/Stems/MP4 94 · V7.1 Organic Stage-Arc & Vocal→Ins 95 · V7.2 Dual-Form Timeline & Real-Time QA Scorecard 96 *(V8.4 adds modal/spectral reverse cards & closed-loop QA diagnostics UI)* |

- **V8.6 Highlights — 3-Domain Pluggable QA, ABC Anti-Monotony Warnings & True 5-Channel NES 2A03 Hardware Synth**: Splits track QA into a shared core (`src/tape_deck/qa.py`) + 3 pluggable domain analyzers (`StandardMusicAnalyzer`, `ChiptuneHardwareAnalyzer` in `src/tape_deck/qa_chiptune.py`, and `FilmSfxAnalyzer`) with a unified output schema (`analyzer_domain`, `warnings`, `fatal_issues`, `remediations`). Enforces a **Two-Tier Severity** model (`fatal_issues` hard-veto ceiling `passed=False / <= 79.9 C` only on true hard defects vs non-blocking amber `warnings` for ABC anti-monotony `single_chord_stasis / low_bar_diversity / excessive_rest_bars / copy_paste_2bar_loop` and missing LFSR percussion), upgrades strict pure-chip QA (`nes-2a03-pure`, `gameboy-dmg-pure`) with a **4-D DSP hardware purity gate** (`20–75 Hz <= 5%`, `35–95 Hz <= 8%`, `kick_spike <= 0.170`, mono `side/mid <= 0.050`) + **5th LFSR snare/hi-hat `sfm_burst` sensor** (`0.336–0.393` real NES vs `0.047–0.060` 0-drum) + ONNX negative contamination guard + pre-GPU static prompt lint, and introduces the zero-VRAM deterministic **5-Channel NES 2A03 Hardware Waveform Synthesizer** (`src/tape_deck/nes_synth.py`, `< 1s` CPU render, `full_5ch_dpcm` / `lfsr_only` / `none`, CLI `tape-deck nes-render` & Desktop RPC `track.renderNesHardware`).
- **V8.5 Preset Variants Highlights**: Organizes the catalog into **`67` top-level archetype presets** (`61` Music + `6` Film SFX) + **`14` inline sub-variants** across **`9` archetype families** (`70-kage-cyber-ninja-8bit` K1 `95.6 S` / `boss-phrygian` K2 `95.6 S` / `hd-stereo` K3 `95.0 S`, `01-8bit-virtuoso`, `03-8bit-boss-battle`, `55-guofeng-battle-epic`, `57-guofeng-changan-loop`, `46-guofeng-wuxia-jianghu`, `48-japanese-koto-hirajoshi`, `51-nordic-viking-ritual`, `34-cyberpunk-synthwave`) = **`81` total verified playable recipes** (`75` Music + `6` Film SFX) + **`12` backward-compatible `PRESET_ID_ALIASES`**, selectable via Studio variant chips, `parent@variant`, or CLI `--variant`. Scheme A manifest covers **`81/81` recipes** (`93` manifest keys incl. `12` legacy keys, `0 MB` in installers, `103` unique SHA-256 MP3 objects online), lifting Tier 3 to **`81/81` PASS (`96.27 / 100 S`, `min 92.2 A`)** while holding overall composite at **`97.57 / 100 (S)`** and Tier 1 static gate at **`100.0 / 100`** (`81/81` Prompt Lint `min 100.0`, `75/75` Rule 9 `100.0`, `52/52` showcases).

### V8.4 Highlights: Mandatory CPU ONNX 12-TET Modal Reverse, Closed-Loop Track QA & 1990 KAGE Remake

- **Mandatory CPU ONNX Reverse Engine & 12-TET Parabolic Modal Fitter**: Style Reverse now enforces real local CPU `onnx-panns` inference (`OnnxTaggerRequiredError`, automatic `ensure_local_audio_tagger` on `deploy`, explicit `--allow-fallback` opt-in, and **Windows + Linux CI** `--require-onnx` + `--allow-fallback` gates). Parabolic peak-interpolated 12-TET chromagrams eliminate Hann-window shoulder leakage, jumping Rule 8 exact keys from **`6/13 → 9/13`** (**`97.86 / 100 S`**, `min 92.6`, **`fp = 0`**; explicit fallback **`80.30`**, `fp = 2 <= 2`) and fitting all **19 catalog scales** alongside `L/M/H` spectral balance profiles.
- **Closed-Loop ABC / Spectral / ONNX Track QA & Static Prompt-Trap Linter**: `evaluate_track()` now runs `analyze_abc_melody_health()`, a genre-aware spectral sub-bass bloat guard, and ONNX audio-level genre/vocal auditing (emitting `diagnostics` while preserving the 4-key `breakdown` and 7-key `metrics`), closing the `lock_plan_caption` self-grading loophole. It caught the defective old `#70` baseline—dropping it from a false `95.6 (S)` to **`79.1 (C · FAIL)`** (`3 pitch classes / 94% repeats across 284 notes` + `low=71.5%/79.2%, mid=22.1%/17.6%`, ONNX `dubstep`)—with **`0/15` false positives** on clean V8.3 OSTs, while static linting blocks acoustic negative-mention traps and retro chip modern buzzword pollution (**`100.0 / 0 warnings`** across all 79 presets).
- **1990 *Shadow of the Ninja / KAGE* Authentic Modal Remake (RTX 4070 SUPER)**: Grounded in 9 real 1990 Famicom 2A03 tracks (true mono `W=0.0`, avg `L/M/H = 55.9 / 39.4 / 4.7%`, Track 4 `55.6 / 39.4 / 5.0%`), all three V8.4 remakes passed **`95.0–95.6 (S)`** with zero issues:

| Track / Remake Candidate | Key / Mode / BPM / Config | Stereo `W` | Reverse `L/M/H` | ABC Melody Health | ONNX Heard Genres | V8.4 QA Score |
| --- | --- | ---: | --- | --- | --- | ---: |
| Old `#70` Baseline *(caught & replaced)* | E minor (`aeolian`) / 154 / `p=1.05` (modern buzzwords) | `0.0829` | `79.2 / 17.6 / 3.2%` *(sub-heavy)* | **Collapsed**: `3` pcs / `94%` repeats (`284` notes) | `electronic, dubstep, video-game` | **79.1 (C · FAIL)** |
| **New `#70` (`K1-Pure2A03`)** | **D minor (`dorian`) / 156 / `p=1.20`, `lock=True`, `seed=19904`** | **`0.0666`** | **`43.1 / 49.2 / 7.6%`** *(lead-forward)* | **`8` pcs / `6.6%` repeats** (`213` notes) | **`electronic, video-game, soundtrack, techno`** | **95.6 (S · PASS)** |
| **`K2` (Boss `Phrygian + Hirajoshi`)** | E minor (`phrygian`) / 150 / `p=1.20`, `lock=True` | `0.1092` | **`54.5 / 42.6 / 2.9%`** *(matches 1990 Track 4)* | `8` pcs / `53.7%` repeats (`230` notes) | **TOP-1 `video-game`**, `soundtrack, electronic` | **95.6 (S · PASS)** |
| **`K3` (HD Light-Stereo `dOV6OLdp0m0` feel)** | D minor (`dorian`) / 156 / `p=1.22`, `lock=False` | `0.1523` | `34.2 / 57.0 / 8.8%` *(lead-forward)* | **`7` pcs / `6.1%` repeats** (`230` notes) | `metal, electronic, video-game` | **95.0 (S · PASS)** |

### V8.3 Highlights: Anti-Cinematic Game OST, 16 New Presets (`64`–`79`) & 0-VRAM Vocal Style Reverse

- **Anti-Cinematic Game OST Architecture & 9 New Scheme A Showcases (`43 → 52`)**: Adds **16 ludomusicology-grounded Game OST presets (`64`–`79`)**, `2` new modes (`jrpg-royal-road` `IV–V–iii–vi`, `ukrainian-dorian`), `21` instruments (`142 → 163`), `6` motifs (`14 → 20`), `5` mixing (`24 → 29`), and `16` atmospheres (`25 → 41`), backed by [`docs/knowledge/09_GAME_OST_AND_VOCAL_REVERSE_GUIDE.md`](docs/knowledge/09_GAME_OST_AND_VOCAL_REVERSE_GUIDE.md). Phase 1 7/7 RTX 4070 SUPER ablation scored **`93.0–95.6`** (avg **`94.31`**, `0` issues); all **16/16 presets (`64`–`79`)** passed at avg **`94.42`** (min **`92.2`**, max **`95.6`**, `6 S + 10 A`, `0` issues).
- **0-VRAM CPU Vocal Style Reverse (`classify_vocal_profile`)**: Extends PANNs MobileNetV2 ONNX to **13 AudioSet-527 vocal classes** (`ensemble / delivery / space`), achieving `0/9` false vocal triggers on instrumental presets `64`–`72` while distinguishing Soulsborne choir (`choir/liturgical-chant/wet-cathedral`), Persona 5 upfront vocal (`solo-vocal/soul-pop-lead/dry-upfront`), and Guofeng operatic battle (`solo-vocal/operatic-ethereal/wet-cathedral`) with zero Rule 8 regression.

| Preset Group / Representative ID | Style / Locked-Caption Invariant | Key / Mode / BPM | Duration | ONNX Vocal / Genre Evidence | QA Score |
| --- | --- | --- | ---: | --- | ---: |
| `64`–`69` (JRPG / Metroidvania / Big-Band / Gothic) | Anti-cinematic melody-first loops & duels (`6` presets) | `88–156` BPM (incl. `3/4` & `jrpg-royal-road`) | 55.0–89.4s | `0/6` false vocals · `65/69` hit `video-game`, `68` hits `swing,jazz` | **94.5–95.2** (3S / 3A) |
| `70-kage-cyber-ninja-8bit` | **Locked 1990 NES 2A03** (`lock_plan_caption=True`, V8.4 `K1-Pure2A03`) | D minor (`dorian`) / 156 | 54.40s | ONNX `electronic, video-game, soundtrack, techno` · `W=0.0666` · `ABC 8 pcs` | **95.6 (S)** |
| `71`–`72` (Tactical Mech / Katana Noir) | Dry claustrophobic pulse & sidechain dark-synth | `98` / `122` BPM (`phrygian` / `dorian`) | 59.5–59.8s | `0/2` false vocals · ONNX `electronic, techno, trance` | **95.0 / 95.5 (S)** |
| `73-witcher-slavic-white-voice` | **Locked Acoustic Folk** (`lock_plan_caption=True`, zero negative synth words) | E minor (`ukrainian-dorian`) / 128 | 60.02s | Vocal `0.131 → 0.496` · ONNX pure `asian, folk` | **94.6 (A)** |
| `74`–`76` (NieR / Persona 5 / Soulsborne) | Conlang vocalise, dry acid-jazz vocal & 3/4 Latin choir | `96` / `118` / `126` BPM | 89.2–94.6s | `76`: `choir/liturgical-chant/wet-cathedral` (`0.426`); `75`: `dry-upfront` (`0.249`) | **94.5 / 94.1 / 92.2 (A)** |
| `77`–`79` (Hades / ACG Rock-EDM / Guofeng Opera) | Close-mic folk lament, ACG rock-EDM & ZH operatic battle | `84` / `144` / `134` BPM | 84.6–94.3s | `79`: `solo-vocal/operatic-ethereal/wet-cathedral` (`0.428`, `classical,folk`) | **93.0 / 93.6 / 93.8 (A)** |

### V7.4 Highlights: `midpoint/16` Default + 3-Tier Quality, Showcase Prompt Purity & 3-Tier Duration Adaptation (RTX 4070 SUPER)

- **Restored `midpoint / 16` Default & 3-Tier Generation Quality (`--quality {fast,default,high}`)**: Music & SFX default to official **`midpoint / 16` (32 NFE)**, with one-click **Fast (`ab3 / 15`, 16 NFE)**, **Default (`midpoint / 16`, 32 NFE)**, and **High (`euler50 / 50`, 50 NFE)** tiers plus manual `Custom` override. Retained V7.3 music defaults (`abc = True`, `loop_penalty = 1.25` / Game Loop `1.05`, smart `hissyfilter = 0.25`, `--no-abc` opt-out) and strict SFX isolation (`midpoint / 16`, `abc = False`, `hissyfilter = 0`, `lock_plan_caption = True`).
- **Showcase Prompt Purity & 3-Tier Duration-Structure Adaptation (`ok | advisory | warning`)**: Clean `baseStageCues` + duplicate-progression & CJK-in-EN guards keep unmodified offline showcases 100% verbatim; Method ② (`vocal-score-transfer` with `draftLyrics`) joins vocal & locked ABC in Strict duration adaptation (auto-syncing `<75s`/`>140s` to `100–105s` on built-in 6-section templates), while Method ① plain instrumental provides non-blocking Soft Advisories and Game Loop Mode allows `30–95s`.
- **RTX 4070 SUPER Real GPU Verification** (`midpoint / 16` default, `clipped_ratio = 0.0`, `issues = []`):

| Verification Case | Focus | Prompt / Structure Check | Audio / GPU Time | ABC / Acoustic Metrics | QA Score |
| --- | --- | --- | ---: | --- | ---: |
| `01-8bit-bgm-ambient` | Clean showcase apply + `midpoint/16` default | `327 / 327` chars (**zero bloat**) | 60.0s / 38.61s | `1267` chars ABC · `W=0.1622` · `chroma=84.1%` | **95.6 (S)** |
| `56-guofeng-battle-anthem` | Method ② Score-Only + `structure_enforced=True` + `midpoint/16` | `severity=ok` (`85–135s`, rec `100s`) | 99.84s / 47.12s | `1714` chars ABC · `W=0.3489` · `chroma=78.2%` | **97.4 (S)** |

### V7.3 Highlights: Quality Defaults & 3 Locked 8-Bit Hardware Presets (`61`–`63` · RTX 4070 SUPER)

- **3 New Locked-Caption 8-Bit Chiptune Loops (`61`–`63`, existing `01`–`04` untouched with `lock_plan_caption = False`)** — **3/3 Perfect `100.0 / 100 (S)`** verified on `euler50 / 50` (V7.4 High tier) with `abc = True`, `hissyfilter = 0.25`, `loop_penalty = 1.05`, `clipped_ratio = 0.0`, `issues = []`:

| Preset ID | Hardware Chip Profile | Key / BPM / Loop | Audio / GPU Time | ABC / Key Acoustic Metrics | QA Score |
| --- | --- | --- | ---: | --- | ---: |
| `61-8bit-nes-pure-chip` | Locked 5-ch NES 2A03 (`twin-seeds`) | C major / 136 / `p=1.05` | 59.08s / 39.48s | `997` chars ABC · `W=0.0267` · `chroma=64.3%` | **100.0 (S)** |
| `62-8bit-dungeon-boss-locked` | Locked Dark Baroque 8-Bit Boss (`twin-seeds`) | D minor / 156 / `p=1.05` | 70.00s / 47.48s | `1526` chars ABC · `onset=4.21 Hz` · `chroma=65.9%` | **100.0 (S)** |
| `63-8bit-gameboy-chiptune-locked` | Locked 4-ch Game Boy DMG (`twin-seeds`) | G major / 118 / `p=1.05` | 54.08s / 36.19s | `844` chars ABC · `W=0.0105` · `chroma=90.6%` | **100.0 (S)** |

### V7.2 Highlights: Fast Score-Only Transfer & 6 New Presets (`55`–`60` · RTX 4070 SUPER)

- **Fast Score-Only `Vocal → Ins` End-to-End Benchmark**: Step 1 `compose_score_only(music=False, abc=True)` **`11.45s`** (~5× faster than full vocal render; 6-section ABC `intro/verse/chorus/verse/chorus/outro`, `1402 chars`, `136 BPM D minor`, `90s`) → Step 2 `transfer_vocal_to_ins()` **`4.12 ms`** (`169` notes moved, `50` chords kept, `post_has_vocal=False`) → Step 3 single pure-instrumental render **`44.15s`** (total **`55.60s`** for `89.04s` audio) → Step 4 CPU `evaluate_track_record_qa()` **`825.7 ms`** → **`99.0 / 100 (S)`** (`issues: []`).
- **6 New Musician Presets (`55`–`60`, 6/6 Grade `S`, Avg `98.13`) + 10 Archived 320 kbps Showcases (`55`–`64`, Avg `97.49`)**:

| Preset ID | Form Method / Loop | Key / Mode / BPM | Duration | QA Score |
| --- | --- | --- | ---: | ---: |
| `55-guofeng-battle-epic` (疾风破阵) | Method ① Organic Arc | D minor (`chinese-shang`) / 138 | 94.94s | **98.7 (S)** |
| `56-guofeng-battle-anthem` (破阵长歌) | Method ② Score Transfer (127 notes / 58 chords) | D minor (`chinese-shang`) / 136 | 99.96s | **99.7 (S)** |
| `57-guofeng-changan-loop` (烟火长安街) | Method ① Game Loop (`loop_penalty=1.05`) | G major (`chinese-zhi`) / 124 | 49.82s | **96.5 (S)** |
| `58-guofeng-wuxia-action-loop` (侠客闯关) | Method ① Game Loop (`loop_penalty=1.05`) | D minor (`chinese-shang`) / 128 | 49.87s | **96.9 (S)** |
| `59-guofeng-boss-demon-loop` (魔尊降临) | Method ① Game Loop (`loop_penalty=1.05`) | D minor (`chinese-shang`) / 144 | 54.79s | **99.7 (S)** |
| `60-symphonic-rock-boss-loop` (终焉试炼) | Method ① Game Loop (`loop_penalty=1.05`) | E minor (`phrygian`) / 150 | 55.03s | **97.3 (S)** |

### Highlighted Style & Non-Standard Scale Benchmarks (V6.5 · 90s RTX 4070 SUPER)

| Preset / Scale Family | Mode / Non-Standard Scale | Anchor Key / BPM | Rule 6 Score | Target In-Scale Chroma Energy (Lift vs Random) |
| --- | --- | --- | ---: | --- |
| `46-guofeng-wuxia-jianghu` (武侠江湖) | Chinese Shang (`1-2-4-5-b7`) | D minor / 118 | **98.1 (S)** | **57.0%** (**+15.4%** vs 41.7% 5-note random) |
| `47-guofeng-jiangnan-sizhu` (江南丝竹) | Chinese Zhi (`1-2-4-5-6`) | G major / 86 | **95.9 (S)** | **59.5%** (**+17.8%**) |
| `48-japanese-koto-hirajoshi` (京都日本筝) | Japanese Hirajōshi (`1-2-b3-5-b6`) | D minor / 74 | **93.1 (A)** | **70.7%** (**+29.1%**) |
| `49-japanese-matsuri-shamisen` (祭典三味线) | Miyako-bushi In (`1-b2-4-5-b6`) | A minor / 132 | **95.7 (S)** | **61.7%** (**+20.1%**) |
| `50-okinawa-ryukyu-sanshin` (冲绳琉球三线) | Okinawan Ryukyu (`1-3-4-5-7`) | C major / 98 | **93.7 (A)** | **65.9%** (**+24.2%**) |
| `51-nordic-viking-ritual` (北欧维京仪式古民谣) | Nordic Dorian + 1–5 Drone | D minor / 88 | **92.9 (A)** | **82.3%** (**+24.0%** vs 58.3% 7-note random) |
| `52-nordic-fjord-ballad` (北欧峡湾吟游) | Nordic Dorian + 1–5 Drone | A minor / 76 | **93.5 (A)** | **59.3%** (+1.0%) |
| `53-celtic-highland-reel` (凯尔特高地风笛) | Celtic Dorian | D minor / 120 | **98.6 (S)** | **69.2%** (**+10.8%**) |
| `54-silk-road-hijaz-caravan` (丝路希贾兹乌德琴) | Maqam Hijaz (`1-b2-3-4-5-b6-b7`) | D minor / 102 | **96.2 (S)** | **52.2%** (see [`07_WORLD_FOLK_AND_NONSTANDARD_SCALES.md`](docs/knowledge/07_WORLD_FOLK_AND_NONSTANDARD_SCALES.md) for `G minor` relative-anchor tip) |

> **Reproduce CI QA Gates locally**: `./tape-deck qa check-static --root .` and `./tape-deck qa check-reverse --root . --require-onnx`. Full 81-recipe (`67` presets + `14` variants) & 18-axis report: [`docs/QA_REPORT.md`](docs/QA_REPORT.md).

---

## Documentation & Quality Gates

| Document | Description |
| --- | --- |
| [docs/USER_MANUAL.md](docs/USER_MANUAL.md) | Official V9.1 Illustrated User Manual (简体中文图文手册; live interactive audition edition at [slassgear.com/tools/tape-deck/manual/](https://slassgear.com/tools/tape-deck/manual/) & [EN](https://slassgear.com/en/tools/tape-deck/manual/)) |
| [docs/MUSICIAN_HANDBOOK.md](docs/MUSICIAN_HANDBOOK.md) | Prompting & arrangement handbook for Musician Mode |
| [docs/knowledge/README.md](docs/knowledge/README.md) | Curated engine guide, music theory, world/ethnic non-standard scales & audio models |
| [docs/QA_SPEC.md](docs/QA_SPEC.md) | Machine-enforced 10-rule hard QA admission specification (CI enforced) |
| [docs/QA_METHODOLOGY.md](docs/QA_METHODOLOGY.md) | Multi-axis ablation & objective acoustic scoring methodology |
| [docs/QA_REPORT.md](docs/QA_REPORT.md) | Measured **97.57/100** project scorecard across all **81 verified recipes** (`67` presets + `14` variants) & **18 control axes** |
| [docs/qa_benchmark_summary.json](docs/qa_benchmark_summary.json) | Machine-readable JSON benchmark snapshot synced with `QA_REPORT.md` |

---

<a id="development"></a>

## Development & Contributing

```bash
make bootstrap    # Install Node dependencies in desktop/
make build-ui     # Type-check (tsc --noEmit) and build Vite bundle
make dev          # Build UI and launch Electron desktop app
make dev-hot      # Vite HMR + Electron live reload
make dev-demo     # Offline fixture/demo mode (no GPU required)
make test         # Run Python backend unit tests
make e2e          # Build UI and run headless Electron Playwright E2E suite
make pack         # Package platform installers + SHA256SUMS
```

Before opening a Pull Request, please ensure all mandatory verification gates pass:

```bash
PYTHONUTF8=1 PYTHONPATH=src python3 -W error::ResourceWarning -m unittest discover -s tests -v
./tape-deck qa check-static --root .
npm --prefix desktop run build && npm --prefix desktop test
```

Contributions, bug reports, preset improvements, and platform packaging fixes are welcome via [Issues](https://github.com/SlassGear/tape-deck/issues) and Pull Requests.

---

<a id="license"></a>

## License & Acknowledgments

Tape Deck is licensed under the **[Functional Source License, Version 1.1, MIT Future License (`FSL-1.1-MIT`)](LICENSE)**:

- **Free for personal & commercial use**: individuals, indie teams and studios may use it free of charge, and may pass on free copies that keep the copyright notice and the license.
- **No commercial competing use, paid reselling, or hosted substitutes**: for 2 years from each version's release, you may not sell it, repackage or rebrand it as a competing commercial product, or offer it as a paid hosted service.
- **Converts to MIT after 2 years**: each version becomes available under the MIT License on the second anniversary of its release.
- **Your outputs**: SlassGear claims no rights or royalties over what you create.
- **SlassGear visual identity**: the names, logos, animations and machine artwork are not covered by this license, nor by MIT later. They are under [LICENSE-VI.md](LICENSE-VI.md).
- **Third-party components and models** stay under their own licenses, listed in [THIRD_PARTY.md](THIRD_PARTY.md).

Underlying inference engine [ACE-Music-V1-Flash](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash) code is licensed under Apache 2.0 and model weights under the ACE Music v1 Flash Community License.

---

<a id="简体中文"></a>

## 简体中文

**SG-03 Tape Deck（本地作曲工坊，原 ACE Music Studio）** 是 [SlassGear](https://slassgear.com) 创作者工具系列中的本地 AI 作曲桌面客户端与命令行工具，底层引擎 **Powered by [ACE-Music-V1-Flash](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash)**。支持 Windows 与 Linux 自动打包、本地 GPU 一键部署、离线包原地挂载，以及与 `slassgear.com` 同步的在线提示词模板与音频案例库。

> **从 ACE Music Studio 升级**：新版本不再读取旧名下的任何内容。
> - **数据只搬一次**：首次启动（桌面端或命令行）会把 `~/.ace-music-studio` 改名为 `~/.tape-deck`，并更新其中保存的路径（设置、作品库、模型目录、GPU 运行时），无需重新下载。桌面端同时把偏好设置从应用数据目录（Windows 为 `%APPDATA%`，Linux 为 `~/.config`）下的 `ACE Music Studio` 搬到 `Tape Deck`。请先关闭 ACE Music Studio；搬迁失败时不会改动任何文件，Tape Deck 会说明原因并退出，下次启动再重试。
> - **新旧目录同时存在时**：使用新目录，旧目录原样保留，每次启动都会提示。把仍需要的内容移到新目录后删除旧目录即可。
> - **旧版本需要单独卸载**：Tape Deck 作为新应用安装，不会覆盖升级 ACE Music Studio。Windows 在「设置 → 应用」里卸载 *ACE Music Studio*（卸载不会删除数据）；Linux 删除旧的 `ACE-Music-Studio-*.AppImage` 或解压目录及其菜单项。
> - **Windows 上的 GPU 运行时**：搬迁后 Tape Deck 会检查引擎的 Python 运行时能否启动。不能启动时，「引擎与设置」（以及 `tape-deck doctor`）会显示运行时缺失；点「一键自动部署」（或运行 `tape-deck deploy`）重建即可，已下载的模型会保留。仍然失败就删除 `%USERPROFILE%\.tape-deck\.runtime` 再部署一次。
> - **离线包**：给 ACE Music Studio 0.1.0 做的离线包（`ace-offline/`）不能再导入。从 `0.4.0-preview.1` 起改用格纳库（`kakunouko`）原生离线包格式：在「设置 → 环境与模型」点「导入离线包」，直接选中下载的整个文件夹（或其中的 `tape-deck-offline` 目录）即可，不再需要选清单 JSON（同时继续兼容旧版 `0.2.0` / `0.3.2` 离线包）。
> - **换一块盘**：「设置 → 环境」可以把歌曲、设置、运行时和音乐模型整体搬到另一块盘（命令行 `tape-deck data --move 文件夹`；目标盘不能是 exFAT 或 FAT32），也可以修改各 SG 工具共用的分轨模型和组件位置（`tape-deck components folder`）。
> - **环境变量**：不再读取 `ACE_MUSIC_STUDIO_HOME` 和 `ACE_STUDIO_ROOT`，请改设 `TAPE_DECK_HOME`（这样指定的目录原地使用，不会搬迁）。`ACE_MUSIC_LIBRARY_ORIGIN` 改为 `TAPE_DECK_LIBRARY_ORIGIN`，`ACE_MUSIC_STUDIO_PYTHON` 改为 `TAPE_DECK_PYTHON`。
> - **命令与 Skill**：`acemusic-cli` 和 `ace-music-studio` 已删除，请用 `tape-deck`；如果复制过 `skills/ace-music-studio/`，换成 `skills/tape-deck/`。

### 核心特性

- **三种创作方式**：默认进入 **「快速创作」**：从空白开始，写一句话或选一个风格，生成两首对比；全部 **67 个顶层原型风格**（含 **9 大原型家族、14 个内联子变体 = 81 套实测可用配方** 与 **12 条向后兼容别名**）和自己的预设都能在页内搜索和试听，「先写乐谱」（V8.8 恢复上游默认关闭以防单声部复读、按需一键开启，导入乐谱或人声曲式迁移自动启用）、×1/×2/×4、「多种子抽卡 / 稳健 + 灵感」就在生成按钮旁边；风格、案例、`.txt`/`.lrc` 歌词和参考音频都能直接拖进编辑区。**「歌曲逆向」** 从一首参考歌曲开始，听出速度、调、段落和配器，再选择沿用和改变哪些。**「音乐家」** 由素材库、时间轴和检查器组成：模块可拖放、点击或用键盘放到整曲或某一段；检查器只显示选中对象的设置并写明影响范围；高级设置集中在一处，标出改过哪些。内置 **67 套顶层原型预设 + 14 个内联子变体 = 81 套实测质检配方**（`75` 音乐含 `#70` 暗夜忍者芯片（赤影战士风格逆向）K1/K2/K3 三变体、锁词 8-bit 芯片、反电影化游戏 OST 与世界民乐 + `6` 影视 SFX）、10 套乐团、**19 种标准与非标民族/游戏调式**、**163 乐器/音效模块**、**9 套曲式**（含 `game-earworm-loop` 游戏洗脑循环）与 **4 套内置 6 段转谱草稿词模板**。
- **V8.8 反复读品质默认与三档生成质量（`midpoint / 16` + 上游 `abc = False` + `loop_penalty = 1.18`）**：音乐与 SFX 统一采用官方生产默认 **`midpoint / 16`（32 NFE）**，桌面端与 CLI（`--quality {fast,default,high}`）提供 **生成质量** 三档选择器——**快速（`ab3 / 15`，16 NFE，草稿提速 ~2×）**、**默认（`midpoint / 16`，32 NFE）**、**高（`euler50 / 50`，50 NFE，高频细节更细腻，约 1.6× 耗时）**，下方保留手动 `sampler / steps` 覆盖（偏离三档显示 `Custom` 徽标）。基于 GPU 同种子消融诊断，V8.8 恢复上游 **`abc = False`** 默认（需要编辑/移调 `.abc` 乐谱时按需勾选或 CLI `--abc`，导入乐谱与 `vocal-score-transfer` 自动启用），将游戏循环模式 **`loop_penalty`** 底线从 `1.05` 提升至 **`1.18`**（常规音乐 `1.25`，显式指定如 `1.20` 始终保留不被覆写），修复 `safe-vs-creative` Take A 不再强锁非锁词预设并调整温度至 **`0.95 / 1.10`**，并对 8-bit 芯片自动跳过 `hissyfilter`（常规音乐已装时自动开启 `0.25`），**影视 SFX 严格隔离**（`midpoint / 16`、`abc = False`、`loop_penalty = 1.2`、`hissyfilter = 0`、`lock_plan_caption = True`）。同步保留离线案例提示词零膨胀守卫（`baseStageCues`）与三级时长-曲式适配。
- **V8.6 三域可插拔 QA 架构、ABC 反单调温和提示 & 真 5 声道 NES 2A03 硬件波形合成器**：单曲 QA 拆分为共享内核（`src/tape_deck/qa.py`）+ 三大领域分析器（`StandardMusicAnalyzer`、`ChiptuneHardwareAnalyzer` 严格纯芯片 4-D DSP 物理门禁 + 第 5 传感器 LFSR 军鼓/踩镲 `sfm_burst` 检测 + ONNX 负向现代乐器守卫、`FilmSfxAnalyzer`），落地双层严重度模型（仅真正硬缺陷触发 `fatal_issues` 封顶 `<= 79.9 C`，而 ABC 反单调与缺失 LFSR 打击乐仅输出琥珀色 `warnings`，绝不硬阻断）；同时新增零显存确定性 **真 5 声道 NES 2A03 硬件波形合成器**（`src/tape_deck/nes_synth.py`，55s 曲目 `< 1s` CPU 直出 `Pulse 1/2` + 4-bit 量化 `Triangle` 贝斯 + `15-bit LFSR` 噪声鼓 + `1-bit DMC/DPCM` 芯片底鼓/军鼓/过门，支持 `full_5ch_dpcm` / `lfsr_only` / `none` 三档鼓模式，提供 CLI `tape-deck nes-render` 与桌面端一键重渲 `track.renderNesHardware`）。
- **V7.2 双路线纯器乐、原生 4 主题同步多轨时间轴 & 实时 100 分 QA 评分卡**：支持 **方法① 自然阶段编排走向 + 游戏循环模式（`loop_penalty=1.18`）** 与 **方法② Score-Only 极速 6 段写谱转纯器乐**（RTX 4070 SUPER 实测 `11.45s` 纯写谱 + `4.12 ms` `Vocal → Ins` 转谱 → `99.0 S` 纯器乐，可选 `keep_vocal_reference` 同时间戳 A/B 试听）；每首作品自动后置计算 4 维 100 分量化 QA（`S/A/B/C` + 可操作 `issues[]` + `track.evaluateQa` RPC），并在 `TrackTimelineView` 中同步展示波形进度条、轨 A（实际 ABC 段落/小节/和弦）与轨 B（计划阶段编排）。
- **作品保存完整配方**：「继续编辑」还原描述、模块、段落、歌词和设置，并列出和当前编辑相比改了什么；替换类操作可用 `Ctrl+Z` 撤销。
- **乐谱可续作与一键转纯音乐**：作品的乐谱能以五线谱、钢琴卷帘或 ABC 查看、试听和修改，并支持借鉴 YuE2 的 **「转纯音乐（保留主旋律）」**（将 `V: Vocal` 主旋律无损移至 `V: Ins` 并保留和弦、清空唱词重渲纯器乐）。时间轴阶段拖拽乐器与提示会自然合成为中英编排走向句，保留模型自由作曲乐感而不强行锁死机械 6 段。
- **作品页与队列**：搜索、筛选、排序作品，批量收藏、导出、删除；生成中可以继续提交，排队的任务可单独取消。
- **音频驱动创作与 V7.0 原生编辑闭环**：拖入 `.mp3`/`.wav`/`.flac` 参考音频即可纯本地离线反推 BPM、24 调式、声学画像与双语提示词（内置 CPU ONNX 乐器识别 + 可选本机 CLI / 多模态 Audio LLM 自由拖拽排序回退）；基于 `acemusic v0.4.1` 支持原生 **从切点续写 / 区间替换·插入·裁剪（可选改词改描述）/ 变奏重渲（Rerender）**、**上传外部音频编码后再编辑**、**Hissyfilter 降噪** 与 **OGG Vorbis** 导出；内置一键 **HTDemucs 4 轨 / 6 轨分轨混音台** 与零额外模型的纯 **`ffmpeg` 波形/频谱/黑屏 MP4 视频导出**；兼容 **SheetSage2 音频扒谱翻唱（ABC）**。
- **影视音效（Film SFX）极速工作流**：内置 6 套纯影视级 SFX 预设（1.0–10.0s、默认 ×4 连抽、自动裁静音 + 防爆音淡入淡出 + `-1 dBFS` 峰值归一化、WAV 直出）。
- **统一 8 大分类 × 8 维情感色彩案例库与在线按需缓存（Scheme A）**：本地内置全部积木模块与 **67 套顶层原型预设 + 14 个内联子变体（81 套唯一配方，12 条兼容别名）**（支持卡片 `提示词预览`、整曲 `复制积木词` 与单积木 `复制提示词`），全部 **52 首实测音频案例 + 81 套配方试听音频（93 条清单键、在线库 103 个唯一 SHA-256 MP3 对象）** 通过 `https://slassgear.com/music/library/index.json` 在线按需拉取并带 SHA-256 校验永久缓存至本机（桌面安装包 **0 MB 音频**），所有试听与生成音频均支持一键下载另存为。
- **双语与可选 SlassGear 主题**：支持简体中文 / 英语即时切换，内置深色工作室 / 浅色明亮 / 跟随系统，以及可选的 **SlassGear 战术暗色主题（SG-03 示波器绿）**；界面可缩放 90%–150%。

### 快速安装与使用

1. 前往 [Releases](https://github.com/SlassGear/tape-deck/releases) 下载对应平台安装包：
   - **Windows x64**：`Tape-Deck-<version>-win-x64.exe`（安装版）或 `.zip`（便携版）
   - **Windows 全功能离线包（~8.90 GiB · 含安装包 + 原生 `acemusic.exe` + 8.6 GiB 主模型权重 + ONNX 听音 + HTDemucs 4/6 轨分轨，格纳库原生格式）**：[夸克网盘（永久无码）](https://pan.quark.cn/s/14bf569c1e33) · [百度网盘（提取码 `9m76`）](https://pan.baidu.com/s/1GtGLBu4hozbgb34RubN7KQ)
   - **Linux x64**：`Tape-Deck-<version>-linux-x86_64.AppImage` 或 `.tar.gz`
2. 启动后可直接进入「**模板与案例库**」免显卡离线试听全部 52 首实测音频案例与 81 套预设/变体配方并一键套用。
3. 需要本地 NVIDIA 显卡（6–8 GB 及以上显存）生成新音乐时，进入「**引擎与设置**」点击「**一键自动部署环境与模型**」（内置 ModelScope 与清华 PyPI 镜像源）或「**导入离线包**」，启动服务即可创作。

### 常用命令行与开发指令

```bash
# 命令行入口 ./tape-deck（安装版为 tape-deck）
./tape-deck doctor
./tape-deck deploy --source modelscope
./tape-deck gen --preset 8bit-bgm -d 30 -o outputs/tracks/game.mp3
./tape-deck musician gen --preset 70-kage-cyber-ninja-8bit --variant boss-phrygian
./tape-deck nes-render outputs/tracks/kage.abc --drums full_5ch_dpcm -o outputs/tracks/kage_nes_5ch.wav
./tape-deck sfx --preset 37-sfx-cinema-boom-braam --takes 4 -f wav
./tape-deck reverse reference.mp3 --json
./tape-deck qa check-static

# 本地开发与测试
make bootstrap   # 安装前端依赖
make dev-demo    # 离线演示模式启动 Electron（无需 GPU）
make test        # Python 后端单元测试
make e2e         # 前端构建 + 无头 Electron Playwright E2E
```

### 许可

**简体中文说明**：本软件采用 **[`FSL-1.1-MIT`](LICENSE)**（功能源许可，2 年后自动转 MIT），以英文许可正文为准。个人、独立团队和公司都可以免费使用，包括商用；保留版权和许可声明即可免费转发。每个版本发布后 2 年内，禁止收费倒卖、套壳竞品和收费托管；满 2 年后该版本自动转为 MIT。SlassGear 对你的产出不主张任何权利；SlassGear 的名称、标志、动画和机体图片（VI）不在本许可范围内，按 [LICENSE-VI.md](LICENSE-VI.md) 使用；第三方组件和 AI 模型各按 [THIRD_PARTY.md](THIRD_PARTY.md) 所列的原许可。

底层模型来自 [ACE Music](https://acemusic.ai)，代码和权重各有许可，商用前请看 [THIRD_PARTY.md](THIRD_PARTY.md)。

---

## More from SlassGear

Part of the **[SlassGear](https://slassgear.com)** indie-dev & creator toolkit:

- **SG-00 [Magi Dock](https://github.com/SlassGear/magi-dock)** — Local-first multi-agent command & session dock（代理指挥台）
- **SG-01 [Rift Frame](https://github.com/SlassGear/rift-frame)** — Pixel-art character & sprite-sheet workshop（像素角色工坊）
- **SG-02 [Null Matte](https://github.com/SlassGear/null-matte)** — Browser-based sprite chroma-key & matting studio（序列帧抠图工坊）
- **SG-03 [Tape Deck](https://github.com/SlassGear/tape-deck)** — Local-first AI music & SFX studio *(this repository)*（本地作曲工坊）
