---
name: tape-deck
description: Compose, customize, and QA-verify local AI music with SG-03 Tape Deck (Powered by ACE-Music-V1-Flash, acemusic v0.4.1) using 63 structured Musician Mode & Film SFX presets (57 music + 6 SFX), 9 song-form blueprints, 4 built-in 6-section draft lyrics templates, and 37 offline verified audio showcases. Use when asked to generate BGM, game loops, locked 8-bit chiptune, songs, lo-fi, orchestral, pop/rock, jazz/folk, guofeng battle, world/Nordic folk, ambient, or Film SFX tracks, run fast Score-Only Vocal->Ins transfer, edit instrumentation/BPM/key/mode/emotion/atmosphere/mixing, reverse-engineer reference audio style, perform section replace/insert/cut or rerender variations, separate HTDemucs stems, export lightweight MP4 videos, or run real-time 100-point music quality checks.
---

# SG-03 Tape Deck — Musician Mode & Audio Skill

> Powered by **ACE-Music-V1-Flash** · SlassGear Series (`SG-03`)

Use `./tape-deck` (or the installed `tape-deck`) to select from **63 studio presets** (57 music + 6 Film SFX), customize musical parameters (5 instrument roles across 142 instruments/SFX, BPM, key/mode across 17 standard & ethnic scales, meter, duration, emotion, atmosphere, post-production mixing, 9 structure blueprints including `game-earworm-loop`, 4 built-in 6-section `DRAFT_LYRICS_TEMPLATES`, sections/lyrics), compile bilingual (`en` / `zh-CN`) prompts, generate 48 kHz stereo audio locally (via Organic Stage-Arc, Game Loop mode, or fast Score-Only `Vocal → Ins` transfer), edit sections/stems/MP4s, and verify quality via the real-time 100-point 4-dimension QA evaluator (`track.evaluateQa`).

## Quick Reference

- All preset IDs, categories, BPM, keys, and use cases: [references/presets.md](references/presets.md)
- Full CLI flags, `--recipe-json` schema, and QA rubric: [references/musician-schema.md](references/musician-schema.md)
- Complete music prompting handbook: `docs/MUSICIAN_HANDBOOK.md`

## Workflow

### Step 1 — Verify Local Engine Readiness

Run:
```bash
./tape-deck doctor --json
./tape-deck service status
```
Done when `service status` reports `"running": true` and `info.readiness == "ready"`. If stopped, start it with `./tape-deck service start`.

### Step 2 — Pick a Base Preset (from 63 Presets)

List presets or filter by category (`game-retro`, `lofi-chill`, `orchestral-cinema`, `pop-rock-vocal`, `jazz-folk-acoustic`, `world-electronic-ambient`, `sfx-cinema-film`):
```bash
./tape-deck musician presets --category game-retro --json
./tape-deck musician show 01-8bit-virtuoso --json
./tape-deck musician show 56-guofeng-battle-anthem --json
./tape-deck musician show 61-8bit-nes-pure-chip --json
```
Done when you have chosen the closest preset ID from [references/presets.md](references/presets.md) (including V7.2 presets `55`–`60` for high-energy Guofeng battle & seamless Game Earworm Loops, and V7.3 locked-caption hardware 8-bit chiptune loops `61`–`63` with `lock_plan_caption=True`, while `01`–`04` remain unlocked).

### Step 3 — Customize & Preview Bilingual Compilation

Override any musical dimension with CLI flags (`--ensemble`, `--mode`, `--motif`, `--bpm`, `--key`, `--lead`, `--mixing`, etc.) or `--recipe-json`, and inspect the compiled English and Simplified Chinese prompts (plus real-time conflict warnings) before rendering audio:
```bash
./tape-deck musician compile \
  --preset 08-lofi-tokyo-rain \
  --lang en \
  --ensemble lofi-tape-rig \
  --bpm 72 \
  --key "D minor" \
  --mode dorian \
  --motif "sparse intimate 3-note breathing motif" \
  --duration 30 \
  --lead "warm felt upright piano" \
  --mixing "gentle tape wow-and-flutter,vintage spring reverb" \
  --lock-plan \
  --json
```
Done when `compiled.prompt_en`, `compiled.prompt_zh`, `compiled.warnings` (zero `error` conflicts), and `compiled.engine_options` match the user's musical intent.

**Control rules (source-verified for ACE-Music-V1-Flash & V7.4 Quality Tiers / Defaults):**
- **V7.4 3-Tier Generation Quality (`midpoint/16` Default) & Music-vs-SFX Isolation**:
  - **Music (`gen` / `musician gen`)**: defaults to the balanced official production solver **`--sampler midpoint --steps 16` (32 NFE)**, with a 3-tier **`--quality {fast,default,high}`** selector (`fast`: `ab3 / 15` 16 NFE ~2× faster drafting, `default`: `midpoint / 16` 32 NFE, `high`: `euler50 / 50` 50 NFE fine high-frequency detail ~1.6× slower; explicit `--sampler`/`--steps` always take precedence, and Studio displays a `Custom` badge when deviating). Retained V7.3 music defaults: `--abc` enabled by default across all 57 music presets + blank + Worker + CLI (pass `--no-abc` to disable), `--penalty 1.25` (`--loop-mode` lowers default to `1.05` while preserving explicit `--penalty` overrides), and smart `--hissyfilter 0.25` (auto-enabled at 25% when local `hissyfilter_ready` is true; auto-disabled when uninstalled or explicitly set to `0`).
  - **Film & Cinema SFX (`sfx` / SFX presets)**: strictly isolated to `midpoint / 16` (unaffected by `--quality`), `abc = False`, `loop_penalty = 1.2`, `hissyfilter = 0` (preserves broadband noise/explosions), and `lock_plan_caption = True`.
- **V7.4 3-Tier Duration-Structure Adaptation (`severity: ok | advisory | warning`) & Showcase Purity**:
  - **Strict (`structure_enforced=True, severity="warning"`)**: Vocal songs, locked ABC scores, and **Method ② (`vocal-score-transfer` with `draftLyrics`)** enforce section-to-duration fit (Studio auto-syncs `<75s`/`>140s` durations to `100–105s` with Undo when clicking built-in 6-section templates, leaving `Auto` untouched).
  - **Soft Advisory (`structure_enforced=False, severity="advisory"`)**: Method ① plain instrumental surfaces non-blocking density advisories + 1-click duration/blueprint sync; Game Loop Mode (`--loop-mode`) uses a generous `30–95s` window.
  - **Showcase Prompt Purity**: Applying unmodified offline showcases (`01`–`64`) preserves prompts verbatim (`baseStageCues`, duplicate-progression guard, CJK-in-EN guard — zero bloat).
- Always pass `--bpm`, `--key`, `--meter`, and `-d/--duration` as explicit flags so they hard-inject into the engine's YAML Plan.
- Default `--duration` to `30` (1 single 30.72s DiT window, zero splice seam) or `60–135` for full structured BGM / vocal songs.
- Pass `--lock-plan` (`plan_caption_prompt=true`) whenever exact mixing, reverb, dynamic arc, or niche instrument phrasing must remain verbatim in the DiT conditioning.
- Pass `--lang en` for strongest English timbre/production adherence, or `--lang zh-CN` when the user explicitly requests Chinese prompt input or Chinese vocal songs (`21-guofeng-vocal-zh`).
- **Verified 3-layer structural contract (`acemusic/lm/contract.py`)**:
  - Instrumental bracket-only tags (`[Intro - Solo Guzheng]`) collapse to `[Instrumental]` in the LM and pass only to the DiT (`dit_language == "zxx"`) as **timbre/texture hints** — they do **not** control LM macro section count.
  - **Never** put `...` or filler characters under instrumental tags (breaks `dit_language() == "zxx"` and risks hallucinated vocals).
  - **True musical control levers (V7.2 Dual Instrumental Form Architecture)**:
    - **Method ① (`organic-arc`, default) + Game Loop Mode (`--loop-mode`, `loop_penalty=1.05`)**: Customize per-stage instruments/cues in Musician Mode so they compile into organic progression prose (`arrangement_arc`) the LM reads naturally without rigid cuts; add `--loop-mode` (or blueprint `game-earworm-loop`) for seamless game BGM loops.
    - **Method ② (`--form-transfer`, Fast Score-Only 6-Section Guaranteed)**: Calls `acemusic v0.4.1` native Score-Only (`music=False, abc=True`, ~`11.45s` on RTX 4070 SUPER) using one of 4 built-in 6-section `DRAFT_LYRICS_TEMPLATES` (or custom `--draft-lyrics-file <path>`) → deterministic `transfer_vocal_to_ins()` (`4.12 ms`) → single pure-instrumental render. Pass `--keep-vocal-ref` to also render and keep Step 1 vocal audio for same-timestamp A/B comparison.
    - **Standalone score transfer & local editing**: Use `./tape-deck score to-instrumental song.abc -o ins.abc` on any existing vocal ABC score, use v0.4.1 native Section Replace / Insert / Cut to refine timestamps, and reserve experimental ABC draft skeleton (`--skeleton`) only for strict bar/chord locking (see `docs/knowledge/08_INSTRUMENTAL_STRUCTURE_AND_UPSTREAM_V041_AUDIT.md`).

### Step 4 — Generate Audio, Film SFX, Style Reverse, or Retake

```bash
# Music generation — Method 1 (Organic Stage-Arc; V7.4 defaults: midpoint/16, --abc on, --penalty 1.25, smart hissyfilter 0.25)
./tape-deck musician gen \
  --preset 46-guofeng-wuxia-jianghu \
  --lock-plan \
  -o outputs/tracks/wuxia.mp3 \
  --json

# High-detail music generation (--quality high -> euler50/50, 50 NFE) on Locked-Caption 8-Bit Hardware Chiptune Loop (61-63)
./tape-deck musician gen \
  --preset 61-8bit-nes-pure-chip \
  --quality high \
  -o outputs/tracks/nes_pure_chip.mp3 \
  --json

# Fast draft music generation (--quality fast -> ab3/15, 16 NFE, ~2x faster; add --no-abc for fastest draft)
./tape-deck gen "Warm lo-fi Rhodes study beats" --quality fast --no-abc -d 30 -o outputs/tracks/draft.mp3

# Method 1 + Game Loop Mode (loop_penalty=1.05, seamless no-fade loop)
./tape-deck musician gen \
  --preset 59-guofeng-boss-demon-loop \
  --loop-mode \
  -o outputs/tracks/boss_loop.mp3 \
  --json

# Method 2 — Fast Score-Only 6-Section Vocal->Ins Transfer (optional --draft-lyrics-file & --keep-vocal-ref)
./tape-deck musician gen \
  --preset 56-guofeng-battle-anthem \
  --form-transfer \
  --draft-lyrics-file my_6stage_lyrics.txt \
  --keep-vocal-ref \
  -o outputs/tracks/battle_anthem_ins.mp3 \
  --json

# Turn an existing vocal ABC score into a pure instrumental score (Vocal -> Ins, keeps chords)
./tape-deck score to-instrumental outputs/tracks/vocal_song.abc -o outputs/tracks/ins_song.abc --json

# Film & Cinema SFX (1.0s-10.0s with automatic silence trim & -1 dBFS normalize)
./tape-deck sfx --preset 37-sfx-cinema-boom-braam --takes 4 -f wav --json

# Reference audio style reverse-engineering (CPU-only unless --generate)
# V6.3 drag-to-reorder prioritized fallback pipeline:
#   Default Priority #1: local-tagger (pure-CPU PANNs ONNX / built-in acoustic DSP + MIR, 0 VRAM, <0.5s)
#   Optional user-enabled engines: local-cli (agy native audio > claude > codex), openai-compatible API
./tape-deck reverse --detect --json
./tape-deck reverse reference.mp3 --json
./tape-deck reverse reference.mp3 --provider cli --cli agy --json
./tape-deck reverse reference.mp3 --priority local-cli,openai-compatible,local-tagger --json
# V6.2 3-mode variations: --variation faithful (default) | fresh-twist | mashup
./tape-deck reverse reference.mp3 --variation fresh-twist --bridge-solo "expressive soaring alto saxophone solo" --blueprint game-bgm-loop --json
./tape-deck reverse reference.mp3 --variation mashup --mashup-ensemble nes-2a03-chip --generate --json

# An output file that exists is refused: name another one. Only add --force when the user wants that very file replaced.
# Native engine retake / section edit (replace, insert, cut) / rerender / external audio encode (acemusic v0.4.1+)
./tape-deck retake <session_id> --at 18.0 --seed 2026 -o outputs/tracks/retake.mp3 --json
./tape-deck replace <session_id> --from 20 --until 30 --hissyfilter 0.4 -o outputs/tracks/replaced.mp3 --json
./tape-deck replace <session_id> --from 24 --length 8 -o outputs/tracks/inserted.mp3 --json
./tape-deck replace <session_id> --from 20 --until 30 --cut -o outputs/tracks/cut.mp3 --json
./tape-deck rerender <session_id> --strength 0.45 --hissyfilter 0.5 -f ogg -o outputs/tracks/variation.ogg --json
./tape-deck encode my_song.mp3 --title "Demo" --json

# HTDemucs 4-stem / 6-stem separation & lightweight ffmpeg MP4 video export
./tape-deck stems <session_id> --model htdemucs-6s --install -o outputs/stems/demo/ --json
./tape-deck export-mp4 outputs/tracks/wuxia_locked.mp3 --style waveform --resolution 1080p -o outputs/videos/wuxia.mp4 --json

# Engine program, stem models and tagger: status / install / repair / import <bundle> / folder models <path> --move
./tape-deck components --json status
# Songs, settings, runtime and music model on another disk
./tape-deck data --move /mnt/big/tape-deck
```
Done when the JSON output returns `output_path` (existing file > 10 KB) and `plan` shows the requested `bpm`, `keyscale`, and `timesignature`.

### Step 5 — Run Acoustic, Per-Track & Static QA Gates

Run zero-GPU static QA (Rules 1–5 + Rule 9 across 63 presets / 57 music presets / 37 verified audio showcases / 4 `DRAFT_LYRICS_TEMPLATES`), CPU ONNX reverse gate (Rule 8), or objective 100-point 4-dimension acoustic QA (Rules 6 & 10):
```bash
./tape-deck qa check-static --json
./tape-deck qa check-sections --json
./tape-deck qa check-reverse --require-onnx --json
./tape-deck musician qa --presets 01-8bit-virtuoso,08-lofi-tokyo-rain,56-guofeng-battle-anthem,61-8bit-nes-pure-chip --no-ablations --skip-existing --json
```
- In the Desktop app, `evaluate_track_record_qa()` runs automatically on CPU (`< 1s`) after `generate`, `retake`, `replace`, `rerender`, and `saveMix`, and can be invoked on demand via the **`track.evaluateQa`** RPC (`{ id }`) to populate the 4-dimension scorecard (`Plan Adherence / Audio Fidelity / Semantic Alignment / Acoustic Profile`, grades `S >= 95`, `A >= 90`, `B >= 85`, `C < 85`, plus actionable `issues[]`).
Done when `qa check-static` scores `100/100` and every target track scores `total_score >= 90.0` (`passed: true`).
