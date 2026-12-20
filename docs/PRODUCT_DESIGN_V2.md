# ACE Music Studio V2 产品设计文档：用户创意融合、高阶生成控制与 Suno 式双首候选工作流

- **文档版本**：v2.0
- **适用范围**：ACE Music Studio 桌面端（Electron + React）、CLI（`acemusic-cli`）与 AI Agent Skill
- **底层模型**：`ACE-Music/ACE-Music-V1-Flash`

---

## 一、背景与核心问题

在 V1 完成 36 种预设、8 套乐团声道联动与 6 维控制力质检（98.39/100）后，真实创作流程中暴露出三个直接影响出曲满意度与“千人千面”能力的核心体验需求：

1. **预设个性化不足**：用户希望在选定一个高质量预设（如 `8-bit 演奏家`、`史诗交响乐团`）后，能用一句大白话融入自己的具体场景或想法（如*“雪夜古堡告别，中段加入孤独八音盒独奏”*），且不与预设原有词冲突，做出真正不同的音乐。
2. **高阶引擎参数未充分开放**：`ACE-Music-V1-Flash` 底层 `options.py` 原生提供 `sampling.music`（创意温度 / 重复惩罚）、`cfg_scale`（条件引导强度）、`sampler/steps`（扩散品质）、`score + semitones/octaves`（基于 ABC 乐谱改编与移调）与 `concurrency`（并发批处理），但目前界面仅暴露了基础项。
3. **单次单首抽卡挫败感高**：AI 音乐存在天然随机性，每次仅生成 1 首容易遇到不合心意的旋律走向；参考 **Suno** 的成熟范式，默认一次生成 **2 首候选（Take A / Take B）** 并支持同卡片 A/B 瞬切挑选，可显著提升首轮出曲命中率。

---

## 二、功能架构设计

### 模块 1：预设 × 用户创意融合系统（Custom Direction & Variation Macros）

#### 1.1 分层编译架构（User Intent > Preset Base）
将预设视为「乐团音色与混音工程底盘」，用户需求通过以下四层有序融合编译（中英双语同步生效）：

```text
[1. 用户核心创意方向 (User Direction, 最高权重前置)]
  + [2. 预设核心风格与调式色彩 (Style + Mode Flavor)]
  + [3. 旋律动机与 5 声部乐团编配 (Motif + 5-Channel Rack)]
  + [4. 情感色彩 / 动态弧线 / 氛围场景 (受变体宏控覆写)]
  + [5. 后期混音与空间工艺 (Mixing / Post-Production)]
```

- **高权重前置原则**：在英文与中文提示词编译产物中，若 `user_direction` 非空，紧贴风格定语后置入（`tailored to: {user_direction}` / `定制主题与要求：{user_direction}`），确保 LM 在撰写 YAML Plan 时优先围绕用户的剧情、乐器转折或氛围要求构思，同时保留预设的乐器与母带质量下限。
- **一键情绪/风格变体宏控（Variation Macros）**：
  在工作台右侧常驻 5 个快捷变形按钮，点击后**保留当前预设的乐团与音色底盘**，仅联动调整调式、情感、动态弧线与 BPM 偏移，让同一预设秒变 4 种截然不同的音乐：
  - `original`（原版预设）
  - `dark-boss`（暗黑 Boss 化：BPM +16、小调/Phrygian 紧张感、紧迫高燃情绪）
  - `cozy-healing`（治愈舒缓化：BPM -18、柔和温暖情绪、缓慢呼吸式动态）
  - `epic-cinema`（史诗宏大化：叠加宽阔电影立体声场与宏大渐强高潮）
  - `night-lofi`（深夜微醺化：BPM -14、怀旧静谧氛围、柔和磁带微暖感）

#### 1.2 UI 交互设计
- 在音乐家模式右侧主控台顶部（所有 5 个步骤均可随时编辑）常驻 **「融入你的创意想法 / Custom Direction」** 文本域与 **4 个快捷变形宏控按钮**，输入后实时触发 `musician.compile` 刷新双语提示词预览。

---

### 模块 2：高阶生成控制参数（面向音乐人的直观封装）

将 `acemusic/options.py` 的底层参数翻译为音乐人一听就懂的 5 组控制项（保留默认最佳实践值，不增加新手负担）：

| 用户界面控件 | 映射底层参数 | 预设档位与范围 | 音乐效果说明 |
| --- | --- | --- | --- |
| **创意自由度 (Creativity)** | `sampling.music.temperature` & `sampling.plan.temperature` | 保守 `0.78` / **均衡 `1.00`（默认）** / 实验 `1.18`（滑块 `0.50–1.50`） | 低值更工整稳妥；高值旋律与配器更富惊喜感 |
| **循环洗脑 ↔ 段落多变** | `sampling.music.penalty` (`window=50`) | 强循环 BGM `1.05` / **均衡 `1.20`（默认）** / 丰富多变 `1.38`（滑块 `1.00–1.60`） | 游戏循环 BGM 建议 `1.05–1.12`；叙事配乐建议 `1.25–1.40` 避免复读 |
| **音色贴合强度 (Guidance)** | `cfg_scale` | 默认 `1.0`（自然原生），范围 `1.0–6.0` | 适度提升可强化对冷门音色与混音词的服从度 |
| **渲染品质 (Quality)** | `sampler` + `steps` | 极速 (`euler16`, 16步) / **均衡 (`midpoint`, 16步，默认)** / 精细 (`euler50`, 32步) | 精细模式提升高频瞬态与弦乐细节 |
| **种子控制 (Seed)** | `seed` | 留空随机 / 输入固定整数 / 作品卡片一键「锁定此种子微调」 | 固定种子 + 修改单一变量可实现可控微调 |
| **旋律改编 / 移调 (ABC Cover)** | `score` + `score_semitones` (`-12..+12`) + `score_octaves` (`-2..+2`) | 折叠面板；可从作品库任意含 ABC 乐谱的曲目一键「沿用旋律改编」 | 保留主旋律换乐团（如 8-bit 改交响）或人声升降八度 |

---

### 模块 3：Suno 式默认 ×2 双首候选生成与 A/B 挑选体验

#### 3.1 默认生成数量与并发策略
- **默认生成 `2` 首**（可选 `1 / 2 / 4`，UI 明确标注 `×2 推荐`）。
- **两种双首策略（Take Strategy）**：
  1. **同配方双抽（`twin-seeds`，默认）**：同一配方 + 两个不同 32 位随机种子（若用户锁定了基础种子 `S`，则 Take A 用 `S`、Take B 用 `S + 101`），风格一致但旋律走向各异，稳定高命中。
  2. **稳健 vs 灵感 A/B（`safe-vs-creative`）**：
     - **Take A（稳健忠实版）**：`music.temperature = 0.85` + `plan_caption_prompt = true`（确保 100% 忠实执行预设与用户要求）。
     - **Take B（灵感变化版）**：`music.temperature = 1.15` + 放开 LM 适度即兴发挥，探索意想不到的惊艳编曲。
- **性能与显存自适应**：
  - 常规模式（非 `--staged`）：向本地 ACE Music 服务发送 `concurrency: 2` 并通过 2 线程并发提交 Take A / Take B，充分利用 vLLM 批处理解码优势，30s 音乐双首总耗时约 30–40 秒。
  - 低显存 `--staged` 模式：自动降级为顺序执行（`max_workers = 1`），保障 6–8 GB 显存绝不 OOM。

#### 3.2 作品库双轨对比卡片 UX（Take A / Take B Pair Card）
- 同一次生成（共享相同 `batch_id`）的多首候选在「我的作品库」中自动归组为一张 **Suno 式双版本对比组卡片**：
  - 顶部展示批次标题、时间戳、用户创意指令摘要与策略徽标。
  - 卡片内并列/叠放 **Take A** 与 **Take B** 两行独立音轨，各自标注实际 `Seed`、`BPM / 调式`、版本标签（如 `Take A · 稳健` / `Take B · 灵感`）。
  - **一键 `⇄ A/B 瞬切对比`**：播放 Take A 时，底部 PlayerDock 自动激活已有的 `A/B 瞬切` 按钮，点击即可在同一时间进度秒切到 Take B 对比听感！
  - **单轨决策操作**：每版独立支持 **收藏（保留）**、**锁定此种子再微调**（回填 `seed` 与提示词到创作工坊）、**沿用 ABC 旋律改编**（若生成了 ABC 乐谱）、导出与删除。

---

## 三、验收标准

1. **后端与 CLI**：
   - `musician compile / gen` 支持 `--direction`、`--macro`、`--takes 1|2|4`、`--take-strategy`、`--temp`、`--penalty`、`--cfg`、`--score-file`、`--transpose`、`--octave`。
   - `StudioWorker` 的 `track.generate` 默认 `take_count=2`，返回带 `batch_id`、`take_index`、`take_label`、`take_variant` 的配对曲目记录。
2. **桌面端 UI / UX**：
   - 音乐家模式与创作工坊均默认选中 `×2` 双首生成；音乐家模式右侧提供「用户创意想法槽 + 快捷变形宏控」；Step 5 提供完整高阶控制滑块与 ABC 改编面板。
   - 作品库将同批次 Take A / Take B 渲染为统一对比卡片，支持 PlayerDock 同时间点 `A/B 瞬切` 与一键「锁定种子再微调」。
3. **测试与实测验证**：
   - Python 单元测试全通过（覆盖创意融合、变体宏控、高阶参数映射与双首生成）。
   - Electron Playwright E2E 覆盖用户输入创意想法 + 默认生成 2 首候选 + 作品库双轨卡片与 A/B 瞬切，并完成截图视觉审阅。
   - 本地 RTX 4070 SUPER 实测一轮 `safe-vs-creative` 双首生成，确认 Take A 与 Take B 均正常出音、种子独立且质检达标（≥ 90 分）。
