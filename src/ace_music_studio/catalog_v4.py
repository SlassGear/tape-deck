"""V4 Catalog Expansion: 8 Form Blueprints, 7 Sound Families, 82+ Blocks, 48 Presets (36 Full-Form Music + 12 Game/Film SFX), Starter Combos & Structure-Duration Health Guard."""

from __future__ import annotations

from typing import Any

INSTRUMENT_FAMILIES: list[dict[str, Any]] = [
    {"id": "retro-chip", "icon": "gamepad", "accent": "#22c55e", "name": {"zh-CN": "复古芯片", "en": "Retro Chip"}},
    {"id": "orchestral", "icon": "crown", "accent": "#6366f1", "name": {"zh-CN": "管弦交响", "en": "Orchestral"}},
    {"id": "band-pop", "icon": "guitar", "accent": "#f43f5e", "name": {"zh-CN": "流行摇滚", "en": "Pop & Rock"}},
    {"id": "jazz-acoustic", "icon": "coffee", "accent": "#14b8a6", "name": {"zh-CN": "爵士原声", "en": "Jazz & Acoustic"}},
    {"id": "guofeng-world", "icon": "flower", "accent": "#ef4444", "name": {"zh-CN": "国风民乐", "en": "Guofeng & World"}},
    {"id": "synth-edm", "icon": "zap", "accent": "#a855f7", "name": {"zh-CN": "合成电子", "en": "Synth & EDM"}},
    {"id": "sfx-foley", "icon": "flame", "accent": "#f97316", "name": {"zh-CN": "游戏影视音效", "en": "SFX & Foley"}},
]

SFX_CATEGORY: dict[str, Any] = {
    "key": "sfx-game-film",
    "icon": "zap",
    "daw_badge": "SFX-FOLEY",
    "default_ensemble": "sfx-foley-rack",
    "name": {"zh-CN": "游戏与影视音效 SFX", "en": "Game & Film SFX"},
    "subtitle": {"zh-CN": "1.5–6s 超短音效 · UI/打击/魔法/预告片重击/Riser", "en": "1.5–6s Short SFX · UI / Combat / Magic / Trailer Hits"},
    "accent": "#f97316",
}

SFX_ENSEMBLE_KIT: dict[str, Any] = {
    "id": "sfx-foley-rack",
    "icon": "zap",
    "accent": "#f97316",
    "name": {"zh-CN": "游戏与影视 SFX 拟音机架", "en": "Game & Film SFX Foley Rack"},
    "desc": {
        "zh-CN": "专为 1.5–8 秒单次触发、战斗打击、UI 反馈、魔法施法与影视预告片转场设计的音效层机架",
        "en": "Dedicated sound-design rack for 1.5–8s game UI chimes, combat foley, magic casts, trailer hits & risers",
    },
    "channel_labels": {
        "lead": {"zh-CN": "LAYER 1 · 核心发声体", "en": "LAYER 1 · CORE TRANSIENT"},
        "harmony": {"zh-CN": "LAYER 2 · 共鸣与泛音", "en": "LAYER 2 · RESONANCE BODY"},
        "bass": {"zh-CN": "LAYER 3 · 超低频冲击", "en": "LAYER 3 · SUB IMPACT"},
        "rhythm": {"zh-CN": "LAYER 4 · 触发包络", "en": "LAYER 4 · TRIGGER SHAPE"},
        "texture": {"zh-CN": "LAYER 5 · 尾音与空气", "en": "LAYER 5 · TAIL & AIR"},
    },
    "kit_instruments": {
        "lead": ["sharp metallic steel blade impact transient"],
        "harmony": ["sparkling crystalline arcane chime burst"],
        "bass": ["massive cinematic sub-bass impact boom"],
        "rhythm": ["single isolated one-shot SFX trigger, no rhythm loop"],
        "texture": ["ascending filtered noise tension riser whoosh"],
    },
    "recommended_mixing": [
        "dry close-mic game-ready foley recording",
        "zero music melody, pure sound effect design",
        "crisp punchy modern transient snap",
    ],
}

# 8 Curated Musical Form Blueprints (duration <-> structure synchronized)
STRUCTURE_BLUEPRINTS: list[dict[str, Any]] = [
    {
        "id": "sfx-oneshot",
        "mode": "sfx",
        "icon": "zap",
        "accent": "#f97316",
        "name": {"zh-CN": "单次触发音效 (One-Shot)", "en": "One-Shot Game SFX"},
        "summary": {"zh-CN": "UI 点击 / 刀剑格挡 / 重击 / 拾取提示音", "en": "UI clicks, sword clashes, impacts, coin pickups"},
        "recommended_duration": 2.5,
        "min_duration": 1.0,
        "max_duration": 4.5,
        "stages": [
            {"tag": "SFX Impact", "cue": "single crisp one-shot sound effect burst with clean decay, no rhythm loop", "lyrics": ""},
        ],
    },
    {
        "id": "sfx-transition",
        "mode": "sfx",
        "icon": "wind",
        "accent": "#fb923c",
        "name": {"zh-CN": "推进/转场音效 (Riser + Hit)", "en": "Film Riser & Transition"},
        "summary": {"zh-CN": "悬疑推升 Riser / 传送门充能 / 预告片重击", "en": "Tension risers, portal power-ups, trailer braam hits"},
        "recommended_duration": 5.0,
        "min_duration": 3.5,
        "max_duration": 10.0,
        "stages": [
            {"tag": "Build Riser", "cue": "swelling filtered tension riser building energy smoothly", "lyrics": ""},
            {"tag": "Peak Impact", "cue": "dramatic transient hit with resonant tail cutoff", "lyrics": ""},
        ],
    },
    {
        "id": "short-clip",
        "mode": "instrumental",
        "icon": "timer",
        "accent": "#38bdf8",
        "name": {"zh-CN": "短片/快速试听 (30–45s)", "en": "Short Clip / Sketch (30–45s)"},
        "summary": {"zh-CN": "短视频配乐、音色快速试听、单窗极速生成", "en": "Short video cue or fast single-window timbre audition"},
        "recommended_duration": 35,
        "min_duration": 15,
        "max_duration": 50,
        "stages": [
            {"tag": "Intro", "cue": "focused hook opening", "lyrics": ""},
            {"tag": "Theme A", "cue": "main melody with core rhythm", "lyrics": ""},
            {"tag": "Climax", "cue": "fuller layered lift", "lyrics": ""},
            {"tag": "Outro", "cue": "clean resolving cadence", "lyrics": ""},
        ],
    },
    {
        "id": "game-bgm-loop",
        "mode": "instrumental",
        "icon": "gamepad",
        "accent": "#22c55e",
        "name": {"zh-CN": "游戏完整循环 BGM (60–90s)", "en": "Full Game BGM Loop (60–90s)"},
        "summary": {"zh-CN": "A/B 双主题 + 中段转调桥段 + 饱满回归循环", "en": "A/B dual themes + modulating bridge + full return loop"},
        "recommended_duration": 75,
        "min_duration": 50,
        "max_duration": 105,
        "stages": [
            {"tag": "Intro", "cue": "signature motif pickup establishing tempo and world tone", "lyrics": ""},
            {"tag": "Theme A", "cue": "catchy primary melody with tight rhythm pocket", "lyrics": ""},
            {"tag": "Theme B", "cue": "contrasting secondary countermelody and harmonic shift", "lyrics": ""},
            {"tag": "Bridge", "cue": "brief stripped-back variation or dramatic key tension", "lyrics": ""},
            {"tag": "Theme A Reprise", "cue": "full energy layered return of main theme with extra sparkle", "lyrics": ""},
            {"tag": "Outro", "cue": "clean turnaround cadence ready for seamless loop", "lyrics": ""},
        ],
    },
    {
        "id": "modern-pop-full",
        "mode": "vocal",
        "icon": "mic",
        "accent": "#f43f5e",
        "name": {"zh-CN": "现代流行双副歌 + Bridge (120–150s)", "en": "Modern Pop · 2× Chorus + Bridge (120–150s)"},
        "summary": {"zh-CN": "标准电台歌曲结构：双主歌、双导歌、三次副歌与情绪转折 Bridge", "en": "Full radio song form: V1, Pre, Ch1, V2, Pre, Ch2, Bridge, Final Ch, Outro"},
        "recommended_duration": 135,
        "min_duration": 100,
        "max_duration": 195,
        "stages": [
            {"tag": "Intro", "cue": "atmospheric instrumental hook setting mood", "lyrics": ""},
            {"tag": "Verse 1", "cue": "intimate lead vocal with light rhythmic backing", "lyrics": ""},
            {"tag": "Pre-Chorus", "cue": "rising harmonic tension and building percussion", "lyrics": ""},
            {"tag": "Chorus 1", "cue": "bright full-band emotional hook with stacked harmonies", "lyrics": ""},
            {"tag": "Verse 2", "cue": "groovier second verse with added counter-melody", "lyrics": ""},
            {"tag": "Pre-Chorus", "cue": "lifted pre-chorus snare fill into peak", "lyrics": ""},
            {"tag": "Chorus 2", "cue": "wider high-energy chorus with punchy rhythm", "lyrics": ""},
            {"tag": "Bridge", "cue": "stripped-back harmonic twist and emotional shift before final lift", "lyrics": ""},
            {"tag": "Final Chorus", "cue": "soaring climactic final chorus with ad-libs and full arrangement", "lyrics": ""},
            {"tag": "Outro", "cue": "gentle instrumental fade and lingering final chord", "lyrics": ""},
        ],
    },
    {
        "id": "rock-anime-op",
        "mode": "instrumental",
        "icon": "flame",
        "accent": "#ef4444",
        "name": {"zh-CN": "燃向摇滚 / 动漫 OP (90–120s)", "en": "Anime Rock / Band OP (90–120s)"},
        "summary": {"zh-CN": "开篇炸裂 Hook + 主副歌 + 吉他 Solo + 桥段 + 终极副歌", "en": "Explosive intro hook + V1/Pre/Ch1 + Guitar Solo + Bridge + Final Chorus"},
        "recommended_duration": 105,
        "min_duration": 80,
        "max_duration": 150,
        "stages": [
            {"tag": "Intro Hook", "cue": "explosive high-energy guitar and drum pickup", "lyrics": ""},
            {"tag": "Verse 1", "cue": "tight driving rhythm pocket leaving room for lead", "lyrics": ""},
            {"tag": "Pre-Chorus", "cue": "ascending chord lift with snare build-up", "lyrics": ""},
            {"tag": "Chorus 1", "cue": "anthemic soaring full-band chorus", "lyrics": ""},
            {"tag": "Guitar Solo", "cue": "expressive melodic instrumental solo spotlight", "lyrics": ""},
            {"tag": "Bridge", "cue": "half-time emotional breakdown swelling back up", "lyrics": ""},
            {"tag": "Final Chorus", "cue": "maximum energy anthemic finale with crash cymbals", "lyrics": ""},
            {"tag": "Outro", "cue": "tight punchy band ring-out ending", "lyrics": ""},
        ],
    },
    {
        "id": "cinematic-epic",
        "mode": "instrumental",
        "icon": "crown",
        "accent": "#6366f1",
        "name": {"zh-CN": "史诗管弦交响弧线 (105–180s)", "en": "Cinematic Symphonic Arc (105–180s)"},
        "summary": {"zh-CN": "稀疏序幕 → 动机呈示 → 发展推进 → 静谧休止 → 宏大全奏高潮 → 尾声", "en": "Sparse Intro -> Motif -> Development -> Quiet Breakdown -> Grand Climax -> Coda"},
        "recommended_duration": 120,
        "min_duration": 85,
        "max_duration": 210,
        "stages": [
            {"tag": "Atmospheric Intro", "cue": "sparse intimate opening establishing mysterious space", "lyrics": ""},
            {"tag": "Motif A", "cue": "clear noble lead motif with warm sustained low harmony", "lyrics": ""},
            {"tag": "Development", "cue": "swelling orchestral layers with rhythmic ostinato momentum", "lyrics": ""},
            {"tag": "Quiet Breakdown", "cue": "sudden tender solo reflection before the storm", "lyrics": ""},
            {"tag": "Grand Climax", "cue": "full-orchestra fortissimo brass fanfare, soaring strings, booming percussion", "lyrics": ""},
            {"tag": "Coda", "cue": "reverent receding resonance into concert hall decay", "lyrics": ""},
        ],
    },
    {
        "id": "edm-club-arc",
        "mode": "instrumental",
        "icon": "activity",
        "accent": "#2563eb",
        "name": {"zh-CN": "电子舞曲双 Drop 架构 (105–150s)", "en": "Electronic Dual-Drop Club Arc (105–150s)"},
        "summary": {"zh-CN": "律动铺垫 → Build-Up 1 → Drop 1 → 氛围桥段 → Build-Up 2 → 终极 Drop", "en": "Groove Intro -> Build 1 -> Drop 1 -> Breakdown Bridge -> Build 2 -> Final Drop -> Outro"},
        "recommended_duration": 120,
        "min_duration": 85,
        "max_duration": 180,
        "stages": [
            {"tag": "Intro Beat", "cue": "filtered groove kick and pulsing sub-bass foundation", "lyrics": ""},
            {"tag": "Build-Up 1", "cue": "sweeping low-pass filter opening with snare roll tension", "lyrics": ""},
            {"tag": "Drop 1", "cue": "punchy sidechained bassline and bright synth hook drop", "lyrics": ""},
            {"tag": "Breakdown Bridge", "cue": "drumless lush ambient pad interlude with emotive melody", "lyrics": ""},
            {"tag": "Build-Up 2", "cue": "intense rising synth arpeggio and white-noise swell", "lyrics": ""},
            {"tag": "Final Drop", "cue": "full-spectrum euphoric peak drop with layered lead", "lyrics": ""},
            {"tag": "Outro", "cue": "gradual filter-down club DJ mix-out tail", "lyrics": ""},
        ],
    },
]

BLUEPRINT_BY_ID: dict[str, dict[str, Any]] = {b["id"]: b for b in STRUCTURE_BLUEPRINTS}

# 8 Starter Combos (1-click curated cross-genre & workflow recipes)
STARTER_COMBOS: list[dict[str, Any]] = [
    {
        "id": "combo-8bit-symphony",
        "icon": "swords",
        "accent": "#22c55e",
        "name": {"zh-CN": "红白机 8-Bit × 交响史诗跨界", "en": "8-Bit Chip × Epic Symphony Mashup"},
        "summary": {"zh-CN": "90s 游戏最终章：芯片方波与交响圆号弦乐融合", "en": "90s JRPG finale fusing NES square waves with symphony brass & strings"},
        "base_preset_id": "01-8bit-virtuoso",
        "mashup_preset_id": "13-orchestra-epic-symphony",
        "blueprint_id": "game-bgm-loop",
        "duration": 90,
    },
    {
        "id": "combo-guofeng-lofi",
        "icon": "cloud-rain",
        "accent": "#ef4444",
        "name": {"zh-CN": "江南古筝竹笛 × 雨夜 Lo-Fi", "en": "Chinese Guzheng × Tokyo Rain Lo-Fi"},
        "summary": {"zh-CN": "90s 新国风松弛节拍：古筝泛音叠黑胶雨声 Boom-Bap", "en": "90s chill guofeng fusion blending guzheng & dizi with rainy lo-fi beats"},
        "base_preset_id": "31-guofeng-classic-ensemble",
        "mashup_preset_id": "08-lofi-tokyo-rain",
        "blueprint_id": "game-bgm-loop",
        "duration": 90,
    },
    {
        "id": "combo-modern-zh-vocal",
        "icon": "mic",
        "accent": "#f43f5e",
        "name": {"zh-CN": "135s 完整中文双副歌 + Bridge 流行歌", "en": "135s Full Mandarin Pop (2× Chorus + Bridge)"},
        "summary": {"zh-CN": "一键载入完整 10 段结构与国风流行中文歌词", "en": "Full 10-stage modern song form with Mandarin dual-chorus + bridge lyrics"},
        "base_preset_id": "21-guofeng-vocal-zh",
        "mashup_preset_id": None,
        "blueprint_id": "modern-pop-full",
        "duration": 135,
    },
    {
        "id": "combo-modern-en-vocal",
        "icon": "radio",
        "accent": "#ec4899",
        "name": {"zh-CN": "135s 完整英文双副歌 Synth-Pop", "en": "135s Full English Synth-Pop (2× Chorus + Bridge)"},
        "summary": {"zh-CN": "完整电台级 10 段结构与英文霓虹人声歌词", "en": "Radio-ready 10-stage English synth-pop with full bridge & final chorus"},
        "base_preset_id": "20-synthpop-vocal-en",
        "mashup_preset_id": None,
        "blueprint_id": "modern-pop-full",
        "duration": 135,
    },
    {
        "id": "combo-cyber-anime-rock",
        "icon": "flame",
        "accent": "#a855f7",
        "name": {"zh-CN": "105s 赛博霓虹 × 动漫燃向摇滚", "en": "105s Cyberpunk × Anime Rock OP"},
        "summary": {"zh-CN": "带电吉他 Solo 与半速桥段的高燃 OP 编曲", "en": "High-octane anime rock OP with synth arps, guitar solo & bridge"},
        "base_preset_id": "23-anime-pop-punk",
        "mashup_preset_id": "34-cyberpunk-synthwave",
        "blueprint_id": "rock-anime-op",
        "duration": 105,
    },
    {
        "id": "combo-trailer-hit-kit",
        "icon": "zap",
        "accent": "#f97316",
        "name": {"zh-CN": "好莱坞预告片重击 SFX (4s)", "en": "Hollywood Trailer Braam Impact (4s SFX)"},
        "summary": {"zh-CN": "一键切入 SFX 模式：超低频重击 + 自动裁剪归一化", "en": "Instant SFX mode: sub-bass trailer boom with DSP trim & -1 dBFS norm"},
        "base_preset_id": "46-sfx-cinema-boom-braam",
        "mashup_preset_id": None,
        "blueprint_id": "sfx-transition",
        "duration": 4.0,
    },
    {
        "id": "combo-rpg-combat-sfx",
        "icon": "swords",
        "accent": "#fb923c",
        "name": {"zh-CN": "动作游戏冷兵器格挡 SFX (2s)", "en": "Action RPG Sword Parry SFX (2s)"},
        "summary": {"zh-CN": "一键切入 SFX 模式：干爽近场金属刀剑碰撞 + ×4 变体连抽", "en": "Dry close-mic steel clash SFX ready for Unity/Unreal/Godot"},
        "base_preset_id": "40-sfx-sword-blade-clash",
        "mashup_preset_id": None,
        "blueprint_id": "sfx-oneshot",
        "duration": 2.0,
    },
    {
        "id": "combo-magic-spell-sfx",
        "icon": "sparkles",
        "accent": "#38bdf8",
        "name": {"zh-CN": "奇幻 RPG 奥术施法 SFX (3.5s)", "en": "Fantasy RPG Arcane Spell SFX (3.5s)"},
        "summary": {"zh-CN": "水晶风铃闪耀 + 空灵魔法释放短音效", "en": "Crystalline arcane chime shimmer & ethereal spell release cue"},
        "base_preset_id": "43-sfx-magic-spell-cast",
        "mashup_preset_id": None,
        "blueprint_id": "sfx-oneshot",
        "duration": 3.5,
    },
]

# 25+ Additional Instruments & SFX Foley Sound Sources (bringing total palette instruments to 82+)
EXTRA_PALETTE_INSTRUMENTS: dict[str, list[dict[str, Any]]] = {
    "lead": [
        {"en": "expressive concert oboe solo", "zh-CN": "深情音乐会双簧管独奏", "ensembles": ["symphony-orchestra"], "family": "orchestral"},
        {"en": "warm singing solo cello melody", "zh-CN": "醇厚歌唱性独奏大提琴", "ensembles": ["symphony-orchestra"], "family": "orchestral"},
        {"en": "bright synth-pop brass stab hook", "zh-CN": "明亮合成流行铜管主钩", "ensembles": ["pop-rock-band", "analog-synth-rig"], "family": "band-pop"},
        {"en": "Chinese pipa rapid tremolo lead", "zh-CN": "清脆琵琶轮指主奏", "ensembles": ["guofeng-folk-ensemble"], "family": "guofeng-world"},
        {"en": "Game Boy DMG crisp duty-cycle lead", "zh-CN": "Game Boy 掌机清脆脉冲波主奏", "ensembles": ["nes-2a03-chip"], "family": "retro-chip"},
        {"en": "sharp metallic steel blade impact transient", "zh-CN": "锐利冷兵器钢刃撞击起音", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
        {"en": "crisp glassy holographic UI ping chime", "zh-CN": "清透玻璃质感科幻 UI 提示音", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
        {"en": "retro 8-bit coin & level-up arpeggio stinger", "zh-CN": "8-Bit 金币/升级极速琶音提示音", "ensembles": ["sfx-foley-rack", "nes-2a03-chip"], "family": "sfx-foley"},
        {"en": "high-energy sci-fi laser plasma zap burst", "zh-CN": "高能科幻激光/等离子发射瞬态", "ensembles": ["sfx-foley-rack", "analog-synth-rig"], "family": "sfx-foley"},
    ],
    "harmony": [
        {"en": "concert harp sweeping glissando arpeggios", "zh-CN": "交响竖琴华丽滑音琶音", "ensembles": ["symphony-orchestra", "snes-16bit-rpg"], "family": "orchestral"},
        {"en": "warm gospel Hammond B3 organ swells", "zh-CN": "温暖福音 Hammond B3 管风琴渐强", "ensembles": ["pop-rock-band", "jazz-acoustic-salon"], "family": "band-pop"},
        {"en": "sparkling crystalline arcane chime burst", "zh-CN": "璀璨水晶奥术魔法闪耀和声", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
        {"en": "dark cinematic brass braam resonance body", "zh-CN": "暗黑电影铜管 Braam 共鸣主体", "ensembles": ["sfx-foley-rack", "symphony-orchestra"], "family": "sfx-foley"},
        {"en": "metallic ringing sword overtone sustain", "zh-CN": "金属刀剑高频共振泛音尾韵", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
    ],
    "bass": [
        {"en": "reese distorted cyber sub-bass growl", "zh-CN": "赛博失真 Reese 超低频咆哮", "ensembles": ["analog-synth-rig", "sfx-foley-rack"], "family": "synth-edm"},
        {"en": "massive cinematic sub-bass impact boom", "zh-CN": "好莱坞级超低频重击冲击波", "ensembles": ["sfx-foley-rack", "symphony-orchestra"], "family": "sfx-foley"},
        {"en": "deep visceral body punch low-end thud", "zh-CN": "沉重拳脚/钝器打击低频闷响", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
    ],
    "rhythm": [
        {"en": "half-time dramatic orchestral snare & cymbal swell", "zh-CN": "半速史诗军鼓与吊镲推升", "ensembles": ["symphony-orchestra", "pop-rock-band"], "family": "orchestral"},
        {"en": "single isolated one-shot SFX trigger, no rhythm loop", "zh-CN": "单次触发 SFX（无节拍循环）", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
        {"en": "explosive shockwave blast burst with debris scatter", "zh-CN": "剧烈爆炸冲击波与碎屑飞溅", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
        {"en": "sharp aerodynamic whoosh sweep transient", "zh-CN": "高速破风 Whoosh 转场扫频", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
    ],
    "texture": [
        {"en": "ethereal wordless choir harmonic halo", "zh-CN": "空灵无词人声合唱光晕", "ensembles": ["symphony-orchestra", "analog-synth-rig"], "family": "orchestral"},
        {"en": "ascending filtered noise tension riser whoosh", "zh-CN": "悬疑滤波白噪推升 Riser 气浪", "ensembles": ["sfx-foley-rack", "analog-synth-rig"], "family": "sfx-foley"},
        {"en": "crackling electric plasma arc & portal hum", "zh-CN": "噼啪电弧能量与传送门充能嗡鸣", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
        {"en": "distant thunder rumble & heavy raindrop ambience", "zh-CN": "远雷轰鸣与大雨环境拟音", "ensembles": ["sfx-foley-rack", "lofi-tape-rig"], "family": "sfx-foley"},
    ],
}

EXTRA_PALETTE_MIXING: list[dict[str, Any]] = [
    {"en": "dry close-mic game-ready foley recording", "zh-CN": "近场干声游戏引擎直用拟音（无多余混响）", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
    {"en": "zero music melody, pure sound effect design", "zh-CN": "纯音效声学设计（剥离歌曲旋律与鼓点）", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
    {"en": "ultra-fast sharp attack transient with clean tail decay", "zh-CN": "极速锐利起音瞬态 + 干净自然尾音衰减", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
    {"en": "cinematic IMAX sub-bass weight and dark hall tail", "zh-CN": "IMAX 级电影超低频厚度与暗黑大厅尾音", "ensembles": ["sfx-foley-rack", "symphony-orchestra"], "family": "sfx-foley"},
    {"en": "high-definition metallic upper-harmonic clarity", "zh-CN": "高清金属高频泛音锐度增强", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
    {"en": "modern radio-ready vocal clarity & wide chorus stereo lift", "zh-CN": "现代电台级人声通透度与副歌立体声展宽", "ensembles": ["pop-rock-band"], "family": "band-pop"},
]

_ENSEMBLE_TO_FAMILY: dict[str, str] = {
    "nes-2a03-chip": "retro-chip",
    "snes-16bit-rpg": "retro-chip",
    "symphony-orchestra": "orchestral",
    "lofi-tape-rig": "jazz-acoustic",
    "pop-rock-band": "band-pop",
    "jazz-acoustic-salon": "jazz-acoustic",
    "guofeng-folk-ensemble": "guofeng-world",
    "analog-synth-rig": "synth-edm",
    "sfx-foley-rack": "sfx-foley",
}

# Full dual-Chorus + Bridge lyrics for upgraded vocal presets
_FULL_EN_SYNTHPOP_SECTIONS: list[dict[str, str]] = [
    {"tag": "Intro", "cue": "shimmering analog Juno synth arpeggio, soft electronic kick", "lyrics": ""},
    {
        "tag": "Verse 1",
        "cue": "expressive intimate lead vocal, warm pulsing bass",
        "lyrics": (
            "City lights are melting into silver rain\n"
            "Every midnight echo softly calls your name\n"
            "Reflections dancing on the avenue tonight\n"
            "Chasing silhouettes beneath the neon light"
        ),
    },
    {
        "tag": "Pre-Chorus",
        "cue": "rising synth pads, building electronic snare",
        "lyrics": (
            "Hold my hand before the skyline fades away\n"
            "We are brighter than the dawn of yesterday"
        ),
    },
    {
        "tag": "Chorus 1",
        "cue": "full-band synth-pop lift, stacked vocal harmonies",
        "lyrics": (
            "Stay with me until the neon fades to gold\n"
            "Dancing on the skyline, never growing old\n"
            "Heartbeats racing in the electric summer night\n"
            "Running with the starlight till the morning light"
        ),
    },
    {
        "tag": "Verse 2",
        "cue": "groovier synth bassline, crisp hi-hat counter-rhythm",
        "lyrics": (
            "Static on the radio begins to clear\n"
            "Every distant dream is suddenly right here\n"
            "Windows down along the glowing coastal road\n"
            "Writing futures in a melody we own"
        ),
    },
    {
        "tag": "Pre-Chorus",
        "cue": "lifted percussion build and bright arpeggio sweep",
        "lyrics": (
            "Hold my hand before the skyline fades away\n"
            "Nothing left to fear when you are here to stay"
        ),
    },
    {
        "tag": "Chorus 2",
        "cue": "wider high-energy chorus with punchy drums",
        "lyrics": (
            "Stay with me until the neon fades to gold\n"
            "Dancing on the skyline, never growing old\n"
            "Heartbeats racing in the electric summer night\n"
            "Running with the starlight till the morning light"
        ),
    },
    {
        "tag": "Bridge",
        "cue": "stripped-back dreamy pad breakdown, intimate falsetto lift",
        "lyrics": (
            "Even if the city sleeps beneath the tide\n"
            "I will keep this burning frequency alive\n"
            "Turn the volume up and watch the shadows break"
        ),
    },
    {
        "tag": "Final Chorus",
        "cue": "soaring climactic final chorus with ad-libs and lush wide synths",
        "lyrics": (
            "Stay with me until the neon fades to gold\n"
            "Dancing on the skyline, never growing old\n"
            "Heartbeats racing in the electric summer night\n"
            "Running with the starlight till the morning light"
        ),
    },
    {"tag": "Outro", "cue": "glittering synth arpeggio fading smoothly into warm reverb", "lyrics": ""},
]

_FULL_ZH_GUOFENG_SECTIONS: list[dict[str, str]] = [
    {"tag": "Intro", "cue": "flowing guzheng arpeggio, airy bamboo dizi flute", "lyrics": ""},
    {
        "tag": "Verse 1",
        "cue": "tender poetic Mandarin vocal with light guzheng accompaniment",
        "lyrics": (
            "青石巷口细雨落江南\n"
            "纸伞微斜映月色如烟\n"
            "长街灯火摇曳旧时船\n"
            "一曲清笛吹散几度寒"
        ),
    },
    {
        "tag": "Pre-Chorus",
        "cue": "swelling erhu counter-melody and warm strings",
        "lyrics": (
            "风起云散谁在渡口盼\n"
            "墨色未干心事寄云端"
        ),
    },
    {
        "tag": "Chorus 1",
        "cue": "soaring emotional vocal with sweeping strings and soft percussion",
        "lyrics": (
            "长风万里吹不散流年\n"
            "一纸墨香寄语到天边\n"
            "纵然山水相隔千万重\n"
            "月明之时仍在旧窗前"
        ),
    },
    {
        "tag": "Verse 2",
        "cue": "delicate guzheng and pipa rhythmic interplay",
        "lyrics": (
            "画桥柳岸霜雪染衣衫\n"
            "孤灯照影提笔写平安\n"
            "茶烟袅袅浮生半日闲\n"
            "梦里重逢仍是少年颜"
        ),
    },
    {
        "tag": "Pre-Chorus",
        "cue": "bamboo flute soaring fill leading into second climax",
        "lyrics": (
            "潮来潮往岁月未曾慢\n"
            "唯有此心如初不曾换"
        ),
    },
    {
        "tag": "Chorus 2",
        "cue": "fuller layered strings, erhu harmony and resonant drums",
        "lyrics": (
            "长风万里吹不散流年\n"
            "一纸墨香寄语到天边\n"
            "纵然山水相隔千万重\n"
            "月明之时仍在旧窗前"
        ),
    },
    {
        "tag": "Bridge",
        "cue": "intimate stripped-back solo guzheng and whispered vocal turn",
        "lyrics": (
            "若问归期何处听雨声\n"
            "灯火阑珊处为你留一盏"
        ),
    },
    {
        "tag": "Final Chorus",
        "cue": "grand cinematic guofeng climax with full strings and soaring vocal",
        "lyrics": (
            "长风万里吹不散流年\n"
            "一纸墨香寄语到天边\n"
            "纵然山水相隔千万重\n"
            "月明之时仍在旧窗前"
        ),
    },
    {"tag": "Outro", "cue": "solitary bamboo flute and lingering guzheng harmonic fade", "lyrics": ""},
]


def _sfx_preset(
    pid: str,
    name_zh: str,
    name_en: str,
    summary_zh: str,
    summary_en: str,
    icon: str,
    accent: str,
    sfx_profile: str,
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
    *,
    duration: float,
    seed: int,
    stages: list[dict[str, str]],
) -> dict[str, Any]:
    return {
        "id": pid,
        "category": "sfx-game-film",
        "creation_mode": "sfx",
        "sfx_profile": sfx_profile,
        "icon": icon,
        "ensemble_id": "sfx-foley-rack",
        "mode_flavor": "ionian",
        "motif": {"en": "single isolated sound design cue", "zh-CN": "单次触发声学音效设计"},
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
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": None,
        "keyscale": "",
        "timesignature": 4,
        "duration": duration,
        "seed": seed,
        "abc": False,
        "lock_plan_caption": True,
        "sections": stages,
        "expected_profile": {
            "energy": "high",
            "percussive": True,
            "stereo_wide": True,
            "vocal": False,
            "sfx": True,
        },
    }


# 12 Dedicated Game & Film SFX Presets (37 - 48)
SFX_PRESETS: list[dict[str, Any]] = [
    _sfx_preset(
        "37-sfx-8bit-coin-levelup",
        "8-Bit 金币拾取 / 升级提示音", "8-Bit Coin Pickup & Level-Up SFX",
        "2 秒经典红白机风格升级/吃金币清脆方波琶音提示音，适合像素与独立游戏 UI。",
        "2s crisp NES retro square-wave coin & level-up arpeggio stinger for pixel and indie games.",
        "gamepad", "#22c55e", "ui-chime",
        "复古红白机 8-bit 游戏金币拾取与升级提示音效", "Retro 8-bit NES video game coin pickup and level-up chime sound effect",
        ["retro 8-bit coin & level-up arpeggio stinger"], ["sparkling high chiptune chimes"], [],
        ["single isolated one-shot SFX trigger, no rhythm loop"], [],
        "明快、奖励感、爽快清脆", "bright, rewarding, and crisp",
        "极速上行方波琶音起音后利落收尾", "instant ascending arpeggio burst resolving cleanly",
        "复古像素游戏道具拾取与升级反馈", "classic pixel game item pickup and level-up UI cue",
        ["dry close-mic game-ready foley recording", "ultra-fast sharp attack transient with clean tail decay"],
        duration=2.0, seed=9101,
        stages=[{"tag": "SFX Impact", "cue": "crisp ascending 8-bit level-up chime stinger, clean cutoff", "lyrics": ""}],
    ),
    _sfx_preset(
        "38-sfx-scifi-ui-confirm",
        "科幻全息 UI 确认提示音", "Sci-Fi Holographic UI Confirm Ping",
        "1.5 秒极简玻璃质感科幻界面点击确认音，干爽零拖尾，可直接导入 Unity/Unreal。",
        "1.5s minimalist futuristic glass holographic UI confirm ping, dry and game-engine ready.",
        "zap", "#38bdf8", "ui-chime",
        "科幻全息界面按钮确认提示音效", "Futuristic sci-fi holographic UI button confirm chime sound effect",
        ["crisp glassy holographic UI ping chime"], [], [],
        ["single isolated one-shot SFX trigger, no rhythm loop"], [],
        "精密、清透、现代高科技感", "clean, sleek, high-tech minimalist",
        "极短玻璃清脆起音瞬态后迅速洁净衰减", "ultra-short crisp glassy ping transient with clean decay",
        "未来星舰控制台与科幻菜单点击交互", "sci-fi HUD menu click and confirmation interface",
        ["dry close-mic game-ready foley recording", "zero music melody, pure sound effect design", "ultra-fast sharp attack transient with clean tail decay"],
        duration=1.5, seed=9102,
        stages=[{"tag": "SFX Impact", "cue": "single crisp glassy digital UI confirm ping, zero reverb", "lyrics": ""}],
    ),
    _sfx_preset(
        "39-sfx-rpg-achievement",
        "RPG 成就解锁 / 任务完成短号角", "RPG Achievement & Quest Complete Fanfare",
        "3.5 秒奇幻 RPG 任务达成/稀有宝箱开启的华丽短号角与竖琴闪耀提示音。",
        "3.5s fantasy RPG quest-complete & treasure-unlock brass and crystalline chime fanfare.",
        "crown", "#eab308", "ui-chime",
        "奇幻 RPG 成就解锁与宝箱开启短号角音效", "Fantasy RPG achievement unlocked and treasure fanfare sound cue",
        ["heroic French horn fanfare"], ["sparkling crystalline arcane chime burst"], [],
        ["single isolated one-shot SFX trigger, no rhythm loop"], ["delicate celesta bell droplets"],
        "荣耀、惊喜、成就感满满", "triumphant, sparkling, and rewarding",
        "清脆号角与竖琴点亮瞬间绽放并优雅余韵收尾", "bright heroic flourish blooming into shimmering bell tail",
        "奇幻 RPG 宝箱开启与成就弹窗", "RPG rare loot unlock and quest complete stinger",
        ["ultra-fast sharp attack transient with clean tail decay", "lush studio plate reverb"],
        duration=3.5, seed=9103,
        stages=[{"tag": "SFX Impact", "cue": "short triumphant brass & crystal bell unlock fanfare", "lyrics": ""}],
    ),
    _sfx_preset(
        "40-sfx-sword-blade-clash",
        "冷兵器剑刃交锋 / 格挡音效", "Steel Sword Blade Clash & Parry SFX",
        "2 秒锐利金属钢剑碰撞格挡拟音，包含瞬间破风起音与高频钢刃振鸣衰减。",
        "2s sharp metallic steel sword blade clash and parry foley impact with bright ringing decay.",
        "swords", "#f97316", "blade",
        "锐利冷兵器钢剑交锋碰撞与格挡打击音效", "Sharp metallic steel sword blade clash and parry impact sound effect",
        ["sharp metallic steel blade impact transient"], ["metallic ringing sword overtone sustain"], [],
        ["single isolated one-shot SFX trigger, no rhythm loop"], [],
        "凌厉、金属质感、高强度战斗", "sharp, metallic, intense combat strike",
        "瞬间爆发高频金属撞击随后迅速自然衰减", "instant fierce steel clash transient decaying smoothly into silence",
        "近战动作游戏与古装武侠兵器格挡", "close-range melee combat sword parry foley",
        ["dry close-mic game-ready foley recording", "zero music melody, pure sound effect design", "high-definition metallic upper-harmonic clarity"],
        duration=2.0, seed=9104,
        stages=[{"tag": "SFX Impact", "cue": "single fierce steel sword blade clash and metallic ring decay", "lyrics": ""}],
    ),
    _sfx_preset(
        "41-sfx-heavy-combat-hit",
        "重拳击打 / 钝器命中重音", "Heavy Melee Punch & Body Hit SFX",
        "2 秒拳拳到肉的电影级重击闷响，扎实超低频冲击与皮革破风质感。",
        "2s visceral cinematic body punch and heavy melee hit thud with tight low-end sub punch.",
        "shield", "#ef4444", "impact",
        "电影级重拳击打与钝器命中低频冲击音效", "Heavy visceral cinematic melee punch and blunt impact sound effect",
        ["deep visceral body punch low-end thud"], [], ["massive cinematic sub-bass impact boom"],
        ["single isolated one-shot SFX trigger, no rhythm loop"], [],
        "厚重、力量感、拳拳到肉", "heavy, visceral, impactful force",
        "瞬间厚重低频击打起音后干脆利落收束", "instant punchy low-end hit transient with tight short decay",
        "格斗游戏重击命中与动作片近身搏斗", "fighting game heavy hit and action film combat foley",
        ["dry close-mic game-ready foley recording", "zero music melody, pure sound effect design", "ultra-fast sharp attack transient with clean tail decay"],
        duration=2.0, seed=9105,
        stages=[{"tag": "SFX Impact", "cue": "single heavy visceral body punch thud with tight sub kick", "lyrics": ""}],
    ),
    _sfx_preset(
        "42-sfx-explosion-blast",
        "剧烈爆炸冲击波与碎屑飞溅", "Cinematic Explosion Blast & Debris SFX",
        "4 秒震撼影视与战争游戏爆炸冲击波，包含瞬间爆燃超低音与随后散落的碎屑轰鸣。",
        "4s thunderous cinematic explosion shockwave blast with deep sub punch and scattering debris tail.",
        "flame", "#dc2626", "sub-boom",
        "剧烈爆炸冲击波与碎屑飞溅影视级音效", "Massive cinematic explosion shockwave blast and debris sound effect",
        ["explosive shockwave blast burst with debris scatter"], [], ["massive cinematic sub-bass impact boom"],
        ["single isolated one-shot SFX trigger, no rhythm loop"], ["distant thunder rumble & heavy raindrop ambience"],
        "震撼、毁灭感、压迫力十足", "explosive, earth-shaking, powerful",
        "瞬间剧烈爆燃冲击波随后漫长轰鸣与碎屑散落衰减", "massive initial blast transient roaring into dark debris rumble tail",
        "科幻战争战场与动作大片爆破场景", "action film blast and game artillery explosion foley",
        ["zero music melody, pure sound effect design", "cinematic IMAX sub-bass weight and dark hall tail"],
        duration=4.0, seed=9106,
        stages=[{"tag": "SFX Impact", "cue": "massive fiery explosion blast with roaring sub-bass and debris tail", "lyrics": ""}],
    ),
    _sfx_preset(
        "43-sfx-magic-spell-cast",
        "奇幻 RPG 奥术施法与水晶闪耀", "Fantasy Arcane Magic Spell Cast SFX",
        "3.5 秒奇幻 RPG 魔法释放音效，璀璨水晶风铃能量汇集并空灵绽放。",
        "3.5s fantasy RPG arcane magic spell cast with sparkling crystal shimmer and airy burst.",
        "sparkles", "#a855f7", "magic",
        "奇幻 RPG 奥术魔法施法与水晶星尘闪耀音效", "Fantasy RPG arcane magic spell cast and crystalline shimmer sound effect",
        ["sparkling crystalline arcane chime burst"], ["delicate celesta bell droplets"], [],
        ["single isolated one-shot SFX trigger, no rhythm loop"], ["ascending filtered noise tension riser whoosh"],
        "神秘、绚丽、魔幻空灵", "mystical, sparkling, ethereal, magical",
        "清脆风声汇聚能量随后水晶星尘爆发并柔和消散", "airy swirl gathering into sparkling arcane chime burst and shimmer decay",
        "奇幻 RPG 治疗/奥术技能释放音效", "fantasy game spell casting and enchantment audio cue",
        ["zero music melody, pure sound effect design", "lush studio plate reverb", "ultra-fast sharp attack transient with clean tail decay"],
        duration=3.5, seed=9107,
        stages=[{"tag": "SFX Impact", "cue": "sparkling crystalline arcane magic spell burst with ethereal shimmer tail", "lyrics": ""}],
    ),
    _sfx_preset(
        "44-sfx-laser-plasma-shot",
        "科幻激光 / 等离子武器发射", "Sci-Fi Laser & Plasma Shot SFX",
        "2 秒高能科幻激光与等离子脉冲射击音效，锐利高频下行扫频加电弧尾韵。",
        "2s high-energy sci-fi laser plasma blaster shot with sharp pitch sweep and electric zing.",
        "zap", "#06b6d4", "blade",
        "科幻高能激光与等离子武器发射音效", "High-energy sci-fi laser plasma blaster weapon shot sound effect",
        ["high-energy sci-fi laser plasma zap burst"], [], ["reese distorted cyber sub-bass growl"],
        ["single isolated one-shot SFX trigger, no rhythm loop"], ["crackling electric plasma arc & portal hum"],
        "高能、锐利、未来科幻战斗", "energetic, electric, razor-sharp sci-fi",
        "极速高频脉冲爆发伴随下行扫频与电弧余震", "instant laser discharge zip with crisp electric plasma tail",
        "太空射击与赛博科幻武器开火音效", "sci-fi shooter plasma rifle and laser fire SFX",
        ["dry close-mic game-ready foley recording", "zero music melody, pure sound effect design", "ultra-fast sharp attack transient with clean tail decay"],
        duration=2.0, seed=9108,
        stages=[{"tag": "SFX Impact", "cue": "single crisp sci-fi laser plasma blast shot with electric decay", "lyrics": ""}],
    ),
    _sfx_preset(
        "45-sfx-portal-powerup",
        "时空传送门开启 / 能量充能", "Sci-Fi Portal Open & Energy Charge SFX",
        "4.5 秒由低频嗡鸣逐步充能攀升至能量爆发的传送门/机甲启动音效。",
        "4.5s energy power-up and dimensional portal ignition swelling from low hum to glowing surge.",
        "orbit", "#6366f1", "riser",
        "时空传送门开启与科幻反应堆充能音效", "Dimensional sci-fi portal ignition and energy reactor power-up sound effect",
        ["crackling electric plasma arc & portal hum"], ["sparkling crystalline arcane chime burst"], ["massive cinematic sub-bass impact boom"],
        ["single isolated one-shot SFX trigger, no rhythm loop"], ["ascending filtered noise tension riser whoosh"],
        "恢宏、蓄能、科幻神秘感", "charging, futuristic, awe-inspiring",
        "从低沉反应堆嗡鸣平滑蓄能攀升至耀眼空间展开", "swelling low energy hum rising steadily into resonant portal opening burst",
        "科幻传送门启动与大招蓄力动画", "dimensional portal opening and sci-fi power charge cue",
        ["zero music melody, pure sound effect design", "cinematic IMAX sub-bass weight and dark hall tail"],
        duration=4.5, seed=9109,
        stages=[
            {"tag": "Build Riser", "cue": "ascending electric reactor hum and energy charge sweep", "lyrics": ""},
            {"tag": "Peak Impact", "cue": "resonant dimensional portal ignition surge and airy shimmer tail", "lyrics": ""},
        ],
    ),
    _sfx_preset(
        "46-sfx-cinema-boom-braam",
        "好莱坞预告片低音重击 Braam", "Hollywood Trailer Sub-Bass Boom & Braam",
        "4 秒震撼大银幕预告片重击与低音铜管 Braam，实测频谱低频饱满、电影感拉满。",
        "4s massive Hollywood movie trailer sub-bass impact boom and dark brass braam hit.",
        "crown", "#f43f5e", "sub-boom",
        "好莱坞电影预告片震撼超低音重击与铜管 Braam 音效", "Cinematic Hollywood movie trailer sub-bass impact boom and dark brass braam sound effect",
        ["massive cinematic sub-bass impact boom"], ["dark cinematic brass braam resonance body"], ["deep orchestral contrabass & tuba"],
        ["single isolated one-shot SFX trigger, no rhythm loop"], [],
        "史诗、压迫、大银幕震撼感", "colossal, dramatic, dark epic trailer weight",
        "巨型超低频瞬态撞击引爆暗黑铜管长鸣并深邃消散", "colossal low-end impact hit igniting dark brass braam decaying in vast hall",
        "电影预告片定格标题与 Boss 登场震撼瞬间", "movie trailer title drop and colossal boss reveal hit",
        ["zero music melody, pure sound effect design", "cinematic IMAX sub-bass weight and dark hall tail"],
        duration=4.0, seed=9110,
        stages=[{"tag": "SFX Impact", "cue": "massive sub-bass trailer boom and dark brass braam hit decaying in vast hall", "lyrics": ""}],
    ),
    _sfx_preset(
        "47-sfx-horror-tension-riser",
        "悬疑恐怖推进 Riser + 骤停", "Horror & Thriller Tension Riser Sweep",
        "5.5 秒电影级悬疑恐怖张力推升 Riser，低沉震动叠加滤波气浪步步逼近至窒息骤停。",
        "5.5s chilling cinematic horror tension riser swelling from dark sub rumble to sharp breath-stopping cutoff.",
        "moon", "#7c3aed", "riser",
        "悬疑恐怖电影张力推升 Riser 与窒息骤停转场音效", "Cinematic horror thriller tension riser swelling smoothly into sharp cutoff transition sound effect",
        ["ascending filtered noise tension riser whoosh"], ["dark cinematic brass braam resonance body"], ["massive cinematic sub-bass impact boom"],
        ["single isolated one-shot SFX trigger, no rhythm loop"], [],
        "惊悚、压迫、步步逼近", "chilling, suspenseful, mounting dread",
        "从极安静暗黑低鸣平滑攀升至高频尖锐气浪后瞬间骤停", "quiet eerie sub rumble ascending relentlessly to tense wind sweep cutoff",
        "恐怖片惊吓前奏、悬疑预告片切镜转场", "horror jump-scare build-up and thriller scene cut riser",
        ["zero music melody, pure sound effect design", "cinematic IMAX sub-bass weight and dark hall tail"],
        duration=5.5, seed=9111,
        stages=[
            {"tag": "Build Riser", "cue": "dark eerie sub rumble and ascending filtered wind tension sweep", "lyrics": ""},
            {"tag": "Peak Impact", "cue": "sharp climactic breath-stopping cutoff with faint dark tail", "lyrics": ""},
        ],
    ),
    _sfx_preset(
        "48-sfx-whoosh-transition",
        "高速镜头切换风声 Whoosh", "Fast Cinematic Whoosh Scene Transition",
        "2.5 秒利落高速破风转场 Whoosh，适合短视频剪辑、UI 飞入动效与电影快切。",
        "2.5s sleek aerodynamic fast whoosh sweep for video edits, motion graphics, and cinematic cuts.",
        "wind", "#14b8a6", "impact",
        "高速破风镜头切换转场 Whoosh 音效", "Fast sleek cinematic aerodynamic wind whoosh scene transition sound effect",
        ["sharp aerodynamic whoosh sweep transient"], [], ["massive cinematic sub-bass impact boom"],
        ["single isolated one-shot SFX trigger, no rhythm loop"], ["ascending filtered noise tension riser whoosh"],
        "流畅、速度感、干脆利落", "fast, sleek, kinetic, clean motion",
        "平滑渐入加速至中心风压峰值随后快速掠过消散", "swift accelerating air sweep peaking sharply at center and vanishing cleanly",
        "视频剪辑转场、UI 划屏动效与镜头横移", "video editing wipe transition and motion graphics whoosh",
        ["dry close-mic game-ready foley recording", "zero music melody, pure sound effect design", "ultra-fast sharp attack transient with clean tail decay"],
        duration=2.5, seed=9112,
        stages=[{"tag": "SFX Impact", "cue": "fast aerodynamic air whoosh sweep peaking sharply and fading cleanly", "lyrics": ""}],
    ),
]


def _build_upgraded_sections(preset: dict[str, Any]) -> tuple[int, list[dict[str, str]]]:
    """Return genre-authentic (duration, multi-stage sections) for each of the 36 music presets."""
    pid = preset["id"]
    cat = preset["category"]
    inst = preset.get("instruments") or {}
    lead = (inst.get("lead") or ["main lead"])[0]
    harm = (inst.get("harmony") or ["layered harmony"])[0]
    bass = (inst.get("bass") or ["bass foundation"])[0]
    rhythm = (inst.get("rhythm") or ["steady rhythm"])[0]
    tex = (inst.get("texture") or ["atmospheric texture"])[0]

    # Full vocal songs -> 135s dual-Chorus + Bridge
    if pid == "20-synthpop-vocal-en":
        return 135, [dict(s) for s in _FULL_EN_SYNTHPOP_SECTIONS]
    if pid == "21-guofeng-vocal-zh":
        return 135, [dict(s) for s in _FULL_ZH_GUOFENG_SECTIONS]

    # Game & Retro (60-75s 6-stage loopable BGM)
    if cat == "game-retro":
        dur = 75 if pid in ("01-8bit-virtuoso", "03-8bit-boss-battle", "04-16bit-snes-fantasy") else 60
        return dur, [
            {"tag": "Intro", "cue": f"{lead} opening hook establishing world tone", "lyrics": ""},
            {"tag": "Theme A", "cue": f"{lead}, {bass}, {rhythm}", "lyrics": ""},
            {"tag": "Theme B", "cue": f"contrasting countermelody with {harm} and {tex}", "lyrics": ""},
            {"tag": "Bridge", "cue": f"brief dramatic variation highlighting {harm}", "lyrics": ""},
            {"tag": "Theme A Reprise", "cue": f"full-energy return with {lead}, {harm}, {rhythm}", "lyrics": ""},
            {"tag": "Outro", "cue": "clean turnaround cadence ready for seamless loop", "lyrics": ""},
        ]

    # Pop / Rock / Anime / R&B instrumental -> 105-120s dual-Chorus + Bridge / Solo
    if cat == "pop-rock-vocal":
        if pid in ("22-indie-rock-drive", "23-anime-pop-punk"):
            return 105, [
                {"tag": "Intro Hook", "cue": f"explosive {lead} and {rhythm} pickup", "lyrics": ""},
                {"tag": "Verse 1", "cue": f"tight pocket with {bass} and {rhythm}", "lyrics": ""},
                {"tag": "Pre-Chorus", "cue": f"rising harmonic build with {harm}", "lyrics": ""},
                {"tag": "Chorus 1", "cue": f"anthemic full-band hook with {lead} and {rhythm}", "lyrics": ""},
                {"tag": "Guitar Solo", "cue": f"expressive melodic {lead} spotlight over {bass}", "lyrics": ""},
                {"tag": "Bridge", "cue": f"half-time emotional breakdown featuring {harm} and {tex}", "lyrics": ""},
                {"tag": "Final Chorus", "cue": f"maximum energy soaring finale with full band", "lyrics": ""},
                {"tag": "Outro", "cue": "tight punchy band ring-out ending", "lyrics": ""},
            ]
        return 120, [
            {"tag": "Intro", "cue": f"catchy {lead} and {tex} intro groove", "lyrics": ""},
            {"tag": "Verse 1", "cue": f"groovy pocket with {bass} and {rhythm}", "lyrics": ""},
            {"tag": "Pre-Chorus", "cue": f"ascending tension lift with {harm}", "lyrics": ""},
            {"tag": "Chorus 1", "cue": f"bright full-arrangement hook featuring {lead}", "lyrics": ""},
            {"tag": "Verse 2", "cue": f"varied second verse adding {tex} interplay", "lyrics": ""},
            {"tag": "Chorus 2", "cue": f"punchy wider chorus with stacked {harm}", "lyrics": ""},
            {"tag": "Bridge", "cue": f"stripped-back emotive harmonic shift before climax", "lyrics": ""},
            {"tag": "Final Chorus", "cue": f"soaring peak finale with full groove and sparkle", "lyrics": ""},
            {"tag": "Outro", "cue": "smooth radio-ready fade and final chord", "lyrics": ""},
        ]

    # Orchestral & Cinematic -> 105-120s 6-stage symphonic arc
    if cat == "orchestral-cinema":
        dur = 120 if pid in ("13-orchestra-epic-symphony", "15-orchestra-fantasy-overture", "18-scifi-interstellar-organ") else 105
        return dur, [
            {"tag": "Atmospheric Intro", "cue": f"sparse evocative opening with {tex} and {harm}", "lyrics": ""},
            {"tag": "Motif A", "cue": f"clear expressive {lead} motif over {bass}", "lyrics": ""},
            {"tag": "Development", "cue": f"swelling layers with {harm}, {bass}, {rhythm}", "lyrics": ""},
            {"tag": "Quiet Breakdown", "cue": f"intimate tender solo reflection before the storm", "lyrics": ""},
            {"tag": "Grand Climax", "cue": f"fortissimo full-ensemble peak with {lead}, {harm}, {rhythm}", "lyrics": ""},
            {"tag": "Coda", "cue": "reverent receding resonance into concert hall decay", "lyrics": ""},
        ]

    # Electronic club / synthwave -> 120s dual-Drop arc
    if pid in ("34-cyberpunk-synthwave", "35-melodic-deep-house"):
        return 120, [
            {"tag": "Intro Beat", "cue": f"pulsing {bass} and filtered {rhythm} groove", "lyrics": ""},
            {"tag": "Build-Up 1", "cue": f"sweeping filter lift with {harm} and {tex}", "lyrics": ""},
            {"tag": "Drop 1", "cue": f"punchy driving {lead}, {bass}, and {rhythm}", "lyrics": ""},
            {"tag": "Breakdown Bridge", "cue": f"drumless lush {harm} and {tex} atmospheric interlude", "lyrics": ""},
            {"tag": "Build-Up 2", "cue": f"intense rising synth arpeggio swelling back to peak", "lyrics": ""},
            {"tag": "Final Drop", "cue": f"full-spectrum euphoric peak featuring soaring {lead}", "lyrics": ""},
            {"tag": "Outro", "cue": "smooth filter-down DJ mix-out tail", "lyrics": ""},
        ]

    # Lo-fi / Jazz / Acoustic Folk / Guofeng / Space Ambient -> 90-120s 6-stage organic arc
    dur = 120 if pid == "36-space-ambient-drift" else 90
    return dur, [
        {"tag": "Intro", "cue": f"warm inviting {lead} and {tex} opening", "lyrics": ""},
        {"tag": "Theme A", "cue": f"relaxed main theme with {lead}, {bass}, {rhythm}", "lyrics": ""},
        {"tag": "Solo Variation", "cue": f"expressive melodic improvisation over {harm}", "lyrics": ""},
        {"tag": "Bridge", "cue": f"intimate stripped-back breathing interlude highlighting {tex}", "lyrics": ""},
        {"tag": "Theme A Reprise", "cue": f"warm full return of main melody with rich {harm}", "lyrics": ""},
        {"tag": "Outro", "cue": "unhurried natural cadence and gentle room fade", "lyrics": ""},
    ]


def analyze_structure_duration_fit(comp: dict[str, Any]) -> dict[str, Any]:
    """Diagnose whether target duration aligns with creation mode & enabled stage count."""
    raw_mode = str(comp.get("creationMode") or comp.get("creation_mode") or "").strip().lower()
    if raw_mode not in ("instrumental", "vocal", "sfx"):
        raw_mode = "instrumental" if comp.get("instrumental", True) else "vocal"

    dur_raw = comp.get("duration")
    dur = float(dur_raw) if dur_raw not in (None, "", 0) else None

    raw_stages = comp.get("stages") or comp.get("sections") or []
    enabled_stages = [s for s in raw_stages if isinstance(s, dict) and s.get("enabled", True)]
    stage_cnt = len(enabled_stages)
    lyric_lines = sum(
        len([ln for ln in str(s.get("lyrics") or "").splitlines() if ln.strip()])
        for s in enabled_stages
    )

    if raw_mode == "sfx":
        rec_min, rec_max, rec_dur = 1.0, 10.0, 3.0
        if dur is not None and dur > 12.0:
            return {
                "status": "sfx_too_long",
                "recommended_min": rec_min,
                "recommended_max": rec_max,
                "recommended_duration": rec_dur,
                "suggested_blueprint_id": "sfx-oneshot",
                "zh-CN": f"当前处于 SFX 音效模式，但目标时长为 {dur:.0f}s（偏长，易演变为背景音乐）；建议控制在 1.5–8s。",
                "en": f"SFX mode is active with {dur:.0f}s duration (too long; may drift into music). Recommended: 1.5–8s.",
            }
        return {
            "status": "ok",
            "recommended_min": rec_min,
            "recommended_max": rec_max,
            "recommended_duration": dur or rec_dur,
            "suggested_blueprint_id": "sfx-transition" if (dur or 3.0) >= 4.0 else "sfx-oneshot",
            "zh-CN": "SFX 时长与单次/转场结构匹配良好",
            "en": "SFX duration matches one-shot/transition cue structure",
        }

    # Music modes (instrumental / vocal)
    if stage_cnt <= 2:
        rec_min, rec_max = 15, 50
        suggested_bp = "game-bgm-loop" if raw_mode == "instrumental" else "modern-pop-full"
    elif stage_cnt <= 4:
        rec_min, rec_max = 25, 65
        suggested_bp = "game-bgm-loop" if raw_mode == "instrumental" else "modern-pop-full"
    elif stage_cnt <= 6:
        rec_min, rec_max = 55, 130
        suggested_bp = "modern-pop-full" if raw_mode == "vocal" else "cinematic-epic"
    elif stage_cnt <= 8:
        rec_min, rec_max = 80, 165
        suggested_bp = "rock-anime-op" if raw_mode == "instrumental" else "modern-pop-full"
    else:
        rec_min, rec_max = 100, 220
        suggested_bp = "modern-pop-full"

    if raw_mode == "vocal" and lyric_lines >= 20:
        rec_min = max(rec_min, 95)
        rec_max = max(rec_max, 180)
    elif raw_mode == "vocal" and 0 < lyric_lines <= 10 and stage_cnt <= 4:
        rec_max = min(rec_max, 65)

    rec_dur = int(round((rec_min + rec_max) / 2.0 / 5.0) * 5)

    if dur is None:
        return {
            "status": "ok",
            "recommended_min": rec_min,
            "recommended_max": rec_max,
            "recommended_duration": rec_dur,
            "suggested_blueprint_id": suggested_bp,
            "zh-CN": f"自动时长模式：模型将依据当前 {stage_cnt} 个段落自动规划时长（预计 {rec_min}–{rec_max}s）",
            "en": f"Auto duration: model will plan length from your {stage_cnt} stages (~{rec_min}–{rec_max}s)",
        }

    if dur < 12.0:
        return {
            "status": "music_too_short",
            "recommended_min": rec_min,
            "recommended_max": rec_max,
            "recommended_duration": rec_dur,
            "suggested_blueprint_id": "sfx-oneshot",
            "zh-CN": f"当前时长仅 {dur:.1f}s；若要制作短音效建议切换到「游戏/影视音效 SFX」模式，或将音乐拉长至 {rec_min}s+。",
            "en": f"Duration is only {dur:.1f}s; switch to SFX mode for sound effects or extend music to {rec_min}s+.",
        }

    if dur > rec_max + 15:
        bp_target = "modern-pop-full" if raw_mode == "vocal" else ("cinematic-epic" if dur >= 115 else "game-bgm-loop")
        return {
            "status": "too_long_for_structure",
            "recommended_min": rec_min,
            "recommended_max": rec_max,
            "recommended_duration": rec_dur,
            "suggested_blueprint_id": bp_target,
            "zh-CN": f"时长与桥段失配：目标 {int(dur)}s 但仅规划了 {stage_cnt} 段（适合 {rec_min}–{rec_max}s），后半段易重复空转。建议一键套用双副歌/完整曲式蓝图。",
            "en": f"Duration/structure mismatch: {int(dur)}s target with only {stage_cnt} stages (fits {rec_min}–{rec_max}s). Expand to a full multi-section blueprint.",
        }

    if dur < rec_min - 10:
        return {
            "status": "too_short_for_structure",
            "recommended_min": rec_min,
            "recommended_max": rec_max,
            "recommended_duration": rec_dur,
            "suggested_blueprint_id": "short-clip",
            "zh-CN": f"段落偏密：当前 {stage_cnt} 个段落建议 {rec_min}–{rec_max}s，设定 {int(dur)}s 可能导致后段桥段/副歌被截断。",
            "en": f"Dense structure: {stage_cnt} stages fit {rec_min}–{rec_max}s; {int(dur)}s may rush or truncate later Chorus/Bridge.",
        }

    return {
        "status": "ok",
        "recommended_min": rec_min,
        "recommended_max": rec_max,
        "recommended_duration": int(dur),
        "suggested_blueprint_id": suggested_bp,
        "zh-CN": f"曲式结构与时长匹配良好（{stage_cnt} 段 · 适配 {rec_min}–{rec_max}s）",
        "en": f"Structure & duration well matched ({stage_cnt} stages · ideal {rec_min}–{rec_max}s)",
    }


def apply_v4_catalog_upgrades(
    categories: list[dict[str, Any]],
    ensembles: list[dict[str, Any]],
    palettes: dict[str, Any],
    presets: list[dict[str, Any]],
    preset_by_id: dict[str, dict[str, Any]],
    ensemble_by_id: dict[str, dict[str, Any]],
) -> None:
    """Upgrade base catalog in-place with V4 7th category, 9th SFX rack, 82+ family-tagged blocks, and 48 presets."""
    if not any(c["key"] == SFX_CATEGORY["key"] for c in categories):
        categories.append(SFX_CATEGORY)
    if SFX_ENSEMBLE_KIT["id"] not in ensemble_by_id:
        ensembles.append(SFX_ENSEMBLE_KIT)
        ensemble_by_id[SFX_ENSEMBLE_KIT["id"]] = SFX_ENSEMBLE_KIT

    # Tag existing instruments & mixing with family + append V4 instruments & SFX foley blocks
    for role, items in palettes["instruments"].items():
        existing = {it["en"].lower() for it in items}
        for it in items:
            if not it.get("family"):
                ens_list = it.get("ensembles") or []
                it["family"] = _ENSEMBLE_TO_FAMILY.get(ens_list[0], "band-pop") if ens_list else "band-pop"
        for extra in EXTRA_PALETTE_INSTRUMENTS.get(role, []):
            if extra["en"].lower() not in existing:
                items.append(dict(extra))
                existing.add(extra["en"].lower())

    existing_mix = {it["en"].lower() for it in palettes["mixing_post"]}
    for it in palettes["mixing_post"]:
        if not it.get("family"):
            ens_list = it.get("ensembles") or []
            it["family"] = _ENSEMBLE_TO_FAMILY.get(ens_list[0], "band-pop") if ens_list else "band-pop"
    for extra in EXTRA_PALETTE_MIXING:
        if extra["en"].lower() not in existing_mix:
            palettes["mixing_post"].append(dict(extra))
            existing_mix.add(extra["en"].lower())

    # Upgrade all 36 existing music presets with genre-authentic durations & multi-section arcs
    for p in presets:
        if p.get("creation_mode") == "sfx":
            continue
        p["creation_mode"] = "instrumental" if p.get("instrumental", True) else "vocal"
        dur, secs = _build_upgraded_sections(p)
        p["duration"] = dur
        p["sections"] = secs

    # Append 12 Game & Film SFX presets
    for sp in SFX_PRESETS:
        if sp["id"] not in preset_by_id:
            presets.append(sp)
            preset_by_id[sp["id"]] = sp
