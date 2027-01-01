<div align="center">

<p>
  <img src="docs/assets/sg-03-cart-256.png" width="96" height="96" alt="SG-03 Tape Deck 卡带徽标" />
  &nbsp;&nbsp;&nbsp;&nbsp;
  <img src="docs/assets/sg-03-unit-256.png" width="96" height="96" alt="SG-03 Tape Deck 作业机体" />
</p>

# SG-03 · Tape Deck

<p>
  <strong>本地作曲工坊 · Local-First AI Music &amp; SFX Workshop</strong><br />
  <sub>原名 <b>ACE Music Studio</b> · 底层引擎由 <a href="https://acemusic.ai">ACE Music</a> 的 <a href="https://huggingface.co/ACE-Music/ACE-Music-V1-Flash">ACE-Music-V1-Flash</a> 驱动 · <a href="https://slassgear.com">SlassGear</a> 创作者工具集成员</sub>
</p>

<p>
  <a href="https://github.com/SlassGear/tape-deck/actions/workflows/ci.yml"><img src="https://github.com/SlassGear/tape-deck/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/SlassGear/tape-deck/releases"><img src="https://img.shields.io/github/v/release/SlassGear/tape-deck?style=flat-square&labelColor=14171D&color=4ADE80" alt="Latest Release" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-FSL--1.1--MIT-3B82F6?style=flat-square&labelColor=14171D" alt="License: FSL-1.1-MIT" /></a>
  <a href="https://slassgear.com/tools/tape-deck/"><img src="https://img.shields.io/badge/SlassGear-SG--03-4ADE80?style=flat-square&labelColor=14171D" alt="SlassGear SG-03" /></a>
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20Linux-252A34?style=flat-square&labelColor=14171D" alt="Windows and Linux" />
  <img src="https://img.shields.io/badge/Audio-48%20kHz%20Stereo-252A34?style=flat-square&labelColor=14171D" alt="48 kHz Stereo" />
</p>

<p>
  <a href="README.md">English</a> ·
  <strong>简体中文</strong> ·
  <a href="#界面与试听">界面与试听</a> ·
  <a href="#核心特性">核心特性</a> ·
  <a href="#快速上手桌面版">快速上手</a> ·
  <a href="#让-ai-代理使用-tape-deck">AI 代理</a> ·
  <a href="#命令行cli与开发构建">CLI</a> ·
  <a href="#质检基准与评分卡">质检基准</a> ·
  <a href="#文档导航">文档</a> ·
  <a href="#许可">许可</a>
</p>

> *履带上驮着 A/B 双开盘磁带。种子锁扣一旦扣上，同一段旋律可以再放一遍。*

</div>

---

**Tape Deck（`SG-03`）** 是一款面向独立游戏开发者与创作者的**本地优先 AI 游戏音乐与影视音效桌面工坊与命令行工具**，支持 **Windows 与 Linux**，采用 **Fair Source（源码可见）· 免费商用 · 禁止收费倒卖、套壳竞品和收费托管**。在本地 NVIDIA 显卡上运行 [ACE-Music-V1-Flash](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash) 直出 **48 kHz 立体声**音频，无需云端订阅；免显卡即可试听 **81 套实测配方**与 **52 首在线案例**，支持纯 CPU 歌曲逆向分析、分轨混音、区间重生成，并可通过 `tape-deck` CLI 与附带的 Agent Skill [让 AI 代理代为创作](#让-ai-代理使用-tape-deck)。

---

## 界面与试听

> **在线试听与交互手册**：无需安装，前往 **[slassgear.com/tools/tape-deck/#showcase](https://slassgear.com/tools/tape-deck/#showcase)** 直接试听 8 大风格基准案例，或阅读带在线试听的图文手册 **[slassgear.com/tools/tape-deck/manual/](https://slassgear.com/tools/tape-deck/manual/)**。

| 快速创作 · 聚焦提示词与多版本抽卡 | 音乐家模式 · 乐器积木与段落编排 |
| :---: | :---: |
| <img src="docs/manual/images/zh/01-quick-lofi.webp" alt="SG-03 Tape Deck 快速创作界面" /> | <img src="docs/manual/images/zh/04-musician-8bit-kage.webp" alt="SG-03 Tape Deck 音乐家模式界面" /> |

| 歌曲逆向 · 纯 CPU 听音反推与三档变奏 | 作品页 · 多轨时间轴、100 分 QA 与后期编辑 |
| :---: | :---: |
| <img src="docs/manual/images/zh/07-reverse-audio.webp" alt="SG-03 Tape Deck 歌曲逆向界面" /> | <img src="docs/manual/images/zh/09-works-qa-post.webp" alt="SG-03 Tape Deck 作品时间轴、QA 评分卡与后期菜单" /> |

<details>
<summary><b>模板与案例库 + 三套内置主题对比</b></summary>
<p align="center">
  <img src="docs/manual/images/zh/08-template-library.webp" width="100%" alt="SG-03 Tape Deck 内置预设与在线案例库" />
</p>
<p align="center">
  <img src="docs/manual/images/shared/10-themes-compare.webp" width="100%" alt="SG-03 Tape Deck 深色工作室、明亮与 SlassGear 主题对比" />
</p>
</details>

---

## 核心特性

- **三种创作方式**：
  - **快速创作**：聚焦式输入栏写一句话或挑选预设，同行调节时长、BPM 与调性，支持 `×1 / ×2 / ×4` 连抽与「多种子抽卡 / 稳健 + 灵感」，风格卡片、`.txt`/`.lrc` 歌词与参考音频可直接拖入编辑区。
  - **音乐家模式**：用可搜索的「声音 / 色彩 / 曲式」积木自由拼装整曲与各段落编排；右侧检查器按当前选中对象呈现设置，标出已修改项并支持一键撤销（`Ctrl+Z`）。
  - **歌曲逆向**：拖入任意 `.mp3`/`.wav`/`.flac`/`.ogg`/`.m4a`/`.aac` 参考音频，纯 CPU 零显存提取 BPM、12-TET 24 调/19 调式、节拍和弦进行与 4 维置信度（仅作参考展示，不写入提示词）、频段均衡、乐器与 13 类声乐画像（内置 PANNs ONNX，可选本机 CLI 或多模态 Audio LLM 精析），自由勾选保留项并按「贴近原编曲 / 换新花样 / 风格混搭」再创作。
- **81 套实测配方与 52 首在线案例（零显卡试听）**：内置 **67 套顶层原型预设 + 14 个内联子变体**（覆盖 9 大原型家族，含 `75` 套完整音乐与 `6` 套影视 SFX）、8 大统一分类、10 套乐团、19 种标准及民族/游戏调式、163 个乐器/音效模块与 9 套曲式蓝图。全部案例与预设试听音频在线按需拉取并带 SHA-256 永久本地缓存（安装包内 **0 MB 音频**）。
- **双路线纯器乐、三档质量与影视 SFX**：支持 **方式① 自然阶段编排**（含无缝**游戏循环模式**）与 **方式② 6 段写谱转纯器乐（`Vocal → Ins`）**；提供 **快速（`ab3/15`）**、**默认（`midpoint/16`）**、**高（`euler50/50`）** 三档生成质量（`abc` 乐谱按需开启，扒谱翻唱与转纯器乐自动启用）；独立 `1.0–10.0s` **影视 SFX** 模式自动裁剪静音、平滑淡入淡出并做 `-1 dBFS` 峰值归一化。
- **完整后期编辑闭环**：支持从切点续写、区间替换 / 插入 / 裁剪、变奏重渲（Rerender）、外部音频编码再编辑与 OGG Vorbis 导出；一键部署 **HTDemucs 4 轨 / 6 轨分轨混音台**并在应用内重新混音；支持五线谱 / 钢琴卷帘 / ABC 乐谱查看与修改（含可选 **SheetSage2** 扒谱翻唱）；内置零额外模型的 `ffmpeg` 720p/1080p 波形/频谱/黑屏 `.mp4` 视频导出。
- **真 5 声道 NES 2A03 合成器与三域可插拔 QA**：零显存纯 CPU（`< 1s`）将任意 ABC 乐谱确定性渲染为纯正 5 声道 NES 2A03 硬件波形（`Pulse 1/2`、4-bit 三角波贝斯、15-bit LFSR 噪声打击乐、1-bit DPCM 芯片鼓）。每首作品自动按三大领域分析器（常规音乐 / 芯片硬件 / 影视音效）输出 100 分 QA 评分卡，区分硬缺陷与非阻断改进提示。
- **格纳库统一环境与离线包管理（`kakunouko`）**：自动识别显卡与推荐精度，支持断点续传联网部署并按固定的 SHA-256 校验（先走 ModelScope 和 slassgear.com，不行再换 GitHub 和 Hugging Face；GPU 运行环境走 PyPI 和 PyTorch 国内镜像）、跨 SlassGear 工具共享模型存储，以及直接选文件夹导入全功能离线包。
- **中英文双语与三套主题**：即时切换 `简体中文` / `English`，提供**深色工作室**、**浅色明亮**、**跟随系统**与可选的 **SlassGear 战术暗色（`#14171D` / `#4ADE80`）**主题，支持 90%–150% 界面缩放。

---

## 快速上手（桌面版）

1. **下载安装**：前往 [GitHub Releases](https://github.com/SlassGear/tape-deck/releases) 或 [slassgear.com 下载页](https://slassgear.com/downloads/#ace-music-studio)（含 Windows 全功能离线包的夸克 / 百度网盘入口）获取安装包：
   - **Windows x64**：`Tape-Deck-<version>-win-x64.exe`（安装版）或 `Tape-Deck-<version>-win-x64.zip`（便携版）
   - **Linux x64**：`Tape-Deck-<version>-linux-x86_64.AppImage` 或 `Tape-Deck-<version>-linux-x64.tar.gz`
2. **免显卡体验**：打开软件后直接进入 **模板与案例库**，无需显卡即可试听全部 52 首实测案例与 81 套预设/变体配方，或体验纯 CPU 歌曲逆向与 NES 2A03 硬件合成。
3. **准备本地生成引擎（NVIDIA GPU）**：点击左下角引擎状态栏即可一键启动服务或打开 **引擎与设置**：
   - **导入离线包（推荐）**：直接选择下载好的格纳库（`kakunouko`）离线包文件夹即可，无需选择清单 JSON（同时继续兼容旧版 `0.2.0` / `0.3.2` 离线包）。
   - **一键联网部署**：自动检测显卡精度，通过国内镜像（ModelScope / 清华 PyPI）或 Hugging Face 断点续传下载并校验 SHA-256。只装或修复 GPU 运行环境时，用 **引擎与设置 → 环境 → GPU 运行环境**。
4. **更新软件**：从 `0.4.3` 起，Tape Deck 启动时会检查新版本（最多每 6 小时一次），也可以在 **引擎与设置 → 外观与常规** 里手动检查。Windows 安装版和 AppImage 可以在应用内下载、校验 SHA-512 并重启安装，每一步都由你点击才进行；有任务在运行时会等它结束，也可以退回上一版。便携版 zip、tar.gz 和源码运行只会打开下载页。歌曲、设置和模型都留在原处。

### 硬件与环境要求

| 使用场景 | 操作系统 | 显存要求 | 推荐配置 |
| --- | --- | --- | --- |
| 案例试听、纯 CPU 歌曲逆向、NES 2A03 合成 | Windows x64 / Linux x64 | 无需独立显卡 | 内置 CPU 与在线缓存库 |
| 本地音乐与音效生成（最低） | Windows x64 / Linux x64 | 6–8 GB NVIDIA 显卡 | `INT4` + `--staged` |
| 本地音乐与音效生成（推荐） | Windows x64 / Linux x64 | 10–16 GB NVIDIA 显卡 | `INT8` / `FP8` |
| 全精度本地生成 | Windows x64 / Linux x64 | 24 GB+ NVIDIA 显卡 | `BF16` |

<details>
<summary><b>从 ACE Music Studio（0.1.0）升级说明</b></summary>

Tape Deck `0.1.0` 曾以 **ACE Music Studio** 名义发布，新版本不再读取旧名下的任何内容：

- **数据只搬一次**：首次启动（桌面端或命令行）会自动将 `~/.ace-music-studio` 改名为 `~/.tape-deck` 并更新内部路径（设置、作品库、模型目录、GPU 运行时），同时将桌面偏好设置从 `ACE Music Studio`（Windows `%APPDATA%` / Linux `~/.config`）搬至 `Tape Deck`，无需重新下载模型。请先关闭旧版应用；若搬迁失败不会改动任何文件并会说明原因，下次启动可重试。
- **新旧目录同时存在时**：优先使用新目录，旧目录原样保留并每次启动提示；移完所需文件后删掉旧目录即可。
- **旧版单独卸载**：Tape Deck 作为新应用安装，不会覆盖旧版。Windows 在「设置 → 应用」中卸载 *ACE Music Studio*（不删数据）；Linux 删除旧的 AppImage/解压目录与快捷方式。
- **Windows GPU 运行时**：搬迁后若检测到 Python 运行时无法启动，「引擎与设置」（及 `tape-deck doctor`）会提示缺失，点击「一键自动部署」（或 `tape-deck deploy`）重建即可，已下载的模型会保留；仍失败时删除 `%USERPROFILE%\.tape-deck\.runtime` 再部署。
- **更换磁盘**：在「设置 → 环境」或使用 `tape-deck data --move <目录>` 整体搬迁（目标盘需支持链接，不能为 exFAT/FAT32）；共用组件目录可用 `tape-deck components folder` 调整。
- **离线包**：给 `0.1.0` 制作的 `ace-offline/` 离线包不再兼容，请使用新版格纳库离线包文件夹导入。
- **环境变量、命令与 Skill**：`ACE_MUSIC_STUDIO_HOME` / `ACE_STUDIO_ROOT` 改为 `TAPE_DECK_HOME`；`ACE_MUSIC_LIBRARY_ORIGIN` 改为 `TAPE_DECK_LIBRARY_ORIGIN`；`ACE_MUSIC_STUDIO_PYTHON` 改为 `TAPE_DECK_PYTHON`。旧命令 `acemusic-cli` / `ace-music-studio` 已由 `tape-deck` 替代；Skill 请替换为 [`skills/tape-deck/`](skills/tape-deck/SKILL.md)。

</details>

---

## 让 AI 代理使用 Tape Deck

Claude Code、Codex 等 AI 代理可以通过 `tape-deck` CLI 自动选预设、调配器与调式、本地生成 48 kHz 音频、分轨混音并执行 QA 质检。

1. **安装 Agent Skill**：

   ```bash
   npx skills add SlassGear/tape-deck
   ```

   或手动将 [`skills/tape-deck/`](skills/tape-deck/SKILL.md) 复制到 `~/.agents/skills/tape-deck/` 或 `.claude/skills/tape-deck/`。
2. **新开一个代理会话**，直接描述创作目标，例如：
   - 「用 Tape Deck 生成一首 60 秒、144 BPM、D 小调可无缝循环的国风 Boss 战 BGM，并跑一遍 QA 评分。」
   - 「逆向分析 `refs/boss.mp3`，保留速度和调性，改成 8-bit 芯片风混搭版本。」
   - 「用影视音效模式一次生成 4 条电影级低频冲击 WAV，挑最好的一条导出。」

> 桌面版与命令行共享同一份数据目录（默认 `~/.tape-deck`）并持有目录锁：代理执行时请先关闭桌面版，完成后再打开桌面端试听结果。

---

## 命令行（CLI）与开发构建

命令入口为 `tape-deck`（源码目录内为 `./tape-deck`）。

### 常用 CLI 命令

```bash
# 检查本地二进制、GPU 运行时、模型权重与服务状态
./tape-deck doctor
./tape-deck deploy --source modelscope    # 或 --source huggingface
./tape-deck service start                 # 可选常驻推理服务

# 快速生成（默认 midpoint/16，--quality fast|default|high，--abc 按需开启）
./tape-deck gen --preset 8bit-bgm -d 30 -o outputs/tracks/game.mp3
./tape-deck gen "温暖爵士钢琴三重奏，刷鼓，纯音乐" --bpm 92 --key "B♭ major" --quality high -o outputs/tracks/jazz.mp3

# 音乐家模式（81 套配方、子变体、循环模式、6 段写谱转纯器乐）
./tape-deck musician presets
./tape-deck musician gen --preset 70-kage-cyber-ninja-8bit --variant boss-phrygian -o outputs/tracks/boss.mp3
./tape-deck musician gen --preset 56-guofeng-battle-anthem --form-transfer -o outputs/tracks/battle_ins.mp3
./tape-deck musician gen --preset 59-guofeng-boss-demon-loop --loop-mode -o outputs/tracks/boss_loop.mp3

# 零显存真 5 声道 NES 2A03 渲染（<1s）与影视 SFX
./tape-deck nes-render outputs/tracks/kage.abc --drums full_5ch_dpcm -o outputs/tracks/kage_nes.wav
./tape-deck sfx --preset 37-sfx-cinema-boom-braam --takes 4 -f wav

# 歌曲逆向、区间替换、6 轨分轨、MP4 导出与存储管理
./tape-deck reverse reference.mp3 --json
./tape-deck replace <session_id> --from 20 --until 30 -o outputs/tracks/replaced.mp3
./tape-deck stems <session_id> --model htdemucs-6s --install -o outputs/stems/demo/
./tape-deck export-mp4 outputs/tracks/boss.mp3 --style waveform --resolution 1080p -o outputs/videos/boss.mp4
./tape-deck components status
./tape-deck data --move /path/to/tape-deck-data
```

### 本地开发与测试

环境要求：**Python 3.12** 与 **Node.js 24+**。`Makefile` 会自动将 `TAPE_DECK_HOME` 指向当前仓库目录，避免影响本机真实 `~/.tape-deck`。

```bash
make bootstrap    # 安装桌面端 Node 依赖并拉取格纳库组件（desktop/kit）
make dev-demo     # 离线演示模式启动 Electron（无需 GPU）
make dev          # 构建前端并以完整本地 Python 后端启动 Electron
make test         # 运行 Python 后端单元测试
make e2e          # 构建前端并运行无头 Electron Playwright E2E 测试
make pack         # 打包当前平台安装包并生成 SHA256SUMS
```

提交 Pull Request 前请确保以下必过门禁全部通过：

```bash
TAPE_DECK_HOME="$PWD" PYTHONUTF8=1 PYTHONPATH=src python3 -W error::ResourceWarning -m unittest discover -s tests -v
TAPE_DECK_HOME="$PWD" ./tape-deck qa check-static --root .
TAPE_DECK_HOME="$PWD" ./tape-deck qa check-reverse --root . --require-onnx
npm --prefix desktop run build && npm --prefix desktop test
```

---

## 质检基准与评分卡

所有预设、非标调式与控制能力均在本地 GPU（`RTX 4070 SUPER`，`ACE-Music-V1-Flash`）上实测打分，并由无 GPU CI 门禁守护（`2027-01-01` 快照，与 [`docs/QA_REPORT.md`](docs/QA_REPORT.md) 及 [`docs/qa_benchmark_summary.json`](docs/qa_benchmark_summary.json) 同步）：

| 质检层级 / 门禁 | 实测得分 | 通过率 | 核心指标与门禁说明 |
| --- | ---: | ---: | --- |
| **项目综合验收得分** | **97.59 / 100 (S)** | **PASS** | 门槛 `>= 90.0`；同步记录于 `QA_REPORT.md`、`qa_benchmark_summary.json` 与 CI |
| **Tier 1 · 静态资产与提示词门禁** | **100.0 / 100** | **81 / 81** | 67 顶层预设 + 14 内联变体（9 家族）= 81 套配方（`75` 音乐 + `6` 音效）、52 案例、163 模块、19 调式、Rule 9 `75/75`、Prompt Lint `100.0`、0 冲突（`qa check-static`） |
| **Tier 2 · 18 维控制力专项消融** | **96.43 / 100 (S)** | **18 / 18** | 基础 6 维（`99.68`）+ 风格逆向、切点续写、ONNX 听音、民族调式、ABC 骨架、区间编辑、分轨/MP4、自然编排、极速转谱、游戏 OST 与 12-TET 调式逆向 |
| **Tier 3 · 全量 81 配方实测音频** | **96.35 / 100 (S)** | **81 / 81** | `75` 套完整音乐 + `6` 套影视 SFX · 最低分 **92.2 (A)** · 全员 `>= 90.0`（Rule 6 & Rule 10） |
| **Rule 8 · 强制 CPU ONNX 逆向门禁** | **97.86 / 100 (S)** | **9 / 13 精准命中** | 本地 PANNs MobileNetV2 ONNX（~20 MB，零显存）· `min 92.6`，`fp = 0` · Linux / Windows CI 双平台强校验（`--allow-fallback` 烟测 `80.30`） |
| **桌面端交互能力** *（不计入综合总分）* | **92.7 / 100 (A)** | **9 / 9** | 配方还原、逆向保留开关、时间轴、乐谱编辑、快速创作与队列、区间编辑/分轨/MP4、双路线时间轴与实时 QA |

本地复现 CI 门禁：`./tape-deck qa check-static --root .` 与 `./tape-deck qa check-reverse --root . --require-onnx`。全部 81 配方逐曲声学指标与消融记录见 [`docs/QA_REPORT.md`](docs/QA_REPORT.md)。

---

## 文档导航

| 主题 | 链接 |
| --- | --- |
| 在线交互式图文手册（含试听与标注截图） | [简体中文](https://slassgear.com/tools/tape-deck/manual/) · [English](https://slassgear.com/en/tools/tape-deck/manual/) |
| 仓库内图文使用手册 | [docs/USER_MANUAL.md](docs/USER_MANUAL.md) |
| 音乐家模式提示词与编曲手册 | [docs/MUSICIAN_HANDBOOK.md](docs/MUSICIAN_HANDBOOK.md) |
| 引擎机制、乐理与世界民族调式知识库 | [docs/knowledge/README.md](docs/knowledge/README.md) |
| 信息架构与 Calm-UI 设计基线 | [docs/DESIGN_INFORMATION_ARCHITECTURE.md](docs/DESIGN_INFORMATION_ARCHITECTURE.md) |
| QA 硬规范、评测方法论与完整实测报告 | [QA_SPEC.md](docs/QA_SPEC.md) · [QA_METHODOLOGY.md](docs/QA_METHODOLOGY.md) · [QA_REPORT.md](docs/QA_REPORT.md) · [qa_benchmark_summary.json](docs/qa_benchmark_summary.json) |
| 第三方组件许可与视觉识别规范 | [THIRD_PARTY.md](THIRD_PARTY.md) · [LICENSE-VI.md](LICENSE-VI.md) |

---

## 许可

本软件采用 **[`FSL-1.1-MIT`](LICENSE)**（Functional Source License, Version 1.1, MIT Future License，功能源许可，2 年后自动转 MIT），以英文许可正文为准：

- **个人与商业免费使用**：个人、独立团队和公司都可以免费使用，包括商用；保留版权和许可声明即可免费转发。
- **2 年内禁止商业竞品、收费倒卖与收费托管**：每个版本发布后 2 年内，禁止收费倒卖、套壳竞品和收费托管。
- **满 2 年自动转为 MIT**：每个版本在发布满 2 周年时自动转为 MIT 许可。
- **你的产出归你所有**：SlassGear 对你创作的音乐和音效不主张任何权利或分成。
- **SlassGear 视觉内容（VI）**：名称、标志、动画和机体图片不在本许可范围内，以后转为 MIT 也不包括，按 [LICENSE-VI.md](LICENSE-VI.md) 使用。
- **第三方组件与 AI 模型**按 [THIRD_PARTY.md](THIRD_PARTY.md) 所列的原许可。
- **旧版本不变**：自 `v0.3.2` 起适用 `FSL-1.1-MIT`；`v0.3.1` 按随附的 SlassGear 协议；`v0.3.0` 及更早版本永久保持 MIT。

### ACE Music v1 Flash 许可说明

本地音乐生成底层使用 [ACE Music](https://acemusic.ai) 发布的 [ACE-Music-V1-Flash](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash)：

- **代码与基础语言模型**：引擎源码与 Qwen3.5-2B-Base 采用 **Apache 2.0** 许可。
- **模型权重**：采用 **ACE Music v1 Flash Community License Agreement**（完整条款见 [`licenses/ace-music/`](licenses/ace-music/)，摘要见 [THIRD_PARTY.md](THIRD_PARTY.md)）。商业使用须遵守其条款，包括收入门槛及面向以音乐生成为主服务的单独授权要求。

---

## 更多 SlassGear 工具

- **[SG-00 Magi Dock](https://github.com/SlassGear/magi-dock)** — 代理指挥台 · 多代理 AI 编程命令行工作台 (`#F59E0B`)
- **[SG-01 Rift Frame](https://github.com/SlassGear/rift-frame)** — 像素角色工坊 · 离线优先像素角色动画工坊 (`#F43F5E`)
- **[SG-02 Null Matte](https://github.com/SlassGear/null-matte)** — 序列帧抠图工坊 · 浏览器本地序列帧抠图工具 (`#22D3EE`)
- **[SG-03 Tape Deck](https://github.com/SlassGear/tape-deck)** *（本仓库）* — 本地作曲工坊 · 离线本地 AI 游戏音乐与音效工坊 (`#4ADE80`)
- **[SG-04 Shot Rail](https://github.com/SlassGear/shot-rail-releases)** — 视频导演台 · 单时间轴本地 AI 视频制作工具 (`#A855F7`)
- **[SG-05 The Silent Cartographer](https://github.com/SlassGear/silent-cartographer)** — 安静制图机 · 本地游戏美术与概念设计工坊 (`#3B82F6`)
- **[SG-06 Beat Cel](https://github.com/SlassGear/beat-cel)** — 像素动画节拍台 · 浏览器本地像素动画抽帧与节拍工具 (`#F472B6`)

<sub>工具机库与下载：<a href="https://slassgear.com">slassgear.com</a> · Made by <b>winkidney</b></sub>
