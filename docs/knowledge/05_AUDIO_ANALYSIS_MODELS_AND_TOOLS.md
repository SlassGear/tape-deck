# 05 · 外部音频分析、音乐理解与乐谱反推模型选型指南（Audio Analysis, MIR & Audio-to-Score）

> 本文档面向 **Tape Deck** 的「参考音频风格反推（Style Reverse）」与「旋律保真翻唱（Audio-to-Score Cover）」能力，系统梳理当前业界开源与云端音频分析、音乐信息检索（MIR）、多模态音频大模型（Audio LLM）以及音频转谱（Audio-to-Score）模型的分层选型、显存预算与工程落地规范。

---

## 一、三层互补音频理解架构矩阵

为了在「**开箱零配置离线可用**」「**语义级音色与编曲洞察**」和「**精准主旋律保真翻唱**」三者之间取得最佳工程平衡，Tape Deck 采用 **三层互补（3-Layer Complementary）** 音频理解架构：

| 层级 | 定位与触发方式 | 核心技术 / 代表模型 | 离线与依赖 | 显存 / 算力需求 | 擅长输出 | 局限与补位关系 |
| --- | --- | --- | --- | --- | --- | --- |
| **Layer 1（默认内置）** | 零模型、100% 离线、秒级声学剖析与预设匹配 | 本地纯 Python stdlib MIR（FFmpeg PCM 解码 + 起始通量自相关 BPM + Krumhansl-Schmuckler 12 音高类调性/调式 + 频谱/声场/动态指纹 + 预设相似度） | 100% 离线，**0 新增 Python 依赖**（仅复用 FFmpeg / stdlib `wave`） | CPU < 0.5s，**0 GB VRAM** | 精准 BPM（含倍半频消歧）、主调与大/小调及六大调式、频谱明暗/声场宽度/动态起伏、SFX 自动判别、Top-3 工作室预设与积木建议 | 无法直接识别具体乐器品牌、人声性别/唱腔、年代流派细微语义 |
| **Layer 2（可选外挂）** | OpenAI 兼容多模态 Audio LLM 语义深化 | **Audio Flamingo 2（~3B）**、**Audio Flamingo 3（7B）**、**Music Flamingo（~8B）**、**Qwen2-Audio-7B-Instruct**、**Qwen2.5-Omni-7B**、**LP-MusicCaps** 范式、云端兼容网关（DashScope / Gemini / OpenRouter / OpenAI） | 可选本地 `vllm serve` 或云端 HTTPS API（标准 `input_audio` 协议） | 本地 8–12 GB VRAM（Audio Flamingo 2 ~3B FP16/BF16，或 7B–8B 模型 INT4 量化）或 16–20 GB（7B–8B BF16）；云端 0 GB | 细粒度音色、乐器配器细节、人声唱腔与语种、音乐年代、情绪氛围与混音工艺描述 | 纯 LLM 易对 BPM 产生倍半速幻觉或误判调号；**必须与 Layer 1 混合融合** |
| **Layer 3（原曲翻唱转谱）** | Audio-to-Score 主旋律提取与风格迁移翻唱 | **`m-a-p/SheetSage2`**（`MERT-v2-FullSong` 骨干，原生 `acemusic sheetsage2` 与 `POST /api/sessions/{id}/score` 集成） | 本地权重按需下载（独立转谱推理进程） | 约 4–8 GB VRAM（可与主生成引擎分时运行） | 精确的 `score.abc`（ABC v2.1 记谱）、MIDI 与结构化音符事件，配合 `abc=True` 实现旋律保真跨风格翻唱 | 专注于旋律与和声骨架转录，不负责音色/混音提示词反推 |

---

## 二、Layer 1：本地零依赖 MIR 声学剖析器（默认层）

### 1. Tape Deck 本地管线设计（`src/tape_deck/style_reverse.py`）

1. **音频解码（跨平台、有界内存）**：
   - 优先通过 `ffmpeg` 将输入音频（最长截取前 **90 秒**）统一解码为 `22050 Hz` 立体声 `float32` PCM，并在 Windows 桌面端强制传递 `CREATE_NO_WINDOW` 与 `stdin=DEVNULL` 避免黑框弹窗。
   - 同时通过 `ffprobe` 或 stdlib `wave` 获取完整音频时长，用于精准区分短音效（`< 10.5s` 自动判别为 `sfx` 模式）与完整音乐（`instrumental`）。
   - 在无 `ffmpeg` 环境下对 `.wav` 文件自动回退至 Python 标准库 `wave` 解码，保证零外部依赖仍可稳定工作。
2. **节奏与 BPM 估测（起始通量自相关 + 倍半频消歧）**：
   - 按 `10ms` 帧步长同时计算帧 RMS 能量差分与高频一阶差分通量（Half-Wave Rectified Flux），结合局部滑动均值自适应门限构建起始包络（Onset Strength Envelope）。
   - 在 `60–185 BPM` 区间执行归一化自相关，对主峰邻域进行抛物线亚帧滞后（sub-frame lag）插值后再四舍五入为整数 BPM，并引入音乐速度先验与倍/半频谐波一致性检验（区分 `120 BPM` 与其双倍周期 `60 BPM` 混叠，同时保护慢速曲目不被 8 分音符细分误倍频），输出 `bpm` 与 `bpm_confidence`。
3. **调性与调式估测（Krumhansl-Schmuckler 12 音高类 Chroma）**：
   - 使用纯 Python Radix-2 Cooley-Tukey FFT 在均匀采样的 Hann 窗帧上提取 `80–2400 Hz` 功率谱并折叠为 12 维音高类色度向量（Chroma `C` ~ `B`）。
   - 与经典 Krumhansl-Kessler 大/小调认知权重模板计算 24 调 Pearson 相关系数，确定主调（`key_root` / `key_scale`）与置信度，并基于特征音级能量比（`#4`、`b7`、`nat6`、`b2`）进一步细分为六大现代调式：`ionian`、`aeolian`、`dorian`、`lydian`、`phrygian`、`mixolydian`。
4. **声学画像、预设匹配与积木推荐**：
   - 同步输出 10 项客观声学指标（`spectral_centroid_hz`、`spectral_flatness`、`low/mid/high_band_ratio`、`onset_density_hz`、`stereo_width`、`rms_dbfs`、`crest_factor_db`、`dynamic_swell_db`）。
   - 映射为 4 维制作人语义标签：`brightness`（`warm` / `balanced` / `bright`）、`rhythm`（`ambient` / `mid-groove` / `driving`）、`space`（`dry` / `studio` / `wide`）、`dynamics`（`compressed` / `expressive` / `cinematic-swell`）。
   - 与内置 `MUSICIAN_PRESETS`（音乐预设 / 影视 SFX 预设分组过滤）执行多维加权匹配，返回 **Top-3 相似预设**、可一键载入模块化 DAW 的合法 `suggested_blocks`，以及符合 ACE-Music-V1-Flash 提示词契约的双语（`prompt_en` / `prompt_zh`）工作室提示词。

### 2. Python MIR 开源生态参考与「零依赖策略」取舍

在学术与服务端 Python MIR 生态中，以下工具极具代表性：

- **[librosa](https://librosa.org/doc/latest/index.html)**：Python 音乐与音频分析事实标准库，提供 STFT/CQT、HPSS（谐波-打击乐分离）、Chroma、动态规划节拍追踪等完整原语。
- **[Essentia](https://essentia.upf.edu/)**：由西班牙庞培法布拉大学 MTG 实验室维护的 C++/Python 高性能 MIR 框架，内置流派/情绪/乐器分类器与响度/调性提取管线。
- **[Beat This! (ISMIR 2024)](https://arxiv.org/abs/2407.21658)**：Foscarin 等人提出的免 DBN（Dynamic Bayesian Network）端到端节拍与小节首拍（Downbeat）追踪模型，通过 Transformer 与旋转位置编码显著降低对复杂拍号与变速音乐的后处理依赖。

**为何 Tape Deck 坚持 Layer 1 零 Python 依赖？**
1. **跨平台轻量打包**：Tape Deck 同时分发 Electron 桌面端（Windows / Linux / macOS）与纯 Python CLI；Layer 1 不依赖第三方包，源码版装好 Python 就能用；安装版另带 `numpy`、`onnxruntime` 和 FFmpeg，供 ONNX 听音、NES 渲染、芯片音乐质检和解码使用，而 `scipy` / `librosa` / `torch` / `essentia` 会使安装包再膨胀数百 MB 到数 GB，且在 Windows/ARM64 及不同 Python 次版本间带来繁重的二进制 Wheel 兼容风险。
2. **确定性与 CI 极速验证**：纯标准库（`math` / `array` / `wave` / `struct`）配合预计算旋转因子的 Radix-2 FFT 在 90 秒音频上仅耗时约 `0.2–0.4s`，在无 GPU、无三方包的裸 Python CI 环境与用户本地机器上行为 100% 一致。
3. **清晰职责边界**：本地 MIR 负责确定性、低延迟的客观声学基线（BPM、调性、能量、声场、动态）；更深层的神经语义理解与转谱则通过松耦合的 Layer 2（HTTP `input_audio` 接口）与 Layer 3（独立 `SheetSage2` 转谱引擎）按需接入。

---

## 三、Layer 2：可选外挂多模态音频大模型（Multimodal Audio LLM）

### 1. 统一接入协议：OpenAI 兼容 `input_audio` 接口

Layer 2 采用业界已广泛标准化的 OpenAI 兼容 Chat Completions 音频多模态协议（`POST {api_base}/chat/completions`），任何支持该格式的本地推理服务或云端网关均可无缝插拔，无需为每个厂商编写私有 SDK：

```json
{
  "model": "Qwen/Qwen2.5-Omni-7B",
  "temperature": 0.3,
  "messages": [
    {
      "role": "system",
      "content": "You are an expert music producer for ACE-Music-V1-Flash. Trust the provided MIR BPM and Key anchors and return JSON with prompt_en, prompt_zh, and caption."
    },
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "Local MIR anchor: duration=32.0s, bpm=120, key=C major (ionian), brightness=bright, rhythm=driving, space=studio."
        },
        {
          "type": "input_audio",
          "input_audio": {
            "data": "<base64-encoded-mp3-or-wav-snippet-<=25s>",
            "format": "mp3"
          }
        }
      ]
    }
  ]
}
```

### 2. 本地与云端模型选型与 12 GB 消费级显卡部署指南

面向桌面端主力硬件 **RTX 4070 SUPER（12 GB VRAM）** 级别消费级显卡，关键模型对比如下：

| 模型 / 方案 | 参数规模与类型 | 显存占用（推理） | 部署方式 | 核心音乐理解优势 |
| --- | --- | --- | --- | --- |
| **NVIDIA Audio Flamingo 2** | ~3B 级专用音频理解多模态模型 | **约 8–12 GB VRAM**（FP16/BF16，12 GB 显卡可直接完整常驻） | 本地 Hugging Face / FastAPI OpenAI 兼容桥接 | 轻量级长音频理解与节奏/氛围推理，在 12 GB 显存上可原生半精度部署 |
| **NVIDIA Audio Flamingo 3 / Music Flamingo** | **Audio Flamingo 3（7B）** / **Music Flamingo（~8B）** 音乐理解多模态模型 | BF16 约 **16–20 GB**；**INT4 量化约 8–10 GB**（适配 12 GB 显卡） | 本地 Hugging Face / FastAPI OpenAI 兼容桥接（或 24 GB 显卡直接 BF16） | 专为长音频与乐理感知优化，支持整曲级和声、节奏、配器、曲式段落与混音质感细腻描述 |
| **[Qwen2-Audio-7B-Instruct](https://huggingface.co/Qwen/Qwen2-Audio-7B-Instruct)** | 7B 音频-文本多模态指令模型 | BF16 约 **16–20 GB**；**INT4 / AWQ 约 8–10 GB**（适配 12 GB 显卡） | `pip install "vllm[audio]"` + `vllm serve` 原生暴露 `input_audio` 接口 | 中英文双语音乐理解极佳，直接遵循 JSON 结构化输出指令 |
| **[Qwen2.5-Omni-7B](https://huggingface.co/Qwen/Qwen2.5-Omni-7B)** | 7B 全模态（音频/视频/文本）统一模型 | BF16 约 **16–20 GB**；**INT4 / AWQ 约 8–10 GB**（Thinker-only 推理更省显存） | `vllm serve`（参考 [vLLM Multimodal Inputs 文档](https://docs.vllm.ai/en/latest/features/multimodal_inputs.html)）或云端 DashScope | 较 Qwen2-Audio 进一步提升复杂编曲、人声语种、情感细微度与指令遵从度 |
| **[LP-MusicCaps](https://arxiv.org/abs/2307.16372)**（方法范式） | 轻量音频编码器 + 伪标注标题生成 | < 4 GB VRAM（传统编码-解码架构） | 学术基准 / 标签到自然语言标题范式 | 奠定了「音乐标签 → LLM 伪标注 → 端到端音频标题生成」的经典数据与训练范式，是当代 Music Captioning 的理论基石 |
| **云端 OpenAI 兼容网关** | DashScope（Qwen-Audio / Qwen-Omni）、Gemini OpenAI 兼容端点、OpenRouter、OpenAI（`gpt-4o-audio-preview`） | **0 GB 本地显存**（与本地 ACE-Music-V1-Flash 零显存争抢） | 在设置中填写 `api_base`、`api_key`、`model` 即可启用 | 适合 12 GB 显卡同时运行本地 ACE-Music-V1-Flash 时零开销获得旗舰级音色解析 |

> [!TIP]
> **本地 vLLM 一键启动示例（兼容 `input_audio`）**
> ```bash
> pip install "vllm[audio]"
> # 24 GB 显卡可直接以原生 BF16 启动未量化官方权重：
> vllm serve Qwen/Qwen2-Audio-7B-Instruct --max-model-len 4096 --port 8090
> # 12 GB 显卡请对 BF16 权重启用 bitsandbytes 在线 4-bit 量化（或改用社区预量化 AWQ 仓库后再配合 --quantization awq，勿对未量化 BF16 仓库直接传 --quantization awq）：
> vllm serve Qwen/Qwen2-Audio-7B-Instruct --quantization bitsandbytes --load-format bitsandbytes --max-model-len 4096 --port 8090
> ```
> 若同时在单张 12 GB 显卡（如 RTX 4070 SUPER）上运行 `ACE-Music-V1-Flash`（已占约 8–10 GB 显存），推荐采用 **「云端 OpenAI 兼容端点」** 或 **「先反推后卸载」** 策略，避免本地双大模型显存 OOM。

### 3. 核心工程最佳实践：Hybrid MIR + LLM 混合融合

纯端到端多模态 Audio LLM 在直接听音时普遍存在两个结构性短板：
1. **节奏倍/半速漂移与 BPM 数值幻觉**（将 120 BPM 写成 90 或 140 BPM，或混淆 72 / 144 BPM）；
2. **调号估测不稳定**（尤其在移调、复杂爵士延伸和弦或短片段中容易臆测错误主调）。

因此，Tape Deck 在 `style_reverse.py` 中强制采用 **Hybrid MIR + LLM Fusion（混合融合）** 范式：
1. **先执行 Layer 1 本地 MIR**：提取确定性的 `duration_seconds`、`bpm`（及置信度）、`key_label`、`suggested_mode` 与 4 维声学描述符；
2. **将 MIR 事实锚定注入 Prompt**：在发往 Layer 2 的 `user` 消息中明确声明本地测得的 BPM、调性与声场动态为 Ground Truth，指示 LLM 专注补充高阶语义维度（具体乐器演奏法、合成器/复古硬件音色、人声性别与唱腔、音乐年代、混音空间与母带质感）；
3. **严格超时与零警告优雅降级**：若 Layer 2 出现网络超时、HTTP 4xx/5xx 或非法 JSON，自动记录 `multimodal_error` 并无缝回退至 Layer 1 结果（`analyzer="local-mir"`），保证反推流程永不中断且零套接字泄漏。

---

## 四、Layer 3：音频转乐谱与主旋律保真翻唱（Audio-to-Score）

当用户不仅希望复刻参考音频的「风格氛围」，还希望**精确保留原曲的主旋律线条与和声走向**并迁移到全新编曲风格（例如将一段人声清唱或钢琴小样翻唱为 8-bit 红白机、交响史诗或国风古筝版）时，需要启用 Layer 3 音频转谱层：

- **推荐引擎**：**[`m-a-p/SheetSage2`](https://huggingface.co/m-a-p/SheetSage2)**
  - **核心架构**：基于 `MERT-v2-FullSong` 全曲音乐表征骨干网络，将原始音频直接转录为带拍号、调号、和弦符号与主旋律音符的结构化乐谱（Lead Sheet Transcription）。
  - **输出资产**：标准 `score.abc`（ABC Music Notation v2.1）、MIDI 文件以及时间戳事件序列（events）。
  - **原生 `acemusic` 引擎集成**：
    - 权重配置与自检：`acemusic sheetsage2 <folder>` 用于配置并校验本地 SheetSage2 权重目录；
    - 实际转谱与翻唱：通过 `./tape-deck cover <reference_audio>` 或服务 API `POST /api/library/upload` + `POST /api/sessions/{id}/score`（结合 `score`、`score_semitones`、`score_octaves` 与 `abc=True`）提取 `score.abc` 并驱动 ACE-Music-V1-Flash Stage 1b/2 进行高保真旋律约束生成。
- **与 Layer 1 / Layer 2 的黄金联动工作流**：
  1. **Layer 1 + Layer 2** 反推目标风格参考曲（Style Reference）的编曲、乐器、混音与调式提示词；
  2. **Layer 3（SheetSage2）** 提取源旋律音频（Melody Reference）的 `score.abc`；
  3. 在 Tape Deck 中将「风格提示词 + `score.abc` + 可选移调 `score_semitones`」组合生成，实现真正的 **Melody-Preserving Style-Transfer Cover（旋律保真风格迁移翻唱）**。

---

## 五、权威参考链接索引

- **SheetSage2（Audio-to-Score）**：https://huggingface.co/m-a-p/SheetSage2
- **vLLM 多模态音频输入与服务规范**：https://docs.vllm.ai/en/latest/features/multimodal_inputs.html
- **Qwen2-Audio-7B-Instruct 模型卡片**：https://huggingface.co/Qwen/Qwen2-Audio-7B-Instruct
- **Qwen2.5-Omni-7B 模型卡片**：https://huggingface.co/Qwen/Qwen2.5-Omni-7B
- **LP-MusicCaps 论文（LLM-Based Pseudo Music Captioning）**：https://arxiv.org/abs/2307.16372
- **Beat This! 论文（ISMIR 2024, DBN-Free Beat Tracking）**：https://arxiv.org/abs/2407.21658
- **librosa 官方文档**：https://librosa.org/doc/latest/index.html
- **Essentia 官方站点（UPF MTG）**：https://essentia.upf.edu/
