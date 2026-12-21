---
name: ace-music-studio
description: Compose, customize, and QA-verify local AI music with ACE Music Studio (ACE-Music-V1-Flash) using 36 structured Musician Mode presets. Use when asked to generate BGM, songs, game audio, lo-fi, orchestral, pop/rock, jazz/folk, guofeng, or ambient tracks, edit instrumentation/BPM/key/emotion/atmosphere/mixing, or run music quality checks.
---

# ACE Music Studio (Legacy Path → SG-03 Tape Deck) — Musician Mode Skill

> **Compatibility Notice**: ACE Music Studio has been upgraded to **SG-03 Tape Deck** (Powered by `ACE-Music-V1-Flash`). The canonical skill now lives at [`skills/tape-deck/SKILL.md`](../tape-deck/SKILL.md) using the primary `./tape-deck` CLI. This legacy path (`skills/ace-music-studio/`) and the `./acemusic-cli` / `ace-music-studio` commands remain fully supported compatibility aliases so existing agent workflows keep working without changes.

Use `tape-deck musician` (or compatible alias `acemusic-cli musician`) to select from 42 studio presets, customize musical parameters (5 instrument roles, BPM, key/mode, meter, duration, emotion, atmosphere, post-production mixing, sections/lyrics), compile bilingual (`en` / `zh-CN`) prompts, generate 48 kHz stereo audio locally, and verify quality via the 100-point QA evaluator.

## Quick Reference

- All 36 preset IDs, categories, BPM, keys, and use cases: [references/presets.md](references/presets.md)
- Full CLI flags, `--recipe-json` schema, and QA rubric: [references/musician-schema.md](references/musician-schema.md)
- Complete music prompting handbook: `docs/MUSICIAN_HANDBOOK.md`

## Workflow

### Step 1 — Verify Local Engine Readiness

Run:
```bash
./acemusic-cli doctor --json
./acemusic-cli service status
```
Done when `service status` reports `"running": true` and `info.readiness == "ready"`. If stopped, start it with `./acemusic-cli service start`.

### Step 2 — Pick a Base Preset (from 36 Presets)

List presets or filter by category (`game-retro`, `lofi-chill`, `orchestral-cinema`, `pop-rock-vocal`, `jazz-folk-acoustic`, `world-electronic-ambient`):
```bash
./acemusic-cli musician presets --category game-retro --json
./acemusic-cli musician show 01-8bit-virtuoso --json
```
Done when you have chosen the closest preset ID from [references/presets.md](references/presets.md).

### Step 3 — Customize & Preview Bilingual Compilation

Override any musical dimension with CLI flags (`--ensemble`, `--mode`, `--motif`, `--bpm`, `--key`, `--lead`, `--mixing`, etc.) or `--recipe-json`, and inspect the compiled English and Simplified Chinese prompts (plus real-time conflict warnings) before rendering audio:
```bash
./acemusic-cli musician compile \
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
- Default `--duration` to `30` (1 single 30.72s DiT window, zero splice seam) or `35–60` for structured vocal tracks.
- Pass `--lock-plan` (`plan_caption_prompt=true`) whenever exact mixing, reverb, or niche instrument phrasing must remain verbatim in the DiT conditioning.
- Pass `--lang en` for strongest English timbre/production adherence, or `--lang zh-CN` when the user explicitly requests Chinese prompt input or Chinese vocal songs (`21-guofeng-vocal-zh`).
- Keep instrumental tracks lyric-free (bracket cues like `[Intro - Solo Guzheng]` only) so the engine keeps `language: zxx` and avoids unintended vocals.

### Step 4 — Generate Audio & Inspect Metadata

```bash
./acemusic-cli musician gen \
  --preset 08-lofi-tokyo-rain \
  --bpm 72 --key "D minor" --duration 30 --seed 7202 \
  --lock-plan \
  -o outputs/tracks/tokyo_rain_custom.mp3 \
  --json
```
Done when the JSON output returns `output_path` (existing file > 10 KB) and `plan` shows the requested `bpm`, `keyscale`, and `timesignature`.

### Step 5 — Run Acoustic & Control QA (Optional or Batch Verification)

Run objective 100-point QA (Plan adherence, Mastering fidelity, Semantic alignment, Acoustic profile) on one or more presets:
```bash
./acemusic-cli musician qa --presets 01-8bit-virtuoso,08-lofi-tokyo-rain --no-ablations --skip-existing --json
```
Done when `total_score >= 90.0` (`passed: true`) for every target track. If a track scores below 90, inspect `issues` in the JSON output, tighten `--lock-plan`, adjust `--duration` / mixing tags, and regenerate with a fresh `--seed`.
