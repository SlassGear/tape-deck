"""V7.2 Catalog Expansion: Game Earworm Loop Blueprint, 4 Curated 6-Section Draft Lyrics Templates,
High-Energy Guofeng & Symphonic Boss Instruments, and 6 Presets (55–60, bringing total to 60 = 54 Music + 6 SFX).
"""

from __future__ import annotations

from typing import Any

# 9th Curated Musical Form Blueprint: Seamless Game Earworm Loop (40-60s)
GAME_EARWORM_LOOP_BLUEPRINT: dict[str, Any] = {
    "id": "game-earworm-loop",
    "mode": "instrumental",
    "icon": "gamepad",
    "accent": "#10b981",
    "name": {
        "zh-CN": "游戏洗脑循环 BGM (40–60s)",
        "en": "Game Earworm BGM Loop (40–60s)",
    },
    "summary": {
        "zh-CN": "高辨识度 4 段游戏循环：Hook A1 → 叠加 A2 → 反差过门 B → 巅峰回扣循环（无淡出）",
        "en": "Addictive 4-stage game loop: Hook A1 -> Layered A2 -> Turnaround B -> Seamless Loop Return (no fade-out)",
    },
    "recommended_duration": 50,
    "min_duration": 35,
    "max_duration": 70,
    "loop_mode": True,
    "loop_penalty": 1.05,
    "stages": [
        {
            "tag": "Hook A1",
            "cue": "immediate catchy 4-bar earworm main hook establishing high-energy groove",
            "lyrics": "",
        },
        {
            "tag": "Hook A2",
            "cue": "hook repeats brighter with layered counter-rhythm and punchy percussion",
            "lyrics": "",
        },
        {
            "tag": "Turnaround B",
            "cue": "short energetic contrasting turnaround phrase keeping tension alive",
            "lyrics": "",
        },
        {
            "tag": "Loop Return",
            "cue": "full-energy climax return locked seamlessly to opening groove with no fade-out",
            "lyrics": "",
        },
    ],
}

# New V7.2 Instruments across Lead / Harmony / Rhythm with valid family tags & bilingual labels
V72_INSTRUMENTS: dict[str, list[dict[str, Any]]] = {
    "lead": [
        {
            "en": "piercing Chinese suona horn",
            "zh-CN": "破空唢呐",
            "ensembles": ["guofeng-folk-ensemble"],
            "family": "guofeng-world",
        },
        {
            "en": "aggressive distorted electric guitar",
            "zh-CN": "高燃失真电吉他",
            "ensembles": ["pop-rock-band", "symphony-orchestra"],
            "family": "band-pop",
        },
        {
            "en": "shredding electric guitar solo",
            "zh-CN": "电吉他极速独奏",
            "ensembles": ["pop-rock-band", "symphony-orchestra"],
            "family": "band-pop",
        },
        {
            "en": "dramatic gothic pipe organ",
            "zh-CN": "哥特管风琴",
            "ensembles": ["symphony-orchestra"],
            "family": "orchestral",
        },
    ],
    "harmony": [
        {
            "en": "fierce spiccato orchestral strings ostinato",
            "zh-CN": "疾速短弓交响弦乐固定音型",
            "ensembles": ["symphony-orchestra", "guofeng-folk-ensemble"],
            "family": "orchestral",
        },
        {
            "en": "heroic orchestral brass stabs",
            "zh-CN": "史诗交响铜管齐鸣",
            "ensembles": ["symphony-orchestra"],
            "family": "orchestral",
        },
    ],
    "rhythm": [
        {
            "en": "Chinese woodblock and small tanggu drum",
            "zh-CN": "木鱼梆子与小堂鼓",
            "ensembles": ["guofeng-folk-ensemble"],
            "family": "guofeng-world",
        },
        {
            "en": "tight Chinese battle drums",
            "zh-CN": "紧凑小战鼓",
            "ensembles": ["guofeng-folk-ensemble"],
            "family": "guofeng-world",
        },
        {
            "en": "pounding double-kick rock drums and orchestral timpani",
            "zh-CN": "双踩重鼓与交响定音鼓",
            "ensembles": ["symphony-orchestra", "pop-rock-band"],
            "family": "orchestral",
        },
    ],
}

V72_ATMOSPHERES: list[dict[str, Any]] = [
    {
        "en": "lantern-lit Tang Dynasty Changan festival market street",
        "zh-CN": "灯火璀璨的盛唐长安烟火街市",
    },
    {
        "en": "storm-lit ancient mountain fortress final boss arena",
        "zh-CN": "雷云蔽日的古阵绝巅魔尊决战台",
    },
    {
        "en": "gothic cathedral obsidian citadel final trial chamber",
        "zh-CN": "暗黑哥特黑曜石圣殿终焉试炼场",
    },
]

# 4 Curated 6-Section Draft Lyrics Templates for Method 2 (Vocal-to-Instrumental Score Transfer)
DRAFT_LYRICS_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "guofeng-battle-6",
        "name": {
            "zh-CN": "国风高燃战斗 6 段 · 中文",
            "en": "Guofeng Epic Battle (6-Stage · ZH)",
        },
        "summary": {
            "zh-CN": "适合 130–144 BPM 国风破阵/Boss 战纯器乐转谱：强节奏双副歌 + 蓄力战鼓桥段。",
            "en": "High-octane 130–144 BPM Chinese battle template with anthemic dual choruses and war-drum standoff bridge.",
        },
        "language": "zh",
        "recommended_duration": 100,
        "lyrics": (
            "[Intro - sharp guzheng sweep, deep war drums and bronze gong]\n\n"
            "[Verse 1 - driving pipa tremolo and galloping war drums]\n"
            "黑云压城铁马破霜来\n"
            "残阳如血孤旗迎风开\n"
            "长枪直指千军列阵前\n"
            "一声战鼓震落九重天\n\n"
            "[Chorus 1 - soaring bamboo flute, erhu, piercing suona and taiko]\n"
            "破阵长风万里卷尘沙\n"
            "烈火焚天踏碎旧山河\n"
            "此去横刀纵马不回头\n"
            "誓以孤锋斩尽千重魔\n\n"
            "[Bridge - tense half-time guzheng standoff with rising war drum rolls]\n"
            "刀光未冷杀气凝霜雪\n"
            "鼓声急骤天地暗无光\n"
            "蓄势一击风云皆变色\n\n"
            "[Final Chorus - explosive full-ensemble climax with suona, dizi and strings]\n"
            "破阵长风万里卷尘沙\n"
            "烈火焚天踏碎旧山河\n"
            "此去横刀纵马不回头\n"
            "誓以孤锋斩尽千重魔\n\n"
            "[Outro - decisive war drum slam and resonant bronze gong]"
        ),
    },
    {
        "id": "guofeng-wuxia-6",
        "name": {
            "zh-CN": "国风武侠江湖 6 段 · 中文",
            "en": "Guofeng Wuxia Jianghu (6-Stage · ZH)",
        },
        "summary": {
            "zh-CN": "适合 110–124 BPM 国风武侠/仙侠大主题：洒脱双副歌 + 柔情古筝二胡桥段。",
            "en": "110–124 BPM heroic Chinese wuxia template with soaring dual choruses and lyrical guzheng/erhu bridge.",
        },
        "language": "zh",
        "recommended_duration": 105,
        "lyrics": (
            "[Intro - misty bamboo flute and flowing guzheng arpeggio]\n\n"
            "[Verse 1 - crisp pipa rhythm and steady martial percussion]\n"
            "青衫仗剑独行古道边\n"
            "竹林风起落叶映寒天\n"
            "一壶烈酒敬过旧山川\n"
            "少年意气从未负流年\n\n"
            "[Chorus 1 - soaring erhu, dizi lead and thunderous taiko drums]\n"
            "笑傲江湖纵马踏云烟\n"
            "长剑如虹照破万里关\n"
            "纵使风雨漫天路难行\n"
            "一腔孤勇不改少年心\n\n"
            "[Bridge - intimate lyrical guzheng and solo erhu emotional interlude]\n"
            "月落霜桥谁在听萧声\n"
            "故人远去星河仍长明\n"
            "回首尘烟轻叹再启程\n\n"
            "[Final Chorus - triumphant full-ensemble wuxia climax]\n"
            "笑傲江湖纵马踏云烟\n"
            "长剑如虹照破万里关\n"
            "纵使风雨漫天路难行\n"
            "一腔孤勇不改少年心\n\n"
            "[Outro - lingering solo guzheng harmonic fade]"
        ),
    },
    {
        "id": "synthpop-modern-6",
        "name": {
            "zh-CN": "现代流行 / Synthwave 6 段 · English",
            "en": "Modern Synthpop / Outrun (6-Stage · EN)",
        },
        "summary": {
            "zh-CN": "适合 108–124 BPM Synthwave / CityPop / 现代流行器乐：抓耳双副歌 + 浪漫夜间桥段。",
            "en": "108–124 BPM modern synthwave/citypop template with soaring dual-chorus hook and atmospheric midnight bridge.",
        },
        "language": "en",
        "recommended_duration": 105,
        "lyrics": (
            "[Intro - shimmering analog synth pads and pulsing 16th-note arpeggio]\n\n"
            "[Verse 1 - driving Moog bassline and punchy gated-reverb drums]\n"
            "Neon reflections burning on the midnight lane\n"
            "Headlights cutting through the silver coastal rain\n"
            "Radio waves are pulling us beyond the dark\n"
            "Every distant skyline lighting up a spark\n\n"
            "[Chorus 1 - soaring bright synth lead and retro brass stabs]\n"
            "Drive into the horizon till the shadows break\n"
            "Chasing every golden memory we make\n"
            "Feel the electric heartbeat rising in the night\n"
            "We are racing forward in the neon light\n\n"
            "[Bridge - dreamy atmospheric pad breakdown with expressive guitar solo]\n"
            "Hold the quiet moment as the city glows\n"
            "Riding on the signal where the ocean flows\n"
            "Turn the fire higher till the morning comes\n\n"
            "[Final Chorus - explosive wide-stereo full-arrangement climax]\n"
            "Drive into the horizon till the shadows break\n"
            "Chasing every golden memory we make\n"
            "Feel the electric heartbeat rising in the night\n"
            "We are racing forward in the neon light\n\n"
            "[Outro - warm tape-delayed synth arpeggio fade]"
        ),
    },
    {
        "id": "epic-adventure-6",
        "name": {
            "zh-CN": "史诗冒险 / 幻想 6 段 · English",
            "en": "Epic Adventure & Fantasy (6-Stage · EN)",
        },
        "summary": {
            "zh-CN": "适合 116–140 BPM 奇幻管弦 / JRPG 冒险 / 8-bit 史诗转谱：英雄双副歌 + 命运转折桥段。",
            "en": "116–140 BPM heroic fantasy, JRPG orchestral, or chiptune adventure template with triumphant dual choruses.",
        },
        "language": "en",
        "recommended_duration": 100,
        "lyrics": (
            "[Intro - noble horn call and shimmering harp arpeggio]\n\n"
            "[Verse 1 - brisk marching snare and bright adventurous strings]\n"
            "Beyond the sunlit valley lies an open sky\n"
            "Ancient banners calling where the eagles fly\n"
            "Footsteps on the mountain crossing every tide\n"
            "Courage burning steady as our stars align\n\n"
            "[Chorus 1 - soaring brass fanfare and full orchestral theme]\n"
            "Rise above the tempest into endless dawn\n"
            "Carry every promise till the night is gone\n"
            "Sound the golden trumpet over land and sea\n"
            "This is where our legend finally breaks free\n\n"
            "[Bridge - tender stripped-back reflection swelling to dramatic timpani]\n"
            "Even in the silence when the clouds grow tall\n"
            "Hear the distant echo answering the call\n"
            "Every flame awakens ready for the climb\n\n"
            "[Final Chorus - grand fortissimo heroic climax with full choir halo]\n"
            "Rise above the tempest into endless dawn\n"
            "Carry every promise till the night is gone\n"
            "Sound the golden trumpet over land and sea\n"
            "This is where our legend finally breaks free\n\n"
            "[Outro - triumphant resolving cadence and hall resonance]"
        ),
    },
]

DRAFT_LYRICS_TEMPLATE_BY_ID: dict[str, dict[str, Any]] = {
    t["id"]: t for t in DRAFT_LYRICS_TEMPLATES
}

# 6 New Musician Presets (55–60, bringing total to 60 = 54 Music + 6 SFX)
V72_PRESETS: list[dict[str, Any]] = [
    {
        "id": "55-guofeng-battle-epic",
        "category": "world-electronic-ambient",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "icon": "swords",
        "ensemble_id": "guofeng-folk-ensemble",
        "mode_flavor": "chinese-shang",
        "motif": {
            "en": "lyrical pentatonic call-and-response phrasing",
            "zh-CN": "五声音阶高燃问答式破阵乐句",
        },
        "name": {
            "zh-CN": "疾风破阵 · 国风高速战斗史诗",
            "en": "Gale-Force Charge · Guofeng Battle Epic",
        },
        "summary": {
            "zh-CN": "138 BPM 高速燃向国风战斗史诗，方法① 自然 6 阶段配器走向：古筝急扫起势、琵琶铁骑轮指、竹笛二胡破空唢呐与重战鼓太鼓。",
            "en": "138 BPM blistering Chinese guofeng battle epic (Method 1 Organic Arc) with rapid pipa tremolo, soaring dizi/erhu, piercing suona horn, and war drums.",
        },
        "accent": "#ef4444",
        "style": {
            "zh-CN": "高速高燃的中国传统国风战阵史诗民乐合奏",
            "en": "Blistering high-octane Chinese guofeng battle epic folk-orchestral instrumental",
        },
        "instruments": {
            "lead": [
                "piercing Chinese suona horn",
                "Chinese pipa rapid tremolo lead",
                "bamboo dizi flute",
            ],
            "harmony": [
                "lyrical erhu strings",
                "fierce spiccato orchestral strings ostinato",
            ],
            "bass": ["resonant low Chinese gehu & ruan bass"],
            "rhythm": ["thunderous Chinese tanggu war drums & bronze gong"],
            "texture": ["subtle wind-chime ripples"],
        },
        "emotion": {
            "zh-CN": "高燃、凌厉、铁马金戈与破阵决胜气势",
            "en": "furious, heroic, fierce, urgent, and triumphant battlefield adrenaline",
        },
        "dynamic_arc": {
            "zh-CN": "古筝急扫与重战鼓铜锣起势，琵琶高速轮指铁骑推进，高亢竹笛二胡与太鼓正面交锋，桥段冷冽蓄力后破空唢呐全奏决战收刀",
            "en": "sharp guzheng sweep and gong opening, furious galloping pipa cavalry verse, explosive dizi and erhu chorus clash, tense drum-roll bridge, and piercing suona full-ensemble finale",
        },
        "atmosphere": {
            "zh-CN": "雷云蔽日的古阵绝巅魔尊决战台",
            "en": "storm-lit ancient mountain fortress final boss arena",
        },
        "mixing_post": [
            "crisp punchy modern transient snap",
            "wide cinematic stereo panorama",
            "natural uncompressed concert dynamic range",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 138,
        "keyscale": "D minor",
        "timesignature": 4,
        "duration": 95,
        "abc": True,
        "loop_penalty": 1.25,
        "seed": 7801,
        "sections": [
            {"tag": "Intro", "cue": "sharp guzheng sweep, deep war drums and bronze gong blade-draw opening", "lyrics": ""},
            {"tag": "Verse 1", "cue": "furious rapid Chinese pipa tremolo and galloping war drum cavalry rhythm", "lyrics": ""},
            {"tag": "Chorus 1", "cue": "soaring bamboo dizi flute, passionate erhu, and booming taiko frontline clash", "lyrics": ""},
            {"tag": "Bridge", "cue": "tense sparse guzheng standoff with accelerating Chinese war drum rolls", "lyrics": ""},
            {"tag": "Final Chorus", "cue": "piercing Chinese suona horn, fierce spiccato strings, and double-time pipa battle peak", "lyrics": ""},
            {"tag": "Outro", "cue": "decisive heavy war drum slam and resonant bronze gong finish", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": False},
    },
    {
        "id": "56-guofeng-battle-anthem",
        "category": "world-electronic-ambient",
        "creation_mode": "instrumental",
        "form_method": "vocal-score-transfer",
        "draft_lyrics_template_id": "guofeng-battle-6",
        "icon": "flame",
        "ensemble_id": "guofeng-folk-ensemble",
        "mode_flavor": "chinese-shang",
        "motif": {
            "en": "heroic ascending fifth fanfare motif",
            "zh-CN": "上行五度破阵长歌英雄号角动机",
        },
        "name": {
            "zh-CN": "破阵长歌 · 双副歌国风战曲（转谱器乐）",
            "en": "Battlefield Anthem · Dual-Chorus Guofeng (Score Transfer)",
        },
        "summary": {
            "zh-CN": "136 BPM 完整 6 段双副歌国风高燃战曲，内置方法②「6 段战词写谱 → Vocal→Ins 纯器乐转谱」配方，竹笛/唢呐/二胡/琵琶战鼓演绎。",
            "en": "136 BPM 6-stage dual-chorus Chinese battle anthem configured for Method 2 Vocal-to-Instrumental Score Transfer with dizi, suona, erhu, pipa, and taiko.",
        },
        "accent": "#dc2626",
        "style": {
            "zh-CN": "气吞山河的双副歌国风史诗战斗纯器乐主题曲",
            "en": "Anthemic dual-chorus epic Chinese guofeng battle instrumental theme",
        },
        "instruments": {
            "lead": [
                "piercing Chinese suona horn",
                "bamboo dizi flute",
                "lyrical erhu strings",
            ],
            "harmony": [
                "Chinese pipa rapid tremolo lead",
                "fierce spiccato orchestral strings ostinato",
            ],
            "bass": ["resonant low Chinese gehu & ruan bass"],
            "rhythm": ["thunderous Chinese tanggu war drums & bronze gong"],
            "texture": ["subtle wind-chime ripples"],
        },
        "emotion": {
            "zh-CN": "壮烈、高燃、双副歌宿命感与万军破阵气魄",
            "en": "anthemic, heroic, fierce, dramatic, and soaring battlefield determination",
        },
        "dynamic_arc": {
            "zh-CN": "古筝急扫战鼓铜锣起势，主歌琵琶高速行军，双副歌竹笛二胡唢呐与太鼓交锋爆发，半拍桥段滚鼓蓄力冲向终极高潮",
            "en": "guzheng sweep and gong intro, galloping pipa verse, soaring dizi/erhu/suona dual choruses over taiko, tense half-time drum-roll bridge, and explosive final battle climax",
        },
        "atmosphere": {
            "zh-CN": "雷云蔽日的古阵绝巅魔尊决战台",
            "en": "storm-lit ancient mountain fortress final boss arena",
        },
        "mixing_post": [
            "crisp punchy modern transient snap",
            "wide cinematic stereo panorama",
            "natural uncompressed concert dynamic range",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 136,
        "keyscale": "D minor",
        "timesignature": 4,
        "duration": 100,
        "abc": True,
        "loop_penalty": 1.2,
        "seed": 7802,
        "sections": [
            {"tag": "Intro", "cue": "sharp guzheng sweep, deep Chinese war drums and bronze gong strike", "lyrics": ""},
            {"tag": "Verse 1", "cue": "furious rapid percussive pipa tremolo and galloping battle percussion", "lyrics": ""},
            {"tag": "Chorus 1", "cue": "soaring bamboo flute, aggressive erhu and piercing suona over heavy taiko", "lyrics": ""},
            {"tag": "Bridge", "cue": "tense dramatic half-time bridge with rapid war-drum roll build-up", "lyrics": ""},
            {"tag": "Final Chorus", "cue": "explosive all-out full-ensemble final battle climax with suona and strings", "lyrics": ""},
            {"tag": "Outro", "cue": "sharp decisive war-drum slam and lingering bronze gong decay", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": False},
    },
    {
        "id": "57-guofeng-changan-loop",
        "category": "game-retro",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "loop_mode": True,
        "icon": "gamepad",
        "ensemble_id": "guofeng-folk-ensemble",
        "mode_flavor": "chinese-zhi",
        "motif": {
            "en": "catchy syncopated melodic hook riff",
            "zh-CN": "抓耳切分欢快五声跳音主钩",
        },
        "name": {
            "zh-CN": "烟火长安街 · 欢快国风游戏循环",
            "en": "Changan Lantern Market · Guofeng Game Loop",
        },
        "summary": {
            "zh-CN": "124 BPM 欢快洗脑国风游戏城镇/跑酷循环 BGM，中国徵调式（G major），loop_penalty=1.05 无缝循环，竹笛琵琶古筝配木鱼小堂鼓。",
            "en": "124 BPM catchy earworm Chinese guofeng town & adventure game BGM loop in G major Zhi mode with dizi, pipa, guzheng, woodblock, and small tanggu drums.",
        },
        "accent": "#10b981",
        "style": {
            "zh-CN": "欢快洗脑的中国国风游戏城镇与跑酷循环配乐",
            "en": "Catchy upbeat Chinese guofeng video game town and adventure BGM loop instrumental",
        },
        "instruments": {
            "lead": ["bamboo dizi flute", "Chinese pipa rapid tremolo lead"],
            "harmony": ["plucked guzheng melody", "lyrical erhu strings"],
            "bass": ["resonant low Chinese gehu & ruan bass"],
            "rhythm": ["Chinese woodblock and small tanggu drum"],
            "texture": ["subtle wind-chime ripples"],
        },
        "emotion": {
            "zh-CN": "欢快、灵动、市井烟火气与明快洗脑活力",
            "en": "playful, cheerful, festive, bouncy, and irresistibly catchy game energy",
        },
        "dynamic_arc": {
            "zh-CN": "开门见山 4 小节洗脑五声跳音 Hook，木鱼小堂鼓加倍欢快叠加，灵动二胡轻巧过门后饱满回扣开头无缝循环",
            "en": "immediate 4-bar catchy pentatonic hook, snappy woodblock and small tanggu groove lift, playful erhu turnaround, and seamless high-energy loop return without fade-out",
        },
        "atmosphere": {
            "zh-CN": "灯火璀璨的盛唐长安烟火街市",
            "en": "lantern-lit Tang Dynasty Changan festival market street",
        },
        "mixing_post": [
            "crisp punchy modern transient snap",
            "close-miked intimate wooden room bloom",
            "lush studio plate reverb",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 124,
        "keyscale": "G major",
        "timesignature": 4,
        "duration": 50,
        "abc": True,
        "loop_penalty": 1.05,
        "seed": 7803,
        "sections": [
            {"tag": "Hook A1", "cue": "immediate catchy 4-bar pentatonic dizi flute and bouncy pipa earworm hook", "lyrics": ""},
            {"tag": "Hook A2", "cue": "brighter repeated hook with sparkling guzheng arpeggios, woodblock and small tanggu drum", "lyrics": ""},
            {"tag": "Turnaround B", "cue": "playful erhu and syncopated pipa call-and-response turnaround lift", "lyrics": ""},
            {"tag": "Loop Return", "cue": "full-energy joyful dizi and ensemble hook returning cleanly for seamless loop", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": False},
    },
    {
        "id": "58-guofeng-wuxia-action-loop",
        "category": "game-retro",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "loop_mode": True,
        "icon": "swords",
        "ensemble_id": "guofeng-folk-ensemble",
        "mode_flavor": "chinese-shang",
        "motif": {
            "en": "hypnotic repeating 4-bar ostinato motif",
            "zh-CN": "上头 4 小节高速琵琶固定音型动机",
        },
        "name": {
            "zh-CN": "侠客闯关 · 动作武侠洗脑循环",
            "en": "Wuxia Action Stage · Earworm Game Loop",
        },
        "summary": {
            "zh-CN": "128 BPM 肉鸽/动作武侠关卡洗脑循环 BGM，中国商调式（D minor），loop_penalty=1.05，上头琵琶固定音型叠高辨识度竹笛二胡主钩。",
            "en": "128 BPM addictive Chinese wuxia roguelike & action stage BGM loop in D minor Shang mode with driving 16th-note pipa riff, catchy dizi/erhu hook, and tight battle drums.",
        },
        "accent": "#f59e0b",
        "style": {
            "zh-CN": "上头洗脑的中国武侠动作游戏与肉鸽关卡循环配乐",
            "en": "Addictive driving Chinese wuxia action roguelike game stage BGM loop instrumental",
        },
        "instruments": {
            "lead": ["Chinese pipa rapid tremolo lead", "bamboo dizi flute"],
            "harmony": ["lyrical erhu strings", "plucked guzheng melody"],
            "bass": ["resonant low Chinese gehu & ruan bass"],
            "rhythm": ["tight Chinese battle drums"],
            "texture": ["subtle wind-chime ripples"],
        },
        "emotion": {
            "zh-CN": "干脆、上头、爽快推进与侠客疾走律动",
            "en": "energetic, focused, crisp, heroic, and addictive action-stage drive",
        },
        "dynamic_arc": {
            "zh-CN": "琵琶 16 分音型与紧凑小战鼓瞬时起手，洗脑竹笛主旋律高燃切入，二胡反差段拉高张力后全奏回扣无缝循环",
            "en": "hypnotic driving pipa riff and tight battle drums opening, catchy heroic dizi hook entry, sharp erhu contrast phrase, and seamless full-ensemble loop return",
        },
        "atmosphere": {
            "zh-CN": "古道竹林剑影纷飞的武侠江湖险关",
            "en": "misty bamboo-forest sword duel at an ancient mountain pass",
        },
        "mixing_post": [
            "crisp punchy modern transient snap",
            "lush studio plate reverb",
            "wide cinematic stereo panorama",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 128,
        "keyscale": "D minor",
        "timesignature": 4,
        "duration": 50,
        "abc": True,
        "loop_penalty": 1.05,
        "seed": 7804,
        "sections": [
            {"tag": "Hook A1", "cue": "hypnotic fast 16th-note pipa ostinato riff locked with tight Chinese battle drums", "lyrics": ""},
            {"tag": "Hook A2", "cue": "ultra-catchy heroic bamboo dizi flute melody soaring over driving pipa pocket", "lyrics": ""},
            {"tag": "Turnaround B", "cue": "fierce melodic erhu counter-hook and rapid guzheng arpeggios raising tension", "lyrics": ""},
            {"tag": "Loop Return", "cue": "full-energy dizi and erhu unison over tight battle drums locking back into loop", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": False},
    },
    {
        "id": "59-guofeng-boss-demon-loop",
        "category": "game-retro",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "loop_mode": True,
        "icon": "shield",
        "ensemble_id": "guofeng-folk-ensemble",
        "mode_flavor": "chinese-shang",
        "motif": {
            "en": "rapid staccato 16th-note baroque arpeggio motif",
            "zh-CN": "狂暴十六分音符琵琶急弦压迫动机",
        },
        "name": {
            "zh-CN": "魔尊降临 · 国风高燃 Boss 战循环",
            "en": "Demon Lord Boss · Guofeng Battle Loop",
        },
        "summary": {
            "zh-CN": "144 BPM 零废话直入高潮的国风 Boss 战洗脑循环，中国商调式（D minor），loop_penalty=1.05，破空唢呐、高亢竹笛、狂暴琵琶、急促弦乐与重战鼓。",
            "en": "144 BPM relentless Chinese wuxia final boss battle loop in D minor Shang mode with piercing suona horn, soaring dizi, frantic pipa, dark spiccato strings, and war drums.",
        },
        "accent": "#dc2626",
        "style": {
            "zh-CN": "零废话直入高燃决战的中国国风史诗 Boss 战循环配乐",
            "en": "Relentless high-octane Chinese wuxia final boss battle game BGM loop instrumental",
        },
        "instruments": {
            "lead": ["piercing Chinese suona horn", "bamboo dizi flute", "Chinese pipa rapid tremolo lead"],
            "harmony": ["lyrical erhu strings", "fierce spiccato orchestral strings ostinato"],
            "bass": ["resonant low Chinese gehu & ruan bass"],
            "rhythm": ["thunderous Chinese tanggu war drums & bronze gong"],
            "texture": ["subtle cinematic sub-boom risers"],
        },
        "emotion": {
            "zh-CN": "狂暴、压迫、宿命对决与极速肾上腺素",
            "en": "ferocious, urgent, relentless, intimidating, and high-stakes boss adrenaline",
        },
        "dynamic_arc": {
            "zh-CN": "琵琶 16 分狂扫与重战鼓直接引爆强攻，破空唢呐与竹笛亮出洗脑 Boss 主旋律，狂暴二胡滚鼓变招后巅峰全奏无缝回扣循环",
            "en": "immediate blistering pipa riff and war-drum slam, unforgettable piercing suona and dizi boss theme, frantic erhu escalation, and seamless full-force loop return",
        },
        "atmosphere": {
            "zh-CN": "雷云蔽日的古阵绝巅魔尊决战台",
            "en": "storm-lit ancient mountain fortress final boss arena",
        },
        "mixing_post": [
            "crisp punchy modern transient snap",
            "wide cinematic stereo panorama",
            "natural uncompressed concert dynamic range",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 144,
        "keyscale": "D minor",
        "timesignature": 4,
        "duration": 55,
        "abc": True,
        "loop_penalty": 1.05,
        "seed": 7805,
        "sections": [
            {"tag": "Hook A1", "cue": "immediate blistering 16th-note pipa riff and heavy Chinese war drum slam", "lyrics": ""},
            {"tag": "Hook A2", "cue": "piercing Chinese suona horn and high dizi flute boss theme with fierce spiccato strings", "lyrics": ""},
            {"tag": "Turnaround B", "cue": "frantic aggressive erhu runs with rapid war-drum roll escalation", "lyrics": ""},
            {"tag": "Loop Return", "cue": "all-out suona, dizi, pipa and taiko unison slamming cleanly back into opening loop", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": False},
    },
    {
        "id": "60-symphonic-rock-boss-loop",
        "category": "game-retro",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "loop_mode": True,
        "icon": "crown",
        "ensemble_id": "symphony-orchestra",
        "mode_flavor": "phrygian",
        "motif": {
            "en": "heroic ascending fifth fanfare motif",
            "zh-CN": "宿命感弗里吉亚交响摇滚主钩动机",
        },
        "name": {
            "zh-CN": "终焉试炼 · 交响摇滚管风琴 Boss 战循环",
            "en": "Final Trial · Symphonic Rock & Organ Boss Loop",
        },
        "summary": {
            "zh-CN": "150 BPM JRPG 宿命感交响摇滚 Boss 战循环，E minor 弗里吉亚调式，loop_penalty=1.05，失真电吉他、哥特管风琴、短弓急弦乐、史诗铜管与双踩定音鼓。",
            "en": "150 BPM blistering JRPG symphonic-rock final boss loop in E Phrygian minor with distorted electric guitar, gothic pipe organ, spiccato strings, heroic brass, and double-kick timpani.",
        },
        "accent": "#6366f1",
        "style": {
            "zh-CN": "宿命高燃的 JRPG 交响摇滚与哥特管风琴终焉 Boss 战循环配乐",
            "en": "Blistering JRPG symphonic-rock and gothic pipe organ final boss battle game loop instrumental",
        },
        "instruments": {
            "lead": [
                "aggressive distorted electric guitar",
                "dramatic gothic pipe organ",
                "shredding electric guitar solo",
            ],
            "harmony": [
                "fierce spiccato orchestral strings ostinato",
                "heroic orchestral brass stabs",
            ],
            "bass": ["deep orchestral contrabass & tuba"],
            "rhythm": ["pounding double-kick rock drums and orchestral timpani"],
            "texture": ["subtle cinematic sub-boom risers"],
        },
        "emotion": {
            "zh-CN": "凶险、宿命、狂燃史诗与终焉决战压迫感",
            "en": "urgent, fierce, gothic, heroic, and climactic JRPG final-boss tension",
        },
        "dynamic_arc": {
            "zh-CN": "弗里吉亚失真吉他与急弦乐瞬间拉满压迫，哥特管风琴与史诗铜管奏响宿命主旋律，电吉他极速 Solo 对飙后全奏无缝回扣循环",
            "en": "immediate urgent E Phrygian distorted guitar and spiccato strings riff, soaring gothic pipe organ and brass boss theme, blistering shred guitar solo escalation, and seamless loop return",
        },
        "atmosphere": {
            "zh-CN": "暗黑哥特黑曜石圣殿终焉试炼场",
            "en": "gothic cathedral obsidian citadel final trial chamber",
        },
        "mixing_post": [
            "crisp punchy modern transient snap",
            "wide cinematic stereo panorama",
            "cavernous cathedral hall reverb",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 150,
        "keyscale": "E minor",
        "timesignature": 4,
        "duration": 55,
        "abc": True,
        "loop_penalty": 1.05,
        "seed": 7806,
        "sections": [
            {"tag": "Hook A1", "cue": "immediate urgent E Phrygian distorted electric guitar riff, spiccato strings and double-kick drums", "lyrics": ""},
            {"tag": "Hook A2", "cue": "dramatic gothic pipe organ and heroic orchestral brass stabs carrying boss motif", "lyrics": ""},
            {"tag": "Turnaround B", "cue": "blistering shredding electric guitar solo trading rapid phrases with violin and timpani", "lyrics": ""},
            {"tag": "Loop Return", "cue": "maximum energy symphonic brass, organ and distorted guitar roaring seamlessly back into loop", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": False},
    },
]


def apply_v72_catalog_upgrades(
    palettes: dict[str, Any],
    presets: list[dict[str, Any]],
    preset_by_id: dict[str, dict[str, Any]],
) -> None:
    """Merge V7.2 high-energy instruments, atmospheres, and 6 new presets (55–60) into base catalog."""
    for role, items in V72_INSTRUMENTS.items():
        target = palettes["instruments"][role]
        existing = {it["en"].lower() for it in target}
        for it in items:
            if it["en"].lower() not in existing:
                target.append(dict(it))
                existing.add(it["en"].lower())

    atmo_target = palettes["atmospheres"]
    existing_atmo = {it["en"].lower() for it in atmo_target}
    for it in V72_ATMOSPHERES:
        if it["en"].lower() not in existing_atmo:
            atmo_target.append(dict(it))
            existing_atmo.add(it["en"].lower())

    for p in V72_PRESETS:
        if p["id"] not in preset_by_id:
            presets.append(p)
            preset_by_id[p["id"]] = p
