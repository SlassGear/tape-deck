# SG-03 Tape Deck V9.1 官方图文使用手册

> **在线交互试听版（可直接播放全部 12 首实测成品与变体音频）**：
> - 简体中文交互版：[https://slassgear.com/tools/tape-deck/manual/](https://slassgear.com/tools/tape-deck/manual/)
> - English Interactive Edition: [https://slassgear.com/en/tools/tape-deck/manual/](https://slassgear.com/en/tools/tape-deck/manual/)
>
> **适用版本**：Tape Deck V9.1（底层引擎：`ACE-Music/ACE-Music-V1-Flash`，48 kHz 立体声本地推理，支持 Windows x64 / Linux x64 桌面端与 CLI）

---

## 目录

1. [一、产品概览与快速上手](#overview)
2. [二、模式一：快速创作（Quick Create）](#quick-create)
   - [场景 1 · 纯音乐氛围（Lofi）](#scene-1-lofi)
   - [场景 2 · 人声歌曲（中文古风女声）](#scene-2-vocal)
   - [场景 3 · 影视音效 SFX（预告片重击）](#scene-3-sfx)
3. [三、模式二：音乐家（Musician DAW）](#musician)
   - [场景 4 · 整曲积木 + 主从段落编排（8-bit KAGE 旗舰实例）](#scene-4-musician-kage)
   - [场景 5 · 曲式与时长变更的自动迁移保护（JRPG 王道循环）](#scene-5-migration)
   - [场景 6 · 输出渲染、就地红星 `*` 与先写乐谱（史诗管弦）](#scene-6-inspector)
4. [四、模式三：歌曲逆向（Reverse Audio）](#reverse-audio)
5. [五、模板与案例库、作品管理与三域 QA 质检](#library-and-works)
   - [双第一公民模板与案例库](#template-library)
   - [作品管理、双轨时间轴与三域 QA 后期闭环](#works-and-qa)
6. [六、7 大核心用户故事与端到端实战场景（`US-1` ~ `US-7`）](#user-stories)
7. [七、提示词六层公式、乐理调式与曲式速查](#prompt-and-theory)
8. [八、引擎核心参数、三域 QA 实测基准与权威参考来源](#engine-and-qa)

---

<a id="overview"></a>
## 一、产品概览与快速上手

**SG-03 Tape Deck** 是本地优先的 AI 作曲桌面工作台与命令行工具：无需云端订阅、无需交出作品版权，所有音频都在你自己的设备上以 **48 kHz 立体声（`-16.0 LUFS`）** 完成本地渲染。

### 1. 零显卡体验 vs 本地 GPU 一键部署

| 使用阶段 | 硬件要求 | 你能做什么 | 起步方式 |
| --- | --- | --- | --- |
| **零显卡试听与配器学习** | Windows x64 / Linux x64，无需独显 | 浏览 **67 套顶层原型预设 + 14 套内联子变体（81 套实测配方）** 与 **52 首在线实测案例**、拆解积木配方、复制提示词、试听实测音频 | 启动桌面端进入 **「模板与案例库」** 即可试听（采用 Scheme A 在线按需拉取并按 SHA-256 永久缓存至本机，安装包 **0 MB 音频**） |
| **本地生成（入门）** | NVIDIA 6–8 GB 显存 | 完整本地生成音乐、人声歌曲与影视 SFX（`INT4` + `--staged`） | 点右上角 **「引擎与设置」** → **「一键自动部署」**（内置 ModelScope / Hugging Face 与清华 PyPI 镜像；只装或修复 GPU 运行环境，用「引擎与设置 → 环境」里的 **「GPU 运行环境」**） |
| **本地生成（推荐）** | NVIDIA 10–16 GB 显存 | 高速高质量本地创作（`INT8` / `FP8`，30s 单窗仅需约 17–26s） | 同上，或直接选择 **「导入离线包」** 原地挂载已下载权重（免重复下载） |
| **本地生成（满血）** | NVIDIA 24 GB+ 显存 | 全精度 `BF16` 渲染与多轮批量精修 | 同上，设置页自动识别显卡并推荐最优精度 |

> **CLI 体检与部署**：如果你习惯终端，执行 `./tape-deck doctor` 可一键检查本地引擎、GPU 运行时与权重状态；执行 `./tape-deck deploy --source modelscope`（或 `huggingface`）即可完成自动部署。

> **软件更新**：有新版本时顶栏下方会出现提示，也可以在 **「引擎与设置 → 外观与常规」** 手动检查。Windows 安装版和 Linux AppImage 在你点击后下载并重启安装，会先等正在进行的任务结束；便携版 zip 和 tar.gz 只打开下载页。歌曲、设置和模型都保留。

### 2. 三大创作模式分工速查

V9.1 遵循 **渐进式披露（2 层原则）**：**「快速创作」** 与 **「音乐家」** 共享同一张焦点创作卡 **`ComposerBox`**，所有参数只有唯一数据源，切换模式无缝承接、零重复控件。

| 创作模式 | 定位与适用人群 | 核心界面形态 | 典型产出 |
| --- | --- | --- | --- |
| **快速创作（Quick Create）** | 零乐理创作者、短视频配乐、词作者、剪辑师 | 居中简洁双行 **`ComposerBox`** + 右侧最近作品，默认隐藏底层求解器 | 一句话生成 2 首 A/B 候选（纯音乐 / 人声歌曲 / 4 秒影视 SFX） |
| **音乐家（Musician）** | 游戏配乐师、编曲制作人、音频工程师 | 宽屏（`>= 900px`）默认三栏：**左 `ModuleLibrary`**（声音/色彩/曲式）+ **中 `ComposerBox` 延展整曲积木 & 主从段落编排** + **右 `Inspector`**（默认「最近作品」/ 对象属性 / 输出与渲染） | 五声道精准配器、分段动态推进、纯硬件 8-bit 循环、高阶求解器与 ABC 总谱精修 |
| **歌曲逆向（Reverse Audio）** | 手头有参考音频、想扒风格或做变奏/翻唱的创作者 | 3 步向导：拖入音频 → 本机 CPU（0 显存）MIR + ONNX 声学剖析与逐项「沿用」开关 → 三种改写策略与三大去向 | 忠实复刻、同风变奏、跨界混搭、SheetSage2 扒谱翻唱 |

### 3. 三套高对比界面主题

顶栏右上角可即时切换 **Dark Studio**（深色工作室，默认低眩光母带主题）、**Light**（高对比日间浅色）与 **SlassGear**（SG-03 示波器绿掌机硬件灵感暗色主题），并支持简体中文 / 英语一键切换与 90%–150% 界面缩放。

![三主题界面对照](manual/images/shared/10-themes-compare.webp)

---

<a id="quick-create"></a>
## 二、模式一：快速创作（Quick Create）

快速创作的核心是居中的双行 **`ComposerBox`**——**第 1 行管“做什么”（创作类型与音乐规格），第 2 行管“怎么出片”（抽卡数量、差异策略与生成按钮）**，底部紧贴播放器常驻图形化 **`StatusBar`** 实时反馈引擎与显存状态。

<a id="scene-1-lofi"></a>
### 场景 1 · 纯音乐氛围（Lofi）

![快速创作-纯音乐](manual/images/zh/01-quick-lofi.webp)

**界面标注逐项解析（①–⑥）**：
- **① 创作模式下拉与 `?` 帮助**：在 `纯音乐 / 歌曲 / 音效` 之间一键定调；点击紧邻的 `?` 气泡即可查看三种模式对歌词框、时长与写谱策略的通俗说明。
- **② 音乐描述输入框**：用自然语言写清「场景 + 风格 + 情绪 + 乐器氛围」；没灵感时点右上角 **「随机灵感」** 抽一句可听描述。支持直接拖入预设、案例、`.txt/.lrc` 歌词或参考音频。
- **③ 紧凑规格胶囊条**：依次包含 **预设胶囊**（点击打开双第一公民模板库）、**时长**（如 `90s`）、**曲速**（`66 BPM`）与 **调性/拍号**（`D 小调 · 4/4`）。保持默认即自动推断，需要精准对齐画面或节拍时再点选锁定。
- **④ 高级设置齿轮**：位于第 1 行最右侧，一键展开求解器、格式、先写乐谱等深度参数；**只要有任何参数偏离默认，齿轮右上角会立刻亮起就地红星 `*`**，随时提醒你当前处于自定义状态。
- **⑤ 第 2 行生成控制行**：左侧选择候选数量（`×1 / ×2 / ×4`）与差异策略（`稳健 + 灵感`：Take A `temp=0.95` 稳妥耐听，Take B `temp=1.10` 更具惊喜；或 `多种子抽卡` 独立随机探索），右侧点击主按钮 **「生成 2 首」**。下方随时可点「在音乐家中打开 →」无缝升舱细编。
- **⑥ 底部状态栏（`StatusBar`）+ 全局播放器（`PlayerDock`）**：上方窄条实时显示引擎 LED、GPU 显存迷你进度条、在线库同步状态、当前配方脉冲与 `* N` 偏离计数；紧贴其下的播放器支持波形拖拽与 **A/B 同时间点瞬切**。

#### 实测配方拆解：`08-lofi-tokyo-rain`（深夜东京雨窗 · 氛围 Lofi）

| 维度 | 实测规格与配器 |
| --- | --- |
| **硬参数** | `66 BPM` · `D minor` · `4/4` · `90s` · 纯音乐（`instrumental`） |
| **段落推进** | `Intro → Theme A → Solo Variation → Bridge → Theme A Reprise → Outro`（6 段） |
| **五声道配器** | 主奏：`distant muffled Rhodes electric piano` · 和声：`dreamy floating Rhodes maj7 voicings` · 低音：`soft warm rounded sub-bass` · 节奏：`feather-light brushed dusty snare` · 质感：`rain-like soft tape hiss` |
| **混音处理** | `gentle tape wow-and-flutter`、`vintage spring reverb`、`muffled low-pass high-cut lo-fi warmth` |
| **操作与听感要点** | 在快速创作保持默认参数即可出片；轻柔磁带颤音与弹簧混响营造雨夜暖意，无需动任何求解器即可获得适合专注编码/学习的松弛氛围。想要更快试听草稿，可将时长临时设为 `30s`（严格落在单 DiT 窗内，零接缝且最快）。 |

---

<a id="scene-2-vocal"></a>
### 场景 2 · 人声歌曲（中文古风女声）

![快速创作-人声歌曲](manual/images/zh/02-quick-vocal.webp)

**界面标注逐项解析（①–④）**：
- **① 切换至「歌曲」模式**：在 `ComposerBox` 第 1 行将模式下拉切换为 **「歌曲」**，创作卡自动展开结构化歌词区。
- **② 语种选择与「填入示例歌词」**：右上角锁定目标演唱语种（支持 30+ 语种，如 `中文`、`英文`、`日语`、`拉丁语` 等）；新手可直接点 **「填入示例歌词」** 或从预设胶囊载入带完整 10 段骨架的歌曲预设。
- **③ 分段歌词编辑框**：使用标准方括号标签（`[Intro]`、`[Verse 1]`、`[Pre-Chorus]`、`[Chorus 1]` 等）组织歌词，还可在方括号内加破折号写配器氛围提示（如 `[Intro - flowing guzheng arpeggio, airy bamboo dizi flute]`）。
- **④ 第 2 行生成控制行**：人声推荐保持 **`×2` + `稳健 + 灵感`**，一次对比两版唱腔气声与副歌情绪张力。

#### 实测配方拆解：`21-guofeng-vocal-zh`（中文国风抒情 · 温柔女声）

| 维度 | 实测规格与写作规范 |
| --- | --- |
| **硬参数** | `76 BPM` · `G major` · `4/4` · `135s` · 语种 `zh`（中文） |
| **完整 10 段骨架** | `Intro → Verse 1 → Pre-Chorus → Chorus 1 → Verse 2 → Pre-Chorus → Chorus 2 → Bridge → Final Chorus → Outro` |
| **核心配器与混音** | 主奏：`plucked guzheng melody`, `bamboo dizi flute` · 和声：`sweeping legato string ensemble` · 低音：`warm acoustic fretless bass` · 节奏：`soft modern acoustic ballad percussion` · 质感：`subtle wind-chime ripples` · 混音：`lush studio plate reverb`, `polished radio-ready pop mastering` |
| **写词 3 条黄金铁律** | 1. **字数均衡**：中文每行保持 **7–14 字**（英文 **4–8 音节**），单行过长会被模型赶拍加速唱完。<br>2. **完整写出重复副歌**：**严禁**写 `[Chorus x2]` 这类简写！引擎只唱你实际写出的歌词行，重复副歌与终副歌必须完整再写一遍。<br>3. **时长给足呼吸**：完整双副歌 + 桥段 10 段流行歌请设为 **120–150s**（本例 `135s`），若只给 `45s` 会导致歌词唱不完被硬截断。 |

---

<a id="scene-3-sfx"></a>
### 场景 3 · 影视音效 SFX（预告片重击）

![快速创作-影视音效](manual/images/zh/03-quick-sfx.webp)

**界面标注逐项解析（①–④）**：
- **① 切换至「音效」模式**：进入专属极速 SFX 管线——系统在底层**严格隔离并自动锁定**：`abc = False`（跳过乐谱规划，提速约 10×）、`lock_plan_caption = True`（防止 LM 把音效改写成带旋律的背景音乐）、`hissyfilter = 0`（保留完整瞬态高频细节）、`midpoint / 16` 求解器。
- **② Attack-Body-Tail 三段式包络描述框**：用纯声学材质词描述起音、主体与尾音，**严禁**出现 `melody`、`chord`、`BPM`、`song` 等音乐词。
- **③ 短时长胶囊**：影视 SFX 有效窗口为 `1.0–10.0s`（最常用 `1.5–6.0s`，本例 `4s`），不再占用 BPM 与调性控件。
- **④ 批量连抽生成按钮**：音效模式默认推荐 **`×4` 连抽**（单条约 4 秒出片），一次挑出最具冲击力的瞬态版本。

#### 实测配方拆解：`37-sfx-cinema-boom-braam`（好莱坞预告片低音重击 Braam）

- **三段式包络写法**：
  - **Attack（0–150ms 起音）**：`dramatic cinematic sub-bass boom transient`（极低频次声重击与金属撞击瞬间爆发）
  - **Body（主体能量）**：`dark cinematic brass braam resonance body` + `massive cinematic sub-bass impact boom`（厚重铜管 Braam 宏大共鸣）
  - **Tail（尾音衰减）**：`cinematic IMAX sub-bass weight and dark hall tail` + `single isolated one-shot SFX trigger, no rhythm loop` + `zero music melody, pure sound effect design`（干净落衰减收尾，无旋律残留）
- **出片即自动 DSP 后处理**：渲染完成后自动执行 **`-45 dBFS` 智能静音裁切**（保留 `15ms` 前置与 `80ms` 尾音留白）、**`5ms / 35ms` 防爆音边缘微淡化**与 **`-1.0 dBFS` 峰值归一化**，直接输出无削波 WAV 拖入剪辑软件时间线（也可用 CLI 一键跑：`./tape-deck sfx --preset 37-sfx-cinema-boom-braam --takes 4 -f wav`）。

---

<a id="musician"></a>
## 三、模式二：音乐家（Musician DAW）

当你需要把乐器分声道摆位、按段落设计配器递增、控制循环接缝或精细调节求解器与乐谱时，切换到顶栏的 **「音乐家」**。宽屏（`>= 900px`）默认展开左右双侧停靠工作台，所有修改都会实时反映到编译提示词与状态栏。

<a id="scene-4-musician-kage"></a>
### 场景 4 · 整曲积木 + 主从段落编排（8-bit KAGE 旗舰实例）

![音乐家模式-8bit KAGE 编曲](manual/images/zh/04-musician-8bit-kage.webp)

**界面标注逐项解析（①–⑤）**：
- **① 左侧积木素材库（`ModuleLibrary`）**：只保留纯粹的 3 个素材子页——**`声音`**（10 套乐团 + 163 乐器/音效积木，按 Lead / Harmony / Bass / Rhythm / Texture 分组）、**`色彩`**（19 种标准与民族/游戏调式、情绪、和声走向、氛围、混音 FX）与 **`曲式`**（9 套曲式蓝图与段落模板）。
  - **可拖 vs 仅点击严格区分**：左侧带 **`⋮⋮` 抓手** 的积木支持直接拖拽到「整曲积木」或任意段落（也可直接点 `+` 放入）；「一键变奏宏」与「曲式蓝图」等整体动作不配抓手，避免拖拽误操作。
- **② 中央焦点 `ComposerBox` 与延展整曲积木区（WHAT）**：上半部分与快速创作完全同源，向下以细分隔线自然延展出 **「整曲积木」**（影响整首曲子的基底音色、调式与混音）。
  - 末尾常驻 **虚线幽灵槽 `+ 添加新积木`**，点击即唤起快搜浮层（自动聚焦搜索 + 按当前乐团推荐 + 回车直加），右侧 **「复制积木词」** 可一键复制当前编译出的英文积木提示词。
- **③ 主从（Master-Detail）段落编排区**：位于整曲积木正下方、非音效模式默认展开，彻底消除旧版多列窄卡挤压：
  - **编排路线与循环开关**：顶部可切换 **`方式 ① · 自然阶段编排`**（默认，把段落积木汇入自然编曲弧线）或 **`方式 ② · 6 段写谱转纯器乐`**（先 `11s` 极速写 6 段 Vocal 总谱再确定性转纯器乐），右侧一键开关 **`循环模式 (Game Loop)`**（游戏循环 BGM 自动将重复惩罚调至 `1.18` 防鬼畜复读底线）。
  - **主条（`stage-row`）**：水平排列各段落标签（如 `Hook A1` / `Hook A2` / `Turnaround B` / `Loop Return`），显示各段积木数，支持点击切换、拖拽调整段落顺序，或直接把左侧积木拖到任意段落标签上。
  - **从面板（`active-stage-panel`）**：完整展示当前选中段落的积木胶囊、虚线幽灵槽 `+ 添加新积木`、阶段自定义提示词，以及复制段落积木词、旁通停用、复制、删除快捷按钮。
- **④ 右侧检查器（`Inspector`）**：包含 **`对象属性`** / **`输出与渲染`** / **`最近作品`** 三个标签。宽屏默认停留在 **`最近作品`**，开箱即可直接试听与 A/B 对比；当你点击任意段落或积木时自动切到 **`对象属性`** 显示其影响范围并支持单独旁通对比；点击齿轮或状态栏 `* N` 则直达 **`输出与渲染`**。
- **⑤ 底部图形化状态栏（`StatusBar`）**：从左到右依次呈现引擎 LED + GPU 显存进度条 + 在线库同步灯 → 当前配方摘要脉冲（`156 BPM · D 小调 · 55s · 14 积木 · 4 段`）→ 右区 `循环` / `乐谱` 徽章、`* N` 偏离计数与快捷键提示。点击任意区均可向上弹出不遮挡画布的详情浮层。

#### 旗舰实例拆解：`70-kage-cyber-ninja-8bit`（《赤影战士》三大风格变体）

在模板库或 `ComposerBox` 预设胶囊中选中 `70-kage-cyber-ninja-8bit`，无需切换页面即可在内联变体芯片间切换三套实测全部 `95.0–95.6 (S)` 的高分版本：

| 变体 ID（CLI `--variant`） | 调性 / 调式 / BPM / 时长 | 关键工程开关 | 声音特点与实测定位 |
| --- | --- | --- | --- |
| **`default`（原版 Stage 1 · K1）** | `D minor`（D 多利亚 + C♯ 导音）/ `156 BPM` / `55s` | `lock_plan_caption=True` · `loop_mode=True` · `nes-2a03-pure` | 还原 1990 红白机 2A03 纯干单声道 5 通道（50% 方波主奏 + 25% 和声琶音 + 量化三角波低音 + 15-bit LFSR 噪声脉冲），零现代底鼓与宽混响渗入，实测 `95.6 (S)`。 |
| **`@boss-phrygian`（暗夜 Boss · K2）** | `E minor`（E 弗里吉亚 + 日本平调子 ♭6）/ `150 BPM` / `55s` | `lock_plan_caption=True` · `loop_mode=True` · `nes-2a03-pure` | 保留纯干 5 通道 2A03 基因，切入 `Em-F-G-F-Em / Em-C-D-B7` 弗里吉亚紧迫进行与双声部巴洛克对位，一键化身高燃忍者 Boss 战，实测 `95.6 (S)`。 |
| **`@hd-stereo`（HD 轻立体声 · K3）** | `D minor`（D 多利亚 + C♯ 导音）/ `156 BPM` / `55s` | `lock_plan_caption=False` · `loop_mode=True` · `retro-chip-hybrid` | 解锁 `plan_caption`，允许双声部方波八度/三度和声、复古 DPCM 鼓与轻度立体声房润，呈现经典游戏 HD 重制原声合集听感，实测 `95.0 (S)`。 |

---

<a id="scene-5-migration"></a>
### 场景 5 · 曲式与时长变更的自动迁移保护（JRPG 王道循环）

![音乐家模式-曲式迁移确认](manual/images/zh/05-musician-migration.webp)

编曲中途大幅缩短时长或切换曲式蓝图（例如从 6 段完整曲式切到 4 段快速试听/游戏循环）时，Tape Deck 不会静默覆盖你精心摆好的段落积木，而是弹出强模态 **`DurationFormDialog`** 进行双栏确认。

**界面标注逐项解析（①–③）**：
- **① 当前曲式 vs 推荐/目标曲式双栏对照**：直观并排展示旧段落序列（如 `6 段：前奏 → 主题 A → 主题 B → 桥段 → 主题 A 再现 → 尾奏`）与目标序列（如 `4 段：前奏 → 主题 A → Climax → 尾奏`）及推荐时长区间。
- **② 三阶段自动迁移预告与缩段丢失警示**：
  - **Pass 1 · 同名精确匹配**：名称相同的段落（如 `Intro` → `Intro`、`Theme A` → `Theme A`、`Outro` → `Outro`）原样继承全部积木与自定义提示。
  - **Pass 2 · 同族语义映射**：按乐曲职能归族匹配（例如原 `Chorus` / `主题 B` 映射到目标 `Climax`，原 `Hook` 映射到 `Theme A`）。
  - **Pass 3 · 内容优先顺延**：对仍未匹配的目标空槽，优先承接原曲中包含积木的段落，最大化保留你的编曲成果。
  - **缩段明确警示**：当目标段数少于当前段数且存在无法迁入的积木时，上方橙色警示条会精确报出涉及的段落名与积木数量（例如「未匹配段落（桥段、主题 A 再现）中的 2 个积木将会丢失」），**且确认后仍可随时按 `Ctrl+Z` 一键完整撤销**。
- **③ 操作确认按钮**：可选择 **「确认切换曲式」**（执行智能迁移），或点击 **「取消」**（改时长场景下还支持「保留当前曲式」）维持原结构不变。

#### 实例参考：`64-jrpg-royal-road-overworld`（王道冒险原野 · JRPG 大地图循环）

- **硬参数与编排**：`112 BPM` · `G major` · `4/4` · `60s` · `loop_mode=True` · 4 段循环结构（`Hook A1 → Hook A2 → Turnaround B → Loop Return`）。
- **去好莱坞化的 JRPG 秘诀**：使用 `IV–V–iii–vi` 王道和声进行，配以独奏小提琴、16-bit SNES 铜管长笛、室内乐弦乐与竖琴、活跃八分音符电贝斯，并显式指定 `transparent JRPG chamber studio clarity, zero cinematic sub-boom`，彻底避免普通 AI 配乐常见的轰头电影次低音。在把它从 `60s` 4 段扩展为 `105s` 6 段大冒险版（或反之缩回 `30s` 试听版）时，`DurationFormDialog` 会自动守护你的段落积木不丢失。

---

<a id="scene-6-inspector"></a>
### 场景 6 · 输出渲染、就地红星 `*` 与先写乐谱（史诗管弦）

![音乐家模式-输出与高级设置](manual/images/zh/06-musician-inspector.webp)

点击 `ComposerBox` 第 1 行最右侧的 **齿轮图标**，或在右侧检查器切至 **「输出与渲染」**，即可集中掌控全部声学品质与工程开关。

**界面标注逐项解析（①–④）**：
- **① 三档生成质量选择器**：一键切换三大实测校准的 ODE 求解器档位（无需手动换算 NFE）：
  - **快速（`ab3 · 15`）**：16 NFE，约 **2× 提速**，适合快速试草稿、挑旋律种子；
  - **默认（`midpoint · 16`）**：32 NFE，官方平衡生产基准，瞬态清晰与渲染速度兼得；
  - **高（`euler50 · 50`）**：50 NFE（约 1.6× 耗时），高频泛音与交响弦乐质感最细腻，适合最终母带定稿。
- **② 就地红星 `*` 偏离提示与单项还原**：凡是被你改动、偏离出厂默认值的任何参数，其标题旁都会就地亮起高对比红星 **`*`**，并紧跟一个 **单项重置箭头**（点一下即可还原该项，不影响其他设置）；底部状态栏也会聚合显示 `* N`，并支持下方「全部恢复默认」。
- **③「先写乐谱 (`abc`)」开关与 V8.8+ 默认策略**：
  - **为什么 V8.8+ 默认关闭（`abc = False`）？** 经多轮同种子 GPU 对照实验验证，关闭 ABC 让 `music` 阶段（`temp=1.0, penalty=1.25`）端到端作曲时，多声部编曲织体更丰满自然，且彻底避免单声部 ABC 在低惩罚（`1.005`）下容易产生的机械复读瓶颈。
  - **什么时候需要手动开启 `abc = True`？** 当你需要生成后在 **五线谱 / 钢琴卷帘中手工改音符**、**按小节局部重录**、或对整曲进行 **精准移调（`score_semitones` / `score_octaves`）** 时，点开此开关即可（开启后显示红星 `*`）。此外，使用 **「方式 ② · 6 段写谱转纯器乐」** 或 **导入 `.abc` 乐谱 / SheetSage2 扒谱翻唱** 时系统会自动开启 `abc = True`，并在状态栏亮起 `乐谱` 徽章。
- **④ 输出文件格式与锁词开关**：支持切换无损 **`FLAC`**、无压缩 **`WAV`**、通用 **`MP3`** 与游戏引擎友好的 **`OGG`（Ogg Vorbis）**。展开下方高级参数还可开启 **`锁定编曲描述 (plan_caption_prompt)`**，禁止 Stage 1a LM 改写稀释你精心编写的配器与混音限定词（纯硬件 8-bit 芯片、专业 5 声道配器与影视 SFX 务必开启）。

#### 实例参考：`13-orchestra-epic-symphony`（史诗电影管弦乐团）

- **典型工程工作流（对应 `US-5` / `US-6`）**：
  1. 载入 `13-orchestra-epic-symphony`（`86 BPM` · `A minor` · `4/4` · `120s` · 6 段：`Atmospheric Intro → Motif A → Development → Quiet Breakdown → Grand Climax → Coda`）。
  2. **草稿挑种子**：先切到 **`快速（ab3 · 15）`** + `稳健 + 灵感` 生成 2 首，快速验证 6 段情绪递进是否到位。
  3. **精修定稿**：挑中最佳版本后锁定其 **`Seed`**，在检查器把生成质量切到 **`高（euler50 · 50）`**、输出格式设为无损 **`FLAC`**，即可在不丢失主旋律走向的前提下榨干铜管、定音鼓与教堂混响的高频泛音细节。

---

<a id="reverse-audio"></a>
## 四、模式三：歌曲逆向（Reverse Audio）

当你手头有一首喜欢的参考音频，想弄清它的速度、调式、段落起伏和配器，并在此基础上做复刻、变奏或跨界混搭时，切到顶栏 **「歌曲逆向」**。

![歌曲逆向模式](manual/images/zh/07-reverse-audio.webp)

**界面标注逐项解析（①–④）**：
- **① 步骤 1 · 参考音频**：拖入任意 `.mp3` / `.wav` / `.flac` / `.ogg` / `.m4a` / `.aac` 文件，或从「最近作品」/「模板与案例库」中一键选入（也可点右侧「换一首」替换）。
- **② 步骤 2 · 听出了什么（默认本机 CPU · 0 显存分析）**：
  - 默认使用内置 **`local-tagger`（PANNs MobileNetV2 ONNX + 12-TET 抛物线色度调式拟合 + Layer-1 MIR）**，**零显存占用**、毫秒级剖析出 **速度（BPM）**、**调性与中古/民族调式**（覆盖全部 19 种目录调式，甚至能听出 `含 #7 导音`）、**人声画像**（区分合唱/独唱/干湿声场，纯器乐零误报）、**段落起伏参考** 与 **配器标签**。
  - **逐项「沿用」开关**：速度、调、起伏参考、配器每一行右侧都有独立勾选框——**取消勾选的特质不会进入生成的配方与提示词**（例如你想保留配器但自己换节奏，直接关掉「速度」即可）。
  - 展开 **「更多分析」** 可按需调用本机 AI CLI 或 OpenAI 兼容多模态 Audio LLM（如 Qwen2-Audio / Qwen2.5-Omni）做深度语义精修，引擎优先级可在「设置」里拖拽排序。
- **③ 步骤 3 · 想怎么改（三种改写策略）**：
  - **忠实复刻**：最贴近原曲的速度、调式、配器与空间氛围，重新生成全新旋律；
  - **同风变奏**：保留核心律动与音色家族，在中段加入独奏或改写情绪起伏；
  - **跨界混搭**：保留参考曲的节拍与结构骨架，整套替换成另一套乐器/风格演绎（如把 8-bit 芯片翻奏成国风民乐或交响摇滚）。
  - 下方 **「细调」** 可展开修改匹配到的相似预设、时长与编译后的提示词。
- **④ 底部三大去向操作栏**：
  - **「生成 2 首」**：直接按当前设定出片；
  - **「送到音乐家细调」**：把反推结果转化为整曲与段落积木，送入音乐家 Master-Detail 工作台继续精编；
  - **「扒谱翻唱」**：调用本地 **SheetSage2** 模型从参考音频自动提取主旋律 ABC 总谱（自动启用 `abc = True`），配合移调/八度实现旋律保真翻唱。

### 实战对比与避坑指南：自由融合 8-bit vs 纯硬件锁词芯片

在逆向经典红白机音乐（例如 1990《赤影战士 / KAGE》或经典恶魔城 Boss 战）时，是否开启 **`lock_plan_caption`** 与 **`nes-2a03-pure`** 会带来截然不同的声学结果。下表对比同一原型家族的两首实测样本：

| 对比维度 | 对比 A：`03-8bit-boss-battle`（自由融合 8-bit） | 对比 B：`03-8bit-boss-battle@dungeon-locked`（纯硬件锁词芯片） |
| --- | --- | --- |
| **硬参数** | `154 BPM` · `E minor` · `75s` · 6 段 | `156 BPM` · `D minor` · `70s` · 4 段循环 |
| **锁词与循环** | `lock_plan_caption = False` · `loop_mode = False` · `retro-chip-hybrid` | **`lock_plan_caption = True`** · **`loop_mode = True`**（`p=1.18`）· **`nes-2a03-pure`** |
| **声学差异** | 允许 LM 自由发挥现代摇滚冲劲、宽动态打击感与适度立体声空间 | 严格锁定 12.5% 窄脉冲波 + 双声部巴洛克对位 + 高频 15-bit LFSR 噪声，单声道干声直出、通过 5 传感硬件纯度门禁（实测 `100.0 S`） |

**逆向实战 4 条避坑要点**：
1. **小心否定词陷阱**：想做纯干 8-bit 或纯原声民乐时，提示词中**切忌**写 `"no modern EDM, no acoustic drums, no dubstep"`——扩散模型容易被否定句里的名词反向触发！正确做法是正面描述硬件通道（`NES 2A03 50% pulse-wave lead, quantized triangle bass, 15-bit LFSR noise-channel ticks, raw dry monophonic output`）并开启 **`lock_plan_caption`**。
2. **核对倍频/半频 BPM**：高速芯片（150+ BPM）或半拍重音曲目偶尔会被逆向成半速（75–78 BPM），在步骤 2 看一眼速度是否需要乘 2，确认后再「沿用」。
3. **关系大小调核对**：如 C 大调与 A 小调共享音阶，若参考曲本身是小调悲壮感但反推落到了关系大调，手动在「细调」或音乐家调性胶囊改回目标小调即可。
4. **纯器乐翻唱想保原旋律**：`ACE-Music-V1-Flash` 本身没有原生参考音频直灌风格接口，因此 **「歌曲逆向（提取风格与配器）+ SheetSage2 扒谱翻唱（锁定主旋律 ABC）」** 是最可靠的原曲风格迁移组合。

---

<a id="library-and-works"></a>
## 五、模板与案例库、作品管理与三域 QA 质检

<a id="template-library"></a>
### 1. 双第一公民模板与案例库

顶栏整页 **「模板与案例库」** 与 `ComposerBox` 预设胶囊弹出的选单共享 100% 同源组件，让你「先听效果，再一键套用或混搭」。

![模板与案例库](manual/images/zh/08-template-library.webp)

**界面标注逐项解析（①–④）**：
- **① 双第一公民一级切页**：**`内置预设（67）`**（含 14 个内联子变体 = **81 套实测配方**，覆盖 75 套音乐 + 6 套影视 SFX）与 **`在线预设（52）`**（52 首带预计算 QA 与时间轴的实测音频案例）平权并列；右侧独立放置 **`入门组合`** 与 **`我的预设`**。一级页下方提供二级子筛选（如 `全部内置 / 精选推荐`、`全部在线 / 8 大风格 A/B 对比 / 曲式与循环精选`）。
- **② 左侧 8 大曲风分类导航**：包含 **`游戏 BGM`**、**`复古芯片 8/16-bit`**、**`Lofi 与松弛节拍`**、**`管弦乐团与影视配乐`**、**`流行、摇滚与人声`**、**`爵士、民谣与原声`**、**`国风世界与电子氛围`**、**`影视音效 SFX`**。左侧计数随当前标签与筛选实时联动。
- **③ 顶部 8 维情感色彩筛选条**：支持按 **`高燃热血`、`欢快明快`、`温暖治愈`、`沉静放松`、`东方诗意`、`怀旧梦幻`、`史诗宏大`、`暗黑悬疑`** 单行跨分类快速筛曲，配合右上角全局关键词搜索（支持搜索名称、流派、BPM、调性）。
- **④ 预设卡片与 Scheme A 在线缓存**：
  - 标注 **`积木配方`** 的卡片支持点击卡片内 **子变体芯片** 直接切换不同变体试听与套用（如图中 `55-guofeng-battle-epic` 的三个变体）；
  - 每张卡片均提供可折叠 **`提示词预览`**、一键 **`复制 Prompt`** 与 **`套用此模板`**（在音乐家模式下还提供 `+ 混搭` 叠加到当前画布）；
  - 也可直接在网页端免安装试听 [8 大风格 × 双提示词（16 首 A/B 实测样曲）](https://slassgear.com/tools/tape-deck/#showcase)。
  - **Scheme A 按需 SHA-256 缓存**：所有积木与配方本地秒开，试听音频优先从 `slassgear.com` 拉取并按 SHA-256 校验永久缓存到 `~/.tape-deck/music-library/audio/<sha256>.mp3`，下次离线也能秒播，且桌面安装包保持 **0 MB 音频体积**。

<a id="works-and-qa"></a>
### 2. 作品管理、双轨时间轴与三域 QA 后期闭环

所有生成的作品都自动保存在 **「作品」** 页，并完整记录生成时的配方、参数、种子、ABC 乐谱与声学体检报告。

![作品管理与三域QA](manual/images/zh/09-works-qa-post.webp)

**界面标注逐项解析（①–④）**：
- **① 作品组头、`A/B 对比` 与双轨同步时间轴（`TrackTimelineView`）**：
  - 同一次生成的两首或多首候选自动成组，标注 **`A 第A首 · QA 94.8 · S`** 等简洁徽章；点击右上角 **`A/B 对比`** 即可进入同时间点盲听对比。
  - 展开作品后，可拖拽的同步时间轴清晰呈现两条轨道：**轨道 A（实际 ABC 乐谱段落、小节数与和弦进行）** 与 **轨道 B（计划阶段配器与起伏参考）**，一眼看出生成结果是否忠实执行了编排。
- **② 三域可插拔 QA 体检面板**：
  - 每首作品在本地 CPU 自动完成 **100 分制声学质检**，按曲目类型路由至三大领域分析器：**常规音乐（`standard_music`）**、**8-Bit 硬件（`chiptune_hardware`）** 或 **影视 SFX（`film_sfx`）**。
  - 展示四维分项条（乐理与时长 / 工程与响度 / 语义与配器 / 声学与频谱）、关键工程指标（`RMS`、`Crest`、声场宽度、节奏密度、调式聚焦），以及闭环诊断栏（ABC 旋律健康度、低/中/高频能量比、ONNX 听到的曲风、8-Bit 5 传感硬件纯净度）。
  - **双层严重度设计**：只有真正的硬缺陷（如旋律塌缩、严重削波、纯芯片模式混入现代底鼓/宽混响）会触发硬否决封顶（`≤ 79.9 C`）；而 ABC 反单调或缺失 LFSR 打击乐仅给出琥珀色非阻断 `WARNING` 提醒，绝不误杀好听的作品。
- **③ 作品 `⋯` 后期闭环菜单**：
  - **`继续编辑`**：一键把这首作品的完整配方（描述、积木、段落、歌词、参数）还原回编辑器，并标出与当前画布的差异；
  - **`同种子再改`**：保留同一随机种子，只改你微调过的混音、质量或个别乐器；
  - **`从某处重做（Retake）`**：前半段满意、后半段跑偏时的神器——保留 `[0, 切点]` 原声前缀，仅从指定时间点（建议落在乐句/小节交界处）用新种子无缝重算后半段；原生编辑弹窗还支持 **区间替换 / 插入 / 裁剪 / 变奏重渲（Rerender）**；
  - **`用这份乐谱继续` / `看乐谱`**：在五线谱、钢琴卷帘或 ABC 源码中查看、改音符、移调，或一键 **「转纯音乐（保留主旋律）」**；纯 8-bit 作品还可一键调用零显存 **真 5 声道 NES 2A03 硬件波形合成器**（`< 1s` CPU 直出原味红白机硬件波形）；
  - **`分轨混音（Stems）`**：内置一键部署 `HTDemucs` 4 轨 / 6 轨（鼓、贝斯、人声、吉他、钢琴、其他）分轨器与混音台，支持独奏/静音/0–200% 音量调节并导出混音成品；
  - **`导出 MP4 视频`**：基于轻量 `ffmpeg`，无需额外 AI 模型，2–6 秒导出 720p/1080p **动态波形 / 频谱 / 纯黑屏 MP4** 直接发视频平台；
  - **`用作参考音频`**：一键把满意的作品送入「歌曲逆向」做下一轮风格衍生。
- **④ 全局底部 `PlayerDock`**：无论切到哪个页面播放都不会中断，提供 **`A/B 瞬切`**（播放中无缝在同一秒切听 A/B 两首）、波形进度拖拽、单曲循环与一键下载另存为。

---

<a id="user-stories"></a>
## 六、7 大核心用户故事与端到端实战场景（`US-1` ~ `US-7`）

下表完整覆盖 V9.1 从零基础新手到硬核音频工程师的 7 条端到端工作流，按你的角色直接对号入座：

| 编号 | 角色画像与目标 | 推荐模式 & 起始预设 | 端到端实战步骤 |
| :---: | :--- | :--- | :--- |
| **`US-1`** | **零乐理短视频创作者 / 普通爱好者**<br>用一句话在 1 分钟内生成 2 首高保真背景音乐并挑选导出 | 快速创作<br>`07-lofi-study-classic` | 1. 停留在默认 **快速创作** 居中双行 `ComposerBox`；<br>2. 输入一句「场景 + 氛围」（如深夜雨窗温暖 Lofi 学习节拍），保持「纯音乐」并确认状态栏引擎+显存就绪；<br>3. 点击第 2 行右侧 **「生成 2 首」**（需要更稳配器可先点预设胶囊选风格）；<br>4. 在「最近作品」与播放器用 **A/B 瞬切** 试听，导出 48 kHz 成品或点「继续编辑」细调。 |
| **`US-2`** | **独立游戏开发者（听觉先行）**<br>先试听成品案例，再一键载入画布做低门槛二次魔改 Remix | 快速创作<br>`01-8bit-virtuoso` | 1. 打开 **「模板与案例库」**，在「内置预设 / 在线预设」下按 8 大分类（含游戏 BGM）与 8 种情绪直接试听实测音频；<br>2. 选中 `01-8bit-virtuoso` 点击载入工坊（或混搭叠加到当前画布），参数与积木自动填入；<br>3. 在 `ComposerBox` 追加一句情绪改写或叠加一块「复古磁带饱和」积木（改动项自动亮红星 `*`）；<br>4. 生成 A/B 两版与原案例对比，满意后存为「我的自定义预设」。 |
| **`US-3`** | **原创词作者 / 自媒体音乐博主**<br>用引导式结构歌词快速听见咬字清晰、双副歌递进的人声 Demo | 快速创作<br>`21-guofeng-vocal-zh` | 1. 在 `ComposerBox` 第 1 行模式切至 **「歌曲」** 并选定语种（如 `中文`），载入 `21-guofeng-vocal-zh` 完整 10 段骨架；<br>2. 按 `[Intro]` / `[Verse 1]` / `[Pre-Chorus]` / `[Chorus 1]` … `[Outro]` 填写歌词，每行中文 7–14 字（英文 4–8 音节）；<br>3. 完整写出每次重复副歌与桥段（严禁 `[Chorus x2]`），时长设为 `135s`；<br>4. 生成双首对比主歌气声与副歌张力，导出 48 kHz 立体声成品。 |
| **`US-4`** | **影视预告片剪辑师 / 音效设计师**<br>5 秒内极速产出高瞬态、零削波、可直接入轨的 48 kHz 影视 SFX | 音乐家 / 快速创作<br>`37-sfx-cinema-boom-braam` | 1. 模式切至 **「音效」** 或从影视 SFX 分类载入 `37-sfx-cinema-boom-braam`（或运行 `./tape-deck sfx`）；<br>2. 保持极速 SFX 管线：`duration=3.5–4.5s`、`abc=False`（~10× 提速）、`plan_caption_prompt=True`（锁死非音乐声学）；<br>3. 按 Attack → Body → Tail 三段式包络微调材质描述；<br>4. 约 4 秒渲染完成，自动经 `-45 dBFS` 裁切、`5ms/35ms` 淡化与 `-1 dBFS` 峰值归一化直接入轨。 |
| **`US-5`** | **游戏配乐师 / 编曲制作人**<br>在时间轴编排整曲与各段落的配器、调式与混音，并清楚改动影响范围 | 音乐家<br>`13-orchestra-epic-symphony` | 1. 打开 **「音乐家」**，宽屏双侧栏默认展开；载入 `13-orchestra-epic-symphony` 并调整 `86 BPM / A minor / 4/4 / 120s`（改动亮红星 `*`）；<br>2. 在整曲积木放入乐团与 Aeolian/Phrygian 调式色彩定整曲基调；<br>3. 在下方主从段落区（`stage-row` + `active-stage-panel`）逐段拖入模块（如毛毡钢琴进 `[Atmospheric Intro]`，史诗圆号+定音鼓进 `[Grand Climax]`），在检查器「对象属性」单独停用模块试听对比；<br>4. 改时长或曲式时在 `DurationFormDialog` 确认迁移；生成两首在右侧「最近作品」对比后存为预设。 |
| **`US-6`** | **硬核音频工程师 / AI 音乐极客**<br>精细控制求解器 NFE、采样温度、种子与 ABC 乐谱，实现可复现工程交付 | 音乐家<br>`34-cyberpunk-synthwave` | 1. 在音乐家载入 `34-cyberpunk-synthwave`，点齿轮或检查器「输出与渲染」打开高级设置；<br>2. 草稿迭代选 **快速 `ab3`（15 步 = 16 NFE，~2× 提速）** + `稳健 (0.95) / 灵感 (1.10)` 筛选最佳旋律种子；<br>3. 保持默认 `abc=False` 获取最丰满编曲；需要改音符、按小节重录或移调时走两步法：① 锁 `seed` 并手动开启 `abc=True` + `plan_caption_prompt=True` 导出 `.abc`；② 注入修订后的 `score` + `score_semitones` 重渲；<br>4. 最终定稿切回默认 `midpoint`（32 NFE）或高档 `euler50`（50 NFE），保持 `cfg_scale=1.0` 输出无损 `FLAC` 并验收 QA。 |
| **`US-7`** | **手头有一首参考歌曲的创作者**<br>听出参考曲的速度、调、段落和配器，自由勾选沿用项后复刻、变奏或翻唱 | 歌曲逆向<br>任意本地音频 / 预设库 | 1. 打开 **「歌曲逆向」** 拖入参考音频（默认本机 CPU `local-tagger` 0 显存剖析；需要时在「更多分析」切 AI CLI 或多模态 API）；<br>2. 查看「听出了什么」，用每项右侧的 **「沿用」** 开关决定保留哪些特质；<br>3. 选改写策略：`忠实复刻` / `同风变奏` / `跨界混搭`；<br>4. 直接生成 2 首、送到音乐家细编，或点 **「扒谱翻唱」**（SheetSage2 自动启用 `abc=True`）；后半段跑偏时用作品菜单的 **「从某处重做（Retake）」**。 |

### 进阶彩蛋：超越流行歌的游戏人声 OST

Tape Deck 的人声引擎同样擅长电影级合唱与架空语声学编配，可直接从「游戏 BGM」分类加载以下两首实测标杆：
- **`76-soulsborne-latin-choir-boss`（终焉安魂曲 · 魂系 3/4 拉丁合唱 Boss）**：`126 BPM` · `D minor` · **`3/4` 拍（`timesignature=3`）** · `95s` · 6 段结构。以拟拉丁语 SATB 混声圣咏合唱搭配哥特管风琴、悲泣独奏小提琴、急促跳弓弦乐与宏大教堂混响，ONNX 实测精准识别为 `choir / liturgical-chant / wet-cathedral`。
- **`74-nier-conlang-vocalise`（废土混沌语 · 尼尔风空灵造语人声）**：`96 BPM` · `A minor` · `4/4` · `90s` · 6 段结构。用精心编排的诗意元音造语歌词配合空灵女高音、尼龙古典吉他、清透室内大提琴与废墟大教堂混响，营造跨纪元叙事游戏配乐氛围。

---

<a id="prompt-and-theory"></a>
## 七、提示词六层公式、乐理调式与曲式速查

### 1. 提示词六层黄金公式（推荐长度 220–550 字符）

按 **从宏观到微观** 顺序编写，权重最稳、配器不打架：

```text
[1. 精确子流派] + [2. 五声道乐器分工 (Lead/Harmony/Bass/Rhythm/Texture)] + [3. 人声或纯音乐边界]
+ [4. 情感色彩与能量弧线] + [5. 空间声场与画面氛围] + [6. 合成、混音与母带质感]
```

| 层级 | 推荐写法（具体可听） | 避坑写法 |
| --- | --- | --- |
| **1. 子流派** | `8-bit NES chiptune`, `late-night Tokyo lo-fi chillhop`, `Chinese guofeng wuxia`, `Nordic ritual neo-folk` | 只写 `nice music`、`electronic` |
| **2. 五声道分工** | 主奏 1–2 件主角（`plucked guzheng`, `NES 50% pulse-wave lead`）+ 和声 + 低音 + 节奏 + 微纹理 | 堆砌 15 件乐器不分主次 |
| **3. 人声边界** | 纯音乐明写 `instrumental` 且歌词框不填实词；人声写清性别/唱腔/动态（`breathy verse, belted chorus`） | 想要纯音乐却在歌词框填 `...` 占位符 |
| **4. 能量弧线** | `begins sparse and intimate, gradually swells into a triumphant climax, then resolves gently` | 自相矛盾：`slow calm ultra-aggressive` |
| **5. 空间氛围** | `rainy midnight window`, `cavernous cathedral hall`, `transparent JRPG chamber clarity` | 纯文学抽象隐喻，无声学对应物 |
| **6. 混音后期** | `warm analog tape saturation`, `vintage spring reverb`, `dry close-miked`, `tight sidechain compression` | 写无效词“无损 8K 顶级母带” |

### 2. 纯音乐 `[Section - Cue]` 括号标签的三层真相

基于上游 `ACE-Music-V1-Flash`（`lm/contract.py` & `stages.py`）源码实证，必须分清 **LM** 与 **DiT** 两个阶段的行为差异：
1. **在 LM 阶段**：只要 `# Lyric` 仅包含 `[Section]` 括号标签而无真实唱词，LM 会将其折叠为 `[Instrumental]`，因此**纯括号标签本身不会硬锁定纯音乐的宏观段数**。
2. **在 DiT 阶段**：引擎保留原始括号标签并设语言为 `zxx`，作为局部音色与织体软提示。**严禁在纯音乐标签下方填 `...` 或无意义字符**——那会破坏 `zxx` 状态并诱发乱飙人声！
3. **真正控制宏观曲式的三大杠杆**：① **人声模式真实歌词**（LM 保留并归一化段落标签）；② **`caption` 动态弧线 + 锁定 `plan_caption`**（音乐家模式会自动把你的段落积木编译进 `caption` 编排走向）；③ **显式注入 ABC `score`**（或启用「方式 ② · 6 段写谱转纯器乐」）。

### 3. 七大调式情绪矩阵速查

在 `keyscale` 硬锁定主调后，于提示词叠加调式关键词可精准塑形情绪（完整 19 种含东亚五声/平调子/都节/琉球/北欧/希贾兹/JRPG 王道进行见 [`docs/knowledge/07_WORLD_FOLK_AND_NONSTANDARD_SCALES.md`](knowledge/07_WORLD_FOLK_AND_NONSTANDARD_SCALES.md)）：

| 调式 | 音程公式 | 情绪色彩 | 典型曲风 | 推荐英文提示词片段 |
| --- | --- | --- | --- | --- |
| **伊奥尼亚 / 自然大调 (Ionian)** | `1-2-3-4-5-6-7` | 阳光明亮、温暖治愈、英雄开朗 | 现代流行、像素农场、8-bit 冒险、凯旋交响 | `bright Ionian major tonality, uplifting warm diatonic harmony` |
| **多利亚 (Dorian)** | `1-2-b3-4-5-6-b7` | 酷炫微甜、带希望的忧郁、都市丝滑 | 合成器波、酷爵士、Neo-Soul、忍者/迷宫 RPG | `modal Dorian groove, minor-with-bright-sixth sophisticated color` |
| **弗里吉亚 (Phrygian)** | `1-b2-b3-4-5-b6-b7` | 暗黑压迫、剑拔弩张、异域张力 | 高燃 Boss 战、悬疑惊悚、暗黑金属、沙漠史诗 | `tense Phrygian minor inflection, ominous flat-second boss tension` |
| **利底亚 (Lydian)** | `1-2-3-#4-5-6-7` | 梦幻漂浮、星际失重、魔法光辉 | 科幻宇宙原声、奇幻序曲、空灵氛围、治愈配乐 | `dreamy Lydian harmonic lift, floating raised-fourth magical wonder` |
| **混合利底亚 (Mixolydian)** | `1-2-3-4-5-6-b7` | 洒脱奔放、布鲁斯律动、公路自由 | 独立公路摇滚、Lofi 蓝调、Funk、夏日巡航 | `warm Mixolydian groove, laid-back flat-seventh bluesy drive` |
| **爱奥利亚 / 自然小调 (Aeolian)** | `1-2-b3-4-5-b6-b7` | 深沉厚重、哀伤叙事、赛博冷峻 | 史诗管弦、赛博朋克、雨夜钢琴、抒情慢歌 | `deep Aeolian natural minor, poignant cinematic emotional weight` |
| **五声音阶 (Pentatonic)** | `1-2-3-5-6` / `1-b3-4-5-b7` | 东方古韵、留白空灵、极易抓耳 | 中国国风古筝竹笛、日式尺八、凯尔特民谣、禅意 | `lyrical Eastern pentatonic melody, spacious traditional call-and-response phrasing` |

### 4. 七大曲式与小节-秒数换算速查

4/4 拍下小节数与目标秒数的精确换算公式（DiT 首窗为 **768 帧 = 30.72 秒**，设定 `30s` 单窗零接缝且最快）：

$$T = \frac{4 \times \text{Bars} \times 60}{\text{BPM}}$$

| 曲式蓝图 | 建议时长 | 段落数 | 段落流向 | 适用场景 |
| --- | :---: | :---: | :--- | :--- |
| **30 秒单窗快剪 / 音色试听** | `15–50s`（推荐 `30–35s`） | `2–4` | `Intro → Theme A → Climax → Outro` | 短视频卡点、音色验证与极速原型（`30s` 单 DiT 窗零接缝） |
| **游戏关卡循环 / Lofi BGM** | `60–90s`（循环 `30–95s`） | `4–6` | `Intro → Theme A → Theme B → Bridge → Reprise → Outro` | RPG 城镇/地牢、Lofi 学习（纯音乐靠 caption 弧线/循环模式驱动） |
| **完整双副歌 + 桥段流行单曲** | `120–150s` | `9–10` | `Intro → V1 → Pre → Ch1 → V2 → Pre → Ch2 → Bridge → Final Ch → Outro` | 完整中英文人声流行与国风抒情（务必完整写出每次副歌） |
| **燃向摇滚 / 动漫 OP** | `90–120s` | `7–8` | `Intro Hook → V1 → Pre → Ch1 → Guitar Solo → Bridge → Final Ch → Outro` | 高燃动漫 OP、独立摇滚、朋克与吉他 Solo 推进曲目 |
| **电影原声 / 交响大弧线** | `105–180s` | `5–6` | `Atmospheric Intro → Motif A → Development → Quiet Breakdown → Grand Climax → Coda` | 史诗交响、奇幻冒险序曲、北欧弦乐与科幻管风琴 |
| **双 Drop 电子舞曲 / 合成器波** | `105–150s` | `7` | `Intro Beat → Build-Up 1 → Drop 1 → Breakdown → Build-Up 2 → Final Drop → Outro` | Deep House、Synthwave、俱乐部舞曲（配侧链抽吸） |
| **影视短音效 / 拟音包络** | `1.0–10.0s`（推荐 `1.5–6.0s`） | `1–2` | `Attack (0–150ms) → Body (材质能量) → Tail (自然衰减/截止)` | 预告片 Braam、Riser（`sfx-transition`）、Whoosh、爆破与科幻能量 |

---

<a id="engine-and-qa"></a>
## 八、引擎核心参数、三域 QA 实测基准与权威参考来源

### 1. ACE-Music-V1-Flash 18 项核心参数速查表（V9.1 默认校准）

| 参数名 | 层级 | V9.1 默认值 | 范围 | 核心作用与调参建议 |
| --- | :---: | :--- | :--- | :--- |
| **`duration`** | 核心 | `30s`（单窗）/ `90–120s`（完整） | `1.5s – 600s` | 总秒数；`30s` 落在 768 帧单窗零接缝最快，完整人声 `120–150s`，SFX `1.5–6.0s`。 |
| **`bpm`** | 进阶 | `Auto`（预设锁 `60–166`） | `40 – 240 BPM` | 硬写入 Stage 1a YAML Plan，优先级高于提示词软文本。 |
| **`keyscale`** | 进阶 | `Auto`（如 `C major` / `D minor`） | 12 大调 / 12 小调 | 硬锁定主调防止中段跑调，可与提示词中古/民族调式叠用。 |
| **`timesignature`** | 进阶 | `4`（4/4 拍） | `3` / `4` / `6` | 决定小节重音分组：流行/电子 `4`、华尔兹/魂系合唱 `3`、叙事民谣 `6`。 |
| **`sampler`** | 进阶 | **`midpoint`**（默认 16 步） | `midpoint` / `ab3` / `euler50` / `euler` / `euler16` | 三档质量一键联动：快速 `ab3/15`（16 NFE，~2× 快）、默认 `midpoint/16`（32 NFE）、高 `euler50/50`（50 NFE）。 |
| **`steps`** | 进阶 | `16`（`midpoint`）/ `15`（`ab3`）/ `50`（`euler50`） | `12 – 50` | 与求解器决定 NFE：`midpoint=2×steps`、`ab3=steps+1`、`euler=steps`。切质量档自动匹配。 |
| **`cfg_scale`** | 进阶 | **`1.0`** | `1.0 – 2.0` | Flash 蒸馏权重校准值；**切忌拉高到 5–7**，否则高频金属失真。 |
| **`plan_caption_prompt`** | 进阶 | `True`（专业/SFX）/ `False`（自由） | `True` / `False` | 开启后禁止 LM 改写用户编写的 `plan_caption`，纯音乐结构弧线、纯硬件芯片与影视 SFX 必备。 |
| **`abc`** | 进阶 | **`False`（V8.8+ 默认关闭）** | `True` / `False` | 默认关闭以获丰满编曲与防机械复读；需改音符/小节重录/移调时手动开启，方式 ② 与导入 `.abc` 自动开启，SFX 强制关闭。 |
| **`sampling_plan`** | 进阶 | `temp=1.0, top_k=30, top_p=0.9, pen=1.0, win=0` | 官方默认 | 控制 Stage 1a YAML Plan 随机性；硬参数始终优先，建议保持默认。 |
| **`sampling_abc`** | 进阶 | `temp=0.7, top_k=30, top_p=0.9, pen=1.005, win=100` | 官方默认 | 较低温度确保 ABC 记谱法语法与拍号合法；勿拉高至 `1.1+`。 |
| **`sampling_music`** | 进阶 | `temp=1.0, pen=1.25`（常规）/ `1.18`（循环）/ `1.2`（SFX）, `win=50` | `temp 0.80–1.15` / `pen 1.00–1.60` | 控制 25 tok/s 语义音乐 Token 的创意发散与 2 秒窗局部重复抑制。 |
| **`loop_penalty`** | 进阶 | **`1.25`**（常规）/ **`1.18`**（循环模式） | `1.00 – 1.60` | 映射到 `sampling.music.penalty`；循环模式守住 `1.18` 防卡顿底线，显式设定始终保留。 |
| **`hissyfilter`** | 进阶 | **`0.25`**（已装权重时常规音乐自动开）/ `0`（关） | `0.0 – 1.0` | 解码后神经高频去嘶声；8-bit 芯片与影视 SFX 自动跳过，想保留原始 Lo-fi 底噪传 `0`。 |
| **`output_target_lufs`** | 进阶 | `-16.0 LUFS / 48 kHz Stereo` | ITU-R BS.1770 | 与 Apple Music 一致且留足余量；影视 SFX 由内置 DSP 统一至 `-1 dBFS` 峰值。 |
| **`seed`** | 进阶 | `Random`（支持 Twin-Seeds A/B） | 任意非负整数 | 90% 满意差旋律先换 2–3 个 seed；旋律极佳改配器/升质量时锁死 seed。 |
| **`retake`** | 进阶 | `POST /api/sessions/{id}/retake` | `2s ~ (时长-2s)` | 保留 `[0, cut_seconds]` 前缀，仅重采切点之后段落；切点落乐句/小节交界处最自然。 |
| **`score`** | 进阶 | `score + score_semitones + score_octaves` | 半音 `-12..+12` / 八度 `-2..+2` | 显式注入 ABC 总谱（手工或 SheetSage2 扒谱），绕过 LM Stage 2 锁定旋律与宏观段数并支持移调。 |

### 2. 八条静态与声学 QA 质检规则（`QA-1` ~ `QA-8`）

| 规则 | 检核内容 | 硬阈值 / 通过标准 | 命令行入口 |
| :---: | :--- | :--- | :--- |
| **`QA-1`** | Tier 1 零 GPU 静态目录与双语零冲突审计（81 配方、10 乐团、163 积木、30 混音、52 案例 SHA-256） | `100 / 100`（0 errors） | `./tape-deck qa check-static` |
| **`QA-2`** | Tier 2 零 GPU 提示词 Linter（拦截 `[Chorus x2]`、矛盾词、纯芯片现代触发词）与 6 维控制消融 | Lint `>= 80`（目录 81/81 满分 `100`）；消融 `6/6 PASS` | `./tape-deck qa check-prompt "<prompt>"` |
| **`QA-3`** | Tier 3 单例门禁与全量 81 配方（67 主原型 + 14 变体）100 分真实 GPU 声学回归 | `81/81 PASS`（单项 `>= 90`，均分 `>= 95`） | `./tape-deck qa check-case --id <preset-id>` |
| **`QA-4`** | 影视 SFX 三段包络与自动 DSP 规范（`abc=False`、`lock_plan_caption=True`、`-45 dBFS` 裁切） | `>= 90 / 100`，Peak `<= -1.0 dBFS`，0 clicks | `./tape-deck qa check-case --id 37-sfx-cinema-boom-braam --generate` |
| **`QA-5`** | Tier 4 桌面端 TypeScript 严格编译与 Electron Playwright E2E 回归 | `100% PASS`（0 TS errors） | `npm --prefix desktop run build && npm --prefix desktop test` |
| **`QA-6`** | Rule 8 内置 CPU PANNs MobileNetV2 ONNX 乐器识别与 12-TET 风格逆向门禁 | ONNX `>= 88 / 100`（min `>= 75`, FP `<= 1`）；Fallback `>= 80` | `./tape-deck qa check-reverse` |
| **`QA-7`** | Rule 6 三域可插拔 QA 与 5 传感复古芯片硬件纯净度门禁 + 真 5 声道 NES 2A03 合成器 | 纯芯片 `>= 85`（`20–75Hz<=5%`, `35–95Hz<=8%`, `spike<=0.170`, `side/mid<=0.050`）；LFSR `sfm_burst>=0.20`（仅 WARNING） | `./tape-deck nes-render <score.abc> -o out.wav --drums full_5ch_dpcm --qa` |
| **`QA-8`** | Rule 6/10 ABC 反单调非阻断 WARNING 标准（45 首纯器乐语料分位数标定） | 仅 WARNING（扣分上限 `-6.0`，永不触发 fatal）：和弦 `>=2`、不重复小节 `>=35%`（循环 `25%`）、空拍 `<=25%`、同 2 小节 `<4×`（循环 `<6×`） | `./tape-deck qa check-case --id 70-kage-cyber-ninja-8bit --json` |

### 3. 三域实测硬件基准摘要（NES 2A03 真机标杆对照）

Tape Deck V8.6+ 的芯片硬件 QA 直接以 **1990 NES 2A03 真机录音** 为标尺，精确拦截现代底鼓与宽立体声渗入，同时保证无鼓 3 通道等合理创作只发提醒不误杀：

| 对照样本 | 20–75 Hz 底鼓 | 35–95 Hz 主体 | 低频瞬态 `spike` | 单声道 `side/mid` | LFSR `sfm_burst` | 实测结论 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| **真 1990 NES 2A03 · Stage 1（硬件参考）** | `2.3%` | `2.8%` | `0.126` | `0.000` | `0.393` | **`100.0 S · 真机标杆`** |
| **真 1990 NES 2A03 · Boss 战（硬件参考）** | `2.2%` | `3.1%` | `0.119` | `0.000` | `0.336` | **`100.0 S · 真机标杆`** |
| **真 5 声道 NES 2A03 合成 · Stage 1（Tape Deck）** | `0.2%` | `0.8%` | `0.090` | `0.000` | `0.445` | **`100.0 S · 纯净通过`** |
| 无鼓 3 通道基线（缺失 LFSR 噪声鼓） | `0.1%` | `0.6%` | `0.067` | `0.000` | `0.060` | **`100.0 S · 仅提醒 (WARNING)`** |
| 旧版 AI · K1（底鼓瞬态 + 立体声渗入） | `3.1%` | `6.5%` | `0.210` | `0.185` | `0.511` | `76.9 B · FAIL（拦截）` |
| 旧版 AI · K2（重度现代底鼓 + 宽混响） | `14.2%` | `21.6%` | `0.227` | `0.244` | `0.414` | `28.0 F · FAIL（拦截）` |

> **45 首纯器乐 ABC 语料分布参照**：中位数为 **5 种和弦**、**64.4% 不重复小节率**、**7.5% 空拍小节率**（佳作 K1 为 5 和弦 / 61.1% / 0% 空拍；单调样例 K2 为 1 和弦 / 22.9% / 28.6% 空拍并触发 WARNING）。`drone / ambient / ritual / zen` 与影视 SFX 自动豁免反单调检查。

### 4. 权威参考来源与进阶仓库文档

#### 仓库内进阶文档
- **深度提示词与源码机制**：[`docs/MUSICIAN_HANDBOOK.md`](MUSICIAN_HANDBOOK.md)
- **桌面端信息架构与 Calm-UI 规范（V9.1）**：[`docs/DESIGN_INFORMATION_ARCHITECTURE.md`](DESIGN_INFORMATION_ARCHITECTURE.md)
- **专题知识库（9 篇全集，含东亚/北欧非标调式、游戏 OST 音乐学、纯音乐结构实证）**：[`docs/knowledge/README.md`](knowledge/README.md)
- **质检方法论、硬门禁规范与实测总成绩单**：[`docs/QA_METHODOLOGY.md`](QA_METHODOLOGY.md) · [`docs/QA_SPEC.md`](QA_SPEC.md) · [`docs/QA_REPORT.md`](QA_REPORT.md)

#### 20 项外部权威参考索引
- **官方模型与仓库**：[ACE-Music-V1-Flash (Hugging Face)](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash) · [ACE-Music-V1-Flash (GitHub)](https://github.com/ACE-Music/ACE-Music-V1-Flash) · [Comfy-Org Checkpoints](https://huggingface.co/Comfy-Org/ACE-Music-V1-Flash)
- **记谱与响度国际标准**：[ABC Music Notation Standard v2.1](https://abcnotation.com/wiki/abc:standard:v2.1) · [ITU-R BS.1770](https://www.itu.int/rec/R-REC-BS.1770) · [EBU R128](https://tech.ebu.ch/loudness) · [Spotify Loudness Normalization](https://artists.spotify.com/help/article/loudness-normalization) · [Apple Digital Masters (-16 LUFS)](https://www.apple.com/apple-music/apple-digital-masters/)
- **AI 音频评测与 UX 范式**：[Fréchet Audio Distance (FAD, 2019)](https://arxiv.org/abs/1812.08466) · [Large-Scale CLAP (2023)](https://arxiv.org/abs/2211.06687) · [NN/g Progressive Disclosure](https://www.nngroup.com/articles/progressive-disclosure/) · [Suno Simple vs Custom UX](https://suno.com/)
- **音频分析、MIR 与转谱生态**：[m-a-p / SheetSage2](https://huggingface.co/m-a-p/SheetSage2) · [vLLM Multimodal Audio Inputs](https://docs.vllm.ai/en/latest/features/multimodal_inputs.html) · [Qwen2-Audio-7B-Instruct](https://huggingface.co/Qwen/Qwen2-Audio-7B-Instruct) · [Qwen2.5-Omni-7B](https://huggingface.co/Qwen/Qwen2.5-Omni-7B) · [LP-MusicCaps (2023)](https://arxiv.org/abs/2307.16372) · [Beat This! (ISMIR 2024)](https://arxiv.org/abs/2407.21658) · [librosa Docs](https://librosa.org/doc/latest/index.html) · [Essentia (UPF MTG)](https://essentia.upf.edu/)
