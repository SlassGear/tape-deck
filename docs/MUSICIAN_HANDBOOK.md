# ACE Music V1 Flash 专业音乐家使用与提示词教学手册

> **找桌面端界面操作、完整图文导览与实例试听？** 请先阅读官方 **[Tape Deck V9.1 图文使用手册](USER_MANUAL.md)**（在线交互试听版：[中文](https://slassgear.com/tools/tape-deck/manual/) · [EN](https://slassgear.com/en/tools/tape-deck/manual/)）。本文聚焦引擎源码级原理与进阶提示词编曲技法。
>
> 本手册基于 `ACE-Music/ACE-Music-V1-Flash` 源码级逆向分析（`lm/contract.py`、`lm/conditions.py`、`lm/stages.py`、`options.py`、`solver.py`、`data/examples.json` 200 条官方基准）与本机 RTX 4070 SUPER 实测质检总结而成，适用于 **Tape Deck 桌面端（音乐家模式）**、**CLI** 与 **AI Skill**。

---

## 一、先懂原理：ACE Music V1 Flash 是如何“听懂”你的指令的？

很多用户把音乐生成当成“黑盒抽卡”，其实 ACE Music V1 Flash 的内部是极其清晰的三段式流水线：

```text
[你的输入: # Caption + # Lyric + 硬参数(bpm/keyscale/timesignature/duration)]
        │
        ▼  阶段 1：Looped 2B LM（Qwen3.5 循环 Transformer）
   1) 写 YAML 编曲计划 Plan（bpm / caption / duration / keyscale / language / timesignature）
   2) 可选写 ABC 记谱法总谱（abc=true，锁定主旋律与和弦进行）
   3) 生成 25 Hz 语义音乐 Token（每秒 25 个，词表 32,768）
        │
        ▼  阶段 2：2B Diffusion Transformer（DiT，Flow Matching，默认 midpoint 16 步）
   读取「Plan 里的 caption + 硬参数 Metas + 原始 # Lyric（含段落编排标签）」+ 音乐 Token
   按 768 帧（30.72 秒）为第一渲染窗生成 128 通道声学潜变量（后续窗回溯重叠 256 帧）
        │
        ▼  阶段 3：卷积音频解码器（Decoder）
   逆 STFT 还原为 48 kHz 立体声波形，并统一响度至 -16 LUFS
```

### 三个源码级核心秘密（普通用户很少知道）

1. **硬参数优先级 > 文本描述**：你在提示词里写 `"128 BPM, C major"` 只是给 LM 的**软建议**；但通过 API / 音乐家模式传入 `bpm`、`keyscale`、`timesignature`、`duration`、`language` 时，引擎会在 LM 生成 YAML Plan 阶段**强制写入并校验（`stages.py`）**，后续旋律、和声、DiT 全部严格服从！
2. **纯音乐 `[Section - Cue]` 括号标签的三层真相（仅影响 DiT 音色织体，不控 LM 宏观段落）**：在源码 `acemusic/lm/contract.py`（L48–76）中，只要 `# Lyric` 仅包含 `[...]` 括号标签而无实词歌词行，LM 会将整块歌词折叠为 `[Instrumental]`，因此**宏观段落数量与切分边界由 LM 依据 `caption`、`duration`、`bpm`（或显式传入的 ABC `score`）自行规划**；而在 `stages.py` 交给 **DiT** 渲染声学纹理时，会保留原始括号标签并设语言为 `zxx`，作为局部音色/织体软提示。**严禁**在纯音乐标签下填写 `...` 或无意义占位字符——这会破坏 `dit_language() == "zxx"` 并诱发乱飙人声！真正能控制宏观结构的三大杠杆是：**① 人声模式真实歌词**（LM 保留并归一化为 `% intro/% verse/% pre-chorus/% chorus/% interlude/% outro`）、**② `caption` 动态弧线 + `plan_caption`**、**③ 显式注入 ABC `score`**（直接绕过 LM Stage 2）。
3. **`plan_caption` 锁词大法**：默认情况下，LM 会根据你的 Caption 自己改写一段 `plan.caption` 再交给 DiT；如果你已经用音乐家模式精雕细琢了混音与配器细节，开启 **`plan_caption` + `plan_caption_prompt=true`** 可防止 LM 改写稀释你的专业描述。

---

## 二、专业提示词六层黄金公式（Caption Anatomy）

官方 200 条基准数据（`examples.json`）的最佳提示词长度集中在 **220–550 字符**（上限 4,096 字符含歌词）。推荐严格按照**从宏观到微观的 6 层结构**编写，权重依次生效：

```text
[1. 精确流派/子风格] + [2. 分层乐器编配] + [3. 人声或纯音乐边界]
+ [4. 情感色彩与能量弧线] + [5. 空间声场与氛围意象] + [6. 后期合成、混音与母带质感]
```

| 层级 | 作用 | 推荐写法（具体可听） | 避坑写法（模糊/无效） |
| --- | --- | --- | --- |
| **1. 风格与子流派** | 定音色库与律动骨架 | `8-bit NES chiptune`, `late-night Tokyo lo-fi chillhop`, `Nordic ambient orchestral`, `Mandarin city-pop ballad` | 只写 `electronic`, `nice music`, `game song` |
| **2. 乐器角色分层** | 防配器打架、明确主次 | 按 **主奏(Lead) / 和声(Harmony) / 低音(Bass) / 节奏(Rhythm) / 质感(Texture)** 命名具体乐器，如 `NES pulse-wave lead, triangle bass, noise-channel percussion` | 堆砌 15 种乐器却不说谁主奏谁铺底 |
| **3. 人声 / 纯音乐** | 控制人声性别、唱腔或彻底静音 | 纯音乐末尾明确 `instrumental` 且歌词留空/仅段落标签；人声写清 `clear tender Mandarin female vocal, breathy verse, belted chorus with stacked harmonies` | 想要纯音乐却没写 `instrumental`，或在歌词框留了非标签注释文字 |
| **4. 情感与能量弧线** | 决定和声张力与动态起伏 | `nostalgic and bittersweet, starting sparse and intimate before swelling into a triumphant climax, then fading gently` | 互相矛盾的词：`slow, calm, ultra-aggressive high-energy dance track` |
| **5. 空间与氛围** | 决定画面感与声场纵深 | `evoking lantern-lit cobblestone streets at dusk, spacious temple hall ambience, rainy midnight window` | 纯抽象文学比喻，没有声音对应物 |
| **6. 后期合成与混音** | 决定最终听感高级度 | `warm analog tape saturation, spring reverb, gentle wow-and-flutter, crisp transients, wide stereo imaging, tight sidechain compression, dry punchy mix` | 写不存在的“无损 8K 顶级母带音质” |

---

## 三、六大维度精细控制实战指南

### 1. 控制音乐风格（Genre & Fusion）
- **精准子流派优先**：优先使用训练分布密集的具体风格名（`chiptune`, `lo-fi hip hop`, `synthwave`, `dreamwave`, `bossa nova`, `pop-punk`, `deep house`, `neo-classical`, `city-pop`, `cool jazz`, `guofeng`, `indie folk`）。
- **跨界融合配方**：用 **`主风格 + 融合元素 + 乐器桥接`** 句式，例如：
  - `Traditional Chinese guofeng blended with modern ambient cinema: plucked guzheng and breathy xiao flute over warm low cello drone and subtle modular pads.`
- **描述声音，不点名具体艺人**：ACE Music 训练标注是“声学听感描述”，写 `lush slow-breathing analog Juno pads, gated reverb snare, tape-saturated bass` 远比写某位歌手名字稳定。

### 2. 控制乐器编配与角色（Instrumentation by Role）
把乐器分为 5 个轨道角色思考，混音会瞬间清澈：
- **Lead（主奏旋律）**：每次只放 1–2 件核心主角（如 `NES square wave`, `bamboo dizi flute`, `muted trumpet`, `fingerpicked nylon guitar`, `felt upright piano`）。
- **Harmony（和声铺底）**：提供色彩厚度（如 `dusty Rhodes maj7 chords`, `lush analog Juno pads`, `sul-tasto string ensemble`, `clean chorus electric guitar`）。
- **Bass（低频骨架）**：决定律动重心（如 `triangle wave bass`, `walking upright double bass`, `rolling sub-bass`, `punchy Moog synth bass`）。
- **Rhythm（节奏打击）**：控制律动密度（如 `brushed jazz snare`, `dusty boom-bap kit`, `noise-channel retro drums`, `booming orchestral timpani`，纯氛围务必明写 `no drums / no percussion`）。
- **Texture（氛围微纹理）**：赋予灵魂（如 `warm vinyl crackle`, `rain-like tape hiss`, `celesta droplets`, `wind-chime ripples`, `mechanical piano key warmth`）。

### 3. 控制曲目时长与段落结构（Length & Structure）
- **30 秒单窗黄金法则**：DiT 第一窗口为 **30.72 秒（768 帧）**。制作游戏循环 BGM 试听、短视频配乐、音色验证时，设定 **`duration=30`** 可在单窗内一次完成，**零窗口接缝、速度最快（RTX 4070 SUPER 仅需 17–26 秒）**。
- **纯音乐 vs 人声 vs ABC 总谱的结构控制机制（实证三层真相）**：
  - **纯音乐（无实词歌词、无显式 ABC 总谱）**：纯 `[Section - Cue]` 括号标签在 LM 侧会折叠为 `[Instrumental]`，**不会**强制 LM 切出固定段数；它们只以 `language: zxx` 送给 DiT 做局部音色与织体参考（切忌在标签下填 `...` 或占位字符，否则会破坏 `zxx` 并诱发杂音/假唱）。想让纯音乐有鲜明起承转合，应通过 **`caption` 动态弧线 + 锁定 `plan_caption`**（Tape Deck 音乐家模式也会自动把用户手写的阶段 `customCue` 和拖入的段落积木汇总写入 `caption`）、合理设置 `duration`/`bpm`/`loop_penalty`，或直接**显式注入 ABC `score`**（绕过 LM Stage 2 锁定总谱结构）。
  - **人声模式（含实词歌词）或显式 ABC `score` 锁定**：LM 会真正保留并归一化段落标签（`% intro / % verse / % pre-chorus / % chorus / % interlude / % outro`）并受小节时长预算硬约束，此时必须按以下密度匹配 `duration`：
    - 30s：2–4 个段落（`Intro → Verse 1 → Chorus 1 → Outro`）
    - 60–90s：4–6 个段落（`Intro → Verse 1 → Chorus 1 → Interlude/Bridge → Final Chorus → Outro`）
    - 120–180s：7–10 个段落（完整主歌×2、预副歌、副歌×3、桥段、尾奏）
- **段落编排语法（带破折号配器提示）**：
  - 在人声模式下同时约束 LM 段落切换与 DiT 编配氛围；在纯音乐模式下作为 DiT 声学织体提示（且音乐家模式会自动将非默认自定义提示同步写入 `caption` 供 LM 读取）：
  ```text
  [Intro - Solo Felt Piano, Intimate Room Tone]

  [Theme A - Soft Cello Drone Enters, Gentle Arpeggios]

  [Climax - Full String Section Swells, Distant French Horn]

  [Outro - Solo Piano Resolves, Long Hall Reverb Decay]
  ```
- **人声歌词写作要点**：
  - 同一段落每行字数尽量均衡（太长会被模型赶拍加速唱完）；
  - 和声/拟声用括号：`(Aaaah-ah)`, `(oh yeah)`, `La la la`；
  - 重复副歌必须完整再写一遍，模型不会自动帮你复唱未写出的副歌。

### 4. 控制速度、调式与拍号（BPM, Key & Mode, Meter）
- **务必使用硬参数字段**（音乐家模式 Step 3 / API 字段）：
  - `bpm`：直接锁定速度（如冥想氛围 `60–70`，Lofi `72–84`，民谣/爵士 `88–104`，合成器波/流行 `108–124`，8-bit 冒险/House `122–136`，8-bit Boss 战/朋克 `148–168`）。
  - `keyscale`：标准拼写如 `"C major"`, `"G major"`, `"B♭ major"`, `"A minor"`, `"D minor"`, `"E minor"`, `"F# minor"`。
  - `timesignature`：`4`（4/4 通用）、`3`（3/4 华尔兹/极简抒情钢琴）、`6`（6/8 摇曳叙事民谣/凯尔特舞曲）。
- **调式情绪色彩参考**：
  - **大调（Major）**：明亮、冒险、温暖、治愈（C / G / F / D / B♭ major）
  - **自然小调（Minor）**：忧郁、赛博、史诗、深邃、紧张（A / D / E / C / F# minor）
  - **民族与中古调式提示**：可在 `keyscale` 设主调的同时，在 Caption 补充 `pentatonic eastern melody`（五声国风）、`modal Dorian groove`（多利亚爵士/放克）、`Lydian dreamy lift`（利底亚奇幻漂浮感）。

### 5. 控制情感与动态弧线（Emotion & Dynamic Arc）
不要只给一个静态情绪词，要描述**情绪随时间的流动**：
- **平缓沉浸型（适合 BGM/学习）**：`steady hypnotic calm groove, consistent warm meditative mood with subtle harmonic variations`
- **史诗推进型（适合配乐/流行）**：`begins fragile and sparse, gradually builds tension with rising strings and snare rolls, erupts into an anthemic soaring climax, resolves cleanly`
- **反差戏剧型（适合游戏/摇滚）**：`alternates between intimate hushed acoustic verses and explosive high-impact distorted choruses`

### 6. 控制氛围声场与后期合成方法（Atmosphere, Mixing & Post-Production）
这是拉开“普通 AI 味”和“专业制作级听感”最关键的一步！常用可控工程词表：

| 维度 | 专业英文词汇（推荐放入 Prompt） | 对应中文含义与听感效果 |
| --- | --- | --- |
| **干湿与混响** | `dry close-miked`, `warm wooden room bloom`, `vintage spring reverb`, `lush plate reverb`, `cavernous cathedral hall reverb`, `gated-reverb snare` | 近场干声、木质房润、复古弹簧混响、板式混响、宏大教堂声场、80s 门控混响军鼓 |
| **模拟与复古合成** | `analog tape saturation`, `gentle tape wow-and-flutter`, `warm vinyl crackle`, `8-bit NES pulse & triangle synthesis`, `FM bell chimes`, `granular glass-pad textures`, `bitcrushed lo-fi grit` | 磁带饱和、磁带轻微音高抖动、黑胶底噪、红白机芯片合成、FM 钟琴、颗粒合成铺底、位深降采样质感 |
| **动态与节奏混音** | `tight sidechain compression`, `punchy transient snap`, `gentle bus glue compression`, `wide dynamic range`, `uncompressed organic acoustic feel` | 侧链抽吸律动、干脆瞬态、总线胶合压缩、电影级大动态、自然无压迫原声感 |
| **频响与声场** | `muffled low-pass high-cut warmth`, `bright sparkling modern top-end`, `deep rounded sub-bass`, `wide immersive stereo panorama`, `intimate centered mono-like focus` | 低通暖糊高频收敛、明亮现代高频、饱满下潜超低频、宽阔立体声包裹感、聚焦近场声像 |

---

## 四、进阶音乐家工作流（Pro Workflows）

1. **双语编写最佳实践**：
   - **最佳稳定组合**：**英文声学描述（Caption）+ 目标语言歌词（Lyrics）**。ACE Music 的声学标注语料以英文为主，英文描述对乐器、混音和空间感响应最精准；中文歌词由模型自动识别为 `zh`，发音自然清晰。
   - **纯中文提示词何时可用**：快速起稿或借助「音乐家模式」的双语模板编译器——你可以全程用中文挑选预设、编辑乐器/氛围/情感/后期合成参数，系统会自动同时生成**简体中文可读版**与**高保真英文生产版**提示词供一键切换或提交。
2. **ABC 乐谱先行（`abc: true`）**：
   - 想要旋律线工整、反复可编辑、或打算导出 `.abc` 后改几个音符再重渲染（`--score`）时开启；还能用 `score_semitones` 整体移调、`score_octaves` 调整人声八度。
3. **Seed 抽卡与局部重做（Retake）**：
   - 当 90% 都很满意只是旋律走向略差时，先换 2–3 个 `--seed` 再动提示词；
   - 如果前 30 秒极佳但后半段跑偏，用 `acemusic retake <ID> --at 30` 保留前 30 秒无缝重写后半段。
4. **Sampling 与 DiT 高阶调优**：
   - `sampling.music.temperature`：默认 `1.0`。想要极度稳定循环的游戏 BGM 可降到 `0.85–0.92`；想要更多即兴变化可升到 `1.05–1.12`。
   - `sampler` & `steps`：默认 `midpoint`（16 步，平衡极佳）；追求极致精细音色可尝试 `euler50`（50 步，耗时会增加约 2.5 倍）。

---

## 五、中英双语教学范例速查

### 范例 1 · 8-bit 演奏家（复古动作冒险 BGM · 30s 单窗）
- **硬参数**：`bpm=132` · `keyscale="C major"` · `timesignature=4` · `duration=30` · `instrumental=true`
- **英文生产提示词**：
  > Virtuoso 8-bit NES chiptune adventure theme, crisp dual square-wave lead melodies trading fast baroque-inspired arpeggios, bouncy triangle-wave walking bassline, snappy retro noise-channel snare and hi-hat groove, playful heroic energy, authentic dry console chip acoustics with tight stereo sparkle, instrumental.
- **简体中文提示词**：
  > 复古红白机 8-bit 演奏家冒险主题曲，清脆双声部方波主旋律交替演奏高速巴洛克风琶音，弹跳感三角波行走低音，利落噪声通道复古军鼓与踩镲律动，欢快热血的冒险情绪，纯正干爽的主机芯片音色与紧致立体声明亮度，纯音乐。

### 范例 2 · 深夜东京雨窗 Lofi（氛围学习节拍 · 30s）
- **硬参数**：`bpm=68` · `keyscale="F major"` · `timesignature=4` · `duration=30` · `instrumental=true`
- **英文生产提示词**：
  > Late-night rain-drenched Tokyo window lo-fi ambient chillhop, distant muffled Rhodes maj7 voicings drenched in gentle tape wow-and-flutter and warm spring reverb, feather-light brushed dusty snare and soft sub-bass pulse, delicate rain-like vinyl texture, low-pass high-cut nocturnal warmth, deeply meditative calm atmosphere, instrumental.
- **简体中文提示词**：
  > 深夜雨窗东京氛围 Lofi 节拍，朦胧温暖的 Rhodes 大七和弦浸润在柔和磁带微颤与复古弹簧混响中，羽毛般轻柔的做旧刷鼓军鼓与圆润超低频律动，细腻雨声般黑胶底噪，低通柔化高频的深夜暖意，沉静冥想氛围，纯音乐。

### 范例 3 · 史诗电影管弦乐团（宏大推进弧线 · 45s）
- **硬参数**：`bpm=86` · `keyscale="D minor"` · `timesignature=4` · `duration=45` · `instrumental=true`
- **英文生产提示词**：
  > Grand epic cinematic symphony orchestra score, sweeping legato violins and resonant low cellos building from a tense hushed opening into heroic French horn fanfare, thunderous orchestral timpani rolls and brass swells, noble awe-inspiring emotional arc, wide concert hall reverb with rich natural dynamic range, instrumental.
- **简体中文提示词**：
  > 宏大史诗电影交响管弦乐团配乐，连奏小提琴群与厚重低音大提琴从紧张低回的开篇逐步推升至英雄圆号齐奏，震撼定音鼓滚奏与铜管洪流，庄严壮阔的情感递进弧线，宽阔音乐厅自然混响与电影级大动态范围，纯音乐。

### 范例 4 · 中文国风抒情流行女声（带结构歌词 · 45s）
- **硬参数**：`bpm=76` · `keyscale="G major"` · `timesignature=4` · `duration=45` · `language="zh"`
- **英文生产提示词**：
  > Modern Chinese guofeng pop ballad, clear tender Mandarin female lead vocal, delicate plucked guzheng arpeggios and expressive bamboo dizi flute fills, warm cinematic string swells and soft acoustic percussion, bittersweet poetic mood building smoothly into an emotional chorus, lush plate vocal reverb, clean polished stereo mix.
- **段落歌词**：
  ```text
  [Intro - Guzheng Arpeggios, Soft Bamboo Flute]

  [Verse 1 - Tender Female Vocal, Sparse Guzheng]
  青石小巷细雨轻落屋檐
  一盏灯火照亮旧日诗篇

  [Chorus - Full Strings Swell, Emotional Female Vocal]
  风过竹林吹散几度流年
  清歌一曲留驻山水之间

  [Outro - Solo Bamboo Flute Fades]
  ```

---

## 六、常见翻车与快速排障

| 现象 | 原因 | 解决方案 |
| --- | --- | --- |
| 纯音乐里突然冒出人声哼唱 | Caption 未明写 `instrumental` 或歌词框里写了非 `[...]` 普通文字 | 末尾加 `instrumental`，确保歌词留空或仅含 `[Section - Cue]` 标签 |
| 速度/调式跑偏 | 只在文本里提了 BPM/调式，没传硬参数 | 在音乐家模式或 CLI 使用 `--bpm` / `--key` 强锁 Plan |
| 配器浑浊糊成一团 | 同时塞了太多互相抢频段的乐器（如失真吉他 + 密集钢琴 + 铜管齐奏） | 遵循 5 角色分层，Lead 仅保留 1–2 个主角，其余作为 Harmony/Texture 退后 |
| 氛围音乐却冒出重鼓点 | 模型默认倾向给常见风格补鼓点 | 明确写 `no drums, no percussion, drumless ambient soundscape` |
| 中文歌词唱得太赶 | 单行字数过多超过该时长可唱容量 | 每行控制在 7–14 字，或适当拉长 `--duration` |


---

## 七、进阶编曲技法：乐团声道关联、旋律动机与调式色彩（DAW 最佳实践）

结合游戏配乐编排与现代文生音乐最佳实践，**Tape Deck 游戏音乐 DAW 工作台**内置三项高阶控制机制：

### 1. 硬件声道 ↔ 交响乐团 5 声部映射（8 套智能联动编制）

经典红白机 **NES 2A03** 的 5 声道限制与全编制交响乐团的分层原则完全同构——在工作台选择任意编制后，5 个通道会自动切换专业标签、优先置顶「原生匹配」乐器并标注跨界融合：

| DAW 通道 | NES 2A03 8-bit 芯片声道 | 全编制交响管弦乐团 | 东方国风民乐合奏 |
| --- | --- | --- | --- |
| **CH1 主奏 (Lead)** | Pulse 1 方波主奏 | 第一小提琴 / 史诗圆号 | 古筝 / 竹笛 / 尺八 |
| **CH2 和声 (Harmony)** | Pulse 2 快速琶音 | 连奏弦乐群 / 中提琴 / 竖琴 | 二胡 / 拨弦和声 |
| **CH3 低音 (Bass)** | Triangle 纯三角波低音 | 低音提琴 / 大号 | 大阮 / 低音大提琴 |
| **CH4 节奏 (Rhythm)** | Noise 噪声通道复古鼓 | 定音鼓 / 交响大鼓 | 木鱼 / 编钟 / 轻太鼓 |
| **CH5 质感 (Texture)** | DPCM 高音点缀 | 钢片琴 / 电影低频铺垫 | 风铃 / 水墨留白余韵 |

### 2. 旋律与动机控制（Melody & Motif Contour）

避免空洞形容词（如 *"good melody"*），直接指定音符轮廓、织体密度与留白节奏：
- **高频驱动型**：`rapid staccato 16th-note baroque arpeggio motif`（高速 16 分跳音巴洛克琶音）、`hypnotic repeating 4-bar ostinato motif`（四小节循环固定音型）。
- **留白呼吸型**：`sparse intimate 3-note breathing motif`（稀疏留白三音呼吸动机）、`lyrical pentatonic call-and-response phrasing`（五声问答式抒情乐句）。
- **宏大叙事型**：`heroic ascending fifth fanfare motif`（上行纯五度英雄号角主题）、`soaring wide-interval cinematic cantabile melody`（宽音程电影歌唱性长旋律）。

### 3. 调式色彩（Modal Harmony）

在硬约束 `keyscale` 之外叠加调式色彩，精准塑造作品的情感基因：
- `Ionian / Aeolian`：标准自然大调 / 自然小调
- `Dorian`：微甜英雄感，适合冒险 / 爵士 / 复古合成器
- `Mixolydian`：温暖律动，适合 Lofi / 公路摇滚
- `Lydian`：梦幻漂浮，适合奇幻 / 科幻 / 疗愈
- `Eastern Pentatonic`：东方五声古韵，适合国风 / 和风
- `Harmonic Minor / Phrygian`：戏剧暗黑压迫，适合 Boss 战与悬疑配乐

---

## 八、全项目质检与验收体系

- 四层质检规范与 6 维控制力评分方法：[QA_METHODOLOGY.md](QA_METHODOLOGY.md)
- 最新 36 预设与 6 维控制消融实测报告：[QA_REPORT.md](QA_REPORT.md)
