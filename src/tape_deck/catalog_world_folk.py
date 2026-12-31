"""V6.5 World Folk, East Asian & Nordic Neo-Folk Catalog Expansion + Non-Standard Scale Reference.

Adds:
  - 9 musicologically verified non-standard / folk scales (Chinese Gong/Yu/Zhi/Shang,
    Japanese Hirajōshi / Miyako-bushi / Ryukyu, Nordic Dorian Open-Fifth Drone, Maqam Hijaz)
    with exact pitch-class semitone formulas and ACE-Music-V1-Flash compatible anchor keys.
  - 10th Studio Ensemble Rack: `nordic-world-folk` (Nordic Ritual & World Folk Ensemble).
  - Authentic ethnic & folk instruments, motifs, atmospheres, and mixing FX across 5 channels.
  - 9 direct-output presets (`46`–`54`): Chinese Wuxia & Jiangnan, Japanese Koto Hirajōshi /
    Tsugaru Shamisen Matsuri / Okinawan Ryukyu Sanshin, Nordic Viking-Age Ritual & Fjord Skaldic
    Neo-Folk, Celtic Highland Reel, and Silk Road Maqam Hijaz Caravan.
"""

from __future__ import annotations

from typing import Any

# Exact 12-TET pitch-class semitone offsets from root (0) for all 17 supported modes/scales
MODE_SCALE_INTERVALS: dict[str, tuple[int, ...]] = {
    # 8 classic modes
    "ionian": (0, 2, 4, 5, 7, 9, 11),
    "aeolian": (0, 2, 3, 5, 7, 8, 10),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "lydian": (0, 2, 4, 6, 7, 9, 11),
    "pentatonic": (0, 2, 4, 7, 9),
    "harmonic-minor": (0, 2, 3, 5, 7, 8, 11),
    "phrygian": (0, 1, 3, 5, 7, 8, 10),
    # 9 non-standard ethnic & folk scales
    "chinese-gong": (0, 2, 4, 7, 9),          # 1-2-3-5-6 (宫调式 · Major Pentatonic)
    "chinese-yu": (0, 3, 5, 7, 10),           # 1-b3-4-5-b7 (羽调式 · Minor Pentatonic)
    "chinese-zhi": (0, 2, 5, 7, 9),           # 1-2-4-5-6 (徵调式 · Bright Pastoral Pentatonic)
    "chinese-shang": (0, 2, 5, 7, 10),        # 1-2-4-5-b7 (商调式 · Heroic Open-4th/5th Pentatonic)
    "japanese-hirajoshi": (0, 2, 3, 7, 8),    # 1-2-b3-5-b6 (平调子 · Koto Semitone Pentatonic)
    "japanese-miyakobushi": (0, 1, 5, 7, 8),  # 1-b2-4-5-b6 (都节/阴旋法 · Edo In Scale)
    "japanese-ryukyu": (0, 4, 5, 7, 11),      # 1-3-4-5-7 (冲绳琉球音阶 · Okinawan Island Scale)
    "nordic-dorian-drone": (0, 2, 3, 5, 7, 9, 10),  # 1-2-b3-4-5-6-b7 + open 1-5 drone
    "maqam-hijaz": (0, 1, 4, 5, 7, 8, 10),    # 1-b2-3-4-5-b6-b7 (希贾兹 · Phrygian Dominant)
    # 2 V8.3 Game OST modes
    "jrpg-royal-road": (0, 2, 4, 5, 7, 9, 11),      # IV-V-iii-vi (JRPG 王道进行)
    "ukrainian-dorian": (0, 2, 3, 6, 7, 9, 10),     # 1-2-b3-#4-5-6-b7 (斯拉夫·乌克兰多利亚)
}

NONSTANDARD_MODE_FLAVORS: list[dict[str, Any]] = [
    {
        "id": "chinese-gong",
        "region": "chinese",
        "formula": "1-2-3-5-6",
        "intervals": [0, 2, 4, 7, 9],
        "compatible_anchor": "major",
        "en": "Chinese Gong pentatonic mode (1-2-3-5-6, noble bright major pentatonic avoiding semitone leading tones)",
        "zh-CN": "中国五声·宫调式 (1-2-3-5-6 · 端庄明朗，无半音)",
    },
    {
        "id": "chinese-yu",
        "region": "chinese",
        "formula": "1-b3-4-5-b7",
        "intervals": [0, 3, 5, 7, 10],
        "compatible_anchor": "minor",
        "en": "Chinese Yu pentatonic mode (1-b3-4-5-b7, lyrical poetic minor pentatonic)",
        "zh-CN": "中国五声·羽调式 (1-b3-4-5-b7 · 婉转抒情，古风诗意)",
    },
    {
        "id": "chinese-zhi",
        "region": "chinese",
        "formula": "1-2-4-5-6",
        "intervals": [0, 2, 5, 7, 9],
        "compatible_anchor": "major",
        "en": "Chinese Zhi pentatonic mode (1-2-4-5-6, bright lively pastoral Jiangnan silk-and-bamboo scale)",
        "zh-CN": "中国五声·徵调式 (1-2-4-5-6 · 明快清雅，江南丝竹)",
    },
    {
        "id": "chinese-shang",
        "region": "chinese",
        "formula": "1-2-4-5-b7",
        "intervals": [0, 2, 5, 7, 10],
        "compatible_anchor": "minor",
        "en": "Chinese Shang pentatonic mode (1-2-4-5-b7, open fourth-and-fifth heroic martial wuxia tonality)",
        "zh-CN": "中国五声·商调式 (1-2-4-5-b7 · 苍凉豪迈，武侠江湖)",
    },
    {
        "id": "japanese-hirajoshi",
        "region": "japanese",
        "formula": "1-2-b3-5-b6",
        "intervals": [0, 2, 3, 7, 8],
        "compatible_anchor": "minor",
        "en": "Japanese Hirajōshi pentatonic scale (1-2-b3-5-b6, traditional 13-string koto tuning with poignant semitone drops)",
        "zh-CN": "日本传统·平调子 (1-2-b3-5-b6 · 日本筝物哀半音张力)",
    },
    {
        "id": "japanese-miyakobushi",
        "region": "japanese",
        "formula": "1-b2-4-5-b6",
        "intervals": [0, 1, 5, 7, 8],
        "compatible_anchor": "minor",
        "en": "Japanese Miyako-bushi In-scale (1-b2-4-5-b6, dramatic Edo shamisen & shakuhachi half-step tension)",
        "zh-CN": "日本传统·都节阴旋法 (1-b2-4-5-b6 · 戏剧性江户和风)",
    },
    {
        "id": "japanese-ryukyu",
        "region": "japanese",
        "formula": "1-3-4-5-7",
        "intervals": [0, 4, 5, 7, 11],
        "compatible_anchor": "major",
        "en": "Okinawan Ryukyu pentatonic scale (1-3-4-5-7, bright sunlit island major-third and major-seventh skips)",
        "zh-CN": "日本冲绳·琉球音阶 (1-3-4-5-7 · 明媚海岛三线风味)",
    },
    {
        "id": "nordic-dorian-drone",
        "region": "nordic",
        "formula": "1-2-b3-4-5-6-b7 + 1–5 drone",
        "intervals": [0, 2, 3, 5, 7, 9, 10],
        "compatible_anchor": "minor",
        "en": "Nordic Dorian mode over sustained open-fifth drones (1-5 without third, archaic Viking-age modal gravity)",
        "zh-CN": "北欧多利亚空五度持续音 (Dorian + 1-5 持续音 · 维京古民谣)",
    },
    {
        "id": "maqam-hijaz",
        "region": "middle-east",
        "formula": "1-b2-3-4-5-b6-b7",
        "intervals": [0, 1, 4, 5, 7, 8, 10],
        "compatible_anchor": "minor",
        "en": "Maqam Hijaz Phrygian Dominant scale (1-b2-3-4-5-b6-b7, iconic augmented-second Silk Road & desert tension)",
        "zh-CN": "丝路中东·希贾兹调式 (1-b2-3-4-5-b6-b7 · 增二度大漠异域)",
    },
]

NORDIC_WORLD_ENSEMBLE_KIT: dict[str, Any] = {
    "id": "nordic-world-folk",
    "icon": "compass",
    "accent": "#0ea5e9",
    "name": {"zh-CN": "北欧古民谣与世界民族乐团", "en": "Nordic Ritual & World Folk"},
    "desc": {
        "zh-CN": "维京时期北欧古民谣（Tagelharpa 弓弦琴 / Kravik 里拉琴 / 羊角号 / 萨满战鼓）、凯尔特风笛提琴与丝路乌德琴合奏",
        "en": "Viking-age Nordic neo-folk (tagelharpa, Kravik lyre, bukkehorn, shamanic frame drum), Celtic pipes/fiddle & Silk Road oud",
    },
    "channel_labels": {
        "lead": {"zh-CN": "CH1 · 弓弦琴/风笛/乌德", "en": "CH1 · TAGELHARPA / PIPES / OUD"},
        "harmony": {"zh-CN": "CH2 · 里拉琴/提琴/空五度", "en": "CH2 · LYRE / FIDDLE / DRONE"},
        "bass": {"zh-CN": "CH3 · 低音持续音/呼麦", "en": "CH3 · OPEN-5TH DRONE BASS"},
        "rhythm": {"zh-CN": "CH4 · 萨满战鼓/宝思兰/达布卡", "en": "CH4 · FRAME DRUM / DARBUKA"},
        "texture": {"zh-CN": "CH5 · 羊角号/山风/石厅余韵", "en": "CH5 · BUKKEHORN / FJORD AIR"},
    },
    "kit_instruments": {
        "lead": ["Nordic horsehair tagelharpa bowed lyre"],
        "harmony": ["archaic plucked Kravik lyre"],
        "bass": ["deep open-fifth bowed drone & throat resonance"],
        "rhythm": ["heavy Nordic shamanic frame drum & war percussion"],
        "texture": ["distant Nordic bukkehorn & bronze lur war-horn"],
    },
    "recommended_mixing": [
        "raw Nordic stone-hall ritual acoustics",
        "natural uncompressed concert dynamic range",
        "wide cinematic stereo panorama",
    ],
}

WORLD_FOLK_INSTRUMENTS: dict[str, list[dict[str, Any]]] = {
    "lead": [
        {"en": "13-string Japanese koto solo", "zh-CN": "十三弦日本筝主奏", "ensembles": ["guofeng-folk-ensemble"], "family": "guofeng-world"},
        {"en": "aggressive percussive Tsugaru shamisen lead", "zh-CN": "凌厉击弦津轻三味线主奏", "ensembles": ["guofeng-folk-ensemble"], "family": "guofeng-world"},
        {"en": "bright Okinawan sanshin three-string lute", "zh-CN": "明快冲绳三线主奏", "ensembles": ["guofeng-folk-ensemble"], "family": "guofeng-world"},
        {"en": "Japanese shinobue bamboo festival flute", "zh-CN": "日式祭典筱笛", "ensembles": ["guofeng-folk-ensemble"], "family": "guofeng-world"},
        {"en": "Nordic horsehair tagelharpa bowed lyre", "zh-CN": "北欧马尾弓弦琴 Tagelharpa", "ensembles": ["nordic-world-folk"], "family": "guofeng-world"},
        {"en": "Celtic highland fiddle & Irish tin whistle", "zh-CN": "凯尔特高地小提琴与爱尔兰哨笛", "ensembles": ["nordic-world-folk", "jazz-acoustic-salon"], "family": "guofeng-world"},
        {"en": "Irish uilleann pipes melodic lead", "zh-CN": "爱尔兰肘风笛主奏", "ensembles": ["nordic-world-folk"], "family": "guofeng-world"},
        {"en": "Silk Road Arabic oud plucked lead", "zh-CN": "丝路阿拉伯乌德琴主奏", "ensembles": ["nordic-world-folk", "guofeng-folk-ensemble"], "family": "guofeng-world"},
        {"en": "breathy Middle Eastern ney reed flute", "zh-CN": "空灵中东奈伊芦笛", "ensembles": ["nordic-world-folk", "guofeng-folk-ensemble"], "family": "guofeng-world"},
    ],
    "harmony": [
        {"en": "ancient seven-string Chinese guqin harmonics", "zh-CN": "古韵七弦古琴泛音和声", "ensembles": ["guofeng-folk-ensemble"], "family": "guofeng-world"},
        {"en": "bright hammered Chinese yangqin dulcimer", "zh-CN": "清脆中国扬琴伴奏", "ensembles": ["guofeng-folk-ensemble"], "family": "guofeng-world"},
        {"en": "archaic plucked Kravik lyre", "zh-CN": "古北欧克拉维克里拉琴", "ensembles": ["nordic-world-folk"], "family": "guofeng-world"},
        {"en": "Nordic nyckelharpa & Hardanger fiddle harmonies", "zh-CN": "北欧按键提琴与哈当厄尔提琴和声", "ensembles": ["nordic-world-folk"], "family": "guofeng-world"},
        {"en": "driving Irish acoustic bouzouki & folk guitar", "zh-CN": "爱尔兰布祖基琴与民谣吉他扫弦", "ensembles": ["nordic-world-folk", "jazz-acoustic-salon"], "family": "guofeng-world"},
        {"en": "expressive Middle Eastern bowed strings & qanun", "zh-CN": "中东弓弦乐与卡农琴和声", "ensembles": ["nordic-world-folk", "symphony-orchestra"], "family": "guofeng-world"},
    ],
    "bass": [
        {"en": "deep open-fifth bowed drone & throat resonance", "zh-CN": "低沉空五度弓弦与呼麦持续音低音", "ensembles": ["nordic-world-folk"], "family": "guofeng-world"},
        {"en": "resonant low Chinese gehu & ruan bass", "zh-CN": "醇厚大阮与革胡民族低音", "ensembles": ["guofeng-folk-ensemble"], "family": "guofeng-world"},
        {"en": "warm acoustic folk bass & low bagpipe drone", "zh-CN": "原声民谣低音与风笛低音持续管", "ensembles": ["nordic-world-folk", "jazz-acoustic-salon"], "family": "guofeng-world"},
    ],
    "rhythm": [
        {"en": "thunderous Chinese tanggu war drums & bronze gong", "zh-CN": "雷鸣中国堂鼓战鼓与铜锣", "ensembles": ["guofeng-folk-ensemble"], "family": "guofeng-world"},
        {"en": "driving Japanese festival taiko & hyoshigi clappers", "zh-CN": "燃向日本祭典太鼓与拍子木", "ensembles": ["guofeng-folk-ensemble"], "family": "guofeng-world"},
        {"en": "heavy Nordic shamanic frame drum & war percussion", "zh-CN": "厚重北欧萨满框架战鼓", "ensembles": ["nordic-world-folk"], "family": "guofeng-world"},
        {"en": "energetic Irish bodhran frame drum groove", "zh-CN": "轻快爱尔兰宝思兰框架手鼓", "ensembles": ["nordic-world-folk", "jazz-acoustic-salon"], "family": "guofeng-world"},
        {"en": "syncopated Middle Eastern darbuka goblet drum & riq", "zh-CN": "切分中东达布卡手鼓与铃鼓", "ensembles": ["nordic-world-folk"], "family": "guofeng-world"},
    ],
    "texture": [
        {"en": "distant Nordic bukkehorn & bronze lur war-horn", "zh-CN": "悠远北欧羊角号与青铜长号", "ensembles": ["nordic-world-folk"], "family": "guofeng-world"},
        {"en": "ancient Japanese temple bronze bell resonance", "zh-CN": "古寺青铜梵钟余韵", "ensembles": ["guofeng-folk-ensemble"], "family": "guofeng-world"},
        {"en": "sunlit Okinawan coastal breeze & paranku hand-drum accents", "zh-CN": "冲绳海风与手鼓点缀", "ensembles": ["guofeng-folk-ensemble"], "family": "guofeng-world"},
        {"en": "subtle highland mist & wooden hall room resonance", "zh-CN": "高地木厅自然共鸣空气感", "ensembles": ["nordic-world-folk", "jazz-acoustic-salon"], "family": "guofeng-world"},
    ],
}

WORLD_FOLK_MOTIFS: list[dict[str, Any]] = [
    {
        "en": "cyclical ritual Nordic drone ostinato with raw bowed overtones",
        "zh-CN": "北欧仪式循环持续音固定音型与粗糙马尾泛音",
        "ensembles": ["nordic-world-folk"],
    },
    {
        "en": "cascading traditional Japanese koto & shamisen semitone motif",
        "zh-CN": "传统日本筝与三味线半音跌宕乐句动机",
        "ensembles": ["guofeng-folk-ensemble"],
    },
    {
        "en": "ornamented Silk Road Maqam Hijaz modal improvisation motif",
        "zh-CN": "丝路希贾兹增二度装饰音即兴动机",
        "ensembles": ["nordic-world-folk", "guofeng-folk-ensemble"],
    },
    {
        "en": "lively dancing Celtic reel fiddle ornament motif",
        "zh-CN": "欢快跳动凯尔特里尔舞曲提琴装饰动机",
        "ensembles": ["nordic-world-folk", "jazz-acoustic-salon"],
    },
]

WORLD_FOLK_ATMOSPHERES: list[dict[str, Any]] = [
    {"en": "torch-lit Nordic fjord longhouse & frozen mountain cliffs", "zh-CN": "火把摇曳的北欧峡湾长屋与冰雪峭壁"},
    {"en": "autumn maple Kyoto wooden zen temple courtyard at dusk", "zh-CN": "秋枫暮色中的京都古寺枯山水庭院"},
    {"en": "lantern-lit summer Japanese matsuri night festival street", "zh-CN": "灯火喧腾的日本夏日祭典夜市"},
    {"en": "emerald sunlit Okinawa Ryukyu coral coast village", "zh-CN": "碧海晴空的冲绳琉球珊瑚海岸村落"},
    {"en": "windswept misty Scottish highland valley and hearth tavern", "zh-CN": "雾霭缭绕的苏格兰高地山谷与暖炉酒馆"},
    {"en": "golden twilight Silk Road desert caravan oasis", "zh-CN": "金色暮光下的丝绸之路大漠商队绿洲"},
    {"en": "misty bamboo-forest sword duel at an ancient mountain pass", "zh-CN": "古道竹林剑影纷飞的武侠江湖险关"},
]

WORLD_FOLK_MIXING: list[dict[str, Any]] = [
    {
        "en": "raw Nordic stone-hall ritual acoustics",
        "zh-CN": "原始北欧石厅仪式空间声学（厚重自然混响）",
        "ensembles": ["nordic-world-folk", "symphony-orchestra"],
        "family": "guofeng-world",
    },
    {
        "en": "open-air mountain fjord echo & organic wooden resonance",
        "zh-CN": "山谷峡湾自然回声与原木腔体共鸣",
        "ensembles": ["nordic-world-folk", "guofeng-folk-ensemble"],
        "family": "guofeng-world",
    },
]

# 9 Direct-Out Ethnic, Folk & Nordic Neo-Folk Presets (46–54)
WORLD_FOLK_PRESETS: list[dict[str, Any]] = [
    {
        "id": "46-guofeng-wuxia-jianghu",
        "category": "world-electronic-ambient",
        "creation_mode": "instrumental",
        "icon": "swords",
        "ensemble_id": "guofeng-folk-ensemble",
        "mode_flavor": "chinese-shang",
        "motif": {
            "en": "sweeping heroic pentatonic melody with evolving counter-phrases",
            "zh-CN": "层层递进的豪迈五声武侠主旋律与对位变奏",
        },
        "name": {"zh-CN": "武侠江湖 · 琵琶竹笛商调式", "en": "Chinese Wuxia Martial Arts · Shang Mode"},
        "summary": {
            "zh-CN": "118 BPM 苍凉豪迈的中国武侠江湖器乐，采用中国五声商调式（1-2-4-5-b7），琵琶急促轮指、清亮竹笛、二胡与雷鸣堂鼓。",
            "en": "118 BPM heroic Chinese wuxia martial arts theme in Chinese Shang pentatonic mode (1-2-4-5-b7) with pipa tremolo, dizi flute, erhu, and tanggu war drums.",
        },
        "accent": "#dc2626",
        "style": {
            "zh-CN": "豪迈凌厉的中国传统武侠江湖民乐合奏",
            "en": "Heroic dynamic traditional Chinese wuxia martial arts folk ensemble instrumental",
        },
        "instruments": {
            "lead": ["Chinese pipa rapid tremolo lead", "bamboo dizi flute"],
            "harmony": ["lyrical erhu strings", "plucked guzheng melody"],
            "bass": ["resonant low Chinese gehu & ruan bass"],
            "rhythm": ["thunderous Chinese tanggu war drums & bronze gong"],
            "texture": ["subtle wind-chime ripples"],
        },
        "emotion": {
            "zh-CN": "豪迈、凌厉、快意恩仇与江湖侠气",
            "en": "heroic, fierce, spirited, chivalrous, and dramatic",
        },
        "dynamic_arc": {
            "zh-CN": "琵琶扫弦与竹笛破空开篇，堂鼓擂响进入快意对决主题，中段洞箫古筝屏息对峙后全编制冲向武侠高潮",
            "en": "fierce pipa pickup and soaring dizi intro launching into driving tanggu battle groove, tense stripped-back guzheng standoff bridge, and heroic full-ensemble climax",
        },
        "atmosphere": {
            "zh-CN": "古道竹林剑影纷飞的武侠江湖险关",
            "en": "misty bamboo-forest sword duel at an ancient mountain pass",
        },
        "mixing_post": [
            "lush studio plate reverb",
            "wide cinematic stereo panorama",
            "natural uncompressed concert dynamic range",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 118,
        "keyscale": "D minor",
        "timesignature": 4,
        "duration": 90,
        "abc": False,
        "loop_penalty": 1.25,
        "seed": 7701,
        "sections": [
            {"tag": "Intro", "cue": "sharp solo Chinese pipa tremolo and dramatic bronze gong strike with airy dizi pickup", "lyrics": ""},
            {"tag": "Theme A", "cue": "soaring bamboo dizi flute melody with sweeping Chinese pipa tremolo phrasing and thunderous tanggu war drums", "lyrics": ""},
            {"tag": "Theme B", "cue": "passionate erhu counter-melody locking with flowing guzheng arpeggios and low ruan bass", "lyrics": ""},
            {"tag": "Bridge", "cue": "drums drop out into tense sparse guzheng plucks and breathy flute standoff before drum roll swell", "lyrics": ""},
            {"tag": "Climax Reprise", "cue": "full-force heroic martial finale with dizi, erhu, pipa tremolo, and booming tanggu drums", "lyrics": ""},
            {"tag": "Outro", "cue": "decisive final pipa cadence and resonant bronze gong decay", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": False},
    },
    {
        "id": "47-guofeng-jiangnan-sizhu",
        "category": "world-electronic-ambient",
        "creation_mode": "instrumental",
        "icon": "flower",
        "ensemble_id": "guofeng-folk-ensemble",
        "mode_flavor": "chinese-zhi",
        "motif": {
            "en": "lyrical pentatonic call-and-response phrasing",
            "zh-CN": "江南丝竹加花变奏五声问答乐句",
        },
        "name": {"zh-CN": "江南丝竹 · 晴雨吴越徵调式", "en": "Jiangnan Silk & Bamboo · Zhi Mode"},
        "summary": {
            "zh-CN": "86 BPM 典雅明快的江南丝竹传统地域民乐，采用中国五声徵调式（1-2-4-5-6），曲笛、二胡、扬琴、古筝与清雅木鱼。",
            "en": "86 BPM graceful traditional Jiangnan silk-and-bamboo chamber folk in Chinese Zhi pentatonic mode (1-2-4-5-6) with dizi flute, erhu, yangqin, and guzheng.",
        },
        "accent": "#10b981",
        "style": {
            "zh-CN": "优雅明快的传统中国江南丝竹室内民乐合奏",
            "en": "Graceful traditional Chinese Jiangnan silk-and-bamboo (Sizhu) regional folk chamber ensemble",
        },
        "instruments": {
            "lead": ["bamboo dizi flute", "lyrical erhu strings"],
            "harmony": ["bright hammered Chinese yangqin dulcimer", "plucked guzheng melody"],
            "bass": ["resonant low Chinese gehu & ruan bass"],
            "rhythm": ["light traditional Chinese woodblock & chime"],
            "texture": ["subtle wind-chime ripples"],
        },
        "emotion": {
            "zh-CN": "清雅、明快、温润如玉与水乡诗意",
            "en": "graceful, lively, warm, poetic, and sunlit waterside charm",
        },
        "dynamic_arc": {
            "zh-CN": "扬琴清脆点水起音，曲笛与二胡温婉交织呈示江南主题，中段古筝清雅独奏后渐次加花欢快收尾",
            "en": "delicate yangqin opening into interlocking dizi and erhu heterophony, tranquil solo guzheng interlude, and lively ornamented ensemble finale",
        },
        "atmosphere": {
            "zh-CN": "烟雨江南清晨竹院与小桥流水茶楼",
            "en": "misty Jiangnan bamboo courtyard in morning rain by a tranquil canal teahouse",
        },
        "mixing_post": [
            "close-miked intimate wooden room bloom",
            "lush studio plate reverb",
            "natural uncompressed concert dynamic range",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 86,
        "keyscale": "G major",
        "timesignature": 4,
        "duration": 90,
        "abc": False,
        "loop_penalty": 1.25,
        "seed": 7702,
        "sections": [
            {"tag": "Intro", "cue": "sparkling hammered yangqin and flowing guzheng pickup in bright Chinese Zhi pentatonic", "lyrics": ""},
            {"tag": "Theme A", "cue": "graceful bamboo dizi flute melody with soft woodblock pulse and ruan bass", "lyrics": ""},
            {"tag": "Theme B", "cue": "warm lyrical erhu answering the flute in classic silk-and-bamboo heterophony", "lyrics": ""},
            {"tag": "Bridge", "cue": "intimate sparse guzheng and yangqin duet leaving gentle breathing space", "lyrics": ""},
            {"tag": "Reprise", "cue": "full lively ornamented ensemble with dizi, erhu, yangqin, and crisp woodblock", "lyrics": ""},
            {"tag": "Outro", "cue": "unhurried melodic rallentando ending on luminous guzheng harmonic", "lyrics": ""},
        ],
        "expected_profile": {"energy": "medium", "percussive": False, "stereo_wide": True, "vocal": False},
    },
    {
        "id": "48-japanese-koto-hirajoshi",
        "category": "world-electronic-ambient",
        "creation_mode": "instrumental",
        "icon": "moon",
        "ensemble_id": "guofeng-folk-ensemble",
        "mode_flavor": "japanese-hirajoshi",
        "motif": {
            "en": "cascading traditional Japanese koto & shamisen semitone motif",
            "zh-CN": "日本筝平调子半音跌宕物哀乐句",
        },
        "name": {"zh-CN": "古都物哀 · 日本筝平调子", "en": "Kyoto Temple Koto · Hirajōshi Scale"},
        "summary": {
            "zh-CN": "74 BPM 纯正京都和风器乐，严格采用日本平调子音阶（1-2-b3-5-b6），十三弦日本筝、尺八长吟与古寺梵钟余韵。",
            "en": "74 BPM contemplative Kyoto traditional Japanese ensemble strictly in Hirajōshi scale (1-2-b3-5-b6) with 13-string koto, breathy shakuhachi, and bronze temple bell.",
        },
        "accent": "#c026d3",
        "style": {
            "zh-CN": "沉静物哀的京都传统日本筝与尺八和风器乐",
            "en": "Contemplative traditional Kyoto Japanese koto and shakuhachi chamber instrumental",
        },
        "instruments": {
            "lead": ["13-string Japanese koto solo", "Japanese shakuhachi flute"],
            "harmony": ["koto & shamisen harmonic plucks", "resonant low cello drone"],
            "bass": ["warm acoustic fretless bass"],
            "rhythm": ["no drums, drumless free-flowing ambience"],
            "texture": ["ancient Japanese temple bronze bell resonance"],
        },
        "emotion": {
            "zh-CN": "物哀、静谧、幽玄古雅与深沉禅意",
            "en": "wistful, meditative, serene, melancholic mono-no-aware elegance",
        },
        "dynamic_arc": {
            "zh-CN": "古寺梵钟轻响与日本筝稀疏单音起句，尺八气息渐入铺展平调子半音哀思，中段留白呼吸后悠然收束",
            "en": "single bronze bell and sparse koto harmonics opening into expressive breathy shakuhachi phrases, tranquil silent-space interlude, and fading temple resonance",
        },
        "atmosphere": {
            "zh-CN": "秋枫暮色中的京都古寺枯山水庭院",
            "en": "autumn maple Kyoto wooden zen temple courtyard at dusk",
        },
        "mixing_post": [
            "open-air mountain fjord echo & organic wooden resonance",
            "lush studio plate reverb",
            "natural uncompressed concert dynamic range",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 74,
        "keyscale": "D minor",
        "timesignature": 4,
        "duration": 90,
        "abc": False,
        "loop_penalty": 1.25,
        "seed": 7703,
        "sections": [
            {"tag": "Intro", "cue": "single distant bronze temple bell and sparse 13-string koto plucks in D Hirajoshi (D-E-F-A-Bb)", "lyrics": ""},
            {"tag": "Theme A", "cue": "expressive breathy Japanese shakuhachi melody over cascading koto arpeggios, drumless", "lyrics": ""},
            {"tag": "Theme B", "cue": "interlocking koto tremolo bends and low sustained resonance highlighting minor-second drops", "lyrics": ""},
            {"tag": "Bridge", "cue": "hushed solo shakuhachi breath phrase with Japanese ma silence and soft temple chime", "lyrics": ""},
            {"tag": "Reprise", "cue": "poignant fuller koto and shakuhachi duet swelling gently in Hirajoshi scale", "lyrics": ""},
            {"tag": "Outro", "cue": "delicate descending koto notes fading into lingering temple bell decay", "lyrics": ""},
        ],
        "expected_profile": {"energy": "low", "percussive": False, "stereo_wide": True, "vocal": False},
    },
    {
        "id": "49-japanese-matsuri-shamisen",
        "category": "world-electronic-ambient",
        "creation_mode": "instrumental",
        "icon": "flame",
        "ensemble_id": "guofeng-folk-ensemble",
        "mode_flavor": "japanese-miyakobushi",
        "motif": {
            "en": "cascading traditional Japanese koto & shamisen semitone motif",
            "zh-CN": "津轻三味线高速拨片扫弦与都节音阶动机",
        },
        "name": {"zh-CN": "祭典疾走 · 津轻三味线与太鼓", "en": "Japanese Matsuri · Tsugaru Shamisen & Taiko"},
        "summary": {
            "zh-CN": "132 BPM 高燃日本夏日祭典和风器乐，采用传统都节阴旋法（1-b2-4-5-b6），凌厉津轻三味线、祭典筱笛与震撼和太鼓。",
            "en": "132 BPM high-energy Japanese matsuri folk showcase in Miyako-bushi In-scale (1-b2-4-5-b6) with percussive Tsugaru shamisen, shinobue flute, and driving taiko drums.",
        },
        "accent": "#f43f5e",
        "style": {
            "zh-CN": "高燃疾走的日本传统津轻三味线与祭典太鼓和风合奏",
            "en": "High-energy traditional Japanese matsuri folk ensemble featuring Tsugaru shamisen and taiko",
        },
        "instruments": {
            "lead": ["aggressive percussive Tsugaru shamisen lead", "Japanese shinobue bamboo festival flute"],
            "harmony": ["13-string Japanese koto solo"],
            "bass": ["resonant low Chinese gehu & ruan bass"],
            "rhythm": ["driving Japanese festival taiko & hyoshigi clappers"],
            "texture": ["ancient Japanese temple bronze bell resonance"],
        },
        "emotion": {
            "zh-CN": "炽热、豪放、祭典欢腾与凌厉动感",
            "en": "fiery, exhilarating, festive, sharp, and dramatic Japanese energy",
        },
        "dynamic_arc": {
            "zh-CN": "拍子木与三味线急促击弦开场，和太鼓轰然切入与筱笛疾走共鸣，中段纯太鼓独奏积蓄张力后燃爆终章",
            "en": "hyoshigi clappers and sharp shamisen solo launching into thunderous taiko groove with soaring shinobue flute, intense taiko drum break, and explosive festival climax",
        },
        "atmosphere": {
            "zh-CN": "灯火喧腾的日本夏日祭典夜市",
            "en": "lantern-lit summer Japanese matsuri night festival street",
        },
        "mixing_post": [
            "crisp punchy modern transient snap",
            "lush studio plate reverb",
            "wide cinematic stereo panorama",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 132,
        "keyscale": "A minor",
        "timesignature": 4,
        "duration": 90,
        "abc": False,
        "loop_penalty": 1.25,
        "seed": 7704,
        "sections": [
            {"tag": "Intro", "cue": "crisp wooden hyoshigi clappers and fiery solo Tsugaru shamisen bachi strikes", "lyrics": ""},
            {"tag": "Theme A", "cue": "driving festival taiko drums locking with aggressive Tsugaru shamisen melody in Miyako-bushi", "lyrics": ""},
            {"tag": "Theme B", "cue": "piercing bright shinobue bamboo flute soaring over rapid koto and shamisen interplay", "lyrics": ""},
            {"tag": "Taiko Break", "cue": "thunderous syncopated Japanese taiko percussion showcase building festival tension", "lyrics": ""},
            {"tag": "Climax Finale", "cue": "maximum energy full matsuri ensemble with virtuosic shamisen runs, shinobue, and booming taiko", "lyrics": ""},
            {"tag": "Outro", "cue": "sharp synchronized shamisen and final taiko strike cutoff", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": False},
    },
    {
        "id": "50-okinawa-ryukyu-sanshin",
        "category": "world-electronic-ambient",
        "creation_mode": "instrumental",
        "icon": "waves",
        "ensemble_id": "guofeng-folk-ensemble",
        "mode_flavor": "japanese-ryukyu",
        "motif": {
            "en": "lyrical pentatonic call-and-response phrasing",
            "zh-CN": "琉球音阶大三度与大七度跳跃海岛动机",
        },
        "name": {"zh-CN": "冲绳碧海 · 琉球三线民谣", "en": "Okinawan Island Folk · Ryukyu Sanshin"},
        "summary": {
            "zh-CN": "98 BPM 阳光海风拂面的日本冲绳地域民谣，采用标志性琉球音阶（1-3-4-5-7），冲绳三线、岛屿笛声与轻快太鼓手鼓。",
            "en": "98 BPM sunlit Okinawan island regional folk strictly in the iconic Ryukyu scale (1-3-4-5-7) with bright sanshin lute, island flute, and lively paranku hand drums.",
        },
        "accent": "#06b6d4",
        "style": {
            "zh-CN": "阳光明快的日本冲绳琉球三线传统海岛民谣",
            "en": "Bright sunlit traditional Okinawan Ryukyu island folk ensemble instrumental",
        },
        "instruments": {
            "lead": ["bright Okinawan sanshin three-string lute", "Japanese shinobue bamboo festival flute"],
            "harmony": ["koto & shamisen harmonic plucks"],
            "bass": ["warm acoustic fretless bass"],
            "rhythm": ["driving Japanese festival taiko & hyoshigi clappers"],
            "texture": ["sunlit Okinawan coastal breeze & paranku hand-drum accents"],
        },
        "emotion": {
            "zh-CN": "明媚、悠闲、温暖治愈与海岛欢悦",
            "en": "sunlit, breezy, warm, joyful, and carefree tropical island charm",
        },
        "dynamic_arc": {
            "zh-CN": "清脆冲绳三线独奏引出海风律动，岛笛与手鼓交织轻快起舞，中段舒缓海滨变奏后欢快合奏收尾",
            "en": "crisp solo sanshin opening into bouncy island percussion groove, breezy flute melody, warm relaxed coastal interlude, and joyful village celebration finale",
        },
        "atmosphere": {
            "zh-CN": "碧海晴空的冲绳琉球珊瑚海岸村落",
            "en": "emerald sunlit Okinawa Ryukyu coral coast village",
        },
        "mixing_post": [
            "close-miked intimate wooden room bloom",
            "lush studio plate reverb",
            "natural uncompressed concert dynamic range",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 98,
        "keyscale": "C major",
        "timesignature": 4,
        "duration": 90,
        "abc": False,
        "loop_penalty": 1.25,
        "seed": 7705,
        "sections": [
            {"tag": "Intro", "cue": "bright solo Okinawan sanshin plucks clearly outlining C Ryukyu scale (C-E-F-G-B)", "lyrics": ""},
            {"tag": "Theme A", "cue": "bouncy sanshin melody with lighthearted taiko and paranku hand-drum rhythm", "lyrics": ""},
            {"tag": "Theme B", "cue": "cheerful island bamboo flute singing over warm acoustic bass and sanshin chords", "lyrics": ""},
            {"tag": "Bridge", "cue": "gentle relaxed coastal sanshin breakdown with soft hand percussion", "lyrics": ""},
            {"tag": "Reprise", "cue": "joyful full Okinawan island folk return with sparkling flute and sanshin interplay", "lyrics": ""},
            {"tag": "Outro", "cue": "bright resolving Ryukyu cadence with clean sanshin ring-out", "lyrics": ""},
        ],
        "expected_profile": {"energy": "medium", "percussive": True, "stereo_wide": True, "vocal": False},
    },
    {
        "id": "51-nordic-viking-ritual",
        "category": "world-electronic-ambient",
        "creation_mode": "instrumental",
        "icon": "shield",
        "ensemble_id": "nordic-world-folk",
        "mode_flavor": "nordic-dorian-drone",
        "motif": {
            "en": "evolving ancient Nordic bowed melody over resonant open-fifth drone",
            "zh-CN": "层层递进的北欧维京弓弦主旋律与空五度持续音",
        },
        "name": {"zh-CN": "北欧维京仪式古民谣 · 弓弦与战鼓", "en": "Nordic Viking-Age Ritual Neo-Folk · Tagelharpa"},
        "summary": {
            "zh-CN": "88 BPM 专业北欧史诗/维京仪式古民谣（Nordic Neo-Folk），多利亚空五度持续音，马尾弓弦琴 Tagelharpa、克拉维克里拉琴、羊角号与北欧萨满战鼓。",
            "en": "88 BPM authentic Viking-age Dark Nordic Ritual Neo-Folk in D Dorian over open-fifth drones, featuring horsehair tagelharpa, Kravik lyre, bukkehorn, and heavy shamanic frame drums.",
        },
        "accent": "#0284c7",
        "style": {
            "zh-CN": "原始厚重的北欧维京时期仪式古民谣（Dark Nordic Ritual Neo-Folk）",
            "en": "Authentic archaic Viking-age Dark Nordic Ritual Neo-Folk instrumental",
        },
        "instruments": {
            "lead": ["Nordic horsehair tagelharpa bowed lyre"],
            "harmony": ["archaic plucked Kravik lyre", "Nordic nyckelharpa & Hardanger fiddle harmonies"],
            "bass": ["deep open-fifth bowed drone & throat resonance"],
            "rhythm": ["heavy Nordic shamanic frame drum & war percussion"],
            "texture": ["distant Nordic bukkehorn & bronze lur war-horn"],
        },
        "emotion": {
            "zh-CN": "苍茫、原始、庄严神秘与史诗战士仪式感",
            "en": "primal, solemn, mythic, rugged, ancient Nordic warrior ritual gravity",
        },
        "dynamic_arc": {
            "zh-CN": "低沉空五度持续音与远方羊角号划破寒夜，萨满框架战鼓层层擂响，马尾弓弦琴嘶鸣展开史诗主旋律，中段里拉琴静谧吟唱后推进至宏大北欧仪式高潮",
            "en": "deep open-fifth drone and distant bukkehorn emerging from silence, shamanic frame drums building beneath an evolving bowed tagelharpa theme, quiet Kravik lyre invocation bridge, and thunderous ritual climax",
        },
        "atmosphere": {
            "zh-CN": "火把摇曳的北欧峡湾长屋与冰雪峭壁",
            "en": "torch-lit Nordic fjord longhouse & frozen mountain cliffs",
        },
        "mixing_post": [
            "raw Nordic stone-hall ritual acoustics",
            "wide cinematic stereo panorama",
            "natural uncompressed concert dynamic range",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 88,
        "keyscale": "D minor",
        "timesignature": 4,
        "duration": 90,
        "abc": False,
        "loop_penalty": 1.25,
        "seed": 7706,
        "sections": [
            {"tag": "Intro", "cue": "deep open-fifth D-A bowed drone and haunting distant bukkehorn call in stone hall", "lyrics": ""},
            {"tag": "Ritual Pulse", "cue": "heavy Nordic shamanic frame drums building an ancient warrior march with rising low horn swells", "lyrics": ""},
            {"tag": "Tagelharpa Theme", "cue": "raw raspy horsehair tagelharpa playing an expressive evolving D Dorian melody layered with plucked Kravik lyre", "lyrics": ""},
            {"tag": "Skaldic Bridge", "cue": "drums drop out into sparse intimate Kravik lyre arpeggios and deep resonant throat-drone overtones", "lyrics": ""},
            {"tag": "Grand Ritual Climax", "cue": "full Nordic ensemble with thunderous frame drums, soaring nyckelharpa, tagelharpa, and bronze lur blasts", "lyrics": ""},
            {"tag": "Outro", "cue": "drums fade leaving solitary open-fifth drone and echoing mountain horn", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": False},
    },
    {
        "id": "52-nordic-fjord-ballad",
        "category": "world-electronic-ambient",
        "creation_mode": "instrumental",
        "icon": "mountain",
        "ensemble_id": "nordic-world-folk",
        "mode_flavor": "nordic-dorian-drone",
        "motif": {
            "en": "lyrical Kravik lyre arpeggios and Nordic fjord drone phrasing",
            "zh-CN": "北欧吟游诗人里拉琴分解与峡湾长音动机",
        },
        "name": {"zh-CN": "北欧峡湾吟游 · 里拉琴与提琴", "en": "Nordic Fjord Skaldic Folk · Kravik Lyre"},
        "summary": {
            "zh-CN": "76 BPM 苍茫诗意的北欧吟游古民谣（Skaldic Nordic Folk），克拉维克里拉琴拨弦、哈当厄尔提琴与按键提琴、低沉空五度持续音与远方长号。",
            "en": "76 BPM atmospheric Nordic Skaldic Folk ballad in A Dorian with open-fifth drones, intimate plucked Kravik lyre, Hardanger fiddle, nyckelharpa, and distant fjord horn.",
        },
        "accent": "#38bdf8",
        "style": {
            "zh-CN": "苍茫静谧的北欧峡湾吟游古民谣（Nordic Skaldic Folk）",
            "en": "Atmospheric ancient Nordic Skaldic fjord folk instrumental ballad",
        },
        "instruments": {
            "lead": ["Nordic horsehair tagelharpa bowed lyre"],
            "harmony": ["archaic plucked Kravik lyre", "Nordic nyckelharpa & Hardanger fiddle harmonies"],
            "bass": ["deep open-fifth bowed drone & throat resonance"],
            "rhythm": ["no drums, drumless free-flowing ambience"],
            "texture": ["distant Nordic bukkehorn & bronze lur war-horn", "subtle highland mist & wooden hall room resonance"],
        },
        "emotion": {
            "zh-CN": "苍茫、孤寂、诗意辽阔与古老传说感",
            "en": "wistful, vast, ancient, contemplative, mythic Nordic winter solitude",
        },
        "dynamic_arc": {
            "zh-CN": "克拉维克里拉琴如水波般轻拨开篇，哈当厄尔提琴与按键提琴吟唱古老传说，中段远方羊角号呼应后静谧淡出",
            "en": "intimate plucked Kravik lyre opening over soft open-fifth drone, expressive Hardanger fiddle and nyckelharpa storytelling melody, distant fjord horn swell, and tranquil wooden-hall fade",
        },
        "atmosphere": {
            "zh-CN": "黎明北欧迷雾峡湾与远古石崖",
            "en": "misty Nordic mountain valley at dawn overlooking a still icy fjord",
        },
        "mixing_post": [
            "open-air mountain fjord echo & organic wooden resonance",
            "natural uncompressed concert dynamic range",
            "wide cinematic stereo panorama",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 76,
        "keyscale": "A minor",
        "timesignature": 4,
        "duration": 90,
        "abc": False,
        "loop_penalty": 1.25,
        "seed": 7707,
        "sections": [
            {"tag": "Intro", "cue": "intimate archaic plucked Kravik lyre pattern in A Dorian over faint open-fifth A-E drone, drumless", "lyrics": ""},
            {"tag": "Theme A", "cue": "lyrical Hardanger fiddle and nyckelharpa weaving a wistful Nordic folk tale", "lyrics": ""},
            {"tag": "Development", "cue": "warm bowed tagelharpa harmony entering with gentle resonant fjord swells", "lyrics": ""},
            {"tag": "Bridge", "cue": "distant haunting bukkehorn echoing across open space above sparse Kravik lyre", "lyrics": ""},
            {"tag": "Reprise", "cue": "rich emotional full-string Nordic folk return with glowing overtone harmonies", "lyrics": ""},
            {"tag": "Outro", "cue": "gradual decrescendo to final plucked Kravik lyre chord and open-fifth resonance", "lyrics": ""},
        ],
        "expected_profile": {"energy": "low", "percussive": False, "stereo_wide": True, "vocal": False},
    },
    {
        "id": "53-celtic-highland-reel",
        "category": "world-electronic-ambient",
        "creation_mode": "instrumental",
        "icon": "trees",
        "ensemble_id": "nordic-world-folk",
        "mode_flavor": "dorian",
        "motif": {
            "en": "lively dancing Celtic reel fiddle ornament motif",
            "zh-CN": "欢快装饰音凯尔特高地提琴里尔舞曲动机",
        },
        "name": {"zh-CN": "凯尔特高地民谣 · 风笛与提琴舞曲", "en": "Celtic Highland Folk · Uilleann Pipes & Fiddle"},
        "summary": {
            "zh-CN": "120 BPM 热烈欢腾的爱尔兰/苏格兰凯尔特高地民谣舞曲，多利亚调式，爱尔兰肘风笛、高地小提琴与哨笛、布祖基琴与宝思兰手鼓。",
            "en": "120 BPM spirited traditional Celtic Highland reel in D Dorian featuring Irish uilleann pipes, lively fiddle & tin whistle, acoustic bouzouki, and bodhrán frame drum.",
        },
        "accent": "#16a34a",
        "style": {
            "zh-CN": "热烈欢腾的传统凯尔特高地风笛与小提琴民谣舞曲",
            "en": "Spirited traditional Irish and Scottish Celtic Highland folk reel instrumental",
        },
        "instruments": {
            "lead": ["Celtic highland fiddle & Irish tin whistle", "Irish uilleann pipes melodic lead"],
            "harmony": ["driving Irish acoustic bouzouki & folk guitar"],
            "bass": ["warm acoustic folk bass & low bagpipe drone"],
            "rhythm": ["energetic Irish bodhran frame drum groove"],
            "texture": ["subtle highland mist & wooden hall room resonance"],
        },
        "emotion": {
            "zh-CN": "欢腾、豪爽、自由奔放与高地庆典活力",
            "en": "joyful, spirited, rousing, rustic, and infectious Celtic tavern celebration",
        },
        "dynamic_arc": {
            "zh-CN": "哨笛与布祖基琴轻快领奏起舞，高地小提琴与宝思兰鼓热烈切入，中段风笛悠扬独奏后全乐队狂欢终曲",
            "en": "nimble tin whistle and bouzouki pickup launching into driving fiddle and bodhran reel, soulful uilleann pipes solo interlude, and rousing full-band highland finale",
        },
        "atmosphere": {
            "zh-CN": "雾霭缭绕的苏格兰高地山谷与暖炉酒馆",
            "en": "windswept misty Scottish highland valley and hearth tavern",
        },
        "mixing_post": [
            "close-miked intimate wooden room bloom",
            "natural uncompressed concert dynamic range",
            "wide cinematic stereo panorama",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 120,
        "keyscale": "D minor",
        "timesignature": 4,
        "duration": 90,
        "abc": False,
        "loop_penalty": 1.25,
        "seed": 7708,
        "sections": [
            {"tag": "Intro", "cue": "crisp Irish tin whistle melody and strumming acoustic bouzouki establishing D Dorian reel", "lyrics": ""},
            {"tag": "Reel A", "cue": "lively Celtic fiddle joining over bouncy bodhran frame drum and warm bagpipe drone", "lyrics": ""},
            {"tag": "Reel B", "cue": "soaring Irish uilleann pipes trading rapid ornamented phrases with the fiddle", "lyrics": ""},
            {"tag": "Highland Bridge", "cue": "bodhran pauses briefly for soulful uilleann pipes and soft acoustic guitar air before beat returns", "lyrics": ""},
            {"tag": "Final Reel", "cue": "full-energy rousing Celtic celebration with fiddle, whistle, pipes, bouzouki, and driving bodhran", "lyrics": ""},
            {"tag": "Outro", "cue": "tight lively traditional fiddle turnaround ending cleanly on strong unison note", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": False},
    },
    {
        "id": "54-silk-road-hijaz-caravan",
        "category": "world-electronic-ambient",
        "creation_mode": "instrumental",
        "icon": "compass",
        "ensemble_id": "nordic-world-folk",
        "mode_flavor": "maqam-hijaz",
        "motif": {
            "en": "ornamented Silk Road Maqam Hijaz modal improvisation motif",
            "zh-CN": "丝绸之路希贾兹增二度装饰音即兴动机",
        },
        "name": {"zh-CN": "丝路大漠 · 乌德琴希贾兹调式", "en": "Silk Road Caravan · Oud & Ney · Maqam Hijaz"},
        "summary": {
            "zh-CN": "102 BPM 神秘瑰丽的丝绸之路地域民族器乐，采用中东/西域希贾兹调式（1-b2-3-4-5-b6-b7 增二度色彩），乌德琴、奈伊芦笛、弓弦与达布卡手鼓。",
            "en": "102 BPM evocative Silk Road & Middle Eastern folk ensemble in Maqam Hijaz (1-b2-3-4-5-b6-b7 augmented second) with Arabic oud, breathy ney flute, bowed strings, and darbuka.",
        },
        "accent": "#d97706",
        "style": {
            "zh-CN": "神秘瑰丽的丝绸之路与中东传统乌德琴希贾兹民乐合奏",
            "en": "Evocative traditional Silk Road and Middle Eastern Maqam Hijaz folk ensemble instrumental",
        },
        "instruments": {
            "lead": ["Silk Road Arabic oud plucked lead", "breathy Middle Eastern ney reed flute"],
            "harmony": ["expressive Middle Eastern bowed strings & qanun"],
            "bass": ["deep open-fifth bowed drone & throat resonance"],
            "rhythm": ["syncopated Middle Eastern darbuka goblet drum & riq"],
            "texture": ["subtle highland mist & wooden hall room resonance"],
        },
        "emotion": {
            "zh-CN": "神秘、炽热、瑰丽辽阔与大漠古道苍茫感",
            "en": "mysterious, warm, hypnotic, dramatic, and timeless desert caravan wonder",
        },
        "dynamic_arc": {
            "zh-CN": "乌德琴即兴散板勾勒希贾兹增二度色彩，达布卡手鼓切入带动商队前行，奈伊笛与弦乐齐鸣推向瑰丽高潮",
            "en": "expressive solo oud taqsim introducing the Maqam Hijaz augmented second, syncopated darbuka groove entering for the caravan journey, soaring ney flute bridge, and rich sweeping string climax",
        },
        "atmosphere": {
            "zh-CN": "金色暮光下的丝绸之路大漠商队绿洲",
            "en": "golden twilight Silk Road desert caravan oasis",
        },
        "mixing_post": [
            "close-miked intimate wooden room bloom",
            "lush studio plate reverb",
            "wide cinematic stereo panorama",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 102,
        "keyscale": "D minor",
        "timesignature": 4,
        "duration": 90,
        "abc": False,
        "loop_penalty": 1.25,
        "seed": 7709,
        "sections": [
            {"tag": "Intro", "cue": "intimate solo Arabic oud taqsim emphasizing D Maqam Hijaz (D-Eb-F#-G-A-Bb-C) augmented second", "lyrics": ""},
            {"tag": "Theme A", "cue": "syncopated darbuka goblet drum and riq groove locking with ornate oud melody", "lyrics": ""},
            {"tag": "Theme B", "cue": "haunting breathy ney reed flute soaring over lush bowed strings and shimmering qanun", "lyrics": ""},
            {"tag": "Bridge", "cue": "percussion strips back to hand-drum pulse and expressive ney-and-oud call and response", "lyrics": ""},
            {"tag": "Caravan Climax", "cue": "full sweeping Silk Road ensemble with dramatic string unison, oud runs, and intricate darbuka", "lyrics": ""},
            {"tag": "Outro", "cue": "graceful resolving Hijaz cadence tapering into lingering oud resonance", "lyrics": ""},
        ],
        "expected_profile": {"energy": "medium", "percussive": True, "stereo_wide": True, "vocal": False},
    },
]


def apply_world_folk_catalog_upgrades(
    ensembles: list[dict[str, Any]],
    palettes: dict[str, Any],
    presets: list[dict[str, Any]],
    preset_by_id: dict[str, dict[str, Any]],
    ensemble_by_id: dict[str, dict[str, Any]],
) -> None:
    """Merge V6.5 Nordic/World ensemble rack, non-standard scales, ethnic instruments & 9 presets."""
    if NORDIC_WORLD_ENSEMBLE_KIT["id"] not in ensemble_by_id:
        ensembles.append(NORDIC_WORLD_ENSEMBLE_KIT)
        ensemble_by_id[NORDIC_WORLD_ENSEMBLE_KIT["id"]] = NORDIC_WORLD_ENSEMBLE_KIT

    # Append 9 non-standard / folk mode flavors
    existing_modes = {str(m.get("id") or "").lower() for m in palettes.get("mode_flavors") or []}
    for mf in NONSTANDARD_MODE_FLAVORS:
        if mf["id"].lower() not in existing_modes:
            palettes["mode_flavors"].append(dict(mf))
            existing_modes.add(mf["id"].lower())

    # Append ethnic & Nordic instruments
    for role, items in WORLD_FOLK_INSTRUMENTS.items():
        target = palettes["instruments"][role]
        existing = {it["en"].lower() for it in target}
        for it in items:
            if it["en"].lower() not in existing:
                target.append(dict(it))
                existing.add(it["en"].lower())

    # Append motifs, atmospheres, mixing FX
    for key, extra_list in (
        ("motifs", WORLD_FOLK_MOTIFS),
        ("atmospheres", WORLD_FOLK_ATMOSPHERES),
        ("mixing_post", WORLD_FOLK_MIXING),
    ):
        target = palettes[key]
        existing = {it["en"].lower() for it in target}
        for it in extra_list:
            if it["en"].lower() not in existing:
                target.append(dict(it))
                existing.add(it["en"].lower())

    # Append 9 direct-output World / Chinese / Japanese / Nordic Folk presets
    for wp in WORLD_FOLK_PRESETS:
        if wp["id"] not in preset_by_id:
            presets.append(wp)
            preset_by_id[wp["id"]] = wp
