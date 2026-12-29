"""V4 Catalog Expansion: 8 Form Blueprints, 7 Sound Families, Categorized Blocks, 42 Presets (36 Full-Form Music + 6 Film & Cinema SFX), Starter Combos & Structure-Duration Health Guard."""

from __future__ import annotations

import re
from typing import Any

from .catalog_v72 import GAME_EARWORM_LOOP_BLUEPRINT, apply_v72_catalog_upgrades
from .catalog_v73 import apply_v73_catalog_upgrades
from .catalog_v83_ost import apply_v83_ost_catalog_upgrades
from .catalog_world_folk import apply_world_folk_catalog_upgrades

INSTRUMENT_FAMILIES: list[dict[str, Any]] = [
    {"id": "retro-chip", "icon": "gamepad", "accent": "#22c55e", "name": {"zh-CN": "复古芯片", "en": "Retro Chip"}},
    {"id": "orchestral", "icon": "crown", "accent": "#6366f1", "name": {"zh-CN": "管弦交响", "en": "Orchestral"}},
    {"id": "band-pop", "icon": "guitar", "accent": "#f43f5e", "name": {"zh-CN": "流行摇滚", "en": "Pop & Rock"}},
    {"id": "jazz-acoustic", "icon": "coffee", "accent": "#14b8a6", "name": {"zh-CN": "爵士原声", "en": "Jazz & Acoustic"}},
    {"id": "guofeng-world", "icon": "flower", "accent": "#ef4444", "name": {"zh-CN": "国风民乐", "en": "Guofeng & World"}},
    {"id": "synth-edm", "icon": "zap", "accent": "#a855f7", "name": {"zh-CN": "合成电子", "en": "Synth & EDM"}},
    {"id": "sfx-foley", "icon": "flame", "accent": "#f97316", "name": {"zh-CN": "影视音效拟音", "en": "Film SFX & Foley"}},
]

SFX_CATEGORY: dict[str, Any] = {
    "key": "sfx-cinema-film",
    "icon": "zap",
    "daw_badge": "FILM-SFX",
    "default_ensemble": "sfx-foley-rack",
    "name": {"zh-CN": "影视音效 SFX", "en": "Film & Cinema SFX"},
    "subtitle": {"zh-CN": "1.5–6s 影视短音效 · 预告片重击 / 悬疑 Riser / 爆破 / 镜头 Whoosh", "en": "1.5–6s Cinema SFX · Trailer Braam / Horror Riser / Blast / Whoosh"},
    "accent": "#f97316",
}

SFX_ENSEMBLE_KIT: dict[str, Any] = {
    "id": "sfx-foley-rack",
    "icon": "zap",
    "accent": "#f97316",
    "name": {"zh-CN": "影视音效与拟音机架", "en": "Film & Cinema Foley Rack"},
    "desc": {
        "zh-CN": "专为 1.5–8 秒电影预告片重击、悬疑推升 Riser、影视爆破、动作撞击与镜头转场 Whoosh 设计的声效机架",
        "en": "Dedicated sound-design rack for 1.5–8s movie trailer hits, horror risers, explosions, impacts & scene whooshes",
    },
    "channel_labels": {
        "lead": {"zh-CN": "LAYER 1 · 核心发声体", "en": "LAYER 1 · CORE TRANSIENT"},
        "harmony": {"zh-CN": "LAYER 2 · 共鸣与主体", "en": "LAYER 2 · RESONANCE BODY"},
        "bass": {"zh-CN": "LAYER 3 · 超低频冲击", "en": "LAYER 3 · SUB IMPACT"},
        "rhythm": {"zh-CN": "LAYER 4 · 触发包络", "en": "LAYER 4 · TRIGGER SHAPE"},
        "texture": {"zh-CN": "LAYER 5 · 尾音与空气", "en": "LAYER 5 · TAIL & AIR"},
    },
    "kit_instruments": {
        "lead": ["dramatic cinematic sub-bass boom transient"],
        "harmony": ["dark cinematic brass braam resonance body"],
        "bass": ["massive cinematic sub-bass impact boom"],
        "rhythm": ["single isolated one-shot SFX trigger, no rhythm loop"],
        "texture": ["ascending filtered noise tension riser whoosh"],
    },
    "recommended_mixing": [
        "dry close-mic cinema foley recording",
        "zero music melody, pure sound effect design",
        "cinematic IMAX sub-bass weight and dark hall tail",
    ],
}

# 8 Curated Musical Form Blueprints (duration <-> structure synchronized)
STRUCTURE_BLUEPRINTS: list[dict[str, Any]] = [
    {
        "id": "sfx-oneshot",
        "mode": "sfx",
        "icon": "zap",
        "accent": "#f97316",
        "name": {"zh-CN": "影视单次重音 / 拟音 (One-Shot)", "en": "One-Shot Film SFX"},
        "summary": {"zh-CN": "电影重击撞击 / 爆破冲击波 / 镜头转场风声 Whoosh", "en": "Cinematic hits, explosion blasts, scene transition whooshes"},
        "recommended_duration": 2.5,
        "min_duration": 1.0,
        "max_duration": 4.5,
        "stages": [
            {"tag": "SFX Impact", "cue": "single crisp one-shot cinematic sound effect burst with clean decay, no rhythm loop", "lyrics": ""},
        ],
    },
    {
        "id": "sfx-transition",
        "mode": "sfx",
        "icon": "wind",
        "accent": "#fb923c",
        "name": {"zh-CN": "影视推进 / 预告片转场 (Riser + Hit)", "en": "Film Riser & Trailer Transition"},
        "summary": {"zh-CN": "悬疑恐怖推升 Riser / 科幻能量启动 / 好莱坞预告片重击", "en": "Horror tension risers, sci-fi energy surge, trailer braam hits"},
        "recommended_duration": 5.0,
        "min_duration": 3.5,
        "max_duration": 10.0,
        "stages": [
            {"tag": "Build Riser", "cue": "swelling filtered cinematic tension riser building energy smoothly", "lyrics": ""},
            {"tag": "Peak Impact", "cue": "dramatic transient hit with resonant hall tail cutoff", "lyrics": ""},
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
    GAME_EARWORM_LOOP_BLUEPRINT,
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
        "summary": {"zh-CN": "一键切入影视音效模式：超低频重击 + 自动裁剪归一化", "en": "Instant Film SFX mode: sub-bass trailer boom with DSP trim & -1 dBFS norm"},
        "base_preset_id": "37-sfx-cinema-boom-braam",
        "mashup_preset_id": None,
        "blueprint_id": "sfx-transition",
        "duration": 4.0,
    },
    {
        "id": "combo-horror-riser-kit",
        "icon": "moon",
        "accent": "#7c3aed",
        "name": {"zh-CN": "悬疑恐怖片 Riser 推升转场 (5.5s)", "en": "Horror & Thriller Tension Riser (5.5s SFX)"},
        "summary": {"zh-CN": "一键切入影视音效模式：暗黑低鸣攀升至窒息骤停", "en": "Cinematic tension riser sweep for suspenseful cuts and trailer build-ups"},
        "base_preset_id": "38-sfx-horror-tension-riser",
        "mashup_preset_id": None,
        "blueprint_id": "sfx-transition",
        "duration": 5.5,
    },
]

# Additional Instruments & Pure Film SFX Foley Sound Sources
EXTRA_PALETTE_INSTRUMENTS: dict[str, list[dict[str, Any]]] = {
    "lead": [
        {"en": "expressive concert oboe solo", "zh-CN": "深情音乐会双簧管独奏", "ensembles": ["symphony-orchestra"], "family": "orchestral"},
        {"en": "warm singing solo cello melody", "zh-CN": "醇厚歌唱性独奏大提琴", "ensembles": ["symphony-orchestra"], "family": "orchestral"},
        {"en": "bright synth-pop brass stab hook", "zh-CN": "明亮合成流行铜管主钩", "ensembles": ["pop-rock-band", "analog-synth-rig"], "family": "band-pop"},
        {"en": "Chinese pipa rapid tremolo lead", "zh-CN": "清脆琵琶轮指主奏", "ensembles": ["guofeng-folk-ensemble"], "family": "guofeng-world"},
        {"en": "Game Boy DMG crisp duty-cycle lead", "zh-CN": "Game Boy 掌机清脆脉冲波主奏", "ensembles": ["nes-2a03-chip"], "family": "retro-chip"},
        {"en": "dramatic cinematic sub-bass boom transient", "zh-CN": "电影超低频预告片重击起音", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
        {"en": "sharp cinematic whip-pan whoosh transient", "zh-CN": "影视镜头快切破风 Whoosh 起音", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
        {"en": "nostalgic 1980s analog polysynth brass lead", "zh-CN": "80 年代复古模拟复音合成铜管主奏", "ensembles": ["analog-synth-rig"], "family": "synth-edm"},
        {"en": "sparkling 1980s Yamaha DX7 FM electric piano", "zh-CN": "闪耀 80 年代 Yamaha DX7 FM 电钢琴", "ensembles": ["pop-rock-band", "analog-synth-rig"], "family": "band-pop"},
        {"en": "punchy retro funk brass horn section", "zh-CN": "凌厉复古 Funk 铜管号组齐奏", "ensembles": ["pop-rock-band", "jazz-acoustic-salon"], "family": "band-pop"},
        {"en": "expressive soaring alto saxophone solo", "zh-CN": "深情嘹亮中音萨克斯独奏 Solo", "ensembles": ["pop-rock-band", "jazz-acoustic-salon"], "family": "jazz-acoustic"},
        {"en": "syncopated percussive Clavinet riff", "zh-CN": "切分颗粒感 Clavinet 放克电键乐句", "ensembles": ["pop-rock-band"], "family": "band-pop"},
    ],
    "harmony": [
        {"en": "concert harp sweeping glissando arpeggios", "zh-CN": "交响竖琴华丽滑音琶音", "ensembles": ["symphony-orchestra", "snes-16bit-rpg"], "family": "orchestral"},
        {"en": "warm gospel Hammond B3 organ swells", "zh-CN": "温暖福音 Hammond B3 管风琴渐强", "ensembles": ["pop-rock-band", "jazz-acoustic-salon"], "family": "band-pop"},
        {"en": "clean chorus-drenched city-pop rhythm guitar", "zh-CN": "清亮合唱效果 CityPop 节奏电吉他", "ensembles": ["pop-rock-band"], "family": "band-pop"},
        {"en": "crisp wah-wah muted clean funk guitar", "zh-CN": "清脆哇音闷音切弦 Funk 电吉他", "ensembles": ["pop-rock-band"], "family": "band-pop"},
        {"en": "lush glossy 1980s studio strings", "zh-CN": "华丽光泽 80 年代录音室弦乐铺底", "ensembles": ["pop-rock-band", "symphony-orchestra"], "family": "band-pop"},
        {"en": "dark cinematic brass braam resonance body", "zh-CN": "暗黑电影铜管 Braam 共鸣主体", "ensembles": ["sfx-foley-rack", "symphony-orchestra"], "family": "sfx-foley"},
        {"en": "eerie tense cinematic metallic drone", "zh-CN": "悬疑电影暗黑金属张力共鸣", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
    ],
    "bass": [
        {"en": "bouncy syncopated slap electric bass", "zh-CN": "弹跳切分 Slap 击弦电贝斯", "ensembles": ["pop-rock-band"], "family": "band-pop"},
        {"en": "reese distorted cyber sub-bass growl", "zh-CN": "赛博失真 Reese 超低频咆哮", "ensembles": ["analog-synth-rig", "sfx-foley-rack"], "family": "synth-edm"},
        {"en": "massive cinematic sub-bass impact boom", "zh-CN": "好莱坞级超低频重击冲击波", "ensembles": ["sfx-foley-rack", "symphony-orchestra"], "family": "sfx-foley"},
        {"en": "deep visceral body punch low-end thud", "zh-CN": "动作片重击/撞击低频闷响", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
    ],
    "rhythm": [
        {"en": "crisp tight 1980s studio pop-funk drums", "zh-CN": "清脆紧致 80 年代录音室流行放克鼓组", "ensembles": ["pop-rock-band"], "family": "band-pop"},
        {"en": "tight dry pocket funk drums with crisp hi-hats", "zh-CN": "紧致干爽律动口袋 Funk 鼓组与清脆踩镲", "ensembles": ["pop-rock-band"], "family": "band-pop"},
        {"en": "half-time dramatic orchestral snare & cymbal swell", "zh-CN": "半速史诗军鼓与吊镲推升", "ensembles": ["symphony-orchestra", "pop-rock-band"], "family": "orchestral"},
        {"en": "single isolated one-shot SFX trigger, no rhythm loop", "zh-CN": "单次触发影视音效（无节拍循环）", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
        {"en": "explosive shockwave blast burst with debris scatter", "zh-CN": "影视爆破冲击波与碎屑飞溅", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
        {"en": "sharp aerodynamic whoosh sweep transient", "zh-CN": "高速破风 Whoosh 镜头扫频", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
    ],
    "texture": [
        {"en": "ethereal wordless choir harmonic halo", "zh-CN": "空灵无词人声合唱光晕", "ensembles": ["symphony-orchestra", "analog-synth-rig"], "family": "orchestral"},
        {"en": "bright crisp handclaps & tambourine accents", "zh-CN": "清脆复古拍手与铃鼓节奏点缀", "ensembles": ["pop-rock-band"], "family": "band-pop"},
        {"en": "ascending filtered noise tension riser whoosh", "zh-CN": "悬疑滤波白噪推升 Riser 气浪", "ensembles": ["sfx-foley-rack", "analog-synth-rig"], "family": "sfx-foley"},
        {"en": "crackling electric plasma arc & portal hum", "zh-CN": "科幻大片电弧能量与引擎充能嗡鸣", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
        {"en": "distant thunder rumble & heavy raindrop ambience", "zh-CN": "远雷轰鸣与大雨影视环境拟音", "ensembles": ["sfx-foley-rack", "lofi-tape-rig"], "family": "sfx-foley"},
    ],
}

EXTRA_PALETTE_MIXING: list[dict[str, Any]] = [
    {"en": "dry close-mic cinema foley recording", "zh-CN": "近场干声影视拟音（无多余混响）", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
    {"en": "zero music melody, pure sound effect design", "zh-CN": "纯影视音效声学设计（剥离歌曲旋律与鼓点）", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
    {"en": "ultra-fast sharp attack transient with clean tail decay", "zh-CN": "极速锐利起音瞬态 + 干净自然尾音衰减", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
    {"en": "cinematic IMAX sub-bass weight and dark hall tail", "zh-CN": "IMAX 级电影超低频厚度与暗黑大厅尾音", "ensembles": ["sfx-foley-rack", "symphony-orchestra"], "family": "sfx-foley"},
    {"en": "high-definition cinematic upper-harmonic foley clarity", "zh-CN": "高清影视拟音高频细节锐度增强", "ensembles": ["sfx-foley-rack"], "family": "sfx-foley"},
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
        "category": "sfx-cinema-film",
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


# 6 Dedicated Film & Cinema SFX Presets (37 - 42, making 7 categories x 6 presets = 42 total)
SFX_PRESETS: list[dict[str, Any]] = [
    _sfx_preset(
        "37-sfx-cinema-boom-braam",
        "好莱坞预告片低音重击 Braam", "Hollywood Trailer Sub-Bass Boom & Braam",
        "4 秒震撼大银幕预告片重击与低音铜管 Braam，低频饱满、电影压迫感拉满。",
        "4s massive Hollywood movie trailer sub-bass impact boom and dark brass braam hit.",
        "crown", "#f43f5e", "sub-boom",
        "好莱坞电影预告片震撼超低音重击与铜管 Braam 音效", "Cinematic Hollywood movie trailer sub-bass impact boom and dark brass braam sound effect",
        ["dramatic cinematic sub-bass boom transient"], ["dark cinematic brass braam resonance body"], ["massive cinematic sub-bass impact boom"],
        ["single isolated one-shot SFX trigger, no rhythm loop"], [],
        "史诗、压迫、大银幕震撼感", "colossal, dramatic, dark epic trailer weight",
        "巨型超低频瞬态撞击引爆暗黑铜管长鸣并深邃消散", "colossal low-end impact hit igniting dark brass braam decaying in vast hall",
        "电影预告片标题定格与大银幕震撼转场", "movie trailer title drop and colossal cinematic reveal hit",
        ["zero music melody, pure sound effect design", "cinematic IMAX sub-bass weight and dark hall tail"],
        duration=4.0, seed=9110,
        stages=[{"tag": "SFX Impact", "cue": "massive sub-bass trailer boom and dark brass braam hit decaying in vast hall", "lyrics": ""}],
    ),
    _sfx_preset(
        "38-sfx-horror-tension-riser",
        "悬疑恐怖推进 Riser + 骤停", "Horror & Thriller Tension Riser Sweep",
        "5.5 秒电影级悬疑恐怖张力推升 Riser，低沉震动叠加滤波气浪步步逼近至窒息骤停。",
        "5.5s chilling cinematic horror tension riser swelling from dark sub rumble to sharp breath-stopping cutoff.",
        "moon", "#7c3aed", "riser",
        "悬疑恐怖电影张力推升 Riser 与窒息骤停转场音效", "Cinematic horror thriller tension riser swelling smoothly into sharp cutoff transition sound effect",
        ["ascending filtered noise tension riser whoosh"], ["eerie tense cinematic metallic drone"], ["massive cinematic sub-bass impact boom"],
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
        "39-sfx-whoosh-transition",
        "高速镜头切换风声 Whoosh", "Fast Cinematic Whoosh Scene Transition",
        "2.5 秒利落高速破风转场 Whoosh，适合影视快切、镜头横移与动态字幕风声。",
        "2.5s sleek aerodynamic fast whoosh sweep for film edits, motion graphics, and cinematic cuts.",
        "wind", "#14b8a6", "impact",
        "高速破风镜头切换转场 Whoosh 音效", "Fast sleek cinematic aerodynamic wind whoosh scene transition sound effect",
        ["sharp cinematic whip-pan whoosh transient"], [], ["massive cinematic sub-bass impact boom"],
        ["single isolated one-shot SFX trigger, no rhythm loop"], ["ascending filtered noise tension riser whoosh"],
        "流畅、速度感、干脆利落", "fast, sleek, kinetic, clean motion",
        "平滑渐入加速至中心风压峰值随后快速掠过消散", "swift accelerating air sweep peaking sharply at center and vanishing cleanly",
        "电影剪辑快切转场、动态字幕与镜头横移", "cinematic wipe transition, whip-pan cut, and motion graphics whoosh",
        ["dry close-mic cinema foley recording", "zero music melody, pure sound effect design", "ultra-fast sharp attack transient with clean tail decay"],
        duration=2.5, seed=9112,
        stages=[{"tag": "SFX Impact", "cue": "fast aerodynamic air whoosh sweep peaking sharply and fading cleanly", "lyrics": ""}],
    ),
    _sfx_preset(
        "40-sfx-explosion-blast",
        "影视爆破冲击波与碎屑轰鸣", "Cinematic Explosion Blast & Debris SFX",
        "4 秒震撼动作/战争大片爆炸冲击波，包含瞬间爆燃超低音与随后散落的碎屑轰鸣。",
        "4s thunderous cinematic explosion shockwave blast with deep sub punch and scattering debris tail.",
        "flame", "#dc2626", "sub-boom",
        "剧烈爆炸冲击波与碎屑飞溅影视级音效", "Massive cinematic explosion shockwave blast and debris sound effect",
        ["explosive shockwave blast burst with debris scatter"], [], ["massive cinematic sub-bass impact boom"],
        ["single isolated one-shot SFX trigger, no rhythm loop"], ["distant thunder rumble & heavy raindrop ambience"],
        "震撼、毁灭感、压迫力十足", "explosive, earth-shaking, powerful",
        "瞬间剧烈爆燃冲击波随后漫长轰鸣与碎屑散落衰减", "massive initial blast transient roaring into dark debris rumble tail",
        "动作大片爆破与战争电影震撼爆炸场景", "action film explosion blast and cinematic debris foley",
        ["zero music melody, pure sound effect design", "cinematic IMAX sub-bass weight and dark hall tail"],
        duration=4.0, seed=9106,
        stages=[{"tag": "SFX Impact", "cue": "massive fiery explosion blast with roaring sub-bass and debris tail", "lyrics": ""}],
    ),
    _sfx_preset(
        "41-sfx-cinematic-impact-hit",
        "动作大片重击 / 撞击拟音", "Cinematic Action Heavy Impact & Hit Foley",
        "2 秒拳拳到肉的动作片重击与硬物撞击闷响，扎实超低频冲击与干爽近场拟音质感。",
        "2s visceral action-film heavy body punch and blunt impact thud with tight low-end sub punch.",
        "shield", "#ef4444", "impact",
        "动作大片近身重击与硬物撞击低频拟音音效", "Heavy visceral cinematic action film punch and blunt impact foley sound effect",
        ["deep visceral body punch low-end thud"], [], ["massive cinematic sub-bass impact boom"],
        ["single isolated one-shot SFX trigger, no rhythm loop"], [],
        "厚重、力量感、拳拳到肉", "heavy, visceral, impactful force",
        "瞬间厚重低频击打起音后干脆利落收束", "instant punchy low-end hit transient with tight short decay",
        "动作电影近身搏斗重击与剧烈撞击画面", "action movie close-combat punch and heavy collision foley",
        ["dry close-mic cinema foley recording", "zero music melody, pure sound effect design", "ultra-fast sharp attack transient with clean tail decay"],
        duration=2.0, seed=9105,
        stages=[{"tag": "SFX Impact", "cue": "single heavy visceral cinematic impact thud with tight sub punch", "lyrics": ""}],
    ),
    _sfx_preset(
        "42-sfx-scifi-portal-surge",
        "科幻大片能量场 / 飞船引擎启动", "Sci-Fi Film Energy Surge & Reactor Ignition",
        "4.5 秒由低频嗡鸣逐步充能攀升至空间爆发的科幻电影时空裂缝/星舰引擎启动音效。",
        "4.5s sci-fi film dimensional rift and starship reactor ignition swelling from low hum to glowing surge.",
        "orbit", "#6366f1", "riser",
        "科幻大片时空能量场开启与巨型反应堆启动音效", "Sci-fi cinema dimensional rift ignition and starship reactor surge sound effect",
        ["crackling electric plasma arc & portal hum"], ["eerie tense cinematic metallic drone"], ["massive cinematic sub-bass impact boom"],
        ["single isolated one-shot SFX trigger, no rhythm loop"], ["ascending filtered noise tension riser whoosh"],
        "恢宏、蓄能、科幻大银幕震撼感", "charging, futuristic, awe-inspiring cinema scale",
        "从低沉反应堆嗡鸣平滑蓄能攀升至耀眼空间展开", "swelling low energy hum rising steadily into resonant cinema rift surge",
        "科幻电影星舰跃迁启动与时空裂缝展开镜头", "sci-fi movie starship warp ignition and dimensional rift sequence",
        ["zero music melody, pure sound effect design", "cinematic IMAX sub-bass weight and dark hall tail"],
        duration=4.5, seed=9109,
        stages=[
            {"tag": "Build Riser", "cue": "ascending electric starship reactor hum and energy charge sweep", "lyrics": ""},
            {"tag": "Peak Impact", "cue": "resonant dimensional rift ignition surge and wide cinematic tail", "lyrics": ""},
        ],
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

    # Game BGM & Retro Chiptune (60-75s 6-stage loopable BGM)
    if cat in ("game-bgm", "game-retro"):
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


_ABC_BARLINE_SPLIT_RE = re.compile(r"(?:\[\||:\|(?::|\|)?|\|(?:\||\]|:)?)")
_ABC_QUOTED_STR_RE = re.compile(r'"[^"]*"')
_ABC_INLINE_FIELD_RE = re.compile(r"\[[A-Za-z]:[^\]]*\]")
_ABC_INLINE_VOICE_RE = re.compile(r"^\[V\s*:\s*([^\]]+)\]\s*(.*)$")
_ABC_NOTE_OR_REST_RE = re.compile(r"[A-Ga-gzZxX]")


def _parse_beats_per_bar(ts_raw: Any) -> float | None:
    """Convert a time-signature value (e.g. 4, '4/4', 3, '3/4', 6, '6/8') into quarter-note beats per bar."""
    if ts_raw in (None, ""):
        return None
    if isinstance(ts_raw, (int, float)):
        val = int(round(float(ts_raw)))
        if val == 6:
            return 3.0
        if val == 9:
            return 4.5
        if val == 12:
            return 6.0
        if 2 <= val <= 12:
            return float(val)
        return None
    text = str(ts_raw).strip()
    if not text:
        return None
    if text == "C" or text == "C|":
        return 4.0
    if "/" in text:
        num_s, den_s = text.split("/", 1)
        try:
            num = float(num_s.strip())
            den = float(den_s.strip())
            if num > 0 and den > 0:
                return (num / den) * 4.0
        except ValueError:
            return None
        return None
    try:
        val = int(round(float(text)))
    except ValueError:
        return None
    if val == 6:
        return 3.0
    if val == 9:
        return 4.5
    if val == 12:
        return 6.0
    if 2 <= val <= 12:
        return float(val)
    return None


def _extract_abc_header_timing(score_text: str) -> tuple[float | None, float | None]:
    """Extract optional fallback (quarter_note_beats_per_bar, quarter_note_bpm) from ABC headers up to K:."""
    beats_per_bar: float | None = None
    bpm_val: float | None = None
    for raw in score_text.splitlines():
        line = raw.strip()
        if not line or line.startswith("%"):
            continue
        if len(line) >= 2 and line[1] == ":" and line[0].isalpha():
            key = line[0]
            val = line[2:].split("%", 1)[0].strip()
            if key == "M" and beats_per_bar is None:
                beats_per_bar = _parse_beats_per_bar(val)
            elif key == "Q" and bpm_val is None:
                m_frac = re.match(r"^(\d+)\s*/\s*(\d+)\s*=\s*(\d+(?:\.\d+)?)", val)
                if m_frac:
                    num = float(m_frac.group(1))
                    den = float(m_frac.group(2))
                    tempo = float(m_frac.group(3))
                    if num > 0 and den > 0 and tempo > 0:
                        bpm_val = max(40.0, min(240.0, tempo * (num / den) * 4.0))
                else:
                    m_plain = re.match(r"^(\d+(?:\.\d+)?)", val)
                    if m_plain:
                        tempo = float(m_plain.group(1))
                        if tempo > 0:
                            bpm_val = max(40.0, min(240.0, tempo))
            elif key == "K":
                break
    return beats_per_bar, bpm_val


def _estimate_abc_score_bars(score_text: str) -> int:
    """Estimate maximum bar count across voices in an ABC notation score (counted strictly after K:)."""
    voice_bars: dict[str, int] = {}
    current_voice = "_default"
    in_body = False
    for raw in score_text.splitlines():
        line = raw.strip()
        if not line or line.startswith("%"):
            continue
        if len(line) >= 2 and line[1] == ":" and line[0].isalpha():
            field = line[0]
            rest = line[2:].split("%", 1)[0].strip()
            if field == "K":
                in_body = True
            elif field == "V" and in_body:
                current_voice = rest.split()[0] if rest else "_default"
            continue
        if not in_body:
            continue
        # Strip trailing comments first
        body = line.split("%", 1)[0].strip()
        if not body:
            continue
        # Recognize leading inline [V: <id>] BEFORE stripping other inline fields
        inline_v = _ABC_INLINE_VOICE_RE.match(body)
        if inline_v:
            v_toks = inline_v.group(1).strip().split()
            current_voice = v_toks[0] if v_toks else "_default"
            body = inline_v.group(2).strip()
            if not body:
                continue
        # Strip other inline fields [K:...], [M:...], etc. and quoted chord symbols "..."
        body = _ABC_INLINE_FIELD_RE.sub("", body)
        body = _ABC_QUOTED_STR_RE.sub("", body).strip()
        if not body:
            continue
        # Split on barlines without double-counting ||, |], |:, :|, [|, :|:
        measures = [
            m.strip()
            for m in _ABC_BARLINE_SPLIT_RE.split(body)
            if m.strip() and _ABC_NOTE_OR_REST_RE.search(m)
        ]
        if measures:
            voice_bars[current_voice] = voice_bars.get(current_voice, 0) + len(measures)
    return max(voice_bars.values(), default=0)


def _parse_draft_lyrics_counts(draft_lyrics: str) -> tuple[int, int]:
    """Count [Section] headers and non-empty singable lyric lines in Method 2 draft lyrics."""
    section_cnt = 0
    lyric_lines = 0
    for raw_ln in draft_lyrics.splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        if ln.startswith("[") and ln.endswith("]") and len(ln) > 2:
            section_cnt += 1
        else:
            lyric_lines += 1
    return section_cnt, lyric_lines


def analyze_structure_duration_fit(comp: dict[str, Any]) -> dict[str, Any]:
    """Diagnose whether target duration aligns with creation mode & structure enforcement.

    Returns a dict including `"severity": "ok" | "advisory" | "warning"` across 3 tiers:
      1. Strict (`structure_enforced=True`, `severity="warning"` on mismatch):
         - `creation_mode == "vocal"` (real sung lyrics preserved to the LM),
         - explicit ABC `score` supplied (`has_score=True`), or
         - Method 2 (`instrumentalStrategy == "vocal-score-transfer"` / `form_method == "vocal-score-transfer"`)
           with non-empty `draftLyrics` / `draft_lyrics` (Step 1 writes a full vocal ABC score).
      2. Soft Advisory (`structure_enforced=False`, `severity="advisory"` on density mismatch):
         - Plain instrumental Method 1 without locked score: validates hard bounds (`12..600s`,
           `severity="warning"`) and provides non-blocking arrangement density guidance (with a
           generous `30–95s` window when `loopMode` / `loop_mode` is enabled).
      3. SFX: validates `<= 12s` (`sfx_too_long` with `severity="warning"`, otherwise `"ok"`).
    """
    raw_mode = str(comp.get("creationMode") or comp.get("creation_mode") or "").strip().lower()
    if raw_mode not in ("instrumental", "vocal", "sfx"):
        raw_mode = "instrumental" if comp.get("instrumental", True) else "vocal"

    dur_raw = comp.get("duration")
    dur = float(dur_raw) if dur_raw not in (None, "", 0) else None

    score_text = str(comp.get("score") or "").strip()
    has_score = bool(score_text)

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
                "severity": "warning",
                "structure_enforced": False,
                "recommended_min": rec_min,
                "recommended_max": rec_max,
                "recommended_duration": rec_dur,
                "suggested_blueprint_id": "sfx-oneshot",
                "zh-CN": f"当前处于 SFX 音效模式，但目标时长为 {dur:.0f}s（偏长，易演变为背景音乐）；建议控制在 1.5–8s。",
                "en": f"SFX mode is active with {dur:.0f}s duration (too long; may drift into music). Recommended: 1.5–8s.",
            }
        return {
            "status": "ok",
            "severity": "ok",
            "structure_enforced": False,
            "recommended_min": rec_min,
            "recommended_max": rec_max,
            "recommended_duration": dur or rec_dur,
            "suggested_blueprint_id": "sfx-transition" if (dur or 3.0) >= 4.0 else "sfx-oneshot",
            "zh-CN": "SFX 时长与单次/转场结构匹配良好",
            "en": "SFX duration matches one-shot/transition cue structure",
        }

    # Music modes (instrumental / vocal)
    inst_strategy = str(
        comp.get("instrumentalStrategy")
        or comp.get("instrumental_strategy")
        or comp.get("form_method")
        or ""
    ).strip().lower()
    draft_lyrics_text = str(comp.get("draftLyrics") or comp.get("draft_lyrics") or "").strip()
    draft_stage_cnt, draft_lyric_lines = (
        _parse_draft_lyrics_counts(draft_lyrics_text) if draft_lyrics_text else (0, 0)
    )
    is_method2 = (
        raw_mode == "instrumental"
        and inst_strategy == "vocal-score-transfer"
        and draft_lyric_lines > 0
        and not has_score
    )
    loop_mode = bool(
        comp.get("loopMode") if comp.get("loopMode") is not None else comp.get("loop_mode", False)
    )

    structure_enforced = (raw_mode == "vocal") or has_score or is_method2

    score_bars = _estimate_abc_score_bars(score_text) if has_score else 0
    use_score_bars = has_score and score_bars > 0

    if use_score_bars:
        abc_beats, abc_bpm = _extract_abc_header_timing(score_text)
        bpm_raw = comp.get("bpm")
        bpm_val: float | None = None
        if bpm_raw not in (None, ""):
            try:
                bpm_val = float(bpm_raw)
            except (TypeError, ValueError):
                bpm_val = None
        if bpm_val is None:
            bpm_val = abc_bpm if abc_bpm is not None else 110.0
        bpm_val = max(40.0, min(240.0, bpm_val))

        beats_per_bar = _parse_beats_per_bar(comp.get("timesignature"))
        if beats_per_bar is None:
            beats_per_bar = abc_beats if abc_beats is not None else 4.0

        est_sec = (beats_per_bar * score_bars * 60.0) / bpm_val
        rec_min = max(12, int(round(est_sec * 0.7)))
        rec_max = min(600, max(rec_min + 20, int(round(est_sec * 1.4))))
        rec_dur = max(12, min(600, int(round(est_sec / 5.0) * 5) or 15))
        suggested_bp = "cinematic-epic" if rec_dur >= 90 else "game-bgm-loop"
    elif has_score and stage_cnt == 0:
        rec_min, rec_max, rec_dur = 15, 180, 90
        suggested_bp = "cinematic-epic"
    elif is_method2:
        eff_draft_stages = (
            draft_stage_cnt
            if draft_stage_cnt > 0
            else max(2, min(8, (draft_lyric_lines + 3) // 4))
        )
        if eff_draft_stages <= 2:
            rec_min, rec_max = 25, 60
            suggested_bp = "game-bgm-loop"
        elif eff_draft_stages <= 4:
            rec_min, rec_max = 50, 100
            suggested_bp = "game-bgm-loop"
        elif eff_draft_stages <= 6:
            rec_min, rec_max = 75, 130
            suggested_bp = "cinematic-epic"
        elif eff_draft_stages <= 8:
            rec_min, rec_max = 95, 165
            suggested_bp = "rock-anime-op"
        else:
            rec_min, rec_max = 110, 210
            suggested_bp = "cinematic-epic"

        if draft_lyric_lines >= 12:
            rec_min = max(rec_min, 85)
            rec_max = max(rec_max, 135)
        elif 0 < draft_lyric_lines <= 6 and eff_draft_stages <= 4:
            rec_max = min(rec_max, 75)

        rec_dur = max(
            rec_min,
            min(rec_max, int(round((rec_min * 0.65 + rec_max * 0.35) / 5.0) * 5)),
        )
    else:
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

    # Plain instrumental Method 1 (WITHOUT explicit ABC score and WITHOUT Method 2 draft lyrics)
    if not structure_enforced:
        if dur is None:
            return {
                "status": "ok",
                "severity": "ok",
                "structure_enforced": False,
                "recommended_min": 30 if loop_mode else 15,
                "recommended_max": 95 if loop_mode else 180,
                "recommended_duration": 55 if loop_mode else rec_dur,
                "suggested_blueprint_id": "game-earworm-loop" if loop_mode else suggested_bp,
                "zh-CN": "自动时长模式：纯音乐模式下模型将自动规划时长与宏观段落（仅人声歌词、方式 ② 写谱转器乐或显式 ABC 总谱会硬绑定段落结构）",
                "en": "Auto duration: in instrumental mode the model plans duration and macro sections automatically (only vocal lyrics, Method 2 vocal-to-score transfer, or an explicit ABC score hard-binds section structure)",
            }
        if dur < 12.0:
            return {
                "status": "music_too_short",
                "severity": "warning",
                "structure_enforced": False,
                "recommended_min": 30 if loop_mode else 15,
                "recommended_max": 95 if loop_mode else 180,
                "recommended_duration": 45 if loop_mode else rec_dur,
                "suggested_blueprint_id": "sfx-oneshot",
                "zh-CN": f"当前时长仅 {dur:.1f}s；若要制作短音效建议切换到「影视音效 SFX」模式，或将音乐拉长至 15s+。",
                "en": f"Duration is only {dur:.1f}s; switch to Film SFX mode for sound effects or extend music to 15s+.",
            }
        if dur > 600.0:
            return {
                "status": "too_long",
                "severity": "warning",
                "structure_enforced": False,
                "recommended_min": 15,
                "recommended_max": 600,
                "recommended_duration": 180,
                "suggested_blueprint_id": suggested_bp,
                "zh-CN": f"目标时长 {int(dur)}s 超出 600s 引擎上限；请将音乐时长控制在 12–600s 内。",
                "en": f"Target duration {int(dur)}s exceeds the 600s engine maximum; keep music length within 12–600s.",
            }

        # Game loop mode uses a dedicated generous 30-95s window (advisory only outside <25s / >110s)
        if loop_mode:
            if dur < 25.0:
                return {
                    "status": "too_short_for_structure",
                    "severity": "advisory",
                    "structure_enforced": False,
                    "recommended_min": 30,
                    "recommended_max": 95,
                    "recommended_duration": 45,
                    "suggested_blueprint_id": "game-earworm-loop",
                    "zh-CN": f"循环编排建议：游戏循环 BGM 目标仅 {int(dur)}s 偏短（推荐 30–95s），动机尚未充分展开便要衔接循环；建议同步至 45s。",
                    "en": f"Loop arrangement advisory: {int(dur)}s is tight for a seamless game BGM loop (ideal 30–95s); consider syncing to 45s so the main hook can breathe.",
                }
            if dur > 110.0:
                return {
                    "status": "too_long_for_structure",
                    "severity": "advisory",
                    "structure_enforced": False,
                    "recommended_min": 30,
                    "recommended_max": 95,
                    "recommended_duration": 60,
                    "suggested_blueprint_id": "game-earworm-loop",
                    "zh-CN": f"循环编排建议：游戏循环 BGM 目标 {int(dur)}s 偏长（推荐 30–95s），易削弱洗脑循环凝聚力；建议同步至 60s 或套用游戏循环蓝图。",
                    "en": f"Loop arrangement advisory: {int(dur)}s is long for a tight earworm game loop (ideal 30–95s); consider syncing to 60s or applying the game-loop blueprint.",
                }
            return {
                "status": "ok",
                "severity": "ok",
                "structure_enforced": False,
                "recommended_min": 30,
                "recommended_max": 95,
                "recommended_duration": int(round(dur)),
                "suggested_blueprint_id": "game-earworm-loop",
                "zh-CN": f"游戏循环 BGM 时长匹配良好（{int(round(dur))}s · 适配 30–95s 循环区间）",
                "en": f"Game BGM loop duration well matched ({int(round(dur))}s · ideal 30–95s loop window)",
            }

        # Standard Method 1 instrumental: soft arrangement density advisory when stage count strongly mismatches duration
        if stage_cnt > 0:
            if dur > rec_max + 20:
                if stage_cnt >= 6:
                    bp_target = "rock-anime-op"
                else:
                    bp_target = "cinematic-epic" if dur >= 115 else "game-bgm-loop"
                return {
                    "status": "too_long_for_structure",
                    "severity": "advisory",
                    "structure_enforced": False,
                    "recommended_min": rec_min,
                    "recommended_max": rec_max,
                    "recommended_duration": rec_dur,
                    "suggested_blueprint_id": bp_target,
                    "zh-CN": f"编排密度建议：目标 {int(dur)}s 但仅配置了 {stage_cnt} 个阶段（纯音乐阶段用于引导编排演进密度而非硬锁 LM 段数），后半段可能偏单调；建议同步推荐时长（{rec_dur}s）或套用多段曲式蓝图。",
                    "en": f"Arrangement density advisory: {int(dur)}s target has only {stage_cnt} stages (instrumental stages guide arrangement density rather than hard-locking LM section count), which may feel sparse; consider syncing to {rec_dur}s or applying a fuller blueprint.",
                }
            if dur < rec_min - 15:
                return {
                    "status": "too_short_for_structure",
                    "severity": "advisory",
                    "structure_enforced": False,
                    "recommended_min": rec_min,
                    "recommended_max": rec_max,
                    "recommended_duration": rec_dur,
                    "suggested_blueprint_id": "short-clip",
                    "zh-CN": f"编排密度建议：当前 {stage_cnt} 个阶段提示塞入 {int(dur)}s 偏紧凑（纯音乐阶段用于引导编排演进密度而非硬锁 LM 段数）；建议拉长至 {rec_dur}s 或切换短片蓝图。",
                    "en": f"Arrangement density advisory: {stage_cnt} stage cues packed into {int(dur)}s is crowded (instrumental stages guide arrangement density rather than hard-locking LM section count); consider extending to {rec_dur}s or switching to a compact blueprint.",
                }

        return {
            "status": "ok",
            "severity": "ok",
            "structure_enforced": False,
            "recommended_min": rec_min if stage_cnt > 0 else 15,
            "recommended_max": rec_max if stage_cnt > 0 else 600,
            "recommended_duration": int(round(dur)),
            "suggested_blueprint_id": suggested_bp,
            "zh-CN": f"纯音乐时长与编排密度匹配良好（{int(round(dur))}s）；段落标签用于引导织体与编排演进密度",
            "en": f"Instrumental duration & arrangement density well matched ({int(round(dur))}s); stage tags guide texture and arrangement progression",
        }

    # Strict tier: Vocal mode OR explicit ABC score locked OR Method 2 vocal-score-transfer with draftLyrics
    if use_score_bars:
        unit_zh = f"{score_bars} 小节"
        unit_en = f"{score_bars} bars"
    elif has_score and stage_cnt == 0:
        unit_zh = "已锁定总谱"
        unit_en = "locked ABC score"
    elif is_method2:
        eff_ds = draft_stage_cnt if draft_stage_cnt > 0 else max(2, min(8, (draft_lyric_lines + 3) // 4))
        unit_zh = f"写谱草稿 {eff_ds} 段（{draft_lyric_lines} 行）"
        sec_word = "section" if eff_ds == 1 else "sections"
        line_word = "line" if draft_lyric_lines == 1 else "lines"
        unit_en = f"{eff_ds} draft-lyric {sec_word} ({draft_lyric_lines} {line_word})"
    else:
        unit_zh = f"{stage_cnt} 个段落"
        unit_en = f"{stage_cnt} stages"

    if dur is None:
        if raw_mode == "vocal" and not use_score_bars:
            zh_msg = f"自动时长模式：人声模式下模型将依据当前 {stage_cnt} 个段落与歌词自动规划时长（预计 {rec_min}–{rec_max}s）"
            en_msg = f"Auto duration: in vocal mode the model will plan length from your {stage_cnt} lyric sections (~{rec_min}–{rec_max}s)"
        elif is_method2:
            zh_msg = f"自动时长模式：方式 ② 写谱转纯器乐将依据 {unit_zh} 自动规划总谱时长（预计 {rec_min}–{rec_max}s）"
            en_msg = f"Auto duration: Method 2 vocal-to-score transfer will plan score length from {unit_en} (~{rec_min}–{rec_max}s)"
        elif use_score_bars:
            zh_msg = f"自动时长模式：已锁定 ABC 总谱（{score_bars} 小节），模型将依据乐谱结构自动规划时长（预计 {rec_min}–{rec_max}s）"
            en_msg = f"Auto duration: ABC score is locked ({score_bars} bars); the model will follow your score structure (~{rec_min}–{rec_max}s)"
        else:
            zh_msg = f"自动时长模式：已锁定 ABC 总谱，模型将依据乐谱结构自动规划时长（预计 {rec_min}–{rec_max}s）"
            en_msg = f"Auto duration: ABC score is locked; the model will follow your score structure (~{rec_min}–{rec_max}s)"
        return {
            "status": "ok",
            "severity": "ok",
            "structure_enforced": True,
            "recommended_min": rec_min,
            "recommended_max": rec_max,
            "recommended_duration": rec_dur,
            "suggested_blueprint_id": suggested_bp,
            "zh-CN": zh_msg,
            "en": en_msg,
        }

    if dur < 12.0:
        return {
            "status": "music_too_short",
            "severity": "warning",
            "structure_enforced": True,
            "recommended_min": rec_min,
            "recommended_max": rec_max,
            "recommended_duration": rec_dur,
            "suggested_blueprint_id": "sfx-oneshot",
            "zh-CN": f"当前时长仅 {dur:.1f}s；若要制作短音效建议切换到「影视音效 SFX」模式，或将音乐拉长至 {rec_min}s+。",
            "en": f"Duration is only {dur:.1f}s; switch to Film SFX mode for sound effects or extend music to {rec_min}s+.",
        }

    if dur > 600.0:
        return {
            "status": "too_long",
            "severity": "warning",
            "structure_enforced": True,
            "recommended_min": rec_min,
            "recommended_max": min(600, rec_max),
            "recommended_duration": min(600, rec_dur),
            "suggested_blueprint_id": suggested_bp,
            "zh-CN": f"目标时长 {int(dur)}s 超出 600s 引擎上限；请将音乐时长控制在 12–600s 内。",
            "en": f"Target duration {int(dur)}s exceeds the 600s engine maximum; keep music length within 12–600s.",
        }

    if dur > rec_max + 15:
        bp_target = "modern-pop-full" if raw_mode == "vocal" else ("cinematic-epic" if dur >= 115 else "game-bgm-loop")
        if use_score_bars:
            zh_msg = f"时长与总谱失配：目标 {int(dur)}s 但已锁定乐谱仅 {unit_zh}（适合 {rec_min}–{rec_max}s），后半段易重复空转。建议缩短时长或扩充乐谱小节数。"
            en_msg = f"Duration/score mismatch: {int(dur)}s target with only {unit_en} (fits {rec_min}–{rec_max}s). Shorten duration or expand the ABC score."
        elif is_method2:
            zh_msg = f"方式 ② 草稿时长失配：目标 {int(dur)}s 远超 {unit_zh} 的推荐区间（{rec_min}–{rec_max}s），写谱后半段易拉长空转。建议同步推荐时长（{rec_dur}s）或扩充草稿段落。"
            en_msg = f"Method 2 draft mismatch: {int(dur)}s target exceeds {unit_en} (fits {rec_min}–{rec_max}s), risking stretched trailing bars. Sync to {rec_dur}s or expand draft lyrics."
        else:
            zh_msg = f"时长与桥段失配：目标 {int(dur)}s 但仅规划了 {unit_zh}（适合 {rec_min}–{rec_max}s），后半段易重复空转。建议一键套用双副歌/完整曲式蓝图。"
            en_msg = f"Duration/structure mismatch: {int(dur)}s target with only {unit_en} (fits {rec_min}–{rec_max}s). Expand to a full multi-section blueprint."
        return {
            "status": "too_long_for_structure",
            "severity": "warning",
            "structure_enforced": True,
            "recommended_min": rec_min,
            "recommended_max": rec_max,
            "recommended_duration": rec_dur,
            "suggested_blueprint_id": bp_target,
            "zh-CN": zh_msg,
            "en": en_msg,
        }

    if dur < rec_min - 10:
        if use_score_bars:
            zh_msg = f"总谱小节偏密：当前 {unit_zh} 建议 {rec_min}–{rec_max}s，设定 {int(dur)}s 可能导致后段乐谱被截断。"
            en_msg = f"Dense score: {unit_en} fit {rec_min}–{rec_max}s; {int(dur)}s may rush or truncate later bars."
        elif is_method2:
            zh_msg = f"方式 ② 草稿偏密：当前 {unit_zh} 建议 {rec_min}–{rec_max}s，设定 {int(dur)}s 可能导致 Step 1 写谱后半段副歌/尾声被截断；建议同步推荐时长（{rec_dur}s）。"
            en_msg = f"Dense Method 2 draft: {unit_en} fit {rec_min}–{rec_max}s; {int(dur)}s may rush or truncate Step 1 score sections. Sync to {rec_dur}s."
        else:
            zh_msg = f"段落偏密：当前 {unit_zh} 建议 {rec_min}–{rec_max}s，设定 {int(dur)}s 可能导致后段桥段/副歌被截断。"
            en_msg = f"Dense structure: {unit_en} fit {rec_min}–{rec_max}s; {int(dur)}s may rush or truncate later Chorus/Bridge."
        return {
            "status": "too_short_for_structure",
            "severity": "warning",
            "structure_enforced": True,
            "recommended_min": rec_min,
            "recommended_max": rec_max,
            "recommended_duration": rec_dur,
            "suggested_blueprint_id": "short-clip",
            "zh-CN": zh_msg,
            "en": en_msg,
        }

    return {
        "status": "ok",
        "severity": "ok",
        "structure_enforced": True,
        "recommended_min": rec_min,
        "recommended_max": rec_max,
        "recommended_duration": int(round(dur)),
        "suggested_blueprint_id": suggested_bp,
        "zh-CN": f"曲式结构与时长匹配良好（{unit_zh} · 适配 {rec_min}–{rec_max}s）",
        "en": f"Structure & duration well matched ({unit_en} · ideal {rec_min}–{rec_max}s)",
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

    # Append 6 Film & Cinema SFX presets
    for sp in SFX_PRESETS:
        if sp["id"] not in preset_by_id:
            presets.append(sp)
            preset_by_id[sp["id"]] = sp

    # Append V6.1 Retro Groove Signature Presets (Outrun Synthwave, Tokyo CityPop, Retro Funk)
    for rp in RETRO_GROOVE_PRESETS:
        if rp["id"] not in preset_by_id:
            presets.append(rp)
            preset_by_id[rp["id"]] = rp

    # Append V6.5 World Folk, East Asian & Nordic Neo-Folk Catalog + Non-Standard Scales
    apply_world_folk_catalog_upgrades(
        ensembles=ensembles,
        palettes=palettes,
        presets=presets,
        preset_by_id=preset_by_id,
        ensemble_by_id=ensemble_by_id,
    )

    # Append V7.2 High-Energy Guofeng Battle, Earworm Game Loops & Symphonic Boss Presets (55–60)
    apply_v72_catalog_upgrades(
        palettes=palettes,
        presets=presets,
        preset_by_id=preset_by_id,
    )

    # Append V7.3 Dedicated Locked-Caption 8-Bit Chiptune Presets (61–63)
    apply_v73_catalog_upgrades(
        palettes=palettes,
        presets=presets,
        preset_by_id=preset_by_id,
    )

    # Append V8.3 Game OST & Vocal OST Modes, Composable Blocks & 16 Presets (64–79)
    apply_v83_ost_catalog_upgrades(
        palettes=palettes,
        presets=presets,
        preset_by_id=preset_by_id,
    )


RETRO_GROOVE_PRESETS: list[dict[str, Any]] = [
    {
        "id": "43-synthwave-outrun-highway",
        "category": "world-electronic-ambient",
        "creation_mode": "instrumental",
        "icon": "sunset",
        "ensemble_id": "analog-synth-rig",
        "mode_flavor": "aeolian",
        "motif": {
            "en": "hypnotic repeating 4-bar ostinato motif",
            "zh-CN": "催眠重复 4 小节律动固定音型",
        },
        "name": {"zh-CN": "80s Outrun 霓虹公路 Synthwave", "en": "80s Outrun Neon Highway Synthwave"},
        "summary": {
            "zh-CN": "116 BPM 80 年代复古 Outrun 合成器波，模拟复音铜管主奏、Juno 铺底、脉冲 Moog 贝斯与门控混响鼓机。",
            "en": "116 BPM nostalgic 1980s outrun synthwave with analog polysynth brass lead, Juno pads, pulsing Moog bass, and gated-reverb drums.",
        },
        "accent": "#ec4899",
        "style": {
            "zh-CN": "80 年代复古 Outrun 霓虹公路合成器波 Synthwave 器乐",
            "en": "Nostalgic 1980s outrun sunset highway synthwave electronic instrumental",
        },
        "instruments": {
            "lead": ["nostalgic 1980s analog polysynth brass lead"],
            "harmony": ["lush analog Juno synth pads", "driving sawtooth arpeggios"],
            "bass": ["pulsing 1980s Moog synth bass"],
            "rhythm": ["punchy gated-reverb 80s drums"],
            "texture": ["warm analog tape saturation sheen"],
        },
        "emotion": {
            "zh-CN": "怀旧、炽热、自由驰骋与浪漫复古霓虹感",
            "en": "nostalgic, exhilarating, neon-lit, heroic, and retro-futuristic",
        },
        "dynamic_arc": {
            "zh-CN": "模拟琶音与脉冲低音疾驰开篇，层叠复音铜管副歌爆发，桥段滤镜悬停后霓虹高潮再现",
            "en": "pulsing Moog arpeggio intro launching into soaring polysynth brass chorus, filtered neon breakdown, and triumphant highway climax",
        },
        "atmosphere": {
            "zh-CN": "落日余晖下的 80 年代复古紫红霓虹海岸高速公路",
            "en": "1980s sunset magenta-and-cyan neon coastal highway night drive",
        },
        "mixing_post": [
            "warm analog tape saturation",
            "wide cinematic stereo panorama",
            "tight sidechain compression groove",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 116,
        "keyscale": "A minor",
        "timesignature": 4,
        "duration": 90,
        "abc": False,
        "loop_penalty": 1.25,
        "seed": 7611,
        "sections": [
            {"tag": "Intro", "cue": "pulsing 1980s Moog bass arpeggio and warm analog tape shimmer", "lyrics": ""},
            {"tag": "Main Theme A", "cue": "nostalgic analog polysynth brass lead over gated-reverb 80s drums", "lyrics": ""},
            {"tag": "Counter-Melody B", "cue": "lush Juno synth pad chords and driving sawtooth arpeggios", "lyrics": ""},
            {"tag": "Breakdown", "cue": "low-pass filtered neon pads and half-time retro tom fill", "lyrics": ""},
            {"tag": "Climax A'", "cue": "full soaring polysynth lead with wide stereo sidechain lift", "lyrics": ""},
            {"tag": "Outro", "cue": "analog arpeggio cruising smoothly into tape-warm fade", "lyrics": ""},
        ],
        "expected_profile": {
            "energy": "high",
            "percussive": True,
            "stereo_wide": True,
            "vocal": False,
        },
    },
    {
        "id": "44-citypop-tokyo-sunset",
        "category": "pop-rock-vocal",
        "creation_mode": "instrumental",
        "icon": "sparkles",
        "ensemble_id": "pop-rock-band",
        "mode_flavor": "ionian",
        "motif": {
            "en": "catchy syncopated melodic hook riff",
            "zh-CN": "抓耳切分律动流行主钩乐句",
        },
        "name": {"zh-CN": "80s 东京夏夜 CityPop · 器乐经典", "en": "1980s Tokyo Summer CityPop · Instrumental"},
        "summary": {
            "zh-CN": "112 BPM 黄金年代日系 CityPop 都市流行器乐，闪耀 DX7 FM 电钢、Slap 弹跳贝斯、合唱清音吉他与华丽铜管弦乐。",
            "en": "112 BPM golden-era 1980s Japanese CityPop instrumental with sparkling DX7 FM keys, bouncy slap bass, chorus guitar, and glossy brass & strings.",
        },
        "accent": "#f59e0b",
        "style": {
            "zh-CN": "1980 年代黄金日系都市流行 CityPop 轻放克器乐",
            "en": "Golden-era 1980s Japanese CityPop urban pop-funk instrumental",
        },
        "instruments": {
            "lead": [
                "sparkling 1980s Yamaha DX7 FM electric piano",
                "bright synth-pop brass stab hook",
                "expressive soaring alto saxophone solo",
            ],
            "harmony": [
                "clean chorus-drenched city-pop rhythm guitar",
                "lush glossy 1980s studio strings",
            ],
            "bass": ["bouncy syncopated slap electric bass"],
            "rhythm": ["crisp tight 1980s studio pop-funk drums"],
            "texture": [
                "bright crisp handclaps & tambourine accents",
                "crystalline micro-arpeggio starlight",
            ],
        },
        "emotion": {
            "zh-CN": "璀璨、浪漫、夏日海风般清爽与复古都市微甜",
            "en": "sparkling, breezy, romantic, nostalgic, and glossy urban summer joy",
        },
        "dynamic_arc": {
            "zh-CN": "轻盈电钢吉他稀疏开篇与收敛主歌，弦乐预副歌推升至铜管齐鸣副歌，桥段抽鼓切入深情中音萨克斯独奏与爵士离调转调，终极副歌拍手铃鼓全开后明快收束",
            "en": "airy DX7 intro and restrained sparse verse building through lush strings pre-chorus into triumphant brass chorus, drums-drop-out alto saxophone solo jazz-modulation bridge, and full sparkling finale with handclaps",
        },
        "atmosphere": {
            "zh-CN": "80 年代东京湾落日海滨高架与霓虹闪烁的夏夜都市",
            "en": "1980s Tokyo Bay sunset expressway and sparkling summer coastal skyline",
        },
        "mixing_post": [
            "polished radio-ready pop mastering",
            "lush studio plate reverb",
            "warm analog tape saturation",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 112,
        "keyscale": "F major",
        "timesignature": 4,
        "duration": 95,
        "abc": False,
        "loop_penalty": 1.32,
        "seed": 7614,
        "sections": [
            {"tag": "Intro", "cue": "airy sparkling Yamaha DX7 FM chimes and clean chorus guitar pickup, light minimal percussion", "lyrics": ""},
            {"tag": "Verse 1", "cue": "restrained intimate pocket with soft DX7 chords, muted clean funk guitar, gentle rimshot, and sparse slap bass", "lyrics": ""},
            {"tag": "Pre-Chorus", "cue": "lush 1980s studio strings swelling upward with crisp snare and tom fill building lift", "lyrics": ""},
            {"tag": "Chorus 1", "cue": "full bright punchy brass horn stabs, soaring glossy strings, active slap bass, crisp handclaps, and tight studio pop-funk drums", "lyrics": ""},
            {"tag": "Bridge", "cue": "drums drop to tight hi-hat and walking bass pocket as expressive soaring alto saxophone solo plays over silky maj7 jazz-modulation chords", "lyrics": ""},
            {"tag": "Final Chorus", "cue": "uplifting bright key-lift full band return with brass stabs, alto saxophone counter-melody, DX7 runs, strings, and tambourine sparkle", "lyrics": ""},
            {"tag": "Outro", "cue": "crisp clean guitar and brass turnaround fading smoothly into shimmering DX7 chords", "lyrics": ""},
        ],
        "expected_profile": {
            "energy": "high",
            "percussive": True,
            "stereo_wide": True,
            "vocal": False,
        },
    },
    {
        "id": "45-retro-groove-funk",
        "category": "pop-rock-vocal",
        "creation_mode": "instrumental",
        "icon": "disc",
        "ensemble_id": "pop-rock-band",
        "mode_flavor": "dorian",
        "motif": {
            "en": "catchy syncopated melodic hook riff",
            "zh-CN": "抓耳切分律动流行主钩乐句",
        },
        "name": {"zh-CN": "复古律动 Funk · Slap 贝斯与铜管", "en": "Retro Groove Funk · Slap Bass & Horns"},
        "summary": {
            "zh-CN": "106 BPM 纯正 70s/80s 复古放克 Funk 器乐，弹跳 Slap 击弦贝斯、哇音切弦吉他、Clavinet 电键与凌厉铜管齐奏。",
            "en": "106 BPM classic 1970s/80s retro funk groove instrumental with slap-and-pop bass, wah-wah rhythm guitar, Clavinet riffs, and punchy horn section.",
        },
        "accent": "#ea580c",
        "style": {
            "zh-CN": "经典 70/80 年代复古放克 Funk 铜管律动器乐",
            "en": "Classic 1970s and 1980s retro groove funk band instrumental",
        },
        "instruments": {
            "lead": ["punchy retro funk brass horn section", "syncopated percussive Clavinet riff"],
            "harmony": ["crisp wah-wah muted clean funk guitar"],
            "bass": ["bouncy syncopated slap electric bass"],
            "rhythm": ["tight dry pocket funk drums with crisp hi-hats"],
            "texture": ["natural live guitar amp room air"],
        },
        "emotion": {
            "zh-CN": "律动十足、洒脱火热、令人忍不住摇摆起舞",
            "en": "infectious, groovy, energetic, confident, and irresistibly danceable",
        },
        "dynamic_arc": {
            "zh-CN": "干爽底鼓与 Slap 贝斯瞬间锁定律动口袋，铜管与哇音吉他交替呼应，中段贝斯加花爆燃回归",
            "en": "tight drum-and-slap-bass pocket opening into punchy horn stabs, wah-wah guitar interplay, funky bass breakdown, and explosive full-band finale",
        },
        "atmosphere": {
            "zh-CN": "充满模拟温度与现场火花的 70/80 年代复古放克录音棚与舞池",
            "en": "vibrant 1970s/80s analog funk studio session and golden disco-funk dancefloor",
        },
        "mixing_post": [
            "crisp punchy modern transient snap",
            "raw live garage band studio glue",
            "warm analog tape saturation",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 106,
        "keyscale": "E minor",
        "timesignature": 4,
        "duration": 90,
        "abc": False,
        "loop_penalty": 1.28,
        "seed": 7613,
        "sections": [
            {"tag": "Intro", "cue": "tight pocket funk drums, crisp hi-hats, and bouncy slap bass vamp", "lyrics": ""},
            {"tag": "Main Groove A", "cue": "wah-wah muted funk guitar scratch and syncopated Clavinet riff", "lyrics": ""},
            {"tag": "Horn Chorus", "cue": "punchy brass horn section stabs locking with energetic slap bass", "lyrics": ""},
            {"tag": "Bass Break", "cue": "stripped-back slap-and-pop electric bass solo over crisp snare pocket", "lyrics": ""},
            {"tag": "Climax Groove", "cue": "full funk band horns, Clavinet, and wah guitar firing together", "lyrics": ""},
            {"tag": "Outro", "cue": "tight syncopated horn hit cadence on the one", "lyrics": ""},
        ],
        "expected_profile": {
            "energy": "high",
            "percussive": True,
            "stereo_wide": True,
            "vocal": False,
        },
    },
]
