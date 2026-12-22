# Tape Deck — 全项目质检与 10 维控制力实测验收报告 (QA Report)

- **评测模型**：`ACE-Music/ACE-Music-V1-Flash`（本地 RTX 4070 SUPER GPU 实测）+ 内置 CPU 听音模型 `PANNs MobileNetV2 ONNX (~20 MB)`
- **验收方法规范**：详见 [`docs/QA_METHODOLOGY.md`](QA_METHODOLOGY.md) 与 [`docs/QA_SPEC.md`](QA_SPEC.md)（含 Rule 1–8）
- **生成时间**：`2026-12-22 19:41:00`
- **项目综合验收得分**：**97.83 / 100**（门槛 ≥ 90 分：**通过 PASS**）
- **Tier 1 · 乐器/乐团/选项库静态质检**：**100.0 / 100**（91 乐器与音效积木 · 9 乐团机架 · 8 曲式蓝图 · 7 音色家族 · 22 混音工艺 · 0 冲突）
- **Tier 2 · 10 维控制力专项打分（含 V6.1 风格逆向、V6 原生 Retake、V6.2/V6.3 三档变化与 V6.4 内置 CPU ONNX 乐器识别）**：**96.80 / 100**（基础 6 维 **99.68** + 轴 7 **92.6** + 轴 8 **92.0** + 轴 9 **90.2** + 轴 10 **95.1**，通过率 **10/10**）
- **Tier 3 · 45 预设实测音频均分（39 音乐 + 6 影视 SFX）**：**96.69 / 100**（最低分 92.2，通过率 **45/45**）

## 一、Tier 1：乐器、乐团关联与音乐选项静态质检

| 检查项 | 结果 |
| --- | --- |
| 7 Categories + Icons + Default Ensembles | **PASS** |
| 9 Ensemble Racks × 5-Channel Native Coverage | **PASS** |
| Bilingual & Link Integrity (91 instruments, 10 motifs, 8 modes, 22 FX) | **PASS** |
| 45 Presets Compilation, Icons & Zero Conflict Guard | **PASS** |
| 45 Presets V4 Modular Expansion & Structure-Duration Fit (8 Blueprints, 7 Families, 7 Combos) | **PASS** |

## 二、Tier 2：提示词与 V6 / V6.2 / V6.4 音频驱动 10 维控制力打分矩阵

| 控制维度 | 结果 | 得分 | 实测声学与 Plan 证据 |
| --- | --- | ---: | --- |
| 轴 1 · 乐器控制力 (钢琴 vs 8-bit 芯片 vs 古筝竹笛) | **PASS** | **100.0** | Same 108 BPM / D major; spectral centroids: Piano=1055.3 Hz, 8-bit=3587.7 Hz, Guzheng=1428.5 Hz (spread 2532.4 Hz); Plan instrument lock=PASS |
| 轴 2 · 旋律与动机控制力 (16 分跳音琶音 vs 稀疏三音留白) | **PASS** | **100.0** | Same Solo Piano 112 BPM / C major; onset density: Staccato Arpeggio=4.47 Hz vs Sparse Breathing=1.0 Hz; Plan motif lock=PASS |
| 轴 3 · 调式与调性控制力 (C 大调 / D 小调 / E 弗里吉亚) | **PASS** | **100.0** | Plan keyscale locked 'C major' / 'D minor' / 'E minor'; in-scale chromagram energy avg=0.690 |
| 轴 4 · 情感与动态弧线控制力 (静谧冥想 vs 史诗爆发) | **PASS** | **100.0** | Calm RMS=-18.57 dBFS / onset=3.91 Hz vs Epic RMS=-16.84 dBFS / onset=2.04 Hz (swell=-0.6 dB) |
| 轴 5 · 速度与拍号控制力 (72 vs 140 BPM & 3/4 华尔兹) | **PASS** | **98.9** | Plan BPM locked 72 vs 140 (onset 2.52 vs 2.84 Hz); Waltz meter locked 3/4 |
| 轴 6 · 氛围混音、双语提示词与中英人声分离 | **PASS** | **99.2** | Dry 8-bit W=0.0854 vs Space W=0.4893; Bilingual 8-bit zh=99.0/en=99.7; Vocals EN=en/ZH=zh |
| 轴 7 · V6.1 风格逆向控制力 (6 首《铲子骑士》OST + Synthwave/CityPop v2/Funk 闭环实测) | **PASS** | **92.6** | **8-bit 芯片组（6 首真实 OST）**：6/6 命中 `nes-2a03-chip` #1，Rule 6 均分 **97.23 (S)**，4 首快节奏芯片还原度均值 **90.6 (A)**；**复古律动闭环组（3 首母带→全配器多段落逆向→克隆）**：**3/3 真值流派 Top-1 精准命中**（Outrun Synthwave `88%` / Tokyo CityPop v2 `92%` / Retro Funk `89%`），**V6.1 升级移除 `[:1]` 配器截断并注入 7 段动态曲式 + ABC 骨架 + 反复读惩罚**：CityPop v2 逆向自动保留全部 **9 种乐器**（DX7/铜管/中音萨克斯独奏/合唱吉他/80s 弦乐/Slap 贝斯/鼓组/拍手铃鼓）与 **7 段曲式**，克隆 Rule 6 达 **100.0 (S)**、音频还原度从 `78.7 (C)` 跃升至 **92.0 (A)**（+13.3 分）、主体 10s RMS 动态变化幅值从 `1.04 dB` 提升至 **3.20 dB**（3.08×）、回测清晰 Top-1 CityPop `90%`；3 首克隆 Rule 6 均分 **97.73 (S)**、音频还原度均分 **89.5 (B+)**（Synthwave **94.8** / CityPop v2 **92.0** / Funk **81.8**） |
| 轴 8 · V6 原生引擎 Retake 续写重做控制力 (75s VRC6 曲目 `@24.0s` 真机续写) | **PASS** | **92.0** | 前 24s 保留度 **PrefixCos=1.0000 / WaveCorr=0.9997 (40/40)**；24s 后全新续写 **SuffixWaveCorr=0.0727 (27/30)**，精确保持 `152 BPM / A minor`；接缝平滑 **SeamRMS=-15.22 dBFS** 无断音无爆音 (25/30) |
| 轴 9 · V6.2 / V6.3 风格逆向三档变化 & 可拖拽排序回退管线 (CityPop 95s 母带实测) | **PASS** | **90.2** | 4 首 95s 真机生成全员 **Rule 6 = 100.0 (S)**、Prompt Lint 全员 **100.0 (S)**：① **忠实致敬（默认档）**：Rule 6 **100.0 (S)**、音频还原 **95.2 (S)**（`112→112 BPM` / `Top-1 CityPop 93%` / 主体动态 **3.54 dB**）；② **同风变奏（A/B 双首 + 自动注入电吉他 Bridge Solo）**：Take A **90.2 (A)** / Take B **95.4 (S)**（均分 **92.8**），A/B 波形相关仅 **0.0013**（零同质化）；③ **跨界混搭（× `nes-2a03-chip` 8-bit 乐团）**：Plan 精准锁定 `112 BPM`，音色 100% 迁移至干声高频 8-bit（`Top-1 01-8bit-virtuoso 86%` / `W=0.0521` / `cent=2427.9 Hz` / 音色迁移 **35/35**），严苛 MIR-BPM 混搭控制分 **82.5 (B)**（按 Plan BPM 为 **100.0 S**）；④ **V6.3 可拖拽排序回退管线（默认 `local-tagger` #1，可选启用 `local-cli` 与 `openai-compatible` 自由排序回退）**：默认 0 显存 <0.5s 秒出 Tier 3 纯 CPU 乐器识别 + MIR；启用并拖拽 `local-cli` 至首位时自动探测本机 `agy` / `claude` / `codex`（3/3 命中，优先 `agy` 原生听音），实测 `cli:agy+mir` 30s 内零 API Key 精准听出 7 项乐器（萨克斯/铜管/Slap 贝斯/80s 鼓组/清音放克吉他/DX7 电钢/合成器铺底）与 5 段定制曲式，Prompt Lint **100.0 (S)**，任意引擎失败按排序链自动无感回退至后续引擎直至 `local-tagger` 兜底 |
| 轴 10 · V6.4 内置 CPU ONNX 乐器识别与细粒度风格逆向 (Rule 8 14 曲基准 + RTX 4070 SUPER 4 流派闭环) | **PASS** | **95.1** | **① Rule 8 · 14 曲跨曲风/中英文人声/影视 SFX CPU 基准（`./tape-deck qa check-reverse`）**：升级 AudioSet-527 官方校准索引 + 5 窗 32 kHz 批推理 + 神经标签主动融合预设匹配与中英提示词后，默认 `onnx-panns+mir` 均分从纯 DSP 回退基线 `81.49`（Top-1 `10/14` / F1 `0.723`）跃升至 **97.25 / 100 (S，最低 89.5，Top-1 = 14/14，乐器 F1 = 1.000，跨流派违禁误报 = 0)**；其中 `01-8bit-bgm` 由 `75.0` → **100.0 (S)**、`06-guofeng` 由 `50.0` → **100.0 (S)**、`13-vocal-guofeng-zh` 由 `29.0` → **94.0 (A，精准检出中文人声 + 古筝竹笛)**、`09-vocal-synthpop` **100.0 (S)**；未见商业真音轨《铲子骑士 OST》（*Strike the Earth* / *Pastorale*）均 99% 命中对应 8-bit 预设且零吉他串扰；**② RTX 4070 SUPER 纯默认 `onnx-tagger+mir` 4 流派闭环克隆（零 CLI / 零外部 API）**：4 首 75–90s 克隆 **Rule 6 均分 97.73 (S)**（国风 **98.2** / CityPop **97.9** / Funk **95.4** / 电影管弦 **99.4**）、**音频还原度 Fidelity 均分 90.33 (A)**（Funk 跃升至 **98.3 S**、CityPop **93.0 A**、管弦 **88.7 B+**、国风 **81.3 B**）、**回听神经乐器留存率 16/16 (100%)**、4/4 同流派精确闭环（试听页：`outputs/experiments/v64_onnx_reverse_qa/review_v64_onnx_reverse.html`） |

### 桌面应用能力（不计入上面的控制力均分）

| 能力 | 结果 | 得分 | 评分项与实测证据（2026-12-23，演示模式，未做真机听感对比） |
| --- | --- | ---: | --- |
| 作品配方还原（继续编辑） | **PASS** | **92.0** | ① 内容还原 **40/40**：快速创作 8 个风格各生成一次、清空后「继续编辑」再生成，两次提交的配方逐字段一致 8/8（最大 5.6 KB，含 12–15 个模块、1–10 段）；② 轮询开销 **20/20**：36 首作品的 `state` 不含配方，只返回 `has_recipe`；③ 局部重做继承父作品配方 **20/20**（`test_studio.py`）；④ 兼容 **12/20**：旧版本作品没有配方，只能还原提示词和基本设置 |
| 歌曲逆向「沿用」开关 | **PASS** | **90.0** | ① 关掉的内容不进入配方、模块、段落说明和提示词 **50/50**：27 首案例音频中的 21 首音乐，×3 种改法 ×5 种开关组合 ×中英文，共 630 组，0 处遗漏；② 未关掉的内容保留 **20/20**（同一批用例核对速度和乐器模块）；③ 三个去向使用同一份配方 **20/20**（E2E：直接生成、送到音乐家、继续编辑）；④ 任意提示词 **0/10**：多模态模型自由书写的提示词只能去掉速度和调，乐器和段落描述可能残留 |
| 音乐家时间轴与检查器 | **PASS** | **91.0** | ① 拖放 **40/40**：E2E 用真实鼠标拖动模块（加入整曲、加入段落、插到指定位置、排序、跨轨移动、Alt 复制、移除）、段落（排序、从素材库插入）和预设（替换、混入），共 11 种操作，另放入 4 种文件，结果全部正确；重复模块被拒收并说明；② 键盘等价操作与撤销 **25/25**：Enter 加入、Alt+方向键移动、Delete 移除，焦点跟随模块；③ 设置定位 **20/20**：4 个读数都定位到唯一输入框，14 项高级设置各出现 1 次，「已改」可逐项恢复，提交给引擎的值与界面一致；④ 覆盖范围 **6/15**：文件用合成事件放入，未从系统文件管理器实拖；未用读屏软件测试；自定义预设和跨界组合只能点击载入 |

## 三、Tier 3：45 种预设实测质检明细（39 音乐 + 6 影视 SFX）

| # | Preset ID | 名称 | 乐团编制 | BPM / 调式 | 时长 | 总分 | 等级 | 乐理/时长 | 工程/声能 | 语义/频谱 | 声学/包络 | 实测特征 (RMS / 质心 / 宽场 / Onset) |
| --- | --- | --- | --- | --- | --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| 01 | `01-8bit-virtuoso` | 8-bit 演奏家 · 红白机冒险 | `nes-2a03-chip` | 132 / C major | 74.66s | **99.3** | S | 30.0 | 25.0 | 24.3 | 20.0 | -18.04 dBFS / 2646.4 Hz / W=0.0166 / 5.91 Hz |
| 02 | `02-8bit-twilight-town` | 8-bit 像素 RPG · 黄昏小镇 | `nes-2a03-chip` | 108 / G major | 60.0s | **96.7** | S | 30.0 | 25.0 | 21.7 | 20.0 | -17.93 dBFS / 2171.4 Hz / W=0.1419 / 1.8 Hz |
| 03 | `03-8bit-boss-battle` | 8-bit 高燃 Boss 战 | `nes-2a03-chip` | 154 / E minor | 75.0s | **98.7** | S | 30.0 | 25.0 | 23.7 | 20.0 | -18.89 dBFS / 2984.9 Hz / W=0.0357 / 3.55 Hz |
| 04 | `04-16bit-snes-fantasy` | 16-bit 超任奇幻世界地图 | `snes-16bit-rpg` | 120 / D major | 75.0s | **95.4** | S | 30.0 | 25.0 | 20.4 | 20.0 | -18.4 dBFS / 2437.3 Hz / W=0.1914 / 3.81 Hz |
| 05 | `05-cyber-stealth-bgm` | 赛博潜行任务 · 脉冲电子 | `analog-synth-rig` | 112 / C minor | 60.0s | **95.4** | S | 30.0 | 25.0 | 20.4 | 20.0 | -17.84 dBFS / 632.7 Hz / W=0.125 / 2.37 Hz |
| 06 | `06-cozy-pixel-farm` | 治愈系独立像素农场 | `snes-16bit-rpg` | 110 / G major | 60.02s | **96.8** | S | 30.0 | 25.0 | 21.8 | 20.0 | -17.66 dBFS / 1754.6 Hz / W=0.0539 / 2.82 Hz |
| 07 | `07-lofi-study-classic` | 经典 Lofi 学习节拍 | `lofi-tape-rig` | 78 / F major | 89.3s | **98.2** | S | 30.0 | 25.0 | 23.2 | 20.0 | -17.37 dBFS / 1064.6 Hz / W=0.079 / 2.12 Hz |
| 08 | `08-lofi-tokyo-rain` | 深夜东京雨窗 · 氛围 Lofi | `lofi-tape-rig` | 66 / D minor | 89.88s | **97.3** | S | 30.0 | 25.0 | 22.3 | 20.0 | -17.71 dBFS / 416.0 Hz / W=0.1045 / 2.35 Hz |
| 09 | `09-jazzhop-vinyl-groove` | Jazzhop 复古采样爵士说唱 | `lofi-tape-rig` | 88 / B♭ major | 90.02s | **94.7** | A | 30.0 | 25.0 | 19.7 | 20.0 | -17.57 dBFS / 1779.8 Hz / W=0.1221 / 3.72 Hz |
| 10 | `10-vaporwave-mallsoft` | Vaporwave 复古蒸汽波 | `analog-synth-rig` | 74 / A major | 89.42s | **96.6** | S | 30.0 | 25.0 | 21.6 | 20.0 | -18.37 dBFS / 583.3 Hz / W=0.1626 / 1.71 Hz |
| 11 | `11-chillstep-night-glow` | Chillstep 温柔碎拍电子 | `analog-synth-rig` | 136 / E minor | 89.95s | **96.6** | S | 30.0 | 25.0 | 21.6 | 20.0 | -17.05 dBFS / 527.3 Hz / W=0.0782 / 3.38 Hz |
| 12 | `12-lofi-guitar-cafe` | 咖啡馆指弹吉他 Lofi | `lofi-tape-rig` | 82 / C major | 89.4s | **96.0** | S | 30.0 | 25.0 | 22.5 | 18.5 | -17.71 dBFS / 475.2 Hz / W=0.0297 / 2.77 Hz |
| 13 | `13-orchestra-epic-symphony` | 史诗电影管弦乐团 | `symphony-orchestra` | 86 / A minor | 119.59s | **94.9** | A | 30.0 | 25.0 | 19.9 | 20.0 | -14.92 dBFS / 1016.0 Hz / W=0.5998 / 3.33 Hz |
| 14 | `14-orchestra-nordic-mist` | 北欧迷雾 · 空灵管弦氛围 | `symphony-orchestra` | 68 / D minor | 104.18s | **97.9** | S | 30.0 | 25.0 | 22.9 | 20.0 | -18.64 dBFS / 770.4 Hz / W=0.412 / 2.19 Hz |
| 15 | `15-orchestra-fantasy-overture` | 奇幻冒险交响序曲 | `symphony-orchestra` | 116 / D major | 119.95s | **94.9** | A | 30.0 | 25.0 | 19.9 | 20.0 | -18.85 dBFS / 2033.4 Hz / W=0.5558 / 3.67 Hz |
| 16 | `16-cinema-thriller-pulse` | 悬疑惊悚 · 脉冲弦乐配乐 | `symphony-orchestra` | 124 / C minor | 104.78s | **92.2** | A | 30.0 | 25.0 | 21.7 | 15.5 | -14.28 dBFS / 1109.0 Hz / W=0.0655 / 3.04 Hz |
| 17 | `17-chamber-string-quartet` | 温情室内弦乐四重奏 | `symphony-orchestra` | 76 / G major | 104.64s | **98.8** | S | 30.0 | 25.0 | 23.8 | 20.0 | -18.67 dBFS / 1480.5 Hz / W=0.2894 / 3.5 Hz |
| 18 | `18-scifi-interstellar-organ` | 科幻星际 · 管风琴与铜管 | `symphony-orchestra` | 78 / A minor | 119.47s | **94.7** | A | 30.0 | 25.0 | 21.2 | 18.5 | -16.99 dBFS / 658.7 Hz / W=0.1827 / 3.64 Hz |
| 19 | `19-modern-pop-groove` | 现代流行音乐 · 明快律动 | `pop-rock-band` | 118 / A major | 120.02s | **97.0** | S | 30.0 | 25.0 | 22.0 | 20.0 | -18.36 dBFS / 2489.5 Hz / W=0.2005 / 2.89 Hz |
| 20 | `20-synthpop-vocal-en` | 霓虹合成器流行 · 英文女声 | `pop-rock-band` | 118 / A major | 120.02s | **94.5** | A | 26.0 | 25.0 | 23.5 | 20.0 | -18.4 dBFS / 2549.2 Hz / W=0.083 / 2.67 Hz |
| 21 | `21-guofeng-vocal-zh` | 中文国风抒情 · 温柔女声 | `guofeng-folk-ensemble` | 76 / G major | 120.02s | **94.2** | A | 26.0 | 25.0 | 23.2 | 20.0 | -18.76 dBFS / 1811.1 Hz / W=0.1536 / 2.47 Hz |
| 22 | `22-indie-rock-drive` | 复古独立摇滚 · 公路驾驶 | `pop-rock-band` | 128 / E major | 104.04s | **98.1** | S | 30.0 | 25.0 | 23.1 | 20.0 | -18.19 dBFS / 2564.7 Hz / W=0.0445 / 3.3 Hz |
| 23 | `23-anime-pop-punk` | 热血动漫 OP · 流行朋克 | `pop-rock-band` | 166 / D major | 105.02s | **96.3** | S | 30.0 | 25.0 | 21.3 | 20.0 | -18.71 dBFS / 2718.8 Hz / W=0.0983 / 3.29 Hz |
| 24 | `24-smooth-rnb-night` | 丝滑 R&B · 都市微醺夜曲 | `pop-rock-band` | 84 / F# minor | 119.9s | **98.0** | S | 30.0 | 25.0 | 23.0 | 20.0 | -17.26 dBFS / 1386.1 Hz / W=0.0755 / 3.39 Hz |
| 25 | `25-cafe-jazz-trio` | 爵士咖啡馆 · 经典三重奏 | `jazz-acoustic-salon` | 94 / B♭ major | 89.76s | **98.2** | S | 30.0 | 25.0 | 23.2 | 20.0 | -17.85 dBFS / 1658.4 Hz / W=0.2517 / 2.95 Hz |
| 26 | `26-midnight-cool-jazz` | 午夜雨夜 · 酷爵士氛围 | `jazz-acoustic-salon` | 72 / D minor | 89.23s | **96.7** | S | 30.0 | 25.0 | 21.7 | 20.0 | -17.89 dBFS / 614.8 Hz / W=0.0631 / 1.88 Hz |
| 27 | `27-bossa-nova-sunset` | 海风午后 · 波萨诺瓦 | `jazz-acoustic-salon` | 112 / F major | 90.02s | **96.7** | S | 30.0 | 25.0 | 23.7 | 18.0 | -17.41 dBFS / 1027.3 Hz / W=0.0587 / 4.21 Hz |
| 28 | `28-acoustic-folk-fingerstyle` | 原声民谣 · 钢弦指弹吉他 | `jazz-acoustic-salon` | 98 / G major | 89.11s | **95.2** | S | 30.0 | 25.0 | 21.7 | 18.5 | -17.67 dBFS / 692.3 Hz / W=0.0323 / 2.84 Hz |
| 29 | `29-forest-cabin-ambient-folk` | 森林木屋 · 氛围原声民谣 | `jazz-acoustic-salon` | 80 / D major | 90.0s | **98.6** | S | 30.0 | 25.0 | 23.6 | 20.0 | -18.11 dBFS / 434.3 Hz / W=0.6397 / 2.62 Hz |
| 30 | `30-minimalist-felt-piano` | 极简近场 · 毛毡钢琴独奏 | `jazz-acoustic-salon` | 72 / D major | 89.52s | **97.6** | S | 30.0 | 25.0 | 22.6 | 20.0 | -18.99 dBFS / 478.2 Hz / W=0.2227 / 2.46 Hz |
| 31 | `31-guofeng-classic-ensemble` | 经典国风 · 古筝竹笛合奏 | `guofeng-folk-ensemble` | 80 / D major | 89.76s | **97.6** | S | 30.0 | 25.0 | 24.1 | 18.5 | -18.64 dBFS / 1577.3 Hz / W=0.0244 / 3.31 Hz |
| 32 | `32-guofeng-zen-courtyard` | 烟雨江南 · 禅意箫筝氛围 | `guofeng-folk-ensemble` | 62 / D major | 89.16s | **95.5** | S | 30.0 | 25.0 | 20.5 | 20.0 | -18.7 dBFS / 680.4 Hz / W=0.3206 / 2.36 Hz |
| 33 | `33-japanese-zen-shakuhachi` | 日式和风 · 尺八与三味线 | `guofeng-folk-ensemble` | 74 / A minor | 89.18s | **98.7** | S | 30.0 | 25.0 | 23.7 | 20.0 | -18.15 dBFS / 2322.0 Hz / W=0.3403 / 2.62 Hz |
| 34 | `34-cyberpunk-synthwave` | 赛博朋克 · 霓虹合成器波 | `analog-synth-rig` | 108 / D minor | 119.23s | **95.0** | S | 30.0 | 25.0 | 20.0 | 20.0 | -17.68 dBFS / 1708.7 Hz / W=0.1493 / 4.71 Hz |
| 35 | `35-melodic-deep-house` | 旋律 Deep House · 午夜律动 | `analog-synth-rig` | 122 / C minor | 120.02s | **96.0** | S | 30.0 | 25.0 | 23.0 | 18.0 | -17.04 dBFS / 583.2 Hz / W=0.0516 / 2.6 Hz |
| 36 | `36-space-ambient-drift` | 无重力深空 · 宇宙电子声景 | `analog-synth-rig` | 60 / E minor | 120.02s | **93.8** | A | 30.0 | 25.0 | 20.3 | 18.5 | -17.76 dBFS / 778.3 Hz / W=0.2155 / 4.12 Hz |
| 37 | `37-sfx-cinema-boom-braam` | 好莱坞预告片低音重击 Braam | `sfx-foley-rack` | SFX / SFX | 4.0s | **100.0** | S | 25.0 | 25.0 | 25.0 | 25.0 | -16.2 dBFS / 1110.0 Hz / W=0.5 / 0.0 Hz |
| 38 | `38-sfx-horror-tension-riser` | 悬疑恐怖推进 Riser + 骤停 | `sfx-foley-rack` | SFX / SFX | 4.38s | **93.0** | A | 25.0 | 25.0 | 25.0 | 18.0 | -14.5 dBFS / 218.0 Hz / W=0.5 / 0.0 Hz |
| 39 | `39-sfx-whoosh-transition` | 高速镜头切换风声 Whoosh | `sfx-foley-rack` | SFX / SFX | 2.48s | **100.0** | S | 25.0 | 25.0 | 25.0 | 25.0 | -17.5 dBFS / 2166.0 Hz / W=0.5 / 0.0 Hz |
| 40 | `40-sfx-explosion-blast` | 影视爆破冲击波与碎屑轰鸣 | `sfx-foley-rack` | SFX / SFX | 4.0s | **100.0** | S | 25.0 | 25.0 | 25.0 | 25.0 | -15.6 dBFS / 676.0 Hz / W=0.5 / 0.0 Hz |
| 41 | `41-sfx-cinematic-impact-hit` | 动作大片重击 / 撞击拟音 | `sfx-foley-rack` | SFX / SFX | 2.0s | **100.0** | S | 25.0 | 25.0 | 25.0 | 25.0 | -10.4 dBFS / 87.0 Hz / W=0.5 / 0.0 Hz |
| 42 | `42-sfx-scifi-portal-surge` | 科幻大片能量场 / 飞船引擎启动 | `sfx-foley-rack` | SFX / SFX | 4.48s | **93.0** | A | 25.0 | 25.0 | 25.0 | 18.0 | -17.5 dBFS / 1107.0 Hz / W=0.5 / 0.0 Hz |
| 43 | `43-synthwave-outrun-highway` | 80s Outrun 霓虹公路 Synthwave | `analog-synth-rig` | 116 / A minor | 89.95s | **96.5** | S | 30.0 | 25.0 | 21.5 | 20.0 | -18.51 dBFS / 1139.6 Hz / W=0.1012 / 4.09 Hz |
| 44 | `44-citypop-tokyo-sunset` | 80s 东京夏夜 CityPop · 器乐经典 (v2 萨克斯七段版) | `pop-rock-band` | 112 / F major | 94.32s | **98.4** | S | 30.0 | 25.0 | 23.4 | 20.0 | -19.28 dBFS / 2777.5 Hz / W=0.2094 / 2.77 Hz |
| 45 | `45-retro-groove-funk` | 复古律动 Funk · Slap 贝斯与铜管 | `pop-rock-band` | 106 / E minor | 89.76s | **97.4** | S | 30.0 | 25.0 | 22.4 | 20.0 | -18.77 dBFS / 2722.8 Hz / W=0.0789 / 5.33 Hz |

## 四、双语试听与回归命令

- 交互式试听页：`review/musician_qa.html`（`http://127.0.0.1:8788/review/musician_qa.html`）
- V6.4 默认 CPU ONNX 乐器识别与风格逆向 A/B 闭环试听页：`outputs/experiments/v64_onnx_reverse_qa/review_v64_onnx_reverse.html`
- 一键复现全套 3 层质检：`./tape-deck musician qa --skip-existing`
- 一键复现 Rule 8（14 首内置 CPU 乐器识别与风格逆向基准）：`./tape-deck qa check-reverse`
