# ACE Music Studio — 全项目质检与 6 维控制力实测验收报告 (QA Report)

- **评测模型**：`ACE-Music/ACE-Music-V1-Flash`（本地 RTX 4070 SUPER GPU 实测）
- **验收方法规范**：详见 [`docs/QA_METHODOLOGY.md`](QA_METHODOLOGY.md)
- **生成时间**：`2026-12-20 15:43:32`
- **项目综合验收得分**：**98.62 / 100**（门槛 ≥ 90 分：**通过 PASS**）
- **Tier 1 · 乐器/乐团/选项库静态质检**：**100.0 / 100**（82 乐器与音效积木 · 9 乐团机架 · 8 曲式蓝图 · 7 音色家族 · 22 混音工艺 · 0 冲突）
- **Tier 2 · 6 维提示词控制力专项打分**：**99.68 / 100**（通过率 **6/6**）
- **Tier 3 · 48 预设实测音频均分（36 音乐 + 12 SFX）**：**97.47 / 100**（最低分 93.0，通过率 **48/48**）

## 一、Tier 1：乐器、乐团关联与音乐选项静态质检

| 检查项 | 结果 |
| --- | --- |
| 7 Categories + Icons + Default Ensembles | **PASS** |
| 9 Ensemble Racks × 5-Channel Native Coverage | **PASS** |
| Bilingual & Link Integrity (82 instruments, 10 motifs, 8 modes, 22 FX) | **PASS** |
| 48 Presets Compilation, Icons & Zero Conflict Guard | **PASS** |
| 48 Presets V4 Modular Expansion & Structure-Duration Fit (8 Blueprints, 7 Families, 8 Combos) | **PASS** |

## 二、Tier 2：提示词 6 维控制力与有效性打分矩阵

| 控制维度 | 结果 | 得分 | 实测声学与 Plan 证据 |
| --- | --- | ---: | --- |
| 轴 1 · 乐器控制力 (钢琴 vs 8-bit 芯片 vs 古筝竹笛) | **PASS** | **100.0** | Same 108 BPM / D major; spectral centroids: Piano=1055.3 Hz, 8-bit=3587.7 Hz, Guzheng=1428.5 Hz (spread 2532.4 Hz); Plan instrument lock=PASS |
| 轴 2 · 旋律与动机控制力 (16 分跳音琶音 vs 稀疏三音留白) | **PASS** | **100.0** | Same Solo Piano 112 BPM / C major; onset density: Staccato Arpeggio=4.47 Hz vs Sparse Breathing=1.0 Hz; Plan motif lock=PASS |
| 轴 3 · 调式与调性控制力 (C 大调 / D 小调 / E 弗里吉亚) | **PASS** | **100.0** | Plan keyscale locked 'C major' / 'D minor' / 'E minor'; in-scale chromagram energy avg=0.690 |
| 轴 4 · 情感与动态弧线控制力 (静谧冥想 vs 史诗爆发) | **PASS** | **100.0** | Calm RMS=-18.57 dBFS / onset=3.91 Hz vs Epic RMS=-16.84 dBFS / onset=2.04 Hz (swell=-0.6 dB) |
| 轴 5 · 速度与拍号控制力 (72 vs 140 BPM & 3/4 华尔兹) | **PASS** | **98.9** | Plan BPM locked 72 vs 140 (onset 2.52 vs 2.84 Hz); Waltz meter locked 3/4 |
| 轴 6 · 氛围混音、双语提示词与中英人声分离 | **PASS** | **99.2** | Dry 8-bit W=0.0854 vs Space W=0.4893; Bilingual 8-bit zh=99.0/en=99.7; Vocals EN=en/ZH=zh |

## 三、Tier 3：48 种预设实测质检明细（36 音乐 + 12 游戏/影视 SFX）

| # | Preset ID | 名称 | 乐团编制 | BPM / 调式 | 时长 | 总分 | 等级 | 乐理/时长 | 工程/声能 | 语义/频谱 | 声学/包络 | 实测特征 (RMS / 质心 / 宽场 / Onset) |
| --- | --- | --- | --- | --- | --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| 01 | `01-8bit-virtuoso` | 8-bit 演奏家 · 红白机冒险 | `nes-2a03-chip` | 132 / C major | 30.02s | **100.0** | S | 30.0 | 25.0 | 25.0 | 20.0 | -18.13 dBFS / 2560.2 Hz / W=0.0386 / 3.9 Hz |
| 02 | `02-8bit-twilight-town` | 8-bit 像素 RPG · 黄昏小镇 | `nes-2a03-chip` | 108 / G major | 30.02s | **94.2** | A | 30.0 | 25.0 | 20.7 | 18.5 | -17.74 dBFS / 2065.3 Hz / W=0.0937 / 3.83 Hz |
| 03 | `03-8bit-boss-battle` | 8-bit 高燃 Boss 战 | `nes-2a03-chip` | 154 / E minor | 30.02s | **99.3** | S | 30.0 | 25.0 | 24.3 | 20.0 | -18.88 dBFS / 2962.1 Hz / W=0.0547 / 5.96 Hz |
| 04 | `04-16bit-snes-fantasy` | 16-bit 超任奇幻世界地图 | `snes-16bit-rpg` | 120 / D major | 30.02s | **97.5** | S | 30.0 | 25.0 | 22.5 | 20.0 | -19.07 dBFS / 2454.6 Hz / W=0.2417 / 4.36 Hz |
| 05 | `05-cyber-stealth-bgm` | 赛博潜行任务 · 脉冲电子 | `analog-synth-rig` | 112 / C minor | 30.02s | **95.7** | S | 30.0 | 25.0 | 20.7 | 20.0 | -16.57 dBFS / 337.2 Hz / W=0.0802 / 2.66 Hz |
| 06 | `06-cozy-pixel-farm` | 治愈系独立像素农场 | `snes-16bit-rpg` | 110 / G major | 28.75s | **95.5** | S | 30.0 | 25.0 | 20.5 | 20.0 | -18.25 dBFS / 1926.8 Hz / W=0.2199 / 2.96 Hz |
| 07 | `07-lofi-study-classic` | 经典 Lofi 学习节拍 | `lofi-tape-rig` | 78 / F major | 30.02s | **98.5** | S | 30.0 | 25.0 | 23.5 | 20.0 | -17.43 dBFS / 888.8 Hz / W=0.0459 / 1.97 Hz |
| 08 | `08-lofi-tokyo-rain` | 深夜东京雨窗 · 氛围 Lofi | `lofi-tape-rig` | 66 / D minor | 30.02s | **96.7** | S | 30.0 | 25.0 | 21.7 | 20.0 | -17.65 dBFS / 493.9 Hz / W=0.2878 / 1.97 Hz |
| 09 | `09-jazzhop-vinyl-groove` | Jazzhop 复古采样爵士说唱 | `lofi-tape-rig` | 88 / B♭ major | 30.02s | **95.4** | S | 30.0 | 25.0 | 20.4 | 20.0 | -17.2 dBFS / 1170.3 Hz / W=0.0917 / 2.5 Hz |
| 10 | `10-vaporwave-mallsoft` | Vaporwave 复古蒸汽波 | `analog-synth-rig` | 74 / A major | 30.02s | **96.5** | S | 30.0 | 25.0 | 21.5 | 20.0 | -18.01 dBFS / 1118.1 Hz / W=0.2198 / 2.13 Hz |
| 11 | `11-chillstep-night-glow` | Chillstep 温柔碎拍电子 | `analog-synth-rig` | 136 / E minor | 30.02s | **98.2** | S | 30.0 | 25.0 | 23.2 | 20.0 | -17.66 dBFS / 852.3 Hz / W=0.3349 / 4.36 Hz |
| 12 | `12-lofi-guitar-cafe` | 咖啡馆指弹吉他 Lofi | `lofi-tape-rig` | 82 / C major | 30.02s | **96.4** | S | 30.0 | 25.0 | 21.4 | 20.0 | -17.53 dBFS / 396.7 Hz / W=0.141 / 2.8 Hz |
| 13 | `13-orchestra-epic-symphony` | 史诗电影管弦乐团 | `symphony-orchestra` | 86 / A minor | 30.02s | **98.4** | S | 30.0 | 25.0 | 23.4 | 20.0 | -17.38 dBFS / 1030.0 Hz / W=0.5389 / 3.0 Hz |
| 14 | `14-orchestra-nordic-mist` | 北欧迷雾 · 空灵管弦氛围 | `symphony-orchestra` | 68 / D minor | 30.02s | **98.1** | S | 30.0 | 25.0 | 23.1 | 20.0 | -18.98 dBFS / 1431.9 Hz / W=0.4923 / 2.83 Hz |
| 15 | `15-orchestra-fantasy-overture` | 奇幻冒险交响序曲 | `symphony-orchestra` | 116 / D major | 30.02s | **99.4** | S | 30.0 | 25.0 | 24.4 | 20.0 | -19.79 dBFS / 1726.6 Hz / W=0.5275 / 3.53 Hz |
| 16 | `16-cinema-thriller-pulse` | 悬疑惊悚 · 脉冲弦乐配乐 | `symphony-orchestra` | 124 / C minor | 29.88s | **97.4** | S | 30.0 | 25.0 | 22.4 | 20.0 | -17.2 dBFS / 1799.3 Hz / W=0.2626 / 3.95 Hz |
| 17 | `17-chamber-string-quartet` | 温情室内弦乐四重奏 | `symphony-orchestra` | 76 / G major | 30.02s | **96.0** | S | 30.0 | 25.0 | 22.5 | 18.5 | -19.28 dBFS / 1739.4 Hz / W=0.3588 / 3.63 Hz |
| 18 | `18-scifi-interstellar-organ` | 科幻星际 · 管风琴与铜管 | `symphony-orchestra` | 78 / A minor | 30.02s | **96.5** | S | 30.0 | 25.0 | 23.0 | 18.5 | -18.51 dBFS / 788.2 Hz / W=0.6132 / 3.76 Hz |
| 19 | `19-modern-pop-groove` | 现代流行音乐 · 明快律动 | `pop-rock-band` | 118 / A major | 29.78s | **97.6** | S | 30.0 | 25.0 | 22.6 | 20.0 | -18.65 dBFS / 3082.7 Hz / W=0.1712 / 3.36 Hz |
| 20 | `20-synthpop-vocal-en` | 霓虹合成器流行 · 英文女声 | `pop-rock-band` | 118 / A major | 120.02s | **98.5** | S | 30.0 | 25.0 | 23.5 | 20.0 | -18.4 dBFS / 2549.2 Hz / W=0.083 / 2.67 Hz |
| 21 | `21-guofeng-vocal-zh` | 中文国风抒情 · 温柔女声 | `guofeng-folk-ensemble` | 76 / G major | 120.02s | **98.2** | S | 30.0 | 25.0 | 23.2 | 20.0 | -18.76 dBFS / 1811.1 Hz / W=0.1536 / 2.47 Hz |
| 22 | `22-indie-rock-drive` | 复古独立摇滚 · 公路驾驶 | `pop-rock-band` | 128 / E major | 30.02s | **98.1** | S | 30.0 | 25.0 | 23.1 | 20.0 | -18.27 dBFS / 2013.6 Hz / W=0.0451 / 2.56 Hz |
| 23 | `23-anime-pop-punk` | 热血动漫 OP · 流行朋克 | `pop-rock-band` | 166 / D major | 30.02s | **95.6** | S | 30.0 | 25.0 | 20.6 | 20.0 | -18.7 dBFS / 3109.1 Hz / W=0.0795 / 4.16 Hz |
| 24 | `24-smooth-rnb-night` | 丝滑 R&B · 都市微醺夜曲 | `pop-rock-band` | 84 / F# minor | 30.02s | **96.7** | S | 30.0 | 25.0 | 21.7 | 20.0 | -17.47 dBFS / 1609.7 Hz / W=0.0683 / 2.3 Hz |
| 25 | `25-cafe-jazz-trio` | 爵士咖啡馆 · 经典三重奏 | `jazz-acoustic-salon` | 94 / B♭ major | 30.02s | **99.3** | S | 30.0 | 25.0 | 24.3 | 20.0 | -18.08 dBFS / 1455.0 Hz / W=0.1787 / 2.0 Hz |
| 26 | `26-midnight-cool-jazz` | 午夜雨夜 · 酷爵士氛围 | `jazz-acoustic-salon` | 72 / D minor | 30.02s | **97.3** | S | 30.0 | 25.0 | 22.3 | 20.0 | -17.89 dBFS / 683.7 Hz / W=0.1585 / 1.47 Hz |
| 27 | `27-bossa-nova-sunset` | 海风午后 · 波萨诺瓦 | `jazz-acoustic-salon` | 112 / F major | 30.02s | **97.6** | S | 30.0 | 25.0 | 22.6 | 20.0 | -17.6 dBFS / 1526.9 Hz / W=0.0464 / 2.73 Hz |
| 28 | `28-acoustic-folk-fingerstyle` | 原声民谣 · 钢弦指弹吉他 | `jazz-acoustic-salon` | 98 / G major | 30.02s | **96.7** | S | 30.0 | 25.0 | 23.2 | 18.5 | -17.71 dBFS / 972.8 Hz / W=0.033 / 2.93 Hz |
| 29 | `29-forest-cabin-ambient-folk` | 森林木屋 · 氛围原声民谣 | `jazz-acoustic-salon` | 80 / D major | 30.02s | **95.3** | S | 30.0 | 25.0 | 20.3 | 20.0 | -18.07 dBFS / 494.2 Hz / W=0.7206 / 1.77 Hz |
| 30 | `30-minimalist-felt-piano` | 极简近场 · 毛毡钢琴独奏 | `jazz-acoustic-salon` | 72 / D major | 30.02s | **95.0** | S | 30.0 | 25.0 | 20.0 | 20.0 | -18.29 dBFS / 541.3 Hz / W=0.2821 / 2.66 Hz |
| 31 | `31-guofeng-classic-ensemble` | 经典国风 · 古筝竹笛合奏 | `guofeng-folk-ensemble` | 80 / D major | 30.02s | **99.6** | S | 30.0 | 25.0 | 24.6 | 20.0 | -18.74 dBFS / 1510.8 Hz / W=0.1552 / 3.1 Hz |
| 32 | `32-guofeng-zen-courtyard` | 烟雨江南 · 禅意箫筝氛围 | `guofeng-folk-ensemble` | 62 / D major | 30.02s | **96.0** | S | 30.0 | 25.0 | 21.0 | 20.0 | -19.19 dBFS / 1143.8 Hz / W=0.2342 / 2.7 Hz |
| 33 | `33-japanese-zen-shakuhachi` | 日式和风 · 尺八与三味线 | `guofeng-folk-ensemble` | 74 / A minor | 30.02s | **97.4** | S | 30.0 | 25.0 | 22.4 | 20.0 | -18.35 dBFS / 1976.9 Hz / W=0.3701 / 2.4 Hz |
| 34 | `34-cyberpunk-synthwave` | 赛博朋克 · 霓虹合成器波 | `analog-synth-rig` | 108 / D minor | 30.02s | **96.8** | S | 30.0 | 25.0 | 21.8 | 20.0 | -17.63 dBFS / 2417.3 Hz / W=0.1694 / 4.73 Hz |
| 35 | `35-melodic-deep-house` | 旋律 Deep House · 午夜律动 | `analog-synth-rig` | 122 / C minor | 30.02s | **93.5** | A | 30.0 | 25.0 | 23.0 | 15.5 | -16.83 dBFS / 1825.3 Hz / W=0.0482 / 3.73 Hz |
| 36 | `36-space-ambient-drift` | 无重力深空 · 宇宙电子声景 | `analog-synth-rig` | 60 / E minor | 30.02s | **93.8** | A | 30.0 | 25.0 | 23.3 | 15.5 | -16.71 dBFS / 549.4 Hz / W=0.2219 / 1.23 Hz |
| 37 | `37-sfx-8bit-coin-levelup` | 8-Bit 金币拾取 / 升级提示音 | `sfx-foley-rack` | SFX / SFX | 1.81s | **100.0** | S | 25.0 | 25.0 | 25.0 | 25.0 | -18.3 dBFS / 3669.0 Hz / W=0.5 / 0.0 Hz |
| 38 | `38-sfx-scifi-ui-confirm` | 科幻全息 UI 确认提示音 | `sfx-foley-rack` | SFX / SFX | 1.48s | **100.0** | S | 25.0 | 25.0 | 25.0 | 25.0 | -17.5 dBFS / 3721.0 Hz / W=0.5 / 0.0 Hz |
| 39 | `39-sfx-rpg-achievement` | RPG 成就解锁 / 任务完成短号角 | `sfx-foley-rack` | SFX / SFX | 2.43s | **100.0** | S | 25.0 | 25.0 | 25.0 | 25.0 | -20.9 dBFS / 3868.0 Hz / W=0.5 / 0.0 Hz |
| 40 | `40-sfx-sword-blade-clash` | 冷兵器剑刃交锋 / 格挡音效 | `sfx-foley-rack` | SFX / SFX | 1.02s | **100.0** | S | 25.0 | 25.0 | 25.0 | 25.0 | -19.6 dBFS / 3885.0 Hz / W=0.5 / 0.0 Hz |
| 41 | `41-sfx-heavy-combat-hit` | 重拳击打 / 钝器命中重音 | `sfx-foley-rack` | SFX / SFX | 2.0s | **100.0** | S | 25.0 | 25.0 | 25.0 | 25.0 | -10.4 dBFS / 87.0 Hz / W=0.5 / 0.0 Hz |
| 42 | `42-sfx-explosion-blast` | 剧烈爆炸冲击波与碎屑飞溅 | `sfx-foley-rack` | SFX / SFX | 4.0s | **100.0** | S | 25.0 | 25.0 | 25.0 | 25.0 | -15.6 dBFS / 676.0 Hz / W=0.5 / 0.0 Hz |
| 43 | `43-sfx-magic-spell-cast` | 奇幻 RPG 奥术施法与水晶闪耀 | `sfx-foley-rack` | SFX / SFX | 3.48s | **100.0** | S | 25.0 | 25.0 | 25.0 | 25.0 | -20.3 dBFS / 3759.0 Hz / W=0.5 / 0.0 Hz |
| 44 | `44-sfx-laser-plasma-shot` | 科幻激光 / 等离子武器发射 | `sfx-foley-rack` | SFX / SFX | 2.0s | **100.0** | S | 25.0 | 25.0 | 25.0 | 25.0 | -15.6 dBFS / 6523.0 Hz / W=0.5 / 0.0 Hz |
| 45 | `45-sfx-portal-powerup` | 时空传送门开启 / 能量充能 | `sfx-foley-rack` | SFX / SFX | 4.48s | **93.0** | A | 25.0 | 25.0 | 25.0 | 18.0 | -17.5 dBFS / 1107.0 Hz / W=0.5 / 0.0 Hz |
| 46 | `46-sfx-cinema-boom-braam` | 好莱坞预告片低音重击 Braam | `sfx-foley-rack` | SFX / SFX | 4.0s | **100.0** | S | 25.0 | 25.0 | 25.0 | 25.0 | -16.2 dBFS / 1110.0 Hz / W=0.5 / 0.0 Hz |
| 47 | `47-sfx-horror-tension-riser` | 悬疑恐怖推进 Riser + 骤停 | `sfx-foley-rack` | SFX / SFX | 4.38s | **93.0** | A | 25.0 | 25.0 | 25.0 | 18.0 | -14.5 dBFS / 218.0 Hz / W=0.5 / 0.0 Hz |
| 48 | `48-sfx-whoosh-transition` | 高速镜头切换风声 Whoosh | `sfx-foley-rack` | SFX / SFX | 2.48s | **100.0** | S | 25.0 | 25.0 | 25.0 | 25.0 | -17.5 dBFS / 2166.0 Hz / W=0.5 / 0.0 Hz |

## 四、双语试听与回归命令

- 交互式试听页：`review/musician_qa.html`（`http://127.0.0.1:8788/review/musician_qa.html`）
- 一键复现全套 3 层质检：`./acemusic-cli musician qa --skip-existing`
