"""Structured bilingual Knowledge Hub data for Tape Deck V9.1.

Provides authoritative engine specifications for ACE-Music-V1-Flash, music theory &
arrangement matrices, Beginner-vs-Pro progressive disclosure UX user stories,
4-tier QA rules, and canonical external citations for desktop UI & CLI consumers.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .qa_standards import QA_REFERENCE_BENCHMARKS

KNOWLEDGE_VERSION = "9.1"

KNOWLEDGE_DOCS: tuple[dict[str, Any], ...] = (
    {
        "id": "01-official-guide",
        "file": "docs/knowledge/01_ACE_MUSIC_V1_FLASH_OFFICIAL_GUIDE.md",
        "title": {
            "zh-CN": "ACE-Music-V1-Flash 官方引擎架构、求解器数学与提示词契约指南",
            "en": "ACE-Music-V1-Flash Engine Architecture, Solvers, Retake & Cover Guide",
        },
        "summary": {
            "zh-CN": "详述 Qwen3.5 2B Looped LM + 2B DiT Flow Matching 管线、ODE 求解器 NFE 对比、三阶段采样、SFX 极速通道、原生 Retake 续写重做与 SheetSage2 扒谱翻唱契约。",
            "en": "Covers the Qwen3.5 2B Looped LM + 2B DiT Flow Matching pipeline, ODE solver NFE math, per-stage sampling, fast SFX path, native Retake, and SheetSage2 Cover contracts.",
        },
        "audience": "all",
        "badge": {"zh-CN": "官方引擎", "en": "Engine Spec"},
    },
    {
        "id": "02-music-theory",
        "file": "docs/knowledge/02_MUSIC_THEORY_AND_ARRANGEMENT.md",
        "title": {
            "zh-CN": "现代乐理、曲式编排、影视 SFX 与母带质检标准",
            "en": "Music Theory, Song Structure, Film SFX & Mastering QA Standards",
        },
        "summary": {
            "zh-CN": "小节-秒数换算公式、七大调式情绪矩阵、五声道频段分工与遮蔽防治、影视 SFX 三段包络 DSP 与 ITU-R BS.1770 / FAD / CLAP 质检标准。",
            "en": "Bar-to-second timing math, 7 musical modes matrix, 5-channel frequency allocation, 3-stage Film SFX DSP, and ITU-R BS.1770 / FAD / CLAP QA standards.",
        },
        "audience": "pro",
        "badge": {"zh-CN": "乐理与混音", "en": "Theory & Mix"},
    },
    {
        "id": "03-ux-user-stories",
        "file": "docs/knowledge/03_BEGINNER_VS_PRO_UX_AND_USER_STORIES.md",
        "title": {
            "zh-CN": "新手极简 vs 专业 DAW 交互设计与 7 大核心用户故事",
            "en": "Beginner Simple vs Pro DAW UX & 7 Core User Stories",
        },
        "summary": {
            "zh-CN": "基于 Suno 双模式与 NN/g 两级渐进式披露法则，详述 V9.1 共享双行 ComposerBox、音乐家宽屏双侧栏与 Master-Detail 段落编排、孪生模板库及 7 大核心用户故事（US-1 ~ US-7）。",
            "en": "Applies Suno dual-mode and NN/g 2-level progressive disclosure across V9.1's shared two-row ComposerBox, Musician wide-screen sidebars & Master-Detail sections, Twin-Tab Library, and US-1 to US-7.",
        },
        "audience": "beginner",
        "badge": {"zh-CN": "交互与故事", "en": "UX & Stories"},
    },
    {
        "id": "04-sources-citations",
        "file": "docs/knowledge/04_SOURCES_AND_CITATIONS.md",
        "title": {
            "zh-CN": "权威参考来源与引用索引",
            "en": "Authoritative Sources & Citations Index",
        },
        "summary": {
            "zh-CN": "集中收录官方模型仓库、响度标准（ITU-R BS.1770 / EBU R128）、AI 声学评测论文（FAD / CLAP）、音频分析与转谱模型及 UX 文献的原始规范链接。",
            "en": "Canonical primary links for official checkpoints, loudness standards, FAD/CLAP QA benchmarks, audio analysis/transcription models, and UX references.",
        },
        "audience": "all",
        "badge": {"zh-CN": "权威引用", "en": "Citations"},
    },
    {
        "id": "05-audio-analysis-models",
        "file": "docs/knowledge/05_AUDIO_ANALYSIS_MODELS_AND_TOOLS.md",
        "title": {
            "zh-CN": "外部音频分析、多模态反推与扒谱模型调研",
            "en": "External Audio Analysis, Multimodal Captioning & Cover Models",
        },
        "summary": {
            "zh-CN": "详述 V6.3 可拖拽排序回退管线：默认 Priority #1 本地纯 CPU 轻量乐器识别与 MIR（local-tagger，PANNs MobileNetV2 ONNX ~20MB + 内置声学分类 + MIR，0 显存 <0.5s 永不失败兜底），支持按需启用并自由拖拽排布本机 AI CLI（local-cli：agy 原生听音频 > claude > codex）与自定义 OpenAI 兼容多模态 API（openai-compatible，一键测通）的优先级及 SheetSage2 扒谱翻唱。",
            "en": "Details the V6.3 drag-to-reorder prioritized fallback pipeline: default Priority #1 pure-CPU instrument tagger + MIR (`local-tagger`, PANNs MobileNetV2 ONNX ~20MB + built-in DSP + MIR, 0 VRAM <0.5s guaranteed fallback), plus optional user-enabled `local-cli` (`agy` native audio > `claude` > `codex`) and `openai-compatible` multimodal Audio LLM API with freely reorderable priority, 1-click connectivity testing, and SheetSage2 ABC cover.",
        },
        "audience": "pro",
        "badge": {"zh-CN": "音频分析与扒谱", "en": "Audio MIR & Cover"},
    },
    {
        "id": "07-world-folk-scales",
        "file": "docs/knowledge/07_WORLD_FOLK_AND_NONSTANDARD_SCALES.md",
        "title": {
            "zh-CN": "东亚古风、北欧维京古民谣、地域民族音乐与非标调式实战指南",
            "en": "East Asian, Nordic Neo-Folk, World Folk & Non-Standard Scales Guide",
        },
        "summary": {
            "zh-CN": "专业校准北欧古民谣（Dark Nordic Ritual Neo-Folk / Nordic Skaldic Folk）术语与乐器（Tagelharpa / Kravik Lyre / Bukkehorn），系统梳理中国五声（宫商徵羽）、日本传统音阶（平调子/都节/琉球）、多利亚空五度与丝路希贾兹调式的半音公式、兼容 keyscale 硬锚点配对法与 9 套直出预设。",
            "en": "Covers authentic Nordic Ritual & Skaldic Neo-Folk instrumentation (Tagelharpa, Kravik Lyre, Bukkehorn), exact semitone formulas & keyscale anchor pairings for Chinese Pentatonic (Gong/Yu/Zhi/Shang), Japanese scales (Hirajōshi, Miyako-bushi, Ryukyu), Nordic Dorian drones, and Maqam Hijaz.",
        },
        "audience": "all",
        "badge": {"zh-CN": "非标调式与民乐", "en": "Folk & Scales"},
    },
)

_KNOWLEDGE_PAYLOAD: dict[str, Any] = {
    "version": KNOWLEDGE_VERSION,
    "docs": [deepcopy(doc) for doc in KNOWLEDGE_DOCS],
    "quick_start": [
        {
            "step": 1,
            "title": {
                "zh-CN": "一句话起稿（快速创作 · 双行 ComposerBox）",
                "en": "One-Sentence Creation (Quick Create · Two-Row ComposerBox)",
            },
            "summary": {
                "zh-CN": "快速创作与音乐家共用同一聚焦双行 ComposerBox：第 1 行提供创作模式下拉（附 `?` 说明）、预设胶囊、时长、BPM、调性/拍号与最右侧齿轮（高级设置）；第 2 行左侧选候选数量/差异策略，右侧点生成。直接写清「场景 + 风格 + 情绪」即可生成 2 首 A/B 候选，底部紧贴播放器的状态栏实时显示合并的引擎+显存胶囊与渲染进度。",
                "en": "Quick Create and Musician share the same focused two-row ComposerBox: Row 1 holds the mode dropdown (+ `?` help), preset pill, duration, BPM, key/meter, and far-right gear icon for Advanced Settings; Row 2 puts take count/strategy dropdowns on the left and Generate on the right. Describe scene + genre + mood to generate 2 A/B takes while the StatusBar flush above PlayerDock shows the merged Engine+VRAM pill and live status.",
            },
            "audience": "beginner",
        },
        {
            "step": 2,
            "title": {
                "zh-CN": "孪生模板与案例库试听 + 一键载入混搭",
                "en": "Twin-Tab Template & Showcase Audition + One-Click Remix",
            },
            "summary": {
                "zh-CN": "模板与案例库采用「内置预设 / 在线预设」孪生一级标签页，覆盖 8 大曲风分类（含游戏 BGM）与 8 种情绪色彩、67 套主原型 + 14 个子变体（81 套配方：75 音乐 + 6 影视 SFX），采用在线优先 SHA-256 缓存试听音频；一键载入或混搭进画布，微调情绪词或速度即得专属变体。",
                "en": "Template & Showcase Library features Twin First-Class tabs (Built-in Presets vs Online Presets) across 8 genre categories (including Game BGM), 8 moods, and 67 archetypes + 14 sub-variants (81 recipes: 75 music + 6 film SFX) with online-first SHA-256 cached audition audio. Load or remix onto the canvas and tweak mood or tempo in seconds.",
            },
            "audience": "beginner",
        },
        {
            "step": 3,
            "title": {
                "zh-CN": "双首 A/B 瞬切对比与人声歌词结构",
                "en": "A/B Take Comparison & Structured Lyrics",
            },
            "summary": {
                "zh-CN": "利用 Twin-Seeds 在「最近作品」与底部 PlayerDock 瞬切对比两首候选；写人声歌时在 ComposerBox 第 1 行切换「人声」模式，每行保持 4–8 音节（中文 7–14 字），用 [Intro]/[Verse 1]/[Chorus] 标注并完整写出重复副歌。",
                "en": "Compare Twin-Seeds takes with instant A/B switching in Recent Works and PlayerDock. For vocals, switch to Vocal in ComposerBox Row 1, keep lines to 4–8 syllables (7–14 Chinese chars), tag [Intro]/[Verse 1]/[Chorus], and write out every repeated chorus in full.",
            },
            "audience": "beginner",
        },
        {
            "step": 4,
            "title": {
                "zh-CN": "音乐家时间轴：宽屏双侧栏与 Master-Detail 段落编排",
                "en": "Musician Timeline: Wide-Screen Sidebars & Master-Detail Sections",
            },
            "summary": {
                "zh-CN": "切换到「音乐家」：宽屏（>=900px）默认展开左侧积木零件库（声音 / 色彩 / 曲式）与右侧检查器（默认「最近作品」/ 选中对象 / 输出与渲染）；整曲积木下方默认以 Master-Detail（段落行 `stage-row` + 当前段落面板 `active-stage-panel`）展开段落编排。调整时长或曲式段数时弹出 `DurationFormDialog` 确认自动积木迁移或提示可能丢失；改动过的参数就地显示红色 `*` 标记。纯音乐下段落积木汇入提示词动态演进，只有人声歌词或显式 ABC 总谱才会硬绑定宏观段数。",
                "en": "Switch to Musician: on wide screens (>=900px), the left ModuleLibrary (Sounds / Colors / Form) and right Inspector (Recent Works default / Selection / Output & Render) stay open, with section arrangement shown by default below Global Blocks in a Master-Detail view (`stage-row` + `active-stage-panel`). Changing duration or blueprint stage count opens `DurationFormDialog` to confirm automatic block migration or warn of loss, and modified parameters display in-place red `*` markers. In instrumental mode stage blocks steer caption progression, while vocal lyrics or an explicit ABC score hard-bind macro sections.",
            },
            "audience": "pro",
        },
        {
            "step": 5,
            "title": {
                "zh-CN": "小节-秒数对齐与影视 SFX 极速通道",
                "en": "Bar-to-Second Timing & Rapid Film SFX",
            },
            "summary": {
                "zh-CN": "按 T = (4 × Bars × 60) / BPM 对齐人声歌词/ABC 总谱小节数与目标时长（30s 单窗最快零接缝）；纯音乐宏观推进依靠提示词动态弧线 + plan_caption 或显式 ABC 乐谱；做短音效时切至 SFX 模式（强制 abc=False + 锁定 plan_caption），约 4 秒出片并自动 -45 dBFS 裁切与 -1 dBFS 归一化。",
                "en": "Align vocal lyrics or ABC score bars with duration via T = (4 × Bars × 60) / BPM (30s fits 1 DiT window with zero seams); steer instrumental form via caption dynamic arc + plan_caption or explicit ABC score. For short SFX, switch to SFX mode (enforces abc=False + lock plan_caption) for ~4s renders with auto DSP.",
            },
            "audience": "pro",
        },
        {
            "step": 6,
            "title": {
                "zh-CN": "求解器、种子与 ABC 乐谱精密工程控制",
                "en": "Solver, Seed & ABC Precision Control",
            },
            "summary": {
                "zh-CN": "点 ComposerBox 第 1 行最右侧齿轮或检查器「输出与渲染」进入高级设置：草稿探索用 ab3（16 NFE，约 2× 提速），定稿用默认 midpoint（32 NFE）或高档 euler50（50 NFE），保持 Flash 蒸馏 cfg_scale=1.0。V8.8+ 默认关闭 abc 以保持丰满编曲并防机械复读；需改音符、按小节重录或移调时手动开启 abc=True（方式 ② 曲式迁移或导入 .abc 自动启用）。",
                "en": "Click the far-right gear icon in ComposerBox Row 1 or Inspector -> Output & Render for Advanced Settings: draft with ab3 (16 NFE, ~2x faster), finalize with default midpoint (32 NFE) or high euler50 (50 NFE) at cfg_scale=1.0. V8.8+ leaves abc=False by default for richer arrangement and anti-repetition; toggle abc=True manually for note editing, bar-level retake, or transposition (auto-enabled for Method 2 or imported .abc).",
            },
            "audience": "pro",
        },
    ],
    "user_stories": [
        {
            "id": "US-1",
            "tier": "beginner",
            "persona": {
                "zh-CN": "零乐理短视频创作者 / 普通爱好者",
                "en": "Zero-Theory Creator / Casual Music Lover",
            },
            "goal": {
                "zh-CN": "用一句话在 1 分钟内 Suno 式生成 2 首高保真背景音乐并挑选导出。",
                "en": "Generate 2 studio-quality BGM candidates from a single sentence in under a minute and export the favorite.",
            },
            "steps": {
                "zh-CN": [
                    "打开默认的快速创作：聚焦在简洁的双行 ComposerBox（第 1 行：创作模式下拉 + `?`、预设胶囊、时长、BPM、调性/拍号、最右侧高级设置齿轮；第 2 行：左侧候选数量/差异策略、右侧生成按钮），默认不展开底层参数。",
                    "输入一句场景与氛围描述（如：深夜雨窗温暖 Lofi 学习节拍），保持「纯音乐」模式；确认底部紧贴 PlayerDock 的状态栏引擎+显存胶囊就绪。",
                    "点击第 2 行右侧「生成 2 首」；想要更稳定的配器，可点预设胶囊选一个风格再生成。",
                    "在「最近作品」与 PlayerDock 用 A/B 对比试听，收藏并导出 48 kHz 成品；要接着细调就点「继续编辑」。",
                ],
                "en": [
                    "Start in Quick Create with the focused two-row ComposerBox (Row 1: mode dropdown + `?`, preset pill, duration, BPM, key/meter, far-right gear icon for Advanced Settings; Row 2: takes count/strategy dropdowns left, Generate button right).",
                    "Type a plain scene/mood prompt (e.g., warm rainy midnight lo-fi study beat) with Instrumental selected, checking the merged Engine+VRAM pill in the StatusBar flush above PlayerDock.",
                    "Click Generate 2 on the right of Row 2; pick a style from the preset pill whenever you want a steadier arrangement.",
                    "Compare A/B takes in Recent Works and PlayerDock, export the 48 kHz winner, or choose Edit again to keep refining.",
                ],
            },
            "recommended_mode": "simple",
            "preset_id": "07-lofi-study-classic",
        },
        {
            "id": "US-2",
            "tier": "beginner",
            "persona": {
                "zh-CN": "独立游戏开发者（听觉先行）",
                "en": "Indie Game Developer (Audition-First)",
            },
            "goal": {
                "zh-CN": "先试听成品案例，再一键载入画布进行低门槛二次魔改 Remix。",
                "en": "Audition verified showcase tracks first, load one into the canvas, and remix it effortlessly.",
            },
            "steps": {
                "zh-CN": [
                    "打开「模板与案例库」，在「内置预设 / 在线预设」孪生一级标签页下按 8 大曲风分类（含游戏 BGM）与 8 种情绪筛选，直接用在线优先 SHA-256 缓存音频试听实测成品。",
                    "选中 01-8bit-virtuoso 点击载入工坊（或混搭叠加到当前画布），所有参数与积木自动填入。",
                    "在 ComposerBox 追加一句情绪/氛围改写或叠加一块「复古磁带饱和」积木，改动的参数会自动亮起就地红色 `*` 标记。",
                    "生成 A/B 两版并与原案例对比，满意后存为「我的自定义预设」。",
                ],
                "en": [
                    "Open Template & Showcase Library and browse Twin First-Class tabs (Built-in Presets vs Online Presets) across 8 genre categories (including Game BGM) and 8 moods using online-first SHA-256 cached audition audio.",
                    "Load 01-8bit-virtuoso into the studio (or remix/layer it onto the current canvas) as a proven foundation.",
                    "Add a short mood tweak in ComposerBox or drop a vintage tape saturation block—modified parameters show in-place red `*` markers.",
                    "Generate A/B remixes, compare against the reference, and save as a custom preset.",
                ],
            },
            "recommended_mode": "simple",
            "preset_id": "01-8bit-virtuoso",
        },
        {
            "id": "US-3",
            "tier": "beginner",
            "persona": {
                "zh-CN": "原创词作者 / 自媒体音乐博主",
                "en": "Songwriter / Vocal Content Creator",
            },
            "goal": {
                "zh-CN": "用引导式结构歌词快速听见咬字清晰、双副歌完整递进的人声歌曲 Demo。",
                "en": "Turn structured lyrics into a clear, natural-phrasing vocal song demo with full dual-chorus progression.",
            },
            "steps": {
                "zh-CN": [
                    "在 ComposerBox 第 1 行模式下拉切至「人声」并选定语种（如 zh 中文），从预设胶囊载入 21-guofeng-vocal-zh 完整 10 段骨架。",
                    "按完整 10 段标签 [Intro]/[Verse 1]/[Pre-Chorus]/[Chorus 1]/[Verse 2]/[Pre-Chorus]/[Chorus 2]/[Bridge]/[Final Chorus]/[Outro] 填写歌词，每行 7–14 字（英文 4–8 音节）。",
                    "完整写出每一次重复副歌与桥段（严禁使用 [Chorus x2] 简写），时长设为 135s。",
                    "生成双首对比主歌气声与副歌情绪张力，导出 48 kHz 立体声人声成品。",
                ],
                "en": [
                    "Switch to Vocal in ComposerBox Row 1, choose target language (e.g., zh or en), and load the full 10-section 21-guofeng-vocal-zh preset from the preset pill.",
                    "Fill lyrics under all 10 tags [Intro]/[Verse 1]/[Pre-Chorus]/[Chorus 1]/[Verse 2]/[Pre-Chorus]/[Chorus 2]/[Bridge]/[Final Chorus]/[Outro], keeping lines to 4–8 syllables (7–14 Chinese chars).",
                    "Write every repeated Chorus and Bridge explicitly (never use [Chorus x2]) and set duration to 135s.",
                    "Audition A/B vocal takes for phrasing and dynamic chorus lift, then export 48 kHz stereo audio.",
                ],
            },
            "recommended_mode": "simple",
            "preset_id": "21-guofeng-vocal-zh",
        },
        {
            "id": "US-4",
            "tier": "pro",
            "persona": {
                "zh-CN": "影视预告片剪辑师 / 音效设计师",
                "en": "Film Trailer Editor / Sound Designer",
            },
            "goal": {
                "zh-CN": "5 秒内极速产出高瞬态、零削波、可直接拖入剪辑时间线的 48 kHz 影视 SFX。",
                "en": "Render punchy, clip-free 48 kHz film SFX in ~4–5 seconds ready to drop straight onto an NLE timeline.",
            },
            "steps": {
                "zh-CN": [
                    "在 ComposerBox 模式下拉切至「音效」或从影视 SFX 分类载入 37-sfx-cinema-boom-braam（或运行 ./tape-deck sfx）。",
                    "系统自动启用极速 SFX 管线：duration=3.5–4.5s、abc=False（10× 提速）、plan_caption_prompt=True（防改写为音乐）。",
                    "按 Attack（瞬态起音）→ Body（主体能量）→ Tail（尾音衰减）三段式包络微调描述。",
                    "约 4 秒渲染完成后，自动通过 -45 dBFS 智能裁切、5ms/35ms 边缘微淡化与 -1 dBFS 峰值归一化直接入轨。",
                ],
                "en": [
                    "Switch the ComposerBox mode dropdown to SFX or pick 37-sfx-cinema-boom-braam from Film SFX (or run ./tape-deck sfx).",
                    "Keep fast SFX mode active: duration 3.5–4.5s, abc=False (~10x faster), plan_caption_prompt=True (locks non-musical SFX).",
                    "Refine the Attack -> Body -> Tail acoustic envelope description as needed.",
                    "Render in ~4s and receive auto-processed audio (-45 dBFS trim, 5ms/35ms edge fades, -1 dBFS peak normalize).",
                ],
            },
            "recommended_mode": "pro",
            "preset_id": "37-sfx-cinema-boom-braam",
        },
        {
            "id": "US-5",
            "tier": "pro",
            "persona": {
                "zh-CN": "游戏配乐师 / 编曲制作人",
                "en": "Game Composer / Arranger",
            },
            "goal": {
                "zh-CN": "在时间轴上编排整曲和各段落的配器、调式与混音，并随时知道改动影响哪里。",
                "en": "Arrange instruments, modes and mixing for the whole song and each section on a timeline, always knowing what a change affects.",
            },
            "steps": {
                "zh-CN": [
                    "打开「音乐家」：顶部共享双行 ComposerBox，宽屏（>=900px）左右默认展开积木库 `ModuleLibrary`（声音 / 色彩 / 曲式）与检查器 `Inspector`（默认「最近作品」/ 选中对象 / 输出与渲染）；从预设胶囊载入 13-orchestra-epic-symphony 并在第 1 行调整 86 BPM / A minor / 4/4 / 120s（改动的参数就地亮起红色 `*` 标记）。",
                    "在整曲积木区放乐团和 Aeolian/Phrygian 调式色彩，作用于整首歌。",
                    "整曲积木下方默认以 Master-Detail（段落行 `stage-row` + 当前段落面板 `active-stage-panel`）展开段落编排：点选段落后从左侧拖拽或点击放入模块（如「毛毡钢琴 + 稀疏三音动机」进 [Atmospheric Intro]，「史诗圆号 + 定音鼓 + 音乐厅混响」进 [Grand Climax]），并可在检查器「选中对象」停用单个模块对比。",
                    "若调整时长或切换曲式段数，在弹出的 `DurationFormDialog` 中确认自动积木迁移或检查潜在丢失；点击第 2 行右侧生成两首，在右侧「最近作品」与底部 PlayerDock（紧贴状态栏的引擎+显存胶囊）即时对比并存为预设。",
                ],
                "en": [
                    "Open Musician: the shared two-row ComposerBox sits at top while wide screens (>=900px) keep left ModuleLibrary (Sounds / Colors / Form) and right Inspector (Recent Works default / Selection / Output & Render) open. Load 13-orchestra-epic-symphony via the preset pill and adjust 86 BPM / A minor / 4/4 / 120s in Row 1 (modified parameters show in-place red `*` markers).",
                    "Place the ensemble and Aeolian/Phrygian modal colors in Global Blocks so they shape the whole track.",
                    "Arrange sections directly below Global Blocks in the default Master-Detail view (`stage-row` + `active-stage-panel`): select a section and click or drag modules into it (e.g., felt piano + sparse motif into [Atmospheric Intro], epic brass + timpani + concert hall reverb into [Grand Climax]), toggling single modules in Inspector -> Selection to compare.",
                    "When changing duration or blueprint stage count, confirm automatic block migration or review potential loss in `DurationFormDialog`; click Generate in Row 2, audition both takes in Inspector -> Recent Works & PlayerDock (with StatusBar Engine+VRAM pill flush above), then save as a preset.",
                ],
            },
            "recommended_mode": "pro",
            "preset_id": "13-orchestra-epic-symphony",
        },
        {
            "id": "US-6",
            "tier": "pro",
            "persona": {
                "zh-CN": "硬核音频工程师 / AI 音乐技术极客",
                "en": "Power Audio Engineer / AI Music Technologist",
            },
            "goal": {
                "zh-CN": "精细控制求解器 NFE、采样温度、随机种子与 ABC 乐谱，实现可复现的工程级交付。",
                "en": "Dial in ODE solver NFE, per-stage sampling, seed locking, and ABC notation for reproducible master-grade delivery.",
            },
            "steps": {
                "zh-CN": [
                    "在音乐家里载入 34-cyberpunk-synthwave，点击 ComposerBox 第 1 行最右侧齿轮图标打开「高级设置」（或在右侧检查器切至「输出与渲染」），任何偏离默认值的参数都会在就地显示红色 `*` 标记。",
                    "草稿迭代阶段切换 sampler=ab3（15 步 = 16 NFE，约 2× 提速），配合第 2 行 A 稳健 (temp=0.95) / B 灵感 (temp=1.10) 策略筛选最佳旋律种子。",
                    "V8.8+ 默认关闭 abc=False 以保持丰满编曲与防机械复读；需要改音符、按小节局部重录或移调时走两步法：① 锁 seed 并手动开启 abc=True 与 plan_caption_prompt=True 生成并导出 .abc 总谱（导入 .abc 或方式 ② 曲式迁移会自动开启）；② 传入 score（或 --score-file）与 score_semitones 精准修订移调后重渲染。",
                    "最终定稿切回默认 midpoint（32 NFE）或高档 euler50（50 NFE），保持 cfg_scale=1.0 渲染无损 FLAC，并运行 QA 验收体检。",
                ],
                "en": [
                    "Load 34-cyberpunk-synthwave in Musician and click the far-right gear icon in ComposerBox Row 1 (or open Inspector -> Output & Render) for Advanced Settings—every modified parameter shows an in-place red `*` marker.",
                    "Iterate fast with sampler=ab3 (15 steps = 16 NFE, ~2x speedup) using Row 2's Safe (temp=0.95) vs Creative (temp=1.10) strategy to pick the winning melody seed.",
                    "V8.8+ defaults to abc=False to preserve rich polyphony and avoid mechanical repetition; when editing notes, retaking by bar, or transposing, use the 2-step workflow: (1) lock seed and enable abc=True + plan_caption_prompt=True to generate/export the .abc score (auto-enabled for Method 2 or imported .abc), then (2) supply score (or --score-file) + score_semitones to edit/transpose and re-render.",
                    "Finalize with default midpoint (32 NFE) or high euler50 (50 NFE) at cfg_scale=1.0 in lossless FLAC and verify with QA.",
                ],
            },
            "recommended_mode": "pro",
            "preset_id": "34-cyberpunk-synthwave",
        },
        {
            "id": "US-7",
            "tier": "beginner",
            "persona": {
                "zh-CN": "手头有一首参考歌曲的创作者",
                "en": "Creator With a Reference Song",
            },
            "goal": {
                "zh-CN": "听出参考曲的速度、调、段落和配器，选择沿用哪些、改变哪些，然后直接生成或继续细调。",
                "en": "Find a reference song's tempo, key, sections and instruments, choose what to keep and what to change, then generate or refine.",
            },
            "steps": {
                "zh-CN": [
                    "打开「歌曲逆向」，拖入音频，或从「最近作品」及「内置预设 / 在线预设」案例库里选一首。默认用本机 CPU（local-tagger）分析、0 显存占用；要用本机 AI CLI 或多模态 API，在「更多分析」里重分析或在设置里拖拽排布引擎顺序。",
                    "看「听出了什么」：速度、调、段落、配器各有一个「沿用」开关，关掉的内容不会进入配方和提示词。",
                    "选「想怎么改」：忠实复刻（只改旋律）、同风变奏（中段加独奏，可换情绪）、跨界混搭（换整套乐器）。",
                    "直接生成 2 首，或送到音乐家通过 Master-Detail 段落面板细调，或用 SheetSage2 扒谱翻唱（导入乐谱自动开启 abc=True）。前半段满意、后半段跑偏时，用作品菜单里的「从某处重做（Retake）」。",
                ],
                "en": [
                    "Open Song Reverse and drop an audio file, or pick one from Recent Works or the Built-in / Online Presets library. Analysis runs on CPU (`local-tagger`, 0 VRAM) by default; switch to a local AI CLI or multimodal API from More analysis or reorder engines in Settings.",
                    "Inspect what was detected: tempo, key, sections, and instruments each have a Keep switch—switched-off traits stay out of the recipe and prompt.",
                    "Choose the rewrite mode: Stay close (new melody), Fresh twist (middle solo or new mood), or Mashup (swap the full instrumentation).",
                    "Generate 2 takes directly, send to Musician for Master-Detail section editing, or cover the melody with SheetSage2 (auto-enables abc=True). When only the ending drifts, use Retake from that cut point.",
                ],
            },
            "recommended_mode": "reverse",
            "preset_id": None,
        },
    ],
    "ace_params": [
        {
            "key": "duration",
            "label": {"zh-CN": "目标时长 (Duration)", "en": "Target Duration"},
            "default_val": {
                "zh-CN": "30s（单窗）/ 90–120s（完整）",
                "en": "30s (Single Window) / 90–120s (Full)",
            },
            "range": {
                "zh-CN": "1.5s – 600s（最高 10 分钟）",
                "en": "1.5s – 600s (up to 10 min)",
            },
            "beginner_visible": True,
            "effect": {
                "zh-CN": "控制生成音频总秒数。启用 --fixed-window 时 DiT 单渲染窗为 768 帧（= 30.72 秒 @ 25 tok/s），超长曲目自动滑窗无缝拼接。",
                "en": "Controls total audio length. With --fixed-window enabled, each DiT window spans 768 frames (30.72s at 25 tokens/sec); longer pieces stitch seamlessly across sliding windows.",
            },
            "tip": {
                "zh-CN": "试听与快速验证首选 30s（单窗零接缝、最快）；双副歌完整人声流行请设为 120–150s，影视 SFX 设为 1.5–6.0s。",
                "en": "Use 30s for fastest single-window drafts with zero seams; use 120–150s for full dual-chorus pop and 1.5–6.0s for film SFX.",
            },
        },
        {
            "key": "bpm",
            "label": {"zh-CN": "曲速 (BPM)", "en": "Tempo (BPM)"},
            "default_val": {
                "zh-CN": "Auto（预设锁定 60–166）",
                "en": "Auto (Preset-locked 60–166)",
            },
            "range": "40 – 240 BPM",
            "beginner_visible": False,
            "effect": {
                "zh-CN": "硬参数直接写入 Stage 1a YAML Plan 并校验，优先级高于提示词中的文本速度描述。",
                "en": "Hard metadata locked directly into the Stage 1a YAML Plan, overriding soft tempo words in the caption.",
            },
            "tip": {
                "zh-CN": "按 T = (4 × Bars × 60) / BPM 配合时长规划人声或 ABC 总谱小节数：Lofi 66–84、流行/House 115–128、8-bit Boss 战 148–166。",
                "en": "Match vocal or ABC score bar count to duration via T = (4 × Bars × 60) / BPM: Lo-fi 66–84, Pop/House 115–128, 8-bit Boss 148–166.",
            },
        },
        {
            "key": "keyscale",
            "label": {"zh-CN": "主调性 (Key & Scale)", "en": "Key & Scale"},
            "default_val": {
                "zh-CN": "Auto（如 C major / D minor）",
                "en": "Auto (e.g., C major / D minor)",
            },
            "range": {
                "zh-CN": "12 大调 / 12 小调（如 C major, F# minor, B♭ major）",
                "en": "12 Major / 12 Minor keys (e.g., C major, F# minor, B♭ major)",
            },
            "beginner_visible": False,
            "effect": {
                "zh-CN": "在 YAML Plan 中硬锁定和声主调，防止整曲中段无意跑调或乱转调。",
                "en": "Locks harmonic key center in the YAML Plan to prevent unintended mid-song key drift.",
            },
            "tip": {
                "zh-CN": "硬锁定主调后，可在 Caption 中叠加调式色彩（如 Dorian / Phrygian / Lydian / Pentatonic）精准塑形情绪。",
                "en": "Pair a locked keyscale with a modal color cue in the caption (Dorian, Phrygian, Lydian, Pentatonic) for exact emotional color.",
            },
        },
        {
            "key": "timesignature",
            "label": {"zh-CN": "拍号 (Time Signature)", "en": "Time Signature"},
            "default_val": {
                "zh-CN": "4（4/4 拍）",
                "en": "4 (4/4 time)",
            },
            "range": "3 (3/4) / 4 (4/4) / 6 (6/8)",
            "beginner_visible": False,
            "effect": {
                "zh-CN": "决定每小节律动分组与重音循环，直接约束 ABC 乐谱与 DiT 节奏骨架。",
                "en": "Defines bar accent grouping, constraining both optional ABC notation and DiT rhythmic phrasing.",
            },
            "tip": {
                "zh-CN": "流行/电子/芯片选 4；华尔兹与抒情独奏钢琴选 3；摇曳叙事民谣或凯尔特风选 6。",
                "en": "Use 4 for pop/EDM/chiptune, 3 for waltz and intimate piano, and 6 for swaying folk or Celtic ballads.",
            },
        },
        {
            "key": "sampler",
            "label": {"zh-CN": "DiT ODE 求解器 (Sampler)", "en": "DiT Flow-Matching Solver"},
            "default_val": {
                "zh-CN": "midpoint（默认 16 步 / 3 档质量：快速 ab3/15 · 默认 midpoint/16 · 高 euler50/50）",
                "en": "midpoint (default 16 steps / 3 quality tiers: fast ab3/15 · default midpoint/16 · high euler50/50)",
            },
            "range": "midpoint / ab3 / euler50 / euler / euler16",
            "beginner_visible": False,
            "effect": {
                "zh-CN": "midpoint（2阶中点，2×steps=32 NFE，V7.4 音乐与 SFX 统一默认生产基准）；ab3（3阶 Adams-Bashforth，fast 档 15 步 = 16 NFE，约 2× 提速高保真）；euler50（1阶欧拉 50 NFE，high 档细腻精修，约 1.6× 耗时）；euler（1阶欧拉通用别名，NFE=steps）；euler16（16 NFE 极速草稿）。",
                "en": "midpoint (2nd-order, 2*steps=32 NFE, V7.4 default production baseline for music & SFX); ab3 (3rd-order Adams-Bashforth, fast tier 15 steps = 16 NFE, ~2x faster high fidelity); euler50 (1st-order 50 NFE, high tier fine detail, ~1.6x slower); euler (1st-order Euler alias, NFE=steps); euler16 (16 NFE fast draft).",
            },
            "tip": {
                "zh-CN": "支持 3 档生成质量一键切换：快速（fast: ab3/15）、默认（default: midpoint/16，瞬态清晰与速度最均衡）、高（high: euler50/50，管弦与高频细节更细腻）；显式指定 sampler/steps 始终优先于质量档位。",
                "en": "Use 3-tier quality presets for 1-click switching: fast (ab3/15), default (midpoint/16, best balance of transient clarity and speed), and high (euler50/50, finer overtones); explicit sampler/steps always override quality tiers.",
            },
        },
        {
            "key": "steps",
            "label": {"zh-CN": "求解步数 (Steps)", "en": "Solver Steps"},
            "default_val": {
                "zh-CN": "16（默认 midpoint / SFX）/ 15（快速 ab3）/ 50（高 euler50）",
                "en": "16 (default midpoint / SFX) / 15 (fast ab3) / 50 (high euler50)",
            },
            "range": {
                "zh-CN": "12 – 50（随质量档位与求解器自动联动默认步数）",
                "en": "12 – 50 (auto-linked per quality tier & solver)",
            },
            "beginner_visible": False,
            "effect": {
                "zh-CN": "与求解器共同决定实际 DiT 前向次数（NFE）：midpoint 为 2×steps（默认 16 步 = 32 NFE），ab3 为 steps+1（快速档 15 步 = 16 NFE），euler50 / euler16 / euler 为 steps（高档 50 步 = 50 NFE）。",
                "en": "Combined with the solver to determine exact DiT evaluations (NFE): 2*steps for midpoint (default 16 = 32 NFE), steps+1 for ab3 (fast tier 15 = 16 NFE), and steps for euler50 / euler16 / euler (high tier 50 = 50 NFE).",
            },
            "tip": {
                "zh-CN": "切换质量档位（fast / default / high）或求解器时不显式指定 steps 会自动匹配校准步数（ab3→15、midpoint→16、euler50→50），无需手动换算。",
                "en": "Switching quality tiers (fast / default / high) or solvers without explicit steps automatically selects the calibrated step count (ab3->15, midpoint->16, euler50->50).",
            },
        },
        {
            "key": "cfg_scale",
            "label": {"zh-CN": "引导强度 (CFG Scale)", "en": "CFG Scale"},
            "default_val": "1.0",
            "range": {
                "zh-CN": "1.0 – 2.0（Flash 蒸馏权重推荐 1.0）",
                "en": "1.0 – 2.0 (1.0 recommended for distilled Flash weights)",
            },
            "beginner_visible": False,
            "effect": {
                "zh-CN": "控制文本/条件对 DiT 速度场的无分类器引导强度。ACE-Music-V1-Flash 为蒸馏权重，1.0 默认即达最佳平衡。",
                "en": "Controls classifier-free guidance strength on DiT velocity. ACE-Music-V1-Flash uses distilled weights calibrated for cfg_scale=1.0.",
            },
            "tip": {
                "zh-CN": "保持 1.0 最自然无金属伪影；切忌按传统未蒸馏模型习惯拉高到 5.0–7.0，否则高频容易过饱和失真。",
                "en": "Keep at 1.0 for clean, natural dynamics; avoid raising to 5–7 as with non-distilled models, which introduces metallic harshness.",
            },
        },
        {
            "key": "plan_caption_prompt",
            "label": {"zh-CN": "锁定编曲描述 (Lock Plan Caption)", "en": "Lock Plan Caption"},
            "default_val": {
                "zh-CN": "True（专业 / SFX）/ False（自由）",
                "en": "True (Pro / SFX) / False (Freeform)",
            },
            "range": {
                "zh-CN": "True / False（配合 plan_caption）",
                "en": "True / False (paired with plan_caption)",
            },
            "beginner_visible": False,
            "effect": {
                "zh-CN": "开启后强制 DiT 直接读取用户精确编写的 plan_caption，禁止 Stage 1a LM 自行改写稀释配器与混音限定词。",
                "en": "Prevents Stage 1a LM from rewriting your caption, passing exact instrumentation, mix, and SFX cues straight to DiT.",
            },
            "tip": {
                "zh-CN": "纯音乐模式下仅含 `[Section]` 括号标签会被 LM 折叠为 `[Instrumental]`（仅向 DiT 传递 `zxx` 音色/织体线索），因此「`caption` 动态弧线 + 锁定 `plan_caption`」是纯音乐宏观结构的核心控制杆；专业 5 声道配器与影视短 SFX 同样必须开启。",
                "en": "In instrumental mode, bracket-only `[Section]` tags fold to `[Instrumental]` in the LM (reaching DiT as `zxx` timbre cues only), making `caption` dynamic arc + locked `plan_caption` a primary structural lever; also essential for strict 5-channel orchestration and non-musical Film SFX.",
            },
        },
        {
            "key": "abc",
            "label": {"zh-CN": "ABC 总谱规划 (ABC Notation)", "en": "ABC Notation Stage"},
            "default_val": {
                "zh-CN": "False（V8.8+ 默认关闭，丰满编曲与防机械复读优先）/ True（方式 ② 曲式迁移或导入 .abc 自动开启，或按需手动开启）",
                "en": "False (V8.8+ default off for rich arrangement & anti-repetition) / True (auto-enabled for Method 2 or imported .abc, or manually toggled)",
            },
            "range": "True / False",
            "beginner_visible": False,
            "effect": {
                "zh-CN": "V8.8+ 遵循上游 ACE-Music 默认关闭：由 music 阶段（temp=1.0, penalty=1.25）直接端到端作曲，保留更丰满的多声部编曲并避免单声部 ABC 在低惩罚（1.005）下的机械复读瓶颈。需要可编辑 .abc 总谱、五线谱/钢琴卷帘改音符、按小节局部重录或精准移调时，手动开启开关或 CLI `--abc` 即可启用。",
                "en": "Off by default since V8.8 (matching upstream ACE-Music): lets the music stage (temp=1.0, penalty=1.25) compose end-to-end to preserve rich polyphonic arrangement and avoid single-staff ABC mechanical repetition loops. Toggle on manually (or pass CLI `--abc`) whenever you want an editable .abc score, note editing in Sheet/Piano Roll, bar-level retake, or transposition.",
            },
            "tip": {
                "zh-CN": "影视 SFX 始终强制 abc=False；使用方式 ②（人声曲式迁移 Vocal-to-Ins）或导入 .abc 乐谱时会自动启用 abc=True，平时创作保持默认关闭即可获得最自然丰满的编曲。",
                "en": "Film SFX always enforces abc=False; using Method 2 (Vocal-to-Ins form transfer) or importing an .abc score automatically turns on abc=True—otherwise keep it off for the richest, least repetitive arrangement.",
            },
        },
        {
            "key": "sampling_plan",
            "label": {"zh-CN": "Plan 阶段采样 (Plan Sampling)", "en": "Plan Stage Sampling"},
            "default_val": "temp=1.0, top_k=30, top_p=0.9, pen=1.0, win=0",
            "range": {
                "zh-CN": "官方 /api/info 核验默认",
                "en": "Official /api/info verified defaults",
            },
            "beginner_visible": False,
            "effect": {
                "zh-CN": "控制 Stage 1a YAML 编曲计划的生成随机性，硬参数（bpm/keyscale/duration）优先级始终高于采样。",
                "en": "Controls Stage 1a YAML Plan generation randomness; hard parameters always take precedence over sampling.",
            },
            "tip": {
                "zh-CN": "一般保持官方默认即可，优先通过硬参数与 lockPlanCaption 实现可控性。",
                "en": "Leave at official defaults and rely on hard metadata fields plus lockPlanCaption for deterministic structure.",
            },
        },
        {
            "key": "sampling_abc",
            "label": {"zh-CN": "ABC 乐谱采样 (ABC Sampling)", "en": "ABC Stage Sampling"},
            "default_val": "temp=0.7, top_k=30, top_p=0.9, pen=1.005, win=100",
            "range": {
                "zh-CN": "官方 /api/info 核验默认",
                "en": "Official /api/info verified defaults",
            },
            "beginner_visible": False,
            "effect": {
                "zh-CN": "较低温度（0.7）与微弱惩罚（1.005 / window=100）保证 ABC 记谱法小节时值与调号语法高度合法。",
                "en": "Lower temperature (0.7) with gentle penalty (1.005, window=100) keeps ABC bar lengths, meter, and chord syntax valid.",
            },
            "tip": {
                "zh-CN": "切勿把 ABC 温度拉高到 1.1+，以免破坏小节拍数导致乐谱解析失败。",
                "en": "Avoid raising ABC temperature above 1.0, which can corrupt bar counts and notation grammar.",
            },
        },
        {
            "key": "sampling_music",
            "label": {"zh-CN": "音乐 Token 采样 (Music Sampling)", "en": "Music Token Sampling"},
            "default_val": {
                "zh-CN": "temp=1.0, pen=1.25（常规）/ 1.18（循环）/ 1.2（SFX）, win=50",
                "en": "temp=1.0, pen=1.25 (music) / 1.18 (loop mode) / 1.2 (SFX), win=50",
            },
            "range": "temp 0.80–1.15 / penalty 1.00–1.60",
            "beginner_visible": False,
            "effect": {
                "zh-CN": "控制 25 tok/s 语义音乐 Token 的创意发散度与局部重复抑制（window=50 即 2 秒滑动窗）。默认音乐 penalty 为 1.25，循环模式守住 1.18 底线以防复读塌缩。",
                "en": "Controls creativity and local repetition suppression for 25 tokens/sec semantic music tokens (window=50 equals 2 seconds). Default music penalty is 1.25, and loop mode holds a 1.18 floor to prevent loop collapse.",
            },
            "tip": {
                "zh-CN": "稳态游戏循环 BGM 开启循环模式自动调整至 1.18（高于 1.15 防卡顿底线，显式设定如 1.20 始终保留）；常规乐曲保持 1.25 即可兼顾流畅与段落推进。",
                "en": "Enable loop mode for steady game BGM (defaults to 1.18, safely above the 1.15 anti-stutter floor, while explicit values like 1.20 are preserved); keep 1.25 for non-loop tracks.",
            },
        },
        {
            "key": "loop_penalty",
            "label": {"zh-CN": "重复惩罚 (Loop Penalty)", "en": "Repetition / Loop Penalty"},
            "default_val": {
                "zh-CN": "1.25（常规音乐默认）/ 1.18（循环模式）",
                "en": "1.25 (music default) / 1.18 (loop mode)",
            },
            "range": "1.00 – 1.60 (SFX 保持引擎默认 1.20)",
            "beginner_visible": False,
            "effect": {
                "zh-CN": "映射到 sampling.music.penalty，控制 2 秒窗口内乐句重复与推进之间的平衡：越高越不易鬼畜复读，越低越容易稳定循环。",
                "en": "Maps to sampling.music.penalty, balancing phrase progression against repetition over a 2-second window: higher suppresses stuck loops, lower favors steady ostinato looping.",
            },
            "tip": {
                "zh-CN": "常规作品沿用默认 1.25；无缝游戏循环 BGM 开启 --loop-mode 自动设为 1.18（若手动指定如 1.20、1.30 或 1.00 则始终保留显式值）。",
                "en": "Keep default 1.25 for full songs; turn on --loop-mode to auto-set 1.18 for seamless game BGM (explicit values like 1.20, 1.30, or 1.00 are always preserved).",
            },
        },
        {
            "key": "hissyfilter",
            "label": {"zh-CN": "高频底噪清理 (HissyFilter)", "en": "Post-Decode HissyFilter"},
            "default_val": {
                "zh-CN": "0.25（已安装权重时音乐自动开启）/ 0 关闭 / SFX 不自动开启",
                "en": "0.25 (auto for music when installed) / 0 to disable / off by default for SFX",
            },
            "range": "0.0 – 1.0",
            "beginner_visible": False,
            "effect": {
                "zh-CN": "解码后神经高频去嘶声滤波，可明显减少合成器与弦乐中的解码器高频颗粒嘶声。V7.3 在检测到 HissyFilter 权重就绪时对音乐默认施加温和的 0.25。",
                "en": "Post-decode neural de-hiss filter that cleans decoder high-frequency hiss in synths and strings. In V7.3, music automatically applies a gentle 0.25 when HissyFilter weights are installed.",
            },
            "tip": {
                "zh-CN": "未安装权重时自动回落为关闭；如需保留原始 Lo-fi 磁带底噪或彻底跳过，显式传 0（`--hissyfilter 0`）；影视 SFX 默认不启用以免削弱高频瞬间细节。",
                "en": "Falls back cleanly to off when weights are absent; pass explicit 0 (`--hissyfilter 0`) to preserve raw lo-fi hiss, and keep it off by default for Film SFX transients.",
            },
        },
        {
            "key": "output_target_lufs",
            "label": {"zh-CN": "目标响度与解码规格 (Loudness & Audio)", "en": "Target Loudness & Decoder"},
            "default_val": "-16.0 LUFS / 48 kHz Stereo (loop_depth=2)",
            "range": {
                "zh-CN": "ITU-R BS.1770 计量基准",
                "en": "ITU-R BS.1770 loudness reference",
            },
            "beginner_visible": False,
            "effect": {
                "zh-CN": "解码器原生输出 48 kHz 立体声并按 -16.0 LUFS 统一响度，与 Apple Music 标准一致且为后期留足峰值余量。",
                "en": "Audio decoder outputs native 48 kHz stereo normalized to -16.0 LUFS, matching Apple Music Sound Check with clean headroom.",
            },
            "tip": {
                "zh-CN": "发行 Spotify/YouTube 可在母带轻推至 -14 LUFS（真峰值 ≤ -1 dBTP）；影视 SFX 由内置 DSP 统一至 -1 dBFS 峰值。",
                "en": "Optionally master up to -14 LUFS (-1 dBTP) for Spotify/YouTube; Film SFX uses built-in DSP peak normalization to -1 dBFS.",
            },
        },
        {
            "key": "seed",
            "label": {"zh-CN": "随机种子 (Seed)", "en": "Random Seed"},
            "default_val": {
                "zh-CN": "Random（支持双首 Twin-Seeds）",
                "en": "Random (supports Twin-Seeds A/B)",
            },
            "range": {
                "zh-CN": "任意非负整数",
                "en": "Any non-negative integer",
            },
            "beginner_visible": False,
            "effect": {
                "zh-CN": "固定整条 LM + DiT 推理链的随机数状态，用于可复现实验与局部提示词/配器微调。",
                "en": "Fixes the RNG state across LM and DiT for reproducible renders and controlled A/B recipe tweaks.",
            },
            "tip": {
                "zh-CN": "90% 满意仅差旋律走向时先换 2–3 个 seed；旋律极佳想换配器或升采样品质时锁死 seed 再重渲。",
                "en": "Try 2–3 new seeds before rewriting a good prompt; lock the winning seed when swapping mix blocks or upgrading solver quality.",
            },
        },
        {
            "key": "retake",
            "label": {"zh-CN": "局部续写重做 (Retake)", "en": "Partial Retake (Cut & Continue)"},
            "default_val": {
                "zh-CN": "POST /api/sessions/{id}/retake",
                "en": "POST /api/sessions/{id}/retake",
            },
            "range": {
                "zh-CN": "seconds: 2s ~ (时长-2s), 可选 seed",
                "en": "seconds: 2s to (duration - 2s), optional seed",
            },
            "beginner_visible": False,
            "effect": {
                "zh-CN": "保留本地引擎已有会话 [0, cut_seconds] 的原始语义与声学前缀，仅从指定切点起用新随机种子重新采样后续段落并无缝拼接。",
                "en": "Keeps the original [0, cut_seconds] prefix from a local engine session and resamples only the continuation after the cut point with a new seed.",
            },
            "tip": {
                "zh-CN": "主歌抓耳但副歌或尾奏跑偏时首选 Retake，切点尽量落在乐句/小节交界处（如 0:18 或副歌前 1 拍），衔接最自然。",
                "en": "Ideal when the intro/verse shines but the chorus or ending drifts—place the cut right on a phrase or bar boundary (e.g., 0:18) for seamless transitions.",
            },
        },
        {
            "key": "score",
            "label": {"zh-CN": "翻唱乐谱与移调 (Cover Score / Transpose)", "en": "Cover ABC Score & Transposition"},
            "default_val": {
                "zh-CN": "score + score_semitones + score_octaves",
                "en": "score + score_semitones + score_octaves",
            },
            "range": {
                "zh-CN": "semitones: -12..+12 / octaves: -2..+2",
                "en": "semitones: -12..+12 / octaves: -2..+2",
            },
            "beginner_visible": False,
            "effect": {
                "zh-CN": "向引擎注入显式 ABC 总谱（可由 SheetSage2 经 /api/library/upload + /api/sessions/{id}/score 自动扒谱或手工编写），直接绕过 LM Stage 2 规划并强制锁定整曲旋律骨架与宏观段落结构，同时支持精准移调。",
                "en": "Injects an explicit ABC lead sheet (e.g., from SheetSage2 or custom notation), bypassing LM Stage 2 planning to hard-bind melody and macro section structure while supporting exact transposition.",
            },
            "tip": {
                "zh-CN": "ACE-Music-V1-Flash 无原生音频风格参考输入，因此「参考曲风格反推（Style Reverse）+ SheetSage2 扒谱（Cover）」是实现原曲翻唱与风格迁移的黄金组合。",
                "en": "Because ACE-Music-V1-Flash has no native audio-reference style conditioning, pairing Style Reverse with SheetSage2 ABC Cover gives full style + melody control.",
            },
        },
    ],
    "modes_guide": [
        {
            "key": "ionian",
            "name": {"zh-CN": "伊奥尼亚 / 自然大调 (Ionian)", "en": "Ionian (Natural Major)"},
            "formula": "1-2-3-4-5-6-7",
            "mood": {
                "zh-CN": "阳光明亮、坦荡治愈、温暖积极、英雄开朗",
                "en": "Bright, uplifting, warm, sunlit, heroic optimism",
            },
            "genres": {
                "zh-CN": "现代流行、像素农场、8-bit 冒险主题、凯旋交响",
                "en": "Modern pop, cozy pixel farm, 8-bit adventure, triumphant cinema",
            },
            "prompt_tip": "bright Ionian major tonality, uplifting warm diatonic harmony",
        },
        {
            "key": "dorian",
            "name": {"zh-CN": "多利亚调式 (Dorian)", "en": "Dorian Mode"},
            "formula": "1-2-b3-4-5-6-b7",
            "mood": {
                "zh-CN": "酷炫微甜、带希望的忧郁、神秘英雄感、都市丝滑",
                "en": "Cool, bittersweet sophistication, nocturnal groove, heroic mystery",
            },
            "genres": {
                "zh-CN": "复古合成器波、酷爵士、Neo-Soul R&B、RPG 迷宫冒险",
                "en": "Synthwave, cool jazz, neo-soul R&B, RPG dungeon themes",
            },
            "prompt_tip": "modal Dorian groove, minor-with-bright-sixth sophisticated color",
        },
        {
            "key": "phrygian",
            "name": {"zh-CN": "弗里吉亚调式 (Phrygian)", "en": "Phrygian Mode"},
            "formula": "1-b2-b3-4-5-b6-b7",
            "mood": {
                "zh-CN": "暗黑压迫、剑拔弩张、危机紧迫、异域史诗张力",
                "en": "Ominous, intense, menacing tension, dark exotic drama",
            },
            "genres": {
                "zh-CN": "高燃 Boss 战、悬疑惊悚配乐、暗黑金属、沙漠史诗",
                "en": "Boss battle BGM, suspense thriller, dark metal, desert epics",
            },
            "prompt_tip": "tense Phrygian minor inflection, ominous flat-second boss tension",
        },
        {
            "key": "lydian",
            "name": {"zh-CN": "利底亚调式 (Lydian)", "en": "Lydian Mode"},
            "formula": "1-2-3-#4-5-6-7",
            "mood": {
                "zh-CN": "梦幻漂浮、星际失重、奇幻魔法光辉、空灵升华",
                "en": "Dreamy, floating, wondrous, weightless sci-fi and fantasy lift",
            },
            "genres": {
                "zh-CN": "科幻宇宙原声、奇幻冒险序曲、空灵氛围、治愈电影配乐",
                "en": "Sci-fi space cinema, fantasy overtures, ethereal ambient scores",
            },
            "prompt_tip": "dreamy Lydian harmonic lift, floating raised-fourth magical wonder",
        },
        {
            "key": "mixolydian",
            "name": {"zh-CN": "混合利底亚调式 (Mixolydian)", "en": "Mixolydian Mode"},
            "formula": "1-2-3-4-5-6-b7",
            "mood": {
                "zh-CN": "洒脱奔放、温暖布鲁斯律动、公路自由感、松弛自信",
                "en": "Warm, bluesy, laid-back drive, open-highway rock swagger",
            },
            "genres": {
                "zh-CN": "复古独立公路摇滚、Lofi 蓝调、Funk 律动、夏日巡航",
                "en": "Retro indie highway rock, lo-fi blues, vintage funk, summer cruise",
            },
            "prompt_tip": "warm Mixolydian groove, laid-back flat-seventh bluesy drive",
        },
        {
            "key": "aeolian",
            "name": {"zh-CN": "爱奥利亚 / 自然小调 (Aeolian)", "en": "Aeolian (Natural Minor)"},
            "formula": "1-2-b3-4-5-b6-b7",
            "mood": {
                "zh-CN": "深沉厚重、哀伤叙事、史诗悲壮、赛博冷峻",
                "en": "Deep, poignant, dramatic weight, tragic epic, cyberpunk noir",
            },
            "genres": {
                "zh-CN": "史诗电影管弦、赛博潜行/合成器波、雨夜钢琴、抒情慢歌",
                "en": "Epic cinematic orchestra, cyberpunk synthwave, rainy night piano",
            },
            "prompt_tip": "deep Aeolian natural minor, poignant cinematic emotional weight",
        },
        {
            "key": "pentatonic",
            "name": {"zh-CN": "五声音阶 (Pentatonic)", "en": "Pentatonic Scale"},
            "formula": "1-2-3-5-6 / 1-b3-4-5-b7",
            "mood": {
                "zh-CN": "东方古韵、留白空灵、纯净隽永、极易入耳抓旋律",
                "en": "Eastern poise, spacious clarity, timeless lyrical catchiness",
            },
            "genres": {
                "zh-CN": "中国国风古筝竹笛、日式和风尺八、凯尔特民谣、禅意疗愈",
                "en": "Chinese guofeng, Japanese shakuhachi zen, Celtic folk, healing",
            },
            "prompt_tip": "lyrical Eastern pentatonic melody, spacious traditional call-and-response phrasing",
        },
    ],
    "structure_guide": [
        {
            "id": "short-clip",
            "name": {"zh-CN": "30 秒单窗快剪 / 音色试听", "en": "30s Single-Window Clip & Audition"},
            "duration": "15-50s (rec 30-35s)",
            "sections": "2-4",
            "flow": "Intro -> Theme A -> Climax -> Outro",
            "best_for": {
                "zh-CN": "短视频卡点、音色验证与极速原型（30s 严格落在 768 帧 = 30.72s 单 DiT 窗内，零接缝最快）",
                "en": "Short-form clips, timbre checks, and rapid prototypes (30s fits inside one 768-frame / 30.72s DiT window with zero seams)",
            },
        },
        {
            "id": "game-bgm-loop",
            "name": {"zh-CN": "游戏关卡循环 / Lofi 学习 BGM", "en": "Game Loop / Lo-fi Study BGM"},
            "duration": "60-90s",
            "sections": "5-6",
            "flow": "Intro -> Theme A -> Theme B -> Bridge -> Theme A Reprise -> Outro",
            "best_for": {
                "zh-CN": "像素 RPG 城镇、地牢循环、Lofi 咖啡馆与专注学习背景音乐（纯音乐中段标签仅作 DiT 织体提示，宏观演进由 caption 动态弧线/ABC 总谱与时长共同驱动）",
                "en": "Pixel RPG towns, dungeon loops, lo-fi cafés, and focus study BGM (in instrumental mode stage tags act as DiT texture hints while macro flow comes from caption dynamic arc, duration, or explicit ABC score)",
            },
        },
        {
            "id": "modern-pop-full",
            "name": {"zh-CN": "完整双副歌 + 桥段流行单曲", "en": "Full Dual-Chorus + Bridge Pop Song"},
            "duration": "120-150s",
            "sections": "9-10",
            "flow": "Intro -> V1 -> Pre -> Ch1 -> V2 -> Pre -> Ch2 -> Bridge -> Final Ch -> Outro",
            "best_for": {
                "zh-CN": "完整中英文人声流行、国风抒情与电台单曲（人声模式下实词歌词与段落标签直接送入 LM 约束曲式，务必完整写出每次重复副歌）",
                "en": "Complete vocal pop, Mandarin ballads, and radio singles (in vocal mode real sung lyrics preserve section tags to the LM—write every Chorus explicitly)",
            },
        },
        {
            "id": "rock-anime-op",
            "name": {"zh-CN": "燃向摇滚 / 动漫 OP 乐队曲式", "en": "Anime Rock / Band OP Form"},
            "duration": "90-120s",
            "sections": "7-8",
            "flow": "Intro Hook -> V1 -> Pre -> Ch1 -> Guitar Solo -> Bridge -> Final Ch -> Outro",
            "best_for": {
                "zh-CN": "高燃动漫 OP、独立摇滚、朋克乐队与电吉他 Solo 推进曲目",
                "en": "High-energy anime openings, indie rock, pop-punk, and guitar-solo driven band tracks",
            },
        },
        {
            "id": "cinematic-epic",
            "name": {"zh-CN": "电影原声 / 交响大弧线", "en": "Cinematic Symphony Arc"},
            "duration": "105-180s",
            "sections": "5-6",
            "flow": "Atmospheric Intro -> Motif A -> Development -> Quiet Breakdown -> Grand Climax -> Coda",
            "best_for": {
                "zh-CN": "史诗电影管弦、奇幻冒险序曲、北欧空灵弦乐与星际科幻管风琴（留足动态渐强空间）",
                "en": "Epic orchestral scores, fantasy overtures, Nordic ambient strings, and sci-fi organ crescendos",
            },
        },
        {
            "id": "edm-club-arc",
            "name": {"zh-CN": "双 Drop 电子舞曲 / 合成器波", "en": "Dual-Drop EDM / Synthwave"},
            "duration": "105-150s",
            "sections": "7",
            "flow": "Intro Beat -> Build-Up 1 -> Drop 1 -> Breakdown Bridge -> Build-Up 2 -> Final Drop -> Outro",
            "best_for": {
                "zh-CN": "Deep House、赛博朋克 Synthwave、Chillstep 俱乐部与高能电音现场（配合侧链抽吸律动）",
                "en": "Melodic deep house, cyberpunk synthwave, and club EDM featuring twin energy drops and sidechain pulse",
            },
        },
        {
            "id": "sfx-oneshot",
            "name": {"zh-CN": "影视短音效 / 拟音三段包络（含 sfx-transition）", "en": "Film SFX & Foley 3-Stage Envelope (incl. sfx-transition)"},
            "duration": "1.0-10.0s (rec 1.5-6.0s)",
            "sections": "1-2 (Attack-Body-Tail)",
            "flow": "Attack (0-150ms Transient) -> Body (Core Material Energy) -> Tail (Natural Decay/Cutoff)",
            "best_for": {
                "zh-CN": "预告片 Braam 重击、悬疑 Riser（sfx-transition）、转场 Whoosh、爆破与科幻能量场（强制 abc=False + DSP 裁切归一化）",
                "en": "Trailer braams, tension risers (sfx-transition), whooshes, explosions, and sci-fi surges (abc=False + auto DSP trim/normalize)",
            },
        },
    ],
    "qa_rules": [
        {
            "id": "QA-1",
            "title": {
                "zh-CN": "Tier 1 · 零 GPU 静态硬门禁与双语零冲突审计",
                "en": "Tier 1 · Zero-GPU Static Hard Gate & Conflict Audit",
            },
            "threshold": "100/100 (0 errors)",
            "command": "./tape-deck qa check-static",
            "detail": {
                "zh-CN": "校验全部 67 主原型 + 14 子变体 = 81 套配方、10 套乐团 5 声道覆盖、163 乐器/音效积木与 30 混音 FX 双语零遗漏、案例库 SHA-256 + ffprobe 时长、知识库规范及默认提示词 Lint（配合单元测试）。",
                "en": "Audits all 67 top-level archetypes + 14 sub-variants = 81 recipes, 10 ensemble 5-channel mappings, 163 bilingual blocks, 30 mixing FX, showcase SHA-256 + ffprobe duration, knowledge integrity, and default prompt lint.",
            },
        },
        {
            "id": "QA-2",
            "title": {
                "zh-CN": "Tier 2 · 零 GPU 提示词 Linter、纯芯片触发词审查与 6 维控制消融",
                "en": "Tier 2 · Zero-GPU Prompt Linter, Pure-Chip Trigger Check & 6-Axis Control Ablation",
            },
            "threshold": "Lint >= 80/100 (81/81 catalog recipes = 100); Ablation 6/6 PASS (>= 90)",
            "command": "./tape-deck qa check-prompt \"<prompt>\" --mode instrumental --duration 60",
            "detail": {
                "zh-CN": "生成前先用 qa check-prompt 校验：覆盖 81 套配方（67 主原型 + 14 变体），对人声与 ABC 总谱锁定作品严格校验曲式段落/时长对齐，对纯音乐校验基础时长边界（12–600s），拦截 [Chorus x2] 简写、自相矛盾词、SFX 违禁旋律词及纯芯片模式下的现代鼓/摇滚/混响触发词（支持否定语境豁免）；并用 ./tape-deck musician qa --skip-existing 执行 6 维波形 MIR 消融。",
                "en": "Run qa check-prompt before GPU inference across 81 recipes (67 archetypes + 14 variants): enforces section/duration fit on vocal & ABC-score-locked tracks, validates 12–600s bounds on plain instrumentals, catches [Chorus x2] shorthand, contradictions, SFX melody terms, and negation-aware modern drum/rock/reverb triggers on strict pure-chip profiles; run ./tape-deck musician qa --skip-existing for 6-axis MIR ablations.",
            },
        },
        {
            "id": "QA-3",
            "title": {
                "zh-CN": "Tier 3 · 单例门禁与 81 配方 (67 主原型 + 14 变体) 100 分真实声学回归",
                "en": "Tier 3 · Single-Case Gate & 81-Recipe (67 Archetypes + 14 Variants) Audio Regression",
            },
            "threshold": "81/81 PASS (each >= 90/100, avg >= 95)",
            "command": "./tape-deck qa check-case --id <preset-id>",
            "detail": {
                "zh-CN": "单条验收用 qa check-case（全量 67 主原型 + 14 变体 = 81 配方、10 乐团、163 积木、30 混音 FX 用 ./tape-deck musician qa --skip-existing）。音乐 100 分制：乐理硬参数（30）+ 音频工程/零削波（25）+ 语义对齐（25）+ 声学画像（20）；影视 SFX 100 分制：时长适配（25）+ 信号质量（25）+ 频谱特征（25）+ 包络瞬态（25）。",
                "en": "Gate individual cases with qa check-case (or full 81-recipe sweep covering 67 archetypes + 14 variants, 10 ensembles, 163 blocks, and 30 mixing FX via ./tape-deck musician qa --skip-existing). Music 100-pt rubric: metadata (30) + engineering/zero-clipping (25) + semantic alignment (25) + acoustic profile (20); Film SFX 100-pt rubric: duration fit (25) + signal quality (25) + spectral character (25) + envelope/transients (25).",
            },
        },
        {
            "id": "QA-4",
            "title": {
                "zh-CN": "影视 SFX 三段包络与自动 DSP 规范（-45 dBFS / -1 dBFS）",
                "en": "Film SFX 3-Stage Envelope & Auto DSP Gate",
            },
            "threshold": ">= 90/100 (25+25+25+25), Peak <= -1.0 dBFS, 0 clicks",
            "command": "./tape-deck qa check-case --id 37-sfx-cinema-boom-braam --generate",
            "detail": {
                "zh-CN": "强制 abc=False 与 plan_caption_prompt=True；自动执行 -45 dBFS 智能静音裁切（15ms 前置 / 80ms 尾音留白）、5ms/35ms 边缘微淡化与 -1.0 dBFS 峰值归一化（亦可用 ./tape-deck sfx 生成）。",
                "en": "Enforces abc=False and plan_caption_prompt=True, then applies -45 dBFS silence trim (15ms lead / 80ms tail pads), 5ms/35ms edge fades, and -1.0 dBFS peak normalization (or render via ./tape-deck sfx).",
            },
        },
        {
            "id": "QA-5",
            "title": {
                "zh-CN": "Tier 4 · 桌面端类型构建与 Electron Playwright E2E 验收",
                "en": "Tier 4 · Desktop Type-Check Build & Electron Playwright E2E",
            },
            "threshold": "100% PASS (0 TS errors, all E2E green)",
            "command": "npm --prefix desktop run build && npm --prefix desktop test",
            "detail": {
                "zh-CN": "验证 TypeScript 严格编译、快速创作 ↔ 音乐家两级渐进式披露、作品配方还原、时间轴拖放与键盘操作、自定义预设持久化与双首 A/B 播放器全流程。",
                "en": "Verifies strict TypeScript builds, Quick create-vs-Musician 2-level progressive disclosure, track recipe restore, timeline drag-and-drop with keyboard equivalents, custom preset persistence, and twin-take A/B playback.",
            },
        },
        {
            "id": "QA-6",
            "title": {
                "zh-CN": "Rule 8 · 内置 CPU 乐器识别与细粒度风格逆向 100 分门禁",
                "en": "Rule 8 · Built-In CPU Instrument Recognition & Style Reverse Gate",
            },
            "threshold": "ONNX >= 88/100 (min >= 75, FP <= 1); Fallback >= 80/100",
            "command": "./tape-deck qa check-reverse",
            "detail": {
                "zh-CN": "使用默认 Priority #1 内置 PANNs MobileNetV2 ONNX（5 窗批推理 + 校准 AudioSet-527 索引）+ Layer-1 MIR 覆盖 14 首跨曲风/中英文人声/影视 SFX 基准集，按乐器 F1（35）+ 声学锚点（25）+ 细粒度曲风区分（20）+ 提示词覆盖（20）量化打分。",
                "en": "Benchmarks the default Priority #1 PANNs MobileNetV2 ONNX (5-window batched inference + verified AudioSet-527 indices) + Layer-1 MIR across 14 multi-genre/vocal/SFX tracks on Instrument F1 (35) + Acoustic Anchors (25) + Fine-Grained Style (20) + Prompt Coverage (20).",
            },
        },
        {
            "id": "QA-7",
            "title": {
                "zh-CN": "Rule 6 · 三域可插拔 QA 架构与 5 传感芯片硬件纯净度门禁",
                "en": "Rule 6 · 3-Domain Pluggable QA & 5-Sensor Chiptune Hardware Purity Gate",
            },
            "threshold": "Pure Chip >= 85/100 (20-75Hz<=5%, 35-95Hz<=8%, spike<=0.170, side/mid<=0.050); LFSR sfm_burst>=0.20 (WARNING)",
            "command": "./tape-deck nes-render <score.abc> -o out.wav --drums full_5ch_dpcm --qa",
            "detail": {
                "zh-CN": "按三域可插拔路由（standard_music / chiptune_hardware / film_sfx）执行专项体检。芯片硬件纯净度以 1990 NES 2A03 真机实测为基准（20–75Hz 2.2–2.3%、35–95Hz 2.8–3.1%、spike 0.119–0.126、side/mid 0.000、LFSR sfm_burst 0.34–0.39），在纯芯片配置（nes-2a03-pure / gameboy-dmg-pure）对现代底鼓与立体声渗入启用硬否决封顶（≤79.9 C），而第 5 传感 LFSR 军鼓/踩镲缺失与融合模式仅发 WARNING 提醒，并支持一键真 5 通道 NES 2A03 硬件渲染。",
                "en": "Routes every track into one of 3 pluggable QA domains (standard_music / chiptune_hardware / film_sfx). Chiptune hardware purity is calibrated on measured 1990 NES 2A03 hardware (20–75Hz 2.2–2.3%, 35–95Hz 2.8–3.1%, spike 0.119–0.126, side/mid 0.000, LFSR sfm_burst 0.34–0.39): hard-veto ceiling (<=79.9 C) blocks modern kick/stereo bleed on strict pure profiles (nes-2a03-pure / gameboy-dmg-pure), while the 5th LFSR percussion sensor and hybrid mode stay WARNING-only, backed by the True 5-ch NES 2A03 renderer.",
            },
        },
        {
            "id": "QA-8",
            "title": {
                "zh-CN": "Rule 6 / 10 · ABC 反单调非阻断 WARNING 标准与 45 首语料实测基准",
                "en": "Rule 6 / 10 · ABC Anti-Monotony Non-Blocking WARNING Standard & 45-Track Corpus Reference",
            },
            "threshold": "WARNING-only (cap -6.0 pts, NEVER fatal): chords>=2, unique_bars>=35% (loop 25%), dead_air<=25%, 2-bar<4x (loop 6x)",
            "command": "./tape-deck qa check-case --id 70-kage-cyber-ninja-8bit --json",
            "detail": {
                "zh-CN": "基于 45 首纯器乐 ABC 总谱语料实测分位数标定（中位数：5 种和弦、64.4% 不重复小节、7.5% 空拍小节；对照 K1 佳作 5 和弦 / 61.1% vs K2 单调样例 1 和弦 / 22.9% / 28.6% 空拍）。严格区分致命旋律塌缩（collapsed 硬否决）与反单调四项非阻断 WARNING（上限 -6.0 分、绝不压低评级或触发 fatal_issues，自动豁免 drone/ambient/ritual/zen 与 SFX）。",
                "en": "Calibrated against 45 measured instrumental ABC scores (medians: 5 unique chords, 64.4% unique bars, 7.5% dead-air rest; K1 reference 5 chords / 61.1% vs K2 monotony 1 chord / 22.9% / 28.6% rest). Strictly separates fatal melody collapse (hard veto) from the 4 advisory anti-monotony WARNING checks (capped at -6.0 pts, never fatal or grade-capping, automatically exempting drone/ambient/ritual/zen & SFX).",
            },
        },
    ],
    "qa_benchmarks": deepcopy(QA_REFERENCE_BENCHMARKS),
    "sources": [
        {
            "id": "ace-hf",
            "category": "official",
            "title": "ACE-Music/ACE-Music-V1-Flash (Hugging Face Model Card)",
            "url": "https://huggingface.co/ACE-Music/ACE-Music-V1-Flash",
            "takeaway": {
                "zh-CN": "官方模型规格：Qwen3.5 2B Looped LM + 2B DiT Flow Matching + 48 kHz 立体声解码器，支持最长 10 分钟与 30+ 语种。",
                "en": "Official model card: Qwen3.5 2B Looped LM + 2B DiT Flow Matching + 48 kHz stereo decoder supporting up to 10 minutes and 30+ languages.",
            },
        },
        {
            "id": "ace-github",
            "category": "official",
            "title": "ACE-Music/ACE-Music-V1-Flash (Official GitHub Repository)",
            "url": "https://github.com/ACE-Music/ACE-Music-V1-Flash",
            "takeaway": {
                "zh-CN": "官方代码库，核验 midpoint / ab3 / euler / euler16 / euler50 ODE 求解器数学、三阶段采样默认参数与 plan_caption/abc 契约。",
                "en": "Official source repo documenting midpoint/ab3/euler/euler16/euler50 ODE solvers, per-stage sampling defaults, and plan_caption/abc contracts.",
            },
        },
        {
            "id": "ace-comfyui",
            "category": "official",
            "title": "Comfy-Org/ACE-Music-V1-Flash Checkpoints",
            "url": "https://huggingface.co/Comfy-Org/ACE-Music-V1-Flash",
            "takeaway": {
                "zh-CN": "官方 ComfyUI 打包权重与节点生态参考，便于跨工作流核对权重规格。",
                "en": "Official ComfyUI checkpoint distribution for cross-ecosystem weight verification.",
            },
        },
        {
            "id": "abc-standard",
            "category": "theory",
            "title": "ABC Music Notation Standard v2.1",
            "url": "https://abcnotation.com/wiki/abc:standard:v2.1",
            "takeaway": {
                "zh-CN": "ACE Music 可选 Stage 1b 乐谱层遵循的文本记谱规范，支持精确旋律、小节拍号与和弦编辑移调。",
                "en": "Text-based music notation standard powering ACE Music's optional Stage 1b editable score and transposition workflow.",
            },
        },
        {
            "id": "itu-bs1770",
            "category": "qa",
            "title": "ITU-R BS.1770 — Audio Programme Loudness & True-Peak Measurement",
            "url": "https://www.itu.int/rec/R-REC-BS.1770",
            "takeaway": {
                "zh-CN": "国际响度（LUFS）与真峰值（dBTP）计量基准，是广播、流媒体与本地母带质检的底层声学标准。",
                "en": "International K-weighted loudness (LUFS) and true-peak (dBTP) measurement standard underpinning modern audio QA.",
            },
        },
        {
            "id": "ebu-r128",
            "category": "theory",
            "title": "EBU Tech — Loudness (EBU R128)",
            "url": "https://tech.ebu.ch/loudness",
            "takeaway": {
                "zh-CN": "欧洲广播与影视后期响度规范（-23 LUFS / -1 dBTP），指导电影配乐大动态与防削波设计。",
                "en": "Broadcast and film post-production loudness recommendation (-23 LUFS / -1 dBTP) guiding wide cinematic dynamic range.",
            },
        },
        {
            "id": "spotify-loudness",
            "category": "theory",
            "title": "Spotify for Artists — Loudness Normalization",
            "url": "https://artists.spotify.com/help/article/loudness-normalization",
            "takeaway": {
                "zh-CN": "主流流媒体 -14 LUFS 集成响度与 -1 dBTP 真峰值发行参考，避免过度压缩损失动态。",
                "en": "Streaming loudness target (-14 LUFS, -1 dBTP true peak) preventing over-compressed dynamics.",
            },
        },
        {
            "id": "apple-digital-masters",
            "category": "theory",
            "title": "Apple Digital Masters & Sound Check (-16 LUFS)",
            "url": "https://www.apple.com/apple-music/apple-digital-masters/",
            "takeaway": {
                "zh-CN": "Apple Music -16 LUFS 与无削波母带标准，直接对应 ACE-Music-V1-Flash 内置 output_target_lufs=-16.0。",
                "en": "Apple Music -16 LUFS and clip-free mastering guide, matching ACE-Music-V1-Flash's built-in output_target_lufs=-16.0.",
            },
        },
        {
            "id": "fad-paper",
            "category": "qa",
            "title": "Fréchet Audio Distance (Kilgour et al., 2019)",
            "url": "https://arxiv.org/abs/1812.08466",
            "takeaway": {
                "zh-CN": "行业通用的生成音频分布距离指标（FAD），用于评估 AI 生成音乐整体声学保真度。",
                "en": "Standard distribution-level metric (FAD) measuring acoustic realism of generated music against studio reference sets.",
            },
        },
        {
            "id": "clap-paper",
            "category": "qa",
            "title": "Large-Scale CLAP: Contrastive Language-Audio Pretraining (Wu et al., 2023)",
            "url": "https://arxiv.org/abs/2211.06687",
            "takeaway": {
                "zh-CN": "跨模态文本-音频对齐模型（CLAP），衡量提示词描述与生成音频之间的语义一致性。",
                "en": "Contrastive text-audio alignment framework (CLAP) used as a benchmark for prompt-to-audio semantic adherence.",
            },
        },
        {
            "id": "nng-progressive-disclosure",
            "category": "ux",
            "title": "Nielsen Norman Group — Progressive Disclosure",
            "url": "https://www.nngroup.com/articles/progressive-disclosure/",
            "takeaway": {
                "zh-CN": "渐进式披露与「两级法则（2-Level Rule）」：主界面只露高频基础项和选中对象的设置，采样参数集中在一次点击可达的「高级设置」里。",
                "en": "Progressive Disclosure and the 2-Level Rule: keep Level 1 simple for beginners and place modular DAW/solver controls one click away in Level 2.",
            },
        },
        {
            "id": "suno-platform",
            "category": "ux",
            "title": "Suno — Simple vs Custom Mode AI Music UX",
            "url": "https://suno.com/",
            "takeaway": {
                "zh-CN": "验证了「一句话极简模式 + 双首 A/B 候选」对新手的极低门槛价值，以及向 Custom 歌词/风格模式平滑过渡的产品范式。",
                "en": "Establishes the Simple Mode (one-sentence prompt + twin A/B takes) vs Custom Mode (lyrics/style) dual-tier UX paradigm.",
            },
        },
        {
            "id": "sheetsage2-hf",
            "category": "analysis",
            "title": "m-a-p / SheetSage2 (MERT-v2-FullSong Audio-to-Score)",
            "url": "https://huggingface.co/m-a-p/SheetSage2",
            "takeaway": {
                "zh-CN": "基于 MERT-v2-FullSong 的全曲音频转乐谱模型，原生集成于 acemusic sheetsage2 与 /api/sessions/{id}/score，输出 ABC 总谱支撑旋律保真翻唱。",
                "en": "Full-song audio-to-lead-sheet model built on MERT-v2-FullSong, integrated with acemusic sheetsage2 and /api/sessions/{id}/score for melody-preserving ABC covers.",
            },
        },
        {
            "id": "vllm-multimodal",
            "category": "analysis",
            "title": "vLLM Documentation — Multimodal Audio Inputs",
            "url": "https://docs.vllm.ai/en/latest/features/multimodal_inputs.html",
            "takeaway": {
                "zh-CN": "本地部署多模态音频大模型并通过 OpenAI 兼容 /v1/chat/completions（input_audio 协议）接入 Studio Layer 2 语义反推的官方规范。",
                "en": "Official guide for serving local multimodal audio LLMs over OpenAI-compatible /v1/chat/completions (input_audio) for Studio Layer 2 refinement.",
            },
        },
        {
            "id": "qwen2-audio",
            "category": "analysis",
            "title": "Qwen2-Audio-7B-Instruct (Hugging Face)",
            "url": "https://huggingface.co/Qwen/Qwen2-Audio-7B-Instruct",
            "takeaway": {
                "zh-CN": "阿里通义 7B 音频-文本多模态指令模型（INT4/AWQ 约 8–10 GB VRAM），擅长中英文乐器、唱腔与混音风格语义解析。",
                "en": "7B audio-text instruction model (~8–10 GB VRAM in INT4/AWQ) excelling at bilingual instrumentation, vocal phrasing, and mix captioning.",
            },
        },
        {
            "id": "qwen25-omni",
            "category": "analysis",
            "title": "Qwen2.5-Omni-7B (Hugging Face)",
            "url": "https://huggingface.co/Qwen/Qwen2.5-Omni-7B",
            "takeaway": {
                "zh-CN": "阿里通义 7B 全模态模型，在复杂编曲结构理解与结构化 JSON 提示词反推任务中表现突出。",
                "en": "7B omni-modal model delivering strong complex arrangement understanding and structured JSON prompt reverse-engineering.",
            },
        },
        {
            "id": "lp-musiccaps",
            "category": "analysis",
            "title": "LP-MusicCaps: LLM-Based Pseudo Music Captioning (Doh et al., 2023)",
            "url": "https://arxiv.org/abs/2307.16372",
            "takeaway": {
                "zh-CN": "奠定「音乐标签 → LLM 伪标注 → 端到端音乐描述生成」范式的经典 Music Captioning 论文。",
                "en": "Foundational music captioning research establishing the tag-to-LLM pseudo-captioning paradigm.",
            },
        },
        {
            "id": "beat-this",
            "category": "analysis",
            "title": "Beat This! Accurate Beat Tracking Without DBN Postprocessing (ISMIR 2024)",
            "url": "https://arxiv.org/abs/2407.21658",
            "takeaway": {
                "zh-CN": "ISMIR 2024 免 DBN 后处理的端到端节拍与小节首拍追踪前沿研究，现代深度 MIR 节奏分析标杆。",
                "en": "ISMIR 2024 end-to-end DBN-free beat and downbeat tracking benchmark for modern deep MIR rhythm analysis.",
            },
        },
        {
            "id": "librosa-docs",
            "category": "analysis",
            "title": "librosa — Python Audio & Music Analysis Documentation",
            "url": "https://librosa.org/doc/latest/index.html",
            "takeaway": {
                "zh-CN": "Python 社区音乐信息检索（STFT / Chroma / 节拍追踪 / 频谱特征）事实标准参考文档。",
                "en": "De-facto Python MIR reference documentation for STFT, Chroma, beat tracking, and spectral feature analysis.",
            },
        },
        {
            "id": "essentia-upf",
            "category": "analysis",
            "title": "Essentia — Open-Source Audio & MIR Library (UPF MTG)",
            "url": "https://essentia.upf.edu/",
            "takeaway": {
                "zh-CN": "庞培法布拉大学 MTG 维护的 C++/Python 高性能 MIR 声学特征与音乐理解库。",
                "en": "High-performance C++/Python MIR and acoustic feature extraction library maintained by UPF MTG.",
            },
        },
    ],
}


def _catalog_counts() -> dict[str, int]:
    from .musician import ENSEMBLE_KITS, MUSICIAN_PALETTES, MUSICIAN_PRESETS

    total_presets = len(MUSICIAN_PRESETS)
    sfx_presets = sum(1 for p in MUSICIAN_PRESETS if p.get("creation_mode") == "sfx")
    music_presets = total_presets - sfx_presets
    non_default_variants = sum(
        max(0, len(p.get("variants") or []) - 1)
        for p in MUSICIAN_PRESETS
        if isinstance(p.get("variants"), list)
    )
    total_recipes = total_presets + non_default_variants
    ensembles = len(ENSEMBLE_KITS)
    instruments = sum(len(v) for v in MUSICIAN_PALETTES.get("instruments", {}).values())
    mixing_fx = len(MUSICIAN_PALETTES.get("mixing_post", []))
    return {
        "presets": total_presets,
        "variants": non_default_variants,
        "total_recipes": total_recipes,
        "music": music_presets,
        "sfx": sfx_presets,
        "ensembles": ensembles,
        "instruments": instruments,
        "mixing_fx": mixing_fx,
    }


def get_knowledge_payload() -> dict[str, Any]:
    """Return a fresh deep copy of the bilingual Knowledge Hub payload with live catalog counts."""
    payload = deepcopy(_KNOWLEDGE_PAYLOAD)
    counts = _catalog_counts()
    n_presets = counts["presets"]
    n_variants = counts["variants"]
    n_recipes = counts["total_recipes"]
    n_music = counts["music"]
    n_sfx = counts["sfx"]
    n_ensembles = counts["ensembles"]
    n_instruments = counts["instruments"]
    n_mixing_fx = counts["mixing_fx"]

    for step in payload.get("quick_start", []):
        if step.get("step") == 2:
            step["summary"] = {
                "zh-CN": (
                    f"模板与案例库采用「内置预设 / 在线预设」孪生一级标签页，覆盖 8 大曲风分类（含游戏 BGM）与 8 种情绪色彩、"
                    f"{n_presets} 套主原型 + {n_variants} 套子变体（共 {n_recipes} 套配方，含 {n_music} 音乐原型 + {n_sfx} 影视 SFX），"
                    "采用在线优先 SHA-256 缓存试听音频；一键载入或混搭进画布，微调情绪词或速度即得专属变体。"
                ),
                "en": (
                    f"Template & Showcase Library features Twin First-Class tabs (Built-in Presets vs Online Presets) across 8 genre categories (including Game BGM), "
                    f"8 moods, and {n_presets} archetypes + {n_variants} sub-variants ({n_recipes} total recipes: {n_music} music archetypes + {n_sfx} film SFX) "
                    "with online-first SHA-256 cached audition audio. Load or remix onto the canvas and tweak mood or tempo in seconds."
                ),
            }

    for rule in payload.get("qa_rules", []):
        if rule.get("id") == "QA-1":
            rule["detail"] = {
                "zh-CN": (
                    f"校验全部 {n_presets} 主原型 + {n_variants} 子变体 = {n_recipes} 套配方、{n_ensembles} 套乐团 5 声道覆盖、"
                    f"{n_instruments} 乐器/音效积木与 {n_mixing_fx} 混音 FX 双语零遗漏、"
                    "案例库 SHA-256 + ffprobe 时长、知识库规范及默认提示词 Lint（配合单元测试）。"
                ),
                "en": (
                    f"Audits all {n_presets} archetypes + {n_variants} sub-variants = {n_recipes} recipes, "
                    f"{n_ensembles} ensemble 5-channel mappings, {n_instruments} bilingual blocks, {n_mixing_fx} mixing FX, "
                    "showcase SHA-256 + ffprobe duration, knowledge integrity, and default prompt lint."
                ),
            }
        elif rule.get("id") == "QA-2":
            rule["threshold"] = f"Lint >= 80/100 ({n_recipes}/{n_recipes} catalog recipes = 100); Ablation 6/6 PASS (>= 90)"
            rule["detail"] = {
                "zh-CN": (
                    f"生成前先用 qa check-prompt 校验：覆盖 {n_recipes} 套配方（{n_presets} 主原型 + {n_variants} 变体），"
                    "对人声与 ABC 总谱锁定作品严格校验曲式段落/时长对齐，对纯音乐校验基础时长边界（12–600s），"
                    "拦截 [Chorus x2] 简写、自相矛盾词、SFX 违禁旋律词及纯芯片模式下的现代鼓/摇滚/混响触发词（支持否定语境豁免）；"
                    "并用 ./tape-deck musician qa --skip-existing 执行 6 维波形 MIR 消融。"
                ),
                "en": (
                    f"Run qa check-prompt before GPU inference across {n_recipes} recipes ({n_presets} archetypes + {n_variants} variants): "
                    "enforces section/duration fit on vocal & ABC-score-locked tracks, validates 12–600s bounds on plain instrumentals, "
                    "catches [Chorus x2] shorthand, contradictions, SFX melody terms, and negation-aware modern drum/rock/reverb triggers on strict pure-chip profiles; "
                    "run ./tape-deck musician qa --skip-existing for 6-axis MIR ablations."
                ),
            }
        elif rule.get("id") == "QA-3":
            rule["title"] = {
                "zh-CN": f"Tier 3 · 单例门禁与 {n_recipes} 配方 ({n_presets} 主原型 + {n_variants} 变体) 100 分真实声学回归",
                "en": f"Tier 3 · Single-Case Gate & {n_recipes}-Recipe ({n_presets} Archetypes + {n_variants} Variants) Audio Regression",
            }
            rule["threshold"] = f"{n_recipes}/{n_recipes} PASS (each >= 90/100, avg >= 95)"
            rule["detail"] = {
                "zh-CN": (
                    f"单条验收用 qa check-case（全量 {n_presets} 主原型 + {n_variants} 变体 = {n_recipes} 配方、{n_ensembles} 乐团、{n_instruments} 积木、{n_mixing_fx} 混音 FX 用 ./tape-deck musician qa --skip-existing）。"
                    "音乐 100 分制：乐理硬参数（30）+ 音频工程/零削波（25）+ 语义对齐（25）+ 声学画像（20）；"
                    "影视 SFX 100 分制：时长适配（25）+ 信号质量（25）+ 频谱特征（25）+ 包络瞬态（25）。"
                ),
                "en": (
                    f"Gate individual cases with qa check-case (or full {n_recipes}-recipe sweep covering {n_presets} archetypes + {n_variants} variants, "
                    f"{n_ensembles} ensembles, {n_instruments} blocks, and {n_mixing_fx} mixing FX via ./tape-deck musician qa --skip-existing). "
                    "Music 100-pt rubric: metadata (30) + engineering/zero-clipping (25) + semantic alignment (25) + acoustic profile (20); "
                    "Film SFX 100-pt rubric: duration fit (25) + signal quality (25) + spectral character (25) + envelope/transients (25)."
                ),
            }

    payload["qa_benchmarks"] = deepcopy(QA_REFERENCE_BENCHMARKS)
    return payload


def load_knowledge_hub() -> dict[str, Any]:
    """Return the full Knowledge Hub payload including all registered knowledge docs."""
    return get_knowledge_payload()


def get_knowledge_hub() -> dict[str, Any]:
    """Alias for ``get_knowledge_payload()`` returning the full Knowledge Hub payload."""
    return get_knowledge_payload()
