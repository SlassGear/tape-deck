"""Musician Mode: 36 editable studio presets, structured prompt compiler, and option palettes.

Based on ACE-Music-V1-Flash source internals (`lm/contract.py`, `lm/conditions.py`, `lm/stages.py`,
`options.py`, and the 200-song official benchmark).
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

MUSICIAN_CATEGORIES: list[dict[str, Any]] = [
    {"key": "game-retro", "name": {"zh-CN": "游戏与复古芯片", "en": "Game & Retro"}, "accent": "#22c55e"},
    {"key": "lofi-chill", "name": {"zh-CN": "Lofi 与松弛节拍", "en": "Lo-fi & Chillhop"}, "accent": "#f59e0b"},
    {"key": "orchestral-cinema", "name": {"zh-CN": "管弦乐团与影视配乐", "en": "Orchestral & Cinematic"}, "accent": "#6366f1"},
    {"key": "pop-rock-vocal", "name": {"zh-CN": "流行、摇滚与人声", "en": "Pop, Rock & Vocals"}, "accent": "#f43f5e"},
    {"key": "jazz-folk-acoustic", "name": {"zh-CN": "爵士、民谣与原声", "en": "Jazz, Folk & Acoustic"}, "accent": "#14b8a6"},
    {"key": "world-electronic-ambient", "name": {"zh-CN": "国风世界与电子氛围", "en": "World, Electronic & Ambient"}, "accent": "#38bdf8"},
]

MUSICIAN_PALETTES: dict[str, Any] = {
    "instruments": {
        "lead": [
            {"en": "NES square-wave lead", "zh-CN": "红白机方波主奏"},
            {"en": "16-bit SNES brass & flute lead", "zh-CN": "16-bit 超任管弦主奏"},
            {"en": "warm felt upright piano", "zh-CN": "近场毛毡立式钢琴"},
            {"en": "acoustic grand piano", "zh-CN": "原声三角钢琴"},
            {"en": "dusty Rhodes electric piano", "zh-CN": "复古 Rhodes 电钢琴"},
            {"en": "fingerpicked steel-string guitar", "zh-CN": "钢弦指弹民谣吉他"},
            {"en": "nylon-string classical guitar", "zh-CN": "尼龙弦古典吉他"},
            {"en": "soaring analog synth lead", "zh-CN": "模拟合成器主奏"},
            {"en": "expressive solo violin", "zh-CN": "抒情独奏小提琴"},
            {"en": "heroic French horn fanfare", "zh-CN": "史诗圆号铜管主奏"},
            {"en": "plucked guzheng melody", "zh-CN": "古筝清脆主奏"},
            {"en": "bamboo dizi flute", "zh-CN": "清亮竹笛"},
            {"en": "breathy xiao bamboo flute", "zh-CN": "空灵洞箫"},
            {"en": "lyrical erhu strings", "zh-CN": "婉转二胡"},
            {"en": "Japanese shakuhachi flute", "zh-CN": "日式尺八"},
            {"en": "crunchy overdriven electric guitar", "zh-CN": "过载失真电吉他"},
            {"en": "muted jazz trumpet", "zh-CN": "弱音爵士小号"},
            {"en": "smooth alto saxophone", "zh-CN": "柔滑中音萨克斯"},
        ],
        "harmony": [
            {"en": "fast pulse-wave chiptune arpeggios", "zh-CN": "脉冲波快速琶音"},
            {"en": "lush analog Juno synth pads", "zh-CN": "模拟 Juno 温暖铺底"},
            {"en": "sweeping legato string ensemble", "zh-CN": "连奏交响弦乐群"},
            {"en": "sul-tasto shimmering high violins", "zh-CN": "高把位泛音轻柔小提琴"},
            {"en": "warm Rhodes maj7 chords", "zh-CN": "Rhodes 大七爵士和弦"},
            {"en": "clean chorus electric guitar chords", "zh-CN": "清音合唱电吉他和弦"},
            {"en": "resonant low cello drone", "zh-CN": "低沉大提琴长音铺底"},
            {"en": "granular glass-pad harmonies", "zh-CN": "颗粒玻璃合成器铺底"},
            {"en": "bright stacked synth chords", "zh-CN": "明亮层叠合成器和弦"},
            {"en": "gentle mandolin counterpoint", "zh-CN": "曼陀林轻快复调"},
            {"en": "koto & shamisen harmonic plucks", "zh-CN": "古筝/三味线拨弦和声"},
            {"en": "warm acoustic organ & harmonium", "zh-CN": "温暖风琴长音"},
        ],
        "bass": [
            {"en": "bouncy triangle-wave bassline", "zh-CN": "弹跳感三角波低音"},
            {"en": "walking upright double bass", "zh-CN": "行走原声低音提琴"},
            {"en": "warm rounded sub-bass", "zh-CN": "圆润下潜超低音"},
            {"en": "pulsing 1980s Moog synth bass", "zh-CN": "80s 脉冲模拟合成贝斯"},
            {"en": "deep rolling club sub-bass", "zh-CN": "深沉滚动电子低音"},
            {"en": "punchy picked electric bass", "zh-CN": "干脆拨片电贝斯"},
            {"en": "deep orchestral contrabass & tuba", "zh-CN": "交响低音提琴与大号"},
            {"en": "warm acoustic fretless bass", "zh-CN": "温暖无品原声贝斯"},
        ],
        "rhythm": [
            {"en": "crisp noise-channel 8-bit drums", "zh-CN": "8-bit 噪声通道复古鼓"},
            {"en": "mellow dusty boom-bap drums", "zh-CN": "复古做旧 Boom-Bap 鼓组"},
            {"en": "soft brushed jazz snare & ride", "zh-CN": "柔和爵士刷鼓与叮叮镲"},
            {"en": "punchy gated-reverb 80s drums", "zh-CN": "80s 门控混响重鼓"},
            {"en": "booming orchestral timpani & taiko", "zh-CN": "震撼定音鼓与大鼓"},
            {"en": "clean modern pop drum kit", "zh-CN": "现代干净流行鼓组"},
            {"en": "driving energetic rock drums", "zh-CN": "高燃推进摇滚鼓组"},
            {"en": "four-on-the-floor deep house kick", "zh-CN": "四拍电子舞曲底鼓"},
            {"en": "syncopated bossa nova rim-click & shaker", "zh-CN": "波萨诺瓦切分敲边与沙锤"},
            {"en": "light traditional Chinese woodblock & chime", "zh-CN": "清雅木鱼与编钟点缀"},
            {"en": "no drums, drumless free-flowing ambience", "zh-CN": "无鼓纯氛围自由流动"},
        ],
        "texture": [
            {"en": "warm vinyl crackle & gentle dust", "zh-CN": "温暖黑胶底噪"},
            {"en": "rain-like soft tape hiss", "zh-CN": "雨声般柔和磁带底噪"},
            {"en": "delicate celesta bell droplets", "zh-CN": "清脆钢片琴星点"},
            {"en": "subtle wind-chime ripples", "zh-CN": "微风风铃余韵"},
            {"en": "crystalline micro-arpeggio starlight", "zh-CN": "星光般晶体微琶音"},
            {"en": "intimate mechanical piano hammer warmth", "zh-CN": "钢琴机械琴键呼吸感"},
            {"en": "sparkling high chiptune chimes", "zh-CN": "清脆芯片高音点缀"},
            {"en": "subtle cinematic sub-boom risers", "zh-CN": "电影感低频推进铺垫"},
        ],
    },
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
        {"en": "authentic dry console chip acoustics", "zh-CN": "纯正干爽复古芯片直出"},
        {"en": "subtle retro spatial chip reverb", "zh-CN": "轻度复古芯片空间混响"},
        {"en": "warm analog tape saturation", "zh-CN": "温暖模拟磁带饱和"},
        {"en": "gentle tape wow-and-flutter", "zh-CN": "柔和磁带微颤音高漂移"},
        {"en": "vintage spring reverb", "zh-CN": "复古弹簧混响"},
        {"en": "lush studio plate reverb", "zh-CN": "丝滑板式混响"},
        {"en": "cavernous cathedral hall reverb", "zh-CN": "宏大教堂长混响"},
        {"en": "muffled low-pass high-cut lo-fi warmth", "zh-CN": "低通高频收敛 Lofi 暖糊质感"},
        {"en": "tight sidechain compression groove", "zh-CN": "紧致侧链抽吸压缩"},
        {"en": "crisp punchy modern transient snap", "zh-CN": "清脆干练现代瞬态混音"},
        {"en": "wide cinematic stereo panorama", "zh-CN": "宽阔电影级立体声场"},
        {"en": "close-miked intimate wooden room bloom", "zh-CN": "近场贴耳木质房润拾音"},
        {"en": "vintage tube-mic warm coloration", "zh-CN": "复古电子管话筒暖色染色"},
        {"en": "polished radio-ready pop mastering", "zh-CN": "现代唱片级明亮母带"},
        {"en": "raw live garage band studio glue", "zh-CN": "现场乐队原始胶合质感"},
        {"en": "natural uncompressed concert dynamic range", "zh-CN": "自然交响大动态无过压"},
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
) -> dict[str, Any]:
    default_sections = sections or [
        {"tag": "Intro", "cue": f"{lead[0]} opening motif", "lyrics": ""},
        {"tag": "Theme A", "cue": f"{', '.join(lead + bass + rhythm[:1])}", "lyrics": ""},
        {"tag": "Development", "cue": f"{', '.join(harmony[:1] + texture[:1])}, fuller arrangement", "lyrics": ""},
        {"tag": "Outro", "cue": "clean musical cadence and tail", "lyrics": ""},
    ]
    return {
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
        "abc": False,
        "lock_plan_caption": False,
        "sections": default_sections,
        "expected_profile": {
            "energy": energy,
            "percussive": percussive,
            "stereo_wide": stereo_wide,
            "vocal": not instrumental,
        },
    }


# 36 Studio-Crafted Editable Musician Presets (6 families x 6 presets)
MUSICIAN_PRESETS: list[dict[str, Any]] = [
    # ==================== 1. Game & Retro (6) ====================
    _preset(
        "01-8bit-virtuoso", "game-retro",
        "8-bit 演奏家 · 红白机冒险", "8-bit Virtuoso · NES Adventure",
        "经典红白机 8-bit 炫技冒险主旋律，双声部方波对位与高速巴洛克琶音。",
        "Virtuoso NES chiptune adventure theme with dual square-wave melodies and rapid baroque arpeggios.",
        "#22c55e",
        "复古红白机 8-bit 演奏家冒险 Chiptune", "Virtuoso 8-bit NES chiptune video game adventure theme",
        ["dual NES square-wave lead"], ["fast pulse-wave chiptune arpeggios"], ["bouncy triangle-wave bassline"],
        ["crisp noise-channel 8-bit drums"], ["sparkling high chiptune chimes"],
        "欢快、热血、充满冒险精神", "playful, heroic, and adventurous",
        "开篇即抓耳主旋律，双声部对位推进至明快循环", "immediate catchy hook with energetic countermelody drive",
        "明媚经典像素动作冒险关卡", "sunlit retro pixel platformer stage",
        ["authentic dry console chip acoustics", "crisp punchy modern transient snap"],
        bpm=132, keyscale="C major", duration=30, seed=7101, energy="high", percussive=True, stereo_wide=False,
    ),
    _preset(
        "02-8bit-twilight-town", "game-retro",
        "8-bit 像素 RPG · 黄昏小镇", "8-bit Pixel RPG · Twilight Town",
        "温柔怀旧的像素 RPG 城镇 BGM，脉冲波轻柔琶音与柔和空间混响。",
        "Nostalgic twilight pixel RPG town theme with shimmering pulse-wave arpeggios and retro warmth.",
        "#10b981",
        "怀旧 8-bit 像素 RPG 城镇氛围 Chiptune", "Nostalgic 8-bit pixel RPG town ambience chiptune",
        ["gentle pulse-wave bell melody"], ["shimmering soft filtered chip pads"], ["warm triangle-wave bassline"],
        ["soft minimal noise-channel brush pulse"], ["sparkling high chiptune chimes"],
        "怀旧、微甜微涩、宁静安详", "nostalgic, bittersweet, and gentle",
        "平稳可无缝循环，伴随柔和和声流转", "steady seamless loopable groove with tender melodic variations",
        "黄昏灯火点亮的青石板像素小镇", "lantern-lit cobblestone pixel RPG town at twilight",
        ["subtle retro spatial chip reverb", "warm analog tape saturation"],
        bpm=108, keyscale="G major", duration=30, seed=7102, energy="medium", percussive=False, stereo_wide=True,
    ),
    _preset(
        "03-8bit-boss-battle", "game-retro",
        "8-bit 高燃 Boss 战", "8-bit High-Energy Boss Battle",
        "154 BPM 动作 RPG Boss 战疾走芯片摇滚，凌厉小调双声部与密集鼓点。",
        "154 BPM high-stakes 8-bit boss battle theme with frantic minor-key arpeggios and driving drums.",
        "#16a34a",
        "高燃 8-bit 芯片摇滚 Boss 战 BGM", "Intense high-energy 8-bit NES boss battle chiptune",
        ["frantic dual square-wave lead"], ["rapid minor-key chiptune arpeggios"], ["galloping triangle-wave bassline"],
        ["snappy fast noise-channel snare rolls"], ["sharp chip octave accents"],
        "紧迫、激昂、肾上腺素飙升", "urgent, intense, high-stakes adrenaline",
        "紧绷律动持续累积张力，冲向英雄对抗高潮", "tense rhythmic pulse building relentlessly toward dramatic peak",
        "像素城堡最终决战大厅", "retro pixel fortress final boss arena",
        ["authentic dry console chip acoustics", "crisp punchy modern transient snap"],
        bpm=154, keyscale="E minor", duration=30, seed=7103, energy="high", percussive=True, stereo_wide=False,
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
    ),
    _preset(
        "05-cyber-stealth-bgm", "game-retro",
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
        "06-cozy-pixel-farm", "game-retro",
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


def _build_en_to_zh_map() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for role_items in MUSICIAN_PALETTES["instruments"].values():
        for entry in role_items:
            mapping[entry["en"].lower()] = entry["zh-CN"]
    for group in ("emotions", "dynamic_arcs", "atmospheres", "mixing_post"):
        for entry in MUSICIAN_PALETTES[group]:
            mapping[entry["en"].lower()] = entry["zh-CN"]
    for k, v in _EXTRA_EN_TO_ZH.items():
        mapping[k.lower()] = v
    return mapping


_EN_TO_ZH: dict[str, str] = _build_en_to_zh_map()


def _to_zh_term(term: str) -> str:
    clean = term.strip()
    if not clean:
        return ""
    return _EN_TO_ZH.get(clean.lower(), clean)


def apply_recipe_overrides(base_recipe: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Return a deep-copied MusicianRecipe with structured overrides applied cleanly."""
    recipe = deepcopy(base_recipe)
    if not overrides:
        return recipe

    for simple_key in ("bpm", "keyscale", "timesignature", "duration", "seed", "language"):
        if overrides.get(simple_key) is not None:
            recipe[simple_key] = overrides[simple_key]

    for bool_key in ("instrumental", "abc", "lock_plan_caption"):
        if overrides.get(bool_key) is not None:
            recipe[bool_key] = bool(overrides[bool_key])

    for loc_key in ("style", "emotion", "dynamic_arc", "atmosphere", "vocal_style"):
        val = overrides.get(loc_key)
        if isinstance(val, dict):
            recipe.setdefault(loc_key, {})
            recipe[loc_key].update({k: v for k, v in val.items() if v is not None})
        elif isinstance(val, str) and val.strip():
            recipe[loc_key] = {"en": val.strip(), "zh-CN": val.strip()}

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


def compile_musician_recipe(recipe: dict[str, Any], *, prompt_lang: str = "en") -> dict[str, Any]:
    """Compile a structured MusicianRecipe into bilingual prompts, lyrics, and API options."""
    style = recipe.get("style") or {}
    style_en = str(style.get("en") or style.get("zh-CN") or "Modern instrumental music").strip()
    style_zh = str(style.get("zh-CN") or style_en).strip()

    inst = recipe.get("instruments") or {}
    lead = [str(x).strip() for x in (inst.get("lead") or []) if str(x).strip()]
    harmony = [str(x).strip() for x in (inst.get("harmony") or []) if str(x).strip()]
    bass = [str(x).strip() for x in (inst.get("bass") or []) if str(x).strip()]
    rhythm = [str(x).strip() for x in (inst.get("rhythm") or []) if str(x).strip()]
    texture = [str(x).strip() for x in (inst.get("texture") or []) if str(x).strip()]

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

    # Build 6-layer English production prompt
    en_parts: list[str] = [style_en]
    if not instrumental and vocal_en:
        en_parts.append(f"featuring {vocal_en}")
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
    if instrumental:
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
    if instrumental:
        zh_parts.append("纯音乐（无人声）")
    prompt_zh = "；".join(p.rstrip("；。 ") for p in zh_parts if p) + "。"

    # Build structured lyrics / section arrangement cues
    sec_blocks: list[str] = []
    for sec in recipe.get("sections") or []:
        tag = str(sec.get("tag") or "Section").strip()
        cue = str(sec.get("cue") or "").strip()
        header = f"[{tag} - {cue}]" if cue else f"[{tag}]"
        lines = str(sec.get("lyrics") or "").strip()
        if not instrumental and lines:
            sec_blocks.append(f"{header}\n{lines}")
        else:
            sec_blocks.append(header)
    compiled_lyrics = "\n\n".join(sec_blocks)

    active_caption = prompt_zh if prompt_lang == "zh-CN" else prompt_en
    bpm = int(recipe["bpm"]) if recipe.get("bpm") not in (None, "") else None
    keyscale = str(recipe.get("keyscale") or "").strip() or None
    timesignature = int(recipe.get("timesignature") or 4)
    duration = int(recipe.get("duration") or 30)
    seed = int(recipe["seed"]) if recipe.get("seed") not in (None, "") else None
    language = str(recipe.get("language") or "").strip() or None

    engine_options: dict[str, Any] = {
        "caption": active_caption,
        "lyrics": compiled_lyrics,
        "duration": duration,
        "bpm": bpm,
        "keyscale": keyscale,
        "timesignature": timesignature,
        "seed": seed,
        "language": None if instrumental else language,
        "abc": bool(recipe.get("abc", False)),
    }
    if recipe.get("lock_plan_caption"):
        engine_options["plan_caption"] = active_caption
        engine_options["plan_caption_prompt"] = True

    return {
        "prompt_en": prompt_en,
        "prompt_zh": prompt_zh,
        "active_prompt": active_caption,
        "prompt_lang": prompt_lang,
        "compiled_lyrics": compiled_lyrics,
        "engine_options": engine_options,
    }


def get_musician_catalog(samples_dirs: list[Any] | None = None) -> dict[str, Any]:
    """Return all 36 presets (with precompiled en/zh prompts), categories, editable palettes, and any local QA/samples."""
    import json
    from pathlib import Path

    qa_by_id: dict[str, dict[str, Any]] = {}
    search_dirs: list[Path] = []
    for d in samples_dirs or []:
        if not d:
            continue
        p = Path(d)
        if p.is_dir():
            search_dirs.append(p)
            qa_json = p / "qa_results.json"
            if qa_json.is_file():
                try:
                    data = json.loads(qa_json.read_text(encoding="utf-8"))
                    for rec in data.get("presets", []):
                        if isinstance(rec, dict) and rec.get("id"):
                            qa_by_id.setdefault(rec["id"], rec)
                except Exception:
                    pass

    presets_out: list[dict[str, Any]] = []
    for raw in MUSICIAN_PRESETS:
        item = deepcopy(raw)
        compiled = compile_musician_recipe(item, prompt_lang="en")
        item["compiled"] = {
            "prompt_en": compiled["prompt_en"],
            "prompt_zh": compiled["prompt_zh"],
            "compiled_lyrics": compiled["compiled_lyrics"],
        }
        sample_path: str | None = None
        for d in search_dirs:
            for ext in ("mp3", "wav", "flac"):
                cand = d / f"{item['id']}.{ext}"
                if cand.is_file() and cand.stat().st_size > 1024:
                    sample_path = str(cand.resolve())
                    break
            if sample_path:
                break
        item["sample_audio_path"] = sample_path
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
        "categories": MUSICIAN_CATEGORIES,
        "palettes": MUSICIAN_PALETTES,
        "presets": presets_out,
    }
