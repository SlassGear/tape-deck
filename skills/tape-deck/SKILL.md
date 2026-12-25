---
name: tape-deck
description: Compose, customize, and QA-verify local AI music with SG-03 Tape Deck (Powered by ACE-Music-V1-Flash, acemusic v0.4.1) using 54 structured Musician Mode & Film SFX presets. Use when asked to generate BGM, songs, game audio, lo-fi, orchestral, pop/rock, jazz/folk, guofeng, world/Nordic folk, ambient, or Film SFX tracks, edit instrumentation/BPM/key/mode/emotion/atmosphere/mixing, reverse-engineer reference audio style, perform section replace/insert/cut or rerender variations, separate HTDemucs stems, export lightweight MP4 videos, or run music quality checks.
---

# SG-03 Tape Deck — Musician Mode & Audio Skill

> Powered by **ACE-Music-V1-Flash** · SlassGear Series (`SG-03`)

Use `./tape-deck` (or the installed `tape-deck`) to select from 54 studio presets (48 music + 6 Film SFX), customize musical parameters (5 instrument roles, BPM, key/mode across 17 standard & ethnic scales, meter, duration, emotion, atmosphere, post-production mixing, sections/lyrics), compile bilingual (`en` / `zh-CN`) prompts, generate 48 kHz stereo audio locally, edit sections/stems/MP4s, and verify quality via the 100-point QA evaluator.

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

### Step 2 — Pick a Base Preset (from 54 Presets)

List presets or filter by category (`game-retro`, `lofi-chill`, `orchestral-cinema`, `pop-rock-vocal`, `jazz-folk-acoustic`, `world-electronic-ambient`, `sfx-cinema-film`):
```bash
./tape-deck musician presets --category game-retro --json
./tape-deck musician show 01-8bit-virtuoso --json
```
Done when you have chosen the closest preset ID from [references/presets.md](references/presets.md).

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

**Control rules (source-verified for ACE-Music-V1-Flash):**
- Always pass `--bpm`, `--key`, `--meter`, and `-d/--duration` as explicit flags so they hard-inject into the engine's YAML Plan.
- Default `--duration` to `30` (1 single 30.72s DiT window, zero splice seam) or `60–135` for full structured BGM / vocal songs.
- Pass `--lock-plan` (`plan_caption_prompt=true`) whenever exact mixing, reverb, dynamic arc, or niche instrument phrasing must remain verbatim in the DiT conditioning.
- Pass `--lang en` for strongest English timbre/production adherence, or `--lang zh-CN` when the user explicitly requests Chinese prompt input or Chinese vocal songs (`21-guofeng-vocal-zh`).
- **Verified 3-layer structural contract (`acemusic/lm/contract.py`)**:
  - Instrumental bracket-only tags (`[Intro - Solo Guzheng]`) collapse to `[Instrumental]` in the LM and pass only to the DiT (`dit_language == "zxx"`) as **timbre/texture hints** — they do **not** control LM macro section count.
  - **Never** put `...` or filler characters under instrumental tags (breaks `dit_language() == "zxx"` and risks hallucinated vocals).
  - **True musical control levers (V7.1 organic-first)**: (a) **Natural stage-arc progression in `caption`** (customize per-stage instruments/cues in Musician Mode so they compile into organic progression prose the LM reads naturally without rigid cuts), (b) **Model-composed score + YuE2-style `Vocal → Ins` transfer** (`./tape-deck score to-instrumental song.abc -o ins.abc`) to turn any model-composed vocal melody into pure instrumental while keeping chords, (c) **v0.4.1 native Section Replace / Insert / Cut** to refine specific timestamps, and (d) optional experimental ABC draft skeleton (`--skeleton`) only when strict bar/chord locking is required (see `docs/knowledge/08_INSTRUMENTAL_STRUCTURE_AND_UPSTREAM_V041_AUDIT.md`).

### Step 4 — Generate Audio, Film SFX, Style Reverse, or Retake

```bash
# Music generation (organic phrasing by default; add --skeleton only for experimental chord/meter draft locking)
./tape-deck musician gen \
  --preset 46-guofeng-wuxia-jianghu \
  --lock-plan \
  -o outputs/tracks/wuxia.mp3 \
  --json

# Turn a model-composed vocal ABC score into a pure instrumental score (Vocal -> Ins, keeps chords)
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
```
Done when the JSON output returns `output_path` (existing file > 10 KB) and `plan` shows the requested `bpm`, `keyscale`, and `timesignature`.

### Step 5 — Run Acoustic & Static QA Gates

Run zero-GPU static QA or objective 100-point acoustic QA:
```bash
./tape-deck qa check-static --json
./tape-deck qa check-sections --json
./tape-deck qa check-reverse --require-onnx --json
./tape-deck musician qa --presets 01-8bit-virtuoso,08-lofi-tokyo-rain --no-ablations --skip-existing --json
```
Done when `qa check-static` scores `100/100` and every target track scores `total_score >= 90.0` (`passed: true`).
