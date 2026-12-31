"""V7.3 Catalog Expansion: 3 Dedicated Locked-Caption 8-Bit Chiptune Presets (61–63, bringing total to 63 = 57 Music + 6 SFX).

These presets enable `lock_plan_caption: True` so LM Stage 1a preserves exact hardware sound-chip
channel instrumentation (NES 2A03 5-channel & Game Boy DMG 4-channel) without rewriting into acoustic
instruments, while keeping existing `01`–`04` retro presets unlocked (`lock_plan_caption: False`).
"""

from __future__ import annotations

from typing import Any

V73_INSTRUMENTS: dict[str, list[dict[str, Any]]] = {
    "lead": [
        {
            "en": "NES 2A03 50% pulse-wave lead channel",
            "zh-CN": "NES 2A03 50% 占空比脉冲波主奏声道",
            "ensembles": ["nes-2a03-chip"],
            "family": "retro-chip",
        },
        {
            "en": "12.5% narrow pulse-wave baroque lead",
            "zh-CN": "12.5% 窄脉冲波巴洛克尖锐主奏",
            "ensembles": ["nes-2a03-chip"],
            "family": "retro-chip",
        },
        {
            "en": "Game Boy DMG 50% square-wave melody channel",
            "zh-CN": "Game Boy DMG 50% 方波主旋律声道",
            "ensembles": ["nes-2a03-chip"],
            "family": "retro-chip",
        },
    ],
    "harmony": [
        {
            "en": "NES 2A03 25% square-wave counter-melody and rapid arpeggios",
            "zh-CN": "NES 2A03 25% 方波对位声部与极速琶音",
            "ensembles": ["nes-2a03-chip"],
            "family": "retro-chip",
        },
        {
            "en": "dual square-wave baroque counterpoint arpeggios",
            "zh-CN": "双声部方波巴洛克对位琶音",
            "ensembles": ["nes-2a03-chip"],
            "family": "retro-chip",
        },
        {
            "en": "Game Boy 25% pulse-wave arpeggio harmony",
            "zh-CN": "Game Boy 25% 脉冲波琶音和声",
            "ensembles": ["nes-2a03-chip"],
            "family": "retro-chip",
        },
    ],
    "bass": [
        {
            "en": "NES 2A03 quantized triangle-wave bass channel",
            "zh-CN": "NES 2A03 量化三角波低音声道",
            "ensembles": ["nes-2a03-chip"],
            "family": "retro-chip",
        },
        {
            "en": "rapid 16th-note triangle-wave bassline",
            "zh-CN": "高速十六分音符三角波低音线",
            "ensembles": ["nes-2a03-chip"],
            "family": "retro-chip",
        },
        {
            "en": "Game Boy 4-bit wavetable bass channel",
            "zh-CN": "Game Boy 4-bit 波表低音声道",
            "ensembles": ["nes-2a03-chip"],
            "family": "retro-chip",
        },
    ],
    "rhythm": [
        {
            "en": "NES 2A03 15-bit LFSR noise-channel ticks and triangle pitch-drop chip pulse",
            "zh-CN": "NES 2A03 15-bit LFSR 噪声通道节拍与三角波俯冲脉冲",
            "ensembles": ["nes-2a03-chip"],
            "family": "retro-chip",
        },
        {
            "en": "rapid 8-bit 15-bit LFSR noise-channel ticks and triangle pitch-drop chip pulse",
            "zh-CN": "高速 8-bit 15-bit LFSR 噪声通道节拍与三角波俯冲脉冲",
            "ensembles": ["nes-2a03-chip"],
            "family": "retro-chip",
        },
        {
            "en": "crisp lo-fi Game Boy LFSR noise-channel ticks and chip pulse",
            "zh-CN": "清脆复古 Game Boy LFSR 噪声通道节拍与芯片脉冲",
            "ensembles": ["nes-2a03-chip"],
            "family": "retro-chip",
        },
    ],
    "texture": [
        {
            "en": "strictly monophonic raw dry NES hardware chip output with zero acoustic instruments",
            "zh-CN": "纯单声道干声 NES 硬件芯片直出（零原声乐器）",
            "ensembles": ["nes-2a03-chip"],
            "family": "retro-chip",
        },
        {
            "en": "sharp 8-bit chip octave stabs and duty-cycle sweeps",
            "zh-CN": "凌厉 8-bit 芯片八度重音与占空比扫描",
            "ensembles": ["nes-2a03-chip"],
            "family": "retro-chip",
        },
        {
            "en": "delicate handheld DMG pitch-bend shimmer accents",
            "zh-CN": "清透掌机 DMG 弯音微光点缀",
            "ensembles": ["nes-2a03-chip"],
            "family": "retro-chip",
        },
    ],
}

V73_ATMOSPHERES: list[dict[str, Any]] = [
    {
        "en": "authentic 1986 8-bit Famicom hardware CRT adventure stage",
        "zh-CN": "纯正 1986 红白机硬件 CRT 像素冒险关卡",
    },
    {
        "en": "candle-lit 8-bit gothic pixel castle clocktower boss chamber",
        "zh-CN": "烛火摇曳的 8-bit 暗黑哥特钟楼 Boss 决战厅",
    },
    {
        "en": "dot-matrix green monochrome Game Boy handheld dreamscape stage",
        "zh-CN": "点阵绿屏 Game Boy 掌机奇幻梦境关卡",
    },
]

# 3 New Dedicated Locked-Caption 8-Bit Presets (61–63, total = 63 = 57 Music + 6 SFX)
V73_PRESETS: list[dict[str, Any]] = [
    {
        "id": "61-8bit-nes-pure-chip",
        "category": "game-retro",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "loop_mode": True,
        "icon": "gamepad",
        "ensemble_id": "nes-2a03-chip",
        "purity_profile": "nes-2a03-pure",
        "mode_flavor": "ionian",
        "motif": {
            "en": "rapid staccato 16th-note baroque arpeggio motif",
            "zh-CN": "高速十六分音符巴洛克跳音琶音动机",
        },
        "name": {
            "zh-CN": "8-bit 纯血红白机 · 锁词芯片 (NES 2A03)",
            "en": "8-Bit Pure NES 2A03 · Locked Chip",
        },
        "summary": {
            "zh-CN": "136 BPM 纯正 5 声道 NES 2A03 硬件芯片循环 BGM，开启 lock_plan_caption 锁词防止改写原声乐器：脉冲波主奏、方波对位、三角波低音与 15-bit LFSR 噪声脉冲。",
            "en": "136 BPM authentic locked 5-channel NES 2A03 hardware chiptune loop (lock_plan_caption=True) with pulse lead, square counter-melody, triangle bass, 15-bit LFSR noise-channel ticks, and zero acoustic instruments.",
        },
        "accent": "#22c55e",
        "style": {
            "zh-CN": "纯正 5 声道 NES 2A03 硬件直出 8-bit 红白机芯片循环配乐（纯单声道干声直出，零原声乐器）",
            "en": "Authentic locked 5-channel NES 2A03 hardware 8-bit chiptune game BGM loop, strictly monophonic raw dry console chip output with zero acoustic instruments",
        },
        "instruments": {
            "lead": ["NES 2A03 50% pulse-wave lead channel"],
            "harmony": ["NES 2A03 25% square-wave counter-melody and rapid arpeggios"],
            "bass": ["NES 2A03 quantized triangle-wave bass channel"],
            "rhythm": ["NES 2A03 15-bit LFSR noise-channel ticks and triangle pitch-drop chip pulse"],
            "texture": ["strictly monophonic raw dry NES hardware chip output with zero acoustic instruments"],
        },
        "emotion": {
            "zh-CN": "纯粹、明快、热血与怀旧红白机冒险活力",
            "en": "heroic, crisp, playful, nostalgic, and authentic 8-bit arcade adventure energy",
        },
        "dynamic_arc": {
            "zh-CN": "干爽纯硬件脉冲波主旋律即刻破题，25% 方波对位与极速琶音叠加，三角波跃动过门后满血干声回扣开头无缝循环",
            "en": "immediate catchy 4-bar pulse-wave hook on strictly monophonic raw dry console chip output, layered square-wave counter-melody and fast arpeggios, crisp triangle-bass turnaround, and seamless high-energy loop return",
        },
        "atmosphere": {
            "zh-CN": "纯正 1986 红白机硬件 CRT 像素冒险关卡",
            "en": "authentic 1986 8-bit Famicom hardware CRT adventure stage",
        },
        "mixing_post": [
            "authentic dry console chip acoustics",
            "raw dry hardware console chip transient",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 136,
        "keyscale": "C major",
        "timesignature": 4,
        "duration": 60,
        "abc": False,
        "lock_plan_caption": True,
        "loop_penalty": 1.18,
        "music_temperature": 0.95,
        "seed": 7901,
        "sections": [
            {"tag": "Hook A1", "cue": "immediate dry NES 2A03 50% pulse-wave main hook with quantized triangle bass", "lyrics": ""},
            {"tag": "Hook A2", "cue": "layered 25% square-wave counter-melody, rapid chip arpeggios and crisp 15-bit LFSR noise-channel ticks", "lyrics": ""},
            {"tag": "Turnaround B", "cue": "virtuoso 16th-note chip arpeggio bridge over bouncing triangle bassline", "lyrics": ""},
            {"tag": "Loop Return", "cue": "full 5-channel NES 2A03 dry monophonic hardware climax locking seamlessly into opening loop", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": False, "vocal": False},
    },
    {
        "id": "62-8bit-dungeon-boss-locked",
        "category": "game-retro",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "loop_mode": True,
        "icon": "swords",
        "ensemble_id": "nes-2a03-chip",
        "purity_profile": "nes-2a03-pure",
        "mode_flavor": "harmonic-minor",
        "motif": {
            "en": "rapid staccato 16th-note baroque arpeggio motif",
            "zh-CN": "高速十六分音符巴洛克跳音琶音动机",
        },
        "name": {
            "zh-CN": "8-bit 暗黑巴洛克 Boss 战 · 锁词芯片",
            "en": "8-Bit Gothic Baroque Boss · Locked Chip",
        },
        "summary": {
            "zh-CN": "156 BPM 暗黑巴洛克 8-bit 锁词 Boss 战循环（恶魔城风格逆向），12.5% 窄脉冲波尖锐主奏、双声部方波巴洛克对位、极速三角波低音与高频 LFSR 噪声脉冲。",
            "en": "156 BPM locked aggressive dark baroque 8-bit dungeon boss battle loop (Castlevania style reverse, lock_plan_caption=True) with 12.5% narrow pulse lead, dual square baroque counterpoint arpeggios, rapid triangle bass, and rapid 15-bit LFSR noise-channel ticks.",
        },
        "accent": "#dc2626",
        "style": {
            "zh-CN": "暗黑巴洛克风格纯硬件 8-bit Boss 战锁词芯片循环配乐（纯单声道干声直出，零原声乐器）",
            "en": "Aggressive dark baroque locked-hardware 8-bit NES gothic dungeon boss battle chiptune loop, strictly monophonic raw dry console chip output with zero acoustic instruments",
        },
        "instruments": {
            "lead": ["12.5% narrow pulse-wave baroque lead"],
            "harmony": ["dual square-wave baroque counterpoint arpeggios"],
            "bass": ["rapid 16th-note triangle-wave bassline"],
            "rhythm": ["rapid 8-bit 15-bit LFSR noise-channel ticks and triangle pitch-drop chip pulse"],
            "texture": ["sharp 8-bit chip octave stabs and duty-cycle sweeps"],
        },
        "emotion": {
            "zh-CN": "凶险、疾走、暗黑巴洛克压迫与高燃决战肾上腺素",
            "en": "ferocious, urgent, dark baroque, relentless, and high-stakes boss-battle adrenaline",
        },
        "dynamic_arc": {
            "zh-CN": "12.5% 窄脉冲波与疾走三角波瞬间拉起暗黑巴洛克压迫，双声部方波高速对位交锋，高频 LFSR 噪声脉冲变招后全速干声回扣循环",
            "en": "blistering 12.5% narrow pulse baroque opening over galloping triangle bass, dual square-wave counterpoint duel, frantic 15-bit LFSR noise-burst turnaround, and relentless full-speed monophonic dry loop return",
        },
        "atmosphere": {
            "zh-CN": "烛火摇曳的 8-bit 暗黑哥特钟楼 Boss 决战厅",
            "en": "candle-lit 8-bit gothic pixel castle clocktower boss chamber",
        },
        "mixing_post": [
            "authentic dry console chip acoustics",
            "raw dry hardware console chip transient",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 156,
        "keyscale": "D minor",
        "timesignature": 4,
        "duration": 70,
        "abc": False,
        "lock_plan_caption": True,
        "loop_penalty": 1.18,
        "music_temperature": 0.95,
        "seed": 7902,
        "sections": [
            {"tag": "Hook A1", "cue": "blistering 12.5% narrow pulse-wave D harmonic minor boss riff and rapid triangle bass", "lyrics": ""},
            {"tag": "Hook A2", "cue": "fierce dual square-wave baroque counterpoint arpeggios and rapid 15-bit LFSR noise-channel ticks", "lyrics": ""},
            {"tag": "Turnaround B", "cue": "frantic descending baroque chip sequence with sharp octave stabs and triangle pitch-drop chip pulse", "lyrics": ""},
            {"tag": "Loop Return", "cue": "all-out locked 8-bit monophonic dry hardware boss theme slamming seamlessly back into opening riff", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": False, "vocal": False},
    },
    {
        "id": "63-8bit-gameboy-chiptune-locked",
        "category": "game-retro",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "loop_mode": True,
        "icon": "sparkles",
        "ensemble_id": "nes-2a03-chip",
        "purity_profile": "gameboy-dmg-pure",
        "mode_flavor": "lydian",
        "motif": {
            "en": "catchy syncopated melodic hook riff",
            "zh-CN": "抓耳切分主旋律钩子乐句",
        },
        "name": {
            "zh-CN": "8-bit 掌机梦境 · 锁词四声道 (Game Boy)",
            "en": "8-Bit Game Boy DMG · Locked 4-Ch",
        },
        "summary": {
            "zh-CN": "118 BPM 纯正四声道 Game Boy DMG 锁词掌机芯片循环：50% 方波主旋律、25% 脉冲波琶音和声、4-bit 波表低音与清脆复古 LFSR 噪声脉冲。",
            "en": "118 BPM locked 4-channel Game Boy DMG chiptune loop (lock_plan_caption=True) with 50% square melody, 25% pulse arpeggio harmony, 4-bit wavetable bass, and crisp lo-fi LFSR noise-channel ticks.",
        },
        "accent": "#10b981",
        "style": {
            "zh-CN": "纯正四声道 Game Boy DMG 掌机锁词 8-bit 芯片梦境循环配乐（纯单声道干声直出，零原声乐器）",
            "en": "Authentic locked 4-channel Game Boy DMG handheld 8-bit chiptune dreamscape game loop, strictly monophonic raw dry console chip output with zero acoustic instruments",
        },
        "instruments": {
            "lead": ["Game Boy DMG 50% square-wave melody channel"],
            "harmony": ["Game Boy 25% pulse-wave arpeggio harmony"],
            "bass": ["Game Boy 4-bit wavetable bass channel"],
            "rhythm": ["crisp lo-fi Game Boy LFSR noise-channel ticks and chip pulse"],
            "texture": ["delicate handheld DMG pitch-bend shimmer accents"],
        },
        "emotion": {
            "zh-CN": "清透、梦幻、童趣、怀旧与轻快掌机冒险感",
            "en": "bright, dreamy, whimsical, nostalgic, and sparkling handheld chiptune charm",
        },
        "dynamic_arc": {
            "zh-CN": "50% 方波甜美抓耳主旋律轻巧起手，25% 脉冲波清透琶音与 4-bit 波表低音交织，掌机弯音微光过门后无缝干声循环回归",
            "en": "bright 50% square-wave handheld melody intro on raw dry console chip output, shimmering 25% pulse arpeggio harmony over 4-bit wavetable bass, playful DMG pitch-bend turnaround, and seamless upbeat loop return",
        },
        "atmosphere": {
            "zh-CN": "点阵绿屏 Game Boy 掌机奇幻梦境关卡",
            "en": "dot-matrix green monochrome Game Boy handheld dreamscape stage",
        },
        "mixing_post": [
            "authentic dry console chip acoustics",
            "raw dry hardware console chip transient",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 118,
        "keyscale": "G major",
        "timesignature": 4,
        "duration": 55,
        "abc": False,
        "lock_plan_caption": True,
        "loop_penalty": 1.18,
        "music_temperature": 0.95,
        "seed": 7903,
        "sections": [
            {"tag": "Hook A1", "cue": "catchy Game Boy DMG 50% square-wave melody with bouncy 4-bit wavetable bass", "lyrics": ""},
            {"tag": "Hook A2", "cue": "sparkling 25% pulse-wave arpeggio harmony and crisp lo-fi Game Boy LFSR noise-channel ticks", "lyrics": ""},
            {"tag": "Turnaround B", "cue": "dreamy Lydian handheld chip counterpoint with delicate DMG pitch-bend shimmer", "lyrics": ""},
            {"tag": "Loop Return", "cue": "full 4-channel Game Boy DMG monophonic dry chiptune hook returning seamlessly to opening bar", "lyrics": ""},
        ],
        "expected_profile": {"energy": "medium", "percussive": True, "stereo_wide": False, "vocal": False},
    },
]


def apply_v73_catalog_upgrades(
    palettes: dict[str, Any],
    presets: list[dict[str, Any]],
    preset_by_id: dict[str, dict[str, Any]],
) -> None:
    """Merge V7.3 locked 8-bit chip instruments, atmospheres, and 3 new presets (61–63) into catalog."""
    for role, items in V73_INSTRUMENTS.items():
        target = palettes["instruments"][role]
        existing = {it["en"].lower() for it in target}
        for it in items:
            if it["en"].lower() not in existing:
                target.append(dict(it))
                existing.add(it["en"].lower())

    atmo_target = palettes["atmospheres"]
    existing_atmo = {it["en"].lower() for it in atmo_target}
    for it in V73_ATMOSPHERES:
        if it["en"].lower() not in existing_atmo:
            atmo_target.append(dict(it))
            existing_atmo.add(it["en"].lower())

    for p in V73_PRESETS:
        if p["id"] not in preset_by_id:
            presets.append(p)
            preset_by_id[p["id"]] = p
