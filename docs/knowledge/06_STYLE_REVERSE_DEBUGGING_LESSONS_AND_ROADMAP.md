# 06 · 风格逆向调试实战经验、避坑清单与后续演进参考

> 本文档沉淀 **SG-03 Tape Deck** 在 V6 / V6.1 阶段基于真实音频（6 首《铲子骑士》OST + Synthwave / CityPop v1→v2 / Funk 闭环实测）迭代风格逆向引擎时踩过的所有核心坑、根因剖析、量化验证数据与工程铁律，作为后续曲风逆向、编曲多样性与交互演进的长期知识资产。

---

## 一、MIR 声学剖析与流派分类的 5 个实战踩坑与铁律

### 1. 字面子串误匹配（`"nes"` 误命中 `"japanese"`）
- **现象**：`44-citypop-tokyo-sunset` 英文描述含 `Japanese CityPop`，被早期芯片检测中的 `"nes" in text` 误判为红白机 8-bit 芯片预设。
- **修复**：改为正则词边界 `re.search(r"\bnes\b", text)`，并优先依据预设结构化字段 `ensemble_id == "nes-2a03-chip"` 与 `category == "game-retro"` 判定。
- **铁律**：所有流派、年代、芯片、乐器关键词匹配均禁止使用无边界短子串（如 `nes`、`pop`、`rap`、`dub`、`sfx`），必须使用词边界或结构化标签。

### 2. 快节奏切分芯片音乐的 BPM 次谐波折叠（152 BPM → 101 / 76 BPM）
- **现象**：《铲子骑士》快节奏 VRC6 芯片音轨（真实 `152 BPM`）被固定居中于 `120 BPM` 的高斯速度先验拉低到 `2/3`（101 BPM）或 `1/2`（76 BPM）；反之 `70 BPM` 的八分音符抒情曲又容易被误翻倍到 `140 BPM`。
- **修复**：在 `_estimate_bpm_and_onsets()` 中结合 `onset_density_hz` 与干声芯片特征动态调整速度先验与倍频候选加权，并锁定单元测试回归（`test_fast_152bpm_dry_vrc6_chiptune_no_subharmonic_fold` 与 `test_70bpm_eighth_subdivisions_no_doubling_and_ambient_pad_detection`）。
- **铁律**：BPM 估计必须同时验证「快节奏切分防降半/2/3 折」与「慢速细碎音符防倍频」两个方向，不能单边调参。

### 3. 干声 Tight-Pocket Funk 误触发 8-bit 芯片规则
- **现象**：`45-retro-groove-funk` 的录音室干声紧致律动测得 `stereo_width = 0.076`、`low_band_ratio = 0.70`、`crest_factor = 18.65 dB`、`onset_density = 5.33 Hz`，误落入早期宽泛的 `width < 0.14` 芯片判定。
- **修复**：将纯单声道芯片（`width < 0.015`）与干声紧致真实乐器区分开，非单声道芯片判定收紧至 `width < 0.05 and low_band_ratio < 0.65`，同时为高瞬态、高起音密度的紧致律动增加 Funk 加权。
- **铁律**：「声场干（窄立体声）」不等于「8-bit 芯片」；干声真鼓与 Slap 贝斯通常伴随显著低频占比（`low >= 0.65`）与高波峰因数（`crest >= 17.5 dB`）。

### 4. 关系大小调与拓展七和弦（maj7 / min7）导致 CityPop 漂移至 Synthwave
- **现象**：CityPop 大量使用 `Fmaj7 / Dm7 / Gm7 / C9` 等爵士七和弦，`F major` 与其关系小调 `D minor` 在 12 音高 Chroma 上共用全部 7 个音，导致 Krumhansl-Schmuckler 模板偶发将大调 CityPop 判为关系小调 `D minor`。早期版本对大小调不一致施加 `-14` 分断崖惩罚，直接将 CityPop 压低并误匹配为小调 `43-synthwave-outrun-highway`。
- **修复**：
  1. 按 `key_confidence` 柔化调性打分，消除关系大小调的断崖扣分；
  2. 引入频谱结构与空间光泽区分：**CityPop**（中频通透 `mid >= 0.45`、低频克制 `low <= 0.54`、宽光泽声场 `width >= 0.18`） vs **Synthwave**（低频脉冲厚重 `low >= 0.58`）。
- **结果**：Synthwave / CityPop / Funk 3/3 真值流派 Top-1 精准命中（`88% / 92–97% / 89%`），且对 8-bit 与交响零回归。

### 5. 无鼓抒情曲未写显式 `drumless` 导致模型自动补鼓
- **现象**：《铲子骑士》村庄/篝火无鼓抒情曲在逆向生成时，尽管提示词未提鼓组，模型仍会按常见编曲先验自动加入底鼓与军鼓。
- **修复**：当 `rhythm == "ambient"` 且无鼓特征成立时，逆向提示词显式注入 `drumless, no drums, no percussion`（中文同步写明「无鼓组、无打击乐」）。
- **铁律**：ACE-Music-V1-Flash 对显式负向约束敏感度远高于「省略不写」；任何需要彻底抑制的元素（无鼓、无旋律 SFX）都必须显式否定。

---

## 二、攻克「缺少变化 & 乐器单一」的 4 个核心发现（CityPop v1 → v2）

用户在审阅初版 CityPop 逆向试听页时敏锐指出两个真实听感短板：**① 段落缺少起伏变化（陷入平铺循环）；② 乐器多样性丢失（铜管、弦乐、萨克斯等层次没还原出来）**。结合 `acemusic/lm/contract.py` 源码级核验，真正驱动 v2 跃迁（主段 10s RMS 动态幅值 `1.04 dB → 3.20 dB`、Rule 6 `100.0 (S)`、音频还原度 `78.7 → 92.0 (A)`）的并不是「LM 解析纯音乐 7 段括号标签」，而是以下 4 项机制的合力：

> **重要纠偏（ACE-Music-V1-Flash 三层结构真相）**：在 `acemusic/lm/contract.py`（L48–76）中，纯音乐仅含 `[Intro]/[Verse]/[Chorus]/[Bridge]` 等括号标签（无实词歌词）时，LM 会将整块 `# Lyric` 折叠为 `[Instrumental]`，**不会**按 7 段标签切分宏观结构；这些括号标签仅以 `dit_language == "zxx"` 送入 DiT 充当声学音色/织体参考（切忌在标签下填 `...` 占位符，会破坏 `zxx` 并诱发假唱）。真正控制结构的三条杠杆是：**① 人声模式实词歌词**、**② `caption` 动态弧线减法描述 + `plan_caption`**、**③ 显式 ABC `score` 注入（绕过 LM Stage 2）**。

| 根因 | v1 旧实现缺陷 | v2 修复方案（经源码校准） | 实际效果 |
| --- | --- | --- | --- |
| **1. 乐器截断** | `style_reverse.py` 对每声部硬切片 `[:1]` 且完全丢弃 `texture`，多乐器阵容被砍成 3 件套 | 移除 `[:1]`，`_extract_preset_instruments()` 完整保留 5 声道多乐器（CityPop 保留全部 9 种），Layer 2 多模态同步输出结构化 `instruments[]` | 逆向完整保留 DX7 / 铜管 / 中音萨克斯 / 合唱吉他 / 80s 弦乐 / Slap 贝斯 / 鼓组 / 拍手铃鼓 |
| **2. `caption` 减法动态弧线缺失** | 预设与逆向提示词缺少「收住」和「换主角」的动态弧线描述，LM 容易平铺满编 | 在 **`caption`（`dynamic_arc`）** 中显式写入减法编排与对比桥段（稀疏主歌 → 满编副歌 → 抽鼓萨克斯独奏桥段 → 回归高潮），并确保自定义阶段提示同步汇入 `caption` 供 LM 读取 | LM 主动规划出清晰的萨克斯独奏与吉他 breakdown，逆向克隆主体 10s RMS 动态幅值从 `1.04 dB` 跃升至 **`3.20 dB`（3.08×）**，`envelope_cv = 0.769` |
| **3. 无 ABC 骨架 & 低重复惩罚** | 逆向纯器乐默认 `abc=False` 且未拉高 `loop_penalty`，缺少宏观旋律骨架与防复读约束 | 音乐逆向默认开启 **`abc=True`** 并将 **`loop_penalty` 提升至 `1.28–1.32`**（需要硬锁曲式时可进一步显式传入 ABC `score` 绕过 LM Stage 2） | Master 与 Clone 均生成完整 ABC 乐谱（1640 / 1383 字符），旋律推进明显丰富、跳出 4 小节循环 |
| **4. 缺少 DiT 侧织体提示** | 逆向克隆调用生成时 `lyrics=""`，DiT 缺少按声学段落区分的织体软提示 | `_build_suggested_sections()` 输出纯括号 `suggested_lyrics` 作为 **DiT `zxx` 声学织体参考**（不塞 `...` 占位符，不强行按假段数截断纯音乐时长），与 `caption` 减法弧线协同生效 | 音色层次更通透；逆向克隆 Rule 6 达 **`100.0 (S)`**，音频还原度 `78.7 (C)` → **`92.0 (A)`（+13.3 分）**，回测清晰 Top-1 CityPop `90%` |

---

## 三、工程与质检流程教训

1. **Showcase 资产路径与 SHA-256 强绑定**：`examples/showcase/catalog.json` 中每个音频条目的 `audio.path` 必须同步为 `/assets/music/<sha256>.mp3`，否则 `parse_library_index()` 会拒绝加载，导致桌面端案例库为空。修改任意 showcase 音频后必须第一时间执行 `./tape-deck qa check-static`。
2. **Rule 7 强制闭环**：任何能力新增或算法调优（含逆向特征权重、提示词编译、新预设），都必须完成 **客观 100 分打分 → 记录到 [`docs/QA_REPORT.md`](../QA_REPORT.md) → 补齐自动化单元测试**，避免「体感变好但暗藏回归」。
3. **GPU 托管服务零残留**：所有批处理/实验脚本必须将 `mgr.ensure_ready(auto_start=True, managed=True)` 包裹在 `try ... finally: mgr.cleanup_owned_service()` 中，确保异常退出也不占显存。
4. **并行任务防写冲突**：不要在 GPU 脚本正在回写 `catalog.json` 的同一时间窗口并发启动 Playwright E2E，读写应串行分阶段执行。

---

## 四、后续风格逆向产品化与交互演进要点（设计基线）

下一阶段将围绕「**让风格逆向像原生创作方式一样自然融入系统，并自带可控变化（Variation）**」推进：
1. **一等入口融合（Simple + Pro + 作品库）**：任意拖放音频、作品库历史曲目一键「以此曲为风格参考」、案例库支持「参考此曲风并变体」。
2. **「还原度 ↔ 创意变体」显式可控**：在 `StyleReverseCard` 与载入流中提供 **忠实还原 / 风格融合 / 结构变体（换主角 Solo / 换调式情绪 / 换编曲弧线）** 快捷开关，解决「纯还原太像、乱改又跑偏」的二难问题。
3. **声部与段落可勾选定制**：用户可在载入前直接在逆向卡片上勾选/取消单个识别乐器（例如保留 Slap 贝斯 + DX7，去掉铜管换成小提琴）或切换曲式蓝图（紧凑 60s / 七段 Solo 95s / 完整双副歌 120s），无缝落入 Simple 与 Pro 模块化积木槽。
4. **原生参考音频工作流闭环**：将 **Style Reverse（风格与曲式反推）+ SheetSage2（旋律扒谱 Cover）+ Native Retake（局部续写重做）** 串成「参考导入 → 变体生成 A/B → 局部精修」的一体化创作链路。
