# ACE Music Studio — 音乐家模式 36 预设与控制效果质检报告 (QA Report)

- **评测模型**：`ACE-Music/ACE-Music-V1-Flash` (本地 GPU 实测生成)
- **生成时间**：`2026-12-20 05:17:18`
- **综合质检得分**：**97.26 / 100**（门槛 ≥ 90 分：**通过 PASS**）
- **36 预设平均分**：**96.6 / 100**（最低分 93.5，通过率 **36/36**）
- **5 项控制变量消融实验**：**99.24 / 100**（通过率 **5/5**）

## 一、评分体系说明（100 分制客观质检）

| 维度 | 权重 | 检验指标 |
| --- | --- | --- |
| A. 乐理硬参数遵从度 (Plan Adherence) | 30 分 | 实际 Plan BPM、调式 `keyscale`、拍号 `timesignature`、音频实际时长误差（±2.5s 内满分） |
| B. 音频工程与母带质量 (Audio Fidelity) | 25 分 | 48kHz 立体声完整性、健康 RMS 响度、硬削波率（<0.2%）、动态峰值因数（Crest Factor）、直流偏移与中段活性 |
| C. 提示词与编配语义对齐 (Semantic Alignment) | 25 分 | LM 生成的 `plan.caption` 与目标风格、乐器编配、情感氛围/混音词及纯音乐/人声语种 (`zxx`/`en`/`zh`) 的一致性 |
| D. 声学特征画像对齐 (Acoustic Profile) | 20 分 | 三频段能量均衡、立体声宽场 (`1-|corr(L,R)|`)、瞬态起音密度 (Onset Density) 与有鼓/无鼓氛围预期匹配 |

## 二、36 种预设实测质检明细

| # | Preset ID | 名称 | BPM / 调式 | 时长 | 总分 | 等级 | 乐理/30 | 工程/25 | 语义/25 | 声学/20 | 关键指标 (RMS / 立体声宽 / Onset) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 01 | `01-8bit-virtuoso` | 8-bit 演奏家 · 红白机冒险 | 132 / C major | 30.02s | **99.4** | S | 30.0 | 25.0 | 24.4 | 20.0 | -18.13 dBFS / W=0.0386 / 3.9 Hz |
| 02 | `02-8bit-twilight-town` | 8-bit 像素 RPG · 黄昏小镇 | 108 / G major | 30.02s | **93.9** | A | 30.0 | 25.0 | 20.4 | 18.5 | -17.74 dBFS / W=0.0937 / 3.83 Hz |
| 03 | `03-8bit-boss-battle` | 8-bit 高燃 Boss 战 | 154 / E minor | 30.02s | **98.8** | S | 30.0 | 25.0 | 23.8 | 20.0 | -18.88 dBFS / W=0.0547 / 5.96 Hz |
| 04 | `04-16bit-snes-fantasy` | 16-bit 超任奇幻世界地图 | 120 / D major | 30.02s | **97.2** | S | 30.0 | 25.0 | 22.2 | 20.0 | -19.07 dBFS / W=0.2417 / 4.36 Hz |
| 05 | `05-cyber-stealth-bgm` | 赛博潜行任务 · 脉冲电子 | 112 / C minor | 30.02s | **95.1** | S | 30.0 | 25.0 | 20.1 | 20.0 | -16.57 dBFS / W=0.0802 / 2.66 Hz |
| 06 | `06-cozy-pixel-farm` | 治愈系独立像素农场 | 110 / G major | 28.75s | **95.3** | S | 30.0 | 25.0 | 20.3 | 20.0 | -18.25 dBFS / W=0.2199 / 2.96 Hz |
| 07 | `07-lofi-study-classic` | 经典 Lofi 学习节拍 | 78 / F major | 30.02s | **96.5** | S | 30.0 | 25.0 | 23.5 | 18.0 | -17.43 dBFS / W=0.0459 / 1.97 Hz |
| 08 | `08-lofi-tokyo-rain` | 深夜东京雨窗 · 氛围 Lofi | 66 / D minor | 30.02s | **96.7** | S | 30.0 | 25.0 | 21.7 | 20.0 | -17.65 dBFS / W=0.2878 / 1.97 Hz |
| 09 | `09-jazzhop-vinyl-groove` | Jazzhop 复古采样爵士说唱 | 88 / B♭ major | 30.02s | **94.6** | A | 30.0 | 25.0 | 19.6 | 20.0 | -17.2 dBFS / W=0.0917 / 2.5 Hz |
| 10 | `10-vaporwave-mallsoft` | Vaporwave 复古蒸汽波 | 74 / A major | 30.02s | **96.5** | S | 30.0 | 25.0 | 21.5 | 20.0 | -18.01 dBFS / W=0.2198 / 2.13 Hz |
| 11 | `11-chillstep-night-glow` | Chillstep 温柔碎拍电子 | 136 / E minor | 30.02s | **98.1** | S | 30.0 | 25.0 | 23.1 | 20.0 | -17.66 dBFS / W=0.3349 / 4.36 Hz |
| 12 | `12-lofi-guitar-cafe` | 咖啡馆指弹吉他 Lofi | 82 / C major | 30.02s | **96.4** | S | 30.0 | 25.0 | 21.4 | 20.0 | -17.53 dBFS / W=0.141 / 2.8 Hz |
| 13 | `13-orchestra-epic-symphony` | 史诗电影管弦乐团 | 86 / A minor | 30.02s | **93.9** | A | 30.0 | 25.0 | 23.4 | 15.5 | -17.38 dBFS / W=0.5389 / 3.0 Hz |
| 14 | `14-orchestra-nordic-mist` | 北欧迷雾 · 空灵管弦氛围 | 68 / D minor | 30.02s | **97.3** | S | 30.0 | 25.0 | 22.3 | 20.0 | -18.98 dBFS / W=0.4923 / 2.83 Hz |
| 15 | `15-orchestra-fantasy-overture` | 奇幻冒险交响序曲 | 116 / D major | 30.02s | **98.9** | S | 30.0 | 25.0 | 23.9 | 20.0 | -19.79 dBFS / W=0.5275 / 3.53 Hz |
| 16 | `16-cinema-thriller-pulse` | 悬疑惊悚 · 脉冲弦乐配乐 | 124 / C minor | 29.88s | **97.1** | S | 30.0 | 25.0 | 22.1 | 20.0 | -17.2 dBFS / W=0.2626 / 3.95 Hz |
| 17 | `17-chamber-string-quartet` | 温情室内弦乐四重奏 | 76 / G major | 30.02s | **95.6** | S | 30.0 | 25.0 | 22.1 | 18.5 | -19.28 dBFS / W=0.3588 / 3.63 Hz |
| 18 | `18-scifi-interstellar-organ` | 科幻星际 · 管风琴与铜管 | 78 / A minor | 30.02s | **96.5** | S | 30.0 | 25.0 | 23.0 | 18.5 | -18.51 dBFS / W=0.6132 / 3.76 Hz |
| 19 | `19-modern-pop-groove` | 现代流行音乐 · 明快律动 | 118 / A major | 29.78s | **97.1** | S | 30.0 | 25.0 | 22.1 | 20.0 | -18.65 dBFS / W=0.1712 / 3.36 Hz |
| 20 | `20-synthpop-vocal-en` | 霓虹合成器流行 · 英文女声 | 118 / A major | 34.56s | **97.9** | S | 30.0 | 25.0 | 22.9 | 20.0 | -19.26 dBFS / W=0.1363 / 2.34 Hz |
| 21 | `21-guofeng-vocal-zh` | 中文国风抒情 · 温柔女声 | 76 / G major | 35.04s | **97.4** | S | 30.0 | 25.0 | 22.4 | 20.0 | -18.61 dBFS / W=0.1214 / 1.51 Hz |
| 22 | `22-indie-rock-drive` | 复古独立摇滚 · 公路驾驶 | 128 / E major | 30.02s | **96.7** | S | 30.0 | 25.0 | 21.7 | 20.0 | -18.27 dBFS / W=0.0451 / 2.56 Hz |
| 23 | `23-anime-pop-punk` | 热血动漫 OP · 流行朋克 | 166 / D major | 30.02s | **95.6** | S | 30.0 | 25.0 | 20.6 | 20.0 | -18.7 dBFS / W=0.0795 / 4.16 Hz |
| 24 | `24-smooth-rnb-night` | 丝滑 R&B · 都市微醺夜曲 | 84 / F# minor | 30.02s | **97.2** | S | 30.0 | 25.0 | 22.2 | 20.0 | -17.47 dBFS / W=0.0683 / 2.3 Hz |
| 25 | `25-cafe-jazz-trio` | 爵士咖啡馆 · 经典三重奏 | 94 / B♭ major | 30.02s | **99.1** | S | 30.0 | 25.0 | 24.1 | 20.0 | -18.08 dBFS / W=0.1787 / 2.0 Hz |
| 26 | `26-midnight-cool-jazz` | 午夜雨夜 · 酷爵士氛围 | 72 / D minor | 30.02s | **97.3** | S | 30.0 | 25.0 | 22.3 | 20.0 | -17.89 dBFS / W=0.1585 / 1.47 Hz |
| 27 | `27-bossa-nova-sunset` | 海风午后 · 波萨诺瓦 | 112 / F major | 30.02s | **96.1** | S | 30.0 | 25.0 | 21.1 | 20.0 | -17.6 dBFS / W=0.0464 / 2.73 Hz |
| 28 | `28-acoustic-folk-fingerstyle` | 原声民谣 · 钢弦指弹吉他 | 98 / G major | 30.02s | **96.3** | S | 30.0 | 25.0 | 22.8 | 18.5 | -17.71 dBFS / W=0.033 / 2.93 Hz |
| 29 | `29-forest-cabin-ambient-folk` | 森林木屋 · 氛围原声民谣 | 80 / D major | 30.02s | **95.1** | S | 30.0 | 25.0 | 20.1 | 20.0 | -18.07 dBFS / W=0.7206 / 1.77 Hz |
| 30 | `30-minimalist-felt-piano` | 极简近场 · 毛毡钢琴独奏 | 72 / D major | 30.02s | **95.0** | S | 30.0 | 25.0 | 20.0 | 20.0 | -18.29 dBFS / W=0.2821 / 2.66 Hz |
| 31 | `31-guofeng-classic-ensemble` | 经典国风 · 古筝竹笛合奏 | 80 / D major | 30.02s | **99.6** | S | 30.0 | 25.0 | 24.6 | 20.0 | -18.74 dBFS / W=0.1552 / 3.1 Hz |
| 32 | `32-guofeng-zen-courtyard` | 烟雨江南 · 禅意箫筝氛围 | 62 / D major | 30.02s | **95.7** | S | 30.0 | 25.0 | 20.7 | 20.0 | -19.19 dBFS / W=0.2342 / 2.7 Hz |
| 33 | `33-japanese-zen-shakuhachi` | 日式和风 · 尺八与三味线 | 74 / A minor | 30.02s | **97.2** | S | 30.0 | 25.0 | 22.2 | 20.0 | -18.35 dBFS / W=0.3701 / 2.4 Hz |
| 34 | `34-cyberpunk-synthwave` | 赛博朋克 · 霓虹合成器波 | 108 / D minor | 30.02s | **96.8** | S | 30.0 | 25.0 | 21.8 | 20.0 | -17.63 dBFS / W=0.1694 / 4.73 Hz |
| 35 | `35-melodic-deep-house` | 旋律 Deep House · 午夜律动 | 122 / C minor | 30.02s | **93.5** | A | 30.0 | 25.0 | 23.0 | 15.5 | -16.83 dBFS / W=0.0482 / 3.73 Hz |
| 36 | `36-space-ambient-drift` | 无重力深空 · 宇宙电子声景 | 60 / E minor | 30.02s | **96.3** | S | 30.0 | 25.0 | 23.3 | 18.0 | -16.71 dBFS / W=0.2219 / 1.23 Hz |

## 三、可控性消融实验（Control Ablation Verification）

| 实验项 | 结果 | 得分 | 实测对比证据 |
| --- | --- | --- | --- |
| 速度控制对比 (72 BPM vs 140 BPM) | **PASS** | 100.0 | Plan BPM locked 72 vs 140; measured onset density 2.52 Hz vs 2.84 Hz |
| 调式情感对比 (C major vs D minor) | **PASS** | 100.0 | Plan keyscale locked 'C major' vs 'D minor' |
| 后期混音与空间对比 (干爽芯片 vs 宏大深空混响) | **PASS** | 100.0 | Dry 8-bit onset 4.23 Hz / width 0.0854 vs Space Ambient onset 2.16 Hz / width 0.4893 |
| 中英文提示词一致性 (8-bit & Lo-fi) | **PASS** | 96.2 | 8-bit zh=98.4 / en=99.1; Lo-fi zh=90.0 / en=97.1 |
| 纯音乐与中英人声分离控制 | **PASS** | 100.0 | Languages planned: instrumental='unknown', EN vocal='en', ZH vocal='zh' |

## 四、双语提示词与在线试听

- 交互式 36 预设与消融实验试听页：`review/musician_qa.html`（可通过 `./acemusic-cli review --serve --port 8788` 在浏览器打开 `/review/musician_qa.html` 试听）。
- 所有预设同时提供英文生产级提示词与自然简体中文提示词，并可在桌面端「音乐家模式」中自由编辑乐器、调式、情感、氛围与后期合成参数。
