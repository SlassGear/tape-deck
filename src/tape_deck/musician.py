"""Musician Mode: 36 editable studio presets, structured prompt compiler, and option palettes.

Based on ACE-Music-V1-Flash source internals (`lm/contract.py`, `lm/conditions.py`, `lm/stages.py`,
`options.py`, and the 200-song official benchmark).
"""

from __future__ import annotations

from copy import deepcopy
import re
from typing import Any

from .catalog_v4 import (
    BLUEPRINT_BY_ID,
    INSTRUMENT_FAMILIES,
    STARTER_COMBOS,
    STRUCTURE_BLUEPRINTS,
    analyze_structure_duration_fit,
    apply_v4_catalog_upgrades,
)
from .catalog_v72 import (
    DRAFT_LYRICS_TEMPLATE_BY_ID,
    DRAFT_LYRICS_TEMPLATES,
)
from .catalog_variants import (
    VARIANT_EXTRA_EN_TO_ZH,
    apply_preset_variants,
    get_preset_or_variant,
    iter_all_preset_variants,
    resolve_preset_variant,
)
from .constants import (
    DEFAULT_LOOP_MODE_PENALTY,
    DEFAULT_MUSIC_ABC,
    DEFAULT_MUSIC_LOOP_PENALTY,
    DEFAULT_SFX_LOOP_PENALTY,
    resolve_music_loop_penalty,
    resolve_quality_preset,
    resolve_sampler_and_steps,
)

MUSICIAN_CATEGORIES: list[dict[str, Any]] = [
    {
        "key": "world-electronic-ambient",
        "icon": "sparkles",
        "daw_badge": "WORLD-SYNTH",
        "default_ensemble": "guofeng-folk-ensemble",
        "name": {"zh-CN": "国风世界与电子氛围", "en": "Guofeng, World & Electronic"},
        "subtitle": {"zh-CN": "国风古筝竹笛 · 武侠戏腔 · 禅意和风 · 赛博合成器", "en": "Chinese Guofeng · Japanese Zen · Synthwave · Space"},
        "accent": "#38bdf8",
    },
    {
        "key": "pop-rock-vocal",
        "icon": "mic",
        "daw_badge": "STUDIO-BAND",
        "default_ensemble": "pop-rock-band",
        "name": {"zh-CN": "流行、Funk、City Pop 与人声", "en": "Pop, Funk, City Pop & Vocals"},
        "subtitle": {"zh-CN": "复古 Funk · 80s City Pop · 酸爵士 · 中英人声歌曲", "en": "Retro Funk · 80s City Pop · Acid-Jazz · EN/ZH Vocals"},
        "accent": "#f43f5e",
    },
    {
        "key": "orchestral-cinema",
        "icon": "crown",
        "daw_badge": "SYMPHONY",
        "default_ensemble": "symphony-orchestra",
        "name": {"zh-CN": "交响乐团与影视配乐", "en": "Symphonic & Orchestral"},
        "subtitle": {"zh-CN": "全编制交响 · 室内弦乐 · 悬疑脉冲 · 科幻管风琴", "en": "Full Symphony · Chamber Strings · Thriller · Sci-Fi"},
        "accent": "#6366f1",
    },
    {
        "key": "game-retro",
        "icon": "gamepad",
        "daw_badge": "CHIP-SYNTH",
        "default_ensemble": "nes-2a03-chip",
        "name": {"zh-CN": "复古像素与 8-bit / 8-bit HD", "en": "Retro Pixel & 8-bit / 8-bit HD"},
        "subtitle": {"zh-CN": "NES 2A03 纯干 8-bit · 8-bit HD · 像素 RPG · 16-bit SNES", "en": "Pure NES 2A03 8-bit · 8-bit HD · Pixel RPG · 16-bit SNES"},
        "accent": "#22c55e",
    },
    {
        "key": "lofi-chill",
        "icon": "headphones",
        "daw_badge": "TAPE-DECK",
        "default_ensemble": "lofi-tape-rig",
        "name": {"zh-CN": "Lofi 与松弛节拍", "en": "Lo-fi & Chillhop"},
        "subtitle": {"zh-CN": "黑胶磁带 · 雨夜东京 · Jazzhop · 蒸汽波", "en": "Vinyl Tape · Tokyo Rain · Jazzhop · Vaporwave"},
        "accent": "#f59e0b",
    },
    {
        "key": "jazz-folk-acoustic",
        "icon": "coffee",
        "daw_badge": "ACOUSTIC-ROOM",
        "default_ensemble": "jazz-acoustic-salon",
        "name": {"zh-CN": "爵士、民谣与原声", "en": "Jazz, Folk & Acoustic"},
        "subtitle": {"zh-CN": "爵士三重奏 · 波萨诺瓦 · 指弹民谣 · 毛毡钢琴", "en": "Jazz Trio · Bossa Nova · Fingerstyle · Felt Piano"},
        "accent": "#14b8a6",
    },
    {
        "key": "game-bgm",
        "icon": "swords",
        "daw_badge": "GAME-BGM",
        "default_ensemble": "guofeng-folk-ensemble",
        "name": {"zh-CN": "游戏 BGM 与 JRPG", "en": "Game BGM & JRPG"},
        "subtitle": {"zh-CN": "关卡洗脑循环 · JRPG 大地图 · Boss 战 · 像素农场", "en": "Catchy Loops · JRPG Overworld · Boss Battles · Cozy Sim"},
        "accent": "#10b981",
    },
]

# 8 Studio Ensembles / Hardware-to-Orchestra Channel Racks (links ensemble -> native instruments & mixing FX)
ENSEMBLE_KITS: list[dict[str, Any]] = [
    {
        "id": "nes-2a03-chip",
        "icon": "gamepad",
        "accent": "#22c55e",
        "name": {"zh-CN": "NES 2A03 · 8-bit 芯片 5 声道", "en": "NES 2A03 · 8-bit 5-Ch Chip"},
        "desc": {
            "zh-CN": "经典红白机硬件声道映射：Pulse 1 主奏 / Pulse 2 琶音 / Triangle 低音 / Noise 鼓 / DPCM 点缀",
            "en": "Classic NES hardware channel mapping: Pulse 1 Lead / Pulse 2 Arps / Triangle Bass / Noise Drums / DPCM Chimes",
        },
        "channel_labels": {
            "lead": {"zh-CN": "CH1 · PULSE 1 主奏", "en": "CH1 · PULSE 1 LEAD"},
            "harmony": {"zh-CN": "CH2 · PULSE 2 琶音", "en": "CH2 · PULSE 2 ARPS"},
            "bass": {"zh-CN": "CH3 · TRIANGLE 低音", "en": "CH3 · TRIANGLE BASS"},
            "rhythm": {"zh-CN": "CH4 · NOISE 复古鼓", "en": "CH4 · NOISE DRUMS"},
            "texture": {"zh-CN": "CH5 · DPCM 芯片点缀", "en": "CH5 · DPCM ACCENTS"},
        },
        "kit_instruments": {
            "lead": ["NES square-wave lead"],
            "harmony": ["fast pulse-wave chiptune arpeggios"],
            "bass": ["bouncy triangle-wave bassline"],
            "rhythm": ["crisp noise-channel 8-bit drums"],
            "texture": ["sparkling high chiptune chimes"],
        },
        "recommended_mixing": ["authentic dry console chip acoustics", "raw dry hardware console chip transient"],
    },
    {
        "id": "snes-16bit-rpg",
        "icon": "swords",
        "accent": "#4ade80",
        "name": {"zh-CN": "SNES SPC700 · 16-bit 奇幻管弦", "en": "SNES SPC700 · 16-bit RPG"},
        "desc": {
            "zh-CN": "90 年代超任采样管弦芯片工作台：铜管长笛主奏、采样弦乐竖琴、进行曲军鼓",
            "en": "1990s 16-bit JRPG sampled orchestra chip rig: brass & flute lead, harp arps, marching snare",
        },
        "channel_labels": {
            "lead": {"zh-CN": "CH1 · 采样铜管/木管", "en": "CH1 · SAMPLED LEAD"},
            "harmony": {"zh-CN": "CH2 · 采样弦乐与竖琴", "en": "CH2 · STRINGS & HARP"},
            "bass": {"zh-CN": "CH3 · 合成低音提琴", "en": "CH3 · SYNTH BASS"},
            "rhythm": {"zh-CN": "CH4 · 复古军鼓/定音鼓", "en": "CH4 · RETRO PERC"},
            "texture": {"zh-CN": "CH5 · 钢片琴/钟琴", "en": "CH5 · CELESTA BELLS"},
        },
        "kit_instruments": {
            "lead": ["16-bit SNES brass & flute lead"],
            "harmony": ["sweeping legato string ensemble"],
            "bass": ["deep orchestral contrabass & tuba"],
            "rhythm": ["booming orchestral timpani & taiko"],
            "texture": ["delicate celesta bell droplets"],
        },
        "recommended_mixing": ["subtle retro spatial chip reverb", "warm analog tape saturation"],
    },
    {
        "id": "symphony-orchestra",
        "icon": "crown",
        "accent": "#6366f1",
        "name": {"zh-CN": "全编制交响管弦乐团", "en": "Full Symphony Orchestra"},
        "desc": {
            "zh-CN": "好莱坞级交响音乐厅编制：圆号与小提琴主奏、连奏弦乐群、低音提琴大号、定音鼓大鼓",
            "en": "Full concert-hall symphony orchestra: French horn & violins, legato strings, contrabass/tuba, timpani",
        },
        "channel_labels": {
            "lead": {"zh-CN": "CH1 · 第一小提琴/圆号", "en": "CH1 · VIOLINS I / HORN"},
            "harmony": {"zh-CN": "CH2 · 弦乐群/中提琴", "en": "CH2 · LEGATO STRINGS"},
            "bass": {"zh-CN": "CH3 · 低音提琴/大号", "en": "CH3 · CONTRABASS / TUBA"},
            "rhythm": {"zh-CN": "CH4 · 定音鼓/交响打击", "en": "CH4 · TIMPANI / TAIKO"},
            "texture": {"zh-CN": "CH5 · 钢片琴/低频铺垫", "en": "CH5 · CELESTA / RISERS"},
        },
        "kit_instruments": {
            "lead": ["heroic French horn fanfare", "expressive solo violin"],
            "harmony": ["sweeping legato string ensemble"],
            "bass": ["deep orchestral contrabass & tuba"],
            "rhythm": ["booming orchestral timpani & taiko"],
            "texture": ["subtle cinematic sub-boom risers"],
        },
        "recommended_mixing": [
            "cavernous cathedral hall reverb",
            "wide cinematic stereo panorama",
            "natural uncompressed concert dynamic range",
        ],
    },
    {
        "id": "lofi-tape-rig",
        "icon": "disc",
        "accent": "#f59e0b",
        "name": {"zh-CN": "Lofi 复古磁带采样台", "en": "Lo-fi Analog Tape Deck"},
        "desc": {
            "zh-CN": "SP-404 与磁带机松弛节拍：做旧 Rhodes 电钢、大七爵士和弦、Boom-Bap 鼓与黑胶底噪",
            "en": "Dusty SP-404 tape workstation: Rhodes keys, maj7 chords, boom-bap drums, and warm vinyl crackle",
        },
        "channel_labels": {
            "lead": {"zh-CN": "CH1 · 电钢/主奏采样", "en": "CH1 · RHODES / LEAD"},
            "harmony": {"zh-CN": "CH2 · 大七爵士和弦", "en": "CH2 · MAJ7 CHORDS"},
            "bass": {"zh-CN": "CH3 · 圆润超低音", "en": "CH3 · WARM SUB-BASS"},
            "rhythm": {"zh-CN": "CH4 · BOOM-BAP 鼓机", "en": "CH4 · BOOM-BAP DRUMS"},
            "texture": {"zh-CN": "CH5 · 黑胶/磁带底噪", "en": "CH5 · VINYL / TAPE"},
        },
        "kit_instruments": {
            "lead": ["dusty Rhodes electric piano"],
            "harmony": ["warm Rhodes maj7 chords"],
            "bass": ["warm rounded sub-bass"],
            "rhythm": ["mellow dusty boom-bap drums"],
            "texture": ["warm vinyl crackle & gentle dust"],
        },
        "recommended_mixing": [
            "muffled low-pass high-cut lo-fi warmth",
            "warm analog tape saturation",
            "gentle tape wow-and-flutter",
        ],
    },
    {
        "id": "pop-rock-band",
        "icon": "mic",
        "accent": "#f43f5e",
        "name": {"zh-CN": "现代流行与现场乐队", "en": "Modern Pop & Rock Band"},
        "desc": {
            "zh-CN": "标准录音室乐队编排：主奏吉他/合成器、和声铺底、饱满电贝斯、现代清脆鼓组",
            "en": "Studio band setup: lead guitar/synth, stacked harmony, punchy electric bass, crisp modern drums",
        },
        "channel_labels": {
            "lead": {"zh-CN": "CH1 · 主奏吉他/主钩", "en": "CH1 · LEAD HOOK"},
            "harmony": {"zh-CN": "CH2 · 和声吉他/合成器", "en": "CH2 · CHORD STACK"},
            "bass": {"zh-CN": "CH3 · 电贝斯/流行低音", "en": "CH3 · ELECTRIC BASS"},
            "rhythm": {"zh-CN": "CH4 · 现代/摇滚鼓组", "en": "CH4 · STUDIO DRUMS"},
            "texture": {"zh-CN": "CH5 · 响指/星光点缀", "en": "CH5 · EAR CANDY"},
        },
        "kit_instruments": {
            "lead": ["crunchy overdriven electric guitar"],
            "harmony": ["clean chorus electric guitar chords"],
            "bass": ["punchy picked electric bass"],
            "rhythm": ["clean modern pop drum kit"],
            "texture": ["crystalline micro-arpeggio starlight"],
        },
        "recommended_mixing": ["polished radio-ready pop mastering", "crisp punchy modern transient snap"],
    },
    {
        "id": "jazz-acoustic-salon",
        "icon": "coffee",
        "accent": "#14b8a6",
        "name": {"zh-CN": "原声爵士与木质民谣沙龙", "en": "Acoustic Jazz & Folk Salon"},
        "desc": {
            "zh-CN": "近场木质拾音编制：三角/毛毡钢琴或指弹吉他、行走低音提琴、轻柔爵士刷鼓",
            "en": "Close-miked wooden room combo: acoustic piano/guitar, walking double bass, and brushed snare",
        },
        "channel_labels": {
            "lead": {"zh-CN": "CH1 · 钢琴/吉他/号", "en": "CH1 · ACOUSTIC LEAD"},
            "harmony": {"zh-CN": "CH2 · 和弦/曼陀林", "en": "CH2 · CHORD VOICINGS"},
            "bass": {"zh-CN": "CH3 · 行走低音提琴", "en": "CH3 · DOUBLE BASS"},
            "rhythm": {"zh-CN": "CH4 · 刷鼓/轻打击", "en": "CH4 · BRUSHED PERC"},
            "texture": {"zh-CN": "CH5 · 琴键/木腔空气", "en": "CH5 · ROOM AIR"},
        },
        "kit_instruments": {
            "lead": ["acoustic grand piano"],
            "harmony": ["warm Rhodes maj7 chords"],
            "bass": ["walking upright double bass"],
            "rhythm": ["soft brushed jazz snare & ride"],
            "texture": ["intimate mechanical piano hammer warmth"],
        },
        "recommended_mixing": ["close-miked intimate wooden room bloom", "vintage tube-mic warm coloration"],
    },
    {
        "id": "guofeng-folk-ensemble",
        "icon": "wind",
        "accent": "#ef4444",
        "name": {"zh-CN": "东方国风与东亚民乐团", "en": "Eastern Guofeng & Folk"},
        "desc": {
            "zh-CN": "东方传统器乐合奏：古筝、竹笛、洞箫、二胡、尺八、木鱼编钟与水墨留白空间",
            "en": "Eastern traditional ensemble: guzheng, dizi/xiao flute, erhu, shakuhachi, woodblock & chimes",
        },
        "channel_labels": {
            "lead": {"zh-CN": "CH1 · 古筝/竹笛/尺八", "en": "CH1 · GUZHENG / FLUTE"},
            "harmony": {"zh-CN": "CH2 · 二胡/弦乐/古琴", "en": "CH2 · ERHU / STRINGS"},
            "bass": {"zh-CN": "CH3 · 大阮/低音提琴", "en": "CH3 · LOW STRINGS"},
            "rhythm": {"zh-CN": "CH4 · 木鱼/编钟/轻鼓", "en": "CH4 · EASTERN PERC"},
            "texture": {"zh-CN": "CH5 · 风铃/水墨余韵", "en": "CH5 · WIND CHIMES"},
        },
        "kit_instruments": {
            "lead": ["plucked guzheng melody", "bamboo dizi flute"],
            "harmony": ["lyrical erhu strings"],
            "bass": ["warm acoustic fretless bass"],
            "rhythm": ["light traditional Chinese woodblock & chime"],
            "texture": ["subtle wind-chime ripples"],
        },
        "recommended_mixing": ["lush studio plate reverb", "natural uncompressed concert dynamic range"],
    },
    {
        "id": "analog-synth-rig",
        "icon": "zap",
        "accent": "#38bdf8",
        "name": {"zh-CN": "模拟合成器与深空电子机架", "en": "Analog Synth & Space Rig"},
        "desc": {
            "zh-CN": "80s 硬件合成器与现代电音机架：模拟主奏、Juno 铺底、Moog 贝斯、侧链四拍或深空无鼓",
            "en": "Hardware synth & electronic rack: analog lead, Juno/granular pads, Moog/club sub, sidechain groove",
        },
        "channel_labels": {
            "lead": {"zh-CN": "CH1 · 模拟主奏 OSC", "en": "CH1 · ANALOG LEAD"},
            "harmony": {"zh-CN": "CH2 · JUNO/颗粒 PAD", "en": "CH2 · SYNTH PADS"},
            "bass": {"zh-CN": "CH3 · MOOG/CLUB 低音", "en": "CH3 · SYNTH SUB"},
            "rhythm": {"zh-CN": "CH4 · 80s 鼓机/四拍", "en": "CH4 · DRUM MACHINE"},
            "texture": {"zh-CN": "CH5 · 晶体星光微琶音", "en": "CH5 · STARLIGHT ARP"},
        },
        "kit_instruments": {
            "lead": ["soaring analog synth lead"],
            "harmony": ["lush analog Juno synth pads"],
            "bass": ["pulsing 1980s Moog synth bass"],
            "rhythm": ["punchy gated-reverb 80s drums"],
            "texture": ["crystalline micro-arpeggio starlight"],
        },
        "recommended_mixing": [
            "wide cinematic stereo panorama",
            "tight sidechain compression groove",
            "warm analog tape saturation",
        ],
    },
]

ENSEMBLE_BY_ID: dict[str, dict[str, Any]] = {e["id"]: e for e in ENSEMBLE_KITS}

# Quick Variation Macros: keep the preset's ensemble/timbre chassis while transforming mood/mode/tempo
VARIATION_MACROS: list[dict[str, Any]] = [
    {
        "id": "dark-boss",
        "icon": "swords",
        "accent": "#ef4444",
        "name": {"zh-CN": "暗黑 Boss 化", "en": "Dark Boss Twist"},
        "desc": {"zh-CN": "提速 +16 BPM · 切换小调弗里吉亚张力与高燃压迫感", "en": "+16 BPM · Minor Phrygian tension & urgent boss-battle drive"},
        "bpm_delta": 16,
        "mode_flavor": "phrygian",
        "force_minor": True,
        "emotion": {"en": "urgent, dark, intense, high-stakes boss adrenaline", "zh-CN": "紧迫、暗黑、高燃压迫与决战张力"},
        "dynamic_arc": {"en": "tense rhythmic pulse building relentlessly toward dramatic peak", "zh-CN": "紧绷律动持续累积张力，冲向戏剧性顶点"},
    },
    {
        "id": "cozy-healing",
        "icon": "sprout",
        "accent": "#10b981",
        "name": {"zh-CN": "治愈舒缓化", "en": "Cozy Healing Twist"},
        "desc": {"zh-CN": "降速 -18 BPM · 柔和温暖大调与缓慢呼吸式氛围", "en": "-18 BPM · Warm Lydian softness & slow breathing calm"},
        "bpm_delta": -18,
        "mode_flavor": "lydian",
        "force_major": True,
        "emotion": {"en": "warm, cozy, gentle, restorative, and peaceful", "zh-CN": "温暖、治愈、柔和舒缓与平和安宁"},
        "dynamic_arc": {"en": "slow-breathing undulating swells with unhurried harmonic drift", "zh-CN": "缓慢呼吸式起伏，和声从容漂移"},
    },
    {
        "id": "epic-cinema",
        "icon": "crown",
        "accent": "#6366f1",
        "name": {"zh-CN": "史诗宏大化", "en": "Epic Cinematic Twist"},
        "desc": {"zh-CN": "宽阔银幕空间 · 从稀疏轻起到震撼高潮渐强", "en": "Widescreen hall panorama · Sparse start surging to heroic climax"},
        "bpm_delta": 0,
        "mode_flavor": "dorian",
        "emotion": {"en": "epic, noble, heroic, and awe-inspiring", "zh-CN": "史诗、庄严、英雄气概与震撼人心"},
        "dynamic_arc": {"en": "starts sparse and intimate, gradually swells to a soaring climax, resolves cleanly", "zh-CN": "稀疏温柔开篇 → 逐步推升至宏大高潮 → 清澈收束"},
        "add_mixing": ["wide cinematic stereo panorama"],
    },
    {
        "id": "night-lofi",
        "icon": "moon",
        "accent": "#f59e0b",
        "name": {"zh-CN": "深夜微醺化", "en": "Midnight Lo-fi Twist"},
        "desc": {"zh-CN": "降速 -14 BPM · 深夜怀旧微醺与模拟磁带温暖染色", "en": "-14 BPM · Late-night nostalgic warmth & analog tape saturation"},
        "bpm_delta": -14,
        "mode_flavor": "dorian",
        "emotion": {"en": "nostalgic, hazy, intimate, late-night bittersweet warmth", "zh-CN": "怀旧、微醺、深夜私密与温柔怅惘"},
        "atmosphere": {"en": "late-night rain-drenched city window glowing softly", "zh-CN": "深夜细雨霓虹窗边温柔夜景"},
        "add_mixing": ["warm analog tape saturation"],
    },
]

VARIATION_MACRO_BY_ID: dict[str, dict[str, Any]] = {m["id"]: m for m in VARIATION_MACROS}

MUSICIAN_PALETTES: dict[str, Any] = {
    "instruments": {
        "lead": [
            {"en": "NES square-wave lead", "zh-CN": "红白机方波主奏", "ensembles": ["nes-2a03-chip"]},
            {"en": "16-bit SNES brass & flute lead", "zh-CN": "16-bit 超任管弦主奏", "ensembles": ["snes-16bit-rpg", "nes-2a03-chip"]},
            {"en": "warm felt upright piano", "zh-CN": "近场毛毡立式钢琴", "ensembles": ["jazz-acoustic-salon", "lofi-tape-rig", "symphony-orchestra"]},
            {"en": "acoustic grand piano", "zh-CN": "原声三角钢琴", "ensembles": ["jazz-acoustic-salon", "pop-rock-band", "symphony-orchestra"]},
            {"en": "dusty Rhodes electric piano", "zh-CN": "复古 Rhodes 电钢琴", "ensembles": ["lofi-tape-rig", "jazz-acoustic-salon", "pop-rock-band"]},
            {"en": "fingerpicked steel-string guitar", "zh-CN": "钢弦指弹民谣吉他", "ensembles": ["jazz-acoustic-salon", "pop-rock-band"]},
            {"en": "nylon-string classical guitar", "zh-CN": "尼龙弦古典吉他", "ensembles": ["jazz-acoustic-salon"]},
            {"en": "soaring analog synth lead", "zh-CN": "模拟合成器主奏", "ensembles": ["analog-synth-rig", "pop-rock-band"]},
            {"en": "expressive solo violin", "zh-CN": "抒情独奏小提琴", "ensembles": ["symphony-orchestra", "jazz-acoustic-salon"]},
            {"en": "heroic French horn fanfare", "zh-CN": "史诗圆号铜管主奏", "ensembles": ["symphony-orchestra", "snes-16bit-rpg"]},
            {"en": "plucked guzheng melody", "zh-CN": "古筝清脆主奏", "ensembles": ["guofeng-folk-ensemble", "pop-rock-band"]},
            {"en": "bamboo dizi flute", "zh-CN": "清亮竹笛", "ensembles": ["guofeng-folk-ensemble"]},
            {"en": "breathy xiao bamboo flute", "zh-CN": "空灵洞箫", "ensembles": ["guofeng-folk-ensemble"]},
            {"en": "lyrical erhu strings", "zh-CN": "婉转二胡", "ensembles": ["guofeng-folk-ensemble", "symphony-orchestra"]},
            {"en": "Japanese shakuhachi flute", "zh-CN": "日式尺八", "ensembles": ["guofeng-folk-ensemble"]},
            {"en": "crunchy overdriven electric guitar", "zh-CN": "过载失真电吉他", "ensembles": ["pop-rock-band"]},
            {"en": "muted jazz trumpet", "zh-CN": "弱音爵士小号", "ensembles": ["jazz-acoustic-salon", "lofi-tape-rig"]},
            {"en": "smooth alto saxophone", "zh-CN": "柔滑中音萨克斯", "ensembles": ["lofi-tape-rig", "jazz-acoustic-salon"]},
        ],
        "harmony": [
            {"en": "fast pulse-wave chiptune arpeggios", "zh-CN": "脉冲波快速琶音", "ensembles": ["nes-2a03-chip", "snes-16bit-rpg"]},
            {"en": "lush analog Juno synth pads", "zh-CN": "模拟 Juno 温暖铺底", "ensembles": ["analog-synth-rig", "pop-rock-band", "lofi-tape-rig"]},
            {"en": "sweeping legato string ensemble", "zh-CN": "连奏交响弦乐群", "ensembles": ["symphony-orchestra", "snes-16bit-rpg", "guofeng-folk-ensemble"]},
            {"en": "sul-tasto shimmering high violins", "zh-CN": "高把位泛音轻柔小提琴", "ensembles": ["symphony-orchestra"]},
            {"en": "warm Rhodes maj7 chords", "zh-CN": "Rhodes 大七爵士和弦", "ensembles": ["lofi-tape-rig", "jazz-acoustic-salon"]},
            {"en": "clean chorus electric guitar chords", "zh-CN": "清音合唱电吉他和弦", "ensembles": ["pop-rock-band", "lofi-tape-rig"]},
            {"en": "resonant low cello drone", "zh-CN": "低沉大提琴长音铺底", "ensembles": ["symphony-orchestra", "guofeng-folk-ensemble"]},
            {"en": "granular glass-pad harmonies", "zh-CN": "颗粒玻璃合成器铺底", "ensembles": ["analog-synth-rig"]},
            {"en": "bright stacked synth chords", "zh-CN": "明亮层叠合成器和弦", "ensembles": ["pop-rock-band", "analog-synth-rig"]},
            {"en": "gentle mandolin counterpoint", "zh-CN": "曼陀林轻快复调", "ensembles": ["jazz-acoustic-salon", "snes-16bit-rpg"]},
            {"en": "koto & shamisen harmonic plucks", "zh-CN": "古筝/三味线拨弦和声", "ensembles": ["guofeng-folk-ensemble"]},
            {"en": "warm acoustic organ & harmonium", "zh-CN": "温暖风琴长音", "ensembles": ["jazz-acoustic-salon", "symphony-orchestra"]},
        ],
        "bass": [
            {"en": "bouncy triangle-wave bassline", "zh-CN": "弹跳感三角波低音", "ensembles": ["nes-2a03-chip", "snes-16bit-rpg"]},
            {"en": "walking upright double bass", "zh-CN": "行走原声低音提琴", "ensembles": ["jazz-acoustic-salon", "lofi-tape-rig"]},
            {"en": "warm rounded sub-bass", "zh-CN": "圆润下潜超低音", "ensembles": ["lofi-tape-rig", "pop-rock-band", "analog-synth-rig"]},
            {"en": "pulsing 1980s Moog synth bass", "zh-CN": "80s 脉冲模拟合成贝斯", "ensembles": ["analog-synth-rig", "pop-rock-band"]},
            {"en": "deep rolling club sub-bass", "zh-CN": "深沉滚动电子低音", "ensembles": ["analog-synth-rig"]},
            {"en": "punchy picked electric bass", "zh-CN": "干脆拨片电贝斯", "ensembles": ["pop-rock-band"]},
            {"en": "deep orchestral contrabass & tuba", "zh-CN": "交响低音提琴与大号", "ensembles": ["symphony-orchestra", "snes-16bit-rpg"]},
            {"en": "warm acoustic fretless bass", "zh-CN": "温暖无品原声贝斯", "ensembles": ["jazz-acoustic-salon", "guofeng-folk-ensemble", "lofi-tape-rig"]},
        ],
        "rhythm": [
            {"en": "crisp noise-channel 8-bit drums", "zh-CN": "8-bit 噪声通道复古鼓", "ensembles": ["nes-2a03-chip"]},
            {"en": "mellow dusty boom-bap drums", "zh-CN": "复古做旧 Boom-Bap 鼓组", "ensembles": ["lofi-tape-rig"]},
            {"en": "soft brushed jazz snare & ride", "zh-CN": "柔和爵士刷鼓与叮叮镲", "ensembles": ["jazz-acoustic-salon", "lofi-tape-rig"]},
            {"en": "punchy gated-reverb 80s drums", "zh-CN": "80s 门控混响重鼓", "ensembles": ["analog-synth-rig", "pop-rock-band"]},
            {"en": "booming orchestral timpani & taiko", "zh-CN": "震撼定音鼓与大鼓", "ensembles": ["symphony-orchestra", "snes-16bit-rpg"]},
            {"en": "clean modern pop drum kit", "zh-CN": "现代干净流行鼓组", "ensembles": ["pop-rock-band"]},
            {"en": "driving energetic rock drums", "zh-CN": "高燃推进摇滚鼓组", "ensembles": ["pop-rock-band"]},
            {"en": "four-on-the-floor deep house kick", "zh-CN": "四拍电子舞曲底鼓", "ensembles": ["analog-synth-rig"]},
            {"en": "syncopated bossa nova rim-click & shaker", "zh-CN": "波萨诺瓦切分敲边与沙锤", "ensembles": ["jazz-acoustic-salon"]},
            {"en": "light traditional Chinese woodblock & chime", "zh-CN": "清雅木鱼与编钟点缀", "ensembles": ["guofeng-folk-ensemble"]},
            {"en": "no drums, drumless free-flowing ambience", "zh-CN": "无鼓纯氛围自由流动", "ensembles": ["symphony-orchestra", "jazz-acoustic-salon", "guofeng-folk-ensemble", "analog-synth-rig"]},
        ],
        "texture": [
            {"en": "warm vinyl crackle & gentle dust", "zh-CN": "温暖黑胶底噪", "ensembles": ["lofi-tape-rig", "jazz-acoustic-salon"]},
            {"en": "rain-like soft tape hiss", "zh-CN": "雨声般柔和磁带底噪", "ensembles": ["lofi-tape-rig", "analog-synth-rig"]},
            {"en": "delicate celesta bell droplets", "zh-CN": "清脆钢片琴星点", "ensembles": ["symphony-orchestra", "snes-16bit-rpg"]},
            {"en": "subtle wind-chime ripples", "zh-CN": "微风风铃余韵", "ensembles": ["guofeng-folk-ensemble"]},
            {"en": "crystalline micro-arpeggio starlight", "zh-CN": "星光般晶体微琶音", "ensembles": ["analog-synth-rig", "pop-rock-band"]},
            {"en": "intimate mechanical piano hammer warmth", "zh-CN": "钢琴机械琴键呼吸感", "ensembles": ["jazz-acoustic-salon"]},
            {"en": "sparkling high chiptune chimes", "zh-CN": "清脆芯片高音点缀", "ensembles": ["nes-2a03-chip", "snes-16bit-rpg"]},
            {"en": "subtle cinematic sub-boom risers", "zh-CN": "电影感低频推进铺垫", "ensembles": ["symphony-orchestra", "analog-synth-rig"]},
        ],
    },
    "motifs": [
        {"en": "rapid staccato 16th-note baroque arpeggio motif", "zh-CN": "高速十六分音符巴洛克跳音琶音动机", "ensembles": ["nes-2a03-chip", "snes-16bit-rpg"]},
        {"en": "heroic ascending fifth fanfare motif", "zh-CN": "上行纯五度英雄号角主题动机", "ensembles": ["symphony-orchestra", "snes-16bit-rpg", "nes-2a03-chip"]},
        {"en": "hypnotic repeating 4-bar ostinato motif", "zh-CN": "四小节循环固定音型动机", "ensembles": ["symphony-orchestra", "analog-synth-rig"]},
        {"en": "lyrical pentatonic call-and-response phrasing", "zh-CN": "五声音阶抒情问答式乐句", "ensembles": ["guofeng-folk-ensemble", "snes-16bit-rpg"]},
        {"en": "catchy syncopated melodic hook riff", "zh-CN": "抓耳切分主旋律钩子乐句", "ensembles": ["pop-rock-band", "analog-synth-rig", "nes-2a03-chip"]},
        {"en": "sparse intimate 3-note breathing motif", "zh-CN": "稀疏留白三音呼吸动机", "ensembles": ["jazz-acoustic-salon", "lofi-tape-rig", "guofeng-folk-ensemble"]},
        {"en": "soaring wide-interval cinematic cantabile melody", "zh-CN": "宽音程宏大电影歌唱性长旋律", "ensembles": ["symphony-orchestra", "pop-rock-band"]},
        {"en": "swinging chromatic jazz improvisation phrasing", "zh-CN": "摇摆半音阶爵士即兴乐句", "ensembles": ["jazz-acoustic-salon", "lofi-tape-rig"]},
        {"en": "gentle cascading broken-chord arpeggio flow", "zh-CN": "温柔流水般分解和弦织体", "ensembles": ["jazz-acoustic-salon", "lofi-tape-rig", "guofeng-folk-ensemble"]},
        {"en": "slow morphing suspended harmonic drift", "zh-CN": "缓慢渐变悬浮和声漂移", "ensembles": ["analog-synth-rig", "symphony-orchestra"]},
    ],
    "mode_flavors": [
        {"id": "ionian", "en": "bright Ionian major tonality", "zh-CN": "明亮自然大调 (Ionian)"},
        {"id": "aeolian", "en": "expressive Aeolian natural minor tonality", "zh-CN": "深情自然小调 (Aeolian)"},
        {"id": "dorian", "en": "bittersweet heroic Dorian mode", "zh-CN": "微甜英雄多利亚调式 (Dorian)"},
        {"id": "mixolydian", "en": "warm driving Mixolydian mode", "zh-CN": "温暖律动混合利底亚调式 (Mixolydian)"},
        {"id": "lydian", "en": "dreamy floating cinematic Lydian mode", "zh-CN": "梦幻奇幻利底亚调式 (Lydian)"},
        {"id": "pentatonic", "en": "graceful eastern pentatonic scale", "zh-CN": "东方古韵五声调式 (Pentatonic)"},
        {"id": "harmonic-minor", "en": "dramatic tense harmonic minor scale", "zh-CN": "戏剧张力和声小调 (Harmonic Minor)"},
        {"id": "phrygian", "en": "dark boss-battle Phrygian tension mode", "zh-CN": "暗黑压迫弗里吉亚调式 (Phrygian)"},
    ],
    "emotions": [
        {"en": "playful, heroic, and adventurous", "zh-CN": "欢快、热血、冒险感"},
        {"en": "nostalgic, bittersweet, and wistful", "zh-CN": "怀旧、微甜微涩、怅惘"},
        {"en": "deeply calm, meditative, and restorative", "zh-CN": "沉静、冥想、治愈放松"},
        {"en": "epic, noble, and awe-inspiring", "zh-CN": "史诗、庄严、震撼人心"},
        {"en": "dark, noir, mysterious, and suspenseful", "zh-CN": "暗黑、悬疑、神秘紧张"},
        {"en": "warm, cozy, romantic, and intimate", "zh-CN": "温暖、惬意、浪漫私密"},
        {"en": "uplifting, sparkling, joyful, and confident", "zh-CN": "明亮、自信、轻快愉悦"},
        {"en": "urgent, intense, high-stakes adrenaline", "zh-CN": "紧迫、高燃、战斗肾上腺素"},
        {"en": "poetic, graceful, serene eastern elegance", "zh-CN": "诗意、清雅、东方禅意"},
        {"en": "weightless, hypnotic, cosmic stillness", "zh-CN": "失重、催眠、宇宙静谧"},
    ],
    "dynamic_arcs": [
        {"en": "steady seamless loopable groove with subtle melodic variations", "zh-CN": "平稳可无缝循环，伴随细腻旋律变奏"},
        {"en": "starts sparse and intimate, gradually swells to a soaring climax, resolves cleanly", "zh-CN": "稀疏温柔开篇 → 逐步推升至宏大高潮 → 清澈收束"},
        {"en": "immediate catchy hook, energetic forward drive throughout", "zh-CN": "开篇即抓耳主旋律，全程高能推进"},
        {"en": "slow-breathing undulating swells with unhurried harmonic drift", "zh-CN": "缓慢呼吸式起伏，和声从容漂移"},
        {"en": "tense rhythmic pulse building relentlessly toward dramatic peak", "zh-CN": "紧绷律动持续累积张力，冲向戏剧性顶点"},
        {"en": "alternates between hushed verses and wide explosive choruses", "zh-CN": "静谧主歌与宽阔爆发副歌形成强烈动态反差"},
    ],
    "atmospheres": [
        {"en": "sunlit retro pixel adventure stage", "zh-CN": "明媚像素冒险关卡"},
        {"en": "lantern-lit pixel RPG town at twilight", "zh-CN": "黄昏灯火像素 RPG 小镇"},
        {"en": "late-night rain-drenched Tokyo window", "zh-CN": "深夜雨窗东京街头"},
        {"en": "rain-slicked neon midnight cyberpunk metropolis", "zh-CN": "霓虹雨夜赛博都市"},
        {"en": "vast grand concert hall", "zh-CN": "宏大交响音乐厅"},
        {"en": "misty Nordic mountain valley at dawn", "zh-CN": "黎明北欧迷雾山谷"},
        {"en": "candlelit smoky midnight jazz bistro", "zh-CN": "午夜烛光爵士小酒馆"},
        {"en": "misty Jiangnan bamboo courtyard in morning rain", "zh-CN": "烟雨江南清晨竹院"},
        {"en": "sunlit coastal seaside café breeze", "zh-CN": "阳光海边咖啡馆微风"},
        {"en": "golden-hour wooden forest cabin", "zh-CN": "日落金色森林木屋"},
        {"en": "infinite deep-space orbital stillness", "zh-CN": "无垠深空轨道静谧"},
        {"en": "modern sparkling night-drive city skyline", "zh-CN": "璀璨现代都市夜驾"},
    ],
    "mixing_post": [
        {"en": "authentic dry console chip acoustics", "zh-CN": "纯正干爽复古芯片直出", "ensembles": ["nes-2a03-chip"], "conflicts_with": ["cavernous cathedral hall reverb"]},
        {"en": "raw dry hardware console chip transient", "zh-CN": "纯硬件干声芯片原始瞬态", "ensembles": ["nes-2a03-chip"], "conflicts_with": ["cavernous cathedral hall reverb"]},
        {"en": "subtle retro spatial chip reverb", "zh-CN": "轻度复古芯片空间混响", "ensembles": ["nes-2a03-chip", "snes-16bit-rpg"]},
        {"en": "warm analog tape saturation", "zh-CN": "温暖模拟磁带饱和", "ensembles": ["lofi-tape-rig", "analog-synth-rig", "snes-16bit-rpg", "pop-rock-band"]},
        {"en": "gentle tape wow-and-flutter", "zh-CN": "柔和磁带微颤音高漂移", "ensembles": ["lofi-tape-rig"]},
        {"en": "vintage spring reverb", "zh-CN": "复古弹簧混响", "ensembles": ["lofi-tape-rig", "jazz-acoustic-salon"]},
        {"en": "lush studio plate reverb", "zh-CN": "丝滑板式混响", "ensembles": ["pop-rock-band", "guofeng-folk-ensemble", "symphony-orchestra", "analog-synth-rig"]},
        {"en": "cavernous cathedral hall reverb", "zh-CN": "宏大教堂长混响", "ensembles": ["symphony-orchestra", "analog-synth-rig", "guofeng-folk-ensemble"], "conflicts_with": ["authentic dry console chip acoustics"]},
        {"en": "muffled low-pass high-cut lo-fi warmth", "zh-CN": "低通高频收敛 Lofi 暖糊质感", "ensembles": ["lofi-tape-rig"]},
        {"en": "tight sidechain compression groove", "zh-CN": "紧致侧链抽吸压缩", "ensembles": ["analog-synth-rig", "pop-rock-band"]},
        {"en": "crisp punchy modern transient snap", "zh-CN": "清脆干练现代瞬态混音", "ensembles": ["pop-rock-band", "analog-synth-rig"]},
        {"en": "wide cinematic stereo panorama", "zh-CN": "宽阔电影级立体声场", "ensembles": ["symphony-orchestra", "analog-synth-rig", "pop-rock-band", "guofeng-folk-ensemble"]},
        {"en": "close-miked intimate wooden room bloom", "zh-CN": "近场贴耳木质房润拾音", "ensembles": ["jazz-acoustic-salon", "lofi-tape-rig"]},
        {"en": "vintage tube-mic warm coloration", "zh-CN": "复古电子管话筒暖色染色", "ensembles": ["jazz-acoustic-salon", "lofi-tape-rig", "pop-rock-band"]},
        {"en": "polished radio-ready pop mastering", "zh-CN": "现代唱片级明亮母带", "ensembles": ["pop-rock-band"]},
        {"en": "raw live garage band studio glue", "zh-CN": "现场乐队原始胶合质感", "ensembles": ["pop-rock-band"]},
        {"en": "natural uncompressed concert dynamic range", "zh-CN": "自然交响大动态无过压", "ensembles": ["symphony-orchestra", "jazz-acoustic-salon", "guofeng-folk-ensemble"]},
    ],
}


def _preset(
    pid: str,
    category: str,
    name_zh: str,
    name_en: str,
    summary_zh: str,
    summary_en: str,
    accent: str,
    style_zh: str,
    style_en: str,
    lead: list[str],
    harmony: list[str],
    bass: list[str],
    rhythm: list[str],
    texture: list[str],
    emotion_zh: str,
    emotion_en: str,
    arc_zh: str,
    arc_en: str,
    atmo_zh: str,
    atmo_en: str,
    mixing: list[str],
    bpm: int,
    keyscale: str,
    timesignature: int = 4,
    duration: int = 30,
    seed: int = 7000,
    instrumental: bool = True,
    vocal_zh: str = "",
    vocal_en: str = "",
    language: str = "",
    sections: list[dict[str, str]] | None = None,
    energy: str = "medium",
    percussive: bool = True,
    stereo_wide: bool = True,
    purity_profile: str | None = None,
) -> dict[str, Any]:
    default_sections = sections or [
        {"tag": "Intro", "cue": f"{lead[0]} opening motif", "lyrics": ""},
        {"tag": "Theme A", "cue": f"{', '.join(lead + bass + rhythm[:1])}", "lyrics": ""},
        {"tag": "Development", "cue": f"{', '.join(harmony[:1] + texture[:1])}, fuller arrangement", "lyrics": ""},
        {"tag": "Outro", "cue": "clean musical cadence and tail", "lyrics": ""},
    ]
    preset_obj: dict[str, Any] = {
        "id": pid,
        "category": category,
        "name": {"zh-CN": name_zh, "en": name_en},
        "summary": {"zh-CN": summary_zh, "en": summary_en},
        "accent": accent,
        "style": {"zh-CN": style_zh, "en": style_en},
        "instruments": {
            "lead": lead,
            "harmony": harmony,
            "bass": bass,
            "rhythm": rhythm,
            "texture": texture,
        },
        "emotion": {"zh-CN": emotion_zh, "en": emotion_en},
        "dynamic_arc": {"zh-CN": arc_zh, "en": arc_en},
        "atmosphere": {"zh-CN": atmo_zh, "en": atmo_en},
        "mixing_post": mixing,
        "instrumental": instrumental,
        "vocal_style": {"zh-CN": vocal_zh, "en": vocal_en},
        "language": language,
        "bpm": bpm,
        "keyscale": keyscale,
        "timesignature": timesignature,
        "duration": duration,
        "seed": seed,
        "abc": DEFAULT_MUSIC_ABC,
        "lock_plan_caption": False,
        "sections": default_sections,
        "expected_profile": {
            "energy": energy,
            "percussive": percussive,
            "stereo_wide": stereo_wide,
            "vocal": not instrumental,
        },
    }
    if purity_profile:
        preset_obj["purity_profile"] = purity_profile
    return preset_obj


# 36 Studio-Crafted Editable Musician Presets (6 families x 6 presets)
MUSICIAN_PRESETS: list[dict[str, Any]] = [
    # ==================== 1. Game & Retro (6) ====================
    _preset(
        "01-8bit-virtuoso", "game-retro",
        "8-bit HD 冒险 · 复古像素炫技", "8-bit HD Adventure · Retro Chip Virtuoso",
        "高清立体声 8-bit HD 复古像素冒险 BGM，双声部方波对位与高速巴洛克琶音（含纯干 8-bit 硬件锁词变体）。",
        "HD stereo 8-bit HD retro pixel adventure BGM with dual square-wave melodies and rapid baroque arpeggios (includes pure locked 8-bit hardware variants).",
        "#22c55e",
        "复古 8-bit HD 演奏家冒险 Chiptune", "Virtuoso 8-bit HD chiptune video game adventure theme",
        ["dual NES square-wave lead"], ["fast pulse-wave chiptune arpeggios"], ["bouncy triangle-wave bassline"],
        ["crisp noise-channel 8-bit drums"], ["sparkling high chiptune chimes"],
        "欢快、热血、充满冒险精神", "playful, heroic, and adventurous",
        "开篇即抓耳主旋律，双声部对位推进至明快循环", "immediate catchy hook with energetic countermelody drive",
        "明媚经典像素动作冒险关卡", "sunlit retro pixel platformer stage",
        ["authentic dry console chip acoustics", "crisp punchy modern transient snap"],
        bpm=132, keyscale="C major", duration=30, seed=7101, energy="high", percussive=True, stereo_wide=False,
        purity_profile="retro-chip-hybrid",
    ),
    _preset(
        "02-8bit-twilight-town", "game-retro",
        "像素 RPG · 黄昏小镇", "Pixel RPG · Twilight Town",
        "温柔怀旧的像素 RPG 城镇 BGM，脉冲波轻柔琶音与柔和空间混响。",
        "Nostalgic twilight pixel RPG town theme with shimmering pulse-wave arpeggios and retro warmth.",
        "#10b981",
        "怀旧像素 RPG 城镇氛围 BGM", "Nostalgic pixel RPG town ambience BGM",
        ["gentle pulse-wave bell melody"], ["shimmering soft filtered chip pads"], ["warm triangle-wave bassline"],
        ["soft minimal noise-channel brush pulse"], ["sparkling high chiptune chimes"],
        "怀旧、微甜微涩、宁静安详", "nostalgic, bittersweet, and gentle",
        "平稳可无缝循环，伴随柔和和声流转", "steady seamless loopable groove with tender melodic variations",
        "黄昏灯火点亮的青石板像素小镇", "lantern-lit cobblestone pixel RPG town at twilight",
        ["subtle retro spatial chip reverb", "warm analog tape saturation"],
        bpm=108, keyscale="G major", duration=30, seed=7102, energy="medium", percussive=False, stereo_wide=True,
        purity_profile="retro-chip-hybrid",
    ),
    _preset(
        "03-8bit-boss-battle", "game-retro",
        "8-bit HD 高燃 Boss 战", "8-bit HD High-Energy Boss Battle",
        "154 BPM 动作 RPG Boss 战 8-bit HD 疾走芯片摇滚，凌厉小调双声部与密集鼓点（含纯干 8-bit 硬件锁词变体）。",
        "154 BPM high-stakes 8-bit HD boss battle theme with frantic minor-key arpeggios and driving drums (includes pure locked 8-bit hardware variant).",
        "#16a34a",
        "高燃 8-bit HD 芯片摇滚 Boss 战 BGM", "Intense high-energy 8-bit HD boss battle chiptune",
        ["frantic dual square-wave lead"], ["rapid minor-key chiptune arpeggios"], ["galloping triangle-wave bassline"],
        ["snappy fast noise-channel snare rolls"], ["sharp chip octave accents"],
        "紧迫、激昂、肾上腺素飙升", "urgent, intense, high-stakes adrenaline",
        "紧绷律动持续累积张力，冲向英雄对抗高潮", "tense rhythmic pulse building relentlessly toward dramatic peak",
        "像素城堡最终决战大厅", "retro pixel fortress final boss arena",
        ["authentic dry console chip acoustics", "crisp punchy modern transient snap"],
        bpm=154, keyscale="E minor", duration=30, seed=7103, energy="high", percussive=True, stereo_wide=False,
        purity_profile="retro-chip-hybrid",
    ),
    _preset(
        "04-16bit-snes-fantasy", "game-retro",
        "16-bit 超任奇幻世界地图", "16-bit SNES Fantasy Overworld",
        "90 年代经典 16-bit JRPG 大地图交响，采样铜管、长笛与复古竖琴。",
        "Classic 1990s 16-bit SNES JRPG overworld theme with warm sampled brass, flute, and harp.",
        "#4ade80",
        "经典 16-bit SNES JRPG 奇幻管弦配乐", "Classic 1990s 16-bit SNES JRPG fantasy overworld music",
        ["16-bit SNES brass & flute lead"], ["warm retro sampled strings & harp arpeggios"], ["melodic synth contrabass"],
        ["crisp marching snare & retro timpani"], ["delicate celesta bell droplets"],
        "憧憬、英雄气概、温暖宏大", "uplifting, noble, and adventurous",
        "英雄号角启程，中段悠扬展开后昂扬回归", "heroic opening fanfare flowing into soaring melody and grand return",
        "辽阔奇幻大陆的晴朗大地图", "vast sunny 16-bit fantasy kingdom overworld",
        ["subtle retro spatial chip reverb", "warm analog tape saturation"],
        bpm=120, keyscale="D major", duration=30, seed=7104, energy="high", percussive=True, stereo_wide=True,
        purity_profile="retro-chip-hybrid",
    ),
    _preset(
        "05-cyber-stealth-bgm", "game-bgm",
        "赛博潜行任务 · 脉冲电子", "Cyber Stealth Mission · Pulsing Tech",
        "紧张克制的赛博特工潜行 BGM，低通脉冲合成贝斯与精密科技节拍。",
        "Tense restrained cyberpunk stealth mission BGM with pulsing analog bass and crisp glitch percussion.",
        "#059669",
        "赛博朋克潜行游戏脉冲电子配乐", "Tense cyberpunk stealth video game electronic soundtrack",
        ["minimalist plucked analog synth motif"], ["dark brooding sub-harmonic synth pads"], ["pulsing 1980s Moog synth bass"],
        ["tight minimal electronic kick & metallic hi-hats"], ["subtle digital telemetry clicks"],
        "冷静、神秘、蓄势待发", "dark, focused, mysterious, and suspenseful",
        "稳定克制脉冲律动，层层叠加科技紧张感", "steady hypnotic stealth pulse gradually layering tension",
        "霓虹雨夜高楼潜入渗透通道", "rainy neon corporate tower stealth corridor at midnight",
        ["crisp punchy modern transient snap", "wide cinematic stereo panorama"],
        bpm=112, keyscale="C minor", duration=30, seed=7105, energy="medium", percussive=True, stereo_wide=True,
    ),
    _preset(
        "06-cozy-pixel-farm", "game-bgm",
        "治愈系独立像素农场", "Cozy Indie Pixel Farm Morning",
        "阳光明媚的像素种田游戏晨曲，木琴、原声吉他与轻快长笛旋律。",
        "Cheerful cozy indie pixel farming game morning theme with marimba, acoustic guitar, and flute.",
        "#84cc16",
        "治愈系独立像素农场模拟游戏配乐", "Cozy indie pixel farming simulation game soundtrack",
        ["playful wooden marimba & flute melody"], ["bright fingerpicked acoustic guitar chords"], ["warm acoustic upright bass"],
        ["light shaker & soft woodblock groove"], ["delicate celesta bell droplets"],
        "轻松、阳光、惬意治愈", "warm, cheerful, cozy, and wholesome",
        "平稳可无缝循环的晨间轻快律动", "steady seamless loopable cheerful morning groove",
        "晨露微光中的田园像素小镇", "sunlit countryside pixel farm village in spring morning",
        ["close-miked intimate wooden room bloom", "crisp punchy modern transient snap"],
        bpm=110, keyscale="G major", duration=30, seed=7106, energy="medium", percussive=True, stereo_wide=True,
    ),

    # ==================== 2. Lo-fi & Chillhop (6) ====================
    _preset(
        "07-lofi-study-classic", "lofi-chill",
        "经典 Lofi 学习节拍", "Classic Lo-fi Study Beats",
        "复古 Rhodes 电钢琴爵士和弦、做旧 Boom-Bap 鼓组与温暖黑胶底噪。",
        "Classic lo-fi hip hop study beat with dusty Rhodes chords, boom-bap drums, and vinyl crackle.",
        "#f59e0b",
        "经典复古 Lofi Hip-Hop 学习节拍", "Classic chill lo-fi hip hop study instrumental beat",
        ["dusty Rhodes electric piano"], ["warm Rhodes maj7 chords"], ["warm rounded sub-bass"],
        ["mellow dusty boom-bap drums"], ["warm vinyl crackle & gentle dust"],
        "放松、专注、温暖慵懒", "relaxed, warm, nostalgic, and focused",
        "平稳可无缝循环的松弛摇摆律动", "steady seamless loopable chill groove with subtle chord fills",
        "午后洒满阳光的书桌与黑胶唱片机", "sunlit cozy study desk with spinning vinyl record",
        ["muffled low-pass high-cut lo-fi warmth", "warm analog tape saturation"],
        bpm=78, keyscale="F major", duration=30, seed=7201, energy="low", percussive=True, stereo_wide=True,
    ),
    _preset(
        "08-lofi-tokyo-rain", "lofi-chill",
        "深夜东京雨窗 · 氛围 Lofi", "Late-Night Tokyo Rain · Ambient Lo-fi",
        "浸润磁带颤音与弹簧混响的深夜氛围 Lofi，羽毛般轻柔刷鼓与雨夜暖意。",
        "Rain-drenched Tokyo midnight ambient lo-fi with tape flutter Rhodes and spring reverb.",
        "#d97706",
        "深夜雨夜东京氛围 Lofi 节拍", "Late-night rain-drenched Tokyo ambient lo-fi beat",
        ["distant muffled Rhodes electric piano"], ["dreamy floating Rhodes maj7 voicings"], ["soft warm rounded sub-bass"],
        ["feather-light brushed dusty snare"], ["rain-like soft tape hiss"],
        "沉静、温柔忧郁、深夜治愈", "deeply calm, wistful, and meditative",
        "缓慢呼吸式深夜律动，细腻和声漂移", "slow-breathing nocturnal groove with unhurried harmonic drift",
        "深夜细雨绵绵的东京窗边夜景", "late-night rain-drenched Tokyo window overlooking distant neon",
        ["gentle tape wow-and-flutter", "vintage spring reverb", "muffled low-pass high-cut lo-fi warmth"],
        bpm=66, keyscale="D minor", duration=30, seed=7202, energy="low", percussive=False, stereo_wide=True,
    ),
    _preset(
        "09-jazzhop-vinyl-groove", "lofi-chill",
        "Jazzhop 复古采样爵士说唱", "Jazzhop Vintage Sample Groove",
        "黄金年代 Jazzhop 伴奏，萨克斯风片段、爵士钢琴采样与摇摆碎拍。",
        "Golden-era jazzhop instrumental with warm alto sax hooks, dusty piano chops, and swing drums.",
        "#fbbf24",
        "复古黑胶采样 Jazzhop 爵士嘻哈伴奏", "Golden-era vintage jazzhop hip-hop instrumental",
        ["smooth alto saxophone"], ["dusty sampled jazz piano chords"], ["walking upright double bass"],
        ["swung dusty boom-bap drums"], ["warm vinyl crackle & gentle dust"],
        "洒脱、酷雅、复古律动", "cool, suave, laid-back, and groovy",
        "稳定摇摆节拍贯穿，萨克斯即兴点缀", "steady swung groove with expressive sax hook phrasing",
        "傍晚复古黑胶唱片行与街头灯光", "twilight vintage vinyl record shop and mellow city street",
        ["warm analog tape saturation", "vintage tube-mic warm coloration"],
        bpm=88, keyscale="B♭ major", duration=30, seed=7203, energy="medium", percussive=True, stereo_wide=True,
    ),
    _preset(
        "10-vaporwave-mallsoft", "lofi-chill",
        "Vaporwave 复古蒸汽波", "Vaporwave Retro Dreamscape",
        "慢放 80 年代复古电钢与厚重合唱合成器，梦幻霓虹怀旧波纹。",
        "Dreamy slowed-down 1980s vaporwave with chorus-drenched electric piano and nostalgic synth pads.",
        "#e879f9",
        "80 年代复古梦幻蒸汽波 Vaporwave", "Dreamy 1980s nostalgic vaporwave electronic instrumental",
        ["detuned retro FM electric piano"], ["lush chorus-drenched analog synth pads"], ["warm sluggish retro synth bass"],
        ["slow reverberant 80s drum machine"], ["rain-like soft tape hiss"],
        "梦幻、迷离、超现实怀旧", "dreamy, hazy, nostalgic, and surreal",
        "缓慢漂浮的复古催眠循环", "slow hypnotic floating nostalgic loop",
        "粉色夕阳下的 80 年代霓虹复古回廊", "pastel sunset 1980s neon retro arcade atrium",
        ["gentle tape wow-and-flutter", "lush studio plate reverb", "muffled low-pass high-cut lo-fi warmth"],
        bpm=74, keyscale="A major", duration=30, seed=7204, energy="low", percussive=True, stereo_wide=True,
    ),
    _preset(
        "11-chillstep-night-glow", "lofi-chill",
        "Chillstep 温柔碎拍电子", "Chillstep Midnight Glow",
        "半速空灵电子碎拍，饱满温暖超低频与清澈晶体合成器琶音。",
        "Emotional half-time chillstep electronic track with lush warm sub-bass and crystalline arps.",
        "#38bdf8",
        "空灵柔美半速 Chillstep 电子氛围", "Emotional melodic half-time chillstep electronic instrumental",
        ["crystalline plucked synth melody"], ["lush wide ambient synth pads"], ["deep warm rolling sub-bass"],
        ["soft half-time electronic kick & crisp rim-snare"], ["crystalline micro-arpeggio starlight"],
        "温柔、治愈、略带星空感伤", "emotional, soothing, hopeful, and atmospheric",
        "空灵铺底引入，温柔半速节拍徐徐推开", "ethereal pad intro blossoming into warm half-time electronic pulse",
        "午夜高空俯瞰城市微光", "midnight city skyline glowing under clear starry sky",
        ["wide cinematic stereo panorama", "lush studio plate reverb", "tight sidechain compression groove"],
        bpm=136, keyscale="E minor", duration=30, seed=7205, energy="medium", percussive=True, stereo_wide=True,
    ),
    _preset(
        "12-lofi-guitar-cafe", "lofi-chill",
        "咖啡馆指弹吉他 Lofi", "Acoustic Guitar Café Chillhop",
        "温暖干净的电吉他爵士分解和弦配轻柔 Lofi 鼓点，午后咖啡馆氛围。",
        "Warm clean jazz guitar arpeggios layered over soft lo-fi chillhop beat for sunny café afternoons.",
        "#fb923c",
        "温暖爵士吉他咖啡馆 Chillhop", "Warm jazz guitar café lo-fi chillhop instrumental",
        ["warm hollow-body clean electric guitar"], ["soft Rhodes electric piano accompaniment"], ["warm acoustic fretless bass"],
        ["soft rim-click boom-bap beat"], ["warm vinyl crackle & gentle dust"],
        "慵懒、惬意、阳光温暖", "cozy, sunny, gentle, and effortless",
        "平稳舒适的午后咖啡馆循环律动", "steady effortless sunny café groove with warm guitar fills",
        "窗边飘着咖啡香的街角木质咖啡馆", "sunlit wooden corner café with fresh coffee aroma",
        ["close-miked intimate wooden room bloom", "warm analog tape saturation"],
        bpm=82, keyscale="C major", duration=30, seed=7206, energy="low", percussive=True, stereo_wide=True,
    ),

    # ==================== 3. Orchestral & Cinematic (6) ====================
    _preset(
        "13-orchestra-epic-symphony", "orchestral-cinema",
        "史诗电影管弦乐团", "Epic Cinematic Symphony Orchestra",
        "全编制好莱坞史诗交响乐团：宏大弦乐、英雄圆号齐奏与震撼定音鼓。",
        "Full-scale epic cinematic symphony orchestra with sweeping strings, heroic brass, and timpani.",
        "#6366f1",
        "宏大史诗电影交响管弦乐团配乐", "Grand epic cinematic symphony orchestra film score",
        ["heroic French horn fanfare", "sweeping high violins"], ["sweeping legato string ensemble"], ["deep orchestral contrabass & tuba"],
        ["booming orchestral timpani & taiko"], ["subtle cinematic sub-boom risers"],
        "史诗、庄严、英雄气概与震撼", "epic, noble, heroic, and awe-inspiring",
        "低沉弦乐起势，逐步推升至震撼铜管与定音鼓高潮", "starts noble and brooding, swells dramatically into heroic full-orchestra climax",
        "宏大交响音乐厅与史诗战争银幕", "vast grand concert hall widescreen cinema soundstage",
        ["cavernous cathedral hall reverb", "wide cinematic stereo panorama", "natural uncompressed concert dynamic range"],
        bpm=86, keyscale="A minor", duration=30, seed=7301, energy="high", percussive=True, stereo_wide=True,
    ),
    _preset(
        "14-orchestra-nordic-mist", "orchestral-cinema",
        "北欧迷雾 · 空灵管弦氛围", "Nordic Mist · Ethereal Orchestral",
        "缓慢绽放的大提琴与高把位泛音小提琴，远方圆号与钢片琴回响山谷。",
        "Ethereal Nordic orchestral ambience with blooming cellos, sul-tasto violins, and distant horn.",
        "#818cf8",
        "北欧空灵自然风光管弦氛围配乐", "Vast ethereal Nordic mountain-mist orchestral ambient score",
        ["distant solitary French horn", "sul-tasto shimmering high violins"], ["resonant low cello drone"], ["deep soft orchestral contrabass"],
        ["no drums, drumless free-flowing ambience"], ["delicate celesta bell droplets"],
        "空灵、静谧、敬畏而疗愈", "ethereal, serene, awe-inspiring, and contemplative",
        "缓慢呼吸式绵长弦乐推进，无鼓自然延展", "slow-breathing undulating orchestral swells with unhurried drift",
        "黎明薄雾笼罩的北欧冰川山谷", "misty Nordic mountain valley at frozen dawn",
        ["cavernous cathedral hall reverb", "wide cinematic stereo panorama", "natural uncompressed concert dynamic range"],
        bpm=68, keyscale="D minor", duration=30, seed=7302, energy="low", percussive=False, stereo_wide=True,
    ),
    _preset(
        "15-orchestra-fantasy-overture", "orchestral-cinema",
        "奇幻冒险交响序曲", "Fantasy Adventure Symphonic Overture",
        "充满想象力的奇幻电影序曲，灵动木管、跳弓弦乐、竖琴与明快圆号。",
        "Whimsical soaring fantasy film overture with lively woodwinds, spiccato strings, harp, and horns.",
        "#a855f7",
        "奇幻冒险交响乐团电影序曲", "Whimsical soaring fantasy adventure symphonic overture",
        ["bright concert flute & heroic French horn"], ["lively spiccato strings & concert harp glissandos"], ["bouncy orchestral pizzicato bass"],
        ["crisp orchestral snare & light timpani"], ["delicate celesta bell droplets"],
        "奇幻、振奋、充满希望与魔力", "magical, wondrous, joyful, and soaring",
        "竖琴微光引入，木管与弦乐层层跃动升腾", "sparkling harp opening surging into joyful soaring adventure theme",
        "云端浮空城堡与奇幻飞艇启航", "floating sky-citadel adventure in golden clouds",
        ["wide cinematic stereo panorama", "lush studio plate reverb", "natural uncompressed concert dynamic range"],
        bpm=116, keyscale="D major", duration=30, seed=7303, energy="high", percussive=True, stereo_wide=True,
    ),
    _preset(
        "16-cinema-thriller-pulse", "orchestral-cinema",
        "悬疑惊悚 · 脉冲弦乐配乐", "Suspense Thriller · Ostinato Pulse",
        "现代诺兰式悬疑电影配乐，紧绷断奏低音大提琴、节拍器脉冲与低沉铜管。",
        "Modern cinematic thriller score with urgent cello ostinato, ticking pulse, and dark brass swells.",
        "#475569",
        "现代电影悬疑惊悚脉冲管弦配乐", "Modern cinematic suspense thriller orchestral-hybrid score",
        ["urgent staccato cello ostinato"], ["dark brooding low brass & trembling strings"], ["deep ominous sub-synth & contrabass"],
        ["tense clock-like metallic percussion & deep pulses"], ["subtle cinematic sub-boom risers"],
        "紧张、悬疑、迫近的危机感", "dark, tense, urgent, and suspenseful",
        "精密脉冲层层递进，持续拉升紧迫张力", "tense rhythmic ostinato building relentlessly toward dramatic peak",
        "暴雨夜密室推理与倒计时追逐", "high-stakes midnight mystery countdown",
        ["crisp punchy modern transient snap", "wide cinematic stereo panorama"],
        bpm=124, keyscale="C minor", duration=30, seed=7304, energy="high", percussive=True, stereo_wide=True,
    ),
    _preset(
        "17-chamber-string-quartet", "orchestral-cinema",
        "温情室内弦乐四重奏", "Warm Chamber String Quartet",
        "细腻亲密的古典室内乐弦乐四重奏，两把小提琴、中提琴与大提琴对话。",
        "Intimate lyrical classical string quartet with expressive violin, viola, and cello counterpoint.",
        "#c084fc",
        "古典温情室内乐弦乐四重奏", "Intimate lyrical classical chamber string quartet",
        ["expressive solo violin"], ["warm interlocking second violin & viola harmony"], ["rich singing solo cello"],
        ["no drums, drumless free-flowing ambience"], ["subtle natural bow-resin & wood resonance"],
        "温情、典雅、细腻动人", "tender, warm, graceful, and deeply lyrical",
        "优雅室内乐声部对话，情感柔和起伏", "intimate conversational phrasing with graceful expressive swells",
        "午后暖阳洒落的木质古典音乐沙龙", "sunlit wooden classical chamber music salon",
        ["close-miked intimate wooden room bloom", "natural uncompressed concert dynamic range"],
        bpm=76, keyscale="G major", timesignature=3, duration=30, seed=7305, energy="low", percussive=False, stereo_wide=True,
    ),
    _preset(
        "18-scifi-interstellar-organ", "orchestral-cinema",
        "科幻星际 · 管风琴与铜管", "Sci-Fi Interstellar · Pipe Organ & Brass",
        "宏阔宇宙科幻配乐，教堂管风琴循环琶音、宏大圆号与深邃低频。",
        "Awe-inspiring sci-fi space score with hypnotic pipe organ arpeggios, soaring brass, and deep bass.",
        "#3b82f6",
        "科幻星际史诗管风琴与交响配乐", "Awe-inspiring sci-fi cosmic pipe organ and orchestral score",
        ["hypnotic cathedral pipe organ arpeggios", "soaring French horn theme"], ["expansive sustained string chords"], ["massive low pipe organ pedals"],
        ["deep cinematic pulsing timpani"], ["crystalline micro-arpeggio starlight"],
        "宏阔、悲壮、对宇宙的敬畏", "vast, solemn, emotional, and awe-inspiring",
        "管风琴星辰般渐起，宏大交响层层叠升", "hypnotic organ pulse swelling inexorably into colossal cosmic climax",
        "穿越虫洞的深空星际飞船舷窗", "vast cosmic horizon viewed from deep-space vessel",
        ["cavernous cathedral hall reverb", "wide cinematic stereo panorama", "natural uncompressed concert dynamic range"],
        bpm=78, keyscale="A minor", timesignature=3, duration=30, seed=7306, energy="medium", percussive=False, stereo_wide=True,
    ),

    # ==================== 4. Pop, Rock & Vocals (6) ====================
    _preset(
        "19-modern-pop-groove", "pop-rock-vocal",
        "现代流行音乐 · 明快律动", "Modern Pop · Bright Radio Groove",
        "干净饱满的现代流行音乐编曲，律动钢琴、清脆电吉他与现代鼓组。",
        "Polished modern upbeat pop instrumental with rhythmic piano, bright guitar accents, and punchy drums.",
        "#f43f5e",
        "现代明快流行音乐编曲", "Polished upbeat modern pop instrumental",
        ["bright rhythmic acoustic piano & catchy synth hook"], ["clean chorus electric guitar chords"], ["punchy tight modern pop bass"],
        ["clean modern pop drum kit"], ["crisp finger snaps & subtle synth sparkles"],
        "阳光、自信、轻快向上", "uplifting, sparkling, joyful, and confident",
        "开篇即抓耳律动，副歌宽阔明亮展开", "immediate catchy groove opening into bright wide chorus lift",
        "明媚现代都市街道与阳光午后", "modern sunlit city avenue with vibrant energy",
        ["polished radio-ready pop mastering", "crisp punchy modern transient snap", "wide cinematic stereo panorama"],
        bpm=118, keyscale="A major", duration=30, seed=7401, energy="high", percussive=True, stereo_wide=True,
    ),
    _preset(
        "20-synthpop-vocal-en", "pop-rock-vocal",
        "霓虹合成器流行 · 英文女声", "Neon Synth-Pop · English Female Vocal",
        "带完整英文歌词与段落标签的现代合成器流行女声，副歌饱满和声叠录。",
        "Sparkling modern synth-pop song with expressive English female vocals and stacked chorus harmonies.",
        "#ec4899",
        "现代霓虹合成器流行女声歌曲", "Modern sparkling synth-pop song with bright expressive female lead vocal",
        ["soaring analog synth lead"], ["bright stacked synth chords"], ["pulsing 1980s Moog synth bass"],
        ["clean modern pop drum kit"], ["crystalline micro-arpeggio starlight"],
        "闪耀、浪漫、充满都市夜晚活力", "uplifting, romantic, sparkling, and nostalgic",
        "清爽主歌过渡至宽阔和声爆发副歌", "clean intimate verse lifting into wide stacked-harmony chorus",
        "霓虹海滨夜景与璀璨都市天际线", "modern sparkling night-drive coastal skyline",
        ["polished radio-ready pop mastering", "tight sidechain compression groove", "lush studio plate reverb"],
        bpm=118, keyscale="A major", duration=35, seed=7402, instrumental=False,
        vocal_zh="清亮富有表现力的流行女声，副歌带层叠和声",
        vocal_en="bright expressive female pop lead vocal with lush stacked chorus harmonies",
        language="en",
        sections=[
            {"tag": "Intro", "cue": "Shimmering Synth Arpeggio, Soft Kick", "lyrics": ""},
            {"tag": "Verse 1", "cue": "Bright Female Vocal, Warm Pulsing Bass", "lyrics": "City lights are melting into silver rain\nEvery midnight echo calls your name"},
            {"tag": "Chorus", "cue": "Full Synth-Pop Arrangement, Stacked Harmonies", "lyrics": "Stay with me until the neon fades to gold\nDancing on the skyline, never growing old"},
            {"tag": "Outro", "cue": "Synth Tail Fades", "lyrics": ""},
        ],
        energy="high", percussive=True, stereo_wide=True,
    ),
    _preset(
        "21-guofeng-vocal-zh", "pop-rock-vocal",
        "中文国风抒情 · 温柔女声", "Mandarin Guofeng Ballad · Female Vocal",
        "中式古风抒情流行女声，古筝竹笛交织弦乐，附完整中文分段歌词。",
        "Tender Mandarin Chinese guofeng pop ballad with clear female vocals, guzheng, flute, and strings.",
        "#fb7185",
        "中文国风抒情流行女声歌曲", "Modern Chinese guofeng pop ballad with clear tender Mandarin female vocal",
        ["plucked guzheng melody", "bamboo dizi flute"], ["sweeping legato string ensemble"], ["warm acoustic fretless bass"],
        ["soft modern acoustic ballad percussion"], ["subtle wind-chime ripples"],
        "温柔、诗意、隽永动人", "tender, poetic, bittersweet, and graceful",
        "稀疏古筝人声浅唱，副歌弦乐舒展升华", "intimate sparse guzheng verse swelling smoothly into emotional full-strings chorus",
        "细雨轻落的青石小巷与江南竹林", "misty Jiangnan stone-paved alley in gentle spring rain",
        ["lush studio plate reverb", "polished radio-ready pop mastering", "wide cinematic stereo panorama"],
        bpm=76, keyscale="G major", duration=35, seed=7403, instrumental=False,
        vocal_zh="清澈温柔的中文流行女声，吐字细腻有画面感",
        vocal_en="clear tender Mandarin female lead vocal, intimate phrasing with emotional chorus swell",
        language="zh",
        sections=[
            {"tag": "Intro", "cue": "Guzheng Arpeggios, Soft Bamboo Flute", "lyrics": ""},
            {"tag": "Verse 1", "cue": "Tender Female Vocal, Sparse Guzheng", "lyrics": "青石小巷细雨轻落屋檐\n一盏灯火照亮旧日诗篇"},
            {"tag": "Chorus", "cue": "Full Strings Swell, Emotional Female Vocal", "lyrics": "风过竹林吹散几度流年\n清歌一曲留驻山水之间"},
            {"tag": "Outro", "cue": "Solo Flute Fades", "lyrics": ""},
        ],
        energy="medium", percussive=True, stereo_wide=True,
    ),
    _preset(
        "22-indie-rock-drive", "pop-rock-vocal",
        "复古独立摇滚 · 公路驾驶", "Retro Indie Rock · Highway Drive",
        "充满生气的复古独立摇滚乐队，清脆过载双吉他、推进贝斯与现场鼓组。",
        "Energetic retro indie rock band instrumental with jangly overdriven guitars and live driving drums.",
        "#ef4444",
        "复古独立摇滚乐队器乐", "Energetic retro indie rock band instrumental",
        ["jangly crunchy overdriven electric guitar"], ["clean chorus electric guitar chords"], ["punchy picked electric bass"],
        ["driving energetic rock drums"], ["natural live guitar amp room air"],
        "自由、洒脱、青春热血", "energetic, carefree, raw, and uplifting",
        "清脆吉他扫弦开场，全乐队酣畅推进", "bright guitar riff intro exploding into driving full-band groove",
        "黄昏金色公路上的敞篷车驾驶", "golden-hour open highway road trip",
        ["raw live garage band studio glue", "warm analog tape saturation"],
        bpm=128, keyscale="E major", duration=30, seed=7404, energy="high", percussive=True, stereo_wide=True,
    ),
    _preset(
        "23-anime-pop-punk", "pop-rock-vocal",
        "热血动漫 OP · 流行朋克", "Anime Opening · High-Speed Pop-Punk",
        "166 BPM 日系热血动漫片头曲风，高速失真吉他切音、疾走鼓点与亮眼钢琴。",
        "166 BPM high-energy anime J-rock pop-punk instrumental with fast power chords and bright piano.",
        "#f97316",
        "日系热血动漫流行朋克 J-Rock", "High-energy Japanese anime opening pop-punk J-rock instrumental",
        ["bright distorted lead electric guitar", "energetic bright piano riff"], ["fast power-chord rhythm guitars"], ["punchy picked electric bass"],
        ["fast driving punk rock drums with snare fills"], ["energetic crash cymbal accents"],
        "燃、爽朗、全力奔跑的少年感", "explosive, triumphant, bright, and high-energy",
        "开篇疾走吉他炸裂，全程高燃不掉速", "explosive immediate intro with relentless high-octane chorus energy",
        "蓝天白云下的热血青春校园与赛道", "bright blue-sky anime stadium and rushing wind",
        ["crisp punchy modern transient snap", "polished radio-ready pop mastering"],
        bpm=166, keyscale="D major", duration=30, seed=7405, energy="high", percussive=True, stereo_wide=True,
    ),
    _preset(
        "24-smooth-rnb-night", "pop-rock-vocal",
        "丝滑 R&B · 都市微醺夜曲", "Smooth Neo-Soul R&B · Midnight Groove",
        "丝滑现代 Neo-Soul / R&B 律动，深情电钢琴、润泽电吉他与沉稳低频。",
        "Silky modern neo-soul R&B instrumental with lush electric piano, soulful guitar licks, and deep pocket.",
        "#e11d48",
        "丝滑现代都市 Neo-Soul R&B 器乐", "Silky modern urban neo-soul R&B instrumental",
        ["soulful clean electric guitar licks", "dusty Rhodes electric piano"], ["lush extended R&B synth chords"], ["warm rounded sub-bass"],
        ["laid-back crisp R&B snare & deep kick pocket"], ["subtle finger snaps & warm vinyl shimmer"],
        "迷人、深情、午夜微醺松弛", "sensual, warm, smooth, and deeply relaxed",
        "稳健丝滑律动口袋，吉他与电钢交替呼应", "deep laid-back pocket groove with expressive guitar and Rhodes interplay",
        "高空落地窗外的城市温柔夜景", "warm high-rise lounge overlooking glowing midnight city",
        ["vintage tube-mic warm coloration", "lush studio plate reverb", "polished radio-ready pop mastering"],
        bpm=84, keyscale="F# minor", duration=30, seed=7406, energy="medium", percussive=True, stereo_wide=True,
    ),

    # ==================== 5. Jazz, Folk & Acoustic (6) ====================
    _preset(
        "25-cafe-jazz-trio", "jazz-folk-acoustic",
        "爵士咖啡馆 · 经典三重奏", "Cool Café Jazz Trio",
        "原声三角钢琴即兴、行走低音提琴与细腻刷鼓摇摆律动，经典爵士三重奏。",
        "Classic acoustic café jazz trio with grand piano improvisation, walking upright bass, and brushed drums.",
        "#eab308",
        "经典咖啡馆原声爵士三重奏", "Classic smooth acoustic café jazz piano trio instrumental",
        ["acoustic grand piano"], ["warm jazz piano chord voicings"], ["walking upright double bass"],
        ["soft brushed jazz snare & ride"], ["warm intimate acoustic room air"],
        "惬意、优雅、轻快摇摆", "warm, cozy, sophisticated, and swinging",
        "钢琴即兴主题流动，贝斯与刷鼓默契托底", "flowing piano improvisation anchored by steady walking bass swing",
        "午后阳光与黑胶唱片的复古咖啡馆", "warm sunlit vintage jazz café",
        ["close-miked intimate wooden room bloom", "vintage tube-mic warm coloration"],
        bpm=94, keyscale="B♭ major", duration=30, seed=7501, energy="medium", percussive=True, stereo_wide=True,
    ),
    _preset(
        "26-midnight-cool-jazz", "jazz-folk-acoustic",
        "午夜雨夜 · 酷爵士氛围", "Midnight Rainy Bistro · Ambient Cool Jazz",
        "稀疏深邃的弱音小号与毛毡钢琴，低音提琴余韵与丝丝细雨般吊镲。",
        "Smoky late-night ambient cool jazz with sparse muted trumpet, felt piano, and whisper-soft cymbals.",
        "#ca8a04",
        "午夜烛光雨夜酷爵士氛围", "Midnight candlelit rainy bistro ambient cool jazz",
        ["muted jazz trumpet", "warm felt upright piano"], ["sparse nocturnal minor9 piano voicings"], ["slow breathing upright double bass"],
        ["whisper-soft cymbal swells & brushed snare"], ["subtle intimate vintage room ambience"],
        "深沉、私密、微醺怀旧", "smoky, introspective, tranquil, and late-night noir",
        "缓慢留白式即兴，充满电影夜色呼吸感", "unhurried spacious phrasing with moody nocturnal breathing room",
        "午夜烛光摇曳的雨夜地下爵士酒馆", "candlelit smoky midnight jazz bistro in gentle rain",
        ["vintage tube-mic warm coloration", "vintage spring reverb", "close-miked intimate wooden room bloom"],
        bpm=72, keyscale="D minor", duration=30, seed=7502, energy="low", percussive=False, stereo_wide=True,
    ),
    _preset(
        "27-bossa-nova-sunset", "jazz-folk-acoustic",
        "海风午后 · 波萨诺瓦", "Coastal Sunset · Bossa Nova",
        "阳光慵懒的巴西波萨诺瓦，尼龙弦吉他切分和弦、清脆沙锤与轻柔电钢。",
        "Sunlit Brazilian bossa nova with syncopated nylon guitar, rim-click shaker groove, and warm Rhodes.",
        "#06b6d4",
        "阳光海边巴西波萨诺瓦轻爵士", "Warm sunlit Brazilian bossa nova lounge instrumental",
        ["nylon-string classical guitar"], ["warm Rhodes maj7 chords"], ["warm acoustic upright bass"],
        ["syncopated bossa nova rim-click & shaker"], ["subtle gentle seaside breeze warmth"],
        "阳光、轻松、度假般慵懒愉悦", "breezy, sunny, warm, and effortlessly cheerful",
        "标志性波萨诺瓦切分律动，轻松惬意循环", "steady syncopated bossa nova groove with breezy melodic phrasing",
        "海风轻拂的阳光海岸露天咖啡座", "sunlit coastal seaside café breeze at golden hour",
        ["close-miked intimate wooden room bloom", "warm analog tape saturation"],
        bpm=112, keyscale="F major", duration=30, seed=7503, energy="medium", percussive=True, stereo_wide=True,
    ),
    _preset(
        "28-acoustic-folk-fingerstyle", "jazz-folk-acoustic",
        "原声民谣 · 钢弦指弹吉他", "Acoustic Indie Folk · Fingerstyle Guitar",
        "清澈明快的钢弦指弹民谣吉他、曼陀林复调对位与温暖原声低音。",
        "Warm organic indie folk with crisp fingerpicked steel guitar, mandolin counterpoint, and acoustic bass.",
        "#14b8a6",
        "温暖原声独立民谣指弹器乐", "Warm organic acoustic indie folk instrumental",
        ["fingerpicked steel-string guitar"], ["gentle mandolin counterpoint"], ["warm acoustic fretless bass"],
        ["soft acoustic shaker & light cajon"], ["natural wooden string-fret warmth"],
        "真诚、明朗、自然质朴", "warm, earthy, heartfelt, and hopeful",
        "清澈指弹起手，曼陀林与轻打击乐自然加入", "crisp fingerpicking intro welcoming warm mandolin and gentle groove",
        "微风轻拂的阳光草地与原木工作室", "sunlit organic wooden acoustic studio",
        ["close-miked intimate wooden room bloom", "natural uncompressed concert dynamic range"],
        bpm=98, keyscale="G major", duration=30, seed=7504, energy="medium", percussive=True, stereo_wide=True,
    ),
    _preset(
        "29-forest-cabin-ambient-folk", "jazz-folk-acoustic",
        "森林木屋 · 氛围原声民谣", "Forest Cabin · Atmospheric Folk",
        "近场拾音尼龙与钢弦指弹吉他，融合温柔风琴长音与自然木质房润。",
        "Golden-hour forest cabin ambient folk with intimate fingerstyle guitar and distant harmonium drone.",
        "#0d9488",
        "日落森林木屋氛围原声民谣", "Golden-hour forest cabin atmospheric acoustic folk",
        ["intimate nylon-string classical guitar", "fingerpicked steel-string guitar"], ["warm acoustic organ & harmonium"], ["soft resonant low acoustic bass"],
        ["no drums, drumless free-flowing ambience"], ["natural wooden string-fret warmth"],
        "安宁、治愈、回归自然的平和", "peaceful, restorative, warm, and deeply comforting",
        "无鼓舒缓指弹流动，风琴铺底如阳光漫入", "gentle drumless fingerstyle flow bathed in warm breathing harmonium",
        "夕阳金色光束穿透树梢的森林木屋", "golden-hour wooden forest cabin bathed in warm sunlight",
        ["close-miked intimate wooden room bloom", "lush studio plate reverb"],
        bpm=80, keyscale="D major", duration=30, seed=7505, energy="low", percussive=False, stereo_wide=True,
    ),
    _preset(
        "30-minimalist-felt-piano", "jazz-folk-acoustic",
        "极简近场 · 毛毡钢琴独奏", "Minimalist Intimate Felt Piano Solo",
        "治愈系近场拾音毛毡立式钢琴独奏，保留细腻机械琴键呼吸感，3/4 拍。",
        "Intimate close-miked minimalist felt piano solo in 3/4 waltz meter with tender Neo-classical harmony.",
        "#a78bfa",
        "极简新古典近场毛毡钢琴独奏", "Intimate minimalist Neo-classical solo felt upright piano",
        ["warm felt upright piano"], ["spacious sustained tender piano harmonies"], ["soft deep piano left-hand resonance"],
        ["no drums, drumless free-flowing ambience"], ["intimate mechanical piano hammer warmth"],
        "纯粹、温柔、略带诗意感伤", "tender, intimate, melancholic, and soothing",
        "三拍子温柔涟漪般起伏，自然安静收尾", "delicate 3/4 flowing arpeggios swelling gently and fading softly",
        "清晨微尘飘浮的安静木质琴房", "quiet wooden room filled with morning sunlight dust",
        ["close-miked intimate wooden room bloom", "natural uncompressed concert dynamic range"],
        bpm=72, keyscale="D major", timesignature=3, duration=30, seed=7506, energy="low", percussive=False, stereo_wide=True,
    ),

    # ==================== 6. World, Electronic & Ambient (6) ====================
    _preset(
        "31-guofeng-classic-ensemble", "world-electronic-ambient",
        "经典国风 · 古筝竹笛合奏", "Classic Chinese Guofeng Ensemble",
        "经典东方传统器乐合奏，清脆古筝琶音、亮丽竹笛主奏与婉转二胡呼应。",
        "Traditional Chinese guofeng instrumental with expressive guzheng, bamboo dizi flute, and erhu.",
        "#ef4444",
        "经典中式传统国风器乐合奏", "Traditional Chinese classical guofeng instrumental ensemble",
        ["plucked guzheng melody", "bamboo dizi flute"], ["lyrical erhu strings"], ["warm deep plucked ruan & cello bass"],
        ["light traditional Chinese woodblock & chime"], ["subtle wind-chime ripples"],
        "典雅、诗意、古韵悠扬", "poetic, graceful, serene eastern elegance",
        "古筝流泉引出竹笛主旋律，二胡婉转应和", "flowing guzheng opening leading into singing dizi flute and erhu dialogue",
        "雕梁画栋的古典园林水榭楼台", "classical Chinese garden pavilion beside tranquil lotus pond",
        ["lush studio plate reverb", "natural uncompressed concert dynamic range"],
        bpm=80, keyscale="D major", duration=30, seed=7601, energy="medium", percussive=True, stereo_wide=True,
    ),
    _preset(
        "32-guofeng-zen-courtyard", "world-electronic-ambient",
        "烟雨江南 · 禅意箫筝氛围", "Misty Jiangnan · Zen Ambient Guofeng",
        "无鼓空灵禅意国风，古筝泛音余韵、绵长洞箫气息与温暖低音大提琴铺底。",
        "Drumless zen ambient guofeng with resonant guzheng harmonics, airy xiao flute, and low cello drone.",
        "#dc2626",
        "烟雨江南水墨禅意氛围国风", "Misty Jiangnan courtyard zen ambient Chinese guofeng",
        ["breathy xiao bamboo flute", "resonant plucked guzheng harmonics"], ["resonant low cello drone"], ["deep soft sustained cello pedal"],
        ["no drums, drumless free-flowing ambience"], ["subtle wind-chime ripples"],
        "空灵、超然、水墨禅意静谧", "serene, contemplative, misty, and zen",
        "极简留白式慢速流动，余韵绵长消散", "unhurried spacious phrases decaying naturally into temple hall air",
        "清晨薄雾细雨中的江南竹林古院", "misty Jiangnan bamboo courtyard in morning rain",
        ["cavernous cathedral hall reverb", "wide cinematic stereo panorama", "natural uncompressed concert dynamic range"],
        bpm=62, keyscale="D major", duration=30, seed=7602, energy="low", percussive=False, stereo_wide=True,
    ),
    _preset(
        "33-japanese-zen-shakuhachi", "world-electronic-ambient",
        "日式和风 · 尺八与三味线", "Japanese Traditional · Shakuhachi & Koto",
        "经典和风东亚器乐，清越尺八笛声、颗粒感古筝与三味线拨弦、轻太鼓点缀。",
        "Evocative Japanese traditional fusion with airy shakuhachi flute, crisp koto plucks, and light taiko.",
        "#f43f5e",
        "日式和风传统尺八古筝器乐", "Evocative Japanese traditional shakuhachi and koto instrumental",
        ["Japanese shakuhachi flute"], ["koto & shamisen harmonic plucks"], ["deep resonant koto low strings"],
        ["light ceremonial taiko & wooden hyoshigi"], ["subtle wind-chime ripples"],
        "清幽、典雅、武士道禅韵", "graceful, atmospheric, refined, and contemplative",
        "清脆古筝点滴启幕，尺八悠长吹奏展开", "crisp koto plucks opening into soaring expressive shakuhachi melody",
        "落樱飘雪的京都古寺枯山水庭院", "tranquil Kyoto wooden temple garden at dusk",
        ["lush studio plate reverb", "wide cinematic stereo panorama"],
        bpm=74, keyscale="A minor", duration=30, seed=7603, energy="medium", percussive=True, stereo_wide=True,
    ),
    _preset(
        "34-cyberpunk-synthwave", "world-electronic-ambient",
        "赛博朋克 · 霓虹合成器波", "Cyberpunk Neon Synthwave",
        "80 年代复古未来赛博合成器波，锯齿波高速琶音、门控混响重鼓与澎湃模拟贝斯。",
        "1980s retro-futuristic cyberpunk synthwave with sawtooth arpeggios, gated drums, and soaring synth.",
        "#ec4899",
        "80 年代复古赛博朋克合成器波", "Retro 1980s cyberpunk synthwave electronic instrumental",
        ["soaring analog synth lead"], ["lush analog Juno synth pads", "driving sawtooth arpeggios"], ["pulsing 1980s Moog synth bass"],
        ["punchy gated-reverb 80s drums"], ["warm analog tape saturation sheen"],
        "酷炫、复古未来、午夜飞驰感", "energetic, nostalgic, sleek, and nocturnal",
        "脉冲贝斯与琶音迅速推进，主奏合成器高亢爆发", "pulsing synth bass intro driving into soaring neon synth climax",
        "霓虹雨夜高架桥上的复古跑车疾驰", "rain-slicked neon midnight cyberpunk metropolis",
        ["warm analog tape saturation", "wide cinematic stereo panorama", "crisp punchy modern transient snap"],
        bpm=108, keyscale="D minor", duration=30, seed=7604, energy="high", percussive=True, stereo_wide=True,
    ),
    _preset(
        "35-melodic-deep-house", "world-electronic-ambient",
        "旋律 Deep House · 午夜律动", "Melodic Deep House · Midnight Pulse",
        "122 BPM 现代旋律 Deep House，饱满四拍底鼓、拨弦合成器与宽阔侧链氛围。",
        "122 BPM melodic deep house with punchy four-on-the-floor kick, plucky synths, and wide sidechain pads.",
        "#2563eb",
        "现代旋律 Deep House 电子舞曲", "Smooth melodic deep house electronic instrumental",
        ["filtered analog pluck synth melody"], ["lush wide atmospheric synth pads"], ["deep rolling club sub-bass"],
        ["four-on-the-floor deep house kick", "crisp shuffled hi-hats"], ["crystalline micro-arpeggio starlight"],
        "迷人、律动、高级都市派对氛围", "hypnotic, uplifting, sleek, and groovy",
        "扎实四拍律动起势，滤波拨弦合成器层层打开", "steady hypnotic four-on-the-floor groove with sweeping filter lift",
        "午夜露台微风与蓝色灯光的现代电音酒廊", "sleek rooftop electronic lounge overlooking midnight harbor",
        ["tight sidechain compression groove", "crisp punchy modern transient snap", "wide cinematic stereo panorama"],
        bpm=122, keyscale="C minor", duration=30, seed=7605, energy="high", percussive=True, stereo_wide=True,
    ),
    _preset(
        "36-space-ambient-drift", "world-electronic-ambient",
        "无重力深空 · 宇宙电子声景", "Deep Space · Weightless Ambient Drift",
        "纯无鼓深空漂浮声景，冰晶颗粒玻璃铺底、模拟次低频长音与星光微琶音。",
        "Drumless deep-space orbital drift ambient soundscape with granular glass pads and cosmic drones.",
        "#38bdf8",
        "无重力深空轨道电子氛围声景", "Weightless deep-space orbital drift ambient electronic soundscape",
        ["slow morphing granular glass-pad harmonies"], ["expansive warm analog sub-harmonic drones"], ["deep gentle cosmic sub-pedal"],
        ["no drums, drumless free-flowing ambience"], ["crystalline micro-arpeggio starlight"],
        "失重、超然、极致宁静的宇宙冥想", "weightless, hypnotic, cosmic stillness",
        "极缓慢无鼓漂移，音色如星云般缓缓渐变", "glacial unhurried morphing textures suspended in infinite space",
        "无垠深空星云与静谧轨道漂浮", "infinite deep-space orbital stillness",
        ["cavernous cathedral hall reverb", "wide cinematic stereo panorama"],
        bpm=60, keyscale="E minor", duration=30, seed=7606, energy="low", percussive=False, stereo_wide=True,
    ),
]

PRESET_BY_ID: dict[str, dict[str, Any]] = {p["id"]: p for p in MUSICIAN_PRESETS}

_EXTRA_EN_TO_ZH: dict[str, str] = {
    "dual NES square-wave lead": "双声部红白机方波主奏",
    "gentle pulse-wave bell melody": "轻柔脉冲波钟琴主旋律",
    "shimmering soft filtered chip pads": "柔和滤波芯片铺底",
    "warm triangle-wave bassline": "温暖三角波低音",
    "soft minimal noise-channel brush pulse": "极简噪声通道轻柔脉冲",
    "frantic dual square-wave lead": "凌厉高速双声部方波主奏",
    "rapid minor-key chiptune arpeggios": "高速小调芯片琶音",
    "galloping triangle-wave bassline": "疾走三角波低音",
    "snappy fast noise-channel snare rolls": "紧凑高速噪声通道军鼓滚奏",
    "sharp chip octave accents": "锐利芯片八度高音点缀",
    "warm retro sampled strings & harp arpeggios": "复古温暖采样弦乐与竖琴琶音",
    "melodic synth contrabass": "旋律化合成低音提琴",
    "crisp marching snare & retro timpani": "清脆进行曲军鼓与复古定音鼓",
    "minimalist plucked analog synth motif": "极简拨弦模拟合成器动机",
    "dark brooding sub-harmonic synth pads": "暗黑低沉次谐波合成铺底",
    "tight minimal electronic kick & metallic hi-hats": "紧致极简电子底鼓与金属踩镲",
    "subtle digital telemetry clicks": "细微科技脉冲声效",
    "playful wooden marimba & flute melody": "轻快木琴与长笛主旋律",
    "bright fingerpicked acoustic guitar chords": "明亮原声吉他指弹和弦",
    "warm acoustic upright bass": "温暖原声低音提琴",
    "light shaker & soft woodblock groove": "轻快沙锤与木鱼律动",
    "distant muffled Rhodes electric piano": "远景柔化 Rhodes 电钢琴",
    "dreamy floating Rhodes maj7 voicings": "梦幻漂浮 Rhodes 大七和弦",
    "soft warm rounded sub-bass": "柔和圆润超低音",
    "feather-light brushed dusty snare": "羽毛般轻柔复古刷鼓",
    "dusty sampled jazz piano chords": "黑胶采样爵士钢琴和弦",
    "swung dusty boom-bap drums": "摇摆复古 Boom-Bap 鼓组",
    "detuned retro FM electric piano": "微失谐复古 FM 电钢琴",
    "lush chorus-drenched analog synth pads": "厚重合唱模拟合成器铺底",
    "warm sluggish retro synth bass": "慵懒温暖复古合成贝斯",
    "slow reverberant 80s drum machine": "慢速宽混响 80s 鼓机",
    "crystalline plucked synth melody": "清澈晶体拨弦合成旋律",
    "lush wide ambient synth pads": "宽阔空灵氛围合成器铺底",
    "deep warm rolling sub-bass": "深沉温暖滚动超低音",
    "soft half-time electronic kick & crisp rim-snare": "柔和半速电子底鼓与清脆敲边",
    "warm hollow-body clean electric guitar": "温暖空心清音爵士电吉他",
    "soft Rhodes electric piano accompaniment": "轻柔 Rhodes 电钢琴伴奏",
    "soft rim-click boom-bap beat": "轻柔敲边 Boom-Bap 节拍",
    "sweeping high violins": "高亢抒情高音小提琴群",
    "distant solitary French horn": "远方孤寂独奏圆号",
    "deep soft orchestral contrabass": "深沉柔和交响低音提琴",
    "bright concert flute & heroic French horn": "清亮音乐会长笛与英雄圆号",
    "lively spiccato strings & concert harp glissandos": "灵动跳弓弦乐与竖琴滑音",
    "bouncy orchestral pizzicato bass": "弹跳交响拨弦低音",
    "crisp orchestral snare & light timpani": "清脆交响军鼓与轻定音鼓",
    "urgent staccato cello ostinato": "紧迫断奏大提琴固定音型",
    "dark brooding low brass & trembling strings": "暗沉低音铜管与颤音弦乐",
    "deep ominous sub-synth & contrabass": "深沉不祥次低频与低音提琴",
    "tense clock-like metallic percussion & deep pulses": "紧绷钟表般金属打击与低频脉冲",
    "warm interlocking second violin & viola harmony": "交织温暖的第二小提琴与中提琴和声",
    "rich singing solo cello": "醇厚歌唱性独奏大提琴",
    "subtle natural bow-resin & wood resonance": "细腻自然的琴弓松香与木腔共鸣",
    "hypnotic cathedral pipe organ arpeggios": "催眠感教堂管风琴循环琶音",
    "soaring French horn theme": "宏阔翱翔圆号主题",
    "expansive sustained string chords": "宽阔绵长交响弦乐和弦",
    "massive low pipe organ pedals": "磅礴管风琴低音踏板",
    "deep cinematic pulsing timpani": "深沉电影脉冲定音鼓",
    "bright rhythmic acoustic piano & catchy synth hook": "明亮律动钢琴与抓耳合成器主钩",
    "punchy tight modern pop bass": "饱满紧致现代流行贝斯",
    "crisp finger snaps & subtle synth sparkles": "清脆响指与灵动合成器点缀",
    "soft modern acoustic ballad percussion": "柔和现代抒情原声打击乐",
    "jangly crunchy overdriven electric guitar": "清脆微过载独立摇滚电吉他",
    "natural live guitar amp room air": "自然现场吉他音箱空间空气感",
    "bright distorted lead electric guitar": "明亮失真摇滚主奏电吉他",
    "energetic bright piano riff": "高燃明亮钢琴乐句",
    "fast power-chord rhythm guitars": "高速强力和弦节奏吉他",
    "fast driving punk rock drums with snare fills": "疾走朋克摇滚鼓组与高频加花",
    "energetic crash cymbal accents": "高燃炸镲重音点缀",
    "soulful clean electric guitar licks": "深情清音电吉他乐句",
    "lush extended R&B synth chords": "丰满 R&B 延伸和弦合成铺底",
    "laid-back crisp R&B snare & deep kick pocket": "松弛清脆 R&B 军鼓与沉稳底鼓口袋",
    "subtle finger snaps & warm vinyl shimmer": "轻柔响指与温暖黑胶微光",
    "warm jazz piano chord voicings": "温暖爵士钢琴和弦排列",
    "warm intimate acoustic room air": "温暖贴耳原声空间空气感",
    "sparse nocturnal minor9 piano voicings": "稀疏深夜小九爵士钢琴和弦",
    "slow breathing upright double bass": "舒缓呼吸感低音提琴",
    "whisper-soft cymbal swells & brushed snare": "耳语般轻柔吊镲渐强与刷鼓",
    "subtle intimate vintage room ambience": "私密复古小厅房润",
    "subtle gentle seaside breeze warmth": "柔和海风午后暖意",
    "soft acoustic shaker & light cajon": "柔和沙锤与轻快箱鼓",
    "natural wooden string-fret warmth": "自然木质琴弦指板温度",
    "intimate nylon-string classical guitar": "近场贴耳尼龙弦古典吉他",
    "soft resonant low acoustic bass": "柔和共鸣低音原声贝斯",
    "spacious sustained tender piano harmonies": "宽阔延绵的温柔钢琴和声",
    "soft deep piano left-hand resonance": "柔和深沉的钢琴左手共鸣",
    "warm deep plucked ruan & cello bass": "醇厚大阮与低音大提琴托底",
    "resonant plucked guzheng harmonics": "清幽古筝泛音余韵",
    "deep soft sustained cello pedal": "深沉绵长大提琴低音长音",
    "deep resonant koto low strings": "深沉共鸣日本古筝低音弦",
    "light ceremonial taiko & wooden hyoshigi": "清雅轻太鼓与木梆点缀",
    "driving sawtooth arpeggios": "推进感锯齿波高速琶音",
    "warm analog tape saturation sheen": "温暖模拟磁带光泽",
    "filtered analog pluck synth melody": "滤波拨弦模拟合成旋律",
    "lush wide atmospheric synth pads": "宽阔氛围感合成器铺底",
    "crisp shuffled hi-hats": "清脆切分摇摆踩镲",
    "slow morphing granular glass-pad harmonies": "缓慢渐变颗粒玻璃和声铺底",
    "expansive warm analog sub-harmonic drones": "浩瀚温暖模拟次谐波宇宙长音",
    "deep gentle cosmic sub-pedal": "深邃温柔宇宙次低频长音",
}


_PRESET_ENRICHMENT: dict[str, dict[str, str]] = {
    "01-8bit-virtuoso": {"icon": "gamepad", "ensemble_id": "nes-2a03-chip", "motif": "rapid staccato 16th-note baroque arpeggio motif", "mode_flavor": "ionian"},
    "02-8bit-twilight-town": {"icon": "home", "ensemble_id": "nes-2a03-chip", "motif": "gentle cascading broken-chord arpeggio flow", "mode_flavor": "lydian"},
    "03-8bit-boss-battle": {"icon": "swords", "ensemble_id": "nes-2a03-chip", "motif": "rapid staccato 16th-note baroque arpeggio motif", "mode_flavor": "phrygian"},
    "04-16bit-snes-fantasy": {"icon": "compass", "ensemble_id": "snes-16bit-rpg", "motif": "heroic ascending fifth fanfare motif", "mode_flavor": "ionian"},
    "05-cyber-stealth-bgm": {"icon": "shield", "ensemble_id": "analog-synth-rig", "motif": "hypnotic repeating 4-bar ostinato motif", "mode_flavor": "dorian"},
    "06-cozy-pixel-farm": {"icon": "sprout", "ensemble_id": "snes-16bit-rpg", "motif": "catchy syncopated melodic hook riff", "mode_flavor": "ionian"},
    "07-lofi-study-classic": {"icon": "book", "ensemble_id": "lofi-tape-rig", "motif": "gentle cascading broken-chord arpeggio flow", "mode_flavor": "mixolydian"},
    "08-lofi-tokyo-rain": {"icon": "cloud-rain", "ensemble_id": "lofi-tape-rig", "motif": "sparse intimate 3-note breathing motif", "mode_flavor": "dorian"},
    "09-jazzhop-vinyl-groove": {"icon": "disc", "ensemble_id": "lofi-tape-rig", "motif": "swinging chromatic jazz improvisation phrasing", "mode_flavor": "mixolydian"},
    "10-vaporwave-mallsoft": {"icon": "sunset", "ensemble_id": "analog-synth-rig", "motif": "slow morphing suspended harmonic drift", "mode_flavor": "lydian"},
    "11-chillstep-night-glow": {"icon": "moon", "ensemble_id": "analog-synth-rig", "motif": "gentle cascading broken-chord arpeggio flow", "mode_flavor": "aeolian"},
    "12-lofi-guitar-cafe": {"icon": "coffee", "ensemble_id": "lofi-tape-rig", "motif": "gentle cascading broken-chord arpeggio flow", "mode_flavor": "ionian"},
    "13-orchestra-epic-symphony": {"icon": "crown", "ensemble_id": "symphony-orchestra", "motif": "heroic ascending fifth fanfare motif", "mode_flavor": "aeolian"},
    "14-orchestra-nordic-mist": {"icon": "mountain", "ensemble_id": "symphony-orchestra", "motif": "soaring wide-interval cinematic cantabile melody", "mode_flavor": "dorian"},
    "15-orchestra-fantasy-overture": {"icon": "wand", "ensemble_id": "symphony-orchestra", "motif": "heroic ascending fifth fanfare motif", "mode_flavor": "lydian"},
    "16-cinema-thriller-pulse": {"icon": "timer", "ensemble_id": "symphony-orchestra", "motif": "hypnotic repeating 4-bar ostinato motif", "mode_flavor": "harmonic-minor"},
    "17-chamber-string-quartet": {"icon": "music", "ensemble_id": "symphony-orchestra", "motif": "soaring wide-interval cinematic cantabile melody", "mode_flavor": "ionian"},
    "18-scifi-interstellar-organ": {"icon": "orbit", "ensemble_id": "symphony-orchestra", "motif": "hypnotic repeating 4-bar ostinato motif", "mode_flavor": "aeolian"},
    "19-modern-pop-groove": {"icon": "radio", "ensemble_id": "pop-rock-band", "motif": "catchy syncopated melodic hook riff", "mode_flavor": "ionian"},
    "20-synthpop-vocal-en": {"icon": "mic", "ensemble_id": "pop-rock-band", "motif": "catchy syncopated melodic hook riff", "mode_flavor": "ionian"},
    "21-guofeng-vocal-zh": {"icon": "flower", "ensemble_id": "guofeng-folk-ensemble", "motif": "lyrical pentatonic call-and-response phrasing", "mode_flavor": "pentatonic"},
    "22-indie-rock-drive": {"icon": "guitar", "ensemble_id": "pop-rock-band", "motif": "catchy syncopated melodic hook riff", "mode_flavor": "mixolydian"},
    "23-anime-pop-punk": {"icon": "flame", "ensemble_id": "pop-rock-band", "motif": "heroic ascending fifth fanfare motif", "mode_flavor": "ionian"},
    "24-smooth-rnb-night": {"icon": "wine", "ensemble_id": "pop-rock-band", "motif": "swinging chromatic jazz improvisation phrasing", "mode_flavor": "dorian"},
    "25-cafe-jazz-trio": {"icon": "coffee", "ensemble_id": "jazz-acoustic-salon", "motif": "swinging chromatic jazz improvisation phrasing", "mode_flavor": "mixolydian"},
    "26-midnight-cool-jazz": {"icon": "moon", "ensemble_id": "jazz-acoustic-salon", "motif": "sparse intimate 3-note breathing motif", "mode_flavor": "dorian"},
    "27-bossa-nova-sunset": {"icon": "waves", "ensemble_id": "jazz-acoustic-salon", "motif": "catchy syncopated melodic hook riff", "mode_flavor": "ionian"},
    "28-acoustic-folk-fingerstyle": {"icon": "trees", "ensemble_id": "jazz-acoustic-salon", "motif": "gentle cascading broken-chord arpeggio flow", "mode_flavor": "ionian"},
    "29-forest-cabin-ambient-folk": {"icon": "feather", "ensemble_id": "jazz-acoustic-salon", "motif": "sparse intimate 3-note breathing motif", "mode_flavor": "lydian"},
    "30-minimalist-felt-piano": {"icon": "piano", "ensemble_id": "jazz-acoustic-salon", "motif": "sparse intimate 3-note breathing motif", "mode_flavor": "ionian"},
    "31-guofeng-classic-ensemble": {"icon": "scroll", "ensemble_id": "guofeng-folk-ensemble", "motif": "lyrical pentatonic call-and-response phrasing", "mode_flavor": "pentatonic"},
    "32-guofeng-zen-courtyard": {"icon": "wind", "ensemble_id": "guofeng-folk-ensemble", "motif": "sparse intimate 3-note breathing motif", "mode_flavor": "pentatonic"},
    "33-japanese-zen-shakuhachi": {"icon": "feather", "ensemble_id": "guofeng-folk-ensemble", "motif": "lyrical pentatonic call-and-response phrasing", "mode_flavor": "pentatonic"},
    "34-cyberpunk-synthwave": {"icon": "zap", "ensemble_id": "analog-synth-rig", "motif": "hypnotic repeating 4-bar ostinato motif", "mode_flavor": "aeolian"},
    "35-melodic-deep-house": {"icon": "activity", "ensemble_id": "analog-synth-rig", "motif": "hypnotic repeating 4-bar ostinato motif", "mode_flavor": "dorian"},
    "36-space-ambient-drift": {"icon": "globe", "ensemble_id": "analog-synth-rig", "motif": "slow morphing suspended harmonic drift", "mode_flavor": "dorian"},
}

_MODE_BY_ID: dict[str, dict[str, str]] = {m["id"]: m for m in MUSICIAN_PALETTES["mode_flavors"]}
_MOTIF_ZH_BY_EN: dict[str, str] = {m["en"].lower(): m["zh-CN"] for m in MUSICIAN_PALETTES["motifs"]}

for _p in MUSICIAN_PRESETS:
    _meta = _PRESET_ENRICHMENT.get(_p["id"], {})
    _p["icon"] = _meta.get("icon", "music")
    _p["ensemble_id"] = _meta.get("ensemble_id", "symphony-orchestra")
    _motif_en = _meta.get("motif", "catchy syncopated melodic hook riff")
    _p["motif"] = {"en": _motif_en, "zh-CN": _MOTIF_ZH_BY_EN.get(_motif_en.lower(), _motif_en)}
    _p["mode_flavor"] = _meta.get("mode_flavor", "ionian")

# Apply V4 & V6.5 upgrades: 8th SFX category, 10 studio ensemble racks, non-standard scales, and 63 presets
apply_v4_catalog_upgrades(
    MUSICIAN_CATEGORIES,
    ENSEMBLE_KITS,
    MUSICIAN_PALETTES,
    MUSICIAN_PRESETS,
    PRESET_BY_ID,
    ENSEMBLE_BY_ID,
)
# Keep game-bgm (loop-oriented game BGM) at the very end, after sfx-cinema-film
_CATEGORY_ORDER = (
    "world-electronic-ambient",
    "pop-rock-vocal",
    "orchestral-cinema",
    "game-retro",
    "lofi-chill",
    "jazz-folk-acoustic",
    "sfx-cinema-film",
    "game-bgm",
)
_CATEGORY_RANK = {k: i for i, k in enumerate(_CATEGORY_ORDER)}
MUSICIAN_CATEGORIES.sort(key=lambda c: _CATEGORY_RANK.get(c["key"], 99))
_MODE_BY_ID.update({m["id"]: m for m in MUSICIAN_PALETTES["mode_flavors"]})
_MOTIF_ZH_BY_EN.update({m["en"].lower(): m["zh-CN"] for m in MUSICIAN_PALETTES["motifs"]})

# 8 canonical emotional color tags shared across presets & showcase entries
MOOD_COLORS: list[dict[str, Any]] = [
    {"id": "heroic-battle", "name": {"zh-CN": "高燃热血", "en": "Epic & Fierce"}, "accent": "#ef4444"},
    {"id": "bright-playful", "name": {"zh-CN": "欢快明快", "en": "Playful & Bright"}, "accent": "#f59e0b"},
    {"id": "warm-cozy", "name": {"zh-CN": "温暖治愈", "en": "Warm & Cozy"}, "accent": "#fb7185"},
    {"id": "calm-meditative", "name": {"zh-CN": "沉静放松", "en": "Calm & Restorative"}, "accent": "#10b981"},
    {"id": "poetic-eastern", "name": {"zh-CN": "东方诗意", "en": "Poetic & Eastern"}, "accent": "#14b8a6"},
    {"id": "nostalgic-dreamy", "name": {"zh-CN": "怀旧梦幻", "en": "Nostalgic & Dreamy"}, "accent": "#8b5cf6"},
    {"id": "epic-cinematic", "name": {"zh-CN": "史诗宏大", "en": "Grand & Cinematic"}, "accent": "#3b82f6"},
    {"id": "dark-tense", "name": {"zh-CN": "暗黑悬疑", "en": "Dark & Suspenseful"}, "accent": "#64748b"},
]
MOOD_COLOR_IDS: set[str] = {m["id"] for m in MOOD_COLORS}

_PRESET_MOOD_TAGS: dict[str, list[str]] = {
    "01-8bit-virtuoso": ["bright-playful", "heroic-battle"],
    "02-8bit-twilight-town": ["nostalgic-dreamy", "warm-cozy"],
    "03-8bit-boss-battle": ["heroic-battle", "dark-tense"],
    "04-16bit-snes-fantasy": ["epic-cinematic", "bright-playful"],
    "05-cyber-stealth-bgm": ["dark-tense"],
    "06-cozy-pixel-farm": ["warm-cozy", "bright-playful"],
    "07-lofi-study-classic": ["calm-meditative", "warm-cozy"],
    "08-lofi-tokyo-rain": ["calm-meditative", "nostalgic-dreamy"],
    "09-jazzhop-vinyl-groove": ["warm-cozy", "nostalgic-dreamy"],
    "10-vaporwave-mallsoft": ["nostalgic-dreamy", "calm-meditative"],
    "11-chillstep-night-glow": ["nostalgic-dreamy", "calm-meditative"],
    "12-lofi-guitar-cafe": ["warm-cozy", "calm-meditative"],
    "13-orchestra-epic-symphony": ["epic-cinematic", "heroic-battle"],
    "14-orchestra-nordic-mist": ["calm-meditative", "epic-cinematic"],
    "15-orchestra-fantasy-overture": ["epic-cinematic", "bright-playful"],
    "16-cinema-thriller-pulse": ["dark-tense", "epic-cinematic"],
    "17-chamber-string-quartet": ["warm-cozy", "nostalgic-dreamy"],
    "18-scifi-interstellar-organ": ["epic-cinematic", "dark-tense"],
    "19-modern-pop-groove": ["bright-playful", "warm-cozy"],
    "20-synthpop-vocal-en": ["nostalgic-dreamy", "bright-playful"],
    "21-guofeng-vocal-zh": ["poetic-eastern", "warm-cozy"],
    "22-indie-rock-drive": ["bright-playful", "heroic-battle"],
    "23-anime-pop-punk": ["heroic-battle", "bright-playful"],
    "24-smooth-rnb-night": ["warm-cozy", "calm-meditative"],
    "25-cafe-jazz-trio": ["warm-cozy", "bright-playful"],
    "26-midnight-cool-jazz": ["calm-meditative", "nostalgic-dreamy"],
    "27-bossa-nova-sunset": ["warm-cozy", "bright-playful"],
    "28-acoustic-folk-fingerstyle": ["warm-cozy", "bright-playful"],
    "29-forest-cabin-ambient-folk": ["calm-meditative", "warm-cozy"],
    "30-minimalist-felt-piano": ["calm-meditative", "nostalgic-dreamy"],
    "31-guofeng-classic-ensemble": ["poetic-eastern"],
    "32-guofeng-zen-courtyard": ["poetic-eastern", "calm-meditative"],
    "33-japanese-zen-shakuhachi": ["poetic-eastern", "calm-meditative"],
    "34-cyberpunk-synthwave": ["nostalgic-dreamy", "dark-tense"],
    "35-melodic-deep-house": ["nostalgic-dreamy", "bright-playful"],
    "36-space-ambient-drift": ["calm-meditative", "epic-cinematic"],
    "37-sfx-cinema-boom-braam": ["dark-tense", "epic-cinematic"],
    "38-sfx-horror-tension-riser": ["dark-tense", "epic-cinematic"],
    "39-sfx-whoosh-transition": ["heroic-battle", "epic-cinematic"],
    "40-sfx-explosion-blast": ["heroic-battle", "dark-tense"],
    "41-sfx-cinematic-impact-hit": ["heroic-battle", "epic-cinematic"],
    "42-sfx-scifi-portal-surge": ["dark-tense", "epic-cinematic"],
    "43-synthwave-outrun-highway": ["nostalgic-dreamy", "heroic-battle"],
    "44-citypop-tokyo-sunset": ["nostalgic-dreamy", "bright-playful"],
    "45-retro-groove-funk": ["bright-playful", "warm-cozy"],
    "46-guofeng-wuxia-jianghu": ["poetic-eastern", "heroic-battle"],
    "47-guofeng-jiangnan-sizhu": ["poetic-eastern", "warm-cozy"],
    "48-japanese-koto-hirajoshi": ["poetic-eastern", "calm-meditative"],
    "49-japanese-matsuri-shamisen": ["poetic-eastern", "heroic-battle"],
    "50-okinawa-ryukyu-sanshin": ["bright-playful", "warm-cozy"],
    "51-nordic-viking-ritual": ["epic-cinematic", "dark-tense"],
    "52-nordic-fjord-ballad": ["nostalgic-dreamy", "epic-cinematic"],
    "53-celtic-highland-reel": ["bright-playful", "heroic-battle"],
    "54-silk-road-hijaz-caravan": ["epic-cinematic", "dark-tense"],
    "55-guofeng-battle-epic": ["heroic-battle", "poetic-eastern"],
    "56-guofeng-battle-anthem": ["heroic-battle", "epic-cinematic"],
    "57-guofeng-changan-loop": ["bright-playful", "poetic-eastern"],
    "58-guofeng-wuxia-action-loop": ["heroic-battle", "poetic-eastern"],
    "59-guofeng-boss-demon-loop": ["heroic-battle", "dark-tense"],
    "60-symphonic-rock-boss-loop": ["heroic-battle", "epic-cinematic"],
    "61-8bit-nes-pure-chip": ["bright-playful", "nostalgic-dreamy"],
    "62-8bit-dungeon-boss-locked": ["heroic-battle", "dark-tense"],
    "63-8bit-gameboy-chiptune-locked": ["nostalgic-dreamy", "bright-playful"],
    "64-jrpg-royal-road-overworld": ["bright-playful", "nostalgic-dreamy"],
    "65-jrpg-falcom-violin-rock": ["heroic-battle", "bright-playful"],
    "66-jrpg-baroque-piano-duel": ["heroic-battle", "epic-cinematic"],
    "67-metroidvania-melancholy-chamber": ["calm-meditative", "nostalgic-dreamy"],
    "68-nintendo-bigband-fusion-race": ["bright-playful", "warm-cozy"],
    "69-bloodstained-gothic-castle": ["dark-tense", "heroic-battle"],
    "70-kage-cyber-ninja-8bit": ["heroic-battle", "dark-tense"],
    "71-tactical-mech-desperation": ["dark-tense"],
    "72-katana-noir-dark-synth": ["dark-tense", "nostalgic-dreamy"],
    "73-witcher-slavic-white-voice": ["heroic-battle", "dark-tense"],
    "74-nier-conlang-vocalise": ["nostalgic-dreamy", "calm-meditative"],
    "75-persona-acid-jazz-vocal": ["bright-playful", "heroic-battle"],
    "76-soulsborne-latin-choir-boss": ["epic-cinematic", "dark-tense"],
    "77-hades-closemic-folk-lament": ["warm-cozy", "nostalgic-dreamy"],
    "78-acg-rock-edm-vocal-anthem": ["heroic-battle", "bright-playful"],
    "79-guofeng-operatic-vocal-battle": ["poetic-eastern", "heroic-battle"],
}


def infer_mood_tags(text: str) -> list[str]:
    """Deterministic fallback mood classifier for custom/imported entries."""
    low = (text or "").lower()
    tags: list[str] = []
    if any(k in low for k in ("boss", "battle", "fierce", "furious", "adrenaline", "高燃", "战斗", "热血", "狂暴", "燃")):
        tags.append("heroic-battle")
    if any(k in low for k in ("guofeng", "wuxia", "eastern", "zen", "koto", "shakuhachi", "国风", "古风", "禅意", "诗意", "武侠")):
        tags.append("poetic-eastern")
    if any(k in low for k in ("dark", "tense", "suspense", "stealth", "thriller", "noir", "horror", "暗黑", "悬疑", "紧张", "潜行", "压迫")):
        tags.append("dark-tense")
    if any(k in low for k in ("epic", "symphon", "cinematic", "grand", "interstellar", "viking", "史诗", "宏大", "交响", "庄严")):
        tags.append("epic-cinematic")
    if any(k in low for k in ("nostalgic", "dreamy", "synthwave", "vaporwave", "citypop", "retro", "twilight", "怀旧", "梦幻", "复古", "蒸汽")):
        tags.append("nostalgic-dreamy")
    if any(k in low for k in ("calm", "meditative", "ambient", "lofi", "lo-fi", "rain", "sleep", "space", "沉静", "放松", "冥想", "静谧", "安宁")):
        tags.append("calm-meditative")
    if any(k in low for k in ("warm", "cozy", "cafe", "romantic", "folk", "bossa", "jazz", "r&b", "温暖", "治愈", "惬意", "浪漫")):
        tags.append("warm-cozy")
    if any(k in low for k in ("playful", "bright", "cheerful", "uplifting", "joyful", "funk", "pop", "festive", "欢快", "明亮", "阳光", "轻快")):
        tags.append("bright-playful")
    return (tags[:2] if tags else ["bright-playful"])


for _p in MUSICIAN_PRESETS:
    _assigned = _PRESET_MOOD_TAGS.get(_p["id"])
    if not _assigned:
        _emo = _p.get("emotion") or {}
        _emo_str = f"{_emo.get('en', '')} {_emo.get('zh-CN', '')}" if isinstance(_emo, dict) else str(_emo)
        _assigned = infer_mood_tags(f"{_p['id']} {_emo_str}")
    _p["mood_tags"] = [t for t in _assigned if t in MOOD_COLOR_IDS] or ["bright-playful"]


class _PresetRegistry(dict[str, dict[str, Any]]):
    """Top-level preset registry that transparently resolves `@variant` and legacy alias IDs."""

    def __init__(
        self,
        presets_map: dict[str, dict[str, Any]],
        *,
        aliases: dict[str, tuple[str, str]],
    ) -> None:
        super().__init__(presets_map)
        self._aliases = dict(aliases)

    def __missing__(self, key: str) -> dict[str, Any]:
        resolved, _ = get_preset_or_variant(key, preset_by_id=self, aliases=self._aliases)
        if resolved is not None:
            return resolved
        raise KeyError(key)

    def __contains__(self, key: object) -> bool:
        if super().__contains__(key):
            return True
        if not isinstance(key, str):
            return False
        resolved, _ = get_preset_or_variant(key, preset_by_id=self, aliases=self._aliases)
        return resolved is not None

    def get(self, key: str, default: Any = None) -> Any:  # type: ignore[override]
        if super().__contains__(key):
            return super().__getitem__(key)
        resolved, _ = get_preset_or_variant(key, preset_by_id=self, aliases=self._aliases)
        return resolved if resolved is not None else default


# Apply V8.5 variant folding: 67 top-level archetype presets (9 with variants[]), 12 legacy aliases, 81 total recipes
MUSICIAN_PRESETS, PRESET_ID_ALIASES = apply_preset_variants(MUSICIAN_PRESETS)
PRESET_BY_ID: dict[str, dict[str, Any]] = _PresetRegistry(
    {p["id"]: p for p in MUSICIAN_PRESETS},
    aliases=PRESET_ID_ALIASES,
)


def resolve_preset_by_id(preset_id: str, variant_id: str | None = None) -> dict[str, Any] | None:
    """Resolve a preset by top-level ID, `parent@variant` key, or legacy alias ID."""
    resolved, _ = get_preset_or_variant(preset_id, variant_id, preset_by_id=PRESET_BY_ID, aliases=PRESET_ID_ALIASES)
    return resolved


def _build_en_to_zh_map() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for role_items in MUSICIAN_PALETTES["instruments"].values():
        for entry in role_items:
            mapping[entry["en"].lower()] = entry["zh-CN"]
    for group in ("motifs", "mode_flavors", "emotions", "dynamic_arcs", "atmospheres", "mixing_post"):
        for entry in MUSICIAN_PALETTES[group]:
            mapping[entry["en"].lower()] = entry["zh-CN"]
    for k, v in _EXTRA_EN_TO_ZH.items():
        mapping[k.lower()] = v
    for k, v in VARIANT_EXTRA_EN_TO_ZH.items():
        mapping[k.lower()] = v
    return mapping


_EN_TO_ZH: dict[str, str] = _build_en_to_zh_map()
_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
_EXISTING_ARC_EN_RE = re.compile(r"Organic arrangement progression:\s*[^\n]+", re.IGNORECASE)
_EXISTING_ARC_ZH_RE = re.compile(r"(?:自然编排推进|自然编排走向)[：:]\s*[^\n]+")
_ZH_TO_EN: dict[str, str] = {
    v.lower(): k
    for k, v in _EN_TO_ZH.items()
    if v and not _CJK_CHAR_RE.search(k)
}


_SPECIAL_MARKER_RE = re.compile(r"</?think>|<\|[^|]*\|>", re.IGNORECASE)

_PROMPT_CONTRADICTION_PAIRS: tuple[tuple[re.Pattern[str], re.Pattern[str]], ...] = (
    (
        re.compile(r"\b(?:drumless|no\s+drums?|without\s+drums?)\b|无鼓", re.IGNORECASE),
        re.compile(
            r"\b(?:heavy\s+drum\s+kit|heavy\s+drums?|punchy\s+snare|driving\s+.*drums?|"
            r"rock\s+drums?|pop\s+drum\s+kit|boom-bap\s+drums?|gated-reverb\s+80s\s+drums?|"
            r"four-on-the-floor|kick\s+drum|snare\s+rolls?|8-bit\s+drums?|acoustic\s+drums?|drum\s+kit)\b|实鼓",
            re.IGNORECASE,
        ),
    ),
    (
        re.compile(r"\b(?:authentic\s+dry\s+console\s+chip|dry\s+console\s+chip)\b", re.IGNORECASE),
        re.compile(r"\b(?:cavernous\s+cathedral|cathedral\s+hall\s+reverb)\b", re.IGNORECASE),
    ),
    (
        re.compile(r"\b(?:no\s+vocals?|without\s+vocals?|pure\s+instrumental)\b", re.IGNORECASE),
        re.compile(r"\b(?:lead\s+vocals?|female\s+lead\s+vocal|male\s+lead\s+vocal|singing\s+vocals?)\b", re.IGNORECASE),
    ),
)


def _sanitize_bracket_text(text: str) -> str:
    """Collapse newlines/whitespace, neutralize brackets, and strip reserved ACE-Music markers."""
    cleaned = _SPECIAL_MARKER_RE.sub(" ", str(text or ""))
    cleaned = cleaned.replace("[", "(").replace("]", ")")
    return " ".join(cleaned.split())


def _introduces_prompt_contradiction(existing_text: str, candidate: str) -> bool:
    """Return True if appending `candidate` introduces a production contradiction with `existing_text`."""
    for pat_a, pat_b in _PROMPT_CONTRADICTION_PAIRS:
        cand_a = bool(pat_a.search(candidate))
        cand_b = bool(pat_b.search(candidate))
        if cand_a and cand_b:
            return True
        if cand_a and pat_b.search(existing_text):
            return True
        if cand_b and pat_a.search(existing_text):
            return True
    return False


_BLUEPRINT_DEFAULT_CUES: frozenset[str] = frozenset(
    _sanitize_bracket_text(str(stg.get("cue") or "")).lower()
    for bp in STRUCTURE_BLUEPRINTS
    for stg in (bp.get("stages") or [])
    if _sanitize_bracket_text(str(stg.get("cue") or ""))
)


_STAGE_ROLE_PHRASES: dict[str, tuple[tuple[str, str], ...]] = {
    "intro": (
        ("opens with {desc}", "开场以{desc}引入"),
        ("begins further with {desc}", "序段继而铺陈{desc}"),
    ),
    "transition": (
        ("transitions through {desc}", "中段过渡至{desc}"),
        ("shifts into {desc}", "转折切入{desc}"),
    ),
    "peak": (
        ("peaks with {desc}", "高潮加入{desc}推高张力"),
        ("surges again with {desc}", "再度推升加入{desc}"),
    ),
    "resolve": (
        ("resolves with {desc}", "尾声以{desc}收束"),
        ("fades gently with {desc}", "最终以{desc}柔和淡出"),
    ),
    "develop": (
        ("develops with {desc}", "随后以{desc}展开推进"),
        ("builds further with {desc}", "进一步叠加{desc}"),
        ("expands with {desc}", "继续延展{desc}"),
    ),
}


def _classify_stage_arc_role(tag: str, index: int) -> str:
    """Map a musical stage tag + position to its organic narrative role."""
    low = re.sub(r"[_/]+", " ", str(tag or "").strip().lower())
    # Check Pre-Chorus / Pre-Drop before Chorus / Drop so they are treated as development, not peak.
    if any(
        tok in low
        for tok in ("pre-chorus", "pre chorus", "prechorus", "预副歌", "pre-drop", "pre drop", "predrop")
    ):
        return "develop"
    if any(tok in low for tok in ("intro", "opening", "prelude", "overture", "prologue", "前奏", "开场", "序曲")):
        return "intro"
    if any(
        tok in low
        for tok in ("bridge", "solo", "breakdown", "interlude", "cadenza", "turnaround", "间奏", "桥段", "独奏", "过渡")
    ):
        return "transition"
    if any(
        tok in low
        for tok in ("climax", "chorus", "hook", "drop", "finale", "reprise", "peak", "refrain", "副歌", "高潮", "终曲")
    ):
        return "peak"
    if any(tok in low for tok in ("outro", "coda", "ending", "fade", "epilogue", "tail", "尾声", "结尾", "收尾")):
        return "resolve"
    if index == 0 and any(tok in low for tok in ("start", "begin", "open", "初段")):
        return "intro"
    return "develop"


def _join_en_summary_parts(parts: list[str]) -> str:
    clean = [p.strip() for p in parts if p and p.strip()]
    if not clean:
        return ""
    if len(clean) == 1:
        return clean[0]
    if (
        len(clean) == 2
        and " and " not in clean[0].lower()
        and " and " not in clean[1].lower()
        and "&" not in clean[0]
        and "&" not in clean[1]
        and "," not in clean[0]
        and "," not in clean[1]
    ):
        return f"{clean[0]} and {clean[1]}"
    return ", ".join(clean)


def _format_organic_stage_arc(entries: list[tuple[str, str, str]]) -> tuple[str, str]:
    """Render structured (tag, summary_en, summary_zh) tuples into natural EN/ZH arrangement prose."""
    if not entries:
        return "", ""

    clauses_en: list[str] = []
    clauses_zh: list[str] = []
    prev_variant_en: tuple[str, int] | None = None
    prev_variant_zh: tuple[str, int] | None = None

    for idx, (tag, desc_en, desc_zh) in enumerate(entries):
        role = _classify_stage_arc_role(tag, idx)
        variants = _STAGE_ROLE_PHRASES[role]
        if desc_en:
            v_en = 0
            if prev_variant_en is not None and prev_variant_en[0] == role:
                v_en = (prev_variant_en[1] + 1) % len(variants)
            prev_variant_en = (role, v_en)
            clauses_en.append(variants[v_en][0].format(desc=desc_en))
        if desc_zh:
            v_zh = 0
            if prev_variant_zh is not None and prev_variant_zh[0] == role:
                v_zh = (prev_variant_zh[1] + 1) % len(variants)
            prev_variant_zh = (role, v_zh)
            tpl_zh = variants[v_zh][1]
            if len(clauses_zh) == 0 and role == "develop" and v_zh == 0:
                tpl_zh = "以{desc}展开推进"
            clauses_zh.append(tpl_zh.format(desc=desc_zh))

    arc_en = ""
    if clauses_en:
        if len(clauses_en) == 1:
            body_en = clauses_en[0]
        elif len(clauses_en) == 2:
            body_en = f"{clauses_en[0]} and {clauses_en[1]}"
        else:
            body_en = f"{', '.join(clauses_en[:-1])}, and {clauses_en[-1]}"
        arc_en = f"Organic arrangement progression: {body_en}."

    arc_zh = f"自然编排走向：{'，'.join(clauses_zh)}。" if clauses_zh else ""
    return arc_en, arc_zh


def _append_stage_summaries_within_budget(
    base_prompt_en: str,
    base_prompt_zh: str,
    compiled_lyrics: str,
    candidate_entries: list[tuple[str, str, str]],
    *,
    prompt_lang: str,
    lock_plan: bool,
    max_stage_summary_chars: int = 480,
) -> tuple[str, str, str, str, int]:
    """Append natural, non-contradictory stage progression prose while strictly honoring ACE-Music char budgets."""
    m_en = _EXISTING_ARC_EN_RE.search(base_prompt_en or "")
    m_zh = _EXISTING_ARC_ZH_RE.search(base_prompt_zh or "")
    has_existing_en = bool(m_en)
    has_existing_zh = bool(m_zh)
    existing_en = m_en.group(0).strip() if m_en else ""
    existing_zh = m_zh.group(0).strip() if m_zh else ""

    if not candidate_entries or (has_existing_en and has_existing_zh):
        return base_prompt_en, base_prompt_zh, existing_en, existing_zh, 0

    total_budget = 4060 - len(compiled_lyrics)
    max_active_len = min(2000, total_budget) if lock_plan else total_budget

    def _join_en(arc_en: str) -> str:
        if not arc_en:
            return base_prompt_en
        if base_prompt_en:
            trimmed_en = base_prompt_en.rstrip()
            if trimmed_en.endswith(("!", "?")):
                return f"{trimmed_en} {arc_en}"
            return f"{trimmed_en.rstrip('. ')}. {arc_en}"
        return arc_en

    def _join_zh(arc_zh: str) -> str:
        if not arc_zh:
            return base_prompt_zh
        if base_prompt_zh:
            trimmed_zh = base_prompt_zh.rstrip()
            if trimmed_zh.endswith(("！", "？", "!", "?")):
                return f"{trimmed_zh}{arc_zh}"
            return f"{trimmed_zh.rstrip('。； ')}。{arc_zh}"
        return arc_zh

    accepted_en: list[tuple[str, str, str]] = []
    accepted_zh: list[tuple[str, str, str]] = []

    if not has_existing_en:
        for tag, summary_en, _ in candidate_entries:
            if not summary_en:
                continue
            existing_ctx_en = (
                f"{base_prompt_en} {' '.join(e[1] for e in accepted_en)}"
                if accepted_en
                else base_prompt_en
            )
            if _introduces_prompt_contradiction(existing_ctx_en, summary_en):
                continue
            trial_en_entries = accepted_en + [(tag, summary_en, "")]
            trial_arc_en, _ = _format_organic_stage_arc(trial_en_entries)
            if len(trial_arc_en) > max_stage_summary_chars:
                continue
            trial_prompt_en = _join_en(trial_arc_en)
            if len(trial_prompt_en) > max_active_len or (len(trial_prompt_en) + len(compiled_lyrics)) > 4060:
                continue
            accepted_en = trial_en_entries

    if not has_existing_zh:
        for tag, summary_en, summary_zh in candidate_entries:
            if not summary_zh:
                continue
            existing_ctx_zh = (
                f"{base_prompt_zh} {' '.join(e[2] for e in accepted_zh)}"
                if accepted_zh
                else base_prompt_zh
            )
            if _introduces_prompt_contradiction(existing_ctx_zh, summary_zh):
                continue
            if summary_en and summary_zh != summary_en:
                existing_ctx_en_for_zh = (
                    f"{base_prompt_en} {' '.join(e[1] for e in accepted_zh if e[1])}"
                    if accepted_zh
                    else base_prompt_en
                )
                if _introduces_prompt_contradiction(existing_ctx_en_for_zh, summary_en):
                    continue
            trial_zh_entries = accepted_zh + [(tag, summary_en, summary_zh)]
            _, trial_arc_zh = _format_organic_stage_arc(trial_zh_entries)
            if len(trial_arc_zh) > max_stage_summary_chars:
                continue
            trial_prompt_zh = _join_zh(trial_arc_zh)
            if len(trial_prompt_zh) > max_active_len or (len(trial_prompt_zh) + len(compiled_lyrics)) > 4060:
                continue
            accepted_zh = trial_zh_entries

    if has_existing_en:
        out_en, arc_en = base_prompt_en, existing_en
    elif accepted_en:
        arc_en, _ = _format_organic_stage_arc(accepted_en)
        out_en = _join_en(arc_en)
    else:
        out_en, arc_en = base_prompt_en, ""

    if has_existing_zh:
        out_zh, arc_zh = base_prompt_zh, existing_zh
    elif accepted_zh:
        _, arc_zh = _format_organic_stage_arc(accepted_zh)
        out_zh = _join_zh(arc_zh)
    else:
        out_zh, arc_zh = base_prompt_zh, ""

    active_cnt = len(accepted_zh) if prompt_lang == "zh-CN" else len(accepted_en)
    return out_en, out_zh, arc_en, arc_zh, active_cnt


def _to_zh_term(term: str) -> str:
    clean = term.strip()
    if not clean:
        return ""
    return _EN_TO_ZH.get(clean.lower(), clean)


def validate_recipe_integrity(recipe: dict[str, Any]) -> list[dict[str, str]]:
    """Detect musical/mixing contradictions or missing core controls in a MusicianRecipe."""
    warnings: list[dict[str, str]] = []
    inst = recipe.get("instruments") or {}
    rhythm = [str(x).lower() for x in (inst.get("rhythm") or [])]
    lead = [str(x).strip() for x in (inst.get("lead") or []) if str(x).strip()]
    mixing = [str(x).lower() for x in (recipe.get("mixing_post") or [])]

    if not lead:
        warnings.append({
            "code": "missing_lead",
            "severity": "warn",
            "zh-CN": "未配置主奏声部（Lead），旋律焦点可能偏弱",
            "en": "No Lead instrument selected; melodic focus may feel sparse",
        })

    has_drumless = any("no drums" in r or "drumless" in r for r in rhythm)
    has_active_drums = any(
        ("drum" in r or "kick" in r or "timpani" in r or "snare" in r or "taiko" in r) and "no drums" not in r and "drumless" not in r
        for r in rhythm
    )
    if has_drumless and has_active_drums:
        warnings.append({
            "code": "rhythm_conflict",
            "severity": "error",
            "zh-CN": "节奏声部冲突：同时选中了「无鼓纯氛围」与实鼓组，建议保留其一",
            "en": "Rhythm conflict: both 'drumless' and active drums selected",
        })

    if any("dry console chip" in m for m in mixing) and any("cavernous cathedral" in m for m in mixing):
        warnings.append({
            "code": "reverb_conflict",
            "severity": "error",
            "zh-CN": "混响冲突：同时选中了「干爽芯片直出」与「宏大教堂长混响」",
            "en": "Mixing conflict: dry console acoustics combined with cavernous cathedral reverb",
        })

    key_low = str(recipe.get("keyscale") or "").lower()
    mode_id = str(recipe.get("mode_flavor") or "").lower()
    mode_entry = _MODE_BY_ID.get(mode_id) or {}
    compat_anchor = str(mode_entry.get("compatible_anchor") or "").lower()
    minor_modes = {"aeolian", "phrygian", "harmonic-minor"}
    major_modes = {"ionian", "lydian", "mixolydian"}
    if compat_anchor == "minor":
        minor_modes.add(mode_id)
    elif compat_anchor == "major":
        major_modes.add(mode_id)
    if "major" in key_low and mode_id in minor_modes:
        warnings.append({
            "code": "mode_key_mismatch",
            "severity": "warn",
            "zh-CN": f"调式提示：硬调性为大调 ({recipe.get('keyscale')})，但色彩调式为小调系 ({mode_id})",
            "en": f"Mode hint: keyscale is major ({recipe.get('keyscale')}) while mode_flavor is minor ({mode_id})",
        })
    elif "minor" in key_low and mode_id in major_modes:
        warnings.append({
            "code": "mode_key_mismatch",
            "severity": "warn",
            "zh-CN": f"调式提示：硬调性为小调 ({recipe.get('keyscale')})，但色彩调式为大调系 ({mode_id})",
            "en": f"Mode hint: keyscale is minor ({recipe.get('keyscale')}) while mode_flavor is major ({mode_id})",
        })

    bpm = recipe.get("bpm")
    if bpm is not None:
        try:
            bval = float(bpm)
            if bval < 40 or bval > 240:
                warnings.append({
                    "code": "bpm_extreme",
                    "severity": "warn",
                    "zh-CN": f"速度 {bval} BPM 超出常规音乐区间 (40-240 BPM)",
                    "en": f"Tempo {bval} BPM is outside standard musical range (40-240 BPM)",
                })
        except Exception:
            pass

    return warnings


def apply_variation_macro(base_recipe: dict[str, Any], macro_id: str) -> dict[str, Any]:
    """Transform a preset's mood/mode/tempo via a curated Variation Macro while keeping its instrument chassis."""
    macro = VARIATION_MACRO_BY_ID.get(macro_id)
    recipe = deepcopy(base_recipe)
    if not macro:
        return recipe

    bpm = int(recipe.get("bpm") or 100) + int(macro.get("bpm_delta") or 0)
    recipe["bpm"] = max(55, min(185, bpm))
    if macro.get("mode_flavor"):
        recipe["mode_flavor"] = macro["mode_flavor"]

    key = str(recipe.get("keyscale") or "C major").strip()
    tonic = key.split(" ")[0]
    if macro.get("force_minor"):
        recipe["keyscale"] = f"{tonic} minor"
    elif macro.get("force_major"):
        recipe["keyscale"] = f"{tonic} major"

    for loc_key in ("emotion", "dynamic_arc", "atmosphere"):
        if macro.get(loc_key):
            recipe[loc_key] = deepcopy(macro[loc_key])

    for mx in macro.get("add_mixing") or []:
        cur = list(recipe.get("mixing_post") or [])
        if mx not in cur:
            cur.append(mx)
        recipe["mixing_post"] = cur
    return recipe


def apply_recipe_overrides(base_recipe: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Return a deep-copied MusicianRecipe with structured overrides applied cleanly."""
    recipe = deepcopy(base_recipe)
    if not overrides:
        return recipe

    if overrides.get("macro"):
        recipe = apply_variation_macro(recipe, str(overrides["macro"]))

    for simple_key in (
        "creation_mode", "category",
        "bpm", "keyscale", "timesignature", "duration", "seed", "language",
        "ensemble_id", "mode_flavor", "icon", "user_direction", "purity_profile",
        "music_temperature", "loop_penalty", "cfg_scale", "quality", "sampler", "steps",
        "score", "score_semitones", "score_octaves",
    ):
        if overrides.get(simple_key) is not None:
            recipe[simple_key] = overrides[simple_key]

    if resolve_quality_preset(overrides.get("quality")) != (None, None):
        if not str(overrides.get("sampler") or "").strip():
            recipe.pop("sampler", None)
        if overrides.get("steps") in (None, ""):
            recipe.pop("steps", None)
    if str(overrides.get("sampler") or "").strip() and overrides.get("steps") in (None, ""):
        recipe.pop("steps", None)

    for bool_key in ("instrumental", "abc", "lock_plan_caption", "loop_mode"):
        if overrides.get(bool_key) is not None:
            recipe[bool_key] = bool(overrides[bool_key])

    for loc_key in ("style", "motif", "emotion", "dynamic_arc", "atmosphere", "vocal_style"):
        val = overrides.get(loc_key)
        if isinstance(val, dict):
            recipe.setdefault(loc_key, {})
            recipe[loc_key].update({k: v for k, v in val.items() if v is not None})
        elif isinstance(val, str) and val.strip():
            recipe[loc_key] = {"en": val.strip(), "zh-CN": _to_zh_term(val.strip())}

    inst_ov = overrides.get("instruments")
    if isinstance(inst_ov, dict):
        recipe.setdefault("instruments", {})
        for role in ("lead", "harmony", "bass", "rhythm", "texture"):
            if inst_ov.get(role) is not None:
                recipe["instruments"][role] = list(inst_ov[role])

    if overrides.get("mixing_post") is not None:
        recipe["mixing_post"] = list(overrides["mixing_post"])

    if overrides.get("sections") is not None:
        recipe["sections"] = list(overrides["sections"])

    return recipe


def _append_loop_mode_phrasing(
    prompt_en: str,
    prompt_zh: str,
    compiled_lyrics: str,
    *,
    lock_plan: bool = False,
) -> tuple[str, str]:
    """Append EN/zh-CN seamless loop phrasing within the 4096-char engine prompt budget."""
    loop_en_phrase = "seamless loopable game BGM without fade-out"
    loop_zh_phrase = "无缝衔接游戏循环结构，结尾不淡出"
    total_budget = 4060 - len(compiled_lyrics)
    max_active_len = min(2000, total_budget) if lock_plan else total_budget
    low_en = prompt_en.lower()
    if not ("seamless loop" in low_en and ("fade-out" in low_en or "fade out" in low_en)):
        cand_en = f"{prompt_en.rstrip('. ')}. {loop_en_phrase}." if prompt_en else f"{loop_en_phrase}."
        if len(cand_en) <= max_active_len and (len(cand_en) + len(compiled_lyrics)) <= 4060:
            prompt_en = cand_en
    if "无缝" not in prompt_zh or "不淡出" not in prompt_zh:
        cand_zh = f"{prompt_zh.rstrip('。； ')}；{loop_zh_phrase}。" if prompt_zh else f"{loop_zh_phrase}。"
        if len(cand_zh) <= max_active_len and (len(cand_zh) + len(compiled_lyrics)) <= 4060:
            prompt_zh = cand_zh
    return prompt_en, prompt_zh


def compile_musician_recipe(
    recipe: dict[str, Any],
    *,
    prompt_lang: str = "en",
    variant_id: str | None = None,
) -> dict[str, Any]:
    """Compile a structured MusicianRecipe into bilingual prompts, lyrics, warnings, and API options."""
    if variant_id is not None and str(variant_id).strip():
        vid = str(variant_id).strip()
        if recipe.get("variants") or vid == "default":
            recipe = resolve_preset_variant(recipe, vid)
        elif recipe.get("id"):
            resolved, _ = get_preset_or_variant(
                str(recipe["id"]), vid, preset_by_id=PRESET_BY_ID, aliases=PRESET_ID_ALIASES
            )
            if resolved is not None:
                recipe = resolved
    style = recipe.get("style") or {}
    style_en = str(style.get("en") or style.get("zh-CN") or "Modern instrumental music").strip()
    style_zh = str(style.get("zh-CN") or style_en).strip()

    inst = recipe.get("instruments") or {}
    lead = [str(x).strip() for x in (inst.get("lead") or []) if str(x).strip()]
    harmony = [str(x).strip() for x in (inst.get("harmony") or []) if str(x).strip()]
    bass = [str(x).strip() for x in (inst.get("bass") or []) if str(x).strip()]
    rhythm = [str(x).strip() for x in (inst.get("rhythm") or []) if str(x).strip()]
    texture = [str(x).strip() for x in (inst.get("texture") or []) if str(x).strip()]

    motif = recipe.get("motif") or {}
    motif_en = str(motif.get("en") or "").strip() if isinstance(motif, dict) else str(motif).strip()
    motif_zh = str(motif.get("zh-CN") or _to_zh_term(motif_en)).strip() if isinstance(motif, dict) else _to_zh_term(motif_en)

    mode_id = str(recipe.get("mode_flavor") or "").strip().lower()
    mode_entry = _MODE_BY_ID.get(mode_id)
    mode_en = mode_entry["en"] if mode_entry else ""
    mode_zh = mode_entry["zh-CN"] if mode_entry else ""

    instrumental = bool(recipe.get("instrumental", True))
    vocal = recipe.get("vocal_style") or {}
    vocal_en = str(vocal.get("en") or "").strip()
    vocal_zh = str(vocal.get("zh-CN") or vocal_en).strip()

    emotion = recipe.get("emotion") or {}
    emotion_en = str(emotion.get("en") or "").strip()
    emotion_zh = str(emotion.get("zh-CN") or emotion_en).strip()

    arc = recipe.get("dynamic_arc") or {}
    arc_en = str(arc.get("en") or "").strip()
    arc_zh = str(arc.get("zh-CN") or arc_en).strip()

    atmo = recipe.get("atmosphere") or {}
    atmo_en = str(atmo.get("en") or "").strip()
    atmo_zh = str(atmo.get("zh-CN") or atmo_en).strip()

    mixing = [str(x).strip() for x in (recipe.get("mixing_post") or []) if str(x).strip()]
    user_direction = str(recipe.get("user_direction") or "").strip()

    # Build 7-layer English production prompt with high-priority User Direction fusion
    en_parts: list[str] = [style_en]
    if user_direction:
        en_parts.append(f"tailored specifically for: {user_direction}")
    if mode_en:
        en_parts.append(f"in {mode_en}")
    if not instrumental and vocal_en:
        en_parts.append(f"featuring {vocal_en}")
    if motif_en:
        en_parts.append(f"built around a {motif_en}")
    inst_clauses: list[str] = []
    if lead:
        inst_clauses.append(f"led by {', '.join(lead)}")
    if harmony:
        inst_clauses.append(f"layered with {', '.join(harmony)}")
    if bass:
        inst_clauses.append(f"anchored by {', '.join(bass)}")
    if rhythm:
        inst_clauses.append(f"with {', '.join(rhythm)}")
    if texture:
        inst_clauses.append(f"textured with {', '.join(texture)}")
    if inst_clauses:
        en_parts.append(", ".join(inst_clauses))
    if emotion_en:
        en_parts.append(f"{emotion_en} mood")
    if arc_en:
        en_parts.append(arc_en)
    if atmo_en:
        en_parts.append(f"evoking {atmo_en}")
    if mixing:
        en_parts.append(f"production featuring {', '.join(mixing)}")
    is_sfx = (
        str(recipe.get("creation_mode") or "").strip().lower() == "sfx"
        or str(recipe.get("category") or "").strip().lower() == "sfx-cinema-film"
    )
    if is_sfx:
        en_parts.append("sound effect only, no musical melody or rhythm loop")
    elif instrumental:
        en_parts.append("instrumental")
    prompt_en = ". ".join(p.rstrip(". ") for p in en_parts if p) + "."

    # Build idiomatic Simplified Chinese prompt
    zh_inst_bits: list[str] = []
    if lead:
        zh_inst_bits.append(f"主奏：{'、'.join(_to_zh_term(x) for x in lead)}")
    if harmony:
        zh_inst_bits.append(f"和声铺底：{'、'.join(_to_zh_term(x) for x in harmony)}")
    if bass:
        zh_inst_bits.append(f"低音：{'、'.join(_to_zh_term(x) for x in bass)}")
    if rhythm:
        zh_inst_bits.append(f"节奏打击：{'、'.join(_to_zh_term(x) for x in rhythm)}")
    if texture:
        zh_inst_bits.append(f"氛围质感：{'、'.join(_to_zh_term(x) for x in texture)}")

    zh_parts: list[str] = [style_zh]
    if user_direction:
        zh_parts.append(f"定制主题与要求：{user_direction}")
    if mode_zh:
        zh_parts.append(f"调式色彩：{mode_zh}")
    if motif_zh:
        zh_parts.append(f"旋律动机：{motif_zh}")
    if not instrumental and vocal_zh:
        zh_parts.append(f"人声设定：{vocal_zh}")
    if zh_inst_bits:
        zh_parts.append("，".join(zh_inst_bits))
    if emotion_zh:
        zh_parts.append(f"情感色彩：{emotion_zh}")
    if arc_zh:
        zh_parts.append(f"动态弧线：{arc_zh}")
    if atmo_zh:
        zh_parts.append(f"氛围场景：{atmo_zh}")
    if mixing:
        zh_parts.append(f"后期混音质感：{'、'.join(_to_zh_term(x) for x in mixing)}")
    if is_sfx:
        zh_parts.append("纯影视音效设计（无背景旋律与循环鼓点）")
    elif instrumental:
        zh_parts.append("纯音乐（无人声）")
    prompt_zh = "；".join(p.rstrip("；。 ") for p in zh_parts if p) + "。"

    # Build structured lyrics / section arrangement cues
    sec_blocks: list[str] = []
    for sec in recipe.get("sections") or []:
        tag = _sanitize_bracket_text(str(sec.get("tag") or "")) or "Section"
        cue = _sanitize_bracket_text(str(sec.get("cue") or ""))
        header = f"[{tag} - {cue}]" if cue else f"[{tag}]"
        lines = str(sec.get("lyrics") or "").strip()
        if not instrumental and lines:
            sec_blocks.append(f"{header}\n{lines}")
        else:
            sec_blocks.append(header)
    compiled_lyrics = "\n\n".join(sec_blocks)

    loop_mode = bool(recipe.get("loop_mode", False))
    lock_plan = bool(is_sfx or recipe.get("lock_plan_caption"))
    if loop_mode and not is_sfx:
        prompt_en, prompt_zh = _append_loop_mode_phrasing(
            prompt_en, prompt_zh, compiled_lyrics, lock_plan=lock_plan
        )

    active_caption = prompt_zh if prompt_lang == "zh-CN" else prompt_en
    bpm = int(recipe["bpm"]) if recipe.get("bpm") not in (None, "") else None
    keyscale = str(recipe.get("keyscale") or "").strip() or None
    timesignature = int(recipe.get("timesignature") or 4)
    dur_raw = recipe.get("duration")
    if dur_raw not in (None, "", 0):
        d_f = max(1.0, min(600.0, float(dur_raw)))
        duration: float | int | None = round(d_f, 2) if d_f < 15.0 else int(round(d_f))
    else:
        duration = None
    seed = int(recipe["seed"]) if recipe.get("seed") not in (None, "") else None
    language = str(recipe.get("language") or "").strip() or None

    raw_abc = recipe.get("abc")
    engine_options: dict[str, Any] = {
        "caption": active_caption,
        "lyrics": "" if is_sfx else compiled_lyrics,
        "duration": duration,
        "bpm": None if is_sfx else bpm,
        "keyscale": None if is_sfx else keyscale,
        "timesignature": timesignature,
        "seed": seed,
        "language": None if (instrumental or is_sfx) else language,
        "abc": False if is_sfx else (DEFAULT_MUSIC_ABC if raw_abc is None else bool(raw_abc)),
    }
    if lock_plan:
        engine_options["plan_caption"] = active_caption
        engine_options["plan_caption_prompt"] = True

    # High-level musical creativity / loop-vs-variety / guidance / ABC cover controls
    music_temp = recipe.get("music_temperature")
    loop_pen = recipe.get("loop_penalty")
    if not is_sfx:
        loop_pen = resolve_music_loop_penalty(loop_pen, loop_mode=loop_mode)
    if music_temp not in (None, "") or loop_pen not in (None, ""):
        mt = max(0.05, min(2.0, float(music_temp if music_temp not in (None, "") else 1.0)))
        default_lp = DEFAULT_SFX_LOOP_PENALTY if is_sfx else DEFAULT_MUSIC_LOOP_PENALTY
        lp = max(1.0, min(2.0, float(loop_pen if loop_pen not in (None, "") else default_lp)))
        engine_options["sampling"] = {
            "music": {"temperature": round(mt, 2), "penalty": round(lp, 2), "window": 50},
            "plan": {"temperature": round(max(0.5, min(1.4, mt)), 2)},
        }
    cfg = recipe.get("cfg_scale")
    if cfg not in (None, "") and float(cfg) > 1.0:
        engine_options["cfg_scale"] = round(max(1.0, min(20.0, float(cfg))), 2)
    eff_sampler, eff_steps = resolve_sampler_and_steps(
        recipe.get("sampler"),
        recipe.get("steps"),
        is_sfx=is_sfx,
        quality=recipe.get("quality"),
    )
    engine_options["sampler"] = eff_sampler
    engine_options["steps"] = eff_steps
    if not is_sfx and str(recipe.get("score") or "").strip():
        engine_options["score"] = str(recipe["score"]).strip()
        engine_options["abc"] = True
        if recipe.get("score_semitones") not in (None, ""):
            engine_options["score_semitones"] = int(recipe["score_semitones"])
        if recipe.get("score_octaves") not in (None, ""):
            engine_options["score_octaves"] = int(recipe["score_octaves"])

    compiled_out: dict[str, Any] = {
        "prompt_en": prompt_en,
        "prompt_zh": prompt_zh,
        "active_prompt": active_caption,
        "prompt_lang": prompt_lang,
        "compiled_lyrics": compiled_lyrics,
        "warnings": validate_recipe_integrity(recipe),
        "engine_options": engine_options,
    }
    purity_profile = str(recipe.get("purity_profile") or "").strip()
    if purity_profile:
        compiled_out["purity_profile"] = purity_profile
    return compiled_out


def preset_to_modular(preset: dict[str, Any]) -> dict[str, Any]:
    """Convert any built-in MusicianPreset losslessly into a ModularComposition."""
    blocks: list[dict[str, Any]] = []
    uid_seq = 0

    def _add(kind: str, value: str, label_zh: str, label_en: str, *, role: str | None = None, accent: str | None = None) -> None:
        nonlocal uid_seq
        if not value or not value.strip():
            return
        uid_seq += 1
        item: dict[str, Any] = {
            "uid": f"blk-{uid_seq}",
            "kind": kind,
            "value": value.strip(),
            "labelZh": label_zh or _to_zh_term(value),
            "labelEn": label_en or value.strip(),
            "enabled": True,
        }
        if role:
            item["role"] = role
        if accent:
            item["accent"] = accent
        blocks.append(item)

    ens_id = str(preset.get("ensemble_id") or "").strip()
    if ens_id and ens_id in ENSEMBLE_BY_ID:
        ens = ENSEMBLE_BY_ID[ens_id]
        _add("ensemble", ens_id, ens["name"]["zh-CN"], ens["name"]["en"], accent=ens.get("accent"))

    mode_id = str(preset.get("mode_flavor") or "").strip().lower()
    if mode_id and mode_id in _MODE_BY_ID:
        m = _MODE_BY_ID[mode_id]
        _add("mode", mode_id, m["zh-CN"], m["en"])

    motif = preset.get("motif") or {}
    if isinstance(motif, dict) and motif.get("en"):
        _add("motif", str(motif["en"]), str(motif.get("zh-CN") or _to_zh_term(motif["en"])), str(motif["en"]))

    inst = preset.get("instruments") or {}
    for role in ("lead", "harmony", "bass", "rhythm", "texture"):
        for val in inst.get(role) or []:
            _add("instrument", str(val), _to_zh_term(str(val)), str(val), role=role)

    for kind, key in (("emotion", "emotion"), ("arc", "dynamic_arc"), ("atmosphere", "atmosphere")):
        loc = preset.get(key) or {}
        if isinstance(loc, dict) and loc.get("en"):
            _add(kind, str(loc["en"]), str(loc.get("zh-CN") or loc["en"]), str(loc["en"]))

    for mx in preset.get("mixing_post") or []:
        _add("mixing", str(mx), _to_zh_term(str(mx)), str(mx))

    stages: list[dict[str, Any]] = []
    for idx, sec in enumerate(preset.get("sections") or []):
        stages.append({
            "id": f"stg-{idx + 1}",
            "tag": str(sec.get("tag") or f"Section {idx + 1}"),
            "enabled": True,
            "blocks": [],
            "customCue": str(sec.get("cue") or ""),
            "lyrics": str(sec.get("lyrics") or ""),
        })

    style = preset.get("style") or {}
    vocal = preset.get("vocal_style") or {}
    raw_cmode = str(preset.get("creation_mode") or "").strip().lower()
    if not raw_cmode and str(preset.get("category") or "").strip().lower() == "sfx-cinema-film":
        cmode = "sfx"
    else:
        cmode = raw_cmode or ("instrumental" if preset.get("instrumental", True) else "vocal")
    is_sfx = cmode == "sfx"
    dur_p = preset.get("duration")
    dur_val = round(float(dur_p), 2) if (dur_p not in (None, "") and float(dur_p) < 15.0) else (int(round(float(dur_p))) if dur_p not in (None, "") else 60)
    draft_tpl_id = str(preset.get("draft_lyrics_template_id") or "")
    draft_lyrics = str(preset.get("draft_lyrics") or "")
    if not draft_lyrics and draft_tpl_id and draft_tpl_id in DRAFT_LYRICS_TEMPLATE_BY_ID:
        draft_lyrics = str(DRAFT_LYRICS_TEMPLATE_BY_ID[draft_tpl_id].get("lyrics") or "")
    eff_sampler, eff_steps = resolve_sampler_and_steps(
        preset.get("sampler"),
        preset.get("steps"),
        is_sfx=is_sfx,
        quality=preset.get("quality"),
    )
    raw_lp = preset.get("loop_penalty")
    eff_lp = (
        float(raw_lp)
        if raw_lp not in (None, "")
        else (
            DEFAULT_LOOP_MODE_PENALTY
            if preset.get("loop_mode")
            else (DEFAULT_SFX_LOOP_PENALTY if is_sfx else DEFAULT_MUSIC_LOOP_PENALTY)
        )
    )
    out: dict[str, Any] = {
        "name": str((preset.get("name") or {}).get("zh-CN") or preset.get("id") or "Custom Track"),
        "basePresetId": preset.get("id"),
        "creationMode": cmode,
        "icon": preset.get("icon", "music"),
        "accent": preset.get("accent", "#38bdf8"),
        "freePrompt": str(preset.get("user_direction") or ""),
        "styleEn": str(style.get("en") or ""),
        "styleZh": str(style.get("zh-CN") or style.get("en") or ""),
        "globalBlocks": blocks,
        "stages": stages,
        "bpm": None if is_sfx else preset.get("bpm"),
        "keyscale": "" if is_sfx else str(preset.get("keyscale") or ""),
        "timesignature": int(preset.get("timesignature") or 4),
        "duration": dur_val,
        "instrumental": True if is_sfx else bool(preset.get("instrumental", True)),
        "vocalStyle": str(vocal.get("en") or vocal.get("zh-CN") or ""),
        "language": str(preset.get("language") or ""),
        "seed": str(preset.get("seed") or ""),
        "abc": False if is_sfx else (DEFAULT_MUSIC_ABC if preset.get("abc") is None else bool(preset.get("abc"))),
        "lockPlanCaption": True if is_sfx else bool(preset.get("lock_plan_caption", False)),
        "musicTemperature": float(preset.get("music_temperature") or 1.0),
        "loopPenalty": eff_lp,
        "loopMode": bool(preset.get("loop_mode", False)),
        "instrumentalStrategy": str(preset.get("form_method") or "organic-arc"),
        "draftLyricsTemplateId": draft_tpl_id,
        "draftLyrics": draft_lyrics,
        "keepVocalReference": bool(preset.get("keep_vocal_reference", False)),
        "cfgScale": float(preset.get("cfg_scale") or 1.0),
        "sampler": eff_sampler,
        "steps": eff_steps,
        "score": "" if is_sfx else str(preset.get("score") or ""),
        "scoreSemitones": int(preset.get("score_semitones") or 0),
        "scoreOctaves": int(preset.get("score_octaves") or 0),
        "format": "wav" if is_sfx else "mp3",
        "takeCount": 4 if is_sfx else 2,
        "takeStrategy": "twin-seeds" if is_sfx else "safe-vs-creative",
        "sfxPost": {"trimSilence": True, "fadeEdges": True, "normalize": True},
    }
    if preset.get("active_variant_id"):
        out["baseVariantId"] = str(preset.get("active_variant_id") or "default")
    purity_profile = str(preset.get("purity_profile") or "").strip()
    if purity_profile:
        out["purity_profile"] = purity_profile
        out["purityProfile"] = purity_profile
    return out


def compile_modular_composition(comp: dict[str, Any], *, prompt_lang: str = "en") -> dict[str, Any]:
    """Compile a ModularComposition (Global Blocks + Per-Stage Blocks + Free Prompt) into prompts & engine options."""
    free_prompt = str(comp.get("freePrompt") or "").strip()
    style_en = str(comp.get("styleEn") or "").strip()
    style_zh = str(comp.get("styleZh") or style_en).strip()
    instrumental = bool(comp.get("instrumental", True))
    vocal_style = str(comp.get("vocalStyle") or "").strip()

    enabled_global = [b for b in (comp.get("globalBlocks") or []) if isinstance(b, dict) and b.get("enabled", True)]

    instruments: dict[str, list[str]] = {"lead": [], "harmony": [], "bass": [], "rhythm": [], "texture": []}
    ensembles: list[str] = []
    modes: list[str] = []
    motifs_en: list[str] = []
    motifs_zh: list[str] = []
    emotions_en: list[str] = []
    emotions_zh: list[str] = []
    arcs_en: list[str] = []
    arcs_zh: list[str] = []
    atmos_en: list[str] = []
    atmos_zh: list[str] = []
    mixing: list[str] = []

    creation_mode = str(comp.get("creationMode") or comp.get("creation_mode") or "").strip().lower()
    if creation_mode not in ("instrumental", "vocal", "sfx"):
        creation_mode = "instrumental" if instrumental else "vocal"
    is_sfx = creation_mode == "sfx"

    music_temp = comp.get("musicTemperature")
    loop_pen = comp.get("loopPenalty")
    loop_mode = bool(
        comp.get("loopMode") if comp.get("loopMode") is not None else comp.get("loop_mode", False)
    )
    cfg_scale = comp.get("cfgScale")
    lock_plan = bool(comp.get("lockPlanCaption", False))
    raw_abc = comp.get("abc")
    abc = False if is_sfx else (DEFAULT_MUSIC_ABC if raw_abc is None else bool(raw_abc))
    raw_quality: str | None = str(comp.get("quality") or "").strip().lower() or None
    raw_sampler: str | None = str(comp.get("sampler") or "").strip() or None
    raw_steps: int | str | None = comp.get("steps") if comp.get("steps") not in (None, "") else None

    for b in enabled_global:
        kind = str(b.get("kind") or "")
        val = str(b.get("value") or "").strip()
        if not val:
            continue
        l_en = str(b.get("labelEn") or val).strip()
        l_zh = str(b.get("labelZh") or _to_zh_term(val)).strip()
        if kind == "ensemble":
            if val not in ensembles:
                ensembles.append(val)
        elif kind == "instrument":
            role = str(b.get("role") or "lead")
            if role not in instruments:
                role = "lead"
            if val not in instruments[role]:
                instruments[role].append(val)
        elif kind == "mode":
            if val.lower() not in modes:
                modes.append(val.lower())
        elif kind == "motif":
            if val not in motifs_en:
                motifs_en.append(val)
                motifs_zh.append(l_zh)
        elif kind == "emotion":
            if val not in emotions_en:
                emotions_en.append(val)
                emotions_zh.append(l_zh)
        elif kind == "arc":
            if val not in arcs_en:
                arcs_en.append(val)
                arcs_zh.append(l_zh)
        elif kind == "atmosphere":
            if val not in atmos_en:
                atmos_en.append(val)
                atmos_zh.append(l_zh)
        elif kind == "mixing":
            if val not in mixing:
                mixing.append(val)
        elif kind == "engine":
            meta = b.get("meta") or {}
            if "musicTemperature" in meta:
                music_temp = float(meta["musicTemperature"])
            if "loopPenalty" in meta:
                loop_pen = float(meta["loopPenalty"])
            if "cfgScale" in meta:
                cfg_scale = float(meta["cfgScale"])
            if "lockPlanCaption" in meta:
                lock_plan = bool(meta["lockPlanCaption"])
            if "abc" in meta and meta["abc"] is not None:
                abc = bool(meta["abc"])
            if "quality" in meta:
                q_norm = str(meta.get("quality") or "").strip().lower() or None
                if resolve_quality_preset(q_norm) != (None, None):
                    raw_quality = q_norm
                    if not str(meta.get("sampler") or "").strip():
                        raw_sampler = None
                    if meta.get("steps") in (None, ""):
                        raw_steps = None
            if "sampler" in meta:
                s_norm = str(meta.get("sampler") or "").strip() or None
                if s_norm is not None:
                    raw_sampler = s_norm
                    if meta.get("steps") in (None, ""):
                        raw_steps = None
            if "steps" in meta and meta["steps"] not in (None, ""):
                raw_steps = int(meta["steps"])

    # Compile per-stage sections (each stage can carry its own dragged local blocks + customCue + lyrics!).
    # Note: In ACE-Music-V1-Flash (acemusic/lm/contract.py), instrumental bracket-only lyrics collapse to
    # `[Instrumental]` in the LM and only reach DiT as `zxx` timbre/texture conditioning. To ensure user-edited
    # stage cues are actually seen by the LM planner, we fold dragged local_vals AND non-boilerplate customCue
    # into `stage_summaries_en` (cleanly truncated/deduplicated so unmodified presets & showcases stay bloat-free).
    base_preset_id = str(comp.get("basePresetId") or "").strip()
    base_variant_id = str(comp.get("baseVariantId") or "").strip() or None
    base_preset = (
        resolve_preset_by_id(base_preset_id, base_variant_id)
        if base_preset_id
        else None
    )
    base_default_cues: set[str] = set(_BLUEPRINT_DEFAULT_CUES)
    for sec in ((base_preset or {}).get("sections") or []):
        c_norm = _sanitize_bracket_text(str(sec.get("cue") or "")).lower()
        if c_norm:
            base_default_cues.add(c_norm)
    raw_base_stage_cues = comp.get("baseStageCues") or comp.get("base_stage_cues") or []
    if isinstance(raw_base_stage_cues, (list, tuple)):
        for raw_cue in raw_base_stage_cues:
            c_norm = _sanitize_bracket_text(str(raw_cue or "")).lower()
            if c_norm:
                base_default_cues.add(c_norm)

    sections_compiled: list[dict[str, str]] = []
    candidate_stage_entries: list[tuple[str, str, str]] = []
    _MAX_CUSTOM_CUE_CHARS = 120
    seen_stage_entries: set[str] = set()

    for stg in comp.get("stages") or []:
        if not isinstance(stg, dict) or not stg.get("enabled", True):
            continue
        tag = _sanitize_bracket_text(str(stg.get("tag") or "")) or "Section"
        local_blocks = [b for b in (stg.get("blocks") or []) if isinstance(b, dict) and b.get("enabled", True)]
        local_vals: list[str] = []
        local_vals_zh: list[str] = []
        for lb in local_blocks:
            k = str(lb.get("kind") or "")
            v = str(lb.get("value") or "").strip()
            if not v:
                continue
            if k == "mode" and v.lower() in _MODE_BY_ID:
                resolved_val = _MODE_BY_ID[v.lower()]["en"]
                resolved_zh = _MODE_BY_ID[v.lower()]["zh-CN"]
            elif k == "ensemble" and v in ENSEMBLE_BY_ID:
                resolved_val = ENSEMBLE_BY_ID[v]["name"]["en"]
                resolved_zh = ENSEMBLE_BY_ID[v]["name"]["zh-CN"]
            else:
                resolved_val = v
                zh_mapped = _to_zh_term(v)
                if zh_mapped == v:
                    cand_zh = _sanitize_bracket_text(str(lb.get("labelZh") or ""))
                    resolved_zh = cand_zh or zh_mapped
                else:
                    resolved_zh = zh_mapped
            safe_val = _sanitize_bracket_text(resolved_val)
            safe_zh = _sanitize_bracket_text(resolved_zh) or _to_zh_term(safe_val)
            if safe_val:
                local_vals.append(safe_val)
                local_vals_zh.append(safe_zh)
        custom_cue = _sanitize_bracket_text(str(stg.get("customCue") or ""))
        cue_parts = local_vals + ([custom_cue] if custom_cue else [])
        merged_cue = ", ".join(cue_parts)
        sections_compiled.append({
            "tag": tag,
            "cue": merged_cue,
            "lyrics": str(stg.get("lyrics") or ""),
        })

        summary_parts_en: list[str] = []
        summary_parts_zh: list[str] = []
        seen_local: set[str] = set()
        for lv_en, lv_zh in zip(local_vals[:3], local_vals_zh[:3]):
            low = lv_en.lower()
            if low not in seen_local:
                seen_local.add(low)
                if _CJK_CHAR_RE.search(lv_en):
                    mapped_lv = _ZH_TO_EN.get(low)
                    if mapped_lv and not _CJK_CHAR_RE.search(mapped_lv):
                        summary_parts_en.append(mapped_lv)
                else:
                    summary_parts_en.append(lv_en)
                summary_parts_zh.append(lv_zh)
        if custom_cue:
            cue_norm = custom_cue
            cue_low = cue_norm.lower()
            is_preset_boilerplate = cue_low in base_default_cues
            is_dup_of_local = any(cue_low == s or cue_low in s for s in seen_local)
            if not is_preset_boilerplate and not is_dup_of_local:
                if len(cue_norm) > _MAX_CUSTOM_CUE_CHARS:
                    clipped = cue_norm[:_MAX_CUSTOM_CUE_CHARS].rsplit(" ", 1)[0].rstrip(" ,;.")
                    cue_norm = clipped or cue_norm[:_MAX_CUSTOM_CUE_CHARS].rstrip(" ,;.")
                if cue_norm:
                    cue_en_cand: str | None = cue_norm
                    if _CJK_CHAR_RE.search(cue_norm):
                        mapped_en = _ZH_TO_EN.get(cue_norm.lower())
                        if mapped_en and not _CJK_CHAR_RE.search(mapped_en):
                            cue_en_cand = mapped_en
                        else:
                            cue_en_cand = None
                    if cue_en_cand:
                        summary_parts_en.append(cue_en_cand)
                    summary_parts_zh.append(_to_zh_term(cue_norm))
        if summary_parts_en or summary_parts_zh:
            summary_en = _join_en_summary_parts(summary_parts_en)
            summary_zh = "、".join(summary_parts_zh)
            entry_key = f"{tag.lower()}|{summary_en.lower()}|{summary_zh.lower()}"
            if entry_key not in seen_stage_entries:
                seen_stage_entries.add(entry_key)
                candidate_stage_entries.append((tag, summary_en, summary_zh))

    # Pure freestyle mode (no global modular blocks & no preset style chassis)
    has_modular_content = bool(
        style_en
        or any(instruments.values())
        or ensembles
        or modes
        or motifs_en
        or emotions_en
        or arcs_en
        or atmos_en
        or mixing
    )

    bpm_raw = comp.get("bpm")
    if is_sfx:
        instrumental = True
        abc = False
        lock_plan = True
    sampler, steps = resolve_sampler_and_steps(
        raw_sampler, raw_steps, is_sfx=is_sfx, quality=raw_quality
    )
    bpm = None if is_sfx else (int(bpm_raw) if bpm_raw not in (None, "") else None)
    keyscale = None if is_sfx else (str(comp.get("keyscale") or "").strip() or None)
    timesignature = int(comp.get("timesignature") or 4)
    duration_raw = comp.get("duration")
    if duration_raw not in (None, "", 0):
        d_f = max(1.0, min(600.0, float(duration_raw)))
        duration: float | int | None = round(d_f, 2) if d_f < 15.0 else int(round(d_f))
    else:
        duration = None
    seed_raw = comp.get("seed")
    seed = int(seed_raw) if seed_raw not in (None, "") else None
    language = None if is_sfx else (str(comp.get("language") or "").strip() or None)

    arc_sentence_en = ""
    arc_sentence_zh = ""
    accepted_stage_count = 0

    if not has_modular_content:
        sec_blocks = []
        for sec in sections_compiled:
            header = f"[{sec['tag']} - {sec['cue']}]" if sec["cue"] else f"[{sec['tag']}]"
            lines = sec["lyrics"].strip()
            if not instrumental and lines:
                sec_blocks.append(f"{header}\n{lines}")
            elif sec["cue"] or not instrumental:
                sec_blocks.append(header)
        compiled_lyrics = "" if is_sfx else "\n\n".join(sec_blocks)
        prompt_en = free_prompt
        prompt_zh = free_prompt
        if not is_sfx:
            prompt_en, prompt_zh, arc_sentence_en, arc_sentence_zh, accepted_stage_count = (
                _append_stage_summaries_within_budget(
                    prompt_en,
                    prompt_zh,
                    compiled_lyrics,
                    candidate_stage_entries,
                    prompt_lang=prompt_lang,
                    lock_plan=lock_plan,
                )
            )
        active_caption = prompt_zh if prompt_lang == "zh-CN" else prompt_en
        warnings: list[dict[str, str]] = []
    else:
        # If multiple ensembles or no styleEn, synthesize style label from ensembles
        if not style_en and ensembles:
            ens_names_en = [ENSEMBLE_BY_ID[e]["name"]["en"] for e in ensembles if e in ENSEMBLE_BY_ID]
            ens_names_zh = [ENSEMBLE_BY_ID[e]["name"]["zh-CN"] for e in ensembles if e in ENSEMBLE_BY_ID]
            style_en = " + ".join(ens_names_en) + " arrangement"
            style_zh = " + ".join(ens_names_zh) + "跨界编配"
        elif len(ensembles) > 1:
            extra_en = [ENSEMBLE_BY_ID[e]["name"]["en"] for e in ensembles[1:] if e in ENSEMBLE_BY_ID]
            extra_zh = [ENSEMBLE_BY_ID[e]["name"]["zh-CN"] for e in ensembles[1:] if e in ENSEMBLE_BY_ID]
            if extra_en:
                style_en = f"{style_en} fused with {' and '.join(extra_en)}"
                style_zh = f"{style_zh}（融合{'、'.join(extra_zh)}）"

        recipe_bridge: dict[str, Any] = {
            "creation_mode": creation_mode,
            "style": {"en": style_en or ("Custom film sound effect" if is_sfx else "Custom modular studio arrangement"), "zh-CN": style_zh or ("自定义影视音效" if is_sfx else "自定义模块化编曲")},
            "user_direction": free_prompt,
            "mode_flavor": modes[0] if modes else "",
            "motif": {"en": ", ".join(motifs_en), "zh-CN": "、".join(motifs_zh)} if motifs_en else {},
            "instruments": instruments,
            "emotion": {"en": ", ".join(emotions_en), "zh-CN": "、".join(emotions_zh)} if emotions_en else {},
            "dynamic_arc": {"en": "; ".join(arcs_en), "zh-CN": "；".join(arcs_zh)} if arcs_en else {},
            "atmosphere": {"en": ", ".join(atmos_en), "zh-CN": "、".join(atmos_zh)} if atmos_en else {},
            "mixing_post": mixing,
            "instrumental": instrumental,
            "vocal_style": {"en": vocal_style, "zh-CN": vocal_style},
            "language": language or "",
            "bpm": bpm,
            "keyscale": keyscale or "",
            "timesignature": timesignature,
            "duration": duration,
            "seed": seed,
            "abc": abc,
            "lock_plan_caption": lock_plan,
            "music_temperature": music_temp,
            "loop_penalty": loop_pen,
            "cfg_scale": cfg_scale,
            "sampler": sampler,
            "steps": steps,
            "score": "" if is_sfx else str(comp.get("score") or ""),
            "score_semitones": comp.get("scoreSemitones"),
            "score_octaves": comp.get("scoreOctaves"),
            "sections": sections_compiled,
        }
        compiled = compile_musician_recipe(recipe_bridge, prompt_lang=prompt_lang)
        compiled_lyrics = "" if is_sfx else compiled["compiled_lyrics"]
        prompt_en = compiled["prompt_en"]
        prompt_zh = compiled["prompt_zh"]
        if not is_sfx:
            prompt_en, prompt_zh, arc_sentence_en, arc_sentence_zh, accepted_stage_count = (
                _append_stage_summaries_within_budget(
                    prompt_en,
                    prompt_zh,
                    compiled_lyrics,
                    candidate_stage_entries,
                    prompt_lang=prompt_lang,
                    lock_plan=lock_plan,
                )
            )
        active_caption = prompt_zh if prompt_lang == "zh-CN" else prompt_en
        warnings = compiled["warnings"]

    if not is_sfx:
        loop_pen = resolve_music_loop_penalty(loop_pen, loop_mode=loop_mode)
        if loop_mode:
            prompt_en, prompt_zh = _append_loop_mode_phrasing(
                prompt_en, prompt_zh, compiled_lyrics, lock_plan=lock_plan
            )
            active_caption = prompt_zh if prompt_lang == "zh-CN" else prompt_en

    engine_options: dict[str, Any] = {
        "caption": active_caption,
        "lyrics": compiled_lyrics,
        "duration": duration,
        "bpm": bpm,
        "keyscale": keyscale,
        "timesignature": timesignature,
        "seed": seed,
        "language": None if instrumental else language,
        "abc": abc,
        "sampler": sampler,
        "steps": steps,
    }
    if lock_plan and active_caption:
        engine_options["plan_caption"] = active_caption
        engine_options["plan_caption_prompt"] = True
    if music_temp not in (None, "") or loop_pen not in (None, ""):
        mt = max(0.05, min(2.0, float(music_temp if music_temp not in (None, "") else 1.0)))
        default_lp = DEFAULT_SFX_LOOP_PENALTY if is_sfx else DEFAULT_MUSIC_LOOP_PENALTY
        lp = max(1.0, min(2.0, float(loop_pen if loop_pen not in (None, "") else default_lp)))
        engine_options["sampling"] = {
            "music": {"temperature": round(mt, 2), "penalty": round(lp, 2), "window": 50},
            "plan": {"temperature": round(max(0.5, min(1.4, mt)), 2)},
        }
    if cfg_scale not in (None, "") and float(cfg_scale) > 1.0:
        engine_options["cfg_scale"] = round(max(1.0, min(20.0, float(cfg_scale))), 2)
    if not is_sfx and str(comp.get("score") or "").strip():
        engine_options["score"] = str(comp["score"]).strip()
        engine_options["abc"] = True
        if comp.get("scoreSemitones"):
            engine_options["score_semitones"] = int(comp["scoreSemitones"])
        if comp.get("scoreOctaves"):
            engine_options["score_octaves"] = int(comp["scoreOctaves"])

    structure_health = analyze_structure_duration_fit(comp)
    arrangement_arc: dict[str, Any] = {
        "en": arc_sentence_en,
        "zh-CN": arc_sentence_zh,
        "active": arc_sentence_zh if prompt_lang == "zh-CN" else arc_sentence_en,
        "stage_count": accepted_stage_count,
    }
    purity_profile = str(comp.get("purity_profile") or comp.get("purityProfile") or "").strip()
    out_mod: dict[str, Any] = {
        "prompt_en": prompt_en,
        "prompt_zh": prompt_zh,
        "active_prompt": active_caption,
        "prompt_lang": prompt_lang,
        "compiled_lyrics": "" if is_sfx else compiled_lyrics,
        "warnings": warnings,
        "structure_health": structure_health,
        "arrangement_arc": arrangement_arc,
        "engine_options": engine_options,
    }
    if purity_profile:
        out_mod["purity_profile"] = purity_profile
    return out_mod


def load_preset_audio_manifest() -> dict[str, dict[str, Any]]:
    """Load the compact 63-preset SHA-256 audition manifest (used for online-first on-demand caching)."""
    import json
    from pathlib import Path

    manifest_path = Path(__file__).resolve().parent / "preset_audio_manifest.json"
    if not manifest_path.is_file():
        return {}
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


PRESET_AUDIO_MANIFEST: dict[str, dict[str, Any]] = load_preset_audio_manifest()


def get_musician_catalog(
    samples_dirs: list[Any] | None = None,
    cache_audio_dir: Any | None = None,
) -> dict[str, Any]:
    """Return all presets (with precompiled en/zh prompts), categories, mood colors, ensemble kits, palettes, and local/online audio metadata."""
    import json
    from pathlib import Path

    qa_by_id: dict[str, dict[str, Any]] = {}
    search_dirs: list[Path] = []
    seen_dirs: set[Path] = set()

    def _add_search_dir(raw_dir: Any) -> None:
        if not raw_dir:
            return
        p = Path(raw_dir)
        if not p.is_dir():
            return
        rp = p.resolve()
        if rp in seen_dirs:
            return
        seen_dirs.add(rp)
        search_dirs.append(rp)
        qa_json = rp / "qa_results.json"
        if qa_json.is_file():
            try:
                data = json.loads(qa_json.read_text(encoding="utf-8"))
                for rec in data.get("presets", []):
                    if isinstance(rec, dict) and rec.get("id"):
                        qa_by_id.setdefault(rec["id"], rec)
            except Exception:
                pass

    for d in samples_dirs or []:
        _add_search_dir(d)
    # Dev/CLI fallback when caller did not specify explicit sample dirs
    if samples_dirs is None:
        repo_showcase_audio = Path(__file__).resolve().parents[2] / "examples" / "showcase" / "audio"
        _add_search_dir(repo_showcase_audio)

    cache_dir_path = Path(cache_audio_dir).resolve() if cache_audio_dir and Path(cache_audio_dir).is_dir() else None

    def _resolve_sample_path(audio_meta: dict[str, Any] | None, stems_candidates: list[str]) -> str | None:
        # 1. Online-downloaded SHA-256 cache (~/.tape-deck/music-library/audio/<sha256>.mp3)
        if cache_dir_path and isinstance(audio_meta, dict):
            digest = str(audio_meta.get("sha256") or "")
            ext = str(audio_meta.get("format") or "mp3").lower()
            try:
                size = int(audio_meta.get("size") or 0)
            except (TypeError, ValueError):
                size = 0
            if re.fullmatch(r"[0-9a-f]{64}", digest) and ext in ("mp3", "flac", "wav") and size > 0:
                cached = (cache_dir_path / f"{digest}.{ext}").resolve()
                if cached.is_relative_to(cache_dir_path) and cached.is_file() and cached.stat().st_size == size:
                    return str(cached)

        # 2. Local sample directories (user outputs/musician_samples or dev showcase audio)
        expanded_stems: list[str] = []
        for s in stems_candidates:
            if not s or "/" in s or "\\" in s or ".." in s:
                continue
            if s not in expanded_stems:
                expanded_stems.append(s)
            if "-" in s:
                alt = s.replace("-", "_", 1)
                if alt not in expanded_stems:
                    expanded_stems.append(alt)
        for d in search_dirs:
            for stem in expanded_stems:
                for ext in ("mp3", "wav", "flac"):
                    cand = (d / f"{stem}.{ext}").resolve()
                    if cand.is_relative_to(d) and cand.is_file() and cand.stat().st_size > 1024:
                        return str(cand)
        return None

    presets_out: list[dict[str, Any]] = []
    for raw in MUSICIAN_PRESETS:
        item = deepcopy(raw)
        compiled = compile_musician_recipe(item, prompt_lang="en")
        item["compiled"] = {
            "prompt_en": compiled["prompt_en"],
            "prompt_zh": compiled["prompt_zh"],
            "compiled_lyrics": compiled["compiled_lyrics"],
        }
        pid = str(item["id"])
        audio_meta = PRESET_AUDIO_MANIFEST.get(pid)
        item["sample_audio"] = dict(audio_meta) if isinstance(audio_meta, dict) else None
        sample_path = _resolve_sample_path(audio_meta, [pid])
        item["sample_audio_path"] = sample_path
        item["sample_audio_ready"] = sample_path is not None

        if isinstance(item.get("variants"), list):
            for v in item["variants"]:
                if not isinstance(v, dict):
                    continue
                vid = str(v.get("id") or "")
                if v.get("is_default") or vid == "default":
                    v["compiled"] = dict(item["compiled"])
                else:
                    resolved_v = resolve_preset_variant(raw, vid)
                    compiled_v = compile_musician_recipe(resolved_v, prompt_lang="en")
                    v["compiled"] = {
                        "prompt_en": compiled_v["prompt_en"],
                        "prompt_zh": compiled_v["prompt_zh"],
                        "compiled_lyrics": compiled_v["compiled_lyrics"],
                    }
                v_audio_key = str(v.get("audio_key") or (pid if v.get("is_default") else f"{pid}@{vid}"))
                v_audio_meta = PRESET_AUDIO_MANIFEST.get(v_audio_key)
                v["sample_audio"] = dict(v_audio_meta) if isinstance(v_audio_meta, dict) else None
                v_stems = [v_audio_key]
                if v.get("legacy_preset_id"):
                    v_stems.append(str(v["legacy_preset_id"]))
                if v.get("is_default"):
                    v_stems.append(pid)
                v_path = _resolve_sample_path(v_audio_meta, v_stems)
                v["sample_audio_path"] = v_path
                v["sample_audio_ready"] = v_path is not None

        qa_rec = qa_by_id.get(item["id"])
        if qa_rec:
            item["qa_score"] = qa_rec.get("total_score")
            item["qa_grade"] = qa_rec.get("grade")
        else:
            item["qa_score"] = None
            item["qa_grade"] = None
        presets_out.append(item)
    return {
        "count": len(presets_out),
        "preset_aliases": {
            old_id: {"preset_id": pid, "variant_id": vid}
            for old_id, (pid, vid) in PRESET_ID_ALIASES.items()
        },
        "categories": MUSICIAN_CATEGORIES,
        "mood_colors": MOOD_COLORS,
        "ensembles": ENSEMBLE_KITS,
        "families": INSTRUMENT_FAMILIES,
        "blueprints": STRUCTURE_BLUEPRINTS,
        "draft_lyrics_templates": DRAFT_LYRICS_TEMPLATES,
        "starter_combos": STARTER_COMBOS,
        "macros": VARIATION_MACROS,
        "palettes": MUSICIAN_PALETTES,
        "presets": presets_out,
    }
