"""V8.3 Game OST & Vocal OST Catalog Expansion:
- 2 new modes (`jrpg-royal-road`, `ukrainian-dorian`)
- 7 composable game-vocal building blocks
- 6 composable game-OST timbre/arrangement & 5 acoustics/mixing building blocks
- 16 new QA-lint-passing Game OST presets (`64`–`79`, bringing total from 63 to 79: 73 Music + 6 Film SFX)
"""

from __future__ import annotations

from typing import Any

# 2 New Game-OST Modes (registered into MUSICIAN_PALETTES["mode_flavors"])
V83_OST_MODES: list[dict[str, Any]] = [
    {
        "id": "jrpg-royal-road",
        "region": "game-ost",
        "formula": "IV-V-iii-vi",
        "intervals": [0, 2, 4, 5, 7, 9, 11],
        "compatible_anchor": "major",
        "en": "JRPG Royal Road progression (IV-V-iii-vi with Maj7/9 bittersweet forward momentum)",
        "zh-CN": "JRPG 王道进行 (IV-V-iii-vi · 热血怀旧循环推进)",
    },
    {
        "id": "ukrainian-dorian",
        "region": "eastern-europe",
        "formula": "1-2-b3-#4-5-6-b7",
        "intervals": [0, 2, 3, 6, 7, 9, 10],
        "compatible_anchor": "minor",
        "en": "Ukrainian Dorian / Romanian minor scale (1-2-b3-#4-5-6-b7, sharp Slavic & Balkan folk tension)",
        "zh-CN": "斯拉夫·乌克兰多利亚 (1-2-♭3-♯4-5-6-♭7 · 猎魔异教战歌)",
    },
]

# 7 Composable Game-Vocal Blocks + 6 Composable Game-OST Timbre Blocks (+ supporting authentic channel blocks)
V83_OST_INSTRUMENTS: dict[str, list[dict[str, Any]]] = {
    "lead": [
        # 7 Composable Game-Vocal Blocks
        {
            "en": "ethereal conlang soprano vocalise",
            "zh-CN": "空灵造语女高音吟唱 · 尼尔/奥日风",
            "ensembles": ["symphony-orchestra", "jazz-acoustic-salon"],
            "family": "orchestral",
        },
        {
            "en": "liturgical Latin mixed SATB epic choir",
            "zh-CN": "拟拉丁混声史诗圣咏合唱 · 魂系",
            "ensembles": ["symphony-orchestra"],
            "family": "orchestral",
        },
        {
            "en": "upfront dry acid-jazz soul female lead vocal",
            "zh-CN": "贴脸干声 Acid Jazz 灵魂女声 · P5风",
            "ensembles": ["pop-rock-band", "jazz-acoustic-salon"],
            "family": "band-pop",
        },
        {
            "en": "intimate close-mic breathy folk female vocal",
            "zh-CN": "近场气声民谣女声与自和声 · 哈迪斯风",
            "ensembles": ["jazz-acoustic-salon", "pop-rock-band"],
            "family": "jazz-acoustic",
        },
        {
            "en": "Slavic white-voice open-throat female folk chant",
            "zh-CN": "斯拉夫白声无颤音穿透女声喊唱 · 巫师3风",
            "ensembles": ["nordic-world-folk"],
            "family": "guofeng-world",
        },
        {
            "en": "high-energy modern anime rock-electronic lead vocal",
            "zh-CN": "二次元高燃摇滚电音爆发主唱",
            "ensembles": ["pop-rock-band", "analog-synth-rig"],
            "family": "band-pop",
        },
        {
            "en": "expressive Chinese operatic & folk soprano vocal",
            "zh-CN": "东方戏腔与清澈民乐女声",
            "ensembles": ["guofeng-folk-ensemble"],
            "family": "guofeng-world",
        },
        # Composable Game-OST Lead Timbre Blocks
        {
            "en": "dry claustrophobic close-mic processed cello",
            "zh-CN": "极干近麦处理独奏大提琴",
            "ensembles": ["symphony-orchestra", "analog-synth-rig"],
            "family": "orchestral",
        },
        {
            "en": "punchy jazz-fusion big-band horn section",
            "zh-CN": "凌厉大乐队爵士融合铜管号组",
            "ensembles": ["jazz-acoustic-salon", "pop-rock-band"],
            "family": "jazz-acoustic",
        },
        {
            "en": "gritty analog sawtooth neo-noir synth lead",
            "zh-CN": "粗砺模拟锯齿波新黑色电影合成主奏",
            "ensembles": ["analog-synth-rig"],
            "family": "synth-edm",
        },
    ],
    "harmony": [
        {
            "en": "baroque harpsichord & gothic counterpoint",
            "zh-CN": "巴洛克羽管键琴与哥特对位声部",
            "ensembles": ["symphony-orchestra", "snes-16bit-rpg"],
            "family": "orchestral",
        },
        {
            "en": "buzzing medieval hurdy-gurdy drone & kemenche fiddle",
            "zh-CN": "中世纪手摇风琴持续音与凯曼切古提琴",
            "ensembles": ["nordic-world-folk"],
            "family": "guofeng-world",
        },
        {
            "en": "intimate chamber strings & delicate acoustic harp",
            "zh-CN": "清透室内乐弦乐与细腻竖琴织体",
            "ensembles": ["symphony-orchestra", "snes-16bit-rpg", "jazz-acoustic-salon"],
            "family": "orchestral",
        },
        {
            "en": "tense narrow-band tactical synth pulse & muted arpeggio",
            "zh-CN": "紧绷窄频战术合成脉冲与闷音琶音",
            "ensembles": ["analog-synth-rig"],
            "family": "synth-edm",
        },
        {
            "en": "plucked Turkish saz lute & Slavic acoustic strums",
            "zh-CN": "土耳其萨兹拨弦琴与斯拉夫原声扫弦",
            "ensembles": ["nordic-world-folk"],
            "family": "guofeng-world",
        },
    ],
    "bass": [
        {
            "en": "active melodic 8th-note JRPG electric bassline",
            "zh-CN": "活跃八分音符旋律型 JRPG 电贝斯",
            "ensembles": ["pop-rock-band", "snes-16bit-rpg"],
            "family": "band-pop",
        },
        {
            "en": "deep sustained chamber cello bass",
            "zh-CN": "深沉绵长室内乐大提琴低音",
            "ensembles": ["symphony-orchestra", "jazz-acoustic-salon"],
            "family": "orchestral",
        },
    ],
    "rhythm": [
        {
            "en": "sparse tight industrial tactical percussion & muted sub-pulse",
            "zh-CN": "稀疏紧致工业战术打击乐与闷音低频脉冲",
            "ensembles": ["analog-synth-rig"],
            "family": "synth-edm",
        },
    ],
    "texture": [
        {
            "en": "delicate dry studio room air & acoustic breath detail",
            "zh-CN": "细腻干爽录音室空气与原声呼吸细节",
            "ensembles": ["jazz-acoustic-salon", "pop-rock-band"],
            "family": "jazz-acoustic",
        },
        {
            "en": "raw outdoor Slavic campfire wood-smoke & horsehair overtones",
            "zh-CN": "原始斯拉夫荒野原木腔体与马尾弓弦泛音",
            "ensembles": ["nordic-world-folk"],
            "family": "guofeng-world",
        },
        {
            "en": "ghostly ruined-cathedral ambient air & distant chimes",
            "zh-CN": "废墟大教堂空灵空气与远方钟鸣余韵",
            "ensembles": ["symphony-orchestra"],
            "family": "orchestral",
        },
    ],
}

# 5 Composable Game-OST Acoustics & Mixing Blocks
V83_OST_MIXING: list[dict[str, Any]] = [
    {
        "en": "transparent JRPG chamber studio clarity, zero cinematic sub-boom",
        "zh-CN": "透明 JRPG 室内乐清澈声场 · 去电影味",
        "ensembles": ["snes-16bit-rpg", "symphony-orchestra", "pop-rock-band", "jazz-acoustic-salon"],
        "family": "orchestral",
    },
    {
        "en": "heavy pumping sidechain dark-synth drive",
        "zh-CN": "强侧链抽吸暗黑合成器推进 · Katana ZERO味",
        "ensembles": ["analog-synth-rig"],
        "family": "synth-edm",
    },
    {
        "en": "dry claustrophobic close-mic tactical acoustics",
        "zh-CN": "极干近麦幽闭战术声学 · Into the Breach味",
        "ensembles": ["symphony-orchestra", "analog-synth-rig"],
        "family": "orchestral",
    },
    {
        "en": "upfront dry punchy vocal studio mix",
        "zh-CN": "贴脸干声高冲击人声混音 · P5/二次元味",
        "ensembles": ["pop-rock-band", "jazz-acoustic-salon", "analog-synth-rig"],
        "family": "band-pop",
    },
    {
        "en": "raw rustic Eastern European medieval acoustic folk hall",
        "zh-CN": "原始东欧中世纪原生态民谣木厅声学",
        "ensembles": ["nordic-world-folk"],
        "family": "guofeng-world",
    },
]

V83_OST_MOTIFS: list[dict[str, Any]] = [
    {
        "en": "soaring bittersweet IV-V-iii-vi JRPG royal-road melody",
        "zh-CN": "昂扬微涩 JRPG 王道进行 (IV-V-iii-vi) 主旋律动机",
        "ensembles": ["snes-16bit-rpg", "pop-rock-band", "symphony-orchestra"],
    },
    {
        "en": "blistering violin-and-guitar unison JRPG battle riff",
        "zh-CN": "高速小提琴与电吉他齐奏 JRPG 战斗主钩",
        "ensembles": ["pop-rock-band", "symphony-orchestra"],
    },
    {
        "en": "virtuoso baroque 16th-note piano & gothic harpsichord counterpoint",
        "zh-CN": "炫技巴洛克十六分音符钢琴与羽管键琴对位动机",
        "ensembles": ["symphony-orchestra", "snes-16bit-rpg"],
    },
    {
        "en": "wistful 3/4 chamber waltz suspended-note motif",
        "zh-CN": "忧郁 3/4 拍室内乐圆舞曲悬留音动机",
        "ensembles": ["jazz-acoustic-salon", "symphony-orchestra"],
    },
    {
        "en": "primal rhythmic Slavic white-voice call-and-response chant motif",
        "zh-CN": "原始斯拉夫白嗓问答式战歌动机",
        "ensembles": ["nordic-world-folk"],
    },
    {
        "en": "tragic 3/4 liturgical Latin requiem choir ostinato",
        "zh-CN": "悲壮 3/4 拍拉丁圣咏安魂曲合唱动机",
        "ensembles": ["symphony-orchestra"],
    },
]

V83_OST_ATMOSPHERES: list[dict[str, Any]] = [
    {
        "en": "windswept sunlit emerald JRPG overworld plains and airship skies",
        "zh-CN": "晴风拂面的 JRPG 碧绿大地图原野与飞空艇晴空",
    },
    {
        "en": "high-altitude crystalline dungeon bridge during an agile JRPG duel",
        "zh-CN": "高空晶石遗迹长桥上的疾走 JRPG 剑影决战",
    },
    {
        "en": "moonlit marble cathedral ballroom of a fateful baroque piano duel",
        "zh-CN": "月光照耀的大理石圣殿舞厅宿命钢琴决斗",
    },
    {
        "en": "rain-streaked underground subterranean kingdom of glowing ruins",
        "zh-CN": "细雨微光笼罩的幽深地底失落王国遗迹",
    },
    {
        "en": "sun-drenched coastal rainbow circuit with roaring drift corners",
        "zh-CN": "阳光闪耀的海滨彩虹赛道与欢快漂移弯道",
    },
    {
        "en": "stained-glass gothic vampire castle grand library under crimson moon",
        "zh-CN": "血月下彩绘玻璃映照的哥特古堡大书库",
    },
    {
        "en": "1990 Famicom 8-bit rain-swept harbor fortress ninja platformer stage",
        "zh-CN": "1990 红白机雨夜港口要塞像素忍者动作关卡",
    },
    {
        "en": "cramped armored mech cockpit scanning a glowing tactical grid",
        "zh-CN": "幽闭重甲机兵驾驶舱内的战术网格读秒决断",
    },
    {
        "en": "rain-slicked neo-noir midnight alley glowing in magenta and cyan",
        "zh-CN": "紫红青色霓虹浸染的午夜新黑色电影雨巷",
    },
    {
        "en": "misty Slavic pine bog and torch-lit witcher monster hunting ground",
        "zh-CN": "迷雾缭绕的斯拉夫荒野松林沼泽猎魔战阵",
    },
    {
        "en": "overgrown sunlit post-apocalyptic cathedral ruins filled with drifting petals",
        "zh-CN": "绿藤缠绕、花瓣飘落的末日废土静谧遗迹",
    },
    {
        "en": "stylish midnight Tokyo velvet lounge and phantom-thief heist rooftop",
        "zh-CN": "时尚午夜东京天鹅绒爵士廊与怪盗屋顶突袭",
    },
    {
        "en": "ash-choked gothic cathedral nave during a tragic fallen-god boss fight",
        "zh-CN": "灰烬飘落的暗黑哥特大教堂堕落神明终战厅",
    },
    {
        "en": "candlelit underworld marble chamber beside a shimmering river of souls",
        "zh-CN": "烛火微曳、冥河微光流淌的神话幽冥殿堂",
    },
    {
        "en": "high-speed futuristic urban battlefield flashing with electric prism arcs",
        "zh-CN": "电光棱镜闪耀的高速未来都市二次元决战场",
    },
    {
        "en": "mist-crowned cliffside painted-screen pavilion amid crimson war banners",
        "zh-CN": "云海悬崖绘屏戏台与烈风猎猎的东方战旗",
    },
]

# 16 New QA-Lint-Passing Game OST Presets (64–79, bringing total to 79 = 73 Music + 6 Film SFX)
V83_OST_PRESETS: list[dict[str, Any]] = [
    # 64. JRPG Royal Road Overworld
    {
        "id": "64-jrpg-royal-road-overworld",
        "category": "game-bgm",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "loop_mode": True,
        "icon": "compass",
        "ensemble_id": "snes-16bit-rpg",
        "mode_flavor": "jrpg-royal-road",
        "motif": {
            "en": "soaring bittersweet IV-V-iii-vi JRPG royal-road melody",
            "zh-CN": "昂扬微涩 JRPG 王道进行 (IV-V-iii-vi) 主旋律动机",
        },
        "name": {
            "zh-CN": "王道冒险原野 · JRPG 大地图循环",
            "en": "Royal Road Overworld · JRPG Field Loop",
        },
        "summary": {
            "zh-CN": "112 BPM JRPG 王道进行 (IV-V-iii-vi) 大地图循环（经典 FF / 时空之轮 / 八方旅人风格逆向）：主旋律优先、活跃八分音符电贝斯、透明室内乐清澈声场（零好莱坞低频轰鸣）。",
            "en": "112 BPM melody-first classic JRPG overworld loop (FF / Chrono / Octopath style reverse) built on IV-V-iii-vi Royal Road progression with solo violin, flute/brass lead, active 8th-note bass, and transparent chamber clarity.",
        },
        "accent": "#10b981",
        "style": {
            "zh-CN": "主旋律优先的经典日系 JRPG 王道进行大地图与城镇循环配乐（透明室内乐编制，去电影化）",
            "en": "Melody-first classic Japanese RPG overworld field and town loop instrumental with transparent chamber clarity",
        },
        "instruments": {
            "lead": ["expressive solo violin", "16-bit SNES brass & flute lead"],
            "harmony": [
                "intimate chamber strings & delicate acoustic harp",
                "concert harp sweeping glissando arpeggios",
            ],
            "bass": ["active melodic 8th-note JRPG electric bassline"],
            "rhythm": ["clean modern pop drum kit"],
            "texture": ["delicate celesta bell droplets"],
        },
        "emotion": {
            "zh-CN": "昂扬、怀旧、微甜微涩与启程探索的明朗朝气",
            "en": "adventurous, bittersweet, bright, nostalgic, and melody-forward JRPG optimism",
        },
        "dynamic_arc": {
            "zh-CN": "清亮长笛与独奏小提琴瞬间抛出王道主旋律，活跃八分音符贝斯与竖琴琶音托起推进感，弦乐对位转折后无缝回扣大地图循环",
            "en": "immediate singable violin and flute theme over IV-V-iii-vi progression, active melodic 8th-note bass and harp counterpoint lift, nostalgic turnaround bridge, and seamless loop return",
        },
        "atmosphere": {
            "zh-CN": "晴风拂面的 JRPG 碧绿大地图原野与飞空艇晴空",
            "en": "windswept sunlit emerald JRPG overworld plains and airship skies",
        },
        "mixing_post": [
            "transparent JRPG chamber studio clarity, zero cinematic sub-boom",
            "close-miked intimate wooden room bloom",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 112,
        "keyscale": "G major",
        "timesignature": 4,
        "duration": 60,
        "abc": False,
        "loop_penalty": 1.18,
        "seed": 8301,
        "sections": [
            {"tag": "Hook A1", "cue": "bright expressive solo violin and flute stating catchy G major IV-V-iii-vi royal-road theme", "lyrics": ""},
            {"tag": "Hook A2", "cue": "active melodic 8th-note electric bass, harp arpeggios and crisp pop drums lifting the groove", "lyrics": ""},
            {"tag": "Turnaround B", "cue": "bittersweet chamber strings counter-melody with sparkling celesta bell droplets", "lyrics": ""},
            {"tag": "Loop Return", "cue": "soaring violin and horn unison over full JRPG chamber rhythm locking cleanly back to loop", "lyrics": ""},
        ],
        "expected_profile": {"energy": "medium", "percussive": True, "stereo_wide": True, "vocal": False},
    },
    # 65. Falcom jdk Violin x Rock Battle
    {
        "id": "65-jrpg-falcom-violin-rock",
        "category": "game-bgm",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "loop_mode": True,
        "icon": "swords",
        "ensemble_id": "pop-rock-band",
        "mode_flavor": "jrpg-royal-road",
        "motif": {
            "en": "blistering violin-and-guitar unison JRPG battle riff",
            "zh-CN": "高速小提琴与电吉他齐奏 JRPG 战斗主钩",
        },
        "name": {
            "zh-CN": "疾走剑影 · 日式小提琴摇滚战",
            "en": "Blazing Blade · High-Speed JRPG Violin-Rock Battle",
        },
        "summary": {
            "zh-CN": "156 BPM 高燃 JRPG 小提琴摇滚战斗循环（Falcom 伊苏 / 轨迹风格逆向）：独奏小提琴×过载电吉他疾速齐奏、活跃八分音符旋律贝斯与王道进行热血推进。",
            "en": "156 BPM exhilarating JRPG battle loop (Falcom jdk style reverse) fusing solo violin and overdriven electric guitar unison over active 8th-note melodic bass and Royal Road momentum.",
        },
        "accent": "#ef4444",
        "style": {
            "zh-CN": "高燃疾走的日系 JRPG 小提琴摇滚战斗循环配乐",
            "en": "Exhilarating high-speed Japanese RPG violin-rock battle loop instrumental with melodic guitar and violin twin-lead",
        },
        "instruments": {
            "lead": ["expressive solo violin", "crunchy overdriven electric guitar"],
            "harmony": ["clean chorus electric guitar chords", "bright stacked synth chords"],
            "bass": ["active melodic 8th-note JRPG electric bassline"],
            "rhythm": ["driving energetic rock drums"],
            "texture": ["crystalline micro-arpeggio starlight"],
        },
        "emotion": {
            "zh-CN": "热血、疾走、爽朗昂扬与高能 JRPG 战斗快感",
            "en": "exhilarating, heroic, fiery, uplifting, and relentless JRPG battle momentum",
        },
        "dynamic_arc": {
            "zh-CN": "小提琴与过载电吉他高速双主奏破空齐鸣，活跃旋律贝斯与疾走摇滚鼓全速冲刺，电吉他与小提琴交替对飙后满燃无缝回扣循环",
            "en": "blistering solo violin and overdriven guitar unison opening, agile 8th-note melodic bass and driving rock drums, rapid violin-guitar duel turnaround, and seamless full-speed loop return",
        },
        "atmosphere": {
            "zh-CN": "高空晶石遗迹长桥上的疾走 JRPG 剑影决战",
            "en": "high-altitude crystalline dungeon bridge during an agile JRPG duel",
        },
        "mixing_post": [
            "transparent JRPG chamber studio clarity, zero cinematic sub-boom",
            "crisp punchy modern transient snap",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 156,
        "keyscale": "D major",
        "timesignature": 4,
        "duration": 60,
        "abc": False,
        "loop_penalty": 1.18,
        "seed": 8302,
        "sections": [
            {"tag": "Hook A1", "cue": "blistering solo violin and overdriven electric guitar unison riff with active 8th-note bass", "lyrics": ""},
            {"tag": "Hook A2", "cue": "soaring D major IV-V-iii-vi royal-road battle chorus with driving rock drums and bright synths", "lyrics": ""},
            {"tag": "Turnaround B", "cue": "virtuoso call-and-response solo violin and crunchy guitar duel over galloping melodic bass", "lyrics": ""},
            {"tag": "Loop Return", "cue": "explosive twin-lead violin and guitar climax snapping cleanly back into opening riff", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": False},
    },
    # 66. Yoko Shimomura Baroque Piano Duel
    {
        "id": "66-jrpg-baroque-piano-duel",
        "category": "game-bgm",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "loop_mode": False,
        "icon": "piano",
        "ensemble_id": "symphony-orchestra",
        "mode_flavor": "harmonic-minor",
        "motif": {
            "en": "virtuoso baroque 16th-note piano & gothic harpsichord counterpoint",
            "zh-CN": "炫技巴洛克十六分音符钢琴与羽管键琴对位动机",
        },
        "name": {
            "zh-CN": "宿命华彩 · 巴洛克钢琴小提琴决斗",
            "en": "Fateful Virtuoso · Baroque Piano JRPG Boss Duel",
        },
        "summary": {
            "zh-CN": "142 BPM 悲壮巴洛克钢琴决斗大曲式（下村阳子 / 王国之心风格逆向，90s）：音乐会三角钢琴十六分音符狂飙、凄美独奏小提琴与疾速短弓室内弦乐。",
            "en": "142 BPM dramatic JRPG baroque duel (Yoko Shimomura / Kingdom Hearts style reverse, 90s) featuring virtuoso 16th-note concert grand piano runs, tragic solo violin, and fierce spiccato strings in D harmonic minor.",
        },
        "accent": "#6366f1",
        "style": {
            "zh-CN": "悲壮炫技的日系 JRPG 巴洛克音乐会钢琴与独奏小提琴宿命决斗配乐",
            "en": "Virtuoso tragic Japanese RPG baroque concert grand piano and solo violin fateful duel instrumental",
        },
        "instruments": {
            "lead": ["acoustic grand piano", "expressive solo violin"],
            "harmony": [
                "fierce spiccato orchestral strings ostinato",
                "sweeping legato string ensemble",
            ],
            "bass": ["deep orchestral contrabass & tuba"],
            "rhythm": ["booming orchestral timpani & taiko"],
            "texture": ["intimate mechanical piano hammer warmth"],
        },
        "emotion": {
            "zh-CN": "悲壮、宿命、凌厉优雅与情感撕裂的决斗张力",
            "en": "tragic, passionate, virtuoso, noble, and dramatically bittersweet duel intensity",
        },
        "dynamic_arc": {
            "zh-CN": "独奏钢琴十六分音符琶音孤冷破题，凄美小提琴拉响 D 和声小调宿命主题，急弦乐与定音鼓正面交锋，中段钢琴华彩悬停后冲向悲壮全奏终曲",
            "en": "virtuoso solo grand piano 16th-note arpeggio intro, weeping solo violin theme in D harmonic minor, fierce spiccato string clash, tender piano cadenza breakdown, and tragic full-ensemble finale",
        },
        "atmosphere": {
            "zh-CN": "月光照耀的大理石圣殿舞厅宿命钢琴决斗",
            "en": "moonlit marble cathedral ballroom of a fateful baroque piano duel",
        },
        "mixing_post": [
            "transparent JRPG chamber studio clarity, zero cinematic sub-boom",
            "natural uncompressed concert dynamic range",
            "lush studio plate reverb",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 142,
        "keyscale": "D minor",
        "timesignature": 4,
        "duration": 90,
        "abc": False,
        "loop_penalty": 1.22,
        "seed": 8303,
        "sections": [
            {"tag": "Intro", "cue": "rapid virtuoso concert grand piano 16th-note baroque arpeggio pickup in D harmonic minor", "lyrics": ""},
            {"tag": "Theme A", "cue": "tragic weeping solo violin soaring over cascading piano runs and fierce spiccato strings", "lyrics": ""},
            {"tag": "Theme B", "cue": "dramatic counterpoint duel between piano octaves, legato strings, and booming timpani", "lyrics": ""},
            {"tag": "Bridge", "cue": "sudden stripped-back intimate solo piano and fragile solo violin reflection", "lyrics": ""},
            {"tag": "Climax Reprise", "cue": "all-out passionate piano arpeggios, full sweeping strings, and heroic tragic violin peak", "lyrics": ""},
            {"tag": "Outro", "cue": "decisive minor baroque cadence with ringing concert piano final chord", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": False},
    },
    # 67. Metroidvania Melancholy Chamber (Hollow Knight / Ori)
    {
        "id": "67-metroidvania-melancholy-chamber",
        "category": "game-bgm",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "loop_mode": True,
        "icon": "sparkles",
        "ensemble_id": "jazz-acoustic-salon",
        "mode_flavor": "aeolian",
        "motif": {
            "en": "wistful 3/4 chamber waltz suspended-note motif",
            "zh-CN": "忧郁 3/4 拍室内乐圆舞曲悬留音动机",
        },
        "name": {
            "zh-CN": "幽邃遗迹 · 银河城 3/4 室内乐循环",
            "en": "Hollow Ruins · Metroidvania 3/4 Chamber Loop",
        },
        "summary": {
            "zh-CN": "88 BPM 3/4 拍忧郁无鼓室内乐探索循环（空洞骑士 / 奥日风格逆向）：近场毛毡钢琴、凄美独奏大提琴、清透室内弦乐与钢片琴星点。",
            "en": "88 BPM 3/4 drumless melancholy Metroidvania chamber exploration loop (Hollow Knight / Ori style reverse) with intimate felt piano, mournful solo cello, chamber strings, and delicate celesta droplets.",
        },
        "accent": "#8b5cf6",
        "style": {
            "zh-CN": "忧郁空灵的 3/4 拍银河城探索无鼓室内乐循环配乐",
            "en": "Melancholy ethereal 3/4 waltz drumless Metroidvania chamber exploration loop instrumental",
        },
        "instruments": {
            "lead": ["warm felt upright piano", "warm singing solo cello melody"],
            "harmony": ["intimate chamber strings & delicate acoustic harp"],
            "bass": ["deep sustained chamber cello bass"],
            "rhythm": ["no drums, drumless free-flowing ambience"],
            "texture": ["delicate celesta bell droplets"],
        },
        "emotion": {
            "zh-CN": "忧郁、孤寂、诗意凄美与幽深废墟的静谧探索感",
            "en": "melancholic, wistful, lonely, delicate, and hauntingly beautiful exploration calm",
        },
        "dynamic_arc": {
            "zh-CN": "毛毡钢琴轻落三拍子悬留和弦，独奏大提琴如叹息般进入，钢片琴微光与柔和室内弦乐层层托起后轻缓回扣无缝循环",
            "en": "intimate felt piano 3/4 waltz opening, mournful singing cello counter-melody, shimmering celesta and warm chamber string swell, and seamless quiet loop return",
        },
        "atmosphere": {
            "zh-CN": "细雨微光笼罩的幽深地底失落王国遗迹",
            "en": "rain-streaked underground subterranean kingdom of glowing ruins",
        },
        "mixing_post": [
            "transparent JRPG chamber studio clarity, zero cinematic sub-boom",
            "lush studio plate reverb",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 88,
        "keyscale": "A minor",
        "timesignature": 3,
        "duration": 60,
        "abc": False,
        "loop_penalty": 1.18,
        "seed": 8304,
        "sections": [
            {"tag": "Hook A1", "cue": "intimate warm felt upright piano playing delicate 3/4 A minor waltz arpeggios", "lyrics": ""},
            {"tag": "Hook A2", "cue": "mournful singing solo cello melody entering softly with delicate celesta bell droplets", "lyrics": ""},
            {"tag": "Turnaround B", "cue": "bittersweet intimate chamber strings and acoustic harp swelling gently in 3/4 flow", "lyrics": ""},
            {"tag": "Loop Return", "cue": "felt piano and sustained cello receding delicately into seamless opening waltz loop", "lyrics": ""},
        ],
        "expected_profile": {"energy": "low", "percussive": False, "stereo_wide": True, "vocal": False},
    },
    # 68. Nintendo Big-Band Jazz-Fusion Race (Mario Kart)
    {
        "id": "68-nintendo-bigband-fusion-race",
        "category": "game-bgm",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "loop_mode": True,
        "icon": "music",
        "ensemble_id": "jazz-acoustic-salon",
        "mode_flavor": "mixolydian",
        "motif": {
            "en": "catchy syncopated melodic hook riff",
            "zh-CN": "抓耳切分主旋律钩子乐句",
        },
        "name": {
            "zh-CN": "彩虹漂移 · 大乐队爵士融合竞速",
            "en": "Rainbow Drift · Big-Band Jazz-Fusion Race",
        },
        "summary": {
            "zh-CN": "136 BPM 欢快大乐队爵士融合竞速循环（马力欧卡丁车风格逆向）：凌厉铜管号组、高亢中音萨克斯、弹跳 Slap 贝斯、Rhodes 爵士和弦与干脆放克鼓。",
            "en": "136 BPM exuberant big-band jazz-fusion racing loop (Nintendo racing / Mario Kart style reverse) with punchy horn section, soaring alto saxophone, bouncy slap bass, Rhodes chords, and crisp studio pocket drums.",
        },
        "accent": "#f59e0b",
        "style": {
            "zh-CN": "欢快闪耀的任天堂大乐队爵士融合游戏竞速循环配乐",
            "en": "Exuberant sunlit Japanese big-band jazz-fusion video game racing circuit loop instrumental",
        },
        "instruments": {
            "lead": [
                "punchy jazz-fusion big-band horn section",
                "expressive soaring alto saxophone solo",
            ],
            "harmony": [
                "warm Rhodes maj7 chords",
                "clean chorus-drenched city-pop rhythm guitar",
            ],
            "bass": ["bouncy syncopated slap electric bass"],
            "rhythm": ["tight dry pocket funk drums with crisp hi-hats"],
            "texture": ["bright crisp handclaps & tambourine accents"],
        },
        "emotion": {
            "zh-CN": "欢快、璀璨、爽朗律动与晴空竞速的极致愉悦",
            "en": "joyful, exuberant, funky, sparkling, and high-spirited arcade racing delight",
        },
        "dynamic_arc": {
            "zh-CN": "凌厉铜管齐奏瞬间拉开漂移号角，Slap 贝斯与紧致干爽鼓组高速咬合，中音萨克斯炫技独奏转折后全乐队拍手回归无缝循环",
            "en": "punchy big-band horn fanfare kickoff, locking slap bass and tight pocket funk drums, dazzling alto saxophone turnaround solo, and seamless full-brass loop return",
        },
        "atmosphere": {
            "zh-CN": "阳光闪耀的海滨彩虹赛道与欢快漂移弯道",
            "en": "sun-drenched coastal rainbow circuit with roaring drift corners",
        },
        "mixing_post": [
            "transparent JRPG chamber studio clarity, zero cinematic sub-boom",
            "crisp punchy modern transient snap",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 136,
        "keyscale": "F major",
        "timesignature": 4,
        "duration": 55,
        "abc": False,
        "loop_penalty": 1.18,
        "seed": 8305,
        "sections": [
            {"tag": "Hook A1", "cue": "punchy big-band horn section riff over bouncy slap electric bass and crisp pocket drums", "lyrics": ""},
            {"tag": "Hook A2", "cue": "bright Rhodes maj7 chords, chorus guitar comping, and sparkling tambourine groove lift", "lyrics": ""},
            {"tag": "Turnaround B", "cue": "dazzling soaring alto saxophone jazz-fusion solo with tight syncopated brass stabs", "lyrics": ""},
            {"tag": "Loop Return", "cue": "full exuberant big-band brass and slap bass hook locking cleanly into opening bar", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": False},
    },
    # 69. Bloodstained Gothic Castle
    {
        "id": "69-bloodstained-gothic-castle",
        "category": "game-bgm",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "loop_mode": True,
        "icon": "flame",
        "ensemble_id": "symphony-orchestra",
        "mode_flavor": "harmonic-minor",
        "motif": {
            "en": "virtuoso baroque 16th-note piano & gothic harpsichord counterpoint",
            "zh-CN": "炫技巴洛克十六分音符钢琴与羽管键琴对位动机",
        },
        "name": {
            "zh-CN": "血月古堡 · 巴洛克羽管键琴哥特",
            "en": "Blood Moon Castle · Gothic Baroque Loop",
        },
        "summary": {
            "zh-CN": "132 BPM 哥特巴洛克古堡循环（血污 / 恶魔城风格逆向）：羽管键琴急促对位、哥特管风琴、独奏小提琴与新古典失真吉他交锋。",
            "en": "132 BPM gothic castle loop (Bloodstained / Castlevania style reverse) combining baroque harpsichord counterpoint, dramatic pipe organ, solo violin, and neoclassical electric guitar in D harmonic minor.",
        },
        "accent": "#dc2626",
        "style": {
            "zh-CN": "华丽暗黑的巴洛克羽管键琴与新古典摇滚哥特古堡探索循环配乐",
            "en": "Elegant dark baroque gothic vampire-castle game loop fusing harpsichord, pipe organ, violin, and neoclassical rock",
        },
        "instruments": {
            "lead": [
                "expressive solo violin",
                "dramatic gothic pipe organ",
                "crunchy overdriven electric guitar",
            ],
            "harmony": [
                "baroque harpsichord & gothic counterpoint",
                "fierce spiccato orchestral strings ostinato",
            ],
            "bass": ["active melodic 8th-note JRPG electric bassline"],
            "rhythm": ["driving energetic rock drums"],
            "texture": ["delicate celesta bell droplets"],
        },
        "emotion": {
            "zh-CN": "华丽、暗黑、贵族哥特美学与凌厉破城气势",
            "en": "gothic, aristocratic, dark baroque, energetic, and dramatically alluring",
        },
        "dynamic_arc": {
            "zh-CN": "清脆羽管键琴与独奏小提琴引出 D 和声小调华丽古堡主题，哥特管风琴与电吉他齐奏推起气势，高速巴洛克对位转折后无缝回扣循环",
            "en": "crisp baroque harpsichord and solo violin opening in D harmonic minor, gothic pipe organ and guitar unison surge, agile baroque counterpoint turnaround, and seamless castle loop return",
        },
        "atmosphere": {
            "zh-CN": "血月下彩绘玻璃映照的哥特古堡大书库",
            "en": "stained-glass gothic vampire castle grand library under crimson moon",
        },
        "mixing_post": [
            "transparent JRPG chamber studio clarity, zero cinematic sub-boom",
            "lush studio plate reverb",
            "crisp punchy modern transient snap",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 132,
        "keyscale": "D minor",
        "timesignature": 4,
        "duration": 65,
        "abc": False,
        "loop_penalty": 1.18,
        "seed": 8306,
        "sections": [
            {"tag": "Hook A1", "cue": "crisp baroque harpsichord arpeggios and expressive solo violin over active 8th-note bass", "lyrics": ""},
            {"tag": "Hook A2", "cue": "dramatic gothic pipe organ, crunchy electric guitar, and driving rock drums entering", "lyrics": ""},
            {"tag": "Turnaround B", "cue": "virtuoso harpsichord and violin baroque counterpoint over fierce spiccato strings", "lyrics": ""},
            {"tag": "Loop Return", "cue": "full neoclassical gothic castle theme with organ, violin, and guitar snapping back to loop", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": False},
    },
    # 70. KAGE Cyber-Ninja 8-Bit (Locked NES 2A03)
    {
        "id": "70-kage-cyber-ninja-8bit",
        "category": "game-retro",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "loop_mode": True,
        "icon": "gamepad",
        "ensemble_id": "nes-2a03-chip",
        "purity_profile": "nes-2a03-pure",
        "mode_flavor": "dorian",
        "motif": {
            "en": "soaring high-velocity 1990 Famicom 8-bit ninja square-wave melody",
            "zh-CN": "高燃疾走 1990 红白机 8-bit 忍者方波歌唱主旋律",
        },
        "name": {
            "zh-CN": "暗夜忍者关卡 · 8-bit 硬件芯片 (锁词)",
            "en": "Night Shinobi Stage · Locked 1990 NES 2A03 8-bit",
        },
        "summary": {
            "zh-CN": "156 BPM 红白机 NES 2A03 纯干锁词 8-bit 忍者动作关卡循环（赤影战士风格逆向）：D 小调多利亚 + C♯ 导音、50% 歌唱性方波主旋律、25% 和声对位琶音、跳跃三角波与 15-bit LFSR 噪声脉冲。",
            "en": "156 BPM authentic locked dry 1990 Famicom NES 2A03 ninja stage loop (Shadow of the Ninja / KAGE style reverse, lock_plan_caption=True) in D Dorian with C# leading-tone cadence, soaring 50% pulse lead, 25% square counterpoint, quantized triangle bass, and 15-bit LFSR noise-channel ticks.",
        },
        "accent": "#22c55e",
        "style": {
            "zh-CN": "纯干硬件直出的 1990 红白机 NES 2A03 五通道忍者动作关卡 8-bit 锁词芯片循环配乐（纯单声道干声直出，零原声乐器）",
            "en": "Authentic locked 5-channel 1990 Japanese Famicom NES 2A03 hardware 8-bit ninja stage BGM chiptune loop, strictly monophonic raw dry console chip output with zero acoustic instruments",
        },
        "instruments": {
            "lead": [
                "NES 2A03 50% pulse-wave lead channel",
            ],
            "harmony": ["NES 2A03 25% square-wave counter-melody and rapid arpeggios"],
            "bass": ["NES 2A03 quantized triangle-wave bass channel"],
            "rhythm": ["NES 2A03 15-bit LFSR noise-channel ticks and triangle pitch-drop chip pulse"],
            "texture": [
                "strictly monophonic raw dry NES hardware chip output with zero acoustic instruments",
            ],
        },
        "emotion": {
            "zh-CN": "英气、冷峻、极速疾走与 1990 红白机忍者动作关卡燃魂",
            "en": "heroic, urgent, sharp, crisp 1990 Famicom 8-bit shinobi stage adventure energy",
        },
        "dynamic_arc": {
            "zh-CN": "高穿透 50% 方波立即唱出 D 多利亚忍者主旋律，跳跃三角波与 15-bit LFSR 噪声脉冲紧密咬合，25% 方波三度和声与 C♯ 导音推升转折后无缝干声回扣循环",
            "en": "immediate soaring singing 50% square-wave main theme in D minor / D Dorian with C# leading-tone turnarounds over tight driving triangle bass, harmonized 25% square B-section climb, crisp 15-bit LFSR noise-burst turnaround, and seamless classic monophonic dry 8-bit hardware loop return",
        },
        "atmosphere": {
            "zh-CN": "1990 红白机雨夜港口要塞像素忍者动作关卡",
            "en": "1990 Famicom 8-bit rain-swept harbor fortress ninja platformer stage",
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
        "duration": 55,
        "abc": False,
        "lock_plan_caption": True,
        "loop_penalty": 1.20,
        "music_temperature": 0.92,
        "seed": 19904,
        "sections": [
            {"tag": "Hook A1", "cue": "bright soaring 50% square-wave D minor ninja lead melody over quantized triangle bass and 15-bit LFSR noise-channel ticks", "lyrics": ""},
            {"tag": "Hook A2", "cue": "harmonized 25% square-wave counter-melody in thirds and rapid minor arpeggios lifting the main hook", "lyrics": ""},
            {"tag": "Turnaround B", "cue": "heroic high-register 16th-note square-wave climb resolving through A7 C# leading tone with crisp 15-bit LFSR noise-channel bursts", "lyrics": ""},
            {"tag": "Loop Return", "cue": "full 5-channel 1990 NES 2A03 dry monophonic hardware ninja stage theme locking cleanly back to bar one", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": False, "vocal": False},
    },
    # 71. Into the Breach Tactical Mech Desperation
    {
        "id": "71-tactical-mech-desperation",
        "category": "game-bgm",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "loop_mode": True,
        "icon": "shield",
        "ensemble_id": "analog-synth-rig",
        "mode_flavor": "phrygian",
        "motif": {
            "en": "hypnotic repeating 4-bar ostinato motif",
            "zh-CN": "四小节循环固定音型动机",
        },
        "name": {
            "zh-CN": "幽闭战术 · 机甲战棋大提琴脉冲",
            "en": "Tactical Mech · Claustrophobic Cello Pulse",
        },
        "summary": {
            "zh-CN": "98 BPM 极干近麦战术机甲战棋循环（陷阵之志 / Into the Breach 风格逆向）：幽闭处理独奏大提琴、窄频合成脉冲、冷峻工业打击与 C 弗里吉亚紧绷绝望感。",
            "en": "98 BPM dry claustrophobic indie tactical mech loop (Into the Breach style reverse) with close-mic processed cello, tense narrow-band synth pulse, and sparse industrial percussion in C Phrygian.",
        },
        "accent": "#64748b",
        "style": {
            "zh-CN": "极干近麦幽闭的独立战术机甲战棋独奏大提琴与工业合成脉冲循环配乐",
            "en": "Dry claustrophobic indie tactical mech strategy game loop fusing close-mic processed cello and minimalist industrial synth pulse",
        },
        "instruments": {
            "lead": ["dry claustrophobic close-mic processed cello"],
            "harmony": ["tense narrow-band tactical synth pulse & muted arpeggio"],
            "bass": ["reese distorted cyber sub-bass growl"],
            "rhythm": ["sparse tight industrial tactical percussion & muted sub-pulse"],
            "texture": ["rain-like soft tape hiss"],
        },
        "emotion": {
            "zh-CN": "幽闭、冷静、背水一战的紧绷绝望与精准战术思考",
            "en": "claustrophobic, stark, tense, cerebral, and desperate last-stand tactical focus",
        },
        "dynamic_arc": {
            "zh-CN": "窄频闷音脉冲锁定读秒压迫感，极干近麦大提琴拉出 C 弗里吉亚半音张力，工业微打击步步紧逼后冷静收束回扣循环",
            "en": "stark muted tactical synth pulse opening, dry close-mic processed cello bowing C Phrygian semitone tension, sparse industrial percussion tightening grip, and seamless loop return",
        },
        "atmosphere": {
            "zh-CN": "幽闭重甲机兵驾驶舱内的战术网格读秒决断",
            "en": "cramped armored mech cockpit scanning a glowing tactical grid",
        },
        "mixing_post": [
            "dry claustrophobic close-mic tactical acoustics",
            "crisp punchy modern transient snap",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 98,
        "keyscale": "C minor",
        "timesignature": 4,
        "duration": 60,
        "abc": False,
        "loop_penalty": 1.18,
        "seed": 8308,
        "sections": [
            {"tag": "Hook A1", "cue": "tense narrow-band muted synth pulse and sparse tight industrial tactical percussion", "lyrics": ""},
            {"tag": "Hook A2", "cue": "dry claustrophobic close-mic processed cello bowing stark C Phrygian semitone motif", "lyrics": ""},
            {"tag": "Turnaround B", "cue": "gritty restrained sub-bass growl swelling beneath tense rhythmic cello staccato", "lyrics": ""},
            {"tag": "Loop Return", "cue": "focused dry cello and tactical pulse locking seamlessly back into opening grid beat", "lyrics": ""},
        ],
        "expected_profile": {"energy": "medium", "percussive": True, "stereo_wide": False, "vocal": False},
    },
    # 72. Katana ZERO Neo-Noir Dark Synth
    {
        "id": "72-katana-noir-dark-synth",
        "category": "game-bgm",
        "creation_mode": "instrumental",
        "form_method": "organic-arc",
        "loop_mode": True,
        "icon": "zap",
        "ensemble_id": "analog-synth-rig",
        "mode_flavor": "dorian",
        "motif": {
            "en": "hypnotic repeating 4-bar ostinato motif",
            "zh-CN": "四小节循环固定音型动机",
        },
        "name": {
            "zh-CN": "霓虹武士 · 重侧链暗黑合成波循环",
            "en": "Katana Noir · Heavy Sidechain Dark-Synth",
        },
        "summary": {
            "zh-CN": "122 BPM 新黑色电影暗黑合成波动作循环（武士零 / Katana ZERO 风格逆向）：粗砺模拟锯齿波主奏、强侧链泵感抽吸、脉冲 Moog 低音与 80s 门控重鼓。",
            "en": "122 BPM hypnotic neo-noir dark-synth action loop (Katana ZERO style reverse) with gritty analog sawtooth lead, heavy pumping sidechain drive, pulsing Moog bass, and gated-reverb 80s drums.",
        },
        "accent": "#a855f7",
        "style": {
            "zh-CN": "强侧链抽吸的新黑色电影暗黑合成波动作游戏循环配乐",
            "en": "Hypnotic heavy-sidechain neo-noir dark-synth action video game loop instrumental",
        },
        "instruments": {
            "lead": ["gritty analog sawtooth neo-noir synth lead"],
            "harmony": ["lush analog Juno synth pads", "bright stacked synth chords"],
            "bass": ["pulsing 1980s Moog synth bass"],
            "rhythm": ["punchy gated-reverb 80s drums"],
            "texture": ["crystalline micro-arpeggio starlight"],
        },
        "emotion": {
            "zh-CN": "冷酷、催眠心流、霓虹暗黑与刀光一闪的致命律动",
            "en": "sleek, hypnotic, nocturnal, razor-cool, and adrenaline-soaked neo-noir flow",
        },
        "dynamic_arc": {
            "zh-CN": "脉冲 Moog 低音与门控重鼓瞬间拉出强侧链抽吸律动，粗砺锯齿波拉起 F 多利亚暗黑主钩，滤镜悬停抽吸后满血无缝回扣循环",
            "en": "pulsing Moog bass and punchy gated snare launching heavy sidechain pump, gritty sawtooth neo-noir lead hook in F Dorian, filtered hypnotic turnaround, and seamless dark-synth loop return",
        },
        "atmosphere": {
            "zh-CN": "紫红青色霓虹浸染的午夜新黑色电影雨巷",
            "en": "rain-slicked neo-noir midnight alley glowing in magenta and cyan",
        },
        "mixing_post": [
            "heavy pumping sidechain dark-synth drive",
            "tight sidechain compression groove",
            "warm analog tape saturation",
        ],
        "instrumental": True,
        "vocal_style": {"zh-CN": "", "en": ""},
        "language": "",
        "bpm": 122,
        "keyscale": "F minor",
        "timesignature": 4,
        "duration": 60,
        "abc": False,
        "loop_penalty": 1.18,
        "seed": 8309,
        "sections": [
            {"tag": "Hook A1", "cue": "pulsing 1980s Moog synth bass and punchy gated-reverb drums with heavy sidechain pump", "lyrics": ""},
            {"tag": "Hook A2", "cue": "gritty analog sawtooth neo-noir synth lead slicing over pumping Juno pads in F Dorian", "lyrics": ""},
            {"tag": "Turnaround B", "cue": "hypnotic analog filter sweep and crystalline micro-arpeggios building blade-edge tension", "lyrics": ""},
            {"tag": "Loop Return", "cue": "full-throttle dark-synth sawtooth hook and gated snare locking cleanly into opening beat", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": False},
    },
    # 73. The Witcher 3 Slavic White-Voice Folk Battle (VOCAL, Pure Organic Acoustic)
    {
        "id": "73-witcher-slavic-white-voice",
        "category": "game-bgm",
        "creation_mode": "vocal",
        "form_method": "organic-arc",
        "loop_mode": True,
        "icon": "swords",
        "ensemble_id": "nordic-world-folk",
        "mode_flavor": "ukrainian-dorian",
        "motif": {
            "en": "primal rhythmic Slavic white-voice call-and-response chant motif",
            "zh-CN": "原始斯拉夫白嗓问答式战歌动机",
        },
        "name": {
            "zh-CN": "猎魔异教战歌 · 斯拉夫白嗓原声民谣",
            "en": "Slavic White-Voice Battle · Pure Acoustic Folk",
        },
        "summary": {
            "zh-CN": "128 BPM 纯原生态斯拉夫白嗓战斗循环（巫师 3 风格逆向，人声）：乌克兰多利亚调式、开喉无颤音穿透女声喊唱、手摇风琴持续音、凯曼切古提琴、萨兹琴与框架战鼓。",
            "en": "128 BPM pure organic acoustic Slavic pagan folk battle vocal loop (The Witcher 3 style reverse) in E Ukrainian Dorian with open-throat white-voice female chant, hurdy-gurdy drone, kemenche fiddle, saz lute, and wooden frame drums.",
        },
        "accent": "#b45309",
        "style": {
            "zh-CN": "纯原声中世纪东欧斯拉夫白嗓异教猎魔战斗民谣声乐",
            "en": "Authentic acoustic medieval Eastern European Slavic pagan folk battle song with piercing female white-voice singing, bowed fiddle, hurdy-gurdy drone, and wooden frame drums",
        },
        "instruments": {
            "lead": ["Slavic white-voice open-throat female folk chant"],
            "harmony": [
                "buzzing medieval hurdy-gurdy drone & kemenche fiddle",
                "plucked Turkish saz lute & Slavic acoustic strums",
            ],
            "bass": ["deep open-fifth bowed drone & throat resonance"],
            "rhythm": ["heavy Nordic shamanic frame drum & war percussion"],
            "texture": ["raw outdoor Slavic campfire wood-smoke & horsehair overtones"],
        },
        "emotion": {
            "zh-CN": "野性、粗砺、原始异教祭祀与猎魔战阵的炽热穿透力",
            "en": "primal, fierce, raw, wild, and exhilarating medieval Slavic pagan folk battle intensity",
        },
        "dynamic_arc": {
            "zh-CN": "手摇风琴持续音与木质框架战鼓瞬间点燃荒野战阵，白嗓女声无颤音高亢唱腔破空切入，凯曼切古提琴与萨兹琴疾速轮奏后全编制原声呐喊回扣",
            "en": "buzzing hurdy-gurdy drone and wooden frame drums launching straight into fierce Slavic white-voice female singing, rapid kemenche fiddle and saz lute duel, and seamless raw acoustic folk return",
        },
        "atmosphere": {
            "zh-CN": "迷雾缭绕的斯拉夫荒野松林沼泽猎魔战阵",
            "en": "misty Slavic pine bog and torch-lit witcher monster hunting ground",
        },
        "mixing_post": [
            "raw rustic Eastern European medieval acoustic folk hall",
            "natural uncompressed concert dynamic range",
        ],
        "instrumental": False,
        "vocal_style": {
            "zh-CN": "原始斯拉夫白嗓无颤音开喉女声喊唱，充满荒野民谣战吼穿透力，纯原声人声",
            "en": "prominent primal Slavic white-voice open-throat female folk singing with fearless raw rustic acoustic projection",
        },
        "language": "en",
        "bpm": 128,
        "keyscale": "E minor",
        "timesignature": 4,
        "duration": 60,
        "abc": False,
        "lock_plan_caption": True,
        "loop_penalty": 1.18,
        "seed": 8310,
        "sections": [
            {
                "tag": "Hook A1",
                "cue": "prominent piercing Slavic white-voice female folk singing over wooden frame drums and hurdy-gurdy drone",
                "lyrics": (
                    "Hey! Le-le-le, le-le-le, sing to the storm\n"
                    "Oi da-na, oi da-na, fire keeps us warm\n"
                    "Steel in the moonlight, run through the trees\n"
                    "Hear the wild voices ride on the breeze"
                ),
            },
            {
                "tag": "Hook A2",
                "cue": "frantic kemenche fiddle and plucked saz lute trading sharp E Ukrainian Dorian riffs with fierce female folk singing",
                "lyrics": (
                    "Le-le-le, le-le-le, flame in the wind\n"
                    "Oi da-na, oi da-na, battle begins\n"
                    "Strike on the drum skin, call to the night\n"
                    "Shadows are breaking under our might"
                ),
            },
            {
                "tag": "Turnaround B",
                "cue": "call-and-response shouted Slavic female folk choir over accelerating wooden frame-drum pulse",
                "lyrics": (
                    "Hey! Hey! Through the wild dark wood\n"
                    "Oi da-na, stand where the hunters stood\n"
                    "Raise up the banner, echo the cry\n"
                    "Wolves in the valley howl to the sky"
                ),
            },
            {
                "tag": "Loop Return",
                "cue": "full raw acoustic medieval Slavic folk ensemble and soaring open-throat female war chant",
                "lyrics": (
                    "Hey! Le-le-le, le-le-le, sing to the storm\n"
                    "Oi da-na, oi da-na, fire keeps us warm\n"
                    "Steel in the moonlight, run through the trees\n"
                    "Hear the wild voices ride on the breeze"
                ),
            },
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": True},
    },
    # 74. NieR Ethereal Conlang Vocalise (VOCAL, 90s, 6 stages)
    {
        "id": "74-nier-conlang-vocalise",
        "category": "game-bgm",
        "creation_mode": "vocal",
        "form_method": "organic-arc",
        "loop_mode": False,
        "icon": "sparkles",
        "ensemble_id": "symphony-orchestra",
        "mode_flavor": "aeolian",
        "motif": {
            "en": "soaring wide-interval cinematic cantabile melody",
            "zh-CN": "宽音程宏大电影歌唱性长旋律",
        },
        "name": {
            "zh-CN": "废土混沌语 · 空灵造语女高音",
            "en": "Wasteland Conlang · Ethereal Soprano Vocalise",
        },
        "summary": {
            "zh-CN": "96 BPM 空灵造语女高音叙事配乐（尼尔风格逆向，90s 人声）：诗意混沌语元音歌词、空灵女高音吟唱、尼龙古典吉他、清透室内弦乐与废墟大教堂空旷混响。",
            "en": "96 BPM ethereal wasteland vocalise (NieR style reverse, 90s vocal) with poetic invented phonetic conlang lyrics, floating soprano lead, nylon classical guitar, chamber cello, and cathedral hall reverb.",
        },
        "accent": "#38bdf8",
        "style": {
            "zh-CN": "凄美空灵的废土诗意造语女高音与室内弦乐古典吉他游戏原声",
            "en": "Poignant ethereal wasteland game OST vocalise with invented phonetic conlang soprano, nylon guitar, and chamber orchestra",
        },
        "instruments": {
            "lead": ["ethereal conlang soprano vocalise", "nylon-string classical guitar"],
            "harmony": [
                "intimate chamber strings & delicate acoustic harp",
                "sweeping legato string ensemble",
            ],
            "bass": ["deep sustained chamber cello bass"],
            "rhythm": ["half-time dramatic orchestral snare & cymbal swell"],
            "texture": ["ghostly ruined-cathedral ambient air & distant chimes"],
        },
        "emotion": {
            "zh-CN": "凄美、空灵、沧桑孤寂与跨越纪元的温柔哀愁",
            "en": "ethereal, melancholic, haunting, tender, and timelessly poignant wasteland wonder",
        },
        "dynamic_arc": {
            "zh-CN": "尼龙吉他分解和弦在废墟回声中轻启，空灵女高音以诗意混沌语吟唱进入，副歌交响弦乐与半速军鼓温柔推升，桥段独白悬停后推向辽阔余韵终章",
            "en": "delicate nylon guitar arpeggio intro in cavernous ruins, floating conlang soprano verse, sweeping string and half-time percussion chorus swell, fragile solo bridge, and luminous emotional finale",
        },
        "atmosphere": {
            "zh-CN": "绿藤缠绕、花瓣飘落的末日废土静谧遗迹",
            "en": "overgrown sunlit post-apocalyptic cathedral ruins filled with drifting petals",
        },
        "mixing_post": [
            "cavernous cathedral hall reverb",
            "wide cinematic stereo panorama",
            "natural uncompressed concert dynamic range",
        ],
        "instrumental": False,
        "vocal_style": {
            "zh-CN": "空灵清透的造语混沌语女高音吟唱，头腔气声飘逸凄美，无尖锐辅音爆破",
            "en": "ethereal breathy soprano vocalise in poetic invented phonetic conlang vowels, floating head-voice poignancy",
        },
        "language": "en",
        "bpm": 96,
        "keyscale": "A minor",
        "timesignature": 4,
        "duration": 90,
        "abc": False,
        "loop_penalty": 1.20,
        "seed": 8311,
        "sections": [
            {"tag": "Intro", "cue": "delicate solo nylon-string classical guitar arpeggios resonating in vast sunlit ruins", "lyrics": ""},
            {
                "tag": "Verse 1",
                "cue": "ethereal breathy conlang soprano vocalise floating gently over nylon guitar and sustained cello",
                "lyrics": (
                    "Ah, so-la vi-re-a, lu-na sa-ve\n"
                    "Me-ri-a ko-re-na, fe-li-a ve\n"
                    "Si-la-va to-re-a, va-le-no ah\n"
                    "Ka-li-na so-me-ra, lu-mi-na"
                ),
            },
            {
                "tag": "Chorus 1",
                "cue": "soaring soprano vocalise rising with sweeping legato strings, harp, and gentle half-time percussion",
                "lyrics": (
                    "Oh, vi-re-a so-la, a-ve lu-mi-na\n"
                    "Se-ra-fi-na ko-la, me-li-a ah\n"
                    "To-va-re si-le-na, ka-ra-ve oh\n"
                    "A-le-ri-a so-la, vi-re-a"
                ),
            },
            {
                "tag": "Bridge",
                "cue": "stripped-back fragile soprano whisper with solitary harp and distant ruined-cathedral chimes",
                "lyrics": (
                    "Ah, lu-na si-le-na, fa-re-a\n"
                    "Me-lo-di-a ve-ra, so-la oh\n"
                    "Ka-re-na lu-mi-na, a-ve"
                ),
            },
            {
                "tag": "Final Chorus",
                "cue": "luminous full-orchestra string climax lifting high ethereal soprano harmony across wide hall",
                "lyrics": (
                    "Oh, vi-re-a so-la, a-ve lu-mi-na\n"
                    "Se-ra-fi-na ko-la, me-li-a ah\n"
                    "To-va-re si-le-na, ka-ra-ve oh\n"
                    "A-le-ri-a so-la, vi-re-a"
                ),
            },
            {"tag": "Outro", "cue": "solitary nylon guitar chord and lingering cathedral reverb tail fading gently", "lyrics": ""},
        ],
        "expected_profile": {"energy": "medium", "percussive": True, "stereo_wide": True, "vocal": True},
    },
    # 75. Persona 5 Upfront Dry Acid-Jazz Vocal (VOCAL, 95s, 6 stages)
    {
        "id": "75-persona-acid-jazz-vocal",
        "category": "game-bgm",
        "creation_mode": "vocal",
        "form_method": "organic-arc",
        "loop_mode": False,
        "icon": "headphones",
        "ensemble_id": "pop-rock-band",
        "mode_flavor": "dorian",
        "motif": {
            "en": "swinging chromatic jazz improvisation phrasing",
            "zh-CN": "摇摆半音阶爵士即兴乐句",
        },
        "name": {
            "zh-CN": "怪盗天鹅绒 · 贴脸酸爵士女声",
            "en": "Velvet Heist · Upfront Acid-Jazz Vocal",
        },
        "summary": {
            "zh-CN": "118 BPM 都会时尚酸爵士人声配乐（女神异闻录 5 风格逆向，95s 英文人声）：极近距贴脸干声灵魂女声、Rhodes 大七和弦、弹跳 Slap 贝斯与凌厉铜管号组。",
            "en": "118 BPM stylish Tokyo acid-jazz vocal track (Persona 5 style reverse, 95s EN vocal) with upfront dry soulful female lead, Rhodes maj7 chords, bouncy slap bass, and punchy brass horns.",
        },
        "accent": "#f43f5e",
        "style": {
            "zh-CN": "时尚高燃的东京都会酸爵士灵魂女声游戏战斗与潜行原声（贴脸干声混音）",
            "en": "Stylish upbeat Tokyo acid-jazz soul-funk vocal video game soundtrack with upfront dry female lead mix",
        },
        "instruments": {
            "lead": [
                "upfront dry acid-jazz soul female lead vocal",
                "punchy jazz-fusion big-band horn section",
            ],
            "harmony": [
                "warm Rhodes maj7 chords",
                "crisp wah-wah muted clean funk guitar",
            ],
            "bass": ["bouncy syncopated slap electric bass"],
            "rhythm": ["tight dry pocket funk drums with crisp hi-hats"],
            "texture": ["delicate dry studio room air & acoustic breath detail"],
        },
        "emotion": {
            "zh-CN": "时尚、洒脱、酷炫自信与午夜怪盗律动火花",
            "en": "stylish, groovy, confident, rebellious, and effortlessly cool urban acid-jazz swagger",
        },
        "dynamic_arc": {
            "zh-CN": "Slap 贝斯与 Rhodes 干爽律动口袋破题，贴脸干声灵魂女声洒脱吟唱，副歌大乐队铜管爆发托起高燃唱腔，桥段贝斯切分炫技后满血炸场收束",
            "en": "tight slap bass and Rhodes groove kickoff, upfront dry soulful female verse, explosive horn-driven chorus hook, slick bass-and-Rhodes bridge, and high-voltage full-band finale",
        },
        "atmosphere": {
            "zh-CN": "时尚午夜东京天鹅绒爵士廊与怪盗屋顶突袭",
            "en": "stylish midnight Tokyo velvet lounge and phantom-thief heist rooftop",
        },
        "mixing_post": [
            "upfront dry punchy vocal studio mix",
            "crisp punchy modern transient snap",
        ],
        "instrumental": False,
        "vocal_style": {
            "zh-CN": "极近距贴脸干声酸爵士灵魂女声，胸声充沛、切分洒脱、副歌高燃爆发",
            "en": "upfront dry close-mic soulful acid-jazz female lead vocal with confident phrasing and fiery chorus belting",
        },
        "language": "en",
        "bpm": 118,
        "keyscale": "F minor",
        "timesignature": 4,
        "duration": 95,
        "abc": False,
        "loop_penalty": 1.20,
        "seed": 8312,
        "sections": [
            {"tag": "Intro", "cue": "tight dry pocket funk drums, bouncy slap bass vamp, and silky Rhodes maj7 chords", "lyrics": ""},
            {
                "tag": "Verse 1",
                "cue": "upfront dry soulful female vocal riding crisp wah-wah funk guitar and tight slap bass",
                "lyrics": (
                    "Velvet shadows moving across the midnight floor\n"
                    "Read the calling card waiting right beside your door\n"
                    "Masks are shining bright underneath the crimson glow\n"
                    "Step into the spotlight, let the curtain go"
                ),
            },
            {
                "tag": "Chorus 1",
                "cue": "fiery belted female soul chorus with punchy big-band horn stabs and infectious pocket groove",
                "lyrics": (
                    "Take back the night before the clock strikes down\n"
                    "We steal the spotlight in this neon town\n"
                    "Feel the rhythm rising, watch the tables turn\n"
                    "Strike like lightning, let the velvet burn"
                ),
            },
            {
                "tag": "Bridge",
                "cue": "slick stripped-back Rhodes chords, agile slap bass fills, and smoky brass counter-lines",
                "lyrics": (
                    "Hold your breath, the phantom groove is locked in tight\n"
                    "Strings and brass are spinning through the city light\n"
                    "One last move before we vanish out of sight"
                ),
            },
            {
                "tag": "Final Chorus",
                "cue": "maximum energy soulful vocal peak with full brass section, funk guitar, and punchy drums",
                "lyrics": (
                    "Take back the night before the clock strikes down\n"
                    "We steal the spotlight in this neon town\n"
                    "Feel the rhythm rising, watch the tables turn\n"
                    "Strike like lightning, let the velvet burn"
                ),
            },
            {"tag": "Outro", "cue": "crisp syncopated horn hit and dry Rhodes turnaround ending cleanly", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": True},
    },
    # 76. Soulsborne Liturgical Latin Choir Boss (VOCAL, 3/4, 95s, language="la")
    {
        "id": "76-soulsborne-latin-choir-boss",
        "category": "game-bgm",
        "creation_mode": "vocal",
        "form_method": "organic-arc",
        "loop_mode": False,
        "icon": "crown",
        "ensemble_id": "symphony-orchestra",
        "mode_flavor": "harmonic-minor",
        "motif": {
            "en": "tragic 3/4 liturgical Latin requiem choir ostinato",
            "zh-CN": "悲壮 3/4 拍拉丁圣咏安魂曲合唱动机",
        },
        "name": {
            "zh-CN": "终焉安魂曲 · 3/4 拉丁合唱 Boss",
            "en": "Final Requiem · 3/4 Latin Choir Boss",
        },
        "summary": {
            "zh-CN": "126 BPM 3/4 拍拉丁圣咏 Boss 战（魂系 Boss 风格逆向，95s 拉丁语合唱）：混声 SATB 史诗圣咏、哥特管风琴、悲泣独奏小提琴与宏大教堂混响。",
            "en": "126 BPM 3/4 tragic boss requiem (Soulsborne style reverse, 95s Latin vocal) featuring liturgical mixed SATB choir, gothic pipe organ, weeping solo violin, fierce spiccato strings, and cavernous cathedral reverb.",
        },
        "accent": "#7c3aed",
        "style": {
            "zh-CN": "宏大悲壮的 3/4 拍暗黑哥特魂系 Boss 战拟拉丁圣咏合唱交响原声",
            "en": "Apocalyptic gothic 3/4 waltz Soulsborne boss battle orchestral requiem with liturgical Latin SATB choir",
        },
        "instruments": {
            "lead": [
                "liturgical Latin mixed SATB epic choir",
                "expressive solo violin",
                "dramatic gothic pipe organ",
            ],
            "harmony": [
                "fierce spiccato orchestral strings ostinato",
                "heroic orchestral brass stabs",
            ],
            "bass": ["deep orchestral contrabass & tuba"],
            "rhythm": ["booming orchestral timpani & taiko"],
            "texture": ["ghostly ruined-cathedral ambient air & distant chimes"],
        },
        "emotion": {
            "zh-CN": "庄严、悲壮、宗教敬畏与堕落神明终审的窒息史诗感",
            "en": "apocalyptic, solemn, tragic, gothic, and awe-inspiring boss-battle grandeur",
        },
        "dynamic_arc": {
            "zh-CN": "悲泣独奏小提琴与幽暗管风琴拉响三拍子安魂序幕，低沉拉丁耳语圣咏步步攀升，一阶段合唱与急弦乐全面爆发，桥段虔诚哀歌转入二阶段终极怒吼圣咏",
            "en": "haunting solo violin and gothic pipe organ 3/4 intro, ominous hushed Latin choir verse, explosive fortissimo SATB requiem chorus with brass and timpani, hushed tragic bridge, and apocalyptic phase-two finale",
        },
        "atmosphere": {
            "zh-CN": "灰烬飘落的暗黑哥特大教堂堕落神明终战厅",
            "en": "ash-choked gothic cathedral nave during a tragic fallen-god boss fight",
        },
        "mixing_post": [
            "cavernous cathedral hall reverb",
            "wide cinematic stereo panorama",
            "natural uncompressed concert dynamic range",
        ],
        "instrumental": False,
        "vocal_style": {
            "zh-CN": "宏大庄严的拟拉丁 SATB 混声美声圣咏合唱团，从耳语般悲怆渐强至命运终审怒吼",
            "en": "grand operatic liturgical Latin mixed SATB choir surging from hushed ominous chant to apocalyptic fortissimo requiem",
        },
        "language": "la",
        "bpm": 126,
        "keyscale": "D minor",
        "timesignature": 3,
        "duration": 95,
        "abc": False,
        "loop_penalty": 1.20,
        "seed": 8313,
        "sections": [
            {"tag": "Intro", "cue": "weeping solo violin and ominous gothic pipe organ establishing dark 3/4 D harmonic minor waltz", "lyrics": ""},
            {
                "tag": "Verse 1",
                "cue": "hushed ominous liturgical Latin SATB choir chant over tense spiccato strings and low contrabass",
                "lyrics": (
                    "Um-bra noc-tis ca-dit in ter-ram\n"
                    "San-guis ve-tus cla-mat in um-bra\n"
                    "Rex ci-ne-ris sur-git in flamm-is\n"
                    "Re-qui-em ae-ter-nam do-na"
                ),
            },
            {
                "tag": "Chorus 1",
                "cue": "thunderous fortissimo Latin SATB choir, heroic brass stabs, gothic organ, and booming timpani",
                "lyrics": (
                    "Di-es i-rae, sanc-tus do-mi-nus\n"
                    "Ig-nis sa-cer ar-det in cae-lo\n"
                    "Glo-ri-a mor-tis, ve-ni ad nos\n"
                    "Ma-le-dic-tus rex in ae-ter-num"
                ),
            },
            {
                "tag": "Bridge",
                "cue": "tragic stripped-back solo violin lament with trembling choir whispers in cathedral reverb",
                "lyrics": (
                    "Mi-se-re-re no-bis in te-ne-bris\n"
                    "Ex-au-di vo-cem la-cri-ma-rum\n"
                    "Lux pe-rit, um-bra re-gnat"
                ),
            },
            {
                "tag": "Final Chorus",
                "cue": "apocalyptic phase-two full-orchestra and SATB choir climax roaring across vast cathedral nave",
                "lyrics": (
                    "Di-es i-rae, sanc-tus do-mi-nus\n"
                    "Ig-nis sa-cer ar-det in cae-lo\n"
                    "Glo-ri-a mor-tis, ve-ni ad nos\n"
                    "Ma-le-dic-tus rex in ae-ter-num"
                ),
            },
            {"tag": "Outro", "cue": "final organ chord and haunting cathedral bell resonance decaying into silence", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": True},
    },
    # 77. Hades / Transistor Close-Mic Folk Lament (VOCAL, 90s, 6 stages)
    {
        "id": "77-hades-closemic-folk-lament",
        "category": "game-bgm",
        "creation_mode": "vocal",
        "form_method": "organic-arc",
        "loop_mode": False,
        "icon": "mic",
        "ensemble_id": "jazz-acoustic-salon",
        "mode_flavor": "dorian",
        "motif": {
            "en": "gentle cascading broken-chord arpeggio flow",
            "zh-CN": "温柔流水般分解和弦织体",
        },
        "name": {
            "zh-CN": "冥河低语 · 近麦神话民谣哀歌",
            "en": "Underworld Lament · Close-Mic Mythic Folk",
        },
        "summary": {
            "zh-CN": "84 BPM 私密近麦神话民谣哀歌（哈迪斯 / 晶体管风格逆向，90s 英文人声）：近场气声民谣女声与自和声、尼龙古典吉他、布祖基琴与温暖电子管磁带染色。",
            "en": "84 BPM intimate mythological close-mic folk vocal lament (Hades / Transistor style reverse, 90s EN vocal) with breathy alto female lead, nylon guitar, bouzouki arpeggios, and warm analog tape saturation.",
        },
        "accent": "#14b8a6",
        "style": {
            "zh-CN": "私密近场拾音的神话叙事民谣女声与原声拨弦游戏原声哀歌",
            "en": "Intimate close-mic acoustic mythological folk vocal lament video game soundtrack with nylon guitar and bouzouki",
        },
        "instruments": {
            "lead": [
                "intimate close-mic breathy folk female vocal",
                "nylon-string classical guitar",
            ],
            "harmony": [
                "driving Irish acoustic bouzouki & folk guitar",
                "intimate chamber strings & delicate acoustic harp",
            ],
            "bass": ["warm acoustic fretless bass"],
            "rhythm": ["soft brushed jazz snare & ride"],
            "texture": ["delicate dry studio room air & acoustic breath detail"],
        },
        "emotion": {
            "zh-CN": "私密、温柔、神话宿命感与耳畔轻诉的动人哀愁",
            "en": "intimate, haunting, warm, wistful, and deeply personal mythological yearning",
        },
        "dynamic_arc": {
            "zh-CN": "尼龙吉他与布祖基琴在近场木质暖室中轻拨启幕，气声女中音如在耳畔独白，副歌温柔自和声与轻柔刷鼓缓缓托起，桥段微光悬停后柔和收束",
            "en": "close-miked nylon guitar and bouzouki intro, breathy intimate alto verse, warm self-harmonized chorus with soft brushed snare and chamber strings, hushed candlelit bridge, and tender acoustic fade",
        },
        "atmosphere": {
            "zh-CN": "烛火微曳、冥河微光流淌的神话幽冥殿堂",
            "en": "candlelit underworld marble chamber beside a shimmering river of souls",
        },
        "mixing_post": [
            "close-miked intimate wooden room bloom",
            "warm analog tape saturation",
            "vintage tube-mic warm coloration",
        ],
        "instrumental": False,
        "vocal_style": {
            "zh-CN": "居家小棚近场气声民谣女中音与轻柔自和声，呼吸唇齿细节清澈动人",
            "en": "intimate close-mic breathy alto-mezzo folk female vocal with tender self-harmonies and delicate room presence",
        },
        "language": "en",
        "bpm": 84,
        "keyscale": "E minor",
        "timesignature": 4,
        "duration": 90,
        "abc": False,
        "loop_penalty": 1.20,
        "seed": 8314,
        "sections": [
            {"tag": "Intro", "cue": "intimate close-miked nylon classical guitar and plucked bouzouki arpeggios in E Dorian", "lyrics": ""},
            {
                "tag": "Verse 1",
                "cue": "breathy close-mic folk female vocal whispering over delicate acoustic guitar and fretless bass",
                "lyrics": (
                    "Down by the river where the silver waters sleep\n"
                    "Carry every quiet vow the underworld will keep\n"
                    "Footsteps on the marble hall are fading into gold\n"
                    "Listen to the broken strings remember what we told"
                ),
            },
            {
                "tag": "Chorus 1",
                "cue": "tender stacked female self-harmonies lifted by warm chamber strings and soft brushed snare",
                "lyrics": (
                    "Do not look back until we reach the sunlit shore\n"
                    "Follow every ember past the iron river door\n"
                    "Even in the ashes there is music in the dark\n"
                    "Singing through the shadow till we find a spark"
                ),
            },
            {
                "tag": "Bridge",
                "cue": "stripped-back fragile solo voice and delicate plucked harp in warm tape-saturated room air",
                "lyrics": (
                    "Strings are humming softly in the quiet candlelight\n"
                    "Hold the fragile melody against the endless night\n"
                    "Meet me where the morning wakes the stone"
                ),
            },
            {
                "tag": "Final Chorus",
                "cue": "heartfelt full acoustic ensemble with warm vocal harmonies, bouzouki, and glowing strings",
                "lyrics": (
                    "Do not look back until we reach the sunlit shore\n"
                    "Follow every ember past the iron river door\n"
                    "Even in the ashes there is music in the dark\n"
                    "Singing through the shadow till we find a spark"
                ),
            },
            {"tag": "Outro", "cue": "solitary nylon guitar harmonic ring fading cleanly into intimate room silence", "lyrics": ""},
        ],
        "expected_profile": {"energy": "low", "percussive": True, "stereo_wide": True, "vocal": True},
    },
    # 78. Modern ACG Rock-EDM Vocal Anthem (Arknights / ZZZ / Xenoblade)
    {
        "id": "78-acg-rock-edm-vocal-anthem",
        "category": "game-bgm",
        "creation_mode": "vocal",
        "form_method": "organic-arc",
        "loop_mode": False,
        "icon": "guitar",
        "ensemble_id": "pop-rock-band",
        "mode_flavor": "aeolian",
        "motif": {
            "en": "catchy syncopated melodic hook riff",
            "zh-CN": "抓耳切分主旋律钩子乐句",
        },
        "name": {
            "zh-CN": "棱镜过载 · 二次元摇滚电音燃曲",
            "en": "Overdrive Horizon · ACG Rock-EDM Anthem",
        },
        "summary": {
            "zh-CN": "144 BPM 现代二次元高燃摇滚电音人声燃曲（明日方舟 / 绝区零 / 异度神剑风格逆向，95s 英文人声）：高燃摇滚电音爆发主唱、失真吉他、合成器主奏与紧致侧链重鼓。",
            "en": "144 BPM high-octane modern ACG action-RPG rock-EDM vocal anthem (Arknights / ZZZ / Xenoblade style reverse, 95s EN vocal) with soaring anime rock-electronic vocal, distorted guitar, synth lead, and punchy drums.",
        },
        "accent": "#ec4899",
        "style": {
            "zh-CN": "人声主导的高燃现代二次元动作 RPG 流行摇滚电音女声主题燃曲",
            "en": "Vocal-driven melodic modern anime pop-rock and electronic battle anthem led by a bright soaring female singer",
        },
        "instruments": {
            "lead": [
                "high-energy modern anime rock-electronic lead vocal",
                "soaring analog synth lead",
            ],
            "harmony": [
                "bright stacked synth chords",
                "clean chorus electric guitar chords",
            ],
            "bass": ["active melodic 8th-note JRPG electric bassline"],
            "rhythm": ["driving energetic rock drums"],
            "texture": ["crystalline micro-arpeggio starlight"],
        },
        "emotion": {
            "zh-CN": "高燃、清亮、冲破天际的未来动作感与热血信念",
            "en": "uplifting, soaring, electric, bright, and anthemic action-RPG pop-rock adrenaline",
        },
        "dynamic_arc": {
            "zh-CN": "清脆合成器琶音与紧致鼓点利落破题，通透摇滚电音主歌让清亮女声居于最前方，副歌爆发高音与层叠电音和弦全面炸场，桥段抽鼓蓄能后冲向终极燃点",
            "en": "crisp synth arpeggio and punchy drum intro leaving clean space for a bright upfront female lead vocal verse, soaring anthemic chorus with wide stacked synth chords, half-time prism-charge bridge, and triumphant final vocal chorus",
        },
        "atmosphere": {
            "zh-CN": "电光棱镜闪耀的高速未来都市二次元决战场",
            "en": "high-speed futuristic urban battlefield flashing with electric prism arcs",
        },
        "mixing_post": [
            "upfront dry punchy vocal studio mix",
            "crisp punchy modern transient snap",
            "tight sidechain compression groove",
        ],
        "instrumental": False,
        "vocal_style": {
            "zh-CN": "居于最前方的清亮二次元流行摇滚电音女声主唱，咬字干脆、副歌高音爆发极具穿透力",
            "en": "prominent upfront bright Japanese anime pop-rock female lead vocalist with crisp articulation and soaring anthemic chorus belting",
        },
        "language": "en",
        "bpm": 144,
        "keyscale": "F# minor",
        "timesignature": 4,
        "duration": 95,
        "abc": False,
        "loop_penalty": 1.20,
        "seed": 8319,
        "sections": [
            {"tag": "Intro", "cue": "crisp bright synth arpeggio and punchy rock drums opening cleanly for the singer", "lyrics": ""},
            {
                "tag": "Verse 1",
                "cue": "prominent upfront bright anime female lead vocal over breathable tight 8th-note bass and clean guitar chords",
                "lyrics": (
                    "Shattered skyline flashing in the static storm\n"
                    "Zero-second countdown while the engines warm\n"
                    "Cutting through the signal with a blazing blade\n"
                    "Every broken limit is about to fade"
                ),
            },
            {
                "tag": "Chorus 1",
                "cue": "soaring belted anime female vocal chorus riding wide stacked synth chords and uplifting rock drums",
                "lyrics": (
                    "Break the horizon, ignite the sky tonight\n"
                    "Racing past the thunder in a flash of light\n"
                    "Raise up your heartbeat, never back down\n"
                    "We rewrite destiny above the burning ground"
                ),
            },
            {
                "tag": "Bridge",
                "cue": "dramatic half-time electronic breakdown spotlighting clear female voice and rising synth melody",
                "lyrics": (
                    "Silence for a heartbeat as the prism bends\n"
                    "Charge the final resonance before the world ascends\n"
                    "Three, two, one, let the overdrive begin"
                ),
            },
            {
                "tag": "Final Chorus",
                "cue": "triumphant high-energy pop-rock EDM finale with soaring upfront female vocal and shimmering synths",
                "lyrics": (
                    "Break the horizon, ignite the sky tonight\n"
                    "Racing past the thunder in a flash of light\n"
                    "Raise up your heartbeat, never back down\n"
                    "We rewrite destiny above the burning ground"
                ),
            },
            {"tag": "Outro", "cue": "crisp unison synth and electric guitar cadence resolving cleanly", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": True},
    },
    # 79. Guofeng Operatic & Folk Soprano Vocal Battle (Genshin / Black Myth feel, ZH)
    {
        "id": "79-guofeng-operatic-vocal-battle",
        "category": "game-bgm",
        "creation_mode": "vocal",
        "form_method": "organic-arc",
        "loop_mode": False,
        "icon": "flower",
        "ensemble_id": "guofeng-folk-ensemble",
        "mode_flavor": "chinese-shang",
        "motif": {
            "en": "lyrical pentatonic call-and-response phrasing",
            "zh-CN": "五声音阶抒情问答式乐句",
        },
        "name": {
            "zh-CN": "惊鸿戏腔 · 东方奇幻戏曲人声战",
            "en": "Operatic Blade · Guofeng Vocal Battle (ZH)",
        },
        "summary": {
            "zh-CN": "134 BPM 东方奇幻戏腔与民乐女高音高燃战斗曲（95s 中文人声）：中国商调式五声、东方戏腔女声、琵琶轮指、清亮竹笛、二胡与疾走战鼓。",
            "en": "134 BPM Eastern fantasy operatic and folk soprano battle vocal theme (95s ZH vocal) in D minor Chinese Shang mode with pipa tremolo, dizi flute, erhu, yangqin, and driving Chinese war drums.",
        },
        "accent": "#dc2626",
        "style": {
            "zh-CN": "高燃瑰丽的东方奇幻戏腔民乐女高音与武侠战阵国风人声配乐",
            "en": "Heroic ornate Eastern fantasy Chinese operatic and folk soprano vocal battle soundtrack",
        },
        "instruments": {
            "lead": [
                "expressive Chinese operatic & folk soprano vocal",
                "Chinese pipa rapid tremolo lead",
                "bamboo dizi flute",
                "lyrical erhu strings",
            ],
            "harmony": [
                "fierce spiccato orchestral strings ostinato",
                "bright hammered Chinese yangqin dulcimer",
            ],
            "bass": ["resonant low Chinese gehu & ruan bass"],
            "rhythm": [
                "tight Chinese battle drums",
                "thunderous Chinese tanggu war drums & bronze gong",
            ],
            "texture": ["subtle wind-chime ripples"],
        },
        "emotion": {
            "zh-CN": "凌厉、瑰丽、侠骨丹心与东方神话高腔破阵气势",
            "en": "heroic, ornate, fierce, poetic, and soaring Eastern mythological battle grandeur",
        },
        "dynamic_arc": {
            "zh-CN": "琵琶急扫与清亮竹笛引出武侠战势，东方戏腔女高音清冽破阵入歌，副歌二胡弦乐与重战鼓齐鸣托起高腔华彩，桥段冷冽蓄势后全编制凌云收刀",
            "en": "fierce pipa tremolo and bamboo dizi intro, expressive Chinese operatic vocal verse over tight battle drums, soaring high-register chorus with erhu, spiccato strings and war drums, tense standoff bridge, and triumphant finale",
        },
        "atmosphere": {
            "zh-CN": "云海悬崖绘屏戏台与烈风猎猎的东方战旗",
            "en": "mist-crowned cliffside painted-screen pavilion amid crimson war banners",
        },
        "mixing_post": [
            "upfront dry punchy vocal studio mix",
            "crisp punchy modern transient snap",
            "wide cinematic stereo panorama",
        ],
        "instrumental": False,
        "vocal_style": {
            "zh-CN": "高亢凌厉的东方戏腔与清澈民乐女高音，融合戏曲滑音润腔与武侠史诗爆发力",
            "en": "expressive Chinese operatic and traditional folk soprano vocal with ornate melodic slides, crisp diction, and heroic dramatic power",
        },
        "language": "zh",
        "bpm": 134,
        "keyscale": "D minor",
        "timesignature": 4,
        "duration": 95,
        "abc": False,
        "loop_penalty": 1.20,
        "seed": 8316,
        "sections": [
            {"tag": "Intro", "cue": "rapid Chinese pipa tremolo, soaring bamboo dizi flute, and sharp bronze gong opening", "lyrics": ""},
            {
                "tag": "Verse 1",
                "cue": "expressive Chinese operatic and folk soprano vocal over crisp yangqin and tight battle drums",
                "lyrics": (
                    "红妆挽剑踏云霄\n"
                    "千峰残雪映战袍\n"
                    "琵琶急雨惊寒月\n"
                    "一曲清歌破暗潮"
                ),
            },
            {
                "tag": "Chorus 1",
                "cue": "soaring high Chinese operatic vocal peak with lyrical erhu, fierce spiccato strings, and tanggu war drums",
                "lyrics": (
                    "惊鸿照影斩苍冥\n"
                    "长风万里定乾坤\n"
                    "剑气纵横山河动\n"
                    "孤心不灭映丹青"
                ),
            },
            {
                "tag": "Bridge",
                "cue": "tense half-time pipa and erhu standoff building with accelerating war-drum rolls",
                "lyrics": (
                    "霜华满袖意未休\n"
                    "战鼓催星破九州\n"
                    "再起高腔凌云去"
                ),
            },
            {
                "tag": "Final Chorus",
                "cue": "explosive full Eastern folk-orchestra climax lifting ornate soprano vocal and bamboo flute unison",
                "lyrics": (
                    "惊鸿照影斩苍冥\n"
                    "长风万里定乾坤\n"
                    "剑气纵横山河动\n"
                    "孤心不灭映丹青"
                ),
            },
            {"tag": "Outro", "cue": "decisive Chinese war-drum slam and lingering bronze gong decay", "lyrics": ""},
        ],
        "expected_profile": {"energy": "high", "percussive": True, "stereo_wide": True, "vocal": True},
    },
]


def apply_v83_ost_catalog_upgrades(
    palettes: dict[str, Any],
    presets: list[dict[str, Any]],
    preset_by_id: dict[str, dict[str, Any]],
) -> None:
    """Merge V8.3 Game OST modes, 7 vocal blocks, 6 timbre/acoustics blocks, motifs, atmospheres & 16 presets (64–79)."""
    existing_modes = {str(m.get("id") or "").lower() for m in palettes.get("mode_flavors") or []}
    for mf in V83_OST_MODES:
        if mf["id"].lower() not in existing_modes:
            palettes["mode_flavors"].append(dict(mf))
            existing_modes.add(mf["id"].lower())

    for role, items in V83_OST_INSTRUMENTS.items():
        target = palettes["instruments"][role]
        existing = {it["en"].lower() for it in target}
        for it in items:
            if it["en"].lower() not in existing:
                target.append(dict(it))
                existing.add(it["en"].lower())

    for key, extra_list in (
        ("motifs", V83_OST_MOTIFS),
        ("atmospheres", V83_OST_ATMOSPHERES),
        ("mixing_post", V83_OST_MIXING),
    ):
        target = palettes[key]
        existing = {it["en"].lower() for it in target}
        for it in extra_list:
            if it["en"].lower() not in existing:
                target.append(dict(it))
                existing.add(it["en"].lower())

    for p in V83_OST_PRESETS:
        if p["id"] not in preset_by_id:
            presets.append(p)
            preset_by_id[p["id"]] = p
