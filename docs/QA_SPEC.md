# ACE Music Studio — Hard-Spec QA Admission Gate (`QA_SPEC.md`)

This document is the **authoritative, machine-enforced Hard Specification** for adding **any** new showcase case, Musician Mode preset, prompt template, SFX asset, or generation capability to **ACE Music Studio**.

Every Pull Request and release candidate MUST satisfy all **7 Hard Admission Rules** below via the automated `qa` CLI gate (`src/ace_music_studio/qa_gate.py`). Rules 1–5 execute in **zero-GPU CI** on Linux and Windows; Rules 6–7 govern acoustic/plan sign-off and mandatory capability scoring for every new or updated capability.

---

## 1. The 7 Hard Admission Rules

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

### Rule 2 — Duration-vs-Section-Count Fit (Zero Structure Mismatch)
- Every music preset, prompt template, and showcase MUST satisfy `analyze_structure_duration_fit(...)["status"] == "ok"`.
- Target duration MUST match the enabled musical section count so the language model neither rushes/truncates late bridges/choruses nor loops aimlessly in empty space:

| Mode / Form Archetype | Enabled Sections | Target Duration Window | Blueprint ID |
| --- | --- | --- | --- |
| Film & Cinema SFX (One-Shot / Riser) | 1–2 stages | **1.0 – 10.0 s** | `sfx-oneshot` / `sfx-transition` |
| Ultra-Short Cue / Single-Motif Sketch | 1–2 stages | **15 – 50 s** | `short-clip` |
| Short Clip / Compact Sketch | 3–4 stages | **25 – 65 s** | `short-clip` |
| Full Game BGM / Lo-fi / Jazz / Guofeng / Ambient | 5–6 stages | **55 – 130 s** | `game-bgm-loop` / `cinematic-epic` |
| Anime Rock OP / Dual-Drop EDM | 7–8 stages | **80 – 165 s** | `rock-anime-op` / `edm-club-arc` |
| Full Modern Vocal Pop (2× Chorus + Bridge) | 9–10+ stages | **100 – 220 s** | `modern-pop-full` |

- Hard rejection triggers:
  - Music mode with `duration < 12.0s` (`music_too_short`).
  - Dense section layout crammed into an overly short duration (`too_short_for_structure`, e.g., 10 sections in `30s`).
  - Sparse section layout stretched across an excessively long duration (`too_long_for_structure`, e.g., 2 sections in `150s`).
  - BPM (when specified for music) outside `[40, 240]`.

---

### Rule 3 — Lyric Structure, 4–8 Syllable Pacing & Zero `[Chorus x2]` Shorthand Discipline
- Every vocal preset, template, or vocal generation request (`creation_mode == "vocal"` / `instrumental == False`) MUST supply:
  1. Explicit `language` code (`en`, `zh`, `ja`, etc.).
  2. Non-empty singable lyrics grouped under **explicit bracket section tags** (e.g., `[Intro]`, `[Verse 1]`, `[Pre-Chorus]`, `[Chorus 1]`, `[Verse 2]`, `[Chorus 2]`, `[Bridge]`, `[Final Chorus]`, `[Outro]`).
- **Zero Shorthand Repetition**: Tags such as `[Chorus x2]`, `[Verse x2]`, `[Chorus ×2]`, `[Chorus 2x]`, or `[Repeat Chorus]` are **strictly forbidden** in presets, templates, showcases, and linted prompts. Every repeated chorus or refrain MUST be written out in full so `ACE-Music-V1-Flash` allocates real musical bars and acoustic phrasing.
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

## 2. Enforceable CLI Commands

ACE Music Studio provides three first-class QA Gate subcommands under `./acemusic-cli qa` (or `PYTHONPATH=src python3 -m ace_music_studio.cli qa`):

### 1. Zero-GPU Static Hard Gate (CI Mandatory)
Runs all 5 static admission checks (Tier-1 100/100 audit, all 42 preset lyrics/SFX/structure rules, showcase SHA-256 + `ffprobe` duration match, knowledge & QA spec integrity, and default prompt lint sweep across all 42 presets):

```bash
./acemusic-cli qa check-static
./acemusic-cli qa check-static --json
```

Exit code: `0` on **PASS**, `1` on **FAIL**.

### 2. Fast Zero-GPU Prompt & Recipe Linter
Validates any candidate prompt, lyrics, mode, duration, BPM, and key before spending GPU time:

```bash
# Instrumental prompt check
./acemusic-cli qa check-prompt \
  "Virtuoso 8-bit NES chiptune adventure theme with square-wave lead and triangle bass, instrumental." \
  --mode instrumental --duration 60 --bpm 132 --key "C major"

# Vocal prompt + lyrics file check
./acemusic-cli qa check-prompt \
  "Modern sparkling synth-pop with bright female lead vocals and analog bass." \
  --mode vocal --lyrics-file lyrics.txt --duration 135 --bpm 118 --key "A major"

# Film SFX prompt check
./acemusic-cli qa check-prompt \
  "Massive Hollywood trailer sub-bass impact boom, no musical melody or rhythm loop." \
  --mode sfx --duration 4.0 --json
```

Exit code: `0` when `score >= 80` (**PASS**), `1` when `score < 80` (**FAIL**).

### 3. Single-Case Full Gate (Prompt Lint + Audio Acoustic/Plan Evaluation)
Evaluates any preset ID (from `PRESET_BY_ID`) or showcase ID (from `examples/showcase/catalog.json`), either against existing bundled/generated audio or by generating fresh audio on local GPU (`--generate`):

```bash
# Verify a bundled music showcase without GPU
./acemusic-cli qa check-case --id 01-8bit-bgm-generic

# Verify a bundled Film SFX showcase without GPU
./acemusic-cli qa check-case --id 37-sfx-cinema-boom-braam --json

# Verify an external audio candidate against a preset
./acemusic-cli qa check-case --id 20-synthpop-vocal-en --audio outputs/candidate.mp3

# Generate + evaluate on local GPU (runs SFX DSP automatically for SFX presets)
./acemusic-cli qa check-case --id 37-sfx-cinema-boom-braam --generate --json
```

Exit code: `0` when both prompt lint (`>= 80`) and acoustic/plan evaluation (`>= 90` S/A) **PASS**, `1` on **FAIL**.

---

## 3. CI Enforcement & Contributor Promotion Workflow

1. **Automated CI Gate**: Both `verify-linux` and `verify-windows` in `.github/workflows/ci.yml` execute `qa check-static` on every push and Pull Request. Any failure blocks merge.
2. **Adding a New Preset or Template**:
   - Author bilingual (`en` + `zh-CN`) copy, valid `icon`, ensemble mapping, and matching `sections`/`duration`.
   - Run `./acemusic-cli qa check-prompt ...` on the compiled prompt & lyrics.
   - Run `./acemusic-cli qa check-case --id <new-id> --generate` on GPU and verify **`>= 90.0` (S/A)**.
3. **Promoting a Showcase Audio File**:
   - Place the verified audio file in `examples/showcase/audio/`, update exact `size`, `sha256`, `duration`, `duration_seconds`, and `plan` in `examples/showcase/catalog.json`, and bump `revision`.
   - Run `./acemusic-cli qa check-static` and `./acemusic-cli qa check-case --id <showcase-id>` to confirm 100% PASS.
4. **Adding or Updating Any Capability (Rule 7)**:
   - Run objective 100-point scoring on real or controlled benchmark inputs, record the score + evidence in `docs/QA_REPORT.md`, and add automated regression tests before marking the capability complete.
