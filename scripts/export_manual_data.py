#!/usr/bin/env python3
"""Export structured bilingual Tape Deck V9.1 manual data for slassgear-home.

Reads authoritative data directly from:
  - ``tape_deck.knowledge.get_knowledge_payload()``
  - ``tape_deck.musician`` catalog (presets, inline variants, ensembles, blocks, mixing FX, categories, moods)
  - ``slassgear-home/content/music-preset-samples.json`` (SHA-256 verified preset & variant audio manifest)
  - ``slassgear-home/content/music-library.json`` (online showcase catalog)

Writes a self-contained JSON payload to:
  ``slassgear-home/content/tape-deck-manual-data.json``

Usage:
  cd tape-deck && PYTHONPATH=src python3 scripts/export_manual_data.py
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

WORKSPACE_ROOT = REPO_ROOT.parent
DEFAULT_SAMPLES_JSON = WORKSPACE_ROOT / "slassgear-home" / "content" / "music-preset-samples.json"
DEFAULT_LIBRARY_JSON = WORKSPACE_ROOT / "slassgear-home" / "content" / "music-library.json"
DEFAULT_OUTPUT_JSON = WORKSPACE_ROOT / "slassgear-home" / "content" / "tape-deck-manual-data.json"

_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
_AUDIO_PATH_RE = re.compile(r"^/assets/music/[a-f0-9]{64}\.(?:mp3|wav|flac|ogg)$")


FEATURED_SPECS: tuple[dict[str, Any], ...] = (
    {
        "id": "08-lofi-tokyo-rain",
        "group": "quick-instrumental",
        "group_label": {
            "zh-CN": "快速创作 · 纯音乐氛围",
            "en": "Quick Create · Instrumental",
        },
        "mode": "quick",
        "badge": {"zh-CN": "快速 · 纯音乐", "en": "Quick · Instrumental"},
        "extra_tags": ["Lo-fi", "Rhodes", "Rain", "Tape Flutter"],
        "notes": {
            "zh-CN": "演示「快速创作」最省心的纯音乐起步：在双行 ComposerBox 保持纯音乐模式，选用深夜东京雨窗预设（66 BPM / D minor / 90s），无需调整求解器即可生成温暖的磁带颤音与弹簧混响 Lofi 氛围。",
            "en": "Demonstrates the simplest Quick Create instrumental flow: keep Instrumental selected in the two-row ComposerBox with Late-Night Tokyo Rain (66 BPM / D minor / 90s) for warm tape-flutter Rhodes and spring reverb without touching solver knobs.",
        },
    },
    {
        "id": "21-guofeng-vocal-zh",
        "group": "quick-vocal",
        "group_label": {
            "zh-CN": "快速创作 · 引导式人声",
            "en": "Quick Create · Vocal",
        },
        "mode": "quick",
        "badge": {"zh-CN": "快速 · 中文人声", "en": "Quick · Mandarin Vocal"},
        "extra_tags": ["Mandarin Vocal", "Guofeng", "10 Sections", "Guzheng"],
        "notes": {
            "zh-CN": "演示中文人声歌曲标准范式：在 ComposerBox 第 1 行切至「人声」并锁定中文语种，采用完整 10 段骨架（含双副歌、桥段与终副歌，每行 7–14 字且完整写出重复副歌）与 135s 呼吸时长，古筝竹笛与弦乐自然托起温柔女声。",
            "en": "Reference Mandarin vocal structure: switch to Vocal in ComposerBox Row 1 and use the full 10-section skeleton (explicit dual choruses, bridge, and final chorus, 7–14 Chinese chars per line) at 135s so guzheng, dizi flute, and strings carry natural phrasing.",
        },
    },
    {
        "id": "37-sfx-cinema-boom-braam",
        "group": "quick-sfx",
        "group_label": {
            "zh-CN": "快速创作 · 影视音效 SFX",
            "en": "Quick Create · Film SFX",
        },
        "mode": "quick",
        "badge": {"zh-CN": "极速 · 影视 SFX", "en": "Fast · Film SFX"},
        "extra_tags": ["Film SFX", "Braam", "Auto DSP", "abc=False"],
        "notes": {
            "zh-CN": "演示 4 秒极速影视 SFX 通道：切至 SFX 模式自动强制 abc=False 与 lock_plan_caption=True，按 Attack → Body → Tail 三段包络渲染，并自动完成 -45 dBFS 静音裁切、5ms/35ms 边缘微淡化与 -1 dBFS 峰值归一化。",
            "en": "Showcases the ~4s Film SFX pipeline: SFX mode enforces abc=False and lock_plan_caption=True with an Attack -> Body -> Tail envelope, followed by automatic -45 dBFS silence trim, 5ms/35ms edge fades, and -1 dBFS peak normalization.",
        },
    },
    {
        "id": "70-kage-cyber-ninja-8bit",
        "group": "musician-8bit-kage",
        "group_label": {
            "zh-CN": "音乐家 · 8-bit KAGE 主原型与子变体",
            "en": "Musician · 8-bit KAGE & Inline Variants",
        },
        "mode": "musician",
        "badge": {"zh-CN": "音乐家 · 纯硬件 NES", "en": "Musician · Pure NES 2A03"},
        "extra_tags": ["NES 2A03", "Locked Chip", "Loop Mode", "D Dorian"],
        "notes": {
            "zh-CN": "展示「音乐家」严格纯硬件 8-bit 配方（nes-2a03-pure + lock_plan_caption=True + loop_mode=True）：156 BPM D 多利亚忍者关卡循环，单声道干声直出并通过 5 传感芯片硬件纯净度门禁（零现代底鼓与立体声混响渗入）。",
            "en": "Flagship strict-hardware 8-bit Musician recipe (nes-2a03-pure + lock_plan_caption=True + loop_mode=True): 156 BPM D Dorian ninja stage loop with raw monophonic dry console output calibrated against the 5-sensor chiptune hardware purity gate.",
        },
    },
    {
        "id": "70-kage-cyber-ninja-8bit@boss-phrygian",
        "group": "musician-8bit-kage",
        "group_label": {
            "zh-CN": "音乐家 · 8-bit KAGE 主原型与子变体",
            "en": "Musician · 8-bit KAGE & Inline Variants",
        },
        "mode": "musician",
        "badge": {"zh-CN": "变体 · 弗里吉亚 Boss", "en": "Variant · E Phrygian Boss"},
        "extra_tags": ["Inline Variant", "E Phrygian", "Hirajoshi", "Boss Loop"],
        "notes": {
            "zh-CN": "同一主原型的内联子变体：在保留 NES 2A03 纯干五通道硬件基因的前提下，将调式切至 E 弗里吉亚（Em-F-G-F-Em）+ 日本平调子半音锐刺、速度调整为 150 BPM，一键从关卡主题切换为暗夜忍术 Boss 战。",
            "en": "Inline sub-variant of the KAGE archetype: preserves dry 5-channel NES 2A03 hardware purity while shifting to E Phrygian (Em-F-G-F-Em) + Japanese Hirajoshi semitone tension at 150 BPM for an instant dark shinobi boss theme.",
        },
    },
    {
        "id": "70-kage-cyber-ninja-8bit@hd-stereo",
        "group": "musician-8bit-kage",
        "group_label": {
            "zh-CN": "音乐家 · 8-bit KAGE 主原型与子变体",
            "en": "Musician · 8-bit KAGE & Inline Variants",
        },
        "mode": "musician",
        "badge": {"zh-CN": "变体 · HD 轻立体声", "en": "Variant · HD Light Stereo"},
        "extra_tags": ["Inline Variant", "HD Stereo", "Unlocked Caption", "DPCM"],
        "notes": {
            "zh-CN": "对比纯干单声道原版：该子变体将 lock_plan_caption 设为 False 并加入轻复古立体声房润与双声部方波八度/三度和声，呈现类似经典游戏 HD 原声合集的宽阔听感，直观展示内联变体的音色跨度。",
            "en": "Contrasts directly with the raw mono archetype: unlocks plan_caption and adds subtle retro stereo room bloom plus dual-square octave/third harmonies for an HD remaster OST feel, illustrating inline variant range.",
        },
    },
    {
        "id": "64-jrpg-royal-road-overworld",
        "group": "musician-jrpg",
        "group_label": {
            "zh-CN": "音乐家 · JRPG 多段循环编曲",
            "en": "Musician · JRPG Multi-Stage Loop",
        },
        "mode": "musician",
        "badge": {"zh-CN": "音乐家 · 游戏 BGM", "en": "Musician · Game BGM"},
        "extra_tags": ["JRPG", "Royal Road IV-V-iii-vi", "Chamber Clarity", "Loop Mode"],
        "notes": {
            "zh-CN": "展示全新「游戏 BGM」分类与 Master-Detail 多段循环编排：以 IV-V-iii-vi 王道进行为核心，组合独奏小提琴、SNES 铜管长笛、活跃八分音符电贝斯与去电影化的透明室内乐声场，在 `stage-row` + `active-stage-panel` 中清晰编排 Hook A1/A2 → Turnaround B → Loop Return。",
            "en": "Highlights the Game BGM category and Master-Detail section workflow: IV-V-iii-vi Royal Road progression pairing solo violin, SNES brass/flute, active 8th-note bass, and transparent chamber clarity across Hook A1/A2 -> Turnaround B -> Loop Return.",
        },
    },
    {
        "id": "13-orchestra-epic-symphony",
        "group": "musician-orchestra",
        "group_label": {
            "zh-CN": "音乐家 · 史诗管弦与高阶渲染",
            "en": "Musician · Epic Orchestral & Advanced Rendering",
        },
        "mode": "musician",
        "badge": {"zh-CN": "音乐家 · 史诗交响", "en": "Musician · Epic Orchestra"},
        "extra_tags": ["Orchestra", "6-Stage Arc", "120s", "High Quality"],
        "notes": {
            "zh-CN": "对应 US-5 典型多段交响大弧线（86 BPM / A minor / 120s / 6 段落）：演示整曲积木定基调 + Master-Detail 分段配器递增（从静谧前奏推进至全编铜管定音鼓高潮），以及用 ComposerBox 右侧齿轮切换高档 euler50（50 NFE）精修管弦泛音。",
            "en": "Corresponds to US-5's full cinematic symphony arc (86 BPM / A minor / 120s / 6 stages): combines Global Blocks with per-section escalation in Master-Detail and showcases switching to High quality (euler50 / 50 NFE) via the ComposerBox gear icon for fine orchestral overtones.",
        },
    },
    {
        "id": "03-8bit-boss-battle",
        "group": "reverse-8bit-comparison",
        "group_label": {
            "zh-CN": "逆向对比 · 自由 8-bit vs 纯硬件锁词芯片",
            "en": "Reverse & Purity Comparison · Freeform vs Pure Hardware 8-bit",
        },
        "mode": "reverse",
        "badge": {"zh-CN": "对比 A · 现代融合 8-bit", "en": "Compare A · Freeform 8-bit"},
        "extra_tags": ["Comparison A", "Unlocked Caption", "154 BPM", "E Minor"],
        "notes": {
            "zh-CN": "与同源锁词变体 `@dungeon-locked` 构成 A/B 听感对照，也是歌曲逆向「跨界混搭 / 风格微调」的理想起点：未锁 plan_caption（False），允许引擎自由发挥更具现代冲劲的 8-bit 摇滚打击感与宽动态。",
            "en": "Paired with `@dungeon-locked` for A/B comparison and ideal as a Song Reverse reference: keeps lock_plan_caption=False so the engine freely blends punchy modern transient energy with classic 8-bit boss melody.",
        },
    },
    {
        "id": "03-8bit-boss-battle@dungeon-locked",
        "group": "reverse-8bit-comparison",
        "group_label": {
            "zh-CN": "逆向对比 · 自由 8-bit vs 纯硬件锁词芯片",
            "en": "Reverse & Purity Comparison · Freeform vs Pure Hardware 8-bit",
        },
        "mode": "reverse",
        "badge": {"zh-CN": "对比 B · 纯硬件锁词", "en": "Compare B · Pure Hardware Lock"},
        "extra_tags": ["Comparison B", "Locked Caption", "nes-2a03-pure", "156 BPM"],
        "notes": {
            "zh-CN": "对比上一首自由版：开启 lock_plan_caption=True 与 loop_mode=True（loop_penalty=1.18），以 12.5% 窄脉冲波 + 双声部巴洛克对位 + 高频 15-bit LFSR 噪声还原纯单声道干声红白机地牢 Boss 战，展示锁词与纯硬件门禁的声学差异。",
            "en": "Direct A/B counterpart to the freeform version: enables lock_plan_caption=True and loop_mode=True (loop_penalty=1.18) with 12.5% narrow pulse lead, baroque square counterpoint, and dry mono 15-bit LFSR percussion to demonstrate pure-hardware discipline.",
        },
    },
    {
        "id": "76-soulsborne-latin-choir-boss",
        "group": "game-ost-vocal",
        "group_label": {
            "zh-CN": "进阶亮点 · 游戏 OST 史诗合唱与造语人声",
            "en": "Bonus Highlights · Game OST Choir & Conlang Vocals",
        },
        "mode": "musician",
        "badge": {"zh-CN": "游戏 OST · 拉丁圣咏", "en": "Game OST · Latin Choir"},
        "extra_tags": ["Soulsborne", "3/4 Waltz", "Latin SATB Choir", "Pipe Organ"],
        "notes": {
            "zh-CN": "展示 3/4 拍（timesignature=3）与拟拉丁语 SATB 混声圣咏合唱：结合哥特管风琴、悲泣独奏小提琴、急促跳弓弦乐与宏大教堂混响，证明 Tape Deck 不止能唱流行歌，也能胜任魂系 Boss 战终审史诗配乐。",
            "en": "Showcases 3/4 waltz meter (timesignature=3) with liturgical Latin SATB choir, gothic pipe organ, weeping solo violin, fierce spiccato strings, and cathedral reverb—demonstrating vocal orchestration far beyond standard pop.",
        },
    },
    {
        "id": "74-nier-conlang-vocalise",
        "group": "game-ost-vocal",
        "group_label": {
            "zh-CN": "进阶亮点 · 游戏 OST 史诗合唱与造语人声",
            "en": "Bonus Highlights · Game OST Choir & Conlang Vocals",
        },
        "mode": "musician",
        "badge": {"zh-CN": "游戏 OST · 空灵造语", "en": "Game OST · Conlang Vocalise"},
        "extra_tags": ["NieR Feel", "Conlang Soprano", "Nylon Guitar", "Cathedral Reverb"],
        "notes": {
            "zh-CN": "展示诗意混沌语（Conlang）空灵女高音吟唱技法：通过精心设计的元音音节歌词配合尼龙古典吉他、室内弦乐与大教堂空间混响，营造跨纪元废土叙事游戏原声的独特情绪张力。",
            "en": "Demonstrates poetic invented phonetic conlang soprano vocalise paired with nylon classical guitar, intimate chamber strings, and cathedral reverb for poignant wasteland narrative game OST writing.",
        },
    },
)


def _format_recipe_summary(resolved: dict[str, Any]) -> dict[str, str]:
    instruments = resolved.get("instruments") or {}
    lead = list(instruments.get("lead") or [])
    harmony = list(instruments.get("harmony") or [])
    bass = list(instruments.get("bass") or [])
    rhythm = list(instruments.get("rhythm") or [])
    mixing = list(resolved.get("mixing_post") or [])

    core_inst = [item for item in (lead[:2] + harmony[:1] + bass[:1] + rhythm[:1]) if item]
    inst_str = ", ".join(core_inst) if core_inst else "Custom ensemble"
    mix_str = ", ".join(mixing[:2]) if mixing else ""

    flags_en: list[str] = []
    flags_zh: list[str] = []
    if resolved.get("lock_plan_caption") is True:
        flags_en.append("lock_plan_caption=True")
        flags_zh.append("锁词 lock_plan_caption")
    if resolved.get("loop_mode") is True:
        flags_en.append("loop_mode=True")
        flags_zh.append("循环模式 loop_mode")
    if resolved.get("purity_profile") and resolved.get("purity_profile") != "none":
        prof = str(resolved["purity_profile"])
        flags_en.append(f"purity={prof}")
        flags_zh.append(f"硬件门禁 {prof}")

    en_parts = [f"Instrumentation: {inst_str}"]
    if mix_str:
        en_parts.append(f"Mix: {mix_str}")
    if flags_en:
        en_parts.append("Flags: " + ", ".join(flags_en))

    zh_parts = [f"核心配器：{inst_str}"]
    if mix_str:
        zh_parts.append(f"混音处理：{mix_str}")
    if flags_zh:
        zh_parts.append("关键开关：" + " · ".join(flags_zh))

    return {
        "zh-CN": "；".join(zh_parts),
        "en": " | ".join(en_parts),
    }


def build_manual_data(
    *,
    samples_json: Path = DEFAULT_SAMPLES_JSON,
    library_json: Path = DEFAULT_LIBRARY_JSON,
) -> dict[str, Any]:
    from tape_deck.knowledge import get_knowledge_payload
    from tape_deck.musician import (
        ENSEMBLE_KITS,
        MOOD_COLORS,
        MUSICIAN_CATEGORIES,
        MUSICIAN_PALETTES,
        MUSICIAN_PRESETS,
        PRESET_BY_ID,
        iter_all_preset_variants,
        resolve_preset_variant,
    )

    knowledge = get_knowledge_payload()
    samples_raw = json.loads(samples_json.read_text(encoding="utf-8"))
    samples_map: dict[str, dict[str, Any]] = samples_raw.get("presets") or {}
    library_raw = json.loads(library_json.read_text(encoding="utf-8"))
    library_entries: list[dict[str, Any]] = library_raw.get("entries") or []

    all_recipes = list(iter_all_preset_variants(MUSICIAN_PRESETS))
    preset_count = len(MUSICIAN_PRESETS)
    total_recipe_count = len(all_recipes)
    variant_count = total_recipe_count - preset_count
    sfx_recipe_count = sum(1 for p, _, _ in all_recipes if p.get("creation_mode") == "sfx")
    music_recipe_count = total_recipe_count - sfx_recipe_count
    block_count = sum(len(v) for v in (MUSICIAN_PALETTES.get("instruments") or {}).values())
    mixing_fx_count = len(MUSICIAN_PALETTES.get("mixing_post") or [])

    category_by_key = {c["key"]: c for c in MUSICIAN_CATEGORIES}
    mood_by_id = {m["id"]: m for m in MOOD_COLORS}

    featured_examples: list[dict[str, Any]] = []
    for spec in FEATURED_SPECS:
        full_id = spec["id"]
        if "@" in full_id:
            base_id, variant_id = full_id.split("@", 1)
        else:
            base_id, variant_id = full_id, None

        if base_id not in PRESET_BY_ID:
            raise KeyError(f"Featured preset {base_id!r} not found in PRESET_BY_ID")

        base_preset = PRESET_BY_ID[base_id]
        resolved = resolve_preset_variant(base_preset, variant_id) if variant_id else base_preset

        sample_rec = samples_map.get(full_id)
        if not isinstance(sample_rec, dict):
            raise KeyError(f"Featured example {full_id!r} missing from {samples_json}")

        audio_path = str(sample_rec.get("path") or "")
        audio_sha256 = str(sample_rec.get("sha256") or "")
        audio_size = int(sample_rec.get("size") or 0)
        audio_format = str(sample_rec.get("format") or "mp3").lower()
        if not _SHA256_RE.match(audio_sha256) or not _AUDIO_PATH_RE.match(audio_path):
            raise ValueError(
                f"Invalid audio manifest record for {full_id!r}: path={audio_path!r}, sha256={audio_sha256!r}"
            )
        if audio_path != f"/assets/music/{audio_sha256}.{audio_format}":
            raise ValueError(f"Audio path/sha256 mismatch for {full_id!r}: {audio_path!r}")

        cat_key = str(resolved.get("category") or "")
        cat_obj = category_by_key.get(cat_key) or {}
        cat_name = cat_obj.get("name") or {"zh-CN": cat_key, "en": cat_key}

        sections = [str(s.get("tag") or "").strip() for s in (resolved.get("sections") or []) if s.get("tag")]
        mood_ids = list(resolved.get("mood_tags") or [])
        mood_labels_en = [str((mood_by_id.get(mid) or {}).get("name", {}).get("en") or mid) for mid in mood_ids]

        variants_info = []
        for v in base_preset.get("variants") or []:
            vid = str(v.get("id") or "default")
            audio_key = base_id if vid == "default" else f"{base_id}@{vid}"
            variants_info.append(
                {
                    "id": vid,
                    "audio_key": audio_key,
                    "label": v.get("label") or v.get("name") or {"zh-CN": vid, "en": vid},
                }
            )

        creation_mode = str(
            resolved.get("creation_mode") or ("instrumental" if resolved.get("instrumental", True) else "vocal")
        )
        title_obj = resolved.get("name") or {"zh-CN": full_id, "en": full_id}
        summary_obj = resolved.get("summary") or {"zh-CN": "", "en": ""}

        featured_examples.append(
            {
                "id": full_id,
                "base_preset_id": base_id,
                "variant_id": variant_id,
                "group": spec["group"],
                "group_label": spec["group_label"],
                "mode": spec["mode"],
                "creation_mode": creation_mode,
                "badge": spec["badge"],
                "title": {
                    "zh-CN": str(title_obj.get("zh-CN") or full_id),
                    "en": str(title_obj.get("en") or full_id),
                },
                "summary": {
                    "zh-CN": str(summary_obj.get("zh-CN") or ""),
                    "en": str(summary_obj.get("en") or ""),
                },
                "category": cat_key,
                "category_label": {
                    "zh-CN": str(cat_name.get("zh-CN") or cat_key),
                    "en": str(cat_name.get("en") or cat_key),
                },
                "bpm": resolved.get("bpm"),
                "keyscale": str(resolved.get("keyscale") or ""),
                "timesignature": resolved.get("timesignature", 4),
                "duration": resolved.get("duration"),
                "loop_mode": bool(resolved.get("loop_mode", False)),
                "lock_plan_caption": bool(resolved.get("lock_plan_caption", False)),
                "purity_profile": resolved.get("purity_profile"),
                "audio_path": audio_path,
                "audio_sha256": audio_sha256,
                "audio_size": audio_size,
                "audio_format": audio_format,
                "tags": list(dict.fromkeys([*spec["extra_tags"], *mood_labels_en])),
                "mood_tags": mood_ids,
                "stages": sections,
                "stage_count": len(sections),
                "instruments": resolved.get("instruments") or {},
                "mixing_post": list(resolved.get("mixing_post") or []),
                "recipe_summary": _format_recipe_summary(resolved),
                "notes": spec["notes"],
                "available_variants": variants_info,
            }
        )

    return {
        "version": knowledge["version"],
        "generated_from": {
            "script": "tape-deck/scripts/export_manual_data.py",
            "knowledge_module": "tape_deck.knowledge.get_knowledge_payload",
            "knowledge_version": knowledge["version"],
            "samples_manifest": samples_json.name,
            "samples_model": samples_raw.get("model"),
            "library_manifest": library_json.name,
        },
        "catalog_stats": {
            "preset_count": preset_count,
            "variant_count": variant_count,
            "total_recipe_count": total_recipe_count,
            "music_recipe_count": music_recipe_count,
            "sfx_recipe_count": sfx_recipe_count,
            "ensemble_count": len(ENSEMBLE_KITS),
            "block_count": block_count,
            "mixing_fx_count": mixing_fx_count,
            "category_count": len(MUSICIAN_CATEGORIES),
            "mood_count": len(MOOD_COLORS),
            "online_showcase_count": len(library_entries),
            "preset_audio_sample_count": len(samples_map),
            "featured_example_count": len(featured_examples),
        },
        "categories": [
            {
                "key": c["key"],
                "name": c["name"],
                "description": c.get("description") or {"zh-CN": "", "en": ""},
            }
            for c in MUSICIAN_CATEGORIES
        ],
        "moods": [
            {
                "id": m["id"],
                "name": m["name"],
                "accent": m.get("accent") or "",
            }
            for m in MOOD_COLORS
        ],
        "quick_start": knowledge["quick_start"],
        "user_stories": knowledge["user_stories"],
        "ace_params": knowledge["ace_params"],
        "modes_guide": knowledge["modes_guide"],
        "structure_guide": knowledge["structure_guide"],
        "qa_rules": knowledge["qa_rules"],
        "qa_benchmarks": knowledge["qa_benchmarks"],
        "sources": knowledge["sources"],
        "featured_examples": featured_examples,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export Tape Deck V9.1 manual data JSON for slassgear-home.")
    parser.add_argument("--samples-json", type=Path, default=DEFAULT_SAMPLES_JSON)
    parser.add_argument("--library-json", type=Path, default=DEFAULT_LIBRARY_JSON)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_JSON)
    args = parser.parse_args(argv)

    payload = build_manual_data(samples_json=args.samples_json, library_json=args.library_json)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    stats = payload["catalog_stats"]
    print(
        f"Exported Tape Deck V{payload['version']} manual data -> {args.output}\n"
        f"  presets={stats['preset_count']}, variants={stats['variant_count']}, "
        f"total_recipes={stats['total_recipe_count']} (music={stats['music_recipe_count']}, sfx={stats['sfx_recipe_count']})\n"
        f"  ensembles={stats['ensemble_count']}, blocks={stats['block_count']}, mixing_fx={stats['mixing_fx_count']}, "
        f"categories={stats['category_count']}, moods={stats['mood_count']}\n"
        f"  online_showcase={stats['online_showcase_count']}, preset_samples={stats['preset_audio_sample_count']}, "
        f"featured_examples={stats['featured_example_count']}\n"
        f"  sections: quick_start={len(payload['quick_start'])}, user_stories={len(payload['user_stories'])}, "
        f"ace_params={len(payload['ace_params'])}, modes_guide={len(payload['modes_guide'])}, "
        f"structure_guide={len(payload['structure_guide'])}, qa_rules={len(payload['qa_rules'])}, "
        f"sources={len(payload['sources'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
