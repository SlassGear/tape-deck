# 09 · 游戏原声（Game OST）与游戏人声配乐音乐学及 AI 提示词逆向指南

> 本文档面向 **Tape Deck V8**（基于本地 `ACE-Music/ACE-Music-V1-Flash` 引擎），从**游戏音乐学（Ludomusicology）**、**和声与配器法**及**混音空间声学**出发，系统拆解：为什么默认 AI 提示词总把游戏音乐做成「好莱坞大片预告片配乐」，如何通过**反影视化提示词卫生（Anti-Cinematic Prompt Hygiene）**与**可组合模块化原则**还原地道 JRPG / 任天堂 / 独立战术 / 复古芯片听感，建立覆盖 6 大支系的**游戏人声 OST 分类体系**，并给出 **16 套精选游戏配乐原型**的精确 BPM、调式公式、核心编制、混音空间与循环/大曲式工程规范。

---

## 一、为什么 AI 游戏配乐总像好莱坞电影原声，而非地道 JRPG / 游戏 BGM？

当用户在 AI 音频模型中输入笼统的 `"epic fantasy RPG game music, orchestral battle"` 时，扩散模型与语言模型的统计先验会立刻向**现代好莱坞动作片 / 预告片配乐（Trailer & Hybrid Orchestral Film Score）**坍缩——充斥着超低频轰鸣（Sub-Boom）、铜管重击（Braams）、厚重连奏弦乐音墙与漫长的大教堂混响尾音。

然而从游戏音乐学视角看，**传统 JRPG / 任天堂 / 独立游戏 BGM** 与 **现代好莱坞电影配乐** 在底层作曲逻辑上存在 **5 大结构性分野**：

### 1. 五大核心音乐学差异对比

| 维度 | 地道 JRPG / 经典游戏 BGM | 现代好莱坞电影 / 预告片原声 | 对 AI 音频模型的听感影响 |
| --- | --- | --- | --- |
| **① 旋律地位**<br>Melody-First vs Texture | **主旋律绝对优先（Melody-First）**：高度可哼唱的动机（Leitmotif）、清晰乐句呼吸与双声部对位（Counterpoint），即使脱离画面也能独立成立 | **音响织体与固定音型优先（Texture & Ostinato-Driven）**：依靠 16 分音符弦乐短促齐奏（Spiccato Ostinato）与铺底和声营造紧张感，避免抢夺电影对白注意力 | 缺少明确的 Lead 乐器与可歌唱旋律指示时，AI 会自动生成“只有节奏铺底、没有主题记忆点”的配乐床 |
| **② 和声语汇**<br>Royal Road vs Pedal/Braams | **王道进行（`IV–V–iii–vi` / `IVmaj7–V7–iii7–vi7`）**、大七/九和弦、关系大小调高频滑移与**调式借用（Modal Interchange）**，以伪终止（Deceptive Cadence）制造“既昂扬又物哀”的前进感 | **小调持续低音（Minor Pedal Point）**、四度/五度空洞和弦堆叠、半音滑移与低音铜管齐奏重击（**Trailer Braams**），强调瞬时压迫感 | 泛用 `epic / dark cinematic` 会把和声压扁成单一小调主持续音，抹杀 JRPG 标志性的情绪起伏与甜酸张力 |
| **③ 低音声部**<br>Active Bass vs Sub Anchor | **活跃旋律性贝斯线（Active Melodic Bassline）**：电贝斯/三角波/大提琴以 8 分或 16 分音符切分走句，与主旋律形成卡农或反向对位 | **静态超低频锚点（Sub-Bass Anchor）**：长音低音提琴、合成器 Sub-Drone 与超低频大鼓长尾音牢牢钉死根音 | 好莱坞超低频会吞噬 `60–250 Hz` 律动空间，让快节奏战斗失去轻盈弹跳感与推力 |
| **④ 配器与声场**<br>Chamber/Hybrid vs Wall of Sound | **室内乐透明度（Chamber Transparency）与跨界混搭**：摇滚电吉他×独奏小提琴、手风琴/竖琴/长笛/羽管键琴、大乐队铜管、硬件芯片，各声部频谱留白清晰 | **音墙式大教堂湿混响（Wall-of-Sound Wet Cathedral）**：百人管弦满编全频段填充 + 3–5 秒大厅湿混响 + 巨型混合打击乐（Taiko + Cinematic Booms） | 混响过湿会糊掉快板 16 分音符瞬态与旋律咬字，使 140–170 BPM 的游戏战斗听起来拖泥带水 |
| **⑤ 曲式与时间性**<br>Cyclical Loop vs Linear Sync | **循环耐听性与“乐空停滞”（Cyclical Loopability & *Musicospatial Stasis*）**：通过回避过早强解决回主和弦 `I`（如王道进行落于 `vi` 再回 `IV`）实现无疲劳无限循环，并在进入/退出时通过清晰裂口与凯旋号角收束 | **线性画面剪辑同步（Linear Cut Sync）**：严格服务于单一线性时间轴的 Hit-Points（起承转合、巨型 Riser 爬升、戛然而止的骤停与轰鸣） | 电影式 Riser→Impact→Fade-Out 在游戏循环场景中极易造成听觉疲劳，且截断感强烈 |

---

### 2. 反影视化提示词卫生表（Anti-Cinematic Prompt Hygiene）

在撰写 JRPG、任天堂、战术独立游戏或 8-bit 提示词时，以下左侧词汇会强烈触发 AI 模型的“好莱坞预告片先验”。应使用右侧精确的音乐学与混音替代词：

| 高危好莱坞诱发词（避免滥用） | 触发的模型声学副作用 | 推荐 JRPG / Game OST 精准替代词 |
| --- | --- | --- |
| `cinematic` / `movie score` / `blockbuster` | 自动叠加超宽大厅混响、低频轰鸣与铺底弦乐墙，稀释主旋律 | `transparent chamber clarity`, `melody-forward JRPG arrangement`, `distinct contrapuntal voices` |
| `epic trailer` / `hybrid orchestral` | 引入 Trailer Braams、巨型合成器冲击波与三幕式拖沓铺垫 | `heroic soaring lead melody`, `classic Japanese RPG orchestral-rock hybrid`, `tight energetic phrasing` |
| `sub-boom risers` / `massive impact hits` | 插入 4–8 秒长尾白噪爬升与 35 Hz 低频炸弹，破坏循环稳态 | `crisp drum fill pickup`, `snappy snare roll transition`, `clean bar-boundary turnaround` |
| `cavernous hall reverb` / `huge cathedral space` | 抹平八分/十六分音符瞬态颗粒度，低中频严重遮蔽发浑 | `close-mic dry studio room`, `intimate wood-room acoustics`, `short natural plate reverb` |
| `wall of sound` / `massive orchestral swell` | `250–800 Hz` 中低频满载堆叠，主奏乐器被淹没 | `breathable sparse arrangement`, `clear frequency separation`, `chamber strings with solo lead` |
| `brass stabs` / `low brass braams` | 产生《盗梦空间》式压迫性低音号角长音，摧毁轻快或悲壮旋律感 | `agile French horn counter-melody`, `punchy jazz-fusion horn section`, `lyrical violin and guitar twin-lead` |
| `dark minor drone` / `ominous tension bed` | 整首锁死在单音持续低音上，丧失和声推进与记忆点 | `bittersweet IV-V-iii-vi royal-road progression`, `active melodic 8th-note electric bass`, `modal Dorian harmonic movement` |
| `thunderous war drums` / `booming taiko` | 超低频尾音过长，掩盖贝斯律动线 | `tight dry punchy rhythm section`, `crisp acoustic drum kit with agile hi-hat`, `taut frame-drum pulse` |

---

### 3. 核心架构原则：可组合模块化（Composability Principle），而非“一刀切禁词”

> **电影化声场 / 大教堂混响（Cathedral Reverb）并非全局禁用项！**
> 真正的专业工作流是**按题材挂载可组合空间积木（Selectable Modular Blocks）**：
> - **应主动挂载「宏大教堂 / 空灵废土湿混响积木」的场景**：**暗黑哥特 / 魂系拉丁安魂曲（Soulsborne / Bloodborne Requiem）** 与 **尼尔废土人声哀歌（NieR Wasteland Vocalise）**——前者依赖宏大石拱穹顶混响托举 SATB 拉丁合唱团的神圣压迫感，后者依赖空旷回声凸显废墟孤独感。
> - **应严格锁死「干声 / 室内乐透明积木」的场景**：**JRPG 王道冒险**、**任天堂大乐队爵士融合**、**独立战术（Into the Breach）**、**8-bit 硬件芯片（KAGE）**、**酸爵士人声（Persona 5）** 与 **近麦民谣哀歌（Hades / Transistor）**。

在 Tape Deck 引擎中，这套隔离机制直接落地为：
1. **声道职责隔离**：Lead / Harmony / Bass / Rhythm / Texture 严格对应 5 频段分工（详见 [`02_MUSIC_THEORY_AND_ARRANGEMENT.md`](02_MUSIC_THEORY_AND_ARRANGEMENT.md)）。
2. **硬锚点与乐谱控制**：主旋律优先的 JRPG / 巴洛克 / 芯片风格开启 **`abc=True`**；对纯硬件 8-bit 音色额外启用 **`lock_plan_caption=True`**（避免 LM Stage 1a 将脉冲波/三角波改写为原声弦乐）。

---

## 二、游戏人声 OST 分类体系（4 大核心轨道 + 斯拉夫白嗓 + 东方戏曲民谣）

与流行歌曲“人声绝对居中、歌词叙事优先”不同，游戏配乐中的人声高度服务于**游玩时的认知负荷管理（Cognitive Load Management）**与**世界观声学锚定**。现代游戏人声 OST 可划分为 **6 大清晰谱系**：

| 轨道编号 | 人声流派谱系 | 代表作品与作曲家/歌者 | 声学与唱法特征 | 混音空间与人声定位 | 游戏设计心理学功能 |
| :---: | --- | --- | --- | --- | --- |
| **Track ①** | **空灵人造语 / 无词练声曲**<br>*Ethereal Conlang / Wordless Vocalise* | *NieR: Replicant / Automata*（冈部启一 × Emi Evans）、*Hollow Knight*（Christopher Larkin）、*Ori*（Gareth Coker） | 气声、头腔共鸣、无锐利辅音爆破；*NieR* 采用混合日/英/法/意/苏格兰盖尔语漂变音素的 **Chaos Language（混沌语）**；*Hollow Knight / Ori* 采用女高音/童声纯元音 `ah / oo` Vocalise | **中远距宽场混响**（Ethereal Hall / Shimmering Tail），人声作为“室内乐领奏乐器”融入弦乐与竖琴织体 | 规避可识别母语语义干扰玩家阅读与探索，绕过理性解码，直击纯粹的悲怆、沧桑与跨时代疏离感 |
| **Track ②** | **宗教礼拜 / 歌剧拉丁合唱团**<br>*Liturgical / Operatic Latin Choir* | *Bloodborne* / *Dark Souls III* / *Elden Ring*（北村友香、斋藤司、Ryan Amon）、*Final Fantasy* 终战 | 大编制 SATB（女高/女低/男高/男低）美声合唱，强弱剧烈对比（`pp` 阴森耳语 → `fff` 命运宣判），采用严谨拉丁语韵律文本与复调对位 | **大教堂石厅混响（Cathedral Reverb）**，人声与铜管齐鸣构成垂直立体声高墙，允许宏大尾音衰减 | 将 Boss 拔升至“堕落神明 / 悲剧圣徒”的仪式高度，强化宗教敬畏与不可逃避的宿命压迫 |
| **Track ③** | **贴耳干声风格化人声燃曲**<br>*Upfront Dry Stylized Vocal Anthem* | *Persona 5*（目黑将司 × Lyn Inaizumi 酸爵士灵魂女声）、*明日方舟 / 绝区零 / 异度神剑 / 鬼泣* | 强胸声、爆发力 Belting、灵魂乐装饰音或摇滚撕裂/说唱切分；日本 RPG 刻意选用英文歌词（English-as-Instrument） | **极近距干声 / 短板式混响（Upfront Dry / Short Plate）**，强压缩贴脸，配合干脆利落的节奏组与侧链律动 | 既拉满时尚/燃感，又通过紧凑干声切分与战斗 UI 高度契合 |
| **Track ④** | **近麦私密叙事哀歌**<br>*Intimate Close-Mic Narrative Lament* | *Hades*、*Transistor*、*Bastion*（Darren Korb × Ashley Barrett） | 居家/小棚近距离麦克风拾音，清晰保留换气声、唇齿细节与温暖中低音区女中音（Alto/Mezzo）轻声吟唱 | **极小房间近场干声（Intimate Close-Mic Dry）**，低频微暖，周围仅环绕尼龙吉他、布祖基琴或细碎电子脉冲 | 营造“歌者就在耳畔轻声诉说”的戏剧独白感，与激烈动作战斗形成极致情感反差 |
| **Track ⑤** | **原始斯拉夫白嗓异教民谣**<br>*Primal Slavic White-Voice (Biały Głos)* | *The Witcher 3: Wild Hunt*（Marcin Przybyłowicz、Mikołaj Stroiński × Percival） | **白嗓（White Voice / *Biały Śpiew*）**：完全打开喉腔、**零美声颤音**、高位置胸咽混合共鸣，介于歌唱与旷野呐喊之间 | **自然中干原木/荒野短反射**，与萨兹琴、胡迪古迪、框架战鼓近距碰撞，保留原始泛音毛刺 | 彻底打破西欧奇幻交响陈词滥调，以东欧乡野祭祀与猎魔人的野性原始张力定义斯拉夫奇幻 |
| **Track ⑥** | **东方奇幻戏曲与地域民谣人声**<br>*Eastern Fantasy Operatic & Folk Vocal* | *原神*《神女劈观》、*黑神话：悟空*（陕北说书/西北原生态唱腔） | 中国传统戏曲尖团字咬字、滑音润腔与假声高腔；或西北说书的沙哑呐喊、板腔体叙事韵白与三弦紧拉慢唱 | **戏曲主唱高亮前置 + 民乐独奏清晰分轨 + 交响/摇滚稳固托底** | 以千年地域非遗声腔重构东方神话史诗，取代泛化“伪东方”配乐 |

---

## 三、16 大精选游戏 OST 原型深度音乐学与参数规范（`64`–`79`）

> 兼容 `keyscale` 硬锚点原则沿用 [`07_WORLD_FOLK_AND_NONSTANDARD_SCALES.md`](07_WORLD_FOLK_AND_NONSTANDARD_SCALES.md)：非标调式通过**零冲突兼容主调锚点 + 提示词调式公式 + `abc=True`** 三重锁定。

| Preset # | 游戏 OST 原型 | 推荐 BPM | 拍号 | 锚点 `keyscale` | 调式 / 音阶核心公式 | 混音空间类型 | 定位与推荐时长 |
| :-: | --- | :---: | :---: | :---: | --- | --- | :---: |
| **64** | **JRPG 王道进行大地图 / 城镇** | `112` | `4/4` | `G major` | Ionian + **王道进行 `IV–V–iii–vi`** + `Maj7/9` | 透明室内乐自然木厅 | 循环 BGM（`60s`） |
| **65** | **Falcom jdk 小提琴×吉他战斗** | `156` | `4/4` | `D major` | **王道进行 `IV–V–iii–vi`** / 关系小调交替 | 紧致摇滚棚 + 前置双主奏 | 高燃循环战斗（`60s`） |
| **66** | **下村阳子式巴洛克钢琴决斗** | `142` | `4/4` | `D minor` | Harmonic Minor (`1-2-♭3-4-5-♭6-7`) + 对位 | 清晰音乐厅钢琴前置 | 宿命决斗大曲式（`90s`） |
| **67** | **空洞骑士 / 奥日 银河城室内乐** | `88` | `3/4` | `A minor` | Aeolian / Dorian 交替 + 悬留挂留音 | 透明空灵室内乐轻长尾 | 循环探索 BGM（`60s`） |
| **68** | **马力欧卡丁车大乐队爵士融合** | `136` | `4/4` | `F major` | Mixolydian / `ii7–V7♯9–I6/9` | 干脆现场录音棚（零泥泞） | 循环竞速 BGM（`55s`） |
| **69** | ***Bloodstained* 巴洛克哥特古堡** | `132` | `4/4` | `D minor` | Harmonic Minor + 巴洛克下行走句低音 | 古堡石室清晰羽管键琴混响 | 循环古堡探索（`65s`） |
| **70** | ***KAGE（赤影战士）* 1990 红白机 D 多利亚忍者芯片** | `156` | `4/4` | `D minor` | **Dorian + `C♯` 和声导音 (`Dm-C-Bb-A7`)** | **纯干单声道聚焦 2A03 直出（锁词，`p=1.20`）** | 循环动作关卡（`55s`） |
| **71** | ***Into the Breach* 幽闭战术大提琴** | `98` | `4/4` | `C minor` | Aeolian + Phrygian `♭2` 紧绷半音 | **极干近麦幽闭暗房** | 循环战术思考（`60s`） |
| **72** | ***Katana ZERO* 重侧链暗黑合成波** | `122` | `4/4` | `F minor` | Dorian / Aeolian + 模拟滤波器扫频 | 重侧链泵感 + 门控混响 | 心流暗黑电子（`60s`） |
| **73** | ***The Witcher 3* 斯拉夫白嗓战斗** | `128` | `4/4` | `E minor` | **乌克兰多利亚 `1-2-♭3-♯4-5-6-♭7`** | 粗砺荒野中干声场（锁词，零美声） | 原始异教声乐战（`60s`） |
| **74** | ***NieR* 人造语废土空灵人声** | `96` | `4/4` | `A minor` | Aeolian + 关系大调瞬时转调 | **废墟宽场空灵湿混响** | 叙事空灵声乐（`90s`） |
| **75** | ***Persona 5* 干声酸爵士女声** | `118` | `4/4` | `F minor` | Dorian (`1-2-♭3-4-5-6-♭7`) + `m9 / 13` | **极近距干声贴脸 + 紧致棚** | 都会时尚战歌（`95s`） |
| **76** | ***Soulsborne* 3/4 拉丁合唱 Boss** | `126` | `3/4` | `D minor` | Harmonic Minor + 减七/增三和弦不协和 | **大教堂宏大湿混响** | 两阶段 Boss 圣咏（`95s`） |
| **77** | ***Hades / Transistor* 近麦民谣哀歌** | `84` | `4/4` | `E minor` | Aeolian / Dorian 吉他分解织体 | **居家小棚近麦私密干声** | 叙事人声哀歌（`90s`） |
| **78** | **现代 ACG 摇滚-电子人声燃曲** | `144` | `4/4` | `F# minor` | Aeolian + 副歌大调王道抬升 | 现代干脆高密度压缩 + 强侧链 | 完整人声燃曲（`95s`） |
| **79** | **东方奇幻戏曲 / 民谣人声战斗** | `134` | `4/4` | `D minor` | **中国商调式五声** + 戏曲偏音滑腔 | 戏曲主唱高亮前置 + 民乐分轨 | 东方幻想声乐战（`95s`） |

### 实测工程发现（RTX 4070 SUPER 消融与锁词契约）

在 RTX 4070 SUPER（`ACE-Music-V1-Flash` / `acemusic v0.4.1`）全量实测 16 套 V8.3 游戏 OST 预设（`64`–`79`，`16/16` PASS，均分 `94.42`，`0` issues）过程中，我们通过对照消融验证了两条关键提示词工程纪律：

1. **原声民谣严禁“否定式提及电子词” + `lock_plan_caption=True`（`73-witcher-slavic-white-voice`）**：
   - 当原声斯拉夫白嗓民谣提示词中出现否定式写法（如 `"no electronic synths"`）且未锁定 `plan_caption` 时，LM 规划阶段容易受关键词触发反向漂移，幻觉出 EDM / Hardstyle 编曲，导致实测 PANNs 声乐得分仅 **`0.131`**、ONNX 流派误漂移至 `['electronic', 'techno', 'house']`。
   - **修复方案**：改为纯正向原声描写（完全移除 `"electronic synths"` 等否定提及）并启用 **`lock_plan_caption=True`** 锁死原声民谣规划文本后，PANNs 声乐得分大幅跃升至 **`0.496`**（`0.131 → 0.496`），ONNX 流派彻底净化为纯 **`['asian', 'folk']`**，实测 QA 达 **`94.6 (A)`**。
2. **纯硬件 8-bit 芯片锁词 + 剔除现代电子诱发词（`70-kage-cyber-ninja-8bit`）**：
   - 仅启用 `lock_plan_caption=True` 仍不足以防范现代电子词污染；V8.4 实证表明，在 1990 硬件芯片提示词中彻底移除 `cyber-ninja / neon / duty-cycle sweeps` 并改用 `D minor / Dorian`、`156 BPM` 与 `loop_penalty=1.20` 后，方可彻底根治 ABC 主旋律单音塌缩与超低频 `dubstep` 漂移（详见下方 V8.4 实证专题）。

### V8.4 实证专题：1990 FC《赤影战士 / KAGE》9 曲原声逆向、抛物线 12-TET 色度图与闭环 QA 重制

为解决复古 8-bit 预设“分数虚高但听感偏现代重低音”的痛点，我们在 V8.4 对 1990 年 Famicom 原版《赤影战士 / *Shadow of the Ninja (KAGE)*》（水谷郁 / Natsume）**9 首真实 2A03 原声音轨**（Tracks 1, 3, 4, 5, 6, 7, 8, 11, 12）进行了全量逆向剖析，并同步升级了逆向引擎与单曲 QA 闭环：

1. **抛物线峰值插值 12-TET 色度图（消除 Hann 窗旁瓣半音泄漏）**：
   - 传统短时 FFT 直接把能量按频点累加到 12 音级时，Hann 窗主瓣肩部与旁瓣会向相邻半音泄漏，导致方波/三角波强谐波芯片音轨频繁误判调性。V8.4 改为局部谱峰 **抛物线峰值插值（Parabolic Peak Interpolation）12-TET 色度图** + **19 调式全量拟合器**（`analyze_modal_scale_profile`），直接推动 Rule 8 13 首音乐基准的精准定调率从 **`6/13` 跃升至 `9/13`**（强制 CPU ONNX 均分 **`97.06 / 100 S`**，`min=81.3`，`fp=1`；显式 `--allow-fallback` **`80.58`**）。
2. **1990 原版 FC 2A03 实测声学与调式 DNA（9 曲实测均值）**：
   - **空间与三频分布**：9 首原版音轨全部为真单声道硬件（`stereo_width = 0.0`），平均三频能量比为 **`L/M/H = 55.9% / 39.4% / 4.7%`**（代表曲 Track 4 为 **`55.6% / 39.4% / 5.0%`**，Track 1 为 `46.6% / 47.8% / 5.6%`），核心特征是 **Lead-Forward（中频主旋律脉冲波清晰突出、无现代超低频臃肿）**。
   - **两大标志调式谱系**：Stage 1 等高速动作关集中于 **`D Dorian` + `C♯` 和声导音（`Dm-C-Bb-A7`）**（Tracks 1/3/5/12，7 音入调率 `74.3%–79.5%`）；暗夜潜行与 Boss 战则集中于 **`E Phrygian` + 日本平调子 `♭2 / ♭6` 半音张力**（Tracks 4/6/8，7 音入调率 `74.1%–79.6%`）。
3. **旧版 `#70` 翻车根因与 V8.4 闭环 QA 精准拦截**：
   - 旧版 `#70`（`E minor`、`154 BPM`、`loop_penalty=1.05`）虽然锁定了 `plan_caption`，但提示词混入了 **`cyber-ninja / neon / duty-cycle sweeps`** 等现代电子诱发词，叠加过低的 `loop_penalty=1.05`，导致生成成品出现双重退化：① **ABC 主旋律塌缩**（284 个音符仅剩 **3 个音级**、连续同音重复率高达 **94%**）；② **超低频臃肿与流派漂移**（单曲 QA `low=71.5% / mid=22.1%`，逆向 `low=79.2% / mid=17.6%`，ONNX 检出 **`dubstep`**）。
   - 旧版 QA 因 `lock_plan_caption=True` 存在文本自评漏洞误给 `95.6 (S)`。V8.4 引入 **ABC 旋律健康度检测（`analyze_abc_melody_health`）+ 流派感知频段低频臃肿守卫 + ONNX 音频实听审计** 后，第一时间将旧版 `#70` 精准拦回 **`79.1 (C · FAIL)`**，且对其余 15 首干净 V8.3 OST 保持 **`0/15` 误报**；同时静态 Lint 新增原声否定词陷阱与复古硬件现代词污染警告。
4. **V8.4 K1 / K2 / K3 真调式重制对比（RTX 4070 SUPER 实测）**：

| 方案 | 调式 / BPM / 关键参数 | 立体声宽 `W` | 逆向 `L / M / H` | ABC 旋律健康度 | ONNX 实听流派 | V8.4 闭环 QA |
| --- | --- | ---: | --- | --- | --- | ---: |
| 旧版 `#70`（对照基线） | E minor (`aeolian`) / 154 / `p=1.05`（含现代词污染） | `0.0829` | `79.2 / 17.6 / 3.2%` *(sub-heavy)* | **塌缩**：`3` 音级 / `94%` 重复（`284` 音） | `electronic, dubstep, video-game` | **79.1 (C · FAIL)** |
| **新版 `#70`（`K1-Pure2A03`）** | **D minor (`dorian`) / 156 / `p=1.20` · 锁词 · `seed=19904`** | **`0.0666`** | **`43.1 / 49.2 / 7.6%`** *(lead-forward)* | **`8` 音级 / `6.6%` 重复**（`213` 音） | **`electronic, video-game, soundtrack, techno`** | **95.6 (S · PASS)** |
| **`K2`（Boss 忍术战）** | E minor (`phrygian` + 平调子) / 150 / `p=1.20` · 锁词 | `0.1092` | **`54.5 / 42.6 / 2.9%`** *(贴合 1990 Track 4)* | `8` 音级 / `53.7%` 重复（`230` 音） | **TOP-1 `video-game`**, `soundtrack, electronic` | **95.6 (S · PASS)** |
| **`K3`（HD 微立体声版）** | D minor (`dorian`) / 156 / `p=1.22` · 非锁词（`dOV6OLdp0m0` 听感） | `0.1523` | `34.2 / 57.0 / 8.8%` *(lead-forward)* | **`7` 音级 / `6.1%` 重复**（`230` 音） | `metal, electronic, video-game` | **95.0 (S · PASS)** |

---

## 四、权威参考来源与引用索引（Verified Canonical Sources）

| ID | 权威来源与作者 | 规范链接 | 核心佐证事实 |
| --- | --- | --- | --- |
| `mto-medina-gray` | **Elizabeth Medina-Gray (2019), *Music Theory Online* (Vol. 25, No. 3)** — *"Analyzing Modular Smoothness in Video Game Music"* | https://www.mtosmt.org/issues/mto.19.25.3/mto.19.25.3.medina.gray.html | 游戏模块化循环音乐“平滑衔接（Smoothness）与断裂（Disjunction）”的形式分析框架 |
| `ucpress-jsmg` | **University of California Press — *Journal of Sound and Music in Games* (JSMG)** | https://online.ucpress.edu/jsmg | 刊载 JRPG 战斗循环“乐空停滞（Musicospatial Stasis）”与日本游戏音乐折衷融合的同行评审论文 |
| `gdc-witcher3` | **GDC Vault (2016) — Marcin Przybyłowicz & Mikołaj Stroiński** — *"Slavic Adaptation of Music in 'The Witcher 3: Wild Hunt'"* | https://gdcvault.com/play/1024353/Slavic-Adaptation-of-Music-in | 《巫师 3》与波兰民谣乐队 Percival 合作引入斯拉夫白嗓与“美丽的粗粝感” |
| `gdc-bloodborne` | **GDC Vault (2016) — Peter Scaturro, Jim Fowler & Penka Kouneva** — *"The Gothic Horror Music of 'Bloodborne'"* | https://gdcvault.com/play/1024419/The-Gothic-Horror-Music-of | 《血源诅咒》维多利亚哥特大编制弦乐、不协和和声与宏大拉丁合唱团制作复盘 |
| `psblog-nier` | **PlayStation.Blog (2021) — Keiichi Okabe Official Interview** — *"Revisiting NieR Replicant’s ethereal soundtrack 11 years on"* | https://blog.playstation.com/2021/02/18/revisiting-nier-replicants-ethereal-soundtrack-11-years-on/ | 冈部启一阐述《尼尔》空灵人声美学与 Emi Evans 混沌语（Chaos Language）如何充当乐器音色 |
| `psblog-transistor` | **PlayStation.Blog (2014) — Darren Korb Official Post** — *"Behind the Music and Sounds of Transistor"* | https://blog.playstation.com/2014/05/23/behind-the-music-and-sounds-of-transistor/ | Darren Korb 拆解居家近麦录制 Ashley Barrett 人声与“旧世界电子后摇”（*Transistor / Hades* 谱系） |
| `psblog-bloodborne` | **PlayStation.Blog (2015) — Official Feature** — *"The Story Behind Bloodborne’s Haunting Soundtrack"* | https://blog.playstation.com/2015/05/18/the-story-behind-bloodbornes-haunting-soundtrack/ | 北村友香、斋藤司与伦敦 Metro Voices 合唱团打造魂系拉丁声乐与悲剧华尔兹 Boss 配乐幕后 |
| `pcgamer-itb` | **PC Gamer (2018) — Ben Prunty Official Post-Mortem** — *"How I made Into the Breach's soundtrack"* | https://www.pcgamer.com/how-i-made-into-the-breachs-soundtrack/ | Ben Prunty 亲述如何回避好莱坞太空交响陈词，改以紧绷独奏大提琴与战术静默塑造绝望感 |
| `wiki-royal-road` | **Wikipedia Music Theory Reference — IV–V–iii–vi Progression (*Ōdō Shinkō*)** | https://en.wikipedia.org/wiki/IV%E2%80%93V%E2%80%93iii%E2%80%93vi_progression | 王道进行（`IV–V–iii–vi` / `IVmaj7–V7–iii7–vi7`）的伪终止循环机理与标准乐理定义 |
| `wiki-white-voice` | **Wikipedia Ethnomusicology Reference — White Voice & Ukrainian Dorian Scale** | https://en.wikipedia.org/wiki/White_voice · https://en.wikipedia.org/wiki/Ukrainian_Dorian_scale | 东欧传统开喉无颤音“白嗓（*Biały Śpiew*）”声学机制与乌克兰多利亚音阶（`1-2-♭3-♯4-5-6-♭7`）定义 |

---

## 五、V8.6 纯 8-bit 硬件波形取证：三域 QA 架构、5 传感器纯芯片门禁与真 5 声道 NES 2A03 合成器

V8.4 虽然修复了旧版 `#70` 的主旋律塌缩与 `dubstep` 漂移，但在 V8.6 深入听感与频谱取证中发现：**即便是锁词的 V8.4/V8.5 8-bit 预设（`70-kage-cyber-ninja-8bit`、`61-8bit-nes-pure-chip`、`63` Game Boy），生成音频仍存在明显的现代底鼓（Kick Drum）超低频渗入与立体声发散**，偏离 1990 年真实 FC 2A03 硬件的纯粹干脆波形。本节记录完整 DSP + ONNX 取证数据、两条纯 8-bit 工程路线（含已落地的**真 5 声道 NES 2A03 硬件波形合成器 `nes_synth.py`**）以及 **V8.6 三域可插拔 QA 架构、5 传感器纯芯片门禁与双层严重度模型**。

### 1. 双重根因定位：提示词诱发词 × 神经声码器物理先验

1. **根因一：V8.4/V8.5 锁词预设残留现代鼓组诱发词**
   - `70-kage-cyber-ninja-8bit`（`default`、`boss-phrygian`、`hd-stereo`）与 `61-8bit-nes-pure-chip` 的编译后提示词仍包含 `DPCM kick`、`snare rolls`、`16th hi-hats`、`rock`、`drum fill` 以及全局制作后缀 **`crisp punchy modern transient snap`**。
   - `ACE-Music-V1-Flash` 并不会将 `"1-bit DPCM"` 原生理解为 NES 硬件低比特混叠采样；相反，**`kick` + `modern transient snap`** 会直接激活模型的现代电子/摇滚底鼓声学先验，向 `35–95 Hz` 倾倒高达真实 2A03 硬件 **6–7×** 的超低频能量。
2. **根因二：神经声码器先验偏移（DSP + ONNX PANNs 实测取证）**
   - 统一采样与分析口径：`sr=22050, n_fft=2048, hop=512`，ONNX 声学分类器 `panns_mnv2.onnx`，将 1990 年真机 NES 2A03《赤影战士 / KAGE》原声与 AI 锁词/立体声成品逐项对照：

| 样本 | 来源 / 模式 | `side/mid` | `20–75 Hz` | `35–95 Hz` | `95–250 Hz` | `kick_spike` | ONNX PANNs 关键标签与备注 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| **`Ref-1990-Stage1`** | 真实 NES 2A03 | **`0.000`** *(严格单声道)* | `2.3%` | `2.8%` | **`58.4%`** *(NES 三角波贝斯)* | `0.126` | `VideoGameMusic=0.477` |
| **`Ref-1990-Boss`** | 真实 NES 2A03 | **`0.000`** *(严格单声道)* | `2.2%` | `3.2%` | **`53.3%`** | `0.119` | `VideoGameMusic=0.600`；另因 1-bit DPCM 节奏型触发 `AcousticDrumKit=0.081, KickDrum=0.078` |
| `K1-Stage1-Lock` | AI 锁词生成 | `0.187` | `3.3%` | `6.8%` *(2.4×)* | `43.9%` | `0.226` *(1.8×)* | `VideoGameMusic=0.097` |
| `K2-Boss-Lock` | AI 锁词生成 | `0.239` | `14.2%` *(6.5×)* | `21.7%` *(6.8×)* | — | `0.238` *(2.0×)* | `AcousticDrumKit=0.052, DrumMachine=0.039, SnareDrum=0.047, KickDrum=0.058` |
| `K3-HD-Stereo` | AI 立体声版 | `0.291` | `9.0%` | `18.1%` | — | `0.402` *(3.2×)* | Top 标签漂移至 `acoustic & electric guitar (0.186)` |
| `61-NES-Pure-Lock` | AI 锁词生成 | `0.138` | `2.5%` | `2.4%` | — | `0.237` *(crest `35.15`)* | `DrumMachine=0.091` |
| `63-GameBoy-Lock` | AI 锁词生成 | `0.093` | `23.3%` | `24.7%` | — | `0.239` | — |

> **关键取证结论**：真实 NES 2A03 的 `Ref-1990-Boss` 也会因 1-bit DPCM 打击乐节奏型触发 `AcousticDrumKit=0.081, KickDrum=0.078`，说明**仅靠 ONNX 音频标签无法区分真实 NES 打击乐与现代超低频底鼓**；必须联合 DSP 频段能量（`20–75 Hz` / `35–95 Hz`）、低频底鼓瞬态尖峰（`kick_spike`）与立体声宽度（`side/mid`）进行交叉裁决。

---

### 2. 通往纯 8-bit 硬件波形的两条互补工程路线（含真 5 声道 NES 2A03 合成器 `src/tape_deck/nes_synth.py`）

| 维度 | 路线 A：ACE-Music 纯化提示词 + `ChiptuneHardwareAnalyzer` 门禁 | 路线 B：真 5 声道 NES 2A03 硬件波形直出（`src/tape_deck/nes_synth.py`） |
| --- | --- | --- |
| **核心链路** | 生成前静态 Prompt Lint 净化提示词 → `ACE-Music-V1-Flash` 神经渲染 → 5 传感器纯芯片 QA 门禁/重抽 | `ACE-Music` 仅执行多声部 ABC 作曲（或用户手改 ABC 乐谱）→ 零显存确定性 CPU 硬件波形合成器直出（**55s 曲目 `< 1s`**） |
| **发声 / 声道规格** | 严格纯芯片预设生成前剥离 `kick / snare / hi-hat / rock / DPCM / modern transient snap / reverb`；锁定单声道 NES 2A03 硬件特征，90 Hz 以下零现代超低频、零混响 | 完整模拟真机 5 声道 NES 2A03：<br>1. **`Pulse 1`**：占空比脉冲/方波主旋律与硬件颤音<br>2. **`Pulse 2`**：方波和声 / NES 硬件和弦琶音<br>3. **`4-bit 16-step 量化 Triangle 贝斯`**：锁定地道 **`98–196 Hz`** 音域，精准贴合 1990 原版 NES **`95–250 Hz` 占 `~55–65%`** 能量分布<br>4. **`15-bit LFSR Noise`**：硬件伪随机噪声军鼓、16 分踩镲与金属敲击（Metallic Ticks）<br>5. **`1-bit DMC/DPCM`**：差分调制芯片底鼓（`360→92 Hz`）、芯片军鼓与第 4/8 小节桶鼓过门（Tom Fills） |
| **可切换鼓模式与调用入口** | 通过 `nes-2a03-pure` / `gameboy-dmg-pure` 严格子配置与 `retro-chip-hybrid`（`01`–`04` 默认与 `70@hd-stereo`）分流管控 | 支持 3 档鼓模式一键切换：**`full_5ch_dpcm`**（完整 5 声道含 DPCM 鼓） / **`lfsr_only`**（仅 15-bit LFSR 噪声打击乐） / **`none`**（无鼓纯旋律）；提供 CLI **`tape-deck nes-render`** 与桌面端一键重渲 RPC **`track.renderNesHardware`** |
| **波形纯度与定位** | 显著洁净化 AI 神经渲染输出（约 **85%–92%** 纯度），配合 QA 硬否决门禁重抽过滤渗入样本 | **100.0% 纯 NES 2A03 硬件波形**、确定性可复现，并支持同一份 ABC 乐谱在「AI 神经渲染」与「真 5 声道硬件直出」间的同谱 A/B 对比 |

---

### 3. V8.6 三域可插拔 QA 架构、5 传感器纯芯片门禁与双层严重度模型

旧版单一 `qa.py` 未能拦住现代底鼓渗入并存在两项系统性缺陷：① 将 `drums` 视为 8-bit 预设预期加分项、且用 `stereo_wide=True` 误罚真单声道芯片；② 仅靠 ONNX PANNs 对 8-bit LFSR 噪声军鼓/踩镲存在 **`0.000` 物理盲区**，而 `audio_tagger.py` 又会在无鼓芯片曲上误报 `"crisp 8-bit noise-channel drums"`。为此，V8.6 落地 **共享内核 + 三域可插拔 QA 架构**：

1. **三域分析器解耦（Shared Core + 3 Domain Analyzers）**：
   - **共享内核（`src/tape_deck/qa.py`）**：统一评估容器/响度/削波/动态范围（`audio_fidelity`）、BPM/调性/拍号/时长（`plan_adherence`）、通用 ABC 旋律健康度与 **仅 WARNING 级 ABC 反单调诊断**，输出统一结构：`analyzer_domain`、`total_score`、`grade`、`passed`、`breakdown`、`issues`、`warnings`、`fatal_issues`、`remediations`。
   - **Domain 1 — `StandardMusicAnalyzer`（`analyzer_domain = "standard_music"`）**：保持 ONNX PANNs 正向乐器/人声/流派识别（`0.992 F1`）、三频段频谱画像、自然立体声宽场评估与 ABC 反单调 `WARNING`，常规音乐零回归。
   - **Domain 2 — `ChiptuneHardwareAnalyzer`（`analyzer_domain = "chiptune_hardware"`，`src/tape_deck/qa_chiptune.py`）**：区分**严格纯硬件**（`nes-2a03-pure`、`gameboy-dmg-pure`）与**现代混合芯片**（`retro-chip-hybrid`，对应 `01`–`04` 默认与 `70@hd-stereo`），在严格纯芯片子配置上运行下方 **5 传感器纯芯片门禁**。
   - **Domain 3 — `FilmSfxAnalyzer`（`analyzer_domain = "film_sfx"`）**：维持既有严格隔离（无 BPM / 无调性 / 无 ABC）。

2. **纯芯片 5 传感器物理门禁（4-D DSP 指纹 + 第 5 传感器 LFSR 打击乐 + ONNX 负向守卫）**：

| 传感器 | 检测口径 / 指标 | 严格纯 8-bit 门禁阈值 | 设计意图与实测标定 |
| :---: | --- | --- | --- |
| **①** | **超低频底鼓能量**（DSP 频带占比） | `20–75 Hz <= 5.0%` **且** `35–95 Hz <= 8.0%` | 截断现代电子/摇滚底鼓向超低频倾倒的能量 |
| **②** | **低频底鼓瞬态尖峰**（`35–95 Hz` `kick_spike`） | `<= 0.170` | 精准捕获现代重击底鼓瞬态（如 `61-NES-Pure-Lock` 的 `0.237`），不误伤平滑 NES 三角波贝斯（真机 `0.119–0.126`） |
| **③** | **硬件单声道宽度**（严格 NES 模式 `side/mid`） | `<= 0.050` | 守住真 NES 2A03 单声道声场并**修复旧版 `stereo_wide=True` 误罚单声道芯片的 Bug** |
| **④** | **ONNX 负向现代乐器污染守卫 + 静态 Prompt Lint** | Lint 禁词：`kick / snare / hi-hat / rock / DPCM / modern transient snap / reverb`；后检拦截 ONNX `Electric guitar` / `Acoustic drum kit` / `Drum machine` / `Piano` | 生成前堵死诱发词源头，渲染后协同 DSP 阻断现代吉他、实鼓组、鼓机与钢琴渗入 |
| **⑤** | **LFSR 噪声军鼓 / 踩镲存在性**（`3–10 kHz` `sfm_burst` Wiener 谱平坦度 & `hi_spike`） | 真实 1990 NES：`0.336–0.393`；无鼓（`0-drum`）：`0.047–0.060`；军鼓被埋没/缺失：`< 0.20`（发 `WARNING`） | 同步解决 **ONNX PANNs 对 8-bit LFSR 噪声军鼓/踩镲 `0.000` 漏检** 与 **`audio_tagger.py` 在无鼓芯片曲上误报 `"crisp 8-bit noise-channel drums"`** 的双重盲点 |

3. **双层严重度模型（Two-Tier Severity）与 ABC 反单调 WARNING 规则**：
   - **Hard-Veto Ceiling（硬否决上限，`fatal_issues` 非空）**：**仅**针对真正硬缺陷触发——包括空谱 / 单音 / 柱式单音 chug ABC 塌缩，或严格纯芯片配方上出现严重现代底鼓 / 立体声发散 / 现代乐器渗入 → 强制 **`passed = False`、`total_score <= 79.9`、`grade` 封顶 `C`**。
   - **Advisory Warnings（温和建议警告，`warnings` 非空且 `fatal_issues` 为空）**：涵盖 **ABC 反单调四项诊断**（`single_chord_stasis`、`low_bar_diversity`、`excessive_rest_bars`、`copy_paste_2bar_loop`；有上限透明扣分，豁免 `sfx` 与 `ambient / drone / ritual / skaldic / zen / drumless`，并在 `loop_mode=True` 放宽阈值）以及严格纯芯片缺失 LFSR 军鼓/踩镲提示——仅显示透明扣分与界面琥珀色提醒，**绝不硬阻断**也不强迫用户改谱。

---

### 4. Follow-Up 后续打磨备忘（产品路线决策）

> [!NOTE]
> **① 纯正 8-bit 硬件波形渲染器（`nes_synth.py`）待深度打磨**：
> 当前真 5 通道 NES 2A03 硬件渲染器已跑通 0 显存闭环与 5 传感器纯度基准，但从实际听感来看，**各个配器的声部均衡、波形频率响应、脉冲波占空比包络与硬件滑音/颤音、三角波低音音头、以及 1-bit DPCM / LFSR 鼓组的动态与织体，和真实 1990《赤影战士 (KAGE)》原版实机质感仍有较大差距**。后续专项迭代需重点打磨各通道混音平衡、波形谐波/滤波器建模、鼓型编排细节与多芯片扩展（如 Sunsoft 5B / VRC6 / Game Boy DMG）。
>
> **② 明确保留原生 ACE-Music 引擎 8-bit 路线**：
> ACE-Music 原生生成的 8-bit（例如 `01`–`04` 复古融合预设及 `#70` K1 / K3 / K2 v2 等变体）本身属于引擎擅长的区间，整体音乐性与听感表现良好。产品策略上**长期保留原始原生引擎 8-bit 路线与纯硬件波形路线并存**，不以硬件渲染强行替代原生生成，方便创作者按场景在「原生引擎听感」与「100% 纯硬件可控波形」之间自由选择。
