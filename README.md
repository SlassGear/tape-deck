# ACE Music Studio

[简体中文](#简体中文) · [English](#english)

<p align="center">
  <img src="desktop/branding/icons/128x128.png" alt="ACE Music Studio" width="96" />
</p>

<p align="center">
  <strong>Local-first AI Music Creation Desktop Client &amp; CLI powered by <a href="https://huggingface.co/ACE-Music/ACE-Music-V1-Flash">ACE-Music-V1-Flash</a></strong><br/>
  Windows x64 · Linux x64 · Offline 8-Genre A/B Audio Showcase · Online Prompt Template Library · 简体中文 / English
</p>

<p align="center">
  <img src="docs/screenshots/14-simple-studio-zh-dark.png" alt="Suno-style Simple Mode (ShadcnUI Dark)" width="49%" />
  <img src="docs/screenshots/15-simple-studio-en-light.png" alt="Suno-style Simple Mode (ShadcnUI Light)" width="49%" />
</p>
<p align="center">
  <img src="docs/screenshots/07-modular-studio-zh-dark.png" alt="Pro Modular DAW Studio (ShadcnUI + DAW)" width="49%" />
  <img src="docs/screenshots/16-knowledge-hub-zh-dark.png" alt="Built-in Music Knowledge Hub & Official Reference" width="49%" />
</p>
<p align="center">
  <img src="docs/screenshots/18-style-reverse-zh-dark.png" alt="Audio-Driven Style Reverse-Engineering Card" width="49%" />
  <img src="docs/screenshots/19-retake-dialog-zh-dark.png" alt="Native Engine Retake Split-Timeline Dialog" width="49%" />
</p>

---

<a id="简体中文"></a>
## 简体中文

**ACE Music Studio** 是基于开源本地音乐模型 [ACE-Music/ACE-Music-V1-Flash](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash) 构建的跨平台桌面音乐创作客户端与命令行工具，支持 Windows 与 Linux 自动打包、本地环境一键配置、离线包导入，以及与 [slassgear.com](https://slassgear.com) 同步的在线提示词模板与音频案例库。

### 核心特性

- **音频驱动创作闭环（V6 · 风格逆向 + 原生 Retake 续写重做 + SheetSage2 扒谱翻唱）**：
  - **风格逆向（Audio → Style）**：支持在简约模式与专业工坊直接拖入或选择 `.mp3`/`.wav`/`.flac`/`.ogg`/`.m4a`/`.aac` 参考音频。默认 100% 离线零额外模型的本地声学剖析器（`< 1.5s` 提取实测 BPM、24 调式 Krumhansl-Schmuckler 调性、明暗/律动/空间/动态画像、Top-3 最接近内置预设与双语风格提示词）；可选接入 OpenAI 兼容多模态音频 LLM（如本地 `vLLM` + `Qwen2.5-Omni-7B` / `Qwen2-Audio-7B` / `Audio Flamingo 2` 或云端接口，API Key 严格本地 `0600` 存储且 IPC 脱敏），失败无感回退本地分析。
  - **引擎原生续写重做（Retake）**：打通官方 `POST /api/sessions/{id}/retake`，任意已生成作品点击「局部重做」打开双段可视时间轴弹窗，保留前 `N` 秒音色与动机、从切分点重新演绎 1–2 个新版本并标示 `Retake @0:XX` 徽章同列对比。
  - **音频扒谱翻唱（Cover / SheetSage2）**：打通官方 `POST /api/library/upload` + `POST /api/sessions/{id}/score` 与 `acemusic sheetsage2`，一键转录参考音频为 ABC 乐谱注入专业工坊并支持移调/八度变换。
  - 新增外部模型与工具选型专题研究文档 [05_AUDIO_ANALYSIS_MODELS_AND_TOOLS.md](docs/knowledge/05_AUDIO_ANALYSIS_MODELS_AND_TOOLS.md)，同步收录入客户端内置「知识与手册」页签与 `qa check-static` 硬规范门禁。
- **ShadcnUI 默认风格 + DAW 特色组件 + 渐进式双模式（V5 架构）**：默认进入 **「简约创作（类 Suno 新手模式）」**——零乐理/参数门槛、支持案例速选试听、氛围卡与案例卡拖拽入画布（DND）及 `.txt`/`.lrc` 歌词文件拖放，一键生成 2 首 A/B 对比；顶部一键切换 **「专业工坊（模块化 DAW）」** 无缝共享状态，包含 42 套预设、7 大音色家族 × 9 大机架 × 79 积木、8 套曲式蓝图（含现代流行双副歌 + Bridge）、跨轨/同轨 DND 重排、拖出删除区与 `.abc` 乐谱拖放，并将高阶引擎采样参数（`midpoint` / `ab3` / `euler`、Steps、CFG、Temperature、Loop Penalty、Lock Plan、ABC）默认折叠隐藏。
- **本地音乐创作知识聚合库 + 硬规范量化质检门禁**：沉淀完整 [知识聚合库](docs/knowledge/README.md)（含 [ACE-Music-V1-Flash 官方底层指南](docs/knowledge/01_ACE_MUSIC_V1_FLASH_OFFICIAL_GUIDE.md)、[乐理与编曲理论](docs/knowledge/02_MUSIC_THEORY_AND_ARRANGEMENT.md)、[6 大新手/专家用户故事](docs/knowledge/03_BEGINNER_VS_PRO_UX_AND_USER_STORIES.md) 与 [12 条权威原始出处](docs/knowledge/04_SOURCES_AND_CITATIONS.md)，并在客户端内置「知识与手册」页签随时查阅）；配套 [硬规范质检标准](docs/QA_SPEC.md) 与 `./acemusic-cli qa check-static / check-prompt / check-case` 自动化门禁，直接接入 Linux + Windows 2025 双平台 CI。
- **影视音效（Film & Cinema SFX）极速工作流**：修复底层 `abc: false` 显式透传并锁定提示词，实测 `2.5s–5.5s` 短音效在 RTX 4070 SUPER 仅需 **3.7–4.5 秒**出声；内置 **6 套纯影视级 SFX 预设**（好莱坞预告片低音重击 Braam、悬疑恐怖推进 Riser、高速镜头切换风声 Whoosh、影视爆破冲击波、电影重击撞击声、科幻时空门开启能量涌动），支持 `1.0–10.0s` 精细滑块、默认 `×4` 变体连抽、**自动静音裁切 + 零点防爆音淡入淡出 + `-1 dBFS` 峰值归一化**与 WAV 直出，并提供独立 CLI 命令 `./acemusic-cli sfx`。
- **42 套预设 + 6 轴实测质检（98.21/100）+ 24 首真实离线案例库**：所有 36 套音乐预设已按类型升级至合理时长（60s–135s）与完整 6–10 段曲式结构（含完整双副歌 + Bridge 中英歌词），且全部 42 套预设试听样本均已按 V4 完整时长实机重生成并通过质检；内置 **24 首真实 48 kHz 立体声可离线试听案例**（8 大风格 60s–90s A/B 对比 + 2 首 120s 双副歌+Bridge 中英人声示范 + 6 首纯影视音效 SFX），另附完整 [专业音乐人提示词教学手册](docs/MUSICIAN_HANDBOOK.md)、[42 预设实测质检报告](docs/QA_REPORT.md) 与 [AI Agent Skill](skills/ace-music-studio/SKILL.md)。
- **一键本地部署与离线包支持**：自动检测 NVIDIA 显卡并推荐精度，内置 Hugging Face / ModelScope 与清华 PyPI 镜像源切换，支持导入 Windows 离线包原地挂载权重。
- **完整双语与明暗主题**：原生支持简体中文与英语即时切换，提供深色工作室 / 浅色明亮 / 跟随系统三种主题。
- **桌面端与 CLI 共用引擎**：安装包内置独立免安装命令行入口 `ace-music-studio`（源码目录内可直接运行 `./acemusic-cli`），方便脚本与批处理调用。

### 快速开始

1. 前往 [Releases](https://github.com/winkidney/ace-music-studio/releases) 下载对应平台安装包：
   - **Windows x64**：`ACE-Music-Studio-0.1.0-win-x64.exe`（安装版）或 `.zip`（便携版）
   - **Windows 离线包（夸克网盘 · 含安装包 + 原生 `acemusic.exe` + 8.6 GiB 模型权重）**：[ACE Music Studio ｜ 持续更新](https://pan.quark.cn/s/73ae2b7d467f)（永久有效、无提取码）
   - **Linux x64**：`ACE-Music-Studio-0.1.0-linux-x86_64.AppImage` 或 `.tar.gz`
2. 启动后可直接进入「**模板与案例库**」试听全部 16 首实测音乐并一键套用模板。
3. 需要本地 GPU 生成新音乐时，进入「**引擎与设置**」点击「**一键自动部署环境与模型**」（或点击「**导入离线包**」），部署完成后启动服务即可创作。

### CLI 使用示例

```bash
# 查看本地部署状态
./acemusic-cli doctor

# 一键部署二进制、GPU 运行时与模型权重
./acemusic-cli deploy --source huggingface

# （可选）单独常驻启动 / 停止后台推理服务；若未手动常驻，客户端与 CLI 会随启动/退出自动拉起并关闭服务，不占用后台显存
./acemusic-cli service start
./acemusic-cli service stop

# 命令行直接生成音乐（支持提示词或内置预设）
./acemusic-cli gen --preset 8bit-bgm -d 30 -o outputs/tracks/game.mp3
./acemusic-cli gen --preset lofi-chill --ambient -d 45 --seed 42 -o outputs/tracks/lofi.flac
./acemusic-cli gen "Warm jazz piano trio, brushed drums, instrumental" --bpm 92 --key "B♭ major" --abc -o outputs/tracks/jazz.mp3

# 音乐家模式（42 预设列表、双语编译、自定义编配生成、100 分制质检）
./acemusic-cli musician presets
./acemusic-cli musician show 01-8bit-virtuoso
./acemusic-cli musician compile --preset 08-lofi-tokyo-rain --bpm 72 --key "D minor" --lang zh-CN --json
./acemusic-cli musician gen --preset 13-orchestra-epic-symphony --lock-plan -o outputs/tracks/symphony.mp3
./acemusic-cli musician qa --presets 01-8bit-virtuoso,37-sfx-cinema-boom-braam --skip-existing

# 影视音效 SFX 极速生成（自动裁静音 + 防爆音淡入淡出 + -1 dBFS 峰值归一化）
./acemusic-cli sfx --preset 37-sfx-cinema-boom-braam --takes 4 -f wav
./acemusic-cli sfx "Massive Hollywood trailer sub-bass impact boom, no melody" -d 4.0 -o outputs/sfx/boom.wav

# 硬规范质检门禁（零 GPU 静态门禁 / 提示词生成前预检 / 单案例 100 分制验收）
./acemusic-cli qa check-static
./acemusic-cli qa check-prompt "Warm lo-fi beats, dusty Rhodes piano, 78 BPM" -d 90
./acemusic-cli qa check-case --id 01-8bit-bgm-generic --json

# V6 音频驱动创作（参考音频风格逆向 / 续写局部重做 Retake / SheetSage2 扒谱翻唱 Cover）
./acemusic-cli reverse examples/showcase/audio/01_8bit-bgm_ambient.mp3 --json
./acemusic-cli reverse reference.mp3 --generate -d 60 -o outputs/tracks/inspired.mp3
./acemusic-cli retake <session_id> --at 18.0 --seed 2026 -o outputs/tracks/retake.mp3
./acemusic-cli cover melody.wav "8-bit chiptune adventure synth" --transpose 2 -o outputs/tracks/cover.mp3
```

### AI Agent Skill 集成

本仓库在 `skills/ace-music-studio/` 提供了标准 Agent Skill（`SKILL.md` + `references/presets.md` + `references/musician-schema.md`），可直接复制到 `~/.agents/skills/ace-music-studio/` 或 `.claude/skills/ace-music-studio/`，让 AI 编程助手自动选择 36 种预设、编辑乐器/调式/混音参数、调用本地 GPU 生成并运行质检。

---

<a id="english"></a>
## English

**ACE Music Studio** is a cross-platform local-first AI music generation desktop client and CLI powered by [ACE-Music/ACE-Music-V1-Flash](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash), featuring automated Windows & Linux builds, one-click local GPU setup, offline bundle import, and an online + built-in Prompt Templates & Audio Showcase Library synced with `slassgear.com`.

### Highlights

- **Audio-Driven Creation Loop (V6 · Style Reverse + Native Retake + SheetSage2 Cover)**: Drag & drop or pick any `.mp3`/`.wav`/`.flac`/`.ogg`/`.m4a`/`.aac` reference track for instant offline zero-dependency MIR acoustic profiling (BPM, 24-key Krumhansl-Schmuckler detection, brightness/rhythm/space/dynamics, Top-3 closest built-in presets, bilingual prompts) with optional pluggable OpenAI-compatible Multimodal Audio LLM enrichment (`Qwen2.5-Omni-7B` / `Qwen2-Audio` / `Audio Flamingo 2`), native `POST /api/sessions/{id}/retake` split-timeline continuation dialog, and `SheetSage2` audio-to-ABC cover transcription.
- **Unified Modular Drag-and-Drop Studio (V4/V5 ShadcnUI + DAW + Film SFX)**: Merges Suno-style beginner Simple Mode, structured Pro DAW composing, and Film & Cinema SFX — drag or click-insert any of **42 presets** (36 full-form music + 6 pure Film & Cinema SFX), 7 starter combos, 7 timbre families × 9 ensembles × 79 blocks, 8 structure blueprints (including full Pop Dual-Chorus + Bridge), 8 modes, 10 motifs, and 22 mixing/SFX chains into **Global** or **Per-Stage** slots, with live duration-vs-structure health warnings, single-block **Bypass**, Suno-style **×2/×4** auditioning, and fast 1.0–10.0s Film SFX DSP workflow (trim silence + fade + -1 dBFS normalize).
- **42 QA-Verified Presets (98.21/100) + Vocal Lyrics + AI Skill**: Full instrumental, vocal (explicit `zh` / `en` / `ja` / `ko` language selector + dual-chorus/bridge skeletons), and Film SFX modes with full-length 60s–120s preset audition samples, live bilingual (`en` & `zh-CN`) prompt compilation, [Musician Handbook](docs/MUSICIAN_HANDBOOK.md), [QA Report](docs/QA_REPORT.md), and an installable [AI Agent Skill](skills/ace-music-studio/SKILL.md).
- **Zero-GPU Offline 24-Track Showcase & Online Library**: Ships with 24 real 48 kHz stereo offline showcases (16 upgraded 60s–90s 8-genre A/B benchmarks + 2 full 120s Dual-Chorus/Bridge ZH & EN vocals + 6 Film & Cinema SFX cues), plus curated templates synced from `https://slassgear.com/music/library/index.json` with SHA-256 verification.
- **Automated Local Engine Management**: Detects GPU hardware and recommends precision, installs the official `acemusic` binary, Python/PyTorch/vLLM runtime, and model weights (Hugging Face / ModelScope + PyPI mirror options), or mounts a verified offline bundle in-place.
- **Bilingual & Themed**: Instant Simplified Chinese (`zh-CN`) / English (`en`) switching and Dark / Light / System themes.

### Development & Packaging

```bash
# One-command desktop dev launch (auto-installs desktop deps if missing)
make dev            # Build UI and launch Electron desktop app
make dev-hot        # Launch Vite HMR dev server + Electron with live reload
make dev-demo       # Launch Electron in offline demo/fixture mode (no GPU needed)

# Run tests & build installers
make test           # Python backend unit tests
make e2e            # Build UI + headless Electron Playwright E2E tests
make pack           # Package Linux AppImage/tar.gz or Windows NSIS/zip + checksums
```

### License & Credits

- ACE Music Studio code: [MIT License](LICENSE)
- Third-party software & model weights: see [THIRD_PARTY.md](THIRD_PARTY.md) (ACE Music V1 Flash code is Apache 2.0; weights are under the ACE Music v1 Flash Community License).
