# 01 · ACE-Music-V1-Flash 官方引擎架构、求解器数学与提示词契约指南

> 本文档整理并核验了 **`ACE-Music/ACE-Music-V1-Flash`** 官方发布规格与本地运行态源码（`acemusic/solver.py`、`/api/info`、LM/DiT 管线契约），为 Tape Deck 的专业调参、SFX 加速及高分质检提供精确的工程依据。
>
> **官方来源**：
> - Hugging Face 模型页：[ACE-Music/ACE-Music-V1-Flash](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash)
> - GitHub 官方代码库：[ACE-Music/ACE-Music-V1-Flash](https://github.com/ACE-Music/ACE-Music-V1-Flash)
> - ComfyUI 官方权重仓库：[Comfy-Org/ACE-Music-V1-Flash](https://huggingface.co/Comfy-Org/ACE-Music-V1-Flash)

---

## 一、官方三段式推理流水线（Pipeline Architecture）

`ACE-Music-V1-Flash` 是一个面向高保真音乐与声音合成的**多阶段混合生成引擎**，原生支持最长 **10 分钟（600 秒）**连续立体声生成与 **30+ 语种**人声演唱，输出 **48 kHz 立体声**音频：

```text
用户输入: Caption (声学描述) + Lyrics (结构标签 / 歌词) + 硬约束 Metas
   │
   ▼  Stage 1: Qwen3.5 2B Looped LM (loop_depth = 2)
      ├─ 1a. YAML Plan 规划: 生成并校验 {bpm, keyscale, timesignature, duration, language, caption}
      ├─ 1b. [可选] ABC 记谱法总谱 (abc=True): 显式规划主旋律、和弦与小节推进
      └─ 1c. 语义音乐 Token 序列: 以 25 tokens/sec（25 Hz）生成全曲高层音乐表征
   │
   ▼  Stage 2: 2B DiT Flow Matching Solver (启用 --fixed-window 时 dit_window_frames = 768)
      ├─ 结合 YAML Plan + 原始 Lyrics 标签 + 25 Hz 音乐 Token
      ├─ 启用 --fixed-window 时单渲染窗 768 帧（WINDOW_FRAMES = CONTEXT(256) + HOP(512) = 30.72 秒 @ 25 Hz），超长曲目通过滑动窗口无缝衔接
      └─ 使用 ODE 求解器 (midpoint / ab3 / euler / euler16 / euler50) 积分还原声学潜变量
   │
   ▼  Stage 3: 48 kHz Stereo Audio Decoder + Loudness Normalization
      └─ 解码为 48 kHz 双声道波形，并自动统一响度至 output_target_lufs = -16.0 LUFS
```

### 关键架构规格速查表

| 核心参数 / 规格 | 官方核验值 | 工程意义与实战影响 |
| --- | --- | --- |
| **语言与规划骨干** | `Qwen3.5 2B Looped LM` (`loop_depth=2`) | 通过循环层深增强跨小节记忆与长程曲式规划能力 |
| **最长支持时长** | 最高 `600s`（10 分钟） | 覆盖短视频、完整双副歌流行、电影配乐与交响乐章 |
| **人声多语种** | `30+` 语种（含 `zh` / `en` / `ja` / `ko` 等） | 推荐「英文声学 Caption + 目标语种 Lyrics」以获最高音质与发音清晰度 |
| **语义 Token 速率** | `25 tokens/sec`（25 Hz） | 决定 DiT 时间轴分辨率：768 帧恰好对应 `30.72s` 单窗 |
| **DiT 渲染窗口** | `dit_window_frames = 768`（启用 `--fixed-window` 时） | `WINDOW_FRAMES = CONTEXT(256) + HOP(512) = 768` 帧（30.72s @ 25 Hz）；启用 `--fixed-window` 时 `duration ≤ 30s` 在单窗内一次完成，零接缝且耗时最低 |
| **Flash 蒸馏 CFG** | `cfg_scale = 1.0`（默认） | Flash 为蒸馏权重，`1.0` 即已具备极强条件遵循；无需像常规扩散模型盲目拉高到 `7.0` |
| **目标输出响度** | `output_target_lufs = -16.0` | 贴合 Apple Music / 广播安全标准（详见 [02 · 响度标准](02_MUSIC_THEORY_AND_ARRANGEMENT.md#五响度标准与-ai-音频客观质检规范)），留有充足峰值余量 |
| **音频采样率** | `48 kHz` Stereo | 原生满足影视剪辑（48 kHz 视频工程标准）与音乐发行需求 |

---

## 二、DiT Flow Matching 求解器数学对比（已核验 `acemusic/solver.py`）

DiT 阶段通过数值 ODE 求解器在时间 $t \in [0, 1]$ 上积分速度场 $v_\theta(x_t, t)$。不同求解器的**模型前向计算次数（NFE, Number of Function Evaluations）**直接决定渲染耗时与声学细节稳定度：

| 求解器 (`sampler`) | 数值阶数与算法 | 默认步数 (`steps`) | 精确 NFE 公式与次数 | 实测特点与推荐场景 |
| --- | --- | --- | --- | --- |
| **`midpoint`**（上游引擎默认 / Tape Deck V7.4 默认档 & SFX 默认） | 2 阶显式中点法（Runge-Kutta 2nd order） | `16` | `2 × steps` = **32 NFE** | **稳定性高、速度均衡（Tape Deck V7.4 音乐默认档 `default` & 影视 SFX 隔离默认）**；在每步中点额外评估一次斜率，有效抑制相位伪影与瞬态发糊，兼顾出曲效率与录音棚级成品率 |
| **`ab3`**（Tape Deck V7.4 快速档 `fast`） | 3 阶 Adams-Bashforth 多步法 | `15`（`default_steps=15`） | `steps + 1` = **16 NFE**（第 0 步用 2-eval midpoint 启动，第 1..14 步每步 1 eval） | **约 2× 速度提升（Tape Deck V7.4 快速档 `fast`）**且保持高保真；第 0 步以 2 次评估的中点法启动以建立初始斜率，第 1..14 步复用历史导数仅需每步 1 次评估（`2 + 14 = 16 NFE`），非常适合快速创意试听、批量抽卡与实时工作流 |
| **`euler`**（别名） | 1 阶前向欧拉法（可自定义步数别名） | 依 `--steps`（默认同 `euler16` / `euler50` 族） | `steps` = **`steps` NFE** | 1 阶欧拉求解器的通用别名，便于按自定义 `steps` 进行消融实验或与 `euler16` / `euler50` 预设档位对照 |
| **`euler16`** | 1 阶前向欧拉法（快速档） | `16` | `steps` = **16 NFE** | **极速草稿预览**；结构与旋律走向可靠，但极高频空气感与复杂混响尾音略逊于 `ab3` / `midpoint` |
| **`euler50`**（Tape Deck V7.4 高质量档 `high`） | 1 阶前向欧拉法（精细档） | `50` | `steps` = **50 NFE** | **高密度细分积分（Tape Deck V7.4 高质量档 `high`，曾为 V7.3 默认）**；耗时约为 `midpoint` 的 ~1.6×，显著提升管弦泛音、人声细节、芯片瞬态与混响衰减清晰度，桌面端可通过「生成质量：高」或手动求解器下拉框一键启用 |

### 上游引擎默认参数 vs Tape Deck V8.8 工作室三档质量与默认参数（音乐与 SFX 严格隔离）

上游 `ACE-Music-V1-Flash` / `acemusic` 以 `midpoint / 16`（32 NFE）与 **`abc = False`** 为均衡生产基准；**Tape Deck V8.8** 结合受控同种子 GPU 消融结论，保留 **三档生成质量（`--quality {fast,default,high}`：快速 `ab3/15`、默认 `midpoint/16`、高 `euler50/50`，支持下方手动覆盖显示 `Custom`）**，并**恢复上游 `abc = False` 默认**（避免单声部 ABC 阶段在 `temp=0.7, penalty=1.005` 下引发的复读瓶颈；需要五线谱编辑/移调或启用 Vocal-to-Ins 时按需/自动启用），同时将 Game Loop Mode 重复惩罚底线提升至 **`1.18`**（守住 `>= 1.15` 防卡顿底线且永不覆写显式 `1.2`），并对 8-bit 芯片自动跳过 `hissyfilter`：

| 参数维度 | 上游 `acemusic` 引擎默认 | Tape Deck V8.8 **音乐模式默认（含三档质量）** | Tape Deck V8.8 **影视 SFX 模式（严格隔离）** |
| --- | :---: | :---: | :---: |
| **`sampler / steps`（三档质量）** | `midpoint / 16` (32 NFE) | 默认 **`midpoint / 16`** (`default`, 32 NFE)；可选 **`fast`** (`ab3/15`, 16 NFE) / **`high`** (`euler50/50`, 50 NFE) 或手动 `Custom` 覆盖 | **`midpoint / 16`** (32 NFE，不受 `--quality` 影响，守护宽频瞬态) |
| **`abc`（先写总谱）** | `False`（需显式开启） | **`False`**（遵循上游默认，端到端 `music` 阶段 `temp=1.0, penalty=1.25` 作曲更丰满且显著降复读；导入乐谱 / Vocal-to-Ins / CLI `--abc` 自动或按需开启） | **`False`**（全部 6 套 SFX 预设，杜绝乐音并提速 ~10×） |
| **`music.penalty` (`loop_penalty`)** | `1.2` | **`1.25`**（开启 Game Loop Mode 时调整为 **`1.18`**，高于 `1.15` 防复读底线，显式覆盖如 `1.20` 始终保留） | **`1.2`** |
| **`hissyfilter`** | `0`（关闭） | **智能 `0.25`**（检测到本机已安装时对常规音乐自动开 `25%`；8-bit 芯片/未安装或显式设 `0%` 时关闭） | **`0`**（强制关闭，保留爆破/风声/拟音高频宽带噪声） |
| **`lock_plan_caption`** | `False` | 按预设决定（原有 `01`–`04` 为 `False`，`safe-vs-creative` Take A 不再强制改写为锁词；锁词 8-bit `61`–`63` 为 `True`） | **`True`**（防止 LM 把音效改写成歌曲） |

> **选型黄金法则**：
> - **Tape Deck V8.8 音乐开箱即用**：默认 **`midpoint / 16`（默认档）** + **`abc = False`** + `loop_penalty = 1.25`（循环模式 `1.18`）+ 智能 `hissyfilter = 0.25`（8-bit 自动 `0`）在速度、防复读与复调音质之间取得最佳平衡；需要导出/编辑 `.abc` 乐谱、移调或按小节局部重录时打开「先写乐谱」（CLI `--abc`），追求极致管弦泛音与终版母带时切到 **高档（`--quality high` → `euler50 / 50`）**。
> - **影视 SFX**：始终保持隔离默认（`midpoint / 16` + `abc = False` + `hissyfilter = 0` + `lock_plan_caption = True`）。
> - **蒸馏权重 `cfg_scale` 提示**：Flash 权重默认 `cfg_scale=1.0`。微调至 `1.1–1.5` 可略微增强局部风格贴合，但超过 `2.0` 容易导致高频金属味、压缩感过重或声学过饱和。

---

## 三、LM 三阶段采样默认参数（已核验 `/api/info`）

`Qwen3.5 2B Looped LM` 在同一条推理链中顺序完成 **Plan → ABC → Music Tokens** 三个子阶段，每个子阶段拥有独立的核采样（Top-K / Top-P）与重复惩罚配置：

| 子阶段 | `temperature` | `top_k` | `top_p` | `penalty` | `window` | 阶段行为与调优建议 |
| --- | :---: | :---: | :---: | :---: | :---: | --- |
| **`plan`**（YAML 编曲计划） | `1.0` | `30` | `0.9` | `1.0` | `0` | 规划元数据与编曲蓝图；通常由硬参数（`bpm`/`keyscale`/`duration`）直接锁定，无需手动调采样 |
| **`abc`**（ABC 乐谱总谱） | `0.7` | `30` | `0.9` | `1.005` | `100` | 较低温度确保音阶、拍号与和弦语法严格合法；微弱 `1.005` 惩罚防止乐谱陷入死循环 |
| **`music`**（25 Hz 语义 Token） | `1.0` | `100` | `0.95` | `1.2` | `50` | 较宽词表采样赋予音乐丰富表达力；`penalty=1.2` + `window=50`（2 秒窗）抑制局部机械复读 |

### 关键调参经验
- **Tape Deck V8.8 音乐重复惩罚默认 `1.25`（对比上游 `1.2`）与循环底线 `1.18`**：略微抬高 `music.penalty` 至 `1.25` 可更有效抑制中后段旋律机械复读；当开启 **Game Loop Mode（`loop_mode=True`）** 时，Tape Deck 将默认惩罚调整至 **`1.18`**（严格守住 `>= 1.15` 防卡顿底线，修复早期 `1.05` 引发的 14× 复读塌缩，且显式传入值如 `1.20` 始终保留不被覆写）。
- **切勿拉高 `sampling.abc.penalty`**：GPU 实测表明，将 `abc.penalty` 提至 `1.08–1.15` 会惩罚 ABC 文本语法自身的高频字符（`|`、时值数字、`z`），导致总谱截断至 0–5 小节。因此日常创作推荐默认 `abc=False` 由 `music` 阶段直接以 `penalty=1.25` 作曲。
- **游戏循环 BGM / 稳态背景音乐**：将 `sampling.music.temperature` 控制在 `0.92–0.95`（避免过低至 `0.85` 导致贪婪复读），可兼顾主题凝聚力与乐句推进。
- **即兴爵士 / 实验电子 / 灵感探索**：适当升至 `1.05–1.10`，并配合「多种子抽卡」或「稳健 + 灵感（A `0.95` / B `1.10`，不再对非锁词预设强制锁词）」对比挑选。
- **反复卡顿 / 鬼畜循环排障**：确保 `music.penalty ≥ 1.15`（上游默认 `1.2`，Tape Deck 常规 `1.25` / 循环模式 `1.18`），并确认非必要时关闭 `abc=True` 避免单声部 ABC 低惩罚复读。

---

## 四、核心隐藏利器：`plan_caption` 锁词与 `abc` 开关路径

### 1. `plan_caption` + `plan_caption_prompt=True`（防 LM 改写锁词机制）
默认情况下，Stage 1a 的 LM 会读取用户 Caption 并自行重写一段新的 `plan.caption` 传给 DiT。对于普通一句话创作这有助于“脑补细节”，但在以下两类高精度场景中会产生**语义稀释**：
- **专业配器、硬件芯片音色与混音控制**：当你已精确写出 5 声道乐器、调式色彩和特定混音工艺（如 `NES 2A03 50% pulse-wave lead, quantized triangle bass, zero acoustic instruments`）时，LM 改写可能会把纯芯片词稀释或掺入原声乐器。Tape Deck V7.3 专门新增了 3 套锁词 8-bit 硬件芯片预设（`61-8bit-nes-pure-chip`、`62-8bit-dungeon-boss-locked`、`63-8bit-gameboy-chiptune-locked`，RTX 4070 SUPER 实测 **3/3 满分 `100.0 S`**），同时保留原有 `01`–`04` 预设为非锁词（`lock_plan_caption=False`）。
- **影视短音效（Film SFX）**：LM 倾向把描述往“歌曲 / BGM”方向润色，导致本该是纯粹爆破或风声的 SFX 混入节拍或旋律。

**解决方案**：显式传入 `plan_caption` 并设置 `plan_caption_prompt=True`（在 Studio 中即「锁定编曲计划描述 / Lock Plan Caption」开关），强制 DiT 直接消费你的精确声学词，实现 100% 语义保真。

### 2. 上游默认 `abc=False`（防复读与复调优先）vs 按需 `abc=True` & SFX 严格隔离
ABC 记谱法（[ABC Notation v2.1](https://abcnotation.com/wiki/abc:standard:v2.1)）非常适合需要导出 `.abc` 乐谱、五线谱/钢琴卷帘改音符、移调（`score_semitones`）或 Vocal-to-Ins 曲式迁移的场景；但受限于上游 `abc` 阶段必须维持极低重复惩罚（`penalty=1.005, temp=0.7`）且只有单条 `V: Ins` 声部，默认开启会显著提高 8-bit 芯片与密集器乐的重复率并压薄复调织体。因此 **Tape Deck V8.8 恢复上游默认 `abc=False`**（导入乐谱、Vocal-to-Ins 曲式迁移或用户手动勾选 / CLI `--abc` 时自动启用），影视 SFX 始终强制 `abc=False`（2.5s–5.5s 单条渲染约 `3.7–4.5 秒`，提速约 **10×**）。

---

## 五、官方提示词与歌词契约（Prompting & Lyrics Contract）

结合官方示例分布与 Tape Deck 6 维控制消融实测，遵循以下 4 条硬性契约可显著提升出曲成功率：

1. **逗号分隔的具象录音棚描述 > 抽象诗意散文**
   - 推荐：`Late-night Tokyo lo-fi chillhop, dusty Rhodes maj7 chords, muted nylon guitar, warm tape saturation, brushed snare, gentle vinyl crackle, instrumental`
   - 避免：`A sad song about memories floating like forgotten stars in an endless ocean of time`（缺乏声学锚点，乐器与混音随机漂移）
2. **每行歌词控制在 4–8 个音节（英文）/ 7–14 字（中文）**
   - 过长的单行歌词会迫使模型为了塞进单个乐句而“赶拍加速唱完”，破坏律动与咬字清晰度。
   - 同一段落内保持行长均衡，和声与气声衬词使用圆括号，如 `(oh-oh)`、`(yeah)`。
3. **重复副歌必须完整写出，严禁简写 `[Chorus x2]`**
   - DiT 和 LM 逐行对齐歌词时间轴，模型**不会展开** `[Chorus x2]`、`[Repeat Verse]` 等缩写标记；每次需要演唱副歌时都必须完整写出歌词内容。
4. **使用标准方括号曲式结构标签**
   - 标准标签：`[Intro]`、`[Verse 1]`、`[Pre-Chorus]`、`[Chorus]`、`[Verse 2]`、`[Bridge]`、`[Outro]`。
   - **纯音乐进阶技巧**：在纯音乐中写入带破折号配器提示的标签（如 `[Intro - Solo Felt Piano]` → `[Chorus - Full Brass & Timpani Swell]`）并保持无唱词文本，LM 会将其安全识别为纯音乐（绝不胡言乱语出人声），标签原文只交给 DiT，影响音色和织体。**标签不决定曲式**：只有标签、没有唱词时，LM 收到的只是 `[Instrumental]`（`lm/contract.py`），段数和每段长短由模型自己决定。实测武侠预设写了 6 段，乐谱通常只有 2–4 段；同一种子下，有无标签写出的乐谱完全一样（详见 [`docs/MUSICIAN_HANDBOOK.md`](../MUSICIAN_HANDBOOK.md)）。

---

## 六、原生局部重做（Retake）与扒谱翻唱（Cover / SheetSage2）契约

> **能力边界澄清**：`ACE-Music-V1-Flash` **没有原生的“参考音频风格条件注入（Audio-Reference Style Conditioning）”接口**——不能直接将一首参考 MP3/WAV 喂入 DiT 来模仿其音色、混音或配器氛围。因此，Tape Deck 将「**参考音频风格逆向工程（Style Reverse）**」（详见 [05 · 外部音频分析、音乐理解与乐谱反推模型选型指南](05_AUDIO_ANALYSIS_MODELS_AND_TOOLS.md)）与引擎原生的 **Retake** 和 **SheetSage2 Cover** 组合成完整的音频驱动创作闭环。

### 1. 局部续写重做：Retake（`POST /api/sessions/{id}/retake`）
- **适用前提**：目标曲目由本地引擎生成并保留有效的 `session_id`；切点 `seconds` 需位于有效时长区间内（建议 `2s` 至 `duration - 2s`）。
- **API 契约**：向 `POST /api/sessions/{id}/retake` 提交 `{"seconds": <cut_seconds>, "seed": <seed>}`，引擎会创建并返回一条新的 `session_id`，随后与标准生成一样通过 `/api/sessions/{new_id}/events` 轮询进度并下载音频（及可选 `.abc`）。
- **工作原理与实战建议**：引擎完整保留原会话 `[0, cut_seconds]` 的语义与声学前缀，仅从切点开始以新随机种子续写后半段并无缝衔接。当一首歌的前奏/主歌抓耳但副歌或尾奏走偏时，将切点放在乐句或小节交界处（例如 `0:18`），即可在不推倒重来的前提下定向修复后半程（Studio 亦支持一次产出 1–2 个 Retake Take 对比）。

### 2. 原曲扒谱翻唱：Cover / SheetSage2（`POST /api/library/upload` + `POST /api/sessions/{id}/score`）
当需要**保留参考音频的主旋律与和声骨架**并切换为全新编曲风格（例如把一段清唱或钢琴小样翻唱为 8-bit 芯片、国风古筝或电影交响）时，走原生三步乐谱管线：

1. **上传参考音频**：调用 `POST /api/library/upload` 上传本地音频，返回对应的 `session_id`。
2. **SheetSage2 自动扒谱**：调用 `POST /api/sessions/{id}/score`（需预先通过 `acemusic sheetsage2 <folder>` 或桌面端设置配置本地 SheetSage2 权重目录），将音频主旋律转录为标准 ABC v2.1 总谱（`abc`）。
3. **风格迁移 + 移调重渲染**：将转录得到的 `score` 与目标风格提示词（可由 **Style Reverse** 自动反推或手工编写）一同传入 `POST /api/sessions`（保持 `abc=True`），并按需附加 `score_semitones`（半音移调 `-12..+12`）与 `score_octaves`（八度升降 `-2..+2`），即可完成高保真旋律约束翻唱。
