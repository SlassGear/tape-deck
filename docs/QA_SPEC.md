# Tape Deck — Hard-Spec QA Admission Gate (`QA_SPEC.md`)

This document is the **authoritative, machine-enforced Hard Specification** for adding **any** new showcase case, Musician Mode preset, prompt template, SFX asset, or generation capability to **Tape Deck**.

Every Pull Request and release candidate MUST satisfy all **10 Hard Admission Rules** below via the automated `qa` CLI gate (`src/tape_deck/qa_gate.py` and `src/tape_deck/qa_reverse.py`). Rules 1–5 and Rule 9 execute in **zero-GPU CPU CI** on Linux and Windows alongside the Rule 8 CPU ONNX reverse benchmark; Rules 6–7 and Rule 10 govern objective acoustic/plan sign-off, mandatory capability scoring, and real-time per-track / showcase quantitative QA scorecards.

---

## 1. The 10 Hard Admission Rules

### Rule 1 — Static Catalog & Knowledge Integrity (`100 / 100`, 0 Errors)
- `audit_music_options_catalog()` MUST return **`score == 100.0`** with **`0` errors**.
- Every category (**`8` categories**, with dedicated **`game-bgm` Game BGM** #1 and **`game-retro` Retro 8/16-bit Chiptune** #2), 8 semantic mood colors (`MOOD_COLORS`), ensemble kit (`10`), instrument/SFX module (`163`), motif (`20`), modal flavor (`19` standard, non-standard ethnic & game harmony scales), emotion, dynamic arc, atmosphere (`41`), mixing/post FX option (`30`), structure blueprint (`9`, including `game-earworm-loop`), built-in 6-section draft lyrics template (`4` `DRAFT_LYRICS_TEMPLATES`), and preset/variant recipe (**`67` top-level archetype presets** [`61` Music + `6` Film SFX] + **`14` inline sub-variants** across **`9` archetype families** = **`81` total unique verified playable recipes**: `75` Music + `6` Film SFX, plus **`12` backward-compatible `PRESET_ID_ALIASES`**) MUST provide valid bilingual (`en` and `zh-CN`) copy, valid `DawIcon` identifiers, valid `mood_tags`, **100% SHA-256 verified preset audio manifest coverage (`81/81` recipe coverage, `93` manifest keys including `12` preserved legacy keys in `src/tape_deck/preset_audio_manifest.json` for Scheme A online-first on-demand caching; `0 MB` bundled in installers; `103` unique SHA-256 MP3 objects in the online library)**, and zero dangling ensemble references.
- Every preset and inline sub-variant (`81/81`) MUST pass `validate_recipe_integrity()` with `0` errors (no contradictory drumless + real-drums or dry-chip + cathedral-reverb combinations) and maintain lossless V4 modular expansion parity (`preset_to_modular` / `compile_modular_composition`).
- All default presets and inline sub-variants (`81/81`) MUST pass the zero-GPU prompt linter (`lint_prompt_and_recipe(...)["score"] >= 80.0`; built-in recipes `min 100.0`, `0` warnings).
- **V7.4 Quality Defaults, 3-Tier Generation Quality & Music-vs-SFX Isolation Invariants**:
  - **Restored Default Solver & 3-Tier Generation Quality (`生成质量`)**: Both music and SFX default to the official production baseline **`sampler == "midpoint"` / `steps == 16` (32 NFE)**. Studio UI and CLI (`--quality {fast,default,high}`) expose three quality presets for music:
    - **Fast (`快速`)**: `ab3` / `15` steps (`16 NFE`, ~2× faster drafting)
    - **Default (`默认`)**: `midpoint` / `16` steps (`32 NFE`, balanced production baseline)
    - **High (`高`)**: `euler50` / `50` steps (`50 NFE`, fine high-frequency detail, ~1.6× slower)
    - Manual `sampler` / `steps` overrides remain available right below (Studio displays a `Custom` badge when deviating from the 3 presets; explicit CLI `--sampler` / `--steps` take precedence).
  - **V8.8 Restored Anti-Repetition & Quality Defaults**: Upstream **`abc == False`** across all `75/75` music recipes (`61` top-level music presets + `14` inline music sub-variants), blank Quick Create, Worker, and CLI (opt-in via UI toggle or CLI `--abc`; auto-enabled when an explicit `.abc` `score` is supplied or `vocal-score-transfer` runs); default `loop_penalty == 1.25` (Game Loop Mode `loop_mode == True` sets default to **`1.18`**, safely above the `>= 1.15` anti-stutter floor while preserving explicit user/preset overrides such as `1.20`); smart `hissyfilter == 0.25` for non-chiptune music when local `hissyfilter_ready` is true (automatically skipped on 8-bit chiptune tracks & SFX, or when explicitly set to `0%`); `safe-vs-creative` Take A preserves unlocked presets' `plan_caption_prompt == False` and runs at `0.95 / 1.10`.
  - **Locked 8-Bit Chiptune Sub-Variants (`61`–`63`, preserved via `PRESET_ID_ALIASES`)**: `01-8bit-virtuoso@nes-pure-locked` (`61-8bit-nes-pure-chip`), `03-8bit-boss-battle@dungeon-locked` (`62-8bit-dungeon-boss-locked`), and `01-8bit-virtuoso@gameboy-locked` (`63-8bit-gameboy-chiptune-locked`) MUST enforce `lock_plan_caption == True`, `abc == False`, `loop_mode == True`, `loop_penalty == 1.18`, `music_temperature == 0.95`, and `takeStrategy == "twin-seeds"` so every take strictly locks hardware sound-chip channels without loop collapse, while existing `01`–`04` default retro presets remain untouched (`lock_plan_caption == False`).
  - **V8.3 Anti-Cinematic Game OST (`64`–`79`) & 0-VRAM CPU Vocal Style Reverse Invariants**:
    - 16 new anti-cinematic Game OST presets (`64`–`79`, spanning JRPG Royal Road, Falcom Violin-Rock, Baroque Piano Duel, Metroidvania Chamber, Nintendo Big-Band Fusion, Gothic Castle, 1990 NES Ninja 8-Bit, Tactical Mech, Dark-Synth Noir, Slavic White-Voice, NieR Conlang Vocalise, Persona Acid-Jazz Vocal, Soulsborne Latin Choir, Hades Close-Mic Folk, ACG Rock-EDM, and Guofeng Operatic Vocal Battle) plus 9 new Scheme A showcases (`43 → 52`) MUST satisfy anti-cinematic prompt hygiene (melody-first, modular room acoustics rather than blanket trailer walls).
    - **`lock_plan_caption == True` Invariant on `70-kage-cyber-ninja-8bit` & `73-witcher-slavic-white-voice`**: `70-kage-cyber-ninja-8bit` locks authentic 1990 Famicom NES 2A03 channels (`D minor / Dorian`, `156 BPM`, `loop_penalty == 1.20`, zero modern `cyber/neon/sweeps` buzzwords) and `73-witcher-slavic-white-voice` locks pure acoustic Slavic white-voice folk wording (with zero negative mentions of `"electronic synths"` that would otherwise trigger EDM/hardstyle hallucinations in the LM).
    - **0-VRAM CPU Vocal Style Reverse (`classify_vocal_profile` in `src/tape_deck/audio_tagger.py`)**: Extends `local-tagger` PANNs MobileNetV2 ONNX to **`13` AudioSet-527 vocal classes** (`10` primary musical vocal classes + `3` secondary delivery modifiers) paired with Layer-1 MIR to classify **`ensemble / delivery / space`** profiles and synthesize bilingual vocal prompt descriptors at 0 VRAM.
  - **V8.4 Static Prompt-Trap & ABC Melody Health Lint Rules (`lint_prompt_and_recipe` in `src/tape_deck/qa_gate.py`)**:
    - **Acoustic/Folk Negative-Mention Trap (`-6.0` warning)**: Flags acoustic/folk/orchestral/guofeng/slavic/celtic/nordic/chamber prompts that contain negative electronic phrases (e.g., `"zero electronic synths"`, `"no edm"`, `"without dubstep"`), because ACE-Music's LM can attend to the forbidden token and hallucinate EDM. Use purely positive acoustic room phrasing instead.
    - **Pure Retro 1980s/1990s Hardware Chip Modern Buzzword Pollution (`-6.0` warning)**: Flags authentic NES 2A03 / Famicom / Game Boy DMG hardware prompts polluted with modern electronic drift words (`dubstep`, `cyberpunk`, `cyber-ninja`, `neon`, `duty-cycle sweeps`), which push 8-bit generation toward modern bass-heavy EDM/dubstep.
    - **ABC Melody Collapse Lint (`-25.0` hard issue)**: When an explicit `score_abc` is supplied, `analyze_abc_melody_health()` checks melodic contour diversity and rejects collapsed scores (e.g., monotone or `<= 3` pitch classes / excessive consecutive pitch repeats). All `81/81` built-in recipes (`67` top-level presets + `14` inline sub-variants) MUST pass static linting with **`100.0` (`0` warnings)**.
  - **V8.6 Strict Pure-Chip Pre-GPU Static Prompt Lint**: On strict pure hardware chip profiles (`nes-2a03-pure`, `gameboy-dmg-pure`), static prompt linting rejects modern drum/rock/reverb/transient contamination terms (`kick`, `snare`, `hi-hat`, `rock`, `DPCM`, `modern transient snap`, `reverb`) before GPU render, while leaving modern hybrid chiptune presets (`01`–`04` defaults and `70@hd-stereo`, profile `retro-chip-hybrid`) unaffected.
  - **V8.5 Preset Variants (`variants[]`), `PRESET_ID_ALIASES` & `@variant` Scheme A Invariants (`src/tape_deck/catalog_variants.py`)**:
    - Organizes the catalog into **`67` top-level archetype presets** (`61` Music + `6` Film SFX) + **`14` inline sub-variants** across **`9` archetype families** = **`81` total unique verified playable recipes** (`75` Music + `6` Film SFX), plus **`12` backward-compatible `PRESET_ID_ALIASES`**:
      - `70-kage-cyber-ninja-8bit` (default K1 `95.6 S` + `boss-phrygian` K2 `95.6 S` + `hd-stereo` K3 `95.0 S` — all 3 live with Scheme A SHA-256 audio)
      - `01-8bit-virtuoso` (+ `nes-pure-locked` [`61`], `gameboy-locked` [`63`])
      - `03-8bit-boss-battle` (+ `dungeon-locked` [`62`])
      - `55-guofeng-battle-epic` (+ `score-transfer` [`56`], `boss-loop` [`59`])
      - `57-guofeng-changan-loop` (+ `wuxia-action` [`58`])
      - `46-guofeng-wuxia-jianghu` (+ `jiangnan-sizhu` [`47`], `zen-courtyard` [`32`])
      - `48-japanese-koto-hirajoshi` (+ `zen-shakuhachi` [`33`], `matsuri-shamisen` [`49`])
      - `51-nordic-viking-ritual` (+ `fjord-ballad` [`52`])
      - `34-cyberpunk-synthwave` (+ `outrun-highway` [`43`])
    - Every variant family MUST expose `variants[0]` with `id == "default"`, `is_default == True`, lossless override compilation via `resolve_preset_variant()` / `get_preset_or_variant()` (supporting `parent@variant`, CLI `--variant`, and all `12` legacy alias IDs), and `81/81` Scheme A SHA-256 audio manifest coverage (`93` manifest keys including `12` preserved legacy keys; `0 MB` bundled in installers; `103` unique SHA-256 MP3 objects in the online library).
  - **V7.4 Showcase Prompt Purity**: Applying any offline showcase entry (`01`–`79`) MUST preserve unmodified showcase prompts verbatim via `baseStageCues`, duplicate-progression guard (no repeated `Organic arrangement progression`), and CJK-in-EN guard (no Chinese stage notes spliced into English prompts; e.g., `01-8bit-bgm-ambient` remains `327 / 327` chars with zero bloat).
- Canonical documentation & knowledge base files MUST exist and remain non-empty:
  - `docs/QA_SPEC.md`
  - `docs/knowledge/README.md`
  - `docs/knowledge/01_ACE_MUSIC_V1_FLASH_OFFICIAL_GUIDE.md`
  - `docs/knowledge/02_MUSIC_THEORY_AND_ARRANGEMENT.md`
  - `docs/knowledge/03_BEGINNER_VS_PRO_UX_AND_USER_STORIES.md`
  - `docs/knowledge/04_SOURCES_AND_CITATIONS.md` (MUST contain **`>= 5`** distinct canonical `https://` primary-source citations)
  - `docs/knowledge/05_AUDIO_ANALYSIS_MODELS_AND_TOOLS.md`
  - `docs/knowledge/08_INSTRUMENTAL_STRUCTURE_AND_UPSTREAM_V041_AUDIT.md`
  - `docs/knowledge/09_GAME_OST_AND_VOCAL_REVERSE_GUIDE.md`

---

### Rule 2 — Duration Bounds & Structure-vs-Duration Fit (3-Layer Contract)
- **Verified ACE-Music-V1-Flash 3-Layer Structural Contract (`acemusic/lm/contract.py`)**:
  1. **Instrumental bracket-only `[Stage]` tags** (no sung lines): the LM collapses the entire `# Lyric` block to `[Instrumental]` and plans macro section count/boundaries itself from `caption`, `duration`, and `bpm`; raw bracket tags pass only to the DiT (`dit_language == "zxx"`) as acoustic timbre/texture hints.
  2. **Never insert `...` or placeholder characters under instrumental tags**: non-bracket lines break `dit_language() == "zxx"` and risk unwanted vocal hallucinations.
  3. **True structural control levers**: (a) **Vocal mode** with real sung lyrics (LM preserves tags, normalizes to `% intro/% verse/% pre-chorus/% chorus/% interlude/% outro`, and respects bar budget), (b) **`caption` dynamic arc + `plan_caption`**, and (c) **explicit ABC `score` injection** (bypasses LM Stage 2).
- Every music preset, prompt template, and showcase MUST satisfy `analyze_structure_duration_fit(...)` under the **V7.4 3-Tier Duration-Structure Adaptation (`severity: "ok" | "advisory" | "warning"`)**:
  - **Strict Tier (`structure_enforced == True`, `severity == "warning"` on mismatch)**: Applies to **vocal songs (`creation_mode == "vocal"`)**, **explicit ABC `score`-locked compositions**, AND **Method ② (`vocal-score-transfer` with `draftLyrics`)**. Target duration MUST match enabled section count / lyric density / score bar budget (`status == "ok"`, `severity == "ok"`); out-of-range durations hard-fail linting (`score -= 25`). In Studio, clicking any built-in 6-section draft lyrics template auto-syncs out-of-range duration (`< 75s` or `> 140s`) to `recommended_duration` (`100–105s`, Undo-supported, leaving `Auto` untouched).
  - **Soft Advisory Tier (`structure_enforced == False`, `severity == "advisory"` on mismatch)**: Applies to **Method ① plain `instrumental` mode without an explicit `score`**. Enforces basic music duration bounds (`12.0 <= duration <= 600.0`, rejecting `music_too_short` / `too_long`) while surfacing non-blocking arrangement density advisories (`severity == "advisory"`, zero lint score deduction and never inflating warning counts) plus 1-click 「同步推荐时长」 & 「套用推荐蓝图」 helpers in Studio. Game Loop Mode (`loop_mode == True`) uses a generous **`30–95s`** window.
  - The blueprint table below serves as a hard fit rubric for Strict-tier compositions (vocal, locked ABC, Method ② with `draftLyrics`) and as a soft pacing/density advisory rubric for Method ① plain instrumentals:

| Mode / Form Archetype | Enabled Sections | Target Duration Window | Blueprint ID |
| --- | --- | --- | --- |
| Film & Cinema SFX (One-Shot / Riser) | 1–2 stages | **1.0 – 10.0 s** | `sfx-oneshot` / `sfx-transition` |
| Ultra-Short Cue / Single-Motif Sketch | 1–2 stages | **15 – 50 s** | `short-clip` |
| Short Clip / Compact Sketch | 3–4 stages | **25 – 65 s** | `short-clip` |
| Game Earworm Loop BGM (`loop_mode=True`, `loop_penalty=1.18`) | 4 stages | **35 – 70 s** (rec. 50 s) | `game-earworm-loop` |
| Full Game BGM / Lo-fi / Jazz / Guofeng / Ambient | 5–6 stages | **55 – 130 s** | `game-bgm-loop` / `cinematic-epic` |
| Anime Rock OP / Dual-Drop EDM | 7–8 stages | **80 – 165 s** | `rock-anime-op` / `edm-club-arc` |
| Full Modern Vocal Pop (2× Chorus + Bridge) | 9–10+ stages | **100 – 220 s** | `modern-pop-full` |

- Hard rejection triggers:
  - Music mode with `duration < 12.0s` (`music_too_short`) or `duration > 600.0s` (`too_long`).
  - **Strict-tier (vocal, explicit ABC `score`-locked, or Method ② `vocal-score-transfer` with `draftLyrics`)** dense layout crammed into an overly short duration (`too_short_for_structure`, `severity == "warning"`, e.g., 10 vocal sections in `30s`).
  - **Strict-tier (vocal, explicit ABC `score`-locked, or Method ② `vocal-score-transfer` with `draftLyrics`)** sparse layout stretched across an excessively long duration (`too_long_for_structure`, `severity == "warning"`, e.g., 2–3 vocal sections in `150s`).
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

### Rule 4 — Film & Cinema SFX Hard Discipline & V7.3/V7.4 Strict Isolation
- Every Film & Cinema SFX preset (`category == "sfx-cinema-film"` or `creation_mode == "sfx"`) MUST enforce strict isolation from V7.3/V7.4 music defaults and `--quality` tiers (preserving Rule 6 broadband acoustics and 10× SFX speed):
  - `creation_mode == "sfx"`
  - `abc == False` across all `6/6` SFX presets (never invoke ABC musical notation on non-musical sound effects)
  - `plan_caption_prompt == True` (`lock_plan_caption == True` so the planner does not invent a song)
  - `sampler == "midpoint"`, `steps == 16` (unaffected by music `--quality` tiers), `loop_penalty == 1.2`, and `hissyfilter == 0` (off — preserves broadband noise, transients, and explosions)
  - `1.0 <= duration <= 10.0` seconds (hard ceiling `10.0s`, minimum `1.0s`)
  - `bpm is None`, `keyscale` empty/`None`, and no singing `lyrics`
- **No Unnegated Melody / Song Words**: SFX prompts MUST NOT include melodic or song-structure terms (`melody`, `melodic`, `chorus`, `verse`, `song`, `ballad`, `chord progression`, `singing`, `vocal`, `drum groove`, `hip-hop beat`, `symphony`, etc.) **unless explicitly negated** (e.g., `no melody`, `no musical melody`, `without melody`, `zero music melody`, `no rhythm loop`).
- **DSP Post-Processing**: Generated SFX assets pass through `process_sfx_audio()` for smart silence trimming (`-45 dBFS` floor), click-free micro-fades (`5 ms` in / `35 ms` out), and `-1.0 dBFS` peak normalization.

---

### Rule 5 — Showcase Catalog SHA-256 + Real `ffprobe` Duration Match
- `examples/showcase/catalog.json` MUST parse cleanly via `parse_library_index()` with unique IDs, valid schema (`acemusic.template-library` v1), complete bilingual metadata, valid `category_key` (mapped to the 8 unified categories), valid `mood_tags`, optional schema-validated original modular `recipe`, and **100% audio audition coverage (`52 / 52` showcase audio records + `81 / 81` preset/variant recipe audio coverage across `93` manifest keys including `12` preserved legacy keys** in `src/tape_deck/preset_audio_manifest.json`, backed by `103` unique SHA-256 MP3 objects in the online library; all 10 V7.2 showcases `55`–`64` and 9 V8.3 Game OST showcases archived at original **320 kbps MP3** with `score_abc`, `stage_markers`, and precomputed 4-dimension `qa`; desktop installers exclude `examples/showcase/audio/` for **0 MB bundled audio**, downloading and SHA-256 caching previews on demand from `slassgear.com`).
- **Every** showcase entry (`52 / 52`) MUST carry a non-null `audio` record (zero silent/audio-less entries allowed):
  1. In source checkout / CI, locally present showcase audio files at `examples/showcase/audio/<filename>` MUST match exact `audio.size` and `audio.sha256` (while remote-only SHA-256 manifest records verify metadata format, digest hex, and `/assets/music/<sha256>.<ext>` path invariants).
  2. When `ffprobe` is available on local showcase files, real decoded audio duration MUST match the declared `duration` within hard tolerance:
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
- **V8.4 Closed-Loop Track QA Guards (`evaluate_track` in `src/tape_deck/qa.py`)**:
  - **ABC Melody Collapse Detection (`analyze_abc_melody_health`)**: Parses `V: Ins` / `V: Vocal` melody notes from `score_abc` to measure `total_notes`, `unique_pitches`, `unique_pitch_classes`, `consecutive_repeat_ratio`, and `max_same_pitch_run`. Monotone / collapsed melodies (e.g., `3` pitch classes and `94%` consecutive repeats across `284` notes) penalize `plan_adherence` and raise an actionable `issues[]` entry.
  - **Genre-Aware Spectral Sub-Bass Bloat Guard (`diagnostics.spectral_bands`)**: Checks `low / mid / high` band ratios against genre expectations (e.g., retro chiptune / lead-forward BGM must not collapse into `> 68%` sub-bass bloat with recessed lead mids), flagging `status: "sub_bass_bloat"` and penalizing `acoustic_profile`.
  - **ONNX Audio-Level Genre & Vocal Audit (`diagnostics.onnx_audit`)**: Runs `onnx-panns` directly on the rendered audio to audit actual heard genres and vocal presence, closing the `lock_plan_caption == True` self-grading loophole where text-vs-text alignment previously scored high even when audio drifted into unintended genres (e.g., dubstep) or hallucinated vocals.
  - **Structured `diagnostics` Contract**: Emits `diagnostics: {abc_melody, spectral_bands, onnx_audit, modal_fit}` while strictly preserving the 4-key `breakdown` and 7-key `metrics` schema for backward compatibility across CLI, JSON benchmarks, and desktop UI.
- **V8.6 3-Domain Pluggable QA Architecture, Chiptune Hardware Purity Gate & Two-Tier Severity**:
  - **Shared Core (`src/tape_deck/qa.py`)**: Evaluates universal container/loudness/clipping/dynamic-range (`audio_fidelity`), BPM/key/meter/duration (`plan_adherence`), universal ABC melody health + **WARNING-only ABC Anti-Monotony diagnostics** (`single_chord_stasis`, `low_bar_diversity`, `excessive_rest_bars`, `copy_paste_2bar_loop`; capped transparent deduction, **NEVER** hard-blocks or forces user edits; exempts `sfx` and `ambient / drone / ritual / skaldic / zen / drumless`; relaxes thresholds under `loop_mode == True`), and emits the unified output contract (`analyzer_domain`, `total_score`, `grade`, `passed`, `breakdown`, `issues`, `warnings`, `fatal_issues`, `remediations`).
  - **Domain 1 — `StandardMusicAnalyzer` (`analyzer_domain = "standard_music"`)**: Uses ONNX PANNs as a positive instrument/vocal/genre detector (`0.992 F1`), 3-band spectral profile, natural stereo-width evaluation, and ABC anti-monotony `WARNING` diagnostics — zero regressions on regular music.
  - **Domain 2 — `ChiptuneHardwareAnalyzer` (`analyzer_domain = "chiptune_hardware"`, `src/tape_deck/qa_chiptune.py`)**:
    - **Sub-Profiles**: Distinguishes strict pure hardware (`nes-2a03-pure`, `gameboy-dmg-pure`) from modern hybrid chip (`retro-chip-hybrid` for `01`–`04` defaults and `70@hd-stereo`).
    - **4-D DSP Physical Fingerprint Gate (strict pure-chip)**: `20–75 Hz <= 5.0%`, `35–95 Hz <= 8.0%`, low-band `kick_spike <= 0.170`, and hardware mono `side/mid <= 0.050` (fixing the previous `stereo_wide=True` mono-penalty bug on authentic mono chip tracks).
    - **5th Sensor — LFSR Noise Snare/Hi-Hat Presence (`3–10 kHz` `sfm_burst` Wiener flatness & `hi_spike`)**: Real 1990 NES hardware scores `sfm_burst = 0.336–0.393`, `0-drum` tracks drop to `0.047–0.060`, and buried/missing snare tracks fall `< 0.20` — solving BOTH ONNX PANNs' `0.000` blindness to 8-bit LFSR snare/hi-hat AND `audio_tagger.py`'s false-positive hallucination of `"crisp 8-bit noise-channel drums"` on drumless chip tracks.
    - **Negative Modern-Instrument Contamination Guard (ONNX)**: Penalizes modern acoustic/electric instrument bleed (`Electric guitar`, `Acoustic drum kit`, `Drum machine`, `Piano`), paired with pre-GPU static Prompt Lint on strict pure-chip presets.
  - **Domain 3 — `FilmSfxAnalyzer` (`analyzer_domain = "film_sfx"`)**: Preserves Rule 4 strict isolation (no BPM, key, or ABC).
  - **Two-Tier Severity Enforcement**:
    - **Hard-Veto Ceiling (`fatal_issues` non-empty)**: Triggered ONLY by true hard defects (empty / 1-note / chug ABC collapse, or severe modern-kick / stereo-widening / modern-instrument bleed on a strict pure-chip recipe) → forces `passed = False`, `total_score <= 79.9`, and `grade` capped at `C`.
    - **Advisory Warnings (`warnings` non-empty, `fatal_issues` empty)**: Covers ABC anti-monotony (`single_chord_stasis`, `low_bar_diversity`, `excessive_rest_bars`, `copy_paste_2bar_loop`) and missing LFSR snare/hi-hat presence — applies a capped transparent score deduction and amber UI notice, **NEVER** hard-blocking generation or promotion.

---

### Rule 7 — Mandatory Scoring & Evaluation for Every Capability Update
- **Every** newly added or updated capability (including control parameters, style reverse-engineering, retake/continuation, audio-to-ABC cover, DSP chains, presets, or showcase templates) MUST undergo explicit objective scoring before sign-off:
  1. **Define or reuse a transparent 100-point rubric** (for audio/presets: Rule 6 `evaluate_track` / `evaluate_sfx_track`, threshold `>= 90.0`; for new control/analysis axes such as Style Reverse extraction & audio-to-audio fidelity, Retake seam continuity, or Cover melody adherence: explicit multi-axis 100-point rubric with concrete measured acoustic/plan evidence).
  2. **Record the score and measured evidence in `docs/QA_REPORT.md`** (appending or updating the corresponding control-axis row or preset/case row with date and actual numbers — never ship an unscored capability).
  3. **Lock regressions into automated tests** (`tests/`) so future changes cannot silently degrade the scored capability.

---

### Rule 8 — Built-In CPU Instrument Recognition, Mandatory ONNX Contract & 12-TET Modal Style Reverse QA Gate (`100 pts`, CPU-Only)
- **V8.4 Mandatory CPU ONNX Contract (`src/tape_deck/audio_tagger.py` & `src/tape_deck/style_reverse.py`)**:
  - Style Reverse MUST execute on the real local CPU neural engine **`onnx-panns` (PANNs MobileNetV2 ONNX ~20 MB)** by default—silent degradation to DSP heuristics is forbidden.
  - **`ensure_local_audio_tagger(models_dir, auto_install=True)`** verifies `onnxruntime`, `numpy`, and `panns_mnv2.onnx`, downloading the ~20 MB ONNX model on demand if missing. **`tape-deck deploy`** invokes `ensure_local_audio_tagger(..., auto_install=True)` automatically during environment setup.
  - **`OnnxTaggerRequiredError`** is raised whenever ONNX runtime or model weights are unavailable and fallback has not been explicitly opted into.
  - **Explicit Fallback Opt-In (`--allow-fallback`)**: `tape-deck reverse --allow-fallback` and `tape-deck qa check-reverse --allow-fallback` explicitly allow the zero-dependency `builtin-acoustic` DSP fallback for offline/smoke environments.
- **V8.4 12-TET Parabolic Peak-Interpolated Chromagram & 19-Scale Modal/Spectral Fitter (`analyze_modal_scale_profile`, `_build_spectral_profile`)**:
  - Replaces raw FFT bin accumulation with parabolic peak-interpolated 12-TET chromagram estimation (eliminating Hann-window shoulder leakage across adjacent semitones, lifting Rule 8 exact-key accuracy from **`6/13 → 9/13`**).
  - Fits all **`19` catalog scales** (diatonic, harmonic/melodic minor, ethnic pentatonic, Japanese Hirajōshi/Miyako-bushi/Ryukyu, Chinese Gong/Shang/Jue/Zhi/Yu, Nordic/Ukrainian Dorian, Maqam Hijaz, JRPG Royal Road) and outputs structured `modal_profile` (`primary_mode`, `secondary_mode`, `in_scale_pct`, `lift_pct`, `characteristic_intervals`, `intervals_pct`) and `spectral_profile` (`low_pct`, `mid_pct`, `high_pct`, `balance_label`, `mono_hardware`, `stereo_width`, `onset_density_hz`).
- The default Priority #1 local CPU engine (`local-tagger`: **PANNs MobileNetV2 ONNX ~20 MB** 5-window batched inference with verified AudioSet-527 class indices + Layer-1 MIR, with explicit `--allow-fallback` zero-dependency `builtin-acoustic` DSP fallback) MUST pass the **14-track multi-genre ground-truth benchmark** (`src/tape_deck/qa_reverse.py`, covering 8-bit chiptune, lo-fi, cyberpunk synthwave, cinematic orchestral, café jazz, Chinese guofeng, acoustic folk, deep space ambient, English vocal synth-pop, 80s outrun synthwave, Tokyo CityPop v2, retro groove funk, Mandarin vocal guofeng, and Film SFX):
  - **Axis A — Instrument Family Recognition & Vocal Guard (`35 pts`)**: `35 × F1` across canonical instrument families (`chip`, `piano`, `guitar`, `bass`, `drums`, `brass`, `sax`, `strings`, `woodwind`, `plucked-folk`, `synth`, `mallet`), minus **`6 pts` per forbidden cross-genre false positive** (e.g., `chip` in jazz/guofeng, `sax` in guofeng, `woodwind` in synthwave), plus neural vocal accuracy check (`-4 pts` on missed vocal or false vocal trigger when `onnx-panns` is active).
  - **Axis B — Acoustic Anchor Accuracy (`25 pts`)**: BPM accuracy (`13 pts`: `<= 4 BPM` full credit, `<= 8 BPM` `11 pts`, clean `0.5×/2×` octave `9.5 pts`) + Key/Scale accuracy (`12 pts`: exact key `12`, relative major/minor `10`, same scale mode `9.5`).
  - **Axis C — Fine-Grained Style & Genre Discrimination (`20 pts`)**: Exact expected preset/style Top-1 (`20 pts`), Top-3 (`14–15 pts`), category-only (`12 pts`), miss (`0 pts`).
  - **Axis D — Reversed Prompt Quality & Heard Instrument Coverage (`20 pts`)**: Zero-GPU `lint_prompt_and_recipe` compliance (`10 pts`) + fraction of ground-truth expected instrument families explicitly synthesized into `prompt_en` (`10 pts`).
- **Admission Thresholds**:
  - **Mandatory Neural ONNX Gate (`qa check-reverse --require-onnx`, Linux + Windows CI)**: 14-track average **`>= 88.0 / 100`**, per-track minimum **`>= 75.0`**, total forbidden false positives **`<= 1`**.
  - **Explicit Zero-Dependency Fallback Smoke (`qa check-reverse --allow-fallback`, Linux + Windows CI)**: 14-track average **`>= 80.0 / 100`**, total forbidden false positives **`<= 2`**.
- **Closed-Loop GPU Sign-Off (when upgrading reverse synthesis)**: Re-generate representative contrasting genres purely from `onnx-tagger+mir` output on GPU and verify: (1) Rule 6 audio score **`>= 90.0` (S/A)**, (2) Audio-to-Audio Reverse Fidelity **`>= 85.0`**, and (3) **Neural Instrument Survival Rate** (re-tagging the generated clone via `onnx-panns` confirms the heard reference instruments & genre signatures survive in the rendered output).
- **V8.3 0-VRAM CPU Vocal Style Reverse Extension (`classify_vocal_profile`)**: Evaluates **`13` AudioSet-527 vocal classes** (`10` primary musical vocal classes at `>= 0.16` threshold + `3` secondary delivery modifiers `screaming/whispering/humming` at `>= 0.35` solo threshold to block instrumental cymbal/guitar false positives) fused with Layer-1 MIR (`stereo_width`, `spectral_centroid_hz`, `rms_dbfs`, `crest_factor_db`) to output structured `ensemble` (`choir | female-solo | male-solo | child-treble | rap-spoken | solo-vocal`), `delivery` (`liturgical-chant | operatic-ethereal | gritty-shout-folk | intimate-breathy | wordless-vocalise | rap-flow | soul-pop-lead`), `space` (`wet-cathedral | dry-upfront | studio-balanced`), and bilingual prompt phrases without breaking Rule 8 regression thresholds.

---

### Rule 9 — V7.2/V7.3 Dual Instrumental Form Invariants, Draft Lyrics Templates & `Vocal → Ins` Score-Only Transfer (`100 / 100`)
- Enforces both V7.2 proven instrumental form architectures and ABC score/bar-tick integrity across all **`75` non-SFX music recipes** (`61` top-level music presets + `14` inline music sub-variants; executed automatically as Check 6 inside `qa check-static` and standalone via `./tape-deck qa check-sections`):
  1. **Method ① (`organic-arc`, default) + Game Loop Mode (`loop_mode=True`, `loop_penalty=1.18`)**:
     - Per-stage instrumentation and cues MUST compile into natural bilingual `arrangement_arc` prose without forcing rigid mechanical cuts, while preserving seamless loop-ability in `game-earworm-loop` and loop-enabled presets (`57`–`63`, `64`–`65`, `67`–`73`, including V7.3 locked 8-bit chiptune loops `61`–`63`, V8.3/V8.4 locked-caption Game OST loops `70` & `73`, and V8.5 KAGE sub-variants `70@boss-phrygian` & `70@hd-stereo`).
     - Instrumental `customCue` sanitization MUST prevent newline, bracket, or control-token leakage (`</think>`, `<|00001|>`) into lyrics or prompts (`custom_cue_zxx_safe == True`).
  2. **Method ② (`vocal-score-transfer`, 6-Section Guaranteed) & Score-Only Contract**:
     - Uses `acemusic v0.4.1` native **Score-Only** generation (`compose_score_only(music=False, abc=True)`) to draft a full 6-section vocal ABC score without wasting audio render time (optional `keep_vocal_reference=True` renders Step 1 audio for same-timestamp A/B comparison), followed by deterministic `transfer_vocal_to_ins()` and a single pure-instrumental render.
     - Deterministic `transfer_vocal_to_ins()` round-trip contract MUST verify `moved > 0`, chord symbols preserved (`chords_kept >= 4` on the contract fixture), and zero residual vocal melody (`has_vocal_melody(post_abc) == False`).
  3. **`DRAFT_LYRICS_TEMPLATES` Structural Gate (`4` Built-In 6-Section Templates)**:
     - All `4` curated draft lyrics templates (`guofeng-battle-6`, `guofeng-wuxia-6`, `synthpop-modern-6`, `epic-adventure-6` in `src/tape_deck/catalog_v72.py`) MUST contain **`>= 5`** explicit bracket section headers, **`>= 4`** singable lyric lines, and **zero** forbidden shorthand tags (`[Chorus x2]`, etc.).
  4. **ABC Bar-Tick & Motif Skeleton Integrity**:
     - Across all `75` music recipes (`75/75`, `min 100.0`), generated ABC skeletons MUST preserve exact section counts, native ACE-Music 6-token section vocabulary (`% intro/% verse/% pre-chorus/% chorus/% interlude/% outro`), exact bar ticks across `3/4`, `4/4`, and `6/8` meters, non-empty pitched melody in `V: Ins` (blocking `C1_chord_only` empty-rest regression), score-locked duration fit, and valid `abc_prefix` retake slicing at every boundary.

---

### Rule 10 — Real-Time Per-Track Quantitative QA Scorecard & Showcase QA Contract
- Every rendered track in Tape Deck and every newly promoted showcase audio track is evaluated on CPU (`< 1s`, zero GPU) via `evaluate_track_record_qa()` (`src/tape_deck/qa.py`):
  1. **100-Point 4-Dimension Rubric + V8.4 Closed-Loop `diagnostics`**:
     - **Music Tracks** (strictly preserves the 4-key `breakdown` & 7-key `metrics` contract while appending V8.4 `diagnostics: {abc_melody, spectral_bands, onnx_audit, modal_fit}`):
       - `plan_adherence` (**`30 pts`**): BPM, key/scale, meter, duration, mode adherence against the YAML plan, plus **V8.4 `analyze_abc_melody_health()` collapse guard** (deducts when `score_abc` collapses to monotone / `<= 3` pitch classes / extreme consecutive repeats).
       - `audio_fidelity` (**`25 pts`**): sample rate (`>= 44.1 kHz`), stereo hygiene, clipping ratio `< 0.2%`, DC offset, silence dropout check.
       - `semantic_alignment` (**`25 pts`**): caption/plan instrument & style alignment + target scale chroma energy + **V8.4 ONNX audio-level genre/vocal audit (`diagnostics.onnx_audit`)**, closing the `lock_plan_caption` self-grading loophole.
       - `acoustic_profile` (**`20 pts`**): RMS dBFS window, crest factor, stereo width, onset density, spectral centroid fit, plus **V8.4 genre-aware spectral sub-bass bloat guard (`diagnostics.spectral_bands`)**.
     - **Film & Cinema SFX Tracks**:
       - `duration_envelope` (**`25 pts`**) + `loudness_peak` (**`25 pts`**) + `silence_trim` (**`25 pts`**) + `non_melodic_purity` (**`25 pts`**) = `100 pts`.
       - **SFX Promotion / Admission Pass Threshold**: **`>= 90.0`** (Grade `S` / `A`, matching Rule 6).
  2. **Grades, Two-Tier Severity & Actionable Remediation (`issues[]` / `warnings[]` / `fatal_issues[]` / `remediations[]`)**:
     - **Grade `S`**: `>= 95.0`
     - **Grade `A`**: `>= 90.0` (admission pass threshold for music & SFX)
     - **Grade `B`**: `>= 85.0` (advisory — review `issues[]` / `warnings[]` for targeted Retake / Section Replace / Score Edit)
     - **Grade `C`**: `< 85.0` (below quality target — iterate via Retake / Section Replace / Score Edit; also enforced as hard cap `total_score <= 79.9` / `passed = False` whenever `fatal_issues[]` is non-empty)
     - Every scorecard MUST output `analyzer_domain` (`"standard_music" | "chiptune_hardware" | "film_sfx"`), normalized `breakdown`, acoustic `metrics`, `diagnostics` (for music/chiptune tracks), Two-Tier `warnings[]` (non-blocking amber notices such as ABC anti-monotony or missing LFSR snare/hi-hat) vs `fatal_issues[]` (hard-veto defects), and actionable `issues[]` / `remediations[]` displayed directly inside `TrackTimelineView` to guide Retake, Section Replace, Score Edit, or 1-click NES hardware waveform rendering.
  3. **Automatic Post-Render Execution, On-Demand RPC & True 5-Channel NES 2A03 Hardware Synth (`src/tape_deck/nes_synth.py`)**:
     - Executed automatically on CPU after every `generate`, `retake`, `replace`, `rerender`, `saveMix`, and `renderNesHardware` completion, and exposed on-demand via the `track.evaluateQa` desktop RPC. Must fail soft (`null`) on missing/unreadable files without blocking playback.
     - **Deterministic 5-Channel NES 2A03 Hardware Waveform Synthesizer (`src/tape_deck/nes_synth.py`)**: Zero-VRAM CPU renderer (`< 1s` for a 55s track) converting ACE-composed or user-edited ABC scores directly into 100% pure NES 2A03 waveforms (`Pulse 1` lead, `Pulse 2` arpeggio/harmony, `4-bit 16-step quantized Triangle Bass` in authentic `98–196 Hz` register matching real 1990 NES `~55–65%` `95–250 Hz` energy, `15-bit LFSR Noise` snare/16th hi-hats/metallic ticks, and `1-bit DMC/DPCM` delta-modulated chip kick `360→92 Hz`, snare, and bar-4/8 tom fills), supporting 3 switchable drum modes (`full_5ch_dpcm` / `lfsr_only` / `none`) via CLI (`tape-deck nes-render`) and Desktop UI 1-click re-render (`track.renderNesHardware`).
  4. **Precomputed Showcase QA Requirement**:
     - All 10 V7.2 showcase audio entries (`55`–`64`, original **320 kbps MP3**) and any newly promoted showcase tracks MUST include precomputed 4-dimension `qa` scorecards (alongside `score_abc` and `stage_markers`) in `examples/showcase/catalog.json`, passing **`>= 90.0` (S/A)**.

---

## 2. Enforceable CLI Commands

Tape Deck provides five first-class QA Gate subcommands under `./tape-deck qa` (or `PYTHONPATH=src python3 -m tape_deck.cli qa`):

### 1. Zero-GPU Static Hard Gate (CI Mandatory)
Runs all 6 static admission checks (Tier-1 100/100 audit across `67` top-level presets + `14` inline variants = `81` recipes, all `81` recipe lyrics/SFX/structure rules & `81/81` SHA-256 audio manifest coverage [`93` manifest keys], `52`-entry showcase SHA-256 + `ffprobe` duration match, knowledge & QA spec integrity, default prompt lint sweep across all `81` recipes [`min 100.0`], and Rule 9 across all `75` music recipes + `4` `DRAFT_LYRICS_TEMPLATES` + `transfer_vocal_to_ins()` round-trip):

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
Runs the 14-track multi-genre ground-truth benchmark against the mandatory Priority #1 `local-tagger` engine (`onnx-panns+mir` PANNs MobileNetV2 ONNX ~20 MB, or explicit `--allow-fallback` `builtin-acoustic+mir` smoke):

```bash
./tape-deck qa check-reverse --require-onnx
./tape-deck qa check-reverse --allow-fallback
./tape-deck qa check-reverse --require-onnx --json
```

Exit code: `0` on **PASS** (`>= 88.0` ONNX / `>= 80.0` fallback), `1` on **FAIL**. Passing `--require-onnx` guarantees every music benchmark track executes on real `onnx-panns` inference (fails with exit code `1` if `onnxruntime`, `numpy`, or `panns_mnv2.onnx` is missing); `--allow-fallback` explicitly opts into zero-dependency DSP smoke mode.

### 5. Section Structure Restoration & V7.2/V7.3 Dual-Form Gate (Rule 9 · Zero-GPU + Optional Real Audio)
Verifies 1:1 multi-section ABC motif skeleton restoration across all **75 music recipes** (`61` top-level music presets + `14` inline music sub-variants: exact section count, ACE-Music 6-token native vocabulary `% intro/% verse/% pre-chorus/% chorus/% interlude/% outro`, exact bar ticks, non-empty pitched melody in `V: Ins` blocking `C1_chord_only` empty-rest regression, score-locked duration fit, valid `abc_prefix` retake slicing at every boundary, and instrumental `customCue` `zxx` safety), plus V7.2 `DRAFT_LYRICS_TEMPLATES` (`4` templates) and `transfer_vocal_to_ins()` round-trip contract. Also enforced automatically as Check 6 inside `qa check-static`:

```bash
./tape-deck qa check-sections
./tape-deck qa check-sections --score-file outputs/wuxia.abc --expected-sections 6 --duration 90 --bpm 118 --audio outputs/wuxia.mp3
```

Exit code: `0` on **PASS** (`100/100` across all 75 music recipes + V7.2 contracts, or `>= 90` with 0 issues on a single score/audio), `1` on **FAIL**.

---

## 3. CI Enforcement & Contributor Promotion Workflow

1. **Automated CI Gate**: Both `verify-linux` and `verify-windows` in `.github/workflows/ci.yml` execute `qa check-static` (Rules 1–5 + **Rule 9** across all **75 music recipes** / **81 total recipes** [`67` top-level archetype presets + `14` inline sub-variants across `9` families + `12` `PRESET_ID_ALIASES`] + `4` `DRAFT_LYRICS_TEMPLATES` + `transfer_vocal_to_ins()` round-trip + **52 verified audio showcases**) AND **dual Rule 8 checks on both Linux and Windows**: (a) real CPU ONNX `qa check-reverse --require-onnx` in an isolated venv with cached `panns_mnv2.onnx`, AND (b) zero-dependency fallback smoke `qa check-reverse --allow-fallback` on every push and Pull Request. Any failure blocks merge.
2. **Adding a New Preset or Template**:
   - Author bilingual (`en` + `zh-CN`) copy, valid `icon`, ensemble mapping, and matching `sections`/`duration`.
   - Run `./tape-deck qa check-prompt ...` on the compiled prompt & lyrics.
   - Run `./tape-deck qa check-case --id <new-id> --generate` on GPU and verify **`>= 90.0` (S/A)**.
3. **Promoting a Showcase Audio File**:
   - Place the verified audio file (original **320 kbps MP3** recommended for showcase archival) in `examples/showcase/audio/`, update exact `size`, `sha256`, `duration`, `duration_seconds`, `plan`, `score_abc`, `stage_markers`, and precomputed 4-dimension `qa` (Rule 10, `>= 90.0`) in `examples/showcase/catalog.json`, and bump `revision`.
   - Run `./tape-deck qa check-static` and `./tape-deck qa check-case --id <showcase-id>` to confirm 100% PASS.
4. **Adding or Updating Any Capability (Rule 7)**:
   - Run objective 100-point scoring on real or controlled benchmark inputs, record the score + evidence in `docs/QA_REPORT.md` and `docs/qa_benchmark_summary.json`, and add automated regression tests before marking the capability complete.
