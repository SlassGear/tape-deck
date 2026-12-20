# Musician Mode CLI Flags, JSON Recipe Schema & QA Rubric

## CLI Subcommands

All `acemusic-cli musician` subcommands accept `--json` for machine-readable output.

| Subcommand | Purpose |
| --- | --- |
| `musician presets [--category KEY] [--json]` | List all 36 presets (includes `qa_score` and `sample_audio_path` when generated) |
| `musician show <preset_id> [--lang en\|zh-CN] [--json]` | Inspect full recipe, compiled EN/ZH prompts, and section cues |
| `musician compile --preset <id> [overrides...] [--json]` | Dry-run compile recipe + overrides without running GPU inference |
| `musician gen --preset <id> [overrides...] [-o FILE] [--json]` | Compile and generate audio via local ACE Music V1 Flash service |
| `musician qa [--presets all\|id1,id2] [--skip-existing] [--json]` | Generate samples and score them on the 100-point QA rubric |

## Override Flags (`compile` & `gen`)

| Flag | Example | Effect |
| --- | --- | --- |
| `--preset` | `01-8bit-virtuoso` | Base preset ID |
| `--lang` | `en` or `zh-CN` | Active prompt language passed to engine |
| `--bpm` | `124` | Hard Plan tempo constraint |
| `--key` | `"D minor"` | Hard Plan key & mode constraint |
| `--meter` | `3`, `4`, `6` | Hard Plan time signature (`3/4`, `4/4`, `6/8`) |
| `-d, --duration` | `30` | Target duration in seconds (`30` = single DiT window) |
| `--seed` | `7101` | Deterministic seed |
| `--style` | `"Atmospheric synthwave"` | Override core genre/style phrase |
| `--ensemble` | `nes-2a03-chip`, `symphony-orchestra`, `lofi-tape-rig`, `guofeng-folk-ensemble`, `analog-synth-rig`, `snes-16bit-rpg`, `pop-rock-band`, `jazz-acoustic-salon` | Linked ensemble / hardware channel rack ID |
| `--mode` | `ionian`, `aeolian`, `dorian`, `mixolydian`, `lydian`, `pentatonic`, `harmonic-minor`, `phrygian` | Modal harmony color flavor |
| `--motif` | `"rapid staccato 16th-note baroque arpeggio motif"` | Melodic motif & contour phrasing |
| `--direction` | `"snowy midnight castle farewell with lonely music-box intro"` | High-priority custom user story/scene/twist fused into preset |
| `--macro` | `dark-boss`, `cozy-healing`, `epic-cinema`, `night-lofi` | One-click mood/mode/tempo variation preserving ensemble chassis |
| `--temp` | `0.78`–`1.20` (default `1.0`) | Music creativity temperature (`sampling.music.temperature`) |
| `--penalty` | `1.05`–`1.40` (default `1.2`) | Loop-vs-variety repetition penalty (`sampling.music.penalty`) |
| `--cfg` | `1.0`–`6.0` (default `1.0`) | DiT timbre guidance scale (`cfg_scale`) |
| `--takes` | `1`, `2`, `4` | Suno-style candidate takes (`gen` only) |
| `--take-strategy` | `twin-seeds`, `safe-vs-creative` | Multi-take strategy: twin random seeds or Safe A vs Creative B (`gen` only) |
| `--score-file` | `path/to/melody.abc` | ABC musical score input for cover / melody re-arrangement |
| `--transpose` | `-12`..`12` | Transpose ABC score in semitones (`score_semitones`) |
| `--octave` | `-2`..`2` | Shift ABC vocal octave (`score_octaves`) |
| `--lead` | `"solo violin,bamboo dizi flute"` | Comma-separated lead instruments |
| `--harmony` | `"lush analog Juno synth pads"` | Comma-separated harmony/pad instruments |
| `--bass` | `"walking upright double bass"` | Comma-separated bass instruments |
| `--rhythm` | `"no drums, drumless free-flowing ambience"` | Comma-separated rhythm/drum specification |
| `--texture` | `"warm vinyl crackle & gentle dust"` | Comma-separated ambient texture cues |
| `--emotion` | `"nostalgic, bittersweet, and wistful"` | Emotional color description |
| `--atmosphere` | `"late-night rain-drenched Tokyo window"` | Spatial scene / atmosphere |
| `--mixing` | `"vintage spring reverb,warm analog tape saturation"` | Post-production mixing techniques |
| `--lock-plan` | flag | Sets `plan_caption` + `plan_caption_prompt=true` to prevent LM rewrite |
| `--abc` | flag | Generates ABC musical notation alongside audio |
| `--sampler` | `midpoint`, `euler16`, `euler50`, `ab3` | DiT diffusion ODE sampler (`gen` only) |
| `--steps` | `16` | DiT diffusion step count (`gen` only) |
| `--recipe-json` | `'{"bpm": 90, "instrumental": false}'` or path | Full structured JSON override object |

## `--recipe-json` Schema

```json
{
  "style": { "en": "Nostalgic 8-bit RPG town theme", "zh-CN": "怀旧 8-bit RPG 小镇主题" },
  "instruments": {
    "lead": ["gentle pulse-wave bell melody"],
    "harmony": ["shimmering soft filtered chip pads"],
    "bass": ["warm triangle-wave bassline"],
    "rhythm": ["soft minimal noise-channel brush pulse"],
    "texture": ["sparkling high chiptune chimes"]
  },
  "emotion": { "en": "nostalgic, warm, gentle", "zh-CN": "怀旧、温暖、轻柔" },
  "dynamic_arc": { "en": "steady seamless loopable groove", "zh-CN": "平稳可无缝循环" },
  "atmosphere": { "en": "lantern-lit pixel town at dusk", "zh-CN": "黄昏灯火像素小镇" },
  "mixing_post": ["subtle retro spatial chip reverb", "warm analog tape saturation"],
  "instrumental": true,
  "language": "",
  "bpm": 108,
  "keyscale": "G major",
  "timesignature": 4,
  "duration": 30,
  "seed": 7102,
  "abc": false,
  "lock_plan_caption": true,
  "sections": [
    { "tag": "Intro", "cue": "gentle pulse-wave bell opening", "lyrics": "" },
    { "tag": "Theme A", "cue": "warm triangle bass enters", "lyrics": "" },
    { "tag": "Outro", "cue": "clean loopable cadence", "lyrics": "" }
  ]
}
```

## 100-Point QA Rubric (`musician qa`)

| Dimension | Max | Measured Signals |
| --- | ---: | --- |
| Plan & Hard-Parameter Adherence | 30 | Exact `plan.bpm`, `plan.keyscale`, `plan.timesignature`, actual duration within ±2.5s |
| Audio Technical & Mastering Fidelity | 25 | 48 kHz stereo stream, healthy RMS loudness, clipped ratio < 0.2%, crest factor, zero DC offset |
| Prompt & Orchestration Semantic Alignment | 25 | `plan.caption` alignment with genre, instruments, mood/mixing, and `zxx`/`en`/`zh` language match |
| Acoustic Profile Alignment | 20 | 3-band FFT spectral balance, stereo width (`1 - |corr(L,R)|`), onset density matching percussive vs drumless expectation |

Passing gate: **≥ 90.0 / 100** (`Grade A / S`).
