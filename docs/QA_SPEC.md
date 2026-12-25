# Tape Deck — Hard-Spec QA Admission Gate (`QA_SPEC.md`)

This document is the **authoritative, machine-enforced Hard Specification** for adding **any** new showcase case, Musician Mode preset, prompt template, SFX asset, or generation capability to **Tape Deck**.

Every Pull Request and release candidate MUST satisfy all **8 Hard Admission Rules** below via the automated `qa` CLI gate (`src/tape_deck/qa_gate.py` and `src/tape_deck/qa_reverse.py`). Rules 1–5 and Rule 8 execute in **zero-GPU CPU CI** on Linux and Windows; Rules 6–7 govern acoustic/plan sign-off and mandatory capability scoring for every new or updated capability.

---

## 1. The 8 Hard Admission Rules

### Rule 1 — Static Catalog & Knowledge Integrity (`100 / 100`, 0 Errors)
- `audit_music_options_catalog()` MUST return **`score == 100.0`** with **`0` errors**.
- Every category (`7`), ensemble kit (`9`), instrument option, motif, modal flavor, emotion, dynamic arc, atmosphere, mixing/post FX option, and preset (`42+`) MUST provide valid bilingual (`en` and `zh-CN`) copy, valid `DawIcon` identifiers, and zero dangling ensemble references.
- Every preset MUST pass `validate_recipe_integrity()` with `0` errors (no contradictory drumless + real-drums or dry-chip + cathedral-reverb combinations) and maintain lossless V4 modular expansion parity (`preset_to_modular` / `compile_modular_composition`).
- All default presets MUST pass the zero-GPU prompt linter (`lint_prompt_and_recipe(...)["score"] >= 80.0`).
- Canonical documentation & knowledge base files MUST exist and remain non-empty:
  - `docs/QA_SPEC.md`
  - `docs/knowledge/README.md`
  - `docs/knowledge/01_ACE_MUSIC_V1_FLASH_OFFICIAL_GUIDE.md`
  - `docs/knowledge/02_MUSIC_THEORY_AND_ARRANGEMENT.md`
  - `docs/knowledge/03_BEGINNER_VS_PRO_UX_AND_USER_STORIES.md`
  - `docs/knowledge/04_SOURCES_AND_CITATIONS.md` (MUST contain **`>= 5`** distinct canonical `https://` primary-source citations).

---

### Rule 2 — Duration Bounds & Structure-vs-Duration Fit (3-Layer Contract)
- **Verified ACE-Music-V1-Flash 3-Layer Structural Contract (`acemusic/lm/contract.py`)**:
  1. **Instrumental bracket-only `[Stage]` tags** (no sung lines): the LM collapses the entire `# Lyric` block to `[Instrumental]` and plans macro section count/boundaries itself from `caption`, `duration`, and `bpm`; raw bracket tags pass only to the DiT (`dit_language == "zxx"`) as acoustic timbre/texture hints.
  2. **Never insert `...` or placeholder characters under instrumental tags**: non-bracket lines break `dit_language() == "zxx"` and risk unwanted vocal hallucinations.
  3. **True structural control levers**: (a) **Vocal mode** with real sung lyrics (LM preserves tags, normalizes to `% intro/% verse/% pre-chorus/% chorus/% interlude/% outro`, and respects bar budget), (b) **`caption` dynamic arc + `plan_caption`**, and (c) **explicit ABC `score` injection** (bypasses LM Stage 2).
- Every music preset, prompt template, and showcase MUST satisfy `analyze_structure_duration_fit(...)["status"] == "ok"`:
  - **Vocal mode (`creation_mode == "vocal"`) and explicit ABC `score`-locked compositions (`structure_enforced == True`)**: target duration MUST match enabled section count / lyric density / score bar budget so the LM neither rushes/truncates late bridges/choruses nor loops aimlessly in empty space.
  - **Plain `instrumental` mode without an explicit `score` (`structure_enforced == False`)**: enforces basic music duration bounds (`12.0 <= duration <= 600.0`, rejecting `music_too_short` / `too_long`) without falsely failing on bracket-tag `stage_cnt`. The blueprint table below serves as a hard fit rubric for vocal/score-locked compositions and as a soft pacing/caption-arc guide for plain instrumentals:

| Mode / Form Archetype | Enabled Sections | Target Duration Window | Blueprint ID |
| --- | --- | --- | --- |
| Film & Cinema SFX (One-Shot / Riser) | 1–2 stages | **1.0 – 10.0 s** | `sfx-oneshot` / `sfx-transition` |
| Ultra-Short Cue / Single-Motif Sketch | 1–2 stages | **15 – 50 s** | `short-clip` |
| Short Clip / Compact Sketch | 3–4 stages | **25 – 65 s** | `short-clip` |
| Full Game BGM / Lo-fi / Jazz / Guofeng / Ambient | 5–6 stages | **55 – 130 s** | `game-bgm-loop` / `cinematic-epic` |
| Anime Rock OP / Dual-Drop EDM | 7–8 stages | **80 – 165 s** | `rock-anime-op` / `edm-club-arc` |
| Full Modern Vocal Pop (2× Chorus + Bridge) | 9–10+ stages | **100 – 220 s** | `modern-pop-full` |

- Hard rejection triggers:
  - Music mode with `duration < 12.0s` (`music_too_short`) or `duration > 600.0s` (`too_long`).
  - **Vocal or explicit ABC `score`-locked** dense layout crammed into an overly short duration (`too_short_for_structure`, e.g., 10 vocal sections in `30s`).
  - **Vocal or explicit ABC `score`-locked** sparse layout stretched across an excessively long duration (`too_long_for_structure`, e.g., 2–3 vocal sections in `150s`).
  - BPM (when specified for music) outside `[40, 240]`.

---

### Rule 3 — Lyric Structure, 4–8 Syllable Pacing & Zero `[Chorus x2]` Shorthand Discipline
- Every vocal preset, template, or vocal generation request (`creation_mode == "vocal"` / `instrumental == False`) MUST supply:
  1. Explicit `language` code (`en`, `zh`, `ja`, etc.).
  2. Non-empty singable lyrics grouped under **explicit bracket section tags** (e.g., `[Intro]`, `[Verse 1]`, `[Pre-Chorus]`, `[Chorus 1]`, `[Verse 2]`, `[Chorus 2]`, `[Bridge]`, `[Final Chorus]`, `[Outro]`).
- **Zero Shorthand Repetition**: Tags such as `[Chorus x2]`, `[Verse x2]`, `[Chorus ×2]`, `[Chorus 2x]`, or `[Repeat Chorus]` are **strictly forbidden** in presets, templates, showcases, and linted prompts. Every repeated chorus or refrain MUST be written out in full so `ACE-Music-V1-Flash` allocates real musical bars and acoustic phrasing.
- **Instrumental Safety**: For instrumental tracks, keep `lyrics` either empty or strictly `[Section - Cue]` bracket-only headers—never inject `...`, dashes, or filler lines under instrumental tags (doing so breaks `dit_language() == "zxx"` and invites hallucinated vocals).
- **Syllable & Line-Density Discipline**:
  - Target concise, singable **4–8 syllable / rhythmic phrase units** per bar (typically 6–14 CJK characters or 5–12 English words per line).
  - Overloaded lyric lines exceeding **`26` CJK characters** or **`18` English words** trigger density warnings/penalties because they cause rushed articulation and vocal slurry.

---

### Rule 4 — Film & Cinema SFX Hard Discipline
- Every Film & Cinema SFX preset (`category == "sfx-cinema-film"` or `creation_mode == "sfx"`) MUST enforce all of the following:
  - `creation_mode == "sfx"`
  - `abc == False` (never invoke ABC musical notation on non-musical sound effects)
  - `plan_caption_prompt == True` (`lock_plan_caption == True` so the planner does not invent a song)
  - `1.0 <= duration <= 10.0` seconds (hard ceiling `10.0s`, minimum `1.0s`)
  - `bpm is None`, `keyscale` empty/`None`, and no singing `lyrics`
- **No Unnegated Melody / Song Words**: SFX prompts MUST NOT include melodic or song-structure terms (`melody`, `melodic`, `chorus`, `verse`, `song`, `ballad`, `chord progression`, `singing`, `vocal`, `drum groove`, `hip-hop beat`, `symphony`, etc.) **unless explicitly negated** (e.g., `no melody`, `no musical melody`, `without melody`, `zero music melody`, `no rhythm loop`).
- **DSP Post-Processing**: Generated SFX assets pass through `process_sfx_audio()` for smart silence trimming (`-45 dBFS` floor), click-free micro-fades (`5 ms` in / `35 ms` out), and `-1.0 dBFS` peak normalization.

---

### Rule 5 — Showcase Catalog SHA-256 + Real `ffprobe` Duration Match
- `examples/showcase/catalog.json` MUST parse cleanly via `parse_library_index()` with unique IDs, valid schema (`acemusic.template-library` v1), and complete bilingual metadata.
- For **every** showcase entry carrying an `audio` record:
  1. The referenced file MUST exist at `examples/showcase/audio/<filename>`.
  2. Byte size MUST exactly equal `audio.size`.
  3. SHA-256 digest MUST exactly equal `audio.sha256`.
  4. When `ffprobe` is available, real decoded audio duration MUST match the declared `duration` within hard tolerance:
     - **Music showcases** (`variant != "sfx"`): `|actual - declared| <= max(4.0, declared * 0.25)` — catches stale `30s` audio masquerading as `60–120s` full-form tracks.
     - **Trimmed SFX showcases** (`variant == "sfx"`): `|actual - declared| <= max(2.0, declared * 0.55)` and `actual >= 0.25s`.

---

### Rule 6 — 100-Point Acoustic / Plan Score (`>= 90` S/A Gate) & ITU-R BS.1770 Loudness / `-1 dBTP` Clipping Criteria
- Every promoted audio asset (showcase track or Musician Mode reference sample) MUST pass objective evaluation (`evaluate_track` for music, `evaluate_sfx_track` for SFX) with **`total_score >= 90.0`**:
  - **Grade `S`**: `95.0 – 100.0`
  - **Grade `A`**: `90.0 – 94.9` (minimum admission threshold)
  - **Grade `B`**: `80.0 – 89.9` (rejected — requires prompt/parameter iteration)
  - **Grade `C` / `F`**: `< 80.0` (rejected)
- **Mastering, Loudness & True-Peak Criteria (ITU-R BS.1770-4 / EBU R128 Reference & Zero-Dependency Proxies)**:
  - **Engine Native Loudness vs. Local QA Proxies**: `ACE-Music-V1-Flash` natively normalizes decoded 48 kHz stereo output to **`-16.0 LUFS`** (`output_target_lufs = -16.0`). For fast, zero-dependency local/CI grading without requiring an external BS.1770 K-weighting library, `evaluate_track()` measures **RMS dBFS**, **Crest Factor (dB)**, and **Full-Scale Clipping Ratio** as deterministic proxies for ITU-R BS.1770 integrated loudness and `-1.0 dBTP` true-peak compliance:
  - **True-Peak Ceiling & Clipping Proxy**: reference mastering ceiling `<= -1.0 dBTP`; enforced in `evaluate_track()` via hard clipping ratio `< 0.2%` of samples at full scale (`|x| >= 0.999`).
  - **Integrated Loudness & RMS / Crest Factor Proxies**:
    - Standard music & vocal tracks: native engine `-16.0 LUFS` (streaming target around `-14 LUFS`, acceptable `-18` to `-10 LUFS`), gated by proxy RMS **`-26.0` to `-6.5 dBFS`** and crest factor **`5.5 – 24.5 dB`**.
    - Low-energy ambient / minimalist tracks: proxy RMS floor relaxed to **`-31.0 dBFS`** (`-24` to `-14 LUFS` equivalent).
    - Film & Cinema SFX: normalized to **`-1.0 dBFS`** peak ceiling with active energy ratio `>= 8%` and crest factor `>= 2.0 dB`.
  - **Technical Hygiene**: `>= 44.1 kHz` (48 kHz standard) stereo (`2 ch`), DC offset `< 0.02`, mid-segment RMS `> -40 dBFS` (no dead silence dropouts).

---

### Rule 7 — Mandatory Scoring & Evaluation for Every Capability Update
- **Every** newly added or updated capability (including control parameters, style reverse-engineering, retake/continuation, audio-to-ABC cover, DSP chains, presets, or showcase templates) MUST undergo explicit objective scoring before sign-off:
  1. **Define or reuse a transparent 100-point rubric** (for audio/presets: Rule 6 `evaluate_track` / `evaluate_sfx_track`, threshold `>= 90.0`; for new control/analysis axes such as Style Reverse extraction & audio-to-audio fidelity, Retake seam continuity, or Cover melody adherence: explicit multi-axis 100-point rubric with concrete measured acoustic/plan evidence).
  2. **Record the score and measured evidence in `docs/QA_REPORT.md`** (appending or updating the corresponding control-axis row or preset/case row with date and actual numbers — never ship an unscored capability).
  3. **Lock regressions into automated tests** (`tests/`) so future changes cannot silently degrade the scored capability.

---

### Rule 8 — Built-In CPU Instrument Recognition & Fine-Grained Style Reverse QA Gate (`100 pts`, CPU-Only)
- The default Priority #1 local CPU engine (`local-tagger`: **PANNs MobileNetV2 ONNX ~20 MB** 5-window batched inference with verified AudioSet-527 class indices + Layer-1 MIR, with zero-dependency `builtin-acoustic` DSP fallback) MUST pass the **14-track multi-genre ground-truth benchmark** (`src/tape_deck/qa_reverse.py`, covering 8-bit chiptune, lo-fi, cyberpunk synthwave, cinematic orchestral, café jazz, Chinese guofeng, acoustic folk, deep space ambient, English vocal synth-pop, 80s outrun synthwave, Tokyo CityPop v2, retro groove funk, Mandarin vocal guofeng, and Film SFX):
  - **Axis A — Instrument Family Recognition & Vocal Guard (`35 pts`)**: `35 × F1` across canonical instrument families (`chip`, `piano`, `guitar`, `bass`, `drums`, `brass`, `sax`, `strings`, `woodwind`, `plucked-folk`, `synth`, `mallet`), minus **`6 pts` per forbidden cross-genre false positive** (e.g., `chip` in jazz/guofeng, `sax` in guofeng, `woodwind` in synthwave), plus neural vocal accuracy check (`-4 pts` on missed vocal or false vocal trigger when `onnx-panns` is active).
  - **Axis B — Acoustic Anchor Accuracy (`25 pts`)**: BPM accuracy (`13 pts`: `<= 4 BPM` full credit, `<= 8 BPM` `11 pts`, clean `0.5×/2×` octave `9.5 pts`) + Key/Scale accuracy (`12 pts`: exact key `12`, relative major/minor `10`, same scale mode `9.5`).
  - **Axis C — Fine-Grained Style & Genre Discrimination (`20 pts`)**: Exact expected preset/style Top-1 (`20 pts`), Top-3 (`14–15 pts`), category-only (`12 pts`), miss (`0 pts`).
  - **Axis D — Reversed Prompt Quality & Heard Instrument Coverage (`20 pts`)**: Zero-GPU `lint_prompt_and_recipe` compliance (`10 pts`) + fraction of ground-truth expected instrument families explicitly synthesized into `prompt_en` (`10 pts`).
- **Admission Thresholds**:
  - **Neural ONNX Default (`onnx-panns+mir`)**: 14-track average **`>= 88.0 / 100`**, per-track minimum **`>= 75.0`**, total forbidden false positives **`<= 1`**.
  - **Zero-Dependency Fallback (`builtin-acoustic+mir`, CI without ONNX)**: 14-track average **`>= 80.0 / 100`**, total forbidden false positives **`<= 2`**.
- **Closed-Loop GPU Sign-Off (when upgrading reverse synthesis)**: Re-generate representative contrasting genres purely from `onnx-tagger+mir` output on GPU and verify: (1) Rule 6 audio score **`>= 90.0` (S/A)**, (2) Audio-to-Audio Reverse Fidelity **`>= 85.0`**, and (3) **Neural Instrument Survival Rate** (re-tagging the generated clone via `onnx-panns` confirms the heard reference instruments & genre signatures survive in the rendered output).

---

## 2. Enforceable CLI Commands

Tape Deck provides four first-class QA Gate subcommands under `./tape-deck qa` (or `PYTHONPATH=src python3 -m tape_deck.cli qa`):

### 1. Zero-GPU Static Hard Gate (CI Mandatory)
Runs all 5 static admission checks (Tier-1 100/100 audit, all 42 preset lyrics/SFX/structure rules, showcase SHA-256 + `ffprobe` duration match, knowledge & QA spec integrity, and default prompt lint sweep across all 42 presets):

```bash
./tape-deck qa check-static
./tape-deck qa check-static --json
```

Exit code: `0` on **PASS**, `1` on **FAIL**.

### 2. Fast Zero-GPU Prompt & Recipe Linter
Validates any candidate prompt, lyrics, mode, duration, BPM, and key before spending GPU time:

```bash
# Instrumental prompt check
./tape-deck qa check-prompt \
  "Virtuoso 8-bit NES chiptune adventure theme with square-wave lead and triangle bass, instrumental." \
  --mode instrumental --duration 60 --bpm 132 --key "C major"

# Vocal prompt + lyrics file check
./tape-deck qa check-prompt \
  "Modern sparkling synth-pop with bright female lead vocals and analog bass." \
  --mode vocal --lyrics-file lyrics.txt --duration 135 --bpm 118 --key "A major"

# Film SFX prompt check
./tape-deck qa check-prompt \
  "Massive Hollywood trailer sub-bass impact boom, no musical melody or rhythm loop." \
  --mode sfx --duration 4.0 --json
```

Exit code: `0` when `score >= 80` (**PASS**), `1` when `score < 80` (**FAIL**).

### 3. Single-Case Full Gate (Prompt Lint + Audio Acoustic/Plan Evaluation)
Evaluates any preset ID (from `PRESET_BY_ID`) or showcase ID (from `examples/showcase/catalog.json`), either against existing bundled/generated audio or by generating fresh audio on local GPU (`--generate`):

```bash
# Verify a bundled music showcase without GPU
./tape-deck qa check-case --id 01-8bit-bgm-generic

# Verify a bundled Film SFX showcase without GPU
./tape-deck qa check-case --id 37-sfx-cinema-boom-braam --json

# Verify an external audio candidate against a preset
./tape-deck qa check-case --id 20-synthpop-vocal-en --audio outputs/candidate.mp3

# Generate + evaluate on local GPU (runs SFX DSP automatically for SFX presets)
./tape-deck qa check-case --id 37-sfx-cinema-boom-braam --generate --json
```

Exit code: `0` when both prompt lint (`>= 80`) and acoustic/plan evaluation (`>= 90` S/A) **PASS**, `1` on **FAIL**.

### 4. Built-In CPU Instrument Recognition & Style Reverse QA Benchmark (Zero-GPU)
Runs the 14-track multi-genre ground-truth benchmark against the default Priority #1 `local-tagger` engine (`onnx-panns+mir` when PANNs ONNX ~20 MB is installed, or `builtin-acoustic+mir` fallback):

```bash
./tape-deck qa check-reverse
./tape-deck qa check-reverse --require-onnx
./tape-deck qa check-reverse --json
```

Exit code: `0` on **PASS** (`>= 88.0` ONNX / `>= 80.0` fallback), `1` on **FAIL**. Passing `--require-onnx` guarantees every music benchmark track executes on real `onnx-panns` inference (fails with exit code `1` if `onnxruntime`, `numpy`, or `panns_mnv2.onnx` is missing).

### 5. Section Structure Restoration & Fidelity Gate (Rule 9 · Zero-GPU + Optional Real Audio)
Verifies 1:1 multi-section ABC motif skeleton restoration across all 48 music presets (exact section count, ACE-Music 6-token native vocabulary `% intro/% verse/% pre-chorus/% chorus/% interlude/% outro`, exact bar ticks, non-empty pitched melody in `V: Ins` blocking `C1_chord_only` empty-rest regression, score-locked duration fit, valid `abc_prefix` retake slicing at every boundary, and instrumental `customCue` `zxx` safety). Also enforced automatically as Check 6 inside `qa check-static`:

```bash
./tape-deck qa check-sections
./tape-deck qa check-sections --score-file outputs/wuxia.abc --expected-sections 6 --duration 90 --bpm 118 --audio outputs/wuxia.mp3
```

Exit code: `0` on **PASS** (`100/100` across all 48 music presets, or `>= 90` with 0 issues on a single score/audio), `1` on **FAIL**.

---

## 3. CI Enforcement & Contributor Promotion Workflow

1. **Automated CI Gate**: Both `verify-linux` and `verify-windows` in `.github/workflows/ci.yml` execute `qa check-static` (Rules 1–5 + **Rule 9 Section Restoration Gate** across all 48 music presets) AND `qa check-reverse` (Rule 8: real CPU ONNX `--require-onnx` in an isolated venv with cached `panns_mnv2.onnx` on Linux; zero-dependency fallback on Windows) on every push and Pull Request. Any failure blocks merge.
2. **Adding a New Preset or Template**:
   - Author bilingual (`en` + `zh-CN`) copy, valid `icon`, ensemble mapping, and matching `sections`/`duration`.
   - Run `./tape-deck qa check-prompt ...` on the compiled prompt & lyrics.
   - Run `./tape-deck qa check-case --id <new-id> --generate` on GPU and verify **`>= 90.0` (S/A)**.
3. **Promoting a Showcase Audio File**:
   - Place the verified audio file in `examples/showcase/audio/`, update exact `size`, `sha256`, `duration`, `duration_seconds`, and `plan` in `examples/showcase/catalog.json`, and bump `revision`.
   - Run `./tape-deck qa check-static` and `./tape-deck qa check-case --id <showcase-id>` to confirm 100% PASS.
4. **Adding or Updating Any Capability (Rule 7)**:
   - Run objective 100-point scoring on real or controlled benchmark inputs, record the score + evidence in `docs/QA_REPORT.md`, and add automated regression tests before marking the capability complete.
