# 04 · 权威参考来源与引用索引（Sources & Citations）

> 本索引集中收录 Tape Deck 知识库（`01` ~ `09`）及内置后端模块 [`src/tape_deck/knowledge.py`](../../src/tape_deck/knowledge.py) 所引用的全部权威外部与项目内部规范来源。所有外部链接均为规范可直达的原始 `https://` 地址。

---

## 一、ACE-Music-V1-Flash 官方生态（Official Engine）

| ID | 来源名称 | 规范链接 | 核心引用事实 |
| --- | --- | --- | --- |
| `ace-hf` | **ACE-Music-V1-Flash on Hugging Face** | https://huggingface.co/ACE-Music/ACE-Music-V1-Flash | 官方模型卡片：Qwen3.5 2B Looped LM + 2B DiT Flow Matching + 48 kHz 立体声解码器，支持长达 10 分钟（600s）与 30+ 语种生成 |
| `ace-github` | **ACE-Music-V1-Flash Official GitHub Repository** | https://github.com/ACE-Music/ACE-Music-V1-Flash | 官方推理源码、CLI/API 契约、求解器（`midpoint` / `ab3` / `euler16` / `euler50`）与采样默认配置参考 |
| `ace-comfyui` | **Comfy-Org / ACE-Music-V1-Flash Checkpoints** | https://huggingface.co/Comfy-Org/ACE-Music-V1-Flash | 官方打包的 ComfyUI 兼容权重与工作流生态参考 |
| `abc-standard` | **ABC Music Notation Standard v2.1** | https://abcnotation.com/wiki/abc:standard:v2.1 | ACE Music Stage 1b 可选乐谱层使用的文本记谱法标准（旋律、拍号、调号与和弦表示） |

---

## 二、声学响度与母带工程标准（Audio Engineering & Loudness）

| ID | 来源名称 | 规范链接 | 核心引用事实 |
| --- | --- | --- | --- |
| `itu-bs1770` | **ITU-R BS.1770 — Algorithms to Measure Audio Programme Loudness and True-Peak Audio Level** | https://www.itu.int/rec/R-REC-BS.1770 | 国际电信联盟响度（K-weighted LUFS）与真峰值（dBTP）计量核心国际标准 |
| `ebu-r128` | **EBU Tech — Loudness (EBU R128)** | https://tech.ebu.ch/loudness | 欧洲广播联盟广播与影视后期响度规范（-23 LUFS / -1 dBTP），指导电影与视频音轨动态控制 |
| `spotify-loudness` | **Spotify for Artists — Loudness Normalization** | https://artists.spotify.com/help/article/loudness-normalization | 流媒体 `-14 LUFS` 集成响度与 `-1 dBTP` 真峰值母带建议 |
| `apple-digital-masters` | **Apple Digital Masters & Sound Check** | https://www.apple.com/apple-music/apple-digital-masters/ | Apple Music `-16 LUFS` 响度目标与高解析无削波母带原则（与 ACE Flash 默认 `output_target_lufs=-16.0` 一致） |

---

## 三、AI 音乐生成质量评测研究（AI Audio QA Benchmarks）

| ID | 来源名称 | 规范链接 | 核心引用事实 |
| --- | --- | --- | --- |
| `fad-paper` | **Fréchet Audio Distance: A Metric for Evaluating Music Enhancement Algorithms (Kilgour et al., 2019)** | https://arxiv.org/abs/1812.08466 | 提出 FAD 客观音频分布距离指标，广泛用于衡量生成音乐与真实录音的声学保真度差距 |
| `clap-paper` | **Large-Scale Contrastive Language-Audio Pretraining with Feature Fusion and Keyword-to-Caption Augmentation (Wu et al., 2023)** | https://arxiv.org/abs/2211.06687 | 提出 CLAP 文本-音频跨模态对齐模型，作为衡量生成音频与文本提示词语义一致性的行业基准 |

---

## 四、交互设计与音频产品 UX 标杆（UX & Product Design）

| ID | 来源名称 | 规范链接 | 核心引用事实 |
| --- | --- | --- | --- |
| `nng-progressive-disclosure` | **Nielsen Norman Group — Progressive Disclosure** | https://www.nngroup.com/articles/progressive-disclosure/ | 渐进式披露核心原则与 **2-Level Rule（两级法则）**，直接指导本应用「极简模式 ↔ 专业模块化 DAW」双层界面设计 |
| `suno-platform` | **Suno AI Music Platform** | https://suno.com/ | AI 音乐产品 Simple Mode（一句话极简双首对比）与 Custom Mode（自定义歌词/风格）双态交互行业范式 |

---

## 五、音频分析、音乐理解（MIR / Multimodal Audio LLM）与音频转谱（Audio-to-Score）

| ID | 来源名称 | 规范链接 | 核心引用事实 |
| --- | --- | --- | --- |
| `sheetsage2-hf` | **m-a-p / SheetSage2 on Hugging Face** | https://huggingface.co/m-a-p/SheetSage2 | 基于 `MERT-v2-FullSong` 的全曲音频转乐谱（Lead Sheet）模型，输出 `score.abc` / MIDI / events，原生集成于 `acemusic sheetsage2` 与 `/api/sessions/{id}/score` |
| `vllm-multimodal` | **vLLM Documentation — Multimodal Inputs** | https://docs.vllm.ai/en/latest/features/multimodal_inputs.html | vLLM 本地部署多模态模型并通过 OpenAI 兼容 `POST /v1/chat/completions`（`input_audio` base64 协议）提供音频理解服务的官方规范 |
| `qwen2-audio` | **Qwen2-Audio-7B-Instruct on Hugging Face** | https://huggingface.co/Qwen/Qwen2-Audio-7B-Instruct | 阿里通义 7B 音频-文本多模态指令模型，支持中英文音乐风格、配器与人声语义分析（INT4/AWQ 约 8–10 GB VRAM） |
| `qwen25-omni` | **Qwen2.5-Omni-7B on Hugging Face** | https://huggingface.co/Qwen/Qwen2.5-Omni-7B | 阿里通义 7B 全模态模型，在复杂编曲理解、人声风格识别与结构化 JSON 提示词反推任务中表现出色 |
| `lp-musiccaps` | **LP-MusicCaps: LLM-Based Pseudo Music Captioning (Doh et al., 2023)** | https://arxiv.org/abs/2307.16372 | 奠定「音乐标签 → LLM 伪标注 → 端到端音乐描述生成」范式的经典 Music Captioning 论文 |
| `beat-this` | **Beat This! Accurate Beat Tracking Without DBN Postprocessing (Foscarin et al., ISMIR 2024)** | https://arxiv.org/abs/2407.21658 | ISMIR 2024 免 DBN 后处理的端到端节拍与小节首拍追踪前沿研究，现代深度 MIR 节奏分析标杆 |
| `librosa-docs` | **librosa — Python Audio & Music Analysis Documentation** | https://librosa.org/doc/latest/index.html | Python 社区音乐信息检索（STFT / Chroma / 节拍追踪 / 频谱特征）事实标准参考文档 |
| `essentia-upf` | **Essentia — Open-Source Audio & MIR Library (UPF MTG)** | https://essentia.upf.edu/ | 庞培法布拉大学音乐技术组（MTG）维护的 C++/Python 高性能 MIR 声学特征与音乐理解库 |

---

## 六、游戏音乐学（Ludomusicology）与游戏人声 OST 权威资料

| ID | 来源名称 | 规范链接 | 核心引用事实 |
| --- | --- | --- | --- |
| `mto-medina-gray` | **Elizabeth Medina-Gray (2019), *Music Theory Online* (Vol. 25, No. 3)** — *"Analyzing Modular Smoothness in Video Game Music"* | https://www.mtosmt.org/issues/mto.19.25.3/mto.19.25.3.medina.gray.html | 游戏模块化循环音乐“平滑衔接（Smoothness）与断裂（Disjunction）”的形式分析框架 |
| `ucpress-jsmg` | **University of California Press — *Journal of Sound and Music in Games* (JSMG)** | https://online.ucpress.edu/jsmg | 刊载 JRPG 战斗循环“乐空停滞（Musicospatial Stasis）”与日本游戏音乐折衷融合的同行评审论文 |
| `gdc-witcher3` | **GDC Vault (2016) — Marcin Przybyłowicz & Mikołaj Stroiński** — *"Slavic Adaptation of Music in 'The Witcher 3: Wild Hunt'"* | https://gdcvault.com/play/1024353/Slavic-Adaptation-of-Music-in | 《巫师 3》与波兰民谣乐队 Percival 合作引入斯拉夫白嗓与原始原生态粗粝美学 |
| `gdc-bloodborne` | **GDC Vault (2016) — Peter Scaturro, Jim Fowler & Penka Kouneva** — *"The Gothic Horror Music of 'Bloodborne'"* | https://gdcvault.com/play/1024419/The-Gothic-Horror-Music-of | 《血源诅咒》维多利亚哥特大编制弦乐、不协和和声与宏大拉丁合唱团制作复盘 |
| `psblog-nier` | **PlayStation.Blog (2021) — Keiichi Okabe Official Interview** — *"Revisiting NieR Replicant’s ethereal soundtrack 11 years on"* | https://blog.playstation.com/2021/02/18/revisiting-nier-replicants-ethereal-soundtrack-11-years-on/ | 冈部启一阐述《尼尔》空灵人声美学与 Emi Evans 混沌语（Chaos Language）如何充当乐器音色 |
| `psblog-transistor` | **PlayStation.Blog (2014) — Darren Korb Official Post** — *"Behind the Music and Sounds of Transistor"* | https://blog.playstation.com/2014/05/23/behind-the-music-and-sounds-of-transistor/ | Darren Korb 拆解居家近麦录制 Ashley Barrett 人声与 *Transistor / Hades* 谱系近场原声美学 |
| `psblog-bloodborne` | **PlayStation.Blog (2015) — Official Feature** — *"The Story Behind Bloodborne’s Haunting Soundtrack"* | https://blog.playstation.com/2015/05/18/the-story-behind-bloodbornes-haunting-soundtrack/ | 北村友香、斋藤司与伦敦 Metro Voices 合唱团打造魂系拉丁声乐与悲剧华尔兹 Boss 配乐幕后 |
| `pcgamer-itb` | **PC Gamer (2018) — Ben Prunty Official Post-Mortem** — *"How I made Into the Breach's soundtrack"* | https://www.pcgamer.com/how-i-made-into-the-breachs-soundtrack/ | Ben Prunty 亲述如何回避好莱坞太空交响陈词，改以极干近麦大提琴与战术静默塑造绝望感 |
| `wiki-royal-road` | **Wikipedia Music Theory Reference — IV–V–iii–vi Progression (*Ōdō Shinkō*)** | https://en.wikipedia.org/wiki/IV%E2%80%93V%E2%80%93iii%E2%80%93vi_progression | 王道进行（`IV–V–iii–vi` / `IVmaj7–V7–iii7–vi7`）的伪终止循环机理与标准乐理定义 |
| `wiki-white-voice` | **Wikipedia Ethnomusicology Reference — White Voice (*Biały Śpiew*)** | https://en.wikipedia.org/wiki/White_voice | 东欧传统开喉无颤音“白嗓（*Biały Śpiew*）”声学发声机制与民族声乐背景 |
| `wiki-ukrainian-dorian` | **Wikipedia Music Theory Reference — Ukrainian Dorian Scale** | https://en.wikipedia.org/wiki/Ukrainian_Dorian_scale | 乌克兰多利亚 / 罗马尼亚小调音阶（`1-2-♭3-♯4-5-6-♭7`）音程结构与东欧民谣色彩定义 |

---

## 七、项目内配套基准与源码核验（Local Ground Truth）

- **本地官方引擎核验**：`acemusic/solver.py`（`midpoint` = `2*steps` NFE、`ab3` = `default_steps=15` / `steps+1` NFE、`euler16` / `euler50`）与本地推理服务 `/api/info`（`plan` / `abc` / `music` 三阶段默认采样、`cfg_scale=1.0`、`output_target_lufs=-16.0`、`dit_window_frames=768`、`loop_depth=2`）。
- **项目内部互补文档**：
  - [`docs/MUSICIAN_HANDBOOK.md`](../MUSICIAN_HANDBOOK.md) — 六层提示词配方与声道编排教学
  - [`03 · 交互设计与用户故事`](03_BEGINNER_VS_PRO_UX_AND_USER_STORIES.md) — 三种模式、拖放规则，以及配方如何变成引擎请求
  - [`docs/QA_METHODOLOGY.md`](../QA_METHODOLOGY.md) — 四层自动化质检与 6 维控制力消融方法
  - [`docs/QA_REPORT.md`](../QA_REPORT.md) — 本地 RTX 4070 SUPER 42 预设（36 音乐 + 6 影视 SFX）实测报告
- **项目内部 SFX DSP 实现**：[`src/tape_deck/sfx.py`](../../src/tape_deck/sfx.py)（`-45 dBFS` 智能裁切、`5ms/35ms` 边缘淡化、`-1.0 dBFS` 峰值归一化）。
