# ACE Music Studio V3 产品与交互设计方案：统一模块化自由拼装音乐工坊

- **状态**：待用户评审确认（Review Draft）
- **核心目标**：将「创作工坊」与「音乐家模式」合并为统一的 **模块化音乐工坊（Unified Modular Studio）**，支持**自由拖放 + 快捷插入**将任意乐器、乐团、调式、动机、情感、混音与引擎控制积木组合到**全局**或**任意曲式阶段**，并支持将拼装画布保存为**「我的自定义预设」**；同时 100% 兼容原有 36 种预设、极简自由写作、双首 A/B 对比、人声歌词、CLI 与 6 维 QA 体系。

---

## 一、导航与双态工作台设计

### 1. 顶栏导航精简（消除割裂）
顶栏从 4 个标签精简为 **3 个清晰入口**：
1. **音乐工坊（Unified Studio）**：默认主界面，集极简自由创作、模块化 DAW 拼装与作品库于一体。
2. **模板与案例库（Templates & Showcase）**：8 大风格 × 16 首离线 A/B 实测案例与在线同步库，一键套用直接导入音乐工坊画布。
3. **引擎与设置（Engine & Settings）**：本地 GPU 部署、离线包导入、服务启停、语言与主题。

### 2. 一键切换「极简工坊 ↔ 完整模块化 DAW」
- 工坊顶栏提供 **「模块抽屉：展开 / 收起」** 切换按钮：
  - **收起状态（极简模式）**：隐藏左栏模块抽屉，仅显示「自由提示词 / 歌词 + 硬约束栏 + 我的作品库」，与原有极简创作工坊完全一致，零上手门槛。
  - **展开状态（模块化 DAW 模式）**：三栏并行——左栏素材积木抽屉、中栏自由拼装画布（全局槽 + 任意阶段槽）、右栏实时双语编译与双首作品库。

```text
┌──────────────────────────┬──────────────────────────────────────────┬──────────────────────────┐
│ 左栏：模块与预设抽屉(可收起)│ 中栏：自由组合音乐画布（工坊底座+模块槽）   │ 右栏：实时编译 & 作品库    │
├──────────────────────────┼──────────────────────────────────────────┼──────────────────────────┤
│ [搜索 36 预设 / 全部积木] │ ① 顶栏硬件 LCD + 快捷工具                 │ [实时编译] | [我的作品库] │
│                          │   ● 132 BPM | C major IONIAN | 4/4 | 30s │                          │
│ Tab 1: 预设底盘           │   [存为我的预设] [清空模块] [重置预设]     │ ── 实时编译 Tab ──        │
│  ★ 我的自定义预设 (本地)  │                                          │ • EN / 中文 实时编译预览   │
│  📦 36 内置大师预设(6类)  │ ② 自由创意与人声区（原工坊能力 100% 保留） │ • 0 冲突实时守卫 LED       │
│  (点击载入 / 拖拽叠加混搭) │   • 自由 Prompt / 用户核心创意要求文本框   │ • [Section Cues] 预览     │
│                          │   • 纯音乐 / 人声歌词 + 演唱语种 + 骨架    │                          │
│ Tab 2: 乐团 & 乐器        │                                          │ ── 生成控制区（常驻底部）──│
│  🟢 8 套乐团编制(可双混搭) │ ③ 全局模块槽（Global Rack · 整曲生效）     │ • [×1 | ×2 推荐 | ×4]    │
│  🔵 57 乐器(原生绿点置顶) │   [🟢 NES芯片 ON×] [🟡 16分琶音 ON×]      │ • [双种子 | A稳健/B灵感]  │
│                          │   [🟣 干爽芯片直出 ON×]                   │ • [ 立即生成 2 首候选 ]   │
│ Tab 3: 调式 · 动机 · 变体 │   + 拖放任意积木到全局（支持拖序 / Bypass） │                          │
│  🟡 8 调式 / 10 旋律动机  │                                          │ ── 我的作品库 Tab ──      │
│  🟠 4 一键情绪变形宏控    │ ④ 曲式阶段拼装区（Stage Rack · 任意阶段）  │ • Suno 式双首 A/B 对比卡  │
│                          │   [比例可视化 DAW 时间轴预览条]            │ • 一键 ⇄ A/B 瞬切         │
│ Tab 4: 情感 · 场景 · 混音 │   ┌ 01 [Intro] ────────── [ON][拖序][×] ┐ │ • 锁种子微调 / 沿用 ABC   │
│  🟠 10 情感/6 弧线/12 场景│   │ 局部积木: [🔵 毛毡钢琴] [🟡 稀疏三音]  │ │                          │
│  🟣 16 后期混音工艺       │   │ 补充说明/歌词: 雪夜古堡孤独渐入...      │ │                          │
│                          │   └────────────────────────────────────┘ │                          │
│ Tab 5: 引擎控制块         │   ┌ 02 [Chorus] ───────── [ON][拖序][×] ┐ │                          │
│  ⚙️ 温度/惩罚/CFG/品质/ABC│   │ 局部积木: [🔵 圆号] [🔵 定音鼓] [🟠 爆发]│ │                          │
│                          │   └────────────────────────────────────┘ │                          │
│                          │   [ + 新增阶段 ]（支持上下拖拽重排曲式）   │                          │
└──────────────────────────┴──────────────────────────────────────────┴──────────────────────────┘
```

---

## 二、模块化核心数据结构（100% 兼容原有预设与 QA）

### 1. 原子积木模型 `MusicBlock`
```ts
export type BlockKind =
  | 'ensemble'    // 🟢 乐团编制（可多选混搭，驱动原生乐器高亮）
  | 'instrument'  // 🔵 乐器声部（role: lead | harmony | bass | rhythm | texture）
  | 'mode'        // 🟡 调式色彩（ionian / dorian / phrygian / pentatonic ...）
  | 'motif'       // 🟡 旋律与动机（baroque arpeggio / sparse 3-note ...）
  | 'emotion'     // 🟠 情感色彩
  | 'arc'         // 🟠 动态发展弧线
  | 'atmosphere'  // 🟠 空间氛围场景
  | 'mixing'      // 🟣 后期混音与空间声学工艺
  | 'engine';     // ⚙️ 引擎修饰（创意温度 / 循环惩罚 / CFG / 渲染品质 / 锁定 Plan / ABC）

export interface MusicBlock {
  uid: string;           // 实例唯一 ID（允许同类型多块并存与拖序）
  kind: BlockKind;
  value: string;         // 英文标准值或 ID（如 "warm felt upright piano" / "dorian"）
  labelZh: string;       // 简体中文显示标签
  labelEn: string;       // 英文显示标签
  role?: 'lead' | 'harmony' | 'bass' | 'rhythm' | 'texture';
  enabled: boolean;      // 单块 Bypass（ON / MUTE），不删块即可 A/B 对比
  accent?: string;
  meta?: Record<string, unknown>; // 引擎块参数值等
}
```

### 2. 阶段与整曲画布模型 `ModularComposition`
```ts
export interface ModularStage {
  id: string;
  tag: string;           // Intro / Verse 1 / Pre-Chorus / Chorus / Bridge / Outro / 自定义
  enabled: boolean;      // 一键开关该阶段
  blocks: MusicBlock[];  // 拖入该阶段的局部乐器、动机、情感或混音积木
  customCue: string;     // 用户手写的阶段补充提示
  lyrics: string;        // 人声模式下的该阶段歌词
}

export interface ModularComposition {
  id?: string;
  name: string;
  basePresetId?: string | null;
  icon?: string;
  accent?: string;
  freePrompt: string;          // 自由 Prompt / 用户个性化创意要求
  styleEn?: string;            // 预设核心风格底盘（可编辑或留空）
  styleZh?: string;
  globalBlocks: MusicBlock[];  // 全局生效积木（支持拖拽重排 / Bypass / 跨槽移动）
  stages: ModularStage[];      // 阶段时间轴（每段独立积木槽 + 上下拖拽重排）
  bpm: number | null;
  keyscale: string;
  timesignature: number;
  duration: number;
  instrumental: boolean;
  vocalStyle: string;
  language: string;            // '' | 'zh' | 'en' | 'ja' | 'ko'
  seed: string;
  abc: boolean;
  lockPlanCaption: boolean;
  musicTemperature: number;
  loopPenalty: number;
  cfgScale: number;
  sampler: string;
  steps: number;
  score: string;
  scoreSemitones: number;
  scoreOctaves: number;
  format: 'mp3' | 'flac' | 'wav';
  takeCount: 1 | 2 | 4;
  takeStrategy: 'twin-seeds' | 'safe-vs-creative';
}
```

---

## 三、自由拖放与交互细则

1. **拖拽能力（原生 HTML5 Drag & Drop，零重型依赖，Electron 丝滑稳定）**：
   - **从左栏拖到「全局模块槽」**：添加到 `globalBlocks` 尾部或指定位置。
   - **从左栏拖到「任意阶段卡片」**：添加到该阶段的 `stage.blocks` 中；拖拽悬停时该阶段卡片亮起霓虹高亮接驳框。
   - **跨槽移动**：把已放入「全局槽」的某块乐器/混音直接拖进 `[Bridge]`（改为仅在桥段出现），或从 `[Chorus]` 拖回「全局槽」。
   - **槽内重排 & 阶段重排**：同一槽内拖拽调整积木顺序；抓起阶段卡片左侧拖拽手柄上下重排曲式顺序（如 `Intro → Chorus → Verse → Outro`）。
2. **触控板 / 键盘一键快捷添加**：
   - 画布中始终有一个「当前聚焦阶段（Active Stage）」（点击任意阶段卡片即可选中，带高亮边框）。
   - 左栏每块素材悬停时显示 `[+全局]` 与 `[+当前段]` 两个极简按钮，点一下即插入，免去长距离拖拽。
3. **预设载入的两种模式（保留 + 混搭）**：
   - **点击预设（或拖入顶部替换区）**：完整展开为该预设对应的全套全局积木 + 阶段积木（保证与原 36 预设编译结果等价，98.39/100 质检特性零损失）。
   - **「叠加混搭（+ 混入当前画布）」按钮**：不清空当前画布，仅把另一个预设的乐团/特色乐器/混音追加到当前画布（例如当前是 `8-bit 演奏家`，一键把 `史诗电影管弦乐团` 混入，秒变交响芯片跨界！）。
4. **单块 Bypass（旁路静音）与冲突守卫**：
   - 点击积木上的小电源点即可切换 `ON / MUTE`（变灰且不参与编译），无需删除即可反复试听对比。
   - 冲突守卫实时检查所有 `enabled` 积木（如全局同时开启 `干爽芯片直出` 与 `宏大教堂混响`，或同槽同时开启 `无鼓纯氛围` 与 `摇滚鼓组`），在右栏高亮提醒并支持一键关闭冲突块。

---

## 四、编译与无损兼容机制（`compile_modular_composition()`）

在 `src/ace_music_studio/musician.py` 新增统一模块化编译器：
1. **纯自由写作模式**（`globalBlocks` 为空且 `styleEn` 为空）：直接使用 `freePrompt` 作为最终提示词，100% 保持原「创作工坊」极简体验。
2. **模块化 / 混合编译模式**：
   - 过滤掉 `enabled === false` 的积木。
   - 将 `globalBlocks` 按类型归组（乐器按 5 声部归位、调式/动机/情感/弧线/氛围/混音各归其位），与 `freePrompt`（高权重前置）按 7 层专业公式同步生成 `prompt_en` 与 `prompt_zh`。
   - **阶段局部积木精准编译到 DiT**：对每个 `stage.enabled === true` 的阶段，合并其所有启用的局部积木与 `customCue`：
     - 纯音乐模式：`[Intro - warm felt upright piano, sparse intimate 3-note breathing motif, snowy castle opening]`
     - 人声模式：在标签行下方紧跟 `stage.lyrics`，并锁定 `language`。
   - **向后兼容**：原有 `compile_musician_recipe()`、36 预设、CLI (`acemusic-cli musician ...`)、AI Skill 与 6 维 QA 全部保持原接口与分数不变，且新增 `preset_to_modular()` 双向转换函数确保预设展开前后编译语义一致。

---

## 五、「我的自定义预设」本地持久化设计

- **存储位置**：`<home_dir>/custom_presets.json`（与 `studio_settings.json`、`tracks_index.json` 同目录，离线安全持久）。
- **新增 JSON-RPC 接口**（`worker.py` + `desktop/main.cjs` `ALLOWED_OPS`）：
  - `musician.compileModular`：实时编译 `ModularComposition`，返回 `prompt_en`、`prompt_zh`、`compiled_lyrics`、`warnings`、`engine_options`。
  - `musician.savePreset`：保存或更新当前模块化画布为自定义预设（含名称、中英简介、图标、主题色与完整 `composition` 快照）。
  - `musician.deletePreset`：删除指定自定义预设。
- **前端体验**：
  - 点击画布顶部 **「存为我的预设」** 弹出轻量保存框，输入名称与图标即可保存。
  - 左栏「预设底盘」顶部置顶 **「★ 我的预设」** 区域，支持点击载入、混搭叠加与删除；支持一键复制/导出配方 JSON。

---

## 六、分阶段实施与验收计划（待你确认后执行）

1. **阶段 1（后端引擎与持久化）**：在 `musician.py` / `worker.py` / `desktop/main.cjs` 实现 `preset_to_modular()`、`compile_modular_composition()` 与自定义预设增删查持久化，并补全 Python 单元测试（确保 36 预设无损转换 + 阶段积木编译 + 旁路静音 + 自定义预设读写全部通过）。
2. **阶段 2（统一模块化拖放工坊 UI）**：实现三栏可折叠「音乐工坊」（左栏素材抽屉 + 中栏全局/阶段拖放画布 + 右栏实时编译与 Suno 双首作品库），整合原「创作工坊」与「音乐家模式」。
3. **阶段 3（E2E 回归 + 视觉审阅 + 本地 GPU 跨阶段实测）**：
   - 更新 Playwright E2E，实测拖拽乐器/混音积木到全局与 `[Intro]`/`[Chorus]`、单块 Bypass、阶段拖拽重排、保存/重载自定义预设、收起抽屉进入极简工坊、Suno 双首生成与 A/B 瞬切。
   - 在本地 RTX 4070 SUPER 实测一首“多阶段跨界组合曲”（如 `Intro` 孤独毛毡钢琴 → `Theme A` 8-bit 芯片 → `Chorus` 史诗交响圆号），验收多阶段控制效果与声学质量（≥ 90 分）。
   - 推送 GitHub 并确认 Actions CI 全绿。
