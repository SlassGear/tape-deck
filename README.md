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
  <img src="docs/screenshots/01-studio-zh-dark.png" alt="Studio View" width="49%" />
  <img src="docs/screenshots/02-library-zh-dark.png" alt="Templates & Showcase Library" width="49%" />
</p>

---

<a id="简体中文"></a>
## 简体中文

**ACE Music Studio** 是基于开源本地音乐模型 [ACE-Music/ACE-Music-V1-Flash](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash) 构建的跨平台桌面音乐创作客户端与命令行工具，支持 Windows 与 Linux 自动打包、本地环境一键配置、离线包导入，以及与 [slassgear.com](https://slassgear.com) 同步的在线提示词模板与音频案例库。

### 核心特性

- **音乐家模式（36 种专业可编辑预设 + 向导式编曲 + AI Skill）**：内置涵盖游戏复古、Lofi、交响管弦、流行摇滚/中英人声、爵士民谣原声、国风与电子氛围共 **36 种**结构化预设，按「风格预设 → 5 声部乐器编配 → 硬约束乐理与段落 → 情感与氛围 → 后期混音工艺」向导式编辑，实时编译中英双语提示词，并附完整 [专业音乐人提示词教学手册](docs/MUSICIAN_HANDBOOK.md)、[36 预设实测质检报告](docs/QA_REPORT.md) 与标准 [AI Agent Skill](skills/ace-music-studio/SKILL.md)。
- **开箱即用的 8 大风格 × 双提示词案例库（无需显卡可离线试听）**：内置 **8-bit 游戏 BGM、Lofi 音乐、赛博朋克合成器波、史诗电影管弦乐、爵士咖啡馆、国风古韵器乐、原声民谣指弹、深空电子氛围** 共 16 首真实 48 kHz 立体声实测曲目，支持**通用提示词 vs 定制氛围提示词 A/B 同时间点瞬切对比**，另附人声流行、古风抒情、Boss 战、波萨诺瓦、毛毡钢琴、Deep House 等精选模板，并支持从 `slassgear.com` 在线更新。
- **零门槛音乐创作工坊**：支持纯音乐 / 带人声歌词（`[Intro]`、`[Verse]`、`[Chorus]` 等段落快捷插入）、自定义时长（15–180s）、BPM、调式、拍号、随机种子、MP3/FLAC/WAV 导出以及 ABC 乐谱同步生成。
- **一键本地部署与离线包支持**：自动检测 NVIDIA 显卡并推荐精度（RTX 4070 SUPER 12GB 实测 INT8 流式模式生成 30 秒音乐仅需 17–27 秒），内置 Hugging Face / ModelScope 与清华 PyPI 镜像源切换，支持导入 Windows 离线包原地挂载权重。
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

# 启动 / 停止后台推理服务
./acemusic-cli service start
./acemusic-cli service stop

# 命令行直接生成音乐（支持提示词或内置预设）
./acemusic-cli gen --preset 8bit-bgm -d 30 -o outputs/tracks/game.mp3
./acemusic-cli gen --preset lofi-chill --ambient -d 45 --seed 42 -o outputs/tracks/lofi.flac
./acemusic-cli gen "Warm jazz piano trio, brushed drums, instrumental" --bpm 92 --key "B♭ major" --abc -o outputs/tracks/jazz.mp3

# 音乐家模式（36 预设列表、双语编译、自定义编配生成、100 分制质检）
./acemusic-cli musician presets
./acemusic-cli musician show 01-8bit-virtuoso
./acemusic-cli musician compile --preset 08-lofi-tokyo-rain --bpm 72 --key "D minor" --lang zh-CN --json
./acemusic-cli musician gen --preset 13-orchestra-epic-symphony --lock-plan -o outputs/tracks/symphony.mp3
./acemusic-cli musician qa --presets 01-8bit-virtuoso,07-lofi-study-classic --skip-existing
```

### AI Agent Skill 集成

本仓库在 `skills/ace-music-studio/` 提供了标准 Agent Skill（`SKILL.md` + `references/presets.md` + `references/musician-schema.md`），可直接复制到 `~/.agents/skills/ace-music-studio/` 或 `.claude/skills/ace-music-studio/`，让 AI 编程助手自动选择 36 种预设、编辑乐器/调式/混音参数、调用本地 GPU 生成并运行质检。

---

<a id="english"></a>
## English

**ACE Music Studio** is a cross-platform local-first AI music generation desktop client and CLI powered by [ACE-Music/ACE-Music-V1-Flash](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash), featuring automated Windows & Linux builds, one-click local GPU setup, offline bundle import, and an online + built-in Prompt Templates & Audio Showcase Library synced with `slassgear.com`.

### Highlights

- **Guided Musician Mode (36 Editable Presets + Handbook + AI Skill)**: Structured 5-step wizard covering 36 QA-verified presets across Game & Retro, Lo-fi & Chillhop, Orchestral & Cinematic, Pop/Rock/Vocals, Jazz/Folk/Acoustic, and World/Electronic/Ambient, with live bilingual (`en` & `zh-CN`) prompt compilation, [Musician Handbook](docs/MUSICIAN_HANDBOOK.md), [QA Report](docs/QA_REPORT.md), and an installable [AI Agent Skill](skills/ace-music-studio/SKILL.md).
- **Zero-GPU Offline 8-Genre A/B Showcase & Online Library**: Ships with 16 real 48 kHz stereo audio benchmarks across 8 iconic genres (8-bit Game BGM, Lo-fi Chillhop, Cyberpunk Synthwave, Cinematic Orchestral, Cool Café Jazz, Chinese Traditional Guofeng, Acoustic Indie Folk, Deep Space Ambient) comparing Generic vs. Custom Ambient prompts with instant timestamp-synced A/B switching, plus 6 extra curated templates (including English & Mandarin vocal templates). Syncs updates from `https://slassgear.com/music/library/index.json` with SHA-256 verification.
- **Intuitive Music Composer**: Supports Instrumental and Vocal Lyrics modes with section tag helpers, duration slider (15–180s), BPM, key signature, meter, deterministic seed, MP3/FLAC/WAV export, ABC musical score generation, track library search/favorites/remix/export.
- **Automated Local Engine Management**: Detects GPU hardware and recommends precision, installs the official `acemusic` binary, Python/PyTorch/vLLM runtime, and model weights (Hugging Face / ModelScope + PyPI mirror options), or mounts a verified offline bundle in-place.
- **Bilingual & Themed**: Instant Simplified Chinese (`zh-CN`) / English (`en`) switching and Dark / Light / System themes.

### Development & Packaging

```bash
# Run Python unit tests
PYTHONPATH=src python3 -m unittest discover -s tests -v

# Build desktop UI & run headless Electron Playwright E2E tests
npm --prefix desktop ci
npm --prefix desktop run build
npm --prefix desktop test

# Stage relocatable Python + bundled showcase & build installers
python3 desktop/package.py desktop --uv uv
CSC_IDENTITY_AUTO_DISCOVERY=false npm --prefix desktop run pack
python3 desktop/package.py checksums
```

### License & Credits

- ACE Music Studio code: [MIT License](LICENSE)
- Third-party software & model weights: see [THIRD_PARTY.md](THIRD_PARTY.md) (ACE Music V1 Flash code is Apache 2.0; weights are under the ACE Music v1 Flash Community License).
