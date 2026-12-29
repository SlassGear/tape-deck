"""Hard-Spec QA Admission Gate for Tape Deck (zero-GPU static & prompt linter + single-case evaluator)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any

from .catalog import parse_library_index, sha256_file
from .client import AceMusicManager, windows_no_window_kwargs
from .musician import (
    MOOD_COLOR_IDS,
    MUSICIAN_CATEGORIES,
    MUSICIAN_PRESETS,
    PRESET_AUDIO_MANIFEST,
    PRESET_BY_ID,
    PRESET_ID_ALIASES,
    analyze_structure_duration_fit,
    compile_musician_recipe,
    iter_all_preset_variants,
    preset_to_modular,
)
from .qa import analyze_abc_melody_health, audit_music_options_catalog, evaluate_track
from .qa_chiptune import infer_purity_profile, lint_purity_prompt
from .sfx import evaluate_sfx_track, process_sfx_audio

REQUIRED_KNOWLEDGE_FILES: tuple[str, ...] = (
    "docs/QA_SPEC.md",
    "docs/knowledge/README.md",
    "docs/knowledge/01_ACE_MUSIC_V1_FLASH_OFFICIAL_GUIDE.md",
    "docs/knowledge/02_MUSIC_THEORY_AND_ARRANGEMENT.md",
    "docs/knowledge/03_BEGINNER_VS_PRO_UX_AND_USER_STORIES.md",
    "docs/knowledge/04_SOURCES_AND_CITATIONS.md",
    "docs/knowledge/05_AUDIO_ANALYSIS_MODELS_AND_TOOLS.md",
    "docs/knowledge/08_INSTRUMENTAL_STRUCTURE_AND_UPSTREAM_V041_AUDIT.md",
    "docs/knowledge/09_GAME_OST_AND_VOCAL_REVERSE_GUIDE.md",
)

NATIVE_ABC_SECTION_MARKERS: frozenset[str] = frozenset(
    {"intro", "verse", "pre-chorus", "chorus", "interlude", "outro"}
)
_ABC_BARLINE_END_RE = re.compile(r"\|(?:\||\]|:)?|:\|")
_ABC_NOTE_OR_REST_RE = re.compile(r"[A-Ga-gzZ]")
_ABC_PITCH_NOTE_RE = re.compile(r"[A-Ga-g]")

_SECTION_HEADER_RE = re.compile(r"^\s*\[([^\]]+)\]\s*$")
_SHORTHAND_TAG_RE = re.compile(
    r"(?:^|[\s(\[-])(?:"
    r"[x×]\s*\d+|"
    r"\d+\s*[x×]|"
    r"repeat\s+(?:chorus|verse|bridge|hook|pre-chorus|refrain|intro|outro)"
    r")(?=$|[\s)\]-])",
    re.IGNORECASE,
)

_MUSIC_NEG_TOKEN = (
    r"(?:any|background|musical|music|song|songs|rhythm|rhythmic|melodic|melody|melodies|"
    r"beat|beats|loop|loops|chorus|verse|groove|vocals?|vocalist|singing|sung|ballad|"
    r"catchy|hook|chords?|progression|drum|drums|hip-hop|symphony|lullaby)"
)
_NEGATED_EN_MUSIC_RE = re.compile(
    rf"(?:"
    rf"\b(?:no|zero|without|avoid|free\s+of)\s+{_MUSIC_NEG_TOKEN}"
    rf"(?:(?:\s*,\s*(?:(?:or|and)\s+)?|\s+(?:or|and)\s+|\s+){_MUSIC_NEG_TOKEN})*\b|"
    rf"\bnon[-\s]?{_MUSIC_NEG_TOKEN}"
    rf"(?:(?:\s*,\s*(?:(?:or|and)\s+)?|\s+(?:or|and)\s+|\s+){_MUSIC_NEG_TOKEN})*\b|"
    rf"\b{_MUSIC_NEG_TOKEN}[-\s]+free\b"
    rf")",
    re.IGNORECASE,
)
_ZH_MUSIC_NEG_TERM = r"(?:音乐|旋律|歌曲|鼓点|节拍|人声演唱|人声|合唱|副歌|主歌|摇篮曲|交响曲)"
_NEGATED_ZH_MUSIC_RE = re.compile(
    rf"(?:无|不含|没有|剥离|去除|禁止|非)[^\n，。；,;]*?{_ZH_MUSIC_NEG_TERM}"
    rf"(?:(?:[、/与和及或]|以及|或)*{_ZH_MUSIC_NEG_TERM})*"
)
_SFX_FORBIDDEN_MELODIC_RE = re.compile(
    r"\b(?:melody|melodies|melodic|chorus|verse|ballad|song|songs|singing|vocals?|vocalist|"
    r"catchy\s+hook|chord\s+progression|symphony|lullaby|hip-hop\s+beat|drum\s+groove)\b|"
    r"(?:旋律|歌曲|副歌|主歌|人声演唱|合唱|摇篮曲|交响曲)",
    re.IGNORECASE,
)

_CONCRETE_SONIC_CUE_RE = re.compile(
    r"(?:"
    r"\b(?:piano|guitar|synth|synthesizer|violin|cello|strings|brass|horn|flute|dizi|xiao|erhu|guzheng|pipa|"
    r"guqin|yangqin|tanggu|suona|woodblock|ruan|shakuhachi|koto|shamisen|sanshin|shinobue|tagelharpa|lyre|kravik|bukkehorn|"
    r"lur|nyckelharpa|hardanger|fiddle|uilleann|pipes|whistle|bouzouki|bodhran|oud|ney|darbuka|qanun|"
    r"bass|sub-bass|drums?|percussion|snare|kick|hi-hat|timpani|taiko|rhodes|organ|harp|"
    r"marimba|celesta|trumpet|saxophone|chiptune|8-bit|16-bit|nes|snes|lofi|lo-fi|chillhop|jazz|bossa|"
    r"orchestral|orchestra|symphonic|cinematic|ambient|electronic|house|synthwave|cyberpunk|rock|punk|pop|"
    r"ballad|folk|acoustic|guofeng|nordic|viking|skaldic|celtic|hijaz|hirajoshi|ryukyu|vaporwave|soul|r&b|"
    r"vocal|vocals|choir|reverb|delay|tape|vinyl|analog|"
    r"arpeggio|arpeggios|ostinato|pad|pads|boom|braam|riser|whoosh|impact|explosion|blast|foley|sfx|"
    r"sound\s+effect|thud|rumble|sweep|surge|glitch|drone|chime|chimes|bell|bells|instrumental)\b|"
    r"(?:钢琴|吉他|合成器|提琴|弦乐|铜管|圆号|竹笛|洞箫|二胡|古筝|琵琶|古琴|扬琴|堂鼓|唢呐|木鱼|尺八|三味线|三线|日本筝|"
    r"弓弦琴|里拉琴|羊角号|风笛|哨笛|乌德琴|奈伊笛|手鼓|贝斯|低音|鼓|打击乐|"
    r"爵士|交响|管弦|流行|摇滚|民谣|国风|古风|北欧|维京|凯尔特|丝路|电子|氛围|芯片|复古|人声|混响|磁带|黑胶|音效|重击|"
    r"推升|爆破|风声|撞击|拟音|纯音乐)"
    r")",
    re.IGNORECASE,
)

_CONTRADICTION_PAIRS: tuple[tuple[str, re.Pattern[str], re.Pattern[str]], ...] = (
    (
        "drumless vs heavy/active drums",
        re.compile(r"\b(?:drumless|no\s+drums?|without\s+drums?)\b|无鼓", re.IGNORECASE),
        re.compile(
            r"\b(?:heavy\s+drum\s+kit|heavy\s+drums?|punchy\s+snare|driving\s+.*drums?|"
            r"rock\s+drums?|pop\s+drum\s+kit|boom-bap\s+drums?|gated-reverb\s+80s\s+drums?|"
            r"four-on-the-floor|kick\s+drum|snare\s+rolls?|8-bit\s+drums?|acoustic\s+drums?|drum\s+kit)\b|实鼓",
            re.IGNORECASE,
        ),
    ),
    (
        "dry console chip vs cavernous cathedral reverb",
        re.compile(r"\b(?:authentic\s+dry\s+console\s+chip|dry\s+console\s+chip)\b", re.IGNORECASE),
        re.compile(r"\b(?:cavernous\s+cathedral|cathedral\s+hall\s+reverb)\b", re.IGNORECASE),
    ),
    (
        "instrumental-only vs lead vocal",
        re.compile(r"\b(?:no\s+vocals?|without\s+vocals?|pure\s+instrumental)\b", re.IGNORECASE),
        re.compile(r"\b(?:lead\s+vocals?|female\s+lead\s+vocal|male\s+lead\s+vocal|singing\s+vocals?)\b", re.IGNORECASE),
    ),
)

_ACOUSTIC_FOLK_CONTEXT_RE = re.compile(
    r"\b(?:acoustic|folk|orchestral|orchestra|symphon\w*|guofeng|slavic|pagan|celtic|nordic|chamber|traditional)\b",
    re.IGNORECASE,
)
_NEGATIVE_ELECTRONIC_TRAP_RE = re.compile(
    r"\b(?:zero|no|without)\s+(?:(?:electronic|edm|techno|dubstep)\s*(?:synths?|beats?|music)?|synths?)\b",
    re.IGNORECASE,
)
_PURE_RETRO_HARDWARE_RE = re.compile(
    r"\b(?:nes\s*2a03|famicom|game\s*boy\s*dmg|authentic\s+(?:locked\s+)?dry\s+nes)\b",
    re.IGNORECASE,
)
_RETRO_MODERN_DRIFT_RE = re.compile(
    r"\b(?:dubstep|cyberpunk|cyber-ninja|neon|duty-cycle\s+sweeps)\b",
    re.IGNORECASE,
)

_HTTPS_URL_RE = re.compile(r"https://[A-Za-z0-9][A-Za-z0-9.-]+\.[A-Za-z]{2,}[^\s)`'\"]*")
_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
_EN_WORD_RE = re.compile(r"[a-zA-Z0-9]+(?:[-'][a-zA-Z0-9]+)*")


def resolve_qa_root(hint: Path | None = None) -> Path:
    """Resolve the repository root containing examples/showcase/catalog.json or docs/QA_SPEC.md."""
    candidates: list[Path] = []
    for raw in (hint, Path.cwd(), Path(__file__).resolve().parents[2]):
        if raw is None:
            continue
        cand = Path(raw).expanduser().resolve()
        if cand not in candidates:
            candidates.append(cand)
    for cand in candidates:
        if (cand / "examples" / "showcase" / "catalog.json").is_file() or (
            cand / "docs" / "QA_SPEC.md"
        ).is_file():
            return cand
    if hint is not None:
        return Path(hint).expanduser().resolve()
    return Path(__file__).resolve().parents[2]


def _parse_lyrics_sections(lyrics: str) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """Parse bracketed section tags, non-tag lyric lines, and any forbidden shorthand tags."""
    stages: list[dict[str, Any]] = []
    lyric_lines: list[str] = []
    shorthand_hits: list[str] = []
    current: dict[str, Any] | None = None

    for raw_line in (lyrics or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m = _SECTION_HEADER_RE.match(line)
        if m:
            header_body = m.group(1).strip()
            if _SHORTHAND_TAG_RE.search(header_body):
                shorthand_hits.append(f"[{header_body}]")
            if " - " in header_body:
                tag, cue = header_body.split(" - ", 1)
            else:
                tag, cue = header_body, ""
            current = {"tag": tag.strip(), "cue": cue.strip(), "lyrics": "", "enabled": True}
            stages.append(current)
        else:
            lyric_lines.append(line)
            if current is not None:
                current["lyrics"] = (current["lyrics"] + "\n" + line).strip()

    return stages, lyric_lines, shorthand_hits


def _probe_audio_duration(audio_path: Path) -> float | None:
    """Return real decoded duration in seconds via ffprobe, with stdlib wave fallback for .wav files."""
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        try:
            proc = subprocess.run(
                [
                    ffprobe,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(audio_path),
                ],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
                **windows_no_window_kwargs(force=True),
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return float(proc.stdout.strip().splitlines()[0])
        except Exception:
            pass
    if audio_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(audio_path), "rb") as wf:
                fr = wf.getframerate()
                if fr > 0:
                    return wf.getnframes() / float(fr)
        except Exception:
            return None
    return None


def lint_prompt_and_recipe(
    prompt: str,
    *,
    lyrics: str = "",
    duration: float | None = None,
    creation_mode: str = "instrumental",
    bpm: int | None = None,
    keyscale: str | None = None,
    timesignature: int | str | None = None,
    score_abc: str = "",
    purity_profile: str | None = None,
) -> dict[str, Any]:
    """Zero-GPU fast hard-spec linter for prompts, lyrics, mode, duration, BPM, and contradictions."""
    score = 100.0
    issues: list[str] = []
    warnings: list[str] = []
    suggestions: list[str] = []

    raw_prompt = (prompt or "").strip()
    mode = (creation_mode or "instrumental").strip().lower()
    if mode not in ("instrumental", "vocal", "sfx"):
        warnings.append(f"Unknown creation_mode '{creation_mode}'; defaulting to 'instrumental'.")
        mode = "instrumental"

    en_words = _EN_WORD_RE.findall(raw_prompt)
    cjk_chars = _CJK_CHAR_RE.findall(raw_prompt)
    effective_words = len(en_words) + (len(cjk_chars) + 1) // 2
    effective_len = len(raw_prompt) + sum(1 for c in raw_prompt if "\u4e00" <= c <= "\u9fff")

    # 1. Prompt substance & sonic cues
    if not raw_prompt:
        issues.append("Prompt is empty; provide concrete genre, instruments, mood, and production cues.")
        score -= 50.0
    elif effective_len < 16 or effective_words < 4:
        issues.append(
            f"Prompt is too vague ({effective_words} words / {len(raw_prompt)} chars; minimum 4 words and 16 effective chars)."
        )
        suggestions.append("Specify genre/style, lead & rhythm instruments, mood, and room/mixing character.")
        score -= 30.0
    elif not _CONCRETE_SONIC_CUE_RE.search(raw_prompt):
        warnings.append("Prompt lacks concrete sonic, instrument, genre, or acoustic production cues.")
        suggestions.append("Add explicit instruments (e.g., felt piano, NES square wave, strings) or SFX sound source.")
        score -= 10.0

    # 2. Parse lyrics / sections and check shorthand repetition
    stages, lyric_lines, shorthand_hits = _parse_lyrics_sections(lyrics)
    if shorthand_hits:
        issues.append(
            f"Lyrics contain forbidden shorthand section repetition tags ({', '.join(shorthand_hits)}); "
            "write out every repeated section explicitly instead of '[Chorus x2]'."
        )
        suggestions.append("Expand repeated choruses/verses verbatim as [Chorus 1], [Chorus 2], [Final Chorus].")
        score -= 25.0

    # Line density metrics
    cjk_line_lens = [len(_CJK_CHAR_RE.findall(ln)) for ln in lyric_lines if _CJK_CHAR_RE.search(ln)]
    en_line_lens = [len(_EN_WORD_RE.findall(ln)) for ln in lyric_lines if not _CJK_CHAR_RE.search(ln)]
    avg_cjk = round(sum(cjk_line_lens) / len(cjk_line_lens), 1) if cjk_line_lens else 0.0
    avg_en = round(sum(en_line_lens) / len(en_line_lens), 1) if en_line_lens else 0.0
    max_cjk = max(cjk_line_lens) if cjk_line_lens else 0
    max_en = max(en_line_lens) if en_line_lens else 0

    # 3. Mode-specific checks
    structure_fit: dict[str, Any] | None = None

    if mode == "sfx":
        if duration is not None:
            if duration > 10.0:
                issues.append(
                    f"SFX duration {duration:.1f}s exceeds 10.0s maximum (risk of drifting into music); keep within 1.0–10.0s."
                )
                suggestions.append("Use 1.5–4.5s for one-shot impacts/whooshes or 4.0–8.0s for tension risers.")
                score -= 28.0
            elif duration < 1.0:
                issues.append(f"SFX duration {duration:.2f}s is below 1.0s minimum; use 1.0–10.0s.")
                score -= 25.0

        scrubbed = _NEGATED_EN_MUSIC_RE.sub(" ", raw_prompt)
        scrubbed = _NEGATED_ZH_MUSIC_RE.sub(" ", scrubbed)
        melodic_hits = sorted({m.group(0).lower() for m in _SFX_FORBIDDEN_MELODIC_RE.finditer(scrubbed)})
        if melodic_hits:
            issues.append(
                f"SFX prompt contains unnegated melodic/song-structure words ({', '.join(melodic_hits)}); "
                "remove them or explicitly negate ('no musical melody')."
            )
            suggestions.append("Append 'pure sound effect, no musical melody or rhythm loop' for clean SFX.")
            score -= 28.0

        if lyric_lines:
            issues.append("SFX mode must not include singing lyric lines.")
            score -= 22.0

        if bpm is not None:
            warnings.append(f"SFX mode normally omits BPM (got {bpm} BPM).")
            score -= 5.0

    elif mode == "vocal":
        if not (lyrics or "").strip():
            issues.append("Vocal mode requires non-empty lyrics with explicit bracket section tags ([Verse 1], [Chorus 1], etc.).")
            suggestions.append("Provide structured lyrics with [Verse 1], [Chorus 1], [Bridge], [Outro].")
            score -= 30.0
        else:
            if not stages:
                issues.append("Vocal lyrics are missing explicit bracket section tags (e.g., [Verse 1], [Chorus 1]).")
                suggestions.append("Wrap song sections in [Intro], [Verse 1], [Chorus 1], [Bridge], [Outro].")
                score -= 25.0
            if not lyric_lines:
                issues.append("Vocal mode has section tags but no singable lyric lines.")
                score -= 22.0

        if avg_cjk > 26.0 or max_cjk > 26:
            warnings.append(
                f"Chinese lyric lines are overloaded (avg {avg_cjk} / max {max_cjk} CJK chars; keep <= 26, ideally 6–14)."
            )
            suggestions.append("Break long CJK lines into concise 4–8 syllable / 6–14 character phrases.")
            score -= 8.0
        if avg_en > 18.0 or max_en > 18:
            warnings.append(
                f"English lyric lines are overloaded (avg {avg_en} / max {max_en} words; keep <= 18, ideally 5–12)."
            )
            suggestions.append("Tighten English lyric lines to concise 4–8 syllable rhythmic phrases.")
            score -= 8.0

        if duration is not None:
            if duration <= 0:
                issues.append(f"Duration {duration}s is invalid; music duration must be > 0s and <= 600s.")
                suggestions.append("Provide a positive duration in seconds (typically 15–300s, max 600s).")
                score -= 30.0
            elif duration > 600.0:
                issues.append(f"Duration {duration:.1f}s exceeds 600.0s maximum supported music length.")
                suggestions.append("Keep music duration within 12–600s (typically 30–240s).")
                score -= 30.0
            elif stages or duration < 12.0 or bool((score_abc or "").strip()):
                comp = {
                    "creation_mode": "vocal",
                    "instrumental": False,
                    "duration": duration,
                    "stages": stages,
                    "score": score_abc,
                    "bpm": bpm,
                    "timesignature": timesignature,
                }
                structure_fit = analyze_structure_duration_fit(comp)
                if structure_fit["status"] != "ok":
                    issues.append(f"Structure/duration mismatch ({structure_fit['status']}): {structure_fit['en']}")
                    suggestions.append(
                        f"Target {structure_fit['recommended_min']}–{structure_fit['recommended_max']}s "
                        f"(or adjust section count / blueprint '{structure_fit['suggested_blueprint_id']}')."
                    )
                    score -= 25.0

    else:  # instrumental
        if lyric_lines:
            issues.append(
                f"Instrumental track contains {len(lyric_lines)} non-bracket lyric line(s) (e.g. {lyric_lines[0]!r}); "
                "non-bracket filler lines like '...' break dit_language() == 'zxx' and risk vocal hallucinations."
            )
            suggestions.append(
                "Keep instrumental lyrics strictly bracket-only ([Intro], [Theme A - ...], [Outro]) or empty."
            )
            score -= 25.0

        if duration is not None:
            if duration <= 0:
                issues.append(f"Duration {duration}s is invalid; music duration must be > 0s and <= 600s.")
                suggestions.append("Provide a positive duration in seconds (typically 15–300s, max 600s).")
                score -= 30.0
            elif duration > 600.0:
                issues.append(f"Duration {duration:.1f}s exceeds 600.0s maximum supported music length.")
                suggestions.append("Keep music duration within 12–600s (typically 30–240s).")
                score -= 30.0
            else:
                # For plain instrumental tracks without an explicit ABC score, analyze_structure_duration_fit
                # validates basic duration bounds (12..600s) without falsely penalizing bracket-tag stage_cnt.
                # When score_abc is supplied, full structure-to-duration enforcement applies.
                comp = {
                    "creation_mode": "instrumental",
                    "instrumental": True,
                    "duration": duration,
                    "stages": stages,
                    "score": score_abc,
                    "bpm": bpm,
                    "timesignature": timesignature,
                }
                structure_fit = analyze_structure_duration_fit(comp)
                if structure_fit["status"] != "ok":
                    if structure_fit.get("severity") == "advisory":
                        warnings.append(
                            f"Arrangement density advisory ({structure_fit['status']}): {structure_fit['en']}"
                        )
                        suggestions.append(
                            f"Target {structure_fit['recommended_min']}–{structure_fit['recommended_max']}s "
                            f"(or adjust section count / blueprint '{structure_fit['suggested_blueprint_id']}')."
                        )
                    else:
                        issues.append(f"Structure/duration mismatch ({structure_fit['status']}): {structure_fit['en']}")
                        suggestions.append(
                            f"Target {structure_fit['recommended_min']}–{structure_fit['recommended_max']}s "
                            f"(or adjust section count / blueprint '{structure_fit['suggested_blueprint_id']}')."
                        )
                        score -= 25.0

    # 4. BPM bounds check (music modes)
    if mode != "sfx" and bpm is not None:
        if bpm < 40 or bpm > 240:
            issues.append(f"BPM {bpm} is outside valid musical range (40–240 BPM).")
            suggestions.append("Set BPM within 40–240 (e.g., 60–90 ambient/lofi, 100–140 pop/game, 140–180 rock/boss).")
            score -= 20.0

    # 5. Contradiction check on global prompt
    for label, pat_a, pat_b in _CONTRADICTION_PAIRS:
        if pat_a.search(raw_prompt) and pat_b.search(raw_prompt):
            issues.append(f"Contradictory production cues in prompt ({label}).")
            suggestions.append(f"Remove one side of the conflicting cues: {label}.")
            score -= 25.0

    # 6. Static prompt-trap & ABC melody health linter
    if mode != "sfx":
        # 6a. Acoustic / Folk negative-mention trap warning
        if _ACOUSTIC_FOLK_CONTEXT_RE.search(raw_prompt) and _NEGATIVE_ELECTRONIC_TRAP_RE.search(raw_prompt):
            warnings.append(
                "Prompt contains negative electronic phrasing inside an acoustic/folk description "
                "(LM attention trap that can hallucinate EDM/synths)."
            )
            suggestions.append(
                "Avoid negative mentions like 'zero electronic synths' — ACE-Music LM can attend to the "
                "forbidden word and hallucinate EDM; use purely positive acoustic room phrasing instead."
            )
            score -= 6.0

        # 6b. Pure retro 1980s/1990s hardware chip buzzword pollution warning
        if _PURE_RETRO_HARDWARE_RE.search(raw_prompt) and _RETRO_MODERN_DRIFT_RE.search(raw_prompt):
            warnings.append(
                "Authentic NES/Famicom/Game Boy hardware prompt contains modern electronic drift buzzwords "
                "(cyber/neon/dubstep/duty-cycle sweeps)."
            )
            suggestions.append(
                "Modern electronic words like cyber/neon/dubstep/sweeps push NES 2A03 hardware prompts toward "
                "modern EDM/dubstep; stick to 1980s/1990s Famicom/NES rock & chiptune vocabulary."
            )
            score -= 6.0

    # 6b-bis. V8.6 Strict Pure-Chip Hardware Purity Prompt Lint (-12.0 per hit, hard fail)
    eff_purity_profile = str(purity_profile or "").strip().lower()
    purity_hits: list[str] = []
    if mode != "sfx" and eff_purity_profile in ("nes-2a03-pure", "gameboy-dmg-pure"):
        purity_hits = lint_purity_prompt(raw_prompt, eff_purity_profile)
        if purity_hits:
            for hit in purity_hits:
                issues.append(
                    f"Strict pure-chip profile '{eff_purity_profile}' forbids modern drum/rock/reverb trigger '{hit}' in prompt."
                )
            suggestions.append(
                "Remove modern kick/snare/hi-hat/DPCM/rock/guitar/reverb triggers from strict pure-chip prompts, "
                "or switch to 'retro-chip-hybrid'."
            )
            score -= 12.0 * len(purity_hits)

    # 6c. ABC melody collapse lint
    if (score_abc or "").strip():
        abc_health = analyze_abc_melody_health(score_abc, instrumental=(mode == "instrumental"))
        if abc_health["collapsed"]:
            issues.append(
                f"ABC melody collapse ({abc_health['reason']}): "
                f"{abc_health['unique_pitch_classes']} pitch classes, "
                f"{round(abc_health['consecutive_repeat_ratio'] * 100)}% repeats "
                f"across {abc_health['total_notes']} notes."
            )
            suggestions.append(
                "Rewrite the ABC score with varied melodic contour (>= 4 pitch classes and non-monotone phrasing)."
            )
            score -= 25.0

    final_score = round(max(0.0, min(100.0, score)), 1)
    grade = "S" if final_score >= 95.0 else ("A" if final_score >= 90.0 else ("B" if final_score >= 80.0 else "C"))
    passed = (final_score >= 80.0) and (not purity_hits)
    return {
        "score": final_score,
        "passed": passed,
        "grade": grade,
        "issues": issues,
        "warnings": warnings,
        "suggestions": suggestions,
        "metrics": {
            "creation_mode": mode,
            "prompt_chars": len(raw_prompt),
            "prompt_words": effective_words,
            "section_count": len(stages),
            "lyric_line_count": len(lyric_lines),
            "avg_cjk_chars_per_line": avg_cjk,
            "avg_en_words_per_line": avg_en,
            "duration": duration,
            "bpm": bpm,
            "keyscale": keyscale,
            "structure_fit": structure_fit,
            "purity_profile": eff_purity_profile or None,
            "purity_forbidden_hits": purity_hits,
        },
    }


def run_static_hard_gate(root: Path, *, check_knowledge: bool = True) -> dict[str, Any]:
    """Run all 5 zero-GPU Hard-Spec static admission checks against repository root."""
    root = Path(root).resolve()
    checks: list[dict[str, Any]] = []
    all_errors: list[str] = []
    all_warnings: list[str] = []

    # ---- Check 1: Tier-1 Catalog Audit (100/100, 0 errors) ----
    audit = audit_music_options_catalog()
    c1_errors = list(audit.get("errors") or [])
    c1_warnings = list(audit.get("warnings") or [])
    if audit.get("score", 0.0) < 100.0 and not c1_errors:
        c1_errors.append(f"Tier-1 catalog audit score is {audit.get('score')}/100 (hard gate requires 100.0).")
    c1_passed = audit.get("passed", False) and audit.get("score", 0.0) == 100.0 and not c1_errors
    checks.append({
        "id": "tier1_catalog_audit",
        "name": "Tier-1 Music Catalog Audit (100/100)",
        "passed": c1_passed,
        "details": {
            "score": audit.get("score"),
            "preset_count": audit.get("preset_count"),
            "variant_count": audit.get("variant_count"),
            "total_recipe_count": audit.get("total_recipe_count"),
        },
        "errors": c1_errors,
        "warnings": c1_warnings,
    })
    all_errors.extend(c1_errors)
    all_warnings.extend(c1_warnings)

    # ---- Check 2: Preset Lyrics, SFX & Structure-Duration Fit Rules (all presets + variants) ----
    c2_errors: list[str] = []
    c2_warnings: list[str] = []
    all_preset_variants = iter_all_preset_variants(MUSICIAN_PRESETS)
    non_default_variant_count = sum(1 for _, _, vid in all_preset_variants if vid != "default")
    for p, pid, vid in all_preset_variants:
        label = pid if vid == "default" else f"{pid}@{vid}"
        compiled = compile_musician_recipe(p, prompt_lang="en")
        opts = compiled["engine_options"]
        stages, lyric_lines, shorthand = _parse_lyrics_sections(compiled["compiled_lyrics"])
        if shorthand:
            c2_errors.append(f"Preset {label} contains shorthand repetition tag(s): {', '.join(shorthand)}")

        is_sfx = p.get("creation_mode") == "sfx" or p.get("category") == "sfx-cinema-film"
        if is_sfx:
            if p.get("creation_mode") != "sfx":
                c2_errors.append(f"SFX preset {label} missing creation_mode='sfx'")
            if opts.get("abc") is not False:
                c2_errors.append(f"SFX preset {label} must set abc=False")
            if opts.get("plan_caption_prompt") is not True:
                c2_errors.append(f"SFX preset {label} must set plan_caption_prompt=True")
            dur = float(p.get("duration") or 0.0)
            if not (1.0 <= dur <= 10.0):
                c2_errors.append(f"SFX preset {label} duration {dur}s outside [1.0, 10.0]s")
        else:
            if not p.get("instrumental", True):
                if not str(p.get("language") or "").strip():
                    c2_errors.append(f"Vocal preset {label} missing language code")
                if not stages or not lyric_lines:
                    c2_errors.append(f"Vocal preset {label} missing section tags or singable lyrics")
            fit = analyze_structure_duration_fit(preset_to_modular(p))
            if fit.get("status") != "ok":
                c2_errors.append(f"Preset {label} structure/duration fit failed ({fit.get('status')}): {fit.get('en')}")
        mood_tags = p.get("mood_tags") or []
        if not isinstance(mood_tags, list) or not mood_tags or any(t not in MOOD_COLOR_IDS for t in mood_tags):
            c2_errors.append(f"Preset {label} missing or invalid mood_tags: {mood_tags!r}")

    from .musician import _PRESET_MOOD_TAGS

    known_mood_ids = set(PRESET_BY_ID) | set(PRESET_ID_ALIASES)
    dangling_mood_keys = sorted(set(_PRESET_MOOD_TAGS) - known_mood_ids)
    if dangling_mood_keys:
        c2_errors.append(f"_PRESET_MOOD_TAGS has dangling preset IDs: {', '.join(dangling_mood_keys)}")
    missing_mood_keys = sorted(set(PRESET_BY_ID) - set(_PRESET_MOOD_TAGS))
    if missing_mood_keys:
        c2_errors.append(f"_PRESET_MOOD_TAGS missing preset IDs: {', '.join(missing_mood_keys)}")

    # Enforce 100% online/offline audition audio manifest coverage across all presets AND all @variant keys
    sha_re = re.compile(r"^[a-f0-9]{64}$")
    missing_preset_audio: list[str] = []
    for p, pid, vid in all_preset_variants:
        audio_key = pid if vid == "default" else f"{pid}@{vid}"
        rec = PRESET_AUDIO_MANIFEST.get(audio_key)
        if not isinstance(rec, dict):
            missing_preset_audio.append(audio_key)
            continue
        digest = str(rec.get("sha256") or "")
        ext = str(rec.get("format") or "mp3").lower()
        size = rec.get("size")
        if (
            not sha_re.match(digest)
            or not isinstance(size, int)
            or size < 1024
            or rec.get("path") != f"/assets/music/{digest}.{ext}"
        ):
            c2_errors.append(f"Preset {audio_key} has invalid sample_audio manifest entry")
    if missing_preset_audio:
        c2_errors.append(
            f"Presets/variants missing audition audio manifest ({len(missing_preset_audio)}): {', '.join(missing_preset_audio[:8])}"
        )

    checks.append({
        "id": "preset_lyrics_and_sfx_rules",
        "name": f"Preset Lyrics, SFX, Moods & 100% Audio Manifest Rules ({len(MUSICIAN_PRESETS)} presets + {non_default_variant_count} variants = {len(all_preset_variants)} recipes)",
        "passed": len(c2_errors) == 0,
        "details": {
            "preset_count": len(MUSICIAN_PRESETS),
            "variant_count": non_default_variant_count,
            "total_recipe_count": len(all_preset_variants),
            "preset_audio_manifest_coverage": f"{len(all_preset_variants) - len(missing_preset_audio)}/{len(all_preset_variants)}",
        },
        "errors": c2_errors,
        "warnings": c2_warnings,
    })
    all_errors.extend(c2_errors)
    all_warnings.extend(c2_warnings)

    # ---- Check 3: Showcase Catalog SHA-256 + Real ffprobe Duration Match ----
    c3_errors: list[str] = []
    c3_warnings: list[str] = []
    cat_path = root / "examples" / "showcase" / "catalog.json"
    audio_dir = root / "examples" / "showcase" / "audio"
    ffprobe_available = shutil.which("ffprobe") is not None
    if not ffprobe_available:
        c3_warnings.append("ffprobe not installed; skipped real decoded audio duration check.")
    verified_audio = 0
    showcase_abc_monotony_warnings = 0

    if not cat_path.is_file():
        c3_errors.append(f"Missing showcase catalog: {cat_path}")
    else:
        try:
            raw_cat = json.loads(cat_path.read_text(encoding="utf-8"))
            entries = parse_library_index(raw_cat)
        except Exception as exc:
            c3_errors.append(f"Invalid showcase catalog.json: {exc}")
            entries = []

        valid_cat_keys = {c["key"] for c in MUSICIAN_CATEGORIES}
        for entry in entries:
            eid = entry["id"]
            _, _, shorthand = _parse_lyrics_sections(entry.get("lyrics") or "")
            if shorthand:
                c3_errors.append(f"Showcase {eid} lyrics contain shorthand repetition tag(s): {', '.join(shorthand)}")
            cat_key = entry.get("category_key")
            if cat_key not in valid_cat_keys:
                c3_errors.append(f"Showcase {eid} missing or invalid category_key: {cat_key!r}")
            e_moods = entry.get("mood_tags") or []
            if not isinstance(e_moods, list) or not e_moods or any(m not in MOOD_COLOR_IDS for m in e_moods):
                c3_errors.append(f"Showcase {eid} missing or invalid mood_tags: {e_moods!r}")
            e_abc = str(entry.get("score_abc") or "").strip()
            if e_abc:
                e_health = analyze_abc_melody_health(
                    e_abc,
                    instrumental=bool(entry.get("instrumental", True)),
                    context={
                        "id": eid,
                        "category": cat_key or "",
                        "genre_key": entry.get("genre_key") or "",
                        "creation_mode": "sfx" if entry.get("variant") == "sfx" else "instrumental",
                        "loop_mode": bool(entry.get("default_loop", False)),
                        "prompt": entry.get("prompt") or "",
                        "tags": entry.get("tags") or [],
                    },
                )
                if e_health.get("warnings"):
                    showcase_abc_monotony_warnings += len(e_health["warnings"])
            audio = entry.get("audio")
            if not audio:
                c3_errors.append(f"Showcase {eid} missing required audition audio record")
                continue
            af = audio_dir / audio["filename"]
            if not af.is_file():
                # Online-hosted audio objects (e.g. presets/*.mp3 fetched on demand from slassgear.com)
                # are verified by parse_library_index() for SHA-256, size & remote /assets/music/ path.
                if str(audio["filename"]).startswith("presets/"):
                    continue
                c3_errors.append(f"Showcase {eid} missing audio file: {af}")
                continue
            actual_size = af.stat().st_size
            if actual_size != audio["size"]:
                c3_errors.append(f"Showcase {eid} size mismatch: disk={actual_size}, catalog={audio['size']}")
                continue
            actual_sha = sha256_file(af)
            if actual_sha != audio["sha256"]:
                c3_errors.append(f"Showcase {eid} sha256 mismatch: disk={actual_sha}, catalog={audio['sha256']}")
                continue
            if ffprobe_available or af.suffix.lower() == ".wav":
                real_dur = _probe_audio_duration(af)
                declared = float(entry.get("duration") or 0.0)
                if real_dur is None:
                    c3_errors.append(f"Showcase {eid} failed to decode duration for {af.name}")
                    continue
                is_sfx_entry = entry.get("variant") == "sfx"
                tol = max(2.0, declared * 0.55) if is_sfx_entry else max(4.0, declared * 0.25)
                if abs(real_dur - declared) > tol or (is_sfx_entry and real_dur < 0.25):
                    c3_errors.append(
                        f"Showcase {eid} real audio duration mismatch: actual={real_dur:.2f}s vs declared={declared:.2f}s (tol=±{tol:.2f}s)"
                    )
                    continue
            verified_audio += 1

    checks.append({
        "id": "showcase_catalog_integrity",
        "name": "Showcase Catalog SHA-256 & Real ffprobe Duration Match",
        "passed": len(c3_errors) == 0,
        "details": {
            "verified_audio_count": verified_audio,
            "ffprobe_available": ffprobe_available,
            "showcase_abc_monotony_warnings": showcase_abc_monotony_warnings,
        },
        "errors": c3_errors,
        "warnings": c3_warnings,
    })
    all_errors.extend(c3_errors)
    all_warnings.extend(c3_warnings)

    # ---- Check 4: Knowledge Base & QA Spec Integrity ----
    if check_knowledge:
        c4_errors: list[str] = []
        c4_warnings: list[str] = []
        citation_count = 0
        for rel in REQUIRED_KNOWLEDGE_FILES:
            fp = root / rel
            if not fp.is_file():
                c4_errors.append(f"Missing required knowledge/spec file: {rel}")
            elif fp.stat().st_size < 100:
                c4_errors.append(f"Knowledge/spec file is unexpectedly short (<100 bytes): {rel}")

        sources_fp = root / "docs/knowledge/04_SOURCES_AND_CITATIONS.md"
        if sources_fp.is_file():
            content = sources_fp.read_text(encoding="utf-8", errors="replace")
            urls = sorted({u.rstrip(".,;:>]") for u in _HTTPS_URL_RE.findall(content)})
            citation_count = len(urls)
            if citation_count < 5:
                c4_errors.append(
                    f"docs/knowledge/04_SOURCES_AND_CITATIONS.md has only {citation_count} canonical https:// citations (minimum 5)."
                )

        checks.append({
            "id": "knowledge_and_qa_spec_integrity",
            "name": "Knowledge Base & QA_SPEC.md Citation Integrity",
            "passed": len(c4_errors) == 0,
            "details": {"required_files": len(REQUIRED_KNOWLEDGE_FILES), "https_citations": citation_count},
            "errors": c4_errors,
            "warnings": c4_warnings,
        })
        all_errors.extend(c4_errors)
        all_warnings.extend(c4_warnings)

    # ---- Check 5: Default Prompt Lint Sweep Across All Presets & Variants ----
    c5_errors: list[str] = []
    c5_warnings: list[str] = []
    min_lint_score = 100.0
    for p, pid, vid in all_preset_variants:
        label = pid if vid == "default" else f"{pid}@{vid}"
        compiled = compile_musician_recipe(p, prompt_lang="en")
        opts = compiled["engine_options"]
        cmode = str(p.get("creation_mode") or ("instrumental" if p.get("instrumental", True) else "vocal"))
        lint_res = lint_prompt_and_recipe(
            compiled["prompt_en"],
            lyrics=opts["lyrics"],
            duration=float(p["duration"]) if p.get("duration") is not None else None,
            creation_mode=cmode,
            bpm=opts.get("bpm"),
            keyscale=opts.get("keyscale"),
            timesignature=opts.get("timesignature"),
            score_abc=str(opts.get("score") or ""),
            purity_profile=str(p.get("purity_profile") or infer_purity_profile(p)),
        )
        min_lint_score = min(min_lint_score, lint_res["score"])
        if not lint_res["passed"]:
            c5_errors.append(
                f"Preset {label} failed prompt lint ({lint_res['score']}/100): {'; '.join(lint_res['issues'])}"
            )

    checks.append({
        "id": "default_prompt_lint_pass",
        "name": f"Default Prompt Lint Sweep ({len(all_preset_variants)} recipes >= 80)",
        "passed": len(c5_errors) == 0,
        "details": {
            "preset_count": len(MUSICIAN_PRESETS),
            "variant_count": non_default_variant_count,
            "total_recipe_count": len(all_preset_variants),
            "min_score": round(min_lint_score, 1),
        },
        "errors": c5_errors,
        "warnings": c5_warnings,
    })
    all_errors.extend(c5_errors)
    all_warnings.extend(c5_warnings)

    # ---- Check 6: Rule 9 Section Structure Restoration & Fidelity Gate ----
    sec_gate = run_section_restoration_gate()
    c6_errors = list(sec_gate.get("errors") or [])
    c6_warnings = list(sec_gate.get("warnings") or [])
    checks.append({
        "id": "section_restoration_fidelity_gate",
        "name": f"Rule 9 Section Restoration & ABC Skeleton Gate ({sec_gate['preset_count']} music presets)",
        "passed": bool(sec_gate["passed"]),
        "details": {
            "preset_count": sec_gate["preset_count"],
            "passed_count": sec_gate["passed_count"],
            "min_score": sec_gate["min_score"],
            "custom_cue_zxx_safe": sec_gate["custom_cue_zxx_safe"],
            "draft_lyrics_templates_ok": sec_gate.get("draft_lyrics_templates_ok", True),
            "score_transfer_roundtrip_ok": sec_gate.get("score_transfer_roundtrip_ok", True),
        },
        "errors": c6_errors,
        "warnings": c6_warnings,
    })
    all_errors.extend(c6_errors)
    all_warnings.extend(c6_warnings)

    passed = len(all_errors) == 0 and all(c["passed"] for c in checks)
    score = 100.0 if passed else round(max(0.0, 100.0 - 15.0 * len(all_errors)), 1)
    return {
        "passed": passed,
        "score": score,
        "root": str(root),
        "checks": checks,
        "errors": all_errors,
        "warnings": all_warnings,
    }


def _strip_abc_chords_and_fields(text: str) -> str:
    """Remove quoted chord symbols, inline [X:...] fields, and % comments for pitch inspection."""
    no_comments = text.split("%", 1)[0]
    no_chords = re.sub(r'"[^"]*"', "", no_comments)
    no_inline = re.sub(r"\[[A-Za-z]:[^\]]*\]", "", no_chords)
    return no_inline


def _slice_abc_prefix_before_section(score_abc: str, section_index: int) -> str | None:
    """Slice exact barline-ending prefix before the N-th body % section marker (N >= 1)."""
    normalized = (score_abc or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.splitlines(keepends=True)
    in_body = False
    body_start_line = 0
    section_lines: list[int] = []
    for idx, raw_line in enumerate(lines):
        stripped = raw_line.strip()
        if not in_body:
            if stripped.startswith("K:"):
                in_body = True
                body_start_line = idx + 1
            continue
        if stripped.startswith("%") and not stripped.startswith("%%"):
            label = stripped[1:].strip()
            if label:
                section_lines.append(idx)

    if section_index <= 0 or section_index >= len(section_lines):
        return None
    cutoff = section_lines[section_index]
    prefix_raw = "".join(lines[:cutoff])
    body_before = "".join(lines[body_start_line:cutoff])
    # Verify last valid barline in music lines and presence of at least one note/rest
    last_bar_end = -1
    has_note_before_bar = False
    offset = sum(len(l) for l in lines[:body_start_line])
    for raw_line in lines[body_start_line:cutoff]:
        stripped = raw_line.strip()
        if stripped and not stripped.startswith("%") and not (len(stripped) >= 2 and stripped[1] == ":" and stripped[0].isalpha()):
            cleaned = _strip_abc_chords_and_fields(raw_line)
            if _ABC_NOTE_OR_REST_RE.search(cleaned):
                has_note_before_bar = True
            for m in _ABC_BARLINE_END_RE.finditer(raw_line.split("%", 1)[0]):
                last_bar_end = offset + m.end()
        offset += len(raw_line)

    if last_bar_end < 0 or not has_note_before_bar:
        return None
    prefix = prefix_raw[:last_bar_end]
    return prefix if normalized.startswith(prefix) else None


def evaluate_section_restoration(
    score_abc: str,
    expected_section_count: int,
    *,
    duration: float | None = None,
    bpm: int | None = None,
    timesignature: int | str = 4,
    audio_path: Path | None = None,
) -> dict[str, Any]:
    """Rule 9 100-point Section Structure Restoration & Fidelity Gate.

    Verifies that an ABC score (generated skeleton or engine output) preserves:
      - Exact section count (`actual == expected_section_count`)
      - ACE-Music native 6-token `% section` vocabulary
      - Exact bar-tick integrity across all voices (`validate_abc_bar_ticks == []`)
      - Non-empty pitched melodic content in `V: Ins` for every section (blocks C1 empty-rest regression)
      - Score-locked duration fit (`structure_enforced=True, status='ok'`) & clean `abc_prefix` slicing
      - Optional real-audio duration alignment when `audio_path` is provided
    """
    from .abc_skeleton import validate_abc_bar_ticks

    normalized = (score_abc or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    issues: list[str] = []
    warnings: list[str] = []

    if not normalized:
        return {
            "passed": False,
            "score": 0.0,
            "grade": "C",
            "expected_section_count": expected_section_count,
            "actual_section_count": 0,
            "sections": [],
            "issues": ["Empty ABC score; section structure cannot be verified."],
            "warnings": [],
        }

    # Parse body % section comments and track V: Ins pitched notes per section
    in_body = False
    sections: list[str] = []
    sec_ins_has_pitch: list[bool] = []
    current_voice = "Ins"
    has_vocal_voice = False

    for raw_line in normalized.splitlines():
        stripped = raw_line.strip()
        if not in_body:
            if stripped.startswith("V:") and "Vocal" in stripped:
                has_vocal_voice = True
            if stripped.startswith("K:"):
                in_body = True
            continue
        if not stripped:
            continue
        if stripped.startswith("%") and not stripped.startswith("%%"):
            marker = stripped[1:].strip().lower()
            if marker:
                sections.append(marker)
                sec_ins_has_pitch.append(False)
            continue
        if stripped.startswith("V:"):
            current_voice = stripped[2:].strip().split()[0]
            if current_voice.lower() == "vocal":
                has_vocal_voice = True
            continue
        m_inline = re.match(r"^\[V:\s*([^\]]+)\]", stripped)
        if m_inline:
            current_voice = m_inline.group(1).strip().split()[0]
            if current_voice.lower() == "vocal":
                has_vocal_voice = True
        if sections and current_voice.lower() != "vocal":
            cleaned = _strip_abc_chords_and_fields(stripped)
            if _ABC_PITCH_NOTE_RE.search(cleaned):
                sec_ins_has_pitch[-1] = True

    score = 100.0

    # A. Exact section count (30 pts)
    if expected_section_count > 0 and len(sections) != expected_section_count:
        issues.append(
            f"Section count mismatch: expected {expected_section_count}, found {len(sections)} ({sections})."
        )
        score -= 30.0

    # B. Native 6-token vocabulary (15 pts)
    bad_markers = [s for s in sections if s not in NATIVE_ABC_SECTION_MARKERS]
    if bad_markers:
        issues.append(
            f"Non-native ABC section marker(s) outside ACE-Music 6-token vocabulary: {bad_markers}."
        )
        score -= 15.0

    # C. Exact bar-tick integrity (20 pts)
    ticks_ok, tick_errors = validate_abc_bar_ticks(normalized)
    if not ticks_ok or tick_errors:
        issues.append(f"ABC bar-tick mismatch ({len(tick_errors)} bar(s)): {tick_errors[0] if tick_errors else 'invalid'}")
        score -= 20.0

    # D. Non-empty V: Ins melodic content in every section (20 pts; blocks C1_chord_only empty-rest regression)
    if sections and has_vocal_voice:
        empty_ins_secs = [
            f"#{i + 1} (%{sections[i]})" for i, has_p in enumerate(sec_ins_has_pitch) if not has_p
        ]
        if empty_ins_secs:
            issues.append(
                f"Empty/rest-only V: Ins melody in section(s) {', '.join(empty_ins_secs)} "
                "(ablation proved chord-only rest skeletons fail harmonic adherence)."
            )
            score -= 20.0

    # E. Score-locked duration fit + abc_prefix retake slicing (15 pts)
    if duration is not None:
        fit = analyze_structure_duration_fit({
            "creation_mode": "instrumental",
            "instrumental": True,
            "duration": duration,
            "bpm": bpm,
            "timesignature": timesignature,
            "score": normalized,
            "stages": [],
        })
        if not fit.get("structure_enforced") or fit.get("status") != "ok":
            issues.append(
                f"Score-locked duration fit failed ({fit.get('status')}): {fit.get('en')}"
            )
            score -= 10.0

    if len(sections) >= 2:
        bad_slices = [
            i for i in range(1, len(sections)) if _slice_abc_prefix_before_section(normalized, i) is None
        ]
        if bad_slices:
            issues.append(
                f"Invalid abc_prefix retake slice at section index(es): {bad_slices}."
            )
            score -= 10.0

    # F. Optional real-audio duration check when an audio file is provided
    actual_audio_duration: float | None = None
    if audio_path is not None:
        ap = Path(audio_path)
        if not ap.is_file():
            issues.append(f"Audio file not found: {ap}")
            score -= 20.0
        else:
            actual_audio_duration = _probe_audio_duration(ap)
            if actual_audio_duration is None or actual_audio_duration < 1.0:
                issues.append(f"Failed to decode audio duration for {ap.name}.")
                score -= 20.0
            elif duration is not None:
                tol = max(6.0, float(duration) * 0.15)
                if abs(actual_audio_duration - float(duration)) > tol:
                    issues.append(
                        f"Audio duration drift: actual={actual_audio_duration:.2f}s vs target={float(duration):.2f}s (tol=±{tol:.2f}s)."
                    )
                    score -= 15.0

    final_score = round(max(0.0, min(100.0, score)), 1)
    grade = "S" if final_score >= 95.0 else ("A" if final_score >= 90.0 else ("B" if final_score >= 80.0 else "C"))
    return {
        "passed": final_score >= 90.0 and len(issues) == 0,
        "score": final_score,
        "grade": grade,
        "expected_section_count": expected_section_count,
        "actual_section_count": len(sections),
        "sections": sections,
        "actual_audio_duration": round(actual_audio_duration, 2) if actual_audio_duration is not None else None,
        "issues": issues,
        "warnings": warnings,
    }


def run_section_restoration_gate(preset_ids: list[str] | None = None) -> dict[str, Any]:
    """Run Rule 9 Section Structure Restoration Gate across all non-SFX presets & variants (zero-GPU)."""
    from .abc_skeleton import generate_abc_skeleton
    from .musician import compile_modular_composition

    wanted = set(preset_ids) if preset_ids is not None else None
    targets: list[tuple[dict[str, Any], str]] = []
    for p, pid, vid in iter_all_preset_variants(MUSICIAN_PRESETS):
        if p.get("creation_mode") == "sfx" or p.get("category") == "sfx-cinema-film":
            continue
        label = pid if vid == "default" else f"{pid}@{vid}"
        legacy_id = str(p.get("legacy_preset_id") or "")
        if wanted is not None and not (
            label in wanted or (vid == "default" and pid in wanted) or (legacy_id and legacy_id in wanted)
        ):
            continue
        targets.append((p, label))

    errors: list[str] = []
    warnings: list[str] = []
    per_preset: list[dict[str, Any]] = []
    min_score = 100.0
    passed_count = 0

    for p, label in targets:
        comp = preset_to_modular(p)
        enabled_stages = [s for s in comp.get("stages") or [] if s.get("enabled", True)]
        skel = generate_abc_skeleton(comp)
        ev = evaluate_section_restoration(
            skel["score_abc"],
            expected_section_count=len(enabled_stages),
            duration=float(p["duration"]) if p.get("duration") is not None else None,
            bpm=int(p["bpm"]) if p.get("bpm") is not None else None,
            timesignature=p.get("timesignature", 4),
        )
        min_score = min(min_score, ev["score"])
        if ev["passed"]:
            passed_count += 1
        else:
            errors.append(
                f"Preset {label} failed Rule 9 section restoration ({ev['score']}/100): {'; '.join(ev['issues'])}"
            )
        per_preset.append({
            "id": label,
            "expected_sections": len(enabled_stages),
            "actual_sections": ev["actual_section_count"],
            "score": ev["score"],
            "passed": ev["passed"],
        })

    # Verify instrumental customCue sanitization & zxx contract cannot regress
    custom_cue_zxx_safe = True
    sample_inst = next((p for p, _ in targets if p.get("instrumental", True)), None)
    if sample_inst is not None:
        comp = preset_to_modular(sample_inst)
        if comp.get("stages"):
            comp["stages"][0]["customCue"] = "solo bamboo flute\n[break] </think> <|00001|>"
            compiled = compile_modular_composition(comp, prompt_lang="en")
            _, lyric_lines, _ = _parse_lyrics_sections(compiled["compiled_lyrics"])
            if lyric_lines or "</think>" in compiled["active_prompt"] or "<|00001|>" in compiled["active_prompt"]:
                custom_cue_zxx_safe = False
                errors.append(
                    "Instrumental customCue sanitization regression: newline/bracket/marker leaked into lyrics or prompt."
                )

    # Verify V7.2 Draft Lyrics Templates (all 4 have >= 5 bracket sections, real sung lines, zero shorthand tags)
    from .catalog_v72 import DRAFT_LYRICS_TEMPLATES
    from .score_transfer import has_vocal_melody, transfer_vocal_to_ins

    draft_lyrics_templates_ok = True
    if len(DRAFT_LYRICS_TEMPLATES) < 4:
        draft_lyrics_templates_ok = False
        errors.append(
            f"DRAFT_LYRICS_TEMPLATES has only {len(DRAFT_LYRICS_TEMPLATES)} template(s); expected at least 4."
        )
    for tpl in DRAFT_LYRICS_TEMPLATES:
        tid = str(tpl.get("id") or "<unknown>")
        t_stages, t_lines, t_shorthand = _parse_lyrics_sections(str(tpl.get("lyrics") or ""))
        if len(t_stages) < 5:
            draft_lyrics_templates_ok = False
            errors.append(f"Draft lyrics template '{tid}' has only {len(t_stages)} section(s) (minimum 5).")
        if len(t_lines) < 4:
            draft_lyrics_templates_ok = False
            errors.append(f"Draft lyrics template '{tid}' has too few sung lyric lines ({len(t_lines)}).")
        if t_shorthand:
            draft_lyrics_templates_ok = False
            errors.append(f"Draft lyrics template '{tid}' contains forbidden shorthand tag(s): {', '.join(t_shorthand)}")

    # Verify V7.2 Vocal -> Ins score_transfer round-trip contract sanity
    score_transfer_roundtrip_ok = True
    sample_vocal_abc = (
        "X:1\nT:V7.2 Contract Check\nM:4/4\nL:1/16\nQ:1/4=120\n"
        'V: Vocal clef=treble name="Vocal Melody" snm="Vocal"\n'
        'V: Ins clef=treble name="Ins Melody" snm="Inst."\n'
        "K:Dm\n"
        "% verse\n"
        '[V: Vocal] "Dm"D4 F4 A4 G4 | "C"G4 E4 C4 D4 |\n'
        "w: test one two three four five six sev-en\n"
        "[V: Ins] z16 | z16 |\n"
        "% chorus\n"
        '[V: Vocal] "Bb"F4 G4 A4 F4 | "Dm"D8 z8 |]\n'
        "w: rise a-bove the storm to-night\n"
        "[V: Ins] z16 | D4 A4 z8 |]\n"
    )
    try:
        xfer = transfer_vocal_to_ins(sample_vocal_abc)
        if (
            xfer.get("moved", 0) <= 0
            or xfer.get("chords_kept", 0) < 4
            or has_vocal_melody(xfer.get("abc", ""))
        ):
            score_transfer_roundtrip_ok = False
            errors.append(
                f"score_transfer round-trip contract failed: moved={xfer.get('moved')}, "
                f"chords_kept={xfer.get('chords_kept')}, post_has_vocal={has_vocal_melody(xfer.get('abc', ''))}"
            )
    except Exception as exc:
        score_transfer_roundtrip_ok = False
        errors.append(f"score_transfer round-trip raised exception: {exc}")

    passed = (
        len(errors) == 0
        and passed_count == len(targets)
        and custom_cue_zxx_safe
        and draft_lyrics_templates_ok
        and score_transfer_roundtrip_ok
    )
    return {
        "passed": passed,
        "score": 100.0 if passed else round(min_score, 1),
        "preset_count": len(targets),
        "passed_count": passed_count,
        "min_score": round(min_score, 1),
        "custom_cue_zxx_safe": custom_cue_zxx_safe,
        "draft_lyrics_templates_ok": draft_lyrics_templates_ok,
        "score_transfer_roundtrip_ok": score_transfer_roundtrip_ok,
        "presets": per_preset,
        "errors": errors,
        "warnings": warnings,
    }


def _load_showcase_entry(root: Path, case_id: str) -> dict[str, Any] | None:
    cat_path = root / "examples" / "showcase" / "catalog.json"
    if not cat_path.is_file():
        return None
    try:
        raw = json.loads(cat_path.read_text(encoding="utf-8"))
        for row in raw.get("entries") or []:
            if isinstance(row, dict) and row.get("id") == case_id:
                return row
    except Exception:
        return None
    return None


def _showcase_entry_to_recipe(entry: dict[str, Any]) -> dict[str, Any]:
    """Adapt a catalog.json showcase/template entry into a recipe dict accepted by evaluate_track/evaluate_sfx_track."""
    variant = str(entry.get("variant") or "custom").lower()
    is_sfx = variant == "sfx"
    instrumental = bool(entry.get("instrumental", not bool(str(entry.get("lyrics") or "").strip())))
    genre_key = str(entry.get("genre_key") or "")
    prompt = str(entry.get("prompt") or "")
    tags_text = " ".join(str(t) for t in (entry.get("tags") or []))
    plan = entry.get("plan") if isinstance(entry.get("plan"), dict) else {}

    lang = ""
    if not instrumental and not is_sfx:
        plan_lang = str(plan.get("language") or "").strip().lower()
        if plan_lang and plan_lang not in ("zxx", "unknown", "none"):
            lang = plan_lang
        elif _CJK_CHAR_RE.search(str(entry.get("lyrics") or "")):
            lang = "zh"
        else:
            lang = "en"

    low_energy = variant == "ambient" or "ambient" in genre_key or "lofi" in genre_key
    percussive = not ("space-ambient" in genre_key or "drumless" in prompt.lower())

    return {
        "id": entry["id"],
        "category": genre_key,
        "creation_mode": "sfx" if is_sfx else ("instrumental" if instrumental else "vocal"),
        "sfx_profile": "impact",
        "name": entry.get("title") or {"zh-CN": entry["id"], "en": entry["id"]},
        "style": {"en": prompt, "zh-CN": prompt},
        "instruments": {"lead": [prompt], "harmony": [], "bass": [], "rhythm": [], "texture": []},
        "emotion": {"en": f"{tags_text} {prompt}".strip(), "zh-CN": prompt},
        "bpm": None if is_sfx else entry.get("bpm"),
        "keyscale": "" if is_sfx else str(entry.get("keyscale") or ""),
        "timesignature": int(entry.get("timesignature") or 4),
        "duration": entry.get("duration"),
        "seed": entry.get("seed"),
        "instrumental": True if is_sfx else instrumental,
        "language": lang,
        "expected_profile": {
            "energy": "low" if low_energy else "medium",
            "percussive": percussive,
            "stereo_wide": True,
            "vocal": not instrumental and not is_sfx,
            "sfx": is_sfx,
        },
    }


def check_single_case(
    mgr: AceMusicManager,
    case_id: str,
    *,
    audio_path: Path | None = None,
    generate: bool = False,
) -> dict[str, Any]:
    """Run prompt lint + static rules + acoustic/plan QA evaluation for a single preset or showcase ID."""
    repo_root = resolve_qa_root(mgr.paths.root)
    preset = PRESET_BY_ID.get(case_id)
    showcase = _load_showcase_entry(repo_root, case_id)

    if preset is None and showcase is None:
        return {
            "case_id": case_id,
            "kind": "unknown",
            "lint": None,
            "audio_path": None,
            "evaluation": None,
            "passed": False,
            "error": f"Unknown case id '{case_id}' (not found in PRESET_BY_ID or examples/showcase/catalog.json).",
        }

    if preset is not None and showcase is not None:
        kind = "preset+showcase"
    elif preset is not None:
        kind = "preset"
    else:
        kind = str(showcase.get("kind") or "showcase")

    static_issues: list[str] = []
    if preset is not None:
        recipe = dict(preset)
        compiled = compile_musician_recipe(recipe, prompt_lang="en")
        opts = compiled["engine_options"]
        creation_mode = str(recipe.get("creation_mode") or ("instrumental" if recipe.get("instrumental", True) else "vocal"))
        lint_prompt = compiled["prompt_en"]
        lint_lyrics = opts["lyrics"]
        lint_dur = float(recipe["duration"]) if recipe.get("duration") is not None else None
        lint_bpm = opts.get("bpm")
        lint_key = opts.get("keyscale")
        if creation_mode != "sfx":
            fit = analyze_structure_duration_fit(preset_to_modular(recipe))
            if fit.get("status") != "ok":
                static_issues.append(f"Structure/duration mismatch: {fit.get('en')}")
    else:
        assert showcase is not None
        recipe = _showcase_entry_to_recipe(showcase)
        creation_mode = recipe["creation_mode"]
        lint_prompt = str(showcase.get("prompt") or "")
        lint_lyrics = str(showcase.get("lyrics") or "")
        lint_dur = float(showcase["duration"]) if showcase.get("duration") is not None else None
        lint_bpm = recipe.get("bpm")
        lint_key = recipe.get("keyscale") or None
        opts = {
            "caption": lint_prompt,
            "lyrics": "" if creation_mode == "sfx" else lint_lyrics,
            "duration": lint_dur,
            "bpm": lint_bpm,
            "keyscale": lint_key,
            "timesignature": recipe.get("timesignature", 4),
            "seed": recipe.get("seed"),
            "language": None if (recipe.get("instrumental", True) or creation_mode == "sfx") else recipe.get("language"),
            "abc": False,
            "plan_caption": lint_prompt if creation_mode == "sfx" else None,
            "plan_caption_prompt": creation_mode == "sfx",
        }

    lint = lint_prompt_and_recipe(
        lint_prompt,
        lyrics=lint_lyrics,
        duration=lint_dur,
        creation_mode=creation_mode,
        bpm=lint_bpm,
        keyscale=lint_key,
        timesignature=opts.get("timesignature"),
        score_abc=str(opts.get("score") or ""),
        purity_profile=str(recipe.get("purity_profile") or infer_purity_profile(recipe)),
    )

    resolved_audio: Path | None = None
    meta: dict[str, Any] = {}

    if generate:
        if preset is None:
            return {
                "case_id": case_id,
                "kind": kind,
                "creation_mode": creation_mode,
                "lint": lint,
                "static_issues": static_issues,
                "audio_path": None,
                "evaluation": None,
                "passed": False,
                "error": f"--generate requires a Musician Preset ID in PRESET_BY_ID; '{case_id}' is only a catalog {kind}.",
            }
        is_sfx = creation_mode == "sfx"
        fmt = "wav" if is_sfx else "mp3"
        out_path = (
            Path(audio_path).expanduser().resolve()
            if audio_path
            else (mgr.paths.outputs_dir / "musician_samples" / f"{case_id}.{fmt}")
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        res = mgr.generate(
            caption=opts["caption"],
            output_path=out_path,
            lyrics=opts["lyrics"],
            duration=opts["duration"],
            bpm=opts["bpm"],
            keyscale=opts["keyscale"],
            timesignature=opts["timesignature"],
            seed=opts["seed"],
            language=opts["language"],
            abc=opts["abc"],
            plan_caption=opts.get("plan_caption"),
            plan_caption_prompt=bool(opts.get("plan_caption_prompt", False)),
            sampler=opts.get("sampler"),
            steps=opts.get("steps"),
            sampling=opts.get("sampling"),
            cfg_scale=opts.get("cfg_scale"),
            audio_format=out_path.suffix.lstrip(".").lower() or fmt,
            auto_start=True,
            save_metadata=True,
        )
        if is_sfx:
            process_sfx_audio(res.output_path, trim_silence=True, fade_edges=True, normalize=True)
        resolved_audio = res.output_path
        meta = res.to_dict()
    else:
        candidates: list[Path] = []
        if audio_path is not None:
            candidates.append(Path(audio_path).expanduser().resolve())
        else:
            samples_dir = mgr.paths.outputs_dir / "musician_samples"
            for ext in ("wav", "mp3", "flac"):
                candidates.append(samples_dir / f"{case_id}.{ext}")
            if showcase and isinstance(showcase.get("audio"), dict):
                fname = showcase["audio"].get("filename")
                if fname:
                    candidates.append(repo_root / "examples" / "showcase" / "audio" / fname)
            for ext in ("mp3", "wav", "flac"):
                candidates.append(repo_root / "examples" / "showcase" / "audio" / f"{case_id}.{ext}")

        for cand in candidates:
            if cand.is_file() and cand.stat().st_size > 256:
                resolved_audio = cand
                break

        if resolved_audio is not None:
            sidecar = resolved_audio.with_suffix(".meta.json")
            if sidecar.is_file():
                try:
                    meta = json.loads(sidecar.read_text(encoding="utf-8"))
                except Exception:
                    meta = {}
            if not meta and showcase is not None:
                meta = {
                    "plan": showcase.get("plan") or {},
                    "duration_seconds": showcase.get("duration_seconds"),
                    "elapsed_seconds": showcase.get("elapsed_seconds"),
                }

    evaluation: dict[str, Any] | None = None
    if resolved_audio is not None:
        if creation_mode == "sfx":
            evaluation = evaluate_sfx_track(recipe, resolved_audio, meta)
        else:
            evaluation = evaluate_track(recipe, resolved_audio, meta, models_dir=mgr.paths.models_dir)
    else:
        static_issues.append(f"Audio file not found for case '{case_id}'; supply --audio <path> or --generate.")

    passed = bool(
        lint["passed"]
        and not static_issues
        and evaluation is not None
        and evaluation.get("passed", False)
    )
    return {
        "case_id": case_id,
        "kind": kind,
        "creation_mode": creation_mode,
        "lint": lint,
        "static_issues": static_issues,
        "audio_path": str(resolved_audio) if resolved_audio else None,
        "evaluation": evaluation,
        "passed": passed,
    }
