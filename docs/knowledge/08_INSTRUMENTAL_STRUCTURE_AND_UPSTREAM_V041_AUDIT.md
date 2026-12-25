# 08 · 纯音乐多段曲式控制实证、五方案消融与 ACE-Music 上游 `v0.4.1` 调研记录

> 沉淀日期：`2026-12-25`（基于本地 `acemusic v0.3.2` 源码审计、144 份历史生成 ABC 乐谱统计、RTX 4070 SUPER 8 组横向消融实验，以及 `ACE-Music/ACE-Music-V1-Flash` 上游 `v0.4.1` 源码比对）。

---

## 一、核心根因：`acemusic/lm/contract.py` 三层契约真相

在 `ACE-Music-V1-Flash`（包括本地 `v0.3.2` 与上游最新 `v0.4.1`）中，纯音乐的 `lyrics` 字段在 **LM（规划 + 写谱 + 25 Hz 语义 Token）** 与 **DiT（声学渲染）** 两条链路中经历完全不同的处理：

1. **LM 侧强制折叠（`acemusic/lm/contract.py:48-76`）**
   - `is_instrumental_lyric()` 逐行检查：只要所有非空行均匹配纯方括号正则 `(?:\[\d{1,2}:\d{2}\]\s*)*(?:\[[^]]+\]\s*)+`，`prepare_user_prompt()` 就会将整个 `# Lyric` 替换为单一字符串 `"[Instrumental]"`。
   - **直接后果**：无论你在纯音乐 `lyrics` 中写了 0 段、4 段还是 10 段（连 ACE-Music 官方自带 `acemusic/data/examples.json` ID 161–200 的 40 首纯音乐样例也不例外），LM 收到的输入字节完全一致；同一种子下，带 6 段纯括号标签与空歌词生成的 Plan、ABC 乐谱哈希与 25 Hz `music_tokens` **100% 相同**。
2. **DiT 侧原样接收（`acemusic/lm/stages.py:680` → `acemusic/lm/conditions.py:124-146`）**
   - `stages.py` 将原始未折叠的 `o["lyrics"]` 交给 DiT，配合 `dit_language() == "zxx"` 进入 `lyrics_encoder`。
   - **直接后果**：同种子下有无纯括号标签，音频波形确实略有差异（DiT 音色/织体与 RoPE 位置偏移），但**不决定曲式段数或小节边界**。
3. **二号陷阱：切忌在纯括号下加 `...` / `-` / `~` 绕过折叠（`acemusic/lm/conditions.py:96-119`）**
   - `dit_language()` 去掉 `[...]` 后只要剩余非空字符，就会在 L111 **拒绝 `"zxx"`** 并回退到 `py3langid.classify()`，把纯音乐标记成口语语种送进 DiT，容易诱发乱飙人声/哼唱，且 LM 仍不会按 6 段切分。已在 Tape Deck `qa_gate.py` Rule 3 中加入硬拦截（`-25` 分）。

---

## 二、144 份历史生成 ABC 乐谱与 8-bit 历史关联实证

对 `outputs/library/versions/` 中全部 144 份真实 ABC 乐谱进行定量统计：

| 歌词形态 | ABC 样本数 | 配方请求段数 | 实际 ABC 段数（均值 / 范围） | 段数完全一致 | `V: Vocal` 有唱词音符 |
| --- | ---: | --- | --- | ---: | ---: |
| 空歌词（`""`） | 28 | 0 | **3.07**（1–8） | — | 0 / 28 |
| 纯括号标签（`tag_only`） | 112 | 4–7（均 4.74） | **2.66**（1–9） | 6 / 112 (5.4%) | 0 / 112 |
| 真实唱词（`vocal`） | 4 | 4（35s 测试） | **2.25**（2–3） | 0 / 4 (0%) | **4 / 4 (100%)** |

- **封闭 6 词表**：全部 144 份乐谱的 393 个段落注释全部来自 6 个固定小写英文词（`% intro` 141、`% verse` 91、`% interlude` 87、`% chorus` 39、`% outro` 30、`% pre-chorus` 5），**0 次**出现 `% bridge`、`% theme a`、`% climax` 或自定义标签。
- **人声模式表现**：有唱词时 LM 能看到标签并 100% 在 `V: Vocal` 写出人声旋律，但仍受总时长对应的小节预算约束，并把标签归一化到上述 6 词表。
- **与早期 8-bit 时长/段落工作（`8bf3b38` / `784a866` / `1511d9c`）的关联**：
  - **有效部分**：放开默认 `30s` 至 `60–120s` 后，实测 `45–95s` 区间 LM 的时长→小节换算精准度高达 `1.02×`；
  - **误判部分**：当时误将纯音乐 6 段纯括号标签当作 LM 曲式控制杆，实测 V4 升级后的 6 段 75s `01-8bit-virtuoso` 实际 ABC 仅 **2–3 段**。已在 `v6.6` 中解绑纯音乐无乐谱的 Rule 2 误报，仅对**人声**或**锁定 ABC `score`** 的作品执行段数/小节-时长硬校验。

---

## 三、RTX 4070 SUPER 控制方案横向消融（推荐方案决策依据）

### 1. ABC 骨架结构消融（武侠 90s × 2 种子 × 3 条件）
- **`C0_baseline`（无 `score`）**：QA `100.0 (S)`，但 LM 仅生成 `2–3` 段，目标 6 段和弦贴合度 `0.39–0.48`（`z = +0.42 / +1.72`）。
- **`C1_chord_only`（仅 `V: Vocal` 和弦 + `V: Ins` 填 `z16` 休止符）**：**不可靠**，`s=4601` 逐小节和弦贴合度跌至 `0.349`（`z = +1.08`）。结论：**不能使用空旋律骨架**。
- **`C2_chord_motif`（`V: Vocal` 和弦 + `V: Ins` 调式旋律动机轮廓 + 原生 6 词表 `%` 注释）**：QA **`98.5 (S)`**、跳过 Stage 2 写谱提速约 **20%**、**6/6 段精确锁定**、`s=4601` 逐小节和弦贴合度跃升至 `0.646`（前 5 段 `0.66–0.72`，**`z = +6.36σ`**）。

### 2. 五种完整方法横向对比（武侠 90s + 8-bit 75s，审阅页 `review/instrumental_structure_review.html`）

| 预设 | 方案 | QA 总分 | 时长 | 耗时 | ABC/规划段数 | 动态起伏 | 边界平滑度 | 平均频谱跳变 | 适用定位 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 武侠 90s | **M0 · 单次基线** | 100.0 (S) | 89.2s | 49.9s | 3 段 | 3.43 dB | 32.8 | 0.413 | 对照组 |
| 武侠 90s | **M1 · 调式动机 ABC 骨架（推荐主力）** | **98.5 (S)** | 84.3s | **38.6s** | **6 段** | **4.73 dB** | **72.3** | **0.232** | **默认主力**：最快、无缝、6 段锁定、可在卷帘微调 |
| 武侠 90s | **M2 · 独立分段生成 + 等功率拼接** | 100.0 (S) | 89.5s | 59.9s | 6 段 | 1.92 dB | 51.4 | 0.259 | 强隔离配器，但原声跨段混响/音色有切缝感 |
| 武侠 90s | **M3 · 共享 ABC 切片 + 独立分段** | 100.0 (S) | 89.5s | 58.2s | 6 段 | 3.73 dB | 32.0 | 0.460 | **不推荐**：短切片加剧段首尾落差 |
| 武侠 90s | **M4 · `abc_prefix` 乐谱前缀重做** | 98.5 (S) | 84.9s | 42.5s | 5 段 | 3.65 dB | 45.5 | 0.371 | 局部保留前 N 段、换种子续写后半曲 |
| 8-bit 75s | **M0 · 单次基线** | 98.5 (S) | 69.9s | 46.1s | 2 段 | 4.45 dB | 83.9 | 0.128 | 对照组 |
| 8-bit 75s | **M1 · 调式动机 ABC 骨架（推荐主力）** | **98.5 (S)** | 69.7s | **30.6s** | **6 段** | **16.96 dB** | **78.2** | **0.123** | **默认主力**：快 34%、6 段锁死、零切缝 |
| 8-bit 75s | **M2 · 独立分段生成 + 等功率拼接** | 100.0 (S) | 74.5s | 61.6s | 6 段 | 3.36 dB | **73.4** | **0.142** | 合成器/芯片音色下可行（耗时约 2×） |

### 3. Tape Deck 采用的推荐方案（已落地）
- **主力方案（M1 + M4）**：
  - 后端 [src/tape_deck/abc_skeleton.py](../../src/tape_deck/abc_skeleton.py) 按 17 种标准/非标调式、3/4·4/4·6/8 拍号与角色权重生成 `C2_chord_motif` ABC 骨架；
  - 桌面端在 `Timeline` / `Inspector` 提供一键「生成曲式乐谱骨架」与单步 `Ctrl+Z` 解锁，CLI 提供 `./tape-deck musician skeleton` 与 `./tape-deck musician gen --skeleton`；
  - `RetakeDialog` 升级波形 + ABC 段落边界吸附 + 切点试听 + `abc_prefix` 乐谱前缀续写；
  - 纯音乐未锁乐谱时，前端如实隐藏假 `≈Xs` 与 `"6 段"` 摘要，并在作品详情直接展示 `score_abc` 解析出的真实段链。
- **保留实验模块（M2）**：[src/tape_deck/segmented.py](../../src/tape_deck/segmented.py) 保留为独立后端模块供特殊强配器隔离或芯片分段场景调用，不作为原声默认路线。

---

## 四、ACE-Music 上游 `v0.4.1`（2026-12-25）核查与 V7.0 升级实测落地

核查 [`ACE-Music/ACE-Music-V1-Flash`](https://github.com/ACE-Music/ACE-Music-V1-Flash)（`v0.4.1`，发布于 `2026-12-25T05:34:41Z`；Tape Deck V7.0 已完成全套升级接入）：

1. **`lm/contract.py` 未改变**：上游 `v0.4.1` 的 `is_instrumental_lyric()` 与 `prepare_user_prompt()` 与 `v0.3.2` 完全一致，未开放纯音乐纯括号标签给 LM（属于模型训练期契约，无相关修改 PR/Issue）。因此 Tape Deck 的 M1 调式动机 ABC 骨架 + Rule 9 门禁继续作为纯音乐多段结构的主力保障。
2. **V7.0 已全量接入并经 RTX 4070 SUPER 实测验收的 `v0.4.1` 与配套能力（详见 [`docs/QA_REPORT.md`](../QA_REPORT.md) 轴 13–14）**：
   - **原生中间段落替换 / 插入 / 裁剪**（`acemusic/section.py`，`POST /api/sessions/{id}/retake`）：实测替换 `[20s, 30s]` 耗时 `7.3s`，接缝外 `pre_corr = 1.0000` / `suf_corr = 1.0000` 样本级无损；插入 `+8s @ 24s` 耗时 `7.4s`（精确 `Δ = +8.00s`）；裁剪 `[20s, 30s]` 耗时 `4.8s`（精确 `Δ = -10.00s`）。
   - **带 `score` 时严格保留拍号/速度/调性**（PR `#291` / Issue `#287`）：实测 `3/4` 华尔兹 ABC `M:3/4` 完整保留（`plan_timesignature = "3"`），与 OGG Vorbis 输出和 `hissyfilter`（`0..1`）联动正常。
   - **变奏重渲（Rerender）与上传外部音频编码（Audio Encoder）**：`strength=0.35 / 0.95` 均达 QA `96.0 (S)`；外部 `59.0s` 8-bit MP3 经 `/encode` 成功编码 `1475` 帧（`59.00s`）并完成 `[10s, 18s]` 原生替换。
   - **HTDemucs 4 轨 / 6 轨分轨混音台（`audio.cpp` `htdemucs-6s`）与纯 `ffmpeg` 轻量 MP4 导出**：`62.6s` 分离 6 轨 WAV 并完成去鼓混音导出；`waveform` / `spectrum` / `black` 720p MP4 导出仅 `2.0–5.9s`、零额外 ML 模型依赖。

---

## 五、V7.1 实听复盘与上游共识（ACE-Music / YuE2 / YuE2-Studio）

经过真实听感对比与对 `ACE-Music/ACE-Music-V1-Flash`（`docs/PROMPTING.md`、Issue `#40` / `#38` / `#302`）、`multimodal-art-projection/YuE`（`skills/yue2-music/instrumental/SKILL.md`、Issue `#172` / `#208` / `#258`）及 `timoncool/YuE2-Studio`（`crates/music-server/src/score/instrumental.rs`）的源码与 Issue 核对，我们进一步收敛了纯音乐创作路线：

1. **放弃“强行 6 段规则 ABC 骨架”作为主力推荐**：
   - 程序拼出的 6 段动机骨架虽能把段数锁成 `6/6` 且客观分达 `98.5`，但会跳过 LM 最擅长的自然作曲阶段，听感僵硬；且长外置 ABC 容易触发 ACE-Music Issue `#40` 指出的跟谱漂移上限。
   - 现有 `abc_skeleton.py` 降级为检查器高级设置中的「和弦/节拍草稿谱（实验）」，不再在时间轴主横幅推销。
2. **新主力路线 =「自然阶段编排走向编译」+「模型自然写谱 / `Vocal → Ins` 转纯音乐」+「v0.4.1 原生局部替换/插入/裁剪」**：
   - **自然阶段编排走向（`musician.py`）**：用户在时间轴拖入各阶段的乐器、情绪与自定义提示词，编译为 LM 100% 完整读取的自然英文/中文编排演进句（开场引入 → 展开推进 → 高潮叠加 → 尾声收束）并在时间轴横幅实时预览，既能定制各阶段配器发展，又保留模型自由乐感（RTX 4070 SUPER 实测 75s 武侠 `43.11s`，Rule 6 **97.6 S**）。
   - **`Vocal → Ins` 一键转纯音乐（`src/tape_deck/score_transfer.py` + `ScoreDialog` + `./tape-deck score to-instrumental`）**：先由模型自然写出主旋律与和弦，再把 `V: Vocal` 旋律音符无损移至 `V: Ins`（保留和弦与非重叠间奏、清空唱词与人声描述），送回 `--score` 渲染纯音乐（RTX 4070 SUPER 实测搬运 58 音符 / 保留 21 和弦，渲染 `59.12s` 零漂移，Rule 6 **96.2 S**；并按 YuE2 `#208` 诚实提示若偶发轻哼可换种子重试）。

---

## 六、V7.2 生产落地与 RTX 4070 SUPER 实测验收（Score-Only 极速转谱 + 60 预设 / 37 案例）

在 V7.1 路线共识基础上，V7.2 完成了双路线纯器乐生产化、Score-Only 极速写谱管线、6 套高燃国风与游戏循环预设、10 首 320 kbps 案例归档，以及原生 4 主题同步多轨时间轴 + 实时 100 分 QA 评分卡的闭环验证：

1. **两条经过实证的纯器乐曲式路线（`form_method`）**：
   - **方法① `organic-arc`（默认）+ 游戏循环模式（`loop_mode=True`，默认 `loop_penalty=1.05`）**：将时间轴各阶段配器演进编译为自然 `arrangement_arc` 注入 `caption`，兼顾自由乐感与游戏 BGM 无缝循环；新增第 9 套曲式蓝图 `game-earworm-loop`（40–60s，4 段 `Hook A1 → Hook A2 → Turnaround B → Loop Return`）。
   - **方法② `vocal-score-transfer`（6 段双副歌保证）**：直接调用 `acemusic v0.4.1` 原生 **Score-Only** 接口（`compose_score_only(music=False, abc=True)`）配合 4 套内置 6 段 `DRAFT_LYRICS_TEMPLATES`（`guofeng-battle-6` / `guofeng-wuxia-6` / `synthpop-modern-6` / `epic-adventure-6`）只写乐谱不渲染人声音频，再经确定性 `transfer_vocal_to_ins()` 搬运主旋律至 `V: Ins` 并单次渲染纯器乐；可选 `keep_vocal_reference=True`（CLI `--keep-vocal-ref`）保留同时间戳人声参考以便 A/B 对比。
2. **RTX 4070 SUPER 端到端 Score-Only 实测数据（`acemusic v0.4.1`）**：
   - **Step 1 `compose_score_only(music=False, abc=True)`**：耗时 **`11.45s`**（较渲染完整人声音频提速约 **5×**），产出完整 6 段 ABC（`intro / verse / chorus / verse / chorus / outro`，`1402` 字符，`136 BPM / D minor / 90s`）。
   - **Step 2 `transfer_vocal_to_ins()`**：耗时 **`4.12 ms`**，无损搬运 **`169` 个主旋律音符**至 `V: Ins`，保留 **`50` 处和弦**，`trimmed=0 / dropped=0 / post_has_vocal=False`。
   - **Step 3 单次纯器乐渲染**：耗时 **`44.15s`**（输出 `89.04s` 成品，全链路总耗时 **`55.60s`**）。
   - **Step 4 `evaluate_track_record_qa()`（纯 CPU）**：耗时 **`825.7 ms`**，综合得分 **`99.0 / 100 (S)`**（`plan_adherence=30.0` / `audio_fidelity=25.0` / `semantic_alignment=24.0` / `acoustic_profile=20.0`，`issues=[]`；RMS `-18.84 dBFS`、Crest `16.22 dB`、零削波、音阶聚焦 `63.8%`）。
3. **预设库与离线 320 kbps 案例库扩充 + 实时 QA 可视化**：
   - 预设库由 `54 → 60`（54 音乐 + 6 影视 SFX）：新增 6 套高燃国风与游戏循环预设（`55-guofeng-battle-epic` **98.7 S**、`56-guofeng-battle-anthem` **99.7 S**、`57-guofeng-changan-loop` **96.5 S**、`58-guofeng-wuxia-action-loop` **96.9 S**、`59-guofeng-boss-demon-loop` **99.7 S**、`60-symphonic-rock-boss-loop` **97.3 S**），6/6 全员 S 级，均分 **98.13 (S)**。
   - 离线音频案例库由 `27 → 37` 首实测音频（总计 43 条目录项）：新增 10 首 V7.2 案例（`55`–`64`，含上述 6 首新预设 + CityPop/8-bit/武侠/Synthwave 4 首 6 段示范），全部保留原始 **320 kbps MP3** 无损归档，附 SHA-256、`ffprobe` 时长、`score_abc`、`stage_markers` 与预计算 4 维 QA（10 首均分 **97.49 S**）。
   - 桌面端上线原生 4 主题同步多轨时间轴 `TrackTimelineView`（波形拖动 + 轨 A 实际 ABC 段落/小节/和弦 + 轨 B 计划阶段 + 循环/A-B 切换 + Rule 10 实时 100 分 QA 评分卡及 `track.evaluateQa` RPC），Light / Dark / System / SlassGear 4 主题 WCAG AA 对比度全数通过。
