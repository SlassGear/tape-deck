# 02 · 现代乐理、曲式编排、影视 SFX 与母带质检标准

> 本文档将经典音乐理论、现代 DAW 编曲工程、影视拟音（Foley/SFX）设计与国际广播/流媒体响度及 AI 音频客观评测标准转化为可直接落地的 **Tape Deck 创作与验收规范**。

---

## 一、小节-秒数精确换算与流派曲式时长映射

很多 AI 人声歌曲或乐谱驱动作品出现“唱到一半戛然而止”或“中段拖沓注水”，根源在于**目标时长（`duration`）与乐曲速度（`BPM`）、段落小节数不匹配**。

> **ACE-Music-V1-Flash 源码级三层结构控制真相（`acemusic/lm/contract.py`）**：
> - **纯音乐仅含 `[Stage]` 括号标签（无实词歌词）**：LM 会将整个 `# Lyric` 块折叠为 `[Instrumental]`，宏观段落数与边界由 LM 根据 `caption`、`duration`、`bpm` 自行规划；原始括号标签仅作为 `language: zxx` 传给 DiT 充当局部音色/织体提示。**切勿**在纯音乐标签下填入 `...` 或无意义占位符（会破坏 `dit_language() == "zxx"` 并诱发杂音/人声）。
> - **真正能强约束宏观结构的三大杠杆**：① **人声模式真实歌词**（LM 保留段落标签并归一化为 `% intro/% verse/% pre-chorus/% chorus/% interlude/% outro`，严格受小节预算约束）；② **`caption` 动态弧线 + 锁定 `plan_caption`**；③ **显式注入 ABC `score`**（直接绕过 LM Stage 2 锁定旋律与小节结构）。
> - 因此，下方的「小节-秒数公式」与「七大流派曲式蓝图」在 **人声模式** 与 **显式 ABC `score` 锁定模式** 下为硬性结构适配门禁；在 **无 ABC 总谱的纯音乐模式** 下，仅强制基础音乐时长范围（`12–600s`），蓝图则作为编排 `caption` 动态弧线与 DiT 织体提示的参考节奏表。

### 1. 小节-秒数核心公式

对于最常见的 **4/4 拍**（每小节 4 拍）：

$$T_{\text{sec}} = \frac{4 \times \text{Bars} \times 60}{\text{BPM}} = \frac{240 \times \text{Bars}}{\text{BPM}}$$

对于任意拍号（每小节 $B$ 拍，如 3/4 拍 $B=3$，6/8 复合二拍按 6 个八分音符或 2 大拍折算）：

$$T_{\text{sec}} = \frac{B \times \text{Bars} \times 60}{\text{BPM}}$$

**快速心算表（4/4 拍）**：

| BPM | 4 小节（短引子） | 8 小节（标准乐段） | 16 小节（完整主歌/副歌） | 32 小节 |
| :---: | :---: | :---: | :---: | :---: |
| **70 BPM**（抒情 / 慢板 Lofi） | `13.7s` | `27.4s` | `54.9s` | `109.7s` |
| **90 BPM**（Hip-Hop / 民谣 / 酷爵士） | `10.7s` | `21.3s` | `42.7s` | `85.3s` |
| **120 BPM**（流行 / House / 常规舞曲） | `8.0s` | `16.0s` | `32.0s` | `64.0s` |
| **140 BPM**（高燃摇滚 / 8-bit 冒险 / EDM） | `6.9s` | `13.7s` | `27.4s` | `54.9s` |

### 2. 七大流派时长与曲式结构蓝图（对齐 `catalog_v4.py` `BLUEPRINT_BY_ID`）

结合 ACE-Music-V1-Flash 的 `768 帧 = 30.72s` 单窗特性与完整歌曲结构规律，推荐采用以下与 `BLUEPRINT_BY_ID` 严格对齐的标准结构映射：

| 蓝图 ID (`BLUEPRINT_BY_ID`) | 适用流派 / 场景 | 推荐时长 | 段落数 | 典型曲式流向（Flow） | 工程要点 |
| --- | --- | :---: | :---: | --- | --- |
| **`short-clip`** | 短视频配乐 / 音色试听 / 极速单窗 | **15–50s**（推荐 `30–35s`） | `2–4` | `Intro → Theme A → Climax → Outro` | 30s 严格落在 DiT 第一窗（30.72s）内，**零窗口接缝、耗时最短** |
| **`game-bgm-loop`** | 游戏关卡 BGM / Lofi 学习 / 菜单循环 | **60–90s**（推荐 `75s`） | `5–6` | `Intro → Theme A → Theme B → Bridge → Theme A Reprise → Outro` | 控制动态平稳、避免末尾彻底冷停，适合无缝循环播放 |
| **`modern-pop-full`** | 完整人声流行 / 国风抒情单曲 | **120–150s**（推荐 `135s`） | `9–10` | `Intro → Verse 1 → Pre-Chorus → Chorus 1 → Verse 2 → Pre-Chorus → Chorus 2 → Bridge → Final Chorus → Outro` | **双副歌 + 桥段 + 终极副歌**完整商业曲式；重复副歌歌词必须完整写出 |
| **`rock-anime-op`** | 燃向摇滚 / 动漫 OP / 独立乐队 | **90–120s**（推荐 `105s`） | `7–8` | `Intro Hook → Verse 1 → Pre-Chorus → Chorus 1 → Guitar Solo → Bridge → Final Chorus → Outro` | 开篇炸裂 Hook + 电吉他 Solo 亮点 + 半速桥段蓄力收束 |
| **`cinematic-epic`** | 电影原声 / 史诗管弦 / 交响序曲 | **105–180s**（推荐 `120s`） | `5–6` | `Atmospheric Intro → Motif A → Development → Quiet Breakdown → Grand Climax → Coda` | 给予充分时间铺垫低音弦乐与铜管渐强，避免 30s 内强塞交响全编 |
| **`edm-club-arc`** | Deep House / Synthwave / 电子舞曲 | **105–150s**（推荐 `120s`） | `7` | `Intro Beat → Build-Up 1 → Drop 1 → Breakdown Bridge → Build-Up 2 → Final Drop → Outro` | **双 Drop** 能量波峰设计；配合 `tight sidechain compression` 与清晰过渡扫频 |
| **`sfx-oneshot`** / **`sfx-transition`** | 影视转场 / 预告片重击 / 拟音资产 | **1.0–10.0s**（推荐 `1.5–6.0s`） | `1–2（三段包络）` | `Attack (瞬态起音) → Body (主体共鸣) → Tail (自然尾音衰减)`（`sfx-transition` 为 `Build Riser → Peak Impact`） | 务必关闭 `abc=False` 并锁定 `plan_caption`，经 SFX DSP 自动裁切与归一化 |

---

## 二、七大调式情绪色彩矩阵（Modal Color Matrix）

在 Tape Deck 中，`keyscale` 硬参数锁定主调（如 `C major` / `D minor`），而**调式色彩（Mode）**决定作品的基因气质。下表列出 7 个最常用调式的音阶公式、特征音、情绪画像与实测高效的英文 Prompt 提示词：

| 调式 | 音阶公式（相对自然大调） | 特征色彩音 | 核心情绪与听感 | 典型适用流派 | 推荐 Prompt 提示词 |
| --- | --- | :---: | --- | --- | --- |
| **Ionian（自然大调）** | `1 - 2 - 3 - 4 - 5 - 6 - 7` | 明亮大三度 `3` + 导音 `7` | 阳光、坦荡、治愈、英雄开朗 | 现代流行、像素农场、冒险主题、凯旋序曲 | `bright Ionian major tonality, uplifting warm diatonic chords` |
| **Dorian（多利亚）** | `1 - 2 - ♭3 - 4 - 5 - 6 - ♭7` | 小三度 `♭3` + 明亮大六度 `6` | 酷炫、微甜带忧郁、神秘英雄感、丝滑律动 | 复古 Synthwave、酷爵士、Funk/R&B、RPG 迷宫 | `modal Dorian groove, bittersweet minor-with-bright-sixth sophistication` |
| **Phrygian（弗里吉亚）** | `1 - ♭2 - ♭3 - 4 - 5 - ♭6 - ♭7` | 极暗降二度 `♭2` | 压迫、危机、暗黑史诗、异域神秘张力 | 8-bit/交响 Boss 战、悬疑惊悚、暗黑金属、沙漠史诗 | `tense Phrygian minor inflection, ominous flat-second boss tension` |
| **Lydian（利底亚）** | `1 - 2 - 3 - ♯4 - 5 - 6 - 7` | 悬浮增四度 `♯4` | 梦幻、星际失重、奇幻漂浮、魔法光辉 | 科幻宇宙、吉卜力式奇幻配乐、空灵氛围、现代电影 | `dreamy Lydian harmonic lift, floating raised-fourth sci-fi wonder` |
| **Mixolydian（混合利底亚）** | `1 - 2 - 3 - 4 - 5 - 6 - ♭7` | 温暖降七度 `♭7` | 洒脱、公路摇滚、布鲁斯暖意、松弛律动 | 独立公路摇滚、Lofi 蓝调、复古 Funk、海边巡航 | `warm Mixolydian rock groove, laid-back flat-seventh bluesy drive` |
| **Aeolian（自然小调）** | `1 - 2 - ♭3 - 4 - 5 - ♭6 - ♭7` | 经典小三度 `♭3` + 降六度 `♭6` | 深沉、哀伤、史诗厚重、赛博冷峻、叙事感强 | 电影史诗配乐、赛博朋克、抒情慢歌、雨夜钢琴 | `deep Aeolian natural minor, poignant cinematic emotional weight` |
| **Pentatonic（五声音阶）** | 大五声 `1-2-3-5-6` / 小五声 `1-♭3-4-5-♭7` | 去除半音冲突（无 `4/7`） | 东方古韵、空灵留白、直击人心的抓耳旋律 | 中国国风、日式和风、凯尔特民谣、治愈轻音乐 | `lyrical Eastern pentatonic melody, spacious traditional phrasing` |

---

## 三、现代配器与频谱遮蔽防治（Orchestration & Frequency Masking）

多轨编曲听起来“糊成一团”，几乎都是因为**两件以上乐器在同一核心频段抢占能量**（频谱遮蔽，Frequency Masking）。Tape Deck 的 **5 声道模块化机架**直接对应工业混音的 5 大频段分工：

| 频段分区 | 频率范围 | 声学职责 | 典型乐器与音色 | 对应 DAW 声道 | 避坑原则（防浑浊 / 防打架） |
| --- | :---: | --- | --- | :---: | --- |
| **Sub（超低频）** | `20 – 60 Hz` | 体感震动、史诗压迫、舞曲地基 | 808 Sub-Bass、管风琴踏板低音、预告片 Sub-Boom | **CH3 Bass** | 单一主角独占；切忌同时堆叠重低音合成器与大鼓长尾音 |
| **Bass（低频骨架）** | `60 – 250 Hz` | 律动根音、温暖厚度、和声锚点 | 三角波低音、原声低音提琴、电贝斯、底鼓基频 | **CH3 Bass / CH4 Rhythm** | 舞曲中用 `tight sidechain compression` 让底鼓与贝斯错峰呼吸 |
| **Low-Mid（中低频）** | `250 – 800 Hz` | 和声饱满度、木质机身共鸣 | 温暖 Rhodes 电钢、弦乐中提琴/大提琴、原声吉他扫弦 | **CH2 Harmony** | **最易发浑的重灾区**！避免把密集钢琴伴奏、失真吉他与厚 Pad 同时全开 |
| **Lead / Vocal（核心中高频）** | `1 – 4 kHz` | 人耳最敏感区：主旋律与人声咬字 | 主唱人声、竹笛/古筝、NES 方波主奏、小提琴、圆号 | **CH1 Lead** | 同一时间只保留 **1–2 个主角**；有人声时让器乐退居 `supporting` 伴奏角色 |
| **Air / Percussion（空气感与瞬态）** | `6 – 16 kHz` | 清晰度、空间通透度、节奏颗粒感 | 踩镲/刷鼓、沙锤、钢片琴、风铃、黑胶微颗粒、高频混响 | **CH4 Rhythm / CH5 Texture** | Lofi 氛围主动收敛高频（`low-pass high-cut warmth`）；芯片/流行保持 `crisp transients` |

---

## 四、影视 SFX 与拟音设计：三段式包络与 DSP 管线

短音效（Film SFX & Foley）不是“缩短的音乐”，而是面向时间线剪辑的**非周期性声学事件**。

### 1. 影视 SFX 三段式包络结构（Attack / Body / Tail）
编写高质感 SFX 提示词时，按时间先后明确描述三段声学形态：
- **Attack（瞬态起音，0–150ms）**：决定冲击力与辨识度（如 `sharp metallic transient crack`、`explosive sub-bass punch`、`sudden air-cut snap`）。
- **Body（主体能量，0.2–3.0s）**：决定材质与体量感（如 `massive rumbling Hollywood brass braam`、`roaring fire shockwave and rattling stone debris`、`escalating dissonant violin-synth tension sweep`）。
- **Tail（自然尾音，0.3–2.5s）**：决定空间归属感与剪辑衔接（如 `deep canyon echo decay`、`clean abrupt silence cutoff`、`shimmering sci-fi harmonic dissipate`）。

### 2. Tape Deck SFX 引擎与自动 DSP 管线（核验 `src/tape_deck/sfx.py`）
生成影视 SFX 时，系统执行以下标准化流程：
1. **生成约束**：强制 `abc=False`（跳过乐谱，提速 ~10×）、`plan_caption_prompt=True`（锁死纯音效描述）、`instrumental=True` + 无节奏/无旋律负向限定后缀（精确编译字符串：`sound effect only, no musical melody or rhythm loop.`）。
2. **智能静音裁切（Smart Silence Trim）**：以 **`-45 dBFS`** 为静音门限（兼顾峰值比例自适应），保留 **`15ms`** 自然起音前置余量（lead pad）与 **`80ms`** 自然尾音释放（tail pad），确保不切头、不留死寂。
3. **无爆音边缘微淡化（Click-Free Edge Fades）**：前端 **`5ms`** 淡入 + 尾端 **`35ms`** 淡出，彻底消除零交叉点切口咔哒声（clicks/pops）。
4. **峰值归一化（Peak Normalization）**：统一校准至 **`-1.0 dBFS`** 峰值上限，保证拖入剪辑软件（Premiere / DaVinci Resolve / FCPX）或游戏引擎（Unity / Wwise / FMOD）时音量充沛且绝对零削波。

---

## 五、响度标准与 AI 音频客观质检规范

### 1. 国际广播与流媒体响度标准

| 标准 / 平台 | 集成响度目标（Integrated LUFS） | 真峰值上限（True Peak） | 说明与权威出处 |
| --- | :---: | :---: | --- |
| **ITU-R BS.1770** | 算法计量国际基准（K-weighted） | True Peak 4× 过采样 | 所有现代 LUFS 与 dBTP 响度表的核心计算规范（[ITU-R BS.1770](https://www.itu.int/rec/R-REC-BS.1770)） |
| **EBU R128** | `-23.0 LUFS`（±0.5 LU） | `-1.0 dBTP` | 欧洲广播与影视后期通用响度标准（[EBU Tech Loudness](https://tech.ebu.ch/loudness)） |
| **Spotify / YouTube** | **`-14.0 LUFS`** | **`-1.0 dBTP`**（高响度母带建议 `-2.0 dBTP`） | 主流流媒体标准化目标，避免盲目拉爆动态（[Spotify Loudness Normalization](https://artists.spotify.com/help/article/loudness-normalization)） |
| **Apple Music / ACE Flash 默认** | **`-16.0 LUFS`** | **`-1.0 dBTP`** | Apple Sound Check 标准（[Apple Digital Masters](https://www.apple.com/apple-music/apple-digital-masters/)），亦是 `ACE-Music-V1-Flash` 内置 `output_target_lufs=-16.0` 目标值 |

### 2. AI 音乐评估学术指标与 Studio 四层工程质检

在学术与工业界，AI 音乐生成质量通常结合两类主流深度学习指标与确定性 MIR（音乐信息检索）指标共同评估：
- **FAD（Fréchet Audio Distance）**：在预训练音频嵌入空间（如 VGGish / CLAP / EnCodec）计算生成集与真实参考集分布的 Fréchet 距离，越低代表整体听感保真度与编曲自然度越接近真实录音（[Kilgour et al., 2019](https://arxiv.org/abs/1812.08466)）。
- **CLAP Score（Contrastive Language-Audio Pretraining）**：通过双塔对比学习对齐文本与音频向量，衡量“生成音频与提示词语义是否一致”（[Wu et al., 2023](https://arxiv.org/abs/2211.06687)）。
- **Tape Deck 本地零开销四层质检体系**（详见 [`docs/QA_METHODOLOGY.md`](../QA_METHODOLOGY.md)）：
  - **Tier 1 静态配置审计**：双语零缺失、乐团-声道引用完整性、0 冲突守卫、曲式-时长适配（门槛 **100/100，0 Error**）。
  - **Tier 2 六维控制消融实测**：乐器频谱质心分离、动机瞬态起音密度、调式色度能量、动态增长、速度拍号锁死、混音宽场与语种分离（门槛 **6/6 且 ≥ 90 分**）。
  - **Tier 3 全预设 100 分声学评估**：覆盖 36 首音乐 + 6 条影视 SFX（共 42 预设），最低单条 ≥ 90 分：
    - **音乐类（`evaluate_track`，30+25+25+20 = 100）**：乐理硬参数（30 分）+ 音频工程（25 分）+ 语义对齐（25 分）+ 声学画像（20 分）。
    - **影视 SFX 类（`evaluate_sfx_track`，25+25+25+25 = 100）**：时长适配（25 分）+ 信号质量（25 分）+ 频谱特征对齐（25 分）+ 包络与瞬态形态（25 分）。
  - **Tier 4 客户端与跨平台 E2E**：TypeScript 编译、Playwright Electron 全流程自动化验收与 CI 打包。
