# Tape Deck 知识库（Knowledge Hub）

> 面向 **Tape Deck V8**（基于本地 `ACE-Music/ACE-Music-V1-Flash` 引擎）的权威参考知识库。本目录与 [`docs/DESIGN_INFORMATION_ARCHITECTURE.md`](../DESIGN_INFORMATION_ARCHITECTURE.md)（信息架构与 Calm-UI 规范）、[`docs/MUSICIAN_HANDBOOK.md`](../MUSICIAN_HANDBOOK.md)（提示词六层实战教学）及 [`docs/QA_METHODOLOGY.md`](../QA_METHODOLOGY.md)（四层质检体系）互补协同，同时由后端模块 [`src/tape_deck/knowledge.py`](../../src/tape_deck/knowledge.py) 提供结构化双语数据以驱动桌面端内嵌知识面板。

---

## 知识库目录导航

| 文档 | 核心主题 | 适用人群 |
| --- | --- | --- |
| **[01 · ACE-Music-V1-Flash 官方引擎与参数权威指南](01_ACE_MUSIC_V1_FLASH_OFFICIAL_GUIDE.md)** | 官方三段式架构（Qwen3.5 2B Looped LM → 可选 ABC → 25 tok/s → DiT Flow Matching → 48 kHz 立体声解码器）、ODE 求解器 NFE 数学对比（`midpoint` / `ab3` / `euler16` / `euler50`）、三阶段采样默认值、Flash 蒸馏 `cfg_scale=1.0`、`plan_caption` 锁词、SFX `abc=False` 10× 提速与提示词/歌词契约 | 全体用户、进阶制作人、音频工程师 |
| **[02 · 现代乐理、曲式编排、影视 SFX 与母带质检标准](02_MUSIC_THEORY_AND_ARRANGEMENT.md)** | 小节-秒数换算公式 `T = (4 × Bars × 60) / BPM`、六大流派时长与曲式映射、七大调式情绪矩阵、五频段配器与频谱遮蔽防治、影视 SFX 三段式包络（Attack / Body / Tail）与 DSP 管线、ITU-R BS.1770 响度与 FAD / CLAP AI 声学质检标准 | 编曲创作者、游戏音频师、影视剪辑师、QA 工程师 |
| **[03 · 新手极简 vs 专业 DAW 交互设计与 6 大核心用户故事](03_BEGINNER_VS_PRO_UX_AND_USER_STORIES.md)** | Suno Simple vs Custom Mode 交互解构、NN/g 渐进式披露（Progressive Disclosure）两级法则在音频工作台的落地、新手与专业双层参数可见性矩阵，以及覆盖全链路的 `US-1` ~ `US-6` 完整用户故事 | 产品经理、UI/UX 设计师、前后端开发者、新老用户 |
| **[04 · 权威参考来源与引用索引](04_SOURCES_AND_CITATIONS.md)** | 官方仓库与权重地址、声学响度国际标准（ITU-R BS.1770 / EBU R128 / Spotify / Apple Music）、AI 音频评测论文（FAD / CLAP）、音频分析与转谱模型（SheetSage2 / Qwen-Audio / Beat This!）、UX 经典文献（NN/g）与记谱规范（ABC v2.1）的完整权威引用表 | 研究人员、合规审计与技术评审 |
| **[05 · 外部音频分析、音乐理解与乐谱反推模型选型指南](05_AUDIO_ANALYSIS_MODELS_AND_TOOLS.md)** | 三层互补音频理解架构（Layer 1 零依赖本地 MIR 声学剖析 / Layer 2 OpenAI 兼容 `input_audio` 多模态 Audio LLM 选型与 12 GB 显存部署 / Layer 3 `m-a-p/SheetSage2` 音频转谱与旋律保真翻唱）及 Hybrid MIR + LLM 混合融合最佳实践 | 进阶创作者、系统架构师、本地部署与算法工程师 |
| **[06 · 风格逆向调试实战经验、避坑清单与后续演进参考](06_STYLE_REVERSE_DEBUGGING_LESSONS_AND_ROADMAP.md)** | 基于 6 首《铲子骑士》OST 与 Synthwave / CityPop v1→v2 / Funk 真机闭环实测沉淀的 5 大 MIR 避坑铁律（子串误匹配、BPM 次谐波折叠、干声 Funk vs 芯片、关系大小调漂移、显式 `drumless`）与解决「循环单一 / 乐器截断」的 4 项关键突破 | 算法调优者、编曲创作者、产品与交互设计师 |
| **[07 · 东亚古风、北欧维京古民谣、地域民族音乐与非标调式实战指南](07_WORLD_FOLK_AND_NONSTANDARD_SCALES.md)** | 校准“维京味音乐”专业术语（Dark Nordic Ritual Neo-Folk / Nordic Skaldic Folk），系统梳理中国五声/七声（宫商徵羽）、日本传统音阶（平调子/都节/琉球）、多利亚空五度持续音与丝路希贾兹调式的半音公式、兼容 `keyscale` 硬锚点配对法与 9 套直出预设 | 国风/和风/影视游戏配乐师、世界民乐创作者 |
| **[08 · 纯音乐多段曲式控制实证、五方案消融与上游 `v0.4.1` 调研记录](08_INSTRUMENTAL_STRUCTURE_AND_UPSTREAM_V041_AUDIT.md)** | 完整记录 `acemusic/lm/contract.py` 纯括号折叠为 `[Instrumental]` 的源码根因、144 份历史 ABC 乐谱与 8-bit V4/V5 关联统计、RTX 4070 SUPER 五方案消融（M1 调式动机 ABC 骨架 vs M2/M3 分段拼接 vs M4 `abc_prefix` 重做）及上游 `ACE-Music v0.4.1` 能力核查 | 核心开发者、作曲创作者、QA 与架构评审 |
| **[09 · 游戏原声（Game OST）与游戏人声配乐音乐学及 AI 提示词逆向指南](09_GAME_OST_AND_VOCAL_REVERSE_GUIDE.md)** | 拆解 JRPG / 任天堂 / 独立战术 / 复古芯片与好莱坞预告片配乐的 5 大音乐学分野、反影视化提示词卫生表、可组合声场积木原则、6 大游戏人声 OST 分类体系（混沌语空灵吟唱 / 魂系拉丁合唱 / P5 干声酸爵士 / 哈迪斯近麦哀歌 / 巫师 3 斯拉夫白嗓 / 东方戏腔民谣）与 `64`–`79` 共 16 套游戏原声原型参数规范<br>• **V8.6 纯 8-bit 硬件波形取证**：[五、V8.6 纯 8-bit 硬件波形取证：三域 QA 架构、5 传感器纯芯片门禁与真 5 声道 NES 2A03 合成器](09_GAME_OST_AND_VOCAL_REVERSE_GUIDE.md#五v86-纯-8-bit-硬件波形取证三域-qa-架构5-传感器纯芯片门禁与真-5-声道-nes-2a03-合成器) | 游戏音频师、独立游戏作曲、二次元/JRPG 创作者、提示词工程师 |

---

## 快速上手路径（按角色）

### 1. 纯新手（零乐理，30 秒出歌）
1. 进入 **快速创作**，无需接触模块或任何采样参数。
2. 用自然语言写清「场景 + 风格 + 情绪」（或直接到 **案例与预设库** 试听并拖入一首喜欢的作品）。
3. 点击 **生成 2 首候选（Twin-Seeds A/B）**，在播放器中瞬切对比选出最满意的一首。
4. 进阶阅读：[03 · 新手极简 vs 专业 DAW 交互设计（US-1 ~ US-3）](03_BEGINNER_VS_PRO_UX_AND_USER_STORIES.md)。

### 2. 影视剪辑师 / 游戏音效师（极速 SFX 资产）
1. 选择 `37`–`42` 号影视 SFX 预设（或使用 `./tape-deck sfx`）。
2. 确保引擎参数 **`abc=False`**（跳过乐谱阶段，RTX 4070 SUPER 仅需约 `3.7–4.5s`）且 **`plan_caption_prompt=True`**（锁定声学描述不被 LM 改写为旋律音乐）。
3. 自动通过内置 SFX DSP 管线（`-45 dBFS` 静音裁切、`5ms/35ms` 边缘微淡化、`-1 dBFS` 峰值归一化）直接导出可用素材。
4. 进阶阅读：[02 · 影视 SFX 与拟音三段式包络与 DSP](02_MUSIC_THEORY_AND_ARRANGEMENT.md#四影视-sfx-与拟音设计三段式包络与-dsp-管线)。

### 3. 专业作曲 / 音频工程师（模块化 DAW + 源码级精度）
1. 打开 **音乐家**，在时间轴上按 Lead / Harmony / Bass / Rhythm / Texture 五种分工安排整曲和各段落的乐器。
2. 结合小节-秒数公式 `T = (4 × Bars × 60) / BPM` 对齐目标时长与段落数量，按调式情绪矩阵定制色彩。
3. 在检查器的「高级设置」里按需切换采样器：`ab3`（16 NFE，约 2× 提速快速迭代）→ `midpoint`（32 NFE，默认高稳态母带）→ `euler50`（50 NFE，细腻高频纹理），并用 `seed` + `abc=True` 锁定并微调旋律。
4. 进阶阅读：[01 · 官方引擎与求解器详解](01_ACE_MUSIC_V1_FLASH_OFFICIAL_GUIDE.md) 与 [02 · 乐理编配与质检标准](02_MUSIC_THEORY_AND_ARRANGEMENT.md)。

---

## 与代码库的同步关系

- **桌面端知识弹窗 / API 数据源**：[`src/tape_deck/knowledge.py`](../../src/tape_deck/knowledge.py) 中的 `get_knowledge_payload()` 导出与本目录完全对齐的双语（`zh-CN` / `en`）JSON 结构（版本 `8.0`，实时统计目录预设与积木数）。
- **静态与声学 QA 验收**：详见 [`docs/QA_METHODOLOGY.md`](../QA_METHODOLOGY.md) 与最新实测报告 [`docs/QA_REPORT.md`](../QA_REPORT.md)（79 套预设：73 音乐 + 6 影视 SFX、17 维控制轴、52 首离线/在线精选案例）。
