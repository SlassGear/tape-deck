# Tape Deck — 全项目质检与验收方法规范 (QA & Acceptance Methodology)

本规范确立 **Tape Deck**（面向 `ACE-Music-V1-Flash` 的游戏音乐工作台、音乐家模式与 AI Skill）从**配置静态完整性 → 提示词 6 维控制力实测 → 36 预设声学回归 → 跨平台客户端验收**的四层自动化质检与发布准入体系。参考业界细粒度文生音乐基准（MusicBench / CMI-Bench）与音乐信息检索（MIR）客观声学指标设计。

---

## 一、四层验收体系与发布门禁（Release Gate）

| 层级 | 验收对象 | 权重 / 门禁 | 自动化入口 |
| --- | --- | --- | --- |
| **Tier 1 · 静态配置与音乐逻辑质检** | 6 分类、8 乐团声道编制、57 乐器选项、10 动机、8 调式、16 混音工艺、36 预设 | **≥ 95 分且 0 Error**（占综合分 15%） | `audit_music_options_catalog()` / `unittest` |
| **Tier 2 · 提示词 6 维控制力消融打分** | 乐器、旋律动机、调式调性、情感动态、速度拍号、氛围混音与双语人声 | **6/6 全通且每轴 ≥ 90 分**（占综合分 35%） | `./tape-deck musician qa` (`run_control_ablations`) |
| **Tier 3 · 36 预设全量真实音频回归** | 全部 36 首本地 GPU 实测 48 kHz 立体声输出 | **36/36 全员 ≥ 90 分**（占综合分 50%） | `./tape-deck musician qa --skip-existing` |
| **Tier 4 · 客户端 UI/UX 与跨平台构建** | TypeScript 编译、Electron Playwright E2E（US-1~US-5）、截图视觉审阅、Linux/Windows 打包 | **100% PASS，CI 全绿** | `npm --prefix desktop run build && npm --prefix desktop test` + GitHub Actions |

**项目综合发布验收公式**：
$$\text{Overall Score} = 0.15 \times \text{Tier1}_{\text{Static}} + 0.50 \times \text{Tier3}_{\text{36Presets}} + 0.35 \times \text{Tier2}_{\text{6AxisControl}} \ge 90.0$$

---

## 二、Tier 1：乐器、乐团关联与选项库静态质检规则

每次修改 `src/tape_deck/musician.py` 中的乐器、乐团套件、调式、动机、混音或预设时，必须通过以下 5 项强制校验：

1. **双语零遗漏**：所有乐器、动机、调式、情感、弧线、氛围、混音词条必须同时具备 `en` 与 `zh-CN` 文本，且中文编译产物不能出现大面积未翻译英文残留。
2. **乐团 ↔ 乐器 / 混音图谱完整**：
   - 每个选项声明的 `ensembles` ID 必须存在于 `ENSEMBLE_KITS` 中（零悬空引用）。
   - 8 套乐团/硬件编制（如 `nes-2a03-chip`、`symphony-orchestra`、`guofeng-folk-ensemble` 等）在 **Lead / Harmony / Bass / Rhythm / Texture** 5 个声道及 **Mixing FX** 中均须至少拥有 1 个原生匹配选项，且自带完整一键套装 `kit_instruments`。
3. **图标与视觉资产完整**：6 大分类、8 乐团套件、36 预设的 `icon` 字段均须命中桌面端 `DawIcon` 注册表。
4. **冲突防护守卫（`validate_recipe_integrity`）**：
   - 禁止同一预设同时选择「无鼓纯氛围 (`no drums / drumless`)」与实鼓组。
   - 禁止同一预设同时选择「干爽复古芯片直出 (`dry console chip`)」与「宏大教堂长混响 (`cavernous cathedral`)」。
   - 提醒硬调性（Major / Minor）与色彩调式（Ionian / Aeolian / Phrygian 等）的极性冲突。
5. **硬参数合法区间**：`bpm ∈ [40, 240]`、`timesignature ∈ {3, 4, 6}`、`duration ∈ [15, 180]`，且纯音乐预设必须保持 `language=""` 与无唱词标签，人声预设必须具备明确 `language`（`en`/`zh`/`ja`）与分段歌词。

---

## 三、Tier 2：提示词 6 维控制力与有效性专项评测方法

为避免“模型只会听懂大类风格、听不懂精细编曲指令”，本项目采用**控制变量 A/B 消融实验（Controlled Ablation）**，固定其余所有参数，仅改变单一控制维度，并结合 **ACE Music 内部 YAML Plan 解析结果**与 **真实音频波形 MIR 特征（FFT 频谱质心、12 维音阶色度 Chroma、20ms 能量通量起音密度 Onset Density、前后半段动态增长 Swell dB、左右声道相关性立体声宽场）** 联合打分：

| 控制维度 | 控制变量设计 | 客观检验指标（Plan + MIR 声学） |
| --- | --- | --- |
| **轴 1 · 乐器控制力 (Instrument Control)** | 固定 `108 BPM · D major · 4/4`，对比「近场毛毡钢琴」vs「8-bit NES 方波芯片」vs「古筝竹笛」 | ① `plan.caption` 100% 锁定对应乐器词；② 三组实测频谱质心 (`spectral_centroid_hz`) 显著分离（跨度 ≥ 150 Hz）；③ 三首单曲综合分均 ≥ 90 |
| **轴 2 · 旋律与动机控制力 (Melody & Motif)** | 固定「独奏钢琴 · 112 BPM · C major」，对比「高速 16 分跳音巴洛克琶音动机」vs「稀疏留白三音呼吸动机」 | ① `plan.caption` 完整保留动机描述；② 跳音琶音组的实测瞬态起音密度 (`onset_density_hz`) ≥ 稀疏留白组；③ 两组单曲分均 ≥ 90 |
| **轴 3 · 调式与调性控制力 (Mode & Key)** | 对比 `C major (Ionian)`、`D minor (Aeolian)`、`E minor (Phrygian Boss)` | ① `plan.keyscale` 精确锁死目标调性；② `phrygian` 调式词完整保留；③ FFT 12 维色度谱 (`chroma`) 计算音阶内能量占比作为辅助声学佐证 |
| **轴 4 · 情感与动态弧线控制力 (Emotion & Dynamics)** | 对比「极度沉静冥想无鼓长音」vs「从稀疏轻起爆发至宏大铜管定音鼓高潮」 | ① 史诗高潮组在 RMS 响度或起音密度上高于静谧冥想组；② 记录后半段相对前半段动态增长 (`dynamic_swell_db`)；③ 两组单曲分均 ≥ 90 |
| **轴 5 · 速度与拍号控制力 (Tempo & Meter)** | 同一流行配方对比 `72 BPM` vs `140 BPM`，并追加 `92 BPM · 3/4 华尔兹` | ① `plan.bpm` 精确锁定 `72`/`140`（误差 ≤ 1 BPM）；② `plan.timesignature` 精确锁定 `3`；③ 140 BPM 起音密度高于 72 BPM |
| **轴 6 · 氛围混音、双语与人声分离 (Mix / i18n / Vocal)** | 对比干爽 8-bit vs 教堂深空混响；对比 `zh-CN` vs `en` 提示词；对比纯音乐 vs EN/ZH 人声 | ① 深空混响立体声宽场 (`1 - |corr(L,R)|`) > 干爽 8-bit 且起音密度更平滑；② 中英提示词均 ≥ 90；③ `plan.language` 精确区分 `unknown/zxx`、`en`、`zh` |

---

## 四、Tier 3：单曲 100 分制客观质检评分细则

每首实测音频均通过 `evaluate_track()` 计算透明可复现的 100 分制评分：

1. **A. 乐理硬参数遵从度（30 分）**：
   - `BPM` 匹配（10 分，±1 BPM 满分）
   - `Key & Mode` 调性匹配（8 分，归一化精确匹配满分）
   - `Meter` 拍号匹配（4 分）
   - 实际时长精度（8 分，`|actual - target| ≤ 2.5s` 满分）
2. **B. 音频工程与母带质量（25 分）**：
   - 44.1/48 kHz 双声道完整性（5 分）
   - 健康 RMS 响度区间（7 分，常规 `-26 ~ -6.5 dBFS`，轻柔氛围放宽至 `-31 dBFS`）
   - 零硬削波（6 分，削波采样率 `< 0.2%` 满分）
   - 健康动态峰值因数 Crest Factor（4 分，`5.5 ~ 24.5 dB`）
   - 直流偏移 `< 0.02` 且中段无静音断音（3 分）
3. **C. 提示词与编配语义对齐（25 分）**：
   - 风格词概念簇与词干对齐（8 分）
   - 乐器编配对齐（8 分）
   - 动机 / 情感 / 氛围 / 后期混音对齐（5 分）
   - 纯音乐 vs 指定语种人声一致性（4 分）
4. **D. 声学特征画像对齐（20 分）**：
   - 三频段（Low 30–250 Hz / Mid 250–3000 Hz / High 3–11.5 kHz）能量均衡（7 分）
   - 立体声宽场与预期（宽场交响/氛围 vs 紧致复古芯片）匹配（6 分）
   - 瞬态起音密度与有鼓/无鼓预期匹配（7 分）

**等级划分**：`S`（≥ 95）、`A`（90–94.9，达标线）、`B`（80–89.9，需调优提示词或开启 `--lock-plan` 后重测）、`C`（< 80，不予通过）。

---

## 五、优化闭环流程（发现低分如何迭代）

当任意预设或控制轴得分 `< 90` 时，按以下标准流程闭环修复：

1. 查看 `qa_results.json` 中的 `breakdown` 与 `issues`，定位失分来源（Plan 漂移 / 语义丢失 / 削波 / 声学不匹配）。
2. 若 **语义/混音词被 LM 改写** → 开启 `lock_plan_caption=True`（`--lock-plan`），并在动机/乐器字段改用具象声学术语（避免空洞形容词）。
3. 若 **人声或乐段仓促截断** → 将 `duration` 调整至 `35–60s` 并精简段落词数。
4. 若 **乐团与混音风格互斥** → 点击工作台「同步乐团推荐混音」，确保 `validate_recipe_integrity` 0 警告。
5. 删除对应旧音频后重跑 `./tape-deck musician qa --presets <id> --skip-existing`，确认复测 ≥ 90 后再纳入发布。

---

## 六、V8.6 三域可插拔 QA 架构、纯芯片物理门禁与分级严重度

为避免单一评价函数在**常规音乐**、**严格纯硬件 8-bit 芯片**与**影视 SFX** 之间互相冲突（例如用立体声宽场指标误罚真单声道 NES 芯片，或把 ONNX 常规乐器识别套用到 8-bit LFSR 噪声打击乐上），V8.6 将单曲 QA 升级为 **共享内核（Shared Core）+ 三域可插拔分析器（Domain Analyzers）** 架构，并确立 **双层严重度模型（Two-Tier Severity）**。

### 1. 共享内核 + 三域分析器分工

- **共享内核（`src/tape_deck/qa.py`）**：
  - 统一负责容器/响度/削波/动态范围（`audio_fidelity`）、BPM/调性/拍号/时长（`plan_adherence`）、通用 ABC 旋律健康度与 **仅 WARNING 级 ABC 反单调诊断**（见下节），并输出跨 CLI / JSON / 桌面端一致的统一契约字段：
    `analyzer_domain`、`total_score`、`grade`、`passed`、`breakdown`、`issues`、`warnings`、`fatal_issues`、`remediations`。

| 领域分析器 | `analyzer_domain` | 适用范围 / 子配置 | 核心检测机制 |
| --- | --- | --- | --- |
| **Domain 1 · `StandardMusicAnalyzer`** | `"standard_music"` | 所有常规器乐、人声、世界民乐、游戏交响/摇滚/爵士曲目 | ONNX PANNs 正向乐器/人声/流派识别（`0.992 F1`）、三频段能量画像、自然立体声宽场评估、ABC 反单调 `WARNING`；对常规音乐零回归 |
| **Domain 2 · `ChiptuneHardwareAnalyzer`**<br>(`src/tape_deck/qa_chiptune.py`) | `"chiptune_hardware"` | 区分**严格纯硬件**（`nes-2a03-pure`、`gameboy-dmg-pure`）与**现代混合芯片**（`retro-chip-hybrid`，如 `01`–`04` 默认与 `70@hd-stereo`） | 严格纯芯片模式启用 **4-D DSP 物理指纹门禁** + **第 5 传感器 LFSR 军鼓/踩镲检测** + **ONNX 负向现代乐器污染守卫** + 生成前静态 Prompt Lint |
| **Domain 3 · `FilmSfxAnalyzer`** | `"film_sfx"` | 所有影视音效（`creation_mode == "sfx"`） | 维持既有严格隔离规则（无 BPM / 无调性 / 无 ABC），仅评时长包络、响度峰值、静音裁剪与非旋律纯度 |

### 2. 纯 8-bit 硬件 5 传感器物理门禁（`ChiptuneHardwareAnalyzer`）

1. **4-D DSP 物理指纹门禁（严格纯芯片子配置 `nes-2a03-pure` / `gameboy-dmg-pure`）**：
   - 超低频能量：`20–75 Hz <= 5.0%` 且 `35–95 Hz <= 8.0%`（拦截现代电子/摇滚底鼓渗入）。
   - 低频底鼓瞬态尖峰：`kick_spike <= 0.170`（拦截现代硬底鼓冲击，不误伤平滑的 NES 三角波贝斯）。
   - 硬件单声道宽度：`side/mid <= 0.050`（**彻底修复此前 `stereo_wide=True` 误扣真单声道芯片分数的缺陷**）。
2. **第 5 传感器 — LFSR 噪声军鼓 / 踩镲存在性检测（`3–10 kHz` `sfm_burst` Wiener 谱平坦度 & `hi_spike`）**：
   - 实测标定：真实 1990 NES 原声得分 **`sfm_burst = 0.336–0.393`**，无鼓（`0-drum`）音轨跌落至 **`0.047–0.060`**，军鼓被埋没或缺失的音轨跌破 **`< 0.20`**。
   - **同时根治两大盲区**：既弥补 ONNX PANNs 对 8-bit LFSR 噪声军鼓/踩镲 `0.000` 漏检的物理盲区，又消除 `audio_tagger.py` 在无鼓纯芯片音轨上误报 `"crisp 8-bit noise-channel drums"` 的假阳性幻觉。
3. **ONNX 负向现代乐器污染守卫 + 生成前静态 Prompt Lint**：
   - 在纯芯片域中，ONNX 从正向加分项转为**负向污染守卫**，专门拦阻 `Electric guitar`、`Acoustic drum kit`、`Drum machine`、`Piano` 等现代音色渗入。
   - 生成前静态 Prompt Lint 同步拦截严格纯芯片预设中的 `kick / snare / hi-hat / rock / DPCM / modern transient snap / reverb` 诱发词。

### 3. 双层严重度模型（Two-Tier Severity）与 ABC 反单调 WARNING 规则

| 严重度层级 | 触发条件 | 评分与门禁行为 | 典型检测项 |
| --- | --- | --- | --- |
| **Hard-Veto Ceiling（硬否决上限）** | `fatal_issues` 非空 | 强制 `passed = False`、`total_score <= 79.9`、`grade` 封顶 **`C`** | 仅限真正硬缺陷：① 空谱 / 单音 / 柱式单音 chug ABC 塌缩；② 严格纯芯片配方上出现严重现代底鼓、立体声发散或现代乐器渗入 |
| **Advisory Warnings（温和建议警告）** | `warnings` 非空且 `fatal_issues` 为空 | 施加有上限的透明轻扣分并在 UI 显示琥珀色提示，**绝不硬阻断**也不强制用户改谱 | ① **ABC 反单调四项诊断**（`single_chord_stasis` 单和弦停滞、`low_bar_diversity` 小节重复度过高、`excessive_rest_bars` 休止小节过多、`copy_paste_2bar_loop` 2 小节机械拷贝循环；豁免 `sfx` 与 `ambient / drone / ritual / skaldic / zen / drumless`，并在 `loop_mode=True` 下放宽阈值）；② 严格纯芯片缺失 LFSR 军鼓/踩镲提示 |

### 4. 真 5 声道 NES 2A03 硬件波形合成器（`src/tape_deck/nes_synth.py`）

除神经渲染 + QA 门禁路线外，V8.6 内置零显存确定性 CPU 硬件波形渲染器（55 秒曲目渲染 **`< 1s`**），可直接将 ACE 作曲或用户手改的 ABC 乐谱编译为 **100% 纯 NES 2A03 硬件波形**：

- **5 通道真硬件架构**：`Pulse 1`（主旋律脉冲波）、`Pulse 2`（琶音/和声脉冲波）、**`4-bit 16-step 量化 Triangle 贝斯`**（锁定地道 **`98–196 Hz`** 音域，精准复现 1990 真机 `95–250 Hz` 占 `~55–65%` 能量的经典低频声像）、**`15-bit LFSR Noise`**（军鼓 / 16 分踩镲 / 金属敲击）以及 **`1-bit DMC/DPCM`**（差分调制芯片底鼓 `360→92 Hz`、军鼓与第 4/8 小节桶鼓过门）。
- **三档鼓模式与入口**：支持 `full_5ch_dpcm`（全 5 声道含 DPCM 鼓）/ `lfsr_only`（纯 LFSR 噪声鼓）/ `none`（无鼓纯旋律）一键切换，同时提供命令行 **`tape-deck nes-render`** 与桌面端一键硬件重渲 RPC **`track.renderNesHardware`**，渲染产物自动接入 `ChiptuneHardwareAnalyzer` 接受客观评分。
